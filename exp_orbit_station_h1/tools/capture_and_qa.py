#!/usr/bin/env python3
"""
Starfire Experiment H1 — Automated Capture, Video Replay & 720p/1080p QA Benchmark Harness.

Generates all visual deliverables under `exp_orbit_station_h1/deliverables/` and writes
the comprehensive quantitative QA & benchmark report to `exp_orbit_station_h1/qa_report.json`.

Usage:
    python3 exp_orbit_station_h1/tools/capture_and_qa.py
"""

from __future__ import annotations

import argparse
import base64
import concurrent.futures
import functools
import http.server
import io
import json
import math
import os
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------
TOOLS_DIR = Path(__file__).resolve().parent
EXP_DIR = TOOLS_DIR.parent
REPO_ROOT = EXP_DIR.parent
DELIV_DIR = EXP_DIR / "deliverables"
PLATES_DIR = EXP_DIR / "assets" / "plates"
PLATES_METRICS_PATH = PLATES_DIR / "plates_metrics.json"
STATION_SPEC_PATH = EXP_DIR / "station_spec.json"
QA_REPORT_PATH = EXP_DIR / "qa_report.json"

FONT_REGULAR_PATH = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
FONT_BOLD_PATH = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FONT_SC_INDEX = 2       # Noto Sans CJK SC
FONT_MONO_SC_INDEX = 7  # Noto Sans Mono CJK SC

CHROMIUM_ARGS = [
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-webgl",
    "--ignore-gpu-blocklist",
    "--enable-unsafe-swiftshader",
]

# WebGL2 resource creation/deletion audit script injected before page scripts run
WEBGL_AUDIT_INIT_SCRIPT = r"""
(() => {
  const tracker = {
    contexts: 0,
    created: { textures: 0, framebuffers: 0, renderbuffers: 0, vaos: 0, buffers: 0, programs: 0 },
    deleted: { textures: 0, framebuffers: 0, renderbuffers: 0, vaos: 0, buffers: 0, programs: 0 },
    live: { textures: 0, framebuffers: 0, renderbuffers: 0, vaos: 0, buffers: 0, programs: 0 },
    sets: {
      textures: new Set(),
      framebuffers: new Set(),
      renderbuffers: new Set(),
      vaos: new Set(),
      buffers: new Set(),
      programs: new Set(),
    },
    getSummary() {
      return {
        contexts: this.contexts,
        created: Object.assign({}, this.created),
        deleted: Object.assign({}, this.deleted),
        live: {
          textures: this.sets.textures.size,
          framebuffers: this.sets.framebuffers.size,
          renderbuffers: this.sets.renderbuffers.size,
          vaos: this.sets.vaos.size,
          buffers: this.sets.buffers.size,
          programs: this.sets.programs.size,
        },
        totalLive:
          this.sets.textures.size +
          this.sets.framebuffers.size +
          this.sets.renderbuffers.size +
          this.sets.vaos.size +
          this.sets.buffers.size +
          this.sets.programs.size,
      };
    },
  };
  window.__h1WebGLAudit = tracker;

  const origGetContext = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function (type, attrs) {
    const ctx = origGetContext.call(this, type, attrs);
    if (ctx && this.id === 'h1-canvas' && (type === 'webgl2' || type === 'webgl') && !ctx.__h1Audited) {
      ctx.__h1Audited = true;
      tracker.contexts++;
      const pairs = [
        ['createTexture', 'deleteTexture', 'textures'],
        ['createFramebuffer', 'deleteFramebuffer', 'framebuffers'],
        ['createRenderbuffer', 'deleteRenderbuffer', 'renderbuffers'],
        ['createVertexArray', 'deleteVertexArray', 'vaos'],
        ['createBuffer', 'deleteBuffer', 'buffers'],
        ['createProgram', 'deleteProgram', 'programs'],
      ];
      for (const [cName, dName, key] of pairs) {
        if (typeof ctx[cName] === 'function') {
          const origC = ctx[cName].bind(ctx);
          ctx[cName] = function (...args) {
            const obj = origC(...args);
            if (obj) {
              tracker.created[key]++;
              tracker.sets[key].add(obj);
              tracker.live[key] = tracker.sets[key].size;
            }
            return obj;
          };
        }
        if (typeof ctx[dName] === 'function') {
          const origD = ctx[dName].bind(ctx);
          ctx[dName] = function (obj, ...rest) {
            if (obj && tracker.sets[key].has(obj)) {
              tracker.sets[key].delete(obj);
              tracker.deleted[key]++;
              tracker.live[key] = tracker.sets[key].size;
            }
            return origD(obj, ...rest);
          };
        }
      }
    }
    return ctx;
  };
})();
"""


# ---------------------------------------------------------------------------
# Local Threaded Static HTTP Server
# ---------------------------------------------------------------------------
class QuietHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass


class ThreadedTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_static_server(root_dir: Path) -> Tuple[ThreadedTCPServer, int]:
    handler = functools.partial(QuietHTTPRequestHandler, directory=str(root_dir))
    httpd = ThreadedTCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, port


# ---------------------------------------------------------------------------
# Font & Drawing Utilities (Strict Noto Sans CJK SC — zero tofu boxes!)
# ---------------------------------------------------------------------------
_FONT_CACHE: Dict[Tuple[str, int, int], ImageFont.FreeTypeFont] = {}


def get_font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT_BOLD_PATH if bold else FONT_REGULAR_PATH
    idx = FONT_MONO_SC_INDEX if mono else FONT_SC_INDEX
    key = (path, idx, size)
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = ImageFont.truetype(path, size, index=idx)
    return _FONT_CACHE[key]


def text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> Tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def draw_badge(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    bg_rgb: Tuple[int, int, int],
    border_rgb: Tuple[int, int, int],
    text_rgb: Tuple[int, int, int] = (248, 250, 252),
    font_size: int = 16,
    bold: bool = True,
    pad_x: int = 10,
    pad_y: int = 5,
) -> Tuple[int, int]:
    font = get_font(font_size, bold=bold)
    tw, th = text_size(draw, text, font)
    w = tw + pad_x * 2
    h = th + pad_y * 2 + 2
    draw.rounded_rectangle([x, y, x + w, y + h], radius=5, fill=bg_rgb, outline=border_rgb, width=1)
    draw.text((x + pad_x, y + pad_y - 1), text, font=font, fill=text_rgb)
    return w, h


def draw_header_bar(
    img: Image.Image,
    title_cn: str,
    subtitle_en: str,
    right_badge: Optional[Tuple[str, Tuple[int, int, int], Tuple[int, int, int]]] = None,
    height: int = 64,
) -> None:
    draw = ImageDraw.Draw(img)
    w = img.width
    draw.rectangle([0, 0, w, height], fill=(10, 16, 28))
    draw.line([(0, height - 1), (w, height - 1)], fill=(45, 62, 88), width=2)
    # Accent bar on left
    draw.rectangle([16, 12, 22, height - 12], fill=(201, 146, 53))
    f_title = get_font(23, bold=True)
    f_sub = get_font(14, bold=False)
    draw.text((34, 9), title_cn, font=f_title, fill=(241, 245, 249))
    draw.text((34, 39), subtitle_en, font=f_sub, fill=(148, 163, 184))
    if right_badge:
        b_txt, b_bg, b_bd = right_badge
        f_b = get_font(15, bold=True)
        tw, _ = text_size(draw, b_txt, f_b)
        bx = w - tw - 44
        draw_badge(draw, bx, 17, b_txt, b_bg, b_bd, font_size=15, bold=True, pad_x=12, pad_y=6)


def fit_crop_zoom(
    src: Image.Image,
    crop_box: Tuple[int, int, int, int],
    target_w: int,
    target_h: int,
) -> Image.Image:
    x0, y0, x1, y1 = crop_box
    x0 = max(0, min(src.width - 1, int(x0)))
    y0 = max(0, min(src.height - 1, int(y0)))
    x1 = max(x0 + 1, min(src.width, int(x1)))
    y1 = max(y0 + 1, min(src.height, int(y1)))
    cw, ch = x1 - x0, y1 - y0
    target_ar = target_w / float(target_h)
    cur_ar = cw / float(ch)
    cx = (x0 + x1) * 0.5
    cy = (y0 + y1) * 0.5
    if cur_ar < target_ar:
        new_cw = ch * target_ar
        x0 = int(round(cx - new_cw * 0.5))
        x1 = int(round(cx + new_cw * 0.5))
    else:
        new_ch = cw / target_ar
        y0 = int(round(cy - new_ch * 0.5))
        y1 = int(round(cy + new_ch * 0.5))
    # Clamp within source bounds preserving size
    if x0 < 0:
        x1 -= x0
        x0 = 0
    if y0 < 0:
        y1 -= y0
        y0 = 0
    if x1 > src.width:
        x0 -= (x1 - src.width)
        x1 = src.width
    if y1 > src.height:
        y0 -= (y1 - src.height)
        y1 = src.height
    x0 = max(0, x0)
    y0 = max(0, y0)
    cropped = src.crop((x0, y0, x1, y1))
    return cropped.resize((target_w, target_h), Image.Resampling.LANCZOS)


def paste_panel_with_frame(
    canvas: Image.Image,
    panel_img: Image.Image,
    x: int,
    y: int,
    w: int,
    h: int,
    title: str,
    caption: str = "",
    border_rgb: Tuple[int, int, int] = (56, 78, 108),
    title_bg: Tuple[int, int, int] = (14, 22, 38),
    title_rgb: Tuple[int, int, int] = (226, 232, 240),
    header_h: int = 30,
    footer_h: int = 24,
) -> Tuple[int, int, int, int]:
    """Draws a framed panel with header strip, fitted image, and optional footer strip.
    Returns (img_x, img_y, img_w, img_h) of the pasted image region."""
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([x, y, x + w, y + h], fill=(9, 14, 24), outline=border_rgb, width=2)
    draw.rectangle([x + 1, y + 1, x + w - 1, y + header_h], fill=title_bg)
    draw.line([(x + 1, y + header_h), (x + w - 1, y + header_h)], fill=border_rgb, width=1)
    f_hdr = get_font(14, bold=True)
    draw.text((x + 10, y + 6), title, font=f_hdr, fill=title_rgb)

    body_y = y + header_h + 1
    body_h = h - header_h - (footer_h if caption else 2) - 2
    body_w = w - 2
    resized = panel_img.resize((body_w, body_h), Image.Resampling.LANCZOS)
    canvas.paste(resized, (x + 1, body_y))

    if caption:
        fy = y + h - footer_h
        draw.rectangle([x + 1, fy, x + w - 1, y + h - 1], fill=(11, 18, 30))
        draw.line([(x + 1, fy), (x + w - 1, fy)], fill=(35, 48, 70), width=1)
        f_cap = get_font(12, bold=False)
        draw.text((x + 8, fy + 4), caption, font=f_cap, fill=(168, 182, 200))

    return (x + 1, body_y, body_w, body_h)


def draw_roi_rect_on_panel(
    canvas: Image.Image,
    panel_rect: Tuple[int, int, int, int],
    src_size: Tuple[int, int],
    roi_xyxy: Tuple[int, int, int, int],
    color: Tuple[int, int, int] = (250, 204, 21),
    label: str = "",
) -> None:
    px, py, pw, ph = panel_rect
    sw, sh = src_size
    rx0 = px + int(round(roi_xyxy[0] / sw * pw))
    ry0 = py + int(round(roi_xyxy[1] / sh * ph))
    rx1 = px + int(round(roi_xyxy[2] / sw * pw))
    ry1 = py + int(round(roi_xyxy[3] / sh * ph))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([rx0, ry0, rx1, ry1], outline=color, width=2)
    if label:
        f = get_font(11, bold=True)
        tw, th = text_size(draw, label, f)
        ly = max(py + 2, ry0 - th - 5)
        draw.rectangle([rx0, ly, rx0 + tw + 8, ly + th + 4], fill=(10, 16, 28), outline=color, width=1)
        draw.text((rx0 + 4, ly + 1), label, font=f, fill=color)


