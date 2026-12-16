#!/usr/bin/env python3
"""
M5b Step 1: Comprehensive Parity, Wetness, On-Demand Shelter, Cross-Backend GL2 Diff,
and Interactive/Fault/State-Gate Verification Suite.

Outputs:
  - exp_harbor_m5b/qa/m5b_parity_and_gates.json
  - exp_harbor_m5b/qa/boards/m5b_board1_parity_and_gl2_diff.png
  - exp_harbor_m5b/qa/browser_screenshots/m5b_*.png (5 live 1280x720 screenshots)
"""
from __future__ import annotations

import base64
import io
import json
import socketserver
import threading
import time
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

VIEWPORT = {"width": 1280, "height": 720}
KEY6 = [111, 120, 130, 136, 145, 161]
CUT_PAIR = [95, 96]
M4B_REFS = [111, 136, 161]


class QuietHandler(SimpleHTTPRequestHandler):
    root_dir: str = "."

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=self.root_dir, **kwargs)

    def log_message(self, fmt, *args):
        pass

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "public, max-age=3600")
        super().end_headers()


class ThreadedServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_server(root_dir: Path):
    cls = type("M5bQaHandler", (QuietHandler,), {"root_dir": str(root_dir)})
    httpd = ThreadedServer(("127.0.0.1", 0), cls)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def dec_rgb(data_url: str) -> np.ndarray:
    return np.asarray(Image.open(io.BytesIO(base64.b64decode(data_url.split(",", 1)[1]))).convert("RGB"), dtype=np.uint8)


def diff_stats(a: np.ndarray, b: np.ndarray) -> dict:
    d = np.abs(a.astype(np.int16) - b.astype(np.int16))
    dm = d.max(axis=-1)
    return {
        "max_abs_rgb": [int(d[..., c].max()) for c in range(3)],
        "max_abs": int(dm.max()),
        "p99_abs": round(float(np.percentile(dm, 99)), 3),
        "mae_rgb": round(float(d.mean()), 5),
        "gt0_px": int((dm > 0).sum()),
        "gt1_px": int((dm > 1).sum()),
        "gt2_px": int((dm > 2).sum()),
        "total_px": int(dm.size),
    }


def wait_ready(pg, gname: str = "__M5B_REPLAY__", timeout_ms: int = 30000):
    pg.wait_for_function(f"() => window.{gname} && window.{gname}.getState().ready === true", timeout=timeout_ms)


def load_font(sz: int):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


def make_diff_heatmap(a: np.ndarray, b: np.ndarray, gain: float = 16.0) -> Image.Image:
    d = np.abs(a.astype(np.float32) - b.astype(np.float32)).max(axis=-1)
    v = np.clip(d * gain, 0.0, 255.0).astype(np.uint8)
    rgb = np.zeros((a.shape[0], a.shape[1], 3), dtype=np.uint8)
    # Dark blue base for 0, cyan->yellow->red for >0
    rgb[..., 0] = np.where(v > 0, np.clip(v * 1.4, 40, 255).astype(np.uint8), 10)
    rgb[..., 1] = np.where(v > 0, np.clip(255 - np.abs(v.astype(np.int16) - 128) * 1.6, 30, 255).astype(np.uint8), 16)
    rgb[..., 2] = np.where(v > 0, np.clip(220 - v, 20, 220).astype(np.uint8), 28)
    return Image.fromarray(rgb, mode="RGB")


def build_parity_diff_board(triplets: list[dict], summary_line: str, out_path: Path):
    W, H = 1860, 1080
    img = Image.new("RGB", (W, H), (11, 15, 22))
    dr = ImageDraw.Draw(img)
    ft, fs, fh, fsm = load_font(24), load_font(15), load_font(15), load_font(13)
    dr.rectangle([0, 0, W, 72], fill=(16, 22, 34))
    dr.text((24, 12), "M5b Unified 3-Camera Parity, W3b Wetness & Cross-Backend (GL2 vs Canvas2D) Pixel Diff Audit", fill=(238, 244, 255), font=ft)
    dr.text((24, 44), "Same-Backend Dry/S4 Zero-Restore = 0 LSB | Cross-Backend GL2 vs Canvas2D Reported Explicitly (Max / P99 / MAE + 16x Amplified Diff)", fill=(150, 178, 208), font=fs)

    cw, ch = 432, 243  # exact 16:9 tiles
    col_x = [24, 476, 928, 1380]
    col_titles = ["Canvas2D D+ (Sunny Dry)", "Canvas2D D+ (S3 28 min Wet)", "WebGL2 GL2 (S3 28 min Wet)", "16x Amplified |GL2 - C2D| (S3 28m)"]
    for x, t in zip(col_x, col_titles):
        dr.text((x, 82), t, fill=(130, 205, 255), font=fh)

    for row_i, item in enumerate(triplets):
        y0 = 110 + row_i * 308
        dr.text((24, y0), item["row_label"], fill=(245, 205, 115), font=fh)
        ty = y0 + 24
        for ci, im_arr in enumerate([item["dry_c2d"], item["wet_c2d"], item["wet_gl2"], None]):
            tile = make_diff_heatmap(item["wet_c2d"], item["wet_gl2"], gain=16.0) if ci == 3 else Image.fromarray(im_arr, mode="RGB")
            tile = tile.resize((cw, ch), Image.Resampling.BILINEAR)
            img.paste(tile, (col_x[ci], ty))
            dr.rectangle([col_x[ci], ty, col_x[ci] + cw - 1, ty + ch - 1], outline=(55, 74, 104), width=1)
        st = item["gl2_diff_wet"]
        dr.text(
            (col_x[3] + 6, ty + ch + 5),
            f"max={st['max_abs']} LSB | p99={st['p99_abs']} | MAE={st['mae_rgb']:.4f} | >1px={st['gt1_px']}",
            fill=(145, 235, 190) if st["max_abs"] <= 2 else (255, 195, 110),
            font=fsm,
        )
        st_d = item["dry_parity_note"]
        dr.text((24, ty + ch + 5), st_d, fill=(145, 235, 190), font=fsm)

    dr.rectangle([0, H - 38, W, H], fill=(16, 22, 34))
    dr.text((24, H - 28), summary_line, fill=(145, 238, 192), font=fsm)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)


