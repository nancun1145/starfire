#!/usr/bin/env python3
"""
Independent Adversarial A/B Visual QA Suite for 《星火》(Starfire)
Concept-First 3D Proxy Non-Destructive Enhancement (`exp/concept-first-3d-proxy`).

ZERO MERCY, ZERO SELF-DECEPTION:
- Never softens any threshold.
- Never uses >1px erosion (max 3x3, 1 iter) on non-water leakage masks.
- Never skips or fakes any check.
- Supports `--phase all` (default), or split execution `--phase l2`, `--phase l3`,
  `--phase finalize` (for long SwiftShader CPU WebGL2 sessions under 10m command caps).
- Outputs:
    exp_concept_proxy/qa_boards/board_01_ab_l2_dusk_and_shadows.png
    exp_concept_proxy/qa_boards/board_02_ab_l2_weather_and_hd2k.png
    exp_concept_proxy/qa_boards/board_03_ab_l3_m3_reflections.png
    exp_concept_proxy/qa_boards/board_04_l3_paths_farquay_600pct_and_nightrain.png
    exp_concept_proxy/qa_boards/qa_report.json
"""

from __future__ import annotations

import argparse
import functools
import http.server
import io
import json
import math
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
from playwright.sync_api import Page, sync_playwright


REPO_ROOT = Path(__file__).resolve().parents[2]
EXP_DIR = REPO_ROOT / "exp_concept_proxy"
ASSETS_L2 = EXP_DIR / "assets" / "l2"
ASSETS_L3 = EXP_DIR / "assets" / "l3"
SCENES_L2 = REPO_ROOT / "assets" / "scenes_e" / "bronze_land"
SCENES_EXP = REPO_ROOT / "assets" / "scenes_e" / "bronze_land_cinema_exp"
SCENES_L3_BASE = REPO_ROOT / "assets" / "scenes_e" / "bronze_land_l3_river"
SCENES_L3_CLEAN = SCENES_EXP / "l3_river_clean"
PROPS_DIR = SCENES_EXP / "props"
ACTORS_DIR = SCENES_EXP / "actors"
QA_BOARDS_DIR = EXP_DIR / "qa_boards"

SCENE_W, SCENE_H = 1344, 756
VIEW_W, VIEW_H = 1280, 720
SAFE_PAD_X, SAFE_PAD_Y = 46, 20


def log(msg: str) -> None:
    print(msg, flush=True)


# =============================================================================
# 1. LOCAL STATIC HTTP SERVER (Quiet, Auto-Free Port)
# =============================================================================
class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass


class ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def start_static_server(root: Path) -> Tuple[ThreadedHTTPServer, int]:
    handler = functools.partial(QuietHandler, directory=str(root))
    srv = ThreadedHTTPServer(("127.0.0.1", 0), handler)
    port = int(srv.server_address[1])
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, port


# =============================================================================
# 2. IMAGE METRICS & GEOMETRY HELPERS
# =============================================================================
def png_bytes_to_rgb(raw: bytes) -> np.ndarray:
    img = Image.open(io.BytesIO(raw)).convert("RGB")
    return np.asarray(img, dtype=np.uint8)


def rgb_to_lum(rgb: np.ndarray) -> np.ndarray:
    f = rgb.astype(np.float64)
    return 0.2126 * f[..., 0] + 0.7152 * f[..., 1] + 0.0722 * f[..., 2]


def compute_color_mood(rgb: np.ndarray) -> Dict[str, float]:
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    sat_mean = float(hsv[..., 1].astype(np.float64).mean() / 255.0)
    lum = rgb_to_lum(rgb)
    contrast_std = float(lum.std())
    r_mean = float(rgb[..., 0].astype(np.float64).mean())
    g_mean = float(rgb[..., 1].astype(np.float64).mean())
    b_mean = float(rgb[..., 2].astype(np.float64).mean())
    warmth_rb_diff = float(r_mean - b_mean)
    warmth_rb_ratio = float(r_mean / max(b_mean, 1e-6))
    warmth_rg_b_ratio = float((r_mean + 0.5 * g_mean) / max(b_mean, 1e-6))
    return {
        "satMean": round(sat_mean, 6),
        "contrastStd": round(contrast_std, 4),
        "lumMean": round(float(lum.mean()), 4),
        "meanR": round(r_mean, 4),
        "meanG": round(g_mean, 4),
        "meanB": round(b_mean, 4),
        "warmthRMinusB": round(warmth_rb_diff, 4),
        "warmthRDivB": round(warmth_rb_ratio, 6),
        "warmthRPlusHalfGDivB": round(warmth_rg_b_ratio, 6),
    }


def lapvar4(rgb: np.ndarray) -> float:
    """4-neighbor Laplacian [[0,1,0],[1,-4,1],[0,1,0]] variance on grayscale float64."""
    gray = (
        0.299 * rgb[..., 0].astype(np.float64)
        + 0.587 * rgb[..., 1].astype(np.float64)
        + 0.114 * rgb[..., 2].astype(np.float64)
    )
    lap = (
        gray[:-2, 1:-1]
        + gray[2:, 1:-1]
        + gray[1:-1, :-2]
        + gray[1:-1, 2:]
        - 4.0 * gray[1:-1, 1:-1]
    )
    return float(np.var(lap))


def theoretical_cover_transform(
    vw: int = VIEW_W, vh: int = VIEW_H
) -> Tuple[float, float, float]:
    safe_w = SCENE_W - SAFE_PAD_X * 2
    safe_h = SCENE_H - SAFE_PAD_Y * 2
    sc = max(vw / safe_w, vh / safe_h)
    disp_x = (vw - SCENE_W * sc) * 0.5
    disp_y = (vh - SCENE_H * sc) * 0.5
    return sc, disp_x, disp_y


def map_scene_to_viewport_nearest(
    scene_arr: np.ndarray,
    sc: float,
    disp_x: float,
    disp_y: float,
    vw: int = VIEW_W,
    vh: int = VIEW_H,
) -> np.ndarray:
    """Exact GPU NEAREST texel mapping from 1344x756 scene to 1280x720 viewport."""
    vx = np.arange(vw, dtype=np.float64) + 0.5
    vy = np.arange(vh, dtype=np.float64) + 0.5
    sx = np.clip(np.floor((vx - disp_x) / sc).astype(np.int32), 0, SCENE_W - 1)
    sy = np.clip(np.floor((vy - disp_y) / sc).astype(np.int32), 0, SCENE_H - 1)
    return scene_arr[np.ix_(sy, sx)]


def build_l3_ship_and_dock_occ_masks_vp(
    sc: float,
    disp_x: float,
    disp_y: float,
    anim_phase: float,
    eff_storm: float = 0.0,
) -> Tuple[np.ndarray, np.ndarray]:
    """Project L3 moored ship cutout (at exact anim_phase) & dock occluder into 1280x720 viewport."""
    pm = json.loads((PROPS_DIR / "props_meta.json").read_text())

    docc = pm["ship"]["dockOccluder"]
    docc_rgba = np.asarray(Image.open(PROPS_DIR / docc["albedo"]).convert("RGBA"))
    dx0, dy0, dw, dh = docc["sceneRect"]
    docc_scene = np.zeros((SCENE_H, SCENE_W), dtype=np.uint8)
    docc_scene[dy0 : dy0 + dh, dx0 : dx0 + dw] = (docc_rgba[..., 3] > 90).astype(np.uint8)
    dock_occ_vp = map_scene_to_viewport_nearest(docc_scene, sc, disp_x, disp_y) > 0

    ship_meta = pm["ship"]
    ship_rgba = np.asarray(Image.open(PROPS_DIR / ship_meta["albedo"]).convert("RGBA"))
    ship_a = (ship_rgba[..., 3] > 90).astype(np.uint8)
    piv_loc_x, piv_loc_y = ship_meta["pivotLocalPx"]
    piv_sc_x, piv_sc_y = ship_meta["pivotScenePx"]

    storm_gain = 1.0 + eff_storm * 0.55
    heave = math.sin(anim_phase)
    roll_wave = math.sin(anim_phase)
    sway_wave = math.sin(anim_phase)
    bob_amp = ship_meta["motion"]["bobAmpPx"]
    roll_amp_deg = ship_meta["motion"]["rollAmpDeg"]
    ship_dy = -heave * bob_amp * storm_gain
    ship_dx = sway_wave * 1.15 * storm_gain
    ship_roll = roll_wave * math.radians(roll_amp_deg) * storm_gain

    c, s = math.cos(ship_roll), math.sin(ship_roll)
    tx = (piv_sc_x + ship_dx) - (c * piv_loc_x - s * piv_loc_y)
    ty = (piv_sc_y + ship_dy) - (s * piv_loc_x + c * piv_loc_y)
    M_scene = np.array([[c, -s, tx], [s, c, ty]], dtype=np.float64)
    ship_scene = cv2.warpAffine(
        ship_a, M_scene, (SCENE_W, SCENE_H), flags=cv2.INTER_NEAREST, borderValue=0
    )
    ship_vp = map_scene_to_viewport_nearest(ship_scene, sc, disp_x, disp_y) > 0
    return ship_vp, dock_occ_vp


def compute_sobel_p88_cheb_dist(rgb: np.ndarray) -> Tuple[np.ndarray, float]:
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    grad = np.hypot(gx, gy)
    thr = float(np.percentile(grad, 88.0))
    edges = (grad >= thr).astype(np.uint8)
    dist_c = cv2.distanceTransform((1 - edges).astype(np.uint8), cv2.DIST_C, 3)
    return dist_c, thr


def compose_l2_painting() -> np.ndarray:
    man = json.loads((SCENES_L2 / "scene_manifest.json").read_text())
    comp = np.asarray(Image.open(SCENES_L2 / "base_wild.webp").convert("RGB"), dtype=np.float32)
    zones = sorted(man["zones"], key=lambda z: (z["zOrder"], z["id"]))
    for z in zones:
        r = z["rect"]
        x, y, w, h = r["x"], r["y"], r["w"], r["h"]
        z_rgba = np.asarray(Image.open(SCENES_L2 / z["assets"]["albedo"]).convert("RGBA"), dtype=np.float32)
        a = z_rgba[..., 3:4] / 255.0
        comp[y : y + h, x : x + w] = comp[y : y + h, x : x + w] * (1.0 - a) + z_rgba[..., :3] * a
    return np.clip(comp, 0, 255).astype(np.uint8)


def evaluate_object_id_alignment(
    obj_id: np.ndarray,
    dist_c: np.ndarray,
    specs: List[Tuple[str, List[int]]],
    exclude_border: bool = True,
) -> Dict[str, Dict[str, Any]]:
    k3 = np.ones((3, 3), dtype=np.uint8)
    out: Dict[str, Dict[str, Any]] = {}
    for name, ids in specs:
        m = np.isin(obj_id, ids).astype(np.uint8)
        bnd = (m > 0) & (cv2.erode(m, k3, iterations=1) == 0)
        if exclude_border:
            bnd[0, :] = False
            bnd[-1, :] = False
            bnd[:, 0] = False
            bnd[:, -1] = False
        ds = dist_c[bnd].astype(np.float64)
        if ds.size == 0:
            out[name] = {
                "ids": ids,
                "pixelCount": int(m.sum()),
                "boundaryPx": 0,
                "medianPx": 999.0,
                "meanPx": 999.0,
                "p90Px": 999.0,
                "pass": False,
            }
        else:
            med = float(np.median(ds))
            out[name] = {
                "ids": ids,
                "pixelCount": int(m.sum()),
                "boundaryPx": int(ds.size),
                "medianPx": round(med, 3),
                "meanPx": round(float(np.mean(ds)), 3),
                "p90Px": round(float(np.percentile(ds, 90)), 3),
                "pass": med <= 4.0,
            }
    return out


# =============================================================================
# 3. BOARD RENDERING HELPERS
# =============================================================================
def get_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    for c in candidates:
        if os.path.exists(c):
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


def amplify_diff_heatmap(a: np.ndarray, b: np.ndarray, gain: float = 5.0) -> np.ndarray:
    diff = np.abs(a.astype(np.float32) - b.astype(np.float32))
    mag = np.clip(diff.mean(axis=-1) * gain, 0, 255).astype(np.uint8)
    heat_bgr = cv2.applyColorMap(mag, cv2.COLORMAP_INFERNO)
    return cv2.cvtColor(heat_bgr, cv2.COLOR_BGR2RGB)


def amplify_diff_rgb(a: np.ndarray, b: np.ndarray, gain: float = 10.0) -> np.ndarray:
    diff = np.abs(a.astype(np.float32) - b.astype(np.float32)) * gain
    return np.clip(diff, 0, 255).astype(np.uint8)


def make_panel(
    img_rgb: np.ndarray,
    w: int,
    h: int,
    title: str,
    subtitle: str = "",
    status: str | None = None,
    interp: int = cv2.INTER_AREA,
) -> Image.Image:
    header_h = 46 if subtitle else 28
    canvas = Image.new("RGB", (w, h + header_h), (16, 19, 26))
    draw = ImageDraw.Draw(canvas)
    f_title = get_font(15)
    f_sub = get_font(12)

    badge_col = (110, 224, 154) if status == "PASS" else ((255, 96, 96) if status == "FAIL" else (238, 194, 114))
    draw.rectangle([0, 0, w, header_h], fill=(22, 26, 36))
    draw.line([(0, header_h - 1), (w, header_h - 1)], fill=(64, 74, 96), width=1)
    if status:
        tag = f"[{status}] "
        draw.text((8, 5), tag, fill=badge_col, font=f_title)
        tx = 8 + int(draw.textlength(tag, font=f_title))
    else:
        tx = 8
    draw.text((tx, 5), title, fill=(238, 242, 248), font=f_title)
    if subtitle:
        draw.text((8, 25), subtitle, fill=(168, 180, 200), font=f_sub)

    resized = cv2.resize(img_rgb, (w, h), interpolation=interp)
    canvas.paste(Image.fromarray(resized), (0, header_h))
    draw.rectangle([0, 0, w - 1, h + header_h - 1], outline=(58, 66, 84), width=1)
    return canvas


def assemble_board(
    out_path: Path,
    banner_title: str,
    banner_sub: str,
    rows: List[List[Image.Image]],
    pad: int = 12,
) -> None:
    row_ws = [sum(p.width for p in row) + pad * (len(row) + 1) for row in rows]
    row_hs = [max(p.height for p in row) for row in rows]
    banner_h = 62
    total_w = max(row_ws)
    total_h = banner_h + sum(row_hs) + pad * (len(rows) + 1)

    board = Image.new("RGB", (total_w, total_h), (10, 12, 16))
    draw = ImageDraw.Draw(board)
    draw.rectangle([0, 0, total_w, banner_h], fill=(18, 22, 32))
    draw.line([(0, banner_h - 1), (total_w, banner_h - 1)], fill=(214, 172, 96), width=2)
    draw.text((16, 10), banner_title, fill=(255, 226, 156), font=get_font(20))
    draw.text((16, 37), banner_sub, fill=(176, 188, 208), font=get_font(13))

    y = banner_h + pad
    for row, rh in zip(rows, row_hs):
        x = pad
        for p in row:
            board.paste(p, (x, y))
            x += p.width + pad
        y += rh + pad

    out_path.parent.mkdir(parents=True, exist_ok=True)
    board.save(out_path, format="PNG")


