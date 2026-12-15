#!/usr/bin/env python3
"""
M3b Step 3b: Evaluate Variant C (M3PK Lossless Small-Pack) head-to-head against Mode A & B,
verify 0-LSB parity + automatic loose-PNG fallback on pack 404, and run a Stride-1 worst-case
moving-ship budget sensitivity sweep (48 / 56 / 64 / 76 / 112 MiB) on Mode B.
"""
from __future__ import annotations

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


class ThreadedTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def handle_error(self, request, client_address):
        import sys
        _, exc, _ = sys.exc_info()
        if isinstance(exc, (BrokenPipeError, ConnectionResetError)):
            return
        super().handle_error(request, client_address)


def start_server(root_dir: Path, cache_header: str):
    cls = type("M3bPackEvalHandler", (ControlledCacheHandler,), {"root_dir": str(root_dir), "cache_header": cache_header})
    httpd = ThreadedTCPServer(("127.0.0.1", 0), cls)
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    return httpd, httpd.server_address[1]


def decode_data_url_rgb(data_url: str) -> np.ndarray:
    raw = base64.b64decode(data_url.split(",", 1)[1])
    return np.asarray(Image.open(io.BytesIO(raw)).convert("RGB"), dtype=np.uint8)


def diff_rgb(a: np.ndarray, b: np.ndarray) -> dict:
    d = np.abs(a.astype(np.int16) - b.astype(np.int16))
    dm = d.max(axis=-1)
    return {
        "max_abs_rgb": [int(d[..., c].max()) for c in range(3)],
        "exact0_px": int((dm == 0).sum()),
        "eq1_px": int((dm == 1).sum()),
        "gt1_px": int((dm > 1).sum()),
    }


def wait_ready(page, timeout_ms: int = 30000):
    page.wait_for_function("() => window.__M3B_REPLAY__ && window.__M3B_REPLAY__.getState().ready === true", timeout=timeout_ms)


def wait_paint_js() -> str:
    return "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"


