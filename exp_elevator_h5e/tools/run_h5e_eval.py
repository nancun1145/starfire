#!/usr/bin/env python3
"""
Starfire Experiment H5e (04-H5e-ColdStartAndLiveLaunch) — Automated Cold-Start Optimization
(Shader Split + KHR_parallel_shader_compile + Web Worker GLB Pool), H7 Tight-ROI Coastal
Launch Compositing Fidelity (0 LSB Outside ROI + Deck Guard CE-H5E-1), Cross-4-Tier Mission
Sync & Solo Real-Device GPU Comparison Harness.

Pure Python 3.12 + Playwright + Pillow (ZERO numpy/scipy dependency).
Strictly operates inside exp_elevator_h5e/ without modifying any upstream directories.

Anti-Duplication Invariant:
  - Every unmarked Tier 0 H6b / H7 coastal capture is FIRST verified losslessly in memory
    (0 LSB outside active ROI alpha mask; MAE <= 0.05 & max_rgb_diff <= 1 vs H7 composite
    reference; 0 LSB when dynamic OFF or deck-guard blocked), and ONLY written under
    exp_elevator_h5e/deliverables/frames/ as compact 1280x720 JPEG Q=90 (subsampling=0, optimize=True).
  - 3D WebGL2 captures (Tier 1 split-shader parity, Tier 3 mid-crossing) and interactive HUD
    captures are written as lossless PNGs.

CLI:
  --phase checks : Runs all 4 functional, cold-start 3-way A/B/C, split-shader parity,
                   H7 6-keyframe fidelity + 0 LSB + deck guard, 3-round mission sync +
                   zero-leak, and interactive HUD + 4-fallback + 403 checks. Saves
                   deliverables/h5e_coldstart_h5d_vs_h5e_comparison.json and temporary
                   deliverables/_h5e_checks_cache.json + frames under deliverables/frames/.
  --phase bench  : Runs SOLO on CPU via real ?bench=1&w=1280&h=720&benchFrames=6&syncRounds=2&syncFrames=5
                   (zero Playwright polling perturbation, 480000 ms timeout), exports
                   deliverables/h5e_gpu_bench_swiftshader.json, runs live UI
                   loadRtx3050ArchiveAndCompare(), exports
                   deliverables/h5e_bench_comparison_rtx3050_vs_swiftshader.json, captures
                   h5e_ui_hud_coldstart_and_rtx3050.png, verifies zero-leak dispose (including
                   activeWorkerCount == 0), merges _h5e_checks_cache.json + bench into
                   deliverables/h5e_eval_report.json, and removes _h5e_checks_cache.json.
  --phase all    : Runs checks then bench and writes all deliverables (default).
"""

from __future__ import annotations

import argparse
import base64
import copy
import importlib.metadata
import io
import json
import math
import platform
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageChops, ImageStat
from playwright.sync_api import Page, Playwright, sync_playwright

ROOT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[2]
DELIVERABLES_DIR = ROOT_DIR / "deliverables"
FRAMES_DIR = DELIVERABLES_DIR / "frames"
CHECKS_CACHE_PATH = DELIVERABLES_DIR / "_h5e_checks_cache.json"
COLDSTART_COMPARE_PATH = DELIVERABLES_DIR / "h5e_coldstart_h5d_vs_h5e_comparison.json"
BENCH_JSON_PATH = DELIVERABLES_DIR / "h5e_gpu_bench_swiftshader.json"
COMPARE_JSON_PATH = DELIVERABLES_DIR / "h5e_bench_comparison_rtx3050_vs_swiftshader.json"
EVAL_REPORT_PATH = DELIVERABLES_DIR / "h5e_eval_report.json"
SPEC_PATH = ROOT_DIR / "h5e_coldstart_launch_spec.json"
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

# Verified upstream exact byte expectations
EXPECTED_TIER1_BOOT_BYTES = 141356
EXPECTED_H7_SHOT1_ROI_BYTES = 624458
EXPECTED_H7_SHOT1_MANIFEST_BYTES = 58666
EXPECTED_H7_SHOT2_ROI_BYTES = 1005077
EXPECTED_H7_SHOT2_MANIFEST_BYTES = 47460
EXPECTED_RING_STRUCT_BYTES = 322516

MANDATED_H7_KEYFRAMES = (0, 15, 36, 42, 56, 75)

# H7 compositing constants (exact match to exp_elevator_h7/tools/composite_and_encode_h7.py)
H7_SHADOW_STRENGTH = 0.56
H7_SHADOW_TINT = (0.66, 0.77, 0.94)
H7_REFL_BG_DARKEN = 0.22
H7_SHADOW_TINT_MIX = 0.22

H6B_MEDIA_REL = "exchange/elevator_h6b_v1/media/frames"
H6B_FRAME_FILES = {
    "C:coast_establishing:base_18_5m:720p": f"{H6B_MEDIA_REL}/h6b_shot1_tierC_controlledF2_720p.png",
    "C:coast_establishing:upgraded_26_5m:720p": f"{H6B_MEDIA_REL}/h6b_shot1_tierC_localEdit_deckUp8m_720p.png",
    "C:coast_waterline_upward:base_18_5m:720p": f"{H6B_MEDIA_REL}/h6b_shot2_tierC_controlledF2_720p.png",
    "C:coast_waterline_upward:upgraded_26_5m:720p": f"{H6B_MEDIA_REL}/h6b_shot2_tierC_localEdit_deckUp8m_720p.png",
    "B:coast_establishing:base_18_5m:720p": f"{H6B_MEDIA_REL}/h6b_shot1_tierB_unmarked_720p.png",
    "B:coast_establishing:upgraded_26_5m:720p": f"{H6B_MEDIA_REL}/h6b_shot1_tierB_localEdit_deckUp8m_720p.png",
    "B:coast_waterline_upward:base_18_5m:720p": f"{H6B_MEDIA_REL}/h6b_shot2_tierB_unmarked_720p.png",
}


# =============================================================================
# 1. Upstream Auto-Discovery, JSON Sanitization & Pure-Pillow Image Helpers
# =============================================================================


def _resolve_optional_dir(
    cli_val: Optional[str], dir_name: str, ref_folder: str
) -> Optional[Path]:
    if cli_val is not None:
        if not cli_val.strip():
            return None
        cand = Path(cli_val).expanduser().resolve()
        return cand if cand.is_dir() else None
    in_repo = (REPO_ROOT / dir_name).resolve()
    if in_repo.is_dir():
        return in_repo
    upstream_ref = (REPO_ROOT.parent / "upstream_refs" / ref_folder / dir_name).resolve()
    if upstream_ref.is_dir():
        return upstream_ref
    return None


def resolve_h4c_dir(cli_val: Optional[str]) -> Optional[Path]:
    return _resolve_optional_dir(cli_val, "exp_elevator_h4c", "h4c_c73b071")


def resolve_h5_dir(cli_val: Optional[str]) -> Optional[Path]:
    return _resolve_optional_dir(cli_val, "exp_elevator_h5", "h5_f2287c4")


def resolve_h6_dir(cli_val: Optional[str]) -> Optional[Path]:
    return _resolve_optional_dir(cli_val, "exp_elevator_h6", "h6_630eb63")


def resolve_h6b_dir(cli_val: Optional[str]) -> Optional[Path]:
    return _resolve_optional_dir(cli_val, "exp_elevator_h6b", "h6b_3fce90c")


def resolve_h7_dir(cli_val: Optional[str]) -> Optional[Path]:
    return _resolve_optional_dir(cli_val, "exp_elevator_h7", "h7_587c8df")


def resolve_hw_bench_dir(cli_val: Optional[str]) -> Optional[Path]:
    return _resolve_optional_dir(cli_val, "exp_gpu_bench_hw", "hw_bench_3532398")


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


def round3(v: Any) -> float:
    return round(float(v or 0.0), 3)


def round2(v: Any) -> float:
    return round(float(v or 0.0), 2)


def pct_delta(old_val: float, new_val: float) -> Optional[float]:
    if old_val <= 1e-9:
        return None
    return round(((new_val - old_val) / old_val) * 100.0, 2)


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


def save_rgb_jpeg(img: Image.Image, path: Path, quality: int = 90) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(path, format="JPEG", quality=quality, subsampling=0, optimize=True)
    return str(path)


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
        "diff_px_gt1": int(sum(hist[2:])),
        "diff_px_gt2": int(sum(hist[3:])),
        "diff_px_gt10": int(sum(hist[11:])),
    }


def compute_masked_diff(
    captured_rgb: Image.Image,
    ref_rgb: Image.Image,
    mask_l: Image.Image,
) -> Dict[str, Any]:
    """
    Compute exact RGB diff strictly over pixels where `mask_l > 0` (using fast Pillow C ops).
    """
    if captured_rgb.size != ref_rgb.size or captured_rgb.size != mask_l.size:
        raise ValueError("Image/mask size mismatch in compute_masked_diff")
    diff = ImageChops.difference(captured_rgb, ref_rgb)
    black = Image.new("RGB", captured_rgb.size, (0, 0, 0))
    masked_diff = ImageChops.composite(diff, black, mask_l)
    max_rgb_diff = int(max(mx for _, mx in masked_diff.getextrema()))

    mask_hist = mask_l.histogram()
    active_px = int(sum(mask_hist[1:]))
    if active_px <= 0:
        return {
            "pixel_count": 0,
            "mae": 0.0,
            "max_rgb_diff": 0,
            "diff_px_gt0": 0,
            "diff_px_gt1": 0,
        }

    sum_rgb = float(sum(ImageStat.Stat(masked_diff).sum))
    mae = sum_rgb / (3.0 * active_px)
    r, g, b = masked_diff.split()
    max_ch = ImageChops.lighter(ImageChops.lighter(r, g), b)
    hist = max_ch.histogram()
    return {
        "pixel_count": active_px,
        "mae": round(mae, 6),
        "max_rgb_diff": max_rgb_diff,
        "diff_px_gt0": int(sum(hist[1:])),
        "diff_px_gt1": int(sum(hist[2:])),
    }


def load_h6b_reference_rgb(h6b_dir: Path, variant_key: str) -> Image.Image:
    rel = H6B_FRAME_FILES[variant_key]
    full_path = h6b_dir / rel
    if not full_path.is_file():
        raise FileNotFoundError(f"Missing read-only H6b reference frame ({variant_key}): {full_path}")
    with Image.open(full_path) as im:
        return im.convert("RGB")


