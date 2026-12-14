#!/usr/bin/env python3
"""
Starfire-I Orbital Station (Experiment H2A)
Stage 1 Visual Verification:
  1. Single 15-deg modular ring segment placed inside full station vs concept art vs full ring
  2. Texture-path proof board (Normal PBR | UV Checker | MR Swap | Normal OFF | Legacy H1 GLB) + pixel diffs
  3. Same-geometry, same-light shader comparison (Neutral PBR | F1 Painterly | F1 + Selective F3)
"""

from __future__ import annotations

import functools
import http.server
import json
import socketserver
import threading
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

TOOLS_DIR = Path(__file__).resolve().parent
EXP_DIR = TOOLS_DIR.parent
REPO_ROOT = EXP_DIR.parent
DELIV_DIR = EXP_DIR / "deliverables"
CONCEPT_PATH = REPO_ROOT / "exp_orbit_station_h1" / "assets" / "concept" / "concept_art_hero.webp"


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


def capture_canvas_img(page, w: int = 1280, h: int = 720) -> Image.Image:
    page.set_viewport_size({"width": w, "height": h})
    page.evaluate(f"window.__h2aLab.setResolution({w}, {h}); window.__h2aLab.setHudHidden(true);")
    raw = page.locator("#h2a-canvas").screenshot(type="png")
    from io import BytesIO
    return Image.open(BytesIO(raw)).convert("RGB")


def diff_stats(img_a: Image.Image, img_b: Image.Image, thresh: int = 4) -> Dict:
    a = np.asarray(img_a, dtype=np.int16)
    b = np.asarray(img_b, dtype=np.int16)
    d = np.max(np.abs(a - b), axis=2)
    changed = int((d > thresh).sum())
    return {
        "changed_px": changed,
        "changed_pct": round(100.0 * changed / d.size, 3),
        "mean_abs_diff": round(float(np.abs(a - b).mean()), 3),
    }


def make_grid(tiles: list[Tuple[str, Image.Image]], cols: int, cell_w: int, cell_h: int, title: str) -> Image.Image:
    rows = (len(tiles) + cols - 1) // cols
    pad = 12
    hdr = 34
    lbl_h = 24
    W = pad + cols * (cell_w + pad)
    H = hdr + pad + rows * (cell_h + lbl_h + pad)
    board = Image.new("RGB", (W, H), (10, 14, 24))
    draw = ImageDraw.Draw(board)
    draw.text((pad, 9), title, fill=(235, 226, 208))
    for i, (label, im) in enumerate(tiles):
        r, c = divmod(i, cols)
        x = pad + c * (cell_w + pad)
        y = hdr + pad + r * (cell_h + lbl_h + pad)
        resized = im.resize((cell_w, cell_h), Image.Resampling.LANCZOS)
        board.paste(resized, (x, y))
        draw.rectangle([x, y, x + cell_w - 1, y + cell_h - 1], outline=(72, 84, 108), width=1)
        draw.text((x + 4, y + cell_h + 4), label, fill=(210, 218, 232))
    return board


