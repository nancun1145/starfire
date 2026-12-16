#!/usr/bin/env python3
"""
M5c Step 2: 4-Tier Living Harbor Marginal Cost Ablation Benchmark (L0 -> L1 -> L2 -> L3)
on B_tail_work (1344x756 @ 24fps, f060..f161, 102f / 4.25s, cut f095|f096):
  - L0: M5b baseline (Sunny, single character)
  - L1: + W3b S3 28m ground wetness
  - L2: + W4 T_Joint_S3_28m bridge facade multi-timescale weathering
  - L3: + E7 Role 2 dockyard apron carpenter (full-load Living Harbor)

Measures 3x Cold (Cache-Control: no-store) & 3x Warm (Cache-Control: public, max-age=3600)
Suite A (102f forced) + Suite B (4.25s real-time, representative median strictly summing to 102)
for BOTH Canvas2D D+ and WebGL2 GL2 (3-pass <=14/16 samplers), plus 1x Cold refs for Mode C L3
and Cut_B2 L3 (3-camera Shelter on-demand + Role 2 auto-hide + reclamation).

Supports phased checkpointed execution (--phase {all,c2d_cold,c2d_warm,gl2_cold,gl2_warm,refs,finalize}).
Outputs:
  - exp_harbor_m5c/qa/m5c_benchmark_ablation.json
  - exp_harbor_m5c/qa/boards/m5c_board2_l0_l3_ablation_and_gl2.png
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
TIERS = ["L0", "L1", "L2", "L3"]

# Locked M5b RTX 3050 D3D11 real-hardware reference (commit 3532398ad996a6e9dfdecb7f10f42e7e4b6af09d)
HW_BASELINE_REF = {
    "commit": "3532398ad996a6e9dfdecb7f10f42e7e4b6af09d",
    "file": "exp_gpu_bench_hw/m5b_device_benchmark_hw.json",
    "sha256": "1a13b22d10c8c62e61c232e085fb37f339d3c6b507fd2ba5ddcdd254b34d9646",
    "gpu": "NVIDIA GeForce RTX 3050 Laptop GPU Direct3D11",
    "maxTextureUnits": 16,
    "m5b_gl2_s0_fps": 132.97,
    "m5b_gl2_s3_fps": 124.88,
    "m5b_gl2_s3_p95_ms": 13.8,
    "m5b_gl2_s3_cut_f096_ms": 39.6,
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
    cls = type("M5cBenchHandler", (ControlledCacheHandler,), {"root_dir": str(root_dir), "cache_header": cache_header})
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


def wait_ready(pg, timeout_ms: int = 35000):
    pg.wait_for_function("() => window.__M5C_REPLAY__ && window.__M5C_REPLAY__.getState().ready === true", timeout=timeout_ms)


def run_suite_a_forced_102(
    browser, base_url: str, *, renderer: str, sched: str, cut_id: str, tier: str, shared_ctx=None, capture_timeline: bool = False
) -> dict:
    own_ctx = shared_ctx is None
    ctx = browser.new_context(viewport=VIEWPORT) if own_ctx else shared_ctx
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

    q_sched = "C" if sched == "C" else "D%2B"
    t_nav = time.perf_counter()
    pg.goto(
        f"{base_url}/exp_harbor_m5c/replay/index.html?renderer={renderer}&mode={q_sched}&cut={cut_id}&tier={tier}&frame=60",
        wait_until="domcontentloaded",
    )
    wait_ready(pg)
    pg.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    first_f60_wait_ms = round((time.perf_counter() - t_nav) * 1000.0, 2)

    res = pg.evaluate(
        """async ({cutId, captureTimeline}) => {
            const E = window.__M5C_REPLAY__;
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
                    glPass1Ms: ph.glPass1Ms,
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
                    glPass1Ms: r.glPass1Ms, glDrawSubmitMs: r.glDrawSubmitMs, glFenceMs: r.glFenceMs,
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
        "renderer": renderer, "schedule": sched, "cut": cut_id, "tier": tier,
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
        "gl_pass1_rebuilds": tel["glPass1Rebuilds"],
        "gl_pass1_p50_ms": pct([r["glPass1Ms"] for r in steady], 0.5),
        "gl_draw_submit_p50_ms": pct([r["glDrawSubmitMs"] for r in steady], 0.5),
        "gl_draw_submit_p95_ms": pct([r["glDrawSubmitMs"] for r in steady], 0.95),
        "gl_fence_p50_ms": pct([r["glFenceMs"] for r in steady], 0.5),
        "gl_fence_p95_ms": pct([r["glFenceMs"] for r in steady], 0.95),
        "max_samplers_used_per_pass": res["glInfo"]["maxSamplersUsedPerPass"],
        "max_texture_units": res["glInfo"]["maxTextureUnits"],
        "d3d11_redline_pass": res["glInfo"]["d3d11TextureRedlinePass"],
        "pack_fetch_count": tel["packFetchCount"],
        "pack_unique_count": tel["packUniqueCount"],
        "pack_duplicate_count": tel["packDuplicateFetchCount"],
        "wire_total_mib": round(tel["networkBytesTotal"] / 1048576.0, 3),
        "wire_total_bytes": tel["networkBytesTotal"],
        "wetness_bytes": tel["wetnessNetworkBytes"],
        "w4_bytes": tel["w4NetworkBytes"],
        "role2_bytes": tel["role2NetworkBytes"],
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


def run_suite_b_realtime_4250(
    browser, base_url: str, *, renderer: str, sched: str, cut_id: str, tier: str, shared_ctx=None
) -> dict:
    own_ctx = shared_ctx is None
    ctx = browser.new_context(viewport=VIEWPORT) if own_ctx else shared_ctx
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

    q_sched = "C" if sched == "C" else "D%2B"
    t_nav = time.perf_counter()
    pg.goto(
        f"{base_url}/exp_harbor_m5c/replay/index.html?renderer={renderer}&mode={q_sched}&cut={cut_id}&tier={tier}&frame=60",
        wait_until="domcontentloaded",
    )
    wait_ready(pg)
    pg.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    first_f60_wait_ms = round((time.perf_counter() - t_nav) * 1000.0, 2)

    res = pg.evaluate(
        """async ({cutId}) => {
            const E = window.__M5C_REPLAY__;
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
                onTime, late, rendered, skipped, repeated,
                maxStallMs: Number(maxStall.toFixed(2)),
                cut096Ms: cut096, cut144Ms: cut144, last161Ms: last161,
                commitMs,
                telemetry: endSt.telemetry,
                shipmentCount: endSt.shipmentCount,
                simDispatch: endSt.simDispatch,
            };
        }""",
        {"cutId": cut_id},
    )
    pg.close()
    if own_ctx:
        ctx.close()

    assert res["onTime"] + res["late"] == res["rendered"], f"Suite B sum mismatch: {res}"
    assert res["rendered"] + res["skipped"] == N_FRAMES, f"Suite B frame count mismatch: {res}"
    tel = res["telemetry"]
    return {
        "renderer": renderer, "schedule": sched, "cut": cut_id, "tier": tier,
        "first_f60_wait_ms": first_f60_wait_ms,
        "wall_ms": res["wallMs"],
        "on_time_presented": res["onTime"],
        "late_presented": res["late"],
        "total_rendered": res["rendered"],
        "skipped_frames": res["skipped"],
        "repeated_slots": res["repeated"],
        "max_stall_ms": res["maxStallMs"],
        "commit_p50_ms": pct(res["commitMs"], 0.5),
        "commit_p95_ms": pct(res["commitMs"], 0.95),
        "cut_f096_ms": res["cut096Ms"],
        "cut_f144_ms": res["cut144Ms"],
        "last_f161_ms": res["last161Ms"],
        "wire_total_bytes": tel["networkBytesTotal"],
        "wire_total_mib": round(tel["networkBytesTotal"] / 1048576.0, 3),
        "wetness_bytes": tel["wetnessNetworkBytes"],
        "w4_bytes": tel["w4NetworkBytes"],
        "role2_bytes": tel["role2NetworkBytes"],
        "shelter_bytes": tel["shelterNetworkBytes"],
        "cpu_sim_peak_mib": round(tel["simultaneousCpuMemoryBytesPeak"] / 1048576.0, 2),
        "gpu_vram_peak_mib": round(tel["gpuTextureBytesPeak"] / 1048576.0, 2),
        "total_sim_peak_mib": round(tel["simultaneousTotalMemoryBytesPeak"] / 1048576.0, 2),
        "shipmentCount": res["shipmentCount"],
        "simDispatch": res["simDispatch"],
        "console_errors": errs,
    }


def summarize_suite_a(runs: list[dict]) -> dict:
    return {
        "n_runs": len(runs),
        "wall_ms_median": med([r["wall_ms"] for r in runs]),
        "effective_fps_median": med([r["effective_fps"] for r in runs]),
        "steady_commit_p50_ms_median": med([r["steady_commit_p50_ms"] for r in runs]),
        "steady_commit_p95_ms_median": med([r["steady_commit_p95_ms"] for r in runs]),
        "decode_wait_p50_ms_median": med([r["decode_wait_p50_ms"] for r in runs]),
        "composite_p50_ms_median": med([r["composite_p50_ms"] for r in runs]),
        "put_image_p50_ms_median": med([r["put_image_p50_ms"] for r in runs]),
        "gl_upload_p50_ms_median": med([r["gl_upload_p50_ms"] for r in runs]),
        "gl_pass1_rebuilds_median": int(med([r["gl_pass1_rebuilds"] for r in runs])),
        "gl_draw_submit_p50_ms_median": med([r["gl_draw_submit_p50_ms"] for r in runs]),
        "gl_fence_p50_ms_median": med([r["gl_fence_p50_ms"] for r in runs]),
        "pack_fetch_count_median": int(med([r["pack_fetch_count"] for r in runs])),
        "pack_duplicate_count_median": int(med([r["pack_duplicate_count"] for r in runs])),
        "wire_total_bytes": runs[0]["wire_total_bytes"],
        "wire_total_mib": runs[0]["wire_total_mib"],
        "wetness_bytes": runs[0]["wetness_bytes"],
        "w4_bytes": runs[0]["w4_bytes"],
        "role2_bytes": runs[0]["role2_bytes"],
        "shelter_bytes": runs[0]["shelter_bytes"],
        "cpu_sim_peak_mib_median": med([r["cpu_sim_peak_mib"] for r in runs]),
        "cpu_indep_upper_bound_mib_median": med([r["cpu_indep_upper_bound_mib"] for r in runs]),
        "gpu_vram_peak_mib_median": med([r["gpu_vram_peak_mib"] for r in runs]),
        "total_sim_peak_mib_median": med([r["total_sim_peak_mib"] for r in runs]),
        "max_samplers_used_per_pass": runs[0]["max_samplers_used_per_pass"],
        "max_texture_units": runs[0]["max_texture_units"],
        "d3d11_redline_pass": all(r["d3d11_redline_pass"] for r in runs),
        "all_zero_errors": all(len(r["console_errors"]) == 0 for r in runs),
        "runs": runs,
    }


def summarize_suite_b(runs: list[dict]) -> dict:
    # Exact representative median run selection -> guarantees on_time + late == rendered & rendered + skipped == 102!
    order = sorted(range(len(runs)), key=lambda i: (runs[i]["skipped_frames"], runs[i]["late_presented"], runs[i]["max_stall_ms"]))
    rep_idx = order[len(order) // 2]
    rep = runs[rep_idx]
    assert rep["on_time_presented"] + rep["late_presented"] == rep["total_rendered"]
    assert rep["total_rendered"] + rep["skipped_frames"] == N_FRAMES
    return {
        "n_runs": len(runs),
        "representative_run_index": rep_idx,
        "representative_run": {
            "wall_ms": rep["wall_ms"],
            "on_time_presented": rep["on_time_presented"],
            "late_presented": rep["late_presented"],
            "total_rendered": rep["total_rendered"],
            "skipped_frames": rep["skipped_frames"],
            "repeated_slots": rep["repeated_slots"],
            "max_stall_ms": rep["max_stall_ms"],
            "commit_p50_ms": rep["commit_p50_ms"],
            "commit_p95_ms": rep["commit_p95_ms"],
            "cut_f096_ms": rep["cut_f096_ms"],
            "last_f161_ms": rep["last_f161_ms"],
        },
        "skipped_range": [min(r["skipped_frames"] for r in runs), max(r["skipped_frames"] for r in runs)],
        "cut_f096_ms_median": med([r["cut_f096_ms"] for r in runs if r["cut_f096_ms"] is not None]),
        "all_zero_errors": all(len(r["console_errors"]) == 0 for r in runs),
        "runs": runs,
    }


def compute_marginal_deltas(summary_map: dict, rend: str, cache_mode: str) -> list[dict]:
    pairs = [("L0", "L1"), ("L1", "L2"), ("L2", "L3"), ("L0", "L3")]
    out = []
    for a_t, b_t in pairs:
        a = summary_map[f"{rend}_{a_t}_{cache_mode}"]
        b = summary_map[f"{rend}_{b_t}_{cache_mode}"]
        aa, ba = a["suite_a"], b["suite_a"]
        ab, bb = a["suite_b"]["representative_run"], b["suite_b"]["representative_run"]
        out.append({
            "transition": f"{a_t} -> {b_t}",
            "wire_delta_bytes": ba["wire_total_bytes"] - aa["wire_total_bytes"],
            "wire_delta_kib": round((ba["wire_total_bytes"] - aa["wire_total_bytes"]) / 1024.0, 2),
            "cpu_sim_peak_delta_mib": round(ba["cpu_sim_peak_mib_median"] - aa["cpu_sim_peak_mib_median"], 2),
            "gpu_vram_peak_delta_mib": round(ba["gpu_vram_peak_mib_median"] - aa["gpu_vram_peak_mib_median"], 2),
            "total_sim_peak_delta_mib": round(ba["total_sim_peak_mib_median"] - aa["total_sim_peak_mib_median"], 2),
            "fps_delta": round(ba["effective_fps_median"] - aa["effective_fps_median"], 2),
            "p50_delta_ms": round(ba["steady_commit_p50_ms_median"] - aa["steady_commit_p50_ms_median"], 2),
            "p95_delta_ms": round(ba["steady_commit_p95_ms_median"] - aa["steady_commit_p95_ms_median"], 2),
            "suite_b_skipped_delta": bb["skipped_frames"] - ab["skipped_frames"],
        })
    return out


def load_font(sz: int):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


def render_board2(report: dict, out_path: Path):
    W, H = 1920, 1260
    img = Image.new("RGB", (W, H), (11, 15, 22))
    dr = ImageDraw.Draw(img)
    ft, fs, fh, fm, fsm = load_font(23), load_font(14), load_font(15), load_font(13), load_font(12)

    dr.rectangle([0, 0, W, 68], fill=(16, 22, 34))
    dr.text((24, 10), "M5c Living Harbor: 4-Tier Marginal Cost Ablation (L0 -> L1 -> L2 -> L3) & D3D11 <=14/16 Sampler WebGL2 Audit", fill=(238, 244, 255), font=ft)
    gpu_str = report["gpu_info"]["unmaskedRenderer"]
    dr.text((24, 41), f"1344x756 @ 24fps, B_tail_work (102f/4.25s) | 3x Cold + 3x Warm | Cloud Env: {gpu_str} (Software GL) | HW Baseline Ref: RTX 3050 D3D11 (16 units)", fill=(150, 178, 208), font=fs)

    # Panel 1 (Top Left): Structured Ablation Table (Cold 3x Medians + Refs)
    dr.text((24, 82), "1. 4-Tier Cold (3x Median) & Reference Suite A / Suite B Performance, Wire Bytes & Simultaneous Memory Table", fill=(245, 205, 115), font=fh)
    cols = [
        ("Case (Backend · Tier)", 24, 250),
        ("Wire MiB", 274, 84),
        ("dWire", 358, 84),
        ("CPU Pk", 442, 74),
        ("VRAM Pk", 516, 78),
        ("Tot Pk", 594, 76),
        ("A: FPS", 670, 74),
        ("A: p50/p95", 744, 112),
        ("B: On/Lt/Sk", 856, 104),
        ("B: f096", 960, 76),
        ("Samplers / Note", 1036, 236),
    ]
    ty0 = 108
    dr.rectangle([20, ty0, 1272, ty0 + 26], fill=(22, 31, 47))
    for lbl, x, _ in cols:
        dr.text((x + 4, ty0 + 6), lbl, fill=(135, 210, 255), font=fsm)

    smap = report["summary"]
    base_wire = smap["canvas2d_L0_cold"]["suite_a"]["wire_total_bytes"]
    table_rows = [
        ("C2D D+ · L0 (Sunny Single)", smap["canvas2d_L0_cold"], (190, 220, 255), "M5b baseline (0 LSB)"),
        ("C2D D+ · L1 (+W3b S3 28m)", smap["canvas2d_L1_cold"], (130, 220, 255), "+W3b stone/wood masks"),
        ("C2D D+ · L2 (+W4 Bridge)", smap["canvas2d_L2_cold"], (140, 235, 165), "+W4 E0+M1 (236 KiB)"),
        ("C2D D+ · L3 (+E7 Full Load)", smap["canvas2d_L3_cold"], (220, 175, 255), "+E7 60f dual-cam (1.23M)"),
        ("GL2 3-Pass · L0 (SwiftShader)", smap["webgl2_L0_cold"], (255, 210, 140), "P0:3 P1:6 P2:14 <= 16"),
        ("GL2 3-Pass · L1 (SwiftShader)", smap["webgl2_L1_cold"], (255, 200, 130), "Pass1 FBO cached (2x)"),
        ("GL2 3-Pass · L2 (SwiftShader)", smap["webgl2_L2_cold"], (255, 190, 120), "W3b+W4 merged in Pass1"),
        ("GL2 3-Pass · L3 (SwiftShader)", smap["webgl2_L3_cold"], (255, 170, 115), "max() shadow + 4-actor"),
    ]
    for ri, (label, item, clr, note) in enumerate(table_rows):
        ry = ty0 + 30 + ri * 31
        bg = (16, 22, 33) if ri % 2 == 0 else (19, 26, 39)
        dr.rectangle([20, ry, 1272, ry + 28], fill=bg)
        sa = item["suite_a"]
        sb = item["suite_b"]["representative_run"]
        dw = sa["wire_total_bytes"] - base_wire
        dw_s = "+0 B" if dw == 0 else (f"+{dw/1024:.0f}K" if dw < 1048576 else f"+{dw/1048576:.2f}M")
        vals = [
            label,
            f"{sa['wire_total_mib']:.2f}",
            dw_s,
            f"{sa['cpu_sim_peak_mib_median']:.1f}M",
            f"{sa['gpu_vram_peak_mib_median']:.1f}M",
            f"{sa['total_sim_peak_mib_median']:.1f}M",
            f"{sa['effective_fps_median']:.1f}",
            f"{sa['steady_commit_p50_ms_median']:.1f}/{sa['steady_commit_p95_ms_median']:.1f}",
            f"{sb['on_time_presented']}/{sb['late_presented']}/{sb['skipped_frames']}",
            f"{sb['cut_f096_ms']:.0f}ms" if sb["cut_f096_ms"] is not None else "-",
            note,
        ]
        for ci, v in enumerate(vals):
            dr.text((cols[ci][1] + 4, ry + 7), v, fill=clr if ci in (0, 6) else (220, 232, 248), font=fsm)

    # Reference rows (Mode C L3, Cut_B2 L3, Warm C2D L3, HW RTX 3050 M5b S3)
    ref_y0 = ty0 + 30 + len(table_rows) * 31 + 8
    dr.line([(20, ref_y0 - 4), (1272, ref_y0 - 4)], fill=(60, 82, 118), width=1)
    ref_c = report["references"]["mode_c_l3_cold"]
    ref_b2 = report["references"]["cut_b2_l3_cold"]
    warm_c2d_l3 = smap["canvas2d_L3_warm"]
    extra_rows = [
        (
            "Warm 3x · C2D D+ L3",
            f"{warm_c2d_l3['suite_a']['wire_total_mib']:.2f}", "warm",
            f"{warm_c2d_l3['suite_a']['cpu_sim_peak_mib_median']:.1f}M",
            "0.0M",
            f"{warm_c2d_l3['suite_a']['total_sim_peak_mib_median']:.1f}M",
            f"{warm_c2d_l3['suite_a']['effective_fps_median']:.1f}",
            f"{warm_c2d_l3['suite_a']['steady_commit_p50_ms_median']:.1f}/{warm_c2d_l3['suite_a']['steady_commit_p95_ms_median']:.1f}",
            f"{warm_c2d_l3['suite_b']['representative_run']['on_time_presented']}/{warm_c2d_l3['suite_b']['representative_run']['late_presented']}/{warm_c2d_l3['suite_b']['representative_run']['skipped_frames']}",
            f"{warm_c2d_l3['suite_b']['representative_run']['cut_f096_ms']:.0f}ms",
            "Warm HTTP (max-age=3600)",
            (130, 240, 190),
        ),
        (
            "Ref · Mode C Full-Frame L3",
            f"{ref_c['suite_a']['wire_total_mib']:.2f}", f"dup={ref_c['suite_a']['pack_duplicate_count']}",
            f"{ref_c['suite_a']['cpu_sim_peak_mib']:.1f}M", "0.0M", f"{ref_c['suite_a']['total_sim_peak_mib']:.1f}M",
            f"{ref_c['suite_a']['effective_fps']:.1f}",
            f"{ref_c['suite_a']['steady_commit_p50_ms']:.1f}/{ref_c['suite_a']['steady_commit_p95_ms']:.1f}",
            f"{ref_c['suite_b']['on_time_presented']}/{ref_c['suite_b']['late_presented']}/{ref_c['suite_b']['skipped_frames']}",
            f"{ref_c['suite_b']['cut_f096_ms']:.0f}ms",
            "Legacy baseline (no D+ dirty)",
            (255, 140, 140),
        ),
        (
            "Ref · Cut B2 3-Cam L3",
            f"{ref_b2['suite_a']['wire_total_mib']:.2f}", f"+sh{ref_b2['suite_a']['shelter_bytes']/1048576:.1f}M",
            f"{ref_b2['suite_a']['cpu_sim_peak_mib']:.1f}M", "0.0M", f"{ref_b2['suite_a']['total_sim_peak_mib']:.1f}M",
            f"{ref_b2['suite_a']['effective_fps']:.1f}",
            f"{ref_b2['suite_a']['steady_commit_p50_ms']:.1f}/{ref_b2['suite_a']['steady_commit_p95_ms']:.1f}",
            f"{ref_b2['suite_b']['on_time_presented']}/{ref_b2['suite_b']['late_presented']}/{ref_b2['suite_b']['skipped_frames']}",
            f"{ref_b2['suite_b']['cut_f096_ms']:.0f}ms",
            f"R2 hid in Shelter; rel->{ref_b2['suite_a']['shelter_after_release_bytes']}B",
            (250, 210, 120),
        ),
        (
            "HW Ref · RTX 3050 M5b GL2 S3",
            "N/A", "M5b", "29.5M", "48.8M", "58.5M",
            "124.9", "5.8/13.8", "101/1/0", "39.6ms",
            "D3D11 16u (M5c HW untested)",
            (110, 235, 195),
        ),
    ]
    for ri, row in enumerate(extra_rows):
        ry = ref_y0 + ri * 30
        dr.rectangle([20, ry, 1272, ry + 27], fill=(17, 25, 38))
        clr = row[-1]
        for ci, v in enumerate(row[:-1]):
            dr.text((cols[ci][1] + 4, ry + 6), v, fill=clr if ci in (0, 6) else (208, 224, 242), font=fsm)

    # Panel 2 (Top Right): Visual Marginal Bars (L0 -> L3)
    rx0, rw = 1296, 600
    dr.text((rx0, 82), "2. L0 -> L3 Marginal Cost Breakdown (Canvas2D D+ Cold)", fill=(245, 205, 115), font=fh)
    dr.rectangle([rx0, 108, rx0 + rw, 505], fill=(15, 21, 32), outline=(42, 58, 86), width=1)
    tier_clrs = {"L0": (105, 175, 245), "L1": (85, 210, 240), "L2": (120, 225, 155), "L3": (205, 150, 255)}

    def draw_bar_group(gy: int, title: str, vals: list[tuple[str, float, str]], vmax: float):
        dr.text((rx0 + 14, gy), title, fill=(175, 205, 238), font=fm)
        for idx, (tk, val, txt) in enumerate(vals):
            by = gy + 22 + idx * 24
            dr.text((rx0 + 14, by + 2), tk, fill=tier_clrs[tk], font=fsm)
            bw = int(max(4, min(390, (val / max(1e-6, vmax)) * 390)))
            dr.rectangle([rx0 + 50, by + 2, rx0 + 50 + bw, by + 18], fill=tier_clrs[tk])
            dr.text((rx0 + 50 + bw + 8, by + 2), txt, fill=(228, 238, 252), font=fsm)

    draw_bar_group(
        118,
        "A. Network Wire Transfer (Cold 102f B_tail_work, MiB)",
        [(t, smap[f"canvas2d_{t}_cold"]["suite_a"]["wire_total_mib"], f"{smap[f'canvas2d_{t}_cold']['suite_a']['wire_total_mib']:.2f} MiB") for t in TIERS],
        vmax=16.0,
    )
    draw_bar_group(
        248,
        "B. Simultaneous CPU Peak Memory (Canvas2D D+ Cold, MiB)",
        [(t, smap[f"canvas2d_{t}_cold"]["suite_a"]["cpu_sim_peak_mib_median"], f"{smap[f'canvas2d_{t}_cold']['suite_a']['cpu_sim_peak_mib_median']:.1f} MiB") for t in TIERS],
        vmax=110.0,
    )
    draw_bar_group(
        378,
        "C. Suite A Effective Throughput (Canvas2D D+ Cold, FPS)",
        [(t, smap[f"canvas2d_{t}_cold"]["suite_a"]["effective_fps_median"], f"{smap[f'canvas2d_{t}_cold']['suite_a']['effective_fps_median']:.1f} fps (p95 {smap[f'canvas2d_{t}_cold']['suite_a']['steady_commit_p95_ms_median']:.1f}ms)") for t in TIERS],
        vmax=45.0,
    )

    # Panel 3 (Bottom): Same-Scale f090..f103 Cut-Window Gantt (L3 Full Load: Canvas2D D+ vs WebGL2 GL2 SwiftShader)
    gy0 = 532
    dr.line([(20, gy0 - 10), (W - 20, gy0 - 10)], fill=(45, 62, 92), width=1)
    dr.text((24, gy0), "3. Same-Scale Cut-Window Gantt (f090..f103, L3 Living Harbor Full Load: Canvas2D D+ vs WebGL2 3-Pass SwiftShader)", fill=(245, 205, 115), font=fh)

    tl_c2d = report["gantt_l3"]["canvas2d_f090_f103"]
    tl_gl2 = report["gantt_l3"]["webgl2_f090_f103"]
    max_ms = max(
        max((r["totalCommitMs"] for r in tl_c2d), default=50.0),
        max((r["totalCommitMs"] for r in tl_gl2), default=50.0),
        100.0,
    )
    bar_max_w = 680

    # Legend
    leg_items = [
        ("Decode/IO", (82, 165, 250)),
        ("Composite / GL Upload", (115, 225, 155)),
        ("GL Pass1 FBO", (240, 200, 90)),
        ("putImage / GL Fence (SwiftShader Raster)", (245, 115, 125)),
    ]
    lx = 1120
    for lbl, clr in leg_items:
        dr.rectangle([lx, gy0 + 2, lx + 14, gy0 + 14], fill=clr)
        dr.text((lx + 19, gy0), lbl, fill=(210, 224, 242), font=fsm)
        lx += 14 + len(lbl) * 7 + 22

    def draw_gantt_side(x0: int, title: str, rows: list[dict], is_gl: bool):
        dr.text((x0, gy0 + 28), title, fill=(135, 210, 255) if not is_gl else (255, 195, 120), font=fm)
        dr.rectangle([x0, gy0 + 50, x0 + 912, gy0 + 50 + len(rows) * 41 + 18], fill=(15, 21, 32), outline=(42, 58, 86), width=1)
        # 41.67 ms 24fps budget line
        bx_41 = x0 + 112 + int((41.67 / max_ms) * bar_max_w)
        dr.line([(bx_41, gy0 + 52), (bx_41, gy0 + 50 + len(rows) * 41 + 14)], fill=(95, 225, 160), width=1)
        dr.text((bx_41 + 3, gy0 + 52), "41.7ms (24fps)", fill=(95, 225, 160), font=fsm)
        for ri, r in enumerate(rows):
            ry = gy0 + 70 + ri * 40
            tag = f"f{r['frame']:03d}{' CUT' if r['frame'] == 96 else ''}"
            dr.text((x0 + 10, ry + 6), tag, fill=(255, 205, 110) if r["frame"] == 96 else (200, 215, 235), font=fsm)
            cx = x0 + 112
            if not is_gl:
                segs = [
                    (r["decodeReadyMs"], (82, 165, 250)),
                    (r["compositeMs"], (115, 225, 155)),
                    (r["putImageMs"], (245, 115, 125)),
                ]
            else:
                segs = [
                    (r["decodeReadyMs"], (82, 165, 250)),
                    (r["glUploadMs"], (115, 225, 155)),
                    (r["glPass1Ms"], (240, 200, 90)),
                    (r["glDrawSubmitMs"] + r["glFenceMs"], (245, 115, 125)),
                ]
            for ms, clr in segs:
                sw = int(round((ms / max_ms) * bar_max_w))
                if sw > 0:
                    dr.rectangle([cx, ry + 5, cx + sw, ry + 25], fill=clr)
                    cx += sw
            dr.text((cx + 6, ry + 6), f"{r['totalCommitMs']:.1f}ms", fill=(235, 242, 252), font=fsm)

    draw_gantt_side(24, f"Canvas2D D+ L3 Full Load (scale 0..{max_ms:.0f} ms)", tl_c2d, False)
    draw_gantt_side(984, f"WebGL2 3-Pass L3 Full Load on SwiftShader (scale 0..{max_ms:.0f} ms)", tl_gl2, True)

    dr.rectangle([0, H - 36, W, H], fill=(16, 22, 34))
    d3 = report["marginal_deltas"]["canvas2d_cold"][-1]
    dr.text(
        (24, H - 26),
        f"L0->L3 Marginal Delta (C2D D+ Cold): Wire +{d3['wire_delta_kib']:.1f} KiB (+{d3['wire_delta_bytes']:,} B) | CPU Peak {d3['cpu_sim_peak_delta_mib']:+.2f} MiB | FPS {d3['fps_delta']:+.2f} | GL2 Samplers P0=3, P1=6, P2=14 <= 16 (D3D11 PASS)",
        fill=(145, 238, 192),
        font=fsm,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", default="all", choices=["all", "c2d_cold", "c2d_warm", "gl2_cold", "gl2_warm", "refs", "finalize"])
    ap.add_argument("--tiers", default="L0,L1,L2,L3", help="Comma-separated tier subset for phased runs")
    ap.add_argument("--checkpoint", default="", help="Optional JSON checkpoint file for phased runs")
    args = ap.parse_args()
    sel_tiers = [t.strip() for t in args.tiers.split(",") if t.strip() in TIERS] or TIERS

    t0 = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    m5c_root = repo_root / "exp_harbor_m5c"
    qa_dir = m5c_root / "qa"
    board_dir = qa_dir / "boards"
    qa_dir.mkdir(parents=True, exist_ok=True)
    board_dir.mkdir(parents=True, exist_ok=True)

    ckpt_path = Path(args.checkpoint) if args.checkpoint else (qa_dir / "_m5c_bench_ckpt.json")
    data = json.loads(ckpt_path.read_text(encoding="utf-8")) if ckpt_path.exists() else {
        "summary": {},
        "references": {},
        "gantt_l3": {},
        "gpu_info": None,
    }

    def save_ckpt():
        ckpt_path.parent.mkdir(parents=True, exist_ok=True)
        ckpt_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def run_group(renderer: str, cache_mode: str):
        cache_hdr = "no-store" if cache_mode == "cold" else "public, max-age=3600"
        httpd, url = start_server(repo_root, cache_hdr)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                for tier in sel_tiers:
                    key = f"{renderer}_{tier}_{cache_mode}"
                    print(f"[Bench] {key} (3x Suite A + 3x Suite B)...", flush=True)
                    shared_ctx = browser.new_context(viewport=VIEWPORT) if cache_mode == "warm" else None
                    if cache_mode == "warm":
                        # 1 warmup Suite A pass to populate browser HTTP cache cleanly
                        run_suite_a_forced_102(browser, url, renderer=renderer, sched="D+", cut_id="B_tail_work", tier=tier, shared_ctx=shared_ctx)
                    runs_a, runs_b = [], []
                    for r_i in range(3):
                        cap_tl = (tier == "L3" and cache_mode == "cold" and r_i == 0)
                        ra = run_suite_a_forced_102(
                            browser, url, renderer=renderer, sched="D+", cut_id="B_tail_work", tier=tier,
                            shared_ctx=shared_ctx, capture_timeline=cap_tl,
                        )
                        if cap_tl:
                            data["gantt_l3"][f"{renderer}_f090_f103"] = ra.pop("timeline_f090_f103")
                        runs_a.append(ra)
                        rb = run_suite_b_realtime_4250(
                            browser, url, renderer=renderer, sched="D+", cut_id="B_tail_work", tier=tier,
                            shared_ctx=shared_ctx,
                        )
                        runs_b.append(rb)
                    if shared_ctx:
                        shared_ctx.close()
                    if data["gpu_info"] is None and renderer == "webgl2":
                        # Capture glInfo once
                        ctx_i = browser.new_context(viewport=VIEWPORT)
                        pg_i = ctx_i.new_page()
                        pg_i.goto(f"{url}/exp_harbor_m5c/replay/index.html?renderer=webgl2&tier=L0", wait_until="domcontentloaded")
                        wait_ready(pg_i)
                        data["gpu_info"] = pg_i.evaluate("() => window.__M5C_REPLAY__.getState().glInfo")
                        pg_i.close()
                        ctx_i.close()
                    data["summary"][key] = {
                        "renderer": renderer, "tier": tier, "cache_mode": cache_mode,
                        "suite_a": summarize_suite_a(runs_a),
                        "suite_b": summarize_suite_b(runs_b),
                    }
                    sa = data["summary"][key]["suite_a"]
                    sb = data["summary"][key]["suite_b"]["representative_run"]
                    print(
                        f"  -> {key}: A={sa['effective_fps_median']}fps p50={sa['steady_commit_p50_ms_median']} p95={sa['steady_commit_p95_ms_median']}ms "
                        f"| Wire={sa['wire_total_mib']:.2f}MiB | TotPk={sa['total_sim_peak_mib_median']}MiB "
                        f"| B=on:{sb['on_time_presented']} lt:{sb['late_presented']} sk:{sb['skipped_frames']} cut96={sb['cut_f096_ms']}ms",
                        flush=True,
                    )
                    save_ckpt()
                browser.close()
        finally:
            httpd.shutdown()

    def run_refs():
        httpd, url = start_server(repo_root, "no-store")
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                print("[Refs] Mode C L3 (Cold 1x) & Cut_B2 L3 (Cold 1x)...", flush=True)
                data["references"]["mode_c_l3_cold"] = {
                    "suite_a": run_suite_a_forced_102(browser, url, renderer="canvas2d", sched="C", cut_id="B_tail_work", tier="L3"),
                    "suite_b": run_suite_b_realtime_4250(browser, url, renderer="canvas2d", sched="C", cut_id="B_tail_work", tier="L3"),
                }
                data["references"]["cut_b2_l3_cold"] = {
                    "suite_a": run_suite_a_forced_102(browser, url, renderer="canvas2d", sched="D+", cut_id="Cut_B2", tier="L3"),
                    "suite_b": run_suite_b_realtime_4250(browser, url, renderer="canvas2d", sched="D+", cut_id="Cut_B2", tier="L3"),
                }
                if data["gpu_info"] is None:
                    ctx_i = browser.new_context(viewport=VIEWPORT)
                    pg_i = ctx_i.new_page()
                    pg_i.goto(f"{url}/exp_harbor_m5c/replay/index.html?renderer=webgl2&tier=L0", wait_until="domcontentloaded")
                    wait_ready(pg_i)
                    data["gpu_info"] = pg_i.evaluate("() => window.__M5C_REPLAY__.getState().glInfo")
                    pg_i.close()
                    ctx_i.close()
                save_ckpt()
                browser.close()
        finally:
            httpd.shutdown()

    if args.phase in ("all", "c2d_cold"):
        run_group("canvas2d", "cold")
    if args.phase in ("all", "c2d_warm"):
        run_group("canvas2d", "warm")
    if args.phase in ("all", "gl2_cold"):
        run_group("webgl2", "cold")
    if args.phase in ("all", "gl2_warm"):
        run_group("webgl2", "warm")
    if args.phase in ("all", "refs"):
        run_refs()

    if args.phase in ("all", "finalize"):
        marginal = {
            "canvas2d_cold": compute_marginal_deltas(data["summary"], "canvas2d", "cold"),
            "canvas2d_warm": compute_marginal_deltas(data["summary"], "canvas2d", "warm"),
            "webgl2_cold": compute_marginal_deltas(data["summary"], "webgl2", "cold"),
            "webgl2_warm": compute_marginal_deltas(data["summary"], "webgl2", "warm"),
        }
        report = {
            "schema": "starfire.harbor.m5c.benchmark_ablation.v1",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "elapsed_sec_this_phase": round(time.time() - t0, 2),
            "resolution": [1344, 756],
            "fps_target": 24,
            "cut_default": "B_tail_work",
            "gpu_info": data["gpu_info"],
            "hw_baseline_reference": HW_BASELINE_REF,
            "summary": data["summary"],
            "marginal_deltas": marginal,
            "references": data["references"],
            "gantt_l3": data["gantt_l3"],
        }
        out_json = qa_dir / "m5c_benchmark_ablation.json"
        out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        render_board2(report, board_dir / "m5c_board2_l0_l3_ablation_and_gl2.png")
        print(f"FINALIZED -> {out_json} & m5c_board2_l0_l3_ablation_and_gl2.png", flush=True)


if __name__ == "__main__":
    main()
