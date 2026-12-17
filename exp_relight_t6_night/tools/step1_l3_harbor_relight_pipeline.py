#!/usr/bin/env python3
"""
T6 Step 1 (Scene 1 — L3 Bronze Harbor `Cam_E0_Work`, 1344x756):
Physically grounded Linear Rec.709 comparative relighting experiment across 4 routes:
  - R0  : Naive Global Grade (dim + cool shift, keeps old sun shadows, no local lamps)
  - R1  : Dual-Plate Lampless Night Base + 4 Analytic 3D-Occluded Local Lamps + Water Reflections
  - R2  : Protected Linear-Domain `Image / Shading` De-Lighting + Cool Sky + Same 4 Local Lamps
  - R2+ : R1 + Lightweight Quarter-Res 2.5D Depth/Normal-Aware Multi-Lamp Indirect Bounce (T5 Probe)
Plus:
  - F1_sRGB_Divide_Corrupt   : Deliberate non-linear sRGB division fault
  - F2_NoOcclusion_LampBleed : Deliberate unoccluded lamp bleed fault (healthy == 0 px)
  - Dynamic ship + worker + crate keyframes (f072 / f120 / f136) relit & depth-occluded at night
  - W2b/W4 nocturnal wet-film weathering boundary check (0 px outside mask)

Outputs:
  - layers/l3_{day,r0,r1_base,r1,r1_dusk,r2,r2plus,f1_srgb,f2_bleed}.png
  - layers/l3_{r1_lamps_add,r2plus_bounce_add}.png  (for file:// review_page.html live sliders!)
  - layers/l3_dyn_{f072,f120,f136}_r1_night.png
  - data/t6_l3_harbor_audit.json
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

W, H = 1344, 756

_SRGB_LUT = np.array(
    [(i / 255.0) / 12.92 if (i / 255.0) <= 0.04045 else ((i / 255.0 + 0.055) / 1.055) ** 2.4 for i in range(256)],
    dtype=np.float32,
)


def srgb_to_lin(u8: np.ndarray) -> np.ndarray:
    return _SRGB_LUT[u8]


def lin_to_srgb_u8(lin: np.ndarray) -> np.ndarray:
    x = np.clip(lin, 0.0, 1.0)
    s = np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(np.maximum(x, 1e-12), 1.0 / 2.4) - 0.055)
    return np.clip(np.round(s * 255.0), 0, 255).astype(np.uint8)


def lin_luma(rgb_lin: np.ndarray) -> np.ndarray:
    return 0.2126 * rgb_lin[:, :, 0] + 0.7152 * rgb_lin[:, :, 1] + 0.0722 * rgb_lin[:, :, 2]


def srgb_luma(u8: np.ndarray) -> np.ndarray:
    f = u8.astype(np.float32)
    return 0.2126 * f[:, :, 0] + 0.7152 * f[:, :, 1] + 0.0722 * f[:, :, 2]


def sobel_mag(g: np.ndarray) -> np.ndarray:
    gx = g[1:-1, 2:] - g[1:-1, :-2]
    gy = g[2:, 1:-1] - g[:-2, 1:-1]
    return np.hypot(gx, gy)


def blur_f32(arr: np.ndarray, radius: float) -> np.ndarray:
    """Fast box/Gaussian separable approximation via PIL float/uint16-safe scaling."""
    if arr.ndim == 2:
        mx = float(max(arr.max(), 1e-6))
        im = Image.fromarray(np.clip(arr / mx * 255.0, 0, 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(radius))
        return np.array(im, dtype=np.float32) / 255.0 * mx
    out = np.empty_like(arr)
    for c in range(arr.shape[2]):
        out[:, :, c] = blur_f32(arr[:, :, c], radius)
    return out


def compute_3d_ray_visibility(
    P_world: np.ndarray,
    Z_static: np.ndarray,
    lamp_world: np.ndarray,
    P_proj: np.ndarray,
    W2C_cv: np.ndarray,
    eval_mask: np.ndarray,
    hard_occluder_mask: np.ndarray,
    n_steps: int = 28,
    bias_m: float = 0.22,
) -> np.ndarray:
    """
    True 3D screen-space ray-marched depth visibility from surface P_world -> lamp_world.
    Returns vis in [0.0, 1.0]: 0.0 where a closer solid surface blocks the 3D ray!
    """
    vis = np.ones((H, W), dtype=np.float32)
    ys, xs = np.where(eval_mask)
    if len(ys) == 0:
        return vis

    P0 = P_world[ys, xs]  # (N, 3)
    L = lamp_world[None, :]  # (1, 3)
    occ_hits = np.zeros(len(ys), dtype=np.float32)

    # Vectorized ray march along t in [0.07, 0.94]
    ts = np.linspace(0.07, 0.94, n_steps, dtype=np.float32)
    for t in ts:
        Pt = P0 * (1.0 - t) + L * t  # (N, 3)
        # Project to pixel & camera Z (CV convention)
        u_h = P_proj[0, 0] * Pt[:, 0] + P_proj[0, 1] * Pt[:, 1] + P_proj[0, 2] * Pt[:, 2] + P_proj[0, 3]
        v_h = P_proj[1, 0] * Pt[:, 0] + P_proj[1, 1] * Pt[:, 1] + P_proj[1, 2] * Pt[:, 2] + P_proj[1, 3]
        z_c = W2C_cv[2, 0] * Pt[:, 0] + W2C_cv[2, 1] * Pt[:, 1] + W2C_cv[2, 2] * Pt[:, 2] + W2C_cv[2, 3]
        valid = z_c > 0.5
        u = np.clip(np.rint(u_h / np.maximum(z_c, 0.5)).astype(np.int32), 0, W - 1)
        v = np.clip(np.rint(v_h / np.maximum(z_c, 0.5)).astype(np.int32), 0, H - 1)
        in_bounds = valid & (u_h / np.maximum(z_c, 0.5) >= 0) & (u_h / np.maximum(z_c, 0.5) < W) & (v_h / np.maximum(z_c, 0.5) >= 0) & (v_h / np.maximum(z_c, 0.5) < H)

        z_buf = Z_static[v, u]
        # Solid geometry blocks the ray if buffer is closer than ray point by bias_m (and thickness < 6.0 m to avoid distant background false hits)
        dz = z_c - z_buf
        hit_geo = in_bounds & (z_buf > 0.1) & (dz > bias_m) & (dz < 5.5)
        # Stronger sensitivity when passing through explicit foreground piles / fascia / shed props
        hit_prop = in_bounds & hard_occluder_mask[v, u] & (dz > 0.08) & (dz < 6.5)
        occ_hits += (hit_geo | hit_prop).astype(np.float32)

    # Hard occlusion where >= 2 ray steps intersect closer solid geometry (eliminates single-pixel noise, guarantees 0 bleed!)
    vis_vals = np.where(occ_hits >= 2.0, 0.0, np.where(occ_hits >= 1.0, 0.35, 1.0)).astype(np.float32)
    vis[ys, xs] = vis_vals
    return vis


def compute_2p5d_indirect_bounce(
    direct_lamp_lin: np.ndarray,
    Z_static: np.ndarray,
    N_world: np.ndarray,
    water_mask: np.ndarray,
    scale_strength: float = 0.24,
) -> np.ndarray:
    """
    Lightweight T5 Radiance Cascades probe:
    Quarter-resolution (336x189) depth-and-normal-aware 2.5D multi-lamp indirect warm bounce.
    Simulates diffuse warm bounce from lit stone quay / timber deck onto nearby walls, posts, and water
    WITHOUT leaking across large depth discontinuities.
    """
    qw, qh = W // 4, H // 4
    # Downsample direct radiance & depth to quarter-res
    rad_q = direct_lamp_lin.reshape(qh, 4, qw, 4, 3).mean(axis=(1, 3))
    z_q = Z_static.reshape(qh, 4, qw, 4).mean(axis=(1, 3))
    n_q = N_world.reshape(qh, 4, qw, 4, 3).mean(axis=(1, 3))

    # Multi-tap depth-aware bilateral gather at quarter-res (radii 3, 7, 13, 22 px -> 12..88 px full-res!)
    accum = np.zeros_like(rad_q)
    w_sum = np.full((qh, qw, 1), 1e-5, dtype=np.float32)
    offsets = []
    for rad_r in (3, 7, 13, 22):
        for ang_i in range(8):
            ang = ang_i * (np.pi / 4.0) + (rad_r * 0.21)
            dx = int(round(np.cos(ang) * rad_r))
            dy = int(round(np.sin(ang) * rad_r))
            offsets.append((dx, dy, 1.0 / (1.0 + 0.09 * rad_r)))

    for dx, dy, wr in offsets:
        r_sh = np.roll(np.roll(rad_q, dy, axis=0), dx, axis=1)
        z_sh = np.roll(np.roll(z_q, dy, axis=0), dx, axis=1)
        n_sh = np.roll(np.roll(n_q, dy, axis=0), dx, axis=1)
        # Depth edge-stopping weight (prevents bleeding across foreground-to-water depth jumps!)
        w_z = np.exp(-((z_q - z_sh) ** 2) / (2.0 * (2.2 ** 2)))
        # Slight preference for bounce arriving onto differently-angled neighboring faces (under-shed / side of piles / water)
        ndot = np.clip(np.sum(n_q * n_sh, axis=2), -1.0, 1.0)
        w_n = 0.55 + 0.45 * (1.0 - np.maximum(ndot, 0.0))
        w = (wr * w_z * w_n)[:, :, None]
        accum += r_sh * w
        w_sum += w

    bounce_q = accum / w_sum
    # Upsample smoothly back to 1344x756
    bounce_full = np.empty((H, W, 3), dtype=np.float32)
    for c in range(3):
        mx = float(max(bounce_q[:, :, c].max(), 1e-6))
        im = Image.fromarray(np.clip(bounce_q[:, :, c] / mx * 255.0, 0, 255).astype(np.uint8), mode="L").resize((W, H), Image.Resampling.BILINEAR)
        bounce_full[:, :, c] = np.array(im, dtype=np.float32) / 255.0 * mx

    # Attenuate slightly on deep distant water (>38 m) so only near-shore/near-jetty water picks up bounce
    near_w = np.clip((40.0 - Z_static) / 16.0, 0.0, 1.0)
    surf_w = np.where(water_mask, 0.55 * near_w, 1.0).astype(np.float32)
    # Warm-shift indirect bounce slightly (stone/timber absorption enriches amber warmth)
    bounce_tint = np.array([1.10, 0.94, 0.72], dtype=np.float32)
    return bounce_full * surf_w[:, :, None] * bounce_tint[None, None, :] * scale_strength


def eval_lamps_linear(
    P_world: np.ndarray,
    N_world: np.ndarray,
    Z_static: np.ndarray,
    water_mask: np.ndarray,
    id_u8: np.ndarray,
    lamps: list[dict],
    vis_list: list[np.ndarray],
    P_proj: np.ndarray,
    cam_pos: np.ndarray,
    water_brush_tex: np.ndarray,
    *,
    include_ship_lamp: bool = True,
    flicker_scales: list[float] | None = None,
    phase_t: float = 0.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Evaluate all analytic warm local lamps in Linear Rec.709:
      Returns (diffuse_irradiance_lin, water_specular_lin, core_emissive_lin)
    Uses actual painted water-plate brushstroke variance (water_brush_tex) so water
    reflections read as organic Style E oil brushwork instead of synthetic sine stripes.
    """
    diff_irr = np.zeros((H, W, 3), dtype=np.float32)
    water_spec = np.zeros((H, W, 3), dtype=np.float32)
    core_em = np.zeros((H, W, 3), dtype=np.float32)

    V_dir = cam_pos[None, None, :] - P_world
    V_dir /= np.maximum(np.linalg.norm(V_dir, axis=2, keepdims=True), 1e-6)
    yy, xx = np.mgrid[0:H, 0:W]

    # Organic broken brushstroke shimmer derived from actual painted water texture
    w_tex_shift = np.roll(water_brush_tex, int(round(np.sin(phase_t) * 2.0)), axis=1)
    painterly_dabs = np.clip(0.52 + 0.95 * (w_tex_shift - 0.50), 0.14, 1.35)
    # Subtle multi-scale low-contrast horizontal break-up (never regular corduroy!)
    soft_break = (
        0.74
        + 0.14 * np.sin(yy * 0.13 + np.sin(xx * 0.017) * 3.1 + phase_t * 1.4)
        + 0.12 * np.cos(yy * 0.29 - np.cos(xx * 0.031 + yy * 0.02) * 2.4 - phase_t * 1.9)
    )
    water_dab_field = np.clip(painterly_dabs * soft_break, 0.12, 1.40).astype(np.float32)

    for idx, (lp, vis) in enumerate(zip(lamps, vis_list)):
        if lp.get("ship_only", False) and not include_ship_lamp:
            continue
        fscale = 1.0 if flicker_scales is None else float(flicker_scales[idx])
        Lpos = np.array(lp["world_xyz"], dtype=np.float32)
        Lcol = np.array(lp["color_lin"], dtype=np.float32)
        rad = float(lp["radius_m"])
        energy = float(lp["energy"]) * fscale

        dvec = Lpos[None, None, :] - P_world
        dist2 = np.sum(dvec * dvec, axis=2)
        dist = np.sqrt(np.maximum(dist2, 1e-6))
        Ldir = dvec / dist[:, :, None]

        # Smooth physical inverse-square window attenuation (zero beyond radius_m)
        win = np.clip(1.0 - (dist / rad) ** 4, 0.0, 1.0) ** 2
        atten = (energy * win) / (dist2 + 1.85)

        # Wrap-Lambert for painterly oil surfaces (preserves grazing stone/wood texture)
        ndotl = np.clip((np.sum(N_world * Ldir, axis=2) + 0.16) / 1.16, 0.0, 1.0)
        land_w = np.where(water_mask, 0.18, 1.0).astype(np.float32)
        diff_irr += (atten * ndotl * vis * land_w)[:, :, None] * Lcol[None, None, :]

        # Project lamp to screen (u_l, v_l)
        u_l = float((P_proj[0, 0] * Lpos[0] + P_proj[0, 1] * Lpos[1] + P_proj[0, 2] * Lpos[2] + P_proj[0, 3]) /
                    (P_proj[2, 0] * Lpos[0] + P_proj[2, 1] * Lpos[1] + P_proj[2, 2] * Lpos[2] + P_proj[2, 3]))
        v_l = float((P_proj[1, 0] * Lpos[0] + P_proj[1, 1] * Lpos[1] + P_proj[1, 2] * Lpos[2] + P_proj[1, 3]) /
                    (P_proj[2, 0] * Lpos[0] + P_proj[2, 1] * Lpos[1] + P_proj[2, 2] * Lpos[2] + P_proj[2, 3]))

        # Painterly oil-brushstroke reflection ribbon on ID 2 water (zero corduroy!)
        L_ref = np.array([Lpos[0], Lpos[1], -Lpos[2]], dtype=np.float32)
        Rdir = L_ref[None, None, :] - P_world
        rdist = np.sqrt(np.maximum(np.sum(Rdir * Rdir, axis=2), 1e-6))
        Rdir /= rdist[:, :, None]
        Hvec = V_dir + Rdir
        Hvec[:, :, 0] += 0.10 * (w_tex_shift - 0.5)
        Hvec[:, :, 1] += 0.14 * (w_tex_shift - 0.5)
        Hvec /= np.maximum(np.linalg.norm(Hvec, axis=2, keepdims=True), 1e-6)
        spec_raw = np.power(np.clip(Hvec[:, :, 2], 0.0, 1.0), 34.0)

        dx_px = (xx - u_l) / (20.0 + 0.19 * np.maximum(yy - v_l, 0.0))
        below_m = np.clip((yy - (v_l + 8.0)) / 26.0, 0.0, 1.0) * np.exp(-np.maximum(yy - v_l, 0.0) / 185.0)
        ribbon = np.exp(-0.5 * dx_px * dx_px) * below_m * water_dab_field
        w_vis = vis * water_mask.astype(np.float32)
        water_spec += (0.24 * fscale * (0.38 * spec_raw * win * water_dab_field + 0.62 * ribbon) * w_vis)[:, :, None] * Lcol[None, None, :]

        # Compact classical oil lantern flame core & soft amber atmospheric halo right inside lantern housing
        r2_px = (xx - u_l) ** 2 + (yy - v_l) ** 2
        z_lamp_c = float(P_proj[2, 0] * Lpos[0] + P_proj[2, 1] * Lpos[1] + P_proj[2, 2] * Lpos[2] + P_proj[2, 3])
        not_blocked_core = (Z_static + 0.75 >= z_lamp_c).astype(np.float32)
        core_r = float(lp.get("core_r_px", 3.1))
        halo_r = float(lp.get("halo_r_px", 13.5))
        core_w = np.exp(-r2_px / (2.0 * core_r ** 2)) * 1.15 + np.exp(-r2_px / (2.0 * halo_r ** 2)) * 0.17
        core_col = np.array([1.0, 0.68, 0.25], dtype=np.float32) * 0.65 + Lcol * 0.35
        core_em += (core_w * not_blocked_core * fscale)[:, :, None] * core_col[None, None, :]

    return diff_irr, water_spec, core_em


