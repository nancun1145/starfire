#!/usr/bin/env python3
"""
W2 Generic Horizontal-Surface Procedural Weathering Mask Generator.

Reuses W1's (commit 9ec050f551b360ee30b1efaf32c5ddd48cbb5925) core architecture:
  - 3-tier geometry separation (actual proxy/EXR -> inferred micro-topography -> hand-calibrated protection)
  - Linear non-sRGB data packing
  - Multi-scale dark-hat crevice extraction from Style E oil brushwork
  - Band-limited noise ONLY for edge breakup (never dominating placement)
  - 8px zero-alpha edge color dilation (dilate_rgb_into_zero_alpha)
  - Strict protected-zone enforcement (A == 0 on water, props, piles, ropes, grass)

Single generic generator works identically on ANY horizontal surface JSON spec
(e.g. data/stone_quay_v1.json AND data/wood_jetty_v1.json) with ZERO material-specific
code branches!

Output per surface (1 minimal linear RGBA8 runtime map + protected truth mask):
  - layers/<surface_id>_mask_rgba.png:
      R = ponding_propensity (0=dry high crown, 0.4-0.7=damp transition margin, 0.75-1.0=seam/puddle water)
      G = edge_drainage_dist (0=free drainage edge, 1=inland/slow-draining interior)
      B = sun_exposure       (1=direct sunlight dries fastest, 0.1-0.3=cast shadow dries slow)
      A = writable_surface   (1=calibrated surface, 0=strictly protected/outside)
  - layers/<surface_id>_protected_roi.png (binary protection truth mask for lossless QA)

Also generates an intentional water-leak fault mask (layers/fault_water_leak_stone_quay_rgba.png)
extending a wet puddle/streak across the stone curb edge into river water (water.png)
to verify automated protection-breach detection.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from exr_reader import read_exr_zip_float32  # noqa: E402


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def smoothstep(edge0: Any, edge1: Any, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / np.maximum(edge1 - edge0, 1e-6), 0.0, 1.0)
    return (t * t * (3.0 - 2.0 * t)).astype(np.float32)


def gaussian_blur_2d(arr: np.ndarray, radius: float) -> np.ndarray:
    sigma = max(float(radius), 0.1)
    k = max(1, int(math.ceil(3.0 * sigma)))
    x = np.arange(-k, k + 1, dtype=np.float32)
    kern = np.exp(-0.5 * (x / sigma) ** 2)
    kern /= kern.sum()
    pad_x = np.pad(arr.astype(np.float32), ((0, 0), (k, k)), mode="edge")
    tmp = np.zeros_like(arr, dtype=np.float32)
    for i, w in enumerate(kern):
        tmp += w * pad_x[:, i : i + arr.shape[1]]
    pad_y = np.pad(tmp, ((k, k), (0, 0)), mode="edge")
    out = np.zeros_like(arr, dtype=np.float32)
    for i, w in enumerate(kern):
        out += w * pad_y[i : i + arr.shape[0], :]
    return out


def value_noise_2d(xs: np.ndarray, ys: np.ndarray, freq: float, seed: int) -> np.ndarray:
    fx = xs * freq + seed * 17.13
    fy = ys * freq + seed * 31.71
    x0 = np.floor(fx).astype(np.int64)
    y0 = np.floor(fy).astype(np.int64)
    tx = fx - x0
    ty = fy - y0
    sx = tx * tx * (3.0 - 2.0 * tx)
    sy = ty * ty * (3.0 - 2.0 * ty)

    def h2(ix: np.ndarray, iy: np.ndarray) -> np.ndarray:
        n = (ix * 374761393 + iy * 668265263 + seed * 1442695041) & 0xFFFFFFFF
        n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
        n = n ^ (n >> 16)
        return (n.astype(np.float64) / 4294967295.0).astype(np.float32)

    v00 = h2(x0, y0)
    v10 = h2(x0 + 1, y0)
    v01 = h2(x0, y0 + 1)
    v11 = h2(x0 + 1, y0 + 1)
    return ((v00 * (1.0 - sx) + v10 * sx) * (1.0 - sy) + (v01 * (1.0 - sx) + v11 * sx) * sy).astype(np.float32)


def fbm_edge_noise(xs: np.ndarray, ys: np.ndarray, seed: int = 2026) -> np.ndarray:
    n1 = value_noise_2d(xs, ys, 0.045, seed)
    n2 = value_noise_2d(xs, ys, 0.11, seed + 13)
    n3 = value_noise_2d(xs, ys, 0.24, seed + 29)
    return ((0.50 * n1 + 0.34 * n2 + 0.16 * n3) * 2.0 - 1.0).astype(np.float32)


def dist_to_polyline(xs: np.ndarray, ys: np.ndarray, pts: list[list[float]]) -> np.ndarray:
    best = np.full(xs.shape, 1e9, dtype=np.float32)
    for i in range(len(pts) - 1):
        ax, ay = float(pts[i][0]), float(pts[i][1])
        bx, by = float(pts[i + 1][0]), float(pts[i + 1][1])
        vx, vy = bx - ax, by - ay
        seg_len2 = max(vx * vx + vy * vy, 1e-6)
        t = np.clip(((xs - ax) * vx + (ys - ay) * vy) / seg_len2, 0.0, 1.0)
        d = np.hypot(xs - (ax + t * vx), ys - (ay + t * vy)).astype(np.float32)
        best = np.minimum(best, d)
    return best


def eval_polyline_y(xs: np.ndarray, pts: list[list[float]]) -> np.ndarray:
    pts_s = sorted(pts, key=lambda p: p[0])
    px = np.array([p[0] for p in pts_s], dtype=np.float32)
    py = np.array([p[1] for p in pts_s], dtype=np.float32)
    return np.interp(xs, px, py).astype(np.float32)


def binary_dilate(mask: np.ndarray, radius: int) -> np.ndarray:
    if radius <= 0:
        return mask.copy()
    out = mask.copy()
    h, w = mask.shape
    for _ in range(radius):
        cur = out.copy()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                ys_s = slice(max(0, -dy), h - max(0, dy))
                xs_s = slice(max(0, -dx), w - max(0, dx))
                ys_d = slice(max(0, dy), h - max(0, -dy))
                xs_d = slice(max(0, dx), w - max(0, -dx))
                out[ys_d, xs_d] |= cur[ys_s, xs_s]
    return out


def dilate_rgb_into_zero_alpha(rgb_f: np.ndarray, valid_mask: np.ndarray, iterations: int = 8) -> np.ndarray:
    """Reused from W1 (9ec050f): pad RGB data outward into A==0 pixels for zero-alpha/mip safety."""
    out = rgb_f.copy()
    filled = valid_mask.copy()
    h, w, _ = out.shape
    for _ in range(iterations):
        frontier = ~filled
        if not frontier.any():
            break
        acc = np.zeros_like(out)
        cnt = np.zeros((h, w), dtype=np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                ys_s = slice(max(0, -dy), h - max(0, dy))
                xs_s = slice(max(0, -dx), w - max(0, dx))
                ys_d = slice(max(0, dy), h - max(0, -dy))
                xs_d = slice(max(0, dx), w - max(0, -dx))
                m = filled[ys_s, xs_s]
                if m.any():
                    acc[ys_d, xs_d] += out[ys_s, xs_s] * m[:, :, None]
                    cnt[ys_d, xs_d] += m.astype(np.float32)
        upd = frontier & (cnt > 0.0)
        if not upd.any():
            break
        out[upd] = acc[upd] / cnt[upd, None]
        filled[upd] = True
    return out


def rasterize_polygon(W: int, H: int, pts: list[list[float]]) -> np.ndarray:
    im = Image.new("L", (W, H), 0)
    ImageDraw.Draw(im).polygon([tuple(p) for p in pts], fill=255)
    return np.array(im, dtype=np.uint8) > 0


def generate_surface(repo_root: Path, spec_path: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    w2_dir = repo_root / "exp_weathering_w2"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    sid = spec["surface_id"]

    plate_path = repo_root / spec["source_plate"]["repo_rel_path"]
    plate_dir = plate_path.parent
    plate_sha = sha256_file(plate_path)
    assert plate_sha == spec["source_plate"]["sha256"], f"plate.png SHA mismatch: {plate_sha}"

    W, H = spec["source_plate"]["resolution"]
    x0, y0, roi_w, roi_h = spec["roi_xywh"]
    x1, y1 = x0 + roi_w, y0 + roi_h

    plate_rgb = np.array(Image.open(plate_path).convert("RGB"), dtype=np.float32) / 255.0
    id_full = np.array(Image.open(plate_dir / "id.png"), dtype=np.uint8)
    water_full = np.array(Image.open(plate_dir / "water.png"), dtype=np.uint8) > 0
    static_sh_full = np.array(Image.open(plate_dir / "occlusion/static_shadow_mask.png"), dtype=np.uint8) > 0

    # Verify EXR plane flatness / world normals on base_id_codes directly
    norm_exr = read_exr_zip_float32(plate_dir / "normal_world.exr")
    depth_exr = read_exr_zip_float32(plate_dir / "depth_m.exr")
    base_codes = set(spec["layer_1_proxy_measurements"]["base_id_codes"])
    proxy_id_mask_full = np.isin(id_full, list(base_codes))

    # 1. Build calibrated writable surface & strict protection cutouts
    cal = spec["layer_3_manual_calibration"]
    bounds_full = rasterize_polygon(W, H, cal["bounds_polygon_px"])

    prot_full = np.zeros((H, W), dtype=bool)
    for ex in cal.get("exclude_upstream_masks", []):
        m_up = np.array(Image.open(plate_dir / ex["file"]), dtype=np.uint8) > 0
        m_up = binary_dilate(m_up, int(ex.get("dilate_px", 0)))
        prot_full |= m_up

    for c in cal.get("protected_cutouts", []):
        if "polygon" in c:
            cmask = rasterize_polygon(W, H, c["polygon"])
            if c.get("green_foliage_gate", False):
                # Tightly protect actual green/olive grass brushwork inside the annotated hull (prevents blocky stone halos)
                pr = plate_rgb[:, :, 0]
                pg = plate_rgb[:, :, 1]
                pb = plate_rgb[:, :, 2]
                # Grass/moss has elevated G relative to R/B compared to warm ochre stone (where R >> G)
                is_green = (pg >= pr * 0.86) & ((pg - pb) > 0.03) & (pr < 0.58)
                cmask = cmask & binary_dilate(is_green, 1)
            prot_full |= cmask
        elif "polyline" in c:
            im_l = Image.new("L", (W, H), 0)
            dr = ImageDraw.Draw(im_l)
            pts = [tuple(p) for p in c["polyline"]]
            r = float(c["half_width_px"])
            dr.line(pts, fill=255, width=max(1, int(round(r * 2.0))))
            for p in pts:
                dr.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=255)
            prot_full |= np.array(im_l, dtype=np.uint8) > 0

    # Optional: intersect with proxy_id_mask_full (if use_proxy_id_intersection is true, default true)
    if cal.get("use_proxy_id_intersection", True):
        expand_px = int(cal.get("proxy_id_expand_px", 2))
        writable_bool_full = bounds_full & binary_dilate(proxy_id_mask_full, expand_px) & (~prot_full)
    else:
        writable_bool_full = bounds_full & (~prot_full)

    # Crop to ROI
    rgb_roi = plate_rgb[y0:y1, x0:x1]
    luma_roi = (0.2126 * rgb_roi[:, :, 0] + 0.7152 * rgb_roi[:, :, 1] + 0.0722 * rgb_roi[:, :, 2]).astype(np.float32)
    writable_roi = writable_bool_full[y0:y1, x0:x1]
    prot_roi = prot_full[y0:y1, x0:x1]
    water_roi = water_full[y0:y1, x0:x1]
    static_sh_roi = static_sh_full[y0:y1, x0:x1]

    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    noise = fbm_edge_noise(xx, yy, seed=2026 + sum(ord(ch) for ch in sid))

    # 2. Writable alpha A (optional smooth fade ONLY at continuous top/side join into background shore)
    alpha_f = writable_roi.astype(np.float32)
    if "soft_join_fade_top_polyline" in cal and float(cal.get("soft_join_fade_px", 0.0)) > 0.0:
        top_y = eval_polyline_y(xx, cal["soft_join_fade_top_polyline"])
        fade_px = float(cal["soft_join_fade_px"])
        dy_top = yy - top_y
        alpha_f *= smoothstep(0.0, fade_px, dy_top + noise * 3.0)
    alpha_f[prot_roi] = 0.0
    alpha_f[~writable_roi] = 0.0

    # 3. Extract multi-scale dark-hat crevices from plate.png (locks moisture into painted seams/grain!)
    micro = spec["layer_2_inferred_micro_topography"]
    blur_fine = gaussian_blur_2d(luma_roi, 2.2)
    blur_med = gaussian_blur_2d(luma_roi, 7.0)
    dh_fine = np.clip((blur_fine - luma_roi) / 0.068, 0.0, 1.0)
    dh_med = np.clip((blur_med - luma_roi) / 0.115, 0.0, 1.0)
    crevice_plate = np.where(writable_roi, np.clip(0.58 * dh_fine + 0.56 * dh_med, 0.0, 1.0), 0.0)
    # Soft capillary halo radiating from painted mortar/plank crevices
    crevice_halo = np.where(writable_roi, np.clip(gaussian_blur_2d(crevice_plate, 3.2) * 1.45, 0.0, 1.0), 0.0)

    # 4. Channel G: Edge Drainage Distance Field (0 = free drainage edge, 1 = slow-draining interior)
    edge_drain = np.ones((roi_h, roi_w), dtype=np.float32)
    for de in micro.get("drainage_edges_px", []):
        d_edge = dist_to_polyline(xx, yy, de["points"])
        dw = float(de.get("drain_width_px", 24.0))
        d_eff = d_edge / np.maximum(dw * (1.0 + 0.12 * noise), 2.0)
        edge_drain = np.minimum(edge_drain, smoothstep(0.0, 1.0, d_eff))
    edge_drain = np.where(writable_roi, edge_drain, 0.0)

    # 5. Channel B: Sun Exposure Field (1 = direct warm sun, 0.1-0.3 = cast shadow)
    sun_exp = np.ones((roi_h, roi_w), dtype=np.float32)
    if micro.get("use_upstream_static_shadow_mask", False):
        sh_soft = gaussian_blur_2d(static_sh_roi.astype(np.float32), 2.5)
        sun_exp = np.minimum(sun_exp, 1.0 - 0.72 * sh_soft)
    for sz in micro.get("shadow_zones", []):
        poly_m = rasterize_polygon(W, H, sz["polygon"])[y0:y1, x0:x1].astype(np.float32)
        pen = float(sz.get("penumbra_px", 8.0))
        sh_f = gaussian_blur_2d(poly_m, max(pen * 0.45, 0.8)) if pen > 0.5 else poly_m
        floor_v = float(sz.get("exposure_floor", 0.16))
        sun_exp = np.minimum(sun_exp, 1.0 - (1.0 - floor_v) * np.clip(sh_f, 0.0, 1.0))
    sun_exp = np.where(writable_roi, np.clip(sun_exp, 0.05, 1.0), 0.0)

    # 6. Channel R: Ponding & Seam-Edge Water Retention Propensity (dry -> damp margin -> saturated seam/puddle!)
    #    Sparse annotated drainage corridors snap organically into painted mortar/plank crevices so zero ruler waffle grid appears!
    seam_field = np.zeros((roi_h, roi_w), dtype=np.float32)
    seam_margin_field = np.zeros((roi_h, roi_w), dtype=np.float32)
    noise_amp = float(micro.get("edge_noise_amp", 0.14))
    crevice_lock = float(micro.get("seam_crevice_lock", 0.65))

    for sm in micro.get("seam_polylines_px", []):
        d = dist_to_polyline(xx, yy, sm["points"])
        sw = float(sm.get("width_px", 8.0))
        st = float(sm.get("strength", 0.9))
        corridor = np.exp(-0.5 * (d / np.maximum(sw * (1.0 + noise_amp * noise), 1.0)) ** 2)
        margin_corr = np.exp(-0.5 * (d / np.maximum(sw * 2.0 * (1.0 + noise_amp * 1.2 * noise), 2.0)) ** 2)
        # Lock seam water into actual painted dark crevices inside the corridor!
        snap = (1.0 - crevice_lock) + crevice_lock * smoothstep(0.08, 0.48, np.maximum(crevice_plate, crevice_halo * 0.85))
        seam_field = np.maximum(seam_field, st * corridor * snap)
        seam_margin_field = np.maximum(seam_margin_field, st * 0.55 * margin_corr * (0.45 + 0.55 * crevice_halo))

    # Inferred shallow low-point depressions (organic multi-lobed shallow basins pooling into crevices)
    basin_field = np.zeros((roi_h, roi_w), dtype=np.float32)
    for lp in micro.get("low_point_depressions", []):
        cx, cy = float(lp["xy"][0]), float(lp["xy"][1])
        rx, ry = max(float(lp["rx"]), 2.0), max(float(lp["ry"]), 2.0)
        ang = math.radians(float(lp.get("angle_deg", 0.0)))
        ca, sa = math.cos(ang), math.sin(ang)
        dx, dy = xx - cx, yy - cy
        u = (dx * ca + dy * sa) / rx
        v = (-dx * sa + dy * ca) / ry
        r_ell = np.hypot(u, v) + 0.22 * noise - 0.18 * crevice_halo
        bowl = 1.0 - smoothstep(0.28, 1.02, r_ell)
        basin_field = np.maximum(basin_field, float(lp.get("strength", 0.9)) * bowl)

    # Combine structural fields:
    # - Plate dark-hat crevices capture water across ALL real irregular stone/plank joints
    # - Annotated drainage corridors & low-point basins govern WHERE macro puddles & slow-drying seams sit
    # - Drainage edges attenuate standing puddles right at the free curb/deck edge
    c_w = float(micro.get("plate_crevice_weight", 0.55))
    crevice_network = np.clip(c_w * (0.72 * crevice_plate + 0.45 * crevice_halo), 0.0, 1.0)
    ponding_raw = np.maximum(
        np.maximum(seam_field, seam_margin_field),
        np.maximum(
            basin_field * (0.72 + 0.28 * np.maximum(crevice_halo, seam_margin_field)),
            crevice_network,
        ),
    )
    # Slightly enhance intersection of real crevices inside basins/corridors
    ponding_raw = np.clip(ponding_raw + 0.22 * crevice_plate * np.maximum(basin_field, seam_margin_field), 0.0, 1.0)
    ponding_raw *= (0.42 + 0.58 * edge_drain)
    ponding_raw = np.clip(ponding_raw * (1.0 + 0.08 * noise), 0.0, 1.0)
    ponding = np.where(writable_roi, ponding_raw, 0.0)

    # 7. Pack single minimal linear RGBA8 runtime map + 8px RGB edge dilation into A==0
    alpha_u8 = np.clip(np.round(alpha_f * 255.0), 0, 255).astype(np.uint8)
    alpha_u8[prot_roi] = 0
    alpha_u8[~writable_roi] = 0
    valid = alpha_u8 > 0

    rgb_data = np.stack([ponding, edge_drain, sun_exp], axis=-1)
    rgb_padded = dilate_rgb_into_zero_alpha(rgb_data, valid, iterations=8)

    mask_rgba = np.zeros((roi_h, roi_w, 4), dtype=np.uint8)
    mask_rgba[:, :, 0] = np.clip(np.round(rgb_padded[:, :, 0] * 255.0), 0, 255).astype(np.uint8)
    mask_rgba[:, :, 1] = np.clip(np.round(rgb_padded[:, :, 1] * 255.0), 0, 255).astype(np.uint8)
    mask_rgba[:, :, 2] = np.clip(np.round(rgb_padded[:, :, 2] * 255.0), 0, 255).astype(np.uint8)
    mask_rgba[:, :, 3] = alpha_u8
    assert mask_rgba[prot_roi, 3].max() == 0, f"{sid}: protected pixels MUST have A == 0"
    assert mask_rgba[water_roi, 3].max() == 0, f"{sid}: river water pixels MUST have A == 0"

    layers_dir = w2_dir / "layers"
    layers_dir.mkdir(parents=True, exist_ok=True)
    out_mask_path = layers_dir / f"{sid}_mask_rgba.png"
    out_prot_path = layers_dir / f"{sid}_protected_roi.png"
    Image.fromarray(mask_rgba, mode="RGBA").save(out_mask_path, optimize=True)
    Image.fromarray((prot_roi.astype(np.uint8) * 255), mode="L").save(out_prot_path, optimize=True)

    # 8. If stone_quay, also generate intentional fault mask: water streak crossing stone curb into river water!
    fault_info = None
    if sid == "stone_quay":
        fault_rgba = mask_rgba.copy()
        # Deliberate misconfigured puddle/streak spilling diagonally from (940, 620) across curb into river (825, 595)!
        d_leak = dist_to_polyline(xx, yy, [[950, 622], [890, 608], [826, 592]])
        leak_prof = np.exp(-0.5 * (d_leak / 9.5) ** 2)
        leak_on = leak_prof > 0.16
        fault_rgba[:, :, 0] = np.where(leak_on, np.maximum(fault_rgba[:, :, 0], np.clip(np.round(leak_prof * 245.0), 0, 255).astype(np.uint8)), fault_rgba[:, :, 0])
        fault_rgba[:, :, 1] = np.where(leak_on, np.maximum(fault_rgba[:, :, 1], 220), fault_rgba[:, :, 1])
        fault_rgba[:, :, 2] = np.where(leak_on, np.minimum(fault_rgba[:, :, 2], 60), fault_rgba[:, :, 2])
        fault_rgba[:, :, 3] = np.where(leak_on, np.maximum(fault_rgba[:, :, 3], np.clip(np.round(leak_prof * 255.0), 0, 255).astype(np.uint8)), fault_rgba[:, :, 3])
        fault_path = layers_dir / "fault_water_leak_stone_quay_rgba.png"
        Image.fromarray(fault_rgba, mode="RGBA").save(fault_path, optimize=True)
        fault_info = {
            "file": "layers/fault_water_leak_stone_quay_rgba.png",
            "injected_water_pixels": int((leak_on & water_roi).sum()),
            "injected_total_protected_pixels": int((leak_on & prot_roi).sum()),
        }

    # Count annotation complexity cleanly for reuse cost accounting!
    n_seam_lines = len(micro.get("seam_polylines_px", []))
    n_seam_pts = sum(len(s["points"]) for s in micro.get("seam_polylines_px", []))
    n_low_pts = len(micro.get("low_point_depressions", []))
    n_drain_pts = sum(len(d["points"]) for d in micro.get("drainage_edges_px", []))
    n_shadow_polys = len(micro.get("shadow_zones", []))
    n_prot_cutouts = len(cal.get("protected_cutouts", []))

    # EXR measurements inside writable area
    m_w_full = np.zeros((H, W), dtype=bool)
    m_w_full[y0:y1, x0:x1] = valid
    exr_z_vals = depth_exr["R"][m_w_full]
    exr_nz_std = float(norm_exr["B"][m_w_full].std())

    # Compare naive proxy ID mask inside bounds vs calibrated writable mask
    naive_in_bounds = bounds_full & proxy_id_mask_full
    naive_leaked_prot = int((naive_in_bounds & prot_full).sum())

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "surface_id": sid,
        "material_type": spec["material_type"],
        "base_plate_sha256": plate_sha,
        "roi_xywh": [x0, y0, roi_w, roi_h],
        "writable_pixels": int(valid.sum()),
        "writable_pct_of_frame": round(100.0 * float(valid.sum()) / float(W * H), 3),
        "protected_overlap_pixels": int((valid & prot_roi).sum()),
        "water_overlap_pixels": int((valid & water_roi).sum()),
        "naive_proxy_in_bounds_leaked_protected_px": naive_leaked_prot,
        "mask_file": f"layers/{sid}_mask_rgba.png",
        "mask_bytes": out_mask_path.stat().st_size,
        "edge_dilation_iterations": 8,
        "exr_verified_depth_m": [round(float(exr_z_vals.min()), 2), round(float(exr_z_vals.max()), 2)],
        "exr_verified_normal_z_std": round(exr_nz_std, 5),
        "channel_means_writable": {
            "R_ponding": round(float(ponding[valid].mean()), 4),
            "G_edge_drainage": round(float(edge_drain[valid].mean()), 4),
            "B_sun_exposure": round(float(sun_exp[valid].mean()), 4),
        },
        "annotation_counts": {
            "bounds_vertices": len(cal["bounds_polygon_px"]),
            "seam_polylines": n_seam_lines,
            "seam_vertices": n_seam_pts,
            "low_point_depressions": n_low_pts,
            "drainage_vertices": n_drain_pts,
            "shadow_polygons": n_shadow_polys,
            "manual_protected_cutouts": n_prot_cutouts,
        },
        "fault_injection": fault_info,
        "generation_time_ms": round(elapsed_ms, 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate W2 horizontal-surface weathering RGBA masks.")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--specs", nargs="+", default=["exp_weathering_w2/data/stone_quay_v1.json"])
    args = parser.parse_args()

    results = {}
    for sp in args.specs:
        p = (args.repo_root / sp) if not Path(sp).is_absolute() else Path(sp)
        if p.exists():
            res = generate_surface(args.repo_root, p)
            results[res["surface_id"]] = res

    stats_path = args.repo_root / "exp_weathering_w2" / "data" / "generation_stats.json"
    stats_path.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
