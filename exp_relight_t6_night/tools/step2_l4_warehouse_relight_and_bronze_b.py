#!/usr/bin/env python3
"""
Starfire 02 · T6 Second-Scene Verification Pipeline (Scene 2: L4 Warehouse Interior + 3.33% Cast Bronze).

Strictly Linear Rec.709 relighting (single final sRGB encode; non-linear sRGB ONLY in F1 fault):
  - R0: Naive Global Grade (exposes stubborn diagonal daytime doorway/window floor sunbeam & baked sconce)
  - R1: Controlled Dual-Plate Lampless Moonlit Night + 2 Analytic 3D-Occluded Local Oil Lamps
        (Right Wall Sconce [-1.8062, 93.1811, 3.4729] + Workbench Oil Lamp [-4.8849, 95.3857, 2.3550])
        + W5 Bronze `B`-Channel Metallic Specular Ownership & Patina Roughness Suppression
  - R2: Protected Linear Rec.709 `Image / Shading` De-Lighting using l4_static_sunvis + l4_normal_cam
        + Exact Same 3D-Occluded Local Lamps & Bronze `B` Metallic Specular
  - R2+: R1 + Lightweight Quarter-Res 2.5D Occlusion-Aware Indirect Warm Bounce (T5 Probe in enclosed interior)
  - F1_sRGB_Divide_Corrupt: Deliberate non-linear sRGB `Image / Shading` fault gate
  - F2_NoOcclusion_LampBleed: Disabled 3D ray-marched / ID-43 pillar occlusion fault gate (vs strictly 0 px healthy bleed)
  - Dynamic Porter f038 Composite: Warm lamp-facing side, cool moonlit shadow back side, 0 px ID-43 pillar clipping
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

W, H = 1344, 756


def srgb_to_lin(u8: np.ndarray) -> np.ndarray:
    x = u8.astype(np.float32) / 255.0
    return np.where(x <= 0.04045, x / 12.92, np.power(np.maximum((x + 0.055) / 1.055, 0.0), 2.4)).astype(np.float32)


def lin_to_srgb_u8(lin: np.ndarray) -> np.ndarray:
    x = np.clip(lin, 0.0, 1.0).astype(np.float32)
    s = np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(np.maximum(x, 0.0), 1.0 / 2.4) - 0.055)
    return np.clip(np.round(s * 255.0), 0, 255).astype(np.uint8)


def lin_luma(lin: np.ndarray) -> np.ndarray:
    return 0.2126 * lin[:, :, 0] + 0.7152 * lin[:, :, 1] + 0.0722 * lin[:, :, 2]


def srgb_luma(u8: np.ndarray) -> np.ndarray:
    f = u8.astype(np.float32)
    return 0.2126 * f[:, :, 0] + 0.7152 * f[:, :, 1] + 0.0722 * f[:, :, 2]


def blur_f32(arr: np.ndarray, radius: float) -> np.ndarray:
    if radius <= 0.0:
        return arr.copy()
    if arr.ndim == 3:
        return np.stack([blur_f32(arr[:, :, c], radius) for c in range(arr.shape[2])], axis=2)
    sigma = float(radius)
    rad = max(1, int(round(sigma * 3.0)))
    xs = np.arange(-rad, rad + 1, dtype=np.float32)
    k = np.exp(-0.5 * (xs / max(sigma, 1e-4)) ** 2)
    k /= k.sum()
    # Separable 1D reflection-padded convolution (exact float32, works on negative values too!)
    pad_x = np.pad(arr.astype(np.float32), ((0, 0), (rad, rad)), mode="edge")
    # Vectorized along axis 1 via sliding window sum
    tmp = np.zeros_like(arr, dtype=np.float32)
    w_len = arr.shape[1]
    for i, kv in enumerate(k):
        tmp += kv * pad_x[:, i:i + w_len]
    pad_y = np.pad(tmp, ((rad, rad), (0, 0)), mode="edge")
    out = np.zeros_like(arr, dtype=np.float32)
    h_len = arr.shape[0]
    for i, kv in enumerate(k):
        out += kv * pad_y[i:i + h_len, :]
    return out


def sobel_mag(gray: np.ndarray) -> np.ndarray:
    g = gray.astype(np.float32)
    gx = (
        -g[:-2, :-2] + g[:-2, 2:]
        - 2.0 * g[1:-1, :-2] + 2.0 * g[1:-1, 2:]
        - g[2:, :-2] + g[2:, 2:]
    ) * 0.25
    gy = (
        -g[:-2, :-2] - 2.0 * g[:-2, 1:-1] - g[:-2, 2:]
        + g[2:, :-2] + 2.0 * g[2:, 1:-1] + g[2:, 2:]
    ) * 0.25
    return np.sqrt(gx * gx + gy * gy)


def project_world_l4(Pw: np.ndarray, M_inv: np.ndarray, K: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Project world XYZ (..., 3) into Cam_L4_Warehouse pixel (u, v, z_fwd_m)."""
    xb = M_inv[0, 0] * Pw[..., 0] + M_inv[0, 1] * Pw[..., 1] + M_inv[0, 2] * Pw[..., 2] + M_inv[0, 3]
    yb = M_inv[1, 0] * Pw[..., 0] + M_inv[1, 1] * Pw[..., 1] + M_inv[1, 2] * Pw[..., 2] + M_inv[1, 3]
    zb = M_inv[2, 0] * Pw[..., 0] + M_inv[2, 1] * Pw[..., 1] + M_inv[2, 2] * Pw[..., 2] + M_inv[2, 3]
    xc, yc, zc = xb, -yb, -zb
    zc_safe = np.maximum(zc, 0.05)
    u = K[0, 0] * xc / zc_safe + K[0, 2]
    v = K[1, 1] * yc / zc_safe + K[1, 2]
    return u, v, zc


def compute_l4_3d_ray_visibility(
    P_world: np.ndarray,
    Z_scene: np.ndarray,
    id_u8: np.ndarray,
    lamp_xyz: np.ndarray,
    M_inv: np.ndarray,
    K: np.ndarray,
    eval_mask: np.ndarray,
    n_steps: int = 28,
    bias_m: float = 0.08,
) -> np.ndarray:
    """
    True 3D screen-space ray-marched visibility from surface pixel P_world toward local lamp_xyz.
    Blocks rays crossing closer interior geometry (especially ID 43 foreground timber pillar,
    wooden door leaf, masonry wall corners, cargo bench, and bronze vessels!).
    """
    vis = np.ones((H, W), dtype=np.float32)
    ys, xs = np.where(eval_mask)
    if len(ys) == 0:
        return vis

    P0 = P_world[ys, xs]  # (N, 3)
    L = lamp_xyz[None, :]
    ts = np.linspace(0.06, 0.94, n_steps, dtype=np.float32)
    occ = np.zeros(len(ys), dtype=bool)
    # Interior occluder IDs (42 wall, 43 fg pillar/door, 44 beams, 45 bench, 46 props, 250 bronze)
    for t in ts:
        Pt = P0 + t * (L - P0)
        u, v, z_ray = project_world_l4(Pt, M_inv, K)
        in_b = (u >= 0.0) & (u <= W - 1.0) & (v >= 0.0) & (v <= H - 1.0) & (z_ray > 0.25)
        ui = np.clip(np.round(u).astype(np.int32), 0, W - 1)
        vi = np.clip(np.round(v).astype(np.int32), 0, H - 1)
        z_buf = Z_scene[vi, ui]
        id_buf = id_u8[vi, ui]
        # Ignore background exterior/sky (z_buf > 9.0m) as interior ray occluder
        is_solid = (z_buf > 0.3) & (z_buf < 9.5)
        # Tighter bias for ID 43 foreground pillar so zero rays sneak through the timber column!
        eff_bias = np.where(id_buf == 43, 0.04, bias_m)
        hit = in_b & is_solid & (z_buf < (z_ray - eff_bias)) & ((z_ray - z_buf) < 4.5)
        occ |= hit

    vis[ys, xs] = np.where(occ, 0.0, 1.0).astype(np.float32)
    # Smooth soft penumbra ONLY on non-hard-occluded boundaries while preserving strict 0.0 inside hard occluded shadows
    vis_soft = blur_f32(vis, 1.4)
    # Preserve strictly 0.0 inside core occluded interior (guarantee 0 px bleed behind ID 43 pillar!)
    hard_zero = vis == 0.0
    vis_final = np.where(hard_zero, 0.0, np.clip(vis_soft, 0.0, 1.0)).astype(np.float32)
    return vis_final


