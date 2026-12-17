#!/usr/bin/env python3
"""
Starfire Experiment H9 (04-H9-DysonStyleEAlignAndSpaceUnified) — Automated Verification
& Solo Unified 8-Scene GPU Benchmark Harness.

Verifies:
  1. Dyson H9 Style E Scale Tiers (S1 512 / S2 2,048 / S3 8,192) across Views A/B/C with
     hard budgets (drawCalls <= 8, maxTextureUnitsUsed <= 16, gl.getError() == 0), localized
     single-sector gl.bufferSubData (24,576 B in S2, 32,784 B in S3, 0 B untouched sectors,
     0 VBO/VAO rebuilds), and CE-H8-2 naive VBO rebuild leak detection + cleanup.
  2. Far View A (8,192 instances) LOD 2 merged hex-band + guide-rings vs full LOD 0 geometry
     (>= 10x triangle reduction), 24-frame orbital rotation temporal shimmer audit (healthy
     Laplacian RMS <= 10.0 AND CE-H8-1 ratio >= 10.0x) saved to h9_shimmer_temporal_audit.json,
     and 3-way Style E alignment metrics (H8 Old vs H9 New vs H8b Benchmark) saved to
     h9_style_e_alignment_metrics.json.
  3. Coast H5e + H8b fixed H6b Shot 2 +8.0 m lossless hot-swap (SHA-256 b529a763...), live A/B
     toggle against legacy H6b (SHA-256 ce204e60...) with zero handle growth, quantitative deck
     restoration vs outside-perimeter zero-leakage check, and H7 live climber launch composite.
  4. Unified Hub stale scene-switch navigationToken guard, 3 FULL cross-scene round-trips
     (Coast <-> Dyson) verifying strict zero-leak teardown on EVERY transition and zero handle
     growth from Round 1 to Round 3, interactive HUD captures, untouched H5e & H8 fallback HTTP
     200 links, and forbidden H4c fault-map HTTP 403 guard.
  5. Solo ?bench=1 8-scene dual-methodology GPU benchmark (2 Coast + 6 Dyson + 5-shader cold
     compile + single-sector gl.bufferSubData micro-benchmark + forward-compatible
     h5c_gpu_bench_report_v1 JSON).

Pure Python 3.12 + Playwright + Pillow (ZERO numpy/scipy dependency).
Strictly operates inside exp_space_h9/ without modifying any upstream directories.

CLI:
  --phase checks : Runs checks 1..4, writes deliverables/h9_shimmer_temporal_audit.json,
                   deliverables/h9_style_e_alignment_metrics.json, 15 PNGs under
                   deliverables/frames/, and temporary deliverables/_h9_checks_cache.json.
  --phase bench  : Runs SOLO ?bench=1&w=1280&h=720&benchFrames=6&syncRounds=2&syncFrames=5
                   (zero Playwright polling perturbation, 600000 ms timeout), captures
                   h9_ui_hud_unified_bench_8scene.png, writes deliverables/h9_gpu_bench_swiftshader.json,
                   merges _h9_checks_cache.json into deliverables/h9_eval_report.json, and removes
                   _h9_checks_cache.json.
  --phase all    : Runs checks then bench and writes all deliverables (default).
"""

from __future__ import annotations

import argparse
import base64
import importlib.metadata
import io
import json
import math
import platform
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat
from playwright.sync_api import Page, Playwright, sync_playwright

ROOT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[2]
DELIVERABLES_DIR = ROOT_DIR / "deliverables"
FRAMES_DIR = DELIVERABLES_DIR / "frames"
CHECKS_CACHE_PATH = DELIVERABLES_DIR / "_h9_checks_cache.json"
SHIMMER_AUDIT_PATH = DELIVERABLES_DIR / "h9_shimmer_temporal_audit.json"
STYLE_E_METRICS_PATH = DELIVERABLES_DIR / "h9_style_e_alignment_metrics.json"
BENCH_JSON_PATH = DELIVERABLES_DIR / "h9_gpu_bench_swiftshader.json"
EVAL_REPORT_PATH = DELIVERABLES_DIR / "h9_eval_report.json"
SPEC_PATH = ROOT_DIR / "h9_space_unified_spec.json"
SERVE_SCRIPT = ROOT_DIR / "web" / "serve.py"

# Read-only reference paths (zero copies!)
H8_VIEW_A_REF = REPO_ROOT / "exp_dyson_h8" / "deliverables" / "frames" / "h8_viewA_far_8192_lodOn.png"
H8_VIEW_C_REF = REPO_ROOT / "exp_dyson_h8" / "deliverables" / "frames" / "h8_viewC_hero_closeup.png"

UPSTREAM_REFS_ROOT = REPO_ROOT.parent / "upstream_refs"
H8B_SHOT1_REF = (
    UPSTREAM_REFS_ROOT
    / "h8b_61665ad"
    / "exp_dyson_h8b"
    / "exchange"
    / "dyson_h8b_v1"
    / "media"
    / "dyson_stills"
    / "h8b_shot1_tierC_controlledF2_1080p.png"
)
H8B_SHOT2_REF = (
    UPSTREAM_REFS_ROOT
    / "h8b_61665ad"
    / "exp_dyson_h8b"
    / "exchange"
    / "dyson_h8b_v1"
    / "media"
    / "dyson_stills"
    / "h8b_shot2_tierC_controlledF2_720p.png"
)
H8B_FIXED_COAST_REF = (
    UPSTREAM_REFS_ROOT
    / "h8b_61665ad"
    / "exp_dyson_h8b"
    / "exchange"
    / "dyson_h8b_v1"
    / "media"
    / "h6b_shot2_fix"
    / "h6b_shot2_tierC_localEdit_deckUp8m_fixed_720p.png"
)
H6B_LEGACY_COAST_REF = (
    UPSTREAM_REFS_ROOT
    / "h6b_3fce90c"
    / "exp_elevator_h6b"
    / "exchange"
    / "elevator_h6b_v1"
    / "media"
    / "frames"
    / "h6b_shot2_tierC_localEdit_deckUp8m_720p.png"
)

EXPECTED_H8B_FIXED_SHA256 = "b529a763f85b0cf0e2d82cd0b51c1f4615113eda9dcb81d1297c3bc085a544f2"
EXPECTED_H8B_FIXED_BYTES = 1744808
EXPECTED_H6B_LEGACY_SHA256 = "ce204e605ea238d16174179d974b1549515129ea1357e4c7511b261a9e84ff64"
EXPECTED_H6B_LEGACY_BYTES = 1726787

CHROMIUM_ARGS = [
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-webgl",
    "--enable-unsafe-swiftshader",
    "--ignore-gpu-blocklist",
    "--no-sandbox",
    "--disable-dev-shm-usage",
]

EXPECTED_BENCH_SCENARIOS = (
    "coast_h5e_fixed_h6b_still",
    "coast_h5e_h7_live_launch",
    "dyson_h9_s1_512_viewB",
    "dyson_h9_s2_2048_viewB",
    "dyson_h9_s3_8192_viewA_lodOff",
    "dyson_h9_s3_8192_viewA_lodOn",
    "dyson_h9_s3_8192_viewB_lodAuto",
    "dyson_h9_s3_8192_viewC_hero",
)

EXPECTED_SAVED_FRAMES = (
    "h9_dyson_viewB_mid_s1_512.png",
    "h9_dyson_viewB_mid_s2_2048.png",
    "h9_dyson_viewB_mid_s3_8192.png",
    "h9_dyson_viewC_hero_closeup.png",
    "h9_dyson_viewB_mid_sector3_build50pct.png",
    "h9_dyson_viewB_mid_sector0_ceramic_swap.png",
    "h9_dyson_viewC_hero_ceramic_variant.png",
    "h9_dyson_viewA_far_8192_lodOn.png",
    "h9_dyson_viewA_far_8192_lodOff.png",
    "h9_dyson_viewA_ce_h8_1_shimmer_noAA.png",
    "h9_coast_shot2_deckUp8m_fixed_h8b.png",
    "h9_coast_shot2_deckUp8m_legacy_h6b.png",
    "h9_coast_h7_live_launch_mid.png",
    "h9_ui_hud_dyson_viewA.png",
    "h9_ui_hud_coast_fixed_h6b.png",
    "h9_ui_hud_unified_bench_8scene.png",
)

# High-pass 3x3 Laplacian filter (centered at 128, scaled by 1/4 so +/-512 fits cleanly in uint8)
LAPLACIAN_3X3_KERNEL = ImageFilter.Kernel(
    size=(3, 3),
    kernel=(0, -1, 0, -1, 4, -1, 0, -1, 0),
    scale=4,
    offset=128,
)


# =============================================================================
# 1. Safe Value Checks, JSON Helpers & Pure-Pillow Image Analysis
# =============================================================================


def is_exact_zero(val: Any) -> bool:
    """Strictly check val == 0 without falsy-zero traps (None and bool return False)."""
    if val is None or isinstance(val, bool):
        return False
    return int(val) == 0


def int_field(d: Optional[Dict[str, Any]], key: str) -> Optional[int]:
    """Return int(d[key]) if present and non-null, else None (never conflating 0 with missing)."""
    if not isinstance(d, dict) or key not in d:
        return None
    v = d[key]
    if v is None or isinstance(v, bool):
        return None
    return int(v)


