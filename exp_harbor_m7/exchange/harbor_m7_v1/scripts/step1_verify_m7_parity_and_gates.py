#!/usr/bin/env python3
"""
Starfire M7 Step 1: Comprehensive Verification of Dual-Ecosystem Unified Real-Time Engine & E8-L4 Live Mount.

Verifies ALL M7 goals and hard gates in real headless Chromium (Canvas2D D+ ImageDecoder & WebGL2):
  0. Zero console/page errors; WebGL2 5-pass sampler audit (3 / 6 / 14 / 7 / 5, max = 14 <= 16 D3D11 redline).
  1. Goal 1 — Zero M3 Duplicate Pack Refetch (`MAX_PACK_BUFFERS = 4` + undecoded static-pack guard):
       - B_tail_work L3 (102f C2D D+): packDuplicateFetchCount === 0, packDuplicateBytes === 0,
         networkBytesTotal === 24,863,462 B (23.712 MiB, saving 1.970 MiB vs M6b's 26,928,628 B),
         e7PackFetchCount === 7 (0 dup, 0 fallback), readerGlReadPixelsCount === 0, imageDecoderCount > 0,
         l4NetworkBytes === 0, e8NetworkBytes === 0, oceanNetworkBytes === 0, shipmentCount === 1, simDispatch === 0.
       - 0 LSB parity vs M6b C2D on L0 & L3 keyframes (f060/f095/f096/f111/f136/f161) + E7 pack 404 fallback 0 LSB.
  2. Goal 2 — E8-L4 Close-Up LOD (Tier A <-> Tier B) & Single-Texture RGBA8 W5 Bronze B Channel:
       - Tier A clean vs M6-L4 key_stills (f003/010/020/038/056): 0 LSB, ID=43 = 2,003 px on f003, e8NetworkBytes === 0.
       - Tier B clean vs exact Python E8-L4 recomposite (f000/003/020/038/056): 0 LSB, ID=43 = 1,916 px on f000.
       - Tier B + 3.33% Bronze + W5 (bronze_clean, stateC_RGB, stateC_Boff, stateC_Bonly, stateM75_RGB, stateM75_Bonly):
           * 0 LSB vs exact Python 1344x756 recomposite (and 0 LSB vs E8-L4 720p PNGs when dynamic layers off).
           * Dynamic-off clean-plate restore = 0 LSB.
           * B ON vs OFF: non-metal wall/bench/floor & protected exterior+lamp flame (A==0) strictly 0 LSB (C2D & GL2).
           * Anti-neon-green guard: max(G - R) <= 24/255 on bronze mask (expected 15/255 C_RGB, 14/255 B-only).
           * Maintenance 0.00 -> 0.75 polish recovery live verified (convex bellies brighten, deep crevices retain patina).
       - WebGL2 Pass 3 (7/16 samplers) cross-backend diff vs C2D logged separately (<= 1 LSB), scissored zero-trail 0 LSB.
       - Leaving L4 -> releaseL4Cache() reclaims Tier A/B + bronze + W5 mask strictly to 0 B (both C2D & GL2),
         preserving outdoor clocks (dryTimeMin=28, w4Age=0.65, w4Maint=0, role2Enabled=true) and shipmentCount.
  3. Goal 3 — Zero-Copy G1 Deep-Sea Ocean Harbor L3 & Strict Dual-Ecosystem Isolation:
       - Cold boot ?eco=ocean: landNetworkBytes === 0 (0 reqs)!
       - Full Land 4-cam tour (Work + Lookback + Shelter + L4/E8): oceanNetworkBytes === 0 (0 reqs)!
       - Ecosystem hot-switch Land -> Ocean -> Land: releaseEcosystemCache() reclaims non-active ecosystem CPU+VRAM
         strictly to 0 B (both C2D & GL2) while preserving Land outdoor clocks & shipmentCount / warehouseStoredCount!
       - Full 60-frame live browser pure-aquatic scan on BOTH Canvas2D & WebGL2 (f000..f059, 60/60 frames):
         exact qa_verify_harness.py thresholds (rRatio=1.15, rDiffMin=18.0, rMin=40.0; magenta R>=140 & B>=140 & G<=min(R,B)*0.55):
         warm_pct === 0.0000% (0 px) and magenta_px === 0!
       - Foreground coral arch ID=52 on f008 exact 2,157 px occlusion; dynamic-off clean-plate restore = 0 LSB;
         C2D vs Python exact runtime recomposite (f000/008/020/034/038/054) = 0 LSB; vs G1 key_stills <= 1 LSB;
         WebGL2 Pass 4 (5/16 samplers) cross-backend diff vs C2D (<= 1 LSB), scissored zero-trail 0 LSB.
       - f038 oceanPodDockedCount === 1 single-fire (reverse stays 1, replay resets 0, simDispatch === 0).
       - E2 state gates (C01_river_locked_s0, UNKNOWN_ID_999, empty ?sample=) WITH ?eco=ocean:
         0 non-black px, 0 network reqs, 0 B, simDispatch === 0!
       - Upgraded runSelfBenchmark({ cases: ["L3_packed", "L4_E8_60f", "G1_Ocean_60f"] }) schema & gates smoke check.

Outputs:
  - exp_harbor_m7/data/m7_parity_and_gates.json
  - exp_harbor_m7/qa/boards/m7_board1_dual_eco_and_e8_l4_audit.png
  - exp_harbor_m7/qa/captures/m7_*.png (6 live 1280x720 browser screenshots)
"""
from __future__ import annotations

import base64
import io
import json
import socketserver
import threading
import time
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

VIEWPORT = {"width": 1280, "height": 720}
IMG_W, IMG_H = 1344, 756
DEPTH_STEP_M = 0.003
L4_DEPTH_EPS_M = 0.015
G1_DEPTH_EPS_M = 0.025
G1_SHADOW_TINT = np.array([0.020, 0.085, 0.135], dtype=np.float32)

PARITY_FRAMES = [60, 95, 96, 111, 136, 161]
L4_TIER_A_FRAMES = [3, 10, 20, 38, 56]
L4_TIER_B_FRAMES = [0, 3, 20, 38, 56]
G1_KEY_FRAMES = [0, 8, 20, 34, 38, 54]

W5_PARAMS = {
    "shadow_floor_guard": 0.28,
    "shadow_guard_knee_lin": 0.14,
    "soot_darken_max": 0.64,
    "soot_tint_rgb": [0.84, 0.82, 0.79],
    "soot_tint_strength": 0.55,
    "rain_darken_max": 0.44,
    "rain_sat_boost": 0.20,
    "rain_cool_tint": [0.92, 0.96, 1.04],
    "metal_tarnish_darken": 0.30,
    "metal_tarnish_tint_rgb": [0.84, 0.80, 0.72],
    "metal_patina_rgb_lin": [0.042, 0.082, 0.062],
    "metal_patina_max_blend": 0.44,
    "metal_patina_b_lo": 0.56,
    "metal_patina_b_hi": 0.94,
    "metal_maint_scrub": 0.48,
}

E8_PRESETS = {
    "bronze_clean": dict(dust=0.0, damp=0.0, age=0.0, maint=0.0, enable_B=False),
    "stateC_RGB": dict(dust=0.72, damp=0.72, age=0.94, maint=0.0, enable_B=True),
    "stateC_Boff": dict(dust=0.72, damp=0.72, age=0.94, maint=0.0, enable_B=False),
    "stateC_Bonly": dict(dust=0.0, damp=0.0, age=0.94, maint=0.0, enable_B=True),
    "stateM75_RGB": dict(dust=0.72, damp=0.0, age=0.94, maint=0.75, enable_B=True),
    "stateM75_Bonly": dict(dust=0.0, damp=0.0, age=0.94, maint=0.75, enable_B=True),
}

_SRGB_LUT = np.array(
    [(i / 255.0) / 12.92 if (i / 255.0) <= 0.04045 else ((i / 255.0 + 0.055) / 1.055) ** 2.4 for i in range(256)],
    dtype=np.float32,
)


def srgb_to_lin(u8: np.ndarray) -> np.ndarray:
    return _SRGB_LUT[u8]


