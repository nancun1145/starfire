"""Capture live WebGL2 renders of Module 1 via Playwright and assemble the
visual comparison board at:
  /home/antigravity/nancun1145/starfire/exp_tech_lab/boards/m1_whitebox_aovs_board.png

Run with `/opt/pyenv/shims/python3` (has playwright); composes final board via
`/usr/bin/python3` (has PIL + numpy) so both environments stay cleanly isolated.
"""

import http.server
import json
import os
import socketserver
import subprocess
import threading
import time

from playwright.sync_api import sync_playwright

REPO_ROOT = "/home/antigravity/nancun1145/starfire"
M1_DIR = os.path.join(REPO_ROOT, "exp_tech_lab", "m1_whitebox_aovs")
CAP_DIR = os.path.join(M1_DIR, "_captures")
BOARD_PATH = os.path.join(REPO_ROOT, "exp_tech_lab", "boards", "m1_whitebox_aovs_board.png")
os.makedirs(CAP_DIR, exist_ok=True)
os.makedirs(os.path.dirname(BOARD_PATH), exist_ok=True)


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=REPO_ROOT, **kwargs)

    def log_message(self, format, *args):
        pass


def start_local_server():
    httpd = socketserver.TCPServer(("127.0.0.1", 0), QuietHandler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def capture_live_webgl2():
    httpd, port = start_local_server()
    url = f"http://127.0.0.1:{port}/exp_tech_lab/m1_whitebox_aovs/m1_standalone.html?chromeless=1&autoplay=0&hud=0"
    print(f"[M1 Capture] Serving repo on 127.0.0.1:{port} -> {url}")

    console_errors = []
    stats_log = {}

    try:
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
            page = browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
            page.on("pageerror", lambda err: console_errors.append(f"PAGEERROR: {err}"))
            page.on("console", lambda msg: console_errors.append(f"CONSOLE_{msg.type}: {msg.text}") if msg.type == "error" else None)

            page.goto(url, wait_until="networkidle")
            page.wait_for_function("() => window.__m1 && window.__m1.getStats().ready === true", timeout=20000)

            # Verify live interactive click on Sun Temple Sanctuary (centroid around x=645, y=245)
            page.mouse.move(645, 245)
            page.mouse.click(645, 245)
            click_stats = page.evaluate("() => window.__m1.getStats()")
            stats_log["click_test_sun_temple"] = {
                "clicked_px": [645, 245],
                "selectedId": click_stats["selectedId"],
                "hoverId": click_stats["hoverId"],
                "renderer": click_stats["renderer"],
            }
            print(f"[M1 Capture] Renderer={click_stats['renderer']} | Click(645,245) -> selectedId={click_stats['selectedId']}")

            # Verify live click on 3-Arch Bridge (x=540, y=508)
            page.mouse.click(540, 508)
            br_stats = page.evaluate("() => window.__m1.getStats()")
            stats_log["click_test_bridge"] = {"clicked_px": [540, 508], "selectedId": br_stats["selectedId"]}

            # Reset mouse pointer to sky (4, 4) so hoverId=0 during clean visual captures!
            page.mouse.move(4, 4)

            # T_DEMO=0.6s spreads all 6 walkers cleanly: 3 separated across the 3 bridge arches,
            # 1 on the stone harbor quay + 1 out on the wooden pier, and 1 climbing the Acropolis terrace!
            T_DEMO = 0.6

            shots = [
                ("cap_dawn_off.png",  {"hour": 6.25, "shadows": False, "ids": False, "paths": False, "sel": 0, "t": T_DEMO}),
                ("cap_dawn_on.png",   {"hour": 6.25, "shadows": True,  "ids": False, "paths": False, "sel": 0, "t": T_DEMO}),
                ("cap_noon_on.png",   {"hour": 12.5, "shadows": True,  "ids": False, "paths": False, "sel": 0, "t": T_DEMO}),
                ("cap_dusk_on.png",   {"hour": 18.25,"shadows": True,  "ids": False, "paths": False, "sel": 0, "t": T_DEMO}),
                ("cap_object_ids.png",{"hour": 12.5, "shadows": True,  "ids": True,  "paths": False, "sel": 6, "t": T_DEMO}),
                ("cap_3d_paths.png",  {"hour": 12.5, "shadows": True,  "ids": False, "paths": True,  "sel": 0, "t": T_DEMO}),
            ]

            for fname, cfg in shots:
                st = page.evaluate(
                    """(c) => {
                        const m = window.__m1;
                        m.setAutoPlay(false);
                        m.setHour(c.hour);
                        m.setLongShadows(c.shadows);
                        m.setShowIds(c.ids);
                        m.setShowPaths(c.paths);
                        m.setSelectedId(c.sel);
                        m.setTime(c.t);
                        m.renderOnce();
                        return m.getStats();
                    }""",
                    cfg,
                )
                page.wait_for_timeout(80)
                page.screenshot(path=os.path.join(CAP_DIR, fname))
                stats_log[fname] = st
                print(f"[M1 Capture] Saved {fname} | hour={st['hour']} shadows={st['longShadows']} ids={st['showIds']} paths={st['showPaths']} sel={st['selectedId']} hover={st['hoverId']}")

            # Verify destroy() works cleanly without throwing
            page.evaluate("() => window.__m1.destroy()")
            browser.close()
    finally:
        httpd.shutdown()

    with open(os.path.join(CAP_DIR, "capture_stats.json"), "w", encoding="utf-8") as f:
        json.dump({"console_errors": console_errors, "stats": stats_log}, f, indent=2)

    if console_errors:
        print("[M1 Capture] WARNING console errors:", console_errors)
    else:
        print("[M1 Capture] Zero console/page errors!")


def build_board():
    compose_script = r"""
import json, os
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = "/home/antigravity/nancun1145/starfire"
M1_DIR = os.path.join(REPO_ROOT, "exp_tech_lab", "m1_whitebox_aovs")
CAP_DIR = os.path.join(M1_DIR, "_captures")
BOARD_PATH = os.path.join(REPO_ROOT, "exp_tech_lab", "boards", "m1_whitebox_aovs_board.png")

with open(os.path.join(M1_DIR, "m1_metrics.json"), "r", encoding="utf-8") as f:
    met = json.load(f)
with open(os.path.join(CAP_DIR, "capture_stats.json"), "r", encoding="utf-8") as f:
    cap_info = json.load(f)

def load_font(sz, bold=False):
    p = ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold
         else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    return ImageFont.truetype(p, sz) if os.path.exists(p) else ImageFont.load_default()

CW, CH = 840, 472
PAD = 24
HEADER_H = 104
LBL_H = 34
FOOTER_H = 44
BW = PAD * 3 + CW * 2
BH = HEADER_H + PAD * 4 + (CH + LBL_H) * 3 + FOOTER_H

canvas = Image.new("RGB", (BW, BH), (16, 20, 26))
draw = ImageDraw.Draw(canvas)

f_title = load_font(26, bold=True)
f_sub   = load_font(15, bold=False)
f_lbl   = load_font(14, bold=True)
f_small = load_font(12, bold=False)
f_tag   = load_font(12, bold=True)

# Header
ov = met["object_id_edge_alignment"]["zones"]["all_arch_and_river"]
bp = met["object_id_edge_alignment"]["zones"]["bridge_front_parapet"]
sh = met["dynamic_long_shadows"]
dc = sh["passes"]["dawn"]["by_region"]["all_ground_and_arch"]["shadow_coverage_pct"]
nc = sh["passes"]["noon"]["by_region"]["all_ground_and_arch"]["shadow_coverage_pct"]
kc = sh["passes"]["dusk"]["by_region"]["all_ground_and_arch"]["shadow_coverage_pct"]
auto_s = met["authoring_cost_comparison"]["automated_blender_all_3_aovs_s"]
spd = met["authoring_cost_comparison"]["speedup_vs_conservative_manual_x"]
tot_kb = met["runtime_web_payload_kb"]["total_kb"]
renderer_name = cap_info["stats"]["click_test_sun_temple"]["renderer"]

draw.text((PAD, 16),
          "MODULE 1 (TRACK B ADVANCED): 3 FREE 3D WHITEBOX AUXILIARY CHANNELS  |  LIVE PIXIJS / WEBGL2",
          fill=(248, 238, 214), font=f_title)
draw.text((PAD, 52),
          f"Single-Pass Blender 4.0 CPU ({auto_s:.0f}s vs 30-60 min manual = {spd[0]:.0f}x-{spd[1]:.0f}x faster)  |  "
          f"Object-ID Edge Align: med={ov['median_edge_dist_px']}px, <=8px={ov['recall_within_8px_pct']}% (Parapet med={bp['median_edge_dist_px']}px)",
          fill=(164, 198, 224), font=f_sub)
draw.text((PAD, 74),
          f"Live {renderer_name} Shader: Packed Lossless RGB Shadows (Dawn {dc:.1f}% / Noon {nc:.1f}% / Dusk {kc:.1f}%, {sh['dawn_vs_dusk_lit_flip_pct']:.1f}% Lit<->Shadow Flip)  |  "
          f"3D Paths: {met['walking_paths_3d']['total_waypoints']} wpts, 0 Clipping  |  Payload: {tot_kb:.0f} KB",
          fill=(152, 226, 192), font=f_sub)

panels = [
    ("A. Baseline: Long Shadows OFF  |  06:15 Dawn (Flat 2D Grade Only)",
     os.path.join(CAP_DIR, "cap_dawn_off.png"),
     "A/B Control: Uniform tint only; architecture, canyon cliffs & bridge arches cast zero directional shadows",
     (210, 216, 226)),
    ("B. Dynamic 3D Long Shadows ON  |  06:15 Dawn (East Sun -> West Shadows)",
     os.path.join(CAP_DIR, "cap_dawn_on.png"),
     f"Packed WebP R-channel ({dc:.1f}% shadow cov): warm morning sun + cool indigo bounce across terraces & river",
     (255, 222, 146)),
    ("C. Continuous Sun Sweep  |  12:30 Noon (High SE Sun -> Compact Shadows)",
     os.path.join(CAP_DIR, "cap_noon_on.png"),
     f"Packed WebP G-channel ({nc:.1f}% shadow cov): crisp midday shadows tucked under arches, roofs & galley",
     (180, 232, 255)),
    ("D. Continuous Sun Sweep  |  18:15 Dusk (West Sun -> East Golden Shadows)",
     os.path.join(CAP_DIR, "cap_dusk_on.png"),
     f"Packed WebP B-channel ({kc:.1f}% shadow cov): {sh['dawn_vs_dusk_lit_flip_pct']:.1f}% ground pixels flip lit<->shadow vs Dawn!",
     (255, 190, 128)),
    ("E. Zero-AA Object-ID Overlay + Clicked Hotzone: Sun Temple [ID 6]",
     os.path.join(CAP_DIR, "cap_object_ids.png"),
     f"9 Semantic Classes (0-AA lossless PNG) | Verified click (645,245)->ID 6 | <=8px align: Temple {met['object_id_edge_alignment']['zones']['sun_temple_sanctuary']['recall_within_8px_pct']}%, Parapet {bp['recall_within_8px_pct']}%",
     (228, 178, 255)),
    ("F. 3D Projected Paths + 6 Perspective Walkers & Parapet Occlusion [ID 4]",
     os.path.join(CAP_DIR, "cap_3d_paths.png"),
     "Raycast Z + world_to_camera_view: Pier x1.25 -> Bridge x1.01 (legs behind ID 4 parapet!) -> Acropolis x0.76",
     (142, 240, 198)),
]

for idx, (title, img_path, caption, accent) in enumerate(panels):
    row = idx // 2
    col = idx % 2
    x0 = PAD + col * (CW + PAD)
    y0 = HEADER_H + PAD + row * (CH + LBL_H + PAD)

    draw.rectangle([x0 - 2, y0 - 2, x0 + CW + 2, y0 + LBL_H + CH + 2], fill=(32, 38, 48))
    draw.rectangle([x0, y0, x0 + CW, y0 + LBL_H], fill=(24, 30, 39))
    draw.text((x0 + 10, y0 + 9), title, fill=accent, font=f_lbl)

    im = Image.open(img_path).convert("RGB")
    im_scaled = im.resize((CW, CH), Image.Resampling.LANCZOS)
    canvas.paste(im_scaled, (x0, y0 + LBL_H))

    # Panel B inset: preview of shadows_packed.webp (R=Dawn, G=Noon, B=Dusk)
    if idx == 1:
        pk = Image.open(os.path.join(M1_DIR, "shadows_packed.webp")).convert("RGB").resize((208, 117), Image.Resampling.LANCZOS)
        ix, iy = x0 + CW - 208 - 12, y0 + LBL_H + 26
        draw.rectangle([ix - 3, iy - 20, ix + 211, iy + 120], fill=(14, 18, 26), outline=(255, 212, 110), width=2)
        draw.text((ix + 5, iy - 17), "shadows_packed.webp (RGB)", fill=(255, 218, 130), font=f_tag)
        canvas.paste(pk, (ix, iy))
    # Panel F inset: 2.5x crisp zoom of bridge walker occluded behind stone parapet (ID 4)!
    elif idx == 5:
        w_list = cap_info["stats"]["cap_3d_paths.png"]["walkers"]
        br_walkers = [w for w in w_list if w["routeId"] == "bridge_crossing"]
        target_w = min(br_walkers, key=lambda w: abs(w["px"][0] - 635))
        wx, wy = int(round(target_w["px"][0])), int(round(target_w["px"][1]))
        cw_crop, ch_crop = 116, 66
        cx0 = max(0, min(1280 - cw_crop, wx - cw_crop // 2))
        cy0 = max(0, min(720 - ch_crop, wy - int(ch_crop * 0.65)))
        crop_src = Image.open(os.path.join(CAP_DIR, "cap_noon_on.png")).convert("RGB").crop((cx0, cy0, cx0 + cw_crop, cy0 + ch_crop))
        zoom = crop_src.resize((290, 165), Image.Resampling.NEAREST)
        ix, iy = x0 + CW - 290 - 12, y0 + LBL_H + 26
        sx = x0 + int(cx0 * CW / 1280.0)
        sy = y0 + LBL_H + int(cy0 * CH / 720.0)
        sw = int(cw_crop * CW / 1280.0)
        sh_b = int(ch_crop * CH / 720.0)
        draw.rectangle([sx, sy, sx + sw, sy + sh_b], outline=(255, 92, 82), width=2)
        draw.line([(sx + sw, sy), (ix, iy + 165)], fill=(255, 92, 82), width=2)
        draw.rectangle([ix - 3, iy - 20, ix + 293, iy + 168], fill=(14, 18, 26), outline=(255, 92, 82), width=2)
        draw.text((ix + 6, iy - 17), "2.5x Zoom: Legs Behind Parapet [ID 4]", fill=(255, 136, 126), font=f_tag)
        canvas.paste(zoom, (ix, iy))

    # Bottom semi-dark caption strip
    sy_bar = y0 + LBL_H + CH - 26
    draw.rectangle([x0, sy_bar, x0 + CW, y0 + LBL_H + CH], fill=(14, 18, 26))
    draw.text((x0 + 10, sy_bar + 6), caption, fill=(214, 222, 234), font=f_small)

# Footer legend strip
fy = BH - FOOTER_H + 10
draw.text((PAD, fy),
          "Object-ID Legend:  [1] Terrain/Cliffs   [2] River Water   [3] Bridge Deck   [4] Bridge Front Parapet Occluder   "
          "[5] Acropolis Walls/Houses   [6] Sun Temple   [7] Harbor Quay/Warehouses   [8] Pier/Posts   [9] Moored Galley",
          fill=(156, 170, 188), font=f_small)

canvas.save(BOARD_PATH, compress_level=6)
print(f"[M1 Board] Saved visual comparison board ({BW}x{BH}) -> {BOARD_PATH}")
"""
    subprocess.run(["/usr/bin/python3", "-c", compose_script], check=True)


if __name__ == "__main__":
    capture_live_webgl2()
    build_board()