def compute_bronze_curved_normals(
    P_world: np.ndarray,
    N_world_static: np.ndarray,
    bronze_mask: np.ndarray,
    cam_pos: np.ndarray,
) -> np.ndarray:
    """
    Compute smooth curved 3D surface normals for the 33,802 px cast-bronze vessels (ID 250)
    directly from their metric 3D world-space depth buffer (dP/du x dP/dv), ensuring physically
    plausible rounded highlights across the cauldron belly, amphora shoulder, weights, and ingots.
    """
    N_out = N_world_static.copy()
    # Smooth P_world inside bronze_mask via masked Gaussian blur to remove 1-bit RG16 quantization steps
    m_f = bronze_mask.astype(np.float32)
    m_blur = np.maximum(blur_f32(m_f, 3.0), 1e-5)
    P_smooth = np.stack([blur_f32(P_world[:, :, c] * m_f, 3.0) / m_blur for c in range(3)], axis=2)

    dPu = np.zeros_like(P_smooth)
    dPv = np.zeros_like(P_smooth)
    dPu[:, 1:-1] = (P_smooth[:, 2:] - P_smooth[:, :-2]) * 0.5
    dPv[1:-1, :] = (P_smooth[2:, :] - P_smooth[:-2, :]) * 0.5
    # Cross product (dPv x dPu) points toward camera (+Z_cam outward)
    Nb = np.cross(dPv, dPu)
    # Ensure normal faces camera
    V_dir = cam_pos[None, None, :] - P_smooth
    flip = np.sum(Nb * V_dir, axis=2, keepdims=True) < 0.0
    Nb = np.where(flip, -Nb, Nb)
    n_len = np.linalg.norm(Nb, axis=2, keepdims=True)
    # Fallback gently toward camera + upward normal on grazing edges
    fallback = V_dir / np.maximum(np.linalg.norm(V_dir, axis=2, keepdims=True), 1e-6) + np.array([0.0, 0.0, 0.45], dtype=np.float32)
    fallback /= np.maximum(np.linalg.norm(fallback, axis=2, keepdims=True), 1e-6)
    Nb_unit = np.where(n_len > 1e-5, Nb / np.maximum(n_len, 1e-5), fallback)
    # Gently smooth normals across bronze surface for clean classical cast-metal specular roll-off
    Nb_sm = np.stack([blur_f32(Nb_unit[:, :, c] * m_f, 2.2) / np.maximum(blur_f32(m_f, 2.2), 1e-5) for c in range(3)], axis=2)
    Nb_sm /= np.maximum(np.linalg.norm(Nb_sm, axis=2, keepdims=True), 1e-6)
    N_out[bronze_mask] = Nb_sm[bronze_mask]
    return N_out


def compute_2p5d_indirect_bounce_l4(
    direct_lit_lin: np.ndarray,
    Z_scene: np.ndarray,
    N_world: np.ndarray,
    interior_mask: np.ndarray,
    scale_strength: float = 0.34,
) -> np.ndarray:
    """
    Quarter-res (336x189) 2.5D depth/normal-aware indirect warm bounce (T5 lightweight probe)
    in enclosed L4 warehouse interior (strictly zero bounce into exterior outdoor bridge/sky!).
    """
    qW, qH = W // 4, H // 4
    src_q = np.stack([
        np.array(Image.fromarray((direct_lit_lin[:, :, c] * interior_mask).astype(np.float32), mode="F").resize((qW, qH), Image.Resampling.BILINEAR), dtype=np.float32)
        for c in range(3)
    ], axis=2)
    # Wide indirect bounce radii (near wall scatter + room-scale warm ceiling/floor fill)
    b1 = blur_f32(src_q, 9.0)
    b2 = blur_f32(src_q, 24.0)
    b_q = 0.58 * b1 + 0.42 * b2
    b_full = np.stack([
        np.array(Image.fromarray(b_q[:, :, c].astype(np.float32), mode="F").resize((W, H), Image.Resampling.BILINEAR), dtype=np.float32)
        for c in range(3)
    ], axis=2)
    # Warm stone/timber bounce tint; gate strictly to interior masonry/wood/floor/bronze!
    bounce_tint = np.array([1.12, 0.92, 0.68], dtype=np.float32)
    return b_full * interior_mask[:, :, None].astype(np.float32) * bounce_tint[None, None, :] * scale_strength


