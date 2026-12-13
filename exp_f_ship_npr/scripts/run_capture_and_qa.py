#!/usr/bin/env python3
"""
QA, Surface-Point Tracking & Real-Speed Video Capture Suite for exp_f_ship_npr.

Pure Python 3.12 + Pillow + PyAV + Playwright (ZERO numpy / cv2 dependencies).

Modules:
  1. Lossless RGBA Keyframes (720p + 1080p hero), 2x2 Contact Sheets & 3x/4x NN Zoomed Crops
  2. Strict Pre-Generated AA Coverage Mask & Zero-Diff Background Isolation Audit
     + Lamp Restoration (t=9.50 vs t=6.00) + Diagnostic Failure / Negative-Control Evidence
  3. Surface-Point Landmark Tracking (22 landmarks, 2D local affine Jacobian + 11x11 ZNCC
     with 2D parabolic sub-pixel refinement) & F3 Brushstroke Stability Report
  4. Real-Speed 30 fps H.264 MP4 Video Encoding via PyAV (3x 4-way 10s, 1x 5s F3 vs Screen
     counterexample with projected landmarks, 4x full-res 10s individual Harbor Cruise clips)
"""

from __future__ import annotations

import argparse
import base64
import functools
import http.server
import io
import json
import math
import os
import socketserver
import statistics
import sys
import threading
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import av
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat
from playwright.sync_api import sync_playwright


# ---------------------------------------------------------------------------
# Constants & Canonical Labels
# ---------------------------------------------------------------------------

MODES_4WAY = ["f0_off", "f0_on", "f1", "f3"]
TRACKING_MODES = ["f3_stroke", "f3_screen_stroke", "f3", "f1", "f0_off", "f0_on"]
SCENES_ALL = ["neutral_stress", "harbor_cruise", "harbor_stress"]
KEYFRAME_TIMES = [0.50, 2.25, 3.50, 4.75, 6.00, 6.75, 7.50, 8.25, 9.50]

MODE_LABELS_ZH = {
    "f0_off": "F0 关",
    "f0_on": "F0 开 (Kuw 0.80)",
    "f1": "F1 线性绘画大面",
    "f3": "F3 F1+随形笔触",
    "f3_stroke": "F3 随形笔触层 (无光照)",
    "f3_screen": "屏幕锁定对照 (完整着色)",
    "f3_screen_stroke": "屏幕锁定笔触层 (无光照)",
}

MODE_LABELS_SHORT = {
    "f0_off": "F0-off",
    "f0_on": "F0-on (Kuw 0.80)",
    "f1": "F1 Painterly",
    "f3": "F3 F1+Object Strokes",
    "f3_stroke": "F3 Stroke Layer",
    "f3_screen": "Screen-Locked Shaded",
    "f3_screen_stroke": "Screen-Locked Stroke",
}

SCENE_LABELS_ZH = {
    "neutral_stress": "中性棚拍压力测试 (Neutral Stress)",
    "harbor_cruise": "港口巡航 (Harbor Cruise)",
    "harbor_stress": "港口极限测试 (Harbor Stress)",
}

CATEGORY_COLORS = {
    "plank": (0, 225, 255),     # cyan
    "gunwale": (255, 210, 40),  # gold
    "uv_seam": (255, 75, 220),  # magenta
}

BASE_STATE_DEFAULTS: Dict[str, Any] = {
    "scene": "harbor_cruise",
    "mode": "f3",
    "viewLayout": "single",
    "timeSec": 0.0,
    "width": 1280,
    "height": 720,
    "kuwRadius": 4.5,
    "kuwMix": 0.80,
    "strokeStrength": 1.0,
    "normalStrength": 0.60,
    "fixMat2SR": True,
    "t7FixedCropDiag": False,
    "straightAlphaDiag": False,
    "t7OriginalDiag": False,
    "shipOnly": False,
    "showLandmarks": False,
}


# ---------------------------------------------------------------------------
# Font Management (Simplified Chinese + Clean Fallbacks)
# ---------------------------------------------------------------------------

class FontManager:
    """Loads and caches crisp CJK (SC) and Latin TrueType/OpenType fonts."""

    def __init__(self) -> None:
        self._cache: Dict[Tuple[int, bool], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}
        self._bold_spec = self._probe_font(bold=True)
        self._reg_spec = self._probe_font(bold=False)

    @staticmethod
    def _find_sc_index(ttc_path: str) -> int:
        for idx in range(10):
            try:
                f = ImageFont.truetype(ttc_path, 16, index=idx)
                name = " ".join(str(x) for x in f.getname())
                if "CJK SC" in name or "SC" in name:
                    return idx
            except Exception:
                break
        return 0

    def _probe_font(self, bold: bool) -> Optional[Tuple[str, int]]:
        candidates = (
            [
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            ]
            if bold
            else [
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
                "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            ]
        )
        for path in candidates:
            if os.path.exists(path):
                idx = self._find_sc_index(path) if path.endswith(".ttc") else 0
                try:
                    ImageFont.truetype(path, 16, index=idx)
                    return (path, idx)
                except Exception:
                    continue
        return None

    def get(self, size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
        key = (size, bold)
        if key not in self._cache:
            spec = self._bold_spec if bold else self._reg_spec
            if spec is not None:
                self._cache[key] = ImageFont.truetype(spec[0], size, index=spec[1])
            else:
                self._cache[key] = ImageFont.load_default()
        return self._cache[key]


# ---------------------------------------------------------------------------
# Embedded HTTP Server (Self-Contained)
# ---------------------------------------------------------------------------

class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".glsl": "text/plain; charset=utf-8",
        ".glb": "model/gltf-binary",
        ".webp": "image/webp",
        ".js": "application/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
    }

    verbose_http = False

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt: str, *args: Any) -> None:
        if self.verbose_http:
            super().log_message(fmt, *args)


class _ReusableTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


class EmbeddedHTTPServer:
    """Starts an embedded HTTP server on a free localhost port serving root_dir."""

    def __init__(self, root_dir: Path, port: int = 0, verbose: bool = False) -> None:
        self.root_dir = root_dir
        self.requested_port = port
        self.verbose = verbose
        self.httpd: Optional[_ReusableTCPServer] = None
        self.thread: Optional[threading.Thread] = None
        self.port: int = 0

    def __enter__(self) -> "EmbeddedHTTPServer":
        handler_cls = type(
            "BoundQuietHandler",
            (_QuietHandler,),
            {"verbose_http": self.verbose},
        )
        handler = functools.partial(handler_cls, directory=str(self.root_dir))
        self.httpd = _ReusableTCPServer(("127.0.0.1", self.requested_port), handler)
        self.port = int(self.httpd.server_address[1])
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self.httpd is not None:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None


# ---------------------------------------------------------------------------
# Playwright WebGL2 Session Wrapper
# ---------------------------------------------------------------------------

@dataclass
class RenderResult:
    image: Image.Image  # RGBA
    raw_png: bytes
    info: Dict[str, Any]
    projected: Optional[List[Dict[str, Any]]] = None


class WebGLSession:
    """Manages headless Chromium + SwiftShader WebGL2 and the window.__EXP_F__ API."""

    def __init__(self, url: str, init_w: int, init_h: int, verbose: bool = False) -> None:
        self.url = url
        self.init_w = init_w
        self.init_h = init_h
        self.verbose = verbose
        self.console_errors: List[str] = []
        self.page_errors: List[str] = []
        self._pw = None
        self._browser = None
        self._context = None
        self._page = None
        self._viewport_size = (max(1280, init_w), max(720, init_h))

    def __enter__(self) -> "WebGLSession":
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(
            headless=True,
            args=[
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader",
                "--ignore-gpu-blocklist",
                "--no-sandbox",
                "--disable-dev-shm-usage",
            ],
        )
        self._context = self._browser.new_context(
            viewport={"width": self._viewport_size[0], "height": self._viewport_size[1]},
            device_scale_factor=1,
        )
        self._page = self._context.new_page()

        def on_console(msg: Any) -> None:
            if msg.type == "error":
                self.console_errors.append(msg.text)
                if self.verbose:
                    print(f"[browser console.error] {msg.text}", file=sys.stderr, flush=True)

        def on_pageerror(err: Any) -> None:
            self.page_errors.append(str(err))
            if self.verbose:
                print(f"[browser pageerror] {err}", file=sys.stderr, flush=True)

        self._page.on("console", on_console)
        self._page.on("pageerror", on_pageerror)
        self._page.goto(self.url, wait_until="domcontentloaded", timeout=60000)
        self._page.wait_for_function("() => window.__EXP_F_READY__ === true", timeout=90000)
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        try:
            if self._context is not None:
                self._context.close()
        finally:
            try:
                if self._browser is not None:
                    self._browser.close()
            finally:
                if self._pw is not None:
                    self._pw.stop()

    def get_env(self) -> Dict[str, Any]:
        assert self._page is not None
        return self._page.evaluate("() => window.__EXP_F__.getEnv()")

    def _ensure_viewport(self, width: int, height: int) -> None:
        assert self._page is not None
        vw, vh = self._viewport_size
        if width > vw or height > vh:
            nw, nh = max(vw, width), max(vh, height)
            self._page.set_viewport_size({"width": nw, "height": nh})
            self._viewport_size = (nw, nh)

    def render(
        self,
        overrides: Dict[str, Any],
        landmarks: Optional[List[Dict[str, Any]]] = None,
        decode_image: bool = True,
        fast_video: bool = False,
    ) -> RenderResult:
        """Sets full canonical state, renders synchronously, and returns lossless PNG (or fast JPEG for H.264 video) + metadata."""
        assert self._page is not None
        state = dict(BASE_STATE_DEFAULTS)
        state.update(overrides)
        self._ensure_viewport(int(state["width"]), int(state["height"]))

        payload = {"patch": state, "landmarks": landmarks, "fastVideo": fast_video}
        res = self._page.evaluate(
            """({ patch, landmarks, fastVideo }) => {
                window.__EXP_F__.setState(patch);
                const info = window.__EXP_F__.renderNow();
                const projected = landmarks ? window.__EXP_F__.projectLandmarks(landmarks) : null;
                let dataUrl;
                if (fastVideo) {
                    const c = window.__EXP_F__.renderer && window.__EXP_F__.renderer.canvas;
                    dataUrl = c ? c.toDataURL('image/jpeg', 0.96) : window.__EXP_F__.getCanvasDataUrl();
                } else {
                    dataUrl = window.__EXP_F__.getCanvasDataUrl();
                }
                return { info, projected, dataUrl };
            }""",
            payload,
        )
        data_url: str = res["dataUrl"]
        _, b64 = data_url.split(",", 1)
        raw_png = base64.b64decode(b64)
        if decode_image:
            im = Image.open(io.BytesIO(raw_png))
            im.load()
            im_rgba = im.convert("RGB") if fast_video else im.convert("RGBA")
        else:
            im_rgba = Image.new("RGBA", (int(state["width"]), int(state["height"])))
        return RenderResult(
            image=im_rgba,
            raw_png=raw_png,
            info=res.get("info") or {},
            projected=res.get("projected"),
        )


# ---------------------------------------------------------------------------
# Pure-Python + Pillow Image Analysis & Visualization Utilities
# ---------------------------------------------------------------------------

def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_raw_png(raw_png: bytes, path: Path) -> None:
    ensure_dir(path.parent)
    path.write_bytes(raw_png)


def derive_phase_label(time_sec: float, info_phase: Optional[str] = None) -> str:
    if info_phase:
        return str(info_phase)
    if time_sec < 1.0:
        return "0-1s 静止基线"
    if time_sec < 6.0:
        return "1-6s 连续转向运动"
    if time_sec < 9.0:
        return "6-9s 暖灯动态扫光"
    return "9-10s 暖灯关闭恢复"


def extract_cov_band(mask_rgba: Image.Image) -> Image.Image:
    """
    Extracts exact 8-bit coverage cov in [0..255] from mode='mask', shipOnly=True.
    Prefers exact fractional alpha channel; falls back to R channel only if alpha is constant 255.
    """
    r, _g, _b, a = mask_rgba.split()
    a_min, a_max = a.getextrema()
    if a_min == 255 and a_max == 255:
        r_min, r_max = r.getextrema()
        if r_min == 0 and r_max > 0:
            return r
    return a


def parse_ship_bbox(
    info_bbox: Any,
    cov_band: Optional[Image.Image],
    width: int,
    height: int,
) -> Optional[Tuple[int, int, int, int]]:
    """Returns (x0, y0, x1, y1) exclusive-right/bottom bounding box of the rendered ship."""
    if cov_band is not None:
        bb = cov_band.getbbox()
        if bb is not None:
            return bb
    if isinstance(info_bbox, dict):
        if all(k in info_bbox for k in ("minX", "minY", "maxX", "maxY")):
            x0, y0 = int(math.floor(info_bbox["minX"])), int(math.floor(info_bbox["minY"]))
            x1, y1 = int(math.ceil(info_bbox["maxX"])), int(math.ceil(info_bbox["maxY"]))
            if x1 > x0 and y1 > y0:
                return (max(0, x0), max(0, y0), min(width, x1), min(height, y1))
        if all(k in info_bbox for k in ("x0", "y0", "x1", "y1")):
            x0, y0 = int(math.floor(info_bbox["x0"])), int(math.floor(info_bbox["y0"]))
            x1, y1 = int(math.ceil(info_bbox["x1"])), int(math.ceil(info_bbox["y1"]))
            if x1 > x0 and y1 > y0:
                return (max(0, x0), max(0, y0), min(width, x1), min(height, y1))
        if all(k in info_bbox for k in ("x", "y", "w", "h")):
            x0, y0 = int(math.floor(info_bbox["x"])), int(math.floor(info_bbox["y"]))
            x1, y1 = int(math.ceil(info_bbox["x"] + info_bbox["w"])), int(math.ceil(info_bbox["y"] + info_bbox["h"]))
            if x1 > x0 and y1 > y0:
                return (max(0, x0), max(0, y0), min(width, x1), min(height, y1))
        if all(k in info_bbox for k in ("left", "top", "right", "bottom")):
            x0, y0 = int(math.floor(info_bbox["left"])), int(math.floor(info_bbox["top"]))
            x1, y1 = int(math.ceil(info_bbox["right"])), int(math.ceil(info_bbox["bottom"]))
            if x1 > x0 and y1 > y0:
                return (max(0, x0), max(0, y0), min(width, x1), min(height, y1))
    elif isinstance(info_bbox, (list, tuple)) and len(info_bbox) == 4:
        x0, y0, x1, y1 = [int(round(v)) for v in info_bbox]
        if x1 > x0 and y1 > y0:
            return (max(0, x0), max(0, y0), min(width, x1), min(height, y1))
    return None


def clamp_crop_box(
    cx: float,
    cy: float,
    crop_w: int,
    crop_h: int,
    img_w: int,
    img_h: int,
) -> Tuple[int, int, int, int]:
    cw = min(crop_w, img_w)
    ch = min(crop_h, img_h)
    x0 = int(round(cx - cw * 0.5))
    y0 = int(round(cy - ch * 0.5))
    x0 = max(0, min(img_w - cw, x0))
    y0 = max(0, min(img_h - ch, y0))
    return (x0, y0, x0 + cw, y0 + ch)


def compute_exact_rgba_diff(img_a: Image.Image, img_b: Image.Image) -> Dict[str, Any]:
    """Exact bit-level RGBA difference via Pillow C ops."""
    diff = ImageChops.difference(img_a.convert("RGBA"), img_b.convert("RGBA"))
    dr, dg, db, da = diff.split()
    max_ch = ImageChops.lighter(ImageChops.lighter(dr, dg), ImageChops.lighter(db, da))
    hist = max_ch.histogram()
    changed_pixels = sum(hist[1:])
    max_diff = max((i for i, c in enumerate(hist) if c > 0), default=0)
    mean_rgb = sum(ImageStat.Stat(diff).mean[:3]) / 3.0
    return {
        "changed_pixels": int(changed_pixels),
        "max_diff": int(max_diff),
        "mean_abs_rgb_diff": round(float(mean_rgb), 6),
    }


