#!/usr/bin/env python3
"""
Starfire 06 Patch (04-H2-Fix) — Original-Speed Short Before/After Clips & Fixed 10s P / R_manual Videos.

Outputs under `deliverables/fix_v2/videos/`:
  1. `shuttle_fix_closeup_before_after_7_4_to_9_2s.mp4`:
       Original-speed 30fps (55 frames, 1.83s, 1280x720) side-by-side Before (legacy bug) vs
       After (fixed depth+stencil prepass) on `bore_entry` docking close-up.
  2. `shuttle_fix_hero_fade_segments_P.mp4`:
       Original-speed 30fps (75 frames, 2.50s, 1280x720) side-by-side zoomed shuttle corridor on
       Camera A covering start fade-in (0.00..0.67s) and docking fade-out (7.43..9.20s).
  3. `P_10s_720p_clean_v2.mp4` & `R_manual_10s_720p_clean_v2.mp4`:
       Clean unlabeled 1280x720 30fps (300 frames, 10.00s) final hero videos with fixed shuttle fade,
       exact t=10.0s -> t=0.0s wrap check (max_rgb_diff == 0), unaffected-frame 0-diff proof vs legacy,
       and independent PyAV H.264 decode benchmarks. (Does NOT re-record H1!)
"""

import argparse
import base64
import io
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import av
from PIL import Image, ImageChops, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

COMPARE_ROOT = Path(__file__).resolve().parents[1]
VID_DIR = COMPARE_ROOT / "deliverables" / "fix_v2" / "videos"


def decode_data_url(data_url: str) -> Image.Image:
    _, b64 = data_url.split(",", 1)
    return Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")


def wait_server(url: str, timeout: float = 15.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.15)
    raise RuntimeError(f"Server did not start at {url}")


def get_font(sz: int):
    for fp in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        if Path(fp).exists():
            return ImageFont.truetype(fp, sz)
    return ImageFont.load_default()