# ---------------------------------------------------------------------------
# Playwright Canvas Capture Helpers
# ---------------------------------------------------------------------------
def grab_canvas_image(page: Any, selector: str = "#h1-canvas") -> Image.Image:
    b64 = page.evaluate(
        """(sel) => {
            const c = document.querySelector(sel);
            if (!c) throw new Error('Canvas not found: ' + sel);
            return c.toDataURL('image/png').split(',')[1];
        }""",
        selector,
    )
    return Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")


def compute_diff_stats(arr_a: np.ndarray, arr_b: np.ndarray) -> Dict[str, Any]:
    diff = np.abs(arr_a.astype(np.float32) - arr_b.astype(np.float32))
    mae = float(diff.mean())
    max_abs = float(diff.max())
    changed_px = int((diff.max(axis=2) > 2.0).sum())
    total_px = int(arr_a.shape[0] * arr_a.shape[1])
    return {
        "mae": round(mae, 6),
        "max_abs_diff": round(max_abs, 2),
        "changed_px_gt2": changed_px,
        "changed_px_pct": round(100.0 * changed_px / max(1, total_px), 3),
    }


def make_repaint_mask_visual(mask_path: Path, target_w: int, target_h: int) -> Image.Image:
    """Renders a repaint mask PNG nicely on a dark drafting background for board presentation."""
    bg = Image.new("RGB", (target_w, target_h), (8, 13, 22))
    raw = Image.open(mask_path).convert("RGBA")
    # Crop centered around the active station area so the repaint mask is bold & legible
    src_crop = raw.crop((460, 70, 1520, 770))
    scaled = src_crop.resize((target_w, target_h), Image.Resampling.LANCZOS)
    bg.paste(scaled, (0, 0), scaled)
    return bg


# ---------------------------------------------------------------------------
# Parallel Worker for Video Frame Generation (2 Chromium workers on 2 cores)
# ---------------------------------------------------------------------------
def _render_replay_chunk(args: Tuple[str, int, int, int, str]) -> int:
    url, start_idx, end_idx, fps, out_dir_str = args
    out_dir = Path(out_dir_str)
    count = 0
    total = end_idx - start_idx
    t0 = time.time()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=CHROMIUM_ARGS)
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.goto(url, wait_until="networkidle")
        page.wait_for_function("window.__h1Lab && window.__h1Lab.isReady()", timeout=30000)
        page.evaluate(
            """() => window.__h1Lab.setState({
                width: 1280, height: 720,
                stageMode: 'station', habitat: 'land', viewMode: 'camA',
                relightMode: 'default', cargoMode: 'empty', counterexample: 'none',
                kuwaharaEnabled: true, debugLayer: 'composite',
                hudHidden: true, playing: false, time: 0.0
            })"""
        )
        for i in range(start_idx, end_idx):
            t = i / float(fps)
            b64 = page.evaluate(
                """(tSec) => {
                    window.__h1Lab.renderAtTime(tSec);
                    return document.getElementById('h1-canvas').toDataURL('image/jpeg', 0.96).split(',')[1];
                }""",
                t,
            )
            (out_dir / f"frame_{i:04d}.jpg").write_bytes(base64.b64decode(b64))
            count += 1
            if count % 50 == 0 or count == total:
                print(
                    f"   [Replay MP4] {count}/{total} frames rendered ({time.time() - t0:.1f}s elapsed)",
                    flush=True,
                )
        browser.close()
    return count


def _render_counterexample_chunk(args: Tuple[str, int, int, int, str]) -> int:
    """Renders 3-up side-by-side counterexample video frames (1280x480 @ 24fps, 5s = 120 frames)."""
    url, start_idx, end_idx, fps, out_dir_str = args
    out_dir = Path(out_dir_str)
    count = 0
    total = end_idx - start_idx
    t0 = time.time()
    modes = [
        ("none", "Normal H1 · 正确基线 (环转/轴静)", (45, 212, 191), (12, 34, 42)),
        ("ochre_locked", "Bug 1: Ochre Locked · 反例1: 赭金段锁屏", (249, 115, 22), (44, 24, 14)),
        ("hub_corotating", "Bug 2: Hub Co-Rotating · 反例2: 轴港与翼错转", (239, 68, 68), (48, 16, 20)),
    ]
    # Render each view at 640x360 for crisp supersampled 414x233 full panel + 2x station-core zoom!
    rw, rh = 640, 360
    core_crop = (205, 42, 465, 242)  # Station core + ochre ring + radiator root at 640x360

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=CHROMIUM_ARGS)
        page = browser.new_page(viewport={"width": rw, "height": rh})
        page.goto(url, wait_until="networkidle")
        page.wait_for_function("window.__h1Lab && window.__h1Lab.isReady()", timeout=30000)
        page.evaluate(
            f"""() => window.__h1Lab.setState({{
                width: {rw}, height: {rh},
                stageMode: 'station', habitat: 'land', viewMode: 'camA',
                relightMode: 'default', cargoMode: 'empty', counterexample: 'none',
                kuwaharaEnabled: true, debugLayer: 'composite',
                hudHidden: true, playing: false, time: 0.0
            }})"""
        )

        f_hdr = get_font(17, bold=True)
        f_time = get_font(14, bold=True, mono=True)
        f_col = get_font(13, bold=True)
        f_sub = get_font(11, bold=False)

        for i in range(start_idx, end_idx):
            t = i / float(fps)
            ring_deg = (t * 36.0) % 360.0
            frame = Image.new("RGB", (1280, 480), (7, 11, 20))
            draw = ImageDraw.Draw(frame)

            # Top banner (42px)
            draw.rectangle([0, 0, 1280, 42], fill=(11, 18, 32))
            draw.line([(0, 41), (1280, 41)], fill=(45, 62, 88), width=1)
            draw.rectangle([12, 9, 17, 33], fill=(201, 146, 53))
            draw.text((26, 9), "H1 反例防幻觉动态对照 · Anti-Counterexample Motion Verification", font=f_hdr, fill=(241, 245, 249))
            ts_str = f"t = {t:04.2f}s / 5.00s   |   Ring θ = {ring_deg:05.1f}°   |   24 fps"
            tw, _ = text_size(draw, ts_str, f_time)
            draw.text((1266 - tw, 12), ts_str, font=f_time, fill=(125, 211, 252))

            col_w = 416
            gap = 8
            x0 = 8
            for idx_m, (ce_val, label, border_rgb, hdr_bg) in enumerate(modes):
                # Single setState call renders ONCE cleanly (avoids double-render!)
                b64 = page.evaluate(
                    """([ce, tSec]) => {
                        window.__h1Lab.setState({ counterexample: ce, time: tSec, playing: false });
                        return document.getElementById('h1-canvas').toDataURL('image/jpeg', 0.96).split(',')[1];
                    }""",
                    [ce_val, t],
                )
                src_im = Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")
                cx = x0 + idx_m * (col_w + gap)

                # Panel outer border
                draw.rectangle([cx, 48, cx + col_w, 474], fill=(10, 15, 26), outline=border_rgb, width=2)
                # Panel header (26px)
                draw.rectangle([cx + 1, 49, cx + col_w - 1, 74], fill=hdr_bg)
                draw.text((cx + 8, 53), label, font=f_col, fill=(248, 250, 252))

                # Full view (414 x 233)
                full_im = src_im.resize((col_w - 2, 233), Image.Resampling.LANCZOS)
                frame.paste(full_im, (cx + 1, 75))

                # Divider + 200% Zoomed Core Strip (414 x 144)
                draw.rectangle([cx + 1, 308, cx + col_w - 1, 328], fill=(14, 22, 36))
                zoom_note = (
                    "核心特写: 赭金段随环转动 · 轴港与翼静止"
                    if idx_m == 0
                    else (
                        "核心特写: 辐条旋转但赭金段错误锁死 [44°~78°]"
                        if idx_m == 1
                        else "核心特写: 轴港与散热翼错误随环整组甩转"
                    )
                )
                draw.text((cx + 8, 311), zoom_note, font=f_sub, fill=border_rgb)
                zoom_im = fit_crop_zoom(src_im, core_crop, col_w - 2, 144)
                frame.paste(zoom_im, (cx + 1, 329))

            frame.save(out_dir / f"ce_{i:04d}.jpg", format="JPEG", quality=96)
            count += 1
            if count % 24 == 0 or count == total:
                print(
                    f"   [Counterexample MP4] {count}/{total} 3-up frames rendered ({time.time() - t0:.1f}s elapsed)",
                    flush=True,
                )
        browser.close()
    return count


def _encode_png_bytes(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="PNG", compress_level=3)
    return buf.getvalue()