def compute_masked_diff(
    img_a: Image.Image,
    img_b: Image.Image,
    mask_l: Image.Image,
) -> Dict[str, Any]:
    """Computes RGB diff strictly inside mask_l > 0."""
    diff = ImageChops.difference(img_a.convert("RGB"), img_b.convert("RGB"))
    dr, dg, db = diff.split()
    max_ch = ImageChops.lighter(ImageChops.lighter(dr, dg), db)
    bin_mask = mask_l.point(lambda v: 255 if v > 0 else 0, mode="L")
    masked_max = ImageChops.darker(max_ch, bin_mask)
    hist = masked_max.histogram()
    changed_pixels = sum(hist[1:])
    max_diff = max((i for i, c in enumerate(hist) if c > 0), default=0)
    mask_pixels = bin_mask.histogram()[255]
    weighted_sum = sum(i * c for i, c in enumerate(hist))
    mean_max_diff = weighted_sum / max(1, mask_pixels)
    return {
        "mask_pixels": int(mask_pixels),
        "changed_pixels": int(changed_pixels),
        "max_diff": int(max_diff),
        "mean_max_channel_diff": round(float(mean_max_diff), 4),
    }


def compute_outside_background_audit(
    frame_rgba: Image.Image,
    bg_clean_rgba: Image.Image,
    cov_band: Image.Image,
) -> Tuple[Dict[str, Any], Image.Image]:
    """
    Strictly evaluates outside = (cov == 0) with ZERO dilation or relaxation.
    Returns (metrics_dict, outside_diff_L_image).
    """
    outside_mask = cov_band.point(lambda v: 255 if v == 0 else 0, mode="L")
    diff_rgba = ImageChops.difference(frame_rgba, bg_clean_rgba)
    dr, dg, db, da = diff_rgba.split()
    max_ch = ImageChops.lighter(ImageChops.lighter(dr, dg), ImageChops.lighter(db, da))
    outside_diff = ImageChops.darker(max_ch, outside_mask)
    hist = outside_diff.histogram()
    outside_changed_pixels = sum(hist[1:])
    max_outside_diff = max((i for i, c in enumerate(hist) if c > 0), default=0)
    outside_total_pixels = outside_mask.histogram()[255]
    return (
        {
            "outside_changed_pixels": int(outside_changed_pixels),
            "max_outside_diff": int(max_outside_diff),
            "outside_total_pixels": int(outside_total_pixels),
        },
        outside_diff,
    )


def compute_alpha_audit(ship_rgba: Image.Image, cov_band: Image.Image) -> Dict[str, Any]:
    """Compares transparent shipOnly alpha against ground-truth raw-mesh AA coverage."""
    ship_a = ship_rgba.getchannel("A")
    adiff = ImageChops.difference(ship_a, cov_band)
    ahist = adiff.histogram()
    alpha_mismatch_pixels = sum(ahist[1:])
    alpha_mismatch_gt1 = sum(ahist[2:])
    alpha_mismatch_gt2 = sum(ahist[3:])
    alpha_max_diff = max((i for i, c in enumerate(ahist) if c > 0), default=0)

    cov_nz = cov_band.point(lambda v: 255 if v > 0 else 0, mode="L")
    cov_z = cov_band.point(lambda v: 255 if v == 0 else 0, mode="L")
    ship_nz = ship_a.point(lambda v: 255 if v > 0 else 0, mode="L")
    ship_z = ship_a.point(lambda v: 255 if v == 0 else 0, mode="L")

    clipped_missing = ImageChops.darker(cov_nz, ship_z).histogram()[255]
    ghost_extra = ImageChops.darker(cov_z, ship_nz).histogram()[255]

    return {
        "alpha_max_diff": int(alpha_max_diff),
        "alpha_mismatch_pixels": int(alpha_mismatch_pixels),
        "alpha_mismatch_gt1_pixels": int(alpha_mismatch_gt1),
        "alpha_mismatch_gt2_pixels": int(alpha_mismatch_gt2),
        "clipped_missing_pixels": int(clipped_missing),
        "ghost_extra_pixels": int(ghost_extra),
        "gt_nonzero_pixels": int(cov_nz.histogram()[255]),
        "ship_nonzero_pixels": int(ship_nz.histogram()[255]),
    }


def compute_edge_black_halo(
    frame_rgba: Image.Image,
    bg_clean_rgba: Image.Image,
    cov_band: Image.Image,
) -> Dict[str, Any]:
    """
    Inspects partially covered boundary pixels (16 <= cov <= 239) and measures how many
    are darker than min(local_interior_ship_luma, local_bg_luma) - 6.
    """
    bbox = cov_band.getbbox()
    if bbox is None:
        return {
            "boundary_pixels_total": 0,
            "boundary_pixels_eval": 0,
            "black_halo_pixels": 0,
            "edge_black_halo_score": 0.0,
            "mean_halo_deficit_luma": 0.0,
            "max_halo_deficit_luma": 0,
        }

    w, h = cov_band.size
    pad = 4
    x0 = max(0, bbox[0] - pad)
    y0 = max(0, bbox[1] - pad)
    x1 = min(w, bbox[2] + pad)
    y1 = min(h, bbox[3] + pad)
    cw = x1 - x0
    ch = y1 - y0

    cov_crop = cov_band.crop((x0, y0, x1, y1))
    frame_l_crop = frame_rgba.crop((x0, y0, x1, y1)).convert("L")
    bg_l_crop = bg_clean_rgba.crop((x0, y0, x1, y1)).convert("L")

    cov_bytes = cov_crop.tobytes()
    frame_bytes = frame_l_crop.tobytes()
    bg_bytes = bg_l_crop.tobytes()

    boundary_mask_bytes = cov_crop.point(
        lambda v: 255 if 16 <= v <= 239 else 0, mode="L"
    ).tobytes()

    total_boundary = 0
    eval_boundary = 0
    halo_count = 0
    deficit_sum = 0.0
    max_deficit = 0

    pos = boundary_mask_bytes.find(255, 0)
    while pos != -1:
        total_boundary += 1
        py, px = divmod(pos, cw)

        # Local interior ship luma in 5x5 window (cov >= 240)
        y_lo = 0 if py < 2 else py - 2
        y_hi = ch - 1 if py + 2 >= ch else py + 2
        x_lo = 0 if px < 2 else px - 2
        x_hi = cw - 1 if px + 2 >= cw else px + 2

        min_interior = 256
        for ny in range(y_lo, y_hi + 1):
            row_off = ny * cw
            for nx in range(x_lo, x_hi + 1):
                nidx = row_off + nx
                if cov_bytes[nidx] >= 240:
                    lv = frame_bytes[nidx]
                    if lv < min_interior:
                        min_interior = lv

        if min_interior <= 255:
            eval_boundary += 1
            # Local background luma in 3x3 window around pixel from clean bg
            by_lo = 0 if py < 1 else py - 1
            by_hi = ch - 1 if py + 1 >= ch else py + 1
            bx_lo = 0 if px < 1 else px - 1
            bx_hi = cw - 1 if px + 1 >= cw else px + 1
            min_bg = 256
            for ny in range(by_lo, by_hi + 1):
                row_off = ny * cw
                for nx in range(bx_lo, bx_hi + 1):
                    bv = bg_bytes[row_off + nx]
                    if bv < min_bg:
                        min_bg = bv

            ref_min = min_interior if min_interior < min_bg else min_bg
            pix_luma = frame_bytes[pos]
            if pix_luma < ref_min - 6:
                halo_count += 1
                deficit = ref_min - pix_luma
                deficit_sum += deficit
                if deficit > max_deficit:
                    max_deficit = deficit

        pos = boundary_mask_bytes.find(255, pos + 1)

    score = halo_count / max(1, eval_boundary)
    mean_def = deficit_sum / max(1, halo_count) if halo_count > 0 else 0.0
    return {
        "boundary_pixels_total": int(total_boundary),
        "boundary_pixels_eval": int(eval_boundary),
        "black_halo_pixels": int(halo_count),
        "edge_black_halo_score": round(float(score), 6),
        "mean_halo_deficit_luma": round(float(mean_def), 3),
        "max_halo_deficit_luma": int(max_deficit),
    }


def make_amplified_diff_image(
    img_a: Image.Image,
    img_b: Image.Image,
    gain: int = 12,
    mask_l: Optional[Image.Image] = None,
) -> Image.Image:
    """
    Visualizes differences between img_a and img_b as bright magenta/red over a dimmed
    grayscale reference of img_a. If mask_l is provided, zeros diff where mask_l == 0.
    """
    rgb_a = img_a.convert("RGB")
    rgb_b = img_b.convert("RGB")
    diff = ImageChops.difference(rgb_a, rgb_b)
    dr, dg, db = diff.split()
    max_d = ImageChops.lighter(ImageChops.lighter(dr, dg), db)
    if mask_l is not None:
        bin_m = mask_l.point(lambda v: 255 if v > 0 else 0, mode="L")
        max_d = ImageChops.darker(max_d, bin_m)

    amp = max_d.point(lambda v: min(255, v * gain), mode="L")
    gray_dim = rgb_a.convert("L").point(lambda v: int(v * 0.35), mode="L")

    # Red = max(gray_dim, amp), Green = gray_dim * (1 - amp/255), Blue = max(gray_dim, amp*0.65)
    r_ch = ImageChops.lighter(gray_dim, amp)
    amp_inv = amp.point(lambda v: 255 - v, mode="L")
    g_ch = ImageChops.multiply(gray_dim, amp_inv)
    b_ch = ImageChops.lighter(gray_dim, amp.point(lambda v: int(v * 0.65), mode="L"))
    return Image.merge("RGB", (r_ch, g_ch, b_ch))


def make_clipped_alpha_vis(
    gt_rgba: Image.Image,
    diag_ship_rgba: Image.Image,
    cov_band: Image.Image,
) -> Image.Image:
    """
    Highlights clipped/missing ship pixels (cov > 0 & diag_alpha == 0) in bright red,
    alpha-reduced pixels in magenta, and ghost pixels (cov == 0 & diag_alpha > 0) in cyan.
    """
    gray_dim = gt_rgba.convert("L").point(lambda v: int(v * 0.40), mode="L")
    base = Image.merge("RGB", (gray_dim, gray_dim, gray_dim))
    diag_a = diag_ship_rgba.getchannel("A")

    cov_nz = cov_band.point(lambda v: 255 if v > 0 else 0, mode="L")
    cov_z = cov_band.point(lambda v: 255 if v == 0 else 0, mode="L")
    diag_z = diag_a.point(lambda v: 255 if v == 0 else 0, mode="L")
    diag_nz = diag_a.point(lambda v: 255 if v > 0 else 0, mode="L")

    clipped = ImageChops.darker(cov_nz, diag_z)
    ghost = ImageChops.darker(cov_z, diag_nz)
    adiff = ImageChops.difference(cov_band, diag_a).point(
        lambda v: min(255, v * 4) if v > 2 else 0, mode="L"
    )

    # Composite layers cleanly
    red_layer = Image.new("RGB", base.size, (255, 35, 65))
    mag_layer = Image.new("RGB", base.size, (255, 60, 220))
    cyan_layer = Image.new("RGB", base.size, (0, 235, 255))

    out = Image.composite(mag_layer, base, adiff)
    out = Image.composite(red_layer, out, clipped)
    out = Image.composite(cyan_layer, out, ghost)
    return out


# ---------------------------------------------------------------------------
# UI / Annotation Drawing Helpers
# ---------------------------------------------------------------------------

def draw_pill_label(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    font: Any,
    text_color: Tuple[int, int, int, int] = (255, 255, 255, 255),
    bg_color: Tuple[int, int, int, int] = (12, 16, 24, 195),
    border_color: Optional[Tuple[int, int, int, int]] = (255, 255, 255, 70),
    pad_x: int = 10,
    pad_y: int = 5,
    radius: int = 6,
) -> Tuple[int, int, int, int]:
    tb = draw.textbbox((0, 0), text, font=font)
    tw = tb[2] - tb[0]
    th = tb[3] - tb[1]
    box = (x, y, x + tw + pad_x * 2, y + th + pad_y * 2)
    draw.rounded_rectangle(box, radius=radius, fill=bg_color, outline=border_color, width=1)
    draw.text((x + pad_x - tb[0], y + pad_y - tb[1]), text, font=font, fill=text_color)
    return box


def build_contact_sheet_2x2(
    panels: Dict[str, Image.Image],
    title: str,
    subtitle: str,
    fonts: FontManager,
) -> Image.Image:
    """Builds a lossless native 1:1 2x2 contact sheet for F0-off | F0-on / F1 | F3."""
    order = [("f0_off", 0, 0), ("f0_on", 1, 0), ("f1", 0, 1), ("f3", 1, 1)]
    sample = panels["f3"]
    pw, ph = sample.size
    header_h = 56 if pw <= 1280 else 72
    gap = 6
    canvas_w = pw * 2 + gap
    canvas_h = header_h + ph * 2 + gap

    out = Image.new("RGB", (canvas_w, canvas_h), (14, 17, 24))
    for mode, col, row in order:
        px = col * (pw + gap)
        py = header_h + row * (ph + gap)
        out.paste(panels[mode].convert("RGB"), (px, py))

    draw = ImageDraw.Draw(out, "RGBA")
    f_title = fonts.get(22 if pw <= 1280 else 30, bold=True)
    f_sub = fonts.get(15 if pw <= 1280 else 20, bold=False)
    f_badge = fonts.get(18 if pw <= 1280 else 24, bold=True)

    draw.text((16, 8), title, font=f_title, fill=(242, 246, 255, 255))
    draw.text((16, 34 if pw <= 1280 else 44), subtitle, font=f_sub, fill=(175, 190, 215, 255))

    badge_colors = {
        "f0_off": (160, 175, 195, 255),
        "f0_on": (255, 190, 85, 255),
        "f1": (110, 215, 255, 255),
        "f3": (115, 255, 165, 255),
    }
    for idx, (mode, col, row) in enumerate(order, start=1):
        px = col * (pw + gap) + 12
        py = header_h + row * (ph + gap) + 12
        draw_pill_label(
            draw,
            px,
            py,
            f"{idx}. {MODE_LABELS_ZH[mode]}",
            font=f_badge,
            text_color=badge_colors[mode],
            bg_color=(10, 14, 22, 205),
            border_color=badge_colors[mode][:3] + (140,),
        )
    return out


def build_horizontal_strip(
    items: Sequence[Tuple[str, Image.Image]],
    title: str,
    subtitle: str,
    fonts: FontManager,
    pad: int = 8,
) -> Image.Image:
    """Combines labeled RGB images horizontally with header."""
    if not items:
        return Image.new("RGB", (640, 120), (14, 17, 24))
    max_h = max(im.height for _, im in items)
    total_w = sum(im.width for _, im in items) + pad * (len(items) + 1)
    header_h = 56
    label_h = 30
    out = Image.new("RGB", (total_w, header_h + label_h + max_h + pad), (14, 17, 24))
    draw = ImageDraw.Draw(out, "RGBA")
    f_title = fonts.get(19, bold=True)
    f_sub = fonts.get(14, bold=False)
    f_lbl = fonts.get(15, bold=True)

    draw.text((pad, 7), title, font=f_title, fill=(242, 246, 255, 255))
    draw.text((pad, 32), subtitle, font=f_sub, fill=(175, 190, 215, 255))

    x = pad
    for lbl, im in items:
        draw.rectangle((x, header_h, x + im.width, header_h + label_h), fill=(24, 30, 42, 255))
        draw.text((x + 8, header_h + 5), lbl, font=f_lbl, fill=(235, 242, 255, 255))
        out.paste(im.convert("RGB"), (x, header_h + label_h))
        x += im.width + pad
    return out


