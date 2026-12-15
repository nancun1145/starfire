#!/usr/bin/env python3
"""
Starfire Experiment H4d — Automated Headless WebGL2 Evaluation, Masked Zone Audit & Serial Benchmark Suite.

Pure Python 3.12 + Playwright + Pillow (zero numpy/scipy dependency).
Supports:
  --phase stage1  : Stage 1 keyframe capture, 2x2 shadow x structure matrix, multi-ring oblique,
                    1080p pairs, masked zone pixel audit, 4x diff heatmaps, and preview collage.
                    Writes deliverables/h4d_stage1_report.json and deliverables/frames/*.png.
  --phase stage2  : Stage 2 bit-exact H4b parity, scrub/jump determinism, stop hold lock, relight
                    stress, seg_5 ochre swap x2, F1 verification, reuse/cleanup/zero-leak audit,
                    fallback guards + CE-D1 catch, and 5 matched serial SwiftShader benchmarks.
                    Writes deliverables/h4d_eval_report.json (merging Stage 1 summary if available).
  --phase all     : Runs Stage 1 then Stage 2 (default).

Additional flags:
  --port PORT     : Local HTTP port for exp_elevator_h4d/web/serve.py (default: 8154)
  --h4c-dir PATH  : Optional read-only exp_elevator_h4c path forwarded to serve.py
  --strength VAL  : Ring Tier-B structural strength for active captures (default: 1.0)
"""

from __future__ import annotations

import argparse
import base64
import importlib.metadata
import io
import json
import math
import os
import platform
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageStat
from playwright.sync_api import Page, Playwright, sync_playwright

ROOT_DIR = Path(__file__).resolve().parents[1]
DELIVERABLES_DIR = ROOT_DIR / "deliverables"
FRAMES_DIR = DELIVERABLES_DIR / "frames"
STAGE1_REPORT_PATH = DELIVERABLES_DIR / "h4d_stage1_report.json"
EVAL_REPORT_PATH = DELIVERABLES_DIR / "h4d_eval_report.json"
STAGE2_CHECKS_CACHE_PATH = DELIVERABLES_DIR / "_stage2_checks_cache.json"
SPEC_PATH = ROOT_DIR / "elevator_h4d_spec.json"
SERVE_SCRIPT = ROOT_DIR / "web" / "serve.py"

CHROMIUM_ARGS = [
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-webgl",
    "--enable-unsafe-swiftshader",
    "--ignore-gpu-blocklist",
    "--no-sandbox",
    "--disable-dev-shm-usage",
]

# Exact diagMode == 7 audit mask RGB centroids (from f3_elevator_h4d_ring.frag.glsl)
ZONE_CENTROIDS: Dict[str, Tuple[int, int, int]] = {
    "beacon": (255, 20, 220),
    "ring_mid_seam": (20, 245, 90),
    "ring_bore_saddle": (20, 160, 255),
    "ring_dark_deck": (140, 240, 40),
    "ring_ceramic": (20, 235, 245),
    "climber": (255, 170, 20),
    "guide_rails": (255, 70, 70),
    "truss_core": (130, 100, 255),
    "cladding": (195, 205, 220),
    "tether": (55, 65, 80),
    "background": (0, 0, 0),
}
MASK_LINF_TOL = 18

PROTECTED_ZONES: Tuple[str, ...] = (
    "beacon",
    "climber",
    "guide_rails",
    "truss_core",
    "cladding",
    "tether",
    "background",
)
RING_SUBZONES: Tuple[str, ...] = (
    "ring_mid_seam",
    "ring_bore_saddle",
    "ring_dark_deck",
    "ring_ceramic",
)
RING_ZONES: Tuple[str, ...] = RING_SUBZONES + ("ring_all_nonbeacon",)

TRACK_TIMESTAMPS: Tuple[Tuple[float, str], ...] = (
    (0.5, "t05"),
    (2.9, "t29"),
    (4.6, "t46"),
    (4.8, "t48"),
    (5.6, "t56"),
    (9.6, "t96"),
)

# Precompute 256-entry L_inf lookup tables per zone channel
_ZONE_LUTS: Dict[str, Tuple[List[int], List[int], List[int]]] = {
    z: (
        [255 if abs(v - rgb[0]) <= MASK_LINF_TOL else 0 for v in range(256)],
        [255 if abs(v - rgb[1]) <= MASK_LINF_TOL else 0 for v in range(256)],
        [255 if abs(v - rgb[2]) <= MASK_LINF_TOL else 0 for v in range(256)],
    )
    for z, rgb in ZONE_CENTROIDS.items()
}
_DIFF4X_LUT: List[int] = [min(255, v * 4) for v in range(256)]


# =============================================================================
# 1. Pure-Pillow Image, Mask & Zone Audit Utilities
# =============================================================================


def sanitize_json(obj: Any) -> Any:
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    if isinstance(obj, dict):
        return {str(k): sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize_json(v) for v in obj]
    return obj


def decode_data_url_to_rgb(data_url: str) -> Image.Image:
    prefix = "base64,"
    idx = data_url.find(prefix)
    if idx < 0:
        raise ValueError("Invalid canvas data URL (missing base64 payload)")
    raw = base64.b64decode(data_url[idx + len(prefix) :])
    with Image.open(io.BytesIO(raw)) as im:
        return im.convert("RGB")


def save_rgb_png(img: Image.Image, path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format="PNG")
    return str(path)


def make_diff4x_image(img_a: Image.Image, img_b: Image.Image) -> Image.Image:
    diff = ImageChops.difference(img_a, img_b)
    return diff.point(_DIFF4X_LUT * 3)


def percentile_from_hist(hist: Sequence[int], frac: float) -> float:
    total = sum(hist)
    if total <= 0:
        return 0.0
    target = frac * total
    acc = 0
    for val, cnt in enumerate(hist):
        acc += cnt
        if acc >= target:
            return float(val)
    return float(len(hist) - 1)


def compute_image_diff(img_a: Image.Image, img_b: Image.Image) -> Dict[str, Any]:
    if img_a.size != img_b.size:
        raise ValueError(f"Image size mismatch: {img_a.size} vs {img_b.size}")
    diff = ImageChops.difference(img_a, img_b)
    max_rgb_diff = int(max(mx for _, mx in diff.getextrema()))
    mad_rgb = float(sum(ImageStat.Stat(diff).mean) / 3.0)
    r, g, b = diff.split()
    max_ch = ImageChops.lighter(ImageChops.lighter(r, g), b)
    hist = max_ch.histogram()
    total_px = img_a.width * img_a.height
    return {
        "width": img_a.width,
        "height": img_a.height,
        "total_pixels": total_px,
        "mae": round(mad_rgb, 6),
        "max_rgb_diff": max_rgb_diff,
        "diff_px_gt0": int(sum(hist[1:])),
        "diff_px_gt2": int(sum(hist[3:])),
        "diff_px_gt8": int(sum(hist[9:])),
    }


def mask_from_diag6_image(mask_img: Image.Image) -> Image.Image:
    r, g, b = mask_img.split()
    min_rb = ImageChops.darker(r, b)
    clean = ImageChops.subtract(min_rb, g)
    return clean.point(lambda v: 255 if v > 120 else 0, mode="L")


def compute_masked_simple_diff(
    img_a: Image.Image, img_b: Image.Image, mask_l: Image.Image
) -> Dict[str, Any]:
    px_count = int(sum(mask_l.histogram()[128:]))
    if px_count == 0:
        return {
            "px_count": 0,
            "diff_px_gt0": 0,
            "diff_px_gt2": 0,
            "mae": 0.0,
            "max_abs": 0,
            "mean_rb_a": 0.0,
            "mean_rb_b": 0.0,
            "rb_shift": 0.0,
            "lit_warm_shift_rb": 0.0,
        }
    diff = ImageChops.difference(img_a, img_b)
    dr, dg, db = diff.split()
    max_ch = ImageChops.lighter(ImageChops.lighter(dr, dg), db)
    hist = max_ch.histogram(mask=mask_l)
    max_abs = 0
    for val in range(255, -1, -1):
        if hist[val] > 0:
            max_abs = val
            break
    mae = float(sum(ImageStat.Stat(diff, mask_l).mean) / 3.0)
    mean_a = ImageStat.Stat(img_a, mask_l).mean
    mean_b = ImageStat.Stat(img_b, mask_l).mean
    rb_a = float(mean_a[0] - mean_a[2])
    rb_b = float(mean_b[0] - mean_b[2])

    luma_a = img_a.convert("L")
    lit_gate = luma_a.point(lambda v: 255 if v > 90 else 0, mode="L")
    lit_mask = ImageChops.darker(mask_l, lit_gate)
    lit_px = int(sum(lit_mask.histogram()[128:]))
    if lit_px > 0:
        lma = ImageStat.Stat(img_a, lit_mask).mean
        lmb = ImageStat.Stat(img_b, lit_mask).mean
        lit_warm_shift_rb = float((lmb[0] - lmb[2]) - (lma[0] - lma[2]))
    else:
        lit_warm_shift_rb = rb_b - rb_a

    return {
        "px_count": px_count,
        "diff_px_gt0": int(sum(hist[1:])),
        "diff_px_gt2": int(sum(hist[3:])),
        "mae": round(mae, 6),
        "max_abs": int(max_abs),
        "mean_rb_a": round(rb_a, 4),
        "mean_rb_b": round(rb_b, 4),
        "rb_shift": round(rb_b - rb_a, 4),
        "lit_warm_shift_rb": round(lit_warm_shift_rb, 4),
    }


def decode_diag7_masks(mask_img: Image.Image) -> Tuple[Dict[str, Image.Image], Dict[str, Image.Image]]:
    """
    Decodes diagMode=7 RGB mask into mutually-exclusive binary 'L' masks (L_inf <= 18),
    plus 1-px interior-eroded (3x3 MinFilter) masks for all protected zones.
    """
    r_ch, g_ch, b_ch = mask_img.split()
    masks: Dict[str, Image.Image] = {}
    for zname, (lr, lg, lb) in _ZONE_LUTS.items():
        mr = r_ch.point(lr)
        mg = g_ch.point(lg)
        mb = b_ch.point(lb)
        masks[zname] = ImageChops.darker(ImageChops.darker(mr, mg), mb)

    ring_union = masks[RING_SUBZONES[0]]
    for sub in RING_SUBZONES[1:]:
        ring_union = ImageChops.lighter(ring_union, masks[sub])
    masks["ring_all_nonbeacon"] = ring_union

    eroded: Dict[str, Image.Image] = {}
    filt = ImageFilter.MinFilter(3)
    for pz in PROTECTED_ZONES:
        eroded[pz] = masks[pz].filter(filt)
    return masks, eroded


def _audit_protected_mask(
    diff_img: Image.Image, max_ch_img: Image.Image, mask_l: Image.Image
) -> Dict[str, Any]:
    px_count = int(mask_l.histogram()[255])
    if px_count == 0:
        return {
            "px_count": 0,
            "diff_px_gt0": 0,
            "diff_px_gt2": 0,
            "mae": 0.0,
            "max_abs": 0,
        }
    hist = max_ch_img.histogram(mask=mask_l)
    max_abs = 0
    for val in range(255, -1, -1):
        if hist[val] > 0:
            max_abs = val
            break
    mae = float(sum(ImageStat.Stat(diff_img, mask_l).mean) / 3.0)
    return {
        "px_count": px_count,
        "diff_px_gt0": int(sum(hist[1:])),
        "diff_px_gt2": int(sum(hist[3:])),
        "mae": round(mae, 6),
        "max_abs": int(max_abs),
    }


def _rgb_chroma_image(img: Image.Image) -> Image.Image:
    r, g, b = img.split()
    mx = ImageChops.lighter(ImageChops.lighter(r, g), b)
    mn = ImageChops.darker(ImageChops.darker(r, g), b)
    return ImageChops.subtract(mx, mn)


def _audit_ring_mask(
    img_off: Image.Image,
    img_auto: Image.Image,
    diff_img: Image.Image,
    max_ch_img: Image.Image,
    luma_off: Image.Image,
    luma_auto: Image.Image,
    hsv_s_off: Image.Image,
    hsv_s_auto: Image.Image,
    rgb_chr_off: Image.Image,
    rgb_chr_auto: Image.Image,
    mask_l: Image.Image,
) -> Dict[str, Any]:
    px_count = int(mask_l.histogram()[255])
    if px_count == 0:
        return {
            "px_count": 0,
            "diff_px_gt0": 0,
            "diff_px_gt2": 0,
            "mae": 0.0,
            "max_abs": 0,
            "mean_luma_off": 0.0,
            "mean_luma_auto": 0.0,
            "p05_luma_off": 0.0,
            "p05_luma_auto": 0.0,
            "p99_luma_off": 0.0,
            "p99_luma_auto": 0.0,
            "crush_px_lt8_off": 0,
            "crush_px_lt8_auto": 0,
            "mean_rb_off": 0.0,
            "mean_rb_auto": 0.0,
            "rb_shift": 0.0,
            "mean_hsv_sat_off": 0.0,
            "mean_hsv_sat_auto": 0.0,
            "chroma_shift": 0.0,
            "mean_rgb_chroma_off": 0.0,
            "mean_rgb_chroma_auto": 0.0,
            "rgb_chroma_shift": 0.0,
        }

    d_hist = max_ch_img.histogram(mask=mask_l)
    max_abs = 0
    for val in range(255, -1, -1):
        if d_hist[val] > 0:
            max_abs = val
            break
    mae = float(sum(ImageStat.Stat(diff_img, mask_l).mean) / 3.0)

    l_hist_off = luma_off.histogram(mask=mask_l)
    l_hist_auto = luma_auto.histogram(mask=mask_l)
    mean_luma_off = float(ImageStat.Stat(luma_off, mask_l).mean[0])
    mean_luma_auto = float(ImageStat.Stat(luma_auto, mask_l).mean[0])
    p05_off = percentile_from_hist(l_hist_off, 0.05)
    p05_auto = percentile_from_hist(l_hist_auto, 0.05)
    p99_off = percentile_from_hist(l_hist_off, 0.99)
    p99_auto = percentile_from_hist(l_hist_auto, 0.99)
    crush_off = int(sum(l_hist_off[:8]))
    crush_auto = int(sum(l_hist_auto[:8]))

    rgb_mean_off = ImageStat.Stat(img_off, mask_l).mean
    rgb_mean_auto = ImageStat.Stat(img_auto, mask_l).mean
    mean_rb_off = float(rgb_mean_off[0] - rgb_mean_off[2])
    mean_rb_auto = float(rgb_mean_auto[0] - rgb_mean_auto[2])
    rb_shift = mean_rb_auto - mean_rb_off

    hsv_sat_off = float(ImageStat.Stat(hsv_s_off, mask_l).mean[0]) / 255.0
    hsv_sat_auto = float(ImageStat.Stat(hsv_s_auto, mask_l).mean[0]) / 255.0
    chroma_shift = hsv_sat_auto - hsv_sat_off

    rgb_c_off = float(ImageStat.Stat(rgb_chr_off, mask_l).mean[0])
    rgb_c_auto = float(ImageStat.Stat(rgb_chr_auto, mask_l).mean[0])

    return {
        "px_count": px_count,
        "diff_px_gt0": int(sum(d_hist[1:])),
        "diff_px_gt2": int(sum(d_hist[3:])),
        "mae": round(mae, 6),
        "max_abs": int(max_abs),
        "mean_luma_off": round(mean_luma_off, 4),
        "mean_luma_auto": round(mean_luma_auto, 4),
        "p05_luma_off": round(p05_off, 2),
        "p05_luma_auto": round(p05_auto, 2),
        "p99_luma_off": round(p99_off, 2),
        "p99_luma_auto": round(p99_auto, 2),
        "crush_px_lt8_off": crush_off,
        "crush_px_lt8_auto": crush_auto,
        "mean_rb_off": round(mean_rb_off, 4),
        "mean_rb_auto": round(mean_rb_auto, 4),
        "rb_shift": round(rb_shift, 4),
        "mean_hsv_sat_off": round(hsv_sat_off, 5),
        "mean_hsv_sat_auto": round(hsv_sat_auto, 5),
        "chroma_shift": round(chroma_shift, 5),
        "mean_rgb_chroma_off": round(rgb_c_off, 4),
        "mean_rgb_chroma_auto": round(rgb_c_auto, 4),
        "rgb_chroma_shift": round(rgb_c_auto - rgb_c_off, 4),
    }


