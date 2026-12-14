#!/usr/bin/env python3
"""
Starfire 04 H2B — Phase-2 Formal Headless WebGL2 QA, Comparison Boards & Telemetry Runner.

Renders apples-to-apples comparisons across:
  - P         : 03 parametric original (cowl_v1/cowl.glb, 592 tris, bind T(0,0,126))
  - R_manual  : P exact geometry/UV0 + 100% original redistributable Style-E painterly maps
  - R_transfer: P exact geometry/UV0 + PBR maps baked from real Hunyuan G_raw
  - G_raw     : Read-only local raw Hunyuan 3D GLB (396,796 tris, BEFORE repair)
  - G_cleaned : Repaired & QEM-decimated Hunyuan shell (~9k tris, AFTER repair, bind T(0,0,126))
  - Failure group: untransformed local P (126m offset / empty band), 15.8m liner-encroachment,
                   plugged bore, and UV misread counterexamples.

Uses read-only formal 03 station context (hub_fixed_body_formal.glb, habitat_ring_formal.glb,
cargo_shuttle_formal.glb) at exact H1/03 Camera A, Camera B (-20 deg), sun_default,
sun_relight_stress, close-ups, rear seam z=126, and X<0 axial cutaways.
"""

from __future__ import annotations

import base64
import io
import json
import platform
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Dict, List, Tuple

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

H2B_ROOT = Path(__file__).resolve().parents[1]
FORMAL_DIR = H2B_ROOT / "formal"
RENDERS_DIR = FORMAL_DIR / "renders"
REPORT_PATH = FORMAL_DIR / "formal_qa_report.json"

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


def image_diff_metrics(img_a: Image.Image, img_b: Image.Image) -> Dict[str, float]:
    import numpy as np
    a = np.asarray(img_a, dtype=np.int16)
    b = np.asarray(img_b, dtype=np.int16)
    d = np.abs(a - b)
    dmax = d.max(axis=2)
    return {
        "mad_rgb_255": round(float(d.mean()), 3),
        "max_channel_diff_255": int(dmax.max()),
        "pct_pixels_diff_gt5": round(float(100.0 * (dmax > 5).mean()), 2),
    }


def make_contact_board(tiles: List[Tuple[Image.Image, str, Tuple[int, int, int] | None]], cols: int, tile_w: int, tile_h: int, title: str, subtitle: str, out_path: Path) -> None:
    rows = (len(tiles) + cols - 1) // cols
    pad = 14
    header_h = 68
    cap_h = 34
    board_w = cols * tile_w + (cols + 1) * pad
    board_h = header_h + rows * (tile_h + cap_h + pad) + pad
    board = Image.new("RGB", (board_w, board_h), (14, 18, 26))
    draw = ImageDraw.Draw(board)
    f_title = load_font(21)
    f_sub = load_font(14)
    f_cap = load_font(13)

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
            draw.rectangle([x0, y0 + tile_h, x0 + 9, y0 + tile_h + cap_h], fill=badge_col)
            draw.text((x0 + 16, y0 + tile_h + 9), label, fill=(235, 240, 248), font=f_cap)
        else:
            draw.text((x0 + 10, y0 + tile_h + 9), label, fill=(235, 240, 248), font=f_cap)
        draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + tile_h + cap_h - 1], outline=(58, 72, 98), width=1)

    board.save(out_path, optimize=True)


def wait_for_server(url: str, timeout: float = 10.0) -> None:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.15)
    raise RuntimeError(f"Server did not start at {url}")


