#!/usr/bin/env python3
"""
Starfire 02 · T6 Isolated Clean-Directory `file://` Playwright Browser QA.

Copies ONLY `exp_relight_t6_night/exchange/relight_t6_v1/` into an isolated `/tmp`
directory and opens `file:///.../review_page.html` directly in Headless Chromium
at both 1280x720 and 1920x1080, verifying 0 console/page/CORS errors, all interactive
controls, L3/L4 switching, Bronze B metallic inspector, 3 boards, and 720p24 video metadata.
"""
from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path

from playwright.sync_api import sync_playwright


def run_qa(t6_repo: Path) -> dict:
    t0 = time.perf_counter()
    t6_dir = t6_repo / "exp_relight_t6_night"
    src_ex = t6_dir / "exchange/relight_t6_v1"
    tmp_root = Path("/tmp/t6_clean_file_qa")
    if tmp_root.exists():
        shutil.rmtree(tmp_root)
    clean_ex = tmp_root / "relight_t6_v1"
    shutil.copytree(src_ex, clean_ex)
    file_url = (clean_ex / "review_page.html").resolve().as_uri()

    qa_shot_dir = t6_dir / "shots/qa_screenshots"
    qa_shot_dir.mkdir(parents=True, exist_ok=True)

    console_errors: list[str] = []
    page_errors: list[str] = []
    checks: dict[str, bool] = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for vp_name, (vw, vh) in [("1280x720", (1280, 720)), ("1920x1080", (1920, 1080))]:
            context = browser.new_context(viewport={"width": vw, "height": vh})
            page = context.new_page()
            page.on("console", lambda msg: console_errors.append(f"[{vp_name}] {msg.type}: {msg.text}") if msg.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(f"[{vp_name}] {err}"))

            page.goto(file_url, wait_until="load", timeout=30000)
            page.wait_for_timeout(600)

            # 1. Verify zero NaN/undefined in metrics & tables
            body_text = page.locator("body").inner_text()
            checks[f"{vp_name}_no_nan_or_undefined"] = ("NaN" not in body_text) and ("undefined" not in body_text)

            # 2. Verify all visible images (including all 3 boards!) loaded cleanly over file://
            img_status = page.evaluate("""() => {
                const imgs = Array.from(document.querySelectorAll('img'));
                return imgs.map(i => ({id: i.id || i.alt, src: i.getAttribute('src'), ok: i.complete && i.naturalWidth > 0, w: i.naturalWidth, h: i.naturalHeight}));
            }""")
            # Exclude lightbox hidden img with empty src
            loaded_imgs = [x for x in img_status if x["src"]]
            checks[f"{vp_name}_all_images_loaded"] = all(x["ok"] for x in loaded_imgs) and len(loaded_imgs) >= 10

            # 3. Verify 720p24 video metadata loaded over file://
            vid_meta = page.evaluate("""async () => {
                const v = document.getElementById('demo-video');
                if (v.readyState < 1) {
                    await new Promise((res) => {
                        v.addEventListener('loadedmetadata', res, {once: true});
                        setTimeout(res, 2500);
                    });
                }
                return {w: v.videoWidth, h: v.videoHeight, dur: v.duration, err: v.error ? v.error.code : 0};
            }""")
            checks[f"{vp_name}_video_720p_loaded"] = (vid_meta["w"] == 1280 and vid_meta["h"] == 720 and vid_meta["dur"] >= 3.5 and vid_meta["err"] == 0)

            # 4. Interactive swipe & fault toggle checks
            page.click("button:has-text('反例 F2')")
            page.wait_for_timeout(200)
            tag_r = page.locator("#tag-right").inner_text()
            checks[f"{vp_name}_fault_f2_switch"] = ("F2" in tag_r)

            page.click("button:has-text('快捷: Day vs R1')")
            page.wait_for_timeout(200)
            if vp_name == "1280x720":
                page.screenshot(path=str(qa_shot_dir / "qa_file_l3_swipe_1280x720.png"), full_page=False)

            # 5. Switch to L4 + Live Slider Mode + Bronze B Metallic Inspector!
            page.click("#btn-scene-l4")
            page.wait_for_timeout(250)
            l4_metrics = page.locator("#metrics-grid").inner_text()
            checks[f"{vp_name}_l4_scene_switch_and_0lsb"] = ("0 LSB" in l4_metrics)

            page.click("#btn-mode-live")
            page.wait_for_timeout(200)
            # Disable flicker RAF briefly for deterministic screenshot & check sliders
            page.uncheck("#chk-flicker")
            page.locator("#rng-tod").fill("45")
            page.locator("#rng-tod").dispatch_event("input")
            page.locator("#rng-bounce").fill("80")
            page.locator("#rng-bounce").dispatch_event("input")
            page.wait_for_timeout(200)
            live_tag = page.locator("#live-tag").inner_text()
            checks[f"{vp_name}_live_dusk_and_bounce_sliders"] = ("45%" in live_tag and "80%" in live_tag)

            # Test Bronze B Metallic Channel Inspector
            page.click("#btn-br-spec")
            page.wait_for_timeout(200)
            ov_op = page.evaluate("() => getComputedStyle(document.getElementById('live-bronze-overlay')).opacity")
            checks[f"{vp_name}_l4_bronze_spec_inspector"] = (float(ov_op) >= 0.9)

            page.click("#btn-br-off")
            page.locator("#rng-tod").fill("100")
            page.locator("#rng-tod").dispatch_event("input")
            page.wait_for_timeout(200)
            if vp_name == "1920x1080":
                page.screenshot(path=str(qa_shot_dir / "qa_file_l4_live_1920x1080.png"), full_page=False)

            context.close()
        browser.close()

    all_pass = (len(console_errors) == 0) and (len(page_errors) == 0) and all(checks.values())
    report = {
        "schema": "starfire_t6_browser_qa_v1",
        "protocol": "file:// (clean isolated /tmp copy)",
        "clean_dir_isolated": True,
        "viewports_tested": ["1280x720", "1920x1080"],
        "console_error_count": len(console_errors),
        "page_error_count": len(page_errors),
        "console_errors": console_errors,
        "page_errors": page_errors,
        "interactive_checks": checks,
        "all_pass": all_pass,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
    (t6_dir / "data/t6_browser_qa_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    shutil.rmtree(tmp_root, ignore_errors=True)
    if not all_pass:
        raise RuntimeError(f"T6 file:// Browser QA FAILED:\n{json.dumps(report, indent=2, ensure_ascii=False)}")
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--t6-repo", type=Path, default=Path("/home/antigravity/starfire_t6"))
    args = ap.parse_args()
    print(json.dumps(run_qa(args.t6_repo), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
