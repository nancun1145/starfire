#!/usr/bin/env python3
"""
W2 Linear-Light Multi-Surface Weathering Compositor & Verification Suite.

Key invariants (strictly inherited & extended from W1 9ec050f):
  1. Stateless, closed-form, order-independent evaluation per surface.
  2. Long-term deposition is separated from post-rain moisture and fixed at 0.0:
     - S0_off (bypass), S1_dry (rain=0), and S4_dried (90 min) ALL return
       bit-identical plate.png (0 max abs diff), verified SEPARATELY against A.
  3. Per-material fair B vs C mean luminance matching:
     - Mode B uses the EXACT same writable mask A, intensity range, and exposure
       for EACH material independently (stone B matches stone C; wood B matches wood C
       to < 0.05 / 255 mean luma error!).
  4. Strict protection zero-diff check in lossless PNG roundtrip:
     - River water (water.png), props, bollard, awning, amphorae, piles, ropes,
       fascia, and grass tufts have strictly 0 changed pixels across all states.
  5. Intentional water-leak fault injection check:
     - Verifies fault_water_leak_stone_quay_rgba.png is immediately caught with
       exact leaked water pixel count, bbox, and max RGB diff.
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


def smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / max(edge1 - edge0, 1e-6), 0.0, 1.0)
    return (t * t * (3.0 - 2.0 * t)).astype(np.float32)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def composite_surface_roi(
    base_roi_u8: np.ndarray,
    mask_rgba_u8: np.ndarray,
    mat: dict[str, Any],
    *,
    mode: str,
    enabled: bool,
    rain_wetness: float,
    dry_time_min: float,
) -> tuple[np.ndarray, dict[str, Any]]:
    """
    Stateless, order-independent linear-light compositor for ONE horizontal surface ROI.
    Channels of mask_rgba_u8:
      R = ponding_propensity, G = edge_drainage_dist, B = sun_exposure, A = writable_surface.
    mode in {'A', 'B', 'C'}.
    """
    A_u8 = mask_rgba_u8[:, :, 3]
    w_mask = A_u8 > 0
    base_luma_255 = rgb_luma(base_roi_u8.astype(np.float32))
    A_f = A_u8.astype(np.float32) / 255.0
    a_sum = float(A_f[w_mask].sum()) + 1e-6
    mean_base_luma = float((base_luma_255[w_mask] * A_f[w_mask]).sum() / a_sum) if w_mask.any() else 0.0

    rain = float(np.clip(rain_wetness, 0.0, 1.0))
    t_norm = float(np.clip(dry_time_min / 90.0, 0.0, 1.0))

    # Exact zero bypass for all-off, pre-rain dry (rain==0), fully dried (t>=90m), or mode A
    if (not enabled) or mode == "A" or rain <= 1e-6 or t_norm >= 1.0:
        return base_roi_u8.copy(), {
            "mean_luma_srgb_writable": round(mean_base_luma, 4),
            "mean_delta_luma_255": 0.0,
            "mean_W": 0.0,
            "b_vs_c_mean_luma_err_255": 0.0,
        }

    base_srgb = base_roi_u8.astype(np.float32) / 255.0
    base_lin = srgb_to_linear(base_srgb)

    ponding = mask_rgba_u8[:, :, 0].astype(np.float32) / 255.0
    edge_drain = mask_rgba_u8[:, :, 1].astype(np.float32) / 255.0
    sun_exp = mask_rgba_u8[:, :, 2].astype(np.float32) / 255.0

    # Local retention combines seam/depression ponding, shade protection, and slow interior drainage
    retain = np.clip(0.56 * ponding + 0.34 * (1.0 - sun_exp) + 0.14 * edge_drain * ponding, 0.0, 1.0)

    cap_base = float(mat["capacity_base"])
    cap_scale = float(mat["capacity_retain_scale"])
    front_w = float(mat["front_width"])
    evap_rate = float(mat["evap_rate"])

    capacity = cap_base + cap_scale * retain
    evap_budget = t_norm * evap_rate

    # Smooth receding drying front (equals 1.0 everywhere at t=0 if cap_base >= front_w)
    dry_front = smoothstep(0.0, front_w, capacity - evap_budget)
    end_fade = 1.0 - smoothstep(0.92, 1.0, np.float32(t_norm))
    wet_init = np.clip(0.46 + 0.54 * (0.72 * ponding + 0.28 * (1.0 - sun_exp)) * (0.50 + 0.50 * edge_drain), 0.0, 1.0)
    W = np.clip(rain * wet_init * dry_front * float(end_fade), 0.0, 1.0)

    # Three-band optical response in linear light (dry -> damp margin -> saturated seam/puddle)
    # Preserves Style E brushstrokes; zero fake specular!
    lum_b = rgb_luma(base_lin)
    s_guard = float(mat["shadow_floor_guard"]) + (1.0 - float(mat["shadow_floor_guard"])) * np.clip(lum_b / 0.14, 0.0, 1.0)

    # Damp capillary rim accent right along receding evaporation boundary (W in 0.20..0.58)
    rim = np.exp(-0.5 * ((W - 0.38) / 0.16) ** 2) * smoothstep(0.05, 0.22, W) * (1.0 - smoothstep(0.68, 0.90, W))
    # Deep standing seam/puddle film factor (W > 0.55 & high ponding)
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
    A3 = A_f[:, :, None]
    out_C_lin = base_lin * (1.0 - A3) + c_wet * A3
    out_C_srgb = linear_to_srgb(out_C_lin)
    out_C_u8 = np.where(w_mask[:, :, None], np.clip(np.round(out_C_srgb * 255.0), 0, 255).astype(np.uint8), base_roi_u8)

    mean_c_luma = float((rgb_luma(out_C_u8.astype(np.float32))[w_mask] * A_f[w_mask]).sum() / a_sum)

    if mode == "C":
        return out_C_u8, {
            "mean_luma_srgb_writable": round(mean_c_luma, 4),
            "mean_delta_luma_255": round(mean_c_luma - mean_base_luma, 4),
            "mean_W": round(float((W[w_mask] * A_f[w_mask]).sum() / a_sum), 4),
            "dry_pct_of_writable": round(100.0 * float(((W < 0.08) & w_mask).sum()) / max(1, int(w_mask.sum())), 2),
            "damp_pct_of_writable": round(100.0 * float(((W >= 0.08) & (W < 0.55) & w_mask).sum()) / max(1, int(w_mask.sum())), 2),
            "puddle_pct_of_writable": round(100.0 * float(((W >= 0.55) & w_mask).sum()) / max(1, int(w_mask.sum())), 2),
        }

    # Mode B: Equal-mean-brightness uniform wetting strictly inside THIS material's writable mask A
    num = (c_wet * A3).sum(axis=(0, 1))
    den = np.maximum((base_lin * A3).sum(axis=(0, 1)), 1e-6)
    ratio_rgb = np.clip(num / den, 0.12, 1.5)[None, None, :]

    k = 1.0
    for _ in range(5):
        cand_lin = base_lin * (1.0 - A3) + np.clip(base_lin * ratio_rgb * k, 0.0, 1.0) * A3
        cand_srgb = linear_to_srgb(cand_lin)
        cand_u8 = np.where(w_mask[:, :, None], np.clip(np.round(cand_srgb * 255.0), 0, 255).astype(np.uint8), base_roi_u8)
        cand_luma = float((rgb_luma(cand_u8.astype(np.float32))[w_mask] * A_f[w_mask]).sum() / a_sum)
        if abs(mean_c_luma - cand_luma) < 0.015:
            break
        k *= float(np.clip((max(mean_c_luma, 1.0) / max(cand_luma, 1.0)) ** 2.1, 0.7, 1.4))

    out_B_lin = base_lin * (1.0 - A3) + np.clip(base_lin * ratio_rgb * k, 0.0, 1.0) * A3
    out_B_u8 = np.where(w_mask[:, :, None], np.clip(np.round(linear_to_srgb(out_B_lin) * 255.0), 0, 255).astype(np.uint8), base_roi_u8)
    mean_b_luma = float((rgb_luma(out_B_u8.astype(np.float32))[w_mask] * A_f[w_mask]).sum() / a_sum)

    return out_B_u8, {
        "mean_luma_srgb_writable": round(mean_b_luma, 4),
        "mean_delta_luma_255": round(mean_b_luma - mean_base_luma, 4),
        "b_vs_c_mean_luma_err_255": round(abs(mean_b_luma - mean_c_luma), 4),
        "uniform_rgb_ratio": [round(float(v), 4) for v in (ratio_rgb[0, 0] * k)],
    }


def composite_full_frame(
    plate_u8: np.ndarray,
    surfaces: list[dict[str, Any]],
    *,
    mode: str,
    enabled: bool,
    rain_wetness: float,
    dry_time_min: float,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Apply all active W2 surfaces sequentially onto a copy of plate.png (non-overlapping ROIs/masks)."""
    out = plate_u8.copy()
    per_surface_tel: dict[str, Any] = {}
    for s in surfaces:
        x0, y0, w, h = s["roi_xywh"]
        base_roi = plate_u8[y0 : y0 + h, x0 : x0 + w]
        roi_out, tel = composite_surface_roi(
            base_roi, s["mask_rgba"], s["material_params"],
            mode=mode, enabled=enabled, rain_wetness=rain_wetness, dry_time_min=dry_time_min,
        )
        # Blend strictly where this surface's A > 0 so multiple surfaces with overlapping ROI boxes never overwrite each other!
        w_m = s["mask_rgba"][:, :, 3] > 0
        sub_dst = out[y0 : y0 + h, x0 : x0 + w]
        sub_dst[w_m] = roi_out[w_m]
        per_surface_tel[s["surface_id"]] = tel
    return out, per_surface_tel