# =============================================================================
# 4. PLAYWRIGHT CAPTURE & BROWSER SETUP HELPERS
# =============================================================================
RAF_WEBGL_INIT_SCRIPT = """
(() => {
  const origRAF = window.requestAnimationFrame.bind(window);
  const origCancel = window.cancelAnimationFrame.bind(window);
  const pending = new Map();
  const frameTsCounts = new Map();
  let tsOrder = [];
  let totalRafCalls = 0;

  window.requestAnimationFrame = (cb) => {
    totalRafCalls++;
    const stack = (new Error().stack || '').split('\\n').slice(1, 4).map((s) => s.trim()).join(' | ');
    const id = origRAF((ts) => {
      pending.delete(id);
      const key = Math.round(ts * 100);
      const prev = frameTsCounts.get(key) || 0;
      if (prev === 0) {
        tsOrder.push(key);
        if (tsOrder.length > 40) {
          const old = tsOrder.shift();
          frameTsCounts.delete(old);
        }
      }
      frameTsCounts.set(key, prev + 1);
      cb(ts);
    });
    pending.set(id, stack);
    return id;
  };
  window.cancelAnimationFrame = (id) => {
    pending.delete(id);
    return origCancel(id);
  };

  const origGetContext = HTMLCanvasElement.prototype.getContext;
  const webglEntries = [];
  HTMLCanvasElement.prototype.getContext = function(type, attrs) {
    const ctx = origGetContext.call(this, type, attrs);
    if (ctx && (type === 'webgl' || type === 'webgl2' || type === 'experimental-webgl')) {
      if (!webglEntries.some((e) => e.ctx === ctx)) {
        webglEntries.push({ ctx, canvas: this, type });
      }
    }
    return ctx;
  };

  window.__qaHooks = {
    getRafStats: () => {
      const recentCounts = tsOrder.slice(-12).map((k) => frameTsCounts.get(k) || 0);
      const maxPerTick = recentCounts.length ? Math.max(...recentCounts) : 0;
      const lastPerTick = recentCounts.length ? recentCounts[recentCounts.length - 1] : 0;
      const domWebglContexts = webglEntries.filter((e) => e.canvas && e.canvas.isConnected).length;
      return {
        pendingCount: pending.size,
        pendingStacks: Array.from(pending.values()),
        totalRafCalls,
        recentCallbacksPerTick: recentCounts,
        maxCallbacksPerTick: maxPerTick,
        lastCallbacksPerTick: lastPerTick,
        domWebglContexts,
        webglContextsCreatedTotal: webglEntries.length,
        pixiSharedStarted: !!(window.PIXI && PIXI.Ticker && PIXI.Ticker.shared && PIXI.Ticker.shared.started),
        pixiSystemStarted: !!(window.PIXI && PIXI.Ticker && PIXI.Ticker.system && PIXI.Ticker.system.started),
      };
    },
  };
})();
"""


def capture_frame(page: Page, label: str, need_render: bool = False) -> np.ndarray:
    """
    Wait for Chromium compositor to flush the already-queued WebGL2 render
    (only calling renderNow() if need_render=True) and take a 1280x720 screenshot.
    """
    ts = time.time()
    if need_render:
        page.evaluate("() => window.__proxyExp.renderNow()")
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    raw = page.screenshot(type="png", timeout=120000)
    rgb = png_bytes_to_rgb(raw)
    log(f"  [cap] {label:26s} ({time.time() - ts:5.1f}s) meanRGB={rgb.mean(axis=(0, 1)).round(1).tolist()}")
    return rgb


def wait_hud_collapsed_settled(page: Page) -> None:
    """Wait until #controlPanel & #abSwitchWrap CSS 0.22s opacity transitions finish completely!"""
    page.wait_for_function(
        """() => {
            const cp = document.getElementById('controlPanel');
            const ab = document.getElementById('abSwitchWrap');
            const bh = document.getElementById('bottomHint');
            return parseFloat(getComputedStyle(cp).opacity) === 0
                && parseFloat(getComputedStyle(ab).opacity) === 0
                && parseFloat(getComputedStyle(bh).opacity) === 0;
        }""",
        polling=50,
        timeout=5000,
    )


def open_qa_page(p: Any, url: str):
    browser = p.chromium.launch(
        headless=True,
        args=[
            "--use-gl=angle",
            "--use-angle=swiftshader",
            "--enable-webgl",
            "--ignore-gpu-blocklist",
        ],
    )
    context = browser.new_context(
        viewport={"width": VIEW_W, "height": VIEW_H},
        device_scale_factor=1,
    )
    context.add_init_script(RAF_WEBGL_INIT_SCRIPT)
    page = context.new_page()
    errs: Dict[str, List[Any]] = {
        "consoleErrors": [],
        "pageErrors": [],
        "httpErrors": [],
        "requestFailed": [],
    }
    page.on(
        "console",
        lambda msg: errs["consoleErrors"].append(f"[{msg.type}] {msg.text}")
        if msg.type == "error"
        else None,
    )
    page.on("pageerror", lambda exc: errs["pageErrors"].append(str(exc)))
    page.on(
        "response",
        lambda resp: errs["httpErrors"].append({"url": resp.url, "status": resp.status})
        if resp.status >= 400
        else None,
    )
    page.on(
        "requestfailed",
        lambda req: errs["requestFailed"].append({"url": req.url, "failure": req.failure}),
    )
    log(f"Navigating to {url} ...")
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_function(
        "() => window.__proxyExp && window.__proxyExp.isReady() === true",
        polling=150,
        timeout=90000,
    )
    return browser, page, errs


# =============================================================================
# 5. PHASE RUNNERS (OFFLINE + L2 + L3 + FINALIZE)
# =============================================================================
def run_offline_audits(cache_dir: Path) -> Dict[str, Any]:
    log("=== PHASE 1: Independent Offline Asset Audits ===")
    k3 = np.ones((3, 3), dtype=np.uint8)
    gates: Dict[str, Any] = {}

    l2_meta = json.loads((ASSETS_L2 / "l2_proxy_meta.json").read_text())
    l3_meta = json.loads((ASSETS_L3 / "l3_proxy_meta.json").read_text())
    l2_oid = np.asarray(Image.open(ASSETS_L2 / "l2_object_id.png"))
    if l2_oid.ndim == 3:
        l2_oid = l2_oid[..., 0]
    l3_oid = np.asarray(Image.open(ASSETS_L3 / "l3_object_id.png"))
    if l3_oid.ndim == 3:
        l3_oid = l3_oid[..., 0]

    l2_painting = compose_l2_painting()
    l2_dist_c, l2_sobel_thr = compute_sobel_p88_cheb_dist(l2_painting)
    l2_specs = [
        ("L2_wonder_temple", [8]),
        ("L2_bridge_parapet_braziers", [9]),
        ("L2_bridge_and_harbor", [7, 9]),
        ("L2_foundry_furnaces", [6]),
        ("L2_citadel_walls", [5]),
        ("L2_farm_terraces", [4]),
        ("L2_quarry_cliff", [3]),
    ]
    l2_align = evaluate_object_id_alignment(l2_oid, l2_dist_c, l2_specs, exclude_border=False)

    l3_painting_clean = np.asarray(Image.open(SCENES_L3_CLEAN / "base.webp").convert("RGB"))
    l3_dist_c, l3_sobel_thr = compute_sobel_p88_cheb_dist(l3_painting_clean)
    l3_specs = [
        ("L3_bridge_parapet_braziers", [4]),
        ("L3_bridge_arches_piers", [3, 4]),
        ("L3_fg_dock_posts", [5]),
        ("L3_left_stall_barrels", [6, 9]),
        ("L3_far_quay_barrels_jetty", [7, 8]),
        ("L3_water_shoreline", [2]),
    ]
    l3_align = evaluate_object_id_alignment(l3_oid, l3_dist_c, l3_specs, exclude_border=True)

    l2_worst = max(v["medianPx"] for v in l2_align.values())
    l3_worst = max(v["medianPx"] for v in l3_align.values())
    l2_meta_worst = max(v["medianPx"] for v in l2_meta["landmarkAlignment"].values())
    l3_meta_worst = max(v["medianPx"] for v in l3_meta["landmarkAlignment"].values())
    g6_pass = (
        all(v["pass"] for v in l2_align.values())
        and all(v["pass"] for v in l3_align.values())
        and l2_meta_worst <= 4.0
        and l3_meta_worst <= 4.0
    )
    gates["B6_wireframe_alignment_sobel_p88"] = {
        "pass": g6_pass,
        "l2SobelP88Thr": round(l2_sobel_thr, 3),
        "l3SobelP88Thr": round(l3_sobel_thr, 3),
        "l2WorstMedianPx": l2_worst,
        "l3WorstMedianPx": l3_worst,
        "l2MetaWorstMedianPx": l2_meta_worst,
        "l3MetaWorstMedianPx": l3_meta_worst,
        "l2Landmarks": l2_align,
        "l3Landmarks": l3_align,
    }
    log(f"[{'PASS' if g6_pass else 'FAIL'}] B6_wireframe_alignment_sobel_p88 | L2 worst={l2_worst}px, L3 worst={l3_worst}px")

    shd_am = np.asarray(Image.open(ASSETS_L2 / "l2_shadows_am.webp").convert("RGB"))
    shd_pm = np.asarray(Image.open(ASSETS_L2 / "l2_shadows_pm.webp").convert("RGB"))
    l2_sky_disk = l2_oid == 0
    shd_sky_mins = {
        "am_0615_R": int(shd_am[..., 0][l2_sky_disk].min()),
        "am_0830_G": int(shd_am[..., 1][l2_sky_disk].min()),
        "am_1100_B": int(shd_am[..., 2][l2_sky_disk].min()),
        "pm_1330_R": int(shd_pm[..., 0][l2_sky_disk].min()),
        "pm_1600_G": int(shd_pm[..., 1][l2_sky_disk].min()),
        "pm_1815_B": int(shd_pm[..., 2][l2_sky_disk].min()),
    }
    shd_disk_sky_min = min(shd_sky_mins.values())
    shd_disk_am_pm_diff = float(
        np.abs(shd_am[..., 0].astype(np.float64) - shd_pm[..., 2].astype(np.float64))[~l2_sky_disk].mean()
    )
    g7d_pass = shd_disk_sky_min == 255
    gates["B7_disk_l2_shadows_zero_sky_leak"] = {
        "pass": g7d_pass,
        "skyPixelCount": int(l2_sky_disk.sum()),
        "channelSkyMins": shd_sky_mins,
        "overallSkyMin": shd_disk_sky_min,
        "am0615VsPm1815NonSkyMeanAbsDiff": round(shd_disk_am_pm_diff, 3),
    }
    log(f"[{'PASS' if g7d_pass else 'FAIL'}] B7_disk_l2_shadows_zero_sky_leak | skyMin={shd_disk_sky_min}/255")

    w3d_rgb = np.asarray(Image.open(ASSETS_L3 / "l3_water_mask_3d.webp").convert("RGB"))
    wold_rgb = np.asarray(Image.open(SCENES_L3_CLEAN / "water_mask.webp").convert("RGB"))
    w3d_r = w3d_rgb[..., 0]
    w_bin = w3d_r > 127
    w_cov_pct = float(w_bin.mean() * 100.0)

    def find_interior_holes(mask_bool: np.ndarray, conn: int) -> List[Dict[str, Any]]:
        inv = (~mask_bool).astype(np.uint8)
        n_lbl, _, stats, _ = cv2.connectedComponentsWithStats(inv, connectivity=conn)
        holes = []
        h_i, w_i = mask_bool.shape
        for i in range(1, n_lbl):
            x, y, wb, hb, area = [int(v) for v in stats[i]]
            if x > 0 and y > 0 and (x + wb) < w_i and (y + hb) < h_i:
                holes.append({"area": area, "bbox": [x, y, wb, hb]})
        return holes

    holes4 = find_interior_holes(w_bin, 4)
    holes8 = find_interior_holes(w_bin, 8)
    arch1_px = int(w_bin[330:410, 310:480].sum())
    arch2_px = int(w_bin[310:410, 600:820].sum())
    arch3_px = int(w_bin[355:410, 915:1055].sum())

    n_wcc, w_labels, w_stats, _ = cv2.connectedComponentsWithStats(w_bin.astype(np.uint8), connectivity=8)
    main_river_lbl = 1 + int(np.argmax(w_stats[1:, cv2.CC_STAT_AREA])) if n_wcc > 1 else 0
    arch1_conn = bool((w_labels[330:410, 310:480] == main_river_lbl).any())
    arch2_conn = bool((w_labels[310:410, 600:820] == main_river_lbl).any())
    arch3_conn = bool((w_labels[355:410, 915:1055] == main_river_lbl).any())

    fg_dock_disk_er = cv2.erode((l3_oid == 5).astype(np.uint8), k3, iterations=1) > 0
    bridge_disk_er = cv2.erode(np.isin(l3_oid, [3, 4]).astype(np.uint8), k3, iterations=1) > 0
    w3d_dock_leak = int((w3d_r[fg_dock_disk_er] > 0).sum())
    w3d_bridge_leak = int((w3d_r[bridge_disk_er] > 0).sum())
    wold_dock_leak = int((wold_rgb[..., 0][fg_dock_disk_er] > 0).sum())
    wold_bridge_leak = int((wold_rgb[..., 0][bridge_disk_er] > 0).sum())

    g9_pass = (
        w_cov_pct >= 23.0
        and len(holes4) == 0
        and len(holes8) == 0
        and arch1_px > 0
        and arch2_px > 0
        and arch3_px > 0
        and arch1_conn
        and arch2_conn
        and arch3_conn
        and w3d_dock_leak == 0
        and w3d_bridge_leak == 0
    )
    gates["B9_l3_3d_water_mask"] = {
        "pass": g9_pass,
        "coveragePct": round(w_cov_pct, 3),
        "interiorHoles4": len(holes4),
        "interiorHoles8": len(holes8),
        "archWaterPx": [arch1_px, arch2_px, arch3_px],
        "archConnectedToMainRiver": [arch1_conn, arch2_conn, arch3_conn],
        "w3dDockLeak1pxEr": w3d_dock_leak,
        "w3dBridgeLeak1pxEr": w3d_bridge_leak,
        "legacyWaterMaskDockLeak1pxEr": wold_dock_leak,
        "legacyWaterMaskBridgeLeak1pxEr": wold_bridge_leak,
    }
    log(
        f"[{'PASS' if g9_pass else 'FAIL'}] B9_l3_3d_water_mask | cov={w_cov_pct:.2f}% holes={len(holes4)}/{len(holes8)} arches={[arch1_px, arch2_px, arch3_px]}"
    )

    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / "offline.json").write_text(json.dumps(gates, indent=2, ensure_ascii=False))
    return gates


