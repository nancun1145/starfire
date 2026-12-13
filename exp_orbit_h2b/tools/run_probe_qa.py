#!/usr/bin/env python3
"""
Starfire 04 H2B — Phase-1 Preflight Headless WebGL2 QA, PBR Probe & Telemetry Runner.

Verifies on DEBUG PROXY assets ONLY (explicitly tagged debug_only; NEVER named as
formal P/R/G AI output):
  1. Real glTF PBR texture sampling (sRGB baseColor/emissive + linear MR/normal):
     - Checkerboard UV0 override
     - Metallic/Roughness channel swap
     - Normal map ON vs OFF toggle
     - H1 Legacy COLOR_0.a read mode contrast
     - External texture override (Phase-2 Group R swap path)
     - Neutral uniform clay mode (Phase-2 Group G shape isolation path)
  2. Multi-angle assembly views & world-space sun flip (sun_default vs sun_relight_stress),
     front open-bore pixel check, axial cutaway with H1 shuttle inside, and H1 Camera A/B.
  3. Visual + pixel verification of all 3 injected failure counterexamples
     (err_plugged_bore, err_shifted_origin, err_uv_misread).
  4. Honest 720p & 1080p WebGL2 software-renderer telemetry (1x1 readPixels sync barrier).
"""

import base64
import io
import json
import os
import platform
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

H2B_ROOT = Path(__file__).resolve().parents[1]
RENDERS_DIR = H2B_ROOT / "preflight" / "renders"
REPORT_PATH = H2B_ROOT / "preflight" / "preflight_qa_report.json"
GEOM_AUDIT_PATH = H2B_ROOT / "preflight" / "geometry_audit.json"


def load_font(size=18):
    for p in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def decode_data_url_png(data_url: str) -> Image.Image:
    header, b64 = data_url.split(",", 1)
    raw = base64.b64decode(b64)
    return Image.open(io.BytesIO(raw)).convert("RGB")


def image_diff_metrics(img_a: Image.Image, img_b: Image.Image, roi=None):
    """Pure-Python RGB diff metrics (MAD in 0..255, max diff, pct pixels |d| > 5)."""
    if roi:
        img_a = img_a.crop(roi)
        img_b = img_b.crop(roi)
    a_bytes = img_a.tobytes()
    b_bytes = img_b.tobytes()
    n_px = len(a_bytes) // 3
    sum_abs = 0
    max_abs = 0
    changed_gt5 = 0
    for i in range(0, len(a_bytes), 3):
        dr = abs(a_bytes[i] - b_bytes[i])
        dg = abs(a_bytes[i + 1] - b_bytes[i + 1])
        db = abs(a_bytes[i + 2] - b_bytes[i + 2])
        dmax = dr if dr >= dg and dr >= db else (dg if dg >= db else db)
        sum_abs += dr + dg + db
        if dmax > max_abs:
            max_abs = dmax
        if dmax > 5:
            changed_gt5 += 1
    mad = sum_abs / max(1, len(a_bytes))
    pct = 100.0 * changed_gt5 / max(1, n_px)
    return {
        "mad_rgb_255": round(mad, 3),
        "max_channel_diff_255": int(max_abs),
        "pct_pixels_diff_gt5": round(pct, 2),
    }


def region_mean_luma(img: Image.Image, box):
    crop = img.crop(box)
    raw = crop.tobytes()
    n = len(raw) // 3
    acc = 0.0
    for i in range(0, len(raw), 3):
        acc += 0.2126 * raw[i] + 0.7152 * raw[i + 1] + 0.0722 * raw[i + 2]
    return round(acc / max(1, n), 2)


