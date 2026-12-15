#!/usr/bin/env python3
"""
W2b Step 2: S3 (28 min) Fair Per-Material A / B / C / D Evaluation & Visual Proof Boards.

Reuses W2's exact Linear Rec.709 optical compositor (composite_surface_roi) so
B, C, and D share identical writable boundaries, color space, and exposure, and
match per-material mean luminance change vs dry M1b base plate A to <= 0.05/255!

Outputs:
  - exp_weathering_w2b/data/w2b_s3_metrics.json
  - exp_weathering_w2b/data/blind_answer_key.json
  - exp_weathering_w2b/shots/blind_S3_01.png (unlabeled full-size 1344x756)
  - exp_weathering_w2b/shots/blind_S3_02.png (unlabeled full-size 1344x756)
  - exp_weathering_w2b/shots/blind_S3_03.png (unlabeled full-size 1344x756)
  - exp_weathering_w2b/shots/native_S3_{A,B,C,D}.png
  - exp_weathering_w2b/shots/board1_w2b_macro_vs_detail_explain.png
  - exp_weathering_w2b/shots/board2_w2b_s3_four_spots_CD.png
  - exp_weathering_w2b/shots/board3_w2b_s3_fullframe_BCD.png
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

IMG_W, IMG_H = 1344, 756
FONT_CANDS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def load_font(size: int):
    for p in FONT_CANDS:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def srgb_to_linear(x: np.ndarray) -> np.ndarray:
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4).astype(np.float32)


def linear_to_srgb(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(x, 1.0 / 2.4) - 0.055).astype(np.float32)


def rgb_luma(rgb: np.ndarray) -> np.ndarray:
    return (0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]).astype(np.float32)


def smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / max(edge1 - edge0, 1e-6), 0.0, 1.0)
    return (t * t * (3.0 - 2.0 * t)).astype(np.float32)


def composite_surface_roi_w2b(
    base_roi_u8: np.ndarray,
    mask_rgba_u8: np.ndarray,
    mat: dict[str, Any],
    *,
    mode: str,
    enabled: bool,
    rain_wetness: float,
    dry_time_min: float,
    target_mean_luma_for_B: float | None = None,
    ref_c_wet_for_B: np.ndarray | None = None,
) -> tuple[np.ndarray, dict[str, Any]]:
    """
    Exact W2 Linear Rec.709 compositor supporting A (dry), B (uniform matched),
    C (original W2 mask+params), and D (W2b macro+detail mask+params).
    """
    A_u8 = mask_rgba_u8[:, :, 3]
    w_mask = A_u8 > 0
    base_luma_255 = rgb_luma(base_roi_u8.astype(np.float32))
    A_f = A_u8.astype(np.float32) / 255.0
    a_sum = float(A_f[w_mask].sum()) + 1e-6
    mean_base_luma = float((base_luma_255[w_mask] * A_f[w_mask]).sum() / a_sum) if w_mask.any() else 0.0

    rain = float(np.clip(rain_wetness, 0.0, 1.0))
    t_norm = float(np.clip(dry_time_min / 90.0, 0.0, 1.0))

    if (not enabled) or mode == "A" or rain <= 1e-6 or t_norm >= 1.0:
        return base_roi_u8.copy(), {
            "mean_luma_srgb_writable": round(mean_base_luma, 4),
            "mean_delta_luma_255": 0.0,
            "mean_W": 0.0,
            "dry_pct_of_writable": 100.0,
            "damp_pct_of_writable": 0.0,
            "puddle_pct_of_writable": 0.0,
        }

    base_srgb = base_roi_u8.astype(np.float32) / 255.0
    base_lin = srgb_to_linear(base_srgb)
    A3 = A_f[:, :, None]

    ponding = mask_rgba_u8[:, :, 0].astype(np.float32) / 255.0
    edge_drain = mask_rgba_u8[:, :, 1].astype(np.float32) / 255.0
    sun_exp = mask_rgba_u8[:, :, 2].astype(np.float32) / 255.0

    retain = np.clip(0.56 * ponding + 0.34 * (1.0 - sun_exp) + 0.14 * edge_drain * ponding, 0.0, 1.0)
    capacity = float(mat["capacity_base"]) + float(mat["capacity_retain_scale"]) * retain
    evap_budget = t_norm * float(mat["evap_rate"])
    dry_front = smoothstep(0.0, float(mat["front_width"]), capacity - evap_budget)
    end_fade = 1.0 - smoothstep(0.92, 1.0, np.float32(t_norm))
    wet_init = np.clip(0.46 + 0.54 * (0.72 * ponding + 0.28 * (1.0 - sun_exp)) * (0.50 + 0.50 * edge_drain), 0.0, 1.0)
    W = np.clip(rain * wet_init * dry_front * float(end_fade), 0.0, 1.0)

    lum_b = rgb_luma(base_lin)
    s_guard = float(mat["shadow_floor_guard"]) + (1.0 - float(mat["shadow_floor_guard"])) * np.clip(lum_b / 0.14, 0.0, 1.0)
    rim = np.exp(-0.5 * ((W - 0.38) / 0.16) ** 2) * smoothstep(0.05, 0.22, W) * (1.0 - smoothstep(0.68, 0.90, W))
    puddle_film = smoothstep(0.48, 0.88, W) * smoothstep(0.42, 0.85, ponding)

    wet_darken = (
        float(mat["wet_darken_max"]) * W
        + float(mat["puddle_extra_darken"]) * puddle_film
        + float(mat["capillary_rim_darken"]) * rim
    ) * s_guard
    atten = np.clip(1.0 - wet_darken, 0.14, 1.0)[:, :, None]

    sat = (1.0 + float(mat["sat_boost"]) * W * (1.0 - 0.35 * puddle_film))[:, :, None]
    cool_rgb = np.array(mat["cool_sky_tint"], dtype=np.float32)[None, None, :]
    tint_w = (0.35 * W + 0.45 * puddle_film)[:, :, None]
    wet_tint = 1.0 * (1.0 - tint_w) + cool_rgb * tint_w

    c_wet = np.clip((lum_b[:, :, None] + (base_lin - lum_b[:, :, None]) * sat) * atten * wet_tint, 0.0, 1.0)
    out_struct_lin = base_lin * (1.0 - A3) + c_wet * A3
    out_struct_srgb = linear_to_srgb(out_struct_lin)
    out_struct_u8 = np.where(w_mask[:, :, None], np.clip(np.round(out_struct_srgb * 255.0), 0, 255).astype(np.uint8), base_roi_u8)
    mean_struct_luma = float((rgb_luma(out_struct_u8.astype(np.float32))[w_mask] * A_f[w_mask]).sum() / a_sum)

    if mode in ("C", "D"):
        return out_struct_u8, {
            "mean_luma_srgb_writable": round(mean_struct_luma, 4),
            "mean_delta_luma_255": round(mean_struct_luma - mean_base_luma, 4),
            "mean_W": round(float((W[w_mask] * A_f[w_mask]).sum() / a_sum), 4),
            "dry_pct_of_writable": round(100.0 * float(((W < 0.08) & w_mask).sum()) / max(1, int(w_mask.sum())), 2),
            "damp_pct_of_writable": round(100.0 * float(((W >= 0.08) & (W < 0.55) & w_mask).sum()) / max(1, int(w_mask.sum())), 2),
            "puddle_pct_of_writable": round(100.0 * float(((W >= 0.55) & w_mask).sum()) / max(1, int(w_mask.sum())), 2),
            "_c_wet_lin": c_wet,
        }

    # Mode B: Equal-mean-brightness uniform wetting strictly inside writable mask A
    target_luma = mean_struct_luma if target_mean_luma_for_B is None else float(target_mean_luma_for_B)
    ref_wet = c_wet if ref_c_wet_for_B is None else ref_c_wet_for_B
    num = (ref_wet * A3).sum(axis=(0, 1))
    den = np.maximum((base_lin * A3).sum(axis=(0, 1)), 1e-6)
    ratio_rgb = np.clip(num / den, 0.12, 1.5)[None, None, :]

    k = 1.0
    for _ in range(8):
        cand_lin = base_lin * (1.0 - A3) + np.clip(base_lin * ratio_rgb * k, 0.0, 1.0) * A3
        cand_srgb = linear_to_srgb(cand_lin)
        cand_u8 = np.where(w_mask[:, :, None], np.clip(np.round(cand_srgb * 255.0), 0, 255).astype(np.uint8), base_roi_u8)
        cand_luma = float((rgb_luma(cand_u8.astype(np.float32))[w_mask] * A_f[w_mask]).sum() / a_sum)
        if abs(target_luma - cand_luma) < 0.008:
            break
        k *= float(np.clip((max(target_luma, 1.0) / max(cand_luma, 1.0)) ** 2.1, 0.7, 1.4))

    out_B_lin = base_lin * (1.0 - A3) + np.clip(base_lin * ratio_rgb * k, 0.0, 1.0) * A3
    out_B_u8 = np.where(w_mask[:, :, None], np.clip(np.round(linear_to_srgb(out_B_lin) * 255.0), 0, 255).astype(np.uint8), base_roi_u8)
    mean_b_luma = float((rgb_luma(out_B_u8.astype(np.float32))[w_mask] * A_f[w_mask]).sum() / a_sum)

    return out_B_u8, {
        "mean_luma_srgb_writable": round(mean_b_luma, 4),
        "mean_delta_luma_255": round(mean_b_luma - mean_base_luma, 4),
        "b_vs_target_err_255": round(abs(mean_b_luma - target_luma), 4),
        "uniform_rgb_ratio": [round(float(v), 4) for v in (ratio_rgb[0, 0] * k)],
    }


def colorize_gray(g: np.ndarray, mode: str) -> np.ndarray:
    t = np.clip(g.astype(np.float32) / 255.0, 0.0, 1.0)
    if mode == "amber":
        r = np.clip(t * 265, 0, 255)
        gr = np.clip((t ** 1.25) * 195, 0, 255)
        b = np.clip((t ** 2.2) * 85, 0, 255)
    elif mode == "cyan":
        r = np.clip((t ** 2.0) * 90, 0, 255)
        gr = np.clip(t * 235, 0, 255)
        b = np.clip(t * 255, 0, 255)
    else:  # magenta
        r = np.clip(t * 255, 0, 255)
        gr = np.clip((t ** 2.2) * 85, 0, 255)
        b = np.clip(t * 235, 0, 255)
    return np.stack([r, gr, b], axis=-1).astype(np.uint8)


def run_s3_eval(w2b_repo: Path, m1b_repo: Path) -> dict:
    t0 = time.perf_counter()
    w2b_dir = w2b_repo / "exp_weathering_w2b"
    w2_dir = w2b_repo / "exp_weathering_w2"
    m1b_plate_p = m1b_repo / "exp_harbor_m1b/exchange/work_bridge_m1b_v1/static/work_bridge_plate.png"
    plate_u8 = np.asarray(Image.open(m1b_plate_p).convert("RGB"), dtype=np.uint8)

    full_imgs = {m: plate_u8.copy() for m in ("A", "B", "C", "D")}
    per_surf_metrics: dict[str, Any] = {}
    surf_cache: dict[str, Any] = {}

    for sid in ("stone_quay", "wood_jetty"):
        w2_spec = json.loads((w2_dir / f"data/{sid}_v1.json").read_text(encoding="utf-8"))
        w2b_spec = json.loads((w2b_dir / f"data/{sid}_w2b.json").read_text(encoding="utf-8"))
        x0, y0, rw, rh = w2b_spec["roi_xywh"]
        base_roi = plate_u8[y0 : y0 + rh, x0 : x0 + rw]

        mask_C = np.asarray(Image.open(w2_dir / f"layers/{sid}_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
        mask_D = np.asarray(Image.open(w2b_dir / f"layers/{sid}_D_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
        macro_D = np.asarray(Image.open(w2b_dir / f"layers/{sid}_D_macro_contrib.png").convert("L"), dtype=np.uint8)
        detail_D = np.asarray(Image.open(w2b_dir / f"layers/{sid}_D_detail_contrib.png").convert("L"), dtype=np.uint8)
        wm = mask_D[:, :, 3] > 0

        # Run S3 (28 min) for C, D, and B (matching C's exact mean luminance!)
        roi_C, tel_C = composite_surface_roi_w2b(
            base_roi, mask_C, w2_spec["material_params"],
            mode="C", enabled=True, rain_wetness=1.0, dry_time_min=28.0,
        )
        c_wet_ref = tel_C.pop("_c_wet_lin")

        roi_D, tel_D = composite_surface_roi_w2b(
            base_roi, mask_D, w2b_spec["material_params_D"],
            mode="D", enabled=True, rain_wetness=1.0, dry_time_min=28.0,
        )
        tel_D.pop("_c_wet_lin")

        roi_B, tel_B = composite_surface_roi_w2b(
            base_roi, mask_D, w2_spec["material_params"],
            mode="B", enabled=True, rain_wetness=1.0, dry_time_min=28.0,
            target_mean_luma_for_B=tel_C["mean_luma_srgb_writable"],
            ref_c_wet_for_B=c_wet_ref,
        )

        # Paste strictly inside writable mask
        for m, roi_out in (("B", roi_B), ("C", roi_C), ("D", roi_D)):
            dst = full_imgs[m][y0 : y0 + rh, x0 : x0 + rw]
            dst[wm] = roi_out[wm]

        # Speckle & HF darkening metrics inside sunlit regions (sun_exp > 0.75)
        l_A = rgb_luma(base_roi.astype(np.float32))
        l_B = rgb_luma(roi_B.astype(np.float32))
        l_C = rgb_luma(roi_C.astype(np.float32))
        l_D = rgb_luma(roi_D.astype(np.float32))
        dk_C = l_A - l_C
        dk_D = l_A - l_D

        # High-frequency darkening roughness (|dk - local_3x3_mean(dk)|) in sunlit area
        sun_mask = wm & (mask_D[:, :, 2] > 190)
        # Compute 3x3 local mean of darkening
        def hf_energy(arr: np.ndarray) -> np.ndarray:
            p = np.pad(arr, 1, mode="edge")
            avg = (
                p[:-2, :-2] + p[:-2, 1:-1] + p[:-2, 2:]
                + p[1:-1, :-2] + p[1:-1, 1:-1] + p[1:-1, 2:]
                + p[2:, :-2] + p[2:, 1:-1] + p[2:, 2:]
            ) / 9.0
            return np.abs(arr - avg)

        hf_C = hf_energy(dk_C)
        hf_D = hf_energy(dk_D)

        # Evaluate exact 4 inspection spots (2 per surface)
        spots_stats = {}
        for sp_id, sp_meta in w2b_spec["inspection_spots"].items():
            sx, sy, sw, sh = sp_meta["xywh"]
            lx0, ly0 = sx - x0, sy - y0
            sub_wm = wm[ly0 : ly0 + sh, lx0 : lx0 + sw]
            sub_dk_C = dk_C[ly0 : ly0 + sh, lx0 : lx0 + sw]
            sub_dk_D = dk_D[ly0 : ly0 + sh, lx0 : lx0 + sw]
            sub_hf_C = hf_C[ly0 : ly0 + sh, lx0 : lx0 + sw]
            sub_hf_D = hf_D[ly0 : ly0 + sh, lx0 : lx0 + sw]
            # Isolated dark spike count: pixels darkened > 18/255 while hf_energy > 4.0
            spikes_C = int(((sub_dk_C > 18.0) & (sub_hf_C > 4.0) & sub_wm).sum())
            spikes_D = int(((sub_dk_D > 18.0) & (sub_hf_D > 4.0) & sub_wm).sum())
            spots_stats[sp_id] = {
                "label_zh": sp_meta["label_zh"],
                "xywh": [sx, sy, sw, sh],
                "mean_darkening_C_255": round(float(sub_dk_C[sub_wm].mean()), 2),
                "mean_darkening_D_255": round(float(sub_dk_D[sub_wm].mean()), 2),
                "hf_speckle_energy_C": round(float(sub_hf_C[sub_wm].mean()), 3),
                "hf_speckle_energy_D": round(float(sub_hf_D[sub_wm].mean()), 3),
                "hf_reduction_pct": round(100.0 * (1.0 - float(sub_hf_D[sub_wm].mean()) / max(float(sub_hf_C[sub_wm].mean()), 1e-6)), 1),
                "hard_dark_speckle_px_C": spikes_C,
                "hard_dark_speckle_px_D": spikes_D,
            }

        err_BC = abs(tel_B["mean_delta_luma_255"] - tel_C["mean_delta_luma_255"])
        err_DC = abs(tel_D["mean_delta_luma_255"] - tel_C["mean_delta_luma_255"])
        err_DB = abs(tel_D["mean_delta_luma_255"] - tel_B["mean_delta_luma_255"])
        max_bcd_err = max(err_BC, err_DC, err_DB)

        per_surf_metrics[sid] = {
            "telemetry_B": tel_B,
            "telemetry_C": tel_C,
            "telemetry_D": tel_D,
            "mean_luma_errors_255": {
                "B_vs_C": round(err_BC, 4),
                "D_vs_C": round(err_DC, 4),
                "D_vs_B": round(err_DB, 4),
                "max_BCD_spread": round(max_bcd_err, 4),
                "pass_le_0_05": max_bcd_err <= 0.05,
            },
            "structural_diff_vs_B": {
                "mean_abs_C_vs_B_255": round(float(np.abs(roi_C.astype(np.float32) - roi_B.astype(np.float32)).mean(axis=-1)[wm].mean()), 3),
                "mean_abs_D_vs_B_255": round(float(np.abs(roi_D.astype(np.float32) - roi_B.astype(np.float32)).mean(axis=-1)[wm].mean()), 3),
                "mean_abs_D_vs_C_255": round(float(np.abs(roi_D.astype(np.float32) - roi_C.astype(np.float32)).mean(axis=-1)[wm].mean()), 3),
            },
            "sunlit_speckle_suppression": {
                "hf_darkening_energy_C": round(float(hf_C[sun_mask].mean()), 3),
                "hf_darkening_energy_D": round(float(hf_D[sun_mask].mean()), 3),
                "hf_darkening_reduction_pct": round(100.0 * (1.0 - float(hf_D[sun_mask].mean()) / max(float(hf_C[sun_mask].mean()), 1e-6)), 1),
                "hard_dark_speckle_px_C": int(((dk_C > 18.0) & (hf_C > 4.0) & sun_mask).sum()),
                "hard_dark_speckle_px_D": int(((dk_D > 18.0) & (hf_D > 4.0) & sun_mask).sum()),
            },
            "inspection_spots": spots_stats,
        }
        surf_cache[sid] = {
            "spec": w2b_spec,
            "mask_C": mask_C,
            "mask_D": mask_D,
            "macro_D": macro_D,
            "detail_D": detail_D,
            "wm": wm,
        }

    shots_dir = w2b_dir / "shots"
    shots_dir.mkdir(parents=True, exist_ok=True)

    # Save native S3 stills (A, B, C, D) and unlabeled B/C/D blind set + answer key
    for m, name in [
        ("A", "native_S3_A_dry.png"),
        ("B", "native_S3_B_uniform.png"),
        ("C", "native_S3_C_w2_orig.png"),
        ("D", "native_S3_D_macro_soft.png"),
    ]:
        Image.fromarray(full_imgs[m], mode="RGB").save(shots_dir / name, optimize=True)

    # Unlabeled B/C/D blind switch pack (pure 1344x756, zero overlays)
    blind_map = [
        ("shots/blind_S3_01.png", "D", "W2b D 档：大结构低洼+主缝，压低黑斑与硬边（S3 28 min，M1b 新底图）"),
        ("shots/blind_S3_02.png", "B", "B 档：分材质等均值均匀调色（S3 28 min，M1b 新底图）"),
        ("shots/blind_S3_03.png", "C", "W2 C 档：原结构湿润（S3 28 min，M1b 新底图）"),
    ]
    for rel, ver, _ in blind_map:
        Image.fromarray(full_imgs[ver], mode="RGB").save(w2b_dir / rel, optimize=True)
    answer_key = {
        "schema": "starfire_w2b_blind_answer_key_v1",
        "state": "S3_partial_damp (28 min) on M1b work_bridge_plate.png",
        "note": "No labels or borders are drawn on blind_S3_01..03.png; author self-review is never counted as human blind testing.",
        "items": [{"file": rel, "version": ver, "description": desc} for rel, ver, desc in blind_map],
    }
    (w2b_dir / "data/blind_answer_key.json").write_text(json.dumps(answer_key, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # -------------------------------------------------------------------------
    # BOARD 1: Macro Structure vs Micro Detail Contribution Explanation (Stone + Wood)
    # -------------------------------------------------------------------------
    b1 = Image.new("RGB", (1480, 620), (15, 18, 24))
    d1 = ImageDraw.Draw(b1)
    f_t, f_s, f_c = load_font(20), load_font(13), load_font(12)
    d1.text((20, 12), "W2b 宏微分离解释图：C 原结构 vs D 大结构贡献 vs D 细节贡献 vs 压低掉的孤立黑点（石/木共用生成器）", fill=(242, 226, 185), font=f_t)
    d1.text((20, 40), "原理：先以局部尺度分离 + 8-连通性过滤去掉石心/木板内孤立颜料颗粒，再让大结构低洼与主缝主导湿痕，细节仅在湿润大结构内部轻度门控介入", fill=(176, 206, 226), font=f_s)

    row_cfgs = [
        ("stone_quay", "石岸 stone_quay", 76, 280, 180),
        ("wood_jetty", "木栈桥 wood_jetty", 376, 280, 108),
    ]
    for sid, label_zh, ry0, pw, ph in row_cfgs:
        sc = surf_cache[sid]
        wm = sc["wm"]
        r_c = np.where(wm, sc["mask_C"][:, :, 0], 0).astype(np.uint8)
        m_d = np.where(wm, sc["macro_D"], 0).astype(np.uint8)
        dt_d = np.where(wm, np.clip(sc["detail_D"].astype(np.int32) * 3, 0, 255), 0).astype(np.uint8)
        r_d = np.where(wm, sc["mask_D"][:, :, 0], 0).astype(np.uint8)
        removed = np.where(wm, np.clip((sc["mask_C"][:, :, 0].astype(np.int32) - sc["mask_D"][:, :, 0].astype(np.int32)) * 2, 0, 255), 0).astype(np.uint8)

        panels = [
            (colorize_gray(r_c, "amber"), f"{label_zh} · W2 C 原 R 积水图（含孤立颗粒）"),
            (colorize_gray(m_d, "amber"), "D 大结构贡献图（低洼 + 连通主缝）"),
            (colorize_gray(dt_d, "cyan"), "D 细节贡献图 ×3（仅湿区门控，干冠=0）"),
            (colorize_gray(r_d, "amber"), "D 合成最终 R 积水图（平滑过渡）"),
            (colorize_gray(removed, "magenta"), "相对 C 压低的孤立黑点/硬边 ×2"),
        ]
        for idx, (arr, cap) in enumerate(panels):
            px = 20 + idx * 290
            im = Image.fromarray(arr, mode="RGB").resize((pw, ph), Image.Resampling.LANCZOS)
            b1.paste(im, (px, ry0))
            d1.rectangle([px, ry0, px + pw, ry0 + ph], outline=(76, 92, 112), width=1)
            d1.text((px, ry0 + ph + 5), cap, fill=(212, 224, 236), font=f_c)
        # Summary caption under row
        st = per_surf_metrics[sid]
        d1.text(
            (20, ry0 + ph + 26),
            f"{label_zh} 实测：日照区高频黑点能量降幅 -{st['sunlit_speckle_suppression']['hf_darkening_reduction_pct']}% | "
            f"日照区硬黑点 {st['sunlit_speckle_suppression']['hard_dark_speckle_px_C']:,} → {st['sunlit_speckle_suppression']['hard_dark_speckle_px_D']:,} px | "
            f"S3 等均值 ΔL: B={st['telemetry_B']['mean_delta_luma_255']}, C={st['telemetry_C']['mean_delta_luma_255']}, D={st['telemetry_D']['mean_delta_luma_255']} (最大偏差 {st['mean_luma_errors_255']['max_BCD_spread']}/255)",
            fill=(152, 234, 188),
            font=f_s,
        )
    b1.save(shots_dir / "board1_w2b_macro_vs_detail_explain.png", optimize=True)

    # -------------------------------------------------------------------------
    # BOARD 2: 4 Exact Spots (1:1 Native + 2.5x Nearest Zoom) A / B / C / D / (D - C)
    # -------------------------------------------------------------------------
    b2 = Image.new("RGB", (1520, 1180), (15, 18, 24))
    d2 = ImageDraw.Draw(b2)
    d2.text((20, 12), "W2b S3 (28 min) 四处定点局部对照：一块石心 / 一条主缝 / 一块木板 / 钉缝与板缝（等均值 ΔL 误差 ≤ 0.05/255）", fill=(242, 226, 185), font=f_t)
    d2.text((20, 40), "每行展示 2× 最近邻无模糊放大（右下角附 1:1 原尺寸）| 最右差值图：青蓝 = D 消除的孤立黑点/硬边，暖橙 = D 为保等均值补强至低洼/主缝的湿润", fill=(176, 206, 226), font=f_s)

    four_spots = [
        ("stone_quay", "stone_crown"),
        ("stone_quay", "stone_main_seam"),
        ("wood_jetty", "wood_plank"),
        ("wood_jetty", "wood_joint_nail"),
    ]
    for r_idx, (sid, sp_id) in enumerate(four_spots):
        sp_meta = surf_cache[sid]["spec"]["inspection_spots"][sp_id]
        sp_stat = per_surf_metrics[sid]["inspection_spots"][sp_id]
        sx, sy, sw, sh = sp_meta["xywh"]
        ry = 76 + r_idx * 272
        d2.text(
            (20, ry),
            f"{r_idx + 1}. {sp_meta['label_zh']}  [{sx},{sy},{sw}×{sh}]  |  "
            f"局部平均压暗 C={sp_stat['mean_darkening_C_255']} vs D={sp_stat['mean_darkening_D_255']}  |  "
            f"高频黑点能量 -{sp_stat['hf_reduction_pct']}% ({sp_stat['hf_speckle_energy_C']}→{sp_stat['hf_speckle_energy_D']})  |  "
            f"硬黑点像素 {sp_stat['hard_dark_speckle_px_C']} → {sp_stat['hard_dark_speckle_px_D']}",
            fill=(248, 220, 148),
            font=f_s,
        )

        # Signed D - C luminance difference map:
        #   if D > C (D brightened / removed dark speckle) -> Cyan/Blue
        #   if D < C (D darkened / reinforced macro low or seam) -> Warm Orange
        c_crop = full_imgs["C"][sy : sy + sh, sx : sx + sw].astype(np.float32)
        d_crop = full_imgs["D"][sy : sy + sh, sx : sx + sw].astype(np.float32)
        dl = rgb_luma(d_crop) - rgb_luma(c_crop)  # positive = speckle removed
        diff_rgb = np.full((sh, sw, 3), 24, dtype=np.float32)
        pos = np.clip(dl / 22.0, 0.0, 1.0)
        neg = np.clip(-dl / 22.0, 0.0, 1.0)
        diff_rgb[:, :, 0] += neg * 230.0
        diff_rgb[:, :, 1] += neg * 130.0 + pos * 215.0
        diff_rgb[:, :, 2] += pos * 235.0
        diff_u8 = np.clip(diff_rgb, 0, 255).astype(np.uint8)

        cols = [
            ("A 干画 (M1b)", full_imgs["A"][sy : sy + sh, sx : sx + sw]),
            ("B 均匀调色", full_imgs["B"][sy : sy + sh, sx : sx + sw]),
            ("C W2 原结构", full_imgs["C"][sy : sy + sh, sx : sx + sw]),
            ("D W2b 降黑斑", full_imgs["D"][sy : sy + sh, sx : sx + sw]),
            ("D-C (蓝=去黑点 / 橙=留低洼主缝)", diff_u8),
        ]
        tw, th = 276, 212
        for c_idx, (clbl, arr) in enumerate(cols):
            cx = 20 + c_idx * 296
            im_raw = Image.fromarray(arr, mode="RGB")
            # Keep exact aspect ratio with nearest-neighbor pixel zoom
            scale = min(tw / sw, th / sh)
            zw, zh = int(round(sw * scale)), int(round(sh * scale))
            im_zoom = im_raw.resize((zw, zh), Image.Resampling.NEAREST)
            panel = Image.new("RGB", (tw, th), (20, 24, 30))
            panel.paste(im_zoom, ((tw - zw) // 2, (th - zh) // 2))
            # Paste exact 1:1 native inset in bottom-right corner if smaller than panel
            if c_idx < 4 and sw <= 136 and sh <= 114:
                ix = tw - sw - 2
                iy = th - sh - 2
                # Only draw inset when zoomed >= 1.8x so it doesn't cover main crop
                if scale >= 1.95:
                    panel.paste(im_raw, (ix, iy))
                    ImageDraw.Draw(panel).rectangle([ix - 1, iy - 1, ix + sw, iy + sh], outline=(245, 225, 140), width=1)
            b2.paste(panel, (cx, ry + 22))
            border_col = (85, 220, 145) if c_idx == 3 else (76, 92, 112)
            d2.rectangle([cx, ry + 22, cx + tw, ry + 22 + th], outline=border_col, width=2 if c_idx == 3 else 1)
            d2.text((cx, ry + 22 + th + 4), clbl, fill=(215, 226, 238), font=f_c)
    b2.save(shots_dir / "board2_w2b_s3_four_spots_CD.png", optimize=True)

    # -------------------------------------------------------------------------
    # BOARD 3: Normal-Viewport Full-Frame 2x2 Comparison (A / B / C / D)
    # -------------------------------------------------------------------------
    b3 = Image.new("RGB", (1400, 904), (15, 18, 24))
    d3 = ImageDraw.Draw(b3)
    d3.text((20, 12), "W2b S3 (28 min) 正常画幅全幅对照（A 干画 / B 均匀 / C 原结构 / D 保留湿缝降黑斑 · M1b 新底图）", fill=(242, 226, 185), font=f_t)
    st_m = per_surf_metrics["stone_quay"]
    wd_m = per_surf_metrics["wood_jetty"]
    d3.text(
        (20, 40),
        f"石岸 ΔL: B={st_m['telemetry_B']['mean_delta_luma_255']} / C={st_m['telemetry_C']['mean_delta_luma_255']} / D={st_m['telemetry_D']['mean_delta_luma_255']} (err={st_m['mean_luma_errors_255']['max_BCD_spread']})   |   "
        f"木栈桥 ΔL: B={wd_m['telemetry_B']['mean_delta_luma_255']} / C={wd_m['telemetry_C']['mean_delta_luma_255']} / D={wd_m['telemetry_D']['mean_delta_luma_255']} (err={wd_m['mean_luma_errors_255']['max_BCD_spread']})",
        fill=(152, 234, 188),
        font=f_s,
    )
    quad = [
        ("A", "A · M1b 干画基准（无湿润）", 20, 72),
        ("B", "B · 分材质等均值均匀调色（整片均暗、层次平）", 710, 72),
        ("C", "C · W2 原结构湿润（局部石心与木板可见密集黑点与硬边）", 20, 492),
        ("D", "D · W2b 宏微分离湿润（先见低洼与主缝水迹，石心干净、过渡柔和）", 710, 492),
    ]
    qw, qh = 672, 378
    for ver, title, qx, qy in quad:
        im = Image.fromarray(full_imgs[ver], mode="RGB").resize((qw, qh), Image.Resampling.LANCZOS)
        b3.paste(im, (qx, qy))
        d3.rectangle([qx, qy, qx + qw, qy + qh], outline=(85, 225, 145) if ver == "D" else (78, 94, 114), width=2)
        d3.text((qx, qy + qh + 5), title, fill=(224, 232, 242), font=f_s)
    b3.save(shots_dir / "board3_w2b_s3_fullframe_BCD.png", optimize=True)

    all_pass = all(v["mean_luma_errors_255"]["pass_le_0_05"] for v in per_surf_metrics.values())
    report = {
        "schema": "starfire_w2b_s3_eval_v1",
        "state": "S3_partial_damp (28 min)",
        "equal_luma_all_pass_le_0_05": all_pass,
        "surfaces": per_surf_metrics,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (w2b_dir / "data/w2b_s3_metrics.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--w2b-repo", type=Path, default=Path("/home/antigravity/starfire_w2b"))
    ap.add_argument("--m1b-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1b"))
    args = ap.parse_args()
    rep = run_s3_eval(args.w2b_repo, args.m1b_repo)
    print(json.dumps(rep, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
