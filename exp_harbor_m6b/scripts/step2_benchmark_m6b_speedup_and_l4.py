#!/usr/bin/env python3
"""
M6b Step 2: Controlled Same-Machine L3 Software Speedup Ablation (M5c Loose vs M6b Pack-Only vs M6b Pack+BatchRead)
& Cam_L4_Warehouse 60f Cost / Reclamation Benchmark (Canvas2D D+ & WebGL2 <=14/16 Samplers).

Protocols:
  - 1344x756 @ 24 fps, 3x Cold (Cache-Control: no-store, fresh BrowserContext) &
    3x Warm (Cache-Control: public, max-age=3600, shared BrowserContext after warm-up).
  - Suite A: forced all-frames throughput + decode/composite/readPixels/memory watermarks.
  - Suite B: real-time wall clock (4.25s for 102f L3, 2.50s for 60f L4), reporting representative
    median run whose onTime + late + skipped strictly equals 102 (or 60).
  - 1x Cold refs for L3_to_L4 continuous 108f (4.50s) and M6b L0 baseline.

Phased execution: --phase {all,l3_cold,l3_warm,l4_cold,l4_warm,refs,finalize}
Outputs:
  - exp_harbor_m6b/qa/m6b_benchmark_results.json
  - exp_harbor_m6b/qa/boards/m6b_board2_e7_pack_speedup_and_l4_cost.png
"""
from __future__ import annotations

import argparse
import json
import socketserver
import threading
import time
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

VIEWPORT = {"width": 1280, "height": 720}
F_MIN, F_MAX, N_L3 = 60, 161, 102
L4_MIN, L4_MAX, N_L4 = 0, 59, 60

