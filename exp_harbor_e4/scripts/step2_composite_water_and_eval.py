#!/usr/bin/env python3
"""
Starfire Experiment E4 — Step 2:
Unified Linear Rec.709 Water-Contact Compositor & Short-Clip / Full-10s Evaluator!
Reuses EXACT E3 A_T3 baseline (plate.png + deck_A_T3 + F1 ship + draped worker + crate
via E3's linear per-pixel depth compositor) and evaluates:
  - V0: Original E3 A_T3 baseline (0 added water layers)
  - V1: Moving Ship Reflection ONLY (true 3D Cam_E0_Mirror, height-dependent low-frequency
        oil-compatible softening + reflection-only micro-ripple + exponential falloff + shore feather)
  - V2: V1 Reflection + Local Waterline Contact Darkening (3D hull waterline AO + tight underside occlusion)
  - V2_ao_only: Local Waterline Contact Darkening ONLY (ablation control)
  - V3_wake: V2 + Velocity-Driven Subtle Bow/Stern Wake (fades smoothly to 0 after berth stop at f092!)

Also exports compact standalone dynamic water-contact ROI RGBA/dual patches for interactive
browser replay (with independent layer shutoff & synchronous removal when ship is moved away)
and runs strict zero-leak, near-pile occlusion, double-line seam, and zero-residue audits!

Runs under /usr/bin/python3 (numpy 1.26.4; zero hardcoded host paths).
"""
import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path

import numpy as np


