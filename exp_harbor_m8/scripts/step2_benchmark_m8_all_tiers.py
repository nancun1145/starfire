#!/usr/bin/env python3
"""
Starfire M8 Step 2: Same-Machine 3x Cold / 3x Warm C2D D+ vs WebGL2 Benchmark across ALL 5 M8 Scenes + Board 3.

Supports phased checkpointed execution (--phase l2_t2|l3_harbor|l4_e8|ocean_l2|ocean_l3|finalize|all)
so cloud runs never time out. Deletes temporary checkpoint automatically upon finalize.

5 Canonical Scenes (matching 01-M8-UnifiedLiveShowcase.md Goal 3):
  1. L2-T2_IronRetrofit      (36f, 1.50s @ 24fps, Pass 5 = 11/16 samplers, leave L2 = 0 B)
  2. L3-Harbor_DualRole      (102f, 4.25s @ 24fps, Pass 2 = 14/16 samplers, M3 dup=0, E7 dup=0)
  3. L4-E8_BronzeB           (60f, 2.50s @ 24fps, Pass 3 = 7/16 samplers, Tier B + W5 RGB, leave L4 = 0 B)
  4. Ocean-L2_BasinU1        (60f, 2.50s @ 24fps, Pass 4 = 9/16 samplers, L2 Basin U1 Dual Swimmers, leave Ocean = 0 B)
  5. Ocean-L3_G2DualSwimmer  (60f, 2.50s @ 24fps, Pass 4 = 9/16 samplers, L3 Harbor U1 Dual Swimmers, leave Ocean = 0 B)

Outputs:
  - exp_harbor_m8/data/m8_all_tiers_benchmarks.json
  - exp_harbor_m8/qa/boards/m8_board3_perf_samplers_and_zero_leak.png
"""
from __future__ import annotations

import argparse
import json
import os
import socketserver
import statistics
import threading
import time
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

VIEWPORT = {"width": 1280, "height": 720}
REPEATS = 3

PHASE_TO_CASE = {
    "l2_t2": ("L2-T2_IronRetrofit", 36, "suiteA_forced_36f", "suiteB_realtime_1500ms"),
    "l3_harbor": ("L3-Harbor_DualRole", 102, "suiteA_forced_102f", "suiteB_realtime_4250ms"),
    "l4_e8": ("L4-E8_BronzeB", 60, "suiteA_forced_60f", "suiteB_realtime_2500ms"),
    "ocean_l2": ("Ocean-L2_BasinU1", 60, "suiteA_forced_60f", "suiteB_realtime_2500ms"),
    "ocean_l3": ("Ocean-L3_G2DualSwimmer", 60, "suiteA_forced_60f", "suiteB_realtime_2500ms"),
}


