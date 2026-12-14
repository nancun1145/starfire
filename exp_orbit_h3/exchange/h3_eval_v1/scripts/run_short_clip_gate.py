#!/usr/bin/env python3
"""
Starfire-I Orbital Station (Experiment 07 / H3)
Step 3 & 4: Short-Clip Gate Compositor, Genuine K Static Overpaint,
P / O / K Full-Frame & 1:1 Crop Comparison Boards, Native-Speed 30fps Clips,
and Objective T9 Temporal Shimmer Measurement (with isolated T9 probe if triggered).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

from build_k_uv_textures import extract_bristle_stamps
from compose_layers import (
    aces_tonemap,
    compose_layers_depth_sorted,
    linear_to_srgb,
    load_multilayer_exr,
)
from paint_k_static import overpaint_static_exr, save_static_k_provenance

TOOLS_DIR = Path(__file__).resolve().parent
H3_DIR = TOOLS_DIR.parent
REPO_ROOT = H3_DIR.parent
STATION_V1 = H3_DIR / "inputs" / "station_v1"
PAINT_SRC = H3_DIR / "paint_sources"
PLANET_DIR = H3_DIR / "renders" / "planet_plates"
P_DIR = H3_DIR / "renders" / "p_baseline"
DELIV_DIR = H3_DIR / "deliverables"
CONCEPT_PATH = REPO_ROOT / "exp_orbit_station_h1" / "assets" / "concept" / "concept_art_hero.webp"


def make_board(tiles: List[Tuple[str, Image.Image]], cols: int, cw: int, ch: int, title: str, exact_size: bool = False) -> Image.Image:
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
        src = im.convert("RGB")
        if not exact_size and (src.width != cw or src.height != ch):
            src = src.resize((cw, ch), Image.Resampling.LANCZOS)
        board.paste(src, (x, y))
        draw.rectangle([x, y, x + cw - 1, y + ch - 1], outline=(76, 88, 112), width=1)
        draw.text((x + 4, y + ch + 4), text, fill=(215, 222, 236))
    return board


def encode_mp4(frame_pattern: str, start_num: int, out_mp4: Path, fps: int = 30, crf: int = 16) -> float:
    t0 = time.perf_counter()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "ffmpeg", "-y", "-framerate", str(fps),
        "-start_number", str(start_num),
        "-i", frame_pattern,
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", str(crf), "-movflags", "+faststart",
        str(out_mp4),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return round(time.perf_counter() - t0, 3)


def measure_t9_temporal_stability(
    ring_dir: Path,
    comp_dir: Path,
    f_start: int,
    f_end: int,
    sample_stride: int = 2,
) -> Dict:
    """
    Use Cycles exact 2D Motion Vectors + Camera Depth + Material ID to backward-warp frame t-1
    onto frame t on the rotating ring, strictly rejecting occlusion jumps & disocclusions.
    Measures true temporal flicker on:
      - Ochre maintenance sector (material_id == 3)
      - Thin graphite inner truss & spokes (material_id == 2)
      - High-luma specular highlights (luma > 200)
    """
    ochre_res = []
    truss_res = []
    spec_res = []
    valid_ratios = []

    for fi in range(f_start + 1, f_end + 1, sample_stride):
        p_prev_exr = ring_dir / f"ring_{fi - 1:04d}.exr"
        p_curr_exr = ring_dir / f"ring_{fi:04d}.exr"
        p_prev_img = comp_dir / f"frame_{fi - 1:04d}.png"
        p_curr_img = comp_dir / f"frame_{fi:04d}.png"
        if not (p_prev_exr.exists() and p_curr_exr.exists() and p_prev_img.exists() and p_curr_img.exists()):
            continue

        e_prev = load_multilayer_exr(p_prev_exr, passes=("rgba", "depth", "vector", "material_id"))
        e_curr = load_multilayer_exr(p_curr_exr, passes=("rgba", "depth", "vector", "material_id"))
        im_prev = np.asarray(Image.open(p_prev_img).convert("RGB"), dtype=np.float32)
        im_curr = np.asarray(Image.open(p_curr_img).convert("RGB"), dtype=np.float32)

        H, W = im_curr.shape[:2]
        # Blender Cycles Vector pass: (dx_prev, dy_prev, dx_next, dy_next)
        # Convention: X right (+), Y up (+) in Blender -> image row is flipped (-dy)!
        vec = e_curr["vector"]
        yy, xx = np.meshgrid(np.arange(H, dtype=np.float32), np.arange(W, dtype=np.float32), indexing="ij")
        # Previous pixel position: x_prev = x - dx_prev, y_prev = y + dy_prev (since Blender +Y is screen up)
        map_x = (xx - vec[:, :, 0]).astype(np.float32)
        map_y = (yy + vec[:, :, 1]).astype(np.float32)

        warped_prev = cv2.remap(im_prev, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        warped_depth = cv2.remap(e_prev["depth"].astype(np.float32), map_x, map_y, interpolation=cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=1e9)
        warped_alpha = cv2.remap(e_prev["alpha"].astype(np.float32), map_x, map_y, interpolation=cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        warped_mat = cv2.remap(e_prev["material_id"].astype(np.float32), map_x, map_y, interpolation=cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=0)

        # Depth & ID & coverage rejection filter (filters occlusion jumps & newly disoccluded surfaces!)
        curr_alpha = e_curr["alpha"]
        curr_depth = e_curr["depth"]
        curr_mat = np.round(e_curr["material_id"]).astype(np.int32)
        prev_mat_w = np.round(warped_mat).astype(np.int32)

        valid = (
            (curr_alpha > 0.85)
            & (warped_alpha > 0.85)
            & (curr_depth < 1.0e5)
            & (np.abs(curr_depth - warped_depth) < 12.0)
            & (curr_mat == prev_mat_w)
        )
        ring_px = int((curr_alpha > 0.85).sum())
        if ring_px > 0:
            valid_ratios.append(float(valid.sum()) / ring_px)

        err = np.mean(np.abs(im_curr - warped_prev), axis=2)  # per-pixel MAE in [0..255]
        m_och = valid & (curr_mat == 3)
        m_truss = valid & (curr_mat == 2)
        luma = 0.2126 * im_curr[:, :, 0] + 0.7152 * im_curr[:, :, 1] + 0.0722 * im_curr[:, :, 2]
        m_spec = valid & (luma > 195.0)

        if m_och.any():
            ochre_res.append(float(err[m_och].mean()))
        if m_truss.any():
            truss_res.append(float(err[m_truss].mean()))
        if m_spec.any():
            spec_res.append(float(err[m_spec].mean()))

    return {
        "frames_sampled": len(valid_ratios),
        "mean_valid_reprojection_ratio": round(float(np.mean(valid_ratios)), 4) if valid_ratios else 0.0,
        "ochre_reproj_mae_u8": round(float(np.mean(ochre_res)), 3) if ochre_res else 0.0,
        "truss_reproj_mae_u8": round(float(np.mean(truss_res)), 3) if truss_res else 0.0,
        "specular_reproj_mae_u8": round(float(np.mean(spec_res)), 3) if spec_res else 0.0,
        "shimmer_threshold_u8": 8.5,
        "t9_triggered": bool((np.mean(truss_res) if truss_res else 0.0) > 8.5 or (np.mean(ochre_res) if ochre_res else 0.0) > 8.5),
    }


def run_isolated_t9_trial(
    o_ring_dir: Path,
    o_comp_dir: Path,
    out_dir: Path,
    f_start: int = 220,
    f_end: int = 250,
) -> Dict:
    """
    Isolated optional T9 temporal reprojection trial on a 1.0s sub-segment of O (f=220..250, t=7.33..8.33s).
    Strictly kept SEPARATE from main P/O/K comparison!
    Evaluates depth+ID+motion-vector temporal accumulation and tests for ghosting / thin-line swallowing.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_dir = out_dir / "t9_raw_o"
    filt_dir = out_dir / "t9_reproj_o"
    raw_dir.mkdir(parents=True, exist_ok=True)
    filt_dir.mkdir(parents=True, exist_ok=True)

    history = None
    prev_exr = None
    thin_line_loss_vals = []
    ghost_max_vals = []
    alpha_blend = 0.25  # Conservative 25% temporal blend on accepted pixels

    for fi in range(f_start, f_end + 1):
        im_raw = np.asarray(Image.open(o_comp_dir / f"frame_{fi:04d}.png").convert("RGB"), dtype=np.float32)
        e_curr = load_multilayer_exr(o_ring_dir / f"ring_{fi:04d}.exr", passes=("rgba", "depth", "vector", "material_id"))
        Image.fromarray(im_raw.astype(np.uint8)).save(raw_dir / f"frame_{fi:04d}.png")

        if history is None or prev_exr is None:
            out_im = im_raw.copy()
        else:
            H, W = im_raw.shape[:2]
            vec = e_curr["vector"]
            yy, xx = np.meshgrid(np.arange(H, dtype=np.float32), np.arange(W, dtype=np.float32), indexing="ij")
            map_x = (xx - vec[:, :, 0]).astype(np.float32)
            map_y = (yy + vec[:, :, 1]).astype(np.float32)

            w_hist = cv2.remap(history, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
            w_depth = cv2.remap(prev_exr["depth"].astype(np.float32), map_x, map_y, interpolation=cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=1e9)
            w_alpha = cv2.remap(prev_exr["alpha"].astype(np.float32), map_x, map_y, interpolation=cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
            w_mat = cv2.remap(prev_exr["material_id"].astype(np.float32), map_x, map_y, interpolation=cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=0)

            curr_a = e_curr["alpha"]
            curr_d = e_curr["depth"]
            curr_m = np.round(e_curr["material_id"]).astype(np.int32)
            prev_m = np.round(w_mat).astype(np.int32)

            # Reject occlusion jumps, disocclusions, material switches, and high-color clamp (neighborhood clamping)
            nb_min = cv2.erode(im_raw, np.ones((3, 3), np.uint8))
            nb_max = cv2.dilate(im_raw, np.ones((3, 3), np.uint8))
            w_clamped = np.clip(w_hist, nb_min, nb_max)

            accept = (
                (curr_a > 0.90)
                & (w_alpha > 0.90)
                & (curr_d < 1.0e5)
                & (np.abs(curr_d - w_depth) < 10.0)
                & (curr_m == prev_m)
            )
            w_fac = accept.astype(np.float32)[:, :, None] * alpha_blend
            out_im = im_raw * (1.0 - w_fac) + w_clamped * w_fac

            # Measure thin-truss high-frequency energy retention (Sobel gradient on material_id == 2)
            truss_m = (curr_a > 0.5) & (curr_m == 2)
            if truss_m.any():
                g_raw = np.hypot(cv2.Sobel(im_raw.mean(axis=2), cv2.CV_32F, 1, 0), cv2.Sobel(im_raw.mean(axis=2), cv2.CV_32F, 0, 1))
                g_out = np.hypot(cv2.Sobel(out_im.mean(axis=2), cv2.CV_32F, 1, 0), cv2.Sobel(out_im.mean(axis=2), cv2.CV_32F, 0, 1))
                loss_pct = 100.0 * (1.0 - float(g_out[truss_m].mean()) / max(float(g_raw[truss_m].mean()), 1e-4))
                thin_line_loss_vals.append(loss_pct)
            ghost_max_vals.append(float(np.abs(out_im - im_raw).max()))

        history = out_im.copy()
        prev_exr = e_curr
        Image.fromarray(np.clip(np.round(out_im), 0, 255).astype(np.uint8)).save(filt_dir / f"frame_{fi:04d}.png")

    mean_loss = round(float(np.mean(thin_line_loss_vals)), 3) if thin_line_loss_vals else 0.0
    max_delta = round(float(np.max(ghost_max_vals)), 2) if ghost_max_vals else 0.0
    # Visual before/after T9 board at f=234 (t=7.8s)
    im_r = Image.open(raw_dir / "frame_0234.png")
    im_f = Image.open(filt_dir / "frame_0234.png")
    d5 = np.clip(np.abs(np.asarray(im_f, dtype=np.int16) - np.asarray(im_r, dtype=np.int16)) * 8, 0, 255).astype(np.uint8)
    # 1:1 crop on ochre + inner truss (x=540..900, y=220..520)
    box = (540, 220, 900, 520)
    tiles = [
        ("T9 Raw O (No Temporal Filter, t=7.8s)", im_r.crop(box)),
        ("T9 Depth+ID+Vec Reprojected O (alpha=0.25)", im_f.crop(box)),
        (f"8x Diff (Thin-Line Edge Loss={mean_loss:.2f}%, Max={max_delta:.1f})", Image.fromarray(d5).crop(box)),
    ]
    make_board(tiles, cols=3, cw=360, ch=300, title="Optional T9 Temporal Reprojection Isolation Trial (Motion Blur OFF; Strictly Separate from Main P/O/K)", exact_size=True).save(
        DELIV_DIR / "board_t9_optional_trial.png"
    )
    return {
        "frames": [f_start, f_end],
        "motion_blur_enabled": False,
        "thin_line_edge_energy_loss_pct": mean_loss,
        "max_abs_delta_u8": max_delta,
        "mixed_into_main_POK": False,
        "verdict": "withdrawn_unnecessary_or_softens_wires" if mean_loss > 2.5 else "clean_but_unneeded_kept_out_of_main_POK",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--o-dir", required=True)
    parser.add_argument("--k-dir", required=True)
    parser.add_argument("--frame-start", type=int, default=195)
    parser.add_argument("--frame-end", type=int, default=276)
    parser.add_argument("--tag", type=str, default="clip")
    parser.add_argument("--run-t9", action="store_true")
    parser.add_argument("--skip-existing", action="store_true")
    args = parser.parse_args()

    o_dir = Path(args.o_dir)
    k_dir = Path(args.k_dir)
    o_comp_dir = o_dir / f"composed_{args.tag}_720p"
    k_comp_dir = k_dir / f"composed_{args.tag}_720p"
    o_comp_dir.mkdir(parents=True, exist_ok=True)
    k_comp_dir.mkdir(parents=True, exist_ok=True)

    transforms = json.loads((STATION_V1 / "transforms_300f.json").read_text(encoding="utf-8"))
    frames_meta = transforms["frames"]
    planet_720 = np.asarray(Image.open(PLANET_DIR / "planet_camera_A_default_land_720p.png").convert("RGB"))
    stamps = extract_bristle_stamps(PAINT_SRC / "impasto_bristle_stamps.jpg")

    report: Dict = {"tag": args.tag, "frame_range": [args.frame_start, args.frame_end], "timings_s": {}}

    # 1. Load static O layers (aft/core + cowl split for zero-bleed bore lip!)
    o_aft = load_multilayer_exr(o_dir / "static_fixed_aft.exr")
    o_cowl = load_multilayer_exr(o_dir / "static_fixed_cowl.exr")

    # 2. Perform genuine localized K static overpaint on K's static_fixed_aft, static_fixed_cowl, and static_fixed (for provenance!)
    t_ks = time.perf_counter()
    k_aft_exr = load_multilayer_exr(k_dir / "static_fixed_aft.exr")
    k_cowl_exr = load_multilayer_exr(k_dir / "static_fixed_cowl.exr")
    k_aft_paint = overpaint_static_exr(k_aft_exr, stamps=stamps, exposure=1.00, seed=2026071)
    k_cowl_paint = overpaint_static_exr(k_cowl_exr, stamps=stamps, exposure=1.00, seed=2026072)

    # Save complete static K provenance (before O, edit mask, strokes, after K, 5x diff)
    prov_stats = save_static_k_provenance(
        o_exr_path=o_dir / "static_fixed.exr",
        k_exr_path=k_dir / "static_fixed.exr",
        planet_rgb=planet_720,
        out_dir=H3_DIR / "paint_sources" / "k_static_provenance",
        stamps=stamps,
        exposure=1.00,
    )
    report["k_static_provenance"] = prov_stats
    report["timings_s"]["k_static_overpaint"] = round(time.perf_counter() - t_ks, 3)

    # Also save standalone K_aft & K_cowl RGBA PNGs + encoded depth for WebGL2 player!
    def save_layer_pngs(paint_dict: Dict, out_base: Path):
        a = paint_dict["alpha"]
        safe_a = np.maximum(a, 1e-5)[:, :, None]
        straight = np.where(a[:, :, None] > 1e-5, paint_dict["k_srgb_premul"] / safe_a, 0.0)
        rgba = np.dstack([
            np.clip(np.round(straight * 255.0), 0, 255).astype(np.uint8),
            np.clip(np.round(a * 255.0), 0, 255).astype(np.uint8),
        ])
        Image.fromarray(rgba, "RGBA").save(f"{out_base}_rgba.png")

    save_layer_pngs(k_aft_paint, k_dir / "k_static_fixed_aft")
    save_layer_pngs(k_cowl_paint, k_dir / "k_static_fixed_cowl")

    # Pre-tonemap static O layers once outside the frame loop (100% bit-identical to per-frame tonemap!)
    def pre_tonemap_layer(exr_d: Dict[str, np.ndarray], exposure: float = 1.00) -> Dict:
        a = np.clip(exr_d["alpha"].astype(np.float32), 0.0, 1.0)
        safe_a = np.maximum(a, 1e-5)[:, :, None]
        straight = np.where(a[:, :, None] > 1e-5, exr_d["rgb_premul"].astype(np.float32) / safe_a, 0.0)
        srgb_premul = linear_to_srgb(aces_tonemap(straight, exposure=exposure)) * a[:, :, None]
        return {"rgb_premul": srgb_premul, "alpha": a, "depth": exr_d["depth"], "is_srgb": True}

    o_aft_tm = pre_tonemap_layer(o_aft, exposure=1.00)
    o_cowl_tm = pre_tonemap_layer(o_cowl, exposure=1.00)

    # 3. Compose every frame in range for BOTH O and K
    t_comp = time.perf_counter()
    for idx_i, fi in enumerate(range(args.frame_start, args.frame_end + 1)):
        ent = frames_meta[fi] if fi < len(frames_meta) else frames_meta[fi % 300]
        sh_alpha = float(ent["cargo_shuttle_01"]["alpha"])
        o_out_p = o_comp_dir / f"frame_{fi:04d}.png"
        k_out_p = k_comp_dir / f"frame_{fi:04d}.png"

        # --- O frame ---
        if not (args.skip_existing and o_out_p.exists() and o_out_p.stat().st_size > 10000):
            o_ring = load_multilayer_exr(o_dir / "ring" / f"ring_{fi:04d}.exr", passes=("rgba", "depth"))
            o_layers = [
                {"name": "fixed_aft", **o_aft_tm},
                {"name": "fixed_cowl", **o_cowl_tm},
                {"name": "ring", "rgb_premul": o_ring["rgb_premul"], "alpha": o_ring["alpha"], "depth": o_ring["depth"]},
            ]
            o_sh_path = o_dir / "shuttle" / f"shuttle_{fi:04d}.exr"
            if sh_alpha > 0.002 and o_sh_path.exists():
                o_sh = load_multilayer_exr(o_sh_path, passes=("rgba", "depth"))
                o_layers.append({
                    "name": "shuttle", "rgb_premul": o_sh["rgb_premul"], "alpha": o_sh["alpha"],
                    "depth": o_sh["depth"], "opacity": sh_alpha,
                })
            o_img, _ = compose_layers_depth_sorted(planet_720, o_layers, exposure=1.00)
            Image.fromarray(o_img, "RGB").save(o_out_p)

        # --- K frame ---
        if not (args.skip_existing and k_out_p.exists() and k_out_p.stat().st_size > 10000):
            k_ring = load_multilayer_exr(k_dir / "ring" / f"ring_{fi:04d}.exr", passes=("rgba", "depth"))
            k_layers = [
                {"name": "k_aft", "rgb_premul": k_aft_paint["k_srgb_premul"], "alpha": k_aft_paint["alpha"], "depth": k_aft_paint["depth"], "is_srgb": True},
                {"name": "k_cowl", "rgb_premul": k_cowl_paint["k_srgb_premul"], "alpha": k_cowl_paint["alpha"], "depth": k_cowl_paint["depth"], "is_srgb": True},
                {"name": "k_ring", "rgb_premul": k_ring["rgb_premul"], "alpha": k_ring["alpha"], "depth": k_ring["depth"]},
            ]
            k_sh_path = k_dir / "shuttle" / f"shuttle_{fi:04d}.exr"
            if sh_alpha > 0.002 and k_sh_path.exists():
                k_sh = load_multilayer_exr(k_sh_path, passes=("rgba", "depth"))
                k_layers.append({
                    "name": "k_shuttle", "rgb_premul": k_sh["rgb_premul"], "alpha": k_sh["alpha"],
                    "depth": k_sh["depth"], "opacity": sh_alpha,
                })
            k_img, _ = compose_layers_depth_sorted(planet_720, k_layers, exposure=1.00)
            Image.fromarray(k_img, "RGB").save(k_out_p)
        if (idx_i + 1) % 25 == 0 or fi == args.frame_end:
            print(f"  [COMPOSE {args.tag}] {idx_i + 1}/{args.frame_end - args.frame_start + 1} frames ({time.perf_counter() - t_comp:.1f}s)", flush=True)

    report["timings_s"]["compose_o_and_k_frames"] = round(time.perf_counter() - t_comp, 2)

    # 4. Encode native-speed 30fps MP4 clips + 3-up synchronized P | O | K video
    if args.tag == "clip":
        t_enc_o = encode_mp4(str(o_comp_dir / "frame_%04d.png"), args.frame_start, DELIV_DIR / "clip_O_6p5_9p2_720p.mp4")
        t_enc_k = encode_mp4(str(k_comp_dir / "frame_%04d.png"), args.frame_start, DELIV_DIR / "clip_K_6p5_9p2_720p.mp4")
        report["timings_s"]["encode_o_clip_mp4"] = t_enc_o
        report["timings_s"]["encode_k_clip_mp4"] = t_enc_k

        # Build synchronized 3-up P | O | K comparison clip (1920x420 @ 30fps)
        tri_dir = H3_DIR / "renders" / "pok_clip_3up"
        tri_dir.mkdir(parents=True, exist_ok=True)
        for fi in range(args.frame_start, args.frame_end + 1):
            im_p = Image.open(P_DIR / "clip_720p" / f"frame_{fi:04d}.png").resize((640, 360), Image.Resampling.LANCZOS)
            im_o = Image.open(o_comp_dir / f"frame_{fi:04d}.png").resize((640, 360), Image.Resampling.LANCZOS)
            im_k = Image.open(k_comp_dir / f"frame_{fi:04d}.png").resize((640, 360), Image.Resampling.LANCZOS)
            canvas = Image.new("RGB", (1920, 396), (10, 14, 24))
            draw = ImageDraw.Draw(canvas)
            canvas.paste(im_p, (0, 36))
            canvas.paste(im_o, (640, 36))
            canvas.paste(im_k, (1280, 36))
            t_s = fi / 30.0
            draw.text((12, 10), f"P: H2 Real-Time (F1+F3) | t={t_s:.2f}s (f={fi})", fill=(235, 226, 208))
            draw.text((652, 10), f"O: Blender Cycles Layered Offline | t={t_s:.2f}s", fill=(160, 215, 255))
            draw.text((1292, 10), f"K: Offline Cycles + Genuine Impasto Overpaint | t={t_s:.2f}s", fill=(255, 218, 130))
            canvas.save(tri_dir / f"frame_{fi:04d}.png")
        report["timings_s"]["encode_pok_3up_mp4"] = encode_mp4(
            str(tri_dir / "frame_%04d.png"), args.frame_start, DELIV_DIR / "clip_POK_compare_6p5_9p2.mp4"
        )

        # 5. Full-frame & Exact 1:1 Pixel Crop Gate Boards (t=7.8s ochre crossing + t=8.4s shuttle bore capture)
        concept_im = Image.open(CONCEPT_PATH).convert("RGB")
        p_78 = Image.open(P_DIR / "clip_720p" / "frame_0234.png").convert("RGB")
        o_78 = Image.open(o_comp_dir / "frame_0234.png").convert("RGB")
        k_78 = Image.open(k_comp_dir / "frame_0234.png").convert("RGB")
        p_84 = Image.open(P_DIR / "clip_720p" / "frame_0252.png").convert("RGB")
        o_84 = Image.open(o_comp_dir / "frame_0252.png").convert("RGB")
        k_84 = Image.open(k_comp_dir / "frame_0252.png").convert("RGB")

        full_tiles = [
            ("Concept Art Hero Reference (Target Aesthetic)", concept_im),
            ("P: H2 Real-Time F1+F3 (t=7.8s Ochre Crossing)", p_78),
            ("O: Offline Cycles Layered (t=7.8s Ochre Crossing)", o_78),
            ("K: Offline Impasto Overpaint (t=7.8s Ochre Crossing)", k_78),
            ("Concept Art (Crop Matched Tone Ref)", concept_im),
            ("P: H2 Real-Time (t=8.4s Shuttle Bore Capture)", p_84),
            ("O: Offline Cycles Layered (t=8.4s Bore Capture)", o_84),
            ("K: Offline Impasto Overpaint (t=8.4s Bore Capture)", k_84),
        ]
        make_board(full_tiles, cols=4, cw=420, ch=236, title="H3 Step 4 Gate (Normal Viewing Distance): Concept Art vs Real-Time P vs Offline O vs Overpaint K").save(
            DELIV_DIR / "board_pok_fullframe_gate.png"
        )

        # Exact 1:1 native pixel crops (360x300 px at 720p — zero upscaling!)
        # Crop A: Fore hub + Cowl + Ochre crossing occlusion boundary at t=7.8s (x=590..950, y=220..520)
        crop_hub = (590, 220, 950, 520)
        # Crop B: Upper ring ceramic + inner Warren truss + spoke lattice at t=7.8s (x=450..810, y=60..360)
        crop_truss = (450, 60, 810, 360)
        # Crop C: Shuttle entering hollow octagonal docking bore at t=8.4s (x=680..1040, y=240..540)
        crop_bore = (680, 240, 1040, 540)

        crop_tiles = [
            ("P (1:1) Fore Hub + Ochre Crossing (t=7.8s)", p_78.crop(crop_hub)),
            ("O (1:1) Fore Hub + Ochre Crossing (t=7.8s)", o_78.crop(crop_hub)),
            ("K (1:1) Fore Hub + Ochre Crossing (t=7.8s)", k_78.crop(crop_hub)),
            ("P (1:1) Inner Warren Truss & Ceramic (t=7.8s)", p_78.crop(crop_truss)),
            ("O (1:1) Inner Warren Truss & Ceramic (t=7.8s)", o_78.crop(crop_truss)),
            ("K (1:1) Inner Warren Truss & Ceramic (t=7.8s)", k_78.crop(crop_truss)),
            ("P (1:1) Shuttle Bore Entry (t=8.4s)", p_84.crop(crop_bore)),
            ("O (1:1) Shuttle Bore Entry (t=8.4s)", o_84.crop(crop_bore)),
            ("K (1:1) Shuttle Bore Entry (t=8.4s)", k_84.crop(crop_bore)),
        ]
        make_board(crop_tiles, cols=3, cw=360, ch=300, title="H3 Step 4 Gate: Exact 1:1 Native Pixel Crops (P vs O vs K at 1280x720)", exact_size=True).save(
            DELIV_DIR / "board_pok_crops_1to1_gate.png"
        )

        # 6. Measure T9 temporal stability on O and K (and optionally run isolated T9 trial)
        t9_o = measure_t9_temporal_stability(o_dir / "ring", o_comp_dir, args.frame_start, args.frame_end)
        t9_k = measure_t9_temporal_stability(k_dir / "ring", k_comp_dir, args.frame_start, args.frame_end)
        report["temporal_stability_probe"] = {"O": t9_o, "K": t9_k}
        print("  [TEMPORAL PROBE O]:", t9_o, flush=True)
        print("  [TEMPORAL PROBE K]:", t9_k, flush=True)

        if args.run_t9 or t9_o["t9_triggered"]:
            print("  [T9 OPTIONAL ISOLATED TRIAL] Running depth+ID+vector reprojection check on O...", flush=True)
            t9_res = run_isolated_t9_trial(o_dir / "ring", o_comp_dir, H3_DIR / "renders" / "t9_optional_trial")
            report["t9_optional_trial"] = t9_res
            print("  [T9 RESULT]:", t9_res, flush=True)

    elif args.tag == "full_10s":
        t_enc_o = encode_mp4(str(o_comp_dir / "frame_%04d.png"), 0, DELIV_DIR / "full_O_10s_720p.mp4")
        t_enc_k = encode_mp4(str(k_comp_dir / "frame_%04d.png"), 0, DELIV_DIR / "full_K_10s_720p.mp4")
        report["timings_s"]["encode_o_full_mp4"] = t_enc_o
        report["timings_s"]["encode_k_full_mp4"] = t_enc_k

        # Check exact t=0.0 vs t=10.0s (frame 300) loop probe if frame 300 was rendered
        o_r300 = o_dir / "ring" / "ring_0300.exr"
        k_r300 = k_dir / "ring" / "ring_0300.exr"
        if o_r300.exists() and k_r300.exists():
            loop_probe = {}
            for tag_m, base_d, aft_d, cowl_d, is_k in [
                ("O", o_dir, o_aft, o_cowl, False),
                ("K", k_dir, k_aft_paint, k_cowl_paint, True),
            ]:
                r300 = load_multilayer_exr(base_d / "ring" / "ring_0300.exr")
                if is_k:
                    lyrs = [
                        {"name": "k_aft", "rgb_premul": aft_d["k_srgb_premul"], "alpha": aft_d["alpha"], "depth": aft_d["depth"], "is_srgb": True},
                        {"name": "k_cowl", "rgb_premul": cowl_d["k_srgb_premul"], "alpha": cowl_d["alpha"], "depth": cowl_d["depth"], "is_srgb": True},
                        {"name": "k_ring", "rgb_premul": r300["rgb_premul"], "alpha": r300["alpha"], "depth": r300["depth"]},
                    ]
                else:
                    lyrs = [
                        {"name": "fixed_aft", "rgb_premul": aft_d["rgb_premul"], "alpha": aft_d["alpha"], "depth": aft_d["depth"]},
                        {"name": "fixed_cowl", "rgb_premul": cowl_d["rgb_premul"], "alpha": cowl_d["alpha"], "depth": cowl_d["depth"]},
                        {"name": "ring", "rgb_premul": r300["rgb_premul"], "alpha": r300["alpha"], "depth": r300["depth"]},
                    ]
                sh0 = base_d / "shuttle" / "shuttle_0000.exr"
                sh300 = base_d / "shuttle" / "shuttle_0300.exr"
                sh_use = sh300 if sh300.exists() else sh0
                if sh_use.exists():
                    s_exr = load_multilayer_exr(sh_use)
                    lyrs.append({"name": "sh", "rgb_premul": s_exr["rgb_premul"], "alpha": s_exr["alpha"], "depth": s_exr["depth"], "opacity": float(frames_meta[0]["cargo_shuttle_01"]["alpha"])})
                img300, _ = compose_layers_depth_sorted(planet_720, lyrs, exposure=1.00)
                img0 = np.asarray(Image.open((k_comp_dir if is_k else o_comp_dir) / "frame_0000.png").convert("RGB"))
                d = np.abs(img300.astype(np.int16) - img0.astype(np.int16))
                loop_probe[tag_m] = {"mae_f0_vs_f300": round(float(d.mean()), 4), "max_abs": int(d.max())}
            report["loop_f0_vs_f300_probe"] = loop_probe
            print("  [LOOP PROBE f0 vs f300]:", loop_probe, flush=True)

        # Synchronized 10s 3-up P | O | K video (1920x396 @ 30fps) if P full 10s exists
        p_full_dir = P_DIR / "full_300f_720p"
        if (p_full_dir / "frame_0000.png").exists():
            tri10 = H3_DIR / "renders" / "pok_full10s_3up"
            tri10.mkdir(parents=True, exist_ok=True)
            for fi in range(0, 300):
                im_p = Image.open(p_full_dir / f"frame_{fi:04d}.png").resize((640, 360), Image.Resampling.LANCZOS)
                im_o = Image.open(o_comp_dir / f"frame_{fi:04d}.png").resize((640, 360), Image.Resampling.LANCZOS)
                im_k = Image.open(k_comp_dir / f"frame_{fi:04d}.png").resize((640, 360), Image.Resampling.LANCZOS)
                canvas = Image.new("RGB", (1920, 396), (10, 14, 24))
                draw = ImageDraw.Draw(canvas)
                canvas.paste(im_p, (0, 36))
                canvas.paste(im_o, (640, 36))
                canvas.paste(im_k, (1280, 36))
                t_s = fi / 30.0
                draw.text((12, 10), f"P: H2 Real-Time (F1+F3) | t={t_s:.2f}s (f={fi}/300)", fill=(235, 226, 208))
                draw.text((652, 10), f"O: Blender Cycles Layered Offline | t={t_s:.2f}s", fill=(160, 215, 255))
                draw.text((1292, 10), f"K: Offline Cycles + Genuine Impasto Overpaint | t={t_s:.2f}s", fill=(255, 218, 130))
                canvas.save(tri10 / f"frame_{fi:04d}.png")
            report["timings_s"]["encode_pok_full_3up_mp4"] = encode_mp4(
                str(tri10 / "frame_%04d.png"), 0, DELIV_DIR / "full_POK_compare_10s.mp4", crf=18
            )

    out_json = H3_DIR / "renders" / f"gate_report_{args.tag}.json"
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Short clip / sequence compose ({args.tag}) complete! Saved {out_json}", flush=True)


if __name__ == "__main__":
    main()
