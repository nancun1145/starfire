#!/usr/bin/env python3
"""
Starfire Experiment H5b — Automated Headless WebGL2 Evaluation, Multi-Scale Continuity,
Stress-QA & Strict Serial Benchmark Suite.

Pure Python 3.12 + Playwright + Pillow (zero numpy/scipy dependency).
Strictly works inside exp_elevator_h5b/ without modifying any upstream directories.

Supports:
  --phase stage1        : Stage 1 real-time 1280x720 captures across Tier 1/2/3 & Cut 1/2,
                          25-column valid-arc + planet-disk + tower-projection + sun-side +
                          Cut 1/2 atmosphere continuity audit against H5 offline references,
                          True-vs-Display non-inflation check, preview collage
                          /tmp/h5b_stage1_vs_h5_preview.png, and deliverables/h5b_stage1_report.json.
  --phase stage2_checks : Stage 2 progressive 4-step loading & 3-round reuse/leak audit,
                          cold-start Tier 3 direct closeup, mid-crossing round-trip + live clock,
                          post-docking reverse scrub & hold lock, artificial slow-network
                          hold-previous-frame + rapid back-and-forth abort + CE-H5B-1 hijack catch,
                          RingAuto safe fallbacks (proto SHA + 404 missing tex), HUD & H4d fallback
                          link check, and zero-leak dispose across every test page.
  --phase stage2_bench  : Strict matched serial SwiftShader benchmarks (1x1 gl.readPixels barrier,
                          warmupFrames=2, 2 rounds x 5 frames, forceShadowRedraw=true, 1280x720,
                          Hardware GPU FPS = "未测"), merged with stage2_checks + stage1 into
                          deliverables/h5b_eval_report.json.
  --phase stage2        : Runs stage2_checks then stage2_bench and writes deliverables/h5b_eval_report.json.
  --phase all           : Runs stage1 then stage2 (default).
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
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat
from playwright.sync_api import Page, Playwright, sync_playwright

ROOT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[2]
DELIVERABLES_DIR = ROOT_DIR / "deliverables"
FRAMES_DIR = DELIVERABLES_DIR / "frames"
STAGE1_REPORT_PATH = DELIVERABLES_DIR / "h5b_stage1_report.json"
EVAL_REPORT_PATH = DELIVERABLES_DIR / "h5b_eval_report.json"
STAGE2_CHECKS_CACHE_PATH = DELIVERABLES_DIR / "_stage2_checks_cache.json"
STAGE1_PREVIEW_COLLAGE_PATH = Path("/tmp/h5b_stage1_vs_h5_preview.png")
SPEC_PATH = ROOT_DIR / "h5b_orbit_player_spec.json"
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

# Expected progressive loading byte sizes from h5b_orbit_player_spec.json
EXPECTED_STAGE1_BYTES = 141356
EXPECTED_STAGE2_BYTES = 4738477
EXPECTED_STAGE3_BYTES = 3117820
EXPECTED_STAGE4_RING_BYTES = 322516
EXPECTED_TOTAL_ALL_STAGES_BYTES = (
    EXPECTED_STAGE1_BYTES
    + EXPECTED_STAGE2_BYTES
    + EXPECTED_STAGE3_BYTES
    + EXPECTED_STAGE4_RING_BYTES
)

# 25 symmetric horizontal columns spanning x_pct in [5%, 95%]:
#   - 8 left_wing_arc columns in [5.0 .. 38.0%]
#   - 8 central_arc columns flanking tether/tower: 4 in [40.0 .. 47.0%] + 4 in [53.0 .. 60.0%]
#   - 1 center axis column at 50.0% (tether/tower axis, excluded from horizon arc bands)
#   - 8 right_wing_arc columns in [62.0 .. 95.0%]
LEFT_WING_X_PCTS: Tuple[float, ...] = tuple(round(5.0 + i * (33.0 / 7.0), 3) for i in range(8))
CENTRAL_LEFT_X_PCTS: Tuple[float, ...] = tuple(round(40.0 + i * (7.0 / 3.0), 3) for i in range(4))
CENTRAL_RIGHT_X_PCTS: Tuple[float, ...] = tuple(round(53.0 + i * (7.0 / 3.0), 3) for i in range(4))
CENTRAL_ARC_X_PCTS: Tuple[float, ...] = CENTRAL_LEFT_X_PCTS + CENTRAL_RIGHT_X_PCTS
RIGHT_WING_X_PCTS: Tuple[float, ...] = tuple(round(62.0 + i * (33.0 / 7.0), 3) for i in range(8))
ALL_25_X_PCTS: Tuple[float, ...] = (
    LEFT_WING_X_PCTS + CENTRAL_LEFT_X_PCTS + (50.0,) + CENTRAL_RIGHT_X_PCTS + RIGHT_WING_X_PCTS
)

_DIFF4X_LUT: List[int] = [min(255, v * 4) for v in range(256)]


# =============================================================================
# 1. Path Discovery, JSON Sanitization & Pure-Pillow Image Utilities
# =============================================================================


def resolve_h4c_dir(cli_h4c_dir: Optional[str]) -> Optional[Path]:
    if cli_h4c_dir is not None:
        if not cli_h4c_dir.strip():
            return None
        cand = Path(cli_h4c_dir).expanduser().resolve()
        return cand if cand.is_dir() else None
    in_repo = (REPO_ROOT / "exp_elevator_h4c").resolve()
    if in_repo.is_dir():
        return in_repo
    upstream_ref = (REPO_ROOT.parent / "upstream_refs" / "h4c_c73b071" / "exp_elevator_h4c").resolve()
    if upstream_ref.is_dir():
        return upstream_ref
    return None


def resolve_h5_dir(cli_h5_dir: Optional[str]) -> Optional[Path]:
    if cli_h5_dir is not None:
        if not cli_h5_dir.strip():
            return None
        cand = Path(cli_h5_dir).expanduser().resolve()
        return cand if cand.is_dir() else None
    in_repo = (REPO_ROOT / "exp_elevator_h5").resolve()
    if in_repo.is_dir():
        return in_repo
    upstream_ref = (REPO_ROOT.parent / "upstream_refs" / "h5_f2287c4" / "exp_elevator_h5").resolve()
    if upstream_ref.is_dir():
        return upstream_ref
    return None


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
        "diff_px_gt10": int(sum(hist[11:])),
        "diff_px_gt20": int(sum(hist[21:])),
    }


def image_mean_luma(img: Image.Image) -> float:
    return float(ImageStat.Stat(img.convert("L")).mean[0])


def percentile_list(vals: Sequence[float], pct: float) -> float:
    if not vals:
        return 0.0
    srt = sorted(vals)
    if len(srt) == 1:
        return float(srt[0])
    pos = (pct / 100.0) * (len(srt) - 1)
    lo = int(math.floor(pos))
    hi = min(len(srt) - 1, lo + 1)
    frac = pos - lo
    return float(srt[lo] * (1.0 - frac) + srt[hi] * frac)


def rgb_luma(r: float, g: float, b: float) -> float:
    return 0.299 * r + 0.587 * g + 0.114 * b


# =============================================================================
# 2. Multi-Column Valid-Arc, Planet Disk, Tower Projection & Sun-Side Auditors
# =============================================================================


def _strip_avg_rgb(px: Any, w: int, x: int, y: int, half_w: int = 2) -> Tuple[float, float, float]:
    rs = 0.0
    gs = 0.0
    bs = 0.0
    cnt = 0
    x0 = max(0, x - half_w)
    x1 = min(w - 1, x + half_w)
    for xx in range(x0, x1 + 1):
        r, g, b = px[xx, y]
        rs += r
        gs += g
        bs += b
        cnt += 1
    inv = 1.0 / max(1, cnt)
    return (rs * inv, gs * inv, bs * inv)


def _detect_blue_limb_in_column(
    px: Any, w: int, h: int, x_px: int, y_start_frac: float = 0.20
) -> Optional[Tuple[int, Tuple[float, float, float], float]]:
    """
    Star-proof vertical scan for the blue atmospheric planet limb along column `x_px`.
    Requires both blue-atmospheric chromaticity and vertical persistence below the edge
    so isolated 1-3 px stars in deep space are cleanly rejected.
    Returns `(y_edge_px, peak_blue_edge_rgb, peak_blue_edge_luma)` or `None` if absent.
    """
    y0 = int(h * y_start_frac)
    rows = [_strip_avg_rgb(px, w, x_px, y, 2) for y in range(y0, h)]
    n = len(rows)

    def is_blue_atmo(rgb: Tuple[float, float, float]) -> bool:
        r, g, b = rgb
        lum = rgb_luma(r, g, b)
        return (b > 50.0) and (lum > 34.0) and ((b - r) > 15.0) and (b > g)

    def is_nonspace(rgb: Tuple[float, float, float]) -> bool:
        r, g, b = rgb
        lum = rgb_luma(r, g, b)
        return (lum > 18.0) or (b > 28.0)

    for i in range(n):
        if not is_blue_atmo(rows[i]):
            continue
        win = rows[i : min(n, i + 12)]
        if len(win) < 3:
            if not all(is_nonspace(c) for c in win):
                continue
        else:
            pers_short = sum(1 for c in win[:4] if is_nonspace(c))
            pers_long = sum(1 for c in win if is_nonspace(c))
            if pers_short < 3 or pers_long < int(math.ceil(0.75 * len(win))):
                continue

        y_hit = y0 + i
        band = rows[i : min(n, i + 8)]
        peak_rgb = max(band, key=lambda c: c[2])
        peak_lum = rgb_luma(peak_rgb[0], peak_rgb[1], peak_rgb[2])
        return y_hit, peak_rgb, peak_lum

    return None


def _summarize_arc_band(
    col_records: Sequence[Dict[str, Any]], total_expected: int
) -> Dict[str, Any]:
    valid = [c for c in col_records if c["y_edge_px"] is not None]
    missing_cnt = total_expected - len(valid)
    if not valid:
        return {
            "total_columns": total_expected,
            "valid_columns": 0,
            "missing_columns": missing_cnt,
            "status": "unknown",
            "y_median_px": None,
            "y_min_px": None,
            "y_max_px": None,
            "blue_edge_rgb": None,
            "blue_edge_luma": None,
        }

    ys = [float(c["y_edge_px"]) for c in valid]
    rs = [float(c["blue_edge_rgb"][0]) for c in valid]
    gs = [float(c["blue_edge_rgb"][1]) for c in valid]
    bs = [float(c["blue_edge_rgb"][2]) for c in valid]
    lums = [float(c["blue_edge_luma"]) for c in valid]
    return {
        "total_columns": total_expected,
        "valid_columns": len(valid),
        "missing_columns": missing_cnt,
        "status": "measured",
        "y_median_px": round(float(statistics.median(ys)), 2),
        "y_min_px": int(min(ys)),
        "y_max_px": int(max(ys)),
        "blue_edge_rgb": [
            round(float(statistics.median(rs)), 2),
            round(float(statistics.median(gs)), 2),
            round(float(statistics.median(bs)), 2),
        ],
        "blue_edge_luma": round(float(statistics.median(lums)), 2),
    }


def measure_multi_column_arc(img: Image.Image) -> Dict[str, Any]:
    """
    Samples 25 horizontal columns (x_pct in [5%, 95%]), cleanly separating:
      - central_arc:    x in [40..47%, 53..60%] (flanking central tether/tower)
      - left_wing_arc:  x in [5..38%]
      - right_wing_arc: x in [62..95%]
    Marks missing/out-of-frame columns explicitly as null / "unknown".
    Never hardcodes any single reference pixel height!
    """
    w, h = img.size
    px = img.load()

    per_col: List[Dict[str, Any]] = []
    band_buckets: Dict[str, List[Dict[str, Any]]] = {
        "left_wing_arc": [],
        "central_arc": [],
        "right_wing_arc": [],
    }

    for xp in ALL_25_X_PCTS:
        x_px = int(round((xp / 100.0) * (w - 1)))
        if xp <= 38.001:
            band = "left_wing_arc"
        elif xp >= 61.999:
            band = "right_wing_arc"
        elif abs(xp - 50.0) < 0.01:
            band = "center_axis_excluded"
        else:
            band = "central_arc"

        if band == "center_axis_excluded":
            rec = {
                "x_pct": xp,
                "x_px": x_px,
                "band": band,
                "status": "excluded_central_tether_axis",
                "y_edge_px": None,
                "blue_edge_rgb": None,
                "blue_edge_luma": None,
            }
            per_col.append(rec)
            continue

        det = _detect_blue_limb_in_column(px, w, h, x_px)
        if det is None:
            rec = {
                "x_pct": xp,
                "x_px": x_px,
                "band": band,
                "status": "unknown",
                "y_edge_px": None,
                "blue_edge_rgb": None,
                "blue_edge_luma": None,
            }
        else:
            y_hit, peak_rgb, peak_lum = det
            rec = {
                "x_pct": xp,
                "x_px": x_px,
                "band": band,
                "status": "measured",
                "y_edge_px": int(y_hit),
                "blue_edge_rgb": [round(peak_rgb[0], 2), round(peak_rgb[1], 2), round(peak_rgb[2], 2)],
                "blue_edge_luma": round(peak_lum, 2),
            }
        per_col.append(rec)
        band_buckets[band].append(rec)

    left_sum = _summarize_arc_band(band_buckets["left_wing_arc"], len(LEFT_WING_X_PCTS))
    central_sum = _summarize_arc_band(band_buckets["central_arc"], len(CENTRAL_ARC_X_PCTS))
    right_sum = _summarize_arc_band(band_buckets["right_wing_arc"], len(RIGHT_WING_X_PCTS))

    if (
        central_sum["y_median_px"] is None
        or left_sum["y_median_px"] is None
        or right_sum["y_median_px"] is None
    ):
        convex_downward: Any = "unknown_wing_out_of_frame"
    else:
        c_y = float(central_sum["y_median_px"])
        l_y = float(left_sum["y_median_px"])
        r_y = float(right_sum["y_median_px"])
        convex_downward = bool((l_y > c_y + 5.0) and (r_y > c_y + 5.0))

    return {
        "sampled_column_count": len(ALL_25_X_PCTS),
        "central_arc": central_sum,
        "left_wing_arc": left_sum,
        "right_wing_arc": right_sum,
        "convex_downward": convex_downward,
        "per_column": per_col,
    }


def measure_planet_disk_scan(img: Image.Image) -> Dict[str, Any]:
    """
    Scans the actual planet disk bounding box (x_disk_left, x_disk_right, y_disk_top, y_disk_bot)
    for Tier 1 Global frames so even when far wings are empty black space, we measure
    the valid globe arc and left-vs-right sunlit brightness cleanly.
    """
    w, h = img.size
    raw = img.tobytes()

    # Step-2 scan requiring local horizontal density (>= 6 non-space pixels in an 11-px run)
    # so isolated stars and the 2-px vertical tether line are excluded cleanly.
    row_stride = w * 3
    x_min = w
    x_max = -1
    y_min = h
    y_max = -1
    disk_px_count = 0

    for y in range(int(h * 0.35), h, 2):
        row_off = y * row_stride
        run_len = 0
        run_start = 0
        for x in range(w):
            o = row_off + x * 3
            r = raw[o]
            g = raw[o + 1]
            b = raw[o + 2]
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            is_planet = (lum > 20.0) or (b > 34.0)
            if is_planet:
                if run_len == 0:
                    run_start = x
                run_len += 1
            else:
                if run_len >= 18:
                    if run_start < x_min:
                        x_min = run_start
                    if (x - 1) > x_max:
                        x_max = x - 1
                    if y < y_min:
                        y_min = y
                    if y > y_max:
                        y_max = y
                    disk_px_count += run_len
                run_len = 0
        if run_len >= 18:
            if run_start < x_min:
                x_min = run_start
            if (w - 1) > x_max:
                x_max = w - 1
            if y < y_min:
                y_min = y
            if y > y_max:
                y_max = y
            disk_px_count += run_len

    if x_max < x_min or y_max < y_min:
        return {
            "detected": False,
            "x_disk_left": None,
            "x_disk_right": None,
            "y_disk_top": None,
            "y_disk_bot": None,
            "disk_width_px": 0,
            "disk_height_px": 0,
            "disk_center_x_px": None,
            "disk_interior_arc": None,
            "planet_sun_side": {
                "left_mean_luma": None,
                "right_mean_luma": None,
                "right_minus_left": None,
                "sunlit_side": "unknown",
            },
        }

    disk_w = x_max - x_min + 1
    disk_h = y_max - y_min + 1
    disk_cx = 0.5 * (x_min + x_max)

    # Measure valid upper-limb arc strictly inside the detected disk horizontal span
    px = img.load()
    sample_fracs = [0.12, 0.22, 0.35, 0.44, 0.56, 0.65, 0.78, 0.88]
    arc_pts: List[Dict[str, Any]] = []
    for f in sample_fracs:
        sx = int(round(x_min + f * (disk_w - 1)))
        det = _detect_blue_limb_in_column(px, w, h, sx, y_start_frac=max(0.20, (y_min - 25) / float(h)))
        arc_pts.append({
            "disk_x_frac": f,
            "x_px": sx,
            "y_edge_px": det[0] if det else None,
            "blue_edge_luma": round(det[2], 2) if det else None,
        })

    left_pts = [p["y_edge_px"] for p in arc_pts if p["disk_x_frac"] <= 0.25 and p["y_edge_px"] is not None]
    mid_pts = [p["y_edge_px"] for p in arc_pts if 0.34 <= p["disk_x_frac"] <= 0.66 and p["y_edge_px"] is not None]
    right_pts = [p["y_edge_px"] for p in arc_pts if p["disk_x_frac"] >= 0.75 and p["y_edge_px"] is not None]

    y_l = round(float(statistics.median(left_pts)), 2) if left_pts else None
    y_c = round(float(statistics.median(mid_pts)), 2) if mid_pts else None
    y_r = round(float(statistics.median(right_pts)), 2) if right_pts else None
    if y_l is not None and y_c is not None and y_r is not None:
        disk_convex: Any = bool((y_l > y_c + 4.0) and (y_r > y_c + 4.0))
    else:
        disk_convex = "unknown"

    # Measure left vs right hemisphere sunlit brightness strictly within the planet disk bbox
    xm = int(round(disk_cx))
    y_lo = min(h - 1, y_min + max(4, int(disk_h * 0.08)))
    y_hi = min(h, y_max - max(2, int(disk_h * 0.05)))
    if y_hi <= y_lo:
        y_lo, y_hi = y_min, y_max + 1

    l_sum = 0.0
    l_cnt = 0
    r_sum = 0.0
    r_cnt = 0
    for y in range(y_lo, y_hi):
        row_off = y * row_stride
        for x in range(x_min, x_max + 1):
            if abs(x - xm) <= 2:
                continue
            o = row_off + x * 3
            lum = 0.299 * raw[o] + 0.587 * raw[o + 1] + 0.114 * raw[o + 2]
            if x < xm:
                l_sum += lum
                l_cnt += 1
            else:
                r_sum += lum
                r_cnt += 1

    l_mean = l_sum / max(1, l_cnt)
    r_mean = r_sum / max(1, r_cnt)
    diff_rl = r_mean - l_mean
    sunlit_side = "RIGHT (+X)" if diff_rl > 5.0 else ("LEFT (-X)" if diff_rl < -5.0 else "BALANCED")

    return {
        "detected": True,
        "x_disk_left": int(x_min),
        "x_disk_right": int(x_max),
        "y_disk_top": int(y_min),
        "y_disk_bot": int(y_max),
        "disk_width_px": int(disk_w),
        "disk_height_px": int(disk_h),
        "disk_center_x_px": round(disk_cx, 2),
        "disk_interior_arc": {
            "left_y_px": y_l,
            "center_apex_y_px": y_c,
            "right_y_px": y_r,
            "convex_downward": disk_convex,
            "samples": arc_pts,
        },
        "planet_sun_side": {
            "left_mean_luma": round(l_mean, 2),
            "right_mean_luma": round(r_mean, 2),
            "right_minus_left": round(diff_rl, 2),
            "sunlit_side": sunlit_side,
        },
    }


def measure_tower_projection(img: Image.Image) -> Dict[str, Any]:
    """
    Measures the central vertical 10-segment tower silhouette & tether axis identically on
    both offline H5 references and live WebGL2 H5b Tier 2 / Tier 3 frames:
      - y_top_px, y_bot_px, height_px, center_x_px, tether_vertical_tilt_deg
      - tower_left_p92_luma, tower_right_p92_luma, right_minus_left, sunlit_side
    """
    w, h = img.size
    px = img.load()
    xc = w // 2
    bg_off = min(90, max(50, w // 14))
    half_scan = 42

    row_info: List[Tuple[int, int, int, Optional[float]]] = []
    tether_pts: List[Tuple[int, float]] = []

    for y in range(h):
        bg_l = px[max(0, xc - bg_off), y]
        bg_r = px[min(w - 1, xc + bg_off), y]
        bg_lum = 0.5 * (rgb_luma(*bg_l) + rgb_luma(*bg_r))
        bg_bmr = 0.5 * ((bg_l[2] - bg_l[0]) + (bg_r[2] - bg_r[0]))

        fg_xs: List[int] = []
        for x in range(max(0, xc - half_scan), min(w, xc + half_scan + 1)):
            r, g, b = px[x, y]
            lum = rgb_luma(r, g, b)
            diff_lum = lum - bg_lum
            if bg_lum < 30.0:
                is_fg = diff_lum > 22.0
            else:
                is_fg = (diff_lum > 35.0) or (((b - r) < (bg_bmr - 18.0)) and lum > 30.0)
            if is_fg:
                fg_xs.append(x)

        if fg_xs:
            span = fg_xs[-1] - fg_xs[0] + 1
            ctr = 0.5 * (fg_xs[0] + fg_xs[-1])
            row_info.append((y, span, len(fg_xs), ctr))
            # Track thin tether/axis points in deep-space sky strip too
            if bg_lum < 30.0 and 1 <= span <= 8 and abs(ctr - xc) <= 12.0:
                tether_pts.append((y, ctr))
        else:
            row_info.append((y, 0, 0, None))

    # Tower body rows (distinctly wider than bare 1-2 px tether ribbon)
    tower_rows = [r for r in row_info if r[1] >= 7 and r[2] >= 4]
    clusters: List[List[Tuple[int, int, int, Optional[float]]]] = []
    cur: List[Tuple[int, int, int, Optional[float]]] = []
    for r in tower_rows:
        if not cur or (r[0] - cur[-1][0]) <= 14:
            cur.append(r)
        else:
            clusters.append(cur)
            cur = [r]
    if cur:
        clusters.append(cur)

    best = max(clusters, key=lambda c: c[-1][0] - c[0][0]) if clusters else []
    if not best:
        return {
            "detected": False,
            "y_top_px": None,
            "y_bot_px": None,
            "height_px": None,
            "center_x_px": None,
            "tether_vertical_tilt_deg": None,
            "tower_left_p92_luma": None,
            "tower_right_p92_luma": None,
            "right_minus_left": None,
            "sunlit_side": "unknown",
        }

    y_top = int(best[0][0])
    y_bot = int(best[-1][0])
    height_px = y_bot - y_top + 1

    # Linear regression over tower center points (+ space tether axis if present) for tilt & axis X
    axis_pts: List[Tuple[float, float]] = [(float(r[0]), float(r[3])) for r in best if r[3] is not None]
    for ty, tx in tether_pts:
        if ty < y_top - 4:
            axis_pts.append((float(ty), float(tx)))

    ys = [p[0] for p in axis_pts]
    xs = [p[1] for p in axis_pts]
    ym = sum(ys) / len(ys)
    xm = sum(xs) / len(xs)
    syy = sum((y - ym) ** 2 for y in ys)
    sxy = sum((x - xm) * (y - ym) for x, y in zip(xs, ys))
    dx_dy = sxy / syy if syy > 1e-6 else 0.0
    tilt_deg = math.degrees(math.atan(dx_dy))

    # Measure tower left (-X) vs right (+X) p92 luma strictly within [y_top, y_bot]
    cx_int = int(round(xm))
    half_flank = 26 if height_px >= 320 else 22
    # Use core vertical 80% of detected tower to avoid edge contamination at tips
    y0_sun = min(y_bot, y_top + int(height_px * 0.08))
    y1_sun = max(y0_sun + 1, y_bot - int(height_px * 0.08))
    # Cap sun-side scan above planet horizon glow if tower extends onto bright planet?
    # Actually H5 scanned full tower range [0.18..0.78]; restricting strictly to [y0_sun, y1_sun]
    # matches the exact tower vertical span dynamically without hardcoding!
    left_lums: List[float] = []
    right_lums: List[float] = []
    for y in range(y0_sun, y1_sun):
        for x in range(max(0, cx_int - half_flank), max(0, cx_int - 1)):
            left_lums.append(rgb_luma(*px[x, y]))
        for x in range(min(w, cx_int + 1), min(w, cx_int + half_flank)):
            right_lums.append(rgb_luma(*px[x, y]))

    l_p92 = percentile_list(left_lums, 92.0)
    r_p92 = percentile_list(right_lums, 92.0)
    rl_diff = r_p92 - l_p92
    sunlit_side = "RIGHT (+X)" if rl_diff > 8.0 else ("LEFT (-X)" if rl_diff < -8.0 else "BALANCED")

    return {
        "detected": True,
        "y_top_px": y_top,
        "y_bot_px": y_bot,
        "height_px": int(height_px),
        "center_x_px": round(xm, 2),
        "tether_vertical_tilt_deg": round(tilt_deg, 3),
        "tower_left_p92_luma": round(l_p92, 2),
        "tower_right_p92_luma": round(r_p92, 2),
        "right_minus_left": round(rl_diff, 2),
        "sunlit_side": sunlit_side,
    }


def measure_tether_axis_x_tier1(img_display: Image.Image, img_true: Optional[Image.Image] = None) -> Optional[float]:
    """
    Measures vertical tether axis X in Tier 1 sky strip (above planet disk) for Cut 1 axis continuity.
    """
    w, h = img_display.size
    xc = w // 2
    px_d = img_display.load()
    px_t = img_true.load() if img_true is not None else None
    xs: List[float] = []
    for y in range(int(h * 0.12), int(h * 0.55)):
        best_x = None
        best_val = 0.0
        for x in range(max(0, xc - 24), min(w, xc + 25)):
            if px_t is not None:
                c1 = px_d[x, y]
                c2 = px_t[x, y]
                v = float(max(abs(c1[0] - c2[0]), abs(c1[1] - c2[1]), abs(c1[2] - c2[2])))
            else:
                r, g, b = px_d[x, y]
                v = rgb_luma(r, g, b)
            if v > best_val:
                best_val = v
                best_x = x
        if best_x is not None and best_val > 20.0:
            xs.append(float(best_x))
    if not xs:
        return None
    return round(float(statistics.median(xs)), 2)


def measure_true_vs_display_diff(
    img_display: Image.Image, img_true: Image.Image, tier: str
) -> Dict[str, Any]:
    """
    Verifies Display-Enhanced vs True Geometric difference is strictly confined to the
    optical tether / pinpoint glints and NEVER inflates the 480 m tower.
    """
    w, h = img_display.size
    xc = w // 2
    base_diff = compute_image_diff(img_display, img_true)
    diff = ImageChops.difference(img_display, img_true)
    px = diff.load()

    changed_gt10 = 0
    changed_gt20 = 0
    max_dx_gt15 = 0
    changed_outside_tether_glint = 0
    row_widths: List[int] = []
    xs_gt15: List[int] = []
    ys_gt15: List[int] = []

    for y in range(h):
        row_cnt = 0
        for x in range(w):
            r, g, b = px[x, y]
            m = max(r, g, b)
            if m > 10:
                changed_gt10 += 1
            if m > 15:
                dx = abs(x - xc)
                if dx > max_dx_gt15:
                    max_dx_gt15 = dx
                xs_gt15.append(x)
                ys_gt15.append(y)
                if tier == "tier2_approach" and dx > 12:
                    changed_outside_tether_glint += 1
                elif tier == "tier1_global" and dx > 28:
                    changed_outside_tether_glint += 1
            if m > 20:
                changed_gt20 += 1
                if abs(x - xc) <= 18 and int(h * 0.18) <= y <= int(h * 0.62):
                    row_cnt += 1
        if int(h * 0.18) <= y <= int(h * 0.62):
            row_widths.append(row_cnt)

    mean_band_w = (sum(row_widths) / len(row_widths)) if row_widths else 0.0
    bbox_w = (max(xs_gt15) - min(xs_gt15) + 1) if xs_gt15 else 0
    bbox_h = (max(ys_gt15) - min(ys_gt15) + 1) if ys_gt15 else 0

    if tier == "tier1_global":
        # Optical tether line (~2-6 px wide) + 3 pinpoint glints (GEO diffraction spike <= 28 px half-width)
        no_inflation = (
            changed_gt10 > 200
            and changed_gt10 < 16000
            and mean_band_w <= 7.0
            and changed_outside_tether_glint == 0
        )
    else:
        # Tier 2 at 1800 m: ONLY tether_core XZ width scaled (within |x - cx| <= 12 px);
        # zero changes on outer rings / cladding flanks (|x - cx| > 12 px) -> 480 m tower NEVER inflated!
        no_inflation = (
            changed_gt10 > 100
            and changed_gt10 < 12000
            and max_dx_gt15 <= 12
            and changed_outside_tether_glint == 0
        )

    return {
        "tier": tier,
        **base_diff,
        "changed_px_gt10": changed_gt10,
        "changed_px_gt20": changed_gt20,
        "diff_bbox_w_px": bbox_w,
        "diff_bbox_h_px": bbox_h,
        "max_dx_from_center_gt15_px": max_dx_gt15,
        "tether_band_mean_width_px": round(mean_band_w, 2),
        "changed_px_outside_tether_glint_band": changed_outside_tether_glint,
        "no_tower_inflation_verified": no_inflation,
    }


def measure_frame_full(img: Image.Image, kind: str) -> Dict[str, Any]:
    """
    Runs the unified Stage 1 measurement suite on a single 1280x720 frame.
    `kind`: "tier1" | "tier2_or_tier3"
    """
    out: Dict[str, Any] = {
        "resolution": [img.width, img.height],
        "mean_luma": round(image_mean_luma(img), 2),
        "multi_column_arc": measure_multi_column_arc(img),
    }
    if kind == "tier1":
        out["planet_disk_scan"] = measure_planet_disk_scan(img)
        out["tether_axis_x_px"] = measure_tether_axis_x_tier1(img)
    else:
        out["tower_projection"] = measure_tower_projection(img)
    return out


def compute_cut_continuity(
    before_meas: Dict[str, Any],
    after_meas: Dict[str, Any],
    cut_label: str,
    before_is_tier1: bool = False,
) -> Dict[str, Any]:
    b_arc = before_meas["multi_column_arc"]["central_arc"]
    a_arc = after_meas["multi_column_arc"]["central_arc"]

    by = b_arc["y_median_px"]
    ay = a_arc["y_median_px"]
    apex_delta = round(abs(ay - by), 2) if (by is not None and ay is not None) else None

    b_rgb = b_arc["blue_edge_rgb"]
    a_rgb = a_arc["blue_edge_rgb"]
    rgb_delta = (
        [round(a_rgb[i] - b_rgb[i], 2) for i in range(3)]
        if (b_rgb is not None and a_rgb is not None)
        else None
    )
    b_lum = b_arc["blue_edge_luma"]
    a_lum = a_arc["blue_edge_luma"]
    lum_delta = round(a_lum - b_lum, 2) if (b_lum is not None and a_lum is not None) else None

    if before_is_tier1:
        b_sun = before_meas.get("planet_disk_scan", {}).get("planet_sun_side", {}).get("sunlit_side", "unknown")
        bx = before_meas.get("tether_axis_x_px")
        if bx is None:
            bx = before_meas.get("planet_disk_scan", {}).get("disk_center_x_px")
    else:
        b_sun = before_meas.get("tower_projection", {}).get("sunlit_side", "unknown")
        bx = before_meas.get("tower_projection", {}).get("center_x_px")

    a_sun = after_meas.get("tower_projection", {}).get("sunlit_side", "unknown")
    ax = after_meas.get("tower_projection", {}).get("center_x_px")
    axis_delta = round(abs(ax - bx), 2) if (ax is not None and bx is not None) else None

    return {
        "cut_label": cut_label,
        "central_apex_before_px": by,
        "central_apex_after_px": ay,
        "central_apex_delta_px": apex_delta,
        "blue_edge_rgb_before": b_rgb,
        "blue_edge_rgb_after": a_rgb,
        "blue_edge_rgb_delta": rgb_delta,
        "blue_edge_luma_before": b_lum,
        "blue_edge_luma_after": a_lum,
        "blue_edge_luma_delta": lum_delta,
        "sunlit_side_before": b_sun,
        "sunlit_side_after": a_sun,
        "sunlit_side_consistent": (b_sun == "RIGHT (+X)" and a_sun == "RIGHT (+X)"),
        "vertical_axis_x_before_px": bx,
        "vertical_axis_x_after_px": ax,
        "vertical_axis_delta_px": axis_delta,
    }


def _load_collage_font(size: int = 14) -> ImageFont.ImageFont:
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
    cols: int = 6,
    tile_w: int = 420,
    tile_h: int = 236,
    header_h: int = 26,
) -> str:
    rows = int(math.ceil(len(tiles) / float(cols)))
    canvas_w = cols * tile_w
    canvas_h = rows * (tile_h + header_h)
    collage = Image.new("RGB", (canvas_w, canvas_h), (10, 14, 24))
    draw = ImageDraw.Draw(collage)
    font = _load_collage_font(12)

    for idx, (label, img) in enumerate(tiles):
        r = idx // cols
        c = idx % cols
        x0 = c * tile_w
        y0 = r * (tile_h + header_h)
        resized = img.resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        header_bg = (22, 30, 48) if r == 0 else ((18, 36, 46) if r == 1 else (30, 26, 42))
        draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + header_h - 1], fill=header_bg)
        draw.text((x0 + 6, y0 + 6), label, fill=(238, 242, 248), font=font)
        collage.paste(resized, (x0, y0 + header_h))
        draw.rectangle(
            [x0, y0, x0 + tile_w - 1, y0 + tile_h + header_h - 1],
            outline=(72, 96, 132),
            width=1,
        )

    return save_rgb_png(collage, out_path)


# =============================================================================
# 3. Local Static Server & Playwright Driver for H5b
# =============================================================================


def start_local_server(
    port: int,
    h4c_dir: Optional[Path] = None,
    h5_dir: Optional[Path] = None,
) -> subprocess.Popen:
    cmd = [sys.executable, str(SERVE_SCRIPT), "--host", "127.0.0.1", "--port", str(port)]
    if h4c_dir is not None:
        cmd.extend(["--h4c-dir", str(h4c_dir)])
    if h5_dir is not None:
        cmd.extend(["--h5-dir", str(h5_dir)])
    proc = subprocess.Popen(
        cmd, cwd=str(ROOT_DIR), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    url = f"http://127.0.0.1:{port}/exp_elevator_h5b/h5b_orbit_player_spec.json"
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


def check_http_status(url: str) -> Dict[str, Any]:
    try:
        with urllib.request.urlopen(url, timeout=4.0) as resp:
            return {"url": url, "status": resp.status, "ok": 200 <= resp.status < 300}
    except urllib.error.HTTPError as exc:
        return {"url": url, "status": exc.code, "ok": False}
    except Exception as exc:
        return {"url": url, "status": -1, "error": str(exc), "ok": False}


def check_forbidden_fault_map_403(port: int) -> Dict[str, Any]:
    url = f"http://127.0.0.1:{port}/exp_elevator_h4c/assets/baked/coupling_ring_fail_climber_shadow_1024.png"
    res = check_http_status(url)
    return {"url": url, "status": res["status"], "blocked_403": res["status"] == 403}


class H5bPageDriver:
    def __init__(self, page: Page, label: str = "h5b_headless") -> None:
        self.page = page
        self.label = label
        self.console_errors: List[str] = []
        self.console_warnings: List[str] = []
        self.page_errors: List[str] = []
        self.failed_requests: List[str] = []
        self.http_errors: List[str] = []
        self.expected_404_events: List[str] = []
        self.asset_requests: List[Dict[str, Any]] = []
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
        parsed_path = urllib.parse.urlsplit(url).path.lower()
        if any(parsed_path.endswith(ext) for ext in (".glb", ".webp", ".png")):
            self.asset_requests.append({
                "url": url,
                "path": parsed_path,
                "status": resp.status,
                "delay_header": resp.headers.get("x-h5b-simulated-delay-ms"),
            })
        if resp.status >= 400:
            if self.allow_missing_tex_404 and "__missing_ring_struct_test__.png" in url and resp.status == 404:
                self.expected_404_events.append(f"HTTP {resp.status} {url}")
                return
            self.http_errors.append(f"HTTP {resp.status} {url}")

    def goto_and_wait_ready(self, url: str, timeout_ms: int = 45000) -> float:
        t0 = time.perf_counter()
        self.page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        self.page.wait_for_function(
            "() => Boolean((window.__ELEVATOR_H5B__ && window.__ELEVATOR_H5B__.ready) || window.__h5bElevatorBootError)",
            timeout=timeout_ms,
        )
        boot_err = self.page.evaluate("() => window.__h5bElevatorBootError || null")
        if boot_err:
            raise RuntimeError(f"H5b app boot error ({self.label}): {boot_err}")
        return round((time.perf_counter() - t0) * 1000.0, 2)

    def navigate_to_tier(self, tier: str, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate(
            "async ([t, o]) => await window.__ELEVATOR_H5B__.navigateToTier(t, o)",
            [tier, opts or {}],
        )

    def start_navigate_nonblocking(self, key: str, tier: str, opts: Optional[Dict[str, Any]] = None) -> None:
        self.page.evaluate(
            """([k, t, o]) => {
                window.__h5bPendingNavs = window.__h5bPendingNavs || {};
                window.__h5bPendingNavs[k] = window.__ELEVATOR_H5B__.navigateToTier(t, o);
            }""",
            [key, tier, opts or {}],
        )

    def await_nonblocking_nav(self, key: str) -> Dict[str, Any]:
        return self.page.evaluate(
            """async (k) => {
                const p = window.__h5bPendingNavs && window.__h5bPendingNavs[k];
                if (!p) return null;
                return await p;
            }""",
            key,
        )

    def set_state(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        return self.page.evaluate(
            "async (p) => await window.__ELEVATOR_H5B__.setH5bState(p)",
            patch,
        )

    def render_now(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5B__.renderNow()")

    def wait_for_ring_ready(self, timeout_ms: int = 15000) -> Dict[str, Any]:
        return self.page.evaluate(
            "async (ms) => await window.__ELEVATOR_H5B__.waitForRingStructReady(ms)",
            timeout_ms,
        )

    def get_telemetry(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5B__.getH5bTelemetry()")

    def get_loading_report(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5B__.getLoadingReport()")

    def get_gpu_handles(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5B__.getGpuHandleStats()")

    def get_ring_audit(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5B__.player.getRingStructAudit()")

    def get_live_climber_body_count(self) -> Dict[str, int]:
        return self.page.evaluate(
            """() => {
                const p = window.__ELEVATOR_H5B__.player;
                const curInst = Array.isArray(p._currentInstances) ? p._currentInstances : [];
                const evalClimber = (p._currentEval && Array.isArray(p._currentEval.climberInstances))
                    ? p._currentEval.climberInstances : [];
                return {
                    inCurrentInstances: curInst.filter((x) => x && x.prototype === 'climber_body').length,
                    inEvalClimberInstances: evalClimber.filter((x) => x && x.prototype === 'climber_body').length,
                    totalCurrentInstances: curInst.length,
                };
            }"""
        )

    def get_env(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5B__.player.getTelemetryEnv()")

    def capture_canvas_rgb(self, filename: Optional[str] = None) -> Image.Image:
        data_url = self.page.evaluate("() => window.__ELEVATOR_H5B__.getDataUrl()")
        img = decode_data_url_to_rgb(data_url)
        if filename:
            save_rgb_png(img, FRAMES_DIR / filename)
        return img

    def check_gl_error(self, label: str) -> int:
        err = int(
            self.page.evaluate(
                "() => window.__ELEVATOR_H5B__ && window.__ELEVATOR_H5B__.player && window.__ELEVATOR_H5B__.player.gl ? window.__ELEVATOR_H5B__.player.gl.getError() : 0"
            )
        )
        if err != 0:
            self.gl_errors.append({"label": label, "gl_error": err})
        return err

    def dispose_and_verify(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5B__.disposeAndVerify()")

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


def collect_environment_info(drv: H5bPageDriver, cold_load_ms: float) -> Dict[str, Any]:
    env_gl = drv.get_env()
    user_agent = drv.page.evaluate("() => navigator.userAgent")
    try:
        pw_ver = importlib.metadata.version("playwright")
    except Exception:
        pw_ver = "unknown"
    try:
        pil_ver = importlib.metadata.version("pillow")
    except Exception:
        pil_ver = "unknown"
    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "playwright_version": pw_ver,
        "pillow_version": pil_ver,
        "user_agent": user_agent,
        "webgl_renderer": env_gl.get("rendererString"),
        "webgl_vendor": env_gl.get("vendorString"),
        "webgl_version": env_gl.get("webglVersion"),
        "backend_class": "software_webgl2_swiftshader_only",
        "hardware_gpu_fps": None,
        "hardware_gpu_fps_note": "未测",
        "cold_boot_stage1_ms": cold_load_ms,
    }


def compact_ring_weights(per_ring_table: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for r in per_ring_table:
        out[str(r["id"])] = {
            "effectiveWeight": round(float(r.get("effectiveWeight", 0.0)), 4),
            "diamFracH": round(float(r.get("diamFracH", 0.0)), 4),
            "isHealthyRing": bool(r.get("isHealthyRing", True)),
        }
    return out


# =============================================================================
# 4. Stage 1 — Three-Frame & Cut-Boundary Real-Time Alignment vs H5 Reference
# =============================================================================


def run_stage1(
    pw: Playwright,
    h5b_base_url: str,
    port: int,
    h4c_dir: Optional[Path],
    h5_dir: Optional[Path],
    atmo_gain: Optional[float],
) -> Tuple[Dict[str, Any], bool]:
    t0 = time.perf_counter()
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[H5b-Stage1] Starting real-time 1280x720 alignment captures (port={port}, atmo_gain={atmo_gain})...", flush=True)

    if h5_dir is None or not (h5_dir / "deliverables" / "frames").is_dir():
        raise RuntimeError(f"H5 reference frames directory not found (resolved h5_dir={h5_dir})")
    h5_frames_dir = h5_dir / "deliverables" / "frames"

    h5_ref_specs = [
        ("t1_key_display", "shot1_global_display_720p.png", "tier1"),
        ("cut1_before", "cut_boundaries/cut1_before_s1_f083.png", "tier1"),
        ("cut1_after", "cut_boundaries/cut1_after_s2_f084.png", "tier2_or_tier3"),
        ("t2_key_display", "shot2_mid_display_720p.png", "tier2_or_tier3"),
        ("cut2_before", "cut_boundaries/cut2_before_s2_f155.png", "tier2_or_tier3"),
        ("cut2_after", "cut_boundaries/cut2_after_s3_h4b_f156.png", "tier2_or_tier3"),
    ]

    h5_ref_imgs: Dict[str, Image.Image] = {}
    h5_ref_meas: Dict[str, Dict[str, Any]] = {}
    for key, rel, kind in h5_ref_specs:
        fp = h5_frames_dir / rel
        if not fp.is_file():
            raise RuntimeError(f"Missing H5 reference PNG: {fp}")
        with Image.open(fp) as im:
            rgb = im.convert("RGB")
        h5_ref_imgs[key] = rgb
        h5_ref_meas[key] = measure_frame_full(rgb, kind)

    browser = pw.chromium.launch(headless=True, args=CHROMIUM_ARGS)
    try:
        context = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        page = context.new_page()
        drv = H5bPageDriver(page, label="stage1_headless")

        atmo_qs = f"&atmoGain={atmo_gain}" if atmo_gain is not None else ""
        init_url = (
            f"{h5b_base_url}?headless=1&w=1280&h=720"
            f"&tier=tier1_global&tier1U=0.0&display=display_enhanced&ringMode=RingAuto{atmo_qs}"
        )
        cold_ms = drv.goto_and_wait_ready(init_url)
        env_info = collect_environment_info(drv, cold_ms)
        boot_loading = drv.get_loading_report()
        print(
            f"  [Boot] Stage 1 Global L0 ready in {cold_ms:.1f} ms | "
            f"bootBytes={boot_loading['initialBootDownloadBytes']} glbReq={sum(1 for r in drv.asset_requests if r['path'].endswith('.glb'))}",
            flush=True,
        )

        # Capture all 11 Stage 1 real-time frames cleanly in progressive order
        h5b_imgs: Dict[str, Image.Image] = {}
        h5b_tels: Dict[str, Dict[str, Any]] = {}
        saved_frames: Dict[str, str] = {}

        def capture_step(key: str, fname: str, patch: Optional[Dict[str, Any]], wait_ring: bool = False) -> None:
            if patch is not None:
                drv.set_state(patch)
            if wait_ring:
                drv.wait_for_ring_ready(15000)
                drv.render_now()
            tel = drv.get_telemetry()
            img = drv.capture_canvas_rgb(fname)
            h5b_imgs[key] = img
            h5b_tels[key] = {
                "activeTier": tel.get("activeTier"),
                "displayMode": tel.get("displayMode"),
                "tier1U": tel.get("tier1U"),
                "tier2U": tel.get("tier2U"),
                "tier2Preset": tel.get("tier2Preset"),
                "tLocal": tel.get("t"),
                "y": tel.get("y"),
                "phase": tel.get("phase"),
                "drawCalls": tel.get("drawCalls"),
                "mainDraws": tel.get("mainDraws"),
                "globalShadowDraws": tel.get("globalShadowDraws"),
                "localShadowDraws": tel.get("localShadowDraws"),
                "planetDraws": tel.get("planetDraws"),
                "ringStructMode": tel.get("ringStructMode"),
                "ringStructStatus": tel.get("ringStructStatus"),
                "ringStructLoaded": tel.get("ringStructLoaded"),
                "camPos": tel.get("camPos"),
                "camTgt": tel.get("camTgt"),
                "fovDeg": tel.get("fovDeg"),
                "tetherScaleXZ": tel.get("tetherScaleXZ"),
                "effectiveTetherPx": tel.get("effectiveTetherPx"),
                "perRingWeights": compact_ring_weights((tel.get("ringStructAudit") or {}).get("perRingTable", [])),
            }
            saved_frames[key] = str(FRAMES_DIR / fname)
            print(
                f"  [Capture] {fname:36s} tier={tel.get('activeTier'):14s} "
                f"draws={tel.get('drawCalls'):2d} ringLoaded={tel.get('ringStructLoaded')} "
                f"meanLuma={image_mean_luma(img):.1f}",
                flush=True,
            )

        # 1..3: Tier 1 Global L0
        capture_step("t1_key_display", "stage1_t1_key_display.png", None)
        capture_step("t1_key_true", "stage1_t1_key_true.png", {"displayMode": "true_geometric"})
        capture_step(
            "cut1_before",
            "stage1_cut1_before_t1_end.png",
            {"tier1U": 1.0, "displayMode": "display_enhanced"},
        )

        # 4..7: Tier 2 Approach
        capture_step(
            "cut1_after",
            "stage1_cut1_after_t2_start.png",
            {"activeTier": "tier2_approach", "tier2Preset": "start_2400m", "displayMode": "display_enhanced"},
        )
        capture_step(
            "t2_key_display",
            "stage1_t2_key_display.png",
            {"activeTier": "tier2_approach", "tier2Preset": "key_1800m", "displayMode": "display_enhanced"},
        )
        capture_step(
            "t2_key_true",
            "stage1_t2_key_true.png",
            {"activeTier": "tier2_approach", "tier2Preset": "key_1800m", "displayMode": "true_geometric"},
        )
        capture_step(
            "cut2_before",
            "stage1_cut2_before_t2_end.png",
            {"activeTier": "tier2_approach", "tier2Preset": "end_841m", "displayMode": "display_enhanced"},
        )

        # 8..11: Tier 3 Local (H4d)
        capture_step(
            "cut2_after",
            "stage1_cut2_after_t3_local1p0.png",
            {
                "activeTier": "tier3_local",
                "tLocal": 1.0,
                "camera": "cam_scale_tracking_10s",
                "ringStructMode": "RingAuto",
                "displayMode": "display_enhanced",
            },
            wait_ring=False,
        )
        capture_step(
            "t3_cross_t46",
            "stage1_t3_cross_t46.png",
            {"activeTier": "tier3_local", "tLocal": 4.6, "ringStructMode": "RingAuto"},
            wait_ring=True,
        )
        capture_step(
            "t3_cross_t48",
            "stage1_t3_cross_t48.png",
            {"activeTier": "tier3_local", "tLocal": 4.8, "ringStructMode": "RingAuto"},
            wait_ring=True,
        )
        capture_step(
            "t3_dock_t96",
            "stage1_t3_dock_t96.png",
            {"activeTier": "tier3_local", "tLocal": 9.6, "ringStructMode": "RingAuto"},
            wait_ring=True,
        )

        final_loading = drv.get_loading_report()
        drv.check_gl_error("stage1_pre_dispose")
        dispose_res = drv.dispose_and_verify()
        err_summary = drv.error_summary()
        page.close()
        context.close()
    finally:
        browser.close()

    # Measure all 6 H5b live paired frames identically to H5 offline references
    h5b_meas: Dict[str, Dict[str, Any]] = {}
    paired_comparisons: Dict[str, Any] = {}
    for key, rel, kind in h5_ref_specs:
        live_m = measure_frame_full(h5b_imgs[key], kind)
        # Refine Tier 1 tether axis using display-vs-true diff on t1_key_display
        if key == "t1_key_display":
            live_m["tether_axis_x_px"] = measure_tether_axis_x_tier1(
                h5b_imgs["t1_key_display"], h5b_imgs["t1_key_true"]
            )
        h5b_meas[key] = live_m
        ref_m = h5_ref_meas[key]

        def _delta(a: Optional[float], b: Optional[float]) -> Optional[float]:
            if a is None or b is None:
                return None
            return round(float(a) - float(b), 2)

        l_arc = live_m["multi_column_arc"]
        r_arc = ref_m["multi_column_arc"]
        l_rgb = l_arc["central_arc"]["blue_edge_rgb"]
        r_rgb = r_arc["central_arc"]["blue_edge_rgb"]

        comp: Dict[str, Any] = {
            "h5_ref_file": rel,
            "h5b_live_file": Path(saved_frames[key]).name,
            "h5_ref": ref_m,
            "h5b_live": live_m,
            "h5b_vs_h5_deltas": {
                "central_y_median_delta_px": _delta(
                    l_arc["central_arc"]["y_median_px"], r_arc["central_arc"]["y_median_px"]
                ),
                "left_wing_y_median_delta_px": _delta(
                    l_arc["left_wing_arc"]["y_median_px"], r_arc["left_wing_arc"]["y_median_px"]
                ),
                "right_wing_y_median_delta_px": _delta(
                    l_arc["right_wing_arc"]["y_median_px"], r_arc["right_wing_arc"]["y_median_px"]
                ),
                "central_blue_edge_rgb_delta": (
                    [round(l_rgb[i] - r_rgb[i], 2) for i in range(3)]
                    if (l_rgb is not None and r_rgb is not None)
                    else None
                ),
                "central_blue_edge_luma_delta": _delta(
                    l_arc["central_arc"]["blue_edge_luma"], r_arc["central_arc"]["blue_edge_luma"]
                ),
                "convex_downward_ref": r_arc["convex_downward"],
                "convex_downward_live": l_arc["convex_downward"],
                "full_frame_diff": compute_image_diff(h5_ref_imgs[key], h5b_imgs[key]),
            },
        }
        if kind == "tier1":
            l_sun = live_m["planet_disk_scan"]["planet_sun_side"]["sunlit_side"]
            r_sun = ref_m["planet_disk_scan"]["planet_sun_side"]["sunlit_side"]
            comp["h5b_vs_h5_deltas"]["disk_width_delta_px"] = _delta(
                live_m["planet_disk_scan"]["disk_width_px"], ref_m["planet_disk_scan"]["disk_width_px"]
            )
            comp["h5b_vs_h5_deltas"]["disk_top_y_delta_px"] = _delta(
                live_m["planet_disk_scan"]["y_disk_top"], ref_m["planet_disk_scan"]["y_disk_top"]
            )
            comp["h5b_vs_h5_deltas"]["sunlit_side_ref"] = r_sun
            comp["h5b_vs_h5_deltas"]["sunlit_side_live"] = l_sun
            comp["h5b_vs_h5_deltas"]["sunlit_side_match"] = (l_sun == r_sun)
        else:
            l_tp = live_m["tower_projection"]
            r_tp = ref_m["tower_projection"]
            comp["h5b_vs_h5_deltas"]["tower_y_top_delta_px"] = _delta(l_tp["y_top_px"], r_tp["y_top_px"])
            comp["h5b_vs_h5_deltas"]["tower_y_bot_delta_px"] = _delta(l_tp["y_bot_px"], r_tp["y_bot_px"])
            comp["h5b_vs_h5_deltas"]["tower_height_delta_px"] = _delta(l_tp["height_px"], r_tp["height_px"])
            comp["h5b_vs_h5_deltas"]["tower_center_x_delta_px"] = _delta(
                l_tp["center_x_px"], r_tp["center_x_px"]
            )
            comp["h5b_vs_h5_deltas"]["sunlit_side_ref"] = r_tp["sunlit_side"]
            comp["h5b_vs_h5_deltas"]["sunlit_side_live"] = l_tp["sunlit_side"]
            comp["h5b_vs_h5_deltas"]["sunlit_side_match"] = (l_tp["sunlit_side"] == r_tp["sunlit_side"])

        paired_comparisons[key] = comp

    # True vs Display optical enhancement audits (strictly tether/glints only, zero tower inflation)
    true_vs_display = {
        "tier1_key": measure_true_vs_display_diff(
            h5b_imgs["t1_key_display"], h5b_imgs["t1_key_true"], "tier1_global"
        ),
        "tier2_key": measure_true_vs_display_diff(
            h5b_imgs["t2_key_display"], h5b_imgs["t2_key_true"], "tier2_approach"
        ),
    }

    # Cut 1 (2.80 s) & Cut 2 (5.20 s) continuity on BOTH live H5b and offline H5 ref
    cut_continuity = {
        "h5b_live_cut1_2p80s": compute_cut_continuity(
            h5b_meas["cut1_before"], h5b_meas["cut1_after"], "Cut 1 (2.80s: Tier 1 End -> Tier 2 2400m)", before_is_tier1=True
        ),
        "h5b_live_cut2_5p20s": compute_cut_continuity(
            h5b_meas["cut2_before"], h5b_meas["cut2_after"], "Cut 2 (5.20s: Tier 2 841m -> Tier 3 t=1.0s)", before_is_tier1=False
        ),
        "h5_ref_cut1_2p80s": compute_cut_continuity(
            h5_ref_meas["cut1_before"], h5_ref_meas["cut1_after"], "H5 Ref Cut 1 (f083 -> f084)", before_is_tier1=True
        ),
        "h5_ref_cut2_5p20s": compute_cut_continuity(
            h5_ref_meas["cut2_before"], h5_ref_meas["cut2_after"], "H5 Ref Cut 2 (f155 -> f156)", before_is_tier1=False
        ),
    }

    # Build 3x6 visual comparison collage at /tmp/h5b_stage1_vs_h5_preview.png
    tiles: List[Tuple[str, Image.Image]] = [
        ("H5 Ref 1: Shot1 Global Key", h5_ref_imgs["t1_key_display"]),
        ("H5 Ref 2: Cut1 Before (f083)", h5_ref_imgs["cut1_before"]),
        ("H5 Ref 3: Cut1 After (2400m)", h5_ref_imgs["cut1_after"]),
        ("H5 Ref 4: Shot2 Mid Key (1800m)", h5_ref_imgs["t2_key_display"]),
        ("H5 Ref 5: Cut2 Before (841m)", h5_ref_imgs["cut2_before"]),
        ("H5 Ref 6: Cut2 After (H4b t1.0)", h5_ref_imgs["cut2_after"]),
        ("H5b Live 1: Tier1 Key (u=0.0)", h5b_imgs["t1_key_display"]),
        ("H5b Live 2: Cut1 Before (u=1.0)", h5b_imgs["cut1_before"]),
        ("H5b Live 3: Cut1 After (2400m)", h5b_imgs["cut1_after"]),
        ("H5b Live 4: Tier2 Key (1800m)", h5b_imgs["t2_key_display"]),
        ("H5b Live 5: Cut2 Before (841m)", h5b_imgs["cut2_before"]),
        ("H5b Live 6: Cut2 After (T3 t1.0)", h5b_imgs["cut2_after"]),
        ("H5b Live T3: Crossing t=4.6s", h5b_imgs["t3_cross_t46"]),
        ("H5b Live T3: Peak Ring0 t=4.8s", h5b_imgs["t3_cross_t48"]),
        ("H5b Live T3: Docked Hold t=9.6s", h5b_imgs["t3_dock_t96"]),
        ("H5b Live T1: True Geometric", h5b_imgs["t1_key_true"]),
        ("H5b T1: Display vs True (4x)", make_diff4x_image(h5b_imgs["t1_key_display"], h5b_imgs["t1_key_true"])),
        ("H5b T2: Display vs True (4x)", make_diff4x_image(h5b_imgs["t2_key_display"], h5b_imgs["t2_key_true"])),
    ]
    collage_path = build_stage1_preview_collage(tiles, STAGE1_PREVIEW_COLLAGE_PATH, cols=6)

    # Stage 1 honest, geometry-driven gates (ZERO hardcoded single-pixel apex constants!)
    cut1_live = cut_continuity["h5b_live_cut1_2p80s"]
    cut2_live = cut_continuity["h5b_live_cut2_5p20s"]
    t3_t48_r0 = (h5b_tels["t3_cross_t48"]["perRingWeights"].get("ring_0") or {}).get("effectiveWeight", 0.0)
    t3_t1p0_ring_loaded = h5b_tels["cut2_after"]["ringStructLoaded"]

    gates = {
        "stage1_boot_minimal_141kb_0glb": (
            boot_loading["initialBootDownloadBytes"] == EXPECTED_STAGE1_BYTES
            and boot_loading["totalDownloadBytes"] == EXPECTED_STAGE1_BYTES
            and boot_loading["gpuHandles"]["livePrototypes"] == 0
        ),
        "all_11_frames_nonblack": all(image_mean_luma(im) > 2.0 for im in h5b_imgs.values()),
        "horizon_convex_downward_all_full_arc_frames": all(
            h5b_meas[k]["multi_column_arc"]["convex_downward"] is True
            for k in ("cut1_before", "cut1_after", "t2_key_display", "cut2_before", "cut2_after")
        ),
        "tier1_key_honest_wing_unknown_and_disk_convex": (
            h5b_meas["t1_key_display"]["multi_column_arc"]["convex_downward"] == "unknown_wing_out_of_frame"
            and h5b_meas["t1_key_display"]["planet_disk_scan"]["detected"] is True
            and h5b_meas["t1_key_display"]["planet_disk_scan"]["disk_interior_arc"]["convex_downward"] is True
        ),
        "sun_side_right_plus_x_consistent_all_tiers": (
            h5b_meas["t1_key_display"]["planet_disk_scan"]["planet_sun_side"]["sunlit_side"] == "RIGHT (+X)"
            and h5b_meas["cut1_before"]["planet_disk_scan"]["planet_sun_side"]["sunlit_side"] == "RIGHT (+X)"
            and h5b_meas["cut1_after"]["tower_projection"]["sunlit_side"] == "RIGHT (+X)"
            and h5b_meas["t2_key_display"]["tower_projection"]["sunlit_side"] == "RIGHT (+X)"
            and h5b_meas["cut2_before"]["tower_projection"]["sunlit_side"] == "RIGHT (+X)"
            and h5b_meas["cut2_after"]["tower_projection"]["sunlit_side"] == "RIGHT (+X)"
        ),
        "cut2_horizon_apex_continuous_le_12px": (
            cut2_live["central_apex_delta_px"] is not None
            and cut2_live["central_apex_delta_px"] <= 12.0
        ),
        "cut2_vertical_axis_aligned_le_3px": (
            cut2_live["vertical_axis_delta_px"] is not None
            and cut2_live["vertical_axis_delta_px"] <= 3.0
        ),
        "tether_vertical_tilt_le_1p5deg_tier2_tier3": all(
            h5b_meas[k]["tower_projection"]["tether_vertical_tilt_deg"] is not None
            and abs(h5b_meas[k]["tower_projection"]["tether_vertical_tilt_deg"]) <= 1.5
            for k in ("cut1_after", "t2_key_display", "cut2_before", "cut2_after")
        ),
        "true_vs_display_no_tower_inflation": (
            true_vs_display["tier1_key"]["no_tower_inflation_verified"] is True
            and true_vs_display["tier2_key"]["no_tower_inflation_verified"] is True
        ),
        "tier3_lazy_ring_auto_t1p0_unloaded_t48_active": (
            t3_t1p0_ring_loaded is False
            and h5b_tels["t3_cross_t48"]["ringStructLoaded"] is True
            and t3_t48_r0 >= 0.99
        ),
        "zero_leak_dispose": bool(dispose_res.get("zeroLeak")),
        "zero_unexpected_errors": bool(err_summary.get("zero_unexpected_errors")),
    }
    stage1_pass = all(gates.values())
    elapsed_s = round(time.perf_counter() - t0, 2)

    report = sanitize_json({
        "schema_version": "1.0.0",
        "experiment_id": "H5B_ORBIT_TO_RING_REALTIME_PLAYER",
        "phase": "stage1",
        "port": port,
        "h4c_dir": str(h4c_dir) if h4c_dir else None,
        "h5_dir": str(h5_dir) if h5_dir else None,
        "atmo_gain_override": atmo_gain,
        "elapsed_s": elapsed_s,
        "stage1_pass": stage1_pass,
        "gates": gates,
        "environment": env_info,
        "boot_stage1_loading": {
            "initialBootDownloadBytes": boot_loading["initialBootDownloadBytes"],
            "totalDownloadBytes": boot_loading["totalDownloadBytes"],
            "gpuHandles": boot_loading["gpuHandles"],
        },
        "final_loading_after_stage1": {
            "totalDownloadBytes": final_loading["totalDownloadBytes"],
            "loadedStages": final_loading["loadedStages"],
            "gpuHandles": final_loading["gpuHandles"],
        },
        "paired_vs_h5_reference": paired_comparisons,
        "true_vs_display_diff": true_vs_display,
        "cut_continuity": cut_continuity,
        "tier3_closeup_telemetry": {
            "t3_cross_t46": h5b_tels["t3_cross_t46"],
            "t3_cross_t48": h5b_tels["t3_cross_t48"],
            "t3_dock_t96": h5b_tels["t3_dock_t96"],
        },
        "all_frame_telemetry": h5b_tels,
        "saved_frames": saved_frames,
        "preview_collage_path": collage_path,
        "dispose": dispose_res,
        "errors": err_summary,
    })

    STAGE1_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    STAGE1_REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(f"\n=== H5b Stage 1 Summary ({elapsed_s:.2f}s) ===", flush=True)
    for k, v in gates.items():
        print(f"  [{'PASS' if v else 'FAIL'}] {k}", flush=True)
    print(f"  Cut 1 (2.80s) Live: apex {cut1_live['central_apex_before_px']} -> {cut1_live['central_apex_after_px']} "
          f"(delta={cut1_live['central_apex_delta_px']}px) | blueLuma {cut1_live['blue_edge_luma_before']} -> {cut1_live['blue_edge_luma_after']} "
          f"| sun {cut1_live['sunlit_side_before']} -> {cut1_live['sunlit_side_after']}", flush=True)
    print(f"  Cut 2 (5.20s) Live: apex {cut2_live['central_apex_before_px']} -> {cut2_live['central_apex_after_px']} "
          f"(delta={cut2_live['central_apex_delta_px']}px) | blueLuma {cut2_live['blue_edge_luma_before']} -> {cut2_live['blue_edge_luma_after']} "
          f"| axisDelta={cut2_live['vertical_axis_delta_px']}px | sun {cut2_live['sunlit_side_before']} -> {cut2_live['sunlit_side_after']}", flush=True)
    print(f"  Preview Collage: {collage_path}", flush=True)
    print(f"  Stage 1 Report : {STAGE1_REPORT_PATH} -> {'PASS' if stage1_pass else 'FAIL'}", flush=True)
    return report, stage1_pass


# =============================================================================
# 5. Stage 2 Checks — Loading, Reuse, Continuity, Stress, Slow-Net & CE-H5B-1
# =============================================================================


def run_stage2_checks(
    pw: Playwright,
    h5b_base_url: str,
    port: int,
    h4c_dir: Optional[Path],
    h5_dir: Optional[Path],
    atmo_gain: Optional[float],
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    saved_stage2_frames: List[str] = []
    gates: Dict[str, bool] = {}
    dispose_records: Dict[str, Any] = {}
    error_records: Dict[str, Any] = {}
    atmo_qs = f"&atmoGain={atmo_gain}" if atmo_gain is not None else ""

    fault_map_403 = check_forbidden_fault_map_403(port)

    browser = pw.chromium.launch(headless=True, args=CHROMIUM_ARGS)
    try:
        # ---------------------------------------------------------------------
        # 1. 4-Step Progressive Loading & 3-Round Reuse / Peak / Resident Audit
        # ---------------------------------------------------------------------
        print("[H5b-Stage2] (1/6) 4-step progressive loading & 3-round reuse/peak/resident audit...", flush=True)
        ctx1 = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p1 = ctx1.new_page()
        drv = H5bPageDriver(p1, label="stage2_progressive")
        url_t1 = (
            f"{h5b_base_url}?headless=1&w=1280&h=720"
            f"&tier=tier1_global&tier1U=0.0&display=display_enhanced&ringMode=RingAuto{atmo_qs}"
        )
        cold_ms = drv.goto_and_wait_ready(url_t1)
        env_info = collect_environment_info(drv, cold_ms)

        # Step 1: Tier 1 Global L0 boot
        tel_s1 = drv.get_telemetry()
        rep_s1 = drv.get_loading_report()
        glb_reqs_s1 = [r for r in drv.asset_requests if r["path"].endswith(".glb")]
        ring_reqs_s1 = [r for r in drv.asset_requests if "coupling_ring_struct_b_1024.png" in r["path"]]
        step1_snap = {
            "activeTier": tel_s1["activeTier"],
            "downloadBytes": rep_s1["stages"]["tier1_global"]["downloadBytes"],
            "totalDownloadBytes": rep_s1["totalDownloadBytes"],
            "glbNetworkRequests": len(glb_reqs_s1),
            "ringTexNetworkRequests": len(ring_reqs_s1),
            "draws": tel_s1["drawCalls"],
            "gpuHandles": rep_s1["gpuHandles"]["totalHandles"],
            "gpuBytes": rep_s1["gpuHandles"]["totalGpuBytes"],
            "livePrototypes": rep_s1["gpuHandles"]["livePrototypes"],
            "ringStructLoaded": tel_s1["ringStructLoaded"],
        }

        # Step 2: Tier 2 Approach
        nav_s2 = drv.navigate_to_tier("tier2_approach")
        tel_s2 = drv.get_telemetry()
        rep_s2 = drv.get_loading_report()
        step2_snap = {
            "activeTier": tel_s2["activeTier"],
            "incrementalDownloadBytes": nav_s2["downloadDeltaBytes"],
            "stage2DownloadBytes": rep_s2["stages"]["tier2_approach"]["downloadBytes"],
            "totalDownloadBytes": rep_s2["totalDownloadBytes"],
            "firstValidFrameWaitMs": nav_s2["firstValidFrameWaitMs"],
            "draws": tel_s2["drawCalls"],
            "mainDraws": tel_s2["mainDraws"],
            "globalShadowDraws": tel_s2["globalShadowDraws"],
            "gpuHandles": rep_s2["gpuHandles"]["totalHandles"],
            "gpuBytes": rep_s2["gpuHandles"]["totalGpuBytes"],
            "livePrototypes": rep_s2["gpuHandles"]["livePrototypes"],
            "ringStructLoaded": tel_s2["ringStructLoaded"],
            "stage3Loaded": rep_s2["loadedStages"]["tier3_local"],
        }

        # Step 3: Tier 3 Local at t_local = 1.0 s (far overview -> 0 B H4c ring texture!)
        drv.set_state({"tLocal": 1.0, "camera": "cam_scale_tracking_10s", "ringStructMode": "RingAuto"})
        nav_s3 = drv.navigate_to_tier("tier3_local")
        tel_s3 = drv.get_telemetry()
        rep_s3 = drv.get_loading_report()
        ring_reqs_s3 = [r for r in drv.asset_requests if "coupling_ring_struct_b_1024.png" in r["path"]]
        step3_snap = {
            "activeTier": tel_s3["activeTier"],
            "tLocal": tel_s3["t"],
            "incrementalDownloadBytes": nav_s3["downloadDeltaBytes"],
            "stage3DownloadBytes": rep_s3["stages"]["tier3_local"]["downloadBytes"],
            "totalDownloadBytes": rep_s3["totalDownloadBytes"],
            "firstValidFrameWaitMs": nav_s3["firstValidFrameWaitMs"],
            "draws": tel_s3["drawCalls"],
            "mainDraws": tel_s3["mainDraws"],
            "gpuHandles": rep_s3["gpuHandles"]["totalHandles"],
            "gpuBytes": rep_s3["gpuHandles"]["totalGpuBytes"],
            "livePrototypes": rep_s3["gpuHandles"]["livePrototypes"],
            "ringStructLoaded": tel_s3["ringStructLoaded"],
            "ringStructDownloadBytes": tel_s3["ringStructDownloadBytes"],
            "ringTexNetworkRequests": len(ring_reqs_s3),
        }

        # Step 4: Approach ring_0 at t_local = 4.8 s -> lazy H4c ring texture download
        drv.set_state({"tLocal": 4.8, "ringStructMode": "RingAuto"})
        aud_s4 = drv.wait_for_ring_ready(15000)
        tel_s4_auto = drv.render_now()
        rep_s4 = drv.get_loading_report()
        w_s4 = compact_ring_weights(aud_s4["perRingTable"])

        # Compare draws vs RingOff at identical t=4.8s (+0 extra draws) & verify 9 rings share 1 handle in RingOn
        drv.set_state({"ringStructMode": "RingOff"})
        tel_s4_off = drv.render_now()
        drv.set_state({"ringStructMode": "RingOn"})
        aud_s4_on = drv.wait_for_ring_ready(15000)
        drv.set_state({"ringStructMode": "RingAuto"})
        drv.render_now()

        zero_extra_draws_ring = (
            tel_s4_auto["mainDraws"] == tel_s4_off["mainDraws"]
            and tel_s4_auto["globalShadowDraws"] == tel_s4_off["globalShadowDraws"]
            and tel_s4_auto["localShadowDraws"] == tel_s4_off["localShadowDraws"]
        )
        shared_9_rings_1_handle = (
            aud_s4_on["activeRingCount"] == 9
            and aud_s4_on["uniqueRingTexHandlesAcrossActiveRings"] == 1
            and aud_s4["ringStructTexHandleId"] > 0
        )
        step4_snap = {
            "tLocal": 4.8,
            "ringStructLoaded": aud_s4["ringStructLoaded"],
            "ringStructStatus": aud_s4["ringStructStatus"],
            "downloadBytes": aud_s4["ringStructDownloadBytes"],
            "vramBytes": aud_s4["ringStructVramBytes"],
            "totalDownloadBytes": rep_s4["totalDownloadBytes"],
            "texSha256Match": bool((aud_s4.get("texHashAudit") or {}).get("match")),
            "protoSha256Match": bool((aud_s4.get("protoHashAudit") or {}).get("effectiveMatch")),
            "ring0_effectiveWeight": (w_s4.get("ring_0") or {}).get("effectiveWeight", 0.0),
            "ringAuto_mainDraws": tel_s4_auto["mainDraws"],
            "ringOff_mainDraws": tel_s4_off["mainDraws"],
            "zeroExtraDraws": zero_extra_draws_ring,
            "ringOn_activeRingCount": aud_s4_on["activeRingCount"],
            "ringOn_uniqueRingTexHandles": aud_s4_on["uniqueRingTexHandlesAcrossActiveRings"],
            "shared9Rings1Handle": shared_9_rings_1_handle,
            "gpuHandles": rep_s4["gpuHandles"]["totalHandles"],
            "gpuBytes": rep_s4["gpuHandles"]["totalGpuBytes"],
        }

        # 3 full round-trips: Tier 1 -> Tier 2 -> Tier 3 -> Tier 1 x 3
        baseline_handles = rep_s4["gpuHandles"]["totalHandles"]
        baseline_gpu_bytes = rep_s4["gpuHandles"]["totalGpuBytes"]
        baseline_dl_bytes = rep_s4["totalDownloadBytes"]
        peak_handles = baseline_handles
        peak_gpu_bytes = baseline_gpu_bytes

        # Start from Tier 1 first
        drv.navigate_to_tier("tier1_global")
        round_trip_records: List[Dict[str, Any]] = []
        all_reused = True
        zero_extra_dl_all_rounds = True

        for rnd in range(1, 4):
            steps_rec = []
            for target in ("tier2_approach", "tier3_local", "tier1_global"):
                nr = drv.navigate_to_tier(target)
                gh = drv.get_gpu_handles()
                rep = drv.get_loading_report()
                peak_handles = max(peak_handles, gh["totalHandles"])
                peak_gpu_bytes = max(peak_gpu_bytes, gh["totalGpuBytes"])
                if not nr.get("reused", False):
                    all_reused = False
                if nr.get("downloadDeltaBytes", 0) != 0 or rep["totalDownloadBytes"] != baseline_dl_bytes:
                    zero_extra_dl_all_rounds = False
                steps_rec.append({
                    "target": target,
                    "reused": nr.get("reused"),
                    "downloadDeltaBytes": nr.get("downloadDeltaBytes"),
                    "gpuHandles": gh["totalHandles"],
                    "gpuBytes": gh["totalGpuBytes"],
                })
            round_trip_records.append({"round": rnd, "steps": steps_rec})

        post_3round_gh = drv.get_gpu_handles()
        post_3round_rep = drv.get_loading_report()
        no_handle_leak_3rounds = (
            peak_handles == baseline_handles
            and post_3round_gh["totalHandles"] == baseline_handles
            and post_3round_gh["totalGpuBytes"] == baseline_gpu_bytes
            and post_3round_rep["totalDownloadBytes"] == baseline_dl_bytes
        )

        prog_pass = (
            step1_snap["downloadBytes"] == EXPECTED_STAGE1_BYTES
            and step1_snap["glbNetworkRequests"] == 0
            and step1_snap["livePrototypes"] == 0
            and step2_snap["incrementalDownloadBytes"] == EXPECTED_STAGE2_BYTES
            and step2_snap["ringStructLoaded"] is False
            and step2_snap["stage3Loaded"] is False
            and step3_snap["incrementalDownloadBytes"] == EXPECTED_STAGE3_BYTES
            and step3_snap["ringStructLoaded"] is False
            and step3_snap["ringStructDownloadBytes"] == 0
            and step3_snap["ringTexNetworkRequests"] == 0
            and step4_snap["ringStructLoaded"] is True
            and step4_snap["downloadBytes"] == EXPECTED_STAGE4_RING_BYTES
            and step4_snap["texSha256Match"] is True
            and step4_snap["protoSha256Match"] is True
            and step4_snap["ring0_effectiveWeight"] >= 0.99
            and zero_extra_draws_ring
            and shared_9_rings_1_handle
            and step4_snap["totalDownloadBytes"] == EXPECTED_TOTAL_ALL_STAGES_BYTES
            and all_reused
            and zero_extra_dl_all_rounds
            and no_handle_leak_3rounds
        )
        gates["progressive_4step_loading_and_3round_reuse"] = prog_pass
        print(
            f"  -> S1={step1_snap['downloadBytes']}B S2=+{step2_snap['incrementalDownloadBytes']}B "
            f"S3=+{step3_snap['incrementalDownloadBytes']}B(ring=False) S4=+{step4_snap['downloadBytes']}B "
            f"| 3-round reuse={all_reused} peakHandles={peak_handles}/{baseline_handles} pass={prog_pass}",
            flush=True,
        )

        # ---------------------------------------------------------------------
        # 2. Mid-Crossing Round-Trip (Tier 3 @ 4.6s -> Tier 1 -> Tier 3) + Live Clock
        # ---------------------------------------------------------------------
        print("[H5b-Stage2] (2/6) Mid-crossing round-trip (t=4.6s -> T1 -> T3) & live transport clock...", flush=True)
        drv.set_state({
            "activeTier": "tier3_local",
            "tLocal": 4.6,
            "camera": "cam_scale_tracking_10s",
            "ringStructMode": "RingAuto",
            "transportPlaying": False,
        })
        drv.wait_for_ring_ready(15000)
        tel_mc_before = drv.render_now()
        img_mc_before = drv.capture_canvas_rgb("stage2_midcross_before.png")
        saved_stage2_frames.append(str(FRAMES_DIR / "stage2_midcross_before.png"))

        # Jump to Tier 1 Global while paused at tLocal = 4.6 s
        drv.navigate_to_tier("tier1_global")
        tel_mc_t1 = drv.get_telemetry()

        # Jump back to Tier 3 Local
        drv.navigate_to_tier("tier3_local")
        drv.wait_for_ring_ready(15000)
        tel_mc_after = drv.render_now()
        img_mc_after = drv.capture_canvas_rgb("stage2_midcross_after.png")
        saved_stage2_frames.append(str(FRAMES_DIR / "stage2_midcross_after.png"))
        climber_cnt_after = drv.get_live_climber_body_count()
        mc_diff = compute_image_diff(img_mc_before, img_mc_after)

        # Live transportPlaying = true across Tier 1 visit (~350 ms)
        drv.set_state({"activeTier": "tier3_local", "tLocal": 4.6, "transportPlaying": True})
        y_before_live = tel_mc_before["y"]
        drv.navigate_to_tier("tier1_global")
        p1.wait_for_timeout(360)
        tel_live_t1 = drv.get_telemetry()
        drv.navigate_to_tier("tier3_local")
        drv.set_state({"transportPlaying": False})
        tel_live_t3 = drv.render_now()
        climber_cnt_live = drv.get_live_climber_body_count()

        midcross_pass = (
            tel_mc_t1["activeTier"] == "tier1_global"
            and tel_mc_t1["transportTaskId"] == "trip_h4b_seg0_to_seg1_local56m"
            and abs(float(tel_mc_t1["t"]) - 4.6) < 1e-4
            and abs(float(tel_mc_t1["y"]) - float(tel_mc_before["y"])) < 1e-4
            and mc_diff["max_rgb_diff"] == 0
            and climber_cnt_after["inCurrentInstances"] == 1
            and climber_cnt_after["inEvalClimberInstances"] == 1
            and float(tel_live_t1["t"]) > 4.65
            and float(tel_live_t3["t"]) >= float(tel_live_t1["t"]) - 1e-4
            and float(tel_live_t3["y"]) > float(y_before_live)
            and climber_cnt_live["inCurrentInstances"] == 1
        )
        gates["mid_crossing_roundtrip_and_live_clock"] = midcross_pass
        print(
            f"  -> paused max_rgb_diff={mc_diff['max_rgb_diff']} bodyCount={climber_cnt_after['inCurrentInstances']} "
            f"| live t: 4.60 -> T1:{tel_live_t1['t']:.2f} -> T3:{tel_live_t3['t']:.2f} (y={tel_live_t3['y']:.2f}m) pass={midcross_pass}",
            flush=True,
        )

        # ---------------------------------------------------------------------
        # 3. Post-Docking Reverse Scrub & Arrival Hold Lock
        # ---------------------------------------------------------------------
        print("[H5b-Stage2] (3/6) Post-docking reverse scrub (9.6s -> 7.6..1.0s) & hold lock...", flush=True)
        drv.set_state({
            "activeTier": "tier3_local",
            "camera": "cam_scale_tracking_10s",
            "ringStructMode": "RingAuto",
            "transportPlaying": False,
        })
        fwd_ts = [1.0, 2.9, 4.6, 4.8, 5.6, 7.6, 9.2, 9.6, 10.0]
        fwd_imgs: Dict[float, Image.Image] = {}
        fwd_meta: Dict[float, Dict[str, Any]] = {}
        for ts in fwd_ts:
            drv.set_state({"tLocal": ts})
            aud = drv.wait_for_ring_ready(15000)
            tel = drv.render_now()
            fwd_imgs[ts] = drv.capture_canvas_rgb(None)
            fwd_meta[ts] = {
                "t": tel["t"],
                "y": tel["y"],
                "v": tel["v"],
                "phase": tel["phase"],
                "brakeGapM": tel.get("brakeGapM"),
                "weights": [r["effectiveWeight"] for r in aud["perRingTable"]],
            }

        # Verify docked hold lock at 9.2 / 9.6 / 10.0 s
        diff_92_96 = compute_image_diff(fwd_imgs[9.2], fwd_imgs[9.6])
        diff_96_100 = compute_image_diff(fwd_imgs[9.6], fwd_imgs[10.0])
        dock_lock_ok = (
            diff_92_96["max_rgb_diff"] == 0
            and diff_96_100["max_rgb_diff"] == 0
            and all(
                abs(float(fwd_meta[t]["y"]) - 28.0) < 1e-4
                and abs(float(fwd_meta[t]["v"])) < 1e-4
                and abs(float(fwd_meta[t]["brakeGapM"] or 0.0)) < 1e-6
                and fwd_meta[t]["phase"] == "arrived_hold"
                for t in (9.2, 9.6, 10.0)
            )
        )

        # Reverse scrub from docked 9.6 s -> 7.6 -> 5.6 -> 4.8 -> 4.6 -> 2.9 -> 1.0 s
        drv.set_state({"tLocal": 9.6})
        drv.render_now()
        rev_seq = [7.6, 5.6, 4.8, 4.6, 2.9, 1.0]
        rev_results: Dict[str, Any] = {}
        rev_ok = True
        for ts in rev_seq:
            drv.set_state({"tLocal": ts})
            aud = drv.wait_for_ring_ready(15000)
            tel = drv.render_now()
            im_rev = drv.capture_canvas_rgb(None)
            d = compute_image_diff(fwd_imgs[ts], im_rev)
            w_rev = [r["effectiveWeight"] for r in aud["perRingTable"]]
            w_match = (w_rev == fwd_meta[ts]["weights"])
            gap = float(tel.get("brakeGapM") or 0.0)
            brake_ok = abs(gap - 0.22) < 1e-4 if ts in (2.9, 4.6, 4.8, 5.6, 7.6) else True
            step_ok = (d["max_rgb_diff"] == 0) and w_match and brake_ok
            if not step_ok:
                rev_ok = False
            rev_results[f"t_{ts:.1f}"] = {
                "max_rgb_diff_vs_forward": d["max_rgb_diff"],
                "weights_identical": w_match,
                "brakeGapM": round(gap, 4),
                "y": round(float(tel["y"]), 4),
                "phase": tel["phase"],
                "pass": step_ok,
            }

        dock_rev_pass = dock_lock_ok and rev_ok
        gates["post_docking_hold_lock_and_reverse_scrub"] = dock_rev_pass
        print(
            f"  -> dockLock(9.2/9.6/10.0)={dock_lock_ok} | rev(4.8/2.9) diff="
            f"{rev_results['t_4.8']['max_rgb_diff_vs_forward']}/{rev_results['t_2.9']['max_rgb_diff_vs_forward']} "
            f"brake={rev_results['t_4.8']['brakeGapM']}m/{rev_results['t_2.9']['brakeGapM']}m pass={dock_rev_pass}",
            flush=True,
        )

        # ---------------------------------------------------------------------
        # 4. RingAuto Safe Fallbacks (Proto SHA Mismatch & Missing 404 Texture)
        # ---------------------------------------------------------------------
        print("[H5b-Stage2] (4/6) RingAuto safe fallbacks (proto SHA mismatch & missing 404 tex)...", flush=True)
        drv.set_state({
            "activeTier": "tier3_local",
            "tLocal": 4.8,
            "camera": "cam_scale_tracking_10s",
            "ringStructMode": "RingOff",
            "simulateProtoHashMismatch": False,
            "simulateMissingRingTex": False,
        })
        img_ref_off = drv.capture_canvas_rgb(None)

        # 4a. Proto SHA mismatch
        drv.set_state({"ringStructMode": "RingAuto", "simulateProtoHashMismatch": True})
        aud_proto_mis = drv.get_ring_audit()
        img_proto_mis = drv.capture_canvas_rgb(None)
        diff_proto_mis = compute_image_diff(img_ref_off, img_proto_mis)
        drv.set_state({"simulateProtoHashMismatch": False})
        aud_proto_rest = drv.get_ring_audit()
        proto_fb_ok = (
            aud_proto_mis["ringStructStatus"] == "fallback_proto_hash_mismatch"
            and diff_proto_mis["max_rgb_diff"] == 0
            and aud_proto_rest["ringStructStatus"] == "ready"
        )

        # 4b. Missing 404 texture
        drv.allow_missing_tex_404 = True
        pe_before = len(drv.page_errors)
        drv.set_state({"ringStructMode": "RingAuto", "simulateMissingRingTex": True})
        aud_miss = drv.wait_for_ring_ready(15000)
        img_miss = drv.capture_canvas_rgb(None)
        diff_miss = compute_image_diff(img_ref_off, img_miss)
        pe_after = len(drv.page_errors)
        drv.allow_missing_tex_404 = False
        drv.set_state({"simulateMissingRingTex": False, "ringStructMode": "RingAuto"})
        aud_miss_rest = drv.wait_for_ring_ready(15000)
        missing_fb_ok = (
            aud_miss["ringStructStatus"] == "fallback_missing"
            and aud_miss["ringStructLoaded"] is False
            and diff_miss["max_rgb_diff"] == 0
            and pe_after == pe_before
            and aud_miss_rest["ringStructStatus"] == "ready"
        )

        fallback_ring_pass = fault_map_403["blocked_403"] and proto_fb_ok and missing_fb_ok
        gates["ring_auto_safe_fallbacks_and_fault_map_403"] = fallback_ring_pass
        print(
            f"  -> 403={fault_map_403['blocked_403']} protoMismatch={proto_fb_ok} missing404={missing_fb_ok}",
            flush=True,
        )

        drv.check_gl_error("stage2_main_pre_dispose")
        dispose_records["main_progressive"] = drv.dispose_and_verify()
        error_records["main_progressive"] = drv.error_summary()
        p1.close()
        ctx1.close()

        # ---------------------------------------------------------------------
        # 5. Cold-Start Direct-to-Closeup (?tier=tier3_local&tLocal=4.8)
        # ---------------------------------------------------------------------
        print("[H5b-Stage2] (5/6) Cold-start direct-to-closeup & Slow-Net / Rapid-Abort / CE-H5B-1...", flush=True)
        ctx_cs = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_cs = ctx_cs.new_page()
        drv_cs = H5bPageDriver(p_cs, label="stage2_coldstart_t3")
        cs_url = (
            f"{h5b_base_url}?headless=1&w=1280&h=720"
            f"&tier=tier3_local&tLocal=4.8&ringMode=RingAuto{atmo_qs}"
        )
        cs_load_ms = drv_cs.goto_and_wait_ready(cs_url)
        aud_cs = drv_cs.wait_for_ring_ready(15000)
        tel_cs = drv_cs.render_now()
        img_cs = drv_cs.capture_canvas_rgb(None)
        w_cs = compact_ring_weights(aud_cs["perRingTable"])
        cs_luma = image_mean_luma(img_cs)
        drv_cs.check_gl_error("stage2_coldstart_pre_dispose")
        disp_cs = drv_cs.dispose_and_verify()
        err_cs = drv_cs.error_summary()
        dispose_records["coldstart_tier3"] = disp_cs
        error_records["coldstart_tier3"] = err_cs
        p_cs.close()
        ctx_cs.close()

        coldstart_pass = (
            tel_cs["activeTier"] == "tier3_local"
            and abs(float(tel_cs["t"]) - 4.8) < 1e-4
            and aud_cs["ringStructLoaded"] is True
            and (w_cs.get("ring_0") or {}).get("effectiveWeight", 0.0) >= 0.99
            and cs_luma > 10.0
            and disp_cs["zeroLeak"] is True
            and err_cs["zero_unexpected_errors"] is True
        )
        gates["cold_start_direct_to_tier3_closeup"] = coldstart_pass
        print(
            f"  -> Cold-start T3 t=4.8: load={cs_load_ms:.1f}ms r0_w={(w_cs.get('ring_0') or {}).get('effectiveWeight')} "
            f"luma={cs_luma:.1f} pass={coldstart_pass}",
            flush=True,
        )

        # 5b. Slow-Network Hold-Previous-Valid-Frame (Tier 1 -> slow Tier 2 @ 900ms)
        ctx_sn = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_sn = ctx_sn.new_page()
        drv_sn = H5bPageDriver(p_sn, label="stage2_slownet_hold")
        sn_url = (
            f"{h5b_base_url}?headless=1&w=1280&h=720"
            f"&tier=tier1_global&tier1U=0.0&slowDelayMs=900{atmo_qs}"
        )
        drv_sn.goto_and_wait_ready(sn_url)
        img_sn_pre = drv_sn.capture_canvas_rgb(None)

        drv_sn.start_navigate_nonblocking("t2_slow", "tier2_approach")
        p_sn.wait_for_timeout(350)
        tel_sn_mid = drv_sn.get_telemetry()
        img_sn_mid = drv_sn.capture_canvas_rgb("stage2_slownet_holding_prev.png")
        saved_stage2_frames.append(str(FRAMES_DIR / "stage2_slownet_holding_prev.png"))
        diff_sn_hold = compute_image_diff(img_sn_pre, img_sn_mid)

        nav_sn_done = drv_sn.await_nonblocking_nav("t2_slow")
        tel_sn_landed = drv_sn.get_telemetry()
        img_sn_landed = drv_sn.capture_canvas_rgb("stage2_slownet_landed_t2.png")
        saved_stage2_frames.append(str(FRAMES_DIR / "stage2_slownet_landed_t2.png"))
        sn_landed_luma = image_mean_luma(img_sn_landed)
        sn_hold_ok = (
            bool((tel_sn_mid.get("pendingLoadState") or {}).get("active")) is True
            and tel_sn_mid["activeTier"] == "tier1_global"
            and diff_sn_hold["max_rgb_diff"] == 0
            and nav_sn_done["switched"] is True
            and tel_sn_landed["activeTier"] == "tier2_approach"
            and bool((tel_sn_landed.get("pendingLoadState") or {}).get("active")) is False
            and sn_landed_luma > 10.0
        )
        drv_sn.check_gl_error("stage2_slownet_hold_pre_dispose")
        dispose_records["slownet_hold"] = drv_sn.dispose_and_verify()
        error_records["slownet_hold"] = drv_sn.error_summary()
        p_sn.close()
        ctx_sn.close()

        # 5c. Rapid Back-and-Forth Abort (Tier 1 -> slow Tier 3 @ 900ms -> abort back to Tier 1 after 250ms)
        ctx_ab = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_ab = ctx_ab.new_page()
        drv_ab = H5bPageDriver(p_ab, label="stage2_rapid_abort")
        drv_ab.goto_and_wait_ready(sn_url)
        img_ab_t1_ref = drv_ab.capture_canvas_rgb(None)

        drv_ab.start_navigate_nonblocking("t3_slow", "tier3_local")
        p_ab.wait_for_timeout(250)
        abort_nav_res = drv_ab.navigate_to_tier("tier1_global")
        # Wait >= 1600 ms AND await slow Tier 3 completion so we prove late arrival did NOT hijack camera!
        p_ab.wait_for_timeout(1600)
        stale_t3_res = drv_ab.await_nonblocking_nav("t3_slow")
        p_ab.wait_for_timeout(150)
        tel_ab_final = drv_ab.get_telemetry()
        rep_ab_final = drv_ab.get_loading_report()
        img_ab_final = drv_ab.capture_canvas_rgb(None)
        diff_ab_final = compute_image_diff(img_ab_t1_ref, img_ab_final)
        rapid_abort_ok = (
            tel_ab_final["activeTier"] == "tier1_global"
            and stale_t3_res["abortedStale"] is True
            and stale_t3_res["switched"] is False
            and rep_ab_final["abortedStaleSwitches"] >= 1
            and rep_ab_final["staleHijackOccurred"] is False
            and diff_ab_final["max_rgb_diff"] == 0
        )
        drv_ab.check_gl_error("stage2_rapid_abort_pre_dispose")
        dispose_records["rapid_abort"] = drv_ab.dispose_and_verify()
        error_records["rapid_abort"] = drv_ab.error_summary()
        p_ab.close()
        ctx_ab.close()

        # 5d. Representative Counterexample CE-H5B-1 (ceHijack=1)
        ctx_ce = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_ce = ctx_ce.new_page()
        drv_ce = H5bPageDriver(p_ce, label="stage2_ce_h5b1")
        ce_url = (
            f"{h5b_base_url}?headless=1&w=1280&h=720"
            f"&tier=tier1_global&tier1U=0.0&slowDelayMs=900&ceHijack=1{atmo_qs}"
        )
        drv_ce.goto_and_wait_ready(ce_url)
        drv_ce.start_navigate_nonblocking("t3_ce", "tier3_local")
        p_ce.wait_for_timeout(250)
        drv_ce.navigate_to_tier("tier1_global")
        p_ce.wait_for_timeout(1600)
        ce_t3_res = drv_ce.await_nonblocking_nav("t3_ce")
        p_ce.wait_for_timeout(150)
        tel_ce_final = drv_ce.get_telemetry()
        rep_ce_final = drv_ce.get_loading_report()
        drv_ce.capture_canvas_rgb("stage2_ce_h5b1_hijacked.png")
        saved_stage2_frames.append(str(FRAMES_DIR / "stage2_ce_h5b1_hijacked.png"))
        ce_h5b1_caught = (
            ce_t3_res["staleHijack"] is True
            and rep_ce_final["staleHijackOccurred"] is True
            and tel_ce_final["activeTier"] == "tier3_local"
        )
        drv_ce.check_gl_error("stage2_ce_h5b1_pre_dispose")
        dispose_records["ce_h5b1"] = drv_ce.dispose_and_verify()
        error_records["ce_h5b1"] = drv_ce.error_summary()
        p_ce.close()
        ctx_ce.close()

        slownet_and_ce_pass = sn_hold_ok and rapid_abort_ok and ce_h5b1_caught
        gates["slownet_hold_rapid_abort_and_ce_h5b1_caught"] = slownet_and_ce_pass
        print(
            f"  -> slowHold={sn_hold_ok}(diff={diff_sn_hold['max_rgb_diff']}) "
            f"rapidAbort={rapid_abort_ok}(aborted={rep_ab_final['abortedStaleSwitches']}) "
            f"CE-H5B-1 caught={ce_h5b1_caught}(finalTier={tel_ce_final['activeTier']})",
            flush=True,
        )

        # ---------------------------------------------------------------------
        # 6. Interactive HUD Page Capture, Fallback H4d Link & Zero-Leak Dispose
        # ---------------------------------------------------------------------
        print("[H5b-Stage2] (6/6) Interactive HUD screenshot, fallback H4d link & zero-leak audit...", flush=True)
        ctx_hud = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_hud = ctx_hud.new_page()
        drv_hud = H5bPageDriver(p_hud, label="stage2_hud")
        hud_url = f"{h5b_base_url}?tier=tier3_local&tLocal=4.8&ringMode=RingAuto{atmo_qs}"
        hud_load_ms = drv_hud.goto_and_wait_ready(hud_url)
        drv_hud.wait_for_ring_ready(15000)
        drv_hud.render_now()
        p_hud.wait_for_timeout(150)

        fallback_href = p_hud.evaluate(
            "() => { const a = document.querySelector('a.fallback-link'); return a ? a.getAttribute('href') : null; }"
        )
        fallback_http = (
            check_http_status(f"http://127.0.0.1:{port}{fallback_href}")
            if isinstance(fallback_href, str) and fallback_href.startswith("/")
            else {"ok": False, "status": -1}
        )
        hud_png_path = FRAMES_DIR / "stage2_ui_hud_h5b.png"
        p_hud.screenshot(path=str(hud_png_path))
        saved_stage2_frames.append(str(hud_png_path))

        drv_hud.check_gl_error("stage2_hud_pre_dispose")
        dispose_records["interactive_hud"] = {**drv_hud.dispose_and_verify(), "hud_load_ms": hud_load_ms}
        error_records["interactive_hud"] = drv_hud.error_summary()
        p_hud.close()
        ctx_hud.close()

        hud_and_fallback_pass = (
            fallback_href == "/exp_elevator_h4d/web/index.html"
            and fallback_http["ok"] is True
            and hud_png_path.is_file()
        )
        gates["interactive_hud_and_h4d_fallback_link"] = hud_and_fallback_pass

        zero_leak_all_pages = all(
            d["before"]["totalHandles"] > 0
            and d["totalRemainingHandles"] == 0
            and d["activeRafCount"] == 0
            and d["zeroLeak"] is True
            for d in dispose_records.values()
        )
        zero_errors_all_pages = all(e["zero_unexpected_errors"] is True for e in error_records.values())
        gates["zero_leak_dispose_all_pages"] = zero_leak_all_pages
        gates["zero_unexpected_console_http_gl_errors"] = zero_errors_all_pages

        checks_elapsed_s = round(time.perf_counter() - t0, 2)
        checks_pass = all(gates.values())
        print(
            f"[H5b-Stage2] Checks (1-6) finished in {checks_elapsed_s:.2f}s -> "
            f"{'PASS' if checks_pass else 'FAIL'}",
            flush=True,
        )

        return sanitize_json({
            "checks_elapsed_s": checks_elapsed_s,
            "checks_pass": checks_pass,
            "port": port,
            "h4c_dir": str(h4c_dir) if h4c_dir else None,
            "h5_dir": str(h5_dir) if h5_dir else None,
            "atmo_gain_override": atmo_gain,
            "gates": gates,
            "environment": env_info,
            "progressive_4step_and_3round_reuse": {
                "step1_tier1_global_boot": step1_snap,
                "step2_tier2_approach": step2_snap,
                "step3_tier3_local_overview_t1p0": step3_snap,
                "step4_tier3_ring_auto_lazy_t4p8": step4_snap,
                "round_trips_3x": {
                    "baseline_handles": baseline_handles,
                    "baseline_gpu_bytes": baseline_gpu_bytes,
                    "peak_handles": peak_handles,
                    "peak_gpu_bytes": peak_gpu_bytes,
                    "post_3round_resident_handles": post_3round_gh["totalHandles"],
                    "post_3round_resident_gpu_bytes": post_3round_gh["totalGpuBytes"],
                    "all_reused": all_reused,
                    "zero_extra_download": zero_extra_dl_all_rounds,
                    "zero_handle_leak": no_handle_leak_3rounds,
                    "rounds": round_trip_records,
                },
                "pass": prog_pass,
            },
            "cold_start_direct_to_tier3_closeup": {
                "load_ms": cs_load_ms,
                "activeTier": tel_cs["activeTier"],
                "tLocal": tel_cs["t"],
                "ringStructLoaded": aud_cs["ringStructLoaded"],
                "ring0_effectiveWeight": (w_cs.get("ring_0") or {}).get("effectiveWeight", 0.0),
                "mean_luma": round(cs_luma, 2),
                "pass": coldstart_pass,
            },
            "mid_crossing_roundtrip": {
                "before_t": tel_mc_before["t"],
                "before_y": tel_mc_before["y"],
                "during_tier1_taskId": tel_mc_t1["transportTaskId"],
                "during_tier1_t": tel_mc_t1["t"],
                "during_tier1_y": tel_mc_t1["y"],
                "after_t": tel_mc_after["t"],
                "after_y": tel_mc_after["y"],
                "before_vs_after_diff": mc_diff,
                "liveClimberBodyCount_after": climber_cnt_after,
                "live_transport_clock_across_tier1": {
                    "start_t": 4.6,
                    "start_y": y_before_live,
                    "during_tier1_after_360ms_t": tel_live_t1["t"],
                    "returned_tier3_t": tel_live_t3["t"],
                    "returned_tier3_y": tel_live_t3["y"],
                    "liveClimberBodyCount": climber_cnt_live,
                },
                "pass": midcross_pass,
            },
            "post_docking_reverse_scrub": {
                "docked_hold_lock": {
                    "t9p2_vs_t9p6_max_rgb_diff": diff_92_96["max_rgb_diff"],
                    "t9p6_vs_t10p0_max_rgb_diff": diff_96_100["max_rgb_diff"],
                    "t9p6_y": fwd_meta[9.6]["y"],
                    "t9p6_v": fwd_meta[9.6]["v"],
                    "t9p6_brakeGapM": fwd_meta[9.6]["brakeGapM"],
                    "t9p6_phase": fwd_meta[9.6]["phase"],
                    "pass": dock_lock_ok,
                },
                "reverse_scrub_sequence": rev_results,
                "pass": dock_rev_pass,
            },
            "slow_network_and_ce_h5b1": {
                "slownet_hold_previous_frame": {
                    "simulatedDelayMs": 900,
                    "mid_pending_active": bool((tel_sn_mid.get("pendingLoadState") or {}).get("active")),
                    "mid_activeTier": tel_sn_mid["activeTier"],
                    "mid_vs_preclick_max_rgb_diff": diff_sn_hold["max_rgb_diff"],
                    "landed_activeTier": tel_sn_landed["activeTier"],
                    "landed_firstValidFrameWaitMs": nav_sn_done["firstValidFrameWaitMs"],
                    "landed_mean_luma": round(sn_landed_luma, 2),
                    "pass": sn_hold_ok,
                },
                "rapid_back_and_forth_abort": {
                    "abort_return_tier": abort_nav_res["activeTier"],
                    "late_tier3_abortedStale": stale_t3_res["abortedStale"],
                    "late_tier3_switched": stale_t3_res["switched"],
                    "final_activeTier": tel_ab_final["activeTier"],
                    "abortedStaleSwitches": rep_ab_final["abortedStaleSwitches"],
                    "staleHijackOccurred": rep_ab_final["staleHijackOccurred"],
                    "final_vs_t1_max_rgb_diff": diff_ab_final["max_rgb_diff"],
                    "pass": rapid_abort_ok,
                },
                "ce_h5b_1_stale_load_hijack": {
                    "ce_t3_staleHijack": ce_t3_res["staleHijack"],
                    "staleHijackOccurred": rep_ce_final["staleHijackOccurred"],
                    "staleHijackCount": rep_ce_final["staleHijackCount"],
                    "hijacked_final_activeTier": tel_ce_final["activeTier"],
                    "caught_automatically": ce_h5b1_caught,
                    "pass": ce_h5b1_caught,
                },
                "pass": slownet_and_ce_pass,
            },
            "ring_auto_safe_fallbacks": {
                "forbidden_fault_map_403": fault_map_403,
                "proto_hash_mismatch": {
                    "status": aud_proto_mis["ringStructStatus"],
                    "max_rgb_diff_vs_RingOff": diff_proto_mis["max_rgb_diff"],
                    "recovered_status": aud_proto_rest["ringStructStatus"],
                    "pass": proto_fb_ok,
                },
                "missing_ring_tex_404": {
                    "status": aud_miss["ringStructStatus"],
                    "loaded": aud_miss["ringStructLoaded"],
                    "max_rgb_diff_vs_RingOff": diff_miss["max_rgb_diff"],
                    "uncaught_page_errors_delta": pe_after - pe_before,
                    "recovered_status": aud_miss_rest["ringStructStatus"],
                    "pass": missing_fb_ok,
                },
                "pass": fallback_ring_pass,
            },
            "interactive_hud_and_fallback": {
                "hud_screenshot": str(hud_png_path),
                "fallback_h4d_href": fallback_href,
                "fallback_h4d_http": fallback_http,
                "pass": hud_and_fallback_pass,
            },
            "zero_leak_dispose": {
                "pages": dispose_records,
                "pass": zero_leak_all_pages,
            },
            "errors": {
                "pages": error_records,
                "pass": zero_errors_all_pages,
            },
            "saved_stage2_frames": saved_stage2_frames,
        })
    finally:
        browser.close()


# =============================================================================
# 6. Stage 2 Bench — Strict Matched Serial SwiftShader Benchmarks (1280x720)
# =============================================================================


def _run_serial_bench_case(
    drv: H5bPageDriver,
    patch: Dict[str, Any],
    warmup_frames: int = 2,
    rounds: int = 2,
    sample_frames: int = 5,
    wait_ring: bool = False,
) -> Dict[str, Any]:
    drv.set_state(patch)
    if wait_ring:
        drv.wait_for_ring_ready(15000)
        drv.render_now()

    return drv.page.evaluate(
        """([warmup, rounds, nFrames]) => {
            const p = window.__ELEVATOR_H5B__.player;
            const gl = p.gl;
            const px = new Uint8Array(4);

            for (let i = 0; i < warmup; i++) {
                p._shadowDirty = true;
                p._localShadowDirty = true;
                p.renderNow();
                gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
            }

            const allSamples = [];
            const roundMedians = [];
            let totalDrawsSum = 0, mainDrawsSum = 0, gShadSum = 0, lShadSum = 0, planetDrawsSum = 0, trisSum = 0;
            let lastTel = null;

            for (let r = 0; r < rounds; r++) {
                const rep = [];
                for (let i = 0; i < nFrames; i++) {
                    p._shadowDirty = true;
                    p._localShadowDirty = true;
                    const f0 = performance.now();
                    const tel = p.renderNow();
                    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
                    const dt = Number((performance.now() - f0).toFixed(3));
                    rep.push(dt);
                    allSamples.push(dt);
                    lastTel = tel;
                    if (tel) {
                        totalDrawsSum += tel.drawCalls || 0;
                        mainDrawsSum += tel.mainDraws || 0;
                        gShadSum += tel.globalShadowDraws || 0;
                        lShadSum += tel.localShadowDraws || 0;
                        planetDrawsSum += tel.planetDraws || 0;
                        trisSum += tel.triangles || 0;
                    }
                }
                const sr = rep.slice().sort((a, b) => a - b);
                const m = sr.length >> 1;
                const med = sr.length % 2 === 1 ? sr[m] : Number(((sr[m - 1] + sr[m]) * 0.5).toFixed(3));
                roundMedians.push(med);
            }

            const n = allSamples.length;
            const srt = allSamples.slice().sort((a, b) => a - b);
            const mid = n >> 1;
            const medianMs = n % 2 === 1 ? srt[mid] : Number(((srt[mid - 1] + srt[mid]) * 0.5).toFixed(3));
            const p95Ms = srt[Math.min(n - 1, Math.floor(0.95 * (n - 1)))];
            const meanMs = Number((allSamples.reduce((a, b) => a + b, 0) / Math.max(1, n)).toFixed(3));
            const audit = p.getRingStructAudit();
            const r0 = (audit.perRingTable || []).find((x) => x.id === 'ring_0');

            return {
                activeTier: lastTel ? lastTel.activeTier : null,
                displayMode: lastTel ? lastTel.displayMode : null,
                ringStructMode: lastTel ? lastTel.ringStructMode : null,
                ring0Weight: r0 ? Number(r0.effectiveWeight.toFixed(4)) : 0.0,
                totalDraws: lastTel ? lastTel.drawCalls : 0,
                mainDraws: lastTel ? lastTel.mainDraws : 0,
                globalShadowDraws: lastTel ? lastTel.globalShadowDraws : 0,
                localShadowDraws: lastTel ? lastTel.localShadowDraws : 0,
                planetDraws: lastTel ? lastTel.planetDraws : 0,
                triangles: Math.round(trisSum / Math.max(1, n)),
                medianMs,
                p95Ms,
                meanMs,
                estFpsMedian: Number((1000.0 / Math.max(0.01, medianMs)).toFixed(2)),
                roundMediansMs: roundMedians,
                samplesMs: allSamples,
                totalTimedFrames: n,
                avgTotalDraws: Number((totalDrawsSum / Math.max(1, n)).toFixed(2)),
                avgMainDraws: Number((mainDrawsSum / Math.max(1, n)).toFixed(2)),
                avgGlobalShadowDraws: Number((gShadSum / Math.max(1, n)).toFixed(2)),
                avgLocalShadowDraws: Number((lShadSum / Math.max(1, n)).toFixed(2)),
                avgPlanetDraws: Number((planetDrawsSum / Math.max(1, n)).toFixed(2)),
                hardware_gpu_fps: null,
                hardware_gpu_fps_note: "未测",
            };
        }""",
        [warmup_frames, rounds, sample_frames],
    )


def run_stage2_bench(
    pw: Playwright,
    h5b_base_url: str,
    atmo_gain: Optional[float],
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    print("[H5b-Stage2-Bench] Running strict matched serial SwiftShader benchmarks (1280x720, 2x5 frames)...", flush=True)
    atmo_qs = f"&atmoGain={atmo_gain}" if atmo_gain is not None else ""
    browser = pw.chromium.launch(headless=True, args=CHROMIUM_ARGS)
    try:
        ctx = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        page = ctx.new_page()
        drv = H5bPageDriver(page, label="stage2_bench")
        init_url = (
            f"{h5b_base_url}?headless=1&w=1280&h=720"
            f"&tier=tier1_global&tier1U=0.0&display=display_enhanced&ringMode=RingAuto{atmo_qs}"
        )
        cold_ms = drv.goto_and_wait_ready(init_url)
        env_info = collect_environment_info(drv, cold_ms)

        rows: List[Dict[str, Any]] = []

        # Row 1: Tier 1 Global L0 (tier1U=0.0, Display-Enhanced vs True Geometric)
        r1_disp = _run_serial_bench_case(
            drv, {"activeTier": "tier1_global", "tier1U": 0.0, "displayMode": "display_enhanced"}
        )
        r1_true = _run_serial_bench_case(
            drv, {"activeTier": "tier1_global", "tier1U": 0.0, "displayMode": "true_geometric"}
        )
        rows.append({
            "row_id": "tier1_global_u0_display_vs_true",
            "label": "Tier 1 Global L0 (u=0.0, Display-Enhanced vs True Geometric)",
            "resolution": "1280x720",
            "warmupFrames": 2,
            "rounds": 2,
            "sampleFramesPerRound": 5,
            "forceShadowRedraw": True,
            "syncMethod": "1x1 gl.readPixels barrier",
            "display_enhanced": r1_disp,
            "true_geometric": r1_true,
            "delta_display_vs_true_ms": round(r1_disp["medianMs"] - r1_true["medianMs"], 3),
            "hardware_gpu_fps": None,
            "hardware_gpu_fps_note": "未测",
        })
        print(f"  Row1 Tier1 u=0: Display={r1_disp['medianMs']:.1f}ms True={r1_true['medianMs']:.1f}ms draws={r1_disp['totalDraws']}", flush=True)

        # Row 2: Tier 2 Mid-Orbit (D=1800 m, Display-Enhanced vs True Geometric)
        r2_disp = _run_serial_bench_case(
            drv, {"activeTier": "tier2_approach", "tier2Preset": "key_1800m", "displayMode": "display_enhanced"}
        )
        r2_true = _run_serial_bench_case(
            drv, {"activeTier": "tier2_approach", "tier2Preset": "key_1800m", "displayMode": "true_geometric"}
        )
        rows.append({
            "row_id": "tier2_mid_1800m_display_vs_true",
            "label": "Tier 2 Mid-Orbit (D=1800m, Display-Enhanced vs True Geometric)",
            "resolution": "1280x720",
            "warmupFrames": 2,
            "rounds": 2,
            "sampleFramesPerRound": 5,
            "forceShadowRedraw": True,
            "syncMethod": "1x1 gl.readPixels barrier",
            "display_enhanced": r2_disp,
            "true_geometric": r2_true,
            "delta_display_vs_true_ms": round(r2_disp["medianMs"] - r2_true["medianMs"], 3),
            "hardware_gpu_fps": None,
            "hardware_gpu_fps_note": "未测",
        })
        print(f"  Row2 Tier2 1800m: Display={r2_disp['medianMs']:.1f}ms True={r2_true['medianMs']:.1f}ms draws={r2_disp['totalDraws']}", flush=True)

        # Row 3: Tier 2 Endpoint (D=841 m)
        r3_end = _run_serial_bench_case(
            drv, {"activeTier": "tier2_approach", "tier2Preset": "end_841m", "displayMode": "display_enhanced"}
        )
        rows.append({
            "row_id": "tier2_end_841m",
            "label": "Tier 2 Mid-Orbit Endpoint (D=841m)",
            "resolution": "1280x720",
            "warmupFrames": 2,
            "rounds": 2,
            "sampleFramesPerRound": 5,
            "forceShadowRedraw": True,
            "syncMethod": "1x1 gl.readPixels barrier",
            "result": r3_end,
            "hardware_gpu_fps": None,
            "hardware_gpu_fps_note": "未测",
        })
        print(f"  Row3 Tier2 841m: {r3_end['medianMs']:.1f}ms draws={r3_end['totalDraws']}", flush=True)

        # Row 4: Tier 3 Local Overview (t_local=1.0 s, RingAuto, w=0)
        r4_ov = _run_serial_bench_case(
            drv,
            {
                "activeTier": "tier3_local",
                "tLocal": 1.0,
                "camera": "cam_scale_tracking_10s",
                "ringStructMode": "RingAuto",
            },
            wait_ring=False,
        )
        rows.append({
            "row_id": "tier3_overview_t1p0_ringauto",
            "label": "Tier 3 Local Overview (t=1.0s, RingAuto, w=0)",
            "resolution": "1280x720",
            "warmupFrames": 2,
            "rounds": 2,
            "sampleFramesPerRound": 5,
            "forceShadowRedraw": True,
            "syncMethod": "1x1 gl.readPixels barrier",
            "result": r4_ov,
            "hardware_gpu_fps": None,
            "hardware_gpu_fps_note": "未测",
        })
        print(f"  Row4 Tier3 t=1.0s: {r4_ov['medianMs']:.1f}ms draws={r4_ov['totalDraws']} r0w={r4_ov['ring0Weight']}", flush=True)

        # Row 5: Tier 3 Local Crossing (t_local=4.8 s, RingOff vs RingAuto w=1.0)
        r5_auto = _run_serial_bench_case(
            drv,
            {
                "activeTier": "tier3_local",
                "tLocal": 4.8,
                "camera": "cam_scale_tracking_10s",
                "ringStructMode": "RingAuto",
            },
            wait_ring=True,
        )
        r5_off = _run_serial_bench_case(
            drv,
            {
                "activeTier": "tier3_local",
                "tLocal": 4.8,
                "camera": "cam_scale_tracking_10s",
                "ringStructMode": "RingOff",
            },
            wait_ring=False,
        )
        delta_r5_ms = round(r5_auto["medianMs"] - r5_off["medianMs"], 3)
        delta_r5_pct = round(100.0 * delta_r5_ms / max(0.001, r5_off["medianMs"]), 2)
        rows.append({
            "row_id": "tier3_crossing_t4p8_ringoff_vs_ringauto",
            "label": "Tier 3 Local Crossing (t=4.8s, RingOff vs RingAuto w=1.0)",
            "resolution": "1280x720",
            "warmupFrames": 2,
            "rounds": 2,
            "sampleFramesPerRound": 5,
            "forceShadowRedraw": True,
            "syncMethod": "1x1 gl.readPixels barrier",
            "RingOff": r5_off,
            "RingAuto": r5_auto,
            "delta_auto_vs_off_ms": delta_r5_ms,
            "delta_auto_vs_off_pct": delta_r5_pct,
            "hardware_gpu_fps": None,
            "hardware_gpu_fps_note": "未测",
        })
        print(
            f"  Row5 Tier3 t=4.8s: RingOff={r5_off['medianMs']:.1f}ms RingAuto={r5_auto['medianMs']:.1f}ms "
            f"(delta={delta_r5_ms:+.1f}ms / {delta_r5_pct:+.1f}%) draws={r5_off['totalDraws']}/{r5_auto['totalDraws']}",
            flush=True,
        )

        # Row 6: Tier 3 Local Docked (t_local=9.6 s, RingAuto)
        r6_dock = _run_serial_bench_case(
            drv,
            {
                "activeTier": "tier3_local",
                "tLocal": 9.6,
                "camera": "cam_scale_tracking_10s",
                "ringStructMode": "RingAuto",
            },
            wait_ring=True,
        )
        rows.append({
            "row_id": "tier3_docked_t9p6_ringauto",
            "label": "Tier 3 Local Docked (t=9.6s, RingAuto)",
            "resolution": "1280x720",
            "warmupFrames": 2,
            "rounds": 2,
            "sampleFramesPerRound": 5,
            "forceShadowRedraw": True,
            "syncMethod": "1x1 gl.readPixels barrier",
            "result": r6_dock,
            "hardware_gpu_fps": None,
            "hardware_gpu_fps_note": "未测",
        })
        print(f"  Row6 Tier3 t=9.6s: {r6_dock['medianMs']:.1f}ms draws={r6_dock['totalDraws']}", flush=True)

        matched_draws_pass = (
            r1_disp["totalDraws"] == r1_true["totalDraws"]
            and r2_disp["totalDraws"] == r2_true["totalDraws"]
            and r5_auto["mainDraws"] == r5_off["mainDraws"]
            and r5_auto["globalShadowDraws"] == r5_off["globalShadowDraws"]
            and r5_auto["localShadowDraws"] == r5_off["localShadowDraws"]
            and r5_auto["ring0Weight"] >= 0.99
            and r4_ov["ring0Weight"] == 0.0
        )

        drv.check_gl_error("stage2_bench_pre_dispose")
        disp_bench = drv.dispose_and_verify()
        err_bench = drv.error_summary()
        page.close()
        ctx.close()

        bench_elapsed_s = round(time.perf_counter() - t0, 2)
        return sanitize_json({
            "bench_elapsed_s": bench_elapsed_s,
            "environment": env_info,
            "backend_class": "software_webgl2_swiftshader_only",
            "hardware_gpu_fps": None,
            "hardware_gpu_fps_note": "未测",
            "rows": rows,
            "matched_draws_pass": matched_draws_pass,
            "dispose": disp_bench,
            "errors": err_bench,
        })
    finally:
        browser.close()


def assemble_stage2_report(
    checks_data: Dict[str, Any],
    bench_data: Dict[str, Any],
    port: int,
    h4c_dir: Optional[Path],
    h5_dir: Optional[Path],
    atmo_gain: Optional[float],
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
    gates["zero_leak_dispose_all_pages"] = bool(
        gates["zero_leak_dispose_all_pages"] and bench_data["dispose"]["zeroLeak"]
    )
    gates["zero_unexpected_console_http_gl_errors"] = bool(
        gates["zero_unexpected_console_http_gl_errors"] and bench_data["errors"]["zero_unexpected_errors"]
    )

    stage2_pass = all(gates.values())
    overall_pass = stage2_pass and (
        s1_merged["stage1_pass"] if isinstance(s1_merged, dict) and "stage1_pass" in s1_merged else True
    )
    elapsed_s = round(float(checks_data["checks_elapsed_s"]) + float(bench_data["bench_elapsed_s"]), 2)

    report = sanitize_json({
        "schema_version": "1.0.0",
        "experiment_id": "H5B_ORBIT_TO_RING_REALTIME_PLAYER",
        "task_id": "04-H5b-OrbitPlayer",
        "port": port,
        "h4c_dir": str(h4c_dir) if h4c_dir else None,
        "h5_dir": str(h5_dir) if h5_dir else None,
        "atmo_gain_override": atmo_gain,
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
            "gates": s1_merged.get("gates") if isinstance(s1_merged, dict) else None,
            "cut_continuity": s1_merged.get("cut_continuity") if isinstance(s1_merged, dict) else None,
            "true_vs_display_diff": s1_merged.get("true_vs_display_diff") if isinstance(s1_merged, dict) else None,
            "report_path": str(STAGE1_REPORT_PATH) if STAGE1_REPORT_PATH.exists() else None,
        },
        "progressive_4step_and_3round_reuse": checks_data["progressive_4step_and_3round_reuse"],
        "cold_start_direct_to_tier3_closeup": checks_data["cold_start_direct_to_tier3_closeup"],
        "mid_crossing_roundtrip": checks_data["mid_crossing_roundtrip"],
        "post_docking_reverse_scrub": checks_data["post_docking_reverse_scrub"],
        "slow_network_and_ce_h5b1": checks_data["slow_network_and_ce_h5b1"],
        "ring_auto_safe_fallbacks": checks_data["ring_auto_safe_fallbacks"],
        "interactive_hud_and_fallback": checks_data["interactive_hud_and_fallback"],
        "strict_matched_serial_benchmarks": {
            "backend_class": bench_data["backend_class"],
            "hardware_gpu_fps": None,
            "hardware_gpu_fps_note": "未测",
            "rows": bench_data["rows"],
            "matched_draws_pass": bench_data["matched_draws_pass"],
        },
        "zero_leak_dispose": {
            "pages": {**checks_data["zero_leak_dispose"]["pages"], "stage2_bench": bench_data["dispose"]},
            "pass": gates["zero_leak_dispose_all_pages"],
        },
        "errors": {
            "pages": {**checks_data["errors"]["pages"], "stage2_bench": bench_data["errors"]},
            "pass": gates["zero_unexpected_console_http_gl_errors"],
        },
        "saved_stage2_frames": checks_data["saved_stage2_frames"],
    })

    EVAL_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVAL_REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(f"\n=== H5b Stage 2 Summary ({elapsed_s:.2f}s) ===", flush=True)
    for k, v in gates.items():
        print(f"  [{'PASS' if v else 'FAIL'}] {k}", flush=True)
    print(f"  STAGE 2 OVERALL: {'PASS' if overall_pass else 'FAIL'} -> {EVAL_REPORT_PATH}", flush=True)
    return report, overall_pass


# =============================================================================
# 7. CLI Entry Point
# =============================================================================


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Starfire H5b Automated WebGL2 Evaluation, Continuity & Stress-QA Suite"
    )
    ap.add_argument(
        "--phase",
        choices=("stage1", "stage2", "stage2_checks", "stage2_bench", "all"),
        default="all",
        help="Execution phase (default: all)",
    )
    ap.add_argument(
        "--port",
        type=int,
        default=8164,
        help="Local HTTP port for exp_elevator_h5b/web/serve.py (default: 8164)",
    )
    ap.add_argument(
        "--h4c-dir",
        default=None,
        help="Optional read-only exp_elevator_h4c path (auto-discovered matching serve.py if omitted)",
    )
    ap.add_argument(
        "--h5-dir",
        default=None,
        help="Optional read-only exp_elevator_h5 path (auto-discovered matching serve.py if omitted)",
    )
    ap.add_argument(
        "--atmo-gain",
        type=float,
        default=None,
        help="Optional float passed via ?atmoGain= for atmosphere calibration",
    )
    args = ap.parse_args()

    h4c_dir = resolve_h4c_dir(args.h4c_dir)
    h5_dir = resolve_h5_dir(args.h5_dir)
    server_proc = start_local_server(args.port, h4c_dir=h4c_dir, h5_dir=h5_dir)
    h5b_base_url = f"http://127.0.0.1:{args.port}/exp_elevator_h5b/web/index.html"

    try:
        with sync_playwright() as pw:
            s1_report: Optional[Dict[str, Any]] = None
            s1_ok = True
            s2_ok = True

            if args.phase in ("stage1", "all"):
                s1_report, s1_ok = run_stage1(
                    pw, h5b_base_url, args.port, h4c_dir, h5_dir, args.atmo_gain
                )

            if args.phase in ("stage2", "all"):
                checks_data = run_stage2_checks(
                    pw, h5b_base_url, args.port, h4c_dir, h5_dir, args.atmo_gain
                )
                bench_data = run_stage2_bench(pw, h5b_base_url, args.atmo_gain)
                _, s2_ok = assemble_stage2_report(
                    checks_data, bench_data, args.port, h4c_dir, h5_dir, args.atmo_gain, s1_report
                )
            elif args.phase == "stage2_checks":
                checks_data = run_stage2_checks(
                    pw, h5b_base_url, args.port, h4c_dir, h5_dir, args.atmo_gain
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
                bench_data = run_stage2_bench(pw, h5b_base_url, args.atmo_gain)
                _, s2_ok = assemble_stage2_report(
                    checks_data, bench_data, args.port, h4c_dir, h5_dir, args.atmo_gain, None
                )
                try:
                    STAGE2_CHECKS_CACHE_PATH.unlink()
                except OSError:
                    pass

            return 0 if (s1_ok and s2_ok) else 1
    finally:
        if server_proc.poll() is None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server_proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
