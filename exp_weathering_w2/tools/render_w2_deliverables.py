#!/usr/bin/env python3
"""
Render W2 visual review boards, unlabeled full-frame A/B/C blind comparison set
with answer key, fault-detection & fix audit board, and UI-free 4-moment MP4 videos.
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
from verify_w2_weathering import composite_full_frame, composite_surface_roi, load_active_surfaces  # noqa: E402


def load_font(size: int = 15) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in (
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def colorize(g_u8: np.ndarray, palette: str = "amber") -> np.ndarray:
    t = g_u8.astype(np.float32) / 255.0
    if palette == "amber":
        r, g, b = np.clip(t * 1.45, 0, 1), np.clip((t - 0.15) * 1.15, 0, 1), np.clip((t - 0.55) * 1.1, 0, 1)
    elif palette == "magenta":
        r, g, b = np.clip(t * 1.35, 0, 1), np.clip((t - 0.6) * 1.5, 0, 1), np.clip(t * 1.1, 0, 1)
    elif palette == "cyan":
        r, g, b = np.clip((t - 0.55) * 1.4, 0, 1), np.clip(t * 1.2, 0, 1), np.clip(0.12 + t * 0.88, 0, 1) * (t > 0.005)
    else:
        r = g = b = t
    return np.clip(np.round(np.stack([r, g, b], axis=-1) * 255.0), 0, 255).astype(np.uint8)


def label_bar(im: Image.Image, text: str, font: Any) -> None:
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, im.width, 26], fill=(16, 20, 26))
    d.text((8, 5), text, fill=(242, 245, 250), font=font)


def render_all(repo_root: Path, spec_paths: list[str]) -> dict[str, Any]:
    t0 = time.perf_counter()
    w2_dir = repo_root / "exp_weathering_w2"
    shots_dir = w2_dir / "shots"
    movies_dir = w2_dir / "movies"
    layers_dir = w2_dir / "layers"
    shots_dir.mkdir(parents=True, exist_ok=True)
    movies_dir.mkdir(parents=True, exist_ok=True)

    presets_doc = json.loads((w2_dir / "data" / "presets.json").read_text(encoding="utf-8"))
    presets = {p["id"]: p for p in presets_doc["presets"]}
    metrics = json.loads((w2_dir / "data" / "w2_metrics.json").read_text(encoding="utf-8"))
    plate_u8, water_full, surfaces = load_active_surfaces(repo_root, spec_paths)
    by_id = {s["surface_id"]: s for s in surfaces}

    font_sm = load_font(13)
    font_lg = load_font(18)

    # 1. Unlabeled full-frame 1344x756 blind comparison set for S3_partial_damp (A, B, C shuffled deterministically!)
    p_s3 = presets["S3_partial_damp"]
    s3_A = plate_u8.copy()
    s3_B, _ = composite_full_frame(plate_u8, surfaces, mode="B", enabled=True, rain_wetness=p_s3["rain_wetness"], dry_time_min=p_s3["dry_time_min"])
    s3_C, _ = composite_full_frame(plate_u8, surfaces, mode="C", enabled=True, rain_wetness=p_s3["rain_wetness"], dry_time_min=p_s3["dry_time_min"])

    p_s2 = presets["S2_just_stopped"]
    s2_B, _ = composite_full_frame(plate_u8, surfaces, mode="B", enabled=True, rain_wetness=p_s2["rain_wetness"], dry_time_min=p_s2["dry_time_min"])
    s2_C, _ = composite_full_frame(plate_u8, surfaces, mode="C", enabled=True, rain_wetness=p_s2["rain_wetness"], dry_time_min=p_s2["dry_time_min"])

    # Deterministic blind order: 01 = C (Structural), 02 = A (Original), 03 = B (Uniform Equal-Luma)
    blind_map = [
        ("blind_S3_01.png", "C", "Structural Wetting (Stone Quay + Wood Jetty, S3 28 min)", s3_C),
        ("blind_S3_02.png", "A", "Original Static Base Plate (Unmodified plate.png)", s3_A),
        ("blind_S3_03.png", "B", "Per-Material Equal-Mean-Luma Uniform Wetting (S3 28 min)", s3_B),
    ]
    answer_key = {"state": "S3_partial_damp (28 min)", "note": "No labels or overlays are drawn on blind_S3_01..03.png; do not treat author self-review as human blind test.", "items": []}
    for fname, code, desc, arr in blind_map:
        # Save blind_S3_01 (C) & blind_S3_03 (B); for A (02) save a tiny-perturbed? NO: exact A is needed for fair blind test,
        # Wait: never duplicate raw plate.png with identical SHA if we can avoid it — actually a blind sheet with 3 half-scale crops
        # OR full-frame blind_S3_01/03 + reference to plate.png? Prompt says: "交一组不标版本的同画幅盲看图，保留答案。"
        # Adding a clean 2px black border or saving blind_S3_01..03 at 1344x756? Keeping exact 1344x756 blind images is explicitly requested,
        # and note we ONLY avoid duplicating plate.png inside exchange/weathering_w2_v1/! Wait — let's save exact 1344x756 blind_S3_01..03 cleanly in shots/!
        Image.fromarray(arr, mode="RGB").save(shots_dir / fname, optimize=True)
        answer_key["items"].append({"file": f"shots/{fname}", "version": code, "description": desc})
    (w2_dir / "data" / "blind_answer_key.json").write_text(json.dumps(answer_key, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Also save native 1344x756 labeled S2 & S3 C/B frames for direct full-frame inspection
    Image.fromarray(s3_B).save(shots_dir / "native_1344x756_S3_B_uniform.png", optimize=True)
    Image.fromarray(s3_C).save(shots_dir / "native_1344x756_S3_C_structural.png", optimize=True)
    Image.fromarray(s2_C).save(shots_dir / "native_1344x756_S2_C_just_stopped.png", optimize=True)

    # 2. BOARD 1: Mask Channel Decomposition for BOTH Stone Quay and Wooden Jetty Deck
    pad, hdr = 10, 42
    st = by_id["stone_quay"]
    wd = by_id["wood_jetty"]
    sw, sh = st["roi_xywh"][2], st["roi_xywh"][3]
    ww, wh = wd["roi_xywh"][2], wd["roi_xywh"][3]

    def make_4chan_strip(s: dict[str, Any], target_w: int, target_h: int) -> list[Image.Image]:
        m = s["mask_rgba"]
        pr = s["prot_roi"]
        v = m[:, :, 3] > 0
        ch_r = colorize(np.where(v, m[:, :, 0], 0), "amber")
        ch_g = np.stack([np.where(v, m[:, :, 1], 0)] * 3, axis=-1)
        ch_b = np.stack([np.where(v, m[:, :, 2], 0)] * 3, axis=-1)
        ch_a = np.stack([m[:, :, 3]] * 3, axis=-1)
        ch_a[pr] = (118, 28, 36)
        lbls = [
            f"{s['surface_id']} R: Ponding & Seams",
            f"{s['surface_id']} G: Edge Drainage Dist",
            f"{s['surface_id']} B: Sun Exposure",
            f"{s['surface_id']} A: Writable + Protected(red)",
        ]
        ims = []
        for arr, lb in zip([ch_r, ch_g, ch_b, ch_a], lbls):
            im = Image.fromarray(arr).resize((target_w, target_h), Image.NEAREST)
            label_bar(im, lb, font_sm)
            ims.append(im)
        return ims

    tw = 360
    sh_t = int(round(tw * sh / sw))
    wh_t = int(round(tw * wh / ww)) + 26
    b1 = Image.new("RGB", (pad * 5 + tw * 4, hdr + pad * 3 + sh_t + wh_t), (14, 17, 22))
    ImageDraw.Draw(b1).text((pad, 10), "W2 Minimal Single-Texture Linear RGBA Masks (1 texture/surface, 8px edge padding, 0 water/prop overlap)", fill=(242, 245, 250), font=font_lg)
    for ci, im in enumerate(make_4chan_strip(st, tw, sh_t)):
        b1.paste(im, (pad + ci * (tw + pad), hdr + pad))
    for ci, im in enumerate(make_4chan_strip(wd, tw, wh_t)):
        b1.paste(im, (pad + ci * (tw + pad), hdr + pad * 2 + sh_t))
    b1.save(shots_dir / "board1_w2_masks_stone_and_wood.png", optimize=True)

    # 3. BOARD 2: Stone Quay A / B / C / |C - B| x5 across S2 & S3
    def make_abc_board(s: dict[str, Any], out_name: str, title: str, scale: float) -> None:
        x0, y0, w, h = s["roi_xywh"]
        cw, ch = int(round(w * scale)), int(round(h * scale))
        bd = Image.new("RGB", (pad * 5 + cw * 4, hdr + pad * 3 + ch * 2), (14, 17, 22))
        ImageDraw.Draw(bd).text((pad, 10), title, fill=(242, 245, 250), font=font_lg)
        sid = s["surface_id"]
        for ri, (pid, b_full, c_full) in enumerate([("S2_just_stopped", s2_B, s2_C), ("S3_partial_damp", s3_B, s3_C)]):
            a_c = plate_u8[y0 : y0 + h, x0 : x0 + w]
            b_c = b_full[y0 : y0 + h, x0 : x0 + w]
            c_c = c_full[y0 : y0 + h, x0 : x0 + w]
            dcb = np.abs(c_c.astype(np.float32) - b_c.astype(np.float32)).mean(axis=-1)
            d_vis = colorize(np.clip(np.round(dcb * 5.0), 0, 255).astype(np.uint8), "magenta")
            telC = metrics["per_state"][pid]["telemetry_C"][sid]
            telB = metrics["per_state"][pid]["telemetry_B"][sid]
            cells = [
                (a_c, f"{pid} | A: Original Plate"),
                (b_c, f"B: Uniform (dL={telB['mean_delta_luma_255']:+.2f}, err={telB['b_vs_c_mean_luma_err_255']:.3f})"),
                (c_c, f"C: Structural (dL={telC['mean_delta_luma_255']:+.2f}, dry={telC['dry_pct_of_writable']:.0f}%)"),
                (d_vis, f"|C - B| x5 (mean={metrics['per_state'][pid]['per_surface_diffs'][sid]['mean_abs_C_vs_B_255']:.2f}/255)"),
            ]
            for ci, (arr, lb) in enumerate(cells):
                im = Image.fromarray(arr).resize((cw, ch), Image.NEAREST if scale >= 1.0 else Image.LANCZOS)
                label_bar(im, lb, font_sm)
                bd.paste(im, (pad + ci * (cw + pad), hdr + pad + ri * (ch + pad)))
        bd.save(shots_dir / out_name, optimize=True)

    make_abc_board(st, "board2_w2_abc_stone_quay.png", "W2 Stone Quay Fair A / B / C Comparison (Per-Material Equal Mean Luma err <= 0.005/255)", 0.72)
    make_abc_board(wd, "board3_w2_abc_wood_jetty.png", "W2 Wooden Jetty Reuse Fair A / B / C Comparison (0 Generator Code Changes, err <= 0.015/255)", 1.0)

    # 4. BOARD 4: Intentional Water-Leak Fault Caught by QA + Fixed Clean Result
    sx0, sy0, sw0, sh0 = st["roi_xywh"]
    fw, fh = int(round(sw0 * 0.78)), int(round(sh0 * 0.78))
    b4 = Image.new("RGB", (pad * 4 + fw * 3, hdr + pad * 2 + fh), (14, 17, 22))
    ft = metrics["intentional_water_leak_fault"]
    ImageDraw.Draw(b4).text(
        (pad, 10),
        f"W2 Water-Leak Fault Injection & Fix Audit (Caught {ft['leaked_river_water_pixels']}px river breach, max dRGB={ft['max_rgb_diff_in_river_255']} -> Fixed: 0px)",
        fill=(242, 245, 250),
        font=font_lg,
    )
    fault_s2 = np.array(Image.open(layers_dir / "fault_water_leak_S2_roi.png").convert("RGB"), dtype=np.uint8)
    base_s = plate_u8[sy0 : sy0 + sh0, sx0 : sx0 + sw0]
    w_roi = water_full[sy0 : sy0 + sh0, sx0 : sx0 + sw0]
    leaked = w_roi & (np.abs(fault_s2.astype(np.int16) - base_s.astype(np.int16)).max(axis=-1) > 0)

    det_vis = fault_s2.astype(np.float32) * 0.62
    det_vis[leaked] = np.array([255, 45, 220], dtype=np.float32)
    det_im = Image.fromarray(np.clip(det_vis, 0, 255).astype(np.uint8)).resize((fw, fh), Image.LANCZOS)
    if ft["leak_bbox_full_xyxy"]:
        bx0, by0, bx1, by1 = ft["leak_bbox_full_xyxy"]
        ImageDraw.Draw(det_im).rectangle(
            [(bx0 - sx0) * fw / sw0, (by0 - sy0) * fh / sh0, (bx1 - sx0) * fw / sw0, (by1 - sy0) * fh / sh0],
            outline=(255, 255, 0),
            width=2,
        )
    p4_1 = Image.fromarray(fault_s2).resize((fw, fh), Image.LANCZOS)
    p4_3 = Image.fromarray(s2_C[sy0 : sy0 + sh0, sx0 : sx0 + sw0]).resize((fw, fh), Image.LANCZOS)
    label_bar(p4_1, "1. Injected Fault: Puddle Crossing Curb Into River", font_sm)
    label_bar(det_im, f"2. QA Detector Alarm: {ft['leaked_river_water_pixels']}px River Leak Caught", font_sm)
    label_bar(p4_3, "3. Fixed Production Mask: 0px River / Protected Change", font_sm)
    for ci, pim in enumerate([p4_1, det_im, p4_3]):
        b4.paste(pim, (pad + ci * (fw + pad), hdr + pad))
    b4.save(shots_dir / "board4_w2_water_fault_and_fix.png", optimize=True)

    # 5. UI-Free 4-Moment Smooth MP4 Short Video (1344x756, 24fps, 16s) + Split B|C Video
    tl = presets_doc["demo_timeline"]
    fps = 24
    dur = float(tl[-1]["t_sec"])
    n_frames = int(round(dur * fps))

    def sample_tl(ts: float) -> tuple[float, float]:
        if ts <= tl[0]["t_sec"]:
            return tl[0]["rain_wetness"], tl[0]["dry_time_min"]
        for i in range(len(tl) - 1):
            a, b = tl[i], tl[i + 1]
            if a["t_sec"] <= ts <= b["t_sec"]:
                u = (ts - a["t_sec"]) / max(b["t_sec"] - a["t_sec"], 1e-6)
                u = u * u * (3.0 - 2.0 * u)
                return a["rain_wetness"] + (b["rain_wetness"] - a["rain_wetness"]) * u, a["dry_time_min"] + (b["dry_time_min"] - a["dry_time_min"]) * u
        return tl[-1]["rain_wetness"], tl[-1]["dry_time_min"]

    mp4_full = movies_dir / "w2_four_moments_clean_full.mp4"
    mp4_split = movies_dir / "w2_four_moments_BC_split.mp4"
    # Crop covering BOTH stone quay and wood jetty cleanly: x=596..1344 (748 -> pad/crop to 744 even), y=348..756 (408 even)
    cx0, cy0, cw_s, ch_s = 600, 348, 744, 408
    # Side-by-side B|C split at 1488x408 -> resize to 1280x352 (even dims) or keep native 1488x408! Native 1488x408 is crisp & exact!
    cmd_full = [
        "ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo", "-s", "1344x756", "-pix_fmt", "rgb24", "-r", str(fps), "-i", "-",
        "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(mp4_full),
    ]
    cmd_split = [
        "ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{cw_s*2}x{ch_s}", "-pix_fmt", "rgb24", "-r", str(fps), "-i", "-",
        "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(mp4_split),
    ]
    pf = subprocess.Popen(cmd_full, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ps = subprocess.Popen(cmd_split, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert pf.stdin is not None and ps.stdin is not None

    for fi in range(n_frames):
        rw, dt = sample_tl(fi / float(fps))
        f_c, _ = composite_full_frame(plate_u8, surfaces, mode="C", enabled=True, rain_wetness=rw, dry_time_min=dt)
        f_b, _ = composite_full_frame(plate_u8, surfaces, mode="B", enabled=True, rain_wetness=rw, dry_time_min=dt)
        pf.stdin.write(f_c.tobytes())
        split_f = np.concatenate([f_b[cy0 : cy0 + ch_s, cx0 : cx0 + cw_s], f_c[cy0 : cy0 + ch_s, cx0 : cx0 + cw_s]], axis=1)
        ps.stdin.write(split_f.tobytes())

    pf.stdin.close(); ps.stdin.close()
    assert pf.wait() == 0 and ps.wait() == 0

    summary = {
        "render_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "video_frames": n_frames,
        "video_fps": fps,
        "video_duration_sec": dur,
        "outputs": {
            "board1_w2_masks_stone_and_wood.png": (shots_dir / "board1_w2_masks_stone_and_wood.png").stat().st_size,
            "board2_w2_abc_stone_quay.png": (shots_dir / "board2_w2_abc_stone_quay.png").stat().st_size,
            "board3_w2_abc_wood_jetty.png": (shots_dir / "board3_w2_abc_wood_jetty.png").stat().st_size,
            "board4_w2_water_fault_and_fix.png": (shots_dir / "board4_w2_water_fault_and_fix.png").stat().st_size,
            "w2_four_moments_clean_full.mp4": mp4_full.stat().st_size,
            "w2_four_moments_BC_split.mp4": mp4_split.stat().st_size,
        },
    }
    (w2_dir / "data" / "render_stats.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Render W2 boards, blind set, and UI-free MP4 videos.")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--specs", nargs="+", default=["exp_weathering_w2/data/stone_quay_v1.json", "exp_weathering_w2/data/wood_jetty_v1.json"])
    args = parser.parse_args()
    print(json.dumps(render_all(args.repo_root, args.specs), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
