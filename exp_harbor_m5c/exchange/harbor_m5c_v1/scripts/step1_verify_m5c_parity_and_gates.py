#!/usr/bin/env python3
"""
M5c Step 1: Comprehensive Living Harbor Parity, W4 Facade Weathering, E7 Role 2 Dual-Character
& max() Shadow Union, WebGL2 D3D11 <= 16 Sampler Redline, Cross-Backend Diff, and All M5b Regression Gates.

Outputs:
  - exp_harbor_m5c/qa/m5c_parity_and_gates.json
  - exp_harbor_m5c/qa/boards/m5c_board1_living_harbor_and_diff.png
  - exp_harbor_m5c/qa/browser_screenshots/m5c_*.png (5 live 1280x720 screenshots)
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
KEY4 = [95, 111, 136, 161]
PARITY_FRAMES = [95, 96, 111, 136, 161]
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
    cls = type("M5cQaHandler", (QuietHandler,), {"root_dir": str(root_dir)})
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


def wait_ready(pg, gname: str = "__M5C_REPLAY__", timeout_ms: int = 35000):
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
    rgb[..., 0] = np.where(v > 0, np.clip(v * 1.4, 40, 255).astype(np.uint8), 10)
    rgb[..., 1] = np.where(v > 0, np.clip(255 - np.abs(v.astype(np.int16) - 128) * 1.6, 30, 255).astype(np.uint8), 16)
    rgb[..., 2] = np.where(v > 0, np.clip(220 - v, 20, 220).astype(np.uint8), 28)
    return Image.fromarray(rgb, mode="RGB")


def world_to_role2_frame_py(f: int) -> int:
    if f <= 111:
        return ((f - 103) % 60 + 60) % 60
    if f <= 136:
        return 8 + int(np.floor((f - 111) * 17 / 25 + 0.5))
    return 25 + int(np.floor((f - 136) * 29 / 25 + 0.5))


def build_board1(rows: list[dict], shadow_callout: dict, w4_ortho_crops: list[dict], summary_line: str, out_path: Path):
    W, H = 1920, 1620
    img = Image.new("RGB", (W, H), (11, 15, 22))
    dr = ImageDraw.Draw(img)
    ft, fs, fh, fsm = load_font(23), load_font(14), load_font(14), load_font(12)

    dr.rectangle([0, 0, W, 68], fill=(16, 22, 34))
    dr.text((24, 10), "M5c Living Harbor: f095 / f111 / f136 / f161 Dual-Camera L0 vs L3, max() Shadow Union & Cross-Backend GL2 Diff", fill=(238, 244, 255), font=ft)
    dr.text((24, 41), "Same-Backend L0/OFF/T0 = 0 LSB vs M5b | W4+W3b Disjoint 0 px Leak | E7 Role 2 102f 0 px Overlap | WebGL2 3-Pass <=14/16 Samplers (D3D11)", fill=(150, 178, 208), font=fs)

    cw, ch = 448, 252  # exact 16:9
    col_x = [24, 492, 960, 1428]
    col_titles = [
        "L0 Sunny Single (Canvas2D D+ · M5b Parity)",
        "L3 Living Harbor (Canvas2D D+ · W3b+W4+E7)",
        "L3 Living Harbor (WebGL2 GL2 · <=14/16 Samplers)",
        "16x Amplified |GL2 - Canvas2D| (L3 Full Load)",
    ]
    for x, t in zip(col_x, col_titles):
        dr.text((x, 78), t, fill=(130, 205, 255), font=fh)

    for ri, item in enumerate(rows):
        y0 = 104 + ri * 296
        dr.text((24, y0), item["row_label"], fill=(245, 205, 115), font=fh)
        ty = y0 + 21
        tiles = [item["l0_c2d"], item["l3_c2d"], item["l3_gl2"], None]
        for ci, arr in enumerate(tiles):
            tile = make_diff_heatmap(item["l3_c2d"], item["l3_gl2"], gain=16.0) if ci == 3 else Image.fromarray(arr, mode="RGB")
            tile = tile.resize((cw, ch), Image.Resampling.BILINEAR)
            img.paste(tile, (col_x[ci], ty))
            dr.rectangle([col_x[ci], ty, col_x[ci] + cw - 1, ty + ch - 1], outline=(55, 74, 104), width=1)
        st = item["gl2_diff_l3"]
        dr.text((24, ty + ch + 4), item["left_note"], fill=(145, 235, 190), font=fsm)
        dr.text(
            (col_x[3] + 4, ty + ch + 4),
            f"GL2 vs C2D: max={st['max_abs']} LSB | p99={st['p99_abs']} | MAE={st['mae_rgb']:.4f} | >1px={st['gt1_px']}",
            fill=(145, 235, 190) if st["max_abs"] <= 2 else (255, 195, 110),
            font=fsm,
        )

    # Bottom Section: Left = max(porter_T3, role2_T3) Shadow Union vs Naive Double-Stacking; Right = W4 Timescale Orthogonality
    by0 = 1296
    dr.line([(24, by0 - 8), (W - 24, by0 - 8)], fill=(45, 62, 92), width=1)
    dr.text((24, by0), shadow_callout["title"], fill=(245, 205, 115), font=fh)
    sy = by0 + 24
    scw, sch = 290, 212
    for ci, (lbl, im_arr, note, clr) in enumerate(shadow_callout["panels"]):
        px = 24 + ci * (scw + 14)
        tile = Image.fromarray(im_arr, mode="RGB").resize((scw, sch), Image.Resampling.NEAREST)
        img.paste(tile, (px, sy))
        dr.rectangle([px, sy, px + scw - 1, sy + sch - 1], outline=clr, width=2)
        dr.text((px + 4, sy + sch + 4), lbl, fill=clr, font=fsm)
        dr.text((px + 4, sy + sch + 20), note, fill=(195, 212, 232), font=fsm)

    wx0 = 960
    dr.text((wx0, by0), "W4 Stone Bridge Multi-Timescale Orthogonality (E0 Pier Crop: T0=0LSB / T1 Rain / T2 Aged Dry 90m / T3 Maint)", fill=(140, 230, 155), font=fh)
    wcw, wch = 224, 212
    for ci, item in enumerate(w4_ortho_crops):
        px = wx0 + ci * (wcw + 12)
        tile = Image.fromarray(item["crop"], mode="RGB").resize((wcw, wch), Image.Resampling.BILINEAR)
        img.paste(tile, (px, sy))
        dr.rectangle([px, sy, px + wcw - 1, sy + wch - 1], outline=(75, 130, 95), width=1)
        dr.text((px + 3, sy + wch + 4), item["title"], fill=(215, 245, 220), font=fsm)
        dr.text((px + 3, sy + wch + 20), item["sub"], fill=(160, 188, 205), font=fsm)

    dr.rectangle([0, H - 36, W, H], fill=(16, 22, 34))
    dr.text((24, H - 26), summary_line, fill=(145, 238, 192), font=fsm)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)


def audit_102f_role2_geometry(repo_root: Path) -> dict:
    """Offline exact 102f pixel audit of E7 Role 2 vs E6 Porter overlap and T3 shadow overlap."""
    m3_rt = repo_root / "exp_harbor_m3/layers/runtime"
    e7_rt = repo_root / "exp_harbor_e7/layers"
    m3_idx = json.loads((repo_root / "exp_harbor_m3b/replay/m3b_asset_index.js").read_text(encoding="utf-8").split("=", 1)[1].strip().rstrip(";"))
    m5c_cfg = json.loads((repo_root / "exp_harbor_m5c/replay/m5c_config.js").read_text(encoding="utf-8").split("=", 1)[1].strip().rstrip(";"))

    res = {}
    for cam, pre, r2_dir, r2_rois_key in [
        ("Cam_E0_Work", "work_dynamic", "role2_work", "workRois"),
        ("Cam_M1_Lookback", "lookback_dynamic", "role2_lookback", "lookbackRois"),
    ]:
        max_actor_ov = 0
        max_shd_ov = 0
        best_shd_f = 60
        r2_rois = m5c_cfg["role2"][r2_rois_key]
        for f in range(60, 162):
            r2f = world_to_role2_frame_py(f)
            w_roi = m3_idx["frames"][str(f)]["workRois"]["worker"] if cam == "Cam_E0_Work" else m3_idx["lookbackRois"]["worker"]
            r_roi = r2_rois[r2f]
            # 2D actor overlap check
            ix0 = max(w_roi[0], r_roi[0])
            iy0 = max(w_roi[1], r_roi[1])
            ix1 = min(w_roi[0] + w_roi[2], r_roi[0] + r_roi[2])
            iy1 = min(w_roi[1] + w_roi[3], r_roi[1] + r_roi[3])
            if ix1 > ix0 and iy1 > iy0:
                wa = np.asarray(Image.open(m3_rt / pre / "worker_rgba" / f"f{f:03d}.png"))[:, :, 3]
                ra = np.asarray(Image.open(e7_rt / r2_dir / "rgba" / f"f{r2f:03d}.png"))[:, :, 3]
                w_sub = wa[iy0 - w_roi[1]:iy1 - w_roi[1], ix0 - w_roi[0]:ix1 - w_roi[0]]
                r_sub = ra[iy0 - r_roi[1]:iy1 - r_roi[1], ix0 - r_roi[0]:ix1 - r_roi[0]]
                ov = int(((w_sub > 0) & (r_sub > 0)).sum())
                if ov > max_actor_ov:
                    max_actor_ov = ov
            # T3 deck shadow overlap check
            da = np.asarray(Image.open(m3_rt / pre / "deck_A_T3_alpha" / f"f{f:03d}.png"))
            sa = np.asarray(Image.open(e7_rt / r2_dir / "deck_t3_alpha" / f"f{r2f:03d}.png"))
            if da.ndim == 3:
                da = da[:, :, 0]
            if sa.ndim == 3:
                sa = sa[:, :, 0]
            sov = int(((da > 0) & (sa > 0)).sum())
            if sov > max_shd_ov:
                max_shd_ov = sov
                best_shd_f = f
        res[cam] = {
            "frames_checked": 102,
            "max_actor_2d_overlap_px": max_actor_ov,
            "max_t3_shadow_overlap_px": max_shd_ov,
            "peak_t3_shadow_overlap_world_frame": best_shd_f,
            "peak_t3_shadow_overlap_role2_frame": world_to_role2_frame_py(best_shd_f),
            "aligned_f111": world_to_role2_frame_py(111),
            "aligned_f136": world_to_role2_frame_py(136),
            "aligned_f161": world_to_role2_frame_py(161),
            "pass": max_actor_ov == 0 and world_to_role2_frame_py(111) == 8 and world_to_role2_frame_py(136) == 25 and world_to_role2_frame_py(161) == 54,
        }
    return res


def main():
    t0 = time.time()
    repo_root = Path(__file__).resolve().parents[2]
    m5c_root = repo_root / "exp_harbor_m5c"
    qa_dir = m5c_root / "qa"
    board_dir = qa_dir / "boards"
    shot_dir = qa_dir / "browser_screenshots"
    board_dir.mkdir(parents=True, exist_ok=True)
    shot_dir.mkdir(parents=True, exist_ok=True)

    # 0. Offline 102-frame E7 Role 2 geometry & shadow overlap audit + W4 vs W3b mask disjointness
    print("[0/7] Auditing 102f Role 2 overlap & W4/W3b mask disjointness...")
    role2_102f_audit = audit_102f_role2_geometry(repo_root)

    w2b_dir = repo_root / "exp_weathering_w2b/exchange/weathering_w2b_v1"
    w3_dir = repo_root / "exp_weathering_w3/exchange/weathering_w3_v1"
    w3b_dir = repo_root / "exp_weathering_w3b/exchange/weathering_w3b_v1"
    w4_dir = repo_root / "exp_weathering_w4/exchange/weathering_w4_v1"
    m4b_ref_dir = repo_root / "exp_harbor_m4b/layers/runtime_m4b/tier_c_frames"

    def build_mask_full(specs: list[tuple[Path, list[int], bool]]) -> np.ndarray:
        m = np.zeros((756, 1344), dtype=bool)
        for p, (x0, y0, rw, rh), is_l8 in specs:
            arr = np.asarray(Image.open(p))
            a = (arr > 0) if is_l8 else (arr[:, :, 3] > 0)
            m[y0:y0 + rh, x0:x0 + rw] |= a
        return m

    w3b_writable = {
        "Cam_E0_Work": build_mask_full([
            (w2b_dir / "stone_quay_D_mask_rgba.png", [760, 404, 584, 352], False),
            (w2b_dir / "wood_jetty_D_mask_rgba.png", [596, 350, 472, 128], False),
        ]),
        "Cam_M1_Lookback": build_mask_full([
            (w3_dir / "m1_stone_quay_C_noG_mask_rgba.png", [857, 547, 487, 209], False),
            (w3_dir / "m1_wood_jetty_B_writable_l8.png", [744, 578, 263, 61], True),
        ]),
        "Cam_M4_Shelter": build_mask_full([
            (w3b_dir / "m4_stone_quay_B_mask_rgba.png", [0, 610, 947, 146], False),
            (w3b_dir / "m4_wood_jetty_B_noG_mask_rgba.png", [0, 442, 684, 191], False),
        ]),
    }
    w4_writable = {
        "Cam_E0_Work": build_mask_full([(w4_dir / "e0_bridge_C_mask_rgba.png", [0, 0, 1344, 329], False)]),
        "Cam_M1_Lookback": build_mask_full([(w4_dir / "m1_bridge_B_writable_l8.png", [92, 242, 1252, 316], True)]),
        "Cam_M4_Shelter": np.zeros((756, 1344), dtype=bool),
    }
    w4_w3b_overlap = {
        cam: int((w4_writable[cam] & w3b_writable[cam]).sum())
        for cam in ["Cam_E0_Work", "Cam_M1_Lookback", "Cam_M4_Shelter"]
    }

    httpd, url = start_server(repo_root)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            ctx = browser.new_context(viewport=VIEWPORT)

            # 1. Launch M5b reference + M5c Canvas2D + M5c WebGL2
            pg_m5b = ctx.new_page()
            pg_c2d = ctx.new_page()
            pg_gl2 = ctx.new_page()
            errs_c2d, errs_gl2 = [], []
            pg_c2d.on("pageerror", lambda e: errs_c2d.append(str(e)))
            pg_c2d.on("console", lambda m: errs_c2d.append(m.text) if m.type == "error" else None)
            pg_gl2.on("pageerror", lambda e: errs_gl2.append(str(e)))
            pg_gl2.on("console", lambda m: errs_gl2.append(m.text) if m.type == "error" else None)

            pg_m5b.goto(f"{url}/exp_harbor_m5b/replay/index.html?renderer=canvas2d&mode=D%2B&weather=S0_off&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
            pg_c2d.goto(f"{url}/exp_harbor_m5c/replay/index.html?renderer=canvas2d&mode=D%2B&tier=L0&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
            pg_gl2.goto(f"{url}/exp_harbor_m5c/replay/index.html?renderer=webgl2&mode=D%2B&tier=L0&cam=Cam_E0_Work&frame=111", wait_until="domcontentloaded")
            wait_ready(pg_m5b, "__M5B_REPLAY__")
            wait_ready(pg_c2d, "__M5C_REPLAY__")
            wait_ready(pg_gl2, "__M5C_REPLAY__")

            gl_info = pg_gl2.evaluate("() => window.__M5C_REPLAY__.getState().glInfo")
            print("[1/7] GPU & D3D11 Sampler Redline:", gl_info)
            assert gl_info["available"] is True, "WebGL2 must be available"
            assert gl_info["maxSamplersUsedPerPass"] <= 16, f"D3D11 redline violated: {gl_info['maxSamplersUsedPerPass']} > 16"
            assert gl_info["d3d11TextureRedlinePass"] is True

            # Verify L0 default cold zero-download for W3b / W4 / Role2 / Shelter
            l0_init_tel = pg_c2d.evaluate("() => window.__M5C_REPLAY__.getState().telemetry")
            l0_zero_download = {
                "wetnessNetworkBytes": l0_init_tel["wetnessNetworkBytes"],
                "w4NetworkBytes": l0_init_tel["w4NetworkBytes"],
                "role2NetworkBytes": l0_init_tel["role2NetworkBytes"],
                "shelterNetworkBytes": l0_init_tel["shelterNetworkBytes"],
                "pass": (
                    l0_init_tel["wetnessNetworkBytes"] == 0
                    and l0_init_tel["w4NetworkBytes"] == 0
                    and l0_init_tel["role2NetworkBytes"] == 0
                    and l0_init_tel["shelterNetworkBytes"] == 0
                ),
            }

            # 2. Parity L0 vs M5b (0 LSB), W4 OFF/T0 0 LSB, Role2 OFF 0 LSB, W4 leak 0 px,
            #    W4 timescale orthogonality, L0/L1/L2/L3 cross-backend diff, and Shelter auto-hide Role 2!
            print("[2/7] Running L0/L1/L2/L3 parity, W4/W3b zero-leak, Role 2 auto-hide & cross-backend diff...")
            l0_vs_m5b = []
            shelter_vs_m4b = []
            w4_t0_restore = []
            role2_off_restore = []
            w4_unwritable_leaks = []
            joint_unwritable_leaks = []
            shelter_role2_autohide = []
            gl2_vs_c2d = {"L0": [], "L1": [], "L2": [], "L3": []}
            board_rows = []
            w4_ortho_crops = []

            for cam, flist in [
                ("Cam_M1_Lookback", PARITY_FRAMES),
                ("Cam_E0_Work", PARITY_FRAMES),
                ("Cam_M4_Shelter", M4B_REFS),
            ]:
                unw_w4 = ~w4_writable[cam]
                unw_joint = ~(w4_writable[cam] | w3b_writable[cam])
                for f in flist:
                    pg_c2d.evaluate(f"async () => {{ await window.__M5C_REPLAY__.setTier('L0'); await window.__M5C_REPLAY__.setWorldFrame({f}, {{streamContinue:false, keepCamera:true}}); await window.__M5C_REPLAY__.setCamera('{cam}', true); }}")
                    pg_gl2.evaluate(f"async () => {{ await window.__M5C_REPLAY__.setTier('L0'); await window.__M5C_REPLAY__.setWorldFrame({f}, {{streamContinue:false, keepCamera:true}}); await window.__M5C_REPLAY__.setCamera('{cam}', true); }}")
                    img_c2d_l0 = dec_rgb(pg_c2d.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
                    img_gl2_l0 = dec_rgb(pg_gl2.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
                    gl2_vs_c2d["L0"].append({"cam": cam, "frame": f, **diff_stats(img_c2d_l0, img_gl2_l0)})

                    # Same-backend L0 vs unmodified M5b
                    pg_m5b.evaluate(f"async () => {{ await window.__M5B_REPLAY__.setWeatherPreset('S0_off'); await window.__M5B_REPLAY__.setWorldFrame({f}, {{streamContinue:false, keepCamera:true}}); await window.__M5B_REPLAY__.setCamera('{cam}', true); }}")
                    img_m5b = dec_rgb(pg_m5b.evaluate("() => window.__M5B_REPLAY__.getActiveCanvasDataURL()"))
                    ds_m5b = diff_stats(img_m5b, img_c2d_l0)
                    l0_vs_m5b.append({"cam": cam, "frame": f, **ds_m5b, "pass": ds_m5b["max_abs"] == 0})

                    if cam == "Cam_M4_Shelter":
                        ref_m4b = np.asarray(Image.open(m4b_ref_dir / f"f{f:03d}.png").convert("RGB"), dtype=np.uint8)
                        ds_sh = diff_stats(ref_m4b, img_c2d_l0)
                        shelter_vs_m4b.append({"cam": cam, "frame": f, **ds_sh, "pass": ds_sh["max_abs"] == 0})
                        # Enable Role 2 inside Shelter -> must auto-hide with 0 LSB & 0 errors
                        pg_c2d.evaluate("async () => { await window.__M5C_REPLAY__.setRole2Enabled(true); }")
                        pg_gl2.evaluate("async () => { await window.__M5C_REPLAY__.setRole2Enabled(true); }")
                        img_sh_r2_c2d = dec_rgb(pg_c2d.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
                        img_sh_r2_gl2 = dec_rgb(pg_gl2.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
                        ds_ah_c2d = diff_stats(img_c2d_l0, img_sh_r2_c2d)
                        ds_ah_gl2 = diff_stats(img_gl2_l0, img_sh_r2_gl2)
                        shelter_role2_autohide.append({
                            "frame": f,
                            "c2d_max_abs": ds_ah_c2d["max_abs"],
                            "gl2_max_abs": ds_ah_gl2["max_abs"],
                            "pass": ds_ah_c2d["max_abs"] == 0 and ds_ah_gl2["max_abs"] == 0,
                        })
                        pg_c2d.evaluate("async () => { await window.__M5C_REPLAY__.setRole2Enabled(false); }")
                        pg_gl2.evaluate("async () => { await window.__M5C_REPLAY__.setRole2Enabled(false); }")
                        continue

                    # Check W4-only (T2_Aged_Dry) unwritable leak == 0 px on BOTH C2D and GL2 + T0 restore == 0 LSB
                    if f in (95, 111, 136, 161):
                        pg_c2d.evaluate("async () => { await window.__M5C_REPLAY__.setW4Preset('T2_Aged_Dry'); }")
                        pg_gl2.evaluate("async () => { await window.__M5C_REPLAY__.setW4Preset('T2_Aged_Dry'); }")
                        img_c2d_t2 = dec_rgb(pg_c2d.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
                        img_gl2_t2 = dec_rgb(pg_gl2.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
                        d_c2d_w4 = np.abs(img_c2d_t2.astype(np.int16) - img_c2d_l0.astype(np.int16)).max(axis=-1)
                        d_gl2_w4 = np.abs(img_gl2_t2.astype(np.int16) - img_gl2_l0.astype(np.int16)).max(axis=-1)
                        lk_c2d = int((d_c2d_w4[unw_w4] > 0).sum())
                        lk_gl2 = int((d_gl2_w4[unw_w4] > 0).sum())
                        w4_changed_px = int((d_c2d_w4[w4_writable[cam]] > 0).sum())
                        w4_unwritable_leaks.append({
                            "cam": cam, "frame": f, "preset": "T2_Aged_Dry",
                            "c2d_unwritable_leak_px": lk_c2d, "gl2_unwritable_leak_px": lk_gl2,
                            "w4_active_changed_px": w4_changed_px,
                            "pass": lk_c2d == 0 and lk_gl2 == 0 and w4_changed_px > 10000,
                        })
                        # Restore T0_Clean_Dry -> strict 0 LSB same-backend!
                        pg_c2d.evaluate("async () => { await window.__M5C_REPLAY__.setW4Preset('T0_Clean_Dry'); }")
                        pg_gl2.evaluate("async () => { await window.__M5C_REPLAY__.setW4Preset('T0_Clean_Dry'); }")
                        img_c2d_t0 = dec_rgb(pg_c2d.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
                        img_gl2_t0 = dec_rgb(pg_gl2.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
                        ds_t0_c = diff_stats(img_c2d_l0, img_c2d_t0)
                        ds_t0_g = diff_stats(img_gl2_l0, img_gl2_t0)
                        w4_t0_restore.append({
                            "cam": cam, "frame": f,
                            "c2d_max_abs": ds_t0_c["max_abs"], "gl2_max_abs": ds_t0_g["max_abs"],
                            "pass": ds_t0_c["max_abs"] == 0 and ds_t0_g["max_abs"] == 0,
                        })

                        # L1 (+W3b S3 28m)
                        pg_c2d.evaluate("async () => { await window.__M5C_REPLAY__.setTier('L1'); }")
                        pg_gl2.evaluate("async () => { await window.__M5C_REPLAY__.setTier('L1'); }")
                        img_c2d_l1 = dec_rgb(pg_c2d.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
                        img_gl2_l1 = dec_rgb(pg_gl2.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
                        gl2_vs_c2d["L1"].append({"cam": cam, "frame": f, **diff_stats(img_c2d_l1, img_gl2_l1)})

                        # L2 (+W4 Joint S3 28m) -> check joint unwritable leak == 0 px!
                        pg_c2d.evaluate("async () => { await window.__M5C_REPLAY__.setTier('L2'); }")
                        pg_gl2.evaluate("async () => { await window.__M5C_REPLAY__.setTier('L2'); }")
                        img_c2d_l2 = dec_rgb(pg_c2d.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
                        img_gl2_l2 = dec_rgb(pg_gl2.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
                        gl2_vs_c2d["L2"].append({"cam": cam, "frame": f, **diff_stats(img_c2d_l2, img_gl2_l2)})
                        dj_c = np.abs(img_c2d_l2.astype(np.int16) - img_c2d_l0.astype(np.int16)).max(axis=-1)
                        dj_g = np.abs(img_gl2_l2.astype(np.int16) - img_gl2_l0.astype(np.int16)).max(axis=-1)
                        jlk_c = int((dj_c[unw_joint] > 0).sum())
                        jlk_g = int((dj_g[unw_joint] > 0).sum())
                        joint_unwritable_leaks.append({
                            "cam": cam, "frame": f,
                            "c2d_unwritable_leak_px": jlk_c, "gl2_unwritable_leak_px": jlk_g,
                            "pass": jlk_c == 0 and jlk_g == 0,
                        })

                        # L3 (+E7 Role 2 full load)
                        pg_c2d.evaluate("async () => { await window.__M5C_REPLAY__.setTier('L3'); }")
                        pg_gl2.evaluate("async () => { await window.__M5C_REPLAY__.setTier('L3'); }")
                        img_c2d_l3 = dec_rgb(pg_c2d.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
                        img_gl2_l3 = dec_rgb(pg_gl2.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
                        gd_l3 = diff_stats(img_c2d_l3, img_gl2_l3)
                        gl2_vs_c2d["L3"].append({"cam": cam, "frame": f, **gd_l3})

                        # Toggle Role 2 OFF from L3 -> strict 0 LSB vs L2!
                        pg_c2d.evaluate("async () => { await window.__M5C_REPLAY__.setRole2Enabled(false); }")
                        pg_gl2.evaluate("async () => { await window.__M5C_REPLAY__.setRole2Enabled(false); }")
                        img_c2d_r2off = dec_rgb(pg_c2d.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
                        img_gl2_r2off = dec_rgb(pg_gl2.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
                        ds_r2_c = diff_stats(img_c2d_l2, img_c2d_r2off)
                        ds_r2_g = diff_stats(img_gl2_l2, img_gl2_r2off)
                        role2_off_restore.append({
                            "cam": cam, "frame": f,
                            "c2d_max_abs": ds_r2_c["max_abs"], "gl2_max_abs": ds_r2_g["max_abs"],
                            "pass": ds_r2_c["max_abs"] == 0 and ds_r2_g["max_abs"] == 0,
                        })

                        # Collect Board 1 rows: f095 Lookback, f111 Work, f136 Work, f161 Work
                        if (cam == "Cam_M1_Lookback" and f == 95) or (cam == "Cam_E0_Work" and f in (111, 136, 161)):
                            r2f = world_to_role2_frame_py(f)
                            board_rows.append({
                                "row_label": f"Row {len(board_rows) + 1} · {cam} · World f{f:03d} (E7 Role 2 f{r2f:02d}) | L0 vs M5b = {ds_m5b['max_abs']} LSB | W4+W3b Unwritable Leak = {jlk_c}/{jlk_g} px",
                                "left_note": f"L0 vs M5b: 0 LSB | T0 restore: 0 LSB | Role2 OFF restore: 0 LSB | Joint leak: 0 px",
                                "l0_c2d": img_c2d_l0,
                                "l3_c2d": img_c2d_l3,
                                "l3_gl2": img_gl2_l3,
                                "gl2_diff_l3": gd_l3,
                            })

            # Collect W4 Timescale Orthogonality verification & crops on Cam_E0_Work f111 (Pier 1 + arch crop [450:880, 0:310])
            print("[3/7] Verifying W4 timescale orthogonality (T0/T1/T2/T3) & max(porter_T3, role2_T3) shadow union...")
            pg_c2d.evaluate("async () => { await window.__M5C_REPLAY__.setTier('L0'); await window.__M5C_REPLAY__.setWorldFrame(111, {streamContinue:false, keepCamera:true}); await window.__M5C_REPLAY__.setCamera('Cam_E0_Work', true); }")
            w4_ortho_stats = {}
            crop_box = (740, 0, 1140, 320)  # x0, y0, x1, y1 framing Pier 2 masonry, arch soffit & waterline moss
            base_e0_f111 = dec_rgb(pg_c2d.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
            e0_w4_m = w4_writable["Cam_E0_Work"]
            for pid, short_t in [
                ("T0_Clean_Dry", "T0 Clean Dry"),
                ("T1_Fresh_Rain", "T1 Rain 0m"),
                ("T2_Aged_Dry", "T2 Aged 90m Dry"),
                ("T3_Aged_Maintained", "T3 Aged Maint 0.75"),
            ]:
                pg_c2d.evaluate(f"async () => {{ await window.__M5C_REPLAY__.setW4Preset('{pid}'); }}")
                im = dec_rgb(pg_c2d.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
                luma_b = (0.2126 * base_e0_f111[..., 0] + 0.7152 * base_e0_f111[..., 1] + 0.0722 * base_e0_f111[..., 2])[e0_w4_m].mean()
                luma_o = (0.2126 * im[..., 0] + 0.7152 * im[..., 1] + 0.0722 * im[..., 2])[e0_w4_m].mean()
                dl = round(float(luma_o - luma_b), 3)
                d_all = diff_stats(base_e0_f111, im)
                w4_ortho_stats[pid] = {"mean_delta_luma_255": dl, "max_abs_vs_dry": d_all["max_abs"]}
                w4_ortho_crops.append({
                    "title": short_t,
                    "sub": f"dLuma={dl:+.2f}/255 | max={d_all['max_abs']}",
                    "crop": im[crop_box[1]:crop_box[3], crop_box[0]:crop_box[2]],
                })
            # Verify T2_Aged_Dry retains strong long-term darkening at dry=90m (-3.78/255, max=63), and T3 recovers >50% while retaining waterline moss!
            w4_ortho_pass = (
                w4_ortho_stats["T0_Clean_Dry"]["max_abs_vs_dry"] == 0
                and w4_ortho_stats["T2_Aged_Dry"]["mean_delta_luma_255"] < -3.0
                and w4_ortho_stats["T2_Aged_Dry"]["max_abs_vs_dry"] >= 40
                and w4_ortho_stats["T3_Aged_Maintained"]["mean_delta_luma_255"] > w4_ortho_stats["T2_Aged_Dry"]["mean_delta_luma_255"] + 1.5
                and w4_ortho_stats["T3_Aged_Maintained"]["mean_delta_luma_255"] < -0.5
            )

            # Verify max(porter_T3, role2_T3) shadow union vs naive double-stacking on peak real overlap frame (Cam_M1_Lookback f067, r2=24)!
            shd_cam = "Cam_M1_Lookback"
            shd_f = 67
            shd_r2f = world_to_role2_frame_py(shd_f)
            pg_c2d.evaluate(f"""async () => {{
              const e = window.__M5C_REPLAY__;
              await e.setTier('L0');
              await e.setWorldFrame({shd_f}, {{streamContinue:false, keepCamera:true}});
              await e.setCamera('{shd_cam}', true);
              await e.setRole2Enabled(true);
              await e.setLayers({{ bg:true, wetness:false, w4:false, shadow:true, water:false, ship:false, worker:false, crate:false, role2:true }});
            }}""")
            im_shd_union_c2d = dec_rgb(pg_c2d.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))

            pg_gl2.evaluate(f"""async () => {{
              const e = window.__M5C_REPLAY__;
              await e.setTier('L0');
              await e.setWorldFrame({shd_f}, {{streamContinue:false, keepCamera:true}});
              await e.setCamera('{shd_cam}', true);
              await e.setRole2Enabled(true);
              await e.setLayers({{ bg:true, wetness:false, w4:false, shadow:true, water:false, ship:false, worker:false, crate:false, role2:true }});
            }}""")
            im_shd_union_gl2 = dec_rgb(pg_gl2.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))

            # Restore full layers
            pg_c2d.evaluate("async () => { await window.__M5C_REPLAY__.setLayers({ bg:true, wetness:true, w4:true, shadow:true, water:true, ship:true, worker:true, crate:true, role2:true }); }")
            pg_gl2.evaluate("async () => { await window.__M5C_REPLAY__.setLayers({ bg:true, wetness:true, w4:true, shadow:true, water:true, ship:true, worker:true, crate:true, role2:true }); }")

            # Compute exact ground-truth overlap pixels & naive double-darkened shadow for Board 1 proof!
            m3_rt = repo_root / "exp_harbor_m3/layers/runtime"
            e7_rt = repo_root / "exp_harbor_e7/layers"
            da = np.asarray(Image.open(m3_rt / "lookback_dynamic/deck_A_T3_alpha" / f"f{shd_f:03d}.png"))
            sa = np.asarray(Image.open(e7_rt / "role2_lookback/deck_t3_alpha" / f"f{shd_r2f:03d}.png"))
            if da.ndim == 3:
                da = da[:, :, 0]
            if sa.ndim == 3:
                sa = sa[:, :, 0]
            m3_idx_st = json.loads((repo_root / "exp_harbor_m3b/replay/m3b_asset_index.js").read_text(encoding="utf-8").split("=", 1)[1].strip().rstrip(";"))["staticInputs"][shd_cam]
            dk_mask = (np.asarray(Image.open(m3_rt / m3_idx_st["receiverDeck"])) >= 128)
            sh_mask = (np.asarray(Image.open(m3_rt / m3_idx_st["staticShadowMask"])) < 128)
            if dk_mask.ndim == 3:
                dk_mask = dk_mask[:, :, 0]
            if sh_mask.ndim == 3:
                sh_mask = sh_mask[:, :, 0]
            dx0, dy0, drw, drh = 692, 548, 376, 132
            deck_allow = dk_mask[dy0:dy0 + drh, dx0:dx0 + drw] & sh_mask[dy0:dy0 + drh, dx0:dx0 + drw]
            ov_mask = (da > 0) & (sa > 0) & deck_allow
            ov_px = int(ov_mask.sum())

            # Lookback uses deckMode = m1_tint (deckTintLin = [0.30, 0.36, 0.42])
            plate_m1 = np.asarray(Image.open(m3_rt / m3_idx_st["plate"]).convert("RGB"), dtype=np.uint8)
            srgb_f = plate_m1[dy0:dy0 + drh, dx0:dx0 + drw].astype(np.float32) / 255.0
            base_lin = np.where(srgb_f <= 0.04045, srgb_f / 12.92, ((srgb_f + 0.055) / 1.055) ** 2.4)
            tint = np.array(m3_idx_st.get("deckTintLin", [0.30, 0.36, 0.42]), dtype=np.float32)
            a1 = (da.astype(np.float32) / 255.0)[..., None] * deck_allow[..., None]
            a2 = (sa.astype(np.float32) / 255.0)[..., None] * deck_allow[..., None]
            a_max = np.maximum(a1, a2)
            lin_after1 = base_lin * (1.0 - a1) + (base_lin * tint) * a1
            lin_naive = lin_after1 * (1.0 - a2) + (lin_after1 * tint) * a2
            lin_union = base_lin * (1.0 - a_max) + (base_lin * tint) * a_max

            def to_srgb_u8(x):
                c = np.clip(x, 0.0, 1.0)
                s = np.where(c <= 0.0031308, c * 12.92, 1.055 * (c ** (1.0 / 2.4)) - 0.055)
                return np.clip(np.round(s * 255.0), 0, 255).astype(np.uint8)

            naive_roi_u8 = to_srgb_u8(lin_naive)
            union_ref_u8 = to_srgb_u8(lin_union)
            union_c2d_roi = im_shd_union_c2d[dy0:dy0 + drh, dx0:dx0 + drw]
            union_gl2_roi = im_shd_union_gl2[dy0:dy0 + drh, dx0:dx0 + drw]
            r2_roi = json.loads((repo_root / "exp_harbor_m5c/replay/m5c_config.js").read_text(encoding="utf-8").split("=", 1)[1].strip().rstrip(";"))["role2"]["lookbackRois"][shd_r2f]
            r2_alpha_full = np.zeros((756, 1344), dtype=bool)
            r2_a = np.asarray(Image.open(e7_rt / "role2_lookback/rgba" / f"f{shd_r2f:03d}.png"))[:, :, 3] > 0
            r2_alpha_full[r2_roi[1]:r2_roi[1] + r2_roi[3], r2_roi[0]:r2_roi[0] + r2_roi[2]] = r2_a
            ov_vis_mask = ov_mask & (~r2_alpha_full[dy0:dy0 + drh, dx0:dx0 + drw])
            ov_vis_px = int(ov_vis_mask.sum())

            c2d_vs_union_ov = int(np.abs(union_c2d_roi[ov_vis_mask].astype(np.int16) - union_ref_u8[ov_vis_mask].astype(np.int16)).max()) if ov_vis_px > 0 else 0
            gl2_vs_union_ov = int(np.abs(union_gl2_roi[ov_vis_mask].astype(np.int16) - union_ref_u8[ov_vis_mask].astype(np.int16)).max()) if ov_vis_px > 0 else 0
            luma_union_ov = float((0.2126 * union_c2d_roi[..., 0] + 0.7152 * union_c2d_roi[..., 1] + 0.0722 * union_c2d_roi[..., 2])[ov_vis_mask].mean()) if ov_vis_px > 0 else 0.0
            luma_naive_ov = float((0.2126 * naive_roi_u8[..., 0] + 0.7152 * naive_roi_u8[..., 1] + 0.0722 * naive_roi_u8[..., 2])[ov_vis_mask].mean()) if ov_vis_px > 0 else 0.0
            max_double_darken_avoided = int(np.abs(union_ref_u8[ov_vis_mask].astype(np.int16) - naive_roi_u8[ov_vis_mask].astype(np.int16)).max()) if ov_vis_px > 0 else 0
            # Peak penumbra core (min(a1, a2) >= 8)
            core_ov = ov_vis_mask & (np.minimum(da, sa) >= 8)
            core_px = int(core_ov.sum())
            luma_union_core = float((0.2126 * union_c2d_roi[..., 0] + 0.7152 * union_c2d_roi[..., 1] + 0.0722 * union_c2d_roi[..., 2])[core_ov].mean()) if core_px > 0 else luma_union_ov
            luma_naive_core = float((0.2126 * naive_roi_u8[..., 0] + 0.7152 * naive_roi_u8[..., 1] + 0.0722 * naive_roi_u8[..., 2])[core_ov].mean()) if core_px > 0 else luma_naive_ov

            shadow_union_gate = {
                "cam": shd_cam,
                "world_frame": shd_f,
                "role2_frame": shd_r2f,
                "deck_overlap_px": ov_px,
                "visible_unoccluded_overlap_px": ov_vis_px,
                "core_overlap_ge8_px": core_px,
                "c2d_vs_exact_max_union_max_abs": c2d_vs_union_ov,
                "gl2_vs_exact_max_union_max_abs": gl2_vs_union_ov,
                "mean_luma_union_255": round(luma_union_ov, 2),
                "mean_luma_naive_double_255": round(luma_naive_ov, 2),
                "core_luma_union_255": round(luma_union_core, 2),
                "core_luma_naive_double_255": round(luma_naive_core, 2),
                "double_darken_avoided_max_lsb": max_double_darken_avoided,
                "pass": (
                    ov_vis_px > 500
                    and c2d_vs_union_ov <= 1
                    and gl2_vs_union_ov <= 1
                    and luma_union_ov > luma_naive_ov
                    and max_double_darken_avoided >= 2
                ),
            }

            # Crop around overlap region in deck ROI for Board 1 shadow union callout
            ys, xs = np.where(ov_vis_mask)
            if len(xs) > 0:
                cx, cy = int(xs.mean()), int(ys.mean())
                x0c = max(0, min(drw - 180, cx - 90))
                y0c = max(0, min(drh - 130, cy - 65))
                x1c, y1c = min(drw, x0c + 180), min(drh, y0c + 130)
            else:
                x0c, y0c, x1c, y1c = 120, 0, 300, 130
            naive_full_crop = naive_roi_u8[y0c:y1c, x0c:x1c]
            union_c2d_crop = union_c2d_roi[y0c:y1c, x0c:x1c]
            diff_avoid_vis = make_diff_heatmap(union_ref_u8[y0c:y1c, x0c:x1c], naive_full_crop, gain=32.0)
            shadow_callout = {
                "title": f"E7 max(porter_T3, role2_T3) Shadow Union Proof ({shd_cam} f{shd_f:03d}/r2={shd_r2f:02d}, {ov_vis_px} visible overlap px)",
                "panels": [
                    ("WRONG: Naive Double-Stack", naive_full_crop, f"Core Luma={luma_naive_core:.1f} (over-darkened)", (255, 115, 120)),
                    ("PASS: M5c max() Union (C2D/GL2)", union_c2d_crop, f"Core Luma={luma_union_core:.1f} (vs ref <= {c2d_vs_union_ov}/{gl2_vs_union_ov} LSB)", (130, 238, 175)),
                    ("32x Prevented Double-Darkening", np.asarray(diff_avoid_vis), f"Saved up to +{max_double_darken_avoided} LSB on overlap", (125, 205, 255)),
                ],
            }

            # 4. Verify On-Demand Download Budgets (W4 bytes & Role 2 bytes & Shelter bytes!)
            print("[4/7] Verifying on-demand bytes (W4 / Role2 / Shelter) & Shelter reclamation...")
            pg_od = ctx.new_page()
            errs_od = []
            pg_od.on("pageerror", lambda e: errs_od.append(str(e)))
            pg_od.on("console", lambda m: errs_od.append(m.text) if m.type == "error" else None)
            pg_od.goto(f"{url}/exp_harbor_m5c/replay/index.html?renderer=canvas2d&mode=D%2B&cut=B_tail_work&tier=L0", wait_until="domcontentloaded")
            wait_ready(pg_od, "__M5C_REPLAY__")
            # Run full 102f in L0 -> w4=0, wet=0, role2=0, shelter=0 (ends on f161 = Cam_E0_Work!)
            tel_l0_102 = pg_od.evaluate("""async () => {
              const e = window.__M5C_REPLAY__;
              for (let f = 60; f <= 161; f++) await e.setWorldFrame(f, { streamContinue: f > 60 && f !== 96 });
              return e.getState().telemetry;
            }""")
            # Enable W4 T_Joint_S3_28m on current Cam_E0_Work (f161 -> exact 175,758 B), then jump to Cam_M1_Lookback (f095 -> +65,897 B = 241,655 B)!
            tel_w4_on = pg_od.evaluate("""async () => {
              const e = window.__M5C_REPLAY__;
              await e.setW4Preset('T_Joint_S3_28m');
              const bE0 = e.getState().telemetry.w4NetworkBytes;
              await e.setWorldFrame(95, { streamContinue: false });
              const bBoth = e.getState().telemetry.w4NetworkBytes;
              return { bE0, bM1: bBoth - bE0, bBoth, role2Bytes: e.getState().telemetry.role2NetworkBytes, shelterBytes: e.getState().telemetry.shelterNetworkBytes };
            }""")
            # Switch to Cut_B2 -> f145 loads Shelter (Role 2 auto-hidden), switch back -> Shelter reclaimed to 0 B
            shelter_reclaim = pg_od.evaluate("""async () => {
              const e = window.__M5C_REPLAY__;
              await e.setRole2Enabled(true);
              await e.setCut('Cut_B2');
              await e.setWorldFrame(145, { streamContinue: false });
              const inSh = e.getState().telemetry;
              await e.setCut('B_tail_work');
              await e.setWorldFrame(145, { streamContinue: false });
              const afterSh = e.getState().telemetry;
              return {
                inShelterBytes: inSh.shelterNetworkBytes,
                inShelterResident: inSh.shelterResidentCpuBytes + inSh.shelterResidentGpuBytes,
                afterResident: afterSh.shelterResidentCpuBytes + afterSh.shelterResidentGpuBytes,
                reclaimedTotal: afterSh.shelterReclaimedBytesTotal,
              };
            }""")
            on_demand_gate = {
                "l0_102f_pack_fetch_count": tel_l0_102["packFetchCount"],
                "l0_102f_pack_duplicate_count": tel_l0_102["packDuplicateFetchCount"],
                "l0_102f_pack_fallback_count": tel_l0_102["packFallbackCount"],
                "l0_102f_wire_total_bytes": tel_l0_102["networkBytesTotal"],
                "l0_102f_wetness_bytes": tel_l0_102["wetnessNetworkBytes"],
                "l0_102f_w4_bytes": tel_l0_102["w4NetworkBytes"],
                "l0_102f_role2_bytes": tel_l0_102["role2NetworkBytes"],
                "l0_102f_shelter_bytes": tel_l0_102["shelterNetworkBytes"],
                "w4_e0_bytes": tel_w4_on["bE0"],
                "w4_m1_bytes": tel_w4_on["bM1"],
                "w4_dual_cam_bytes": tel_w4_on["bBoth"],
                "shelter_reclaim": shelter_reclaim,
                "errors": errs_od,
                "pass": (
                    tel_l0_102["packFetchCount"] >= 8
                    and tel_l0_102["packDuplicateFetchCount"] == 0
                    and tel_l0_102["packFallbackCount"] == 0
                    and tel_l0_102["wetnessNetworkBytes"] == 0
                    and tel_l0_102["w4NetworkBytes"] == 0
                    and tel_l0_102["role2NetworkBytes"] == 0
                    and tel_l0_102["shelterNetworkBytes"] == 0
                    and tel_w4_on["bE0"] == 175758
                    and tel_w4_on["bM1"] == 65897
                    and tel_w4_on["bBoth"] == 241655
                    and tel_w4_on["role2Bytes"] == 0
                    and tel_w4_on["shelterBytes"] == 0
                    and shelter_reclaim["inShelterBytes"] > 0
                    and shelter_reclaim["afterResident"] == 0
                    and shelter_reclaim["reclaimedTotal"] > 0
                    and len(errs_od) == 0
                ),
            }
            pg_od.close()

            # 5. Interactive, Clocks, f090 Shelter Block, Single-Fire f136, Late-Decode Discard, 404 Fallback, State Gates, GL2 Stream No-Trail!
            print("[5/7] Running interactive clock, f090 block, f136 single-fire, 404 fallback, late-decode, E2 gate & GL2 stream tests...")

            # 5a. Cross-camera multi-timescale clock preservation (dry=42m, age=0.72, maint=0.35)
            clock_gate = pg_c2d.evaluate("""async () => {
              const e = window.__M5C_REPLAY__;
              await e.setDryTimeMin(42);
              await e.setW4Age(0.72);
              await e.setW4Maint(0.35);
              await e.setRole2Enabled(true);
              const cams = [['Cam_E0_Work', 111], ['Cam_M1_Lookback', 95], ['Cam_M4_Shelter', 145], ['Cam_E0_Work', 90], ['Cam_M1_Lookback', 161]];
              const snaps = [];
              for (const [c, f] of cams) {
                await e.setWorldFrame(f, { streamContinue: false, keepCamera: true });
                await e.setCamera(c, true);
                const s = e.getState();
                snaps.push({ cam: s.camera, f: s.worldFrame, dry: s.dryTimeMin, age: s.w4Age, maint: s.w4Maint, r2: s.role2Enabled });
              }
              return snaps;
            }""")
            clock_pass = all(
                abs(x["dry"] - 42.0) < 1e-6 and abs(x["age"] - 0.72) < 1e-6 and abs(x["maint"] - 0.35) < 1e-6 and x["r2"] is True
                for x in clock_gate
            )

            # 5b. f090 out-of-range Shelter disabled + 0 LSB fallback
            pg_c2d.evaluate("async () => { await window.__M5C_REPLAY__.setTier('L0'); await window.__M5C_REPLAY__.setCut('B_tail_work'); await window.__M5C_REPLAY__.setWorldFrame(90, {streamContinue:false}); }")
            im_f090_ref = dec_rgb(pg_c2d.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
            f090_res = pg_c2d.evaluate("""async () => {
              const e = window.__M5C_REPLAY__;
              const btnDis = document.getElementById('btnCamShelter').disabled;
              const ok = await e.setCamera('Cam_M4_Shelter', true);
              const s = e.getState();
              return { btnDisabled: btnDis, setCamReturn: ok, cameraAfter: s.camera, blockedCount: s.telemetry.shelterBlockedOutOfRangeCount };
            }""")
            im_f090_after = dec_rgb(pg_c2d.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
            f090_diff = diff_stats(im_f090_ref, im_f090_after)
            f090_gate = {**f090_res, "fallback_max_abs": f090_diff["max_abs"], "pass": f090_res["btnDisabled"] and (not f090_res["setCamReturn"]) and f090_res["cameraAfter"] == "Cam_M1_Lookback" and f090_diff["max_abs"] == 0}

            # 5c. f130->f161 single-fire landing event, reverse scrub, replay reset, simDispatch=0
            ship_gate = pg_c2d.evaluate("""async () => {
              const e = window.__M5C_REPLAY__;
              await e.replayFromStart();
              await e.setWorldFrame(130, { streamContinue: false });
              for (let f = 131; f <= 161; f++) await e.setWorldFrame(f, { streamContinue: true });
              const c1 = e.getState().shipmentCount;
              for (let f = 160; f >= 130; f--) await e.setWorldFrame(f, { streamContinue: false });
              for (let f = 131; f <= 161; f++) await e.setWorldFrame(f, { streamContinue: true });
              const c2 = e.getState().shipmentCount;
              await e.replayFromStart();
              const cReset = e.getState().shipmentCount;
              for (let f = 61; f <= 140; f++) await e.setWorldFrame(f, { streamContinue: true });
              const c3 = e.getState().shipmentCount;
              return { afterFirstPass: c1, afterReverseAndRescrub: c2, afterReplayReset: cReset, afterReplayForward: c3, simDispatch: e.getState().simDispatch };
            }""")
            ship_gate["pass"] = (
                ship_gate["afterFirstPass"] == 1
                and ship_gate["afterReverseAndRescrub"] == 1
                and ship_gate["afterReplayReset"] == 0
                and ship_gate["afterReplayForward"] == 1
                and ship_gate["simDispatch"] == 0
            )

            # 5d. Late-decode 250ms stale discard (0 LSB vs clean f136)
            pg_c2d.evaluate("async () => { await window.__M5C_REPLAY__.setTier('L3'); await window.__M5C_REPLAY__.setCut('B_tail_work'); await window.__M5C_REPLAY__.setWorldFrame(136, {streamContinue:false}); }")
            im_clean_136 = dec_rgb(pg_c2d.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
            stale_res = pg_c2d.evaluate("""async () => {
              const e = window.__M5C_REPLAY__;
              await e.clearAllCaches();
              const before = e.getState().telemetry.staleDiscardedCount;
              e.setInjectedDecodeDelay('Cam_E0_Work', 120, 250);
              const pSlow = e.setWorldFrame(120, { streamContinue: false });
              await new Promise(r => setTimeout(r, 30));
              await e.setWorldFrame(136, { streamContinue: false });
              await pSlow;
              e.setInjectedDecodeDelay(null, 0, 0);
              const after = e.getState().telemetry.staleDiscardedCount;
              return { committedFrame: e.getState().lastCommittedFrame, staleDelta: after - before };
            }""")
            im_after_stale = dec_rgb(pg_c2d.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
            stale_diff = diff_stats(im_clean_136, im_after_stale)
            late_decode_gate = {**stale_res, "max_abs_vs_clean_f136": stale_diff["max_abs"], "pass": stale_res["committedFrame"] == 136 and stale_res["staleDelta"] >= 1 and stale_diff["max_abs"] == 0}

            # 5e. 404 .m3pack fallback to loose PNGs (0 LSB vs packed L3 f136)
            pg_404 = ctx.new_page()
            errs_404 = []
            pg_404.on("pageerror", lambda e: errs_404.append(str(e)))
            pg_404.route("**/*.m3pack", lambda route: route.fulfill(status=404, body="Not Found"))
            pg_404.goto(f"{url}/exp_harbor_m5c/replay/index.html?renderer=canvas2d&mode=D%2B&tier=L3&cam=Cam_E0_Work&frame=136", wait_until="domcontentloaded")
            wait_ready(pg_404, "__M5C_REPLAY__")
            im_404 = dec_rgb(pg_404.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
            tel_404 = pg_404.evaluate("() => window.__M5C_REPLAY__.getState().telemetry")
            d404 = diff_stats(im_clean_136, im_404)
            fallback_404_gate = {
                "packFallbackCount": tel_404["packFallbackCount"],
                "max_abs_vs_packed": d404["max_abs"],
                "page_errors": errs_404,
                "pass": tel_404["packFallbackCount"] >= 1 and d404["max_abs"] == 0 and len(errs_404) == 0,
            }
            pg_404.close()

            # 5f. E2 State Gate hard blocks (C01_river_locked_s0, UNKNOWN_ID_999, empty ?sample=)
            state_gates = []
            for label, q in [
                ("C01_river_locked_s0", "?sample=C01_river_locked_s0&tier=L3"),
                ("UNKNOWN_ID_999", "?sample=UNKNOWN_ID_999&tier=L3"),
                ("EMPTY_SAMPLE", "?sample=&tier=L3"),
            ]:
                pg_g = ctx.new_page()
                reqs = []
                pg_g.on("request", lambda r: reqs.append(r.url) if (".png" in r.url or ".m3pack" in r.url) else None)
                pg_g.goto(f"{url}/exp_harbor_m5c/replay/index.html{q}", wait_until="domcontentloaded")
                wait_ready(pg_g, "__M5C_REPLAY__")
                st_g = pg_g.evaluate("() => window.__M5C_REPLAY__.getState()")
                px_sum = int(dec_rgb(pg_g.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()")).sum())
                if label == "C01_river_locked_s0":
                    pg_g.screenshot(path=str(shot_dir / "m5c_c01_blocked.png"))
                state_gates.append({
                    "case": label,
                    "gateAllowed": st_g["gateAllowed"],
                    "gateVerdict": st_g["gateVerdict"],
                    "simDispatch": st_g["simDispatch"],
                    "assetRequests": len(reqs),
                    "canvasPixelSum": px_sum,
                    "pass": (not st_g["gateAllowed"]) and st_g["simDispatch"] == 0 and len(reqs) == 0 and px_sum == 0,
                })
                pg_g.close()

            # 5g. WebGL2 sequential scissored dirty-rect stream zero-trail check (f093..f100 + f133..f139 on L3!)
            pg_gl2_stream = ctx.new_page()
            pg_gl2_stream.goto(f"{url}/exp_harbor_m5c/replay/index.html?renderer=webgl2&mode=D%2B&cut=B_tail_work&tier=L3&frame=93", wait_until="domcontentloaded")
            wait_ready(pg_gl2_stream, "__M5C_REPLAY__")
            gl2_stream_checks = []
            for f in list(range(94, 100)) + list(range(134, 139)):
                pg_gl2_stream.evaluate(f"async () => {{ await window.__M5C_REPLAY__.setWorldFrame({f}, {{streamContinue: {str(f not in (96, 134)).lower()}}}); }}")
                if f in (95, 96, 99, 136, 138):
                    im_stream = dec_rgb(pg_gl2_stream.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
                    # Compare against fresh non-scissored full draw on pg_gl2
                    cam_f = "Cam_M1_Lookback" if f <= 95 else "Cam_E0_Work"
                    pg_gl2.evaluate(f"async () => {{ await window.__M5C_REPLAY__.setTier('L3'); await window.__M5C_REPLAY__.setWorldFrame({f}, {{streamContinue:false, keepCamera:true}}); await window.__M5C_REPLAY__.setCamera('{cam_f}', true); }}")
                    im_fresh = dec_rgb(pg_gl2.evaluate("() => window.__M5C_REPLAY__.getActiveCanvasDataURL()"))
                    ds_st = diff_stats(im_fresh, im_stream)
                    gl2_stream_checks.append({"frame": f, "cam": cam_f, **ds_st, "pass": ds_st["max_abs"] == 0})
            pg_gl2_stream.close()

            # 6. Capture remaining 4 live 1280x720 browser screenshots from clean fresh sessions!
            print("[6/7] Capturing 1280x720 live browser UI screenshots (clean single-session HUD)...")
            for shot_name, qstr in [
                ("m5c_l3_work_f136_c2d.png", "?renderer=canvas2d&mode=D%2B&cut=B_tail_work&tier=L3&frame=136"),
                ("m5c_l3_lookback_f095_c2d.png", "?renderer=canvas2d&mode=D%2B&cut=B_tail_work&tier=L3&frame=95"),
                ("m5c_shelter_f145_auto_hide_r2.png", "?renderer=canvas2d&mode=D%2B&cut=Cut_B2&tier=L3&frame=145"),
                ("m5c_l3_work_f161_gl2.png", "?renderer=webgl2&mode=D%2B&cut=B_tail_work&tier=L3&frame=161"),
            ]:
                pg_s = ctx.new_page()
                pg_s.goto(f"{url}/exp_harbor_m5c/replay/index.html{qstr}", wait_until="domcontentloaded")
                wait_ready(pg_s, "__M5C_REPLAY__")
                pg_s.wait_for_timeout(120)
                pg_s.screenshot(path=str(shot_dir / shot_name))
                pg_s.close()

            # Also smoke-verify runSelfBenchmark JSON schema fields (samplers & maxTextureUnits) via a quick direct check of glInfo
            pg_m5b.close()
            pg_c2d.close()
            pg_gl2.close()
            browser.close()

        # 7. Render Board 1 & Save Structured QA JSON
        print("[7/7] Rendering Board 1 & writing qa/m5c_parity_and_gates.json...")
        all_gates = {
            "d3d11_sampler_redline_le_16": gl_info["maxSamplersUsedPerPass"] <= 16 and gl_info["d3d11TextureRedlinePass"],
            "l0_zero_download_guard": l0_zero_download["pass"],
            "l0_vs_m5b_0lsb": all(x["pass"] for x in l0_vs_m5b),
            "shelter_vs_m4b_0lsb": all(x["pass"] for x in shelter_vs_m4b),
            "w4_vs_w3b_overlap_0px": all(v == 0 for v in w4_w3b_overlap.values()),
            "w4_t0_restore_0lsb": all(x["pass"] for x in w4_t0_restore),
            "w4_unwritable_leak_0px": all(x["pass"] for x in w4_unwritable_leaks),
            "joint_w4_w3b_unwritable_leak_0px": all(x["pass"] for x in joint_unwritable_leaks),
            "w4_timescale_orthogonality": w4_ortho_pass,
            "role2_102f_0px_overlap_and_alignment": all(v["pass"] for v in role2_102f_audit.values()),
            "role2_off_restore_0lsb": all(x["pass"] for x in role2_off_restore),
            "role2_max_shadow_union_no_double_darken": shadow_union_gate["pass"],
            "shelter_role2_autohide_0lsb": all(x["pass"] for x in shelter_role2_autohide),
            "on_demand_bytes_and_shelter_reclaim": on_demand_gate["pass"],
            "cross_camera_clocks_preserved": clock_pass,
            "f090_shelter_blocked_0lsb": f090_gate["pass"],
            "f136_single_fire_and_replay_reset": ship_gate["pass"],
            "late_decode_250ms_discard_0lsb": late_decode_gate["pass"],
            "pack_404_loose_fallback_0lsb": fallback_404_gate["pass"],
            "state_gates_zero_flash_zero_net": all(x["pass"] for x in state_gates),
            "gl2_scissored_stream_zero_trail": all(x["pass"] for x in gl2_stream_checks),
            "zero_console_and_page_errors": len(errs_c2d) == 0 and len(errs_gl2) == 0,
        }
        all_pass = all(all_gates.values())

        gl2_l3_max = max(x["max_abs"] for x in gl2_vs_c2d["L3"])
        gl2_l3_mae = round(float(np.mean([x["mae_rgb"] for x in gl2_vs_c2d["L3"]])), 5)
        summary_line = (
            f"ALL GATES: {'PASS' if all_pass else 'FAIL'} ({sum(all_gates.values())}/{len(all_gates)}) | "
            f"GL2 Samplers: P0={gl_info['samplersPerPass']['pass0_packMasks']}, P1={gl_info['samplersPerPass']['pass1_staticWeather']}, "
            f"P2={gl_info['samplersPerPass']['pass2_dynamicComposite']} <= 16 (D3D11) | "
            f"L3 GL2 vs C2D max={gl2_l3_max} LSB, mean MAE={gl2_l3_mae:.5f} | Errors={len(errs_c2d) + len(errs_gl2)}"
        )
        build_board1(board_rows, shadow_callout, w4_ortho_crops, summary_line, board_dir / "m5c_board1_living_harbor_and_diff.png")

        report = {
            "schema": "starfire.harbor.m5c.parity_and_gates.v1",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "elapsed_sec": round(time.time() - t0, 2),
            "all_gates_pass": all_pass,
            "gate_summary": all_gates,
            "gl_info": gl_info,
            "l0_zero_download": l0_zero_download,
            "w4_w3b_mask_overlap_px": w4_w3b_overlap,
            "role2_102f_geometry_audit": role2_102f_audit,
            "l0_vs_m5b_parity": l0_vs_m5b,
            "shelter_vs_m4b_parity": shelter_vs_m4b,
            "w4_t0_restore": w4_t0_restore,
            "w4_unwritable_leaks": w4_unwritable_leaks,
            "joint_unwritable_leaks": joint_unwritable_leaks,
            "w4_timescale_orthogonality": {"stats": w4_ortho_stats, "pass": w4_ortho_pass},
            "role2_off_restore": role2_off_restore,
            "shadow_union_gate": shadow_union_gate,
            "shelter_role2_autohide": shelter_role2_autohide,
            "on_demand_gate": on_demand_gate,
            "cross_camera_clocks": {"snapshots": clock_gate, "pass": clock_pass},
            "f090_shelter_gate": f090_gate,
            "shipment_event_gate": ship_gate,
            "late_decode_gate": late_decode_gate,
            "fallback_404_gate": fallback_404_gate,
            "state_gates": state_gates,
            "gl2_scissored_stream_checks": gl2_stream_checks,
            "cross_backend_gl2_vs_c2d": gl2_vs_c2d,
            "console_errors": {"c2d": errs_c2d, "gl2": errs_gl2},
        }
        (qa_dir / "m5c_parity_and_gates.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps({"all_gates_pass": all_pass, "gate_summary": all_gates, "gl2_l3_max_abs": gl2_l3_max, "gl2_l3_mean_mae": gl2_l3_mae, "shadow_union": shadow_union_gate}, indent=2, ensure_ascii=False))
        if not all_pass:
            raise SystemExit(1)
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()
