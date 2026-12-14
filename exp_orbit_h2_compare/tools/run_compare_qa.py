#!/usr/bin/env python3
"""
Starfire 06 H2 Compare — Comprehensive Headless WebGL2 Comparison & Stress QA Suite.

Supports `--stage stageA | stageB | all` so full 720p+1080p QA runs cleanly well under
command timeouts and merges into deliverables/compare_qa_report.json:
  - stageA: Live H1 baseline + H1 Cam B 0-px defect, PBR & replacement probes,
            720p & 1080p cowl visibility/occlusion masks, F1/F1+F3 ablation,
            and P vs R_manual vs R_transfer* vs G_cleaned* (clay + PBR+F3).
  - stageB: Full 8-state matrix on P & R_manual (720p & 1080p), 8 required timestamps +
            t=10->0 wrap, separated layers (fixed/ring/shuttle/planet), H2 Cam B relight fix,
            6.5-9.1s shuttle docking (Fade ON & OFF), ochre band tracking, 3 deliberate
            failure counterexamples, reverse-order switch, restore 0-drift, and zero-leak dispose().
"""

import argparse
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

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

COMPARE_ROOT = Path(__file__).resolve().parents[1]
RENDERS_DIR = COMPARE_ROOT / "deliverables" / "renders"
MASKS_DIR = COMPARE_ROOT / "deliverables" / "masks"
REPORT_PATH = COMPARE_ROOT / "deliverables" / "compare_qa_report.json"


def decode_data_url(data_url: str) -> Image.Image:
    _, b64 = data_url.split(",", 1)
    return Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")


def diff_images(img_a: Image.Image, img_b: Image.Image, mask_img: Image.Image = None):
    """C-speed Pillow RGB diff metrics (full-frame or strictly inside magenta mask pixels)."""
    if mask_img is None:
        d = ImageChops.difference(img_a, img_b)
        r, g, b = d.split()
        dmax_img = ImageChops.lighter(ImageChops.lighter(r, g), b)
        hr, hg, hb = r.histogram(), g.histogram(), b.histogram()
        hm = dmax_img.histogram()
        w, h = img_a.size
        n = w * h
        sum_abs = sum(i * (hr[i] + hg[i] + hb[i]) for i in range(256))
        max_abs = 0
        for i in range(255, -1, -1):
            if hm[i] > 0:
                max_abs = i
                break
        gt5 = sum(hm[6:])
        gt12 = sum(hm[13:])
        # Signed luma flip counts (C-speed subtract_modulo-free via ImageChops.subtract)
        la = img_a.convert("L")
        lb = img_b.convert("L")
        pos_h = ImageChops.subtract(lb, la).histogram()
        neg_h = ImageChops.subtract(la, lb).histogram()
        pos12 = sum(pos_h[13:])
        neg12 = sum(neg_h[13:])
        return {
            "pixels_evaluated": n,
            "mad_rgb_255": round(sum_abs / (3.0 * max(1, n)), 3),
            "max_diff": int(max_abs),
            "px_gt5": int(gt5),
            "pct_gt5": round(100.0 * gt5 / max(1, n), 3),
            "px_gt12": int(gt12),
            "pos_luma_gt12": int(pos12),
            "neg_luma_gt12": int(neg12),
        }

    # Masked ROI diff: crop to mask bounding box first (tiny ~150x150 ROI -> <2 ms!)
    mr, mg, mb = mask_img.split()
    # Magenta pixels have R>200, G<50, B>200
    bin_mask = Image.eval(ImageChops.subtract(ImageChops.darker(mr, mb), mg), lambda v: 255 if v > 150 else 0)
    bbox = bin_mask.getbbox()
    if not bbox:
        return {"pixels_evaluated": 0, "mad_rgb_255": 0.0, "max_diff": 0, "px_gt5": 0, "pct_gt5": 0.0, "px_gt12": 0, "pos_luma_gt12": 0, "neg_luma_gt12": 0}
    ca = img_a.crop(bbox).tobytes()
    cb = img_b.crop(bbox).tobytes()
    cm = bin_mask.crop(bbox).tobytes()
    n = sum_abs = max_abs = gt5 = gt12 = pos12 = neg12 = 0
    for px_i, mv in enumerate(cm):
        if mv == 0:
            continue
        i = px_i * 3
        n += 1
        ar = abs(ca[i] - cb[i])
        ag = abs(ca[i + 1] - cb[i + 1])
        ab_ = abs(ca[i + 2] - cb[i + 2])
        dmax = ar if ar >= ag and ar >= ab_ else (ag if ag >= ab_ else ab_)
        sum_abs += ar + ag + ab_
        if dmax > max_abs:
            max_abs = dmax
        if dmax > 5:
            gt5 += 1
        if dmax > 12:
            gt12 += 1
            ld = 0.2126 * (cb[i] - ca[i]) + 0.7152 * (cb[i + 1] - ca[i + 1]) + 0.0722 * (cb[i + 2] - ca[i + 2])
            if ld > 12.0:
                pos12 += 1
            elif ld < -12.0:
                neg12 += 1
    if n == 0:
        return {"pixels_evaluated": 0, "mad_rgb_255": 0.0, "max_diff": 0, "px_gt5": 0, "pct_gt5": 0.0, "px_gt12": 0, "pos_luma_gt12": 0, "neg_luma_gt12": 0}
    return {
        "pixels_evaluated": n,
        "mad_rgb_255": round(sum_abs / (3.0 * n), 3),
        "max_diff": int(max_abs),
        "px_gt5": int(gt5),
        "pct_gt5": round(100.0 * gt5 / n, 3),
        "px_gt12": int(gt12),
        "pos_luma_gt12": int(pos12),
        "neg_luma_gt12": int(neg12),
    }