def composite_h7_reference_pure_pillow(
    static_rgb: Image.Image,
    h7_dir: Path,
    frame_rec: Dict[str, Any],
) -> Tuple[Image.Image, Image.Image]:
    """
    Pure-Python + Pillow exact port of `composite_single_frame()` from
    exp_elevator_h7/tools/composite_and_encode_h7.py (lines 55-128).

    Returns (composited_rgb_img, dynamic_alpha_mask_L_img):
      - Pixels where dynamic_alpha_mask_L_img == 0 are bit-exact identical to `static_rgb`.
      - Only loops over tiny tight-ROI bounding boxes (fast, zero numpy required!).
    """
    w_full, h_full = static_rgb.size
    out_img = static_rgb.copy()
    dyn_mask = Image.new("L", (w_full, h_full), 0)

    # 1. Water Reflection ROI (below shadow & climber)
    r_meta = frame_rec.get("refl_roi")
    if r_meta and r_meta.get("file") and r_meta.get("bbox_xywh"):
        x0, y0, rw, rh = [int(v) for v in r_meta["bbox_xywh"]]
        x1, y1 = x0 + rw, y0 + rh
        with Image.open(h7_dir / r_meta["file"]) as rim:
            r_bytes = rim.convert("RGBA").tobytes()
        p_bytes = bytearray(out_img.crop((x0, y0, x1, y1)).tobytes())
        m_bytes = bytearray(dyn_mask.crop((x0, y0, x1, y1)).tobytes())
        npx = rw * rh
        for i in range(npx):
            a_u8 = r_bytes[i * 4 + 3]
            if a_u8 > 0:
                m_bytes[i] = 255
                a = a_u8 / 255.0
                bg_scale = (1.0 - a * H7_REFL_BG_DARKEN) * (1.0 - a)
                p3 = i * 3
                r4 = i * 4
                for c in range(3):
                    val = (p_bytes[p3 + c] / 255.0) * bg_scale + (r_bytes[r4 + c] / 255.0) * a
                    if val < 0.0:
                        val = 0.0
                    elif val > 1.0:
                        val = 1.0
                    p_bytes[p3 + c] = int(round(val * 255.0))
        out_img.paste(Image.frombytes("RGB", (rw, rh), bytes(p_bytes)), (x0, y0))
        dyn_mask.paste(Image.frombytes("L", (rw, rh), bytes(m_bytes)), (x0, y0))

    # 2. Contact Shadow Differential ROI
    s_meta = frame_rec.get("shadow_roi")
    if s_meta and s_meta.get("file") and s_meta.get("bbox_xywh"):
        x0, y0, sw, sh = [int(v) for v in s_meta["bbox_xywh"]]
        x1, y1 = x0 + sw, y0 + sh
        with Image.open(h7_dir / s_meta["file"]) as sim:
            s_bytes = sim.convert("L").tobytes()
        p_bytes = bytearray(out_img.crop((x0, y0, x1, y1)).tobytes())
        m_bytes = bytearray(dyn_mask.crop((x0, y0, x1, y1)).tobytes())
        npx = sw * sh
        for i in range(npx):
            s_u8 = s_bytes[i]
            if s_u8 > 0:
                m_bytes[i] = 255
                s = s_u8 / 255.0
                dk = 1.0 - s * H7_SHADOW_STRENGTH
                mix_t = s * H7_SHADOW_TINT_MIX
                one_m = 1.0 - mix_t
                p3 = i * 3
                for c in range(3):
                    b_dk = (p_bytes[p3 + c] / 255.0) * dk
                    val = b_dk * one_m + (b_dk * H7_SHADOW_TINT[c]) * mix_t
                    if val < 0.0:
                        val = 0.0
                    elif val > 1.0:
                        val = 1.0
                    p_bytes[p3 + c] = int(round(val * 255.0))
        out_img.paste(Image.frombytes("RGB", (sw, sh), bytes(p_bytes)), (x0, y0))
        dyn_mask.paste(Image.frombytes("L", (sw, sh), bytes(m_bytes)), (x0, y0))

    # 3. Holdout-Occluded Climber ROI
    c_meta = frame_rec.get("climber_roi")
    if c_meta and c_meta.get("file") and c_meta.get("bbox_xywh"):
        x0, y0, cw, ch = [int(v) for v in c_meta["bbox_xywh"]]
        x1, y1 = x0 + cw, y0 + ch
        with Image.open(h7_dir / c_meta["file"]) as cim:
            c_bytes = cim.convert("RGBA").tobytes()
        p_bytes = bytearray(out_img.crop((x0, y0, x1, y1)).tobytes())
        m_bytes = bytearray(dyn_mask.crop((x0, y0, x1, y1)).tobytes())
        npx = cw * ch
        for i in range(npx):
            a_u8 = c_bytes[i * 4 + 3]
            if a_u8 > 0:
                m_bytes[i] = 255
                a = a_u8 / 255.0
                one_a = 1.0 - a
                p3 = i * 3
                c4 = i * 4
                for c in range(3):
                    val = (c_bytes[c4 + c] / 255.0) * a + (p_bytes[p3 + c] / 255.0) * one_a
                    if val < 0.0:
                        val = 0.0
                    elif val > 1.0:
                        val = 1.0
                    p_bytes[p3 + c] = int(round(val * 255.0))
        out_img.paste(Image.frombytes("RGB", (cw, ch), bytes(p_bytes)), (x0, y0))
        dyn_mask.paste(Image.frombytes("L", (cw, ch), bytes(m_bytes)), (x0, y0))

    return out_img, dyn_mask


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
# 2. Local Multi-Mount Static Server & Playwright H5e/H5d Page Drivers
# =============================================================================


