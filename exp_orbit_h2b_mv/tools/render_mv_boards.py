#!/usr/bin/env python3
"""
Starfire 04 H2B-MV — Render the Two Required Formal Comparison Figures:
  1. exp_orbit_h2b_mv/renders/fig1_mv_axial_cutaway.png
       Side-by-side axial cutaway (X<0) under identical lighting & primary 43.6072 m scale:
       R_manual (3D truth) vs B_multi_raw (both isolated AND mounted onto 03 fixed core + shuttle t=8.4s).
  2. exp_orbit_h2b_mv/renders/fig2_mv_holdout_oblique.png
       Exact `projection.json` holdout 70mm perspective camera ([-0.42879, 0.20791, 0.87915], r=124m,
       vfov=28.8415 deg) comparing reference/holdout.png, R_manual (WebGL2), B_multi_raw (WebGL2 PBR),
       neutral-clay geometry-only comparison, and rear-opening inspection (verifying open back + thin wall).

Strictly reuses read-only `exp_orbit_h2b/web/` without modifying a single file in `exp_orbit_h2b/`.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import math
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

MV_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = MV_ROOT.parent
H2B_ROOT = REPO_ROOT / "exp_orbit_h2b"
RENDERS_DIR = MV_ROOT / "renders"

MAT_T126 = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 126.0, 1]


def load_font(size: int = 18):
    for p in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def decode_data_url_png(data_url: str) -> Image.Image:
    _, b64 = data_url.split(",", 1)
    return Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")


def image_diff(img_a: Image.Image, img_b: Image.Image) -> Dict[str, float]:
    a = np.asarray(img_a.resize(img_b.size, Image.Resampling.LANCZOS), dtype=np.int16)
    b = np.asarray(img_b, dtype=np.int16)
    d = np.abs(a - b)
    dmax = d.max(axis=2)
    return {
        "mad_rgb_255": round(float(d.mean()), 3),
        "max_channel_diff_255": int(dmax.max()),
        "pct_pixels_diff_gt5": round(float(100.0 * (dmax > 5).mean()), 2),
    }


def make_board(
    tiles: List[Tuple[Image.Image, str, Tuple[int, int, int]]],
    cols: int,
    tile_w: int,
    tile_h: int,
    title: str,
    subtitle: str,
    out_path: Path,
) -> None:
    rows = (len(tiles) + cols - 1) // cols
    pad = 16
    header_h = 74
    cap_h = 38
    bw = cols * tile_w + (cols + 1) * pad
    bh = header_h + rows * (tile_h + cap_h + pad) + pad
    board = Image.new("RGB", (bw, bh), (14, 18, 26))
    draw = ImageDraw.Draw(board)
    f_title = load_font(22)
    f_sub = load_font(14)
    f_cap = load_font(14)

    draw.text((pad, 12), title, fill=(242, 200, 118), font=f_title)
    draw.text((pad, 44), subtitle, fill=(176, 194, 218), font=f_sub)

    for idx, (im, label, badge) in enumerate(tiles):
        r, c = divmod(idx, cols)
        x0 = pad + c * (tile_w + pad)
        y0 = header_h + r * (tile_h + cap_h + pad)
        thumb = im.resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        board.paste(thumb, (x0, y0))
        draw.rectangle([x0, y0 + tile_h, x0 + tile_w, y0 + tile_h + cap_h], fill=(22, 28, 40))
        draw.rectangle([x0, y0 + tile_h, x0 + 10, y0 + tile_h + cap_h], fill=badge)
        draw.text((x0 + 18, y0 + tile_h + 10), label, fill=(236, 241, 248), font=f_cap)
        draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + tile_h + cap_h - 1], outline=(58, 72, 98), width=1)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    board.save(out_path, optimize=True)


def wait_for_server(url: str, timeout: float = 12.0) -> None:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if urllib.request.urlopen(url, timeout=1.0).status == 200:
                return
        except Exception:
            time.sleep(0.15)
    raise RuntimeError(f"Server failed to respond at {url}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-audit", type=Path, default=MV_ROOT / "audit" / "b_multi_raw_audit.json")
    ap.add_argument("--light-audit", type=Path, default=MV_ROOT / "audit" / "b_multi_light_clean_audit.json")
    ap.add_argument(
        "--holdout-ref",
        type=Path,
        default=Path("/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/66129217-a141-4dfe-bb05-595aaeab51a7/scratch/mv_return/reference/holdout.png"),
    )
    ap.add_argument("--h2a-root", type=Path, default=Path("/home/antigravity/nancun1145/starfire/exp_orbit_h2a"))
    ap.add_argument("--port", type=int, default=8133)
    args = ap.parse_args()

    raw_audit = json.loads(args.raw_audit.read_text(encoding="utf-8"))
    light_audit = json.loads(args.light_audit.read_text(encoding="utf-8")) if args.light_audit.exists() else None
    b_mat_cm = raw_audit["calibrations"]["primary_aft_ring_43_6072m_ring_anchor"]["station_col_major_webgl"]
    b_scale = raw_audit["calibrations"]["primary_aft_ring_43_6072m_ring_anchor"]["uniform_scale"]

    # Exact holdout 70mm perspective camera from projection.json (center [0,0,16] local -> [0,0,142] station)
    h_dir = [-0.42879167199134827, 0.2079116851091385, 0.8791532516479492]
    h_rad = 124.0
    h_eye = [h_rad * h_dir[0], h_rad * h_dir[1], 142.0 + h_rad * h_dir[2]]
    h_vfov = 2.0 * math.degrees(math.atan(18.0 / 70.0))  # 28.841546 deg (36mm square sensor, 70mm lens)

    srv = subprocess.Popen(
        [sys.executable, "-B", str(H2B_ROOT / "web" / "serve.py"), "--port", str(args.port), "--h2a-root", str(args.h2a_root)],
        cwd=str(REPO_ROOT),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    base_url = f"http://127.0.0.1:{args.port}/exp_orbit_h2b/web/index.html"
    url_R = "../exchange/candidates_v1/R_manual.glb"
    url_B = "../../exp_orbit_h2b_mv/manual/return/B_multi_raw.glb"
    url_BL = "../../exp_orbit_h2b_mv/local_only/B_multi_light_clean.glb"

    console_errors: List[str] = []
    page_errors: List[str] = []

    try:
        wait_for_server(base_url)
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist", "--no-sandbox"],
            )
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            page.goto(f"{base_url}?headless=1&w=1280&h=720", wait_until="domcontentloaded")
            page.wait_for_function("window.__H2B__ && window.__H2B__.ready === true", timeout=30000)

            # Inject non-invasive custom camera hook on H2BViewer prototype (never touches read-only exp_orbit_h2b/)
            page.evaluate("""() => {
                const proto = window.H2BViewer.prototype;
                const origGetCam = proto.getCameraSpec;
                window.__MV_CAM__ = null;
                proto.getCameraSpec = function() {
                    return window.__MV_CAM__ ? window.__MV_CAM__ : origGetCam.call(this);
                };
            }""")

            def snap(patch: dict, custom_cam: dict | None = None) -> Image.Image:
                page.evaluate("(c) => { window.__MV_CAM__ = c; }", custom_cam)
                page.evaluate("async (st) => await window.__H2B__.setState(st)", patch)
                return decode_data_url_png(page.evaluate("() => window.__H2B__.getDataUrl()"))

            # =================================================================
            # FIGURE 1: Axial Cutaway Comparison (1280x720 tiles -> 2x2 board)
            # =================================================================
            print("[MV Render] 1/2 Rendering Figure 1 (Axial Cutaway: R_manual vs B_multi_raw, isolated & mounted)...")
            cut_cam = {"eye": [-78.0, 10.0, 142.0], "target": [0.0, 0.0, 142.0], "vfov": 36.0}
            cut_base = {
                "stationContext": "formal_03", "renderMode": "pbr_npr", "overrideTextures": None,
                "sunPreset": "sun_relight_stress", "bgMode": "studio_dark",
                "showRing": False, "cutawayX": True, "timeSec": 8.4,
            }
            im_c_r_iso = snap({**cut_base, "candidateKey": "R_manual", "candidateUrl": url_R, "candidateBindMatrix": MAT_T126, "showCore": False, "showShuttle": False}, cut_cam)
            im_c_b_iso = snap({**cut_base, "candidateKey": "B_multi_raw", "candidateUrl": url_B, "candidateBindMatrix": b_mat_cm, "showCore": False, "showShuttle": False}, cut_cam)
            im_c_r_mnt = snap({**cut_base, "candidateKey": "R_manual", "candidateUrl": url_R, "candidateBindMatrix": MAT_T126, "showCore": True, "showShuttle": True}, cut_cam)
            im_c_b_mnt = snap({**cut_base, "candidateKey": "B_multi_raw", "candidateUrl": url_B, "candidateBindMatrix": b_mat_cm, "showCore": True, "showShuttle": True}, cut_cam)

            make_board(
                [
                    (im_c_r_iso, "1. R_manual (592t, 15,916 m3): Straight 16.20m Dark Bore", (46, 170, 108)),
                    (im_c_b_iso, "2. B_multi (973.6kt, 5,151 m3): Thin Hollow Wall + White Bleed", (218, 92, 62)),
                    (im_c_r_mnt, "3. R_manual + 03 Core (15.95m Liner) & Shuttle t=8.4s", (46, 170, 108)),
                    (im_c_b_mnt, "4. B_multi + 03 Core: Clears Liner (16.33m), +0.55m Overhang", (226, 164, 58)),
                ],
                cols=2, tile_w=640, tile_h=360,
                title="H2B-MV FIG 1 — AXIAL CUTAWAY: R_manual (TRUTH) vs B_multi_raw (43.6072m SCALE)",
                subtitle=f"Identical lighting (sun_relight_stress), camera & uniform scale (s={b_scale:.4f}). Exposes thin hollowed wall, white bleed, void & overhang.",
                out_path=RENDERS_DIR / "fig1_mv_axial_cutaway.png",
            )

            # =================================================================
            # FIGURE 2: Exact Holdout-Camera Oblique & Rear-Opening Comparison
            # =================================================================
            print("[MV Render] 2/2 Rendering Figure 2 (Exact Holdout 70mm Camera: PBR, Neutral Clay & Rear Opening)...")
            page.set_viewport_size({"width": 896, "height": 896})
            page.evaluate("() => window.__H2B__.resize(896, 896)")

            hold_cam = {"eye": h_eye, "target": [0.0, 0.0, 142.0], "vfov": h_vfov}
            rear_cam = {"eye": [58.0, 24.0, 48.0], "target": [0.0, 0.0, 142.0], "vfov": 30.0}
            iso_hold = {
                "stationContext": "formal_03", "overrideTextures": None,
                "sunPreset": "sun_relight_stress", "bgMode": "studio_light",
                "showCore": False, "showShuttle": False, "showRing": False, "cutawayX": False, "timeSec": 7.5,
            }
            im_hold_ref = Image.open(args.holdout_ref).convert("RGB")
            im_h_r_pbr = snap({**iso_hold, "candidateKey": "R_manual", "candidateUrl": url_R, "candidateBindMatrix": MAT_T126, "renderMode": "pbr_npr"}, hold_cam)
            im_h_b_pbr = snap({**iso_hold, "candidateKey": "B_multi_raw", "candidateUrl": url_B, "candidateBindMatrix": b_mat_cm, "renderMode": "pbr_npr"}, hold_cam)
            im_h_r_clay = snap({**iso_hold, "candidateKey": "R_manual", "candidateUrl": url_R, "candidateBindMatrix": MAT_T126, "renderMode": "neutral_clay", "bgMode": "studio_dark"}, hold_cam)
            im_h_b_clay = snap({**iso_hold, "candidateKey": "B_multi_raw", "candidateUrl": url_B, "candidateBindMatrix": b_mat_cm, "renderMode": "neutral_clay", "bgMode": "studio_dark"}, hold_cam)

            # Tile 6: Rear opening check (B_multi_raw from rear oblique, proving open back + white interior + lugs)
            im_h_b_rear = snap({**iso_hold, "candidateKey": "B_multi_raw", "candidateUrl": url_B, "candidateBindMatrix": b_mat_cm, "renderMode": "pbr_npr", "sunPreset": "sun_default", "bgMode": "studio_dark"}, rear_cam)

            diffs = {
                "B_multi_vs_R_manual_holdout_pbr": image_diff(im_h_r_pbr, im_h_b_pbr),
                "B_multi_vs_R_manual_holdout_clay": image_diff(im_h_r_clay, im_h_b_clay),
                "B_multi_vs_R_manual_cutaway_iso": image_diff(im_c_r_iso, im_c_b_iso),
            }

            lc_note = ""
            if light_audit:
                lc_note = f" | Light-QEM: {light_audit['output_triangles']:,}t (stalled={light_audit['stalled_above_target']})"

            make_board(
                [
                    (im_hold_ref, "1. Ref holdout.png (Blender 70mm Truth)", (68, 150, 224)),
                    (im_h_r_pbr, "2. R_manual @ Holdout 70mm (WebGL2 PBR)", (46, 170, 108)),
                    (im_h_b_pbr, f"3. B_multi PBR (MAD={diffs['B_multi_vs_R_manual_holdout_pbr']['mad_rgb_255']}, Ochre OK)", (226, 164, 58)),
                    (im_h_r_clay, "4. R_manual Clay (Steep Front Taper)", (130, 145, 165)),
                    (im_h_b_clay, f"5. B_multi Clay (Boxy +5.8m, MAD={diffs['B_multi_vs_R_manual_holdout_clay']['mad_rgb_255']})", (218, 92, 62)),
                    (im_h_b_rear, "6. B_multi Rear (Open Back / White Wall)", (186, 116, 226)),
                ],
                cols=3, tile_w=460, tile_h=460,
                title="H2B-MV FIG 2 — HOLDOUT 70mm OBLIQUE COMPARISON, CLAY SHAPE & REAR CHECK",
                subtitle=f"Exact projection.json holdout camera (dir=[-0.429,0.208,0.879], r=124m, 70mm / 28.84 deg) & identical lighting.{lc_note}",
                out_path=RENDERS_DIR / "fig2_mv_holdout_oblique.png",
            )
            browser.close()

        metrics_path = MV_ROOT / "audit" / "mv_render_metrics.json"
        metrics_path.write_text(json.dumps({
            "console_errors": console_errors,
            "page_errors": page_errors,
            "holdout_camera_station_m": {"eye": [round(x, 4) for x in h_eye], "target": [0.0, 0.0, 142.0], "vfov_deg": round(h_vfov, 4)},
            "visual_diffs": diffs,
        }, indent=2) + "\n", encoding="utf-8")
        print(f"MV Render DONE | console_errors={len(console_errors)} | page_errors={len(page_errors)} | diffs={diffs}")
        assert len(console_errors) == 0 and len(page_errors) == 0
    finally:
        srv.terminate()


if __name__ == "__main__":
    main()