def stamp_quad_video_frame(
    frame_rgb: Image.Image,
    scene: str,
    time_sec: float,
    total_sec: float,
    phase_label: str,
    fonts: FontManager,
) -> Image.Image:
    """Stamps crisp Chinese quadrant badges, divider hairlines, and phase HUD onto a 2x2 quad frame."""
    im = frame_rgb.copy()
    w, h = im.size
    hw, hh = w // 2, h // 2
    draw = ImageDraw.Draw(im, "RGBA")

    # Subtle crisp quadrant dividers
    draw.line([(hw, 0), (hw, h)], fill=(255, 255, 255, 85), width=2)
    draw.line([(0, hh), (w, hh)], fill=(255, 255, 255, 85), width=2)

    f_quad = fonts.get(16, bold=True)
    quad_specs = [
        (10, 10, "F0 关", (215, 225, 240, 255), (160, 175, 195, 140)),
        (hw + 10, 10, "F0 开 (Kuw 0.80)", (255, 200, 95, 255), (255, 190, 85, 150)),
        (10, hh + 10, "F1 线性绘画大面", (115, 220, 255, 255), (110, 215, 255, 150)),
        (hw + 10, hh + 10, "F3 F1+随形笔触", (120, 255, 170, 255), (115, 255, 165, 160)),
    ]
    for qx, qy, label, tcol, bcol in quad_specs:
        draw_pill_label(
            draw,
            qx,
            qy,
            label,
            font=f_quad,
            text_color=tcol,
            bg_color=(10, 14, 22, 195),
            border_color=bcol,
            pad_x=9,
            pad_y=4,
            radius=5,
        )

    # Bottom-center compact timestamp + phase HUD + progress bar
    f_hud = fonts.get(14, bold=True)
    hud_text = f"{SCENE_LABELS_ZH.get(scene, scene)}  |  t = {time_sec:05.2f}s / {total_sec:.1f}s  |  {phase_label}"
    tb = draw.textbbox((0, 0), hud_text, font=f_hud)
    tw = tb[2] - tb[0]
    th = tb[3] - tb[1]
    bar_w = tw + 26
    bar_h = th + 16
    bx0 = (w - bar_w) // 2
    by0 = h - bar_h - 8
    draw.rounded_rectangle(
        (bx0, by0, bx0 + bar_w, by0 + bar_h),
        radius=6,
        fill=(10, 14, 22, 205),
        outline=(255, 255, 255, 75),
        width=1,
    )
    draw.text((bx0 + 13 - tb[0], by0 + 5 - tb[1]), hud_text, font=f_hud, fill=(242, 246, 255, 255))

    # Thin timeline progress bar inside bottom of HUD pill
    prog_x0 = bx0 + 10
    prog_x1 = bx0 + bar_w - 10
    prog_y = by0 + bar_h - 5
    frac = max(0.0, min(1.0, time_sec / max(1e-6, total_sec)))
    draw.rectangle((prog_x0, prog_y, prog_x1, prog_y + 2), fill=(255, 255, 255, 55))
    draw.rectangle(
        (prog_x0, prog_y, int(prog_x0 + (prog_x1 - prog_x0) * frac), prog_y + 2),
        fill=(115, 255, 165, 235),
    )
    return im


def stamp_single_video_frame(
    frame_rgb: Image.Image,
    scene: str,
    mode: str,
    time_sec: float,
    total_sec: float,
    phase_label: str,
    fonts: FontManager,
) -> Image.Image:
    """Stamps minimal non-intrusive HUD onto a full-resolution single-mode 10s video."""
    im = frame_rgb.copy()
    w, h = im.size
    draw = ImageDraw.Draw(im, "RGBA")
    f_lbl = fonts.get(16, bold=True)
    f_time = fonts.get(14, bold=True)

    draw_pill_label(
        draw,
        14,
        12,
        f"{MODE_LABELS_ZH.get(mode, mode)}  |  {SCENE_LABELS_ZH.get(scene, scene)}",
        font=f_lbl,
        text_color=(242, 248, 255, 255),
        bg_color=(10, 14, 22, 185),
        border_color=(255, 255, 255, 75),
    )

    t_text = f"t = {time_sec:05.2f}s / {total_sec:.1f}s  |  {phase_label}"
    tb = draw.textbbox((0, 0), t_text, font=f_time)
    tw = tb[2] - tb[0]
    draw_pill_label(
        draw,
        w - tw - 34,
        12,
        t_text,
        font=f_time,
        text_color=(230, 240, 255, 255),
        bg_color=(10, 14, 22, 185),
        border_color=(255, 255, 255, 75),
    )
    return im


# ---------------------------------------------------------------------------
# Auto-Localization of Semantic Zoom Regions
# ---------------------------------------------------------------------------

def detect_zoom_regions(
    cov_band: Image.Image,
    projected: Optional[List[Dict[str, Any]]],
    width: int,
    height: int,
) -> Dict[str, Tuple[int, int, int, int]]:
    """
    Auto-detects 4 semantic ship regions:
      - hull_planks: hull planks & specular highlight zone
      - mast_rigging: mast & thin rigging / upper yardarm
      - silhouette_waterline: silhouette & waterline AA boundary
      - uv_seam: region centered on best visible uv_seam landmark
    """
    bbox = cov_band.getbbox()
    if bbox is None:
        cx, cy = width * 0.5, height * 0.5
        default_box = clamp_crop_box(cx, cy, 120, 90, width, height)
        return {
            "hull_planks": default_box,
            "mast_rigging": default_box,
            "silhouette_waterline": default_box,
            "uv_seam": default_box,
        }

    bx0, by0, bx1, by1 = bbox
    bw = max(1, bx1 - bx0)
    bh = max(1, by1 - by0)
    scale = width / 1280.0
    crop_w = int(round(120 * scale))
    crop_h = int(round(90 * scale))

    visible_by_cat: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    if projected:
        for p in projected:
            if (
                p.get("inBounds")
                and not p.get("occluded")
                and float(p.get("ndv", 0.0)) >= 0.25
                and float(p.get("triAreaPx", 0.0)) >= 4.0
            ):
                visible_by_cat[str(p.get("category", ""))].append(p)

    # 1. Hull planks & specular highlight zone
    if visible_by_cat["plank"]:
        planks = visible_by_cat["plank"]
        hull_cx = sum(float(p["sx"]) for p in planks) / len(planks)
        hull_cy = sum(float(p["sy"]) for p in planks) / len(planks)
    else:
        hull_cx = bx0 + bw * 0.50
        hull_cy = by0 + bh * 0.72

    # 2. Mast & thin rigging / upper yardarm (top 42% of ship mask)
    mast_y1 = max(by0 + 1, int(round(by0 + bh * 0.42)))
    mast_crop = cov_band.crop((bx0, by0, bx1, mast_y1))
    mw, mh = mast_crop.size
    mbytes = mast_crop.tobytes()
    sum_x = 0.0
    sum_y = 0.0
    cnt = 0
    for idx, val in enumerate(mbytes):
        if val > 16:
            my, mx = divmod(idx, mw)
            sum_x += mx
            sum_y += my
            cnt += 1
    if cnt > 0:
        mast_cx = bx0 + sum_x / cnt
        mast_cy = by0 + sum_y / cnt
    else:
        mast_cx = bx0 + bw * 0.50
        mast_cy = by0 + bh * 0.22

    # 3. Silhouette & waterline AA boundary (find lower-hull edge pixel near y = by1 - 0.14*bh)
    probe_y = max(by0, min(by1 - 1, int(round(by1 - bh * 0.14))))
    row_strip = cov_band.crop((bx0, probe_y, bx1, probe_y + 1)).tobytes()
    edge_x = None
    for i, val in enumerate(row_strip):
        if val > 16:
            edge_x = bx0 + i
            break
    if edge_x is not None:
        sil_cx = float(edge_x) + crop_w * 0.12
        sil_cy = float(by1) - crop_h * 0.18
    else:
        sil_cx = bx0 + bw * 0.22
        sil_cy = by1 - bh * 0.10

    # 4. UV seam region (highest score visible uv_seam landmark)
    if visible_by_cat["uv_seam"]:
        best_seam = max(
            visible_by_cat["uv_seam"],
            key=lambda p: float(p.get("ndv", 0.0)) * math.sqrt(max(0.0, float(p.get("triAreaPx", 0.0)))),
        )
        seam_cx = float(best_seam["sx"])
        seam_cy = float(best_seam["sy"])
    else:
        seam_cx = bx0 + bw * 0.62
        seam_cy = by0 + bh * 0.65

    return {
        "hull_planks": clamp_crop_box(hull_cx, hull_cy, crop_w, crop_h, width, height),
        "mast_rigging": clamp_crop_box(mast_cx, mast_cy, crop_w, crop_h, width, height),
        "silhouette_waterline": clamp_crop_box(sil_cx, sil_cy, crop_w, crop_h, width, height),
        "uv_seam": clamp_crop_box(seam_cx, seam_cy, crop_w, crop_h, width, height),
    }


def save_zoom_crop_strips(
    panels: Dict[str, Image.Image],
    regions: Dict[str, Tuple[int, int, int, int]],
    scene: str,
    time_sec: float,
    res_tag: str,
    zoom_factor: int,
    out_dir: Path,
    fonts: FontManager,
) -> Dict[str, str]:
    """Saves 3x/4x nearest-neighbor 4-mode side-by-side zoom strips + a region overview map."""
    ensure_dir(out_dir)
    saved: Dict[str, str] = {}
    region_titles = {
        "hull_planks": "船体木板与高光区 (Hull Planks & Specular)",
        "mast_rigging": "桅杆、横桁与细索具 (Mast & Thin Rigging)",
        "silhouette_waterline": "轮廓与水线抗锯齿边界 (Silhouette & Waterline AA)",
        "uv_seam": "UV 接缝区域 (UV Seam Continuity)",
    }

    for rname, box in regions.items():
        x0, y0, x1, y1 = box
        cw, ch = x1 - x0, y1 - y0
        zw, zh = cw * zoom_factor, ch * zoom_factor
        strip_items: List[Tuple[str, Image.Image]] = []
        for mode in MODES_4WAY:
            crop = panels[mode].convert("RGB").crop(box)
            zoomed = crop.resize((zw, zh), Image.Resampling.NEAREST)
            strip_items.append((MODE_LABELS_ZH[mode], zoomed))

        strip = build_horizontal_strip(
            strip_items,
            title=f"{region_titles.get(rname, rname)} — {SCENE_LABELS_ZH.get(scene, scene)}",
            subtitle=f"t = {time_sec:.2f}s | {res_tag} | crop=({x0},{y0},{cw}x{ch}) | {zoom_factor}x Nearest-Neighbor (Lossless)",
            fonts=fonts,
        )
        fname = f"zoom_{scene}_{res_tag}_t{time_sec:04.2f}_{rname}_{zoom_factor}x.png"
        fpath = out_dir / fname
        strip.save(fpath, format="PNG", compress_level=4)
        saved[rname] = str(fpath)

    # Save region locator map on F3 frame
    loc = panels["f3"].convert("RGB").copy()
    draw = ImageDraw.Draw(loc, "RGBA")
    f_tag = fonts.get(15, bold=True)
    rcolors = {
        "hull_planks": (0, 230, 255, 255),
        "mast_rigging": (255, 215, 50, 255),
        "silhouette_waterline": (110, 255, 145, 255),
        "uv_seam": (255, 85, 225, 255),
    }
    for rname, box in regions.items():
        col = rcolors.get(rname, (255, 255, 255, 255))
        draw.rectangle(box, outline=col, width=2)
        draw_pill_label(
            draw,
            box[0],
            max(4, box[1] - 26),
            rname,
            font=f_tag,
            text_color=col,
            bg_color=(10, 14, 22, 200),
            border_color=col,
            pad_x=6,
            pad_y=2,
            radius=4,
        )
    map_path = out_dir / f"zoom_regions_map_{scene}_{res_tag}_t{time_sec:04.2f}.png"
    loc.save(map_path, format="PNG", compress_level=4)
    saved["regions_map"] = str(map_path)
    return saved


# ---------------------------------------------------------------------------
# Task 1: Keyframes, Contact Sheets & Zoomed Crops
# ---------------------------------------------------------------------------

def run_keyframes_and_sheets(
    session: WebGLSession,
    root_dir: Path,
    landmarks: List[Dict[str, Any]],
    base_w: int,
    base_h: int,
    hero_w: int,
    hero_h: int,
    fonts: FontManager,
) -> Dict[str, Any]:
    print("\n=== [1/4] Capturing Lossless Keyframes, Contact Sheets & Zoom Crops ===", flush=True)
    t0 = time.perf_counter()

    kf_root = ensure_dir(root_dir / "keyframes")
    raw_root = ensure_dir(kf_root / "raw")
    sheets_dir = ensure_dir(kf_root / "contact_sheets")
    zooms_dir = ensure_dir(kf_root / "zoom_crops")

    summary: Dict[str, Any] = {
        "raw_720p_count": 0,
        "raw_1080p_count": 0,
        "contact_sheets": [],
        "zoom_crops": {},
    }

    # Cache selected rendered panels for contact sheets, lamp strip, and zoom crops
    sheet_targets = {
        ("neutral_stress", 3.50): "contact_neutral_turn_t3.50.png",
        ("neutral_stress", 7.50): "contact_neutral_lamp_right_t7.50.png",
        ("harbor_cruise", 3.50): "contact_harbor_cruise_turn_t3.50.png",
        ("harbor_cruise", 7.50): "contact_harbor_cruise_lamp_right_t7.50.png",
        ("harbor_stress", 3.50): "contact_harbor_stress_turn_t3.50.png",
        ("harbor_stress", 7.50): "contact_harbor_stress_lamp_right_t7.50.png",
    }
    zoom_targets = {
        ("neutral_stress", 3.50),
        ("neutral_stress", 7.50),
        ("harbor_cruise", 3.50),
        ("harbor_cruise", 7.50),
        ("harbor_stress", 3.50),
    }
    harbor_lamp_seq: List[Tuple[str, Image.Image]] = []

    for scene in SCENES_ALL:
        scene_raw_dir = ensure_dir(raw_root / scene)
        for t in KEYFRAME_TIMES:
            need_sheet = (scene, t) in sheet_targets
            need_zoom = (scene, t) in zoom_targets
            need_lamp_seq = scene == "harbor_cruise" and t in (6.00, 6.75, 7.50, 8.25, 9.50)

            panels: Dict[str, Image.Image] = {}
            phase_label = derive_phase_label(t)
            projected = None

            for mode in MODES_4WAY:
                want_proj = landmarks if (need_zoom and mode == "f3") else None
                rr = session.render(
                    {
                        "scene": scene,
                        "mode": mode,
                        "viewLayout": "single",
                        "timeSec": t,
                        "width": base_w,
                        "height": base_h,
                    },
                    landmarks=want_proj,
                    decode_image=(need_sheet or need_zoom or need_lamp_seq),
                )
                out_path = scene_raw_dir / f"{scene}_{mode}_t{t:04.2f}_720p.png"
                save_raw_png(rr.raw_png, out_path)
                summary["raw_720p_count"] += 1
                if rr.info.get("phaseLabel"):
                    phase_label = str(rr.info["phaseLabel"])
                if want_proj is not None:
                    projected = rr.projected
                if need_sheet or need_zoom or (need_lamp_seq and mode == "f3"):
                    panels[mode] = rr.image

            if need_lamp_seq:
                harbor_lamp_seq.append((f"F3 @ t={t:.2f}s ({phase_label})", panels["f3"].resize((512, 288), Image.Resampling.LANCZOS)))

            if need_sheet:
                sheet_name = sheet_targets[(scene, t)]
                sheet_im = build_contact_sheet_2x2(
                    panels,
                    title=f"Exp F 4-Way Comparison — {SCENE_LABELS_ZH[scene]}",
                    subtitle=f"t = {t:.2f}s | {phase_label} | Native {base_w}x{base_h} per quadrant (Lossless PNG)",
                    fonts=fonts,
                )
                sheet_path = sheets_dir / sheet_name
                sheet_im.save(sheet_path, format="PNG", compress_level=4)
                summary["contact_sheets"].append(str(sheet_path))

            if need_zoom:
                mask_rr = session.render(
                    {
                        "scene": scene,
                        "mode": "mask",
                        "viewLayout": "single",
                        "timeSec": t,
                        "width": base_w,
                        "height": base_h,
                        "shipOnly": True,
                    }
                )
                cov_band = extract_cov_band(mask_rr.image)
                regions = detect_zoom_regions(cov_band, projected, base_w, base_h)
                saved_zooms = save_zoom_crop_strips(
                    panels,
                    regions,
                    scene=scene,
                    time_sec=t,
                    res_tag="720p",
                    zoom_factor=4,
                    out_dir=zooms_dir,
                    fonts=fonts,
                )
                summary["zoom_crops"][f"{scene}_720p_t{t:04.2f}"] = saved_zooms

        print(f"  [keyframes] {scene}: {len(KEYFRAME_TIMES) * len(MODES_4WAY)} lossless 720p PNGs captured", flush=True)

    # Lamp sequence strip on harbor_cruise F3
    if harbor_lamp_seq:
        lamp_strip = build_horizontal_strip(
            harbor_lamp_seq,
            title="暖灯动态扫光与关闭恢复序列 (Harbor Cruise — F3)",
            subtitle="t = 6.00s (静止基线) -> 6.75s (正面暖光) -> 7.50s (右侧峰值) -> 8.25s (回程) -> 9.50s (关闭恢复与 6.00s 完全一致)",
            fonts=fonts,
        )
        lamp_strip_path = sheets_dir / "contact_lamp_sequence_harbor_f3.png"
        lamp_strip.save(lamp_strip_path, format="PNG", compress_level=4)
        summary["contact_sheets"].append(str(lamp_strip_path))

    # Selected 1920x1080 hero frames
    hero_dir = ensure_dir(raw_root / "hero_1080p")
    hero_specs = [
        ("harbor_cruise", 3.50, "contact_1080p_harbor_cruise_t3.50.png", True),
        ("harbor_cruise", 7.50, "contact_1080p_harbor_cruise_lamp_t7.50.png", False),
        ("neutral_stress", 3.50, None, False),
    ]
    for scene, t, sheet_name, do_zoom in hero_specs:
        panels_1080: Dict[str, Image.Image] = {}
        phase_label = derive_phase_label(t)
        projected = None
        for mode in MODES_4WAY:
            want_proj = landmarks if (do_zoom and mode == "f3") else None
            rr = session.render(
                {
                    "scene": scene,
                    "mode": mode,
                    "viewLayout": "single",
                    "timeSec": t,
                    "width": hero_w,
                    "height": hero_h,
                },
                landmarks=want_proj,
                decode_image=(sheet_name is not None or do_zoom),
            )
            out_path = hero_dir / f"{scene}_{mode}_t{t:04.2f}_1080p.png"
            save_raw_png(rr.raw_png, out_path)
            summary["raw_1080p_count"] += 1
            if rr.info.get("phaseLabel"):
                phase_label = str(rr.info["phaseLabel"])
            if want_proj is not None:
                projected = rr.projected
            if sheet_name is not None or do_zoom:
                panels_1080[mode] = rr.image

        if sheet_name is not None:
            # Resize each 1080p panel to 1280x720 for crisp 2566x1502 sheet (keeps reviewable size while raw 1080p PNGs are saved verbatim)
            panels_sheet = {
                m: im.convert("RGB").resize((1280, 720), Image.Resampling.LANCZOS)
                for m, im in panels_1080.items()
            }
            sheet_im = build_contact_sheet_2x2(
                panels_sheet,
                title=f"Exp F 1080p Hero 4-Way — {SCENE_LABELS_ZH[scene]}",
                subtitle=f"t = {t:.2f}s | {phase_label} | Source {hero_w}x{hero_h} lossless PNGs saved in keyframes/raw/hero_1080p/",
                fonts=fonts,
            )
            sheet_path = sheets_dir / sheet_name
            sheet_im.save(sheet_path, format="PNG", compress_level=4)
            summary["contact_sheets"].append(str(sheet_path))

        if do_zoom:
            mask_rr = session.render(
                {
                    "scene": scene,
                    "mode": "mask",
                    "viewLayout": "single",
                    "timeSec": t,
                    "width": hero_w,
                    "height": hero_h,
                    "shipOnly": True,
                }
            )
            cov_band = extract_cov_band(mask_rr.image)
            regions = detect_zoom_regions(cov_band, projected, hero_w, hero_h)
            saved_zooms = save_zoom_crop_strips(
                panels_1080,
                regions,
                scene=scene,
                time_sec=t,
                res_tag="1080p",
                zoom_factor=3,
                out_dir=zooms_dir,
                fonts=fonts,
            )
            summary["zoom_crops"][f"{scene}_1080p_t{t:04.2f}"] = saved_zooms

    summary["elapsed_sec"] = round(time.perf_counter() - t0, 2)
    print(
        f"  [keyframes] Done in {summary['elapsed_sec']}s: "
        f"{summary['raw_720p_count']}x720p + {summary['raw_1080p_count']}x1080p raw PNGs, "
        f"{len(summary['contact_sheets'])} contact sheets, {len(summary['zoom_crops'])} zoom sets.",
        flush=True,
    )
    return summary