def run_masked_zone_audit(
    img_off: Image.Image,
    img_auto: Image.Image,
    decoded_masks: Tuple[Dict[str, Image.Image], Dict[str, Image.Image]],
) -> Dict[str, Any]:
    if img_off.size != img_auto.size:
        raise ValueError(f"Audit image size mismatch: {img_off.size} vs {img_auto.size}")
    masks, eroded = decoded_masks

    diff_img = ImageChops.difference(img_off, img_auto)
    dr, dg, db = diff_img.split()
    max_ch_img = ImageChops.lighter(ImageChops.lighter(dr, dg), db)
    full_diff = compute_image_diff(img_off, img_auto)

    luma_off = img_off.convert("L")
    luma_auto = img_auto.convert("L")
    hsv_s_off = img_off.convert("HSV").split()[1]
    hsv_s_auto = img_auto.convert("HSV").split()[1]
    rgb_chr_off = _rgb_chroma_image(img_off)
    rgb_chr_auto = _rgb_chroma_image(img_auto)

    protected_out: Dict[str, Any] = {}
    max_eroded_abs = 0
    total_eroded_gt0 = 0
    total_eroded_gt2 = 0
    max_full_abs = 0
    for pz in PROTECTED_ZONES:
        full_st = _audit_protected_mask(diff_img, max_ch_img, masks[pz])
        er_st = _audit_protected_mask(diff_img, max_ch_img, eroded[pz])
        protected_out[pz] = {"full": full_st, "eroded": er_st}
        max_eroded_abs = max(max_eroded_abs, er_st["max_abs"])
        total_eroded_gt0 += er_st["diff_px_gt0"]
        total_eroded_gt2 += er_st["diff_px_gt2"]
        max_full_abs = max(max_full_abs, full_st["max_abs"])

    ring_out: Dict[str, Any] = {}
    for rz in RING_ZONES:
        ring_out[rz] = _audit_ring_mask(
            img_off,
            img_auto,
            diff_img,
            max_ch_img,
            luma_off,
            luma_auto,
            hsv_s_off,
            hsv_s_auto,
            rgb_chr_off,
            rgb_chr_auto,
            masks[rz],
        )

    ra = ring_out["ring_all_nonbeacon"]
    b_full = protected_out["beacon"]["full"]
    b_er = protected_out["beacon"]["eroded"]

    return {
        "full_frame_diff": full_diff,
        "protected_zones": protected_out,
        "ring_zones": ring_out,
        "summary": {
            "protected_eroded_max_abs": max_eroded_abs,
            "protected_eroded_diff_px_gt0": total_eroded_gt0,
            "protected_eroded_diff_px_gt2": total_eroded_gt2,
            "protected_full_max_abs": max_full_abs,
            "beacon_full_max_abs": b_full["max_abs"],
            "beacon_full_diff_px_gt0": b_full["diff_px_gt0"],
            "beacon_eroded_max_abs": b_er["max_abs"],
            "beacon_eroded_diff_px_gt0": b_er["diff_px_gt0"],
            "ring_all_px_count": ra["px_count"],
            "ring_all_mae": ra["mae"],
            "ring_all_max_abs": ra["max_abs"],
            "ring_all_mean_luma_off": ra["mean_luma_off"],
            "ring_all_mean_luma_auto": ra["mean_luma_auto"],
            "ring_all_p05_luma_off": ra["p05_luma_off"],
            "ring_all_p05_luma_auto": ra["p05_luma_auto"],
            "ring_all_p99_luma_off": ra["p99_luma_off"],
            "ring_all_p99_luma_auto": ra["p99_luma_auto"],
            "ring_all_crush_delta": ra["crush_px_lt8_auto"] - ra["crush_px_lt8_off"],
            "ring_all_rb_shift": ra["rb_shift"],
            "ring_all_chroma_shift": ra["chroma_shift"],
        },
    }


def _load_collage_font(size: int = 16) -> ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
    ]
    for fp in candidates:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def build_stage1_preview_collage(
    tiles: Sequence[Tuple[str, Image.Image]],
    out_path: Path,
    cols: int = 4,
    tile_w: int = 640,
    tile_h: int = 360,
    header_h: int = 28,
) -> str:
    rows = int(math.ceil(len(tiles) / float(cols)))
    canvas_w = cols * tile_w
    canvas_h = rows * (tile_h + header_h)
    collage = Image.new("RGB", (canvas_w, canvas_h), (12, 16, 26))
    draw = ImageDraw.Draw(collage)
    font = _load_collage_font(15)

    for idx, (label, img) in enumerate(tiles):
        r = idx // cols
        c = idx % cols
        x0 = c * tile_w
        y0 = r * (tile_h + header_h)
        resized = img.resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + header_h - 1], fill=(20, 28, 44))
        draw.text((x0 + 8, y0 + 5), label, fill=(235, 240, 248), font=font)
        collage.paste(resized, (x0, y0 + header_h))
        draw.rectangle(
            [x0, y0, x0 + tile_w - 1, y0 + tile_h + header_h - 1],
            outline=(70, 95, 130),
            width=1,
        )

    return save_rgb_png(collage, out_path)


# =============================================================================
# 2. Local Static Server & Playwright Page Drivers
# =============================================================================