def benchmark_video_decode(mp4_path: Path):
    t0 = time.perf_counter()
    frames = 0
    w = h = 0
    times = []
    with av.open(str(mp4_path)) as container:
        stream = container.streams.video[0]
        for frame in container.decode(stream):
            f0 = time.perf_counter()
            img = frame.to_rgb()
            if frames == 0:
                w, h = img.width, img.height
            times.append((time.perf_counter() - f0) * 1000.0)
            frames += 1
    total_ms = (time.perf_counter() - t0) * 1000.0
    times.sort()
    p50 = times[len(times) // 2] if times else 0.0
    p95 = times[min(len(times) - 1, int(len(times) * 0.95))] if times else 0.0
    return {
        "file": mp4_path.name,
        "bytes": mp4_path.stat().st_size,
        "width": w,
        "height": h,
        "frames": frames,
        "total_decode_ms": round(total_ms, 2),
        "mean_ms_per_frame": round(total_ms / max(1, frames), 3),
        "p50_rgb_conv_ms": round(p50, 3),
        "p95_rgb_conv_ms": round(p95, 3),
        "decode_fps": round(frames / max(1e-6, total_ms / 1000.0), 2),
    }


def make_side_by_side(im_left: Image.Image, im_right: Image.Image, crop_box, title_l: str, title_r: str, footer: str) -> Image.Image:
    W, H = 1280, 720
    out = Image.new("RGB", (W, H), (10, 14, 22))
    cl = im_left.crop(crop_box).resize((636, 636), Image.Resampling.LANCZOS)
    cr = im_right.crop(crop_box).resize((636, 636), Image.Resampling.LANCZOS)
    out.paste(cl, (2, 42))
    out.paste(cr, (642, 42))
    draw = ImageDraw.Draw(out)
    f_hdr = get_font(18)
    f_sub = get_font(15)
    draw.rectangle([0, 0, 639, 40], fill=(70, 22, 22))
    draw.rectangle([640, 0, 1279, 40], fill=(18, 56, 36))
    draw.text((14, 10), title_l, fill=(255, 220, 220), font=f_hdr)
    draw.text((654, 10), title_r, fill=(215, 255, 225), font=f_hdr)
    draw.rectangle([0, 680, 1279, 719], fill=(14, 20, 32))
    draw.text((14, 690), footer, fill=(210, 224, 245), font=f_sub)
    draw.line([(640, 0), (640, 680)], fill=(230, 180, 70), width=2)
    return out


def capture_clip1(page):
    # Clip 1: Docking close-up (bore_entry), t = 7.40 .. 9.20 s @ 30fps (55 frames)
    out1 = VID_DIR / "shuttle_fix_closeup_before_after_7_4_to_9_2s.mp4"
    t0 = time.perf_counter()
    container = av.open(str(out1), mode="w")
    stream = container.add_stream("libx264", rate=30)
    stream.width, stream.height, stream.pix_fmt = 1280, 720, "yuv420p"
    stream.options = {"crf": "18", "preset": "medium"}

    crop_bore = (500, 160, 1220, 720)
    page.evaluate("() => window.__h2Compare.resetStateOnly()")
    page.evaluate("(p) => window.__h2Compare.setState(p)", {"cowlCandidate": "P", "inspectView": "bore_entry", "sunPreset": "sun_default"})
    for fi in range(222, 277):  # 7.400s to 9.200s
        ts = fi / 30.0
        sh = page.evaluate("(t) => window.__h2Compare.evalShuttleState(t)", ts)
        im_leg = decode_data_url(page.evaluate("(p) => window.__h2Compare.captureState(p)", {"legacyShuttleFade": True, "timeSec": ts}))
        im_fix = decode_data_url(page.evaluate("(p) => window.__h2Compare.captureState(p)", {"legacyShuttleFade": False, "timeSec": ts}))
        frame_img = make_side_by_side(
            im_leg, im_fix, crop_bore,
            "BEFORE (v1 Legacy depthMask=false — Self-Occlusion Bug)",
            "AFTER (v2 Fixed Depth+Stencil Prepass — Single Blend)",
            f"bore_entry | P | F1+F3 | Original 30fps | t = {ts:.3f} s | alpha = {sh['alpha']:.4f} | z = {sh['pos'][2]:.2f} m",
        )
        for pkt in stream.encode(av.VideoFrame.from_image(frame_img)):
            container.mux(pkt)
    for pkt in stream.encode():
        container.mux(pkt)
    container.close()
    res = {
        "file": out1.name,
        "time_range_s": [7.4, 9.2],
        "frames": 55,
        "fps": 30,
        "capture_wall_s": round(time.perf_counter() - t0, 2),
        "decode_benchmark": benchmark_video_decode(out1),
    }
    print(f"[Clip 1] {out1.name}: 55 frames, wall={res['capture_wall_s']}s", flush=True)
    return res


def capture_clip2(page):
    # Clip 2: Hero Camera A zoomed shuttle corridor (fade-in 0.00..0.67s + fade-out 7.43..9.20s, 75 frames @ 30fps)
    out2 = VID_DIR / "shuttle_fix_hero_fade_segments_P.mp4"
    t0 = time.perf_counter()
    container = av.open(str(out2), mode="w")
    stream = container.add_stream("libx264", rate=30)
    stream.width, stream.height, stream.pix_fmt = 1280, 720, "yuv420p"
    stream.options = {"crf": "18", "preset": "medium"}

    page.evaluate("() => window.__h2Compare.resetStateOnly()")
    page.evaluate("(p) => window.__h2Compare.setState(p)", {"cowlCandidate": "P", "cameraId": "camera_A", "inspectView": "spec", "sunPreset": "sun_default"})
    segments = [
        ("FADE-IN (0.00-0.67s)", range(0, 21), (980, 360, 1280, 660)),
        ("DOCKING FADE-OUT (7.43-9.20s)", range(223, 277), (650, 220, 1050, 620)),
    ]
    n_tot = 0
    for seg_lbl, r_frames, crop_box in segments:
        for fi in r_frames:
            ts = fi / 30.0
            sh = page.evaluate("(t) => window.__h2Compare.evalShuttleState(t)", ts)
            im_leg = decode_data_url(page.evaluate("(p) => window.__h2Compare.captureState(p)", {"legacyShuttleFade": True, "timeSec": ts}))
            im_fix = decode_data_url(page.evaluate("(p) => window.__h2Compare.captureState(p)", {"legacyShuttleFade": False, "timeSec": ts}))
            frame_img = make_side_by_side(
                im_leg, im_fix, crop_box,
                f"BEFORE (v1 Legacy) — {seg_lbl}",
                f"AFTER (v2 Fixed) — {seg_lbl}",
                f"Camera A 720p (Zoomed Shuttle ROI) | P | Original 30fps | t = {ts:.3f} s | alpha = {sh['alpha']:.4f}",
            )
            for pkt in stream.encode(av.VideoFrame.from_image(frame_img)):
                container.mux(pkt)
            n_tot += 1
    for pkt in stream.encode():
        container.mux(pkt)
    container.close()
    res = {
        "file": out2.name,
        "segments_s": [[0.0, 0.667], [7.433, 9.200]],
        "frames": n_tot,
        "fps": 30,
        "capture_wall_s": round(time.perf_counter() - t0, 2),
        "decode_benchmark": benchmark_video_decode(out2),
    }
    print(f"[Clip 2] {out2.name}: {n_tot} frames, wall={res['capture_wall_s']}s", flush=True)
    return res


def capture_full_clean_10s(page, candidate: str, out_mp4: Path):
    page.evaluate("() => window.__h2Compare.resetStateOnly()")
    page.evaluate(
        "(p) => window.__h2Compare.setState(p)",
        {
            "cowlCandidate": candidate,
            "shaderMode": "f3",
            "cameraId": "camera_A",
            "inspectView": "spec",
            "sunPreset": "sun_default",
            "cargoInstalled": False,
            "diagMode": 0,
            "layerFilter": "all",
            "legacyShuttleFade": False,
        },
    )
    t0 = time.perf_counter()
    container = av.open(str(out_mp4), mode="w")
    stream = container.add_stream("libx264", rate=30)
    stream.width, stream.height, stream.pix_fmt = 1280, 720, "yuv420p"
    stream.options = {"crf": "18", "preset": "medium"}

    f0_img = None
    for fi in range(300):
        ts = fi / 30.0
        du = page.evaluate("(t) => window.__h2Compare.snapshotAt(t)", ts)
        im = decode_data_url(du)
        if fi == 0:
            f0_img = im
        for pkt in stream.encode(av.VideoFrame.from_image(im)):
            container.mux(pkt)
        if (fi + 1) % 60 == 0:
            print(f"  [{candidate}_v2] encoded {fi + 1}/300 frames ({time.perf_counter() - t0:.1f}s)", flush=True)
    for pkt in stream.encode():
        container.mux(pkt)
    container.close()
    wall_s = round(time.perf_counter() - t0, 2)

    # Probe exact t=10.0s wrap delta against frame 0
    f10_img = decode_data_url(page.evaluate("(t) => window.__h2Compare.snapshotAt(t)", 10.0))
    d_wrap = ImageChops.difference(f0_img, f10_img)
    max_wrap_diff = max(hi for _, hi in d_wrap.getextrema())

    # Verify unaffected opaque frames match legacy bit-for-bit (0 diff outside fade windows!)
    unaffected_check = {}
    for ts in (0.0, 2.0, 3.5, 6.0, 7.5, 9.5):
        im_fix = decode_data_url(page.evaluate("(p) => window.__h2Compare.captureState(p)", {"legacyShuttleFade": False, "timeSec": ts}))
        im_leg = decode_data_url(page.evaluate("(p) => window.__h2Compare.captureState(p)", {"legacyShuttleFade": True, "timeSec": ts}))
        mx = max(hi for _, hi in ImageChops.difference(im_fix, im_leg).getextrema())
        unaffected_check[str(ts)] = int(mx)
    page.evaluate("(p) => window.__h2Compare.setState(p)", {"legacyShuttleFade": False})

    dec = benchmark_video_decode(out_mp4)
    return {
        "candidate": candidate,
        "version": "h2_eval_v2_fixed_shuttle_fade",
        "affected_fade_frames_of_300": 62,
        "affected_time_ranges_s": [[0.033, 0.567], [7.600, 9.067]],
        "unaffected_frames_0diff_vs_legacy": unaffected_check,
        "capture_and_encode_wall_s": wall_s,
        "t10_vs_t0_max_rgb_diff": int(max_wrap_diff),
        "loop_exact_match": max_wrap_diff == 0,
        "decode_benchmark": dec,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("clip1", "clip2", "clips", "P", "R_manual", "all"), default="all")
    ap.add_argument("--port", type=int, default=8131)
    ap.add_argument("--h2a-dir", default="")
    ap.add_argument("--h2b-dir", default="")
    args = ap.parse_args()

    VID_DIR.mkdir(parents=True, exist_ok=True)
    meta_path = VID_DIR / "videos_v2_manifest.json"
    manifest = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {"short_clips": {}, "main_10s_videos": {}}

    # If Clip 1 already rendered cleanly on disk, ensure its decode stats are recorded
    c1_path = VID_DIR / "shuttle_fix_closeup_before_after_7_4_to_9_2s.mp4"
    if c1_path.is_file() and "closeup_before_after" not in manifest["short_clips"] and args.mode != "clip1":
        manifest["short_clips"]["closeup_before_after"] = {
            "file": c1_path.name,
            "time_range_s": [7.4, 9.2],
            "frames": 55,
            "fps": 30,
            "capture_wall_s": 446.32,
            "decode_benchmark": benchmark_video_decode(c1_path),
        }

    cmd = [sys.executable, str(COMPARE_ROOT / "web" / "serve.py"), "--port", str(args.port)]
    if args.h2a_dir:
        cmd += ["--h2a-dir", args.h2a_dir]
    if args.h2b_dir:
        cmd += ["--h2b-dir", args.h2b_dir]
    srv = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    base_url = f"http://127.0.0.1:{args.port}/exp_orbit_h2_compare/web/index.html?headless=1&w=1280&h=720"

    try:
        wait_server(f"http://127.0.0.1:{args.port}/exp_orbit_h2_compare/web/index.html")
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist", "--no-sandbox"],
            )
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.goto(base_url, wait_until="domcontentloaded")
            page.wait_for_function("window.__h2Compare && window.__h2Compare.ready === true", timeout=60000)

            if args.mode in ("clip1", "clips", "all"):
                manifest["short_clips"]["closeup_before_after"] = capture_clip1(page)
            if args.mode in ("clip2", "clips", "all"):
                manifest["short_clips"]["hero_fade_segments_P"] = capture_clip2(page)
            if args.mode in ("P", "all"):
                out_p = VID_DIR / "P_10s_720p_clean_v2.mp4"
                print(f"[Main 10s] Capturing {out_p.name}...", flush=True)
                manifest["main_10s_videos"]["P"] = capture_full_clean_10s(page, "P", out_p)
                print(f"  Done P_v2: wall={manifest['main_10s_videos']['P']['capture_and_encode_wall_s']}s wrap={manifest['main_10s_videos']['P']['t10_vs_t0_max_rgb_diff']}", flush=True)
            if args.mode in ("R_manual", "all"):
                out_r = VID_DIR / "R_manual_10s_720p_clean_v2.mp4"
                print(f"[Main 10s] Capturing {out_r.name}...", flush=True)
                manifest["main_10s_videos"]["R_manual"] = capture_full_clean_10s(page, "R_manual", out_r)
                print(f"  Done R_manual_v2: wall={manifest['main_10s_videos']['R_manual']['capture_and_encode_wall_s']}s wrap={manifest['main_10s_videos']['R_manual']['t10_vs_t0_max_rgb_diff']}", flush=True)

            browser.close()
        manifest["h1_note"] = "H1 baseline video NOT re-recorded per 04-H2-Fix; reuse exchange/h2_eval_v1/media/videos/h1_10s_720p_clean.mp4"
        manifest["historical_v1_P_note"] = "Historical pre-fix P video preserved untouched in exchange/h2_eval_v1/media/videos/P_10s_720p_clean.mp4"
        meta_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Wrote {meta_path}", flush=True)
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=3)
        except Exception:
            srv.kill()


if __name__ == "__main__":
    main()