def run_l2_phase(cache_dir: Path) -> Dict[str, Any]:
    log("\n=== PHASE 2A: Live Chromium L2 Audit (Gates A1, A2-L2, A3, A4-L2, A5, B7, B8) ===")
    k3 = np.ones((3, 3), dtype=np.uint8)
    l2_oid = np.asarray(Image.open(ASSETS_L2 / "l2_object_id.png"))
    if l2_oid.ndim == 3:
        l2_oid = l2_oid[..., 0]
    sc_l2, dx_l2, dy_l2 = theoretical_cover_transform()
    l2_oid_vp = map_scene_to_viewport_nearest(l2_oid, sc_l2, dx_l2, dy_l2)

    srv, port = start_static_server(REPO_ROOT)
    url = f"http://127.0.0.1:{port}/exp_concept_proxy/poc_concept_proxy.html"
    images: Dict[str, np.ndarray] = {}
    out: Dict[str, Any] = {"gates": {}}

    try:
        with sync_playwright() as p:
            browser, page, errs = open_qa_page(p, url)
            page.wait_for_timeout(350)

            # Gate A1: Viewport & HUD + live rAF snapshot
            hud_metrics = page.evaluate(
                """() => {
                    const canvas = document.querySelector('#stageWrap canvas');
                    const cr = canvas ? canvas.getBoundingClientRect() : null;
                    const cp = document.getElementById('controlPanel');
                    const ov = document.getElementById('loadingOverlay');
                    return {
                        innerWidth: window.innerWidth,
                        innerHeight: window.innerHeight,
                        docScrollHeight: document.documentElement.scrollHeight,
                        bodyScrollHeight: document.body.scrollHeight,
                        canvasRect: cr ? { x: cr.x, y: cr.y, w: cr.width, h: cr.height } : null,
                        controlPanel: cp ? {
                            clientHeight: cp.clientHeight,
                            scrollHeight: cp.scrollHeight,
                            overflowPx: cp.scrollHeight - cp.clientHeight,
                        } : null,
                        loadingHidden: ov ? ov.classList.contains('hidden') : false,
                        state: window.__proxyExp.getState(),
                        raf: window.__qaHooks.getRafStats(),
                    };
                }"""
            )
            page.evaluate("() => window.__proxyExp.setCaptureFreeze(true)")
            images["l2_initial_hud"] = capture_frame(page, "l2_initial_hud")

            cr = hud_metrics["canvasRect"] or {"x": -1, "y": -1, "w": 0, "h": 0}
            canvas_cov_pct = (
                (min(cr["w"], VIEW_W) * min(cr["h"], VIEW_H)) / (VIEW_W * VIEW_H) * 100.0
                if cr["x"] == 0 and cr["y"] == 0
                else 0.0
            )
            cp_m = hud_metrics["controlPanel"]
            g_a1_pass = (
                abs(cr["x"]) < 0.5
                and abs(cr["y"]) < 0.5
                and abs(cr["w"] - VIEW_W) < 0.5
                and abs(cr["h"] - VIEW_H) < 0.5
                and cp_m is not None
                and cp_m["scrollHeight"] <= cp_m["clientHeight"]
                and hud_metrics["docScrollHeight"] <= hud_metrics["innerHeight"]
                and hud_metrics["bodyScrollHeight"] <= hud_metrics["innerHeight"]
                and hud_metrics["loadingHidden"]
            )
            out["gates"]["A1_viewport_and_hud"] = {
                "pass": g_a1_pass,
                "canvasCoveragePct": round(canvas_cov_pct, 3),
                "canvasRect": cr,
                "controlPanelScrollH": cp_m["scrollHeight"] if cp_m else None,
                "controlPanelClientH": cp_m["clientHeight"] if cp_m else None,
                "controlPanelOverflowPx": cp_m["overflowPx"] if cp_m else None,
                "docScrollHeight": hud_metrics["docScrollHeight"],
                "innerHeight": hud_metrics["innerHeight"],
                "loadingHidden": hud_metrics["loadingHidden"],
                "proxyAssetsLoaded": hud_metrics["state"]["proxyAssetsLoaded"],
            }
            log(
                f"[{'PASS' if g_a1_pass else 'FAIL'}] A1_viewport_and_hud | cov={canvas_cov_pct:.1f}% overflow={cp_m['overflowPx']}px"
            )

            out["l2_hygiene_live"] = {
                "activeRafLoops": hud_metrics["raf"]["maxCallbacksPerTick"],
                "pendingRafCountLive": hud_metrics["raf"]["pendingCount"],
                "recentCallbacksPerTick": hud_metrics["raf"]["recentCallbacksPerTick"],
                "activeTickers": hud_metrics["state"]["activeTickers"],
                "domWebglContexts": hud_metrics["raf"]["domWebglContexts"],
                "webglContextsCreatedTotal": hud_metrics["raf"]["webglContextsCreatedTotal"],
            }

            # Collapse HUD & WAIT for 0.22s CSS opacity fade-out to complete!
            log("\n--- L2 Block 1: Dusk A/B, Hover Highlight & Switch 4 LapVar4 ---")
            page.evaluate(
                """() => {
                    const api = window.__proxyExp;
                    api.setHudCollapsed(true);
                    api.setDiffFreeze(true);
                    api.setParallax(0, 0, true);
                }"""
            )
            wait_hud_collapsed_settled(page)
            img_l2_dusk_enh = capture_frame(page, "l2_dusk_enh_1x_hd2k")
            images["l2_dusk_enh"] = img_l2_dusk_enh
            images["l2_1x_hd_enh"] = img_l2_dusk_enh

            # Gate B8: Picking + Hover Highlight (ID=8 Sun Temple)
            l2_unique_ids = [int(v) for v in np.unique(l2_oid)]
            l2_0aa_ok = set(l2_unique_ids).issubset(set(range(10)))
            pick_targets = [
                ("sun_temple", 8, "wonder_bronze"),
                ("bridge_parapet", 9, "river"),
                ("bridge_harbor", 7, "river"),
                ("foundry_furnaces", 6, "industry"),
                ("citadel", 5, "center"),
                ("farm", 4, "farm"),
                ("quarry", 3, "quarry"),
                ("sky", 0, None),
            ]
            pick_results: Dict[str, Any] = {}
            all_picks_ok = True
            for pname, exp_id, exp_zone in pick_targets:
                m = (l2_oid == exp_id).astype(np.uint8)
                dt_m = cv2.distanceTransform(m, cv2.DIST_L2, 5)
                iy, ix = np.unravel_index(int(np.argmax(dt_m)), dt_m.shape)
                u = (ix + 0.5) / SCENE_W
                v = (iy + 0.5) / SCENE_H
                hit = page.evaluate("([u, v]) => window.__proxyExp.pickObjectId(u, v, 'L2')", [u, v])
                ok = (hit["id"] == exp_id) and (hit["zoneId"] == exp_zone)
                all_picks_ok = all_picks_ok and ok
                pick_results[pname] = {
                    "uv": [round(u, 4), round(v, 4)],
                    "expectedId": exp_id,
                    "expectedZone": exp_zone,
                    "got": hit,
                    "pass": ok,
                }

            page.evaluate("() => window.__proxyExp.setHoverObjId(8)")
            img_l2_hover8 = capture_frame(page, "l2_hover8_temple")
            images["l2_hover8"] = img_l2_hover8

            diff_hover = np.abs(img_l2_hover8.astype(np.float64) - img_l2_dusk_enh.astype(np.float64))
            temple_vp = l2_oid_vp == 8
            temple_mean_diff = float(diff_hover[temple_vp].mean())
            temple_max_diff = float(diff_hover[temple_vp].max())
            dist_from_temple = cv2.distanceTransform((~temple_vp).astype(np.uint8), cv2.DIST_C, 3)
            hud_top_mask = (np.arange(VIEW_H)[:, None] < 48) & (
                (np.arange(VIEW_W)[None, :] < 445) | (np.arange(VIEW_W)[None, :] > 1160)
            )
            far40_max = int(np.round(diff_hover.max(axis=-1)[(dist_from_temple > 40) & (~hud_top_mask)].max()))
            far80_max = int(np.round(diff_hover.max(axis=-1)[(dist_from_temple > 80) & (~hud_top_mask)].max()))
            g_b8_pass = l2_0aa_ok and all_picks_ok and temple_mean_diff > 2.0 and far80_max == 0
            out["gates"]["B8_l2_0aa_object_id_and_hover"] = {
                "pass": g_b8_pass,
                "uniqueIdsInPng": l2_unique_ids,
                "strictZeroAA": l2_0aa_ok,
                "allPicksAccurate": all_picks_ok,
                "picks": pick_results,
                "hoverTempleMeanAbsDiff": round(temple_mean_diff, 3),
                "hoverTempleMaxAbsDiff": round(temple_max_diff, 1),
                "hoverFarGt40PxMaxAbsDiff": far40_max,
                "hoverFarGt80PxMaxAbsDiff": far80_max,
            }
            log(
                f"[{'PASS' if g_b8_pass else 'FAIL'}] B8_l2_0aa_object_id_and_hover | picks={all_picks_ok} templeDiff={temple_mean_diff:.2f} far40={far40_max} far80={far80_max}"
            )

            # Gate A3: Original d250732 Dusk 17.8h (auto-clears hoverObjId=0!)
            page.evaluate("() => window.__proxyExp.setProxyMode('original')")
            img_l2_dusk_orig = capture_frame(page, "l2_dusk_orig_1x_hd2k")
            images["l2_dusk_orig"] = img_l2_dusk_orig

            mood_orig = compute_color_mood(img_l2_dusk_orig)
            mood_enh = compute_color_mood(img_l2_dusk_enh)
            sat_ratio = mood_enh["satMean"] / max(mood_orig["satMean"], 1e-6)
            contrast_ratio = mood_enh["contrastStd"] / max(mood_orig["contrastStd"], 1e-6)
            warmth_rb_diff_ratio = mood_enh["warmthRMinusB"] / max(mood_orig["warmthRMinusB"], 1e-6)
            warmth_rb_ratio_ratio = mood_enh["warmthRDivB"] / max(mood_orig["warmthRDivB"], 1e-6)
            warmth_rg_b_ratio = mood_enh["warmthRPlusHalfGDivB"] / max(mood_orig["warmthRPlusHalfGDivB"], 1e-6)
            g_a3_pass = (
                sat_ratio >= 0.92
                and contrast_ratio >= 0.90
                and warmth_rb_diff_ratio >= 0.90
                and warmth_rb_ratio_ratio >= 0.90
            )
            out["gates"]["A3_l2_dusk_color_mood_preservation"] = {
                "pass": g_a3_pass,
                "satRatio": round(sat_ratio, 4),
                "contrastRatio": round(contrast_ratio, 4),
                "warmthRMinusBRatio": round(warmth_rb_diff_ratio, 4),
                "warmthRDivBRatio": round(warmth_rb_ratio_ratio, 4),
                "warmthRPlusHalfGDivBRatio": round(warmth_rg_b_ratio, 4),
                "orig": mood_orig,
                "enhanced": mood_enh,
            }
            log(
                f"[{'PASS' if g_a3_pass else 'FAIL'}] A3_l2_dusk_color_mood | sat={sat_ratio:.3f} std={contrast_ratio:.3f} R-B={warmth_rb_diff_ratio:.3f} R/B={warmth_rb_ratio_ratio:.3f}"
            )

            # Gate A5: Switch 4 hd2k/sd756 LapVar4 @ 1x & 2x
            page.evaluate("() => window.__proxyExp.setResMode('sd756')")
            img_orig_1x_sd = capture_frame(page, "l2_1x_sd_orig")

            page.evaluate("() => window.__proxyExp.setProxyMode('enhanced')")
            img_enh_1x_sd = capture_frame(page, "l2_1x_sd_enh")
            images["l2_1x_sd_enh"] = img_enh_1x_sd

            page.evaluate("() => window.__proxyExp.setCameraZoom(2.0, [0.484, 0.215])")
            img_enh_2x_sd = capture_frame(page, "l2_2x_sd_enh")
            images["l2_2x_sd_enh"] = img_enh_2x_sd

            page.evaluate("() => window.__proxyExp.setProxyMode('original')")
            img_orig_2x_sd = capture_frame(page, "l2_2x_sd_orig")

            page.evaluate("() => window.__proxyExp.setResMode('hd2k')")
            img_orig_2x_hd = capture_frame(page, "l2_2x_hd_orig")

            page.evaluate("() => window.__proxyExp.setProxyMode('enhanced')")
            img_enh_2x_hd = capture_frame(page, "l2_2x_hd_enh")
            images["l2_2x_hd_enh"] = img_enh_2x_hd

            def lap_pair(hd: np.ndarray, sd: np.ndarray) -> Dict[str, float]:
                lv_hd_int = lapvar4(hd[180:720, 60:1220])
                lv_sd_int = lapvar4(sd[180:720, 60:1220])
                lv_hd_nohud = lapvar4(hd[52:720, 0:1280])
                lv_sd_nohud = lapvar4(sd[52:720, 0:1280])
                lv_hd_full = lapvar4(hd)
                lv_sd_full = lapvar4(sd)
                return {
                    "hdInterior": round(lv_hd_int, 3),
                    "sdInterior": round(lv_sd_int, 3),
                    "ratioInterior": round(lv_hd_int / max(lv_sd_int, 1e-9), 4),
                    "hdCanvasNoHud": round(lv_hd_nohud, 3),
                    "sdCanvasNoHud": round(lv_sd_nohud, 3),
                    "ratioCanvasNoHud": round(lv_hd_nohud / max(lv_sd_nohud, 1e-9), 4),
                    "hdFull": round(lv_hd_full, 3),
                    "sdFull": round(lv_sd_full, 3),
                    "ratioFull": round(lv_hd_full / max(lv_sd_full, 1e-9), 4),
                }

            lv_enh_1x = lap_pair(img_l2_dusk_enh, img_enh_1x_sd)
            lv_enh_2x = lap_pair(img_enh_2x_hd, img_enh_2x_sd)
            lv_orig_1x = lap_pair(img_l2_dusk_orig, img_orig_1x_sd)
            lv_orig_2x = lap_pair(img_orig_2x_hd, img_orig_2x_sd)

            g_a5_pass = (
                1.02 <= lv_enh_1x["ratioInterior"] <= 1.35
                and 1.02 <= lv_enh_1x["ratioCanvasNoHud"] <= 1.35
                and lv_enh_2x["ratioInterior"] >= 4.5
                and lv_enh_2x["ratioCanvasNoHud"] >= 4.5
            )
            out["gates"]["A5_switch4_hd2k_lapvar4_and_2x_zoom"] = {
                "pass": g_a5_pass,
                "enhanced_1x": lv_enh_1x,
                "enhanced_2x": lv_enh_2x,
                "original_1x": lv_orig_1x,
                "original_2x": lv_orig_2x,
            }
            log(
                f"[{'PASS' if g_a5_pass else 'FAIL'}] A5_switch4_hd2k_lapvar4 | enh1x(int/noHud/full)={lv_enh_1x['ratioInterior']}/{lv_enh_1x['ratioCanvasNoHud']}/{lv_enh_1x['ratioFull']} [1.02..1.35] orig1x={lv_orig_1x['ratioInterior']} | enh2x={lv_enh_2x['ratioInterior']}/{lv_enh_2x['ratioCanvasNoHud']}/{lv_enh_2x['ratioFull']} (>=4.5)"
            )

            # Gate B7 Live: L2 6-Frame Soft Penumbra Sun Shadows
            log("\n--- L2 Block 2: Switch 1 6-Frame Sun Shadows ---")
            page.evaluate("() => { window.__proxyExp.setCameraZoom(1.0, [0.5, 0.5]); window.__proxyExp.setHour(9.5); }")
            shd_state_0930 = page.evaluate("() => window.__proxyExp.getShadowState()")
            img_l2_0930_on = capture_frame(page, "l2_0930_shd_on")

            page.evaluate("() => window.__proxyExp.setProxyFlag('shadows3d', false)")
            img_l2_0930_off = capture_frame(page, "l2_0930_shd_off")

            page.evaluate("() => window.__proxyExp.setHour(6.25)")
            img_l2_0615_off = capture_frame(page, "l2_0615_shd_off")

            page.evaluate("() => window.__proxyExp.setProxyFlag('shadows3d', true)")
            img_l2_0615_on = capture_frame(page, "l2_0615_shd_on")

            page.evaluate("() => window.__proxyExp.setHour(18.25)")
            img_l2_1815_on = capture_frame(page, "l2_1815_shd_on")

            page.evaluate("() => window.__proxyExp.setProxyFlag('shadows3d', false)")
            img_l2_1815_off = capture_frame(page, "l2_1815_shd_off")

            page.evaluate("() => window.__proxyExp.setProxyFlag('shadows3d', true)")

            images["l2_0930_on"] = img_l2_0930_on
            images["l2_0930_off"] = img_l2_0930_off
            images["l2_0615_on"] = img_l2_0615_on
            images["l2_0615_off"] = img_l2_0615_off
            images["l2_1815_on"] = img_l2_1815_on
            images["l2_1815_off"] = img_l2_1815_off

            diff_0930 = np.abs(img_l2_0930_on.astype(np.int32) - img_l2_0930_off.astype(np.int32))
            diff_0930_maxch = diff_0930.max(axis=-1)
            l2_sky_vp = l2_oid_vp == 0
            l2_sky_vp_er1 = cv2.erode(l2_sky_vp.astype(np.uint8), k3, iterations=1) > 0
            l2_ground_vp = l2_oid_vp >= 1

            sky_max_diff_raw = int(diff_0930_maxch[l2_sky_vp].max())
            sky_max_diff_er1 = int(diff_0930_maxch[l2_sky_vp_er1].max())
            sky_nonzero_raw = int((diff_0930_maxch[l2_sky_vp] > 0).sum())
            sky_gt1_raw = int((diff_0930_maxch[l2_sky_vp] > 1).sum())
            worst_sky_idx = np.argwhere(l2_sky_vp)[int(np.argmax(diff_0930_maxch[l2_sky_vp]))]
            wy_s, wx_s = int(worst_sky_idx[0]), int(worst_sky_idx[1])
            ground_mean_diff_0930 = float(diff_0930[l2_ground_vp].mean())

            d0615_signed = rgb_to_lum(img_l2_0615_on) - rgb_to_lum(img_l2_0615_off)
            d1815_signed = rgb_to_lum(img_l2_1815_on) - rgb_to_lum(img_l2_1815_off)
            dawn_ground_diff = float(np.abs(d0615_signed[l2_ground_vp]).mean())
            dusk_ground_diff = float(np.abs(d1815_signed[l2_ground_vp]).mean())
            dawn_vs_dusk_shadow_shift = float(np.abs(d0615_signed[l2_ground_vp] - d1815_signed[l2_ground_vp]).mean())
            corr_dawn_dusk = float(np.corrcoef(d0615_signed[l2_ground_vp], d1815_signed[l2_ground_vp])[0, 1])

            g_b7_live_pass = (
                shd_state_0930["activeChannels"] == 2
                and sky_max_diff_raw <= 1
                and ground_mean_diff_0930 >= 3.0
                and dawn_ground_diff >= 3.0
                and dusk_ground_diff >= 3.0
                and dawn_vs_dusk_shadow_shift >= 2.0
                and corr_dawn_dusk < 0.6
            )
            out["gates"]["B7_live_l2_6frame_shadows"] = {
                "pass": g_b7_live_pass,
                "activeChannels0930": shd_state_0930["activeChannels"],
                "weightsAM0930": shd_state_0930["weightsAM"],
                "weightsPM0930": shd_state_0930["weightsPM"],
                "skyMaxAbsDiffRaw": sky_max_diff_raw,
                "skyMaxAbsDiffEr1": sky_max_diff_er1,
                "skyNonzeroPxRaw": sky_nonzero_raw,
                "skyGt1PxRaw": sky_gt1_raw,
                "worstSkyPixelXY": [wx_s, wy_s],
                "worstSkyRgbOnOff": [
                    [int(v) for v in img_l2_0930_on[wy_s, wx_s]],
                    [int(v) for v in img_l2_0930_off[wy_s, wx_s]],
                ],
                "groundMeanAbsDiff0930": round(ground_mean_diff_0930, 3),
                "dawn0615GroundMeanLumDelta": round(dawn_ground_diff, 3),
                "dusk1815GroundMeanLumDelta": round(dusk_ground_diff, 3),
                "dawnVsDuskShadowMapShift": round(dawn_vs_dusk_shadow_shift, 3),
                "dawnVsDuskShadowSpatialCorr": round(corr_dawn_dusk, 4),
            }
            log(
                f"[{'PASS' if g_b7_live_pass else 'FAIL'}] B7_live_l2_6frame_shadows | ch={shd_state_0930['activeChannels']} skyMax(raw/er1)={sky_max_diff_raw}/{sky_max_diff_er1} (gt1={sky_gt1_raw} worst=[{wx_s},{wy_s}]) gnd0930={ground_mean_diff_0930:.2f} dawn={dawn_ground_diff:.2f} dusk={dusk_ground_diff:.2f} shift={dawn_vs_dusk_shadow_shift:.2f}"
            )

            out["l2_errs"] = errs
            browser.close()
    finally:
        srv.shutdown()
        srv.server_close()

    cache_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(cache_dir / "l2_core_images.npz", **images)
    (cache_dir / "l2_core.json").write_text(json.dumps(out, indent=2, ensure_ascii=False))
    return out


