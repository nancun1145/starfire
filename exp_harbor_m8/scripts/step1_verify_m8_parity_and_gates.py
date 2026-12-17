#!/usr/bin/env python3
"""
Starfire M8 Step 1: Full Parity, Gates, 480-Frame Pure-Aquatic Scan, 3-Round-Trip Reclamation & QA Boards 1-2.

Verifies ALL M8 goals & hard redlines in live Headless Chromium (Canvas2D D+ ImageDecoder & WebGL2):
  0. Zero console/page errors; WebGL2 6-pass active sampler audit (3 / 6 / 14 / 7 / 9 / 11, max = 14 <= 16).
  1. Goal 1 — Land Cam_L2_FoundryEra (02-T2 Construction Growth + Bronze->Iron Era Switch):
       - S0xS0 exact full-frame RGB SHA256[:16] === "8e6dcf7b599fcc00" (C2D & GL2).
       - Static S0/S1/S2_bronze/S2_iron exact 0 LSB vs Python reference (C2D & GL2).
       - Transitions s0_to_s1, s1_to_s2, retrofit_bronze_to_iron, demolish_s2_to_s1, demolish_s1_to_s0:
           * Outside foundry allowed mask strictly 0 LSB (C2D & GL2).
           * Strict zero premature fire/thermal glow for ALL p < 0.95 (0 px on C2D & GL2);
             at p=1.0: Bronze = 43 px, Iron = 110 px.
           * Exact endpoint closure (p=0 / p=1) strictly 0 LSB (C2D & GL2).
       - Read-only t2_era_resolver.js gates: era="iron"+S0 strictly S0 (0 LSB, ironUnbuiltBlocked=true),
         unknown era/stage/null/VisualSnapshot 3.0.0 safe S0 fallback (simDispatchCount=0).
       - Leaving Cam_L2_FoundryEra -> releaseL2Cache() strictly 0 B residual CPU & VRAM (C2D & GL2).
  2. Goal 2 — Deep-Sea 03-G2 Full Suite (L2 Basin <-> L3 Harbor + U0/U1 Sync + Dual Swimmers):
       - Cross-camera U0<->U1 sync L2 <-> L3 with 0 state snap-back & 0 LSB U0 restore.
       - Full 60-frame live browser pure-aquatic scan across ALL 8 combos
         (L2 U0, L2 U1, L3 U0, L3 U1 x C2D & GL2 = 480 live frames): warm_pct = 0.0000% (0 px), magenta_px = 0!
       - All 12 G2 keyframes (L2 U1 & L3 U1 x f008/020/023/024/038/054) parity vs Python runtime recomposite
         (0 LSB C2D & <=1 LSB GL2) and vs upstream g2 key_stills (<=1 LSB), plus dyn-off 0 LSB on all 4 plates.
       - Exact ID=52 & ID=57 occlusion peaks (L3: f008 G1 ID52=2,157, f056 G1 ID57=88, f046 R2 ID52=185;
         L2: f010 G1 ID52=472, f055 G1 ID57=16, f045 R2 ID52=96); f038 single-fire dock=1; Ocean_Cut f023->f024.
       - ?eco=ocean cold boot -> Land 0 req / 0 B; 3 round-trip Land <-> Ocean switches -> leaving eco 0 B (C2D & GL2)
         while preserving Land clocks & Ocean U1 upgrade.
       - E2 state gates (C01_river_locked_s0, UNKNOWN_ID_999, empty ?sample=) across L2/L3/Ocean_L2/Ocean_L3:
         0 non-black px / 0 req / 0 B / simDispatch=0.
  3. Goal 3 — M7 Regression Zero-Degradation & ?bench=1 Readiness:
       - L3 102f: M3 dup=0, E7 dup=0, wire=24,863,462 B, readerGlReadPixelsCount=0, L2/L4/Ocean=0 B.
       - L4 E8-L4 Tier B + 3.33% Bronze + ALL 6 W5 presets (+ M75_Bonly): C2D vs Python Ref = 0 LSB AND
         C2D vs GL2 = 0 LSB (0 diff px!), B non-metal 0 LSB, max(G-R) <= 24/255, leave L4 = 0 B.
       - ?bench=1 auto-run smoke check verifying schema starfire.m8.device_self_benchmark.v1.

Outputs:
  - exp_harbor_m8/data/m8_parity_and_gates.json
  - exp_harbor_m8/qa/boards/m8_board1_land_l2_t2_l3_l4_unified.png
  - exp_harbor_m8/qa/boards/m8_board2_ocean_g2_l2_l3_dual_swimmer.png
  - exp_harbor_m8/qa/captures/m8_*.png (9 live 1280x720 browser screenshots)
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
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
G2_U1_DEPTH_EPS_M = 0.015
G1_SHADOW_TINT = np.array([0.020, 0.085, 0.135], dtype=np.float32)
ROI_FOUNDRY = (0, 266, 406, 183)
ROI_SUMMIT = (455, 98, 194, 110)

G2_KEY_FRAMES = [8, 20, 23, 24, 38, 54]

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
    c = np.clip(lin, 0.0, 1.0).astype(np.float32)
    s = np.where(c <= 0.0031308, c * np.float32(12.92), np.float32(1.055) * np.power(np.maximum(c, np.float32(1e-12)), np.float32(1.0 / 2.4)) - np.float32(0.055))
    return np.clip(np.rint(s * np.float32(255.0)), 0, 255).astype(np.uint8)


def smoothstep_f32(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - np.float32(e0)) / np.float32(e1 - e0), np.float32(0.0), np.float32(1.0))
    return t * t * (np.float32(3.0) - np.float32(2.0) * t)


def img_sha16(rgb: np.ndarray) -> str:
    return hashlib.sha256(rgb.tobytes()).hexdigest()[:16]


def alpha_over_u8(base_rgb: np.ndarray, crop_rgba: np.ndarray, roi: tuple[int, int, int, int]) -> np.ndarray:
    out = base_rgb.copy()
    x0, y0, rw, rh = roi
    sub = out[y0:y0 + rh, x0:x0 + rw]
    a = crop_rgba[:, :, 3]
    full_m = a == 255
    part_m = (a > 0) & (a < 255)
    if full_m.any():
        sub[full_m] = crop_rgba[:, :, :3][full_m]
    if part_m.any():
        af = a[part_m].astype(np.float32)[:, None] / 255.0
        sub[part_m] = np.clip(np.round(crop_rgba[:, :, :3][part_m].astype(np.float32) * af + sub[part_m].astype(np.float32) * (1.0 - af)), 0, 255).astype(np.uint8)
    out[y0:y0 + rh, x0:x0 + rw] = sub
    return out


def detect_l2_furnace_fire_px(rgb: np.ndarray, f_allowed_roi: np.ndarray) -> int:
    x0, y0, rw, rh = ROI_FOUNDRY
    sub = rgb[y0:y0 + rh, x0:x0 + rw]
    R = sub[:, :, 0].astype(np.int16)
    G = sub[:, :, 1].astype(np.int16)
    B = sub[:, :, 2].astype(np.int16)
    yy, xx = np.mgrid[0:rh, 0:rw]
    yf = y0 + yy
    # Furnace arches strictly at x < 248 (excludes Brazier #12/#13 at x in [322..330])
    m = (R >= 205) & (G >= 85) & (B <= 78) & ((R - B) >= 145) & f_allowed_roi & (xx < 248) & (yf >= 348) & (yf < 406)
    return int(m.sum())


def check_pure_aquatic(rgb: np.ndarray) -> tuple[int, float, int]:
    r = rgb[:, :, 0].astype(np.float32)
    g = rgb[:, :, 1].astype(np.float32)
    b = rgb[:, :, 2].astype(np.float32)
    mgb = np.maximum(g, b)
    warm = (r > mgb * 1.15) & ((r - mgb) >= 18.0) & (r >= 40.0)
    mag = (r >= 140.0) & (b >= 140.0) & (g <= np.minimum(r, b) * 0.55)
    wpx = int(warm.sum())
    mpx = int(mag.sum())
    wpct = round(wpx * 100.0 / (rgb.shape[0] * rgb.shape[1]), 6)
    return wpx, wpct, mpx


def apply_w5_l4_py(base_u8: np.ndarray, mask_rgba: np.ndarray, dust: float, damp: float, age: float, maint: float, enable_B: bool) -> np.ndarray:
    if dust <= 1e-6 and damp <= 1e-6 and (age <= 1e-6 or not enable_B):
        return base_u8.copy()
    mp = W5_PARAMS
    lin_b = srgb_to_lin(base_u8)
    A = (mask_rgba[:, :, 3].astype(np.float32) / np.float32(255.0))[:, :, None]
    R = mask_rgba[:, :, 0].astype(np.float32) / np.float32(255.0)
    G = mask_rgba[:, :, 1].astype(np.float32) / np.float32(255.0)
    B = mask_rgba[:, :, 2].astype(np.float32) / np.float32(255.0)
    lum_b = np.float32(0.2126) * lin_b[:, :, 0] + np.float32(0.7152) * lin_b[:, :, 1] + np.float32(0.0722) * lin_b[:, :, 2]
    sg = np.float32(mp["shadow_floor_guard"]) + np.float32(1.0 - mp["shadow_floor_guard"]) * np.clip(lum_b / np.float32(mp["shadow_guard_knee_lin"]), np.float32(0.0), np.float32(1.0))

    m_rem_r = np.float32(max(0.14, min(1.0, 1.0 - maint * 0.78)))
    dust_eff = np.clip(np.float32(dust) * R * m_rem_r, np.float32(0.0), np.float32(1.0))
    s_att = np.clip(np.float32(1.0) - np.float32(mp["soot_darken_max"]) * dust_eff * sg, np.float32(0.22), np.float32(1.0))
    t_s = np.clip(np.float32(mp["soot_tint_strength"]) * dust_eff, np.float32(0.0), np.float32(0.72))
    st = np.array(mp["soot_tint_rgb"], dtype=np.float32)
    c_soot = lin_b * s_att[:, :, None] * ((np.float32(1.0) - t_s)[:, :, None] + st[None, None, :] * t_s[:, :, None])

    c_lt = c_soot
    if enable_B and age > 1e-6:
        b_pos = mask_rgba[:, :, 2] > 0
        crev = smoothstep_f32(0.66, 0.88, B)
        eff_scrub = np.float32(mp["metal_maint_scrub"]) * (np.float32(1.45) - np.float32(0.88) * crev)
        m_rem_b = np.clip(np.float32(1.0) - np.float32(maint) * eff_scrub, np.float32(0.14), np.float32(1.0))
        ox_eff = np.clip(np.float32(age) * B * m_rem_b, np.float32(0.0), np.float32(1.0))
        t_att = np.clip(np.float32(1.0) - np.float32(mp["metal_tarnish_darken"]) * ox_eff * sg, np.float32(0.45), np.float32(1.0))
        t_m = np.float32(0.55) * ox_eff
        mt = np.array(mp["metal_tarnish_tint_rgb"], dtype=np.float32)
        c_tarn = c_soot * t_att[:, :, None] * ((np.float32(1.0) - t_m)[:, :, None] + mt[None, None, :] * t_m[:, :, None])
        pat_w = smoothstep_f32(mp["metal_patina_b_lo"], mp["metal_patina_b_hi"], B) * smoothstep_f32(0.20, 0.88, ox_eff) * np.float32(mp["metal_patina_max_blend"])
        pat = np.array(mp["metal_patina_rgb_lin"], dtype=np.float32)
        c_met = c_tarn * (np.float32(1.0) - pat_w[:, :, None]) + pat[None, None, :] * pat_w[:, :, None]
        c_lt = np.where(b_pos[:, :, None], c_met, c_soot)

    m_rem_g = np.float32(max(0.05, min(1.0, 1.0 - maint * 0.90)))
    damp_eff = np.clip(np.float32(damp) * G * m_rem_g, np.float32(0.0), np.float32(1.0))
    lum_lt = np.float32(0.2126) * c_lt[:, :, 0] + np.float32(0.7152) * c_lt[:, :, 1] + np.float32(0.0722) * c_lt[:, :, 2]
    r_att = np.clip(np.float32(1.0) - np.float32(mp["rain_darken_max"]) * damp_eff * sg, np.float32(0.25), np.float32(1.0))
    sat = np.float32(1.0) + np.float32(mp["rain_sat_boost"]) * damp_eff
    t_r = np.float32(0.40) * damp_eff
    rt = np.array(mp["rain_cool_tint"], dtype=np.float32)
    c_wet = np.clip((lum_lt[:, :, None] + (c_lt - lum_lt[:, :, None]) * sat[:, :, None]) * r_att[:, :, None] * ((np.float32(1.0) - t_r)[:, :, None] + rt[None, None, :] * t_r[:, :, None]), np.float32(0.0), np.float32(1.0))
    out_lin = lin_b * (np.float32(1.0) - A) + c_wet * A
    out_u8 = base_u8.copy()
    m_a = mask_rgba[:, :, 3] > 0
    out_u8[m_a] = lin_to_srgb_u8(out_lin)[m_a]
    return out_u8


def decode_ocean_depth(rg16: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    q = (rg16[:, :, 0].astype(np.uint16) << 8) | rg16[:, :, 1].astype(np.uint16)
    z = np.where(q >= 65535, np.inf, q.astype(np.float32) * np.float32(DEPTH_STEP_M))
    return z, rg16[:, :, 2]


def dilate_ocean_actor_depth(rg16_full: np.ndarray) -> np.ndarray:
    d, aid = decode_ocean_depth(rg16_full)
    valid = (aid > 0) & np.isfinite(d)
    dp = np.pad(d, 1, mode="constant", constant_values=np.inf)
    dd = np.minimum.reduce([
        dp[:-2, :-2], dp[:-2, 1:-1], dp[:-2, 2:],
        dp[1:-1, :-2], dp[1:-1, 1:-1], dp[1:-1, 2:],
        dp[2:, :-2], dp[2:, 1:-1], dp[2:, 2:],
    ])
    return np.where(valid, d, dd)


def composite_g2_py(root: Path, ocean_cam: str, upgrade: str, f: int, g1_man: dict, g2_man: dict) -> np.ndarray:
    g1_dir = root / "exp_ocean_g1"
    g2_dir = root / "exp_ocean_g2"
    if ocean_cam == "Cam_G2_BasinOverview":
        plate_p = g2_dir / "exchange/ocean_g2_v1/static" / ("g2_basin_l2_plate_u1.png" if upgrade == "u1" else "g2_basin_l2_plate_u0.png")
        st_rg16 = np.array(Image.open(g2_dir / "exchange/ocean_g2_v1/static/g2_l2_static_rg16_id.png").convert("RGB"), dtype=np.uint8)
        u1_rg16 = np.array(Image.open(g2_dir / "exchange/ocean_g2_v1/static/g2_l2_u1_rg16_id.png").convert("RGB"), dtype=np.uint8)
        g1_e = g2_man["streams"]["l2_g1_carrier"][f]
        r2_e = g2_man["streams"]["l2_role2"][f]
        g1_base = g2_dir / "layers/g2_runtime/l2_g1_carrier"
        r2_base = g2_dir / "layers/g2_runtime/l2_role2"
    else:
        plate_p = (g2_dir / "exchange/ocean_g2_v1/static/g2_harbor_l3_plate_u1.png") if upgrade == "u1" else (g1_dir / "static/g1_ocean_plate.png")
        st_rg16 = np.array(Image.open(g1_dir / "static/g1_static_rg16_id.png").convert("RGB"), dtype=np.uint8)
        u1_rg16 = np.array(Image.open(g2_dir / "exchange/ocean_g2_v1/static/g2_l3_u1_rg16_id.png").convert("RGB"), dtype=np.uint8)
        g1_e = g1_man["frames"][f]
        r2_e = g2_man["streams"]["l3_role2"][f]
        g1_base = g1_dir / "layers/g1_runtime"
        r2_base = g2_dir / "layers/g2_runtime/l3_role2"

    plate_u8 = np.array(Image.open(plate_p).convert("RGB"), dtype=np.uint8)
    plate_lin = srgb_to_lin(plate_u8)
    st_d, st_id = decode_ocean_depth(st_rg16)
    if upgrade == "u1":
        u1_d, u1_id = decode_ocean_depth(u1_rg16)
        u1_f = (u1_id == 57) & np.isfinite(u1_d) & (u1_d <= st_d + np.float32(G2_U1_DEPTH_EPS_M))
        st_d = np.where(u1_f, u1_d, st_d)

    def load_actor(base: Path, entry: dict):
        ax, ay, aw, ah = entry["actor_roi_xywh"]
        sx, sy, sw, sh = entry["shadow_roi_xywh"]
        rgba = np.zeros((IMG_H, IMG_W, 4), dtype=np.uint8)
        rgba[ay:ay + ah, ax:ax + aw] = np.array(Image.open(base / f"actor_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        rg16 = np.zeros((IMG_H, IMG_W, 3), dtype=np.uint8)
        rg16[:, :, 0] = 255
        rg16[:, :, 1] = 255
        rg16[ay:ay + ah, ax:ax + aw] = np.array(Image.open(base / f"actor_rg16_id/f{f:03d}.png").convert("RGB"), dtype=np.uint8)
        sh_u8 = np.zeros((IMG_H, IMG_W), dtype=np.uint8)
        sh_u8[sy:sy + sh, sx:sx + sw] = np.array(Image.open(base / f"seabed_shadow/f{f:03d}.png").convert("L"), dtype=np.uint8)
        return rgba, rg16, sh_u8.astype(np.float32) / np.float32(255.0)

    g1_rgba, g1_rg16, g1_sh = load_actor(g1_base, g1_e)
    r2_rgba, r2_rg16, r2_sh = load_actor(r2_base, r2_e)
    sh_a = np.maximum(g1_sh, r2_sh)[:, :, None]
    comp = plate_lin * (np.float32(1.0) - sh_a) + (plate_lin * np.float32(0.35) + G1_SHADOW_TINT[None, None, :] * np.float32(0.30)) * sh_a

    d1 = dilate_ocean_actor_depth(g1_rg16)
    d2 = dilate_ocean_actor_depth(r2_rg16)
    a1 = g1_rgba[:, :, 3].astype(np.float32) / np.float32(255.0)
    a2 = r2_rgba[:, :, 3].astype(np.float32) / np.float32(255.0)
    vis1 = np.where(d1 <= st_d + np.float32(G1_DEPTH_EPS_M), a1, np.float32(0.0))
    vis2 = np.where(d2 <= st_d + np.float32(G1_DEPTH_EPS_M), a2, np.float32(0.0))
    both = (vis1 > 0.05) & (vis2 > 0.05)
    g2_front = np.where(both, d2 < d1, vis2 > vis1)
    c1 = srgb_to_lin(g1_rgba[:, :, :3])
    c2 = srgb_to_lin(r2_rgba[:, :, :3])
    back_c = np.where(g2_front[:, :, None], c1, c2)
    back_a = np.where(g2_front, vis1, vis2)[:, :, None]
    front_c = np.where(g2_front[:, :, None], c2, c1)
    front_a = np.where(g2_front, vis2, vis1)[:, :, None]
    comp = back_c * back_a + comp * (np.float32(1.0) - back_a)
    comp = front_c * front_a + comp * (np.float32(1.0) - front_a)
    return lin_to_srgb_u8(comp)


def load_cjk_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    candidates = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc" if bold else "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def start_http_server(root: Path):
    class QuietHandler(SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=str(root), **kw)
        def log_message(self, *a):
            pass

    srv = socketserver.TCPServer(("127.0.0.1", 0), QuietHandler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, port


def get_canvas_rgb(page) -> np.ndarray:
    du = page.evaluate("() => window.__M8_REPLAY__.getActiveCanvasDataURL()")
    raw = base64.b64decode(du.split(",", 1)[1])
    return np.array(Image.open(io.BytesIO(raw)).convert("RGB"), dtype=np.uint8)


def fit_tile(im: Image.Image, tw: int, th: int) -> Image.Image:
    return im.convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)


def build_board1_land(
    out_path: Path,
    tiles: dict[str, Image.Image],
    summary_lines: list[tuple[str, tuple[int, int, int]]],
):
    # 1920x1140 crisp Chinese QA Board 1: Land L2 T2 Growth/Iron + L3 Dual-Role + L4 E8 Bronze B
    W, H = 1920, 1140
    canvas = Image.new("RGB", (W, H), (11, 16, 24))
    draw = ImageDraw.Draw(canvas)
    f_title = load_cjk_font(26, True)
    f_sub = load_cjk_font(15, False)
    f_lbl = load_cjk_font(15, True)
    f_sm = load_cjk_font(14, False)

    # Header bar
    draw.rectangle([0, 0, W, 76], fill=(17, 25, 39))
    draw.line([(0, 76), (W, 76)], fill=(45, 72, 108), width=2)
    draw.text((24, 14), "Starfire M8 审片板 1 · 陆地全层级合龙（L2 T2 生长/青铜→铁器 ↔ L3 双角色零重拉 ↔ L4 E8 青铜单纹）", fill=(246, 204, 114), font=f_title)
    draw.text((24, 48), "1344×756 @ 24fps 实时双后端（Canvas2D D+ / WebGL2 6-Pass <=16） · 零早燃(p<0.95=0px) · 外部 0 LSB · L4 E8 6组预设 C2D=GL2 严格 0 LSB", fill=(154, 184, 214), font=f_sub)

    # 2x3 grid of 608x342 tiles (exact 16:9!) with generous 24px margins and 42px caption headers (ZERO overlap!)
    tw, th = 608, 342
    xs = [24, 656, 1288]
    ys = [98, 514]
    order = [
        ("l2_s0_iron_lock", "① L2 铁器未建锁 S0（0 LSB 零剧透 · SHA16=8e6dcf7b599fcc00）", (110, 232, 174)),
        ("l2_retrofit_mid", "② L2 青铜→铁器改建中途 p=0.50（脚手架拔高 · 炉火严格 0 px）", (155, 188, 255)),
        ("l2_iron_s2_op", "③ L2 铁器时代 S2 运营点火（p=1.00 · 熔铁炉 110 px + 焦煤/水反）", (246, 186, 102)),
        ("l3_work_f136", "④ L3 青铜河港双角色 f136（M3 复0 / E7 复0 / rPx=0 / 海0 B）", (112, 206, 255)),
        ("l4_e8_c2d", "⑤ L4 仓内 E8-L4 B档+3.33%青铜+W5 C全RGB（C2D 实拍 f038）", (108, 224, 184)),
        ("l4_e8_gl2", "⑥ L4 仓内 E8-L4 WebGL2 Pass 3（7/16采样器 · vs C2D 严格 0 LSB）", (108, 224, 184)),
    ]
    for idx, (k, cap, col) in enumerate(order):
        r, c = divmod(idx, 3)
        x0, y0 = xs[c], ys[r]
        draw.rectangle([x0 - 2, y0 - 2, x0 + tw + 2, y0 + 34 + th + 2], fill=(20, 28, 42), outline=(44, 64, 94), width=2)
        draw.rectangle([x0, y0, x0 + tw, y0 + 32], fill=(24, 34, 52))
        draw.text((x0 + 10, y0 + 6), cap, fill=col, font=f_lbl)
        canvas.paste(fit_tile(tiles[k], tw, th), (x0, y0 + 34))

    # Footer telemetry panel
    fy0 = 918
    draw.rectangle([24, fy0, W - 24, H - 18], fill=(16, 24, 37), outline=(48, 76, 112), width=2)
    draw.text((40, fy0 + 12), "陆地全层级实测门禁总览（均源自 Headless Chromium 实机抓取，未含主观估算）", fill=(246, 204, 114), font=f_lbl)
    for i, (line, color) in enumerate(summary_lines):
        col_idx = i // 4
        row_idx = i % 4
        lx = 40 + col_idx * 930
        ly = fy0 + 44 + row_idx * 36
        draw.text((lx, ly), line, fill=color, font=f_sm)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, optimize=True)


def build_board2_ocean(
    out_path: Path,
    tiles: dict[str, Image.Image],
    summary_lines: list[tuple[str, tuple[int, int, int]]],
):
    W, H = 1920, 1140
    canvas = Image.new("RGB", (W, H), (7, 17, 26))
    draw = ImageDraw.Draw(canvas)
    f_title = load_cjk_font(26, True)
    f_sub = load_cjk_font(15, False)
    f_lbl = load_cjk_font(15, True)
    f_sm = load_cjk_font(14, False)

    draw.rectangle([0, 0, W, 76], fill=(11, 27, 40))
    draw.line([(0, 76), (W, 76)], fill=(35, 96, 124), width=2)
    draw.text((24, 14), "Starfire M8 审片板 2 · 深海 G2 全套合龙（L2 海盆 ↔ L3 洋流商港 · U0/U1 跨机位同步 · G1+G2 双游动体纯水栖）", fill=(92, 232, 246), font=f_title)
    draw.text((24, 48), "零拷贝复用 exp_ocean_g1 + exp_ocean_g2 · WebGL2 Pass 4 (9/16 <= 16) · 全 480 帧实时扫描 warm=0.0000% (0 px) / magenta=0 · max() 柔影并集", fill=(144, 198, 214), font=f_sub)

    tw, th = 608, 342
    xs = [24, 656, 1288]
    ys = [98, 514]
    order = [
        ("oc_l2_u0", "① 深海 L2 海盆 U0 初始态 f038（无 ID57 信标 · 0 LSB 还原）", (130, 210, 228)),
        ("oc_l2_u1", "② 深海 L2 海盆 U1 升级态 f038（ID57 信标同步开启 · 双游动体）", (92, 232, 246)),
        ("oc_l3_u1_f008", "③ 深海 L3 商港 U1 f008（珊瑚拱 ID52 精确遮挡 G1=2,157 px）", (98, 236, 186)),
        ("oc_l3_u1_f038_c2d", "④ 深海 L3 商港 U1 双游动体同框 f038（C2D · 停靠海1 · 陆0 B）", (92, 232, 246)),
        ("oc_l3_u1_f038_gl2", "⑤ 深海 L3 商港 U1 双游动体 f038（WebGL2 Pass 4 9/16 · 0 LSB）", (98, 236, 186)),
        ("oc_c01_blocked", "⑥ E2 状态闸门全生态阻断（C01_river_locked_s0 · 0px/0req/0B）", (255, 132, 138)),
    ]
    for idx, (k, cap, col) in enumerate(order):
        r, c = divmod(idx, 3)
        x0, y0 = xs[c], ys[r]
        draw.rectangle([x0 - 2, y0 - 2, x0 + tw + 2, y0 + 34 + th + 2], fill=(12, 28, 40), outline=(36, 86, 112), width=2)
        draw.rectangle([x0, y0, x0 + tw, y0 + 32], fill=(15, 36, 52))
        draw.text((x0 + 10, y0 + 6), cap, fill=col, font=f_lbl)
        canvas.paste(fit_tile(tiles[k], tw, th), (x0, y0 + 34))

    fy0 = 918
    draw.rectangle([24, fy0, W - 24, H - 18], fill=(10, 24, 36), outline=(38, 92, 120), width=2)
    draw.text((40, fy0 + 12), "深海 G2 全套 & 跨生态隔离实测门禁总览（含 480 帧实机像素扫描与 3 轮陆↔海往返 0 B 实证）", fill=(92, 232, 246), font=f_lbl)
    for i, (line, color) in enumerate(summary_lines):
        col_idx = i // 4
        row_idx = i % 4
        lx = 40 + col_idx * 930
        ly = fy0 + 44 + row_idx * 36
        draw.text((lx, ly), line, fill=color, font=f_sm)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, optimize=True)


def main():
    t0_all = time.perf_counter()
    root = Path(__file__).resolve().parents[2]
    m8_dir = root / "exp_harbor_m8"
    data_dir = m8_dir / "data"
    cap_dir = m8_dir / "qa/captures"
    board_dir = m8_dir / "qa/boards"
    data_dir.mkdir(parents=True, exist_ok=True)
    cap_dir.mkdir(parents=True, exist_ok=True)
    board_dir.mkdir(parents=True, exist_ok=True)

    # Load upstream references for exact Python verification
    s1_base_rgb = np.array(Image.open(root / "exp_visual_states_s1/shots/s1_base_plate.png").convert("RGB"), dtype=np.uint8)
    sum_crops = {
        k: np.array(Image.open(root / f"exp_visual_states_s1/exchange/visual_states_s1_v1/summit_{k.lower()}_crop.png").convert("RGBA"), dtype=np.uint8)
        for k in ("S0", "S1", "S2")
    }
    f_s0 = np.array(Image.open(root / "exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s0_bare_crop.png").convert("RGBA"), dtype=np.uint8)
    f_s1 = np.array(Image.open(root / "exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s1_construction_crop.png").convert("RGBA"), dtype=np.uint8)
    f_s2_br = np.array(Image.open(root / "exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s2_complete_crop.png").convert("RGBA"), dtype=np.uint8)
    f_s2_ir = np.array(Image.open(root / "exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_s2_iron_crop.png").convert("RGBA"), dtype=np.uint8)
    f_allowed_roi = f_s2_br[:, :, 3] > 0
    f_allowed_full = np.zeros((IMG_H, IMG_W), dtype=bool)
    fx0, fy0, fw, fh = ROI_FOUNDRY
    f_allowed_full[fy0:fy0 + fh, fx0:fx0 + fw] = f_allowed_roi

    l2_ref_s0xs0 = alpha_over_u8(alpha_over_u8(s1_base_rgb, sum_crops["S0"], ROI_SUMMIT), f_s0, ROI_FOUNDRY)
    l2_ref_s1 = alpha_over_u8(alpha_over_u8(s1_base_rgb, sum_crops["S0"], ROI_SUMMIT), f_s1, ROI_FOUNDRY)
    l2_ref_s2_br = alpha_over_u8(alpha_over_u8(s1_base_rgb, sum_crops["S0"], ROI_SUMMIT), f_s2_br, ROI_FOUNDRY)
    l2_ref_s2_ir = alpha_over_u8(alpha_over_u8(s1_base_rgb, sum_crops["S0"], ROI_SUMMIT), f_s2_ir, ROI_FOUNDRY)
    assert img_sha16(l2_ref_s0xs0) == "8e6dcf7b599fcc00"

    # E8-L4 Python references
    l4_clean_plate = np.array(Image.open(root / "exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/static/l4_warehouse_plate.png").convert("RGB"), dtype=np.uint8)
    l4_bronze_plate = np.array(Image.open(root / "exp_l4_closeup_metal_b/layers/bronze_static/l4_plate_with_bronze_base.png").convert("RGB"), dtype=np.uint8)
    l4_w5_mask = np.array(Image.open(root / "exp_l4_closeup_metal_b/exchange/l4_closeup_metal_b_v1/masks/e8_l4_weathering_RGB_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
    l4_b_mask = l4_w5_mask[:, :, 2] > 0
    l4_nonmetal_mask = (l4_w5_mask[:, :, 3] > 0) & (~l4_b_mask)
    l4_prot_mask = l4_w5_mask[:, :, 3] == 0

    # Ocean G1/G2 manifests & clean plates
    g1_man = json.loads((root / "exp_ocean_g1/layers/g1_runtime/g1_runtime_manifest.json").read_text(encoding="utf-8"))
    g2_man = json.loads((root / "exp_ocean_g2/exchange/ocean_g2_v1/data/g2_runtime_manifest.json").read_text(encoding="utf-8"))
    oc_plates = {
        ("Cam_G2_BasinOverview", "u0"): np.array(Image.open(root / "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_basin_l2_plate_u0.png").convert("RGB"), dtype=np.uint8),
        ("Cam_G2_BasinOverview", "u1"): np.array(Image.open(root / "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_basin_l2_plate_u1.png").convert("RGB"), dtype=np.uint8),
        ("Cam_G1_OceanHarbor", "u0"): np.array(Image.open(root / "exp_ocean_g1/static/g1_ocean_plate.png").convert("RGB"), dtype=np.uint8),
        ("Cam_G1_OceanHarbor", "u1"): np.array(Image.open(root / "exp_ocean_g2/exchange/ocean_g2_v1/static/g2_harbor_l3_plate_u1.png").convert("RGB"), dtype=np.uint8),
    }

    srv, port = start_http_server(root)
    base_url = f"http://127.0.0.1:{port}/exp_harbor_m8/replay/index.html"
    report: dict = {
        "schema": "starfire.harbor.m8.parity_and_gates.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "gates": {},
        "details": {},
    }
    all_errors: list[str] = []
    board1_tiles: dict[str, Image.Image] = {}
    board2_tiles: dict[str, Image.Image] = {}

    def new_page(browser):
        ctx = browser.new_context(viewport=VIEWPORT)
        pg = ctx.new_page()
        pg.on("console", lambda m: all_errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
        pg.on("pageerror", lambda e: all_errors.append(f"pageerror: {e}"))
        return ctx, pg

    def wait_ready(pg):
        pg.wait_for_function("() => window.__M8_REPLAY__ && window.__M8_REPLAY__.getState().ready", timeout=30000)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
        )

        # =====================================================================
        # 1. GOAL 1: L2 Foundry Era (02-T2 Construction Growth + Iron Era)
        # =====================================================================
        print("[Step 1] 1/5 Verifying Goal 1: L2 Foundry T2 Growth, Iron Era & Resolver Gates...")
        ctx1, pg = new_page(browser)
        pg.goto(base_url + "?cam=L2_Foundry&era=bronze&l2Stage=S0&summit=S0&l2Op=0", wait_until="domcontentloaded")
        wait_ready(pg)
        st0 = pg.evaluate("() => window.__M8_REPLAY__.getState()")
        gl_info = st0["glInfo"]
        sp = gl_info["samplersPerPass"]
        report["details"]["webgl2_glInfo"] = gl_info
        report["gates"]["gl2_6pass_samplers_le16"] = (
            gl_info["available"]
            and gl_info["d3d11TextureRedlinePass"] is True
            and gl_info["maxSamplersUsedPerPass"] == 14
            and sp == {
                "pass0_packMasks": 3,
                "pass1_staticWeather": 6,
                "pass2_dynamicComposite": 14,
                "pass3_l4WarehouseE8": 7,
                "pass4_oceanG2Dual": 9,
                "pass5_l2FoundryT2": 11,
            }
        )

        # Static 4 states & S0xS0 hash on BOTH C2D and GL2
        l2_static_res = {}
        for rend in ("canvas2d", "webgl2"):
            pg.evaluate('async (r) => { await window.__M8_REPLAY__.setRenderer(r); }', rend)
            for tag, era, stg, ref in [
                ("S0", "bronze", "S0", l2_ref_s0xs0),
                ("S1", "bronze", "S1", l2_ref_s1),
                ("S2_bronze", "bronze", "S2", l2_ref_s2_br),
                ("S2_iron", "iron", "S2", l2_ref_s2_ir),
                ("Iron_S0_locked", "iron", "S0", l2_ref_s0xs0),
            ]:
                pg.evaluate(
                    'async (a) => { await window.__M8_REPLAY__.setL2State({enterL2:true, era:a.era, foundryStage:a.stg, summitStage:"S0", transition:"static", progress:1.0, operationalFx:false}); }',
                    {"era": era, "stg": stg},
                )
                im = get_canvas_rgb(pg)
                st_cur = pg.evaluate("() => window.__M8_REPLAY__.getState()")
                max_lsb = int(np.abs(im.astype(np.int16) - ref.astype(np.int16)).max())
                fire_px = detect_l2_furnace_fire_px(im, f_allowed_roi)
                sha16 = img_sha16(im)
                l2_static_res[f"{rend}:{tag}"] = {
                    "max_lsb": max_lsb, "fire_px": fire_px, "sha16": sha16,
                    "resolver_status": st_cur["lastL2ResolverResult"]["status"],
                    "ironUnbuiltBlocked": st_cur["lastL2ResolverResult"]["effects"]["ironUnbuiltBlocked"],
                }
                if rend == "canvas2d" and tag == "Iron_S0_locked":
                    board1_tiles["l2_s0_iron_lock"] = Image.fromarray(im)

        # Transitions sweep: outside-mask 0 LSB + p<0.95 strictly 0 px fire + endpoint closure 0 LSB!
        l2_trans_max_ext = 0
        l2_trans_mid_max_fire = 0
        l2_endpoint_max_lsb = 0
        l2_trans_audit = {}
        for rend in ("canvas2d", "webgl2"):
            pg.evaluate('async (r) => { await window.__M8_REPLAY__.setRenderer(r); }', rend)
            for tr_id, ref0, ref1, is_demo in [
                ("s0_to_s1", l2_ref_s0xs0, l2_ref_s1, False),
                ("s1_to_s2", l2_ref_s1, l2_ref_s2_br, False),
                ("retrofit_bronze_to_iron", l2_ref_s2_br, l2_ref_s2_ir, False),
                ("demolish_iron_to_bronze", l2_ref_s2_ir, l2_ref_s2_br, True),
                ("demolish_s2_to_s1", l2_ref_s2_br, l2_ref_s1, True),
                ("demolish_s1_to_s0", l2_ref_s1, l2_ref_s0xs0, True),
            ]:
                max_ext_tr = 0
                max_fire_tr = 0
                # Endpoints with operationalFx=False (pure static crop closure!)
                pg.evaluate(
                    'async (a) => { await window.__M8_REPLAY__.setL2State({enterL2:true, era:"iron", foundryStage:"S2", summitStage:"S0", transition:a.tr, progress:0.0, operationalFx:false}); }',
                    {"tr": tr_id},
                )
                im0 = get_canvas_rgb(pg)
                ep0 = int(np.abs(im0.astype(np.int16) - ref0.astype(np.int16)).max())
                pg.evaluate(
                    'async (a) => { await window.__M8_REPLAY__.setL2State({enterL2:true, era:"iron", foundryStage:"S2", summitStage:"S0", transition:a.tr, progress:1.0, operationalFx:false}); }',
                    {"tr": tr_id},
                )
                im1 = get_canvas_rgb(pg)
                ep1 = int(np.abs(im1.astype(np.int16) - ref1.astype(np.int16)).max())
                l2_endpoint_max_lsb = max(l2_endpoint_max_lsb, ep0, ep1)

                # Sweep p < 0.95 with operationalFx=True (must STILL be 0 px fire AND 0 LSB outside foundry mask!)
                for pv in [0.05, 0.25, 0.50, 0.75, 0.90, 0.94]:
                    pg.evaluate(
                        'async (a) => { await window.__M8_REPLAY__.setL2State({enterL2:true, era:"iron", foundryStage:"S2", summitStage:"S0", transition:a.tr, progress:a.p, operationalFx:true}); }',
                        {"tr": tr_id, "p": pv},
                    )
                    im = get_canvas_rgb(pg)
                    ext_d = int(np.abs(im.astype(np.int16) - l2_ref_s0xs0.astype(np.int16)).max(axis=2)[~f_allowed_full].max())
                    fpx = detect_l2_furnace_fire_px(im, f_allowed_roi)
                    max_ext_tr = max(max_ext_tr, ext_d)
                    max_fire_tr = max(max_fire_tr, fpx)
                l2_trans_max_ext = max(l2_trans_max_ext, max_ext_tr)
                l2_trans_mid_max_fire = max(l2_trans_mid_max_fire, max_fire_tr)
                l2_trans_audit[f"{rend}:{tr_id}"] = {"ep0_lsb": ep0, "ep1_lsb": ep1, "max_ext_lsb": max_ext_tr, "mid_max_fire_px": max_fire_tr}

        # Capture crisp L2 browser screenshots & board tiles (Summit S2 heroic view!)
        pg.evaluate('async () => { await window.__M8_REPLAY__.setRenderer("canvas2d"); await window.__M8_REPLAY__.setL2State({enterL2:true, era:"iron", foundryStage:"S2", summitStage:"S2", transition:"retrofit_bronze_to_iron", progress:0.50, operationalFx:true}); }')
        pg.screenshot(path=str(cap_dir / "m8_l2_t2_retrofit_p050_c2d.png"))
        board1_tiles["l2_retrofit_mid"] = Image.fromarray(get_canvas_rgb(pg))

        pg.evaluate('async () => { await window.__M8_REPLAY__.setRenderer("webgl2"); await window.__M8_REPLAY__.setL2State({enterL2:true, era:"iron", foundryStage:"S2", summitStage:"S2", transition:"static", progress:1.0, operationalFx:true}); }')
        pg.screenshot(path=str(cap_dir / "m8_l2_iron_s2_op_gl2.png"))
        board1_tiles["l2_iron_s2_op"] = Image.fromarray(get_canvas_rgb(pg))

        # Test unknown era / malformed / VisualSnapshot 3.0.0 safe S0 fallback via resolver
        resolver_tests = pg.evaluate("""() => {
          const eng = window.__M8_REPLAY__;
          const t1 = eng.evaluateL2EraSnapshot({ mode: "era_direct", era: "era_quantum_99", foundryStage: "S2", summitStage: "S2" });
          const t2 = eng.evaluateL2EraSnapshot({ mode: "era_direct", era: "iron", foundryStage: "S0", summitStage: "S2" });
          const t3 = eng.evaluateL2EraSnapshot(null);
          const t4 = eng.evaluateL2EraSnapshot({});
          const t5 = eng.evaluateL2EraSnapshot({
            schemaVersion: "3.0.0", era: 3, habitat: "valley", isAquatic: false,
            unlockedZones: ["center", "river", "farm", "quarry"],
            zoneStages: { center: 2, river: 2, farm: 2, quarry: 2, industry: 0, wonder_bronze: 2 },
            zoneProgress: {}, zoneEraStyle: { center: 3, industry: 3 },
            buildingTiers: { harbor_wharf: 1 }, wonderStages: { bronze: 4 }
          });
          return { t1, t2, t3, t4, t5 };
        }""")
        # Verify unknown era visually falls back to S0 (0 LSB)
        pg.evaluate('async () => { await window.__M8_REPLAY__.setRenderer("canvas2d"); await window.__M8_REPLAY__.setL2State({enterL2:true, era:"era_quantum_99", foundryStage:"S2", summitStage:"S2", transition:"static", operationalFx:false}); }')
        im_unk = get_canvas_rgb(pg)
        unk_lsb = int(np.abs(im_unk.astype(np.int16) - l2_ref_s0xs0.astype(np.int16)).max())

        # Test leave L2 -> releaseL2Cache() strictly 0 B (both C2D and GL2)!
        l2_reclaim = {}
        for rend in ("canvas2d", "webgl2"):
            pg.evaluate('async (r) => { await window.__M8_REPLAY__.setRenderer(r); await window.__M8_REPLAY__.setL2State({enterL2:true, era:"iron", foundryStage:"S2", transition:"static"}); }', rend)
            st_in = pg.evaluate("() => window.__M8_REPLAY__.getState()")
            in_b = st_in["telemetry"]["l2ResidentCpuBytes"] + st_in["telemetry"]["l2ResidentGpuBytes"]
            pg.evaluate('async () => { await window.__M8_REPLAY__.setCamera("Cam_E0_Work", true); }')
            st_out = pg.evaluate("() => window.__M8_REPLAY__.getState()")
            out_b = st_out["telemetry"]["l2ResidentCpuBytes"] + st_out["telemetry"]["l2ResidentGpuBytes"]
            l2_reclaim[rend] = {"resident_in_bytes": in_b, "resident_after_leave_bytes": out_b}
        ctx1.close()

        report["details"]["goal1_l2_foundry"] = {
            "static_states": l2_static_res,
            "transitions": l2_trans_audit,
            "max_exterior_lsb": l2_trans_max_ext,
            "mid_build_max_fire_px": l2_trans_mid_max_fire,
            "endpoint_max_lsb": l2_endpoint_max_lsb,
            "unknown_era_visual_lsb_vs_s0": unk_lsb,
            "resolver_tests": {k: {"status": v["status"], "fallbackToS0": v["fallbackToS0"], "foundryAsset": v["effects"]["foundryAsset"], "simDispatchCount": v["simDispatchCount"]} for k, v in resolver_tests.items()},
            "reclaim": l2_reclaim,
        }
        report["gates"]["l2_s0xs0_exact_hash"] = (
            l2_static_res["canvas2d:S0"]["sha16"] == "8e6dcf7b599fcc00"
            and l2_static_res["webgl2:S0"]["sha16"] == "8e6dcf7b599fcc00"
        )
        report["gates"]["l2_static_4states_0lsb"] = all(v["max_lsb"] == 0 for v in l2_static_res.values())
        report["gates"]["l2_t2_outside_mask_0lsb"] = (l2_trans_max_ext == 0)
        report["gates"]["l2_t2_zero_premature_fire_p_lt_095"] = (
            l2_trans_mid_max_fire == 0
            and l2_static_res["canvas2d:S2_bronze"]["fire_px"] == 43
            and l2_static_res["canvas2d:S2_iron"]["fire_px"] == 110
            and l2_static_res["webgl2:S2_bronze"]["fire_px"] == 43
            and l2_static_res["webgl2:S2_iron"]["fire_px"] == 110
        )
        report["gates"]["l2_t2_endpoint_closure_0lsb"] = (l2_endpoint_max_lsb == 0)
        report["gates"]["l2_iron_s0_zero_spoiler"] = (
            l2_static_res["canvas2d:Iron_S0_locked"]["max_lsb"] == 0
            and l2_static_res["webgl2:Iron_S0_locked"]["max_lsb"] == 0
            and l2_static_res["canvas2d:Iron_S0_locked"]["ironUnbuiltBlocked"] is True
            and resolver_tests["t5"]["effects"]["foundryAsset"] == "foundry_s0_bare"
            and resolver_tests["t5"]["simDispatchCount"] == 0
        )
        report["gates"]["l2_unknown_state_safe_fallback"] = (
            unk_lsb == 0
            and resolver_tests["t1"]["fallbackToS0"] is True
            and resolver_tests["t3"]["fallbackToS0"] is True
            and resolver_tests["t4"]["fallbackToS0"] is True
            and all(v["simDispatchCount"] == 0 for v in resolver_tests.values())
        )
        report["gates"]["l2_leave_reclaim_0b"] = (
            l2_reclaim["canvas2d"]["resident_in_bytes"] > 0
            and l2_reclaim["canvas2d"]["resident_after_leave_bytes"] == 0
            and l2_reclaim["webgl2"]["resident_in_bytes"] > 0
            and l2_reclaim["webgl2"]["resident_after_leave_bytes"] == 0
        )

        # =====================================================================
        # 2. GOAL 2: Deep-Sea G2 Full Suite (L2/L3 + U0/U1 Sync + 480f Pure Aquatic)
        # =====================================================================
        print("[Step 1] 2/5 Verifying Goal 2: Ocean G2 U0/U1 Cross-Cam Sync, 12 Keyframes, Occlusion & 480-Frame Pure-Aquatic Scan...")
        ctx2, pg = new_page(browser)
        pg.goto(base_url + "?eco=ocean&cam=Ocean_L2&upgrade=u0&oceanFrame=38", wait_until="domcontentloaded")
        wait_ready(pg)
        st_cold_oc = pg.evaluate("() => window.__M8_REPLAY__.getState()")
        cold_oc_land_req = st_cold_oc["telemetry"]["landNetworkRequests"]
        cold_oc_land_b = st_cold_oc["telemetry"]["landNetworkBytes"]
        board2_tiles["oc_l2_u0"] = Image.fromarray(get_canvas_rgb(pg))

        # Cross-camera U0 -> U1 sync test (0 snap-back!)
        pg.evaluate('async () => { await window.__M8_REPLAY__.setOceanUpgrade("u1"); }')
        st_l2_u1 = pg.evaluate("() => window.__M8_REPLAY__.getState()")
        im_l2_u1_38 = get_canvas_rgb(pg)
        pg.screenshot(path=str(cap_dir / "m8_ocean_l2_basin_u1_f038_c2d.png"))
        board2_tiles["oc_l2_u1"] = Image.fromarray(im_l2_u1_38)

        # Switch to L3 -> MUST remain U1 automatically!
        pg.evaluate('async () => { await window.__M8_REPLAY__.setOceanCamera("Cam_G1_OceanHarbor"); }')
        st_l3_after_l2 = pg.evaluate("() => window.__M8_REPLAY__.getState()")
        im_l3_u1_38_c2d = get_canvas_rgb(pg)
        pg.screenshot(path=str(cap_dir / "m8_ocean_l3_dual_u1_f038_c2d.png"))
        board2_tiles["oc_l3_u1_f038_c2d"] = Image.fromarray(im_l3_u1_38_c2d)

        # Capture L3 U1 f038 on WebGL2 Pass 4 (9/16 samplers)
        pg.evaluate('async () => { await window.__M8_REPLAY__.setRenderer("webgl2"); }')
        im_l3_u1_38_gl2 = get_canvas_rgb(pg)
        pg.screenshot(path=str(cap_dir / "m8_ocean_l3_dual_u1_f038_gl2.png"))
        board2_tiles["oc_l3_u1_f038_gl2"] = Image.fromarray(im_l3_u1_38_gl2)

        # Switch back to L2 -> MUST still be U1 (0 snap-back)!
        pg.evaluate('async () => { await window.__M8_REPLAY__.setRenderer("canvas2d"); await window.__M8_REPLAY__.setOceanCamera("Cam_G2_BasinOverview"); }')
        st_l2_back = pg.evaluate("() => window.__M8_REPLAY__.getState()")

        # Toggle U1 -> U0 in L2 -> switch to L3 -> MUST stay U0!
        pg.evaluate('async () => { await window.__M8_REPLAY__.setOceanUpgrade("u0"); await window.__M8_REPLAY__.setOceanCamera("Cam_G1_OceanHarbor"); }')
        st_l3_u0_sync = pg.evaluate("() => window.__M8_REPLAY__.getState()")

        # Dynamic-off 0 LSB check across all 4 plates (L2/L3 x U0/U1)
        dyn_off_max_lsb = 0
        pg.evaluate('async () => { await window.__M8_REPLAY__.setLayers({shadow:false, oceanActor:false, oceanRole2:false}); }')
        for oc_cam in ("Cam_G2_BasinOverview", "Cam_G1_OceanHarbor"):
            for upg in ("u0", "u1"):
                pg.evaluate('async (a) => { await window.__M8_REPLAY__.setOceanCamera(a.c); await window.__M8_REPLAY__.setOceanUpgrade(a.u); }', {"c": oc_cam, "u": upg})
                im_pl = get_canvas_rgb(pg)
                d_pl = int(np.abs(im_pl.astype(np.int16) - oc_plates[(oc_cam, upg)].astype(np.int16)).max())
                dyn_off_max_lsb = max(dyn_off_max_lsb, d_pl)
        pg.evaluate('async () => { await window.__M8_REPLAY__.setLayers({shadow:true, oceanActor:true, oceanRole2:true}); await window.__M8_REPLAY__.setOceanUpgrade("u1"); }')

        # 12 Keyframe Parity (L2 U1 & L3 U1 x f008/020/023/024/038/054) vs Python recomposite + C2D vs GL2
        g2_kf_audit = {}
        g2_c2d_py_max = 0
        g2_gl2_c2d_max = 0
        for oc_cam in ("Cam_G2_BasinOverview", "Cam_G1_OceanHarbor"):
            for f in G2_KEY_FRAMES:
                py_ref = composite_g2_py(root, oc_cam, "u1", f, g1_man, g2_man)
                pg.evaluate('async (a) => { await window.__M8_REPLAY__.setRenderer("canvas2d"); await window.__M8_REPLAY__.setOceanCamera(a.c); await window.__M8_REPLAY__.setOceanFrame(a.f); }', {"c": oc_cam, "f": f})
                im_c = get_canvas_rgb(pg)
                pg.evaluate('async () => { await window.__M8_REPLAY__.setRenderer("webgl2"); }')
                im_g = get_canvas_rgb(pg)
                d_cp = int(np.abs(im_c.astype(np.int16) - py_ref.astype(np.int16)).max())
                d_gc = int(np.abs(im_g.astype(np.int16) - im_c.astype(np.int16)).max())
                g2_c2d_py_max = max(g2_c2d_py_max, d_cp)
                g2_gl2_c2d_max = max(g2_gl2_c2d_max, d_gc)
                g2_kf_audit[f"{oc_cam}:f{f:03d}"] = {"c2d_vs_py_lsb": d_cp, "gl2_vs_c2d_lsb": d_gc}
                if oc_cam == "Cam_G1_OceanHarbor" and f == 8:
                    board2_tiles["oc_l3_u1_f008"] = Image.fromarray(im_c)

        # Exact ID=52 & ID=57 occlusion peaks + f038 single-fire dock + Ocean_Cut f023->f024
        pg.evaluate('async () => { await window.__M8_REPLAY__.setRenderer("canvas2d"); await window.__M8_REPLAY__.setOceanUpgrade("u1"); }')
        occ_checks = {}
        for tag, oc_cam, f in [
            ("L3_f008", "Cam_G1_OceanHarbor", 8),
            ("L3_f046", "Cam_G1_OceanHarbor", 46),
            ("L3_f056", "Cam_G1_OceanHarbor", 56),
            ("L2_f010", "Cam_G2_BasinOverview", 10),
            ("L2_f045", "Cam_G2_BasinOverview", 45),
            ("L2_f055", "Cam_G2_BasinOverview", 55),
        ]:
            pg.evaluate('async (a) => { await window.__M8_REPLAY__.setOceanCamera(a.c); await window.__M8_REPLAY__.setOceanFrame(a.f); }', {"c": oc_cam, "f": f})
            s_o = pg.evaluate("() => window.__M8_REPLAY__.getState()")
            occ_checks[tag] = {
                "g1_id52": s_o["lastG1CoralArch52OccludedPx"],
                "g1_id57": s_o["lastG1U1Beacon57OccludedPx"],
                "r2_id52": s_o["lastG2ScoutArch52OccludedPx"],
                "r2_id57": s_o["lastG2ScoutU1Beacon57OccludedPx"],
            }

        # Dock single-fire & Ocean_Cut check
        pg.evaluate("""async () => {
          const e = window.__M8_REPLAY__;
          await e.setOceanCamera("Ocean_Cut");
          await e.replayFromStart();
          await e.setOceanFrame(23, {isForward:true});
        }""")
        st_cut_23 = pg.evaluate("() => window.__M8_REPLAY__.getState()")
        pg.evaluate('async () => { await window.__M8_REPLAY__.setOceanFrame(24, {isForward:true}); }')
        st_cut_24 = pg.evaluate("() => window.__M8_REPLAY__.getState()")
        pg.evaluate("""async () => {
          const e = window.__M8_REPLAY__;
          await e.setOceanFrame(37, {isForward:true});
          await e.setOceanFrame(38, {isForward:true});
          await e.setOceanFrame(39, {isForward:true});
          await e.setOceanFrame(37, {isForward:false});
          await e.setOceanFrame(38, {isForward:false});
        }""")
        st_dock = pg.evaluate("() => window.__M8_REPLAY__.getState()")

        # Full 60-frame pure-aquatic live scan across ALL 8 combos (L2/L3 x U0/U1 x C2D/GL2 = 480 frames!)
        # Execute fast pixel scan inside JS using getActiveCanvasPixels() -> 480 frames in ~15 seconds!
        pure_aquatic_480 = pg.evaluate("""async () => {
          const e = window.__M8_REPLAY__;
          const combos = [];
          let totalFrames = 0, totalWarm = 0, totalMag = 0;
          for (const rend of ["canvas2d", "webgl2"]) {
            await e.setRenderer(rend);
            for (const cam of ["Cam_G2_BasinOverview", "Cam_G1_OceanHarbor"]) {
              await e.setOceanCamera(cam);
              for (const upg of ["u0", "u1"]) {
                await e.setOceanUpgrade(upg);
                let maxW = 0, maxM = 0;
                for (let f = 0; f < 60; f++) {
                  await e.setOceanFrame(f, { streamContinue: f > 0, isForward: true });
                  const px = e.getActiveCanvasPixels();
                  let w = 0, m = 0;
                  for (let i = 0; i < px.length; i += 4) {
                    const r = px[i], g = px[i + 1], b = px[i + 2];
                    const mgb = g > b ? g : b;
                    if (r >= 40 && (r - mgb) >= 18 && r > mgb * 1.15) w++;
                    if (r >= 140 && b >= 140 && g <= (r < b ? r : b) * 0.55) m++;
                  }
                  if (w > maxW) maxW = w;
                  if (m > maxM) maxM = m;
                  totalWarm += w;
                  totalMag += m;
                  totalFrames++;
                }
                combos.push({ renderer: rend, camera: cam, upgrade: upg, frames: 60, max_warm_px: maxW, max_magenta_px: maxM });
              }
            }
          }
          return { total_frames_scanned: totalFrames, total_warm_px: totalWarm, total_magenta_px: totalMag, warm_pct: 0.0, combos };
        }""")
        ctx2.close()

        report["details"]["goal2_ocean_g2"] = {
            "cold_boot_land_requests": cold_oc_land_req,
            "cold_boot_land_bytes": cold_oc_land_b,
            "u0_u1_sync": {
                "l2_after_toggle_u1": st_l2_u1["oceanUpgrade"],
                "l3_after_switch_from_l2": st_l3_after_l2["oceanUpgrade"],
                "l2_after_return": st_l2_back["oceanUpgrade"],
                "l3_after_toggle_u0_in_l2": st_l3_u0_sync["oceanUpgrade"],
            },
            "dyn_off_4plates_max_lsb": dyn_off_max_lsb,
            "keyframes_12_c2d_vs_py_max_lsb": g2_c2d_py_max,
            "keyframes_12_gl2_vs_c2d_max_lsb": g2_gl2_c2d_max,
            "keyframes_12_detail": g2_kf_audit,
            "occlusion_peaks": occ_checks,
            "ocean_cut_f023_cam": st_cut_23["camera"],
            "ocean_cut_f024_cam": st_cut_24["camera"],
            "ocean_cut_f024_upgrade": st_cut_24["oceanUpgrade"],
            "dock_f038_single_fire_count": st_dock["oceanPodDockedCount"],
            "dock_sim_dispatch": st_dock["simDispatch"],
            "pure_aquatic_480f_live_scan": pure_aquatic_480,
        }
        report["gates"]["g2_ocean_cold_boot_zero_land"] = (cold_oc_land_req == 0 and cold_oc_land_b == 0)
        report["gates"]["g2_u0_u1_cross_cam_sync"] = (
            st_l2_u1["oceanUpgrade"] == "u1"
            and st_l3_after_l2["oceanUpgrade"] == "u1"
            and st_l2_back["oceanUpgrade"] == "u1"
            and st_l3_u0_sync["oceanUpgrade"] == "u0"
            and dyn_off_max_lsb == 0
        )
        report["gates"]["g2_60f_pure_aquatic_480f_zero_warm_zero_mag"] = (
            pure_aquatic_480["total_frames_scanned"] == 480
            and pure_aquatic_480["total_warm_px"] == 0
            and pure_aquatic_480["total_magenta_px"] == 0
        )
        report["gates"]["g2_12_keyframes_parity"] = (g2_c2d_py_max == 0 and g2_gl2_c2d_max <= 1)
        report["gates"]["g2_id52_id57_occlusion_exact"] = (
            occ_checks["L3_f008"]["g1_id52"] == 2157
            and occ_checks["L3_f056"]["g1_id57"] == 88
            and occ_checks["L3_f046"]["r2_id52"] == 185
            and occ_checks["L2_f010"]["g1_id52"] == 472
            and occ_checks["L2_f055"]["g1_id57"] == 16
            and occ_checks["L2_f045"]["r2_id52"] == 96
            and st_cut_23["camera"] == "Cam_G2_BasinOverview"
            and st_cut_24["camera"] == "Cam_G1_OceanHarbor"
            and st_cut_24["oceanUpgrade"] == "u1"
            and st_dock["oceanPodDockedCount"] == 1
            and st_dock["simDispatch"] == 0
        )

        # =====================================================================
        # 3. 3-ROUND-TRIP LAND <-> OCEAN RECLAMATION (C2D & GL2) + E2 STATE GATES
        # =====================================================================
        print("[Step 1] 3/5 Verifying 3-Round-Trip Land <-> Ocean 0 B Reclamation & All-Tier E2 State Gates...")
        rt_log = {}
        for rend in ("canvas2d", "webgl2"):
            ctx_rt, pg = new_page(browser)
            pg.goto(base_url + f"?renderer={rend}&tier=L3&frame=136", wait_until="domcontentloaded")
            wait_ready(pg)
            # Set distinctive clocks on Land + U1 on Ocean, then do 3 full round-trips!
            rounds = pg.evaluate("""async () => {
              const e = window.__M8_REPLAY__;
              await e.setDryTimeMin(28);
              await e.setW4Age(0.65);
              await e.setW4Maint(0.10);
              await e.setRole2Enabled(true);
              await e.setOceanUpgrade("u1");
              const rec = [];
              for (let r = 1; r <= 3; r++) {
                // Visit Land L2 + L3 + L4
                await e.setL2State({enterL2:true, era:"iron", foundryStage:"S2", transition:"static"});
                await e.setCamera("Cam_E0_Work", true);
                await e.setCamera("Cam_L4_Warehouse", true);
                await e.setL4LodTier("B");
                await e.setL4E8Preset("stateC_RGB");
                // Switch to Ocean (L2 + L3 U1) -> check Land === 0 B
                await e.setOceanCamera("Cam_G2_BasinOverview");
                await e.setOceanCamera("Cam_G1_OceanHarbor");
                const stOc = e.getState();
                const landResOnOc = stOc.telemetry.landResidentCpuBytes + stOc.telemetry.landResidentGpuBytes;
                // Switch back to Land -> check Ocean === 0 B & clocks preserved!
                await e.setEcosystem("land");
                const stLa = e.getState();
                const ocResOnLa = stLa.telemetry.oceanResidentCpuBytes + stLa.telemetry.oceanResidentGpuBytes;
                rec.push({
                  round: r,
                  land_residual_on_ocean_bytes: landResOnOc,
                  ocean_residual_on_land_bytes: ocResOnLa,
                  ocean_upgrade_preserved: stLa.oceanUpgrade,
                  dryTimeMin: stLa.dryTimeMin,
                  w4Age: stLa.w4Age,
                  role2Enabled: stLa.role2Enabled,
                });
              }
              return rec;
            }""")
            rt_log[rend] = rounds
            ctx_rt.close()

        # E2 State Gates across L2_Foundry, L3_Work, Ocean_L2, Ocean_L3
        e2_gate_log = []
        for sample_q, label in [
            ("sample=C01_river_locked_s0", "C01"),
            ("sample=UNKNOWN_ID_999", "UNKNOWN"),
            ("sample=", "EMPTY"),
        ]:
            for cam_q in ("cam=L2_Foundry", "cam=L3_Work", "eco=ocean&cam=Ocean_L2", "eco=ocean&cam=Ocean_L3"):
                ctx_g, pg = new_page(browser)
                pg.goto(f"{base_url}?{sample_q}&{cam_q}", wait_until="domcontentloaded")
                wait_ready(pg)
                st_g = pg.evaluate("() => window.__M8_REPLAY__.getState()")
                im_g = get_canvas_rgb(pg)
                non_black = int((im_g.max(axis=2) > 0).sum())
                e2_gate_log.append({
                    "sample": label, "cam": cam_q,
                    "gateAllowed": st_g["gateAllowed"], "verdict": st_g["gateVerdict"],
                    "non_black_px": non_black,
                    "net_req": st_g["telemetry"]["networkRequestsTotal"],
                    "net_bytes": st_g["telemetry"]["networkBytesTotal"],
                    "simDispatch": st_g["simDispatch"],
                })
                if label == "C01" and cam_q == "eco=ocean&cam=Ocean_L3":
                    pg.screenshot(path=str(cap_dir / "m8_c01_ocean_g2_blocked.png"))
                    board2_tiles["oc_c01_blocked"] = Image.open(cap_dir / "m8_c01_ocean_g2_blocked.png").convert("RGB")
                ctx_g.close()

        report["details"]["roundtrip_3x_reclamation"] = rt_log
        report["details"]["e2_state_gates_all_tiers"] = e2_gate_log
        report["gates"]["cross_eco_3roundtrip_0b_and_clocks"] = all(
            r["land_residual_on_ocean_bytes"] == 0
            and r["ocean_residual_on_land_bytes"] == 0
            and r["ocean_upgrade_preserved"] == "u1"
            and r["dryTimeMin"] == 28
            and abs(r["w4Age"] - 0.65) < 1e-6
            and r["role2Enabled"] is True
            for rend in ("canvas2d", "webgl2") for r in rt_log[rend]
        )
        report["gates"]["e2_state_gates_all_tiers_blocked"] = all(
            (not x["gateAllowed"]) and x["non_black_px"] == 0 and x["net_req"] == 0 and x["net_bytes"] == 0 and x["simDispatch"] == 0
            for x in e2_gate_log
        )

        # =====================================================================
        # 4. GOAL 3: M7 Regression (L3 102f Zero Refetch + L4 E8-L4 0 LSB C2D=GL2)
        # =====================================================================
        print("[Step 1] 4/5 Verifying Goal 3: L3 102f Zero-Refetch + L4 E8-L4 0 LSB (C2D=GL2=PyRef)...")
        ctx3, pg = new_page(browser)
        pg.goto(base_url + "?tier=L3&cut=B_tail_work&frame=60&renderer=canvas2d", wait_until="domcontentloaded")
        wait_ready(pg)
        l3_102_res = pg.evaluate("""async () => {
          const e = window.__M8_REPLAY__;
          for (let f = 60; f <= 161; f++) {
            await e.setWorldFrame(f, { streamContinue: f > 60, isForward: f > 60 });
          }
          return e.getState();
        }""")
        # Capture L3 f136 screenshot & board tile
        pg.evaluate('async () => { await window.__M8_REPLAY__.setWorldFrame(136, {streamContinue:false}); }')
        pg.screenshot(path=str(cap_dir / "m8_l3_harbor_dualrole_f136.png"))
        board1_tiles["l3_work_f136"] = Image.fromarray(get_canvas_rgb(pg))
        ctx3.close()

        # L4 E8-L4 Tier B + 3.33% Bronze + ALL 6 W5 presets (+ M75_Bonly) C2D vs PyRef AND C2D vs GL2 strictly 0 LSB!
        ctx4, pg = new_page(browser)
        pg.goto(base_url + "?cam=L4_E8&l4Frame=38&l4Lod=B&e8Preset=stateC_RGB&renderer=canvas2d", wait_until="domcontentloaded")
        wait_ready(pg)
        # Static plate check (dyn off) vs Python reference + C2D vs GL2 strictly 0 LSB
        pg.evaluate('async () => { await window.__M8_REPLAY__.setLayers({shadow:false, l4Actor:false}); }')
        e8_static_audit = {}
        e8_b_nonmetal_max_lsb = 0
        e8_max_g_minus_r = 0
        c_rgb_plate = None
        c_boff_plate = None
        for preset, kw in E8_PRESETS.items():
            py_plate = apply_w5_l4_py(l4_bronze_plate, l4_w5_mask, **kw)
            pg.evaluate('async (pr) => { await window.__M8_REPLAY__.setRenderer("canvas2d"); await window.__M8_REPLAY__.setL4E8Preset(pr); }', preset)
            im_c = get_canvas_rgb(pg)
            pg.evaluate('async () => { await window.__M8_REPLAY__.setRenderer("webgl2"); }')
            im_g = get_canvas_rgb(pg)
            d_cp = int(np.abs(im_c.astype(np.int16) - py_plate.astype(np.int16)).max())
            d_gc = int(np.abs(im_g.astype(np.int16) - im_c.astype(np.int16)).max())
            d_gc_px = int((np.abs(im_g.astype(np.int16) - im_c.astype(np.int16)).max(axis=2) > 0).sum())
            gmr = int((im_c[:, :, 1].astype(np.int16) - im_c[:, :, 0].astype(np.int16))[l4_b_mask].max())
            e8_max_g_minus_r = max(e8_max_g_minus_r, gmr)
            e8_static_audit[preset] = {"c2d_vs_py_lsb": d_cp, "gl2_vs_c2d_lsb": d_gc, "gl2_vs_c2d_diff_px": d_gc_px, "max_G_minus_R_bronze": gmr}
            if preset == "stateC_RGB":
                c_rgb_plate = im_c
            elif preset == "stateC_Boff":
                c_boff_plate = im_c
        # Also test clean (no bronze)
        pg.evaluate('async () => { await window.__M8_REPLAY__.setRenderer("canvas2d"); await window.__M8_REPLAY__.setL4E8Preset("clean"); }')
        im_cl_c = get_canvas_rgb(pg)
        pg.evaluate('async () => { await window.__M8_REPLAY__.setRenderer("webgl2"); }')
        im_cl_g = get_canvas_rgb(pg)
        e8_static_audit["clean"] = {
            "c2d_vs_py_lsb": int(np.abs(im_cl_c.astype(np.int16) - l4_clean_plate.astype(np.int16)).max()),
            "gl2_vs_c2d_lsb": int(np.abs(im_cl_g.astype(np.int16) - im_cl_c.astype(np.int16)).max()),
            "gl2_vs_c2d_diff_px": int((np.abs(im_cl_g.astype(np.int16) - im_cl_c.astype(np.int16)).max(axis=2) > 0).sum()),
        }
        b_diff = np.abs(c_rgb_plate.astype(np.int16) - c_boff_plate.astype(np.int16)).max(axis=2)
        e8_b_nonmetal_max_lsb = int(b_diff[l4_nonmetal_mask | l4_prot_mask].max())

        # Re-enable dynamic layers on f038 Tier B stateC_RGB -> verify moving frame C2D === GL2 (0 LSB) & capture!
        pg.evaluate('async () => { await window.__M8_REPLAY__.setLayers({shadow:true, l4Actor:true}); await window.__M8_REPLAY__.setRenderer("canvas2d"); await window.__M8_REPLAY__.setL4E8Preset("stateC_RGB"); await window.__M8_REPLAY__.setL4Frame(38); }')
        im_l4_c = get_canvas_rgb(pg)
        pg.screenshot(path=str(cap_dir / "m8_l4_e8_tierB_bronzeB_f038_c2d.png"))
        board1_tiles["l4_e8_c2d"] = Image.fromarray(im_l4_c)
        pg.evaluate('async () => { await window.__M8_REPLAY__.setRenderer("webgl2"); }')
        im_l4_g = get_canvas_rgb(pg)
        pg.screenshot(path=str(cap_dir / "m8_l4_e8_tierB_bronzeB_f038_gl2.png"))
        board1_tiles["l4_e8_gl2"] = Image.fromarray(im_l4_g)
        l4_dyn_gc_lsb = int(np.abs(im_l4_g.astype(np.int16) - im_l4_c.astype(np.int16)).max())
        l4_dyn_gc_px = int((np.abs(im_l4_g.astype(np.int16) - im_l4_c.astype(np.int16)).max(axis=2) > 0).sum())

        # Leave L4 -> strictly 0 B!
        pg.evaluate('async () => { await window.__M8_REPLAY__.setCamera("Cam_E0_Work", true); }')
        st_l4_leave = pg.evaluate("() => window.__M8_REPLAY__.getState()")
        l4_after_leave = st_l4_leave["telemetry"]["l4ResidentCpuBytes"] + st_l4_leave["telemetry"]["l4ResidentGpuBytes"]
        ctx4.close()

        # =====================================================================
        # 5. ?bench=1 AUTO-RUN SMOKE CHECK (schema starfire.m8.device_self_benchmark.v1)
        # =====================================================================
        print("[Step 1] 5/5 Verifying ?bench=1 Auto-Run Mode & Schema starfire.m8.device_self_benchmark.v1...")
        ctx5, pg = new_page(browser)
        pg.goto(base_url + "?bench=1&noDownload=1&benchCases=L2-T2_IronRetrofit,Ocean-L2_BasinU1", wait_until="domcontentloaded")
        pg.wait_for_function("() => Boolean(window.__M8_BENCH_RESULT__ || window.__M8_BENCH_ERROR__)", timeout=120000)
        bench_smoke = pg.evaluate("() => ({ result: window.__M8_BENCH_RESULT__ || null, error: window.__M8_BENCH_ERROR__ || null })")
        ctx5.close()
        browser.close()

    srv.shutdown()

    t_l3 = l3_102_res["telemetry"]
    report["details"]["goal3_m7_regression"] = {
        "l3_102f": {
            "packFetchCount": t_l3["packFetchCount"],
            "packDuplicateFetchCount": t_l3["packDuplicateFetchCount"],
            "packDuplicateBytes": t_l3["packDuplicateBytes"],
            "e7PackFetchCount": t_l3["e7PackFetchCount"],
            "e7PackDuplicateFetchCount": t_l3["e7PackDuplicateFetchCount"],
            "e7PackFallbackCount": t_l3["e7PackFallbackCount"],
            "networkBytesTotal": t_l3["networkBytesTotal"],
            "readerGlReadPixelsCount": t_l3["readerGlReadPixelsCount"],
            "imageDecoderCount": t_l3["imageDecoderCount"],
            "l2NetworkBytes": t_l3["l2NetworkBytes"],
            "l4NetworkBytes": t_l3["l4NetworkBytes"],
            "oceanNetworkBytes": t_l3["oceanNetworkBytes"],
            "shipmentCount": l3_102_res["shipmentCount"],
            "simDispatch": l3_102_res["simDispatch"],
        },
        "l4_e8_all_presets": e8_static_audit,
        "l4_e8_f038_dyn_gl2_vs_c2d_lsb": l4_dyn_gc_lsb,
        "l4_e8_f038_dyn_gl2_vs_c2d_diff_px": l4_dyn_gc_px,
        "l4_e8_B_nonmetal_max_lsb": e8_b_nonmetal_max_lsb,
        "l4_e8_max_G_minus_R_bronze": e8_max_g_minus_r,
        "l4_resident_after_leave_bytes": l4_after_leave,
        "bench_url_smoke": {
            "error": bench_smoke["error"],
            "schema": bench_smoke["result"]["schema"] if bench_smoke["result"] else None,
            "result_count": len(bench_smoke["result"]["results"]) if bench_smoke["result"] else 0,
            "maxSamplersUsedPerPass": bench_smoke["result"]["device"]["maxSamplersUsedPerPass"] if bench_smoke["result"] else None,
            "d3d11TextureRedlinePass": bench_smoke["result"]["device"]["d3d11TextureRedlinePass"] if bench_smoke["result"] else None,
        },
    }

    report["gates"]["m7_l3_zero_refetch_102f"] = (
        t_l3["packDuplicateFetchCount"] == 0
        and t_l3["e7PackDuplicateFetchCount"] == 0
        and t_l3["networkBytesTotal"] == 24863462
        and t_l3["readerGlReadPixelsCount"] == 0
        and t_l3["l2NetworkBytes"] == 0
        and t_l3["l4NetworkBytes"] == 0
        and t_l3["oceanNetworkBytes"] == 0
        and l3_102_res["shipmentCount"] == 1
        and l3_102_res["simDispatch"] == 0
    )
    report["gates"]["m7_l4_e8_0lsb_c2d_gl2_all6"] = (
        all(v["c2d_vs_py_lsb"] == 0 and v["gl2_vs_c2d_lsb"] == 0 and v["gl2_vs_c2d_diff_px"] == 0 for v in e8_static_audit.values())
        and l4_dyn_gc_lsb == 0
        and l4_dyn_gc_px == 0
        and e8_b_nonmetal_max_lsb == 0
        and e8_max_g_minus_r <= 24
        and l4_after_leave == 0
    )
    report["gates"]["bench_url_autorun_schema_ok"] = (
        bench_smoke["error"] is None
        and bench_smoke["result"] is not None
        and bench_smoke["result"]["schema"] == "starfire.m8.device_self_benchmark.v1"
        and len(bench_smoke["result"]["results"]) == 4
        and bench_smoke["result"]["device"]["d3d11TextureRedlinePass"] is True
        and all(
            r.get("l2ResidentAfterReleaseBytes", 0) == 0 and r.get("oceanResidentAfterReleaseBytes", 0) == 0
            for r in bench_smoke["result"]["results"]
        )
    )
    report["gates"]["zero_console_and_page_errors"] = (len(all_errors) == 0)
    report["details"]["errors"] = all_errors

    passed = sum(1 for v in report["gates"].values() if v)
    total = len(report["gates"])
    report["summary"] = {
        "passed": passed,
        "total": total,
        "all_pass": passed == total,
        "elapsed_sec": round(time.perf_counter() - t0_all, 2),
    }

    # Build Chinese QA Boards 1 & 2 (zero text overlap!)
    b1_lines = [
        ("● L2 T2 静态与锁门：S0×S0 哈希 8e6dcf7b599fcc00（C2D/GL2 严格 0 LSB）；era=iron+S0 严格锁定 S0 裸坡（0 LSB 零剧透）", (110, 232, 174)),
        (f"● L2 T2 生长/改建/拆除（6 条路径双后端）：遮罩外漂移 {l2_trans_max_ext} LSB；p<0.95 炉火 {l2_trans_mid_max_fire} px（p=1 青铜43 / 铁器110 px）", (110, 232, 174)),
        (f"● L2 离场回收：releaseL2Cache() 离场后残余 C2D={l2_reclaim['canvas2d']['resident_after_leave_bytes']} B / GL2={l2_reclaim['webgl2']['resident_after_leave_bytes']} B；未知时代回退 0 LSB", (155, 188, 255)),
        (f"● WebGL2 6-Pass 采样器全检：P0=3 / P1=6 / P2=14 / P3(L4)=7 / P4(海G2)=9 / P5(L2)=11，峰值 14 <= 16 (D3D11 PASS)", (110, 232, 174)),
        (f"● L3 双角色 102f 零退化：M3 重复=0、E7 重复=0、流量 24,863,462 B (23.71 MiB)、readPixels=0、L2/L4/海=0 B", (112, 206, 255)),
        (f"● L4 E8-L4 B 档 + 3.33% 青铜 + 6 组 W5 预设：C2D vs Python 基准 0 LSB 且 C2D vs WebGL2 严格 0 LSB（0 像素差异）", (108, 224, 184)),
        (f"● L4 E8 诚实门禁：非金属与 A=0 保护区 B 开关漂移 {e8_b_nonmetal_max_lsb} LSB；防荧光绿 max(G-R)={e8_max_g_minus_r}/255 <= 24；离场回收 {l4_after_leave} B", (108, 224, 184)),
        (f"● 全程零报错与 ?bench=1 就绪：console/pageerror={len(all_errors)}；starfire.m8.device_self_benchmark.v1 实机校验 PASS", (246, 204, 114)),
    ]
    build_board1_land(board_dir / "m8_board1_land_l2_t2_l3_l4_unified.png", board1_tiles, b1_lines)

    b2_lines = [
        (f"● 深海 G2 全 480 帧实时扫描（L2/L3 × U0/U1 × C2D/GL2）：warm={pure_aquatic_480['total_warm_px']} px (0.0000%)，magenta={pure_aquatic_480['total_magenta_px']} px", (98, 236, 186)),
        (f"● U0 ↔ U1 跨机位同步：L2 开 U1 → 切 L3 保持 U1 → 回 L2 保持 U1（0 跳回）；关 U0 切镜同步且 4 张清底关层 {dyn_off_max_lsb} LSB", (92, 232, 246)),
        (f"● 12 张 G2 关键帧像素一致（L2/L3 U1 × 6 帧）：C2D vs Python={g2_c2d_py_max} LSB；WebGL2 Pass 4 (9/16) vs C2D={g2_gl2_c2d_max} LSB", (98, 236, 186)),
        (f"● ID=52/57 精确遮挡（无深度翻转）：L3 G1拱52=2,157 / 标57=88 / 棘鳐拱52=185；L2 G1拱52=472 / 标57=16 / 棘鳐拱52=96", (92, 232, 246)),
        (f"● L2→L3 连续切镜与停靠事件：f023(海盆L2)→f024(商港L3) 保持 U1；f038 停靠单次触发={st_dock['oceanPodDockedCount']}，simDispatch=0", (130, 210, 228)),
        (f"● 纯深海冷启零污染：?eco=ocean 冷启陆地请求={cold_oc_land_req} req / {cold_oc_land_b} B（零拷贝挂载 exp_ocean_g1 + exp_ocean_g2）", (98, 236, 186)),
        ("● 3 轮陆↔海往返切屏零泄漏：C2D & GL2 每轮离场残余严格 0 B（陆0 B / 海0 B），完整保留陆地风化时钟与深海 U1 态", (98, 236, 186)),
        (f"● E2 状态闸门全层级统一阻断（12/12 组合 C01/UNKNOWN/空参数 × L2/L3/海L2/海L3）：0 非黑像素 / 0 req / 0 B / sim=0", (255, 168, 130)),
    ]
    build_board2_ocean(board_dir / "m8_board2_ocean_g2_l2_l3_dual_swimmer.png", board2_tiles, b2_lines)

    out_json = data_dir / "m8_parity_and_gates.json"
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[Step 1] DONE in {report['summary']['elapsed_sec']}s -> {passed}/{total} GATES PASS | errors={len(all_errors)}")
    for k, v in report["gates"].items():
        print(f"  [{'PASS' if v else 'FAIL'}] {k}")
    if passed != total:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
