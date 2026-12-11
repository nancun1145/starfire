#!/opt/pyenv/shims/python3
"""
Module 5: Real Headless Chromium WebGL2 GPU Texture Upload & Transcode Benchmark.

Runs under /opt/pyenv/shims/python3 (Playwright):
  1. Serves repo root over localhost HTTP with proper .wasm / .ktx2 MIME types.
  2. Launches Headless Chromium WebGL2 (ANGLE / SwiftShader Vulkan 1.3).
  3. Opens exp_tech_lab/m5_ktx2_bench/m5_bench.html and verifies zero console/page errors.
  4. Executes 1 warmup + 5 warm trials measuring Fetch, Decode/Zstd, WASM Transcode,
     gl.texImage2D / gl.compressedTexImage2D, and gl.finish() across:
       - Original WebP (RGBA8, 4.0 B/px)
       - KTX2 UASTC+Zstd -> BC7 (BPTC, 1.0 B/px) & ASTC 4x4 (1.0 B/px)
       - KTX2 ETC1S+BasisLZ -> ETC2 (0.5 B/px) & BC1/S3TC (0.5 B/px)
  5. Reads back full 2688x1512 GPU-sampled PNGs for BC7, ASTC 4x4, ETC2, and BC1 into
     /tmp/ktx_tools/ so /usr/bin/python3 (numpy) computes exact GPU-sampled PSNR/SSIM!
  6. Invokes /usr/bin/python3 build_quality_board.py to write m5_metrics.json and
     exp_tech_lab/boards/m5_ktx2_quality_200pct.png.
"""

import base64
import functools
import http.server
import json
import socketserver
import subprocess
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO_ROOT = Path("/home/antigravity/nancun1145/starfire")
M5_DIR = REPO_ROOT / "exp_tech_lab/m5_ktx2_bench"
TMP_DIR = Path("/tmp/ktx_tools")


class QuietKtxHandler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".wasm": "application/wasm",
        ".ktx2": "image/ktx2",
        ".webp": "image/webp",
        ".js": "application/javascript",
        ".json": "application/json",
    }

    def log_message(self, format, *args):
        pass


class ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


def start_server(directory: Path):
    handler = functools.partial(QuietKtxHandler, directory=str(directory))
    server = ThreadedHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port


def save_data_url_png(data_url: str, out_path: Path):
    header, b64 = data_url.split(",", 1)
    out_path.write_bytes(base64.b64decode(b64))


def main():
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    if not (TMP_DIR / "encode_summary.json").exists():
        print("[run_m5_bench] Running encode_ktx2.py first...")
        subprocess.run(["/usr/bin/python3", str(M5_DIR / "encode_ktx2.py")], check=True)

    server, port = start_server(REPO_ROOT)
    url = f"http://127.0.0.1:{port}/exp_tech_lab/m5_ktx2_bench/m5_bench.html"
    print(f"[run_m5_bench] Local HTTP server at {url}")

    console_errors = []
    page_errors = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=[
                    "--use-gl=angle",
                    "--use-angle=swiftshader",
                    "--enable-unsafe-swiftshader",
                    "--disable-gpu-sandbox",
                ],
            )
            page = browser.new_page(viewport={"width": 1360, "height": 1080})
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            page.goto(url, wait_until="networkidle", timeout=60000)
            page.evaluate("() => window.__M5_CTRL__.readyPromise.then(() => true)")
            print("[run_m5_bench] Page ready & initial WebGL2 textures uploaded.")

            # Run rigorous 5-trial warm benchmark
            bench = page.evaluate("() => window.__M5_CTRL__.runBenchmark({ trials: 5 })")
            (TMP_DIR / "browser_bench.json").write_text(json.dumps(bench, indent=2), encoding="utf-8")

            print(f"[run_m5_bench] Renderer: {bench['renderer']}")
            print(f"[run_m5_bench] Compressed Exts: {bench['rawCompressedExtensions']}")
            for k, v in bench["results"].items():
                if not v:
                    continue
                print(
                    f"  {k:16s} | {v['diskKB']:7.1f} KB | GPU {v['gpuMB']:5.2f} MB ({v['targetLabel']}) | "
                    f"total {v['totalMsMedian']:6.1f} ms (fetch {v['fetchMsMedian']:.1f}, "
                    f"dec/zstd {v['decodeOrZstdMsMedian']:.1f}, trans {v['transcodeMsMedian']:.1f}, "
                    f"upload+fin {v['uploadFinishMsMedian']:.1f})"
                )
            print(f"[run_m5_bench] GPU Pixel Verification: {bench['gpuPixelVerification']}")

            # Capture full-res 2688x1512 genuine WebGL2 GPU-sampled compressed readbacks
            gpu_jobs = [
                ("./assets/l2_base_wild_2k_uastc.ktx2", "bc7", TMP_DIR / "gpu_uastc_bc7.png"),
                ("./assets/l2_base_wild_2k_uastc.ktx2", "astc", TMP_DIR / "gpu_uastc_astc.png"),
                ("./assets/l2_base_wild_2k_etc1s.ktx2", "etc2", TMP_DIR / "gpu_etc1s_etc2.png"),
                ("./assets/l2_base_wild_2k_etc1s.ktx2", "bc1", TMP_DIR / "gpu_etc1s_bc1.png"),
            ]
            for ktx_url, target, out_png in gpu_jobs:
                res = page.evaluate(
                    "([u, t]) => window.__M5_GPU_DECODE_FORMAT__(u, t)",
                    [ktx_url, target],
                )
                save_data_url_png(res["dataUrl"], out_png)
                print(
                    f"  [gpu-readback] {ktx_url} -> {res['targetLabel']} "
                    f"(compressed={res['compressed']}, {res['gpuBytes']} B) -> {out_png.name}"
                )

            # Screenshot the interactive UI comparator for visual inspection
            page.screenshot(path=str(TMP_DIR / "m5_ui_screenshot.png"), full_page=True)
            browser.close()
    finally:
        server.shutdown()

    if console_errors or page_errors:
        raise RuntimeError(f"Browser errors detected! console={console_errors}, page={page_errors}")

    print("[run_m5_bench] Zero console/page errors! Running build_quality_board.py...")
    subprocess.run(["/usr/bin/python3", str(M5_DIR / "build_quality_board.py")], check=True)
    print("[run_m5_bench] All Module 5 benchmarks and boards completed successfully!")


if __name__ == "__main__":
    main()