def float_field(d: Optional[Dict[str, Any]], key: str) -> Optional[float]:
    if not isinstance(d, dict) or key not in d:
        return None
    v = d[key]
    if v is None or isinstance(v, bool):
        return None
    fv = float(v)
    if math.isnan(fv) or math.isinf(fv):
        return None
    return fv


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


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(sanitize_json(payload), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def round2(v: Any) -> float:
    return round(float(v if v is not None else 0.0), 2)


def round3(v: Any) -> float:
    return round(float(v if v is not None else 0.0), 3)


def round4(v: Any) -> float:
    return round(float(v if v is not None else 0.0), 4)


def decode_data_url_to_rgb(data_url: str) -> Image.Image:
    prefix = "base64,"
    idx = data_url.find(prefix)
    if idx < 0:
        raise ValueError("Invalid canvas data URL (missing base64 payload)")
    raw = base64.b64decode(data_url[idx + len(prefix) :])
    with Image.open(io.BytesIO(raw)) as im:
        return im.convert("RGB")


def save_rgb_png(img: Image.Image, filename: str) -> Path:
    from PIL.PngImagePlugin import PngInfo

    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    out = FRAMES_DIR / filename
    meta = PngInfo()
    meta.add_text("Software", "Starfire-H9-Live-WebGL2-Capture")
    meta.add_text("Frame", filename)
    img.convert("RGB").save(out, format="PNG", pnginfo=meta)
    return out


def compute_image_diff(img_a: Image.Image, img_b: Image.Image) -> Dict[str, Any]:
    if img_a.size != img_b.size:
        raise ValueError(f"Image size mismatch: {img_a.size} vs {img_b.size}")
    diff = ImageChops.difference(img_a, img_b)
    max_rgb_diff = int(max(mx for _, mx in diff.getextrema()))
    mae = float(sum(ImageStat.Stat(diff).mean) / 3.0)
    r, g, b = diff.split()
    max_ch = ImageChops.lighter(ImageChops.lighter(r, g), b)
    hist = max_ch.histogram()
    total_px = img_a.width * img_a.height
    return {
        "width": img_a.width,
        "height": img_a.height,
        "total_pixels": total_px,
        "mae": round(mae, 6),
        "max_rgb_diff": max_rgb_diff,
        "diff_px_gt0": int(sum(hist[1:])),
        "diff_px_gt10": int(sum(hist[11:])),
        "diff_px_gt20": int(sum(hist[21:])),
        "diff_pct_gt10": round4((sum(hist[11:]) / max(1, total_px)) * 100.0),
        "diff_pct_gt20": round4((sum(hist[21:]) / max(1, total_px)) * 100.0),
    }


def compute_masked_diff(img_a: Image.Image, img_b: Image.Image, mask_l: Image.Image) -> Dict[str, Any]:
    if img_a.size != img_b.size or img_a.size != mask_l.size:
        raise ValueError("Image/mask size mismatch in compute_masked_diff")
    diff = ImageChops.difference(img_a, img_b)
    black = Image.new("RGB", img_a.size, (0, 0, 0))
    masked = ImageChops.composite(diff, black, mask_l)
    active_px = int(sum(mask_l.histogram()[1:]))
    total_px = img_a.width * img_a.height
    if active_px <= 0:
        return {
            "mask_pixels": 0,
            "mae": 0.0,
            "max_rgb_diff": 0,
            "diff_px_gt0": 0,
            "diff_px_gt10": 0,
            "diff_px_gt20": 0,
            "diff_pct_gt20": 0.0,
        }
    scale = total_px / active_px
    mae = (sum(ImageStat.Stat(masked).mean) / 3.0) * scale
    max_rgb_diff = int(max(mx for _, mx in masked.getextrema()))
    r, g, b = masked.split()
    max_ch = ImageChops.lighter(ImageChops.lighter(r, g), b)
    hist = max_ch.histogram()
    gt20 = int(sum(hist[21:]))
    return {
        "mask_pixels": active_px,
        "mae": round(mae, 6),
        "max_rgb_diff": max_rgb_diff,
        "diff_px_gt0": int(sum(hist[1:])),
        "diff_px_gt10": int(sum(hist[11:])),
        "diff_px_gt20": gt20,
        "diff_pct_gt20": round4((gt20 / active_px) * 100.0),
    }


def build_h9_view_a_shimmer_mask(ref_rgb: Image.Image) -> Tuple[Image.Image, Dict[str, Any]]:
    """
    Build a dynamic full-frame Dyson shimmer evaluation mask for H9 View A (1280x720):
      - Automatically detects the bright left-of-center Star photosphere disk (L > 225)
        and excludes ONLY the solar core disk (+12 px halo margin) + 4 px canvas edge border.
      - Keeps 100% of ALL 4 sweeping H9 orbital bands (including Band_D_PolarP52 at +52 deg)
        and right-side negative space inside the evaluation mask so polar-band shimmer is
        honestly measured without any hardcoded center assumptions!
    """
    w, h = ref_rgb.size
    r_ch, g_ch, b_ch = ref_rgb.split()
    m_r = r_ch.point(lambda x: 255 if x >= 252 else 0)
    m_g = g_ch.point(lambda x: 255 if x >= 236 else 0)
    m_b = b_ch.point(lambda x: 255 if x >= 175 else 0)
    core_mask = ImageChops.darker(ImageChops.darker(m_r, m_g), m_b)
    # Restrict core bbox search to central-left solar zone (excludes any bright far-right glint)
    zone_mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(zone_mask).rectangle((int(w * 0.25), int(h * 0.20), int(w * 0.62), int(h * 0.80)), fill=255)
    core_mask = ImageChops.darker(core_mask, zone_mask)
    core_bbox = core_mask.getbbox()

    eval_mask = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(eval_mask)
    # Include full frame minus 4 px border (clean 3x3 Laplacian boundary)
    draw.rectangle((4, 4, w - 5, h - 5), fill=255)

    star_info: Dict[str, Any] = {
        "detected": False,
        "core_bbox": None,
        "excluded_circle_xyr": None,
    }
    if core_bbox is not None:
        x0, y0, x1, y1 = core_bbox
        bw = x1 - x0
        bh = y1 - y0
        cx = int(round((x0 + x1) * 0.5))
        cy = int(round((y0 + y1) * 0.5))
        rad = min(max(bw, bh) // 2 + 12, 125)
        draw.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=0)
        star_info = {
            "detected": True,
            "core_bbox": [x0, y0, x1, y1],
            "excluded_circle_xyr": [cx, cy, rad],
        }

    eval_px = int(sum(eval_mask.histogram()[1:]))
    star_info["eval_mask_pixels"] = eval_px
    star_info["frame_pixels"] = w * h
    return eval_mask, star_info


def compute_temporal_shimmer_metrics(
    frames_rgb: Sequence[Image.Image],
    eval_mask: Image.Image,
    eval_px: int,
) -> Dict[str, Any]:
    """
    Compute consecutive-frame high-frequency temporal shimmer metrics across N orbital frames
    strictly inside `eval_mask` (pure Pillow C ops, ZERO numpy dependency):
      - `mean_abs_frame_diff`: mean |RGB_{t+1} - RGB_t| over masked pixels
      - `high_freq_laplacian_diff_rms`: RMS of |Laplacian(L_{t+1} - L_t)| over masked pixels
      - `flicker_px_gt20_pct`: % of masked pixels jumping > 20 RGB levels between frames
      - `peak_px_diff`: max per-pixel RGB channel jump across all pairs
    """
    if len(frames_rgb) < 2:
        raise ValueError("Need at least 2 frames for temporal shimmer analysis")

    w, h = frames_rgb[0].size
    total_px = w * h
    area_scale = total_px / max(1, eval_px)
    rms_scale = math.sqrt(area_scale)

    black_rgb = Image.new("RGB", (w, h), (0, 0, 0))
    black_l = Image.new("L", (w, h), 0)

    hf_frames = [im.convert("L").filter(LAPLACIAN_3X3_KERNEL) for im in frames_rgb]

    pair_metrics: List[Dict[str, Any]] = []
    sum_mean_abs = 0.0
    sum_lap_rms = 0.0
    sum_flicker_pct = 0.0
    max_lap_rms = 0.0
    max_flicker_pct = 0.0
    peak_px_diff = 0

    for idx in range(len(frames_rgb) - 1):
        diff_rgb = ImageChops.difference(frames_rgb[idx], frames_rgb[idx + 1])
        masked_diff = ImageChops.composite(diff_rgb, black_rgb, eval_mask)
        mean_abs = (sum(ImageStat.Stat(masked_diff).mean) / 3.0) * area_scale

        r, g, b = masked_diff.split()
        max_ch = ImageChops.lighter(ImageChops.lighter(r, g), b)
        hist = max_ch.histogram()
        pair_peak = 0
        for lvl in range(255, 0, -1):
            if hist[lvl] > 0:
                pair_peak = lvl
                break
        if pair_peak > peak_px_diff:
            peak_px_diff = pair_peak

        gt20_px = int(sum(hist[21:]))
        flicker_pct = (gt20_px / max(1, eval_px)) * 100.0

        hf_diff = ImageChops.difference(hf_frames[idx], hf_frames[idx + 1])
        masked_hf_diff = ImageChops.composite(hf_diff, black_l, eval_mask)
        lap_rms = ImageStat.Stat(masked_hf_diff).rms[0] * rms_scale * 4.0

        sum_mean_abs += mean_abs
        sum_lap_rms += lap_rms
        sum_flicker_pct += flicker_pct
        if lap_rms > max_lap_rms:
            max_lap_rms = lap_rms
        if flicker_pct > max_flicker_pct:
            max_flicker_pct = flicker_pct

        pair_metrics.append({
            "pair_index": idx,
            "mean_abs_frame_diff": round4(mean_abs),
            "high_freq_laplacian_diff_rms": round4(lap_rms),
            "flicker_px_gt20_pct": round4(flicker_pct),
            "peak_px_diff": int(pair_peak),
        })

    n_pairs = len(pair_metrics)
    return {
        "frame_count": len(frames_rgb),
        "pair_count": n_pairs,
        "eval_mask_pixels": eval_px,
        "mean_abs_frame_diff": round4(sum_mean_abs / n_pairs),
        "high_freq_laplacian_diff_rms": round4(sum_lap_rms / n_pairs),
        "max_pair_laplacian_diff_rms": round4(max_lap_rms),
        "flicker_px_gt20_pct": round4(sum_flicker_pct / n_pairs),
        "max_pair_flicker_px_gt20_pct": round4(max_flicker_pct),
        "peak_px_diff": int(peak_px_diff),
        "per_pair": pair_metrics,
    }


def compute_style_e_color_metrics(img_rgb: Image.Image) -> Dict[str, Any]:
    """
    Compute Style E alignment metrics at full resolution using pure Pillow C ops:
      - Prussian-blue cosmic negative space ratio: `B > R + 12` AND `L < 85`
      - Warm-gold pixel ratio: `R > B + 25` AND `R > 110`
      - Bone-white ceramic ratio: `L > 155` AND `|R - B| <= 38` AND `R >= 140`
      - Mean RGB, mean luminance, warm-vs-cool hue contrast, left vs right third balance
    """
    im = img_rgb.convert("RGB")
    w, h = im.size
    total_px = max(1, w * h)

    r, g, b = im.split()
    luma = im.convert("L")

    # 1. Prussian-blue cosmic negative space: B > R + 12 and L < 85
    b_minus_r = ImageChops.subtract(b, r)
    cond_br = b_minus_r.point(lambda x: 255 if x > 12 else 0)
    cond_dark = luma.point(lambda x: 255 if x < 85 else 0)
    prussian_mask = ImageChops.darker(cond_br, cond_dark)
    prussian_px = int(prussian_mask.histogram()[255])

    # 2. Warm-gold solar & collector sails: R > B + 25 and R > 110
    r_minus_b = ImageChops.subtract(r, b)
    cond_rb = r_minus_b.point(lambda x: 255 if x > 25 else 0)
    cond_r_hi = r.point(lambda x: 255 if x > 110 else 0)
    warm_gold_mask = ImageChops.darker(cond_rb, cond_r_hi)
    warm_gold_px = int(warm_gold_mask.histogram()[255])

    # 3. Bone-white ceramic structural rings: L > 155 and |R - B| <= 38 and R >= 140
    abs_rb = ImageChops.difference(r, b)
    cond_low_sat = abs_rb.point(lambda x: 255 if x <= 38 else 0)
    cond_bright = luma.point(lambda x: 255 if x > 155 else 0)
    cond_r_cer = r.point(lambda x: 255 if x >= 140 else 0)
    ceramic_mask = ImageChops.darker(ImageChops.darker(cond_low_sat, cond_bright), cond_r_cer)
    ceramic_px = int(ceramic_mask.histogram()[255])

    mean_r, mean_g, mean_b = ImageStat.Stat(im).mean
    mean_luma = ImageStat.Stat(luma).mean[0]

    # Left-third vs right-third luminance (quantifies H8b Shot 1 rule-of-thirds star placement!)
    third_w = max(1, w // 3)
    left_third_luma = ImageStat.Stat(luma.crop((0, 0, third_w, h))).mean[0]
    right_third_luma = ImageStat.Stat(luma.crop((w - third_w, 0, w, h))).mean[0]

    # Warm-vs-cool hue contrast: mean(R-B) on warm pixels minus mean(R-B) on prussian cool pixels
    black_l = Image.new("L", (w, h), 0)
    warm_rb_mean = 0.0
    if warm_gold_px > 0:
        w_rb_img = ImageChops.composite(r_minus_b, black_l, warm_gold_mask)
        warm_rb_mean = ImageStat.Stat(w_rb_img).mean[0] * (total_px / warm_gold_px)
    cool_br_mean = 0.0
    if prussian_px > 0:
        c_br_img = ImageChops.composite(b_minus_r, black_l, prussian_mask)
        cool_br_mean = ImageStat.Stat(c_br_img).mean[0] * (total_px / prussian_px)

    return {
        "resolution": f"{w}x{h}",
        "total_pixels": total_px,
        "prussian_blue_neg_space_pct": round3((prussian_px / total_px) * 100.0),
        "warm_gold_pct": round3((warm_gold_px / total_px) * 100.0),
        "bone_ceramic_pct": round3((ceramic_px / total_px) * 100.0),
        "mean_rgb": [round3(mean_r), round3(mean_g), round3(mean_b)],
        "mean_luma": round3(mean_luma),
        "mean_warm_minus_cool_rb": round3(mean_r - mean_b),
        "warm_vs_cool_hue_contrast": round3(warm_rb_mean + cool_br_mean),
        "left_third_mean_luma": round3(left_third_luma),
        "right_third_mean_luma": round3(right_third_luma),
        "left_minus_right_third_luma": round3(left_third_luma - right_third_luma),
    }


def build_coast_outside_perimeter_mask(width: int = 1280, height: int = 720) -> Image.Image:
    """
    Binary L mask for Coast Shot 2 outside-deck perimeter:
      - Top sky: y < 240
      - Foreground sea: y > 530
      - Left coastal headland: x < 320
    """
    mask = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(mask)
    draw.rectangle((0, 0, width - 1, 239), fill=255)
    draw.rectangle((0, 531, width - 1, height - 1), fill=255)
    draw.rectangle((0, 0, 319, height - 1), fill=255)
    return mask


# =============================================================================
# 2. Local Server Lifecycle & HTTP Helpers
# =============================================================================


def start_server(port: int) -> subprocess.Popen:
    cmd = [sys.executable, str(SERVE_SCRIPT), "--host", "127.0.0.1", "--port", str(port)]
    proc = subprocess.Popen(
        cmd, cwd=str(ROOT_DIR), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    probe_url = f"http://127.0.0.1:{port}/exp_space_h9/h9_space_unified_spec.json"
    deadline = time.perf_counter() + 15.0
    last_err: Optional[Exception] = None
    while time.perf_counter() < deadline:
        if proc.poll() is not None:
            out, err = proc.communicate(timeout=2)
            raise RuntimeError(f"serve.py exited early (rc={proc.returncode}): {out}\n{err}")
        try:
            with urllib.request.urlopen(probe_url, timeout=1.0) as resp:
                if resp.status == 200:
                    return proc
        except Exception as exc:
            last_err = exc
            time.sleep(0.1)
    proc.terminate()
    raise RuntimeError(f"Timed out waiting for serve.py on port {port}: {last_err}")


def stop_server(proc: Optional[subprocess.Popen]) -> None:
    if proc is None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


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


# =============================================================================
# 3. Playwright Driver for window.__SPACE_H9__
# =============================================================================


class SpaceH9PageDriver:
    def __init__(self, page: Page, label: str = "h9") -> None:
        self.page = page
        self.label = label
        self.console_errors: List[str] = []
        self.console_warnings: List[str] = []
        self.page_errors: List[str] = []
        self.failed_requests: List[str] = []
        self.http_errors: List[str] = []
        self.gl_errors: List[Dict[str, Any]] = []

        page.on("console", self._on_console)
        page.on("pageerror", self._on_pageerror)
        page.on("requestfailed", self._on_requestfailed)
        page.on("response", self._on_response)

    def _on_console(self, msg: Any) -> None:
        if msg.type == "error":
            self.console_errors.append(msg.text)
        elif msg.type == "warning":
            self.console_warnings.append(msg.text)

    def _on_pageerror(self, exc: Any) -> None:
        self.page_errors.append(str(exc))

    def _on_requestfailed(self, req: Any) -> None:
        self.failed_requests.append(f"{req.method} {req.url} ({req.failure})")

    def _on_response(self, resp: Any) -> None:
        if resp.status >= 400:
            self.http_errors.append(f"HTTP {resp.status} {resp.url}")

    def goto_and_wait_ready(self, url: str, timeout_ms: int = 60000) -> float:
        t0 = time.perf_counter()
        self.page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        self.page.wait_for_function(
            "() => Boolean(window.__SPACE_H9__ && window.__SPACE_H9__.ready)",
            timeout=timeout_ms,
        )
        return round((time.perf_counter() - t0) * 1000.0, 2)

    def switch_scene(self, scene: str, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate(
            "async ([s, o]) => await window.__SPACE_H9__.switchScene(s, o)",
            [scene, opts or {}],
        )

    def get_active_scene(self) -> str:
        return str(self.page.evaluate("() => window.__SPACE_H9__.getActiveScene()"))

    def get_last_depart_dispose(self) -> Optional[Dict[str, Any]]:
        return self.page.evaluate("() => window.__SPACE_H9__.getLastDepartDispose()")

    def set_dyson_state(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        return self.page.evaluate("(p) => window.__SPACE_H9__.setDysonState(p)", patch)

    def update_sector_incremental(
        self, sector_idx: int, patch: Dict[str, Any], opts: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        return self.page.evaluate(
            "([s, p, o]) => window.__SPACE_H9__.updateSectorIncremental(s, p, o)",
            [sector_idx, patch, opts or {}],
        )

    def set_coast_preset(self, preset: str, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate(
            "async ([p, o]) => await window.__SPACE_H9__.setCoastPreset(p, o)",
            [preset, opts or {}],
        )

    def set_h6b_fix_mode(self, mode: str, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate(
            "async ([m, o]) => await window.__SPACE_H9__.setH6bShot2FixMode(m, o)",
            [mode, opts or {}],
        )

    def set_h7_launch_frame(self, idx: int) -> Dict[str, Any]:
        return self.page.evaluate("async (f) => await window.__SPACE_H9__.setH7LaunchFrame(f)", idx)

    def render_now(self, t_override: Optional[float] = None) -> Dict[str, Any]:
        if t_override is None:
            return self.page.evaluate("() => window.__SPACE_H9__.renderNow()")
        return self.page.evaluate("(t) => window.__SPACE_H9__.renderNow(t)", t_override)

    def get_telemetry(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__SPACE_H9__.getTelemetry()")

    def get_gpu_handles(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__SPACE_H9__.getGpuHandleStats()")

    def get_parallel_compile_diag(self) -> Optional[Dict[str, Any]]:
        return self.page.evaluate("() => window.__SPACE_H9__.getParallelCompileDiagnostics()")

    def simulate_naive_rebuild_leak(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__SPACE_H9__.simulateNaiveRebuildLeak()")

    def cleanup_simulated_leaks(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__SPACE_H9__.cleanupSimulatedLeaks()")

    def check_gl_error(self, tag: str = "") -> int:
        code = int(
            self.page.evaluate(
                """() => {
                  const hub = window.__SPACE_H9__;
                  if (!hub) return -1;
                  const gl = (hub.getDysonRenderer() && hub.getDysonRenderer().gl)
                    || (hub.getCoastAdapter() && hub.getCoastAdapter().gl)
                    || (hub.canvas ? hub.canvas.getContext('webgl2') : null);
                  return gl ? gl.getError() : -1;
                }"""
            )
        )
        if code != 0:
            self.gl_errors.append({"tag": tag, "gl_error": code})
        return code

    def capture_canvas_rgb(self) -> Image.Image:
        data_url = self.page.evaluate("() => window.__SPACE_H9__.getDataUrl('image/png')")
        return decode_data_url_to_rgb(data_url)

    def get_last_bench_report(self) -> Optional[Dict[str, Any]]:
        return self.page.evaluate("() => window.__SPACE_H9__.getLastBenchReport()")

    def dispose_and_verify(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__SPACE_H9__.disposeAndVerify()")

    def error_summary(self) -> Dict[str, Any]:
        unexpected_total = (
            len(self.console_errors)
            + len(self.page_errors)
            + len(self.failed_requests)
            + len(self.http_errors)
            + len(self.gl_errors)
        )
        return {
            "label": self.label,
            "console_errors": list(self.console_errors),
            "console_warnings_count": len(self.console_warnings),
            "page_errors": list(self.page_errors),
            "failed_requests": list(self.failed_requests),
            "http_errors": list(self.http_errors),
            "gl_errors": list(self.gl_errors),
            "unexpected_error_count": unexpected_total,
            "clean": unexpected_total == 0,
        }


def launch_browser_and_context(pw: Playwright, width: int = 1280, height: int = 720):
    browser = pw.chromium.launch(headless=True, args=CHROMIUM_ARGS)
    context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
    return browser, context


def is_dispose_zero_leak(disp: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(disp, dict):
        return False
    rem = int_field(disp, "totalRemainingHandles")
    raf = int_field(disp, "activeRafCount")
    wrk = int_field(disp, "activeWorkerCount")
    wrk_ok = (wrk is None) or (wrk == 0)
    return bool(disp.get("zeroLeak") is True) and (rem == 0) and (raf == 0) and wrk_ok


# =============================================================================
# 4. Check 1: Dyson H9 Scale Tiers, Hard Budgets, Single-Sector gl.bufferSubData
#             & CE-H8-2 Naive VBO Leak Guard
# =============================================================================


def run_check1_dyson_scale_and_subdata(pw: Playwright, port: int) -> Tuple[Dict[str, Any], List[str], Dict[str, Any]]:
    saved: List[str] = []
    browser, context = launch_browser_and_context(pw, 1280, 720)
    try:
        page = context.new_page()
        drv = SpaceH9PageDriver(page, label="check1_dyson_scale_subdata")
        url = (
            f"http://127.0.0.1:{port}/exp_space_h9/web/index.html"
            "?headless=1&scene=dyson&w=1280&h=720&view=view_a_far&tier=S3_8192&t=0.5"
        )
        boot_ms = drv.goto_and_wait_ready(url)

        # 1. Step through all 3 Scale Tiers x 3 Views verifying drawCalls <= 8, texUnits <= 16, instances, glError == 0
        tier_specs = [("S1_512", 512), ("S2_2048", 2048), ("S3_8192", 8192)]
        views = ("view_a_far", "view_b_mid", "view_c_hero")
        matrix_rows: List[Dict[str, Any]] = []
        max_draws_seen = 0
        max_tex_seen = 0
        all_budgets_ok = True
        all_instance_counts_ok = True

        for tier_id, expected_inst in tier_specs:
            for v in views:
                tel = drv.set_dyson_state({
                    "tier": tier_id,
                    "view": v,
                    "lod": "auto",
                    "aa": True,
                    "beams": True,
                    "guideRings": True,
                    "t": 0.5,
                })
                gl_err = drv.check_gl_error(f"{tier_id}:{v}")
                draws = int_field(tel, "drawCalls")
                tex_u = int_field(tel, "maxTextureUnitsUsed")
                inst = int_field(tel, "activeInstances")
                if draws is None or tex_u is None or inst is None:
                    all_budgets_ok = False
                    all_instance_counts_ok = False
                else:
                    if draws > max_draws_seen:
                        max_draws_seen = draws
                    if tex_u > max_tex_seen:
                        max_tex_seen = tex_u
                    if draws > 8 or tex_u > 16 or gl_err != 0:
                        all_budgets_ok = False
                    if inst != expected_inst:
                        all_instance_counts_ok = False
                matrix_rows.append({
                    "tier": tier_id,
                    "view": v,
                    "activeLod": tel.get("activeLod"),
                    "activeInstances": inst,
                    "expectedInstances": expected_inst,
                    "drawCalls": draws,
                    "maxTextureUnitsUsed": tex_u,
                    "trianglesRendered": int_field(tel, "trianglesRendered"),
                    "glError": gl_err,
                })

        # 2. Capture lossless Dyson baseline PNGs at t=0.5
        drv.set_dyson_state({"tier": "S1_512", "view": "view_b_mid", "lod": "auto", "aa": True, "beams": True, "guideRings": True, "t": 0.5})
        img_s1 = drv.capture_canvas_rgb()
        save_rgb_png(img_s1, "h9_dyson_viewB_mid_s1_512.png")
        saved.append("h9_dyson_viewB_mid_s1_512.png")

        drv.set_dyson_state({"tier": "S2_2048", "view": "view_b_mid", "lod": "auto", "aa": True, "beams": True, "guideRings": True, "t": 0.5})
        img_s2 = drv.capture_canvas_rgb()
        save_rgb_png(img_s2, "h9_dyson_viewB_mid_s2_2048.png")
        saved.append("h9_dyson_viewB_mid_s2_2048.png")

        drv.set_dyson_state({"tier": "S3_8192", "view": "view_b_mid", "lod": "auto", "aa": True, "beams": True, "guideRings": True, "t": 0.5})
        img_s3 = drv.capture_canvas_rgb()
        save_rgb_png(img_s3, "h9_dyson_viewB_mid_s3_8192.png")
        saved.append("h9_dyson_viewB_mid_s3_8192.png")

        drv.set_dyson_state({"tier": "S3_8192", "view": "view_c_hero", "lod": "auto", "aa": True, "beams": True, "guideRings": True, "t": 0.5})
        img_hero_ochre = drv.capture_canvas_rgb()
        save_rgb_png(img_hero_ochre, "h9_dyson_viewC_hero_closeup.png")
        saved.append("h9_dyson_viewC_hero_closeup.png")

        # 3. Single-Sector Incremental gl.bufferSubData Audit (S2_2048 Sector 3 buildProgress=0.50 -> 24,576 B)
        drv.set_dyson_state({"tier": "S2_2048", "view": "view_b_mid", "lod": "auto", "aa": True, "beams": True, "guideRings": True, "t": 0.5})
        handles_before_s2 = int_field(drv.get_gpu_handles(), "totalHandles")
        sub_s2_rec = drv.update_sector_incremental(3, {"buildProgress": 0.50})
        tel_s2_edit = drv.get_telemetry()
        handles_after_s2 = int_field(drv.get_gpu_handles(), "totalHandles")
        gl_err_s2 = drv.check_gl_error("subdata_s2_sec3")
        img_s2_sec3 = drv.capture_canvas_rgb()
        save_rgb_png(img_s2_sec3, "h9_dyson_viewB_mid_sector3_build50pct.png")
        saved.append("h9_dyson_viewB_mid_sector3_build50pct.png")
        diff_s2_sec3 = compute_image_diff(img_s2, img_s2_sec3)
        drv.update_sector_incremental(3, {"buildProgress": 1.0})

        s2_subdata_ok = (
            int_field(sub_s2_rec, "bytesUploaded") == 24576
            and int_field(tel_s2_edit, "lastSubDataBytes") == 24576
            and is_exact_zero(sub_s2_rec.get("untouchedSectorsBytes"))
            and is_exact_zero(tel_s2_edit.get("lastSubDataUntouchedSectorsBytes"))
            and is_exact_zero(tel_s2_edit.get("vboRebuildCount"))
            and is_exact_zero(tel_s2_edit.get("vaoRebuildCount"))
            and handles_before_s2 is not None
            and handles_after_s2 == handles_before_s2
            and gl_err_s2 == 0
            and diff_s2_sec3["diff_px_gt10"] > 100
        )

        # 4. Single-Sector Incremental gl.bufferSubData Audit (S3_8192 Sector 0 coatingVariant=1 -> 32,784 B)
        drv.set_dyson_state({"tier": "S3_8192", "view": "view_b_mid", "lod": "auto", "aa": True, "beams": True, "guideRings": True, "t": 0.5})
        handles_before_s3 = int_field(drv.get_gpu_handles(), "totalHandles")
        sub_s3_rec = drv.update_sector_incremental(0, {"coatingVariant": 1})
        tel_s3_edit = drv.get_telemetry()
        handles_after_s3 = int_field(drv.get_gpu_handles(), "totalHandles")
        gl_err_s3 = drv.check_gl_error("subdata_s3_sec0_ceramic")

        img_s3_sec0_ceramic = drv.capture_canvas_rgb()
        save_rgb_png(img_s3_sec0_ceramic, "h9_dyson_viewB_mid_sector0_ceramic_swap.png")
        saved.append("h9_dyson_viewB_mid_sector0_ceramic_swap.png")
        diff_s3_sec0_mid = compute_image_diff(img_s3, img_s3_sec0_ceramic)

        drv.set_dyson_state({"tier": "S3_8192", "view": "view_c_hero", "lod": "auto", "aa": True, "beams": True, "guideRings": True, "t": 0.5})
        img_hero_ceramic = drv.capture_canvas_rgb()
        save_rgb_png(img_hero_ceramic, "h9_dyson_viewC_hero_ceramic_variant.png")
        saved.append("h9_dyson_viewC_hero_ceramic_variant.png")
        diff_hero_ceramic = compute_image_diff(img_hero_ochre, img_hero_ceramic)

        s3_subdata_ok = (
            int_field(sub_s3_rec, "bytesUploaded") == 32784
            and int_field(tel_s3_edit, "lastSubDataBytes") == 32784
            and is_exact_zero(sub_s3_rec.get("untouchedSectorsBytes"))
            and is_exact_zero(tel_s3_edit.get("lastSubDataUntouchedSectorsBytes"))
            and is_exact_zero(tel_s3_edit.get("vboRebuildCount"))
            and is_exact_zero(tel_s3_edit.get("vaoRebuildCount"))
            and handles_before_s3 is not None
            and handles_after_s3 == handles_before_s3
            and gl_err_s3 == 0
            and diff_s3_sec0_mid["diff_px_gt10"] > 100
            and diff_hero_ceramic["diff_px_gt10"] > 200
        )

        # 5. Counterexample CE-H8-2: Naive Full-VBO Rebuild Leak Guard
        handles_before_ce2 = int_field(drv.get_gpu_handles(), "totalHandles")
        leak_res = drv.simulate_naive_rebuild_leak()
        handles_during_ce2 = int_field(drv.get_gpu_handles(), "totalHandles")
        leaked_handles = (
            (handles_during_ce2 - handles_before_ce2)
            if (handles_during_ce2 is not None and handles_before_ce2 is not None)
            else 0
        )
        cleanup_res = drv.cleanup_simulated_leaks()
        handles_after_cleanup = int_field(drv.get_gpu_handles(), "totalHandles")
        ce_h8_2_caught = (
            leaked_handles >= 1
            and (int_field(leak_res, "simulatedLeakCount") or 0) >= 1
            and (int_field(cleanup_res, "cleaned") or 0) >= 1
            and handles_after_cleanup == handles_before_ce2
        )

        dispose_res = drv.dispose_and_verify()
        err_sum = drv.error_summary()

        passed = (
            all_budgets_ok
            and all_instance_counts_ok
            and s2_subdata_ok
            and s3_subdata_ok
            and ce_h8_2_caught
            and is_dispose_zero_leak(dispose_res)
            and err_sum["clean"]
        )

        report = {
            "passed": passed,
            "boot_ready_ms": boot_ms,
            "max_draw_calls_seen": max_draws_seen,
            "max_texture_units_seen": max_tex_seen,
            "all_budgets_ok": all_budgets_ok,
            "all_instance_counts_ok": all_instance_counts_ok,
            "tier_view_matrix": matrix_rows,
            "single_sector_subdata_s2_sector3_build50": {
                "passed": s2_subdata_ok,
                "record": sub_s2_rec,
                "handles_before": handles_before_s2,
                "handles_after": handles_after_s2,
                "visual_diff_vs_s2_base": diff_s2_sec3,
            },
            "single_sector_subdata_s3_sector0_ceramic": {
                "passed": s3_subdata_ok,
                "record": sub_s3_rec,
                "handles_before": handles_before_s3,
                "handles_after": handles_after_s3,
                "visual_diff_viewB_vs_ochre": diff_s3_sec0_mid,
                "visual_diff_viewC_vs_ochre": diff_hero_ceramic,
            },
            "ce_h8_2_naive_vbo_leak_guard": {
                "caught": ce_h8_2_caught,
                "handles_before": handles_before_ce2,
                "handles_during_leak": handles_during_ce2,
                "leaked_handles_detected": leaked_handles,
                "cleaned_buffers": int_field(cleanup_res, "cleaned"),
                "handles_after_cleanup": handles_after_cleanup,
            },
            "dispose": dispose_res,
            "errors": err_sum,
        }
        return report, saved, err_sum
    finally:
        context.close()
        browser.close()


# =============================================================================
# 5. Check 2: Far View A LOD 2, 24-Frame Temporal Shimmer (CE-H8-1) &
#             3-Way Style E Alignment Metrics (H8 Old vs H9 New vs H8b)
# =============================================================================


def run_check2_lod2_shimmer_and_style_e(
    pw: Playwright, port: int
) -> Tuple[Dict[str, Any], List[str], Dict[str, Any]]:
    saved: List[str] = []
    browser, context = launch_browser_and_context(pw, 1280, 720)
    try:
        page = context.new_page()
        drv = SpaceH9PageDriver(page, label="check2_lod2_shimmer_styleE")
        url = (
            f"http://127.0.0.1:{port}/exp_space_h9/web/index.html"
            "?headless=1&scene=dyson&w=1280&h=720&view=view_a_far&tier=S3_8192&lod=auto&aa=1&beams=1&rings=1&t=0.5"
        )
        drv.goto_and_wait_ready(url)

        # 1. Static View A captures at t=0.5
        tel_lod_on = drv.set_dyson_state({
            "view": "view_a_far", "tier": "S3_8192", "lod": "auto", "aa": True, "beams": True, "guideRings": True, "t": 0.5
        })
        img_lod_on = drv.capture_canvas_rgb()
        save_rgb_png(img_lod_on, "h9_dyson_viewA_far_8192_lodOn.png")
        saved.append("h9_dyson_viewA_far_8192_lodOn.png")

        tel_lod_off = drv.set_dyson_state({
            "view": "view_a_far", "tier": "S3_8192", "lod": "lod_off_full_geo", "aa": True, "beams": True, "guideRings": True, "t": 0.5
        })
        img_lod_off = drv.capture_canvas_rgb()
        save_rgb_png(img_lod_off, "h9_dyson_viewA_far_8192_lodOff.png")
        saved.append("h9_dyson_viewA_far_8192_lodOff.png")

        tel_ce_noaa = drv.set_dyson_state({
            "view": "view_a_far", "tier": "S3_8192", "lod": "lod_off_full_geo", "aa": False, "beams": True, "guideRings": True, "t": 0.5
        })
        img_ce_noaa = drv.capture_canvas_rgb()
        save_rgb_png(img_ce_noaa, "h9_dyson_viewA_ce_h8_1_shimmer_noAA.png")
        saved.append("h9_dyson_viewA_ce_h8_1_shimmer_noAA.png")

        tris_lod_on = int_field(tel_lod_on, "trianglesRendered") or 0
        tris_lod_off = int_field(tel_lod_off, "trianglesRendered") or 0
        total_tri_reduction_x = round2(tris_lod_off / max(1, tris_lod_on))
        tri_reduction_ok = total_tri_reduction_x >= 10.0

        # Build dynamic full-frame-minus-star shimmer mask (includes ALL 4 sweeping rings including polar +52 deg!)
        eval_mask, star_mask_info = build_h9_view_a_shimmer_mask(img_lod_on)
        eval_px = int(star_mask_info["eval_mask_pixels"])

        # 2. 24-Frame Orbital Rotation Temporal Shimmer Audit (t = 0.0 .. 2.3 s, dt = 0.10 s)
        n_frames = 24
        dt_s = 0.10
        mode_defs = [
            ("healthy_lodOn_aaOn", "auto", True, "Healthy: H9 View A LOD 2 Hex Band + Guide Rings + Distance AA ON"),
            ("fullGeo_lodOff_aaOn", "lod_off_full_geo", True, "Full Geo: H9 View A 8,192 LOD 0 + Distance AA ON"),
            ("ce_h8_1_lodOff_aaOff", "lod_off_full_geo", False, "CE-H8-1: H9 View A 8,192 LOD 0 + Distance AA OFF"),
        ]
        shimmer_modes: Dict[str, Any] = {}

        for mode_key, lod_mode, aa_on, desc in mode_defs:
            drv.set_dyson_state({
                "view": "view_a_far",
                "tier": "S3_8192",
                "lod": lod_mode,
                "aa": aa_on,
                "beams": True,
                "guideRings": True,
                "t": 0.0,
            })
            frames_buf: List[Image.Image] = []
            last_t = None
            for fi in range(n_frames):
                t_val = round(fi * dt_s, 3)
                last_t = drv.render_now(t_val)
                frames_buf.append(drv.capture_canvas_rgb())
            gl_err = drv.check_gl_error(f"shimmer:{mode_key}")
            metrics = compute_temporal_shimmer_metrics(frames_buf, eval_mask, eval_px)
            metrics["mode_key"] = mode_key
            metrics["description"] = desc
            metrics["lod_mode"] = lod_mode
            metrics["active_lod"] = last_t.get("activeLod") if isinstance(last_t, dict) else None
            metrics["enable_distance_aa"] = aa_on
            metrics["draw_calls"] = int_field(last_t, "drawCalls")
            metrics["triangles_rendered"] = int_field(last_t, "trianglesRendered")
            metrics["gl_error"] = gl_err
            shimmer_modes[mode_key] = metrics
            print(
                f"    [shimmer] {mode_key}: meanDiff={metrics['mean_abs_frame_diff']}, "
                f"lapRMS={metrics['high_freq_laplacian_diff_rms']}, flicker>20={metrics['flicker_px_gt20_pct']}%",
                flush=True,
            )

        m_healthy = shimmer_modes["healthy_lodOn_aaOn"]
        m_full_aa = shimmer_modes["fullGeo_lodOff_aaOn"]
        m_ce = shimmer_modes["ce_h8_1_lodOff_aaOff"]

        lap_ratio_ce_vs_healthy = round3(
            m_ce["high_freq_laplacian_diff_rms"] / max(1e-6, m_healthy["high_freq_laplacian_diff_rms"])
        )
        mean_diff_ratio_ce_vs_healthy = round3(
            m_ce["mean_abs_frame_diff"] / max(1e-6, m_healthy["mean_abs_frame_diff"])
        )
        flicker_ratio_ce_vs_healthy = round3(
            m_ce["flicker_px_gt20_pct"] / max(1e-6, m_healthy["flicker_px_gt20_pct"])
            if m_healthy["flicker_px_gt20_pct"] > 0
            else (999.0 if m_ce["flicker_px_gt20_pct"] > 0 else 1.0)
        )
        lap_ratio_ce_vs_full_aa = round3(
            m_ce["high_freq_laplacian_diff_rms"] / max(1e-6, m_full_aa["high_freq_laplacian_diff_rms"])
        )

        healthy_rms_ok = m_healthy["high_freq_laplacian_diff_rms"] <= 10.0
        ce_h8_1_caught = lap_ratio_ce_vs_healthy >= 10.0

        shimmer_doc = {
            "schema_version": "1.0.0",
            "experiment_id": "H9_DYSON_STYLE_E_ALIGN_AND_SPACE_UNIFIED",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "view_id": "view_a_far",
            "scale_tier": "S3_8192",
            "active_instances": 8192,
            "resolution": "1280x720",
            "orbital_sequence": {
                "frame_count": n_frames,
                "t_start_s": 0.0,
                "t_step_s": dt_s,
                "t_end_s": round((n_frames - 1) * dt_s, 3),
            },
            "eval_roi": {
                "strategy": "full_frame_minus_detected_solar_core_disk",
                "includes_all_4_orbital_bands_and_polar_52deg": True,
                **star_mask_info,
            },
            "modes": shimmer_modes,
            "comparisons": {
                "healthy_laplacian_rms_lte_10": healthy_rms_ok,
                "ce_h8_1_vs_healthy_laplacian_rms_ratio": lap_ratio_ce_vs_healthy,
                "ce_h8_1_vs_healthy_mean_abs_diff_ratio": mean_diff_ratio_ce_vs_healthy,
                "ce_h8_1_vs_healthy_flicker_gt20_ratio": flicker_ratio_ce_vs_healthy,
                "ce_h8_1_vs_fullGeo_aaOn_laplacian_rms_ratio": lap_ratio_ce_vs_full_aa,
                "ce_h8_1_caught": ce_h8_1_caught,
            },
        }
        write_json(SHIMMER_AUDIT_PATH, shimmer_doc)

        # 3. 3-Way Style E Alignment Metrics (H8 Old vs H9 New vs H8b Benchmark)
        img_h9_view_c = Image.open(FRAMES_DIR / "h9_dyson_viewC_hero_closeup.png").convert("RGB")

        def load_optional_rgb(p: Path, target_size: Optional[Tuple[int, int]] = None) -> Optional[Image.Image]:
            if not p.is_file():
                return None
            with Image.open(p) as im:
                rgb = im.convert("RGB")
                if target_size is not None and rgb.size != target_size:
                    rgb = rgb.resize(target_size, Image.Resampling.LANCZOS)
                return rgb

        img_h8_view_a = load_optional_rgb(H8_VIEW_A_REF, (1280, 720))
        img_h8_view_c = load_optional_rgb(H8_VIEW_C_REF, (1280, 720))
        img_h8b_shot1 = load_optional_rgb(H8B_SHOT1_REF, (1280, 720))
        img_h8b_shot2 = load_optional_rgb(H8B_SHOT2_REF, (1280, 720))

        style_e_view_a = {
            "h8_old": compute_style_e_color_metrics(img_h8_view_a) if img_h8_view_a else None,
            "h9_new": compute_style_e_color_metrics(img_lod_on),
            "h8b_benchmark": compute_style_e_color_metrics(img_h8b_shot1) if img_h8b_shot1 else None,
        }
        style_e_view_c = {
            "h8_old": compute_style_e_color_metrics(img_h8_view_c) if img_h8_view_c else None,
            "h9_new": compute_style_e_color_metrics(img_h9_view_c),
            "h8b_benchmark": compute_style_e_color_metrics(img_h8b_shot2) if img_h8b_shot2 else None,
        }

        style_e_doc = {
            "schema_version": "1.0.0",
            "experiment_id": "H9_DYSON_STYLE_E_ALIGN_AND_SPACE_UNIFIED",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "references_found": {
                "h8_viewA": H8_VIEW_A_REF.is_file(),
                "h8_viewC": H8_VIEW_C_REF.is_file(),
                "h8b_shot1": H8B_SHOT1_REF.is_file(),
                "h8b_shot2": H8B_SHOT2_REF.is_file(),
            },
            "view_a_far_vs_h8b_shot1": style_e_view_a,
            "view_c_hero_vs_h8b_shot2": style_e_view_c,
        }
        write_json(STYLE_E_METRICS_PATH, style_e_doc)

        dispose_res = drv.dispose_and_verify()
        err_sum = drv.error_summary()

        passed = (
            tri_reduction_ok
            and healthy_rms_ok
            and ce_h8_1_caught
            and is_dispose_zero_leak(dispose_res)
            and err_sum["clean"]
        )

        report = {
            "passed": passed,
            "total_triangle_reduction_x": total_tri_reduction_x,
            "tri_reduction_ok": tri_reduction_ok,
            "healthy_laplacian_rms_ok": healthy_rms_ok,
            "ce_h8_1_caught": ce_h8_1_caught,
            "lod_on_telemetry": {
                "activeLod": tel_lod_on.get("activeLod"),
                "drawCalls": int_field(tel_lod_on, "drawCalls"),
                "trianglesRendered": tris_lod_on,
            },
            "lod_off_telemetry": {
                "activeLod": tel_lod_off.get("activeLod"),
                "drawCalls": int_field(tel_lod_off, "drawCalls"),
                "trianglesRendered": tris_lod_off,
            },
            "ce_h8_1_telemetry": {
                "activeLod": tel_ce_noaa.get("activeLod"),
                "enableDistanceAA": bool(tel_ce_noaa.get("enableDistanceAA")),
                "drawCalls": int_field(tel_ce_noaa, "drawCalls"),
                "trianglesRendered": int_field(tel_ce_noaa, "trianglesRendered"),
            },
            "temporal_shimmer_summary": {
                "shimmer_audit_json": str(SHIMMER_AUDIT_PATH.relative_to(REPO_ROOT)),
                "healthy_lodOn_aaOn": {
                    k: m_healthy[k]
                    for k in ("mean_abs_frame_diff", "high_freq_laplacian_diff_rms", "flicker_px_gt20_pct", "peak_px_diff")
                },
                "fullGeo_lodOff_aaOn": {
                    k: m_full_aa[k]
                    for k in ("mean_abs_frame_diff", "high_freq_laplacian_diff_rms", "flicker_px_gt20_pct", "peak_px_diff")
                },
                "ce_h8_1_lodOff_aaOff": {
                    k: m_ce[k]
                    for k in ("mean_abs_frame_diff", "high_freq_laplacian_diff_rms", "flicker_px_gt20_pct", "peak_px_diff")
                },
                "ce_h8_1_vs_healthy_laplacian_rms_ratio": lap_ratio_ce_vs_healthy,
                "ce_h8_1_vs_healthy_mean_abs_diff_ratio": mean_diff_ratio_ce_vs_healthy,
                "ce_h8_1_vs_healthy_flicker_gt20_ratio": flicker_ratio_ce_vs_healthy,
                "ce_h8_1_caught": ce_h8_1_caught,
            },
            "style_e_alignment_summary": {
                "metrics_json": str(STYLE_E_METRICS_PATH.relative_to(REPO_ROOT)),
                "view_a_h9_prussian_neg_space_pct": style_e_view_a["h9_new"]["prussian_blue_neg_space_pct"],
                "view_a_h9_warm_gold_pct": style_e_view_a["h9_new"]["warm_gold_pct"],
                "view_a_h9_left_minus_right_luma": style_e_view_a["h9_new"]["left_minus_right_third_luma"],
                "view_c_h9_warm_gold_pct": style_e_view_c["h9_new"]["warm_gold_pct"],
                "view_c_h9_bone_ceramic_pct": style_e_view_c["h9_new"]["bone_ceramic_pct"],
            },
            "dispose": dispose_res,
            "errors": err_sum,
        }
        return report, saved, err_sum
    finally:
        context.close()
        browser.close()


# =============================================================================
# 6. Check 3: Coast H6b Shot 2 +8.0 m Fixed Hot-Swap A/B & H7 Live Launch
# =============================================================================


def run_check3_coast_hotswap_and_h7_launch(
    pw: Playwright, port: int
) -> Tuple[Dict[str, Any], List[str], Dict[str, Any]]:
    saved: List[str] = []
    browser, context = launch_browser_and_context(pw, 1280, 720)
    try:
        page = context.new_page()
        drv = SpaceH9PageDriver(page, label="check3_coast_hotswap_h7")
        url = (
            f"http://127.0.0.1:{port}/exp_space_h9/web/index.html"
            "?headless=1&scene=coast&coastPreset=shot2_deckUp8m_fixed&w=1280&h=720"
        )
        boot_ms = drv.goto_and_wait_ready(url)

        # 1. Verify H8b fixed plate loaded cleanly with SHA-256 verification
        tel_fixed = drv.get_telemetry()
        handles_fixed = int_field(drv.get_gpu_handles(), "totalHandles")
        gl_err_fixed = drv.check_gl_error("coast_fixed_h8b")
        img_fixed = drv.capture_canvas_rgb()
        save_rgb_png(img_fixed, "h9_coast_shot2_deckUp8m_fixed_h8b.png")
        saved.append("h9_coast_shot2_deckUp8m_fixed_h8b.png")

        fixed_sha_ok = (
            tel_fixed.get("h6bFixMode") == "fixed_h8b"
            and tel_fixed.get("coastStatus") == "ready"
            and bool(tel_fixed.get("activePlateHashVerified"))
            and str(tel_fixed.get("activePlateActualSha256") or "").lower() == EXPECTED_H8B_FIXED_SHA256
            and int_field(tel_fixed, "activePlateBytes") == EXPECTED_H8B_FIXED_BYTES
            and gl_err_fixed == 0
        )

        # 2. Live A/B toggle to legacy_h6b (verify SHA-256 + zero handle growth via cache eviction!)
        toggle_legacy_res = drv.set_h6b_fix_mode("legacy_h6b", {"forceNavigate": True})
        tel_legacy = drv.get_telemetry()
        handles_legacy = int_field(drv.get_gpu_handles(), "totalHandles")
        gl_err_legacy = drv.check_gl_error("coast_legacy_h6b")
        img_legacy = drv.capture_canvas_rgb()
        save_rgb_png(img_legacy, "h9_coast_shot2_deckUp8m_legacy_h6b.png")
        saved.append("h9_coast_shot2_deckUp8m_legacy_h6b.png")

        legacy_sha_ok = (
            tel_legacy.get("h6bFixMode") == "legacy_h6b"
            and tel_legacy.get("coastStatus") == "ready"
            and bool(tel_legacy.get("activePlateHashVerified"))
            and str(tel_legacy.get("activePlateActualSha256") or "").lower() == EXPECTED_H6B_LEGACY_SHA256
            and int_field(tel_legacy, "activePlateBytes") == EXPECTED_H6B_LEGACY_BYTES
            and bool(toggle_legacy_res.get("evictedPreviousTex"))
            and handles_fixed is not None
            and handles_legacy == handles_fixed
            and gl_err_legacy == 0
        )

        # 3. Quantitative deck restoration vs outside-perimeter leakage audit (Pillow)
        deck_roi_box = (690, 275, 910, 425)
        deck_roi_diff = compute_image_diff(img_fixed.crop(deck_roi_box), img_legacy.crop(deck_roi_box))
        perimeter_mask = build_coast_outside_perimeter_mask(1280, 720)
        outside_perimeter_rendered_diff = compute_masked_diff(img_fixed, img_legacy, perimeter_mask)

        direct_ref_audit: Dict[str, Any] = {"available": False}
        if H8B_FIXED_COAST_REF.is_file() and H6B_LEGACY_COAST_REF.is_file():
            with Image.open(H8B_FIXED_COAST_REF) as f_im, Image.open(H6B_LEGACY_COAST_REF) as l_im:
                ref_fixed_rgb = f_im.convert("RGB")
                ref_legacy_rgb = l_im.convert("RGB")
            fixed_render_vs_file = compute_image_diff(img_fixed, ref_fixed_rgb)
            legacy_render_vs_file = compute_image_diff(img_legacy, ref_legacy_rgb)
            outside_perimeter_file_diff = compute_masked_diff(ref_fixed_rgb, ref_legacy_rgb, perimeter_mask)
            direct_ref_audit = {
                "available": True,
                "fixed_render_vs_h8b_file": fixed_render_vs_file,
                "legacy_render_vs_h6b_file": legacy_render_vs_file,
                "outside_perimeter_file_diff": outside_perimeter_file_diff,
                "webgl2_passthrough_exact": (
                    fixed_render_vs_file["mae"] <= 0.5 and legacy_render_vs_file["mae"] <= 0.5
                ),
            }

        deck_restoration_ok = (
            deck_roi_diff["mae"] > 15.0
            and outside_perimeter_rendered_diff["mae"] <= 2.5
            and outside_perimeter_rendered_diff["diff_pct_gt20"] <= 3.0
            and (not direct_ref_audit["available"] or bool(direct_ref_audit["webgl2_passthrough_exact"]))
        )

        # 4. Toggle back to fixed_h8b, then activate H7 live launch on Shot 2 base_18_5m (frame 12 & mid-ascent)
        drv.set_h6b_fix_mode("fixed_h8b", {"forceNavigate": True})
        drv.set_coast_preset("shot2_base")
        img_shot2_base_still = drv.capture_canvas_rgb()

        drv.set_coast_preset("shot2_h7_launch", {"frameIdx": 42, "autoplay": False})
        tel_h7 = drv.get_telemetry()
        gl_err_h7 = drv.check_gl_error("coast_h7_launch")
        img_h7_mid = drv.capture_canvas_rgb()
        save_rgb_png(img_h7_mid, "h9_coast_h7_live_launch_mid.png")
        saved.append("h9_coast_h7_live_launch_mid.png")

        h7_diff_vs_still = compute_image_diff(img_shot2_base_still, img_h7_mid)
        h7_info = tel_h7.get("h7Launch") or {}
        h7_launch_ok = (
            bool(h7_info.get("dynamicLayerEnabled"))
            and (int_field(tel_h7, "drawCalls") or 99) <= 8
            and (int_field(tel_h7, "maxTextureUnitsUsed") or 99) <= 16
            and h7_diff_vs_still["diff_px_gt10"] > 200
            and gl_err_h7 == 0
        )

        dispose_res = drv.dispose_and_verify()
        err_sum = drv.error_summary()

        passed = (
            fixed_sha_ok
            and legacy_sha_ok
            and deck_restoration_ok
            and h7_launch_ok
            and is_dispose_zero_leak(dispose_res)
            and err_sum["clean"]
        )

        report = {
            "passed": passed,
            "boot_ready_ms": boot_ms,
            "fixed_h8b_plate": {
                "passed": fixed_sha_ok,
                "url": tel_fixed.get("activePlateUrl"),
                "bytes": int_field(tel_fixed, "activePlateBytes"),
                "actual_sha256": tel_fixed.get("activePlateActualSha256"),
                "hash_verified": bool(tel_fixed.get("activePlateHashVerified")),
                "handles": handles_fixed,
            },
            "legacy_h6b_toggle": {
                "passed": legacy_sha_ok,
                "url": tel_legacy.get("activePlateUrl"),
                "bytes": int_field(tel_legacy, "activePlateBytes"),
                "actual_sha256": tel_legacy.get("activePlateActualSha256"),
                "hash_verified": bool(tel_legacy.get("activePlateHashVerified")),
                "evicted_previous_tex": bool(toggle_legacy_res.get("evictedPreviousTex")),
                "handles": handles_legacy,
                "zero_handle_growth_on_toggle": (handles_fixed is not None and handles_legacy == handles_fixed),
            },
            "quantitative_fix_audit": {
                "passed": deck_restoration_ok,
                "deck_roi_xyxy": list(deck_roi_box),
                "deck_roi_diff": deck_roi_diff,
                "outside_perimeter_rendered_diff": outside_perimeter_rendered_diff,
                "direct_reference_audit": direct_ref_audit,
            },
            "h7_live_launch": {
                "passed": h7_launch_ok,
                "frame": int_field(h7_info, "currentFrame"),
                "dynamicLayerEnabled": bool(h7_info.get("dynamicLayerEnabled")),
                "dynamicTexHandles": int_field(h7_info, "dynamicTexHandles"),
                "drawCalls": int_field(tel_h7, "drawCalls"),
                "maxTextureUnitsUsed": int_field(tel_h7, "maxTextureUnitsUsed"),
                "diff_vs_base_still": h7_diff_vs_still,
            },
            "dispose": dispose_res,
            "errors": err_sum,
        }
        return report, saved, err_sum
    finally:
        context.close()
        browser.close()


# =============================================================================
# 7. Check 4: Stale Scene Guard, 3 Full Cross-Scene Round-Trips, Interactive
#             HUD Captures, Untouched H5e/H8 Fallbacks & 403 Guard
# =============================================================================


def run_check4_unified_roundtrip_and_hud(
    pw: Playwright, port: int
) -> Tuple[Dict[str, Any], List[str], Dict[str, Any]]:
    saved: List[str] = []
    errors_list: List[Dict[str, Any]] = []

    # --- Sub-phase 4A: Headless Stale Scene Guard + 3 FULL Cross-Scene Round-Trips ---
    browser1, context1 = launch_browser_and_context(pw, 1280, 720)
    try:
        page1 = context1.new_page()
        drv1 = SpaceH9PageDriver(page1, label="check4a_3round_hotswap")
        url1 = (
            f"http://127.0.0.1:{port}/exp_space_h9/web/index.html"
            "?headless=1&scene=dyson&w=1280&h=720&view=view_a_far&tier=S3_8192&t=0.5"
        )
        drv1.goto_and_wait_ready(url1)

        # 1. Stale scene-switch navigationToken guard via navigateSceneWithDelay
        nav_guard_res = page1.evaluate(
            """async () => {
              const hub = window.__SPACE_H9__;
              const slowPromise = hub.navigateSceneWithDelay('coast', 420);
              await new Promise(r => setTimeout(r, 110));
              await hub.switchScene('dyson');
              const slowRes = await slowPromise;
              return {
                slowRes,
                finalScene: hub.getActiveScene(),
                navStats: hub.getNavigationStats(),
              };
            }"""
        )
        nav_guard_ok = (
            bool(nav_guard_res["slowRes"].get("abortedStale"))
            and not bool(nav_guard_res["slowRes"].get("switched"))
            and nav_guard_res["finalScene"] == "dyson"
            and (int_field(nav_guard_res["navStats"], "abortedStaleSwitches") or 0) >= 1
        )

        # 2. 3 FULL Cross-Scene Round-Trips: Coast (Base -> +8m Fixed -> H7 Launch) <-> Dyson (Views A/B/C x S1/S2/S3 x subData)
        round_records: List[Dict[str, Any]] = []
        all_transitions_zero_leak = True
        for r_idx in range(1, 4):
            # Dyson -> Coast
            sw_to_coast = drv1.switch_scene("coast", {"coastPreset": "shot2_base", "h6bFixMode": "fixed_h8b"})
            dep_dyson = sw_to_coast.get("departDispose") or drv1.get_last_depart_dispose()
            if not is_dispose_zero_leak(dep_dyson):
                all_transitions_zero_leak = False

            drv1.set_coast_preset("shot2_base")
            drv1.set_coast_preset("shot2_deckUp8m_fixed")
            drv1.set_coast_preset("shot2_h7_launch", {"frameIdx": 12 + r_idx * 4})
            # Return to static fixed plate so resident coast handle count is apples-to-apples across rounds
            drv1.set_coast_preset("shot2_deckUp8m_fixed")
            coast_handles = int_field(drv1.get_gpu_handles(), "totalHandles")
            gl_err_c = drv1.check_gl_error(f"round{r_idx}_coast")

            # Coast -> Dyson
            sw_to_dyson = drv1.switch_scene("dyson", {"view": "view_a_far", "tier": "S3_8192", "lod": "auto", "t": 0.5})
            dep_coast = sw_to_dyson.get("departDispose") or drv1.get_last_depart_dispose()
            if not is_dispose_zero_leak(dep_coast):
                all_transitions_zero_leak = False

            for v in ("view_a_far", "view_b_mid", "view_c_hero"):
                drv1.set_dyson_state({"view": v, "lod": "auto", "beams": True, "guideRings": True})
            for tier_id in ("S1_512", "S2_2048", "S3_8192"):
                drv1.set_dyson_state({"tier": tier_id})
            drv1.update_sector_incremental(0, {"buildProgress": round(0.4 + r_idx * 0.2, 2), "coatingVariant": r_idx % 2})
            drv1.update_sector_incremental(3, {"buildProgress": round(0.5 + r_idx * 0.15, 2), "coatingVariant": (r_idx + 1) % 2})
            dyson_tel = drv1.render_now()
            dyson_handles = int_field(drv1.get_gpu_handles(), "totalHandles")
            gl_err_d = drv1.check_gl_error(f"round{r_idx}_dyson")

            round_records.append({
                "round": r_idx,
                "departDysonZeroLeak": is_dispose_zero_leak(dep_dyson),
                "departDysonDispose": dep_dyson,
                "coastResidentHandles": coast_handles,
                "departCoastZeroLeak": is_dispose_zero_leak(dep_coast),
                "departCoastDispose": dep_coast,
                "dysonResidentHandles": dyson_handles,
                "dysonVboRebuildCount": int_field(dyson_tel, "vboRebuildCount"),
                "dysonVaoRebuildCount": int_field(dyson_tel, "vaoRebuildCount"),
                "glErrorCoast": gl_err_c,
                "glErrorDyson": gl_err_d,
            })

        r1_dyson_h = round_records[0]["dysonResidentHandles"]
        r3_dyson_h = round_records[-1]["dysonResidentHandles"]
        r1_coast_h = round_records[0]["coastResidentHandles"]
        r3_coast_h = round_records[-1]["coastResidentHandles"]

        three_round_ok = (
            all_transitions_zero_leak
            and r1_dyson_h is not None
            and r3_dyson_h == r1_dyson_h
            and r1_coast_h is not None
            and r3_coast_h == r1_coast_h
            and all(is_exact_zero(r["dysonVboRebuildCount"]) and is_exact_zero(r["dysonVaoRebuildCount"]) for r in round_records)
            and all(r["glErrorCoast"] == 0 and r["glErrorDyson"] == 0 for r in round_records)
        )

        dispose_4a = drv1.dispose_and_verify()
        err_4a = drv1.error_summary()
        errors_list.append(err_4a)
    finally:
        context1.close()
        browser1.close()

    # --- Sub-phase 4B: Non-Headless Interactive HUD Captures & Untouched Fallbacks ---
    browser2, context2 = launch_browser_and_context(pw, 1280, 720)
    try:
        page2 = context2.new_page()
        drv2 = SpaceH9PageDriver(page2, label="check4b_hud_fallbacks")
        url2 = (
            f"http://127.0.0.1:{port}/exp_space_h9/web/index.html"
            "?scene=dyson&view=view_a_far&tier=S3_8192&lod=auto&aa=1&beams=1&rings=1&t=0.6"
        )
        drv2.goto_and_wait_ready(url2)

        hud_visible = bool(
            page2.evaluate(
                "() => { const el = document.getElementById('hudPanel'); return Boolean(el && getComputedStyle(el).display !== 'none'); }"
            )
        )
        page2.wait_for_timeout(120)
        page2.screenshot(path=str(FRAMES_DIR / "h9_ui_hud_dyson_viewA.png"))
        saved.append("h9_ui_hud_dyson_viewA.png")

        # Switch interactively to Coast Fixed H8b Shot 2 +8.0 m
        drv2.switch_scene("coast", {"coastPreset": "shot2_deckUp8m_fixed", "h6bFixMode": "fixed_h8b"})
        page2.wait_for_timeout(150)
        page2.screenshot(path=str(FRAMES_DIR / "h9_ui_hud_coast_fixed_h6b.png"))
        saved.append("h9_ui_hud_coast_fixed_h6b.png")

        # Verify BOTH untouched fallback links in DOM + HTTP 200
        dom_fallbacks = page2.evaluate(
            """() => ({
              h5e: document.getElementById('linkFallbackH5e')?.getAttribute('href') || null,
              h8: document.getElementById('linkFallbackH8')?.getAttribute('href') || null,
            })"""
        )
        h5e_http = check_http_status(f"http://127.0.0.1:{port}/exp_elevator_h5e/web/index.html")
        h8_http = check_http_status(f"http://127.0.0.1:{port}/exp_dyson_h8/web/index.html")
        fallbacks_ok = (
            dom_fallbacks["h5e"] == "/exp_elevator_h5e/web/index.html"
            and bool(h5e_http["ok"])
            and dom_fallbacks["h8"] == "/exp_dyson_h8/web/index.html"
            and bool(h8_http["ok"])
        )

        forbidden_403 = check_forbidden_fault_map_403(port)
        drv2.check_gl_error("check4b_end")
        dispose_4b = drv2.dispose_and_verify()
        err_4b = drv2.error_summary()
        errors_list.append(err_4b)
    finally:
        context2.close()
        browser2.close()

    combined_clean = all(e["clean"] for e in errors_list)
    passed = (
        nav_guard_ok
        and three_round_ok
        and hud_visible
        and fallbacks_ok
        and bool(forbidden_403["blocked_403"])
        and is_dispose_zero_leak(dispose_4a)
        and is_dispose_zero_leak(dispose_4b)
        and combined_clean
    )

    combined_err = {
        "label": "check4_combined",
        "unexpected_error_count": sum(int(e["unexpected_error_count"]) for e in errors_list),
        "clean": combined_clean,
        "sessions": errors_list,
    }

    report = {
        "passed": passed,
        "navigation_token_guard": {
            "passed": nav_guard_ok,
            "result": nav_guard_res,
        },
        "three_round_cross_scene_hotswap": {
            "passed": three_round_ok,
            "all_transitions_zero_leak": all_transitions_zero_leak,
            "round1DysonHandles": r1_dyson_h,
            "round3DysonHandles": r3_dyson_h,
            "round1CoastHandles": r1_coast_h,
            "round3CoastHandles": r3_coast_h,
            "rounds": round_records,
        },
        "interactive_hud": {
            "hud_visible": hud_visible,
            "dom_fallbacks": dom_fallbacks,
            "h5e_fallback_http": h5e_http,
            "h8_fallback_http": h8_http,
            "fallbacks_ok": fallbacks_ok,
            "forbidden_fault_map_403": forbidden_403,
        },
        "dispose_4a": dispose_4a,
        "dispose_4b": dispose_4b,
        "dispose": dispose_4b,
        "errors": combined_err,
    }
    return report, saved, combined_err


# =============================================================================
# 8. Phase Bench: Solo Unified 8-Scene ?bench=1 Execution & Validation
# =============================================================================


def validate_h9_bench_report(report: Dict[str, Any]) -> Dict[str, Any]:
    reasons: List[str] = []
    if not isinstance(report, dict):
        return {"ok": False, "reasons": ["Report is not a JSON object"]}

    if report.get("schemaVersion") != "h5c_gpu_bench_report_v1":
        reasons.append(f"Unexpected schemaVersion: {report.get('schemaVersion')}")

    backend = report.get("backendClassification") or {}
    if backend.get("backendClass") != "software_swiftshader":
        reasons.append(f"Expected software_swiftshader on cloud CPU, got: {backend.get('backendClass')}")
    if report.get("realHardwareGpuTested") is not False:
        reasons.append("realHardwareGpuTested must be False on SwiftShader")

    raf_rows = report.get("frameIntervals_raf_continuous") or []
    sync_rows = report.get("frameIntervals_readpixels_sync_h5b_matched") or []
    raf_by_id = {r.get("scenarioId"): r for r in raf_rows if isinstance(r, dict)}
    sync_by_id = {r.get("scenarioId"): r for r in sync_rows if isinstance(r, dict)}

    for sc_id in EXPECTED_BENCH_SCENARIOS:
        if sc_id not in raf_by_id:
            reasons.append(f"Missing Method A scenario: {sc_id}")
        else:
            r = raf_by_id[sc_id]
            p50 = float_field(r, "p50Ms")
            if p50 is None or p50 <= 0.0:
                reasons.append(f"Invalid Method A p50Ms for {sc_id}")
            draws = int_field(r, "drawCalls")
            if draws is None or draws > 8:
                reasons.append(f"Draw budget exceeded in {sc_id}: {draws}")
            tex_u = int_field(r, "maxTextureUnitsUsed")
            if tex_u is None or tex_u > 16:
                reasons.append(f"Texture unit budget exceeded in {sc_id}: {tex_u}")
        if sc_id not in sync_by_id:
            reasons.append(f"Missing Method B scenario: {sc_id}")
        else:
            s = sync_by_id[sc_id]
            p50_s = float_field(s, "p50Ms")
            if p50_s is None or p50_s <= 0.0:
                reasons.append(f"Invalid Method B p50Ms for {sc_id}")
            draws_s = int_field(s, "drawCalls")
            if draws_s is None or draws_s > 8:
                reasons.append(f"Sync draw budget exceeded in {sc_id}: {draws_s}")

    h9 = report.get("h9UnifiedBench") or {}
    pair = h9.get("pairedViewA8192LodComparison") or {}
    tri_red = float_field(pair, "triangleReductionX")
    sync_spd = float_field(pair, "syncSpeedupX")
    if tri_red is None or tri_red < 10.0:
        reasons.append(f"Expected LOD2 triangleReductionX >= 10.0x, got {tri_red}")
    if sync_spd is None or sync_spd < 10.0:
        reasons.append(f"Expected LOD2 syncSpeedupX >= 10.0x, got {sync_spd}")

    sub = h9.get("singleSectorSubDataMicroBench") or {}
    s3_sub = sub.get("s3_8192_sector0") or {}
    s2_sub = sub.get("s2_2048_sector0") or {}
    if int_field(s3_sub, "bytesPerUpdate") != 32784:
        reasons.append(f"Expected S3 sector 0 subData == 32784 B, got {s3_sub.get('bytesPerUpdate')}")
    if int_field(s2_sub, "bytesPerUpdate") != 24576:
        reasons.append(f"Expected S2 sector 0 subData == 24576 B, got {s2_sub.get('bytesPerUpdate')}")
    if not is_exact_zero(s3_sub.get("untouchedSectorsBytesTotal")):
        reasons.append(f"S3 untouchedSectorsBytesTotal != 0: {s3_sub.get('untouchedSectorsBytesTotal')}")
    if not is_exact_zero(s2_sub.get("untouchedSectorsBytesTotal")):
        reasons.append(f"S2 untouchedSectorsBytesTotal != 0: {s2_sub.get('untouchedSectorsBytesTotal')}")
    if sub.get("zeroRebuilds") is not True:
        reasons.append("subData microbench reported VBO/VAO rebuilds")
    if sub.get("zeroHandleGrowth") is not True:
        reasons.append("subData microbench reported handle growth")

    trans_disp = h9.get("coastToDysonTransitionDispose")
    if not is_dispose_zero_leak(trans_disp):
        reasons.append(f"Coast->Dyson transition dispose failed zeroLeak: {trans_disp}")

    sc = report.get("shaderCompileMs") or {}
    cold_ms = float_field(sc, "coldRecompileTotalMs")
    if cold_ms is None or cold_ms <= 0.0:
        reasons.append("Missing positive coldRecompileTotalMs")

    return {"ok": len(reasons) == 0, "reasons": reasons}


def run_solo_bench(pw: Playwright, port: int) -> Tuple[Dict[str, Any], List[str], Dict[str, Any]]:
    saved: List[str] = []
    browser, context = launch_browser_and_context(pw, 1280, 720)
    try:
        page = context.new_page()
        drv = SpaceH9PageDriver(page, label="solo_bench_8scene")
        url = (
            f"http://127.0.0.1:{port}/exp_space_h9/web/index.html"
            "?bench=1&w=1280&h=720&benchFrames=6&syncRounds=2&syncFrames=5"
        )
        t0 = time.perf_counter()
        drv.goto_and_wait_ready(url, timeout_ms=60000)

        # Wait cleanly with ZERO Playwright polling perturbation (600s timeout!)
        page.wait_for_function(
            "() => Boolean(window.__SPACE_H9__ && window.__SPACE_H9__.getLastBenchReport())",
            timeout=600000,
        )
        bench_wall_s = round(time.perf_counter() - t0, 3)

        bench_report = drv.get_last_bench_report()
        if not isinstance(bench_report, dict):
            raise RuntimeError("window.__SPACE_H9__.getLastBenchReport() returned null/non-object")

        page.evaluate(
            """() => {
              const el = document.getElementById('benchSummaryWrap');
              if (el) el.scrollIntoView({ block: 'end' });
            }"""
        )
        page.wait_for_timeout(150)
        page.screenshot(path=str(FRAMES_DIR / "h9_ui_hud_unified_bench_8scene.png"))
        saved.append("h9_ui_hud_unified_bench_8scene.png")

        drv.check_gl_error("bench_end")
        dispose_res = drv.dispose_and_verify()
        err_sum = drv.error_summary()

        bench_report["postBenchDispose"] = dispose_res
        if isinstance(bench_report.get("vramAndHandleLifecycle"), dict):
            bench_report["vramAndHandleLifecycle"]["disposeAuditStatus"] = (
                "verified_zero_leak" if is_dispose_zero_leak(dispose_res) else "LEAK_DETECTED"
            )
            rem_h = int_field(dispose_res, "totalRemainingHandles")
            bench_report["vramAndHandleLifecycle"]["postDisposeRemainingHandles"] = rem_h
        write_json(BENCH_JSON_PATH, bench_report)

        validation = validate_h9_bench_report(bench_report)
        passed = bool(validation["ok"]) and is_dispose_zero_leak(dispose_res) and err_sum["clean"]

        h9_node = bench_report.get("h9UnifiedBench") or {}
        summary = {
            "passed": passed,
            "bench_wall_s": bench_wall_s,
            "bench_json_path": str(BENCH_JSON_PATH.relative_to(REPO_ROOT)),
            "validation": validation,
            "backendClassification": bench_report.get("backendClassification"),
            "realHardwareGpuTested": bench_report.get("realHardwareGpuTested"),
            "shaderCompileMs": bench_report.get("shaderCompileMs"),
            "coastToDysonTransitionDispose": h9_node.get("coastToDysonTransitionDispose"),
            "pairedViewA8192LodComparison": h9_node.get("pairedViewA8192LodComparison"),
            "singleSectorSubDataMicroBench": h9_node.get("singleSectorSubDataMicroBench"),
            "resourceBudgetChecks": h9_node.get("resourceBudgetChecks"),
            "frameIntervals_raf_continuous": bench_report.get("frameIntervals_raf_continuous"),
            "frameIntervals_readpixels_sync_h5b_matched": bench_report.get(
                "frameIntervals_readpixels_sync_h5b_matched"
            ),
            "dispose": dispose_res,
            "errors": err_sum,
        }
        return summary, saved, err_sum
    finally:
        context.close()
        browser.close()


# =============================================================================
# 9. Main Orchestrator (--phase checks | bench | all)
# =============================================================================


def collect_environment_info() -> Dict[str, Any]:
    try:
        pw_ver = importlib.metadata.version("playwright")
    except Exception:
        pw_ver = "unknown"
    try:
        pil_ver = importlib.metadata.version("pillow")
    except Exception:
        pil_ver = "unknown"
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "playwright": pw_ver,
        "pillow": pil_ver,
        "chromium_args": list(CHROMIUM_ARGS),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def build_final_eval_report(
    checks_payload: Dict[str, Any],
    bench_payload: Dict[str, Any],
    bench_saved: List[str],
    bench_elapsed_s: float,
) -> Dict[str, Any]:
    c1 = checks_payload["check1_dyson_scale_budgets_subdata_and_ce_h8_2"]
    c2 = checks_payload["check2_far_lod2_shimmer_ce_h8_1_and_styleE_align"]
    c3 = checks_payload["check3_coast_h6b_fixed_hotswap_and_h7_launch"]
    c4 = checks_payload["check4_unified_3round_hotswap_navguard_hud_and_fallbacks"]

    all_errors = list(checks_payload.get("errors", []))
    all_errors.append(bench_payload["errors"])
    unexpected_errors_total = sum(int(e.get("unexpected_error_count", 0)) for e in all_errors)

    all_disposes = {
        "check1": c1["dispose"],
        "check2": c2["dispose"],
        "check3": c3["dispose"],
        "check4a_3round": c4["dispose_4a"],
        "check4b_hud": c4["dispose_4b"],
        "bench_transition": bench_payload.get("coastToDysonTransitionDispose"),
        "bench_final": bench_payload["dispose"],
    }
    all_zero_leak = all(is_dispose_zero_leak(d) for d in all_disposes.values())

    saved_frames = list(checks_payload.get("saved_frames", [])) + list(bench_saved)
    all_16_frames_exist = all((FRAMES_DIR / fn).is_file() for fn in EXPECTED_SAVED_FRAMES) and (
        len(saved_frames) == len(EXPECTED_SAVED_FRAMES)
    )

    gates = {
        "dyson_scale_tiers_and_draw_tex_budgets": bool(c1["all_budgets_ok"] and c1["all_instance_counts_ok"]),
        "single_sector_subdata_s2_24576b": bool(c1["single_sector_subdata_s2_sector3_build50"]["passed"]),
        "single_sector_subdata_s3_32784b": bool(c1["single_sector_subdata_s3_sector0_ceramic"]["passed"]),
        "ce_h8_2_naive_vbo_leak_caught": bool(c1["ce_h8_2_naive_vbo_leak_guard"]["caught"]),
        "far_lod2_triangle_reduction_gte_10x": bool(c2["tri_reduction_ok"]),
        "far_lod2_24f_laplacian_rms_lte_10": bool(c2["healthy_laplacian_rms_ok"]),
        "ce_h8_1_shimmer_ratio_gte_10x": bool(c2["ce_h8_1_caught"]),
        "coast_h8b_fixed_plate_sha_verified": bool(c3["fixed_h8b_plate"]["passed"]),
        "coast_ab_legacy_toggle_zero_growth": bool(c3["legacy_h6b_toggle"]["passed"]),
        "coast_deck_restored_zero_perimeter_leak": bool(c3["quantitative_fix_audit"]["passed"]),
        "coast_h7_live_launch_composite": bool(c3["h7_live_launch"]["passed"]),
        "unified_navigation_token_stale_abort": bool(c4["navigation_token_guard"]["passed"]),
        "unified_3round_cross_scene_zero_growth": bool(c4["three_round_cross_scene_hotswap"]["passed"]),
        "interactive_hud_and_h5e_h8_fallbacks_200": bool(
            c4["interactive_hud"]["hud_visible"] and c4["interactive_hud"]["fallbacks_ok"]
        ),
        "forbidden_fault_map_403": bool(c4["interactive_hud"]["forbidden_fault_map_403"]["blocked_403"]),
        "unified_8scene_bench_schema_and_speedup": bool(bench_payload["passed"]),
        "zero_leak_dispose_all_sessions": all_zero_leak,
        "zero_unexpected_console_page_http_gl_errors": unexpected_errors_total == 0,
        "all_16_deliverable_frames_present": all_16_frames_exist,
    }
    passed_count = sum(1 for v in gates.values() if v)
    total_gates = len(gates)
    overall_pass = (passed_count == total_gates)

    checks_elapsed_s = float(checks_payload.get("checks_elapsed_s", 0.0))
    return {
        "overall_pass": overall_pass,
        "gates": gates,
        "gate_summary": {
            "passed": passed_count,
            "total": total_gates,
            "failed_gates": [k for k, v in gates.items() if not v],
        },
        "checks_elapsed_s": round3(checks_elapsed_s),
        "bench_elapsed_s": round3(bench_elapsed_s),
        "total_elapsed_s": round3(checks_elapsed_s + bench_elapsed_s),
        "environment": collect_environment_info(),
        "check1_dyson_scale_budgets_subdata_and_ce_h8_2": c1,
        "check2_far_lod2_shimmer_ce_h8_1_and_styleE_align": c2,
        "check3_coast_h6b_fixed_hotswap_and_h7_launch": c3,
        "check4_unified_3round_hotswap_navguard_hud_and_fallbacks": c4,
        "gpu_bench_swiftshader": bench_payload,
        "zero_leak_dispose": {
            "all_zero_leak": all_zero_leak,
            "sessions": all_disposes,
        },
        "errors": {
            "unexpected_errors_total": unexpected_errors_total,
            "per_session": all_errors,
        },
        "saved_frames": saved_frames,
    }


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Starfire H9 (04-H9-DysonStyleEAlignAndSpaceUnified) Automated Verification & Solo 8-Scene GPU Benchmark Harness"
    )
    ap.add_argument(
        "--phase",
        choices=("checks", "check12", "check34", "bench", "all"),
        default="all",
        help="Execution phase: 'checks' (all 4 checks), 'check12' (checks 1-2), 'check34' (checks 3-4 merging cache), 'bench' (solo ?bench=1 + merge), or 'all'",
    )
    ap.add_argument("--port", type=int, default=8214, help="Local port for exp_space_h9/web/serve.py (default: 8214)")
    args = ap.parse_args()

    DELIVERABLES_DIR.mkdir(parents=True, exist_ok=True)
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)

    server_proc: Optional[subprocess.Popen] = None
    try:
        server_proc = start_server(args.port)
        with sync_playwright() as pw:
            checks_payload: Optional[Dict[str, Any]] = None

            if args.phase in ("checks", "check12", "all"):
                t_c0 = time.perf_counter()
                print("[H9 eval] Check 1/4: Dyson H9 scale tiers, hard budgets, single-sector subData & CE-H8-2...", flush=True)
                c1, saved1, err1 = run_check1_dyson_scale_and_subdata(pw, args.port)
                print(
                    f"  -> check1 passed={c1['passed']} (maxDraws={c1['max_draw_calls_seen']}, "
                    f"maxTex={c1['max_texture_units_seen']}, CE-H8-2={c1['ce_h8_2_naive_vbo_leak_guard']['caught']})",
                    flush=True,
                )

                print("[H9 eval] Check 2/4: Far View A LOD2, 24-frame temporal shimmer (CE-H8-1) & Style E alignment...", flush=True)
                c2, saved2, err2 = run_check2_lod2_shimmer_and_style_e(pw, args.port)
                print(
                    f"  -> check2 passed={c2['passed']} (triRed={c2['total_triangle_reduction_x']}x, "
                    f"healthyRMS={c2['temporal_shimmer_summary']['healthy_lodOn_aaOn']['high_freq_laplacian_diff_rms']}, "
                    f"CE-H8-1 ratio={c2['temporal_shimmer_summary']['ce_h8_1_vs_healthy_laplacian_rms_ratio']}x)",
                    flush=True,
                )

                c12_elapsed = round(time.perf_counter() - t_c0, 3)
                checks_payload = {
                    "checks_elapsed_s": c12_elapsed,
                    "check1_dyson_scale_budgets_subdata_and_ce_h8_2": c1,
                    "check2_far_lod2_shimmer_ce_h8_1_and_styleE_align": c2,
                    "errors": [err1, err2],
                    "saved_frames": saved1 + saved2,
                }
                write_json(CHECKS_CACHE_PATH, checks_payload)
                if args.phase == "check12":
                    print(f"[H9 eval] Phase check12 complete in {c12_elapsed:.2f}s -> {CHECKS_CACHE_PATH}", flush=True)
                    if not (c1["passed"] and c2["passed"]):
                        sys.exit(1)
                    return

            if args.phase in ("checks", "check34", "all"):
                if checks_payload is None:
                    if not CHECKS_CACHE_PATH.is_file():
                        raise SystemExit(
                            f"[H9 eval] ERROR: missing check12 cache {CHECKS_CACHE_PATH}; run --phase check12 first."
                        )
                    checks_payload = json.loads(CHECKS_CACHE_PATH.read_text(encoding="utf-8"))

                t_c34 = time.perf_counter()
                print("[H9 eval] Check 3/4: Coast H8b fixed H6b Shot 2 +8.0 m hot-swap A/B & H7 live launch...", flush=True)
                c3, saved3, err3 = run_check3_coast_hotswap_and_h7_launch(pw, args.port)
                print(
                    f"  -> check3 passed={c3['passed']} (fixedSHA={c3['fixed_h8b_plate']['passed']}, "
                    f"deckMAE={c3['quantitative_fix_audit']['deck_roi_diff']['mae']}, "
                    f"h7Launch={c3['h7_live_launch']['passed']})",
                    flush=True,
                )

                print("[H9 eval] Check 4/4: Stale scene guard, 3-round Coast<->Dyson hot-swap, HUD & H5e/H8 fallbacks...", flush=True)
                c4, saved4, err4 = run_check4_unified_roundtrip_and_hud(pw, args.port)
                print(
                    f"  -> check4 passed={c4['passed']} (3roundZeroGrowth={c4['three_round_cross_scene_hotswap']['passed']}, "
                    f"fallbacks200={c4['interactive_hud']['fallbacks_ok']}, 403={c4['interactive_hud']['forbidden_fault_map_403']['blocked_403']})",
                    flush=True,
                )

                c34_elapsed = round(time.perf_counter() - t_c34, 3)
                checks_elapsed_s = round(float(checks_payload.get("checks_elapsed_s") or 0.0) + c34_elapsed, 3)
                prev_errs = [e for e in (checks_payload.get("errors") or []) if e.get("label") not in (err3.get("label"), err4.get("label"))]
                prev_frames = [f for f in (checks_payload.get("saved_frames") or []) if f not in set(saved3 + saved4)]
                checks_payload["checks_elapsed_s"] = checks_elapsed_s
                checks_payload["check3_coast_h6b_fixed_hotswap_and_h7_launch"] = c3
                checks_payload["check4_unified_3round_hotswap_navguard_hud_and_fallbacks"] = c4
                checks_payload["errors"] = prev_errs + [err3, err4]
                checks_payload["saved_frames"] = prev_frames + saved3 + saved4
                write_json(CHECKS_CACHE_PATH, checks_payload)
                print(f"[H9 eval] Phase {args.phase} complete (total checks={checks_elapsed_s:.2f}s) -> {CHECKS_CACHE_PATH}", flush=True)

                if args.phase in ("checks", "check34"):
                    checks_ok = all(
                        bool(checks_payload[k]["passed"])
                        for k in (
                            "check1_dyson_scale_budgets_subdata_and_ce_h8_2",
                            "check2_far_lod2_shimmer_ce_h8_1_and_styleE_align",
                            "check3_coast_h6b_fixed_hotswap_and_h7_launch",
                            "check4_unified_3round_hotswap_navguard_hud_and_fallbacks",
                        )
                    )
                    if not checks_ok:
                        sys.exit(1)
                    return

            if args.phase in ("bench", "all"):
                if checks_payload is None:
                    if not CHECKS_CACHE_PATH.is_file():
                        raise SystemExit(
                            f"[H9 eval] ERROR: missing checks cache {CHECKS_CACHE_PATH}; run --phase checks first."
                        )
                    checks_payload = json.loads(CHECKS_CACHE_PATH.read_text(encoding="utf-8"))

                print("[H9 eval] Running SOLO unified 8-scene ?bench=1 (2 Coast + 6 Dyson + subData)...", flush=True)
                t_b0 = time.perf_counter()
                bench_payload, bench_saved, _bench_err = run_solo_bench(pw, args.port)
                bench_elapsed_s = round(time.perf_counter() - t_b0, 3)
                pair = bench_payload.get("pairedViewA8192LodComparison") or {}
                print(
                    f"  -> bench passed={bench_payload['passed']} in {bench_elapsed_s:.2f}s "
                    f"(LOD2 syncSpeedup={pair.get('syncSpeedupX')}x, triRed={pair.get('triangleReductionX')}x)",
                    flush=True,
                )

                final_report = build_final_eval_report(
                    checks_payload=checks_payload,
                    bench_payload=bench_payload,
                    bench_saved=bench_saved,
                    bench_elapsed_s=bench_elapsed_s,
                )
                write_json(EVAL_REPORT_PATH, final_report)

                if CHECKS_CACHE_PATH.is_file():
                    CHECKS_CACHE_PATH.unlink()

                gs = final_report["gate_summary"]
                print(
                    f"[H9 eval] DONE overall_pass={final_report['overall_pass']} "
                    f"({gs['passed']}/{gs['total']} gates) -> {EVAL_REPORT_PATH}",
                    flush=True,
                )
                if not final_report["overall_pass"]:
                    print(f"[H9 eval] FAILED GATES: {gs['failed_gates']}", file=sys.stderr, flush=True)
                    sys.exit(1)
    finally:
        stop_server(server_proc)


if __name__ == "__main__":
    main()