def ochre_centroid(img: Image.Image):
    """Find warm ochre-gold pixel centroid on isolated ringOnly render (2x downscaled for instant speed)."""
    sm = img.resize((640, 360), Image.Resampling.NEAREST)
    w, h = sm.size
    raw = sm.tobytes()
    sx = sy = cnt = 0
    for y in range(h):
        ro = y * w * 3
        for x in range(w):
            i = ro + x * 3
            r, g, b = raw[i], raw[i + 1], raw[i + 2]
            if r > 120 and g > 75 and b < 95 and (r - b) > 55 and (g - b) > 25:
                sx += x
                sy += y
                cnt += 1
    if cnt == 0:
        return {"pixels_640x360": 0, "cx_720p": None, "cy_720p": None}
    return {"pixels_640x360": cnt, "cx_720p": round(2.0 * sx / cnt, 1), "cy_720p": round(2.0 * sy / cnt, 1)}


def wait_server(url, timeout=15.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.15)
    raise RuntimeError(f"Server failed to bind at {url}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=("stageA", "stageB", "all"), default="all")
    ap.add_argument("--port", type=int, default=8126)
    ap.add_argument("--h2a-dir", default="")
    ap.add_argument("--h2b-dir", default="")
    args = ap.parse_args()

    RENDERS_DIR.mkdir(parents=True, exist_ok=True)
    MASKS_DIR.mkdir(parents=True, exist_ok=True)

    report = json.loads(REPORT_PATH.read_text(encoding="utf-8")) if REPORT_PATH.exists() else {}
    report.setdefault("environment", {
        "os": platform.platform(),
        "cpu_arch": platform.machine(),
        "cpu_count": os.cpu_count(),
        "python": platform.python_version(),
        "hardware_gpu_tested": False,
    })

    cmd = [sys.executable, str(COMPARE_ROOT / "web" / "serve.py"), "--port", str(args.port)]
    if args.h2a_dir:
        cmd += ["--h2a-dir", args.h2a_dir]
    if args.h2b_dir:
        cmd += ["--h2b-dir", args.h2b_dir]
    srv = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    base_host = f"http://127.0.0.1:{args.port}"
    h1_url = f"{base_host}/exp_orbit_station_h1/index.html"
    h2_url = f"{base_host}/exp_orbit_h2_compare/web/index.html?headless=1&w=1280&h=720"

    t_wall0 = time.time()
    h1_errors = []
    h2_errors = []

    try:
        wait_server(f"{base_host}/exp_orbit_h2_compare/web/index.html")
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist", "--no-sandbox"],
            )

            # ===============================================================
            # STAGE A: H1 Live + Probes + Masks + Ablation + P/R/G Compare
            # ===============================================================
            if args.stage in ("stageA", "all"):
                print("[Stage A / Part 1] Capturing live H1 baseline & Cam B relight defect...", flush=True)
                p_h1 = browser.new_page(viewport={"width": 1280, "height": 720})
                p_h1.on("console", lambda m: h1_errors.append(m.text) if m.type == "error" else None)
                p_h1.on("pageerror", lambda e: h1_errors.append(str(e)))
                p_h1.goto(h1_url, wait_until="domcontentloaded")
                p_h1.wait_for_function("window.__h1Lab && window.__h1Lab.isReady()", timeout=45000)

                def snap_h1(fname, patch, t_sec, w=1280, h=720):
                    full = {
                        "stageMode": "station", "habitat": "land", "viewMode": "camA", "relightMode": "default",
                        "cargoMode": "empty", "counterexample": "none", "debugLayer": "composite",
                        "playing": False, "hudHidden": True, "width": w, "height": h, **patch,
                    }
                    p_h1.evaluate("({patch, t}) => { window.__h1Lab.setState(patch); window.__h1Lab.renderAtTime(t); }", {"patch": full, "t": t_sec})
                    im = decode_data_url(p_h1.evaluate("() => document.getElementById('h1-canvas').toDataURL('image/png')"))
                    if fname:
                        im.save(RENDERS_DIR / fname, optimize=True)
                    return im

                snap_h1("h1_camA_default_t0_720p.png", {}, 0.0)
                snap_h1("h1_camA_default_t35_720p.png", {}, 3.5)
                snap_h1("h1_camA_default_t78_720p.png", {}, 7.8)
                snap_h1("h1_camB_default_t35_720p.png", {"viewMode": "camB_fixed"}, 3.5)
                snap_h1("h1_camA_relight_t35_720p.png", {"relightMode": "relight_fixed"}, 3.5)
                snap_h1("h1_camB_relight_t35_720p.png", {"viewMode": "camB_fixed", "relightMode": "relight_fixed"}, 3.5)

                im_h1_pA_def = snap_h1(None, {"viewMode": "camA", "relightMode": "default", "debugLayer": "plates_only"}, 3.5)
                im_h1_pA_rel = snap_h1(None, {"viewMode": "camA", "relightMode": "relight_fixed", "debugLayer": "plates_only"}, 3.5)
                im_h1_pB_def = snap_h1("h1_defect_camB_plates_default.png", {"viewMode": "camB_fixed", "relightMode": "default", "debugLayer": "plates_only"}, 3.5)
                im_h1_pB_rel = snap_h1("h1_defect_camB_plates_relight.png", {"viewMode": "camB_fixed", "relightMode": "relight_fixed", "debugLayer": "plates_only"}, 3.5)

                p_h1.set_viewport_size({"width": 1920, "height": 1080})
                snap_h1("h1_camA_default_t0_1080p.png", {}, 0.0, w=1920, h=1080)
                h1_cleanup = p_h1.evaluate("() => window.__h1Lab.unmountAndVerifyCleanup()")
                p_h1.close()

                h1_camA_d = diff_images(im_h1_pA_def, im_h1_pA_rel)
                h1_camB_d = diff_images(im_h1_pB_def, im_h1_pB_rel)
                report["h1_live_checks"] = {
                    "console_errors": h1_errors,
                    "camA_plates_only_relight_t35_720p": h1_camA_d,
                    "camB_plates_only_relight_t35_720p": h1_camB_d,
                    "camB_zero_pixel_defect_confirmed": h1_camB_d["px_gt5"] == 0 and h1_camA_d["px_gt5"] > 10000,
                    "cleanup_ok": h1_cleanup.get("ok", False),
                }
                print(f"  H1 Cam A plates relight px_gt5={h1_camA_d['px_gt5']}, Cam B={h1_camB_d['px_gt5']}", flush=True)

            # Boot H2 Compare page (used by stageA and/or stageB)
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.on("console", lambda m: h2_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: h2_errors.append(str(e)))
            page.goto(h2_url, wait_until="domcontentloaded")
            page.wait_for_function("window.__h2Compare && window.__h2Compare.ready === true", timeout=60000)

            env_info = page.evaluate("() => window.__h2Compare.getTelemetryEnv()")
            avail = page.evaluate("() => window.__h2Compare.availability")
            init_ms = page.evaluate("() => window.__h2Compare.initTimingMs")
            report["environment"].update(env_info)
            report["environment"]["availability"] = avail
            report["environment"]["init_timing_ms"] = init_ms

            def reset_only():
                page.evaluate("() => window.__h2Compare.resetStateOnly()")

            def resize_h2(w, h):
                page.set_viewport_size({"width": w, "height": h})
                page.evaluate("({w, h}) => { window.__h2Compare.renderer.resize(w, h); }", {"w": w, "h": h})

            def snap_h2(fname, patch=None, save_dir=RENDERS_DIR, reset_first=False) -> Image.Image:
                if reset_first:
                    reset_only()
                du = page.evaluate("(p) => window.__h2Compare.captureState(p)", patch)
                im = decode_data_url(du)
                if fname:
                    im.save(save_dir / fname, optimize=True)
                return im

            if args.stage in ("stageA", "all"):
                # 2A. PBR & replacement proofs on P
                print("[Stage A / 2A] PBR & replacement proofs on P...", flush=True)
                pb = {"cowlCandidate": "P", "shaderMode": "f3", "inspectView": "cowl_hero", "sunPreset": "sun_relight_stress", "timeSec": 0.0}
                im_p_norm = snap_h2("probe_P_01_normal.png", {**pb, "diagMode": 0}, reset_first=True)
                im_p_chk = snap_h2("probe_P_02_checker.png", {**pb, "diagMode": 1})
                im_p_mr = snap_h2("probe_P_03_mr_swap.png", {**pb, "diagMode": 2})
                im_p_nrmoff = snap_h2("probe_P_04_normal_off.png", {**pb, "diagMode": 3})
                im_p_h1leg = snap_h2("probe_P_05_h1_legacy.png", {**pb, "diagMode": 0, "forceH1LegacyOnCowl": True})
                im_p_red = snap_h2("probe_P_06_solid_red.png", {**pb, "diagMode": 5, "forceH1LegacyOnCowl": False})
                im_p_hid = snap_h2("probe_P_07_cowl_hidden.png", {**pb, "diagMode": 0, "cowlCandidate": "hidden"})
                im_p_hmask = snap_h2("mask_P_cowl_hero.png", {**pb, "diagMode": 6, "cowlCandidate": "P"}, save_dir=MASKS_DIR)

                im_camA_P_norm = snap_h2("P_camA_default_t0_720p.png", {"cowlCandidate": "P", "timeSec": 0.0}, reset_first=True)
                im_camA_P_red = snap_h2("probe_camA_P_solid_red.png", {"cowlCandidate": "P", "diagMode": 5, "timeSec": 0.0})
                im_camA_P_hid = snap_h2("probe_camA_P_hidden.png", {"cowlCandidate": "hidden", "diagMode": 0, "timeSec": 0.0})
                im_camA_P_mask = snap_h2("mask_camA_P_t0_720p.png", {"cowlCandidate": "P", "diagMode": 6, "timeSec": 0.0}, save_dir=MASKS_DIR)

                pbr_diffs = {
                    "cowl_hero_checker_vs_normal": diff_images(im_p_norm, im_p_chk, im_p_hmask),
                    "cowl_hero_mr_swap_vs_normal": diff_images(im_p_norm, im_p_mr, im_p_hmask),
                    "cowl_hero_normal_off_vs_normal": diff_images(im_p_norm, im_p_nrmoff, im_p_hmask),
                    "cowl_hero_h1_legacy_vs_normal": diff_images(im_p_norm, im_p_h1leg, im_p_hmask),
                    "cowl_hero_solid_red_vs_normal": diff_images(im_p_norm, im_p_red, im_p_hmask),
                    "cowl_hero_hidden_vs_normal": diff_images(im_p_norm, im_p_hid, im_p_hmask),
                    "camA_solid_red_vs_normal": diff_images(im_camA_P_norm, im_camA_P_red, im_camA_P_mask),
                    "camA_hidden_vs_normal": diff_images(im_camA_P_norm, im_camA_P_hid, im_camA_P_mask),
                }
                pbr_assertions = {
                    "uv_checker_active": pbr_diffs["cowl_hero_checker_vs_normal"]["mad_rgb_255"] > 20.0,
                    "mr_swap_active": pbr_diffs["cowl_hero_mr_swap_vs_normal"]["mad_rgb_255"] > 3.0,
                    "normal_toggle_active": pbr_diffs["cowl_hero_normal_off_vs_normal"]["max_diff"] >= 10,
                    "h1_legacy_distinct": pbr_diffs["cowl_hero_h1_legacy_vs_normal"]["mad_rgb_255"] > 5.0,
                    "solid_red_replace_verified_camA": pbr_diffs["camA_solid_red_vs_normal"]["mad_rgb_255"] > 30.0,
                    "part_hide_verified_camA": pbr_diffs["camA_hidden_vs_normal"]["mad_rgb_255"] > 8.0,
                }
                report["pbr_and_replacement_probes"] = {"diffs": pbr_diffs, "assertions": pbr_assertions, "all_pass": all(pbr_assertions.values())}
                print(f"  PBR probes all_pass={all(pbr_assertions.values())}", flush=True)

                # 2B. Visibility area & occlusion masks at 720p & 1080p
                print("[Stage A / 2B] Visibility area & occlusion masks (720p & 1080p)...", flush=True)
                vis_results = {}
                for res_label, rw, rh in (("720p", 1280, 720), ("1080p", 1920, 1080)):
                    resize_h2(rw, rh)
                    vis_results[res_label] = {}
                    for cam_id in ("camera_A", "camera_B"):
                        reset_only()
                        page.evaluate("(p) => window.__h2Compare.setState(p)", {"cameraId": cam_id, "cowlCandidate": "P", "diagMode": 6, "layerFilter": "cowlOnly", "timeSec": 0.0})
                        unocc = page.evaluate("() => window.__h2Compare.countMagentaPixels()")
                        n_steps = 30 if cam_id == "camera_A" else 10
                        dt = 10.0 / n_steps
                        timeline = []
                        worst_occ_pct = -1.0
                        worst_t = 0.0
                        cur_run = max_run = 0
                        for si in range(n_steps + 1):
                            ts = round(si * dt, 3)
                            page.evaluate("(p) => window.__h2Compare.setState(p)", {"cameraId": cam_id, "cowlCandidate": "P", "diagMode": 6, "layerFilter": "all", "timeSec": ts})
                            m = page.evaluate("() => window.__h2Compare.countMagentaPixels()")
                            occ_pct = round(100.0 * max(0, unocc["pixels"] - m["pixels"]) / max(1, unocc["pixels"]), 2)
                            timeline.append({"t": ts, "visible_px": m["pixels"], "pct_frame": m["pctFrame"], "occlusion_pct": occ_pct})
                            if occ_pct > worst_occ_pct:
                                worst_occ_pct = occ_pct
                                worst_t = ts
                            if si < n_steps:
                                if occ_pct < 50.0 and m["pixels"] > 0:
                                    cur_run += 1
                                    if cur_run > max_run:
                                        max_run = cur_run
                                else:
                                    cur_run = 0
                        snap_h2(f"mask_{cam_id}_t0_{res_label}.png", {"cameraId": cam_id, "cowlCandidate": "P", "diagMode": 6, "layerFilter": "all", "timeSec": 0.0}, save_dir=MASKS_DIR)
                        snap_h2(f"mask_{cam_id}_worst_t{str(worst_t).replace('.','_')}_{res_label}.png", {"cameraId": cam_id, "cowlCandidate": "P", "diagMode": 6, "layerFilter": "all", "timeSec": worst_t}, save_dir=MASKS_DIR)
                        if cam_id == "camera_A" and res_label == "720p":
                            snap_h2("worst_occluded_P_camA_720p.png", {"cameraId": cam_id, "cowlCandidate": "P", "diagMode": 0, "layerFilter": "all", "timeSec": worst_t})
                        vis_pxs = [x["visible_px"] for x in timeline]
                        occ_pcts = [x["occlusion_pct"] for x in timeline]
                        vis_results[res_label][cam_id] = {
                            "unoccluded_px": unocc["pixels"],
                            "unoccluded_pct_frame": unocc["pctFrame"],
                            "bbox_px": unocc["bboxPx"],
                            "bbox_size_px": [unocc["bboxW"], unocc["bboxH"]],
                            "min_visible_px": min(vis_pxs),
                            "mean_visible_px": round(sum(vis_pxs) / len(vis_pxs), 1),
                            "max_visible_px": max(vis_pxs),
                            "min_occlusion_pct": min(occ_pcts),
                            "mean_occlusion_pct": round(sum(occ_pcts) / len(occ_pcts), 2),
                            "max_occlusion_pct": max(occ_pcts),
                            "worst_occluded_t_sec": worst_t,
                            "longest_continuous_recognizable_sec": round(max_run * dt, 2),
                            "timeline_samples": timeline,
                        }
                        print(f"  [{res_label} {cam_id}] unocc={unocc['pixels']}px ({unocc['pctFrame']}%), max_occ={max(occ_pcts)}% @ t={worst_t}s", flush=True)
                report["cowl_visibility_and_occlusion"] = vis_results
                resize_h2(1280, 720)

                # 2C. Shader ablation on P
                print("[Stage A / 2C] F1 vs F1+F3 vs Neutral ablation on P...", flush=True)
                im_ab_neu = snap_h2("ablation_P_camA_neutral_720p.png", {"cowlCandidate": "P", "shaderMode": "neutral", "timeSec": 0.0}, reset_first=True)
                im_ab_f1 = snap_h2("ablation_P_camA_f1_720p.png", {"cowlCandidate": "P", "shaderMode": "f1", "timeSec": 0.0})
                im_ab_f3 = snap_h2("ablation_P_camA_f3_720p.png", {"cowlCandidate": "P", "shaderMode": "f3", "timeSec": 0.0})

                im_och_neu = snap_h2("ablation_P_ochre_neutral.png", {"cowlCandidate": "P", "shaderMode": "neutral", "inspectView": "ochre_panel", "timeSec": 0.0})
                im_och_f1 = snap_h2("ablation_P_ochre_f1.png", {"cowlCandidate": "P", "shaderMode": "f1", "inspectView": "ochre_panel", "timeSec": 0.0})
                im_och_f3 = snap_h2("ablation_P_ochre_f3.png", {"cowlCandidate": "P", "shaderMode": "f3", "inspectView": "ochre_panel", "timeSec": 0.0})
                im_och_scr = snap_h2("ablation_P_ochre_f3_screenlock_ce.png", {"cowlCandidate": "P", "shaderMode": "f3", "f3Mode": 2, "inspectView": "ochre_panel", "timeSec": 0.0})

                im_ch_neu = snap_h2("ablation_P_cowl_neutral.png", {"cowlCandidate": "P", "shaderMode": "neutral", "f3Mode": 0, "inspectView": "cowl_hero", "sunPreset": "sun_relight_stress", "timeSec": 0.0})
                im_ch_f1 = snap_h2("ablation_P_cowl_f1.png", {"cowlCandidate": "P", "shaderMode": "f1", "inspectView": "cowl_hero", "sunPreset": "sun_relight_stress", "timeSec": 0.0})
                im_ch_f3 = snap_h2("ablation_P_cowl_f3.png", {"cowlCandidate": "P", "shaderMode": "f3", "inspectView": "cowl_hero", "sunPreset": "sun_relight_stress", "timeSec": 0.0})

                report["shader_ablation_on_P"] = {
                    "selected_main_shader": "f3 (F1 linear value grouping + selective object-space F3 impasto, exact 03->07 default parity)",
                    "deviates_from_03_to_07_config": False,
                    "camA_f1_vs_neutral": diff_images(im_ab_neu, im_ab_f1),
                    "camA_f3_vs_f1": diff_images(im_ab_f1, im_ab_f3),
                    "ochre_closeup_f1_vs_neutral": diff_images(im_och_neu, im_och_f1),
                    "ochre_closeup_f3_vs_f1": diff_images(im_och_f1, im_och_f3),
                    "ochre_closeup_f3_obj_vs_screenlock_ce": diff_images(im_och_f3, im_och_scr),
                    "cowl_closeup_f1_vs_neutral": diff_images(im_ch_neu, im_ch_f1),
                    "cowl_closeup_f3_vs_f1": diff_images(im_ch_f1, im_ch_f3),
                }

                # 2D. Controlled Candidate Comparison (Clay + Full PBR+F3 at 720p, 1080p, & closeups)
                print("[Stage A / 2D] Controlled P / R_manual / R_transfer / G_cleaned comparisons...", flush=True)
                cands = [c for c in ("P", "R_manual", "R_transfer", "G_cleaned") if avail.get(c)]
                clay_diffs = {}
                for vname, vpatch in (
                    ("camA_720p", {"inspectView": "spec", "cameraId": "camera_A", "sunPreset": "sun_default", "timeSec": 0.0}),
                    ("cowl_hero", {"inspectView": "cowl_hero", "sunPreset": "sun_relight_stress", "timeSec": 0.0}),
                    ("bore_entry", {"inspectView": "bore_entry", "sunPreset": "sun_default", "timeSec": 0.0}),
                    ("cowl_side_rear", {"inspectView": "cowl_side_rear", "sunPreset": "sun_relight_stress", "timeSec": 0.0}),
                ):
                    im_c_P = snap_h2(f"clay_P_{vname}.png", {**vpatch, "cowlCandidate": "P", "diagMode": 4, "clayScope": "all"}, reset_first=True)
                    im_c_G = snap_h2(f"clay_G_cleaned_{vname}.png", {**vpatch, "cowlCandidate": "G_cleaned", "diagMode": 4, "clayScope": "all"})
                    im_c_m = snap_h2(None, {**vpatch, "cowlCandidate": "P", "diagMode": 6})
                    clay_diffs[vname] = {"full_frame": diff_images(im_c_P, im_c_G), "cowl_roi": diff_images(im_c_P, im_c_G, im_c_m)}

                cand_imgs = {}
                cand_masks = {}
                views_720 = [
                    ("camA_def_t0", {"inspectView": "spec", "cameraId": "camera_A", "sunPreset": "sun_default", "timeSec": 0.0}),
                    ("camA_rel_t0", {"inspectView": "spec", "cameraId": "camera_A", "sunPreset": "sun_relight_stress", "timeSec": 0.0}),
                    ("camB_def_t0", {"inspectView": "spec", "cameraId": "camera_B", "sunPreset": "sun_default", "timeSec": 0.0}),
                    ("camB_rel_t0", {"inspectView": "spec", "cameraId": "camera_B", "sunPreset": "sun_relight_stress", "timeSec": 0.0}),
                    ("camA_def_t78", {"inspectView": "spec", "cameraId": "camera_A", "sunPreset": "sun_default", "timeSec": 7.8}),
                    ("cowl_hero_def", {"inspectView": "cowl_hero", "sunPreset": "sun_default", "timeSec": 0.0}),
                    ("cowl_hero_rel", {"inspectView": "cowl_hero", "sunPreset": "sun_relight_stress", "timeSec": 0.0}),
                    ("fore_hub_def", {"inspectView": "fore_hub", "sunPreset": "sun_default", "timeSec": 0.0}),
                    ("bore_entry_def", {"inspectView": "bore_entry", "sunPreset": "sun_default", "timeSec": 7.8}),
                    ("cowl_rear_rel", {"inspectView": "cowl_side_rear", "sunPreset": "sun_relight_stress", "timeSec": 0.0}),
                ]
                for vname, vpatch in views_720:
                    cand_masks[vname] = snap_h2(None, {**vpatch, "cowlCandidate": "P", "diagMode": 6}, reset_first=True)
                    cand_imgs[vname] = {}
                    for c in cands:
                        cand_imgs[vname][c] = snap_h2(f"cand_{c}_{vname}_720p.png", {**vpatch, "cowlCandidate": c, "diagMode": 0})

                resize_h2(1920, 1080)
                for vname, vpatch in (
                    ("camA_def_t0_1080p", {"inspectView": "spec", "cameraId": "camera_A", "sunPreset": "sun_default", "timeSec": 0.0}),
                    ("camA_rel_t0_1080p", {"inspectView": "spec", "cameraId": "camera_A", "sunPreset": "sun_relight_stress", "timeSec": 0.0}),
                ):
                    cand_masks[vname] = snap_h2(None, {**vpatch, "cowlCandidate": "P", "diagMode": 6}, reset_first=True)
                    cand_imgs[vname] = {}
                    for c in cands:
                        cand_imgs[vname][c] = snap_h2(f"cand_{c}_{vname}.png", {**vpatch, "cowlCandidate": c, "diagMode": 0})
                resize_h2(1280, 720)

                vs_P = {}
                relight_resp = {}
                for c in cands:
                    if c != "P":
                        vs_P[c] = {}
                        for vname in cand_imgs:
                            vs_P[c][vname] = {
                                "full_frame": diff_images(cand_imgs[vname]["P"], cand_imgs[vname][c]),
                                "cowl_roi": diff_images(cand_imgs[vname]["P"], cand_imgs[vname][c], cand_masks[vname]),
                            }
                    relight_resp[c] = {
                        "cowl_hero_sun_flip_roi": diff_images(cand_imgs["cowl_hero_def"][c], cand_imgs["cowl_hero_rel"][c], cand_masks["cowl_hero_def"]),
                        "camA_sun_flip_roi": diff_images(cand_imgs["camA_def_t0"][c], cand_imgs["camA_rel_t0"][c], cand_masks["camA_def_t0"]),
                    }
                report["candidate_comparisons"] = {
                    "uniform_clay_P_vs_G": clay_diffs,
                    "vs_P_diffs": vs_P,
                    "relight_responsiveness": relight_resp,
                }
                for c in cands:
                    if c != "P":
                        d720 = vs_P[c]["camA_def_t0"]["cowl_roi"]["mad_rgb_255"]
                        d1080 = vs_P[c]["camA_def_t0_1080p"]["cowl_roi"]["mad_rgb_255"]
                        dhero = vs_P[c]["cowl_hero_rel"]["cowl_roi"]["mad_rgb_255"]
                        print(f"  [{c} vs P] cowl ROI MAD: 720p CamA={d720}, 1080p CamA={d1080}, closeup={dhero}", flush=True)
                report["stageA_wall_s"] = round(time.time() - t_wall0, 2)

            # ===============================================================
            # STAGE B: 8-State Matrix, Timestamps, Layers, Docking, Ochre, CEs, Dispose
            # ===============================================================
            if args.stage in ("stageB", "all"):
                t_b0 = time.time()
                print("[Stage B] Running 8-state matrix, timestamps, layers, docking, ochre & CEs...", flush=True)
                states_8 = [
                    ("S0_A_def_noPod", {"cameraId": "camera_A", "sunPreset": "sun_default", "cargoInstalled": False}),
                    ("S1_A_def_Pod",   {"cameraId": "camera_A", "sunPreset": "sun_default", "cargoInstalled": True}),
                    ("S2_A_rel_noPod", {"cameraId": "camera_A", "sunPreset": "sun_relight_stress", "cargoInstalled": False}),
                    ("S3_A_rel_Pod",   {"cameraId": "camera_A", "sunPreset": "sun_relight_stress", "cargoInstalled": True}),
                    ("S4_B_def_noPod", {"cameraId": "camera_B", "sunPreset": "sun_default", "cargoInstalled": False}),
                    ("S5_B_def_Pod",   {"cameraId": "camera_B", "sunPreset": "sun_default", "cargoInstalled": True}),
                    ("S6_B_rel_noPod", {"cameraId": "camera_B", "sunPreset": "sun_relight_stress", "cargoInstalled": False}),
                    ("S7_B_rel_Pod",   {"cameraId": "camera_B", "sunPreset": "sun_relight_stress", "cargoInstalled": True}),
                ]
                req_times = [0.0, 2.0, 3.5, 4.0, 6.0, 7.8, 8.0, 10.0]

                im_base_P_t0 = snap_h2(None, {"cowlCandidate": "P", "timeSec": 0.0}, reset_first=True)
                eight_res = {"P": {"720p_states_t35": {}, "1080p_states_t35": {}, "timestamps_720p": {}, "timestamps_1080p": {}}, "R_manual": {"720p_states_t35": {}, "timestamps_720p": {}}}

                s0_P_im = None
                for sname, spatch in states_8:
                    im_s = snap_h2(f"state8_P_{sname}_t35_720p.png", {**spatch, "cowlCandidate": "P", "timeSec": 3.5}, reset_first=True)
                    if s0_P_im is None:
                        s0_P_im = im_s
                    eight_res["P"]["720p_states_t35"][sname] = {
                        "diff_vs_S0": diff_images(s0_P_im, im_s),
                        "lastFrameStats": page.evaluate("() => window.__h2Compare.renderer.lastFrameStats"),
                    }

                if avail.get("R_manual"):
                    s0_R_im = None
                    for sname, spatch in states_8:
                        im_s = snap_h2(f"state8_R_manual_{sname}_t35_720p.png", {**spatch, "cowlCandidate": "R_manual", "timeSec": 3.5}, reset_first=True)
                        if s0_R_im is None:
                            s0_R_im = im_s
                        eight_res["R_manual"]["720p_states_t35"][sname] = {
                            "diff_vs_S0": diff_images(s0_R_im, im_s),
                            "lastFrameStats": page.evaluate("() => window.__h2Compare.renderer.lastFrameStats"),
                        }

                for cand_k in ("P", "R_manual"):
                    if not avail.get(cand_k):
                        continue
                    im_t0_c = snap_h2(None, {"cowlCandidate": cand_k, "timeSec": 0.0}, reset_first=True)
                    for ts in req_times:
                        im_t = snap_h2(f"ts_{cand_k}_t{str(ts).replace('.','_')}_720p.png" if cand_k == "P" else None, {"cowlCandidate": cand_k, "timeSec": ts})
                        eight_res[cand_k]["timestamps_720p"][str(ts)] = diff_images(im_t0_c, im_t)

                # 1080p all 8 states + 8 timestamps on P
                resize_h2(1920, 1080)
                s0_P_1080 = None
                for sname, spatch in states_8:
                    im_s = snap_h2(f"state8_P_{sname}_t35_1080p.png", {**spatch, "cowlCandidate": "P", "timeSec": 3.5}, reset_first=True)
                    if s0_P_1080 is None:
                        s0_P_1080 = im_s
                    eight_res["P"]["1080p_states_t35"][sname] = {"diff_vs_S0": diff_images(s0_P_1080, im_s)}
                im_t0_1080 = snap_h2(None, {"cowlCandidate": "P", "timeSec": 0.0}, reset_first=True)
                for ts in req_times:
                    im_t = snap_h2(None, {"cowlCandidate": "P", "timeSec": ts})
                    eight_res["P"]["timestamps_1080p"][str(ts)] = diff_images(im_t0_1080, im_t)
                resize_h2(1280, 720)
                report["eight_state_matrix"] = eight_res
                print(f"  Loop closure P t=10 vs t=0: 720p MAD={eight_res['P']['timestamps_720p']['10.0']['mad_rgb_255']}, 1080p MAD={eight_res['P']['timestamps_1080p']['10.0']['mad_rgb_255']}", flush=True)

                # Separated Layers + H2 Cam B Fixed Relight Proof
                im_fixA_def = snap_h2("layer_fixed_camA_def_t35.png", {"cameraId": "camera_A", "sunPreset": "sun_default", "layerFilter": "fixedOnly", "timeSec": 3.5}, reset_first=True)
                im_fixA_rel = snap_h2("layer_fixed_camA_rel_t35.png", {"cameraId": "camera_A", "sunPreset": "sun_relight_stress", "layerFilter": "fixedOnly", "timeSec": 3.5})
                im_fixB_def = snap_h2("layer_fixed_camB_def_t35.png", {"cameraId": "camera_B", "sunPreset": "sun_default", "layerFilter": "fixedOnly", "timeSec": 3.5})
                im_fixB_rel = snap_h2("layer_fixed_camB_rel_t35.png", {"cameraId": "camera_B", "sunPreset": "sun_relight_stress", "layerFilter": "fixedOnly", "timeSec": 3.5})
                im_ring_t0 = snap_h2("layer_ring_t0.png", {"cameraId": "camera_A", "sunPreset": "sun_default", "layerFilter": "ringOnly", "timeSec": 0.0})
                im_ring_t35 = snap_h2("layer_ring_t35.png", {"cameraId": "camera_A", "sunPreset": "sun_default", "layerFilter": "ringOnly", "timeSec": 3.5})
                snap_h2("layer_shuttle_t78.png", {"cameraId": "camera_A", "sunPreset": "sun_default", "layerFilter": "shuttleOnly", "timeSec": 7.8})
                im_plan_def = snap_h2("layer_planet_def.png", {"cameraId": "camera_A", "sunPreset": "sun_default", "layerFilter": "planetOnly", "timeSec": 3.5})
                im_plan_rel = snap_h2("layer_planet_rel.png", {"cameraId": "camera_A", "sunPreset": "sun_relight_stress", "layerFilter": "planetOnly", "timeSec": 3.5})

                h2_fixA_d = diff_images(im_fixA_def, im_fixA_rel)
                h2_fixB_d = diff_images(im_fixB_def, im_fixB_rel)
                report["layer_isolation"] = {
                    "fixedOnly_camA_relight_t35_720p": h2_fixA_d,
                    "fixedOnly_camB_relight_t35_720p": h2_fixB_d,
                    "camB_relight_fixed_pass": h2_fixB_d["px_gt12"] > 20000 and h2_fixB_d["pos_luma_gt12"] > 5000 and h2_fixB_d["neg_luma_gt12"] > 5000,
                    "ringOnly_t0_vs_t35": diff_images(im_ring_t0, im_ring_t35),
                    "planetOnly_sun_flip": diff_images(im_plan_def, im_plan_rel),
                }
                print(f"  H2 Cam B fixedOnly relight: px_gt12={h2_fixB_d['px_gt12']} (+{h2_fixB_d['pos_luma_gt12']}/-{h2_fixB_d['neg_luma_gt12']})", flush=True)

                # 6.5 - 9.1s Shuttle Docking (Fade ON vs Fade OFF)
                dock_res = {}
                for ts in (6.5, 7.5, 8.0, 8.4, 8.8, 9.1):
                    im_on = snap_h2(f"dock_bore_fadeON_t{str(ts).replace('.','_')}.png", {"inspectView": "bore_entry", "forceShuttleOpaque": False, "timeSec": ts}, reset_first=True)
                    im_off = snap_h2(f"dock_bore_fadeOFF_t{str(ts).replace('.','_')}.png", {"inspectView": "bore_entry", "forceShuttleOpaque": True, "timeSec": ts})
                    dock_res[str(ts)] = {"fadeON_vs_fadeOFF": diff_images(im_on, im_off)}
                snap_h2("dock_camA_fadeOFF_t8_8.png", {"cameraId": "camera_A", "forceShuttleOpaque": True, "timeSec": 8.8}, reset_first=True)
                report["shuttle_docking_6_5_to_9_1"] = dock_res

                # Ochre Maintenance Sector Tracking
                ochre_track = []
                for ts in (0.0, 2.0, 3.5, 6.0, 7.8):
                    im_ro = snap_h2(None, {"cameraId": "camera_A", "layerFilter": "ringOnly", "timeSec": ts}, reset_first=True)
                    ochre_track.append({"t": ts, "expected_ring_deg": round((ts * 36.0) % 360.0, 1), **ochre_centroid(im_ro)})
                report["ochre_band_tracking"] = {
                    "samples": ochre_track,
                    "centroid_moves_across_orbit": len({(x["cx_720p"], x["cy_720p"]) for x in ochre_track if x["cx_720p"] is not None}) >= 4,
                }

                # 3 Deliberate Failure Counterexamples
                im_ce1_def = snap_h2(None, {"cameraId": "camera_B", "sunPreset": "sun_default", "layerFilter": "fixedOnly", "bugCamBWrongLight": True, "timeSec": 3.5}, reset_first=True)
                im_ce1_rel = snap_h2("ce_01_camB_wrong_light.png", {"cameraId": "camera_B", "sunPreset": "sun_relight_stress", "layerFilter": "fixedOnly", "bugCamBWrongLight": True, "timeSec": 3.5})
                ce1_diff = diff_images(im_ce1_def, im_ce1_rel)

                im_ce2_norm = snap_h2(None, {"cameraId": "camera_A", "cowlCandidate": "P", "bugCowlDoubleTranslate": False, "timeSec": 0.0}, reset_first=True)
                im_ce2_bug = snap_h2("ce_02_cowl_double_translate.png", {"cameraId": "camera_A", "cowlCandidate": "P", "bugCowlDoubleTranslate": True, "timeSec": 0.0})
                page.evaluate("(p) => window.__h2Compare.setState(p)", {"cameraId": "camera_A", "cowlCandidate": "P", "diagMode": 6, "bugCowlDoubleTranslate": False, "timeSec": 0.0})
                m_norm = page.evaluate("() => window.__h2Compare.countMagentaPixels()")
                page.evaluate("(p) => window.__h2Compare.setState(p)", {"cameraId": "camera_A", "cowlCandidate": "P", "diagMode": 6, "bugCowlDoubleTranslate": True, "timeSec": 0.0})
                m_bug = page.evaluate("() => window.__h2Compare.countMagentaPixels()")

                im_ce3_t0 = snap_h2(None, {"cameraId": "camera_A", "layerFilter": "ringOnly", "bugOchreStaticFreeze": True, "timeSec": 0.0}, reset_first=True)
                im_ce3_t35 = snap_h2("ce_03_ochre_static_freeze.png", {"cameraId": "camera_A", "layerFilter": "ringOnly", "bugOchreStaticFreeze": True, "timeSec": 3.5})
                ce3_diff = diff_images(im_ce3_t0, im_ce3_t35)

                report["failure_counterexamples"] = {
                    "ce1_bugCamBWrongLight": {"fixedOnly_relight_diff": ce1_diff, "caught_zero_relight": ce1_diff["px_gt5"] == 0},
                    "ce2_bugCowlDoubleTranslate": {
                        "rgb_diff_vs_normal": diff_images(im_ce2_norm, im_ce2_bug),
                        "normal_mask_bbox": m_norm["bboxPx"],
                        "double_translated_mask_bbox": m_bug["bboxPx"],
                        "caught_detached_cowl": m_norm["bboxPx"] != m_bug["bboxPx"] and diff_images(im_ce2_norm, im_ce2_bug)["px_gt12"] > 2000,
                    },
                    "ce3_bugOchreStaticFreeze": {"ringOnly_t0_vs_t35_diff": ce3_diff, "caught_frozen_ring": ce3_diff["px_gt5"] == 0},
                }
                print("  CEs caught:",
                      report["failure_counterexamples"]["ce1_bugCamBWrongLight"]["caught_zero_relight"],
                      report["failure_counterexamples"]["ce2_bugCowlDoubleTranslate"]["caught_detached_cowl"],
                      report["failure_counterexamples"]["ce3_bugOchreStaticFreeze"]["caught_frozen_ring"], flush=True)

                # Reverse-order switch + restore 0-drift + zero-leak dispose
                for _, spatch in reversed(states_8):
                    page.evaluate("(p) => window.__h2Compare.setState(p)", {**spatch, "cowlCandidate": "P", "timeSec": 3.5})
                im_restored = snap_h2(None, {"cowlCandidate": "P", "timeSec": 0.0}, reset_first=True)
                restore_diff = diff_images(im_base_P_t0, im_restored)
                dispose_res = page.evaluate("() => window.__h2Compare.disposeAndVerify()")
                report["reverse_restore_and_dispose"] = {
                    "reverse_switch_states_completed": len(states_8),
                    "restore_vs_initial_baseline_diff": restore_diff,
                    "restore_exact_zero_drift": restore_diff["max_diff"] == 0,
                    "dispose_check": dispose_res,
                }
                report["stageB_wall_s"] = round(time.time() - t_b0, 2)

            report["h2_console_errors"] = h2_errors
            browser.close()

        REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[DONE stage={args.stage}] Wrote {REPORT_PATH} in {round(time.time() - t_wall0, 2)} s (H1 errs={len(h1_errors)}, H2 errs={len(h2_errors)})", flush=True)
        if h1_errors or h2_errors:
            sys.exit(1)
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=3)
        except Exception:
            srv.kill()


if __name__ == "__main__":
    main()
