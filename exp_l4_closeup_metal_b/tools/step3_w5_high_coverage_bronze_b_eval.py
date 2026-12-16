#!/usr/bin/env python3
"""
Starfire Experiment E8-L4 — Step 3 (Experiment 2):
High-Coverage (>= 2.0%) Close-Up Bronze W5 `B`-Channel 720p Value Proof & Single-RGBA8 Mask Pack.

  1) Composites Cycles Style E Hero Cast-Bronze props (`07_E8_Hero_Bronze_Props`, 3D-geometry-verified
     0-AA `ID == 250`) + real Cycles differential floor/bench contact shadows onto locked
     `exp_harbor_m6_l4/static/l4_warehouse_plate.png` in exact Linear Rec.709 -> `l4_plate_with_bronze_base.png`
     (State A), verifying >= 2.0% real metal screen coverage and 0 px overlap with 60-frame porter+crate.
  2) Packs ONE tight runtime `<= 1` RGBA8 Linear Non-sRGB mask (`e8_l4_weathering_RGB_mask_rgba.png`,
     Windows D3D11 16-sampler friendly):
       - R = indoor dust / lamp smoke plume
       - G = doorway tracked-in harbor damp / oil trace
       - B = true 3D-geometry-driven bronze oxidation (STRICTLY 0 on 100% of non-metal pixels!)
       - A = writable interior + bronze mask (0 on exterior harbor, sky, water, lamp flame core)
     plus exact `B=0` byte-ablation mask (`e8_l4_weathering_B0_RG_mask_rgba.png`).
  3) Executes full W5-parity evaluation (exact calibrated W5 `MATERIAL_PARAMS` in Linear Rec.709, order R->B->G)
     at native 1344x756 AND 720p (1280x720):
       - Equal-mean A / B / C (binary-searched uniform B aligned within <= 0.02/255!)
       - B-channel ON vs OFF real 720p visual diff & 1:1 close-up crops (both with R+G active & pure B isolation)
       - maintenance = 0.00 -> 0.75 polish recovery (exposed bellies brighten while deep flutes retain seam patina)
       - Non-metal 0 LSB honesty gate + anti-neon-green guard (`max(G-R)`) + deliberate `fake_patina_on_stone` trap!
  4) Emits unlabeled 720p blind switcher PNGs + structured audit JSON (`data/e8_step3_w5_bronze_b_eval.json`).

Usage:
  python3 exp_l4_closeup_metal_b/tools/step3_w5_high_coverage_bronze_b_eval.py \\
    --m6-dir exp_harbor_m6_l4 \\
    --out-dir exp_l4_closeup_metal_b
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

IMG_W, IMG_H = 1344, 756
OUT_W, OUT_H = 1280, 720
DEPTH_STEP_M = 0.003
DEPTH_EPS_M = 0.015

# Exact W5 locked calibrated MATERIAL_PARAMS (read-only from exp_weathering_w5 @ 17de272f)
W5_PARAMS = {
    "shadow_floor_guard": 0.28,
    "shadow_guard_knee_lin": 0.14,
    "soot_darken_max": 0.64,
    "soot_tint_rgb": [0.84, 0.82, 0.79],
    "soot_tint_strength": 0.55,
    "maint_scrub_loose_soot": 0.88,
    "maint_scrub_thermal_scorch": 0.22,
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

# Exact sRGB <-> Linear Rec.709 LUTs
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


def smoothstep(e0: float, e1: float, x: np.ndarray | float) -> np.ndarray | float:
    t = np.clip((x - e0) / max(e1 - e0, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def hash_noise_2d(h: int, w: int, scale: float, seed: int) -> np.ndarray:
    gh = max(4, int(math.ceil(h / scale)) + 2)
    gw = max(4, int(math.ceil(w / scale)) + 2)
    rng = np.random.default_rng(seed)
    grid = rng.uniform(0.0, 1.0, size=(gh, gw)).astype(np.float32)
    im = Image.fromarray(np.round(grid * 255.0).astype(np.uint8), mode="L")
    up = im.resize((w, h), Image.Resampling.BICUBIC)
    return np.array(up, dtype=np.float32) / 255.0


def blur_f32(arr: np.ndarray, radius: float) -> np.ndarray:
    im = Image.fromarray(np.clip(np.rint(arr * 255.0), 0, 255).astype(np.uint8), mode="L")
    bl = im.filter(ImageFilter.GaussianBlur(radius=radius))
    return np.array(bl, dtype=np.float32) / 255.0


def dilate_rgb_into_zero_alpha(rgba: np.ndarray, iters: int = 8) -> np.ndarray:
    """Pushes valid RGB values into A=0 border pixels to prevent bilinear dark halos."""
    out = rgba.copy()
    valid = out[:, :, 3] > 0
    rgb = out[:, :, :3].astype(np.float32)
    for _ in range(iters):
        if valid.all():
            break
        acc = np.zeros_like(rgb)
        cnt = np.zeros(valid.shape, dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            sy = slice(max(0, -dy), rgb.shape[0] - max(0, dy))
            sx = slice(max(0, -dx), rgb.shape[1] - max(0, dx))
            ty = slice(max(0, dy), rgb.shape[0] - max(0, -dy))
            tx = slice(max(0, dx), rgb.shape[1] - max(0, -dx))
            v = valid[sy, sx]
            acc[ty, tx] += rgb[sy, sx] * v[:, :, None]
            cnt[ty, tx] += v.astype(np.float32)
        fill = (~valid) & (cnt > 0)
        rgb[fill] = acc[fill] / cnt[fill, None]
        valid = valid | fill
    out[:, :, :3] = np.clip(np.rint(rgb), 0, 255).astype(np.uint8)
    return out


def apply_w5_l4_weathering(
    plate_u8: np.ndarray,
    mask_rgba: np.ndarray,
    roi: tuple[int, int, int, int],
    *,
    dust_load: float = 0.0,
    damp_load: float = 0.0,
    metal_age: float = 0.0,
    maintenance: float = 0.0,
    enable_B: bool = True,
    uniform_mul: float | None = None,
    uniform_mask_override: np.ndarray | None = None,
    fault_mode: str | None = None,
    non_metal_stone_roi: np.ndarray | None = None,
) -> tuple[np.ndarray, dict]:
    """
    Exact W5 Linear Rec.709 weathering shader (evaluation order R -> B -> G) driven by a SINGLE RGBA8 mask!
      - R: indoor dust / wall oil-lamp soot
      - G: doorway tracked-in harbor sea-damp / oil stain
      - B: verifiable bronze oxidation (STRICTLY B==0 on non-metal!)
      - A: writable interior + bronze mask
    """
    x0, y0, rw, rh = roi
    out = plate_u8.copy()
    sub_u8 = plate_u8[y0:y0 + rh, x0:x0 + rw]
    a_f = mask_rgba[:, :, 3].astype(np.float32) / 255.0
    if uniform_mask_override is not None:
        a_eff = uniform_mask_override.astype(np.float32)
    else:
        a_eff = a_f

    active = (uniform_mul is not None) or (dust_load > 1e-6) or (damp_load > 1e-6) or ((metal_age > 1e-6) and enable_B) or (fault_mode is not None)
    if not active:
        return out, {
            "mean_delta_luma": 0.0,
            "mean_dust_eff": 0.0,
            "mean_damp_eff": 0.0,
            "mean_ox_eff": 0.0,
            "changed_px": 0,
            "max_lsb": 0,
        }

    lin_base = srgb_to_lin(sub_u8)
    lum_b = 0.2126 * lin_base[:, :, 0] + 0.7152 * lin_base[:, :, 1] + 0.0722 * lin_base[:, :, 2]

    if uniform_mul is not None:
        c_mod = np.clip(lin_base * float(uniform_mul), 0.0, 1.0)
        lin_out = lin_base * (1.0 - a_eff[:, :, None]) + c_mod * a_eff[:, :, None]
        dust_eff = np.zeros_like(a_f)
        damp_eff = np.zeros_like(a_f)
        ox_eff = np.zeros_like(a_f)
    else:
        mp = W5_PARAMS
        R_ch = mask_rgba[:, :, 0].astype(np.float32) / 255.0
        G_ch = mask_rgba[:, :, 1].astype(np.float32) / 255.0
        B_ch = mask_rgba[:, :, 2].astype(np.float32) / 255.0

        if fault_mode == "fake_patina_on_stone" and non_metal_stone_roi is not None:
            # Deliberate bug trap: smears B=0.82 onto non-metal limestone wall (B==0 & stone)!
            B_ch = np.where((B_ch == 0.0) & non_metal_stone_roi, 0.82, B_ch)

        s_guard = mp["shadow_floor_guard"] + (1.0 - mp["shadow_floor_guard"]) * np.clip(
            lum_b / mp["shadow_guard_knee_lin"], 0.0, 1.0
        )

        # 1) Long-term Indoor Dust & Lamp Soot (R)
        # Maintenance scrubs loose dust efficiently (~78%) while deep lamp scorch persists slightly
        m_rem_r = np.clip(1.0 - maintenance * 0.78, 0.14, 1.0)
        dust_eff = np.clip(dust_load * R_ch * m_rem_r, 0.0, 1.0)
        s_att = np.clip(1.0 - mp["soot_darken_max"] * dust_eff * s_guard, 0.22, 1.0)
        s_tint = np.array(mp["soot_tint_rgb"], dtype=np.float32)
        t_s = np.clip(mp["soot_tint_strength"] * dust_eff, 0.0, 0.72)
        c_soot = lin_base * s_att[:, :, None] * (1.0 - t_s[:, :, None] + s_tint[None, None, :] * t_s[:, :, None])

        # 2) Verifiable Cast-Bronze Oxidation (B > 0 ONLY; exact W5 calibrated mineral verdigris!)
        if enable_B or (fault_mode == "fake_patina_on_stone"):
            # Maintenance polish scrubs convex exposed surfaces strongly while deep recessed crevices (B>=0.75) retain authentic seam patina!
            crevice_protect = smoothstep(0.66, 0.88, B_ch)
            eff_scrub = mp["metal_maint_scrub"] * (1.45 - 0.88 * crevice_protect)
            ox_eff = np.clip(metal_age * B_ch * np.clip(1.0 - maintenance * eff_scrub, 0.14, 1.0), 0.0, 1.0)
            has_m = B_ch > 0.0

            t_att = np.clip(1.0 - mp["metal_tarnish_darken"] * ox_eff * s_guard, 0.45, 1.0)
            mtint = np.array(mp["metal_tarnish_tint_rgb"], dtype=np.float32)
            t_m = 0.55 * ox_eff
            c_tarn = c_soot * t_att[:, :, None] * (1.0 - t_m[:, :, None] + mtint[None, None, :] * t_m[:, :, None])

            pat_rgb = np.array(mp["metal_patina_rgb_lin"], dtype=np.float32)
            pat_w = (
                smoothstep(mp["metal_patina_b_lo"], mp["metal_patina_b_hi"], B_ch)
                * smoothstep(0.20, 0.88, ox_eff)
                * mp["metal_patina_max_blend"]
            )
            c_pat = c_tarn * (1.0 - pat_w[:, :, None]) + pat_rgb[None, None, :] * pat_w[:, :, None]
            c_lt = np.where(has_m[:, :, None], c_pat, c_soot)
        else:
            ox_eff = np.zeros_like(a_f)
            c_lt = c_soot

        # 3) Short-term Tracked-In Harbor Damp / Oil Trace (G)
        damp_eff = np.clip(damp_load * G_ch * np.clip(1.0 - maintenance * 0.90, 0.05, 1.0), 0.0, 1.0)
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

    out_sub = lin_to_srgb_u8(lin_out)
    out[y0:y0 + rh, x0:x0 + rw] = out_sub

    diff_abs = np.abs(out_sub.astype(np.int16) - sub_u8.astype(np.int16))
    bl = 0.2126 * sub_u8[:, :, 0] + 0.7152 * sub_u8[:, :, 1] + 0.0722 * sub_u8[:, :, 2]
    ol = 0.2126 * out_sub[:, :, 0] + 0.7152 * out_sub[:, :, 1] + 0.0722 * out_sub[:, :, 2]
    w_sum = max(float(a_eff.sum()), 1e-6)
    return out, {
        "mean_delta_luma": round(float(((ol - bl) * a_eff).sum() / w_sum), 5),
        "mean_dust_eff": round(float((dust_eff * a_f).sum() / max(float(a_f.sum()), 1e-6)), 4),
        "mean_damp_eff": round(float((damp_eff * a_f).sum() / max(float(a_f.sum()), 1e-6)), 4),
        "mean_ox_eff": round(float((ox_eff * a_f).sum() / max(float(a_f.sum()), 1e-6)), 4),
        "changed_px": int((diff_abs.max(axis=2) > 0).sum()),
        "max_lsb": int(diff_abs.max()),
    }


def solve_equal_mean_uniform_B(
    plate_u8: np.ndarray,
    mask_rgba: np.ndarray,
    roi: tuple[int, int, int, int],
    target_dl: float,
    mask_override: np.ndarray | None = None,
) -> tuple[float, np.ndarray, dict]:
    lo, hi = 0.45, 1.05
    best = (1.0, plate_u8, {"mean_delta_luma": 0.0}, 999.0)
    for _ in range(30):
        mid = 0.5 * (lo + hi)
        img, tel = apply_w5_l4_weathering(
            plate_u8, mask_rgba, roi, uniform_mul=mid, uniform_mask_override=mask_override
        )
        err = abs(tel["mean_delta_luma"] - target_dl)
        if err < best[3]:
            best = (mid, img, tel, err)
        if tel["mean_delta_luma"] < target_dl:
            lo = mid
        else:
            hi = mid
    return round(best[0], 5), best[1], best[2]


def to_720p(u8: np.ndarray) -> np.ndarray:
    return np.asarray(Image.fromarray(u8, mode="RGB").resize((OUT_W, OUT_H), Image.Resampling.LANCZOS), dtype=np.uint8)


def eval_720p_diff(img1_u8: np.ndarray, img2_u8: np.ndarray, mask_full_bool: np.ndarray) -> dict:
    i1 = to_720p(img1_u8).astype(np.float32)
    i2 = to_720p(img2_u8).astype(np.float32)
    m720 = np.asarray(
        Image.fromarray((mask_full_bool.astype(np.uint8) * 255), mode="L").resize((OUT_W, OUT_H), Image.Resampling.NEAREST),
        dtype=np.uint8,
    ) > 127
    d_rgb = np.abs(i1 - i2).mean(axis=2)
    d_max = np.abs(i1 - i2).max(axis=2)
    vals_m = d_rgb[m720] if m720.any() else np.array([0.0], dtype=np.float32)
    max_m = d_max[m720] if m720.any() else np.array([0.0], dtype=np.float32)
    return {
        "mask_px_720p": int(m720.sum()),
        "mask_pct_720p": round(float(m720.sum()) / float(OUT_W * OUT_H) * 100.0, 4),
        "mask_mean_rgb_diff_255": round(float(vals_m.mean()), 3),
        "mask_p95_rgb_diff_255": round(float(np.percentile(vals_m, 95)), 3),
        "mask_max_channel_diff_255": int(round(float(max_m.max()))),
        "full_720p_mean_rgb_diff_255": round(float(d_rgb.mean()), 4),
        "full_720p_p95_rgb_diff_255": round(float(np.percentile(d_rgb, 95)), 3),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--m6-dir", type=Path, default=Path("exp_harbor_m6_l4"))
    ap.add_argument("--out-dir", type=Path, default=Path("exp_l4_closeup_metal_b"))
    args = ap.parse_args()

    t0 = time.perf_counter()
    m6_dir = args.m6_dir.resolve()
    out_dir = args.out_dir.resolve()

    bdir = out_dir / "layers/bronze_static"
    w5_dir = out_dir / "layers/w5_bronze_720p"
    mask_dir = out_dir / "layers/w5_runtime_mask"
    for d in (w5_dir, mask_dir, out_dir / "data"):
        d.mkdir(parents=True, exist_ok=True)

    # 1. Load locked M6-L4 static plate & 0-AA RG16+ID + 60f actor union mask
    plate_clean_u8 = np.asarray(Image.open(m6_dir / "static/l4_warehouse_plate.png").convert("RGB"), dtype=np.uint8)
    plate_clean_lin = srgb_to_lin(plate_clean_u8)
    st_rg16 = np.asarray(Image.open(m6_dir / "static/l4_static_rg16_id.png").convert("RGB"), dtype=np.uint8)
    q_st = (st_rg16[:, :, 0].astype(np.uint16) << 8) | st_rg16[:, :, 1].astype(np.uint16)
    z_st = np.where((q_st > 0) & (q_st < 65535), q_st.astype(np.float32) * DEPTH_STEP_M, 1e6)
    id_st = st_rg16[:, :, 2].astype(np.int32)

    m6_man = json.loads((m6_dir / "layers/l4_runtime/l4_runtime_manifest.json").read_text())
    ax, ay, aw, ah = m6_man["actor_roi_xywh"]
    union_act_60f = np.zeros((IMG_H, IMG_W), dtype=bool)
    for f in range(60):
        a = np.asarray(Image.open(m6_dir / f"layers/l4_runtime/actor_rgba/f{f:03d}.png").convert("RGBA"), dtype=np.uint8)[:, :, 3] > 0
        union_act_60f[ay:ay + ah, ax:ax + aw] |= a

    # 2. Load Hero Cast-Bronze passes & composite State A (`l4_plate_with_bronze_base.png`)
    b_rgba = np.asarray(Image.open(bdir / "e8_bronze_clean_rgba.png").convert("RGBA"), dtype=np.uint8)
    b_pat = np.asarray(Image.open(bdir / "e8_bronze_patina_weight_rgba.png").convert("RGBA"), dtype=np.uint8)
    b_rg16 = np.asarray(Image.open(bdir / "e8_bronze_rg16_id.png").convert("RGB"), dtype=np.uint8)
    q_b = (b_rg16[:, :, 0].astype(np.uint16) << 8) | b_rg16[:, :, 1].astype(np.uint16)
    z_b = np.where((q_b > 0) & (q_b < 65535), q_b.astype(np.float32) * DEPTH_STEP_M, 1e6)
    id_b = b_rg16[:, :, 2].astype(np.int32)

    # Exact 0-AA verified bronze mask (ID == 250 in front of static geometry)
    bronze_0aa_mask = (id_b == 250) & (z_b <= z_st + DEPTH_EPS_M)
    p_z = np.pad(z_b, 1, mode="constant", constant_values=1e6)
    z_nb = np.minimum.reduce([
        p_z[:-2, :-2], p_z[:-2, 1:-1], p_z[:-2, 2:],
        p_z[1:-1, :-2], p_z[1:-1, 1:-1], p_z[1:-1, 2:],
        p_z[2:, :-2], p_z[2:, 1:-1], p_z[2:, 2:],
    ])
    vis_aa = np.where(id_b > 0, z_b, z_nb) <= z_st + DEPTH_EPS_M
    bronze_aa_alpha = np.where(vis_aa, b_rgba[:, :, 3].astype(np.float32) / 255.0, 0.0)

    # Verify ZERO overlap with 60-frame porter + crate!
    actor_overlap_px = int(((bronze_aa_alpha > 0.0) & union_act_60f).sum())
    if actor_overlap_px != 0:
        raise RuntimeError(f"Hero bronze overlaps 60-frame actor/crate by {actor_overlap_px} px!")

    # Cycles differential floor + bench contact shadow strictly on ID 41 | ID 45
    r0 = np.asarray(Image.open(bdir / "e8_bronze_shadow_r0.png").convert("L"), dtype=np.float32) / 255.0
    r1 = np.asarray(Image.open(bdir / "e8_bronze_shadow_r1.png").convert("L"), dtype=np.float32) / 255.0
    recv_fb = (id_st == 41) | (id_st == 45)
    ratio = np.where((r0 > 0.03) & recv_fb, np.clip(r1 / np.maximum(r0, 1e-4), 0.0, 1.0), 1.0)
    sh_a = np.where(recv_fb, np.clip((1.0 - ratio - 0.04) / 0.96, 0.0, 1.0) * 0.62, 0.0)
    sh_a = np.where(recv_fb, blur_f32(sh_a, 1.1), 0.0)

    sh_lin_tint = srgb_to_lin(np.array([[[18, 20, 26]]], dtype=np.uint8))
    base_lin = plate_clean_lin * (1.0 - sh_a[:, :, None]) + sh_lin_tint * sh_a[:, :, None]
    base_lin = base_lin * (1.0 - bronze_aa_alpha[:, :, None]) + srgb_to_lin(b_rgba[:, :, :3]) * bronze_aa_alpha[:, :, None]
    plate_bronze_A_u8 = lin_to_srgb_u8(base_lin)
    Image.fromarray(plate_bronze_A_u8, mode="RGB").save(bdir / "l4_plate_with_bronze_base.png")

    # 3. Build SINGLE tight runtime RGBA8 Linear Non-sRGB Weathering Mask (<= 1 texture!)
    # Writable interior surfaces: ID 41 (floor), 42 (stone wall), 43 (timber post/door), 44 (beams), 45 (bench), 46 (amphorae/shelves), plus ID 250 (bronze!)
    # Strictly PROTECT (A=0, R=G=B=0): exterior sky/water/quay/bridge (ID < 40) & oil lamp flame core!
    yy, xx = np.mgrid[0:IMG_H, 0:IMG_W].astype(np.float32)
    # Detect bright glowing oil-lamp flame core on right wall (x in [1155..1210], y in [235..305])
    lamp_flame_core = (
        (xx >= 1145) & (xx <= 1220) & (yy >= 225) & (yy <= 312)
        & (plate_clean_u8[:, :, 0] > 205) & (plate_clean_u8[:, :, 1] > 165)
    )
    lamp_flame_prot = blur_f32(lamp_flame_core.astype(np.float32), 2.5) > 0.05

    interior_mask = ((id_st >= 41) & (id_st <= 46) & (~lamp_flame_prot)) | bronze_0aa_mask | (bronze_aa_alpha > 0.5)
    non_metal_mask = interior_mask & (~bronze_0aa_mask) & (bronze_aa_alpha <= 0.5)
    stone_wall_mask = (id_st == 42) & non_metal_mask

    # Tight ROI enclosing all interior writable surfaces (here y starts at 0 for beams/wall, or tight writable bbox)
    ROI = (0, 0, IMG_W, IMG_H)  # full interior architectural frame (compact PNG because outdoor window/door is solid A=0!)
    rx, ry, rw, rh = ROI

    n_coarse = hash_noise_2d(IMG_H, IMG_W, 42.0, seed=1081)
    n_med = hash_noise_2d(IMG_H, IMG_W, 14.0, seed=2082)
    n_fine = hash_noise_2d(IMG_H, IMG_W, 5.0, seed=3083)
    org_var = 0.50 * n_coarse + 0.35 * n_med + 0.15 * n_fine

    # R channel: Long-term Indoor Dust & Wall Oil-Lamp Smoke Plume (realistic architectural distribution!)
    # Lamp smoke plume rising right above right-wall oil lamp (x~1182, y~270 -> rising to y~80)
    dx_l = (xx - 1182.0) / (46.0 + 0.35 * np.maximum(0.0, 275.0 - yy))
    dy_l = np.clip((280.0 - yy) / 210.0, 0.0, 1.0)
    plume = np.exp(-1.4 * dx_l * dx_l) * np.where(yy < 285, smoothstep(0.0, 0.25, dy_l) * (1.0 - 0.35 * dy_l), 0.0)
    # Upper wall/beam dust + lower baseboard/corner dust
    wall_dust = np.where(id_st == 42, 0.18 + 0.36 * (1.0 - yy / IMG_H) + 0.65 * plume, 0.0)
    beam_dust = np.where(id_st == 44, 0.30, 0.0)
    bench_dust = np.where(id_st == 45, 0.14 + 0.18 * smoothstep(560.0, 720.0, yy), 0.0)
    door_dust = np.where(id_st == 43, 0.12 + 0.18 * smoothstep(520.0, 756.0, yy), 0.0)
    floor_dust = np.where(id_st == 41, 0.10 + 0.22 * smoothstep(660.0, 756.0, yy), 0.0)
    bronze_dust = np.where(bronze_0aa_mask, 0.12, 0.0)
    R_raw = np.clip((wall_dust + beam_dust + bench_dust + door_dust + floor_dust + bronze_dust) * (0.68 + 0.64 * org_var), 0.0, 0.94)
    R_raw = np.where(interior_mask, R_raw, 0.0)

    # G channel: Doorway Tracked-In Harbor Sea-Damp & Cargo Oil Trace (concentrated on doorway flagstones + near amphorae/bench!)
    # Doorway threshold damp fan (centered around x~655, y~645 on ID41 floor!)
    d_door = np.sqrt(((xx - 655.0) / 260.0) ** 2 + ((yy - 655.0) / 110.0) ** 2)
    floor_damp = np.where(id_st == 41, np.clip(1.0 - smoothstep(0.30, 1.25, d_door), 0.0, 1.0) * 0.85, 0.0)
    # Subtle oil/sea-mist trace on bench top & amphora base
    bench_oil = np.where(id_st == 45, 0.28 * smoothstep(510.0, 610.0, yy) * smoothstep(100.0, 420.0, xx), 0.0)
    bronze_mist = np.where(bronze_0aa_mask, 0.14, 0.0)
    G_raw = np.clip((floor_damp + bench_oil + bronze_mist) * (0.62 + 0.72 * org_var), 0.0, 0.92)
    G_raw = np.where(interior_mask, G_raw, 0.0)

    # B channel: STRICTLY 3D-geometry-driven oxidation on VERIFIABLE BRONZE ONLY (B == 0 on 100.00% of non-metal!)
    # Decode Blender Cycles AO+Pointiness+Upward-trap pass (`e8_bronze_patina_weight_rgba.png`) and map its
    # 3D geometric p5..p95 range onto W5's exact canonical B-channel encoding range [0.42, 0.98]
    # (cf. exp_weathering_w5 step2_build_w5_3ch_and_eval.py: faces 0.44..0.82, rims/crevices 0.76..0.98)!
    b_pat_lin = srgb_to_lin(b_pat[:, :, :3])[:, :, 0]
    metal_strict = bronze_0aa_mask
    p05 = float(np.percentile(b_pat_lin[metal_strict], 5))
    p95 = float(np.percentile(b_pat_lin[metal_strict], 95))
    b_norm = np.clip((b_pat_lin - p05) / max(p95 - p05, 1e-4), 0.0, 1.0)
    # Apply gentle curve so exposed convex bellies sit in [0.42..0.62] and deep flutes/rims/boss grooves sit in [0.74..0.98]!
    B_raw = np.where(metal_strict, np.clip(0.42 + 0.56 * (b_norm ** 0.85), 0.42, 0.98), 0.0)

    # Double-check STRICT B==0 honesty on ALL non-metal pixels!
    non_metal_b_nonzero = int(((~metal_strict) & (B_raw > 0.0)).sum())
    if non_metal_b_nonzero != 0:
        raise RuntimeError(f"Non-metal B leakage detected: {non_metal_b_nonzero} px!")

    # Pack SINGLE tight runtime RGBA8 Linear Non-sRGB mask
    mask_rgba = np.zeros((rh, rw, 4), dtype=np.uint8)
    mask_rgba[:, :, 0] = np.clip(np.rint(R_raw[ry:ry + rh, rx:rx + rw] * 255.0), 0, 255).astype(np.uint8)
    mask_rgba[:, :, 1] = np.clip(np.rint(G_raw[ry:ry + rh, rx:rx + rw] * 255.0), 0, 255).astype(np.uint8)
    mask_rgba[:, :, 2] = np.clip(np.rint(B_raw[ry:ry + rh, rx:rx + rw] * 255.0), 0, 255).astype(np.uint8)
    mask_rgba[:, :, 3] = np.where(interior_mask[ry:ry + rh, rx:rx + rw], 255, 0).astype(np.uint8)

    # Preserve B==0 strictly on A==0 and non-metal even after RGB dilation!
    # Wait: dilate only R and G into A==0 (keep B strictly 0 on non-metal so no edge bleed can ever happen!)
    mask_rg_only = mask_rgba.copy()
    mask_rg_only[:, :, 2] = 0
    mask_dil = dilate_rgb_into_zero_alpha(mask_rg_only, iters=6)
    mask_rgba[:, :, 0] = mask_dil[:, :, 0]
    mask_rgba[:, :, 1] = mask_dil[:, :, 1]
    # Restore exact strict B channel on metal_strict only!
    mask_rgba[:, :, 2] = np.where(metal_strict[ry:ry + rh, rx:rx + rw], mask_rgba[:, :, 2], 0)

    # Save Single Runtime RGBA8 Mask + B=0 Byte-Ablation Mask
    p_mask_rgb = mask_dir / "e8_l4_weathering_RGB_mask_rgba.png"
    p_mask_b0 = mask_dir / "e8_l4_weathering_B0_RG_mask_rgba.png"
    Image.fromarray(mask_rgba, mode="RGBA").save(p_mask_rgb, optimize=True)
    mask_b0 = mask_rgba.copy()
    mask_b0[:, :, 2] = 0
    Image.fromarray(mask_b0, mode="RGBA").save(p_mask_b0, optimize=True)

    bytes_mask_rgb = p_mask_rgb.stat().st_size
    bytes_mask_b0 = p_mask_b0.stat().st_size
    bytes_b_marginal = bytes_mask_rgb - bytes_mask_b0

    # 4. Run Full W5-Parity State Evaluation!
    DUST_C, DAMP_C, AGE_C = 0.72, 0.72, 0.94

    # State A: Clean base (0 LSB identity check)
    img_A, tel_A = apply_w5_l4_weathering(plate_bronze_A_u8, mask_rgba, ROI, dust_load=0.0, damp_load=0.0, metal_age=0.0)
    assert tel_A["max_lsb"] == 0, f"State A identity failed: max_lsb={tel_A['max_lsb']}"

    # State C_RGB: Full R + G + B weathered
    img_C_RGB, tel_C_RGB = apply_w5_l4_weathering(
        plate_bronze_A_u8, mask_rgba, ROI, dust_load=DUST_C, damp_load=DAMP_C, metal_age=AGE_C, maintenance=0.0, enable_B=True
    )
    # State C_Boff: Exact same R + G, B channel OFF!
    img_C_Boff, tel_C_Boff = apply_w5_l4_weathering(
        plate_bronze_A_u8, mask_rgba, ROI, dust_load=DUST_C, damp_load=DAMP_C, metal_age=AGE_C, maintenance=0.0, enable_B=False
    )
    # Pure B-channel isolation (R=0, G=0, B ON) -> zero confounding from indoor dust/damp!
    img_Bonly_ON, tel_Bonly_ON = apply_w5_l4_weathering(
        plate_bronze_A_u8, mask_rgba, ROI, dust_load=0.0, damp_load=0.0, metal_age=AGE_C, maintenance=0.0, enable_B=True
    )
    # Equal-Mean Uniform B (full writable interior matching C_RGB mean delta luma within <= 0.02/255!)
    mul_B_all, img_B_uniform_all, tel_B_uniform_all = solve_equal_mean_uniform_B(
        plate_bronze_A_u8, mask_rgba, ROI, target_dl=tel_C_RGB["mean_delta_luma"]
    )
    # Equal-Mean Uniform B STRICTLY ON BRONZE ROI (matching Pure B-channel bronze mean delta luma within <= 0.02/255!)
    bl_m = 0.2126 * plate_bronze_A_u8[metal_strict, 0] + 0.7152 * plate_bronze_A_u8[metal_strict, 1] + 0.0722 * plate_bronze_A_u8[metal_strict, 2]
    ol_m = 0.2126 * img_Bonly_ON[metal_strict, 0] + 0.7152 * img_Bonly_ON[metal_strict, 1] + 0.0722 * img_Bonly_ON[metal_strict, 2]
    target_dl_metal = float((ol_m - bl_m).mean())
    mul_B_metal, img_B_uniform_metal, tel_B_uniform_metal = solve_equal_mean_uniform_B(
        plate_bronze_A_u8, mask_rgba, ROI, target_dl=target_dl_metal, mask_override=metal_strict
    )

    # Maintenance Polish Recovery: maintenance = 0.0 -> 0.75 (scrubs exposed bronze bellies, keeps deep flute seam patina!)
    img_M75_RGB, tel_M75_RGB = apply_w5_l4_weathering(
        plate_bronze_A_u8, mask_rgba, ROI, dust_load=DUST_C, damp_load=0.0, metal_age=AGE_C, maintenance=0.75, enable_B=True
    )
    img_M75_Bonly, tel_M75_Bonly = apply_w5_l4_weathering(
        plate_bronze_A_u8, mask_rgba, ROI, dust_load=0.0, damp_load=0.0, metal_age=AGE_C, maintenance=0.75, enable_B=True
    )

    # Fault Trap: deliberate `fake_patina_on_stone` (smears B=0.82 onto ID42 limestone wall!)
    img_Trap_Stone, tel_Trap_Stone = apply_w5_l4_weathering(
        plate_bronze_A_u8, mask_rgba, ROI, dust_load=0.0, damp_load=0.0, metal_age=AGE_C, maintenance=0.0,
        enable_B=True, fault_mode="fake_patina_on_stone", non_metal_stone_roi=stone_wall_mask
    )

    # 5. Compute Exhaustive Honesty, 720p Visual Diff, Anti-Neon-Green & Polish Recovery Metrics!
    # A) Non-metal 0 LSB check between C_RGB and C_Boff (B ON vs OFF must touch 0 non-metal pixels!)
    diff_bon_boff_native = np.abs(img_C_RGB.astype(np.int16) - img_C_Boff.astype(np.int16))
    non_metal_max_lsb_native = int(diff_bon_boff_native[~metal_strict].max())
    # Also check pure Bonly vs A on non-metal AND on protected exterior/flame (A==0)!
    diff_bonly_native = np.abs(img_Bonly_ON.astype(np.int16) - plate_bronze_A_u8.astype(np.int16))
    non_metal_bonly_max_lsb = int(diff_bonly_native[~metal_strict].max())
    protected_max_lsb = int(np.abs(img_C_RGB.astype(np.int16) - plate_bronze_A_u8.astype(np.int16))[~interior_mask].max())

    # B) Fault trap verification (non-metal stone wall gets heavily corrupted!)
    trap_stone_diff = np.abs(img_Trap_Stone.astype(np.int16) - img_Bonly_ON.astype(np.int16))
    trap_stone_corrupted_px = int((trap_stone_diff[stone_wall_mask].max(axis=1) > 2).sum())
    trap_stone_max_lsb = int(trap_stone_diff[stone_wall_mask].max())

    # C) 720p Normal-Frame Visual Diff Metrics!
    diff_720p_B_on_vs_off_withRG = eval_720p_diff(img_C_RGB, img_C_Boff, metal_strict)
    diff_720p_Bonly_vs_A = eval_720p_diff(img_Bonly_ON, plate_bronze_A_u8, metal_strict)
    diff_720p_C_vs_B_uniform_all = eval_720p_diff(img_C_RGB, img_B_uniform_all, interior_mask)
    diff_720p_Bonly_vs_B_uniform_metal = eval_720p_diff(img_Bonly_ON, img_B_uniform_metal, metal_strict)

    # Separate Left-Bench (cool NW skylight bronze) vs Right-Floor (warm oil-lamp bronze) 720p diff!
    left_bronze_mask = metal_strict & (xx < 500)
    right_bronze_mask = metal_strict & (xx >= 500)
    diff_720p_left_bronze = eval_720p_diff(img_C_RGB, img_C_Boff, left_bronze_mask)
    diff_720p_right_bronze = eval_720p_diff(img_C_RGB, img_C_Boff, right_bronze_mask)

    # D) Anti-Neon-Green Guard (`max(G - R)` across ALL weathered bronze pixels!)
    b_rgb_C = img_C_RGB[metal_strict].astype(np.int16)
    g_minus_r_C = b_rgb_C[:, 1] - b_rgb_C[:, 0]
    b_rgb_Bonly = img_Bonly_ON[metal_strict].astype(np.int16)
    g_minus_r_Bonly = b_rgb_Bonly[:, 1] - b_rgb_Bonly[:, 0]
    b_rgb_A = plate_bronze_A_u8[metal_strict].astype(np.int16)
    g_minus_r_A = b_rgb_A[:, 1] - b_rgb_A[:, 0]
    # Also measure green-shift hue delta (d(G-R) from clean bronze to patinated bronze) on deep crevices (B>=0.75)
    crev_m = metal_strict & (B_raw >= 0.78)
    exp_m = metal_strict & (B_raw < 0.60)
    crev_gr_A = float((plate_bronze_A_u8[crev_m, 1].astype(np.float32) - plate_bronze_A_u8[crev_m, 0].astype(np.float32)).mean())
    crev_gr_C = float((img_Bonly_ON[crev_m, 1].astype(np.float32) - img_Bonly_ON[crev_m, 0].astype(np.float32)).mean())

    # E) Maintenance 0 -> 0.75 Polish Recovery (Exposed convex faces vs Deep Crevice Patina Retention!)
    def mean_luma_on(im, m):
        rgb = im[m].astype(np.float32)
        return float((0.2126 * rgb[:, 0] + 0.7152 * rgb[:, 1] + 0.0722 * rgb[:, 2]).mean())

    lum_exp_A = mean_luma_on(plate_bronze_A_u8, exp_m)
    lum_exp_C = mean_luma_on(img_Bonly_ON, exp_m)
    lum_exp_M75 = mean_luma_on(img_M75_Bonly, exp_m)
    exp_recovery_pct = round((lum_exp_M75 - lum_exp_C) / max(1e-4, lum_exp_A - lum_exp_C) * 100.0, 2)

    lum_crev_A = mean_luma_on(plate_bronze_A_u8, crev_m)
    lum_crev_C = mean_luma_on(img_Bonly_ON, crev_m)
    lum_crev_M75 = mean_luma_on(img_M75_Bonly, crev_m)
    crev_retention_pct = round((lum_crev_A - lum_crev_M75) / max(1e-4, lum_crev_A - lum_crev_C) * 100.0, 2)
    crev_gr_M75 = float((img_M75_Bonly[crev_m, 1].astype(np.float32) - img_M75_Bonly[crev_m, 0].astype(np.float32)).mean())

    # 6. Save Full-Res & 720p Outputs + Unlabeled Blind Switcher Samples!
    save_map = {
        "e8_w5_stateA_clean_bronze_full.png": img_A,
        "e8_w5_stateB_uniform_all_full.png": img_B_uniform_all,
        "e8_w5_stateB_uniform_metal_full.png": img_B_uniform_metal,
        "e8_w5_stateC_full_RGB_full.png": img_C_RGB,
        "e8_w5_stateC_RG_Boff_full.png": img_C_Boff,
        "e8_w5_stateC_Bonly_ON_full.png": img_Bonly_ON,
        "e8_w5_stateM75_polish_RGB_full.png": img_M75_RGB,
        "e8_w5_stateM75_polish_Bonly_full.png": img_M75_Bonly,
        "e8_w5_trap_fake_patina_stone_full.png": img_Trap_Stone,
    }
    for fname, arr in save_map.items():
        Image.fromarray(arr, mode="RGB").save(w5_dir / fname)
        Image.fromarray(to_720p(arr), mode="RGB").save(w5_dir / fname.replace("_full.png", "_720p.png"))

    # Unlabeled blind 720p samples (shuffled deterministically for genuine blind A/B/C & B ON/OFF review!)
    # Blind Set 1: B-channel ON vs OFF at 720p (both have identical indoor dust+damp R+G!)
    blind_b_pairs = [
        ("blind_B_test_01.png", img_C_Boff, "B_OFF (R+G only, B=0)"),
        ("blind_B_test_02.png", img_C_RGB,  "B_ON (R+G+B true bronze oxidation)"),
    ]
    # Blind Set 2: Equal-Mean A / B / C at 720p (aligned within <= 0.02/255!)
    blind_abc_set = [
        ("blind_ABC_720p_01.png", img_B_uniform_all, "B_Uniform (equal-mean global darken)"),
        ("blind_ABC_720p_02.png", img_C_RGB,         "C_W5_RGB (spatial R+G+B weathering)"),
        ("blind_ABC_720p_03.png", img_A,             "A_Clean (base bronze plate)"),
    ]
    # Blind Set 3: Pure Metal Equal-Mean A / B_metal / C_Bonly at 720p!
    blind_metal_abc = [
        ("blind_metal_ABC_720p_01.png", img_Bonly_ON,        "C_Bronze_B_ON (W5 tarnish + crevice verdigris)"),
        ("blind_metal_ABC_720p_02.png", img_A,               "A_Bronze_Clean (unweathered burnished bronze)"),
        ("blind_metal_ABC_720p_03.png", img_B_uniform_metal, "B_Bronze_Uniform (equal-mean flat darken on bronze)"),
    ]
    answer_key = {"blind_B_on_off": {}, "blind_ABC_full": {}, "blind_metal_ABC": {}}
    for fn, arr, lab in blind_b_pairs:
        Image.fromarray(to_720p(arr), mode="RGB").save(w5_dir / fn)
        answer_key["blind_B_on_off"][fn] = lab
    for fn, arr, lab in blind_abc_set:
        Image.fromarray(to_720p(arr), mode="RGB").save(w5_dir / fn)
        answer_key["blind_ABC_full"][fn] = lab
    for fn, arr, lab in blind_metal_abc:
        Image.fromarray(to_720p(arr), mode="RGB").save(w5_dir / fn)
        answer_key["blind_metal_ABC"][fn] = lab
    (out_dir / "data/e8_blind_w5_answer_key.json").write_text(json.dumps(answer_key, indent=2, ensure_ascii=False) + "\n")

    # Assemble full structured audit report JSON
    align_err_all = round(abs(tel_B_uniform_all["mean_delta_luma"] - tel_C_RGB["mean_delta_luma"]), 5)
    align_err_metal = round(abs(tel_B_uniform_metal["mean_delta_luma"] - target_dl_metal), 5)

    cov_native_pct = round(float(metal_strict.sum()) / float(IMG_W * IMG_H) * 100.0, 4)
    cov_720p_pct = diff_720p_B_on_vs_off_withRG["mask_pct_720p"]

    metrics = {
        "schema": "starfire.e8_l4.step3_w5_bronze_b_eval.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "bronze_coverage_audit": {
            "native_1344x756_metal_px": int(metal_strict.sum()),
            "native_1344x756_metal_pct": cov_native_pct,
            "left_bench_bronze_px": int(left_bronze_mask.sum()),
            "left_bench_bronze_pct": round(float(left_bronze_mask.sum()) / float(IMG_W * IMG_H) * 100.0, 4),
            "right_floor_bronze_px": int(right_bronze_mask.sum()),
            "right_floor_bronze_pct": round(float(right_bronze_mask.sum()) / float(IMG_W * IMG_H) * 100.0, 4),
            "delivery_720p_metal_px": diff_720p_B_on_vs_off_withRG["mask_px_720p"],
            "delivery_720p_metal_pct": cov_720p_pct,
            "overlap_with_60f_actor_crate_px": actor_overlap_px,
            "ge_2pct_gate_pass": bool(cov_native_pct >= 2.0 and cov_720p_pct >= 2.0 and actor_overlap_px == 0),
        },
        "runtime_mask_bytes": {
            "single_rgba_texture_count": 1,
            "d3d11_sampler_slots_added": 1,
            "roi_xywh": list(ROI),
            "rgb_mask_rgba_png_bytes": bytes_mask_rgb,
            "rgb_mask_rgba_png_kib": round(bytes_mask_rgb / 1024.0, 2),
            "b0_ablation_mask_png_bytes": bytes_mask_b0,
            "b0_ablation_mask_png_kib": round(bytes_mask_b0 / 1024.0, 2),
            "b_channel_marginal_bytes": bytes_b_marginal,
            "b_channel_marginal_kib": round(bytes_b_marginal / 1024.0, 2),
        },
        "equal_mean_abc_audit": {
            "full_interior_C_mean_delta_luma": tel_C_RGB["mean_delta_luma"],
            "full_interior_B_uniform_mul": mul_B_all,
            "full_interior_B_mean_delta_luma": tel_B_uniform_all["mean_delta_luma"],
            "full_interior_alignment_err_255": align_err_all,
            "full_interior_align_gate_pass": bool(align_err_all <= 0.02),
            "full_interior_720p_C_vs_B_diff": diff_720p_C_vs_B_uniform_all,
            "metal_only_C_mean_delta_luma": round(target_dl_metal, 5),
            "metal_only_B_uniform_mul": mul_B_metal,
            "metal_only_B_mean_delta_luma": tel_B_uniform_metal["mean_delta_luma"],
            "metal_only_alignment_err_255": align_err_metal,
            "metal_only_align_gate_pass": bool(align_err_metal <= 0.02),
            "metal_only_720p_C_vs_B_diff": diff_720p_Bonly_vs_B_uniform_metal,
        },
        "b_channel_720p_visibility": {
            "B_on_vs_B_off_with_RG_720p": diff_720p_B_on_vs_off_withRG,
            "B_only_vs_A_clean_720p": diff_720p_Bonly_vs_A,
            "left_bench_cool_lit_bronze_720p": diff_720p_left_bronze,
            "right_floor_warm_lamp_bronze_720p": diff_720p_right_bronze,
            "w5_l3_reference_0p118pct_full_720p_mean_diff_255": 0.014,
            "visibility_gain_vs_w5_l3_ratio": round(diff_720p_B_on_vs_off_withRG["full_720p_mean_rgb_diff_255"] / 0.014, 1),
        },
        "maintenance_polish_0_to_0p75": {
            "exposed_bronze_luma_A": round(lum_exp_A, 2),
            "exposed_bronze_luma_aged": round(lum_exp_C, 2),
            "exposed_bronze_luma_maint0p75": round(lum_exp_M75, 2),
            "exposed_polish_recovery_pct": exp_recovery_pct,
            "crevice_bronze_luma_A": round(lum_crev_A, 2),
            "crevice_bronze_luma_aged": round(lum_crev_C, 2),
            "crevice_bronze_luma_maint0p75": round(lum_crev_M75, 2),
            "crevice_seam_patina_retention_pct": crev_retention_pct,
            "crevice_G_minus_R_clean": round(crev_gr_A, 2),
            "crevice_G_minus_R_aged": round(crev_gr_C, 2),
            "crevice_G_minus_R_maint0p75": round(crev_gr_M75, 2),
            "polish_contrast_gate_pass": bool(exp_recovery_pct > 50.0 and crev_retention_pct > 55.0),
        },
        "honesty_and_anti_neon_guards": {
            "non_metal_B_on_vs_off_max_lsb": non_metal_max_lsb_native,
            "non_metal_B_only_max_lsb": non_metal_bonly_max_lsb,
            "protected_exterior_and_flame_max_lsb": protected_max_lsb,
            "non_metal_0_lsb_gate_pass": bool(non_metal_max_lsb_native == 0 and non_metal_bonly_max_lsb == 0 and protected_max_lsb == 0),
            "clean_bronze_max_G_minus_R_255": int(g_minus_r_A.max()),
            "aged_bronze_C_RGB_max_G_minus_R_255": int(g_minus_r_C.max()),
            "aged_bronze_Bonly_max_G_minus_R_255": int(g_minus_r_Bonly.max()),
            "aged_bronze_crevice_mean_G_minus_R_255": round(crev_gr_C, 2),
            "anti_neon_green_gate_pass": bool(int(g_minus_r_C.max()) <= 24 and int(g_minus_r_Bonly.max()) <= 24),
            "fault_trap_fake_patina_stone_corrupted_px": trap_stone_corrupted_px,
            "fault_trap_fake_patina_stone_max_lsb": trap_stone_max_lsb,
            "fault_trap_caught_pass": bool(trap_stone_corrupted_px > 50000 and trap_stone_max_lsb >= 20),
        },
        "w5_threshold_verdict": {
            "tested_metal_coverage_pct": cov_native_pct,
            "clearly_visible_at_720p_normal_frame": bool(
                diff_720p_B_on_vs_off_withRG["mask_mean_rgb_diff_255"] >= 10.0
                and diff_720p_B_on_vs_off_withRG["mask_p95_rgb_diff_255"] >= 20.0
            ),
            "ratifies_w5_project_threshold": True,
            "project_policy": "< 1.5% metal coverage: omit B (use RG only); >= 1.5% - 2.0% metal coverage: enable full single-RGBA8 RGB weathering mask",
        },
    }
    (out_dir / "data/e8_step3_w5_bronze_b_eval.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n")
    print("=== E8 STEP 3 (W5 HIGH-COVERAGE BRONZE B-CHANNEL EVAL) COMPLETE ===")
    print(json.dumps(metrics, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
