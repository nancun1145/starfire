#!/usr/bin/env python3
"""
W1 Offline Procedural Weathering Mask & Auxiliary Field Generator.

Reads:
  - exp_weathering_w1/data/pier_surface_v1.json (3-tier geometry & protection spec)
  - exp_d_35mm_foundry/assets_ro/l3/l3_coherent_nb3.png (read-only base plate, SHA-256 verified)
  - exp_d_35mm_foundry/assets_ro/l3/l3_depth_3d.png, l3_object_id.png, l3_water_mask_3d.png (read-only positioning)

Writes ONLY inside exp_weathering_w1/layers/ and exp_weathering_w1/data/:
  - layers/weathering_mask_rgba.png          (192x256 linear RGBA, edge-dilated for atlas/mip safety)
  - layers/weathering_aux_rgba.png           (192x256 linear RGBA: R=capillary_shore, G=retention, B=cleanability, A=face_id)
  - layers/protected_mask_roi.png            (192x256 binary mask: 255 = strictly protected, 0 = writable masonry)
  - layers/fault_arch_leak_mask_rgba.png     (192x256 intentional fault mask: rain streaks piercing both arch voids)
  - layers/naive_id7_mask_roi.png            (192x256 naive upstream ID-7 mask in search window for failure comparison)
  - data/mask_generation_stats.json          (exact pixel counts, timing, proxy-vs-calibrated accuracy, channel assertions)

Strict guarantees:
  - Oxidation channel B == 0 everywhere (no verified metal source on pier wall).
  - Writable alpha A == 0 on every protected pixel (brazier, flames, left/right arch openings, water, quay, rope, crates, barrels, walker).
  - Front faces and side return faces are simulated independently; drip streaks follow each face's local gravity and stop hard at contours/arch openings.
  - Noise only breaks up edges (<=16% modulation) and never dominates structural placement.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def srgb_to_linear(x: np.ndarray) -> np.ndarray:
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(x, 1.0 / 2.4) - 0.055)


def value_noise_2d(xs: np.ndarray, ys: np.ndarray, freq: float, seed: int) -> np.ndarray:
    """Deterministic smooth 2D value noise in [0, 1] using pure NumPy."""
    fx = xs * freq + (seed * 17.13)
    fy = ys * freq + (seed * 31.71)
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
    vx0 = v00 * (1.0 - sx) + v10 * sx
    vx1 = v01 * (1.0 - sx) + v11 * sx
    return (vx0 * (1.0 - sy) + vx1 * sy).astype(np.float32)


def fbm_edge_noise(xs: np.ndarray, ys: np.ndarray, seed: int = 101) -> np.ndarray:
    """Zero-mean band-limited noise in [-1, 1] strictly for edge breakup."""
    n1 = value_noise_2d(xs, ys, 0.11, seed)
    n2 = value_noise_2d(xs, ys, 0.27, seed + 7)
    n3 = value_noise_2d(xs, ys, 0.55, seed + 19)
    combined = 0.52 * n1 + 0.32 * n2 + 0.16 * n3
    return (combined * 2.0 - 1.0).astype(np.float32)


def dist_to_polyline(xs: np.ndarray, ys: np.ndarray, pts: list[list[float]]) -> np.ndarray:
    """Exact Euclidean distance from grid (xs, ys) to a 2D polyline."""
    best = np.full(xs.shape, 1e9, dtype=np.float32)
    for i in range(len(pts) - 1):
        ax, ay = float(pts[i][0]), float(pts[i][1])
        bx, by = float(pts[i + 1][0]), float(pts[i + 1][1])
        vx, vy = bx - ax, by - ay
        seg_len2 = max(vx * vx + vy * vy, 1e-6)
        t = np.clip(((xs - ax) * vx + (ys - ay) * vy) / seg_len2, 0.0, 1.0)
        px = ax + t * vx
        py = ay + t * vy
        d = np.hypot(xs - px, ys - py).astype(np.float32)
        best = np.minimum(best, d)
    return best


def eval_polyline_y(xs: np.ndarray, pts: list[list[float]]) -> np.ndarray:
    """Evaluate y(x) linearly along an x-monotonic polyline."""
    pts_sorted = sorted(pts, key=lambda p: p[0])
    px = np.array([p[0] for p in pts_sorted], dtype=np.float32)
    py = np.array([p[1] for p in pts_sorted], dtype=np.float32)
    return np.interp(xs, px, py).astype(np.float32)


def smoothstep(edge0: Any, edge1: Any, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / np.maximum(edge1 - edge0, 1e-6), 0.0, 1.0)
    return (t * t * (3.0 - 2.0 * t)).astype(np.float32)


def gaussian_blur_2d(arr: np.ndarray, radius: float) -> np.ndarray:
    """Fast exact separable float32 Gaussian blur in pure NumPy."""
    sigma = max(float(radius), 0.1)
    k = max(1, int(math.ceil(3.0 * sigma)))
    x = np.arange(-k, k + 1, dtype=np.float32)
    kern = np.exp(-0.5 * (x / sigma) ** 2)
    kern /= kern.sum()
    # Horizontal pass with edge reflection
    pad_x = np.pad(arr.astype(np.float32), ((0, 0), (k, k)), mode="edge")
    tmp = np.zeros_like(arr, dtype=np.float32)
    for i, w in enumerate(kern):
        tmp += w * pad_x[:, i : i + arr.shape[1]]
    # Vertical pass
    pad_y = np.pad(tmp, ((k, k), (0, 0)), mode="edge")
    out = np.zeros_like(arr, dtype=np.float32)
    for i, w in enumerate(kern):
        out += w * pad_y[i : i + arr.shape[0], :]
    return out


def dilate_rgb_into_zero_alpha(rgb_f: np.ndarray, valid_mask: np.ndarray, iterations: int = 8) -> np.ndarray:
    """
    Edge color dilation (padding) into A==0 pixels so bilinear/mip filtering
    and block compression never bleed black (0,0,0) across stone boundaries.
    """
    out = rgb_f.copy()
    filled = valid_mask.copy()
    h, w, c = out.shape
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
                ys_src = slice(max(0, -dy), h - max(0, dy))
                xs_src = slice(max(0, -dx), w - max(0, dx))
                ys_dst = slice(max(0, dy), h - max(0, -dy))
                xs_dst = slice(max(0, dx), w - max(0, -dx))
                m = filled[ys_src, xs_src]
                if m.any():
                    acc[ys_dst, xs_dst] += out[ys_src, xs_src] * m[:, :, None]
                    cnt[ys_dst, xs_dst] += m.astype(np.float32)
        upd = frontier & (cnt > 0.0)
        if not upd.any():
            break
        out[upd] = acc[upd] / cnt[upd, None]
        filled[upd] = True
    return out


def rasterize_faces_and_protection(spec: dict[str, Any]) -> tuple[np.ndarray, np.ndarray, dict[str, np.ndarray]]:
    W, H = spec["source_plate"]["resolution"]
    faces = spec["layer_3_manual_calibration"]["faces"]
    cutouts = spec["layer_3_manual_calibration"]["protected_cutouts"]

    # Deterministic paint order: background spandrels -> side returns -> plinth -> front shaft -> coping -> glacis
    priority = [
        "spandrel_left_wall",
        "spandrel_right_wall",
        "spandrel_left_coping",
        "spandrel_right_coping",
        "shaft_side",
        "coping_side",
        "plinth_front",
        "plinth_left_flank",
        "shaft_front",
        "plinth_glacis",
        "coping_front",
        "coping_top_ledge",
    ]
    face_by_id = {f["id"]: f for f in faces}

    face_id_img = Image.new("L", (W, H), 0)
    fd = ImageDraw.Draw(face_id_img)
    for fid_name in priority:
        f = face_by_id[fid_name]
        fd.polygon([tuple(p) for p in f["polygon"]], fill=int(f["face_id_code"]))

    prot_img = Image.new("L", (W, H), 0)
    pd = ImageDraw.Draw(prot_img)
    per_cat: dict[str, np.ndarray] = {}
    for c in cutouts:
        c_img = Image.new("L", (W, H), 0)
        cd = ImageDraw.Draw(c_img)
        if "polygon" in c:
            poly = [tuple(p) for p in c["polygon"]]
            pd.polygon(poly, fill=255)
            cd.polygon(poly, fill=255)
        elif "polyline" in c:
            pts = [tuple(p) for p in c["polyline"]]
            r = float(c["half_width_px"])
            w_line = max(1, int(round(r * 2.0)))
            pd.line(pts, fill=255, width=w_line)
            cd.line(pts, fill=255, width=w_line)
            for p in pts:
                pd.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=255)
                cd.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=255)
        per_cat[c["id"]] = np.array(c_img, dtype=np.uint8) > 0

    face_id = np.array(face_id_img, dtype=np.uint8)
    prot_any = np.array(prot_img, dtype=np.uint8) > 0
    return face_id, prot_any, per_cat


def simulate_drip_streaks(
    xs: np.ndarray,
    ys: np.ndarray,
    face_id_roi: np.ndarray,
    writable_roi: np.ndarray,
    crevice_roi: np.ndarray,
    noise_roi: np.ndarray,
    spec: dict[str, Any],
    x0: int,
    y0: int,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Physics-inspired surface-following gravity drip streaks.
    Each drip starts at an annotated overhang point, follows its OWN face's
    local gravity direction, deflects slightly around masonry joints, and
    STOPS HARD upon exiting its face or hitting any arch opening / protected boundary.
    Returns (wet_streaks [0,1], grime_drip_scars [0,1]).
    """
    h, w = face_id_roi.shape
    wet_streaks = np.zeros((h, w), dtype=np.float32)
    grime_scars = np.zeros((h, w), dtype=np.float32)

    faces_by_name = {f["id"]: f for f in spec["layer_3_manual_calibration"]["faces"]}
    px_per_m = float(spec["layer_1_actual_depth_and_proxy"]["build_bridge_pier_span"]["approx_px_per_meter_at_pier"]["vertical"])

    for idx, dp in enumerate(spec["layer_2_inferred_3d_structure"]["drip_points_px"]):
        face = faces_by_name[dp["face"]]
        target_code = int(face["face_id_code"])
        gx, gy = face["gravity_px"]
        gnorm = math.hypot(gx, gy)
        gx, gy = gx / gnorm, gy / gnorm

        sx, sy = float(dp["xy"][0]), float(dp["xy"][1])
        strength = float(dp["strength"])
        spread = float(dp["spread_px"])
        max_len_px = float(dp["length_m"]) * px_per_m

        # Trace centerline step-by-step along surface gravity; stop strictly at face boundary / void
        cx, cy = sx, sy
        n_steps = int(math.ceil(max_len_px))
        for step in range(n_steps):
            ix = int(round(cx - x0))
            iy = int(round(cy - y0))
            if ix < 0 or ix >= w or iy < 0 or iy >= h:
                break
            # Strictly stop if we exit writable surface or leave this architectural face!
            if step > 2 and ((not writable_roi[iy, ix]) or (face_id_roi[iy, ix] != target_code)):
                break

            # Slight gravity-guided meander biased by local mortar joints & subtle noise
            meander = 0.26 * math.sin(step * 0.13 + idx * 2.3) + 0.18 * float(noise_roi[iy, ix])
            # When crossing a strong painted horizontal mortar seam, runoff spreads laterally slightly and steps onto vertical joint
            mortar_hit = float(crevice_roi[iy, ix])
            if mortar_hit > 0.38:
                meander += 0.42 * math.copysign(1.0, math.sin(idx * 4.1 + step * 0.27))

            t_frac = step / max(max_len_px, 1.0)
            # Wet streak reaches deep; grime scar concentrates tighter near the top drip source
            wet_decay = math.exp(-1.12 * t_frac) * (1.0 - 0.16 * t_frac)
            grime_decay = math.exp(-2.25 * t_frac)
            cur_rad = spread * (0.68 + 0.72 * t_frac + 0.35 * mortar_hit)

            # Deposit strictly onto pixels belonging to the SAME face & writable mask!
            rx0 = max(0, int(math.floor(cx - x0 - cur_rad * 2.5)))
            rx1 = min(w, int(math.ceil(cx - x0 + cur_rad * 2.5)) + 1)
            ry0 = max(0, int(math.floor(cy - y0 - 2)))
            ry1 = min(h, int(math.ceil(cy - y0 + 3)))
            if rx1 <= rx0 or ry1 <= ry0:
                break

            sub_x = xs[ry0:ry1, rx0:rx1]
            sub_y = ys[ry0:ry1, rx0:rx1]
            same_face = (face_id_roi[ry0:ry1, rx0:rx1] == target_code) & writable_roi[ry0:ry1, rx0:rx1]
            if not same_face.any():
                if step > 2:
                    break
            else:
                d_lat = np.abs(sub_x - cx)
                d_ver = np.abs(sub_y - cy)
                # Edge-breakup noise ONLY modulates edge profile (~14%), not path
                edge_mod = 1.0 + 0.14 * noise_roi[ry0:ry1, rx0:rx1]
                prof = np.exp(-0.5 * ((d_lat / np.maximum(cur_rad * 0.55 * edge_mod, 0.5)) ** 2 + (d_ver / 1.15) ** 2))
                # Slightly intensify where painted stone joints catch water
                joint_boost = 0.86 + 0.28 * crevice_roi[ry0:ry1, rx0:rx1]
                w_add = (strength * wet_decay * prof * joint_boost) * same_face
                g_add = (strength * grime_decay * prof * joint_boost) * same_face
                wet_streaks[ry0:ry1, rx0:rx1] = np.maximum(wet_streaks[ry0:ry1, rx0:rx1], w_add)
                grime_scars[ry0:ry1, rx0:rx1] = np.maximum(grime_scars[ry0:ry1, rx0:rx1], g_add)

            cx += gx + meander * 0.24
            cy += gy

    # Subtle vertical micro-smoothing inside each face while preserving hard face & void boundaries
    return np.clip(wet_streaks, 0.0, 1.0), np.clip(grime_scars, 0.0, 1.0)


