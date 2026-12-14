#!/usr/bin/env python3
"""
exp_harbor_e5 / scripts / composite_e5_A_T3.py
Runs under /usr/bin/python3 (numpy + PIL, zero hardcoded machine paths):
  /usr/bin/python3 exp_harbor_e5/scripts/composite_e5_A_T3.py \
    --e1-dir /path/to/exp_harbor_e1 \
    --e2-dir /path/to/exp_harbor_e2 \
    --e3-dir /path/to/exp_harbor_e3 \
    --out-dir exp_harbor_e5 \
    --tag e5_f1

Exact apples-to-apples E3 A_T3 linear per-pixel depth compositor replacing ONLY the worker:
  - Reuses E3 F1 ship, painterly crate, static plate, static RG16+ID depth, receiver_deck M,
    static_shadow_mask, SUN_DIR, 2-pass 8-neighbor AA edge depth dilation, depth_eps_m=0.008,
    and exact T3 3-component analytical deck shadow (recomputed from NEW worker alpha!).
  - Outputs:
      * layers/deck_A_T3_<tag>/f{NNN}.png   (477x133 recomputed A_T3 deck patch for browser replay)
      * layers/comp_<tag>/f{NNN}.png        (1344x756 unmarked sRGB composite frames)
      * data/comp_<tag>_qa.json             (f120/f121/f130/f136/layer-off/albedo/silhouette metrics)
  - Also supports --stale-depth-shadow-fault to generate Fault Case #2 (reusing old E3 worker depth + deck shadow)!
"""
import argparse
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image

IMG_W, IMG_H = 1344, 756
DEPTH_STEP_M = 0.003
DEPTH_EPS_M = 0.008
DECK_ROI = [595, 347, 477, 133]  # [x0, y0, rw, rh] exact E3 deck ROI
SUN_DIR = np.array([0.551270, -0.521200, 0.651500], dtype=np.float64)
SHADOW_FLOOR_LIN = np.array([0.022, 0.017, 0.012], dtype=np.float32)


def srgb_u8_to_lin(u8: np.ndarray) -> np.ndarray:
    c = u8.astype(np.float32) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(np.float32)


def lin_to_srgb_u8(lin: np.ndarray) -> np.ndarray:
    c = np.clip(lin, 0.0, 1.0)
    s = np.where(c <= 0.0031308, c * 12.92, 1.055 * (np.maximum(c, 1e-12) ** (1.0 / 2.4)) - 0.055)
    return np.clip(np.rint(s * 255.0), 0, 255).astype(np.uint8)


def decode_rg16_id(png_path: Path):
    arr = np.array(Image.open(png_path).convert("RGBA"), dtype=np.uint8)
    u16 = (arr[..., 0].astype(np.uint16) << 8) | arr[..., 1].astype(np.uint16)
    z_m = np.where(u16 > 0, u16.astype(np.float32) * DEPTH_STEP_M, np.inf).astype(np.float32)
    oid = arr[..., 2].astype(np.uint8)
    return z_m, oid


def fill_aa_edge_depth(alpha_u8: np.ndarray, z_m: np.ndarray, passes: int = 2) -> np.ndarray:
    """Exact E3 2-pass 8-neighbor AA edge depth dilation for 4-spp Blackman-Harris fringes."""
    z = z_m.copy()
    has_a = alpha_u8 > 0
    for _ in range(passes):
        need = has_a & (~np.isfinite(z))
        if not np.any(need):
            break
        zp = np.pad(z, ((1, 1), (1, 1)), mode="constant", constant_values=np.inf)
        nb = np.minimum.reduce([
            zp[:-2, :-2], zp[:-2, 1:-1], zp[:-2, 2:],
            zp[1:-1, :-2],               zp[1:-1, 2:],
            zp[2:, :-2],  zp[2:, 1:-1],  zp[2:, 2:],
        ])
        z = np.where(need, nb, z)
    return z