def run_l2_fx_phase(cache_dir: Path) -> Dict[str, Any]:
    log("\n=== PHASE 2A-FX: Live Chromium L2 Legacy Weathers & Events (Gate A4-L2) ===")
    sc_l2, dx_l2, dy_l2 = theoretical_cover_transform()
    core_im = np.load(cache_dir / "l2_core_images.npz")
    img_l2_dusk_enh = core_im["l2_dusk_enh"]

    srv, port = start_static_server(REPO_ROOT)
    url = f"http://127.0.0.1:{port}/exp_concept_proxy/poc_concept_proxy.html?hud=0&hour=13.5"
    images: Dict[str, np.ndarray] = {}
    out: Dict[str, Any] = {}

    try:
        with sync_playwright() as p:
            browser, page, errs = open_qa_page(p, url)
            page.evaluate(
                """() => {
                    const api = window.__proxyExp;
                    api.setCaptureFreeze(true);
                    api.setDiffFreeze(true);
                    api.setParallax(0, 0, true);
                }"""
            )
            wait_hud_collapsed_settled(page)

            # Snow (13.5h)
            img_l2_clear_135 = capture_frame(page, "l2_clear_135")
            page.evaluate("() => window.__proxyExp.setWeather('snow', true)")
            img_l2_snow = capture_frame(page, "l2_snow_135")
            images["l2_snow"] = img_l2_snow
            snow_diff = float(np.abs(img_l2_snow.astype(np.float64) - img_l2_clear_135.astype(np.float64)).mean())
            a4_snow_pass = snow_diff >= 12.0

            # Autumn (15.5h)
            page.evaluate("() => { window.__proxyExp.setWeather('clear', true); window.__proxyExp.setHour(15.5); }")
            img_l2_clear_155 = capture_frame(page, "l2_clear_155")
            page.evaluate("() => window.__proxyExp.setWeather('autumn', true)")
            img_l2_autumn = capture_frame(page, "l2_autumn_155")
            images["l2_autumn"] = img_l2_autumn
            autumn_diff = float(np.abs(img_l2_autumn.astype(np.float64) - img_l2_clear_155.astype(np.float64)).mean())
            a4_autumn_pass = autumn_diff >= 8.0

            # Thunderstorm (17.8h, storm + lightning 1.0 @ 0.56)
            page.evaluate(
                """() => {
                    const api = window.__proxyExp;
                    api.setHour(17.8);
                    api.setWeather('storm', true);
                    api.triggerLightning(1.0, 0.56);
                }"""
            )
            img_l2_storm = capture_frame(page, "l2_storm_lightning")
            images["l2_storm"] = img_l2_storm

            hud_safe_sky = np.zeros((VIEW_H, VIEW_W), dtype=bool)
            hud_safe_sky[:160, :] = True
            hud_safe_sky[:48, :440] = False
            hud_safe_sky[:48, 1160:] = False
            sky_max_y160 = int(img_l2_storm[:160, :, :].max())
            sky_max_nohud_y160 = int(img_l2_storm[hud_safe_sky].max())
            cut_alpha_disk = np.asarray(Image.open(SCENES_EXP / "mid_cutout_alpha.webp").convert("L"))
            cut_alpha_vp = map_scene_to_viewport_nearest(cut_alpha_disk, sc_l2, dx_l2, dy_l2)
            p1_zone = (cut_alpha_vp < 20) & (np.arange(VIEW_H)[:, None] >= 45) & (np.arange(VIEW_H)[:, None] <= 145)
            p1_zone[:, :440] = False
            p1_lums = rgb_to_lum(img_l2_storm)[p1_zone]
            p1_contrast = float(np.percentile(p1_lums, 95) - np.percentile(p1_lums, 10)) if p1_lums.size else 0.0
            p1_dark_px = int((p1_lums < 65.0).sum()) if p1_lums.size else 0
            a4_storm_pass = sky_max_nohud_y160 >= 180 and p1_contrast >= 45.0 and p1_dark_px > 500

            # Raid (17.8h, clear, event='raid', step 60 frames)
            page.evaluate(
                """() => {
                    const api = window.__proxyExp;
                    api.setWeather('clear', true);
                    api.setDiffFreeze(false);
                    api.setEvent('raid', { instant: true });
                    api.stepFrames(60, 0.05);
                }"""
            )
            raid_state = page.evaluate("() => window.__proxyExp.getState()")
            img_l2_raid = capture_frame(page, "l2_raid_smoke")
            images["l2_raid"] = img_l2_raid
            raid_diff = float(np.abs(img_l2_raid.astype(np.float64) - img_l2_dusk_enh.astype(np.float64)).mean())
            a4_raid_pass = raid_diff >= 10.0 and raid_state["smokeCount"] > 0

            # Deep Night (22.6h, clear)
            page.evaluate(
                """() => {
                    const api = window.__proxyExp;
                    api.setEvent('none', { instant: true });
                    api.setHour(22.6);
                }"""
            )
            img_l2_night = capture_frame(page, "l2_deep_night_226")
            images["l2_night"] = img_l2_night
            night_body = img_l2_night[100:, :, :].astype(np.int32)
            warm_bright_px = int(
                (
                    (night_body[..., 0] >= 130)
                    & ((night_body[..., 0] - night_body[..., 2]) >= 45)
                    & (night_body[..., 0] >= night_body[..., 1])
                ).sum()
            )
            a4_night_pass = warm_bright_px > 500

            # Festival (22.2h, event='festival', step 40 frames)
            page.evaluate("() => window.__proxyExp.setHour(22.2)")
            img_l2_night_222 = capture_frame(page, "l2_night_222")
            page.evaluate(
                """() => {
                    const api = window.__proxyExp;
                    api.setEvent('festival', { instant: true });
                    api.stepFrames(40, 0.05);
                }"""
            )
            fest_state = page.evaluate("() => window.__proxyExp.getState()")
            img_l2_fest = capture_frame(page, "l2_festival_lanterns")
            images["l2_festival"] = img_l2_fest
            fest_sky_diff = float(
                np.abs(img_l2_fest[50:220, :, :].astype(np.float64) - img_l2_night_222[50:220, :, :].astype(np.float64)).mean()
            )
            a4_fest_pass = fest_state["lanternCount"] > 0 and fest_sky_diff > 0.2

            out["a4_l2"] = {
                "storm": {
                    "pass": a4_storm_pass,
                    "skyMaxY160": sky_max_y160,
                    "skyMaxNoHudY160": sky_max_nohud_y160,
                    "plane1Contrast": round(p1_contrast, 2),
                    "plane1DarkSilhouettePx": p1_dark_px,
                },
                "snow": {"pass": a4_snow_pass, "meanAbsDiffVsClear": round(snow_diff, 3)},
                "autumn": {"pass": a4_autumn_pass, "meanAbsDiffVsClear": round(autumn_diff, 3)},
                "deepNight": {"pass": a4_night_pass, "warmBrightPx": warm_bright_px},
                "raid": {
                    "pass": a4_raid_pass,
                    "meanAbsDiffVsClear": round(raid_diff, 3),
                    "smokeCount": raid_state["smokeCount"],
                },
                "festival": {
                    "pass": a4_fest_pass,
                    "lanternCount": fest_state["lanternCount"],
                    "skyDiff": round(fest_sky_diff, 3),
                },
            }
            out["l2_fx_errs"] = errs
            log(
                f"A4_L2: storm={a4_storm_pass}({sky_max_nohud_y160}) snow={a4_snow_pass}({snow_diff:.1f}) aut={a4_autumn_pass}({autumn_diff:.1f}) night={a4_night_pass}({warm_bright_px}px) raid={a4_raid_pass}({raid_diff:.1f},smoke={raid_state['smokeCount']}) fest={a4_fest_pass}({fest_state['lanternCount']})"
            )
            browser.close()
    finally:
        srv.shutdown()
        srv.server_close()

    # Merge l2_core + l2_fx cleanly into l2.json and l2_images.npz
    l2_core = json.loads((cache_dir / "l2_core.json").read_text())
    merged_errs = {
        k: l2_core["l2_errs"][k] + out["l2_fx_errs"][k]
        for k in ("consoleErrors", "pageErrors", "httpErrors", "requestFailed")
    }
    l2_merged = {**l2_core, "a4_l2": out["a4_l2"], "l2_errs": merged_errs}
    merged_imgs = {k: core_im[k] for k in core_im.files}
    merged_imgs.update(images)
    np.savez_compressed(cache_dir / "l2_images.npz", **merged_imgs)
    (cache_dir / "l2.json").write_text(json.dumps(l2_merged, indent=2, ensure_ascii=False))
    return l2_merged