def generate_all(repo_root: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    w1_dir = repo_root / "exp_weathering_w1"
    spec_path = w1_dir / "data" / "pier_surface_v1.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    plate_path = repo_root / spec["source_plate"]["repo_rel_path"]
    plate_sha = sha256_file(plate_path)
    expected_sha = spec["source_plate"]["sha256"]
    assert plate_sha == expected_sha, f"Base plate SHA mismatch: {plate_sha} != {expected_sha}"

    l3_dir = plate_path.parent
    rgb_img = Image.open(plate_path).convert("RGB")
    objid_full = np.array(Image.open(l3_dir / "l3_object_id.png"), dtype=np.uint8)
    water_full = np.array(Image.open(l3_dir / "l3_water_mask_3d.png"), dtype=np.uint8)
    depth_u16_full = np.array(Image.open(l3_dir / "l3_depth_3d.png"), dtype=np.uint16)

    W, H = spec["source_plate"]["resolution"]
    assert rgb_img.size == (W, H), f"Unexpected plate size: {rgb_img.size}"

    x0, y0, roi_w, roi_h = spec["source_plate"]["roi_crop_xywh"]
    x1, y1 = x0 + roi_w, y0 + roi_h

    # 1. Rasterize calibrated faces & strict protection cutouts
    face_id_full, prot_full, prot_by_id = rasterize_faces_and_protection(spec)
    writable_bool_full = (face_id_full > 0) & (~prot_full)

    # Crop all working arrays to ROI
    rgb_roi_srgb = np.array(rgb_img.crop((x0, y0, x1, y1)), dtype=np.float32) / 255.0
    rgb_roi_lin = srgb_to_linear(rgb_roi_srgb)
    luma_lin = 0.2126 * rgb_roi_lin[:, :, 0] + 0.7152 * rgb_roi_lin[:, :, 1] + 0.0722 * rgb_roi_lin[:, :, 2]
    luma_srgb = 0.2126 * rgb_roi_srgb[:, :, 0] + 0.7152 * rgb_roi_srgb[:, :, 1] + 0.0722 * rgb_roi_srgb[:, :, 2]

    face_id_roi = face_id_full[y0:y1, x0:x1]
    prot_roi = prot_full[y0:y1, x0:x1]
    writable_bool_roi = writable_bool_full[y0:y1, x0:x1]

    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    noise_edge = fbm_edge_noise(xx, yy, seed=2026)

    # 2. Compute smooth writable alpha A:
    #    - 1.0 across pier masonry
    #    - Gentle 10px continuous-wall fade ONLY at far-left (x=561..571) and far-right (x=718..728) bridge joins
    #    - STRICTLY 0.0 on every protected pixel and outside pier
    alpha_f = writable_bool_roi.astype(np.float32)
    left_fade = smoothstep(561.0, 571.0, xx + noise_edge * 1.4)
    right_fade = 1.0 - smoothstep(717.0, 728.0, xx + noise_edge * 1.4)
    # Apply continuous wall fades ONLY on the outer spandrel faces (codes 9, 10, 11, 12)
    is_left_sp = (face_id_roi == 9) | (face_id_roi == 10)
    is_right_sp = (face_id_roi == 11) | (face_id_roi == 12)
    alpha_f = np.where(is_left_sp, alpha_f * left_fade, alpha_f)
    alpha_f = np.where(is_right_sp, alpha_f * right_fade, alpha_f)
    alpha_f[prot_roi] = 0.0
    alpha_f[~writable_bool_roi] = 0.0

    # 3. Extract multi-scale masonry mortar/crevice signal from plate luminance (gated strictly inside stone faces)
    #    Local dark-hat = max(0, local_mean - pixel) captures painted dark joints regardless of macro lighting!
    blur_fine = gaussian_blur_2d(luma_srgb, 2.2)
    blur_med = gaussian_blur_2d(luma_srgb, 5.5)
    dark_hat_fine = np.clip((blur_fine - luma_srgb) / 0.09, 0.0, 1.0)
    dark_hat_med = np.clip((blur_med - luma_srgb) / 0.14, 0.0, 1.0)
    crevice_plate = np.clip(0.65 * dark_hat_fine + 0.45 * dark_hat_med, 0.0, 1.0)
    crevice_roi = np.where(writable_bool_roi, crevice_plate, 0.0)

    # 4. Physical distance fields: river waterline, quay line, recessed corners, arch intrados
    wl_pts = spec["layer_3_manual_calibration"]["waterline_polyline_px"]
    la_pts = spec["layer_3_manual_calibration"]["left_arch_intrados_px"]
    ra_pts = spec["layer_3_manual_calibration"]["right_arch_intrados_px"]

    d_water = dist_to_polyline(xx, yy, wl_pts)
    d_left_arch = dist_to_polyline(xx, yy, la_pts)
    d_right_arch = dist_to_polyline(xx, yy, ra_pts)
    d_arch_any = np.minimum(d_left_arch, d_right_arch)

    # Capillary shore height/distance field (Aux R):
    # Strong along the river-immersed left flank & front-left cutwater base, tapering smoothly toward drier right quay
    px_per_m = float(spec["layer_1_actual_depth_and_proxy"]["build_bridge_pier_span"]["approx_px_per_meter_at_pier"]["vertical"])
    cap_reach_px = float(spec["layer_2_inferred_3d_structure"]["inferred_relief_meters"]["waterline_capillary_reach_m"]) * px_per_m  # ~31.8 px
    # Height above waterline along cutwater + horizontal distance bias toward river (left side x < 626)
    wl_y_at_x = eval_polyline_y(xx, [[584, 580], [586, 584], [591, 591], [598, 595], [603, 597], [629, 587], [660, 574]])
    height_above_base = np.clip(wl_y_at_x - yy, 0.0, 300.0)
    # River immersion factor: 1.0 on river side (x <= 608), smoothly decays across dry quay (608..658)
    river_proximity = 1.0 - 0.68 * smoothstep(606.0, 656.0, xx)
    cap_height_decay = np.exp(-height_above_base / np.maximum(cap_reach_px * (0.72 + 0.14 * noise_edge), 4.0))
    cap_euclid_decay = np.exp(-d_water / max(cap_reach_px * 1.15, 4.0))
    capillary_field = np.clip((0.58 * cap_height_decay + 0.42 * cap_euclid_decay) * river_proximity, 0.0, 1.0)
    # Only nonzero on lower pier/plinth region (y > 515)
    capillary_field *= smoothstep(508.0, 534.0, yy)
    capillary_field = np.where(writable_bool_roi, capillary_field, 0.0)

    # 5. Simulate physics-inspired surface-following drip streaks (front & side strictly separated!)
    wet_streaks, grime_scars = simulate_drip_streaks(
        xx, yy, face_id_roi, writable_bool_roi, crevice_roi, noise_edge, spec, x0, y0
    )

    # 6. Per-face structural fields:
    #    - Direct rain exposure vs coping overhang rain-shadow
    #    - Grime deposition propensity (R)
    #    - Short-term wetness propensity (G)
    #    - Drying retention (Aux G)
    #    - Cleanability (Aux B)
    R_grime = np.zeros((roi_h, roi_w), dtype=np.float32)
    G_wet = np.zeros((roi_h, roi_w), dtype=np.float32)
    AUX_ret = np.zeros((roi_h, roi_w), dtype=np.float32)
    AUX_clean = np.zeros((roi_h, roi_w), dtype=np.float32)

    groups = spec["layer_2_inferred_3d_structure"]["face_groups"]
    faces = spec["layer_3_manual_calibration"]["faces"]

    # Recessed architectural inner corners (dust & slow-drying traps)
    d_inner_right_crease = np.abs(xx - 659.5)  # sharp 90-deg recess between pilaster side and right spandrel
    d_left_pilaster_step = np.abs(xx - 600.0)  # step between pilaster front and left spandrel
    right_crease_trap = np.exp(-((d_inner_right_crease / 6.5) ** 2)) * smoothstep(402.0, 412.0, yy) * (1.0 - smoothstep(568.0, 578.0, yy))
    left_step_trap = np.exp(-((d_left_pilaster_step / 5.0) ** 2)) * smoothstep(392.0, 405.0, yy) * (1.0 - smoothstep(512.0, 526.0, yy))

    for f in faces:
        code = int(f["face_id_code"])
        m = (face_id_roi == code) & writable_bool_roi
        if not m.any():
            continue
        grp = groups[f["group"]]
        sun_exp = float(grp["sun_exposure"])
        rain_base = float(grp["rain_exposure_base"])
        ret_base = float(f["retention_base"])
        clean_base = float(f["cleanability_base"])

        # Compute under-coping rain shadow & under-coping soot/dust band if face is sheltered by an overhang
        rain_catch = np.full((roi_h, roi_w), rain_base, dtype=np.float32)
        under_overhang_grime = np.zeros((roi_h, roi_w), dtype=np.float32)
        under_overhang_inaccess = np.zeros((roi_h, roi_w), dtype=np.float32)

        if f.get("sheltered_by_coping", False) and "coping_drip_line" in f:
            drip_y = eval_polyline_y(xx, f["coping_drip_line"])
            dy_below = np.clip(yy - drip_y, 0.0, 300.0)
            sh_px = float(f["overhang_shadow_px"])
            # Crisp architectural dry rain-shadow band directly below the coping overhang!
            # Modulate transition width by <=12% noise so edge looks painterly, not ruler-straight
            sh_eff = sh_px * (1.0 + 0.12 * noise_edge)
            # Inside shadow: only ~0.12 of ambient rain reaches stone; transitions sharply into exposed lower wall
            shadow_factor = 0.11 + 0.89 * smoothstep(sh_eff * 0.55, sh_eff * 1.45, dy_below)
            rain_catch = rain_base * shadow_factor

            # Dust/soot settles right inside the dry overhang band where rain can't wash it away!
            under_overhang_grime = 0.56 * np.exp(-dy_below / max(sh_px * 0.88, 3.0))
            under_overhang_inaccess = 0.55 * np.exp(-dy_below / max(sh_px * 0.85, 3.0))

        # Horizontal masonry course guidance (subtle periodic mortar emphasis aligned with face perspective)
        course_hint = np.zeros((roi_h, roi_w), dtype=np.float32)
        csp = float(f.get("course_spacing_px", 0.0))
        if csp > 1.0:
            q = f["uv_quad"]
            # Sloped top reference y along this face
            top_y = eval_polyline_y(xx, [q[0], q[1]])
            dy_c = np.clip(yy - top_y, 0.0, 300.0)
            phase = (dy_c % csp) / csp
            # Narrow groove near integer course multiples
            course_line = np.exp(-(((np.minimum(phase, 1.0 - phase)) / 0.11) ** 2))
            course_hint = 0.25 * course_line

        # Special top-sloped ledge behavior (coping_top_ledge & plinth_glacis):
        # Sky-facing ledges catch maximum rain AND accumulate downward splash/silt!
        ledge_grime = 0.0
        ledge_ret = 0.0
        if f["id"] == "plinth_glacis":
            # Glacis slope catches splash & silt right where shaft_front meets the sloped stone shelf
            top_y_g = eval_polyline_y(xx, [[594, 522], [600, 507], [609, 504], [624, 505], [646, 521], [657, 522]])
            dy_g = np.clip(yy - top_y_g, 0.0, 40.0)
            ledge_grime = 0.42 * np.exp(-dy_g / 9.5) + 0.22
            ledge_ret = 0.22 * np.exp(-dy_g / 10.0)
            rain_catch = np.full((roi_h, roi_w), 0.96, dtype=np.float32)
        elif f["id"] == "coping_top_ledge":
            ledge_grime = 0.34
            rain_catch = np.full((roi_h, roi_w), 0.94, dtype=np.float32)

        # Arch voussoir rim emphasis on left & right spandrels (structural mortar joints around arch ring!)
        arch_voussoir_grime = np.zeros((roi_h, roi_w), dtype=np.float32)
        if f["id"] in ("spandrel_left_wall", "spandrel_right_wall"):
            # Ring 2..15 px outside arch intrados collects soot & drip-edge patina
            arch_voussoir_grime = 0.30 * np.exp(-(((d_arch_any - 6.0) / 7.5) ** 2))

        # --- Channel G (Short-term Rain Wetness & Flow Propensity) ---
        # Combine direct rain catch + surface-following drip streaks (which punch through coping rain shadow!)
        # + subtle mortar groove moisture + edge-break noise (<=10%)
        g_face = (
            rain_catch * (0.86 + 0.14 * crevice_roi)
            + wet_streaks * (0.82 - 0.32 * rain_catch)
            + 0.12 * crevice_roi * (0.4 + 0.6 * rain_catch)
            + 0.10 * course_hint * rain_catch
        )
        # Side return face stays subtly darker/wetter in the inner vertical crease
        if f["is_side_face"]:
            g_face += 0.18 * right_crease_trap
        # Edge breakup noise strictly bounded to ±8%
        g_face *= (1.0 + 0.08 * noise_edge)
        G_wet[m] = np.clip(g_face[m], 0.0, 1.0)

        # --- Channel R (Long-term Grime / Deposition Propensity) ---
        # Structural grime: mortar crevices + under-overhang dust/soot + drip scars + corner traps + waterline mineral band
        r_face = (
            0.10
            + 0.42 * crevice_roi
            + 0.14 * course_hint
            + under_overhang_grime
            + 0.48 * grime_scars
            + 0.36 * right_crease_trap
            + 0.20 * left_step_trap
            + arch_voussoir_grime
            + ledge_grime
            + 0.62 * (capillary_field ** 0.85)
        )
        # Subtle edge breakup (±12%)
        r_face *= (1.0 + 0.12 * noise_edge)
        R_grime[m] = np.clip(r_face[m], 0.0, 1.0)

        # --- Aux G (Drying Retention: 0 = dries fast in sun, 1 = stays damp longest) ---
        ret_face = (
            ret_base
            + 0.28 * crevice_roi
            + 0.26 * wet_streaks
            + 0.24 * right_crease_trap
            + 0.14 * left_step_trap
            + ledge_ret
            + 0.52 * capillary_field
            - 0.10 * sun_exp * (1.0 - crevice_roi) * (1.0 - wet_streaks)
        )
        ret_face *= (1.0 + 0.06 * noise_edge)
        AUX_ret[m] = np.clip(ret_face[m], 0.08, 1.0)

        # --- Aux B (Maintenance Cleanability: high on reachable flat stone, low in crevices/high nooks/waterline) ---
        clean_face = (
            clean_base
            - 0.44 * crevice_roi
            - 0.35 * under_overhang_inaccess
            - 0.34 * right_crease_trap
            - 0.58 * (capillary_field ** 1.1)
        )
        # Reachable lower/mid front zone boost (harbor crews scrub from quay/scaffold up to ~4m)
        if f["id"] in ("plinth_front", "shaft_front", "spandrel_right_wall"):
            clean_face += 0.10 * smoothstep(430.0, 560.0, yy)
        AUX_clean[m] = np.clip(clean_face[m], 0.10, 1.0)

    # 7. Strictly zero out B (Oxidation) everywhere — ZERO metal source evidence!
    B_oxid = np.zeros((roi_h, roi_w), dtype=np.float32)

    # Enforce strict A==0 on protected pixels before packing
    alpha_u8 = np.clip(np.round(alpha_f * 255.0), 0, 255).astype(np.uint8)
    alpha_u8[prot_roi] = 0
    alpha_u8[~writable_bool_roi] = 0
    valid_dilate = alpha_u8 > 0

    # Dilate RGB data channels 8 px into A==0 boundary for zero-alpha bleed safety
    mask_rgb_raw = np.stack([R_grime, G_wet, B_oxid], axis=-1)
    mask_rgb_dilated = dilate_rgb_into_zero_alpha(mask_rgb_raw, valid_dilate, iterations=8)
    # Re-assert B == 0 everywhere after dilation
    mask_rgb_dilated[:, :, 2] = 0.0

    mask_rgba_u8 = np.zeros((roi_h, roi_w, 4), dtype=np.uint8)
    mask_rgba_u8[:, :, 0] = np.clip(np.round(mask_rgb_dilated[:, :, 0] * 255.0), 0, 255).astype(np.uint8)
    mask_rgba_u8[:, :, 1] = np.clip(np.round(mask_rgb_dilated[:, :, 1] * 255.0), 0, 255).astype(np.uint8)
    mask_rgba_u8[:, :, 2] = 0
    mask_rgba_u8[:, :, 3] = alpha_u8
    assert mask_rgba_u8[:, :, 2].max() == 0, "Oxidation channel B MUST be strictly 0"
    assert mask_rgba_u8[prot_roi, 3].max() == 0, "Protected pixels MUST have A == 0"

    aux_rgb_raw = np.stack([capillary_field, AUX_ret, AUX_clean], axis=-1)
    aux_rgb_dilated = dilate_rgb_into_zero_alpha(aux_rgb_raw, valid_dilate, iterations=8)
    aux_rgba_u8 = np.zeros((roi_h, roi_w, 4), dtype=np.uint8)
    aux_rgba_u8[:, :, 0] = np.clip(np.round(aux_rgb_dilated[:, :, 0] * 255.0), 0, 255).astype(np.uint8)
    aux_rgba_u8[:, :, 1] = np.clip(np.round(aux_rgb_dilated[:, :, 1] * 255.0), 0, 255).astype(np.uint8)
    aux_rgba_u8[:, :, 2] = np.clip(np.round(aux_rgb_dilated[:, :, 2] * 255.0), 0, 255).astype(np.uint8)
    aux_rgba_u8[:, :, 3] = np.where(valid_dilate, np.clip(face_id_roi.astype(np.int32) * 20, 0, 255).astype(np.uint8), 0)

    # 8. Generate intentional fault mask: rain streak piercing straight through BOTH left & right arch voids!
    fault_rgba_u8 = mask_rgba_u8.copy()
    # Left arch leak: screen-vertical streak continuing straight down from x=575, y=430..535 into sunlit bank & river!
    leak_left = np.exp(-0.5 * (((xx - 575.0) / 2.8) ** 2)) * ((yy >= 435.0) & (yy <= 545.0))
    # Right arch leak: screen-vertical streak continuing straight down from x=684, y=482..568 into dark arch vault!
    leak_right = np.exp(-0.5 * (((xx - 684.0) / 3.0) ** 2)) * ((yy >= 484.0) & (yy <= 566.0))
    leak_any = np.maximum(leak_left, leak_right)
    leak_mask = leak_any > 0.15
    fault_rgba_u8[:, :, 1] = np.where(leak_mask, np.maximum(fault_rgba_u8[:, :, 1], np.clip(np.round(leak_any * 245.0), 0, 255).astype(np.uint8)), fault_rgba_u8[:, :, 1])
    fault_rgba_u8[:, :, 3] = np.where(leak_mask, np.maximum(fault_rgba_u8[:, :, 3], np.clip(np.round(leak_any * 255.0), 0, 255).astype(np.uint8)), fault_rgba_u8[:, :, 3])

    # 9. Compute Layer 1 (naive upstream ID 7 in search window) vs Layer 3 (calibrated) failure audit
    sx0, sy0, sx1, sy1 = spec["source_plate"]["search_window_xyxy"]
    sw_mask_full = np.zeros((H, W), dtype=bool)
    sw_mask_full[sy0:sy1, sx0:sx1] = True
    naive_id7_full = (objid_full == 7) & sw_mask_full
    naive_id7_roi = naive_id7_full[y0:y1, x0:x1]

    naive_leak_into_prot = int((naive_id7_full & prot_full).sum())
    naive_leak_left_arch = int((naive_id7_full & prot_by_id["left_arch_opening_and_river"]).sum())
    naive_leak_right_arch = int((naive_id7_full & prot_by_id["right_arch_opening_and_vault"]).sum())
    naive_leak_crates_barrels_rope = int(
        (naive_id7_full & (prot_by_id["crates_bale_and_sack"] | prot_by_id["right_wooden_barrel"] | prot_by_id["mooring_rope_diagonal"])).sum()
    )
    naive_missed_masonry = int((writable_bool_full & (~naive_id7_full)).sum())
    naive_iou = float((naive_id7_full & writable_bool_full).sum() / max(1, (naive_id7_full | writable_bool_full).sum()))

    # Save PNG outputs (strictly lossless)
    layers_dir = w1_dir / "layers"
    layers_dir.mkdir(parents=True, exist_ok=True)
    Image.fromarray(mask_rgba_u8, mode="RGBA").save(layers_dir / "weathering_mask_rgba.png", optimize=True)
    Image.fromarray(aux_rgba_u8, mode="RGBA").save(layers_dir / "weathering_aux_rgba.png", optimize=True)
    Image.fromarray((prot_roi.astype(np.uint8) * 255), mode="L").save(layers_dir / "protected_mask_roi.png", optimize=True)
    Image.fromarray(fault_rgba_u8, mode="RGBA").save(layers_dir / "fault_arch_leak_mask_rgba.png", optimize=True)
    Image.fromarray((naive_id7_roi.astype(np.uint8) * 255), mode="L").save(layers_dir / "naive_id7_mask_roi.png", optimize=True)

    # Save individual per-category protected masks in ROI for detailed fault QA
    arch_void_roi = (prot_by_id["left_arch_opening_and_river"] | prot_by_id["right_arch_opening_and_vault"])[y0:y1, x0:x1]
    Image.fromarray((arch_void_roi.astype(np.uint8) * 255), mode="L").save(layers_dir / "arch_void_mask_roi.png", optimize=True)

    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    # Per-face summary stats
    face_stats = {}
    for f in faces:
        code = int(f["face_id_code"])
        m = (face_id_roi == code) & valid_dilate
        if m.any():
            face_stats[f["id"]] = {
                "group": f["group"],
                "is_side_face": bool(f["is_side_face"]),
                "pixels": int(m.sum()),
                "mean_R_grime": round(float(R_grime[m].mean()), 4),
                "mean_G_wet": round(float(G_wet[m].mean()), 4),
                "mean_capillary": round(float(capillary_field[m].mean()), 4),
                "mean_retention": round(float(AUX_ret[m].mean()), 4),
                "mean_cleanability": round(float(AUX_clean[m].mean()), 4),
            }

    # Measure under-coping dry/wet contrast on shaft_front specifically!
    shaft_m = (face_id_roi == 4) & valid_dilate
    drip_y_shaft = eval_polyline_y(xx, [[600, 411], [646, 415]])
    dy_shaft = yy - drip_y_shaft
    under_coping_band = shaft_m & (dy_shaft >= 0.0) & (dy_shaft <= 14.0) & (wet_streaks < 0.25)
    exposed_lower_shaft = shaft_m & (dy_shaft >= 28.0) & (dy_shaft <= 85.0)
    coping_contrast = {
        "under_coping_sheltered_mean_G": round(float(G_wet[under_coping_band].mean()), 4),
        "exposed_lower_shaft_mean_G": round(float(G_wet[exposed_lower_shaft].mean()), 4),
        "wet_contrast_ratio": round(float(G_wet[exposed_lower_shaft].mean() / max(G_wet[under_coping_band].mean(), 1e-5)), 3),
    }

    stats = {
        "base_plate_sha256": plate_sha,
        "base_plate_verified": True,
        "roi_xywh": [x0, y0, roi_w, roi_h],
        "generation_time_ms": round(elapsed_ms, 2),
        "writable_pixels": int(valid_dilate.sum()),
        "writable_pct_of_frame": round(100.0 * float(valid_dilate.sum()) / float(W * H), 3),
        "protected_overlap_pixels": int((valid_dilate & prot_roi).sum()),
        "oxidation_B_max": int(mask_rgba_u8[:, :, 2].max()),
        "edge_dilation_iterations": 8,
        "file_sizes_bytes": {
            "weathering_mask_rgba.png": (layers_dir / "weathering_mask_rgba.png").stat().st_size,
            "weathering_aux_rgba.png": (layers_dir / "weathering_aux_rgba.png").stat().st_size,
        },
        "under_coping_contrast": coping_contrast,
        "naive_id7_vs_calibrated_audit": {
            "search_window_xyxy": [sx0, sy0, sx1, sy1],
            "naive_id7_pixels_in_window": int(naive_id7_full.sum()),
            "calibrated_writable_pixels": int(writable_bool_full.sum()),
            "iou": round(naive_iou, 4),
            "naive_leak_into_all_protected_px": naive_leak_into_prot,
            "naive_leak_left_arch_water_px": naive_leak_left_arch,
            "naive_leak_right_arch_vault_px": naive_leak_right_arch,
            "naive_leak_crates_barrels_rope_px": naive_leak_crates_barrels_rope,
            "naive_missed_real_masonry_px": naive_missed_masonry,
        },
        "fault_arch_leak_injected_pixels": int((leak_mask & arch_void_roi).sum()),
        "per_face_stats": face_stats,
    }
    (w1_dir / "data" / "mask_generation_stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate W1 procedural weathering masks and aux fields.")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    stats = generate_all(args.repo_root)
    print(json.dumps(stats, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