def start_local_server(
    port: int,
    h4c_dir: Optional[Path] = None,
    h5_dir: Optional[Path] = None,
    h6_dir: Optional[Path] = None,
    h6b_dir: Optional[Path] = None,
    h7_dir: Optional[Path] = None,
    hw_bench_dir: Optional[Path] = None,
) -> subprocess.Popen:
    cmd = [sys.executable, str(SERVE_SCRIPT), "--host", "127.0.0.1", "--port", str(port)]
    if h4c_dir is not None:
        cmd.extend(["--h4c-dir", str(h4c_dir)])
    if h5_dir is not None:
        cmd.extend(["--h5-dir", str(h5_dir)])
    if h6_dir is not None:
        cmd.extend(["--h6-dir", str(h6_dir)])
    if h6b_dir is not None:
        cmd.extend(["--h6b-dir", str(h6b_dir)])
    if h7_dir is not None:
        cmd.extend(["--h7-dir", str(h7_dir)])
    if hw_bench_dir is not None:
        cmd.extend(["--hw-bench-dir", str(hw_bench_dir)])

    proc = subprocess.Popen(
        cmd, cwd=str(ROOT_DIR), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    probe_url = f"http://127.0.0.1:{port}/exp_elevator_h5e/h5e_coldstart_launch_spec.json"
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


class BaseElevatorPageDriver:
    """Shared console/page/HTTP/WebGL error tracker supporting both __ELEVATOR_H5E__ and __ELEVATOR_H5D__."""

    def __init__(self, page: Page, api_global: str = "__ELEVATOR_H5E__", boot_err_global: str = "__h5eElevatorBootError", label: str = "h5e") -> None:
        self.page = page
        self.api_global = api_global
        self.boot_err_global = boot_err_global
        self.label = label
        self.console_errors: List[str] = []
        self.console_warnings: List[str] = []
        self.page_errors: List[str] = []
        self.failed_requests: List[str] = []
        self.http_errors: List[str] = []
        self.asset_requests: List[Dict[str, Any]] = []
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
        url = resp.url
        parsed_path = urllib.parse.urlsplit(url).path.lower()
        if any(parsed_path.endswith(ext) for ext in (".glb", ".webp", ".png", ".json")):
            self.asset_requests.append({
                "url": url,
                "path": parsed_path,
                "status": resp.status,
            })
        if resp.status >= 400:
            self.http_errors.append(f"HTTP {resp.status} {url}")

    def goto_and_wait_ready(self, url: str, timeout_ms: int = 45000) -> float:
        t0 = time.perf_counter()
        self.page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        self.page.wait_for_function(
            f"() => Boolean((window.{self.api_global} && window.{self.api_global}.ready) || window.{self.boot_err_global})",
            timeout=timeout_ms,
        )
        boot_err = self.page.evaluate(f"() => window.{self.boot_err_global} || null")
        if boot_err:
            raise RuntimeError(f"App boot error ({self.label}): {boot_err}")
        return round((time.perf_counter() - t0) * 1000.0, 2)

    def navigate_to_tier(self, tier: str, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate(
            f"async ([t, o]) => await window.{self.api_global}.navigateToTier(t, o)",
            [tier, opts or {}],
        )

    def set_state(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        fn_name = "setH5eState" if self.api_global == "__ELEVATOR_H5E__" else "setH5dState"
        return self.page.evaluate(
            f"async (p) => await window.{self.api_global}.{fn_name}(p)",
            patch,
        )

    def set_facility_build_state(
        self, patch: Dict[str, Any], opts: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        return self.page.evaluate(
            f"async ([p, o]) => await window.{self.api_global}.setFacilityBuildState(p, o)",
            [patch, opts or {}],
        )

    def get_facility_build_state(self) -> Dict[str, Any]:
        return self.page.evaluate(f"() => window.{self.api_global}.getFacilityBuildState()")

    def set_coast_variant(self, patch: Dict[str, Any], opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate(
            f"async ([p, o]) => await window.{self.api_global}.setCoastVariant(p, o)",
            [patch, opts or {}],
        )

    def render_now(self) -> Dict[str, Any]:
        return self.page.evaluate(f"() => window.{self.api_global}.renderNow()")

    def wait_for_ring_ready(self, timeout_ms: int = 15000) -> Dict[str, Any]:
        return self.page.evaluate(
            f"async (ms) => await window.{self.api_global}.waitForRingStructReady(ms)",
            timeout_ms,
        )

    def get_telemetry(self) -> Dict[str, Any]:
        fn_name = "getH5eTelemetry" if self.api_global == "__ELEVATOR_H5E__" else "getH5dTelemetry"
        return self.page.evaluate(f"() => window.{self.api_global}.{fn_name}()")

    def get_loading_report(self) -> Dict[str, Any]:
        return self.page.evaluate(f"() => window.{self.api_global}.getLoadingReport()")

    def get_gpu_handles(self) -> Dict[str, Any]:
        return self.page.evaluate(f"() => window.{self.api_global}.getGpuHandleStats()")

    def get_tier2_breakdown(self) -> Dict[str, Any]:
        return self.page.evaluate(f"() => window.{self.api_global}.getTier2Breakdown()")

    def get_parallel_compile_info(self) -> Dict[str, Any]:
        return self.page.evaluate(f"() => window.{self.api_global}.getParallelShaderCompileInfo()")

    def measure_cold_shader_compile(self) -> Dict[str, Any]:
        return self.page.evaluate(
            f"""() => {{
                const p = window.{self.api_global}.player;
                return window.H5cGpuBench.measureColdShaderCompile(
                    p.gl,
                    p.getKeyShaderSources(),
                    p.getShaderCompileTimings()
                );
            }}"""
        )

    def capture_canvas_rgb(self, filename: Optional[str] = None) -> Image.Image:
        data_url = self.page.evaluate(f"() => window.{self.api_global}.getDataUrl()")
        img = decode_data_url_to_rgb(data_url)
        if filename:
            save_rgb_png(img, FRAMES_DIR / filename)
        return img

    def get_climber_audit(self) -> Dict[str, Any]:
        return self.page.evaluate(
            f"""() => {{
                const p = window.{self.api_global}.player;
                const insts = p._currentInstances || [];
                const evalInsts = (p._currentEval && p._currentEval.instances) || [];
                let cCur = 0;
                for (let i = 0; i < insts.length; i++) {{
                    if (insts[i] && insts[i].prototype === 'climber_body') cCur++;
                }}
                let cEval = 0;
                for (let i = 0; i < evalInsts.length; i++) {{
                    if (evalInsts[i] && evalInsts[i].prototype === 'climber_body') cEval++;
                }}
                return {{
                    inCurrentInstances: cCur,
                    inEvalClimberInstances: cEval,
                    livePrototypes: p.prototypeCache ? p.prototypeCache.size : 0,
                }};
            }}"""
        )

    def check_gl_error(self, tag: str) -> int:
        code = int(
            self.page.evaluate(
                f"() => {{ const gl = window.{self.api_global} && window.{self.api_global}.player && window.{self.api_global}.player.gl; return gl ? gl.getError() : 0; }}"
            )
        )
        if code != 0:
            self.gl_errors.append({"tag": tag, "gl_error": code})
        return code

    def dispose_and_verify(self) -> Dict[str, Any]:
        return self.page.evaluate(f"() => window.{self.api_global}.disposeAndVerify()")

    def error_summary(self) -> Dict[str, Any]:
        return {
            "label": self.label,
            "console_errors": list(self.console_errors),
            "console_warnings": list(self.console_warnings),
            "page_errors": list(self.page_errors),
            "failed_requests": list(self.failed_requests),
            "http_errors": list(self.http_errors),
            "gl_errors": list(self.gl_errors),
            "zero_unexpected_errors": (
                len(self.console_errors) == 0
                and len(self.page_errors) == 0
                and len(self.failed_requests) == 0
                and len(self.http_errors) == 0
                and len(self.gl_errors) == 0
            ),
        }


class H5ePageDriver(BaseElevatorPageDriver):
    def __init__(self, page: Page, label: str = "h5e_headless") -> None:
        super().__init__(page, "__ELEVATOR_H5E__", "__h5eElevatorBootError", label)

    def start_coastal_launch(self, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate(
            "async (o) => await window.__ELEVATOR_H5E__.startCoastalLaunch(o)",
            opts or {},
        )

    def stop_coastal_launch(self, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate(
            "(o) => window.__ELEVATOR_H5E__.stopCoastalLaunch(o)",
            opts or {},
        )

    def seek_coastal_launch_frame(self, frame_idx: int, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate(
            "async ([f, o]) => await window.__ELEVATOR_H5E__.seekCoastalLaunchFrame(f, o)",
            [int(frame_idx), opts or {}],
        )

    def set_dynamic_layer_enabled(self, enabled: bool, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate(
            "async ([en, o]) => await window.__ELEVATOR_H5E__.setDynamicLayerEnabled(en, o)",
            [bool(enabled), opts or {}],
        )

    def switch_to_base_and_launch(self, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate(
            "async (o) => await window.__ELEVATOR_H5E__.switchToBaseAndLaunch(o)",
            opts or {},
        )

    def get_mission_state(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5E__.getMissionState()")

    def get_h7_launch_telemetry(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5E__.getH7LaunchTelemetry()")

    def get_optimization_telemetry(self) -> Dict[str, Any]:
        return self.page.evaluate("() => window.__ELEVATOR_H5E__.getOptimizationTelemetry()")

    def load_rtx3050_archive_and_compare(self, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate(
            "async (o) => await window.__ELEVATOR_H5E__.loadRtx3050ArchiveAndCompare(o)",
            opts or {},
        )

    def import_and_validate_bench_json(self, raw_json_or_obj: Any, opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.page.evaluate(
            "async ([raw, o]) => await window.__ELEVATOR_H5E__.importAndValidateBenchJson(raw, o)",
            [raw_json_or_obj, opts or {}],
        )


# =============================================================================
# 3. Phase 1 (`--phase checks`): 4 Comprehensive Verification Groups
# =============================================================================


def _measure_single_coldstart_run(
    browser: Any,
    url: str,
    is_h5e: bool,
    label: str,
) -> Tuple[Dict[str, Any], Image.Image, Dict[str, Any], Dict[str, Any]]:
    """
    Execute one isolated cold-start + cold Tier-2 first-entry run in a brand-new BrowserContext.
    Returns (run_metrics, tier2_canvas_rgb, dispose_result, error_summary).
    """
    ctx = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
    page = ctx.new_page()
    drv: BaseElevatorPageDriver = (
        H5ePageDriver(page, label=label)
        if is_h5e
        else BaseElevatorPageDriver(page, "__ELEVATOR_H5D__", "__h5dElevatorBootError", label=label)
    )
    try:
        wall_boot_ms = drv.goto_and_wait_ready(url, timeout_ms=60000)
        rep_boot = drv.get_loading_report()
        gh_boot = drv.get_gpu_handles()
        psc_info = drv.get_parallel_compile_info()
        compile_boot = drv.measure_cold_shader_compile()
        opt_boot = drv.get_optimization_telemetry() if isinstance(drv, H5ePageDriver) else None

        # Cold entry into Tier 2 Approach (key_1800m)
        drv.set_state({"tier2Preset": "key_1800m"})
        nav_t2 = drv.navigate_to_tier("tier2_approach")
        t2_bd = drv.get_tier2_breakdown()
        opt_after_t2 = drv.get_optimization_telemetry() if isinstance(drv, H5ePageDriver) else None
        gh_after_t2 = drv.get_gpu_handles()
        img_t2 = drv.capture_canvas_rgb(None)

        drv.check_gl_error(f"{label}_pre_dispose")
        disp = drv.dispose_and_verify()
        errs = drv.error_summary()

        run_data = {
            "label": label,
            "url": url,
            "wallBootToReadyMs": wall_boot_ms,
            "initialBootDownloadBytes": int(rep_boot.get("initialBootDownloadBytes") or 0),
            "bootOrbitalGlbDownloadBytes": int(rep_boot.get("orbitalGlbDownloadBytes") or 0),
            "bootCoastDownloadBytes": int(rep_boot.get("coastDownloadBytes") or 0),
            "bootH7DownloadBytes": int(rep_boot.get("h7DownloadBytes") or 0),
            "bootActiveWorkerCount": int(gh_boot.get("activeWorkerCount") or 0),
            "bootGpuHandles": int(gh_boot.get("totalHandles") or 0),
            "capturedPlayerBootTotalMs": round3(compile_boot.get("capturedPlayerBootTotalMs")),
            "capturedPlayerBootPipelines": compile_boot.get("capturedPlayerBootPipelines") or [],
            "coldRecompileTotalMs": round3(compile_boot.get("coldRecompileTotalMs")),
            "coldRecompilePipelines": compile_boot.get("coldRecompilePipelines") or [],
            "parallelShaderCompile": psc_info,
            "tier2FirstValidFrameWaitMs": round2(nav_t2.get("firstValidFrameWaitMs")),
            "tier2ColdEntryBreakdown": t2_bd,
            "tier2LivePrototypes": int(gh_after_t2.get("livePrototypes") or 0),
            "tier2ActiveWorkerCount": int(gh_after_t2.get("activeWorkerCount") or 0),
            "optimizationTelemetryBoot": opt_boot,
            "optimizationTelemetryAfterTier2": opt_after_t2,
            "postDisposeZeroLeak": bool(disp.get("zeroLeak")),
            "postDisposeActiveWorkerCount": int(disp.get("activeWorkerCount") or 0),
        }
        return run_data, img_t2, disp, errs
    finally:
        page.close()
        ctx.close()


def run_checks(
    pw: Playwright,
    h5e_base_url: str,
    h5d_base_url: str,
    port: int,
    h4c_dir: Optional[Path],
    h5_dir: Optional[Path],
    h6_dir: Optional[Path],
    h6b_dir: Optional[Path],
    h7_dir: Optional[Path],
    hw_bench_dir: Optional[Path],
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    if h6b_dir is None:
        raise RuntimeError("Missing read-only exp_elevator_h6b directory (pass --h6b-dir or keep ../upstream_refs/h6b_3fce90c).")
    if h7_dir is None:
        raise RuntimeError("Missing read-only exp_elevator_h7 directory (pass --h7-dir or keep ../upstream_refs/h7_587c8df).")

    h6b_ref_cache: Dict[str, Image.Image] = {}

    def get_h6b_ref(vkey: str) -> Image.Image:
        if vkey not in h6b_ref_cache:
            h6b_ref_cache[vkey] = load_h6b_reference_rgb(h6b_dir, vkey)
        return h6b_ref_cache[vkey]

    h7_manifest_cache: Dict[str, Dict[str, Any]] = {}

    def get_h7_manifest(shot_key: str) -> Dict[str, Any]:
        if shot_key not in h7_manifest_cache:
            mf_path = h7_dir / "deliverables" / "roi_layers" / shot_key / "roi_manifest.json"
            if not mf_path.is_file():
                raise FileNotFoundError(f"Missing H7 roi_manifest.json: {mf_path}")
            h7_manifest_cache[shot_key] = json.loads(mf_path.read_text(encoding="utf-8"))
        return h7_manifest_cache[shot_key]

    browser = pw.chromium.launch(headless=True, args=CHROMIUM_ARGS)
    dispose_records: Dict[str, Any] = {}
    error_records: Dict[str, Any] = {}
    saved_frames: List[str] = []
    gates: Dict[str, bool] = {}

    try:
        # =====================================================================
        # CHECK 1: Same-Machine 3-Way Cold-Start (H5d vs H5e Worker ON vs Worker OFF)
        #          + Simulated Worker Failure Fallback + Split Shader Pixel Parity
        # =====================================================================
        print("[H5e-Checks] (1/4) 3-way cold-start (H5d vs H5e Worker ON/OFF/Fail) & split-shader pixel parity...", flush=True)

        run_a, img_t2_h5d, disp_a, err_a = _measure_single_coldstart_run(
            browser,
            f"{h5d_base_url}?headless=1&w=1280&h=720",
            is_h5e=False,
            label="coldstart_h5d_baseline",
        )
        dispose_records["coldstart_h5d_baseline"] = disp_a
        error_records["coldstart_h5d_baseline"] = err_a

        run_b, img_t2_worker_on, disp_b, err_b = _measure_single_coldstart_run(
            browser,
            f"{h5e_base_url}?headless=1&w=1280&h=720",
            is_h5e=True,
            label="coldstart_h5e_worker_on",
        )
        dispose_records["coldstart_h5e_worker_on"] = disp_b
        error_records["coldstart_h5e_worker_on"] = err_b

        run_c, img_t2_worker_off, disp_c, err_c = _measure_single_coldstart_run(
            browser,
            f"{h5e_base_url}?headless=1&w=1280&h=720&worker=0",
            is_h5e=True,
            label="coldstart_h5e_worker_off",
        )
        dispose_records["coldstart_h5e_worker_off"] = disp_c
        error_records["coldstart_h5e_worker_off"] = err_c

        run_c_fail, img_t2_worker_fail, disp_cf, err_cf = _measure_single_coldstart_run(
            browser,
            f"{h5e_base_url}?headless=1&w=1280&h=720&simulateWorkerFailure=1",
            is_h5e=True,
            label="coldstart_h5e_worker_sim_failure",
        )
        dispose_records["coldstart_h5e_worker_sim_failure"] = disp_cf
        error_records["coldstart_h5e_worker_sim_failure"] = err_cf

        diff_worker_vs_sync_t2 = compute_image_diff(img_t2_worker_on, img_t2_worker_off)
        diff_worker_vs_fail_t2 = compute_image_diff(img_t2_worker_on, img_t2_worker_fail)

        # Split Shader Visual Parity: planet_orbit_h5e vs planet_orbit_h5b (?legacyPlanetShader=1)
        ctx_split = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_split = ctx_split.new_page()
        drv_split = H5ePageDriver(p_split, label="shader_parity_h5e_split")
        drv_split.goto_and_wait_ready(
            f"{h5e_base_url}?headless=1&w=1280&h=720&tier=tier1_global&tier1U=0.0&display=display_enhanced"
        )
        tel_split_disp = drv_split.render_now()
        img_split_disp = drv_split.capture_canvas_rgb("h5e_t1_planet_display_split.png")
        saved_frames.append(str(FRAMES_DIR / "h5e_t1_planet_display_split.png"))

        drv_split.set_state({"displayMode": "true_geometric", "tier1U": 0.0})
        tel_split_tg = drv_split.render_now()
        img_split_tg = drv_split.capture_canvas_rgb("h5e_t1_planet_truegeo_split.png")
        saved_frames.append(str(FRAMES_DIR / "h5e_t1_planet_truegeo_split.png"))
        drv_split.check_gl_error("shader_parity_h5e_split")
        dispose_records["shader_parity_h5e_split"] = drv_split.dispose_and_verify()
        error_records["shader_parity_h5e_split"] = drv_split.error_summary()
        p_split.close()
        ctx_split.close()

        ctx_leg = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_leg = ctx_leg.new_page()
        drv_leg = H5ePageDriver(p_leg, label="shader_parity_h5b_legacy")
        drv_leg.goto_and_wait_ready(
            f"{h5e_base_url}?headless=1&w=1280&h=720&legacyPlanetShader=1&tier=tier1_global&tier1U=0.0&display=display_enhanced"
        )
        drv_leg.render_now()
        img_leg_disp = drv_leg.capture_canvas_rgb(None)

        drv_leg.set_state({"displayMode": "true_geometric", "tier1U": 0.0})
        drv_leg.render_now()
        img_leg_tg = drv_leg.capture_canvas_rgb(None)
        drv_leg.check_gl_error("shader_parity_h5b_legacy")
        dispose_records["shader_parity_h5b_legacy"] = drv_leg.dispose_and_verify()
        error_records["shader_parity_h5b_legacy"] = drv_leg.error_summary()
        p_leg.close()
        ctx_leg.close()

        parity_display = compute_image_diff(img_leg_disp, img_split_disp)
        parity_truegeo = compute_image_diff(img_leg_tg, img_split_tg)

        # Assemble deliverables/h5e_coldstart_h5d_vs_h5e_comparison.json
        t2_a = run_a["tier2ColdEntryBreakdown"] or {}
        t2_b = run_b["tier2ColdEntryBreakdown"] or {}
        t2_c = run_c["tier2ColdEntryBreakdown"] or {}
        opt_b_t2 = run_b["optimizationTelemetryAfterTier2"] or {}
        opt_a_meta = opt_b_t2.get("optimizationA_shaderSplitAndParallelCompile") or {}
        shader_split_metrics = opt_a_meta.get("shaderSplitMetrics") or {}

        boot_a_ms = float(run_a["capturedPlayerBootTotalMs"] or 0.0)
        boot_b_ms = float(run_b["capturedPlayerBootTotalMs"] or 0.0)
        parse_main_a_ms = float(t2_a.get("glbParseMs") or 0.0)
        parse_main_b_ms = float(t2_b.get("glbParseMainThreadBlockingMs") or 0.0)
        parse_worker_b_ms = float(t2_b.get("glbParseWorkerWallMs") or 0.0)
        parse_main_c_ms = float(t2_c.get("glbParseMainThreadBlockingMs") or t2_c.get("glbParseMs") or 0.0)
        total_t2_a_ms = float(t2_a.get("totalTier2FirstEntryMs") or 0.0)
        total_t2_b_ms = float(t2_b.get("totalTier2FirstEntryMs") or 0.0)
        total_t2_c_ms = float(t2_c.get("totalTier2FirstEntryMs") or 0.0)

        coldstart_comparison = sanitize_json({
            "schema_version": "1.0.0",
            "experiment_id": "H5E_COLDSTART_COMPARISON_H5D_VS_H5E",
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "measurement_environment": {
                "backendClass": "software_swiftshader",
                "realHardwareGpuTested": False,
                "viewportPx": "1280x720",
                "honestyNote": (
                    "All before/after timings in this file were measured back-to-back on the same cloud "
                    "Linux CPU SwiftShader WebGL2 machine in isolated browser contexts (cache='no-store'). "
                    "SwiftShader does NOT expose KHR_parallel_shader_compile; real ANGLE D3D11/FXC cold-boot "
                    "compile reduction & KHR_parallel_shader_compile idle prewarm on NVIDIA RTX 3050 Laptop GPU "
                    "remain PENDING real-hardware execution via ?bench=1."
                ),
            },
            "runs": {
                "h5d_baseline": run_a,
                "h5e_worker_on": run_b,
                "h5e_worker_off_fallback": run_c,
                "h5e_worker_simulated_failure_fallback": run_c_fail,
            },
            "deltas_h5e_worker_on_vs_h5d_baseline": {
                "bootCompileMs_h5d": round3(boot_a_ms),
                "bootCompileMs_h5e": round3(boot_b_ms),
                "bootCompileDeltaMs": round3(boot_b_ms - boot_a_ms),
                "bootCompileDeltaPct": pct_delta(boot_a_ms, boot_b_ms),
                "bootPipelinesCount_h5d": len(run_a["capturedPlayerBootPipelines"]),
                "bootPipelinesCount_h5e": len(run_b["capturedPlayerBootPipelines"]),
                "tier2GlbParseMainThreadBlockingMs_h5d": round3(parse_main_a_ms),
                "tier2GlbParseMainThreadBlockingMs_h5e_worker_on": round3(parse_main_b_ms),
                "tier2GlbParseWorkerWallMs_h5e_worker_on": round3(parse_worker_b_ms),
                "tier2GlbParseMainThreadBlockingMs_h5e_worker_off": round3(parse_main_c_ms),
                "tier2GlbParseMainThreadDeltaMs": round3(parse_main_b_ms - parse_main_a_ms),
                "tier2GlbParseMainThreadDeltaPct": pct_delta(parse_main_a_ms, parse_main_b_ms),
                "tier2TotalWallMs_h5d": round3(total_t2_a_ms),
                "tier2TotalWallMs_h5e_worker_on": round3(total_t2_b_ms),
                "tier2TotalWallMs_h5e_worker_off": round3(total_t2_c_ms),
                "tier2TotalWallDeltaMs": round3(total_t2_b_ms - total_t2_a_ms),
                "tier2TotalWallDeltaPct": pct_delta(total_t2_a_ms, total_t2_b_ms),
            },
            "shader_split_complexity_reduction": shader_split_metrics,
            "visual_parity": {
                "planet_display_enhanced_h5e_vs_h5b": parity_display,
                "planet_true_geometric_h5e_vs_h5b": parity_truegeo,
                "tier2_worker_on_vs_worker_off": diff_worker_vs_sync_t2,
                "tier2_worker_on_vs_sim_failure_fallback": diff_worker_vs_fail_t2,
            },
        })
        COLDSTART_COMPARE_PATH.parent.mkdir(parents=True, exist_ok=True)
        COLDSTART_COMPARE_PATH.write_text(
            json.dumps(coldstart_comparison, indent=2) + "\n", encoding="utf-8"
        )

        boot_invariant_ok = (
            run_b["initialBootDownloadBytes"] == EXPECTED_TIER1_BOOT_BYTES
            and run_b["bootOrbitalGlbDownloadBytes"] == 0
            and run_b["bootCoastDownloadBytes"] == 0
            and run_b["bootH7DownloadBytes"] == 0
            and run_b["bootActiveWorkerCount"] == 0
            and len(run_b["capturedPlayerBootPipelines"]) == 1
        )
        worker_on_ok = (
            t2_b.get("measured") is True
            and t2_b.get("workerUsed") is True
            and int(t2_b.get("workerTransferredBytes") or 0) > 0
            and int(t2_b.get("workerTransferredBitmaps") or 0) > 0
            and float(t2_b.get("glbParseWorkerWallMs") or 0.0) > 0.0
            and run_b["postDisposeZeroLeak"] is True
            and run_b["postDisposeActiveWorkerCount"] == 0
        )
        worker_off_ok = (
            (run_c["tier2ColdEntryBreakdown"] or {}).get("workerUsed") is False
            and run_c["tier2ActiveWorkerCount"] == 0
            and run_c["tier2LivePrototypes"] == 4
            and run_c["postDisposeZeroLeak"] is True
            and diff_worker_vs_sync_t2["max_rgb_diff"] == 0
        )
        worker_fail_fallback_ok = (
            (run_c_fail["tier2ColdEntryBreakdown"] or {}).get("workerUsed") is False
            and (run_c_fail["tier2ColdEntryBreakdown"] or {}).get("workerFallbackUsed") is True
            and run_c_fail["tier2ActiveWorkerCount"] == 0
            and run_c_fail["tier2LivePrototypes"] == 4
            and run_c_fail["postDisposeZeroLeak"] is True
            and diff_worker_vs_fail_t2["max_rgb_diff"] == 0
        )
        shader_parity_ok = (
            parity_display["mae"] <= 0.05
            and parity_truegeo["mae"] <= 0.05
            and tel_split_disp.get("activePlanetVariantKey") == "tier1_global_albedo"
            and tel_split_tg.get("activePlanetVariantKey") == "tier2_planet_only_albedo"
        )

        check1_pass = (
            boot_invariant_ok
            and worker_on_ok
            and worker_off_ok
            and worker_fail_fallback_ok
            and shader_parity_ok
        )
        gates["check1_coldstart_h5d_vs_h5e_and_shader_parity"] = check1_pass
        print(
            f"  -> boot={run_b['initialBootDownloadBytes']}B (1 prog, 0W) | "
            f"bootCompile H5d={boot_a_ms:.1f}ms -> H5e={boot_b_ms:.1f}ms | "
            f"T2 mainBlock={parse_main_b_ms:.1f}ms workerWall={parse_worker_b_ms:.1f}ms | "
            f"parity disp/tg MAE={parity_display['mae']}/{parity_truegeo['mae']} | pass={check1_pass}",
            flush=True,
        )

        # =====================================================================
        # CHECK 2: H7 Launch Fidelity (6 Keyframes S1 & S2 + Tier B f042),
        #          0 LSB Outside ROI, Dynamic OFF 0 LSB Restore & Deck Guard CE-H5E-1
        # =====================================================================
        print("[H5e-Checks] (2/4) H7 6-keyframe fidelity (S1/S2/TierB), 0 LSB outside ROI, OFF restore & deck guard...", flush=True)

        ctx_h7 = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_h7 = ctx_h7.new_page()
        drv_h7 = H5ePageDriver(p_h7, label="h7_launch_fidelity_and_guard")
        drv_h7.goto_and_wait_ready(
            f"{h5e_base_url}?headless=1&w=1280&h=720&tier=tier1_global&tier1U=0.0&display=display_enhanced"
        )

        rep_t1_h7 = drv_h7.get_loading_report()
        t1_zero_ok = (
            rep_t1_h7["initialBootDownloadBytes"] == EXPECTED_TIER1_BOOT_BYTES
            and rep_t1_h7["orbitalGlbDownloadBytes"] == 0
            and rep_t1_h7["coastDownloadBytes"] == 0
            and rep_t1_h7["h7DownloadBytes"] == 0
        )

        # Enter static Tier 0 Coast Shot 1 (do NOT click launch yet!)
        drv_h7.navigate_to_tier("tier0_coast", {"coastShot": "coast_establishing", "coastQualityTier": "C"})
        rep_t0_static = drv_h7.get_loading_report()
        h7_t0_static = drv_h7.get_h7_launch_telemetry()
        t0_static_zero_h7_ok = (
            rep_t0_static["h7DownloadBytes"] == 0
            and rep_t0_static["orbitalGlbDownloadBytes"] == 0
            and h7_t0_static["dynamicTexHandles"] == 0
            and h7_t0_static["activeTextureUnitsUsed"] == 1
        )

        s1_manifest = get_h7_manifest("shot1")
        s2_manifest = get_h7_manifest("shot2")

        def verify_h7_keyframe(
            shot_id: str,
            h7_shot_key: str,
            quality_tier: str,
            frame_idx: int,
            save_jpg_name: Optional[str],
        ) -> Dict[str, Any]:
            drv_h7.navigate_to_tier(
                "tier0_coast",
                {
                    "coastShot": shot_id,
                    "coastQualityTier": quality_tier,
                    "coastDeckState": "base_18_5m",
                },
            )
            seek_res = drv_h7.seek_coastal_launch_frame(frame_idx, {"coastShot": shot_id})
            h7_tel = drv_h7.get_h7_launch_telemetry()
            rep_now = drv_h7.get_loading_report()
            captured_rgb = drv_h7.capture_canvas_rgb(None)

            static_key = f"{quality_tier}:{shot_id}:base_18_5m:720p"
            static_rgb = get_h6b_ref(static_key)
            manifest = s1_manifest if h7_shot_key == "shot1" else s2_manifest
            frame_rec = manifest["frames"][frame_idx]

            # Exact offline composite reference + dynamic alpha mask
            ref_comp_rgb, dyn_mask_l = composite_h7_reference_pure_pillow(static_rgb, h7_dir, frame_rec)
            outside_mask_l = ImageChops.invert(dyn_mask_l)

            diff_full = compute_image_diff(ref_comp_rgb, captured_rgb)
            diff_outside = compute_masked_diff(captured_rgb, static_rgb, outside_mask_l)
            diff_inside = compute_masked_diff(captured_rgb, ref_comp_rgb, dyn_mask_l)

            # Optional cross-check against H7 pre-exported deliverables/frames/h7_{shot}_onTier{C,B}_f{f:03d}_720p.png
            pre_export_path = (
                h7_dir
                / "deliverables"
                / "frames"
                / f"h7_{h7_shot_key}_onTier{quality_tier}_f{frame_idx:03d}_720p.png"
            )
            pre_export_diff = None
            if pre_export_path.is_file():
                with Image.open(pre_export_path) as pim:
                    pre_rgb = pim.convert("RGB")
                pre_export_diff = compute_image_diff(pre_rgb, captured_rgb)

            # Save compact JPEG Q=90 ONLY AFTER lossless in-memory verification!
            jpg_saved_path = None
            if save_jpg_name:
                jpg_path = FRAMES_DIR / save_jpg_name
                save_rgb_jpeg(captured_rgb, jpg_path, quality=90)
                saved_frames.append(str(jpg_path))
                jpg_saved_path = str(jpg_path)

            kf_pass = (
                bool(seek_res.get("seeked"))
                and diff_outside["max_rgb_diff"] == 0
                and diff_full["mae"] <= 0.05
                and diff_full["max_rgb_diff"] <= 1
                and (pre_export_diff is None or (pre_export_diff["mae"] <= 0.05 and pre_export_diff["max_rgb_diff"] <= 1))
                and int(h7_tel.get("activeTextureUnitsUsed") or 0) <= 16
                and int(h7_tel.get("dynamicTexHandles") or 0) <= 3
                and int(rep_now.get("orbitalGlbDownloadBytes") or 0) == 0
            )
            return {
                "shotId": shot_id,
                "h7ShotKey": h7_shot_key,
                "qualityTier": quality_tier,
                "frame": frame_idx,
                "kinematics": h7_tel.get("kinematics"),
                "activeTextureUnitsUsed": h7_tel.get("activeTextureUnitsUsed"),
                "dynamicTexHandles": h7_tel.get("dynamicTexHandles"),
                "orbitalGlbDownloadBytes": rep_now.get("orbitalGlbDownloadBytes"),
                "outsideRoiVsStatic": diff_outside,
                "insideRoiVsRef": diff_inside,
                "fullFrameVsOfflineRef": diff_full,
                "fullFrameVsH7PreExported": pre_export_diff,
                "savedJpg": jpg_saved_path,
                "pass": kf_pass,
            }

        shot1_tierC_results: List[Dict[str, Any]] = []
        for f_idx in MANDATED_H7_KEYFRAMES:
            shot1_tierC_results.append(
                verify_h7_keyframe(
                    "coast_establishing",
                    "shot1",
                    "C",
                    f_idx,
                    f"h5e_t0_launch_s1_tierC_f{f_idx:03d}.jpg",
                )
            )
        h7_after_s1 = drv_h7.get_h7_launch_telemetry()
        rep_after_s1 = drv_h7.get_loading_report()
        s1_bytes_ok = (
            h7_after_s1["h7RoiPngBytes"] == EXPECTED_H7_SHOT1_ROI_BYTES
            and h7_after_s1["h7ManifestBytes"] == EXPECTED_H7_SHOT1_MANIFEST_BYTES
            and rep_after_s1["orbitalGlbDownloadBytes"] == 0
        )

        shot2_tierC_results: List[Dict[str, Any]] = []
        for f_idx in MANDATED_H7_KEYFRAMES:
            save_name = f"h5e_t0_launch_s2_tierC_f{f_idx:03d}.jpg" if f_idx in (42, 56) else None
            shot2_tierC_results.append(
                verify_h7_keyframe("coast_waterline_upward", "shot2", "C", f_idx, save_name)
            )
        h7_after_s2 = drv_h7.get_h7_launch_telemetry()
        rep_after_s2 = drv_h7.get_loading_report()
        s2_roi_delta = h7_after_s2["h7RoiPngBytes"] - h7_after_s1["h7RoiPngBytes"]
        s2_mf_delta = h7_after_s2["h7ManifestBytes"] - h7_after_s1["h7ManifestBytes"]
        s2_bytes_ok = (
            s2_roi_delta == EXPECTED_H7_SHOT2_ROI_BYTES
            and s2_mf_delta == EXPECTED_H7_SHOT2_MANIFEST_BYTES
            and rep_after_s2["orbitalGlbDownloadBytes"] == 0
        )

        # Shot 1 f042 on Tier B (zero extra H7 download!)
        shot1_tierB_f042 = verify_h7_keyframe(
            "coast_establishing", "shot1", "B", 42, "h5e_t0_launch_s1_tierB_f042.jpg"
        )
        h7_after_tierB = drv_h7.get_h7_launch_telemetry()
        tierB_reuse_h7_ok = (
            h7_after_tierB["h7DownloadBytes"] == h7_after_s2["h7DownloadBytes"]
            and shot1_tierB_f042["pass"] is True
        )

        # Dynamic OFF 0 LSB restore on Shot 1 Tier C
        drv_h7.navigate_to_tier(
            "tier0_coast",
            {"coastShot": "coast_establishing", "coastQualityTier": "C", "coastDeckState": "base_18_5m"},
        )
        drv_h7.set_dynamic_layer_enabled(False)
        h7_off_tel = drv_h7.get_h7_launch_telemetry()
        img_off_s1 = drv_h7.capture_canvas_rgb(None)
        diff_off_restore = compute_image_diff(
            get_h6b_ref("C:coast_establishing:base_18_5m:720p"), img_off_s1
        )
        save_rgb_jpeg(img_off_s1, FRAMES_DIR / "h5e_t0_static_off_restore_s1.jpg", quality=90)
        saved_frames.append(str(FRAMES_DIR / "h5e_t0_static_off_restore_s1.jpg"))
        off_restore_ok = (
            diff_off_restore["max_rgb_diff"] == 0
            and diff_off_restore["mae"] == 0.0
            and h7_off_tel["dynamicTexHandles"] == 0
            and h7_off_tel["dynamicLayerEnabled"] is False
        )

        # CE-H5E-1 Deck Guard: upgraded_26_5m blocks H7 launch & preserves 0 LSB static plate
        drv_h7.set_facility_build_state({"coastDeckState": "upgraded_26_5m"})
        guard_attempt = drv_h7.start_coastal_launch()
        h7_guard_tel = drv_h7.get_h7_launch_telemetry()
        img_guard_up8m = drv_h7.capture_canvas_rgb(None)
        diff_guard_static = compute_image_diff(
            get_h6b_ref("C:coast_establishing:upgraded_26_5m:720p"), img_guard_up8m
        )
        deck_guard_block_ok = (
            guard_attempt.get("started") is False
            and guard_attempt.get("blocked") is True
            and guard_attempt.get("launchBlockedByDeckUpgrade") is True
            and h7_guard_tel["dynamicLayerEnabled"] is False
            and h7_guard_tel["dynamicTexHandles"] == 0
            and diff_guard_static["max_rgb_diff"] == 0
            and diff_guard_static["mae"] == 0.0
        )

        # 1-click recovery: switchToBaseAndLaunch() -> switches back to base_18_5m and activates H7!
        recover_res = drv_h7.switch_to_base_and_launch({"autoplay": False, "startFrame": 42})
        h7_recover_tel = drv_h7.get_h7_launch_telemetry()
        fbs_after_recover = drv_h7.get_facility_build_state()
        deck_guard_recover_ok = (
            recover_res.get("started") is True
            and recover_res.get("blocked") is False
            and fbs_after_recover["coastDeckState"] == "base_18_5m"
            and h7_recover_tel["dynamicLayerEnabled"] is True
            and h7_recover_tel["dynamicTexHandles"] == 3
            and drv_h7.get_loading_report()["orbitalGlbDownloadBytes"] == 0
        )

        drv_h7.check_gl_error("h7_launch_fidelity_pre_dispose")
        dispose_records["h7_launch_fidelity_and_guard"] = drv_h7.dispose_and_verify()
        error_records["h7_launch_fidelity_and_guard"] = drv_h7.error_summary()
        p_h7.close()
        ctx_h7.close()

        all_kf_ok = (
            all(r["pass"] for r in shot1_tierC_results)
            and all(r["pass"] for r in shot2_tierC_results)
            and tierB_reuse_h7_ok
        )
        check2_pass = (
            t1_zero_ok
            and t0_static_zero_h7_ok
            and s1_bytes_ok
            and s2_bytes_ok
            and all_kf_ok
            and off_restore_ok
            and deck_guard_block_ok
            and deck_guard_recover_ok
            and bool(dispose_records["h7_launch_fidelity_and_guard"].get("zeroLeak"))
        )
        gates["check2_h7_launch_fidelity_0lsb_and_deck_guard"] = check2_pass
        print(
            f"  -> staticH7=0B | S1={h7_after_s1['h7RoiPngBytes']}B S2=+{s2_roi_delta}B glb=0 | "
            f"allKf={all_kf_ok} off0LSB={off_restore_ok} deckGuard={deck_guard_block_ok} recover={deck_guard_recover_ok} pass={check2_pass}",
            flush=True,
        )

        # =====================================================================
        # CHECK 3: Cross-Tier Mission Sync, Mid-Crossing Roundtrip (diff==0)
        #          & 3-Round Launch + 4-Tier Cycle Handle Stability + Zero Leak
        # =====================================================================
        print("[H5e-Checks] (3/4) Unified mission flow, mid-crossing roundtrip, 3-round launch stability & zero-leak...", flush=True)

        ctx_m = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_m = ctx_m.new_page()
        drv_m = H5ePageDriver(p_m, label="mission_sync_3round")
        drv_m.goto_and_wait_ready(
            f"{h5e_base_url}?headless=1&w=1280&h=720&tier=tier1_global&tier1U=0.0&display=display_enhanced&ringMode=RingAuto"
        )

        # Step 1: Tier 0 Coast Launch -> missionState.phase == 'coastal_launch', dynamicTexHandles == 3
        drv_m.navigate_to_tier("tier0_coast", {"coastShot": "coast_establishing", "coastQualityTier": "C"})
        drv_m.seek_coastal_launch_frame(42, {"coastShot": "coast_establishing"})
        ms_t0 = drv_m.get_mission_state()
        h7_m_t0 = drv_m.get_h7_launch_telemetry()

        # Step 2: Tier 1 Global -> missionState.phase == 'orbital_transit', dynamicTexHandles == 0!
        drv_m.navigate_to_tier("tier1_global")
        ms_t1 = drv_m.get_mission_state()
        h7_m_t1 = drv_m.get_h7_launch_telemetry()

        # Step 3: Tier 2 Approach -> orbital_transit, dynamicTexHandles == 0
        drv_m.set_state({"tier2Preset": "key_1800m"})
        drv_m.navigate_to_tier("tier2_approach")
        ms_t2 = drv_m.get_mission_state()
        h7_m_t2 = drv_m.get_h7_launch_telemetry()

        # Step 4: Tier 3 Local Crossing (tLocal=4.60 s, paused, RingAuto)
        drv_m.set_state({
            "activeTier": "tier3_local",
            "tLocal": 4.6,
            "camera": "cam_scale_tracking_10s",
            "ringStructMode": "RingAuto",
            "transportPlaying": False,
        })
        drv_m.wait_for_ring_ready(15000)
        drv_m.render_now()
        ms_t3_46 = drv_m.get_mission_state()
        aud_t3_before = drv_m.get_climber_audit()
        img_mc_before = drv_m.capture_canvas_rgb("h5e_t3_midcross_before.png")
        saved_frames.append(str(FRAMES_DIR / "h5e_t3_midcross_before.png"))

        # Mid-crossing roundtrip: Tier 3 (t=4.60) -> Tier 0 Coast + H7 launch f042 -> Tier 3 (t=4.60)
        drv_m.navigate_to_tier("tier0_coast", {"coastShot": "coast_establishing", "coastQualityTier": "C"})
        drv_m.seek_coastal_launch_frame(42, {"coastShot": "coast_establishing"})
        tel_mid_coast = drv_m.get_telemetry()
        drv_m.navigate_to_tier("tier3_local")
        drv_m.wait_for_ring_ready(15000)
        drv_m.render_now()
        h7_after_return_t3 = drv_m.get_h7_launch_telemetry()
        aud_t3_after = drv_m.get_climber_audit()
        img_mc_after = drv_m.capture_canvas_rgb("h5e_t3_midcross_after.png")
        saved_frames.append(str(FRAMES_DIR / "h5e_t3_midcross_after.png"))
        diff_midcross = compute_image_diff(img_mc_before, img_mc_after)

        # Check t=4.8 s RingAuto w==1.0 & t=9.6 s docked_hold
        drv_m.set_state({"activeTier": "tier3_local", "tLocal": 4.8, "ringStructMode": "RingAuto", "transportPlaying": False})
        ring_aud_48 = drv_m.wait_for_ring_ready(15000)
        w_48 = compact_ring_weights(ring_aud_48["perRingTable"])
        ring0_w_48 = (w_48.get("ring_0") or {}).get("effectiveWeight", 0.0)

        drv_m.set_state({"activeTier": "tier3_local", "tLocal": 9.6, "ringStructMode": "RingAuto", "transportPlaying": False})
        drv_m.wait_for_ring_ready(15000)
        drv_m.render_now()
        ms_t3_96 = drv_m.get_mission_state()

        mission_and_midcross_ok = (
            ms_t0["phase"] == "coastal_launch"
            and h7_m_t0["dynamicTexHandles"] == 3
            and ms_t1["phase"] == "orbital_transit"
            and h7_m_t1["dynamicTexHandles"] == 0
            and ms_t2["phase"] == "orbital_transit"
            and h7_m_t2["dynamicTexHandles"] == 0
            and ms_t3_46["phase"] == "ring0_crossing"
            and ms_t3_46["climberCount"] == 1
            and aud_t3_before["inCurrentInstances"] == 1
            and abs(float(tel_mid_coast["t"]) - 4.6) < 1e-4
            and h7_after_return_t3["dynamicTexHandles"] == 0
            and aud_t3_after["inCurrentInstances"] == 1
            and aud_t3_after["inEvalClimberInstances"] == 1
            and diff_midcross["max_rgb_diff"] == 0
            and ring0_w_48 >= 0.99
            and ms_t3_96["phase"] == "docked_hold"
        )

        # 3 Full Rounds of (Tier 0 H7 Launch f042 -> Tier 1 -> Tier 2 -> Tier 3 -> Tier 0 static)
        # First warm all tiers cleanly on Tier 0 static, then measure Round 1..3 stability!
        drv_m.navigate_to_tier("tier0_coast", {"coastShot": "coast_establishing", "coastQualityTier": "C"})
        drv_m.set_dynamic_layer_enabled(False)
        dl_baseline_3rnd = int(drv_m.get_loading_report()["totalDownloadBytes"])

        round_summaries: List[Dict[str, Any]] = []
        peak_handles_all = 0
        h7_released_on_leave_all = True
        zero_extra_dl_3rnd = True

        for rnd in range(1, 4):
            drv_m.navigate_to_tier("tier0_coast", {"coastShot": "coast_establishing", "coastQualityTier": "C"})
            drv_m.seek_coastal_launch_frame(42, {"coastShot": "coast_establishing"})
            gh_t0_launch = drv_m.get_gpu_handles()

            drv_m.navigate_to_tier("tier1_global")
            gh_t1 = drv_m.get_gpu_handles()
            if int(gh_t1.get("h7DynamicTexHandles") or 0) != 0:
                h7_released_on_leave_all = False

            drv_m.navigate_to_tier("tier2_approach")
            gh_t2 = drv_m.get_gpu_handles()
            if int(gh_t2.get("h7DynamicTexHandles") or 0) != 0:
                h7_released_on_leave_all = False

            drv_m.navigate_to_tier("tier3_local")
            gh_t3 = drv_m.get_gpu_handles()
            if int(gh_t3.get("h7DynamicTexHandles") or 0) != 0:
                h7_released_on_leave_all = False

            drv_m.navigate_to_tier("tier0_coast", {"coastShot": "coast_establishing", "coastQualityTier": "C"})
            drv_m.set_dynamic_layer_enabled(False)
            gh_t0_end = drv_m.get_gpu_handles()
            rep_end = drv_m.get_loading_report()
            if int(rep_end["totalDownloadBytes"]) != dl_baseline_3rnd:
                zero_extra_dl_3rnd = False

            rnd_peak = max(
                int(gh_t0_launch["totalHandles"]),
                int(gh_t1["totalHandles"]),
                int(gh_t2["totalHandles"]),
                int(gh_t3["totalHandles"]),
                int(gh_t0_end["totalHandles"]),
            )
            peak_handles_all = max(peak_handles_all, rnd_peak)
            round_summaries.append({
                "round": rnd,
                "tier0LaunchHandles": int(gh_t0_launch["totalHandles"]),
                "tier0LaunchH7Tex": int(gh_t0_launch.get("h7DynamicTexHandles") or 0),
                "tier1Handles": int(gh_t1["totalHandles"]),
                "tier2Handles": int(gh_t2["totalHandles"]),
                "tier3Handles": int(gh_t3["totalHandles"]),
                "residentEndHandles": int(gh_t0_end["totalHandles"]),
                "residentEndGpuBytes": int(gh_t0_end["totalGpuBytes"]),
                "peakHandles": rnd_peak,
            })

        handles_no_growth_ok = (
            round_summaries[0]["residentEndHandles"] == round_summaries[1]["residentEndHandles"] == round_summaries[2]["residentEndHandles"]
            and round_summaries[0]["peakHandles"] == round_summaries[1]["peakHandles"] == round_summaries[2]["peakHandles"]
            and round_summaries[0]["residentEndGpuBytes"] == round_summaries[2]["residentEndGpuBytes"]
        )

        drv_m.check_gl_error("mission_sync_3round_pre_dispose")
        disp_m = drv_m.dispose_and_verify()
        dispose_records["mission_sync_3round"] = disp_m
        error_records["mission_sync_3round"] = drv_m.error_summary()
        p_m.close()
        ctx_m.close()

        dispose_m_ok = (
            disp_m.get("totalRemainingHandles") == 0
            and disp_m.get("activeRafCount") == 0
            and disp_m.get("activeWorkerCount") == 0
            and disp_m.get("zeroLeak") is True
        )
        check3_pass = (
            mission_and_midcross_ok
            and h7_released_on_leave_all
            and zero_extra_dl_3rnd
            and handles_no_growth_ok
            and dispose_m_ok
        )
        gates["check3_3round_launch_mission_sync_and_zero_leak"] = check3_pass
        print(
            f"  -> missionSync={mission_and_midcross_ok} midCrossDiff={diff_midcross['max_rgb_diff']} "
            f"3rndHandles={round_summaries[0]['residentEndHandles']}->{round_summaries[2]['residentEndHandles']} "
            f"peak={peak_handles_all} releaseOnLeave={h7_released_on_leave_all} "
            f"zeroLeak={dispose_m_ok} pass={check3_pass}",
            flush=True,
        )

        # =====================================================================
        # CHECK 4: Interactive HUD Captures, ALL 4 Untouched Fallbacks, 403 Guard
        #          & H5dBenchCompare Anti-Spoofing Validation
        # =====================================================================
        print("[H5e-Checks] (4/4) Interactive HUD captures, 4 fallback links, 403 guard & anti-spoofing check...", flush=True)

        ctx_ui = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        p_ui = ctx_ui.new_page()
        drv_ui = H5ePageDriver(p_ui, label="interactive_hud_h5e")
        drv_ui.goto_and_wait_ready(
            f"{h5e_base_url}?w=1280&h=720&tier=tier0_coast&coastShot=coast_establishing"
        )

        # Capture 1: Tier 0 Shot 1 f042 live H7 launch controls & coastal_launch mission badge
        drv_ui.seek_coastal_launch_frame(42, {"coastShot": "coast_establishing"})
        p_ui.wait_for_timeout(150)
        hud_t0_launch_png = FRAMES_DIR / "h5e_ui_hud_tier0_launch.png"
        p_ui.screenshot(path=str(hud_t0_launch_png))
        saved_frames.append(str(hud_t0_launch_png))

        hud_launch_state = p_ui.evaluate(
            """() => ({
                missionText: (document.getElementById('missionPhaseBadge') || {}).textContent || '',
                launchKin: (document.getElementById('launchKinematicsTxt') || {}).textContent || '',
                guardDisplay: getComputedStyle(document.getElementById('launchDeckGuardBanner')).display,
            })"""
        )

        # Capture 2: Switch to upgraded_26_5m showing CE-H5E-1 Deck Guard warning banner & 1-click button
        drv_ui.set_facility_build_state({"coastDeckState": "upgraded_26_5m"})
        p_ui.evaluate(
            """() => {
                const el = document.getElementById('launchDeckGuardBanner');
                if (el) el.scrollIntoView({ block: 'center' });
            }"""
        )
        p_ui.wait_for_timeout(150)
        hud_deck_guard_png = FRAMES_DIR / "h5e_ui_hud_deck_guard_8m.png"
        p_ui.screenshot(path=str(hud_deck_guard_png))
        saved_frames.append(str(hud_deck_guard_png))

        hud_guard_state = p_ui.evaluate(
            """() => ({
                guardDisplay: getComputedStyle(document.getElementById('launchDeckGuardBanner')).display,
                switchBtnVisible: getComputedStyle(document.getElementById('btnSwitchBaseAndLaunch')).display !== 'none',
            })"""
        )

        # Verify ALL 4 untouched fallback links exist in DOM & return HTTP 200
        fallback_hrefs = p_ui.evaluate(
            """() => Array.from(document.querySelectorAll('a.fallback-link')).map(a => a.getAttribute('href'))"""
        )
        expected_fallbacks = [
            "/exp_elevator_h5d/web/index.html",
            "/exp_elevator_h5c/web/index.html",
            "/exp_elevator_h5b/web/index.html",
            "/exp_elevator_h4d/web/index.html",
        ]
        fallback_http = {}
        for href in expected_fallbacks:
            fallback_http[href] = check_http_status(f"http://127.0.0.1:{port}{href}")

        forbidden_403 = check_forbidden_fault_map_403(port)

        # Anti-spoofing negative checks via H5dBenchCompare.validateBenchReport
        antispoof_results = p_ui.evaluate(
            """() => {
                const negCorrupt = window.H5dBenchCompare.validateBenchReport('{bad json');
                const fakeSpoof = {
                    schemaVersion: 'h5c_gpu_bench_report_v1',
                    realHardwareGpuTested: true,
                    backendClassification: {
                        backendClass: 'hardware_gpu',
                        hardwareGpuMeasured: true,
                        unmaskedRenderer: 'ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)))',
                        effectiveRenderer: 'ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)))',
                    },
                    shaderCompileMs: { coldRecompileTotalMs: 10, capturedPlayerBootTotalMs: 10 },
                    frameIntervals_raf_continuous: [],
                    frameIntervals_readpixels_sync_h5b_matched: [],
                };
                const negSpoof = window.H5dBenchCompare.validateBenchReport(fakeSpoof);
                return { negCorrupt, negSpoof };
            }"""
        )

        drv_ui.check_gl_error("interactive_hud_pre_dispose")
        dispose_records["interactive_hud_h5e"] = drv_ui.dispose_and_verify()
        error_records["interactive_hud_h5e"] = drv_ui.error_summary()
        p_ui.close()
        ctx_ui.close()

        fallbacks_ok = (
            all(href in fallback_hrefs for href in expected_fallbacks)
            and all(res["ok"] for res in fallback_http.values())
        )
        antispoof_ok = (
            antispoof_results["negCorrupt"].get("ok") is False
            and antispoof_results["negSpoof"].get("ok") is False
            and antispoof_results["negSpoof"].get("errorCode") == "SPOOFED_HARDWARE_BACKEND"
        )
        hud_ok = (
            hud_t0_launch_png.is_file()
            and hud_deck_guard_png.is_file()
            and "COASTAL LAUNCH" in hud_launch_state["missionText"]
            and hud_launch_state["guardDisplay"] == "none"
            and hud_guard_state["guardDisplay"] != "none"
            and hud_guard_state["switchBtnVisible"] is True
        )

        check4_pass = (
            hud_ok
            and fallbacks_ok
            and forbidden_403["blocked_403"] is True
            and antispoof_ok
            and bool(dispose_records["interactive_hud_h5e"].get("zeroLeak"))
        )
        gates["check4_hud_captures_4fallbacks_and_403_guard"] = check4_pass
        print(
            f"  -> hud={hud_ok} fallbacks4={fallbacks_ok} 403={forbidden_403['status']} "
            f"antispoof={antispoof_ok} pass={check4_pass}",
            flush=True,
        )

        zero_leak_all = all(
            bool(d.get("zeroLeak")) and int(d.get("activeWorkerCount") or 0) == 0
            for d in dispose_records.values()
        )
        zero_errors_all = all(bool(e.get("zero_unexpected_errors")) for e in error_records.values())
        gates["checks_zero_leak_all_pages"] = zero_leak_all
        gates["checks_zero_unexpected_errors_all_pages"] = zero_errors_all

        checks_pass = all(gates.values())
        checks_elapsed_s = round(time.perf_counter() - t0, 2)

        env_info = {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "playwright": importlib.metadata.version("playwright"),
            "pillow": importlib.metadata.version("Pillow"),
            "chromium_args": list(CHROMIUM_ARGS),
        }

        return sanitize_json({
            "checks_elapsed_s": checks_elapsed_s,
            "checks_pass": checks_pass,
            "gates": gates,
            "environment": env_info,
            "check1_coldstart_h5d_vs_h5e_and_shader_parity": {
                "coldstartComparisonJson": str(COLDSTART_COMPARE_PATH),
                "bootInvariantOk": boot_invariant_ok,
                "workerOnOk": worker_on_ok,
                "workerOffFallbackOk": worker_off_ok,
                "workerSimulatedFailureFallbackOk": worker_fail_fallback_ok,
                "shaderParityOk": shader_parity_ok,
                "deltas": coldstart_comparison["deltas_h5e_worker_on_vs_h5d_baseline"],
                "shaderSplitComplexity": shader_split_metrics,
                "visualParity": coldstart_comparison["visual_parity"],
                "pass": check1_pass,
            },
            "check2_h7_launch_fidelity_0lsb_and_deck_guard": {
                "tier1ZeroInvariantOk": t1_zero_ok,
                "tier0StaticZeroH7Ok": t0_static_zero_h7_ok,
                "shot1DownloadBytes": {
                    "roiPngBytes": h7_after_s1["h7RoiPngBytes"],
                    "manifestBytes": h7_after_s1["h7ManifestBytes"],
                    "expectedRoiBytes": EXPECTED_H7_SHOT1_ROI_BYTES,
                    "orbitalGlbDownloadBytes": rep_after_s1["orbitalGlbDownloadBytes"],
                    "pass": s1_bytes_ok,
                },
                "shot2DownloadBytes": {
                    "roiPngDeltaBytes": s2_roi_delta,
                    "manifestDeltaBytes": s2_mf_delta,
                    "expectedRoiBytes": EXPECTED_H7_SHOT2_ROI_BYTES,
                    "orbitalGlbDownloadBytes": rep_after_s2["orbitalGlbDownloadBytes"],
                    "pass": s2_bytes_ok,
                },
                "shot1TierCKeyframes": shot1_tierC_results,
                "shot2TierCKeyframes": shot2_tierC_results,
                "shot1TierBf042": shot1_tierB_f042,
                "dynamicOffZeroLsbRestore": {
                    "diffVsStaticH6b": diff_off_restore,
                    "dynamicTexHandles": h7_off_tel["dynamicTexHandles"],
                    "pass": off_restore_ok,
                },
                "deckGuardCeH5e1": {
                    "blockedAttempt": {
                        "started": guard_attempt.get("started"),
                        "blocked": guard_attempt.get("blocked"),
                        "launchBlockedByDeckUpgrade": guard_attempt.get("launchBlockedByDeckUpgrade"),
                        "reason": guard_attempt.get("reason"),
                        "launchDisabledReason": guard_attempt.get("launchDisabledReason"),
                    },
                    "staticPlateZeroLsbDiff": diff_guard_static,
                    "blockPass": deck_guard_block_ok,
                    "switchToBaseAndLaunchPass": deck_guard_recover_ok,
                },
                "pass": check2_pass,
            },
            "check3_3round_launch_mission_sync_and_zero_leak": {
                "missionTransitions": {
                    "tier0Launch": ms_t0,
                    "tier1Global": ms_t1,
                    "tier2Approach": ms_t2,
                    "tier3Crossing46": ms_t3_46,
                    "tier3Docked96": ms_t3_96,
                },
                "midCrossingRoundtripDiff": diff_midcross,
                "ring0WeightAtT48": ring0_w_48,
                "climberAuditBefore": aud_t3_before,
                "climberAuditAfter": aud_t3_after,
                "threeRoundCycle": {
                    "rounds": round_summaries,
                    "peakHandles": peak_handles_all,
                    "handlesNoGrowth": handles_no_growth_ok,
                    "h7ReleasedOnLeaveAll": h7_released_on_leave_all,
                    "zeroExtraDownloadBytes": zero_extra_dl_3rnd,
                },
                "dispose": disp_m,
                "pass": check3_pass,
            },
            "check4_hud_captures_4fallbacks_and_403_guard": {
                "hudTier0LaunchPng": str(hud_t0_launch_png),
                "hudDeckGuard8mPng": str(hud_deck_guard_png),
                "hudLaunchState": hud_launch_state,
                "hudGuardState": hud_guard_state,
                "fallbackHrefs": fallback_hrefs,
                "fallbackHttp": fallback_http,
                "forbiddenFaultMap403": forbidden_403,
                "antiSpoofingValidation": antispoof_results,
                "pass": check4_pass,
            },
            "zero_leak_dispose": {
                "pages": dispose_records,
                "pass": zero_leak_all,
            },
            "errors": {
                "pages": error_records,
                "pass": zero_errors_all,
            },
            "saved_frames": saved_frames,
        })
    finally:
        browser.close()


# =============================================================================
# 4. Phase 2 (`--phase bench`): Solo `?bench=1` + Live RTX 3050 Archive Compare
# =============================================================================


def validate_h5e_bench_report_schema(report: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
    if not isinstance(report, dict):
        return False, {"error": "Bench report is not a JSON object"}

    raf_rows = report.get("frameIntervals_raf_continuous")
    sync_rows = report.get("frameIntervals_readpixels_sync_h5b_matched")
    backend_cls = report.get("backendClassification") or {}
    compile_obj = report.get("shaderCompileMs") or {}
    load_waits = report.get("progressiveLoadWaitsMs")
    vram_life = report.get("vramAndHandleLifecycle") or {}
    h5d_diag = report.get("h5dDiagnostics") or {}
    h5e_opt = report.get("h5eOptimizations") or {}
    opt_a = h5e_opt.get("optimizationA_shaderSplitAndParallelCompile") or {}
    opt_b = h5e_opt.get("optimizationB_workerGlbDecode") or {}
    t2_bd = h5d_diag.get("tier2ColdEntryBreakdown") or {}

    def _find_row(rows: Any, sid: str) -> Optional[Dict[str, Any]]:
        if not isinstance(rows, list):
            return None
        for r in rows:
            if isinstance(r, dict) and r.get("scenarioId") == sid:
                return r
        return None

    raf_off = _find_row(raf_rows, "tier3_crossing_t4p8_ringOff")
    raf_auto = _find_row(raf_rows, "tier3_crossing_t4p8_ringAuto")
    sync_off = _find_row(sync_rows, "tier3_crossing_t4p8_ringOff")
    sync_auto = _find_row(sync_rows, "tier3_crossing_t4p8_ringAuto")

    raf_draws_matched = bool(
        raf_off is not None
        and raf_auto is not None
        and raf_off.get("mainDraws") == raf_auto.get("mainDraws")
        and raf_off.get("totalDraws") == raf_auto.get("totalDraws")
    )
    sync_draws_matched = bool(
        sync_off is not None
        and sync_auto is not None
        and sync_off.get("mainDraws") == sync_auto.get("mainDraws")
        and sync_off.get("globalShadowDraws") == sync_auto.get("globalShadowDraws")
        and sync_off.get("localShadowDraws") == sync_auto.get("localShadowDraws")
        and sync_off.get("totalDraws") == sync_auto.get("totalDraws")
    )

    checks = {
        "schemaVersion_is_h5c_gpu_bench_report_v1": report.get("schemaVersion") == "h5c_gpu_bench_report_v1",
        "backendClass_is_software_swiftshader": backend_cls.get("backendClass") == "software_swiftshader",
        "realHardwareGpuTested_is_false": report.get("realHardwareGpuTested") is False,
        "shaderCompileMs_totalCompileLinkMs_gt_0": (
            isinstance(compile_obj.get("totalCompileLinkMs"), (int, float))
            and float(compile_obj["totalCompileLinkMs"]) > 0.0
        ),
        "raf_continuous_has_7_rows": isinstance(raf_rows, list) and len(raf_rows) == 7,
        "readpixels_sync_has_7_rows": isinstance(sync_rows, list) and len(sync_rows) == 7,
        "matched_ringOff_vs_ringAuto_draws_t4p8": raf_draws_matched and sync_draws_matched,
        "progressiveLoadWaitsMs_present": isinstance(load_waits, dict) and len(load_waits) > 0,
        "vramAndHandleLifecycle_present": (
            isinstance(vram_life, dict)
            and int(vram_life.get("peakGpuHandles") or 0) > 0
            and int(vram_life.get("peakEstimatedVramBytes") or 0) > 0
        ),
        "h5dDiagnostics_tier2ColdEntryBreakdown_measured": (
            t2_bd.get("measured") is True
            and float(t2_bd.get("totalTier2FirstEntryMs") or 0.0) > 0.0
            and float(t2_bd.get("shaderCompileMs") or 0.0) > 0.0
        ),
        "h5eOptimizations_shaderSplit_and_worker_present": (
            opt_a.get("variantSplitEnabled") is True
            and isinstance(opt_a.get("parallelCompileSupported"), bool)
            and opt_b.get("workerUsed") is True
            and float(opt_b.get("glbParseWorkerWallMs") or 0.0) > 0.0
        ),
    }
    return all(checks.values()), {
        "checks": checks,
        "raf_t4p8_ringOff_draws": raf_off.get("draws") if raf_off else None,
        "raf_t4p8_ringAuto_draws": raf_auto.get("draws") if raf_auto else None,
        "sync_t4p8_ringOff_draws": sync_off.get("draws") if sync_off else None,
        "sync_t4p8_ringAuto_draws": sync_auto.get("draws") if sync_auto else None,
    }


def run_bench(
    pw: Playwright,
    h5e_base_url: str,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    bench_url = f"{h5e_base_url}?bench=1&w=1280&h=720&benchFrames=6&syncRounds=2&syncFrames=5"
    print(f"[H5e-Bench] Launching solo ?bench=1 run: {bench_url}", flush=True)

    browser = pw.chromium.launch(headless=True, args=CHROMIUM_ARGS)
    try:
        ctx = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        page = ctx.new_page()
        page.set_default_timeout(480000)
        drv = H5ePageDriver(page, label="solo_gpu_bench")

        cold_ms = drv.goto_and_wait_ready(bench_url, timeout_ms=60000)

        # Zero Playwright polling perturbation during solo benchmark execution (480s timeout)
        try:
            page.wait_for_function(
                "() => Boolean((window.__ELEVATOR_H5E__ && window.__ELEVATOR_H5E__.getLastBenchReport()) || window.__h5eBenchError)",
                timeout=480000,
            )
        except Exception as exc:
            diag = {}
            try:
                diag = page.evaluate(
                    """() => ({
                        err: window.__h5eBenchError || null,
                        prog: (document.getElementById('benchProgress') && document.getElementById('benchProgress').textContent) || '',
                        boot: (document.getElementById('bootStatus') && document.getElementById('bootStatus').textContent) || ''
                    })"""
                )
            except Exception:
                pass
            raise RuntimeError(
                f"H5e ?bench=1 wait failed ({exc}); diag={diag}; errors={drv.error_summary()}"
            ) from exc

        bench_err = page.evaluate("() => window.__h5eBenchError || null")
        if bench_err:
            raise RuntimeError(f"H5e ?bench=1 failed inside browser: {bench_err}")

        page.evaluate(
            "async () => { if (window.__ELEVATOR_H5E__.benchPromise) await window.__ELEVATOR_H5E__.benchPromise; }"
        )

        report = page.evaluate("() => window.__ELEVATOR_H5E__.getLastBenchReport()")
        schema_ok, schema_details = validate_h5e_bench_report_schema(report)

        # Invoke live UI RTX 3050 Archive Compare against freshly measured H5e SwiftShader baseline!
        comparison = drv.load_rtx3050_archive_and_compare()
        compare_ok = (
            isinstance(comparison, dict)
            and comparison.get("ok") is True
            and float((comparison.get("resolutionScaling") or {}).get("pixelCountRatio") or 0.0) == 3.65
            and len(comparison.get("scenarios") or []) == 7
            and (comparison.get("imported") or {}).get("backendClass") == "hardware_gpu"
            and (comparison.get("imported") or {}).get("realHardwareGpuTested") is True
            and (comparison.get("baseline") or {}).get("backendClass") == "software_swiftshader"
        )

        # Scroll Section 4 (Cold-Start Strip + RTX 3050 Compare Table) into view and capture HUD PNG!
        page.evaluate(
            """() => {
                const wrap = document.getElementById('benchCompareWrap') || document.getElementById('benchSummaryWrap');
                if (wrap) wrap.scrollIntoView({ block: 'center' });
            }"""
        )
        page.wait_for_timeout(180)

        hud_bench_png = FRAMES_DIR / "h5e_ui_hud_coldstart_and_rtx3050.png"
        page.screenshot(path=str(hud_bench_png))

        drv.check_gl_error("solo_bench_pre_dispose")
        post_bench_dispose = drv.dispose_and_verify()
        err_bench = drv.error_summary()

        if isinstance(report, dict):
            report["postBenchDispose"] = post_bench_dispose
            if isinstance(report.get("vramAndHandleLifecycle"), dict):
                report["vramAndHandleLifecycle"]["postBenchDispose"] = post_bench_dispose

        BENCH_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
        BENCH_JSON_PATH.write_text(json.dumps(sanitize_json(report), indent=2) + "\n", encoding="utf-8")

        COMPARE_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
        COMPARE_JSON_PATH.write_text(json.dumps(sanitize_json(comparison), indent=2) + "\n", encoding="utf-8")

        page.close()
        ctx.close()

        bench_elapsed_s = round(time.perf_counter() - t0, 2)
        dispose_ok = (
            bool(post_bench_dispose.get("zeroLeak"))
            and int(post_bench_dispose.get("totalRemainingHandles") or 0) == 0
            and int(post_bench_dispose.get("activeWorkerCount") or 0) == 0
        )
        bench_pass = (
            schema_ok
            and compare_ok
            and dispose_ok
            and bool(err_bench.get("zero_unexpected_errors"))
            and hud_bench_png.is_file()
        )
        print(
            f"[H5e-Bench] Completed in {bench_elapsed_s:.2f}s | schema={schema_ok} compareRtx3050={compare_ok} "
            f"zeroLeak={dispose_ok} zeroErr={err_bench.get('zero_unexpected_errors')} -> {BENCH_JSON_PATH}",
            flush=True,
        )

        return sanitize_json({
            "bench_elapsed_s": bench_elapsed_s,
            "bench_url": bench_url,
            "cold_boot_ms": cold_ms,
            "bench_json_path": str(BENCH_JSON_PATH),
            "comparison_json_path": str(COMPARE_JSON_PATH),
            "hud_bench_compare_png": str(hud_bench_png),
            "schema_validation_pass": schema_ok,
            "schema_validation_details": schema_details,
            "rtx3050_comparison_pass": compare_ok,
            "rtx3050_comparison_summary": {
                "resolutionScaling": comparison.get("resolutionScaling") if isinstance(comparison, dict) else None,
                "speedupSummary": comparison.get("speedupSummary") if isinstance(comparison, dict) else None,
                "shaderCompileComparison": comparison.get("shaderCompileComparison") if isinstance(comparison, dict) else None,
                "pairedRingAutoComparison": comparison.get("pairedRingAutoComparison") if isinstance(comparison, dict) else None,
                "hardwareCoverage": comparison.get("hardwareCoverage") if isinstance(comparison, dict) else None,
            },
            "bench_pass": bench_pass,
            "report_summary": {
                "schemaVersion": report.get("schemaVersion") if isinstance(report, dict) else None,
                "backendClassification": report.get("backendClassification") if isinstance(report, dict) else None,
                "realHardwareGpuTested": report.get("realHardwareGpuTested") if isinstance(report, dict) else None,
                "shaderCompileMs": report.get("shaderCompileMs") if isinstance(report, dict) else None,
                "pairedRingAutoDelta": report.get("pairedRingAutoDelta") if isinstance(report, dict) else None,
                "progressiveLoadWaitsMs": report.get("progressiveLoadWaitsMs") if isinstance(report, dict) else None,
                "vramAndHandleLifecycle": report.get("vramAndHandleLifecycle") if isinstance(report, dict) else None,
                "h5dDiagnostics": report.get("h5dDiagnostics") if isinstance(report, dict) else None,
                "h5eOptimizations": report.get("h5eOptimizations") if isinstance(report, dict) else None,
                "frameIntervals_raf_continuous": report.get("frameIntervals_raf_continuous") if isinstance(report, dict) else None,
                "frameIntervals_readpixels_sync_h5b_matched": report.get("frameIntervals_readpixels_sync_h5b_matched") if isinstance(report, dict) else None,
            },
            "postBenchDispose": post_bench_dispose,
            "errors": err_bench,
        })
    finally:
        browser.close()


# =============================================================================
# 5. Final Eval Report Assembly
# =============================================================================


def assemble_eval_report(
    checks_data: Dict[str, Any],
    bench_data: Dict[str, Any],
    port: int,
    h4c_dir: Optional[Path],
    h5_dir: Optional[Path],
    h6_dir: Optional[Path],
    h6b_dir: Optional[Path],
    h7_dir: Optional[Path],
    hw_bench_dir: Optional[Path],
) -> Tuple[Dict[str, Any], bool]:
    gates = dict(checks_data["gates"])
    gates["gpu_bench_schema_h5e_optimizations_and_matched_draws"] = bool(bench_data["schema_validation_pass"])
    gates["gpu_bench_rtx3050_live_comparison"] = bool(bench_data["rtx3050_comparison_pass"])
    gates["gpu_bench_post_dispose_zero_leak"] = (
        bool(bench_data["postBenchDispose"].get("zeroLeak"))
        and int(bench_data["postBenchDispose"].get("activeWorkerCount") or 0) == 0
    )
    gates["gpu_bench_zero_unexpected_errors"] = bool(bench_data["errors"]["zero_unexpected_errors"])

    overall_pass = all(gates.values())
    total_elapsed_s = round(
        float(checks_data["checks_elapsed_s"]) + float(bench_data["bench_elapsed_s"]), 2
    )

    saved_all_frames = list(checks_data.get("saved_frames") or [])
    if bench_data.get("hud_bench_compare_png"):
        saved_all_frames.append(str(bench_data["hud_bench_compare_png"]))

    report = sanitize_json({
        "schema_version": "1.0.0",
        "experiment_id": "H5E_COLDSTART_AND_LIVE_LAUNCH",
        "task_id": "04-H5e-ColdStartAndLiveLaunch",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "port": port,
        "h4c_dir": str(h4c_dir) if h4c_dir else None,
        "h5_dir": str(h5_dir) if h5_dir else None,
        "h6_dir": str(h6_dir) if h6_dir else None,
        "h6b_dir": str(h6b_dir) if h6b_dir else None,
        "h7_dir": str(h7_dir) if h7_dir else None,
        "hw_bench_dir": str(hw_bench_dir) if hw_bench_dir else None,
        "overall_pass": overall_pass,
        "gates": gates,
        "checks_elapsed_s": checks_data["checks_elapsed_s"],
        "bench_elapsed_s": bench_data["bench_elapsed_s"],
        "total_elapsed_s": total_elapsed_s,
        "environment": checks_data["environment"],
        "check1_coldstart_h5d_vs_h5e_and_shader_parity": checks_data["check1_coldstart_h5d_vs_h5e_and_shader_parity"],
        "check2_h7_launch_fidelity_0lsb_and_deck_guard": checks_data["check2_h7_launch_fidelity_0lsb_and_deck_guard"],
        "check3_3round_launch_mission_sync_and_zero_leak": checks_data["check3_3round_launch_mission_sync_and_zero_leak"],
        "check4_hud_captures_4fallbacks_and_403_guard": checks_data["check4_hud_captures_4fallbacks_and_403_guard"],
        "gpu_bench_swiftshader_and_rtx3050_compare": bench_data,
        "zero_leak_dispose": {
            "pages": {
                **checks_data["zero_leak_dispose"]["pages"],
                "solo_gpu_bench": bench_data["postBenchDispose"],
            },
            "pass": (
                bool(checks_data["zero_leak_dispose"]["pass"])
                and bool(bench_data["postBenchDispose"].get("zeroLeak"))
                and int(bench_data["postBenchDispose"].get("activeWorkerCount") or 0) == 0
            ),
        },
        "errors": {
            "pages": {
                **checks_data["errors"]["pages"],
                "solo_gpu_bench": bench_data["errors"],
            },
            "pass": (
                bool(checks_data["errors"]["pass"])
                and bool(bench_data["errors"]["zero_unexpected_errors"])
            ),
        },
        "saved_frames": saved_all_frames,
    })

    EVAL_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVAL_REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(f"\n=== H5e Evaluation Summary ({total_elapsed_s:.2f}s) ===", flush=True)
    for k, v in gates.items():
        print(f"  [{'PASS' if v else 'FAIL'}] {k}", flush=True)
    print(f"  H5e OVERALL: {'PASS' if overall_pass else 'FAIL'} -> {EVAL_REPORT_PATH}", flush=True)
    return report, overall_pass


# =============================================================================
# 6. CLI Entry Point
# =============================================================================


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Starfire H5e Automated Cold-Start Optimization, H7 Live Launch & GPU Compare Harness"
    )
    ap.add_argument(
        "--phase",
        choices=("checks", "bench", "all"),
        default="all",
        help="Execution phase: checks, bench, or all (default: all)",
    )
    ap.add_argument(
        "--port",
        type=int,
        default=8194,
        help="Local HTTP port for exp_elevator_h5e/web/serve.py (default: 8194)",
    )
    ap.add_argument("--h4c-dir", default=None, help="Optional read-only exp_elevator_h4c path")
    ap.add_argument("--h5-dir", default=None, help="Optional read-only exp_elevator_h5 path")
    ap.add_argument("--h6-dir", default=None, help="Optional read-only exp_elevator_h6 path")
    ap.add_argument("--h6b-dir", default=None, help="Optional read-only exp_elevator_h6b path")
    ap.add_argument("--h7-dir", default=None, help="Optional read-only exp_elevator_h7 path")
    ap.add_argument("--hw-bench-dir", default=None, help="Optional read-only exp_gpu_bench_hw path")
    args = ap.parse_args()

    h4c_dir = resolve_h4c_dir(args.h4c_dir)
    h5_dir = resolve_h5_dir(args.h5_dir)
    h6_dir = resolve_h6_dir(args.h6_dir)
    h6b_dir = resolve_h6b_dir(args.h6b_dir)
    h7_dir = resolve_h7_dir(args.h7_dir)
    hw_bench_dir = resolve_hw_bench_dir(args.hw_bench_dir)

    server_proc = start_local_server(
        args.port,
        h4c_dir=h4c_dir,
        h5_dir=h5_dir,
        h6_dir=h6_dir,
        h6b_dir=h6b_dir,
        h7_dir=h7_dir,
        hw_bench_dir=hw_bench_dir,
    )
    h5e_base_url = f"http://127.0.0.1:{args.port}/exp_elevator_h5e/web/index.html"
    h5d_base_url = f"http://127.0.0.1:{args.port}/exp_elevator_h5d/web/index.html"

    try:
        with sync_playwright() as pw:
            if args.phase == "checks":
                checks_data = run_checks(
                    pw, h5e_base_url, h5d_base_url, args.port, h4c_dir, h5_dir, h6_dir, h6b_dir, h7_dir, hw_bench_dir
                )
                CHECKS_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
                CHECKS_CACHE_PATH.write_text(
                    json.dumps(checks_data, indent=2) + "\n", encoding="utf-8"
                )
                return 0 if checks_data["checks_pass"] else 1

            if args.phase == "bench":
                if not CHECKS_CACHE_PATH.exists():
                    raise SystemExit(
                        f"Missing {CHECKS_CACHE_PATH}; run --phase checks first."
                    )
                checks_data = json.loads(CHECKS_CACHE_PATH.read_text(encoding="utf-8"))
                bench_data = run_bench(pw, h5e_base_url)
                _, ok = assemble_eval_report(
                    checks_data,
                    bench_data,
                    args.port,
                    h4c_dir,
                    h5_dir,
                    h6_dir,
                    h6b_dir,
                    h7_dir,
                    hw_bench_dir,
                )
                try:
                    CHECKS_CACHE_PATH.unlink()
                except OSError:
                    pass
                return 0 if ok else 1

            # --phase all
            checks_data = run_checks(
                pw, h5e_base_url, h5d_base_url, args.port, h4c_dir, h5_dir, h6_dir, h6b_dir, h7_dir, hw_bench_dir
            )
            bench_data = run_bench(pw, h5e_base_url)
            _, ok = assemble_eval_report(
                checks_data,
                bench_data,
                args.port,
                h4c_dir,
                h5_dir,
                h6_dir,
                h6b_dir,
                h7_dir,
                hw_bench_dir,
            )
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
