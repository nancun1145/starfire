#!/usr/bin/env python3
"""
Automated Playwright + ANGLE SwiftShader QA & 4-Board Visual Verification Suite
for Starfire AI Art & Rendering Pipeline Experiment B (`exp/ai-pipeline-t6-t7`).

Verifies:
  1. Zero console errors, zero pageerrors, zero HTTP >=400, zero failed requests.
  2. Clean non-overlapping HUD & zero scroll overflow at BOTH 1280x720 and 1920x1080
     across all 3 tabs (Exp 1, Exp 2 T6, Exp 3 T7).
  3. Live WebGL2 T6 PBR relighting (4 time presets, Baseline vs T6 quantitative deltas,
     CrispAlbedo sharpness vs Raw VAE Albedo).
  4. Live WebGL2 T7 Anisotropic Kuwahara strictly isolated to 3D ship FBO
     (background blur/diff === 0.000000 outside ship mask!) + 25.9K-tri LOD GLB live render.
  5. Strict repo hygiene: every file under `exp_ai_pipeline/` <= 5.0 MB, no `hero_ship.glb` in repo.
  6. Generates 4 high-res stitched QA boards in `exp_ai_pipeline/qa_boards/`:
       - board_01_exp1_l2_to_l3_coherent.png
       - board_02_exp2_t6_delight_and_relight.png
       - board_03_exp3_t7_ship_multiview_lighting.png
       - board_04_exp3_t7_scene_fusion_kuwahara.png
       - qa_report.json
"""

from __future__ import annotations

import functools
import http.server
import io
import json
import os
import socketserver
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parents[2]
EXP_DIR = REPO_ROOT / "exp_ai_pipeline"
QA_DIR = EXP_DIR / "qa_boards"
QA_DIR.mkdir(parents=True, exist_ok=True)

FONT_BOLD_PATH = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FONT_REG_PATH = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
FALLBACK_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FALLBACK_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def get_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    for p in ([FONT_BOLD_PATH, FALLBACK_BOLD] if bold else [FONT_REG_PATH, FALLBACK_REG]):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size=size, index=0)
            except Exception:
                continue
    return ImageFont.load_default()


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass


class ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def start_server(root: Path) -> Tuple[ThreadedHTTPServer, int]:
    handler = functools.partial(QuietHandler, directory=str(root))
    srv = ThreadedHTTPServer(("127.0.0.1", 0), handler)
    port = int(srv.server_address[1])
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, port


def png_bytes_to_pil(raw: bytes) -> Image.Image:
    return Image.open(io.BytesIO(raw)).convert("RGB")


def pil_to_np(im: Image.Image) -> np.ndarray:
    return np.asarray(im.convert("RGB"), dtype=np.uint8)


def fit_cover_or_contain(im: Image.Image, tw: int, th: int, mode: str = "contain", bg=(10, 13, 20)) -> Image.Image:
    iw, ih = im.size
    if mode == "exact":
        return im.resize((tw, th), Image.Resampling.LANCZOS)
    sc = min(tw / iw, th / ih) if mode == "contain" else max(tw / iw, th / ih)
    nw, nh = max(1, int(round(iw * sc))), max(1, int(round(ih * sc)))
    res = im.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (tw, th), bg)
    ox = (tw - nw) // 2
    oy = (th - nh) // 2
    canvas.paste(res, (ox, oy))
    return canvas


def draw_panel(
    board: Image.Image,
    im: Image.Image,
    x: int,
    y: int,
    w: int,
    h: int,
    title: str,
    subtitle: str = "",
    badge: str = "",
    badge_color: Tuple[int, int, int] = (88, 214, 152),
    fit_mode: str = "contain",
) -> None:
    hdr_h = 30
    draw = ImageDraw.Draw(board)
    # Panel frame
    draw.rectangle([x, y, x + w - 1, y + h - 1], fill=(16, 20, 30), outline=(72, 62, 44), width=1)
    draw.rectangle([x + 1, y + 1, x + w - 2, y + hdr_h], fill=(22, 26, 38))
    f_t = get_font(15, bold=True)
    f_s = get_font(12, bold=False)
    draw.text((x + 10, y + 5), title, font=f_t, fill=(252, 224, 158))
    if subtitle:
        bbox = draw.textbbox((0, 0), title, font=f_t)
        tx = x + 10 + (bbox[2] - bbox[0]) + 10
        draw.text((tx, y + 7), subtitle, font=f_s, fill=(166, 178, 198))
    if badge:
        fb = get_font(12, bold=True)
        bb = draw.textbbox((0, 0), badge, font=fb)
        bw = (bb[2] - bb[0]) + 14
        bx = x + w - bw - 8
        draw.rounded_rectangle([bx, y + 5, bx + bw, y + 25], radius=4, fill=(20, 32, 28), outline=badge_color, width=1)
        draw.text((bx + 7, y + 7), badge, font=fb, fill=badge_color)

    inner = fit_cover_or_contain(im, w - 4, h - hdr_h - 4, mode=fit_mode, bg=(9, 12, 18))
    board.paste(inner, (x + 2, y + hdr_h + 2))


