#!/usr/bin/env python3
"""
Render W1 visual review boards, native full-frame A/B/C stills, failure-case
audit board, and UI-free smooth 4-state weathering MP4 short videos.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_weathering_w1 import apply_roi_to_full_frame, composite_roi  # noqa: E402


def load_font(size: int = 16) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def colorize_gray(g_u8: np.ndarray, palette: str = "amber") -> np.ndarray:
    t = g_u8.astype(np.float32) / 255.0
    if palette == "amber":
        r = np.clip(t * 1.45, 0, 1)
        g = np.clip((t - 0.15) * 1.15, 0, 1)
        b = np.clip((t - 0.55) * 1.1, 0, 1)
    elif palette == "cyan":
        r = np.clip((t - 0.55) * 1.4, 0, 1)
        g = np.clip(t * 1.2, 0, 1)
        b = np.clip(0.12 + t * 0.88, 0, 1) * (t > 0.005)
    elif palette == "magenta":
        r = np.clip(t * 1.35, 0, 1)
        g = np.clip((t - 0.6) * 1.5, 0, 1)
        b = np.clip(t * 1.1, 0, 1)
    elif palette == "emerald":
        r = np.clip((t - 0.55) * 1.3, 0, 1)
        g = np.clip(t * 1.25, 0, 1)
        b = np.clip(t * 0.65, 0, 1)
    elif palette == "violet":
        r = np.clip(t * 0.95, 0, 1)
        g = np.clip((t - 0.45) * 1.2, 0, 1)
        b = np.clip(t * 1.35, 0, 1)
    else:
        r = g = b = t
    return np.clip(np.round(np.stack([r, g, b], axis=-1) * 255.0), 0, 255).astype(np.uint8)


def draw_panel_label(im: Image.Image, text: str, font: Any, bg=(18, 22, 28), fg=(242, 245, 250)) -> None:
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, im.width, 26], fill=bg)
    d.text((8, 5), text, fill=fg, font=font)


def render_boards_and_videos(repo_root: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    w1_dir = repo_root / "exp_weathering_w1"
    spec = json.loads((w1_dir / "data" / "pier_surface_v1.json").read_text(encoding="utf-8"))
    presets_doc = json.loads((w1_dir / "data" / "presets.json").read_text(encoding="utf-8"))
    presets = {p["id"]: p for p in presets_doc["presets"]}
    metrics = json.loads((w1_dir / "data" / "w1_metrics.json").read_text(encoding="utf-8"))
    gen_stats = json.loads((w1_dir / "data" / "mask_generation_stats.json").read_text(encoding="utf-8"))

    plate_path = repo_root / spec["source_plate"]["repo_rel_path"]
    full_orig = np.array(Image.open(plate_path).convert("RGB"), dtype=np.uint8)
    x0, y0, w, h = spec["source_plate"]["roi_crop_xywh"]
    base_roi = full_orig[y0 : y0 + h, x0 : x0 + w]

    layers_dir = w1_dir / "layers"
    shots_dir = w1_dir / "shots"
    movies_dir = w1_dir / "movies"
    shots_dir.mkdir(parents=True, exist_ok=True)
    movies_dir.mkdir(parents=True, exist_ok=True)

    mask_rgba = np.array(Image.open(layers_dir / "weathering_mask_rgba.png").convert("RGBA"), dtype=np.uint8)
    aux_rgba = np.array(Image.open(layers_dir / "weathering_aux_rgba.png").convert("RGBA"), dtype=np.uint8)
    prot_roi = np.array(Image.open(layers_dir / "protected_mask_roi.png").convert("L"), dtype=np.uint8) > 0
    arch_void_roi = np.array(Image.open(layers_dir / "arch_void_mask_roi.png").convert("L"), dtype=np.uint8) > 0
    naive_id7_roi = np.array(Image.open(layers_dir / "naive_id7_mask_roi.png").convert("L"), dtype=np.uint8) > 0
    fault_s2_roi = np.array(Image.open(layers_dir / "fault_arch_leak_S2_roi.png").convert("RGB"), dtype=np.uint8)

    font_sm = load_font(13)
    font_md = load_font(15)
    font_lg = load_font(18)

    # =========================================================================
    # BOARD 1: 2x4 Mask & Structural Decomposition
    # =========================================================================
    scale = 2
    pw, ph = w * scale, h * scale
    pad, hdr = 10, 44
    b1 = Image.new("RGB", (pad * 5 + pw * 4, hdr + pad * 3 + ph * 2), (14, 17, 22))
    d1 = ImageDraw.Draw(b1)
    d1.text(
        (pad, 11),
        "W1 Structural Mask & Aux Decomposition (ROI 192x256 @ [548,356], linear RGBA, B=0 verified, 8px edge padding)",
        fill=(240, 244, 248),
        font=font_lg,
    )

    valid = mask_rgba[:, :, 3] > 0

    # Panel 0: Base + drip points + waterline + arch stop curves + face partition contour
    p0_im = Image.fromarray(base_roi, mode="RGB").resize((pw, ph), Image.NEAREST)
    d0 = ImageDraw.Draw(p0_im)
    wl = [((p[0] - x0) * scale, (p[1] - y0) * scale) for p in spec["layer_3_manual_calibration"]["waterline_polyline_px"]]
    la = [((p[0] - x0) * scale, (p[1] - y0) * scale) for p in spec["layer_3_manual_calibration"]["left_arch_intrados_px"]]
    ra = [((p[0] - x0) * scale, (p[1] - y0) * scale) for p in spec["layer_3_manual_calibration"]["right_arch_intrados_px"]]
    d0.line(wl, fill=(0, 190, 255), width=3)
    d0.line(la, fill=(255, 65, 65), width=2)
    d0.line(ra, fill=(255, 65, 65), width=2)
    for dp in spec["layer_2_inferred_3d_structure"]["drip_points_px"]:
        px, py = (dp["xy"][0] - x0) * scale, (dp["xy"][1] - y0) * scale
        d0.ellipse([px - 4, py - 4, px + 4, py + 4], fill=(0, 255, 220), outline=(0, 0, 0))
    draw_panel_label(p0_im, "1. Plate + Drips(cyan) / Water(blue) / Arch Stop(red)", font_sm)

    # Panel 1: R (Long-term Grime, gated by A>0 for clean reading)
    r_vis = colorize_gray(np.where(valid, mask_rgba[:, :, 0], 0), "amber")
    p1_im = Image.fromarray(r_vis).resize((pw, ph), Image.NEAREST)
    draw_panel_label(p1_im, "2. Mask R: Long-Term Grime Propensity", font_sm)

    # Panel 2: G (Short-term Rain Wetness & Drip Streaks)
    g_vis = colorize_gray(np.where(valid, mask_rgba[:, :, 1], 0), "cyan")
    p2_im = Image.fromarray(g_vis).resize((pw, ph), Image.NEAREST)
    draw_panel_label(p2_im, f"3. Mask G: Rain & Drips (coping ratio {gen_stats['under_coping_contrast']['wet_contrast_ratio']:.1f}x)", font_sm)

    # Panel 3: B (Oxidation == 0) + Edge-Dilated RGB Padding Diagnostic
    b_raw = mask_rgba[:, :, 2]
    b_vis = np.zeros((h, w, 3), dtype=np.uint8)
    # Show 8px edge padding ring faintly in dark blue while B channel itself is 0 everywhere
    dil_ring = (~valid) & ((mask_rgba[:, :, 0] > 0) | (mask_rgba[:, :, 1] > 0))
    b_vis[dil_ring] = (35, 65, 110)
    b_vis[valid] = (18, 22, 26)
    p3_im = Image.fromarray(b_vis).resize((pw, ph), Image.NEAREST)
    d3 = ImageDraw.Draw(p3_im)
    d3.text((16, ph // 2 - 20), f"B (Oxidation) max = {int(b_raw.max())}/255", fill=(130, 240, 170), font=font_md)
    d3.text((16, ph // 2 + 4), "No verified wall metal source -> B=0", fill=(200, 210, 220), font=font_sm)
    d3.text((16, ph // 2 + 26), "Blue halo = 8px RGB pad into A=0", fill=(110, 175, 255), font=font_sm)
    draw_panel_label(p3_im, "4. Mask B: Oxidation=0 + 8px Edge Padding", font_sm)

    # Panel 4: A (Writable Masonry Alpha) + Protected zones in dark crimson
    a_vis = np.stack([mask_rgba[:, :, 3]] * 3, axis=-1)
    a_vis[prot_roi] = (90, 22, 28)
    p4_im = Image.fromarray(a_vis).resize((pw, ph), Image.NEAREST)
    draw_panel_label(p4_im, f"5. Mask A: Writable ({gen_stats['writable_pixels']}px) / Protected(red)", font_sm)

    # Panel 5: Aux R (Capillary Shore Height Field)
    cap_vis = colorize_gray(np.where(valid, aux_rgba[:, :, 0], 0), "cyan")
    p5_im = Image.fromarray(cap_vis).resize((pw, ph), Image.NEAREST)
    draw_panel_label(p5_im, "6. Aux R: River Capillary / Shore-Height Field", font_sm)

    # Panel 6: Aux G (Drying Retention)
    ret_vis = colorize_gray(np.where(valid, aux_rgba[:, :, 1], 0), "violet")
    p6_im = Image.fromarray(ret_vis).resize((pw, ph), Image.NEAREST)
    draw_panel_label(p6_im, "7. Aux G: Drying Retention (bright=dries last)", font_sm)

    # Panel 7: Aux B (Cleanability) + Front vs Side Return Face Contour
    cln_vis = colorize_gray(np.where(valid, aux_rgba[:, :, 2], 0), "emerald")
    # Overlay side return faces (codes 3, 5, 7) outline in magenta
    fcodes = np.round(aux_rgba[:, :, 3].astype(np.float32) / 20.0).astype(np.int32)
    is_side = (fcodes == 3) | (fcodes == 5) | (fcodes == 7)
    side_pad = np.pad(is_side, 1, mode="constant", constant_values=False)
    side_edge = is_side & (~(side_pad[:-2, 1:-1] & side_pad[2:, 1:-1] & side_pad[1:-1, :-2] & side_pad[1:-1, 2:]))
    cln_vis[side_edge] = (255, 80, 220)
    p7_im = Image.fromarray(cln_vis).resize((pw, ph), Image.NEAREST)
    draw_panel_label(p7_im, "8. Aux B: Cleanability + Side Faces(magenta)", font_sm)

    panels = [p0_im, p1_im, p2_im, p3_im, p4_im, p5_im, p6_im, p7_im]
    for i, pim in enumerate(panels):
        row, col = divmod(i, 4)
        b1.paste(pim, (pad + col * (pw + pad), hdr + pad + row * (ph + pad)))
    b1.save(shots_dir / "board1_mask_decomposition.png", optimize=True)

    # =========================================================================
    # BOARD 2: 4 States x (A Orig, B Uniform Luma-Matched, C Structural, |C-B| x5)
    # =========================================================================
    four_ids = ["S1_dry_aged", "S2_rain", "S3_drying", "S4_maintained"]
    scale2 = 2
    cw, ch = w * scale2, h * scale2
    b2 = Image.new("RGB", (pad * 5 + cw * 4, hdr + pad * 5 + ch * 4), (14, 17, 22))
    d2 = ImageDraw.Draw(b2)
    max_bc_err = max(
        metrics["per_state"][pid]["telemetry_B"].get("b_vs_c_mean_luma_err_255", 0.0)
        for pid in four_ids
    )
    d2.text(
        (pad, 11),
        f"W1 Fair A / B / C Comparison Across 4 Reproducible States (B matches C exact mean luma err <= {max_bc_err:.3f}/255; 2x native)",
        fill=(240, 244, 248),
        font=font_lg,
    )

    for row_i, pid in enumerate(four_ids):
        p = presets[pid]
        roi_B, tel_B = composite_roi(
            base_roi, mask_rgba, aux_rgba, mode="B",
            enabled=p["enabled"], rain=p["rain"], dry_time_min=p["dry_time_min"],
            grime=p["grime"], maintenance=p["maintenance"],
        )
        roi_C, tel_C = composite_roi(
            base_roi, mask_rgba, aux_rgba, mode="C",
            enabled=p["enabled"], rain=p["rain"], dry_time_min=p["dry_time_min"],
            grime=p["grime"], maintenance=p["maintenance"],
        )
        diff_cb = np.abs(roi_C.astype(np.float32) - roi_B.astype(np.float32)).mean(axis=-1)
        diff_vis = colorize_gray(np.clip(np.round(diff_cb * 6.0), 0, 255).astype(np.uint8), "magenta")

        im_A = Image.fromarray(base_roi).resize((cw, ch), Image.NEAREST)
        im_B = Image.fromarray(roi_B).resize((cw, ch), Image.NEAREST)
        im_C = Image.fromarray(roi_C).resize((cw, ch), Image.NEAREST)
        im_D = Image.fromarray(diff_vis).resize((cw, ch), Image.NEAREST)

        draw_panel_label(im_A, f"{p['label_en']} | A: Original Plate", font_sm)
        draw_panel_label(im_B, f"B: Uniform Tint (mean dL={tel_B['mean_delta_luma_255']:+.2f})", font_sm)
        draw_panel_label(im_C, f"C: Structural Mask (mean dL={tel_C['mean_delta_luma_255']:+.2f})", font_sm)
        draw_panel_label(
            im_D,
            f"|C - B| x6 (pure structure; err={tel_B['b_vs_c_mean_luma_err_255']:.3f})",
            font_sm,
        )

        for col_i, im_cell in enumerate([im_A, im_B, im_C, im_D]):
            b2.paste(im_cell, (pad + col_i * (cw + pad), hdr + pad + row_i * (ch + pad)))

        # Also save native full-frame 1344x756 lossless stills for S2_rain & S3_drying
        if pid in ("S2_rain", "S3_drying"):
            Image.fromarray(apply_roi_to_full_frame(full_orig, roi_B, [x0, y0, w, h])).save(
                shots_dir / f"native_1344x756_{pid}_B_uniform.png", optimize=True
            )
            Image.fromarray(apply_roi_to_full_frame(full_orig, roi_C, [x0, y0, w, h])).save(
                shots_dir / f"native_1344x756_{pid}_C_structural.png", optimize=True
            )

    b2.save(shots_dir / "board2_abc_four_states_closeup.png", optimize=True)

    # =========================================================================
    # BOARD 3: Failure Case (Naive ID-7 Proxy) + Intentional Arch-Leak Fault Test
    # =========================================================================
    b3 = Image.new("RGB", (pad * 5 + cw * 4, hdr + pad * 2 + ch), (14, 17, 22))
    d3_hdr = ImageDraw.Draw(b3)
    d3_hdr.text(
        (pad, 11),
        "W1 Failure Case Audit & Intentional Arch-Void Leak Fault Injection (Caught by Automated QA & Diff)",
        fill=(240, 244, 248),
        font=font_lg,
    )

    # Panel 1: Naive ID-7 failure overlay
    n_vis = base_roi.astype(np.float32).copy()
    leak_id7 = naive_id7_roi & prot_roi
    miss_id7 = valid & (~naive_id7_roi)
    ok_id7 = naive_id7_roi & valid
    n_vis[ok_id7] = n_vis[ok_id7] * 0.72 + np.array([70, 210, 120]) * 0.28
    n_vis[leak_id7] = n_vis[leak_id7] * 0.30 + np.array([255, 50, 50]) * 0.70
    n_vis[miss_id7] = n_vis[miss_id7] * 0.35 + np.array([255, 220, 40]) * 0.65
    f1_im = Image.fromarray(np.clip(n_vis, 0, 255).astype(np.uint8)).resize((cw, ch), Image.NEAREST)
    na = gen_stats["naive_id7_vs_calibrated_audit"]
    draw_panel_label(
        f1_im,
        f"Failure 1: Naive ID7 (red=leak {na['naive_leak_into_all_protected_px']}px, yel=miss {na['naive_missed_real_masonry_px']}px)",
        font_sm,
    )

    # Panel 2: Clean S2_rain C (0 arch leak)
    roi_s2_c, _ = composite_roi(
        base_roi, mask_rgba, aux_rgba, mode="C",
        enabled=True, rain=1.0, dry_time_min=0.0, grime=0.85, maintenance=0.0,
    )
    f2_im = Image.fromarray(roi_s2_c).resize((cw, ch), Image.NEAREST)
    draw_panel_label(f2_im, "Clean Production C (S2 Rain): 0px Arch Void Leak", font_sm)

    # Panel 3: Intentional Fault S2_rain (rain streaks piercing BOTH arch voids!)
    f3_im = Image.fromarray(fault_s2_roi).resize((cw, ch), Image.NEAREST)
    draw_panel_label(f3_im, "Injected Fault: Vertical Streaks Crossing Both Arches", font_sm)

    # Panel 4: Automated Arch-Leak Detector & Diff Highlight
    fdiff = np.abs(fault_s2_roi.astype(np.float32) - base_roi.astype(np.float32)).mean(axis=-1)
    fdet_vis = base_roi.astype(np.float32) * 0.45
    fdet_vis[valid] = base_roi[valid].astype(np.float32) * 0.55 + np.array([0, 180, 140]) * 0.20 * (fdiff[valid, None] / 25.0).clip(0, 1)
    leaked = arch_void_roi & (np.abs(fault_s2_roi.astype(np.int16) - base_roi.astype(np.int16)).max(axis=-1) > 0)
    fdet_vis[leaked] = np.array([255, 45, 220], dtype=np.float32)
    f4_im = Image.fromarray(np.clip(fdet_vis, 0, 255).astype(np.uint8)).resize((cw, ch), Image.NEAREST)
    d_f4 = ImageDraw.Draw(f4_im)
    ft = metrics["intentional_fault_arch_leak_test"]
    if ft["leak_bbox_full_xyxy"]:
        bx0, by0, bx1, by1 = ft["leak_bbox_full_xyxy"]
        d_f4.rectangle(
            [(bx0 - x0) * scale2, (by0 - y0) * scale2, (bx1 - x0) * scale2, (by1 - y0) * scale2],
            outline=(255, 255, 0),
            width=2,
        )
    draw_panel_label(
        f4_im,
        f"QA Detector: CAUGHT {ft['arch_void_leak_pixels']}px Arch Leak (max dRGB={ft['max_rgb_diff_inside_arch_void_255']})",
        font_sm,
    )

    for col_i, fim in enumerate([f1_im, f2_im, f3_im, f4_im]):
        b3.paste(fim, (pad + col_i * (cw + pad), hdr + pad))
    b3.save(shots_dir / "board3_failure_and_fault_audit.png", optimize=True)

    # =========================================================================
    # UI-FREE 4-STATE SMOOTH MP4 SHORT VIDEOS (24 fps, 16 seconds)
    #   1) movies/w1_four_states_clean.mp4         (1344x756 full-frame, zero UI)
    #   2) movies/w1_four_states_closeup_clean.mp4 (768x512 2x pier B|C split, zero UI)
    # =========================================================================
    timeline = presets_doc["demo_timeline"]
    fps = 24
    dur_sec = float(timeline[-1]["t_sec"])
    n_frames = int(round(dur_sec * fps))

    def sample_timeline(t_s: float) -> dict[str, float]:
        if t_s <= timeline[0]["t_sec"]:
            return timeline[0]
        for i in range(len(timeline) - 1):
            a, b = timeline[i], timeline[i + 1]
            if a["t_sec"] <= t_s <= b["t_sec"]:
                span = max(float(b["t_sec"] - a["t_sec"]), 1e-6)
                u = (t_s - a["t_sec"]) / span
                # Smoothstep easing between state plateaus
                u = u * u * (3.0 - 2.0 * u)
                return {
                    "rain": a["rain"] + (b["rain"] - a["rain"]) * u,
                    "dry_time_min": a["dry_time_min"] + (b["dry_time_min"] - a["dry_time_min"]) * u,
                    "grime": a["grime"] + (b["grime"] - a["grime"]) * u,
                    "maintenance": a["maintenance"] + (b["maintenance"] - a["maintenance"]) * u,
                }
        return timeline[-1]

    mp4_full = movies_dir / "w1_four_states_clean.mp4"
    mp4_close = movies_dir / "w1_four_states_closeup_clean.mp4"

    cmd_full = [
        "ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{full_orig.shape[1]}x{full_orig.shape[0]}", "-pix_fmt", "rgb24", "-r", str(fps), "-i", "-",
        "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(mp4_full),
    ]
    # Close-up UI-free 2x side-by-side: Left = Mode B (Uniform), Right = Mode C (Structural) -> 768x512 (even dims!)
    close_w, close_h = w * 2 * 2, h * 2
    cmd_close = [
        "ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{close_w}x{close_h}", "-pix_fmt", "rgb24", "-r", str(fps), "-i", "-",
        "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(mp4_close),
    ]

    p_full = subprocess.Popen(cmd_full, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    p_close = subprocess.Popen(cmd_close, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert p_full.stdin is not None and p_close.stdin is not None

    for fi in range(n_frames):
        st = sample_timeline(fi / float(fps))
        roi_C, _ = composite_roi(
            base_roi, mask_rgba, aux_rgba, mode="C", enabled=True,
            rain=st["rain"], dry_time_min=st["dry_time_min"], grime=st["grime"], maintenance=st["maintenance"],
        )
        roi_B, _ = composite_roi(
            base_roi, mask_rgba, aux_rgba, mode="B", enabled=True,
            rain=st["rain"], dry_time_min=st["dry_time_min"], grime=st["grime"], maintenance=st["maintenance"],
        )
        frame_full = apply_roi_to_full_frame(full_orig, roi_C, [x0, y0, w, h])
        p_full.stdin.write(frame_full.tobytes())

        # Side-by-side 2x nearest closeup (Left = B Uniform, Right = C Structural) — completely UI-free!
        b_up = np.repeat(np.repeat(roi_B, 2, axis=0), 2, axis=1)
        c_up = np.repeat(np.repeat(roi_C, 2, axis=0), 2, axis=1)
        frame_close = np.concatenate([b_up, c_up], axis=1)
        p_close.stdin.write(frame_close.tobytes())

    p_full.stdin.close()
    p_close.stdin.close()
    assert p_full.wait() == 0, "ffmpeg failed for w1_four_states_clean.mp4"
    assert p_close.wait() == 0, "ffmpeg failed for w1_four_states_closeup_clean.mp4"

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    out_summary = {
        "render_elapsed_ms": round(elapsed_ms, 2),
        "video_frames": n_frames,
        "video_fps": fps,
        "video_duration_sec": dur_sec,
        "outputs": {
            "board1_mask_decomposition.png": (shots_dir / "board1_mask_decomposition.png").stat().st_size,
            "board2_abc_four_states_closeup.png": (shots_dir / "board2_abc_four_states_closeup.png").stat().st_size,
            "board3_failure_and_fault_audit.png": (shots_dir / "board3_failure_and_fault_audit.png").stat().st_size,
            "w1_four_states_clean.mp4": mp4_full.stat().st_size,
            "w1_four_states_closeup_clean.mp4": mp4_close.stat().st_size,
        },
    }
    (w1_dir / "data" / "render_deliverables_stats.json").write_text(
        json.dumps(out_summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return out_summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Render W1 comparison boards and UI-free 4-state MP4 videos.")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    print(json.dumps(render_boards_and_videos(args.repo_root), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