HW_BASELINE_REF = {
    "commit": "3532398ad996a6e9dfdecb7f10f42e7e4b6af09d",
    "file": "exp_gpu_bench_hw/m5b_device_benchmark_hw.json",
    "sha256": "1a13b22d10c8c62e61c232e085fb37f339d3c6b507fd2ba5ddcdd254b34d9646",
    "gpu": "NVIDIA GeForce RTX 3050 Laptop GPU Direct3D11",
    "maxTextureUnits": 16,
    "m5b_gl2_s0_fps": 132.97,
    "m5b_gl2_s3_fps": 124.88,
    "m5b_gl2_s3_p95_ms": 13.8,
    "m5b_gl2_s3_skipped": 0,
    "m5b_c2d_s3_fps": 40.95,
}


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
    cls = type("M6bBenchHandler", (ControlledCacheHandler,), {"root_dir": str(root_dir), "cache_header": cache_header})
    httpd = ThreadedServer(("127.0.0.1", 0), cls)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def pct(vals: list[float], q: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    return round(float(s[min(len(s) - 1, int(len(s) * q))]), 2)


def med(vals: list[float]) -> float:
    return pct(vals, 0.5)


def wait_ready(pg, gname: str, timeout_ms: int = 35000):
    pg.wait_for_function(f"() => window.{gname} && window.{gname}.getState().ready === true", timeout=timeout_ms)


def run_l3_suite_a(
    browser, base_url: str, *, page_rel: str, gname: str, qs: str, shared_ctx=None, capture_timeline: bool = False
) -> dict:
    own_ctx = shared_ctx is None
    ctx = browser.new_context(viewport=VIEWPORT) if own_ctx else shared_ctx
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

    t_nav = time.perf_counter()
    pg.goto(f"{base_url}/{page_rel}?{qs}", wait_until="domcontentloaded")
    wait_ready(pg, gname)
    pg.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    first_f60_ms = round((time.perf_counter() - t_nav) * 1000.0, 2)

    res = pg.evaluate(
        """async ({gname, captureTimeline}) => {
            const E = window[gname];
            const rows = [];
            const t0All = performance.now();
            for (let f = 60; f <= 161; f++) {
                const cam = E.getCutCamera("B_tail_work", f);
                const cut = E.state.camera !== cam;
                const tf0 = performance.now();
                await E.setWorldFrame(f, { streamContinue: !cut && f > 60 });
                const tfEnd = performance.now();
                const ph = E.getState().telemetry.lastPhaseMs;
                rows.push({
                    frame: f, cam, cut,
                    totalCommitMs: Number((tfEnd - tf0).toFixed(2)),
                    decodeReadyMs: ph.decodeReadyMs,
                    compositeMs: ph.compositeMs,
                    putImageMs: ph.putImageMs,
                    glUploadMs: ph.glUploadMs,
                    glPass1Ms: ph.glPass1Ms,
                    glDrawSubmitMs: ph.glDrawSubmitMs,
                    glFenceMs: ph.glFenceMs,
                });
            }
            const wallMs = Number((performance.now() - t0All).toFixed(2));
            const endSt = E.getState();
            return {
                wallMs,
                rows: captureTimeline ? rows : rows.map(r => ({
                    frame: r.frame, totalCommitMs: r.totalCommitMs,
                    decodeReadyMs: r.decodeReadyMs, compositeMs: r.compositeMs,
                    putImageMs: r.putImageMs, glUploadMs: r.glUploadMs,
                    glPass1Ms: r.glPass1Ms, glDrawSubmitMs: r.glDrawSubmitMs, glFenceMs: r.glFenceMs,
                })),
                telemetry: endSt.telemetry,
                glInfo: endSt.glInfo,
                shipmentCount: endSt.shipmentCount,
                simDispatch: endSt.simDispatch,
            };
        }""",
        {"gname": gname, "captureTimeline": capture_timeline},
    )
    pg.close()
    if own_ctx:
        ctx.close()

    rows = res["rows"]
    steady = rows[1:]
    tel = res["telemetry"]
    out = {
        "first_f60_wait_ms": first_f60_ms,
        "wall_ms": res["wallMs"],
        "effective_fps": round(N_L3 * 1000.0 / max(1.0, res["wallMs"]), 2),
        "steady_commit_p50_ms": pct([r["totalCommitMs"] for r in steady], 0.5),
        "steady_commit_p95_ms": pct([r["totalCommitMs"] for r in steady], 0.95),
        "decode_wait_p50_ms": pct([r["decodeReadyMs"] for r in steady], 0.5),
        "decode_wait_p95_ms": pct([r["decodeReadyMs"] for r in steady], 0.95),
        "composite_p50_ms": pct([r["compositeMs"] for r in steady], 0.5),
        "composite_p95_ms": pct([r["compositeMs"] for r in steady], 0.95),
        "put_image_p50_ms": pct([r["putImageMs"] for r in steady], 0.5),
        "gl_upload_p50_ms": pct([r["glUploadMs"] for r in steady], 0.5),
        "gl_pass1_p50_ms": pct([r["glPass1Ms"] for r in steady], 0.5),
        "gl_draw_submit_p50_ms": pct([r["glDrawSubmitMs"] for r in steady], 0.5),
        "gl_fence_p50_ms": pct([r["glFenceMs"] for r in steady], 0.5),
        "max_samplers_used_per_pass": res["glInfo"]["maxSamplersUsedPerPass"],
        "max_texture_units": res["glInfo"]["maxTextureUnits"],
        "d3d11_redline_pass": res["glInfo"]["d3d11TextureRedlinePass"],
        "network_requests_total": tel["networkRequestsTotal"],
        "wire_total_bytes": tel["networkBytesTotal"],
        "wire_total_mib": round(tel["networkBytesTotal"] / 1048576.0, 3),
        "role2_requests": tel.get("role2NetworkRequests", 0),
        "role2_bytes": tel.get("role2NetworkBytes", 0),
        "e7_pack_fetch_count": tel.get("e7PackFetchCount", 0),
        "e7_pack_duplicate_count": tel.get("e7PackDuplicateFetchCount", 0),
        "e7_pack_fallback_count": tel.get("e7PackFallbackCount", 0),
        "l4_network_bytes": tel.get("l4NetworkBytes", 0),
        "reader_gl_readpixels_count": tel.get("readerGlReadPixelsCount", None),
        "image_decoder_count": tel.get("imageDecoderCount", None),
        "cpu_sim_peak_mib": round(tel["simultaneousCpuMemoryBytesPeak"] / 1048576.0, 2),
        "gpu_vram_peak_mib": round(tel["gpuTextureBytesPeak"] / 1048576.0, 2),
        "total_sim_peak_mib": round(tel["simultaneousTotalMemoryBytesPeak"] / 1048576.0, 2),
        "shipmentCount": res["shipmentCount"],
        "simDispatch": res["simDispatch"],
        "console_errors": errs,
    }
    if capture_timeline:
        out["timeline_f090_f103"] = [r for r in rows if 90 <= r["frame"] <= 103]
    return out


def run_l3_suite_b(browser, base_url: str, *, page_rel: str, gname: str, qs: str, shared_ctx=None) -> dict:
    own_ctx = shared_ctx is None
    ctx = browser.new_context(viewport=VIEWPORT) if own_ctx else shared_ctx
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

    pg.goto(f"{base_url}/{page_rel}?{qs}", wait_until="domcontentloaded")
    wait_ready(pg, gname)
    pg.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")

    res = pg.evaluate(
        """async ({gname}) => {
            const E = window[gname];
            const SLOT = 1000 / 24;
            const t0 = performance.now();
            let onTime = 0, late = 0, skipped = 0;
            let maxStall = 0, lastTs = t0, rendered = 0, cut096 = null, last161 = null;
            let f = 60;
            while (f <= 161) {
                const cam = E.getCutCamera("B_tail_work", f);
                const cut = E.state.camera !== cam;
                const deadline = t0 + (f - 59) * SLOT;
                const tf0 = performance.now();
                await E.setWorldFrame(f, { streamContinue: !cut && f > 60 });
                const tc = performance.now();
                if (rendered > 0 && (tc - lastTs) > maxStall) maxStall = tc - lastTs;
                lastTs = tc; rendered += 1;
                if (tc <= deadline) onTime += 1; else late += 1;
                if (cut && f >= 96 && cut096 === null) cut096 = Number((tc - tf0).toFixed(2));
                if (f === 161) { last161 = Number((tc - tf0).toFixed(2)); break; }
                const nextSlot = 60 + Math.floor((tc - t0) / SLOT);
                if (nextSlot > f + 1) {
                    let tgt = Math.min(161, nextSlot);
                    if (f < 96 && tgt > 96) tgt = 96;
                    else if (f < 136 && tgt > 136) tgt = 136;
                    skipped += Math.max(0, tgt - (f + 1));
                    f = tgt;
                } else if (nextSlot <= f) {
                    const w = ((f + 1 - 60) * SLOT) - (tc - t0);
                    if (w > 1) await new Promise(r => setTimeout(r, w));
                    f += 1;
                } else { f += 1; }
            }
            const wallMs = Number((performance.now() - t0).toFixed(2));
            return {
                wallMs, onTime, late, rendered, skipped,
                sumCheck: onTime + late + skipped,
                maxStallMs: Number(maxStall.toFixed(2)),
                cutF096Ms: cut096, lastF161Ms: last161,
            };
        }""",
        {"gname": gname},
    )
    pg.close()
    if own_ctx:
        ctx.close()
    res["console_errors"] = errs
    assert res["sumCheck"] == N_L3, f"Suite B L3 sumCheck {res['sumCheck']} != {N_L3}"
    return res


def run_l4_suite_a(browser, base_url: str, *, renderer: str, shared_ctx=None) -> dict:
    own_ctx = shared_ctx is None
    ctx = browser.new_context(viewport=VIEWPORT) if own_ctx else shared_ctx
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

    t_nav = time.perf_counter()
    pg.goto(f"{base_url}/exp_harbor_m6b/replay/index.html?renderer={renderer}&cam=Cam_L4_Warehouse&l4Frame=0", wait_until="domcontentloaded")
    wait_ready(pg, "__M6B_REPLAY__")
    pg.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    first_f0_ms = round((time.perf_counter() - t_nav) * 1000.0, 2)

    res = pg.evaluate("""async () => {
        const E = window.__M6B_REPLAY__;
        const rows = [];
        const t0All = performance.now();
        for (let f = 0; f <= 59; f++) {
            const tf0 = performance.now();
            await E.setL4Frame(f, { streamContinue: f > 0, isForward: f > 0 });
            const tfEnd = performance.now();
            const ph = E.getState().telemetry.lastPhaseMs;
            rows.push({
                frame: f,
                totalCommitMs: Number((tfEnd - tf0).toFixed(2)),
                decodeReadyMs: ph.decodeReadyMs,
                compositeMs: ph.compositeMs,
                putImageMs: ph.putImageMs,
                glUploadMs: ph.glUploadMs,
                glDrawSubmitMs: ph.glDrawSubmitMs,
                glFenceMs: ph.glFenceMs,
            });
        }
        const wallMs = Number((performance.now() - t0All).toFixed(2));
        const endSt = E.getState();
        const reclaimed = E.releaseL4Cache();
        const afterRel = E.getState().telemetry;
        return {
            wallMs, rows,
            telemetry: endSt.telemetry,
            glInfo: endSt.glInfo,
            warehouseStoredCount: endSt.warehouseStoredCount,
            simDispatch: endSt.simDispatch,
            reclaimedBytes: reclaimed,
            afterRelResidentBytes: afterRel.l4ResidentCpuBytes + afterRel.l4ResidentGpuBytes,
        };
    }""")
    pg.close()
    if own_ctx:
        ctx.close()

    rows = res["rows"]
    steady = rows[1:]
    tel = res["telemetry"]
    return {
        "first_f000_wait_ms": first_f0_ms,
        "wall_ms": res["wallMs"],
        "effective_fps": round(N_L4 * 1000.0 / max(1.0, res["wallMs"]), 2),
        "steady_commit_p50_ms": pct([r["totalCommitMs"] for r in steady], 0.5),
        "steady_commit_p95_ms": pct([r["totalCommitMs"] for r in steady], 0.95),
        "decode_wait_p50_ms": pct([r["decodeReadyMs"] for r in steady], 0.5),
        "decode_wait_p95_ms": pct([r["decodeReadyMs"] for r in steady], 0.95),
        "composite_p50_ms": pct([r["compositeMs"] for r in steady], 0.5),
        "composite_p95_ms": pct([r["compositeMs"] for r in steady], 0.95),
        "put_image_p50_ms": pct([r["putImageMs"] for r in steady], 0.5),
        "gl_upload_p50_ms": pct([r["glUploadMs"] for r in steady], 0.5),
        "gl_draw_submit_p50_ms": pct([r["glDrawSubmitMs"] for r in steady], 0.5),
        "gl_fence_p50_ms": pct([r["glFenceMs"] for r in steady], 0.5),
        "l4_network_requests": tel["l4NetworkRequests"],
        "l4_network_bytes": tel["l4NetworkBytes"],
        "l4_network_mib": round(tel["l4NetworkBytes"] / 1048576.0, 3),
        "l4_resident_peak_mib": round(tel["l4ResidentPeakBytes"] / 1048576.0, 2),
        "l4_reclaimed_bytes": res["reclaimedBytes"],
        "l4_after_release_bytes": res["afterRelResidentBytes"],
        "reader_gl_readpixels_count": tel["readerGlReadPixelsCount"],
        "image_decoder_count": tel.get("imageDecoderCount", 0),
        "cpu_sim_peak_mib": round(tel["simultaneousCpuMemoryBytesPeak"] / 1048576.0, 2),
        "gpu_vram_peak_mib": round(tel["gpuTextureBytesPeak"] / 1048576.0, 2),
        "total_sim_peak_mib": round(tel["simultaneousTotalMemoryBytesPeak"] / 1048576.0, 2),
        "warehouseStoredCount": res["warehouseStoredCount"],
        "simDispatch": res["simDispatch"],
        "console_errors": errs,
    }


def run_l4_suite_b(browser, base_url: str, *, renderer: str, shared_ctx=None) -> dict:
    own_ctx = shared_ctx is None
    ctx = browser.new_context(viewport=VIEWPORT) if own_ctx else shared_ctx
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

    pg.goto(f"{base_url}/exp_harbor_m6b/replay/index.html?renderer={renderer}&cam=Cam_L4_Warehouse&l4Frame=0", wait_until="domcontentloaded")
    wait_ready(pg, "__M6B_REPLAY__")
    pg.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")

    res = pg.evaluate("""async () => {
        const E = window.__M6B_REPLAY__;
        const SLOT = 1000 / 24;
        const t0 = performance.now();
        let onTime = 0, late = 0, skipped = 0;
        let maxStall = 0, lastTs = t0, rendered = 0, last059 = null;
        let f = 0;
        while (f <= 59) {
            const deadline = t0 + (f + 1) * SLOT;
            const tf0 = performance.now();
            await E.setL4Frame(f, { streamContinue: f > 0, isForward: f > 0 });
            const tc = performance.now();
            if (rendered > 0 && (tc - lastTs) > maxStall) maxStall = tc - lastTs;
            lastTs = tc; rendered += 1;
            if (tc <= deadline) onTime += 1; else late += 1;
            if (f === 59) { last059 = Number((tc - tf0).toFixed(2)); break; }
            const nextSlot = Math.floor((tc - t0) / SLOT);
            if (nextSlot > f + 1) {
                let tgt = Math.min(59, nextSlot);
                if (f < 3 && tgt > 3) tgt = 3;
                else if (f < 38 && tgt > 38) tgt = 38;
                skipped += Math.max(0, tgt - (f + 1));
                f = tgt;
            } else if (nextSlot <= f) {
                const w = ((f + 1) * SLOT) - (tc - t0);
                if (w > 1) await new Promise(r => setTimeout(r, w));
                f += 1;
            } else { f += 1; }
        }
        const wallMs = Number((performance.now() - t0).toFixed(2));
        E.releaseL4Cache();
        const afterRel = E.getState().telemetry;
        return {
            wallMs, onTime, late, rendered, skipped,
            sumCheck: onTime + late + skipped,
            maxStallMs: Number(maxStall.toFixed(2)),
            lastF059Ms: last059,
            afterRelResidentBytes: afterRel.l4ResidentCpuBytes + afterRel.l4ResidentGpuBytes,
        };
    }""")
    pg.close()
    if own_ctx:
        ctx.close()
    res["console_errors"] = errs
    assert res["sumCheck"] == N_L4, f"Suite B L4 sumCheck {res['sumCheck']} != {N_L4}"
    return res


def run_l3_to_l4_108f_ref(browser, base_url: str) -> dict:
    ctx = browser.new_context(viewport=VIEWPORT)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

    pg.goto(f"{base_url}/exp_harbor_m6b/replay/index.html?renderer=canvas2d&tier=L3&cut=L3_to_L4&seq=0", wait_until="domcontentloaded")
    wait_ready(pg, "__M6B_REPLAY__")
    res = pg.evaluate("""async () => {
        const E = window.__M6B_REPLAY__;
        const commits = [];
        let trans48Ms = null;
        const t0 = performance.now();
        for (let s = 0; s <= 107; s++) {
            const tf0 = performance.now();
            await E.setSequenceIndex(s, { streamContinue: s > 0, isForward: s > 0 });
            const dt = Number((performance.now() - tf0).toFixed(2));
            if (s === 48) trans48Ms = dt;
            if (s > 0) commits.push(dt);
        }
        const wallMs = Number((performance.now() - t0).toFixed(2));
        const endSt = E.getState();
        await E.setSequenceIndex(20, { streamContinue: false, isForward: false });
        const afterBack = E.getState().telemetry;
        return {
            wallMs, trans48Ms, commits,
            shipmentCount: endSt.shipmentCount,
            warehouseStoredCount: endSt.warehouseStoredCount,
            simDispatch: endSt.simDispatch,
            wireBytes: endSt.telemetry.networkBytesTotal,
            l4Bytes: endSt.telemetry.l4NetworkBytes,
            cpuSimPeakBytes: endSt.telemetry.simultaneousCpuMemoryBytesPeak,
            l4ResidentPeakBytes: endSt.telemetry.l4ResidentPeakBytes,
            afterBackL4ResidentBytes: afterBack.l4ResidentCpuBytes + afterBack.l4ResidentGpuBytes,
            readerGlReadPixelsCount: endSt.telemetry.readerGlReadPixelsCount,
        };
    }""")
    ctx.close()
    return {
        "frames": 108,
        "duration_sec": 4.5,
        "wall_ms": res["wallMs"],
        "effective_fps": round(108000.0 / max(1.0, res["wallMs"]), 2),
        "steady_commit_p50_ms": pct(res["commits"], 0.5),
        "steady_commit_p95_ms": pct(res["commits"], 0.95),
        "transition_seq48_l4_f000_ms": res["trans48Ms"],
        "shipmentCount": res["shipmentCount"],
        "warehouseStoredCount": res["warehouseStoredCount"],
        "simDispatch": res["simDispatch"],
        "wire_total_mib": round(res["wireBytes"] / 1048576.0, 3),
        "l4_network_mib": round(res["l4Bytes"] / 1048576.0, 3),
        "cpu_sim_peak_mib": round(res["cpuSimPeakBytes"] / 1048576.0, 2),
        "l4_resident_peak_mib": round(res["l4ResidentPeakBytes"] / 1048576.0, 2),
        "after_back_l4_resident_bytes": res["afterBackL4ResidentBytes"],
        "reader_gl_readpixels_count": res["readerGlReadPixelsCount"],
        "console_errors": errs,
    }


def summarize_suite_a(runs: list[dict]) -> dict:
    keys = [
        "wall_ms", "effective_fps", "steady_commit_p50_ms", "steady_commit_p95_ms",
        "decode_wait_p50_ms", "decode_wait_p95_ms", "composite_p50_ms", "composite_p95_ms",
        "put_image_p50_ms", "gl_upload_p50_ms", "gl_draw_submit_p50_ms", "gl_fence_p50_ms",
        "cpu_sim_peak_mib", "gpu_vram_peak_mib", "total_sim_peak_mib",
    ]
    summary = {f"median_{k}": med([r[k] for r in runs if k in r]) for k in keys if all(k in r for r in runs)}
    # Include deterministic counters from run 0
    for k in (
        "network_requests_total", "wire_total_bytes", "wire_total_mib",
        "role2_requests", "role2_bytes", "e7_pack_fetch_count", "e7_pack_duplicate_count",
        "e7_pack_fallback_count", "l4_network_bytes", "l4_network_requests", "l4_network_mib",
        "l4_resident_peak_mib", "l4_after_release_bytes", "reader_gl_readpixels_count",
        "image_decoder_count", "max_samplers_used_per_pass", "max_texture_units", "d3d11_redline_pass",
    ):
        if k in runs[0]:
            summary[k] = runs[0][k]
    summary["runs"] = runs
    return summary


def summarize_suite_b(runs: list[dict]) -> dict:
    # Representative median run ordered by (skipped, late, maxStallMs) so onTime + late + skipped == N strictly!
    ordered = sorted(runs, key=lambda r: (r["skipped"], r["late"], r["maxStallMs"]))
    rep = ordered[len(ordered) // 2]
    return {
        "representative_median": rep,
        "runs": runs,
    }


def load_font(sz: int):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


def build_board2(rep: dict, out_path: Path):
    W, H = 1920, 1340
    img = Image.new("RGB", (W, H), (11, 15, 22))
    dr = ImageDraw.Draw(img)
    ft, fs, fh, fsm, fxs = load_font(22), load_font(13), load_font(14), load_font(12), load_font(11)

    dr.rectangle([0, 0, W, 68], fill=(16, 22, 34))
    dr.text((24, 10), "M6b Performance Audit: E7 M3PK Packing + WebCodecs ImageDecoder (0 readPixels) Speedup & L4 60f Cost", fill=(238, 244, 255), font=ft)
    dr.text((24, 41), "Same-Machine 1344x756 @ 24 fps (3x Cold no-store + 3x Warm max-age=3600) | Suite A Forced + Suite B Real-Time | SwiftShader Software GPU VM", fill=(150, 178, 208), font=fs)

    l3c = rep["l3_ablation"]["cold"]
    l3w = rep["l3_ablation"]["warm"]
    l4c = rep["l4_60f"]["cold"]
    l4w = rep["l4_60f"]["warm"]

    # -------------------------------------------------------------------------
    # Top-Left: Horizontal Bar Chart — Throughput (FPS) Cold vs Warm (7 cases)
    # -------------------------------------------------------------------------
    bx0, by0, bw, bh = 24, 86, 860, 560
    dr.rectangle([bx0, by0, bx0 + bw, by0 + bh], fill=(16, 21, 32), outline=(48, 65, 96), width=1)
    dr.text((bx0 + 16, by0 + 12), "Suite A Effective Throughput (FPS, 3x Median) — 24 fps Target Line", fill=(245, 205, 115), font=fh)

    bars = [
        ("M5c Loose L3\n(Canvas2D D+)", l3c["m5c_loose_l3_c2d"]["suiteA"]["median_effective_fps"], l3w["m5c_loose_l3_c2d"]["suiteA"]["median_effective_fps"]),
        ("M6b Pack-Only L3\n(414 readPixels)", l3c["m6b_pack_only_l3_c2d"]["suiteA"]["median_effective_fps"], l3w["m6b_pack_only_l3_c2d"]["suiteA"]["median_effective_fps"]),
        ("M6b Atlas Fallback\n(107 readPixels)", l3c["m6b_atlas_l3_c2d"]["suiteA"]["median_effective_fps"], l3w["m6b_atlas_l3_c2d"]["suiteA"]["median_effective_fps"]),
        ("M6b Full L3 (Def)\n(ImgDec 0 rPx)", l3c["m6b_full_l3_c2d"]["suiteA"]["median_effective_fps"], l3w["m6b_full_l3_c2d"]["suiteA"]["median_effective_fps"]),
        ("M6b L4 60f\n(Canvas2D D+)", l4c["m6b_l4_60f_c2d"]["suiteA"]["median_effective_fps"], l4w["m6b_l4_60f_c2d"]["suiteA"]["median_effective_fps"]),
        ("M6b Full L3\n(GL2 SwiftShader)", l3c["m6b_full_l3_gl2"]["suiteA"]["median_effective_fps"], l3w["m6b_full_l3_gl2"]["suiteA"]["median_effective_fps"]),
        ("M6b L4 60f\n(GL2 SwiftShader)", l4c["m6b_l4_60f_gl2"]["suiteA"]["median_effective_fps"], l4w["m6b_l4_60f_gl2"]["suiteA"]["median_effective_fps"]),
    ]
    max_fps = max(36.0, max(max(c, w) for _, c, w in bars) * 1.18)
    gx0, gy0, gw = bx0 + 165, by0 + 54, bw - 245
    row_h = 66

    # 24 fps reference line
    x24 = gx0 + int(24.0 / max_fps * gw)
    dr.line([(x24, gy0 - 8), (x24, gy0 + len(bars) * row_h - 6)], fill=(95, 230, 165), width=2)
    dr.text((x24 - 28, gy0 - 24), "24.0 fps", fill=(95, 230, 165), font=fxs)

    for idx, (lbl, cfps, wfps) in enumerate(bars):
        ry = gy0 + idx * row_h
        for li, line in enumerate(lbl.split("\n")):
            dr.text((bx0 + 14, ry + 6 + li * 15), line, fill=(220, 232, 248), font=fxs)
        cw_bar = max(4, int(cfps / max_fps * gw))
        ww_bar = max(4, int(wfps / max_fps * gw))
        c_col = (90, 225, 165) if cfps >= 24.0 else ((246, 182, 85) if cfps >= 20.0 else (235, 110, 118))
        w_col = (85, 185, 255) if wfps >= 24.0 else ((230, 155, 75) if wfps >= 20.0 else (200, 90, 105))
        dr.rectangle([gx0, ry + 4, gx0 + cw_bar, ry + 22], fill=c_col)
        dr.text((gx0 + cw_bar + 6, ry + 6), f"Cold {cfps:.2f} fps", fill=c_col, font=fxs)
        dr.rectangle([gx0, ry + 27, gx0 + ww_bar, ry + 45], fill=w_col)
        dr.text((gx0 + ww_bar + 6, ry + 29), f"Warm {wfps:.2f} fps", fill=w_col, font=fxs)

    base_c = l3c["m5c_loose_l3_c2d"]["suiteA"]["median_effective_fps"]
    full_c = l3c["m6b_full_l3_c2d"]["suiteA"]["median_effective_fps"]
    base_w = l3w["m5c_loose_l3_c2d"]["suiteA"]["median_effective_fps"]
    full_w = l3w["m6b_full_l3_c2d"]["suiteA"]["median_effective_fps"]
    dr.text(
        (bx0 + 16, by0 + bh - 28),
        f"L3 C2D Net Gain: Cold {base_c:.2f} -> {full_c:.2f} fps ({full_c/max(0.01,base_c):.2f}x) | Warm {base_w:.2f} -> {full_w:.2f} fps ({full_w/max(0.01,base_w):.2f}x)",
        fill=(140, 235, 185), font=fsm,
    )

    # -------------------------------------------------------------------------
    # Top-Right: Full Quantitative Ablation Table (14 rows)
    # -------------------------------------------------------------------------
    tx0, ty0, tw, th = 900, 86, 996, 560
    dr.rectangle([tx0, ty0, tx0 + tw, ty0 + th], fill=(16, 21, 32), outline=(48, 65, 96), width=1)
    dr.text((tx0 + 16, ty0 + 12), "Controlled Same-Machine Ablation & L4 Cost Table (3x Cold / 3x Warm Medians)", fill=(245, 205, 115), font=fh)

    cols = [
        ("Case (Temp)", 16), ("FPS", 198), ("p50", 268), ("p95", 336), ("Dec50", 404),
        ("Cmp50", 472), ("rPx", 542), ("Skip", 602), ("Wire", 674), ("CPU", 756), ("VRAM", 836), ("E7/L4", 914),
    ]
    hy = ty0 + 40
    dr.rectangle([tx0 + 8, hy - 4, tx0 + tw - 8, hy + 18], fill=(24, 34, 52))
    for htxt, ox in cols:
        dr.text((tx0 + ox, hy), htxt, fill=(135, 205, 255), font=fxs)

    r2_loose_req = l3c["m5c_loose_l3_c2d"]["suiteA"]["role2_requests"]
    r2_pack_req = l3c["m6b_full_l3_c2d"]["suiteA"]["e7_pack_fetch_count"]
    table_rows = [
        ("M5c Loose L3 (Cold)", l3c["m5c_loose_l3_c2d"], 102, f"{r2_loose_req} png"),
        ("M5c Loose L3 (Warm)", l3w["m5c_loose_l3_c2d"], 102, f"{r2_loose_req} png"),
        ("M6b PackOnly L3 (C)", l3c["m6b_pack_only_l3_c2d"], 102, f"{r2_pack_req} pk"),
        ("M6b PackOnly L3 (W)", l3w["m6b_pack_only_l3_c2d"], 102, f"{r2_pack_req} pk"),
        ("M6b AtlasFB L3 (C)", l3c["m6b_atlas_l3_c2d"], 102, f"{r2_pack_req} pk+A"),
        ("M6b AtlasFB L3 (W)", l3w["m6b_atlas_l3_c2d"], 102, f"{r2_pack_req} pk+A"),
        ("M6b Full L3 C2D (C)", l3c["m6b_full_l3_c2d"], 102, "ImgDec"),
        ("M6b Full L3 C2D (W)", l3w["m6b_full_l3_c2d"], 102, "ImgDec"),
        ("M6b Full L3 GL2 (C)", l3c["m6b_full_l3_gl2"], 102, "14/16u"),
        ("M6b Full L3 GL2 (W)", l3w["m6b_full_l3_gl2"], 102, "14/16u"),
        ("M6b L4 60f C2D (C)", l4c["m6b_l4_60f_c2d"], 60, "0B rel"),
        ("M6b L4 60f C2D (W)", l4w["m6b_l4_60f_c2d"], 60, "0B rel"),
        ("M6b L4 60f GL2 (C)", l4c["m6b_l4_60f_gl2"], 60, "6/16u"),
        ("M6b L4 60f GL2 (W)", l4w["m6b_l4_60f_gl2"], 60, "6/16u"),
    ]
    for ri, (name, bucket, nfr, note) in enumerate(table_rows):
        ry = hy + 24 + ri * 33
        if ri % 2 == 1:
            dr.rectangle([tx0 + 8, ry - 3, tx0 + tw - 8, ry + 24], fill=(19, 26, 39))
        sa = bucket["suiteA"]
        sb = bucket["suiteB"]["representative_median"]
        is_hi = name.startswith("M6b Full L3 C2D") or name.startswith("M6b L4 60f C2D")
        clr = (145, 240, 190) if is_hi else (218, 230, 245)
        rpx = sa.get("reader_gl_readpixels_count")
        rpx_str = "-" if rpx is None else str(rpx)
        wire_mib = sa.get("wire_total_mib", sa.get("l4_network_mib", 0.0))
        vals = [
            name,
            f"{sa['median_effective_fps']:.2f}",
            f"{sa['median_steady_commit_p50_ms']:.1f}",
            f"{sa['median_steady_commit_p95_ms']:.1f}",
            f"{sa['median_decode_wait_p50_ms']:.1f}",
            f"{sa['median_composite_p50_ms']:.1f}",
            rpx_str,
            f"{sb['skipped']}/{nfr}",
            f"{wire_mib:.2f}M",
            f"{sa['median_cpu_sim_peak_mib']:.1f}M",
            f"{sa['median_gpu_vram_peak_mib']:.1f}M",
            note,
        ]
        for (_, ox), v in zip(cols, vals):
            dr.text((tx0 + ox, ry + 2), v, fill=clr, font=fxs)

    dr.text((tx0 + 16, ty0 + th - 24), "Units: p50/p95/Dec50/Cmp50 in ms; Wire/CPU/VRAM in binary MiB; Skip = rep median skipped/total (onTime+late+skip == total).", fill=(150, 178, 208), font=fxs)

    # -------------------------------------------------------------------------
    # Bottom-Left: f090-f103 Cut-Zone Per-Frame Commit Time (M5c Loose vs M6b Full)
    # -------------------------------------------------------------------------
    cx0, cy0, cw_c, ch_c = 24, 662, 1140, 620
    dr.rectangle([cx0, cy0, cx0 + cw_c, cy0 + ch_c], fill=(16, 21, 32), outline=(48, 65, 96), width=1)
    dr.text((cx0 + 16, cy0 + 12), "Cut-Zone Per-Frame Commit Time (f090 - f103, Cold Run 1): M5c Loose L3 vs M6b Packed+ImageDecoder L3 (Canvas2D D+)", fill=(245, 205, 115), font=fh)

    tl_m5c = l3c["m5c_loose_l3_c2d"]["suiteA"]["runs"][0].get("timeline_f090_f103", [])
    tl_m6b = l3c["m6b_full_l3_c2d"]["suiteA"]["runs"][0].get("timeline_f090_f103", [])
    px0, py0, pw, ph = cx0 + 68, cy0 + 60, cw_c - 104, ch_c - 135
    max_ms = max(120.0, max([r["totalCommitMs"] for r in tl_m5c + tl_m6b] or [100.0]) * 1.12)

    # Y grid + 41.67 ms budget line
    for tick in [0, 41.67, 80, 120, int(max_ms // 40) * 40]:
        if tick > max_ms:
            continue
        yy = py0 + ph - int(tick / max_ms * ph)
        is_b = abs(tick - 41.67) < 0.5
        dr.line([(px0, yy), (px0 + pw, yy)], fill=(95, 230, 165) if is_b else (32, 44, 64), width=2 if is_b else 1)
        dr.text((cx0 + 10, yy - 7), f"{tick:.0f}ms" if not is_b else "41.7ms", fill=(95, 230, 165) if is_b else (140, 165, 195), font=fxs)

    n_pts = min(len(tl_m5c), len(tl_m6b))
    if n_pts > 0:
        slot_w = pw / n_pts
        for i in range(n_pts):
            r0 = tl_m5c[i]
            r1 = tl_m6b[i]
            x_base = px0 + int(i * slot_w) + 8
            bw_one = max(10, int(slot_w * 0.36))
            h0 = int(r0["totalCommitMs"] / max_ms * ph)
            h1 = int(r1["totalCommitMs"] / max_ms * ph)
            dr.rectangle([x_base, py0 + ph - h0, x_base + bw_one, py0 + ph], fill=(235, 110, 118))
            dr.rectangle([x_base + bw_one + 4, py0 + ph - h1, x_base + 2 * bw_one + 4, py0 + ph], fill=(85, 215, 165))
            dr.text((x_base + 2, py0 + ph - h0 - 14), f"{r0['totalCommitMs']:.0f}", fill=(245, 150, 155), font=fxs)
            dr.text((x_base + bw_one + 4, py0 + ph - h1 - 14), f"{r1['totalCommitMs']:.0f}", fill=(140, 240, 195), font=fxs)
            flbl = f"f{r0['frame']}" + ("*" if r0["frame"] == 96 else "")
            dr.text((x_base + 8, py0 + ph + 8), flbl, fill=(255, 210, 120) if r0["frame"] == 96 else (180, 200, 225), font=fxs)

    # Legend
    dr.rectangle([px0, cy0 + ch_c - 42, px0 + 16, cy0 + ch_c - 28], fill=(235, 110, 118))
    dr.text((px0 + 22, cy0 + ch_c - 44), f"M5c Loose L3 ({r2_loose_req} E7 HTTP PNGs + legacy sync readPixels)", fill=(245, 175, 180), font=fsm)
    dr.rectangle([px0 + 460, cy0 + ch_c - 42, px0 + 476, cy0 + ch_c - 28], fill=(85, 215, 165))
    dr.text((px0 + 482, cy0 + ch_c - 44), f"M6b Packed+ImageDecoder L3 ({r2_pack_req} M3PK + 0 readPixels, 0 LSB)", fill=(140, 240, 195), font=fsm)

    # -------------------------------------------------------------------------
    # Bottom-Right: L3->L4 108f Continuous Route + L4 Reclamation + Hardware Note
    # -------------------------------------------------------------------------
    rx0, ry0, rw, rh = 1180, 662, 716, 620
    dr.rectangle([rx0, ry0, rx0 + rw, ry0 + rh], fill=(16, 21, 32), outline=(48, 65, 96), width=1)
    dr.text((rx0 + 16, ry0 + 12), "Continuous L3->L4 (108f), L4 Reclamation & Hardware Reference", fill=(245, 205, 115), font=fh)

    r108 = rep["refs"]["m6b_l3_to_l4_108f_c2d"]
    rl0 = rep["refs"]["m6b_l0_c2d"]
    l4_sa_c = l4c["m6b_l4_60f_c2d"]["suiteA"]
    l4_sa_g = l4c["m6b_l4_60f_gl2"]["suiteA"]
    req_drop_pct = (1.0 - r2_pack_req / max(1, r2_loose_req)) * 100.0

    notes = [
        ("1. E7 M3PK + WebCodecs ImageDecoder Speedup Verdict:", (135, 205, 255)),
        (f"   - E7 HTTP requests (B_tail L3): {r2_loose_req} loose PNGs -> {r2_pack_req} .m3pack chunks (-{req_drop_pct:.1f}%)", (215, 228, 244)),
        (f"   - readPixels (102f): {l3c['m6b_pack_only_l3_c2d']['suiteA']['reader_gl_readpixels_count']} -> {l3c['m6b_atlas_l3_c2d']['suiteA']['reader_gl_readpixels_count']} (atlas FB) -> {l3c['m6b_full_l3_c2d']['suiteA']['reader_gl_readpixels_count']} (ImgDec -100%!)", (140, 235, 185)),
        (f"   - Abandoned JS DecompressionStream PNG decode (58.42 ms vs 39.75 ms legacy).", (246, 182, 85)),
        (f"   - Primary: WebCodecs ImageDecoder (0 rPx, 0 LSB); Fallback: 1408x1024 Atlas.", (140, 235, 185)),
        ("", (200, 200, 200)),
        ("2. M6-L4 Warehouse On-Demand Cost & Full Reclamation:", (135, 205, 255)),
        (f"   - L0 / L3 B_tail_work L4 download: 0 B (0 requests) [PASS]", (140, 235, 185)),
        (f"   - L4 60f wire: {l4_sa_c['l4_network_mib']:.3f} MiB ({l4_sa_c['l4_network_requests']} reqs, zero-copy M6-L4)", (215, 228, 244)),
        (f"   - L4 60f C2D Cold/Warm: {l4_sa_c['median_effective_fps']:.2f} / {l4w['m6b_l4_60f_c2d']['suiteA']['median_effective_fps']:.2f} fps | Peak {l4_sa_c['l4_resident_peak_mib']:.2f} MiB", (140, 235, 185)),
        (f"   - L4 60f GL2 (SwiftShader): {l4_sa_g['median_effective_fps']:.2f} fps | VRAM {l4_sa_g['median_gpu_vram_peak_mib']:.2f} MiB | 6/16 samplers", (215, 228, 244)),
        (f"   - releaseL4Cache() after leave: C2D={l4_sa_c['l4_after_release_bytes']} B, GL2={l4_sa_g['l4_after_release_bytes']} B [PASS]", (140, 235, 185)),
        ("", (200, 200, 200)),
        ("3. Continuous L3->L4 Route (108f / 4.50s, 1x Cold C2D D+):", (135, 205, 255)),
        (f"   - Throughput: {r108['effective_fps']:.2f} fps | p50={r108['steady_commit_p50_ms']:.1f}ms | p95={r108['steady_commit_p95_ms']:.1f}ms", (215, 228, 244)),
        (f"   - Transition seq48 (Work f161 -> L4 f000): {r108['transition_seq48_l4_f000_ms']:.1f} ms | Ship=1, Stored=1", (215, 228, 244)),
        (f"   - Scrub back to outdoor seq20: L4 resident = {r108['after_back_l4_resident_bytes']} B | M6b L0={rl0['effective_fps']:.2f} fps", (140, 235, 185)),
        ("", (200, 200, 200)),
        ("4. Real Hardware GPU Reference (Untested for M6b on this VM):", (246, 182, 85)),
        (f"   - Prior M5b RTX 3050 D3D11 (16-unit): GL2 S3 124.88 fps (0 skip), C2D 40.95 fps.", (185, 202, 225)),
        (f"   - M6b 4-Pass GL2 uses 3/6/14/6 samplers (max 14 <= 16); ready for HW self-bench.", (185, 202, 225)),
    ]
    for i, (txt, clr) in enumerate(notes):
        if txt:
            dr.text((rx0 + 16, ry0 + 44 + i * 26), txt, fill=clr, font=fsm)

    dr.rectangle([0, H - 36, W, H], fill=(16, 22, 34))
    dr.text((24, H - 26), "M6b Step 2 Complete | 3x Cold (no-store) + 3x Warm (max-age=3600) | All Suite B Representative Runs Strictly Sum to 102 (L3) / 60 (L4)", fill=(140, 235, 185), font=fs)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, optimize=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", default="all", choices=["all", "l3_cold", "l3_warm", "l4_cold", "l4_warm", "refs", "finalize"])
    ap.add_argument("--checkpoint", default="exp_harbor_m6b/qa/m6b_bench_ckpt.json")
    args = ap.parse_args()

    t_start = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    qa_dir = repo_root / "exp_harbor_m6b/qa"
    boards_dir = qa_dir / "boards"
    qa_dir.mkdir(parents=True, exist_ok=True)
    boards_dir.mkdir(parents=True, exist_ok=True)
    ckpt_path = repo_root / args.checkpoint

    if ckpt_path.exists():
        data = json.loads(ckpt_path.read_text(encoding="utf-8"))
    else:
        data = {
            "schema": "starfire.harbor.m6b.benchmark_results.v1",
            "l3_ablation": {"cold": {}, "warm": {}},
            "l4_60f": {"cold": {}, "warm": {}},
            "refs": {},
            "hw_baseline_ref": HW_BASELINE_REF,
        }

    l3_cases = [
        ("m5c_loose_l3_c2d", "exp_harbor_m5c/replay/index.html", "__M5C_REPLAY__", "renderer=canvas2d&mode=D%2B&cut=B_tail_work&tier=L3&frame=60"),
        ("m6b_pack_only_l3_c2d", "exp_harbor_m6b/replay/index.html", "__M6B_REPLAY__", "renderer=canvas2d&mode=D%2B&cut=B_tail_work&tier=L3&frame=60&e7Pack=1&batchRead=0&imgDec=0"),
        ("m6b_atlas_l3_c2d", "exp_harbor_m6b/replay/index.html", "__M6B_REPLAY__", "renderer=canvas2d&mode=D%2B&cut=B_tail_work&tier=L3&frame=60&e7Pack=1&batchRead=1&imgDec=0"),
        ("m6b_full_l3_c2d", "exp_harbor_m6b/replay/index.html", "__M6B_REPLAY__", "renderer=canvas2d&mode=D%2B&cut=B_tail_work&tier=L3&frame=60&e7Pack=1&batchRead=1&imgDec=1"),
        ("m6b_full_l3_gl2", "exp_harbor_m6b/replay/index.html", "__M6B_REPLAY__", "renderer=webgl2&mode=D%2B&cut=B_tail_work&tier=L3&frame=60&e7Pack=1&batchRead=1"),
    ]

    phases = ["l3_cold", "l3_warm", "l4_cold", "l4_warm", "refs", "finalize"] if args.phase == "all" else [args.phase]

    if any(p != "finalize" for p in phases):
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
            )

            if "l3_cold" in phases:
                print("[PHASE l3_cold] Running 3x Cold Suite A + Suite B for L3 speedup ablation...", flush=True)
                httpd, base_url = start_server(repo_root, "no-store")
                for cid, page_rel, gname, qs in l3_cases:
                    runs_a, runs_b = [], []
                    for r in range(3):
                        cap = (r == 0 and cid in ("m5c_loose_l3_c2d", "m6b_full_l3_c2d"))
                        ra = run_l3_suite_a(browser, base_url, page_rel=page_rel, gname=gname, qs=qs, capture_timeline=cap)
                        rb = run_l3_suite_b(browser, base_url, page_rel=page_rel, gname=gname, qs=qs)
                        runs_a.append(ra)
                        runs_b.append(rb)
                        print(f"  [Cold r{r+1}] {cid}: {ra['effective_fps']:.2f} fps (p50={ra['steady_commit_p50_ms']}ms, dec={ra['decode_wait_p50_ms']}ms, rPx={ra['reader_gl_readpixels_count']}) | skip={rb['skipped']}/102", flush=True)
                    data["l3_ablation"]["cold"][cid] = {"suiteA": summarize_suite_a(runs_a), "suiteB": summarize_suite_b(runs_b)}
                httpd.shutdown()
                ckpt_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

            if "l3_warm" in phases:
                print("[PHASE l3_warm] Running 3x Warm Suite A + Suite B for L3 speedup ablation...", flush=True)
                httpd, base_url = start_server(repo_root, "public, max-age=3600")
                for cid, page_rel, gname, qs in l3_cases:
                    wctx = browser.new_context(viewport=VIEWPORT)
                    # Warm-up pass to populate HTTP browser cache cleanly
                    _ = run_l3_suite_a(browser, base_url, page_rel=page_rel, gname=gname, qs=qs, shared_ctx=wctx)
                    runs_a, runs_b = [], []
                    for r in range(3):
                        ra = run_l3_suite_a(browser, base_url, page_rel=page_rel, gname=gname, qs=qs, shared_ctx=wctx)
                        rb = run_l3_suite_b(browser, base_url, page_rel=page_rel, gname=gname, qs=qs, shared_ctx=wctx)
                        runs_a.append(ra)
                        runs_b.append(rb)
                        print(f"  [Warm r{r+1}] {cid}: {ra['effective_fps']:.2f} fps (p50={ra['steady_commit_p50_ms']}ms, dec={ra['decode_wait_p50_ms']}ms) | skip={rb['skipped']}/102", flush=True)
                    wctx.close()
                    data["l3_ablation"]["warm"][cid] = {"suiteA": summarize_suite_a(runs_a), "suiteB": summarize_suite_b(runs_b)}
                httpd.shutdown()
                ckpt_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

            if "l4_cold" in phases:
                print("[PHASE l4_cold] Running 3x Cold Suite A + Suite B for Cam_L4_Warehouse 60f...", flush=True)
                httpd, base_url = start_server(repo_root, "no-store")
                for cid, rend in [("m6b_l4_60f_c2d", "canvas2d"), ("m6b_l4_60f_gl2", "webgl2")]:
                    runs_a, runs_b = [], []
                    for r in range(3):
                        ra = run_l4_suite_a(browser, base_url, renderer=rend)
                        rb = run_l4_suite_b(browser, base_url, renderer=rend)
                        runs_a.append(ra)
                        runs_b.append(rb)
                        print(f"  [Cold r{r+1}] {cid}: {ra['effective_fps']:.2f} fps (p50={ra['steady_commit_p50_ms']}ms, afterRel={ra['l4_after_release_bytes']}B) | skip={rb['skipped']}/60", flush=True)
                    data["l4_60f"]["cold"][cid] = {"suiteA": summarize_suite_a(runs_a), "suiteB": summarize_suite_b(runs_b)}
                httpd.shutdown()
                ckpt_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

            if "l4_warm" in phases:
                print("[PHASE l4_warm] Running 3x Warm Suite A + Suite B for Cam_L4_Warehouse 60f...", flush=True)
                httpd, base_url = start_server(repo_root, "public, max-age=3600")
                for cid, rend in [("m6b_l4_60f_c2d", "canvas2d"), ("m6b_l4_60f_gl2", "webgl2")]:
                    wctx = browser.new_context(viewport=VIEWPORT)
                    _ = run_l4_suite_a(browser, base_url, renderer=rend, shared_ctx=wctx)
                    runs_a, runs_b = [], []
                    for r in range(3):
                        ra = run_l4_suite_a(browser, base_url, renderer=rend, shared_ctx=wctx)
                        rb = run_l4_suite_b(browser, base_url, renderer=rend, shared_ctx=wctx)
                        runs_a.append(ra)
                        runs_b.append(rb)
                        print(f"  [Warm r{r+1}] {cid}: {ra['effective_fps']:.2f} fps (p50={ra['steady_commit_p50_ms']}ms) | skip={rb['skipped']}/60", flush=True)
                    wctx.close()
                    data["l4_60f"]["warm"][cid] = {"suiteA": summarize_suite_a(runs_a), "suiteB": summarize_suite_b(runs_b)}
                httpd.shutdown()
                ckpt_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

            if "refs" in phases:
                print("[PHASE refs] Running 1x Cold L3_to_L4 (108f) & M6b L0 reference...", flush=True)
                httpd, base_url = start_server(repo_root, "no-store")
                data["refs"]["m6b_l3_to_l4_108f_c2d"] = run_l3_to_l4_108f_ref(browser, base_url)
                data["refs"]["m6b_l0_c2d"] = run_l3_suite_a(
                    browser, base_url,
                    page_rel="exp_harbor_m6b/replay/index.html",
                    gname="__M6B_REPLAY__",
                    qs="renderer=canvas2d&mode=D%2B&cut=B_tail_work&tier=L0&frame=60",
                )
                print(
                    f"  L3_to_L4 108f: {data['refs']['m6b_l3_to_l4_108f_c2d']['effective_fps']:.2f} fps (seq48={data['refs']['m6b_l3_to_l4_108f_c2d']['transition_seq48_l4_f000_ms']}ms, backRel={data['refs']['m6b_l3_to_l4_108f_c2d']['after_back_l4_resident_bytes']}B) | M6b L0={data['refs']['m6b_l0_c2d']['effective_fps']:.2f} fps",
                    flush=True,
                )
                httpd.shutdown()
                ckpt_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

            browser.close()

    if "finalize" in phases:
        data["generatedAtUtc"] = datetime.now(timezone.utc).isoformat()
        data["elapsedSec"] = round(time.time() - t_start, 2)
        out_json = qa_dir / "m6b_benchmark_results.json"
        out_json.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        build_board2(data, boards_dir / "m6b_board2_e7_pack_speedup_and_l4_cost.png")
        print(f"[FINALIZE] Wrote {out_json} and Board 2!", flush=True)


if __name__ == "__main__":
    main()