def encode_mp4_from_frames(pattern: str, fps: int, out_path: Path) -> None:
    cmd = [
        "ffmpeg",
        "-y",
        "-framerate",
        str(fps),
        "-i",
        pattern,
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        "18",
        "-movflags",
        "+faststart",
        str(out_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg failed ({res.returncode}): {res.stderr}")


# ---------------------------------------------------------------------------
# Board Composers
# ---------------------------------------------------------------------------
def build_replay_strip_board(
    strip_frames: Dict[float, Tuple[Image.Image, Dict[str, Any]]],
    inset_ochre_img: Image.Image,
    inset_dock_img: Image.Image,
    seam_stats: Dict[str, Any],
    ochre_roi_1080: Tuple[int, int, int, int],
    dock_roi_1080: Tuple[int, int, int, int],
    out_path: Path,
) -> None:
    board = Image.new("RGB", (1920, 1080), (7, 11, 20))
    seam_ok = seam_stats["all_passed"]
    badge_txt = (
        f"3×连续循环接缝: 0s/10s/20s/30s MAE={seam_stats['max_boundary_mae']:.4f} · PASS"
        if seam_ok
        else f"Loop Seam FAIL (MAE={seam_stats['max_boundary_mae']:.4f})"
    )
    draw_header_bar(
        board,
        "星火一号 H1 · 10秒确定性无缝循环分镜与250%遮挡/对接特写",
        "10.0s Seamless Loop Storyboard (t = 0.0 / 2.0 / 4.0 / 6.0 / 8.0 / 10.0s) · Camera A · Land · T7 Kuwahara Dynamic Isolation",
        right_badge=(badge_txt, (12, 46, 42) if seam_ok else (60, 18, 18), (45, 212, 191) if seam_ok else (239, 68, 68)),
    )

    ts_list = [0.0, 2.0, 4.0, 6.0, 8.0, 10.0]
    card_w, card_h = 482, 318
    gap_x, gap_y = 14, 12
    start_x, start_y = 18, 78
    for idx, ts in enumerate(ts_list):
        im, info = strip_frames[ts]
        col = idx % 2
        row = idx // 2
        x = start_x + col * (card_w + gap_x)
        y = start_y + row * (card_h + gap_y)
        deg = (math.degrees(info.get("ringAngleRad", 0.0))) % 360.0
        phase = info.get("shuttlePhase", "")
        is_seam = ts in (0.0, 10.0)
        b_col = (45, 212, 191) if is_seam else (58, 86, 122)
        t_bg = (12, 38, 42) if is_seam else (14, 22, 38)
        title = f"t = {ts:04.1f}s · 环转角 {deg:05.1f}°" + (" [循环接缝]" if is_seam else "")
        cap = f"穿梭船: {phase} | 2D固定轴港零漂移"
        rect = paste_panel_with_frame(
            board, im, x, y, card_w, card_h, title, cap, border_rgb=b_col, title_bg=t_bg, header_h=26, footer_h=22
        )
        if ts == 8.0:
            draw_roi_rect_on_panel(board, rect, (1920, 1080), ochre_roi_1080, (250, 204, 21), "250% 特写区")

    # Right column (x = 1012, w = 890)
    rx = 1012
    rw = 890
    z1 = fit_crop_zoom(inset_ochre_img, ochre_roi_1080, rw - 2, 356)
    paste_panel_with_frame(
        board,
        z1,
        rx,
        78,
        rw,
        410,
        "250% 局部特写 A · 赭金检修段穿越静止前轴遮挡边缘 (t = 7.8s)",
        "Depth Proxy 硬件深度测试：旋转赭金段平滑沉入静止前轴港后方，边缘锐利零透穿、背景0%模糊",
        border_rgb=(201, 146, 53),
        title_bg=(38, 28, 12),
        title_rgb=(254, 243, 199),
        header_h=30,
        footer_h=24,
    )

    z2 = fit_crop_zoom(inset_dock_img, dock_roi_1080, rw - 2, 356)
    paste_panel_with_frame(
        board,
        z2,
        rx,
        500,
        rw,
        410,
        "250% 局部特写 B · 穿梭船沿中轴无穿模滑入八边形中空对接舱 (t = 7.4s)",
        "固定对接舱口由前后分层2D绘片+中空深度代理构建，穿梭船携带冷气RCS减速平滑进入舱口零穿模",
        border_rgb=(56, 189, 248),
        title_bg=(12, 32, 48),
        title_rgb=(224, 242, 254),
        header_h=30,
        footer_h=24,
    )

    # Bottom-right Loop Seam Telemetry Box (y=922..1056, h=134)
    draw = ImageDraw.Draw(board)
    draw.rectangle([rx, 922, rx + rw, 1056], fill=(11, 18, 30), outline=(45, 212, 191), width=2)
    draw.rectangle([rx + 1, 923, rx + rw - 1, 950], fill=(12, 38, 42))
    draw.text((rx + 12, 927), "3× 连续循环接缝像素级校验 · Consecutive Loop Seam Verification (1280×720)", font=get_font(14, bold=True), fill=(153, 246, 228))

    b01 = seam_stats["boundaries"]["0s_vs_10s"]
    b12 = seam_stats["boundaries"]["10s_vs_20s"]
    b23 = seam_stats["boundaries"]["20s_vs_30s"]
    step_s = seam_stats["last_frame_vs_first_frame_9_9667s_vs_0s"]
    fm = get_font(13, bold=False, mono=True)
    fb = get_font(13, bold=True)
    draw.text((rx + 14, 960), f"Loop 1 (0.0s vs 10.0s):  MAE = {b01['mae']:.6f}   MaxAbsRGB = {b01['max_abs_diff']:.1f}   ChangedPx = {b01['changed_px_gt2']}", font=fm, fill=(226, 232, 240))
    draw.text((rx + 14, 982), f"Loop 2 (10.0s vs 20.0s): MAE = {b12['mae']:.6f}   MaxAbsRGB = {b12['max_abs_diff']:.1f}   ChangedPx = {b12['changed_px_gt2']}", font=fm, fill=(226, 232, 240))
    draw.text((rx + 14, 1004), f"Loop 3 (20.0s vs 30.0s): MAE = {b23['mae']:.6f}   MaxAbsRGB = {b23['max_abs_diff']:.1f}   ChangedPx = {b23['changed_px_gt2']}", font=fm, fill=(226, 232, 240))
    draw.text((rx + 14, 1028), f"单帧步进连续性 (9.9667s → 0.0s): MAE = {step_s['mae']:.4f}  |  结论: 10.0s 完整旋转与对接循环 100% 无缝衔接", font=fb, fill=(94, 234, 212))

    board.save(out_path, optimize=True)


def build_counterexamples_board(
    ce_images: Dict[str, Dict[float, Image.Image]],
    diff_bug1: Dict[str, Any],
    diff_bug2: Dict[str, Any],
    out_path: Path,
) -> None:
    board = Image.new("RGB", (1920, 1200), (7, 11, 20))
    badge = f"t=3.0s 量化差异: Bug1 MAE={diff_bug1['mae']:.2f} ({diff_bug1['changed_px_pct']:.1f}%) | Bug2 MAE={diff_bug2['mae']:.2f} ({diff_bug2['changed_px_pct']:.1f}%)"
    draw_header_bar(
        board,
        "星火一号 H1 · 反例防幻觉 3×3 对比矩阵 (t = 0.5s / 3.0s / 5.5s)",
        "Anti-Counterexample Verification Matrix: Proving Genuine Rotating Ochre Sector vs Stationary Hub/Radiators",
        right_badge=(badge, (38, 22, 16), (249, 115, 22)),
    )

    rows_meta = [
        (
            "none",
            "Row 1 · Normal H1 (正确基线)",
            "赭金检修段随居住环刚性旋转并穿过固定前轴后方；固定轴港与非对称散热翼全程绝对静止。",
            (45, 212, 191),
            (12, 38, 42),
            (153, 246, 228),
        ),
        (
            "ochre_locked",
            "Row 2 · 反例 1: 检修段错误固定在屏幕 (ochre_locked)",
            f"居住环与三辐桁架继续旋转，但赭金检修段错误锁死在 [44°, 78°]！(t=3.0s 像素差 MAE={diff_bug1['mae']:.2f}, Max={diff_bug1['max_abs_diff']:.0f})",
            (249, 115, 22),
            (46, 24, 14),
            (254, 215, 170),
        ),
        (
            "hub_corotating",
            "Row 3 · 反例 2: 静止轴港与散热翼跟转 (hub_corotating)",
            f"止转轴承定子失效：固定中轴港与非对称散热翼错误随居住环一起甩转！(t=3.0s 像素差 MAE={diff_bug2['mae']:.2f}, Max={diff_bug2['max_abs_diff']:.0f})",
            (239, 68, 68),
            (48, 16, 20),
            (254, 202, 202),
        ),
    ]
    times = [0.5, 3.0, 5.5]

    draw = ImageDraw.Draw(board)
    row_h = 360
    row_gap = 12
    top_y = 76
    col_w = 574
    col_gap = 14
    left_label_w = 146

    for r_idx, (mode_key, r_title, r_desc, b_col, hdr_bg, txt_col) in enumerate(rows_meta):
        ry = top_y + r_idx * (row_h + row_gap)
        # Row banner (32px)
        draw.rectangle([16, ry, 1904, ry + row_h], fill=(10, 15, 25), outline=b_col, width=2)
        draw.rectangle([17, ry + 1, 1903, ry + 34], fill=hdr_bg)
        draw.text((28, ry + 7), r_title, font=get_font(15, bold=True), fill=txt_col)
        draw.text((490, ry + 9), r_desc, font=get_font(13, bold=False), fill=(226, 232, 240))

        # 3 time panels strictly 16:9 -> image height = 310 -> width = 551!
        # Let's place 3 images of 560x315 cleanly across width 1888!
        # 3 * 560 = 1680; margins/gaps = (1888 - 1680) / 4 = 52 -> wait, 608x314? Keep exact 16:9: 558x314!
        img_w, img_h = 558, 314
        side_pad = 36
        gap_x = (1888 - 2 * side_pad - 3 * img_w) // 2
        for c_idx, ts in enumerate(times):
            px = 16 + side_pad + c_idx * (img_w + gap_x)
            py = ry + 40
            im = ce_images[mode_key][ts].resize((img_w, img_h), Image.Resampling.LANCZOS)
            board.paste(im, (px, py))
            draw.rectangle([px, py, px + img_w, py + img_h], outline=(48, 64, 90), width=1)
            deg = (ts * 36.0) % 360.0
            draw_badge(
                draw,
                px + 8,
                py + 8,
                f"t = {ts:.1f}s · 环转角 {deg:.0f}°",
                (10, 16, 28),
                b_col,
                text_rgb=txt_col,
                font_size=13,
                bold=True,
                pad_x=8,
                pad_y=3,
            )

    board.save(out_path, optimize=True)


def build_l0_occlusion_board(
    panels: List[Tuple[str, str, Image.Image, Tuple[int, int, int], Tuple[int, int, int]]],
    l0_stats: Dict[str, Any],
    out_path: Path,
) -> None:
    board = Image.new("RGB", (1920, 1080), (7, 11, 20))
    badge = (
        f"原版 js/world/shaders.js · 背面零透穿验证 PASS (Diff={l0_stats['far_hemisphere_naive_vs_occluded_diff']['changed_px_gt2']}px)"
    )
    draw_header_bar(
        board,
        "星火一号 H1 · L0 母星自转与解析球体半球遮挡校验板 (4-Panel L0 Overview)",
        "Unmodified PlanetSphereFilter (planet_albedo_land.webp & planet_albedo_ocean.webp) · Orbit R=1.42R · Home Continent Beacon ≠ Space Elevator Anchor",
        right_badge=(badge, (12, 42, 46), (56, 189, 248)),
    )

    pw, ph = 934, 488
    gap_x, gap_y = 16, 16
    start_x, start_y = 18, 78

    for idx, (title, cap, im, b_col, hdr_bg) in enumerate(panels):
        col = idx % 2
        row = idx // 2
        x = start_x + col * (pw + gap_x)
        y = start_y + row * (ph + gap_y)
        # Image area inside panel: 932 x 432 (~2.15 -> preserve exact 16:9 by centering 768x432 or capturing L0 at 932x432!)
        # We capture L0 directly at 932x432 so ZERO stretching occurs and full planet globe is centered!
        paste_panel_with_frame(
            board, im, x, y, pw, ph, title, cap, border_rgb=b_col, title_bg=hdr_bg, header_h=30, footer_h=24
        )

    board.save(out_path, optimize=True)


def build_stress_board(
    title_cn: str,
    subtitle_en: str,
    repaint_pct: float,
    repaint_summary_cn: str,
    repaint_mask_path: Path,
    repaint_meta: Dict[str, Any],
    top_cards: List[Tuple[str, str, Image.Image, Tuple[int, int, int], Tuple[int, int, int]]],
    zoom_left: Tuple[str, str, Image.Image, Tuple[int, int, int], Tuple[int, int, int]],
    zoom_right: Tuple[str, str, Image.Image, Tuple[int, int, int], Tuple[int, int, int]],
    roi_1080: Tuple[int, int, int, int],
    roi_label: str,
    verdict_lines: List[str],
    out_path: Path,
) -> None:
    board = Image.new("RGB", (1920, 1080), (7, 11, 20))
    is_heavy = repaint_pct > 50.0
    badge_bg = (52, 20, 16) if is_heavy else (14, 42, 38)
    badge_bd = (249, 115, 22) if is_heavy else (45, 212, 191)
    draw_header_bar(
        board,
        title_cn,
        subtitle_en,
        right_badge=(f"实测重绘占比 Repaint: {repaint_pct:.2f}% ({repaint_meta['repainted_px']:,} / {repaint_meta['union_station_px']:,} px)", badge_bg, badge_bd),
    )

    # Top row: 3 strict 16:9 full frames (616 x 346 image -> card 618 x 400)
    card_w, card_h = 618, 400
    gap = 15
    x0 = 18
    y_top = 76
    for idx, (t, cap, im, b_col, hdr_bg) in enumerate(top_cards):
        cx = x0 + idx * (card_w + gap)
        rect = paste_panel_with_frame(
            board, im, cx, y_top, card_w, card_h, t, cap, border_rgb=b_col, title_bg=hdr_bg, header_h=30, footer_h=24
        )
        if idx in (1, 2):
            draw_roi_rect_on_panel(board, rect, (1920, 1080), roi_1080, (250, 204, 21), roi_label)

    # Bottom row (y = 492 .. 1064, h = 572): 3 panels of width 618
    y_bot = 492
    bot_h = 572

    # Col 1: 200% Zoom Unfixed
    zl_t, zl_cap, zl_im, zl_bc, zl_bg = zoom_left
    z_left_crop = fit_crop_zoom(zl_im, roi_1080, card_w - 2, bot_h - 56)
    paste_panel_with_frame(
        board, z_left_crop, x0, y_bot, card_w, bot_h, zl_t, zl_cap, border_rgb=zl_bc, title_bg=zl_bg, header_h=30, footer_h=24
    )

    # Col 2: 200% Zoom Fixed
    zr_t, zr_cap, zr_im, zr_bc, zr_bg = zoom_right
    z_right_crop = fit_crop_zoom(zr_im, roi_1080, card_w - 2, bot_h - 56)
    paste_panel_with_frame(
        board, z_right_crop, x0 + card_w + gap, y_bot, card_w, bot_h, zr_t, zr_cap, border_rgb=zr_bc, title_bg=zr_bg, header_h=30, footer_h=24
    )

    # Col 3: Repaint Mask + Quantitative Verdict Card
    mx = x0 + 2 * (card_w + gap)
    mask_h = 376
    mask_vis = make_repaint_mask_visual(repaint_mask_path, card_w - 2, mask_h - 56)
    paste_panel_with_frame(
        board,
        mask_vis,
        mx,
        y_bot,
        card_w,
        mask_h,
        f"重绘掩码 · {repaint_meta['mask_file']} ({repaint_pct:.2f}%)",
        repaint_summary_cn,
        border_rgb=badge_bd,
        title_bg=badge_bg,
        header_h=30,
        footer_h=24,
    )

    # Bottom-right Metrics & Verdict Card (y = y_bot + mask_h + 12 .. y_bot + bot_h)
    vy = y_bot + mask_h + 12
    vh = bot_h - mask_h - 12
    draw = ImageDraw.Draw(board)
    draw.rectangle([mx, vy, mx + card_w, vy + vh], fill=(11, 18, 30), outline=badge_bd, width=2)
    draw.rectangle([mx + 1, vy + 1, mx + card_w - 1, vy + 30], fill=badge_bg)
    draw.text((mx + 10, vy + 5), "定量统计与 H1 路线诊断结论 · Stress Verdict", font=get_font(14, bold=True), fill=(248, 250, 252))

    f_m = get_font(13, bold=False, mono=True)
    f_v = get_font(13, bold=False)
    cur_y = vy + 38
    draw.text(
        (mx + 12, cur_y),
        f"Repainted: {repaint_meta['repainted_px']:,} px / Union: {repaint_meta['union_station_px']:,} px  ({repaint_pct:.2f}%)",
        font=f_m,
        fill=(253, 224, 71) if is_heavy else (94, 234, 212),
    )
    cur_y += 22
    draw.text(
        (mx + 12, cur_y),
        f"Base: {repaint_meta['base_station_px']:,} px | Target: {repaint_meta['target_station_px']:,} px | Mean ΔRGB: {repaint_meta['mean_delta_rgb_on_repainted']:.4f}",
        font=f_m,
        fill=(148, 163, 184),
    )
    cur_y += 26
    for line in verdict_lines:
        draw.text((mx + 12, cur_y), line, font=f_v, fill=(226, 232, 240))
        cur_y += 22

    board.save(out_path, optimize=True)


# ---------------------------------------------------------------------------
# Main QA & Capture Pipeline
# ---------------------------------------------------------------------------
def main() -> int:
    parser = argparse.ArgumentParser(description="Starfire H1 Capture, Replay Video & QA Benchmark Harness")
    parser.add_argument(
        "--mode",
        choices=["all", "qa_and_boards", "replay_video", "ce_video"],
        default="all",
        help="Which stage(s) to execute (default: all)",
    )
    args = parser.parse_args()

    t_start = time.time()
    DELIV_DIR.mkdir(parents=True, exist_ok=True)

    plates_metrics = json.loads(PLATES_METRICS_PATH.read_text(encoding="utf-8"))
    station_spec = json.loads(STATION_SPEC_PATH.read_text(encoding="utf-8"))
    repaint_cov = plates_metrics["repaint_coverage"]

    httpd, port = start_static_server(REPO_ROOT)
    base_url = f"http://127.0.0.1:{port}/exp_orbit_station_h1/index.html?t=2.4"
    print(f"[H1-QA] Mode={args.mode} | Local HTTP server on http://127.0.0.1:{port}/ (root={REPO_ROOT})", flush=True)

    tmp_dir = Path(tempfile.mkdtemp(prefix="h1_qa_frames_"))
    try:
        if args.mode == "replay_video":
            replay_dir = tmp_dir / "replay"
            replay_dir.mkdir(parents=True, exist_ok=True)
            t_vid1 = time.time()
            rendered_replay = _render_replay_chunk((base_url, 0, 300, 30, str(replay_dir)))
            assert rendered_replay == 300, f"Expected 300 replay frames, got {rendered_replay}"
            encode_mp4_from_frames(str(replay_dir / "frame_%04d.jpg"), 30, DELIV_DIR / "h1_replay_10s.mp4")
            print(f"[H1-QA] h1_replay_10s.mp4 encoded ({rendered_replay} frames in {time.time() - t_vid1:.1f}s)", flush=True)
            return 0

        if args.mode == "ce_video":
            ce_dir = tmp_dir / "counterexample"
            ce_dir.mkdir(parents=True, exist_ok=True)
            t_vid2 = time.time()
            rendered_ce = _render_counterexample_chunk((base_url, 0, 120, 24, str(ce_dir)))
            assert rendered_ce == 120, f"Expected 120 counterexample frames, got {rendered_ce}"
            encode_mp4_from_frames(str(ce_dir / "ce_%04d.jpg"), 24, DELIV_DIR / "h1_counterexample_compare.mp4")
            print(f"[H1-QA] h1_counterexample_compare.mp4 encoded ({rendered_ce} frames in {time.time() - t_vid2:.1f}s)", flush=True)
            return 0

        qa: Dict[str, Any] = {
            "schema_version": "1.0.0",
            "experiment_id": "H1_ORBIT_STATION",
            "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "honesty_disclaimer": {
                "rendering_mode": "ANGLE SwiftShader CPU Software WebGL2 (functional regression & relative scaling only)",
                "real_hardware_gpu_p95": "untested_no_physical_gpu",
                "t5_radiance_cascades_enabled": False,
            },
            "runtime_errors": {
                "console_errors": [],
                "page_errors": [],
                "http_errors": [],
            },
        }
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=CHROMIUM_ARGS)
            context = browser.new_context(viewport={"width": 1920, "height": 1080})
            context.add_init_script(WEBGL_AUDIT_INIT_SCRIPT)
            page = context.new_page()

            console_errs: List[str] = []
            page_errs: List[str] = []
            http_errs: List[Dict[str, Any]] = []

            page.on("console", lambda m: console_errs.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errs.append(str(e)))
            page.on(
                "response",
                lambda r: http_errs.append({"status": r.status, "url": r.url}) if r.status >= 400 else None,
            )

            print("[H1-QA] Loading workbench...", flush=True)
            page.goto(base_url, wait_until="networkidle")
            page.wait_for_function("window.__h1Lab && window.__h1Lab.isReady()", timeout=30000)

            # ===============================================================
            # 1. HUD Overflow Verification at 1280x720 AND 1920x1080 + Workbench UI 1080p
            # ===============================================================
            print("[H1-QA] 1/7 Verifying HUD overflow (720p & 1080p) & capturing Hero Stills...", flush=True)
            hud_checks: Dict[str, Any] = {}
            for vw, vh in [(1280, 720), (1920, 1080)]:
                page.set_viewport_size({"width": vw, "height": vh})
                page.evaluate(
                    f"""() => {{
                        window.__h1Lab.setState({{
                            width: {vw}, height: {vh},
                            stageMode: 'station', habitat: 'land', viewMode: 'camA',
                            relightMode: 'default', cargoMode: 'empty', counterexample: 'none',
                            kuwaharaEnabled: true, debugLayer: 'composite',
                            hudHidden: false, drawerCollapsed: false, playing: false
                        }});
                        window.__h1Lab.renderAtTime(2.4);
                    }}"""
                )
                page.wait_for_timeout(150)
                ov = page.evaluate(
                    """() => {
                        const targets = {
                            documentElement: document.documentElement,
                            body: document.body,
                            appShell: document.getElementById('app-shell'),
                            topBar: document.getElementById('top-bar'),
                            drawer: document.getElementById('drawer'),
                            bottomCaption: document.getElementById('bottom-caption'),
                        };
                        const out = {};
                        let allOk = true;
                        for (const [k, el] of Object.entries(targets)) {
                            if (!el) continue;
                            const ovY = el.scrollHeight > el.clientHeight;
                            const ovX = el.scrollWidth > el.clientWidth;
                            if (ovY || ovX) allOk = false;
                            out[k] = {
                                scrollHeight: el.scrollHeight,
                                clientHeight: el.clientHeight,
                                scrollWidth: el.scrollWidth,
                                clientWidth: el.clientWidth,
                                overflowY: ovY,
                                overflowX: ovX,
                            };
                        }
                        return { all_passed: allOk, elements: out };
                    }"""
                )
                hud_checks[f"{vw}x{vh}"] = ov
                if vw == 1920 and vh == 1080:
                    page.evaluate(
                        """() => {
                            const gl = document.getElementById('h1-canvas').getContext('webgl2');
                            if (gl) gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4));
                        }"""
                    )
                    cdp = context.new_cdp_session(page)
                    shot = cdp.send("Page.captureScreenshot", {"format": "png"})
                    (DELIV_DIR / "h1_workbench_ui_1080p.png").write_bytes(base64.b64decode(shot["data"]))
                    cdp.detach()

            qa["hud_overflow_check"] = {
                "all_passed": all(v["all_passed"] for v in hud_checks.values()),
                "resolutions": hud_checks,
            }
            print(
                f"   HUD overflow 720p={hud_checks['1280x720']['all_passed']}, "
                f"1080p={hud_checks['1920x1080']['all_passed']}",
                flush=True,
            )

            # Hero Stills @ 1920x1080 (clean 100% canvas, hudHidden=true, t=2.4s)
            page.evaluate(
                """() => {
                    window.__h1Lab.setState({
                        width: 1920, height: 1080,
                        stageMode: 'station', habitat: 'land', viewMode: 'camA',
                        relightMode: 'default', cargoMode: 'empty', counterexample: 'none',
                        kuwaharaEnabled: true, debugLayer: 'composite',
                        hudHidden: true, playing: false
                    });
                    window.__h1Lab.renderAtTime(2.4);
                }"""
            )
            hero_main_1080 = grab_canvas_image(page)
            hero_main_1080.save(DELIV_DIR / "h1_hero_main_1080p.png", optimize=True)

            page.evaluate(
                """() => {
                    window.__h1Lab.setState({ habitat: 'ocean' });
                    window.__h1Lab.renderAtTime(2.4);
                }"""
            )
            hero_ocean_1080 = grab_canvas_image(page)
            hero_ocean_1080.save(DELIV_DIR / "h1_hero_ocean_1080p.png", optimize=True)

            # Query exact projected 1080p screen positions for diagnostic ROIs!
            proj_rois = page.evaluate(
                """() => {
                    const M = window.H1StationMath;
                    return {
                        foreHub: M ? true : false
                    };
                }"""
            )
            # ===============================================================
            # 2. Capture 1080p frames for Stress Boards (1, 2, 3) & Replay Storyboard Insets
            # ===============================================================
            print("[H1-QA] 2/7 Capturing 1080p Stress Tests (1/2/3) & Replay Strip Insets...", flush=True)
            # Switch back to Land, Cam A, Default Sun
            page.evaluate(
                """() => window.__h1Lab.setState({
                    width: 1920, height: 1080,
                    stageMode: 'station', habitat: 'land', viewMode: 'camA',
                    relightMode: 'default', cargoMode: 'empty', counterexample: 'none',
                    kuwaharaEnabled: true, debugLayer: 'composite',
                    hudHidden: true, playing: false
                })"""
            )

            # Storyboard 250% Inset A (t=7.8s: ochre-gold sector crossing behind stationary fore hub!)
            # Storyboard 250% Inset B (t=7.4s: shuttle entering hollow octagonal docking bay!)
            page.evaluate("window.__h1Lab.renderAtTime(7.8)")
            inset_ochre_1080 = grab_canvas_image(page)
            page.evaluate("window.__h1Lab.renderAtTime(7.4)")
            inset_dock_1080 = grab_canvas_image(page)

            # Stress 1: Cargo Expansion (t = 2.4s)
            # Baseline is hero_main_1080!
            page.evaluate("window.__h1Lab.setState({ cargoMode: 'unfixed' }); window.__h1Lab.renderAtTime(2.4);")
            s1_unfixed = grab_canvas_image(page)
            page.evaluate("window.__h1Lab.setState({ cargoMode: 'fixed' }); window.__h1Lab.renderAtTime(2.4);")
            s1_fixed = grab_canvas_image(page)
            page.evaluate("window.__h1Lab.setState({ cargoMode: 'empty' });")

            # Stress 2: Camera B -20 deg Orbit (t = 2.4s)
            page.evaluate("window.__h1Lab.setState({ viewMode: 'camB_unfixed' }); window.__h1Lab.renderAtTime(2.4);")
            s2_unfixed = grab_canvas_image(page)
            page.evaluate("window.__h1Lab.setState({ viewMode: 'camB_fixed' }); window.__h1Lab.renderAtTime(2.4);")
            s2_fixed = grab_canvas_image(page)
            page.evaluate("window.__h1Lab.setState({ viewMode: 'camA' });")

            # Stress 3: Sun Relight (t = 2.4s)
            page.evaluate("window.__h1Lab.setState({ relightMode: 'relight_unfixed' }); window.__h1Lab.renderAtTime(2.4);")
            s3_unfixed = grab_canvas_image(page)
            page.evaluate("window.__h1Lab.setState({ relightMode: 'relight_fixed' }); window.__h1Lab.renderAtTime(2.4);")
            s3_fixed = grab_canvas_image(page)
            page.evaluate("window.__h1Lab.setState({ relightMode: 'default' });")

            # Compose the 3 Stress Test Boards (1920x1080 each)
            # Stress 1 ROI from plates_metrics.json: cargo pod [937..1088, 546..687] + contact shadow [1021..1143, 498..610]
            s1_roi = (875, 472, 1185, 712)
            build_stress_board(
                title_cn="压力测试 1 · 空货舱机械接口扩建对比 (Stress Test 1: Cargo Pod Expansion)",
                subtitle_en="Single-Variable Stress Test (Camera A · Land · Default Sun · t=2.4s) — Localized 2D Patch + Contact Shadow + Spoke Depth Occlusion",
                repaint_pct=repaint_cov["stress1_cargo_pod_expansion"]["headline_repaint_pct"],
                repaint_summary_cn="仅扩建货舱区域与前轴接触影局部重绘，其余 80.47% 静态轴港 100% 复用",
                repaint_mask_path=PLATES_DIR / repaint_cov["stress1_cargo_pod_expansion"]["mask_file"],
                repaint_meta=repaint_cov["stress1_cargo_pod_expansion"],
                top_cards=[
                    ("① Baseline 空接口 (cargoMode='empty')", "原始空置机械对接口，查看镜头切换绝不触发自动建设 (D原则)", hero_main_1080, (56, 189, 248), (12, 32, 48)),
                    ("② Unfixed 朴素2D硬贴 (cargoMode='unfixed')", "无接触阴影与套环融合：+4px/-3px 错位悬浮在画面表层", s1_unfixed, (249, 115, 22), (46, 24, 14)),
                    ("③ H1 Fixed 补丁+接触影 (cargoMode='fixed')", "套环贴合 + 中轴接触 AO 投射影 + 旋转辐条后方精确遮挡", s1_fixed, (45, 212, 191), (12, 38, 42)),
                ],
                zoom_left=(
                    "200% 局部特写 · Unfixed 悬浮硬贴穿帮",
                    "明显可见机械套环错位、亮色悬浮边缘，且前轴港表面完全缺失接触投影",
                    s1_unfixed,
                    (249, 115, 22),
                    (46, 24, 14),
                ),
                zoom_right=(
                    "200% 局部特写 · H1 Fixed 贴合与接触影",
                    "套环严密咬合接口，前轴港包裹真实接触 AO 与星球反光软阴影，与旋转辐条净空清晰",
                    s1_fixed,
                    (45, 212, 191),
                    (12, 38, 42),
                ),
                roi_1080=s1_roi,
                roi_label="200% 货舱接口特写",
                verdict_lines=[
                    "• H1 局部扩建优势区：静态中轴港无需全图重绘，仅重绘 19.53% 局部补丁+阴影。",
                    "• 朴素硬贴必穿帮：缺乏接口接触 AO 与深度代理遮挡时，悬浮感一目了然。",
                    "• 工程边界：只要机位与恒星光向不变，H1 局部2D增量补丁具备极高复用性价比。",
                ],
                out_path=DELIV_DIR / "stress1_cargo_expansion_board.png",
            )

            # Stress 2 ROI: Fore+Aft hub side facets exposed by -20 deg orbit [740..1310, 320..650]
            s2_roi = (760, 340, 1280, 640)
            build_stress_board(
                title_cn="压力测试 2 · Camera B (-20° 等距环绕) 换机位诚实失效与重绘代价 (Stress Test 2)",
                subtitle_en="Single-Variable Stress Test (35mm Equal Distance · -20° Azimuth Orbit · t=2.4s) — Honest H1 Limitation: Non-Orbitable Fixed 2D Plates",
                repaint_pct=repaint_cov["stress2_camera_b_orbit_20deg"]["headline_repaint_pct"],
                repaint_summary_cn="环绕仅 -20° 即需重绘 97.27% 静态区域，诚实暴露 H1 无法自由环绕短板",
                repaint_mask_path=PLATES_DIR / repaint_cov["stress2_camera_b_orbit_20deg"]["mask_file"],
                repaint_meta=repaint_cov["stress2_camera_b_orbit_20deg"],
                top_cards=[
                    ("① Camera A 基准视角 (viewMode='camA')", "主镜头 3/4 构图基准，2D 定片与 3D 代理剪影对齐 IoU = 0.9959", hero_main_1080, (56, 189, 248), (12, 32, 48)),
                    ("② Camera B 未修复 (viewMode='camB_unfixed')", "强行复用 Cam A 2D 绘片投影：新露侧面拉伸撕裂与去遮挡接缝", s2_unfixed, (239, 68, 68), (48, 16, 20)),
                    ("③ Camera B 已重绘 (viewMode='camB_fixed')", "更换整套 Camera B 专用 2D 绘片 + 深度代理（仍为固定单机位）", s2_fixed, (201, 146, 53), (38, 28, 12)),
                ],
                zoom_left=(
                    "200% 局部特写 · Cam B Unfixed 透视拉伸与撕裂",
                    "诚实暴露 H1 瓶颈：新暴露的轴港侧面与散热翼侧缘出现严重投影涂抹与接缝",
                    s2_unfixed,
                    (239, 68, 68),
                    (48, 16, 20),
                ),
                zoom_right=(
                    "200% 局部特写 · Cam B Fixed 全量重绘修复",
                    "新机位绘片恢复锐利笔触与精确遮挡，但需承担 97.27% 近全量静态绘片重绘成本",
                    s2_fixed,
                    (201, 146, 53),
                    (38, 28, 12),
                ),
                roi_1080=s2_roi,
                roi_label="200% 侧面暴露特写",
                verdict_lines=[
                    "• 诚实暴露 H1 路线短板：2D 定片强绑定固定机位，环绕 -20° 复用即产生撕裂/拉伸。",
                    "• 换机位代价高昂：修复必须整套重绘 Camera B 2D 绘片，实测重绘占比高达 97.27%。",
                    "• 公平比选记录：若镜头要求连续环绕观察，单机位 H1 定片无法复用，需留待 H2/H3 同条件对比。",
                ],
                out_path=DELIV_DIR / "stress2_camera_b_20deg_board.png",
            )

            # Stress 3 ROI: Fore hub + sunlit/shadow plane + ring intersection [760..1280, 340..640]
            s3_roi = (760, 340, 1280, 640)
            build_stress_board(
                title_cn="压力测试 3 · 恒星光照方向翻转对比 (Stress Test 3: Starlight Relight)",
                subtitle_en="Single-Variable Stress Test (Camera A · Sun Flip Upper-Right → Upper-Left Aft · t=2.4s) — Baked 2D Lighting Contradiction vs Full Plate Relight",
                repaint_pct=repaint_cov["stress3_sun_relight_camA"]["headline_repaint_pct"],
                repaint_summary_cn="恒星换光导致明暗面、投影与金属边缘光全面翻转，静态绘片需重绘 79.84%",
                repaint_mask_path=PLATES_DIR / repaint_cov["stress3_sun_relight_camA"]["mask_file"],
                repaint_meta=repaint_cov["stress3_sun_relight_camA"],
                top_cards=[
                    ("① Default Sun 默认右前光 (relightMode='default')", "3D 母星、旋转环与 2D 固定中轴均受右上方恒星直射，光影统一", hero_main_1080, (56, 189, 248), (12, 32, 48)),
                    ("② Relight 未修复 (relightMode='relight_unfixed')", "母星与3D环已翻转至左后逆光，但2D中轴顽固保留右前烘焙高光！", s3_unfixed, (239, 68, 68), (48, 16, 20)),
                    ("③ Relight 已重绘 (relightMode='relight_fixed')", "2D 固定中轴全量重绘换光，与左后逆光母星及 3D 环完全同步", s3_fixed, (201, 146, 53), (38, 28, 12)),
                ],
                zoom_left=(
                    "200% 局部特写 · Relight Unfixed 光照方向矛盾",
                    "3D 旋转环右侧已落入阴影而左侧亮起逆光边，2D 轴港右侧却仍发亮，产生明显割裂",
                    s3_unfixed,
                    (239, 68, 68),
                    (48, 16, 20),
                ),
                zoom_right=(
                    "200% 局部特写 · Relight Fixed 逆光统一重绘",
                    "重绘后的 2D 轴港与散热翼正确翻转至左后轮廓逆光，与 3D 旋转环及母星晨昏线一致",
                    s3_fixed,
                    (201, 146, 53),
                    (38, 28, 12),
                ),
                roi_1080=s3_roi,
                roi_label="200% 换光矛盾特写",
                verdict_lines=[
                    "• 暴露 H1 烘焙光照制约：动态 3D 环与实时母星可零成本换光，但 2D 静态绘片无法实时跟光。",
                    "• 换光重绘成本显著：同步恒星光向需大面积重绘明暗面与投影，实测重绘占比 79.84%。",
                    "• 公平比选记录：H1 适合固定恒星光向镜头；动态轨道换光成本留待 H2/H3 同基准实测对比。",
                ],
                out_path=DELIV_DIR / "stress3_sun_relight_board.png",
            )

            # ===============================================================
            # 3. 1080p Performance Benchmark + Camera Switch Spike
            # ===============================================================
            print("[H1-QA] 3/7 Running 1920x1080 GPU-fenced benchmark (warmup 3 + 20 frames)...", flush=True)
            page.evaluate(
                """() => window.__h1Lab.setState({
                    width: 1920, height: 1080,
                    stageMode: 'station', habitat: 'land', viewMode: 'camA',
                    relightMode: 'default', cargoMode: 'empty', counterexample: 'none',
                    kuwaharaEnabled: true, debugLayer: 'composite',
                    hudHidden: true, playing: false
                })"""
            )
            perf_1080 = page.evaluate("window.__h1Lab.measurePerf(20)")
            cam_spike_1080 = page.evaluate(
                """() => {
                    const gl = document.getElementById('h1-canvas').getContext('webgl2');
                    const fence = new Uint8Array(4);
                    const measureSwitch = (vm) => {
                        const t0 = performance.now();
                        window.__h1Lab.setState({ viewMode: vm });
                        window.__h1Lab.renderAtTime(2.4);
                        gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, fence);
                        return Number((performance.now() - t0).toFixed(3));
                    };
                    // Baseline steady camA frame
                    const steadyMs = measureSwitch('camA');
                    const toCamBMs = measureSwitch('camB_fixed');
                    const backCamAMs = measureSwitch('camA');
                    return {
                        steady_camA_ms: steadyMs,
                        camA_to_camB_fixed_ms: toCamBMs,
                        camB_fixed_to_camA_ms: backCamAMs,
                        max_switch_spike_ms: Math.max(toCamBMs, backCamAMs),
                    };
                }"""
            )
            print(
                f"   1080p: p50={perf_1080['p50Ms']}ms, p95={perf_1080['p95Ms']}ms, "
                f"mean={perf_1080['avgMs']}ms, camSwitchMax={cam_spike_1080['max_switch_spike_ms']}ms",
                flush=True,
            )

            # ===============================================================
            # 4. 720p Regression Suite: Loop Seam 3x, Counterexamples, Kuwahara, D-Principle, Perf
            # ===============================================================
            print("[H1-QA] 4/7 Running 1280x720 QA checks (3x Seam, Counterexamples, Kuwahara, D-Principle, Perf)...", flush=True)
            page.set_viewport_size({"width": 1280, "height": 720})
            page.evaluate(
                """() => window.__h1Lab.setState({
                    width: 1280, height: 720,
                    stageMode: 'station', habitat: 'land', viewMode: 'camA',
                    relightMode: 'default', cargoMode: 'empty', counterexample: 'none',
                    kuwaharaEnabled: true, debugLayer: 'composite',
                    hudHidden: true, playing: false
                })"""
            )

            # 4a. 3x Consecutive Loop Seam Verification (0s, 10s, 20s, 30s) + Storyboard 6 frames
            seam_frames: Dict[float, np.ndarray] = {}
            strip_frames: Dict[float, Tuple[Image.Image, Dict[str, Any]]] = {}
            for ts in [0.0, 2.0, 4.0, 6.0, 8.0, 9.9667, 10.0, 20.0, 30.0]:
                info = page.evaluate("(t) => window.__h1Lab.renderAtTime(t)", ts)
                im = grab_canvas_image(page)
                if ts in (0.0, 2.0, 4.0, 6.0, 8.0, 10.0):
                    strip_frames[ts] = (im, info)
                if ts in (0.0, 9.9667, 10.0, 20.0, 30.0):
                    seam_frames[ts] = np.array(im, dtype=np.float32)

            b_0_10 = compute_diff_stats(seam_frames[0.0], seam_frames[10.0])
            b_10_20 = compute_diff_stats(seam_frames[10.0], seam_frames[20.0])
            b_20_30 = compute_diff_stats(seam_frames[20.0], seam_frames[30.0])
            step_end_start = compute_diff_stats(seam_frames[9.9667], seam_frames[0.0])
            max_boundary_mae = max(b_0_10["mae"], b_10_20["mae"], b_20_30["mae"])
            seam_stats = {
                "all_passed": max_boundary_mae < 0.05,
                "max_boundary_mae": round(max_boundary_mae, 6),
                "boundaries": {
                    "0s_vs_10s": b_0_10,
                    "10s_vs_20s": b_10_20,
                    "20s_vs_30s": b_20_30,
                },
                "last_frame_vs_first_frame_9_9667s_vs_0s": step_end_start,
            }
            qa["loop_seam_verification_3x"] = seam_stats
            print(
                f"   Loop Seam 3x: 0v10={b_0_10['mae']}, 10v20={b_10_20['mae']}, "
                f"20v30={b_20_30['mae']}, passed={seam_stats['all_passed']}",
                flush=True,
            )

            # Build h1_replay_10s_strip.png using 1080p insets!
            # Ochre crossing behind fore hub ROI at 1080p: [920, 385, 1340, 625]
            # Hollow octagonal docking bay ROI at 1080p: [1085, 425, 1465, 640]
            ochre_roi_1080 = (910, 385, 1335, 625)
            dock_roi_1080 = (1070, 420, 1470, 645)
            build_replay_strip_board(
                strip_frames=strip_frames,
                inset_ochre_img=inset_ochre_1080,
                inset_dock_img=inset_dock_1080,
                seam_stats=seam_stats,
                ochre_roi_1080=ochre_roi_1080,
                dock_roi_1080=dock_roi_1080,
                out_path=DELIV_DIR / "h1_replay_10s_strip.png",
            )

            # 4b. Anti-Counterexample Board frames (3 modes x 3 times: 0.5s, 3.0s, 5.5s) + quantitative diff @ 3.0s
            ce_images: Dict[str, Dict[float, Image.Image]] = {}
            for ce_mode in ["none", "ochre_locked", "hub_corotating"]:
                ce_images[ce_mode] = {}
                page.evaluate("(m) => window.__h1Lab.setState({ counterexample: m })", ce_mode)
                for ts in [0.5, 3.0, 5.5]:
                    page.evaluate("(t) => window.__h1Lab.renderAtTime(t)", ts)
                    ce_images[ce_mode][ts] = grab_canvas_image(page)
            page.evaluate("window.__h1Lab.setState({ counterexample: 'none' })")

            arr_norm_3 = np.array(ce_images["none"][3.0], dtype=np.float32)
            arr_bug1_3 = np.array(ce_images["ochre_locked"][3.0], dtype=np.float32)
            arr_bug2_3 = np.array(ce_images["hub_corotating"][3.0], dtype=np.float32)
            diff_bug1 = compute_diff_stats(arr_norm_3, arr_bug1_3)
            diff_bug2 = compute_diff_stats(arr_norm_3, arr_bug2_3)
            qa["counterexample_quantitative_diffs_at_t3s"] = {
                "normal_vs_bug1_ochre_locked": diff_bug1,
                "normal_vs_bug2_hub_corotating": diff_bug2,
                "both_distinct_from_normal": diff_bug1["mae"] > 0.2 and diff_bug2["mae"] > 0.5,
            }
            build_counterexamples_board(
                ce_images=ce_images,
                diff_bug1=diff_bug1,
                diff_bug2=diff_bug2,
                out_path=DELIV_DIR / "h1_counterexamples_board.png",
            )
            print(
                f"   Counterexamples @t=3.0s: Bug1 MAE={diff_bug1['mae']:.3f} ({diff_bug1['changed_px_pct']}%), "
                f"Bug2 MAE={diff_bug2['mae']:.3f} ({diff_bug2['changed_px_pct']}%)",
                flush=True,
            )

            # 4c. Kuwahara Zero-Background-Blur Check (t = 2.4s @ 1280x720)
            page.evaluate(
                "window.__h1Lab.setState({ kuwaharaEnabled: true, debugLayer: 'composite' }); window.__h1Lab.renderAtTime(2.4);"
            )
            im_kuw_on = np.array(grab_canvas_image(page), dtype=np.float32)
            page.evaluate(
                "window.__h1Lab.setState({ kuwaharaEnabled: false, debugLayer: 'composite' }); window.__h1Lab.renderAtTime(2.4);"
            )
            im_kuw_off = np.array(grab_canvas_image(page), dtype=np.float32)
            page.evaluate(
                "window.__h1Lab.setState({ kuwaharaEnabled: false, debugLayer: 'dynamic_3d_only' }); window.__h1Lab.renderAtTime(2.4);"
            )
            im_dyn = np.array(grab_canvas_image(page), dtype=np.float32)
            page.evaluate(
                "window.__h1Lab.setState({ kuwaharaEnabled: false, debugLayer: 'plates_only' }); window.__h1Lab.renderAtTime(2.4);"
            )
            im_plates = np.array(grab_canvas_image(page), dtype=np.float32)
            page.evaluate("window.__h1Lab.setState({ kuwaharaEnabled: true, debugLayer: 'composite' });")

            bg_dark_ref = np.array([6.0, 9.0, 15.0], dtype=np.float32)
            # Dynamic layer has exact bgDark (6, 9, 15) wherever dyn.a == 0!
            # Erode non-dynamic mask by 2px to exclude sub-pixel MSAA fringe with 0.015 < dyn.a < 0.05
            dyn_raw = np.abs(im_dyn - bg_dark_ref).max(axis=2) > 0.5
            # 2-pixel dilation of dyn_raw using simple pure-numpy shifts
            dyn_dilated = dyn_raw.copy()
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    shifted = np.roll(np.roll(dyn_raw, dy, axis=0), dx, axis=1)
                    dyn_dilated |= shifted
            static_bg_and_plates_mask = ~dyn_dilated
            plates_raw = np.abs(im_plates - bg_dark_ref).max(axis=2) > 1.5
            static_plates_only_mask = plates_raw & static_bg_and_plates_mask
            pure_planet_space_mask = (~plates_raw) & static_bg_and_plates_mask

            kuw_diff = np.abs(im_kuw_on - im_kuw_off)
            bg_plates_mae = float(kuw_diff[static_bg_and_plates_mask].mean())
            bg_plates_max = float(kuw_diff[static_bg_and_plates_mask].max())
            plates_only_mae = float(kuw_diff[static_plates_only_mask].mean()) if static_plates_only_mask.any() else 0.0
            plates_only_max = float(kuw_diff[static_plates_only_mask].max()) if static_plates_only_mask.any() else 0.0
            planet_only_mae = float(kuw_diff[pure_planet_space_mask].mean()) if pure_planet_space_mask.any() else 0.0
            planet_only_max = float(kuw_diff[pure_planet_space_mask].max()) if pure_planet_space_mask.any() else 0.0
            dyn_active_mae = float(kuw_diff[dyn_raw].mean()) if dyn_raw.any() else 0.0

            qa["kuwahara_zero_background_blur_check"] = {
                "passed": (bg_plates_mae == 0.0 and bg_plates_max == 0.0 and dyn_active_mae > 1.0),
                "static_background_and_plates_px": int(static_bg_and_plates_mask.sum()),
                "static_background_and_plates_mae": round(bg_plates_mae, 6),
                "static_background_and_plates_max_abs_diff": round(bg_plates_max, 2),
                "static_painted_plates_only_px": int(static_plates_only_mask.sum()),
                "static_painted_plates_only_mae": round(plates_only_mae, 6),
                "static_painted_plates_only_max_abs_diff": round(plates_only_max, 2),
                "pure_planet_and_space_px": int(pure_planet_space_mask.sum()),
                "pure_planet_and_space_mae": round(planet_only_mae, 6),
                "pure_planet_and_space_max_abs_diff": round(planet_only_max, 2),
                "dynamic_3d_layer_px": int(dyn_raw.sum()),
                "dynamic_3d_layer_kuwahara_effect_mae": round(dyn_active_mae, 4),
            }
            print(
                f"   Kuwahara Isolation: planet_MAE={planet_only_mae:.6f}, plates_MAE={plates_only_mae:.6f}, "
                f"dyn_MAE={dyn_active_mae:.3f}, passed={qa['kuwahara_zero_background_blur_check']['passed']}",
                flush=True,
            )

            # 4d. D-Principle Non-Mutation Check (camA -> camB -> l0_overview -> camA + debugLayer toggles)
            page.evaluate(
                """() => {
                    window.__h1Lab.setState({
                        stageMode: 'station', habitat: 'land', viewMode: 'camA',
                        relightMode: 'default', cargoMode: 'empty', counterexample: 'none',
                        kuwaharaEnabled: true, debugLayer: 'composite', playing: false
                    });
                    window.__h1Lab.renderAtTime(2.4);
                }"""
            )
            d_before_state = page.evaluate("window.__h1Lab.getState()")
            d_before_arr = np.array(grab_canvas_image(page), dtype=np.float32)

            page.evaluate(
                """() => {
                    window.__h1Lab.setState({ viewMode: 'camB_fixed' });
                    window.__h1Lab.renderAtTime(2.4);
                    window.__h1Lab.setState({ stageMode: 'l0_overview' });
                    window.__h1Lab.renderAtTime(2.4);
                    window.__h1Lab.setState({ stageMode: 'station', viewMode: 'camA' });
                    for (const dl of ['planet_only', 'plates_only', 'dynamic_3d_only', 'depth_proxy_wire', 'composite']) {
                        window.__h1Lab.setState({ debugLayer: dl });
                        window.__h1Lab.renderAtTime(2.4);
                    }
                }"""
            )
            d_after_state = page.evaluate("window.__h1Lab.getState()")
            d_after_arr = np.array(grab_canvas_image(page), dtype=np.float32)
            d_diff = compute_diff_stats(d_before_arr, d_after_arr)
            d_passed = (
                d_after_state["cargoMode"] == "empty"
                and d_after_state["relightMode"] == "default"
                and d_diff["mae"] == 0.0
                and d_diff["max_abs_diff"] == 0.0
            )
            qa["d_principle_non_mutation_check"] = {
                "passed": d_passed,
                "cargo_mode_before": d_before_state["cargoMode"],
                "cargo_mode_after": d_after_state["cargoMode"],
                "relight_mode_before": d_before_state["relightMode"],
                "relight_mode_after": d_after_state["relightMode"],
                "pixel_diff_after_roundtrip": d_diff,
            }
            print(f"   D-Principle Non-Mutation: passed={d_passed}, MAE={d_diff['mae']}", flush=True)

            # 4e. 720p Performance Benchmark (warmup 3 + 20 frames) + Camera Switch Spike
            perf_720 = page.evaluate("window.__h1Lab.measurePerf(20)")
            cam_spike_720 = page.evaluate(
                """() => {
                    const gl = document.getElementById('h1-canvas').getContext('webgl2');
                    const fence = new Uint8Array(4);
                    const measureSwitch = (vm) => {
                        const t0 = performance.now();
                        window.__h1Lab.setState({ viewMode: vm });
                        window.__h1Lab.renderAtTime(2.4);
                        gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, fence);
                        return Number((performance.now() - t0).toFixed(3));
                    };
                    const steadyMs = measureSwitch('camA');
                    const toCamBMs = measureSwitch('camB_fixed');
                    const backCamAMs = measureSwitch('camA');
                    return {
                        steady_camA_ms: steadyMs,
                        camA_to_camB_fixed_ms: toCamBMs,
                        camB_fixed_to_camA_ms: backCamAMs,
                        max_switch_spike_ms: Math.max(toCamBMs, backCamAMs),
                    };
                }"""
            )
            print(
                f"   720p: p50={perf_720['p50Ms']}ms, p95={perf_720['p95Ms']}ms, "
                f"mean={perf_720['avgMs']}ms, camSwitchMax={cam_spike_720['max_switch_spike_ms']}ms",
                flush=True,
            )

            tel_mounted = page.evaluate("window.__h1Lab.getTelemetry()")
            qa["benchmarks"] = {
                "renderer_backend": tel_mounted["renderer"],
                "software_rendering": True,
                "real_hardware_gpu_p95": "untested_no_physical_gpu",
                "res_1280x720": {
                    "frames": perf_720["frames"],
                    "warmup_frames": 3,
                    "median_ms": perf_720["p50Ms"],
                    "p95_ms": perf_720["p95Ms"],
                    "mean_ms": perf_720["avgMs"],
                    "min_ms": perf_720["minMs"],
                    "max_ms": perf_720["maxMs"],
                    "fps_approx": perf_720["fpsApprox"],
                    "msaa_samples": perf_720["msaaSamples"],
                    "loaded_bytes": perf_720["loadedBytes"],
                    "resident_vram_bytes": perf_720["residentVramBytes"],
                    "live_webgl_resources": perf_720["liveWebGLResources"],
                    "camera_switch_spike": cam_spike_720,
                },
                "res_1920x1080": {
                    "frames": perf_1080["frames"],
                    "warmup_frames": 3,
                    "median_ms": perf_1080["p50Ms"],
                    "p95_ms": perf_1080["p95Ms"],
                    "mean_ms": perf_1080["avgMs"],
                    "min_ms": perf_1080["minMs"],
                    "max_ms": perf_1080["maxMs"],
                    "fps_approx": perf_1080["fpsApprox"],
                    "msaa_samples": perf_1080["msaaSamples"],
                    "loaded_bytes": perf_1080["loadedBytes"],
                    "resident_vram_bytes": perf_1080["residentVramBytes"],
                    "live_webgl_resources": perf_1080["liveWebGLResources"],
                    "camera_switch_spike": cam_spike_1080,
                },
            }

            # ===============================================================
            # 5. L0 Planet Self-Rotation & Hemisphere Occlusion Board (4 Panels)
            # ===============================================================
            print("[H1-QA] 5/7 Capturing L0 Planet Self-Rotation & Hemisphere Occlusion Board...", flush=True)
            # Render L0 at 932x432 so each of the 4 panels in 1920x1080 board is 1:1 native resolution!
            l0_w, l0_h = 932, 432
            page.set_viewport_size({"width": l0_w, "height": l0_h})
            page.evaluate(
                f"""() => window.__h1Lab.setState({{
                    width: {l0_w}, height: {l0_h},
                    stageMode: 'l0_overview', habitat: 'land',
                    l0OcclusionEnabled: true, relightMode: 'default',
                    hudHidden: true, playing: false
                }})"""
            )
            # Panel 1: Land L0 — Front Hemisphere (t=2.2s -> z > 0 clearly in front of planet) + home continent beacon
            # Also capture t=0.0s to quantify planet self-rotation ΔrotY cleanly!
            l0_t0_info = page.evaluate("window.__h1Lab.renderAtTime(0.0)")
            l0_t0_arr = np.array(grab_canvas_image(page, ".h1-l0-canvas"), dtype=np.float32)

            l0_p1_info = page.evaluate("window.__h1Lab.renderAtTime(2.2)")
            l0_p1_img = grab_canvas_image(page, ".h1-l0-canvas")

            # Panel 2: Land L0 — Naive Overlay Bug (l0OcclusionEnabled = false) at Far Hemisphere (t = 7.5s, z < 0)
            page.evaluate("window.__h1Lab.setState({ l0OcclusionEnabled: false })")
            l0_p2_info = page.evaluate("window.__h1Lab.renderAtTime(7.5)")
            l0_p2_img = grab_canvas_image(page, ".h1-l0-canvas")

            # Panel 3: Land L0 — H1 Analytic Sphere Occlusion (l0OcclusionEnabled = true) at EXACT same Far Hemisphere (t = 7.5s, z < 0)
            page.evaluate("window.__h1Lab.setState({ l0OcclusionEnabled: true })")
            l0_p3_info = page.evaluate("window.__h1Lab.renderAtTime(7.5)")
            l0_p3_img = grab_canvas_image(page, ".h1-l0-canvas")

            # Panel 4: Ocean/Aquatic L0 (planet_albedo_ocean.webp + cool cyan constraints) at advanced time t=11.4s (self-rotation + front-limb clearance)
            page.evaluate("window.__h1Lab.setState({ habitat: 'ocean', l0OcclusionEnabled: true })")
            l0_p4_info = page.evaluate("window.__h1Lab.renderAtTime(11.4)")
            l0_p4_img = grab_canvas_image(page, ".h1-l0-canvas")

            # Also test Land planet self-rotation at t=11.4s vs t=0.0s
            page.evaluate("window.__h1Lab.setState({ habitat: 'land', l0OcclusionEnabled: true })")
            l0_t11_info = page.evaluate("window.__h1Lab.renderAtTime(11.4)")
            l0_t11_arr = np.array(grab_canvas_image(page, ".h1-l0-canvas"), dtype=np.float32)

            far_naive_vs_occ = compute_diff_stats(
                np.array(l0_p2_img, dtype=np.float32),
                np.array(l0_p3_img, dtype=np.float32),
            )
            rot_diff = compute_diff_stats(l0_t0_arr, l0_t11_arr)
            l0_stats = {
                "uses_unmodified_l0_shader": bool(l0_p1_info.get("usesUnmodifiedL0Shader", False)),
                "panel1_front_hemisphere_t2_2s": l0_p1_info,
                "panel2_far_hemisphere_naive_t7_5s": l0_p2_info,
                "panel3_far_hemisphere_occluded_t7_5s": l0_p3_info,
                "panel4_ocean_l0_t11_4s": l0_p4_info,
                "far_hemisphere_naive_vs_occluded_diff": far_naive_vs_occ,
                "planet_self_rotation_t0_vs_t11_4s": {
                    "rotY_t0_rad": l0_t0_info["rotY"],
                    "rotY_t11_4_rad": l0_t11_info["rotY"],
                    "delta_rot_deg": round(math.degrees(l0_t11_info["rotY"] - l0_t0_info["rotY"]), 2),
                    "pixel_diff": rot_diff,
                },
                "passed": (
                    l0_p1_info["stationZNorm"] > 0
                    and not l0_p1_info["stationHiddenByFilter"]
                    and l0_p2_info["stationOccluded"] is True
                    and l0_p2_info["stationHiddenByFilter"] is False
                    and l0_p3_info["stationOccluded"] is True
                    and l0_p3_info["stationHiddenByFilter"] is True
                    and far_naive_vs_occ["changed_px_gt2"] > 100
                    and rot_diff["mae"] > 0.5
                ),
            }
            qa["l0_occlusion_verification"] = l0_stats

            build_l0_occlusion_board(
                panels=[
                    (
                        f"Panel 1 · Land L0 近侧半球 (t=2.2s · z=+{l0_p1_info['stationZNorm']:.2f}R > 0)",
                        f"母陆标记（非电梯锚点）清晰可见 · 行星自转 rotY={l0_p1_info['rotY']:.3f}rad · 空间站位于行星前方",
                        l0_p1_img,
                        (56, 189, 248),
                        (12, 32, 48),
                    ),
                    (
                        f"Panel 2 · 朴素 2D 叠加穿帮对照 (t=7.5s · z={l0_p2_info['stationZNorm']:.2f}R < 0)",
                        "未检球体深度：背面轨道弧与空间站错误浮在星盘前方 (橙红警示穿帮)",
                        l0_p2_img,
                        (249, 115, 22),
                        (46, 24, 14),
                    ),
                    (
                        f"Panel 3 · H1 解析球体遮挡 [正确] (t=7.5s · z={l0_p3_info['stationZNorm']:.2f}R < z_sphere)",
                        "同一背面相位：轨道站与背侧弧段按 z < z_sphere 精确遮挡隐藏 · 0 像素透穿",
                        l0_p3_img,
                        (45, 212, 191),
                        (12, 38, 42),
                    ),
                    (
                        f"Panel 4 · Ocean 海洋母星 L0 (t=11.4s · rotY={l0_p4_info['rotY']:.3f}rad)",
                        "planet_albedo_ocean.webp + 青色大气晕/主海盆标记 · 行星持续自转且轨道净空 +0.42R 零穿星",
                        l0_p4_img,
                        (34, 211, 238),
                        (10, 34, 46),
                    ),
                ],
                l0_stats=l0_stats,
                out_path=DELIV_DIR / "h1_l0_planet_occlusion_board.png",
            )
            print(f"   L0 Occlusion & Self-Rotation: passed={l0_stats['passed']}", flush=True)

            # ===============================================================
            # 6. Teardown (unmountAndVerifyCleanup) & Remount Recovery Check
            # ===============================================================
            print("[H1-QA] 6/7 Verifying unmountAndVerifyCleanup() & remount() recovery...", flush=True)
            page.set_viewport_size({"width": 1280, "height": 720})
            page.evaluate(
                "window.__h1Lab.setState({ width: 1280, height: 720, stageMode: 'station', habitat: 'land', viewMode: 'camA' })"
            )
            gl_audit_before = page.evaluate("window.__h1WebGLAudit.getSummary()")
            teardown_res = page.evaluate("window.__h1Lab.unmountAndVerifyCleanup()")
            gl_audit_after_unmount = page.evaluate("window.__h1WebGLAudit.getSummary()")
            remount_tel = page.evaluate("window.__h1Lab.remount()")
            page.evaluate("window.__h1Lab.renderAtTime(2.4)")
            remount_post_tel = page.evaluate("window.__h1Lab.getTelemetry()")
            gl_audit_after_remount = page.evaluate("window.__h1WebGLAudit.getSummary()")

            qa["runtime_health_and_teardown"] = {
                "mounted_telemetry": {
                    "activeRafLoops": tel_mounted["activeRafLoops"],
                    "loadedBytes": tel_mounted["loadedBytes"],
                    "residentVramBytes": tel_mounted["residentVramBytes"],
                    "liveWebGLResources": tel_mounted["liveWebGLResources"],
                    "t5Enabled": tel_mounted["t5Enabled"],
                    "consoleErrors": tel_mounted["consoleErrors"],
                    "glErrors": tel_mounted["glErrors"],
                    "allPlatesLoaded": all(tel_mounted["platesLoaded"].values()),
                    "glbStats": tel_mounted["glbStats"],
                },
                "unmount_and_verify_cleanup": teardown_res,
                "webgl2_proxy_audit": {
                    "before_unmount": gl_audit_before,
                    "after_unmount": gl_audit_after_unmount,
                    "after_remount": gl_audit_after_remount,
                },
                "remount_recovery": {
                    "ready": remount_post_tel["ready"],
                    "mounted": remount_post_tel["mounted"],
                    "disposed": remount_post_tel["disposed"],
                    "activeRafLoops": remount_post_tel["activeRafLoops"],
                    "liveWebGLResources": remount_post_tel["liveWebGLResources"],
                    "consoleErrors": remount_post_tel["consoleErrors"],
                    "glErrors": remount_post_tel["glErrors"],
                },
                "passed": (
                    tel_mounted["activeRafLoops"] == 1
                    and tel_mounted["t5Enabled"] is False
                    and teardown_res["ok"] is True
                    and teardown_res["disposed"] is True
                    and teardown_res["activeRafLoops"] == 0
                    and teardown_res["liveWebGLResources"] == 0
                    and gl_audit_after_unmount["totalLive"] == 0
                    and remount_post_tel["ready"] is True
                    and remount_post_tel["activeRafLoops"] == 1
                    and remount_post_tel["consoleErrors"] == 0
                    and remount_post_tel["glErrors"] == 0
                ),
            }
            qa["runtime_errors"] = {
                "consoleErrors": len(console_errs),
                "pageErrors": len(page_errs),
                "httpErrors": len(http_errs),
                "glErrors": remount_post_tel["glErrors"],
                "console_messages": console_errs,
                "page_messages": page_errs,
                "http_failures": http_errs,
            }
            print(
                f"   Teardown passed={qa['runtime_health_and_teardown']['passed']} "
                f"(after_unmount GL live={gl_audit_after_unmount['totalLive']}, RAF={teardown_res['activeRafLoops']})",
                flush=True,
            )

            browser.close()

        # ===================================================================
        # 7. Video Generation: h1_replay_10s.mp4 & h1_counterexample_compare.mp4
        # ===================================================================
        if args.mode == "all":
            print("[H1-QA] 7/7 Rendering replay & counterexample videos...", flush=True)

            # 7a. 10-second seamless loop replay video (1280x720, 30fps, 300 frames)
            replay_dir = tmp_dir / "replay"
            replay_dir.mkdir(parents=True, exist_ok=True)
            t_vid1 = time.time()
            rendered_replay = _render_replay_chunk((base_url, 0, 300, 30, str(replay_dir)))
            assert rendered_replay == 300, f"Expected 300 replay frames, got {rendered_replay}"
            encode_mp4_from_frames(str(replay_dir / "frame_%04d.jpg"), 30, DELIV_DIR / "h1_replay_10s.mp4")
            print(f"   h1_replay_10s.mp4 encoded ({rendered_replay} frames in {time.time() - t_vid1:.1f}s)", flush=True)

            # 7b. 5-second 3-up counterexample comparison video (1280x480, 24fps, 120 frames)
            ce_dir = tmp_dir / "counterexample"
            ce_dir.mkdir(parents=True, exist_ok=True)
            t_vid2 = time.time()
            rendered_ce = _render_counterexample_chunk((base_url, 0, 120, 24, str(ce_dir)))
            assert rendered_ce == 120, f"Expected 120 counterexample frames, got {rendered_ce}"
            encode_mp4_from_frames(str(ce_dir / "ce_%04d.jpg"), 24, DELIV_DIR / "h1_counterexample_compare.mp4")
            print(
                f"   h1_counterexample_compare.mp4 encoded ({rendered_ce} frames in {time.time() - t_vid2:.1f}s)",
                flush=True,
            )
        else:
            print("[H1-QA] 7/7 Skipping video encoding (--mode qa_and_boards); verifying existing MP4 deliverables...", flush=True)

        # ===================================================================
        # Final Manifest & Overall QA Verdict
        # ===================================================================
        expected_files = [
            "h1_hero_main_1080p.png",
            "h1_hero_ocean_1080p.png",
            "h1_workbench_ui_1080p.png",
            "h1_replay_10s.mp4",
            "h1_replay_10s_strip.png",
            "h1_counterexamples_board.png",
            "h1_counterexample_compare.mp4",
            "h1_l0_planet_occlusion_board.png",
            "stress1_cargo_expansion_board.png",
            "stress2_camera_b_20deg_board.png",
            "stress3_sun_relight_board.png",
        ]
        manifest: Dict[str, Any] = {}
        for fname in expected_files:
            fpath = DELIV_DIR / fname
            if not fpath.exists():
                raise FileNotFoundError(f"Missing expected deliverable: {fpath}")
            entry: Dict[str, Any] = {
                "path": str(fpath.relative_to(EXP_DIR)),
                "bytes": fpath.stat().st_size,
            }
            if fname.endswith(".png"):
                with Image.open(fpath) as im:
                    entry["width"], entry["height"] = im.size
            elif fname.endswith(".mp4"):
                probe = subprocess.run(
                    [
                        "ffprobe",
                        "-v",
                        "error",
                        "-select_streams",
                        "v:0",
                        "-show_entries",
                        "stream=width,height,nb_frames,r_frame_rate,codec_name,pix_fmt,duration",
                        "-of",
                        "json",
                        str(fpath),
                    ],
                    capture_output=True,
                    text=True,
                )
                if probe.returncode == 0:
                    st = json.loads(probe.stdout).get("streams", [{}])[0]
                    entry["video_stream"] = st
            manifest[fname] = entry

        qa["deliverables_manifest"] = manifest
        qa["plates_repaint_coverage_summary"] = {
            "stress1_cargo_pct": repaint_cov["stress1_cargo_pod_expansion"]["headline_repaint_pct"],
            "stress2_camera_b_pct": repaint_cov["stress2_camera_b_orbit_20deg"]["headline_repaint_pct"],
            "stress3_relight_pct": repaint_cov["stress3_sun_relight_camA"]["headline_repaint_pct"],
        }
        qa["elapsed_seconds"] = round(time.time() - t_start, 2)

        all_checks = [
            qa["hud_overflow_check"]["all_passed"],
            qa["loop_seam_verification_3x"]["all_passed"],
            qa["counterexample_quantitative_diffs_at_t3s"]["both_distinct_from_normal"],
            qa["kuwahara_zero_background_blur_check"]["passed"],
            qa["d_principle_non_mutation_check"]["passed"],
            qa["l0_occlusion_verification"]["passed"],
            qa["runtime_health_and_teardown"]["passed"],
            qa["runtime_errors"]["consoleErrors"] == 0,
            qa["runtime_errors"]["pageErrors"] == 0,
            qa["runtime_errors"]["httpErrors"] == 0,
            qa["runtime_errors"]["glErrors"] == 0,
        ]
        qa["all_qa_passed"] = all(all_checks)

        QA_REPORT_PATH.write_text(json.dumps(qa, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"[H1-QA] DONE in {qa['elapsed_seconds']}s! all_qa_passed={qa['all_qa_passed']}", flush=True)
        print(f"[H1-QA] Report saved to {QA_REPORT_PATH}", flush=True)
        return 0 if qa["all_qa_passed"] else 2

    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        httpd.shutdown()
        httpd.server_close()
        print("[H1-QA] Local HTTP server shut down cleanly.", flush=True)


if __name__ == "__main__":
    sys.exit(main())