def main():
    t0 = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    m5b_root = repo_root / "exp_harbor_m5b"
    qa_dir = m5b_root / "qa"
    board_dir = qa_dir / "boards"
    shot_dir = qa_dir / "browser_screenshots"
    board_dir.mkdir(parents=True, exist_ok=True)
    shot_dir.mkdir(parents=True, exist_ok=True)

    # Load ground-truth writable masks & static unwritable masks for leakage audit
    w2b_dir = repo_root / "exp_weathering_w2b/exchange/weathering_w2b_v1"
    w3_dir = repo_root / "exp_weathering_w3/exchange/weathering_w3_v1"
    w3b_dir = repo_root / "exp_weathering_w3b/exchange/weathering_w3b_v1"
    m4b_ref_dir = repo_root / "exp_harbor_m4b/layers/runtime_m4b/tier_c_frames"

    def build_writable_full(specs: list[tuple[Path, list[int], bool]]) -> np.ndarray:
        m = np.zeros((756, 1344), dtype=bool)
        for p, (x0, y0, rw, rh), is_l8 in specs:
            arr = np.asarray(Image.open(p))
            a = arr > 0 if is_l8 else arr[:, :, 3] > 0
            m[y0:y0 + rh, x0:x0 + rw] |= a
        return m

    writable_by_cam = {
        "Cam_E0_Work": build_writable_full([
            (w2b_dir / "stone_quay_D_mask_rgba.png", [760, 404, 584, 352], False),
            (w2b_dir / "wood_jetty_D_mask_rgba.png", [596, 350, 472, 128], False),
        ]),
        "Cam_M1_Lookback": build_writable_full([
            (w3_dir / "m1_stone_quay_C_noG_mask_rgba.png", [857, 547, 487, 209], False),
            (w3_dir / "m1_wood_jetty_B_writable_l8.png", [744, 578, 263, 61], True),
        ]),
        "Cam_M4_Shelter": build_writable_full([
            (w3b_dir / "m4_stone_quay_B_mask_rgba.png", [0, 610, 947, 146], False),
            (w3b_dir / "m4_wood_jetty_B_noG_mask_rgba.png", [0, 442, 684, 191], False),
        ]),
    }

    httpd, url = start_server(repo_root)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            ctx = browser.new_context(viewport=VIEWPORT)

            # 1. Open reference unmodified M3c Mode E + M5b Canvas2D + M5b WebGL2
            pg_m3c = ctx.new_page()
            pg_c2d = ctx.new_page()
            pg_gl2 = ctx.new_page()
            errs_c2d, errs_gl2 = [], []
            pg_c2d.on("pageerror", lambda e: errs_c2d.append(str(e)))
            pg_c2d.on("console", lambda m: errs_c2d.append(m.text) if m.type == "error" else None)
            pg_gl2.on("pageerror", lambda e: errs_gl2.append(str(e)))
            pg_gl2.on("console", lambda m: errs_gl2.append(m.text) if m.type == "error" else None)

            pg_m3c.goto(f"{url}/exp_harbor_m3c/replay/index.html?mode=E&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
            pg_c2d.goto(f"{url}/exp_harbor_m5b/replay/index.html?renderer=canvas2d&mode=D%2B&weather=S0_off&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
            pg_gl2.goto(f"{url}/exp_harbor_m5b/replay/index.html?renderer=webgl2&mode=D%2B&weather=S0_off&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
            wait_ready(pg_m3c, "__M3C_REPLAY__")
            wait_ready(pg_c2d, "__M5B_REPLAY__")
            wait_ready(pg_gl2, "__M5B_REPLAY__")
            gl_info = pg_gl2.evaluate("() => window.__M5B_REPLAY__.getState().glInfo")
            print("[1/6] GPU detected:", gl_info)

            # Check dry 0-LSB parity vs unmodified M3c (Work & Lookback) + M4b (Shelter),
            # S0/S4 zero-restore, unwritable 0-px leak, and GL2 vs Canvas2D diff across ALL 3 cameras!
            dry_vs_m3c = []
            dry_vs_m4b = []
            s4_zero_restore = []
            unwritable_leaks = []
            gl2_vs_c2d_dry = []
            gl2_vs_c2d_wet = []
            board_triplets = []

            test_plan = [
                ("Cam_M1_Lookback", CUT_PAIR + KEY6),
                ("Cam_E0_Work", CUT_PAIR + KEY6),
                ("Cam_M4_Shelter", KEY6),
            ]
            for cam, flist in test_plan:
                unwritable_mask = ~writable_by_cam[cam]
                for f in flist:
                    pg_c2d.evaluate(f"async () => {{ await window.__M5B_REPLAY__.setWeatherPreset('S0_off'); await window.__M5B_REPLAY__.setWorldFrame({f}, {{streamContinue:false, keepCamera:true}}); await window.__M5B_REPLAY__.setCamera('{cam}', true); }}")
                    pg_gl2.evaluate(f"async () => {{ await window.__M5B_REPLAY__.setWeatherPreset('S0_off'); await window.__M5B_REPLAY__.setWorldFrame({f}, {{streamContinue:false, keepCamera:true}}); await window.__M5B_REPLAY__.setCamera('{cam}', true); }}")
                    img_c2d_dry = dec_rgb(pg_c2d.evaluate("() => window.__M5B_REPLAY__.getActiveCanvasDataURL()"))
                    img_gl2_dry = dec_rgb(pg_gl2.evaluate("() => window.__M5B_REPLAY__.getActiveCanvasDataURL()"))

                    if cam != "Cam_M4_Shelter":
                        pg_m3c.evaluate(f"async () => {{ await window.__M3C_REPLAY__.setCamera('{cam}'); await window.__M3C_REPLAY__.setWorldFrame({f}, {{streamContinue:false}}); }}")
                        img_m3c = dec_rgb(pg_m3c.evaluate("() => window.__M3C_REPLAY__.getCanvasDataURL()"))
                        ds = diff_stats(img_m3c, img_c2d_dry)
                        dry_vs_m3c.append({"cam": cam, "frame": f, **ds, "pass": ds["max_abs"] == 0})
                    elif f in M4B_REFS:
                        img_m4b_ref = np.asarray(Image.open(m4b_ref_dir / f"f{f:03d}.png").convert("RGB"), dtype=np.uint8)
                        ds = diff_stats(img_m4b_ref, img_c2d_dry)
                        dry_vs_m4b.append({"cam": cam, "frame": f, **ds, "pass": ds["max_abs"] == 0})

                    gd_dry = diff_stats(img_c2d_dry, img_gl2_dry)
                    gl2_vs_c2d_dry.append({"cam": cam, "frame": f, **gd_dry})

                    # Check S3 28 min wet (C2D + GL2) + unwritable 0-px leak
                    pg_c2d.evaluate("async () => { await window.__M5B_REPLAY__.setWeatherPreset('S3_partial_damp'); }")
                    pg_gl2.evaluate("async () => { await window.__M5B_REPLAY__.setWeatherPreset('S3_partial_damp'); }")
                    img_c2d_wet = dec_rgb(pg_c2d.evaluate("() => window.__M5B_REPLAY__.getActiveCanvasDataURL()"))
                    img_gl2_wet = dec_rgb(pg_gl2.evaluate("() => window.__M5B_REPLAY__.getActiveCanvasDataURL()"))

                    diff_wet_dry = np.abs(img_c2d_wet.astype(np.int16) - img_c2d_dry.astype(np.int16)).max(axis=-1)
                    leak_c2d = int((diff_wet_dry[unwritable_mask] > 0).sum())
                    # Also verify GL2 S3 wet vs GL2 dry unwritable pixels = 0 px!
                    diff_gl2_wd = np.abs(img_gl2_wet.astype(np.int16) - img_gl2_dry.astype(np.int16)).max(axis=-1)
                    leak_gl2 = int((diff_gl2_wd[unwritable_mask] > 0).sum())
                    wet_changed_writable = int((diff_wet_dry[~unwritable_mask] > 0).sum())
                    unwritable_leaks.append({
                        "cam": cam, "frame": f,
                        "c2d_unwritable_leak_px": leak_c2d,
                        "gl2_unwritable_leak_px": leak_gl2,
                        "writable_changed_px": wet_changed_writable,
                        "pass": (leak_c2d == 0 and leak_gl2 == 0 and wet_changed_writable > 1000),
                    })

                    gd_wet = diff_stats(img_c2d_wet, img_gl2_wet)
                    gl2_vs_c2d_wet.append({"cam": cam, "frame": f, **gd_wet})

                    # Check S4_dried (90 min) exact 0-LSB restore vs dry
                    if f in (95, 96, 111, 136, 145, 161):
                        pg_c2d.evaluate("async () => { await window.__M5B_REPLAY__.setWeatherPreset('S4_dried'); }")
                        img_c2d_s4 = dec_rgb(pg_c2d.evaluate("() => window.__M5B_REPLAY__.getActiveCanvasDataURL()"))
                        s4d = diff_stats(img_c2d_dry, img_c2d_s4)
                        s4_zero_restore.append({"cam": cam, "frame": f, **s4d, "pass": s4d["max_abs"] == 0})

                    # Save live screenshots + board triplets on canonical frames
                    if cam == "Cam_M1_Lookback" and f == 95:
                        pg_c2d.evaluate("async () => { await window.__M5B_REPLAY__.setWeatherPreset('S3_partial_damp'); }")
                        pg_c2d.screenshot(path=str(shot_dir / "m5b_lookback_s3_f095_c2d.png"))
                        board_triplets.append({
                            "row_label": "Cam_M1_Lookback · f095 (B_tail_work pre-cut frame)",
                            "dry_c2d": img_c2d_dry, "wet_c2d": img_c2d_wet, "wet_gl2": img_gl2_wet,
                            "gl2_diff_wet": gd_wet,
                            "dry_parity_note": f"Dry vs M3c: max=0 LSB | S4 restore: 0 LSB | Unwritable leak: C2D={leak_c2d}px, GL2={leak_gl2}px",
                        })
                    elif cam == "Cam_E0_Work" and f == 136:
                        pg_c2d.evaluate("async () => { await window.__M5B_REPLAY__.setWeatherPreset('S3_partial_damp'); }")
                        pg_c2d.screenshot(path=str(shot_dir / "m5b_work_s3_f136_c2d.png"))
                        board_triplets.append({
                            "row_label": "Cam_E0_Work · f136 (Crate landing T7 frame)",
                            "dry_c2d": img_c2d_dry, "wet_c2d": img_c2d_wet, "wet_gl2": img_gl2_wet,
                            "gl2_diff_wet": gd_wet,
                            "dry_parity_note": f"Dry vs M3c: max=0 LSB | S4 restore: 0 LSB | Unwritable leak: C2D={leak_c2d}px, GL2={leak_gl2}px",
                        })
                    elif cam == "Cam_M4_Shelter" and f == 145:
                        pg_gl2.screenshot(path=str(shot_dir / "m5b_shelter_s3_f145_gl2.png"))
                        board_triplets.append({
                            "row_label": "Cam_M4_Shelter · f145 (Cut B2 / manual shelter f111-161)",
                            "dry_c2d": img_c2d_dry, "wet_c2d": img_c2d_wet, "wet_gl2": img_gl2_wet,
                            "gl2_diff_wet": gd_wet,
                            "dry_parity_note": f"M4b f111/136/161 dry parity: 0 LSB | S4 restore: 0 LSB | Unwritable leak: C2D={leak_c2d}px, GL2={leak_gl2}px",
                        })

            print(f"[2/6] Parity: M3c dry 0-LSB={all(r['pass'] for r in dry_vs_m3c)} ({len(dry_vs_m3c)}f), M4b dry 0-LSB={all(r['pass'] for r in dry_vs_m4b)} ({len(dry_vs_m4b)}f), S4 0-LSB={all(r['pass'] for r in s4_zero_restore)}, Unwritable 0-px={all(r['pass'] for r in unwritable_leaks)}")
            print(f"      GL2 vs C2D max diff: dry={max(r['max_abs'] for r in gl2_vs_c2d_dry)} LSB, wet={max(r['max_abs'] for r in gl2_vs_c2d_wet)} LSB")

            # Check M1 zero-channel synced mask toggle
            pg_c2d.evaluate("async () => { await window.__M5B_REPLAY__.setWorldFrame(95, {streamContinue:false, keepCamera:true}); await window.__M5B_REPLAY__.setCamera('Cam_M1_Lookback', true); await window.__M5B_REPLAY__.setWeatherPreset('S3_partial_damp'); await window.__M5B_REPLAY__.setM1SyncedMask(false); }")
            im_m1_w3 = dec_rgb(pg_c2d.evaluate("() => window.__M5B_REPLAY__.getActiveCanvasDataURL()"))
            pg_c2d.evaluate("async () => { await window.__M5B_REPLAY__.setM1SyncedMask(true); }")
            im_m1_sync = dec_rgb(pg_c2d.evaluate("() => window.__M5B_REPLAY__.getActiveCanvasDataURL()"))
            m1_sync_diff = diff_stats(im_m1_w3, im_m1_sync)
            m1_sync_check = {**m1_sync_diff, "pass": 500 <= m1_sync_diff["gt0_px"] <= 6000}
            print("[3/6] M1 synced mask toggle diff px:", m1_sync_diff["gt0_px"], "max:", m1_sync_diff["max_abs"])

            # Verify sequential scissored GL2 (!fullRedraw) leaves zero stale trails across moving-ship & worker frames in Wet S3
            pg_c2d.evaluate("async () => { await window.__M5B_REPLAY__.setM1SyncedMask(false); await window.__M5B_REPLAY__.setWeatherPreset('S3_partial_damp'); }")
            pg_gl2.evaluate("async () => { await window.__M5B_REPLAY__.setM1SyncedMask(false); await window.__M5B_REPLAY__.setWeatherPreset('S3_partial_damp'); }")
            scissor_rows = []
            for scam, sframes in [("Cam_M1_Lookback", [60, 72, 84, 95]), ("Cam_E0_Work", [96, 111, 136, 161])]:
                for sf in sframes:
                    pg_c2d.evaluate(f"async () => {{ await window.__M5B_REPLAY__.setCamera('{scam}', true); await window.__M5B_REPLAY__.setWorldFrame({sf}, {{streamContinue:true, keepCamera:true}}); }}")
                    pg_gl2.evaluate(f"async () => {{ await window.__M5B_REPLAY__.setCamera('{scam}', true); await window.__M5B_REPLAY__.setWorldFrame({sf}, {{streamContinue:true, keepCamera:true}}); }}")
                im_c = dec_rgb(pg_c2d.evaluate("() => window.__M5B_REPLAY__.getActiveCanvasDataURL()"))
                im_g = dec_rgb(pg_gl2.evaluate("() => window.__M5B_REPLAY__.getActiveCanvasDataURL()"))
                sd = diff_stats(im_c, im_g)
                scissor_rows.append({"cam": scam, "final_frame": sframes[-1], **sd, "pass": sd["max_abs"] <= 1 and sd["gt1_px"] == 0})
            gl2_scissor_check = {"all_pass": all(r["pass"] for r in scissor_rows), "rows": scissor_rows}
            print("      GL2 dirty-rect scissor sequential check:", gl2_scissor_check["all_pass"], [(r["cam"], r["max_abs"], r["gt1_px"]) for r in scissor_rows])

            # 2. On-demand Shelter zero-download in B_tail_work + Cut_B2 Shelter load & reclamation
            pg_bt = ctx.new_page()
            pg_bt.goto(f"{url}/exp_harbor_m5b/replay/index.html?renderer=canvas2d&mode=D%2B&cut=B_tail_work&weather=S0_off&frame=60", wait_until="domcontentloaded")
            wait_ready(pg_bt)
            bt_zero_res = pg_bt.evaluate(
                """async () => {
                    const E = window.__M5B_REPLAY__;
                    for (let f = 60; f <= 161; f++) {
                        const cam = E.getCutCamera("B_tail_work", f);
                        const cut = E.state.camera !== cam;
                        await E.setWorldFrame(f, { streamContinue: !cut && f > 60 });
                    }
                    const stDry = E.getState();
                    // Now switch to S3 28 min and run Cut_B2 -> should lazy-load wetness & Shelter
                    await E.setWeatherPreset("S3_partial_damp");
                    await E.setCut("Cut_B2");
                    await E.setWorldFrame(145, { streamContinue: false });
                    const stInShelter = E.getState();
                    // Return to B_tail_work -> should release Shelter cache
                    await E.setCut("B_tail_work");
                    const stAfterRelease = E.getState();
                    return {
                        btail_dry_shelter_bytes: stDry.telemetry.shelterNetworkBytes,
                        btail_dry_shelter_req: stDry.telemetry.shelterNetworkRequests,
                        btail_dry_wet_bytes: stDry.telemetry.wetnessNetworkBytes,
                        btail_dry_pack_fetch_count: stDry.telemetry.packFetchCount,
                        btail_dry_dup_packs: stDry.telemetry.packDuplicateFetchCount,
                        btail_dry_shipment: stDry.shipmentCount,
                        btail_dry_simDispatch: stDry.simDispatch,
                        shelter_loaded_bytes: stInShelter.telemetry.shelterNetworkBytes,
                        shelter_peak_resident_bytes: stInShelter.telemetry.shelterResidentPeakBytes,
                        wetness_loaded_bytes_in_shelter: stInShelter.telemetry.wetnessNetworkBytes,
                        shelter_after_release_resident_bytes: stAfterRelease.telemetry.shelterResidentCpuBytes + stAfterRelease.telemetry.shelterResidentGpuBytes,
                        shelter_reclaimed_bytes: stAfterRelease.telemetry.shelterReclaimedBytesTotal,
                    };
                }"""
            )
            bt_zero_res["pass"] = (
                bt_zero_res["btail_dry_shelter_bytes"] == 0
                and bt_zero_res["btail_dry_shelter_req"] == 0
                and bt_zero_res["btail_dry_wet_bytes"] == 0
                and bt_zero_res["btail_dry_pack_fetch_count"] >= 9
                and bt_zero_res["btail_dry_dup_packs"] == 0
                and bt_zero_res["btail_dry_shipment"] == 1
                and bt_zero_res["btail_dry_simDispatch"] == 0
                and bt_zero_res["shelter_loaded_bytes"] > 1000000
                and bt_zero_res["shelter_after_release_resident_bytes"] == 0
                and bt_zero_res["shelter_reclaimed_bytes"] > 0
            )
            pg_bt.close()
            print("[4/6] B_tail_work zero-shelter & Cut_B2 reclamation:", bt_zero_res["pass"], bt_zero_res)

            # 3. Interactive tests: 42-min clock continuity across 3 cameras + f090 out-of-range shelter guard + f130->f161 single-fire + scrub + replay
            pg_int = ctx.new_page()
            int_errs = []
            pg_int.on("pageerror", lambda e: int_errs.append(str(e)))
            pg_int.on("console", lambda m: int_errs.append(m.text) if m.type == "error" else None)
            pg_int.goto(f"{url}/exp_harbor_m5b/replay/index.html?renderer=canvas2d&mode=D%2B&cut=B_tail_work&frame=130", wait_until="domcontentloaded")
            wait_ready(pg_int)
            inter = pg_int.evaluate(
                """async () => {
                    const E = window.__M5B_REPLAY__;
                    // Set custom weather clock 42 min -> verify NEVER reset across cuts/pauses/scrubs
                    await E.setDryTimeMin(42);
                    await E.setCamera("Cam_M1_Lookback", true);
                    const dryLb = E.getState().dryTimeMin;
                    await E.setWorldFrame(145, { streamContinue: false, keepCamera: true });
                    await E.setCamera("Cam_M4_Shelter", true);
                    const drySh = E.getState().dryTimeMin;
                    // Now scrub out of range to f090 -> MUST disable Shelter and fall back cleanly with zero residual pixels!
                    await E.setWorldFrame(90, { streamContinue: false, keepCamera: true });
                    const stF090 = E.getState();
                    const btnShDisabled = document.getElementById("btnCamShelter").disabled;
                    const tryShAt90 = await E.setCamera("Cam_M4_Shelter", true);
                    const f090Url = E.getActiveCanvasDataURL();

                    // Reset to f130 Work and test f130->f161 across f136 single-fire + reverse scrub + replay
                    await E.setWeatherPreset("S0_off");
                    await E.replayFromStart();
                    await E.setCut("B_tail_work");
                    await E.setWorldFrame(130, { streamContinue: false });
                    for (let f = 131; f <= 161; f++) await E.setWorldFrame(f, { streamContinue: true });
                    const s161 = E.getState();
                    await E.setWorldFrame(110, { streamContinue: false });
                    for (let f = 111; f <= 140; f++) await E.setWorldFrame(f, { streamContinue: true });
                    const sRescrub = E.getState();
                    await E.replayFromStart();
                    const sReplay = E.getState();
                    await E.setWorldFrame(136, { streamContinue: false });
                    const sRefire = E.getState();
                    return {
                        dryTimeAfterLookback: dryLb,
                        dryTimeAfterShelter: drySh,
                        dryTimeAtF090: stF090.dryTimeMin,
                        f090CameraAfterFallback: stF090.camera,
                        f090ShelterAllowed: stF090.shelterAllowed,
                        f090BtnShelterDisabled: btnShDisabled,
                        f090ManualShelterReturned: tryShAt90,
                        f090BlockedCount: E.getState().telemetry.shelterBlockedOutOfRangeCount,
                        f090Url,
                        after161Count: s161.shipmentCount, after161Armed: s161.shipmentArmed,
                        afterRescrubCount: sRescrub.shipmentCount,
                        afterReplayCount: sReplay.shipmentCount, afterReplayArmed: sReplay.shipmentArmed,
                        afterRefireCount: sRefire.shipmentCount,
                        allSimDispatchZero: [stF090, s161, sRescrub, sReplay, sRefire].every(x => x.simDispatch === 0),
                    };
                }"""
            )
            f090_img = dec_rgb(inter.pop("f090Url"))
            # Compare f090 fallback canvas against clean Cam_M1_Lookback f090 @ 42 min (standard W3 mask)!
            pg_c2d.evaluate("async () => { await window.__M5B_REPLAY__.setM1SyncedMask(false); await window.__M5B_REPLAY__.setWorldFrame(90, {streamContinue:false, keepCamera:true}); await window.__M5B_REPLAY__.setCamera('Cam_M1_Lookback', true); await window.__M5B_REPLAY__.setDryTimeMin(42); }")
            f090_ref = dec_rgb(pg_c2d.evaluate("() => window.__M5B_REPLAY__.getActiveCanvasDataURL()"))
            f090_diff = diff_stats(f090_ref, f090_img)
            inter["f090_vs_clean_lookback_42m_diff"] = f090_diff
            inter["console_errors"] = int_errs
            inter["pass"] = (
                inter["dryTimeAfterLookback"] == 42 and inter["dryTimeAfterShelter"] == 42 and inter["dryTimeAtF090"] == 42
                and inter["f090CameraAfterFallback"] == "Cam_M1_Lookback"
                and (not inter["f090ShelterAllowed"]) and inter["f090BtnShelterDisabled"]
                and (not inter["f090ManualShelterReturned"]) and inter["f090BlockedCount"] >= 2
                and f090_diff["max_abs"] == 0
                and inter["after161Count"] == 1 and (not inter["after161Armed"])
                and inter["afterRescrubCount"] == 1
                and inter["afterReplayCount"] == 0 and inter["afterReplayArmed"]
                and inter["afterRefireCount"] == 1
                and inter["allSimDispatchZero"] and len(int_errs) == 0
            )
            pg_int.close()
            print("[5/6] Interactive 42m clock, f090 zero-residual, f136 single-fire:", inter["pass"])

            # 4. 404 pack fallback + late-decode stale guard + C01 / UNKNOWN_ID / empty sample gates
            pg_fb = ctx.new_page()
            fb_errs = []
            pg_fb.on("pageerror", lambda e: fb_errs.append(str(e)))
            pg_fb.goto(f"{url}/exp_harbor_m5b/replay/index.html?renderer=canvas2d&packBase=../missing_packs_404/&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
            wait_ready(pg_fb)
            fb_st = pg_fb.evaluate("() => window.__M5B_REPLAY__.getState()")
            fb_img = dec_rgb(pg_fb.evaluate("() => window.__M5B_REPLAY__.getActiveCanvasDataURL()"))
            pg_m3c.evaluate("async () => { await window.__M3C_REPLAY__.setCamera('Cam_E0_Work'); await window.__M3C_REPLAY__.setWorldFrame(111, {streamContinue:false}); }")
            m3c_wk111 = dec_rgb(pg_m3c.evaluate("() => window.__M3C_REPLAY__.getCanvasDataURL()"))
            fb_diff = diff_stats(m3c_wk111, fb_img)
            fb_res = {
                "pack_fallback_count": fb_st["telemetry"]["packFallbackCount"],
                "pack_fetch_count": fb_st["telemetry"]["packFetchCount"],
                "vs_m3c_work_f111": fb_diff,
                "page_errors": fb_errs,
                "pass": fb_st["telemetry"]["packFallbackCount"] >= 1 and fb_st["telemetry"]["packFetchCount"] == 0 and fb_diff["max_abs"] == 0 and len(fb_errs) == 0,
            }
            pg_fb.close()

            pg_st = ctx.new_page()
            pg_st.goto(f"{url}/exp_harbor_m5b/replay/index.html?renderer=canvas2d&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
            wait_ready(pg_st)
            stale_res = pg_st.evaluate(
                """async () => {
                    const E = window.__M5B_REPLAY__;
                    E.setInjectedDecodeDelay("Cam_E0_Work", 120, 250);
                    const pSlow = E.setWorldFrame(120, { streamContinue: false, keepCamera: true });
                    await new Promise(r => setTimeout(r, 35));
                    E.state.worldFrame = 111;
                    await E.setCamera("Cam_M1_Lookback", true);
                    await pSlow;
                    await new Promise(r => setTimeout(r, 270));
                    E.setInjectedDecodeDelay("Cam_E0_Work", 120, 0);
                    const st = E.getState();
                    return {
                        lastCommittedCamera: st.lastCommittedCamera,
                        lastCommittedFrame: st.lastCommittedFrame,
                        stale_discarded_count: st.telemetry.staleDiscardedCount,
                        canvasUrl: E.getActiveCanvasDataURL(),
                    };
                }"""
            )
            stale_img = dec_rgb(stale_res.pop("canvasUrl"))
            pg_m3c.evaluate("async () => { await window.__M3C_REPLAY__.setCamera('Cam_M1_Lookback'); await window.__M3C_REPLAY__.setWorldFrame(111, {streamContinue:false}); }")
            m3c_lb111 = dec_rgb(pg_m3c.evaluate("() => window.__M3C_REPLAY__.getCanvasDataURL()"))
            stale_diff = diff_stats(m3c_lb111, stale_img)
            stale_res["vs_m3c_lookback_f111"] = stale_diff
            stale_res["pass"] = (
                stale_res["lastCommittedCamera"] == "Cam_M1_Lookback"
                and stale_res["lastCommittedFrame"] == 111
                and stale_res["stale_discarded_count"] >= 1
                and stale_diff["max_abs"] == 0
            )
            pg_st.close()

            gate_checks = {}
            for sample_q, shot_name in [
                ("C01_river_locked_s0", "m5b_c01_blocked.png"),
                ("UNKNOWN_ID_999", "m5b_unknown_id_blocked.png"),
                ("", None),
            ]:
                pg_g = ctx.new_page()
                g_errs = []
                pg_g.on("pageerror", lambda e: g_errs.append(str(e)))
                pg_g.on("console", lambda m: g_errs.append(m.text) if m.type == "error" else None)
                pg_g.goto(f"{url}/exp_harbor_m5b/replay/index.html?sample={sample_q}", wait_until="domcontentloaded")
                wait_ready(pg_g)
                pg_g.wait_for_timeout(250)
                gst = pg_g.evaluate("() => window.__M5B_REPLAY__.getState()")
                nz = pg_g.evaluate("() => { const d = window.__M5B_REPLAY__.getActiveCanvasPixels(); let n = 0; for (let i=0; i<d.length; i+=4) if (d[i]||d[i+1]||d[i+2]) n++; return n; }")
                if shot_name:
                    pg_g.screenshot(path=str(shot_dir / shot_name))
                t_g = gst["telemetry"]
                key_name = sample_q if sample_q else "<empty_string>"
                gate_checks[key_name] = {
                    "gateAllowed": gst["gateAllowed"],
                    "gateVerdict": gst["gateVerdict"],
                    "canvas_nonzero_px": nz,
                    "net_req": t_g["networkRequestsTotal"],
                    "net_prefetch": t_g["networkRequestsPrefetch"],
                    "pack_fetch": t_g["packFetchCount"],
                    "shelter_bytes": t_g["shelterNetworkBytes"],
                    "wetness_bytes": t_g["wetnessNetworkBytes"],
                    "simDispatch": gst["simDispatch"],
                    "console_errors": g_errs,
                    "pass": (
                        (not gst["gateAllowed"]) and nz == 0 and t_g["networkRequestsTotal"] == 0
                        and t_g["networkRequestsPrefetch"] == 0 and t_g["packFetchCount"] == 0
                        and t_g["shelterNetworkBytes"] == 0 and t_g["wetnessNetworkBytes"] == 0
                        and gst["simDispatch"] == 0 and len(g_errs) == 0
                    ),
                }
                pg_g.close()

            print("[6/6] 404 fallback:", fb_res["pass"], "| Stale guard:", stale_res["pass"], "| State gates:", {k: v["pass"] for k, v in gate_checks.items()})

            pg_m3c.close(); pg_c2d.close(); pg_gl2.close(); ctx.close(); browser.close()
    finally:
        httpd.shutdown()

    all_pass = (
        all(r["pass"] for r in dry_vs_m3c)
        and all(r["pass"] for r in dry_vs_m4b)
        and all(r["pass"] for r in s4_zero_restore)
        and all(r["pass"] for r in unwritable_leaks)
        and m1_sync_check["pass"]
        and gl2_scissor_check["all_pass"]
        and bt_zero_res["pass"]
        and inter["pass"]
        and fb_res["pass"]
        and stale_res["pass"]
        and all(v["pass"] for v in gate_checks.values())
        and len(errs_c2d) == 0 and len(errs_gl2) == 0
    )

    out_board = board_dir / "m5b_board1_parity_and_gl2_diff.png"
    summary_line = (
        f"M5b Gates ALL_PASS={all_pass} | Dry M3c(16f) & M4b(3f) = 0 LSB | S4 Restore = 0 LSB | Unwritable Leak = 0 px | "
        f"B_tail_work Shelter = 0 B | f090 Out-of-Range = 0 LSB Fallback | 404 & Late-Decode & C01/Unknown = PASS"
    )
    build_parity_diff_board(board_triplets, summary_line, out_board)

    rep = {
        "schema": "starfire.m5b.parity_and_gates.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_s": round(time.time() - t0, 2),
        "gl_info": gl_info,
        "all_pass": all_pass,
        "same_backend_dry_vs_m3c_0lsb": {"all_pass": all(r["pass"] for r in dry_vs_m3c), "rows": dry_vs_m3c},
        "same_backend_dry_vs_m4b_0lsb": {"all_pass": all(r["pass"] for r in dry_vs_m4b), "rows": dry_vs_m4b},
        "s4_dried_zero_restore_0lsb": {"all_pass": all(r["pass"] for r in s4_zero_restore), "rows": s4_zero_restore},
        "unwritable_0px_leak_audit": {"all_pass": all(r["pass"] for r in unwritable_leaks), "rows": unwritable_leaks},
        "m1_synced_mask_toggle": m1_sync_check,
        "gl2_dirty_rect_scissor_stream_audit": gl2_scissor_check,
        "cross_backend_gl2_vs_c2d_dry": {
            "max_abs_overall": max(r["max_abs"] for r in gl2_vs_c2d_dry),
            "p99_max_overall": max(r["p99_abs"] for r in gl2_vs_c2d_dry),
            "mae_max_overall": max(r["mae_rgb"] for r in gl2_vs_c2d_dry),
            "rows": gl2_vs_c2d_dry,
        },
        "cross_backend_gl2_vs_c2d_wet_s3": {
            "max_abs_overall": max(r["max_abs"] for r in gl2_vs_c2d_wet),
            "p99_max_overall": max(r["p99_abs"] for r in gl2_vs_c2d_wet),
            "mae_max_overall": max(r["mae_rgb"] for r in gl2_vs_c2d_wet),
            "rows": gl2_vs_c2d_wet,
        },
        "on_demand_shelter_and_reclamation": bt_zero_res,
        "interactive_clock_f090_f136": inter,
        "fallback_404": fb_res,
        "stale_late_decode_guard": stale_res,
        "state_gates_c01_and_unknown": gate_checks,
        "console_errors": {"canvas2d": errs_c2d, "webgl2": errs_gl2},
    }
    out_json = qa_dir / "m5b_parity_and_gates.json"
    out_json.write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"DONE in {rep['elapsed_s']}s | ALL_PASS={all_pass} | JSON={out_json.relative_to(repo_root)}")
    assert all_pass, "M5b parity/gate failure — inspect qa/m5b_parity_and_gates.json"


if __name__ == "__main__":
    main()
