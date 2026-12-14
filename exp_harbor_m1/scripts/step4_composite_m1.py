#!/usr/bin/env python3
"""
exp_harbor_m1 / scripts / step4_composite_m1.py
Runs under /usr/bin/python3 (numpy + PIL, zero hardcoded machine paths):
  /usr/bin/python3 exp_harbor_m1/scripts/step4_composite_m1.py \
    --out-dir /home/antigravity/starfire_harbor_m1/exp_harbor_m1 \
    --work-art-dir /home/antigravity/starfire_harbor_work_art/exp_harbor_work_art \
    --e2-dir /home/antigravity/starfire_ref_e2/exp_harbor_e2 \
    --e3-dir /home/antigravity/starfire_harbor_e5/exp_harbor_e3 \
    --e4-dir /home/antigravity/starfire_ref_e4/exp_harbor_e4 \
    --e5-dir /home/antigravity/starfire_harbor_e5/exp_harbor_e5

Performs full linear Rec.709 compositing for Cam_M1_Lookback (ZERO reuse of old-camera 2D layers):
  1. Packs compact new-camera T3 differential deck shadows (`layers/m1_dynamic/deck_A_T3_alpha/fNNN.png`)
     strictly inside `m1_static/receiver_deck.png & ~static_shadow_mask.png` (0 spill outside deck).
  2. Applies exact E4 V2 linear Rec.709 water reflection + 3-radius hull waterline contact AO strictly
     inside `m1_static/water.png` (0 spill outside water, 0 double-darkening of static shadows) ->
     packs compact standalone RGBA8 (`layers/m1_dynamic/water_V2_rgba/fNNN.png`).
  3. Composites linear Rec.709 per-pixel depth-sorted frames (`m1_plate` -> `deck_A_T3` -> `water_V2`
     -> depth-sorted ship/worker/crate vs `m1_static/static_rg16_id.png`, `zTol=0.008m`, 2-pass AA fringe)
     for all 109 frames (`f000, f030, f060..f164, f204, f239`), verifying `layer_off == 0` diff vs `m1_plate.png`!
  4. Saves unmarked keyframes (`qa/m1_final_keyframes/m1_final_fNNN.png`), temp MP4 frames
     (`data/_tmp_m1_comp/fNNN.png` + matching E0 frames `data/_tmp_e0_comp/fNNN.png` for the live-cut demo),
     AND builds the 6-keyframe Dual-Camera Comparison Board (`qa/boards/m1_step4_final_6keyframes_and_dual_compare.png`).
"""
import argparse
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

IMG_W, IMG_H = 1344, 756
DEPTH_STEP_M = 0.003
ZTOL_M = 0.008
DECK_TINT_T3 = np.array([0.30, 0.36, 0.42], dtype=np.float32)  # Exact E3 A_T3 cool slate shadow tint
DECK_STRENGTH = 0.52

FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def load_font(sz):
    for fp in FONT_CANDIDATES:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, sz)
            except Exception:
                pass
    return ImageFont.load_default()


# Exact IEC 61966-2-1 sRGB <-> Linear Rec.709 LUTs
_U8 = np.arange(256, dtype=np.float32) / 255.0
SRGB_TO_LIN_LUT = np.where(_U8 <= 0.04045, _U8 / 12.92, ((_U8 + 0.055) / 1.055) ** 2.4).astype(np.float32)


def srgb_u8_to_lin(arr_u8: np.ndarray) -> np.ndarray:
    return SRGB_TO_LIN_LUT[arr_u8]


def lin_to_srgb_u8(arr_lin: np.ndarray) -> np.ndarray:
    x = np.clip(arr_lin, 0.0, 1.0)
    s = np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(np.maximum(x, 1e-12), 1.0 / 2.4) - 0.055)
    return np.clip(np.rint(s * 255.0), 0, 255).astype(np.uint8)