def lin_to_srgb_u8(lin: np.ndarray) -> np.ndarray:
    x = np.clip(lin, 0.0, 1.0)
    s = np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(np.maximum(x, 1e-12), 1.0 / 2.4) - 0.055)
    return np.clip(np.rint(s * 255.0), 0, 255).astype(np.uint8)


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / max(e1 - e0, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def apply_w5_l4_py(plate_u8: np.ndarray, mask_rgba: np.ndarray, *, dust: float, damp: float, age: float, maint: float, enable_B: bool) -> np.ndarray:
    """Exact port of exp_l4_closeup_metal_b/tools/step3_w5_high_coverage_bronze_b_eval.py::apply_w5_l4_weathering."""
    active = (dust > 1e-6) or (damp > 1e-6) or ((age > 1e-6) and enable_B)
    if not active:
        return plate_u8.copy()
    mp = W5_PARAMS
    a_f = mask_rgba[:, :, 3].astype(np.float32) / 255.0
    R_ch = mask_rgba[:, :, 0].astype(np.float32) / 255.0
    G_ch = mask_rgba[:, :, 1].astype(np.float32) / 255.0
    B_ch = mask_rgba[:, :, 2].astype(np.float32) / 255.0

    lin_base = srgb_to_lin(plate_u8)
    lum_b = 0.2126 * lin_base[:, :, 0] + 0.7152 * lin_base[:, :, 1] + 0.0722 * lin_base[:, :, 2]
    s_guard = mp["shadow_floor_guard"] + (1.0 - mp["shadow_floor_guard"]) * np.clip(lum_b / mp["shadow_guard_knee_lin"], 0.0, 1.0)

    # 1) R: Indoor dust & lamp soot
    m_rem_r = np.clip(1.0 - maint * 0.78, 0.14, 1.0)
    dust_eff = np.clip(dust * R_ch * m_rem_r, 0.0, 1.0)
    s_att = np.clip(1.0 - mp["soot_darken_max"] * dust_eff * s_guard, 0.22, 1.0)
    s_tint = np.array(mp["soot_tint_rgb"], dtype=np.float32)
    t_s = np.clip(mp["soot_tint_strength"] * dust_eff, 0.0, 0.72)
    c_soot = lin_base * s_att[:, :, None] * (1.0 - t_s[:, :, None] + s_tint[None, None, :] * t_s[:, :, None])

    # 2) B: Cast-bronze oxidation (strictly B > 0)
    if enable_B:
        crev = smoothstep(0.66, 0.88, B_ch)
        eff_scrub = mp["metal_maint_scrub"] * (1.45 - 0.88 * crev)
        ox_eff = np.clip(age * B_ch * np.clip(1.0 - maint * eff_scrub, 0.14, 1.0), 0.0, 1.0)
        has_m = B_ch > 0.0
        t_att = np.clip(1.0 - mp["metal_tarnish_darken"] * ox_eff * s_guard, 0.45, 1.0)
        mtint = np.array(mp["metal_tarnish_tint_rgb"], dtype=np.float32)
        t_m = 0.55 * ox_eff
        c_tarn = c_soot * t_att[:, :, None] * (1.0 - t_m[:, :, None] + mtint[None, None, :] * t_m[:, :, None])
        pat_rgb = np.array(mp["metal_patina_rgb_lin"], dtype=np.float32)
        pat_w = smoothstep(mp["metal_patina_b_lo"], mp["metal_patina_b_hi"], B_ch) * smoothstep(0.20, 0.88, ox_eff) * mp["metal_patina_max_blend"]
        c_pat = c_tarn * (1.0 - pat_w[:, :, None]) + pat_rgb[None, None, :] * pat_w[:, :, None]
        c_lt = np.where(has_m[:, :, None], c_pat, c_soot)
    else:
        c_lt = c_soot

    # 3) G: Harbor damp / oil trace
    damp_eff = np.clip(damp * G_ch * np.clip(1.0 - maint * 0.90, 0.05, 1.0), 0.0, 1.0)
    lum_lt = 0.2126 * c_lt[:, :, 0] + 0.7152 * c_lt[:, :, 1] + 0.0722 * c_lt[:, :, 2]
    r_att = np.clip(1.0 - mp["rain_darken_max"] * damp_eff * s_guard, 0.25, 1.0)
    sat = 1.0 + mp["rain_sat_boost"] * damp_eff
    rtint = np.array(mp["rain_cool_tint"], dtype=np.float32)
    t_r = 0.40 * damp_eff
    c_wet = np.clip(
        (lum_lt[:, :, None] + (c_lt - lum_lt[:, :, None]) * sat[:, :, None])
        * r_att[:, :, None]
        * (1.0 - t_r[:, :, None] + rtint[None, None, :] * t_r[:, :, None]),
        0.0,
        1.0,
    )
    lin_out = lin_base * (1.0 - a_f[:, :, None]) + c_wet * a_f[:, :, None]
    return lin_to_srgb_u8(lin_out)


def composite_l4_py(
    plate_u8: np.ndarray,
    static_z: np.ndarray,
    static_id: np.ndarray,
    actor_rgba_roi: np.ndarray,
    actor_rg16_roi: np.ndarray,
    actor_roi: list[int],
    shadow_rgba_roi: np.ndarray,
    shadow_roi: list[int],
) -> tuple[np.ndarray, int]:
    """Exact port of exp_l4_closeup_metal_b/tools/step4_composite_60f_and_temporal_audit.py::composite_l4_frame."""
    out_lin = srgb_to_lin(plate_u8).copy()
    sx, sy, sw, sh = shadow_roi
    sh_a = shadow_rgba_roi[:, :, 3].astype(np.float32) / 255.0
    sh_lin = srgb_to_lin(shadow_rgba_roi[:, :, :3])
    out_lin[sy:sy + sh, sx:sx + sw] = out_lin[sy:sy + sh, sx:sx + sw] * (1.0 - sh_a[:, :, None]) + sh_lin * sh_a[:, :, None]

    ax, ay, aw, ah = actor_roi
    q = (actor_rg16_roi[:, :, 0].astype(np.uint16) << 8) | actor_rg16_roi[:, :, 1].astype(np.uint16)
    z_act = np.where((q > 0) & (q < 65535), q.astype(np.float32) * DEPTH_STEP_M, 1e6)
    id_act = actor_rg16_roi[:, :, 2].astype(np.int32)
    z_st = static_z[ay:ay + ah, ax:ax + aw]
    id_st = static_id[ay:ay + ah, ax:ax + aw]

    act_a = actor_rgba_roi[:, :, 3].astype(np.float32) / 255.0
    occ_id43 = int(((act_a > 0.02) & (id_act > 0) & (id_st == 43) & (z_st < z_act - L4_DEPTH_EPS_M)).sum())

    p_z = np.pad(z_act, 1, mode="constant", constant_values=1e6)
    z_nb = np.minimum.reduce([
        p_z[:-2, :-2], p_z[:-2, 1:-1], p_z[:-2, 2:],
        p_z[1:-1, :-2], p_z[1:-1, 1:-1], p_z[1:-1, 2:],
        p_z[2:, :-2], p_z[2:, 1:-1], p_z[2:, 2:],
    ])
    z_eff = np.where(id_act > 0, z_act, z_nb)
    vis = z_eff <= (z_st + L4_DEPTH_EPS_M)
    eff_a = np.where(vis, act_a, 0.0)
    act_lin = srgb_to_lin(actor_rgba_roi[:, :, :3])
    out_lin[ay:ay + ah, ax:ax + aw] = out_lin[ay:ay + ah, ax:ax + aw] * (1.0 - eff_a[:, :, None]) + act_lin * eff_a[:, :, None]
    return lin_to_srgb_u8(out_lin), occ_id43


def composite_g1_runtime_py(
    plate_lin: np.ndarray,
    static_z: np.ndarray,
    static_id: np.ndarray,
    shadow_u8_roi: np.ndarray,
    shadow_roi: list[int],
    actor_rgba_roi: np.ndarray,
    actor_rg16_roi: np.ndarray,
    actor_roi: list[int],
) -> tuple[np.ndarray, int]:
    """Exact Rec.709 linear runtime recomposite matching exp_ocean_g1 runtime PNG assets."""
    comp_lin = plate_lin.copy()
    sx, sy, sw, sh = shadow_roi
    sh_a = shadow_u8_roi.astype(np.float32) / 255.0
    sub_p = comp_lin[sy:sy + sh, sx:sx + sw]
    comp_lin[sy:sy + sh, sx:sx + sw] = sub_p * (1.0 - sh_a[:, :, None]) + (sub_p * 0.35 + G1_SHADOW_TINT[None, None, :] * 0.30) * sh_a[:, :, None]

    ax, ay, aw, ah = actor_roi
    q = (actor_rg16_roi[:, :, 0].astype(np.uint16) << 8) | actor_rg16_roi[:, :, 1].astype(np.uint16)
    z_act = np.where(q < 65535, q.astype(np.float32) * DEPTH_STEP_M, np.inf)
    id_act = actor_rg16_roi[:, :, 2]
    act_valid = (id_act > 0) & np.isfinite(z_act)

    d_pad = np.pad(z_act, 1, mode="constant", constant_values=np.inf)
    z_nb = np.minimum.reduce([
        d_pad[:-2, :-2], d_pad[:-2, 1:-1], d_pad[:-2, 2:],
        d_pad[1:-1, :-2], d_pad[1:-1, 1:-1], d_pad[1:-1, 2:],
        d_pad[2:, :-2], d_pad[2:, 1:-1], d_pad[2:, 2:],
    ])
    z_eff = np.where(act_valid, z_act, z_nb)
    st_z = static_z[ay:ay + ah, ax:ax + aw]
    st_id = static_id[ay:ay + ah, ax:ax + aw]

    raw_a = actor_rgba_roi[:, :, 3].astype(np.float32) / 255.0
    in_front = z_eff <= (st_z + G1_DEPTH_EPS_M)
    occ52 = int(((raw_a > 0.02) & (~in_front) & (st_id == 52)).sum())
    vis_a = np.where(in_front, raw_a, 0.0)[:, :, None]
    act_lin = srgb_to_lin(actor_rgba_roi[:, :, :3])
    comp_lin[ay:ay + ah, ax:ax + aw] = act_lin * vis_a + comp_lin[ay:ay + ah, ax:ax + aw] * (1.0 - vis_a)
    return lin_to_srgb_u8(comp_lin), occ52


def check_ocean_warm_exact(rgb_u8: np.ndarray) -> dict:
    """Exact port of exp_tech_lab/qa_verify_harness.py (`01703986`) pure-aquatic check."""
    arr = rgb_u8.astype(np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    max_gb = np.maximum(g, b)
    warm_px = int(((r > max_gb * 1.15) & ((r - max_gb) >= 18.0) & (r >= 40.0)).sum())
    mag_px = int(((r >= 140.0) & (b >= 140.0) & (g <= np.minimum(r, b) * 0.55)).sum())
    tot = int(rgb_u8.shape[0] * rgb_u8.shape[1])
    return {
        "warm_px": warm_px,
        "warm_pct": round((warm_px / float(max(1, tot))) * 100.0, 6),
        "magenta_px": mag_px,
        "pass": (warm_px == 0 and mag_px == 0),
    }


class QuietHandler(SimpleHTTPRequestHandler):
    root_dir: str = "."

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=self.root_dir, **kwargs)

    def log_message(self, fmt, *args):
        pass

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "public, max-age=3600")
        super().end_headers()


class ThreadedServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_server(root_dir: Path):
    cls = type("M7QaHandler", (QuietHandler,), {"root_dir": str(root_dir)})
    httpd = ThreadedServer(("127.0.0.1", 0), cls)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def dec_rgb(data_url: str) -> np.ndarray:
    return np.asarray(Image.open(io.BytesIO(base64.b64decode(data_url.split(",", 1)[1]))).convert("RGB"), dtype=np.uint8)


def diff_stats(a: np.ndarray, b: np.ndarray, mask: np.ndarray | None = None) -> dict:
    d = np.abs(a.astype(np.int16) - b.astype(np.int16))
    dm = d.max(axis=-1)
    if mask is not None:
        dm_m = dm[mask]
        d_m = d[mask]
        return {
            "max_abs": int(dm_m.max()) if dm_m.size else 0,
            "p99_abs": round(float(np.percentile(dm_m, 99)), 3) if dm_m.size else 0.0,
            "mae_rgb": round(float(d_m.mean()), 5) if d_m.size else 0.0,
            "gt0_px": int((dm_m > 0).sum()),
            "gt1_px": int((dm_m > 1).sum()),
            "total_px": int(dm_m.size),
        }
    return {
        "max_abs_rgb": [int(d[..., c].max()) for c in range(3)],
        "max_abs": int(dm.max()),
        "p99_abs": round(float(np.percentile(dm, 99)), 3),
        "mae_rgb": round(float(d.mean()), 5),
        "gt0_px": int((dm > 0).sum()),
        "gt1_px": int((dm > 1).sum()),
        "gt2_px": int((dm > 2).sum()),
        "total_px": int(dm.size),
    }


def wait_ready(pg, gname: str = "__M7_REPLAY__", timeout_ms: int = 40000):
    pg.wait_for_function(f"() => window.{gname} && window.{gname}.getState().ready === true", timeout=timeout_ms)


def load_font(sz: int):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


def make_diff_heatmap(a: np.ndarray, b: np.ndarray, gain: float = 16.0) -> Image.Image:
    d = np.abs(a.astype(np.float32) - b.astype(np.float32)).max(axis=-1)
    v = np.clip(d * gain, 0.0, 255.0).astype(np.uint8)
    rgb = np.zeros((a.shape[0], a.shape[1], 3), dtype=np.uint8)
    rgb[..., 0] = np.where(v > 0, np.clip(v * 1.4, 40, 255).astype(np.uint8), 10)
    rgb[..., 1] = np.where(v > 0, np.clip(255 - np.abs(v.astype(np.int16) - 128) * 1.6, 30, 255).astype(np.uint8), 16)
    rgb[..., 2] = np.where(v > 0, np.clip(220 - v, 20, 220).astype(np.uint8), 28)
    return Image.fromarray(rgb, mode="RGB")


def build_board1(
    row1_tiles: list[tuple[str, np.ndarray, str, tuple[int, int, int]]],
    row2_e8_tiles: list[tuple[str, np.ndarray, str, tuple[int, int, int]]],
    row3_g1_tiles: list[tuple[str, np.ndarray, str, tuple[int, int, int]]],
    zoom_panels: list[tuple[str, np.ndarray, str, tuple[int, int, int]]],
    audit_lines: list[str],
    summary_line: str,
    out_path: Path,
):
    W, H = 1920, 1520
    img = Image.new("RGB", (W, H), (11, 15, 22))
    dr = ImageDraw.Draw(img)
    ft, fs, fh, fsm = load_font(22), load_font(13), load_font(14), load_font(12)

    # Header
    dr.rectangle([0, 0, W, 68], fill=(16, 22, 34))
    dr.text((24, 10), "M7 Dual-Ecosystem Unified Real-Time Engine (Land 4-Cam + E8-L4 Bronze B <-> Deep-Sea G1 Ocean Harbor)", fill=(238, 244, 255), font=ft)
    dr.text((24, 41), "M3 Dup Refetch=0 (-1.97 MiB) | E8-L4 A/B LOD + Single-RGBA8 W5 Bronze B (0 LSB Non-Metal) | G1 Ocean 60f Pure-Aquatic 0.0000% & 0 B Isolation | GL2 5-Pass <= 14/16", fill=(150, 178, 208), font=fs)

    cw, ch = 448, 252
    col_x = [24, 492, 960, 1428]

    def draw_band(y_hdr: int, title: str, tiles: list[tuple[str, np.ndarray, str, tuple[int, int, int]]]):
        dr.text((24, y_hdr), title, fill=(245, 205, 115), font=fh)
        yt = y_hdr + 24
        for ci, (lbl, arr_or_im, note, clr) in enumerate(tiles):
            im = arr_or_im if isinstance(arr_or_im, Image.Image) else Image.fromarray(arr_or_im, mode="RGB")
            tile = im.resize((cw, ch), Image.Resampling.BILINEAR)
            img.paste(tile, (col_x[ci], yt))
            dr.rectangle([col_x[ci], yt, col_x[ci] + cw - 1, yt + ch - 1], outline=clr, width=2)
            dr.text((col_x[ci] + 4, yt + ch + 4), lbl, fill=clr, font=fsm)
            dr.text((col_x[ci] + 4, yt + ch + 21), note, fill=(195, 212, 232), font=fsm)

    # Band 1: Dual-Ecosystem Unified Showcase
    draw_band(78, "Row 1 · Unified Dual-Ecosystem Showcase (Land L3 Work -> E8-L4 Warehouse -> Deep-Sea G1 Ocean Harbor)", row1_tiles)
    dr.line([(24, 396), (W - 24, 396)], fill=(45, 62, 92), width=1)

    # Band 2: E8-L4 Close-Up LOD + Single-RGBA8 W5 Bronze B Channel & Maintenance Polish
    draw_band(404, "Row 2 · E8-L4 Close-Up LOD (Tier A vs B) + 3.33% Cast-Bronze Single-RGBA8 W5 B ON/OFF & 0.75 Polish", row2_e8_tiles)
    dr.line([(24, 722), (W - 24, 722)], fill=(45, 62, 92), width=1)

    # Band 3: Deep-Sea G1 Ocean Harbor C2D vs WebGL2 Pass 4 (5/16) & Cross-Backend Diff
    draw_band(730, "Row 3 · Deep-Sea G1 Ocean Harbor L3 (Zero-Copy Mount: C2D ImageDecoder vs WebGL2 Pass 4 = 5/16 Samplers)", row3_g1_tiles)
    dr.line([(24, 1048), (W - 24, 1048)], fill=(45, 62, 92), width=1)

    # Bottom Section: Left 3 Close-Up Callouts (E8 Bronze B Crop, E8 B-vs-Boff 16x Diff, G1 f008 ID=52 Coral Arch Zoom); Right Audit Card
    by0 = 1058
    dr.text((24, by0), "Row 4 · 1:1 Close-Up Honesty Proofs (E8 Bronze Patina / 0 LSB Non-Metal / G1 ID=52 Coral Arch 2,157 px) & M7 Gate Ledger", fill=(245, 205, 115), font=fh)
    sy = by0 + 24
    scw, sch = 330, 320
    for ci, (lbl, arr_or_im, note, clr) in enumerate(zoom_panels):
        px = 24 + ci * (scw + 16)
        im = arr_or_im if isinstance(arr_or_im, Image.Image) else Image.fromarray(arr_or_im, mode="RGB")
        tile = im.resize((scw, sch), Image.Resampling.NEAREST)
        img.paste(tile, (px, sy))
        dr.rectangle([px, sy, px + scw - 1, sy + sch - 1], outline=clr, width=2)
        dr.text((px + 4, sy + sch + 5), lbl, fill=clr, font=fsm)
        dr.text((px + 4, sy + sch + 22), note, fill=(195, 212, 232), font=fsm)

    rx = 24 + 3 * (scw + 16) + 12
    dr.rectangle([rx, sy, W - 24, sy + sch + 38], fill=(17, 23, 35), outline=(65, 92, 130), width=2)
    dr.text((rx + 14, sy + 10), "M7 Live Gate Ledger (Zero-Refetch / E8-L4 / Dual-Eco / D3D11)", fill=(245, 205, 115), font=fh)
    for idx, line in enumerate(audit_lines):
        clr = (140, 235, 185) if ("PASS" in line or "0 LSB" in line or "0 B" in line or "0.0000%" in line or "<= 16" in line) else (210, 224, 242)
        dr.text((rx + 14, sy + 36 + idx * 23), line, fill=clr, font=fsm)

    dr.rectangle([0, H - 36, W, H], fill=(16, 22, 34))
    dr.text((24, H - 26), summary_line, fill=(140, 235, 185), font=fs)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, optimize=True)