# ---------------------------------------------------------------------------
# Task 2: Strict Coverage Mask, Background Isolation & Diagnostic Controls
# ---------------------------------------------------------------------------

def run_mask_and_background_audit(
    session: WebGLSession,
    root_dir: Path,
    landmarks: List[Dict[str, Any]],
    width: int,
    height: int,
    fonts: FontManager,
) -> Dict[str, Any]:
    print("\n=== [2/4] Running Strict Coverage Mask & Zero-Diff Background Isolation Audit ===", flush=True)
    t0 = time.perf_counter()

    diffs_dir = ensure_dir(root_dir / "keyframes" / "mask_diffs")
    failures_dir = ensure_dir(diffs_dir / "failures")

    scene_timestamps = {
        "harbor_cruise": [round(i * 0.5, 2) for i in range(21)],   # 21 timestamps: 0.0..10.0
        "harbor_stress": [round(i * 0.5, 2) for i in range(21)],   # 21 timestamps: 0.0..10.0
        "neutral_stress": [round(i * 1.0, 2) for i in range(11)],  # 11 timestamps: 0.0..10.0
    }

    report: Dict[str, Any] = {
        "resolution": f"{width}x{height}",
        "mask_rule": "strict_exact_outside: cov == 0 (zero dilation, zero relaxation)",
        "halo_rule": "16 <= cov <= 239 AND frame_luma < min(local_interior_ship_luma, local_bg_luma) - 6",
        "scenes": {},
        "lamp_restoration": {},
        "diagnostics": {},
        "overall_pass": True,
    }

    bg_clean_cache: Dict[str, Image.Image] = {}
    failure_images: List[str] = []

    for scene, timestamps in scene_timestamps.items():
        bg_rr = session.render(
            {
                "scene": scene,
                "mode": "bg_only",
                "viewLayout": "single",
                "timeSec": 0.0,
                "width": width,
                "height": height,
                "shipOnly": False,
            }
        )
        bg_clean = bg_rr.image
        bg_clean_cache[scene] = bg_clean
        save_raw_png(bg_rr.raw_png, diffs_dir / f"{scene}_bg_clean.png")

        per_mode_agg: Dict[str, Dict[str, Any]] = {
            m: {
                "frames_checked": 0,
                "outside_changed_pixels_total": 0,
                "outside_changed_pixels_max": 0,
                "outside_failed_frames": 0,
                "max_outside_diff": 0,
                "alpha_max_diff": 0,
                "alpha_mismatch_pixels_max": 0,
                "clipped_missing_pixels_max": 0,
                "ghost_extra_pixels_max": 0,
                "halo_scores": [],
                "draw_calls": [],
                "vram_bytes": [],
            }
            for m in MODES_4WAY
        }
        frames_log: List[Dict[str, Any]] = []

        for t in timestamps:
            mask_rr = session.render(
                {
                    "scene": scene,
                    "mode": "mask",
                    "viewLayout": "single",
                    "timeSec": t,
                    "width": width,
                    "height": height,
                    "shipOnly": True,
                }
            )
            cov_band = extract_cov_band(mask_rr.image)
            gt_bbox = parse_ship_bbox(mask_rr.info.get("shipBboxPx"), cov_band, width, height)

            frame_entry: Dict[str, Any] = {
                "timeSec": t,
                "gt_ship_bbox_px": list(gt_bbox) if gt_bbox else None,
                "modes": {},
            }

            for mode in MODES_4WAY:
                comp_rr = session.render(
                    {
                        "scene": scene,
                        "mode": mode,
                        "viewLayout": "single",
                        "timeSec": t,
                        "width": width,
                        "height": height,
                        "shipOnly": False,
                    }
                )
                ship_rr = session.render(
                    {
                        "scene": scene,
                        "mode": mode,
                        "viewLayout": "single",
                        "timeSec": t,
                        "width": width,
                        "height": height,
                        "shipOnly": True,
                    }
                )

                out_metrics, outside_diff_l = compute_outside_background_audit(
                    comp_rr.image, bg_clean, cov_band
                )
                alpha_metrics = compute_alpha_audit(ship_rr.image, cov_band)
                halo_metrics = compute_edge_black_halo(comp_rr.image, bg_clean, cov_band)

                mode_rec = {
                    **out_metrics,
                    **alpha_metrics,
                    **halo_metrics,
                    "drawCalls": comp_rr.info.get("drawCalls"),
                    "scissorRectGl": comp_rr.info.get("scissorRectGl"),
                    "vramBytesEstimate": comp_rr.info.get("vramBytesEstimate"),
                }
                frame_entry["modes"][mode] = mode_rec

                agg = per_mode_agg[mode]
                agg["frames_checked"] += 1
                agg["outside_changed_pixels_total"] += out_metrics["outside_changed_pixels"]
                agg["outside_changed_pixels_max"] = max(
                    agg["outside_changed_pixels_max"], out_metrics["outside_changed_pixels"]
                )
                agg["max_outside_diff"] = max(agg["max_outside_diff"], out_metrics["max_outside_diff"])
                agg["alpha_max_diff"] = max(agg["alpha_max_diff"], alpha_metrics["alpha_max_diff"])
                agg["alpha_mismatch_pixels_max"] = max(
                    agg["alpha_mismatch_pixels_max"], alpha_metrics["alpha_mismatch_pixels"]
                )
                agg["clipped_missing_pixels_max"] = max(
                    agg["clipped_missing_pixels_max"], alpha_metrics["clipped_missing_pixels"]
                )
                agg["ghost_extra_pixels_max"] = max(
                    agg["ghost_extra_pixels_max"], alpha_metrics["ghost_extra_pixels"]
                )
                agg["halo_scores"].append(halo_metrics["edge_black_halo_score"])
                if comp_rr.info.get("drawCalls") is not None:
                    agg["draw_calls"].append(comp_rr.info["drawCalls"])
                if comp_rr.info.get("vramBytesEstimate") is not None:
                    agg["vram_bytes"].append(comp_rr.info["vramBytesEstimate"])

                # Automatic failure capture if ANY pixel outside mask changed!
                if out_metrics["outside_changed_pixels"] > 0:
                    agg["outside_failed_frames"] += 1
                    report["overall_pass"] = False
                    outside_mask = cov_band.point(lambda v: 255 if v == 0 else 0, mode="L")
                    diff_vis = make_amplified_diff_image(
                        comp_rr.image, bg_clean, gain=16, mask_l=outside_mask
                    )
                    fail_strip = build_horizontal_strip(
                        [
                            (f"Failure Frame ({mode} @ t={t:.2f}s)", comp_rr.image.convert("RGB")),
                            (
                                f"16x Amplified Outside-Mask Diff (changed={out_metrics['outside_changed_pixels']}, max={out_metrics['max_outside_diff']})",
                                diff_vis,
                            ),
                        ],
                        title=f"BACKGROUND ISOLATION FAILURE — {scene} / {mode}",
                        subtitle=f"t={t:.2f}s | strictly cov==0 outside pixels modified!",
                        fonts=fonts,
                    )
                    fail_path = failures_dir / f"FAIL_{scene}_{mode}_t{t:05.2f}_outside_diff.png"
                    fail_strip.save(fail_path, format="PNG", compress_level=4)
                    failure_images.append(str(fail_path))

            frames_log.append(frame_entry)

        # Finalize scene mode summaries
        scene_summary: Dict[str, Any] = {}
        for mode, agg in per_mode_agg.items():
            hscores = agg["halo_scores"]
            scene_summary[mode] = {
                "frames_checked": agg["frames_checked"],
                "all_zero_outside_diff": agg["outside_changed_pixels_total"] == 0,
                "outside_failed_frames": agg["outside_failed_frames"],
                "outside_changed_pixels_total": agg["outside_changed_pixels_total"],
                "outside_changed_pixels_max": agg["outside_changed_pixels_max"],
                "max_outside_diff": agg["max_outside_diff"],
                "alpha_max_diff": agg["alpha_max_diff"],
                "alpha_mismatch_pixels_max": agg["alpha_mismatch_pixels_max"],
                "clipped_missing_pixels_max": agg["clipped_missing_pixels_max"],
                "ghost_extra_pixels_max": agg["ghost_extra_pixels_max"],
                "mean_edge_black_halo_score": round(statistics.fmean(hscores), 6) if hscores else 0.0,
                "max_edge_black_halo_score": round(max(hscores), 6) if hscores else 0.0,
                "mean_draw_calls": round(statistics.fmean(agg["draw_calls"]), 2) if agg["draw_calls"] else None,
                "max_vram_bytes_estimate": max(agg["vram_bytes"]) if agg["vram_bytes"] else None,
            }

        report["scenes"][scene] = {
            "timestamps_count": len(timestamps),
            "summary_by_mode": scene_summary,
            "frames": frames_log,
        }
        print(
            f"  [mask_audit] {scene} ({len(timestamps)} timestamps): "
            + ", ".join(
                f"{m}:out_px={scene_summary[m]['outside_changed_pixels_total']}/a_max={scene_summary[m]['alpha_max_diff']}/halo={scene_summary[m]['mean_edge_black_halo_score']:.4f}"
                for m in MODES_4WAY
            ),
            flush=True,
        )

    # ------------------------------------------------------------------
    # Lamp Restoration Verification: exact lossless diff t=9.50 vs t=6.00
    # ------------------------------------------------------------------
    print("  [mask_audit] Verifying warm lamp restoration (t=9.50 vs t=6.00)...", flush=True)
    for scene in SCENES_ALL:
        report["lamp_restoration"][scene] = {}
        for mode in MODES_4WAY:
            r6 = session.render(
                {"scene": scene, "mode": mode, "timeSec": 6.00, "width": width, "height": height}
            )
            r95 = session.render(
                {"scene": scene, "mode": mode, "timeSec": 9.50, "width": width, "height": height}
            )
            diff_stats = compute_exact_rgba_diff(r6.image, r95.image)
            diff_stats["pass_exact_zero"] = diff_stats["changed_pixels"] == 0
            if not diff_stats["pass_exact_zero"]:
                report["overall_pass"] = False
            report["lamp_restoration"][scene][mode] = diff_stats

    # ------------------------------------------------------------------
    # Diagnostic 1: Original T7 Fixed Crop Box Failure (t7FixedCropDiag=True)
    # ------------------------------------------------------------------
    print("  [mask_audit] Capturing Diagnostic 1: T7 Fixed Crop Box failure...", flush=True)
    diag_crop_results: Dict[str, Any] = {}
    for scene, tag in [("harbor_cruise", "harbor"), ("neutral_stress", "neutral")]:
        probe_times = [0.50, 2.25, 3.50, 4.75, 6.00]
        probe_records = []
        best_case = None
        for pt in probe_times:
            mask_rr = session.render(
                {"scene": scene, "mode": "mask", "timeSec": pt, "width": width, "height": height, "shipOnly": True}
            )
            cov_band = extract_cov_band(mask_rr.image)
            diag_ship_rr = session.render(
                {
                    "scene": scene,
                    "mode": "f0_on",
                    "timeSec": pt,
                    "width": width,
                    "height": height,
                    "t7FixedCropDiag": True,
                    "shipOnly": True,
                }
            )
            a_audit = compute_alpha_audit(diag_ship_rr.image, cov_band)
            rec = {"timeSec": pt, **a_audit}
            probe_records.append(rec)
            if best_case is None or a_audit["clipped_missing_pixels"] > best_case["clipped_missing_pixels"]:
                best_case = {
                    "timeSec": pt,
                    "cov_band": cov_band,
                    "diag_ship": diag_ship_rr.image,
                    **a_audit,
                }

        assert best_case is not None
        bt = best_case["timeSec"]
        gt_comp = session.render(
            {"scene": scene, "mode": "f0_on", "timeSec": bt, "width": width, "height": height}
        ).image
        diag_comp = session.render(
            {
                "scene": scene,
                "mode": "f0_on",
                "timeSec": bt,
                "width": width,
                "height": height,
                "t7FixedCropDiag": True,
            }
        ).image
        diag_out, _ = compute_outside_background_audit(diag_comp, bg_clean_cache[scene], best_case["cov_band"])
        clip_vis = make_clipped_alpha_vis(gt_comp, best_case["diag_ship"], best_case["cov_band"])

        # Crop generously around union of gt + diag ship bbox so the failure is crystal clear
        gt_bb = best_case["cov_band"].getbbox() or (0, 0, width, height)
        pad = 64
        view_box = (
            max(0, gt_bb[0] - pad),
            max(0, gt_bb[1] - pad),
            min(width, gt_bb[2] + pad),
            min(height, gt_bb[3] + pad),
        )
        strip = build_horizontal_strip(
            [
                ("修复后动态 Scissor (F0 开)", gt_comp.convert("RGB").crop(view_box)),
                ("原 T7 固定裁切框 (t7FixedCropDiag=true)", diag_comp.convert("RGB").crop(view_box)),
                (
                    f"裁剪缺失像素标红 (clipped={best_case['clipped_missing_pixels']} px)",
                    clip_vis.crop(view_box),
                ),
            ],
            title=f"反例诊断 1: T7 固定裁切框失效对比 — {SCENE_LABELS_ZH[scene]}",
            subtitle=(
                f"worst t={bt:.2f}s | clipped_missing={best_case['clipped_missing_pixels']} px | "
                f"alpha_mismatch={best_case['alpha_mismatch_pixels']} px | "
                f"outside_changed={diag_out['outside_changed_pixels']} px"
            ),
            fonts=fonts,
        )
        out_path = diffs_dir / f"diag_t7_fixed_crop_{tag}.png"
        strip.save(out_path, format="PNG", compress_level=4)

        # Also check t7OriginalDiag at t=3.50 for completeness
        mask_35 = session.render(
            {"scene": scene, "mode": "mask", "timeSec": 3.50, "width": width, "height": height, "shipOnly": True}
        )
        cov_35 = extract_cov_band(mask_35.image)
        orig_comp_35 = session.render(
            {
                "scene": scene,
                "mode": "f0_on",
                "timeSec": 3.50,
                "width": width,
                "height": height,
                "t7OriginalDiag": True,
            }
        ).image
        orig_ship_35 = session.render(
            {
                "scene": scene,
                "mode": "f0_on",
                "timeSec": 3.50,
                "width": width,
                "height": height,
                "t7OriginalDiag": True,
                "shipOnly": True,
            }
        ).image
        orig_out_35, _ = compute_outside_background_audit(orig_comp_35, bg_clean_cache[scene], cov_35)
        orig_alpha_35 = compute_alpha_audit(orig_ship_35, cov_35)
        orig_halo_35 = compute_edge_black_halo(orig_comp_35, bg_clean_cache[scene], cov_35)

        diag_crop_results[scene] = {
            "worst_timeSec": bt,
            "clipped_missing_pixels": best_case["clipped_missing_pixels"],
            "alpha_mismatch_pixels": best_case["alpha_mismatch_pixels"],
            "ghost_extra_pixels": best_case["ghost_extra_pixels"],
            "outside_changed_pixels": diag_out["outside_changed_pixels"],
            "probed_timestamps": probe_records,
            "image_path": str(out_path),
            "t7_original_diag_t3_50": {
                **orig_out_35,
                **orig_alpha_35,
                **orig_halo_35,
            },
        }
    report["diagnostics"]["t7_fixed_crop_failure"] = diag_crop_results

    # ------------------------------------------------------------------
    # Diagnostic 2: Straight-Alpha vs Premultiplied-Alpha Edge Black Fringe
    # ------------------------------------------------------------------
    print("  [mask_audit] Capturing Diagnostic 2: Straight vs Premultiplied Alpha black fringe...", flush=True)
    diag_alpha_results: Dict[str, Any] = {}
    for scene, tag in [("harbor_cruise", "harbor"), ("neutral_stress", "neutral")]:
        dt = 3.50
        mask_rr = session.render(
            {"scene": scene, "mode": "mask", "timeSec": dt, "width": width, "height": height, "shipOnly": True}
        )
        cov_band = extract_cov_band(mask_rr.image)
        premul_rr = session.render(
            {
                "scene": scene,
                "mode": "f0_on",
                "timeSec": dt,
                "width": width,
                "height": height,
                "straightAlphaDiag": False,
            },
            landmarks=landmarks,
        )
        straight_rr = session.render(
            {
                "scene": scene,
                "mode": "f0_on",
                "timeSec": dt,
                "width": width,
                "height": height,
                "straightAlphaDiag": True,
            }
        )
        halo_premul = compute_edge_black_halo(premul_rr.image, bg_clean_cache[scene], cov_band)
        halo_straight = compute_edge_black_halo(straight_rr.image, bg_clean_cache[scene], cov_band)

        regions = detect_zoom_regions(cov_band, premul_rr.projected, width, height)
        sil_box = regions["silhouette_waterline"]
        zw = (sil_box[2] - sil_box[0]) * 4
        zh = (sil_box[3] - sil_box[1]) * 4
        diff_vis = make_amplified_diff_image(premul_rr.image, straight_rr.image, gain=8)

        strip = build_horizontal_strip(
            [
                (
                    f"预乘 Alpha (正确) halo={halo_premul['edge_black_halo_score']*100:.2f}% ({halo_premul['black_halo_pixels']}px)",
                    premul_rr.image.convert("RGB").crop(sil_box).resize((zw, zh), Image.Resampling.NEAREST),
                ),
                (
                    f"直通 Alpha 反例 halo={halo_straight['edge_black_halo_score']*100:.2f}% ({halo_straight['black_halo_pixels']}px)",
                    straight_rr.image.convert("RGB").crop(sil_box).resize((zw, zh), Image.Resampling.NEAREST),
                ),
                (
                    "8x 放大差异图 (黑边轮廓高亮)",
                    diff_vis.crop(sil_box).resize((zw, zh), Image.Resampling.NEAREST),
                ),
            ],
            title=f"反例诊断 2: 预乘 Alpha vs 直通 Alpha 黑边对比 — {SCENE_LABELS_ZH[scene]}",
            subtitle=f"t={dt:.2f}s | mode=f0_on | 4x Nearest-Neighbor silhouette crop {sil_box}",
            fonts=fonts,
        )
        out_path = diffs_dir / f"diag_straight_vs_premul_alpha_{tag}.png"
        strip.save(out_path, format="PNG", compress_level=4)

        diag_alpha_results[scene] = {
            "timeSec": dt,
            "premultiplied": halo_premul,
            "straight_alpha_diag": halo_straight,
            "image_path": str(out_path),
        }
    report["diagnostics"]["straight_vs_premultiplied_alpha"] = diag_alpha_results

    # ------------------------------------------------------------------
    # Diagnostic 3: T7 Kuwahara mat2 SR Bug vs Fixed Transpose Ablation
    # ------------------------------------------------------------------
    print("  [mask_audit] Capturing Diagnostic 3: Kuwahara mat2 SR transpose ablation...", flush=True)
    diag_sr_results: Dict[str, Any] = {}
    for scene, tag in [("neutral_stress", "neutral"), ("harbor_cruise", "harbor")]:
        dt = 3.50
        mask_rr = session.render(
            {"scene": scene, "mode": "mask", "timeSec": dt, "width": width, "height": height, "shipOnly": True}
        )
        cov_band = extract_cov_band(mask_rr.image)
        fixed_rr = session.render(
            {
                "scene": scene,
                "mode": "f0_on",
                "timeSec": dt,
                "width": width,
                "height": height,
                "fixMat2SR": True,
            },
            landmarks=landmarks,
        )
        buggy_rr = session.render(
            {
                "scene": scene,
                "mode": "f0_on",
                "timeSec": dt,
                "width": width,
                "height": height,
                "fixMat2SR": False,
            }
        )
        interior_diff = compute_masked_diff(fixed_rr.image, buggy_rr.image, cov_band)
        regions = detect_zoom_regions(cov_band, fixed_rr.projected, width, height)
        mast_box = regions["mast_rigging"]
        zw = (mast_box[2] - mast_box[0]) * 4
        zh = (mast_box[3] - mast_box[1]) * 4
        diff_vis = make_amplified_diff_image(fixed_rr.image, buggy_rr.image, gain=8, mask_l=cov_band)

        strip = build_horizontal_strip(
            [
                ("原 T7 mat2 SR 未转置 Bug (fixMat2SR=false)", buggy_rr.image.convert("RGB").crop(mast_box).resize((zw, zh), Image.Resampling.NEAREST)),
                ("修复后正确旋转张量 (fixMat2SR=true)", fixed_rr.image.convert("RGB").crop(mast_box).resize((zw, zh), Image.Resampling.NEAREST)),
                (
                    f"8x 船体差异 (changed={interior_diff['changed_pixels']}px, max={interior_diff['max_diff']})",
                    diff_vis.crop(mast_box).resize((zw, zh), Image.Resampling.NEAREST),
                ),
            ],
            title=f"消融诊断 3: Kuwahara mat2 SR 旋转方向 Bug vs 修复 — {SCENE_LABELS_ZH[scene]}",
            subtitle=f"t={dt:.2f}s | mode=f0_on | 4x Nearest-Neighbor mast/rigging crop {mast_box}",
            fonts=fonts,
        )
        out_path = diffs_dir / f"diag_kuwahara_mat2sr_ablation_{tag}.png"
        strip.save(out_path, format="PNG", compress_level=4)

        diag_sr_results[scene] = {
            "timeSec": dt,
            "interior_diff": interior_diff,
            "image_path": str(out_path),
        }
    report["diagnostics"]["kuwahara_mat2sr_ablation"] = diag_sr_results
    report["failure_images"] = failure_images
    report["elapsed_sec"] = round(time.perf_counter() - t0, 2)

    out_json = ensure_dir(root_dir / "logs") / "mask_audit.json"
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  [mask_audit] Wrote {out_json} in {report['elapsed_sec']}s (overall_pass={report['overall_pass']})", flush=True)
    return report


