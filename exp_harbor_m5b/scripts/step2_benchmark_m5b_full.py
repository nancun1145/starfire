#!/usr/bin/env python3
"""
M5b Step 2: Official 3x Cold & 3x Warm Dual-Suite Benchmark (Canvas2D Mode D+ vs WebGL2 GL2)
on B_tail_work (f060..f161, 102f, 4.25s, cut f095|f096) for BOTH Sunny (S0_off) and Wet (S3 28 min),
plus 1x Cold references for Mode C baseline and 3-camera Cut_B2 (f144 Shelter on-demand & reclamation).

Saves EVERY individual run in exp_harbor_m5b/qa/m5b_benchmark_results.json, uses exact
representative median run selection for Suite B (guaranteeing on_time + late == rendered and
rendered + skipped == 102), and renders exp_harbor_m5b/qa/boards/m5b_board2_dplus_vs_gl2_benchmark.png.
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
F_MIN, F_MAX, N_FRAMES = 60, 161, 102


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
    cls = type("M5bBenchHandler", (ControlledCacheHandler,), {"root_dir": str(root_dir), "cache_header": cache_header})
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


def wait_ready(pg, timeout_ms: int = 30000):
    pg.wait_for_function("() => window.__M5B_REPLAY__ && window.__M5B_REPLAY__.getState().ready === true", timeout=timeout_ms)


def run_suite_a_forced_102(browser, base_url: str, *, renderer: str, sched: str, cut_id: str, weather: str, shared_ctx=None, capture_timeline: bool = False) -> dict:
    own_ctx = shared_ctx is None
    ctx = browser.new_context(viewport=VIEWPORT) if own_ctx else shared_ctx
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

    q_sched = "C" if sched == "C" else "D%2B"
    t_nav = time.perf_counter()
    pg.goto(f"{base_url}/exp_harbor_m5b/replay/index.html?renderer={renderer}&mode={q_sched}&cut={cut_id}&weather={weather}&frame=60", wait_until="domcontentloaded")
    wait_ready(pg)
    pg.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    first_f60_wait_ms = round((time.perf_counter() - t_nav) * 1000.0, 2)

    res = pg.evaluate(
        """async ({cutId, captureTimeline}) => {
            const E = window.__M5B_REPLAY__;
            const rows = [];
            const t0All = performance.now();
            for (let f = 60; f <= 161; f++) {
                const cam = E.getCutCamera(cutId, f);
                const cut = E.state.camera !== cam;
                const tf0 = performance.now();
                await E.setWorldFrame(f, { streamContinue: !cut && f > 60 });
                const tfEnd = performance.now();
                const ph = E.getState().telemetry.lastPhaseMs;
                rows.push({
                    frame: f, cam, cut,
                    tStartRel: Number((tf0 - t0All).toFixed(2)),
                    tEndRel: Number((tfEnd - t0All).toFixed(2)),
                    totalCommitMs: Number((tfEnd - tf0).toFixed(2)),
                    decodeReadyMs: ph.decodeReadyMs,
                    compositeMs: ph.compositeMs,
                    putImageMs: ph.putImageMs,
                    glUploadMs: ph.glUploadMs,
                    glDrawSubmitMs: ph.glDrawSubmitMs,
                    glFenceMs: ph.glFenceMs,
                    packFetchMs: ph.packFetchMs,
                    packUnpackMs: ph.packUnpackMs,
                });
            }
            const wallMs = Number((performance.now() - t0All).toFixed(2));
            const endSt = E.getState();
            let reclaimed = 0;
            let afterRelRes = 0;
            if (cutId === "Cut_B2") {
                reclaimed = E.releaseShelterCache();
                const sRel = E.getState().telemetry;
                afterRelRes = sRel.shelterResidentCpuBytes + sRel.shelterResidentGpuBytes;
            }
            return {
                wallMs,
                rows: captureTimeline ? rows : rows.map(r => ({
                    frame: r.frame, totalCommitMs: r.totalCommitMs,
                    decodeReadyMs: r.decodeReadyMs, compositeMs: r.compositeMs,
                    putImageMs: r.putImageMs, glUploadMs: r.glUploadMs,
                    glDrawSubmitMs: r.glDrawSubmitMs, glFenceMs: r.glFenceMs,
                })),
                telemetry: endSt.telemetry,
                glInfo: endSt.glInfo,
                shipmentCount: endSt.shipmentCount,
                simDispatch: endSt.simDispatch,
                shelterReclaimedOnRelease: reclaimed,
                shelterResidentAfterRelease: afterRelRes,
            };
        }""",
        {"cutId": cut_id, "captureTimeline": capture_timeline},
    )
    pg.close()
    if own_ctx:
        ctx.close()

    rows = res["rows"]
    steady = rows[1:]
    tel = res["telemetry"]
    indep_cpu_ub = round((tel["cpuDecodedBytesPeak"] + tel["inFlightStagingBytesPeak"] + tel["packBufferBytesPeak"]) / 1048576.0, 2)
    out = {
        "renderer": renderer, "schedule": sched, "cut": cut_id, "weather": weather,
        "first_f60_wait_ms": first_f60_wait_ms,
        "wall_ms": res["wallMs"],
        "effective_fps": round(N_FRAMES * 1000.0 / max(1.0, res["wallMs"]), 2),
        "steady_commit_p50_ms": pct([r["totalCommitMs"] for r in steady], 0.5),
        "steady_commit_p95_ms": pct([r["totalCommitMs"] for r in steady], 0.95),
        "decode_wait_p50_ms": pct([r["decodeReadyMs"] for r in steady], 0.5),
        "decode_wait_p95_ms": pct([r["decodeReadyMs"] for r in steady], 0.95),
        "composite_p50_ms": pct([r["compositeMs"] for r in steady], 0.5),
        "composite_p95_ms": pct([r["compositeMs"] for r in steady], 0.95),
        "put_image_p50_ms": pct([r["putImageMs"] for r in steady], 0.5),
        "gl_upload_p50_ms": pct([r["glUploadMs"] for r in steady], 0.5),
        "gl_upload_p95_ms": pct([r["glUploadMs"] for r in steady], 0.95),
        "gl_draw_submit_p50_ms": pct([r["glDrawSubmitMs"] for r in steady], 0.5),
        "gl_draw_submit_p95_ms": pct([r["glDrawSubmitMs"] for r in steady], 0.95),
        "gl_fence_p50_ms": pct([r["glFenceMs"] for r in steady], 0.5),
        "gl_fence_p95_ms": pct([r["glFenceMs"] for r in steady], 0.95),
        "pack_fetch_count": tel["packFetchCount"],
        "pack_unique_count": tel["packUniqueCount"],
        "pack_duplicate_count": tel["packDuplicateFetchCount"],
        "wire_total_mib": round(tel["networkBytesTotal"] / 1048576.0, 2),
        "wire_total_bytes": tel["networkBytesTotal"],
        "wetness_bytes": tel["wetnessNetworkBytes"],
        "shelter_bytes": tel["shelterNetworkBytes"],
        "shelter_peak_resident_mib": round(tel["shelterResidentPeakBytes"] / 1048576.0, 2),
        "shelter_reclaimed_mib": round(res["shelterReclaimedOnRelease"] / 1048576.0, 2),
        "shelter_after_release_bytes": res["shelterResidentAfterRelease"],
        "cpu_decoded_peak_mib": round(tel["cpuDecodedBytesPeak"] / 1048576.0, 2),
        "staging_peak_mib": round(tel["inFlightStagingBytesPeak"] / 1048576.0, 2),
        "pack_buf_peak_mib": round(tel["packBufferBytesPeak"] / 1048576.0, 2),
        "cpu_sim_peak_mib": round(tel["simultaneousCpuMemoryBytesPeak"] / 1048576.0, 2),
        "cpu_indep_upper_bound_mib": indep_cpu_ub,
        "gpu_vram_peak_mib": round(tel["gpuTextureBytesPeak"] / 1048576.0, 2),
        "total_sim_peak_mib": round(tel["simultaneousTotalMemoryBytesPeak"] / 1048576.0, 2),
        "shipmentCount": res["shipmentCount"],
        "simDispatch": res["simDispatch"],
        "console_errors": errs,
    }
    if capture_timeline:
        out["timeline_f090_f103"] = [r for r in rows if 90 <= r["frame"] <= 103]
    return out


def run_suite_b_realtime_4250(browser, base_url: str, *, renderer: str, sched: str, cut_id: str, weather: str, shared_ctx=None) -> dict:
    own_ctx = shared_ctx is None
    ctx = browser.new_context(viewport=VIEWPORT) if own_ctx else shared_ctx
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

    q_sched = "C" if sched == "C" else "D%2B"
    t_nav = time.perf_counter()
    pg.goto(f"{base_url}/exp_harbor_m5b/replay/index.html?renderer={renderer}&mode={q_sched}&cut={cut_id}&weather={weather}&frame=60", wait_until="domcontentloaded")
    wait_ready(pg)
    pg.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    first_f60_wait_ms = round((time.perf_counter() - t_nav) * 1000.0, 2)

    res = pg.evaluate(
        """async ({cutId}) => {
            const E = window.__M5B_REPLAY__;
            const SLOT = 1000 / 24;
            const t0 = performance.now();
            let onTime = 0, late = 0, skipped = 0, repeated = 0;
            let maxStall = 0, lastCommitTs = t0, rendered = 0;
            let cut096 = null, cut144 = null, last161 = null;
            const commitMs = [];
            let f = 60;
            while (f <= 161) {
                const cam = E.getCutCamera(cutId, f);
                const cut = E.state.camera !== cam;
                const deadline = t0 + (f - 59) * SLOT;
                const tf0 = performance.now();
                await E.setWorldFrame(f, { streamContinue: !cut && f > 60 });
                const tc = performance.now();
                const dt = tc - tf0;
                commitMs.push(dt);
                if (rendered > 0 && (tc - lastCommitTs) > maxStall) maxStall = tc - lastCommitTs;
                lastCommitTs = tc;
                rendered += 1;
                if (tc <= deadline) onTime += 1; else late += 1;
                if (cut && f >= 96 && f < 140 && cut096 === null) cut096 = Number(dt.toFixed(2));
                if (cut && f >= 144 && cut144 === null) cut144 = Number(dt.toFixed(2));
                if (f === 161) { last161 = Number(dt.toFixed(2)); break; }

                const nextSlot = 60 + Math.floor((tc - t0) / SLOT);
                if (nextSlot > f + 1) {
                    let tgt = Math.min(161, nextSlot);
                    if (f < 96 && tgt > 96) tgt = 96;
                    else if (f < 136 && tgt > 136) tgt = 136;
                    else if (cutId === "Cut_B2" && f < 144 && tgt > 144) tgt = 144;
                    const sk = Math.max(0, tgt - (f + 1));
                    skipped += sk; repeated += sk;
                    f = tgt;
                } else if (nextSlot <= f) {
                    const w = ((f + 1 - 60) * SLOT) - (tc - t0);
                    if (w > 1) await new Promise(r => setTimeout(r, w));
                    f += 1;
                } else {
                    f += 1;
                }
            }
            const endSt = E.getState();
            return {
                wallMs: Number((performance.now() - t0).toFixed(2)),
                on_time_presented: onTime, late_presented: late, total_rendered: rendered,
                skipped_frames: skipped, repeated_slots: repeated,
                max_stall_ms: Number(maxStall.toFixed(2)),
                cut_f096_commit_ms: cut096, cut_f144_commit_ms: cut144, last_frame_f161_commit_ms: last161,
                commit_ms_list: commitMs,
                shipmentCount: endSt.shipmentCount, simDispatch: endSt.simDispatch,
                telemetry: endSt.telemetry,
            };
        }""",
        {"cutId": cut_id},
    )
    pg.close()
    if own_ctx:
        ctx.close()

    assert res["on_time_presented"] + res["late_presented"] == res["total_rendered"]
    assert res["total_rendered"] + res["skipped_frames"] == N_FRAMES
    tel = res["telemetry"]
    return {
        "renderer": renderer, "schedule": sched, "cut": cut_id, "weather": weather,
        "first_f60_wait_ms": first_f60_wait_ms,
        "wall_ms": res["wallMs"],
        "on_time_presented": res["on_time_presented"],
        "late_presented": res["late_presented"],
        "total_rendered": res["total_rendered"],
        "skipped_frames": res["skipped_frames"],
        "repeated_slots": res["repeated_slots"],
        "max_stall_ms": res["max_stall_ms"],
        "cut_f096_commit_ms": res["cut_f096_commit_ms"],
        "cut_f144_commit_ms": res["cut_f144_commit_ms"],
        "last_frame_f161_commit_ms": res["last_frame_f161_commit_ms"],
        "steady_commit_p50_ms": pct(res["commit_ms_list"][1:], 0.5),
        "steady_commit_p95_ms": pct(res["commit_ms_list"][1:], 0.95),
        "pack_fetch_count": tel["packFetchCount"],
        "pack_duplicate_count": tel["packDuplicateFetchCount"],
        "wire_total_mib": round(tel["networkBytesTotal"] / 1048576.0, 2),
        "wetness_bytes": tel["wetnessNetworkBytes"],
        "shelter_bytes": tel["shelterNetworkBytes"],
        "cpu_sim_peak_mib": round(tel["simultaneousCpuMemoryBytesPeak"] / 1048576.0, 2),
        "gpu_vram_peak_mib": round(tel["gpuTextureBytesPeak"] / 1048576.0, 2),
        "total_sim_peak_mib": round(tel["simultaneousTotalMemoryBytesPeak"] / 1048576.0, 2),
        "shipmentCount": res["shipmentCount"],
        "simDispatch": res["simDispatch"],
        "console_errors": errs,
    }


def summarize_a(runs: list[dict]) -> dict:
    # Also select representative median run by effective_fps for coherent per-run trace
    ranked = sorted(enumerate(runs, 1), key=lambda kv: kv[1]["effective_fps"])
    rep_idx, rep = ranked[len(ranked) // 2]
    return {
        "runs": len(runs),
        "rep_run_index": rep_idx,
        "first_f60_wait_ms_med": med([r["first_f60_wait_ms"] for r in runs]),
        "wall_ms_med": med([r["wall_ms"] for r in runs]),
        "effective_fps_med": med([r["effective_fps"] for r in runs]),
        "steady_commit_p50_ms_med": med([r["steady_commit_p50_ms"] for r in runs]),
        "steady_commit_p95_ms_med": med([r["steady_commit_p95_ms"] for r in runs]),
        "decode_wait_p50_ms_med": med([r["decode_wait_p50_ms"] for r in runs]),
        "composite_p50_ms_med": med([r["composite_p50_ms"] for r in runs]),
        "gl_upload_p50_ms_med": med([r["gl_upload_p50_ms"] for r in runs]),
        "gl_draw_submit_p50_ms_med": med([r["gl_draw_submit_p50_ms"] for r in runs]),
        "gl_fence_p50_ms_med": med([r["gl_fence_p50_ms"] for r in runs]),
        "pack_fetch_count_med": int(med([r["pack_fetch_count"] for r in runs])),
        "pack_duplicate_count_med": int(med([r["pack_duplicate_count"] for r in runs])),
        "wire_total_mib_med": med([r["wire_total_mib"] for r in runs]),
        "wetness_bytes_med": int(med([r["wetness_bytes"] for r in runs])),
        "shelter_bytes_med": int(med([r["shelter_bytes"] for r in runs])),
        "cpu_sim_peak_mib_med": med([r["cpu_sim_peak_mib"] for r in runs]),
        "cpu_indep_upper_bound_mib_med": med([r["cpu_indep_upper_bound_mib"] for r in runs]),
        "gpu_vram_peak_mib_med": med([r["gpu_vram_peak_mib"] for r in runs]),
        "total_sim_peak_mib_med": med([r["total_sim_peak_mib"] for r in runs]),
        "rep_run": rep,
    }


def summarize_b(runs: list[dict]) -> dict:
    # Strictly select representative median run so on_time + late == rendered AND rendered + skipped == 102!
    ranked = sorted(enumerate(runs, 1), key=lambda kv: (kv[1]["total_rendered"], kv[1]["on_time_presented"], -kv[1]["max_stall_ms"]))
    rep_idx, rep = ranked[len(ranked) // 2]
    assert rep["on_time_presented"] + rep["late_presented"] == rep["total_rendered"]
    assert rep["total_rendered"] + rep["skipped_frames"] == N_FRAMES
    return {
        "runs": len(runs),
        "representative_median_run_index": rep_idx,
        "selection_rule": "median run sorted by (total_rendered, on_time_presented, -max_stall_ms) so on_time + late == total_rendered and total_rendered + skipped == 102 exactly",
        "on_time_presented": rep["on_time_presented"],
        "late_presented": rep["late_presented"],
        "total_rendered": rep["total_rendered"],
        "skipped_frames": rep["skipped_frames"],
        "repeated_slots": rep["repeated_slots"],
        "max_stall_ms": rep["max_stall_ms"],
        "cut_f096_commit_ms": rep["cut_f096_commit_ms"],
        "last_frame_f161_commit_ms": rep["last_frame_f161_commit_ms"],
        "wire_total_mib": rep["wire_total_mib"],
        "pack_fetch_count": rep["pack_fetch_count"],
        "pack_duplicate_count": rep["pack_duplicate_count"],
        "cpu_sim_peak_mib": rep["cpu_sim_peak_mib"],
        "gpu_vram_peak_mib": rep["gpu_vram_peak_mib"],
        "total_sim_peak_mib": rep["total_sim_peak_mib"],
    }


def load_font(sz: int):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


def build_benchmark_board(rep: dict, out_path: Path):
    W, H = 1860, 1140
    img = Image.new("RGB", (W, H), (11, 15, 22))
    dr = ImageDraw.Draw(img)
    ft, fs, fh, fr, fsm = load_font(24), load_font(15), load_font(15), load_font(14), load_font(13)

    dr.rectangle([0, 0, W, 76], fill=(16, 22, 34))
    dr.text((26, 12), "M5b Benchmark: Unified B_tail_work (102f / 4.25s) — Canvas2D Mode D+ vs WebGL2 GL2 (Sunny & S3 28m)", fill=(238, 244, 255), font=ft)
    dr.text((26, 46), "2 vCPU Headless Chromium (SwiftShader Software Vulkan) | 3x Cold (no-store) & 3x Warm (max-age=3600) | Explicit GL2 Completion Fence", fill=(150, 178, 208), font=fs)

    tl_c2d = rep["timelines_f090_f103"]["c2d_s3"]
    tl_gl2 = rep["timelines_f090_f103"]["gl2_s3"]

    def draw_gantt(x0, y0, x1, y1, title, rows, t_span, is_gl2):
        dr.rectangle([x0, y0, x1, y1], fill=(15, 20, 30), outline=(45, 60, 88), width=2)
        dr.text((x0 + 14, y0 + 10), title, fill=(130, 210, 255), font=fh)
        gx0, gy0, gx1, gy1 = x0 + 98, y0 + 38, x1 - 18, y1 - 28
        t_base = rows[0]["tStartRel"]
        row_h = (gy1 - gy0) / max(1, len(rows))
        step = max(100, int((t_span / 6) // 50 * 50))
        for ms in range(0, int(t_span) + 1, step):
            xx = int(gx0 + (ms / t_span) * (gx1 - gx0))
            if gx0 <= xx <= gx1:
                dr.line([(xx, gy0), (xx, gy1)], fill=(28, 38, 56), width=1)
                dr.text((xx - 14, gy1 + 4), f"{ms}ms", fill=(130, 150, 175), font=fsm)
        for i, r in enumerate(rows):
            ry0 = int(gy0 + i * row_h + 2)
            ry1 = int(ry0 + max(11, row_h - 5))
            cam = "LB" if r["cam"] == "Cam_M1_Lookback" else "WK"
            mk = "*" if r["frame"] == 96 else " "
            dr.text((x0 + 10, ry0 + 1), f"f{r['frame']:03d}{mk}{cam}", fill=(120, 245, 180) if r["frame"] == 96 else (215, 226, 240), font=fsm)
            s0 = r["tStartRel"] - t_base
            tot = r["totalCommitMs"]
            px0 = int(gx0 + min(1.0, s0 / t_span) * (gx1 - gx0))
            if is_gl2:
                s_dec = s0 + r["decodeReadyMs"]
                s_up = s_dec + r["glUploadMs"]
                s_dr = s_up + r["glDrawSubmitMs"]
                s_fn = r["tEndRel"] - t_base
                p1 = max(px0 + 1, int(gx0 + min(1.0, s_dec / t_span) * (gx1 - gx0)))
                p2 = max(p1 + 1, int(gx0 + min(1.0, s_up / t_span) * (gx1 - gx0)))
                p3 = max(p2 + 1, int(gx0 + min(1.0, s_dr / t_span) * (gx1 - gx0)))
                p4 = max(p3 + 1, int(gx0 + min(1.0, s_fn / t_span) * (gx1 - gx0)))
                dr.rectangle([px0, ry0, p1, ry1], fill=(240, 185, 75))   # decode
                dr.rectangle([p1, ry0, p2, ry1], fill=(175, 130, 245))   # upload
                dr.rectangle([p2, ry0, p3, ry1], fill=(80, 225, 150))    # draw submit
                dr.rectangle([p3, ry0, p4, ry1], fill=(245, 95, 110))    # fence wait
                px_end = p4
                lbl = f"{tot:.1f}ms (dec{r['decodeReadyMs']:.0f}+up{r['glUploadMs']:.0f}+fn{r['glFenceMs']:.0f})"
            else:
                s_dec = s0 + r["decodeReadyMs"]
                s_end = r["tEndRel"] - t_base
                p1 = max(px0 + 1, int(gx0 + min(1.0, s_dec / t_span) * (gx1 - gx0)))
                p2 = max(p1 + 1, int(gx0 + min(1.0, s_end / t_span) * (gx1 - gx0)))
                dr.rectangle([px0, ry0, p1, ry1], fill=(240, 185, 75))   # decode
                dr.rectangle([p1, ry0, p2, ry1], fill=(80, 195, 240))    # dirty-rect composite
                px_end = p2
                lbl = f"{tot:.1f}ms ({r['decodeReadyMs']:.0f}+{r['compositeMs']:.0f})"
            if px_end + (230 if is_gl2 else 155) < gx1:
                dr.text((px_end + 6, ry0), lbl, fill=(195, 212, 232), font=fsm)

    sp_c = tl_c2d[-1]["tEndRel"] - tl_c2d[0]["tStartRel"]
    sp_g = tl_gl2[-1]["tEndRel"] - tl_gl2[0]["tStartRel"]
    t_span = max(sp_c, sp_g, 200.0) * 1.12
    draw_gantt(26, 88, 916, 456, f"Canvas2D D+ S3 Wet f090..f103 ({sp_c:.0f} ms — Gold=Decode, Blue=DirtyRect Comp)", tl_c2d, t_span, False)
    draw_gantt(942, 88, W - 26, 456, f"WebGL2 GL2 S3 Wet f090..f103 ({sp_g:.0f} ms — Same Scale! Purple=Upload, Red=Fence)", tl_gl2, t_span, True)

    # Bottom Matrix
    ty = 474
    dr.rectangle([26, ty, W - 26, H - 54], fill=(16, 22, 34), outline=(45, 60, 88), width=2)
    cols = [42, 415, 680, 955, 1230, 1510]
    hdrs = ["Metric (B_tail_work 102f / 4.25s)", "C2D D+ Sunny", "C2D D+ S3 (28m)", "WebGL2 GL2 Sunny", "WebGL2 GL2 S3 (28m)", "Cut_B2 S3 (C2D 1x)"]
    for x, h in zip(cols, hdrs):
        dr.text((x, ty + 14), h, fill=(130, 195, 255), font=fh)
    dr.line([(34, ty + 40), (W - 34, ty + 40)], fill=(45, 60, 88), width=1)

    sa_c = rep["summary"]["suite_a_cold"]
    sa_w = rep["summary"]["suite_a_warm"]
    sb_c = rep["summary"]["suite_b_cold"]
    sb_w = rep["summary"]["suite_b_warm"]
    cb2 = rep["extra_refs_cold_1x"]["cutB2_c2d_s3"]["suite_a"]
    cb2_b = rep["extra_refs_cold_1x"]["cutB2_c2d_s3"]["suite_b"]

    rows = [
        ("Suite A Cold: 102f Wall / FPS", f"{sa_c['c2d_sunny']['wall_ms_med']:.0f}ms ({sa_c['c2d_sunny']['effective_fps_med']:.2f}fps)", f"{sa_c['c2d_s3']['wall_ms_med']:.0f}ms ({sa_c['c2d_s3']['effective_fps_med']:.2f}fps)", f"{sa_c['gl2_sunny']['wall_ms_med']:.0f}ms ({sa_c['gl2_sunny']['effective_fps_med']:.2f}fps)", f"{sa_c['gl2_s3']['wall_ms_med']:.0f}ms ({sa_c['gl2_s3']['effective_fps_med']:.2f}fps)", f"{cb2['wall_ms']:.0f}ms ({cb2['effective_fps']:.2f}fps)"),
        ("Suite A Warm: 102f Wall / FPS", f"{sa_w['c2d_sunny']['wall_ms_med']:.0f}ms ({sa_w['c2d_sunny']['effective_fps_med']:.2f}fps)", f"{sa_w['c2d_s3']['wall_ms_med']:.0f}ms ({sa_w['c2d_s3']['effective_fps_med']:.2f}fps)", f"{sa_w['gl2_sunny']['wall_ms_med']:.0f}ms ({sa_w['gl2_sunny']['effective_fps_med']:.2f}fps)", f"{sa_w['gl2_s3']['wall_ms_med']:.0f}ms ({sa_w['gl2_s3']['effective_fps_med']:.2f}fps)", "--"),
        ("Suite A Cold: Steady p50 / p95", f"{sa_c['c2d_sunny']['steady_commit_p50_ms_med']:.1f} / {sa_c['c2d_sunny']['steady_commit_p95_ms_med']:.1f} ms", f"{sa_c['c2d_s3']['steady_commit_p50_ms_med']:.1f} / {sa_c['c2d_s3']['steady_commit_p95_ms_med']:.1f} ms", f"{sa_c['gl2_sunny']['steady_commit_p50_ms_med']:.1f} / {sa_c['gl2_sunny']['steady_commit_p95_ms_med']:.1f} ms", f"{sa_c['gl2_s3']['steady_commit_p50_ms_med']:.1f} / {sa_c['gl2_s3']['steady_commit_p95_ms_med']:.1f} ms", f"{cb2['steady_commit_p50_ms']:.1f} / {cb2['steady_commit_p95_ms']:.1f} ms"),
        ("Suite A Cold: Decode / Comp p50", f"{sa_c['c2d_sunny']['decode_wait_p50_ms_med']:.1f} / {sa_c['c2d_sunny']['composite_p50_ms_med']:.1f} ms", f"{sa_c['c2d_s3']['decode_wait_p50_ms_med']:.1f} / {sa_c['c2d_s3']['composite_p50_ms_med']:.1f} ms", f"{sa_c['gl2_sunny']['decode_wait_p50_ms_med']:.1f} / {sa_c['gl2_sunny']['composite_p50_ms_med']:.1f} ms", f"{sa_c['gl2_s3']['decode_wait_p50_ms_med']:.1f} / {sa_c['gl2_s3']['composite_p50_ms_med']:.1f} ms", f"{cb2['decode_wait_p50_ms']:.1f} / {cb2['composite_p50_ms']:.1f} ms"),
        ("Suite A Cold: GL2 Upload/Draw/Fence", "N/A (Canvas2D)", "N/A (Canvas2D)", f"{sa_c['gl2_sunny']['gl_upload_p50_ms_med']:.1f} / {sa_c['gl2_sunny']['gl_draw_submit_p50_ms_med']:.1f} / {sa_c['gl2_sunny']['gl_fence_p50_ms_med']:.1f}ms", f"{sa_c['gl2_s3']['gl_upload_p50_ms_med']:.1f} / {sa_c['gl2_s3']['gl_draw_submit_p50_ms_med']:.1f} / {sa_c['gl2_s3']['gl_fence_p50_ms_med']:.1f}ms", "N/A (Canvas2D)"),
        ("Suite A Cold: Wire / Wet / Shelter", f"{sa_c['c2d_sunny']['wire_total_mib_med']:.2f}M / 0K / 0B", f"{sa_c['c2d_s3']['wire_total_mib_med']:.2f}M / {sa_c['c2d_s3']['wetness_bytes_med']/1024:.1f}K / 0B", f"{sa_c['gl2_sunny']['wire_total_mib_med']:.2f}M / 0K / 0B", f"{sa_c['gl2_s3']['wire_total_mib_med']:.2f}M / {sa_c['gl2_s3']['wetness_bytes_med']/1024:.1f}K / 0B", f"{cb2['wire_total_mib']:.2f}M / {cb2['wetness_bytes']/1024:.1f}K / {cb2['shelter_bytes']/1048576:.2f}M"),
        ("Suite A Cold: CPU SimPeak / VRAM", f"{sa_c['c2d_sunny']['cpu_sim_peak_mib_med']:.1f}M / 0.0M", f"{sa_c['c2d_s3']['cpu_sim_peak_mib_med']:.1f}M / 0.0M", f"{sa_c['gl2_sunny']['cpu_sim_peak_mib_med']:.1f}M / {sa_c['gl2_sunny']['gpu_vram_peak_mib_med']:.1f}M", f"{sa_c['gl2_s3']['cpu_sim_peak_mib_med']:.1f}M / {sa_c['gl2_s3']['gpu_vram_peak_mib_med']:.1f}M", f"{cb2['cpu_sim_peak_mib']:.1f}M (rel {cb2['shelter_reclaimed_mib']:.1f}M)"),
        ("Suite B Cold (Rep Med): OnTime/Late", f"{sb_c['c2d_sunny']['on_time_presented']} / {sb_c['c2d_sunny']['late_presented']}", f"{sb_c['c2d_s3']['on_time_presented']} / {sb_c['c2d_s3']['late_presented']}", f"{sb_c['gl2_sunny']['on_time_presented']} / {sb_c['gl2_sunny']['late_presented']}", f"{sb_c['gl2_s3']['on_time_presented']} / {sb_c['gl2_s3']['late_presented']}", f"{cb2_b['on_time_presented']} / {cb2_b['late_presented']}"),
        ("Suite B Cold: Rendered / Skipped", f"{sb_c['c2d_sunny']['total_rendered']} / {sb_c['c2d_sunny']['skipped_frames']} (=102)", f"{sb_c['c2d_s3']['total_rendered']} / {sb_c['c2d_s3']['skipped_frames']} (=102)", f"{sb_c['gl2_sunny']['total_rendered']} / {sb_c['gl2_sunny']['skipped_frames']} (=102)", f"{sb_c['gl2_s3']['total_rendered']} / {sb_c['gl2_s3']['skipped_frames']} (=102)", f"{cb2_b['total_rendered']} / {cb2_b['skipped_frames']} (=102)"),
        ("Suite B Warm: OnTime/Rend/Skip", f"{sb_w['c2d_sunny']['on_time_presented']} / {sb_w['c2d_sunny']['total_rendered']} / {sb_w['c2d_sunny']['skipped_frames']}", f"{sb_w['c2d_s3']['on_time_presented']} / {sb_w['c2d_s3']['total_rendered']} / {sb_w['c2d_s3']['skipped_frames']}", f"{sb_w['gl2_sunny']['on_time_presented']} / {sb_w['gl2_sunny']['total_rendered']} / {sb_w['gl2_sunny']['skipped_frames']}", f"{sb_w['gl2_s3']['on_time_presented']} / {sb_w['gl2_s3']['total_rendered']} / {sb_w['gl2_s3']['skipped_frames']}", "--"),
        ("Suite B Cold: MaxStall / f096 / f161", f"{sb_c['c2d_sunny']['max_stall_ms']:.0f} / {sb_c['c2d_sunny']['cut_f096_commit_ms']:.0f} / {sb_c['c2d_sunny']['last_frame_f161_commit_ms']:.0f}ms", f"{sb_c['c2d_s3']['max_stall_ms']:.0f} / {sb_c['c2d_s3']['cut_f096_commit_ms']:.0f} / {sb_c['c2d_s3']['last_frame_f161_commit_ms']:.0f}ms", f"{sb_c['gl2_sunny']['max_stall_ms']:.0f} / {sb_c['gl2_sunny']['cut_f096_commit_ms']:.0f} / {sb_c['gl2_sunny']['last_frame_f161_commit_ms']:.0f}ms", f"{sb_c['gl2_s3']['max_stall_ms']:.0f} / {sb_c['gl2_s3']['cut_f096_commit_ms']:.0f} / {sb_c['gl2_s3']['last_frame_f161_commit_ms']:.0f}ms", f"{cb2_b['max_stall_ms']:.0f}/{cb2_b['cut_f096_commit_ms']:.0f}/{cb2_b['last_frame_f161_commit_ms']:.0f}ms (f144:{cb2_b['cut_f144_commit_ms']:.0f})"),
    ]
    ry = ty + 48
    for i, r in enumerate(rows):
        if i % 2 == 1:
            dr.rectangle([32, ry - 4, W - 32, ry + 38], fill=(21, 29, 43))
        for j, v in enumerate(r):
            clr = (232, 240, 250) if j == 0 else ((125, 245, 180) if j in (1, 2) else ((255, 185, 120) if j in (3, 4) else (160, 210, 255)))
            dr.text((cols[j], ry + 8), v, fill=clr, font=fr)
        ry += 48

    dr.text(
        (26, H - 36),
        f"Auto-Select Policy: Software GPU ({rep['environment']['gpu_renderer'][:44]}) -> Canvas2D D+ Default | Real Hardware GPU -> WebGL2 GL2 (1-click device benchmark JSON export built into UI)",
        fill=(145, 235, 190),
        font=fsm,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board-only", action="store_true")
    ap.add_argument("--phase", choices=("all", "cold", "warm_refs"), default="all")
    ap.add_argument("--checkpoint", type=str, default="", help="Temporary JSON checkpoint path when splitting cold and warm_refs")
    args = ap.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    qa_dir = repo_root / "exp_harbor_m5b/qa"
    out_json = qa_dir / "m5b_benchmark_results.json"
    out_board = qa_dir / "boards/m5b_board2_dplus_vs_gl2_benchmark.png"

    if args.board_only:
        build_benchmark_board(json.loads(out_json.read_text(encoding="utf-8")), out_board)
        print("Regenerated board:", out_board.relative_to(repo_root))
        return

    t_all = time.time()
    cases = [
        ("c2d_sunny", "canvas2d", "D+", "B_tail_work", "S0_off"),
        ("c2d_s3",    "canvas2d", "D+", "B_tail_work", "S3_partial_damp"),
        ("gl2_sunny", "webgl2",   "D+", "B_tail_work", "S0_off"),
        ("gl2_s3",    "webgl2",   "D+", "B_tail_work", "S3_partial_damp"),
    ]
    ckpt_path = Path(args.checkpoint) if args.checkpoint else None
    raw_a_cold = {k: [] for k, *_ in cases}
    raw_b_cold = {k: [] for k, *_ in cases}
    timelines = {}
    cold_elapsed_s = 0.0

    httpd_cold, url_cold = start_server(repo_root, "no-store")
    httpd_warm, url_warm = start_server(repo_root, "public, max-age=3600")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            if args.phase in ("all", "cold"):
                t_c0 = time.time()
                print("[1/4] Running 3x Cold (no-store) Suite A & Suite B for C2D D+ & GL2 (Sunny & S3 28m)...")
                for run_idx in range(3):
                    for key, rend, sched, cut_id, weather in cases:
                        ra = run_suite_a_forced_102(browser, url_cold, renderer=rend, sched=sched, cut_id=cut_id, weather=weather, capture_timeline=(run_idx == 0 and key in ("c2d_s3", "gl2_s3")))
                        if "timeline_f090_f103" in ra:
                            timelines[key] = ra.pop("timeline_f090_f103")
                        rb = run_suite_b_realtime_4250(browser, url_cold, renderer=rend, sched=sched, cut_id=cut_id, weather=weather)
                        raw_a_cold[key].append(ra)
                        raw_b_cold[key].append(rb)
                        print(f"  Cold #{run_idx+1} [{key:9s}]: A={ra['wall_ms']:.0f}ms ({ra['effective_fps']}fps p50={ra['steady_commit_p50_ms']} p95={ra['steady_commit_p95_ms']} up={ra['gl_upload_p50_ms']} fn={ra['gl_fence_p50_ms']}) | B=on:{rb['on_time_presented']} rend:{rb['total_rendered']} skip:{rb['skipped_frames']} cut96:{rb['cut_f096_commit_ms']}ms")
                cold_elapsed_s = round(time.time() - t_c0, 2)
                if args.phase == "cold":
                    assert ckpt_path is not None, "--checkpoint is required for --phase cold"
                    ckpt_path.parent.mkdir(parents=True, exist_ok=True)
                    ckpt_path.write_text(json.dumps({
                        "raw_a_cold": raw_a_cold, "raw_b_cold": raw_b_cold,
                        "timelines": timelines, "cold_elapsed_s": cold_elapsed_s,
                    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                    browser.close()
                    print(f"COLD PHASE SAVED in {cold_elapsed_s}s -> {ckpt_path}")
                    return
            else:
                assert ckpt_path is not None and ckpt_path.is_file(), "--checkpoint file missing for --phase warm_refs"
                ck = json.loads(ckpt_path.read_text(encoding="utf-8"))
                raw_a_cold = ck["raw_a_cold"]
                raw_b_cold = ck["raw_b_cold"]
                timelines = ck["timelines"]
                cold_elapsed_s = float(ck.get("cold_elapsed_s", 0.0))
                print(f"[1/4] Loaded Cold 3x checkpoint ({cold_elapsed_s}s) from {ckpt_path}")

            print("[2/4] Running 3x Warm (max-age=3600) Suite A & Suite B for C2D D+ & GL2...")
            raw_a_warm = {k: [] for k, *_ in cases}
            raw_b_warm = {k: [] for k, *_ in cases}
            for key, rend, sched, cut_id, weather in cases:
                w_ctx_a = browser.new_context(viewport=VIEWPORT)
                _ = run_suite_a_forced_102(browser, url_warm, renderer="canvas2d", sched="D+", cut_id=cut_id, weather=weather, shared_ctx=w_ctx_a)
                for _i in range(3):
                    raw_a_warm[key].append(run_suite_a_forced_102(browser, url_warm, renderer=rend, sched=sched, cut_id=cut_id, weather=weather, shared_ctx=w_ctx_a))
                w_ctx_a.close()

                w_ctx_b = browser.new_context(viewport=VIEWPORT)
                _ = run_suite_a_forced_102(browser, url_warm, renderer="canvas2d", sched="D+", cut_id=cut_id, weather=weather, shared_ctx=w_ctx_b)
                for _i in range(3):
                    raw_b_warm[key].append(run_suite_b_realtime_4250(browser, url_warm, renderer=rend, sched=sched, cut_id=cut_id, weather=weather, shared_ctx=w_ctx_b))
                w_ctx_b.close()
                sb_s = summarize_b(raw_b_warm[key])
                print(f"  Warm 3x [{key:9s}]: A_med={med([x['effective_fps'] for x in raw_a_warm[key]])}fps (p50={med([x['steady_commit_p50_ms'] for x in raw_a_warm[key]])} p95={med([x['steady_commit_p95_ms'] for x in raw_a_warm[key]])}ms) | B_rep=on:{sb_s['on_time_presented']} rend:{sb_s['total_rendered']} skip:{sb_s['skipped_frames']}")

            print("[3/4] Running 1x Cold extra references (Mode C B_tail_work + 3-cam Cut_B2 S3 C2D & GL2)...")
            pg_probe = browser.new_page(viewport=VIEWPORT)
            pg_probe.goto(f"{url_warm}/exp_harbor_m5b/replay/index.html?renderer=webgl2&frame=60", wait_until="domcontentloaded")
            wait_ready(pg_probe)
            gl_info = pg_probe.evaluate("() => window.__M5B_REPLAY__.getState().glInfo")
            gpu_renderer_str = gl_info["unmaskedRenderer"]
            pg_probe.close()

            extra_refs = {}
            for rk, rend, sched, cut_id, weather in [
                ("c2d_modeC_sunny", "canvas2d", "C",  "B_tail_work", "S0_off"),
                ("cutB2_c2d_s3",    "canvas2d", "D+", "Cut_B2",      "S3_partial_damp"),
                ("cutB2_gl2_s3",    "webgl2",   "D+", "Cut_B2",      "S3_partial_damp"),
            ]:
                ea = run_suite_a_forced_102(browser, url_cold, renderer=rend, sched=sched, cut_id=cut_id, weather=weather)
                eb = run_suite_b_realtime_4250(browser, url_cold, renderer=rend, sched=sched, cut_id=cut_id, weather=weather)
                extra_refs[rk] = {"suite_a": ea, "suite_b": eb}
                print(f"  Ref [{rk:16s}]: A={ea['effective_fps']}fps p95={ea['steady_commit_p95_ms']}ms wire={ea['wire_total_mib']}M sh={ea['shelter_bytes']}B | B=on:{eb['on_time_presented']} rend:{eb['total_rendered']} skip:{eb['skipped_frames']}")

            browser.close()
    finally:
        httpd_cold.shutdown()
        httpd_warm.shutdown()

    print("[4/4] Saving full JSON & rendering M5b benchmark board...")
    total_elapsed = round((time.time() - t_all) + (cold_elapsed_s if args.phase == "warm_refs" else 0.0), 2)
    rep = {
        "schema": "starfire.m5b.benchmark_results.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_s": total_elapsed,
        "environment": {
            "viewport": VIEWPORT,
            "cpu_cores_logical": 2,
            "gpu_vendor": gl_info["unmaskedVendor"],
            "gpu_renderer": gpu_renderer_str,
            "is_software_renderer": gl_info["isSoftwareRenderer"],
            "recommended_renderer_on_this_host": gl_info["recommendedRenderer"],
            "cache_layers": {
                "cold": "HTTP Cache-Control: no-store + fresh BrowserContext (HTTP cache & JS/WebGL app cache both empty)",
                "warm": "HTTP Cache-Control: public, max-age=3600 seeded once + fresh Page per run (HTTP cache warm, JS/WebGL app cache empty)",
            },
            "gl2_timing_boundary_note": "WebGL2 measurements explicitly separate texture upload (texImage2D), draw submit (drawArrays with dirty-rect gl.SCISSOR_TEST), and completion fence (1x1 gl.readPixels inside drawn rect) so draw return time is NEVER reported as full frame time. Physical display scanout is unmeasurable in headless Chromium.",
        },
        "summary": {
            "suite_a_cold": {k: summarize_a(raw_a_cold[k]) for k, *_ in cases},
            "suite_a_warm": {k: summarize_a(raw_a_warm[k]) for k, *_ in cases},
            "suite_b_cold": {k: summarize_b(raw_b_cold[k]) for k, *_ in cases},
            "suite_b_warm": {k: summarize_b(raw_b_warm[k]) for k, *_ in cases},
        },
        "timelines_f090_f103": timelines,
        "extra_refs_cold_1x": extra_refs,
        "raw_runs": {
            "suite_a_cold": raw_a_cold,
            "suite_a_warm": raw_a_warm,
            "suite_b_cold": raw_b_cold,
            "suite_b_warm": raw_b_warm,
        },
    }
    out_json.write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    build_benchmark_board(rep, out_board)
    print(f"DONE in {rep['elapsed_s']}s | JSON={out_json.relative_to(repo_root)} | Board={out_board.relative_to(repo_root)}")


if __name__ == "__main__":
    main()