def run_l3_phase(cache_dir: Path) -> Dict[str, Any]:
    log("\n=== PHASE 2B: Live Chromium L3 Audit (Gates A4-L3, B10, B11) ===")
    k3 = np.ones((3, 3), dtype=np.uint8)
    l3_oid = np.asarray(Image.open(ASSETS_L3 / "l3_object_id.png"))
    if l3_oid.ndim == 3:
        l3_oid = l3_oid[..., 0]
    w3d_rgb = np.asarray(Image.open(ASSETS_L3 / "l3_water_mask_3d.webp").convert("RGB"))
    wold_rgb = np.asarray(Image.open(SCENES_L3_CLEAN / "water_mask.webp").convert("RGB"))
    l3_occ_3d = np.asarray(Image.open(ASSETS_L3 / "l3_occluder_3d.webp").convert("RGB"))

    srv, port = start_static_server(REPO_ROOT)
    # Boot directly into L3 + hud=0 cleanly (zero wasted L2 renders, tests real L3 webgl2 init!)
    url = f"http://127.0.0.1:{port}/exp_concept_proxy/poc_concept_proxy.html?layer=l3&hud=0"
    images: Dict[str, np.ndarray] = {}
    out: Dict[str, Any] = {"gates": {}}

    try:
        with sync_playwright() as p:
            browser, page, errs = open_qa_page(p, url)
            page.wait_for_timeout(300)
            l3_live_raf = page.evaluate("() => window.__qaHooks.getRafStats()")
            page.evaluate(
                """() => {
                    const api = window.__proxyExp;
                    api.setCaptureFreeze(true);
                    api.setDiffFreeze(true);
                    api.setParallax(0, 0, true);
                    api.setAnimPhase(0.0);
                    api.setSimTime(4.0);
                }"""
            )
            wait_hud_collapsed_settled(page)

            lantern_st_0 = page.evaluate("() => window.__proxyExp.getLanternState()")
            l3_state_check = page.evaluate("() => window.__proxyExp.getState()")
            l3_audit_t4 = page.evaluate("() => window.__proxyExp.getL3ActorAudit()")
            img_l3_phase0 = capture_frame(page, "l3_dusk_ph0_t4")
            images["l3_rigid_0"] = img_l3_phase0

            # Exact empirical viewport transform from L3 actor audit
            sc_l3, dx_l3, dy_l3 = theoretical_cover_transform()
            if len(l3_audit_t4) >= 2:
                a0, a1 = l3_audit_t4[0], l3_audit_t4[-1]
                if abs(a1["sceneX"] - a0["sceneX"]) > 10:
                    sc_emp = (a1["screenX"] - a0["screenX"]) / (a1["sceneX"] - a0["sceneX"])
                    dx_emp = a0["screenX"] - a0["sceneX"] * sc_emp
                    dy_emp = a0["screenY"] - a0["sceneY"] * sc_emp
                    sc_l3, dx_l3, dy_l3 = sc_emp, dx_emp, dy_emp

            l3_oid_vp = map_scene_to_viewport_nearest(l3_oid, sc_l3, dx_l3, dy_l3)
            w3d_vp = map_scene_to_viewport_nearest(w3d_rgb[..., 0], sc_l3, dx_l3, dy_l3)
            wold_vp = map_scene_to_viewport_nearest(wold_rgb[..., 0], sc_l3, dx_l3, dy_l3)
            fg_dock_vp_er1 = cv2.erode((l3_oid_vp == 5).astype(np.uint8), k3, iterations=1) > 0
            bridge_vp_er1 = cv2.erode(np.isin(l3_oid_vp, [3, 4]).astype(np.uint8), k3, iterations=1) > 0
            dist_to_water_vp = cv2.distanceTransform((l3_oid_vp != 2).astype(np.uint8), cv2.DIST_C, 3)

            # Lantern phase = pi/2
            page.evaluate("() => window.__proxyExp.setAnimPhase(Math.PI / 2)")
            lantern_st_pi2 = page.evaluate("() => window.__proxyExp.getLanternState()")
            img_l3_phase_pi2 = capture_frame(page, "l3_dusk_ph_pi2_t4")

            piv_sx, piv_sy = lantern_st_0["pivotScenePx"]
            piv_vx = int(round(piv_sx * sc_l3 + dx_l3))
            piv_vy = int(round(piv_sy * sc_l3 + dy_l3))
            lx0, lx1 = max(0, piv_vx - 32), min(VIEW_W, piv_vx + 32)
            ly0, ly1 = max(0, piv_vy - 6), min(VIEW_H, piv_vy + 68)
            crop_lan_0 = img_l3_phase0[ly0:ly1, lx0:lx1]
            crop_lan_pi2 = img_l3_phase_pi2[ly0:ly1, lx0:lx1]
            lantern_crop_diff = float(np.abs(crop_lan_pi2.astype(np.float64) - crop_lan_0.astype(np.float64)).mean())
            images["l3_lantern_0"] = crop_lan_0
            images["l3_lantern_pi2"] = crop_lan_pi2

            a4_lantern_pass = (
                lantern_st_0["swingAmpRad"] > 0.05
                and abs(lantern_st_pi2["rotRad"] - lantern_st_0["rotRad"]) > 0.05
                and lantern_crop_diff > 3.0
            )
            dock_porter_routes = [a["route"] for a in l3_audit_t4 if a["route"] in ("dockMain", "dockUpper")]
            a4_porters_pass = l3_state_check["l3DockPorterCount"] >= 2 and len(dock_porter_routes) >= 2
            out["a4_l3"] = {
                "l3HangingLantern": {
                    "pass": a4_lantern_pass,
                    "swingAmpRad": round(lantern_st_0["swingAmpRad"], 5),
                    "rotRadPhase0": round(lantern_st_0["rotRad"], 5),
                    "rotRadPhasePi2": round(lantern_st_pi2["rotRad"], 5),
                    "lanternCropMeanAbsDiff": round(lantern_crop_diff, 3),
                    "cropRect": [lx0, ly0, lx1, ly1],
                },
                "l3DockPorters": {
                    "pass": a4_porters_pass,
                    "l3DockPorterCount": l3_state_check["l3DockPorterCount"],
                    "routesPresent": dock_porter_routes,
                },
            }
            log(
                f"A4_L3: lantern={a4_lantern_pass}(amp={lantern_st_0['swingAmpRad']:.4f},diff={lantern_crop_diff:.2f}) porters={a4_porters_pass}({l3_state_check['l3DockPorterCount']})"
            )

            # 10x Rigidity opposite phase = PI
            page.evaluate("() => window.__proxyExp.setAnimPhase(Math.PI)")
            images["l3_rigid_pi"] = capture_frame(page, "l3_dusk_ph_pi_t4")

            # Gate B10: M3 Water Reflection (Dusk, Deep Night, Storm Lightning)
            page.evaluate("() => window.__proxyExp.setAnimPhase(0.4)")
            reflect_stats_check = page.evaluate("() => window.__proxyExp.getReflectStats()")
            images["l3_m3_dusk_on"] = capture_frame(page, "l3_m3_dusk_on")

            page.evaluate("() => window.__proxyExp.setProxyFlag('m3WaterRefl', false)")
            images["l3_m3_dusk_off"] = capture_frame(page, "l3_m3_dusk_off")

            page.evaluate("() => window.__proxyExp.setHour(22.6)")
            images["l3_m3_night_off"] = capture_frame(page, "l3_m3_night_off")

            page.evaluate("() => window.__proxyExp.setProxyFlag('m3WaterRefl', true)")
            images["l3_m3_night_on"] = capture_frame(page, "l3_m3_night_on")

            # Gate B11.4: L3 Night Rain (22.4h, rain)
            page.evaluate("() => { window.__proxyExp.setHour(22.4); window.__proxyExp.setWeather('rain', true); }")
            aud_nr = page.evaluate("() => window.__proxyExp.getL3ActorAudit()")
            images["l3_night_rain"] = capture_frame(page, "l3_night_rain_224")

            # Storm No-Bolt -> Storm + Bolt (M3 ON) -> Storm + Bolt (M3 OFF)
            page.evaluate("() => { window.__proxyExp.setHour(17.8); window.__proxyExp.setWeather('storm', true); }")
            images["l3_storm_nobolt"] = capture_frame(page, "l3_storm_nobolt")

            page.evaluate("() => window.__proxyExp.triggerLightning(1.0, 0.45)")
            img_l3_storm_on = capture_frame(page, "l3_m3_storm_on_bolt")
            images["l3_m3_storm_on"] = img_l3_storm_on
            images["l3_storm_bolt"] = img_l3_storm_on

            page.evaluate("() => window.__proxyExp.setProxyFlag('m3WaterRefl', false)")
            images["l3_m3_storm_off"] = capture_frame(page, "l3_m3_storm_off_bolt")

            # farQuay t=12.0s Enhanced & Original screenshots
            page.evaluate(
                """() => {
                    const api = window.__proxyExp;
                    api.setProxyFlag('m3WaterRefl', true);
                    api.setWeather('clear', true);
                    api.setSimTime(12.0);
                }"""
            )
            audit_at_12 = page.evaluate("() => window.__proxyExp.getL3ActorAudit()")
            images["l3_t12_enh"] = capture_frame(page, "l3_t12_enh_farquay")

            page.evaluate("() => { window.__proxyExp.setProxyMode('original'); window.__proxyExp.setSimTime(12.0); }")
            images["l3_t12_orig"] = capture_frame(page, "l3_t12_orig_farquay")

            # L3 Festival sky-lantern Z-order check (22.2h)
            page.evaluate("() => { window.__proxyExp.setProxyMode('enhanced'); window.__proxyExp.setHour(22.2); }")
            img_l3_fest_off = capture_frame(page, "l3_fest_222_off")
            page.evaluate(
                """() => {
                    const api = window.__proxyExp;
                    api.setDiffFreeze(false);
                    api.setEvent('festival', { instant: true });
                    api.stepFrames(40, 0.05);
                }"""
            )
            img_l3_fest_on = capture_frame(page, "l3_fest_222_on")

            # Pure Coordinate Sweeps (AFTER all screenshots — zero GPU flush stall!)
            log("\n--- Pure Coordinate Sweeps (Paths 3D + farQuay 61-Frame Orig & Enh) ---")
            page.evaluate(
                """() => {
                    const api = window.__proxyExp;
                    api.setEvent('none', { instant: true });
                    api.setDiffFreeze(true);
                    api.setResMode('sd756');
                    api.setProxyMode('enhanced');
                    api.setProxyFlag('m3WaterRefl', false);
                }"""
            )
            aud_nr_plus = page.evaluate(
                "() => { window.__proxyExp.setSimTime(4.05); return window.__proxyExp.getL3ActorAudit(); }"
            )

            sample_ts = [0, 4, 8, 12, 16, 20, 24, 28]
            min_phys_h, max_phys_h, min_bridge_vis = 999.0, -999.0, 999.0
            bridge_counts, height_violations, bridge_vis_violations, non3d_violations = [], [], [], []
            for t_s in sample_ts:
                aud = page.evaluate(
                    "(t) => { window.__proxyExp.setSimTime(t); return window.__proxyExp.getL3ActorAudit(); }",
                    t_s,
                )
                b_list = [a for a in aud if a["route"] == "bridge"]
                bridge_counts.append(len(b_list))
                for a in aud:
                    if not a.get("using3dPath"):
                        non3d_violations.append({"t": t_s, "route": a["route"]})
                    ph = a.get("physHeightM")
                    if ph is None or not (1.60 <= ph <= 1.85):
                        height_violations.append({"t": t_s, "route": a["route"], "physHeightM": ph})
                    else:
                        min_phys_h = min(min_phys_h, ph)
                        max_phys_h = max(max_phys_h, ph)
                    if a["route"] == "bridge":
                        vf = a.get("parapetVisibleFrac")
                        if vf is None or vf < 0.35:
                            bridge_vis_violations.append({"t": t_s, "idx": a["index"], "parapetVisibleFrac": vf})
                        else:
                            min_bridge_vis = min(min_bridge_vis, vf)

            b11_paths_pass = (
                len(height_violations) == 0
                and len(bridge_vis_violations) == 0
                and len(non3d_violations) == 0
                and all(c == 4 for c in bridge_counts)
                and 1.60 <= min_phys_h
                and max_phys_h <= 1.85
                and min_bridge_vis >= 0.35
            )

            xs_grid = np.arange(SCENE_W)[None, :]
            ys_grid = np.arange(SCENE_H)[:, None]
            barrel_mask_prompt = (l3_oid == 7) & (
                ((xs_grid >= 1150) & (xs_grid <= 1226) & (ys_grid >= 320) & (ys_grid <= 380))
                | ((xs_grid >= 1265) & (ys_grid >= 355) & (ys_grid <= 388))
            )
            occ_g_mask = l3_occ_3d[..., 1] > 127

            def sweep_far_quay(use_3d_paths: bool) -> Dict[str, Any]:
                page.evaluate("(v) => window.__proxyExp.setProxyFlag('proxyIdAndPaths', v)", use_3d_paths)
                aud_list = page.evaluate(
                    """() => {
                        const out = [];
                        for (let k = 0; k <= 60; k++) {
                            const t = k * 0.5;
                            window.__proxyExp.setSimTime(t);
                            const fq = window.__proxyExp.getL3ActorAudit().find(a => a.route === 'farQuay');
                            out.push({ t, ...fq });
                        }
                        return out;
                    }"""
                )
                max_body_ov, max_foot_ov, max_occg_ov = 0, 0, 0
                worst_t, t12_info = None, None
                for fq in aud_list:
                    t_val = fq["t"]
                    cx, cy, h_w = fq["sceneX"], fq["sceneY"], fq["visibleHeightPx"]
                    hw = h_w * 0.22
                    wx0 = max(0, int(round(cx - hw)))
                    wx1 = min(SCENE_W, int(round(cx + hw)))
                    wy_top = max(0, int(round(cy - h_w)))
                    wy_bot = min(SCENE_H, int(round(cy)))
                    wy_foot0 = max(0, int(round(cy - 0.28 * h_w)))
                    body_ov = int(barrel_mask_prompt[wy_top:wy_bot, wx0:wx1].sum())
                    foot_ov = int(barrel_mask_prompt[wy_foot0:wy_bot, wx0:wx1].sum())
                    occg_ov = int(occ_g_mask[wy_top:wy_bot, wx0:wx1].sum())
                    if body_ov > max_body_ov:
                        max_body_ov = body_ov
                        worst_t = t_val
                    max_foot_ov = max(max_foot_ov, foot_ov)
                    max_occg_ov = max(max_occg_ov, occg_ov)
                    if abs(t_val - 12.0) < 1e-6:
                        t12_info = {
                            "sceneX": round(cx, 2),
                            "sceneY": round(cy, 2),
                            "visibleHeightPx": round(h_w, 2),
                            "bbox": [wx0, wy_top, wx1, wy_bot],
                            "bodyBarrelOverlapPx": body_ov,
                            "footBarrelOverlapPx": foot_ov,
                            "occGOverlapPx": occg_ov,
                        }
                return {
                    "maxBodyBarrelOverlapPx": max_body_ov,
                    "maxFootBarrelOverlapPx": max_foot_ov,
                    "maxOccGOverlapPx": max_occg_ov,
                    "worstTimestamp": worst_t,
                    "atT12": t12_info,
                }

            fq_enh_sweep = sweep_far_quay(True)
            fq_orig_sweep = sweep_far_quay(False)

            out["l3_errs"] = errs
            out["l3_live_raf"] = l3_live_raf
            browser.close()
    finally:
        srv.shutdown()
        srv.server_close()

    # Compute strict B10 & B11 metrics!
    def audit_leak_region(on_img: np.ndarray, off_img: np.ndarray, mask: np.ndarray) -> Dict[str, Any]:
        d_ch = np.abs(on_img.astype(np.int32) - off_img.astype(np.int32))
        d_maxch = d_ch.max(axis=-1)
        vals = d_maxch[mask]
        max_v = int(vals.max()) if vals.size else 0
        mean_v = float(d_ch[mask].mean()) if vals.size else 0.0
        nz = int((vals > 0).sum())
        gt2 = int((vals > 2).sum())
        nz_wold = int(((d_maxch > 0) & mask & (wold_vp > 0)).sum())
        nz_not_wold = int(((d_maxch > 0) & mask & (wold_vp == 0)).sum())
        nz_near12 = int(((d_maxch > 0) & mask & (dist_to_water_vp <= 12)).sum())
        worst_info = None
        if max_v > 0:
            coords = np.argwhere(mask)
            wi = int(np.argmax(vals))
            wy, wx = int(coords[wi, 0]), int(coords[wi, 1])
            worst_info = {
                "vpXY": [wx, wy],
                "sceneXY": [round((wx + 0.5 - dx_l3) / sc_l3, 1), round((wy + 0.5 - dy_l3) / sc_l3, 1)],
                "rgbOn": [int(v) for v in on_img[wy, wx]],
                "rgbOff": [int(v) for v in off_img[wy, wx]],
                "woldVal": int(wold_vp[wy, wx]),
                "w3dVal": int(w3d_vp[wy, wx]),
                "distToWaterPx": int(dist_to_water_vp[wy, wx]),
            }
        return {
            "maxAbsDiff": max_v,
            "meanAbsDiff": round(mean_v, 4),
            "p99AbsDiff": round(float(np.percentile(vals, 99)), 2) if vals.size else 0.0,
            "nonzeroPx": nz,
            "gt2Px": gt2,
            "nonzeroCoincideLegacyWaterMask": nz_wold,
            "nonzeroOutsideLegacyWaterMask": nz_not_wold,
            "nonzeroWithin12pxOfWater": nz_near12,
            "worstPixel": worst_info,
            "pass": max_v == 0,
        }

    def audit_water_gain(
        on_img: np.ndarray, off_img: np.ndarray, vis_m: np.ndarray, raw_m: np.ndarray, min_wdiff: float
    ) -> Dict[str, Any]:
        d_ch = np.abs(on_img.astype(np.float64) - off_img.astype(np.float64))
        d_mean_px = d_ch.mean(axis=-1)
        d_max_px = d_ch.max(axis=-1)
        vis_mean = float(d_ch[vis_m].mean())
        vis_area_mean3 = float((d_mean_px[vis_m] >= 3.0).mean() * 100.0)
        vis_area_max3 = float((d_max_px[vis_m] >= 3.0).mean() * 100.0)
        raw_mean = float(d_ch[raw_m].mean())
        raw_area_mean3 = float((d_mean_px[raw_m] >= 3.0).mean() * 100.0)
        return {
            "waterMeanAbsDiff": round(vis_mean, 3),
            "effectiveAreaPct_meanChGe3": round(vis_area_mean3, 2),
            "effectiveAreaPct_maxChGe3": round(vis_area_max3, 2),
            "rawOid2MeanAbsDiff": round(raw_mean, 3),
            "rawOid2EffectiveAreaPct": round(raw_area_mean3, 2),
            "waterOnLumP99": round(float(np.percentile(rgb_to_lum(on_img)[vis_m], 99)), 2),
            "waterOnMaxChP99": round(float(np.percentile(on_img.max(axis=-1)[vis_m], 99)), 2),
            "pass": vis_mean >= min_wdiff and vis_area_mean3 >= 55.0,
        }

    m3_results: Dict[str, Any] = {}
    for cname, wth, min_wdiff in [("dusk", "clear", 8.0), ("night", "clear", 10.0), ("storm", "storm", 14.0)]:
        img_on = images[f"l3_m3_{cname}_on"]
        img_off = images[f"l3_m3_{cname}_off"]
        ship_vp, dock_occ_vp = build_l3_ship_and_dock_occ_masks_vp(
            sc_l3, dx_l3, dy_l3, anim_phase=0.4, eff_storm=(1.0 if wth == "storm" else 0.0)
        )
        raw_water_vp = l3_oid_vp == 2
        vis_water_vp = raw_water_vp & (~ship_vp) & (~dock_occ_vp)
        dock_leak = audit_leak_region(img_on, img_off, fg_dock_vp_er1)
        bridge_leak = audit_leak_region(img_on, img_off, bridge_vp_er1)
        w_gain = audit_water_gain(img_on, img_off, vis_water_vp, raw_water_vp, min_wdiff)

        extra_night_ok = True
        if cname == "night":
            open_bay = vis_water_vp & (np.arange(VIEW_H)[:, None] >= int(round(0.46 * SCENE_H * sc_l3 + dy_l3)))
            bay_lum_p99 = float(np.percentile(rgb_to_lum(img_on)[open_bay], 99))
            bay_maxch_p99 = float(np.percentile(img_on.max(axis=-1)[open_bay], 99))
            w_gain["nightBayLumP99"] = round(bay_lum_p99, 2)
            w_gain["nightBayMaxChP99"] = round(bay_maxch_p99, 2)
            extra_night_ok = (bay_lum_p99 <= 210.0) and (bay_maxch_p99 <= 210.0)
            w_gain["nightBayP99Pass"] = extra_night_ok

        m3_results[cname] = {
            "fgDockLeak1pxEr": dock_leak,
            "bridgeLeak1pxEr": bridge_leak,
            "waterGain": w_gain,
            "pass": dock_leak["pass"] and bridge_leak["pass"] and w_gain["pass"] and extra_night_ok,
        }
        log(
            f"  M3 [{cname:5s}]: waterDiff={w_gain['waterMeanAbsDiff']:.2f} effArea={w_gain['effectiveAreaPct_meanChGe3']:.1f}% | dockLeakMax={dock_leak['maxAbsDiff']}(nz={dock_leak['nonzeroPx']},wold={dock_leak['nonzeroCoincideLegacyWaterMask']}) bridgeLeakMax={bridge_leak['maxAbsDiff']}(nz={bridge_leak['nonzeroPx']},wold={bridge_leak['nonzeroCoincideLegacyWaterMask']})"
        )

    ship_vp_st, _ = build_l3_ship_and_dock_occ_masks_vp(sc_l3, dx_l3, dy_l3, anim_phase=0.4, eff_storm=1.0)
    l3_sky_notch = (
        (l3_oid_vp == 0)
        & (np.arange(VIEW_H)[:, None] < int(round(0.24 * SCENE_H * sc_l3 + dy_l3)))
        & ~((np.arange(VIEW_H)[:, None] < 48) & (np.arange(VIEW_W)[None, :] < 440))
    )
    bolt_delta = np.abs(
        images["l3_storm_bolt"].astype(np.int32) - images["l3_storm_nobolt"].astype(np.int32)
    ).max(axis=-1)
    sky_notch_max = int(images["l3_storm_bolt"][l3_sky_notch].max()) if l3_sky_notch.any() else 0
    sky_notch_delta_max = int(bolt_delta[l3_sky_notch].max()) if l3_sky_notch.any() else 0
    bridge_opaque = np.isin(l3_oid_vp, [3, 4])
    bolt_band_vp = np.arange(VIEW_H)[:, None] < int(round(205 * sc_l3 + dy_l3))
    # Actual white/cyan lightning bolt streak penetration (in bolt sky band y_scene<205 OR bright bolt core >220 anywhere!)
    bridge_bolt_pen_px = int(
        (
            (((images["l3_storm_bolt"].max(axis=-1) > 190) & (bolt_delta > 90) & bolt_band_vp)
             | ((images["l3_storm_bolt"].max(axis=-1) > 220) & (bolt_delta > 110)))
            & bridge_opaque
        ).sum()
    )
    ship_bolt_pen_px = int(
        (
            (((images["l3_storm_bolt"].max(axis=-1) > 190) & (bolt_delta > 90) & bolt_band_vp)
             | ((images["l3_storm_bolt"].max(axis=-1) > 220) & (bolt_delta > 110)))
            & ship_vp_st
        ).sum()
    )
    bridge_flash_max_delta = int(bolt_delta[bridge_opaque].max())
    ship_flash_max_delta = int(bolt_delta[ship_vp_st].max())
    l3_fest_sky_max_diff = (
        int(np.abs(img_l3_fest_on.astype(np.int32) - img_l3_fest_off.astype(np.int32)).max(axis=-1)[l3_sky_notch].max())
        if l3_sky_notch.any()
        else 0
    )
    l3_fest_bridge_gt60 = int(
        (np.abs(img_l3_fest_on.astype(np.int32) - img_l3_fest_off.astype(np.int32)).max(axis=-1)[bridge_opaque] > 60).sum()
    )
    zorder_pass = (
        sky_notch_max >= 180
        and sky_notch_delta_max >= 80
        and bridge_bolt_pen_px == 0
        and ship_bolt_pen_px == 0
    )
    g_b10_pass = (
        bool(reflect_stats_check and reflect_stats_check["enabled"] and reflect_stats_check["using3dWaterMask"])
        and all(r["pass"] for r in m3_results.values())
        and zorder_pass
    )
    out["gates"]["B10_l3_m3_water_reflection_and_zorder"] = {
        "pass": g_b10_pass,
        "reflectStats": reflect_stats_check,
        "viewportTransform": {"sc": round(sc_l3, 6), "dispX": round(dx_l3, 3), "dispY": round(dy_l3, 3)},
        "conditions": m3_results,
        "lightningAndLanternZOrder": {
            "pass": zorder_pass,
            "skyNotchMaxBright": sky_notch_max,
            "skyNotchFlashDeltaMax": sky_notch_delta_max,
            "bridgeBoltPenetrationPx": bridge_bolt_pen_px,
            "shipBoltPenetrationPx": ship_bolt_pen_px,
            "bridgeAmbientFlashMaxDelta": bridge_flash_max_delta,
            "shipAmbientFlashMaxDelta": ship_flash_max_delta,
            "l3FestivalSkyNotchMaxDiff": l3_fest_sky_max_diff,
            "l3FestivalBridgeGt60Px": l3_fest_bridge_gt60,
        },
    }
    log(
        f"[{'PASS' if g_b10_pass else 'FAIL'}] B10_l3_m3_water_reflection_and_zorder | zorder={zorder_pass} skyMax={sky_notch_max} brPen={bridge_bolt_pen_px} shPen={ship_bolt_pen_px}"
    )

    # Gate B11 computations
    b11_farquay_pass = (
        fq_enh_sweep["maxBodyBarrelOverlapPx"] == 0
        and fq_enh_sweep["maxFootBarrelOverlapPx"] == 0
        and fq_enh_sweep["maxOccGOverlapPx"] == 0
    )

    pm_all = json.loads((PROPS_DIR / "props_meta.json").read_text())
    dyn_mask = np.zeros((VIEW_H, VIEW_W), dtype=bool)
    # Exclude live DOM overlays (#topLeftBar with live #fpsBadge, #btnExitL3Float, #hudToggleBtn)
    dyn_mask[:84, :445] = True
    dyn_mask[:48, 1160:] = True
    dyn_mask |= cv2.dilate((l3_oid_vp == 2).astype(np.uint8), np.ones((25, 25), np.uint8)) > 0
    sx0, sy0, sw_s, sh_s = pm_all["ship"]["sceneRect"]
    vx0_s = max(0, int(math.floor(sx0 * sc_l3 + dx_l3)) - 22)
    vy0_s = max(0, int(math.floor(sy0 * sc_l3 + dy_l3)) - 22)
    vx1_s = min(VIEW_W, int(math.ceil((sx0 + sw_s) * sc_l3 + dx_l3)) + 22)
    vy1_s = min(VIEW_H, int(math.ceil((sy0 + sh_s) * sc_l3 + dy_l3)) + 22)
    dyn_mask[vy0_s:vy1_s, vx0_s:vx1_s] = True
    vx_g, vy_g = np.meshgrid(np.arange(VIEW_W, dtype=np.float64), np.arange(VIEW_H, dtype=np.float64))
    su_g = ((vx_g + 0.5 - dx_l3) / sc_l3) / SCENE_W
    sv_g = ((vy_g + 0.5 - dy_l3) / sc_l3) / SCENE_H
    l_dist = np.hypot((su_g - 0.278) * 1.777, sv_g - 0.518)
    dyn_mask |= l_dist <= 0.39
    for a in l3_audit_t4:
        ax_c, ay_c, ah_v = a["screenX"], a["screenY"], a["visibleHeightPx"] * sc_l3
        aw_v = ah_v * 0.55
        dyn_mask[
            max(0, int(ay_c - ah_v - 10)) : min(VIEW_H, int(ay_c + 12)),
            max(0, int(ax_c - aw_v - 10)) : min(VIEW_W, int(ax_c + aw_v + 10)),
        ] = True

    static_bg_mask = ~dyn_mask
    rigid_diff = np.abs(images["l3_rigid_pi"].astype(np.int32) - images["l3_rigid_0"].astype(np.int32))
    static_bg_mean = float(rigid_diff[static_bg_mask].mean())
    static_bg_max = int(rigid_diff[static_bg_mask].max())
    static_bg_px = int(static_bg_mask.sum())
    b11_rigid_pass = static_bg_mean == 0.0 and static_bg_max == 0

    dp_meta = json.loads((ACTORS_DIR / "l3_dock_porters_8f.json").read_text())
    dp_atlas = np.asarray(Image.open(ACTORS_DIR / dp_meta["image"]).convert("RGBA"))
    dp_fw, dp_fh = dp_meta["frameWidth"], dp_meta["frameHeight"]
    dp_ax = dp_meta["anchor"][0] / dp_fw
    dp_ay = dp_meta["anchor"][1] / dp_fh

    img_l3_nr = images["l3_night_rain"]
    lum_nr = rgb_to_lum(img_l3_nr)
    porter_metrics: Dict[str, Any] = {}
    for rkey, row_idx in [("dockMain", 0), ("dockUpper", 1)]:
        a_now = [a for a in aud_nr if a["route"] == rkey][0]
        a_nxt = [a for a in aud_nr_plus if a["route"] == rkey][0]
        du = a_nxt["u"] - a_now["u"]
        flip_x = 1.0 if du >= 0 else -1.0
        if abs(du) < 1e-7:
            flip_x = 1.0 if rkey == "dockMain" else -1.0
        f_idx = int(a_now["frameIdx"])
        cell_a = dp_atlas[
            row_idx * dp_fh : (row_idx + 1) * dp_fh,
            f_idx * dp_fw : (f_idx + 1) * dp_fw,
            3,
        ]
        if flip_x < 0:
            cell_a = np.fliplr(cell_a)

        char_h_frac = dp_meta["variants"][row_idx]["charHeightPx"] / dp_fh
        quad_sc_px = a_now["visibleHeightPx"] / char_h_frac
        quad_vp_px = quad_sc_px * sc_l3
        x0_i = int(round(a_now["screenX"] - quad_vp_px * dp_ax))
        y0_i = int(round(a_now["screenY"] - quad_vp_px * dp_ay))
        w_vp = max(4, int(round(quad_vp_px)))
        h_vp = max(4, int(round(quad_vp_px)))
        cell_resized = cv2.resize(cell_a, (w_vp, h_vp), interpolation=cv2.INTER_LINEAR)

        # Mode 4 dock porters render with clipMask = 1.0 (unclipped on open wooden dock)
        body_mask = np.zeros((VIEW_H, VIEW_W), dtype=bool)
        sx0_c, sy0_c = max(0, -x0_i), max(0, -y0_i)
        dx0_c, dy0_c = max(0, x0_i), max(0, y0_i)
        cw = min(w_vp - sx0_c, VIEW_W - dx0_c)
        ch = min(h_vp - sy0_c, VIEW_H - dy0_c)
        body_mask[dy0_c : dy0_c + ch, dx0_c : dx0_c + cw] = (
            cell_resized[sy0_c : sy0_c + ch, sx0_c : sx0_c + cw] > 180
        )

        full_sil = np.zeros((VIEW_H, VIEW_W), dtype=np.uint8)
        full_sil[dy0_c : dy0_c + ch, dx0_c : dx0_c + cw] = (
            cell_resized[sy0_c : sy0_c + ch, sx0_c : sx0_c + cw] > 20
        ).astype(np.uint8)
        dil_in = cv2.dilate(full_sil, np.ones((15, 15), np.uint8)) > 0
        dil_out = cv2.dilate(full_sil, np.ones((55, 55), np.uint8)) > 0
        ring_mask = dil_out & (~dil_in) & (l3_oid_vp == 5)

        p_lum = float(lum_nr[body_mask].mean())
        r_lum = float(lum_nr[ring_mask].mean())
        rel_pct = (p_lum - r_lum) / max(r_lum, 1e-6) * 100.0

        ys_b, xs_b = np.where(body_mask)
        mid_x = float(np.median(xs_b))
        left_m = body_mask & (np.arange(VIEW_W)[None, :] < mid_x)
        right_m = body_mask & (np.arange(VIEW_W)[None, :] >= mid_x)
        left_lum = float(lum_nr[left_m].mean())
        right_lum = float(lum_nr[right_m].mean())
        lr_contrast_pct = (left_lum - right_lum) / max(right_lum, 1e-6) * 100.0
        left_r = float(img_l3_nr[..., 0][left_m].mean())
        right_r = float(img_l3_nr[..., 0][right_m].mean())
        lr_red_pct = (left_r - right_r) / max(right_r, 1e-6) * 100.0
        mean_r = float(img_l3_nr[..., 0][body_mask].mean())
        mean_b = float(img_l3_nr[..., 2][body_mask].mean())

        porter_metrics[rkey] = {
            "screenXY": [round(a_now["screenX"], 1), round(a_now["screenY"], 1)],
            "visibleHeightPx": round(a_now["visibleHeightPx"], 1),
            "frameIdx": f_idx,
            "flipX": flip_x,
            "bodyPx": int(body_mask.sum()),
            "ringPx": int(ring_mask.sum()),
            "porterMeanLum": round(p_lum, 3),
            "ringMeanLum": round(r_lum, 3),
            "relDiffPct": round(rel_pct, 2),
            "inRangePass": (-18.0 <= rel_pct <= 15.0),
            "leftHalfLum": round(left_lum, 3),
            "rightHalfLum": round(right_lum, 3),
            "leftVsRightLumPct": round(lr_contrast_pct, 2),
            "leftVsRightRedPct": round(lr_red_pct, 2),
            "bodyMeanR": round(mean_r, 2),
            "bodyMeanB": round(mean_b, 2),
            "bodyRDivB": round(mean_r / max(mean_b, 1e-6), 4),
            "bboxVp": [dx0_c, dy0_c, dx0_c + cw, dy0_c + ch],
        }

    dm_lum = porter_metrics["dockMain"]["porterMeanLum"]
    du_lum = porter_metrics["dockUpper"]["porterMeanLum"]
    dm_vs_du_lum_pct = (dm_lum - du_lum) / max(du_lum, 1e-6) * 100.0
    dm_vs_du_warm_pct = (
        (porter_metrics["dockMain"]["bodyRDivB"] - porter_metrics["dockUpper"]["bodyRDivB"])
        / max(porter_metrics["dockUpper"]["bodyRDivB"], 1e-6)
        * 100.0
    )
    dock_lr_ok = (
        porter_metrics["dockMain"]["leftVsRightLumPct"] >= 10.0
        or dm_vs_du_lum_pct >= 10.0
        or dm_vs_du_warm_pct >= 10.0
    )
    b11_nr_pass = (
        porter_metrics["dockMain"]["inRangePass"]
        and porter_metrics["dockUpper"]["inRangePass"]
        and dock_lr_ok
    )

    g_b11_pass = b11_paths_pass and b11_farquay_pass and b11_rigid_pass and b11_nr_pass
    out["gates"]["B11_l3_paths_farquay_rigidity_nightrain"] = {
        "pass": g_b11_pass,
        "paths3d": {
            "pass": b11_paths_pass,
            "minPhysHeightM": round(min_phys_h, 4),
            "maxPhysHeightM": round(max_phys_h, 4),
            "minBridgeParapetVisibleFrac": round(min_bridge_vis, 4),
            "bridgeWalkerCounts": bridge_counts,
            "heightViolations": height_violations,
            "bridgeVisViolations": bridge_vis_violations,
            "non3dViolations": non3d_violations,
        },
        "farQuay61FrameCycle": {
            "pass": b11_farquay_pass,
            "original": fq_orig_sweep,
            "enhanced": fq_enh_sweep,
        },
        "rigidity10x": {
            "pass": b11_rigid_pass,
            "staticBgPx": static_bg_px,
            "staticBgMeanAbsDiff": round(static_bg_mean, 6),
            "staticBgMaxAbsDiff": static_bg_max,
        },
        "nightRainPorters": {
            "pass": b11_nr_pass,
            "dockMain": porter_metrics["dockMain"],
            "dockUpper": porter_metrics["dockUpper"],
            "dockMainVsDockUpperLumPct": round(dm_vs_du_lum_pct, 2),
            "dockMainVsDockUpperWarmthRDivBPct": round(dm_vs_du_warm_pct, 2),
            "lanternContrastPass": dock_lr_ok,
        },
    }
    out["audit_at_12"] = audit_at_12
    out["l3_transform"] = [sc_l3, dx_l3, dy_l3]

    log(
        f"[{'PASS' if g_b11_pass else 'FAIL'}] B11_l3_paths_farquay_rigidity_nightrain | paths={b11_paths_pass}(h=[{min_phys_h:.2f}..{max_phys_h:.2f}]m,vis={min_bridge_vis:.2f}) fq={b11_farquay_pass}(orig={fq_orig_sweep['maxBodyBarrelOverlapPx']},enh={fq_enh_sweep['maxBodyBarrelOverlapPx']}) rigid={b11_rigid_pass}(max={static_bg_max}) nr={b11_nr_pass}(main={porter_metrics['dockMain']['relDiffPct']:+.1f}%,up={porter_metrics['dockUpper']['relDiffPct']:+.1f}%,LR={porter_metrics['dockMain']['leftVsRightLumPct']:+.1f}%,MvsU_lum={dm_vs_du_lum_pct:+.1f}%,MvsU_warm={dm_vs_du_warm_pct:+.1f}%)"
    )

    cache_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(cache_dir / "l3_images.npz", **images, static_bg_mask=static_bg_mask.astype(np.uint8))
    (cache_dir / "l3.json").write_text(json.dumps(out, indent=2, ensure_ascii=False))
    return out