# ---------------------------------------------------------------------------
# Task 3: Surface-Point Landmark Tracking & F3 Brushstroke Stability
# ---------------------------------------------------------------------------

def _percentile(sorted_vals: Sequence[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    n = len(sorted_vals)
    if n == 1:
        return float(sorted_vals[0])
    pos = (pct / 100.0) * (n - 1)
    lo = int(math.floor(pos))
    hi = min(n - 1, lo + 1)
    frac = pos - lo
    return float(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac)


def _summarize_scalar(vals: Sequence[float], include_low: bool = False) -> Dict[str, Any]:
    if not vals:
        out = {"mean": None, "median": None, "p95": None, "max": None}
        if include_low:
            out.update({"p05": None, "min": None})
        return out
    sv = sorted(vals)
    out = {
        "mean": round(float(statistics.fmean(sv)), 4),
        "median": round(_percentile(sv, 50.0), 4),
        "p95": round(_percentile(sv, 95.0), 4),
        "max": round(float(sv[-1]), 4),
    }
    if include_low:
        out["p05"] = round(_percentile(sv, 5.0), 4)
        out["min"] = round(float(sv[0]), 4)
    return out


def _extract_tri_verts_2d(proj: Dict[str, Any]) -> Optional[List[Tuple[float, float]]]:
    verts = proj.get("triScreenVerts")
    if not isinstance(verts, (list, tuple)) or len(verts) < 3:
        return None
    out: List[Tuple[float, float]] = []
    for v in verts[:3]:
        if isinstance(v, (list, tuple)) and len(v) >= 2:
            out.append((float(v[0]), float(v[1])))
        elif isinstance(v, dict) and "x" in v and "y" in v:
            out.append((float(v["x"]), float(v["y"])))
        else:
            return None
    return out


def _compute_inv_jacobian(
    prev_proj: Dict[str, Any],
    curr_proj: Dict[str, Any],
) -> Tuple[float, float, float, float, bool]:
    """
    Computes inverse 2D local affine Jacobian J^{-1} mapping frame k local offsets
    back into frame k-1 local offsets (so frame k-1 patch is warped into frame k tangent).
    Falls back to identity (pure translation) when triangle is near-singular (|det| < 1e-2)
    or extreme distortion. Returns (j00, j01, j10, j11, used_fallback).
    """
    p_verts = _extract_tri_verts_2d(prev_proj)
    q_verts = _extract_tri_verts_2d(curr_proj)
    if p_verts is None or q_verts is None:
        return (1.0, 0.0, 0.0, 1.0, True)

    u1x = p_verts[1][0] - p_verts[0][0]
    u1y = p_verts[1][1] - p_verts[0][1]
    u2x = p_verts[2][0] - p_verts[0][0]
    u2y = p_verts[2][1] - p_verts[0][1]

    v1x = q_verts[1][0] - q_verts[0][0]
    v1y = q_verts[1][1] - q_verts[0][1]
    v2x = q_verts[2][0] - q_verts[0][0]
    v2y = q_verts[2][1] - q_verts[0][1]

    det_u = u1x * u2y - u2x * u1y
    det_v = v1x * v2y - v2x * v1y
    if abs(det_u) < 1e-2 or abs(det_v) < 1e-2:
        return (1.0, 0.0, 0.0, 1.0, True)

    inv_det_v = 1.0 / det_v
    j00 = (u1x * v2y - u2x * v1y) * inv_det_v
    j01 = (-u1x * v2x + u2x * v1x) * inv_det_v
    j10 = (u1y * v2y - u2y * v1y) * inv_det_v
    j11 = (-u1y * v2x + u2y * v1x) * inv_det_v

    frob_sq = j00 * j00 + j01 * j01 + j10 * j10 + j11 * j11
    if not math.isfinite(frob_sq) or frob_sq > 16.0 or frob_sq < 0.05:
        return (1.0, 0.0, 0.0, 1.0, True)
    return (j00, j01, j10, j11, False)


def _bilinear_sample(buf: bytes, width: int, height: int, fx: float, fy: float) -> float:
    max_x = width - 1.0001
    max_y = height - 1.0001
    if fx < 0.0:
        fx = 0.0
    elif fx > max_x:
        fx = max_x
    if fy < 0.0:
        fy = 0.0
    elif fy > max_y:
        fy = max_y
    x0 = int(fx)
    y0 = int(fy)
    tx = fx - x0
    ty = fy - y0
    idx = y0 * width + x0
    v00 = buf[idx]
    v10 = buf[idx + 1]
    v01 = buf[idx + width]
    v11 = buf[idx + width + 1]
    top = v00 + (v10 - v00) * tx
    bot = v01 + (v11 - v01) * tx
    return top + (bot - top) * ty


def _track_landmark_patch_zncc(
    prev_luma: bytes,
    curr_luma: bytes,
    width: int,
    height: int,
    prev_sx: float,
    prev_sy: float,
    curr_sx: float,
    curr_sy: float,
    jinv: Tuple[float, float, float, float],
    patch_radius: int = 5,
    search_radius: int = 6,
    min_std: float = 1.5,
) -> Optional[Dict[str, float]]:
    """
    Warps an 11x11 patch around (prev_sx, prev_sy) via J^{-1} into frame k tangent space,
    searches integer shifts [-6..+6]^2 around (curr_sx, curr_sy) using ZNCC + C-speed math.sumprod,
    and refines peak with 2D parabolic sub-pixel fitting.
    Returns None if template std < min_std (low-contrast patch).
    """
    p_size = 2 * patch_radius + 1       # 11
    n_pix = p_size * p_size             # 121
    g_radius = patch_radius + search_radius  # 11
    g_size = 2 * g_radius + 1           # 23
    s_size = 2 * search_radius + 1      # 13

    j00, j01, j10, j11 = jinv

    # 1. Sample 11x11 warped template T from frame k-1
    T: List[float] = [0.0] * n_pix
    t_sum = 0.0
    t_idx = 0
    for oy in range(-patch_radius, patch_radius + 1):
        for ox in range(-patch_radius, patch_radius + 1):
            fx = prev_sx + j00 * ox + j01 * oy
            fy = prev_sy + j10 * ox + j11 * oy
            val = _bilinear_sample(prev_luma, width, height, fx, fy)
            T[t_idx] = val
            t_sum += val
            t_idx += 1

    mean_t = t_sum / n_pix
    T0 = [v - mean_t for v in T]
    ss_t = math.sumprod(T0, T0)
    std_t = math.sqrt(ss_t / n_pix)
    if std_t < min_std or ss_t <= 1e-9:
        return None

    inv_norm_t = 1.0 / math.sqrt(ss_t)
    T_hat_rows = [
        [T0[r * p_size + c] * inv_norm_t for c in range(p_size)]
        for r in range(p_size)
    ]

    # 2. Sample 23x23 sub-pixel-aligned grid G around (curr_sx, curr_sy) ONCE
    G_rows: List[List[float]] = []
    # Also build 2D integral images (sum and sum_sq) of size (g_size+1) x (g_size+1)
    sat_1 = [[0.0] * (g_size + 1) for _ in range(g_size + 1)]
    sat_2 = [[0.0] * (g_size + 1) for _ in range(g_size + 1)]

    for gy_i, gy in enumerate(range(-g_radius, g_radius + 1)):
        fy = curr_sy + gy
        row_vals = [0.0] * g_size
        r_sum1 = 0.0
        r_sum2 = 0.0
        prev_sat1 = sat_1[gy_i]
        cur_sat1 = sat_1[gy_i + 1]
        prev_sat2 = sat_2[gy_i]
        cur_sat2 = sat_2[gy_i + 1]
        for gx_i, gx in enumerate(range(-g_radius, g_radius + 1)):
            v = _bilinear_sample(curr_luma, width, height, curr_sx + gx, fy)
            row_vals[gx_i] = v
            r_sum1 += v
            r_sum2 += v * v
            cur_sat1[gx_i + 1] = prev_sat1[gx_i + 1] + r_sum1
            cur_sat2[gx_i + 1] = prev_sat2[gx_i + 1] + r_sum2
        G_rows.append(row_vals)

    # 3. Flicker MAD at zero shift (dy=0, dx=0 -> top-left at (search_radius, search_radius))
    mad_sum = 0.0
    t_idx = 0
    for r in range(p_size):
        g_row = G_rows[search_radius + r]
        for c in range(p_size):
            mad_sum += abs(T[t_idx] - g_row[search_radius + c])
            t_idx += 1
    flicker_mad = mad_sum / n_pix

    # 4. ZNCC search across 13x13 shifts using C-speed math.sumprod
    sumprod = math.sumprod
    inv_n = 1.0 / n_pix
    ncc_grid = [[0.0] * s_size for _ in range(s_size)]
    best_ncc = -2.0
    best_ix = search_radius
    best_iy = search_radius

    for iy in range(s_size):
        y1 = iy + p_size
        s1_top = sat_1[iy]
        s1_bot = sat_1[y1]
        s2_top = sat_2[iy]
        s2_bot = sat_2[y1]
        g_slice_rows = G_rows[iy:y1]
        grid_row = ncc_grid[iy]

        for ix in range(s_size):
            x1 = ix + p_size
            sum_p = s1_bot[x1] - s1_top[x1] - s1_bot[ix] + s1_top[ix]
            sum_p2 = s2_bot[x1] - s2_top[x1] - s2_bot[ix] + s2_top[ix]
            var_p = sum_p2 - (sum_p * sum_p) * inv_n
            if var_p <= 1e-6:
                ncc = 0.0
            else:
                dot = 0.0
                for r in range(p_size):
                    dot += sumprod(T_hat_rows[r], g_slice_rows[r][ix:x1])
                ncc = dot / math.sqrt(var_p)
                if ncc > 1.0:
                    ncc = 1.0
                elif ncc < -1.0:
                    ncc = -1.0
            grid_row[ix] = ncc
            if ncc > best_ncc:
                best_ncc = ncc
                best_ix = ix
                best_iy = iy

    # 5. 2D parabolic sub-pixel refinement around (best_ix, best_iy)
    sub_x = 0.0
    if 0 < best_ix < s_size - 1:
        cm = ncc_grid[best_iy][best_ix - 1]
        c0 = ncc_grid[best_iy][best_ix]
        cp = ncc_grid[best_iy][best_ix + 1]
        denom = cm - 2.0 * c0 + cp
        if denom < -1e-9:
            sub_x = max(-0.5, min(0.5, 0.5 * (cm - cp) / denom))

    sub_y = 0.0
    if 0 < best_iy < s_size - 1:
        cm = ncc_grid[best_iy - 1][best_ix]
        c0 = ncc_grid[best_iy][best_ix]
        cp = ncc_grid[best_iy + 1][best_ix]
        denom = cm - 2.0 * c0 + cp
        if denom < -1e-9:
            sub_y = max(-0.5, min(0.5, 0.5 * (cm - cp) / denom))

    dx_sub = (best_ix - search_radius) + sub_x
    dy_sub = (best_iy - search_radius) + sub_y
    drift_px = math.hypot(dx_sub, dy_sub)
    ncc_at_zero = ncc_grid[search_radius][search_radius]

    return {
        "drift_px": drift_px,
        "dx_sub": dx_sub,
        "dy_sub": dy_sub,
        "ncc_at_zero": ncc_at_zero,
        "ncc_best": best_ncc,
        "flicker_mad": flicker_mad,
        "template_std": std_t,
    }


def _classify_landmark_visibility(
    p: Dict[str, Any],
    width: int,
    height: int,
    edge_margin: float = 12.0,
    min_ndv: float = 0.30,
    min_tri_area: float = 6.0,
) -> Tuple[bool, str]:
    sx = float(p.get("sx", -1.0))
    sy = float(p.get("sy", -1.0))
    if (
        not p.get("inBounds", False)
        or not math.isfinite(sx)
        or not math.isfinite(sy)
        or sx < edge_margin
        or sx > (width - 1.0 - edge_margin)
        or sy < edge_margin
        or sy > (height - 1.0 - edge_margin)
    ):
        return (False, "oob")
    if bool(p.get("occluded", False)):
        return (False, "occluded")
    if float(p.get("ndv", 0.0)) < min_ndv:
        return (False, "backfacing")
    if float(p.get("triAreaPx", 0.0)) < min_tri_area:
        return (False, "too_small")
    return (True, "visible")


def draw_landmarks_overlay_image(
    base_rgba: Image.Image,
    projected: List[Dict[str, Any]],
    scene: str,
    time_sec: float,
    fonts: FontManager,
) -> Image.Image:
    """Draws all 22 landmarks color-coded by category (filled=visible, hollow gray=culled)."""
    im = base_rgba.convert("RGB").copy()
    w, h = im.size
    draw = ImageDraw.Draw(im, "RGBA")
    f_lbl = fonts.get(12, bold=True)
    f_hdr = fonts.get(17, bold=True)

    vis_count = 0
    for p in projected:
        ok, reason = _classify_landmark_visibility(p, w, h)
        sx = float(p.get("sx", -100.0))
        sy = float(p.get("sy", -100.0))
        if not (0 <= sx < w and 0 <= sy < h):
            continue
        cat = str(p.get("category", "plank"))
        col = CATEGORY_COLORS.get(cat, (255, 255, 255))
        lid = str(p.get("id", ""))
        if ok:
            vis_count += 1
            r = 5
            draw.ellipse((sx - r - 1, sy - r - 1, sx + r + 1, sy + r + 1), fill=(0, 0, 0, 220))
            draw.ellipse((sx - r, sy - r, sx + r, sy + r), fill=col + (255,))
            draw.text((sx + 7, sy - 7), lid, font=f_lbl, fill=(0, 0, 0, 220))
            draw.text((sx + 6, sy - 8), lid, font=f_lbl, fill=col + (255,))
        else:
            r = 4
            draw.ellipse((sx - r, sy - r, sx + r, sy + r), outline=(170, 175, 185, 160), width=1)

    draw_pill_label(
        draw,
        14,
        12,
        f"22 表面锚点投影 ({vis_count} 可见) — {SCENE_LABELS_ZH.get(scene, scene)} @ t={time_sec:.2f}s",
        font=f_hdr,
    )
    # Legend
    lx = 14
    ly = h - 42
    for cat, cname in [("plank", "plank 船板"), ("gunwale", "gunwale 舷墙"), ("uv_seam", "uv_seam UV接缝")]:
        col = CATEGORY_COLORS[cat]
        box = draw_pill_label(draw, lx, ly, f"● {cname}", font=fonts.get(13, bold=True), text_color=col + (255,))
        lx = box[2] + 8
    draw_pill_label(
        draw,
        lx,
        ly,
        "○ 遮挡/背向/过小剔除",
        font=fonts.get(13, bold=True),
        text_color=(180, 185, 195, 255),
    )
    return im


def save_worst_flicker_evidence(
    worst_blob: Dict[str, Any],
    scene: str,
    mode: str,
    out_path: Path,
    fonts: FontManager,
) -> None:
    """Saves zoomed visual diagnostic strip of the exact worst flicker frame."""
    prev_im: Image.Image = worst_blob["prev_rgba"].convert("RGB")
    curr_im: Image.Image = worst_blob["curr_rgba"].convert("RGB")
    rec: Dict[str, Any] = worst_blob["record"]
    w, h = curr_im.size

    psx, psy = float(rec["prev_sx"]), float(rec["prev_sy"])
    csx, csy = float(rec["sx"]), float(rec["sy"])
    dx_sub, dy_sub = float(rec["dx_sub"]), float(rec["dy_sub"])

    # Context crop 64x64 zoomed 6x -> 384x384
    crop_sz = 64
    zoom = 6
    zsz = crop_sz * zoom

    pbox = clamp_crop_box(psx, psy, crop_sz, crop_sz, w, h)
    cbox = clamp_crop_box(csx, csy, crop_sz, crop_sz, w, h)

    # Panel 1: Overview frame scaled to height zsz
    ov_w = int(round(zsz * (w / h)))
    ov = curr_im.resize((ov_w, zsz), Image.Resampling.LANCZOS)
    ov_draw = ImageDraw.Draw(ov, "RGBA")
    sx_s = csx * (ov_w / w)
    sy_s = csy * (zsz / h)
    ov_draw.rectangle((sx_s - 18, sy_s - 18, sx_s + 18, sy_s + 18), outline=(255, 55, 75, 255), width=2)

    # Panel 2: Prev frame 6x NN crop centered on prev landmark
    p_zoom = prev_im.crop(pbox).resize((zsz, zsz), Image.Resampling.NEAREST)
    p_draw = ImageDraw.Draw(p_zoom, "RGBA")
    plx = (psx - pbox[0]) * zoom
    ply = (psy - pbox[1]) * zoom
    half_p = 5.5 * zoom
    p_draw.rectangle((plx - half_p, ply - half_p, plx + half_p, ply + half_p), outline=(90, 255, 130, 220), width=2)
    p_draw.line([(plx - 10, ply), (plx + 10, ply)], fill=(90, 255, 130, 255), width=2)
    p_draw.line([(plx, ply - 10), (plx, ply + 10)], fill=(90, 255, 130, 255), width=2)

    # Panel 3: Curr frame 6x NN crop centered on projected curr landmark + ZNCC tracked peak
    c_zoom = curr_im.crop(cbox).resize((zsz, zsz), Image.Resampling.NEAREST)
    c_draw = ImageDraw.Draw(c_zoom, "RGBA")
    clx = (csx - cbox[0]) * zoom
    cly = (csy - cbox[1]) * zoom
    c_draw.rectangle((clx - half_p, cly - half_p, clx + half_p, cly + half_p), outline=(90, 255, 130, 220), width=2)
    c_draw.line([(clx - 10, cly), (clx + 10, cly)], fill=(90, 255, 130, 255), width=2)
    c_draw.line([(clx, cly - 10), (clx, cly + 10)], fill=(90, 255, 130, 255), width=2)
    # Tracked ZNCC peak in yellow
    tx = clx + dx_sub * zoom
    ty = cly + dy_sub * zoom
    c_draw.line([(clx, cly), (tx, ty)], fill=(255, 220, 40, 255), width=3)
    c_draw.ellipse((tx - 5, ty - 5, tx + 5, ty + 5), outline=(255, 220, 40, 255), width=2)

    # Panel 4: 4x amplified absolute diff between aligned crops
    p_crop = prev_im.crop(pbox)
    c_crop = curr_im.crop(cbox)
    d_zoom = make_amplified_diff_image(p_crop, c_crop, gain=4).resize((zsz, zsz), Image.Resampling.NEAREST)

    strip = build_horizontal_strip(
        [
            (f"全图定位 (frame #{rec['frameIdx']}, t={rec['timeSec']:.3f}s)", ov),
            (f"k-1 帧 6x 放大 (t={rec['prevTimeSec']:.3f}s)", p_zoom),
            (f"k 帧 6x (绿=投影锚点, 黄=ZNCC漂移 {rec['drift_px']:.2f}px)", c_zoom),
            (f"4x 局部差异图 (MAD={rec['flicker_mad']:.2f})", d_zoom),
        ],
        title=f"最差闪烁帧取证 — {scene} / {MODE_LABELS_ZH.get(mode, mode)} / {rec['landmarkId']} ({rec['category']})",
        subtitle=(
            f"frameIdx={rec['frameIdx']} | t={rec['prevTimeSec']:.3f}s -> {rec['timeSec']:.3f}s | "
            f"flicker_mad={rec['flicker_mad']:.3f} | drift_px={rec['drift_px']:.3f} | "
            f"ncc@0={rec['ncc_at_zero']:.4f} | ncc_best={rec['ncc_best']:.4f}"
        ),
        fonts=fonts,
    )
    ensure_dir(out_path.parent)
    strip.save(out_path, format="PNG", compress_level=4)


def run_landmark_tracking(
    session: WebGLSession,
    root_dir: Path,
    landmarks: List[Dict[str, Any]],
    width: int,
    height: int,
    fonts: FontManager,
) -> Dict[str, Any]:
    print("\n=== [3/4] Running Surface-Point Landmark Tracking & F3 Brushstroke Stability ===", flush=True)
    t0 = time.perf_counter()

    stroke_dir = ensure_dir(root_dir / "keyframes" / "f3_stroke_layers")
    categories = ["plank", "gunwale", "uv_seam"]

    # Schedule: neutral_stress 76 frames (15 fps), harbor_cruise 31 frames (6 fps) across t in [1.0, 6.0]
    scene_schedules = [
        ("neutral_stress", 76, "neutral"),
        ("harbor_cruise", 31, "harbor"),
    ]

    report: Dict[str, Any] = {
        "resolution": f"{width}x{height}",
        "total_landmarks": len(landmarks),
        "categories": categories,
        "modes_tracked": TRACKING_MODES,
        "parameters": {
            "time_range_sec": [1.0, 6.0],
            "patch_size_px": 11,
            "patch_radius_px": 5,
            "search_radius_px": 6,
            "edge_margin_px": 12,
            "min_ndv": 0.30,
            "min_tri_area_px": 6.0,
            "low_contrast_std_threshold": 1.5,
            "jacobian_det_min": 1e-2,
            "subpixel_refinement": "2d_parabolic_zncc",
        },
        "scenes": {},
        "visual_evidence": {},
    }

    worst_modes_to_save = {"f3_stroke", "f0_on", "f3_screen_stroke"}

    for scene, n_frames, tag in scene_schedules:
        st0 = time.perf_counter()
        dt = 5.0 / (n_frames - 1)
        timestamps = [round(1.0 + k * dt, 6) for k in range(n_frames)]
        mid_k = n_frames // 2  # ~t=3.50s

        culled_overall = {"oob": 0, "occluded": 0, "backfacing": 0, "too_small": 0, "visible": 0}
        culled_by_cat = {
            c: {"oob": 0, "occluded": 0, "backfacing": 0, "too_small": 0, "visible": 0}
            for c in categories
        }
        frames_with_any_visible = 0

        # Accumulators per mode
        mode_stats: Dict[str, Dict[str, Any]] = {}
        for m in TRACKING_MODES:
            mode_stats[m] = {
                "overall": {
                    "drift_px": [],
                    "flicker_mad": [],
                    "ncc_at_zero": [],
                    "ncc_best": [],
                    "valid_frame_indices": set(),
                    "low_contrast_skipped": 0,
                    "jacobian_fallback_count": 0,
                    "worst_flicker": None,
                    "worst_drift": None,
                },
                "by_category": {
                    c: {
                        "drift_px": [],
                        "flicker_mad": [],
                        "ncc_at_zero": [],
                        "ncc_best": [],
                        "valid_frame_indices": set(),
                        "low_contrast_skipped": 0,
                        "worst_flicker": None,
                    }
                    for c in categories
                },
                "by_landmark": {
                    str(lm["id"]): {
                        "id": str(lm["id"]),
                        "category": str(lm["category"]),
                        "label": str(lm.get("label", "")),
                        "drift_px": [],
                        "flicker_mad": [],
                        "ncc_at_zero": [],
                        "low_contrast_skipped": 0,
                    }
                    for lm in landmarks
                },
            }

        worst_blobs: Dict[str, Dict[str, Any]] = {}
        prev_luma_by_mode: Dict[str, bytes] = {}
        prev_rgba_cache: Dict[str, Image.Image] = {}
        prev_proj_map: Dict[str, Dict[str, Any]] = {}
        prev_t: Optional[float] = None

        coord_check_warned = False

        for k, t in enumerate(timestamps):
            curr_luma_by_mode: Dict[str, bytes] = {}
            curr_rgba_cache: Dict[str, Image.Image] = {}
            projected_list: Optional[List[Dict[str, Any]]] = None

            # Render all 6 modes for timestamp t; project landmarks right after 'f3' (full 3D depth ready)
            for m in TRACKING_MODES:
                want_proj = landmarks if m == "f3" else None
                rr = session.render(
                    {
                        "scene": scene,
                        "mode": m,
                        "viewLayout": "single",
                        "timeSec": t,
                        "width": width,
                        "height": height,
                    },
                    landmarks=want_proj,
                )
                curr_luma_by_mode[m] = rr.image.convert("L").tobytes()
                if m in worst_modes_to_save or k == mid_k:
                    curr_rgba_cache[m] = rr.image
                if want_proj is not None:
                    projected_list = rr.projected

            assert projected_list is not None

            # Mid-motion snapshot visual evidence (landmark overlay + stroke layer comparison)
            if k == mid_k:
                ov_im = draw_landmarks_overlay_image(
                    curr_rgba_cache["f3"], projected_list, scene, t, fonts
                )
                ov_path = stroke_dir / f"landmarks_overlay_{tag}_t{t:04.2f}.png"
                ov_im.save(ov_path, format="PNG", compress_level=4)
                report["visual_evidence"][f"landmarks_overlay_{tag}"] = str(ov_path)

                # Save standalone lossless stroke layers + side-by-side strip
                s_f3_path = stroke_dir / f"{tag}_f3_stroke_t{t:04.2f}.png"
                s_scr_path = stroke_dir / f"{tag}_f3_screen_stroke_t{t:04.2f}.png"
                curr_rgba_cache["f3_stroke"].save(s_f3_path, format="PNG", compress_level=4)
                curr_rgba_cache["f3_screen_stroke"].save(s_scr_path, format="PNG", compress_level=4)

                comp_strip = build_horizontal_strip(
                    [
                        ("F3 随形笔触层 (Object-Space)", curr_rgba_cache["f3_stroke"].convert("RGB").resize((640, 360), Image.Resampling.LANCZOS)),
                        ("屏幕锁定笔触层 (Screen-Locked Counterexample)", curr_rgba_cache["f3_screen_stroke"].convert("RGB").resize((640, 360), Image.Resampling.LANCZOS)),
                    ],
                    title=f"笔触隔离层对比 (无光照干扰) — {SCENE_LABELS_ZH[scene]}",
                    subtitle=f"t = {t:.2f}s | Left: F3 object-space triplanar strokes | Right: screen-locked counterexample",
                    fonts=fonts,
                )
                comp_path = stroke_dir / f"stroke_layer_compare_{tag}_t{t:04.2f}.png"
                comp_strip.save(comp_path, format="PNG", compress_level=4)
                report["visual_evidence"][f"stroke_layer_compare_{tag}"] = str(comp_path)

            # Classify visibility for every landmark at frame k
            curr_proj_map: Dict[str, Dict[str, Any]] = {}
            any_vis_this_frame = False
            for p in projected_list:
                lid = str(p["id"])
                cat = str(p.get("category", "plank"))
                ok, reason = _classify_landmark_visibility(p, width, height)
                culled_overall[reason] += 1
                if cat in culled_by_cat:
                    culled_by_cat[cat][reason] += 1
                if ok:
                    any_vis_this_frame = True
                    curr_proj_map[lid] = p

                    # Sanity check triangle centroid vs (sx, sy) once
                    if not coord_check_warned:
                        tv = _extract_tri_verts_2d(p)
                        if tv is not None:
                            mx = (tv[0][0] + tv[1][0] + tv[2][0]) / 3.0
                            my = (tv[0][1] + tv[1][1] + tv[2][1]) / 3.0
                            if math.hypot(mx - float(p["sx"]), my - float(p["sy"])) > 15.0:
                                print(
                                    f"  [tracking warning] triScreenVerts centroid ({mx:.1f},{my:.1f}) "
                                    f"differs from (sx,sy)=({p['sx']:.1f},{p['sy']:.1f})!",
                                    file=sys.stderr,
                                    flush=True,
                                )
                                coord_check_warned = True

            if any_vis_this_frame:
                frames_with_any_visible += 1

            # Consecutive frame pair tracking (k-1 -> k)
            if k > 0 and prev_t is not None:
                common_ids = [lid for lid in curr_proj_map if lid in prev_proj_map]
                for lid in common_ids:
                    p_prev = prev_proj_map[lid]
                    p_curr = curr_proj_map[lid]
                    cat = str(p_curr.get("category", "plank"))
                    label = str(p_curr.get("label", ""))

                    j00, j01, j10, j11, used_fb = _compute_inv_jacobian(p_prev, p_curr)
                    jinv = (j00, j01, j10, j11)
                    psx, psy = float(p_prev["sx"]), float(p_prev["sy"])
                    csx, csy = float(p_curr["sx"]), float(p_curr["sy"])

                    for m in TRACKING_MODES:
                        ms = mode_stats[m]
                        ov = ms["overall"]
                        cs = ms["by_category"][cat]
                        ls = ms["by_landmark"][lid]
                        if used_fb:
                            ov["jacobian_fallback_count"] += 1

                        res = _track_landmark_patch_zncc(
                            prev_luma_by_mode[m],
                            curr_luma_by_mode[m],
                            width,
                            height,
                            psx,
                            psy,
                            csx,
                            csy,
                            jinv,
                        )
                        if res is None:
                            ov["low_contrast_skipped"] += 1
                            cs["low_contrast_skipped"] += 1
                            ls["low_contrast_skipped"] += 1
                            continue

                        drift_px = res["drift_px"]
                        f_mad = res["flicker_mad"]
                        ncc0 = res["ncc_at_zero"]
                        nccb = res["ncc_best"]

                        ov["drift_px"].append(drift_px)
                        ov["flicker_mad"].append(f_mad)
                        ov["ncc_at_zero"].append(ncc0)
                        ov["ncc_best"].append(nccb)
                        ov["valid_frame_indices"].add(k)

                        cs["drift_px"].append(drift_px)
                        cs["flicker_mad"].append(f_mad)
                        cs["ncc_at_zero"].append(ncc0)
                        cs["ncc_best"].append(nccb)
                        cs["valid_frame_indices"].add(k)

                        ls["drift_px"].append(drift_px)
                        ls["flicker_mad"].append(f_mad)
                        ls["ncc_at_zero"].append(ncc0)

                        rec_snapshot = {
                            "timeSec": round(t, 4),
                            "prevTimeSec": round(prev_t, 4),
                            "frameIdx": k,
                            "landmarkId": lid,
                            "category": cat,
                            "label": label,
                            "flicker_mad": round(f_mad, 4),
                            "drift_px": round(drift_px, 4),
                            "dx_sub": round(res["dx_sub"], 4),
                            "dy_sub": round(res["dy_sub"], 4),
                            "ncc_at_zero": round(ncc0, 4),
                            "ncc_best": round(nccb, 4),
                            "sx": round(csx, 2),
                            "sy": round(csy, 2),
                            "prev_sx": round(psx, 2),
                            "prev_sy": round(psy, 2),
                        }

                        if ov["worst_flicker"] is None or f_mad > ov["worst_flicker"]["flicker_mad"]:
                            ov["worst_flicker"] = rec_snapshot
                            if m in worst_modes_to_save:
                                worst_blobs[m] = {
                                    "prev_rgba": prev_rgba_cache[m],
                                    "curr_rgba": curr_rgba_cache[m],
                                    "record": rec_snapshot,
                                }

                        if ov["worst_drift"] is None or drift_px > ov["worst_drift"]["drift_px"]:
                            ov["worst_drift"] = rec_snapshot

                        if cs["worst_flicker"] is None or f_mad > cs["worst_flicker"]["flicker_mad"]:
                            cs["worst_flicker"] = rec_snapshot

            prev_luma_by_mode = curr_luma_by_mode
            prev_rgba_cache = curr_rgba_cache
            prev_proj_map = curr_proj_map
            prev_t = t

            if (k + 1) % 20 == 0 or (k + 1) == n_frames:
                print(f"  [tracking] {scene}: processed frame {k + 1}/{n_frames} (t={t:.2f}s)", flush=True)

        # Save worst flicker zoomed diagnostic strips
        for m in ("f3_stroke", "f0_on", "f3_screen_stroke"):
            if m in worst_blobs:
                wf_path = stroke_dir / f"worst_flicker_{tag}_{m}.png"
                save_worst_flicker_evidence(worst_blobs[m], scene, m, wf_path, fonts)
                report["visual_evidence"][f"worst_flicker_{tag}_{m}"] = str(wf_path)

        # Finalize scene report JSON
        modes_out: Dict[str, Any] = {}
        for m in TRACKING_MODES:
            ms = mode_stats[m]
            ov = ms["overall"]
            cat_out: Dict[str, Any] = {}
            for c in categories:
                cs = ms["by_category"][c]
                cat_out[c] = {
                    "valid_pairs": len(cs["drift_px"]),
                    "valid_frames": len(cs["valid_frame_indices"]),
                    "low_contrast_skipped": cs["low_contrast_skipped"],
                    "drift_px": _summarize_scalar(cs["drift_px"]),
                    "flicker_mad": _summarize_scalar(cs["flicker_mad"]),
                    "ncc_at_zero": _summarize_scalar(cs["ncc_at_zero"], include_low=True),
                    "ncc_best": _summarize_scalar(cs["ncc_best"], include_low=True),
                    "worst_flicker": cs["worst_flicker"],
                }

            lm_out: List[Dict[str, Any]] = []
            for lm in landmarks:
                lid = str(lm["id"])
                ls = ms["by_landmark"][lid]
                lm_out.append(
                    {
                        "id": lid,
                        "category": ls["category"],
                        "label": ls["label"],
                        "valid_pairs": len(ls["drift_px"]),
                        "low_contrast_skipped": ls["low_contrast_skipped"],
                        "drift_px_mean": _summarize_scalar(ls["drift_px"])["mean"],
                        "drift_px_p95": _summarize_scalar(ls["drift_px"])["p95"],
                        "flicker_mad_mean": _summarize_scalar(ls["flicker_mad"])["mean"],
                        "ncc_at_zero_mean": _summarize_scalar(ls["ncc_at_zero"])["mean"],
                    }
                )

            modes_out[m] = {
                "overall": {
                    "valid_pairs": len(ov["drift_px"]),
                    "valid_frames": len(ov["valid_frame_indices"]),
                    "low_contrast_skipped": ov["low_contrast_skipped"],
                    "jacobian_fallback_count": ov["jacobian_fallback_count"],
                    "drift_px": _summarize_scalar(ov["drift_px"]),
                    "flicker_mad": _summarize_scalar(ov["flicker_mad"]),
                    "ncc_at_zero": _summarize_scalar(ov["ncc_at_zero"], include_low=True),
                    "ncc_best": _summarize_scalar(ov["ncc_best"], include_low=True),
                    "worst_flicker": ov["worst_flicker"],
                    "worst_drift": ov["worst_drift"],
                },
                "by_category": cat_out,
                "by_landmark": lm_out,
            }

        report["scenes"][scene] = {
            "frame_count": n_frames,
            "transition_count": n_frames - 1,
            "dt_sec": round(dt, 6),
            "fps_effective": round(1.0 / dt, 2),
            "frames_with_visible_landmarks": frames_with_any_visible,
            "culled_counts": {
                "overall": culled_overall,
                "by_category": culled_by_cat,
            },
            "modes": modes_out,
            "elapsed_sec": round(time.perf_counter() - st0, 2),
        }

        f3s_ov = modes_out["f3_stroke"]["overall"]
        scr_ov = modes_out["f3_screen_stroke"]["overall"]
        print(
            f"  [tracking] {scene} done in {report['scenes'][scene]['elapsed_sec']}s | "
            f"f3_stroke drift mean={f3s_ov['drift_px']['mean']}px P95={f3s_ov['drift_px']['p95']}px (pairs={f3s_ov['valid_pairs']}) vs "
            f"f3_screen_stroke drift mean={scr_ov['drift_px']['mean']}px P95={scr_ov['drift_px']['p95']}px",
            flush=True,
        )

    report["elapsed_sec"] = round(time.perf_counter() - t0, 2)
    out_json = ensure_dir(root_dir / "logs") / "tracking_report.json"
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  [tracking] Wrote {out_json} in {report['elapsed_sec']}s", flush=True)
    return report


# ---------------------------------------------------------------------------
# Task 4: Real-Speed 30 fps H.264 MP4 Video Encoding via PyAV
# ---------------------------------------------------------------------------

def encode_mp4_pyav(
    frames_rgb_iter: Iterable[Image.Image],
    out_path: Path,
    width: int,
    height: int,
    fps: int = 30,
) -> Dict[str, Any]:
    """Encodes a lazy stream of PIL RGB frames into yuv420p H.264 MP4 via PyAV."""
    ensure_dir(out_path.parent)
    t0 = time.perf_counter()
    frame_count = 0

    with av.open(str(out_path), mode="w", options={"movflags": "faststart"}) as container:
        stream = container.add_stream("libx264", rate=fps)
        stream.width = width
        stream.height = height
        stream.pix_fmt = "yuv420p"
        stream.options = {"crf": "18", "preset": "medium"}

        for im in frames_rgb_iter:
            rgb = im if im.mode == "RGB" else im.convert("RGB")
            if rgb.size != (width, height):
                rgb = rgb.resize((width, height), Image.Resampling.LANCZOS)
            vframe = av.VideoFrame.from_image(rgb)
            for packet in stream.encode(vframe):
                container.mux(packet)
            frame_count += 1

        for packet in stream.encode():
            container.mux(packet)

    elapsed = round(time.perf_counter() - t0, 2)
    size_bytes = out_path.stat().st_size if out_path.exists() else 0
    return {
        "path": str(out_path),
        "width": width,
        "height": height,
        "fps": fps,
        "frames": frame_count,
        "duration_sec": round(frame_count / max(1, fps), 3),
        "bytes": int(size_bytes),
        "elapsed_sec": elapsed,
    }


def _draw_active_landmarks_on_panel(
    panel_rgb: Image.Image,
    projected: List[Dict[str, Any]],
    src_w: int,
    src_h: int,
    crop_box: Optional[Tuple[int, int, int, int]],
) -> Image.Image:
    """Overlays crisp active landmark dots onto a 640x360 counterexample panel."""
    out = panel_rgb.copy()
    pw, ph = out.size
    draw = ImageDraw.Draw(out, "RGBA")
    for p in projected:
        ok, _ = _classify_landmark_visibility(p, src_w, src_h)
        if not ok:
            continue
        sx = float(p["sx"])
        sy = float(p["sy"])
        if crop_box is not None:
            px = sx - crop_box[0]
            py = sy - crop_box[1]
        else:
            px = sx * (pw / src_w)
            py = sy * (ph / src_h)
        if 2 <= px < pw - 2 and 2 <= py < ph - 2:
            col = CATEGORY_COLORS.get(str(p.get("category", "plank")), (255, 255, 255))
            r = 4
            draw.ellipse((px - r - 1, py - r - 1, px + r + 1, py + r + 1), fill=(0, 0, 0, 225))
            draw.ellipse((px - r, py - r, px + r, py + r), fill=col + (255,))
    return out


def run_video_captures(
    session: WebGLSession,
    root_dir: Path,
    landmarks: List[Dict[str, Any]],
    width: int,
    height: int,
    fps: int,
    fonts: FontManager,
    video_set: str = "all",
) -> Dict[str, Any]:
    print(f"\n=== [4/4] Capturing Real-Speed {fps} fps H.264 MP4 Videos ({width}x{height}, set={video_set}) ===", flush=True)
    t0 = time.perf_counter()

    vid_dir = ensure_dir(root_dir / "videos")
    indiv_dir = ensure_dir(vid_dir / "individual")
    out_json = ensure_dir(root_dir / "logs") / "videos_manifest.json"
    existing_videos: Dict[str, Dict[str, Any]] = {}
    if out_json.exists() and video_set != "all":
        try:
            prev = json.loads(out_json.read_text(encoding="utf-8"))
            for v in prev.get("videos", []):
                if "path" in v:
                    existing_videos[v["path"]] = v
        except Exception:
            pass
    manifest: Dict[str, Any] = {"fps": fps, "resolution": f"{width}x{height}", "videos": []}

    # ------------------------------------------------------------------
    # 1-3. Three synced 4-way 10-second real-speed videos (quad layout)
    # ------------------------------------------------------------------
    n_frames_10s = int(round(10.0 * fps))
    quad_specs = [
        ("quad_neutral", "neutral_stress", vid_dir / "neutral_4way_10s.mp4"),
        ("quad_harbor_cruise", "harbor_cruise", vid_dir / "harbor_cruise_4way_10s.mp4"),
        ("quad_harbor_stress", "harbor_stress", vid_dir / "harbor_stress_4way_10s.mp4"),
    ]

    for set_key, scene, out_path in quad_specs:
        if video_set not in ("all", "quads", set_key):
            continue
        print(f"  [video] Encoding {out_path.name} ({n_frames_10s} frames @ {fps}fps)...", flush=True)

        def gen_quad(sc: str = scene) -> Iterable[Image.Image]:
            still_start_rgb: Optional[Image.Image] = None
            still_end_rgb: Optional[Image.Image] = None
            for i in range(n_frames_10s):
                t = i / float(fps)
                if t < 1.0 and still_start_rgb is not None:
                    rgb = still_start_rgb.copy()
                    phase = derive_phase_label(t, "still_start")
                elif t >= 9.0 and still_end_rgb is not None:
                    rgb = still_end_rgb.copy()
                    phase = derive_phase_label(t, "still_end")
                else:
                    rr = session.render(
                        {
                            "scene": sc,
                            "mode": "f3",
                            "viewLayout": "quad",
                            "timeSec": t,
                            "width": width,
                            "height": height,
                        },
                        fast_video=True,
                    )
                    rgb = rr.image.convert("RGB")
                    phase = derive_phase_label(t, rr.info.get("phaseLabel"))
                    if t < 1.0:
                        still_start_rgb = rgb.copy()
                    elif t >= 9.0:
                        still_end_rgb = rgb.copy()
                yield stamp_quad_video_frame(rgb, sc, t, 10.0, phase, fonts)

        meta = encode_mp4_pyav(gen_quad(), out_path, width, height, fps=fps)
        meta["scene"] = scene
        meta["kind"] = "4way_quad_10s"
        existing_videos[meta["path"]] = meta
        print(
            f"    -> {out_path.name}: {meta['frames']}f, {meta['bytes']/1024/1024:.2f} MB in {meta['elapsed_sec']}s",
            flush=True,
        )

    # ------------------------------------------------------------------
    # 4. 5-second F3 vs Screen-Locked Counterexample video (t in [1.0, 6.0])
    # ------------------------------------------------------------------
    if video_set in ("all", "counterexample"):
        n_frames_5s = int(round(5.0 * fps))
        ce_path = vid_dir / "f3_vs_screen_counterexample_5s.mp4"
        print(f"  [video] Encoding {ce_path.name} ({n_frames_5s} frames @ {fps}fps, t=1..6s)...", flush=True)

        hw, hh = width // 2, height // 2

        union_x0, union_y0, union_x1, union_y1 = width, height, 0, 0
        for probe_t in (1.0, 2.0, 3.0, 4.0, 5.0, 6.0):
            m_rr = session.render(
                {
                    "scene": "neutral_stress",
                    "mode": "mask",
                    "viewLayout": "single",
                    "timeSec": probe_t,
                    "width": width,
                    "height": height,
                    "shipOnly": True,
                }
            )
            bb = extract_cov_band(m_rr.image).getbbox()
            if bb is not None:
                union_x0 = min(union_x0, bb[0])
                union_y0 = min(union_y0, bb[1])
                union_x1 = max(union_x1, bb[2])
                union_y1 = max(union_y1, bb[3])

        fixed_crop: Optional[Tuple[int, int, int, int]] = None
        if union_x1 > union_x0 and union_y1 > union_y0:
            ubw = union_x1 - union_x0
            ubh = union_y1 - union_y0
            if ubw + 48 <= hw and ubh + 48 <= hh:
                ucx = (union_x0 + union_x1) * 0.5
                ucy = (union_y0 + union_y1) * 0.5
                fixed_crop = clamp_crop_box(ucx, ucy, hw, hh, width, height)

        def gen_counterexample() -> Iterable[Image.Image]:
            f_quad = fonts.get(15, bold=True)
            f_hud = fonts.get(14, bold=True)
            ce_panels_spec = [
                ("f3", 0, 0, "F3 随形笔触 (完整着色)", (120, 255, 170, 255)),
                ("f3_stroke", hw, 0, "F3 随形笔触层 (锚点随动锁死)", (115, 220, 255, 255)),
                ("f3_screen", 0, hh, "反例: 屏幕锁定 (完整着色)", (255, 155, 110, 255)),
                ("f3_screen_stroke", hw, hh, "反例: 屏幕锁定笔触层 (明显滑移)", (255, 110, 125, 255)),
            ]
            crop_note = "1:1 原生裁切" if fixed_crop is not None else "全景缩放"

            for i in range(n_frames_5s):
                t = 1.0 + i / float(fps)
                canvas = Image.new("RGB", (width, height), (14, 17, 24))
                projected: List[Dict[str, Any]] = []

                for m, qx, qy, _lbl, _col in ce_panels_spec:
                    want_proj = landmarks if m == "f3" else None
                    rr = session.render(
                        {
                            "scene": "neutral_stress",
                            "mode": m,
                            "viewLayout": "single",
                            "timeSec": t,
                            "width": width,
                            "height": height,
                        },
                        landmarks=want_proj,
                        fast_video=True,
                    )
                    if want_proj is not None and rr.projected is not None:
                        projected = rr.projected

                    rgb = rr.image.convert("RGB")
                    if fixed_crop is not None:
                        panel = rgb.crop(fixed_crop)
                    else:
                        panel = rgb.resize((hw, hh), Image.Resampling.BILINEAR)

                    panel = _draw_active_landmarks_on_panel(panel, projected, width, height, fixed_crop)
                    canvas.paste(panel, (qx, qy))

                draw = ImageDraw.Draw(canvas, "RGBA")
                draw.line([(hw, 0), (hw, height)], fill=(255, 255, 255, 95), width=2)
                draw.line([(0, hh), (width, hh)], fill=(255, 255, 255, 95), width=2)

                for _m, qx, qy, lbl, col in ce_panels_spec:
                    draw_pill_label(
                        draw,
                        qx + 10,
                        qy + 10,
                        lbl,
                        font=f_quad,
                        text_color=col,
                        bg_color=(10, 14, 22, 200),
                        border_color=col[:3] + (155,),
                        pad_x=8,
                        pad_y=4,
                        radius=5,
                    )

                hud = f"F3 物体空间随形笔触 vs 屏幕锁定反例 ({crop_note})  |  t = {t:05.2f}s / 6.0s  |  彩点=表面3D锚点"
                tb = draw.textbbox((0, 0), hud, font=f_hud)
                tw = tb[2] - tb[0]
                draw_pill_label(
                    draw,
                    (width - tw - 20) // 2,
                    height - 34,
                    hud,
                    font=f_hud,
                    text_color=(242, 246, 255, 255),
                    bg_color=(10, 14, 22, 210),
                    border_color=(255, 255, 255, 80),
                    pad_x=10,
                    pad_y=4,
                    radius=5,
                )
                yield canvas

        ce_meta = encode_mp4_pyav(gen_counterexample(), ce_path, width, height, fps=fps)
        ce_meta["scene"] = "neutral_stress"
        ce_meta["kind"] = "f3_vs_screen_counterexample_5s"
        ce_meta["native_1to1_crop"] = list(fixed_crop) if fixed_crop is not None else None
        existing_videos[ce_meta["path"]] = ce_meta
        print(
            f"    -> {ce_path.name}: {ce_meta['frames']}f, {ce_meta['bytes']/1024/1024:.2f} MB in {ce_meta['elapsed_sec']}s",
            flush=True,
        )

    # ------------------------------------------------------------------
    # 5-8. Four individual full-res 10s Harbor Cruise clips (unshrunk)
    # ------------------------------------------------------------------
    indiv_modes: List[str] = []
    if video_set == "all":
        indiv_modes = list(MODES_4WAY)
    elif video_set == "indiv1":
        indiv_modes = ["f0_off", "f1"]
    elif video_set == "indiv2":
        indiv_modes = ["f0_on", "f3"]
    elif video_set.startswith("indiv_"):
        indiv_modes = [video_set[len("indiv_"):]]

    for mode in indiv_modes:
        out_path = indiv_dir / f"harbor_cruise_{mode}_10s.mp4"
        print(f"  [video] Encoding individual/{out_path.name} ({n_frames_10s} frames @ {fps}fps)...", flush=True)

        def gen_single(m: str = mode) -> Iterable[Image.Image]:
            still_start_rgb: Optional[Image.Image] = None
            still_end_rgb: Optional[Image.Image] = None
            for i in range(n_frames_10s):
                t = i / float(fps)
                if t < 1.0 and still_start_rgb is not None:
                    rgb = still_start_rgb.copy()
                    phase = derive_phase_label(t, "still_start")
                elif t >= 9.0 and still_end_rgb is not None:
                    rgb = still_end_rgb.copy()
                    phase = derive_phase_label(t, "still_end")
                else:
                    rr = session.render(
                        {
                            "scene": "harbor_cruise",
                            "mode": m,
                            "viewLayout": "single",
                            "timeSec": t,
                            "width": width,
                            "height": height,
                        },
                        fast_video=True,
                    )
                    rgb = rr.image.convert("RGB")
                    phase = derive_phase_label(t, rr.info.get("phaseLabel"))
                    if t < 1.0:
                        still_start_rgb = rgb.copy()
                    elif t >= 9.0:
                        still_end_rgb = rgb.copy()
                yield stamp_single_video_frame(rgb, "harbor_cruise", m, t, 10.0, phase, fonts)

        meta = encode_mp4_pyav(gen_single(), out_path, width, height, fps=fps)
        meta["scene"] = "harbor_cruise"
        meta["mode"] = mode
        meta["kind"] = "individual_fullres_10s"
        existing_videos[meta["path"]] = meta
        print(
            f"    -> individual/{out_path.name}: {meta['frames']}f, {meta['bytes']/1024/1024:.2f} MB in {meta['elapsed_sec']}s",
            flush=True,
        )

    manifest["videos"] = list(existing_videos.values())
    manifest["elapsed_sec"] = round(time.perf_counter() - t0, 2)
    out_json.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  [video] Encoded batch (total {len(manifest['videos'])} MP4s in manifest) in {manifest['elapsed_sec']}s", flush=True)
    return manifest


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def parse_res(res_str: str) -> Tuple[int, int]:
    parts = res_str.lower().split("x")
    if len(parts) != 2:
        raise argparse.ArgumentTypeError(f"Invalid resolution '{res_str}', expected WxH (e.g. 1280x720)")
    w, h = int(parts[0]), int(parts[1])
    if w < 64 or h < 64 or (w % 2) != 0 or (h % 2) != 0:
        raise argparse.ArgumentTypeError(f"Resolution must have even dimensions >= 64, got {w}x{h}")
    return (w, h)


def main() -> int:
    default_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(
        description="Run Exp F Ship NPR QA, Landmark Tracking, Keyframe & Real-Speed Video Capture Suite."
    )
    parser.add_argument("--root", type=Path, default=default_root, help="exp_f_ship_npr root directory")
    parser.add_argument("--res", type=parse_res, default=(1280, 720), help="Base resolution WxH (default: 1280x720)")
    parser.add_argument("--hero-res", type=parse_res, default=(1920, 1080), help="Hero keyframe resolution WxH (default: 1920x1080)")
    parser.add_argument("--fps", type=int, default=30, help="MP4 video FPS (default: 30)")
    parser.add_argument("--port", type=int, default=0, help="HTTP server port (0 = auto ephemeral)")
    parser.add_argument("--skip-keyframes", action="store_true", help="Skip keyframes, contact sheets & zoom crops")
    parser.add_argument("--skip-mask-audit", action="store_true", help="Skip coverage mask & background isolation audit")
    parser.add_argument("--skip-tracking", action="store_true", help="Skip landmark tracking & brushstroke stability")
    parser.add_argument("--skip-videos", action="store_true", help="Skip MP4 video capture & encoding")
    parser.add_argument("--only-videos", action="store_true", help="Run ONLY MP4 video capture & encoding")
    parser.add_argument(
        "--video-set",
        choices=(
            "all",
            "quads",
            "quad_neutral",
            "quad_harbor_cruise",
            "quad_harbor_stress",
            "counterexample",
            "indiv1",
            "indiv2",
            "indiv_f0_off",
            "indiv_f0_on",
            "indiv_f1",
            "indiv_f3",
        ),
        default="all",
        help="Subset of MP4 videos to encode (merges into videos_manifest.json)",
    )
    parser.add_argument("--verbose", action="store_true", help="Verbose browser/HTTP logging")
    args = parser.parse_args()

    if args.only_videos:
        args.skip_keyframes = True
        args.skip_mask_audit = True
        args.skip_tracking = True
        args.skip_videos = False

    root_dir: Path = args.root.resolve()
    base_w, base_h = args.res
    hero_w, hero_h = args.hero_res

    landmarks_path = root_dir / "logs" / "landmarks.json"
    if not landmarks_path.exists():
        print(f"ERROR: Missing landmarks file at {landmarks_path}", file=sys.stderr)
        return 2
    landmarks_payload = json.loads(landmarks_path.read_text(encoding="utf-8"))
    landmarks: List[Dict[str, Any]] = landmarks_payload["landmarks"]

    fonts = FontManager()
    t_total = time.perf_counter()

    with EmbeddedHTTPServer(root_dir, port=args.port, verbose=args.verbose) as srv:
        url = f"http://127.0.0.1:{srv.port}/index.html?headless=1&w={base_w}&h={base_h}"
        print(f"[setup] Embedded HTTP server serving {root_dir} at http://127.0.0.1:{srv.port}/", flush=True)
        print(f"[setup] Launching Chromium WebGL2 (SwiftShader) -> {url}", flush=True)

        with WebGLSession(url, init_w=base_w, init_h=base_h, verbose=args.verbose) as session:
            env_info = session.get_env()
            print(f"[setup] WebGL2 ready. Env: {json.dumps(env_info, ensure_ascii=False)}", flush=True)

            summary_path = ensure_dir(root_dir / "logs") / "qa_summary.json"
            prev_sections: Dict[str, Any] = {}
            if summary_path.exists():
                try:
                    prev_sections = json.loads(summary_path.read_text(encoding="utf-8")).get("sections", {})
                except Exception:
                    prev_sections = {}

            qa_summary: Dict[str, Any] = {
                "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "base_resolution": f"{base_w}x{base_h}",
                "hero_resolution": f"{hero_w}x{hero_h}",
                "fps": args.fps,
                "env": env_info,
                "sections": prev_sections,
            }

            if not args.skip_keyframes:
                qa_summary["sections"]["keyframes"] = run_keyframes_and_sheets(
                    session, root_dir, landmarks, base_w, base_h, hero_w, hero_h, fonts
                )

            if not args.skip_mask_audit:
                mask_rep = run_mask_and_background_audit(
                    session, root_dir, landmarks, base_w, base_h, fonts
                )
                qa_summary["sections"]["mask_audit"] = {
                    "overall_pass": mask_rep["overall_pass"],
                    "failure_images_count": len(mask_rep["failure_images"]),
                    "report_path": str(root_dir / "logs" / "mask_audit.json"),
                    "elapsed_sec": mask_rep["elapsed_sec"],
                }

            if not args.skip_tracking:
                trk_rep = run_landmark_tracking(
                    session, root_dir, landmarks, base_w, base_h, fonts
                )
                qa_summary["sections"]["tracking"] = {
                    "report_path": str(root_dir / "logs" / "tracking_report.json"),
                    "elapsed_sec": trk_rep["elapsed_sec"],
                }

            if not args.skip_videos:
                vid_rep = run_video_captures(
                    session, root_dir, landmarks, base_w, base_h, args.fps, fonts, video_set=args.video_set
                )
                qa_summary["sections"]["videos"] = {
                    "manifest_path": str(root_dir / "logs" / "videos_manifest.json"),
                    "video_count": len(vid_rep["videos"]),
                    "elapsed_sec": vid_rep["elapsed_sec"],
                }

            qa_summary["console_errors"] = session.console_errors
            qa_summary["page_errors"] = session.page_errors
            qa_summary["total_elapsed_sec"] = round(time.perf_counter() - t_total, 2)

            summary_path.write_text(
                json.dumps(qa_summary, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            print(
                f"\n=== ALL DONE in {qa_summary['total_elapsed_sec']}s "
                f"(console_errors={len(session.console_errors)}, page_errors={len(session.page_errors)}) ===",
                flush=True,
            )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