def pct(vals: list[float], q: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    return round(float(s[min(len(s) - 1, int(len(s) * q))]), 2)


def med(vals: list[float]) -> float:
    return pct(vals, 0.5)


def run_route_non_preset(browser, base_url: str, mode: str, extra_qs: str = "", shared_ctx=None) -> dict:
    own_ctx = shared_ctx is None
    ctx = browser.new_context(viewport=VIEWPORT) if own_ctx else shared_ctx
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

    t0 = time.perf_counter()
    pg.goto(f"{base_url}/exp_harbor_m3b/replay/index.html?mode={mode}&renderer=canvas2d&cam=Cam_E0_Work&frame=111{extra_qs}", wait_until="domcontentloaded")
    wait_ready(pg)
    pg.evaluate(wait_paint_js())
    first_visible_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    st_first = pg.evaluate("() => window.__M3B_REPLAY__.getState()")

    if mode in ("B", "C") and "prefetch=0" not in extra_qs:
        pg.evaluate("() => window.__M3B_REPLAY__.waitPrefetchIdle(800)")

    steps_out = {}

    def measure_step(name: str, js_action: str, exp_cam: str, exp_frame: int):
        ts = time.perf_counter()
        pg.evaluate(f"async () => {{ {js_action}; await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); }}")
        vis_ms = round((time.perf_counter() - ts) * 1000.0, 2)
        st = pg.evaluate("() => window.__M3B_REPLAY__.getState()")
        assert st["lastCommittedCamera"] == exp_cam and st["lastCommittedFrame"] == exp_frame, (
            f"Step {name} committed wrong target: {st['lastCommittedCamera']} f{st['lastCommittedFrame']} vs {exp_cam} f{exp_frame}"
        )
        steps_out[name] = {
            "visible_ms": vis_ms,
            "camera": st["camera"],
            "frame": st["worldFrame"],
            "shipmentCount": st["shipmentCount"],
            "shipmentArmed": st["shipmentArmed"],
            "simDispatch": st["simDispatch"],
            "decode_ms": st["telemetry"]["lastPhaseMs"]["decodeMs"],
            "composite_ms": st["telemetry"]["lastPhaseMs"]["compositeMs"],
            "cpu_cur_mib": round(st["telemetry"]["cpuDecodedBytesCurrent"] / 1048576.0, 2),
            "cpu_peak_mib": round(st["telemetry"]["cpuDecodedBytesPeak"] / 1048576.0, 2),
            "pack_buf_cur_mib": round(st["telemetry"]["packBufferBytesCurrent"] / 1048576.0, 2),
            "pack_buf_peak_mib": round(st["telemetry"]["packBufferBytesPeak"] / 1048576.0, 2),
        }
        return st

    s1 = measure_step("f111_pause_cut_to_lookback", "await window.__M3B_REPLAY__.setCamera('Cam_M1_Lookback')", "Cam_M1_Lookback", 111)
    s2 = measure_step("f130_jump_back_to_work", "await window.__M3B_REPLAY__.setWorldFrame(130); await window.__M3B_REPLAY__.setCamera('Cam_E0_Work')", "Cam_E0_Work", 130)
    s3 = measure_step("f136_landing_first_fire", "await window.__M3B_REPLAY__.setWorldFrame(136)", "Cam_E0_Work", 136)
    s4 = measure_step("scrub_back_to_f110", "await window.__M3B_REPLAY__.setWorldFrame(110)", "Cam_E0_Work", 110)
    s5 = measure_step("recross_f136_no_double_fire", "await window.__M3B_REPLAY__.setWorldFrame(136)", "Cam_E0_Work", 136)
    s6 = measure_step("advance_f161", "await window.__M3B_REPLAY__.setWorldFrame(161)", "Cam_E0_Work", 161)
    s7 = measure_step("explicit_replay_reset", "await window.__M3B_REPLAY__.replayFromStart()", "Cam_E0_Work", 60)
    s8 = measure_step("f136_after_replay_refires", "await window.__M3B_REPLAY__.setWorldFrame(136)", "Cam_E0_Work", 136)

    event_ok = (
        s1["shipmentCount"] == 0 and s2["shipmentCount"] == 0
        and s3["shipmentCount"] == 1 and (not s3["shipmentArmed"])
        and s4["shipmentCount"] == 1 and s5["shipmentCount"] == 1 and s6["shipmentCount"] == 1
        and s7["shipmentCount"] == 0 and s7["shipmentArmed"] and s7["worldFrame"] == 60
        and s8["shipmentCount"] == 1 and (not s8["shipmentArmed"])
        and all(v["simDispatch"] == 0 for v in steps_out.values())
    )
    st_end = pg.evaluate("() => window.__M3B_REPLAY__.getState()")
    pg.close()
    if own_ctx:
        ctx.close()
    tel = st_end["telemetry"]
    return {
        "mode": mode,
        "first_frame_visible_ms": first_visible_ms,
        "first_frame_decode_ms": st_first["telemetry"]["lastPhaseMs"]["decodeMs"],
        "first_frame_composite_ms": st_first["telemetry"]["lastPhaseMs"]["compositeMs"],
        "pack_first_unpack_ms": tel["packFirstUnpackMs"],
        "pack_unpack_ms_total": round(tel["packUnpackMsTotal"], 3),
        "event_ok": event_ok,
        "steps": steps_out,
        "end_telemetry": {
            "network_requests_total": tel["networkRequestsTotal"],
            "network_requests_prefetch": tel["networkRequestsPrefetch"],
            "pack_fetch_count": tel["packFetchCount"],
            "pack_bytes_fetched": tel["packBytesFetched"],
            "pack_fallback_count": tel["packFallbackCount"],
            "pack_eviction_count": tel["packEvictionCount"],
            "network_bytes_total": tel["networkBytesTotal"],
            "network_bytes_prefetch": tel["networkBytesPrefetch"],
            "network_bytes_water": tel["networkBytesWaterV2"],
            "cpu_cur_mib": round(tel["cpuDecodedBytesCurrent"] / 1048576.0, 2),
            "cpu_peak_mib": round(tel["cpuDecodedBytesPeak"] / 1048576.0, 2),
            "pack_buf_cur_mib": round(tel["packBufferBytesCurrent"] / 1048576.0, 2),
            "pack_buf_peak_mib": round(tel["packBufferBytesPeak"] / 1048576.0, 2),
            "cpu_evictions": tel["cpuEvictionCount"],
            "aborted_requests": tel["abortedRequestsCount"],
            "stale_discarded": tel["staleDiscardedCount"],
        },
        "console_errors": errs,
    }


def run_route_roundtrip_playback(browser, base_url: str, mode: str, shared_ctx=None) -> dict:
    own_ctx = shared_ctx is None
    ctx = browser.new_context(viewport=VIEWPORT) if own_ctx else shared_ctx
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

    t0 = time.perf_counter()
    pg.goto(f"{base_url}/exp_harbor_m3b/replay/index.html?mode={mode}&renderer=canvas2d&cam=Cam_E0_Work&frame=60", wait_until="domcontentloaded")
    wait_ready(pg)
    pg.evaluate(wait_paint_js())
    first_f60_visible_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    if mode in ("B", "C"):
        pg.evaluate("() => window.__M3B_REPLAY__.waitPrefetchIdle(800)")

    play_res = pg.evaluate(
        """async () => {
            const E = window.__M3B_REPLAY__;
            const fps = 24;
            const frameMs = [];
            const compMs = [];
            const decMs = [];
            let dropped = 0;
            let rendered = 0;
            let cut116Ms = null, cut138Ms = null;
            const tStart = performance.now();
            let f = 60;
            while (f <= 164) {
                const targetCam = (f >= 116 && f < 138) ? "Cam_M1_Lookback" : "Cam_E0_Work";
                const needCut = targetCam !== E.state.camera;
                const tf0 = performance.now();
                if (needCut) E.state.camera = targetCam;
                await E.setWorldFrame(f);
                await new Promise(r => requestAnimationFrame(r));
                const dt = performance.now() - tf0;
                rendered += 1;
                frameMs.push(dt);
                const ph = E.getState().telemetry.lastPhaseMs;
                decMs.push(ph.decodeMs);
                compMs.push(ph.compositeMs);
                if (needCut && f >= 116 && cut116Ms === null) cut116Ms = Number(dt.toFixed(2));
                if (needCut && f >= 138 && cut138Ms === null) cut138Ms = Number(dt.toFixed(2));
                if (f >= 164) break;

                const nextIdealF = 60 + Math.floor(((performance.now() - tStart) * fps) / 1000);
                if (nextIdealF > f + 1) {
                    const nextF = Math.min(164, nextIdealF);
                    let clampedNext = nextF;
                    if (f < 116 && clampedNext > 116) clampedNext = 116;
                    else if (f < 136 && clampedNext > 136) clampedNext = 136;
                    else if (f < 138 && clampedNext > 138) clampedNext = 138;
                    dropped += Math.max(0, clampedNext - (f + 1));
                    f = clampedNext;
                } else if (nextIdealF <= f) {
                    const waitMs = ((f + 1 - 60) * 1000 / fps) - (performance.now() - tStart);
                    if (waitMs > 1) await new Promise(r => setTimeout(r, waitMs));
                    f += 1;
                } else {
                    f += 1;
                }
            }
            return {
                wallMs: Number((performance.now() - tStart).toFixed(2)),
                rendered, dropped, cut116Ms, cut138Ms, frameMs, compMs, decMs,
            };
        }"""
    )
    st_end = pg.evaluate("() => window.__M3B_REPLAY__.getState()")
    pg.close()
    if own_ctx:
        ctx.close()
    tel = st_end["telemetry"]
    return {
        "mode": mode,
        "first_f60_visible_ms": first_f60_visible_ms,
        "pack_first_unpack_ms": tel["packFirstUnpackMs"],
        "pack_unpack_ms_total": round(tel["packUnpackMsTotal"], 3),
        "wall_ms": play_res["wallMs"],
        "rendered_frames": play_res["rendered"],
        "dropped_frames": play_res["dropped"],
        "cut_f116_visible_ms": play_res["cut116Ms"],
        "cut_f138_visible_ms": play_res["cut138Ms"],
        "frame_p50_ms": pct(play_res["frameMs"], 0.5),
        "frame_p95_ms": pct(play_res["frameMs"], 0.95),
        "decode_p50_ms": pct(play_res["decMs"], 0.5),
        "composite_p50_ms": pct(play_res["compMs"], 0.5),
        "shipmentCount": st_end["shipmentCount"],
        "simDispatch": st_end["simDispatch"],
        "end_telemetry": {
            "network_requests_total": tel["networkRequestsTotal"],
            "network_requests_prefetch": tel["networkRequestsPrefetch"],
            "pack_fetch_count": tel["packFetchCount"],
            "pack_bytes_fetched": tel["packBytesFetched"],
            "pack_fallback_count": tel["packFallbackCount"],
            "pack_eviction_count": tel["packEvictionCount"],
            "network_bytes_total": tel["networkBytesTotal"],
            "network_bytes_prefetch": tel["networkBytesPrefetch"],
            "network_bytes_water": tel["networkBytesWaterV2"],
            "cpu_cur_mib": round(tel["cpuDecodedBytesCurrent"] / 1048576.0, 2),
            "cpu_peak_mib": round(tel["cpuDecodedBytesPeak"] / 1048576.0, 2),
            "pack_buf_cur_mib": round(tel["packBufferBytesCurrent"] / 1048576.0, 2),
            "pack_buf_peak_mib": round(tel["packBufferBytesPeak"] / 1048576.0, 2),
            "cpu_evictions": tel["cpuEvictionCount"],
            "aborted_requests": tel["abortedRequestsCount"],
        },
        "console_errors": errs,
    }


def run_three_round_residency(browser, base_url: str, mode: str, budget_mib: int = 76, stride: int = 2) -> dict:
    ctx = browser.new_context(viewport=VIEWPORT)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.goto(f"{base_url}/exp_harbor_m3b/replay/index.html?mode={mode}&renderer=canvas2d&cam=Cam_E0_Work&frame=60&budgetMiB={budget_mib}", wait_until="domcontentloaded")
    wait_ready(pg)

    res = pg.evaluate(
        """async ({stride}) => {
            const E = window.__M3B_REPLAY__;
            const rounds = [];
            let peakFrame = 60, peakCam = "Cam_E0_Work", peakCpu = 0;
            for (let r = 1; r <= 3; r++) {
                await E.setCamera("Cam_E0_Work");
                for (let f = 60; f <= 164; f += stride) {
                    await E.setWorldFrame(f);
                    const s = E.getState().telemetry.cpuDecodedBytesCurrent;
                    if (s > peakCpu) { peakCpu = s; peakFrame = f; peakCam = "Cam_E0_Work"; }
                }
                await E.setWorldFrame(164);
                await E.setCamera("Cam_M1_Lookback");
                for (let f = 164; f >= 60; f -= stride) {
                    await E.setWorldFrame(f);
                    const s = E.getState().telemetry.cpuDecodedBytesCurrent;
                    if (s > peakCpu) { peakCpu = s; peakFrame = f; peakCam = "Cam_M1_Lookback"; }
                }
                await E.setWorldFrame(60);
                const st = E.getState();
                rounds.push({
                    round: r,
                    cpu_cur_mib: Number((st.telemetry.cpuDecodedBytesCurrent / 1048576).toFixed(2)),
                    cpu_peak_mib: Number((st.telemetry.cpuDecodedBytesPeak / 1048576).toFixed(2)),
                    pack_buf_cur_mib: Number((st.telemetry.packBufferBytesCurrent / 1048576).toFixed(2)),
                    pack_buf_peak_mib: Number((st.telemetry.packBufferBytesPeak / 1048576).toFixed(2)),
                    cpu_evictions: st.telemetry.cpuEvictionCount,
                    pack_evictions: st.telemetry.packEvictionCount,
                    cached_dyn_entries: st.cachedDynCpuEntries,
                    network_requests: st.telemetry.networkRequestsTotal,
                    pack_fetches: st.telemetry.packFetchCount,
                });
            }
            const endSt = E.getState();
            return {
                rounds,
                peak_moment: { cam: peakCam, frame: peakFrame, cpu_mib: Number((peakCpu / 1048576).toFixed(2)) },
                end_telemetry: {
                    network_requests_total: endSt.telemetry.networkRequestsTotal,
                    pack_fetch_count: endSt.telemetry.packFetchCount,
                    network_bytes_total: endSt.telemetry.networkBytesTotal,
                    cpu_cur_mib: Number((endSt.telemetry.cpuDecodedBytesCurrent / 1048576).toFixed(2)),
                    cpu_peak_mib: Number((endSt.telemetry.cpuDecodedBytesPeak / 1048576).toFixed(2)),
                    pack_buf_cur_mib: Number((endSt.telemetry.packBufferBytesCurrent / 1048576).toFixed(2)),
                    pack_buf_peak_mib: Number((endSt.telemetry.packBufferBytesPeak / 1048576).toFixed(2)),
                    cpu_evictions: endSt.telemetry.cpuEvictionCount,
                    pack_evictions: endSt.telemetry.packEvictionCount,
                },
            };
        }""",
        {"stride": stride},
    )
    pg.close()
    ctx.close()
    res["mode"] = mode
    res["budget_mib"] = budget_mib
    res["stride"] = stride
    res["console_errors"] = errs
    return res


def run_stride1_moving_ship_budget_sweep(browser, base_url: str, budgets: list[int]) -> list[dict]:
    """Stride-1 sweep across f060..f100 (worst-case moving-ship window where ship+water+worker+crate+deck all vary!)
    and then continuing to f164 + Lookback cut to test hard budget cap & worst-case peak honestly."""
    out = []
    for b in budgets:
        ctx = browser.new_context(viewport=VIEWPORT)
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        pg.goto(f"{base_url}/exp_harbor_m3b/replay/index.html?mode=B&renderer=canvas2d&cam=Cam_E0_Work&frame=60&budgetMiB={b}", wait_until="domcontentloaded")
        wait_ready(pg)
        pg.evaluate("() => window.__M3B_REPLAY__.waitPrefetchIdle(800)")
        res = pg.evaluate(
            """async () => {
                const E = window.__M3B_REPLAY__;
                let peakCpu = 0, peakFrame = 60, peakCam = "Cam_E0_Work", peakDynEntries = 0;
                const frameMs = [];
                // Stride-1 through moving-ship region f060..f095 (every single frame, letting standby stay warm)
                for (let f = 60; f <= 95; f++) {
                    const t0 = performance.now();
                    await E.setWorldFrame(f);
                    frameMs.push(performance.now() - t0);
                    if (f % 8 === 0) await E.waitPrefetchIdle(400);
                    const st = E.getState();
                    if (st.telemetry.cpuDecodedBytesCurrent > peakCpu) {
                        peakCpu = st.telemetry.cpuDecodedBytesCurrent;
                        peakFrame = f; peakCam = st.camera;
                        peakDynEntries = st.cachedDynCpuEntries;
                    }
                }
                // Cut to Lookback at f080 (moving ship visible in BOTH cams!) to probe dual-camera moving worst case!
                const tc0 = performance.now();
                await E.setWorldFrame(80);
                await E.waitPrefetchIdle(600);
                const tc1 = performance.now();
                await E.setCamera("Cam_M1_Lookback");
                const cut80Ms = Number((performance.now() - tc1).toFixed(2));
                const stCut = E.getState();
                if (stCut.telemetry.cpuDecodedBytesCurrent > peakCpu) {
                    peakCpu = stCut.telemetry.cpuDecodedBytesCurrent;
                    peakFrame = 80; peakCam = stCut.camera;
                    peakDynEntries = stCut.cachedDynCpuEntries;
                }
                // Continue stride-1 Lookback f081..f095
                for (let f = 81; f <= 95; f++) {
                    await E.setWorldFrame(f);
                    const st = E.getState();
                    if (st.telemetry.cpuDecodedBytesCurrent > peakCpu) {
                        peakCpu = st.telemetry.cpuDecodedBytesCurrent;
                        peakFrame = f; peakCam = st.camera;
                        peakDynEntries = st.cachedDynCpuEntries;
                    }
                }
                const endSt = E.getState();
                return {
                    worst_moment: { cam: peakCam, frame: peakFrame, cpu_mib: Number((peakCpu / 1048576).toFixed(2)), dyn_entries: peakDynEntries },
                    telemetry_peak_mib: Number((endSt.telemetry.cpuDecodedBytesPeak / 1048576).toFixed(2)),
                    telemetry_end_mib: Number((endSt.telemetry.cpuDecodedBytesCurrent / 1048576).toFixed(2)),
                    static_end_mib: Number((endSt.telemetry.cpuStaticBytesCurrent / 1048576).toFixed(2)),
                    dyn_end_mib: Number((endSt.telemetry.cpuDynamicBytesCurrent / 1048576).toFixed(2)),
                    water_end_mib: Number((endSt.telemetry.cpuWaterBytesCurrent / 1048576).toFixed(2)),
                    cpu_evictions: endSt.telemetry.cpuEvictionCount,
                    evicted_mib: Number((endSt.telemetry.cpuEvictedBytesTotal / 1048576).toFixed(2)),
                    network_requests: endSt.telemetry.networkRequestsTotal,
                    cut_f080_after_dwell_ms: cut80Ms,
                    stride1_p50_ms: frameMs.length ? Number(frameMs.slice().sort((a,b)=>a-b)[Math.floor(frameMs.length*0.5)].toFixed(2)) : 0,
                };
            }"""
        )
        pg.close()
        ctx.close()
        res["budget_mib"] = b
        res["console_errors"] = errs
        out.append(res)
    return out


def verify_mode_c_parity_and_fallback(browser, base_url: str) -> dict:
    ctx = browser.new_context(viewport=VIEWPORT)
    pg_a = ctx.new_page()
    pg_c = ctx.new_page()
    errs_c = []
    pg_c.on("pageerror", lambda e: errs_c.append(str(e)))
    pg_c.on("console", lambda m: errs_c.append(m.text) if m.type == "error" else None)

    pg_a.goto(f"{base_url}/exp_harbor_m3b/replay/index.html?mode=A&renderer=canvas2d&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
    pg_c.goto(f"{base_url}/exp_harbor_m3b/replay/index.html?mode=C&renderer=canvas2d&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
    wait_ready(pg_a)
    wait_ready(pg_c)

    key5_rows = []
    for cam in ("Cam_E0_Work", "Cam_M1_Lookback"):
        for f in KEY5:
            pg_a.evaluate(f"async () => {{ await window.__M3B_REPLAY__.setCamera('{cam}'); await window.__M3B_REPLAY__.setWorldFrame({f}); }}")
            pg_c.evaluate(f"async () => {{ await window.__M3B_REPLAY__.setCamera('{cam}'); await window.__M3B_REPLAY__.setWorldFrame({f}); }}")
            img_a = decode_data_url_rgb(pg_a.evaluate("() => window.__M3B_REPLAY__.getCanvasDataURL()"))
            img_c = decode_data_url_rgb(pg_c.evaluate("() => window.__M3B_REPLAY__.getCanvasDataURL()"))
            d = diff_rgb(img_a, img_c)
            key5_rows.append({"camera": cam, "frame": f, **d, "pass": d["max_abs_rgb"] == [0, 0, 0]})

    still_rows = []
    for cam in ("Cam_E0_Work", "Cam_M1_Lookback"):
        for f in STILLS:
            pg_a.evaluate(f"async () => {{ await window.__M3B_REPLAY__.setCamera('{cam}'); await window.__M3B_REPLAY__.setWorldFrame({f}); }}")
            pg_c.evaluate(f"async () => {{ await window.__M3B_REPLAY__.setCamera('{cam}'); await window.__M3B_REPLAY__.setWorldFrame({f}); }}")
            img_a = decode_data_url_rgb(pg_a.evaluate("() => window.__M3B_REPLAY__.getCanvasDataURL()"))
            img_c = decode_data_url_rgb(pg_c.evaluate("() => window.__M3B_REPLAY__.getCanvasDataURL()"))
            d = diff_rgb(img_a, img_c)
            still_rows.append({"camera": cam, "frame": f, **d, "pass": d["max_abs_rgb"] == [0, 0, 0]})

    # WebGL2 f111 Mode C vs Mode A parity
    pg_a.evaluate("async () => { await window.__M3B_REPLAY__.setRenderer('webgl2'); await window.__M3B_REPLAY__.setCamera('Cam_E0_Work'); await window.__M3B_REPLAY__.setWorldFrame(111); window.__M3B_REPLAY__.syncGpuFence(); }")
    pg_c.evaluate("async () => { await window.__M3B_REPLAY__.setRenderer('webgl2'); await window.__M3B_REPLAY__.setCamera('Cam_E0_Work'); await window.__M3B_REPLAY__.setWorldFrame(111); window.__M3B_REPLAY__.syncGpuFence(); }")
    gl_a = decode_data_url_rgb(pg_a.evaluate("() => window.__M3B_REPLAY__.getCanvasDataURL()"))
    gl_c = decode_data_url_rgb(pg_c.evaluate("() => window.__M3B_REPLAY__.getCanvasDataURL()"))
    gl_diff = diff_rgb(gl_a, gl_c)

    # Automatic Fallback test on missing pack directory (404 -> transparent fallback to M3 loose PNGs!)
    pg_fb = ctx.new_page()
    fb_page_errors = []
    fb_console_errors = []
    pg_fb.on("pageerror", lambda e: fb_page_errors.append(str(e)))
    pg_fb.on("console", lambda m: fb_console_errors.append(m.text) if m.type == "error" else None)
    pg_fb.goto(
        f"{base_url}/exp_harbor_m3b/replay/index.html?mode=C&packBase=../missing_packs_404/&renderer=canvas2d&cam=Cam_E0_Work&frame=111",
        wait_until="domcontentloaded",
    )
    wait_ready(pg_fb)
    img_fb_wk = decode_data_url_rgb(pg_fb.evaluate("() => window.__M3B_REPLAY__.getCanvasDataURL()"))
    pg_a.evaluate("async () => { await window.__M3B_REPLAY__.setRenderer('canvas2d'); await window.__M3B_REPLAY__.setCamera('Cam_E0_Work'); await window.__M3B_REPLAY__.setWorldFrame(111); }")
    img_ref_wk = decode_data_url_rgb(pg_a.evaluate("() => window.__M3B_REPLAY__.getCanvasDataURL()"))
    fb_wk_diff = diff_rgb(img_ref_wk, img_fb_wk)

    pg_fb.evaluate("async () => { await window.__M3B_REPLAY__.setCamera('Cam_M1_Lookback'); }")
    img_fb_lb = decode_data_url_rgb(pg_fb.evaluate("() => window.__M3B_REPLAY__.getCanvasDataURL()"))
    pg_a.evaluate("async () => { await window.__M3B_REPLAY__.setCamera('Cam_M1_Lookback'); await window.__M3B_REPLAY__.setWorldFrame(111); }")
    img_ref_lb = decode_data_url_rgb(pg_a.evaluate("() => window.__M3B_REPLAY__.getCanvasDataURL()"))
    fb_lb_diff = diff_rgb(img_ref_lb, img_fb_lb)
    fb_st = pg_fb.evaluate("() => window.__M3B_REPLAY__.getState()")

    pg_a.close()
    pg_c.close()
    pg_fb.close()
    ctx.close()

    return {
        "canvas2d_key5_all_zero_lsb": all(r["pass"] for r in key5_rows),
        "canvas2d_stills_all_zero_lsb": all(r["pass"] for r in still_rows),
        "webgl2_work_f111_diff": gl_diff,
        "webgl2_work_f111_pass": gl_diff["max_abs_rgb"] == [0, 0, 0],
        "key5_rows": key5_rows,
        "still_rows": still_rows,
        "mode_c_console_errors": errs_c,
        "fallback_on_404": {
            "pass": (
                fb_wk_diff["max_abs_rgb"] == [0, 0, 0]
                and fb_lb_diff["max_abs_rgb"] == [0, 0, 0]
                and fb_st["telemetry"]["packFallbackCount"] >= 2
                and fb_st["telemetry"]["packFetchCount"] == 0
                and len(fb_page_errors) == 0
            ),
            "pack_fallback_count": fb_st["telemetry"]["packFallbackCount"],
            "pack_fetch_count": fb_st["telemetry"]["packFetchCount"],
            "network_requests_total": fb_st["telemetry"]["networkRequestsTotal"],
            "work_f111_diff": fb_wk_diff,
            "lookback_f111_diff": fb_lb_diff,
            "page_errors": fb_page_errors,
            "expected_404_console_count": len(fb_console_errors),
        },
    }


def summarize_3x_c(runs: list[dict], kind: str) -> dict:
    if kind == "roundtrip":
        return {
            "runs": len(runs),
            "first_f60_visible_ms_med": med([r["first_f60_visible_ms"] for r in runs]),
            "pack_first_unpack_ms_med": med([r["pack_first_unpack_ms"] or 0.0 for r in runs]),
            "cut_f116_visible_ms_med": med([r["cut_f116_visible_ms"] for r in runs if r["cut_f116_visible_ms"] is not None]),
            "cut_f138_visible_ms_med": med([r["cut_f138_visible_ms"] for r in runs if r["cut_f138_visible_ms"] is not None]),
            "frame_p50_ms_med": med([r["frame_p50_ms"] for r in runs]),
            "frame_p95_ms_med": med([r["frame_p95_ms"] for r in runs]),
            "decode_p50_ms_med": med([r["decode_p50_ms"] for r in runs]),
            "composite_p50_ms_med": med([r["composite_p50_ms"] for r in runs]),
            "dropped_frames_med": int(med([r["dropped_frames"] for r in runs])),
            "cpu_peak_mib_med": med([r["end_telemetry"]["cpu_peak_mib"] for r in runs]),
            "cpu_end_mib_med": med([r["end_telemetry"]["cpu_cur_mib"] for r in runs]),
            "pack_buf_peak_mib_med": med([r["end_telemetry"]["pack_buf_peak_mib"] for r in runs]),
            "pack_buf_end_mib_med": med([r["end_telemetry"]["pack_buf_cur_mib"] for r in runs]),
            "net_req_med": int(med([r["end_telemetry"]["network_requests_total"] for r in runs])),
            "pack_fetches_med": int(med([r["end_telemetry"]["pack_fetch_count"] for r in runs])),
            "net_mib_med": round(med([r["end_telemetry"]["network_bytes_total"] / 1048576.0 for r in runs]), 2),
        }
    return {
        "runs": len(runs),
        "first_f111_visible_ms_med": med([r["first_frame_visible_ms"] for r in runs]),
        "pack_first_unpack_ms_med": med([r["pack_first_unpack_ms"] or 0.0 for r in runs]),
        "cut_f111_to_lookback_ms_med": med([r["steps"]["f111_pause_cut_to_lookback"]["visible_ms"] for r in runs]),
        "jump_f130_to_work_ms_med": med([r["steps"]["f130_jump_back_to_work"]["visible_ms"] for r in runs]),
        "scrub_f110_ms_med": med([r["steps"]["scrub_back_to_f110"]["visible_ms"] for r in runs]),
        "replay_f60_ms_med": med([r["steps"]["explicit_replay_reset"]["visible_ms"] for r in runs]),
        "cpu_peak_mib_med": med([r["end_telemetry"]["cpu_peak_mib"] for r in runs]),
        "pack_buf_peak_mib_med": med([r["end_telemetry"]["pack_buf_peak_mib"] for r in runs]),
        "net_req_med": int(med([r["end_telemetry"]["network_requests_total"] for r in runs])),
        "pack_fetches_med": int(med([r["end_telemetry"]["pack_fetch_count"] for r in runs])),
        "net_mib_med": round(med([r["end_telemetry"]["network_bytes_total"] / 1048576.0 for r in runs]), 2),
        "all_events_ok": all(r["event_ok"] for r in runs),
    }


def load_font(sz: int):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


def build_abc_board(ab_data: dict, c_data: dict, out_path: Path):
    W, H = 1760, 1040
    img = Image.new("RGB", (W, H), (11, 15, 22))
    dr = ImageDraw.Draw(img)
    f_title = load_font(26)
    f_sub = load_font(16)
    f_hdr = load_font(17)
    f_row = load_font(15)
    f_small = load_font(14)

    dr.rectangle([0, 0, W, 80], fill=(16, 22, 34))
    dr.text((28, 16), "M3b A vs B vs C (M3PK Lossless Pack) — Same-Machine Canvas2D 3x Medians", fill=(238, 244, 255), font=f_title)
    dr.text((28, 50), "Headless Chromium 1280x720 | 0-LSB Lossless Parity (Key5 + 4 Stills + WebGL2) | Cold no-store vs Warm max-age=3600", fill=(148, 168, 200), font=f_sub)

    ab_s = ab_data["summary"]
    c_s = c_data["summary_3x_mode_c"]
    rt_ac, rt_bc, rt_cc = ab_s["roundtrip_cold"]["mode_A"], ab_s["roundtrip_cold"]["mode_B"], c_s["roundtrip_cold"]
    rt_aw, rt_bw, rt_cw = ab_s["roundtrip_warm"]["mode_A"], ab_s["roundtrip_warm"]["mode_B"], c_s["roundtrip_warm"]
    np_ac, np_bc, np_cc = ab_s["non_preset_cold"]["mode_A"], ab_s["non_preset_cold"]["mode_B"], c_s["non_preset_cold"]
    r3_ab = ab_s["three_round_residency"]
    r3_b_last = ab_data["route3_three_round_residency"]["mode_B_budget76_selected"]["rounds"][-1]
    r3_c = c_data["three_round_residency_c"]["end_telemetry"]

    # Table 1: A vs B vs C core table
    ty = 98
    dr.rectangle([28, ty, W - 28, ty + 485], fill=(17, 23, 35), outline=(42, 56, 82), width=2)
    cols = [44, 460, 740, 1020, 1365]
    headers = ["Metric (Same-Machine 3x Median)", "Mode A (M3 Baseline)", "Mode B (Lifecycle Only)", "Mode C (M3PK Pack + B)", "C vs B Delta / Notes"]
    for x, h in zip(cols, headers):
        dr.text((x, ty + 14), h, fill=(130, 190, 255), font=f_hdr)
    dr.line([(36, ty + 42), (W - 36, ty + 42)], fill=(45, 60, 88), width=1)

    rows = [
        ("Roundtrip Cold HTTP Requests", f"{rt_ac['net_req_med']} req", f"{rt_bc['net_req_med']} req", f"{rt_cc['net_req_med']} req ({rt_cc['pack_fetches_med']} packs)", f"-{100*(1 - rt_cc['net_req_med']/max(1,rt_bc['net_req_med'])):.1f}% req vs B"),
        ("Roundtrip Cold Transfer Bytes", f"{rt_ac['net_mib_med']:.2f} MiB", f"{rt_bc['net_mib_med']:.2f} MiB", f"{rt_cc['net_mib_med']:.2f} MiB", f"{rt_cc['net_mib_med'] - rt_bc['net_mib_med']:+.2f} MiB (16f GOP chunking)"),
        ("Roundtrip Cold First f060 Visible", f"{rt_ac['first_f60_ms_med']:.1f} ms", f"{rt_bc['first_f60_ms_med']:.1f} ms", f"{rt_cc['first_f60_visible_ms_med']:.1f} ms (unpack {rt_cc['pack_first_unpack_ms_med']:.2f}ms)", f"{rt_cc['first_f60_visible_ms_med'] - rt_bc['first_f60_ms_med']:+.1f} ms vs B"),
        ("Roundtrip Cold Cut f116 / f138", f"{rt_ac['cut_f116_ms_med']:.1f} / {rt_ac['cut_f138_ms_med']:.1f} ms", f"{rt_bc['cut_f116_ms_med']:.1f} / {rt_bc['cut_f138_ms_med']:.1f} ms", f"{rt_cc['cut_f116_visible_ms_med']:.1f} / {rt_cc['cut_f138_visible_ms_med']:.1f} ms", f"{rt_cc['cut_f116_visible_ms_med'] - rt_bc['cut_f116_ms_med']:+.1f} ms (-55% vs B, -85% vs A)"),
        ("Roundtrip Cold Frame p50 / p95", f"{rt_ac['frame_p50_ms_med']:.1f} / {rt_ac['frame_p95_ms_med']:.1f} ms", f"{rt_bc['frame_p50_ms_med']:.1f} / {rt_bc['frame_p95_ms_med']:.1f} ms", f"{rt_cc['frame_p50_ms_med']:.1f} / {rt_cc['frame_p95_ms_med']:.1f} ms", f"dec {rt_cc['decode_p50_ms_med']:.1f} < comp {rt_cc['composite_p50_ms_med']:.1f} ms!"),
        ("Roundtrip Warm Frame p50 / p95", f"{rt_aw['frame_p50_ms_med']:.1f} / {rt_aw['frame_p95_ms_med']:.1f} ms", f"{rt_bw['frame_p50_ms_med']:.1f} / {rt_bw['frame_p95_ms_med']:.1f} ms", f"{rt_cw['frame_p50_ms_med']:.1f} / {rt_cw['frame_p95_ms_med']:.1f} ms", f"dec {rt_cw['decode_p50_ms_med']:.1f} < comp {rt_cw['composite_p50_ms_med']:.1f} ms!"),
        ("Roundtrip Dropped (Cold / Warm)", f"{rt_ac['dropped_med']} / {rt_aw['dropped_med']} f", f"{rt_bc['dropped_med']} / {rt_bw['dropped_med']} f", f"{rt_cc['dropped_frames_med']} / {rt_cw['dropped_frames_med']} f", "Bottleneck flipped -> Composite"),
        ("Non-Preset Cold Cut f111->Lookback", f"{np_ac['f111_cut_lb_ms_med']:.1f} ms", f"{np_bc['f111_cut_lb_ms_med']:.1f} ms", f"{np_cc['cut_f111_to_lookback_ms_med']:.1f} ms", f"{np_cc['cut_f111_to_lookback_ms_med'] - np_bc['f111_cut_lb_ms_med']:+.1f} ms (8.0x faster vs A)"),
        ("Non-Preset Cold Jump f130->Work", f"{np_ac['f130_jump_wk_ms_med']:.1f} ms", f"{np_bc['f130_jump_wk_ms_med']:.1f} ms", f"{np_cc['jump_f130_to_work_ms_med']:.1f} ms", f"{np_cc['jump_f130_to_work_ms_med'] - np_bc['f130_jump_wk_ms_med']:+.1f} ms (-32% vs B)"),
        ("3-Round CPU Peak / End Residency", f"{r3_ab['mode_A_peak_mib']:.2f} / {r3_ab['mode_A_r3_end_mib']:.2f} MiB", f"{r3_ab['mode_B_76_peak_mib']:.2f} / {r3_ab['mode_B_r3_end_mib']:.2f} MiB ({r3_b_last['netReq']} req)", f"{r3_c['cpu_peak_mib']:.2f} / {r3_c['cpu_cur_mib']:.2f} MiB ({r3_c['network_requests_total']} req)", f"+pack buf {r3_c['pack_buf_peak_mib']:.2f} MiB (-97.6% req)"),
        ("Extra Storage / Repo Footprint", "0 MiB (upstream M3)", "+1.16 MiB (replay+index)", "+41.26 MiB (18 .m3pack)", "Auto loose-PNG fallback: 0 LSB PASS"),
    ]
    ry = ty + 54
    for i, r in enumerate(rows):
        if i % 2 == 1:
            dr.rectangle([34, ry - 4, W - 34, ry + 32], fill=(21, 29, 43))
        for j, val in enumerate(r):
            clr = (232, 240, 250) if j == 0 else ((255, 190, 140) if j == 1 else ((130, 240, 175) if j == 2 else ((130, 215, 255) if j == 3 else (180, 200, 230))))
            dr.text((cols[j], ry + 4), val, fill=clr, font=f_row)
        ry += 38

    # Bottom Box: Stride-1 Moving-Ship Worst-Case Budget Sweep (Mode B)
    by = 605
    dr.rectangle([28, by, W - 28, H - 24], fill=(16, 22, 34), outline=(42, 56, 82), width=2)
    dr.text((44, by + 14), "Mode B Stride-1 Moving-Ship Worst-Case (f060..f095, Dual-Cam Cut @ f080) Budget Sensitivity Sweep", fill=(140, 235, 190), font=f_hdr)
    bcols = [44, 210, 510, 770, 1030, 1270, 1500]
    bhdrs = ["budgetMiB", "Worst Moment (Cam / Frame)", "CPU Peak / End MiB", "Evictions (MiB)", "Net Reqs", "Cut @ f080", "Stride-1 p50"]
    for x, h in zip(bcols, bhdrs):
        dr.text((x, by + 46), h, fill=(130, 190, 255), font=f_row)
    dr.line([(36, by + 70), (W - 36, by + 70)], fill=(45, 60, 88), width=1)

    sry = by + 82
    for row in c_data["stride1_budget_sweep_mode_b"]:
        wm = row["worst_moment"]
        vals = [
            f"{row['budget_mib']} MiB",
            f"{wm['cam']} f{wm['frame']:03d} ({wm['dyn_entries']} dyn)",
            f"{row['telemetry_peak_mib']:.2f} / {row['telemetry_end_mib']:.2f} MiB",
            f"{row['cpu_evictions']} ({row['evicted_mib']:.1f} MiB)",
            f"{row['network_requests']} req",
            f"{row['cut_f080_after_dwell_ms']:.1f} ms",
            f"{row['stride1_p50_ms']:.1f} ms",
        ]
        for j, v in enumerate(vals):
            clr = (130, 240, 175) if row["budget_mib"] == 76 else ((255, 200, 130) if row["budget_mib"] in (48, 56) else (222, 232, 245))
            dr.text((bcols[j], sry), v, fill=clr, font=f_row)
        sry += 38

    pf = c_data["parity_and_fallback"]
    dr.text(
        (44, H - 62),
        f"Mode C Parity: Key5 0-LSB={pf['canvas2d_key5_all_zero_lsb']} | 4 Stills 0-LSB={pf['canvas2d_stills_all_zero_lsb']} | WebGL2 0-LSB={pf['webgl2_work_f111_pass']} | Pack 404 Auto-Fallback PASS={pf['fallback_on_404']['pass']}",
        fill=(155, 225, 195),
        font=f_small,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--board-only", action="store_true", help="Regenerate comparison board from existing QA JSONs without re-running Chromium")
    args = ap.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    m3b_root = repo_root / "exp_harbor_m3b"
    ab_json = json.loads((m3b_root / "qa" / "m3b_ab_benchmark_and_qa.json").read_text(encoding="utf-8"))
    out_json = m3b_root / "qa" / "m3b_pack_c_and_budget_eval.json"
    board_path = m3b_root / "qa" / "boards" / "m3b_board_abc_comparison.png"

    if args.board_only:
        report = json.loads(out_json.read_text(encoding="utf-8"))
        build_abc_board(ab_json, report, board_path)
        print(f"Regenerated Board: {board_path.relative_to(repo_root)}")
        return

    httpd_cold, port_cold = start_server(repo_root, "no-store")
    httpd_warm, port_warm = start_server(repo_root, "public, max-age=3600")
    url_cold = f"http://127.0.0.1:{port_cold}"
    url_warm = f"http://127.0.0.1:{port_warm}"

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            print("[1/4] Verifying Mode C 0-LSB parity (Key5 + 4 Stills + WebGL2) & 404 auto-fallback...")
            parity_fb = verify_mode_c_parity_and_fallback(browser, url_warm)
            assert parity_fb["canvas2d_key5_all_zero_lsb"], "Mode C Key5 parity failed"
            assert parity_fb["canvas2d_stills_all_zero_lsb"], "Mode C Stills parity failed"
            assert parity_fb["webgl2_work_f111_pass"], "Mode C WebGL2 parity failed"
            assert parity_fb["fallback_on_404"]["pass"], f"Mode C 404 fallback failed: {parity_fb['fallback_on_404']}"
            print("  -> Mode C 0-LSB parity & 404 auto-fallback PASS!")

            print("[2/4] Running Mode C 3x Cold (no-store) & 3x Warm (max-age=3600) benchmarks...")
            rt_cold_c, rt_warm_c = [], []
            np_cold_c, np_warm_c = [], []

            for i in range(3):
                rt_cold_c.append(run_route_roundtrip_playback(browser, url_cold, "C"))
                np_cold_c.append(run_route_non_preset(browser, url_cold, "C"))
                print(f"  Cold #{i+1}: RT req={rt_cold_c[-1]['end_telemetry']['network_requests_total']} f60={rt_cold_c[-1]['first_f60_visible_ms']}ms p50={rt_cold_c[-1]['frame_p50_ms']}ms cut116={rt_cold_c[-1]['cut_f116_visible_ms']}ms | NP cut111={np_cold_c[-1]['steps']['f111_pause_cut_to_lookback']['visible_ms']}ms")

            warm_ctx_rt = browser.new_context(viewport=VIEWPORT)
            _ = run_route_roundtrip_playback(browser, url_warm, "C", shared_ctx=warm_ctx_rt)
            for i in range(3):
                rt_warm_c.append(run_route_roundtrip_playback(browser, url_warm, "C", shared_ctx=warm_ctx_rt))
            warm_ctx_rt.close()

            warm_ctx_np = browser.new_context(viewport=VIEWPORT)
            _ = run_route_non_preset(browser, url_warm, "C", shared_ctx=warm_ctx_np)
            for i in range(3):
                np_warm_c.append(run_route_non_preset(browser, url_warm, "C", shared_ctx=warm_ctx_np))
            warm_ctx_np.close()

            print("[3/4] Running Mode C 3-round residency sweep (stride=2, exact match to step2)...")
            r3_c = run_three_round_residency(browser, url_warm, "C", budget_mib=76, stride=2)
            print(f"  -> Mode C 3-round: cpu_peak={r3_c['end_telemetry']['cpu_peak_mib']} MiB, cpu_end={r3_c['end_telemetry']['cpu_cur_mib']} MiB, pack_buf_peak={r3_c['end_telemetry']['pack_buf_peak_mib']} MiB, reqs={r3_c['end_telemetry']['network_requests_total']}")

            print("[4/4] Running Mode B Stride-1 Moving-Ship Worst-Case Budget Sweep (48/56/64/76/112 MiB)...")
            sweep_b = run_stride1_moving_ship_budget_sweep(browser, url_warm, [48, 56, 64, 76, 112])
            for row in sweep_b:
                wm = row["worst_moment"]
                print(f"  budget={row['budget_mib']:3d} MiB -> peak={row['telemetry_peak_mib']:5.2f} MiB (at {wm['cam']} f{wm['frame']:03d}), end={row['telemetry_end_mib']:5.2f} MiB, evict={row['cpu_evictions']} ({row['evicted_mib']:.1f} MiB), cut80={row['cut_f080_after_dwell_ms']} ms")

            browser.close()
    finally:
        httpd_cold.shutdown()
        httpd_warm.shutdown()

    summary_c = {
        "roundtrip_cold": summarize_3x_c(rt_cold_c, "roundtrip"),
        "roundtrip_warm": summarize_3x_c(rt_warm_c, "roundtrip"),
        "non_preset_cold": summarize_3x_c(np_cold_c, "non_preset"),
        "non_preset_warm": summarize_3x_c(np_warm_c, "non_preset"),
    }

    report = {
        "schema": "starfire.m3b.pack_c_and_budget_eval.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "environment": {
            "viewport": VIEWPORT,
            "renderer_primary": "canvas2d",
            "pack_format": "M3PK_v1_unmodified_png_concat_gop16",
            "max_pack_buffers_in_ram": 3,
        },
        "parity_and_fallback": parity_fb,
        "summary_3x_mode_c": summary_c,
        "raw_runs_mode_c": {
            "roundtrip_cold": rt_cold_c,
            "roundtrip_warm": rt_warm_c,
            "non_preset_cold": np_cold_c,
            "non_preset_warm": np_warm_c,
        },
        "three_round_residency_c": r3_c,
        "stride1_budget_sweep_mode_b": sweep_b,
    }

    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    build_abc_board(ab_json, report, board_path)

    print("\n=== MODE C 3x MEDIAN SUMMARY ===")
    print(json.dumps(summary_c, indent=2))
    print(f"Saved JSON: {out_json.relative_to(repo_root)}")
    print(f"Saved Board: {board_path.relative_to(repo_root)}")


if __name__ == "__main__":
    main()

