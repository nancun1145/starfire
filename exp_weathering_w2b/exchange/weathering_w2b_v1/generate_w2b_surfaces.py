#!/usr/bin/env python3
"""
W2b Shared Horizontal-Surface Generator (Version D: Macro Structure + Gated Soft Detail).

Zero material-specific code branches: identical logic runs on stone_quay_w2b.json
AND wood_jetty_w2b.json!

Core W2b improvement over W2 C ("让人先看出雨水停在低处，再注意到细纹"):
  1. Reuses exact W2 writable boundary A (after Step 1 verified 0 px conflict with M1b
     inpainting, actual color diff, updated water, bridge stone, piles, props, fascia).
  2. Local Scale Separation: pre-smooths luma by sigma_pre to remove 1-3 px pigment
     speckles & canvas stipple before extracting medium-scale dark grooves (sigma_mid - sigma_pre).
  3. 8-Connected Component Connectivity + Span Filtering: keeps ONLY connected grooves
     satisfying area >= min_cc_area_px AND max(bbox_w, bbox_h) >= min_cc_span_px,
     mathematically eliminating isolated dark dots inside stone crowns & plank interiors.
  4. Explicit Macro vs Detail Split:
       - Macro Structure (layers/<sid>_D_macro_contrib.png): broad soft low-point puddles
         + main seam corridors anchored to connected seams + restrained connected secondary seams.
       - Micro Detail (layers/<sid>_D_detail_contrib.png): fine crevice detail strictly gated
         by smoothstep(detail_gate_lo, detail_gate_hi, macro) so dry stone crowns & sunlit
         plank interiors stay clean while wet seams keep authentic painted edge grip.
  5. Preserves original Style E oil brushwork 100% untouched (never blurs base plate!).
  6. Packs single minimal linear RGBA8 runtime map with 8 px RGB edge dilation into A==0.
  7. Generates intentional expanded-writable-area fault mask (crossing stone curb into river
     water & props) to verify protection alarms.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from collections import deque
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / max(edge1 - edge0, 1e-6), 0.0, 1.0)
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


def fbm_macro_noise(xs: np.ndarray, ys: np.ndarray, seed: int = 2026) -> np.ndarray:
    """Strictly low-frequency organic shape modulation (no high-frequency speckle noise)."""
    n1 = value_noise_2d(xs, ys, 0.020, seed)
    n2 = value_noise_2d(xs, ys, 0.044, seed + 17)
    return ((0.65 * n1 + 0.35 * n2) * 2.0 - 1.0).astype(np.float32)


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


def rasterize_polygon(W: int, H: int, pts: list[list[float]]) -> np.ndarray:
    im = Image.new("L", (W, H), 0)
    ImageDraw.Draw(im).polygon([tuple(p) for p in pts], fill=255)
    return np.asarray(im, dtype=np.uint8) > 0


def filter_connected_grooves(binary: np.ndarray, min_area: int, min_span: int) -> tuple[np.ndarray, dict[str, int]]:
    """Pure-Python/NumPy 8-connected component filter: preserves continuous seams/joints, drops isolated speckles."""
    h, w = binary.shape
    visited = np.zeros((h, w), dtype=bool)
    kept = np.zeros((h, w), dtype=bool)
    b_list = binary.tolist()

    total_cc = 0
    kept_cc = 0
    dropped_px = 0
    kept_px = 0

    ys, xs = np.where(binary)
    for sy, sx in zip(ys.tolist(), xs.tolist()):
        if visited[sy, sx]:
            continue
        total_cc += 1
        q = deque([(sy, sx)])
        visited[sy, sx] = True
        comp = [(sy, sx)]
        y_min = y_max = sy
        x_min = x_max = sx
        while q:
            cy, cx = q.popleft()
            for dy in (-1, 0, 1):
                ny = cy + dy
                if ny < 0 or ny >= h:
                    continue
                row_b = b_list[ny]
                for dx in (-1, 0, 1):
                    if dy == 0 and dx == 0:
                        continue
                    nx = cx + dx
                    if 0 <= nx < w and row_b[nx] and not visited[ny, nx]:
                        visited[ny, nx] = True
                        q.append((ny, nx))
                        comp.append((ny, nx))
                        if ny < y_min:
                            y_min = ny
                        elif ny > y_max:
                            y_max = ny
                        if nx < x_min:
                            x_min = nx
                        elif nx > x_max:
                            x_max = nx
        area = len(comp)
        span = max(y_max - y_min + 1, x_max - x_min + 1)
        if area >= min_area and span >= min_span:
            kept_cc += 1
            kept_px += area
            for py, px in comp:
                kept[py, px] = True
        else:
            dropped_px += area

    return kept, {
        "total_components": total_cc,
        "kept_components": kept_cc,
        "dropped_speckle_components": total_cc - kept_cc,
        "kept_groove_px": kept_px,
        "dropped_speckle_px": dropped_px,
    }


def dilate_rgb_into_zero_alpha(rgb_f: np.ndarray, valid_mask: np.ndarray, iterations: int = 8) -> np.ndarray:
    """Reused from W1/W2: pad RGB outward into A==0 pixels for mip/filter safety."""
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


def generate_surface_d(w2b_repo: Path, m1b_repo: Path, spec_path: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    w2b_dir = w2b_repo / "exp_weathering_w2b"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    sid = spec["surface_id"]
    src = spec["source_inputs"]

    # Verify M1b new base plate SHA-256
    m1b_plate_p = m1b_repo / src["m1b_plate_rel"]
    plate_sha = sha256_file(m1b_plate_p)
    assert plate_sha == src["m1b_plate_sha256"], f"M1b plate SHA mismatch: {plate_sha}"

    m1b_st = m1b_plate_p.parent
    m1b_water_full = np.asarray(Image.open(m1b_st / "water.png").convert("L")) > 127
    m1b_stone_full = np.asarray(Image.open(m1b_st / "e0_bridge_painted_stone_mask.png").convert("L")) > 127
    m1b_shd_full = np.asarray(Image.open(m1b_st / "static_shadow_mask.png").convert("L")) > 127

    # Load W2 C mask & protected ROI (exact reuse after Step 1 verified 0 conflict with M1b)
    w2_c_mask_p = w2b_repo / src["w2_c_mask_rel"]
    w2_prot_p = w2b_repo / f"exp_weathering_w2/layers/{sid}_protected_roi.png"
    w2_c_rgba = np.asarray(Image.open(w2_c_mask_p).convert("RGBA"), dtype=np.uint8)
    w2_prot_roi = np.asarray(Image.open(w2_prot_p).convert("L"), dtype=np.uint8) > 0

    W, H = src["resolution"]
    x0, y0, roi_w, roi_h = spec["roi_xywh"]
    x1, y1 = x0 + roi_w, y0 + roi_h

    plate_rgb = np.asarray(Image.open(m1b_plate_p).convert("RGB"), dtype=np.float32) / 255.0
    rgb_roi = plate_rgb[y0:y1, x0:x1]
    luma_roi = (0.2126 * rgb_roi[:, :, 0] + 0.7152 * rgb_roi[:, :, 1] + 0.0722 * rgb_roi[:, :, 2]).astype(np.float32)

    alpha_u8 = w2_c_rgba[:, :, 3].copy()
    water_roi = m1b_water_full[y0:y1, x0:x1]
    bridge_stone_roi = m1b_stone_full[y0:y1, x0:x1]
    prot_roi = w2_prot_roi | water_roi | bridge_stone_roi
    # Enforce hard 0 alpha on all protected pixels (already 0 from Step 1 audit)
    assert alpha_u8[prot_roi].max() == 0, f"{sid}: unexpected conflict with M1b protected masks!"
    writable_roi = alpha_u8 > 0

    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    noise_macro = fbm_macro_noise(xx, yy, seed=3026 + sum(ord(ch) for ch in sid))

    # 1. Shared Scale Separation + 8-Connected Groove Filtering (removes isolated speckles!)
    md = spec["macro_detail_separation"]
    luma_pre = gaussian_blur_2d(luma_roi, float(md["sigma_pre_px"]))
    luma_mid = gaussian_blur_2d(luma_roi, float(md["sigma_mid_px"]))
    dh_struct = np.where(
        writable_roi,
        np.clip((luma_mid - luma_pre) / float(md["norm_struct"]), 0.0, 1.0),
        0.0,
    ).astype(np.float32)

    cand_grooves = writable_roi & (dh_struct >= float(md["cc_thresh"]))
    cc_kept, cc_stats = filter_connected_grooves(
        cand_grooves,
        min_area=int(md["min_cc_area_px"]),
        min_span=int(md["min_cc_span_px"]),
    )
    seam_cc_raw = np.where(cc_kept, dh_struct, 0.0).astype(np.float32)
    seam_connected = np.where(
        writable_roi,
        np.clip(gaussian_blur_2d(seam_cc_raw, float(md["sigma_seam_soft_px"])) * 1.55, 0.0, 1.0),
        0.0,
    ).astype(np.float32)

    # 2. Channel G: Edge Drainage Distance Field (same shared geometry)
    micro = spec["layer_2_inferred_micro_topography"]
    edge_drain = np.ones((roi_h, roi_w), dtype=np.float32)
    for de in micro.get("drainage_edges_px", []):
        d_edge = dist_to_polyline(xx, yy, de["points"])
        dw = float(de.get("drain_width_px", 24.0))
        d_eff = d_edge / np.maximum(dw * (1.0 + 0.10 * noise_macro), 2.0)
        edge_drain = np.minimum(edge_drain, smoothstep(0.0, 1.0, d_eff))
    edge_drain = np.where(writable_roi, edge_drain, 0.0)

    # 3. Channel B: Sun Exposure Field (preserving original oblique cast shadows)
    sun_exp = np.ones((roi_h, roi_w), dtype=np.float32)
    if micro.get("use_upstream_static_shadow_mask", False):
        sh_soft = gaussian_blur_2d(m1b_shd_full[y0:y1, x0:x1].astype(np.float32), 2.5)
        sun_exp = np.minimum(sun_exp, 1.0 - 0.72 * sh_soft)
    for sz in micro.get("shadow_zones", []):
        poly_m = rasterize_polygon(W, H, sz["polygon"])[y0:y1, x0:x1].astype(np.float32)
        pen = float(sz.get("penumbra_px", 8.0))
        sh_f = gaussian_blur_2d(poly_m, max(pen * 0.45, 0.8)) if pen > 0.5 else poly_m
        floor_v = float(sz.get("exposure_floor", 0.16))
        sun_exp = np.minimum(sun_exp, 1.0 - (1.0 - floor_v) * np.clip(sh_f, 0.0, 1.0))
    sun_exp = np.where(writable_roi, np.clip(sun_exp, 0.05, 1.0), 0.0)

    # 4. Macro Structure Contribution (M_macro: low-point puddles + connected main seams)
    seam_field = np.zeros((roi_h, roi_w), dtype=np.float32)
    seam_margin = np.zeros((roi_h, roi_w), dtype=np.float32)
    c_lock = float(md["seam_corridor_lock"])
    m_str = float(md["seam_margin_strength"])

    for sm in micro.get("seam_polylines_px", []):
        d = dist_to_polyline(xx, yy, sm["points"])
        sw = float(sm.get("width_px", 10.0))
        st = float(sm.get("strength", 0.9))
        corridor = np.exp(-0.5 * (d / np.maximum(sw * (1.0 + 0.10 * noise_macro), 1.5)) ** 2)
        margin_corr = np.exp(-0.5 * (d / np.maximum(sw * 2.1 * (1.0 + 0.10 * noise_macro), 2.5)) ** 2)
        snap = (1.0 - c_lock) + c_lock * smoothstep(0.05, 0.42, seam_connected)
        seam_field = np.maximum(seam_field, st * corridor * snap)
        seam_margin = np.maximum(seam_margin, st * m_str * margin_corr * (0.55 + 0.45 * seam_connected))

    basin_field = np.zeros((roi_h, roi_w), dtype=np.float32)
    b_in = float(md["basin_soft_inner"])
    b_out = float(md["basin_soft_outer"])
    b_namp = float(md["basin_noise_amp"])
    for lp in micro.get("low_point_depressions", []):
        cx, cy = float(lp["xy"][0]), float(lp["xy"][1])
        rx, ry = max(float(lp["rx"]), 2.0), max(float(lp["ry"]), 2.0)
        ang = math.radians(float(lp.get("angle_deg", 0.0)))
        ca, sa = math.cos(ang), math.sin(ang)
        dx, dy = xx - cx, yy - cy
        u = (dx * ca + dy * sa) / rx
        v = (-dx * sa + dy * ca) / ry
        r_ell = np.hypot(u, v) + b_namp * noise_macro - 0.10 * seam_connected
        bowl = 1.0 - smoothstep(b_in, b_out, r_ell)
        basin_field = np.maximum(basin_field, float(lp.get("strength", 0.9)) * bowl)

    sec_seam = float(md["secondary_connected_seam_weight"]) * smoothstep(0.08, 0.55, seam_connected)
    macro_raw = np.maximum(
        np.maximum(seam_field, seam_margin),
        np.maximum(basin_field * (0.82 + 0.18 * seam_connected), sec_seam),
    )
    # Soft spatial transition on macro field (keeps broad puddles & seams smooth, never blurs plate.png!)
    macro_smooth = gaussian_blur_2d(macro_raw, float(md["sigma_macro_smooth_px"]))
    macro_contrib = np.where(writable_roi, np.clip(macro_smooth * (0.44 + 0.56 * edge_drain), 0.0, 1.0), 0.0).astype(np.float32)

    # 5. Restrained, Macro-Gated Micro Detail Contribution (D_detail: zero speckles in dry crowns!)
    macro_gate = smoothstep(float(md["detail_gate_lo"]), float(md["detail_gate_hi"]), macro_contrib)
    fine_connected = smoothstep(0.10, 0.60, gaussian_blur_2d(seam_cc_raw, 0.9))
    detail_contrib = np.where(
        writable_roi,
        np.clip(float(md["detail_weight"]) * macro_gate * fine_connected * (0.44 + 0.56 * edge_drain), 0.0, 1.0),
        0.0,
    ).astype(np.float32)

    ponding_raw = np.clip(macro_contrib + detail_contrib, 0.0, 1.0)
    feather_px = float(md.get("final_mask_feather_px", 0.8))
    if feather_px > 0.1:
        ponding_d = np.where(writable_roi, np.clip(gaussian_blur_2d(ponding_raw, feather_px), 0.0, 1.0), 0.0)
    else:
        ponding_d = ponding_raw

    # 6. Pack minimal linear RGBA8 runtime map + 8 px RGB edge dilation into A==0
    rgb_data = np.stack([ponding_d, edge_drain, sun_exp], axis=-1)
    rgb_padded = dilate_rgb_into_zero_alpha(rgb_data, writable_roi, iterations=8)
    mask_rgba = np.zeros((roi_h, roi_w, 4), dtype=np.uint8)
    mask_rgba[:, :, 0] = np.clip(np.round(rgb_padded[:, :, 0] * 255.0), 0, 255).astype(np.uint8)
    mask_rgba[:, :, 1] = np.clip(np.round(rgb_padded[:, :, 1] * 255.0), 0, 255).astype(np.uint8)
    mask_rgba[:, :, 2] = np.clip(np.round(rgb_padded[:, :, 2] * 255.0), 0, 255).astype(np.uint8)
    mask_rgba[:, :, 3] = alpha_u8
    assert mask_rgba[prot_roi, 3].max() == 0, f"{sid}: protected pixels must have A == 0"
    assert mask_rgba[water_roi, 3].max() == 0, f"{sid}: water pixels must have A == 0"

    layers_dir = w2b_dir / "layers"
    layers_dir.mkdir(parents=True, exist_ok=True)
    out_mask_p = layers_dir / f"{sid}_D_mask_rgba.png"
    out_macro_p = layers_dir / f"{sid}_D_macro_contrib.png"
    out_detail_p = layers_dir / f"{sid}_D_detail_contrib.png"
    out_prot_p = layers_dir / f"{sid}_protected_roi.png"

    Image.fromarray(mask_rgba, mode="RGBA").save(out_mask_p, optimize=True)
    Image.fromarray(np.clip(np.round(macro_contrib * 255.0), 0, 255).astype(np.uint8), mode="L").save(out_macro_p, optimize=True)
    Image.fromarray(np.clip(np.round(detail_contrib * 255.0), 0, 255).astype(np.uint8), mode="L").save(out_detail_p, optimize=True)
    Image.fromarray((prot_roi.astype(np.uint8) * 255), mode="L").save(out_prot_p, optimize=True)

    # 7. Intentional expanded-writable fault on stone_quay (expands curb writable zone into river water + bollard!)
    fault_info = None
    if sid == "stone_quay":
        fault_rgba = mask_rgba.copy()
        # Expand writable zone outward across curb [830..955, 580..650] into river water & bollard base
        d_exp = dist_to_polyline(xx, yy, [[945, 620], [882, 606], [824, 592]])
        exp_prof = np.exp(-0.5 * (d_exp / 10.5) ** 2)
        exp_on = exp_prof > 0.18
        fault_rgba[:, :, 0] = np.where(exp_on, np.maximum(fault_rgba[:, :, 0], np.clip(np.round(exp_prof * 240.0), 0, 255).astype(np.uint8)), fault_rgba[:, :, 0])
        fault_rgba[:, :, 1] = np.where(exp_on, np.maximum(fault_rgba[:, :, 1], 220), fault_rgba[:, :, 1])
        fault_rgba[:, :, 2] = np.where(exp_on, np.minimum(fault_rgba[:, :, 2], 70), fault_rgba[:, :, 2])
        fault_rgba[:, :, 3] = np.where(exp_on, np.maximum(fault_rgba[:, :, 3], np.clip(np.round(exp_prof * 255.0), 0, 255).astype(np.uint8)), fault_rgba[:, :, 3])
        fault_p = layers_dir / "fault_expanded_stone_quay_D_rgba.png"
        Image.fromarray(fault_rgba, mode="RGBA").save(fault_p, optimize=True)
        fault_info = {
            "file": "layers/fault_expanded_stone_quay_D_rgba.png",
            "bytes": fault_p.stat().st_size,
            "injected_water_px": int((exp_on & water_roi).sum()),
            "injected_total_protected_px": int((exp_on & prot_roi).sum()),
        }

    # Quantify high-frequency contrast reduction in R channel vs W2 C
    r_c = w2_c_rgba[:, :, 0].astype(np.float32) / 255.0
    r_d = ponding_d
    # Local gradient magnitude inside writable area
    gx_c = np.abs(np.diff(r_c, axis=1, prepend=r_c[:, :1]))
    gy_c = np.abs(np.diff(r_c, axis=0, prepend=r_c[:1, :]))
    grad_c = np.hypot(gx_c, gy_c)
    gx_d = np.abs(np.diff(r_d, axis=1, prepend=r_d[:, :1]))
    gy_d = np.abs(np.diff(r_d, axis=0, prepend=r_d[:1, :]))
    grad_d = np.hypot(gx_d, gy_d)

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "surface_id": sid,
        "material_type": spec["material_type"],
        "m1b_plate_sha256": plate_sha,
        "roi_xywh": [x0, y0, roi_w, roi_h],
        "writable_px": int(writable_roi.sum()),
        "writable_pct_of_frame": round(100.0 * float(writable_roi.sum()) / float(W * H), 3),
        "protected_overlap_px": int((writable_roi & prot_roi).sum()),
        "water_overlap_px": int((writable_roi & water_roi).sum()),
        "mask_file": f"layers/{sid}_D_mask_rgba.png",
        "mask_bytes": out_mask_p.stat().st_size,
        "macro_contrib_file": f"layers/{sid}_D_macro_contrib.png",
        "macro_contrib_bytes": out_macro_p.stat().st_size,
        "detail_contrib_file": f"layers/{sid}_D_detail_contrib.png",
        "detail_contrib_bytes": out_detail_p.stat().st_size,
        "connected_component_filter": cc_stats,
        "channel_means_writable": {
            "R_ponding_C": round(float(r_c[writable_roi].mean()), 4),
            "R_ponding_D": round(float(r_d[writable_roi].mean()), 4),
            "macro_contrib_mean": round(float(macro_contrib[writable_roi].mean()), 4),
            "detail_contrib_mean": round(float(detail_contrib[writable_roi].mean()), 4),
            "detail_share_of_D_pct": round(100.0 * float(detail_contrib[writable_roi].sum()) / max(float((macro_contrib + detail_contrib)[writable_roi].sum()), 1e-6), 2),
            "G_edge_drain": round(float(edge_drain[writable_roi].mean()), 4),
            "B_sun_exp": round(float(sun_exp[writable_roi].mean()), 4),
        },
        "hf_gradient_reduction_vs_C": {
            "mean_grad_C": round(float(grad_c[writable_roi].mean()), 5),
            "mean_grad_D": round(float(grad_d[writable_roi].mean()), 5),
            "p95_grad_C": round(float(np.percentile(grad_c[writable_roi], 95)), 5),
            "p95_grad_D": round(float(np.percentile(grad_d[writable_roi], 95)), 5),
            "mean_grad_reduction_pct": round(100.0 * (1.0 - float(grad_d[writable_roi].mean()) / max(float(grad_c[writable_roi].mean()), 1e-6)), 2),
            "p95_grad_reduction_pct": round(100.0 * (1.0 - float(np.percentile(grad_d[writable_roi], 95)) / max(float(np.percentile(grad_c[writable_roi], 95)), 1e-6)), 2),
        },
        "fault_injection": fault_info,
        "generation_time_ms": round(elapsed_ms, 2),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate W2b D-tier macro/detail weathering masks (shared stone & wood generator).")
    ap.add_argument("--w2b-repo", type=Path, default=Path("/home/antigravity/starfire_w2b"))
    ap.add_argument("--m1b-repo", type=Path, default=Path("/home/antigravity/starfire_ro_m1b"))
    ap.add_argument(
        "--specs",
        nargs="+",
        default=[
            "exp_weathering_w2b/data/stone_quay_w2b.json",
            "exp_weathering_w2b/data/wood_jetty_w2b.json",
        ],
    )
    args = ap.parse_args()

    out = {}
    for sp in args.specs:
        p = Path(sp) if Path(sp).is_absolute() else (args.w2b_repo / sp)
        res = generate_surface_d(args.w2b_repo, args.m1b_repo, p)
        out[res["surface_id"]] = res

    stats_p = args.w2b_repo / "exp_weathering_w2b/data/w2b_generation_stats.json"
    stats_p.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
