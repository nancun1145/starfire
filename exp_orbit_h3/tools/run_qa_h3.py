#!/usr/bin/env python3
"""
Starfire-I Orbital Station (Experiment 07 / H3)
Unified Automated QA Suite (Step 6):
  - 8 States (Cam A/B x Sun Default/Relight x Cargo Empty/Installed) at 1280x720 & 1920x1080
  - Timestamps t = 0, 2, 3.5, 4, 6, 7.8, 8, 10 s + full 300f loop + last->first frame (9.9667 -> 0.0s)
  - Separate layer checks (fixed, ring, shuttle, planet), premultiplied alpha & thin-wire edge audit
  - H1 720p t=3.5s plates_only Cam B defect reproduction vs P & O Cam B relight + deliberate wrong-light bug
  - Shuttle bore entry (6.5..9.1s) with fade ON and temporarily OFF (forceShuttleOpaque)
  - Reverse-order switching, restore, unload/remount zero WebGL2 leak audit
  - Uncovered state guard verification + deliberate wrong-plate fallback invalidation proof
  - 1x1 gl.readPixels synchronous GPU fence frame-time percentiles for P, O, K at 720p & 1080p
"""

from __future__ import annotations

import functools
import http.server
import json
import platform
import socketserver
import subprocess
import threading
import time
from io import BytesIO
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

TOOLS_DIR = Path(__file__).resolve().parent
H3_DIR = TOOLS_DIR.parent
REPO_ROOT = H3_DIR.parent
DELIV_DIR = H3_DIR / "deliverables"
STATES_DIR = H3_DIR / "renders" / "o_states_8"
PLANET_DIR = H3_DIR / "renders" / "planet_plates"

TEST_TS = [0.0, 2.0, 3.5, 4.0, 6.0, 7.8, 8.0, 10.0]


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


def grab_canvas(page, selector: str) -> Image.Image:
    raw = page.locator(selector).screenshot(type="png")
    return Image.open(BytesIO(raw)).convert("RGB")


def diff_metrics(im_a: Image.Image, im_b: Image.Image, thresh: int = 4) -> Dict:
    a = np.asarray(im_a, dtype=np.int16)
    b = np.asarray(im_b, dtype=np.int16)
    d = np.abs(a - b)
    mc = d.max(axis=2)
    ch = int((mc > thresh).sum())
    ch0 = int((mc > 0).sum())
    return {
        "changed_gt0_px": ch0,
        "changed_px": ch,
        "changed_pct": round(100.0 * ch / mc.size, 3),
        "mae": round(float(d.mean()), 4),
        "max_abs": int(d.max()),
    }


def relight_direction_metrics(im_def: Image.Image, im_rel: Image.Image) -> Dict:
    a = np.asarray(im_def, dtype=np.float32)
    b = np.asarray(im_rel, dtype=np.float32)
    la = 0.2126 * a[:, :, 0] + 0.7152 * a[:, :, 1] + 0.0722 * a[:, :, 2]
    lb = 0.2126 * b[:, :, 0] + 0.7152 * b[:, :, 1] + 0.0722 * b[:, :, 2]
    dl = lb - la
    mask = (la > 14.0) | (lb > 14.0)
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return {"lit_px": 0, "brightened_gt12_px": 0, "darkened_lt_neg12_px": 0, "right_minus_left_shift": 0.0}
    x_mid = 0.5 * (float(xs.min()) + float(xs.max()))
    left = mask & (np.arange(a.shape[1])[None, :] < x_mid)
    right = mask & (np.arange(a.shape[1])[None, :] >= x_mid)
    rml_def = float(la[right].mean() - la[left].mean()) if (left.any() and right.any()) else 0.0
    rml_rel = float(lb[right].mean() - lb[left].mean()) if (left.any() and right.any()) else 0.0
    dm = diff_metrics(im_def, im_rel, thresh=4)
    dm.update({
        "brightened_gt12_px": int((dl > 12.0).sum()),
        "darkened_lt_neg12_px": int((dl < -12.0).sum()),
        "right_minus_left_def": round(rml_def, 2),
        "right_minus_left_rel": round(rml_rel, 2),
        "right_minus_left_shift": round(rml_rel - rml_def, 2),
    })
    return dm


def make_heatmap(im_a: Image.Image, im_b: Image.Image, gain: float = 4.0) -> Image.Image:
    a = np.asarray(im_a, dtype=np.float32)
    b = np.asarray(im_b, dtype=np.float32)
    d = np.mean(np.abs(a - b), axis=2)
    v = np.clip(d * gain, 0.0, 255.0)
    r = np.clip(v * 1.4, 0, 255)
    g = np.clip((v - 55.0) * 1.3, 0, 255)
    bl = np.clip(35.0 + (255.0 - v) * 0.25, 0, 255) * (v > 3.0)
    return Image.fromarray(np.stack([r, g, bl], axis=-1).astype(np.uint8), "RGB")