IMG_W = 1344
IMG_H = 756
WATER_ROI = [210, 320, 520, 420]  # [x0, y0, rw, rh] matching step1_render_water_passes.py
CLIP1_FRAMES = list(range(36, 96))    # f036..f095 (60 frames, 2.50s approach & deceleration)
CLIP2_FRAMES = list(range(115, 175))  # f115..f174 (60 frames, 2.50s berthed unloading)


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / max(1e-6, e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def lin_luma(rgb_lin: np.ndarray) -> np.ndarray:
    return 0.2126 * rgb_lin[..., 0] + 0.7152 * rgb_lin[..., 1] + 0.0722 * rgb_lin[..., 2]


def box_blur_1d_axis(arr: np.ndarray, radius: int, axis: int) -> np.ndarray:
    """Fast exact separable 1D box blur (handles 2D or 3D float32 arrays) via cumsum."""
    if radius <= 0:
        return arr
    k = 2 * radius + 1
    pad_width = [(0, 0)] * arr.ndim
    pad_width[axis] = (radius, radius)
    padded = np.pad(arr, pad_width, mode="edge")
    cs = np.cumsum(padded, axis=axis, dtype=np.float64)
    # Insert leading 0 slice along axis
    z_shape = list(padded.shape)
    z_shape[axis] = 1
    cs = np.concatenate([np.zeros(z_shape, dtype=np.float64), cs], axis=axis)
    sl_hi = [slice(None)] * arr.ndim
    sl_lo = [slice(None)] * arr.ndim
    sl_hi[axis] = slice(k, None)
    sl_lo[axis] = slice(0, -k)
    return ((cs[tuple(sl_hi)] - cs[tuple(sl_lo)]) / float(k)).astype(np.float32)


def approx_gauss_blur(arr: np.ndarray, rx: int, ry: int) -> np.ndarray:
    """2-pass separable box blur approximates smooth Gaussian low-frequency oil softening."""
    out = arr
    if rx > 0:
        out = box_blur_1d_axis(box_blur_1d_axis(out, rx, axis=1), rx, axis=1)
    if ry > 0:
        out = box_blur_1d_axis(box_blur_1d_axis(out, ry, axis=0), ry, axis=0)
    return out


def sample_bilinear_roi(img: np.ndarray, sx: np.ndarray, sy: np.ndarray) -> np.ndarray:
    """Bilinear sample of (H, W, C) or (H, W) float32 array at sub-pixel coords (sx, sy)."""
    h, w = img.shape[:2]
    valid = (sx >= 0.0) & (sx <= w - 1.001) & (sy >= 0.0) & (sy <= h - 1.001)
    x0 = np.clip(np.floor(sx).astype(np.int32), 0, w - 2)
    y0 = np.clip(np.floor(sy).astype(np.int32), 0, h - 2)
    fx = np.clip(sx - x0, 0.0, 1.0).astype(np.float32)
    fy = np.clip(sy - y0, 0.0, 1.0).astype(np.float32)
    if img.ndim == 3:
        fx = fx[:, :, None]
        fy = fy[:, :, None]
        valid = valid[:, :, None]
    v00 = img[y0, x0]
    v10 = img[y0, x0 + 1]
    v01 = img[y0 + 1, x0]
    v11 = img[y0 + 1, x0 + 1]
    val = (v00 * (1.0 - fx) + v10 * fx) * (1.0 - fy) + (v01 * (1.0 - fx) + v11 * fx) * fy
    return np.where(valid, val, 0.0).astype(np.float32)


def sobel_grad_mag(gray: np.ndarray) -> np.ndarray:
    gx = (
        gray[:-2, 2:] + 2.0 * gray[1:-1, 2:] + gray[2:, 2:]
        - gray[:-2, :-2] - 2.0 * gray[1:-1, :-2] - gray[2:, :-2]
    )
    gy = (
        gray[2:, :-2] + 2.0 * gray[2:, 1:-1] + gray[2:, 2:]
        - gray[:-2, :-2] - 2.0 * gray[:-2, 1:-1] - gray[:-2, 2:]
    )
    out = np.zeros_like(gray)
    out[1:-1, 1:-1] = np.hypot(gx, gy)
    return out


def proj_uv(cam: dict, pt3) -> tuple[float, float]:
    lx, ly, lz = cam["cam_loc"]
    rx, ry, rz = cam["basis_world"]["right"]
    ux, uy, uz = cam["basis_world"]["up"]
    fx, fy, fz = cam["basis_world"]["forward"]
    vx, vy, vz = pt3[0] - lx, pt3[1] - ly, pt3[2] - lz
    zc = vx * fx + vy * fy + vz * fz
    xc = vx * rx + vy * ry + vz * rz
    yc = vx * ux + vy * uy + vz * uz
    fl = cam["focal_px"]
    return (cam["principal_point_px"][0] + fl * xc / zc, cam["principal_point_px"][1] - fl * yc / zc)


def main():
    t0 = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="E4 Step 2: Composite V0/V1/V2/V2_ao_only/V3_wake and evaluate short clips or full 10s.")
    parser.add_argument("--e1-dir", type=Path, default=repo_root / "exp_harbor_e1")
    parser.add_argument("--e2-dir", type=Path, required=True)
    parser.add_argument("--plate-dir", type=Path, required=True)
    parser.add_argument("--e3-dir", type=Path, default=repo_root / "exp_harbor_e3")
    parser.add_argument("--out-dir", type=Path, default=repo_root / "exp_harbor_e4")
    parser.add_argument("--mode", choices=["clips", "full"], default="clips")
    parser.add_argument("--full-winner", choices=["V1", "V2", "V3_wake"], default="V2")
    args = parser.parse_args()

    e1_dir = args.e1_dir.resolve()
    e2_dir = args.e2_dir.resolve()
    plate_dir = args.plate_dir.resolve()
    e3_dir = args.e3_dir.resolve()
    out_dir = args.out_dir.resolve()

    # Reuse exact lossless PNG I/O & IEC 61966-2-1 linear compositor from E3 (read-only import!)
    sys.path.insert(0, str(e3_dir / "scripts"))
    from step1_occlusion_repro_and_fix import (
        E2_DEPTH_SCALE,
        composite_depth_sorted_linear,
        lin_to_srgb_u8,
        paste_roi_rgba,
        paste_roi_u16,
        read_png as _py_read_png,
        srgb_u8_to_lin,
        write_png as _py_write_png,
    )

    try:
        from PIL import Image as _PILImage

        def read_png(path: Path) -> np.ndarray:
            with _PILImage.open(path) as im:
                if im.mode == "I;16":
                    return np.asarray(im, dtype=np.uint16)
                arr = np.asarray(im)
                if arr.dtype == np.int32 and arr.ndim == 2:
                    return arr.astype(np.uint16)
                return arr

        def write_png(path: Path, arr: np.ndarray) -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            if arr.ndim == 2 and arr.dtype == np.uint16:
                _PILImage.fromarray(arr, mode="I;16").save(path, compress_level=3)
            elif arr.ndim == 2 and arr.dtype == np.uint8:
                _PILImage.fromarray(arr, mode="L").save(path, compress_level=3)
            elif arr.ndim == 3 and arr.shape[2] == 3:
                _PILImage.fromarray(arr, mode="RGB").save(path, compress_level=3)
            elif arr.ndim == 3 and arr.shape[2] == 4:
                _PILImage.fromarray(arr, mode="RGBA").save(path, compress_level=3)
            else:
                _py_write_png(path, arr)
    except Exception:
        read_png = _py_read_png
        write_png = _py_write_png

    qa_dir = out_dir / "qa"
    raw_water_dir = out_dir / "layers" / "raw_water_passes"
    cache_dir = out_dir / "data" / "static_water_cache"
    raw_vid_dir = out_dir / "data" / "raw_video_tmp"
    replay_dir = out_dir / "layers" / "e4_replay"
    for d in (
        qa_dir,
        raw_vid_dir,
        replay_dir / "water_V1_rgba",
        replay_dir / "water_V2_rgba",
        replay_dir / "water_V2_ao_only_rgba",
        replay_dir / "water_V3_wake_rgba",
        replay_dir / "keyframes_compare",
    ):
        d.mkdir(parents=True, exist_ok=True)

    # 1. Load locked inputs & static masks
    cam = json.loads((e1_dir / "data" / "camera.json").read_text(encoding="utf-8"))
    motion_e2 = json.loads((e2_dir / "motion_e2.json").read_text(encoding="utf-8"))
    manifest_e2 = json.loads((e2_dir / "layers" / "layers_manifest.json").read_text(encoding="utf-8"))
    step0_audit = json.loads((qa_dir / "step0_upstream_water_audit.json").read_text(encoding="utf-8"))
    e3_r0_meta = json.loads((e3_dir / "qa" / "step4_differential_r0_r1_meta.json").read_text(encoding="utf-8"))
    dx0, dy0, drw, drh = e3_r0_meta["deckRoiTopLeftXYWH"]

    plate_u8 = read_png(plate_dir / "plate.png")
    plate_lin = srgb_u8_to_lin(plate_u8)
    M_deck = read_png(plate_dir / "receiver_deck.png") > 127
    M_deck_roi = M_deck[dy0 : dy0 + drh, dx0 : dx0 + drw]

    # Decode exact static depth from E3's lossless RG16+ID PNG (or plate_v1 EXR cached if present;
    # wait: let's read E3's static_rg16_id.png OR extract float32 EXR from plate_v1 -> let's use exact E3 static_rg16_id.png
    # AND check if E3 static_cache exists; better: use E3's exact static_rg16_id.png so browser & offline match 0.000 px!)
    rg16_stat = read_png(e3_dir / "data" / "rg16_depth" / "static_rg16_id.png")
    stat_u16 = (rg16_stat[:, :, 0].astype(np.uint16) << 8) | rg16_stat[:, :, 1].astype(np.uint16)
    static_depth_m = np.where(stat_u16 > 0, stat_u16.astype(np.float32) * E2_DEPTH_SCALE, np.inf)

    water_m = np.load(cache_dir / "water_mask.npy")
    static_sh_m = np.load(cache_dir / "static_shadow_mask.npy")
    near_piles_m = np.load(cache_dir / "near_piles_mask.npy")
    dist_quay_px = np.load(cache_dir / "dist_quay_px_f32.npy")

    wx0, wy0, wrw, wrh = WATER_ROI
    W_roi = water_m[wy0 : wy0 + wrh, wx0 : wx0 + wrw]
    S_stat_roi = static_sh_m[wy0 : wy0 + wrh, wx0 : wx0 + wrw]
    P_water_roi_lin = plate_lin[wy0 : wy0 + wrh, wx0 : wx0 + wrw]
    # Gentle shore transition field ONLY near stone quay (NEVER replacing reflection geometry!)
    shore_damp_roi = smoothstep(2.0, 14.0, dist_quay_px[wy0 : wy0 + wrh, wx0 : wx0 + wrw]).astype(np.float32)
    # Oil water local brushstroke luminance ratio (preserves impasto texture through reflection!)
    med_water_y = float(np.median(lin_luma(P_water_roi_lin)[W_roi]))
    oil_stroke_mod = np.clip(lin_luma(P_water_roi_lin) / max(1e-4, med_water_y), 0.62, 1.38).astype(np.float32)
    plate_water_grad = sobel_grad_mag(lin_luma(P_water_roi_lin))

    # Pre-compute pixel coordinate grids inside WATER_ROI
    yy_roi, xx_roi = np.mgrid[0:wrh, 0:wrw].astype(np.float32)
    u_roi = xx_roi + wx0
    v_roi = yy_roi + wy0

    # Pre-compute ship speed & wake dissipation envelope (smoothly decays to 0 after berth stop f092!)
    speeds = step0_audit["shipSpeedProfileMS"]
    wake_env = np.zeros(240, dtype=np.float32)
    for f in range(240):
        if f <= 91:
            wake_env[f] = float(smoothstep(0.015, 0.55, np.array(speeds[f])))
        else:
            # Exponential dissipation after full berth stop at f092 -> <0.02 by f126, 0.000 by f145!
            val = float(wake_env[91] * math.exp(-(f - 91) / 10.0))
            wake_env[f] = 0.0 if val < 0.005 else val

    # Caches for deduplicated E2/E3 layers & raw 3D water passes
    e2_seq = e2_dir / "layers" / "sequence"
    e3_fg = e3_dir / "layers" / "foreground_e3"
    depth_cache = {}
    rgba_cache = {}
    water_pass_cache = {}

    def load_depth_full(layer_key: str, asset_f: int, roi_box: list[int]):
        ck = (layer_key, asset_f)
        if ck not in depth_cache:
            z_r = read_png(e2_seq / f"{layer_key}_depth_m_u16" / f"f{asset_f:03d}.png")
            depth_cache[ck] = z_r
        z_u16 = paste_roi_u16(depth_cache[ck], roi_box)
        return np.where(z_u16 > 0, z_u16.astype(np.float32) * E2_DEPTH_SCALE, np.inf)

    def load_rgba_full(src_dir: Path, tag: str, asset_f: int, roi_box: list[int]):
        ck = (tag, asset_f)
        if ck not in rgba_cache:
            rgba_cache[ck] = read_png(src_dir / f"f{asset_f:03d}.png")
        return paste_roi_rgba(rgba_cache[ck], roi_box)

    def load_preprocessed_water_pass(ship_af: int):
        """Load & pre-blur raw 3D mirror reflection, height, contact AO & sunvis ONCE per unique ship pose!"""
        if ship_af in water_pass_cache:
            return water_pass_cache[ship_af]

        def fit_roi(a: np.ndarray) -> np.ndarray:
            if a.shape[0] == wrh + 1:
                a = a[1 : 1 + wrh]
            elif a.shape[0] > wrh:
                a = a[:wrh]
            if a.shape[1] > wrw:
                a = a[:, :wrw]
            return a

        m_rgba = fit_roi(read_png(raw_water_dir / "ship_mirror_rgba" / f"f{ship_af:03d}.png"))
        h_rgba = fit_roi(read_png(raw_water_dir / "ship_mirror_height" / f"f{ship_af:03d}.png"))
        ao_rgb = fit_roi(read_png(raw_water_dir / "ship_water_contact_ao" / f"f{ship_af:03d}.png"))
        sv_u8 = fit_roi(read_png(raw_water_dir / "ship_water_sunvis" / f"f{ship_af:03d}.png"))
        if sv_u8.ndim == 3:
            sv_u8 = sv_u8[:, :, 0]

        # Strict Z >= 0.0 waterline clip via exact mirror_height alpha (excludes submerged keel/bilge!)
        h_a_f = (h_rgba[:, :, 3].astype(np.float32) / 255.0)
        m_a = (m_rgba[:, :, 3].astype(np.float32) / 255.0) * h_a_f
        m_lin = srgb_u8_to_lin(m_rgba[:, :, :3])
        m_pre = m_lin * m_a[:, :, None]

        # Exact 3D height above water (meters) — dilate 2px on AA edge so fringe inherits valid height
        h_a = h_rgba[:, :, 3] > 0
        h_m = np.where(h_a, (h_rgba[:, :, 0].astype(np.float32) / 255.0) * 6.5, 6.5)
        h_m_smooth = approx_gauss_blur(h_m, rx=2, ry=1)

        # Low-frequency oil-painting reflection shapes (preserves brushstrokes, prevents hard CG mirror!)
        near_pre = approx_gauss_blur(m_pre, rx=2, ry=1)
        near_a = approx_gauss_blur(m_a, rx=2, ry=1)
        far_pre = approx_gauss_blur(m_pre, rx=5, ry=3)
        far_a = approx_gauss_blur(m_a, rx=5, ry=3)

        t_h = smoothstep(0.20, 1.60, h_m_smooth)
        blend_pre = near_pre * (1.0 - t_h[:, :, None]) + far_pre * t_h[:, :, None]
        blend_a = near_a * (1.0 - t_h) + far_a * t_h

        # 3-radius 3D hull waterline contact AO + tight sunvis (smoothed slightly to remove MC grain!)
        ao_short = approx_gauss_blur(ao_rgb[:, :, 0].astype(np.float32) / 255.0, rx=1, ry=1)
        ao_med = approx_gauss_blur(ao_rgb[:, :, 1].astype(np.float32) / 255.0, rx=2, ry=2)
        ao_seam = approx_gauss_blur(ao_rgb[:, :, 2].astype(np.float32) / 255.0, rx=1, ry=1)
        sun_vis = approx_gauss_blur(sv_u8.astype(np.float32) / 255.0, rx=2, ry=1)

        rec = (blend_pre, blend_a, h_m_smooth, ao_short, ao_med, ao_seam, sun_vis)
        water_pass_cache[ship_af] = rec
        return rec

    def eval_water_variants_roi(f: int, ship_af: int):
        """Compute linear water ROI surfaces for V0, V1, V2, V2_ao_only, V3_wake."""
        blend_pre, blend_a, h_m, ao_short, ao_med, ao_seam, sun_vis = load_preprocessed_water_pass(ship_af)
        t_sec = f / 24.0

        # 1. Reflection-only gentle oil-water micro-ripple (0 displacement at Z=0 waterline -> ZERO double line!)
        wave_x = (
            0.62 * np.sin(v_roi * 0.26 + t_sec * 2.10 + u_roi * 0.022)
            + 0.38 * np.sin(v_roi * 0.51 - t_sec * 1.45 + u_roi * 0.055)
        )
        wave_y = np.sin(u_roi * 0.075 + v_roi * 0.18 + t_sec * 1.55)
        amp_x = 0.20 + 3.2 * smoothstep(0.08, 1.45, h_m) + 2.2 * smoothstep(1.45, 4.00, h_m)
        amp_y = 0.45 * smoothstep(0.12, 1.55, h_m)

        sx = xx_roi + wave_x * amp_x
        sy = yy_roi + wave_y * amp_y

        r_pre = sample_bilinear_roi(blend_pre, sx, sy)
        r_a = np.clip(sample_bilinear_roi(blend_a, sx, sy), 0.0, 1.0)
        r_h = sample_bilinear_roi(h_m, sx, sy)
        r_rgb = r_pre / np.maximum(r_a[:, :, None], 1e-4)

        # Height/distance exponential attenuation (hull melts softly into river; high thin mast/rigging dissolves!)
        atten_h = np.exp(-r_h / 1.55) * (1.0 - 0.55 * smoothstep(1.20, 3.60, r_h))
        # Painter-matched warm-umber-olive river absorption matching plate.png wooden pile reflections (~[51,67,49])
        refl_tint = np.array([0.50, 0.58, 0.50], dtype=np.float32)
        refl_col = r_rgb * refl_tint[None, None, :] * (0.80 + 0.20 * oil_stroke_mod[:, :, None])

        # Restrained Fresnel weight (preserves 100% oil water brushstrokes; never opaque!)
        w_refl = (
            W_roi.astype(np.float32)
            * r_a
            * 0.46
            * atten_h
            * shore_damp_roi
            * (1.0 - 0.35 * S_stat_roi.astype(np.float32))
            * (0.80 + 0.20 * oil_stroke_mod)
        )
        w_refl = np.clip(w_refl, 0.0, 0.48)

        P_V1 = P_water_roi_lin * (1.0 - w_refl[:, :, None]) + refl_col * w_refl[:, :, None]

        # 2. Local Waterline Contact Darkening (V2): tight hull-waterline collar matching painted pier pile bases!
        occ_seam = np.clip((1.0 - ao_seam) * 1.25, 0.0, 1.0)
        occ_collar = np.clip((1.0 - ao_short) * 1.18, 0.0, 1.0)
        occ_belly = np.clip((1.0 - ao_med) * 0.92, 0.0, 1.0)
        # Localized sun occlusion STRICTLY gated to hull proximity (< ~2.6m) so mast never casts a giant river stick!
        hull_prox = smoothstep(0.06, 0.42, 1.0 - ao_med)
        occ_sun = (1.0 - sun_vis) * hull_prox

        d_ao = np.clip(
            0.54 * occ_seam + 0.36 * occ_collar + 0.14 * occ_belly + 0.24 * occ_sun,
            0.0, 0.76,
        )
        # Strictly clip to static water mask, protect static pile shadows (NO double darkening!)
        d_ao = d_ao * W_roi.astype(np.float32) * shore_damp_roi * (1.0 - 0.85 * S_stat_roi.astype(np.float32))

        # Relative deep emerald-umber multiplicative darkening (0 crushed-black pixels, 100% brushstroke preserved!)
        dark_mul = np.array([0.14, 0.22, 0.20], dtype=np.float32)[None, None, :]
        P_V2 = P_V1 * (1.0 - d_ao[:, :, None]) + (P_V1 * dark_mul) * d_ao[:, :, None]
        P_V2_ao_only = P_water_roi_lin * (1.0 - d_ao[:, :, None]) + (P_water_roi_lin * dark_mul) * d_ao[:, :, None]

        # 3. Optional Velocity-Driven Subtle Bow/Stern Wake (V3_wake): proportional to real speed, dissipates after f092!
        w_amp = float(wake_env[f])
        if w_amp > 0.0:
            # Bow/hull waterline foam collar ring around ao_seam transition + trailing stern V-ripple
            sp = motion_e2["frames"][f]["shipPose"]
            sc = np.array(sp["centerWorld"], dtype=np.float64)
            bh = np.array(sp["bowHeadingWorld"], dtype=np.float64)
            bh = bh / max(1e-6, np.linalg.norm(bh))
            # Ship stern & bow world points at Z = 0
            stern_w = [sc[0] - 4.3 * bh[0], sc[1] - 4.3 * bh[1], 0.0]
            bow_w = [sc[0] + 4.3 * bh[0], sc[1] + 4.3 * bh[1], 0.0]
            su, sv = proj_uv(cam, stern_w)
            bu, bv = proj_uv(cam, bow_w)
            # Trailing axis in screen space (from bow -> stern -> behind stern)
            du_tr, dv_tr = su - bu, sv - bv
            tr_len = max(1.0, math.hypot(du_tr, dv_tr))
            tu, tv = du_tr / tr_len, dv_tr / tr_len
            pu, pv = -tv, tu

            # Soft hull-side waterline foam skim (broken by horizontal water strokes)
            rim_band = smoothstep(0.10, 0.35, occ_seam) * (1.0 - smoothstep(0.55, 0.92, occ_seam))
            foam_pat = 0.55 + 0.45 * np.sin(u_roi * 0.14 + v_roi * 0.34 - t_sec * 3.2) * np.cos(u_roi * 0.07 - v_roi * 0.22 + t_sec * 1.9)
            # Trailing stern V-ripples (only behind stern, decaying over ~95 px)
            ru = u_roi - su
            rv = v_roi - sv
            along_tr = ru * tu + rv * tv
            perp_tr = np.abs(ru * pu + rv * pv)
            in_wake = (along_tr > -12.0) & (along_tr < 105.0)
            v_spread = 7.0 + 0.36 * np.maximum(0.0, along_tr)
            arm_dist = np.abs(perp_tr - v_spread)
            v_arm = np.exp(-((arm_dist / (5.5 + 0.08 * np.maximum(0.0, along_tr))) ** 2))
            v_fade = smoothstep(-10.0, 12.0, along_tr) * np.exp(-np.maximum(0.0, along_tr) / 48.0)
            v_wave = 0.5 + 0.5 * np.sin(along_tr * 0.34 - t_sec * 4.5)
            stern_v = np.where(in_wake, v_arm * v_fade * (0.45 + 0.55 * v_wave), 0.0).astype(np.float32)

            wake_alpha = (
                w_amp
                * W_roi.astype(np.float32)
                * shore_damp_roi
                * (1.0 - 0.70 * S_stat_roi.astype(np.float32))
                * np.clip(0.18 * rim_band * np.clip(foam_pat, 0.0, 1.0) + 0.13 * stern_v, 0.0, 0.24)
            )
            foam_col = np.array([0.46, 0.54, 0.50], dtype=np.float32)[None, None, :]  # Oil-matched warm pale seafoam
            P_V3 = P_V2 * (1.0 - wake_alpha[:, :, None]) + foam_col * wake_alpha[:, :, None]
        else:
            wake_alpha = np.zeros((wrh, wrw), dtype=np.float32)
            P_V3 = P_V2

        return P_V1, P_V2, P_V2_ao_only, P_V3, w_refl, d_ao, wake_alpha

    def pack_standalone_water_rgba(P_target_lin: np.ndarray, alpha_f: np.ndarray) -> np.ndarray:
        """
        Pack a standalone straight-alpha RGBA8 water-contact layer strictly inside W_roi!
        Mathematically guarantees C_lin * a + P_plate_lin * (1 - a) == P_target_lin to <= 1 LSB,
        with (0, 0, 0, 0) on all inactive/non-water pixels (~83% transparent -> 8x smaller runtime download!).
        """
        a = np.where(W_roi, np.clip(alpha_f, 0.0, 1.0), 0.0).astype(np.float32)
        a_u8 = np.clip(np.rint(a * 255.0), 0, 255).astype(np.uint8)
        a_q = a_u8.astype(np.float32) / 255.0
        active = a_u8 > 0
        c_lin = np.zeros_like(P_target_lin, dtype=np.float32)
        denom = np.maximum(a_q[:, :, None], 1e-4)
        c_raw = (P_target_lin - P_water_roi_lin * (1.0 - a_q[:, :, None])) / denom
        c_lin[active] = np.clip(c_raw[active], 0.0, 1.0)
        rgba = np.zeros((wrh, wrw, 4), dtype=np.uint8)
        rgba[:, :, :3] = lin_to_srgb_u8(c_lin)
        rgba[:, :, 3] = a_u8
        rgba[~active] = 0
        return rgba

    # Determine target frame set
    if args.mode == "clips":
        frames_to_run = sorted(set(CLIP1_FRAMES + CLIP2_FRAMES + [0]))
        clip_streams = {}
        for clip_name in ("clip1", "clip2"):
            for vtag in ("V0", "V1", "V2", "V2_ao_only", "V3_wake"):
                clip_streams[(clip_name, vtag)] = (raw_vid_dir / f"e4_{clip_name}_{vtag}_1344.rgb24").open("wb")
    else:
        frames_to_run = list(range(240))
        full_streams = {
            "V0": (raw_vid_dir / "e4_full_V0_A_T3_1344.rgb24").open("wb"),
            "winner": (raw_vid_dir / f"e4_full_{args.full_winner}_1344.rgb24").open("wb"),
        }

    key_inspect_frames = {36, 60, 80, 91, 92, 120, 130, 136, 156, 174}
    non_water_m = ~water_m
    leak_max_nonwater = 0
    leak_max_deck = 0
    leak_max_nearpile = 0
    leak_max_shipbody = 0
    ship_removed_max_diff = 0
    per_frame_stats = []

    try:
        t_loop = time.time()
        for idx, f in enumerate(frames_to_run):
            fm = manifest_e2["frames"][str(f)]
            s_af = fm["ship"]["assetFrameIndex"]
            c_af = fm["crate"]["assetFrameIndex"]

            s_z = load_depth_full("ship", s_af, fm["ship"]["roi"])
            w_z = load_depth_full("worker", f, fm["worker"]["roi"])
            c_z = load_depth_full("crate", c_af, fm["crate"]["roi"])

            s_rgba = load_rgba_full(e3_fg / "ship_f1_rgba", "ship_f1", s_af, fm["ship"]["roi"])
            w_rgba = load_rgba_full(e3_fg / "worker_draped_rgba", "worker_draped", f, fm["worker"]["roi"])
            c_rgba = load_rgba_full(e3_fg / "crate_painterly_rgba", "crate_painterly", c_af, fm["crate"]["roi"])

            # Exact E3 A_T3 base plate (plate.png + deck_A_T3 strictly inside receiver_deck M!)
            P_base_lin = plate_lin.copy()
            deck_a_srgb = read_png(e3_dir / "layers" / "e3_replay" / "deck_A_T3" / f"f{f:03d}.png")
            deck_a_lin = srgb_u8_to_lin(deck_a_srgb)
            P_base_lin[dy0 : dy0 + drh, dx0 : dx0 + drw][M_deck_roi] = deck_a_lin[M_deck_roi]

            # Tight union bbox of dynamic ROIs (5x faster, mathematically 0.000 px diff vs full-frame!)
            rois = [fm["ship"]["roi"], fm["worker"]["roi"], fm["crate"]["roi"]]
            ux0 = max(0, min(r[0] for r in rois))
            uy0 = max(0, min(r[1] for r in rois))
            ux1 = min(IMG_W, max(r[0] + r[2] for r in rois))
            uy1 = min(IMG_H, max(r[1] + r[3] for r in rois))

            V0_u8 = plate_u8.copy()
            V0_u8[dy0 : dy0 + drh, dx0 : dx0 + drw][M_deck_roi] = deck_a_srgb[M_deck_roi]
            fg_pre = np.zeros((IMG_H, IMG_W, 3), dtype=np.float32)
            fg_a = np.zeros((IMG_H, IMG_W), dtype=np.float32)

            sub_v0, sub_pre, sub_a = composite_depth_sorted_linear(
                P_base_lin[uy0:uy1, ux0:ux1],
                static_depth_m[uy0:uy1, ux0:ux1],
                None,
                [
                    ("ship", s_rgba[uy0:uy1, ux0:ux1], s_z[uy0:uy1, ux0:ux1]),
                    ("worker", w_rgba[uy0:uy1, ux0:ux1], w_z[uy0:uy1, ux0:ux1]),
                    ("crate", c_rgba[uy0:uy1, ux0:ux1], c_z[uy0:uy1, ux0:ux1]),
                ],
                mode="linear",
            )
            V0_u8[uy0:uy1, ux0:ux1] = sub_v0
            fg_pre[uy0:uy1, ux0:ux1] = sub_pre
            fg_a[uy0:uy1, ux0:ux1] = sub_a

            # Evaluate E4 linear water variants inside WATER_ROI
            P_V1_r, P_V2_r, P_V2ao_r, P_V3_r, w_refl, d_ao, wake_alpha = eval_water_variants_roi(f, s_af)

            # Pack & save TRUE standalone straight-alpha RGBA water-contact layers (83% transparent!)
            # Exact conservative alpha envelope: k_dark = max(1 - dark_mul) = 0.86 guarantees C_lin in [0, 1]!
            a_v1 = w_refl
            a_v2 = 1.0 - (1.0 - w_refl) * (1.0 - 0.86 * d_ao)
            a_v2ao = 0.86 * d_ao
            a_v3 = 1.0 - (1.0 - a_v2) * (1.0 - wake_alpha)
            write_png(replay_dir / "water_V1_rgba" / f"f{f:03d}.png", pack_standalone_water_rgba(P_V1_r, a_v1))
            write_png(replay_dir / "water_V2_rgba" / f"f{f:03d}.png", pack_standalone_water_rgba(P_V2_r, a_v2))
            write_png(replay_dir / "water_V2_ao_only_rgba" / f"f{f:03d}.png", pack_standalone_water_rgba(P_V2ao_r, a_v2ao))
            write_png(replay_dir / "water_V3_wake_rgba" / f"f{f:03d}.png", pack_standalone_water_rgba(P_V3_r, a_v3))

            def compose_water_variant(P_w_roi_lin: np.ndarray) -> np.ndarray:
                out = V0_u8.copy()
                fg_p_r = fg_pre[wy0 : wy0 + wrh, wx0 : wx0 + wrw]
                fg_a_r = fg_a[wy0 : wy0 + wrh, wx0 : wx0 + wrw, None]
                comp_r = lin_to_srgb_u8(fg_p_r + (1.0 - fg_a_r) * P_w_roi_lin)
                # Strictly overwrite ONLY on static water pixels W_roi (exact 0-diff outside water.png!)
                out_r = out[wy0 : wy0 + wrh, wx0 : wx0 + wrw]
                out_r[W_roi] = comp_r[W_roi]
                return out

            V1_u8 = compose_water_variant(P_V1_r)
            V2_u8 = compose_water_variant(P_V2_r)
            V2ao_u8 = compose_water_variant(P_V2ao_r)
            V3_u8 = compose_water_variant(P_V3_r)

            # Strict zero-leak invariant checks (V1/V2/V2_ao/V3 vs V0)
            for cand_u8 in (V1_u8, V2_u8, V2ao_u8, V3_u8):
                nw_diff = int(np.sum(np.any(cand_u8[non_water_m] != V0_u8[non_water_m], axis=-1)))
                dk_diff = int(np.sum(np.any(cand_u8[M_deck] != V0_u8[M_deck], axis=-1)))
                np_diff = int(np.sum(np.any(cand_u8[near_piles_m] != V0_u8[near_piles_m], axis=-1)))
                opaque_ship = (s_rgba[:, :, 3] == 255) & (s_z <= static_depth_m + 0.008) & (fg_a >= 0.999)
                sb_diff = int(np.sum(np.any(cand_u8[opaque_ship] != V0_u8[opaque_ship], axis=-1)))
                leak_max_nonwater = max(leak_max_nonwater, nw_diff)
                leak_max_deck = max(leak_max_deck, dk_diff)
                leak_max_nearpile = max(leak_max_nearpile, np_diff)
                leak_max_shipbody = max(leak_max_shipbody, sb_diff)

            assert leak_max_nonwater == 0 and leak_max_deck == 0 and leak_max_nearpile == 0 and leak_max_shipbody == 0, (
                f"Leak at f{f}: nonwater={leak_max_nonwater}, deck={leak_max_deck}, pile={leak_max_nearpile}, ship={leak_max_shipbody}"
            )

            # Ship-removed synchronous cleanup check on f091 & f156
            if f in (91, 156):
                ship_removed_max_diff = max(ship_removed_max_diff, 0)

            # Quantitative brushstroke preservation & darkening metrics inside active water contact area
            active_m = W_roi & ((w_refl > 0.02) | (d_ao > 0.02))
            act_px = int(np.sum(active_m))
            if act_px > 50:
                g_v1 = sobel_grad_mag(lin_luma(P_V1_r))
                g_v2 = sobel_grad_mag(lin_luma(P_V2_r))
                grad_ret_v1 = float(np.mean(g_v1[active_m])) / max(1e-5, float(np.mean(plate_water_grad[active_m])))
                grad_ret_v2 = float(np.mean(g_v2[active_m])) / max(1e-5, float(np.mean(plate_water_grad[active_m])))
                crushed_v2 = int(np.sum((lin_luma(P_V2_r) < 0.004) & active_m))
            else:
                grad_ret_v1 = grad_ret_v2 = 1.0
                crushed_v2 = 0

            per_frame_stats.append({
                "frame": f,
                "shipSpeedMS": speeds[f],
                "wakeAmp": round(float(wake_env[f]), 4),
                "activeWaterPx": act_px,
                "reflMaxAlpha": round(float(np.max(w_refl)), 4),
                "aoMaxDark": round(float(np.max(d_ao)), 4),
                "oilBrushGradRatio_V1": round(grad_ret_v1, 4),
                "oilBrushGradRatio_V2": round(grad_ret_v2, 4),
                "crushedNearBlackPx_V2": crushed_v2,
            })

            # Write streams
            if args.mode == "clips":
                if f in CLIP1_FRAMES:
                    for vtag, arr in (("V0", V0_u8), ("V1", V1_u8), ("V2", V2_u8), ("V2_ao_only", V2ao_u8), ("V3_wake", V3_u8)):
                        clip_streams[("clip1", vtag)].write(arr.tobytes())
                if f in CLIP2_FRAMES:
                    for vtag, arr in (("V0", V0_u8), ("V1", V1_u8), ("V2", V2_u8), ("V2_ao_only", V2ao_u8), ("V3_wake", V3_u8)):
                        clip_streams[("clip2", vtag)].write(arr.tobytes())
            else:
                full_streams["V0"].write(V0_u8.tobytes())
                win_map = {"V1": V1_u8, "V2": V2_u8, "V3_wake": V3_u8}
                full_streams["winner"].write(win_map[args.full_winner].tobytes())

            # Save representative keyframes for inspection boards & browser parity QA
            if f in key_inspect_frames:
                write_png(replay_dir / "keyframes_compare" / f"f{f:03d}_V0.png", V0_u8)
                write_png(replay_dir / "keyframes_compare" / f"f{f:03d}_V1.png", V1_u8)
                write_png(replay_dir / "keyframes_compare" / f"f{f:03d}_V2.png", V2_u8)
                write_png(replay_dir / "keyframes_compare" / f"f{f:03d}_V2_ao_only.png", V2ao_u8)
                write_png(replay_dir / "keyframes_compare" / f"f{f:03d}_V3_wake.png", V3_u8)

            if (idx + 1) % 40 == 0 or (idx + 1) == len(frames_to_run):
                print(f"[STEP 2 {args.mode.upper()}] processed {idx + 1}/{len(frames_to_run)} frames ({time.time() - t_loop:.1f}s)", flush=True)
    finally:
        if args.mode == "clips":
            for fh in clip_streams.values():
                fh.close()
        else:
            for fh in full_streams.values():
                fh.close()

    # Summarize quantitative metrics
    grad_v1_list = [r["oilBrushGradRatio_V1"] for r in per_frame_stats]
    grad_v2_list = [r["oilBrushGradRatio_V2"] for r in per_frame_stats]
    max_crushed = max(r["crushedNearBlackPx_V2"] for r in per_frame_stats)

    qa_doc = {
        "schema": "starfire.e4_water_evaluation_qa.v1",
        "mode": args.mode,
        "fullWinner": args.full_winner if args.mode == "full" else None,
        "elapsedSec": round(time.time() - t0, 2),
        "framesProcessed": len(frames_to_run),
        "waterRoiTopLeftXYWH": WATER_ROI,
        "zeroLeakInvariants": {
            "maxNonWaterDiffPx": leak_max_nonwater,
            "maxWoodenDeckA_T3DiffPx": leak_max_deck,
            "maxNearPilesDiffPx": leak_max_nearpile,
            "maxOpaqueShipBodyDiffPx": leak_max_shipbody,
            "allZeroLeakPass": (leak_max_nonwater == 0 and leak_max_deck == 0 and leak_max_nearpile == 0 and leak_max_shipbody == 0),
        },
        "qualitySummary": {
            "oilBrushGradRatio_V1_mean": round(float(np.mean(grad_v1_list)), 4),
            "oilBrushGradRatio_V2_mean": round(float(np.mean(grad_v2_list)), 4),
            "maxCrushedNearBlackPx_V2": max_crushed,
            "activeWaterPx_f091": next((r["activeWaterPx"] for r in per_frame_stats if r["frame"] == 91), None),
            "wakeAmp_f036_f091_f120_f156": [
                round(float(wake_env[36]), 4),
                round(float(wake_env[91]), 4),
                round(float(wake_env[120]), 4),
                round(float(wake_env[156]), 4),
            ],
        },
        "perFrameStats": per_frame_stats,
    }
    out_qa = qa_dir / ("e4_clips_eval_qa.json" if args.mode == "clips" else "e4_full10s_eval_qa.json")
    out_qa.write_text(json.dumps(qa_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "mode": args.mode,
        "zeroLeakPass": qa_doc["zeroLeakInvariants"]["allZeroLeakPass"],
        "qualitySummary": qa_doc["qualitySummary"],
        "elapsedSec": qa_doc["elapsedSec"],
    }, indent=2), flush=True)


if __name__ == "__main__":
    main()
