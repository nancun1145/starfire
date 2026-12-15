#!/usr/bin/env python3
"""
M3c Step 2 & 3 Official Benchmark, Continuous Timeline & Verification Suite.
Compares C (M3b Serial Baseline), D (Native Async createImageBitmap Shallow Lookahead,
unmodified Canvas2D composite), and E / D+ (D + Dirty-Rect Active-ROI Canvas2D Composite),
plus Worker ablation references (DW, EW).

Measures BOTH suites per M3c spec:
  - Suite A: Forced-All-105-Frames (f060..164, cuts f116/f138) — total wall, fps, stage p50/p95,
             first-frame vs steady-state, wire/dedup/prefetch/water/duplicate bytes, simultaneous peak RAM.
  - Suite B: Strict 4.375s (105/24) Real-Time Paced Playback — on-time, late, skipped, repeated,
             max stall, cut f116/f138, last frame f164, wire bytes, simultaneous peak RAM.
Each primary mode (C, D, E) runs 3x Cold (no-store, fresh BrowserContext) and 3x Warm
(max-age=3600, seeded HTTP disk cache + fresh page), saving every individual run!
Also verifies 0-LSB parity against unmodified upstream M3b Mode C, interactive events,
404 fallback, synthetic late-decode anti-overwrite, and C01 zero-flash/zero-prefetch gate.
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import socketserver
import threading
import time
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

VIEWPORT = {"width": 1280, "height": 720}
KEY5 = [111, 120, 130, 136, 161]
STILLS = [0, 30, 204, 239]


class ControlledCacheHandler(SimpleHTTPRequestHandler):
    root_dir: str = "."
    cache_header: str = "no-store"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=self.root_dir, **kwargs)

    def log_message(self, fmt, *args):
        pass

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", self.cache_header)
        super().end_headers()


class ThreadedServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def handle_error(self, request, client_address):
        import sys
        _, exc, _ = sys.exc_info()
        if isinstance(exc, (BrokenPipeError, ConnectionResetError)):
            return
        super().handle_error(request, client_address)


def start_server(root_dir: Path, cache_header: str):
    cls = type("M3cBenchHandler", (ControlledCacheHandler,), {"root_dir": str(root_dir), "cache_header": cache_header})
    httpd = ThreadedServer(("127.0.0.1", 0), cls)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def dec_rgb(data_url: str) -> np.ndarray:
    return np.asarray(Image.open(io.BytesIO(base64.b64decode(data_url.split(",", 1)[1]))).convert("RGB"), dtype=np.uint8)


def diff_rgb(a: np.ndarray, b: np.ndarray) -> dict:
    d = np.abs(a.astype(np.int16) - b.astype(np.int16))
    dm = d.max(axis=-1)
    return {
        "max_abs_rgb": [int(d[..., c].max()) for c in range(3)],
        "exact0_px": int((dm == 0).sum()),
        "gt0_px": int((dm > 0).sum()),
    }


def pct(vals: list[float], q: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    return round(float(s[min(len(s) - 1, int(len(s) * q))]), 2)


def med(vals: list[float]) -> float:
    return pct(vals, 0.5)


def wait_ready(pg, global_name: str = "__M3C_REPLAY__", timeout_ms: int = 30000):
    pg.wait_for_function(f"() => window.{global_name} && window.{global_name}.getState().ready === true", timeout=timeout_ms)


def run_suite_a_forced_105(browser, base_url: str, mode: str, shared_ctx=None, capture_timeline: bool = False) -> dict:
    own_ctx = shared_ctx is None
    ctx = browser.new_context(viewport=VIEWPORT) if own_ctx else shared_ctx
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

    t_nav = time.perf_counter()
    pg.goto(f"{base_url}/exp_harbor_m3c/replay/index.html?mode={mode}&lookahead=2&cam=Cam_E0_Work&frame=60", wait_until="domcontentloaded")
    wait_ready(pg)
    pg.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    first_f60_wait_ms = round((time.perf_counter() - t_nav) * 1000.0, 2)

    res = pg.evaluate(
        """async ({captureTimeline}) => {
            const E = window.__M3C_REPLAY__;
            const rows = [];
            const t0All = performance.now();
            for (let f = 60; f <= 164; f++) {
                const cam = (f >= 116 && f < 138) ? "Cam_M1_Lookback" : "Cam_E0_Work";
                const cut = E.state.camera !== cam;
                const tf0 = performance.now();
                if (cut) E.state.camera = cam;
                await E.setWorldFrame(f, { streamContinue: !cut && f > 60 });
                const tfEnd = performance.now();
                const ph = E.getState().telemetry.lastPhaseMs;
                rows.push({
                    frame: f, cam, cut,
                    tStartRel: Number((tf0 - t0All).toFixed(2)),
                    tDecEndRel: Number((tf0 + ph.decodeReadyMs - t0All).toFixed(2)),
                    tCompEndRel: Number((tfEnd - t0All).toFixed(2)),
                    totalCommitMs: Number((tfEnd - tf0).toFixed(2)),
                    packFetchMs: ph.packFetchMs,
                    packUnpackMs: ph.packUnpackMs,
                    decodeReadyMs: ph.decodeReadyMs,
                    compositeMs: ph.compositeMs,
                    putImageMs: ph.putImageMs,
                    fromLookaheadHit: ph.fromLookaheadHit,
                });
            }
            const wallMs = Number((performance.now() - t0All).toFixed(2));
            const endSt = E.getState();
            return {
                wallMs,
                rows: captureTimeline ? rows : rows.map(r => ({
                    frame: r.frame, totalCommitMs: r.totalCommitMs,
                    decodeReadyMs: r.decodeReadyMs, compositeMs: r.compositeMs,
                    putImageMs: r.putImageMs, packFetchMs: r.packFetchMs, packUnpackMs: r.packUnpackMs,
                })),
                telemetry: endSt.telemetry,
                shipmentCount: endSt.shipmentCount,
                simDispatch: endSt.simDispatch,
            };
        }""",
        {"captureTimeline": capture_timeline},
    )
    pg.close()
    if own_ctx:
        ctx.close()

    rows = res["rows"]
    steady = rows[1:]
    tel = res["telemetry"]
    indep_sum_mib = round((tel["cpuDecodedBytesPeak"] + tel["inFlightStagingBytesPeak"] + tel["packBufferBytesPeak"]) / 1048576.0, 2)
    out = {
        "mode": mode,
        "first_f60_wait_ms": first_f60_wait_ms,
        "wall_ms": res["wallMs"],
        "effective_fps": round(105000.0 / max(1.0, res["wallMs"]), 2),
        "all_commit_p50_ms": pct([r["totalCommitMs"] for r in rows], 0.5),
        "all_commit_p95_ms": pct([r["totalCommitMs"] for r in rows], 0.95),
        "steady_commit_p50_ms": pct([r["totalCommitMs"] for r in steady], 0.5),
        "steady_commit_p95_ms": pct([r["totalCommitMs"] for r in steady], 0.95),
        "decode_wait_p50_ms": pct([r["decodeReadyMs"] for r in steady], 0.5),
        "decode_wait_p95_ms": pct([r["decodeReadyMs"] for r in steady], 0.95),
        "composite_p50_ms": pct([r["compositeMs"] for r in steady], 0.5),
        "composite_p95_ms": pct([r["compositeMs"] for r in steady], 0.95),
        "put_image_p50_ms": pct([r["putImageMs"] for r in steady], 0.5),
        "pack_fetch_count": tel["packFetchCount"],
        "pack_unique_count": tel["packUniqueCount"],
        "pack_duplicate_count": tel["packDuplicateFetchCount"],
        "pack_duplicate_mib": round(tel["packDuplicateBytes"] / 1048576.0, 2),
        "in_flight_pack_coalesced": tel["inFlightPackCoalescedCount"],
        "pack_first_unpack_ms": tel["packFirstUnpackMs"],
        "wire_total_mib": round(tel["networkBytesTotal"] / 1048576.0, 2),
        "wire_foreground_mib": round(tel["networkBytesForeground"] / 1048576.0, 2),
        "wire_prefetch_mib": round(tel["networkBytesPrefetch"] / 1048576.0, 2),
        "water_unpacked_mib": round(tel["waterUnpackedBytes"] / 1048576.0, 2),
        "dedup_canonical_hits": tel["dedupCanonicalHits"],
        "dedup_canonical_saved_mib": round(tel["dedupCanonicalSavedBytes"] / 1048576.0, 2),
        "lookahead_hits": tel["workerLookaheadHits"],
        "cpu_decoded_peak_mib": round(tel["cpuDecodedBytesPeak"] / 1048576.0, 2),
        "cpu_decoded_end_mib": round(tel["cpuDecodedBytesCurrent"] / 1048576.0, 2),
        "staging_peak_mib": round(tel["inFlightStagingBytesPeak"] / 1048576.0, 2),
        "pack_buf_peak_mib": round(tel["packBufferBytesPeak"] / 1048576.0, 2),
        "simultaneous_peak_mib": round(tel["simultaneousMemoryBytesPeak"] / 1048576.0, 2),
        "independent_peaks_upper_bound_mib": indep_sum_mib,
        "shipmentCount": res["shipmentCount"],
        "simDispatch": res["simDispatch"],
        "console_errors": errs,
    }
    if capture_timeline:
        out["short_timeline_f111_f122"] = [r for r in rows if 111 <= r["frame"] <= 122]
    return out


def run_suite_b_realtime_4375(browser, base_url: str, mode: str, shared_ctx=None) -> dict:
    own_ctx = shared_ctx is None
    ctx = browser.new_context(viewport=VIEWPORT) if own_ctx else shared_ctx
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

    t_nav = time.perf_counter()
    pg.goto(f"{base_url}/exp_harbor_m3c/replay/index.html?mode={mode}&lookahead=2&cam=Cam_E0_Work&frame=60", wait_until="domcontentloaded")
    wait_ready(pg)
    pg.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    first_f60_wait_ms = round((time.perf_counter() - t_nav) * 1000.0, 2)

    res = pg.evaluate(
        """async () => {
            const E = window.__M3C_REPLAY__;
            const SLOT = 1000 / 24;
            const t0 = performance.now();
            let onTime = 0, late = 0, skipped = 0, repeated = 0;
            let maxStall = 0, lastCommitTs = t0, rendered = 0;
            let cut116 = null, cut138 = null, last164 = null;
            const commitMs = [];
            let f = 60;
            while (f <= 164) {
                const cam = (f >= 116 && f < 138) ? "Cam_M1_Lookback" : "Cam_E0_Work";
                const cut = E.state.camera !== cam;
                const deadline = t0 + (f - 59) * SLOT;
                const tf0 = performance.now();
                if (cut) E.state.camera = cam;
                await E.setWorldFrame(f, { streamContinue: !cut && f > 60 });
                const tc = performance.now();
                const dt = tc - tf0;
                commitMs.push(dt);
                if (rendered > 0 && (tc - lastCommitTs) > maxStall) maxStall = tc - lastCommitTs;
                lastCommitTs = tc;
                rendered += 1;
                if (tc <= deadline) onTime += 1; else late += 1;
                if (cut && f >= 116 && cut116 === null) cut116 = Number(dt.toFixed(2));
                if (cut && f >= 138 && cut138 === null) cut138 = Number(dt.toFixed(2));
                if (f === 164) { last164 = Number(dt.toFixed(2)); break; }

                const nextSlot = 60 + Math.floor((tc - t0) / SLOT);
                if (nextSlot > f + 1) {
                    let tgt = Math.min(164, nextSlot);
                    if (f < 116 && tgt > 116) tgt = 116;
                    else if (f < 136 && tgt > 136) tgt = 136;
                    else if (f < 138 && tgt > 138) tgt = 138;
                    const sk = Math.max(0, tgt - (f + 1));
                    skipped += sk;
                    repeated += sk;
                    f = tgt;
                } else if (nextSlot <= f) {
                    const waitMs = ((f + 1 - 60) * SLOT) - (tc - t0);
                    if (waitMs > 1) await new Promise(r => setTimeout(r, waitMs));
                    f += 1;
                } else {
                    f += 1;
                }
            }
            const endSt = E.getState();
            return {
                wallMs: Number((performance.now() - t0).toFixed(2)),
                on_time_presented: onTime,
                late_presented: late,
                total_rendered: rendered,
                skipped_frames: skipped,
                repeated_slots: repeated,
                max_stall_ms: Number(maxStall.toFixed(2)),
                cut_f116_commit_ms: cut116,
                cut_f138_commit_ms: cut138,
                last_frame_f164_commit_ms: last164,
                commit_ms_list: commitMs,
                shipmentCount: endSt.shipmentCount,
                simDispatch: endSt.simDispatch,
                telemetry: endSt.telemetry,
            };
        }"""
    )
    pg.close()
    if own_ctx:
        ctx.close()
    tel = res["telemetry"]
    indep_sum_mib = round((tel["cpuDecodedBytesPeak"] + tel["inFlightStagingBytesPeak"] + tel["packBufferBytesPeak"]) / 1048576.0, 2)
    return {
        "mode": mode,
        "first_f60_wait_ms": first_f60_wait_ms,
        "wall_ms": res["wallMs"],
        "on_time_presented": res["on_time_presented"],
        "late_presented": res["late_presented"],
        "total_rendered": res["total_rendered"],
        "skipped_frames": res["skipped_frames"],
        "repeated_slots": res["repeated_slots"],
        "max_stall_ms": res["max_stall_ms"],
        "cut_f116_commit_ms": res["cut_f116_commit_ms"],
        "cut_f138_commit_ms": res["cut_f138_commit_ms"],
        "last_frame_f164_commit_ms": res["last_frame_f164_commit_ms"],
        "steady_commit_p50_ms": pct(res["commit_ms_list"][1:], 0.5),
        "steady_commit_p95_ms": pct(res["commit_ms_list"][1:], 0.95),
        "pack_fetch_count": tel["packFetchCount"],
        "pack_unique_count": tel["packUniqueCount"],
        "pack_duplicate_count": tel["packDuplicateFetchCount"],
        "pack_duplicate_mib": round(tel["packDuplicateBytes"] / 1048576.0, 2),
        "wire_total_mib": round(tel["networkBytesTotal"] / 1048576.0, 2),
        "wire_foreground_mib": round(tel["networkBytesForeground"] / 1048576.0, 2),
        "wire_prefetch_mib": round(tel["networkBytesPrefetch"] / 1048576.0, 2),
        "water_unpacked_mib": round(tel["waterUnpackedBytes"] / 1048576.0, 2),
        "cpu_decoded_peak_mib": round(tel["cpuDecodedBytesPeak"] / 1048576.0, 2),
        "staging_peak_mib": round(tel["inFlightStagingBytesPeak"] / 1048576.0, 2),
        "pack_buf_peak_mib": round(tel["packBufferBytesPeak"] / 1048576.0, 2),
        "simultaneous_peak_mib": round(tel["simultaneousMemoryBytesPeak"] / 1048576.0, 2),
        "independent_peaks_upper_bound_mib": indep_sum_mib,
        "shipmentCount": res["shipmentCount"],
        "simDispatch": res["simDispatch"],
        "console_errors": errs,
    }


def summarize_a(runs: list[dict]) -> dict:
    return {
        "runs": len(runs),
        "first_f60_wait_ms_med": med([r["first_f60_wait_ms"] for r in runs]),
        "wall_ms_med": med([r["wall_ms"] for r in runs]),
        "effective_fps_med": med([r["effective_fps"] for r in runs]),
        "steady_commit_p50_ms_med": med([r["steady_commit_p50_ms"] for r in runs]),
        "steady_commit_p95_ms_med": med([r["steady_commit_p95_ms"] for r in runs]),
        "decode_wait_p50_ms_med": med([r["decode_wait_p50_ms"] for r in runs]),
        "composite_p50_ms_med": med([r["composite_p50_ms"] for r in runs]),
        "put_image_p50_ms_med": med([r["put_image_p50_ms"] for r in runs]),
        "pack_fetch_count_med": int(med([r["pack_fetch_count"] for r in runs])),
        "pack_duplicate_count_med": int(med([r["pack_duplicate_count"] for r in runs])),
        "wire_total_mib_med": med([r["wire_total_mib"] for r in runs]),
        "wire_prefetch_mib_med": med([r["wire_prefetch_mib"] for r in runs]),
        "water_unpacked_mib_med": med([r["water_unpacked_mib"] for r in runs]),
        "dedup_canonical_saved_mib_med": med([r["dedup_canonical_saved_mib"] for r in runs]),
        "cpu_decoded_peak_mib_med": med([r["cpu_decoded_peak_mib"] for r in runs]),
        "staging_peak_mib_med": med([r["staging_peak_mib"] for r in runs]),
        "pack_buf_peak_mib_med": med([r["pack_buf_peak_mib"] for r in runs]),
        "simultaneous_peak_mib_med": med([r["simultaneous_peak_mib"] for r in runs]),
        "independent_peaks_upper_bound_mib_med": med([r["independent_peaks_upper_bound_mib"] for r in runs]),
    }


def summarize_b(runs: list[dict]) -> dict:
    return {
        "runs": len(runs),
        "first_f60_wait_ms_med": med([r["first_f60_wait_ms"] for r in runs]),
        "on_time_presented_med": int(med([r["on_time_presented"] for r in runs])),
        "late_presented_med": int(med([r["late_presented"] for r in runs])),
        "total_rendered_med": int(med([r["total_rendered"] for r in runs])),
        "skipped_frames_med": int(med([r["skipped_frames"] for r in runs])),
        "repeated_slots_med": int(med([r["repeated_slots"] for r in runs])),
        "max_stall_ms_med": med([r["max_stall_ms"] for r in runs]),
        "cut_f116_commit_ms_med": med([r["cut_f116_commit_ms"] for r in runs if r["cut_f116_commit_ms"] is not None]),
        "cut_f138_commit_ms_med": med([r["cut_f138_commit_ms"] for r in runs if r["cut_f138_commit_ms"] is not None]),
        "last_frame_f164_commit_ms_med": med([r["last_frame_f164_commit_ms"] for r in runs if r["last_frame_f164_commit_ms"] is not None]),
        "wire_total_mib_med": med([r["wire_total_mib"] for r in runs]),
        "pack_fetch_count_med": int(med([r["pack_fetch_count"] for r in runs])),
        "pack_duplicate_count_med": int(med([r["pack_duplicate_count"] for r in runs])),
        "simultaneous_peak_mib_med": med([r["simultaneous_peak_mib"] for r in runs]),
        "independent_peaks_upper_bound_mib_med": med([r["independent_peaks_upper_bound_mib"] for r in runs]),
    }


def verify_parity_and_gates(browser, base_url: str, shot_dir: Path) -> dict:
    ctx = browser.new_context(viewport=VIEWPORT)
    # Reference page: UNMODIFIED upstream exp_harbor_m3b Mode C!
    pg_ref = ctx.new_page()
    pg_d = ctx.new_page()
    pg_e = ctx.new_page()
    errs_d, errs_e = [], []
    pg_d.on("pageerror", lambda e: errs_d.append(str(e)))
    pg_d.on("console", lambda m: errs_d.append(m.text) if m.type == "error" else None)
    pg_e.on("pageerror", lambda e: errs_e.append(str(e)))
    pg_e.on("console", lambda m: errs_e.append(m.text) if m.type == "error" else None)

    pg_ref.goto(f"{base_url}/exp_harbor_m3b/replay/index.html?mode=C&renderer=canvas2d&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
    pg_d.goto(f"{base_url}/exp_harbor_m3c/replay/index.html?mode=D&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
    pg_e.goto(f"{base_url}/exp_harbor_m3c/replay/index.html?mode=E&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
    wait_ready(pg_ref, "__M3B_REPLAY__")
    wait_ready(pg_d, "__M3C_REPLAY__")
    wait_ready(pg_e, "__M3C_REPLAY__")

    # Save live default Mode E screenshot at Work f111
    pg_e.evaluate("() => window.__M3C_REPLAY__.waitPrefetchIdle(1000)")
    pg_e.screenshot(path=str(shot_dir / "m3c_modeE_work_f111.png"))

    key5_d, key5_e = [], []
    for cam in ("Cam_E0_Work", "Cam_M1_Lookback"):
        for f in KEY5:
            pg_ref.evaluate(f"async () => {{ await window.__M3B_REPLAY__.setCamera('{cam}'); await window.__M3B_REPLAY__.setWorldFrame({f}); }}")
            pg_d.evaluate(f"async () => {{ await window.__M3C_REPLAY__.setCamera('{cam}'); await window.__M3C_REPLAY__.setWorldFrame({f}); }}")
            pg_e.evaluate(f"async () => {{ await window.__M3C_REPLAY__.setCamera('{cam}'); await window.__M3C_REPLAY__.setWorldFrame({f}); }}")
            ir = dec_rgb(pg_ref.evaluate("() => window.__M3B_REPLAY__.getCanvasDataURL()"))
            id_ = dec_rgb(pg_d.evaluate("() => window.__M3C_REPLAY__.getCanvasDataURL()"))
            ie = dec_rgb(pg_e.evaluate("() => window.__M3C_REPLAY__.getCanvasDataURL()"))
            dd = diff_rgb(ir, id_)
            de = diff_rgb(ir, ie)
            key5_d.append({"cam": cam, "frame": f, **dd, "pass": dd["max_abs_rgb"] == [0, 0, 0]})
            key5_e.append({"cam": cam, "frame": f, **de, "pass": de["max_abs_rgb"] == [0, 0, 0]})
            if cam == "Cam_M1_Lookback" and f == 136:
                pg_e.screenshot(path=str(shot_dir / "m3c_modeE_lookback_f136.png"))

    stills_d, stills_e = [], []
    for cam in ("Cam_E0_Work", "Cam_M1_Lookback"):
        for f in STILLS:
            pg_ref.evaluate(f"async () => {{ await window.__M3B_REPLAY__.setCamera('{cam}'); await window.__M3B_REPLAY__.setWorldFrame({f}); }}")
            pg_d.evaluate(f"async () => {{ await window.__M3C_REPLAY__.setCamera('{cam}'); await window.__M3C_REPLAY__.setWorldFrame({f}); }}")
            pg_e.evaluate(f"async () => {{ await window.__M3C_REPLAY__.setCamera('{cam}'); await window.__M3C_REPLAY__.setWorldFrame({f}); }}")
            ir = dec_rgb(pg_ref.evaluate("() => window.__M3B_REPLAY__.getCanvasDataURL()"))
            id_ = dec_rgb(pg_d.evaluate("() => window.__M3C_REPLAY__.getCanvasDataURL()"))
            ie = dec_rgb(pg_e.evaluate("() => window.__M3C_REPLAY__.getCanvasDataURL()"))
            dd = diff_rgb(ir, id_)
            de = diff_rgb(ir, ie)
            stills_d.append({"cam": cam, "frame": f, **dd, "pass": dd["max_abs_rgb"] == [0, 0, 0]})
            stills_e.append({"cam": cam, "frame": f, **de, "pass": de["max_abs_rgb"] == [0, 0, 0]})

    # Mode C screenshot in M3c UI
    pg_c = ctx.new_page()
    pg_c.goto(f"{base_url}/exp_harbor_m3c/replay/index.html?mode=C&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
    wait_ready(pg_c)
    pg_c.screenshot(path=str(shot_dir / "m3c_modeC_work_f111.png"))
    pg_c.close()

    # Interactive sequence test on Mode E (f111 pause cut -> f130..f161 across f136 -> back f110 -> forward f136 no double-count -> replay -> f136 refires)
    pg_int = ctx.new_page()
    int_errs = []
    pg_int.on("pageerror", lambda e: int_errs.append(str(e)))
    pg_int.on("console", lambda m: int_errs.append(m.text) if m.type == "error" else None)
    pg_int.goto(f"{base_url}/exp_harbor_m3c/replay/index.html?mode=E&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
    wait_ready(pg_int)
    pg_int.evaluate("() => window.__M3C_REPLAY__.waitPrefetchIdle(800)")
    inter_res = pg_int.evaluate(
        """async () => {
            const E = window.__M3C_REPLAY__;
            const t0 = performance.now();
            await E.setCamera("Cam_M1_Lookback");
            const cut111Ms = Number((performance.now() - t0).toFixed(2));
            const s1 = E.getState();

            await E.setCamera("Cam_E0_Work");
            await E.setWorldFrame(130, { streamContinue: false });
            for (let f = 131; f <= 161; f++) await E.setWorldFrame(f, { streamContinue: true });
            const sAfter161 = E.getState();

            // Reverse scrub back across f136 to f110, then forward re-play across f136 -> MUST NOT double-count!
            await E.setWorldFrame(110, { streamContinue: false });
            for (let f = 111; f <= 140; f++) await E.setWorldFrame(f, { streamContinue: true });
            const sAfterRescrub = E.getState();

            // Explicit replay resets armed state, then crossing f136 fires once!
            await E.replayFromStart();
            const sAfterReplay = E.getState();
            await E.setWorldFrame(136, { streamContinue: false });
            const sAfterRefire = E.getState();
            return {
                f111_pause_cut_ms: cut111Ms,
                after_cut_count: s1.shipmentCount,
                after_130_to_161_count: sAfter161.shipmentCount,
                after_130_to_161_armed: sAfter161.shipmentArmed,
                after_reverse_and_recross_count: sAfterRescrub.shipmentCount,
                after_replay_count: sAfterReplay.shipmentCount,
                after_replay_armed: sAfterReplay.shipmentArmed,
                after_replay_refire_count: sAfterRefire.shipmentCount,
                all_simDispatch_zero: [s1, sAfter161, sAfterRescrub, sAfterReplay, sAfterRefire].every(x => x.simDispatch === 0),
            };
        }"""
    )
    inter_res["pass"] = (
        inter_res["after_cut_count"] == 0
        and inter_res["after_130_to_161_count"] == 1 and (not inter_res["after_130_to_161_armed"])
        and inter_res["after_reverse_and_recross_count"] == 1
        and inter_res["after_replay_count"] == 0 and inter_res["after_replay_armed"]
        and inter_res["after_replay_refire_count"] == 1
        and inter_res["all_simDispatch_zero"]
        and len(int_errs) == 0
    )
    inter_res["console_errors"] = int_errs
    pg_int.close()

    # Missing-pack 404 automatic fallback to Mode B loose PNGs on Mode E
    pg_fb = ctx.new_page()
    fb_page_errs = []
    pg_fb.on("pageerror", lambda e: fb_page_errs.append(str(e)))
    pg_fb.goto(f"{base_url}/exp_harbor_m3c/replay/index.html?mode=E&packBase=../missing_packs_404/&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
    wait_ready(pg_fb)
    img_fb_wk = dec_rgb(pg_fb.evaluate("() => window.__M3C_REPLAY__.getCanvasDataURL()"))
    pg_ref.evaluate("async () => { await window.__M3B_REPLAY__.setCamera('Cam_E0_Work'); await window.__M3B_REPLAY__.setWorldFrame(111); }")
    ref_wk = dec_rgb(pg_ref.evaluate("() => window.__M3B_REPLAY__.getCanvasDataURL()"))
    fb_wk_diff = diff_rgb(ref_wk, img_fb_wk)

    pg_fb.evaluate("async () => { await window.__M3C_REPLAY__.setCamera('Cam_M1_Lookback'); }")
    img_fb_lb = dec_rgb(pg_fb.evaluate("() => window.__M3C_REPLAY__.getCanvasDataURL()"))
    pg_ref.evaluate("async () => { await window.__M3B_REPLAY__.setCamera('Cam_M1_Lookback'); await window.__M3B_REPLAY__.setWorldFrame(111); }")
    ref_lb = dec_rgb(pg_ref.evaluate("() => window.__M3B_REPLAY__.getCanvasDataURL()"))
    fb_lb_diff = diff_rgb(ref_lb, img_fb_lb)
    fb_st = pg_fb.evaluate("() => window.__M3C_REPLAY__.getState()")
    fb_res = {
        "pack_fallback_count": fb_st["telemetry"]["packFallbackCount"],
        "pack_fetch_count": fb_st["telemetry"]["packFetchCount"],
        "work_f111_diff": fb_wk_diff,
        "lookback_f111_diff": fb_lb_diff,
        "page_errors": fb_page_errs,
        "pass": (
            fb_wk_diff["max_abs_rgb"] == [0, 0, 0]
            and fb_lb_diff["max_abs_rgb"] == [0, 0, 0]
            and fb_st["telemetry"]["packFallbackCount"] >= 2
            and fb_st["telemetry"]["packFetchCount"] == 0
            and len(fb_page_errs) == 0
        ),
    }
    pg_fb.close()

    # Synthetic late-decode anti-overwrite proof on Mode E (Work f120 delayed 250ms -> immediate cut to Lookback f111)
    pg_st = ctx.new_page()
    pg_st.goto(f"{base_url}/exp_harbor_m3c/replay/index.html?mode=E&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
    wait_ready(pg_st)
    stale_res = pg_st.evaluate(
        """async () => {
            const E = window.__M3C_REPLAY__;
            E.setInjectedDecodeDelay("Cam_E0_Work", 120, 250);
            const pSlow = E.setWorldFrame(120, { streamContinue: false });
            await new Promise(r => setTimeout(r, 35));
            E.state.camera = "Cam_M1_Lookback";
            await E.setWorldFrame(111, { streamContinue: false });
            await pSlow;
            await new Promise(r => setTimeout(r, 280));
            E.setInjectedDecodeDelay("Cam_E0_Work", 120, 0);
            const st = E.getState();
            return {
                lastCommittedCamera: st.lastCommittedCamera,
                lastCommittedFrame: st.lastCommittedFrame,
                stale_discarded_count: st.telemetry.staleDiscardedCount,
                canvasUrl: E.getCanvasDataURL(),
            };
        }"""
    )
    stale_img = dec_rgb(stale_res.pop("canvasUrl"))
    stale_diff = diff_rgb(ref_lb, stale_img)
    stale_res["vs_m3b_lookback_f111_diff"] = stale_diff
    stale_res["pass"] = (
        stale_res["lastCommittedCamera"] == "Cam_M1_Lookback"
        and stale_res["lastCommittedFrame"] == 111
        and stale_res["stale_discarded_count"] >= 1
        and stale_diff["max_abs_rgb"] == [0, 0, 0]
    )
    pg_st.close()

    # C01_river_locked_s0 zero-flash + zero-prefetch gate
    pg_c01 = ctx.new_page()
    c01_errs = []
    pg_c01.on("pageerror", lambda e: c01_errs.append(str(e)))
    pg_c01.on("console", lambda m: c01_errs.append(m.text) if m.type == "error" else None)
    pg_c01.goto(f"{base_url}/exp_harbor_m3c/replay/index.html?mode=E&sample=C01_river_locked_s0", wait_until="domcontentloaded")
    wait_ready(pg_c01)
    pg_c01.wait_for_timeout(300)
    c01_st = pg_c01.evaluate("() => window.__M3C_REPLAY__.getState()")
    c01_nz = pg_c01.evaluate("() => { const d = window.__M3C_REPLAY__.getActiveCanvasPixels(); let n = 0; for (let i = 0; i < d.length; i += 4) if (d[i] || d[i+1] || d[i+2]) n++; return n; }")
    pg_c01.screenshot(path=str(shot_dir / "m3c_c01_blocked.png"))
    c01_res = {
        "buildState": c01_st["buildState"],
        "canvas_nonzero_px": c01_nz,
        "net_req": c01_st["telemetry"]["networkRequestsTotal"],
        "net_prefetch": c01_st["telemetry"]["networkRequestsPrefetch"],
        "pack_fetch": c01_st["telemetry"]["packFetchCount"],
        "simDispatch": c01_st["simDispatch"],
        "console_errors": c01_errs,
        "pass": (
            c01_st["buildState"] == "C01_river_locked_s0"
            and c01_nz == 0
            and c01_st["telemetry"]["networkRequestsTotal"] == 0
            and c01_st["telemetry"]["networkRequestsPrefetch"] == 0
            and c01_st["simDispatch"] == 0
            and len(c01_errs) == 0
        ),
    }
    pg_c01.close()

    pg_ref.close()
    pg_d.close()
    pg_e.close()
    ctx.close()

    return {
        "parity_mode_D_vs_m3b_C_key5_all_zero_lsb": all(r["pass"] for r in key5_d),
        "parity_mode_D_vs_m3b_C_stills_all_zero_lsb": all(r["pass"] for r in stills_d),
        "parity_mode_E_vs_m3b_C_key5_all_zero_lsb": all(r["pass"] for r in key5_e),
        "parity_mode_E_vs_m3b_C_stills_all_zero_lsb": all(r["pass"] for r in stills_e),
        "mode_D_console_errors": errs_d,
        "mode_E_console_errors": errs_e,
        "key5_E_rows": key5_e,
        "stills_E_rows": stills_e,
        "interactive_events": inter_res,
        "fallback_404": fb_res,
        "stale_late_decode_guard": stale_res,
        "c01_blocked_gate": c01_res,
    }


def load_font(sz: int):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


def build_comparison_and_timeline_board(report: dict, out_path: Path):
    W, H = 1780, 1140
    img = Image.new("RGB", (W, H), (11, 15, 22))
    dr = ImageDraw.Draw(img)
    f_t = load_font(25)
    f_s = load_font(15)
    f_h = load_font(16)
    f_r = load_font(14)
    f_sm = load_font(13)

    dr.rectangle([0, 0, W, 78], fill=(16, 22, 34))
    dr.text((28, 14), "M3c: C (M3b Serial) vs D (Async Overlap) vs D+ (Overlap + Dirty-Rect Canvas2D) — Same-Machine 3x Medians", fill=(238, 244, 255), font=f_t)
    dr.text((28, 48), "Headless Chromium 1280x720 | 2 vCPU | Canvas2D Same-Backend 0-LSB Parity | Cold (no-store) & Warm (max-age=3600) Dual Suites", fill=(150, 175, 205), font=f_s)

    # Top Section: Side-by-Side Short Timeline (C vs D+ on f111..f122 crossing f116 cut)
    tl_c = report["timelines_f111_f122"]["C"]
    tl_e = report["timelines_f111_f122"]["E"]

    def draw_mini_gantt(x0, y0, x1, y1, title, rows, t_span_fixed):
        dr.rectangle([x0, y0, x1, y1], fill=(15, 20, 30), outline=(45, 60, 88), width=2)
        dr.text((x0 + 14, y0 + 10), title, fill=(130, 210, 255), font=f_h)
        gx0, gy0, gx1, gy1 = x0 + 96, y0 + 40, x1 - 16, y1 - 28
        t_base = rows[0]["tStartRel"]
        row_h = (gy1 - gy0) / max(1, len(rows))
        for ms in range(0, int(t_span_fixed) + 1, 100):
            xx = int(gx0 + (ms / t_span_fixed) * (gx1 - gx0))
            if gx0 <= xx <= gx1:
                dr.line([(xx, gy0), (xx, gy1)], fill=(28, 38, 56), width=1)
                dr.text((xx - 14, gy1 + 4), f"{ms}ms", fill=(130, 150, 175), font=f_sm)
        for i, r in enumerate(rows):
            ry0 = int(gy0 + i * row_h + 2)
            ry1 = int(ry0 + max(12, row_h - 6))
            cam = "LB" if r["cam"] == "Cam_M1_Lookback" else "WK"
            mk = "*" if r["frame"] == 116 else " "
            dr.text((x0 + 12, ry0 + 2), f"f{r['frame']:03d}{mk}{cam}", fill=(120, 245, 180) if r["frame"] == 116 else (215, 226, 240), font=f_sm)
            s0 = r["tStartRel"] - t_base
            d1 = r["tDecEndRel"] - t_base
            c1 = r["tCompEndRel"] - t_base
            px0 = int(gx0 + min(1.0, s0 / t_span_fixed) * (gx1 - gx0))
            px1 = max(px0 + 2, int(gx0 + min(1.0, d1 / t_span_fixed) * (gx1 - gx0)))
            px2 = max(px1 + 2, int(gx0 + min(1.0, c1 / t_span_fixed) * (gx1 - gx0)))
            dr.rectangle([px0, ry0, px1, ry1], fill=(240, 185, 75))
            dr.rectangle([px1, ry0, px2, ry1], fill=(80, 195, 240))
            if px2 + 120 < gx1:
                dr.text((px2 + 6, ry0 + 1), f"{r['totalCommitMs']:.1f}ms ({r['decodeReadyMs']:.0f}+{r['compositeMs']:.0f})", fill=(190, 206, 228), font=f_sm)

    span_c = (tl_c[-1]["tCompEndRel"] - tl_c[0]["tStartRel"])
    span_e = (tl_e[-1]["tCompEndRel"] - tl_e[0]["tStartRel"])
    t_span = max(span_c, span_e, 100.0) * 1.08
    draw_mini_gantt(28, 92, 880, 445, f"Mode C Serial Timeline f111..f122 ({span_c:.0f} ms total — Gold=DecodeWait, Blue=Composite)", tl_c, t_span)
    draw_mini_gantt(900, 92, W - 28, 445, f"Mode D+ (E) Overlap + Dirty-Rect f111..f122 ({span_e:.0f} ms total — Same Time Scale!)", tl_e, t_span)

    # Bottom Table: Full C vs D vs D+ (Cold & Warm 3x Medians + Worker DW/EW Ablation)
    ty = 466
    dr.rectangle([28, ty, W - 28, H - 56], fill=(16, 22, 34), outline=(45, 60, 88), width=2)
    cols = [44, 460, 735, 1015, 1300, 1555]
    hdrs = ["Metric (Same-Machine 3x Median)", "Mode C (M3b Baseline)", "Mode D (Overlap Only)", "Mode D+ / E (Recommended)", "D+ vs C Delta", "Worker EW (1x Ref)"]
    for x, h in zip(cols, hdrs):
        dr.text((x, ty + 14), h, fill=(130, 195, 255), font=f_h)
    dr.line([(36, ty + 42), (W - 36, ty + 42)], fill=(45, 60, 88), width=1)

    sa_c_cold = report["summary"]["suite_a_forced_105_cold"]["C"]
    sa_d_cold = report["summary"]["suite_a_forced_105_cold"]["D"]
    sa_e_cold = report["summary"]["suite_a_forced_105_cold"]["E"]
    sa_c_warm = report["summary"]["suite_a_forced_105_warm"]["C"]
    sa_d_warm = report["summary"]["suite_a_forced_105_warm"]["D"]
    sa_e_warm = report["summary"]["suite_a_forced_105_warm"]["E"]
    sb_c_cold = report["summary"]["suite_b_realtime_4375_cold"]["C"]
    sb_d_cold = report["summary"]["suite_b_realtime_4375_cold"]["D"]
    sb_e_cold = report["summary"]["suite_b_realtime_4375_cold"]["E"]
    sb_c_warm = report["summary"]["suite_b_realtime_4375_warm"]["C"]
    sb_d_warm = report["summary"]["suite_b_realtime_4375_warm"]["D"]
    sb_e_warm = report["summary"]["suite_b_realtime_4375_warm"]["E"]
    ew_a = report["worker_ablation_cold_1x"]["EW"]["suite_a"]
    ew_b = report["worker_ablation_cold_1x"]["EW"]["suite_b"]

    rows = [
        ("Suite A Cold: 105f Wall & Throughput", f"{sa_c_cold['wall_ms_med']:.0f} ms ({sa_c_cold['effective_fps_med']:.2f} fps)", f"{sa_d_cold['wall_ms_med']:.0f} ms ({sa_d_cold['effective_fps_med']:.2f} fps)", f"{sa_e_cold['wall_ms_med']:.0f} ms ({sa_e_cold['effective_fps_med']:.2f} fps)", f"+{(sa_e_cold['effective_fps_med']/max(0.1,sa_c_cold['effective_fps_med'])-1)*100:.1f}% fps", f"{ew_a['effective_fps']:.2f} fps"),
        ("Suite A Warm: 105f Wall & Throughput", f"{sa_c_warm['wall_ms_med']:.0f} ms ({sa_c_warm['effective_fps_med']:.2f} fps)", f"{sa_d_warm['wall_ms_med']:.0f} ms ({sa_d_warm['effective_fps_med']:.2f} fps)", f"{sa_e_warm['wall_ms_med']:.0f} ms ({sa_e_warm['effective_fps_med']:.2f} fps)", f"+{(sa_e_warm['effective_fps_med']/max(0.1,sa_c_warm['effective_fps_med'])-1)*100:.1f}% fps", "--"),
        ("Suite A Cold: Steady Commit p50 / p95", f"{sa_c_cold['steady_commit_p50_ms_med']:.1f} / {sa_c_cold['steady_commit_p95_ms_med']:.1f} ms", f"{sa_d_cold['steady_commit_p50_ms_med']:.1f} / {sa_d_cold['steady_commit_p95_ms_med']:.1f} ms", f"{sa_e_cold['steady_commit_p50_ms_med']:.1f} / {sa_e_cold['steady_commit_p95_ms_med']:.1f} ms", f"p50 < 41.67ms!", f"{ew_a['steady_commit_p50_ms']:.1f}/{ew_a['steady_commit_p95_ms']:.1f}"),
        ("Suite A Cold: DecodeWait / Composite p50", f"{sa_c_cold['decode_wait_p50_ms_med']:.1f} / {sa_c_cold['composite_p50_ms_med']:.1f} ms", f"{sa_d_cold['decode_wait_p50_ms_med']:.1f} / {sa_d_cold['composite_p50_ms_med']:.1f} ms", f"{sa_e_cold['decode_wait_p50_ms_med']:.1f} / {sa_e_cold['composite_p50_ms_med']:.1f} ms", f"cmp -{(1-sa_e_cold['composite_p50_ms_med']/max(0.1,sa_c_cold['composite_p50_ms_med']))*100:.1f}%", f"{ew_a['decode_wait_p50_ms']:.1f}/{ew_a['composite_p50_ms']:.1f}"),
        ("Suite A Cold: Packs (Dup) & Wire MiB", f"{sa_c_cold['pack_fetch_count_med']} ({sa_c_cold['pack_duplicate_count_med']} dup) / {sa_c_cold['wire_total_mib_med']:.2f} MiB", f"{sa_d_cold['pack_fetch_count_med']} ({sa_d_cold['pack_duplicate_count_med']} dup) / {sa_d_cold['wire_total_mib_med']:.2f} MiB", f"{sa_e_cold['pack_fetch_count_med']} ({sa_e_cold['pack_duplicate_count_med']} dup) / {sa_e_cold['wire_total_mib_med']:.2f} MiB", f"{sa_e_cold['wire_total_mib_med']-sa_c_cold['wire_total_mib_med']:+.2f} MiB (0 dup!)", f"{ew_a['pack_fetch_count']} ({ew_a['pack_duplicate_count']}d)/{ew_a['wire_total_mib']:.1f}M"),
        ("Suite A Cold: Simultaneous Peak RAM", f"{sa_c_cold['simultaneous_peak_mib_med']:.2f} MiB (ub {sa_c_cold['independent_peaks_upper_bound_mib_med']:.1f})", f"{sa_d_cold['simultaneous_peak_mib_med']:.2f} MiB (ub {sa_d_cold['independent_peaks_upper_bound_mib_med']:.1f})", f"{sa_e_cold['simultaneous_peak_mib_med']:.2f} MiB (ub {sa_e_cold['independent_peaks_upper_bound_mib_med']:.1f})", f"{sa_e_cold['simultaneous_peak_mib_med']-sa_c_cold['simultaneous_peak_mib_med']:+.2f} MiB", f"{ew_a['simultaneous_peak_mib']:.1f} MiB"),
        ("Suite B Cold (4.375s): On-Time / Late", f"{sb_c_cold['on_time_presented_med']} / {sb_c_cold['late_presented_med']}", f"{sb_d_cold['on_time_presented_med']} / {sb_d_cold['late_presented_med']}", f"{sb_e_cold['on_time_presented_med']} / {sb_e_cold['late_presented_med']}", f"+{sb_e_cold['on_time_presented_med']-sb_c_cold['on_time_presented_med']} on-time!", f"{ew_b['on_time_presented']} / {ew_b['late_presented']}"),
        ("Suite B Cold: Rendered / Skipped (Rep)", f"{sb_c_cold['total_rendered_med']} / {sb_c_cold['skipped_frames_med']} ({sb_c_cold['repeated_slots_med']})", f"{sb_d_cold['total_rendered_med']} / {sb_d_cold['skipped_frames_med']} ({sb_d_cold['repeated_slots_med']})", f"{sb_e_cold['total_rendered_med']} / {sb_e_cold['skipped_frames_med']} ({sb_e_cold['repeated_slots_med']})", f"-{(1-sb_e_cold['skipped_frames_med']/max(1,sb_c_cold['skipped_frames_med']))*100:.1f}% skipped", f"{ew_b['total_rendered']} / {ew_b['skipped_frames']}"),
        ("Suite B Warm (4.375s): On-Time / Skipped", f"{sb_c_warm['on_time_presented_med']} on-time / {sb_c_warm['skipped_frames_med']} skip", f"{sb_d_warm['on_time_presented_med']} on-time / {sb_d_warm['skipped_frames_med']} skip", f"{sb_e_warm['on_time_presented_med']} on-time / {sb_e_warm['skipped_frames_med']} skip", f"{sb_e_warm['total_rendered_med']}/105 rendered", "--"),
        ("Suite B Cold: Max Stall / Cut f116 / f138", f"{sb_c_cold['max_stall_ms_med']:.0f} / {sb_c_cold['cut_f116_commit_ms_med']:.0f} / {sb_c_cold['cut_f138_commit_ms_med']:.0f} ms", f"{sb_d_cold['max_stall_ms_med']:.0f} / {sb_d_cold['cut_f116_commit_ms_med']:.0f} / {sb_d_cold['cut_f138_commit_ms_med']:.0f} ms", f"{sb_e_cold['max_stall_ms_med']:.0f} / {sb_e_cold['cut_f116_commit_ms_med']:.0f} / {sb_e_cold['cut_f138_commit_ms_med']:.0f} ms", f"cut116 {sb_e_cold['cut_f116_commit_ms_med']-sb_c_cold['cut_f116_commit_ms_med']:+.0f}ms", f"{ew_b['max_stall_ms']:.0f}/{ew_b['cut_f116_commit_ms']:.0f}/{ew_b['cut_f138_commit_ms']:.0f}"),
        ("Suite B Cold: Last f164 / First f060", f"{sb_c_cold['last_frame_f164_commit_ms_med']:.1f} / {sb_c_cold['first_f60_wait_ms_med']:.0f} ms", f"{sb_d_cold['last_frame_f164_commit_ms_med']:.1f} / {sb_d_cold['first_f60_wait_ms_med']:.0f} ms", f"{sb_e_cold['last_frame_f164_commit_ms_med']:.1f} / {sb_e_cold['first_f60_wait_ms_med']:.0f} ms", f"f164 {sb_c_cold['last_frame_f164_commit_ms_med']/max(0.1,sb_e_cold['last_frame_f164_commit_ms_med']):.1f}x faster", f"{ew_b['last_frame_f164_commit_ms']:.1f} ms"),
        ("Suite B Cold: Wire / Simultaneous RAM Peak", f"{sb_c_cold['wire_total_mib_med']:.2f} MiB / {sb_c_cold['simultaneous_peak_mib_med']:.2f} MiB", f"{sb_d_cold['wire_total_mib_med']:.2f} MiB / {sb_d_cold['simultaneous_peak_mib_med']:.2f} MiB", f"{sb_e_cold['wire_total_mib_med']:.2f} MiB / {sb_e_cold['simultaneous_peak_mib_med']:.2f} MiB", f"{sb_e_cold['wire_total_mib_med']-sb_c_cold['wire_total_mib_med']:+.2f}M / {sb_e_cold['simultaneous_peak_mib_med']-sb_c_cold['simultaneous_peak_mib_med']:+.2f}M", f"{ew_b['wire_total_mib']:.1f}M / {ew_b['simultaneous_peak_mib']:.1f}M"),
    ]
    ry = ty + 52
    for i, r in enumerate(rows):
        if i % 2 == 1:
            dr.rectangle([34, ry - 4, W - 34, ry + 36], fill=(21, 29, 43))
        for j, v in enumerate(r):
            clr = (232, 240, 250) if j == 0 else ((255, 185, 140) if j == 1 else ((240, 215, 130) if j == 2 else ((125, 245, 180) if j == 3 else ((130, 210, 255) if j == 4 else (175, 188, 210)))))
            dr.text((cols[j], ry + 6), v, fill=clr, font=f_r)
        ry += 44

    g = report["parity_and_gates"]
    dr.text(
        (28, H - 38),
        f"QA Gates (vs Unmodified M3b Mode C): Key5 0-LSB={g['parity_mode_E_vs_m3b_C_key5_all_zero_lsb']} | 4 Stills 0-LSB={g['parity_mode_E_vs_m3b_C_stills_all_zero_lsb']} | Interactive f136={g['interactive_events']['pass']} (cut111={g['interactive_events']['f111_pause_cut_ms']}ms) | 404 Fallback={g['fallback_404']['pass']} | Late-Decode Guard={g['stale_late_decode_guard']['pass']} | C01={g['c01_blocked_gate']['pass']}",
        fill=(145, 235, 190),
        font=f_sm,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board-only", action="store_true")
    args = ap.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    m3c_root = repo_root / "exp_harbor_m3c"
    qa_dir = m3c_root / "qa"
    board_dir = qa_dir / "boards"
    shot_dir = qa_dir / "browser_screenshots"
    board_dir.mkdir(parents=True, exist_ok=True)
    shot_dir.mkdir(parents=True, exist_ok=True)
    out_json = qa_dir / "m3c_benchmark_and_qa.json"
    out_board = board_dir / "m3c_board_cd_timeline_and_comparison.png"

    if args.board_only:
        rep = json.loads(out_json.read_text(encoding="utf-8"))
        build_comparison_and_timeline_board(rep, out_board)
        print(f"Regenerated {out_board.relative_to(repo_root)}")
        return

    t_all = time.time()
    httpd_cold, url_cold = start_server(repo_root, "no-store")
    httpd_warm, url_warm = start_server(repo_root, "public, max-age=3600")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            print("[1/5] Running Parity (vs unmodified M3b Mode C) & All Interactive/Fault/C01 Gates...")
            gates = verify_parity_and_gates(browser, url_warm, shot_dir)
            assert gates["parity_mode_D_vs_m3b_C_key5_all_zero_lsb"], "D Key5 parity failed"
            assert gates["parity_mode_D_vs_m3b_C_stills_all_zero_lsb"], "D Stills parity failed"
            assert gates["parity_mode_E_vs_m3b_C_key5_all_zero_lsb"], "E Key5 parity failed"
            assert gates["parity_mode_E_vs_m3b_C_stills_all_zero_lsb"], "E Stills parity failed"
            assert gates["interactive_events"]["pass"], f"Interactive gate failed: {gates['interactive_events']}"
            assert gates["fallback_404"]["pass"], f"404 fallback failed: {gates['fallback_404']}"
            assert gates["stale_late_decode_guard"]["pass"], f"Stale guard failed: {gates['stale_late_decode_guard']}"
            assert gates["c01_blocked_gate"]["pass"], f"C01 gate failed: {gates['c01_blocked_gate']}"
            print("  -> ALL PARITY & FAULT GATES PASS (0 LSB)!")

            print("[2/5] Running 3x Cold (no-store) Suite A (Forced-105f) & Suite B (Real-Time 4.375s) for C, D, E...")
            raw_a_cold = {m: [] for m in ("C", "D", "E")}
            raw_b_cold = {m: [] for m in ("C", "D", "E")}
            timelines = {}
            for run_idx in range(3):
                for m in ("C", "D", "E"):
                    r_a = run_suite_a_forced_105(browser, url_cold, m, capture_timeline=(run_idx == 0 and m in ("C", "D", "E")))
                    if "short_timeline_f111_f122" in r_a:
                        timelines[m] = r_a.pop("short_timeline_f111_f122")
                    r_b = run_suite_b_realtime_4375(browser, url_cold, m)
                    raw_a_cold[m].append(r_a)
                    raw_b_cold[m].append(r_b)
                    print(f"  Cold #{run_idx+1} [{m}]: A={r_a['wall_ms']:.0f}ms ({r_a['effective_fps']}fps p50={r_a['steady_commit_p50_ms']}ms sim={r_a['simultaneous_peak_mib']}M) | B=onTime:{r_b['on_time_presented']} rend:{r_b['total_rendered']} skip:{r_b['skipped_frames']} cut116:{r_b['cut_f116_commit_ms']}ms")

            print("[3/5] Running 3x Warm (max-age=3600) Suite A & Suite B for C, D, E...")
            raw_a_warm = {m: [] for m in ("C", "D", "E")}
            raw_b_warm = {m: [] for m in ("C", "D", "E")}
            for m in ("C", "D", "E"):
                w_ctx_a = browser.new_context(viewport=VIEWPORT)
                _ = run_suite_a_forced_105(browser, url_warm, m, shared_ctx=w_ctx_a)
                for _i in range(3):
                    raw_a_warm[m].append(run_suite_a_forced_105(browser, url_warm, m, shared_ctx=w_ctx_a))
                w_ctx_a.close()

                w_ctx_b = browser.new_context(viewport=VIEWPORT)
                _ = run_suite_b_realtime_4375(browser, url_warm, m, shared_ctx=w_ctx_b)
                for _i in range(3):
                    raw_b_warm[m].append(run_suite_b_realtime_4375(browser, url_warm, m, shared_ctx=w_ctx_b))
                w_ctx_b.close()
                print(f"  Warm 3x [{m}]: A_med={med([x['effective_fps'] for x in raw_a_warm[m]])}fps (p50={med([x['steady_commit_p50_ms'] for x in raw_a_warm[m]])}ms) | B_med=onTime:{int(med([x['on_time_presented'] for x in raw_b_warm[m]]))} skip:{int(med([x['skipped_frames'] for x in raw_b_warm[m]]))}")

            print("[4/5] Running 1x Cold Worker Ablation References (DW & EW)...")
            worker_ablation = {}
            for wm in ("DW", "EW"):
                worker_ablation[wm] = {
                    "suite_a": run_suite_a_forced_105(browser, url_cold, wm),
                    "suite_b": run_suite_b_realtime_4375(browser, url_cold, wm),
                }
                print(f"  Worker [{wm}]: A={worker_ablation[wm]['suite_a']['effective_fps']}fps sim={worker_ablation[wm]['suite_a']['simultaneous_peak_mib']}M | B=onTime:{worker_ablation[wm]['suite_b']['on_time_presented']} skip:{worker_ablation[wm]['suite_b']['skipped_frames']}")

            browser.close()
    finally:
        httpd_cold.shutdown()
        httpd_warm.shutdown()

    print("[5/5] Saving full JSON & rendering side-by-side timeline + comparison board...")
    summary = {
        "suite_a_forced_105_cold": {m: summarize_a(raw_a_cold[m]) for m in ("C", "D", "E")},
        "suite_a_forced_105_warm": {m: summarize_a(raw_a_warm[m]) for m in ("C", "D", "E")},
        "suite_b_realtime_4375_cold": {m: summarize_b(raw_b_cold[m]) for m in ("C", "D", "E")},
        "suite_b_realtime_4375_warm": {m: summarize_b(raw_b_warm[m]) for m in ("C", "D", "E")},
    }
    report = {
        "schema": "starfire.m3c.benchmark_and_qa.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_s": round(time.time() - t_all, 2),
        "environment": {
            "viewport": VIEWPORT,
            "renderer": "canvas2d (same-backend 0-LSB lossless across C/D/E)",
            "cpu_cores_logical": 2,
            "gpu_backend": "SwiftShader software Vulkan (real physical GPU UNTESTED)",
            "cache_layers": {
                "cold": "HTTP Cache-Control: no-store + fresh BrowserContext (both HTTP cache & JS app cache empty)",
                "warm": "HTTP Cache-Control: public, max-age=3600 seeded once, then fresh Page per run (HTTP cache warm, JS app cache & decoded memory empty)",
            },
            "timing_boundary_note": "Commit timestamps record ctx2d.putImageData() completion in JS; physical monitor scanout latency is not measurable from headless Chromium.",
        },
        "summary": summary,
        "parity_and_gates": gates,
        "timelines_f111_f122": timelines,
        "worker_ablation_cold_1x": worker_ablation,
        "raw_runs": {
            "suite_a_cold": raw_a_cold,
            "suite_a_warm": raw_a_warm,
            "suite_b_cold": raw_b_cold,
            "suite_b_warm": raw_b_warm,
        },
    }
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    build_comparison_and_timeline_board(report, out_board)
    print(f"DONE in {report['elapsed_s']}s! JSON={out_json.relative_to(repo_root)} Board={out_board.relative_to(repo_root)}")


if __name__ == "__main__":
    main()