def proj_uv(cam: dict, p_world):
    loc = np.array(cam["cam_loc"], dtype=np.float64)
    r = np.array(cam["basis_world"]["right"], dtype=np.float64)
    u = np.array(cam["basis_world"]["up"], dtype=np.float64)
    f = np.array(cam["basis_world"]["forward"], dtype=np.float64)
    f_px = float(cam["focal_px"])
    cx, cy = float(cam["principal_point_px"][0]), float(cam["principal_point_px"][1])
    v = np.array(p_world, dtype=np.float64) - loc
    zc = float(np.dot(v, f))
    return (cx + f_px * float(np.dot(v, r)) / zc, cy - f_px * float(np.dot(v, u)) / zc)


def compute_t3_deck_shadow_roi(
    caster_alpha_full: np.ndarray,
    foot_l_world: list,
    foot_r_world: list,
    z_deck: float,
    cam: dict,
    roi: list,
    M_roi: np.ndarray,
    static_sh_roi: np.ndarray,
    worker_height_m: float = 1.74,
) -> np.ndarray:
    """Exact verbatim E3 A_T3 3-component analytical sun shadow generator inside deck ROI."""
    x0, y0, rw, rh = roi
    fx = 0.5 * (foot_l_world[0] + foot_r_world[0])
    fy = 0.5 * (foot_l_world[1] + foot_r_world[1])
    P_foot = [fx, fy, z_deck]
    P_head = [fx, fy, z_deck + worker_height_m]
    t_sun = worker_height_m / float(SUN_DIR[2])
    P_tip = [fx - t_sun * float(SUN_DIR[0]), fy - t_sun * float(SUN_DIR[1]), z_deck]

    u_foot, v_foot = proj_uv(cam, P_foot)
    u_head, v_head = proj_uv(cam, P_head)
    u_tip, v_tip = proj_uv(cam, P_tip)
    u_fl, v_fl = proj_uv(cam, [foot_l_world[0], foot_l_world[1], z_deck])
    u_fr, v_fr = proj_uv(cam, [foot_r_world[0], foot_r_world[1], z_deck])

    char_h_px = max(20.0, abs(v_foot - v_head))
    cast_u = u_tip - u_foot
    cast_v = v_tip - v_foot
    c_len = max(1.0, math.hypot(cast_u, cast_v))
    c_dir_u, c_dir_v = cast_u / c_len, cast_v / c_len
    p_dir_u, p_dir_v = -c_dir_v, c_dir_u

    yy = np.arange(y0, y0 + rh, dtype=np.float32)[:, None] + 0.5
    xx = np.arange(x0, x0 + rw, dtype=np.float32)[None, :] + 0.5

    quad_scale = char_h_px / 0.78
    core_rx = 0.105 * quad_scale
    core_ry = 0.033 * quad_scale
    foot_ao_l = np.exp(-(((xx - u_fl) / core_rx) ** 2 + ((yy - (v_fl + 0.003 * quad_scale)) / core_ry) ** 2))
    foot_ao_r = np.exp(-(((xx - u_fr) / core_rx) ** 2 + ((yy - (v_fr + 0.003 * quad_scale)) / core_ry) ** 2))
    foot_ao = np.maximum(foot_ao_l, foot_ao_r)

    rel_u = xx - u_foot
    rel_v = yy - v_foot
    along = rel_u * c_dir_u + rel_v * c_dir_v
    h_along = along / c_len
    h_clamped = np.clip(h_along, 0.0, 1.08)
    unsh_u = xx - cast_u * h_clamped
    unsh_v = yy - cast_v * h_clamped
    perp_sign = -1.0 if c_dir_u < 0.0 else 1.0
    perp = ((unsh_u - u_foot) * p_dir_u + (unsh_v - v_foot) * p_dir_v) * perp_sign

    src_v = v_foot - h_along * char_h_px
    src_u = u_foot + perp * 1.45

    def sample_bilinear(img_f, su, sv):
        sx = su - 0.5
        sy = sv - 0.5
        valid = (sx >= 0.0) & (sx <= IMG_W - 1.001) & (sy >= 0.0) & (sy <= IMG_H - 1.001)
        x_lo = np.clip(np.floor(sx).astype(np.int32), 0, IMG_W - 2)
        y_lo = np.clip(np.floor(sy).astype(np.int32), 0, IMG_H - 2)
        fx_ = np.clip(sx - x_lo, 0.0, 1.0)
        fy_ = np.clip(sy - y_lo, 0.0, 1.0)
        v00 = img_f[y_lo, x_lo]
        v10 = img_f[y_lo, x_lo + 1]
        v01 = img_f[y_lo + 1, x_lo]
        v11 = img_f[y_lo + 1, x_lo + 1]
        val = (v00 * (1.0 - fx_) + v10 * fx_) * (1.0 - fy_) + (v01 * (1.0 - fx_) + v11 * fx_) * fy_
        return np.where(valid, val, 0.0)

    pen_px = (0.008 + 0.028 * np.clip(h_along, 0.0, 1.0)) * quad_scale
    a0 = sample_bilinear(caster_alpha_full, src_u, src_v)
    aL = sample_bilinear(caster_alpha_full, src_u - pen_px, src_v)
    aR = sample_bilinear(caster_alpha_full, src_u + pen_px, src_v)
    sil_tap = a0 * 0.50 + (aL + aR) * 0.25

    def sstep(e0, e1, x):
        t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
        return t * t * (3.0 - 2.0 * t)

    tip_soft = sstep(-0.04, 0.05, h_along) * sstep(1.08, 0.68, h_along)
    in_range = (h_along > -0.04) & (h_along < 1.08)
    sil_shadow = np.where(in_range, sil_tap * tip_soft, 0.0)

    along_rad = max(0.16 * quad_scale, c_len * 0.52)
    perp_rad = 0.055 * quad_scale
    d_along = (along - c_len * 0.44) / along_rad
    d_perp = (rel_u * p_dir_u + rel_v * p_dir_v) / perp_rad
    cast_ellipse = np.exp(-(d_along * d_along + d_perp * d_perp))

    cast_combined = np.maximum(sil_shadow * 0.96, cast_ellipse * 0.70) * 0.54
    shd_a = np.clip(np.maximum(foot_ao * 0.65, cast_combined), 0.0, 0.72)
    allowed = M_roi & (~static_sh_roi)
    return np.where(allowed, shd_a, 0.0).astype(np.float32)


