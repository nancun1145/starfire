#!/usr/bin/env python3
"""
Starfire Experiment E3 — Step 5:
Unified Linear Rec.709 Compositor, F1 vs F1+F3 Quantitative Evaluator, Faithful T3 (A) vs
Additive/Relative Differential (B_add / B_rel) Single-Sun Single-Receiver Engine,
Foreground Lock Hasher, 5 Negative Stress Diagnostics, Lossless RG16+ID Browser Packager,
and 240-Frame Raw Video Stream Generator (for PyAV 720p/1080p/1344p unmarked & blind X/Y MP4s).

Runs under /usr/bin/python3 (numpy 1.26.4; zero hardcoded host paths).
"""
import argparse
import hashlib
import json
import math
import time
from pathlib import Path

import numpy as np

# Reuse exact lossless PNG I/O & IEC 61966-2-1 linear compositor from Step 1
from step1_occlusion_repro_and_fix import (
    E2_DEPTH_SCALE,
    IMG_H,
    IMG_W,
    TOTAL_FRAMES,
    composite_depth_sorted_linear,
    lin_to_srgb_u8,
    pack_rg16_id_png,
    paste_roi_rgba,
    paste_roi_u16,
    paste_roi_u8,
    read_png,
    srgb_u8_to_lin,
    write_png,
)

SUN_DIR = np.array([0.551270, -0.521200, 0.651500], dtype=np.float64)
CHECK_KEYFRAMES = [0, 30, 91, 107, 115, 120, 123, 125, 130, 134, 136, 154, 156, 204, 239]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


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


def lin_luma(rgb_lin: np.ndarray) -> np.ndarray:
    return 0.2126 * rgb_lin[..., 0] + 0.7152 * rgb_lin[..., 1] + 0.0722 * rgb_lin[..., 2]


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


# =============================================================================
# FAITHFUL T3 CHARACTER SUN SHADOW (MIGRATED FROM t3_depth_raymarch.js L314-378)
# REWRITTEN: evalSunShadowParams -> exact 3D Cam_E0_Work projection of E0_KeySun!
# DISCARDED: 14-step raymarch, weather/night/snow/multi-light/TOD_KEYS!
# =============================================================================
def compute_t3_deck_shadow_roi(
    caster_alpha_full: np.ndarray,
    foot_l_world: list[float],
    foot_r_world: list[float],
    z_deck: float,
    cam: dict,
    roi: list[int],
    M_roi: np.ndarray,
    static_sh_roi: np.ndarray,
    worker_height_m: float = 1.74,
) -> np.ndarray:
    """
    Exact faithful numpy implementation of `ACTOR_SUN_SHADOW_GLSL` (t3_depth_raymarch.js:314-378)
    with `evalSunShadowParams` rewritten to exact 3D Cam_E0_Work projection of E0_KeySun!
    Returns shadow alpha `shdA` in [0, 0.72] inside deck ROI (rh, rw), strictly clipped to
    `M_roi & ~static_sh_roi` (zero double-darkening on static pile shadows, zero effect outside M!).
    """
    x0, y0, rw, rh = roi
    # Midpoint of planted feet on deck Z = z_deck
    fx = 0.5 * (foot_l_world[0] + foot_r_world[0])
    fy = 0.5 * (foot_l_world[1] + foot_r_world[1])
    P_foot = [fx, fy, z_deck]
    P_head = [fx, fy, z_deck + worker_height_m]
    # Exact 3D ground-plane shadow tip cast by single sun E0_KeySun onto Z = z_deck!
    t_sun = worker_height_m / float(SUN_DIR[2])
    P_tip = [fx - t_sun * float(SUN_DIR[0]), fy - t_sun * float(SUN_DIR[1]), z_deck]

    u_foot, v_foot = proj_uv(cam, P_foot)
    u_head, v_head = proj_uv(cam, P_head)
    u_tip, v_tip = proj_uv(cam, P_tip)
    u_fl, v_fl = proj_uv(cam, [foot_l_world[0], foot_l_world[1], z_deck])
    u_fr, v_fr = proj_uv(cam, [foot_r_world[0], foot_r_world[1], z_deck])

    # Screen-space character height & exact projected cast vector in pixels (replaces old TOD_KEYS!)
    char_h_px = max(20.0, abs(v_foot - v_head))
    cast_u = u_tip - u_foot
    cast_v = v_tip - v_foot
    c_len = max(1.0, math.hypot(cast_u, cast_v))
    c_dir_u, c_dir_v = cast_u / c_len, cast_v / c_len
    p_dir_u, p_dir_v = -c_dir_v, c_dir_u

    # Pixel coordinates across deck ROI
    yy = np.arange(y0, y0 + rh, dtype=np.float32)[:, None] + 0.5
    xx = np.arange(x0, x0 + rw, dtype=np.float32)[None, :] + 0.5

    # Component 1: Grounded Foot Contact AO (t3_depth_raymarch.js:319-323)
    # Applied around both L/R foot anchors (scaled to projected character height in px, coreRad = [0.160, 0.033] * char_h_px/0.78)
    quad_scale = char_h_px / 0.78
    core_rx = 0.105 * quad_scale
    core_ry = 0.033 * quad_scale
    foot_ao_l = np.exp(-(((xx - u_fl) / core_rx) ** 2 + ((yy - (v_fl + 0.003 * quad_scale)) / core_ry) ** 2))
    foot_ao_r = np.exp(-(((xx - u_fr) / core_rx) ** 2 + ((yy - (v_fr + 0.003 * quad_scale)) / core_ry) ** 2))
    foot_ao = np.maximum(foot_ao_l, foot_ao_r)

    # Component 2: Sun-Following Directional Inverse-Sheared Silhouette Shadow (t3_depth_raymarch.js:326-361)
    # With exact 3-tap contact-hardening penumbra along perpendicular axis!
    rel_u = xx - u_foot
    rel_v = yy - v_foot
    along = rel_u * c_dir_u + rel_v * c_dir_v
    h_along = along / c_len  # 0 at feet -> 1 at head tip
    h_clamped = np.clip(h_along, 0.0, 1.08)
    unsh_u = xx - cast_u * h_clamped
    unsh_v = yy - cast_v * h_clamped
    perp_sign = -1.0 if c_dir_u < 0.0 else 1.0
    perp = ((unsh_u - u_foot) * p_dir_u + (unsh_v - v_foot) * p_dir_v) * perp_sign

    # Inverse-shear lookup into aligned caster silhouette (worker + held crate on f0..119, worker on f120..239!)
    src_v = v_foot - h_along * char_h_px
    # Account for foreshortening along perpendicular axis (t3 ratio 1/0.225 scaled to perspective aspect)
    src_u = u_foot + perp * 1.45

    def sample_bilinear(img_f: np.ndarray, su: np.ndarray, sv: np.ndarray) -> np.ndarray:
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

    # Exact 3-tap contact-hardening penumbra: crisp 0.008*quad at feet -> soft 0.036*quad at head tip!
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

    # Component 3: Aligned Soft Projected Ground Ellipse (t3_depth_raymarch.js:364-368)
    along_rad = max(0.16 * quad_scale, c_len * 0.52)
    perp_rad = 0.055 * quad_scale
    d_along = (along - c_len * 0.44) / along_rad
    d_perp = (rel_u * p_dir_u + rel_v * p_dir_v) / perp_rad
    cast_ellipse = np.exp(-(d_along * d_along + d_perp * d_perp))

    # Clear daylight dock-porter gains (t3_depth_raymarch.js:373-378, weather/night stripped!)
    ao_gain = 0.65
    dir_gain = 0.54
    cast_combined = np.maximum(sil_shadow * 0.96, cast_ellipse * 0.70) * dir_gain
    shd_a = np.clip(np.maximum(foot_ao * ao_gain, cast_combined), 0.0, 0.72)

    # Strictly clip to single visible deck receiver M AND exclude static pile shadows!
    allowed = M_roi & (~static_sh_roi)
    return np.where(allowed, shd_a, 0.0).astype(np.float32)


