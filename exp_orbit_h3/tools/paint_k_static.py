#!/usr/bin/env python3
"""
Starfire-I Orbital Station (Experiment 07 / H3)
Genuine Localized Static Overpaint Pipeline (K_static) for Camera A + sun_default.

Strictly modifies ONLY selected static regions (hub_fixed_body & cowl_v1 ceramic planes,
bevel edges, structural recesses, rear radiator louvers) using:
  - Authentic extracted hog-bristle / palette-knife stamps (`paint_sources/impasto_bristle_stamps.jpg`)
  - Exact orientation along surface tangent planes derived from Cycles Normal + Depth AOVs
  - Strict Part-ID & Depth-Discontinuity clipping (zero silhouette bleed, zero docking bore clogging!)
  - Protected warm emissive beacons/lamps (material_id == 4 untouched)
  - Zero change to pixel alpha/coverage or camera depth buffer!

Preserves full artistic provenance:
  - o_before (unmodified O fixed layer)
  - k_edit_mask (explicit mask of selected regions edited)
  - k_stroke_overlay (actual placed directional strokes)
  - k_after (final overpainted static layer K)
  - k_diff_amplified (amplified difference proving localized edits)
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

from build_k_uv_textures import extract_bristle_stamps
from compose_layers import aces_tonemap, linear_to_srgb, load_multilayer_exr

TOOLS_DIR = Path(__file__).resolve().parent
H3_DIR = TOOLS_DIR.parent
PAINT_SRC = H3_DIR / "paint_sources"


def overpaint_static_exr(
    exr_data: Dict[str, np.ndarray],
    stamps: List[np.ndarray],
    sun_dir_yup: Tuple[float, float, float] = (0.8226, 0.2408, 0.5150),
    exposure: float = 1.00,
    seed: int = 202607,
) -> Dict[str, np.ndarray]:
    """
    Perform genuine stroke-based artistic overpaint on a static Cycles EXR layer (fixed_aft / fixed_cowl / fixed).
    Returns:
      - k_srgb_premul : float32 (H,W,3) premultiplied display sRGB (exact alpha & depth preserved!)
      - o_srgb_premul : float32 (H,W,3) unmodified O display sRGB
      - edit_mask_rgb : uint8 (H,W,3) color-coded edit region provenance map
      - stroke_vis    : uint8 (H,W,3) visualization of placed bristle strokes
      - stats         : dict of edited pixels & stroke counts
    """
    alpha = np.clip(exr_data["alpha"].astype(np.float32), 0.0, 1.0)
    H, W = alpha.shape
    safe_a = np.maximum(alpha, 1e-5)[:, :, None]
    straight_lin = np.where(alpha[:, :, None] > 1e-5, exr_data["rgb_premul"] / safe_a, 0.0)
    o_srgb = linear_to_srgb(aces_tonemap(straight_lin, exposure=exposure))

    depth = exr_data["depth"].astype(np.float32)
    norm = exr_data["normal_yup"].astype(np.float32)
    mat_id = np.round(exr_data.get("material_id", np.zeros((H, W), dtype=np.float32))).astype(np.int32)
    obj_id = np.round(exr_data.get("object_id", np.zeros((H, W), dtype=np.float32))).astype(np.int32)
    part_id = np.round(exr_data.get("part_id", np.zeros((H, W), dtype=np.float32))).astype(np.int32)
    ao = np.clip(exr_data.get("ao", np.ones((H, W), dtype=np.float32)), 0.0, 1.0)

    valid = alpha > 0.15
    emissive_protect = (mat_id == 4)  # Protect all docking lamps / beacons!
    ceramic_mask = valid & (mat_id == 1) & (~emissive_protect)
    graphite_mask = valid & (mat_id == 2) & (~emissive_protect)

    # Detect structural bevel ridges & depth creases from exact Normal & Depth AOVs
    n_norm = np.linalg.norm(norm, axis=-1, keepdims=True)
    N = np.where(n_norm > 1e-4, norm / np.maximum(n_norm, 1e-4), 0.0)
    gx_n = np.linalg.norm(cv2.Sobel(N, cv2.CV_32F, 1, 0, ksize=3), axis=-1)
    gy_n = np.linalg.norm(cv2.Sobel(N, cv2.CV_32F, 0, 1, ksize=3), axis=-1)
    normal_edge = np.hypot(gx_n, gy_n)

    d_clean = np.where(valid & (depth < 1.0e5), depth, 0.0)
    gx_d = np.abs(cv2.Sobel(d_clean, cv2.CV_32F, 1, 0, ksize=3))
    gy_d = np.abs(cv2.Sobel(d_clean, cv2.CV_32F, 0, 1, ksize=3))
    depth_jump = np.hypot(gx_d, gy_d) > 8.0  # True occlusion/silhouette jump -> hard stroke barrier!

    # Thin-wire protection (avoid smearing sub-pixel open axial neck lattice trusses!)
    # Measure local solid support via 5x5 erosion of valid mask
    solid_core = cv2.erode(valid.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    bevel_ridge = valid & (~depth_jump) & (~emissive_protect) & (normal_edge > 0.45) & (normal_edge < 3.2)
    crevice_zone = valid & (~emissive_protect) & (ao < 0.72)

    # Sun illumination dot product in glTF Y-up space
    L = np.array(sun_dir_yup, dtype=np.float32)
    L /= np.linalg.norm(L)
    ndl = np.sum(N * L[None, None, :], axis=-1)

    # Start K from O (preserving exact base physical light direction & structure!)
    k_srgb = o_srgb.copy()

    # 1. Sculptural painterly plane consolidation & atmospheric bounce glaze on selected ceramic/graphite facets
    #    Honors right-front sun_default (lit upper-right bevels stay brightest), while elevating shadowed fore-hub
    #    & cowl ceramic planes from flat cold CG grey-blue to cohesive warm-cool sculpted concept_art_hero brushwork!
    shadow_fac = np.clip((0.20 - ndl) / 0.58, 0.0, 1.0)
    lit_fac = np.clip((ndl - 0.06) / 0.60, 0.0, 1.0)
    term_fac = np.exp(-((ndl - 0.08) * 4.0) ** 2)

    cer_w = (ceramic_mask & solid_core).astype(np.float32)[:, :, None]
    lit_glaze = np.array([1.07, 1.02, 0.92], dtype=np.float32)[None, None, :]
    term_glaze = np.array([1.11, 0.96, 0.80], dtype=np.float32)[None, None, :]
    shad_sculpt = np.clip(0.84 + 0.30 * ao, 0.76, 1.15)[:, :, None]

    k_cer = k_srgb * (1.0 + (lit_glaze - 1.0) * lit_fac[:, :, None] * 0.55)
    k_cer = k_cer * (1.0 + (term_glaze - 1.0) * term_fac[:, :, None] * 0.55)
    # Cohesive warm-bone sculptural lift on shadowed fore-hub/cowl ceramic (preserves clean 3D facet separation!)
    warm_desat_lift = np.array([0.095, 0.088, 0.072], dtype=np.float32)[None, None, :] * (shadow_fac[:, :, None] * (ao[:, :, None] ** 1.25) * shad_sculpt)
    k_cer = k_cer * (1.0 - shadow_fac[:, :, None] * 0.12) + warm_desat_lift
    # Deep burnt-umber oil glazing strictly tucked into occluded structural crevices
    umber_depth = np.clip((0.78 - ao) / 0.45, 0.0, 1.0)[:, :, None]
    umber_tint = np.array([0.40, 0.28, 0.19], dtype=np.float32)[None, None, :]
    k_cer = k_cer * (1.0 - umber_depth * 0.50) + (k_cer * umber_tint) * (umber_depth * 0.50)
    k_srgb = k_srgb * (1.0 - cer_w) + np.clip(k_cer, 0.0, 1.0) * cer_w

    # Crisp forged-steel readability on graphite radiator wings & bearing core
    grp_w = (graphite_mask & solid_core).astype(np.float32)[:, :, None]
    k_grp = k_srgb * np.array([1.05, 1.02, 0.97], dtype=np.float32)[None, None, :]
    k_grp = k_grp * (1.0 - umber_depth * 0.40) + (k_grp * umber_tint) * (umber_depth * 0.40)
    k_srgb = k_srgb * (1.0 - grp_w) + np.clip(k_grp, 0.0, 1.0) * grp_w

    # 2. Disciplined Directional Hog-Bristle & Palette-Knife Stroke Placement (strictly PartID & depth-clipped!)
    rng = np.random.default_rng(seed)
    stroke_vis = np.zeros((H, W, 3), dtype=np.float32)
    placed_strokes = 0

    cer_pts = np.argwhere(ceramic_mask & solid_core)
    bev_pts = np.argwhere(bevel_ridge & (ceramic_mask | graphite_mask))
    grp_pts = np.argwhere(graphite_mask & solid_core)

    def place_strokes_on_anchors(
        anchors: np.ndarray,
        n_strokes: int,
        scale_rng: Tuple[float, float],
        alpha_rng: Tuple[float, float],
        tone_shift_rng: Tuple[float, float],
        warm_cool_jitter: float,
        mode: str,
    ) -> int:
        nonlocal k_srgb, stroke_vis
        if len(anchors) == 0:
            return 0
        count_ok = 0
        idx_pool = rng.choice(len(anchors), size=min(n_strokes, len(anchors)), replace=(len(anchors) < n_strokes))
        for idx in idx_pool:
            cy, cx = int(anchors[idx, 0]), int(anchors[idx, 1])
            d0 = depth[cy, cx]
            o0 = obj_id[cy, cx]
            m0 = mat_id[cy, cx]
            n0 = N[cy, cx]
            if d0 <= 0.0 or d0 > 1.0e5:
                continue

            if mode == "bevel":
                ang_rad = math.atan2(float(n0[0]), float(n0[1]) + 1e-4) + float(rng.uniform(-0.07, 0.07))
            else:
                axis_ref = np.array([0.0, 0.0, 1.0], dtype=np.float32)
                tang = axis_ref - n0 * float(np.dot(axis_ref, n0))
                if np.linalg.norm(tang) < 0.2:
                    tang = np.array([1.0, 0.0, 0.0], dtype=np.float32) - n0 * float(n0[0])
                ang_rad = math.atan2(-float(tang[1]), float(tang[0]) + 1e-4) + float(rng.uniform(-0.08, 0.08))
            ang_deg = math.degrees(ang_rad)

            st = stamps[int(rng.integers(0, len(stamps)))]
            sc = float(rng.uniform(scale_rng[0], scale_rng[1])) * (W / 1280.0)
            sh = max(4, int(st.shape[0] * sc))
            sw = max(7, int(st.shape[1] * sc))
            st_r = cv2.resize(st, (sw, sh), interpolation=cv2.INTER_AREA)

            pad = int(math.hypot(sw, sh)) + 4
            sq = np.zeros((pad, pad), dtype=np.float32)
            y0s = (pad - sh) // 2
            x0s = (pad - sw) // 2
            sq[y0s:y0s + sh, x0s:x0s + sw] = st_r
            Mrot = cv2.getRotationMatrix2D((pad * 0.5, pad * 0.5), ang_deg, 1.0)
            rot = cv2.warpAffine(sq, Mrot, (pad, pad), flags=cv2.INTER_LINEAR, borderValue=0.0)
            ys_r, xs_r = np.nonzero(rot > 0.04)
            if len(xs_r) == 0:
                continue
            ry0, ry1 = ys_r.min(), ys_r.max() + 1
            rx0, rx1 = xs_r.min(), xs_r.max() + 1
            mask = rot[ry0:ry1, rx0:rx1]
            mh, mw = mask.shape

            py0 = cy - mh // 2
            px0 = cx - mw // 2
            py1 = py0 + mh
            px1 = px0 + mw
            sy0, sx0 = max(0, -py0), max(0, -px0)
            sy1, sx1 = mh - max(0, py1 - H), mw - max(0, px1 - W)
            dy0, dx0 = max(0, py0), max(0, px0)
            dy1, dx1 = min(H, py1), min(W, px1)
            if dy1 <= dy0 or dx1 <= dx0:
                continue

            sub_m = mask[sy0:sy1, sx0:sx1]
            sub_d = depth[dy0:dy1, dx0:dx1]
            sub_o = obj_id[dy0:dy1, dx0:dx1]
            sub_mat = mat_id[dy0:dy1, dx0:dx1]
            sub_n = N[dy0:dy1, dx0:dx1]
            sub_a = alpha[dy0:dy1, dx0:dx1]

            dot_n = np.sum(sub_n * n0[None, None, :], axis=-1)
            geom_ok = (
                (sub_a > 0.35)
                & (sub_o == o0)
                & (sub_mat == m0)
                & (sub_mat != 4)
                & (np.abs(sub_d - d0) < 10.0)
                & (dot_n > (0.48 if mode == "bevel" else 0.86))
            )
            eff_a = sub_m * geom_ok.astype(np.float32) * float(rng.uniform(alpha_rng[0], alpha_rng[1]))
            if float(eff_a.max()) < 0.02:
                continue

            # Sample median local facet tone so strokes follow architectural planes cohesively (no blotches!)
            base_col = k_srgb[cy, cx].copy()
            t_shift = float(rng.uniform(tone_shift_rng[0], tone_shift_rng[1]))
            if mode == "bevel":
                if ndl[cy, cx] > 0.05:
                    paint_col = np.clip(base_col * 1.15 + np.array([0.09, 0.08, 0.05], dtype=np.float32), 0.0, 0.96)
                else:
                    paint_col = np.clip(base_col * 1.14 + np.array([0.06, 0.058, 0.052], dtype=np.float32), 0.0, 0.78)
            elif mode == "crevice":
                paint_col = np.clip(base_col * np.array([0.54, 0.42, 0.32], dtype=np.float32), 0.0, 1.0)
            else:
                wc = float(rng.uniform(-warm_cool_jitter, warm_cool_jitter))
                paint_col = np.clip(
                    base_col * (1.0 + t_shift) + np.array([wc, wc * 0.4, -wc * 0.65], dtype=np.float32),
                    0.0, 0.95,
                )

            patch = k_srgb[dy0:dy1, dx0:dx1]
            k_srgb[dy0:dy1, dx0:dx1] = patch * (1.0 - eff_a[:, :, None]) + paint_col[None, None, :] * eff_a[:, :, None]
            stroke_vis[dy0:dy1, dx0:dx1] = np.clip(
                stroke_vis[dy0:dy1, dx0:dx1] + paint_col[None, None, :] * eff_a[:, :, None] * 2.1, 0.0, 1.0
            )
            count_ok += 1
        return count_ok

    # Cohesive, disciplined architectural brushwork strictly clipped to flat facets, crisp bevels, and deep joints!
    n_cer = place_strokes_on_anchors(cer_pts, 520, (0.045, 0.115), (0.14, 0.30), (-0.045, 0.055), 0.018, "ceramic")
    n_grp = place_strokes_on_anchors(grp_pts, 320, (0.04, 0.10), (0.12, 0.28), (-0.04, 0.06), 0.014, "graphite")
    n_bev = place_strokes_on_anchors(bev_pts, 460, (0.025, 0.058), (0.20, 0.42), (0.04, 0.10), 0.014, "bevel")
    crev_pts = np.argwhere(valid & (~emissive_protect) & (ao < 0.62) & (ceramic_mask | graphite_mask))
    n_crev = place_strokes_on_anchors(crev_pts, 200, (0.025, 0.062), (0.16, 0.32), (-0.10, -0.04), 0.010, "crevice")
    placed_strokes = n_cer + n_grp + n_bev + n_crev

    # Guarantee emissive portholes/beacons remain 100% crisp and untouched
    k_srgb = np.where(emissive_protect[:, :, None], o_srgb, k_srgb)
    # Guarantee empty pixels stay exact zero
    o_premul = o_srgb * alpha[:, :, None]
    k_premul = np.clip(k_srgb, 0.0, 1.0) * alpha[:, :, None]

    # Build color-coded edit region mask provenance image
    # Blue = Ceramic planar brushwork, Cyan = Graphite louver brushwork, Yellow = Bevel dry-brush, Brown = Crevice glaze, Green = Protected emissives
    edit_mask_rgb = np.zeros((H, W, 3), dtype=np.uint8)
    edit_mask_rgb[ceramic_mask & solid_core] = (70, 140, 235)
    edit_mask_rgb[graphite_mask & solid_core] = (55, 195, 195)
    edit_mask_rgb[crevice_zone & (ceramic_mask | graphite_mask)] = (175, 105, 55)
    edit_mask_rgb[bevel_ridge & (ceramic_mask | graphite_mask)] = (245, 215, 75)
    edit_mask_rgb[emissive_protect] = (90, 235, 110)

    diff_abs = np.abs(k_premul - o_premul)
    edited_px = int((diff_abs.max(axis=2) > (2.0 / 255.0)).sum())
    valid_px = int(valid.sum())

    return {
        "k_srgb_premul": k_premul.astype(np.float32),
        "o_srgb_premul": o_premul.astype(np.float32),
        "alpha": alpha,
        "depth": depth,
        "edit_mask_rgb": edit_mask_rgb,
        "stroke_vis_u8": np.clip(np.round(stroke_vis * 255.0), 0, 255).astype(np.uint8),
        "diff_amp_u8": np.clip(np.round(diff_abs * 6.0 * 255.0), 0, 255).astype(np.uint8),
        "stats": {
            "valid_static_px": valid_px,
            "edited_px_gt2": edited_px,
            "edited_pct_of_static": round(100.0 * edited_px / max(valid_px, 1), 2),
            "strokes_placed": {
                "ceramic_planes": n_cer,
                "graphite_structure": n_grp,
                "bevel_drybrush": n_bev,
                "crevice_umber_glaze": n_crev,
                "total": placed_strokes,
            },
            "mean_abs_diff_u8_on_static": round(float(diff_abs[valid].mean() * 255.0), 3) if valid_px > 0 else 0.0,
            "emissive_protected_px": int(emissive_protect.sum()),
        },
    }


def save_static_k_provenance(
    o_exr_path: Path,
    k_exr_path: Path,
    planet_rgb: np.ndarray,
    out_dir: Path,
    stamps: List[np.ndarray],
    exposure: float = 1.00,
) -> Dict:
    """
    Create and save the full K static provenance pack:
      - O before (original station_v1 Cycles render)
      - K_uv intermediate (UV-bound oil-impasto Cycles render)
      - K_static final (K_uv + localized 2.5D bristle-stamp artistic overpaint)
      - Edit region mask, placed stroke map, amplified diff, and provenance comparison board!
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    o_exr = load_multilayer_exr(o_exr_path)
    k_uv_exr = load_multilayer_exr(k_exr_path)

    res = overpaint_static_exr(k_uv_exr, stamps=stamps, exposure=exposure)

    # Also compute O_before premul for clean comparison against K_final
    a = o_exr["alpha"]
    safe_a = np.maximum(a, 1e-5)[:, :, None]
    o_srgb = linear_to_srgb(aces_tonemap(np.where(a[:, :, None] > 1e-5, o_exr["rgb_premul"] / safe_a, 0.0), exposure=exposure))
    o_premul = o_srgb * a[:, :, None]

    bg = planet_rgb.astype(np.float32) / 255.0
    im_o_before = np.clip(np.round((o_premul + bg * (1.0 - a[:, :, None])) * 255.0), 0, 255).astype(np.uint8)
    im_k_after = np.clip(np.round((res["k_srgb_premul"] + bg * (1.0 - a[:, :, None])) * 255.0), 0, 255).astype(np.uint8)
    diff_o_to_k = np.clip(np.round(np.abs(res["k_srgb_premul"] - o_premul) * 5.0 * 255.0), 0, 255).astype(np.uint8)

    # Save lossless PNG RGBA of K_static (straight RGB + exact alpha) for player & compositor
    k_straight = np.where(a[:, :, None] > 1e-5, res["k_srgb_premul"] / safe_a, 0.0)
    k_rgba_u8 = np.dstack([
        np.clip(np.round(k_straight * 255.0), 0, 255).astype(np.uint8),
        np.clip(np.round(a * 255.0), 0, 255).astype(np.uint8),
    ])

    Image.fromarray(im_o_before, "RGB").save(out_dir / "k_static_o_before.png")
    Image.fromarray(res["edit_mask_rgb"], "RGB").save(out_dir / "k_static_edit_mask.png")
    Image.fromarray(res["stroke_vis_u8"], "RGB").save(out_dir / "k_static_stroke_overlay.png")
    Image.fromarray(im_k_after, "RGB").save(out_dir / "k_static_k_after.png")
    Image.fromarray(diff_o_to_k, "RGB").save(out_dir / "k_static_diff_o_to_k_5x.png")
    Image.fromarray(k_rgba_u8, "RGBA").save(out_dir / "k_static_layer_rgba.png")

    # Build a crisp provenance board (2x3)
    tiles = [
        ("1. O Before (Cycles Original PBR, Dynamic OFF)", Image.fromarray(im_o_before)),
        ("2. Selected Edit Regions Mask (Blue=Ceramic, Cyan=Graphite, Yel=Bevel, Brn=Crevice, Grn=Emissive Protect)", Image.fromarray(res["edit_mask_rgb"])),
        ("3. Placed Directional Oil-Bristle & Knife Strokes", Image.fromarray(res["stroke_vis_u8"])),
        ("4. K After (UV Impasto + Localized Static Overpaint)", Image.fromarray(im_k_after)),
        ("5. Amplified 5x Diff (O -> K, Zero Silhouette Bleed)", Image.fromarray(diff_o_to_k)),
        ("6. Real Oil Impasto & Bristle Sources", Image.open(PAINT_SRC / "impasto_ceramic_sheet.jpg")),
    ]
    cw, ch, pad, hdr, lbl = 420, 236, 12, 34, 24
    W = pad + 3 * (cw + pad)
    H = hdr + pad + 2 * (ch + lbl + pad)
    board = Image.new("RGB", (W, H), (10, 14, 24))
    draw = ImageDraw.Draw(board)
    draw.text((pad, 9), "H3 Step 3: Genuine K Overpaint Provenance (Before O | Edit Mask | Placed Strokes | After K | 5x Diff | Paint Source)", fill=(238, 228, 210))
    for i, (t, im) in enumerate(tiles):
        r, c = divmod(i, 3)
        x = pad + c * (cw + pad)
        y = hdr + pad + r * (ch + lbl + pad)
        board.paste(im.convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS), (x, y))
        draw.rectangle([x, y, x + cw - 1, y + ch - 1], outline=(76, 88, 112), width=1)
        draw.text((x + 4, y + ch + 4), t[:64], fill=(215, 222, 236))
    board.save(H3_DIR / "deliverables" / "board_k_overpaint_provenance.png")

    (out_dir / "k_static_stats.json").write_text(json.dumps(res["stats"], indent=2, ensure_ascii=False), encoding="utf-8")
    return res["stats"]


if __name__ == "__main__":
    print("paint_k_static.py ready.")