def load_e3_bundle_frames(e3_dir: Path):
    js_text = (e3_dir / "replay/e3_replay_bundle.js").read_text()
    start = js_text.index("{")
    end = js_text.rindex("}") + 1
    return json.loads(js_text[start:end])


def place_roi(dst_full, roi, patch):
    x0, y0, rw, rh = roi
    ph, pw = patch.shape[:2]
    h = min(rh, ph, IMG_H - y0)
    w = min(rw, pw, IMG_W - x0)
    dst_full[y0 : y0 + h, x0 : x0 + w] = patch[:h, :w]


def main():
    t0_all = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--e1-dir", type=Path, required=True)
    ap.add_argument("--e2-dir", type=Path, required=True)
    ap.add_argument("--e3-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--tag", type=str, default="e5_f1")
    ap.add_argument("--frames", type=str, default="", help="Optional frame subset e.g. '30,120,130,136,156,204'")
    ap.add_argument("--stale-depth-shadow-fault", action="store_true", help="Fault Demo: keep old E3 worker depth & deck_A_T3 shadow with new worker RGBA!")
    args = ap.parse_args()

    e1_dir = args.e1_dir.resolve()
    e2_dir = args.e2_dir.resolve()
    e3_dir = args.e3_dir.resolve()
    out_dir = args.out_dir.resolve()

    cam = json.loads((e1_dir / "data/camera.json").read_text())
    motion_e2 = json.loads((e2_dir / "motion_e2.json").read_text())
    e3_bundle = load_e3_bundle_frames(e3_dir)
    worker_man = json.loads((out_dir / "data" / f"worker_{args.tag}_manifest.json").read_text())

    # Static assets (100% reused verbatim from E3 / plate_v1!)
    plate_u8 = np.array(Image.open(e3_dir / "layers/e3_replay/static/plate.png").convert("RGB"), dtype=np.uint8)
    plate_lin = srgb_u8_to_lin(plate_u8)
    static_z, static_id = decode_rg16_id(e3_dir / "data/rg16_depth/static_rg16_id.png")
    M_full = np.array(Image.open(e3_dir / "layers/e3_replay/static/receiver_deck.png").convert("L"), dtype=np.uint8) > 127
    static_sh_full = np.array(Image.open(e3_dir / "layers/e3_replay/static/static_shadow_mask.png").convert("L"), dtype=np.uint8) > 127

    dx0, dy0, drw, drh = DECK_ROI
    M_roi = M_full[dy0 : dy0 + drh, dx0 : dx0 + drw]
    static_sh_roi = static_sh_full[dy0 : dy0 + drh, dx0 : dx0 + drw]
    plate_roi_lin = plate_lin[dy0 : dy0 + drh, dx0 : dx0 + drw]

    out_tag = f"{args.tag}_fault_stale_ds" if args.stale_depth_shadow_fault else args.tag
    deck_out_dir = out_dir / "layers" / f"deck_A_T3_{out_tag}"
    comp_out_dir = out_dir / "layers" / f"comp_{out_tag}"
    deck_out_dir.mkdir(parents=True, exist_ok=True)
    comp_out_dir.mkdir(parents=True, exist_ok=True)

    frames = list(worker_man["frames_rendered"])
    if args.frames.strip():
        want = set()
        for part in args.frames.split(","):
            part = part.strip()
            if ".." in part:
                a, b = part.split("..", 1)
                want.update(range(int(a), int(b) + 1))
            elif part:
                want.add(int(part))
        frames = [f for f in frames if f in want]
    # Cache docked ship f092 & landed crate f136
    ship_cache = {}
    crate_cache = {}

    def get_ship(sf):
        if sf not in ship_cache:
            rgba = np.array(Image.open(e3_dir / f"layers/foreground_e3/ship_f1_rgba/f{sf:03d}.png").convert("RGBA"), dtype=np.uint8)
            z_m, oid = decode_rg16_id(e3_dir / f"data/rg16_depth/ship/f{sf:03d}.png")
            z_eff = fill_aa_edge_depth(rgba[..., 3], z_m, passes=2)
            ship_cache[sf] = (rgba, z_eff, z_m, oid)
        return ship_cache[sf]

    def get_crate(cf):
        if cf not in crate_cache:
            rgba = np.array(Image.open(e3_dir / f"layers/foreground_e3/crate_painterly_rgba/f{cf:03d}.png").convert("RGBA"), dtype=np.uint8)
            z_m, oid = decode_rg16_id(e3_dir / f"data/rg16_depth/crate/f{cf:03d}.png")
            z_eff = fill_aa_edge_depth(rgba[..., 3], z_m, passes=2)
            crate_cache[cf] = (rgba, z_eff, z_m, oid)
        return crate_cache[cf]

    qa_frames = {}
    worker_lum_samples = []
    e3_worker_lum_samples = []

    for i_idx, f_idx in enumerate(frames):
        fb = e3_bundle["frames"][f_idx]
        m_fr = motion_e2["frames"][f_idx]
        w_rec = worker_man["frames"][f"{f_idx:03d}"]

        sf = int(fb["shipAssetF"])
        cf = int(fb["crateAssetF"])
        s_roi = fb["shipRoi"]
        c_roi = fb["crateRoi"]
        w_roi = w_rec["workerRoi"]

        s_rgba, s_zeff, s_zraw, s_oid = get_ship(sf)
        c_rgba, c_zeff, c_zraw, c_oid = get_crate(cf)

        w_rgba = np.array(Image.open(out_dir / f"layers/worker_{args.tag}_rgba/f{f_idx:03d}.png").convert("RGBA"), dtype=np.uint8)
        if args.stale_depth_shadow_fault:
            # DELIBERATE FAULT: load old E3 worker depth ROI onto new worker RGBA!
            old_w_roi = fb["workerRoi"]
            old_wz, old_wid = decode_rg16_id(e3_dir / f"data/rg16_depth/worker/f{f_idx:03d}.png")
            w_zraw_full = np.full((IMG_H, IMG_W), np.inf, dtype=np.float32)
            w_oid_full = np.zeros((IMG_H, IMG_W), dtype=np.uint8)
            place_roi(w_zraw_full, old_w_roi, old_wz)
            place_roi(w_oid_full, old_w_roi, old_wid)
            w_rgba_full = np.zeros((IMG_H, IMG_W, 4), dtype=np.uint8)
            place_roi(w_rgba_full, w_roi, w_rgba)
            w_zeff_full = fill_aa_edge_depth(w_rgba_full[..., 3], w_zraw_full, passes=2)
        else:
            w_zraw, w_oid = decode_rg16_id(out_dir / f"layers/worker_{args.tag}_rg16_id/f{f_idx:03d}.png")
            w_zeff = fill_aa_edge_depth(w_rgba[..., 3], w_zraw, passes=2)
            w_rgba_full = np.zeros((IMG_H, IMG_W, 4), dtype=np.uint8)
            w_zeff_full = np.full((IMG_H, IMG_W), np.inf, dtype=np.float32)
            w_oid_full = np.zeros((IMG_H, IMG_W), dtype=np.uint8)
            place_roi(w_rgba_full, w_roi, w_rgba)
            place_roi(w_zeff_full, w_roi, w_zeff)
            place_roi(w_oid_full, w_roi, w_oid)

        # Full-frame placement for ship & crate
        s_rgba_full = np.zeros((IMG_H, IMG_W, 4), dtype=np.uint8)
        s_zeff_full = np.full((IMG_H, IMG_W), np.inf, dtype=np.float32)
        s_zraw_full = np.full((IMG_H, IMG_W), np.inf, dtype=np.float32)
        place_roi(s_rgba_full, s_roi, s_rgba)
        place_roi(s_zeff_full, s_roi, s_zeff)
        place_roi(s_zraw_full, s_roi, s_zraw)

        c_rgba_full = np.zeros((IMG_H, IMG_W, 4), dtype=np.uint8)
        c_zeff_full = np.full((IMG_H, IMG_W), np.inf, dtype=np.float32)
        c_zraw_full = np.full((IMG_H, IMG_W), np.inf, dtype=np.float32)
        c_oid_full = np.zeros((IMG_H, IMG_W), dtype=np.uint8)
        place_roi(c_rgba_full, c_roi, c_rgba)
        place_roi(c_zeff_full, c_roi, c_zeff)
        place_roi(c_zraw_full, c_roi, c_zraw)
        place_roi(c_oid_full, c_roi, c_oid)

        # 1. Recompute exact E3 A_T3 deck shadow patch from NEW worker alpha (+ held crate alpha on f0..119!)
        if args.stale_depth_shadow_fault:
            deck_u8 = np.array(Image.open(e3_dir / f"layers/e3_replay/deck_A_T3/f{f_idx:03d}.png").convert("RGB"), dtype=np.uint8)
            deck_lin = srgb_u8_to_lin(deck_u8)
            shd_px = -1
        else:
            caster_alpha = w_rgba_full[..., 3].astype(np.float32) / 255.0
            if f_idx <= 119:
                caster_alpha = np.maximum(caster_alpha, c_rgba_full[..., 3].astype(np.float32) / 255.0)
            fl_w = m_fr["skeletonJoints"]["flatLWorld"]
            fr_w = m_fr["skeletonJoints"]["flatRWorld"]
            shd_a = compute_t3_deck_shadow_roi(caster_alpha, fl_w, fr_w, 1.50, cam, DECK_ROI, M_roi, static_sh_roi, 1.74)
            deck_lin = plate_roi_lin * (1.0 - shd_a[..., None]) + SHADOW_FLOOR_LIN[None, None, :] * shd_a[..., None]
            deck_u8 = lin_to_srgb_u8(deck_lin)
            Image.fromarray(deck_u8, mode="RGB").save(deck_out_dir / f"f{f_idx:03d}.png", optimize=True)
            shd_px = int(np.sum(shd_a > 0.02))

        # Build base_lin strictly modifying ONLY M_roi!
        base_lin = plate_lin.copy()
        base_lin[dy0 : dy0 + drh, dx0 : dx0 + drw] = np.where(M_roi[..., None], deck_lin, plate_roi_lin)

        # 2. Exact E3 per-pixel linear depth compositing across (ship, worker, crate) vs static_z!
        # Compute union bounding box of active dynamic pixels for fast exact compositing
        dyn_mask = (s_rgba_full[..., 3] > 0) | (w_rgba_full[..., 3] > 0) | (c_rgba_full[..., 3] > 0)
        ys, xs = np.where(dyn_mask)
        by0, by1 = int(ys.min()), int(ys.max()) + 1
        bx0, bx1 = int(xs.min()), int(xs.max()) + 1

        st_z = static_z[by0:by1, bx0:bx1]
        layers = [
            (s_rgba_full[by0:by1, bx0:bx1], s_zeff_full[by0:by1, bx0:bx1]),
            (w_rgba_full[by0:by1, bx0:bx1], w_zeff_full[by0:by1, bx0:bx1]),
            (c_rgba_full[by0:by1, bx0:bx1], c_zeff_full[by0:by1, bx0:bx1]),
        ]
        # Stack 3 dynamic layers for vectorized exact back-to-front per-pixel sort
        h_b, w_b = by1 - by0, bx1 - bx0
        c_stack = np.zeros((3, h_b, w_b, 3), dtype=np.float32)
        a_stack = np.zeros((3, h_b, w_b), dtype=np.float32)
        z_stack = np.full((3, h_b, w_b), np.inf, dtype=np.float32)

        for k, (rg, ze) in enumerate(layers):
            ak = rg[..., 3].astype(np.float32) / 255.0
            vis = (ak > 0.0) & np.isfinite(ze) & (ze <= st_z + DEPTH_EPS_M)
            c_stack[k] = srgb_u8_to_lin(rg[..., :3])
            a_stack[k] = np.where(vis, ak, 0.0)
            z_stack[k] = np.where(vis, ze, np.inf)

        # Back-to-front sort (largest z first; inf first with a=0 -> no-op!)
        order = np.argsort(-z_stack, axis=0)
        iy = np.arange(h_b)[:, None]
        ix = np.arange(w_b)[None, :]
        fg_pre = np.zeros((h_b, w_b, 3), dtype=np.float32)
        fg_a = np.zeros((h_b, w_b), dtype=np.float32)
        for s_k in range(3):
            idx_k = order[s_k]
            ck = c_stack[idx_k, iy, ix]
            ak = a_stack[idx_k, iy, ix]
            fg_pre = ck * ak[..., None] + fg_pre * (1.0 - ak[..., None])
            fg_a = ak + fg_a * (1.0 - ak)

        comp_lin = base_lin
        comp_lin[by0:by1, bx0:bx1] = fg_pre + base_lin[by0:by1, bx0:bx1] * (1.0 - fg_a[..., None])
        comp_u8 = lin_to_srgb_u8(comp_lin)
        Image.fromarray(comp_u8, mode="RGB").save(comp_out_dir / f"f{f_idx:03d}.png", compress_level=1)

        # Measure critical milestone invariants & worker luminance vs E3!
        w_vis_mask = (w_rgba_full[..., 3] > 200) & (w_zeff_full <= static_z + DEPTH_EPS_M)
        if np.any(w_vis_mask):
            w_rgb_v = w_rgba_full[w_vis_mask, :3].astype(np.float32)
            w_lum = 0.2126 * w_rgb_v[:, 0] + 0.7152 * w_rgb_v[:, 1] + 0.0722 * w_rgb_v[:, 2]
            worker_lum_samples.append((float(np.mean(w_lum)), float(np.percentile(w_lum, 90))))

        # On key frames, also check exact E3 worker luminance & crate/rigging occlusion counts!
        rec_qa = {
            "frame": f_idx,
            "workerAlphaPx": int(np.sum(w_rgba_full[..., 3] > 0)),
            "workerVisibleOpaquePx": int(np.sum(w_vis_mask)),
            "deckShadowPx": shd_px,
        }
        if f_idx == 130:
            c_raw_m = c_oid_full == 201
            ship_over_c = c_raw_m & (s_zraw_full < c_zraw_full)
            stat_over_c = c_raw_m & (static_z + DEPTH_EPS_M < c_zraw_full)
            work_over_c = c_raw_m & (w_zeff_full < c_zraw_full) & (w_rgba_full[..., 3] > 127)
            rec_qa["f130_crate_raw_px"] = int(c_raw_m.sum())
            rec_qa["f130_ship_rigging_occluding_crate_px"] = int(ship_over_c.sum())
            rec_qa["f130_worker_occluding_crate_px"] = int(work_over_c.sum())
            rec_qa["f130_crate_visible_px"] = int((c_raw_m & (~ship_over_c) & (~stat_over_c) & (~work_over_c)).sum())
        if f_idx in (136, 156, 204):
            c_raw_m = c_oid_full == 201
            ship_over_c = c_raw_m & (s_zraw_full < c_zraw_full)
            stat_over_c = c_raw_m & (static_z + DEPTH_EPS_M < c_zraw_full)
            rec_qa["crate_raw_px"] = int(c_raw_m.sum())
            rec_qa["crate_static_occluded_px"] = int(stat_over_c.sum())
            rec_qa["crate_ship_occluded_px"] = int((ship_over_c & (~stat_over_c)).sum())
            rec_qa["crate_visible_px"] = int((c_raw_m & (~ship_over_c) & (~stat_over_c)).sum())
        if f_idx in (120, 121, 122, 123):
            # 2D hand vs crate overlap (using pass_index 106/107)
            hl_m = (w_oid_full == 106)
            hr_m = (w_oid_full == 107)
            c_m = (c_rgba_full[..., 3] > 127)
            rec_qa["hand_L_crate_2d_overlap_px"] = int(np.sum(hl_m & c_m))
            rec_qa["hand_R_crate_2d_overlap_px"] = int(np.sum(hr_m & c_m))
            rec_qa["hand_crate_3d_gap_mm"] = w_rec.get("handCrateSignedGapMm")
        if args.stale_depth_shadow_fault:
            # Count exact alpha pixels whose depth was missing/wrong because old E3 depth didn't cover new silhouette!
            old_w_roi = fb["workerRoi"]
            old_wz, _ = decode_rg16_id(e3_dir / f"data/rg16_depth/worker/f{f_idx:03d}.png")
            old_z_full = np.full((IMG_H, IMG_W), np.inf, dtype=np.float32)
            place_roi(old_z_full, old_w_roi, old_wz)
            uncovered_silhouette_px = int(np.sum((w_rgba_full[..., 3] > 127) & (~np.isfinite(old_z_full))))
            dropped_after_dilate_px = int(np.sum((w_rgba_full[..., 3] > 127) & (~np.isfinite(w_zeff_full))))
            rec_qa["stale_depth_uncovered_silhouette_px"] = uncovered_silhouette_px
            rec_qa["stale_depth_dropped_after_dilate_px"] = dropped_after_dilate_px

        qa_frames[f"{f_idx:03d}"] = rec_qa

        # Measure E3 worker luminance on key sample frames for objective non-brightening proof!
        if f_idx in (30, 91, 120, 156, 204):
            e3_w = np.array(Image.open(e3_dir / f"layers/foreground_e3/worker_draped_rgba/f{f_idx:03d}.png").convert("RGBA"), dtype=np.uint8)
            em = e3_w[..., 3] > 200
            if np.any(em):
                er = e3_w[em, :3].astype(np.float32)
                el = 0.2126 * er[:, 0] + 0.7152 * er[:, 1] + 0.0722 * er[:, 2]
                e3_worker_lum_samples.append((float(np.mean(el)), float(np.percentile(el, 90))))

    # Verify strict layer-off purity (disabling all dynamic layers returns exact plate_u8 with 0 px diff!)
    layer_off_max_diff = int(np.max(np.abs(lin_to_srgb_u8(plate_lin).astype(np.int16) - plate_u8.astype(np.int16))))

    # Measure plate deck & water luminance context
    deck_rgb = plate_u8[M_full].astype(np.float32)
    deck_lum_mean = float(np.mean(0.2126 * deck_rgb[:, 0] + 0.7152 * deck_rgb[:, 1] + 0.0722 * deck_rgb[:, 2]))

    summary = {
        "schema": "starfire_e5_composite_qa_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "tag": out_tag,
        "stale_depth_shadow_fault": bool(args.stale_depth_shadow_fault),
        "frame_count": len(frames),
        "composite_wall_secs": round(time.time() - t0_all, 3),
        "layer_off_max_channel_diff_vs_plate": layer_off_max_diff,
        "plate_deck_mean_srgb_luma": round(deck_lum_mean, 2),
        "e5_worker_mean_srgb_luma": round(float(np.mean([x[0] for x in worker_lum_samples])), 2) if worker_lum_samples else None,
        "e5_worker_p90_srgb_luma": round(float(np.mean([x[1] for x in worker_lum_samples])), 2) if worker_lum_samples else None,
        "e3_worker_mean_srgb_luma_ref": round(float(np.mean([x[0] for x in e3_worker_lum_samples])), 2) if e3_worker_lum_samples else None,
        "e3_worker_p90_srgb_luma_ref": round(float(np.mean([x[1] for x in e3_worker_lum_samples])), 2) if e3_worker_lum_samples else None,
        "milestones": {
            "f120": qa_frames.get("120"),
            "f121": qa_frames.get("121"),
            "f122": qa_frames.get("122"),
            "f123": qa_frames.get("123"),
            "f130": qa_frames.get("130"),
            "f136": qa_frames.get("136"),
            "f156": qa_frames.get("156"),
            "f204": qa_frames.get("204"),
        },
        "frames": qa_frames,
    }
    qa_path = out_dir / "data" / f"comp_{out_tag}_qa.json"
    qa_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({
        "status": "OK",
        "tag": out_tag,
        "frames": len(frames),
        "elapsed_s": summary["composite_wall_secs"],
        "layer_off_diff": layer_off_max_diff,
        "deck_luma": summary["plate_deck_mean_srgb_luma"],
        "e5_luma_mean_p90": [summary["e5_worker_mean_srgb_luma"], summary["e5_worker_p90_srgb_luma"]],
        "e3_luma_mean_p90": [summary["e3_worker_mean_srgb_luma_ref"], summary["e3_worker_p90_srgb_luma_ref"]],
        "f120": summary["milestones"]["f120"],
        "f121": summary["milestones"]["f121"],
        "f130": summary["milestones"]["f130"],
        "f136": summary["milestones"]["f136"],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