def lin_luma(rgb_lin: np.ndarray) -> np.ndarray:
    return 0.2126 * rgb_lin[..., 0] + 0.7152 * rgb_lin[..., 1] + 0.0722 * rgb_lin[..., 2]


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / max(1e-6, e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def box_blur_1d_axis(arr: np.ndarray, radius: int, axis: int) -> np.ndarray:
    if radius <= 0:
        return arr
    k = 2 * radius + 1
    pw = [(0, 0)] * arr.ndim
    pw[axis] = (radius, radius)
    padded = np.pad(arr, pw, mode="edge")
    cs = np.cumsum(padded, axis=axis, dtype=np.float64)
    zsh = list(padded.shape)
    zsh[axis] = 1
    cs = np.concatenate([np.zeros(zsh, dtype=np.float64), cs], axis=axis)
    sh = [slice(None)] * arr.ndim
    sl = [slice(None)] * arr.ndim
    sh[axis] = slice(k, None)
    sl[axis] = slice(0, -k)
    return ((cs[tuple(sh)] - cs[tuple(sl)]) / float(k)).astype(np.float32)


def approx_gauss_blur(arr: np.ndarray, rx: int, ry: int) -> np.ndarray:
    out = arr
    if rx > 0:
        out = box_blur_1d_axis(box_blur_1d_axis(out, rx, axis=1), rx, axis=1)
    if ry > 0:
        out = box_blur_1d_axis(box_blur_1d_axis(out, ry, axis=0), ry, axis=0)
    return out


def sample_bilinear_roi(img: np.ndarray, sx: np.ndarray, sy: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    valid = (sx >= 0.0) & (sx <= w - 1.001) & (sy >= 0.0) & (sy <= h - 1.001)
    x0 = np.clip(np.floor(sx).astype(np.int32), 0, w - 2)
    y0 = np.clip(np.floor(sy).astype(np.int32), 0, h - 2)
    fx = np.clip(sx - x0, 0.0, 1.0).astype(np.float32)
    fy = np.clip(sy - y0, 0.0, 1.0).astype(np.float32)
    if img.ndim == 3:
        fx, fy, valid = fx[..., None], fy[..., None], valid[..., None]
    val = (img[y0, x0] * (1.0 - fx) + img[y0, x0 + 1] * fx) * (1.0 - fy) + (
        img[y0 + 1, x0] * (1.0 - fx) + img[y0 + 1, x0 + 1] * fx
    ) * fy
    return np.where(valid, val, 0.0).astype(np.float32)


def pure_distance_to_mask(mask_bool: np.ndarray, max_r: int = 18) -> np.ndarray:
    """Fast pure-numpy Euclidean distance (capped at max_r) from False pixels to nearest True pixel."""
    H, W = mask_bool.shape
    dist = np.where(mask_bool, 0.0, float(max_r)).astype(np.float32)
    offsets = []
    for dy in range(-max_r, max_r + 1):
        for dx in range(-max_r, max_r + 1):
            d = math.hypot(dx, dy)
            if 0.0 < d <= max_r:
                offsets.append((d, dy, dx))
    offsets.sort(key=lambda t: t[0])
    # Iteratively update non-mask pixels
    for d, dy, dx in offsets:
        y0s, y1s = max(0, -dy), min(H, H - dy)
        x0s, x1s = max(0, -dx), min(W, W - dx)
        y0d, y1d = max(0, dy), min(H, H + dy)
        x0d, x1d = max(0, dx), min(W, W + dx)
        hit = mask_bool[y0s:y1s, x0s:x1s]
        sub = dist[y0d:y1d, x0d:x1d]
        sub[hit & (d < sub)] = d
    return dist


def decode_rg16_depth(rg16_rgba: np.ndarray) -> np.ndarray:
    u16 = (rg16_rgba[..., 0].astype(np.uint16) << 8) | rg16_rgba[..., 1].astype(np.uint16)
    return np.where(u16 > 0, u16.astype(np.float32) * DEPTH_STEP_M, np.inf)


def fill_aa_fringe_depth(z_m: np.ndarray, alpha_u8: np.ndarray, passes: int = 2) -> np.ndarray:
    """2-pass 4-neighbor minimum valid depth dilation onto AA semi-transparent fringe pixels (matching E3/E5/replay)."""
    z = z_m.copy()
    for _ in range(passes):
        need = (alpha_u8 > 0) & (~np.isfinite(z))
        if not need.any():
            break
        zn = np.full_like(z, np.inf)
        zn[1:, :] = np.minimum(zn[1:, :], z[:-1, :])
        zn[:-1, :] = np.minimum(zn[:-1, :], z[1:, :])
        zn[:, 1:] = np.minimum(zn[:, 1:], z[:, :-1])
        zn[:, :-1] = np.minimum(zn[:, :-1], z[:, 1:])
        z = np.where(need & np.isfinite(zn), zn, z)
    return z


def paste_roi(arr_roi: np.ndarray, roi_xywh, full_shape, fill_val=0):
    x0, y0, rw, rh = roi_xywh
    out = np.full(full_shape, fill_val, dtype=arr_roi.dtype)
    out[y0 : y0 + rh, x0 : x0 + rw] = arr_roi[:rh, :rw]
    return out


def composite_depth_sorted_frame(
    plate_lin: np.ndarray,
    static_z_m: np.ndarray,
    deck_alpha_roi: np.ndarray,
    deck_roi,
    water_rgba_roi: np.ndarray,
    water_roi,
    actors: list[tuple[np.ndarray, np.ndarray, list[int]]],
    enable_deck=True,
    enable_water=True,
    enable_actors=(True, True, True),
) -> np.ndarray:
    """Exact linear Rec.709 per-pixel depth-sorted compositor matching browser Canvas2D + E3/E5."""
    out = plate_lin.copy()

    # 1. T3 Deck Shadow (strictly inside deck_roi)
    if enable_deck and deck_alpha_roi is not None:
        dx0, dy0, drw, drh = deck_roi
        a = (deck_alpha_roi[:drh, :drw].astype(np.float32) / 255.0)[..., None]
        sub = out[dy0 : dy0 + drh, dx0 : dx0 + drw]
        out[dy0 : dy0 + drh, dx0 : dx0 + drw] = sub * (1.0 - a) + (sub * DECK_TINT_T3[None, None, :]) * a

    # 2. New-camera E4 V2 Water Reflection + Contact AO (strictly inside water_roi)
    if enable_water and water_rgba_roi is not None:
        wx0, wy0, wrw, wrh = water_roi
        w_a = (water_rgba_roi[:wrh, :wrw, 3].astype(np.float32) / 255.0)[..., None]
        w_lin = srgb_u8_to_lin(water_rgba_roi[:wrh, :wrw, :3])
        sub = out[wy0 : wy0 + wrh, wx0 : wx0 + wrw]
        out[wy0 : wy0 + wrh, wx0 : wx0 + wrw] = sub * (1.0 - w_a) + w_lin * w_a

    # 3. Per-pixel depth-sorted dynamic actors (ship, worker, crate) against static_z_m (zTol = 0.008 m)
    # Build full-frame arrays for active actors only inside union bounding box for blazing speed!
    active_list = []
    for idx, (rgba_r, rg16_r, roi) in enumerate(actors):
        if enable_actors[idx] and rgba_r is not None:
            z_r = fill_aa_fringe_depth(decode_rg16_depth(rg16_r), rgba_r[..., 3], passes=2)
            active_list.append((rgba_r, z_r, roi))
    if not active_list:
        return lin_to_srgb_u8(out)

    ux0 = min(r[0] for _, _, r in active_list)
    uy0 = min(r[1] for _, _, r in active_list)
    ux1 = max(r[0] + r[2] for _, _, r in active_list)
    uy1 = max(r[1] + r[3] for _, _, r in active_list)
    uh, uw = uy1 - uy0, ux1 - ux0

    # Collect per-actor RGBA & Z in union ROI
    n_act = len(active_list)
    a_rgb = np.zeros((n_act, uh, uw, 3), dtype=np.float32)
    a_alp = np.zeros((n_act, uh, uw), dtype=np.float32)
    a_z = np.full((n_act, uh, uw), np.inf, dtype=np.float32)
    stat_z_u = static_z_m[uy0:uy1, ux0:ux1]

    for k, (rgba_r, z_r, roi) in enumerate(active_list):
        rx0, ry0, rrw, rrh = roi
        ox, oy = rx0 - ux0, ry0 - uy0
        sub_rgba = rgba_r[:rrh, :rrw]
        sub_z = z_r[:rrh, :rrw]
        vis = (sub_rgba[..., 3] > 0) & (sub_z <= stat_z_u[oy : oy + rrh, ox : ox + rrw] + ZTOL_M)
        a_rgb[k, oy : oy + rrh, ox : ox + rrw] = np.where(vis[..., None], srgb_u8_to_lin(sub_rgba[..., :3]), 0.0)
        a_alp[k, oy : oy + rrh, ox : ox + rrw] = np.where(vis, sub_rgba[..., 3].astype(np.float32) / 255.0, 0.0)
        a_z[k, oy : oy + rrh, ox : ox + rrw] = np.where(vis, sub_z, np.inf)

    # Back-to-front painter's sort by descending Z across the <=3 active actors per pixel!
    order = np.argsort(-a_z, axis=0)  # farthest first -> nearest last
    yy, xx = np.mgrid[0:uh, 0:uw]
    comp_u = out[uy0:uy1, ux0:ux1]
    for rank in range(n_act):
        idx_k = order[rank]
        al = a_alp[idx_k, yy, xx][..., None]
        rgb = a_rgb[idx_k, yy, xx]
        comp_u = comp_u * (1.0 - al) + rgb * al
    out[uy0:uy1, ux0:ux1] = comp_u
    return lin_to_srgb_u8(out)


def main():
    t0 = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--work-art-dir", type=Path, required=True)
    ap.add_argument("--e2-dir", type=Path, required=True)
    ap.add_argument("--e3-dir", type=Path, required=True)
    ap.add_argument("--e4-dir", type=Path, required=True)
    ap.add_argument("--e5-dir", type=Path, required=True)
    args = ap.parse_args()

    out_dir = args.out_dir.resolve()
    work_art = args.work_art_dir.resolve()
    e2_dir = args.e2_dir.resolve()
    e3_dir = args.e3_dir.resolve()
    e4_dir = args.e4_dir.resolve()
    e5_dir = args.e5_dir.resolve()

    st_dir = out_dir / "layers/m1_static"
    dyn_dir = out_dir / "layers/m1_dynamic"
    raw_w_dir = out_dir / "layers/m1_raw_water"
    raw_d_dir = out_dir / "layers/m1_raw_deck"
    deck_out_dir = dyn_dir / "deck_A_T3_alpha"
    water_out_dir = dyn_dir / "water_V2_rgba"
    kf_out_dir = out_dir / "qa/m1_final_keyframes"
    tmp_m1_dir = out_dir / "data/_tmp_m1_comp"
    tmp_e0_dir = out_dir / "data/_tmp_e0_comp"
    for d in (deck_out_dir, water_out_dir, kf_out_dir, tmp_m1_dir, tmp_e0_dir):
        d.mkdir(parents=True, exist_ok=True)

    manifest = json.loads((out_dir / "data/m1_dynamic_manifest.json").read_text())
    rois = manifest["roisTopLeftXYWH"]
    ship_roi, crate_roi, worker_roi, deck_roi, water_roi = (
        rois["ship"], rois["crate"], rois["worker"], rois["deck"], rois["water"]
    )
    dx0, dy0, drw, drh = deck_roi
    wx0, wy0, wrw, wrh = water_roi

    # 1. Load static M1 plate & 0-AA masks
    m1_plate_u8 = np.asarray(Image.open(st_dir / "m1_plate.png").convert("RGB"), dtype=np.uint8)
    m1_plate_lin = srgb_u8_to_lin(m1_plate_u8)
    m1_static_rg16 = np.asarray(Image.open(st_dir / "static_rg16_id.png").convert("RGBA"), dtype=np.uint8)
    m1_static_z = decode_rg16_depth(m1_static_rg16)
    m1_water_m = np.asarray(Image.open(st_dir / "water.png").convert("L"), dtype=np.uint8) > 127
    m1_shore_m = np.asarray(Image.open(st_dir / "shore_land.png").convert("L"), dtype=np.uint8) > 127
    m1_deck_m = np.asarray(Image.open(st_dir / "receiver_deck.png").convert("L"), dtype=np.uint8) > 127
    m1_stat_sh_m = np.asarray(Image.open(st_dir / "static_shadow_mask.png").convert("L"), dtype=np.uint8) > 127

    # Precompute shore distance field inside water_roi for gentle shore feathering (exact E4 method!)
    W_roi = m1_water_m[wy0 : wy0 + wrh, wx0 : wx0 + wrw]
    S_stat_w_roi = m1_stat_sh_m[wy0 : wy0 + wrh, wx0 : wx0 + wrw]
    shore_roi_m = m1_shore_m[wy0 : wy0 + wrh, wx0 : wx0 + wrw]
    dist_shore_roi = pure_distance_to_mask(shore_roi_m, max_r=16)
    shore_damp_roi = smoothstep(1.5, 12.0, dist_shore_roi).astype(np.float32)

    P_w_lin = m1_plate_lin[wy0 : wy0 + wrh, wx0 : wx0 + wrw]
    med_wy = float(np.median(lin_luma(P_w_lin)[W_roi])) if W_roi.any() else 0.18
    oil_stroke_mod = np.clip(lin_luma(P_w_lin) / max(1e-4, med_wy), 0.62, 1.38).astype(np.float32)
    yy_roi, xx_roi = np.mgrid[0:wrh, 0:wrw].astype(np.float32)
    u_roi = xx_roi + wx0
    v_roi = yy_roi + wy0

    # 2. Precompute R0 static deck irradiance for T3 differential shadows
    D_roi_mask = m1_deck_m[dy0 : dy0 + drh, dx0 : dx0 + drw]
    S_stat_d_roi = m1_stat_sh_m[dy0 : dy0 + drh, dx0 : dx0 + drw]
    deck_eligible = D_roi_mask & (~S_stat_d_roi)
    r0_deck = np.asarray(Image.open(raw_d_dir / "R0.png").convert("L"), dtype=np.float32)[:drh, :drw] / 255.0

    # Cache preprocessed raw water passes per unique ship pose
    water_pass_cache = {}

    def get_water_pass(ship_af: int):
        if ship_af in water_pass_cache:
            return water_pass_cache[ship_af]
        m_rgba = np.asarray(Image.open(raw_w_dir / "ship_mirror_rgba" / f"f{ship_af:03d}.png").convert("RGBA"), dtype=np.uint8)[:wrh, :wrw]
        h_rgba = np.asarray(Image.open(raw_w_dir / "ship_mirror_height" / f"f{ship_af:03d}.png").convert("RGBA"), dtype=np.uint8)[:wrh, :wrw]
        ao_rgb = np.asarray(Image.open(raw_w_dir / "ship_water_contact_ao" / f"f{ship_af:03d}.png").convert("RGB"), dtype=np.uint8)[:wrh, :wrw]
        sv_u8 = np.asarray(Image.open(raw_w_dir / "ship_water_sunvis" / f"f{ship_af:03d}.png").convert("L"), dtype=np.uint8)[:wrh, :wrw]

        h_a_f = h_rgba[..., 3].astype(np.float32) / 255.0
        m_a = (m_rgba[..., 3].astype(np.float32) / 255.0) * h_a_f
        m_lin = srgb_u8_to_lin(m_rgba[..., :3])
        m_pre = m_lin * m_a[..., None]

        h_m = np.where(h_rgba[..., 3] > 0, (h_rgba[..., 0].astype(np.float32) / 255.0) * 6.5, 6.5)
        h_m_s = approx_gauss_blur(h_m, rx=2, ry=1)
        near_pre = approx_gauss_blur(m_pre, rx=1, ry=1)
        near_a = approx_gauss_blur(m_a, rx=1, ry=1)
        far_pre = approx_gauss_blur(m_pre, rx=4, ry=2)
        far_a = approx_gauss_blur(m_a, rx=4, ry=2)
        t_h = smoothstep(0.20, 1.60, h_m_s)
        blend_pre = near_pre * (1.0 - t_h[..., None]) + far_pre * t_h[..., None]
        blend_a = near_a * (1.0 - t_h) + far_a * t_h

        ao_short = approx_gauss_blur(ao_rgb[..., 0].astype(np.float32) / 255.0, rx=1, ry=1)
        ao_med = approx_gauss_blur(ao_rgb[..., 1].astype(np.float32) / 255.0, rx=2, ry=2)
        ao_seam = approx_gauss_blur(ao_rgb[..., 2].astype(np.float32) / 255.0, rx=1, ry=1)
        sun_vis = approx_gauss_blur(sv_u8.astype(np.float32) / 255.0, rx=2, ry=1)
        water_pass_cache[ship_af] = (blend_pre, blend_a, h_m_s, ao_short, ao_med, ao_seam, sun_vis)
        return water_pass_cache[ship_af]

    def pack_water_v2_rgba(f: int, ship_af: int) -> np.ndarray:
        blend_pre, blend_a, h_m, ao_short, ao_med, ao_seam, sun_vis = get_water_pass(ship_af)
        t_sec = f / 24.0
        wave_x = 0.62 * np.sin(v_roi * 0.28 + t_sec * 2.10 + u_roi * 0.025) + 0.38 * np.sin(v_roi * 0.54 - t_sec * 1.45 + u_roi * 0.055)
        wave_y = np.sin(u_roi * 0.08 + v_roi * 0.20 + t_sec * 1.55)
        amp_x = 0.16 + 2.4 * smoothstep(0.08, 1.45, h_m) + 1.8 * smoothstep(1.45, 4.00, h_m)
        amp_y = 0.35 * smoothstep(0.12, 1.55, h_m)

        sx = xx_roi + wave_x * amp_x
        sy = yy_roi + wave_y * amp_y
        r_pre = sample_bilinear_roi(blend_pre, sx, sy)
        r_a = np.clip(sample_bilinear_roi(blend_a, sx, sy), 0.0, 1.0)
        r_h = sample_bilinear_roi(h_m, sx, sy)
        r_rgb = r_pre / np.maximum(r_a[..., None], 1e-4)

        atten_h = np.exp(-r_h / 1.65) * (1.0 - 0.50 * smoothstep(1.20, 3.80, r_h))
        refl_tint = np.array([0.52, 0.60, 0.52], dtype=np.float32)
        refl_col = r_rgb * refl_tint[None, None, :] * (0.80 + 0.20 * oil_stroke_mod[..., None])

        w_refl = (
            W_roi.astype(np.float32) * r_a * 0.48 * atten_h * shore_damp_roi
            * (1.0 - 0.35 * S_stat_w_roi.astype(np.float32))
            * (0.80 + 0.20 * oil_stroke_mod)
        )
        w_refl = np.clip(w_refl, 0.0, 0.50)
        P_v1 = P_w_lin * (1.0 - w_refl[..., None]) + refl_col * w_refl[..., None]

        occ_seam = np.clip((1.0 - ao_seam) * 1.25, 0.0, 1.0)
        occ_collar = np.clip((1.0 - ao_short) * 1.18, 0.0, 1.0)
        occ_belly = np.clip((1.0 - ao_med) * 0.92, 0.0, 1.0)
        hull_prox = smoothstep(0.06, 0.42, 1.0 - ao_med)
        occ_sun = (1.0 - sun_vis) * hull_prox
        d_ao = np.clip(0.54 * occ_seam + 0.36 * occ_collar + 0.14 * occ_belly + 0.22 * occ_sun, 0.0, 0.74)
        d_ao = d_ao * W_roi.astype(np.float32) * shore_damp_roi * (1.0 - 0.85 * S_stat_w_roi.astype(np.float32))
        dark_mul = np.array([0.14, 0.22, 0.20], dtype=np.float32)[None, None, :]
        P_v2 = P_v1 * (1.0 - d_ao[..., None]) + (P_v1 * dark_mul) * d_ao[..., None]

        # Pack exact standalone RGBA8 strictly inside W_roi (exact E4 linear solve!)
        eff_a = np.where(W_roi, np.clip(1.0 - (1.0 - w_refl) * (1.0 - d_ao), 0.0, 1.0), 0.0).astype(np.float32)
        a_u8 = np.clip(np.rint(eff_a * 255.0), 0, 255).astype(np.uint8)
        a_q = a_u8.astype(np.float32) / 255.0
        active = a_u8 > 0
        c_lin = np.zeros_like(P_v2, dtype=np.float32)
        c_raw = (P_v2 - P_w_lin * (1.0 - a_q[..., None])) / np.maximum(a_q[..., None], 1e-4)
        c_lin[active] = np.clip(c_raw[active], 0.0, 1.0)
        rgba = np.zeros((wrh, wrw, 4), dtype=np.uint8)
        rgba[..., :3] = lin_to_srgb_u8(c_lin)
        rgba[..., 3] = a_u8
        rgba[~active] = 0
        return rgba

    # 3. Process all 109 M1 frames!
    keyframes_save = {0, 30, 60, 92, 120, 121, 130, 136, 156, 204, 239}
    ship_cache, crate_cache = {}, {}
    water_leak_max = 0
    deck_leak_max = 0
    water_active_px_f92 = 0
    deck_active_px_f120 = 0

    frame_keys = sorted(manifest["frames"].keys())
    for fk in frame_keys:
        rec = manifest["frames"][fk]
        f = rec["frame"]
        saf = rec["shipAssetFrame"]
        caf = rec["crateAssetFrame"]

        # Pack T3 deck shadow alpha
        r1_deck = np.asarray(Image.open(raw_d_dir / "R1" / f"f{f:03d}.png").convert("L"), dtype=np.float32)[:drh, :drw] / 255.0
        ratio = np.where(r0_deck > 0.08, np.clip(r1_deck / np.maximum(r0_deck, 1e-4), 0.0, 1.0), 1.0)
        raw_occ = np.clip((1.0 - ratio) * 1.15, 0.0, 1.0)
        raw_occ = approx_gauss_blur(raw_occ, rx=1, ry=1)
        deck_a_f = np.where(deck_eligible, np.clip(raw_occ * DECK_STRENGTH, 0.0, 0.56), 0.0)
        deck_a_u8 = np.clip(np.rint(deck_a_f * 255.0), 0, 255).astype(np.uint8)
        deck_a_u8[deck_a_u8 < 3] = 0
        deck_leak_max = max(deck_leak_max, int(np.sum((deck_a_u8 > 0) & (~D_roi_mask))))
        if f == 120:
            deck_active_px_f120 = int(np.sum(deck_a_u8 > 0))
        Image.fromarray(deck_a_u8, mode="L").save(deck_out_dir / f"f{f:03d}.png", compress_level=6)

        # Pack E4 V2 water reflection + contact AO
        water_rgba = pack_water_v2_rgba(f, saf)
        water_leak_max = max(water_leak_max, int(np.sum((water_rgba[..., 3] > 0) & (~W_roi))))
        if f == 92:
            water_active_px_f92 = int(np.sum(water_rgba[..., 3] > 0))
        Image.fromarray(water_rgba, mode="RGBA").save(water_out_dir / f"f{f:03d}.png", compress_level=6)

        # Load deduplicated actors
        if saf not in ship_cache:
            ship_cache[saf] = (
                np.asarray(Image.open(dyn_dir / "ship_rgba" / f"f{saf:03d}.png").convert("RGBA"), dtype=np.uint8),
                np.asarray(Image.open(dyn_dir / "ship_rg16" / f"f{saf:03d}.png").convert("RGBA"), dtype=np.uint8),
            )
        if caf not in crate_cache:
            crate_cache[caf] = (
                np.asarray(Image.open(dyn_dir / "crate_rgba" / f"f{caf:03d}.png").convert("RGBA"), dtype=np.uint8),
                np.asarray(Image.open(dyn_dir / "crate_rg16" / f"f{caf:03d}.png").convert("RGBA"), dtype=np.uint8),
            )
        w_rgba = np.asarray(Image.open(dyn_dir / "worker_rgba" / f"f{f:03d}.png").convert("RGBA"), dtype=np.uint8)
        w_rg16 = np.asarray(Image.open(dyn_dir / "worker_rg16" / f"f{f:03d}.png").convert("RGBA"), dtype=np.uint8)

        comp_u8 = composite_depth_sorted_frame(
            m1_plate_lin,
            m1_static_z,
            deck_a_u8,
            deck_roi,
            water_rgba,
            water_roi,
            [
                (ship_cache[saf][0], ship_cache[saf][1], ship_roi),
                (w_rgba, w_rg16, worker_roi),
                (crate_cache[caf][0], crate_cache[caf][1], crate_roi),
            ],
        )
        Image.fromarray(comp_u8, mode="RGB").save(tmp_m1_dir / f"f{f:03d}.png", compress_level=2)
        if f in keyframes_save:
            Image.fromarray(comp_u8, mode="RGB").save(kf_out_dir / f"m1_final_f{f:03d}.png", optimize=True)

    # Verify strict Layer-Off exact 0-diff vs m1_plate.png!
    layer_off_u8 = composite_depth_sorted_frame(
        m1_plate_lin, m1_static_z, None, deck_roi, None, water_roi, [],
        enable_deck=False, enable_water=False, enable_actors=(False, False, False),
    )
    layer_off_max_diff = int(np.max(np.abs(layer_off_u8.astype(np.int16) - m1_plate_u8.astype(np.int16))))
    assert layer_off_max_diff == 0, f"Layer-off parity failed! max_diff={layer_off_max_diff}"

    # 4. Also composite matching Cam_E0_Work frames (from read-only E2/E3/E4/E5 layers) for f060..f164 + keyframes
    #    so we can produce BOTH the 6-keyframe Dual-Camera Comparison Board AND the Live Round-Trip Cut MP4!
    e0_plate_u8 = np.asarray(Image.open(work_art / "exchange/plate_v1/plate.png").convert("RGB"), dtype=np.uint8)
    e0_plate_lin = srgb_u8_to_lin(e0_plate_u8)
    e0_stat_rg16 = np.asarray(Image.open(e3_dir / "data/rg16_depth/static_rg16_id.png").convert("RGBA"), dtype=np.uint8)
    e0_stat_z = decode_rg16_depth(e0_stat_rg16)
    e2_man = json.loads((e2_dir / "exchange/e2_v1/layers/layers_manifest.json").read_text())
    e5_man = json.loads((e5_dir / "exchange/worker_e5_v1/worker_e5_manifest.json").read_text())
    e0_water_roi = [210, 320, 520, 420]

    # Copy/stage compact Cam_E0_Work layers for our 109 sync frames into replay/work_e0_layers/ so replay is 100% standalone!
    e0_stage = out_dir / "replay/work_e0_layers"
    for sub in ("ship_rgba", "ship_rg16", "crate_rgba", "crate_rg16", "worker_rgba", "worker_rg16", "water_V2_rgba", "deck_A_T3_alpha"):
        (e0_stage / sub).mkdir(parents=True, exist_ok=True)
    import shutil
    shutil.copy2(e3_dir / "data/rg16_depth/static_rg16_id.png", e0_stage / "static_rg16_id.png")

    def u16_depth_to_rg16(u16_path: Path, oid_val: int, dst_path: Path):
        if dst_path.exists():
            return np.asarray(Image.open(dst_path).convert("RGBA"), dtype=np.uint8)
        u16 = np.asarray(Image.open(u16_path), dtype=np.uint16)
        out_rg = np.zeros((u16.shape[0], u16.shape[1], 4), dtype=np.uint8)
        out_rg[..., 0] = (u16 >> 8).astype(np.uint8)
        out_rg[..., 1] = (u16 & 0xFF).astype(np.uint8)
        out_rg[..., 2] = np.where(u16 > 0, oid_val, 0).astype(np.uint8)
        out_rg[..., 3] = np.where(u16 > 0, 255, 0).astype(np.uint8)
        Image.fromarray(out_rg, mode="RGBA").save(dst_path, compress_level=6)
        return out_rg

    e0_ship_c, e0_crate_c = {}, {}
    e0_water_dir = e4_dir / "layers/e4_replay/water_V2_rgba"
    e5_v1_dir = e5_dir / "exchange/worker_e5_v1"

    e0_kf_imgs = {}
    e0_frames_meta = {}
    for fk in frame_keys:
        rec = manifest["frames"][fk]
        f = rec["frame"]
        e2f = e2_man["frames"][str(f)]
        e5f = e5_man["frames"][f"{f:03d}"]
        saf = int(e2f["ship"]["assetFrameIndex"])
        caf = int(e2f["crate"]["assetFrameIndex"])
        s_roi = e2f["ship"]["roi"]
        c_roi = e2f["crate"]["roi"]
        w_roi = e5f["workerRoi"]
        d_roi = e5f["deckShadowRoi"]

        if saf not in e0_ship_c:
            sr_src = e3_dir / "layers/foreground_e3/ship_f1_rgba" / f"f{saf:03d}.png"
            srg_src = e3_dir / "data/rg16_depth/ship" / f"f{saf:03d}.png"
            shutil.copy2(sr_src, e0_stage / "ship_rgba" / f"f{saf:03d}.png")
            shutil.copy2(srg_src, e0_stage / "ship_rg16" / f"f{saf:03d}.png")
            e0_ship_c[saf] = (
                np.asarray(Image.open(sr_src).convert("RGBA"), dtype=np.uint8),
                np.asarray(Image.open(srg_src).convert("RGBA"), dtype=np.uint8),
            )
        if caf not in e0_crate_c:
            cr_src = e3_dir / "layers/foreground_e3/crate_painterly_rgba" / f"f{caf:03d}.png"
            crg_src = e3_dir / "data/rg16_depth/crate" / f"f{caf:03d}.png"
            shutil.copy2(cr_src, e0_stage / "crate_rgba" / f"f{caf:03d}.png")
            shutil.copy2(crg_src, e0_stage / "crate_rg16" / f"f{caf:03d}.png")
            e0_crate_c[caf] = (
                np.asarray(Image.open(cr_src).convert("RGBA"), dtype=np.uint8),
                np.asarray(Image.open(crg_src).convert("RGBA"), dtype=np.uint8),
            )

        w_src = e5_v1_dir / e5f["rgbaPath"]
        w_rg_src = e5_v1_dir / e5f["rg16IdPath"]
        shutil.copy2(w_src, e0_stage / "worker_rgba" / f"f{f:03d}.png")
        shutil.copy2(w_rg_src, e0_stage / "worker_rg16" / f"f{f:03d}.png")
        ew_rgba = np.asarray(Image.open(w_src).convert("RGBA"), dtype=np.uint8)
        ew_rg16 = np.asarray(Image.open(w_rg_src).convert("RGBA"), dtype=np.uint8)

        d_src = e5_v1_dir / e5f["deckShadowAlphaPath"]
        shutil.copy2(d_src, e0_stage / "deck_A_T3_alpha" / f"f{f:03d}.png")
        e0_deck_a = np.asarray(Image.open(d_src).convert("L"), dtype=np.uint8)

        wat_src = e0_water_dir / f"f{f:03d}.png"
        if not wat_src.exists():
            wat_src = e0_water_dir / f"f{min(f, 92):03d}.png"
        shutil.copy2(wat_src, e0_stage / "water_V2_rgba" / f"f{f:03d}.png")
        e0_wat_rgba = np.asarray(Image.open(wat_src).convert("RGBA"), dtype=np.uint8)

        e0_frames_meta[fk] = {
            "shipAssetFrame": saf,
            "crateAssetFrame": caf,
            "workerAssetFrame": f,
            "rois": {
                "ship": s_roi,
                "crate": c_roi,
                "worker": w_roi,
                "deck": d_roi,
                "water": e0_water_roi,
            },
        }

        e0_comp_u8 = composite_depth_sorted_frame(
            e0_plate_lin,
            e0_stat_z,
            e0_deck_a,
            d_roi,
            e0_wat_rgba,
            e0_water_roi,
            [
                (e0_ship_c[saf][0], e0_ship_c[saf][1], s_roi),
                (ew_rgba, ew_rg16, w_roi),
                (e0_crate_c[caf][0], e0_crate_c[caf][1], c_roi),
            ],
        )
        Image.fromarray(e0_comp_u8, mode="RGB").save(tmp_e0_dir / f"f{f:03d}.png", compress_level=2)
        if f in {60, 120, 130, 136, 156, 204}:
            e0_kf_imgs[f] = e0_comp_u8

    # Save staged E0 manifest for standalone offline replay
    e0_stage_meta = {
        "schema": "starfire_m1_work_e0_staged_layers_v1",
        "note": "Read-only compact ROI snapshot of upstream Cam_E0_Work layers (e2+e3+e4+e5) for 109 sync frames so replay/index.html works 100% offline.",
        "upstreamCommits": {
            "exp_harbor_work_art": "a042c28a0f746ebb1b6ecced053f133c31269795",
            "exp_harbor_e2": "9dfab1551e51749aeabc5e1f9d73c162f7ff27f9",
            "exp_harbor_e3": "9901620953a02327b86d47400652cd495a568bad",
            "exp_harbor_e4": "14c41cef36c703a18ac28b4341dcab21c4096641",
            "exp_harbor_e5": "41dbe3a21f3f94d7215de690f44ecbf0f21b7f07",
        },
        "frames": e0_frames_meta,
    }
    (e0_stage / "work_e0_manifest.json").write_text(json.dumps(e0_stage_meta, indent=2, ensure_ascii=False) + "\n")

    # 5. Build 6-Keyframe Dual-Camera Same-Timestamp Comparison Board (Work E0 vs M1 Lookback + L3 ref header!)
    f_t, f_s, f_m, f_xs = load_font(22), load_font(13), load_font(13), load_font(11)
    pairs = [
        (60,  "f060 (2.50s) 货船靠泊 + 持箱前行"),
        (120, "f120 (5.00s) 泊位前沿离手"),
        (130, "f130 (5.42s) 木箱抛物线飞行"),
        (136, "f136 (5.67s) 落定 T7 横凳（完成事件触发）"),
        (156, "f156 (6.50s) 转身空手返程"),
        (204, "f204 (8.50s) 空返石岸（木箱稳留舱内）"),
    ]
    tw, th = 448, 252
    pad, hdr, cap = 10, 64, 30
    # 3 rows x 4 columns = 6 pairs (left=E0 Work, right=M1 Lookback per pair -> 2 pairs per row!)
    bw = pad * 5 + tw * 4 + 14  # extra center gutter between left pair and right pair
    bh = hdr + (th + cap + pad) * 3 + pad
    board = Image.new("RGB", (bw, bh), (14, 18, 16))
    dr = ImageDraw.Draw(board)
    dr.text((pad, 10), "M1 第四步 · 双机位同世界时刻对照总览（左=原作业镜 Cam_E0_Work · 右=新水侧回望 Cam_M1_Lookback）", fill=(242, 204, 126), font=f_t)
    dr.text((pad, 38), "严格满建终态 C13 · 全新机位重渲 F1真船 + E5模块化搬运工 + 木箱 + 新机位平面镜像倒影(E4 V2) + 新机位 T3 桥面阴影（0 复用旧机位 2D 贴片）", fill=(176, 194, 184), font=f_s)

    for idx, (f, label) in enumerate(pairs):
        row = idx // 2
        half = idx % 2
        bx = pad + half * (tw * 2 + pad * 2 + 14)
        by = hdr + row * (th + cap + pad)
        im_e0 = Image.fromarray(e0_kf_imgs[f]).resize((tw, th), Image.Resampling.LANCZOS)
        im_m1 = Image.open(kf_out_dir / f"m1_final_f{f:03d}.png").convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        board.paste(im_e0, (bx, by))
        board.paste(im_m1, (bx + tw + pad, by))
        dr.rectangle([bx, by, bx + tw - 1, by + th - 1], outline=(235, 130, 120), width=2)
        dr.rectangle([bx + tw + pad, by, bx + tw * 2 + pad - 1, by + th - 1], outline=(105, 240, 170), width=2)
        dr.rectangle([bx, by + th, bx + tw * 2 + pad - 1, by + th + cap - 1], fill=(22, 28, 25), outline=(46, 58, 52))
        dr.text((bx + 8, by + th + 7), f"{label}  |  左: Cam_E0_Work   ↔   右: Cam_M1_Lookback", fill=(232, 236, 228), font=f_m)

    board_p = out_dir / "qa/boards/m1_step4_final_6keyframes_and_dual_compare.png"
    board.save(board_p, optimize=True)

    audit = {
        "schema": "starfire_m1_step4_composite_audit_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_s": round(time.time() - t0, 2),
        "frames_composited": len(frame_keys),
        "m1_layer_off_max_abs_diff_vs_plate": layer_off_max_diff,
        "m1_water_layer_non_water_leak_px_max": water_leak_max,
        "m1_deck_shadow_non_deck_leak_px_max": deck_leak_max,
        "m1_water_active_px_f092": water_active_px_f92,
        "m1_deck_shadow_active_px_f120": deck_active_px_f120,
        "board_path": str(board_p),
    }
    (out_dir / "data/m1_step4_composite_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(audit, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
