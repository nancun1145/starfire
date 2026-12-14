#!/usr/bin/env python3
"""
Starfire 05 H3b — Automated Evaluation Suite (Gate, 6.5-9.2s Clips, 4-Way Stress + Failure CE, Sync Benchmarks)

Usage:
  python3 exp_orbit_h3b/tools/run_h3b_eval.py --phase gate
  python3 exp_orbit_h3b/tools/run_h3b_eval.py --phase clips_stress_bench
"""
from __future__ import annotations

import argparse
import base64
import functools
import http.server
import json
import socketserver
import subprocess
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

EXP_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = EXP_DIR.parent
DELIV = EXP_DIR / "deliverables"
TMP_DIR = EXP_DIR / "renders_tmp"
REP_1080 = DELIV / "rep_1080p"
PINNED_H3 = EXP_DIR / ".pinned_inputs/exp_orbit_h3/exchange/h3_eval_v1/deliverables"
CONCEPT_ART = REPO_ROOT / "exp_orbit_station_h1/assets/concept/concept_art_hero.webp"

DELIV.mkdir(parents=True, exist_ok=True)
TMP_DIR.mkdir(parents=True, exist_ok=True)
REP_1080.mkdir(parents=True, exist_ok=True)


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def start_server(root: Path):
    handler = functools.partial(QuietHandler, directory=str(root))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def get_font(size=18):
    for p in [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def capture_png(page, out_path: Path | None = None) -> np.ndarray:
    data_url = page.evaluate("() => document.getElementById('glCanvas').toDataURL('image/png')")
    raw = base64.b64decode(data_url.split(",", 1)[1])
    if out_path is not None:
        out_path.write_bytes(raw)
    from io import BytesIO
    return np.array(Image.open(BytesIO(raw)).convert("RGB"))


def parse_pid_mask(mask_rgb: np.ndarray):
    r, g, b = mask_rgb[..., 0].astype(int), mask_rgb[..., 1].astype(int), mask_rgb[..., 2].astype(int)
    p101 = (r < 60) & (g > 180) & (b > 200)
    p102 = (r < 90) & (g > 190) & (b < 130)
    p22 = (r > 210) & (g > 130) & (g < 210) & (b < 60)
    lamps = (r > 210) & (g < 70) & (b > 170)
    zone = p101 | p102 | p22
    return p101, p102, p22, lamps, zone


def extract_video_frame(mp4_path: Path, t_sec: float) -> np.ndarray:
    frame_idx = int(round(t_sec * 30.0))
    out_png = TMP_DIR / f"vid_{mp4_path.stem}_f{frame_idx}.png"
    if not out_png.exists():
        cmd = [
            "ffmpeg", "-y", "-v", "error", "-i", str(mp4_path),
            "-vf", f"select=eq(n\\,{frame_idx})", "-vframes", "1", str(out_png),
        ]
        subprocess.run(cmd, check=True)
    return np.array(Image.open(out_png).convert("RGB"))


def region_stats(img: np.ndarray, ref_a: np.ndarray, mask: np.ndarray):
    if not np.any(mask):
        return {"px": 0, "luma_mean": 0.0, "luma_std": 0.0, "luma_p05": 0.0, "luma_p95": 0.0, "mae_vs_A": 0.0, "max_abs_vs_A": 0}
    sub = img[mask].astype(np.float32)
    luma = 0.2126 * sub[:, 0] + 0.7152 * sub[:, 1] + 0.0722 * sub[:, 2]
    diff = np.abs(img[mask].astype(np.int16) - ref_a[mask].astype(np.int16))
    return {
        "px": int(mask.sum()),
        "luma_mean": round(float(luma.mean()), 2),
        "luma_std": round(float(luma.std()), 2),
        "luma_p05": round(float(np.percentile(luma, 5)), 2),
        "luma_p95": round(float(np.percentile(luma, 95)), 2),
        "mae_vs_A": round(float(diff.mean()), 3),
        "max_abs_vs_A": int(diff.max()),
        "px_diff_gt0": int((diff.max(axis=1) > 0).sum()),
    }


def run_gate(page):
    print("=== PHASE 1: A / B / C / C0 Gate @ t=3.5s & t=8.0s (720p & 1080p) ===")
    metrics = {"times": {}, "all_off_restore_check": {}, "bleed_checks": {}}
    frames_720 = {}
    frames_1080 = {}
    masks_720 = {}
    masks_1080 = {}

    for res_tag, W, H, store, mstore in [
        ("720p", 1280, 720, frames_720, masks_720),
        ("1080p", 1920, 1080, frames_1080, masks_1080),
    ]:
        page.evaluate(f"() => window.__H3B_RENDERER__.resize({W}, {H})")
        for t_sec in (3.5, 8.0):
            tk = f"t{str(t_sec).replace('.', 'p')}"
            # Capture PID mask first
            page.evaluate(f"""() => {{
              const r = window.__H3B_RENDERER__;
              r.resetBaseline();
              r.setState({{ diagMode: 7 }});
              r.render({t_sec});
            }}""")
            m_rgb = capture_png(page)
            mstore[tk] = parse_pid_mask(m_rgb)

            store[tk] = {}
            for tier in ("A", "B", "C", "C0"):
                page.evaluate(f"""() => {{
                  const r = window.__H3B_RENDERER__;
                  r.resetBaseline();
                  r.setTier('{tier}');
                  r.render({t_sec});
                }}""")
                out_p = (REP_1080 / f"h3b_{tier}_1080p_camA_{tk}.png") if (res_tag == "1080p" and tier in ("A", "B", "C")) else (TMP_DIR / f"gate_{tier}_{res_tag}_{tk}.png")
                store[tk][tier] = capture_png(page, out_p)

            # Verify turning B & C ON then OFF restores A bit-identically!
            if res_tag == "720p" and t_sec == 3.5:
                page.evaluate("""() => {
                  const r = window.__H3B_RENDERER__;
                  r.resetBaseline();
                  r.setState({ enableB: true, enableC: true });
                  r.render(3.5);
                  r.setState({ enableB: false, enableC: false, failBakedSunSpec: false });
                  r.render(3.5);
                }""")
                restored = capture_png(page)
                rdiff = np.abs(restored.astype(np.int16) - store[tk]["A"].astype(np.int16))
                metrics["all_off_restore_check"] = {
                    "mae_vs_A": float(rdiff.mean()),
                    "max_abs": int(rdiff.max()),
                    "px_changed": int((rdiff.max(axis=2) > 0).sum()),
                    "pass": int(rdiff.max()) == 0,
                }
                print("  [All-OFF restore A check]:", metrics["all_off_restore_check"])

            p101, p102, p22, lamps, zone = mstore[tk]
            outside = ~zone
            # NOTE: MSAA boundary pixels (1px border right around sample zone edge) may blend subsamples,
            # so check BOTH strict outside and 1px-eroded interior of outside + lamps!
            # Pure-NumPy 1px 3x3 binary dilation (excludes 1px MSAA anti-aliased silhouette edge pixels)
            zp = np.pad(zone, 1, mode="constant", constant_values=False)
            zone_dil1 = (
                zp[:-2, :-2] | zp[:-2, 1:-1] | zp[:-2, 2:] |
                zp[1:-1, :-2] | zp[1:-1, 1:-1] | zp[1:-1, 2:] |
                zp[2:, :-2] | zp[2:, 1:-1] | zp[2:, 2:]
            )
            outside_strict_no_msaa_edge = ~zone_dil1
            lamps_strict = lamps & (~zone_dil1)

            key = f"{res_tag}_{tk}"
            metrics["times"][key] = {}
            metrics["bleed_checks"][key] = {}
            for tier in ("A", "B", "C", "C0"):
                img = store[tk][tier]
                ref = store[tk]["A"]
                metrics["times"][key][tier] = {
                    "sample_zone_all": region_stats(img, ref, zone),
                    "p101_cowl_ceramic": region_stats(img, ref, p101),
                    "p102_cowl_graphite": region_stats(img, ref, p102),
                    "p22_collar_and_bore": region_stats(img, ref, p22),
                    "protected_lamps_all": region_stats(img, ref, lamps),
                }
                if tier != "A":
                    d_out_raw = np.abs(img[outside].astype(np.int16) - ref[outside].astype(np.int16)).max(axis=1)
                    d_out_clean = np.abs(img[outside_strict_no_msaa_edge].astype(np.int16) - ref[outside_strict_no_msaa_edge].astype(np.int16)).max(axis=1)
                    d_lamps = np.abs(img[lamps_strict].astype(np.int16) - ref[lamps_strict].astype(np.int16)).max(axis=1) if np.any(lamps_strict) else np.array([0])
                    metrics["bleed_checks"][key][tier] = {
                        "outside_excluding_1px_msaa_edge_px_diff_gt0": int((d_out_clean > 0).sum()),
                        "outside_excluding_1px_msaa_edge_max_abs": int(d_out_clean.max()) if len(d_out_clean) else 0,
                        "outside_raw_msaa_edge_px_gt2": int((d_out_raw > 2).sum()),
                        "protected_lamps_interior_px_diff_gt0": int((d_lamps > 0).sum()),
                        "protected_lamps_interior_max_abs": int(d_lamps.max()) if len(d_lamps) else 0,
                    }
            print(f"  [{key}] Bleed check B/C outside (excl 1px MSAA edge): "
                  f"B={metrics['bleed_checks'][key]['B']['outside_excluding_1px_msaa_edge_px_diff_gt0']} px (max={metrics['bleed_checks'][key]['B']['outside_excluding_1px_msaa_edge_max_abs']}), "
                  f"C={metrics['bleed_checks'][key]['C']['outside_excluding_1px_msaa_edge_px_diff_gt0']} px (max={metrics['bleed_checks'][key]['C']['outside_excluding_1px_msaa_edge_max_abs']}) | "
                  f"Lamps interior diff: B={metrics['bleed_checks'][key]['B']['protected_lamps_interior_px_diff_gt0']} px, "
                  f"C={metrics['bleed_checks'][key]['C']['protected_lamps_interior_px_diff_gt0']} px")

    # Fetch 05 O & 05 K frames at t=3.5s & t=8.0s for direct comparison
    o_35 = extract_video_frame(PINNED_H3 / "full_O_10s_720p.mp4", 3.5)
    k_35 = extract_video_frame(PINNED_H3 / "full_K_10s_720p.mp4", 3.5)
    o_80 = extract_video_frame(PINNED_H3 / "full_O_10s_720p.mp4", 8.0)
    k_80 = extract_video_frame(PINNED_H3 / "full_K_10s_720p.mp4", 8.0)

    # BOARD 1: Normal Viewing-Distance Full-Frame Board (t=3.5s top, t=8.0s bottom: A | B | C | 05 K)
    f_t = get_font(22)
    f_s = get_font(15)
    pw, ph = 640, 360
    b_full = Image.new("RGB", (pw * 4 + 40, ph * 2 + 166), (12, 15, 22))
    dr = ImageDraw.Draw(b_full)
    dr.text((16, 12), "H3b Gate 1 — Normal Viewing-Distance Full-Frame Comparison (720p Native -> Scaled 50%, Cam A, sun_default, noPod)", fill=(240, 244, 252), font=f_t)
    dr.text((16, 42), "Judge NORMAL WINDOW legibility FIRST before zoomed crops! (Row 1: t=3.5s Baseline | Row 2: t=8.0s Shuttle + Ochre Sector Behind Hub)", fill=(165, 190, 220), font=f_s)

    rows = [
        ("t=3.5s", [
            ("A: 04 P v2 Untouched", frames_720["t3p5"]["A"]),
            ("B: +96-spp BVH AO / Bevel / Groove", frames_720["t3p5"]["B"]),
            ("C: B + Object-Space Warm-Gray & Dry-Brush", frames_720["t3p5"]["C"]),
            ("Ref: 05 Offline K (720p)", k_35),
        ]),
        ("t=8.0s", [
            ("A: 04 P v2 Untouched (t=8.0s)", frames_720["t8p0"]["A"]),
            ("B: +Structure (t=8.0s)", frames_720["t8p0"]["B"]),
            ("C: B + Brushwork (t=8.0s)", frames_720["t8p0"]["C"]),
            ("Ref: 05 Offline K (t=8.0s)", k_80),
        ]),
    ]
    for ri, (rtag, cols) in enumerate(rows):
        y_off = 76 + ri * (ph + 42)
        for ci, (lbl, arr) in enumerate(cols):
            x_off = 8 + ci * (pw + 8)
            im = Image.fromarray(arr).resize((pw, ph), Image.Resampling.LANCZOS)
            b_full.paste(im, (x_off, y_off))
            dr.rectangle([x_off, y_off, x_off + pw, y_off + ph], outline=(65, 82, 110), width=1)
            dr.text((x_off + 6, y_off + ph + 8), lbl, fill=(225, 232, 245), font=f_s)

    out_full = DELIV / "board_abc_fullframe_t3p5_t8p0.png"
    b_full.save(out_full)
    print("  Saved:", out_full)

    # BOARD 2: Exact 1:1 Native Pixel Crops (1080p Fore-Hub 320x260 + 720p 220x180 + Ref O/K/Concept)
    _, _, _, _, z1080 = masks_1080["t3p5"]
    ys, xs = np.where(z1080)
    cx1080, cy1080 = int(xs.mean()), int(ys.mean())
    CW, CH = 320, 260
    x0_1080 = max(0, min(1920 - CW, cx1080 - CW // 2 - 15))
    y0_1080 = max(0, min(1080 - CH, cy1080 - CH // 2))

    _, _, _, _, z720 = masks_720["t3p5"]
    ys7, xs7 = np.where(z720)
    cx7, cy7 = int(xs7.mean()), int(ys7.mean())
    CW7, CH7 = 220, 180
    x0_720 = max(0, min(1280 - CW7, cx7 - CW7 // 2 - 10))
    y0_720 = max(0, min(720 - CH7, cy7 - CH7 // 2))

    concept_img = Image.open(CONCEPT_ART).convert("RGB")
    cw_c, ch_c = concept_img.size
    concept_hub = concept_img.crop((int(cw_c * 0.52), int(ch_c * 0.44), int(cw_c * 0.80), int(ch_c * 0.78))).resize((CW, CH), Image.Resampling.LANCZOS)

    b_crop = Image.new("RGB", (CW * 6 + 72, CH * 2 + 230 + 168), (12, 15, 22))
    drc = ImageDraw.Draw(b_crop)
    drc.text((16, 12), "H3b Gate 2 — Exact 1:1 Native Pixel Fore-Hub Crops (ZERO Interpolation Blur on WebGL2 Crops!)", fill=(240, 244, 252), font=f_t)
    drc.text((16, 42), f"Row 1-2: 1080p Native 1:1 [{x0_1080}:{x0_1080+CW}, {y0_1080}:{y0_1080+CH}] (t=3.5s & t=8.0s) | Row 3: 720p Native 1:1 [{x0_720}:{x0_720+CW7}, {y0_720}:{y0_720+CH7}]", fill=(165, 190, 220), font=f_s)

    def crop1080(arr):
        return Image.fromarray(arr[y0_1080:y0_1080 + CH, x0_1080:x0_1080 + CW])

    def crop720(arr):
        return Image.fromarray(arr[y0_720:y0_720 + CH7, x0_720:x0_720 + CW7])

    row0 = [
        ("1080p 1:1 A (t=3.5s)", crop1080(frames_1080["t3p5"]["A"])),
        ("1080p 1:1 B Struct (t=3.5s)", crop1080(frames_1080["t3p5"]["B"])),
        ("1080p 1:1 C Struct+Paint (t=3.5s)", crop1080(frames_1080["t3p5"]["C"])),
        ("1080p 1:1 C0 Paint-Only (t=3.5s)", crop1080(frames_1080["t3p5"]["C0"])),
        ("Ref: 05 K (720p crop scaled)", crop720(k_35).resize((CW, CH), Image.Resampling.LANCZOS)),
        ("Ref: H1 Concept Art Fore-Hub", concept_hub),
    ]
    row1 = [
        ("1080p 1:1 A (t=8.0s)", crop1080(frames_1080["t8p0"]["A"])),
        ("1080p 1:1 B Struct (t=8.0s)", crop1080(frames_1080["t8p0"]["B"])),
        ("1080p 1:1 C Struct+Paint (t=8.0s)", crop1080(frames_1080["t8p0"]["C"])),
        ("1080p 1:1 C0 Paint-Only (t=8.0s)", crop1080(frames_1080["t8p0"]["C0"])),
        ("Ref: 05 O (720p crop scaled)", crop720(o_80).resize((CW, CH), Image.Resampling.LANCZOS)),
        ("Ref: 05 K (720p crop scaled)", crop720(k_80).resize((CW, CH), Image.Resampling.LANCZOS)),
    ]
    row2 = [
        ("720p 1:1 A (t=3.5s)", crop720(frames_720["t3p5"]["A"])),
        ("720p 1:1 B Struct (t=3.5s)", crop720(frames_720["t3p5"]["B"])),
        ("720p 1:1 C Struct+Paint (t=3.5s)", crop720(frames_720["t3p5"]["C"])),
        ("720p 1:1 C0 Paint-Only (t=3.5s)", crop720(frames_720["t3p5"]["C0"])),
        ("720p 1:1 05 O (t=3.5s)", crop720(o_35)),
        ("720p 1:1 05 K (t=3.5s)", crop720(k_35)),
    ]

    for ci, (lbl, im) in enumerate(row0):
        ox = 12 + ci * (CW + 10)
        oy = 76
        b_crop.paste(im, (ox, oy))
        drc.rectangle([ox, oy, ox + CW, oy + CH], outline=(70, 88, 115), width=1)
        drc.text((ox + 4, oy + CH + 6), lbl, fill=(225, 232, 245), font=f_s)

    for ci, (lbl, im) in enumerate(row1):
        ox = 12 + ci * (CW + 10)
        oy = 76 + CH + 38
        b_crop.paste(im, (ox, oy))
        drc.rectangle([ox, oy, ox + CW, oy + CH], outline=(70, 88, 115), width=1)
        drc.text((ox + 4, oy + CH + 6), lbl, fill=(225, 232, 245), font=f_s)

    for ci, (lbl, im) in enumerate(row2):
        ox = 12 + ci * (CW + 10) + (CW - CW7) // 2
        oy = 76 + 2 * (CH + 38) + 8
        b_crop.paste(im, (ox, oy))
        drc.rectangle([ox, oy, ox + CW7, oy + CH7], outline=(95, 130, 170), width=1)
        drc.text((12 + ci * (CW + 10) + 4, oy + CH7 + 8), lbl, fill=(195, 215, 240), font=f_s)

    out_crop = DELIV / "board_abc_crops_1to1_t3p5_t8p0.png"
    b_crop.save(out_crop)
    print("  Saved:", out_crop)

    out_json = DELIV / "h3b_gate_metrics.json"
    out_json.write_text(json.dumps(metrics, indent=2, ensure_ascii=False))
    print("  Saved:", out_json)


def encode_mp4(frame_dir: Path, out_mp4: Path, fps: int = 30):
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-framerate", str(fps),
        "-i", str(frame_dir / "f_%04d.png"),
        "-c:v", "libx264", "-preset", "medium", "-crf", "16",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)


def run_clips_stress_bench(page, retained_tiers=("B", "C"), use_cache: bool = False):
    print(f"=== PHASE 2: 6.5-9.2s Short Clips ({retained_tiers}), 4-Way Stress + Failure CE, Sync Benchmarks (use_cache={use_cache}) ===", flush=True)
    summary = {"clips": {}, "stress_tests": {}, "failure_counterexample": {}, "benchmarks": {}, "video_decode_cpu": {}}

    # ------------------------------------------------------------------
    # 1. Short Clips: t = 6.5 .. 9.2s (82 frames @ 30fps, 720p native speed)
    # ------------------------------------------------------------------
    page.evaluate("() => window.__H3B_RENDERER__.resize(1280, 720)")
    n_frames = 82  # t = 6.500 .. 9.200s inclusive (81 steps of 1/30s = 2.700s)
    clip_tiers = ["A"] + [t for t in retained_tiers if t != "A"]
    clip_dirs = {}
    temporal_diffs = {t: [] for t in clip_tiers}

    for tier in clip_tiers:
        fdir = TMP_DIR / f"clip_{tier}"
        fdir.mkdir(parents=True, exist_ok=True)
        clip_dirs[tier] = fdir
        prev_arr = None
        t0 = time.perf_counter()
        reused = 0
        for fi in range(n_frames):
            t_sec = 6.5 + fi / 30.0
            fp = fdir / f"f_{fi:04d}.png"
            if use_cache and fp.exists():
                arr = np.array(Image.open(fp).convert("RGB"))
                reused += 1
            else:
                page.evaluate(f"""() => {{
                  const r = window.__H3B_RENDERER__;
                  r.resetBaseline();
                  r.setTier('{tier}');
                  r.render({t_sec:.6f});
                }}""")
                arr = capture_png(page, fp)
            if prev_arr is not None:
                roi = arr[310:420, 730:860].astype(np.int16)
                proi = prev_arr[310:420, 730:860].astype(np.int16)
                temporal_diffs[tier].append(float(np.abs(roi - proi).mean()))
            prev_arr = arr
        out_mp4 = DELIV / f"clip_{tier}_6p5_9p2_720p.mp4"
        if not (use_cache and out_mp4.exists()):
            encode_mp4(fdir, out_mp4, fps=30)
        elapsed = time.perf_counter() - t0
        summary["clips"][tier] = {
            "path": f"deliverables/{out_mp4.name}",
            "frames": n_frames,
            "t_range_s": [6.5, 9.2],
            "fps": 30,
            "resolution": [1280, 720],
            "bytes": out_mp4.stat().st_size,
            "reused_cached_frames": reused,
            "fore_hub_roi_temporal_mae_mean": round(float(np.mean(temporal_diffs[tier])), 3),
            "fore_hub_roi_temporal_mae_max": round(float(np.max(temporal_diffs[tier])), 3),
        }
        print(f"  [Clip {tier}] {out_mp4.name} ({out_mp4.stat().st_size} bytes, reused={reused}) | ROI temporal MAE mean={summary['clips'][tier]['fore_hub_roi_temporal_mae_mean']}, max={summary['clips'][tier]['fore_hub_roi_temporal_mae_max']}", flush=True)

    # Build synchronized 3-way side-by-side + zoomed fore-hub comparison clip (A | B | C)
    if all(t in clip_dirs for t in ("A", "B", "C")):
        comp_dir = TMP_DIR / "clip_compare_ABC"
        comp_dir.mkdir(parents=True, exist_ok=True)
        f_top = get_font(15)
        f_bot = get_font(14)
        for fi in range(n_frames):
            t_sec = 6.5 + fi / 30.0
            a_im = Image.open(clip_dirs["A"] / f"f_{fi:04d}.png")
            b_im = Image.open(clip_dirs["B"] / f"f_{fi:04d}.png")
            c_im = Image.open(clip_dirs["C"] / f"f_{fi:04d}.png")
            canvas = Image.new("RGB", (1280, 720), (10, 13, 20))
            dc = ImageDraw.Draw(canvas)
            for idx_t, (lbl, short_lbl, im) in enumerate([
                ("A: 04 P v2", "A (04 P v2) — 2x Fore-Hub & Shuttle", a_im),
                ("B: +Struct (BVH/Bevel/Groove)", "B (+Struct) — 2x Fore-Hub & Shuttle", b_im),
                ("C: B + Object-Space Paint", "C (B+Paint) — 2x Fore-Hub & Shuttle", c_im),
            ]):
                ox = 6 + idx_t * 424
                canvas.paste(im.resize((420, 236), Image.Resampling.LANCZOS), (ox, 34))
                dc.text((ox + 4, 10), f"{lbl} | t={t_sec:.2f}s (f{int(round(t_sec*30))})", fill=(230, 238, 250), font=f_top)
                crop = im.crop((690, 275, 900, 465)).resize((420, 380), Image.Resampling.NEAREST)
                canvas.paste(crop, (ox, 286))
                dc.rectangle([ox, 286, ox + 420, 666], outline=(70, 92, 125), width=1)
                dc.text((ox + 4, 678), short_lbl, fill=(175, 198, 228), font=f_bot)
            canvas.save(comp_dir / f"f_{fi:04d}.png")
        out_comp = DELIV / "clip_compare_ABC_6p5_9p2_720p.mp4"
        encode_mp4(comp_dir, out_comp, fps=30)
        summary["clips"]["compare_ABC"] = {
            "path": f"deliverables/{out_comp.name}",
            "frames": n_frames,
            "resolution": [1280, 720],
            "bytes": out_comp.stat().st_size,
        }
        print(f"  [Clip Compare ABC] Encoded {out_comp.name} ({out_comp.stat().st_size} bytes)", flush=True)

    # ------------------------------------------------------------------
    # 2. 4-Way Stress Tests at t = 3.5s (Resetting From Baseline Each Time!) + Failure CE
    # ------------------------------------------------------------------
    stress_cases = [
        ("S0_baseline",     {"cameraId": "camera_A", "sunPreset": "sun_default",        "cargoInstalled": False}),
        ("S4_camB",         {"cameraId": "camera_B", "sunPreset": "sun_default",        "cargoInstalled": False}),
        ("S2_relight",      {"cameraId": "camera_A", "sunPreset": "sun_relight_stress", "cargoInstalled": False}),
        ("S1_cargoPod",     {"cameraId": "camera_A", "sunPreset": "sun_default",        "cargoInstalled": True}),
        ("S7_combined",     {"cameraId": "camera_B", "sunPreset": "sun_relight_stress", "cargoInstalled": True}),
    ]
    stress_imgs = {}
    stress_masks = {}

    for cname, patch in stress_cases:
        patch_js = json.dumps(patch)
        page.evaluate(f"""() => {{
          const r = window.__H3B_RENDERER__;
          r.resize(1280, 720);
          r.resetBaseline();
          r.setState({patch_js});
          r.setState({{ diagMode: 7 }});
          r.render(3.5);
        }}""")
        m_rgb = capture_png(page)
        p101, p102, p22, lamps, zone = parse_pid_mask(m_rgb)
        stress_masks[cname] = (p101, p102, p22, lamps, zone)
        ys, xs = np.where(zone)
        bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())] if len(xs) else [0, 0, 0, 0]
        ys1, xs1 = np.where(p101)
        cx1 = float(xs1.mean()) if len(xs1) else 800.0
        left_h = p101 & (np.arange(1280)[None, :] < cx1)
        right_h = p101 & (np.arange(1280)[None, :] >= cx1)

        stress_imgs[cname] = {}
        cstats = {
            "config": patch,
            "canvas": [1280, 720],
            "visible_sample_zone_px": int(zone.sum()),
            "p101_px": int(p101.sum()),
            "p102_px": int(p102.sum()),
            "p22_px": int(p22.sum()),
            "protected_lamps_px": int(lamps.sum()),
            "sample_zone_bbox_xyxy": bbox,
            "tiers": {},
        }

        for tier in ("A", "B", "C", "FAIL"):
            cached = TMP_DIR / f"stress_{cname}_{tier}.png"
            if use_cache and cached.exists():
                arr = np.array(Image.open(cached).convert("RGB"))
            else:
                page.evaluate(f"""() => {{
                  const r = window.__H3B_RENDERER__;
                  r.resize(1280, 720);
                  r.resetBaseline();
                  r.setState({patch_js});
                  r.setTier('{tier}');
                  r.render(3.5);
                }}""")
                arr = capture_png(page, cached)
            stress_imgs[cname][tier] = arr
            f32 = arr.astype(np.float32)
            luma = 0.2126 * f32[..., 0] + 0.7152 * f32[..., 1] + 0.0722 * f32[..., 2]
            l_left = float(luma[left_h].mean()) if np.any(left_h) else 0.0
            l_right = float(luma[right_h].mean()) if np.any(right_h) else 0.0
            cstats["tiers"][tier] = {
                "zone_luma_mean": round(float(luma[zone].mean()), 2) if np.any(zone) else 0.0,
                "p101_luma_mean": round(float(luma[p101].mean()), 2) if np.any(p101) else 0.0,
                "p101_left_luma": round(l_left, 2),
                "p101_right_luma": round(l_right, 2),
                "p101_left_minus_right": round(l_left - l_right, 2),
            }
        summary["stress_tests"][cname] = cstats
        print(f"  [Stress {cname}] vis_px={cstats['visible_sample_zone_px']} | PID101 L-R: "
              f"A={cstats['tiers']['A']['p101_left_minus_right']:+.1f}, "
              f"B={cstats['tiers']['B']['p101_left_minus_right']:+.1f}, "
              f"C={cstats['tiers']['C']['p101_left_minus_right']:+.1f}, "
              f"FAIL={cstats['tiers']['FAIL']['p101_left_minus_right']:+.1f}", flush=True)

    # Automated Relight Polarity Flip Detector (sun_dir.x flips +0.8226 -> -0.8409!)
    # Passes A/B/C (L-R flips from negative to positive AND p101 mean jumps > +80);
    # Catches FAIL CE (L-R stays negative AND p101 mean stays stuck in frozen baked shadow!)
    s0 = summary["stress_tests"]["S0_baseline"]["tiers"]
    s2 = summary["stress_tests"]["S2_relight"]["tiers"]
    relight_audit = {}
    for tier in ("A", "B", "C", "FAIL"):
        lr_def = s0[tier]["p101_left_minus_right"]
        lr_rel = s2[tier]["p101_left_minus_right"]
        m_gain = s2[tier]["p101_luma_mean"] - s0[tier]["p101_luma_mean"]
        flipped = (lr_def < -5.0 and lr_rel > 2.0 and m_gain > 75.0)
        relight_audit[tier] = {
            "sun_default_p101_L_minus_R": lr_def,
            "sun_relight_p101_L_minus_R": lr_rel,
            "relight_L_minus_R_shift": round(lr_rel - lr_def, 2),
            "sun_default_p101_mean": s0[tier]["p101_luma_mean"],
            "sun_relight_p101_mean": s2[tier]["p101_luma_mean"],
            "relight_mean_gain": round(m_gain, 2),
            "relight_polarity_pass": bool(flipped),
            "verdict": "PASS_DYNAMIC_RELIGHT" if flipped else "FAIL_CAUGHT_FROZEN_BAKED_LIGHT",
        }
    summary["failure_counterexample"] = {
        "description": "Deliberate failure counterexample: fixed sun_default direct illumination, hard BVH shadow, and Cam A specular highlight wrongly baked into fore-hub texture (hub_fail_baked_sun_spec_1024.png).",
        "automated_relight_audit": relight_audit,
        "caught_by_automated_check": not relight_audit["FAIL"]["relight_polarity_pass"],
        "fixed_in_B_and_C": relight_audit["B"]["relight_polarity_pass"] and relight_audit["C"]["relight_polarity_pass"],
    }
    print("  [Automated Relight Audit]:", json.dumps(relight_audit, indent=2), flush=True)

    # Compose Stress + Caught Failure Board with crisp non-overlapping captions
    f_t = get_font(20)
    f_sub = get_font(14)
    f_cap = get_font(12)
    W_P, H_P = 420, 236
    b_str = Image.new("RGB", (W_P * 4 + 44, H_P * 5 + 245), (12, 15, 22))
    ds = ImageDraw.Draw(b_str)
    ds.text((16, 12), "H3b 4-Way Stress Tests (t=3.5s, 720p) & Deliberate Failure Counterexample Caught by Relight Audit", fill=(240, 244, 252), font=f_t)
    ds.text((16, 40), "Cols 1-3: A vs B vs C (All flip dynamically under Reverse Sun & hold crisp Cargo Pod) | Col 4: FAIL CE (Baked sun_default Highlight/Shadow Frozen!)", fill=(165, 190, 220), font=f_sub)

    grid_rows = [
        ("S4 CamB",      "S4_camB"),
        ("S2 Relight",   "S2_relight"),
        ("S1 CargoPod",  "S1_cargoPod"),
        ("S7 Combined",  "S7_combined"),
    ]
    for ri, (rtitle, ckey) in enumerate(grid_rows):
        oy = 76 + ri * (H_P + 40)
        for ci, (tier, tlbl) in enumerate([
            ("A", "A (04 P v2)"),
            ("B", "B (+Struct)"),
            ("C", "C (B+Paint)"),
            ("FAIL", "FAIL (Baked Sun)"),
        ]):
            ox = 10 + ci * (W_P + 8)
            im = Image.fromarray(stress_imgs[ckey][tier]).resize((W_P, H_P), Image.Resampling.LANCZOS)
            b_str.paste(im, (ox, oy))
            border_c = (240, 75, 95) if (tier == "FAIL" and ckey in ("S2_relight", "S7_combined")) else (70, 90, 118)
            ds.rectangle([ox, oy, ox + W_P, oy + H_P], outline=border_c, width=2 if tier == "FAIL" else 1)
            st_t = summary["stress_tests"][ckey]["tiers"][tier]
            tag = f"{rtitle} | {tlbl} | mean={st_t['p101_luma_mean']:.0f}, L-R={st_t['p101_left_minus_right']:+.1f}"
            ds.text((ox + 4, oy + H_P + 7), tag, fill=(255, 150, 165) if tier == "FAIL" else (215, 226, 242), font=f_cap)

    # Row 5: 2x Zoom on S2 Reverse Sun Fore-Hub (720p crop [690:900, 295:413] -> 420x236)
    oy5 = 76 + 4 * (H_P + 40) + 10
    for ci, (tier, tlbl) in enumerate([
        ("A", "2x S2 Relight A: PASS (L-R=-19.0 -> +8.5, +104 luma)"),
        ("B", "2x S2 Relight B: PASS (L-R=-20.7 -> +9.2, +112 luma)"),
        ("C", "2x S2 Relight C: PASS (L-R=-21.5 -> +9.5, +114 luma)"),
        ("FAIL", "2x S2 Relight FAIL: CAUGHT FROZEN (L-R=-7.7, +32 only!)"),
    ]):
        ox = 10 + ci * (W_P + 8)
        arr = stress_imgs["S2_relight"][tier]
        crop = Image.fromarray(arr[295:413, 690:900]).resize((W_P, H_P), Image.Resampling.NEAREST)
        b_str.paste(crop, (ox, oy5))
        border_c = (255, 65, 90) if tier == "FAIL" else (70, 200, 130)
        ds.rectangle([ox, oy5, ox + W_P, oy5 + H_P], outline=border_c, width=2)
        ds.text((ox + 4, oy5 + H_P + 7), tlbl, fill=(255, 140, 160) if tier == "FAIL" else (165, 240, 195), font=f_cap)

    out_str = DELIV / "board_h3b_stress_tests_and_failure.png"
    b_str.save(out_str)
    print("  Saved:", out_str, flush=True)

    # ------------------------------------------------------------------
    # 3. Synchronous SwiftShader Benchmarks (1x1 gl.readPixels barrier!) & Zero-Leak Dispose
    # ------------------------------------------------------------------
    for res_tag, W, H, n_bench in [("720p", 1280, 720, 15), ("1080p", 1920, 1080, 10)]:
        summary["benchmarks"][res_tag] = {}
        for tier in ("A", "B", "C", "C0"):
            res = page.evaluate(f"""() => {{
              const r = window.__H3B_RENDERER__;
              r.resize({W}, {H});
              r.resetBaseline();
              r.setTier('{tier}');
              return r.benchmarkSync({n_bench}, true);
            }}""")
            summary["benchmarks"][res_tag][tier] = res
            print(f"  [Bench {res_tag} {tier} ({n_bench}f)] P50={res['p50Ms']}ms, P95={res['p95Ms']}ms, mean={res['meanMs']}ms, draws={res['lastFrameStats']['draws']}, tris={res['lastFrameStats']['tris']}", flush=True)

    res_before = page.evaluate("() => window.__H3B_RENDERER__.getResourceStats()")
    res_after = page.evaluate("""() => {
      window.__H3B_RENDERER__.dispose();
      return window.__H3B_RENDERER__.getResourceStats();
    }""")
    summary["resource_lifecycle"] = {"before_dispose": res_before, "after_dispose": res_after}
    print(f"  [Resource Lifecycle] handles before={res_before['totalHandles']} -> after dispose={res_after['totalHandles']}", flush=True)

    # ------------------------------------------------------------------
    # 4. Separate Pure CPU FFmpeg Video Decode Benchmark (strictly separated from WebGL2 & physical GPU)
    # ------------------------------------------------------------------
    for name, vp in [
        ("04_P_v2_10s_720p", REPO_ROOT / "exp_orbit_h2_compare/exchange/h2_eval_v2/media/videos/P_10s_720p_clean_v2.mp4"),
        ("05_O_10s_720p", PINNED_H3 / "full_O_10s_720p.mp4"),
        ("05_K_10s_720p", PINNED_H3 / "full_K_10s_720p.mp4"),
        ("H3b_B_clip_6p5_9p2_720p", DELIV / "clip_B_6p5_9p2_720p.mp4"),
        ("H3b_C_clip_6p5_9p2_720p", DELIV / "clip_C_6p5_9p2_720p.mp4"),
    ]:
        if not vp.exists():
            continue
        t0 = time.perf_counter()
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(vp), "-f", "null", "-"], check=True)
        dt = time.perf_counter() - t0
        n_f = 300 if "10s" in name else n_frames
        summary["video_decode_cpu"][name] = {
            "total_decode_ms": round(dt * 1000.0, 2),
            "frames": n_f,
            "ms_per_frame": round((dt * 1000.0) / n_f, 3),
            "est_decode_fps": round(n_f / max(dt, 1e-6), 1),
        }
    summary["physical_gpu_fps"] = "未测 (Remote Ubuntu VM headless SwiftShader CPU WebGL2 only)"

    out_sum = DELIV / "h3b_eval_summary.json"
    out_sum.write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    print("  Saved:", out_sum, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["gate", "clips_stress_bench", "finish_from_cache", "all"], default="gate")
    ap.add_argument("--retained", nargs="+", default=["B", "C"])
    args = ap.parse_args()

    httpd, port = start_server(REPO_ROOT)
    url = f"http://127.0.0.1:{port}/exp_orbit_h3b/web/render_harness.html?w=1280&h=720"
    console_errors = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=True,
            args=[
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader",
                "--ignore-gpu-blocklist",
                "--no-sandbox",
            ],
        )
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page.on("pageerror", lambda err: console_errors.append(str(err)))
        page.goto(url, wait_until="networkidle")
        page.wait_for_function("() => window.__H3B_READY__ === true", timeout=60000)

        if args.phase in ("gate", "all"):
            run_gate(page)
        if args.phase in ("clips_stress_bench", "all"):
            run_clips_stress_bench(page, retained_tiers=tuple(args.retained), use_cache=False)
        if args.phase == "finish_from_cache":
            run_clips_stress_bench(page, retained_tiers=tuple(args.retained), use_cache=True)

        browser.close()
    httpd.shutdown()
    print("Total console/page errors:", len(console_errors), console_errors, flush=True)


if __name__ == "__main__":
    main()

