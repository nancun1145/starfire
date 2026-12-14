#!/usr/bin/env python3
"""
Step 1: Reproduce H2 real-time P baseline directly from frozen station_v1,
verify pixel parity against H2A's frozen 1080p hero deliverable,
export planet-only background plates (720p & 1080p) and layer silhouettes for O alignment,
and render the P short gate clip (t=6.5..9.2s, frames 195..276 @ 30fps).
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import socketserver
import subprocess
import threading
import time
from io import BytesIO
from pathlib import Path
from typing import Dict

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

TOOLS_DIR = Path(__file__).resolve().parent
H3_DIR = TOOLS_DIR.parent
REPO_ROOT = H3_DIR.parent
RENDERS_DIR = H3_DIR / "renders"
P_OUT = RENDERS_DIR / "p_baseline"
PLANET_OUT = RENDERS_DIR / "planet_plates"
H2A_REF_HERO = H3_DIR / "inputs" / "station_v1" / "deliverables" / "h2a_hero_camA_1080p.png"


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def start_server(root: Path):
    handler = functools.partial(QuietHandler, directory=str(root))
    srv = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, port


def grab_png(page, selector: str = "#p-canvas", rgba: bool = False) -> Image.Image:
    raw = page.locator(selector).screenshot(type="png", omit_background=rgba)
    return Image.open(BytesIO(raw)).convert("RGBA" if rgba else "RGB")


def diff_stats(im_a: Image.Image, im_b: Image.Image) -> Dict:
    a = np.asarray(im_a.convert("RGB"), dtype=np.int16)
    b = np.asarray(im_b.convert("RGB"), dtype=np.int16)
    d = np.abs(a - b)
    max_ch = np.max(d, axis=2)
    return {
        "mae": round(float(d.mean()), 5),
        "max_abs": int(d.max()),
        "changed_gt0_px": int((max_ch > 0).sum()),
        "changed_gt4_px": int((max_ch > 4).sum()),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--clip-only", action="store_true", help="Render only short gate clip frames 195..276")
    parser.add_argument("--full-10s", action="store_true", help="Render full 300 frames + t=10s of P at 720p")
    args = parser.parse_args()

    P_OUT.mkdir(parents=True, exist_ok=True)
    PLANET_OUT.mkdir(parents=True, exist_ok=True)
    (P_OUT / "clip_720p").mkdir(parents=True, exist_ok=True)
    (P_OUT / "align_masks").mkdir(parents=True, exist_ok=True)
    (P_OUT / "keyframes").mkdir(parents=True, exist_ok=True)

    srv, port = start_server(REPO_ROOT)
    url = f"http://127.0.0.1:{port}/exp_orbit_h3/p_harness.html"
    report: Dict = {"timings_s": {}, "parity_check": {}, "outputs": {}}
    t_all = time.perf_counter()

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=[
                    "--use-gl=angle",
                    "--use-angle=swiftshader",
                    "--enable-unsafe-swiftshader",
                    "--ignore-gpu-blocklist",
                ],
            )
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_function("window.__pHarness && window.__pHarness.ready", timeout=30000)

            tel = page.evaluate("window.__pHarness.getTelemetry()")
            report["renderer_info"] = tel["rendererInfo"]
            report["load_timings_ms"] = tel["loadTimingsMs"]

            if not args.clip_only and not args.full_10s:
                # 1. Exact parity check vs H2A frozen 1080p hero (t=3.5s, Cam A, sun_default, empty)
                print("[P 1/4] Verifying 1080p pixel parity against frozen H2A hero...", flush=True)
                page.evaluate("""() => {
                    window.__pHarness.setSize(1920, 1080);
                    window.__pHarness.setState({
                        cameraId:'camera_A', sunPreset:'sun_default', habitat:'land',
                        cargoInstalled:false, shaderMode:'f3', f3Mode:0,
                        strokeStrength:0.90, strokeScale:0.026, normalStrength:1.35,
                        exposure:1.00, planetOnly:false, transparentBg:false,
                        fixedOnly:false, layerFilter:'all', forceShuttleOpaque:false
                    });
                    window.__pHarness.render(3.5);
                }""")
                im_p_1080 = grab_png(page)
                im_p_1080.save(P_OUT / "keyframes" / "p_camA_default_t3.5_1080p.png")
                if H2A_REF_HERO.exists():
                    ref = Image.open(H2A_REF_HERO).convert("RGB")
                    parity = diff_stats(im_p_1080, ref)
                    report["parity_check"]["camA_default_t3.5_1080p_vs_h2a_frozen"] = parity
                    print("  Parity vs frozen H2A 1080p:", parity, flush=True)

                # Additional 1080p hero keyframes for P
                for t_val in [0.0, 7.8, 8.4]:
                    page.evaluate(f"window.__pHarness.render({t_val});")
                    grab_png(page).save(P_OUT / "keyframes" / f"p_camA_default_t{t_val:.1f}_1080p.png")

                # 2. Export exact planet-only plates (720p & 1080p, Cam A/B x default/relight x land/ocean)
                print("[P 2/4] Exporting exact project planet-only plates...", flush=True)
                t_pl = time.perf_counter()
                planet_combos = [
                    ("camera_A", "sun_default", "land"),
                    ("camera_A", "sun_relight_stress", "land"),
                    ("camera_B", "sun_default", "land"),
                    ("camera_B", "sun_relight_stress", "land"),
                    ("camera_A", "sun_default", "ocean"),
                ]
                for w, h, tag in [(1280, 720, "720p"), (1920, 1080, "1080p")]:
                    page.set_viewport_size({"width": w, "height": h})
                    page.evaluate(f"window.__pHarness.setSize({w}, {h});")
                    for cam_id, sun_p, hab in planet_combos:
                        page.evaluate(f"""() => {{
                            window.__pHarness.setState({{
                                cameraId:'{cam_id}', sunPreset:'{sun_p}', habitat:'{hab}',
                                planetOnly:true, transparentBg:false, fixedOnly:false
                            }});
                            window.__pHarness.render(0.0);
                        }}""")
                        sun_short = "relight" if "relight" in sun_p else "default"
                        fname = f"planet_{cam_id}_{sun_short}_{hab}_{tag}.png"
                        grab_png(page).save(PLANET_OUT / fname)
                report["timings_s"]["planet_plates_export"] = round(time.perf_counter() - t_pl, 2)

                # 3. Export transparent RGBA P silhouettes & layers for sub-pixel O alignment checks (720p & 1080p)
                print("[P 3/4] Exporting transparent P layer silhouettes for O alignment...", flush=True)
                for w, h, tag in [(1280, 720, "720p"), (1920, 1080, "1080p")]:
                    page.set_viewport_size({"width": w, "height": h})
                    page.evaluate(f"window.__pHarness.setSize({w}, {h});")
                    for cam_id in ["camera_A", "camera_B"]:
                        # Fixed-only silhouette (hub + cowl)
                        page.evaluate(f"""() => {{
                            window.__pHarness.setState({{
                                cameraId:'{cam_id}', sunPreset:'sun_default', habitat:'land',
                                cargoInstalled:false, planetOnly:false, transparentBg:true,
                                fixedOnly:false, layerFilter:'fixed', hideRing:true, hideShuttle:true,
                                exposure:1.00
                            }});
                            window.__pHarness.render(0.0);
                        }}""")
                        grab_png(page, rgba=True).save(P_OUT / "align_masks" / f"p_{cam_id}_fixed_{tag}.png")

                        # Full station t=0.0, t=3.5, t=7.8 (transparent bg)
                        for t_val in ([0.0, 3.5, 7.8] if cam_id == "camera_A" else [3.5]):
                            page.evaluate(f"""() => {{
                                window.__pHarness.setState({{
                                    cameraId:'{cam_id}', sunPreset:'sun_default', habitat:'land',
                                    cargoInstalled:false, planetOnly:false, transparentBg:true,
                                    fixedOnly:false, layerFilter:'all', hideRing:false, hideShuttle:false,
                                    exposure:1.00
                                }});
                                window.__pHarness.render({t_val});
                            }}""")
                            grab_png(page, rgba=True).save(P_OUT / "align_masks" / f"p_{cam_id}_full_t{t_val:.1f}_{tag}.png")

                    # Ring-only & shuttle-only at t=7.8s Cam A
                    page.evaluate("""() => {
                        window.__pHarness.setState({
                            cameraId:'camera_A', sunPreset:'sun_default', habitat:'land',
                            cargoInstalled:false, planetOnly:false, transparentBg:true,
                            fixedOnly:false, layerFilter:'ring', hideRing:false, hideShuttle:true,
                            exposure:1.00
                        });
                        window.__pHarness.render(7.8);
                    }""")
                    grab_png(page, rgba=True).save(P_OUT / "align_masks" / f"p_camera_A_ring_t7.8_{tag}.png")

                    page.evaluate("""() => {
                        window.__pHarness.setState({
                            cameraId:'camera_A', sunPreset:'sun_default', habitat:'land',
                            cargoInstalled:false, planetOnly:false, transparentBg:true,
                            fixedOnly:false, layerFilter:'shuttle', hideRing:true, hideShuttle:false,
                            forceShuttleOpaque:true, exposure:1.00
                        });
                        window.__pHarness.render(7.8);
                    }""")
                    grab_png(page, rgba=True).save(P_OUT / "align_masks" / f"p_camera_A_shuttle_t7.8_{tag}.png")

                # 720p keyframes for P (all unified QA timestamps)
                page.set_viewport_size({"width": 1280, "height": 720})
                page.evaluate("""() => {
                    window.__pHarness.setSize(1280, 720);
                    window.__pHarness.setState({
                        cameraId:'camera_A', sunPreset:'sun_default', habitat:'land',
                        cargoInstalled:false, planetOnly:false, transparentBg:false,
                        fixedOnly:false, layerFilter:'all', hideRing:false, hideShuttle:false,
                        forceShuttleOpaque:false, exposure:1.00
                    });
                }""")
                for t_val in [0.0, 2.0, 3.5, 4.0, 6.0, 6.5, 7.5, 7.8, 8.0, 8.4, 8.8, 9.1, 10.0]:
                    page.evaluate(f"window.__pHarness.render({t_val});")
                    grab_png(page).save(P_OUT / "keyframes" / f"p_camA_default_t{t_val:.1f}_720p.png")

            # 4. Render P short gate clip (frames 195..276, t=6.5..9.2s, 82 frames @ 30fps)
            if not args.full_10s:
                print("[P 4/4] Rendering P short gate clip (frames 195..276, 82 frames @ 720p)...", flush=True)
                page.set_viewport_size({"width": 1280, "height": 720})
                page.evaluate("""() => {
                    window.__pHarness.setSize(1280, 720);
                    window.__pHarness.setState({
                        cameraId:'camera_A', sunPreset:'sun_default', habitat:'land',
                        cargoInstalled:false, planetOnly:false, transparentBg:false,
                        fixedOnly:false, layerFilter:'all', hideRing:false, hideShuttle:false,
                        forceShuttleOpaque:false, exposure:1.00
                    });
                }""")
                t_clip = time.perf_counter()
                clip_dir = P_OUT / "clip_720p"
                for idx, fi in enumerate(range(195, 277)):
                    t_sec = fi / 30.0
                    page.evaluate(f"window.__pHarness.render({t_sec:.8f});")
                    grab_png(page).save(clip_dir / f"frame_{fi:04d}.png")
                    if (idx + 1) % 20 == 0:
                        print(f"  P clip {idx + 1}/82 ({time.perf_counter() - t_clip:.1f}s)", flush=True)
                report["timings_s"]["p_clip_82f_render"] = round(time.perf_counter() - t_clip, 2)

                # Encode short clip MP4
                mp4_out = H3_DIR / "deliverables" / "clip_P_6p5_9p2_720p.mp4"
                subprocess.run([
                    "ffmpeg", "-y", "-framerate", "30",
                    "-start_number", "195",
                    "-i", str(clip_dir / "frame_%04d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", "-movflags", "+faststart",
                    str(mp4_out),
                ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                report["outputs"]["p_clip_mp4"] = str(mp4_out.relative_to(H3_DIR))

            if args.full_10s:
                print("[P FULL] Rendering 300 frames of P baseline @ 720p...", flush=True)
                full_dir = P_OUT / "full_300f_720p"
                full_dir.mkdir(parents=True, exist_ok=True)
                page.set_viewport_size({"width": 1280, "height": 720})
                page.evaluate("""() => {
                    window.__pHarness.setSize(1280, 720);
                    window.__pHarness.setState({
                        cameraId:'camera_A', sunPreset:'sun_default', habitat:'land',
                        cargoInstalled:false, planetOnly:false, transparentBg:false,
                        fixedOnly:false, layerFilter:'all', hideRing:false, hideShuttle:false,
                        forceShuttleOpaque:false, exposure:1.00
                    });
                }""")
                t_f = time.perf_counter()
                for fi in range(300):
                    # Reuse clip frames if already captured
                    src_clip = P_OUT / "clip_720p" / f"frame_{fi:04d}.png"
                    dst = full_dir / f"frame_{fi:04d}.png"
                    if src_clip.exists():
                        dst.write_bytes(src_clip.read_bytes())
                        continue
                    t_sec = fi / 30.0
                    page.evaluate(f"window.__pHarness.render({t_sec:.8f});")
                    grab_png(page).save(dst)
                    if (fi + 1) % 50 == 0:
                        print(f"  P full {fi + 1}/300 ({time.perf_counter() - t_f:.1f}s)", flush=True)
                report["timings_s"]["p_full_300f_render"] = round(time.perf_counter() - t_f, 2)
                mp4_out = H3_DIR / "deliverables" / "full_P_10s_720p.mp4"
                subprocess.run([
                    "ffmpeg", "-y", "-framerate", "30",
                    "-i", str(full_dir / "frame_%04d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", "-movflags", "+faststart",
                    str(mp4_out),
                ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                report["outputs"]["p_full_mp4"] = str(mp4_out.relative_to(H3_DIR))

            browser.close()
    finally:
        srv.shutdown()

    report["timings_s"]["total"] = round(time.perf_counter() - t_all, 2)
    out_json = P_OUT / ("p_full_report.json" if args.full_10s else "p_reproduce_report.json")
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Done! Report saved to {out_json}", flush=True)


if __name__ == "__main__":
    main()