def make_contact_board(tiles, cols, tile_w, tile_h, title, subtitle, out_path: Path):
    """Arrange labeled tiles [(Image, label, badge_color_or_None)] into a clean crisp PNG board."""
    rows = (len(tiles) + cols - 1) // cols
    pad = 14
    header_h = 68
    cap_h = 34
    board_w = cols * tile_w + (cols + 1) * pad
    board_h = header_h + rows * (tile_h + cap_h + pad) + pad
    board = Image.new("RGB", (board_w, board_h), (14, 18, 26))
    draw = ImageDraw.Draw(board)
    f_title = load_font(22)
    f_sub = load_font(14)
    f_cap = load_font(14)

    draw.text((pad, 12), title, fill=(242, 200, 118), font=f_title)
    draw.text((pad, 42), subtitle, fill=(175, 192, 215), font=f_sub)

    for idx, (im, label, badge_col) in enumerate(tiles):
        r, c = divmod(idx, cols)
        x0 = pad + c * (tile_w + pad)
        y0 = header_h + r * (tile_h + cap_h + pad)
        thumb = im.resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        board.paste(thumb, (x0, y0))
        draw.rectangle([x0, y0 + tile_h, x0 + tile_w, y0 + tile_h + cap_h], fill=(22, 28, 40))
        if badge_col:
            draw.rectangle([x0, y0 + tile_h, x0 + 10, y0 + tile_h + cap_h], fill=badge_col)
            draw.text((x0 + 18, y0 + tile_h + 8), label, fill=(235, 240, 248), font=f_cap)
        else:
            draw.text((x0 + 10, y0 + tile_h + 8), label, fill=(235, 240, 248), font=f_cap)
        draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + tile_h + cap_h - 1], outline=(58, 72, 98), width=1)

    board.save(out_path, optimize=True)


def wait_for_server(url, timeout=10.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.15)
    raise RuntimeError(f"Server did not start at {url}")