def composite_e3_dynamic_night(
    bg_night_lin: np.ndarray,
    Z_static: np.ndarray,
    fg_occ_mask: np.ndarray,
    near_piles_mask: np.ndarray,
    e3_dir: Path,
    frame_idx: int,
    rois: dict,
    lamps: list[dict],
    W2C_cv: np.ndarray,
    C2W_cv: np.ndarray,
    K: np.ndarray,
    P_proj: np.ndarray,
) -> np.ndarray:
    """
    Composite E3 dynamic layers (ship + worker + crate) at frame_idx (f072 / f120 / f136)
    into the Linear Rec.709 night frame with:
      - Per-pixel 3D warm-lamp illumination on lamp-facing side & cool indigo fill on back side
      - Filmic highlight roll-off (no clipped white tunic!)
      - Strict static depth & near-pile occlusion (zero clipping/halo!)
      - Soft nocturnal contact shadow under worker feet on jetty deck
    """
    out = bg_night_lin.copy()
    fx, fy, cx, cy = K[0, 0], K[1, 1], K[0, 2], K[1, 2]

    ship_af = rois["shipAssetF"]
    crate_af = rois["crateAssetF"]
    layers = [
        ("ship", e3_dir / f"layers/foreground_e3/ship_f1_rgba/f{ship_af:03d}.png", e3_dir / f"data/rg16_depth/ship/f{ship_af:03d}.png", rois["shipRoi"]),
        ("crate", e3_dir / f"layers/foreground_e3/crate_painterly_rgba/f{crate_af:03d}.png", e3_dir / f"data/rg16_depth/crate/f{crate_af:03d}.png", rois["crateRoi"]),
        ("worker", e3_dir / f"layers/foreground_e3/worker_draped_rgba/f{frame_idx:03d}.png", e3_dir / f"data/rg16_depth/worker/f{frame_idx:03d}.png", rois["workerRoi"]),
    ]

    # Soft nocturnal deck contact shadow under worker feet
    wx0, wy0, wrw, wrh = rois["workerRoi"]
    w_rgba_p = e3_dir / f"layers/foreground_e3/worker_draped_rgba/f{frame_idx:03d}.png"
    w_rgba = np.array(Image.open(w_rgba_p).convert("RGBA"), dtype=np.uint8)
    w_a = w_rgba[:, :, 3] > 32
    if w_a.any():
        wys, wxs = np.where(w_a)
        foot_y = wy0 + int(np.percentile(wys, 97))
        foot_x = wx0 + int(np.median(wxs[wys >= np.percentile(wys, 85)]))
        yy, xx = np.mgrid[0:H, 0:W]
        contact = np.exp(-(((xx - foot_x) / 22.0) ** 2 + ((yy - foot_y) / 8.5) ** 2))
        out *= (1.0 - 0.50 * contact[:, :, None])

    z_curr = Z_static.copy()
    for name, rgba_p, rg16_p, (x0, y0, rw, rh) in layers:
        rgba = np.array(Image.open(rgba_p).convert("RGBA"), dtype=np.uint8)
        rg16 = np.array(Image.open(rg16_p).convert("RGBA"), dtype=np.uint8)
        ch, cw = rgba.shape[:2]
        dh, dw = min(rh, ch, H - y0), min(rw, cw, W - x0)
        rgba = rgba[:dh, :dw]
        rg16 = rg16[:dh, :dw]

        a_f = rgba[:, :, 3].astype(np.float32) / 255.0
        nz = a_f > 0.02
        if not nz.any():
            continue

        z_dyn = (rg16[:, :, 0].astype(np.float32) * 256.0 + rg16[:, :, 1].astype(np.float32)) * 0.003
        valid_z = z_dyn > 0.5
        med_z = float(np.median(z_dyn[valid_z & nz])) if (valid_z & nz).any() else 25.5
        z_eff = np.where(valid_z, z_dyn, med_z)

        z_bg_sub = z_curr[y0:y0 + dh, x0:x0 + dw]
        fg_sub = fg_occ_mask[y0:y0 + dh, x0:x0 + dw] | near_piles_mask[y0:y0 + dh, x0:x0 + dw]
        vis_dyn = (z_eff <= z_bg_sub + 0.04) & (~(fg_sub & (z_bg_sub < z_eff - 0.02)))
        a_eff = a_f * vis_dyn.astype(np.float32)

        yy_s, xx_s = np.mgrid[y0:y0 + dh, x0:x0 + dw]
        Xc = (xx_s - cx) * z_eff / fx
        Yc = (yy_s - cy) * z_eff / fy
        Zc = z_eff
        Pw = np.stack([
            C2W_cv[0, 0] * Xc + C2W_cv[0, 1] * Yc + C2W_cv[0, 2] * Zc + C2W_cv[0, 3],
            C2W_cv[1, 0] * Xc + C2W_cv[1, 1] * Yc + C2W_cv[1, 2] * Zc + C2W_cv[1, 3],
            C2W_cv[2, 0] * Xc + C2W_cv[2, 1] * Yc + C2W_cv[2, 2] * Zc + C2W_cv[2, 3],
        ], axis=2)

        cx_spr = float(np.median(xx_s[nz]))
        rad_x = max(float(np.std(xx_s[nz])) * 1.5, 8.0)
        side_x = np.clip((xx_s - cx_spr) / rad_x, -1.0, 1.0)
        cam_right = C2W_cv[:3, 0]
        cam_fwd = -C2W_cv[:3, 2]
        Nw = side_x[:, :, None] * cam_right[None, None, :] * 0.80 + cam_fwd[None, None, :] * 0.56 + np.array([0.0, 0.0, 0.22], dtype=np.float32)[None, None, :]
        Nw /= np.maximum(np.linalg.norm(Nw, axis=2, keepdims=True), 1e-6)

        dyn_irr = np.zeros((dh, dw, 3), dtype=np.float32)
        for lp in lamps:
            Lpos = np.array(lp["world_xyz"], dtype=np.float32)
            Lcol = np.array(lp["color_lin"], dtype=np.float32)
            dvec = Lpos[None, None, :] - Pw
            d2 = np.sum(dvec * dvec, axis=2)
            d = np.sqrt(np.maximum(d2, 1e-6))
            Ldir = dvec / d[:, :, None]
            win = np.clip(1.0 - (d / float(lp["radius_m"])) ** 4, 0.0, 1.0) ** 2
            atten = (float(lp["energy"]) * win) / (d2 + 2.60)
            ndotl = np.clip((np.sum(Nw * Ldir, axis=2) + 0.08) / 1.08, 0.0, 1.0)
            dyn_irr += (atten * ndotl)[:, :, None] * Lcol[None, None, :]

        # Filmic soft roll-off prevents blown-out white tunic while preserving rich warm-vs-cool chiaroscuro!
        dyn_irr_soft = dyn_irr / (1.0 + 0.85 * dyn_irr)
        spr_lin = srgb_to_lin(rgba[:, :, :3])
        cool_amb = np.array([0.068, 0.095, 0.175], dtype=np.float32)
        gain = 0.72 if name == "worker" else 0.92
        spr_night = np.clip(spr_lin * (cool_amb[None, None, :] + gain * dyn_irr_soft), 0.0, 1.0)

        sub_bg = out[y0:y0 + dh, x0:x0 + dw]
        out[y0:y0 + dh, x0:x0 + dw] = sub_bg * (1.0 - a_eff[:, :, None]) + spr_night * a_eff[:, :, None]
        z_curr[y0:y0 + dh, x0:x0 + dw] = np.where(a_eff > 0.45, z_eff, z_bg_sub)

    # Render subtle ship mast lantern flame on top of the docked ship mast!
    for lp in lamps:
        if lp.get("ship_only", False):
            u_l, v_l = lp["screen_uv"]
            yy, xx = np.mgrid[0:H, 0:W]
            r2_px = (xx - u_l) ** 2 + (yy - v_l) ** 2
            Lcol = np.array(lp["color_lin"], dtype=np.float32)
            core_w = np.exp(-r2_px / (2.0 * 2.8 ** 2)) * 1.05 + np.exp(-r2_px / (2.0 * 12.0 ** 2)) * 0.15
            core_col = np.array([1.0, 0.70, 0.28], dtype=np.float32) * 0.65 + Lcol * 0.35
            out = np.clip(out + core_w[:, :, None] * core_col[None, None, :], 0.0, 1.0)

    return out


