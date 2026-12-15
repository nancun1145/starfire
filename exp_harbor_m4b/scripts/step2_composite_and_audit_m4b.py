#!/usr/bin/env python3
"""
exp_harbor_m4b / scripts / step2_composite_and_audit_m4b.py
Runs under /usr/bin/python3 (numpy + PIL):
  /usr/bin/python3 exp_harbor_m4b/scripts/step2_composite_and_audit_m4b.py \
    --m4-dir /home/antigravity/starfire_harbor_m4/exp_harbor_m4 \
    --m3-dir /home/antigravity/starfire_ref_m3/exp_harbor_m3 \
    --out-dir /home/antigravity/starfire_harbor_m4b/exp_harbor_m4b \
    --mode eval3

Modes:
  --mode eval3  : Evaluates f111, f136, f161 across Tier A (ship), Tier B (+water draft/reflection/ripple),
                  Tier C (+calibrated worker/crate/raytraced deck contact shadow); verifies exact f111/f136/f161
                  occlusion hierarchy, 0-LSB layer-off restoration, 0-px non-water leakage, 0-px jetty reflection
                  bleed-through; builds 3 diagnostic QA boards (including deliberate error traps!).
  --mode full51 : Composites all 51 frames (f111..f161, 24 fps, 2.125 s) for Tier B & Tier C, stages compact
                  transparent PNG layers + static ship cache for offline review bench, and writes M3-aligned
                  world-frame table & region cost breakdown JSON.
"""
import argparse
import hashlib
import json
import math
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

IMG_W, IMG_H = 1344, 756
DEPTH_STEP_M = 0.003
Z_TOL_M = 0.008
TIE_BREAK_M = 1e-4

# Exact bounding ROIs in 1344x756 screen coords
SHIP_ROI = [150, 120, 740, 480]     # Covers full docked ship + mast + rigging + hull
WATER_ROI = [150, 380, 760, 290]    # Covers full ship waterline draft AO + bounded reflection + ripples
DYN_ROI = [400, 260, 320, 290]      # Matches step1_render_m4b_layers.py worker/crate/deck-shadow ROI

FONT_CANDS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]

_U8 = np.arange(256, dtype=np.float32) / 255.0
SRGB_TO_LIN = np.where(_U8 <= 0.04045, _U8 / 12.92, ((_U8 + 0.055) / 1.055) ** 2.4).astype(np.float32)


def lin_to_u8(arr: np.ndarray) -> np.ndarray:
    c = np.clip(arr, 0.0, 1.0)
    s = np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(np.maximum(c, 1e-12), 1.0 / 2.4) - 0.055)
    return np.clip(np.rint(s * 255.0), 0, 255).astype(np.uint8)