def start_local_server(port: int, h4c_dir: Optional[str] = None) -> subprocess.Popen:
    cmd = [sys.executable, str(SERVE_SCRIPT), "--host", "127.0.0.1", "--port", str(port)]
    if h4c_dir:
        cmd.extend(["--h4c-dir", h4c_dir])
    proc = subprocess.Popen(
        cmd, cwd=str(ROOT_DIR), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    url = f"http://127.0.0.1:{port}/exp_elevator_h4d/elevator_h4d_spec.json"
    deadline = time.perf_counter() + 15.0
    last_err: Optional[Exception] = None
    while time.perf_counter() < deadline:
        if proc.poll() is not None:
            out, err = proc.communicate(timeout=2)
            raise RuntimeError(f"serve.py exited early (rc={proc.returncode}): {out}\n{err}")
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return proc
        except Exception as exc:
            last_err = exc
            time.sleep(0.1)
    proc.terminate()
    raise RuntimeError(f"Timed out waiting for serve.py on port {port}: {last_err}")


def check_forbidden_fault_map_403(port: int) -> Dict[str, Any]:
    url = f"http://127.0.0.1:{port}/exp_elevator_h4c/assets/baked/coupling_ring_fail_climber_shadow_1024.png"
    try:
        with urllib.request.urlopen(url, timeout=3.0) as resp:
            return {"url": url, "status": resp.status, "blocked_403": resp.status == 403}
    except urllib.error.HTTPError as exc:
        return {"url": url, "status": exc.code, "blocked_403": exc.code == 403}
    except Exception as exc:
        return {"url": url, "status": -1, "error": str(exc), "blocked_403": False}


class H4dPageDriver:
    def __init__(self, page: Page, label: str = "h4d_headless") -> None:
        self.page = page
        self.label = label
        self.console_errors: List[str] = []
        self.console_warnings: List[str] = []
        self.page_errors: List[str] = []
        self.failed_requests: List[str] = []
        self.http_errors: List[str] = []
        self.expected_404_events: List[str] = []
        self.ring_tex_requests: List[Dict[str, Any]] = []
        self.gl_errors: List[Dict[str, Any]] = []
        self.allow_missing_tex_404: bool = False

        page.on("console", self._on_console)
        page.on("pageerror", self._on_pageerror)
        page.on("requestfailed", self._on_requestfailed)
        page.on("response", self._on_response)

    def _on_console(self, msg: Any) -> None:
        txt = msg.text
        if msg.type == "error":
            if self.allow_missing_tex_404 and ("__missing_ring_struct_test__" in txt or "404" in txt):
                self.expected_404_events.append(f"console: {txt}")
                return
            self.console_errors.append(txt)
        elif msg.type == "warning":
            self.console_warnings.append(txt)

    def _on_pageerror(self, exc: Any) -> None:
        self.page_errors.append(str(exc))

    def _on_requestfailed(self, req: Any) -> None:
        self.failed_requests.append(f"{req.method} {req.url} ({req.failure})")

    def _on_response(self, resp: Any) -> None:
        url = resp.url
        if "coupling_ring_struct_B_1024.png" in url:
            self.ring_tex_requests.append({"url": url, "status": resp.status})
        if resp.status >= 400:
            if self.allow_missing_tex_404 and "__missing_ring_struct_test__.png" in url and resp.status == 404:
                self.expected_404_events.append(f"HTTP {resp.status} {url}")
                return
            self.http_errors.append(f"HTTP {resp.status} {url}")

    def goto_and_wait_ready(self, url: str, timeout_ms: int = 45000) -> float:
        t0 = time.perf_counter()
        self.page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        self.page.wait_for_function(
            "() => Boolean((window.__ELEVATOR_H4D__ && window.__ELEVATOR_H4D__.ready) || window.__h4dElevatorBootError)",
            timeout=timeout_ms,
        )
        boot_err = self.page.evaluate("() => window.__h4dElevatorBootError || null")
        if boot_err:
            raise RuntimeError(f"H4d app boot error ({self.label}): {boot_err}")
        return round((time.perf_counter() - t0) * 1000.0, 2)

    def set_state(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        return self.page.evaluate("(p) => window.__ELEVATOR_H4D__.setState(p)", patch)

    def wait_for_ring_ready(self, timeout_ms: int = 15000) -> Dict[str, Any]:
        return self.page.evaluate("(ms) => window.__ELEVATOR_H4D__.waitForRingStructReady(ms)", timeout_ms)

    def ensure_ring_ready(self, timeout_ms: int = 15000) -> Dict[str, Any]:
        return self.page.evaluate(
            """async (ms) => {
                const r = window.__ELEVATOR_H4D__.renderer;
                if (r.ringStructTexObj && r.ringStructTexObj.tex && !r._ringStructLoadPromise && r._ringStructStatus === 'ready') {
                    return window.__ELEVATOR_H4D__.getRingStructAudit();
                }
                return await window.__ELEVATOR_H4D__.waitForRingStructReady(ms);
            }""",
            timeout_ms,
        )

    def render_frame(self, t_sec: Optional[float] = None, force_fresh_shadows: bool = False) -> Dict[str, Any]:
        return self.page.evaluate(
            """([t, fresh]) => {
                const r = window.__ELEVATOR_H4D__.renderer;
                if (fresh) {
                    r._shadowDirty = true;
                    r._localShadowDirty = true;
                }
                return t === null ? window.__ELEVATOR_H4D__.renderFrame() : window.__ELEVATOR_H4D__.renderFrame(t);
            }""",
            [t_sec, force_fresh_shadows],
        )

    def resize_only(self, w: int, h: int) -> None:
        self.page.set_viewport_size({"width": w, "height": h})
        self.page.evaluate(
            """([w, h]) => {
                const c = document.getElementById('glCanvas');
                if (c) { c.style.width = w + 'px'; c.style.height = h + 'px'; }
                window.__ELEVATOR_H4D__.renderer.resize(w, h);
            }""",
            [w, h],
        )

    def get_state(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H4D__.getState()")

    def get_ring_audit(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H4D__.getRingStructAudit()")

    def get_assembly_metrics(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H4D__.getAssemblyMetrics()")

    def get_gpu_handles(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H4D__.getGpuHandleStats()")

    def get_env(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H4D__.renderer.getTelemetryEnv()")

    def get_last_telemetry(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H4D__.renderer.lastFrameTelemetry")

    def project_world_point(self, pt: Sequence[float]) -> Dict[str, Any]:
        return self.page.evaluate("(pt) => window.__ELEVATOR_H4D__.projectWorldPoint(pt)", list(pt))

    def pick_at_screen(self, sx: float, sy: float, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate("([x, y, o]) => window.__ELEVATOR_H4D__.pickAtScreen(x, y, o)", [sx, sy, opts or {}])

    def scrub_to(self, t_sec: float) -> Dict[str, Any]:
        return self.page.evaluate("(t) => window.__ELEVATOR_H4D__.scrubTo(t)", t_sec)

    def capture_canvas_rgb(self, filename: Optional[str] = None) -> Image.Image:
        data_url = self.page.evaluate("() => window.__ELEVATOR_H4D__.getDataUrl()")
        img = decode_data_url_to_rgb(data_url)
        if filename:
            save_rgb_png(img, FRAMES_DIR / filename)
        return img

    def capture_diag7_mask(self, filename: Optional[str] = None) -> Image.Image:
        self.set_state({"diagMode": 7})
        mask_rgb = self.capture_canvas_rgb(filename)
        self.set_state({"diagMode": 0, "_skipRender": True})
        return mask_rgb

    def capture_part_mask(self, instance_id: str) -> Image.Image:
        self.set_state({"diagMode": 6, "highlightPartId": instance_id})
        mask_rgb = self.capture_canvas_rgb(None)
        self.set_state({"diagMode": 0, "highlightPartId": None, "_skipRender": True})
        return mask_from_diag6_image(mask_rgb)

    def benchmark_sync(self, opts: Dict[str, Any]) -> Dict[str, Any]:
        return self.page.evaluate("(o) => window.__ELEVATOR_H4D__.benchmarkSync(o)", opts)

    def check_gl_error(self, label: str) -> int:
        err = int(
            self.page.evaluate(
                "() => window.__ELEVATOR_H4D__ && window.__ELEVATOR_H4D__.renderer && window.__ELEVATOR_H4D__.renderer.gl ? window.__ELEVATOR_H4D__.renderer.gl.getError() : 0"
            )
        )
        if err != 0:
            self.gl_errors.append({"label": label, "gl_error": err})
        return err

    def dispose_and_verify(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H4D__.disposeAndVerify()")

    def error_summary(self) -> Dict[str, Any]:
        return {
            "console_errors": list(self.console_errors),
            "page_errors": list(self.page_errors),
            "failed_requests": list(self.failed_requests),
            "http_errors": list(self.http_errors),
            "gl_errors": list(self.gl_errors),
            "expected_404_events": list(self.expected_404_events),
            "zero_unexpected_errors": (
                len(self.console_errors) == 0
                and len(self.page_errors) == 0
                and len(self.failed_requests) == 0
                and len(self.http_errors) == 0
                and len(self.gl_errors) == 0
            ),
        }


class H4bReferenceDriver:
    """Minimal read-only driver for unmodified exp_elevator_h4b/web/index.html bit-exact parity check."""

    def __init__(self, page: Page) -> None:
        self.page = page
        self.errors: List[str] = []
        page.on("pageerror", lambda exc: self.errors.append(str(exc)))

    def goto_and_wait_ready(self, url: str, timeout_ms: int = 45000) -> float:
        t0 = time.perf_counter()
        self.page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        self.page.wait_for_function(
            "() => Boolean((window.__h4bElevator && window.__h4bElevator.ready) || window.__h4bElevatorBootError)",
            timeout=timeout_ms,
        )
        boot_err = self.page.evaluate("() => window.__h4bElevatorBootError || null")
        if boot_err:
            raise RuntimeError(f"H4b ref boot error: {boot_err}")
        return round((time.perf_counter() - t0) * 1000.0, 2)

    def set_state(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        return self.page.evaluate("(p) => window.__h4bElevator.setState(p)", patch)

    def capture_canvas_rgb(self) -> Image.Image:
        data_url = self.page.evaluate("() => window.__h4bElevator.getDataUrl()")
        return decode_data_url_to_rgb(data_url)

    def dispose_and_verify(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__h4bElevator.disposeAndVerify()")


def collect_environment_info(drv: H4dPageDriver, cold_load_ms: float) -> Dict[str, Any]:
    env_gl = drv.get_env()
    init_metrics = drv.get_assembly_metrics()
    user_agent = drv.page.evaluate("() => navigator.userAgent")
    try:
        pw_ver = importlib.metadata.version("playwright")
    except Exception:
        pw_ver = "unknown"
    try:
        pil_ver = importlib.metadata.version("Pillow")
    except Exception:
        pil_ver = getattr(Image, "__version__", "unknown")
    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "os": platform.platform(),
        "cpu_arch": platform.machine(),
        "cpu_count": os.cpu_count(),
        "python_version": platform.python_version(),
        "playwright_version": pw_ver,
        "pillow_version": pil_ver,
        "chromium_user_agent": user_agent,
        "webgl2_renderer": env_gl["rendererString"],
        "webgl2_vendor": env_gl["vendorString"],
        "webgl2_version": env_gl["webglVersion"],
        "hardware_gpu_tested": False,
        "render_backend_class": "software_webgl2_swiftshader_only",
        "cold_page_load_ms": cold_load_ms,
        "init_timing_ms": init_metrics["initTimingMs"],
        "initial_live_prototypes": init_metrics["livePrototypes"],
        "initial_live_prototype_ids": init_metrics["livePrototypeIds"],
    }


def compact_per_ring_weights(per_ring_table: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for row in per_ring_table:
        out[row["id"]] = {
            "visibleInFrustum": row["visibleInFrustum"],
            "distM": row["distM"],
            "diamFracH": row["diamFracH"],
            "projectedOuterPx": row["projectedOuterPx"],
            "naturalAutoWeight": row["naturalAutoWeight"],
            "effectiveWeight": row["effectiveWeight"],
            "texHandleId": row["texHandleId"],
            "isHealthyRing": row["isHealthyRing"],
        }
    return out


# =============================================================================
# 3. Stage 1: Keyframes, 2x2 Matrix, Multi-Ring Oblique & Masked Zone Audit
# =============================================================================


def run_stage1(
    pw: Playwright,
    h4d_base_url: str,
    strength: float,
    port: int,
    h4c_dir: Optional[str],
) -> Tuple[Dict[str, Any], bool]:
    t0_stage1 = time.perf_counter()
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    saved_frames: List[str] = []

    def track_save(fname: str, img: Image.Image) -> str:
        p = save_rgb_png(img, FRAMES_DIR / fname)
        saved_frames.append(p)
        return p

    browser = pw.chromium.launch(headless=True, args=CHROMIUM_ARGS)
    try:
        context = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        page = context.new_page()
        drv = H4dPageDriver(page, label="stage1")

        # 1. Boot at Far Overview (t=0.5s, RingAuto, Mode C, cull=1, f3, 10 segs)
        init_url = (
            f"{h4d_base_url}?headless=1&w=1280&h=720"
            f"&cam=cam_scale_tracking_10s&t=0.5&ringMode=RingAuto"
            f"&renderMode=C_instanced_local_shadow&cull=1&shading=f3&segs=10&strength={strength}"
        )
        print(f"[H4d-Stage1] Booting {init_url} ...", flush=True)
        cold_load_ms = drv.goto_and_wait_ready(init_url)
        env_info = collect_environment_info(drv, cold_load_ms)

        # 2. Verify initial Far Overview lazy-load gate immediately upon load
        init_audit = drv.get_ring_audit()
        init_tel = drv.get_last_telemetry()
        ring_reqs_at_boot = len(drv.ring_tex_requests)
        lazy_load_gate_ok = (
            init_audit["ringStructLoaded"] is False
            and init_audit["ringStructDownloadBytes"] == 0
            and init_audit["ringStructVramBytes"] == 0
            and init_audit["protoHashAudit"]["match"] is True
            and init_audit["protoHashAudit"]["effectiveMatch"] is True
            and ring_reqs_at_boot == 0
        )
        lazy_load_gate = {
            "t": init_tel["t"],
            "camera": init_tel["camera"],
            "ringStructMode": init_audit["ringStructMode"],
            "ringStructStatus": init_audit["ringStructStatus"],
            "ringStructLoaded": init_audit["ringStructLoaded"],
            "ringStructDownloadBytes": init_audit["ringStructDownloadBytes"],
            "ringStructVramBytes": init_audit["ringStructVramBytes"],
            "maxHealthyRingDiamFrac": init_audit["maxHealthyRingDiamFrac"],
            "ring_tex_http_requests_at_boot": ring_reqs_at_boot,
            "protoHashAudit": init_audit["protoHashAudit"],
            "pass": lazy_load_gate_ok,
        }
        print(
            f"[H4d-Stage1] Lazy-load gate (t=0.5s RingAuto): loaded={init_audit['ringStructLoaded']} "
            f"dl={init_audit['ringStructDownloadBytes']}B protoMatch={init_audit['protoHashAudit']['match']} "
            f"maxDiam={init_audit['maxHealthyRingDiamFrac']} -> {'PASS' if lazy_load_gate_ok else 'FAIL'}",
            flush=True,
        )

        # 3. Capture exact same-frame 720p RingOff vs RingAuto across all 6 tracking timestamps
        print("[H4d-Stage1] Capturing 6 tracking keyframes (720p RingOff vs RingAuto + RingOn refs)...", flush=True)
        tracking_records: Dict[str, Any] = {}
        tracking_imgs_auto: Dict[str, Image.Image] = {}
        tracking_imgs_off: Dict[str, Image.Image] = {}

        base_track_patch = {
            "camera": "cam_scale_tracking_10s",
            "renderMode": "C_instanced_local_shadow",
            "frustumCulling": True,
            "shadingMode": "f3",
            "numSegments": 10,
            "sunPreset": "sun_default",
            "exposure": 1.08,
            "ringStructStrength": strength,
            "ceRingGlobalCoupling": False,
            "simulateProtoHashMismatch": False,
            "simulateMissingRingTex": False,
            "diagMode": 0,
        }

        save_mask_tags = {"t46", "t48", "t96"}

        for t_val, tag in TRACK_TIMESTAMPS:
            # Capture RingAuto first at t=0.5 so lazy-load stays unloaded during t=0.5
            if tag == "t05":
                img_auto = drv.capture_canvas_rgb(None)
                track_save(f"stage1_track_{tag}_auto.png", img_auto)
                tel_auto = drv.get_last_telemetry()
                audit_auto = drv.get_ring_audit()

                drv.set_state({**base_track_patch, "t": t_val, "ringStructMode": "RingOff"})
                img_off = drv.capture_canvas_rgb(None)
                track_save(f"stage1_track_{tag}_off.png", img_off)
                tel_off = drv.get_last_telemetry()
            else:
                drv.set_state({**base_track_patch, "t": t_val, "ringStructMode": "RingOff"})
                img_off = drv.capture_canvas_rgb(None)
                track_save(f"stage1_track_{tag}_off.png", img_off)
                tel_off = drv.get_last_telemetry()

                drv.set_state({**base_track_patch, "t": t_val, "ringStructMode": "RingAuto"})
                audit_auto = drv.wait_for_ring_ready(15000)
                tel_auto = drv.get_last_telemetry()
                img_auto = drv.capture_canvas_rgb(None)
                track_save(f"stage1_track_{tag}_auto.png", img_auto)

            tracking_imgs_off[tag] = img_off
            tracking_imgs_auto[tag] = img_auto

            img_on: Optional[Image.Image] = None
            audit_on: Optional[Dict[str, Any]] = None
            if tag in ("t29", "t96"):
                drv.set_state({**base_track_patch, "t": t_val, "ringStructMode": "RingOn"})
                audit_on = drv.wait_for_ring_ready(15000)
                img_on = drv.capture_canvas_rgb(None)
                track_save(f"stage1_track_{tag}_on.png", img_on)

            mask_fname = f"stage1_track_{tag}_mask.png" if tag in save_mask_tags else None
            mask_rgb = drv.capture_diag7_mask(None)
            if mask_fname:
                track_save(mask_fname, mask_rgb)
            decoded_m = decode_diag7_masks(mask_rgb)

            audit_auto_vs_off = run_masked_zone_audit(img_off, img_auto, decoded_m)
            rec: Dict[str, Any] = {
                "t": t_val,
                "tag": tag,
                "resolution": "1280x720",
                "climber_y_m": tel_auto["y"],
                "climber_v_mps": tel_auto["v"],
                "phase": tel_auto["phase"],
                "camDistToClimber": tel_auto["camDistToClimber"],
                "localShadowWeight": tel_auto["localShadowWeight"],
                "localShadowActive": tel_auto["localShadowActive"],
                "draws_off": {
                    "mainDraws": tel_off["mainDraws"],
                    "globalShadowDraws": tel_off["globalShadowDraws"],
                    "localShadowDraws": tel_off["localShadowDraws"],
                    "triangles": tel_off["triangles"],
                },
                "draws_auto": {
                    "mainDraws": tel_auto["mainDraws"],
                    "globalShadowDraws": tel_auto["globalShadowDraws"],
                    "localShadowDraws": tel_auto["localShadowDraws"],
                    "triangles": tel_auto["triangles"],
                },
                "ringStructStatus": audit_auto["ringStructStatus"],
                "ringStructLoaded": audit_auto["ringStructLoaded"],
                "ringStructDownloadBytes": audit_auto["ringStructDownloadBytes"],
                "ringStructVramBytes": audit_auto["ringStructVramBytes"],
                "activeRingCount": audit_auto["activeRingCount"],
                "maxHealthyRingDiamFrac": audit_auto["maxHealthyRingDiamFrac"],
                "uniqueRingTexHandlesAcrossActiveRings": audit_auto["uniqueRingTexHandlesAcrossActiveRings"],
                "perRingWeights": compact_per_ring_weights(audit_auto["perRingTable"]),
                "masked_audit_auto_vs_off": audit_auto_vs_off,
            }
            if img_on is not None and audit_on is not None:
                rec["ringOn_activeRingCount"] = audit_on["activeRingCount"]
                rec["masked_audit_on_vs_off"] = run_masked_zone_audit(img_off, img_on, decoded_m)

            tracking_records[tag] = rec
            s_auto = audit_auto_vs_off["summary"]
            print(
                f"  track {tag} (t={t_val:.1f}s): activeRings={audit_auto['activeRingCount']} "
                f"maxDiam={audit_auto['maxHealthyRingDiamFrac']:.4f} "
                f"ringMAE={s_auto['ring_all_mae']:.3f} ringMax={s_auto['ring_all_max_abs']} "
                f"protErMax={s_auto['protected_eroded_max_abs']} beaconFullMax={s_auto['beacon_full_max_abs']}",
                flush=True,
            )

        # Difference heatmap for track t=4.8
        diff4x_track48 = make_diff4x_image(tracking_imgs_auto["t48"], tracking_imgs_off["t48"])
        track_save("stage1_diff4x_track_t48.png", diff4x_track48)

        # 4. Diagnostic camera cam_diag_closeup @ t=4.8s (720p 2x2 Shadow x Structure Matrix + soft 0.55x)
        print("[H4d-Stage1] Capturing cam_diag_closeup @ t=4.8s 720p 2x2 Shadow x Structure matrix...", flush=True)
        diag_base_patch = {
            "camera": "cam_diag_closeup",
            "t": 4.8,
            "frustumCulling": True,
            "shadingMode": "f3",
            "numSegments": 10,
            "sunPreset": "sun_default",
            "exposure": 1.08,
            "ceRingGlobalCoupling": False,
            "simulateProtoHashMismatch": False,
            "simulateMissingRingTex": False,
            "diagMode": 0,
        }

        drv.set_state({**diag_base_patch, "renderMode": "B_instanced", "ringStructMode": "RingOff", "ringStructStrength": strength})
        img_2x2_g_off = drv.capture_canvas_rgb(None)
        track_save("stage1_diag48_2x2_global_off.png", img_2x2_g_off)
        tel_2x2_g_off = drv.get_last_telemetry()

        drv.set_state({**diag_base_patch, "renderMode": "B_instanced", "ringStructMode": "RingOn", "ringStructStrength": strength})
        audit_2x2_g_on = drv.wait_for_ring_ready(15000)
        img_2x2_g_on = drv.capture_canvas_rgb(None)
        track_save("stage1_diag48_2x2_global_on.png", img_2x2_g_on)
        tel_2x2_g_on = drv.get_last_telemetry()

        drv.set_state({**diag_base_patch, "renderMode": "C_instanced_local_shadow", "ringStructMode": "RingOff", "ringStructStrength": strength})
        img_2x2_l_off = drv.capture_canvas_rgb(None)
        track_save("stage1_diag48_2x2_local_off.png", img_2x2_l_off)
        tel_2x2_l_off = drv.get_last_telemetry()

        drv.set_state({**diag_base_patch, "renderMode": "C_instanced_local_shadow", "ringStructMode": "RingOn", "ringStructStrength": strength})
        audit_2x2_l_on = drv.wait_for_ring_ready(15000)
        img_2x2_l_on = drv.capture_canvas_rgb(None)
        track_save("stage1_diag48_2x2_local_on.png", img_2x2_l_on)
        tel_2x2_l_on = drv.get_last_telemetry()

        # Verify RingAuto == RingOn on cam_diag_closeup @ t=4.8 (ring_0 w=1.0)
        drv.set_state({**diag_base_patch, "renderMode": "C_instanced_local_shadow", "ringStructMode": "RingAuto", "ringStructStrength": strength})
        audit_diag_auto = drv.wait_for_ring_ready(15000)
        img_diag_l_auto = drv.capture_canvas_rgb(None)
        diag_auto_vs_on_diff = compute_image_diff(img_2x2_l_on, img_diag_l_auto)

        # Soft 0.55x visual reference
        drv.set_state({**diag_base_patch, "renderMode": "C_instanced_local_shadow", "ringStructMode": "RingOn", "ringStructStrength": 0.55})
        drv.wait_for_ring_ready(15000)
        img_diag_soft055 = drv.capture_canvas_rgb(None)
        track_save("stage1_diag48_local_soft055.png", img_diag_soft055)

        # Restore strength & capture diag48 mask
        drv.set_state({**diag_base_patch, "renderMode": "C_instanced_local_shadow", "ringStructMode": "RingAuto", "ringStructStrength": strength})
        mask_diag48_rgb = drv.capture_diag7_mask(None)
        track_save("stage1_diag48_mask.png", mask_diag48_rgb)
        decoded_diag48 = decode_diag7_masks(mask_diag48_rgb)

        diff4x_diag48 = make_diff4x_image(img_2x2_l_on, img_2x2_l_off)
        track_save("stage1_diff4x_diag_t48.png", diff4x_diag48)

        audit_2x2_global_on_vs_off = run_masked_zone_audit(img_2x2_g_off, img_2x2_g_on, decoded_diag48)
        audit_2x2_local_on_vs_off = run_masked_zone_audit(img_2x2_l_off, img_2x2_l_on, decoded_diag48)
        audit_2x2_local_soft_vs_off = run_masked_zone_audit(img_2x2_l_off, img_diag_soft055, decoded_diag48)
        audit_2x2_local_vs_global_off = run_masked_zone_audit(img_2x2_g_off, img_2x2_l_off, decoded_diag48)
        audit_2x2_local_vs_global_on = run_masked_zone_audit(img_2x2_g_on, img_2x2_l_on, decoded_diag48)

        diag48_2x2_report = {
            "camera": "cam_diag_closeup",
            "t": 4.8,
            "resolution": "1280x720",
            "exposure": 1.08,
            "strength": strength,
            "local_auto_vs_on_diff": diag_auto_vs_on_diff,
            "perRingWeights_auto": compact_per_ring_weights(audit_diag_auto["perRingTable"]),
            "cells": {
                "global_off": {
                    "renderMode": "B_instanced", "ringStructMode": "RingOff",
                    "mainDraws": tel_2x2_g_off["mainDraws"], "localShadowActive": tel_2x2_g_off["localShadowActive"],
                },
                "global_on": {
                    "renderMode": "B_instanced", "ringStructMode": "RingOn",
                    "mainDraws": tel_2x2_g_on["mainDraws"], "localShadowActive": tel_2x2_g_on["localShadowActive"],
                    "texHandleId": audit_2x2_g_on["ringStructTexHandleId"],
                },
                "local_off": {
                    "renderMode": "C_instanced_local_shadow", "ringStructMode": "RingOff",
                    "mainDraws": tel_2x2_l_off["mainDraws"], "localShadowActive": tel_2x2_l_off["localShadowActive"],
                    "localShadowTexelCm": tel_2x2_l_off["localShadowTexelCm"],
                },
                "local_on": {
                    "renderMode": "C_instanced_local_shadow", "ringStructMode": "RingOn",
                    "mainDraws": tel_2x2_l_on["mainDraws"], "localShadowActive": tel_2x2_l_on["localShadowActive"],
                    "localShadowTexelCm": tel_2x2_l_on["localShadowTexelCm"],
                    "texHandleId": audit_2x2_l_on["ringStructTexHandleId"],
                },
            },
            "masked_audit_global_on_vs_off": audit_2x2_global_on_vs_off,
            "masked_audit_local_on_vs_off": audit_2x2_local_on_vs_off,
            "masked_audit_local_soft055_vs_off": audit_2x2_local_soft_vs_off,
            "masked_audit_local_vs_global_off": audit_2x2_local_vs_global_off,
            "masked_audit_local_vs_global_on": audit_2x2_local_vs_global_on,
        }
        s_l = audit_2x2_local_on_vs_off["summary"]
        s_soft = audit_2x2_local_soft_vs_off["summary"]
        print(
            f"  diag48 720p Local On(1.0x) vs Off: ringMAE={s_l['ring_all_mae']:.3f} ringMax={s_l['ring_all_max_abs']} "
            f"luma={s_l['ring_all_mean_luma_off']:.1f}->{s_l['ring_all_mean_luma_auto']:.1f} "
            f"p05={s_l['ring_all_p05_luma_off']:.0f}->{s_l['ring_all_p05_luma_auto']:.0f} "
            f"p99={s_l['ring_all_p99_luma_off']:.0f}->{s_l['ring_all_p99_luma_auto']:.0f} "
            f"rbShift={s_l['ring_all_rb_shift']:+.3f} protErMax={s_l['protected_eroded_max_abs']}",
            flush=True,
        )
        print(
            f"  diag48 720p Local Soft(0.55x) vs Off: ringMAE={s_soft['ring_all_mae']:.3f} "
            f"luma={s_soft['ring_all_mean_luma_off']:.1f}->{s_soft['ring_all_mean_luma_auto']:.1f} "
            f"p05={s_soft['ring_all_p05_luma_off']:.0f}->{s_soft['ring_all_p05_luma_auto']:.0f}",
            flush=True,
        )

        # 5. Multi-Ring Same-Frame Oblique (cam_multiring_oblique @ t=4.8s, 720p)
        print("[H4d-Stage1] Capturing cam_multiring_oblique @ t=4.8s (720p Off/Auto/On/CE-D1 + per-ring masks)...", flush=True)
        mr_base_patch = {
            "camera": "cam_multiring_oblique",
            "t": 4.8,
            "renderMode": "C_instanced_local_shadow",
            "frustumCulling": True,
            "shadingMode": "f3",
            "numSegments": 10,
            "sunPreset": "sun_default",
            "exposure": 1.08,
            "ringStructStrength": strength,
            "ceRingGlobalCoupling": False,
            "diagMode": 0,
        }

        drv.set_state({**mr_base_patch, "ringStructMode": "RingOff"})
        img_mr_off = drv.capture_canvas_rgb(None)
        track_save("stage1_multiring48_off.png", img_mr_off)

        drv.set_state({**mr_base_patch, "ringStructMode": "RingAuto"})
        audit_mr_auto = drv.wait_for_ring_ready(15000)
        img_mr_auto = drv.capture_canvas_rgb(None)
        track_save("stage1_multiring48_auto.png", img_mr_auto)

        drv.set_state({**mr_base_patch, "ringStructMode": "RingOn"})
        audit_mr_on = drv.wait_for_ring_ready(15000)
        img_mr_on = drv.capture_canvas_rgb(None)
        track_save("stage1_multiring48_on.png", img_mr_on)

        drv.set_state({**mr_base_patch, "ringStructMode": "RingAuto", "ceRingGlobalCoupling": True})
        audit_mr_ced1 = drv.wait_for_ring_ready(15000)
        img_mr_ced1 = drv.capture_canvas_rgb(None)
        track_save("stage1_multiring48_ced1_global.png", img_mr_ced1)

        # Reset CE-D1 immediately
        drv.set_state({**mr_base_patch, "ringStructMode": "RingAuto", "ceRingGlobalCoupling": False})

        mask_mr_rgb = drv.capture_diag7_mask(None)
        track_save("stage1_multiring48_mask.png", mask_mr_rgb)
        decoded_mr = decode_diag7_masks(mask_mr_rgb)

        # Per-ring diagMode=6 part masks (ring_0, ring_1, and far rings ring_2..ring_8)
        mask_ring0 = drv.capture_part_mask("ring_0")
        mask_ring1 = drv.capture_part_mask("ring_1")
        mask_far_rings = drv.capture_part_mask("ring_2")
        for r_idx in range(3, 9):
            mask_far_rings = ImageChops.lighter(mask_far_rings, drv.capture_part_mask(f"ring_{r_idx}"))
        # Exclude ring beacons & also compute 1-px eroded interior masks (eliminates 1px MSAA ring_1/ring_2 overlap edge)
        ring_nonbeacon_mask = decoded_mr[0]["ring_all_nonbeacon"]
        m_r0_nb = ImageChops.darker(mask_ring0, ring_nonbeacon_mask)
        m_r1_nb = ImageChops.darker(mask_ring1, ring_nonbeacon_mask)
        m_far_nb = ImageChops.darker(mask_far_rings, ring_nonbeacon_mask)
        min3 = ImageFilter.MinFilter(3)
        m_r0_nb_er = m_r0_nb.filter(min3)
        m_far_nb_er = m_far_nb.filter(min3)

        per_ring_regime_diff = {
            "auto_vs_off": {
                "ring_0_close_w1": compute_masked_simple_diff(img_mr_off, img_mr_auto, m_r0_nb),
                "ring_1_mid_w0257": compute_masked_simple_diff(img_mr_off, img_mr_auto, m_r1_nb),
                "ring_2_to_8_far_w0_full": compute_masked_simple_diff(img_mr_off, img_mr_auto, m_far_nb),
                "ring_2_to_8_far_w0_eroded": compute_masked_simple_diff(img_mr_off, img_mr_auto, m_far_nb_er),
            },
            "on_vs_off": {
                "ring_0": compute_masked_simple_diff(img_mr_off, img_mr_on, m_r0_nb),
                "ring_1": compute_masked_simple_diff(img_mr_off, img_mr_on, m_r1_nb),
                "ring_2_to_8_far_full": compute_masked_simple_diff(img_mr_off, img_mr_on, m_far_nb),
                "ring_2_to_8_far_eroded": compute_masked_simple_diff(img_mr_off, img_mr_on, m_far_nb_er),
            },
            "ced1_vs_auto": {
                "ring_0_full": compute_masked_simple_diff(img_mr_auto, img_mr_ced1, m_r0_nb),
                "ring_0_eroded": compute_masked_simple_diff(img_mr_auto, img_mr_ced1, m_r0_nb_er),
                "ring_1": compute_masked_simple_diff(img_mr_auto, img_mr_ced1, m_r1_nb),
                "ring_2_to_8_far_false_activation_full": compute_masked_simple_diff(img_mr_auto, img_mr_ced1, m_far_nb),
                "ring_2_to_8_far_false_activation_eroded": compute_masked_simple_diff(img_mr_auto, img_mr_ced1, m_far_nb_er),
            },
        }

        diff4x_mr_auto = make_diff4x_image(img_mr_auto, img_mr_off)
        track_save("stage1_diff4x_multiring48_auto_vs_off.png", diff4x_mr_auto)
        diff4x_mr_ced1 = make_diff4x_image(img_mr_ced1, img_mr_auto)
        track_save("stage1_diff4x_multiring48_ced1_vs_auto.png", diff4x_mr_ced1)

        audit_mr_auto_vs_off = run_masked_zone_audit(img_mr_off, img_mr_auto, decoded_mr)
        audit_mr_on_vs_off = run_masked_zone_audit(img_mr_off, img_mr_on, decoded_mr)
        audit_mr_ced1_vs_auto = run_masked_zone_audit(img_mr_auto, img_mr_ced1, decoded_mr)

        multiring_report = {
            "camera": "cam_multiring_oblique",
            "t": 4.8,
            "resolution": "1280x720",
            "auto_activeRingCount": audit_mr_auto["activeRingCount"],
            "on_activeRingCount": audit_mr_on["activeRingCount"],
            "on_uniqueRingTexHandlesAcrossActiveRings": audit_mr_on["uniqueRingTexHandlesAcrossActiveRings"],
            "ced1_activeRingCount": audit_mr_ced1["activeRingCount"],
            "perRingWeights_auto": compact_per_ring_weights(audit_mr_auto["perRingTable"]),
            "perRingWeights_on": compact_per_ring_weights(audit_mr_on["perRingTable"]),
            "perRingWeights_ced1": compact_per_ring_weights(audit_mr_ced1["perRingTable"]),
            "per_ring_regime_pixel_diff": per_ring_regime_diff,
            "masked_audit_auto_vs_off": audit_mr_auto_vs_off,
            "masked_audit_on_vs_off": audit_mr_on_vs_off,
            "masked_audit_ced1_vs_auto": audit_mr_ced1_vs_auto,
        }
        print(
            f"  multiring48 Auto: ring0_mae={per_ring_regime_diff['auto_vs_off']['ring_0_close_w1']['mae']:.3f} "
            f"ring1_mae={per_ring_regime_diff['auto_vs_off']['ring_1_mid_w0257']['mae']:.3f} "
            f"far(2..8)_erMax={per_ring_regime_diff['auto_vs_off']['ring_2_to_8_far_w0_eroded']['max_abs']} "
            f"(fullMax={per_ring_regime_diff['auto_vs_off']['ring_2_to_8_far_w0_full']['max_abs']}) | "
            f"CE-D1 far(2..8)_erMax={per_ring_regime_diff['ced1_vs_auto']['ring_2_to_8_far_false_activation_eroded']['max_abs']}",
            flush=True,
        )

        # 6. 1920x1080 Crisp Inspection Pairs (track t=4.8 & diag t=4.8)
        print("[H4d-Stage1] Capturing 1920x1080 crisp inspection pairs (track t=4.8 & diag t=4.8)...", flush=True)
        drv.resize_only(1920, 1080)

        drv.set_state({**base_track_patch, "t": 4.8, "ringStructMode": "RingOff"})
        img_1080_track_off = drv.capture_canvas_rgb(None)
        track_save("stage1_1080p_track_t48_off.png", img_1080_track_off)

        drv.set_state({**base_track_patch, "t": 4.8, "ringStructMode": "RingAuto"})
        drv.wait_for_ring_ready(15000)
        img_1080_track_auto = drv.capture_canvas_rgb(None)
        track_save("stage1_1080p_track_t48_auto.png", img_1080_track_auto)

        mask_1080_track = drv.capture_diag7_mask(None)
        audit_1080_track = run_masked_zone_audit(
            img_1080_track_off, img_1080_track_auto, decode_diag7_masks(mask_1080_track)
        )

        drv.set_state({**diag_base_patch, "renderMode": "C_instanced_local_shadow", "ringStructMode": "RingOff", "ringStructStrength": strength})
        img_1080_diag_off = drv.capture_canvas_rgb(None)
        track_save("stage1_1080p_diag_t48_off.png", img_1080_diag_off)

        drv.set_state({**diag_base_patch, "renderMode": "C_instanced_local_shadow", "ringStructMode": "RingAuto", "ringStructStrength": strength})
        drv.wait_for_ring_ready(15000)
        img_1080_diag_auto = drv.capture_canvas_rgb(None)
        track_save("stage1_1080p_diag_t48_auto.png", img_1080_diag_auto)

        mask_1080_diag = drv.capture_diag7_mask(None)
        audit_1080_diag = run_masked_zone_audit(
            img_1080_diag_off, img_1080_diag_auto, decode_diag7_masks(mask_1080_diag)
        )

        pairs_1080p_report = {
            "resolution": "1920x1080",
            "track_t48_auto_vs_off": audit_1080_track,
            "diag_t48_auto_vs_off": audit_1080_diag,
        }
        print(
            f"  1080p track_t48: ringMAE={audit_1080_track['summary']['ring_all_mae']:.3f} "
            f"protErMax={audit_1080_track['summary']['protected_eroded_max_abs']} | "
            f"1080p diag_t48: ringMAE={audit_1080_diag['summary']['ring_all_mae']:.3f} "
            f"protErMax={audit_1080_diag['summary']['protected_eroded_max_abs']}",
            flush=True,
        )

        # Build 4x4 Stage 1 Preview Collage
        collage_tiles = [
            ("2x2 Global + RingOff (diag t=4.8)", img_2x2_g_off),
            (f"2x2 Global + RingOn {strength:.2f}x (diag t=4.8)", img_2x2_g_on),
            ("2x2 Local + RingOff (diag t=4.8)", img_2x2_l_off),
            (f"2x2 Local + RingOn {strength:.2f}x (diag t=4.8)", img_2x2_l_on),
            ("Diag t=4.8 Local Soft 0.55x", img_diag_soft055),
            ("Diag t=4.8 |Local On - Off| x4", diff4x_diag48),
            ("Track t=4.8 RingOff (720p)", tracking_imgs_off["t48"]),
            (f"Track t=4.8 RingAuto {strength:.2f}x (720p)", tracking_imgs_auto["t48"]),
            ("Track t=0.5 RingAuto (Lazy 0 B)", tracking_imgs_auto["t05"]),
            ("Track t=2.9 RingAuto (w=0, LocalShad)", tracking_imgs_auto["t29"]),
            ("Track t=4.6 RingAuto (Approach)", tracking_imgs_auto["t46"]),
            ("Track t=5.6 RingAuto (Post-Pass)", tracking_imgs_auto["t56"]),
            ("Track t=9.6 RingAuto (Arrival Stop)", tracking_imgs_auto["t96"]),
            ("MultiRing t=4.8 RingAuto (3 Regimes)", img_mr_auto),
            ("MultiRing t=4.8 CE-D1 Global Fault", img_mr_ced1),
            ("MultiRing |CE-D1 - Auto| x4", diff4x_mr_ced1),
        ]
        collage_path = build_stage1_preview_collage(
            collage_tiles, FRAMES_DIR / "_stage1_preview_2x2_and_track.png"
        )
        saved_frames.append(collage_path)

        drv.check_gl_error("stage1_end")
        dispose_res = drv.dispose_and_verify()
        err_sum = drv.error_summary()
        page.close()
        context.close()

        # Stage 1 Automated Gates
        mr_w_auto = multiring_report["perRingWeights_auto"]
        mr_far_weights_zero = all(mr_w_auto[f"ring_{i}"]["effectiveWeight"] == 0.0 for i in range(2, 9))
        t29_all_zero = all(
            tracking_records["t29"]["perRingWeights"][f"ring_{i}"]["effectiveWeight"] == 0.0
            for i in range(9)
        )

        # Protected interior bleed check across all Auto/On vs Off comparisons
        all_auto_audits = [
            tracking_records[tag]["masked_audit_auto_vs_off"] for _, tag in TRACK_TIMESTAMPS
        ] + [
            audit_2x2_global_on_vs_off,
            audit_2x2_local_on_vs_off,
            audit_2x2_local_soft_vs_off,
            audit_mr_auto_vs_off,
            audit_mr_on_vs_off,
            audit_1080_track,
            audit_1080_diag,
        ]
        max_prot_eroded_abs = max(a["summary"]["protected_eroded_max_abs"] for a in all_auto_audits)
        max_beacon_eroded_abs = max(a["summary"]["beacon_eroded_max_abs"] for a in all_auto_audits)

        stage1_gates = {
            "initial_far_overview_lazy_load_0B": lazy_load_gate_ok,
            "t05_auto_bit_exact_vs_off": tracking_records["t05"]["masked_audit_auto_vs_off"]["full_frame_diff"]["max_rgb_diff"] == 0,
            "t29_decoupled_from_local_shadow_w0": (
                t29_all_zero
                and tracking_records["t29"]["localShadowWeight"] > 0.85
                and tracking_records["t29"]["masked_audit_auto_vs_off"]["full_frame_diff"]["max_rgb_diff"] == 0
            ),
            "t48_track_and_diag_ring_detail_active": (
                tracking_records["t48"]["masked_audit_auto_vs_off"]["summary"]["ring_all_mae"] > 1.0
                and audit_2x2_local_on_vs_off["summary"]["ring_all_mae"] > 2.0
                and diag_auto_vs_on_diff["max_rgb_diff"] == 0
            ),
            "multiring_3_regimes_same_frame": (
                mr_w_auto["ring_0"]["effectiveWeight"] == 1.0
                and 0.15 < mr_w_auto["ring_1"]["effectiveWeight"] < 0.45
                and mr_far_weights_zero
                and per_ring_regime_diff["auto_vs_off"]["ring_0_close_w1"]["mae"] > 1.0
                and per_ring_regime_diff["auto_vs_off"]["ring_1_mid_w0257"]["mae"] > 0.2
                and per_ring_regime_diff["auto_vs_off"]["ring_2_to_8_far_w0_eroded"]["max_abs"] == 0
                and per_ring_regime_diff["ced1_vs_auto"]["ring_2_to_8_far_false_activation_eroded"]["max_abs"] > 0
            ),
            "single_shared_tex_handle_9_rings": (
                audit_mr_on["activeRingCount"] == 9
                and audit_mr_on["uniqueRingTexHandlesAcrossActiveRings"] == 1
            ),
            "zero_protected_zone_interior_bleed": max_prot_eroded_abs == 0 and max_beacon_eroded_abs == 0,
            "zero_extra_mesh_draws_2x2": (
                tel_2x2_g_off["mainDraws"] == tel_2x2_g_on["mainDraws"]
                and tel_2x2_l_off["mainDraws"] == tel_2x2_l_on["mainDraws"]
            ),
            "zero_errors_and_clean_dispose": err_sum["zero_unexpected_errors"] and dispose_res["zeroLeak"],
        }
        stage1_pass = all(stage1_gates.values())
        elapsed_s = round(time.perf_counter() - t0_stage1, 2)

        stage1_report = sanitize_json({
            "schema_version": "1.0.0",
            "experiment_id": "H4D_ELEVATOR_RING_SCALE_INTEGRATION",
            "phase": "stage1",
            "strength": strength,
            "port": port,
            "h4c_dir": h4c_dir,
            "elapsed_s": elapsed_s,
            "stage1_pass": stage1_pass,
            "gates": stage1_gates,
            "environment": env_info,
            "initial_lazy_load_gate": lazy_load_gate,
            "tracking_keyframes_720p": tracking_records,
            "diag48_2x2_matrix_720p": diag48_2x2_report,
            "multiring48_oblique_720p": multiring_report,
            "crisp_1080p_pairs": pairs_1080p_report,
            "protected_audit_aggregates": {
                "max_protected_eroded_max_abs": max_prot_eroded_abs,
                "max_beacon_eroded_max_abs": max_beacon_eroded_abs,
            },
            "dispose": dispose_res,
            "errors": err_sum,
            "saved_frames": saved_frames,
        })

        STAGE1_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        STAGE1_REPORT_PATH.write_text(json.dumps(stage1_report, indent=2) + "\n", encoding="utf-8")

        print(f"\n=== H4d Stage 1 Summary ({elapsed_s:.2f}s, strength={strength}) ===", flush=True)
        for k, v in stage1_gates.items():
            print(f"  [{'PASS' if v else 'FAIL'}] {k}", flush=True)
        print(f"  STAGE 1 OVERALL: {'PASS' if stage1_pass else 'FAIL'} -> {STAGE1_REPORT_PATH}", flush=True)
        return stage1_report, stage1_pass
    finally:
        browser.close()


# =============================================================================
# 4. Stage 2: Regression, Determinism, Fallbacks, CE-D1 & Serial Benchmarks
# =============================================================================


def _run_matched_serial_row(
    drv: H4dPageDriver,
    row_id: str,
    width: int,
    height: int,
    camera: str,
    t_fixed: float,
    advance_time: bool,
    t_range: Optional[Tuple[float, float]],
    rounds: int,
    sample_frames: int,
    warmup_frames: int,
    strength: float,
) -> Dict[str, Any]:
    drv.resize_only(width, height)
    common = {
        "numSegments": 10,
        "renderMode": "C_instanced_local_shadow",
        "frustumCulling": True,
        "shadingMode": "f3",
        "sunPreset": "sun_default",
        "exposure": 1.08,
        "camera": camera,
        "t": t_fixed,
        "ringStructStrength": strength,
        "claddingOverrides": {},
        "ceRingGlobalCoupling": False,
        "simulateProtoHashMismatch": False,
        "simulateMissingRingTex": False,
        "ceShrunkRingBore": False,
        "diagMode": 0,
        "playing": False,
        "_skipRender": True,
    }

    t_start = float(t_range[0]) if (advance_time and t_range is not None) else float(t_fixed)
    t_end = float(t_range[1]) if (advance_time and t_range is not None) else float(t_fixed)

    mode_results: Dict[str, Any] = {}
    for ring_mode in ("RingOff", "RingAuto"):
        drv.set_state({**common, "ringStructMode": ring_mode})
        if ring_mode == "RingAuto":
            drv.ensure_ring_ready(15000)

        res = drv.page.evaluate(
            """([tFixed, advTime, tStart, tEnd, warmup, rounds, nFrames]) => {
                const r = window.__ELEVATOR_H4D__.renderer;
                const gl = r.gl;
                const px = new Uint8Array(4);
                const dur = r.assembly ? r.assembly.trip.duration_s : 10.0;
                const clamp = (v, lo, hi) => (v < lo ? lo : (v > hi ? hi : v));

                const sampleT = (idx, total) => {
                    if (!advTime) return clamp(tFixed, 0.0, dur);
                    const frac = total > 1 ? (idx / (total - 1)) : 0.0;
                    return clamp(tStart + frac * (tEnd - tStart), 0.0, dur);
                };

                // Single warmup pass (exact warmupFrames with 1x1 gl.readPixels barrier)
                for (let i = 0; i < warmup; i++) {
                    r._shadowDirty = true;
                    r._localShadowDirty = true;
                    r.renderFrame(sampleT(i, Math.max(2, warmup)));
                    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
                }

                const allSamples = [];
                const roundMedians = [];
                let mainDrawsSum = 0, gShadSum = 0, lShadSum = 0, trisSum = 0;
                let visInstSum = 0, totInstSum = 0;
                let lastTel = null;

                for (let rep = 0; rep < rounds; rep++) {
                    const repSamples = [];
                    for (let i = 0; i < nFrames; i++) {
                        r._shadowDirty = true;
                        r._localShadowDirty = true;
                        const f0 = performance.now();
                        const tel = r.renderFrame(sampleT(i, nFrames));
                        gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
                        const dt = Number((performance.now() - f0).toFixed(3));
                        repSamples.push(dt);
                        allSamples.push(dt);
                        lastTel = tel;
                        if (tel) {
                            mainDrawsSum += tel.mainDraws;
                            gShadSum += tel.globalShadowDraws;
                            lShadSum += tel.localShadowDraws;
                            trisSum += tel.triangles;
                            visInstSum += tel.visibleInstances;
                            totInstSum += tel.totalInstances;
                        }
                    }
                    const sRep = repSamples.slice().sort((a, b) => a - b);
                    const m = sRep.length >> 1;
                    const med = sRep.length % 2 === 1 ? sRep[m] : Number(((sRep[m - 1] + sRep[m]) * 0.5).toFixed(3));
                    roundMedians.push(med);
                }

                const n = allSamples.length;
                const srt = allSamples.slice().sort((a, b) => a - b);
                const mid = n >> 1;
                const medianMs = n % 2 === 1 ? srt[mid] : Number(((srt[mid - 1] + srt[mid]) * 0.5).toFixed(3));
                const p95Ms = srt[Math.min(n - 1, Math.floor(0.95 * (n - 1)))];
                const meanMs = Number((allSamples.reduce((a, b) => a + b, 0) / Math.max(1, n)).toFixed(3));
                const audit = r.getRingStructAudit();
                const gh = r.getGpuHandleStats();

                return {
                    visibleInstances: Math.round(visInstSum / Math.max(1, n)),
                    totalInstances: Math.round(totInstSum / Math.max(1, n)),
                    mainDraws: lastTel ? lastTel.mainDraws : 0,
                    globalShadowDraws: lastTel ? lastTel.globalShadowDraws : 0,
                    localShadowDraws: lastTel ? lastTel.localShadowDraws : 0,
                    triangles: Math.round(trisSum / Math.max(1, n)),
                    ringTexHandles: gh.ringStructLoaded ? 1 : 0,
                    uniqueRingTexHandlesAcrossActiveRings: audit.uniqueRingTexHandlesAcrossActiveRings,
                    activeRingCount: audit.activeRingCount,
                    medianMs,
                    p95Ms,
                    meanMs,
                    roundMediansMs: roundMedians,
                    samplesMs: allSamples,
                    totalTimedFrames: n,
                    avgMainDraws: Number((mainDrawsSum / Math.max(1, n)).toFixed(2)),
                    avgGlobalShadowDraws: Number((gShadSum / Math.max(1, n)).toFixed(2)),
                    avgLocalShadowDraws: Number((lShadSum / Math.max(1, n)).toFixed(2)),
                    hardware_gpu_fps: null,
                    hardware_gpu_fps_note: "未测",
                };
            }""",
            [t_fixed, advance_time, t_start, t_end, warmup_frames, rounds, sample_frames],
        )
        mode_results[ring_mode] = res

    off_med = mode_results["RingOff"]["medianMs"]
    auto_med = mode_results["RingAuto"]["medianMs"]
    delta_ms = round(auto_med - off_med, 3)
    delta_pct = round(100.0 * delta_ms / max(0.001, off_med), 2)

    return {
        "row_id": row_id,
        "resolution": f"{width}x{height}",
        "camera": camera,
        "t_mode": f"motion_{t_range[0]}_to_{t_range[1]}s" if (advance_time and t_range) else f"fixed_{t_fixed}s",
        "warmupFrames": warmup_frames,
        "rounds": rounds,
        "sampleFramesPerRound": sample_frames,
        "forceShadowRedraw": True,
        "syncMethod": "1x1 gl.readPixels barrier",
        "RingOff": mode_results["RingOff"],
        "RingAuto": mode_results["RingAuto"],
        "delta_auto_vs_off_ms": delta_ms,
        "delta_auto_vs_off_pct": delta_pct,
        "hardware_gpu_fps": None,
        "hardware_gpu_fps_note": "未测",
    }


def run_stage2_checks(
    pw: Playwright,
    h4d_base_url: str,
    h4b_base_url: str,
    strength: float,
    port: int,
    h4c_dir: Optional[str],
) -> Dict[str, Any]:
    t0_checks = time.perf_counter()
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    saved_stage2_frames: List[str] = []
    gates: Dict[str, bool] = {}

    def track_save(fname: str, img: Image.Image) -> str:
        p = save_rgb_png(img, FRAMES_DIR / fname)
        saved_stage2_frames.append(p)
        return p

    fault_map_403 = check_forbidden_fault_map_403(port)

    browser = pw.chromium.launch(headless=True, args=CHROMIUM_ARGS)
    try:
        context = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)

        # ---------------------------------------------------------------------
        # 1. Bit-exact RingOff vs unmodified H4b (diag48 & track48, F3 & F1)
        # ---------------------------------------------------------------------
        print("[H4d-Stage2] (1/9) Bit-exact RingOff vs unmodified H4b (diag48 & track48, F3 & F1)...", flush=True)
        h4b_page = context.new_page()
        h4b_drv = H4bReferenceDriver(h4b_page)
        h4b_url = (
            f"{h4b_base_url}?headless=1&w=1280&h=720&segments=10"
            f"&mode=C_instanced_local_shadow&cull=1&camera=cam_diag_closeup&shading=f3&t=4.8"
        )
        h4b_drv.goto_and_wait_ready(h4b_url)

        h4b_refs: Dict[str, Image.Image] = {}
        parity_cases = [
            ("diag48_f3", "cam_diag_closeup", "f3"),
            ("diag48_f1", "cam_diag_closeup", "f1"),
            ("track48_f3", "cam_scale_tracking_10s", "f3"),
            ("track48_f1", "cam_scale_tracking_10s", "f1"),
        ]
        for cname, cam, sh in parity_cases:
            h4b_drv.set_state({
                "numSegments": 10,
                "renderMode": "C_instanced_local_shadow",
                "frustumCulling": True,
                "camera": cam,
                "shadingMode": sh,
                "sunPreset": "sun_default",
                "t": 4.8,
                "diagMode": 0,
            })
            h4b_refs[cname] = h4b_drv.capture_canvas_rgb()
        h4b_disp = h4b_drv.dispose_and_verify()
        h4b_page.close()

        # Boot main H4d headless page at Far Overview t=0.5s RingAuto to also audit lazy-load delta cleanly
        page = context.new_page()
        drv = H4dPageDriver(page, label="stage2_headless")
        init_url = (
            f"{h4d_base_url}?headless=1&w=1280&h=720"
            f"&cam=cam_scale_tracking_10s&t=0.5&ringMode=RingAuto"
            f"&renderMode=C_instanced_local_shadow&cull=1&shading=f3&segs=10&strength={strength}"
        )
        cold_load_ms = drv.goto_and_wait_ready(init_url)
        env_info = collect_environment_info(drv, cold_load_ms)

        # Record Far Overview 0B lazy-load before approaching close-up
        lazy_far_audit = drv.get_ring_audit()
        lazy_far_reqs = len(drv.ring_tex_requests)

        # Trigger first close approach & verify 322,516 B download / 5,592,405 B VRAM
        drv.set_state({
            "camera": "cam_diag_closeup", "t": 4.8, "ringStructMode": "RingAuto",
            "renderMode": "C_instanced_local_shadow", "frustumCulling": True,
            "shadingMode": "f3", "numSegments": 10, "ringStructStrength": strength,
        })
        lazy_close_audit = drv.wait_for_ring_ready(15000)

        # Compare H4d RingOff (even WITH texture already loaded in VRAM!) against unmodified H4b
        h4b_parity_results: Dict[str, Any] = {}
        for cname, cam, sh in parity_cases:
            drv.set_state({
                "numSegments": 10,
                "renderMode": "C_instanced_local_shadow",
                "frustumCulling": True,
                "camera": cam,
                "shadingMode": sh,
                "sunPreset": "sun_default",
                "t": 4.8,
                "ringStructMode": "RingOff",
                "diagMode": 0,
            })
            img_h4d_off = drv.capture_canvas_rgb(None)
            h4b_parity_results[cname] = compute_image_diff(h4b_refs[cname], img_h4d_off)

        parity_pass = (
            all(r["max_rgb_diff"] == 0 for r in h4b_parity_results.values())
            and h4b_disp["zeroLeak"] is True
        )
        gates["bit_exact_ringoff_vs_h4b"] = parity_pass
        print(
            f"  -> H4b parity max_rgb_diffs={ {k: v['max_rgb_diff'] for k, v in h4b_parity_results.items()} } pass={parity_pass}",
            flush=True,
        )

        # ---------------------------------------------------------------------
        # 2. Forward vs Reverse Scrubbing & Random Camera Jump Determinism
        # ---------------------------------------------------------------------
        print("[H4d-Stage2] (2/9) Forward vs reverse scrubbing & random camera jump determinism...", flush=True)
        scrub_ts = [0.5, 2.9, 3.2, 4.8, 9.6]
        drv.set_state({
            "numSegments": 10,
            "renderMode": "C_instanced_local_shadow",
            "frustumCulling": True,
            "camera": "cam_scale_tracking_10s",
            "shadingMode": "f3",
            "sunPreset": "sun_default",
            "ringStructMode": "RingAuto",
            "ringStructStrength": strength,
            "diagMode": 0,
            "t": 0.5,
            "_skipRender": True,
        })
        drv.ensure_ring_ready(15000)

        fwd_frames: Dict[float, Tuple[Image.Image, List[Dict[str, Any]]]] = {}
        for ts in scrub_ts:
            drv.scrub_to(ts)
            aud = drv.ensure_ring_ready(15000)
            fwd_frames[ts] = (drv.capture_canvas_rgb(None), aud["perRingTable"])

        rev_frames: Dict[float, Tuple[Image.Image, List[Dict[str, Any]]]] = {}
        for ts in reversed(scrub_ts):
            drv.scrub_to(ts)
            aud = drv.ensure_ring_ready(15000)
            rev_frames[ts] = (drv.capture_canvas_rgb(None), aud["perRingTable"])

        scrub_diffs: Dict[str, Any] = {}
        scrub_ok = True
        for ts in scrub_ts:
            d = compute_image_diff(fwd_frames[ts][0], rev_frames[ts][0])
            w_fwd = [r["effectiveWeight"] for r in fwd_frames[ts][1]]
            w_rev = [r["effectiveWeight"] for r in rev_frames[ts][1]]
            w_match = (w_fwd == w_rev)
            scrub_diffs[f"t_{ts:.1f}"] = {
                "max_rgb_diff": d["max_rgb_diff"],
                "weights_identical": w_match,
                "weights": w_fwd,
            }
            if d["max_rgb_diff"] != 0 or not w_match:
                scrub_ok = False

        # Random camera jump: cam_overview_10seg -> cam_diag_closeup -> cam_multiring_oblique -> cam_overview_10seg -> cam_diag_closeup
        jump_seq = [
            "cam_overview_10seg",
            "cam_diag_closeup",
            "cam_multiring_oblique",
            "cam_overview_10seg",
            "cam_diag_closeup",
        ]
        jump_captures: List[Tuple[str, Image.Image, List[float]]] = []
        for cam_id in jump_seq:
            drv.set_state({"camera": cam_id, "t": 4.8, "ringStructMode": "RingAuto"})
            aud = drv.ensure_ring_ready(15000)
            jump_captures.append((
                cam_id,
                drv.capture_canvas_rgb(None),
                [r["effectiveWeight"] for r in aud["perRingTable"]],
            ))
        jump_ov_diff = compute_image_diff(jump_captures[0][1], jump_captures[3][1])
        jump_diag_diff = compute_image_diff(jump_captures[1][1], jump_captures[4][1])
        jump_ok = (
            jump_ov_diff["max_rgb_diff"] == 0
            and jump_diag_diff["max_rgb_diff"] == 0
            and jump_captures[0][2] == jump_captures[3][2]
            and jump_captures[1][2] == jump_captures[4][2]
        )

        determinism_pass = scrub_ok and jump_ok
        gates["scrub_and_camera_jump_determinism"] = determinism_pass
        print(f"  -> scrub_ok={scrub_ok} jump_ok={jump_ok}", flush=True)

        # ---------------------------------------------------------------------
        # 3. Arrival Stop Hold Lock (t = 9.2 s vs 9.6 s vs 10.0 s)
        # ---------------------------------------------------------------------
        print("[H4d-Stage2] (3/9) Arrival stop hold lock (t=9.2 vs 9.6 vs 10.0 in RingAuto & RingOff)...", flush=True)
        hold_report: Dict[str, Any] = {}
        hold_ok = True
        for rm in ("RingAuto", "RingOff"):
            drv.set_state({
                "camera": "cam_scale_tracking_10s",
                "renderMode": "C_instanced_local_shadow",
                "frustumCulling": True,
                "shadingMode": "f3",
                "ringStructMode": rm,
                "ringStructStrength": strength,
                "t": 9.2,
                "_skipRender": True,
            })
            if rm == "RingAuto":
                drv.ensure_ring_ready(15000)
            imgs_h: Dict[str, Image.Image] = {}
            tels_h: Dict[str, Dict[str, Any]] = {}
            for ts in (9.2, 9.6, 10.0):
                tel = drv.scrub_to(ts)
                if rm == "RingAuto":
                    drv.ensure_ring_ready(15000)
                imgs_h[f"{ts:.1f}"] = drv.capture_canvas_rgb(None)
                tels_h[f"{ts:.1f}"] = {
                    "y": tel["y"],
                    "v": tel["v"],
                    "brakeGapM": tel["brakeGapM"],
                    "brakeClamp": tel["brakeClamp"],
                    "phase": tel["phase"],
                }
            d_92_96 = compute_image_diff(imgs_h["9.2"], imgs_h["9.6"])
            d_96_100 = compute_image_diff(imgs_h["9.6"], imgs_h["10.0"])
            mode_ok = (
                d_92_96["max_rgb_diff"] == 0
                and d_96_100["max_rgb_diff"] == 0
                and all(abs(v["y"] - 28.0) < 1e-6 and abs(v["brakeGapM"]) < 1e-6 and v["brakeClamp"] == 1.0 for v in tels_h.values())
            )
            hold_ok = hold_ok and mode_ok
            hold_report[rm] = {
                "telemetry": tels_h,
                "diff_92_vs_96": d_92_96,
                "diff_96_vs_100": d_96_100,
                "pass": mode_ok,
            }
        gates["arrival_stop_hold_lock"] = hold_ok
        print(f"  -> arrival_stop_hold_lock pass={hold_ok}", flush=True)

        # ---------------------------------------------------------------------
        # 4. Relight Stress (sun_relight_stress @ t=4.8 & empty ring @ t=9.6)
        # ---------------------------------------------------------------------
        print("[H4d-Stage2] (4/9) Relight stress (cam_diag_closeup @ t=4.8 & empty ring @ t=9.6)...", flush=True)
        relight_patch = {
            "camera": "cam_diag_closeup",
            "renderMode": "C_instanced_local_shadow",
            "frustumCulling": True,
            "shadingMode": "f3",
            "numSegments": 10,
            "sunPreset": "sun_relight_stress",
            "exposure": 1.08,
            "ringStructStrength": strength,
            "diagMode": 0,
        }
        drv.set_state({**relight_patch, "t": 4.8, "ringStructMode": "RingOff"})
        img_rl48_off = drv.capture_canvas_rgb(None)
        track_save("stage2_diag48_relight_off.png", img_rl48_off)

        drv.set_state({**relight_patch, "t": 4.8, "ringStructMode": "RingAuto"})
        drv.ensure_ring_ready(15000)
        img_rl48_auto = drv.capture_canvas_rgb(None)
        track_save("stage2_diag48_relight_auto.png", img_rl48_auto)
        mask_rl48 = drv.capture_diag7_mask(None)
        audit_rl48 = run_masked_zone_audit(img_rl48_off, img_rl48_auto, decode_diag7_masks(mask_rl48))

        # Empty ring at t=9.6 under sun_relight_stress (climber at y=+28m, far from ring_0 at y=0)
        drv.set_state({**relight_patch, "t": 9.6, "ringStructMode": "RingOff"})
        img_rl96_off = drv.capture_canvas_rgb(None)
        drv.set_state({**relight_patch, "t": 9.6, "ringStructMode": "RingAuto"})
        drv.ensure_ring_ready(15000)
        img_rl96_auto = drv.capture_canvas_rgb(None)
        track_save("stage2_diag96_relight_auto.png", img_rl96_auto)
        mask_rl96 = drv.capture_diag7_mask(None)
        dec_rl96 = decode_diag7_masks(mask_rl96)
        audit_rl96 = run_masked_zone_audit(img_rl96_off, img_rl96_auto, dec_rl96)
        # Confirm dynamic climber shadow actually lifted on ring_0 when climber departed (t=9.6 vs t=4.8)
        empty_vs_occupied_ring_diff = compute_masked_simple_diff(
            img_rl48_auto, img_rl96_auto, dec_rl96[0]["ring_all_nonbeacon"]
        )

        relight_pass = (
            audit_rl48["summary"]["protected_eroded_max_abs"] == 0
            and audit_rl48["summary"]["ring_all_mae"] > 1.5
            and audit_rl96["summary"]["protected_eroded_max_abs"] == 0
            and audit_rl96["protected_zones"]["climber"]["full"]["px_count"] == 0
            and audit_rl96["summary"]["ring_all_mae"] > 1.5
            and empty_vs_occupied_ring_diff["mae"] > 1.0
        )
        gates["relight_stress_and_empty_ring_no_ghost"] = relight_pass
        print(
            f"  -> relight48 protErMax={audit_rl48['summary']['protected_eroded_max_abs']} ringMAE={audit_rl48['summary']['ring_all_mae']:.3f} | "
            f"empty96 climberPx={audit_rl96['protected_zones']['climber']['full']['px_count']} protErMax={audit_rl96['summary']['protected_eroded_max_abs']} "
            f"pass={relight_pass}",
            flush=True,
        )

        # ---------------------------------------------------------------------
        # 5. seg_5 Ochre Cladding Swap & Restore (2 cycles in RingAuto, 10 segs)
        # ---------------------------------------------------------------------
        print("[H4d-Stage2] (5/9) seg_5 ochre cladding swap & restore (2 cycles in RingAuto)...", flush=True)
        drv.set_state({
            "camera": "cam_overview_10seg",
            "t": 0.0,
            "numSegments": 10,
            "renderMode": "C_instanced_local_shadow",
            "frustumCulling": True,
            "shadingMode": "f3",
            "sunPreset": "sun_default",
            "ringStructMode": "RingAuto",
            "ringStructStrength": strength,
            "claddingOverrides": {},
            "diagMode": 0,
        })
        m_ov_base = drv.get_assembly_metrics()
        tel_ov_base = drv.get_last_telemetry()
        base10_handles = m_ov_base["gpuHandles"]["totalHandles"]
        base10_bytes = m_ov_base["gpuHandles"]["totalGpuBytes"]
        base_ring_handle_id = m_ov_base["ringStructAudit"]["ringStructTexHandleId"]
        img_ov_base = drv.capture_canvas_rgb(None)

        mask_seg5 = drv.capture_part_mask("seg_5_cladding")
        mask_seg1 = drv.capture_part_mask("seg_1_cladding")
        mask_seg8 = drv.capture_part_mask("seg_8_cladding")
        mask_ring4 = drv.capture_part_mask("ring_4")
        mask_ring5 = drv.capture_part_mask("ring_5")
        mask_ring4_er = mask_ring4.filter(ImageFilter.MinFilter(3))
        mask_ring5_er = mask_ring5.filter(ImageFilter.MinFilter(3))

        seg5_cycles: List[Dict[str, Any]] = []
        for cyc in (1, 2):
            tel_sw = drv.set_state({"claddingOverrides": {"seg_5": "cladding_ochre_service_v1"}})
            m_sw = drv.get_assembly_metrics()
            img_sw = drv.capture_canvas_rgb(None)

            seg5_d = compute_masked_simple_diff(img_ov_base, img_sw, mask_seg5)
            seg1_d = compute_masked_simple_diff(img_ov_base, img_sw, mask_seg1)
            seg8_d = compute_masked_simple_diff(img_ov_base, img_sw, mask_seg8)
            r4_d = compute_masked_simple_diff(img_ov_base, img_sw, mask_ring4_er)
            r5_d = compute_masked_simple_diff(img_ov_base, img_sw, mask_ring5_er)
            sw_ring_handle = m_sw["ringStructAudit"]["ringStructTexHandleId"]

            drv.set_state({"claddingOverrides": {}})
            m_rest = drv.get_assembly_metrics()
            img_rest = drv.capture_canvas_rgb(None)
            rest_diff = compute_image_diff(img_ov_base, img_rest)
            h_delta = m_rest["gpuHandles"]["totalHandles"] - base10_handles
            b_delta = m_rest["gpuHandles"]["totalGpuBytes"] - base10_bytes

            warm_metric = max(seg5_d["rb_shift"], seg5_d["lit_warm_shift_rb"])
            cyc_ok = (
                m_sw["downloadDeltaBytes"] == 1176552
                and tel_ov_base["mainDraws"] == 20
                and tel_sw["mainDraws"] == 23
                and sw_ring_handle == base_ring_handle_id
                and warm_metric > 35.0
                and seg1_d["max_abs"] == 0
                and seg8_d["max_abs"] == 0
                and r4_d["max_abs"] == 0
                and r5_d["max_abs"] == 0
                and m_rest["releasedPrototypeIds"] == ["cladding_ochre_service_v1"]
                and "cladding_ochre_service_v1" not in m_rest["livePrototypeIds"]
                and h_delta == 0
                and b_delta == 0
                and rest_diff["max_rgb_diff"] == 0
            )
            seg5_cycles.append({
                "cycle": cyc,
                "downloadDeltaBytes": m_sw["downloadDeltaBytes"],
                "mainDraws_before": tel_ov_base["mainDraws"],
                "mainDraws_swapped": tel_sw["mainDraws"],
                "ringTexHandleId_unchanged": sw_ring_handle == base_ring_handle_id,
                "seg5_diff": seg5_d,
                "seg1_diff": seg1_d,
                "seg8_diff": seg8_d,
                "ring4_eroded_diff": r4_d,
                "ring5_eroded_diff": r5_d,
                "releasedPrototypeIds": m_rest["releasedPrototypeIds"],
                "restored_gpuHandles_delta": h_delta,
                "restored_gpuBytes_delta": b_delta,
                "restored_max_rgb_diff": rest_diff["max_rgb_diff"],
                "pass": cyc_ok,
            })

        seg5_pass = all(c["pass"] for c in seg5_cycles)
        gates["seg5_ochre_swap_and_restore_2cycles"] = seg5_pass
        print(f"  -> seg5_ochre_swap 2 cycles pass={seg5_pass}", flush=True)

        # ---------------------------------------------------------------------
        # 6. F1 Shading Verification (cam_diag_closeup @ t=4.8)
        # ---------------------------------------------------------------------
        print("[H4d-Stage2] (6/9) F1 shading verification (cam_diag_closeup @ t=4.8)...", flush=True)
        f1_patch = {
            "camera": "cam_diag_closeup",
            "t": 4.8,
            "numSegments": 10,
            "renderMode": "C_instanced_local_shadow",
            "frustumCulling": True,
            "shadingMode": "f1",
            "sunPreset": "sun_default",
            "exposure": 1.08,
            "ringStructStrength": strength,
            "diagMode": 0,
        }
        drv.set_state({**f1_patch, "ringStructMode": "RingOff"})
        img_f1_off = drv.capture_canvas_rgb(None)
        track_save("stage2_diag48_f1_off.png", img_f1_off)

        drv.set_state({**f1_patch, "ringStructMode": "RingAuto"})
        drv.ensure_ring_ready(15000)
        img_f1_auto = drv.capture_canvas_rgb(None)
        track_save("stage2_diag48_f1_auto.png", img_f1_auto)

        mask_f1 = drv.capture_diag7_mask(None)
        audit_f1 = run_masked_zone_audit(img_f1_off, img_f1_auto, decode_diag7_masks(mask_f1))
        f1_pass = (
            audit_f1["summary"]["protected_eroded_max_abs"] == 0
            and audit_f1["summary"]["beacon_eroded_max_abs"] == 0
            and audit_f1["summary"]["ring_all_mae"] > 1.5
        )
        gates["f1_shading_verification"] = f1_pass
        print(
            f"  -> F1 diag48: ringMAE={audit_f1['summary']['ring_all_mae']:.3f} "
            f"protErMax={audit_f1['summary']['protected_eroded_max_abs']} pass={f1_pass}",
            flush=True,
        )

        # ---------------------------------------------------------------------
        # 7. Reuse, Draw Call, Download & 10->2 / 2->1->10 Cleanup Audit
        # ---------------------------------------------------------------------
        print("[H4d-Stage2] (7/9) Reuse, +0 draws, lazy bytes, 10->2 x2 & 2->1->10 texture release audit...", flush=True)
        draw_audit: Dict[str, Any] = {}
        for cam_name in ("cam_diag_closeup", "cam_multiring_oblique"):
            per_mode = {}
            for rm in ("RingOff", "RingAuto", "RingOn"):
                drv.set_state({
                    "camera": cam_name, "t": 4.8, "numSegments": 10,
                    "renderMode": "C_instanced_local_shadow", "frustumCulling": True,
                    "shadingMode": "f3", "sunPreset": "sun_default", "ringStructMode": rm,
                    "_skipRender": True,
                })
                if rm != "RingOff":
                    drv.ensure_ring_ready(15000)
                tel = drv.render_frame(4.8, force_fresh_shadows=True)
                aud = drv.get_ring_audit()
                per_mode[rm] = {
                    "mainDraws": tel["mainDraws"],
                    "globalShadowDraws": tel["globalShadowDraws"],
                    "localShadowDraws": tel["localShadowDraws"],
                    "triangles": tel["triangles"],
                    "activeRingCount": aud["activeRingCount"],
                    "uniqueRingTexHandlesAcrossActiveRings": aud["uniqueRingTexHandlesAcrossActiveRings"],
                }
            draw_audit[cam_name] = per_mode

        zero_extra_draws = all(
            draw_audit[c]["RingOff"]["mainDraws"] == draw_audit[c]["RingAuto"]["mainDraws"] == draw_audit[c]["RingOn"]["mainDraws"]
            and draw_audit[c]["RingOff"]["globalShadowDraws"] == draw_audit[c]["RingAuto"]["globalShadowDraws"] == draw_audit[c]["RingOn"]["globalShadowDraws"]
            and draw_audit[c]["RingOff"]["localShadowDraws"] == draw_audit[c]["RingAuto"]["localShadowDraws"] == draw_audit[c]["RingOn"]["localShadowDraws"]
            and draw_audit[c]["RingOff"]["triangles"] == draw_audit[c]["RingAuto"]["triangles"] == draw_audit[c]["RingOn"]["triangles"]
            for c in ("cam_diag_closeup", "cam_multiring_oblique")
        )
        shared_handle_9_rings = (
            draw_audit["cam_multiring_oblique"]["RingOn"]["activeRingCount"] == 9
            and draw_audit["cam_multiring_oblique"]["RingOn"]["uniqueRingTexHandlesAcrossActiveRings"] == 1
        )
        lazy_delta_ok = (
            lazy_far_audit["ringStructLoaded"] is False
            and lazy_far_audit["ringStructDownloadBytes"] == 0
            and lazy_far_reqs == 0
            and lazy_close_audit["ringStructLoaded"] is True
            and lazy_close_audit["ringStructDownloadBytes"] == 322516
            and lazy_close_audit["ringStructVramBytes"] == 5592405
        )

        # 10 -> 2 segment shrink x2 cycles (cam_overview_10seg, RingAuto)
        drv.set_state({
            "camera": "cam_overview_10seg", "t": 0.0, "numSegments": 10,
            "renderMode": "C_instanced_local_shadow", "frustumCulling": True,
            "shadingMode": "f3", "sunPreset": "sun_default", "ringStructMode": "RingAuto",
        })
        seg5_proj = drv.project_world_point([5.5, 216.0, 0.0])
        seg5_sx, seg5_sy = float(seg5_proj["sx"]), float(seg5_proj["sy"])
        pre_shrink_10_gh = drv.get_gpu_handles()

        drv.set_state({"numSegments": 2})
        m_2_base = drv.get_assembly_metrics()
        img_2_base = drv.capture_canvas_rgb(None)
        base2_handles = m_2_base["gpuHandles"]["totalHandles"]
        base2_bytes = m_2_base["gpuHandles"]["totalGpuBytes"]

        shrink_10_to_2_cycles: List[Dict[str, Any]] = []
        for cyc in (1, 2):
            drv.set_state({"numSegments": 10})
            m_10 = drv.get_assembly_metrics()
            pick_10 = drv.pick_at_screen(seg5_sx, seg5_sy)
            ring_cnt_10 = len(m_10["ringStructAudit"]["perRingTable"])

            drv.set_state({"numSegments": 2})
            m_2 = drv.get_assembly_metrics()
            pick_2 = drv.pick_at_screen(seg5_sx, seg5_sy)
            ring_cnt_2 = len(m_2["ringStructAudit"]["perRingTable"])
            img_2 = drv.capture_canvas_rgb(None)
            diff_2 = compute_image_diff(img_2_base, img_2)
            hd = m_2["gpuHandles"]["totalHandles"] - base2_handles
            bd = m_2["gpuHandles"]["totalGpuBytes"] - base2_bytes

            cyc_ok = (
                m_10["liveInstances"] == 43
                and ring_cnt_10 == 9
                and pick_10["hit"] is True
                and m_2["liveInstances"] == 19
                and ring_cnt_2 == 1
                and pick_2["hit"] is False
                and hd == 0
                and bd == 0
                and diff_2["max_rgb_diff"] == 0
            )
            shrink_10_to_2_cycles.append({
                "cycle": cyc,
                "10seg_liveInstances": m_10["liveInstances"],
                "10seg_ringCount": ring_cnt_10,
                "10seg_pick_seg5": {"hit": pick_10["hit"], "instanceId": pick_10["instanceId"]},
                "2seg_liveInstances": m_2["liveInstances"],
                "2seg_ringCount": ring_cnt_2,
                "2seg_pick_seg5": {"hit": pick_2["hit"], "instanceId": pick_2["instanceId"]},
                "2seg_gpuHandles_delta": hd,
                "2seg_gpuBytes_delta": bd,
                "2seg_pixel_diff_vs_baseline": diff_2["max_rgb_diff"],
                "pass": cyc_ok,
            })

        # 2 -> 1 segment (0 rings) releases ringStructTexObj cleanly, then restore to 10 segments
        gh_before_1seg = drv.get_gpu_handles()
        drv.set_state({"numSegments": 1, "startY": -28.0, "targetStopY": -12.0, "t": 0.0})
        m_1seg = drv.get_assembly_metrics()
        gh_1seg = m_1seg["gpuHandles"]
        aud_1seg = m_1seg["ringStructAudit"]

        # Restore back to 10 segments and trigger reload on close-up
        drv.set_state({
            "numSegments": 10, "startY": -28.0, "targetStopY": 28.0,
            "camera": "cam_diag_closeup", "t": 4.8, "ringStructMode": "RingAuto",
        })
        aud_restored_10 = drv.wait_for_ring_ready(15000)
        gh_restored_10 = drv.get_gpu_handles()
        m_restored_10 = drv.get_assembly_metrics()

        shrink_2_to_1_ok = (
            gh_before_1seg["ringStructLoaded"] is True
            and len(aud_1seg["perRingTable"]) == 0
            and aud_1seg["ringStructLoaded"] is False
            and aud_1seg["ringStructStatus"] == "released_no_rings"
            and gh_1seg["ringStructLoaded"] is False
            and gh_1seg["ringStructVramBytes"] == 0
            and gh_1seg["textures"] <= gh_before_1seg["textures"] - 1
            and m_restored_10["liveInstances"] == 43
            and len(aud_restored_10["perRingTable"]) == 9
            and aud_restored_10["ringStructLoaded"] is True
            and gh_restored_10["totalHandles"] == pre_shrink_10_gh["totalHandles"]
            and gh_restored_10["totalGpuBytes"] == pre_shrink_10_gh["totalGpuBytes"]
        )
        shrink_2_to_1_report = {
            "before_2seg_textures": gh_before_1seg["textures"],
            "before_2seg_ringStructLoaded": gh_before_1seg["ringStructLoaded"],
            "at_1seg_ringCount": len(aud_1seg["perRingTable"]),
            "at_1seg_ringStructLoaded": aud_1seg["ringStructLoaded"],
            "at_1seg_ringStructStatus": aud_1seg["ringStructStatus"],
            "at_1seg_textures": gh_1seg["textures"],
            "at_1seg_textures_drop": gh_before_1seg["textures"] - gh_1seg["textures"],
            "at_1seg_ringStructVramBytes": gh_1seg["ringStructVramBytes"],
            "restored_10seg_liveInstances": m_restored_10["liveInstances"],
            "restored_10seg_ringCount": len(aud_restored_10["perRingTable"]),
            "restored_10seg_ringStructLoaded": aud_restored_10["ringStructLoaded"],
            "restored_10seg_handles_delta_vs_pre": gh_restored_10["totalHandles"] - pre_shrink_10_gh["totalHandles"],
            "restored_10seg_bytes_delta_vs_pre": gh_restored_10["totalGpuBytes"] - pre_shrink_10_gh["totalGpuBytes"],
            "pass": shrink_2_to_1_ok,
        }

        reuse_cleanup_pass = (
            zero_extra_draws
            and shared_handle_9_rings
            and lazy_delta_ok
            and all(c["pass"] for c in shrink_10_to_2_cycles)
            and shrink_2_to_1_ok
        )
        gates["reuse_draws_lazy_and_segment_cleanup"] = reuse_cleanup_pass
        print(
            f"  -> +0draws={zero_extra_draws} shared9={shared_handle_9_rings} lazy={lazy_delta_ok} "
            f"10->2x2={all(c['pass'] for c in shrink_10_to_2_cycles)} 2->1->10={shrink_2_to_1_ok}",
            flush=True,
        )

        # ---------------------------------------------------------------------
        # 8. Fallback Guards & CE-D1 Counterexample
        # ---------------------------------------------------------------------
        print("[H4d-Stage2] (8/9) Fallback guards (proto SHA, missing 404 tex, shrunk bore) & CE-D1 catch...", flush=True)
        drv.set_state({
            "camera": "cam_diag_closeup", "t": 4.8, "numSegments": 10,
            "renderMode": "C_instanced_local_shadow", "frustumCulling": True,
            "shadingMode": "f3", "sunPreset": "sun_default", "ringStructMode": "RingOff",
            "ringStructStrength": strength, "ceRingGlobalCoupling": False,
            "simulateProtoHashMismatch": False, "simulateMissingRingTex": False,
            "ceShrunkRingBore": False, "diagMode": 0,
        })
        img_diag48_ref_off = drv.capture_canvas_rgb(None)

        # 8a. simulateProtoHashMismatch = true
        drv.set_state({"ringStructMode": "RingAuto", "simulateProtoHashMismatch": True})
        aud_proto_mis = drv.get_ring_audit()
        img_proto_mis = drv.capture_canvas_rgb(None)
        diff_proto_mis = compute_image_diff(img_diag48_ref_off, img_proto_mis)
        drv.set_state({"simulateProtoHashMismatch": False})
        aud_proto_rest = drv.get_ring_audit()
        proto_guard_ok = (
            aud_proto_mis["ringStructStatus"] == "fallback_proto_hash_mismatch"
            and aud_proto_mis["protoHashAudit"]["effectiveMatch"] is False
            and diff_proto_mis["max_rgb_diff"] == 0
            and aud_proto_rest["ringStructStatus"] == "ready"
        )

        # 8b. simulateMissingRingTex = true (intentionally fetches 404 test URL)
        drv.allow_missing_tex_404 = True
        page_errs_before = len(drv.page_errors)
        drv.set_state({"ringStructMode": "RingAuto", "simulateMissingRingTex": True})
        aud_miss = drv.wait_for_ring_ready(15000)
        img_miss = drv.capture_canvas_rgb(None)
        diff_miss = compute_image_diff(img_diag48_ref_off, img_miss)
        page_errs_after = len(drv.page_errors)
        drv.allow_missing_tex_404 = False

        # Recover cleanly from simulateMissingRingTex
        drv.set_state({"simulateMissingRingTex": False, "ringStructMode": "RingAuto"})
        aud_miss_rec = drv.wait_for_ring_ready(15000)
        missing_guard_ok = (
            aud_miss["ringStructStatus"] == "fallback_missing"
            and aud_miss["ringStructLoaded"] is False
            and diff_miss["max_rgb_diff"] == 0
            and page_errs_after == page_errs_before
            and aud_miss_rec["ringStructStatus"] == "ready"
            and aud_miss_rec["ringStructLoaded"] is True
        )

        # 8c. ceShrunkRingBore = true (refuses to apply normal-bore texture to shrunk-bore ring_0; ring_1..8 healthy)
        drv.set_state({
            "camera": "cam_multiring_oblique", "t": 4.8,
            "ringStructMode": "RingOn", "ceShrunkRingBore": True,
        })
        aud_shrunk = drv.ensure_ring_ready(15000)
        w_shrunk = compact_per_ring_weights(aud_shrunk["perRingTable"])
        shrunk_guard_ok = (
            w_shrunk["ring_0"]["isHealthyRing"] is False
            and w_shrunk["ring_0"]["effectiveWeight"] == 0.0
            and all(
                w_shrunk[f"ring_{i}"]["isHealthyRing"] is True and w_shrunk[f"ring_{i}"]["effectiveWeight"] == 1.0
                for i in range(1, 9)
            )
        )
        drv.set_state({"ceShrunkRingBore": False, "_skipRender": True})

        # 8d. CE-D1 counterexample catch on t=2.9s AND cam_multiring_oblique @ t=4.8s
        drv.set_state({
            "camera": "cam_scale_tracking_10s", "t": 2.9,
            "ringStructMode": "RingAuto", "ceRingGlobalCoupling": False,
        })
        aud_t29_ok = drv.ensure_ring_ready(15000)
        tel_t29_ok = drv.get_last_telemetry()

        drv.set_state({"ceRingGlobalCoupling": True})
        aud_t29_ced1 = drv.ensure_ring_ready(15000)

        w_t29_ok = compact_per_ring_weights(aud_t29_ok["perRingTable"])
        w_t29_ced1 = compact_per_ring_weights(aud_t29_ced1["perRingTable"])

        drv.set_state({
            "camera": "cam_multiring_oblique", "t": 4.8,
            "ringStructMode": "RingAuto", "ceRingGlobalCoupling": False,
        })
        aud_mr_ok = drv.ensure_ring_ready(15000)
        img_mr_ok = drv.capture_canvas_rgb(None)

        drv.set_state({"ceRingGlobalCoupling": True})
        aud_mr_ced1 = drv.ensure_ring_ready(15000)
        img_mr_ced1 = drv.capture_canvas_rgb(None)

        drv.set_state({"ceRingGlobalCoupling": False, "_skipRender": True})
        mask_mr_far = drv.capture_part_mask("ring_2")
        for r_idx in range(3, 9):
            mask_mr_far = ImageChops.lighter(mask_mr_far, drv.capture_part_mask(f"ring_{r_idx}"))
        mask_mr_far_er = mask_mr_far.filter(ImageFilter.MinFilter(3))
        mr_far_diff_ced1 = compute_masked_simple_diff(img_mr_ok, img_mr_ced1, mask_mr_far_er)

        w_mr_ok = compact_per_ring_weights(aud_mr_ok["perRingTable"])
        w_mr_ced1 = compact_per_ring_weights(aud_mr_ced1["perRingTable"])

        ced1_caught = (
            tel_t29_ok["localShadowWeight"] > 0.85
            and w_t29_ok["ring_0"]["effectiveWeight"] == 0.0
            and w_t29_ced1["ring_0"]["effectiveWeight"] > 0.85
            and all(w_mr_ok[f"ring_{i}"]["effectiveWeight"] == 0.0 for i in range(2, 9))
            and all(w_mr_ced1[f"ring_{i}"]["effectiveWeight"] == 1.0 for i in range(2, 9))
            and mr_far_diff_ced1["max_abs"] > 0
            and mr_far_diff_ced1["diff_px_gt0"] > 0
        )

        fallbacks_and_ced1_report = {
            "forbidden_fault_map_http_403": fault_map_403,
            "proto_hash_mismatch_guard": {
                "ringStructStatus": aud_proto_mis["ringStructStatus"],
                "effectiveMatch": aud_proto_mis["protoHashAudit"]["effectiveMatch"],
                "max_rgb_diff_vs_RingOff": diff_proto_mis["max_rgb_diff"],
                "recovered_status": aud_proto_rest["ringStructStatus"],
                "pass": proto_guard_ok,
            },
            "missing_ring_tex_404_guard": {
                "ringStructStatus": aud_miss["ringStructStatus"],
                "ringStructLoaded": aud_miss["ringStructLoaded"],
                "max_rgb_diff_vs_RingOff": diff_miss["max_rgb_diff"],
                "uncaught_page_errors_delta": page_errs_after - page_errs_before,
                "recovered_status": aud_miss_rec["ringStructStatus"],
                "pass": missing_guard_ok,
            },
            "shrunk_bore_fault_ring_guard": {
                "ring_0": w_shrunk["ring_0"],
                "ring_1_to_8_all_healthy_w1": all(
                    w_shrunk[f"ring_{i}"]["isHealthyRing"] and w_shrunk[f"ring_{i}"]["effectiveWeight"] == 1.0
                    for i in range(1, 9)
                ),
                "pass": shrunk_guard_ok,
            },
            "ce_d1_global_coupling_counterexample": {
                "t29_localShadowWeight": tel_t29_ok["localShadowWeight"],
                "t29_healthy_ring0_weight": w_t29_ok["ring_0"]["effectiveWeight"],
                "t29_ced1_ring0_weight": w_t29_ced1["ring_0"]["effectiveWeight"],
                "multiring48_healthy_far_weights": [w_mr_ok[f"ring_{i}"]["effectiveWeight"] for i in range(2, 9)],
                "multiring48_ced1_far_weights": [w_mr_ced1[f"ring_{i}"]["effectiveWeight"] for i in range(2, 9)],
                "multiring48_far_ring_pixel_diff_ced1_vs_auto": mr_far_diff_ced1,
                "counterexample_caught": ced1_caught,
                "pass": ced1_caught,
            },
        }
        fallbacks_pass = (
            fault_map_403["blocked_403"]
            and proto_guard_ok
            and missing_guard_ok
            and shrunk_guard_ok
            and ced1_caught
        )
        gates["fallback_guards_and_ce_d1_caught"] = fallbacks_pass
        print(
            f"  -> 403={fault_map_403['blocked_403']} proto={proto_guard_ok} "
            f"miss404={missing_guard_ok} shrunk={shrunk_guard_ok} ced1={ced1_caught}",
            flush=True,
        )

        # Zero-leak dispose on headless page
        drv.check_gl_error("stage2_pre_dispose_headless")
        dispose_headless = drv.dispose_and_verify()
        headless_err = drv.error_summary()
        page.close()

        # Zero-leak dispose + live HUD screenshot on interactive HUD page
        print("[H4d-Stage2] Interactive HUD capture & zero-leak dispose...", flush=True)
        hud_page = context.new_page()
        hud_page.set_viewport_size({"width": 1280, "height": 720})
        hud_drv = H4dPageDriver(hud_page, label="stage2_hud")
        hud_url = (
            f"{h4d_base_url}?cam=cam_multiring_oblique&t=4.8&ringMode=RingAuto"
            f"&renderMode=C_instanced_local_shadow&cull=1&shading=f3&segs=10&strength={strength}"
        )
        hud_load_ms = hud_drv.goto_and_wait_ready(hud_url)
        hud_drv.ensure_ring_ready(15000)
        hud_page.wait_for_timeout(150)
        hud_png_path = FRAMES_DIR / "stage2_ui_hud_h4d.png"
        hud_page.screenshot(path=str(hud_png_path))
        saved_stage2_frames.append(str(hud_png_path))
        hud_drv.check_gl_error("stage2_pre_dispose_hud")
        dispose_hud = hud_drv.dispose_and_verify()
        hud_err = hud_drv.error_summary()
        hud_page.close()
        context.close()

        zero_leak_pass = (
            dispose_headless["before"]["totalHandles"] > 0
            and dispose_headless["totalRemainingHandles"] == 0
            and dispose_headless["activeRafCount"] == 0
            and dispose_headless["zeroLeak"] is True
            and dispose_hud["before"]["totalHandles"] > 0
            and dispose_hud["totalRemainingHandles"] == 0
            and dispose_hud["activeRafCount"] == 0
            and dispose_hud["zeroLeak"] is True
        )
        zero_errors_pass = headless_err["zero_unexpected_errors"] and hud_err["zero_unexpected_errors"]
        gates["zero_leak_dispose_headless_and_hud"] = zero_leak_pass
        gates["zero_unexpected_console_http_gl_errors"] = zero_errors_pass

        checks_elapsed_s = round(time.perf_counter() - t0_checks, 2)
        checks_pass = all(gates.values())
        print(
            f"[H4d-Stage2] Checks (1-8 + HUD dispose) finished in {checks_elapsed_s:.2f}s -> "
            f"{'PASS' if checks_pass else 'FAIL'}",
            flush=True,
        )

        return sanitize_json({
            "checks_elapsed_s": checks_elapsed_s,
            "checks_pass": checks_pass,
            "strength": strength,
            "port": port,
            "h4c_dir": h4c_dir,
            "gates": gates,
            "environment": env_info,
            "bit_exact_ringoff_vs_h4b": {
                "cases": h4b_parity_results,
                "h4b_ref_dispose": h4b_disp,
                "pass": parity_pass,
            },
            "determinism": {
                "forward_vs_reverse_scrub": scrub_diffs,
                "scrub_pass": scrub_ok,
                "random_camera_jump": {
                    "sequence": jump_seq,
                    "overview_revisit_diff": jump_ov_diff,
                    "diag_revisit_diff": jump_diag_diff,
                    "pass": jump_ok,
                },
                "pass": determinism_pass,
            },
            "arrival_stop_hold_lock": {
                **hold_report,
                "pass": hold_ok,
            },
            "relight_stress": {
                "diag48_relight_auto_vs_off": audit_rl48,
                "diag96_empty_ring_relight_auto_vs_off": audit_rl96,
                "empty_vs_occupied_ring_diff": empty_vs_occupied_ring_diff,
                "pass": relight_pass,
            },
            "seg5_ochre_swap_cycles": {
                "cycles": seg5_cycles,
                "pass": seg5_pass,
            },
            "f1_shading_verification": {
                "diag48_f1_auto_vs_off": audit_f1,
                "pass": f1_pass,
            },
            "reuse_draws_download_and_cleanup": {
                "draw_call_invariance": draw_audit,
                "zero_extra_draws": zero_extra_draws,
                "shared_handle_9_rings": shared_handle_9_rings,
                "lazy_load_delta": {
                    "far_loaded": lazy_far_audit["ringStructLoaded"],
                    "far_download_bytes": lazy_far_audit["ringStructDownloadBytes"],
                    "far_ring_tex_http_requests": lazy_far_reqs,
                    "close_loaded": lazy_close_audit["ringStructLoaded"],
                    "close_download_bytes": lazy_close_audit["ringStructDownloadBytes"],
                    "close_vram_bytes": lazy_close_audit["ringStructVramBytes"],
                    "pass": lazy_delta_ok,
                },
                "shrink_10_to_2_cycles": shrink_10_to_2_cycles,
                "shrink_2_to_1_and_restore_10": shrink_2_to_1_report,
                "pass": reuse_cleanup_pass,
            },
            "fallback_guards_and_ce_d1": fallbacks_and_ced1_report,
            "zero_leak_dispose": {
                "headless": dispose_headless,
                "hud": {**dispose_hud, "hud_load_ms": hud_load_ms},
                "pass": zero_leak_pass,
            },
            "errors": {
                "headless": headless_err,
                "hud": hud_err,
                "pass": zero_errors_pass,
            },
            "saved_stage2_frames": saved_stage2_frames,
        })
    finally:
        browser.close()


def run_stage2_bench(
    pw: Playwright,
    h4d_base_url: str,
    strength: float,
) -> Dict[str, Any]:
    """
    Runs Section 9 (5 strict matched serial SwiftShader timing benchmark rows, RingOff vs RingAuto)
    in a clean, dedicated Chromium context with zero competing tasks.
    """
    t0_bench = time.perf_counter()
    print("[H4d-Stage2] (9/9) Strict matched serial timing benchmarks (5 rows, RingOff vs RingAuto)...", flush=True)
    browser = pw.chromium.launch(headless=True, args=CHROMIUM_ARGS)
    try:
        context = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        page = context.new_page()
        drv = H4dPageDriver(page, label="stage2_bench")
        bench_init_url = (
            f"{h4d_base_url}?headless=1&w=1280&h=720"
            f"&cam=cam_diag_closeup&t=4.8&ringMode=RingAuto"
            f"&renderMode=C_instanced_local_shadow&cull=1&shading=f3&segs=10&strength={strength}"
        )
        cold_ms = drv.goto_and_wait_ready(bench_init_url)
        drv.ensure_ring_ready(15000)
        env_info = collect_environment_info(drv, cold_ms)

        bench_specs = [
            ("row1_fixed_t48_track_720p", 1280, 720, "cam_scale_tracking_10s", 4.8, False, None, 2, 5, 2),
            ("row2_fixed_t48_diag_720p", 1280, 720, "cam_diag_closeup", 4.8, False, None, 2, 5, 2),
            ("row3_motion_36_58_track_720p", 1280, 720, "cam_scale_tracking_10s", 4.8, True, (3.6, 5.8), 2, 5, 2),
            ("row4_fixed_far_t05_track_720p", 1280, 720, "cam_scale_tracking_10s", 0.5, False, None, 2, 5, 2),
            ("row5_fixed_t48_track_1080p", 1920, 1080, "cam_scale_tracking_10s", 4.8, False, None, 2, 3, 2),
        ]
        benchmark_rows: List[Dict[str, Any]] = []
        for row_id, bw, bh, bcam, bt, badv, brng, brnds, bsamp, bwarm in bench_specs:
            row = _run_matched_serial_row(
                drv, row_id, bw, bh, bcam, bt, badv, brng, brnds, bsamp, bwarm, strength
            )
            benchmark_rows.append(row)
            print(
                f"  {row_id}: Off={row['RingOff']['medianMs']:.1f}ms Auto={row['RingAuto']['medianMs']:.1f}ms "
                f"(delta={row['delta_auto_vs_off_ms']:+.1f}ms / {row['delta_auto_vs_off_pct']:+.1f}%) "
                f"draws={row['RingOff']['mainDraws']}/{row['RingAuto']['mainDraws']}",
                flush=True,
            )

        bench_draws_match = all(
            r["RingOff"]["mainDraws"] == r["RingAuto"]["mainDraws"]
            and r["RingOff"]["globalShadowDraws"] == r["RingAuto"]["globalShadowDraws"]
            and r["RingOff"]["localShadowDraws"] == r["RingAuto"]["localShadowDraws"]
            and r["RingOff"]["triangles"] == r["RingAuto"]["triangles"]
            for r in benchmark_rows
        )

        drv.check_gl_error("stage2_bench_pre_dispose")
        dispose_bench = drv.dispose_and_verify()
        bench_err = drv.error_summary()
        page.close()
        context.close()

        bench_elapsed_s = round(time.perf_counter() - t0_bench, 2)
        return sanitize_json({
            "bench_elapsed_s": bench_elapsed_s,
            "environment": env_info,
            "backend_class": "software_webgl2_swiftshader_only",
            "hardware_gpu_fps": None,
            "hardware_gpu_fps_note": "未测",
            "rows": benchmark_rows,
            "matched_draws_pass": bench_draws_match,
            "dispose": dispose_bench,
            "errors": bench_err,
        })
    finally:
        browser.close()


def assemble_stage2_report(
    checks_data: Dict[str, Any],
    bench_data: Dict[str, Any],
    strength: float,
    port: int,
    h4c_dir: Optional[str],
    stage1_report: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], bool]:
    s1_merged = stage1_report
    if s1_merged is None and STAGE1_REPORT_PATH.exists():
        try:
            s1_merged = json.loads(STAGE1_REPORT_PATH.read_text(encoding="utf-8"))
        except Exception:
            s1_merged = None

    gates = dict(checks_data["gates"])
    gates["serial_benchmarks_matched_draws"] = bool(bench_data["matched_draws_pass"])
    gates["zero_leak_dispose_headless_and_hud"] = bool(
        gates["zero_leak_dispose_headless_and_hud"] and bench_data["dispose"]["zeroLeak"]
    )
    gates["zero_unexpected_console_http_gl_errors"] = bool(
        gates["zero_unexpected_console_http_gl_errors"] and bench_data["errors"]["zero_unexpected_errors"]
    )

    stage2_pass = all(gates.values())
    overall_pass = stage2_pass and (
        s1_merged["stage1_pass"] if isinstance(s1_merged, dict) and "stage1_pass" in s1_merged else True
    )
    elapsed_s = round(float(checks_data["checks_elapsed_s"]) + float(bench_data["bench_elapsed_s"]), 2)

    eval_report = sanitize_json({
        "schema_version": "1.0.0",
        "experiment_id": "H4D_ELEVATOR_RING_SCALE_INTEGRATION",
        "task_id": "H4d",
        "strength": strength,
        "port": port,
        "h4c_dir": h4c_dir,
        "stage2_elapsed_s": elapsed_s,
        "stage2_checks_elapsed_s": checks_data["checks_elapsed_s"],
        "stage2_bench_elapsed_s": bench_data["bench_elapsed_s"],
        "stage2_pass": stage2_pass,
        "overall_pass": overall_pass,
        "stage2_gates": gates,
        "environment": checks_data["environment"],
        "stage1_summary": {
            "present": s1_merged is not None,
            "stage1_pass": s1_merged.get("stage1_pass") if isinstance(s1_merged, dict) else None,
            "strength": s1_merged.get("strength") if isinstance(s1_merged, dict) else None,
            "gates": s1_merged.get("gates") if isinstance(s1_merged, dict) else None,
            "protected_audit_aggregates": s1_merged.get("protected_audit_aggregates") if isinstance(s1_merged, dict) else None,
            "initial_lazy_load_gate": s1_merged.get("initial_lazy_load_gate") if isinstance(s1_merged, dict) else None,
            "report_path": str(STAGE1_REPORT_PATH) if STAGE1_REPORT_PATH.exists() else None,
        },
        "bit_exact_ringoff_vs_h4b": checks_data["bit_exact_ringoff_vs_h4b"],
        "determinism": checks_data["determinism"],
        "arrival_stop_hold_lock": checks_data["arrival_stop_hold_lock"],
        "relight_stress": checks_data["relight_stress"],
        "seg5_ochre_swap_cycles": checks_data["seg5_ochre_swap_cycles"],
        "f1_shading_verification": checks_data["f1_shading_verification"],
        "reuse_draws_download_and_cleanup": checks_data["reuse_draws_download_and_cleanup"],
        "fallback_guards_and_ce_d1": checks_data["fallback_guards_and_ce_d1"],
        "strict_matched_serial_benchmarks": {
            "backend_class": bench_data["backend_class"],
            "hardware_gpu_fps": None,
            "hardware_gpu_fps_note": "未测",
            "rows": bench_data["rows"],
            "matched_draws_pass": bench_data["matched_draws_pass"],
        },
        "zero_leak_dispose": {
            **checks_data["zero_leak_dispose"],
            "bench": bench_data["dispose"],
            "pass": gates["zero_leak_dispose_headless_and_hud"],
        },
        "errors": {
            **checks_data["errors"],
            "bench": bench_data["errors"],
            "pass": gates["zero_unexpected_console_http_gl_errors"],
        },
        "saved_stage2_frames": checks_data["saved_stage2_frames"],
    })

    EVAL_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVAL_REPORT_PATH.write_text(json.dumps(eval_report, indent=2) + "\n", encoding="utf-8")

    print(f"\n=== H4d Stage 2 Summary ({elapsed_s:.2f}s, strength={strength}) ===", flush=True)
    for k, v in gates.items():
        print(f"  [{'PASS' if v else 'FAIL'}] {k}", flush=True)
    print(f"  STAGE 2 OVERALL: {'PASS' if overall_pass else 'FAIL'} -> {EVAL_REPORT_PATH}", flush=True)
    return eval_report, overall_pass


def run_stage2(
    pw: Playwright,
    h4d_base_url: str,
    h4b_base_url: str,
    strength: float,
    port: int,
    h4c_dir: Optional[str],
    stage1_report: Optional[Dict[str, Any]],
) -> Tuple[Dict[str, Any], bool]:
    checks_data = run_stage2_checks(pw, h4d_base_url, h4b_base_url, strength, port, h4c_dir)
    bench_data = run_stage2_bench(pw, h4d_base_url, strength)
    return assemble_stage2_report(checks_data, bench_data, strength, port, h4c_dir, stage1_report)


# =============================================================================
# 5. CLI Entry Point
# =============================================================================


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Starfire H4d Automated WebGL2 Evaluation, Masked Zone Audit & Serial Benchmark Suite"
    )
    ap.add_argument(
        "--phase",
        choices=("stage1", "stage2", "stage2_checks", "stage2_bench", "all"),
        default="all",
        help="Execution phase: stage1, stage2, stage2_checks, stage2_bench, or all (default: all)",
    )
    ap.add_argument(
        "--port",
        type=int,
        default=8154,
        help="Local HTTP port for exp_elevator_h4d/web/serve.py (default: 8154)",
    )
    ap.add_argument(
        "--h4c-dir",
        default=None,
        help="Optional read-only exp_elevator_h4c path forwarded to serve.py",
    )
    ap.add_argument(
        "--strength",
        type=float,
        default=1.0,
        help="Ring Tier-B structural strength for active captures (default: 1.0)",
    )
    args = ap.parse_args()

    server_proc = start_local_server(args.port, args.h4c_dir)
    h4d_base_url = f"http://127.0.0.1:{args.port}/exp_elevator_h4d/web/index.html"
    h4b_base_url = f"http://127.0.0.1:{args.port}/exp_elevator_h4b/web/index.html"

    try:
        with sync_playwright() as pw:
            s1_report: Optional[Dict[str, Any]] = None
            s1_ok = True
            s2_ok = True

            if args.phase in ("stage1", "all"):
                s1_report, s1_ok = run_stage1(pw, h4d_base_url, args.strength, args.port, args.h4c_dir)

            if args.phase in ("stage2", "all"):
                _, s2_ok = run_stage2(
                    pw, h4d_base_url, h4b_base_url, args.strength, args.port, args.h4c_dir, s1_report
                )
            elif args.phase == "stage2_checks":
                checks_data = run_stage2_checks(
                    pw, h4d_base_url, h4b_base_url, args.strength, args.port, args.h4c_dir
                )
                STAGE2_CHECKS_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
                STAGE2_CHECKS_CACHE_PATH.write_text(
                    json.dumps(checks_data, indent=2) + "\n", encoding="utf-8"
                )
                s2_ok = bool(checks_data["checks_pass"])
            elif args.phase == "stage2_bench":
                if not STAGE2_CHECKS_CACHE_PATH.exists():
                    raise SystemExit(
                        f"Missing {STAGE2_CHECKS_CACHE_PATH}; run --phase stage2_checks first."
                    )
                checks_data = json.loads(STAGE2_CHECKS_CACHE_PATH.read_text(encoding="utf-8"))
                bench_data = run_stage2_bench(pw, h4d_base_url, args.strength)
                _, s2_ok = assemble_stage2_report(
                    checks_data, bench_data, args.strength, args.port, args.h4c_dir, None
                )
                try:
                    STAGE2_CHECKS_CACHE_PATH.unlink()
                except OSError:
                    pass

            ok = s1_ok and s2_ok
            return 0 if ok else 1
    finally:
        if server_proc.poll() is None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server_proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
