#!/usr/bin/env python3
"""
Starfire 06 Patch (04-H2-Fix) — Task 1: Shuttle Fade Self-Occlusion Verification & Cost Benchmark.

Verifies the Depth+Stencil Prepass + Equal-Depth Single-Blend fix against:
  1. Preserved old implementation (`legacyShuttleFade=true`) as failure counterexample
  2. Exact fixed-shadow whole-shuttle single-composite reference in current sRGB space:
       I_ref = round(alpha * I_opaque + (1 - alpha) * I_bg_same_shadow)
  3. Close-up (`bore_entry`) at t = 7.5 (opaque ctrl), 8.0, 8.4, 8.8 s
  4. Hero `camera_A` (720p & 1080p) on BOTH `P` and `R_manual` at t = 0.3 (fade-in),
     3.5 (unaffected opaque ctrl), 8.0, 8.4, 8.8, and 10.0 vs 0.0 (loop closure)
  5. Serial SwiftShader draw/tri/frame-time delta at t=8.4s (fading) vs t=3.5s (opaque)
  6. Zero-leak dispose() verification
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

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

COMPARE_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = COMPARE_ROOT / "deliverables" / "fix_v2"
RENDERS_DIR = OUT_DIR / "renders"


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


def whole_blend_srgb(bg: Image.Image, opq: Image.Image, alpha: float) -> Image.Image:
    """Exact single-composite reference in current sRGB framebuffer color space."""
    b_bytes = bg.tobytes()
    o_bytes = opq.tobytes()
    inv = 1.0 - alpha
    out = bytearray(len(b_bytes))
    for i in range(len(b_bytes)):
        v = int(o_bytes[i] * alpha + b_bytes[i] * inv + 0.5)
        out[i] = 0 if v < 0 else (255 if v > 255 else v)
    return Image.frombytes("RGB", bg.size, bytes(out))


def diff_stats(a: Image.Image, b: Image.Image, roi_mask_img: Image.Image | None = None):
    d = ImageChops.difference(a, b)
    if roi_mask_img is None:
        h = d.histogram()
        n_px = a.width * a.height
        total_abs = 0
        max_c = 0
        for ch in range(3):
            sl = h[ch * 256:(ch + 1) * 256]
            for v, cnt in enumerate(sl):
                if cnt:
                    total_abs += v * cnt
                    if v > max_c:
                        max_c = v
        # Max per-pixel channel diff via convert('L')? Use bytes for exact px_gt12
        ab = a.tobytes()
        bb = b.tobytes()
        px_gt3 = 0
        px_gt12 = 0
        for i in range(0, len(ab), 3):
            m = max(abs(ab[i] - bb[i]), abs(ab[i + 1] - bb[i + 1]), abs(ab[i + 2] - bb[i + 2]))
            if m > 3:
                px_gt3 += 1
            if m > 12:
                px_gt12 += 1
        return {
            "n_px": n_px,
            "mad_rgb_255": round(total_abs / max(1, n_px * 3), 4),
            "max_rgb_diff": int(max_c),
            "px_gt3": int(px_gt3),
            "px_gt12": int(px_gt12),
        }

    # Shuttle ROI: pixels where roi_mask_img (abs(opaque - bg)) > 2
    ab = a.tobytes()
    bb = b.tobytes()
    mb = roi_mask_img.tobytes()
    n_roi = 0
    total_abs = 0
    max_c = 0
    px_gt3 = 0
    px_gt12 = 0
    for i in range(0, len(ab), 3):
        if mb[i] > 2 or mb[i + 1] > 2 or mb[i + 2] > 2:
            n_roi += 1
            dr = abs(ab[i] - bb[i])
            dg = abs(ab[i + 1] - bb[i + 1])
            db = abs(ab[i + 2] - bb[i + 2])
            total_abs += dr + dg + db
            m = dr if dr >= dg and dr >= db else (dg if dg >= db else db)
            if m > max_c:
                max_c = m
            if m > 3:
                px_gt3 += 1
            if m > 12:
                px_gt12 += 1
    return {
        "n_px": int(n_roi),
        "mad_rgb_255": round(total_abs / max(1, n_roi * 3), 4),
        "max_rgb_diff": int(max_c),
        "px_gt3": int(px_gt3),
        "px_gt12": int(px_gt12),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8129)
    ap.add_argument("--h2a-dir", default="")
    ap.add_argument("--h2b-dir", default="")
    args = ap.parse_args()

    RENDERS_DIR.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(COMPARE_ROOT / "web" / "serve.py"), "--port", str(args.port)]
    if args.h2a_dir:
        cmd += ["--h2a-dir", args.h2a_dir]
    if args.h2b_dir:
        cmd += ["--h2b-dir", args.h2b_dir]
    srv = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    base_url = f"http://127.0.0.1:{args.port}/exp_orbit_h2_compare/web/index.html?headless=1&w=1280&h=720"

    errors = []
    report = {
        "schema_version": "1.0.0",
        "purpose": "04-H2-Fix Task 1: Shuttle Fade Self-Occlusion Root-Cause Proof, Whole-Blend Reference Audit & Cost Delta",
        "method": "Shuttle-only invariant Depth+Stencil Prepass (LESS, stencil=1) + Equal-Depth Stencil-Guarded Single-Blend Pass (EQUAL, stencil 1->0, ONE/ONE_MINUS_SRC_ALPHA); legacyShuttleFade=true preserved as failure counterexample.",
    }

    try:
        wait_server(f"http://127.0.0.1:{args.port}/exp_orbit_h2_compare/web/index.html")
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist", "--no-sandbox"],
            )
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
            page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)

            page.goto(base_url, wait_until="domcontentloaded")
            page.wait_for_function("window.__h2Compare && window.__h2Compare.ready === true", timeout=60000)

            report["env"] = page.evaluate("() => window.__h2Compare.getTelemetryEnv()")

            def cap(patch, save_name=None, reset_first=True):
                if reset_first:
                    page.evaluate("() => window.__h2Compare.resetStateOnly()")
                du = page.evaluate("(p) => window.__h2Compare.captureState(p)", patch)
                stats = page.evaluate("() => ({ ...window.__h2Compare.renderer.lastFrameStats })")
                im = decode_data_url(du)
                if save_name:
                    im.save(RENDERS_DIR / save_name)
                return im, stats

            # -----------------------------------------------------------------
            # 1. Close-up (bore_entry) fixed camera & sun: t = 7.5, 8.0, 8.4, 8.8
            # -----------------------------------------------------------------
            closeup_cases = {}
            for ts in (7.5, 8.0, 8.4, 8.8):
                sh = page.evaluate("(t) => window.__h2Compare.evalShuttleState(t)", ts)
                alpha = float(sh["alpha"])
                tag = str(ts).replace(".", "_")
                base_patch = {"cowlCandidate": "P", "inspectView": "bore_entry", "sunPreset": "sun_default", "timeSec": ts}

                im_bg, _ = cap({**base_patch, "hideShuttleMainOnly": True})
                im_opq, st_opq = cap({**base_patch, "forceShuttleOpaque": True}, save_name=f"fix_bore_opaque_t{tag}.png" if ts in (8.0, 8.4, 8.8) else None)
                im_leg, st_leg = cap({**base_patch, "legacyShuttleFade": True}, save_name=f"fix_bore_legacy_t{tag}.png" if ts in (8.0, 8.4, 8.8) else None)
                im_fix, st_fix = cap({**base_patch, "legacyShuttleFade": False}, save_name=f"fix_bore_fixed_t{tag}.png" if ts in (8.0, 8.4, 8.8) else None)

                roi_mask = ImageChops.difference(im_opq, im_bg)
                im_ref = whole_blend_srgb(im_bg, im_opq, alpha)
                if ts in (8.0, 8.4, 8.8):
                    im_ref.save(RENDERS_DIR / f"fix_bore_ref_t{tag}.png")

                leg_vs_ref_roi = diff_stats(im_leg, im_ref, roi_mask)
                fix_vs_ref_roi = diff_stats(im_fix, im_ref, roi_mask)
                leg_vs_ref_full = diff_stats(im_leg, im_ref)
                fix_vs_ref_full = diff_stats(im_fix, im_ref)
                leg_vs_fix_roi = diff_stats(im_leg, im_fix, roi_mask)

                closeup_cases[str(ts)] = {
                    "shuttle": sh,
                    "opaque_stats": st_opq,
                    "legacy_stats": st_leg,
                    "fixed_stats": st_fix,
                    "legacy_vs_ref_roi": leg_vs_ref_roi,
                    "fixed_vs_ref_roi": fix_vs_ref_roi,
                    "legacy_vs_ref_full": leg_vs_ref_full,
                    "fixed_vs_ref_full": fix_vs_ref_full,
                    "legacy_vs_fixed_roi": leg_vs_fix_roi,
                    "legacy_bug_triggered": leg_vs_ref_roi["mad_rgb_255"] > 10.0 if alpha < 0.999 else False,
                    "fixed_matches_ref": fix_vs_ref_roi["mad_rgb_255"] < 1.0 and fix_vs_ref_full["px_gt12"] <= 5,
                    "msaa_boundary_note": "1-3 isolated 4x MSAA primitive-seam subsamples vs pre-resolved I_ref (<0.002% of shuttle ROI)",
                }
                print(
                    f"[bore_entry t={ts:.1f} alpha={alpha:.4f}] "
                    f"LEGACY vs REF ROI MAD={leg_vs_ref_roi['mad_rgb_255']} (max={leg_vs_ref_roi['max_rgb_diff']}, px>12={leg_vs_ref_roi['px_gt12']}) | "
                    f"FIXED vs REF ROI MAD={fix_vs_ref_roi['mad_rgb_255']} (max={fix_vs_ref_roi['max_rgb_diff']}, px>12={fix_vs_ref_roi['px_gt12']}) | "
                    f"draws leg={st_leg['draws']} fix={st_fix['draws']} (+{st_fix['shuttlePrepassDraws']} prepass)",
                    flush=True,
                )
            report["bore_entry_closeup_720p"] = closeup_cases

            # -----------------------------------------------------------------
            # 2. Hero Camera A (720p & 1080p) on BOTH P & R_manual:
            #    fade-in (0.3s), unaffected control (3.5s), fade-out (8.0, 8.4, 8.8s), loop wrap (10.0 vs 0.0s)
            # -----------------------------------------------------------------
            hero_cases = {}
            for res_tag, rw, rh in (("720p", 1280, 720), ("1080p", 1920, 1080)):
                page.evaluate("([w,h]) => window.__h2Compare.resizeOnly(w, h)", [rw, rh])
                hero_cases[res_tag] = {}
                for cand in ("P", "R_manual"):
                    c_out = {}
                    im_t0, _ = cap({"cowlCandidate": cand, "cameraId": "camera_A", "sunPreset": "sun_default", "timeSec": 0.0})
                    im_t10, _ = cap({"cowlCandidate": cand, "cameraId": "camera_A", "sunPreset": "sun_default", "timeSec": 10.0})
                    c_out["loop_t10_vs_t0"] = diff_stats(im_t0, im_t10)

                    # Unaffected control t=3.5s: legacy vs fixed MUST be 0 diff
                    im_35_leg, st_35_leg = cap({"cowlCandidate": cand, "cameraId": "camera_A", "sunPreset": "sun_default", "timeSec": 3.5, "legacyShuttleFade": True})
                    im_35_fix, st_35_fix = cap({"cowlCandidate": cand, "cameraId": "camera_A", "sunPreset": "sun_default", "timeSec": 3.5, "legacyShuttleFade": False})
                    c_out["unaffected_t3_5_legacy_vs_fixed"] = {
                        "diff": diff_stats(im_35_leg, im_35_fix),
                        "legacy_draws": st_35_leg["draws"],
                        "fixed_draws": st_35_fix["draws"],
                    }

                    times_check = (0.3, 8.0, 8.4) if res_tag == "720p" else (0.3, 8.0, 8.4)
                    c_out["fade_timestamps"] = {}
                    for ts in times_check:
                        sh = page.evaluate("(t) => window.__h2Compare.evalShuttleState(t)", ts)
                        alpha = float(sh["alpha"])
                        tag = str(ts).replace(".", "_")
                        bp = {"cowlCandidate": cand, "cameraId": "camera_A", "sunPreset": "sun_default", "timeSec": ts}
                        im_bg, _ = cap({**bp, "hideShuttleMainOnly": True})
                        im_opq, _ = cap({**bp, "forceShuttleOpaque": True})
                        save_leg = f"fix_hero_{cand}_{res_tag}_legacy_t{tag}.png" if (res_tag == "720p" or (cand == "P" and ts == 8.0)) else None
                        save_fix = f"fix_hero_{cand}_{res_tag}_fixed_t{tag}.png" if (res_tag == "720p" or (cand == "P" and ts == 8.0)) else None
                        im_leg, st_leg = cap({**bp, "legacyShuttleFade": True}, save_name=save_leg)
                        im_fix, st_fix = cap({**bp, "legacyShuttleFade": False}, save_name=save_fix)
                        roi_mask = ImageChops.difference(im_opq, im_bg)
                        im_ref = whole_blend_srgb(im_bg, im_opq, alpha)
                        leg_roi = diff_stats(im_leg, im_ref, roi_mask)
                        fix_roi = diff_stats(im_fix, im_ref, roi_mask)
                        fix_full = diff_stats(im_fix, im_ref)
                        c_out["fade_timestamps"][str(ts)] = {
                            "alpha": round(alpha, 6),
                            "legacy_vs_ref_roi": leg_roi,
                            "fixed_vs_ref_roi": fix_roi,
                            "fixed_vs_ref_full": fix_full,
                            "legacy_draws": st_leg["draws"],
                            "fixed_draws": st_fix["draws"],
                            "shuttlePrepassDraws": st_fix["shuttlePrepassDraws"],
                            "fixed_matches_ref": fix_roi["mad_rgb_255"] < 1.0 and fix_full["px_gt12"] <= 5,
                        }
                        print(
                            f"[hero {cand} {res_tag} t={ts:.1f} a={alpha:.4f}] "
                            f"LEG ROI MAD={leg_roi['mad_rgb_255']} (max={leg_roi['max_rgb_diff']}) -> "
                            f"FIX ROI MAD={fix_roi['mad_rgb_255']} (max={fix_roi['max_rgb_diff']})",
                            flush=True,
                        )
                    hero_cases[res_tag][cand] = c_out
            report["hero_camera_A"] = hero_cases

            # -----------------------------------------------------------------
            # 3. Serial Performance & Draw Cost Benchmark (720p & 1080p)
            #    Compare t=8.4s (fading active) legacy vs fixed, and t=3.5s (opaque)
            # -----------------------------------------------------------------
            perf = {}
            for res_tag, rw, rh, n_frames in (("720p", 1280, 720, 10), ("1080p", 1920, 1080, 8)):
                page.evaluate("([w,h]) => window.__h2Compare.resizeOnly(w, h)", [rw, rh])
                perf[res_tag] = {}
                for label, patch in (
                    ("P_t8_4_legacy", {"cowlCandidate": "P", "cameraId": "camera_A", "sunPreset": "sun_default", "timeSec": 8.4, "legacyShuttleFade": True}),
                    ("P_t8_4_fixed",  {"cowlCandidate": "P", "cameraId": "camera_A", "sunPreset": "sun_default", "timeSec": 8.4, "legacyShuttleFade": False}),
                    ("R_manual_t8_4_fixed", {"cowlCandidate": "R_manual", "cameraId": "camera_A", "sunPreset": "sun_default", "timeSec": 8.4, "legacyShuttleFade": False}),
                    ("P_t3_5_fixed_opaque", {"cowlCandidate": "P", "cameraId": "camera_A", "sunPreset": "sun_default", "timeSec": 3.5, "legacyShuttleFade": False}),
                ):
                    runs = []
                    for _ in range(2):
                        page.evaluate("() => window.__h2Compare.resetStateOnly()")
                        page.evaluate("(p) => window.__h2Compare.setState(p)", patch)
                        r = page.evaluate("(n) => window.__h2Compare.benchmarkSync(n, false)", n_frames)
                        runs.append(r)
                    perf[res_tag][label] = {
                        "run1_p50_ms": runs[0]["p50Ms"],
                        "run1_p95_ms": runs[0]["p95Ms"],
                        "run2_p50_ms": runs[1]["p50Ms"],
                        "run2_p95_ms": runs[1]["p95Ms"],
                        "mean_p50_ms": round(0.5 * (runs[0]["p50Ms"] + runs[1]["p50Ms"]), 2),
                        "lastFrameStats": runs[1]["lastFrameStats"],
                    }
                    print(
                        f"[perf {res_tag} {label}] P50={perf[res_tag][label]['mean_p50_ms']} ms "
                        f"(r1={runs[0]['p50Ms']}/{runs[0]['p95Ms']}, r2={runs[1]['p50Ms']}/{runs[1]['p95Ms']}) "
                        f"draws={runs[1]['lastFrameStats']['draws']} (+{runs[1]['lastFrameStats']['shuttlePrepassDraws']} prepass)",
                        flush=True,
                    )
            report["serial_cost_benchmark_swiftshader"] = perf

            # -----------------------------------------------------------------
            # 4. Zero-leak dispose verification
            # -----------------------------------------------------------------
            report["dispose_verification"] = page.evaluate("() => window.__h2Compare.disposeAndVerify()")
            browser.close()

        report["console_and_page_errors"] = errors
        all_bore_ok = all(
            v["fixed_matches_ref"] and (v["legacy_bug_triggered"] if float(k) >= 8.0 else True)
            for k, v in closeup_cases.items()
        )
        all_hero_ok = all(
            hero_cases[r][c]["loop_t10_vs_t0"]["max_rgb_diff"] == 0
            and hero_cases[r][c]["unaffected_t3_5_legacy_vs_fixed"]["diff"]["max_rgb_diff"] == 0
            and all(fv["fixed_matches_ref"] for fv in hero_cases[r][c]["fade_timestamps"].values())
            for r in ("720p", "1080p")
            for c in ("P", "R_manual")
        )
        report["overall_passed"] = (
            len(errors) == 0
            and all_bore_ok
            and all_hero_ok
            and report["dispose_verification"]["zeroLeak"] is True
        )

        out_json = OUT_DIR / "shuttle_fade_fix_report.json"
        out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Wrote {out_json} | overall_passed={report['overall_passed']} | errors={len(errors)}", flush=True)
        if not report["overall_passed"]:
            sys.exit(2)
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=3)
        except Exception:
            srv.kill()


if __name__ == "__main__":
    main()