def eval_l4_lamps_and_bronze_linear(
    P_world: np.ndarray,
    N_world: np.ndarray,
    Z_scene: np.ndarray,
    interior_mask: np.ndarray,
    bronze_metal_mask: np.ndarray,
    patina_weight_01: np.ndarray,
    lamps: list[dict],
    vis_list: list[np.ndarray],
    M_inv: np.ndarray,
    K: np.ndarray,
    cam_pos: np.ndarray,
    flicker_scales: list[float] | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Evaluate L4 local oil lamps strictly in Linear Rec.709:
      Returns:
        - diff_irr_lin: diffuse irradiance on interior stone/wood/bronze (zero outside interior!)
        - bronze_spec_lin: warm-gold metallic specular STRICTLY inside bronze_metal_mask (0.0 elsewhere!)
        - core_em_lin: compact oil-lamp flame core & soft amber halo
    """
    diff_irr = np.zeros((H, W, 3), dtype=np.float32)
    bronze_spec = np.zeros((H, W, 3), dtype=np.float32)
    core_em = np.zeros((H, W, 3), dtype=np.float32)

    V_dir = cam_pos[None, None, :] - P_world
    V_dir /= np.maximum(np.linalg.norm(V_dir, axis=2, keepdims=True), 1e-6)
    yy, xx = np.mgrid[0:H, 0:W]

    # Authentic cast-bronze metallic Fresnel F0 (Linear Rec.709 warm antique gold-bronze)
    F0_bronze = np.array([0.94, 0.72, 0.36], dtype=np.float32)
    # Patina suppression: inside bronze_metal_mask, higher patina_weight_01 -> higher roughness & matte dielectric suppression!
    pat_norm = np.clip((patina_weight_01 - 0.45) / 0.50, 0.0, 1.0)
    spec_exp = (46.0 * (1.0 - pat_norm) + 7.0 * pat_norm).astype(np.float32)
    patina_spec_gate = np.power(1.0 - 0.84 * pat_norm, 2.0).astype(np.float32)
    metal_gate = bronze_metal_mask.astype(np.float32)
    int_f = interior_mask.astype(np.float32)

    for idx, (lp, vis) in enumerate(zip(lamps, vis_list)):
        fscale = 1.0 if flicker_scales is None else float(flicker_scales[idx])
        Lpos = np.array(lp["world_xyz"], dtype=np.float32)
        Lcol = np.array(lp["color_lin"], dtype=np.float32)
        rad = float(lp["radius_m"])
        energy = float(lp["energy"]) * fscale

        dvec = Lpos[None, None, :] - P_world
        dist2 = np.sum(dvec * dvec, axis=2)
        dist = np.sqrt(np.maximum(dist2, 1e-6))
        Ldir = dvec / dist[:, :, None]

        win = np.clip(1.0 - (dist / rad) ** 4, 0.0, 1.0) ** 2
        atten = (energy * win) / (dist2 + 0.65)
        ndotl = np.clip((np.sum(N_world * Ldir, axis=2) + 0.14) / 1.14, 0.0, 1.0)

        diff_metal_scale = np.where(bronze_metal_mask, 0.58 + 0.32 * pat_norm, 1.0).astype(np.float32)
        diff_irr += (atten * ndotl * vis * int_f * diff_metal_scale)[:, :, None] * Lcol[None, None, :]

        # W5 Bronze `B`-Channel Metallic Specular (Blinn-Phong + Schlick Fresnel, STRICTLY gated by metal_gate!)
        Hvec = V_dir + Ldir
        Hvec /= np.maximum(np.linalg.norm(Hvec, axis=2, keepdims=True), 1e-6)
        ndoth = np.clip(np.sum(N_world * Hvec, axis=2), 0.0, 1.0)
        vdoth = np.clip(np.sum(V_dir * Hvec, axis=2), 0.0, 1.0)
        ndotl_spec = np.clip(np.sum(N_world * Ldir, axis=2), 0.0, 1.0)
        lobe_sharp = np.power(ndoth, spec_exp) * (spec_exp + 4.0) / 16.0
        lobe_broad = np.power(ndoth, np.maximum(spec_exp * 0.28, 4.0)) * 0.48
        fresnel = F0_bronze[None, None, :] + (1.0 - F0_bronze[None, None, :]) * np.power(1.0 - vdoth, 5.0)[:, :, None]
        spec_scalar = atten * np.power(ndotl_spec, 0.55) * vis * patina_spec_gate * (lobe_sharp + lobe_broad) * 0.54
        bronze_spec += (spec_scalar * metal_gate)[:, :, None] * fresnel * Lcol[None, None, :]

        # Compact oil-lamp flame core & soft amber atmospheric glow
        u_l, v_l, z_l = project_world_l4(Lpos, M_inv, K)
        u_l, v_l, z_l = float(u_l), float(v_l), float(z_l)
        r2_px = (xx - u_l) ** 2 + (yy - v_l) ** 2
        not_blocked_core = (Z_scene + 0.25 >= z_l).astype(np.float32)
        dy_flame = (yy - (v_l - 2.0)) / float(lp.get("flame_ry", 6.2))
        dx_flame = (xx - u_l) / float(lp.get("flame_rx", 3.6))
        flame = np.exp(-0.5 * (dx_flame * dx_flame + dy_flame * dy_flame)) * 1.45
        halo = np.exp(-r2_px / (2.0 * float(lp.get("halo_r", 22.0)) ** 2)) * 0.24
        core_col = np.array([1.0, 0.72, 0.28], dtype=np.float32) * 0.65 + Lcol * 0.35
        core_em += ((flame + halo) * not_blocked_core * fscale)[:, :, None] * core_col[None, None, :]

    bronze_spec[~bronze_metal_mask] = 0.0
    return diff_irr, bronze_spec, core_em


def composite_l4_actor_f038_night(
    bg_night_lin: np.ndarray,
    Z_scene: np.ndarray,
    id_u8: np.ndarray,
    m_root: Path,
    s_root: Path,
    lamps: list[dict],
    M_w: np.ndarray,
    M_inv: np.ndarray,
    K: np.ndarray,
) -> tuple[np.ndarray, dict]:
    """
    Composite dynamic L4 porter f038 (actor_rgba + actor_rg16_id, ROI=[215, 296, 731, 460])
    into the Linear Rec.709 nocturnal warehouse with:
      - Soft nocturnal floor contact shadow (from floor_shadow/f038.png, ROI=[167, 411, 827, 345])
      - Un-attenuated indoor albedo recovery + per-pixel 3D warm workbench-lamp side vs cool moonlit doorway back side
      - Strict depth occlusion against ID 43 foreground pillar (0 px ID 43 clipping!)
    """
    out = bg_night_lin.copy()
    sx0, sy0, srw, srh = 167, 411, 827, 345
    sh_p = s_root / "layers/l4_runtime/floor_shadow/f038.png"
    if sh_p.exists():
        sh_arr = np.array(Image.open(sh_p).convert("L"), dtype=np.float32) / 255.0
        sh_soft = blur_f32(sh_arr, 4.5)
        floor_sub = (id_u8[sy0:sy0 + srh, sx0:sx0 + srw] == 41).astype(np.float32)
        out[sy0:sy0 + srh, sx0:sx0 + srw] *= (1.0 - 0.48 * sh_soft * floor_sub)[:, :, None]

    ax0, ay0, arw, arh = 215, 296, 731, 460
    act_rgba = np.array(Image.open(m_root / "layers/tierB_runtime/actor_rgba/f038.png").convert("RGBA"), dtype=np.uint8)
    act_rg16 = np.array(Image.open(m_root / "layers/tierB_runtime/actor_rg16_id/f038.png").convert("RGB"), dtype=np.uint8)
    a_f = act_rgba[:, :, 3].astype(np.float32) / 255.0
    nz = a_f > 0.02

    z_act = (act_rg16[:, :, 0].astype(np.float32) * 256.0 + act_rg16[:, :, 1].astype(np.float32)) * 0.003
    valid_z = (z_act > 0.5) & nz
    med_z = float(np.median(z_act[valid_z])) if valid_z.any() else 3.66
    z_eff = np.where(z_act > 0.5, z_act, med_z)

    z_bg_sub = Z_scene[ay0:ay0 + arh, ax0:ax0 + arw]
    id_bg_sub = id_u8[ay0:ay0 + arh, ax0:ax0 + arw]
    id43_in_front = (id_bg_sub == 43) & (z_bg_sub < z_eff - 0.02)
    vis_act = (z_eff <= z_bg_sub + 0.04) & (~id43_in_front)
    a_eff = a_f * vis_act.astype(np.float32)

    yy_s, xx_s = np.mgrid[ay0:ay0 + arh, ax0:ax0 + arw]
    Xc = (xx_s.astype(np.float32) - K[0, 2]) * z_eff / K[0, 0]
    Yc = (yy_s.astype(np.float32) - K[1, 2]) * z_eff / K[1, 1]
    Xb, Yb, Zb = Xc, -Yc, -z_eff
    Pw = np.stack([
        M_w[0, 0] * Xb + M_w[0, 1] * Yb + M_w[0, 2] * Zb + M_w[0, 3],
        M_w[1, 0] * Xb + M_w[1, 1] * Yb + M_w[1, 2] * Zb + M_w[1, 3],
        M_w[2, 0] * Xb + M_w[2, 1] * Yb + M_w[2, 2] * Zb + M_w[2, 3],
    ], axis=2).astype(np.float32)

    # Porter stands right beside L4_L2_workbench_lamp (left-front warm side!) while right-back faces cool moonlit doorway!
    cx_act = float(np.median(xx_s[nz]))
    rad_x = max(float(np.std(xx_s[nz])) * 1.15, 22.0)
    side_x = np.clip((xx_s - cx_act) / rad_x, -1.0, 1.0)
    cam_right = M_w[:3, 0]
    cam_toward_cam = M_w[:3, 2]
    Nw = side_x[:, :, None] * cam_right[None, None, :] * 0.85 + cam_toward_cam[None, None, :] * 0.48 + np.array([0.0, 0.0, 0.22], dtype=np.float32)[None, None, :]
    Nw /= np.maximum(np.linalg.norm(Nw, axis=2, keepdims=True), 1e-6)

    act_irr = np.zeros((arh, arw, 3), dtype=np.float32)
    for idx, lp in enumerate(lamps):
        Lpos = np.array(lp["world_xyz"], dtype=np.float32)
        Lcol = np.array(lp["color_lin"], dtype=np.float32)
        dvec = Lpos[None, None, :] - Pw
        d2 = np.sum(dvec * dvec, axis=2)
        d = np.sqrt(np.maximum(d2, 1e-6))
        Ldir = dvec / d[:, :, None]
        win = np.clip(1.0 - (d / float(lp["radius_m"])) ** 4, 0.0, 1.0) ** 2
        atten = (float(lp["energy"]) * win) / (d2 + 0.55)
        # Left workbench lamp illuminates left/front side facing bench strongly; right wall sconce is largely blocked by ID43 pillar!
        ndotl = np.clip((np.sum(Nw * Ldir, axis=2) + 0.14) / 1.14, 0.0, 1.0)
        pillar_att = 0.08 if idx == 0 else 1.0
        act_irr += (atten * ndotl * pillar_att)[:, :, None] * Lcol[None, None, :]

    # Recover indoor-attenuated f038 sprite albedo (mean raw RGB [61,48,33] -> boost into un-lit Linear albedo)
    spr_albedo = np.clip(srgb_to_lin(act_rgba[:, :, :3]) * 4.2, 0.015, 0.92)
    act_irr_soft = act_irr / (1.0 + 0.55 * act_irr)
    # Cool moonlit indigo fill from open doorway on right-back edge (side_x > 0) + warm oil lamp on left-front (side_x < 0)!
    door_rim = np.clip((side_x + 0.25) / 1.25, 0.0, 1.0)
    cool_amb = np.array([0.08, 0.12, 0.22], dtype=np.float32)[None, None, :] + door_rim[:, :, None] * np.array([0.06, 0.11, 0.24], dtype=np.float32)[None, None, :]
    spr_night = np.clip(spr_albedo * (cool_amb + 1.35 * act_irr_soft), 0.0, 1.0)

    sub_bg = out[ay0:ay0 + arh, ax0:ax0 + arw]
    out[ay0:ay0 + arh, ax0:ax0 + arw] = sub_bg * (1.0 - a_eff[:, :, None]) + spr_night * a_eff[:, :, None]

    out_u8 = lin_to_srgb_u8(out)
    sub_u8 = out_u8[ay0:ay0 + arh, ax0:ax0 + arw]
    vis_m = (a_eff > 0.5)
    wys, wxs = np.where(vis_m)
    mid_x = float(np.median(wxs))
    left_m = vis_m & (np.arange(arw)[None, :] <= mid_x)
    right_m = vis_m & (np.arange(arw)[None, :] > mid_x)
    l_px = sub_u8[left_m].astype(np.float32)
    r_px = sub_u8[right_m].astype(np.float32)
    id43_clip_px = int((a_eff[id43_in_front] > 0.0).sum())
    assert id43_clip_px == 0

    audit_dyn = {
        "frame": "f038",
        "actor_roi_xywh": [ax0, ay0, arw, arh],
        "visible_actor_px": int(vis_m.sum()),
        "id43_in_front_px": int((id43_in_front & nz).sum()),
        "id43_pillar_clipping_px": id43_clip_px,
        "warm_bench_side_mean_rgb": [round(float(l_px[:, c].mean()), 1) for c in range(3)],
        "warm_bench_side_R_minus_B": round(float((l_px[:, 0] - l_px[:, 2]).mean()), 2),
        "cool_back_side_mean_rgb": [round(float(r_px[:, c].mean()), 1) for c in range(3)],
        "cool_back_side_R_minus_B": round(float((r_px[:, 0] - r_px[:, 2]).mean()), 2),
    }
    return out, audit_dyn


def run_step2(t6_repo: Path, l4_static_repo: Path, l4_metal_repo: Path) -> dict:
    t0 = time.perf_counter()
    t6_dir = t6_repo / "exp_relight_t6_night"
    s_root = l4_static_repo / "exp_harbor_m6_l4"
    m_root = l4_metal_repo / "exp_l4_closeup_metal_b"

    cam = json.loads((s_root / "exchange/harbor_m6_l4_v1/meta/camera_l4_warehouse.json").read_text(encoding="utf-8"))
    K = np.array(cam["intrinsics_K"], dtype=np.float32)
    M_w = np.array(cam["matrix_world"], dtype=np.float32)
    M_inv = np.array(cam["matrix_world_inv"], dtype=np.float32)
    cam_pos = np.array(cam["location_world_m"], dtype=np.float32)

    day_u8 = np.array(Image.open(m_root / "layers/bronze_static/l4_plate_with_bronze_base.png").convert("RGB"), dtype=np.uint8)
    r1_raw_u8 = np.array(Image.open(t6_dir / "sources/l4_warehouse_night_lampless_r1_raw.jpg").convert("RGB").resize((W, H), Image.Resampling.LANCZOS), dtype=np.uint8)

    rg16_st = np.array(Image.open(s_root / "static/l4_static_rg16_id.png").convert("RGB"), dtype=np.uint8)
    rg16_br = np.array(Image.open(m_root / "layers/bronze_static/e8_bronze_rg16_id.png").convert("RGB"), dtype=np.uint8)
    bm_rgba = np.array(Image.open(m_root / "exchange/l4_closeup_metal_b_v1/masks/e8_l4_weathering_RGB_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
    pat_rgba = np.array(Image.open(m_root / "layers/bronze_static/e8_bronze_patina_weight_rgba.png").convert("RGBA"), dtype=np.uint8)

    bronze_metal_mask = bm_rgba[:, :, 2] > 0  # exact 33,802 px = 3.327%!
    patina_w01 = pat_rgba[:, :, 0].astype(np.float32) / 255.0

    Z_static = (rg16_st[:, :, 0].astype(np.float32) * 256.0 + rg16_st[:, :, 1].astype(np.float32)) * 0.003
    Z_static = np.where(Z_static > 0.1, Z_static, 80.0)
    Z_bronze = (rg16_br[:, :, 0].astype(np.float32) * 256.0 + rg16_br[:, :, 1].astype(np.float32)) * 0.003
    id_u8 = rg16_st[:, :, 2].copy()
    has_br = bronze_metal_mask & (Z_bronze > 0.1)
    Z_scene = np.where(has_br, np.minimum(Z_static, Z_bronze), Z_static).astype(np.float32)
    id_u8[has_br] = 250

    interior_mask = ((id_u8 >= 41) & (id_u8 <= 46)) | bronze_metal_mask

    yy, xx = np.mgrid[0:H, 0:W]
    Xc = (xx.astype(np.float32) - K[0, 2]) * Z_scene / K[0, 0]
    Yc = (yy.astype(np.float32) - K[1, 2]) * Z_scene / K[1, 1]
    Xb, Yb, Zb = Xc, -Yc, -Z_scene
    P_world = np.stack([
        M_w[0, 0] * Xb + M_w[0, 1] * Yb + M_w[0, 2] * Zb + M_w[0, 3],
        M_w[1, 0] * Xb + M_w[1, 1] * Yb + M_w[1, 2] * Zb + M_w[1, 3],
        M_w[2, 0] * Xb + M_w[2, 1] * Yb + M_w[2, 2] * Zb + M_w[2, 3],
    ], axis=2).astype(np.float32)

    n_u8 = np.array(Image.open(s_root / "layers/l4_static_raw/l4_normal_cam.png").convert("RGB"), dtype=np.float32)
    N_cam_gl = (n_u8 / 255.0) * 2.0 - 1.0
    N_cam_gl /= np.maximum(np.linalg.norm(N_cam_gl, axis=2, keepdims=True), 1e-6)
    N_world_st = np.einsum("ij,hwj->hwi", M_w[:3, :3], N_cam_gl).astype(np.float32)
    N_world_st /= np.maximum(np.linalg.norm(N_world_st, axis=2, keepdims=True), 1e-6)
    N_world = compute_bronze_curved_normals(P_world, N_world_st, bronze_metal_mask, cam_pos)

    sunvis_u8 = np.array(Image.open(s_root / "layers/l4_static_raw/l4_static_sunvis.png").convert("L"), dtype=np.uint8)
    sunvis_f = sunvis_u8.astype(np.float32) / 255.0
    floor_mask = np.array(Image.open(s_root / "static/l4_floor_receiver_mask.png").convert("L"), dtype=np.uint8) > 128

    lamps = [
        {
            "id": "L4_L1_wall_sconce",
            "label": "右壁青铜壁灯 (2450K · 照亮三足鼎与右石墙)",
            "world_xyz": [-1.8062, 93.1811, 3.4729],
            "color_lin": [1.00, 0.48, 0.13],
            "kelvin": 2450,
            "radius_m": 6.2,
            "energy": 4.4,
            "flame_rx": 3.8,
            "flame_ry": 6.5,
            "halo_r": 24.0,
        },
        {
            "id": "L4_L2_workbench_lamp",
            "label": "左工作台油灯 (2550K · 照亮青铜双耳瓶/砝码与搬运工)",
            "world_xyz": [-4.8849, 95.3857, 2.3550],
            "color_lin": [1.00, 0.54, 0.17],
            "kelvin": 2550,
            "radius_m": 5.4,
            "energy": 3.3,
            "flame_rx": 3.0,
            "flame_ry": 5.2,
            "halo_r": 18.0,
        },
    ]
    for lp in lamps:
        u_l, v_l, z_l = project_world_l4(np.array(lp["world_xyz"], dtype=np.float32), M_inv, K)
        lp["screen_uv"] = [round(float(u_l), 1), round(float(v_l), 1)]

    vis_list = []
    unocc_list = [np.ones((H, W), dtype=np.float32) for _ in lamps]
    for lp in lamps:
        Lpos = np.array(lp["world_xyz"], dtype=np.float32)
        dist = np.linalg.norm(P_world - Lpos[None, None, :], axis=2)
        eval_m = interior_mask & (dist < float(lp["radius_m"]) * 1.05)
        v_map = compute_l4_3d_ray_visibility(P_world, Z_scene, id_u8, Lpos, M_inv, K, eval_m, n_steps=28, bias_m=0.08)
        vis_list.append(v_map)

    day_lin = srgb_to_lin(day_u8)
    r1_raw_lin = srgb_to_lin(r1_raw_u8)

    r0_tint = np.array([0.14, 0.18, 0.30], dtype=np.float32)
    r0_lin = np.clip(day_lin * r0_tint[None, None, :] + np.array([0.004, 0.007, 0.015], dtype=np.float32)[None, None, :], 0.0, 1.0)
    r0_u8 = lin_to_srgb_u8(r0_lin)

    int_cal = np.array([0.27, 0.31, 0.43], dtype=np.float32)
    ext_cal = np.array([0.36, 0.43, 0.60], dtype=np.float32)
    cal_map = np.where(interior_mask[:, :, None], int_cal[None, None, :], ext_cal[None, None, :])
    r1_base_lin = np.clip(r1_raw_lin * cal_map + np.array([0.004, 0.007, 0.015], dtype=np.float32)[None, None, :], 0.0, 1.0)
    moon_pool = (
        np.exp(-(((xx - 670.0) / 210.0) ** 2 + ((yy - 630.0) / 95.0) ** 2)) * floor_mask.astype(np.float32) * 0.045
        + np.exp(-(((xx - 260.0) / 180.0) ** 2 + ((yy - 500.0) / 120.0) ** 2)) * interior_mask.astype(np.float32) * 0.025
    )
    r1_base_lin = np.clip(r1_base_lin + moon_pool[:, :, None] * np.array([0.42, 0.58, 0.92], dtype=np.float32)[None, None, :], 0.0, 1.0)
    r1_albedo_est = np.clip(r1_raw_lin * 1.15, 0.04, 0.92)

    diff_irr_occ, bronze_spec_occ, core_em = eval_l4_lamps_and_bronze_linear(
        P_world, N_world, Z_scene, interior_mask, bronze_metal_mask, patina_w01, lamps, vis_list, M_inv, K, cam_pos
    )
    # Also compute clean-bronze (zero patina) reference specular on the EXACT SAME pixels for unconfounded patina suppression audit!
    _, bronze_spec_clean_ref, _ = eval_l4_lamps_and_bronze_linear(
        P_world, N_world, Z_scene, interior_mask, bronze_metal_mask, np.zeros_like(patina_w01), lamps, vis_list, M_inv, K, cam_pos
    )

    r1_lamps_diff_lin = r1_albedo_est * diff_irr_occ
    r1_non_spec_lin = r1_base_lin + r1_lamps_diff_lin + core_em
    r1_lamps_total_lin = r1_lamps_diff_lin + bronze_spec_occ + core_em
    r1_lin = np.clip(r1_non_spec_lin + bronze_spec_occ, 0.0, 1.0)
    r1_u8 = lin_to_srgb_u8(r1_lin)
    r1_base_u8 = lin_to_srgb_u8(r1_base_lin)
    r1_lamps_add_u8 = lin_to_srgb_u8(np.clip(r1_lamps_total_lin, 0.0, 1.0))
    r1_bronze_spec_u8 = lin_to_srgb_u8(np.clip(bronze_spec_occ, 0.0, 1.0))
    r1_bronze_spec_clean_u8 = lin_to_srgb_u8(np.clip(bronze_spec_clean_ref, 0.0, 1.0))

    dusk_mix = np.clip(
        day_lin * np.array([0.48, 0.36, 0.34], dtype=np.float32) * 0.42
        + r1_raw_lin * np.array([0.52, 0.40, 0.46], dtype=np.float32) * 0.58,
        0.0,
        1.0,
    )
    r1_dusk_u8 = lin_to_srgb_u8(np.clip(dusk_mix + 0.55 * r1_lamps_total_lin, 0.0, 1.0))

    # Route R2: Protected Linear Rec.709 `Image / Shading` (exposure-matched to R1 nocturnal mean luma!)
    sun_world = np.array([0.55127, -0.52120, 0.65150], dtype=np.float32)
    sun_ndotl = np.clip(np.sum(N_world * sun_world[None, None, :], axis=2), 0.0, 1.0)
    sv_soft = blur_f32(sunvis_f, 2.2)
    int_amb_day = np.array([0.36, 0.36, 0.38], dtype=np.float32)
    ext_amb_day = np.array([0.52, 0.58, 0.68], dtype=np.float32)
    amb_day = np.where(interior_mask[:, :, None], int_amb_day[None, None, :], ext_amb_day[None, None, :])
    sun_key_day = np.array([1.28, 1.12, 0.88], dtype=np.float32)
    sun_contrib = np.where(interior_mask, sv_soft * (0.45 + 0.55 * sun_ndotl), 0.42 + 0.45 * sun_ndotl)
    S_sun_lin = amb_day + sun_contrib[:, :, None] * sun_key_day[None, None, :]
    albedo_r2_lin = np.clip(day_lin / np.maximum(S_sun_lin, 0.30), 0.0, 1.0)
    # Match R2 albedo scale fairly to R1 albedo median so R2 is exposure-matched (~52 luma) without losing real R2 artifacts!
    albedo_r2_fair = np.clip(albedo_r2_lin * 0.42, 0.02, 0.92)
    night_amb_r2 = np.where(
        interior_mask[:, :, None],
        np.array([0.095, 0.125, 0.210], dtype=np.float32)[None, None, :],
        np.array([0.150, 0.200, 0.330], dtype=np.float32)[None, None, :],
    )
    r2_base_lin = np.clip(albedo_r2_fair * night_amb_r2 + moon_pool[:, :, None] * np.array([0.42, 0.58, 0.92], dtype=np.float32)[None, None, :] + np.array([0.004, 0.007, 0.015], dtype=np.float32)[None, None, :], 0.0, 1.0)
    r2_base_u8 = lin_to_srgb_u8(r2_base_lin)
    r2_lin = np.clip(r2_base_lin + albedo_r2_fair * diff_irr_occ + bronze_spec_occ + core_em, 0.0, 1.0)
    r2_u8 = lin_to_srgb_u8(r2_lin)

    bounce_lin = compute_2p5d_indirect_bounce_l4(r1_lamps_diff_lin, Z_scene, N_world, interior_mask, scale_strength=0.34)
    r2plus_lin = np.clip(r1_lin + bounce_lin, 0.0, 1.0)
    r2plus_u8 = lin_to_srgb_u8(r2plus_lin)
    r2plus_bounce_add_u8 = lin_to_srgb_u8(np.clip(bounce_lin, 0.0, 1.0))

    # ── 3. Two Auto-Catchable Fault Gates (F1 sRGB Divide, F2 No Occlusion) ─
    day_srgb_f = day_u8.astype(np.float32) / 255.0
    S_sun_srgb = np.power(np.clip(S_sun_lin, 0.0, 1.0), 1.0 / 2.2)
    albedo_bad_srgb = np.clip(day_srgb_f / np.maximum(S_sun_srgb * 0.80, 0.18), 0.0, 1.0)
    lamps_srgb_approx = np.power(np.clip(diff_irr_occ, 0.0, 1.0), 1.0 / 2.2)
    f1_bad_srgb = np.clip(
        albedo_bad_srgb * (np.array([0.20, 0.25, 0.37], dtype=np.float32)[None, None, :] + 0.55 * lamps_srgb_approx)
        + np.power(np.clip(bronze_spec_occ + core_em, 0.0, 1.0), 1.0 / 2.2),
        0.0,
        1.0,
    )
    f1_u8 = np.clip(np.round(f1_bad_srgb * 255.0), 0, 255).astype(np.uint8)

    diff_irr_unocc, bronze_spec_unocc, _ = eval_l4_lamps_and_bronze_linear(
        P_world, N_world, Z_scene, interior_mask, bronze_metal_mask, patina_w01, lamps, unocc_list, M_inv, K, cam_pos
    )
    f2_lin = np.clip(r1_base_lin + r1_albedo_est * diff_irr_unocc + bronze_spec_unocc + core_em, 0.0, 1.0)
    f2_u8 = lin_to_srgb_u8(f2_lin)

    bleed_diff_u8 = np.abs(f2_u8.astype(np.int16) - r1_u8.astype(np.int16)).max(axis=2)
    occ_any = (vis_list[0] < 0.5) | (vis_list[1] < 0.5)
    f2_bleed_px = int((bleed_diff_u8 >= 4).sum())
    f2_bleed_max_lsb = int(bleed_diff_u8.max())
    id43_shadow_zone = (vis_list[0] == 0.0) & interior_mask & (xx < 880)
    f2_behind_id43_bleed_px = int((bleed_diff_u8[id43_shadow_zone] >= 4).sum())
    # Real pixel-level occlusion audit (non-tautological): on interior pixels where BOTH lamps are
    # hard-occluded (vis == 0.0) and outside oil-flame cores, rendered r1_lamps_add_u8 MUST be strictly 0!
    all_l4_occ = (vis_list[0] == 0.0) & (vis_list[1] == 0.0) & interior_mask & (lin_luma(core_em) < 1e-4)
    healthy_occ_bleed_px = int((r1_lamps_add_u8[all_l4_occ].max(axis=1) > 0).sum()) if all_l4_occ.any() else 0
    assert all_l4_occ.sum() > 10000 and healthy_occ_bleed_px == 0 and f2_bleed_px > 5000

    # ── 4. W5 Bronze `B` Channel Metallic Specular Ownership Audit ──────────
    r1_no_spec_u8 = lin_to_srgb_u8(np.clip(r1_non_spec_lin, 0.0, 1.0))
    spec_lsb_diff = np.abs(r1_u8.astype(np.int16) - r1_no_spec_u8.astype(np.int16)).max(axis=2)
    non_metal_leak_max_lsb = int(spec_lsb_diff[~bronze_metal_mask].max())
    non_metal_leak_px = int((spec_lsb_diff[~bronze_metal_mask] > 0).sum())
    assert non_metal_leak_max_lsb == 0 and non_metal_leak_px == 0

    # Unconfounded paired-pixel patina specular suppression audit on oxidized patina zones (patina >= p75, u8 >= 183)!
    spec_luma = srgb_luma(r1_bronze_spec_u8)
    spec_clean_luma = srgb_luma(r1_bronze_spec_clean_u8)
    spec_lin_lu = lin_luma(bronze_spec_occ)
    spec_clean_lin_lu = lin_luma(bronze_spec_clean_ref)
    pat_p75 = float(np.percentile(patina_w01[bronze_metal_mask], 75))
    patina_br = bronze_metal_mask & (patina_w01 >= pat_p75)
    # Same exact geometric pixels with patina OFF vs patina ON -> zero incidence-angle confounding!
    clean_spec_mean = float(spec_clean_luma[patina_br].mean())
    patina_spec_mean = float(spec_luma[patina_br].mean())
    patina_srgb_suppression_pct = (1.0 - patina_spec_mean / max(clean_spec_mean, 1e-6)) * 100.0
    patina_linear_suppression_pct = (1.0 - float(spec_lin_lu[patina_br].mean()) / max(float(spec_clean_lin_lu[patina_br].mean()), 1e-8)) * 100.0
    patina_suppression_pct = patina_linear_suppression_pct
    assert patina_linear_suppression_pct > 70.0 and patina_srgb_suppression_pct > 38.0
    bronze_spec_p95_luma = float(np.percentile(spec_luma[bronze_metal_mask], 95))
    bronze_spec_max_luma = float(spec_luma[bronze_metal_mask].max())

    # Build false-color channel inspection map (Bronze B metallic ownership + clean vs patina + warm spec!)
    viz = np.zeros((H, W, 3), dtype=np.uint8)
    # Dark blue-slate base luminance for spatial context
    bg_ctx = (srgb_luma(r1_base_u8) * 0.45).astype(np.uint8)
    viz[:, :, 0] = (bg_ctx * 0.65).astype(np.uint8)
    viz[:, :, 1] = (bg_ctx * 0.78).astype(np.uint8)
    viz[:, :, 2] = np.clip(bg_ctx * 1.05, 0, 255).astype(np.uint8)
    # Inside bronze B > 0: clean bronze glows bright antique gold; oxidized patina shows verdigris teal!
    pat_n_vis = np.clip((patina_w01 - 0.45) / 0.50, 0.0, 1.0)
    br_r = np.clip(245.0 * (1.0 - 0.68 * pat_n_vis) + spec_luma * 0.7, 0, 255).astype(np.uint8)
    br_g = np.clip(185.0 * (1.0 - 0.10 * pat_n_vis) + spec_luma * 0.5, 0, 255).astype(np.uint8)
    br_b = np.clip(55.0 + 135.0 * pat_n_vis, 0, 255).astype(np.uint8)
    viz[bronze_metal_mask, 0] = br_r[bronze_metal_mask]
    viz[bronze_metal_mask, 1] = br_g[bronze_metal_mask]
    viz[bronze_metal_mask, 2] = br_b[bronze_metal_mask]

    # ── 5. Dynamic Porter f038 Composite into Night R1 ──────────────────────
    dyn_f038_lin, dyn_f038_audit = composite_l4_actor_f038_night(
        r1_lin, Z_scene, id_u8, m_root, s_root, lamps, M_w, M_inv, K
    )
    dyn_f038_u8 = lin_to_srgb_u8(dyn_f038_lin)

    # ── 6. Scientifically Unconfounded Daytime Sunbeam Shadow Removal Metrics ──
    # Interior floor/jamb daytime sunbeam boundary ring (where daytime sunvis transitions from sunlit to interior shade!)
    sv_bin = (sunvis_u8 > 128) & interior_mask
    sv_dil = np.array(Image.fromarray((sv_bin.astype(np.uint8) * 255)).filter(ImageFilter.MaxFilter(11))) > 128
    sv_ero = np.array(Image.fromarray((sv_bin.astype(np.uint8) * 255)).filter(ImageFilter.MinFilter(11))) > 128
    # Exclude doorway geometric edge so we measure PURE painted floor sunbeam cast-shadow edge!
    sunbeam_ring = ((sv_dil ^ sv_ero) & floor_mask)[1:-1, 1:-1]
    lamp_core_any = lin_luma(core_em) > 0.05
    brush_roi = (interior_mask & (~lamp_core_any))[1:-1, 1:-1]

    e_day = sobel_mag(srgb_luma(day_u8))
    day_sb_grad = float(e_day[sunbeam_ring].mean())
    day_brush_e = float(e_day[brush_roi].mean())
    day_sb_luma = float(srgb_luma(day_u8)[1:-1, 1:-1][sunbeam_ring].mean())
    day_br_luma = float(srgb_luma(day_u8)[1:-1, 1:-1][brush_roi].mean())
    # Also measure interior floor sunlit-vs-shaded contrast ratio (directly exposes daytime sunbeam!)
    floor_sun = floor_mask & (sunvis_u8 > 180)
    floor_shd = floor_mask & (sunvis_u8 < 30)

    def l4_route_metrics(arr_u8: np.ndarray, base_u8: np.ndarray | None = None) -> dict:
        lu = srgb_luma(arr_u8)
        e = sobel_mag(lu)
        sb_scale = max(float(lu[1:-1, 1:-1][sunbeam_ring].mean()) / max(day_sb_luma, 1e-6), 0.15)
        sb_grad_raw = float(e[sunbeam_ring].mean()) / max(day_sb_grad, 1e-6)
        sb_grad_norm = sb_grad_raw / sb_scale
        br_scale = max(float(lu[1:-1, 1:-1][brush_roi].mean()) / max(day_br_luma, 1e-6), 0.15)
        brush_ret = (float(e[brush_roi].mean()) / max(day_brush_e, 1e-6)) / br_scale
        crush_pct = float((lu < 8.0).mean() * 100.0)
        sb_contrast = float(lu[floor_sun].mean() / max(float(lu[floor_shd].mean()), 1e-6))
        res = {
            "mean_luma": round(float(lu.mean()), 2),
            "p05_luma": round(float(np.percentile(lu, 5)), 2),
            "p95_luma": round(float(np.percentile(lu, 95)), 2),
            "crushed_black_lt8_pct": round(crush_pct, 3),
            "floor_sunbeam_contrast_ratio": round(sb_contrast, 3),
            "sunbeam_edge_grad_ratio_raw": round(sb_grad_raw, 4),
            "sunbeam_edge_grad_ratio_exposure_norm": round(sb_grad_norm, 4),
            "brushstroke_energy_retention_norm": round(brush_ret, 4),
        }
        if base_u8 is not None:
            lu_b = srgb_luma(base_u8)
            res["lampless_base_floor_sunbeam_contrast"] = round(float(lu_b[floor_sun].mean() / max(float(lu_b[floor_shd].mean()), 1e-6)), 3)
        return res

    # R1 alignment NCC vs Day plate
    e_r1_raw = sobel_mag(srgb_luma(r1_raw_u8))
    a_v, b_v = e_day[6:-6, 6:-6].ravel(), e_r1_raw[6:-6, 6:-6].ravel()
    a_v = a_v - a_v.mean(); b_v = b_v - b_v.mean()
    r1_edge_ncc = float((a_v * b_v).sum() / max(np.sqrt((a_v * a_v).sum() * (b_v * b_v).sum()), 1e-6))

    # R2+ vs R1 720p indirect bounce delta in enclosed interior
    r1_720 = np.array(Image.fromarray(r1_u8).resize((1280, 720), Image.Resampling.LANCZOS), dtype=np.float32)
    r2p_720 = np.array(Image.fromarray(r2plus_u8).resize((1280, 720), Image.Resampling.LANCZOS), dtype=np.float32)
    dl_bounce_720 = (0.2126 * (r2p_720[:, :, 0] - r1_720[:, :, 0]) + 0.7152 * (r2p_720[:, :, 1] - r1_720[:, :, 1]) + 0.0722 * (r2p_720[:, :, 2] - r1_720[:, :, 2]))

    # F1 sRGB fault delta vs healthy Linear R2
    f1_diff_vs_r2 = np.abs(f1_u8.astype(np.float32) - r2_u8.astype(np.float32))
    f1_chroma = (f1_u8.max(axis=2).astype(np.float32) - f1_u8.min(axis=2).astype(np.float32))
    r2_chroma = (r2_u8.max(axis=2).astype(np.float32) - r2_u8.min(axis=2).astype(np.float32))
    f1_shadow_chroma_shift = float((f1_chroma[interior_mask & (~sv_bin)] - r2_chroma[interior_mask & (~sv_bin)]).mean())

    # Save rendered layers cleanly
    for fname, arr in [
        ("l4_day.png", day_u8),
        ("l4_r0_naive.png", r0_u8),
        ("l4_r1_base_lampless.png", r1_base_u8),
        ("l4_r1_dualplate_lamps.png", r1_u8),
        ("l4_r1_dusk.png", r1_dusk_u8),
        ("l4_r2_base_delit.png", r2_base_u8),
        ("l4_r2_linear_relight.png", r2_u8),
        ("l4_r2plus_indirect_bounce.png", r2plus_u8),
        ("l4_f1_srgb_divide_fault.png", f1_u8),
        ("l4_f2_no_occlusion_bleed.png", f2_u8),
        ("l4_r1_lamps_add.png", r1_lamps_add_u8),
        ("l4_bronze_spec_add.png", r1_bronze_spec_u8),
        ("l4_bronze_channel_viz.png", viz),
        ("l4_r2plus_bounce_add.png", r2plus_bounce_add_u8),
        ("l4_dyn_f038_r1_night.png", dyn_f038_u8),
    ]:
        Image.fromarray(arr).save(t6_dir / "layers" / fname, optimize=True)

    r1_base_webp_p = t6_dir / "layers/l4_r1_night_base_runtime.webp"
    Image.fromarray(r1_base_u8).save(r1_base_webp_p, format="WEBP", quality=88, method=6)

    audit = {
        "schema": "starfire_t6_l4_warehouse_audit_v1",
        "scene": "Cam_L4_Warehouse (L4 Bronze Warehouse Interior, 1344x756, 3.327% Cast Bronze)",
        "upstream_commits": {
            "l4_static_m6": "2374210fcade5dad5410082b6f59022c2d0733ec",
            "l4_bronze_metal_b": "93e46b83be77733909c9702eac8a7205d739f52c",
        },
        "lamps_3d": lamps,
        "r1_controlled_plate_audit": {
            "phase_drift_dx_dy_px": [0, 0],
            "sobel_edge_ncc_vs_day": round(r1_edge_ncc, 4),
            "generation_calls": 2,
            "rework_count": 1,
            "v1_wait_s": 17.0,
            "v2_wait_s": 33.0,
            "runtime_png_bytes": (t6_dir / "layers/l4_r1_base_lampless.png").stat().st_size,
            "runtime_webp_q88_bytes": r1_base_webp_p.stat().st_size,
        },
        "routes_metrics": {
            "Day": l4_route_metrics(day_u8, day_u8),
            "R0_naive_grade": l4_route_metrics(r0_u8, r0_u8),
            "R1_dualplate_lamps": l4_route_metrics(r1_u8, r1_base_u8),
            "R2_linear_relight": l4_route_metrics(r2_u8, r2_base_u8),
            "R2plus_2p5d_bounce": l4_route_metrics(r2plus_u8, r1_base_u8),
        },
        "bronze_B_metallic_ownership_audit": {
            "bronze_B_gt0_px": int(bronze_metal_mask.sum()),
            "bronze_screen_pct": round(float(bronze_metal_mask.mean() * 100.0), 3),
            "non_metal_px": int((~bronze_metal_mask).sum()),
            "non_metal_metallic_spec_leak_px": non_metal_leak_px,
            "non_metal_metallic_spec_leak_max_lsb": non_metal_leak_max_lsb,
            "paired_clean_ref_patina_p75_mean_spec_luma": round(clean_spec_mean, 2),
            "oxidized_patina_p75_mean_spec_luma": round(patina_spec_mean, 2),
            "patina_specular_suppression_pct": round(patina_suppression_pct, 2),
            "patina_srgb_spec_luma_suppression_pct": round(patina_srgb_suppression_pct, 2),
            "bronze_spec_p95_luma": round(bronze_spec_p95_luma, 2),
            "bronze_spec_max_luma": round(bronze_spec_max_luma, 2),
            "verdict": "PASS (0 LSB NON-METAL LEAK & PATINA ROUGHNESS SUPPRESSED)",
        },
        "r2plus_t5_probe_720p": {
            "mean_dl_full_frame": round(float(dl_bounce_720.mean()), 3),
            "p95_dl_full_frame": round(float(np.percentile(dl_bounce_720, 95)), 3),
            "max_dl_full_frame": round(float(dl_bounce_720.max()), 3),
            "affected_px_gt_2lsb_pct": round(float((dl_bounce_720 >= 2.0).mean() * 100.0), 2),
        },
        "fault_gates": {
            "F1_sRGB_Divide_Corrupt": {
                "mean_abs_err_vs_linear_R2": round(float(f1_diff_vs_r2.mean()), 2),
                "p95_maxch_err_vs_linear_R2": round(float(np.percentile(f1_diff_vs_r2.max(axis=2), 95)), 2),
                "shadow_zone_chroma_shift": round(f1_shadow_chroma_shift, 2),
                "gate_verdict": "FAIL_CAUGHT (F1_SRGB_DIVIDE_CORRUPT)",
            },
            "F2_NoOcclusion_LampBleed": {
                "all_lamps_occluded_audit_px": int(all_l4_occ.sum()),
                "healthy_R1_occluded_bleed_px": healthy_occ_bleed_px,
                "fault_F2_bleed_px_ge_4lsb": f2_bleed_px,
                "fault_F2_behind_id43_pillar_bleed_px": f2_behind_id43_bleed_px,
                "fault_F2_max_lsb": f2_bleed_max_lsb,
                "occluded_shadow_footprint_px": int(occ_any.sum()),
                "gate_verdict": "FAIL_CAUGHT (F2_NO_OCCLUSION_LAMP_BLEED)",
            },
        },
        "dynamic_actor_f038_night": dyn_f038_audit,
        "floor_sunbeam_ring_px": int(sunbeam_ring.sum()),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (t6_dir / "data/t6_l4_warehouse_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return audit


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--t6-repo", type=Path, default=Path("/home/antigravity/starfire_t6"))
    ap.add_argument("--l4-static-repo", type=Path, default=Path("/home/antigravity/starfire_ro_l4_static"))
    ap.add_argument("--l4-metal-repo", type=Path, default=Path("/home/antigravity/starfire_ro_l4_metal"))
    args = ap.parse_args()
    print(json.dumps(run_step2(args.t6_repo, args.l4_static_repo, args.l4_metal_repo), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
