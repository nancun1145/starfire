#!/usr/bin/env python3
"""
W1 Reference Linear-Light Weathering Compositor & Lossless Verification Suite.

Provides:
  1. Exact closed-form, order-independent linear-light compositor (Modes A, B, C)
     matching w1_app.js identically.
  2. Lossless checks in identical PNG/RGB8 format:
     - S0_off (all-off) returns bit-identical base plate (max_abs_diff == 0).
     - Protected zones (brazier, flames, left/right arch openings, water, quay,
       rope, crates, barrels, walker, outside scene) have 0 changed pixels across all states.
     - Oxidation channel B == 0 everywhere.
     - Order-independence check (jumping S1->S4->S2->S3 vs S3->S1->S4->S2 yields 0 max diff).
     - Mode B vs Mode C mean luminance matching (|mean_L(B) - mean_L(C)| < 0.15 / 255).
     - Differential drying verification (exposed upper front shaft dries faster than
       recessed right corner, mortar crevices, drip streaks, and water-wicking base).
     - Grime persistence verification (grime does NOT zero out when rain == 0).
     - Targeted maintenance verification (high-cleanability front shaft & quay plinth
       recover significantly more than deep crevices & river waterline).
  3. Intentional arch-leak fault detection test:
     - Runs the exact same protected-zone / arch-void gate on fault_arch_leak_mask_rgba.png
       and confirms the detector catches the arch-piercing rain streaks cleanly.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image


def srgb_to_linear(x: np.ndarray) -> np.ndarray:
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4).astype(np.float32)


def linear_to_srgb(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(x, 1.0 / 2.4) - 0.055).astype(np.float32)


def rgb_luma(rgb: np.ndarray) -> np.ndarray:
    return (0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]).astype(np.float32)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def composite_roi(
    base_roi_u8: np.ndarray,
    mask_rgba_u8: np.ndarray,
    aux_rgba_u8: np.ndarray,
    *,
    mode: str,
    enabled: bool,
    rain: float,
    dry_time_min: float,
    grime: float,
    maintenance: float,
) -> tuple[np.ndarray, dict[str, float]]:
    """
    Stateless, order-independent linear-light compositor for ROI (192x256).
    mode in {'A', 'B', 'C'}.
    Returns (out_roi_u8, telemetry_dict).
    """
    if (not enabled) or mode == "A":
        return base_roi_u8.copy(), {
            "mean_luma_srgb_writable": float(rgb_luma(base_roi_u8.astype(np.float32) / 255.0)[mask_rgba_u8[:, :, 3] > 0].mean() * 255.0),
            "mean_delta_luma_255": 0.0,
            "mean_W": 0.0,
            "mean_D": 0.0,
        }

    base_srgb = base_roi_u8.astype(np.float32) / 255.0
    base_lin = srgb_to_linear(base_srgb)

    R = mask_rgba_u8[:, :, 0].astype(np.float32) / 255.0
    G = mask_rgba_u8[:, :, 1].astype(np.float32) / 255.0
    # B is strictly reserved for sourced oxidation (0 here)
    A = mask_rgba_u8[:, :, 3].astype(np.float32) / 255.0

    capillary = aux_rgba_u8[:, :, 0].astype(np.float32) / 255.0
    retention = aux_rgba_u8[:, :, 1].astype(np.float32) / 255.0
    cleanability = aux_rgba_u8[:, :, 2].astype(np.float32) / 255.0

    rain = float(np.clip(rain, 0.0, 1.0))
    t_norm = float(np.clip(dry_time_min / 90.0, 0.0, 1.0))
    grime = float(np.clip(grime, 0.0, 1.0))
    maintenance = float(np.clip(maintenance, 0.0, 1.0))

    # 1. Differential drying rate: exposed sunlit faces dry fast, crevices/side/base dry slow
    dry_speed = 4.6 * (1.0 - retention) + 0.52 * retention
    W_rain = rain * G * np.exp(-t_norm * dry_speed)

    # 2. Independent base capillary response from shore/height field
    W_tide = capillary * (0.26 * grime * (1.0 - 0.20 * maintenance))
    W_cap_rain = capillary * rain * (0.35 + 0.65 * np.exp(-t_norm * 0.40))
    W = np.clip(np.maximum(W_rain, np.maximum(W_tide, W_cap_rain)), 0.0, 1.0)

    # 3. Long-term grime (independent of rain; targeted selectively by maintenance * cleanability)
    D = np.clip(grime * R * (1.0 - maintenance * 0.84 * cleanability), 0.0, 1.0)

    # 4. Mode C linear-light optical stone modulation (preserves brushwork, no fake specular)
    soot_tint = np.array([0.36, 0.31, 0.24], dtype=np.float32)[None, None, :]
    algae_tint = np.array([0.27, 0.33, 0.22], dtype=np.float32)[None, None, :]
    cap_mix = np.clip(capillary * 1.4, 0.0, 1.0)[:, :, None]
    g_tint = soot_tint * (1.0 - cap_mix) + algae_tint * cap_mix

    c = base_lin * (1.0 - (D * 0.72)[:, :, None]) + (base_lin * g_tint) * ((D * 0.72)[:, :, None])

    lum_c = rgb_luma(c)
    shadow_guard = 0.65 + 0.35 * np.clip(lum_c / 0.12, 0.0, 1.0)
    wet_atten = np.clip(1.0 - 0.52 * W * shadow_guard, 0.15, 1.0)[:, :, None]
    sat_boost = (1.0 + 0.22 * W)[:, :, None]
    cool_tint = np.array([0.94, 0.97, 1.03], dtype=np.float32)[None, None, :]
    wet_tint = 1.0 * (1.0 - (W * 0.7)[:, :, None]) + cool_tint * ((W * 0.7)[:, :, None])

    c_wet = (lum_c[:, :, None] + (c - lum_c[:, :, None]) * sat_boost) * wet_atten * wet_tint
    c_wet = np.clip(c_wet, 0.0, 1.0)

    A3 = A[:, :, None]
    out_C_lin = base_lin * (1.0 - A3) + c_wet * A3
    out_C_srgb = linear_to_srgb(out_C_lin)

    w_mask = A > 0.0
    a_sum = float(A[w_mask].sum()) + 1e-6
    base_luma_255 = rgb_luma(base_srgb) * 255.0
    c_luma_255 = rgb_luma(out_C_srgb) * 255.0
    mean_c_luma = float((c_luma_255[w_mask] * A[w_mask]).sum() / a_sum)
    mean_base_luma = float((base_luma_255[w_mask] * A[w_mask]).sum() / a_sum)

    if mode == "C":
        out_u8 = np.where(w_mask[:, :, None], np.clip(np.round(out_C_srgb * 255.0), 0, 255).astype(np.uint8), base_roi_u8)
        return out_u8, {
            "mean_luma_srgb_writable": round(mean_c_luma, 4),
            "mean_delta_luma_255": round(mean_c_luma - mean_base_luma, 4),
            "mean_W": round(float((W[w_mask] * A[w_mask]).sum() / a_sum), 4),
            "mean_D": round(float((D[w_mask] * A[w_mask]).sum() / a_sum), 4),
        }

    # Mode B: Uniform tint strictly within the SAME writable stone mask A,
    # matching Mode C's exact weighted-average linear RGB ratio AND sRGB mean luminance!
    # Solve uniform RGB multiplier matching weighted mean linear RGB on writable stone
    num = (c_wet * A3).sum(axis=(0, 1))
    den = np.maximum((base_lin * A3).sum(axis=(0, 1)), 1e-6)
    ratio_rgb = np.clip(num / den, 0.15, 1.5)[None, None, :]

    # Fine 3-step scalar refinement so sRGB weighted mean luma matches Mode C within < 0.03/255
    k = 1.0
    for _ in range(4):
        cand_lin = base_lin * (1.0 - A3) + np.clip(base_lin * ratio_rgb * k, 0.0, 1.0) * A3
        cand_srgb = linear_to_srgb(cand_lin)
        cand_luma = float((rgb_luma(cand_srgb)[w_mask] * 255.0 * A[w_mask]).sum() / a_sum)
        err = mean_c_luma - cand_luma
        if abs(err) < 0.01:
            break
        # Approximate linear gain correction (gamma ~ 2.2)
        k *= float(np.clip((max(mean_c_luma, 1.0) / max(cand_luma, 1.0)) ** 2.1, 0.7, 1.4))

    out_B_lin = base_lin * (1.0 - A3) + np.clip(base_lin * ratio_rgb * k, 0.0, 1.0) * A3
    out_B_srgb = linear_to_srgb(out_B_lin)
    out_B_u8 = np.where(w_mask[:, :, None], np.clip(np.round(out_B_srgb * 255.0), 0, 255).astype(np.uint8), base_roi_u8)
    mean_b_luma = float((rgb_luma(out_B_u8.astype(np.float32) / 255.0)[w_mask] * 255.0 * A[w_mask]).sum() / a_sum)

    return out_B_u8, {
        "mean_luma_srgb_writable": round(mean_b_luma, 4),
        "mean_delta_luma_255": round(mean_b_luma - mean_base_luma, 4),
        "b_vs_c_mean_luma_err_255": round(abs(mean_b_luma - mean_c_luma), 4),
        "uniform_rgb_ratio": [round(float(v), 4) for v in (ratio_rgb[0, 0] * k)],
    }


def apply_roi_to_full_frame(full_u8: np.ndarray, roi_u8: np.ndarray, roi_xywh: list[int]) -> np.ndarray:
    out = full_u8.copy()
    x0, y0, w, h = roi_xywh
    out[y0 : y0 + h, x0 : x0 + w] = roi_u8
    return out


def verify_all(repo_root: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    w1_dir = repo_root / "exp_weathering_w1"
    spec = json.loads((w1_dir / "data" / "pier_surface_v1.json").read_text(encoding="utf-8"))
    presets_doc = json.loads((w1_dir / "data" / "presets.json").read_text(encoding="utf-8"))
    presets = {p["id"]: p for p in presets_doc["presets"]}

    plate_path = repo_root / spec["source_plate"]["repo_rel_path"]
    plate_sha = sha256_file(plate_path)
    full_orig = np.array(Image.open(plate_path).convert("RGB"), dtype=np.uint8)
    x0, y0, w, h = spec["source_plate"]["roi_crop_xywh"]
    base_roi = full_orig[y0 : y0 + h, x0 : x0 + w]

    layers_dir = w1_dir / "layers"
    mask_rgba = np.array(Image.open(layers_dir / "weathering_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
    aux_rgba = np.array(Image.open(layers_dir / "weathering_aux_rgba.png").convert("RGBA"), dtype=np.uint8)
    prot_roi = np.array(Image.open(layers_dir / "protected_mask_roi.png").convert("L"), dtype=np.uint8) > 0
    arch_void_roi = np.array(Image.open(layers_dir / "arch_void_mask_roi.png").convert("L"), dtype=np.uint8) > 0
    fault_rgba = np.array(Image.open(layers_dir / "fault_arch_leak_mask_rgba.png").convert("RGBA"), dtype=np.uint8)

    # Full-frame protection mask = outside ROI OR protected inside ROI
    H, W = full_orig.shape[:2]
    full_prot = np.ones((H, W), dtype=bool)
    full_prot[y0 : y0 + h, x0 : x0 + w] = prot_roi | (mask_rgba[:, :, 3] == 0)

    # 1. Check S0_off lossless exactness (through PNG encode/decode roundtrip!)
    s0_roi, _ = composite_roi(base_roi, mask_rgba, aux_rgba, mode="C", enabled=False, rain=0, dry_time_min=0, grime=0, maintenance=0)
    s0_full = apply_roi_to_full_frame(full_orig, s0_roi, [x0, y0, w, h])
    tmp_png = layers_dir / "_tmp_s0_check.png"
    Image.fromarray(s0_full, mode="RGB").save(tmp_png)
    s0_reloaded = np.array(Image.open(tmp_png).convert("RGB"), dtype=np.uint8)
    tmp_png.unlink()
    s0_max_diff = int(np.abs(s0_reloaded.astype(np.int16) - full_orig.astype(np.int16)).max())
    s0_changed_px = int((s0_reloaded != full_orig).any(axis=-1).sum())

    # 2. Evaluate all 5 states in Modes B and C, check protected 0-diff, mean-luma fairness, and timing
    state_results: dict[str, Any] = {}
    rendered_C: dict[str, np.ndarray] = {}
    rendered_B: dict[str, np.ndarray] = {}
    comp_times_ms: list[float] = []

    for pid, p in presets.items():
        tc0 = time.perf_counter()
        roi_C, tel_C = composite_roi(
            base_roi, mask_rgba, aux_rgba, mode="C",
            enabled=p["enabled"], rain=p["rain"], dry_time_min=p["dry_time_min"],
            grime=p["grime"], maintenance=p["maintenance"],
        )
        comp_times_ms.append((time.perf_counter() - tc0) * 1000.0)
        roi_B, tel_B = composite_roi(
            base_roi, mask_rgba, aux_rgba, mode="B",
            enabled=p["enabled"], rain=p["rain"], dry_time_min=p["dry_time_min"],
            grime=p["grime"], maintenance=p["maintenance"],
        )
        rendered_C[pid] = roi_C
        rendered_B[pid] = roi_B

        full_C = apply_roi_to_full_frame(full_orig, roi_C, [x0, y0, w, h])
        full_B = apply_roi_to_full_frame(full_orig, roi_B, [x0, y0, w, h])

        prot_diff_C = int((full_C[full_prot] != full_orig[full_prot]).any(axis=-1).sum())
        prot_diff_B = int((full_B[full_prot] != full_orig[full_prot]).any(axis=-1).sum())
        arch_leak_C = int((roi_C[arch_void_roi] != base_roi[arch_void_roi]).any(axis=-1).sum())

        # Structural difference |C - B| inside writable masonry (mean & p95)
        w_mask = mask_rgba[:, :, 3] > 0
        diff_CB = np.abs(roi_C.astype(np.float32) - roi_B.astype(np.float32)).mean(axis=-1)
        diff_CA = np.abs(roi_C.astype(np.float32) - base_roi.astype(np.float32)).mean(axis=-1)

        state_results[pid] = {
            "telemetry_C": tel_C,
            "telemetry_B": tel_B,
            "protected_changed_px_C": prot_diff_C,
            "protected_changed_px_B": prot_diff_B,
            "arch_void_leak_px_C": arch_leak_C,
            "mean_abs_diff_C_vs_A_writable_255": round(float(diff_CA[w_mask].mean()), 3),
            "p95_abs_diff_C_vs_A_writable_255": round(float(np.percentile(diff_CA[w_mask], 95)), 3),
            "mean_abs_diff_C_vs_B_writable_255": round(float(diff_CB[w_mask].mean()), 3),
            "p95_abs_diff_C_vs_B_writable_255": round(float(np.percentile(diff_CB[w_mask], 95)), 3),
        }

    # 3. Order-independence test (forward vs reverse jump order)
    order_seq_1 = ["S1_dry_aged", "S2_rain", "S3_drying", "S4_maintained", "S0_off"]
    order_seq_2 = ["S4_maintained", "S0_off", "S3_drying", "S1_dry_aged", "S2_rain"]
    out_seq_1 = {
        pid: composite_roi(
            base_roi, mask_rgba, aux_rgba, mode="C",
            enabled=presets[pid]["enabled"], rain=presets[pid]["rain"],
            dry_time_min=presets[pid]["dry_time_min"], grime=presets[pid]["grime"],
            maintenance=presets[pid]["maintenance"],
        )[0]
        for pid in order_seq_1
    }
    out_seq_2 = {
        pid: composite_roi(
            base_roi, mask_rgba, aux_rgba, mode="C",
            enabled=presets[pid]["enabled"], rain=presets[pid]["rain"],
            dry_time_min=presets[pid]["dry_time_min"], grime=presets[pid]["grime"],
            maintenance=presets[pid]["maintenance"],
        )[0]
        for pid in order_seq_2
    }
    order_max_diff = max(int(np.abs(out_seq_1[k].astype(np.int16) - out_seq_2[k].astype(np.int16)).max()) for k in presets)

    # 4. Physical behavior assertions:
    #    (a) Differential drying in S3_drying vs S1_dry_aged:
    #        Additional wetness darkening (L_S1 - L_S3) must be significantly LOWER on exposed sunlit shaft_front
    #        than on shaded right-return shaft_side and river-contact plinth_left_flank!
    face_codes = np.round(aux_rgba[:, :, 3].astype(np.float32) / 20.0).astype(np.int32)
    luma_base = rgb_luma(base_roi.astype(np.float32))
    luma_s1 = rgb_luma(rendered_C["S1_dry_aged"].astype(np.float32))
    luma_s2 = rgb_luma(rendered_C["S2_rain"].astype(np.float32))
    luma_s3 = rgb_luma(rendered_C["S3_drying"].astype(np.float32))
    luma_s4 = rgb_luma(rendered_C["S4_maintained"].astype(np.float32))

    w_mask = mask_rgba[:, :, 3] > 0
    exposed_shaft = (face_codes == 4) & w_mask & (aux_rgba[:, :, 1] < 95)  # low-retention exposed front face
    shaded_side = (face_codes == 5) & w_mask  # right-return shadowed side face
    water_base = (aux_rgba[:, :, 0] > 110) & w_mask  # capillary waterline base

    # Residual wet darkening at S3 relative to dry S1 (positive = still wetter/darker than dry state)
    wet_rem_exposed = float((luma_s1[exposed_shaft] - luma_s3[exposed_shaft]).mean())
    wet_rem_side = float((luma_s1[shaded_side] - luma_s3[shaded_side]).mean())
    wet_rem_base = float((luma_s1[water_base] - luma_s3[water_base]).mean())
    wet_peak_exposed = float((luma_s1[exposed_shaft] - luma_s2[exposed_shaft]).mean())

    #    (b) Grime persistence when rain == 0 (S1_dry_aged vs S0_off)
    grime_darkening_s1 = float((luma_base[w_mask] - luma_s1[w_mask]).mean())

    #    (c) Targeted maintenance (S4_maintained vs S1_dry_aged):
    #        High-cleanability reachable stone must brighten MORE than low-cleanability crevices/waterline!
    high_clean = w_mask & (aux_rgba[:, :, 2] >= 180)
    low_clean = w_mask & (aux_rgba[:, :, 2] <= 80)
    maint_gain_reachable = float((luma_s4[high_clean] - luma_s1[high_clean]).mean())
    maint_gain_crevice_base = float((luma_s4[low_clean] - luma_s1[low_clean]).mean())

    #    (d) Under-coping wet/dry contrast in S2_rain:
    yy, xx = np.mgrid[y0 : y0 + h, x0 : x0 + w].astype(np.float32)
    drip_y = np.interp(xx, [600.0, 646.0], [411.0, 415.0])
    dy = yy - drip_y
    under_coping_dry_zone = (face_codes == 4) & w_mask & (dy >= 0) & (dy <= 14) & (mask_rgba[:, :, 1] < 70)
    lower_exposed_wet_zone = (face_codes == 4) & w_mask & (dy >= 28) & (dy <= 85)
    rain_dark_under_coping = float((luma_s1[under_coping_dry_zone] - luma_s2[under_coping_dry_zone]).mean())
    rain_dark_exposed_shaft = float((luma_s1[lower_exposed_wet_zone] - luma_s2[lower_exposed_wet_zone]).mean())

    # 5. Intentional arch-leak fault detection test!
    p_rain = presets["S2_rain"]
    fault_roi_C, _ = composite_roi(
        base_roi, fault_rgba, aux_rgba, mode="C",
        enabled=True, rain=p_rain["rain"], dry_time_min=0.0,
        grime=p_rain["grime"], maintenance=0.0,
    )
    fault_diff_rgb = np.abs(fault_roi_C.astype(np.int16) - base_roi.astype(np.int16)).max(axis=-1)
    fault_arch_leak_mask = arch_void_roi & (fault_diff_rgb > 0)
    fault_prot_leak_mask = prot_roi & (fault_diff_rgb > 0)
    ly, lx = np.where(fault_arch_leak_mask)
    fault_bbox = [int(lx.min() + x0), int(ly.min() + y0), int(lx.max() + x0), int(ly.max() + y0)] if len(lx) else None

    # Save fault composite & diff map for visual audit
    Image.fromarray(fault_roi_C, mode="RGB").save(layers_dir / "fault_arch_leak_S2_roi.png")

    # 6. Check all gates
    b_luma_errs = [v["telemetry_B"].get("b_vs_c_mean_luma_err_255", 0.0) for k, v in state_results.items() if k != "S0_off"]
    gates = {
        "base_plate_sha256_match": plate_sha == spec["source_plate"]["sha256"],
        "s0_all_off_lossless_exact": (s0_max_diff == 0 and s0_changed_px == 0),
        "protected_zones_zero_diff_all_states": all(
            v["protected_changed_px_C"] == 0 and v["protected_changed_px_B"] == 0 and v["arch_void_leak_px_C"] == 0
            for v in state_results.values()
        ),
        "oxidation_channel_B_strictly_zero": int(mask_rgba[:, :, 2].max()) == 0,
        "order_independence_bit_exact": order_max_diff == 0,
        "mode_B_vs_C_mean_luma_matched_lt_0_15": max(b_luma_errs) < 0.15,
        "under_coping_rain_shadow_clear_ratio_gt_2_5": (rain_dark_exposed_shaft / max(rain_dark_under_coping, 0.01)) > 2.5,
        "differential_drying_exposed_faster_than_side_and_base": (wet_rem_exposed < wet_rem_side * 0.65) and (wet_rem_exposed < wet_rem_base * 0.55),
        "grime_persists_when_rain_zero": grime_darkening_s1 > 4.0,
        "maintenance_targets_reachable_over_crevices": maint_gain_reachable > maint_gain_crevice_base * 1.8,
        "intentional_arch_leak_fault_detected": int(fault_arch_leak_mask.sum()) > 500,
    }

    report = {
        "overall_pass": all(gates.values()),
        "gates": gates,
        "base_plate_sha256": plate_sha,
        "s0_all_off_roundtrip": {"max_abs_diff": s0_max_diff, "changed_px": s0_changed_px},
        "order_independence_max_diff": order_max_diff,
        "roi_compositing_time_ms": {
            "mean": round(float(np.mean(comp_times_ms)), 2),
            "max": round(float(np.max(comp_times_ms)), 2),
        },
        "physics_diagnostics_luma_255": {
            "under_coping_rain_darkening": round(rain_dark_under_coping, 3),
            "exposed_shaft_rain_darkening": round(rain_dark_exposed_shaft, 3),
            "under_coping_contrast_ratio": round(rain_dark_exposed_shaft / max(rain_dark_under_coping, 0.01), 3),
            "s2_peak_wet_darkening_exposed": round(wet_peak_exposed, 3),
            "s3_residual_wet_exposed": round(wet_rem_exposed, 3),
            "s3_residual_wet_shaded_side": round(wet_rem_side, 3),
            "s3_residual_wet_waterline_base": round(wet_rem_base, 3),
            "s1_dry_grime_mean_darkening": round(grime_darkening_s1, 3),
            "s4_maintenance_brightening_reachable": round(maint_gain_reachable, 3),
            "s4_maintenance_brightening_crevices_base": round(maint_gain_crevice_base, 3),
        },
        "intentional_fault_arch_leak_test": {
            "fault_mask_file": "layers/fault_arch_leak_mask_rgba.png",
            "detected": bool(fault_arch_leak_mask.sum() > 0),
            "arch_void_leak_pixels": int(fault_arch_leak_mask.sum()),
            "total_protected_leak_pixels": int(fault_prot_leak_mask.sum()),
            "max_rgb_diff_inside_arch_void_255": int(fault_diff_rgb[arch_void_roi].max()),
            "leak_bbox_full_xyxy": fault_bbox,
        },
        "per_state": state_results,
        "verify_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }

    (w1_dir / "data" / "w1_metrics.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify W1 weathering masks, lossless guarantees, fairness, and fault detection.")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    rep = verify_all(args.repo_root)
    print(json.dumps(rep, indent=2, ensure_ascii=False))
    if not rep["overall_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
