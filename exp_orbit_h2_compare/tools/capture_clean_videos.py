#!/usr/bin/env python3
"""
Starfire 06 H2 Compare — Unlabeled 1280x720 30fps (300-frame / 10.00s) Clean Video Capture
& Dedicated H.264 Video Decode Benchmark (strictly separated from WebGL2 render time).
"""

import argparse
import base64
import io
import json
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import av
from PIL import Image
from playwright.sync_api import sync_playwright

COMPARE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = COMPARE_ROOT.parent
VIDEOS_DIR = COMPARE_ROOT / "deliverables" / "videos"


def decode_data_url(data_url: str) -> Image.Image:
    _, b64 = data_url.split(",", 1)
    return Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")


def wait_server(url, timeout=15.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.15)
    raise RuntimeError(f"Server did not start at {url}")


def benchmark_video_decode(mp4_path: Path):
    """Measure real PyAV H.264 decode time separately from WebGL2 rendering."""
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


def capture_candidate_video(page, candidate: str, out_mp4: Path, width=1280, height=720, fps=30, n_frames=300):
    page.evaluate("() => window.__h2Compare.resetBaseline()")
    page.evaluate(
        "(p) => window.__h2Compare.setState(p)",
        {"cowlCandidate": candidate, "shaderMode": "f3", "cameraId": "camera_A", "sunPreset": "sun_default", "cargoInstalled": False, "diagMode": 0, "layerFilter": "all"},
    )
    t_render0 = time.perf_counter()
    container = av.open(str(out_mp4), mode="w")
    stream = container.add_stream("libx264", rate=fps)
    stream.width = width
    stream.height = height
    stream.pix_fmt = "yuv420p"
    stream.options = {"crf": "18", "preset": "medium"}

    f0_img = None
    for fi in range(n_frames):
        t_sec = fi / float(fps)
        du = page.evaluate("(t) => window.__h2Compare.snapshotAt(t)", t_sec)
        im = decode_data_url(du)
        if fi == 0:
            f0_img = im
        vf = av.VideoFrame.from_image(im)
        for pkt in stream.encode(vf):
            container.mux(pkt)
        if (fi + 1) % 60 == 0:
            print(f"  [{candidate}] encoded {fi + 1}/{n_frames} frames ({time.perf_counter() - t_render0:.1f}s)", flush=True)

    for pkt in stream.encode():
        container.mux(pkt)
    container.close()
    capture_sec = round(time.perf_counter() - t_render0, 2)

    # Probe exact t=10.0s wrap delta against frame 0 (t=0.0s)
    f10_img = decode_data_url(page.evaluate("(t) => window.__h2Compare.snapshotAt(t)", 10.0))
    a, b = f0_img.tobytes(), f10_img.tobytes()
    max_wrap_diff = max(abs(x - y) for x, y in zip(a, b))

    dec = benchmark_video_decode(out_mp4)
    return {
        "candidate": candidate,
        "capture_and_encode_wall_s": capture_sec,
        "t10_vs_t0_max_rgb_diff": int(max_wrap_diff),
        "loop_exact_match": max_wrap_diff == 0,
        "decode_benchmark": dec,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates", nargs="+", default=["P", "R_manual"])
    ap.add_argument("--port", type=int, default=8127)
    ap.add_argument("--h2a-dir", default="")
    ap.add_argument("--h2b-dir", default="")
    args = ap.parse_args()

    VIDEOS_DIR.mkdir(parents=True, exist_ok=True)

    # Copy read-only H1 10s baseline replay for exact same-size side-by-side playback & decode check
    h1_src = REPO_ROOT / "exp_orbit_station_h1" / "deliverables" / "h1_replay_10s.mp4"
    h1_dst = VIDEOS_DIR / "h1_10s_720p_clean.mp4"
    h1_dec = None
    if h1_src.exists():
        shutil.copy2(h1_src, h1_dst)
        h1_dec = benchmark_video_decode(h1_dst)
        print(f"  [H1 baseline] copied & decoded: {h1_dec}", flush=True)

    cmd = [sys.executable, str(COMPARE_ROOT / "web" / "serve.py"), "--port", str(args.port)]
    if args.h2a_dir:
        cmd += ["--h2a-dir", args.h2a_dir]
    if args.h2b_dir:
        cmd += ["--h2b-dir", args.h2b_dir]
    srv = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    base_url = f"http://127.0.0.1:{args.port}/exp_orbit_h2_compare/web/index.html?headless=1&w=1280&h=720"

    meta_path = VIDEOS_DIR / "videos_manifest.json"
    manifest = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {"videos": {}}
    if h1_dec:
        manifest["videos"]["H1"] = {"candidate": "H1", "source": "exp_orbit_station_h1/deliverables/h1_replay_10s.mp4", "decode_benchmark": h1_dec}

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

            for cand in args.candidates:
                out_mp4 = VIDEOS_DIR / f"{cand}_10s_720p_clean.mp4"
                print(f"[Capture] {cand} -> {out_mp4.name} (300 frames @ 1280x720 30fps, clean unlabeled)...", flush=True)
                res = capture_candidate_video(page, cand, out_mp4)
                manifest["videos"][cand] = res
                print(f"  Done {cand}: wall={res['capture_and_encode_wall_s']}s, wrap_diff={res['t10_vs_t0_max_rgb_diff']}, decode={res['decode_benchmark']['decode_fps']} fps", flush=True)

            browser.close()
        meta_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Wrote {meta_path}", flush=True)
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=3)
        except Exception:
            srv.kill()


if __name__ == "__main__":
    main()