def run_finalize(cache_dir: Path) -> Dict[str, Any]:
    log("\n=== PHASE 4: Finalizing QA Report & Generating 4 High-Res Visual Boards ===")
    QA_BOARDS_DIR.mkdir(parents=True, exist_ok=True)
    k3 = np.ones((3, 3), dtype=np.uint8)

    off = json.loads((cache_dir / "offline.json").read_text())
    l2 = json.loads((cache_dir / "l2.json").read_text())
    l3 = json.loads((cache_dir / "l3.json").read_text())
    im_l2 = np.load(cache_dir / "l2_images.npz")
    im_l3 = np.load(cache_dir / "l3_images.npz")

    # Merge Gate A2 Runtime Hygiene across L2 + L3 sessions
    l2_e = l2["l2_errs"]
    l3_e = l3["l3_errs"]
    console_errors = l2_e["consoleErrors"] + l3_e["consoleErrors"]
    page_errors = l2_e["pageErrors"] + l3_e["pageErrors"]
    http_errors = l2_e["httpErrors"] + l3_e["httpErrors"]
    request_failed = l2_e["requestFailed"] + l3_e["requestFailed"]
    h_live = l2["l2_hygiene_live"]
    g_a2_pass = (
        len(console_errors) == 0
        and len(page_errors) == 0
        and len(http_errors) == 0
        and len(request_failed) == 0
        and h_live["activeRafLoops"] == 1
        and h_live["pendingRafCountLive"] == 1
        and h_live["activeTickers"] == 1
        and h_live["domWebglContexts"] == 1
        and l3["l3_live_raf"]["maxCallbacksPerTick"] == 1
        and l3["l3_live_raf"]["domWebglContexts"] == 1
    )

    # Merge Gate A4 across L2 + L3
    a4_merged = {**l2["a4_l2"], **l3["a4_l3"]}
    g_a4_pass = all(v["pass"] for v in a4_merged.values())

    gates: Dict[str, Any] = {
        "A1_viewport_and_hud": l2["gates"]["A1_viewport_and_hud"],
        "A2_runtime_hygiene": {
            "pass": g_a2_pass,
            **h_live,
            "l3ActiveRafLoops": l3["l3_live_raf"]["maxCallbacksPerTick"],
            "l3DomWebglContexts": l3["l3_live_raf"]["domWebglContexts"],
            "l3WebglContextsCreatedTotal": l3["l3_live_raf"]["webglContextsCreatedTotal"],
            "consoleErrorCount": len(console_errors),
            "consoleErrors": console_errors[:10],
            "pageErrorCount": len(page_errors),
            "pageErrors": page_errors[:10],
            "httpErrorCount": len(http_errors),
            "httpErrors": http_errors[:10],
            "requestFailedCount": len(request_failed),
            "requestFailed": request_failed[:10],
        },
        "A3_l2_dusk_color_mood_preservation": l2["gates"]["A3_l2_dusk_color_mood_preservation"],
        "A4_legacy_visual_systems_intact": {"pass": g_a4_pass, **a4_merged},
        "A5_switch4_hd2k_lapvar4_and_2x_zoom": l2["gates"]["A5_switch4_hd2k_lapvar4_and_2x_zoom"],
        "B6_wireframe_alignment_sobel_p88": off["B6_wireframe_alignment_sobel_p88"],
        "B7_disk_l2_shadows_zero_sky_leak": off["B7_disk_l2_shadows_zero_sky_leak"],
        "B7_live_l2_6frame_shadows": l2["gates"]["B7_live_l2_6frame_shadows"],
        "B8_l2_0aa_object_id_and_hover": l2["gates"]["B8_l2_0aa_object_id_and_hover"],
        "B9_l3_3d_water_mask": off["B9_l3_3d_water_mask"],
        "B10_l3_m3_water_reflection_and_zorder": l3["gates"]["B10_l3_m3_water_reflection_and_zorder"],
        "B11_l3_paths_farquay_rigidity_nightrain": l3["gates"]["B11_l3_paths_farquay_rigidity_nightrain"],
    }

    failures = [{"gate": k, "details": v} for k, v in gates.items() if not v["pass"]]
    report = {
        "timestampUtc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "viewport": [VIEW_W, VIEW_H],
        "gates": gates,
        "failures": failures,
        "allPassed": len(failures) == 0,
    }

    # Masks for board overlays
    l2_oid = np.asarray(Image.open(ASSETS_L2 / "l2_object_id.png"))
    if l2_oid.ndim == 3:
        l2_oid = l2_oid[..., 0]
    sc_l2, dx_l2, dy_l2 = theoretical_cover_transform()
    l2_oid_vp = map_scene_to_viewport_nearest(l2_oid, sc_l2, dx_l2, dy_l2)

    l3_oid = np.asarray(Image.open(ASSETS_L3 / "l3_object_id.png"))
    if l3_oid.ndim == 3:
        l3_oid = l3_oid[..., 0]
    sc_l3, dx_l3, dy_l3 = l3["l3_transform"]
    l3_oid_vp = map_scene_to_viewport_nearest(l3_oid, sc_l3, dx_l3, dy_l3)
    fg_dock_vp_er1 = cv2.erode((l3_oid_vp == 5).astype(np.uint8), k3, iterations=1) > 0
    bridge_vp_er1 = cv2.erode(np.isin(l3_oid_vp, [3, 4]).astype(np.uint8), k3, iterations=1) > 0
    static_bg_mask = im_l3["static_bg_mask"] > 0

    g = gates
    pw, ph = 640, 360

    # --- BOARD 01 ---
    a3 = g["A3_l2_dusk_color_mood_preservation"]
    a1 = g["A1_viewport_and_hud"]
    a2 = g["A2_runtime_hygiene"]
    b7 = g["B7_live_l2_6frame_shadows"]
    b8 = g["B8_l2_0aa_object_id_and_hover"]

    p1_orig = make_panel(
        im_l2["l2_dusk_orig"], pw, ph,
        "L2 Dusk 17.8h — Original d250732",
        f"S={a3['orig']['satMean']:.3f}  std={a3['orig']['contrastStd']:.1f}  R-B={a3['orig']['warmthRMinusB']:.1f}",
    )
    p1_enh = make_panel(
        im_l2["l2_dusk_enh"], pw, ph,
        "L2 Dusk 17.8h — 3D Proxy Enhanced",
        f"satRatio={a3['satRatio']:.3f} (>=0.92)  contrast={a3['contrastRatio']:.3f} (>=0.90)  warmth={a3['warmthRMinusBRatio']:.3f} (>=0.90)",
        status="PASS" if a3["pass"] else "FAIL",
    )
    p1_hud = make_panel(
        im_l2["l2_initial_hud"], pw, ph,
        "Initial Load 1280x720 — Full Viewport & HUD Audit",
        f"Canvas={a1['canvasCoveragePct']:.1f}%  PanelOverflow={a1['controlPanelOverflowPx']}px  rAF={a2['activeRafLoops']}  Errs={a2['consoleErrorCount']}/{a2['httpErrorCount']}",
        status="PASS" if (a1["pass"] and a2["pass"]) else "FAIL",
    )

    diff_0615_vis = amplify_diff_heatmap(im_l2["l2_0615_on"], im_l2["l2_0615_off"], gain=6.0)
    diff_0930_vis = amplify_diff_heatmap(im_l2["l2_0930_on"], im_l2["l2_0930_off"], gain=6.0)
    sky_bnd = (l2_oid_vp == 0) & (cv2.dilate((l2_oid_vp >= 1).astype(np.uint8), k3) > 0)
    diff_0930_vis[sky_bnd] = [0, 255, 255]

    p1_dawn = make_panel(
        diff_0615_vis, pw, ph,
        "Switch 1: Dawn 06:15 ON vs OFF (6x Heatmap)",
        f"groundDelta={b7['dawn0615GroundMeanLumDelta']:.2f}  DawnVsDuskShift={b7['dawnVsDuskShadowMapShift']:.2f}  corr={b7['dawnVsDuskShadowSpatialCorr']:.2f}",
    )
    p1_0930 = make_panel(
        diff_0930_vis, pw, ph,
        "Switch 1: 09:30 ON vs OFF (6x, Cyan=Sky Border)",
        f"activeCh={b7['activeChannels0930']}  skyMax(raw/er1)={b7['skyMaxAbsDiffRaw']}/{b7['skyMaxAbsDiffEr1']}  groundDiff={b7['groundMeanAbsDiff0930']:.2f}",
        status="PASS" if (b7["pass"] and g["B7_disk_l2_shadows_zero_sky_leak"]["pass"]) else "FAIL",
    )

    ty_idx, tx_idx = np.where(l2_oid_vp == 8)
    hx0, hx1 = max(0, int(tx_idx.min()) - 40), min(VIEW_W, int(tx_idx.max()) + 40)
    hy0, hy1 = max(0, int(ty_idx.min()) - 25), min(VIEW_H, int(ty_idx.max()) + 35)
    temple_crop = im_l2["l2_hover8"][hy0:hy1, hx0:hx1]
    p1_hover = make_panel(
        temple_crop, pw, ph,
        "Switch 2: L2 0-AA Hover Highlight (Sun Temple ID=8)",
        f"All8PicksOK={b8['allPicksAccurate']}  TempleDiff={b8['hoverTempleMeanAbsDiff']:.2f}  Far(>80px)Max={b8['hoverFarGt80PxMaxAbsDiff']}",
        status="PASS" if b8["pass"] else "FAIL",
        interp=cv2.INTER_NEAREST,
    )

    assemble_board(
        QA_BOARDS_DIR / "board_01_ab_l2_dusk_and_shadows.png",
        "BOARD 01 — L2 Dusk A/B Mood Preservation, HUD Hygiene, Switch 1 Shadows & Switch 2 Picking",
        f"Viewport 1280x720 | L2 Alignment Worst Median={g['B6_wireframe_alignment_sobel_p88']['l2WorstMedianPx']}px | Shadow Disk SkyMin={g['B7_disk_l2_shadows_zero_sky_leak']['overallSkyMin']}/255",
        [[p1_orig, p1_enh, p1_hud], [p1_dawn, p1_0930, p1_hover]],
    )

    # --- BOARD 02 ---
    a4 = g["A4_legacy_visual_systems_intact"]
    a5 = g["A5_switch4_hd2k_lapvar4_and_2x_zoom"]

    p2_storm = make_panel(
        im_l2["l2_storm"], pw, ph,
        "L2 Thunderstorm (17.8h + Lightning 1.0 @ 0.56)",
        f"skyMaxNoHud={a4['storm']['skyMaxNoHudY160']} (>=180)  Plane1Contrast={a4['storm']['plane1Contrast']:.1f}  DarkRidgePx={a4['storm']['plane1DarkSilhouettePx']}",
        status="PASS" if a4["storm"]["pass"] else "FAIL",
    )
    p2_snow = make_panel(
        im_l2["l2_snow"], pw, ph,
        "L2 Winter Snow (13.5h, Frostpunk Roof Snow)",
        f"meanAbsDiffVsClear={a4['snow']['meanAbsDiffVsClear']:.2f} (>=12.0)",
        status="PASS" if a4["snow"]["pass"] else "FAIL",
    )
    p2_aut = make_panel(
        im_l2["l2_autumn"], pw, ph,
        "L2 Autumn Foliage (15.5h)",
        f"meanAbsDiffVsClear={a4['autumn']['meanAbsDiffVsClear']:.2f} (>=8.0)",
        status="PASS" if a4["autumn"]["pass"] else "FAIL",
    )

    strip_w = VIEW_W // 3
    mosaic = np.concatenate(
        [
            im_l2["l2_night"][:, :strip_w],
            im_l2["l2_raid"][:, strip_w : 2 * strip_w],
            im_l2["l2_festival"][:, 2 * strip_w : 3 * strip_w],
        ],
        axis=1,
    )
    cv2.line(mosaic, (strip_w, 0), (strip_w, VIEW_H), (230, 188, 112), 2)
    cv2.line(mosaic, (2 * strip_w, 0), (2 * strip_w, VIEW_H), (230, 188, 112), 2)
    p2_ev = make_panel(
        mosaic, pw, ph,
        "L2 Deep Night (L) | Raid Smoke (M) | Festival Lanterns (R)",
        f"NightWarmPx={a4['deepNight']['warmBrightPx']} | RaidDiff={a4['raid']['meanAbsDiffVsClear']:.1f} Smoke={a4['raid']['smokeCount']} | Lanterns={a4['festival']['lanternCount']}",
        status="PASS" if (a4["deepNight"]["pass"] and a4["raid"]["pass"] and a4["festival"]["pass"]) else "FAIL",
    )

    split_1x = np.concatenate([im_l2["l2_1x_hd_enh"][:, : VIEW_W // 2], im_l2["l2_1x_sd_enh"][:, VIEW_W // 2 :]], axis=1)
    cv2.line(split_1x, (VIEW_W // 2, 0), (VIEW_W // 2, VIEW_H), (130, 212, 255), 2)
    p2_1x = make_panel(
        split_1x, pw, ph,
        "Switch 4 @ 1.0x: hd2k (L) vs sd756 (R)",
        f"Enh Int={a5['enhanced_1x']['ratioInterior']:.3f} NoHud={a5['enhanced_1x'].get('ratioCanvasNoHud', a5['enhanced_1x']['ratioFull']):.3f} [1.02..1.35] | Orig={a5['original_1x']['ratioInterior']:.3f}",
        status="PASS" if (1.02 <= a5["enhanced_1x"]["ratioInterior"] <= 1.35 and 1.02 <= a5["enhanced_1x"].get("ratioCanvasNoHud", a5["enhanced_1x"]["ratioFull"]) <= 1.35) else "FAIL",
    )

    cy0, cy1, cx0, cx1 = 180, 540, 320, 640
    comp_2x = np.concatenate(
        [im_l2["l2_2x_sd_enh"][cy0:cy1, cx0:cx1], im_l2["l2_2x_hd_enh"][cy0:cy1, cx0:cx1]],
        axis=1,
    )
    cv2.line(comp_2x, (320, 0), (320, 360), (130, 212, 255), 2)
    p2_2x = make_panel(
        comp_2x, pw, ph,
        "Switch 4 @ 2.0x Citadel Wall: sd756 (L) vs hd2k (R)",
        f"Enh 2x Int={a5['enhanced_2x']['ratioInterior']:.2f} NoHud={a5['enhanced_2x'].get('ratioCanvasNoHud', 0):.2f} (>=4.50) Full={a5['enhanced_2x']['ratioFull']:.2f}",
        status="PASS" if (a5["enhanced_2x"]["ratioInterior"] >= 4.5 and a5["enhanced_2x"].get("ratioCanvasNoHud", 0) >= 4.5) else "FAIL",
        interp=cv2.INTER_NEAREST,
    )

    assemble_board(
        QA_BOARDS_DIR / "board_02_ab_l2_weather_and_hd2k.png",
        "BOARD 02 — L2 Legacy Weather/Event Zero-Regression & Switch 4 2.7K LapVar4 Audit",
        f"Orig 1x LapVar4={a5['original_1x']['ratioInterior']:.3f} -> Enh 1x LapVar4={a5['enhanced_1x']['ratioInterior']:.3f} | Enh 2x LapVar4={a5['enhanced_2x']['ratioInterior']:.2f}x",
        [[p2_storm, p2_snow, p2_aut], [p2_ev, p2_1x, p2_2x]],
    )

    # --- BOARD 03 ---
    b10 = g["B10_l3_m3_water_reflection_and_zorder"]
    dock_bnd = fg_dock_vp_er1 & (cv2.erode(fg_dock_vp_er1.astype(np.uint8), k3) == 0)
    br_bnd = bridge_vp_er1 & (cv2.erode(bridge_vp_er1.astype(np.uint8), k3) == 0)
    b3_rows = []
    pw3, ph3 = 560, 315

    for cname, label in [("dusk", "Dusk 17.8h Clear"), ("night", "Deep Night 22.6h Clear"), ("storm", "Storm 17.8h + Bolt 0.45")]:
        c_res = b10["conditions"][cname]
        on_i = im_l3[f"l3_m3_{cname}_on"]
        off_i = im_l3[f"l3_m3_{cname}_off"]
        d_vis = amplify_diff_heatmap(on_i, off_i, gain=5.0)
        d_vis[dock_bnd] = [0, 255, 255]
        d_vis[br_bnd] = [0, 255, 128]
        d_max = np.abs(on_i.astype(np.int32) - off_i.astype(np.int32)).max(axis=-1)
        leak_vis = (d_max > 0) & (fg_dock_vp_er1 | bridge_vp_er1)
        d_vis[leak_vis] = [255, 0, 255]

        wg = c_res["waterGain"]
        dl = c_res["fgDockLeak1pxEr"]
        bl = c_res["bridgeLeak1pxEr"]
        extra_str = f"  bayP99={wg.get('nightBayMaxChP99', '-')}" if cname == "night" else ""
        p_off = make_panel(off_i, pw3, ph3, f"L3 {label} — Switch 3 M3 OFF", "Legacy water mask & no 2-Pass GPU reflection")
        p_on = make_panel(
            on_i, pw3, ph3,
            f"L3 {label} — Switch 3 M3 ON",
            f"waterDiff={wg['waterMeanAbsDiff']:.2f}  effArea={wg['effectiveAreaPct_meanChGe3']:.1f}%{extra_str}",
            status="PASS" if (wg["pass"] and wg.get("nightBayP99Pass", True)) else "FAIL",
        )
        p_diff = make_panel(
            d_vis, pw3, ph3,
            f"L3 {label} — 5x Diff (Cyan=Dock, Grn=Bridge, Mag=Leak)",
            f"DockMax={dl['maxAbsDiff']} (nz={dl['nonzeroPx']})  BridgeMax={bl['maxAbsDiff']} (nz={bl['nonzeroPx']})",
            status="PASS" if (dl["pass"] and bl["pass"]) else "FAIL",
        )
        b3_rows.append([p_off, p_on, p_diff])

    zo = b10["lightningAndLanternZOrder"]
    assemble_board(
        QA_BOARDS_DIR / "board_03_ab_l3_m3_reflections.png",
        "BOARD 03 — L3 M3 2-Pass GPU Water Reflection Gain & Strict 1px-Erosion Leakage Audit",
        f"3D WaterMask cov={g['B9_l3_3d_water_mask']['coveragePct']}% holes=0 arches={g['B9_l3_3d_water_mask']['archWaterPx']} | Lightning Z-Order: skyMax={zo['skyNotchMaxBright']} bridgePen={zo['bridgeBoltPenetrationPx']} shipPen={zo['shipBoltPenetrationPx']}",
        b3_rows,
    )

    # --- BOARD 04 ---
    b11 = g["B11_l3_paths_farquay_rigidity_nightrain"]
    pw4, ph4 = 800, 450

    ann_l3 = im_l3["l3_t12_enh"].copy()
    for a in l3.get("audit_at_12") or []:
        ax_i, ay_i = int(round(a["screenX"])), int(round(a["screenY"]))
        ah_i = int(round(a["visibleHeightPx"] * sc_l3))
        col_b = (80, 240, 160) if a["route"] == "bridge" else ((255, 210, 90) if "dock" in a["route"] else (120, 210, 255))
        cv2.rectangle(ann_l3, (ax_i - int(ah_i * 0.25), ay_i - ah_i), (ax_i + int(ah_i * 0.25), ay_i), col_b, 2)
        txt = f"{a['route']}: {a['physHeightM']:.2f}m" if a.get("physHeightM") else a["route"]
        if a["route"] == "bridge" and a.get("parapetVisibleFrac") is not None:
            txt += f" vis={a['parapetVisibleFrac']:.2f}"
        cv2.putText(ann_l3, txt, (max(4, ax_i - 55), max(16, ay_i - ah_i - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 0, 0), 3)
        cv2.putText(ann_l3, txt, (max(4, ax_i - 55), max(16, ay_i - ah_i - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.42, col_b, 1)

    p4_paths = make_panel(
        ann_l3, pw4, ph4,
        "L3 Enhanced (t=12.0s) — 3D Raycast Paths & Physical Heights",
        f"physHeightM=[{b11['paths3d']['minPhysHeightM']:.3f}m..{b11['paths3d']['maxPhysHeightM']:.3f}m] (1.60-1.85m)  minBridgeVis={b11['paths3d']['minBridgeParapetVisibleFrac']:.3f} (>=0.35)",
        status="PASS" if b11["paths3d"]["pass"] else "FAIL",
    )

    crop_w_src, crop_h_src = 66, 75
    fq_sx0 = max(0, min(VIEW_W - crop_w_src, int(round(1234 * sc_l3 + dx_l3)) - crop_w_src // 2))
    fq_sy0 = max(0, min(VIEW_H - crop_h_src, int(round(368 * sc_l3 + dy_l3)) - crop_h_src // 2))
    fq_orig_6x = cv2.resize(
        im_l3["l3_t12_orig"][fq_sy0 : fq_sy0 + crop_h_src, fq_sx0 : fq_sx0 + crop_w_src],
        (crop_w_src * 6, crop_h_src * 6),
        interpolation=cv2.INTER_NEAREST,
    )
    fq_enh_6x = cv2.resize(
        im_l3["l3_t12_enh"][fq_sy0 : fq_sy0 + crop_h_src, fq_sx0 : fq_sx0 + crop_w_src],
        (crop_w_src * 6, crop_h_src * 6),
        interpolation=cv2.INTER_NEAREST,
    )
    div_bar = np.full((crop_h_src * 6, 8, 3), [230, 188, 112], dtype=np.uint8)
    fq_600 = np.concatenate([fq_orig_6x, div_bar, fq_enh_6x], axis=1)
    cv2.putText(fq_600, "ORIGINAL d250732 (600%)", (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.70, (0, 0, 0), 4)
    cv2.putText(fq_600, "ORIGINAL d250732 (600%)", (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.70, (255, 160, 140), 2)
    cv2.putText(fq_600, "3D PROXY ENHANCED (600%)", (crop_w_src * 6 + 14, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.70, (0, 0, 0), 4)
    cv2.putText(fq_600, "3D PROXY ENHANCED (600%)", (crop_w_src * 6 + 14, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.70, (130, 245, 175), 2)

    p4_fq = make_panel(
        fq_600, pw4, ph4,
        "farQuay 600% Close-Up at t=12.0s (Original Left vs Enhanced Right)",
        f"61-Frame BarrelOverlap: Orig={b11['farQuay61FrameCycle']['original']['maxBodyBarrelOverlapPx']}px  Enh={b11['farQuay61FrameCycle']['enhanced']['maxBodyBarrelOverlapPx']}px  occG={b11['farQuay61FrameCycle']['enhanced']['maxOccGOverlapPx']}px",
        status="PASS" if b11["farQuay61FrameCycle"]["pass"] else "FAIL",
        interp=cv2.INTER_NEAREST,
    )

    rigid_10x = amplify_diff_rgb(im_l3["l3_rigid_pi"], im_l3["l3_rigid_0"], gain=10.0)
    bg_bnd = static_bg_mask & (cv2.erode(static_bg_mask.astype(np.uint8), k3) == 0)
    rigid_10x[bg_bnd] = [0, 210, 255]
    lan_sbs = np.concatenate(
        [
            im_l3["l3_lantern_0"],
            im_l3["l3_lantern_pi2"],
            amplify_diff_rgb(im_l3["l3_lantern_pi2"], im_l3["l3_lantern_0"], gain=6.0),
        ],
        axis=1,
    )
    lan_up = cv2.resize(lan_sbs, (lan_sbs.shape[1] * 2, lan_sbs.shape[0] * 2), interpolation=cv2.INTER_NEAREST)
    lh, lw = lan_up.shape[:2]
    rigid_10x[10 : 10 + lh, 10 : 10 + lw] = lan_up
    cv2.rectangle(rigid_10x, (9, 9), (11 + lw, 11 + lh), (238, 194, 114), 2)
    cv2.putText(rigid_10x, "Lantern: ph=0 | ph=pi/2 | 6xDiff", (12, 10 + lh + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (255, 226, 156), 2)

    p4_rigid = make_panel(
        rigid_10x, pw4, ph4,
        "L3 10x BG Rigidity (ph=0 vs pi) & Swaying Hanging Lantern",
        f"StaticBgMean={b11['rigidity10x']['staticBgMeanAbsDiff']:.6f} Max={b11['rigidity10x']['staticBgMaxAbsDiff']} | LanternDiff={a4['l3HangingLantern']['lanternCropMeanAbsDiff']:.2f} (>3.0)",
        status="PASS" if (b11["rigidity10x"]["pass"] and a4["l3HangingLantern"]["pass"]) else "FAIL",
    )

    nr_vis = im_l3["l3_night_rain"].copy()
    dm_m = b11["nightRainPorters"]["dockMain"]
    du_m = b11["nightRainPorters"]["dockUpper"]
    for pm_it, lbl, col in [(dm_m, "dockMain", (255, 200, 90)), (du_m, "dockUpper", (120, 215, 255))]:
        bx0, by0, bx1, by1 = pm_it["bboxVp"]
        cv2.rectangle(nr_vis, (bx0, by0), (bx1, by1), col, 2)
        cv2.putText(
            nr_vis,
            f"{lbl}: {pm_it['relDiffPct']:+.1f}% (L/R {pm_it['leftVsRightLumPct']:+.1f}%)",
            (max(4, bx0 - 20), max(20, by0 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.52,
            (0, 0, 0),
            3,
        )
        cv2.putText(
            nr_vis,
            f"{lbl}: {pm_it['relDiffPct']:+.1f}% (L/R {pm_it['leftVsRightLumPct']:+.1f}%)",
            (max(4, bx0 - 20), max(20, by0 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.52,
            col,
            2,
        )
    ix_cur = VIEW_W - 12
    for pm_it, lbl, col in [(du_m, "dockUpper 2x", (120, 215, 255)), (dm_m, "dockMain 2x", (255, 200, 90))]:
        bx0, by0, bx1, by1 = pm_it["bboxVp"]
        pad_c = 16
        cx0, cy0 = max(0, bx0 - pad_c), max(0, by0 - pad_c)
        cx1, cy1 = min(VIEW_W, bx1 + pad_c), min(VIEW_H, by1 + pad_c)
        crp = im_l3["l3_night_rain"][cy0:cy1, cx0:cx1]
        up_h = 240
        up_w = int(round(crp.shape[1] * (up_h / max(1, crp.shape[0]))))
        crp_up = cv2.resize(crp, (up_w, up_h), interpolation=cv2.INTER_NEAREST)
        ix_cur -= up_w
        if ix_cur > 10:
            nr_vis[14 : 14 + up_h, ix_cur : ix_cur + up_w] = crp_up
            cv2.rectangle(nr_vis, (ix_cur - 1, 13), (ix_cur + up_w, 14 + up_h), col, 2)
            cv2.putText(nr_vis, lbl, (ix_cur + 4, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 3)
            cv2.putText(nr_vis, lbl, (ix_cur + 4, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.55, col, 2)
            ix_cur -= 10

    p4_nr = make_panel(
        nr_vis, pw4, ph4,
        "L3 Night Rain (22.4h, rain) — Dual Dock Porters vs Wet Timber",
        f"dockMain={dm_m['relDiffPct']:+.1f}%  dockUpper={du_m['relDiffPct']:+.1f}% [-18%..+15%] | dockMain L/R={dm_m['leftVsRightLumPct']:+.1f}%  MainVsUpper={b11['nightRainPorters']['dockMainVsDockUpperLumPct']:+.1f}%",
        status="PASS" if b11["nightRainPorters"]["pass"] else "FAIL",
    )

    assemble_board(
        QA_BOARDS_DIR / "board_04_l3_paths_farquay_600pct_and_nightrain.png",
        "BOARD 04 — L3 3D Paths, farQuay 600% Close-Up, 10x BG Rigidity, Lantern & Night Rain Porters",
        f"L3 Alignment Worst Median={g['B6_wireframe_alignment_sobel_p88']['l3WorstMedianPx']}px | All 4 Bridge Walkers Visible >= {b11['paths3d']['minBridgeParapetVisibleFrac']:.3f} | 61-Frame farQuay Overlap={b11['farQuay61FrameCycle']['enhanced']['maxBodyBarrelOverlapPx']}px",
        [[p4_paths, p4_fq], [p4_rigid, p4_nr]],
    )

    report_path = QA_BOARDS_DIR / "qa_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False))

    log("\n" + "=" * 76)
    for k, v in gates.items():
        log(f"  [{'PASS' if v['pass'] else 'FAIL'}] {k}")
    log("-" * 76)
    log(
        f"FINAL VERDICT: {'ALL HARD GATES PASSED' if report['allPassed'] else 'FAILED (' + str(len(failures)) + ' GATE(S) FAILED)'}"
    )
    log(f"Report: {report_path}")
    log("=" * 76)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Starfire 3D Concept Proxy Independent Adversarial QA")
    parser.add_argument(
        "--phase",
        choices=["all", "offline", "l2", "l2_core", "l2_fx", "l3", "finalize"],
        default="all",
        help="Run all phases or a single phase cleanly.",
    )
    parser.add_argument(
        "--cache-dir",
        default="/home/antigravity/.gemini/jetski/brain/a6ad0e84e707e7b7f5a758f3d495f288/scratch/qa_cache",
        help="Scratch cache directory for multi-phase runs.",
    )
    args = parser.parse_args()
    cache_dir = Path(args.cache_dir)

    if args.phase in ("all", "offline"):
        run_offline_audits(cache_dir)
    if args.phase in ("all", "l2", "l2_core"):
        run_l2_phase(cache_dir)
    if args.phase in ("all", "l2", "l2_fx"):
        run_l2_fx_phase(cache_dir)
    if args.phase in ("all", "l3"):
        run_l3_phase(cache_dir)
    if args.phase in ("all", "finalize"):
        rep = run_finalize(cache_dir)
        return 0 if rep["allPassed"] else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