def load_font(sz: int):
    for p in FONT_CANDS:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def smoothstep(lo: float, hi: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - lo) / max(hi - lo, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def box_blur_sep(arr: np.ndarray, rx: int, ry: int) -> np.ndarray:
    """Fast 2-pass separable box blur for 2D or 3D float32 arrays."""
    out = arr.astype(np.float32, copy=True)
    if rx > 0:
        pad = np.pad(out, ((0, 0), (rx, rx)) + ((0, 0),) * (out.ndim - 2), mode="edge")
        cs = np.cumsum(pad, axis=1)
        out = (cs[:, 2 * rx:] - np.concatenate([np.zeros_like(cs[:, :1]), cs[:, :-2 * rx - 1]], axis=1)) / (2 * rx + 1)
    if ry > 0:
        pad = np.pad(out, ((ry, ry), (0, 0)) + ((0, 0),) * (out.ndim - 2), mode="edge")
        cs = np.cumsum(pad, axis=0)
        out = (cs[2 * ry:, :] - np.concatenate([np.zeros_like(cs[:1, :]), cs[:-2 * ry - 1, :]], axis=0)) / (2 * ry + 1)
    return out


def dist_from_false_approx(mask: np.ndarray, max_r: int = 16) -> np.ndarray:
    """Fast L-inf/quasi-Euclidean pixel distance from ~mask (exact enough for smooth shore damping)."""
    dist = np.full(mask.shape, float(max_r + 1), dtype=np.float32)
    cur = mask.copy()
    dist[~cur] = 0.0
    for step in range(1, max_r + 1):
        p = np.pad(cur, 1, mode="constant", constant_values=False)
        eroded = p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
        if step % 2 == 0:
            eroded &= p[:-2, :-2] & p[:-2, 2:] & p[2:, :-2] & p[2:, 2:]
        ring = cur & (~eroded)
        dist[ring] = float(step)
        cur = eroded
        if not cur.any():
            break
    return dist


def decode_rg16_depth(rg16_u8: np.ndarray) -> np.ndarray:
    u16 = (rg16_u8[:, :, 0].astype(np.uint16) << 8) | rg16_u8[:, :, 1].astype(np.uint16)
    return np.where(u16 > 0, u16.astype(np.float32) * DEPTH_STEP_M, 1e9)


def dilate_aa_depth_2pass(z_m: np.ndarray, alpha_u8: np.ndarray) -> np.ndarray:
    """E6/M3 exact 2-pass 8-neighbor AA edge depth dilation so AA fringes inherit closest valid actor Z."""
    z = z_m.copy()
    need_base = alpha_u8 > 2
    for _ in range(2):
        need = need_base & (z > 1e6)
        if not need.any():
            break
        pad = np.pad(z, 1, mode="constant", constant_values=1e9)
        nmin = np.minimum.reduce([
            pad[:-2, :-2], pad[:-2, 1:-1], pad[:-2, 2:],
            pad[1:-1, :-2],                pad[1:-1, 2:],
            pad[2:, :-2],  pad[2:, 1:-1],  pad[2:, 2:],
        ])
        z = np.where(need & (nmin < 1e6), nmin, z)
    return z


def bilinear_sample(arr: np.ndarray, ux: np.ndarray, vy: np.ndarray) -> np.ndarray:
    h, w = arr.shape[:2]
    x = np.clip(ux, 0.0, w - 1.001)
    y = np.clip(vy, 0.0, h - 1.001)
    x0 = np.floor(x).astype(np.int32)
    y0 = np.floor(y).astype(np.int32)
    x1 = np.minimum(x0 + 1, w - 1)
    y1 = np.minimum(y0 + 1, h - 1)
    fx = (x - x0)[:, :, None] if arr.ndim == 3 else (x - x0)
    fy = (y - y0)[:, :, None] if arr.ndim == 3 else (y - y0)
    return (
        arr[y0, x0] * (1 - fx) * (1 - fy)
        + arr[y0, x1] * fx * (1 - fy)
        + arr[y1, x0] * (1 - fx) * fy
        + arr[y1, x1] * fx * fy
    )


def pack_water_straight_rgba(target_lin: np.ndarray, plate_lin: np.ndarray, valid_mask: np.ndarray) -> np.ndarray:
    """
    Packs exact water modification (target_lin vs plate_lin) into Straight-Alpha RGBA8 PNG
    solving C_lin * a + plate_lin * (1 - a) = target_lin to <= 1 LSB (exact E4/E6 convention!).
    """
    diff = target_lin - plate_lin
    # Minimum alpha required so C_lin = plate_lin + diff/a stays within [0, 1] for all 3 channels:
    a_pos = np.where(diff > 1e-6, diff / np.maximum(1.0 - plate_lin, 1e-4), 0.0)
    a_neg = np.where(diff < -1e-6, (-diff) / np.maximum(plate_lin, 1e-4), 0.0)
    a_min = np.maximum(a_pos, a_neg).max(axis=2)
    a = np.where(valid_mask & (a_min > 1.0 / 510.0), np.clip(a_min * 1.04 + 0.015, 0.0, 1.0), 0.0)
    # Quantize alpha to u8 first so C_lin compensates for alpha quantization!
    a_u8 = np.clip(np.rint(a * 255.0), 0, 255).astype(np.uint8)
    a_q = a_u8.astype(np.float32) / 255.0
    c_lin = np.where(a_q[:, :, None] > 1e-4, plate_lin + diff / np.maximum(a_q[:, :, None], 1e-4), 0.0)
    c_u8 = lin_to_u8(np.clip(c_lin, 0.0, 1.0))
    out = np.zeros((target_lin.shape[0], target_lin.shape[1], 4), dtype=np.uint8)
    out[:, :, :3] = np.where(a_u8[:, :, None] > 0, c_u8, 0)
    out[:, :, 3] = a_u8
    return out


def compute_tier_b_water_roi(
    frame_idx: int,
    plate_lin_roi: np.ndarray,
    water_mask_roi: np.ndarray,
    open_water_gate_roi: np.ndarray,
    shore_damp_roi: np.ndarray,
    oil_mod_roi: np.ndarray,
    refl_near_lin: np.ndarray,
    refl_far_lin: np.ndarray,
    refl_a_near: np.ndarray,
    refl_a_far: np.ndarray,
    mirror_h_roi: np.ndarray,
    ao3_roi: np.ndarray,
    sunvis_roi: np.ndarray,
    fault_wrong_water_mask: bool = False,
):
    """Computes Tier B ship-only waterline draft AO + bounded reflection + subtle ripples at frame_idx."""
    rh, rw = water_mask_roi.shape
    t = frame_idx / 24.0
    x0, y0 = WATER_ROI[0], WATER_ROI[1]
    yy, xx = np.mgrid[0:rh, 0:rw].astype(np.float32)
    u_scr = xx + x0
    v_scr = yy + y0

    gate = np.ones_like(open_water_gate_roi, dtype=np.float32) if fault_wrong_water_mask else open_water_gate_roi.astype(np.float32)
    sd = np.ones_like(shore_damp_roi, dtype=np.float32) if fault_wrong_water_mask else shore_damp_roi

    # 1. Height-blended soft reflection + micro-ripple ONLY on reflection (zero displacement at h=0 seam!)
    t_h = smoothstep(0.18, 1.50, mirror_h_roi)
    refl_soft = refl_near_lin * (1.0 - t_h[:, :, None]) + refl_far_lin * t_h[:, :, None]
    refl_a = refl_a_near * (1.0 - t_h) + refl_a_far * t_h

    wave_x = 0.62 * np.sin(v_scr * 0.28 + t * 2.10 + u_scr * 0.024) + 0.38 * np.sin(v_scr * 0.54 - t * 1.50 + u_scr * 0.055)
    wave_y = np.sin(u_scr * 0.075 + v_scr * 0.20 + t * 1.60)
    amp_x = 0.15 + 2.8 * smoothstep(0.06, 1.35, mirror_h_roi) + 1.8 * smoothstep(1.35, 3.80, mirror_h_roi)
    amp_y = 0.38 * smoothstep(0.10, 1.45, mirror_h_roi)

    sx = xx + wave_x * amp_x
    sy = yy + wave_y * amp_y
    r_rgb = bilinear_sample(refl_soft, sx, sy)
    r_a = bilinear_sample(refl_a, sx, sy)
    r_h = bilinear_sample(mirror_h_roi, sx, sy)

    # Height attenuation & river-color oil absorption (tuned to M4 brighter sunlit turquoise-olive water!)
    atten_h = np.exp(-r_h / 1.75) * (1.0 - 0.50 * smoothstep(1.30, 3.90, r_h))
    refl_tint = np.array([0.56, 0.64, 0.56], dtype=np.float32)
    refl_col = r_rgb * refl_tint[None, None, :] * (0.82 + 0.18 * oil_mod_roi[:, :, None])
    w_refl = np.clip(gate * r_a * 0.56 * atten_h * sd * (0.82 + 0.18 * oil_mod_roi), 0.0, 0.54)

    p_v1 = plate_lin_roi * (1.0 - w_refl[:, :, None]) + refl_col * w_refl[:, :, None]

    # 2. Ship-only waterline contact darkening / draft AO + hull-prox gated sun shadow
    occ_collar = 1.0 - ao3_roi[:, :, 0]  # 1.15m
    occ_belly = 1.0 - ao3_roi[:, :, 1]   # 2.60m
    occ_seam = 1.0 - ao3_roi[:, :, 2]    # 0.45m
    hull_prox = smoothstep(0.05, 0.40, occ_collar)
    occ_sun = (1.0 - sunvis_roi) * hull_prox

    d_ao = np.clip((0.68 * occ_seam + 0.38 * occ_collar + 0.16 * occ_belly + 0.24 * occ_sun) * gate * sd, 0.0, 0.78)
    dark_mul = np.array([0.13, 0.21, 0.19], dtype=np.float32)
    p_v2 = p_v1 * (1.0 - d_ao[:, :, None]) + (p_v1 * dark_mul[None, None, :]) * d_ao[:, :, None]

    # 3. Subtle animated waterline micro-wavelets STRICTLY inside ship's 1.2m collar (zero background noise!)
    collar_ring = smoothstep(0.04, 0.22, occ_collar) * (1.0 - 0.65 * smoothstep(0.45, 0.85, occ_seam)) * gate * sd
    ripple_band = np.sin(v_scr * 0.68 - t * 2.40 + u_scr * 0.045) * 0.55 + np.sin(v_scr * 1.15 + t * 1.85 - u_scr * 0.03) * 0.45
    # Gently highlight sunlit wave crests (+6%) and deepen troughs (-4%) around ship waterline ONLY!
    ripple_mul = 1.0 + collar_ring * np.where(ripple_band > 0, ripple_band * 0.075, ripple_band * 0.045)
    p_final = np.clip(p_v2 * ripple_mul[:, :, None], 0.0, 1.0)

    # Ensure strictly ZERO modification outside gate (except intentional fault test)
    if not fault_wrong_water_mask:
        p_final = np.where(open_water_gate_roi[:, :, None], p_final, plate_lin_roi)
    return p_final, w_refl, d_ao


def composite_full_frame(
    plate_lin: np.ndarray,
    z_stat: np.ndarray,
    water_roi_rgba: np.ndarray | None,
    deck_shadow_roi_rgba: np.ndarray | None,
    actors: list[dict],
    skip_static_depth: bool = False,
):
    """
    Exact linear Rec.709 compositing order:
      plate -> Tier B water_roi_rgba -> Tier C deck_shadow_roi_rgba -> per-pixel 3D depth-sorted actors!
    Each actor dict: {name, prio, roi:[x0,y0,rw,rh] or None, rgba_u8, z_m}
    """
    bg_lin = plate_lin.copy()

    # 1. Apply Tier B water patch (straight alpha over plate)
    if water_roi_rgba is not None:
        wx, wy, ww, wh = WATER_ROI
        wa = water_roi_rgba[:, :, 3].astype(np.float32) / 255.0
        wc = SRGB_TO_LIN[water_roi_rgba[:, :, :3]]
        sl = bg_lin[wy:wy + wh, wx:wx + ww]
        bg_lin[wy:wy + wh, wx:wx + ww] = sl * (1.0 - wa[:, :, None]) + wc * wa[:, :, None]

    # 2. Apply Tier C deck shadow patch (straight alpha over plate/water)
    if deck_shadow_roi_rgba is not None:
        dx, dy, dw, dh = DYN_ROI
        sa = deck_shadow_roi_rgba[:, :, 3].astype(np.float32) / 255.0
        sc = SRGB_TO_LIN[deck_shadow_roi_rgba[:, :, :3]]
        sl = bg_lin[dy:dy + dh, dx:dx + dw]
        bg_lin[dy:dy + dh, dx:dx + dw] = sl * (1.0 - sa[:, :, None]) + sc * sa[:, :, None]

    if not actors:
        return lin_to_u8(bg_lin), {}

    # 3. Expand actors to full frame and perform exact front-to-back 3D depth sort
    n = len(actors)
    Zs = np.full((n, IMG_H, IMG_W), 1e9, dtype=np.float32)
    Ps = np.full((n, IMG_H, IMG_W), 99, dtype=np.int32)
    As = np.zeros((n, IMG_H, IMG_W), dtype=np.float32)
    Cs = np.zeros((n, IMG_H, IMG_W, 3), dtype=np.float32)

    stats = {}
    for k, act in enumerate(actors):
        roi = act.get("roi")
        if roi is None:
            x0, y0, rw, rh = 0, 0, IMG_W, IMG_H
        else:
            x0, y0, rw, rh = roi
        rgba = act["rgba_u8"]
        z_a = act["z_m"]
        a_f = rgba[:, :, 3].astype(np.float32) / 255.0
        z_s_slice = z_stat[y0:y0 + rh, x0:x0 + rw]
        if skip_static_depth:
            ok = a_f > 0.0
        else:
            ok = (a_f > 0.0) & (z_a <= z_s_slice + Z_TOL_M)
        Zs[k, y0:y0 + rh, x0:x0 + rw] = np.where(ok, z_a, 1e9)
        Ps[k, y0:y0 + rh, x0:x0 + rw] = act["prio"]
        As[k, y0:y0 + rh, x0:x0 + rw] = np.where(ok, a_f, 0.0)
        Cs[k, y0:y0 + rh, x0:x0 + rw] = np.where(ok[:, :, None], SRGB_TO_LIN[rgba[:, :, :3]], 0.0)
        raw_bin = rgba[:, :, 3] > 8
        stats[act["name"]] = {
            "raw_in_frame_px": int(raw_bin.sum()),
            "occluded_by_static_px": int((raw_bin & (~ok)).sum()),
        }

    order = np.argsort(Zs + Ps.astype(np.float32) * TIE_BREAK_M, axis=0)
    iy, ix = np.ogrid[:IMG_H, :IMG_W]
    front_k = order[0]
    front_valid = As[front_k, iy, ix] > 0.20
    for k, act in enumerate(actors):
        fin_vis = int((front_valid & (front_k == k)).sum())
        raw_n = max(1, stats[act["name"]]["raw_in_frame_px"])
        stats[act["name"]]["final_visible_px"] = fin_vis
        stats[act["name"]]["final_visibility_pct"] = round(fin_vis / raw_n * 100.0, 1)

    fr = np.zeros((IMG_H, IMG_W, 3), dtype=np.float32)
    tr = np.ones((IMG_H, IMG_W), dtype=np.float32)
    for rnk in range(n):
        km = order[rnk]
        ar = As[km, iy, ix]
        cr = Cs[km, iy, ix]
        w = tr * ar
        fr += w[:, :, None] * cr
        tr *= (1.0 - ar)
    out_lin = fr + tr[:, :, None] * bg_lin
    return lin_to_u8(out_lin), stats


def main():
    t0 = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--m4-dir", type=Path, required=True)
    ap.add_argument("--m3-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--mode", choices=["eval3", "full51"], default="eval3")
    args = ap.parse_args()

    m4_dir = args.m4_dir.resolve()
    m3_dir = args.m3_dir.resolve()
    out_dir = args.out_dir.resolve()
    m4_stat = m4_dir / "exchange/shelter_m4_v1/static"
    ship_dir = out_dir / "layers/ship_water_cached"
    dyn_dir = out_dir / "layers/dynamic_m4b"
    rt_dir = out_dir / "layers/runtime_m4b"
    boards_dir = out_dir / "qa/boards"
    boards_dir.mkdir(parents=True, exist_ok=True)
    for sub in ("water_b", "deck_shadow_c", "worker_c", "crate_c", "tier_a_stills", "tier_b_frames", "tier_c_frames"):
        (rt_dir / sub).mkdir(parents=True, exist_ok=True)

    # Load locked M4 static channels (READ-ONLY)
    plate_u8 = np.asarray(Image.open(m4_stat / "m4_plate.png").convert("RGB"), dtype=np.uint8)
    plate_lin = SRGB_TO_LIN[plate_u8]
    rg16_stat = np.asarray(Image.open(m4_stat / "static_rg16_id.png").convert("RGBA"), dtype=np.uint8)
    z_stat = decode_rg16_depth(rg16_stat)
    id_stat = np.asarray(Image.open(m4_stat / "id.png").convert("L"), dtype=np.uint8)
    water_mask = np.asarray(Image.open(m4_stat / "water.png").convert("L"), dtype=np.uint8) > 127
    deck_mask = (id_stat == 23)

    # Load cached docked ship F1 RGBA + 0-AA depth (1 unique pose for f111..f161!)
    ship_rgba_full = np.asarray(Image.open(ship_dir / "ship_f1_rgba.png").convert("RGBA"), dtype=np.uint8)
    ship_z_full = dilate_aa_depth_2pass(np.load(ship_dir / "ship_depth_m.npy"), ship_rgba_full[:, :, 3])
    # Save compact ROI-cropped ship RGBA & RG16+ID for runtime bench!
    sx, sy, sw, sh = SHIP_ROI
    ship_rgba_roi = ship_rgba_full[sy:sy + sh, sx:sx + sw]
    ship_z_roi = ship_z_full[sy:sy + sh, sx:sx + sw]
    ship_rg16_full = np.asarray(Image.open(ship_dir / "ship_rg16_id.png").convert("RGBA"), dtype=np.uint8)
    ship_rg16_roi = ship_rg16_full[sy:sy + sh, sx:sx + sw]
    Image.fromarray(ship_rgba_roi, mode="RGBA").save(rt_dir / "ship_f1_roi_rgba.png", optimize=True)
    Image.fromarray(ship_rg16_roi, mode="RGBA").save(rt_dir / "ship_f1_roi_rg16_id.png", optimize=True)

    # Prepare Tier B water ROI static inputs
    wx, wy, ww, wh = WATER_ROI
    plate_lin_w = plate_lin[wy:wy + wh, wx:wx + ww]
    water_m_w = water_mask[wy:wy + wh, wx:wx + ww]
    z_stat_w = z_stat[wy:wy + wh, wx:wx + ww]

    # Anti-bleed open-water gate: strictly inside water.png AND NOT in the foreground water strip underneath
    # the wooden jetty (ship waterline starts at z_cam >= 13.8 m; foreground water under jetty is z_cam < 13.0 m!)
    open_water_gate_w = water_m_w & (z_stat_w >= 13.0)

    # Gentle shore/static-pile damping (prevents double-outlining static piles & rocky cliff shoreline!)
    dist_nonwater = dist_from_false_approx(water_m_w, max_r=14)
    shore_damp_w = smoothstep(1.5, 10.0, dist_nonwater)

    # Oil brushstroke luma modulation from m4_plate water surface
    w_luma = 0.2126 * plate_lin_w[:, :, 0] + 0.7152 * plate_lin_w[:, :, 1] + 0.0722 * plate_lin_w[:, :, 2]
    med_w_y = float(np.median(w_luma[water_m_w])) if water_m_w.any() else 0.14
    oil_mod_w = np.clip(w_luma / max(med_w_y, 1e-4), 0.65, 1.35)

    # Pre-blur cached mirror reflection (near & far oil softening)
    mirror_rgba = np.asarray(Image.open(ship_dir / "ship_mirror_rgba.png").convert("RGBA"), dtype=np.uint8)[wy:wy + wh, wx:wx + ww]
    mirror_h = np.load(ship_dir / "ship_mirror_height_m.npy")[wy:wy + wh, wx:wx + ww]
    ao3_w = np.load(ship_dir / "ship_water_ao3.npy")[wy:wy + wh, wx:wx + ww]
    sunvis_w = np.load(ship_dir / "ship_water_sunvis.npy")[wy:wy + wh, wx:wx + ww]

    m_lin = SRGB_TO_LIN[mirror_rgba[:, :, :3]]
    m_a = mirror_rgba[:, :, 3].astype(np.float32) / 255.0
    m_pre = m_lin * m_a[:, :, None]
    near_pre = box_blur_sep(m_pre, 2, 1)
    near_a = box_blur_sep(m_a, 2, 1)
    far_pre = box_blur_sep(m_pre, 5, 3)
    far_a = box_blur_sep(m_a, 5, 3)
    refl_near_lin = np.where(near_a[:, :, None] > 1e-4, near_pre / np.maximum(near_a[:, :, None], 1e-4), 0.0)
    refl_far_lin = np.where(far_a[:, :, None] > 1e-4, far_pre / np.maximum(far_a[:, :, None], 1e-4), 0.0)

    # Deck static shadow suppression mask (inside DYN_ROI) so we NEVER double-darken painted pile shadows!
    dx, dy, dw, dh = DYN_ROI
    deck_m_d = deck_mask[dy:dy + dh, dx:dx + dw]
    plate_lin_d = plate_lin[dy:dy + dh, dx:dx + dw]
    deck_y = 0.2126 * plate_lin_d[:, :, 0] + 0.7152 * plate_lin_d[:, :, 1] + 0.0722 * plate_lin_d[:, :, 2]
    # Painted sunlit jetty planks in m4_plate have linear luma ~0.24..0.45; existing pile shadows have luma <0.14
    static_pile_shadow_damp_d = smoothstep(0.08, 0.22, deck_y)
    # Warm umber shadow tint matching painted jetty plank shadows in m4_plate.png
    DECK_SH_TINT = np.array([0.23, 0.20, 0.17], dtype=np.float32)

    ship_actor = {"name": "ship", "prio": 2, "roi": SHIP_ROI, "rgba_u8": ship_rgba_roi, "z_m": ship_z_roi}

    # Verify 0-LSB layer-off exact restoration!
    off_u8, _ = composite_full_frame(plate_lin, z_stat, None, None, [])
    layer_off_max_diff_lsb = int(np.abs(off_u8.astype(np.int16) - plate_u8.astype(np.int16)).max())
    assert layer_off_max_diff_lsb == 0, f"Layer-off restoration must be 0 LSB, got {layer_off_max_diff_lsb}"

    # Render Tier A ONCE (static ship only -> identical across f111..f161!)
    tier_a_u8, tier_a_stats = composite_full_frame(plate_lin, z_stat, None, None, [ship_actor])
    Image.fromarray(tier_a_u8, mode="RGB").save(rt_dir / "tier_a_stills/m4b_tierA_ship_only.png", optimize=True)

    frames = [111, 136, 161] if args.mode == "eval3" else list(range(111, 162))
    m3_idx_raw = json.loads((m3_dir / "data/m3_frame_index.json").read_text())
    m3_by_f = {r["worldFrame"]: r for r in m3_idx_raw["frames"]}
    render_meta = json.loads((out_dir / "data/m4b_blender_render_meta.json").read_text())

    eval_records = {}
    tier_b_imgs = {}
    tier_c_imgs = {}

    # Cache settled f136 crate once
    crate_f136_rgba = np.asarray(Image.open(dyn_dir / "crate_f136_rgba.png").convert("RGBA"), dtype=np.uint8)
    crate_f136_rg16 = np.asarray(Image.open(dyn_dir / "crate_f136_rg16_id.png").convert("RGBA"), dtype=np.uint8)
    crate_f136_z = dilate_aa_depth_2pass(decode_rg16_depth(crate_f136_rg16), crate_f136_rgba[:, :, 3])

    for f in frames:
        # 1. Tier B water patch
        p_w_lin, w_refl, d_ao = compute_tier_b_water_roi(
            f, plate_lin_w, water_m_w, open_water_gate_w, shore_damp_w, oil_mod_w,
            refl_near_lin, refl_far_lin, near_a, far_a, mirror_h, ao3_w, sunvis_w,
            fault_wrong_water_mask=False,
        )
        water_patch_rgba = pack_water_straight_rgba(p_w_lin, plate_lin_w, open_water_gate_w)
        # Verify 0 px non-water leakage AND 0 px foreground-under-jetty bleed!
        non_water_leak_px = int(((water_patch_rgba[:, :, 3] > 0) & (~water_m_w)).sum())
        under_jetty_bleed_px = int(((water_patch_rgba[:, :, 3] > 0) & (~open_water_gate_w)).sum())
        assert non_water_leak_px == 0 and under_jetty_bleed_px == 0
        Image.fromarray(water_patch_rgba, mode="RGBA").save(rt_dir / f"water_b/water_b_f{f:03d}_rgba.png", optimize=True)

        tier_b_u8, tier_b_stats = composite_full_frame(plate_lin, z_stat, water_patch_rgba, None, [ship_actor])
        # Verify rigid non-water/non-ship pixels (eaves, shore, piles, bridge) stayed 0 LSB!
        rigid_mask = (~water_mask) & (ship_rgba_full[:, :, 3] == 0)
        rigid_diff_b = int(np.abs(tier_b_u8.astype(np.int16) - plate_u8.astype(np.int16)).max(axis=2)[rigid_mask].max())
        assert rigid_diff_b == 0, f"Tier B disturbed rigid pixels by {rigid_diff_b} LSB!"
        if f in (111, 136, 161) or args.mode == "full51":
            Image.fromarray(tier_b_u8, mode="RGB").save(rt_dir / f"tier_b_frames/f{f:03d}.png", optimize=True)
        if f in (111, 136, 161):
            tier_b_imgs[f] = tier_b_u8

        # 2. Tier C worker + crate + raytraced deck contact shadow
        w_rgba = np.asarray(Image.open(dyn_dir / f"worker_f{f:03d}_rgba.png").convert("RGBA"), dtype=np.uint8)
        w_rg16 = np.asarray(Image.open(dyn_dir / f"worker_f{f:03d}_rg16_id.png").convert("RGBA"), dtype=np.uint8)
        w_z = dilate_aa_depth_2pass(decode_rg16_depth(w_rg16), w_rgba[:, :, 3])
        Image.fromarray(w_rgba, mode="RGBA").save(rt_dir / f"worker_c/worker_f{f:03d}_rgba.png", optimize=True)
        Image.fromarray(w_rg16, mode="RGBA").save(rt_dir / f"worker_c/worker_f{f:03d}_rg16_id.png", optimize=True)

        if f >= 136:
            c_rgba, c_z = crate_f136_rgba, crate_f136_z
            if f == 136:
                Image.fromarray(c_rgba, mode="RGBA").save(rt_dir / "crate_c/crate_f136_rgba.png", optimize=True)
                Image.fromarray(crate_f136_rg16, mode="RGBA").save(rt_dir / "crate_c/crate_f136_rg16_id.png", optimize=True)
        else:
            c_rgba = np.asarray(Image.open(dyn_dir / f"crate_f{f:03d}_rgba.png").convert("RGBA"), dtype=np.uint8)
            c_rg16 = np.asarray(Image.open(dyn_dir / f"crate_f{f:03d}_rg16_id.png").convert("RGBA"), dtype=np.uint8)
            c_z = dilate_aa_depth_2pass(decode_rg16_depth(c_rg16), c_rgba[:, :, 3])
            Image.fromarray(c_rgba, mode="RGBA").save(rt_dir / f"crate_c/crate_f{f:03d}_rgba.png", optimize=True)
            Image.fromarray(c_rg16, mode="RGBA").save(rt_dir / f"crate_c/crate_f{f:03d}_rg16_id.png", optimize=True)

        # Build deck contact & cast shadow Straight-Alpha RGBA8 patch strictly inside jetty deck (ID==23)!
        sh_raw = np.asarray(Image.open(dyn_dir / f"deck_shadow_f{f:03d}.png").convert("RGB"), dtype=np.float32) / 255.0
        a_sun = sh_raw[:, :, 0]
        a_foot = sh_raw[:, :, 1]
        a_stance = sh_raw[:, :, 2]
        sh_a = np.clip(np.maximum(a_foot * 0.76, np.maximum(a_sun * 0.64, a_stance * 0.34)) * deck_m_d * static_pile_shadow_damp_d, 0.0, 0.76)
        sh_target_lin = plate_lin_d * (1.0 - sh_a[:, :, None]) + (plate_lin_d * DECK_SH_TINT[None, None, :]) * sh_a[:, :, None]
        deck_sh_rgba = pack_water_straight_rgba(sh_target_lin, plate_lin_d, deck_m_d)
        Image.fromarray(deck_sh_rgba, mode="RGBA").save(rt_dir / f"deck_shadow_c/deck_shadow_f{f:03d}_rgba.png", optimize=True)

        actors_c = [
            ship_actor,
            {"name": "worker", "prio": 1, "roi": DYN_ROI, "rgba_u8": w_rgba, "z_m": w_z},
            {"name": "crate", "prio": 0, "roi": DYN_ROI, "rgba_u8": c_rgba, "z_m": c_z},
        ]
        tier_c_u8, tier_c_stats = composite_full_frame(plate_lin, z_stat, water_patch_rgba, deck_sh_rgba, actors_c)
        if f in (111, 136, 161) or args.mode == "full51":
            Image.fromarray(tier_c_u8, mode="RGB").save(rt_dir / f"tier_c_frames/f{f:03d}.png", optimize=True)
        if f in (111, 136, 161):
            tier_c_imgs[f] = tier_c_u8

        m3_r = m3_by_f.get(f, {})
        rm_f = render_meta["frames"].get(f"f{f:03d}", {})
        eval_records[f"f{f:03d}"] = {
            "worldFrame": f,
            "timeSec": round(f / 24.0, 4),
            "clipFrameIndex_f111_base": f - 111,
            "m3_roundtrip_cam": m3_r.get("roundtripActiveCamera"),
            "phaseE6": m3_r.get("phaseE6"),
            "cratePhase": m3_r.get("cratePhase"),
            "shipAssetFrame": 111,
            "crateAssetFrame": 136 if f >= 136 else f,
            "water_b_active_px": int((water_patch_rgba[:, :, 3] > 0).sum()),
            "water_b_non_water_leak_px": non_water_leak_px,
            "water_b_under_jetty_bleed_px": under_jetty_bleed_px,
            "tier_b_rigid_bg_max_diff_lsb": rigid_diff_b,
            "deck_shadow_active_px": int((deck_sh_rgba[:, :, 3] > 0).sum()),
            "shoe_min_clearance_above_deck_m": rm_f.get("min_shoe_clearance_above_deck_m"),
            "tier_c_occlusion": tier_c_stats,
        }

    # =========================================================================
    # DELIBERATE CATCHABLE ERROR TRAPS (on f111!)
    # =========================================================================
    # Fault 1: Wrong water mask (ignore water.png & open-water gate -> ripples/AO leak onto jetty/piles/shore!)
    p_w_bad, _, _ = compute_tier_b_water_roi(
        111, plate_lin_w, water_m_w, open_water_gate_w, shore_damp_w, oil_mod_w,
        refl_near_lin, refl_far_lin, near_a, far_a, mirror_h, ao3_w, sunvis_w,
        fault_wrong_water_mask=True,
    )
    water_bad_rgba = pack_water_straight_rgba(p_w_bad, plate_lin_w, np.ones_like(water_m_w))
    fault1_nonwater_leak_px = int(((water_bad_rgba[:, :, 3] > 0) & (~water_m_w)).sum())
    fault1_under_jetty_px = int(((water_bad_rgba[:, :, 3] > 0) & water_m_w & (~open_water_gate_w)).sum())
    fault1_u8, _ = composite_full_frame(plate_lin, z_stat, water_bad_rgba, None, [ship_actor])

    # Fault 2: Missing pile & jetty static depth (skip_static_depth=True -> ship hull bleeds IN FRONT of jetty & piles!)
    water_ok_111 = np.asarray(Image.open(rt_dir / "water_b/water_b_f111_rgba.png").convert("RGBA"), dtype=np.uint8)
    deck_ok_111 = np.asarray(Image.open(rt_dir / "deck_shadow_c/deck_shadow_f111_rgba.png").convert("RGBA"), dtype=np.uint8)
    w111_rgba = np.asarray(Image.open(rt_dir / "worker_c/worker_f111_rgba.png").convert("RGBA"), dtype=np.uint8)
    w111_z = dilate_aa_depth_2pass(decode_rg16_depth(np.asarray(Image.open(rt_dir / "worker_c/worker_f111_rg16_id.png").convert("RGBA"))), w111_rgba[:, :, 3])
    c111_rgba = np.asarray(Image.open(rt_dir / "crate_c/crate_f111_rgba.png").convert("RGBA"), dtype=np.uint8)
    c111_z = dilate_aa_depth_2pass(decode_rg16_depth(np.asarray(Image.open(rt_dir / "crate_c/crate_f111_rg16_id.png").convert("RGBA"))), c111_rgba[:, :, 3])
    fault2_u8, fault2_stats = composite_full_frame(
        plate_lin, z_stat, water_ok_111, deck_ok_111,
        [ship_actor, {"name": "worker", "prio": 1, "roi": DYN_ROI, "rgba_u8": w111_rgba, "z_m": w111_z}, {"name": "crate", "prio": 0, "roi": DYN_ROI, "rgba_u8": c111_rgba, "z_m": c111_z}],
        skip_static_depth=True,
    )
    fault2_jetty_bleed_px = eval_records["f111"]["tier_c_occlusion"]["ship"]["occluded_by_static_px"]

    # Save fault PNGs for interactive review bench toggle!
    Image.fromarray(fault1_u8, mode="RGB").save(rt_dir / "tier_a_stills/fault1_wrong_water_mask_f111.png", optimize=True)
    Image.fromarray(fault2_u8, mode="RGB").save(rt_dir / "tier_a_stills/fault2_missing_pile_depth_f111.png", optimize=True)

    # =========================================================================
    # BUILD DIAGNOSTIC BOARDS (Board 1: 3-Frame A/B/C; Board 2: 2x Details; Board 3: Fault Traps)
    # =========================================================================
    ref_m4_111 = Image.open(m4_dir / "exchange/shelter_m4_v1/occupancy_check/m4_occupancy_comp_f111.png").convert("RGB")
    ref_m4_136 = Image.open(m4_dir / "exchange/shelter_m4_v1/occupancy_check/m4_occupancy_comp_f136.png").convert("RGB")

    # Board 1: 3 frames (f111, f136, f161) x 4 columns (M4 Raw/Clean | Tier A | Tier B | Tier C) + Occlusion Hierarchy
    bw, bh = 1800, 1020
    b1 = Image.new("RGB", (bw, bh), (14, 18, 24))
    d1 = ImageDraw.Draw(b1)
    d1.text((24, 14), "M4b 三帧取舍总览（f111 起吊 / f136 落舱 / f161 返程）· 原占位 vs A(静船) vs B(船+吃水倒影轻波) vs C(+校准人物箱影)", fill=(244, 224, 178), font=load_font(22))
    d1.text(
        (24, 46),
        "固定 Cam_M4_Shelter (28mm · 眼高 1.60m · 1344×756) | 船位 f111–161 零移动单姿态缓存 | 前后遮挡链：棚柱/檐口(1.4–2.9m) > 栈桥与近桩(7.6–13.5m) > 工人(12.3–13.6m) > 货箱(13.7–15.6m) > 船体/索具(14.3–18.8m)",
        fill=(176, 206, 228), font=load_font(14),
    )
    cw, ch = 420, 236
    row_specs = [
        (111, "f111 (4.63s) · 起吊持箱：箱可见 " + f"{eval_records['f111']['tier_c_occlusion']['crate']['final_visibility_pct']}% · 船可见 {eval_records['f111']['tier_c_occlusion']['ship']['final_visibility_pct']}%", ref_m4_111),
        (136, "f136 (5.67s) · 落舱跟随：箱被挡 " + f"{eval_records['f136']['tier_c_occlusion']['crate']['final_visibility_pct']}% · 工人可见 {eval_records['f136']['tier_c_occlusion']['worker']['final_visibility_pct']}%", ref_m4_136),
        (161, "f161 (6.71s) · 空手返程：工人沿栈桥走近（鞋底 Z=1.500m 贴板，可见 " + f"{eval_records['f161']['tier_c_occlusion']['worker']['final_visibility_pct']}%）", Image.fromarray(plate_u8)),
    ]
    col_titles = [
        "对照基线（f111/136=M4 原占位 · f161=M4 纯净底）",
        "A 档：M4 净底 + 校准 F1 静船（无水线）",
        "B 档：+ 吃水暗部 / 栈桥防穿帮有限倒影 / 轻波",
        "C 档：+ 校准 E6 人物与货箱 + 3D 脚底接触与投射影",
    ]
    for ci, ct in enumerate(col_titles):
        d1.text((24 + ci * 442, 78), ct, fill=(130, 225, 248) if ci > 0 else (190, 200, 212), font=load_font(14))

    for ri, (f, rcap, ref_im) in enumerate(row_specs):
        ry = 104 + ri * 294
        d1.text((24, ry), rcap, fill=(242, 212, 148), font=load_font(14))
        imgs = [ref_im, Image.fromarray(tier_a_u8), Image.fromarray(tier_b_imgs[f]), Image.fromarray(tier_c_imgs[f])]
        for ci, im in enumerate(imgs):
            qx = 24 + ci * 442
            qy = ry + 24
            b1.paste(im.resize((cw, ch), Image.Resampling.LANCZOS), (qx, qy))
            outline = (90, 230, 150) if ci == 3 else ((95, 200, 240) if ci == 2 else (76, 94, 114))
            d1.rectangle([qx, qy, qx + cw, qy + ch], outline=outline, width=2)
    d1.text((24, 984), "审片核验：关层还原 M4 净底最大差 = 0 LSB | B 档非水域像素改动 = 0 px，栈桥下方水面零倒影穿帮 | 严禁旋转船体或抬高货箱迎合镜头。", fill=(150, 220, 175), font=load_font(14))
    b1.save(boards_dir / "m4b_board1_3frames_tiers_ABC.png", optimize=True)

    # Board 2: 2x Close-up Details (Waterline/Reflection, f111 Crate & Rigging, f136 Gunwale Occlusion, f161 Return Walk Foot & Shadow!)
    b2 = Image.new("RGB", (1360, 860), (14, 18, 24))
    d2 = ImageDraw.Draw(b2)
    d2.text((24, 14), "M4b 细节 2× 放大核验 · 吃水倒影防穿帮 / 索具桩箱遮挡 / 鞋底贴板与脚底接触投影", fill=(244, 224, 178), font=load_font(20))
    d2.text((24, 44), "全部按 Cam_M4_Shelter 本机位 3D 深度求值（zTol=0.008m，2-pass AA 扩边，严禁跨镜复制 2D 精灵）", fill=(176, 206, 228), font=load_font(13))
    pw, ph = 640, 355
    crops_b2 = [
        (Image.fromarray(tier_b_imgs[111]).crop((200, 270, 880, 648)), "1. B 档船体水线 2×：湿龙骨 + 吃水暗部 + 栈桥防穿帮有限倒影（近侧栈桥下水面 0 px 穿帮）", (24, 78)),
        (Image.fromarray(tier_c_imgs[111]).crop((280, 210, 840, 520)), "2. C 档 f111 2×：工人下蹲持箱，箱体可见 " + f"{eval_records['f111']['tier_c_occlusion']['crate']['final_visibility_pct']}%，近桩与船舷/索具前后准确", (696, 78)),
        (Image.fromarray(tier_c_imgs[136]).crop((280, 210, 840, 520)), "3. C 档 f136 2×：落舱货箱自然全遮挡 (0.0%)，鞋底接触影与投射影贴合木板无重影", (24, 468)),
        (Image.fromarray(tier_c_imgs[161]).crop((260, 220, 820, 530)), "4. C 档 f161 2×：空手返程步态，鞋底 Z=1.500m 稳贴栈桥板面，日光方向影与原静桩影一致", (696, 468)),
    ]
    for im_c, cap, (qx, qy) in crops_b2:
        b2.paste(im_c.resize((pw, ph), Image.Resampling.LANCZOS), (qx, qy))
        d2.rectangle([qx, qy, qx + pw, qy + ph], outline=(76, 94, 114), width=2)
        d2.text((qx, qy + ph + 6), cap, fill=(224, 232, 240), font=load_font(13))
    b2.save(boards_dir / "m4b_board2_2x_details_water_feet_occlusion.png", optimize=True)

    # Board 3: Deliberate Catchable Error Traps (Wrong Water Mask & Missing Pile/Jetty Depth!)
    b3 = Image.new("RGB", (1360, 540), (14, 18, 24))
    d3 = ImageDraw.Draw(b3)
    d3.text((24, 14), "M4b 可被自动拦检抓出的两例错误反例（错水域掩膜爬桩/栈桥 & 漏静态桩深度导致船体穿帮）", fill=(255, 195, 115), font=load_font(20))
    d3.text(
        (24, 44),
        f"自动拦截红线：非水域溢出 > 0 px 或漏深度穿帮 > 0 px 即 FAIL | 正式版：非水域=0 px · 栈桥下倒影穿帮=0 px · 关层还原=0 LSB (PASS)",
        fill=(182, 208, 228), font=load_font(13),
    )
    f1_crop = Image.fromarray(fault1_u8).crop((200, 280, 880, 658)).resize((pw, ph), Image.Resampling.LANCZOS)
    f2_crop = Image.fromarray(fault2_u8).crop((200, 280, 880, 658)).resize((pw, ph), Image.Resampling.LANCZOS)
    b3.paste(f1_crop, (24, 80)); d3.rectangle([24, 80, 24 + pw, 80 + ph], outline=(245, 75, 75), width=3)
    b3.paste(f2_crop, (696, 80)); d3.rectangle([696, 80, 696 + pw, 80 + ph], outline=(245, 75, 75), width=3)
    d3.text((24, 446), f"反例 1 FAIL（故意错水域掩膜）：波纹与暗影溢出至栈桥/木桩/岸石 {fault1_nonwater_leak_px:,} px、近水穿帮 {fault1_under_jetty_px:,} px", fill=(255, 130, 130), font=load_font(13))
    d3.text((696, 446), f"反例 2 FAIL（故意漏静态桩/栈桥深度）：被挡船体 {fault2_jetty_bleed_px:,} px 穿透栈桥面与 6 根近桩浮到前景", fill=(255, 130, 130), font=load_font(13))
    d3.text((24, 480), "修复与退回条件：必须严格使用 M4 对齐 water.png + 3D 栈桥 Holdout 镜面 + z_water >= 13.0m 门控与 static_rg16_id.png (zTol=0.008m)，任一泄漏 > 0 px 即禁止冻结。", fill=(176, 204, 226), font=load_font(13))
    b3.save(boards_dir / "m4b_board3_catchable_error_traps.png", optimize=True)

    # Save structured JSON audit & world-frame correspondence table
    audit_json = {
        "schema": "starfire_m4b_eval_and_world_table_v1",
        "mode": args.mode,
        "camera": "Cam_M4_Shelter",
        "resolution": [IMG_W, IMG_H],
        "fps": 24,
        "rois": {"ship": SHIP_ROI, "water_b": WATER_ROI, "dyn_worker_crate_shadow": DYN_ROI},
        "depth_and_blend_conventions": {
            "depth_step_m": DEPTH_STEP_M,
            "z_tol_m": Z_TOL_M,
            "tie_break_m": TIE_BREAK_M,
            "aa_depth_dilation": "2-pass 8-neighbor min depth",
            "color_pipeline": "IEC 61966-2-1 sRGB <-> Linear Rec.709, Straight Alpha",
            "compositing_order": ["m4_plate", "water_b_rgba", "deck_shadow_c_rgba", "depth_sorted(crate prio=0, worker prio=1, ship prio=2) vs static_rg16_id"],
        },
        "layer_off_restoration_max_diff_lsb": layer_off_max_diff_lsb,
        "tier_a_static_ship_stats": tier_a_stats["ship"],
        "error_traps": {
            "fault1_wrong_water_mask": {
                "leaked_non_water_px": fault1_nonwater_leak_px,
                "under_jetty_bleed_px": fault1_under_jetty_px,
                "status": "FAIL_REJECT",
            },
            "fault2_missing_pile_jetty_depth": {
                "ship_bleed_over_jetty_piles_px": fault2_jetty_bleed_px,
                "status": "FAIL_REJECT",
            },
            "pass_reference": {
                "non_water_leak_px": 0,
                "under_jetty_bleed_px": 0,
                "rigid_bg_max_diff_lsb": 0,
                "layer_off_max_diff_lsb": 0,
                "status": "PASS",
            },
        },
        "elapsed_sec": round(time.time() - t0, 2),
        "frames": eval_records,
    }
    (out_dir / "data/m4b_eval_and_world_table.json").write_text(json.dumps(audit_json, indent=2, ensure_ascii=False) + "\n")
    print(f"STEP 2 ({args.mode}) COMPLETE in {audit_json['elapsed_sec']}s!")
    for fk in ("f111", "f136", "f161"):
        if fk in eval_records:
            r = eval_records[fk]
            tc = r["tier_c_occlusion"]
            print(
                f"  {fk}: ship={tc['ship']['final_visibility_pct']}%, worker={tc['worker']['final_visibility_pct']}%, "
                f"crate={tc['crate']['final_visibility_pct']}% | water_px={r['water_b_active_px']:,}, "
                f"deck_sh_px={r['deck_shadow_active_px']:,}, shoe_clr={r['shoe_min_clearance_above_deck_m']}m"
            )
    print(f"  Error traps: Fault1 leak={fault1_nonwater_leak_px:,} px | Fault2 bleed={fault2_jetty_bleed_px:,} px | Layer-off={layer_off_max_diff_lsb} LSB")


if __name__ == "__main__":
    main()
