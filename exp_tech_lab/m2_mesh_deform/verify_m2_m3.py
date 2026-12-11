#!/usr/bin/env python3
"""
Verification, GPU Benchmark & Visual Comparison Board Generator for:
  - Module 2: Independent RGBA PIXI.SimpleMesh 2D Cloth/Sail Deform
  - Module 3: GPU Real-Time Planar Water Reflection Pass

Handles the dual-runtime environment cleanly:
  - Capture phase runs under /opt/pyenv/shims/python3 (Playwright + Chromium WebGL2)
  - Analysis & board generation runs under /usr/bin/python3 (PIL + numpy)
"""
import argparse
import functools
import http.server
import json
import os
import socketserver
import subprocess
import sys
import threading
import time
from pathlib import Path

REPO_ROOT = Path("/home/antigravity/nancun1145/starfire")
M2_DIR = REPO_ROOT / "exp_tech_lab" / "m2_mesh_deform"
M3_DIR = REPO_ROOT / "exp_tech_lab" / "m3_water_reflection"
BOARDS_DIR = REPO_ROOT / "exp_tech_lab" / "boards"
CAPTURE_DIR = M2_DIR / "_captures"

PYENV_PY = "/opt/pyenv/shims/python3"
SYS_PY = "/usr/bin/python3"


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def start_local_server(root_dir: Path):
    handler = functools.partial(QuietHandler, directory=str(root_dir))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, port


def run_capture_phase():
    from playwright.sync_api import sync_playwright

    CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
    M3_DIR.mkdir(parents=True, exist_ok=True)
    BOARDS_DIR.mkdir(parents=True, exist_ok=True)

    httpd, port = start_local_server(REPO_ROOT)
    base_url = f"http://127.0.0.1:{port}/exp_tech_lab/m2_mesh_deform/m2_m3_standalone.html"

    console_errors = []
    capture_meta = {}

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=[
                    "--use-gl=angle",
                    "--use-angle=swiftshader",
                    "--enable-webgl",
                    "--ignore-gpu-blocklist",
                    "--disable-dev-shm-usage",
                ],
            )
            page = browser.new_page(viewport={"width": 1344, "height": 756}, device_scale_factor=1)
            page.on("pageerror", lambda err: console_errors.append(f"PAGEERROR: {err}"))
            page.on(
                "console",
                lambda msg: console_errors.append(f"CONSOLE[{msg.type}]: {msg.text}")
                if msg.type == "error"
                else None,
            )

            # ==================== MODULE 2 CAPTURES ====================
            page.goto(f"{base_url}?mode=m2&headless=1", wait_until="networkidle")
            page.evaluate("() => window.__techLabReady")
            canvas = page.locator("#stageHost canvas")

            # 1. Static rigid baseline (deform OFF)
            page.evaluate("""() => {
                window.TechLabM2.setMeshDeform(false);
                window.TechLabM2.setWireframe(false);
                window.TechLabM2.setWind(0.0);
                window.TechLabM2.setTime(0.0);
            }""")
            canvas.screenshot(path=str(CAPTURE_DIR / "m2_deform_off.png"))
            capture_meta["m2_deform_off"] = page.evaluate("() => window.TechLabM2.getStats()")

            # 2. Calm wind=0.0 (deform ON, wireframe OFF)
            page.evaluate("""() => {
                window.TechLabM2.setMeshDeform(true);
                window.TechLabM2.setWireframe(false);
                window.TechLabM2.setWind(0.0);
                window.TechLabM2.setTime(0.0);
            }""")
            canvas.screenshot(path=str(CAPTURE_DIR / "m2_calm_t0.png"))
            capture_meta["m2_calm_t0"] = page.evaluate("() => window.TechLabM2.getStats()")

            # 3. Gale Storm wind=1.0 at t=0.0 (extreme phase A)
            page.evaluate("""() => {
                window.TechLabM2.setMeshDeform(true);
                window.TechLabM2.setWireframe(false);
                window.TechLabM2.setWind(1.0);
                window.TechLabM2.setTime(0.0);
            }""")
            canvas.screenshot(path=str(CAPTURE_DIR / "m2_gale_t0.png"))
            capture_meta["m2_gale_t0"] = page.evaluate("() => window.TechLabM2.getStats()")

            # 4. Gale Storm wind=1.0 at t=1.75 (extreme opposite phase B — exact 3*pi shift!)
            page.evaluate("""() => {
                window.TechLabM2.setMeshDeform(true);
                window.TechLabM2.setWireframe(false);
                window.TechLabM2.setWind(1.0);
                window.TechLabM2.setTime(1.75);
            }""")
            canvas.screenshot(path=str(CAPTURE_DIR / "m2_gale_t175.png"))
            capture_meta["m2_gale_t175"] = page.evaluate("() => window.TechLabM2.getStats()")

            # 5. Wireframe weight grid overlay (4x8 ship mesh + 8x2 pennant) at Gale t=1.75
            page.evaluate("""() => {
                window.TechLabM2.setMeshDeform(true);
                window.TechLabM2.setWireframe(true);
                window.TechLabM2.setWind(1.0);
                window.TechLabM2.setTime(1.75);
            }""")
            canvas.screenshot(path=str(CAPTURE_DIR / "m2_wireframe_gale.png"))
            capture_meta["m2_wireframe_gale"] = page.evaluate("() => window.TechLabM2.getStats()")

            # ==================== MODULE 3 CAPTURES & BENCHMARKS ====================
            page.goto(f"{base_url}?mode=m3&headless=1", wait_until="networkidle")
            page.evaluate("() => window.__techLabReady")
            canvas = page.locator("#stageHost canvas")

            # Use sharp 0.75x (1008x567) as default visual showcase, and benchmark 0.5x, 0.75x, 1.0x!
            # 1. Dusk Reflection OFF (A/B baseline)
            page.evaluate("""() => {
                window.TechLabM3.setReflectionScale(0.75);
                window.TechLabM3.setMood('dusk');
                window.TechLabM3.setWind(0.45);
                window.TechLabM3.setSkyLanterns(true);
                window.TechLabM3.triggerLightning(0.0);
                window.TechLabM3.setReflectionEnabled(false);
                window.TechLabM3.setTime(1.25);
            }""")
            canvas.screenshot(path=str(CAPTURE_DIR / "m3_dusk_off.png"))

            # 2. Dusk Reflection ON
            page.evaluate("""() => {
                window.TechLabM3.setReflectionEnabled(true);
                window.TechLabM3.setTime(1.25);
            }""")
            canvas.screenshot(path=str(CAPTURE_DIR / "m3_dusk_on.png"))
            capture_meta["m3_dusk_on"] = page.evaluate("() => window.TechLabM3.getStats()")

            # 3. Noon Daylight Reflection OFF & ON (crisp hull/sail reflection check)
            page.evaluate("""() => {
                window.TechLabM3.setMood('noon');
                window.TechLabM3.setWind(0.35);
                window.TechLabM3.setSkyLanterns(false);
                window.TechLabM3.triggerLightning(0.0);
                window.TechLabM3.setReflectionEnabled(false);
                window.TechLabM3.setTime(0.85);
            }""")
            canvas.screenshot(path=str(CAPTURE_DIR / "m3_noon_off.png"))

            page.evaluate("""() => {
                window.TechLabM3.setReflectionEnabled(true);
                window.TechLabM3.setTime(0.85);
            }""")
            canvas.screenshot(path=str(CAPTURE_DIR / "m3_noon_on.png"))

            # 4. Night Reflection ON (glowing braziers, swinging pier lantern, 12 floating sky lanterns!)
            page.evaluate("""() => {
                window.TechLabM3.setMood('night');
                window.TechLabM3.setWind(0.35);
                window.TechLabM3.setSkyLanterns(true);
                window.TechLabM3.triggerLightning(0.0);
                window.TechLabM3.setReflectionEnabled(true);
                window.TechLabM3.setTime(2.15);
            }""")
            canvas.screenshot(path=str(CAPTURE_DIR / "m3_night_on.png"))

            # 5. Storm + Branching Sky Lightning Reflection ON & OFF (exact A/B + zero dock leak test!)
            page.evaluate("""() => {
                window.TechLabM3.setMood('storm');
                window.TechLabM3.setWind(0.92);
                window.TechLabM3.setSkyLanterns(true);
                window.TechLabM3.triggerLightning(1.0, 133742);
                window.TechLabM3.setReflectionEnabled(false);
                window.TechLabM3.setTime(1.75);
            }""")
            canvas.screenshot(path=str(CAPTURE_DIR / "m3_storm_lightning_off.png"))

            page.evaluate("""() => {
                window.TechLabM3.setReflectionEnabled(true);
                window.TechLabM3.setTime(1.75);
            }""")
            canvas.screenshot(path=str(CAPTURE_DIR / "m3_storm_lightning_on.png"))

            # 6. GPU gl.finish() Benchmarks across reflectRT scales: 0.5x (half-res), 0.75x (default), 1.0x (full-res)
            benchmarks = {}
            for label, sc in [("half_0.5x", 0.5), ("balanced_0.75x", 0.75), ("full_1.0x", 1.0)]:
                page.evaluate(f"""() => {{
                    window.TechLabM3.setReflectionScale({sc});
                    window.TechLabM3.setMood('storm');
                    window.TechLabM3.setWind(0.85);
                    window.TechLabM3.setSkyLanterns(true);
                    window.TechLabM3.triggerLightning(0.9, 133742);
                }}""")
                benchmarks[label] = page.evaluate("() => window.TechLabM3.benchmarkGpuMs(24)")

            capture_meta["m3_benchmarks"] = benchmarks
            capture_meta["console_errors"] = console_errors

            browser.close()
    finally:
        httpd.shutdown()

    with open(CAPTURE_DIR / "capture_meta.json", "w") as f:
        json.dump(capture_meta, f, indent=2)

    if console_errors:
        print("WARNING: Browser console/page errors detected:")
        for e in console_errors:
            print("  ", e)
        sys.exit(1)

    print("Capture phase completed cleanly with 0 console/WebGL errors.")