def main() -> None:
    DELIV_DIR.mkdir(parents=True, exist_ok=True)
    srv, port = start_server(REPO_ROOT)
    url = f"http://127.0.0.1:{port}/exp_orbit_h2a/index.html?hud=0&paused=1&t=3.5"

    results: Dict = {}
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
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_function("window.__h2aLab && window.__h2aLab.isReady()", timeout=30000)

            tel = page.evaluate("window.__h2aLab.getTelemetry()")
            results["telemetry_init"] = {
                "renderer": tel["rendererInfo"]["renderer"],
                "consoleErrors": tel["consoleErrors"],
                "consoleErrorLog": tel["consoleErrorLog"],
                "loadTimingsMs": tel["loadTimingsMs"],
            }
            assert tel["consoleErrors"] == 0, f"Console errors on init: {tel['consoleErrorLog']}"

            # ------------------------------------------------------------------
            # 1. Single 15-deg Modular Ring Segment Pre-Check Board
            # ------------------------------------------------------------------
            concept_img = Image.open(CONCEPT_PATH).convert("RGB")

            page.evaluate("window.__h2aLab.resetBaseline(); window.__h2aLab.setState({ringMode:'single_segment', shaderMode:'f3', inspectView:'spec', cameraId:'camera_A', timeSec:0.0, hideShuttle:true});")
            img_single_station = capture_canvas_img(page, 1280, 720)

            page.evaluate("window.__h2aLab.setState({ringMode:'single_segment', shaderMode:'f3', inspectView:'ring_segment', timeSec:0.0, hideShuttle:true});")
            img_single_close = capture_canvas_img(page, 1280, 720)

            page.evaluate("window.__h2aLab.resetBaseline(); window.__h2aLab.setState({ringMode:'full', shaderMode:'f3', inspectView:'spec', cameraId:'camera_A', timeSec:3.5});")
            img_full_station = capture_canvas_img(page, 1280, 720)

            board_seg = make_grid(
                [
                    ("Concept Art Hero (Target Reference)", concept_img),
                    ("Single 15-deg Segment + 1 Spoke in Full Station (Cam A)", img_single_station),
                    ("Close-Up: 15-deg Ceramic Shell + Inner Warren Truss + Portholes", img_single_close),
                    ("Full Replicated 24-Segment Station (Cam A, t=3.5s, F1+F3)", img_full_station),
                ],
                cols=2, cell_w=640, cell_h=360,
                title="H2A Pre-Replication Review: Single 15-deg Modular Ring Segment vs Concept Art vs Full Ring",
            )
            board_seg.save(DELIV_DIR / "ring_segment_precheck.png")

            # ------------------------------------------------------------------
            # 2. PBR Texture-Path Proof Board (fore_hub close-up, Neutral PBR)
            # ------------------------------------------------------------------
            page.evaluate("window.__h2aLab.resetBaseline(); window.__h2aLab.setState({shaderMode:'neutral', inspectView:'fore_hub', diagMode:0, legacyH1Mode:false, timeSec:3.5, hideShuttle:true});")
            img_tex_norm = capture_canvas_img(page, 960, 540)

            page.evaluate("window.__h2aLab.setState({diagMode:1});")
            img_tex_chk = capture_canvas_img(page, 960, 540)

            page.evaluate("window.__h2aLab.setState({diagMode:2});")
            img_tex_mr = capture_canvas_img(page, 960, 540)

            page.evaluate("window.__h2aLab.setState({diagMode:3});")
            img_tex_noff = capture_canvas_img(page, 960, 540)

            page.evaluate("window.__h2aLab.setState({diagMode:0, legacyH1Mode:true});")
            img_tex_h1 = capture_canvas_img(page, 960, 540)

            # Also show F3 stroke isolated layer on fore_hub
            page.evaluate("window.__h2aLab.setState({legacyH1Mode:false, shaderMode:'f3', f3Mode:1});")
            img_f3_iso = capture_canvas_img(page, 960, 540)

            tex_diffs = {
                "uv_checker_vs_normal": diff_stats(img_tex_norm, img_tex_chk),
                "mr_swap_vs_normal": diff_stats(img_tex_norm, img_tex_mr),
                "normal_off_vs_normal": diff_stats(img_tex_norm, img_tex_noff, thresh=2),
                "legacy_h1_vs_formal": diff_stats(img_tex_norm, img_tex_h1),
            }
            results["texture_path_proofs"] = tex_diffs

            board_tex = make_grid(
                [
                    ("1. Formal PBR Normal (sRGB Albedo + Lin MR + Lin Normal)", img_tex_norm),
                    (f"2. UV0 Checker Proof (diff={tex_diffs['uv_checker_vs_normal']['changed_px']} px)", img_tex_chk),
                    (f"3. Metallic/Roughness Swap (diff={tex_diffs['mr_swap_vs_normal']['changed_px']} px)", img_tex_mr),
                    (f"4. Normal Map OFF (diff={tex_diffs['normal_off_vs_normal']['changed_px']} px)", img_tex_noff),
                    (f"5. Legacy H1 Vertex-Tag Loader Fallback (diff={tex_diffs['legacy_h1_vs_formal']['changed_px']} px)", img_tex_h1),
                    ("6. F3 Object-Space Impasto Stroke Layer (Isolated)", img_f3_iso),
                ],
                cols=3, cell_w=480, cell_h=270,
                title="H2A Texture-Path & Loader Verification (Proving Real sRGB/Linear PBR Sampling + Legacy H1 Compatibility)",
            )
            board_tex.save(DELIV_DIR / "proof_pbr_texture_paths.png")

            # ------------------------------------------------------------------
            # 3. Same-Geometry, Same-Light Shader Comparison (Neutral | F1 | F1+F3)
            # ------------------------------------------------------------------
            page.evaluate("window.__h2aLab.resetBaseline(); window.__h2aLab.setState({inspectView:'spec', cameraId:'camera_A', timeSec:3.5, shaderMode:'neutral'});")
            sh_a_neu = capture_canvas_img(page, 1280, 720)
            page.evaluate("window.__h2aLab.setState({shaderMode:'f1'});")
            sh_a_f1 = capture_canvas_img(page, 1280, 720)
            page.evaluate("window.__h2aLab.setState({shaderMode:'f3', f3Mode:0});")
            sh_a_f3 = capture_canvas_img(page, 1280, 720)

            # Close-up ochre panel + ring curvature comparison
            page.evaluate("window.__h2aLab.setState({inspectView:'ochre_panel', timeSec:0.0, hideShuttle:true, shaderMode:'neutral'});")
            sh_c_neu = capture_canvas_img(page, 1280, 720)
            page.evaluate("window.__h2aLab.setState({shaderMode:'f1'});")
            sh_c_f1 = capture_canvas_img(page, 1280, 720)
            page.evaluate("window.__h2aLab.setState({shaderMode:'f3', f3Mode:0});")
            sh_c_f3 = capture_canvas_img(page, 1280, 720)

            results["shader_diffs_camA"] = {
                "f1_vs_neutral": diff_stats(sh_a_neu, sh_a_f1),
                "f3_vs_f1": diff_stats(sh_a_f1, sh_a_f3, thresh=2),
                "f3_vs_neutral": diff_stats(sh_a_neu, sh_a_f3),
            }
            results["shader_diffs_ochre_closeup"] = {
                "f1_vs_neutral": diff_stats(sh_c_neu, sh_c_f1),
                "f3_vs_f1": diff_stats(sh_c_f1, sh_c_f3, thresh=2),
            }

            board_sh = make_grid(
                [
                    ("Cam A Hero | Neutral GGX PBR", sh_a_neu),
                    ("Cam A Hero | F1 Painterly Value Grouping", sh_a_f1),
                    ("Cam A Hero | F1 + Selective F3 Object-Space Brushstrokes", sh_a_f3),
                    ("Close-Up Ochre Sector | Neutral GGX PBR", sh_c_neu),
                    ("Close-Up Ochre Sector | F1 Painterly", sh_c_f1),
                    ("Close-Up Ochre Sector | F1 + Selective F3 Impasto", sh_c_f3),
                ],
                cols=3, cell_w=540, cell_h=304,
                title="H2A Shader Ablation (Identical Geometry, Identical World Sun Light): Neutral PBR vs F1 vs F1 + Selective F3",
            )
            board_sh.save(DELIV_DIR / "compare_neutral_f1_f3.png")

            browser.close()
    finally:
        srv.shutdown()

    (DELIV_DIR / "stage1_visual_metrics.json").write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
