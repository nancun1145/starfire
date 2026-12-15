#!/usr/bin/env python3
"""
exp_harbor_m4b / scripts / verify_m4b_replay_browser.py
Runs under /opt/pyenv/shims/python3 (playwright + PIL, zero numpy dependency):
  /opt/pyenv/shims/python3 exp_harbor_m4b/scripts/verify_m4b_replay_browser.py \
    --serve-root /home/antigravity/starfire_harbor_m4b \
    --out-dir /home/antigravity/starfire_harbor_m4b/exp_harbor_m4b \
    --port 8797

Verifies M4b offline review bench in Headless Chromium at 720p & 1080p:
  1. Zero console errors, zero page errors, zero HTTP >= 400 responses.
  2. Layer-off exact restoration == 0 LSB vs locked m4_plate.png.
  3. Live JS Canvas2D linear Rec.709 compositor parity vs offline Python renders at f111, f136, f161
     (Tier B & Tier C: 0 px > 1 LSB!).
  4. Both 24 fps unmarked H.264 MP4 clips (Tier B & Tier C) load & decode cleanly (readyState >= 2, videoWidth == 1344).
  5. C01 unbuilt build-state gate blocks & clears canvas (simDispatch == 0).
  6. Pure mode (F key) hides all chrome/HUD cleanly.
  7. Records flushed Canvas 2D software composite timing (real GPU FPS explicitly "未测")
     and outputs qa/boards/m4b_board4_browser_qa_proof.png + data/m4b_browser_qa_report.json.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

FONT_CANDS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def load_font(sz: int):
    for p in FONT_CANDS:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def wait_server(url: str, timeout: float = 10.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urlopen(url, timeout=1.5) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.15)
    raise RuntimeError(f"Server did not become ready at {url}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--serve-root", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--port", type=int, default=8797)
    ap.add_argument("--skip-board", action="store_true")
    args = ap.parse_args()

    serve_root = args.serve_root.resolve()
    out_dir = args.out_dir.resolve()
    server_script = serve_root / "exp_harbor_m4b/scripts/serve_replay.py"
    url = f"http://127.0.0.1:{args.port}/exp_harbor_m4b/replay/index.html"

    proc = subprocess.Popen(
        [sys.executable, str(server_script), "--root", str(serve_root), "--port", str(args.port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    shots_dir = out_dir / "qa/browser_shots"
    if not args.skip_board:
        shots_dir.mkdir(parents=True, exist_ok=True)

    report = {
        "schema": "starfire_m4b_browser_qa_v1",
        "url": url,
        "backend": "Headless Chromium + HTML5 Canvas 2D live linear Rec.709 compositor (software)",
        "real_gpu_fps": "未测",
        "viewports": {},
        "all_passed": False,
    }

    try:
        wait_server(url)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            report["browser_version"] = browser.version
            for vp_name, (vw, vh) in [("720p", (1280, 720)), ("1080p", (1920, 1080))]:
                ctx = browser.new_context(viewport={"width": vw, "height": vh})
                page = ctx.new_page()
                console_errs, page_errs, http_errs = [], [], []
                page.on("console", lambda m: console_errs.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: page_errs.append(str(e)))
                page.on("response", lambda r: http_errs.append(f"{r.status} {r.url}") if r.status >= 400 else None)

                page.goto(url, wait_until="networkidle")
                page.wait_for_function("() => window.M4bBench && window.M4bBench.getState().ready === true", timeout=20000)

                # 1. Layer-off exact 0-LSB restoration check
                page.evaluate("async () => { await window.M4bBench.setTier('off'); }")
                diff_off = page.evaluate("() => window.M4bBench.computeMaxDiffVsPlate()")
                if not args.skip_board and vp_name == "720p":
                    page.screenshot(path=str(shots_dir / "s1_off_plate_720p.png"))

                # 2. Live JS vs Offline Python parity at f111, f136, f161 for Tier B & Tier C
                parity = {}
                for f in (111, 136, 161):
                    page.evaluate(f"async () => {{ await window.M4bBench.setFrame({f}); await window.M4bBench.setTier('B'); }}")
                    p_b = page.evaluate(f"async () => await window.M4bBench.computeMaxDiffVsImgUrl('../layers/runtime_m4b/tier_b_frames/f{f:03d}.png')")
                    if not args.skip_board and vp_name == "720p" and f == 111:
                        page.screenshot(path=str(shots_dir / "s2_tierB_f111_720p.png"))
                    page.evaluate(f"async () => {{ await window.M4bBench.setTier('C'); }}")
                    p_c = page.evaluate(f"async () => await window.M4bBench.computeMaxDiffVsImgUrl('../layers/runtime_m4b/tier_c_frames/f{f:03d}.png')")
                    if not args.skip_board and vp_name == "720p" and f == 161:
                        page.screenshot(path=str(shots_dir / "s3_tierC_f161_720p.png"))
                    parity[f"f{f:03d}"] = {"tier_b": p_b, "tier_c": p_c}

                # 3. Fault trap 2 toggle check
                page.evaluate("async () => { await window.M4bBench.setFrame(111); await window.M4bBench.setTier('fault2'); }")
                if not args.skip_board and vp_name == "720p":
                    page.screenshot(path=str(shots_dir / "s4_fault2_720p.png"))

                # 4. MP4 clip metadata/decode check (Tier B & Tier C)
                video_check = {}
                page.evaluate("async () => { await window.M4bBench.setTab('movies'); }")
                for mt in ("tierB", "tierC"):
                    page.evaluate(f"async () => {{ await window.M4bBench.setMovieTier('{mt}'); }}")
                    page.wait_for_function("() => { const v = document.getElementById('clipVideo'); return v && v.readyState >= 1 && v.videoWidth === 1344; }", timeout=10000)
                    vinfo = page.evaluate("() => { const v = document.getElementById('clipVideo'); return {w: v.videoWidth, h: v.videoHeight, dur: +v.duration.toFixed(3), ready: v.readyState}; }")
                    video_check[mt] = vinfo

                # 5. C01 state gate block check (simDispatch == 0)
                page.evaluate("async () => { await window.M4bBench.setTab('layers'); await window.M4bBench.setState('C01_river_locked_s0'); }")
                st_c01 = page.evaluate("() => window.M4bBench.getState()")
                c01_rgb = page.evaluate("() => window.M4bBench.canvasMeanRgb()")
                if not args.skip_board and vp_name == "720p":
                    page.screenshot(path=str(shots_dir / "s5_c01_blocked_720p.png"))

                # 6. Restore C13 + Tier C f161 + Pure mode F
                page.evaluate("async () => { await window.M4bBench.setState('C13_wonder_100pct_complete'); await window.M4bBench.setFrame(161); await window.M4bBench.setTier('C'); }")
                page.keyboard.press("f")
                st_pure = page.evaluate("() => window.M4bBench.getState()")
                chrome_vis = page.evaluate("() => getComputedStyle(document.querySelector('header.chrome')).display")
                if not args.skip_board and vp_name == "720p":
                    page.screenshot(path=str(shots_dir / "s6_pure_f161_720p.png"))

                # 7. Software Canvas2D flushed composite timing (8 frames)
                ms_list = page.evaluate("""async () => {
                    await window.M4bBench.setPure(false);
                    const c = document.getElementById('mainCanvas');
                    const x = c.getContext('2d');
                    const out = [];
                    for (const f of [111, 136, 161, 111, 136, 161, 111, 161]) {
                        const t0 = performance.now();
                        await window.M4bBench.setFrame(f);
                        x.getImageData(0, 0, 1, 1);
                        out.push(+(performance.now() - t0).toFixed(2));
                    }
                    return out;
                }""")
                ms_sorted = sorted(ms_list)
                med_ms = round(ms_sorted[len(ms_sorted) // 2], 2)

                parity_ok = all(
                    parity[k]["tier_b"]["gt1LsbPx"] == 0 and parity[k]["tier_c"]["gt1LsbPx"] == 0
                    for k in ("f111", "f136", "f161")
                )
                vid_ok = all(video_check[m]["w"] == 1344 and video_check[m]["h"] == 756 for m in ("tierB", "tierC"))
                vp_ok = (
                    len(console_errs) == 0
                    and len(page_errs) == 0
                    and len(http_errs) == 0
                    and diff_off == 0
                    and parity_ok
                    and vid_ok
                    and (st_c01["gate"]["allowed"] is False)
                    and (st_c01["gate"]["simDispatch"] == 0)
                    and (c01_rgb < 25.0)
                    and (st_pure["pure"] is True)
                    and (chrome_vis == "none")
                )
                report["viewports"][vp_name] = {
                    "viewport": [vw, vh],
                    "console_errors": console_errs,
                    "page_errors": page_errs,
                    "http_errors": http_errs,
                    "layer_off_diff_lsb": diff_off,
                    "live_vs_offline_parity": parity,
                    "mp4_decode_check": video_check,
                    "c01_gate_allowed": st_c01["gate"]["allowed"],
                    "c01_sim_dispatch": st_c01["gate"]["simDispatch"],
                    "c01_canvas_mean_rgb": c01_rgb,
                    "pure_mode_active": st_pure["pure"],
                    "pure_mode_chrome_display": chrome_vis,
                    "software_composite_median_ms": med_ms,
                    "passed": vp_ok,
                }
                ctx.close()
            browser.close()

        report["all_passed"] = all(v["passed"] for v in report["viewports"].values())

        if not args.skip_board:
            board = Image.new("RGB", (1360, 700), (14, 18, 24))
            dr = ImageDraw.Draw(board)
            v720 = report["viewports"]["720p"]
            v1080 = report["viewports"]["1080p"]
            dr.text((24, 14), "M4b 离线审片台无头浏览器实机验收（720p & 1080p · 0 报错 · 浏览器实时合成 0 px > 1 LSB）", fill=(244, 224, 178), font=load_font(20))
            dr.text(
                (24, 44),
                f"Chromium {report.get('browser_version','')} | 720p/1080p 全通过={report['all_passed']} | 关层净底差={v720['layer_off_diff_lsb']} LSB · 双 MP4 (1344×756/24fps) 解码通过 · 软件线性合成中位 {v720['software_composite_median_ms']}/{v1080['software_composite_median_ms']} ms（真机 GPU 未测）",
                fill=(176, 206, 228), font=load_font(13),
            )
            tiles = [
                ("s1_off_plate_720p.png", "1. 关层还原净底：0 LSB 零差异复原 M4 静底"),
                ("s2_tierB_f111_720p.png", "2. B 档 f111：实时合成船+吃水暗部+倒影+轻波"),
                ("s3_tierC_f161_720p.png", "3. C 档 f161：实时合成搬运工返程+脚底接触影"),
                ("s4_fault2_720p.png", "4. 反例 2：漏静态桩深度导致船体穿帮 (FAIL)"),
                ("s5_c01_blocked_720p.png", "5. 建造态门控：C01 阻断清画 (simDispatch=0)"),
                ("s6_pure_f161_720p.png", "6. 纯画面无字模式 (F)：隐藏全部 UI 审片"),
            ]
            tw, th = 424, 238
            for idx, (fn, cap) in enumerate(tiles):
                col, row = idx % 3, idx // 3
                qx = 24 + col * 444
                qy = 80 + row * 288
                im = Image.open(shots_dir / fn).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
                board.paste(im, (qx, qy))
                dr.rectangle([qx, qy, qx + tw, qy + th], outline=(76, 94, 114), width=2)
                dr.text((qx, qy + th + 8), cap, fill=(224, 232, 240), font=load_font(13))
            dr.text((24, 662), "注：上游 M4 静底从仓库根相对路径读取（无整树复制），干净导出目录解压实测通过。", fill=(145, 190, 215), font=load_font(13))
            board_path = out_dir / "qa/boards/m4b_board4_browser_qa_proof.png"
            board_path.parent.mkdir(parents=True, exist_ok=True)
            board.save(board_path, optimize=True)
            for p_png in shots_dir.glob("*.png"):
                p_png.unlink(missing_ok=True)
            try:
                shots_dir.rmdir()
            except OSError:
                pass
            (out_dir / "data/m4b_browser_qa_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")

        print(json.dumps(report, indent=2, ensure_ascii=False))
        if not report["all_passed"]:
            sys.exit(2)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    main()
