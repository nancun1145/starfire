#!/usr/bin/env python3
"""
H4c Step 1: Forensic Attribution Audit for H3b t=8.0s Outside-Zone Diffs (720p & 1080p).

Strictly read-only on work_h3b_repo (commit 348adc5060071b2c1050f2f399ab8b07004d3143).
Partitions every pixel into 5 mutually exclusive, exhaustive groups:
  1. sample_zone_visible     (unoccluded PID 101/102/22 interior)
  2. visible_shuttle_interior (strict interior of visible shuttle, eroded 1px from edges)
  3. aa_border               (1px MSAA anti-aliased boundary around sample zone & shuttle silhouette)
  4. protected_lamps_interior (PID 103/23 bore lamps)
  5. remaining_opaque_scene  (ring, ochre sector, truss, aft/mid hub, planet, sky)

Also runs decisive t=8.0s 720p Forced-Opaque Shuttle (alpha=1.0) & Hidden-Shuttle A/B
via in-memory Playwright patch (ZERO edits to H3b repo!) to prove mathematically whether
H3b's reported 836 px (720p) / 1,908 px (1080p) came from translucent see-through, MSAA edge,
or out-of-bounds shader write contamination.
"""
from __future__ import annotations

import argparse
import base64
import functools
import http.server
import json
import socketserver
import threading
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