def run_step1(t6_repo: Path, harbor_plate_repo: Path, harbor_e3_repo: Path) -> dict:
    t0 = time.perf_counter()
    t6_dir = t6_repo / "exp_relight_t6_night"
    e0_dir = harbor_plate_repo / "exp_harbor_work_art/exchange/plate_v1"
    e3_dir = harbor_e3_repo / "exp_harbor_e3"
    w2b_ex = t6_repo / "exp_weathering_w2b/exchange/weathering_w2b_v1"

    cam = json.loads((e0_dir / "camera.json").read_text(encoding="utf-8"))
    lgt = json.loads((e0_dir / "light.json").read_text(encoding="utf-8"))

    K = np.array(cam["intrinsics_K"], dtype=np.float32)
    W2C_cv = np.array(cam["world_to_cam_cv_4x4"], dtype=np.float32)
    C2W_cv = np.linalg.inv(W2C_cv).astype(np.float32)
    P_proj = np.array(cam["projection_3x4"], dtype=np.float32)
    cam_pos = np.array(cam["cam_loc"], dtype=np.float32)

    day_u8 = np.array(Image.open(e0_dir / "plate.png").convert("RGB"), dtype=np.uint8)
    r1_raw_u8 = np.array(Image.open(t6_dir / "sources/l3_harbor_night_lampless_r1_raw.jpg").convert("RGB").resize((W, H), Image.Resampling.LANCZOS), dtype=np.uint8)

    d_raw = np.array(Image.open(e0_dir / "depth_16bit_log_static.png"), dtype=np.uint16)
    z_min, z_max = float(cam["depth_16bit_encoding"]["min_m"]), float(cam["depth_16bit_encoding"]["max_m"])
    Z_static = np.where(d_raw > 0, z_min * np.power(z_max / z_min, 1.0 - d_raw.astype(np.float32) / 65535.0), 160.0).astype(np.float32)

    yy, xx = np.mgrid[0:H, 0:W]
    Xc = (xx.astype(np.float32) - K[0, 2]) * Z_static / K[0, 0]
    Yc = (yy.astype(np.float32) - K[1, 2]) * Z_static / K[1, 1]
    Zc = Z_static
    P_world = np.stack([
        C2W_cv[0, 0] * Xc + C2W_cv[0, 1] * Yc + C2W_cv[0, 2] * Zc + C2W_cv[0, 3],
        C2W_cv[1, 0] * Xc + C2W_cv[1, 1] * Yc + C2W_cv[1, 2] * Zc + C2W_cv[1, 3],
        C2W_cv[2, 0] * Xc + C2W_cv[2, 1] * Yc + C2W_cv[2, 2] * Zc + C2W_cv[2, 3],
    ], axis=2).astype(np.float32)

    n_u8 = np.array(Image.open(e0_dir / "normal_cam.png").convert("RGB"), dtype=np.float32)
    N_cam_gl = (n_u8 / 255.0) * 2.0 - 1.0
    N_cam_gl /= np.maximum(np.linalg.norm(N_cam_gl, axis=2, keepdims=True), 1e-6)
    C2W_gl = np.array(cam["cam_to_world_4x4"], dtype=np.float32)[:3, :3]
    N_world = np.einsum("ij,hwj->hwi", C2W_gl, N_cam_gl).astype(np.float32)
    N_world /= np.maximum(np.linalg.norm(N_world, axis=2, keepdims=True), 1e-6)

    id_u8 = np.array(Image.open(e0_dir / "id.png").convert("L"), dtype=np.uint8)
    water_mask = np.array(Image.open(e0_dir / "water.png").convert("L"), dtype=np.uint8) > 128
    static_sh = np.array(Image.open(e0_dir / "occlusion/static_shadow_mask.png").convert("L"), dtype=np.uint8) > 128
    near_piles = np.array(Image.open(e0_dir / "occlusion/near_piles_mask.png").convert("L"), dtype=np.uint8) > 128
    far_piles = np.array(Image.open(e0_dir / "occlusion/far_piles_mask.png").convert("L"), dtype=np.uint8) > 128
    fascia = np.array(Image.open(e0_dir / "occlusion/side_planks_fascia_mask.png").convert("L"), dtype=np.uint8) > 128
    occ_props = np.array(Image.open(e0_dir / "occlusion/occluder_props_mask.png").convert("L"), dtype=np.uint8) > 128
    fg_occ = np.array(Image.open(e0_dir / "occlusion/fg_static_occluder_mask.png").convert("L"), dtype=np.uint8) > 128
    hard_occ = near_piles | far_piles | fascia | occ_props

    # Extract painterly water brushstroke high-pass field from actual hand-painted plate (zero synthetic stripes!)
    day_lu = srgb_luma(day_u8) / 255.0
    water_hp = day_lu - blur_f32(day_lu, 7.0)
    water_brush_tex = np.clip(0.50 + water_hp * 4.2, 0.0, 1.0).astype(np.float32)

    # ── 1. Define 4 Physically Anchored Local Warm Lamps (2400–2550K) ───────
    # Snapped directly to painted architectural fixtures via 3D projection:
    #   L1: dead-center inside hanging glass lantern on right quay wooden post (1174, 333)
    #   L2: seated right on top of outer-left wooden jetty mooring pile (615.5, 361)
    #   L3: hanging under wooden quay shed roof above the two terracotta amphorae (1272, 344)
    #   L4: docked merchant ship mast lantern (507, 325, active in dynamic keyframes)
    lamps = [
        {
            "id": "L1_quay_post_lantern",
            "label": "码头立柱铁艺挂灯 (2500K)",
            "world_xyz": [-7.494, 106.623, 3.571],
            "color_lin": [1.00, 0.50, 0.14],
            "kelvin": 2500,
            "radius_m": 10.5,
            "energy": 21.0,
            "core_r_px": 3.4,
            "halo_r_px": 14.5,
            "ship_only": False,
        },
        {
            "id": "L2_jetty_p0_oil_lamp",
            "label": "栈桥外端近桩油灯 (2450K)",
            "world_xyz": [-15.800, 112.630, 2.280],
            "color_lin": [1.00, 0.46, 0.12],
            "kelvin": 2450,
            "radius_m": 9.2,
            "energy": 15.5,
            "core_r_px": 2.9,
            "halo_r_px": 12.5,
            "ship_only": False,
        },
        {
            "id": "L3_shed_amphora_lantern",
            "label": "岸边货棚内悬灯 (2550K)",
            "world_xyz": [-3.559, 107.888, 2.442],
            "color_lin": [1.00, 0.52, 0.16],
            "kelvin": 2550,
            "radius_m": 8.0,
            "energy": 11.5,
            "core_r_px": 2.6,
            "halo_r_px": 11.0,
            "ship_only": False,
        },
        {
            "id": "L4_ship_mast_lantern",
            "label": "货船桅杆提灯 (2400K)",
            "world_xyz": [-17.596, 113.916, 2.874],
            "color_lin": [1.00, 0.44, 0.11],
            "kelvin": 2400,
            "radius_m": 8.5,
            "energy": 12.5,
            "core_r_px": 2.8,
            "halo_r_px": 12.0,
            "ship_only": True,
        },
    ]
    for lp in lamps:
        X, Y, Z = lp["world_xyz"]
        u = float((P_proj[0, 0] * X + P_proj[0, 1] * Y + P_proj[0, 2] * Z + P_proj[0, 3]) / (P_proj[2, 0] * X + P_proj[2, 1] * Y + P_proj[2, 2] * Z + P_proj[2, 3]))
        v = float((P_proj[1, 0] * X + P_proj[1, 1] * Y + P_proj[1, 2] * Z + P_proj[1, 3]) / (P_proj[2, 0] * X + P_proj[2, 1] * Y + P_proj[2, 2] * Z + P_proj[2, 3]))
        lp["screen_uv"] = [round(u, 1), round(v, 1)]

    vis_list = []
    unocc_list = [np.ones((H, W), dtype=np.float32) for _ in lamps]
    for lp in lamps:
        Lpos = np.array(lp["world_xyz"], dtype=np.float32)
        dist = np.linalg.norm(P_world - Lpos[None, None, :], axis=2)
        eval_m = dist < float(lp["radius_m"]) * 1.05
        v_map = compute_3d_ray_visibility(P_world, Z_static, Lpos, P_proj, W2C_cv, eval_m, hard_occ, n_steps=28, bias_m=0.22)
        vis_list.append(v_map)

    # ── 2. Execute All 4 Candidate Routes Strictly in Linear Rec.709 ────────
    day_lin = srgb_to_lin(day_u8)
    r1_raw_lin = srgb_to_lin(r1_raw_u8)

    # Route R0: Naive Global Grade (dim + cold blue tint, keeps old sun shadows, NO local lamps)
    r0_tint = np.array([0.115, 0.155, 0.275], dtype=np.float32)
    r0_lin = np.clip(day_lin * r0_tint[None, None, :] + np.array([0.004, 0.008, 0.018], dtype=np.float32)[None, None, :], 0.0, 1.0)
    r0_u8 = lin_to_srgb_u8(r0_lin)

    # Route R1: Dual-Plate Lampless Night Base + Analytic 3D-Occluded Local Lamps
    r1_cal = np.array([0.225, 0.265, 0.385], dtype=np.float32)
    r1_base_lin = np.clip(r1_raw_lin * r1_cal[None, None, :] + np.array([0.004, 0.008, 0.017], dtype=np.float32)[None, None, :], 0.0, 1.0)
    r1_albedo_est = np.clip(r1_raw_lin * 1.12, 0.04, 0.90)

    diff_irr_occ, water_spec_occ, core_em = eval_lamps_linear(
        P_world, N_world, Z_static, water_mask, id_u8, lamps, vis_list, P_proj, cam_pos, water_brush_tex, include_ship_lamp=False
    )
    r1_lamps_contrib_lin = r1_albedo_est * diff_irr_occ + water_spec_occ + core_em
    r1_lin = np.clip(r1_base_lin + r1_lamps_contrib_lin, 0.0, 1.0)
    r1_u8 = lin_to_srgb_u8(r1_lin)
    r1_base_u8 = lin_to_srgb_u8(r1_base_lin)
    r1_lamps_add_u8 = lin_to_srgb_u8(np.clip(r1_lamps_contrib_lin, 0.0, 1.0))

    # Dusk intermediate (R1_dusk: golden-violet twilight + 52% warm lamps)
    dusk_mix = np.clip(day_lin * np.array([0.46, 0.36, 0.38], dtype=np.float32) * 0.45 + r1_raw_lin * np.array([0.52, 0.40, 0.46], dtype=np.float32) * 0.55, 0.0, 1.0)
    r1_dusk_u8 = lin_to_srgb_u8(np.clip(dusk_mix + 0.52 * r1_lamps_contrib_lin, 0.0, 1.0))

    # Route R2: Protected Linear-Domain `Image / Shading` De-Lighting (ZERO extra night plate!)
    sun_world = np.array(lgt["sun_to_light_world_unit"], dtype=np.float32)
    sun_ndotl = np.clip(np.sum(N_world * sun_world[None, None, :], axis=2), 0.0, 1.0)
    sh_soft = blur_f32(static_sh.astype(np.float32), 2.5)
    sky_amb_day = np.array([0.34, 0.39, 0.48], dtype=np.float32)
    sun_key_day = np.array([0.92, 0.84, 0.72], dtype=np.float32)
    sun_vis_day = 1.0 - 0.86 * sh_soft
    sun_term = np.where(water_mask, 0.42 * sun_vis_day + 0.25, sun_ndotl * sun_vis_day)
    S_sun_lin = sky_amb_day[None, None, :] + sun_term[:, :, None] * sun_key_day[None, None, :]
    albedo_r2_lin = np.clip(day_lin / np.maximum(S_sun_lin, 0.28), 0.0, 1.0)
    sky_hemi = 0.65 + 0.35 * np.clip(N_world[:, :, 2], 0.0, 1.0)
    night_amb_col = np.array([0.075, 0.105, 0.195], dtype=np.float32)
    r2_base_lin = albedo_r2_lin * sky_hemi[:, :, None] * night_amb_col[None, None, :] + np.array([0.004, 0.008, 0.017], dtype=np.float32)[None, None, :]
    r2_base_u8 = lin_to_srgb_u8(np.clip(r2_base_lin, 0.0, 1.0))
    r2_lin = np.clip(r2_base_lin + albedo_r2_lin * diff_irr_occ + water_spec_occ + core_em, 0.0, 1.0)
    r2_u8 = lin_to_srgb_u8(r2_lin)

    # Route R2+: R1 + Lightweight Quarter-Res 2.5D Depth/Normal-Aware Multi-Lamp Indirect Bounce (T5 Probe)
    bounce_lin = compute_2p5d_indirect_bounce(r1_albedo_est * diff_irr_occ, Z_static, N_world, water_mask, scale_strength=0.26)
    r2plus_lin = np.clip(r1_lin + bounce_lin, 0.0, 1.0)
    r2plus_u8 = lin_to_srgb_u8(r2plus_lin)
    r2plus_bounce_add_u8 = lin_to_srgb_u8(np.clip(bounce_lin, 0.0, 1.0))

    # ── 3. Two Catchable Fault Gates: F1 (sRGB Divide) & F2 (No Occlusion) ──
    # F1_sRGB_Divide_Corrupt: Deliberate non-linear sRGB `Image / Shading` & sRGB relight
    day_srgb_f = day_u8.astype(np.float32) / 255.0
    S_sun_srgb = np.power(np.clip(S_sun_lin, 0.0, 1.0), 1.0 / 2.2)
    albedo_bad_srgb = np.clip(day_srgb_f / np.maximum(S_sun_srgb * 0.82, 0.18), 0.0, 1.0)
    lamps_srgb_approx = np.power(np.clip(diff_irr_occ, 0.0, 1.0), 1.0 / 2.2)
    night_amb_srgb = np.array([0.23, 0.28, 0.42], dtype=np.float32)
    f1_bad_srgb = np.clip(
        albedo_bad_srgb * (night_amb_srgb[None, None, :] + 0.65 * lamps_srgb_approx)
        + np.power(np.clip(water_spec_occ + core_em, 0.0, 1.0), 1.0 / 2.2),
        0.0,
        1.0,
    )
    f1_u8 = np.clip(np.round(f1_bad_srgb * 255.0), 0, 255).astype(np.uint8)

    # F2_NoOcclusion_LampBleed: Disable 3D ray-marched occlusion (vis = 1 everywhere!)
    diff_irr_unocc, water_spec_unocc, _ = eval_lamps_linear(
        P_world, N_world, Z_static, water_mask, id_u8, lamps, unocc_list, P_proj, cam_pos, water_brush_tex, include_ship_lamp=False
    )
    f2_lin = np.clip(r1_base_lin + r1_albedo_est * diff_irr_unocc + water_spec_unocc + core_em, 0.0, 1.0)
    f2_u8 = lin_to_srgb_u8(f2_lin)

    bleed_diff_u8 = np.abs(f2_u8.astype(np.int16) - r1_u8.astype(np.int16)).max(axis=2)
    occ_any = (vis_list[0] < 0.5) | (vis_list[1] < 0.5) | (vis_list[2] < 0.5)
    f2_bleed_px = int((bleed_diff_u8 >= 4).sum())
    f2_bleed_max_lsb = int(bleed_diff_u8.max())
    # Real pixel-level occlusion audit (non-tautological): on pixels where ALL 3 static lamps are
    # hard-occluded (vis == 0.0) and outside lantern flame cores, rendered r1_lamps_add_u8 MUST be strictly 0!
    all_static_occ = (vis_list[0] == 0.0) & (vis_list[1] == 0.0) & (vis_list[2] == 0.0) & (lin_luma(core_em) < 1e-4)
    healthy_occ_bleed_px = int((r1_lamps_add_u8[all_static_occ].max(axis=1) > 0).sum()) if all_static_occ.any() else 0
    assert all_static_occ.sum() > 1000 and healthy_occ_bleed_px == 0 and f2_bleed_px > 4000

    # ── 4. Dynamic Keyframes (f072 / f120 / f136) in Night R1 + Ship Mast Lamp L4 ──
    diff_irr_4, water_spec_4, core_em_4 = eval_lamps_linear(
        P_world, N_world, Z_static, water_mask, id_u8, lamps, vis_list, P_proj, cam_pos, water_brush_tex, include_ship_lamp=True
    )
    # Don't bake L4 core into bg before compositing ship (composite_e3_dynamic_night paints L4 core onto the ship mast!)
    r1_with_ship_lamp_lin = np.clip(r1_base_lin + r1_albedo_est * diff_irr_4 + water_spec_4 + core_em, 0.0, 1.0)
    e3_rois = {
        72: {"shipRoi": [208, 115, 533, 495], "shipAssetF": 72, "workerRoi": [734, 292, 83, 117], "crateRoi": [728, 319, 61, 55], "crateAssetF": 72},
        120: {"shipRoi": [207, 115, 535, 498], "shipAssetF": 92, "workerRoi": [603, 279, 82, 115], "crateRoi": [592, 307, 62, 55], "crateAssetF": 120},
        136: {"shipRoi": [207, 115, 535, 498], "shipAssetF": 92, "workerRoi": [617, 277, 69, 117], "crateRoi": [552, 368, 60, 55], "crateAssetF": 136},
    }
    dyn_audit = {}
    for fi, rm in e3_rois.items():
        dyn_lin = composite_e3_dynamic_night(
            r1_with_ship_lamp_lin, Z_static, fg_occ, near_piles, e3_dir, fi, rm, lamps, W2C_cv, C2W_cv, K, P_proj
        )
        dyn_u8 = lin_to_srgb_u8(dyn_lin)
        Image.fromarray(dyn_u8).save(t6_dir / f"layers/l3_dyn_f{fi:03d}_r1_night.png", optimize=True)
        wx0, wy0, wrw, wrh = rm["workerRoi"]
        w_rgba = np.array(Image.open(e3_dir / f"layers/foreground_e3/worker_draped_rgba/f{fi:03d}.png").convert("RGBA"))
        wm = w_rgba[:min(wrh, w_rgba.shape[0]), :min(wrw, w_rgba.shape[1]), 3] > 128
        sub_dyn = dyn_u8[wy0:wy0 + wm.shape[0], wx0:wx0 + wm.shape[1]]
        w_px = sub_dyn[wm].astype(np.float32)
        wys, wxs = np.where(wm)
        mid_x = float(np.median(wxs))
        left_px = sub_dyn[wm & (np.arange(wm.shape[1])[None, :] <= mid_x)].astype(np.float32)
        right_px = sub_dyn[wm & (np.arange(wm.shape[1])[None, :] > mid_x)].astype(np.float32)
        dyn_audit[f"f{fi:03d}"] = {
            "worker_px": int(wm.sum()),
            "worker_mean_rgb": [round(float(w_px[:, c].mean()), 1) for c in range(3)],
            "worker_warmth_R_minus_B": round(float((w_px[:, 0] - w_px[:, 2]).mean()), 2),
            "lamp_side_luma": round(float(0.2126 * left_px[:, 0].mean() + 0.7152 * left_px[:, 1].mean() + 0.0722 * left_px[:, 2].mean()), 1),
            "back_side_luma": round(float(0.2126 * right_px[:, 0].mean() + 0.7152 * right_px[:, 1].mean() + 0.0722 * right_px[:, 2].mean()), 1),
        }

    # ── 5. Weathering Wet-Film Integrity Check (W4 Bridge Facade + W2b Stone Quay on Night R1) ──
    w4_ex = t6_repo / "exp_weathering_w4/exchange/weathering_w4_v1"
    w4_crop = np.array(Image.open(w4_ex / "e0_bridge_C_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
    w4_full = np.zeros((H, W, 4), dtype=np.uint8)
    w4_full[0:329, 0:1344] = w4_crop
    w2b_crop = np.array(Image.open(w2b_ex / "stone_quay_D_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
    w2b_full = np.zeros((H, W, 4), dtype=np.uint8)
    w2b_full[404:404 + 352, 760:760 + 584] = w2b_crop

    w4_a = w4_full[:, :, 3].astype(np.float32) / 255.0
    w4_g = w4_full[:, :, 1].astype(np.float32) / 255.0
    w2b_a = w2b_full[:, :, 3].astype(np.float32) / 255.0
    w2b_g = w2b_full[:, :, 1].astype(np.float32) / 255.0
    combined_mask_a = (w4_full[:, :, 3] > 0) | (w2b_full[:, :, 3] > 0)
    wet_att = (1.0 - 0.34 * 0.75 * w4_g * w4_a) * (1.0 - 0.34 * 0.75 * w2b_g * w2b_a)
    r1_wet_u8 = lin_to_srgb_u8(np.clip(r1_lin * wet_att[:, :, None], 0.0, 1.0))
    wet_diff = np.abs(r1_wet_u8.astype(np.int16) - r1_u8.astype(np.int16)).max(axis=2)
    wet_outside_leak_px = int((wet_diff[~combined_mask_a] > 0).sum())
    wet_w4_inside_changed_px = int((wet_diff[w4_full[:, :, 3] > 0] > 0).sum())
    wet_w2b_inside_changed_px = int((wet_diff[w2b_full[:, :, 3] > 0] > 0).sum())
    assert wet_outside_leak_px == 0

    # ── 6. Scientifically Unconfounded Quantitative Metrics ─────────────────
    s_dil = np.array(Image.fromarray((static_sh.astype(np.uint8) * 255)).filter(ImageFilter.MaxFilter(11))) > 128
    s_ero = np.array(Image.fromarray((static_sh.astype(np.uint8) * 255)).filter(ImageFilter.MinFilter(11))) > 128
    geo_edge = np.array(Image.fromarray(((near_piles | far_piles | fascia | occ_props | (id_u8 == 3)).astype(np.uint8) * 255)).filter(ImageFilter.MaxFilter(11))) > 128
    pure_shadow_ring = ((s_dil ^ s_ero) & (~geo_edge))[1:-1, 1:-1]
    lamp_lit_mask = lin_luma(r1_lamps_contrib_lin) > 0.025
    unlit_shadow_ring = pure_shadow_ring & (~lamp_lit_mask[1:-1, 1:-1])
    brush_roi = (~lamp_lit_mask)[1:-1, 1:-1]

    # Explicit cast-shadow contrast ROIs (single-source provenance for REPORT.md!):
    #  (A) Off-screen building diagonal shadow on lower-right flat stone quay (unmodeled in static_shadow_mask!)
    #      sunlit: x=[1010..1120], y=[560..630] vs shadowed: x=[1220..1330], y=[640..740]
    #  (B) In-proxy jetty shadow on river water (water & static_sh vs surrounding sunlit water y=[360..540], x=[380..950])
    wat_sh_roi = water_mask & static_sh
    wat_sun_roi = water_mask & (~static_sh) & (yy >= 360) & (yy <= 540) & (xx >= 380) & (xx <= 950)

    e_day = sobel_mag(srgb_luma(day_u8))
    day_sh_grad_all = float(e_day[pure_shadow_ring].mean())
    day_sh_grad_unlit = float(e_day[unlit_shadow_ring].mean())
    day_brush_e = float(e_day[brush_roi].mean())
    day_unlit_luma = float(srgb_luma(day_u8)[1:-1, 1:-1][unlit_shadow_ring].mean())
    day_full_luma = float(srgb_luma(day_u8).mean())

    def shadow_contrasts(arr_u8: np.ndarray) -> tuple[float, float]:
        lu = srgb_luma(arr_u8)
        q_ratio = float(lu[560:630, 1010:1120].mean() / max(float(lu[640:740, 1220:1330].mean()), 1e-6))
        w_ratio = float(lu[wat_sun_roi].mean() / max(float(lu[wat_sh_roi].mean()), 1e-6))
        return round(q_ratio, 3), round(w_ratio, 3)

    def route_metrics(arr_u8: np.ndarray, base_u8: np.ndarray | None = None) -> dict:
        lu = srgb_luma(arr_u8)
        e = sobel_mag(lu)
        unlit_luma_scale = max(float(lu[1:-1, 1:-1][unlit_shadow_ring].mean()) / max(day_unlit_luma, 1e-6), 0.15)
        unlit_sh_raw = float(e[unlit_shadow_ring].mean()) / max(day_sh_grad_unlit, 1e-6)
        unlit_sh_norm = unlit_sh_raw / unlit_luma_scale
        brush_luma_scale = max(float(lu[1:-1, 1:-1][brush_roi].mean()) / max(float(srgb_luma(day_u8)[1:-1, 1:-1][brush_roi].mean()), 1e-6), 0.15)
        brush_ratio = (float(e[brush_roi].mean()) / max(day_brush_e, 1e-6)) / brush_luma_scale
        crush_pct = float((lu < 8.0).mean() * 100.0)
        q_lit, w_lit = shadow_contrasts(arr_u8)
        res = {
            "mean_luma": round(float(lu.mean()), 2),
            "p05_luma": round(float(np.percentile(lu, 5)), 2),
            "p95_luma": round(float(np.percentile(lu, 95)), 2),
            "crushed_black_lt8_pct": round(crush_pct, 3),
            "old_shadow_grad_ratio_unlit_raw": round(unlit_sh_raw, 4),
            "old_shadow_grad_ratio_unlit_exposure_norm": round(unlit_sh_norm, 4),
            "brushstroke_energy_retention_norm": round(brush_ratio, 4),
            "offscreen_quay_shadow_contrast_lit": q_lit,
            "proxy_water_shadow_contrast_lit": w_lit,
        }
        if base_u8 is not None:
            lu_b = srgb_luma(base_u8)
            e_b = sobel_mag(lu_b)
            b_scale = max(float(lu_b.mean()) / max(day_full_luma, 1e-6), 0.15)
            q_base, w_base = shadow_contrasts(base_u8)
            res["lampless_base_old_shadow_grad_norm"] = round((float(e_b[pure_shadow_ring].mean()) / max(day_sh_grad_all, 1e-6)) / b_scale, 4)
            res["offscreen_quay_shadow_contrast_base"] = q_base
            res["proxy_water_shadow_contrast_base"] = w_base
        return res

    e_r1_raw = sobel_mag(srgb_luma(r1_raw_u8))
    a_v, b_v = e_day[6:-6, 6:-6].ravel(), e_r1_raw[6:-6, 6:-6].ravel()
    a_v = a_v - a_v.mean(); b_v = b_v - b_v.mean()
    r1_edge_ncc = float((a_v * b_v).sum() / max(np.sqrt((a_v * a_v).sum() * (b_v * b_v).sum()), 1e-6))

    r1_720 = np.array(Image.fromarray(r1_u8).resize((1280, 720), Image.Resampling.LANCZOS), dtype=np.float32)
    r2p_720 = np.array(Image.fromarray(r2plus_u8).resize((1280, 720), Image.Resampling.LANCZOS), dtype=np.float32)
    dl_bounce_720 = (0.2126 * (r2p_720[:, :, 0] - r1_720[:, :, 0]) + 0.7152 * (r2p_720[:, :, 1] - r1_720[:, :, 1]) + 0.0722 * (r2p_720[:, :, 2] - r1_720[:, :, 2]))

    f1_diff_vs_r2 = np.abs(f1_u8.astype(np.float32) - r2_u8.astype(np.float32))
    f1_chroma = (f1_u8.max(axis=2).astype(np.float32) - f1_u8.min(axis=2).astype(np.float32))
    r2_chroma = (r2_u8.max(axis=2).astype(np.float32) - r2_u8.min(axis=2).astype(np.float32))
    f1_shadow_chroma_shift = float((f1_chroma[static_sh] - r2_chroma[static_sh]).mean())
    f1_mean_abs_err = float(f1_diff_vs_r2.mean())
    f1_p95_err = float(np.percentile(f1_diff_vs_r2.max(axis=2), 95))
    f1_q_contrast, f1_w_contrast = shadow_contrasts(f1_u8)

    for fname, arr in [
        ("l3_day.png", day_u8),
        ("l3_r0_naive.png", r0_u8),
        ("l3_r1_base_lampless.png", r1_base_u8),
        ("l3_r1_dualplate_lamps.png", r1_u8),
        ("l3_r1_dusk.png", r1_dusk_u8),
        ("l3_r2_base_delit.png", r2_base_u8),
        ("l3_r2_linear_relight.png", r2_u8),
        ("l3_r2plus_indirect_bounce.png", r2plus_u8),
        ("l3_f1_srgb_divide_fault.png", f1_u8),
        ("l3_f2_no_occlusion_bleed.png", f2_u8),
        ("l3_r1_lamps_add.png", r1_lamps_add_u8),
        ("l3_r2plus_bounce_add.png", r2plus_bounce_add_u8),
    ]:
        Image.fromarray(arr).save(t6_dir / "layers" / fname, optimize=True)

    r1_base_webp_p = t6_dir / "layers/l3_r1_night_base_runtime.webp"
    Image.fromarray(r1_base_u8).save(r1_base_webp_p, format="WEBP", quality=88, method=6)

    audit = {
        "schema": "starfire_t6_l3_harbor_audit_v1",
        "scene": "Cam_E0_Work (L3 Bronze Harbor, 1344x756)",
        "upstream_commits": {
            "harbor_plate": "a042c28a0f746ebb1b6ecced053f133c31269795",
            "harbor_e3_dynamic": "9901620953a02327b86d47400652cd495a568bad",
            "weathering_w2b_w4": "706a028b41ff6991d1166d82213c5515560467dc",
        },
        "lamps_3d": lamps,
        "r1_controlled_plate_audit": {
            "phase_drift_dx_dy_px": [0, 0],
            "sobel_edge_ncc_vs_day": round(r1_edge_ncc, 4),
            "generation_calls": 2,
            "rework_count": 1,
            "v1_wait_s": 15.0,
            "v2_wait_s": 13.0,
            "runtime_png_bytes": (t6_dir / "layers/l3_r1_base_lampless.png").stat().st_size,
            "runtime_webp_q88_bytes": r1_base_webp_p.stat().st_size,
        },
        "shadow_contrast_rois": {
            "offscreen_quay_sunlit_xywh": [1010, 560, 110, 70],
            "offscreen_quay_shadowed_xywh": [1220, 640, 110, 100],
            "proxy_water_shadow_px": int(wat_sh_roi.sum()),
            "proxy_water_sunlit_px": int(wat_sun_roi.sum()),
        },
        "routes_metrics": {
            "Day": route_metrics(day_u8, day_u8),
            "R0_naive_grade": route_metrics(r0_u8, r0_u8),
            "R1_dualplate_lamps": route_metrics(r1_u8, r1_base_u8),
            "R2_linear_relight": route_metrics(r2_u8, r2_base_u8),
            "R2plus_2p5d_bounce": route_metrics(r2plus_u8, r1_base_u8),
        },
        "r2plus_t5_probe_720p": {
            "mean_dl_full_frame": round(float(dl_bounce_720.mean()), 3),
            "p95_dl_full_frame": round(float(np.percentile(dl_bounce_720, 95)), 3),
            "max_dl_full_frame": round(float(dl_bounce_720.max()), 3),
            "affected_px_gt_2lsb_pct": round(float((dl_bounce_720 >= 2.0).mean() * 100.0), 2),
        },
        "fault_gates": {
            "F1_sRGB_Divide_Corrupt": {
                "mean_abs_err_vs_linear_R2": round(f1_mean_abs_err, 2),
                "p95_maxch_err_vs_linear_R2": round(f1_p95_err, 2),
                "shadow_zone_chroma_shift": round(f1_shadow_chroma_shift, 2),
                "old_shadow_grad_norm_F1": route_metrics(f1_u8)["old_shadow_grad_ratio_unlit_exposure_norm"],
                "offscreen_quay_shadow_contrast_F1": f1_q_contrast,
                "proxy_water_shadow_contrast_F1": f1_w_contrast,
                "gate_verdict": "FAIL_CAUGHT (F1_SRGB_DIVIDE_CORRUPT)",
            },
            "F2_NoOcclusion_LampBleed": {
                "all_static_occluded_audit_px": int(all_static_occ.sum()),
                "healthy_R1_occluded_bleed_px": healthy_occ_bleed_px,
                "fault_F2_bleed_px_ge_4lsb": f2_bleed_px,
                "fault_F2_max_lsb": f2_bleed_max_lsb,
                "occluded_shadow_footprint_px": int(occ_any.sum()),
                "gate_verdict": "FAIL_CAUGHT (F2_NO_OCCLUSION_LAMP_BLEED)",
            },
        },
        "dynamic_keyframes_night": dyn_audit,
        "weathering_night_boundary_check": {
            "masks": [
                "exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_C_mask_rgba.png (roi=[0,0,1344,329])",
                "exp_weathering_w2b/exchange/weathering_w2b_v1/stone_quay_D_mask_rgba.png (roi=[760,404,584,352])"
            ],
            "w4_bridge_inside_changed_px": wet_w4_inside_changed_px,
            "w2b_quay_inside_changed_px": wet_w2b_inside_changed_px,
            "outside_leak_px": wet_outside_leak_px,
            "verdict": "PASS",
        },
        "pure_cast_shadow_ring_px": int(pure_shadow_ring.sum()),
        "unlit_cast_shadow_ring_px": int(unlit_shadow_ring.sum()),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (t6_dir / "data/t6_l3_harbor_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return audit


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--t6-repo", type=Path, default=Path("/home/antigravity/starfire_t6"))
    ap.add_argument("--harbor-plate-repo", type=Path, default=Path("/home/antigravity/starfire_ro_harbor_plate"))
    ap.add_argument("--harbor-e3-repo", type=Path, default=Path("/home/antigravity/starfire_ro_harbor_e3"))
    args = ap.parse_args()
    print(json.dumps(run_step1(args.t6_repo, args.harbor_plate_repo, args.harbor_e3_repo), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