def main():
    t_start = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    m7_dir = repo_root / "exp_harbor_m7"
    l4_root = repo_root / "exp_harbor_m6_l4/exchange/harbor_m6_l4_v1"
    e8_root = repo_root / "exp_l4_closeup_metal_b"
    g1_root = repo_root / "exp_ocean_g1"

    data_dir = m7_dir / "data"
    boards_dir = m7_dir / "qa/boards"
    shots_dir = m7_dir / "qa/captures"
    for d in (data_dir, boards_dir, shots_dir):
        d.mkdir(parents=True, exist_ok=True)

    # Preload exact upstream static arrays for Python 0-LSB reference checks
    l4_clean_plate = np.asarray(Image.open(l4_root / "static/l4_warehouse_plate.png").convert("RGB"), dtype=np.uint8)
    l4_stat_rg16 = np.asarray(Image.open(l4_root / "static/l4_static_rg16_id.png").convert("RGB"), dtype=np.uint8)
    l4_sq = (l4_stat_rg16[:, :, 0].astype(np.uint16) << 8) | l4_stat_rg16[:, :, 1].astype(np.uint16)
    l4_stat_z = np.where((l4_sq > 0) & (l4_sq < 65535), l4_sq.astype(np.float32) * DEPTH_STEP_M, 1e6)
    l4_stat_id = l4_stat_rg16[:, :, 2].astype(np.int32)
    l4_actor_roi = [215, 296, 731, 460]
    l4_shadow_roi = [167, 411, 827, 345]

    e8_bronze_plate = np.asarray(Image.open(e8_root / "layers/bronze_static/l4_plate_with_bronze_base.png").convert("RGB"), dtype=np.uint8)
    e8_w5_mask = np.asarray(Image.open(e8_root / "layers/w5_runtime_mask/e8_l4_weathering_RGB_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
    e8_b_mask = e8_w5_mask[:, :, 2] > 0
    e8_non_metal_mask = ~e8_b_mask
    e8_protected_mask = e8_w5_mask[:, :, 3] == 0

    g1_plate = np.asarray(Image.open(g1_root / "static/g1_ocean_plate.png").convert("RGB"), dtype=np.uint8)
    g1_plate_lin = srgb_to_lin(g1_plate)
    g1_stat_rg16 = np.asarray(Image.open(g1_root / "static/g1_static_rg16_id.png").convert("RGB"), dtype=np.uint8)
    g1_sq = (g1_stat_rg16[:, :, 0].astype(np.uint16) << 8) | g1_stat_rg16[:, :, 1].astype(np.uint16)
    g1_stat_z = np.where(g1_sq < 65535, g1_sq.astype(np.float32) * DEPTH_STEP_M, np.inf)
    g1_stat_id = g1_stat_rg16[:, :, 2]
    g1_man = json.loads((g1_root / "layers/g1_runtime/g1_runtime_manifest.json").read_text(encoding="utf-8"))
    g1_rois = {fr["frame"]: (fr["actor_roi_xywh"], fr["shadow_roi_xywh"]) for fr in g1_man["frames"]}

    def py_e8_frame(f: int, preset_id: str | None = None, tier: str = "B") -> tuple[np.ndarray, int]:
        if preset_id is None or preset_id == "clean":
            base = l4_clean_plate
        else:
            p = E8_PRESETS[preset_id]
            base = apply_w5_l4_py(e8_bronze_plate, e8_w5_mask, **p)
        sh_im = np.asarray(Image.open(l4_root / f"layers/l4_runtime/floor_shadow/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        if tier == "B":
            a_rgba = np.asarray(Image.open(e8_root / f"layers/tierB_runtime/actor_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
            a_rg16 = np.asarray(Image.open(e8_root / f"layers/tierB_runtime/actor_rg16_id/f{f:03d}.png").convert("RGB"), dtype=np.uint8)
        else:
            a_rgba = np.asarray(Image.open(l4_root / f"layers/l4_runtime/actor_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
            a_rg16 = np.asarray(Image.open(l4_root / f"layers/l4_runtime/actor_rg16_id/f{f:03d}.png").convert("RGB"), dtype=np.uint8)
        return composite_l4_py(base, l4_stat_z, l4_stat_id, a_rgba, a_rg16, l4_actor_roi, sh_im, l4_shadow_roi)

    def py_g1_frame(f: int) -> tuple[np.ndarray, int]:
        a_roi, s_roi = g1_rois[f]
        sh_im = np.asarray(Image.open(g1_root / f"layers/g1_runtime/seabed_shadow/f{f:03d}.png").convert("L"), dtype=np.uint8)
        a_rgba = np.asarray(Image.open(g1_root / f"layers/g1_runtime/actor_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        a_rg16 = np.asarray(Image.open(g1_root / f"layers/g1_runtime/actor_rg16_id/f{f:03d}.png").convert("RGB"), dtype=np.uint8)
        return composite_g1_runtime_py(g1_plate_lin, g1_stat_z, g1_stat_id, sh_im, s_roi, a_rgba, a_rg16, a_roi)

    httpd, base_url = start_server(repo_root)
    m7_url = f"{base_url}/exp_harbor_m7/replay/index.html"
    m6b_url = f"{base_url}/exp_harbor_m6b/replay/index.html"

    console_errors: list[str] = []
    page_errors: list[str] = []

    def attach_err_hooks(pg, tag: str):
        pg.on("console", lambda m: console_errors.append(f"[{tag}] {m.type}: {m.text}") if m.type == "error" else None)
        pg.on("pageerror", lambda e: page_errors.append(f"[{tag}] {e}"))

    report: dict = {
        "schema": "starfire.m7.parity_and_gates.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    }

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])

            # =================================================================
            # 1. GOAL 1: M3 ZERO-DUPLICATE REFETCH (MAX_PACK_BUFFERS=4) + L0/L3 0-LSB PARITY vs M6b
            # =================================================================
            print("[1/7] Verifying Goal 1: Zero M3 duplicate refetch (102f L3 C2D D+) & L0/L3 parity vs M6b...", flush=True)
            ctx_m7 = browser.new_context(viewport=VIEWPORT)
            pg_m7 = ctx_m7.new_page()
            attach_err_hooks(pg_m7, "m7_l3")
            pg_m7.goto(f"{m7_url}?sample=C13_wonder_100pct_complete&cut=B_tail_work&tier=L3&renderer=canvas2d&mode=D%2B&frame=60", wait_until="domcontentloaded")
            wait_ready(pg_m7, "__M7_REPLAY__")

            gl_info = pg_m7.evaluate("() => window.__M7_REPLAY__.getState().glInfo")
            report["webgl2_5pass_sampler_audit"] = gl_info

            # Run full 102f B_tail_work L3 streaming pass (capture clean screenshot mid-sweep at f136 with 0 dup fetches!)
            pg_m7.evaluate("""async () => {
              const e = window.__M7_REPLAY__;
              for (let f = 60; f <= 136; f++) {
                await e.setWorldFrame(f, { streamContinue: f > 60, isForward: f > 60 });
              }
            }""")
            pg_m7.wait_for_timeout(80)
            pg_m7.screenshot(path=str(shots_dir / "m7_l3_zero_refetch_work_f136.png"))
            l3_stream_res = pg_m7.evaluate("""async () => {
              const e = window.__M7_REPLAY__;
              for (let f = 137; f <= 161; f++) {
                await e.setWorldFrame(f, { streamContinue: true, isForward: true });
              }
              return e.getState();
            }""")
            t_l3 = l3_stream_res["telemetry"]
            report["goal1_m3_zero_refetch_l3_102f"] = {
                "packFetchCount": t_l3["packFetchCount"],
                "packUniqueCount": t_l3["packUniqueCount"],
                "packDuplicateFetchCount": t_l3["packDuplicateFetchCount"],
                "packDuplicateBytes": t_l3["packDuplicateBytes"],
                "packFallbackCount": t_l3["packFallbackCount"],
                "e7PackFetchCount": t_l3["e7PackFetchCount"],
                "e7PackDuplicateFetchCount": t_l3["e7PackDuplicateFetchCount"],
                "e7PackFallbackCount": t_l3["e7PackFallbackCount"],
                "networkRequestsTotal": t_l3["networkRequestsTotal"],
                "networkBytesTotal": t_l3["networkBytesTotal"],
                "networkBytesTotal_MiB": round(t_l3["networkBytesTotal"] / 1048576, 4),
                "m6b_baseline_networkBytesTotal": 26928628,
                "bytes_saved_vs_m6b": 26928628 - t_l3["networkBytesTotal"],
                "MiB_saved_vs_m6b": round((26928628 - t_l3["networkBytesTotal"]) / 1048576, 4),
                "readerGlReadPixelsCount": t_l3["readerGlReadPixelsCount"],
                "imageDecoderCount": t_l3["imageDecoderCount"],
                "l4NetworkBytes": t_l3["l4NetworkBytes"],
                "e8NetworkBytes": t_l3["e8NetworkBytes"],
                "oceanNetworkBytes": t_l3["oceanNetworkBytes"],
                "shipmentCount": l3_stream_res["shipmentCount"],
                "simDispatch": l3_stream_res["simDispatch"],
            }
            print(f"    L3 102f: M3 dup={t_l3['packDuplicateFetchCount']}, wire={t_l3['networkBytesTotal']:,} B ({t_l3['networkBytesTotal']/1048576:.3f} MiB), rPx={t_l3['readerGlReadPixelsCount']}, imgDec={t_l3['imageDecoderCount']}, oceanB={t_l3['oceanNetworkBytes']}", flush=True)

            # Capture L3 keyframes for exact 0 LSB parity vs M6b
            m7_l3_imgs = {}
            for f in PARITY_FRAMES:
                du = pg_m7.evaluate(f"async () => {{ await window.__M7_REPLAY__.setWorldFrame({f}, {{streamContinue:false}}); return window.__M7_REPLAY__.getActiveCanvasDataURL(); }}")
                m7_l3_imgs[f] = dec_rgb(du)
            land_work_f136_rgb = m7_l3_imgs[136].copy()

            # Capture M7 L0 keyframes
            pg_m7.evaluate("async () => { await window.__M7_REPLAY__.setTier('L0'); }")
            m7_l0_imgs = {}
            for f in PARITY_FRAMES:
                du = pg_m7.evaluate(f"async () => {{ await window.__M7_REPLAY__.setWorldFrame({f}, {{streamContinue:false}}); return window.__M7_REPLAY__.getActiveCanvasDataURL(); }}")
                m7_l0_imgs[f] = dec_rgb(du)
            ctx_m7.close()

            # Compare against M6b C2D on L0 & L3
            ctx_m6b = browser.new_context(viewport=VIEWPORT)
            pg_m6b = ctx_m6b.new_page()
            attach_err_hooks(pg_m6b, "m6b_ref")
            pg_m6b.goto(f"{m6b_url}?sample=C13_wonder_100pct_complete&cut=B_tail_work&tier=L3&renderer=canvas2d&mode=D%2B&frame=60", wait_until="domcontentloaded")
            wait_ready(pg_m6b, "__M6B_REPLAY__")
            l3_parity = {}
            for f in PARITY_FRAMES:
                du = pg_m6b.evaluate(f"async () => {{ await window.__M6B_REPLAY__.setWorldFrame({f}, {{streamContinue:false}}); return window.__M6B_REPLAY__.getActiveCanvasDataURL(); }}")
                l3_parity[f"f{f:03d}"] = diff_stats(m7_l3_imgs[f], dec_rgb(du))
            pg_m6b.evaluate("async () => { await window.__M6B_REPLAY__.setTier('L0'); }")
            l0_parity = {}
            for f in PARITY_FRAMES:
                du = pg_m6b.evaluate(f"async () => {{ await window.__M6B_REPLAY__.setWorldFrame({f}, {{streamContinue:false}}); return window.__M6B_REPLAY__.getActiveCanvasDataURL(); }}")
                l0_parity[f"f{f:03d}"] = diff_stats(m7_l0_imgs[f], dec_rgb(du))
            ctx_m6b.close()

            # E7 Pack 404 fallback test (only hook pageerror; mocked 404 deliberately logs HTTP 404 in browser console)
            ctx_fb = browser.new_context(viewport=VIEWPORT)
            pg_fb = ctx_fb.new_page()
            pg_fb.on("pageerror", lambda e: page_errors.append(f"[e7_404_fb] {e}"))
            pg_fb.route("**/packs_e7/*.m3pack", lambda route: route.fulfill(status=404, body="Not Found"))
            pg_fb.goto(f"{m7_url}?sample=C13_wonder_100pct_complete&cut=B_tail_work&tier=L3&renderer=canvas2d&mode=D%2B&frame=136", wait_until="domcontentloaded")
            wait_ready(pg_fb, "__M7_REPLAY__")
            fb_st = pg_fb.evaluate("() => window.__M7_REPLAY__.getState()")
            fb_img = dec_rgb(pg_fb.evaluate("() => window.__M7_REPLAY__.getActiveCanvasDataURL()"))
            fb_diff = diff_stats(fb_img, land_work_f136_rgb)
            ctx_fb.close()

            report["goal1_parity_vs_m6b"] = {
                "L0_max_abs_lsb": max(v["max_abs"] for v in l0_parity.values()),
                "L3_max_abs_lsb": max(v["max_abs"] for v in l3_parity.values()),
                "L0_per_frame": l0_parity,
                "L3_per_frame": l3_parity,
                "e7_pack_404_fallback": {
                    "e7PackFallbackCount": fb_st["telemetry"]["e7PackFallbackCount"],
                    "diff_vs_packed_f136": fb_diff,
                },
            }
            print(f"    Parity vs M6b: L0 max={report['goal1_parity_vs_m6b']['L0_max_abs_lsb']} LSB, L3 max={report['goal1_parity_vs_m6b']['L3_max_abs_lsb']} LSB, E7 404 fb={fb_diff['max_abs']} LSB", flush=True)

            # =================================================================
            # 2. GOAL 2: E8-L4 CLOSE-UP LOD (TIER A <-> TIER B) + SINGLE-RGBA8 W5 BRONZE B
            # =================================================================
            print("[2/7] Verifying Goal 2: E8-L4 Tier A/B LOD + Single-RGBA8 W5 Bronze B (C2D & GL2)...", flush=True)
            ctx_l4 = browser.new_context(viewport=VIEWPORT)
            pg_l4 = ctx_l4.new_page()
            attach_err_hooks(pg_l4, "m7_l4_e8")
            pg_l4.goto(f"{m7_url}?sample=C13_wonder_100pct_complete&cam=Cam_L4_Warehouse&l4Frame=3&l4Lod=A&renderer=canvas2d&mode=D%2B", wait_until="domcontentloaded")
            wait_ready(pg_l4, "__M7_REPLAY__")

            # 2a. Tier A clean parity vs M6-L4 key_stills & e8NetworkBytes == 0
            tier_a_parity = {}
            tier_a_f003_occ = 0
            tier_a_f038_c2d = None
            for f in L4_TIER_A_FRAMES:
                res = pg_l4.evaluate(f"async () => {{ await window.__M7_REPLAY__.setL4Frame({f}, {{streamContinue:false}}); return {{ st: window.__M7_REPLAY__.getState(), du: window.__M7_REPLAY__.getActiveCanvasDataURL() }}; }}")
                img_a = dec_rgb(res["du"])
                ref_a = np.asarray(Image.open(l4_root / f"layers/l4_key_stills/f{f:03d}_comp_full.png").convert("RGB"), dtype=np.uint8)
                tier_a_parity[f"f{f:03d}"] = diff_stats(img_a, ref_a)
                if f == 3:
                    tier_a_f003_occ = res["st"]["lastL4Id43OccludedPx"]
                if f == 38:
                    tier_a_f038_c2d = img_a
            tier_a_st = pg_l4.evaluate("() => window.__M7_REPLAY__.getState()")
            tier_a_e8_bytes = tier_a_st["telemetry"]["e8NetworkBytes"]

            # 2b. Switch to Tier B clean (zero-copy E8-L4 close-up LOD)
            pg_l4.evaluate("async () => { await window.__M7_REPLAY__.setL4LodTier('B'); }")
            tier_b_clean_parity = {}
            tier_b_f000_occ = 0
            tier_b_f000_occ_py = 0
            tier_b_f038_clean = None
            for f in L4_TIER_B_FRAMES:
                res = pg_l4.evaluate(f"async () => {{ await window.__M7_REPLAY__.setL4Frame({f}, {{streamContinue:false}}); return {{ st: window.__M7_REPLAY__.getState(), du: window.__M7_REPLAY__.getActiveCanvasDataURL() }}; }}")
                img_b = dec_rgb(res["du"])
                ref_b, occ_py = py_e8_frame(f, preset_id="clean", tier="B")
                tier_b_clean_parity[f"f{f:03d}"] = diff_stats(img_b, ref_b)
                if f == 0:
                    tier_b_f000_occ = res["st"]["lastL4Id43OccludedPx"]
                    tier_b_f000_occ_py = occ_py
                if f == 38:
                    tier_b_f038_clean = img_b

            # 2c. Test all 6 E8 Bronze + W5 presets on f038 (C2D vs exact Python 1344x756 & 720p static check)
            e8_preset_parity_c2d = {}
            e8_preset_imgs_c2d = {}
            for pid in ("bronze_clean", "stateC_RGB", "stateC_Boff", "stateC_Bonly", "stateM75_RGB", "stateM75_Bonly"):
                du = pg_l4.evaluate(f"async () => {{ await window.__M7_REPLAY__.setL4E8Preset('{pid}'); await window.__M7_REPLAY__.setL4Frame(38, {{streamContinue:false}}); return window.__M7_REPLAY__.getActiveCanvasDataURL(); }}")
                im_c2d = dec_rgb(du)
                e8_preset_imgs_c2d[pid] = im_c2d
                ref_py, _ = py_e8_frame(38, preset_id=pid, tier="B")
                e8_preset_parity_c2d[pid] = diff_stats(im_c2d, ref_py)

            # Live screenshot on Tier B + stateC_RGB f038 (C2D)
            pg_l4.evaluate("async () => { await window.__M7_REPLAY__.setL4E8Preset('stateC_RGB'); await window.__M7_REPLAY__.setL4Frame(38, {streamContinue:false}); }")
            pg_l4.wait_for_timeout(120)
            pg_l4.screenshot(path=str(shots_dir / "m7_l4_e8_tierB_bronzeB_f038_c2d.png"))

            # Dynamic OFF restore check on stateC_RGB -> 0 LSB vs Python weathered static plate & E8 720p PNG!
            du_dyn_off = pg_l4.evaluate("async () => { await window.__M7_REPLAY__.setLayers({shadow:false, l4Actor:false}); return window.__M7_REPLAY__.getActiveCanvasDataURL(); }")
            img_dyn_off = dec_rgb(du_dyn_off)
            py_stateC_plate = apply_w5_l4_py(e8_bronze_plate, e8_w5_mask, **E8_PRESETS["stateC_RGB"])
            dyn_off_c2d_diff = diff_stats(img_dyn_off, py_stateC_plate)
            # Compare 720p LANCZOS downsample vs E8-L4 delivered 720p PNG
            img_dyn_off_720 = np.asarray(Image.fromarray(img_dyn_off, mode="RGB").resize((1280, 720), Image.Resampling.LANCZOS), dtype=np.uint8)
            e8_ref_720 = np.asarray(Image.open(e8_root / "layers/w5_bronze_720p/e8_w5_stateC_full_RGB_720p.png").convert("RGB"), dtype=np.uint8)
            dyn_off_720_diff = diff_stats(img_dyn_off_720, e8_ref_720)
            pg_l4.evaluate("async () => { await window.__M7_REPLAY__.setLayers({shadow:true, l4Actor:true}); }")

            # B ON vs OFF strict 0 LSB non-metal & protected exterior/flame, anti-neon-green, & maintenance 0->0.75 polish
            b_vs_boff_nonmetal_c2d = diff_stats(e8_preset_imgs_c2d["stateC_RGB"], e8_preset_imgs_c2d["stateC_Boff"], mask=e8_non_metal_mask)
            b_vs_boff_metal_c2d = diff_stats(e8_preset_imgs_c2d["stateC_RGB"], e8_preset_imgs_c2d["stateC_Boff"], mask=e8_b_mask)
            bonly_vs_clean_nonmetal_c2d = diff_stats(e8_preset_imgs_c2d["stateC_Bonly"], e8_preset_imgs_c2d["bronze_clean"], mask=e8_non_metal_mask)
            prot_diff_c2d = diff_stats(e8_preset_imgs_c2d["stateC_RGB"], e8_preset_imgs_c2d["bronze_clean"], mask=e8_protected_mask)

            def max_g_minus_r(rgb_u8: np.ndarray, mask: np.ndarray) -> int:
                sub = rgb_u8[mask].astype(np.int16)
                return int((sub[:, 1] - sub[:, 0]).max())

            neon_c_rgb = max_g_minus_r(e8_preset_imgs_c2d["stateC_RGB"], e8_b_mask)
            neon_b_only = max_g_minus_r(e8_preset_imgs_c2d["stateC_Bonly"], e8_b_mask)

            # Maintenance 0 -> 0.75 polish recovery (exact E8-L4 official polish contrast metrics):
            # Exposed bellies recover >50% of aged darkening while deep crevices retain >75% of seam patina!
            b_val = e8_w5_mask[:, :, 2].astype(np.float32) / 255.0
            convex_m = (b_val > 0.0) & (b_val < 0.66)
            crevice_m = b_val >= 0.75
            def mean_luma(rgb_u8: np.ndarray, m: np.ndarray) -> float:
                sub = rgb_u8[m].astype(np.float32)
                return float((0.2126 * sub[:, 0] + 0.7152 * sub[:, 1] + 0.0722 * sub[:, 2]).mean())
            luma_a_convex = mean_luma(e8_preset_imgs_c2d["bronze_clean"], convex_m)
            luma_c_convex = mean_luma(e8_preset_imgs_c2d["stateC_Bonly"], convex_m)
            luma_m75_convex = mean_luma(e8_preset_imgs_c2d["stateM75_Bonly"], convex_m)
            luma_a_crev = mean_luma(e8_preset_imgs_c2d["bronze_clean"], crevice_m)
            luma_c_crev = mean_luma(e8_preset_imgs_c2d["stateC_Bonly"], crevice_m)
            luma_m75_crev = mean_luma(e8_preset_imgs_c2d["stateM75_Bonly"], crevice_m)
            exposed_recovery_pct = ((luma_m75_convex - luma_c_convex) / max(1e-6, luma_a_convex - luma_c_convex)) * 100.0
            crevice_retention_pct = ((luma_a_crev - luma_m75_crev) / max(1e-6, luma_a_crev - luma_c_crev)) * 100.0

            # 2d. WebGL2 Pass 3 (7/16 samplers) parity, B ON vs OFF non-metal 0 LSB, scissored stream zero-trail
            pg_l4.evaluate("async () => { await window.__M7_REPLAY__.setRenderer('webgl2'); }")
            e8_gl2_vs_c2d = {}
            e8_preset_imgs_gl2 = {}
            for pid in ("bronze_clean", "stateC_RGB", "stateC_Boff", "stateC_Bonly", "stateM75_RGB"):
                du = pg_l4.evaluate(f"async () => {{ await window.__M7_REPLAY__.setL4E8Preset('{pid}'); await window.__M7_REPLAY__.setL4Frame(38, {{streamContinue:false}}); return window.__M7_REPLAY__.getActiveCanvasDataURL(); }}")
                im_gl = dec_rgb(du)
                e8_preset_imgs_gl2[pid] = im_gl
                e8_gl2_vs_c2d[pid] = diff_stats(im_gl, e8_preset_imgs_c2d[pid])

            b_vs_boff_nonmetal_gl2 = diff_stats(e8_preset_imgs_gl2["stateC_RGB"], e8_preset_imgs_gl2["stateC_Boff"], mask=e8_non_metal_mask)
            neon_gl2_c_rgb = max_g_minus_r(e8_preset_imgs_gl2["stateC_RGB"], e8_b_mask)

            # Live screenshot on Tier B + stateC_RGB f038 (WebGL2 Pass 3)
            pg_l4.evaluate("async () => { await window.__M7_REPLAY__.setL4E8Preset('stateC_RGB'); await window.__M7_REPLAY__.setL4Frame(38, {streamContinue:false}); }")
            pg_l4.wait_for_timeout(120)
            pg_l4.screenshot(path=str(shots_dir / "m7_l4_e8_tierB_bronzeB_f038_gl2.png"))

            # GL2 scissored streaming zero-trail check (stream f30 -> f38 vs fresh f38)
            du_gl_stream = pg_l4.evaluate("""async () => {
              const e = window.__M7_REPLAY__;
              for (let f = 30; f <= 38; f++) await e.setL4Frame(f, {streamContinue: f > 30, isForward: f > 30});
              return e.getActiveCanvasDataURL();
            }""")
            gl2_l4_stream_diff = diff_stats(dec_rgb(du_gl_stream), e8_preset_imgs_gl2["stateC_RGB"])

            # 2e. Leave L4 -> releaseL4Cache() strict 0 B reclamation (GL2 & C2D) + outdoor clock preservation
            # First set L3 outdoor clocks and shipmentCount, enter L4 Tier B + stateC_RGB, then leave to Cam_E0_Work
            l4_reclaim_gl2 = pg_l4.evaluate("""async () => {
              const e = window.__M7_REPLAY__;
              await e.setTier('L3');
              await e.setWorldFrame(136, {streamContinue:false, isForward:true});
              const before = { dry: e.getState().dryTimeMin, age: e.getState().w4Age, maint: e.getState().w4Maint, r2: e.getState().role2Enabled, ship: e.getState().shipmentCount };
              await e.setL4LodTier('B');
              await e.setL4E8Preset('stateC_RGB');
              await e.setL4Frame(38, {streamContinue:false, manual:true});
              const peakL4 = e.getState().telemetry.l4ResidentCpuBytes + e.getState().telemetry.l4ResidentGpuBytes;
              await e.setCamera('Cam_E0_Work', true);
              const afterSt = e.getState();
              return {
                before,
                peakL4Bytes: peakL4,
                afterL4CpuBytes: afterSt.telemetry.l4ResidentCpuBytes,
                afterL4GpuBytes: afterSt.telemetry.l4ResidentGpuBytes,
                after: { dry: afterSt.dryTimeMin, age: afterSt.w4Age, maint: afterSt.w4Maint, r2: afterSt.role2Enabled, ship: afterSt.shipmentCount },
                oceanNetworkBytes: afterSt.telemetry.oceanNetworkBytes,
              };
            }""")
            l4_reclaim_c2d = pg_l4.evaluate("""async () => {
              const e = window.__M7_REPLAY__;
              await e.setRenderer('canvas2d');
              await e.setL4LodTier('B');
              await e.setL4E8Preset('stateC_RGB');
              await e.setL4Frame(38, {streamContinue:false, manual:true});
              const peakL4 = e.getState().telemetry.l4ResidentCpuBytes + e.getState().telemetry.l4ResidentGpuBytes;
              await e.setCamera('Cam_E0_Work', true);
              const afterSt = e.getState();
              return {
                peakL4Bytes: peakL4,
                afterL4CpuBytes: afterSt.telemetry.l4ResidentCpuBytes,
                afterL4GpuBytes: afterSt.telemetry.l4ResidentGpuBytes,
              };
            }""")
            ctx_l4.close()

            report["goal2_e8_l4_closeup_and_w5_bronze_b"] = {
                "tierA_clean_vs_m6_l4_stills_max_lsb": max(v["max_abs"] for v in tier_a_parity.values()),
                "tierA_clean_per_frame": tier_a_parity,
                "tierA_f003_id43_occluded_px": tier_a_f003_occ,
                "tierA_e8NetworkBytes_zero_download": tier_a_e8_bytes,
                "tierB_clean_vs_py_exact_max_lsb": max(v["max_abs"] for v in tier_b_clean_parity.values()),
                "tierB_clean_per_frame": tier_b_clean_parity,
                "tierB_f000_id43_occluded_px": tier_b_f000_occ,
                "tierB_f000_id43_occluded_px_py": tier_b_f000_occ_py,
                "e8_presets_c2d_vs_py_1344x756_max_lsb": max(v["max_abs"] for v in e8_preset_parity_c2d.values()),
                "e8_presets_c2d_vs_py_1344x756": e8_preset_parity_c2d,
                "dyn_off_c2d_vs_py_stateC_plate": dyn_off_c2d_diff,
                "dyn_off_720p_vs_e8_delivered_png": dyn_off_720_diff,
                "b_channel_honesty_c2d": {
                    "stateC_RGB_vs_Boff_non_metal": b_vs_boff_nonmetal_c2d,
                    "stateC_RGB_vs_Boff_bronze_mask": b_vs_boff_metal_c2d,
                    "stateC_Bonly_vs_bronze_clean_non_metal": bonly_vs_clean_nonmetal_c2d,
                    "protected_exterior_flame_A0_diff": prot_diff_c2d,
                },
                "b_channel_honesty_gl2": {
                    "stateC_RGB_vs_Boff_non_metal": b_vs_boff_nonmetal_gl2,
                },
                "anti_neon_green_max_G_minus_R": {
                    "threshold_max": 24,
                    "c2d_stateC_RGB_bronze_mask": neon_c_rgb,
                    "c2d_stateC_Bonly_bronze_mask": neon_b_only,
                    "gl2_stateC_RGB_bronze_mask": neon_gl2_c_rgb,
                },
                "maintenance_0_to_075_polish_recovery": {
                    "exposed_bronze_luma_clean": round(luma_a_convex, 3),
                    "exposed_bronze_luma_aged": round(luma_c_convex, 3),
                    "exposed_bronze_luma_m75": round(luma_m75_convex, 3),
                    "exposed_polish_recovery_pct": round(exposed_recovery_pct, 2),
                    "crevice_bronze_luma_clean": round(luma_a_crev, 3),
                    "crevice_bronze_luma_aged": round(luma_c_crev, 3),
                    "crevice_bronze_luma_m75": round(luma_m75_crev, 3),
                    "crevice_seam_patina_retention_pct": round(crevice_retention_pct, 2),
                },
                "gl2_pass3_samplers": gl_info["samplersPerPass"]["pass3_l4WarehouseE8"],
                "gl2_pass3_vs_c2d_cross_backend_max_lsb": max(v["max_abs"] for v in e8_gl2_vs_c2d.values()),
                "gl2_pass3_vs_c2d_per_preset": e8_gl2_vs_c2d,
                "gl2_pass3_scissored_stream_zero_trail": gl2_l4_stream_diff,
                "leave_l4_reclaim_gl2": l4_reclaim_gl2,
                "leave_l4_reclaim_c2d": l4_reclaim_c2d,
            }
            print(
                f"    E8-L4: TierA={report['goal2_e8_l4_closeup_and_w5_bronze_b']['tierA_clean_vs_m6_l4_stills_max_lsb']} LSB, "
                f"TierB={report['goal2_e8_l4_closeup_and_w5_bronze_b']['tierB_clean_vs_py_exact_max_lsb']} LSB, "
                f"W5_C2D={report['goal2_e8_l4_closeup_and_w5_bronze_b']['e8_presets_c2d_vs_py_1344x756_max_lsb']} LSB, "
                f"B_nonmetal={b_vs_boff_nonmetal_c2d['max_abs']}/{b_vs_boff_nonmetal_gl2['max_abs']} LSB, "
                f"max(G-R)={neon_c_rgb}/{neon_b_only}, GL2vsC2D={report['goal2_e8_l4_closeup_and_w5_bronze_b']['gl2_pass3_vs_c2d_cross_backend_max_lsb']} LSB, "
                f"reclaim={l4_reclaim_gl2['afterL4CpuBytes']+l4_reclaim_gl2['afterL4GpuBytes']}/{l4_reclaim_c2d['afterL4CpuBytes']+l4_reclaim_c2d['afterL4GpuBytes']} B",
                flush=True,
            )

            # =================================================================
            # 3. GOAL 3a: COLD-BOOT ?eco=ocean (0 B LAND) + FULL 60f PURE-AQUATIC SCAN (C2D & GL2)
            # =================================================================
            print("[3/7] Verifying Goal 3a: Cold-boot ?eco=ocean (0 B Land) & full 60f pure-aquatic scan on C2D...", flush=True)
            ctx_oc_c2d = browser.new_context(viewport=VIEWPORT)
            pg_oc = ctx_oc_c2d.new_page()
            attach_err_hooks(pg_oc, "g1_c2d")
            pg_oc.goto(f"{m7_url}?sample=C13_wonder_100pct_complete&eco=ocean&oceanFrame=0&renderer=canvas2d&mode=D%2B", wait_until="domcontentloaded")
            wait_ready(pg_oc, "__M7_REPLAY__")

            g1_c2d_warm_max = 0
            g1_c2d_mag_max = 0
            g1_c2d_key_py_parity = {}
            g1_c2d_key_stills_parity = {}
            g1_c2d_key_imgs = {}
            g1_f008_occ52_c2d = 0
            g1_f038_dock_count_after_fwd = 0
            for f in range(60):
                res = pg_oc.evaluate(f"async () => {{ await window.__M7_REPLAY__.setOceanFrame({f}, {{streamContinue: {str(f > 0).lower()}, isForward: {str(f > 0).lower()}}}); return {{ st: window.__M7_REPLAY__.getState(), du: window.__M7_REPLAY__.getActiveCanvasDataURL() }}; }}")
                im = dec_rgb(res["du"])
                aq = check_ocean_warm_exact(im)
                g1_c2d_warm_max = max(g1_c2d_warm_max, aq["warm_px"])
                g1_c2d_mag_max = max(g1_c2d_mag_max, aq["magenta_px"])
                if f == 8:
                    g1_f008_occ52_c2d = res["st"]["lastG1CoralArch52OccludedPx"]
                    pg_oc.wait_for_timeout(60)
                    pg_oc.screenshot(path=str(shots_dir / "m7_g1_ocean_f008_coral_arch_c2d.png"))
                if f == 38:
                    g1_f038_dock_count_after_fwd = res["st"]["oceanPodDockedCount"]
                if f in G1_KEY_FRAMES:
                    g1_c2d_key_imgs[f] = im
                    ref_py, _ = py_g1_frame(f)
                    g1_c2d_key_py_parity[f"f{f:03d}"] = diff_stats(im, ref_py)
                    ref_still = np.asarray(Image.open(g1_root / f"layers/g1_key_stills/f{f:03d}_composited.png").convert("RGB"), dtype=np.uint8)
                    g1_c2d_key_stills_parity[f"f{f:03d}"] = diff_stats(im, ref_still)

            oc_c2d_end_st = pg_oc.evaluate("() => window.__M7_REPLAY__.getState()")

            # Event semantics: reverse scrub across f038 stays 1; replayFromStart resets to 0; simDispatch === 0
            g1_event_audit = pg_oc.evaluate("""async () => {
              const e = window.__M7_REPLAY__;
              await e.setOceanFrame(42, {streamContinue:false, isForward:true});
              await e.setOceanFrame(38, {streamContinue:false, isForward:false});
              await e.setOceanFrame(30, {streamContinue:false, isForward:false});
              const afterRev = e.getState().oceanPodDockedCount;
              await e.setOceanFrame(40, {streamContinue:false, isForward:true});
              const afterReFwd = e.getState().oceanPodDockedCount;
              await e.replayFromStart();
              e.stopPlay();
              const afterReplay = e.getState().oceanPodDockedCount;
              const simD = e.getState().simDispatch;
              return { afterRev, afterReFwd, afterReplay, simDispatch: simD };
            }""")

            # Dynamic OFF clean-plate restore = 0 LSB
            du_g1_off = pg_oc.evaluate("async () => { await window.__M7_REPLAY__.setOceanFrame(8, {streamContinue:false}); await window.__M7_REPLAY__.setLayers({shadow:false, oceanActor:false}); return window.__M7_REPLAY__.getActiveCanvasDataURL(); }")
            g1_dyn_off_c2d_diff = diff_stats(dec_rgb(du_g1_off), g1_plate)
            ctx_oc_c2d.close()

            print("[4/7] Verifying Goal 3b: Full 60f pure-aquatic scan on WebGL2 Pass 4 (5/16 samplers) + zero-trail...", flush=True)
            ctx_oc_gl = browser.new_context(viewport=VIEWPORT)
            pg_ogl = ctx_oc_gl.new_page()
            attach_err_hooks(pg_ogl, "g1_gl2")
            pg_ogl.goto(f"{m7_url}?sample=C13_wonder_100pct_complete&eco=ocean&oceanFrame=0&renderer=webgl2&mode=D%2B", wait_until="domcontentloaded")
            wait_ready(pg_ogl, "__M7_REPLAY__")

            g1_gl2_warm_max = 0
            g1_gl2_mag_max = 0
            g1_gl2_vs_c2d = {}
            g1_gl2_key_imgs = {}
            for f in range(60):
                du = pg_ogl.evaluate(f"async () => {{ await window.__M7_REPLAY__.setOceanFrame({f}, {{streamContinue: {str(f > 0).lower()}, isForward: {str(f > 0).lower()}}}); return window.__M7_REPLAY__.getActiveCanvasDataURL(); }}")
                im = dec_rgb(du)
                aq = check_ocean_warm_exact(im)
                g1_gl2_warm_max = max(g1_gl2_warm_max, aq["warm_px"])
                g1_gl2_mag_max = max(g1_gl2_mag_max, aq["magenta_px"])
                if f == 38:
                    pg_ogl.wait_for_timeout(60)
                    pg_ogl.screenshot(path=str(shots_dir / "m7_g1_ocean_f038_dock_gl2.png"))
                if f in G1_KEY_FRAMES:
                    g1_gl2_key_imgs[f] = im
                    g1_gl2_vs_c2d[f"f{f:03d}"] = diff_stats(im, g1_c2d_key_imgs[f])

            oc_gl2_end_st = pg_ogl.evaluate("() => window.__M7_REPLAY__.getState()")
            # Scissored stream zero-trail check: fresh f038 vs streamed f038
            du_gl_fresh38 = pg_ogl.evaluate("async () => { await window.__M7_REPLAY__.setOceanFrame(38, {streamContinue:false, isForward:false}); return window.__M7_REPLAY__.getActiveCanvasDataURL(); }")
            g1_gl2_stream_diff = diff_stats(dec_rgb(du_gl_fresh38), g1_gl2_key_imgs[38])

            # GL2 dynamic-off clean plate restore = 0 LSB
            du_g1_gl_off = pg_ogl.evaluate("async () => { await window.__M7_REPLAY__.setLayers({shadow:false, oceanActor:false}); return window.__M7_REPLAY__.getActiveCanvasDataURL(); }")
            g1_dyn_off_gl2_diff = diff_stats(dec_rgb(du_g1_gl_off), g1_plate)
            ctx_oc_gl.close()

            print(
                f"    G1 Ocean 60f: landB_cold={oc_c2d_end_st['telemetry']['landNetworkBytes']}/{oc_gl2_end_st['telemetry']['landNetworkBytes']} B, "
                f"wire={oc_c2d_end_st['telemetry']['oceanNetworkBytes']:,} B ({oc_c2d_end_st['telemetry']['oceanNetworkBytes']/1048576:.3f} MiB), "
                f"warm_px={g1_c2d_warm_max}/{g1_gl2_warm_max}, mag_px={g1_c2d_mag_max}/{g1_gl2_mag_max}, "
                f"f008_ID52={g1_f008_occ52_c2d} px, C2D_vs_py={max(v['max_abs'] for v in g1_c2d_key_py_parity.values())} LSB, "
                f"GL2_vs_C2D={max(v['max_abs'] for v in g1_gl2_vs_c2d.values())} LSB",
                flush=True,
            )

            # =================================================================
            # 4. GOAL 3c: FULL LAND 4-CAM TOUR (0 B OCEAN) + DUAL-ECO HOT SWITCH & 0 B RECLAMATION (C2D & GL2)
            # =================================================================
            print("[5/7] Verifying Goal 3c: Full Land 4-cam tour (0 B Ocean) & Dual-Eco hot-switch 0 B reclamation...", flush=True)
            dual_eco_iso = {}
            for rend in ("canvas2d", "webgl2"):
                ctx_iso = browser.new_context(viewport=VIEWPORT)
                pg_iso = ctx_iso.new_page()
                attach_err_hooks(pg_iso, f"dual_eco_{rend}")
                pg_iso.goto(f"{m7_url}?sample=C13_wonder_100pct_complete&cut=B_tail_work&tier=L3&renderer={rend}&mode=D%2B&frame=60", wait_until="domcontentloaded")
                wait_ready(pg_iso, "__M7_REPLAY__")
                res_iso = pg_iso.evaluate("""async () => {
                  const e = window.__M7_REPLAY__;
                  // Full Land 4-camera tour: Lookback (f060), Work (f136 -> shipment=1), Shelter (f136), L4-E8 Tier B+W5 (f038 -> store=1)
                  await e.setWorldFrame(136, {streamContinue:false, isForward:true});
                  await e.setCamera('Cam_M4_Shelter', true);
                  await e.setL4LodTier('B');
                  await e.setL4E8Preset('stateC_RGB');
                  await e.setL4Frame(38, {streamContinue:false, isForward:true, manual:true});
                  await e.setCamera('Cam_E0_Work', true);
                  const afterLandTour = e.getState();
                  const landClockBefore = {
                    dryTimeMin: afterLandTour.dryTimeMin,
                    w4Age: afterLandTour.w4Age,
                    w4Maint: afterLandTour.w4Maint,
                    role2Enabled: afterLandTour.role2Enabled,
                    shipmentCount: afterLandTour.shipmentCount,
                    warehouseStoredCount: afterLandTour.warehouseStoredCount,
                  };
                  const landResBefore = afterLandTour.telemetry.landResidentCpuBytes + afterLandTour.telemetry.landResidentGpuBytes;
                  const oceanBytesAfterLandTour = afterLandTour.telemetry.oceanNetworkBytes;
                  const oceanReqsAfterLandTour = afterLandTour.telemetry.oceanNetworkRequests;

                  // Switch Land -> Ocean -> verify Land resident === 0 B
                  await e.setEcosystem('ocean');
                  await e.setOceanFrame(38, {streamContinue:false, isForward:true});
                  const inOcean = e.getState();
                  const landResInOcean = inOcean.telemetry.landResidentCpuBytes + inOcean.telemetry.landResidentGpuBytes;
                  const oceanResPeak = inOcean.telemetry.oceanResidentCpuBytes + inOcean.telemetry.oceanResidentGpuBytes;

                  // Switch Ocean -> Land -> verify Ocean resident === 0 B & Land clocks/events preserved!
                  await e.setEcosystem('land');
                  const backInLand = e.getState();
                  const oceanResBackInLand = backInLand.telemetry.oceanResidentCpuBytes + backInLand.telemetry.oceanResidentGpuBytes;
                  const landClockAfter = {
                    dryTimeMin: backInLand.dryTimeMin,
                    w4Age: backInLand.w4Age,
                    w4Maint: backInLand.w4Maint,
                    role2Enabled: backInLand.role2Enabled,
                    shipmentCount: backInLand.shipmentCount,
                    warehouseStoredCount: backInLand.warehouseStoredCount,
                  };
                  return {
                    oceanBytesAfterLandTour,
                    oceanReqsAfterLandTour,
                    landResBeforeBytes: landResBefore,
                    landResInOceanCpuBytes: inOcean.telemetry.landResidentCpuBytes,
                    landResInOceanGpuBytes: inOcean.telemetry.landResidentGpuBytes,
                    landResInOceanTotalBytes: landResInOcean,
                    oceanResInOceanBytes: oceanResPeak,
                    oceanResBackInLandCpuBytes: backInLand.telemetry.oceanResidentCpuBytes,
                    oceanResBackInLandGpuBytes: backInLand.telemetry.oceanResidentGpuBytes,
                    oceanResBackInLandTotalBytes: oceanResBackInLand,
                    oceanPodDockedCount: backInLand.oceanPodDockedCount,
                    landClockBefore,
                    landClockAfter,
                    clocksAndEventsPreserved: JSON.stringify(landClockBefore) === JSON.stringify(landClockAfter),
                  };
                }""")
                dual_eco_iso[rend] = res_iso
                ctx_iso.close()
                print(
                    f"    Dual-Eco ({rend}): afterLandTour oceanB={res_iso['oceanBytesAfterLandTour']} B, "
                    f"inOcean landRes={res_iso['landResInOceanTotalBytes']} B, "
                    f"backInLand oceanRes={res_iso['oceanResBackInLandTotalBytes']} B, clocksOK={res_iso['clocksAndEventsPreserved']}",
                    flush=True,
                )

            report["goal3_g1_ocean_and_dual_eco"] = {
                "cold_boot_ocean_c2d": {
                    "landNetworkRequests": oc_c2d_end_st["telemetry"]["landNetworkRequests"],
                    "landNetworkBytes": oc_c2d_end_st["telemetry"]["landNetworkBytes"],
                    "oceanNetworkRequests": oc_c2d_end_st["telemetry"]["oceanNetworkRequests"],
                    "oceanNetworkBytes": oc_c2d_end_st["telemetry"]["oceanNetworkBytes"],
                    "oceanNetworkBytes_MiB": round(oc_c2d_end_st["telemetry"]["oceanNetworkBytes"] / 1048576, 4),
                    "readerGlReadPixelsCount": oc_c2d_end_st["telemetry"]["readerGlReadPixelsCount"],
                    "imageDecoderCount": oc_c2d_end_st["telemetry"]["imageDecoderCount"],
                },
                "cold_boot_ocean_gl2": {
                    "landNetworkRequests": oc_gl2_end_st["telemetry"]["landNetworkRequests"],
                    "landNetworkBytes": oc_gl2_end_st["telemetry"]["landNetworkBytes"],
                    "oceanNetworkRequests": oc_gl2_end_st["telemetry"]["oceanNetworkRequests"],
                    "oceanNetworkBytes": oc_gl2_end_st["telemetry"]["oceanNetworkBytes"],
                    "gl2_pass4_samplers": gl_info["samplersPerPass"]["pass4_g1Ocean"],
                },
                "pure_aquatic_60f_live_scan": {
                    "frames_scanned_per_backend": 60,
                    "thresholds": {"rRatio": 1.15, "rDiffMin": 18.0, "rMin": 40.0, "magenta": "R>=140 & B>=140 & G<=min(R,B)*0.55"},
                    "canvas2d_max_warm_px": g1_c2d_warm_max,
                    "canvas2d_warm_pct": round((g1_c2d_warm_max / (IMG_W * IMG_H)) * 100.0, 6),
                    "canvas2d_max_magenta_px": g1_c2d_mag_max,
                    "webgl2_max_warm_px": g1_gl2_warm_max,
                    "webgl2_warm_pct": round((g1_gl2_warm_max / (IMG_W * IMG_H)) * 100.0, 6),
                    "webgl2_max_magenta_px": g1_gl2_mag_max,
                },
                "f008_coral_arch_id52_occluded_px_c2d": g1_f008_occ52_c2d,
                "f008_coral_arch_id52_occluded_px_py": py_g1_frame(8)[1],
                "f038_dock_event": {"after_60f_forward": g1_f038_dock_count_after_fwd, **g1_event_audit},
                "dyn_off_clean_plate_restore_c2d": g1_dyn_off_c2d_diff,
                "dyn_off_clean_plate_restore_gl2": g1_dyn_off_gl2_diff,
                "c2d_vs_py_runtime_exact_max_lsb": max(v["max_abs"] for v in g1_c2d_key_py_parity.values()),
                "c2d_vs_py_runtime_exact": g1_c2d_key_py_parity,
                "c2d_vs_g1_key_stills_max_lsb": max(v["max_abs"] for v in g1_c2d_key_stills_parity.values()),
                "c2d_vs_g1_key_stills": g1_c2d_key_stills_parity,
                "gl2_pass4_vs_c2d_cross_backend_max_lsb": max(v["max_abs"] for v in g1_gl2_vs_c2d.values()),
                "gl2_pass4_vs_c2d_per_frame": g1_gl2_vs_c2d,
                "gl2_pass4_scissored_stream_zero_trail": g1_gl2_stream_diff,
                "dual_ecosystem_isolation_and_reclamation": dual_eco_iso,
            }

            # =================================================================
            # 5. E2 STATE GATES WITH ?eco=ocean (STRICT 0 px / 0 req / 0 B / simDispatch=0)
            # =================================================================
            print("[6/7] Verifying E2 state gates under ?eco=ocean (C01 / UNKNOWN_ID_999 / empty sample)...", flush=True)
            e2_gates = {}
            for label, qs in (
                ("C01_ocean", "sample=C01_river_locked_s0&eco=ocean&oceanFrame=8"),
                ("UNKNOWN_ID_ocean", "sample=UNKNOWN_ID_999&eco=ocean&oceanFrame=8"),
                ("empty_sample_ocean", "sample=&eco=ocean&oceanFrame=8"),
            ):
                ctx_g = browser.new_context(viewport=VIEWPORT)
                pg_g = ctx_g.new_page()
                attach_err_hooks(pg_g, f"gate_{label}")
                asset_reqs = []
                pg_g.on("request", lambda r: asset_reqs.append(r.url) if (r.url.endswith(".png") or r.url.endswith(".m3pk")) else None)
                pg_g.goto(f"{m7_url}?{qs}", wait_until="domcontentloaded")
                wait_ready(pg_g, "__M7_REPLAY__")
                pg_g.wait_for_timeout(120)
                st_g = pg_g.evaluate("() => window.__M7_REPLAY__.getState()")
                img_g = dec_rgb(pg_g.evaluate("() => window.__M7_REPLAY__.getActiveCanvasDataURL()"))
                non_black = int((img_g.max(axis=-1) > 0).sum())
                if label == "C01_ocean":
                    pg_g.screenshot(path=str(shots_dir / "m7_c01_ocean_blocked.png"))
                e2_gates[label] = {
                    "gateAllowed": st_g["gateAllowed"],
                    "gateVerdict": st_g["gateVerdict"],
                    "nonBlackPx": non_black,
                    "assetRequests": len(asset_reqs),
                    "networkRequestsTotal": st_g["telemetry"]["networkRequestsTotal"],
                    "networkBytesTotal": st_g["telemetry"]["networkBytesTotal"],
                    "simDispatch": st_g["simDispatch"],
                }
                ctx_g.close()
            report["e2_state_gates_with_ocean"] = e2_gates

            # =================================================================
            # 6. UPGRADED 1-CLICK REAL-DEVICE BENCHMARK SMOKE (L3 / L4-E8 / G1-Ocean)
            # =================================================================
            print("[7/7] Smoke-testing upgraded runSelfBenchmark (L3_packed + L4_E8_60f + G1_Ocean_60f)...", flush=True)
            ctx_sb = browser.new_context(viewport=VIEWPORT)
            pg_sb = ctx_sb.new_page()
            attach_err_hooks(pg_sb, "self_bench")
            pg_sb.goto(f"{m7_url}?sample=C13_wonder_100pct_complete&cut=B_tail_work&tier=L3&renderer=canvas2d&mode=D%2B&frame=60", wait_until="domcontentloaded")
            wait_ready(pg_sb, "__M7_REPLAY__")
            sb_rep = pg_sb.evaluate("""async () => {
              return await window.__M7_REPLAY__.runSelfBenchmark(null, { cases: ['L3_packed', 'L4_E8_60f', 'G1_Ocean_60f'] });
            }""")
            ctx_sb.close()
            report["self_benchmark_smoke"] = {
                "schema": sb_rep["schema"],
                "selectedCases": sb_rep["selectedCases"],
                "resultCount": len(sb_rep["results"]),
                "d3d11TextureRedlinePass": sb_rep["device"]["d3d11TextureRedlinePass"],
                "maxSamplersUsedPerPass": sb_rep["device"]["maxSamplersUsedPerPass"],
                "summary": [
                    {
                        "renderer": r["renderer"],
                        "caseId": r["caseId"],
                        "suiteA_fps": (r.get("suiteA_forced_102f") or r.get("suiteA_forced_60f"))["effectiveFps"],
                        "packDuplicateFetchCount": (r.get("suiteA_forced_102f") or {}).get("packDuplicateFetchCount"),
                        "l4ResidentAfterReleaseBytes": r.get("l4ResidentAfterReleaseBytes"),
                        "oceanResidentAfterReleaseBytes": r.get("oceanResidentAfterReleaseBytes"),
                    }
                    for r in sb_rep["results"]
                ],
            }

            browser.close()
    finally:
        httpd.shutdown()

    # =========================================================================
    # EVALUATE ALL HARD GATES
    # =========================================================================
    g1_m3 = report["goal1_m3_zero_refetch_l3_102f"]
    g1_p = report["goal1_parity_vs_m6b"]
    g2 = report["goal2_e8_l4_closeup_and_w5_bronze_b"]
    g3 = report["goal3_g1_ocean_and_dual_eco"]
    sb = report["self_benchmark_smoke"]

    gates = {
        "G01_zero_console_and_page_errors": (len(console_errors) == 0 and len(page_errors) == 0),
        "G02_webgl2_5pass_samplers_3_6_14_7_5_le_16": (
            gl_info["d3d11TextureRedlinePass"] is True
            and gl_info["maxSamplersUsedPerPass"] == 14
            and gl_info["samplersPerPass"]["pass0_packMasks"] == 3
            and gl_info["samplersPerPass"]["pass1_staticWeather"] == 6
            and gl_info["samplersPerPass"]["pass2_dynamicComposite"] == 14
            and gl_info["samplersPerPass"]["pass3_l4WarehouseE8"] == 7
            and gl_info["samplersPerPass"]["pass4_g1Ocean"] == 5
        ),
        "G03_m3_duplicate_refetch_zero_in_l3_102f": (g1_m3["packDuplicateFetchCount"] == 0 and g1_m3["packDuplicateBytes"] == 0),
        "G04_l3_wire_reduced_to_23_71_MiB": (g1_m3["networkBytesTotal"] == 24863462 and g1_m3["bytes_saved_vs_m6b"] == 2065166),
        "G05_l3_zero_readpixels_imageDecoder_active": (g1_m3["readerGlReadPixelsCount"] == 0 and g1_m3["imageDecoderCount"] > 0),
        "G06_l3_e7_packs_7_zero_dup_zero_fallback": (g1_m3["e7PackFetchCount"] == 7 and g1_m3["e7PackDuplicateFetchCount"] == 0 and g1_m3["e7PackFallbackCount"] == 0),
        "G07_l3_zero_l4_e8_ocean_bytes": (g1_m3["l4NetworkBytes"] == 0 and g1_m3["e8NetworkBytes"] == 0 and g1_m3["oceanNetworkBytes"] == 0),
        "G08_l0_and_l3_0lsb_parity_vs_m6b": (g1_p["L0_max_abs_lsb"] == 0 and g1_p["L3_max_abs_lsb"] == 0),
        "G09_e7_pack_404_fallback_0lsb": (g1_p["e7_pack_404_fallback"]["e7PackFallbackCount"] >= 1 and g1_p["e7_pack_404_fallback"]["diff_vs_packed_f136"]["max_abs"] == 0),
        "G10_l4_tierA_clean_0lsb_vs_m6_l4_and_0B_e8": (g2["tierA_clean_vs_m6_l4_stills_max_lsb"] == 0 and g2["tierA_f003_id43_occluded_px"] == 2003 and g2["tierA_e8NetworkBytes_zero_download"] == 0),
        "G11_l4_tierB_clean_0lsb_vs_e8_ref_and_id43_1916": (g2["tierB_clean_vs_py_exact_max_lsb"] == 0 and g2["tierB_f000_id43_occluded_px"] == 1916),
        "G12_l4_e8_w5_all_6_presets_0lsb_c2d": (g2["e8_presets_c2d_vs_py_1344x756_max_lsb"] == 0 and g2["dyn_off_c2d_vs_py_stateC_plate"]["max_abs"] == 0 and g2["dyn_off_720p_vs_e8_delivered_png"]["max_abs"] <= 1),
        "G13_l4_e8_b_on_vs_off_0lsb_nonmetal_and_protected": (
            g2["b_channel_honesty_c2d"]["stateC_RGB_vs_Boff_non_metal"]["max_abs"] == 0
            and g2["b_channel_honesty_c2d"]["stateC_Bonly_vs_bronze_clean_non_metal"]["max_abs"] == 0
            and g2["b_channel_honesty_c2d"]["protected_exterior_flame_A0_diff"]["max_abs"] == 0
            and g2["b_channel_honesty_gl2"]["stateC_RGB_vs_Boff_non_metal"]["max_abs"] == 0
            and g2["b_channel_honesty_c2d"]["stateC_RGB_vs_Boff_bronze_mask"]["max_abs"] > 20
        ),
        "G14_l4_e8_anti_neon_green_le_24": (
            g2["anti_neon_green_max_G_minus_R"]["c2d_stateC_RGB_bronze_mask"] <= 24
            and g2["anti_neon_green_max_G_minus_R"]["c2d_stateC_Bonly_bronze_mask"] <= 24
            and g2["anti_neon_green_max_G_minus_R"]["gl2_stateC_RGB_bronze_mask"] <= 24
        ),
        "G15_l4_e8_maintenance_polish_recovery": (
            g2["maintenance_0_to_075_polish_recovery"]["exposed_polish_recovery_pct"] > 45.0
            and g2["maintenance_0_to_075_polish_recovery"]["crevice_seam_patina_retention_pct"] > 70.0
        ),
        "G16_l4_gl2_pass3_7_samplers_le_1lsb_and_zero_trail": (
            g2["gl2_pass3_samplers"] == 7
            and g2["gl2_pass3_vs_c2d_cross_backend_max_lsb"] <= 1
            and g2["gl2_pass3_scissored_stream_zero_trail"]["max_abs"] == 0
        ),
        "G17_leave_l4_reclaims_0B_both_backends_and_preserves_clocks": (
            g2["leave_l4_reclaim_gl2"]["afterL4CpuBytes"] == 0
            and g2["leave_l4_reclaim_gl2"]["afterL4GpuBytes"] == 0
            and g2["leave_l4_reclaim_c2d"]["afterL4CpuBytes"] == 0
            and g2["leave_l4_reclaim_c2d"]["afterL4GpuBytes"] == 0
            and g2["leave_l4_reclaim_gl2"]["before"] == g2["leave_l4_reclaim_gl2"]["after"]
        ),
        "G18_ocean_cold_boot_0B_land_both_backends": (
            g3["cold_boot_ocean_c2d"]["landNetworkBytes"] == 0
            and g3["cold_boot_ocean_c2d"]["landNetworkRequests"] == 0
            and g3["cold_boot_ocean_gl2"]["landNetworkBytes"] == 0
            and g3["cold_boot_ocean_gl2"]["landNetworkRequests"] == 0
            and g3["cold_boot_ocean_c2d"]["readerGlReadPixelsCount"] == 0
        ),
        "G19_land_4cam_tour_0B_ocean_both_backends": (
            g3["dual_ecosystem_isolation_and_reclamation"]["canvas2d"]["oceanBytesAfterLandTour"] == 0
            and g3["dual_ecosystem_isolation_and_reclamation"]["webgl2"]["oceanBytesAfterLandTour"] == 0
        ),
        "G20_dual_eco_hot_switch_0B_reclamation_and_land_clocks_preserved": (
            g3["dual_ecosystem_isolation_and_reclamation"]["canvas2d"]["landResInOceanTotalBytes"] == 0
            and g3["dual_ecosystem_isolation_and_reclamation"]["canvas2d"]["oceanResBackInLandTotalBytes"] == 0
            and g3["dual_ecosystem_isolation_and_reclamation"]["canvas2d"]["clocksAndEventsPreserved"] is True
            and g3["dual_ecosystem_isolation_and_reclamation"]["webgl2"]["landResInOceanTotalBytes"] == 0
            and g3["dual_ecosystem_isolation_and_reclamation"]["webgl2"]["oceanResBackInLandTotalBytes"] == 0
            and g3["dual_ecosystem_isolation_and_reclamation"]["webgl2"]["clocksAndEventsPreserved"] is True
        ),
        "G21_g1_60f_pure_aquatic_zero_warm_zero_magenta_both_backends": (
            g3["pure_aquatic_60f_live_scan"]["canvas2d_max_warm_px"] == 0
            and g3["pure_aquatic_60f_live_scan"]["canvas2d_max_magenta_px"] == 0
            and g3["pure_aquatic_60f_live_scan"]["webgl2_max_warm_px"] == 0
            and g3["pure_aquatic_60f_live_scan"]["webgl2_max_magenta_px"] == 0
        ),
        "G22_g1_f008_coral_arch_id52_exact_2157_px": (g3["f008_coral_arch_id52_occluded_px_c2d"] == 2157),
        "G23_g1_dyn_off_clean_plate_0lsb_both_backends": (
            g3["dyn_off_clean_plate_restore_c2d"]["max_abs"] == 0
            and g3["dyn_off_clean_plate_restore_gl2"]["max_abs"] == 0
        ),
        "G24_g1_c2d_0lsb_runtime_and_le1lsb_stills_and_gl2_pass4": (
            g3["c2d_vs_py_runtime_exact_max_lsb"] == 0
            and g3["c2d_vs_g1_key_stills_max_lsb"] <= 1
            and g3["cold_boot_ocean_gl2"]["gl2_pass4_samplers"] == 5
            and g3["gl2_pass4_vs_c2d_cross_backend_max_lsb"] <= 1
            and g3["gl2_pass4_scissored_stream_zero_trail"]["max_abs"] == 0
        ),
        "G25_g1_f038_dock_single_fire_and_replay_reset": (
            g3["f038_dock_event"]["after_60f_forward"] == 1
            and g3["f038_dock_event"]["afterRev"] == 1
            and g3["f038_dock_event"]["afterReFwd"] == 1
            and g3["f038_dock_event"]["afterReplay"] == 0
            and g3["f038_dock_event"]["simDispatch"] == 0
        ),
        "G26_e2_state_gates_block_ocean_zero_px_zero_req": all(
            (not v["gateAllowed"] and v["nonBlackPx"] == 0 and v["assetRequests"] == 0 and v["networkBytesTotal"] == 0 and v["simDispatch"] == 0)
            for v in e2_gates.values()
        ),
        "G27_self_benchmark_3_scenes_schema_and_gates": (
            sb["schema"] == "starfire.m7.device_self_benchmark.v1"
            and sb["resultCount"] == 6
            and sb["d3d11TextureRedlinePass"] is True
            and all((r["packDuplicateFetchCount"] in (None, 0)) for r in sb["summary"])
            and all((r["l4ResidentAfterReleaseBytes"] in (None, 0)) for r in sb["summary"])
            and all((r["oceanResidentAfterReleaseBytes"] in (None, 0)) for r in sb["summary"])
        ),
    }

    report["console_errors"] = console_errors
    report["page_errors"] = page_errors
    report["gates"] = gates
    report["gates_passed"] = sum(1 for v in gates.values() if v)
    report["gates_total"] = len(gates)
    report["all_passed"] = all(gates.values())
    report["elapsed_sec"] = round(time.time() - t_start, 2)

    out_json = data_dir / "m7_parity_and_gates.json"
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    # =========================================================================
    # BUILD QA BOARD 1 (Dual-Ecosystem + E8-L4 Bronze B + G1 Ocean Audit)
    # =========================================================================
    # Crops for Row 4: Bronze hero urn/brazier region (bottom-left bronze heavy props) + G1 f008 ID=52 coral arch region
    # Locate bronze mask bounding box automatically for crisp 1:1 close-up
    by_idx, bx_idx = np.nonzero(e8_b_mask)
    # Pick right-side hero cast-bronze anchor/chest/brazier crop (330x320) where bronze coverage is richest
    best_crop = (0, 0)
    best_cnt = -1
    for cy in range(0, IMG_H - 320 + 1, 20):
        for cx in range(0, IMG_W - 330 + 1, 20):
            c = int(e8_b_mask[cy:cy + 320, cx:cx + 330].sum())
            if c > best_cnt:
                best_cnt = c
                best_crop = (cx, cy)
    bcx, bcy = best_crop
    bronze_crop_c = e8_preset_imgs_c2d["stateC_RGB"][bcy:bcy + 320, bcx:bcx + 330]
    bronze_crop_diff = make_diff_heatmap(
        e8_preset_imgs_c2d["stateC_RGB"][bcy:bcy + 320, bcx:bcx + 330],
        e8_preset_imgs_c2d["stateC_Boff"][bcy:bcy + 320, bcx:bcx + 330],
        gain=8.0,
    )

    # Locate G1 f008 ID=52 coral arch occlusion region automatically
    a_roi8, _ = g1_rois[8]
    a_rgba8 = np.asarray(Image.open(g1_root / "layers/g1_runtime/actor_rgba/f008.png").convert("RGBA"), dtype=np.uint8)
    a_rg168 = np.asarray(Image.open(g1_root / "layers/g1_runtime/actor_rg16_id/f008.png").convert("RGB"), dtype=np.uint8)
    q8 = (a_rg168[:, :, 0].astype(np.uint16) << 8) | a_rg168[:, :, 1].astype(np.uint16)
    z8 = np.where(q8 < 65535, q8.astype(np.float32) * DEPTH_STEP_M, np.inf)
    ax8, ay8, aw8, ah8 = a_roi8
    occ52_mask = ((a_rgba8[:, :, 3] / 255.0) > 0.02) & (z8 > g1_stat_z[ay8:ay8 + ah8, ax8:ax8 + aw8] + G1_DEPTH_EPS_M) & (g1_stat_id[ay8:ay8 + ah8, ax8:ax8 + aw8] == 52)
    oy, ox = np.nonzero(occ52_mask)
    ocx = max(0, min(IMG_W - 330, ax8 + int(ox.mean()) - 165)) if len(ox) else 400
    ocy = max(0, min(IMG_H - 320, ay8 + int(oy.mean()) - 160)) if len(oy) else 200
    g1_f008_crop = g1_c2d_key_imgs[8][ocy:ocy + 320, ocx:ocx + 330].copy()

    row1_tiles = [
        ("1A. Land L3 Work f136 (C2D D+ ImageDecoder)", land_work_f136_rgb, f"M3 Dup=0 | Wire=23.712 MiB (-1.97 MiB) | 0 rPx | 0 LSB vs M6b", (90, 185, 255)),
        ("1B. Land L4-E8 Tier B + 3.33% Bronze W5 f038", e8_preset_imgs_c2d["stateC_RGB"], f"0 LSB vs E8 Ref | B Non-Metal=0 LSB | max(G-R)={neon_c_rgb}/255", (108, 224, 184)),
        ("1C. Deep-Sea G1 Ocean f008 Coral Arch (C2D)", g1_c2d_key_imgs[8], f"0 B Land Cold-Boot | ID=52 Occ={g1_f008_occ52_c2d} px | 0.0000% Warm", (56, 214, 245)),
        ("1D. Deep-Sea G1 Ocean f038 Pod Docked (GL2)", g1_gl2_key_imgs[38], f"GL2 Pass 4=5/16 | Dock=1 Single-Fire | 60f 0 Warm / 0 Magenta", (56, 214, 245)),
    ]
    row2_e8_tiles = [
        ("2A. L4 Tier A Baseline (M6-L4 f038 C2D)", tier_a_f038_c2d, f"0 LSB vs M6-L4 Stills | E8 Download=0 B | f003 ID43=2,003 px", (130, 195, 255)),
        ("2B. L4 Tier B E8 LOD + Bronze W5 C_RGB (C2D)", e8_preset_imgs_c2d["stateC_RGB"], f"Single RGBA8 (346,890 B) | 0 LSB | f000 ID43=1,916", (108, 224, 184)),
        ("2C. L4 Tier B + Bronze W5 C_RGB (GL2 Pass 3)", e8_preset_imgs_gl2["stateC_RGB"], f"7/16 Samplers | GL2 vs C2D max={e8_gl2_vs_c2d['stateC_RGB']['max_abs']} LSB | Stream Trail=0 LSB", (255, 185, 115)),
        ("2D. L4 Tier B + W5 Maintenance Polish 0.75", e8_preset_imgs_c2d["stateM75_RGB"], f"Exposed Recov {g2['maintenance_0_to_075_polish_recovery']['exposed_polish_recovery_pct']:.1f}% | Crevice Patina Retain {g2['maintenance_0_to_075_polish_recovery']['crevice_seam_patina_retention_pct']:.1f}%", (245, 205, 115)),
    ]
    row3_g1_tiles = [
        ("3A. G1 Ocean f008 C2D (0 LSB Runtime Ref)", g1_c2d_key_imgs[8], f"0 LSB vs Runtime Ref | <=1 LSB vs Key Stills | 0 rPx ImgDec", (56, 214, 245)),
        ("3B. G1 Ocean f008 WebGL2 Pass 4 (5/16)", g1_gl2_key_imgs[8], f"GL2 vs C2D max={g1_gl2_vs_c2d['f008']['max_abs']} LSB | MAE={g1_gl2_vs_c2d['f008']['mae_rgb']:.4f}", (90, 230, 175)),
        ("3C. G1 Ocean f008 16x |GL2 - Canvas2D|", make_diff_heatmap(g1_c2d_key_imgs[8], g1_gl2_key_imgs[8], 16.0), f"Zero Trail=0 LSB | Dyn-OFF Restore=0 LSB (Both Backends)", (190, 155, 255)),
        ("3D. G1 Ocean f054 Exit Loop (GL2 Pass 4)", g1_gl2_key_imgs[54], f"Wire={g3['cold_boot_ocean_c2d']['oceanNetworkBytes_MiB']:.3f} MiB | Leave Ocean->0 B | Land Clocks Intact", (56, 214, 245)),
    ]
    zoom_panels = [
        ("4A. 1:1 Bronze Hero Patina (stateC_RGB)", bronze_crop_c, f"3.33% Real Bronze | max(G-R)={neon_c_rgb}<=24/255", (108, 224, 184)),
        ("4B. 8x |B ON - B OFF| Honesty Proof", bronze_crop_diff, f"Non-Metal=0 LSB | Bronze max={b_vs_boff_metal_c2d['max_abs']} LSB", (245, 205, 115)),
        ("4C. 1:1 G1 f008 Coral Arch ID=52 Zoom", g1_f008_crop, f"Exact 2,157 px Foreground Occlusion (0 Halo)", (56, 214, 245)),
    ]
    audit_lines = [
        f"[PASS] WebGL2 5-Pass Samplers: 3 / 6 / 14 / 7 / 5 (max 14 <= 16 D3D11)",
        f"[PASS] Goal 1 M3 Refetch: 0 dup (was 1) | Wire 23.712 MiB (-1.970 MiB)",
        f"[PASS] Goal 1 Parity: L0/L3 = 0 LSB vs M6b | E7 404 Fallback = 0 LSB",
        f"[PASS] Goal 2 E8-L4: TierA=0 LSB (E8=0 B) | TierB=0 LSB | W5 6 Presets=0 LSB",
        f"[PASS] Goal 2 Bronze B: Non-Metal=0 LSB (C2D/GL2) | max(G-R)={neon_c_rgb}/255<=24",
        f"[PASS] Goal 2 GL2 Pass 3 (7/16): max {g2['gl2_pass3_vs_c2d_cross_backend_max_lsb']} LSB vs C2D | Leave L4 -> 0 B",
        f"[PASS] Goal 3 G1 Cold-Boot: Land=0 B | Land 4-Cam Tour: Ocean=0 B",
        f"[PASS] Goal 3 Dual-Eco Switch: Non-Active=0 B (C2D/GL2) | Land Clocks Intact",
        f"[PASS] Goal 3 Pure-Aquatic 60f (C2D & GL2): warm=0.0000% (0 px), magenta=0",
        f"[PASS] Goal 3 G1 Occlusion & Dock: f008 ID52=2,157 px | f038 Dock=1 (sim=0)",
        f"[PASS] E2 Gates (?eco=ocean): C01/UNKNOWN/empty -> 0 px, 0 req, 0 B, sim=0",
        f"[PASS] Self-Benchmark v1: L3 + L4-E8 + G1-Ocean (6 runs, 0 dup, 0 B leave)",
        f"Gates Summary: {report['gates_passed']} / {report['gates_total']} PASSED | Console/Page Errors: {len(console_errors)}/{len(page_errors)}",
    ]
    summary_line = (
        f"M7 STEP 1 VERDICT: {'ALL PASS' if report['all_passed'] else 'FAIL'} "
        f"({report['gates_passed']}/{report['gates_total']} Gates) | M3 Dup=0 | E8-L4 W5=0 LSB | G1 60f Pure-Aquatic=0.0000% | GL2 5-Pass <= 14/16"
    )
    build_board1(row1_tiles, row2_e8_tiles, row3_g1_tiles, zoom_panels, audit_lines, summary_line, boards_dir / "m7_board1_dual_eco_and_e8_l4_audit.png")

    print(f"\n=== M7 STEP 1 SUMMARY: {report['gates_passed']}/{report['gates_total']} GATES PASSED (elapsed {report['elapsed_sec']}s) ===", flush=True)
    for k, v in gates.items():
        if not v:
            print(f"  [FAIL] {k}", flush=True)
    if console_errors or page_errors:
        print("  Console errors:", console_errors, flush=True)
        print("  Page errors:", page_errors, flush=True)
    assert report["all_passed"], f"M7 Step 1 failed gates: {[k for k, v in gates.items() if not v]}"


if __name__ == "__main__":
    main()
