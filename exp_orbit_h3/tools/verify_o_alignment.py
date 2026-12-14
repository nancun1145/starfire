#!/usr/bin/env python3
"""
Step 2 Verification: Quantitatively measure projection residual, silhouette IoU,
contour/edge Chamfer distance, docking interface & ochre-sector alignment between
real-time P and Blender Cycles offline O at 1280x720 and 1920x1080,
inspect dynamic-OFF underlying completion, export AOV diagnostic boards,
and document deliberate negative conversion bug examples.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt

from compose_layers import (
    aces_tonemap,
    compose_layers_depth_sorted,
    export_aov_preview_pngs,
    linear_to_srgb_u8,
    load_multilayer_exr,
)

TOOLS_DIR = Path(__file__).resolve().parent
H3_DIR = TOOLS_DIR.parent
P_DIR = H3_DIR / "renders" / "p_baseline"
O_ALIGN_DIR = H3_DIR / "renders" / "o_align"
PLANET_DIR = H3_DIR / "renders" / "planet_plates"
DELIV_DIR = H3_DIR / "deliverables"


def compute_mask_alignment(alpha_p: np.ndarray, alpha_o: np.ndarray, thresh: float = 0.5) -> Dict:
    mp = alpha_p >= thresh
    mo = alpha_o >= thresh
    inter = int((mp & mo).sum())
    union = int((mp | mo).sum())
    iou = inter / max(union, 1)

    # Boundary / contour pixels via morphological gradient
    k3 = np.ones((3, 3), dtype=np.uint8)
    ep = cv2.morphologyEx(mp.astype(np.uint8), cv2.MORPH_GRADIENT, k3) > 0
    eo = cv2.morphologyEx(mo.astype(np.uint8), cv2.MORPH_GRADIENT, k3) > 0

    dt_p = distance_transform_edt(~ep)
    dt_o = distance_transform_edt(~eo)
    d_o_to_p = dt_p[eo] if eo.any() else np.array([0.0])
    d_p_to_o = dt_o[ep] if ep.any() else np.array([0.0])
    sym_dist = np.concatenate([d_o_to_p, d_p_to_o])

    # Centroid shift in pixels
    def centroid(m):
        ys, xs = np.nonzero(m)
        if len(xs) == 0:
            return (0.0, 0.0)
        return (float(xs.mean()), float(ys.mean()))

    cp = centroid(mp)
    co = centroid(mo)
    dx, dy = co[0] - cp[0], co[1] - cp[1]

    return {
        "p_area_px": int(mp.sum()),
        "o_area_px": int(mo.sum()),
        "intersection_px": inter,
        "union_px": union,
        "silhouette_iou": round(float(iou), 5),
        "centroid_shift_px": [round(dx, 3), round(dy, 3)],
        "centroid_residual_px": round(float(np.hypot(dx, dy)), 3),
        "contour_mean_err_px": round(float(sym_dist.mean()), 3),
        "contour_p95_err_px": round(float(np.percentile(sym_dist, 95)), 3),
        "contour_max_err_px": round(float(sym_dist.max()), 3),
    }


def make_overlay(alpha_p: np.ndarray, alpha_o: np.ndarray) -> Image.Image:
    """Green = exact overlap, Red = P only, Blue = O only."""
    mp = (alpha_p >= 0.5)
    mo = (alpha_o >= 0.5)
    h, w = mp.shape
    vis = np.zeros((h, w, 3), dtype=np.uint8)
    vis[:, :] = (12, 16, 26)
    vis[mp & mo] = (70, 215, 130)     # Exact overlap: green
    vis[mp & ~mo] = (245, 70, 70)     # P only: red
    vis[~mp & mo] = (75, 145, 255)    # O only: blue
    return Image.fromarray(vis, "RGB")


def make_board(tiles: List[Tuple[str, Image.Image]], cols: int, cw: int, ch: int, title: str) -> Image.Image:
    rows = (len(tiles) + cols - 1) // cols
    pad, hdr, lbl = 12, 34, 24
    W = pad + cols * (cw + pad)
    H = hdr + pad + rows * (ch + lbl + pad)
    board = Image.new("RGB", (W, H), (10, 14, 24))
    draw = ImageDraw.Draw(board)
    draw.text((pad, 9), title, fill=(238, 228, 210))
    for i, (text, im) in enumerate(tiles):
        r, c = divmod(i, cols)
        x = pad + c * (cw + pad)
        y = hdr + pad + r * (ch + lbl + pad)
        board.paste(im.convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS), (x, y))
        draw.rectangle([x, y, x + cw - 1, y + ch - 1], outline=(76, 88, 112), width=1)
        draw.text((x + 4, y + ch + 4), text, fill=(215, 222, 236))
    return board


def exr_over_planet(exr_data: Dict, planet_rgb: np.ndarray, exposure: float = 1.00) -> Image.Image:
    comp, _ = compose_layers_depth_sorted(
        planet_rgb,
        [{
            "name": "exr",
            "rgb_premul": exr_data["rgb_premul"],
            "alpha": exr_data["alpha"],
            "depth": exr_data["depth"],
            "opacity": 1.0,
        }],
        exposure=exposure,
    )
    return Image.fromarray(comp, "RGB")


def main() -> None:
    DELIV_DIR.mkdir(parents=True, exist_ok=True)
    report: Dict = {"alignment_metrics": {}, "negative_conversion_bugs": {}, "layer_recompose_check": {}}

    # 1. Measure alignment across 720p & 1080p, Cam A & B, fixed / ring / shuttle / full
    cases = [
        ("camera_A_fixed_720p", "p_camera_A_fixed_720p.png", "o_camera_A_fixed_720p.exr"),
        ("camera_A_fixed_1080p", "p_camera_A_fixed_1080p.png", "o_camera_A_fixed_1080p.exr"),
        ("camera_B_fixed_720p", "p_camera_B_fixed_720p.png", "o_camera_B_fixed_720p.exr"),
        ("camera_B_fixed_1080p", "p_camera_B_fixed_1080p.png", "o_camera_B_fixed_1080p.exr"),
        ("camera_A_full_t0.0_720p", "p_camera_A_full_t0.0_720p.png", "o_camera_A_full_t0.0_720p.exr"),
        ("camera_A_full_t3.5_720p", "p_camera_A_full_t3.5_720p.png", "o_camera_A_full_t3.5_720p.exr"),
        ("camera_A_full_t3.5_1080p", "p_camera_A_full_t3.5_1080p.png", "o_camera_A_full_t3.5_1080p.exr"),
        ("camera_A_full_t7.8_720p", "p_camera_A_full_t7.8_720p.png", "o_camera_A_full_t7.8_720p.exr"),
        ("camera_B_full_t3.5_720p", "p_camera_B_full_t3.5_720p.png", "o_camera_B_full_t3.5_720p.exr"),
        ("camera_A_ring_t7.8_720p", "p_camera_A_ring_t7.8_720p.png", "o_camera_A_ring_t7.8_720p.exr"),
        ("camera_A_shuttle_t7.8_720p", "p_camera_A_shuttle_t7.8_720p.png", "o_camera_A_shuttle_t7.8_720p.exr"),
    ]

    overlays = {}
    for key, p_name, o_name in cases:
        p_path = P_DIR / "align_masks" / p_name
        o_path = O_ALIGN_DIR / o_name
        if not p_path.exists() or not o_path.exists():
            print(f"Skipping missing {key}: {p_path.exists()} / {o_path.exists()}")
            continue
        p_rgba = np.asarray(Image.open(p_path).convert("RGBA"), dtype=np.float32) / 255.0
        o_exr = load_multilayer_exr(o_path)
        m = compute_mask_alignment(p_rgba[:, :, 3], o_exr["alpha"])
        report["alignment_metrics"][key] = m
        print(f"  [ALIGN] {key:28s}: IoU={m['silhouette_iou']:.5f}, centroid={m['centroid_residual_px']:.3f}px, contour_mean={m['contour_mean_err_px']:.3f}px, p95={m['contour_p95_err_px']:.3f}px")
        overlays[key] = make_overlay(p_rgba[:, :, 3], o_exr["alpha"])

    # Also measure Ochre maintenance sector specifically at t=0.0s & t=7.8s (Material ID == 3 in O vs high-chroma ochre in P)
    for t_lbl in ["0.0", "7.8"]:
        p_path = P_DIR / "align_masks" / f"p_camera_A_full_t{t_lbl}_720p.png"
        o_path = O_ALIGN_DIR / f"o_camera_A_full_t{t_lbl}_720p.exr"
        if p_path.exists() and o_path.exists():
            p_rgba = np.asarray(Image.open(p_path).convert("RGBA"), dtype=np.float32) / 255.0
            o_exr = load_multilayer_exr(o_path)
            # Ochre mask in P: R > 0.35, R - B > 0.22, G > 0.22, alpha > 0.5
            och_p = ((p_rgba[:, :, 3] > 0.5) & (p_rgba[:, :, 0] > 0.32) &
                     ((p_rgba[:, :, 0] - p_rgba[:, :, 2]) > 0.18) & (p_rgba[:, :, 1] > 0.18)).astype(np.float32)
            # Ochre mask in O: material_id == 3 (rounded) and alpha > 0.5
            och_o = ((o_exr["alpha"] > 0.5) & (np.round(o_exr["material_id"]) == 3)).astype(np.float32)
            m_och = compute_mask_alignment(och_p, och_o)
            report["alignment_metrics"][f"ochre_sector_t{t_lbl}_720p"] = m_och
            print(f"  [OCHRE] t={t_lbl}s: IoU={m_och['silhouette_iou']:.5f}, centroid={m_och['centroid_residual_px']:.3f}px, contour_mean={m_och['contour_mean_err_px']:.3f}px")

    # 2. Quantify deliberate negative conversion bugs (vs P Cam A t=3.5s 720p)
    p_ref_t35 = np.asarray(Image.open(P_DIR / "align_masks" / "p_camera_A_full_t3.5_720p.png").convert("RGBA"), dtype=np.float32) / 255.0
    planet_720 = np.asarray(Image.open(PLANET_DIR / "planet_camera_A_default_land_720p.png").convert("RGB"))

    neg_fov_exr = load_multilayer_exr(O_ALIGN_DIR / "neg_bug_horizontal_35mm_fov_720p.exr")
    m_neg_fov = compute_mask_alignment(p_ref_t35[:, :, 3], neg_fov_exr["alpha"])
    report["negative_conversion_bugs"]["horizontal_35mm_fov_mismatch"] = m_neg_fov
    print(f"  [NEG-BUG 1: Horiz 35mm FOV] IoU={m_neg_fov['silhouette_iou']:.5f}, contour_mean={m_neg_fov['contour_mean_err_px']:.2f}px, max={m_neg_fov['contour_max_err_px']:.2f}px")

    neg_axis_exr = load_multilayer_exr(O_ALIGN_DIR / "neg_bug_yup_zup_cowl_sun_720p.exr")
    m_neg_axis = compute_mask_alignment(p_ref_t35[:, :, 3], neg_axis_exr["alpha"])
    report["negative_conversion_bugs"]["yup_zup_cowl_and_sun_axis_bug"] = m_neg_axis
    print(f"  [NEG-BUG 2: Y-up/Z-up Axis] IoU={m_neg_axis['silhouette_iou']:.5f}, contour_mean={m_neg_axis['contour_mean_err_px']:.2f}px, max={m_neg_axis['contour_max_err_px']:.2f}px")

    # 3. Verify separated-layer recompose vs single-pass full O at t=7.8s (ochre crossing fore hub + shuttle in bore!)
    exr_full_78 = load_multilayer_exr(O_ALIGN_DIR / "o_camera_A_full_t7.8_720p.exr")
    exr_aft_78 = load_multilayer_exr(O_ALIGN_DIR / "o_camera_A_fixed_aft_t7.8_720p.exr")
    exr_cowl_78 = load_multilayer_exr(O_ALIGN_DIR / "o_camera_A_fixed_cowl_t7.8_720p.exr")
    exr_ring_78 = load_multilayer_exr(O_ALIGN_DIR / "o_camera_A_ring_t7.8_720p.exr")
    exr_sh_78 = load_multilayer_exr(O_ALIGN_DIR / "o_camera_A_shuttle_t7.8_720p.exr")

    im_o_full_78 = exr_over_planet(exr_full_78, planet_720, exposure=1.00)
    recomp_78, _ = compose_layers_depth_sorted(
        planet_720,
        [
            {"name": "fixed_aft", "rgb_premul": exr_aft_78["rgb_premul"], "alpha": exr_aft_78["alpha"], "depth": exr_aft_78["depth"]},
            {"name": "fixed_cowl", "rgb_premul": exr_cowl_78["rgb_premul"], "alpha": exr_cowl_78["alpha"], "depth": exr_cowl_78["depth"]},
            {"name": "ring", "rgb_premul": exr_ring_78["rgb_premul"], "alpha": exr_ring_78["alpha"], "depth": exr_ring_78["depth"]},
            {"name": "shuttle", "rgb_premul": exr_sh_78["rgb_premul"], "alpha": exr_sh_78["alpha"], "depth": exr_sh_78["depth"]},
        ],
        exposure=1.00,
    )
    im_recomp_78 = Image.fromarray(recomp_78, "RGB")
    diff_rc = np.abs(np.asarray(im_o_full_78, dtype=np.int16) - np.asarray(im_recomp_78, dtype=np.int16))
    report["layer_recompose_check"]["t7.8_4layer_vs_singlepass_mae"] = round(float(diff_rc.mean()), 4)
    report["layer_recompose_check"]["t7.8_4layer_vs_singlepass_changed_gt8_pct"] = round(100.0 * float((diff_rc.max(axis=2) > 8).mean()), 4)
    print("  [RECOMPOSE vs FULL O t=7.8s]:", report["layer_recompose_check"])

    # 4. Export AOV pass preview board at t=7.8s (Linear Beauty, Coverage/Alpha, Depth, Normal Y-up, PartID, Motion Vector)
    aov_dir = O_ALIGN_DIR / "aov_previews"
    export_aov_preview_pngs(exr_full_78, aov_dir / "t7.8_full", exposure=1.00)
    exr_fixed_720 = load_multilayer_exr(O_ALIGN_DIR / "o_camera_A_fixed_720p.exr")
    im_fixed_complete = exr_over_planet(exr_fixed_720, planet_720, exposure=1.00)
    im_fixed_complete.save(DELIV_DIR / "o_fixed_dynamic_off_completion_720p.png")

    aov_tiles = [
        ("1. Linear Beauty -> ACES (t=7.8s)", im_o_full_78),
        ("2. Coverage / Premul Alpha", Image.open(aov_dir / "t7.8_full_coverage_alpha.png")),
        ("3. Camera Depth (Metric Z)", Image.open(aov_dir / "t7.8_full_depth.png")),
        ("4. World Normal (glTF Y-up)", Image.open(aov_dir / "t7.8_full_normal_yup.png")),
        ("5. Part ID + Obj/Mat ID AOV", Image.open(aov_dir / "t7.8_full_part_id.png")),
        ("6. 2D Motion Vectors (Vector Pass)", Image.open(aov_dir / "t7.8_full_motion_vector.png")),
        ("7. Fixed Layer Only (Dynamic OFF Completion)", im_fixed_complete),
        ("8. 4-Layer Depth-Sorted Recompose (t=7.8s)", im_recomp_78),
    ]
    make_board(
        aov_tiles, cols=4, cw=420, ch=236,
        title="H3 Offline Render O: All Required Multi-Layer EXR Passes, Dynamic-OFF Underlying Completion & Depth-Sorted Recompose",
    ).save(DELIV_DIR / "board_o_aov_passes_and_layers.png")

    # 5. Alignment & Negative Conversion Bugs Comparison Board
    exr_o_t35 = load_multilayer_exr(O_ALIGN_DIR / "o_camera_A_full_t3.5_720p.exr")
    im_o_t35 = exr_over_planet(exr_o_t35, planet_720, exposure=1.00)
    im_p_t35 = Image.open(P_DIR / "keyframes" / "p_camA_default_t3.5_720p.png")
    im_neg_fov = exr_over_planet(neg_fov_exr, planet_720, exposure=1.00)
    im_neg_axis = exr_over_planet(neg_axis_exr, planet_720, exposure=1.00)

    align_tiles = [
        ("P Real-Time Baseline (Cam A t=3.5s)", im_p_t35),
        ("O Blender Cycles Exact Match (Cam A t=3.5s)", im_o_t35),
        (f"Cam A Align Overlay (IoU={report['alignment_metrics']['camera_A_full_t3.5_720p']['silhouette_iou']:.4f}, Err={report['alignment_metrics']['camera_A_full_t3.5_720p']['contour_mean_err_px']:.2f}px)", overlays["camera_A_full_t3.5_720p"]),
        (f"Cam B Align Overlay (IoU={report['alignment_metrics']['camera_B_full_t3.5_720p']['silhouette_iou']:.4f}, Err={report['alignment_metrics']['camera_B_full_t3.5_720p']['contour_mean_err_px']:.2f}px)", overlays["camera_B_full_t3.5_720p"]),
        (f"NEG-1: Horizontal 35mm Sensor Bug (IoU={m_neg_fov['silhouette_iou']:.4f})", im_neg_fov),
        ("NEG-1 Overlay vs P (Red=P, Blue=Wrong FOV O)", make_overlay(p_ref_t35[:, :, 3], neg_fov_exr["alpha"])),
        (f"NEG-2: Y-up/Z-up Cowl & Sun Bug (IoU={m_neg_axis['silhouette_iou']:.4f})", im_neg_axis),
        ("NEG-2 Overlay vs P (Cowl Floats +Y, Wrong Sun)", make_overlay(p_ref_t35[:, :, 3], neg_axis_exr["alpha"])),
    ]
    make_board(
        align_tiles, cols=4, cw=420, ch=236,
        title="H3 Step 2: glTF <-> Blender Axis/FOV/Sun Alignment Verification & Preserved Negative Conversion Bugs",
    ).save(DELIV_DIR / "board_o_alignment_and_negatives.png")

    out_json = O_ALIGN_DIR / "o_alignment_report.json"
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Alignment & AOV verification complete! Saved to {out_json}")


if __name__ == "__main__":
    main()