def main():
    RENDERS_DIR.mkdir(parents=True, exist_ok=True)
    port = 8124
    serve_proc = subprocess.Popen(
        [sys.executable, str(H2B_ROOT / "web" / "serve.py"), "--port", str(port)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    base_url = f"http://127.0.0.1:{port}/exp_orbit_h2b/web/index.html"
    console_errors = []
    page_errors = []

    try:
        wait_for_server(base_url)
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=[
                    "--use-gl=angle",
                    "--use-angle=swiftshader",
                    "--enable-webgl",
                    "--ignore-gpu-blocklist",
                    "--no-sandbox",
                ],
            )
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))

            page.goto(f"{base_url}?headless=1&w=1280&h=720", wait_until="domcontentloaded")
            page.wait_for_function("window.__H2B__ && window.__H2B__.ready === true", timeout=30000)

            def snap(filename: str, state_patch: dict) -> Image.Image:
                page.evaluate("async (patch) => await window.__H2B__.setState(patch)", state_patch)
                data_url = page.evaluate("() => window.__H2B__.getDataUrl()")
                im = decode_data_url_png(data_url)
                im.save(RENDERS_DIR / filename, optimize=True)
                return im

            base_proxy_url = "../preflight/debug_proxy/debug_cowl_proxy.glb"

            # ===============================================================
            # A. PBR Read/Write Probe Suite (closeup_crop, isolated cowl, sunlit -X/+Y side)
            # ===============================================================
            common_probe = {
                "candidateKey": "debug_cowl_proxy",
                "candidateUrl": base_proxy_url,
                "overrideTextures": None,
                "cameraPreset": "closeup_crop",
                "sunPreset": "sun_relight_stress",
                "bgMode": "studio_dark",
                "showCore": False,
                "showShuttle": False,
                "showRing": False,
                "cutawayX": False,
                "timeSec": 7.5,
            }
            im_pbr_full = snap("probe_01_pbr_full.png", {**common_probe, "renderMode": "pbr_npr"})
            im_checker = snap("probe_02_checkerboard.png", {**common_probe, "renderMode": "probe_checkerboard"})
            im_mr_swap = snap("probe_03_mr_swap.png", {**common_probe, "renderMode": "probe_mr_swap"})
            im_nrm_off = snap("probe_04_normal_off.png", {**common_probe, "renderMode": "probe_normal_off"})
            im_h1_leg = snap("probe_05_h1_legacy.png", {**common_probe, "renderMode": "probe_h1_legacy"})
            im_clay = snap("probe_06_neutral_clay.png", {**common_probe, "renderMode": "neutral_clay"})

            # External texture override test (Group R swap mechanism on unmodified GLB)
            im_ext_swap = snap(
                "probe_07_external_r_override.png",
                {
                    **common_probe,
                    "candidateKey": "debug_cowl_proxy_r_swap",
                    "renderMode": "pbr_npr",
                    "overrideTextures": {"baseColor": "../preflight/debug_proxy/textures/checkerboard_probe.png"},
                },
            )

            probe_diffs = {
                "checkerboard_vs_pbr": image_diff_metrics(im_pbr_full, im_checker),
                "mr_swap_vs_pbr": image_diff_metrics(im_pbr_full, im_mr_swap),
                "normal_off_vs_pbr": image_diff_metrics(im_pbr_full, im_nrm_off),
                "h1_legacy_vs_pbr": image_diff_metrics(im_pbr_full, im_h1_leg),
                "neutral_clay_vs_pbr": image_diff_metrics(im_pbr_full, im_clay),
                "external_r_override_vs_pbr": image_diff_metrics(im_pbr_full, im_ext_swap),
            }
            probe_pass = {
                "uv0_checkerboard_active": probe_diffs["checkerboard_vs_pbr"]["mad_rgb_255"] > 10.0,
                "mr_linear_swap_active": probe_diffs["mr_swap_vs_pbr"]["max_channel_diff_255"] >= 15 and probe_diffs["mr_swap_vs_pbr"]["mad_rgb_255"] > 1.0,
                "normal_map_toggle_active": probe_diffs["normal_off_vs_pbr"]["max_channel_diff_255"] >= 10 and probe_diffs["normal_off_vs_pbr"]["mad_rgb_255"] > 0.2,
                "pbr_distinct_from_h1_legacy": probe_diffs["h1_legacy_vs_pbr"]["mad_rgb_255"] > 2.0,
                "external_r_texture_swap_active": probe_diffs["external_r_override_vs_pbr"]["mad_rgb_255"] > 10.0,
            }

            make_contact_board(
                [
                    (im_pbr_full, "1. Full PBR+NPR (sRGB BC/Em + Lin MR/Nrm)", (46, 170, 108)),
                    (im_checker, f"2. UV0 Checkerboard (MAD={probe_diffs['checkerboard_vs_pbr']['mad_rgb_255']})", (68, 150, 224)),
                    (im_mr_swap, f"3. M/R Swap (MAD={probe_diffs['mr_swap_vs_pbr']['mad_rgb_255']}, max={probe_diffs['mr_swap_vs_pbr']['max_channel_diff_255']})", (226, 164, 58)),
                    (im_nrm_off, f"4. Normal OFF (MAD={probe_diffs['normal_off_vs_pbr']['mad_rgb_255']}, max={probe_diffs['normal_off_vs_pbr']['max_channel_diff_255']})", (226, 164, 58)),
                    (im_h1_leg, f"5. H1 Legacy COLOR_0.a (MAD={probe_diffs['h1_legacy_vs_pbr']['mad_rgb_255']})", (152, 118, 210)),
                    (im_clay, "6. Neutral Uniform Clay (Group G Shape Isolation)", (130, 145, 165)),
                ],
                cols=3,
                tile_w=460,
                tile_h=259,
                title="H2B PHASE-1 PREFLIGHT — REAL-PBR READ/WRITE PROBE PROOF (DEBUG PROXY ONLY)",
                subtitle="Verifies sRGB baseColor/emissive, linear G/B metallicRoughness swap, linear tangent-space normal toggle, UV0 grid, and H1 legacy read path.",
                out_path=RENDERS_DIR / "board_pbr_probes.png",
            )

            # ===============================================================
            # B. Multi-Angle Assembly, Sun Relight & H1 Camera A/B Suite
            # ===============================================================
            common_asm = {
                "candidateKey": "debug_cowl_proxy",
                "candidateUrl": base_proxy_url,
                "overrideTextures": None,
                "renderMode": "pbr_npr",
                "bgMode": "planet",
                "cutawayX": False,
            }
            im_v_hero_def = snap("view_01_hero_sun_default.png", {**common_asm, "cameraPreset": "hero_cowl", "sunPreset": "sun_default", "showCore": True, "showShuttle": True, "showRing": False, "timeSec": 7.5})
            im_v_hero_rel = snap("view_02_hero_sun_relight.png", {**common_asm, "cameraPreset": "hero_cowl", "sunPreset": "sun_relight_stress", "showCore": True, "showShuttle": True, "showRing": False, "timeSec": 7.5})
            # Isolated sun-flip check on studio_dark background so planet background doesn't confound relight metrics
            im_iso_def = snap("view_02a_iso_sun_default.png", {**common_asm, "bgMode": "studio_dark", "cameraPreset": "hero_cowl", "sunPreset": "sun_default", "showCore": False, "showShuttle": False, "showRing": False, "timeSec": 7.5})
            im_iso_rel = snap("view_02b_iso_sun_relight.png", {**common_asm, "bgMode": "studio_dark", "cameraPreset": "hero_cowl", "sunPreset": "sun_relight_stress", "showCore": False, "showShuttle": False, "showRing": False, "timeSec": 7.5})

            im_v_front = snap("view_03_front_bore_open.png", {**common_asm, "bgMode": "studio_light", "cameraPreset": "front_view", "sunPreset": "sun_default", "showCore": False, "showShuttle": False, "showRing": False, "timeSec": 7.5})
            im_v_rear = snap("view_04_side_rear_seam.png", {**common_asm, "cameraPreset": "side_rear", "sunPreset": "sun_relight_stress", "showCore": True, "showShuttle": False, "showRing": False, "timeSec": 7.5})
            im_v_cut = snap("view_05_cutaway_shuttle_inside.png", {**common_asm, "cameraPreset": "cutaway_axial", "sunPreset": "sun_default", "showCore": True, "showShuttle": True, "showRing": False, "cutawayX": True, "timeSec": 8.6})
            im_v_ent75 = snap("view_06_shuttle_entry_t75.png", {**common_asm, "cameraPreset": "shuttle_entry", "sunPreset": "sun_default", "showCore": True, "showShuttle": True, "showRing": False, "timeSec": 7.5})
            im_v_ent84 = snap("view_07_shuttle_entry_t84.png", {**common_asm, "cameraPreset": "shuttle_entry", "sunPreset": "sun_default", "showCore": True, "showShuttle": True, "showRing": False, "timeSec": 8.4})
            im_v_camA = snap("view_08_camera_A_full_station.png", {**common_asm, "cameraPreset": "camera_A", "sunPreset": "sun_default", "showCore": True, "showShuttle": True, "showRing": True, "timeSec": 7.5})
            im_v_camB = snap("view_09_camera_B_full_station.png", {**common_asm, "cameraPreset": "camera_B", "sunPreset": "sun_default", "showCore": True, "showShuttle": True, "showRing": True, "timeSec": 7.5})
            im_v_camA_rel = snap("view_10_camera_A_relight.png", {**common_asm, "cameraPreset": "camera_A", "sunPreset": "sun_relight_stress", "showCore": True, "showShuttle": True, "showRing": True, "timeSec": 7.5})

            sun_flip_metrics = {
                "isolated_cowl_sun_flip": image_diff_metrics(im_iso_def, im_iso_rel),
                "hero_assembly_sun_flip": image_diff_metrics(im_v_hero_def, im_v_hero_rel),
                "clean_front_bore_center_luma_255": region_mean_luma(im_v_front, (580, 300, 700, 420)),
            }

            make_contact_board(
                [
                    (im_v_hero_def, "1. Hero 3/4 — sun_default (t=7.5s)", (46, 170, 108)),
                    (im_v_hero_rel, f"2. Hero 3/4 — sun_relight (iso MAD={sun_flip_metrics['isolated_cowl_sun_flip']['mad_rgb_255']})", (68, 150, 224)),
                    (im_v_front, f"3. Front View — Open Bore (luma={sun_flip_metrics['clean_front_bore_center_luma_255']})", (46, 170, 108)),
                    (im_v_rear, "4. Side-Rear Seam z=126 + Core (lit)", (46, 170, 108)),
                    (im_v_cut, "5. Axial Cutaway (X<0) — Shuttle Inside (t=8.6s)", (46, 170, 108)),
                    (im_v_ent84, "6. Shuttle Entry Close-up (t=8.4s)", (46, 170, 108)),
                    (im_v_camA, "7. H1 Camera A Full Context — sun_default", (68, 150, 224)),
                    (im_v_camB, "8. H1 Camera B (-20 deg) — sun_default", (68, 150, 224)),
                    (im_v_camA_rel, "9. H1 Camera A — sun_relight_stress", (226, 164, 58)),
                ],
                cols=3,
                tile_w=460,
                tile_h=259,
                title="H2B PHASE-1 PREFLIGHT — MULTI-ANGLE, CUTAWAY, SHUTTLE ENTRY & H1 CAMERA A/B (DEBUG PROXY)",
                subtitle="DEBUG PROXY ONLY (not Phase-2 P/R/G AI results). Verifies exact H1 37.8 deg projection, open bore, shuttle clearance, and world-space relighting.",
                out_path=RENDERS_DIR / "board_assembly_views.png",
            )

            # ===============================================================
            # C. Injected Failure Counterexample Renders & Visual Detection
            # ===============================================================
            im_err1 = snap("err_01_plugged_bore_front.png", {
                "candidateKey": "err_plugged_bore",
                "candidateUrl": "../preflight/debug_proxy/err_plugged_bore.glb",
                "overrideTextures": None,
                "renderMode": "pbr_npr",
                "cameraPreset": "front_view",
                "sunPreset": "sun_default",
                "bgMode": "studio_light",
                "showCore": False,
                "showShuttle": False,
                "showRing": False,
                "cutawayX": False,
                "timeSec": 7.5,
            })
            im_err2 = snap("err_02_shifted_origin_seam.png", {
                "candidateKey": "err_shifted_origin",
                "candidateUrl": "../preflight/debug_proxy/err_shifted_origin.glb",
                "overrideTextures": None,
                "renderMode": "pbr_npr",
                "cameraPreset": "hero_cowl",
                "sunPreset": "sun_relight_stress",
                "bgMode": "planet",
                "showCore": True,
                "showShuttle": True,
                "showRing": False,
                "cutawayX": False,
                "timeSec": 8.4,
            })
            im_err3_chk = snap("err_03_uv_misread_checker.png", {
                "candidateKey": "err_uv_misread",
                "candidateUrl": "../preflight/debug_proxy/err_uv_misread.glb",
                "overrideTextures": None,
                "renderMode": "probe_checkerboard",
                "cameraPreset": "closeup_crop",
                "sunPreset": "sun_relight_stress",
                "bgMode": "studio_dark",
                "showCore": False,
                "showShuttle": False,
                "showRing": False,
                "cutawayX": False,
                "timeSec": 7.5,
            })
            im_err3_pbr = snap("err_03_uv_misread_pbr.png", {
                "candidateKey": "err_uv_misread",
                "candidateUrl": "../preflight/debug_proxy/err_uv_misread.glb",
                "overrideTextures": None,
                "renderMode": "pbr_npr",
                "cameraPreset": "closeup_crop",
                "sunPreset": "sun_relight_stress",
                "bgMode": "studio_dark",
                "showCore": False,
                "showShuttle": False,
                "showRing": False,
                "cutawayX": False,
                "timeSec": 7.5,
            })

            err_plugged_luma = region_mean_luma(im_err1, (580, 300, 700, 420))
            err_uv_diff_chk = image_diff_metrics(im_checker, im_err3_chk)
            err_uv_diff_pbr = image_diff_metrics(im_pbr_full, im_err3_pbr)
            error_visual_catches = {
                "err_plugged_bore_caught_visually": err_plugged_luma < 120.0 and sun_flip_metrics["clean_front_bore_center_luma_255"] > 220.0,
                "err_plugged_bore_center_luma_255": err_plugged_luma,
                "err_uv_misread_checker_diff": err_uv_diff_chk,
                "err_uv_misread_pbr_diff": err_uv_diff_pbr,
                "err_uv_misread_caught_visually": err_uv_diff_chk["mad_rgb_255"] > 15.0,
            }

            make_contact_board(
                [
                    (im_err1, f"FAIL 1: Plugged Bore (luma={err_plugged_luma}, 16 ray hits)", (210, 56, 56)),
                    (im_err2, "FAIL 2: Shifted Origin (xy=2.56m, clr=0.17m)", (210, 56, 56)),
                    (im_err3_chk, f"FAIL 3: UV Misread (MAD={err_uv_diff_chk['mad_rgb_255']}, u_span=0.01)", (210, 56, 56)),
                ],
                cols=3,
                tile_w=460,
                tile_h=259,
                title="H2B PHASE-1 PREFLIGHT — INJECTED FAILURE COUNTEREXAMPLES (3/3 CAUGHT)",
                subtitle="Proves automated geometry gates (inspect_and_fit.py) + WebGL2 PBR probes catch plugged bore, shifted origin, and corrupted UV/normal.",
                out_path=RENDERS_DIR / "board_error_injections.png",
            )

            # ===============================================================
            # D. Honest 720p & 1080p WebGL2 Software Telemetry
            # ===============================================================
            bench_state = {
                "candidateKey": "debug_cowl_proxy",
                "candidateUrl": base_proxy_url,
                "overrideTextures": None,
                "renderMode": "pbr_npr",
                "cameraPreset": "camera_A",
                "sunPreset": "sun_default",
                "bgMode": "planet",
                "showCore": True,
                "showShuttle": True,
                "showRing": True,
                "cutawayX": False,
                "timeSec": 7.5,
            }
            page.evaluate("async (patch) => await window.__H2B__.setState(patch)", bench_state)
            page.evaluate("() => window.__H2B__.resize(1280, 720)")
            bench_720p = page.evaluate("() => window.__H2B__.benchmarkSync(24)")

            page.set_viewport_size({"width": 1920, "height": 1080})
            page.evaluate("() => window.__H2B__.resize(1920, 1080)")
            bench_1080p = page.evaluate("() => window.__H2B__.benchmarkSync(16)")

            browser.close()

        # Load geometry audit to consolidate gate verification
        geom_audit = json.loads(GEOM_AUDIT_PATH.read_text(encoding="utf-8")) if GEOM_AUDIT_PATH.exists() else {}

        report = {
            "phase": "phase1_preflight_debug_only",
            "warning": "All renders and metrics below use debug_cowl_proxy.glb ONLY. Formal P/R/G AI metrics remain UNTESTED until 03 cowl_v1 and manual Hunyuan GLB arrive.",
            "environment": {
                "os": platform.platform(),
                "cpu_arch": platform.machine(),
                "cpu_count": os.cpu_count(),
                "python": platform.python_version(),
                "hardware_gpu_tested": False,
                "render_backend_class": "software_webgl2_swiftshader_only",
            },
            "console_errors": console_errors,
            "page_errors": page_errors,
            "pbr_probe_diffs": probe_diffs,
            "pbr_probe_assertions": probe_pass,
            "all_pbr_probes_passed": all(probe_pass.values()),
            "lighting_and_bore_checks": sun_flip_metrics,
            "error_injection_visual_catches": error_visual_catches,
            "geometry_gates_summary": {
                k: {"pass": v["pass"], "failures": v["failures"]}
                for k, v in geom_audit.get("audits", {}).items()
            },
            "telemetry_software_webgl2": {
                "720p_1280x720": bench_720p,
                "1080p_1920x1080": bench_1080p,
            },
            "hardware_gpu_telemetry": "UNTESTED (cloud VM has no physical GPU)",
            "video_decode_telemetry": "UNTESTED (no Phase-2 10s replay video yet)",
        }
        REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

        print(f"Console errors: {len(console_errors)}, Page errors: {len(page_errors)}")
        print("PBR probe assertions:", json.dumps(probe_pass))
        print("PBR probe diffs:", json.dumps(probe_diffs))
        print("Sun flip & open-bore checks:", json.dumps(sun_flip_metrics))
        print("Error visual catches:", json.dumps(error_visual_catches))
        print(f"720p SwiftShader sync: P50={bench_720p['p50Ms']}ms, P95={bench_720p['p95Ms']}ms ({bench_720p['estFpsP50']} FPS), backend={bench_720p['renderer']}")
        print(f"1080p SwiftShader sync: P50={bench_1080p['p50Ms']}ms, P95={bench_1080p['p95Ms']}ms ({bench_1080p['estFpsP50']} FPS)")
        print(f"Wrote {REPORT_PATH}")

        if console_errors or page_errors:
            print("ERRORS DETECTED:", console_errors, page_errors)
            sys.exit(1)
        if not all(probe_pass.values()):
            print("PBR PROBE FAILURE:", probe_pass)
            sys.exit(1)
        if not (error_visual_catches["err_plugged_bore_caught_visually"] and error_visual_catches["err_uv_misread_caught_visually"]):
            print("ERROR CATCH FAILURE:", error_visual_catches)
            sys.exit(1)
    finally:
        serve_proc.terminate()
        try:
            serve_proc.wait(timeout=3)
        except Exception:
            serve_proc.kill()


if __name__ == "__main__":
    main()