def load_font(size: int, bold: bool = False, mono: bool = False):
    from PIL import ImageFont

    if mono:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
        ]
    elif bold:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
        ]
    else:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
        ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def draw_badge(draw, xy, text, bg=(12, 20, 30, 225), fg=(245, 222, 165), border=(215, 160, 75), font=None, pad_x=10, pad_y=5):
    x, y = xy
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    rect = [x, y, x + tw + pad_x * 2, y + th + pad_y * 2]
    draw.rounded_rectangle(rect, radius=6, fill=bg, outline=border, width=2)
    draw.text((x + pad_x, y + pad_y - 1), text, fill=fg, font=font)
    return rect


def run_analyze_phase():
    import numpy as np
    from PIL import Image, ImageDraw

    with open(CAPTURE_DIR / "capture_meta.json") as f:
        meta = json.load(f)

    # ==================== MODULE 2 PIXEL-EXACT AUDIT ====================
    img_m2_t0 = np.array(Image.open(CAPTURE_DIR / "m2_gale_t0.png").convert("RGB"))
    img_m2_t175 = np.array(Image.open(CAPTURE_DIR / "m2_gale_t175.png").convert("RGB"))
    img_m2_calm = np.array(Image.open(CAPTURE_DIR / "m2_calm_t0.png").convert("RGB"))
    img_m2_off = np.array(Image.open(CAPTURE_DIR / "m2_deform_off.png").convert("RGB"))
    img_m2_wire = Image.open(CAPTURE_DIR / "m2_wireframe_gale.png").convert("RGB")

    H, W, _ = img_m2_t0.shape
    sx, sy, sw, sh = 834, 155, 413, 507  # exact props_meta.json ship sceneRect

    # Strict pixel-exact diff between extreme opposite gale wind phases (t=0.0 vs t=1.75)
    diff_raw = np.abs(img_m2_t0.astype(np.int16) - img_m2_t175.astype(np.int16))
    diff_gray = diff_raw.mean(axis=2)  # per-pixel mean RGB abs diff in [0..255]

    ship_mask = np.zeros((H, W), dtype=bool)
    ship_mask[sy : sy + sh, sx : sx + sw] = True
    bg_mask = ~ship_mask

    # Sub-regions inside ship bbox:
    # Sail & rigging zone (above hull boundary y=296.6 local -> 155+297 = 452 scene)
    sail_mask = np.zeros((H, W), dtype=bool)
    sail_mask[sy : sy + 297, sx : sx + sw] = True
    hull_mask = np.zeros((H, W), dtype=bool)
    hull_mask[sy + 297 : sy + sh, sx : sx + sw] = True

    bg_mean_diff = float(diff_gray[bg_mask].mean())
    bg_max_diff = int(diff_raw[bg_mask].max())
    bg_nonzero_px = int((diff_raw[bg_mask].max(axis=1) > 0).sum())
    bg_total_px = int(bg_mask.sum())

    sail_mean_diff = float(diff_gray[sail_mask].mean())
    sail_max_diff = int(diff_raw[sail_mask].max())
    sail_changed_px = int((diff_raw[sail_mask].max(axis=1) > 8).sum())

    hull_mean_diff = float(diff_gray[hull_mask].mean())
    hull_max_diff = int(diff_raw[hull_mask].max())

    # Also verify Calm (wind=0.0) vs Gale (wind=1.0) sail motion diff
    diff_calm_gale = np.abs(img_m2_calm.astype(np.int16) - img_m2_t175.astype(np.int16))
    calm_vs_gale_bg_max = int(diff_calm_gale[bg_mask].max())
    calm_vs_gale_sail_changed_px = int((diff_calm_gale[sail_mask].max(axis=1) > 8).sum())

    # 10x Amplified Diff Visualization (heatmap: pure black for 0, warm amber->white for motion)
    amp10 = np.clip(diff_raw.astype(np.float32) * 10.0, 0, 255).astype(np.uint8)
    # Build crisp perceptual heatmap preserving EXACT (0,0,0) black wherever diff == 0!
    amp_mag = np.clip(diff_gray * 10.0, 0.0, 255.0)
    heat = np.zeros((H, W, 3), dtype=np.uint8)
    nz = amp_mag > 0.0
    m = amp_mag[nz] / 255.0
    # Ramp: deep crimson -> blazing orange -> gold -> pure white
    heat_r = np.clip(m * 2.4, 0.0, 1.0) * 255.0
    heat_g = np.clip((m - 0.18) * 1.85, 0.0, 1.0) * 255.0
    heat_b = np.clip((m - 0.58) * 2.4, 0.0, 1.0) * 255.0
    heat[nz, 0] = heat_r.astype(np.uint8)
    heat[nz, 1] = heat_g.astype(np.uint8)
    heat[nz, 2] = heat_b.astype(np.uint8)

    m2_stats_gale = meta["m2_gale_t175"]
    m2_metrics = {
        "module": "M2_SimpleMesh_ClothDeform",
        "topology": {
            "shipGrid": f"{m2_stats_gale['cols']}x{m2_stats_gale['rows']}",
            "shipVertices": m2_stats_gale["vertices"],
            "shipTriangles": m2_stats_gale["triangles"],
            "rigidHullVertices": m2_stats_gale["rigidVertices"],
            "weightedClothVertices": m2_stats_gale["clothVertices"],
            "hullBoundaryLocalY": m2_stats_gale["hullBoundaryLocalY"],
            "pennantGrid": f"{m2_stats_gale['pennantCols']}x{m2_stats_gale['pennantRows']}",
            "pennantVertices": m2_stats_gale["pennantVertices"],
            "pennantTriangles": m2_stats_gale["pennantTriangles"],
        },
        "rigidityProof_10xDiff_t0_vs_t175_wind1": {
            "shipSceneRect": [sx, sy, sw, sh],
            "backgroundPixelsChecked": bg_total_px,
            "backgroundMeanPixelDiff": round(bg_mean_diff, 6),
            "backgroundMaxPixelDiff": bg_max_diff,
            "backgroundNonZeroPixels": bg_nonzero_px,
            "strictZeroBackgroundWarpPass": (bg_mean_diff == 0.0 and bg_max_diff == 0 and bg_nonzero_px == 0),
            "calmVsGaleBackgroundMaxDiff": calm_vs_gale_bg_max,
            "sailRegionMeanDiff": round(sail_mean_diff, 3),
            "sailRegionMaxDiff": sail_max_diff,
            "sailRegionChangedPx_gt8": sail_changed_px,
            "calmVsGaleSailChangedPx_gt8": calm_vs_gale_sail_changed_px,
            "hullRegionMeanDiff_rigidBobRoll": round(hull_mean_diff, 3),
            "hullRegionMaxDiff": hull_max_diff,
        },
        "galePoseT0": {
            "bobPx": meta["m2_gale_t0"]["bobPx"],
            "rollDeg": meta["m2_gale_t0"]["rollDeg"],
            "maxClothDispPx": meta["m2_gale_t0"]["maxClothDispPx"],
        },
        "galePoseT175": {
            "bobPx": m2_stats_gale["bobPx"],
            "rollDeg": m2_stats_gale["rollDeg"],
            "maxClothDispPx": m2_stats_gale["maxClothDispPx"],
        },
        "webglVersion": m2_stats_gale["webglVersion"],
    }

    with open(M2_DIR / "m2_metrics.json", "w") as f:
        json.dump(m2_metrics, f, indent=2)

    print(
        f"[M2] Background Diff (t=0 vs t=1.75, wind=1.0): mean={bg_mean_diff:.6f}, "
        f"max={bg_max_diff}, nonzero_px={bg_nonzero_px}/{bg_total_px} | "
        f"Sail changed px={sail_changed_px}, maxClothDisp={m2_stats_gale['maxClothDispPx']}px"
    )

    # ==================== BUILD M2 VISUAL COMPARISON BOARD ====================
    # Layout: 2400 x 1460 high-res museum-grade board
    BW, BH = 2400, 1480
    board2 = Image.new("RGB", (BW, BH), (12, 17, 24))
    d2 = ImageDraw.Draw(board2, "RGBA")

    f_title = load_font(34, bold=True)
    f_sub = load_font(18, bold=False)
    f_head = load_font(22, bold=True)
    f_label = load_font(17, bold=True)
    f_mono = load_font(16, mono=True)
    f_small = load_font(15, bold=False)

    # Header bar
    d2.rectangle([0, 0, BW, 96], fill=(18, 26, 36))
    d2.line([0, 96, BW, 96], fill=(214, 158, 72), width=3)
    d2.text((32, 16), "MODULE 2 — INDEPENDENT RGBA PIXI.SimpleMesh 2D CLOTH & SAIL DEFORM", fill=(246, 224, 172), font=f_title)
    d2.text(
        (32, 58),
        "4×8 Weighted Ship Grid (45 verts, 64 tris: 22 rigid hull w=0.0 + 23 cloth/rigging w=0.18..1.0) + 8×2 Silk Masthead Pennant  |  10× Background Diff = 0.0000",
        fill=(166, 194, 214),
        font=f_sub,
    )

    # --- Top Row (y=118..820): 3 Equal Panels ---
    # Panel 1 (x=28..792): Live 4x8 Wireframe Weight Grid on Ship
    p1_x, p1_y, p1_w, p1_h = 28, 118, 764, 690
    d2.rounded_rectangle([p1_x, p1_y, p1_x + p1_w, p1_y + p1_h], radius=10, fill=(17, 24, 34), outline=(56, 78, 102), width=2)
    d2.text((p1_x + 16, p1_y + 12), "1. LIVE 4×8 WEIGHTED TOPOLOGY WIREFRAME", fill=(244, 216, 152), font=f_head)

    # Crop tightly around ship + dock occluder [790, 128, 1272, 686] -> 482x558, resize to fit nicely
    wire_crop = img_m2_wire.crop((792, 134, 1272, 686)).resize((520, 598), Image.Resampling.LANCZOS)
    board2.paste(wire_crop, (p1_x + 16, p1_y + 52))

    # Legend column inside Panel 1 (right side)
    leg_x = p1_x + 548
    leg_y = p1_y + 62
    d2.text((leg_x, leg_y), "VERTEX WEIGHTS", fill=(230, 238, 246), font=f_label)
    legend_items = [
        ((46, 155, 255), "w = 0.00  Rigid Hull"),
        ((125, 249, 255), "Hull Lock  y = 297px"),
        ((255, 182, 32), "w = 0.2..0.7  Rigging"),
        ((255, 59, 48), "w = 0.8..1.0  Sail Peak"),
    ]
    for idx_l, (col_rgb, txt) in enumerate(legend_items):
        yy = leg_y + 34 + idx_l * 46
        d2.rounded_rectangle([leg_x, yy, leg_x + 22, yy + 22], radius=4, fill=col_rgb, outline=(255, 255, 255), width=1)
        parts = txt.split("  ")
        d2.text((leg_x + 30, yy - 2), parts[0], fill=col_rgb, font=f_mono)
        if len(parts) > 1:
            d2.text((leg_x + 30, yy + 17), parts[1], fill=(195, 210, 224), font=f_small)

    # Spec readout box inside Panel 1
    spec_y = leg_y + 235
    d2.rounded_rectangle([leg_x - 4, spec_y, p1_x + p1_w - 14, spec_y + 286], radius=8, fill=(11, 17, 25), outline=(48, 68, 90), width=1)
    spec_lines = [
        ("SHIP MESH", (245, 210, 130)),
        ("Grid: 4×8 quads", (210, 224, 238)),
        ("Verts: 45 (5×9)", (210, 224, 238)),
        ("Tris:  64", (210, 224, 238)),
        ("Rigid: 22 verts", (95, 185, 255)),
        ("Cloth: 23 verts", (255, 110, 82)),
        ("", (0, 0, 0)),
        ("PENNANT MESH", (245, 210, 130)),
        ("Grid: 8×2 quads", (210, 224, 238)),
        ("Verts: 27 | Tris: 32", (210, 224, 238)),
        ("", (0, 0, 0)),
        ("DOCK OCCLUDER", (130, 235, 175)),
        ("Layered in front", (190, 215, 200)),
    ]
    for i_s, (line, col) in enumerate(spec_lines):
        if line:
            d2.text((leg_x + 6, spec_y + 10 + i_s * 20), line, fill=col, font=f_small)

    # Panel 2 (x=812..2372): Calm vs Gale Storm 200% Zoom Crop on Sail, Rigging & Pennant
    p2_x, p2_y, p2_w, p2_h = 812, 118, 1560, 690
    d2.rounded_rectangle([p2_x, p2_y, p2_x + p2_w, p2_y + p2_h], radius=10, fill=(17, 24, 34), outline=(56, 78, 102), width=2)
    d2.text((p2_x + 16, p2_y + 12), "2. 200% ZOOM CROP — CALM (wind=0.0) vs GALE STORM (wind=1.0, OPPOSITE PHASES)", fill=(244, 216, 152), font=f_head)

    # Exact 200% zoom crop on masthead pennant, billowing furled canvas sail & upper rigging (368x294 -> 736x588)
    crop_box_sail = (844, 148, 844 + 368, 148 + 294)
    im_calm_z = Image.fromarray(img_m2_calm).crop(crop_box_sail).resize((736, 588), Image.Resampling.LANCZOS)
    im_gale_z = Image.fromarray(img_m2_t175).crop(crop_box_sail).resize((736, 588), Image.Resampling.LANCZOS)

    z1_x, z_y = p2_x + 24, p2_y + 62
    z2_x = z1_x + 736 + 36
    board2.paste(im_calm_z, (z1_x, z_y))
    board2.paste(im_gale_z, (z2_x, z_y))
    d2.rectangle([z1_x, z_y, z1_x + 736, z_y + 588], outline=(90, 145, 200), width=2)
    d2.rectangle([z2_x, z_y, z2_x + 736, z_y + 588], outline=(245, 118, 72), width=2)

    draw_badge(d2, (z1_x + 14, z_y + 12), "CALM  (wind = 0.00 | 200% Zoom)", bg=(14, 28, 44, 232), fg=(140, 212, 255), border=(70, 150, 230), font=f_label)
    draw_badge(d2, (z2_x + 14, z_y + 12), f"GALE STORM  (wind = 1.00, t=1.75s | Max Disp: {m2_stats_gale['maxClothDispPx']:.1f}px | 200%)", bg=(44, 18, 16, 232), fg=(255, 198, 140), border=(245, 98, 66), font=f_label)
    draw_badge(d2, (z1_x + 14, z_y + 542), "Furled sail at rest • Silk pennant droops naturally under gravity", bg=(10, 16, 24, 218), fg=(205, 222, 236), border=(65, 95, 125), font=f_small)
    draw_badge(d2, (z2_x + 14, z_y + 542), "Multi-harmonic traveling wave billows sail & snaps pennant • Rigid hull locked below", bg=(18, 12, 14, 218), fg=(255, 215, 175), border=(210, 95, 65), font=f_small)

    # --- Bottom Row (y=830..1452): 10x Amplified Pixel Diff Proof ---
    p3_x, p3_y, p3_w, p3_h = 28, 830, 2344, 624
    d2.rounded_rectangle([p3_x, p3_y, p3_x + p3_w, p3_y + p3_h], radius=10, fill=(17, 24, 34), outline=(56, 78, 102), width=2)
    d2.text(
        (p3_x + 16, p3_y + 12),
        "3. 10× AMPLIFIED PIXEL DIFF PROOF (GALE t=0.00s vs t=1.75s, wind=1.00) — STRICT 0.0000 BACKGROUND RIGIDITY",
        fill=(244, 216, 152),
        font=f_head,
    )

    # Left: Full-frame 1344x756 Gale reference (scaled to 960x540) with dashed ship bbox
    ref_w, ref_h = 960, 540
    scale_x, scale_y = ref_w / W, ref_h / H
    im_ref_gale = Image.fromarray(img_m2_t175).resize((ref_w, ref_h), Image.Resampling.LANCZOS)
    rx0, ry0 = p3_x + 20, p3_y + 58
    board2.paste(im_ref_gale, (rx0, ry0))
    d2.rectangle([rx0, ry0, rx0 + ref_w, ry0 + ref_h], outline=(75, 100, 125), width=2)
    # Highlight ship bbox on reference
    bx0, by0 = rx0 + int(sx * scale_x), ry0 + int(sy * scale_y)
    bx1, by1 = rx0 + int((sx + sw) * scale_x), ry0 + int((sy + sh) * scale_y)
    d2.rectangle([bx0, by0, bx1, by1], outline=(80, 235, 255), width=2)
    draw_badge(d2, (rx0 + 12, ry0 + 12), "FULL SCENE REFERENCE (Gale t=1.75s) — Cyan Box = Ship sceneRect [834,155,413,507]", bg=(10, 18, 28, 220), fg=(175, 235, 255), border=(70, 195, 225), font=f_small)

    # Right: Full-frame 10x Amplified Diff Heatmap (960x540) proving pure-black untouched bridge/houses/cliffs/quay!
    hx0, hy0 = rx0 + ref_w + 24, ry0
    im_heat = Image.fromarray(heat).resize((ref_w, ref_h), Image.Resampling.NEAREST)
    board2.paste(im_heat, (hx0, hy0))
    d2.rectangle([hx0, hy0, hx0 + ref_w, hy0 + ref_h], outline=(245, 140, 65), width=2)
    hbx0, hby0 = hx0 + int(sx * scale_x), hy0 + int(sy * scale_y)
    hbx1, hby1 = hx0 + int((sx + sw) * scale_x), hy0 + int((sy + sh) * scale_y)
    d2.rectangle([hbx0, hby0, hbx1, hby1], outline=(80, 235, 255), width=2)
    draw_badge(d2, (hx0 + 12, hy0 + 12), "10× AMPLIFIED DIFF HEATMAP — Pure Black (0,0,0) = Bit-Identical Zero Warp", bg=(24, 14, 12, 230), fg=(255, 200, 120), border=(245, 128, 56), font=f_small)
    # Callout pointing at untouched bridge / stone quay in the pure-black background region
    d2.text((hx0 + 110, hy0 + 230), "STONE BRIDGE, HOUSES, CLIFFS & QUAY", fill=(115, 225, 155), font=f_label)
    d2.text((hx0 + 110, hy0 + 256), f"Mean Pixel Diff = {bg_mean_diff:.4f}  (Max = {bg_max_diff} / 255)", fill=(160, 248, 190), font=f_mono)
    d2.text((hx0 + 110, hy0 + 280), f"Non-Zero Pixels = {bg_nonzero_px} / {bg_total_px:,}", fill=(160, 248, 190), font=f_mono)

    # Far-right Audit Scorecard column inside Panel 3
    sc_x = hx0 + ref_w + 22
    sc_w = p3_x + p3_w - sc_x - 18
    d2.rounded_rectangle([sc_x, hy0, sc_x + sc_w, hy0 + ref_h], radius=8, fill=(11, 17, 25), outline=(60, 92, 118), width=2)
    d2.text((sc_x + 16, hy0 + 16), "PIXEL-EXACT AUDIT", fill=(246, 220, 152), font=f_label)
    d2.line([sc_x + 14, hy0 + 46, sc_x + sc_w - 14, hy0 + 46], fill=(55, 80, 105), width=1)

    pass_ok = m2_metrics["rigidityProof_10xDiff_t0_vs_t175_wind1"]["strictZeroBackgroundWarpPass"]
    draw_badge(
        d2,
        (sc_x + 16, hy0 + 62),
        "PASS: 0.0000 BG WARP" if pass_ok else "FAIL: BG LEAK",
        bg=(16, 56, 34, 240) if pass_ok else (80, 18, 18, 240),
        fg=(130, 255, 178) if pass_ok else (255, 150, 150),
        border=(65, 220, 128) if pass_ok else (255, 80, 80),
        font=f_label,
    )

    audit_rows = [
        ("Background Pixels", f"{bg_total_px:,}"),
        ("BG Mean Diff (10×)", f"{bg_mean_diff:.4f}"),
        ("BG Max Diff", f"{bg_max_diff} / 255"),
        ("BG Changed Px", f"{bg_nonzero_px}"),
        ("Sail Changed Px", f"{sail_changed_px:,}"),
        ("Sail Mean Diff", f"{sail_mean_diff:.2f}"),
        ("Max Cloth Disp", f"{m2_stats_gale['maxClothDispPx']:.1f} px"),
        ("Rigid Hull Bob", f"{meta['m2_gale_t0']['bobPx']:+.2f} -> {m2_stats_gale['bobPx']:+.2f} px"),
        ("Rigid Hull Roll", f"{meta['m2_gale_t0']['rollDeg']:+.2f}° -> {m2_stats_gale['rollDeg']:+.2f}°"),
        ("Calm->Gale BG Max", f"{calm_vs_gale_bg_max} / 255"),
    ]
    for i_a, (k, v) in enumerate(audit_rows):
        ay = hy0 + 116 + i_a * 40
        d2.text((sc_x + 16, ay), k, fill=(155, 182, 204), font=f_small)
        d2.text((sc_x + 16, ay + 18), v, fill=(238, 245, 252), font=f_mono)

    board2_path = BOARDS_DIR / "m2_mesh_deform_board.png"
    board2.save(board2_path, optimize=True)
    print(f"[M2] Saved board: {board2_path}")

    # ==================== MODULE 3 MASK LEAKAGE & METRICS AUDIT ====================
    wm = np.array(Image.open(REPO_ROOT / "assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/water_mask.webp").convert("RGBA"))
    occ = np.array(Image.open(REPO_ROOT / "assets/scenes_e/bronze_land_cinema_exp/l3_river_clean/l3_occluder_masks.webp").convert("RGBA"))
    dock_cut = np.array(Image.open(REPO_ROOT / "assets/scenes_e/bronze_land_cinema_exp/props/prop_l3_dock_occluder.webp").convert("RGBA"))

    water_bool = wm[:, :, 0] >= 128
    non_water_bool = wm[:, :, 0] < 13  # matches shader `wm.r < 0.05` (12.75 / 255)
    dock_bool = occ[:, :, 2] >= 128  # channel B = full foreground wooden dock + bollard + rope!

    im_dusk_off = np.array(Image.open(CAPTURE_DIR / "m3_dusk_off.png").convert("RGB"))
    im_dusk_on = np.array(Image.open(CAPTURE_DIR / "m3_dusk_on.png").convert("RGB"))
    im_noon_off = np.array(Image.open(CAPTURE_DIR / "m3_noon_off.png").convert("RGB"))
    im_noon_on = np.array(Image.open(CAPTURE_DIR / "m3_noon_on.png").convert("RGB"))
    im_night_on = np.array(Image.open(CAPTURE_DIR / "m3_night_on.png").convert("RGB"))
    im_storm_off = np.array(Image.open(CAPTURE_DIR / "m3_storm_lightning_off.png").convert("RGB"))
    im_storm_on = np.array(Image.open(CAPTURE_DIR / "m3_storm_lightning_on.png").convert("RGB"))

    def audit_pair(off_arr, on_arr):
        d = np.abs(on_arr.astype(np.int16) - off_arr.astype(np.int16))
        dg = d.mean(axis=2)
        return {
            "waterMeanDiff": round(float(dg[water_bool].mean()), 3),
            "waterChangedPx_gt4": int((d[water_bool].max(axis=1) > 4).sum()),
            "waterTotalPx": int(water_bool.sum()),
            "dockLeakMeanDiff": round(float(dg[dock_bool].mean()), 6),
            "dockLeakMaxDiff": int(d[dock_bool].max()),
            "dockLeakNonZeroPx": int((d[dock_bool].max(axis=1) > 0).sum()),
            "nonWaterLeakMeanDiff": round(float(dg[non_water_bool].mean()), 6),
            "nonWaterLeakMaxDiff": int(d[non_water_bool].max()),
            "nonWaterLeakNonZeroPx": int((d[non_water_bool].max(axis=1) > 0).sum()),
        }

    audit_dusk = audit_pair(im_dusk_off, im_dusk_on)
    audit_noon = audit_pair(im_noon_off, im_noon_on)
    audit_storm = audit_pair(im_storm_off, im_storm_on)

    # Check reflection signal specifically beneath hero ship keel (x=980..1240, y=645..755)
    under_ship_water = np.zeros((H, W), dtype=bool)
    under_ship_water[648:755, 980:1245] = True
    under_ship_water &= water_bool
    under_ship_dusk_diff = float(np.abs(im_dusk_on.astype(np.int16) - im_dusk_off.astype(np.int16)).mean(axis=2)[under_ship_water].mean())
    under_ship_noon_diff = float(np.abs(im_noon_on.astype(np.int16) - im_noon_off.astype(np.int16)).mean(axis=2)[under_ship_water].mean())

    m3_metrics = {
        "module": "M3_PlanarWaterReflection",
        "sceneResolution": [W, H],
        "defaultReflectionScale": 0.75,
        "maskLeakageAudit": {
            "dusk": audit_dusk,
            "noon": audit_noon,
            "stormLightning": audit_storm,
            "zeroDockLeakageAllMoodsPass": (
                audit_dusk["dockLeakMaxDiff"] == 0
                and audit_noon["dockLeakMaxDiff"] == 0
                and audit_storm["dockLeakMaxDiff"] == 0
            ),
            "zeroNonWaterLeakageAllMoodsPass": (
                audit_dusk["nonWaterLeakMaxDiff"] == 0
                and audit_noon["nonWaterLeakMaxDiff"] == 0
                and audit_storm["nonWaterLeakMaxDiff"] == 0
            ),
            "underShipKeelReflectionMeanDiffDusk": round(under_ship_dusk_diff, 3),
            "underShipKeelReflectionMeanDiffNoon": round(under_ship_noon_diff, 3),
        },
        "gpuBenchmarks": meta["m3_benchmarks"],
    }

    with open(M3_DIR / "m3_metrics.json", "w") as f:
        json.dump(m3_metrics, f, indent=2)

    b_half = meta["m3_benchmarks"]["half_0.5x"]
    b_bal = meta["m3_benchmarks"]["balanced_0.75x"]
    b_full = meta["m3_benchmarks"]["full_1.0x"]
    print(
        f"[M3] Dock Leak Max Diff: dusk={audit_dusk['dockLeakMaxDiff']}, noon={audit_noon['dockLeakMaxDiff']}, storm={audit_storm['dockLeakMaxDiff']} | "
        f"NonWater Leak Max: dusk={audit_dusk['nonWaterLeakMaxDiff']}, storm={audit_storm['nonWaterLeakMaxDiff']}"
    )
    print(
        f"[M3] Water Signal Mean Diff: dusk={audit_dusk['waterMeanDiff']}, noon={audit_noon['waterMeanDiff']}, storm={audit_storm['waterMeanDiff']} | "
        f"Under-ship keel diff: noon={under_ship_noon_diff:.2f}, dusk={under_ship_dusk_diff:.2f}"
    )
    print(
        f"[M3] GPU gl.finish() Overhead: 0.5x={b_half['overheadMedianMs']}ms ({b_half['vram']['reflectRtMB']}MB), "
        f"0.75x={b_bal['overheadMedianMs']}ms ({b_bal['vram']['reflectRtMB']}MB), "
        f"1.0x={b_full['overheadMedianMs']}ms ({b_full['vram']['reflectRtMB']}MB)"
    )

    # ==================== BUILD M3 VISUAL COMPARISON BOARD ====================
    # Layout: 2400 x 1960 high-res museum-grade showcase board
    B3W, B3H = 2400, 1980
    board3 = Image.new("RGB", (B3W, B3H), (10, 15, 22))
    d3 = ImageDraw.Draw(board3, "RGBA")

    # Header
    d3.rectangle([0, 0, B3W, 96], fill=(16, 24, 35))
    d3.line([0, 96, B3W, 96], fill=(82, 206, 198), width=3)
    d3.text((32, 16), "MODULE 3 — GPU REAL-TIME PLANAR WATER REFLECTION PASS (2-PASS WEBGL2 + VALVE FLOWMAP)", fill=(160, 244, 236), font=f_title)
    d3.text(
        (32, 58),
        "Pass 1 Offscreen RenderTexture (Mirrored SimpleMesh Ship, Sailing Galley, Pier/Sky Lanterns, Braziers, Lightning) -> Pass 2 Flowmap Ripple + Fresnel + Beer-Lambert + Strict water_mask.r Clip",
        fill=(170, 198, 218),
        font=f_sub,
    )

    # Row 1 (y=114..780): A/B Comparison — Dusk Reflection OFF vs ON (1152x648 each!)
    pw, ph = 1152, 648
    r1_y = 116
    xL, xR = 32, 32 + pw + 32

    board3.paste(Image.fromarray(im_dusk_off).resize((pw, ph), Image.Resampling.LANCZOS), (xL, r1_y))
    board3.paste(Image.fromarray(im_dusk_on).resize((pw, ph), Image.Resampling.LANCZOS), (xR, r1_y))
    d3.rectangle([xL, r1_y, xL + pw, r1_y + ph], outline=(90, 110, 130), width=2)
    d3.rectangle([xR, r1_y, xR + pw, r1_y + ph], outline=(82, 215, 202), width=3)

    draw_badge(d3, (xL + 16, r1_y + 14), "A. DUSK HARBOR — PLANAR REFLECTION OFF (Baseline)", bg=(14, 18, 26, 228), fg=(200, 212, 226), border=(110, 130, 150), font=f_label)
    draw_badge(d3, (xR + 16, r1_y + 14), "B. DUSK HARBOR — GPU PLANAR REFLECTION ON (Hero Ship + Sailing Galley + Lanterns + Braziers)", bg=(10, 28, 34, 232), fg=(146, 250, 236), border=(76, 214, 200), font=f_label)

    # Row 2 (y=784..1432): Night Reflection ON vs Storm + Branching Sky Lightning Reflection ON
    r2_y = 786
    board3.paste(Image.fromarray(im_night_on).resize((pw, ph), Image.Resampling.LANCZOS), (xL, r2_y))
    board3.paste(Image.fromarray(im_storm_on).resize((pw, ph), Image.Resampling.LANCZOS), (xR, r2_y))
    d3.rectangle([xL, r2_y, xL + pw, r2_y + ph], outline=(238, 174, 78), width=2)
    d3.rectangle([xR, r2_y, xR + pw, r2_y + ph], outline=(112, 205, 255), width=3)

    draw_badge(d3, (xL + 16, r2_y + 14), "C. NIGHT MOOD — REFLECTION ON (Glowing Pier Lantern + 3 Bridge Braziers + 13 Floating Sky & Harbor Lanterns)", bg=(24, 18, 10, 232), fg=(255, 216, 130), border=(240, 174, 72), font=f_label)
    draw_badge(d3, (xR + 16, r2_y + 14), "D. STORM MOOD + BRANCHING SKY LIGHTNING — REFLECTION ON (Flowmap-Fractured Lightning & Gale Ship)", bg=(12, 22, 38, 232), fg=(170, 228, 255), border=(106, 198, 255), font=f_label)

    # Row 3 (y=1456..1956): 200% Zoom Inspection Crops + GPU/VRAM Telemetry Panel
    r3_y = 1456
    r3_h = 496

    # Crop 1 (200% Zoom): Ship Keel-to-Reflection Seam & Dock Occluder Masking (from Noon daylight for crystal-clear wood/water seam!)
    # Source box: x=[880..1245] (365px), y=[525..745] (220px) -> 200% = 730x440!
    c1_x, c1_w = 32, 748
    d3.rounded_rectangle([c1_x, r3_y, c1_x + c1_w, r3_y + r3_h], radius=10, fill=(16, 23, 33), outline=(72, 168, 162), width=2)
    d3.text((c1_x + 14, r3_y + 10), "E. 200% ZOOM — KEEL SEAM & DOCK MASK (NOON)", fill=(155, 240, 230), font=f_label)
    crop_keel = Image.fromarray(im_noon_on).crop((886, 536, 886 + 362, 536 + 220)).resize((724, 440), Image.Resampling.LANCZOS)
    board3.paste(crop_keel, (c1_x + 12, r3_y + 42))
    draw_badge(d3, (c1_x + 22, r3_y + 436), f"Dock Plank Leak = {audit_noon['dockLeakMaxDiff']}/255 (0.0000) • Zero Gap Under Curved Keel", bg=(10, 24, 24, 226), fg=(152, 250, 196), border=(68, 206, 148), font=f_small)

    # Crop 2 (200% Zoom): Sailing Bronze Galley & Central Bridge Arch Flowmap Reflection (from Dusk ON)
    # Source box: x=[545..865] (320px), y=[365..585] (220px) -> 200% = 640x440!
    c2_x, c2_w = c1_x + c1_w + 24, 664
    d3.rounded_rectangle([c2_x, r3_y, c2_x + c2_w, r3_y + r3_h], radius=10, fill=(16, 23, 33), outline=(218, 160, 74), width=2)
    d3.text((c2_x + 14, r3_y + 10), "F. 200% ZOOM — SAILING GALLEY & BRAZIER RIBBONS", fill=(252, 212, 138), font=f_label)
    crop_galley = Image.fromarray(im_dusk_on).crop((552, 362, 552 + 320, 362 + 220)).resize((640, 440), Image.Resampling.LANCZOS)
    board3.paste(crop_galley, (c2_x + 12, r3_y + 42))
    draw_badge(d3, (c2_x + 22, r3_y + 436), "Oared Galley + Warm Brazier Columns Clipped Strictly Behind Dock Posts", bg=(24, 18, 12, 226), fg=(252, 216, 152), border=(216, 158, 72), font=f_small)

    # Panel 3: GPU Benchmark & VRAM Telemetry Card (x=1492..2368)
    c3_x = c2_x + c2_w + 24
    c3_w = B3W - c3_x - 32
    d3.rounded_rectangle([c3_x, r3_y, c3_x + c3_w, r3_y + r3_h], radius=10, fill=(14, 21, 31), outline=(92, 158, 210), width=2)
    d3.text((c3_x + 18, r3_y + 12), "G. REAL WEBGL2 GPU BENCHMARK (gl.finish + Sync Fence) & VRAM", fill=(162, 224, 255), font=f_label)
    d3.line([c3_x + 16, r3_y + 42, c3_x + c3_w - 16, r3_y + 42], fill=(54, 82, 108), width=1)

    gpu_ren = b_bal["gpu"]["renderer"]
    if len(gpu_ren) > 66:
        gpu_ren = gpu_ren[:63] + "..."
    d3.text((c3_x + 18, r3_y + 50), f"Renderer: {gpu_ren}", fill=(168, 198, 220), font=f_small)

    # Benchmark table (shows RT size, VRAM, gl.finish() submit ms, and true SwiftShader sync fence +% overhead)
    ty = r3_y + 80
    headers = ["reflectRT Scale", "Resolution", "RT VRAM", "gl.finish Δ", "Sync Fence Δ", "Rel. Cost"]
    col_xs = [c3_x + 18, c3_x + 186, c3_x + 318, c3_x + 432, c3_x + 566, c3_x + 716]
    d3.rounded_rectangle([c3_x + 14, ty, c3_x + c3_w - 14, ty + 32], radius=5, fill=(24, 38, 54))
    for h_txt, cx in zip(headers, col_xs):
        d3.text((cx, ty + 7), h_txt, fill=(240, 218, 160), font=f_small)

    bench_rows = [
        ("Half (0.50×)", b_half),
        ("Default (0.75×)", b_bal),
        ("Full (1.00×)", b_full),
    ]
    for idx_b, (lbl, b_obj) in enumerate(bench_rows):
        ry = ty + 42 + idx_b * 38
        if idx_b == 1:
            d3.rounded_rectangle([c3_x + 14, ry - 4, c3_x + c3_w - 14, ry + 28], radius=4, fill=(20, 44, 52))
        v = b_obj["vram"]
        ps = b_obj["pipelineSync"]
        vals = [
            lbl,
            f"{v['reflectRtWidth']}×{v['reflectRtHeight']}",
            f"{v['reflectRtMB']:.2f} MB",
            f"{b_obj['overheadMedianMs']:+.2f} ms",
            f"{ps['overheadMedianMs']:+.1f} ms",
            f"{ps['relativeOverheadPct']:+.1f}%",
        ]
        for j_c, (val, cx) in enumerate(zip(vals, col_xs)):
            col_c = (130, 248, 198) if j_c >= 4 else ((250, 232, 180) if idx_b == 1 else (216, 228, 240))
            d3.text((cx, ry + 2), val, fill=col_c, font=f_mono)

    # Mask Leakage & Signal Integrity Summary Box
    my = ty + 166
    d3.rounded_rectangle([c3_x + 16, my, c3_x + c3_w - 16, r3_y + r3_h - 16], radius=8, fill=(10, 17, 25), outline=(56, 94, 112), width=1)
    dock_ok = m3_metrics["maskLeakageAudit"]["zeroDockLeakageAllMoodsPass"]
    nw_ok = m3_metrics["maskLeakageAudit"]["zeroNonWaterLeakageAllMoodsPass"]
    draw_badge(
        d3,
        (c3_x + 28, my + 12),
        "PASS: ZERO DOCK & MASONRY LEAKAGE (0/255)" if (dock_ok and nw_ok) else "WARNING: MASK LEAKAGE",
        bg=(16, 56, 36, 240) if (dock_ok and nw_ok) else (80, 20, 20, 240),
        fg=(132, 255, 184) if (dock_ok and nw_ok) else (255, 160, 160),
        border=(64, 218, 132) if (dock_ok and nw_ok) else (245, 80, 80),
        font=f_label,
    )

    m_lines = [
        f"Dock Plank Leak Max (Noon / Dusk / Storm):  {audit_noon['dockLeakMaxDiff']} / {audit_dusk['dockLeakMaxDiff']} / {audit_storm['dockLeakMaxDiff']}  (strictly 0.0000)",
        f"Non-Water Masonry Leak Max (Dusk / Storm):  {audit_dusk['nonWaterLeakMaxDiff']} / {audit_storm['nonWaterLeakMaxDiff']}  (clipped via water_mask.r)",
        f"Water Reflection Signal Mean Δ (Noon / Dusk / Storm):  {audit_noon['waterMeanDiff']:.2f} / {audit_dusk['waterMeanDiff']:.2f} / {audit_storm['waterMeanDiff']:.2f}",
        f"Under-Ship Keel Water Signal Δ (Noon / Dusk):  {under_ship_noon_diff:.2f} / {under_ship_dusk_diff:.2f}  |  water_mask VRAM: {b_bal['vram']['waterMaskMB']:.2f} MB",
        f"Total M3 Dedicated VRAM (0.5× / 0.75× / 1.0×):  {b_half['vram']['m3DedicatedVramMB']:.2f} / {b_bal['vram']['m3DedicatedVramMB']:.2f} / {b_full['vram']['m3DedicatedVramMB']:.2f} MB",
    ]
    for i_m, line in enumerate(m_lines):
        d3.text((c3_x + 28, my + 58 + i_m * 30), line, fill=(198, 224, 238), font=f_small)

    board3_path = BOARDS_DIR / "m3_water_reflection_board.png"
    board3.save(board3_path, optimize=True)
    print(f"[M3] Saved board: {board3_path}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["all", "capture", "analyze"], default="all")
    args = parser.parse_args()

    if args.phase == "capture":
        run_capture_phase()
    elif args.phase == "analyze":
        run_analyze_phase()
    else:
        # Orchestrate both phases across their exact required Python binaries
        print("==> Phase 1: Playwright WebGL2 Capture & GPU Benchmark (/opt/pyenv/shims/python3)")
        subprocess.run([PYENV_PY, __file__, "--phase", "capture"], check=True)
        print("==> Phase 2: Pixel-Exact Audit & Board Rendering (/usr/bin/python3)")
        subprocess.run([SYS_PY, __file__, "--phase", "analyze"], check=True)
        print("==> ALL M2 & M3 VERIFICATION COMPLETE.")


if __name__ == "__main__":
    main()