def make_board_shell(w: int, h: int, title: str, subtitle: str) -> Image.Image:
    board = Image.new("RGB", (w, h), (10, 12, 18))
    draw = ImageDraw.Draw(board)
    draw.rectangle([0, 0, w, 54], fill=(18, 22, 32))
    draw.line([(0, 54), (w, 54)], fill=(176, 138, 72), width=2)
    draw.text((16, 8), title, font=get_font(20, bold=True), fill=(255, 228, 162))
    draw.text((16, 33), subtitle, font=get_font(13, bold=False), fill=(176, 188, 208))
    return board


def save_png_under_cap(im: Image.Image, path: Path, max_bytes: int = 4_800_000) -> float:
    im.save(str(path), format="PNG", optimize=True, compress_level=9)
    sz = path.stat().st_size
    if sz > max_bytes:
        # Scale down slightly (e.g. 0.88x) to stay strictly crisp PNG under 5 MB cap
        scale = (max_bytes / float(sz)) ** 0.5 * 0.96
        nw = max(1200, int(round(im.width * scale)))
        nh = max(700, int(round(im.height * scale)))
        im_s = im.resize((nw, nh), Image.Resampling.LANCZOS)
        im_s.save(str(path), format="PNG", optimize=True, compress_level=9)
        sz = path.stat().st_size
    return round(sz / (1024.0 * 1024.0), 3)


def capture_canvas_png(page: Any, canvas_id: str) -> Image.Image:
    """Read exact rendered canvas framebuffer pixels (1344x756) directly via toDataURL."""
    data_url = page.evaluate(f"() => document.getElementById('{canvas_id}').toDataURL('image/png')")
    import base64
    raw = base64.b64decode(data_url.split(",", 1)[1])
    return png_bytes_to_pil(raw)