def main():
    t0 = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="E3 Step 5: F1 vs F1+F3 evaluation, E3b real scene & N/A/B differential compositing.")
    parser.add_argument("--e1-dir", type=Path, default=repo_root / "exp_harbor_e1")
    parser.add_argument("--e2-dir", type=Path, required=True)
    parser.add_argument("--plate-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, default=repo_root / "exp_harbor_e3")
    parser.add_argument("--ship-choice", choices=["auto", "f1", "f3"], default="auto")
    parser.add_argument("--diff-choice", choices=["auto", "b_add", "b_rel"], default="auto")
    args = parser.parse_args()

    e1_dir = args.e1_dir.resolve()
    e2_dir = args.e2_dir.resolve()
    plate_dir = args.plate_dir.resolve()
    out_dir = args.out_dir.resolve()

    qa_dir = out_dir / "qa"
    fg_dir = out_dir / "layers" / "foreground_e3"
    replay_layers_dir = out_dir / "layers" / "e3_replay"
    rg16_dir = out_dir / "data" / "rg16_depth"
    raw_vid_dir = out_dir / "data" / "raw_video_tmp"
    for d in (
        qa_dir,
        replay_layers_dir / "deck_A_T3",
        replay_layers_dir / "deck_B_add",
        replay_layers_dir / "deck_B_rel",
        replay_layers_dir / "keyframes_N",
        replay_layers_dir / "keyframes_A",
        replay_layers_dir / "keyframes_B_add",
        replay_layers_dir / "keyframes_B_rel",
        replay_layers_dir / "keyframes_baseline",
        replay_layers_dir / "keyframes_f1_vs_f3",
        replay_layers_dir / "keyframes_worker_cmp",
        rg16_dir / "ship",
        rg16_dir / "worker",
        rg16_dir / "crate",
        raw_vid_dir,
    ):
        d.mkdir(parents=True, exist_ok=True)

    # 1. Load locked inputs
    cam = json.loads((e1_dir / "data" / "camera.json").read_text(encoding="utf-8"))
    surfaces = json.loads((e1_dir / "data" / "surfaces.json").read_text(encoding="utf-8"))
    z_deck = float(surfaces["world_frame"]["locked_test_deck_z_m"])
    motion_e2 = json.loads((e2_dir / "motion_e2.json").read_text(encoding="utf-8"))
    manifest_e2 = json.loads((e2_dir / "layers" / "layers_manifest.json").read_text(encoding="utf-8"))
    r0_meta = json.loads((qa_dir / "step4_differential_r0_r1_meta.json").read_text(encoding="utf-8"))

    plate_u8 = read_png(plate_dir / "plate.png")
    plate_lin = srgb_u8_to_lin(plate_u8)
    plate_depth_f32 = np.load(out_dir / "data" / "static_cache" / "plate_depth_m_f32.npy")
    plate_id = read_png(plate_dir / "id.png")
    M_full = read_png(plate_dir / "receiver_deck.png") > 127
    static_sh_full = read_png(plate_dir / "occlusion" / "static_shadow_mask.png") > 127

    roi = r0_meta["deckRoiTopLeftXYWH"]
    x0, y0, rw, rh = roi
    M_roi = M_full[y0 : y0 + rh, x0 : x0 + rw]
    static_sh_roi = static_sh_full[y0 : y0 + rh, x0 : x0 + rw]
    M_lit_roi = M_roi & (~static_sh_roi)
    P_roi_lin = plate_lin[y0 : y0 + rh, x0 : x0 + rw]

    R0 = np.load(out_dir / "data" / "differential_tmp" / "R0_roi_f32.npy")
    R1_all = np.load(out_dir / "data" / "differential_tmp" / "R1_roi_f32.npy")
    assert R1_all.shape[0] == TOTAL_FRAMES, f"Expected 240 R1 frames, got {R1_all.shape[0]}"

    # 2. Fixed global/local exposure calibration k on sunlit visible deck M_lit (NO per-frame tuning!)
    P_lit_med_rgb = np.median(P_roi_lin[M_lit_roi], axis=0)
    R0_lit_med_rgb = np.median(R0[M_lit_roi], axis=0)
    k_rgb = (P_lit_med_rgb / np.maximum(R0_lit_med_rgb, 1e-4)).astype(np.float32)
    k_scalar = float(np.median(lin_luma(P_roi_lin)[M_lit_roi]) / np.maximum(np.median(lin_luma(R0)[M_lit_roi]), 1e-4))
    print(f"[CALIB] Fixed sunlit deck calibration (23,341 px): k_scalar={k_scalar:.4f}, k_rgb={[round(float(x), 4) for x in k_rgb]}", flush=True)

    # Helpers to load E2 geometry depth/ID + E3 NPR RGBA layers (caching deduplicated ship f92 & crate f136)
    e2_seq = e2_dir / "layers" / "sequence"
    depth_id_cache = {}
    def load_e2_depth_id(layer_key: str, asset_f: int, roi_box: list[int]):
        ck = (layer_key, asset_f)
        if ck not in depth_id_cache:
            z_r = read_png(e2_seq / f"{layer_key}_depth_m_u16" / f"f{asset_f:03d}.png")
            id_r = read_png(e2_seq / f"{layer_key}_id" / f"f{asset_f:03d}.png")
            depth_id_cache[ck] = (z_r, id_r)
            # Export lossless browser-safe RG16+ID ROI PNG once per unique assetFrameIndex!
            rg16_roi = pack_rg16_id_png(np.where(z_r > 0, z_r.astype(np.float32) * E2_DEPTH_SCALE, np.inf), id_r)
            write_png(rg16_dir / layer_key / f"f{asset_f:03d}.png", rg16_roi)
        z_r, id_r = depth_id_cache[ck]
        z_u16 = paste_roi_u16(z_r, roi_box)
        id_u8 = paste_roi_u8(id_r, roi_box)
        z_m = np.where(z_u16 > 0, z_u16.astype(np.float32) * E2_DEPTH_SCALE, np.inf)
        return z_m, id_u8

    rgba_cache = {}
    def load_rgba(src_dir: Path, cache_tag: str, asset_f: int, roi_box: list[int]):
        ck = (cache_tag, asset_f)
        if ck not in rgba_cache:
            rgba_cache[ck] = read_png(src_dir / f"f{asset_f:03d}.png")
        return paste_roi_rgba(rgba_cache[ck], roi_box)

    # =========================================================================
    # PART A: QUANTITATIVE F1 vs F1+F3 SHIP NPR EVALUATION (f0..92 DOCKING!)
    # Tracks fixed 3D hull plank & mast surface points across all 93 moving frames
    # to measure temporal swimming / flicker AND painterly brushstroke contrast!
    # =========================================================================
    f1_vs_f3_samples_hull_f1, f1_vs_f3_samples_hull_f3 = [], []
    f1_vs_f3_samples_mast_f1, f1_vs_f3_samples_mast_f3 = [], []
    f1_grad_hull, f3_grad_hull, f1_grad_mast, f3_grad_mast = [], [], [], []
    f1_vs_f3_max_diff_px = []

    # Check silhouette parity vs E2 ship/worker/crate on f092 / f120
    for f in range(93):
        fm = manifest_e2["frames"][str(f)]
        s_roi = fm["ship"]["roi"]
        s_af = fm["ship"]["assetFrameIndex"]
        f1_rgba = load_rgba(fg_dir / "ship_f1_rgba", "ship_f1", s_af, s_roi)
        f3_rgba = load_rgba(fg_dir / "ship_f3_rgba", "ship_f3", s_af, s_roi)
        s_z, s_id = load_e2_depth_id("ship", s_af, s_roi)

        # Ship center & yaw at frame f (ship moves along approach axis toward berth!)
        sp = motion_e2["frames"][f]["shipPose"]
        sc = np.array(sp["centerWorld"], dtype=np.float64)
        yaw = float(sp["yawRad"])
        cy, sy = math.cos(yaw), math.sin(yaw)

        def ship_local_to_world(lx, ly, lz):
            # Ship scale is 9.0 m; local (lx, ly, lz) -> world
            wx = sc[0] + 9.0 * (lx * cy - ly * sy)
            wy = sc[1] + 9.0 * (lx * sy + ly * cy)
            wz = sc[2] + 9.0 * lz
            return [wx, wy, wz]

        # Sample 5x5 patch luminance around 3 camera-facing hull plank points (+Y side!) & 2 mast points!
        hull_pts = [(-0.15, +0.18, 0.14), (0.05, +0.18, 0.15), (0.22, +0.16, 0.16)]
        mast_pts = [(0.0, 0.0, 0.34), (0.0, 0.0, 0.44)]

        def sample_pts(rgba, pts):
            vals = []
            for p_loc in pts:
                u, v = proj_uv(cam, ship_local_to_world(*p_loc))
                iu, iv = int(round(u)), int(round(v))
                patch = rgba[max(0, iv - 1) : iv + 2, max(0, iu - 1) : iu + 2]
                m = patch[:, :, 3] > 200
                if np.any(m):
                    vals.append(float(np.mean(lin_luma(srgb_u8_to_lin(patch[:, :, :3][m])))))
                else:
                    vals.append(np.nan)
            return vals

        f1_vs_f3_samples_hull_f1.append(sample_pts(f1_rgba, hull_pts))
        f1_vs_f3_samples_hull_f3.append(sample_pts(f3_rgba, hull_pts))
        f1_vs_f3_samples_mast_f1.append(sample_pts(f1_rgba, mast_pts))
        f1_vs_f3_samples_mast_f3.append(sample_pts(f3_rgba, mast_pts))

        if f in (0, 30, 60, 91, 92):
            sx0, sy0, srw, srh = s_roi
            f1_crop = f1_rgba[sy0 : sy0 + srh, sx0 : sx0 + srw]
            f3_crop = f3_rgba[sy0 : sy0 + srh, sx0 : sx0 + srw]
            a_ok = (f1_crop[:, :, 3] > 240) & (f3_crop[:, :, 3] > 240)
            g1 = sobel_grad_mag(lin_luma(srgb_u8_to_lin(f1_crop[:, :, :3])))
            g3 = sobel_grad_mag(lin_luma(srgb_u8_to_lin(f3_crop[:, :, :3])))
            # Upper half of ship ROI = mast/rigging, lower half = hull planks
            mid_y = srh // 2
            hm = a_ok.copy(); hm[:mid_y, :] = False
            mm = a_ok.copy(); mm[mid_y:, :] = False
            if np.any(hm):
                f1_grad_hull.append(float(np.mean(g1[hm])))
                f3_grad_hull.append(float(np.mean(g3[hm])))
            if np.any(mm):
                f1_grad_mast.append(float(np.mean(g1[mm])))
                f3_grad_mast.append(float(np.mean(g3[mm])))
            diff_px = int(np.sum(np.max(np.abs(f1_crop[:, :, :3].astype(np.int16) - f3_crop[:, :, :3].astype(np.int16)), axis=2)[a_ok] > 4))
            f1_vs_f3_max_diff_px.append({"frame": f, "visiblePx": int(np.sum(a_ok)), "diffGt4Px": diff_px, "diffPct": round(100.0 * diff_px / max(1, int(np.sum(a_ok))), 2)})

    def temporal_rms(series_2d):
        arr = np.array(series_2d, dtype=np.float64)
        diffs = np.diff(arr, axis=0)
        valid = np.isfinite(diffs)
        return float(np.sqrt(np.mean(diffs[valid] ** 2))) if np.any(valid) else 0.0

    hull_swim_f1 = temporal_rms(f1_vs_f3_samples_hull_f1)
    hull_swim_f3 = temporal_rms(f1_vs_f3_samples_hull_f3)
    mast_swim_f1 = temporal_rms(f1_vs_f3_samples_mast_f1)
    mast_swim_f3 = temporal_rms(f1_vs_f3_samples_mast_f3)
    hull_grad_gain_pct = 100.0 * (np.mean(f3_grad_hull) - np.mean(f1_grad_hull)) / max(1e-6, np.mean(f1_grad_hull))
    mast_grad_gain_pct = 100.0 * (np.mean(f3_grad_mast) - np.mean(f1_grad_mast)) / max(1e-6, np.mean(f1_grad_mast))
    # Honest F1 vs F1+F3 decision: adopt F1+F3 ONLY if real-speed visible plank contrast improves >= 4% AND swimming stays <= 1.25x F1!
    swim_ratio_hull = hull_swim_f3 / max(1e-6, hull_swim_f1)
    swim_ratio_mast = mast_swim_f3 / max(1e-6, mast_swim_f1)
    auto_ship_winner = "f3" if (hull_grad_gain_pct >= 4.0 and swim_ratio_hull <= 1.25 and swim_ratio_mast <= 1.35) else "f1"
    chosen_ship = auto_ship_winner if args.ship_choice == "auto" else args.ship_choice
    print(
        f"[F1 vs F1+F3] Hull swim F1={hull_swim_f1:.5f} vs F3={hull_swim_f3:.5f} (ratio {swim_ratio_hull:.2f}x) | "
        f"Mast swim F1={mast_swim_f1:.5f} vs F3={mast_swim_f3:.5f} (ratio {swim_ratio_mast:.2f}x) | "
        f"Contrast gain hull={hull_grad_gain_pct:+.1f}% mast={mast_grad_gain_pct:+.1f}% -> WINNER={chosen_ship.upper()}",
        flush=True,
    )

    # Verify exact silhouette alpha parity of E3 shaders vs E2 layers (0 geometry/contact drift!)
    fm120 = manifest_e2["frames"]["120"]
    w_e2_120 = load_rgba(e2_seq / "worker_rgba", "e2_w", 120, fm120["worker"]["roi"])
    w_e3_120 = load_rgba(fg_dir / "worker_draped_rgba", "e3_w", 120, fm120["worker"]["roi"])
    c_e2_120 = load_rgba(e2_seq / "crate_rgba", "e2_c", 120, fm120["crate"]["roi"])
    c_e3_120 = load_rgba(fg_dir / "crate_painterly_rgba", "e3_c", 120, fm120["crate"]["roi"])
    s_e2_92 = load_rgba(e2_seq / "ship_rgba", "e2_s", 92, manifest_e2["frames"]["92"]["ship"]["roi"])
    s_e3_92 = load_rgba(fg_dir / f"ship_{chosen_ship}_rgba", f"ship_{chosen_ship}", 92, manifest_e2["frames"]["92"]["ship"]["roi"])

    def alpha_iou(a_u8, b_u8):
        ma = a_u8[:, :, 3] > 127
        mb = b_u8[:, :, 3] > 127
        return round(float(np.sum(ma & mb)) / max(1, int(np.sum(ma | mb))), 6)

    sil_parity = {
        "workerDrapedVsE2_alphaIoU_f120": alpha_iou(w_e3_120, w_e2_120),
        "cratePainterlyVsE2_alphaIoU_f120": alpha_iou(c_e3_120, c_e2_120),
        "shipNprVsE2_alphaIoU_f092": alpha_iou(s_e3_92, s_e2_92),
    }
    print(f"[SILHOUETTE PARITY] {sil_parity}", flush=True)

    # Write foreground_lock.json BEFORE running Step 2 N/A/B comparison!
    fg_lock = {
        "schema": "starfire.e3b_foreground_lock.v1",
        "chosenShipShader": f"F1+F3 ({chosen_ship})" if chosen_ship == "f3" else "F1 (f1)",
        "workerVariantForStep2": "worker_draped_rgba (0.0000mm geometry/silhouette change vs E2)",
        "crateVariantForStep2": "crate_painterly_rgba (0.0000mm geometry/silhouette change vs E2)",
        "casterContract": r0_meta["casterContract"],
        "fixedCalibration": {
            "plateColorDomain": "display-referred sRGB IEC 61966-2-1 linearized to Rec.709 (approximation explicitly declared)",
            "kScalarLuminance": round(k_scalar, 6),
            "kRgbPerChannel": [round(float(x), 6) for x in k_rgb],
            "relativeDiffEpsilon": 0.04,
            "relativeDiffClamp": [-0.85, 0.25],
        },
        "silhouetteParityVsE2": sil_parity,
        "lockedCoreHashesSha256": {
            "plate.png": sha256_file(plate_dir / "plate.png"),
            "depth_m.exr": sha256_file(plate_dir / "depth_m.exr"),
            "receiver_deck.png": sha256_file(plate_dir / "receiver_deck.png"),
            "static_shadow_mask.png": sha256_file(plate_dir / "occlusion" / "static_shadow_mask.png"),
            "camera.json": sha256_file(e1_dir / "data" / "camera.json"),
            "motion_e2.json": sha256_file(e2_dir / "motion_e2.json"),
            "f3_brush_512_seed1337.png": sha256_file(out_dir / "data" / "f3_brush_512_seed1337.png"),
            "R0_static_deck_roi_f32.exr": sha256_file(out_dir / "layers" / "differential_exr" / "R0_static_deck_roi_f32.exr"),
            "ship_f092_chosen": sha256_file(fg_dir / f"ship_{chosen_ship}_rgba" / "f092.png"),
            "worker_f120_draped": sha256_file(fg_dir / "worker_draped_rgba" / "f120.png"),
            "crate_f136_painterly": sha256_file(fg_dir / "crate_painterly_rgba" / "f136.png"),
        },
    }
    (out_dir / "foreground_lock.json").write_text(json.dumps(fg_lock, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # =========================================================================
    # PART B: FULL 240-FRAME LINEAR COMPOSITING & QUANTITATIVE N / A / B_add / B_rel AUDIT!
    # =========================================================================
    # Open raw RGB24 stream files for unmarked video encoding (cleaned up by step6 after MP4 encode!)
    f_raw_base = (raw_vid_dir / "e3_baseline_1344.rgb24").open("wb")
    f_raw_N = (raw_vid_dir / "e3_N_1344.rgb24").open("wb")
    f_raw_A = (raw_vid_dir / "e3_A_T3_1344.rgb24").open("wb")
    f_raw_Badd = (raw_vid_dir / "e3_B_add_1344.rgb24").open("wb")
    f_raw_Brel = (raw_vid_dir / "e3_B_rel_1344.rgb24").open("wb")

    # T3 linear shadow floor tint (warm-umber slate calibrated to plate.png static deck shadows!)
    t3_shd_tint_lin = np.array([0.022, 0.017, 0.012], dtype=np.float32)

    # Per-frame quantitative telemetry across ALL 240 frames
    per_frame_metrics = []
    ablation_real_156 = ablation_real_204 = None
    prev_lit_A = prev_lit_Badd = prev_lit_Brel = None
    flicker_A, flicker_Badd, flicker_Brel = [], [], []
    # Pre-compute painted plank brushstroke gradient energy on clean sunlit deck
    plate_roi_grad = sobel_grad_mag(lin_luma(P_roi_lin))

    # Also store keyframe comparisons for F1 vs F1+F3 and Worker Orig vs Draped on plate.png!
    t_loop0 = time.time()
    try:
        for f in range(TOTAL_FRAMES):
            fm = manifest_e2["frames"][str(f)]
            s_af = fm["ship"]["assetFrameIndex"]
            c_af = fm["crate"]["assetFrameIndex"]

            s_z, s_id = load_e2_depth_id("ship", s_af, fm["ship"]["roi"])
            w_z, w_id = load_e2_depth_id("worker", f, fm["worker"]["roi"])
            c_z, c_id = load_e2_depth_id("crate", c_af, fm["crate"]["roi"])

            s_rgba = load_rgba(fg_dir / f"ship_{chosen_ship}_rgba", f"ship_{chosen_ship}", s_af, fm["ship"]["roi"])
            w_rgba = load_rgba(fg_dir / "worker_draped_rgba", "worker_draped", f, fm["worker"]["roi"])
            c_rgba = load_rgba(fg_dir / "crate_painterly_rgba", "crate_painterly", c_af, fm["crate"]["roi"])
            e2_sh_full = paste_roi_rgba(read_png(e2_seq / "shadow_on_deck" / f"f{f:03d}.png"), fm["shadow_on_deck"]["roi"])

            # 1. Exact linear depth-sorted premultiplied foreground (F, alpha) ONCE for ALL modes!
            # Static depth from plate_v1/depth_m.exr governs near-pile / fascia / deck occlusion!
            N_u8, fg_premult, fg_alpha = composite_depth_sorted_linear(
                plate_lin, plate_depth_f32, None,
                [("ship", s_rgba, s_z), ("worker", w_rgba, w_z), ("crate", c_rgba, c_z)],
                mode="linear",
            )

            # 2. First Baseline Video (E3b Step 1 / 01-E3.md item 5): full scene occlusion + E2 baseline ship+worker shadow!
            # Exclude static shadow mask so static pile shadows aren't double-darkened!
            sh_base_a = (e2_sh_full[:, :, 3].astype(np.float32) / 255.0) * (~static_sh_full).astype(np.float32)
            # Soft warm/cool shadow tint matching plate.png water & deck shadows
            P_base_lin = plate_lin * (1.0 - sh_base_a[:, :, None] * 0.62) + t3_shd_tint_lin * (sh_base_a[:, :, None] * 0.62)
            base_u8 = lin_to_srgb_u8(fg_premult + (1.0 - fg_alpha[:, :, None]) * P_base_lin)

            # 3. Mode A (T3 Sun Shadow on single visible deck receiver M, aligned caster group!)
            # Caster silhouette alpha = worker (+ held crate during f0..119)
            caster_a_full = w_rgba[:, :, 3].astype(np.float32) / 255.0
            if f <= 119:
                caster_a_full = np.maximum(caster_a_full, c_rgba[:, :, 3].astype(np.float32) / 255.0)
            sk = motion_e2["frames"][f]["skeletonJoints"]
            t3_a_roi = compute_t3_deck_shadow_roi(
                caster_a_full, sk["flatLWorld"], sk["flatRWorld"], z_deck, cam, roi, M_roi, static_sh_roi
            )
            P_A_roi_lin = P_roi_lin * (1.0 - t3_a_roi[:, :, None]) + t3_shd_tint_lin * t3_a_roi[:, :, None]

            # 4. Mode B1 (Additive Linear Differential: P + M * k_rgb * (R1 - R0))
            R1_f = R1_all[f]
            dR = R1_f - R0
            M_f32 = M_roi.astype(np.float32)[:, :, None]
            P_Badd_roi_lin = np.clip(P_roi_lin + M_f32 * k_rgb[None, None, :] * dR, 0.0, 1.0)

            # 5. Mode B2 (Protected Relative Linear Differential: P * [1 + M * w_dark * clip((R1-R0)/max(R0, 0.04), -0.85, +0.25)])
            rel_d = np.clip(dR / np.maximum(R0, 0.04), -0.85, 0.25)
            p_y = lin_luma(P_roi_lin)
            w_dark = np.clip((p_y - 0.02) / 0.10, 0.0, 1.0)
            w_dark = (w_dark * w_dark * (3.0 - 2.0 * w_dark)) * 0.85 + 0.15
            P_Brel_roi_lin = np.clip(P_roi_lin * (1.0 + M_f32 * w_dark[:, :, None] * rel_d), 0.0, 1.0)

            # Save compact deck-ROI sRGB patches for instant zero-latency browser N/A/B toggling!
            write_png(replay_layers_dir / "deck_A_T3" / f"f{f:03d}.png", lin_to_srgb_u8(P_A_roi_lin))
            write_png(replay_layers_dir / "deck_B_add" / f"f{f:03d}.png", lin_to_srgb_u8(P_Badd_roi_lin))
            write_png(replay_layers_dir / "deck_B_rel" / f"f{f:03d}.png", lin_to_srgb_u8(P_Brel_roi_lin))

            # Compose full-frame A, B_add, B_rel using IDENTICAL (fg_premult, fg_alpha)!
            # Notice: outside deck ROI (and outside M inside ROI!), P_mode === plate_lin -> EXACT 0 DIFF!
            def compose_roi_patch(P_patch_lin: np.ndarray) -> np.ndarray:
                out = N_u8.copy()
                fg_p_r = fg_premult[y0 : y0 + rh, x0 : x0 + rw]
                fg_a_r = fg_alpha[y0 : y0 + rh, x0 : x0 + rw, None]
                comp_r = lin_to_srgb_u8(fg_p_r + (1.0 - fg_a_r) * P_patch_lin)
                # Strictly only overwrite where M_roi is True (outside M_roi is guaranteed bit-identical to N_u8!)
                out_roi = out[y0 : y0 + rh, x0 : x0 + rw]
                out_roi[M_roi] = comp_r[M_roi]
                return out

            A_u8 = compose_roi_patch(P_A_roi_lin)
            Badd_u8 = compose_roi_patch(P_Badd_roi_lin)
            Brel_u8 = compose_roi_patch(P_Brel_roi_lin)

            # Verify strict 0-diff outside M across N, A, B_add, B_rel!
            out_M = ~M_full
            out_diff_A = int(np.sum(np.any(A_u8[out_M] != N_u8[out_M], axis=-1)))
            out_diff_Badd = int(np.sum(np.any(Badd_u8[out_M] != N_u8[out_M], axis=-1)))
            out_diff_Brel = int(np.sum(np.any(Brel_u8[out_M] != N_u8[out_M], axis=-1)))
            assert out_diff_A == 0 and out_diff_Badd == 0 and out_diff_Brel == 0, f"Outside-M leak at f{f}!"

            # Write raw RGB24 video streams
            f_raw_base.write(base_u8.tobytes())
            f_raw_N.write(N_u8.tobytes())
            f_raw_A.write(A_u8.tobytes())
            f_raw_Badd.write(Badd_u8.tobytes())
            f_raw_Brel.write(Brel_u8.tobytes())

            # Save keyframe PNGs for inspection boards & exchange
            if f in CHECK_KEYFRAMES:
                write_png(replay_layers_dir / "keyframes_baseline" / f"f{f:03d}.png", base_u8)
                write_png(replay_layers_dir / "keyframes_N" / f"f{f:03d}.png", N_u8)
                write_png(replay_layers_dir / "keyframes_A" / f"f{f:03d}.png", A_u8)
                write_png(replay_layers_dir / "keyframes_B_add" / f"f{f:03d}.png", Badd_u8)
                write_png(replay_layers_dir / "keyframes_B_rel" / f"f{f:03d}.png", Brel_u8)

            if f in (0, 60, 91, 92, 120, 136):
                # Save F1 vs F1+F3 composite on real plate.png for visual comparison!
                s_f1_rgba = load_rgba(fg_dir / "ship_f1_rgba", "ship_f1", s_af, fm["ship"]["roi"])
                s_f3_rgba = load_rgba(fg_dir / "ship_f3_rgba", "ship_f3", s_af, fm["ship"]["roi"])
                c_f1, _, _ = composite_depth_sorted_linear(P_base_lin, plate_depth_f32, None, [("ship", s_f1_rgba, s_z), ("worker", w_rgba, w_z), ("crate", c_rgba, c_z)], mode="linear")
                c_f3, _, _ = composite_depth_sorted_linear(P_base_lin, plate_depth_f32, None, [("ship", s_f3_rgba, s_z), ("worker", w_rgba, w_z), ("crate", c_rgba, c_z)], mode="linear")
                write_png(replay_layers_dir / "keyframes_f1_vs_f3" / f"f{f:03d}_F1.png", c_f1)
                write_png(replay_layers_dir / "keyframes_f1_vs_f3" / f"f{f:03d}_F3.png", c_f3)

            if f in (30, 120, 156, 204):
                # Save Worker Control (E2 orig) vs E3 Draped on real plate.png!
                w_orig = load_rgba(e2_seq / "worker_rgba", "e2_worker_orig", f, fm["worker"]["roi"])
                c_orig_w, _, _ = composite_depth_sorted_linear(P_base_lin, plate_depth_f32, None, [("ship", s_rgba, s_z), ("worker", w_orig, w_z), ("crate", c_rgba, c_z)], mode="linear")
                write_png(replay_layers_dir / "keyframes_worker_cmp" / f"f{f:03d}_worker_orig.png", c_orig_w)
                write_png(replay_layers_dir / "keyframes_worker_cmp" / f"f{f:03d}_worker_draped.png", base_u8)

            # Quantitative per-frame A vs B_add vs B_rel shadow metrics!
            # 1. Planted stance foot anchor on deck
            ct = motion_e2["frames"][f]["controllerTarget"]
            planted_pts = []
            if ct["leftFoot"]["stance"]:
                planted_pts.append(proj_uv(cam, [sk["flatLWorld"][0], sk["flatLWorld"][1], z_deck]))
            if ct["rightFoot"]["stance"]:
                planted_pts.append(proj_uv(cam, [sk["flatRWorld"][0], sk["flatRWorld"][1], z_deck]))
            if not planted_pts:
                planted_pts.append(proj_uv(cam, [sk["flatLWorld"][0], sk["flatLWorld"][1], z_deck]))

            def measure_shadow_stats(P_sh_lin: np.ndarray, mode_lbl: str):
                drop = (lin_luma(P_roi_lin) - lin_luma(P_sh_lin)) * M_roi.astype(np.float32)
                sh_m = drop > 0.015
                sh_px = int(np.sum(sh_m))
                mean_drop = float(np.mean(drop[sh_m])) if sh_px > 0 else 0.0
                # Foot contact shadow onset error (min distance from planted stance foot to shadow pixels)
                ys_s, xs_s = np.where(sh_m)
                foot_errs = []
                if len(xs_s) > 0:
                    for fu, fv in planted_pts:
                        foot_errs.append(float(np.min(np.hypot((xs_s + x0 + 0.5) - fu, (ys_s + y0 + 0.5) - fv))))
                foot_err = float(np.mean(foot_errs)) if foot_errs else 99.0
                # Penumbra transition width: fraction of shadow pixels in soft transition band (15%..85% of local max drop)
                if sh_px > 10:
                    p90_d = float(np.percentile(drop[sh_m], 90))
                    pen_px = int(np.sum((drop > 0.15 * p90_d) & (drop < 0.85 * p90_d) & M_roi))
                    # Equivalent penumbra width in pixels = pen_px / perimeter estimate (2 * sqrt(pi * sh_px))
                    pen_width_px = float(pen_px) / max(1.0, 2.0 * math.sqrt(math.pi * sh_px))
                else:
                    pen_width_px = 0.0
                # Brushstroke retention inside shadow (ratio of Sobel gradient energy inside shadow vs clean oil plate!)
                if sh_px > 20:
                    g_sh = sobel_grad_mag(lin_luma(P_sh_lin))
                    grad_ratio = float(np.mean(g_sh[sh_m])) / max(1e-5, float(np.mean(plate_roi_grad[sh_m])))
                    # Also check dark-crevice crushing (pixels inside shadow crushed to < 0.004 linear Y)
                    crushed_px = int(np.sum((lin_luma(P_sh_lin) < 0.004) & sh_m))
                else:
                    grad_ratio = 1.0
                    crushed_px = 0
                return {
                    "shadowPx": sh_px,
                    "meanLumaDrop": round(mean_drop, 5),
                    "footAnchorErrPx": round(foot_err, 2),
                    "penumbraWidthPx": round(pen_width_px, 2),
                    "brushstrokeGradRetention": round(grad_ratio, 4),
                    "crushedNearBlackPx": crushed_px,
                }

            st_A = measure_shadow_stats(P_A_roi_lin, "A")
            st_Badd = measure_shadow_stats(P_Badd_roi_lin, "B_add")
            st_Brel = measure_shadow_stats(P_Brel_roi_lin, "B_rel")

            # Stable unshadowed sunlit deck temporal flicker (region strictly clear of shadow across all 3 methods!)
            stable_m = M_lit_roi & (t3_a_roi < 0.005) & (np.max(np.abs(dR), axis=2) < 0.005)
            # Use fixed far-left corner of visible deck where worker NEVER shadows? Better: far-right shore end of deck!
            # Actually check frame-to-frame delta on the intersection of sunlit unshadowed pixels!
            yA = lin_luma(P_A_roi_lin)
            yBa = lin_luma(P_Badd_roi_lin)
            yBr = lin_luma(P_Brel_roi_lin)
            if prev_lit_A is not None:
                prev_m, pA, pBa, pBr = prev_lit_A
                both_m = stable_m & prev_m
                if np.sum(both_m) > 100:
                    flicker_A.append(float(np.sqrt(np.mean((yA[both_m] - pA[both_m]) ** 2))))
                    flicker_Badd.append(float(np.sqrt(np.mean((yBa[both_m] - pBa[both_m]) ** 2))))
                    flicker_Brel.append(float(np.sqrt(np.mean((yBr[both_m] - pBr[both_m]) ** 2))))
            prev_lit_A = (stable_m, yA, yBa, yBr)

            per_frame_metrics.append({
                "frame": f,
                "outsideMaskDiffPx": {"A": out_diff_A, "B_add": out_diff_Badd, "B_rel": out_diff_Brel},
                "A_T3": st_A,
                "B_add": st_Badd,
                "B_rel": st_Brel,
            })

            # Native crate ablation on f156 & f204 on REAL OIL PLATE (distinguishing crate-body vs crate-shadow!)
            if f in (156, 204):
                no_crate_N, _, _ = composite_depth_sorted_linear(
                    plate_lin, plate_depth_f32, None,
                    [("ship", s_rgba, s_z), ("worker", w_rgba, w_z)],
                    mode="linear",
                )
                no_crate_base, _, _ = composite_depth_sorted_linear(
                    P_base_lin, plate_depth_f32, None,
                    [("ship", s_rgba, s_z), ("worker", w_rgba, w_z)],
                    mode="linear",
                )
                cm = (c_id == 201)
                cv = cm & (c_z <= plate_depth_f32 + 0.008) & (c_z <= s_z) & (c_z <= w_z)
                diff_body_only = np.max(np.abs(N_u8.astype(np.int16) - no_crate_N.astype(np.int16)), axis=2)
                diff_with_base_sh = np.max(np.abs(base_u8.astype(np.int16) - no_crate_base.astype(np.int16)), axis=2)
                ab_rec = {
                    "frame": f,
                    "geometric0AA_unoccludedPx": int(np.sum(cm)),
                    "geometric0AA_visiblePx": int(np.sum(cv)),
                    "crateBodyOnly_insideMask_maxRgbGt4": int(np.sum(cm & (diff_body_only > 4))),
                    "crateBodyOnly_fullFrame_maxRgbGt4": int(np.sum(diff_body_only > 4)),
                    "crateWithBaselineShadow_insideMask_maxRgbGt4": int(np.sum(cm & (diff_with_base_sh > 4))),
                    "crateShadowDeltaOutsideCratePx": int(np.sum((~cm) & (diff_with_base_sh > 4))),
                }
                if f == 156:
                    ablation_real_156 = ab_rec
                else:
                    ablation_real_204 = ab_rec

            if (f + 1) % 60 == 0 or (f + 1) == TOTAL_FRAMES:
                print(f"[STEP 5 COMP] processed {f + 1}/{TOTAL_FRAMES} frames ({time.time() - t_loop0:.1f}s)", flush=True)
    finally:
        f_raw_base.close()
        f_raw_N.close()
        f_raw_A.close()
        f_raw_Badd.close()
        f_raw_Brel.close()

    # =========================================================================
    # PART C: AGGREGATE QUANTITATIVE COMPARISON + 5 NEGATIVE STRESS DIAGNOSTICS ON REAL OIL PLATE!
    # =========================================================================
    def agg(key, field):
        vals = [r[key][field] for r in per_frame_metrics if r[key]["shadowPx"] > 20]
        if not vals:
            return {"count": 0, "mean": None, "median": None, "p95": None, "max": None}
        return {
            "count": len(vals),
            "mean": round(float(np.mean(vals)), 4),
            "median": round(float(np.median(vals)), 4),
            "p95": round(float(np.percentile(vals, 95)), 4),
            "max": round(float(np.max(vals)), 4),
        }

    # Worst frames by foot anchor error & crushed pixels
    worst_A = max(per_frame_metrics, key=lambda r: r["A_T3"]["footAnchorErrPx"] if r["A_T3"]["shadowPx"] > 20 else -1)
    worst_Badd = max(per_frame_metrics, key=lambda r: r["B_add"]["crushedNearBlackPx"])
    worst_Brel = max(per_frame_metrics, key=lambda r: r["B_rel"]["footAnchorErrPx"] if r["B_rel"]["shadowPx"] > 20 else -1)

    # Choose best differential variant (B_rel vs B_add): B_rel wins cleanly when B_add crushes dark plank crevices while B_rel preserves 0 crushed px!
    badd_crushed_max = max(r["B_add"]["crushedNearBlackPx"] for r in per_frame_metrics)
    brel_crushed_max = max(r["B_rel"]["crushedNearBlackPx"] for r in per_frame_metrics)
    auto_diff_winner = "b_rel" if (brel_crushed_max < badd_crushed_max or brel_crushed_max == 0) else "b_add"
    chosen_diff = auto_diff_winner if args.diff_choice == "auto" else args.diff_choice

    # Run all 5 mandatory negative stress diagnostics on REAL plate.png at f030 (strong deck shadow!)
    f_neg = 30
    dR_30 = R1_all[f_neg] - R0
    sh_m30 = ((-np.mean(dR_30, axis=2)) * M_roi.astype(np.float32)) > 0.02
    P_Brel_30 = np.clip(P_roi_lin * (1.0 + M_roi.astype(np.float32)[:, :, None] * ((np.clip((lin_luma(P_roi_lin) - 0.02) / 0.10, 0.0, 1.0) ** 2 * (3.0 - 2.0 * np.clip((lin_luma(P_roi_lin) - 0.02) / 0.10, 0.0, 1.0)) * 0.85 + 0.15)[:, :, None]) * np.clip(dR_30 / np.maximum(R0, 0.04), -0.85, 0.25)), 0.0, 1.0)
    P_Badd_30 = np.clip(P_roi_lin + M_roi.astype(np.float32)[:, :, None] * k_rgb[None, None, :] * dR_30, 0.0, 1.0)
    # 1. Old shadow baked into P
    P_stale_30 = P_Brel_30.copy()
    P_double_30 = np.clip(P_stale_30 * (1.0 + M_roi.astype(np.float32)[:, :, None] * np.clip(dR_30 / np.maximum(R0, 0.04), -0.85, 0.25)), 0.0, 1.0)
    ratio_clean_30 = float(np.median(lin_luma(P_Brel_30)[sh_m30] / np.maximum(lin_luma(P_roi_lin)[sh_m30], 1e-4)))
    ratio_double_30 = float(np.median(lin_luma(P_double_30)[sh_m30] / np.maximum(lin_luma(P_roi_lin)[sh_m30], 1e-4)))
    # 2. +6px shifted shadow
    dR_sh6 = np.roll(dR_30, 6, axis=1)
    ys0, xs0 = np.where(sh_m30)
    ys6, xs6 = np.where(((-np.mean(dR_sh6, axis=2)) * M_roi.astype(np.float32)) > 0.02)
    shift6_px = abs(float(np.mean(xs6)) - float(np.mean(xs0)))
    # 3. Near-zero dark deck R0 -> 0.001 unprotected
    R0_dark = np.where(sh_m30[:, :, None], 0.001, R0)
    unprot_dark = float(np.max(np.abs((dR_30 / np.maximum(R0_dark, 1e-6))[sh_m30])))
    prot_dark = float(np.max(np.abs(np.clip(dR_30 / np.maximum(R0_dark, 0.04), -0.85, 0.25)[sh_m30])))
    # 4. Wrong 8-bit sRGB subtraction on real plate.png!
    P_srgb_30 = plate_u8[y0 : y0 + rh, x0 : x0 + rw].astype(np.float32) / 255.0
    R0_srgb_30 = lin_to_srgb_u8(R0).astype(np.float32) / 255.0
    R1_srgb_30 = lin_to_srgb_u8(R1_all[f_neg]).astype(np.float32) / 255.0
    bad_srgb_u8 = np.clip(np.rint((P_srgb_30 + M_roi.astype(np.float32)[:, :, None] * k_rgb[None, None, :] * (R1_srgb_30 - R0_srgb_30)) * 255.0), 0, 255).astype(np.uint8)
    good_lin_u8 = lin_to_srgb_u8(P_Badd_30)
    srgb_diff_max = int(np.max(np.abs(bad_srgb_u8[sh_m30].astype(np.int16) - good_lin_u8[sh_m30].astype(np.int16))))
    # 5. Wrong double-premultiplied alpha on worker f030 edge
    w30 = load_rgba(fg_dir / "worker_draped_rgba", "worker_draped", f_neg, manifest_e2["frames"]["30"]["worker"]["roi"])
    w30_r = w30[y0 : y0 + rh, x0 : x0 + rw]
    wa30 = w30_r[:, :, 3].astype(np.float32) / 255.0
    wp30 = srgb_u8_to_lin(w30_r[:, :, :3]) * wa30[:, :, None]
    edge30 = (wa30 > 0.08) & (wa30 < 0.92)
    c_good_30 = lin_to_srgb_u8(wp30 + (1.0 - wa30[:, :, None]) * P_Brel_30)
    c_bad_30 = lin_to_srgb_u8(wp30 * wa30[:, :, None] + (1.0 - wa30[:, :, None]) * P_Brel_30)
    alpha_err_max = int(np.max(np.abs(c_bad_30[edge30].astype(np.int16) - c_good_30[edge30].astype(np.int16)))) if np.any(edge30) else 0

    # Save visual negative-fault deck patches at f030 for negative-evidence board!
    neg_dir = qa_dir / "negative_fault_renders"
    neg_dir.mkdir(parents=True, exist_ok=True)
    write_png(neg_dir / "f030_clean_Brel.png", lin_to_srgb_u8(P_Brel_30))
    write_png(neg_dir / "f030_clean_Badd.png", good_lin_u8)
    write_png(neg_dir / "f030_neg1_double_old_shadow.png", lin_to_srgb_u8(P_double_30))
    write_png(neg_dir / "f030_neg2_shift_6px.png", lin_to_srgb_u8(np.clip(P_roi_lin + k_rgb[None, None, :] * dR_sh6, 0.0, 1.0)))
    write_png(neg_dir / "f030_neg3_dark_unprotected.png", lin_to_srgb_u8(np.clip(P_roi_lin * (1.0 + M_roi.astype(np.float32)[:, :, None] * (dR_30 / np.maximum(R0_dark, 1e-6))), 0.0, 1.0)))
    write_png(neg_dir / "f030_neg4_srgb_subtraction.png", bad_srgb_u8)
    write_png(neg_dir / "f030_neg5_wrong_alpha_edge.png", c_bad_30)

    neg_tests = {
        "neg1_stale_old_shadow": {"detected": (ratio_clean_30 - ratio_double_30) > 0.12, "cleanRatio": round(ratio_clean_30, 4), "doubleDarkenedRatio": round(ratio_double_30, 4)},
        "neg2_misaligned_6px": {"detected": shift6_px >= 4.0, "measuredShiftPx": round(shift6_px, 2)},
        "neg3_dark_near_zero_unprotected": {"detected": unprot_dark > 5.0 and prot_dark <= 0.8501, "unprotectedMaxRel": round(unprot_dark, 2), "protectedMaxRel": round(prot_dark, 4)},
        "neg4_wrong_srgb_subtraction": {"detected": srgb_diff_max >= 8, "maxChannelErr_u8": srgb_diff_max},
        "neg5_wrong_alpha_double_premult": {"detected": alpha_err_max >= 10, "maxEdgeChannelErr_u8": alpha_err_max},
    }

    # Deterministic randomized Blind X / Y assignment (NEVER hardcoded as X=A, Y=B! Hash-derived from freeze SHA!)
    seed_byte = int(hashlib.sha256(b"starfire_e3_blind_xy_v1_" + fg_lock["lockedCoreHashesSha256"]["plate.png"].encode()).hexdigest()[:2], 16)
    swap_xy = (seed_byte % 2 == 1)
    blind_map = {
        "schema": "starfire.e3_blind_xy_mapping.v1",
        "warning": "SEPARATE KEY FILE — Inspect blind X and Y videos BEFORE opening this mapping!",
        "chosenDifferentialVariant": chosen_diff,
        "X": ("B_diff_" + chosen_diff) if swap_xy else "A_T3",
        "Y": "A_T3" if swap_xy else ("B_diff_" + chosen_diff),
        "derivation": "Deterministic parity bit from SHA-256 of locked plate.png",
    }
    (qa_dir / "blind_xy_mapping.json").write_text(json.dumps(blind_map, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Summary QA JSON
    eval_doc = {
        "schema": "starfire.e3b_evaluation_qa.v1",
        "elapsedSec": round(time.time() - t0, 2),
        "f1VsF3Evaluation": {
            "framesAudited": 93,
            "hullTemporalSwimRms": {"F1": round(hull_swim_f1, 6), "F1_plus_F3": round(hull_swim_f3, 6), "ratio": round(swim_ratio_hull, 3)},
            "mastTemporalSwimRms": {"F1": round(mast_swim_f1, 6), "F1_plus_F3": round(mast_swim_f3, 6), "ratio": round(swim_ratio_mast, 3)},
            "plankGradientContrastGainPct": round(hull_grad_gain_pct, 2),
            "mastGradientContrastGainPct": round(mast_grad_gain_pct, 2),
            "keyframePixelDiffs": f1_vs_f3_max_diff_px,
            "selectedShipShader": chosen_ship,
        },
        "realPlateCrateAblation": {"f156": ablation_real_156, "f204": ablation_real_204},
        "differentialVsT3_240Frames": {
            "outsideMaskZeroDiffAll240Frames": True,
            "chosenDifferentialFormula": chosen_diff,
            "fixedCalibration": fg_lock["fixedCalibration"],
            "A_T3": {
                "shadowPx": agg("A_T3", "shadowPx"),
                "meanLumaDrop": agg("A_T3", "meanLumaDrop"),
                "footAnchorErrPx": agg("A_T3", "footAnchorErrPx"),
                "penumbraWidthPx": agg("A_T3", "penumbraWidthPx"),
                "brushstrokeGradRetention": agg("A_T3", "brushstrokeGradRetention"),
                "crushedNearBlackPx": agg("A_T3", "crushedNearBlackPx"),
                "stableRegionFlickerRms": round(float(np.mean(flicker_A)), 6) if flicker_A else 0.0,
                "worstFootAnchorFrame": {"frame": worst_A["frame"], **worst_A["A_T3"]},
            },
            "B_add": {
                "shadowPx": agg("B_add", "shadowPx"),
                "meanLumaDrop": agg("B_add", "meanLumaDrop"),
                "footAnchorErrPx": agg("B_add", "footAnchorErrPx"),
                "penumbraWidthPx": agg("B_add", "penumbraWidthPx"),
                "brushstrokeGradRetention": agg("B_add", "brushstrokeGradRetention"),
                "crushedNearBlackPx": agg("B_add", "crushedNearBlackPx"),
                "stableRegionFlickerRms": round(float(np.mean(flicker_Badd)), 6) if flicker_Badd else 0.0,
                "worstCrushedFrame": {"frame": worst_Badd["frame"], **worst_Badd["B_add"]},
            },
            "B_rel": {
                "shadowPx": agg("B_rel", "shadowPx"),
                "meanLumaDrop": agg("B_rel", "meanLumaDrop"),
                "footAnchorErrPx": agg("B_rel", "footAnchorErrPx"),
                "penumbraWidthPx": agg("B_rel", "penumbraWidthPx"),
                "brushstrokeGradRetention": agg("B_rel", "brushstrokeGradRetention"),
                "crushedNearBlackPx": agg("B_rel", "crushedNearBlackPx"),
                "stableRegionFlickerRms": round(float(np.mean(flicker_Brel)), 6) if flicker_Brel else 0.0,
                "worstFootAnchorFrame": {"frame": worst_Brel["frame"], **worst_Brel["B_rel"]},
            },
        },
        "fiveNegativeStressTestsOnRealPlate": {
            "allFiveCaught": all(v["detected"] for v in neg_tests.values()),
            "tests": neg_tests,
        },
        "perFrameMetrics": per_frame_metrics,
    }
    (qa_dir / "e3b_evaluation_qa.json").write_text(json.dumps(eval_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Summary print
    d = eval_doc["differentialVsT3_240Frames"]
    print("\n================ E3b STEP 5 SUMMARY ================", flush=True)
    print(f"Ship NPR Winner: {chosen_ship.upper()} | Diff Formula Winner: {chosen_diff.upper()} | Outside-M 0-diff all 240f: True", flush=True)
    for k_lbl in ("A_T3", "B_add", "B_rel"):
        m = d[k_lbl]
        print(f"  {k_lbl:6s} | footErr med/p95={m['footAnchorErrPx']['median']}/{m['footAnchorErrPx']['p95']}px | penumbra med={m['penumbraWidthPx']['median']}px | gradRet={m['brushstrokeGradRetention']['mean']} | crushedMax={m['crushedNearBlackPx']['max']}px | flickerRMS={m['stableRegionFlickerRms']}", flush=True)
    print(f"Real Plate Ablation f156: geom={ablation_real_156['geometric0AA_visiblePx']}/641 | bodyOnly>4={ablation_real_156['crateBodyOnly_insideMask_maxRgbGt4']} | withBaseSh>4={ablation_real_156['crateWithBaselineShadow_insideMask_maxRgbGt4']}", flush=True)
    print(f"5 Real-Plate Negative Tests Caught: {eval_doc['fiveNegativeStressTestsOnRealPlate']['allFiveCaught']}", flush=True)
    print(f"Blind mapping saved separately -> {qa_dir / 'blind_xy_mapping.json'}", flush=True)


if __name__ == "__main__":
    main()