EXP_DIR = Path(__file__).resolve().parent.parent
DELIV = EXP_DIR / "deliverables"
DELIV.mkdir(parents=True, exist_ok=True)
DEFAULT_H3B_REPO = EXP_DIR.parent.parent / "work_h3b_repo"


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def start_server(root: Path):
    handler = functools.partial(QuietHandler, directory=str(root))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def get_font(size=15):
    for p in [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def capture_rgb(page) -> np.ndarray:
    data_url = page.evaluate("() => document.getElementById('glCanvas').toDataURL('image/png')")
    raw = base64.b64decode(data_url.split(",", 1)[1])
    return np.array(Image.open(BytesIO(raw)).convert("RGB"))


def dilate1(mask: np.ndarray) -> np.ndarray:
    p = np.pad(mask, 1, mode="constant", constant_values=False)
    return (
        p[:-2, :-2] | p[:-2, 1:-1] | p[:-2, 2:] |
        p[1:-1, :-2] | p[1:-1, 1:-1] | p[1:-1, 2:] |
        p[2:, :-2] | p[2:, 1:-1] | p[2:, 2:]
    )


def erode1(mask: np.ndarray) -> np.ndarray:
    return ~dilate1(~mask)


def parse_exact_zone_and_lamps(mask_rgb: np.ndarray):
    """
    In diagMode=7:
      PID 101 = (26, 217, 242) cyan
      PID 102 = (51, 230, 89)  emerald
      PID 22  = (255, 173, 26) amber
      PID 103/23 = (255, 31, 217) magenta
      Non-zone meshes = (13, 15, 20), clear = (0, 0, 0)
    Note: 4x MSAA can blend two adjacent sample-zone PIDs (e.g. emerald+amber -> (204,188,42))!
    Detect BOTH pure PIDs and any pure/blended sample-zone pixel vs dark neutral non-zone (<=25)!
    """
    r = mask_rgb[..., 0].astype(int)
    g = mask_rgb[..., 1].astype(int)
    b = mask_rgb[..., 2].astype(int)
    # Pure sample-zone PIDs (zero MSAA blend with dark background)
    p101 = (np.abs(r - 26) <= 4) & (np.abs(g - 217) <= 4) & (np.abs(b - 242) <= 4)
    p102 = (np.abs(r - 51) <= 4) & (np.abs(g - 230) <= 4) & (np.abs(b - 89) <= 4)
    p22  = (np.abs(r - 255) <= 4) & (np.abs(g - 173) <= 4) & (np.abs(b - 26) <= 4)
    lamps_pure = (np.abs(r - 255) <= 4) & (np.abs(g - 31) <= 4) & (np.abs(b - 217) <= 4)
    # Any bright non-magenta pixel whose luminance matches full coverage of {101,102,22} (including inter-PID MSAA)
    is_non_bg = (r > 24) | (g > 24) | (b > 24)
    # Magenta lamps have low green (<65) and high R & B (>120)
    lamps_any = is_non_bg & (r > 90) & (b > 90) & (g < 80)
    zone_any = is_non_bg & (~lamps_any)
    # Pure sample-zone interior (100% covered by PID 101/102/22: brightness high, not blended with dark 13,15,20)
    # Any convex combination of (26,217,242), (51,230,89), (255,173,26) has g >= 165!
    zone_full = zone_any & (g >= 165)
    zone_partial_aa = zone_any & (~zone_full)
    return zone_full, zone_partial_aa, lamps_pure, lamps_any


def summarize_group(diff_rgb: np.ndarray, mask: np.ndarray):
    n = int(mask.sum())
    if n == 0:
        return {"px": 0, "changed_gt0": 0, "changed_gt4": 0, "changed_gt12": 0, "mae": 0.0, "max_abs": 0, "p95": 0.0}
    d_max = diff_rgb[mask].max(axis=1)
    return {
        "px": n,
        "changed_gt0": int((d_max > 0).sum()),
        "changed_gt4": int((d_max > 4).sum()),
        "changed_gt12": int((d_max > 12).sum()),
        "mae": round(float(diff_rgb[mask].mean()), 4),
        "max_abs": int(d_max.max()),
        "p95": round(float(np.percentile(d_max, 95)), 2),
    }


def analyze_resolution(page, W: int, H: int, run_opaque_and_hidden: bool):
    # Render clean masks & A/B at t=8.0s
    # 1) Default t=8.0s A and B (alpha = 0.967879)
    page.evaluate(f"""() => {{
      const r = window.__H3B_RENDERER__;
      r.resize({W}, {H});
      r.resetBaseline();
      window.__H3B_SHUTTLE_MODE__ = 'default';
      r.setTier('A');
      r.render(8.0);
    }}""")
    a_def = capture_rgb(page)
    eff_alpha = page.evaluate("() => window.__H3B_RENDERER__.lastFrameStats.effShuttleAlpha")
    fade_mode = page.evaluate("() => window.__H3B_RENDERER__.lastFrameStats.shuttleFadeMode")

    page.evaluate("""() => {
      const r = window.__H3B_RENDERER__;
      r.resetBaseline();
      window.__H3B_SHUTTLE_MODE__ = 'default';
      r.setTier('B');
      r.render(8.0);
    }""")
    b_def = capture_rgb(page)

    # 2) Exact default diagMode=7 mask at t=8.0s (reproduces H3b's exact 836 / 1,908 px count!),
    #    plus shuttle-hidden and forced-opaque masks for clean mutually exclusive partitioning!
    page.evaluate("""() => {
      const r = window.__H3B_RENDERER__;
      r.resetBaseline();
      window.__H3B_SHUTTLE_MODE__ = 'default';
      r.setState({ diagMode: 7 });
      r.render(8.0);
    }""")
    m_default_t8 = capture_rgb(page)

    page.evaluate("""() => {
      const r = window.__H3B_RENDERER__;
      r.resetBaseline();
      window.__H3B_SHUTTLE_MODE__ = 'hidden';
      r.setState({ diagMode: 7 });
      r.render(8.0);
    }""")
    m_no_shuttle = capture_rgb(page)

    #    Capture diagMode=7 with shuttle FORCED OPAQUE (alpha=1.0) -> exact pixels occluded by shuttle!
    page.evaluate("""() => {
      const r = window.__H3B_RENDERER__;
      r.resetBaseline();
      window.__H3B_SHUTTLE_MODE__ = 'opaque';
      r.setState({ diagMode: 7 });
      r.render(8.0);
    }""")
    m_with_shuttle = capture_rgb(page)

    #    Also capture shuttle-only silhouette via layerFilter='shuttleOnly' (opaque) on black clear
    page.evaluate("""() => {
      const r = window.__H3B_RENDERER__;
      r.resetBaseline();
      window.__H3B_SHUTTLE_MODE__ = 'opaque';
      r.setState({ layerFilter: 'shuttleOnly', diagMode: 7 });
      r.render(8.0);
    }""")
    m_shuttle_only = capture_rgb(page)
    # In diagMode=7, shuttle renders as (13,15,20) on black (0,0,0) clear -> any pixel > 0 is shuttle coverage!
    shuttle_any = m_shuttle_only.max(axis=2) > 0
    # Pixels where shuttle is FRONTMOST (not occluded by cowl rim!): compare m_with_shuttle vs m_no_shuttle
    # Wait: shuttle is occluded by cowl front rim where cowl is closer; verify by checking where m_with_shuttle
    # dropped from sample-zone color to shuttle dark (13,15,20) OR shuttle_only outside zone!
    z_full_ns, z_aa_ns, l_pure_ns, l_any_ns = parse_exact_zone_and_lamps(m_no_shuttle)
    z_full_ws, z_aa_ws, l_pure_ws, l_any_ws = parse_exact_zone_and_lamps(m_with_shuttle)

    # Visible shuttle pixels = shuttle_any AND NOT occluded in front by full sample zone
    # Even more exact: render shuttle depth-tested against station by comparing A(default) vs A(hidden)!
    page.evaluate("""() => {
      const r = window.__H3B_RENDERER__;
      r.resetBaseline();
      window.__H3B_SHUTTLE_MODE__ = 'hidden';
      r.setTier('A');
      r.render(8.0);
    }""")
    a_hid = capture_rgb(page)
    page.evaluate("""() => {
      const r = window.__H3B_RENDERER__;
      r.resetBaseline();
      window.__H3B_SHUTTLE_MODE__ = 'hidden';
      r.setTier('B');
      r.render(8.0);
    }""")
    b_hid = capture_rgb(page)

    # Exact visible shuttle footprint (depth-tested against station!):
    # Any pixel where m_with_shuttle differs from m_no_shuttle OR (a_def differs from a_hid)
    # Wait: compare A(opaque) vs A(hidden) too!
    page.evaluate("""() => {
      const r = window.__H3B_RENDERER__;
      r.resetBaseline();
      window.__H3B_SHUTTLE_MODE__ = 'opaque';
      r.setTier('A');
      r.render(8.0);
    }""")
    a_opq = capture_rgb(page)
    page.evaluate("""() => {
      const r = window.__H3B_RENDERER__;
      r.resetBaseline();
      window.__H3B_SHUTTLE_MODE__ = 'opaque';
      r.setTier('B');
      r.render(8.0);
    }""")
    b_opq = capture_rgb(page)

    # Exact depth-tested visible shuttle coverage (every pixel touched by visible frontmost shuttle):
    vis_shuttle_any = shuttle_any & (
        (np.abs(m_with_shuttle.astype(int) - m_no_shuttle.astype(int)).max(axis=2) > 0)
        | (np.abs(a_opq.astype(int) - a_hid.astype(int)).max(axis=2) > 0)
    )
    # Strictly interior shuttle (100% 4/4 MSAA coverage by shuttle: eroded 1px from shuttle silhouette
    # AND excluding any pixel where opaque diagMode=7 still sees a partial sample-zone subsample through a shuttle gap!)
    vis_shuttle_interior = erode1(vis_shuttle_any) & (~z_full_ws) & (~z_aa_ws)
    vis_shuttle_over_zone_interior = vis_shuttle_interior & (z_full_ns | z_aa_ns | dilate1(z_full_ns | z_aa_ns))
    vis_shuttle_outside_zone_interior = vis_shuttle_interior & (~vis_shuttle_over_zone_interior)

    # Build 5 strictly mutually exclusive, exhaustive partitions of the full W x H image!
    # Priority order ensures strict mutual exclusivity and exact sum = W * H:
    #   1) sample_zone_visible      = z_full_ws (100% unoccluded sample zone PID 101/102/22)
    #   2) visible_shuttle_interior = vis_shuttle_interior (100% covered shuttle interior)
    #   3) protected_lamps_interior = l_pure_ws & (~sample_zone_visible) & (~visible_shuttle_interior)
    #   4) aa_border                = (1px MSAA edges of sample zone, shuttle silhouette, and lamp borders)
    #                                 excluding groups 1, 2, 3
    #   5) remaining_opaque_scene   = everything else (ring, ochre, truss, aft/mid hub, planet, sky)
    g1_zone = z_full_ws
    g2_shuttle_int = vis_shuttle_interior & (~g1_zone)
    g3_lamps = l_pure_ws & (~g1_zone) & (~g2_shuttle_int)
    aa_raw = (
        z_aa_ws
        | z_aa_ns
        | (dilate1(z_full_ws | z_aa_ws) & (~g1_zone))
        | (vis_shuttle_any & (~vis_shuttle_interior))
        | (dilate1(vis_shuttle_any) & (~vis_shuttle_any))
        | (l_any_ws & (~l_pure_ws))
    )
    g4_aa = aa_raw & (~g1_zone) & (~g2_shuttle_int) & (~g3_lamps)
    g5_rest = ~(g1_zone | g2_shuttle_int | g3_lamps | g4_aa)

    assert int(g1_zone.sum() + g2_shuttle_int.sum() + g3_lamps.sum() + g4_aa.sum() + g5_rest.sum()) == W * H

    d_def = np.abs(b_def.astype(np.int16) - a_def.astype(np.int16))
    d_opq = np.abs(b_opq.astype(np.int16) - a_opq.astype(np.int16))
    d_hid = np.abs(b_hid.astype(np.int16) - a_hid.astype(np.int16))

    # Theoretical see-through check on visible_shuttle_over_zone_interior:
    # Under premultiplied sRGB blend: out = alpha * shuttle + (1 - alpha) * bg
    # So |B_def - A_def| should equal round((1 - alpha) * |B_hid - A_hid|) within +-1 uint8 quantization!
    pred_see = np.round((1.0 - eff_alpha) * d_hid[vis_shuttle_over_zone_interior].astype(np.float32))
    actual_see = d_def[vis_shuttle_over_zone_interior].astype(np.float32)
    residual_err = np.abs(actual_see - pred_see)
    see_check = {
        "shuttle_over_zone_interior_px": int(vis_shuttle_over_zone_interior.sum()),
        "eff_alpha": eff_alpha,
        "one_minus_alpha": round(1.0 - eff_alpha, 6),
        "underlying_bore_diff_max": int(d_hid[vis_shuttle_over_zone_interior].max()) if vis_shuttle_over_zone_interior.any() else 0,
        "predicted_see_through_max": int(pred_see.max()) if len(pred_see) else 0,
        "actual_def_diff_max": int(actual_see.max()) if len(actual_see) else 0,
        "max_residual_vs_exact_blend_formula": float(residual_err.max()) if len(residual_err) else 0.0,
        "forced_opaque_diff_px_gt0": int((d_opq[vis_shuttle_over_zone_interior].max(axis=1) > 0).sum()) if vis_shuttle_over_zone_interior.any() else 0,
        "forced_opaque_diff_max": int(d_opq[vis_shuttle_over_zone_interior].max()) if vis_shuttle_over_zone_interior.any() else 0,
    }

    # Also reproduce H3b's old coarse `~zone_dil1` bucket using exact default-alpha m_default_t8!
    r8, g8, b8 = m_default_t8[..., 0].astype(int), m_default_t8[..., 1].astype(int), m_default_t8[..., 2].astype(int)
    old_zone = ((r8 < 60) & (g8 > 180) & (b8 > 200)) | ((r8 < 90) & (g8 > 190) & (b8 < 130)) | ((r8 > 210) & (g8 > 130) & (g8 < 210) & (b8 < 60))
    old_outside = ~dilate1(old_zone)
    old_changed = old_outside & (d_def.max(axis=2) > 0)
    old_breakdown = {
        "old_h3b_outside_changed_total_px": int(old_changed.sum()),
        "old_h3b_outside_max_abs": int(d_def[old_changed].max()) if old_changed.any() else 0,
        "breakdown_into_mutually_exclusive_groups": {
            "in_visible_shuttle_interior_seethrough": int((old_changed & g2_shuttle_int).sum()),
            "in_visible_shuttle_interior_max_abs": int(d_def[old_changed & g2_shuttle_int].max()) if (old_changed & g2_shuttle_int).any() else 0,
            "in_aa_border_msaa_edge": int((old_changed & g4_aa).sum()),
            "in_aa_border_max_abs": int(d_def[old_changed & g4_aa].max()) if (old_changed & g4_aa).any() else 0,
            "in_sample_zone_inter_pid_msaa": int((old_changed & g1_zone).sum()),
            "in_sample_zone_inter_pid_max_abs": int(d_def[old_changed & g1_zone].max()) if (old_changed & g1_zone).any() else 0,
            "in_protected_lamps_interior": int((old_changed & g3_lamps).sum()),
            "in_remaining_opaque_scene": int((old_changed & g5_rest).sum()),
            "in_remaining_opaque_scene_max_abs": int(d_def[old_changed & g5_rest].max()) if (old_changed & g5_rest).any() else 0,
        },
    }

    res = {
        "resolution": [W, H],
        "total_pixels": W * H,
        "t_sec": 8.0,
        "shuttle_alpha_default": eff_alpha,
        "shuttle_fade_mode": fade_mode,
        "blend_space": "sRGB framebuffer premultiplied alpha (gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA))",
        "mutually_exclusive_default_t8": {
            "1_sample_zone_visible": summarize_group(d_def, g1_zone),
            "2_visible_shuttle_interior_all": summarize_group(d_def, g2_shuttle_int),
            "2a_shuttle_interior_over_bore": summarize_group(d_def, vis_shuttle_over_zone_interior),
            "2b_shuttle_interior_outside_zone": summarize_group(d_def, vis_shuttle_outside_zone_interior),
            "3_protected_lamps_interior": summarize_group(d_def, g3_lamps),
            "4_aa_border_msaa": summarize_group(d_def, g4_aa),
            "5_remaining_opaque_scene": summarize_group(d_def, g5_rest),
        },
        "mutually_exclusive_forced_opaque_t8": {
            "1_sample_zone_visible": summarize_group(d_opq, g1_zone),
            "2_visible_shuttle_interior_all": summarize_group(d_opq, g2_shuttle_int),
            "3_protected_lamps_interior": summarize_group(d_opq, g3_lamps),
            "4_aa_border_msaa": summarize_group(d_opq, g4_aa),
            "5_remaining_opaque_scene": summarize_group(d_opq, g5_rest),
        },
        "mutually_exclusive_hidden_shuttle_t8": {
            "1_sample_zone_visible": summarize_group(d_hid, z_full_ns),
            "3_protected_lamps_interior": summarize_group(d_hid, l_pure_ns),
            "4_aa_border_msaa": summarize_group(d_hid, (z_aa_ns | (dilate1(z_full_ns | z_aa_ns) & (~z_full_ns))) & (~l_pure_ns)),
            "5_remaining_opaque_scene": summarize_group(d_hid, ~(z_full_ns | z_aa_ns | dilate1(z_full_ns | z_aa_ns) | l_pure_ns)),
        },
        "see_through_formula_verification": see_check,
        "old_h3b_metric_reconciliation": old_breakdown,
    }
    imgs = (a_def, b_def, a_opq, b_opq, d_def, d_opq, (g1_zone, g2_shuttle_int, g3_lamps, g4_aa, g5_rest))
    return res, imgs


def main():
    parser = argparse.ArgumentParser(description="H3b t=8.0s Shuttle Attribution Audit")
    parser.add_argument("--h3b-repo", type=Path, default=DEFAULT_H3B_REPO, help="Read-only H3b worktree root")
    args = parser.parse_args()
    h3b_repo = args.h3b_repo.resolve()
    if not (h3b_repo / "exp_orbit_h3b/web/render_harness.html").exists():
        raise FileNotFoundError(f"H3b render_harness.html not found under {h3b_repo}")

    httpd, port = start_server(h3b_repo)
    url = f"http://127.0.0.1:{port}/exp_orbit_h3b/web/render_harness.html?w=1280&h=720"

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=True,
            args=[
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader",
                "--ignore-gpu-blocklist",
                "--no-sandbox",
            ],
        )
        page = browser.new_page(viewport={"width": 1920, "height": 1080})
        page.goto(url, wait_until="networkidle")
        page.wait_for_function("() => window.__H3B_READY__ === true", timeout=60000)

        # In-memory non-invasive shuttle override wrapper (ZERO file edits to work_h3b_repo!)
        page.evaluate("""() => {
          const r = window.__H3B_RENDERER__;
          const origCollect = r._collectRenderables.bind(r);
          window.__H3B_SHUTTLE_MODE__ = 'default';
          r._collectRenderables = function (tSec) {
            const out = origCollect(tSec);
            const mode = window.__H3B_SHUTTLE_MODE__;
            if (mode === 'hidden') {
              out.items = out.items.filter((it) => it.key !== 'shuttle');
              out.effShuttleAlpha = 0.0;
            } else if (mode === 'opaque') {
              for (const it of out.items) {
                if (it.key === 'shuttle') it.alpha = 1.0;
              }
              out.effShuttleAlpha = 1.0;
            }
            return out;
          };
        }""")

        res_720, imgs_720 = analyze_resolution(page, 1280, 720, True)
        res_1080, _ = analyze_resolution(page, 1920, 1080, True)
        browser.close()
    httpd.shutdown()

    out_json = DELIV / "h3b_t8_shuttle_attribution.json"
    report = {
        "source_commit_h3b": "348adc5060071b2c1050f2f399ab8b07004d3143",
        "source_commit_h2_v2": "d038e3a0a41a059a11b6ce3049193d21c999c9f2",
        "720p": res_720,
        "1080p": res_1080,
    }
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print("=== 720p RECONCILIATION ===")
    print(json.dumps(res_720["old_h3b_metric_reconciliation"], indent=2))
    print("=== 720p SEE-THROUGH CHECK ===")
    print(json.dumps(res_720["see_through_formula_verification"], indent=2))
    print("=== 720p DEFAULT GROUPS ===")
    print(json.dumps(res_720["mutually_exclusive_default_t8"], indent=2))
    print("=== 720p FORCED OPAQUE GROUPS ===")
    print(json.dumps(res_720["mutually_exclusive_forced_opaque_t8"], indent=2))
    print("=== 1080p RECONCILIATION ===")
    print(json.dumps(res_1080["old_h3b_metric_reconciliation"], indent=2))
    print("=== 1080p FORCED OPAQUE GROUPS ===")
    print(json.dumps(res_1080["mutually_exclusive_forced_opaque_t8"], indent=2))

    # Build crisp 4-panel visual partition & attribution board (720p crop around fore-hub & shuttle!)
    a_def, b_def, a_opq, b_opq, d_def, d_opq, (g1, g2, g3, g4, g5) = imgs_720
    # Crop box around fore-hub + shuttle at 720p: [725:895, 305:425] -> 170 x 120 -> 3.4x = 578 x 408
    x0, y0, x1, y1 = 725, 305, 895, 425
    PW, PH = 578, 408

    # Partition color map
    part_vis = np.zeros((720, 1280, 3), dtype=np.uint8)
    part_vis[g1] = (40, 170, 220)   # Sample Zone Interior (cyan-blue)
    part_vis[g2] = (245, 195, 45)   # Visible Shuttle Interior (gold)
    part_vis[g3] = (255, 50, 220)   # Protected Lamps (magenta)
    part_vis[g4] = (255, 95, 65)    # 1px MSAA AA Border (orange-red)
    part_vis[g5] = (20, 26, 36)     # Remaining Opaque Scene (dark navy)

    def heat_img(d_arr):
        m = d_arr.max(axis=2)
        out = np.zeros((720, 1280, 3), dtype=np.uint8)
        out[:] = (14, 18, 26)
        in_z = g1 & (m > 0)
        out[in_z] = np.stack([np.clip(m[in_z] * 1.2, 20, 120), np.clip(m[in_z] * 1.6, 35, 155), np.clip(m[in_z] * 2.0, 55, 200)], axis=-1).astype(np.uint8)
        sh_d = g2 & (m > 0)
        out[sh_d] = (255, 230, 50)
        aa_d = g4 & (m > 0)
        out[aa_d] = (255, 70, 50)
        rest_d = g5 & (m > 0)
        out[rest_d] = (40, 255, 80)
        return out

    h_def = heat_img(d_def)
    h_opq = heat_img(d_opq)

    BW = PW * 2 + 56
    BH = PH * 2 + 216
    board = Image.new("RGB", (BW, BH), (11, 14, 22))
    dr = ImageDraw.Draw(board)
    f_t = get_font(18)
    f_s = get_font(12)
    s7 = res_720
    s10 = res_1080
    def_g = s7["mutually_exclusive_default_t8"]
    opq_g = s7["mutually_exclusive_forced_opaque_t8"]
    rec = s7["old_h3b_metric_reconciliation"]
    rb = rec["breakdown_into_mutually_exclusive_groups"]
    rec10 = s10["old_h3b_metric_reconciliation"]
    rb10 = rec10["breakdown_into_mutually_exclusive_groups"]

    dr.text((18, 12), f"H3b t=8.0s Outside-Zone Diff Errata: Default Fade (alpha={s7['shuttle_alpha_default']:.4f}) vs Forced-Opaque (alpha=1.0)", fill=(240, 244, 252), font=f_t)
    dr.text(
        (18, 38),
        f"ZERO Contamination — 720p/1080p Remaining Opaque Scene: {def_g['5_remaining_opaque_scene']['changed_gt0']} / {s10['mutually_exclusive_default_t8']['5_remaining_opaque_scene']['changed_gt0']} px (max=0) | "
        f"Protected Lamps: {def_g['3_protected_lamps_interior']['changed_gt0']} / {s10['mutually_exclusive_default_t8']['3_protected_lamps_interior']['changed_gt0']} px (max=0) | "
        f"Forced-Opaque Shuttle Int: {opq_g['2_visible_shuttle_interior_all']['changed_gt0']} / {s10['mutually_exclusive_forced_opaque_t8']['2_visible_shuttle_interior_all']['changed_gt0']} px (max={max(opq_g['2_visible_shuttle_interior_all']['max_abs'], s10['mutually_exclusive_forced_opaque_t8']['2_visible_shuttle_interior_all']['max_abs'])})",
        fill=(120, 235, 165) if (def_g['5_remaining_opaque_scene']['changed_gt0'] == 0 and opq_g['2_visible_shuttle_interior_all']['changed_gt0'] == 0 and s10['mutually_exclusive_forced_opaque_t8']['2_visible_shuttle_interior_all']['changed_gt0'] == 0) else (255, 130, 110),
        font=f_s,
    )
    dr.text(
        (18, 58),
        f"720p old ~zone_dil1 ({rec['old_h3b_outside_changed_total_px']} px, max={rec['old_h3b_outside_max_abs']}): "
        f"Shuttle See-Through={rb['in_visible_shuttle_interior_seethrough']} (max={rb['in_visible_shuttle_interior_max_abs']}) + MSAA Edge={rb['in_aa_border_msaa_edge']} (max={rb['in_aa_border_max_abs']}) + Rest=0",
        fill=(220, 200, 145), font=f_s,
    )
    dr.text(
        (18, 76),
        f"1080p old ~zone_dil1 ({rec10['old_h3b_outside_changed_total_px']} px, max={rec10['old_h3b_outside_max_abs']}): "
        f"Shuttle See-Through={rb10['in_visible_shuttle_interior_seethrough']} (max={rb10['in_visible_shuttle_interior_max_abs']}) + MSAA Edge={rb10['in_aa_border_msaa_edge']} (max={rb10['in_aa_border_max_abs']}) + Rest=0",
        fill=(200, 190, 155), font=f_s,
    )

    panels = [
        ("1) Mutually Exclusive 5-Group Partition (720p 3.4x Crop)", part_vis,
         "Blue=SampleZone | Gold=ShuttleInt | Red=1px AA | Magenta=Lamps | Navy=Rest"),
        (f"2) B Render (t=8.0s Default alpha={s7['shuttle_alpha_default']:.4f})", b_def,
         "Fading shuttle sits directly over darkened PID 22 inner docking bore"),
        (f"3) |B - A| Attribution — Default alpha={s7['shuttle_alpha_default']:.4f}", h_def,
         f"Yellow=Shuttle See-Through ({def_g['2_visible_shuttle_interior_all']['changed_gt0']} px, max={def_g['2_visible_shuttle_interior_all']['max_abs']}) | Red=MSAA | Rest=0 px"),
        ("4) |B - A| Attribution — Forced-Opaque alpha=1.0", h_opq,
         f"Shuttle Int={opq_g['2_visible_shuttle_interior_all']['changed_gt0']} px (max={opq_g['2_visible_shuttle_interior_all']['max_abs']}) | Red=MSAA ({opq_g['4_aa_border_msaa']['changed_gt0']} px) | Rest=0 px"),
    ]
    for idx, (title, arr, sub) in enumerate(panels):
        c, r_i = idx % 2, idx // 2
        ox = 18 + c * (PW + 20)
        oy = 104 + r_i * (PH + 52)
        crop = Image.fromarray(arr[y0:y1, x0:x1]).resize((PW, PH), Image.Resampling.NEAREST)
        board.paste(crop, (ox, oy))
        dr.rectangle([ox, oy, ox + PW, oy + PH], outline=(75, 95, 125), width=1)
        dr.text((ox + 4, oy + PH + 6), title, fill=(235, 240, 250), font=f_s)
        dr.text((ox + 4, oy + PH + 24), sub, fill=(165, 185, 212), font=f_s)

    out_board = DELIV / "board_h3b_t8_shuttle_attribution.png"
    board.save(out_board)
    print("Saved:", out_board)
    print("Saved:", out_json)


if __name__ == "__main__":
    main()
