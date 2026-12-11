#!/usr/bin/env python3
"""
Starfire WB2 Pipeline — Automated Whitebox-to-Painting Alignment & Shift Gate.

Data-driven, era-agnostic alignment validator comparing NB3 painted keyframes
against Blender 4.0 whitebox clay renders and zero-AA Object-ID / depth maps.
Checks global shift and per-landmark contour alignment error (<= 4.0 px gate),
exports a 200% inspection overlay board, and optionally performs localized
smooth displacement alignment for minor landmark drift.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def to_gray_bt601(rgb: np.ndarray) -> np.ndarray:
    f = rgb.astype(np.float64)
    return 0.299 * f[:, :, 0] + 0.587 * f[:, :, 1] + 0.114 * f[:, :, 2]


def box_blur(gray: np.ndarray, passes: int = 1) -> np.ndarray:
    out = gray.astype(np.float64, copy=True)
    for _ in range(max(0, passes)):
        out = cv2.blur(out, (3, 3), borderType=cv2.BORDER_REPLICATE)
    return out


def sobel_mag(gray: np.ndarray) -> np.ndarray:
    gx = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3, borderType=cv2.BORDER_REPLICATE)
    gy = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3, borderType=cv2.BORDER_REPLICATE)
    return np.hypot(gx, gy)


def phase_corr_shift(ref: np.ndarray, mov: np.ndarray) -> Tuple[float, float, float]:
    """Hanning-windowed normalized cross-power spectrum sub-pixel shift (dx, dy, peak)."""
    h, w = ref.shape
    if h < 16 or w < 16:
        return 0.0, 0.0, 0.0
    wy = np.hanning(h)[:, None]
    wx = np.hanning(w)[None, :]
    win = wy * wx
    a = (ref.astype(np.float64) - float(ref.mean())) * win
    b = (mov.astype(np.float64) - float(mov.mean())) * win
    fa = np.fft.rfft2(a)
    fb = np.fft.rfft2(b)
    cps = fa * np.conj(fb)
    denom = np.maximum(np.abs(cps), 1e-12)
    corr = np.fft.irfft2(cps / denom, s=(h, w))
    iy, ix = np.unravel_index(int(np.argmax(corr)), corr.shape)
    peak = float(corr[iy, ix])

    def _parabola(v_m: float, v_0: float, v_p: float) -> float:
        d = v_m - 2.0 * v_0 + v_p
        if abs(d) < 1e-12:
            return 0.0
        return float(np.clip(0.5 * (v_m - v_p) / d, -0.5, 0.5))

    sy = _parabola(corr[(iy - 1) % h, ix], corr[iy, ix], corr[(iy + 1) % h, ix])
    sx = _parabola(corr[iy, (ix - 1) % w], corr[iy, ix], corr[iy, (ix + 1) % w])

    dy = float(iy if iy <= h // 2 else iy - h) + sy
    dx = float(ix if ix <= w // 2 else ix - w) + sx
    # Convention: shift of mov relative to ref
    return -dx, -dy, peak


def chebyshev_dist_to_mask(mask: np.ndarray, max_r: int = 28) -> np.ndarray:
    """Exact Chebyshev (L_inf) distance to True pixels in mask, capped at max_r + 1."""
    dist = np.full(mask.shape, float(max_r + 1), dtype=np.float32)
    cur = mask.astype(bool, copy=True)
    dist[cur] = 0.0
    kernel = np.ones((3, 3), dtype=np.uint8)
    cur_u8 = cur.astype(np.uint8)
    for r in range(1, max_r + 1):
        nxt_u8 = cv2.dilate(cur_u8, kernel, iterations=1)
        newly = (nxt_u8 > 0) & (cur_u8 == 0)
        dist[newly] = float(r)
        cur_u8 = nxt_u8
        if not newly.any():
            break
    return dist


def object_id_boundary(oid: np.ndarray, class_ids: Optional[List[int]] = None) -> np.ndarray:
    """Extract 1px contour pixels where specified Object-IDs meet other IDs."""
    if class_ids is not None:
        m = np.isin(oid, class_ids)
        edge = (
            (m != np.roll(m, 1, axis=1))
            | (m != np.roll(m, -1, axis=1))
            | (m != np.roll(m, 1, axis=0))
            | (m != np.roll(m, -1, axis=0))
        ) & m
    else:
        edge = (oid != np.roll(oid, 1, axis=1)) | (oid != np.roll(oid, 1, axis=0))
    edge[0, :] = False
    edge[-1, :] = False
    edge[:, 0] = False
    edge[:, -1] = False
    return edge


def evaluate_alignment(
    painting_rgb: np.ndarray,
    whitebox_rgb: np.ndarray,
    obj_id: Optional[np.ndarray],
    landmarks: List[Dict[str, Any]],
    max_error_px: float = 4.0,
) -> Dict[str, Any]:
    h, w, _ = whitebox_rgb.shape
    if painting_rgb.shape[:2] != (h, w):
        painting_rgb = cv2.resize(painting_rgb, (w, h), interpolation=cv2.INTER_LANCZOS4)

    wb_gray = box_blur(to_gray_bt601(whitebox_rgb), passes=1)
    gen_gray = box_blur(to_gray_bt601(painting_rgb), passes=2)
    wb_grad = sobel_mag(wb_gray)
    gen_grad = sobel_mag(gen_gray)

    global_dx, global_dy, global_peak = phase_corr_shift(wb_grad, gen_grad)

    gen_thresh = float(np.percentile(gen_grad, 88))
    gen_strong = gen_grad >= gen_thresh
    gen_dist = chebyshev_dist_to_mask(gen_strong, max_r=28)

    wb_strong = wb_grad >= float(np.percentile(wb_grad, 92))
    overall_dists = gen_dist[wb_strong]
    overall_median = float(np.median(overall_dists)) if overall_dists.size else 0.0
    overall_mean = float(np.mean(overall_dists)) if overall_dists.size else 0.0
    overall_r4 = float((overall_dists <= 4.0).mean() * 100.0) if overall_dists.size else 100.0

    landmark_results: List[Dict[str, Any]] = []
    all_passed = True

    for lm in landmarks:
        name = lm["name"]
        ids = lm.get("objectIds", [])
        if obj_id is None or not ids:
            continue
        mask = np.isin(obj_id, ids)
        px_count = int(mask.sum())
        if px_count < 20:
            landmark_results.append({
                "name": name,
                "objectIds": ids,
                "pixelCount": px_count,
                "skipped": True,
                "passed": True,
            })
            continue

        edge = object_id_boundary(obj_id, ids)
        ys, xs = np.where(mask)
        x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
        pad = 28
        rx0, ry0 = max(0, x0 - pad), max(0, y0 - pad)
        rx1, ry1 = min(w, x1 + pad + 1), min(h, y1 + pad + 1)

        # Local shift on structural edge gradients (masked around landmark)
        local_dx, local_dy, local_peak = phase_corr_shift(
            wb_grad[ry0:ry1, rx0:rx1], gen_grad[ry0:ry1, rx0:rx1]
        )
        # Also evaluate edge distance on local strong painting edges (percentile within ROI)
        roi_gen_grad = gen_grad[ry0:ry1, rx0:rx1]
        roi_strong = roi_gen_grad >= float(np.percentile(roi_gen_grad, 86))
        roi_dist = chebyshev_dist_to_mask(roi_strong, max_r=28)
        edge_roi = edge[ry0:ry1, rx0:rx1]
        dists = roi_dist[edge_roi]

        med_d = float(np.median(dists)) if dists.size else 0.0
        mean_d = float(np.mean(dists)) if dists.size else 0.0
        r4 = float((dists <= 4.0).mean() * 100.0) if dists.size else 100.0
        r8 = float((dists <= 8.0).mean() * 100.0) if dists.size else 100.0
        shift_mag = float(np.hypot(local_dx, local_dy))

        # Gate: median contour distance <= max_error_px AND local rigid shift <= max_error_px * 1.5
        passed = (med_d <= max_error_px) and (shift_mag <= max(max_error_px, 4.0) * 1.5)
        if not passed:
            all_passed = False

        landmark_results.append({
            "name": name,
            "objectIds": ids,
            "pixelCount": px_count,
            "bbox": [x0, y0, x1, y1],
            "medianEdgeDistPx": round(med_d, 2),
            "meanEdgeDistPx": round(mean_d, 2),
            "recallWithin4pxPct": round(r4, 1),
            "recallWithin8pxPct": round(r8, 1),
            "localShiftPx": [round(local_dx, 2), round(local_dy, 2)],
            "localShiftMagPx": round(shift_mag, 2),
            "localPeak": round(local_peak, 4),
            "passed": bool(passed),
        })

    return {
        "resolution": [w, h],
        "maxErrorPxGate": max_error_px,
        "globalShiftPx": [round(global_dx, 2), round(global_dy, 2)],
        "globalShiftMagPx": round(float(np.hypot(global_dx, global_dy)), 2),
        "globalPeak": round(global_peak, 4),
        "overallMedianEdgeDistPx": round(overall_median, 2),
        "overallMeanEdgeDistPx": round(overall_mean, 2),
        "overallRecall4pxPct": round(overall_r4, 1),
        "landmarks": landmark_results,
        "passed": bool(all_passed),
    }


def apply_smooth_shift_correction(
    painting_rgb: np.ndarray,
    report: Dict[str, Any],
    obj_id: Optional[np.ndarray],
    max_warp_px: float = 16.0,
) -> np.ndarray:
    """Apply global sub-pixel shift + localized Gaussian-blended landmark shift correction."""
    h, w, _ = painting_rgb.shape
    gx, gy = report["globalShiftPx"]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx_field = np.full((h, w), float(np.clip(gx, -max_warp_px, max_warp_px)), dtype=np.float32)
    dy_field = np.full((h, w), float(np.clip(gy, -max_warp_px, max_warp_px)), dtype=np.float32)

    if obj_id is not None:
        for lm in report.get("landmarks", []):
            if lm.get("skipped"):
                continue
            lx, ly = lm["localShiftPx"]
            res_x = float(np.clip(lx - gx, -max_warp_px, max_warp_px))
            res_y = float(np.clip(ly - gy, -max_warp_px, max_warp_px))
            if np.hypot(res_x, res_y) < 1.25:
                continue
            mask = np.isin(obj_id, lm["objectIds"]).astype(np.float32)
            mask = cv2.dilate(mask, np.ones((11, 11), np.uint8), iterations=1)
            weight = cv2.GaussianBlur(mask, (0, 0), 18.0, borderType=cv2.BORDER_REPLICATE)
            dx_field += res_x * weight
            dy_field += res_y * weight

    map_x = np.clip(xx + dx_field, 0, w - 1)
    map_y = np.clip(yy + dy_field, 0, h - 1)
    warped = cv2.remap(
        painting_rgb,
        map_x,
        map_y,
        interpolation=cv2.INTER_LANCZOS4,
        borderMode=cv2.BORDER_REPLICATE,
    )
    return warped


def build_alignment_board(
    painting_rgb: np.ndarray,
    obj_id: Optional[np.ndarray],
    report: Dict[str, Any],
    out_path: Path,
    title: str = "WB2 Alignment Gate",
) -> None:
    h, w, _ = painting_rgb.shape
    ov = painting_rgb.copy()
    palette = [
        (255, 224, 64),
        (72, 240, 255),
        (255, 96, 196),
        (92, 255, 148),
        (255, 148, 64),
        (168, 132, 255),
    ]
    if obj_id is not None:
        for idx, lm in enumerate(report.get("landmarks", [])):
            if lm.get("skipped"):
                continue
            edge = object_id_boundary(obj_id, lm["objectIds"])
            edge_thick = cv2.dilate(edge.astype(np.uint8), np.ones((2, 2), np.uint8)) > 0
            ov[edge_thick] = palette[idx % len(palette)]

    # Top overview + bottom row of 200% NEAREST landmark crops
    valid_lms = [lm for lm in report.get("landmarks", []) if not lm.get("skipped")]
    n_crops = min(len(valid_lms), 4)
    crop_w, crop_h = 320, 240
    header_h = 56
    ov_scale = min(1.0, 1280.0 / w)
    ov_w, ov_h = int(round(w * ov_scale)), int(round(h * ov_scale))
    board_w = max(ov_w + 32, n_crops * (crop_w + 16) + 16)
    board_h = header_h + ov_h + (crop_h + 64 if n_crops > 0 else 20) + 24

    board = Image.new("RGB", (board_w, board_h), (14, 17, 24))
    draw = ImageDraw.Draw(board)
    status = "PASS" if report["passed"] else "FAIL"
    col_status = (72, 232, 136) if report["passed"] else (255, 92, 92)
    draw.text((16, 12), f"{title}  [{status}]", fill=col_status)
    draw.text(
        (16, 32),
        f"Global shift=({report['globalShiftPx'][0]:+.2f}, {report['globalShiftPx'][1]:+.2f})px | "
        f"Overall MedDist={report['overallMedianEdgeDistPx']:.2f}px | <=4px={report['overallRecall4pxPct']:.1f}%",
        fill=(210, 220, 235),
    )

    ov_img = Image.fromarray(ov, mode="RGB").resize((ov_w, ov_h), Image.Resampling.LANCZOS)
    board.paste(ov_img, (16, header_h))

    if n_crops > 0:
        cy0 = header_h + ov_h + 16
        for idx, lm in enumerate(valid_lms[:n_crops]):
            x0, y0, x1, y1 = lm["bbox"]
            cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
            src_w, src_h = crop_w // 2, crop_h // 2
            sx0 = int(np.clip(cx - src_w // 2, 0, max(0, w - src_w)))
            sy0 = int(np.clip(cy - src_h // 2, 0, max(0, h - src_h)))
            patch = ov[sy0 : sy0 + src_h, sx0 : sx0 + src_w]
            zoom = Image.fromarray(patch, mode="RGB").resize(
                (patch.shape[1] * 2, patch.shape[0] * 2), Image.Resampling.NEAREST
            )
            px = 16 + idx * (crop_w + 16)
            board.paste(zoom, (px, cy0))
            st_col = (72, 232, 136) if lm["passed"] else (255, 92, 92)
            draw.rectangle([px, cy0, px + zoom.width - 1, cy0 + zoom.height - 1], outline=st_col, width=2)
            draw.text(
                (px, cy0 + crop_h + 6),
                f"{lm['name']} ({'PASS' if lm['passed'] else 'FAIL'})",
                fill=st_col,
            )
            draw.text(
                (px, cy0 + crop_h + 24),
                f"Med={lm['medianEdgeDistPx']:.2f}px | Shift=({lm['localShiftPx'][0]:+.1f},{lm['localShiftPx'][1]:+.1f})",
                fill=(200, 212, 228),
            )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    board.save(out_path, compress_level=6)


def main() -> int:
    ap = argparse.ArgumentParser(description="WB2 Whitebox-to-Painting Alignment Gate")
    ap.add_argument("--painting", required=True, help="Path to NB3 painted RGB image")
    ap.add_argument("--whitebox", required=True, help="Path to Blender whitebox guide image")
    ap.add_argument("--objid", default="", help="Path to zero-AA Object-ID .npy or .png")
    ap.add_argument("--landmarks-json", default="", help="JSON file or inline JSON list of landmark dicts")
    ap.add_argument("--max-error-px", type=float, default=4.0, help="Max allowed median contour error (px)")
    ap.add_argument("--auto-warp-out", default="", help="If set and gate fails, save smooth-warped image here")
    ap.add_argument("--board-out", default="", help="Optional 200% overlay inspection PNG path")
    ap.add_argument("--report-out", default="", help="Optional JSON metrics report path")
    ap.add_argument("--title", default="WB2 Alignment Gate")
    args = ap.parse_args()

    painting_rgb = np.array(Image.open(args.painting).convert("RGB"))
    whitebox_rgb = np.array(Image.open(args.whitebox).convert("RGB"))
    h, w, _ = whitebox_rgb.shape
    if painting_rgb.shape[:2] != (h, w):
        painting_rgb = cv2.resize(painting_rgb, (w, h), interpolation=cv2.INTER_LANCZOS4)

    obj_id: Optional[np.ndarray] = None
    if args.objid:
        p = Path(args.objid)
        if p.suffix.lower() == ".npy":
            obj_id = np.load(p).astype(np.int32)
        else:
            obj_id = np.array(Image.open(p).convert("RGB"))[:, :, 0].astype(np.int32)

    landmarks: List[Dict[str, Any]] = []
    if args.landmarks_json:
        lj = args.landmarks_json.strip()
        if lj.startswith("["):
            landmarks = json.loads(lj)
        else:
            landmarks = json.loads(Path(lj).read_text(encoding="utf-8"))

    report = evaluate_alignment(painting_rgb, whitebox_rgb, obj_id, landmarks, args.max_error_px)
    final_rgb = painting_rgb

    if args.auto_warp_out and (not report["passed"] or report["globalShiftMagPx"] > 1.2):
        warped = apply_smooth_shift_correction(painting_rgb, report, obj_id)
        report_after = evaluate_alignment(warped, whitebox_rgb, obj_id, landmarks, args.max_error_px)
        report["autoWarpApplied"] = True
        report["afterWarp"] = report_after
        if report_after["overallMedianEdgeDistPx"] <= report["overallMedianEdgeDistPx"] + 0.15:
            final_rgb = warped
            Image.fromarray(final_rgb, mode="RGB").save(args.auto_warp_out)
            report["passed"] = report_after["passed"]
        else:
            Image.fromarray(painting_rgb, mode="RGB").save(args.auto_warp_out)
            report["autoWarpKeptOriginal"] = True

    if args.board_out:
        build_alignment_board(final_rgb, obj_id, report.get("afterWarp", report), Path(args.board_out), args.title)

    if args.report_out:
        Path(args.report_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report_out).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