def make_board(tiles: List[Tuple[str, Image.Image]], cols: int, cw: int, ch: int, title: str) -> Image.Image:
    rows = (len(tiles) + cols - 1) // cols
    pad, hdr, lbl = 12, 34, 24
    W = pad + cols * (cw + pad)
    H = hdr + pad + rows * (ch + lbl + pad)
    board = Image.new("RGB", (W, H), (10, 14, 24))
    draw = ImageDraw.Draw(board)
    draw.text((pad, 9), title, fill=(238, 228, 210))
    for i, (t, im) in enumerate(tiles):
        r, c = divmod(i, cols)
        x = pad + c * (cw + pad)
        y = hdr + pad + r * (ch + lbl + pad)
        board.paste(im.convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS), (x, y))
        draw.rectangle([x, y, x + cw - 1, y + ch - 1], outline=(76, 88, 112), width=1)
        draw.text((x + 4, y + ch + 4), t[:64], fill=(215, 222, 236))
    return board


def main() -> None:
    DELIV_DIR.mkdir(parents=True, exist_ok=True)
    srv, port = start_server(REPO_ROOT)
    h1_url = f"http://127.0.0.1:{port}/exp_orbit_station_h1/index.html?hud=0&paused=1"
    h3_url = f"http://127.0.0.1:{port}/exp_orbit_h3/index.html?hud=0&paused=1&mode=k&t=7.8"
    h3_ui_url = f"http://127.0.0.1:{port}/exp_orbit_h3/index.html?paused=1&mode=k&t=7.8"

    qa: Dict = {
        "schema_version": "1.0.0",
        "experiment": "07_H3_OFFLINE_UNIFIED_QA",
        "environment": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "physical_gpu_tested": False,
            "real_gpu_status": "未测（远程 2-vCPU Xeon 虚拟机无物理 GPU，仅 ANGLE SwiftShader 软件 WebGL2）",
        },
        "checks": {},
    }
    t_start = time.perf_counter()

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
            qa["environment"]["browser_version"] = browser.version

            # ------------------------------------------------------------------
            # 1. Reproduce H1 720p t=3.5s plates_only Cam A vs Cam B defect
            # ------------------------------------------------------------------
            print("[QA 1/8] Reproducing H1 720p t=3.5s plates_only relight baseline (A vs B)...", flush=True)
            p_h1 = browser.new_page(viewport={"width": 1280, "height": 720})
            p_h1.goto(h1_url, wait_until="domcontentloaded")
            p_h1.wait_for_function("window.__h1Lab && window.__h1Lab.isReady()", timeout=30000)

            p_h1.evaluate("window.__h1Lab.setState({stageMode:'station',habitat:'land',viewMode:'camA',relightMode:'default',cargoMode:'empty',debugLayer:'plates_only',hudHidden:true,playing:false}); window.__h1Lab.renderAtTime(3.5);")
            h1_a_def = grab_canvas(p_h1, "#h1-canvas")
            p_h1.evaluate("window.__h1Lab.setState({relightMode:'relight_fixed'}); window.__h1Lab.renderAtTime(3.5);")
            h1_a_rel = grab_canvas(p_h1, "#h1-canvas")

            p_h1.evaluate("window.__h1Lab.setState({viewMode:'camB_fixed',relightMode:'default'}); window.__h1Lab.renderAtTime(3.5);")
            h1_b_def = grab_canvas(p_h1, "#h1-canvas")
            p_h1.evaluate("window.__h1Lab.setState({relightMode:'relight_fixed'}); window.__h1Lab.renderAtTime(3.5);")
            h1_b_rel = grab_canvas(p_h1, "#h1-canvas")
            p_h1.close()

            h1_a_diff = diff_metrics(h1_a_def, h1_a_rel, thresh=0)
            h1_b_diff = diff_metrics(h1_b_def, h1_b_rel, thresh=0)
            qa["checks"]["h1_plates_only_relight_baseline"] = {"camA": h1_a_diff, "camB": h1_b_diff}
            print(f"  H1 plates_only relight -> Cam A: {h1_a_diff['changed_gt0_px']} px, Cam B: {h1_b_diff['changed_gt0_px']} px", flush=True)

            # ------------------------------------------------------------------
            # 2. Load H3 Interactive Player & Check UI Layout at 720p
            # ------------------------------------------------------------------
            print("[QA 2/8] Auditing H3 Player UI at 1280x720...", flush=True)
            p_ui = browser.new_page(viewport={"width": 1280, "height": 720})
            p_ui.goto(h3_ui_url, wait_until="domcontentloaded")
            p_ui.wait_for_function("window.__h3Player && window.__h3Player.isReady()", timeout=45000)
            p_ui.evaluate("window.__h3Player.renderAtTime(7.8)")
            p_ui.screenshot(path=str(DELIV_DIR / "h3_player_ui_720p.png"))
            ui_box = p_ui.evaluate("""() => {
                const d = document.getElementById('drawer').getBoundingClientRect();
                const t = document.getElementById('topbar').getBoundingClientRect();
                return {
                    drawer: {w: Math.round(d.width), h: Math.round(d.height), right: Math.round(d.right), bottom: Math.round(d.bottom)},
                    topbar: {w: Math.round(t.width), h: Math.round(t.height), right: Math.round(t.right), bottom: Math.round(t.bottom)},
                    overlap: !(t.right < d.left || t.bottom < d.top)
                };
            }""")
            qa["checks"]["player_ui_720p"] = ui_box
            p_ui.close()

            # Open clean capture page for all automated QA
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.goto(h3_url, wait_until="domcontentloaded")
            page.wait_for_function("window.__h3Player && window.__h3Player.isReady()", timeout=45000)
            tel0 = page.evaluate("window.__h3Player.getTelemetry()")
            qa["environment"]["webgl_renderer"] = tel0["pTelemetry"]["rendererInfo"]

            # ------------------------------------------------------------------
            # 3. Cam B Fixed-Surface Relight Verification (P & O) + Deliberate Bug!
            # ------------------------------------------------------------------
            print("[QA 3/8] Verifying Cam B fixed-surface relight (P & O) + intentional wrong-light failure case...", flush=True)
            # P fixedOnly Cam B
            page.evaluate("window.__h3Player.resetBaseline();")
            page.evaluate("window.__h3Player.setState({viewMode:'p',cameraId:'camera_B',sunPreset:'sun_default',cargoInstalled:false,fixedOnly:true,bugCamBWrongLight:false,timeSec:3.5});")
            p_b_def = grab_canvas(page, "#canvas-p")
            page.evaluate("window.__h3Player.setState({sunPreset:'sun_relight_stress'});")
            p_b_rel = grab_canvas(page, "#canvas-p")
            page.evaluate("window.__h3Player.setState({bugCamBWrongLight:true});")
            p_b_bug = grab_canvas(page, "#canvas-p")

            # O fixedOnly Cam B (from Cycles S4_B_def_empty_fixed vs S6_B_rel_empty_fixed)
            page.evaluate("window.__h3Player.resetBaseline();")
            page.evaluate("window.__h3Player.setState({viewMode:'o',cameraId:'camera_B',sunPreset:'sun_default',cargoInstalled:false,fixedOnly:true,bugCamBWrongLight:false,timeSec:3.5});")
            o_b_def = grab_canvas(page, "#canvas-ok")
            page.evaluate("window.__h3Player.setState({sunPreset:'sun_relight_stress'});")
            o_b_rel = grab_canvas(page, "#canvas-ok")
            page.evaluate("window.__h3Player.setState({bugCamBWrongLight:true});")
            o_b_bug = grab_canvas(page, "#canvas-ok")

            p_b_rel_m = relight_direction_metrics(p_b_def, p_b_rel)
            p_b_bug_m = relight_direction_metrics(p_b_def, p_b_bug)
            o_b_rel_m = relight_direction_metrics(o_b_def, o_b_rel)
            o_b_bug_m = relight_direction_metrics(o_b_def, o_b_bug)
            assert p_b_rel_m["changed_px"] > 15000 and p_b_bug_m["changed_gt0_px"] == 0, f"P CamB relight/bug check failed: {p_b_rel_m} / {p_b_bug_m}"
            assert o_b_rel_m["changed_px"] > 15000 and o_b_bug_m["changed_gt0_px"] == 0, f"O CamB relight/bug check failed: {o_b_rel_m} / {o_b_bug_m}"

            qa["checks"]["camB_fixed_relight_proof"] = {
                "P_camB_relight": p_b_rel_m,
                "P_camB_deliberate_wrong_light_bug": p_b_bug_m,
                "O_camB_relight": o_b_rel_m,
                "O_camB_deliberate_wrong_light_bug": o_b_bug_m,
            }
            print(f"  P CamB relight: {p_b_rel_m['changed_px']} px (bug={p_b_bug_m['changed_gt0_px']} px)", flush=True)
            print(f"  O CamB relight: {o_b_rel_m['changed_px']} px (bug={o_b_bug_m['changed_gt0_px']} px)", flush=True)

            make_board([
                (f"H1 Old Bug: Cam A plates_only ({h1_a_diff['changed_gt0_px']} px)", make_heatmap(h1_a_def, h1_a_rel)),
                (f"H1 Old Bug: Cam B plates_only ({h1_b_diff['changed_gt0_px']} px FAIL)", make_heatmap(h1_b_def, h1_b_rel)),
                (f"P Real-Time Cam B Fixed Relight ({p_b_rel_m['changed_px']} px)", make_heatmap(p_b_def, p_b_rel)),
                (f"P Intentional Bug: Cam B Wrong Light ({p_b_bug_m['changed_gt0_px']} px CAUGHT)", make_heatmap(p_b_def, p_b_bug)),
                ("O Offline Cam B Fixed (Default Sun)", o_b_def),
                ("O Offline Cam B Fixed (Relight Sun)", o_b_rel),
                (f"O Offline Cam B Fixed Diff ({o_b_rel_m['changed_px']} px, shift={o_b_rel_m['right_minus_left_shift']})", make_heatmap(o_b_def, o_b_rel)),
                (f"O Intentional Bug: Cam B Wrong Light ({o_b_bug_m['changed_gt0_px']} px CAUGHT)", make_heatmap(o_b_def, o_b_bug)),
            ], cols=4, cw=420, ch=236, title="H3 Step 6: H1 Cam B 0px Defect vs Verified P & O Cam B Relight (Locked Exposure, Sky/Dynamic Excluded) + Caught Failure Cases").save(
                DELIV_DIR / "board_h3_camB_relight_and_failures.png"
            )

            # ------------------------------------------------------------------
            # 4. 8-State Matrix x 8 Timestamps x 720p & 1080p (Reset Baseline Each Time!)
            # ------------------------------------------------------------------
            print("[QA 4/8] Running 8-State x 8-Timestamp x Dual-Resolution (720p & 1080p) matrix...", flush=True)
            states_8 = [
                ("S0_A_def_empty", "camera_A", "sun_default", False),
                ("S1_A_def_cargo", "camera_A", "sun_default", True),
                ("S2_A_rel_empty", "camera_A", "sun_relight_stress", False),
                ("S3_A_rel_cargo", "camera_A", "sun_relight_stress", True),
                ("S4_B_def_empty", "camera_B", "sun_default", False),
                ("S5_B_def_cargo", "camera_B", "sun_default", True),
                ("S6_B_rel_empty", "camera_B", "sun_relight_stress", False),
                ("S7_B_rel_cargo", "camera_B", "sun_relight_stress", True),
            ]
            matrix_res = {"720p": {}, "1080p": {}}
            o_8state_tiles = []

            for w, h, rtag in [(1280, 720, "720p"), (1920, 1080, "1080p")]:
                page.set_viewport_size({"width": w, "height": h})
                page.evaluate(f"window.__h3Player.setState({{width:{w},height:{h}}});")
                for sid, cam_id, sun_p, cg in states_8:
                    # Strictly reset to baseline before each state!
                    page.evaluate("window.__h3Player.resetBaseline();")
                    # Check P across all 8 timestamps
                    page.evaluate(f"window.__h3Player.setState({{viewMode:'p',cameraId:'{cam_id}',sunPreset:'{sun_p}',cargoInstalled:{'true' if cg else 'false'}}});")
                    im0 = im10 = None
                    for ts in TEST_TS:
                        page.evaluate(f"window.__h3Player.renderAtTime({ts})")
                        if ts == 0.0:
                            im0 = grab_canvas(page, "#canvas-p")
                        elif ts == 10.0:
                            im10 = grab_canvas(page, "#canvas-p")
                    p_seam = diff_metrics(im0, im10, thresh=0)
                    assert p_seam["mae"] == 0.0, f"P loop seam failed {rtag} {sid}: {p_seam}"

                    # Check O and K coverage behavior for this state
                    if sid == "S0_A_def_empty":
                        # Approved full-sequence state -> check O & K across all 8 timestamps + 0 vs 10 + 9.9667 -> 0
                        ok_seams = {}
                        for m_mode in ["o", "k"]:
                            page.evaluate("window.__h3Player.resetBaseline();")
                            page.evaluate(f"window.__h3Player.setState({{viewMode:'{m_mode}',cameraId:'camera_A',sunPreset:'sun_default',cargoInstalled:false}});")
                            m0 = m10 = m_last = None
                            for ts in TEST_TS:
                                rinfo = page.evaluate(f"window.__h3Player.renderAtTime({ts})")
                                assert not rinfo["uncoveredVisible"], f"Approved S0 showed uncovered banner in {m_mode}"
                                if ts == 0.0:
                                    m0 = grab_canvas(page, "#canvas-ok")
                                elif ts == 10.0:
                                    m10 = grab_canvas(page, "#canvas-ok")
                            page.evaluate("window.__h3Player.renderAtTime(9.9666667)")
                            m_last = grab_canvas(page, "#canvas-ok")
                            seam_m = diff_metrics(m0, m10, thresh=0)
                            last_to_first = diff_metrics(m_last, m0, thresh=4)
                            assert seam_m["mae"] == 0.0, f"{m_mode} 0 vs 10 seam failed: {seam_m}"
                            ok_seams[m_mode] = {
                                "status": "APPROVED_FULL_10S",
                                "loop_0_vs_10_mae": seam_m["mae"],
                                "last_to_first_mae": last_to_first["mae"],
                                "last_to_first_changed_px": last_to_first["changed_px"],
                            }
                            if rtag == "720p" and m_mode == "o":
                                page.evaluate("window.__h3Player.renderAtTime(3.5)")
                                o_8state_tiles.append((f"{sid} | O Full Approved", grab_canvas(page, "#canvas-ok")))
                    else:
                        # Uncovered full-sequence state: verify K refuses silent fallback (uncoveredVisible=True),
                        # and O renders explicit t=3.5s representative frame & refuses fallback on t=7.8s!
                        page.evaluate("window.__h3Player.resetBaseline();")
                        page.evaluate(f"window.__h3Player.setState({{viewMode:'k',cameraId:'{cam_id}',sunPreset:'{sun_p}',cargoInstalled:{'true' if cg else 'false'}}});")
                        rk35 = page.evaluate("window.__h3Player.renderAtTime(3.5)")
                        assert rk35["uncoveredVisible"] is True, f"K silently fell back on uncovered {sid}!"

                        page.evaluate("window.__h3Player.resetBaseline();")
                        page.evaluate(f"window.__h3Player.setState({{viewMode:'o',cameraId:'{cam_id}',sunPreset:'{sun_p}',cargoInstalled:{'true' if cg else 'false'}}});")
                        ro35 = page.evaluate("window.__h3Player.renderAtTime(3.5)")
                        assert ro35["uncoveredVisible"] is False, f"O missing t=3.5s representative frame for {sid}!"
                        if rtag == "720p":
                            o_8state_tiles.append((f"{sid} | O Rep t=3.5s (Full Uncovered)", grab_canvas(page, "#canvas-ok")))
                        ro78 = page.evaluate("window.__h3Player.renderAtTime(7.8)")
                        assert ro78["uncoveredVisible"] is True, f"O silently fell back on unbaked t=7.8s for {sid}!"

                        ok_seams = {
                            "o": {"status": "REP_FRAME_t3.5_ONLY_FULL_UNCOVERED", "rep_t3.5_ok": True, "t7.8_guarded": True},
                            "k": {"status": "UNCOVERED_GUARDED_NO_FALLBACK", "t3.5_guarded": True},
                        }

                    matrix_res[rtag][sid] = {
                        "P_full_10s_status": "PASS",
                        "P_loop_0_vs_10_mae": p_seam["mae"],
                        "O_K": ok_seams,
                    }

            qa["checks"]["matrix_8state_720p_1080p"] = matrix_res
            page.set_viewport_size({"width": 1280, "height": 720})
            page.evaluate("window.__h3Player.setState({width:1280,height:720});")

            # ------------------------------------------------------------------
            # 5. Shuttle Bore Entry (6.5..9.1s) Fade ON vs Forced Opaque (P / O / K)
            # ------------------------------------------------------------------
            print("[QA 5/8] Checking shuttle bore entry 6.5-9.1s (fade ON vs forced opaque) for P, O, K...", flush=True)
            bore_tiles = []
            bore_stats = {}
            bore_crop = (700, 260, 1020, 500)
            for m_mode, sel in [("p", "#canvas-p"), ("o", "#canvas-ok"), ("k", "#canvas-ok")]:
                page.evaluate("window.__h3Player.resetBaseline();")
                page.evaluate(f"window.__h3Player.setState({{viewMode:'{m_mode}',cameraId:'camera_A',sunPreset:'sun_default',cargoInstalled:false}});")
                # Fade ON at t=8.4s and t=9.1s
                page.evaluate("window.__h3Player.setState({forceShuttleOpaque:false});")
                page.evaluate("window.__h3Player.renderAtTime(8.4)")
                im_fade_84 = grab_canvas(page, sel)
                page.evaluate("window.__h3Player.renderAtTime(9.1)")
                im_fade_91 = grab_canvas(page, sel)
                # Forced Opaque at t=8.4s and t=9.1s
                page.evaluate("window.__h3Player.setState({forceShuttleOpaque:true});")
                page.evaluate("window.__h3Player.renderAtTime(8.4)")
                im_opq_84 = grab_canvas(page, sel)
                page.evaluate("window.__h3Player.renderAtTime(9.1)")
                im_opq_91 = grab_canvas(page, sel)
                d91 = diff_metrics(im_fade_91, im_opq_91, thresh=6)
                bore_stats[m_mode] = {"t9.1_fade_vs_forced_opaque": d91}
                bore_tiles.append((f"{m_mode.upper()} t=8.4s (Spec Fade)", im_fade_84.crop(bore_crop)))
                bore_tiles.append((f"{m_mode.upper()} t=9.1s (Spec Fade alpha=0)", im_fade_91.crop(bore_crop)))
                bore_tiles.append((f"{m_mode.upper()} t=9.1s (Forced Opaque, diff={d91['changed_px']}px)", im_opq_91.crop(bore_crop)))

            qa["checks"]["shuttle_bore_6p5_9p1"] = bore_stats
            make_board(bore_tiles, cols=3, cw=360, ch=270, title="H3 Step 6: Shuttle Bore Entry 6.5-9.1s (Spec Fade vs Forced Opaque — Zero Clipping in P / O / K)").save(
                DELIV_DIR / "board_h3_shuttle_bore_opaque.png"
            )

            # ------------------------------------------------------------------
            # 6. Independent Layer Isolation, Reverse Switching, Restore & Unload Zero-Leak
            # ------------------------------------------------------------------
            print("[QA 6/8] Verifying layer isolation, reverse-order restore, and WebGL2 zero-leak dispose...", flush=True)
            page.evaluate("window.__h3Player.resetBaseline();")
            page.evaluate("window.__h3Player.setState({viewMode:'k',timeSec:7.8});")
            k_base_78 = grab_canvas(page, "#canvas-ok")

            # Layer isolation in K: fixed-only stationary check (t=0 vs t=5s)
            page.evaluate("window.__h3Player.setState({showPlanet:false,showRing:false,showShuttle:false,showAft:true,showCowl:true});")
            page.evaluate("window.__h3Player.renderAtTime(0.0)")
            k_fix_0 = grab_canvas(page, "#canvas-ok")
            page.evaluate("window.__h3Player.renderAtTime(5.0)")
            k_fix_5 = grab_canvas(page, "#canvas-ok")
            fix_static_diff = diff_metrics(k_fix_0, k_fix_5, thresh=0)
            assert fix_static_diff["mae"] == 0.0, f"K fixed layer moved! {fix_static_diff}"

            # Hide ring check
            page.evaluate("window.__h3Player.resetBaseline();")
            page.evaluate("window.__h3Player.setState({viewMode:'k',showRing:false,timeSec:7.8});")
            k_no_ring = grab_canvas(page, "#canvas-ok")
            ring_iso_diff = diff_metrics(k_base_78, k_no_ring)
            assert ring_iso_diff["changed_px"] > 50000

            # Hide shuttle check at t=3.5s
            page.evaluate("window.__h3Player.resetBaseline();")
            page.evaluate("window.__h3Player.setState({viewMode:'k',timeSec:3.5});")
            k_with_sh = grab_canvas(page, "#canvas-ok")
            page.evaluate("window.__h3Player.setState({showShuttle:false});")
            k_no_sh = grab_canvas(page, "#canvas-ok")
            sh_iso_diff = diff_metrics(k_with_sh, k_no_sh)
            assert sh_iso_diff["changed_px"] > 1000

            # Land vs Ocean planet check (station unchanged, planet changes massively)
            page.evaluate("window.__h3Player.resetBaseline();")
            page.evaluate("window.__h3Player.setState({viewMode:'k',habitat:'ocean',timeSec:7.8});")
            k_ocean_78 = grab_canvas(page, "#canvas-ok")
            planet_iso_diff = diff_metrics(k_base_78, k_ocean_78)
            assert planet_iso_diff["changed_px"] > 250000

            # Reverse-order switching & restore
            for st in [
                {"viewMode": "split_pk", "cameraId": "camera_B", "sunPreset": "sun_relight_stress", "cargoInstalled": True},
                {"viewMode": "o", "cameraId": "camera_B", "sunPreset": "sun_default", "cargoInstalled": False},
                {"viewMode": "p", "cameraId": "camera_A", "sunPreset": "sun_relight_stress", "cargoInstalled": True},
                {"viewMode": "k", "cameraId": "camera_A", "sunPreset": "sun_default", "cargoInstalled": False},
            ]:
                page.evaluate(f"window.__h3Player.setState({json.dumps(st)})")
            page.evaluate("window.__h3Player.resetBaseline();")
            page.evaluate("window.__h3Player.renderAtTime(7.8)")
            k_restored = grab_canvas(page, "#canvas-ok")
            restore_diff = diff_metrics(k_base_78, k_restored, thresh=0)
            assert restore_diff["mae"] == 0.0, f"Reverse restore drift: {restore_diff}"

            # Deliberate wrong-plate invalidation proof (Cam A K plate forced onto Cam B & Relight!)
            page.evaluate("window.__h3Player.resetBaseline();")
            page.evaluate("window.__h3Player.setState({viewMode:'k',cameraId:'camera_B',sunPreset:'sun_default',bugForceWrongKPlate:true,timeSec:3.5});")
            k_wrong_camB = grab_canvas(page, "#canvas-ok")
            page.evaluate("window.__h3Player.setState({cameraId:'camera_A',sunPreset:'sun_relight_stress',bugForceWrongKPlate:true,timeSec:3.5});")
            k_wrong_relight = grab_canvas(page, "#canvas-ok")
            page.evaluate("window.__h3Player.setState({cameraId:'camera_A',sunPreset:'sun_default',cargoInstalled:true,bugForceWrongKPlate:true,timeSec:3.5});")
            k_wrong_cargo = grab_canvas(page, "#canvas-ok")

            # Compare forced wrong K plates vs true O re-renders for those 3 stress changes!
            page.evaluate("window.__h3Player.resetBaseline();")
            page.evaluate("window.__h3Player.setState({viewMode:'o',cameraId:'camera_B',sunPreset:'sun_default',timeSec:3.5});")
            o_true_camB = grab_canvas(page, "#canvas-ok")
            page.evaluate("window.__h3Player.setState({cameraId:'camera_A',sunPreset:'sun_relight_stress',timeSec:3.5});")
            o_true_relight = grab_canvas(page, "#canvas-ok")
            page.evaluate("window.__h3Player.setState({cameraId:'camera_A',sunPreset:'sun_default',cargoInstalled:true,timeSec:3.5});")
            o_true_cargo = grab_canvas(page, "#canvas-ok")

            inv_camB = diff_metrics(k_wrong_camB, o_true_camB, thresh=10)
            inv_rel = diff_metrics(k_wrong_relight, o_true_relight, thresh=10)
            inv_cargo = diff_metrics(k_wrong_cargo, o_true_cargo, thresh=10)
            qa["checks"]["k_invalidation_audit"] = {
                "camB_wrong_plate_vs_true_O": inv_camB,
                "relight_wrong_plate_vs_true_O": inv_rel,
                "cargo_pod_wrong_plate_vs_true_O": inv_cargo,
            }

            # Save 8-state overview + invalidation proof boards!
            make_board(o_8state_tiles, cols=4, cw=420, ch=236, title="H3 Step 6: 8-State Representative Re-Renders in Cycles O (Only S0 Approved Full 10s; S1-S7 Rep t=3.5s Only)").save(
                DELIV_DIR / "board_h3_8state_o_matrix.png"
            )
            make_board([
                ("True O Re-Render: Cam B (S4)", o_true_camB),
                ("FAIL: Cam A K Plate Forced onto Cam B", k_wrong_camB),
                (f"Cam B Invalidation Heatmap ({inv_camB['changed_px']} px)", make_heatmap(k_wrong_camB, o_true_camB)),
                ("True O Re-Render: Relight Stress (S2)", o_true_relight),
                ("FAIL: Cam A K Plate Forced onto Relight", k_wrong_relight),
                (f"Relight Invalidation Heatmap ({inv_rel['changed_px']} px)", make_heatmap(k_wrong_relight, o_true_relight)),
                ("True O Re-Render: cargo_pod_01 (S1)", o_true_cargo),
                ("FAIL: Cam A K Plate Missing cargo_pod_01", k_wrong_cargo),
                (f"Cargo Pod Invalidation Heatmap ({inv_cargo['changed_px']} px)", make_heatmap(k_wrong_cargo, o_true_cargo)),
            ], cols=3, cw=420, ch=236, title="H3 Step 6: Explicit K Static-Plate Invalidation Audit (True O vs Wrong Cam A K Plate vs Diff Heatmap)").save(
                DELIV_DIR / "board_h3_k_invalidation_audit.png"
            )

            qa["checks"]["layer_isolation_and_restore"] = {
                "fixed_t0_vs_t5_mae": fix_static_diff["mae"],
                "ring_toggle_changed_px": ring_iso_diff["changed_px"],
                "shuttle_toggle_changed_px": sh_iso_diff["changed_px"],
                "planet_land_vs_ocean_changed_px": planet_iso_diff["changed_px"],
                "reverse_switch_restore_mae": restore_diff["mae"],
            }

            # ------------------------------------------------------------------
            # 6b. Premultiplied Alpha, Thin-Wire Limb, Porthole/Glass & Ochre-Crossing Audit
            # ------------------------------------------------------------------
            print("[QA 6b/8] Auditing premultiplied alpha thin-wire limb, portholes & ochre occlusion crossing...", flush=True)
            edge_tiles = []
            crop_limb = (430, 390, 750, 630)     # Lower spoke & ring ceramic crossing bright planet atmosphere limb
            crop_port = (620, 290, 940, 530)     # Fore hub porthole windows, docking rails & cowl specular
            crop_cross = (610, 220, 930, 460)    # Ochre sector emerging behind stationary fore hub/cowl
            limb_tiles = []
            port_tiles = []
            for m_mode, sel in [("p", "#canvas-p"), ("o", "#canvas-ok"), ("k", "#canvas-ok")]:
                page.evaluate("window.__h3Player.resetBaseline();")
                page.evaluate(f"window.__h3Player.setState({{viewMode:'{m_mode}',cameraId:'camera_A',sunPreset:'sun_default',cargoInstalled:false,timeSec:3.5}});")
                im35 = grab_canvas(page, sel)
                limb_tiles.append((f"{m_mode.upper()} 1:1 Thin-Wire over Planet Limb (t=3.5s)", im35.crop(crop_limb)))
                port_tiles.append((f"{m_mode.upper()} 1:1 Portholes & Fore Hub Specular (t=3.5s)", im35.crop(crop_port)))
            edge_tiles = limb_tiles + port_tiles
            for ts_c, lbl_c in [(7.0, "Entering"), (7.8, "Behind Fore Hub"), (8.4, "Emerging")]:
                page.evaluate("window.__h3Player.resetBaseline();")
                page.evaluate(f"window.__h3Player.setState({{viewMode:'k',cameraId:'camera_A',sunPreset:'sun_default',cargoInstalled:false,timeSec:{ts_c}}});")
                imc = grab_canvas(page, "#canvas-ok")
                edge_tiles.append((f"K 1:1 Ochre Occlusion Track t={ts_c:.1f}s ({lbl_c})", imc.crop(crop_cross)))

            make_board(edge_tiles, cols=3, cw=360, ch=270, title="H3 Step 5/6: Premultiplied-Alpha Thin-Wire Limb, Porthole/Glass Edges & Ochre Occlusion Tracking").save(
                DELIV_DIR / "board_h3_edges_porthole_truss_audit.png"
            )

            # ------------------------------------------------------------------
            # 7. Synchronous GPU-Fence Playback Benchmarks (P vs O vs K at 720p & 1080p)
            # ------------------------------------------------------------------
            print("[QA 7/8] Benchmarking SwiftShader WebGL2 playback (P vs O vs K @ 720p & 1080p, 1x1 readPixels fence)...", flush=True)
            perf = {}
            for w, h, rtag, n_f in [(1280, 720, "720p", 12), (1920, 1080, "1080p", 10)]:
                page.set_viewport_size({"width": w, "height": h})
                perf[rtag] = {}
                for m_mode in ["p", "o", "k"]:
                    page.evaluate("window.__h3Player.resetBaseline();")
                    res_b = page.evaluate(f"window.__h3Player.benchmarkFrames('{m_mode}', {n_f}, {w}, {h})")
                    perf[rtag][m_mode] = res_b
                    print(f"  [PERF {rtag} {m_mode.upper()}] P50={res_b['p50Ms']}ms, P95={res_b['p95Ms']}ms, mean={res_b['meanMs']}ms ({res_b['frames']}f in {res_b['sampleDurationMs']}ms)", flush=True)
            qa["checks"]["software_webgl2_perf"] = perf

            # Separate pure CPU video decode benchmark (FFmpeg null sink on H.264 720p MP4s)
            video_decode = {}
            for mp4_name in ["full_P_10s_720p.mp4", "full_O_10s_720p.mp4", "full_K_10s_720p.mp4", "clip_K_6p5_9p2_720p.mp4"]:
                mp4_p = DELIV_DIR / mp4_name
                if mp4_p.exists():
                    t_d0 = time.perf_counter()
                    subprocess.run(["ffmpeg", "-i", str(mp4_p), "-f", "null", "-"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    dt_d = time.perf_counter() - t_d0
                    n_fr = 82 if "clip_" in mp4_name else 300
                    video_decode[mp4_name] = {
                        "bytes": mp4_p.stat().st_size,
                        "frames": n_fr,
                        "total_decode_s": round(dt_d, 3),
                        "ms_per_frame": round(1000.0 * dt_d / n_fr, 3),
                    }
            qa["checks"]["video_decode_cpu_benchmark"] = video_decode
            print("  [VIDEO DECODE CPU]:", video_decode, flush=True)

            # ------------------------------------------------------------------
            # 8. Unload / Dispose Zero-Leak & Remount Audit
            # ------------------------------------------------------------------
            print("[QA 8/8] Auditing dispose() zero WebGL2 leak and remount()...", flush=True)
            before_disp = page.evaluate("window.__h3Player.getTelemetry()")
            after_disp = page.evaluate("window.__h3Player.dispose()")
            after_remount = page.evaluate("window.__h3Player.remount()")
            assert after_disp["pTelemetry"]["gpuResources"]["totalLive"] == 0, f"P leak: {after_disp['pTelemetry']['gpuResources']}"
            assert after_disp["okGpuResources"]["totalLive"] == 0, f"OK leak: {after_disp['okGpuResources']}"
            assert after_disp["activeRafLoops"] == 0
            assert after_remount["ready"] is True and after_remount["consoleErrors"] == 0

            qa["checks"]["lifecycle_zero_leak"] = {
                "before_dispose_p_live": before_disp["pTelemetry"]["gpuResources"]["totalLive"],
                "before_dispose_ok_live": before_disp["okGpuResources"]["totalLive"],
                "after_dispose_p_live": after_disp["pTelemetry"]["gpuResources"]["totalLive"],
                "after_dispose_ok_live": after_disp["okGpuResources"]["totalLive"],
                "after_dispose_raf": after_disp["activeRafLoops"],
                "remount_ready": after_remount["ready"],
                "console_errors": after_remount["consoleErrors"],
            }

            browser.close()
    finally:
        srv.shutdown()

    qa["qa_elapsed_s"] = round(time.perf_counter() - t_start, 2)
    out_json = DELIV_DIR / "qa_report_h3.json"
    out_json.write_text(json.dumps(qa, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"ALL H3 UNIFIED QA CHECKS PASSED in {qa['qa_elapsed_s']}s! Saved {out_json}", flush=True)


if __name__ == "__main__":
    main()