def load_active_surfaces(repo_root: Path, spec_paths: list[str]) -> tuple[np.ndarray, np.ndarray, list[dict[str, Any]]]:
    w2_dir = repo_root / "exp_weathering_w2"
    layers_dir = w2_dir / "layers"
    loaded: list[dict[str, Any]] = []
    plate_path = None
    for sp in spec_paths:
        p = (repo_root / sp) if not Path(sp).is_absolute() else Path(sp)
        if not p.exists():
            continue
        spec = json.loads(p.read_text(encoding="utf-8"))
        if plate_path is None:
            plate_path = repo_root / spec["source_plate"]["repo_rel_path"]
        sid = spec["surface_id"]
        mask_rgba = np.array(Image.open(layers_dir / f"{sid}_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
        prot_roi = np.array(Image.open(layers_dir / f"{sid}_protected_roi.png").convert("L"), dtype=np.uint8) > 0
        loaded.append({
            "surface_id": sid,
            "material_type": spec["material_type"],
            "spec": spec,
            "roi_xywh": spec["roi_xywh"],
            "material_params": spec["material_params"],
            "mask_rgba": mask_rgba,
            "prot_roi": prot_roi,
        })
    assert plate_path is not None and len(loaded) > 0, "No surface specs found"
    plate_u8 = np.array(Image.open(plate_path).convert("RGB"), dtype=np.uint8)
    water_u8 = np.array(Image.open(plate_path.parent / "water.png").convert("L"), dtype=np.uint8) > 0
    return plate_u8, water_u8, loaded


def verify_all(repo_root: Path, spec_paths: list[str]) -> dict[str, Any]:
    t0 = time.perf_counter()
    w2_dir = repo_root / "exp_weathering_w2"
    layers_dir = w2_dir / "layers"
    presets_doc = json.loads((w2_dir / "data" / "presets.json").read_text(encoding="utf-8"))
    presets = {p["id"]: p for p in presets_doc["presets"]}

    plate_u8, water_full, surfaces = load_active_surfaces(repo_root, spec_paths)
    H, W = plate_u8.shape[:2]

    # Build global writable & protected union across all active surfaces
    global_writable = np.zeros((H, W), dtype=bool)
    for s in surfaces:
        x0, y0, w, h = s["roi_xywh"]
        global_writable[y0 : y0 + h, x0 : x0 + w] |= (s["mask_rgba"][:, :, 3] > 0)
    global_protected = ~global_writable

    # 1. Separate lossless checks for S0_off, S1_dry, and S4_dried against plate.png (including PNG roundtrip!)
    zero_checks = {}
    for pid in ("S0_off", "S1_dry", "S4_dried"):
        p = presets[pid]
        img_out, _ = composite_full_frame(
            plate_u8, surfaces, mode="C",
            enabled=p["enabled"], rain_wetness=p["rain_wetness"], dry_time_min=p["dry_time_min"],
        )
        tmp_p = layers_dir / f"_tmp_{pid}.png"
        Image.fromarray(img_out, mode="RGB").save(tmp_p)
        reloaded = np.array(Image.open(tmp_p).convert("RGB"), dtype=np.uint8)
        tmp_p.unlink()
        zero_checks[pid] = {
            "max_abs_diff_vs_A": int(np.abs(reloaded.astype(np.int16) - plate_u8.astype(np.int16)).max()),
            "changed_px_vs_A": int((reloaded != plate_u8).any(axis=-1).sum()),
        }

    # 2. Evaluate all 5 states in Modes B and C, check per-material fairness, protected 0-diff, and contrast
    per_state: dict[str, Any] = {}
    rendered_C_full: dict[str, np.ndarray] = {}
    comp_times_ms: list[float] = []

    for pid, p in presets.items():
        tc0 = time.perf_counter()
        full_C, tel_C = composite_full_frame(
            plate_u8, surfaces, mode="C",
            enabled=p["enabled"], rain_wetness=p["rain_wetness"], dry_time_min=p["dry_time_min"],
        )
        comp_times_ms.append((time.perf_counter() - tc0) * 1000.0)
        full_B, tel_B = composite_full_frame(
            plate_u8, surfaces, mode="B",
            enabled=p["enabled"], rain_wetness=p["rain_wetness"], dry_time_min=p["dry_time_min"],
        )
        rendered_C_full[pid] = full_C

        prot_diff_C = int((full_C[global_protected] != plate_u8[global_protected]).any(axis=-1).sum())
        prot_diff_B = int((full_B[global_protected] != plate_u8[global_protected]).any(axis=-1).sum())
        water_diff_C = int((full_C[water_full] != plate_u8[water_full]).any(axis=-1).sum())

        surf_diffs = {}
        for s in surfaces:
            sid = s["surface_id"]
            x0, y0, w, h = s["roi_xywh"]
            wm = s["mask_rgba"][:, :, 3] > 0
            c_sub = full_C[y0 : y0 + h, x0 : x0 + w]
            b_sub = full_B[y0 : y0 + h, x0 : x0 + w]
            a_sub = plate_u8[y0 : y0 + h, x0 : x0 + w]
            dcb = np.abs(c_sub.astype(np.float32) - b_sub.astype(np.float32)).mean(axis=-1)
            dca = np.abs(c_sub.astype(np.float32) - a_sub.astype(np.float32)).mean(axis=-1)
            surf_diffs[sid] = {
                "mean_abs_C_vs_A_255": round(float(dca[wm].mean()), 3),
                "p95_abs_C_vs_A_255": round(float(np.percentile(dca[wm], 95)), 3),
                "mean_abs_C_vs_B_255": round(float(dcb[wm].mean()), 3),
                "p95_abs_C_vs_B_255": round(float(np.percentile(dcb[wm], 95)), 3),
            }

        per_state[pid] = {
            "telemetry_C": tel_C,
            "telemetry_B": tel_B,
            "protected_changed_px_C": prot_diff_C,
            "protected_changed_px_B": prot_diff_B,
            "water_changed_px_C": water_diff_C,
            "per_surface_diffs": surf_diffs,
        }

    # 3. Order-independence check (forward vs scrambled jump order)
    seq1 = ["S1_dry", "S2_just_stopped", "S3_partial_damp", "S4_dried", "S0_off"]
    seq2 = ["S4_dried", "S2_just_stopped", "S0_off", "S3_partial_damp", "S1_dry"]
    res1 = {
        k: composite_full_frame(
            plate_u8, surfaces, mode="C",
            enabled=presets[k]["enabled"], rain_wetness=presets[k]["rain_wetness"], dry_time_min=presets[k]["dry_time_min"],
        )[0]
        for k in seq1
    }
    res2 = {
        k: composite_full_frame(
            plate_u8, surfaces, mode="C",
            enabled=presets[k]["enabled"], rain_wetness=presets[k]["rain_wetness"], dry_time_min=presets[k]["dry_time_min"],
        )[0]
        for k in seq2
    }
    order_max_diff = max(int(np.abs(res1[k].astype(np.int16) - res2[k].astype(np.int16)).max()) for k in presets)

    # 4. Physics checks per surface in S3_partial_damp: sunlit raised crowns dry faster than deep seams & cast shadow!
    physics_per_surface = {}
    for s in surfaces:
        sid = s["surface_id"]
        x0, y0, w, h = s["roi_xywh"]
        m = s["mask_rgba"]
        wm = m[:, :, 3] > 0
        ponding = m[:, :, 0] / 255.0
        sun_exp = m[:, :, 2] / 255.0
        l_a = rgb_luma(plate_u8[y0 : y0 + h, x0 : x0 + w].astype(np.float32))
        l_s3 = rgb_luma(rendered_C_full["S3_partial_damp"][y0 : y0 + h, x0 : x0 + w].astype(np.float32))
        darken_s3 = l_a - l_s3

        sunlit_crown = wm & (sun_exp > 0.75) & (ponding < 0.30)
        sunlit_seam = wm & (sun_exp > 0.75) & (ponding > 0.65)
        shaded_zone = wm & (sun_exp < 0.40)

        d_crown = float(darken_s3[sunlit_crown].mean()) if sunlit_crown.any() else 0.0
        d_seam = float(darken_s3[sunlit_seam].mean()) if sunlit_seam.any() else 0.0
        d_shade = float(darken_s3[shaded_zone].mean()) if shaded_zone.any() else 0.0
        physics_per_surface[sid] = {
            "s3_sunlit_crown_darkening_255": round(d_crown, 3),
            "s3_sunlit_seam_puddle_darkening_255": round(d_seam, 3),
            "s3_shaded_zone_darkening_255": round(d_shade, 3),
            "seam_to_crown_contrast_ratio": round(d_seam / max(d_crown, 0.05), 2),
            "shade_to_crown_contrast_ratio": round(d_shade / max(d_crown, 0.05), 2),
        }

    # 5. Intentional water-leak fault detection on stone_quay!
    stone_surf = next(s for s in surfaces if s["surface_id"] == "stone_quay")
    fault_mask = np.array(Image.open(layers_dir / "fault_water_leak_stone_quay_rgba.png").convert("RGBA"), dtype=np.uint8)
    sx0, sy0, sw, sh = stone_surf["roi_xywh"]
    fault_roi_C, _ = composite_surface_roi(
        plate_u8[sy0 : sy0 + sh, sx0 : sx0 + sw],
        fault_mask,
        stone_surf["material_params"],
        mode="C", enabled=True, rain_wetness=1.0, dry_time_min=0.0,
    )
    Image.fromarray(fault_roi_C, mode="RGB").save(layers_dir / "fault_water_leak_S2_roi.png")
    base_s = plate_u8[sy0 : sy0 + sh, sx0 : sx0 + sw]
    fdiff_max = np.abs(fault_roi_C.astype(np.int16) - base_s.astype(np.int16)).max(axis=-1)
    water_roi = water_full[sy0 : sy0 + sh, sx0 : sx0 + sw]
    leaked_water_m = water_roi & (fdiff_max > 0)
    ly, lx = np.where(leaked_water_m)
    fault_bbox = [int(lx.min() + sx0), int(ly.min() + sy0), int(lx.max() + sx0), int(ly.max() + sy0)] if len(lx) else None

    # 6. Collect all per-material B vs C mean luminance errors across active states
    all_bc_errs = []
    for pid in ("S2_just_stopped", "S3_partial_damp"):
        for sid, tb in per_state[pid]["telemetry_B"].items():
            all_bc_errs.append(float(tb.get("b_vs_c_mean_luma_err_255", 0.0)))

    gates = {
        "s0_all_off_lossless_exact": zero_checks["S0_off"]["max_abs_diff_vs_A"] == 0,
        "s1_dry_lossless_exact": zero_checks["S1_dry"]["max_abs_diff_vs_A"] == 0,
        "s4_dried_lossless_exact": zero_checks["S4_dried"]["max_abs_diff_vs_A"] == 0,
        "protected_and_water_zero_diff_all_states": all(
            v["protected_changed_px_C"] == 0 and v["protected_changed_px_B"] == 0 and v["water_changed_px_C"] == 0
            for v in per_state.values()
        ),
        "order_independence_bit_exact": order_max_diff == 0,
        "per_material_B_vs_C_mean_luma_err_lt_0_05": max(all_bc_errs) < 0.05,
        "sunlit_crowns_dry_faster_than_seams_and_shadows": all(
            ph["s3_sunlit_seam_puddle_darkening_255"] > ph["s3_sunlit_crown_darkening_255"] * 2.5
            and ph["s3_shaded_zone_darkening_255"] > ph["s3_sunlit_crown_darkening_255"] * 2.0
            for ph in physics_per_surface.values()
        ),
        "intentional_water_leak_fault_detected": int(leaked_water_m.sum()) > 500,
    }

    report = {
        "overall_pass": all(gates.values()),
        "active_surfaces": [s["surface_id"] for s in surfaces],
        "total_writable_pixels": int(global_writable.sum()),
        "total_writable_pct_of_frame": round(100.0 * float(global_writable.sum()) / float(W * H), 3),
        "gates": gates,
        "zero_diff_restoration_checks": zero_checks,
        "order_independence_max_diff": order_max_diff,
        "max_per_material_b_vs_c_luma_err_255": round(max(all_bc_errs), 4),
        "full_frame_compositing_ms_python": {
            "mean": round(float(np.mean(comp_times_ms)), 2),
            "max": round(float(np.max(comp_times_ms)), 2),
        },
        "physics_per_surface": physics_per_surface,
        "intentional_water_leak_fault": {
            "fault_mask_file": "layers/fault_water_leak_stone_quay_rgba.png",
            "detected": bool(leaked_water_m.sum() > 0),
            "leaked_river_water_pixels": int(leaked_water_m.sum()),
            "max_rgb_diff_in_river_255": int(fdiff_max[water_roi].max()) if water_roi.any() else 0,
            "leak_bbox_full_xyxy": fault_bbox,
        },
        "per_state": per_state,
        "verify_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (w2_dir / "data" / "w2_metrics.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify W2 weathering composites, fairness, and water-leak fault.")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--specs", nargs="+", default=["exp_weathering_w2/data/stone_quay_v1.json"])
    args = parser.parse_args()
    rep = verify_all(args.repo_root, args.specs)
    print(json.dumps(rep, indent=2, ensure_ascii=False))
    if not rep["overall_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