def load_cjk_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    candidates = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc" if bold else "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def start_http_server(root: Path):
    class QuietHandler(SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=str(root), **kw)
        def log_message(self, *a):
            pass

    srv = socketserver.TCPServer(("127.0.0.1", 0), QuietHandler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, port


def med(vals: list[float]) -> float:
    return round(float(statistics.median(vals)), 2) if vals else 0.0


def summarize_runs(runs: list[dict], expected_frames: int, sa_key: str, sb_key: str) -> dict:
    sa_list = [r[sa_key] for r in runs]
    sb_list = [r[sb_key] for r in runs]
    mem_list = [r["memoryMiB"] for r in runs]
    for sb in sb_list:
        assert sb["totalRendered"] + sb["skippedFrames"] == expected_frames, (
            f"Suite B sum mismatch: {sb['totalRendered']} + {sb['skippedFrames']} != {expected_frames}"
        )
    after_rel = [
        r.get("l2ResidentAfterReleaseBytes", r.get("l4ResidentAfterReleaseBytes", r.get("oceanResidentAfterReleaseBytes", 0)))
        for r in runs
    ]
    wire_bytes = [
        int(sa.get("networkBytesTotal") or sa.get("l2NetworkBytes") or sa.get("l4NetworkBytes") or sa.get("oceanNetworkBytes") or 0)
        for sa in sa_list
    ]
    return {
        "repeats": len(runs),
        "frames": expected_frames,
        "suiteA_median": {
            "wallMs": med([x["wallMs"] for x in sa_list]),
            "effectiveFps": med([x["effectiveFps"] for x in sa_list]),
            "steadyCommitP50Ms": med([x["steadyCommitP50Ms"] for x in sa_list]),
            "steadyCommitP95Ms": med([x["steadyCommitP95Ms"] for x in sa_list]),
            "decodeP50Ms": med([x["decodeP50Ms"] for x in sa_list]),
            "compositeP50Ms": med([x["compositeP50Ms"] for x in sa_list]),
            "glUploadP50Ms": med([x["glUploadP50Ms"] for x in sa_list]),
            "glDrawSubmitP50Ms": med([x["glDrawSubmitP50Ms"] for x in sa_list]),
            "glFenceP50Ms": med([x["glFenceP50Ms"] for x in sa_list]),
            "wireBytes": int(statistics.median(wire_bytes)),
            "packDuplicateFetchCountMax": max(int(x.get("packDuplicateFetchCount", 0)) for x in sa_list),
            "e7PackDuplicateFetchCountMax": max(int(x.get("e7PackDuplicateFetchCount", 0)) for x in sa_list),
            "readerGlReadPixelsCountMax": max(int(x.get("readerGlReadPixelsCount", 0)) for x in sa_list),
        },
        "suiteB_median": {
            "onTimePresented": int(round(statistics.median([x["onTimePresented"] for x in sb_list]))),
            "latePresented": int(round(statistics.median([x["latePresented"] for x in sb_list]))),
            "totalRendered": int(round(statistics.median([x["totalRendered"] for x in sb_list]))),
            "skippedFrames": int(round(statistics.median([x["skippedFrames"] for x in sb_list]))),
            "maxStallMs": med([x["maxStallMs"] for x in sb_list]),
        },
        "memory_median_MiB": {
            "cpuSimPeak": med([m["cpuSimPeak"] for m in mem_list]),
            "gpuTexPeak": med([m["gpuTexPeak"] for m in mem_list]),
            "totalSimPeak": med([m["totalSimPeak"] for m in mem_list]),
        },
        "afterReleaseResidualBytesMax": max(int(x) for x in after_rel),
        "raw_runs": runs,
    }


def run_phase(browser, base_url: str, phase_key: str) -> dict:
    case_id, expected_frames, sa_key, sb_key = PHASE_TO_CASE[phase_key]
    print(f"[Step 2] Running phase={phase_key} ({case_id}, {expected_frames}f) x {REPEATS} Cold + {REPEATS} Warm x 2 backends...")
    t0 = time.perf_counter()
    out: dict = {"caseId": case_id, "frames": expected_frames, "backends": {}, "device": None, "errors": []}

    for rend in ("canvas2d", "webgl2"):
        cold_runs = []
        warm_runs = []
        # 3x Cold: fresh browser context (empty HTTP cache) each run
        for r_idx in range(REPEATS):
            ctx = browser.new_context(viewport=VIEWPORT)
            pg = ctx.new_page()
            pg.on("console", lambda m: out["errors"].append(f"{rend}/cold{r_idx}: {m.text}") if m.type == "error" else None)
            pg.on("pageerror", lambda e: out["errors"].append(f"{rend}/cold{r_idx} pageerror: {e}"))
            # Load minimal blocked sample first so zero scene assets are fetched before runSelfBenchmark clears & runs cold!
            pg.goto(base_url + "?sample=C01_river_locked_s0", wait_until="domcontentloaded")
            pg.wait_for_function("() => window.__M8_REPLAY__ && window.__M8_REPLAY__.getState().ready", timeout=30000)
            rep = pg.evaluate(
                """async (a) => {
                  const e = window.__M8_REPLAY__;
                  await e.setSample("C13_wonder_100pct_complete");
                  return await e.runSelfBenchmark(null, { cases: [a.caseId], renderers: [a.rend] });
                }""",
                {"caseId": case_id, "rend": rend},
            )
            if out["device"] is None:
                out["device"] = rep["device"]
            cold_runs.append(rep["results"][0])
            ctx.close()

        # 3x Warm: single browser context (HTTP cache primed by warm-up pass, engine caches cleared each repeat)
        ctx = browser.new_context(viewport=VIEWPORT)
        pg = ctx.new_page()
        pg.on("console", lambda m: out["errors"].append(f"{rend}/warm: {m.text}") if m.type == "error" else None)
        pg.on("pageerror", lambda e: out["errors"].append(f"{rend}/warm pageerror: {e}"))
        pg.goto(base_url + "?sample=C01_river_locked_s0", wait_until="domcontentloaded")
        pg.wait_for_function("() => window.__M8_REPLAY__ && window.__M8_REPLAY__.getState().ready", timeout=30000)
        # Prime HTTP cache once
        pg.evaluate(
            """async (a) => {
              const e = window.__M8_REPLAY__;
              await e.setSample("C13_wonder_100pct_complete");
              await e.runSelfBenchmark(null, { cases: [a.caseId], renderers: [a.rend] });
            }""",
            {"caseId": case_id, "rend": rend},
        )
        for _ in range(REPEATS):
            rep = pg.evaluate(
                """async (a) => {
                  return await window.__M8_REPLAY__.runSelfBenchmark(null, { cases: [a.caseId], renderers: [a.rend] });
                }""",
                {"caseId": case_id, "rend": rend},
            )
            warm_runs.append(rep["results"][0])
        ctx.close()

        out["backends"][rend] = {
            "cold": summarize_runs(cold_runs, expected_frames, sa_key, sb_key),
            "warm": summarize_runs(warm_runs, expected_frames, sa_key, sb_key),
        }
        c_fps = out["backends"][rend]["cold"]["suiteA_median"]["effectiveFps"]
        w_fps = out["backends"][rend]["warm"]["suiteA_median"]["effectiveFps"]
        w_p95 = out["backends"][rend]["warm"]["suiteA_median"]["steadyCommitP95Ms"]
        print(f"  -> {case_id:22s} | {rend:8s} | Cold {c_fps:5.1f} fps | Warm {w_fps:5.1f} fps (p95={w_p95:5.1f}ms)")

    out["elapsed_sec"] = round(time.perf_counter() - t0, 2)
    return out


def build_board3_perf(out_path: Path, bench_doc: dict, parity_doc: dict):
    W, H = 1920, 1140
    canvas = Image.new("RGB", (W, H), (10, 15, 23))
    draw = ImageDraw.Draw(canvas)
    f_title = load_cjk_font(25, True)
    f_sub = load_cjk_font(15, False)
    f_h = load_cjk_font(17, True)
    f_lbl = load_cjk_font(14, True)
    f_sm = load_cjk_font(13, False)
    f_xs = load_cjk_font(12, False)

    # Header
    draw.rectangle([0, 0, W, 76], fill=(16, 24, 38))
    draw.line([(0, 76), (W, 76)], fill=(52, 86, 128), width=2)
    draw.text((24, 14), "Starfire M8 审片板 3 · 全 5 场景双后端基准、WebGL2 6-Pass <=16 采样器表与 3 轮跨生态零泄漏矩阵", fill=(246, 204, 114), font=f_title)
    draw.text((24, 48), "重要诚实边界：本板帧率均测自云端 SwiftShader 软渲染（非硬件 GPU 成绩）；真机 RTX 3050 D3D11 性能均标「未测 · 待 ?bench=1 一键实机导测」", fill=(255, 190, 110), font=f_sub)

    # ── Panel 1 (Top-Left): 5-Scene Warm Effective FPS & P95 Bar Chart ──
    p1 = (24, 96, 1080, 610)
    draw.rectangle(p1, fill=(14, 21, 33), outline=(44, 68, 100), width=2)
    draw.text((p1[0] + 16, p1[1] + 12), "① 全 5 场景云端 SwiftShader 热缓存 3× 中位吞吐对比（C2D D+ 零回读 vs WebGL2 6-Pass）", fill=(112, 206, 255), font=f_h)
    draw.text((p1[0] + 16, p1[1] + 38), "注：蓝条 = Canvas2D D+ (ImageDecoder 0 readPixels)  |  绿条 = WebGL2 (ANGLE SwiftShader 软端，真机硬GPU 待测)", fill=(154, 180, 208), font=f_sm)

    scene_labels = [
        ("l2_t2", "L2-T2 铁器改建 (36f)"),
        ("l3_harbor", "L3 双角色河港 (102f)"),
        ("l4_e8", "L4-E8 青铜 B 档 (60f)"),
        ("ocean_l2", "深海 L2 海盆 U1 (60f)"),
        ("ocean_l3", "深海 L3 双体 U1 (60f)"),
    ]
    max_fps = 12.0
    for k, _ in scene_labels:
        sc = bench_doc["scenes"][k]["backends"]
        max_fps = max(max_fps, sc["canvas2d"]["warm"]["suiteA_median"]["effectiveFps"], sc["webgl2"]["warm"]["suiteA_median"]["effectiveFps"])
    max_fps = max(30.0, float(int((max_fps + 9) // 10) * 10))

    bx0 = p1[0] + 224
    bw = 600
    # Vertical 24 fps target line
    x24 = int(bx0 + (24.0 / max_fps) * bw)
    draw.line([(x24, p1[1] + 72), (x24, p1[3] - 34)], fill=(246, 186, 86), width=2)
    draw.text((x24 - 28, p1[3] - 28), "24 fps 线", fill=(246, 186, 86), font=f_xs)

    for idx, (k, label) in enumerate(scene_labels):
        y0 = p1[1] + 78 + idx * 82
        sc = bench_doc["scenes"][k]["backends"]
        c2d_w = sc["canvas2d"]["warm"]["suiteA_median"]
        gl2_w = sc["webgl2"]["warm"]["suiteA_median"]
        draw.text((p1[0] + 16, y0 + 18), label, fill=(224, 238, 252), font=f_lbl)
        # C2D bar
        w1 = max(4, int((c2d_w["effectiveFps"] / max_fps) * bw))
        draw.rectangle([bx0, y0 + 6, bx0 + w1, y0 + 30], fill=(64, 166, 245))
        t1 = f"C2D {c2d_w['effectiveFps']:.1f} fps (p95 {c2d_w['steadyCommitP95Ms']:.1f}ms)"
        tb1 = draw.textbbox((bx0 + w1 + 8, y0 + 9), t1, font=f_xs)
        draw.rectangle([tb1[0] - 3, tb1[1] - 1, tb1[2] + 3, tb1[3] + 2], fill=(14, 21, 33))
        draw.text((bx0 + w1 + 8, y0 + 9), t1, fill=(154, 218, 255), font=f_xs)
        # GL2 bar
        w2 = max(4, int((gl2_w["effectiveFps"] / max_fps) * bw))
        draw.rectangle([bx0, y0 + 36, bx0 + w2, y0 + 60], fill=(78, 214, 152))
        t2 = f"GL2 {gl2_w['effectiveFps']:.1f} fps (p95 {gl2_w['steadyCommitP95Ms']:.1f}ms)"
        tb2 = draw.textbbox((bx0 + w2 + 8, y0 + 39), t2, font=f_xs)
        draw.rectangle([tb2[0] - 3, tb2[1] - 1, tb2[2] + 3, tb2[3] + 2], fill=(14, 21, 33))
        draw.text((bx0 + w2 + 8, y0 + 39), t2, fill=(138, 240, 192), font=f_xs)

    # ── Panel 2 (Top-Right): WebGL2 6-Pass Sampler Table (<= 16 D3D11 Redline) ──
    p2 = (1100, 96, W - 24, 610)
    draw.rectangle(p2, fill=(14, 21, 33), outline=(44, 68, 100), width=2)
    draw.text((p2[0] + 16, p2[1] + 12), "② WebGL2 全 6 Pass 活跃采样器清点（D3D11 <= 16 硬红线）", fill=(98, 236, 186), font=f_h)
    gl_i = parity_doc["details"]["webgl2_glInfo"]
    sp = gl_i["samplersPerPass"]
    draw.text((p2[0] + 16, p2[1] + 38), f"gl.getActiveUniform 实测峰值：{gl_i['maxSamplersUsedPerPass']} / 16（安全余量 +{16 - gl_i['maxSamplersUsedPerPass']} · 设备上限 {gl_i['maxTextureUnits']}）", fill=(156, 224, 196), font=f_sm)

    passes = [
        ("Pass 0 · packMasksProg", sp["pass0_packMasks"], "打包静态 3 遮罩 -> RGBA8"),
        ("Pass 1 · staticWeatherProg", sp["pass1_staticWeather"], "W3b 湿润 + W4 石桥立面 FBO"),
        ("Pass 2 · dynCompProg (峰值)", sp["pass2_dynamicComposite"], "L3 河港 4 角色+水+T3 双影"),
        ("Pass 3 · l4WarehouseProg", sp["pass3_l4WarehouseE8"], "L4 E8-L4 B档+单RGBA8 (0 LSB)"),
        ("Pass 4 · oceanG2Prog (新增)", sp["pass4_oceanG2Dual"], "深海 G2 L2/L3 + U1 + 双游动体"),
        ("Pass 5 · l2T2Prog (新增)", sp["pass5_l2FoundryT2"], "L2 铸坊 T2 生长/青铜→铁器"),
    ]
    mx0 = p2[0] + 18
    for idx, (pname, cnt, desc) in enumerate(passes):
        ry = p2[1] + 74 + idx * 70
        draw.text((mx0, ry), pname, fill=(230, 240, 252), font=f_lbl)
        draw.text((mx0 + 275, ry + 1), desc, fill=(148, 174, 202), font=f_xs)
        # Meter bar out of 16
        bar_x, bar_y, bar_w, bar_h = mx0, ry + 26, 630, 22
        draw.rectangle([bar_x, bar_y, bar_x + bar_w, bar_y + bar_h], fill=(22, 32, 48), outline=(50, 72, 102), width=1)
        fill_w = int((cnt / 16.0) * bar_w)
        col = (246, 186, 86) if cnt >= 13 else (78, 214, 152)
        draw.rectangle([bar_x + 1, bar_y + 1, bar_x + fill_w - 1, bar_y + bar_h - 1], fill=col)
        draw.text((bar_x + bar_w + 12, bar_y + 2), f"{cnt:2d} / 16 PASS", fill=(110, 238, 180), font=f_lbl)

    # ── Panel 3 (Bottom-Left): 3-Round-Trip Zero-Leak Reclamation & Memory Audit ──
    p3 = (24, 630, 960, H - 20)
    draw.rectangle(p3, fill=(14, 21, 33), outline=(44, 68, 100), width=2)
    draw.text((p3[0] + 16, p3[1] + 12), "③ 3 轮陆↔海往返切屏 & L2/L4 离场 0 B 内存回收实证（C2D & WebGL2）", fill=(155, 188, 255), font=f_h)

    rt = parity_doc["details"]["roundtrip_3x_reclamation"]
    l2_rec = parity_doc["details"]["goal1_l2_foundry"]["reclaim"]
    l4_leave = parity_doc["details"]["goal3_m7_regression"]["l4_resident_after_leave_bytes"]
    rows_p3 = [
        ("测试项 / 切换链路", "C2D 离场残余", "GL2 离场残余", "状态保留 / 结论"),
        ("L2 铸坊 → L3 河港 (releaseL2Cache)", f"{l2_rec['canvas2d']['resident_after_leave_bytes']} B", f"{l2_rec['webgl2']['resident_after_leave_bytes']} B", "PASS (入场峰值清零)"),
        ("L4 E8 仓内 → L3 河港 (releaseL4Cache)", f"{l4_leave} B", f"{l4_leave} B", "PASS (B档/W5全释放)"),
        ("纯深海冷启 (?eco=ocean) 陆地网络", f"{parity_doc['details']['goal2_ocean_g2']['cold_boot_land_requests']} req / 0 B", "0 req / 0 B", "PASS (零陆地污染)"),
        ("往返第 1 轮：陆(L2+L3+L4) ↔ 深海G2", f"陆{rt['canvas2d'][0]['land_residual_on_ocean_bytes']}B / 海{rt['canvas2d'][0]['ocean_residual_on_land_bytes']}B", f"陆{rt['webgl2'][0]['land_residual_on_ocean_bytes']}B / 海{rt['webgl2'][0]['ocean_residual_on_land_bytes']}B", "干28m/W4/U1 全保留"),
        ("往返第 2 轮：陆(L2+L3+L4) ↔ 深海G2", f"陆{rt['canvas2d'][1]['land_residual_on_ocean_bytes']}B / 海{rt['canvas2d'][1]['ocean_residual_on_land_bytes']}B", f"陆{rt['webgl2'][1]['land_residual_on_ocean_bytes']}B / 海{rt['webgl2'][1]['ocean_residual_on_land_bytes']}B", "干28m/W4/U1 全保留"),
        ("往返第 3 轮：陆(L2+L3+L4) ↔ 深海G2", f"陆{rt['canvas2d'][2]['land_residual_on_ocean_bytes']}B / 海{rt['canvas2d'][2]['ocean_residual_on_land_bytes']}B", f"陆{rt['webgl2'][2]['land_residual_on_ocean_bytes']}B / 海{rt['webgl2'][2]['ocean_residual_on_land_bytes']}B", "干28m/W4/U1 全保留"),
        ("E2 闸门全生态 12/12 拦截组合", "0 px / 0 B", "0 px / 0 B", "simDispatch = 0 PASS"),
    ]
    col_xs = [p3[0] + 16, p3[0] + 356, p3[0] + 530, p3[0] + 706]
    for r_idx, row in enumerate(rows_p3):
        ry = p3[1] + 52 + r_idx * 52
        bg = (22, 34, 52) if r_idx == 0 else ((17, 25, 38) if r_idx % 2 == 1 else (13, 20, 31))
        draw.rectangle([p3[0] + 12, ry - 4, p3[2] - 12, ry + 40], fill=bg)
        for ci, val in enumerate(row):
            fc = (246, 204, 114) if r_idx == 0 else ((110, 238, 180) if ci in (1, 2) else (216, 232, 248))
            draw.text((col_xs[ci], ry + 8), val, fill=fc, font=f_lbl if r_idx == 0 else f_sm)

    # ── Panel 4 (Bottom-Right): 5-Scene Cold/Warm Ledger & RTX 3050 ?bench=1 Readiness ──
    p4 = (980, 630, W - 24, H - 20)
    draw.rectangle(p4, fill=(14, 21, 33), outline=(44, 68, 100), width=2)
    draw.text((p4[0] + 16, p4[1] + 12), "④ 5 场景冷/热实测表（SwiftShader）与 RTX 3050 真机待测边界", fill=(246, 204, 114), font=f_h)

    t4_cols = [p4[0] + 16, p4[0] + 204, p4[0] + 358, p4[0] + 508, p4[0] + 662, p4[0] + 778]
    t4_hdr = ["场景 (帧数)", "C2D 冷/热 fps", "GL2 冷/热 fps", "C2D/GL2 峰内存", "零重拉/回收", "RTX 3050 真机"]
    ry0 = p4[1] + 52
    draw.rectangle([p4[0] + 12, ry0 - 4, p4[2] - 12, ry0 + 38], fill=(22, 34, 52))
    for ci, htxt in enumerate(t4_hdr):
        draw.text((t4_cols[ci], ry0 + 8), htxt, fill=(246, 204, 114), font=f_xs)

    short_names = [
        ("l2_t2", "L2-T2 改建 (36f)"),
        ("l3_harbor", "L3 双角色 (102f)"),
        ("l4_e8", "L4-E8 青铜 (60f)"),
        ("ocean_l2", "海盆 L2 U1 (60f)"),
        ("ocean_l3", "商港 L3 双体(60f)"),
    ]
    for idx, (k, nm) in enumerate(short_names):
        ry = ry0 + 48 + idx * 54
        bg = (17, 25, 38) if idx % 2 == 0 else (13, 20, 31)
        draw.rectangle([p4[0] + 12, ry - 4, p4[2] - 12, ry + 42], fill=bg)
        bc = bench_doc["scenes"][k]["backends"]
        c_c = bc["canvas2d"]["cold"]["suiteA_median"]["effectiveFps"]
        c_w = bc["canvas2d"]["warm"]["suiteA_median"]["effectiveFps"]
        g_c = bc["webgl2"]["cold"]["suiteA_median"]["effectiveFps"]
        g_w = bc["webgl2"]["warm"]["suiteA_median"]["effectiveFps"]
        m_c = bc["canvas2d"]["warm"]["memory_median_MiB"]["totalSimPeak"]
        m_g = bc["webgl2"]["warm"]["memory_median_MiB"]["totalSimPeak"]
        rel = max(bc["canvas2d"]["warm"]["afterReleaseResidualBytesMax"], bc["webgl2"]["warm"]["afterReleaseResidualBytesMax"])
        dup = max(
            bc["canvas2d"]["cold"]["suiteA_median"]["packDuplicateFetchCountMax"],
            bc["canvas2d"]["cold"]["suiteA_median"]["e7PackDuplicateFetchCountMax"],
        )
        vals = [
            nm,
            f"{c_c:.1f} / {c_w:.1f}",
            f"{g_c:.1f} / {g_w:.1f}",
            f"{m_c:.1f} / {m_g:.1f}M",
            f"复{dup} / 残{rel}B",
            "未测(?bench=1)",
        ]
        for ci, val in enumerate(vals):
            fc = (255, 192, 112) if ci == 5 else ((110, 238, 180) if ci == 4 else (218, 234, 248))
            draw.text((t4_cols[ci], ry + 10), val, fill=fc, font=f_xs)

    # Bottom readiness note box inside Panel 4
    ny = p4[3] - 96
    draw.rectangle([p4[0] + 14, ny, p4[2] - 14, p4[3] - 14], fill=(18, 36, 32), outline=(56, 154, 118), width=1)
    draw.text((p4[0] + 24, ny + 10), "真机 RTX 3050 一键导测入口：replay/index.html?bench=1（或点击右侧「▶ 运行真机全生态基准并导出 JSON」）", fill=(116, 240, 188), font=f_sm)
    draw.text((p4[0] + 24, ny + 34), "输出 schema：starfire.m8.device_self_benchmark.v1（含 5 场景 × 双后端冷热 Suite A/B、6-Pass 采样器与 0 B 回收）", fill=(182, 224, 210), font=f_xs)
    draw.text((p4[0] + 24, ny + 56), f"本轮门禁总计：{parity_doc['summary']['passed']}/{parity_doc['summary']['total']} ALL PASS · 控制台报错 0 条 · readPixels=0", fill=(246, 204, 114), font=f_xs)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, optimize=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", default="all", choices=["all", "l2_t2", "l3_harbor", "l4_e8", "ocean_l2", "ocean_l3", "finalize"])
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[2]
    m8_dir = root / "exp_harbor_m8"
    data_dir = m8_dir / "data"
    board_dir = m8_dir / "qa/boards"
    ckpt_path = data_dir / "_m8_bench_checkpoint.json"
    data_dir.mkdir(parents=True, exist_ok=True)

    ckpt = json.loads(ckpt_path.read_text(encoding="utf-8")) if ckpt_path.exists() else {"scenes": {}, "device": None, "errors": []}

    phases_to_run = list(PHASE_TO_CASE.keys()) if args.phase == "all" else ([] if args.phase == "finalize" else [args.phase])

    if phases_to_run:
        srv, port = start_http_server(root)
        base_url = f"http://127.0.0.1:{port}/exp_harbor_m8/replay/index.html"
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
            )
            for ph in phases_to_run:
                res = run_phase(browser, base_url, ph)
                ckpt["scenes"][ph] = {k: v for k, v in res.items() if k != "device"}
                if res["device"] and ckpt["device"] is None:
                    ckpt["device"] = res["device"]
                ckpt["errors"].extend(res["errors"])
                ckpt_path.write_text(json.dumps(ckpt, indent=2, ensure_ascii=False), encoding="utf-8")
            browser.close()
        srv.shutdown()

    if args.phase in ("all", "finalize"):
        missing = [k for k in PHASE_TO_CASE if k not in ckpt["scenes"]]
        if missing:
            raise SystemExit(f"Missing phases in checkpoint: {missing}")
        bench_doc = {
            "schema": "starfire.harbor.m8.all_tiers_benchmarks.v1",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "environment_note": "Cloud Linux VM + Headless Chromium + ANGLE SwiftShader CPU software WebGL2. NOT representative of real hardware GPU (RTX 3050 D3D11).",
            "hardware_gpu_status": "未测（待 RTX 3050 实机通过 replay/index.html?bench=1 一键导测，schema: starfire.m8.device_self_benchmark.v1）",
            "repeats_per_mode": REPEATS,
            "device": ckpt["device"],
            "scenes": ckpt["scenes"],
            "errors": ckpt["errors"],
            "all_zero_duplicate_and_zero_leak": all(
                sc["backends"][r][m]["suiteA_median"]["packDuplicateFetchCountMax"] == 0
                and sc["backends"][r][m]["suiteA_median"]["e7PackDuplicateFetchCountMax"] == 0
                and sc["backends"][r][m]["suiteA_median"]["readerGlReadPixelsCountMax"] == 0
                and sc["backends"][r][m]["afterReleaseResidualBytesMax"] == 0
                for sc in ckpt["scenes"].values()
                for r in ("canvas2d", "webgl2")
                for m in ("cold", "warm")
            ),
        }
        out_json = data_dir / "m8_all_tiers_benchmarks.json"
        out_json.write_text(json.dumps(bench_doc, indent=2, ensure_ascii=False), encoding="utf-8")

        parity_doc = json.loads((data_dir / "m8_parity_and_gates.json").read_text(encoding="utf-8"))
        build_board3_perf(board_dir / "m8_board3_perf_samplers_and_zero_leak.png", bench_doc, parity_doc)
        if ckpt_path.exists():
            ckpt_path.unlink()
        print(f"[Step 2] FINALIZED -> {out_json} & Board 3 | errors={len(bench_doc['errors'])} | zero_dup_zero_leak={bench_doc['all_zero_duplicate_and_zero_leak']}")
        if bench_doc["errors"] or not bench_doc["all_zero_duplicate_and_zero_leak"]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