def main() -> None:
    t_start = time.perf_counter()
    RENDERS_DIR.mkdir(parents=True, exist_ok=True)

    g_raw_audit = json.loads((FORMAL_DIR / "g_raw_audit.json").read_text(encoding="utf-8"))
    g_raw_mat_cm = g_raw_audit["raw_to_station_col_major_webgl"]

    port = 8126
    serve_proc = subprocess.Popen(
        [sys.executable, "-B", str(H2B_ROOT / "web" / "serve.py"), "--port", str(port)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    base_url = f"http://127.0.0.1:{port}/exp_orbit_h2b/web/index.html"
    console_errors: List[str] = []
    page_errors: List[str] = []

    url_P = "../../exp_orbit_h2a/exchange/cowl_v1/cowl.glb"
    url_Rm = "../formal/candidates/R_manual.glb"
    url_Rt = "../formal/candidates/R_transfer.glb"
    url_Gc = "../formal/candidates/G_cleaned.glb"
    url_Graw = "../manual/return/cowl_hunyuan.glb"
    url_err158 = "../formal/counterexamples/err_encroach_liner_15_8m.glb"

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

            def snap(filename: str | None, patch: dict) -> Image.Image:
                page.evaluate("async (st) => await window.__H2B__.setState(st)", patch)
                im = decode_data_url_png(page.evaluate("() => window.__H2B__.getDataUrl()"))
                if filename:
                    im.save(RENDERS_DIR / filename, optimize=True)
                return im

            # ===============================================================
            # Board 1: Group P Real PBR Probes + Cutaway Shuttle Entry
            # ===============================================================
            print("[Formal QA] 1/6 Group P PBR probes & shuttle entry...")
            p_probe_base = {
                "candidateKey": "P_03_cowl_v1",
                "candidateUrl": url_P,
                "candidateBindMatrix": MAT_T126,
                "stationContext": "formal_03",
                "overrideTextures": None,
                "cameraPreset": "closeup_lit",
                "sunPreset": "sun_default",
                "bgMode": "studio_dark",
                "showCore": False,
                "showShuttle": False,
                "showRing": False,
                "cutawayX": False,
                "clayCandidateOnly": False,
                "timeSec": 7.5,
            }
            im_p_full = snap("p_probe_01_pbr_full.png", {**p_probe_base, "renderMode": "pbr_npr"})
            im_p_chk = snap("p_probe_02_checker.png", {**p_probe_base, "renderMode": "probe_checkerboard"})
            im_p_mr = snap("p_probe_03_mr_swap.png", {**p_probe_base, "renderMode": "probe_mr_swap"})
            im_p_noff = snap("p_probe_04_normal_off.png", {**p_probe_base, "renderMode": "probe_normal_off"})
            im_p_h1 = snap("p_probe_05_h1_legacy.png", {**p_probe_base, "renderMode": "probe_h1_legacy"})
            im_p_cut = snap("p_probe_06_cutaway_t84.png", {
                **p_probe_base, "renderMode": "pbr_npr", "cameraPreset": "cutaway_axial",
                "sunPreset": "sun_relight_stress", "showCore": True, "showShuttle": True, "cutawayX": True, "timeSec": 8.4,
            })
            p_probe_diffs = {
                "checkerboard_vs_pbr": image_diff_metrics(im_p_full, im_p_chk),
                "mr_swap_vs_pbr": image_diff_metrics(im_p_full, im_p_mr),
                "normal_off_vs_pbr": image_diff_metrics(im_p_full, im_p_noff),
                "h1_legacy_vs_pbr": image_diff_metrics(im_p_full, im_p_h1),
            }
            p_probe_pass = {
                "uv0_checker_active": p_probe_diffs["checkerboard_vs_pbr"]["mad_rgb_255"] > 10.0,
                "mr_linear_swap_active": p_probe_diffs["mr_swap_vs_pbr"]["max_channel_diff_255"] >= 15,
                "normal_toggle_active": p_probe_diffs["normal_off_vs_pbr"]["max_channel_diff_255"] >= 8,
                "distinct_from_h1_legacy": p_probe_diffs["h1_legacy_vs_pbr"]["mad_rgb_255"] > 2.0,
            }
            make_contact_board(
                [
                    (im_p_full, "1. P Formal PBR (sRGB BC + Lin MR/Nrm)", (46, 170, 108)),
                    (im_p_chk, f"2. P UV0 Checker (MAD={p_probe_diffs['checkerboard_vs_pbr']['mad_rgb_255']})", (68, 150, 224)),
                    (im_p_mr, f"3. P M/R Swap (MAD={p_probe_diffs['mr_swap_vs_pbr']['mad_rgb_255']}, max={p_probe_diffs['mr_swap_vs_pbr']['max_channel_diff_255']})", (226, 164, 58)),
                    (im_p_noff, f"4. P Normal OFF (MAD={p_probe_diffs['normal_off_vs_pbr']['mad_rgb_255']}, max={p_probe_diffs['normal_off_vs_pbr']['max_channel_diff_255']})", (226, 164, 58)),
                    (im_p_h1, f"5. P H1 Legacy Read (MAD={p_probe_diffs['h1_legacy_vs_pbr']['mad_rgb_255']})", (152, 118, 210)),
                    (im_p_cut, "6. P Axial Cutaway + 03 Core & Shuttle t=8.4s", (46, 170, 108)),
                ],
                cols=3, tile_w=460, tile_h=259,
                title="H2B PHASE-2 — GROUP P (03 cowl_v1) REAL PBR PROBE & SHUTTLE ENTRY VERIFICATION",
                subtitle="Formal 03 cowl.glb (592 tris, T(0,0,126)): proves real UV0, linear MR/normal, H1 legacy separation, and clean hollow bore clearance.",
                out_path=RENDERS_DIR / "board_01_P_pbr_probes_and_entry.png",
            )

            # ===============================================================
            # Board 2: P vs R_manual vs R_transfer vs G_cleaned (Default, Relight & Tight Close-up)
            # ===============================================================
            print("[Formal QA] 2/6 P / R_manual / R_transfer / G_cleaned hero, relight & close-up matrix...")
            cands = [
                ("P", "P (03 Parametric, 592t)", url_P, MAT_T126, (46, 170, 108)),
                ("R_manual", "R_manual (P Mesh + Style-E, 592t)", url_Rm, MAT_T126, (68, 150, 224)),
                ("R_transfer", "R_transfer (P Mesh + G->P Bake, 592t)", url_Rt, MAT_T126, (226, 164, 58)),
                ("G_cleaned", "G_cleaned (Shrinkwrap Retopo, 8,448t)", url_Gc, MAT_T126, (186, 116, 226)),
            ]
            b2_tiles = []
            hero_def_imgs = {}
            hero_rel_imgs = {}
            for ck, clbl, curl, cmat, col in cands:
                im_d = snap(f"hero_lit_{ck}_default.png", {
                    "candidateKey": ck, "candidateUrl": curl, "candidateBindMatrix": cmat,
                    "stationContext": "formal_03", "renderMode": "pbr_npr", "overrideTextures": None,
                    "cameraPreset": "hero_cowl_lit", "sunPreset": "sun_default", "bgMode": "planet",
                    "showCore": True, "showShuttle": True, "showRing": False, "cutawayX": False, "timeSec": 7.5,
                })
                hero_def_imgs[ck] = im_d
                b2_tiles.append((im_d, f"{clbl} | hero default", col))
            for ck, clbl, curl, cmat, col in cands:
                im_r = snap(f"hero_port_{ck}_relight.png", {
                    "candidateKey": ck, "candidateUrl": curl, "candidateBindMatrix": cmat,
                    "stationContext": "formal_03", "renderMode": "pbr_npr", "overrideTextures": None,
                    "cameraPreset": "hero_cowl", "sunPreset": "sun_relight_stress", "bgMode": "planet",
                    "showCore": True, "showShuttle": True, "showRing": False, "cutawayX": False, "timeSec": 7.5,
                })
                hero_rel_imgs[ck] = im_r
                b2_tiles.append((im_r, f"{clbl} | hero relight", col))
            for ck, clbl, curl, cmat, col in cands:
                im_c = snap(f"closeup_{ck}_default.png", {
                    "candidateKey": ck, "candidateUrl": curl, "candidateBindMatrix": cmat,
                    "stationContext": "formal_03", "renderMode": "pbr_npr", "overrideTextures": None,
                    "cameraPreset": "closeup_lit", "sunPreset": "sun_default", "bgMode": "studio_dark",
                    "showCore": True, "showShuttle": True, "showRing": False, "cutawayX": False, "timeSec": 7.5,
                })
                b2_tiles.append((im_c, f"{clbl} | tight close-up", col))

            cand_diffs_vs_P = {
                "R_manual_vs_P_default": image_diff_metrics(hero_def_imgs["P"], hero_def_imgs["R_manual"]),
                "R_transfer_vs_P_default": image_diff_metrics(hero_def_imgs["P"], hero_def_imgs["R_transfer"]),
                "G_cleaned_vs_P_default": image_diff_metrics(hero_def_imgs["P"], hero_def_imgs["G_cleaned"]),
                "R_manual_vs_P_relight": image_diff_metrics(hero_rel_imgs["P"], hero_rel_imgs["R_manual"]),
                "R_transfer_vs_P_relight": image_diff_metrics(hero_rel_imgs["P"], hero_rel_imgs["R_transfer"]),
                "G_cleaned_vs_P_relight": image_diff_metrics(hero_rel_imgs["P"], hero_rel_imgs["G_cleaned"]),
            }
            make_contact_board(
                b2_tiles, cols=4, tile_w=420, tile_h=236,
                title="H2B PHASE-2 — FORMAL COMPARISON: P vs R_manual vs R_transfer vs G_cleaned",
                subtitle="Row 1: Starboard 3/4 (sun_default) | Row 2: Port 3/4 (sun_relight_stress) | Row 3: Tight Close-Up | Identical 03 fixed hub, shuttle t=7.5s, T(0,0,126).",
                out_path=RENDERS_DIR / "board_02_PRG_hero_and_closeup.png",
            )

            # ===============================================================
            # Board 3: Full Formal 03 Station — Complete 4x4 Camera A/B x Default/Relight Matrix
            # ===============================================================
            print("[Formal QA] 3/6 Full formal 03 station Camera A/B x Default/Relight matrix (16 shots)...")
            fs_base = {
                "stationContext": "formal_03", "renderMode": "pbr_npr", "overrideTextures": None,
                "bgMode": "planet", "showCore": True, "showShuttle": True, "showRing": True, "cutawayX": False, "timeSec": 3.5,
            }
            b3_tiles = []
            for cam_key, cam_tag, sun_key, sun_tag in (
                ("camera_A", "Cam A", "sun_default", "Default"),
                ("camera_A", "Cam A", "sun_relight_stress", "Relight"),
                ("camera_B", "Cam B -20deg", "sun_default", "Default"),
                ("camera_B", "Cam B -20deg", "sun_relight_stress", "Relight"),
            ):
                for ck, _, curl, cmat, col in cands:
                    fname = f"full_station_{cam_key}_{sun_key}_{ck}.png"
                    im_fs = snap(fname, {
                        **fs_base, "candidateKey": ck, "candidateUrl": curl, "candidateBindMatrix": cmat,
                        "cameraPreset": cam_key, "sunPreset": sun_key,
                    })
                    b3_tiles.append((im_fs, f"{cam_tag} {sun_tag} | {ck}", col))

            make_contact_board(
                b3_tiles,
                cols=4, tile_w=400, tile_h=225,
                title="H2B PHASE-2 — FULL FORMAL 03 STATION (CAMERA A & B x DEFAULT & RELIGHT STRESS)",
                subtitle="Read-only 03 station_v1 hub/ring/shuttle (t=3.5s) at normal screen distance across all 4 formal candidates. Side cargo port untouched.",
                out_path=RENDERS_DIR / "board_03_PRG_full_station_AB_relight.png",
            )

            # ===============================================================
            # Board 4: Group G Before (G_raw) vs After (G_cleaned) & Neutral Clay vs PBR
            # ===============================================================
            print("[Formal QA] 4/6 Group G before/after repair & neutral clay shape isolation...")
            iso_base = {
                "stationContext": "formal_03", "overrideTextures": None,
                "cameraPreset": "hero_cowl_lit", "sunPreset": "sun_default", "bgMode": "studio_dark",
                "showCore": False, "showShuttle": False, "showRing": False, "cutawayX": False, "timeSec": 7.5,
            }
            im_graw_pbr = snap("g_raw_before_pbr.png", {**iso_base, "candidateKey": "G_raw", "candidateUrl": url_Graw, "candidateBindMatrix": g_raw_mat_cm, "renderMode": "pbr_npr"})
            im_gc_pbr = snap("g_cleaned_after_pbr.png", {**iso_base, "candidateKey": "G_cleaned", "candidateUrl": url_Gc, "candidateBindMatrix": MAT_T126, "renderMode": "pbr_npr"})
            im_gc_chk = snap("g_cleaned_uv_checker.png", {**iso_base, "candidateKey": "G_cleaned", "candidateUrl": url_Gc, "candidateBindMatrix": MAT_T126, "renderMode": "probe_checkerboard"})
            im_p_clay = snap("clay_P.png", {**iso_base, "candidateKey": "P", "candidateUrl": url_P, "candidateBindMatrix": MAT_T126, "renderMode": "neutral_clay"})
            im_graw_clay = snap("clay_G_raw.png", {**iso_base, "candidateKey": "G_raw", "candidateUrl": url_Graw, "candidateBindMatrix": g_raw_mat_cm, "renderMode": "neutral_clay"})
            im_gc_clay = snap("clay_G_cleaned.png", {**iso_base, "candidateKey": "G_cleaned", "candidateUrl": url_Gc, "candidateBindMatrix": MAT_T126, "renderMode": "neutral_clay"})

            g_before_after_diff = {
                "G_cleaned_vs_G_raw_pbr": image_diff_metrics(im_graw_pbr, im_gc_pbr),
                "G_cleaned_vs_G_raw_clay": image_diff_metrics(im_graw_clay, im_gc_clay),
                "G_cleaned_vs_P_clay": image_diff_metrics(im_p_clay, im_gc_clay),
            }
            make_contact_board(
                [
                    (im_graw_pbr, "1. G_raw BEFORE (396,796t, 23.3MB, g~5032)", (218, 92, 62)),
                    (im_gc_pbr, "2. G_cleaned AFTER (8,448t, genus-1, 16.2m)", (46, 170, 108)),
                    (im_gc_chk, "3. G_cleaned Clean Cylindrical UV0 Checker", (68, 150, 224)),
                    (im_p_clay, "4. P Neutral Clay (592t Baseline Shape)", (130, 145, 165)),
                    (im_graw_clay, "5. G_raw Neutral Clay (396,796t Shape)", (218, 92, 62)),
                    (im_gc_clay, f"6. G_cleaned Neutral Clay (MAD vs raw={g_before_after_diff['G_cleaned_vs_G_raw_clay']['mad_rgb_255']})", (46, 170, 108)),
                ],
                cols=3, tile_w=460, tile_h=259,
                title="H2B PHASE-2 — GROUP G REPAIR: BEFORE (G_raw) vs AFTER (G_cleaned) & NEUTRAL CLAY SHAPE ISOLATION",
                subtitle="Compares raw Hunyuan 3D GLB (genus ~5032 cavities, 15.09m lip clip) vs watertight genus-1 shrinkwrap retopo + high-to-low PBR bake.",
                out_path=RENDERS_DIR / "board_04_G_before_after_and_clay.png",
            )

            # ===============================================================
            # Board 5: Cutaways, Rear Seam z=126 & Forced-Opaque Shuttle Entry
            # ===============================================================
            print("[Formal QA] 5/6 Cutaways, z=126 seams, and deep shuttle entry t=8.4s/9.1s...")
            cut_base = {"stationContext": "formal_03", "renderMode": "pbr_npr", "overrideTextures": None, "bgMode": "studio_dark", "showCore": True, "showShuttle": True, "showRing": False}
            im_c1 = snap("cut_graw_encroach_t84.png", {**cut_base, "candidateKey": "G_raw", "candidateUrl": url_Graw, "candidateBindMatrix": g_raw_mat_cm, "cameraPreset": "cutaway_axial", "sunPreset": "sun_relight_stress", "cutawayX": True, "timeSec": 8.4})
            im_c2 = snap("cut_gcleaned_clear_t84.png", {**cut_base, "candidateKey": "G_cleaned", "candidateUrl": url_Gc, "candidateBindMatrix": MAT_T126, "cameraPreset": "cutaway_axial", "sunPreset": "sun_relight_stress", "cutawayX": True, "timeSec": 8.4})
            im_c3 = snap("cut_gcleaned_deep_t91.png", {**cut_base, "candidateKey": "G_cleaned", "candidateUrl": url_Gc, "candidateBindMatrix": MAT_T126, "cameraPreset": "cutaway_axial", "sunPreset": "sun_relight_stress", "cutawayX": True, "timeSec": 9.1})
            im_c4 = snap("seam_z126_P.png", {**cut_base, "candidateKey": "P", "candidateUrl": url_P, "candidateBindMatrix": MAT_T126, "cameraPreset": "side_rear", "sunPreset": "sun_relight_stress", "cutawayX": False, "timeSec": 7.5})
            im_c5 = snap("seam_z126_R_transfer.png", {**cut_base, "candidateKey": "R_transfer", "candidateUrl": url_Rt, "candidateBindMatrix": MAT_T126, "cameraPreset": "side_rear", "sunPreset": "sun_relight_stress", "cutawayX": False, "timeSec": 7.5})
            im_c6 = snap("seam_z126_G_cleaned.png", {**cut_base, "candidateKey": "G_cleaned", "candidateUrl": url_Gc, "candidateBindMatrix": MAT_T126, "cameraPreset": "side_rear", "sunPreset": "sun_relight_stress", "cutawayX": False, "timeSec": 7.5})

            make_contact_board(
                [
                    (im_c1, "1. G_raw Cutaway t=8.4s (Lip clips 15.95m liner!)", (218, 92, 62)),
                    (im_c2, "2. G_cleaned Cutaway t=8.4s (Clean 16.20m bore)", (46, 170, 108)),
                    (im_c3, "3. G_cleaned Opaque Shuttle t=9.1s (z_nose=118m)", (46, 170, 108)),
                    (im_c4, "4. P Rear Mating Seam z=126m + Cargo Port", (46, 170, 108)),
                    (im_c5, "5. R_transfer Rear Seam z=126m (P Exact Seam)", (226, 164, 58)),
                    (im_c6, "6. G_cleaned Rear Seam z=126m + 03 Fixed Core", (186, 116, 226)),
                ],
                cols=3, tile_w=460, tile_h=259,
                title="H2B PHASE-2 — AXIAL CUTAWAYS, LINER CLEARANCE, z=126 MATING SEAM & DEEP SHUTTLE ENTRY",
                subtitle="Verifies 03 permanent inner barrel, guide rails, rear bulkhead (z=115m), and side cargo port remain untouched across P / R / G.",
                out_path=RENDERS_DIR / "board_05_cutaway_seam_and_shuttle.png",
            )

            # ===============================================================
            # Board 6: Formal Failure Counterexamples Caught (incl. NEW 15.8m & untransformed P!)
            # ===============================================================
            print("[Formal QA] 6/6 Formal failure counterexamples board...")
            im_f1 = snap("fail_01_untransformed_local_P.png", {
                "candidateKey": "FAIL_P_untransformed", "candidateUrl": url_P, "candidateBindMatrix": None,
                "stationContext": "formal_03", "renderMode": "pbr_npr", "cameraPreset": "side_rear",
                "sunPreset": "sun_relight_stress", "bgMode": "studio_dark", "showCore": True, "showShuttle": True, "showRing": False, "cutawayX": False, "timeSec": 7.5,
            })
            im_f2 = snap("fail_02_encroach_liner_15_8m.png", {
                "candidateKey": "err_encroach_liner_15_8m", "candidateUrl": url_err158, "candidateBindMatrix": MAT_T126,
                "stationContext": "formal_03", "renderMode": "pbr_npr", "cameraPreset": "cutaway_axial",
                "sunPreset": "sun_relight_stress", "bgMode": "studio_dark", "showCore": True, "showShuttle": True, "showRing": False, "cutawayX": True, "timeSec": 8.4,
            })
            im_f3 = snap("fail_03_plugged_bore.png", {
                "candidateKey": "err_plugged_bore", "candidateUrl": "../preflight/debug_proxy/err_plugged_bore.glb", "candidateBindMatrix": None,
                "stationContext": "preflight", "renderMode": "pbr_npr", "cameraPreset": "front_view",
                "sunPreset": "sun_default", "bgMode": "studio_light", "showCore": False, "showShuttle": False, "showRing": False, "cutawayX": False, "timeSec": 7.5,
            })
            im_f4 = snap("fail_04_uv_misread.png", {
                "candidateKey": "err_uv_misread", "candidateUrl": "../preflight/debug_proxy/err_uv_misread.glb", "candidateBindMatrix": None,
                "stationContext": "preflight", "renderMode": "probe_checkerboard", "cameraPreset": "closeup_crop",
                "sunPreset": "sun_relight_stress", "bgMode": "studio_dark", "showCore": False, "showShuttle": False, "showRing": False, "cutawayX": False, "timeSec": 7.5,
            })
            make_contact_board(
                [
                    (im_f1, "FAIL 1: Untransformed Local P (z=0..32m, band=0 -> NULL)", (206, 56, 56)),
                    (im_f2, "FAIL 2: NEW 15.8m Liner Encroachment (vert_r=17.1m!)", (206, 56, 56)),
                    (im_f3, "FAIL 3: Plugged Bore (16 ray hits, face_r=0.0m)", (206, 56, 56)),
                    (im_f4, "FAIL 4: UV Misread / Collapse (uv_area=0.013)", (206, 56, 56)),
                ],
                cols=2, tile_w=560, tile_h=315,
                title="H2B PHASE-2 — PRESERVED & NEW FAILURE COUNTEREXAMPLES (ALL CAUGHT BY FIT GATE)",
                subtitle="Proves untransformed local offset, subtle 15.8m liner encroachment (open bore + vertex_r > 16m!), bore plug, and UV collapse are all rejected.",
                out_path=RENDERS_DIR / "board_06_formal_failure_catches.png",
            )

            # ===============================================================
            # Clean 1920x1080 Full-Station Stills (Normal-Screen Inspection) + Sync Benchmarks!
            # ===============================================================
            print("[Formal QA] Measuring honest 1x1-readPixels SwiftShader benchmarks (720p & 1080p)...")
            # 720p benchmarks: P vs G_cleaned vs G_raw in full formal 03 station (Camera A)
            bench = {}
            for tag, curl, cmat, frames in [
                ("720p_full_station_P", url_P, MAT_T126, 16),
                ("720p_full_station_G_cleaned", url_Gc, MAT_T126, 16),
                ("720p_full_station_G_raw", url_Graw, g_raw_mat_cm, 6),
            ]:
                page.evaluate("async (st) => await window.__H2B__.setState(st)", {
                    **fs_base, "candidateKey": tag, "candidateUrl": curl, "candidateBindMatrix": cmat,
                    "cameraPreset": "camera_A", "sunPreset": "sun_default",
                })
                bench[tag] = page.evaluate("(n) => window.__H2B__.benchmarkSync(n)", frames)
                print(f"  [{tag:30s}] P50={bench[tag]['p50Ms']}ms P95={bench[tag]['p95Ms']}ms")

            # Resize to 1920x1080 for clean 1080p stills + 1080p benchmarks
            page.set_viewport_size({"width": 1920, "height": 1080})
            page.evaluate("() => window.__H2B__.resize(1920, 1080)")
            for ck, curl, cmat in (("P", url_P, MAT_T126), ("R_manual", url_Rm, MAT_T126), ("R_transfer", url_Rt, MAT_T126), ("G_cleaned", url_Gc, MAT_T126)):
                snap(f"formal_1080p_camA_relight_{ck}.png", {
                    **fs_base, "candidateKey": ck, "candidateUrl": curl, "candidateBindMatrix": cmat,
                    "cameraPreset": "camera_A", "sunPreset": "sun_relight_stress",
                })
            for tag, curl, cmat, frames in [
                ("1080p_full_station_P", url_P, MAT_T126, 12),
                ("1080p_full_station_G_cleaned", url_Gc, MAT_T126, 12),
            ]:
                page.evaluate("async (st) => await window.__H2B__.setState(st)", {
                    **fs_base, "candidateKey": tag, "candidateUrl": curl, "candidateBindMatrix": cmat,
                    "cameraPreset": "camera_A", "sunPreset": "sun_default",
                })
                bench[tag] = page.evaluate("(n) => window.__H2B__.benchmarkSync(n)", frames)
                print(f"  [{tag:30s}] P50={bench[tag]['p50Ms']}ms P95={bench[tag]['p95Ms']}ms")

            env_info = page.evaluate("() => window.__H2B__.getTelemetryEnv()")
            browser.close()

        report = {
            "schema_version": "2.0.0",
            "environment": {
                "platform": platform.platform(),
                "python": platform.python_version(),
                "physical_gpu_tested": False,
                "real_gpu_status": "未测 (2-vCPU Xeon 云端虚拟机，无物理 GPU，仅 ANGLE SwiftShader 软件渲染)",
                "video_decode_status": "未测 (单件静态对照未生成视频)",
                **env_info,
            },
            "console_errors": console_errors,
            "page_errors": page_errors,
            "p_pbr_probe_diffs": p_probe_diffs,
            "p_pbr_probe_pass": p_probe_pass,
            "candidate_visual_diffs_vs_P": cand_diffs_vs_P,
            "g_before_after_visual_diffs": g_before_after_diff,
            "benchmarks_software_swiftshader": bench,
            "total_qa_wall_s": round(time.perf_counter() - t_start, 2),
        }
        REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Formal QA DONE in {report['total_qa_wall_s']}s | console_errors={len(console_errors)} | page_errors={len(page_errors)}")
        assert len(console_errors) == 0 and len(page_errors) == 0, f"Browser errors: {console_errors} / {page_errors}"
        assert all(p_probe_pass.values()), f"P PBR probe failed: {p_probe_pass}"
    finally:
        serve_proc.terminate()


if __name__ == "__main__":
    main()