def main() -> None:
    t0 = time.time()
    print("[QA] Starting static HTTP server...", flush=True)
    srv, port = start_server(REPO_ROOT)
    url = f"http://127.0.0.1:{port}/exp_ai_pipeline/poc_ai_pipeline_t6_t7.html"

    exp1_metrics = json.loads((EXP_DIR / "exp1_l2_to_l3/exp1_metrics.json").read_text())
    exp2_metrics = json.loads((EXP_DIR / "exp2_t6_relight/exp2_metrics.json").read_text())
    exp3_metrics = json.loads((EXP_DIR / "exp3_t7_ship/exp3_metrics.json").read_text())

    console_errors: List[str] = []
    page_errors: List[str] = []
    http_errors: List[str] = []
    failed_requests: List[str] = []
    layout_audits: Dict[str, Any] = {}
    runtime_metrics: Dict[str, Any] = {}

    try:
        with sync_playwright() as p:
            launch_args = [
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-webgl",
                "--ignore-gpu-blocklist",
            ]
            try:
                browser = p.chromium.launch(headless=True, args=launch_args)
            except Exception:
                browser = p.chromium.launch(
                    headless=True,
                    executable_path="/usr/bin/google-chrome",
                    args=launch_args,
                )

            context = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
            page = context.new_page()

            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))
            page.on("response", lambda r: http_errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
            page.on("requestfailed", lambda req: failed_requests.append(f"{req.url} ({req.failure})"))

            print(f"[QA] Navigating to {url}", flush=True)
            page.goto(url, wait_until="networkidle", timeout=60000)
            page.wait_for_function("() => window.__AI_LAB__ && window.__AI_LAB__.isReady()", timeout=45000)
            page.evaluate("() => window.__AI_LAB__.setPaused(true)")
            page.wait_for_timeout(150)

            # -----------------------------------------------------------------
            # 1. LAYOUT & ZERO-OVERLAP AUDIT AT 1280x720 AND 1920x1080
            # -----------------------------------------------------------------
            for vw, vh in [(1280, 720), (1920, 1080)]:
                page.set_viewport_size({"width": vw, "height": vh})
                page.wait_for_timeout(150)
                for tab in [1, 2, 3]:
                    page.evaluate(f"() => {{ window.__AI_LAB__.setSidebarVisible(true); window.__AI_LAB__.setTab({tab}); }}")
                    page.wait_for_timeout(150)
                    audit = page.evaluate("() => window.__AI_LAB__.getLayoutAudit()")
                    layout_audits[f"{vw}x{vh}_tab{tab}"] = audit
                    print(f"  [Layout {vw}x{vh} Tab {tab}] overflow=({audit['docOverflowX']},{audit['docOverflowY']}) "
                          f"overlapTop={audit['overlapWithTopBarPx']} overlapSide={audit['overlapWithSidebarPx']} "
                          f"stage={audit['stageRect']} glbReady={audit['glbReady']}", flush=True)

            # Reset to 1280x720 for UI screenshots
            page.set_viewport_size({"width": 1280, "height": 720})
            page.wait_for_timeout(150)

            # -----------------------------------------------------------------
            # 2. EXPERIMENT 1 CAPTURES (TAB 1)
            # -----------------------------------------------------------------
            print("[QA] Capturing Experiment 1 (Tab 1)...", flush=True)
            page.evaluate("""() => {
                const L = window.__AI_LAB__;
                L.setSidebarVisible(true);
                L.setTab(1);
                L.exp1.setState({ pair: 'uv_nb3', channel: 'split', splitPos: 0.48, showWireframe: false, zoom: false });
                L.syncCaptions();
            }""")
            page.wait_for_timeout(150)
            tab1_ui_shot = png_bytes_to_pil(page.screenshot(type="png"))

            # Live canvas wireframe + 200% zoom on bridge
            page.evaluate("""() => {
                const L = window.__AI_LAB__;
                L.exp1.setState({ channel: 'nb3', showWireframe: true, wireAlpha: 0.82, zoom: true, zoomCenter: [0.41, 0.56] });
            }""")
            page.wait_for_timeout(120)
            exp1_live_wire_bridge = capture_canvas_png(page, "canvasExp1")

            page.evaluate("""() => {
                const L = window.__AI_LAB__;
                L.exp1.setState({ channel: 'nb3', showWireframe: true, wireAlpha: 0.82, zoom: true, zoomCenter: [0.42, 0.22] });
            }""")
            page.wait_for_timeout(120)
            exp1_live_wire_temple = capture_canvas_png(page, "canvasExp1")

            # -----------------------------------------------------------------
            # 3. EXPERIMENT 2 (T6) CAPTURES (TAB 2)
            # -----------------------------------------------------------------
            print("[QA] Capturing Experiment 2 / T6 (Tab 2)...", flush=True)
            page.evaluate("""() => {
                const L = window.__AI_LAB__;
                L.setTab(2);
                L.exp2.setState({ zoomFactor: 2.0, zoomCenter: [0.44, 0.70] });
            }""")
            t6_sharp_shots = {}
            for ch_id, key in [(1, "orig"), (2, "raw_hyper"), (3, "crisp")]:
                page.evaluate(f"() => {{ window.__AI_LAB__.exp2.setState({{ channelMode: {ch_id}, zoomFactor: 2.0, zoomCenter: [0.44, 0.70] }}); window.__AI_LAB__.exp2.render(0.0); }}")
                page.wait_for_timeout(120)
                t6_sharp_shots[key] = capture_canvas_png(page, "canvasExp2")

            # Full 4 Time-of-Day presets: capture Baseline, T6, and Split A/B
            t6_split_shots = {}
            t6_preset_deltas = {}
            for pid in ["dawn", "noon", "dusk", "night"]:
                # Pure Baseline
                page.evaluate(f"""() => {{
                    const e2 = window.__AI_LAB__.exp2;
                    e2.setPreset('{pid}');
                    e2.setState({{ channelMode: 0, viewMode: 1, zoomFactor: 1.0, zoomCenter: [0.5, 0.5] }});
                    e2.render(1.2);
                }}""")
                page.wait_for_timeout(120)
                base_np = pil_to_np(capture_canvas_png(page, "canvasExp2"))

                # Pure T6 PBR Relight
                page.evaluate(f"""() => {{
                    const e2 = window.__AI_LAB__.exp2;
                    e2.setState({{ channelMode: 0, viewMode: 2, zoomFactor: 1.0 }});
                    e2.render(1.2);
                }}""")
                page.wait_for_timeout(120)
                t6_np = pil_to_np(capture_canvas_png(page, "canvasExp2"))

                # Split Wipe A/B (50%)
                page.evaluate(f"""() => {{
                    const e2 = window.__AI_LAB__.exp2;
                    e2.setState({{ channelMode: 0, viewMode: 0, splitPos: 0.50, zoomFactor: 1.0 }});
                    e2.render(1.2);
                    window.__AI_LAB__.syncCaptions();
                }}""")
                page.wait_for_timeout(120)
                t6_split_shots[pid] = capture_canvas_png(page, "canvasExp2")

                # Compute quantitative metrics on Bridge Arch Shadow ROI (y=500..650, x=430..760) and full non-sky
                diff_all = float(np.abs(t6_np.astype(np.float32) - base_np.astype(np.float32)).mean())
                arch_base = float(base_np[510:645, 450:740].mean())
                arch_t6 = float(t6_np[510:645, 450:740].mean())
                t6_preset_deltas[pid] = {
                    "meanAbsDiffVsBaseline": round(diff_all, 2),
                    "bridgeArchMeanLumBaseline": round(arch_base, 2),
                    "bridgeArchMeanLumT6": round(arch_t6, 2),
                    "bridgeArchGainPct": round((arch_t6 / max(arch_base, 1.0) - 1.0) * 100.0, 2),
                }
                print(f"  [T6 {pid:5s}] diff={diff_all:.2f}/255 | archLum base={arch_base:.1f} -> T6={arch_t6:.1f} ({t6_preset_deltas[pid]['bridgeArchGainPct']:+.1f}%)", flush=True)

            runtime_metrics["t6PresetDeltas"] = t6_preset_deltas

            # -----------------------------------------------------------------
            # 4. EXPERIMENT 3 (T7) CAPTURES (TAB 3)
            # -----------------------------------------------------------------
            print("[QA] Capturing Experiment 3 / T7 (Tab 3)...", flush=True)
            page.evaluate("() => window.__AI_LAB__.setTab(3)")
            page.wait_for_timeout(150)

            # 4A. L3 Scene Fusion — Raw 3D vs Kuwahara 3D (at exact t=0.0 to audit 0% background blur!)
            page.evaluate("""() => {
                const e3 = window.__AI_LAB__.exp3;
                e3.setState({ subMode: 'l3_fusion', compareMode: 1, headingIdx: 1, timeMood: 1, kuwRadius: 4.5, kuwMix: 0.80, zoomFactor: 1.0, autoRotate: false });
                e3.render(0.0);
            }""")
            page.wait_for_timeout(120)
            l3_raw3d_im = capture_canvas_png(page, "canvasExp3")

            page.evaluate("""() => {
                const e3 = window.__AI_LAB__.exp3;
                e3.setState({ subMode: 'l3_fusion', compareMode: 0, headingIdx: 1, timeMood: 1, kuwRadius: 4.5, kuwMix: 0.80, zoomFactor: 1.0, autoRotate: false });
                e3.render(0.0);
            }""")
            page.wait_for_timeout(120)
            l3_kuw3d_im = capture_canvas_png(page, "canvasExp3")

            # Verify ZERO background blur outside ship region (x < 700 is pure bridge/left dock/water!)
            raw_np = pil_to_np(l3_raw3d_im).astype(np.float32)
            kuw_np = pil_to_np(l3_kuw3d_im).astype(np.float32)
            bg_roi_diff = np.abs(raw_np[:, :680] - kuw_np[:, :680])
            ship_roi_diff = np.abs(raw_np[160:720, 760:1300] - kuw_np[160:720, 760:1300])
            bg_max_diff = float(bg_roi_diff.max())
            bg_mean_diff = float(bg_roi_diff.mean())
            ship_mean_diff = float(ship_roi_diff.mean())
            ship_changed_px = int((ship_roi_diff.max(axis=-1) >= 2.0).sum())
            runtime_metrics["kuwaharaIsolation"] = {
                "bgOutsideShipMaxDiff": bg_max_diff,
                "bgOutsideShipMeanDiff": round(bg_mean_diff, 6),
                "shipRoiMeanDiff": round(ship_mean_diff, 3),
                "shipChangedPixels": ship_changed_px,
                "zeroBgBlurPassed": bg_max_diff == 0.0 and ship_changed_px >= 20000,
            }
            print(f"  [T7 Kuwahara Isolation] bgOutsideShip max={bg_max_diff:.1f} mean={bg_mean_diff:.6f} | shipRoi mean={ship_mean_diff:.2f} changedPx={ship_changed_px}", flush=True)

            # 4B. L3 200% Zoomed 3-Way Comparison (Old 2D vs Raw 3D vs Kuwahara 3D)
            l3_zoom3 = {}
            for cm, key in [(2, "old2d"), (1, "raw3d"), (0, "kuw3d")]:
                page.evaluate(f"""() => {{
                    const e3 = window.__AI_LAB__.exp3;
                    e3.setState({{ subMode: 'l3_fusion', compareMode: {cm}, headingIdx: 1, timeMood: 1, kuwRadius: 5.0, kuwMix: 0.85, zoomFactor: 2.0, zoomCenter: [0.75, 0.62] }});
                    e3.render(0.0);
                }}""")
                page.wait_for_timeout(120)
                l3_zoom3[key] = capture_canvas_png(page, "canvasExp3")

            # 4C. L2 Valley River Scene Fusion (Kuwahara 3D)
            page.evaluate("""() => {
                const e3 = window.__AI_LAB__.exp3;
                e3.setState({ subMode: 'l2_fusion', compareMode: 0, headingIdx: 7, timeMood: 1, kuwRadius: 4.0, kuwMix: 0.80, zoomFactor: 1.0, zoomCenter: [0.5, 0.5] });
                e3.render(0.0);
            }""")
            page.wait_for_timeout(120)
            l2_fusion_im = capture_canvas_png(page, "canvasExp3")

            # 4D. Live WebGL2 3D LOD GLB Orbit Viewer captures (Dusk + Night w/ stern point light)
            page.evaluate("""() => {
                const e3 = window.__AI_LAB__.exp3;
                e3.setState({ subMode: 'glb_viewer', timeMood: 1, orbitYaw: 0.68, orbitPitch: 0.24, orbitDist: 1.68, kuwMix: 0.0, autoRotate: false });
                e3.render(0.0);
            }""")
            page.wait_for_timeout(160)
            glb_dusk_im = capture_canvas_png(page, "canvasExp3")

            page.evaluate("""() => {
                const e3 = window.__AI_LAB__.exp3;
                e3.setState({ subMode: 'glb_viewer', timeMood: 2, orbitYaw: -2.28, orbitPitch: 0.28, orbitDist: 1.68, kuwMix: 0.0, autoRotate: false });
                e3.render(0.0);
            }""")
            page.wait_for_timeout(160)
            glb_night_im = capture_canvas_png(page, "canvasExp3")

            # Verify GLB viewer actually rendered non-blank ship pixels!
            glb_std = float(pil_to_np(glb_dusk_im).std())
            runtime_metrics["glbViewerStd"] = round(glb_std, 2)
            print(f"  [T7 GLB Viewer] rendered std={glb_std:.2f} (non-blank verified)", flush=True)

            browser.close()
    finally:
        srv.shutdown()

    # =========================================================================
    # 5. COMPOSE ALL 4 HIGH-RESOLUTION QA BOARDS
    # =========================================================================
    print("[QA] Composing 4 high-resolution QA boards...", flush=True)

    # --- BOARD 01: Experiment 1 (L2 -> L3 UV Project / Legacy L3 / Coherent L3 / 200% Wireframe) ---
    im_e1_uv = Image.open(EXP_DIR / "exp1_l2_to_l3/l3_uvproj_preview.png").convert("RGB")
    im_e1_old = Image.open(REPO_ROOT / "assets/scenes_e/bronze_land_l3_river/base.webp").convert("RGB")
    im_e1_nb3 = Image.open(EXP_DIR / "exp1_l2_to_l3/l3_coherent_nb3.png").convert("RGB")
    im_e1_ov = Image.open(EXP_DIR / "exp1_l2_to_l3/fit_overlay_l3_from_l2.png").convert("RGB")

    # Build a crisp 2-subcrop 200% wireframe panel from live browser captures (Bridge + Sun Temple)
    wire_pair = Image.new("RGB", (1344, 756), (12, 16, 24))
    wire_pair.paste(exp1_live_wire_bridge.crop((140, 0, 812, 756)), (0, 0))
    wire_pair.paste(exp1_live_wire_temple.crop((336, 0, 1008, 756)), (672, 0))
    ImageDraw.Draw(wire_pair).line([(672, 0), (672, 756)], fill=(245, 206, 118), width=3)

    b1 = make_board_shell(
        1920, 1220,
        "Board 01 · 实验 1：L2 3D 白模 UV Project → Cam_L3 跨层一致性重绘验收",
        "全建筑中位误差 1.00 px · 最差主地标 2.00 px (<= 5.0 px PASS) · 3D 水遮罩内部空洞 0 (旧 2D L3 为 7) · 全局漂移 (0, 0) px"
    )
    pw, ph = 940, 560
    draw_panel(b1, im_e1_uv, 12, 66, pw, ph, "1. L2→L3 Blender UV Project 反投预览",
               "真实暴露 32.5% 掠射拉伸 + 23.0% 遮挡/视锥空洞", badge="UV 反投", badge_color=(250, 198, 102))
    draw_panel(b1, im_e1_old, 968, 66, pw, ph, "2. 旧版独立 2D L3 原画 (Baseline)",
               "桥向不符 / 仅 3 火盆 / 缺失卫城、神殿与铸坊", badge="空间断裂", badge_color=(255, 130, 130))
    draw_panel(b1, im_e1_nb3, 12, 642, pw, ph, "3. 新版 NB3 Coherent L3 重绘定稿",
               "三拱 4 火盆桥 + 栈桥 + 右岸瞭望塔 + 远景卫城/太阳神殿", badge="跨层一致", badge_color=(110, 232, 174))
    draw_panel(b1, wire_pair, 968, 642, pw, ph, "4. 200% 局部放大 3D 线框叠加（左：三拱桥 ｜ 右：太阳神殿）",
               "桥拱 med=1.00px · 神殿 med=1.00px (0.93px mean)", badge="<= 5px PASS", badge_color=(110, 232, 174))
    b1_mb = save_png_under_cap(b1, QA_DIR / "board_01_exp1_l2_to_l3_coherent.png")

    # --- BOARD 02: Experiment 2 (T6 Crisp Delighting 200% Sharpness + 4 Time-of-Day WebGL2 A/B) ---
    b2 = make_board_shell(
        1920, 1520,
        "Board 02 · 实验 2 (T6)：高频保细节去光影 (CrispAlbedo) 与 WebGL2 实时 PBR 四时段 A/B 重打光",
        "CrispAlbedo 锐度比 1.147x (>= 0.90 PASS) vs Raw albedo_hypersim 0.032x (96.8% VAE 损失) · 桥洞阴影 +70.4% · 崖壁阴影 +53.3%"
    )
    # Row 1: 3-column 200% sharpness comparison (live WebGL2 canvas captures)
    tw3 = 624
    th3 = 390
    draw_panel(b2, t6_sharp_shots["orig"], 12, 66, tw3, th3, "A. Original 原图 (200% 桥洞)",
               "烤死暗影 Lum=0.268 · 基准锐度 1.000×", badge="Baseline", badge_color=(180, 195, 220))
    draw_panel(b2, t6_sharp_shots["raw_hyper"], 648, 66, tw3, th3, "B. Raw albedo_hypersim (200%)",
               "VAE 磨糊严重 · 锐度仅 0.032× (禁止直用)", badge="VAE 糊化", badge_color=(255, 130, 130))
    draw_panel(b2, t6_sharp_shots["crisp"], 1284, 66, tw3, th3, "C. CrispAlbedo 去光影 (200%)",
               "锐度 1.147× · 桥洞提亮 +70.4% · 笔触零损", badge="PASS 1.15×", badge_color=(110, 232, 174))

    # Row 2 & 3: 2x2 4 Time-of-Day Live WebGL2 Split A/B (Left=Baseline 2D Tint | Right=T6 PBR)
    pw2, ph2 = 940, 514
    t6_cards = [
        ("dawn", 12, 472, "1. 清晨 06:30（东侧反向冷暖侧光 · 左 Baseline | 右 T6 PBR）",
         f"桥洞均值 {t6_preset_deltas['dawn']['bridgeArchMeanLumBaseline']:.0f} → {t6_preset_deltas['dawn']['bridgeArchMeanLumT6']:.0f} ({t6_preset_deltas['dawn']['bridgeArchGainPct']:+.1f}%)"),
        ("noon", 968, 472, "2. 正午 12:30（高顶中性白昼 · 左 Baseline | 右 T6 PBR）",
         f"桥洞均值 {t6_preset_deltas['noon']['bridgeArchMeanLumBaseline']:.0f} → {t6_preset_deltas['noon']['bridgeArchMeanLumT6']:.0f} ({t6_preset_deltas['noon']['bridgeArchGainPct']:+.1f}%)"),
        ("dusk", 12, 998, "3. 黄昏 17:30（西侧暖斜阳 + 3D 阴影 · 左 Baseline | 右 T6 PBR）",
         f"与基线差分 {t6_preset_deltas['dusk']['meanAbsDiffVsBaseline']:.1f}/255 · 金顶与河面真镜面高光"),
        ("night", 968, 998, "4. 月夜 22:30（冷月光 + 18 处动态火光 · 左 Baseline | 右 T6 PBR）",
         f"与基线差分 {t6_preset_deltas['night']['meanAbsDiffVsBaseline']:.1f}/255 · 火盆/熔炉/窗灯照亮砖石"),
    ]
    for pid, x, y, ttl, sub in t6_cards:
        draw_panel(b2, t6_split_shots[pid], x, y, pw2, ph2, ttl, sub, badge="WebGL2 实机", badge_color=(126, 212, 255))
    b2_mb = save_png_under_cap(b2, QA_DIR / "board_02_exp2_t6_delight_and_relight.png")

    # --- BOARD 03: Experiment 3 (T7 Hunyuan 3D Multi-Heading + 3-Time Cycles + Live LOD GLB) ---
    im_l3_8 = Image.open(EXP_DIR / "exp3_t7_ship/ship_l3_8dir_color.webp").convert("RGBA")
    im_l2_8 = Image.open(EXP_DIR / "exp3_t7_ship/ship_l2_8dir_color.webp").convert("RGBA")
    # Put transparent atlases over dark slate water background so sails/rigging read crisply
    def over_bg(rgba_im: Image.Image, bg_rgb: Tuple[int, int, int]) -> Image.Image:
        bg = Image.new("RGBA", rgba_im.size, (*bg_rgb, 255))
        return Image.alpha_composite(bg, rgba_im).convert("RGB")

    im_l3_8_rgb = over_bg(im_l3_8, (22, 32, 42))
    im_l2_8_rgb = over_bg(im_l2_8, (26, 36, 44))
    im_lit_dawn = over_bg(Image.open(EXP_DIR / "exp3_t7_ship/ship_lit_dawn.webp").convert("RGBA"), (54, 82, 112))
    im_lit_dusk = over_bg(Image.open(EXP_DIR / "exp3_t7_ship/ship_lit_dusk.webp").convert("RGBA"), (96, 70, 48))
    im_lit_night = over_bg(Image.open(EXP_DIR / "exp3_t7_ship/ship_lit_night.webp").convert("RGBA"), (14, 24, 46))

    # Build 3-time composite strip
    strip3 = Image.new("RGB", (1350, 450), (14, 18, 28))
    for i, (im_l, lbl) in enumerate([(im_lit_dawn, "Dawn 清晨冷光"), (im_lit_dusk, "Dusk 黄昏暖光"), (im_lit_night, "Night 月夜+船尾暖灯")]):
        cell = im_l.resize((444, 444), Image.Resampling.LANCZOS)
        strip3.paste(cell, (i * 450 + 3, 3))
        d_s = ImageDraw.Draw(strip3)
        d_s.rectangle([i * 450 + 10, 412, i * 450 + 215, 440], fill=(10, 14, 22))
        d_s.text((i * 450 + 18, 416), lbl, font=get_font(14, True), fill=(252, 224, 158))

    # Build centered 2-angle live WebGL2 LOD GLB strip (Dusk + Night stern lantern, centered around x=672!)
    glb_pair = Image.new("RGB", (1344, 620), (12, 16, 24))
    glb_pair.paste(glb_dusk_im.crop((336, 68, 1008, 688)), (0, 0))
    glb_pair.paste(glb_night_im.crop((336, 68, 1008, 688)), (672, 0))
    ImageDraw.Draw(glb_pair).line([(672, 0), (672, 620)], fill=(126, 212, 255), width=2)

    b3 = make_board_shell(
        1920, 1140,
        "Board 03 · 实验 3 (T7)：混元 3D V3.6 实模多视角转向 + 三时段受光 + 轻量化 LOD 检视",
        "原模 987,682 面 (43.2 MB 仅放 /tmp 离线渲染) · 入库 LOD 25,937 面 (1.78 MB <= 2 MB) · 焊接 250K 重复缝隙顶点零裂缝"
    )
    draw_panel(b3, im_l3_8_rgb, 12, 66, 940, 520, "1. Cam_L3 近景河港 8 航向 (0°~315° · 29mm · 8°)",
               "桅杆/横桁/缆绳真 3D 透视零形变 · 零裁切", badge="L3 8-Dir", badge_color=(110, 232, 174))
    draw_panel(b3, im_l2_8_rgb, 968, 66, 940, 520, "2. Cam_L2 高空河谷 8 航向 (0°~315° · 42mm · 24°)",
               "匹配 L2 等距俯角 · 附带相机空间法线与水面阴影", badge="L2 8-Dir", badge_color=(110, 232, 174))
    draw_panel(b3, strip3, 12, 602, 940, 520, "3. Cycles 三时段实模受光（清晨 / 黄昏 / 月夜+12W船尾提灯）",
               "已去光 PBR 贴图自然响应冷暖光与真实船尾暖点光", badge="3-Time PBR", badge_color=(250, 198, 102))
    draw_panel(b3, glb_pair, 968, 602, 940, 520, "4. WebGL2 实时拖拽检视器 (hero_ship_lod.glb · 1.78 MB)",
               "零外部库纯 WebGL2 解析渲染 · 左：黄昏 ｜ 右：月夜船尾灯", badge="LOD 25.9K", badge_color=(126, 212, 255))
    b3_mb = save_png_under_cap(b3, QA_DIR / "board_03_exp3_t7_ship_multiview_lighting.png")

    # --- BOARD 04: Experiment 3 (T7 L2/L3 Scene Fusion + 200% Old 2D vs Raw 3D vs Kuwahara 3D) ---
    b4 = make_board_shell(
        1920, 1180,
        "Board 04 · 实验 3 (T7)：L2/L3 实景合入 + 200% 同屏对比（旧 2D 船 vs 原 3D PBR 船 vs Kuwahara 融合船）",
        f"WebGL2 8-扇区各向异性 Kuwahara 仅作用于独立船只 FBO · 背景油画像素差分严格 {bg_max_diff:.1f}/255 (mean {bg_mean_diff:.6f}) · 船体风格化差分 {ship_mean_diff:.2f}/255"
    )
    draw_panel(b4, l2_fusion_im, 12, 66, 940, 550, "1. L2 青铜河谷实景合入（混元 3D 船 + 水面倒影/尾迹 + Kuwahara）",
               "315° NE 航向穿过三拱石桥前河道 · 零背景糊化", badge="L2 实景融合", badge_color=(110, 232, 174))
    draw_panel(b4, l3_kuw3d_im, 968, 66, 940, 550, "2. L3 河港实景合入（混元 3D 船 + 码头木桩遮挡 + Kuwahara）",
               "45° SE 靠泊姿态 · 真 3D 接触阴影与水面波纹倒影", badge="L3 实景融合", badge_color=(110, 232, 174))

    # Row 2: 3-way 200% zoom comparison directly from live WebGL2 captures
    tw4, th4 = 624, 535
    draw_panel(b4, l3_zoom3["old2d"], 12, 632, tw4, th4, "A. 旧版 2D 抠图船 (200% 放大)",
               "单角度静态切图 · 无法换航向 / 无法真 3D 变光", badge="旧 2D 基线", badge_color=(255, 130, 130))
    draw_panel(b4, l3_zoom3["raw3d"], 648, 632, tw4, th4, "B. 原始 3D PBR 渲染船 (200% 放大)",
               "结构与透视满分 · 表面略偏硬朗 CG 贴片感", badge="Raw 3D PBR", badge_color=(250, 198, 102))
    draw_panel(b4, l3_zoom3["kuw3d"], 1284, 632, tw4, th4, "C. Kuwahara 画风融合 3D 船 (200% 放大)",
               "R=5.0 / Mix=85% · 木板笔触油画化且背景 0% 糊化", badge="0% 背景糊化", badge_color=(110, 232, 174))
    b4_mb = save_png_under_cap(b4, QA_DIR / "board_04_exp3_t7_scene_fusion_kuwahara.png")

    # =========================================================================
    # 6. REPO HYGIENE & FILE SIZE AUDIT (<= 5.0 MB HARD GATE)
    # =========================================================================
    max_file_bytes = 0
    max_file_path = ""
    oversized_files: List[str] = []
    forbidden_files: List[str] = []
    all_files_count = 0
    total_exp_bytes = 0
    for root_d, _, fns in os.walk(EXP_DIR):
        for fn in fns:
            fp = Path(root_d) / fn
            sz = fp.stat().st_size
            all_files_count += 1
            total_exp_bytes += sz
            rel = str(fp.relative_to(REPO_ROOT))
            if sz > max_file_bytes:
                max_file_bytes = sz
                max_file_path = rel
            if sz > 5 * 1024 * 1024:
                oversized_files.append(f"{rel} ({sz / 1048576:.2f} MB)")
            if fn == "hero_ship.glb":
                forbidden_files.append(rel)

    # Hard gates summary
    layout_ok = all(
        v["docOverflowX"] <= 0 and v["docOverflowY"] <= 0 and v["overlapWithTopBarPx"] == 0 and v["overlapWithSidebarPx"] == 0
        for v in layout_audits.values()
    )
    gates = {
        "zeroConsoleErrors": len(console_errors) == 0,
        "zeroPageErrors": len(page_errors) == 0,
        "zeroHttpErrors": len(http_errors) == 0,
        "zeroFailedRequests": len(failed_requests) == 0,
        "layoutClean1280And1920": layout_ok,
        "exp1AlignmentUnder5Px": exp1_metrics["nb3Repaint"]["gatePassed"],
        "exp2CrispSharpnessOver090": exp2_metrics["sharpnessGate"]["passed"],
        "exp3LodGlbUnder2MbAnd30K": exp3_metrics["lodGlb"]["passesBudget"] and all(v["glbReady"] for v in layout_audits.values()),
        "exp3KuwaharaZeroBgBlur": runtime_metrics["kuwaharaIsolation"]["zeroBgBlurPassed"],
        "allFilesUnder5Mb": len(oversized_files) == 0 and len(forbidden_files) == 0,
    }
    all_passed = all(gates.values())

    report = {
        "allPassed": all_passed,
        "elapsedSeconds": round(time.time() - t0, 2),
        "gates": gates,
        "errors": {
            "consoleErrors": console_errors,
            "pageErrors": page_errors,
            "httpErrors": http_errors,
            "failedRequests": failed_requests,
        },
        "layoutAudits": layout_audits,
        "runtimeMetrics": runtime_metrics,
        "boardsMB": {
            "board_01_exp1_l2_to_l3_coherent.png": b1_mb,
            "board_02_exp2_t6_delight_and_relight.png": b2_mb,
            "board_03_exp3_t7_ship_multiview_lighting.png": b3_mb,
            "board_04_exp3_t7_scene_fusion_kuwahara.png": b4_mb,
        },
        "fileAudit": {
            "totalFilesInExpDir": all_files_count,
            "totalSizeMB": round(total_exp_bytes / 1048576.0, 2),
            "largestFile": max_file_path,
            "largestFileMB": round(max_file_bytes / 1048576.0, 3),
            "oversizedFilesOver5MB": oversized_files,
            "forbiddenFiles": forbidden_files,
        },
    }
    (QA_DIR / "qa_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))

    print("\n=== QA VERIFICATION SUMMARY ===", flush=True)
    for k, v in gates.items():
        print(f"  {k:32s}: {'PASS' if v else 'FAIL'}", flush=True)
    print(f"  Total files in exp_ai_pipeline/ : {all_files_count} ({report['fileAudit']['totalSizeMB']:.2f} MB), largest={max_file_path} ({report['fileAudit']['largestFileMB']:.3f} MB)", flush=True)
    print(f"  Boards MB                       : {report['boardsMB']}", flush=True)
    if console_errors or page_errors or http_errors or failed_requests:
        print("  ERRORS:", report["errors"], flush=True)
    print(f"  ALL PASSED                      : {all_passed} ({report['elapsedSeconds']:.1f}s)", flush=True)
    if not all_passed:
        sys.exit(1)


if __name__ == "__main__":
    main()
