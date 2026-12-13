#!/usr/bin/env python3
"""
Experiment D3.3 (Post-Static T2 Classical Mode) + Polished Board Refresh + Original-Speed Video Playback QA.

Runs strictly AFTER D1 + D2 + D3.1-D3.2 static QA has passed (data/d3_static_qa.json staticGatePassed == true).
Tasks:
  1. Lock SHA-256 hash of exp/render-lab-t1-t5 @ 6076a973... t2_construction_reveal.js in data/inputs.json.
  2. Refresh the 4 D2 static comparison boards & d2_matrices_qa.json with exact per-zone emissive attribution & unclipped captions.
  3. Audit D3.3 T2 Classical Mode (river S1 -> S2: M2_r1_i0 -> C07_case_B_wharf_s2_no_watermill, sim zoneProgress=0.72):
     - Checkpoints: t01 = 0.00, 0.25, 0.50, 0.75, 0.88 (golden rim sweep), 1.00
     - Mid-transition scene cut abort (t01=0.50 -> aborted) + full page reload
     - 5-channel pixel diff assertions against static S1 (at t=0) and static T2-OFF S2 (at t=1 and abort)
     - Generate shots/d3_t2_classical_filmstrip.png & shots/t2_ui_1280x720.png
     - Encode original-speed (1.5s real reveal, 24 fps) side-by-side movies/d3_t2_classical_reveal_compare.mp4
  4. Verify original-speed (1x) HTML5 <video> playback of BOTH MP4s at 1280x720 and 1920x1080 in Chrome.
"""
import base64
import hashlib
import http.server
import io
import json
import os
import socketserver
import threading
import time
from datetime import datetime, timezone

import av
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

OUT_DIR = "/home/antigravity/nancun1145/starfire/exp_visual_states_d"
SHOTS_DIR = os.path.join(OUT_DIR, "shots")
MOVIES_DIR = os.path.join(OUT_DIR, "movies")
DATA_DIR = os.path.join(OUT_DIR, "data")
LOGS_DIR = os.path.join(OUT_DIR, "logs")
CHROME_PATH = "/usr/bin/google-chrome"

T2_SRC_FILE = "/home/antigravity/worktrees/render_t2/exp_render_lab/modules/t2_construction_reveal.js"
T2_COMMIT = "6076a9732e3e5227a8b30eeec51e8ff2930deb84"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_font(size):
    candidates = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def data_url_to_pil(data_url):
    b64 = data_url.split(",", 1)[1]
    return Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")


def start_static_server(directory):
    class QuietServer(socketserver.TCPServer):
        allow_reuse_address = True

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=directory, **kwargs)
        def log_message(self, format, *args):
            pass

    httpd = QuietServer(("127.0.0.1", 0), QuietHandler)
    port = httpd.server_address[1]
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    return httpd, port


def encode_mp4_from_frames(frames_rgb_pil, out_path, fps=24):
    w, h = frames_rgb_pil[0].size
    container = av.open(out_path, mode="w")
    stream = container.add_stream("libx264", rate=fps)
    stream.width = w
    stream.height = h
    stream.pix_fmt = "yuv420p"
    stream.options = {"crf": "18", "preset": "medium"}
    for im in frames_rgb_pil:
        vf = av.VideoFrame.from_image(im)
        for pkt in stream.encode(vf):
            container.mux(pkt)
    for pkt in stream.encode():
        container.mux(pkt)
    container.close()
    dec = av.open(out_path)
    dec_frames = sum(1 for _ in dec.decode(video=0))
    dec.close()
    return {
        "path": out_path,
        "fps": fps,
        "width": w,
        "height": h,
        "writtenFrames": len(frames_rgb_pil),
        "decodedFrames": dec_frames,
        "durationSec": round(len(frames_rgb_pil) / fps, 2),
        "bytes": os.path.getsize(out_path),
    }


def build_matrix_board(title, subtitle, cells, out_path):
    cell_w, cell_h = 640, 360
    cap_h = 74
    pad = 16
    header_h = 72
    W = pad + 3 * (cell_w + pad)
    H = header_h + 3 * (cell_h + cap_h + pad) + pad

    board = Image.new("RGB", (W, H), (17, 22, 20))
    draw = ImageDraw.Draw(board)
    f_title = load_font(26)
    f_sub = load_font(15)
    f_cell = load_font(16)
    f_meta = load_font(13)

    draw.text((pad, 14), title, fill=(233, 199, 130), font=f_title)
    draw.text((pad, 46), subtitle, fill=(168, 180, 173), font=f_sub)

    for idx, cell in enumerate(cells):
        row = idx // 3
        col = idx % 3
        x0 = pad + col * (cell_w + pad)
        y0 = header_h + row * (cell_h + cap_h + pad)

        im = cell["image"].resize((cell_w, cell_h), Image.Resampling.LANCZOS)
        board.paste(im, (x0, y0))

        draw.rectangle([x0, y0 + cell_h, x0 + cell_w - 1, y0 + cell_h + cap_h - 1], fill=(24, 31, 28), outline=(56, 66, 61))
        reach = cell["reachabilityVerdict"]
        badge_col = (62, 168, 117) if reach == "reachable_from_fresh" else ((223, 77, 94) if reach == "ruled_out_by_sim_rules" else (216, 155, 60))
        badge_txt = "开局可达" if reach == "reachable_from_fresh" else ("规则排除·压测" if reach == "ruled_out_by_sim_rules" else "受控/待定")

        short_title = cell["title"].replace("矩阵 1 · ", "").replace("矩阵 2 · ", "")
        draw.text((x0 + 10, y0 + cell_h + 7), short_title, fill=(238, 232, 218), font=f_cell)
        bw = 112
        draw.rectangle([x0 + cell_w - bw - 8, y0 + cell_h + 6, x0 + cell_w - 8, y0 + cell_h + 27], fill=badge_col)
        draw.text((x0 + cell_w - bw - 2, y0 + cell_h + 9), badge_txt, fill=(15, 18, 17), font=f_meta)

        ps = cell["planSummary"]
        ss = ps["simStages"]
        rs = ps["renderedStages"]
        line2 = f"快照拟态 C={ss['center']} W={ss['wonder_bronze']} R={ss['river']} I={ss['industry']}  →  实际渲染 C={rs['center']} W={rs['wonder_bronze']} R={rs['river']} I={rs['industry']}"
        line3 = f"发光={ps['emissiveTotal']}px (ind={ps['emissiveByZone'].get('industry',0)}, won={ps['emissiveByZone'].get('wonder_bronze',0)}) | 天际={ps['skyCutoutTransparentPx']}px"
        if ps["conflicts"]:
            line3 += " | 冲突:缺王庭S2基座"
        draw.text((x0 + 10, y0 + cell_h + 31), line2, fill=(195, 206, 200), font=f_meta)
        draw.text((x0 + 10, y0 + cell_h + 50), line3, fill=(152, 166, 158), font=f_meta)

    board.save(out_path, optimize=True)
    return W, H


def build_side_by_side_board(title, subtitle, rows, out_path):
    pw, ph = 640, 360
    cap_h = 54
    pad = 16
    header_h = 68
    W = pad + 2 * pw + pad + pad
    H = header_h + len(rows) * (ph + cap_h + pad) + pad

    board = Image.new("RGB", (W, H), (17, 22, 20))
    draw = ImageDraw.Draw(board)
    f_title = load_font(24)
    f_sub = load_font(14)
    f_lbl = load_font(15)
    f_note = load_font(13)

    draw.text((pad, 12), title, fill=(233, 199, 130), font=f_title)
    draw.text((pad, 44), subtitle, fill=(168, 180, 173), font=f_sub)

    for r_idx, r in enumerate(rows):
        y0 = header_h + r_idx * (ph + cap_h + pad)
        xL = pad
        xR = pad + pw + pad
        board.paste(r["leftImg"].resize((pw, ph), Image.Resampling.LANCZOS), (xL, y0))
        board.paste(r["rightImg"].resize((pw, ph), Image.Resampling.LANCZOS), (xR, y0))

        draw.rectangle([xL, y0 + ph, xL + pw - 1, y0 + ph + cap_h - 1], fill=(34, 22, 24), outline=(120, 52, 62))
        draw.text((xL + 10, y0 + ph + 7), r["leftLabel"], fill=(255, 166, 176), font=f_lbl)
        draw.text((xL + 10, y0 + ph + 30), r.get("leftSub", ""), fill=(215, 175, 178), font=f_note)

        draw.rectangle([xR, y0 + ph, xR + pw - 1, y0 + ph + cap_h - 1], fill=(20, 34, 28), outline=(58, 135, 98))
        draw.text((xR + 10, y0 + ph + 7), r["rightLabel"], fill=(138, 232, 184), font=f_lbl)
        draw.text((xR + 10, y0 + ph + 30), r.get("rightSub", ""), fill=(178, 212, 195), font=f_note)

    board.save(out_path, optimize=True)


def river_crop(im):
    """Tight 16:9-ish crop of the river harbor zone (rect 280,258,958x498) to inspect masonry, dust, sparks & S1 retirement."""
    return im.crop((260, 250, 1260, 756))


def compose_t2_video_frame(img_off, img_on, header_text, left_tag, right_tag, footer_text, header_bg=(20, 32, 28)):
    """Compose crisp 1344x756 side-by-side frame: Top = Full L2 (OFF vs ON), Bottom = River Harbor Zoom (OFF vs ON)."""
    W, H = 1344, 756
    frame = Image.new("RGB", (W, H), (14, 18, 17))
    draw = ImageDraw.Draw(frame)
    f_hdr = load_font(18)
    f_tag = load_font(14)
    f_ftr = load_font(14)

    # Header bar (0..38)
    draw.rectangle([0, 0, W, 38], fill=header_bg)
    draw.text((16, 8), header_text, fill=(246, 239, 224), font=f_hdr)

    # Top row: Full L2 side-by-side (y=46..415, each 656x369)
    pw, ph = 656, 369
    xL, xR, yTop = 12, 676, 46
    frame.paste(img_off.resize((pw, ph), Image.Resampling.LANCZOS), (xL, yTop))
    frame.paste(img_on.resize((pw, ph), Image.Resampling.LANCZOS), (xR, yTop))
    draw.rectangle([xL, yTop, xL + pw - 1, yTop + ph - 1], outline=(76, 92, 84))
    draw.rectangle([xR, yTop, xR + pw - 1, yTop + ph - 1], outline=(185, 148, 72))

    # Top tags
    draw.rectangle([xL + 8, yTop + 8, xL + 330, yTop + 32], fill=(16, 22, 20))
    draw.text((xL + 14, yTop + 11), left_tag, fill=(184, 198, 190), font=f_tag)
    draw.rectangle([xR + 8, yTop + 8, xR + 430, yTop + 32], fill=(24, 20, 14))
    draw.text((xR + 14, yTop + 11), right_tag, fill=(240, 208, 134), font=f_tag)

    # Bottom row: River Harbor Zoom side-by-side (y=424..714, each 656x290)
    zh = 290
    yBot = 424
    crop_off = river_crop(img_off).resize((pw, zh), Image.Resampling.LANCZOS)
    crop_on = river_crop(img_on).resize((pw, zh), Image.Resampling.LANCZOS)
    frame.paste(crop_off, (xL, yBot))
    frame.paste(crop_on, (xR, yBot))
    draw.rectangle([xL, yBot, xL + pw - 1, yBot + zh - 1], outline=(76, 92, 84))
    draw.rectangle([xR, yBot, xR + pw - 1, yBot + zh - 1], outline=(185, 148, 72))
    draw.rectangle([xL + 8, yBot + 6, xL + 220, yBot + 28], fill=(16, 22, 20))
    draw.text((xL + 14, yBot + 8), "河港局部放大（关闭动效）", fill=(184, 198, 190), font=f_tag)
    draw.rectangle([xR + 8, yBot + 6, xR + 300, yBot + 28], fill=(24, 20, 14))
    draw.text((xR + 14, yBot + 8), "河港局部放大（古典砌筑/灰尘/火星/退场）", fill=(240, 208, 134), font=f_tag)

    # Footer bar (722..756)
    draw.rectangle([0, 722, W, H], fill=(18, 24, 22))
    draw.text((16, 730), footer_text, fill=(176, 190, 182), font=f_ftr)
    return frame


def build_t2_filmstrip(audit_records, out_path):
    """Build 4-row filmstrip: Color Full, River Zoom, RG16 Depth, Emissive across 6 checkpoints."""
    cols = len(audit_records)
    cw, ch = 360, 202
    zh = 180
    pad = 12
    hdr = 70
    row_lbl_h = 26
    cap_h = 46

    W = pad + cols * (cw + pad)
    H = hdr + (row_lbl_h + ch + cap_h + pad) + (row_lbl_h + zh + pad) + (row_lbl_h + ch + pad) + (row_lbl_h + ch + pad)
    board = Image.new("RGB", (W, H), (16, 21, 19))
    draw = ImageDraw.Draw(board)
    f_title = load_font(24)
    f_sub = load_font(14)
    f_row = load_font(15)
    f_cap = load_font(12)

    draw.text((pad, 12), "D3.3 静态通过后 · T2 古典模式施工对照（河港 S1→S2：M2_r1_i0 → C07 · 模拟 zoneProgress=0.72 不变）", fill=(233, 199, 130), font=f_title)
    draw.text((pad, 44), "来源：exp/render-lab-t1-t5 @ 6076a973 · 仅古典砌筑模式 | 同步核验 Color / 河港局部 / RG16 Depth / Emissive 与旧 S1 退场", fill=(168, 180, 173), font=f_sub)

    y_r1 = hdr
    y_r2 = y_r1 + row_lbl_h + ch + cap_h + pad
    y_r3 = y_r2 + row_lbl_h + zh + pad
    y_r4 = y_r3 + row_lbl_h + ch + pad

    draw.text((pad, y_r1 + 2), "行 1 · 全景合成 Color（起点 0% → 25% → 50% → 75% → 完工 100% → 中途切景中断）", fill=(224, 216, 198), font=f_row)
    draw.text((pad, y_r2 + 2), "行 2 · 河港局部放大（核验 26 层砌筑前沿、石灰尘、凿石火星、金边扫光与旧 S1 茅草栈桥退场）", fill=(224, 216, 198), font=f_row)
    draw.text((pad, y_r3 + 2), "行 3 · 同步 RG16 深度通道（随砌筑前沿逐像素写入，终点与 T2-OFF 深度 0 像素差异）", fill=(154, 214, 232), font=f_row)
    draw.text((pad, y_r4 + 2), "行 4 · 同步自发光 Emissive 通道（施工期火星/金边仅在 0<t<1 出现，终点 t=1.00 与 T2-OFF 0 像素差异）", fill=(246, 194, 118), font=f_row)

    for i, rec in enumerate(audit_records):
        x0 = pad + i * (cw + pad)
        # Row 1: Color
        board.paste(rec["imColor"].resize((cw, ch), Image.Resampling.LANCZOS), (x0, y_r1 + row_lbl_h))
        draw.rectangle([x0, y_r1 + row_lbl_h + ch, x0 + cw - 1, y_r1 + row_lbl_h + ch + cap_h - 1], fill=(24, 31, 28), outline=(56, 66, 61))
        draw.text((x0 + 6, y_r1 + row_lbl_h + ch + 5), rec["label"], fill=(238, 232, 218), font=f_cap)
        draw.text((x0 + 6, y_r1 + row_lbl_h + ch + 24), rec["sub"], fill=(166, 196, 180), font=f_cap)

        # Row 2: Zoom
        board.paste(river_crop(rec["imColor"]).resize((cw, zh), Image.Resampling.LANCZOS), (x0, y_r2 + row_lbl_h))
        # Row 3: Depth
        board.paste(rec["imDepth"].resize((cw, ch), Image.Resampling.LANCZOS), (x0, y_r3 + row_lbl_h))
        # Row 4: Emissive
        board.paste(rec["imEmissive"].resize((cw, ch), Image.Resampling.LANCZOS), (x0, y_r4 + row_lbl_h))

    board.save(out_path, optimize=True)
    return W, H


def main():
    t0 = time.time()

    # 0. Enforce Static Gate precondition!
    static_qa_path = os.path.join(DATA_DIR, "d3_static_qa.json")
    with open(static_qa_path, "r", encoding="utf-8") as f:
        static_qa = json.load(f)
    assert static_qa.get("staticGatePassed") is True, "Refusing to run T2: static QA gate has not passed!"
    assert static_qa.get("t2EnabledBeforeStaticPass") is False, "Static QA must have run with T2 disabled!"

    # 1. Update data/inputs.json with T2 source hash
    assert os.path.exists(T2_SRC_FILE), f"Missing T2 source: {T2_SRC_FILE}"
    t2_hash = sha256_file(T2_SRC_FILE)
    t2_bytes = os.path.getsize(T2_SRC_FILE)
    inputs_path = os.path.join(DATA_DIR, "inputs.json")
    with open(inputs_path, "r", encoding="utf-8") as f:
        inputs_doc = json.load(f)
    inputs_doc["worktrees"]["render_t2"]["readStatus"] = "READ_AFTER_STATIC_PASS"
    inputs_doc["worktrees"]["render_t2"]["readAfterStaticPassAtUtc"] = datetime.now(timezone.utc).isoformat()
    inputs_doc["t2ReferenceFiles"] = [
        {
            "sourceBranch": "exp/render-lab-t1-t5",
            "sourceCommit": T2_COMMIT,
            "sourcePath": "exp_render_lab/modules/t2_construction_reveal.js",
            "bytes": t2_bytes,
            "sha256": t2_hash,
            "modePorted": "CLASSICAL_ONLY (uT2Style = 0.0)",
            "adapterPath": "exp_visual_states_d/t2_classical_adapter.js",
            "adapterSha256": sha256_file(os.path.join(OUT_DIR, "t2_classical_adapter.js"))
        }
    ]
    with open(inputs_path, "w", encoding="utf-8") as f:
        json.dump(inputs_doc, f, ensure_ascii=False, indent=2)

    httpd, port = start_static_server(OUT_DIR)
    url = f"http://127.0.0.1:{port}/index.html"
    console_logs = []
    page_errors = []
    failed_requests = []

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME_PATH,
            headless=True,
            args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"]
        )
        context = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        page = context.new_page()
        page.on("console", lambda m: console_logs.append({"type": m.type, "text": m.text}))
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on("response", lambda r: failed_requests.append({"url": r.url, "status": r.status}) if r.status >= 400 else None)

        page.goto(url, wait_until="networkidle")
        page.wait_for_function("window.__D_READY__ === true", timeout=30000)

        t2_enabled = page.evaluate("window.D_APP.getState().t2Enabled")
        assert t2_enabled is True, "Expected t2_classical_adapter.js to load cleanly post-static!"

        # =====================================================================
        # 2. REFRESH THE 4 POLISHED D2 BOARDS + d2_matrices_qa.json
        #    (Exact per-zone emissive attribution + unclipped captions!)
        # =====================================================================
        m1_safe_cells = []
        m1_stress_cells = []
        for c in [0, 1, 2]:
            for w in [0, 1, 2]:
                sid = f"M1_c{c}_w{w}"
                r_safe = page.evaluate("([id, st]) => window.D_APP.renderCellToDataUrl(id, st)", [sid, False])
                r_str = page.evaluate("([id, st]) => window.D_APP.renderCellToDataUrl(id, st)", [sid, True])
                r_safe["image"] = data_url_to_pil(r_safe["pngDataUrl"])
                r_str["image"] = data_url_to_pil(r_str["pngDataUrl"])
                m1_safe_cells.append(r_safe)
                m1_stress_cells.append(r_str)

        # Verify ind=0 across ALL M1 cells (since M1 fixes industry=S0!)
        for c in m1_safe_cells:
            assert c["planSummary"]["emissiveByZone"].get("industry", 0) == 0, f"Industry emissive leaked in {c['sampleId']}!"

        build_matrix_board(
            "D2 矩阵 1（新受控安全回退）：center (S0/S1/S2) × wonder_bronze (S0/S1/S2)",
            "固定 river=S2(货港), quarry=farm=industry=S0 | center<2 冲突时保留真实快照且不偷升 center，奇观走安全回退",
            m1_safe_cells,
            os.path.join(SHOTS_DIR, "matrix1_center_x_wonder_safe.png")
        )
        build_matrix_board(
            "D2 矩阵 1（美术压力测试强叠）：center (S0/S1/S2) × wonder_bronze (S0/S1/S2)",
            "强行按快照叠放奇观层以暴露 center=S0/S1 与奇观石基柱廊(edit_center) 的建筑断裂与天际线切片错配",
            m1_stress_cells,
            os.path.join(SHOTS_DIR, "matrix1_center_x_wonder_stress.png")
        )

        m2_cells = []
        for r in [0, 1, 2]:
            for i in [0, 1, 2]:
                sid = f"M2_r{r}_i{i}"
                res = page.evaluate("([id, st]) => window.D_APP.renderCellToDataUrl(id, st)", [sid, False])
                res["image"] = data_url_to_pil(res["pngDataUrl"])
                m2_cells.append(res)
                if i == 0:
                    assert res["planSummary"]["emissiveByZone"].get("industry", 0) == 0, f"Industry emissive nonzero for i=0 in {sid}!"

        build_matrix_board(
            "D2 矩阵 2：river (S0/S1/S2) × industry (S0/S1/S2)（9/9 格全部实证开局可达）",
            "固定 center=S2, wonder=farm=quarry=S0 | 核验左岸铸坊与斜桥 16,072 px 重叠区 zOrder(3→4) 遮挡与发光零泄露",
            m2_cells,
            os.path.join(SHOTS_DIR, "matrix2_river_x_industry.png")
        )

        legacy_cases = [
            ("C15_river_s2_industry_s1_lumber_only", "wm", "旧 world_manager：1 伐木营直接画 S2 三铸炉 + 漏检 V3 住宅(center=S0)", "新受控：仅伐木营防炉火泄露回退荒野 + 保留真实 center S2"),
            ("C18_center_s1_wonder_s2_conflict", "proxy", "旧 proxy：奇观联动偷把 center S1 强升成 S2 石墙王庭", "新受控：保留真实 center S1 高台木寨，报告冲突并回退奇观"),
            ("C06_case_A_watermill_s2_no_wharf", "proxy", "旧 proxy：双击/滚轮无视无货港，画 S2 石桥货港并硬切 L3", "新受控：例 A 水磨无货港 -> L2 保守回退 S1 栈桥，禁装船任务"),
        ]
        legacy_rows = []
        legacy_qa = []
        def fmt_st(m):
            return f"C{m['center']} F{m['farm']} I{m['industry']} Q{m['quarry']} R{m['river']} W{m['wonder_bronze']}"
        for sid, lkind, l_lbl, r_lbl in legacy_cases:
            cmp_res = page.evaluate("([id, lk]) => window.D_APP.compareLegacyVsNew(id, lk)", [sid, lkind])
            legacy_qa.append(cmp_res)
            old_mode = "old_wm_l2" if lkind == "wm" else "old_proxy_l2"
            page.evaluate("([id, m]) => window.D_APP.selectSample(id, m, 'color', false)", [sid, old_mode])
            im_old = data_url_to_pil(page.evaluate("window.D_APP.exportCanvasDataUrl('mainCanvas')"))
            page.evaluate("([id, m]) => window.D_APP.selectSample(id, m, 'color', false)", [sid, "new_l2"])
            im_new = data_url_to_pil(page.evaluate("window.D_APP.exportCanvasDataUrl('mainCanvas')"))
            legacy_rows.append({
                "leftImg": im_old,
                "leftLabel": l_lbl,
                "leftSub": f"旧渲染={fmt_st(cmp_res['oldStages'])} | 发光={cmp_res['mOld']['emissivePixelsTotal']}px",
                "rightImg": im_new,
                "rightLabel": r_lbl,
                "rightSub": f"新渲染={fmt_st(cmp_res['newStages'])} | 发光={cmp_res['mNew']['emissivePixelsTotal']}px | 差异={cmp_res['colorDiff']['diffPixels']:,}px"
            })
        build_side_by_side_board(
            "D2.2 旧逻辑错误对照（左：world_manager.js / proxy_exp.js）vs 新受控分层（右）",
            "暴露旧代码 4 类真实错误：V2 键名失配、布尔跳级泄露炉火、奇观偷补中心、浏览操作偷升河港",
            legacy_rows,
            os.path.join(SHOTS_DIR, "d2_legacy_vs_new_failures.png")
        )

        # Re-verify 5-channel order invariance with the exact final renderer
        oi_ab_ba = page.evaluate("window.D_APP.compareTwoSamplesAllChannels('C19_order_AB', 'C20_order_BA', 0)")
        oi_ab_rl = page.evaluate("window.D_APP.compareTwoSamplesAllChannels('C19_order_AB', 'C21_order_reload', 0)")
        for ch_name, ch_val in oi_ab_ba["diffs"].items():
            assert ch_val["diffPixels"] == 0, f"Order invariance AB vs BA failed on {ch_name}: {ch_val}"
        for ch_name, ch_val in oi_ab_rl["diffs"].items():
            assert ch_val["diffPixels"] == 0, f"Order invariance AB vs Reload failed on {ch_name}: {ch_val}"
        assert oi_ab_ba["hotspotsEqual"] and oi_ab_rl["hotspotsEqual"]

        d2_qa = {
            "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
            "matrix1_center_x_wonder": [{k: v for k, v in c.items() if k not in ("pngDataUrl", "image")} for c in m1_safe_cells],
            "matrix1_stress_override": [{k: v for k, v in c.items() if k not in ("pngDataUrl", "image")} for c in m1_stress_cells],
            "matrix2_river_x_industry": [{k: v for k, v in c.items() if k not in ("pngDataUrl", "image")} for c in m2_cells],
            "legacyComparisons": legacy_qa,
            "orderInvariance": {
                "declaredToleranceMaxChannelDiff": 0,
                "channelsTested": ["color", "depth", "emissive", "cutout", "picking"],
                "channelsUntested": [],
                "ab_vs_ba": oi_ab_ba,
                "ab_vs_reload": oi_ab_rl,
                "passed": True
            }
        }
        with open(os.path.join(DATA_DIR, "d2_matrices_qa.json"), "w", encoding="utf-8") as f:
            json.dump(d2_qa, f, ensure_ascii=False, indent=2)

        # =====================================================================
        # 3. D3.3 T2 CLASSICAL MODE VERIFICATION (Checkpoints + Abort + Reload)
        # =====================================================================
        page.evaluate("window.D_APP.switchTab('t2')")
        page.wait_for_timeout(150)

        checkpoints = [
            (0.00, False, "起点 t=0.00 (纯 S1 栈桥)", "S1 100% · S2 0%"),
            (0.25, False, "25% t=0.25 (基座砌筑)", "灰尘/火星起步 · 深度同步"),
            (0.50, False, "50% t=0.50 (桥拱升起)", "旧 S1 开始退场 · 火星活跃"),
            (0.75, False, "75% t=0.75 (上层合拢)", "旧 S1 淡出 65% · 砌筑收口"),
            (1.00, False, "终点 t=1.00 (完工 S2)", "五通道与 T2-OFF 0 px 差"),
            (0.50, True,  "中途切景中断 (0.50→收束)", "立即回落真实 S2 · 0 残留"),
        ]
        t2_audit_summary = []
        filmstrip_records = []
        im_static_s2_off = None

        for t_val, aborted, lbl, sub in checkpoints:
            res = page.evaluate("([t, ab]) => window.D_APP.auditT2Step(t, ab)", [t_val, aborted])
            assert res is not None, "auditT2Step returned null!"
            assert abs(res["simZoneProgressRiver"] - 0.72) < 1e-6, f"Sim zoneProgress mutated: {res['simZoneProgressRiver']}"
            # Cutout must never jitter (river is below skyline)
            assert res["diffVsS2Off"]["cutout"]["diffPixels"] == 0, f"Cutout jittered at t={t_val}: {res['diffVsS2Off']['cutout']}"
            assert res["diffVsS1"]["cutout"]["diffPixels"] == 0, f"Cutout diff vs S1 at t={t_val}"

            if t_val == 0.00 and not aborted:
                for ch in ("color", "depth", "emissive", "cutout"):
                    assert res["diffVsS1"][ch]["diffPixels"] == 0, f"t=0.00 failed S1 match on {ch}: {res['diffVsS1'][ch]}"
            elif t_val in (0.25, 0.50, 0.75) and not aborted:
                assert res["diffVsS1"]["color"]["diffPixels"] > 1000, f"t={t_val} color did not advance from S1"
                assert res["diffVsS2Off"]["color"]["diffPixels"] > 1000, f"t={t_val} color already snapped to S2"
                assert res["diffVsS1"]["depth"]["diffPixels"] > 500, f"t={t_val} depth did not advance from S1"
                assert res["diffVsS2Off"]["emissive"]["diffPixels"] > 50, f"t={t_val} emissive sparks/partial missing"
            elif t_val == 1.00 or aborted:
                for ch in ("color", "depth", "emissive", "cutout", "picking"):
                    assert res["diffVsS2Off"][ch]["diffPixels"] == 0, f"t={t_val} aborted={aborted} failed bit-clean S2 on {ch}: {res['diffVsS2Off'][ch]}"

            im_on = data_url_to_pil(res["colorOnUrl"])
            im_off = data_url_to_pil(res["colorOffUrl"])
            im_dep = data_url_to_pil(res["depthOnUrl"])
            im_emi = data_url_to_pil(res["emissiveOnUrl"])
            if im_static_s2_off is None:
                im_static_s2_off = im_off

            if t_val == 0.50 and not aborted:
                # Capture T2 tab UI at 1280x720 for visual verification
                page.evaluate("window.D_APP.renderT2Step(0.50, false)")
                page.wait_for_timeout(100)
                page.screenshot(path=os.path.join(SHOTS_DIR, "t2_ui_1280x720.png"))

            sub_exact = (
                f"vsS1={res['diffVsS1']['color']['diffPixels']:,}px | vsS2={res['diffVsS2Off']['color']['diffPixels']:,}px | emi={res['mOn']['emissivePixelsTotal']}"
            )
            filmstrip_records.append({
                "label": lbl,
                "sub": sub_exact,
                "imColor": im_on,
                "imDepth": im_dep,
                "imEmissive": im_emi,
            })
            t2_audit_summary.append({
                "checkpointLabel": lbl,
                "t01Requested": t_val,
                "t01Effective": res["t01"],
                "aborted": aborted,
                "simZoneProgressRiver": res["simZoneProgressRiver"],
                "emissiveTotalOn": res["mOn"]["emissivePixelsTotal"],
                "emissiveTotalOff": res["mOff"]["emissivePixelsTotal"],
                "emissiveTotalS1": res["mS1"]["emissivePixelsTotal"],
                "diffVsS1": res["diffVsS1"],
                "diffVsS2Off": res["diffVsS2Off"]
            })

        # Extra audit at t=0.88 to verify golden completion rim sweep (0.78..0.99) is active then cleanly 0 at 1.00
        res_88 = page.evaluate("window.D_APP.auditT2Step(0.88, false)")
        assert res_88["diffVsS2Off"]["emissive"]["diffPixels"] > 0, "Golden completion rim sweep not active at t=0.88!"
        t2_audit_summary.append({
            "checkpointLabel": "88% t=0.88 (完工金边扫光验证)",
            "t01Requested": 0.88,
            "t01Effective": res_88["t01"],
            "aborted": False,
            "simZoneProgressRiver": res_88["simZoneProgressRiver"],
            "emissiveTotalOn": res_88["mOn"]["emissivePixelsTotal"],
            "emissiveTotalOff": res_88["mOff"]["emissivePixelsTotal"],
            "emissiveTotalS1": res_88["mS1"]["emissivePixelsTotal"],
            "diffVsS1": res_88["diffVsS1"],
            "diffVsS2Off": res_88["diffVsS2Off"]
        })

        # Build filmstrip PNG
        filmstrip_size = build_t2_filmstrip(filmstrip_records, os.path.join(SHOTS_DIR, "d3_t2_classical_filmstrip.png"))

        # Test real UI abort button + tab switch + full reload
        page.evaluate("window.D_APP.renderT2Step(0.50, false)")
        page.click("#btnT2AbortCut")
        page.wait_for_timeout(80)
        t2_tag_after_abort = page.locator("#t2OnTag").inner_text()
        page.reload(wait_until="networkidle")
        page.wait_for_function("window.__D_READY__ === true", timeout=30000)
        state_after_reload = page.evaluate("window.D_APP.getState()")
        assert state_after_reload["simDispatchCount"] == 0, "Reload after T2 triggered sim dispatch!"
        post_reload_check = page.evaluate("window.D_APP.auditT2Step(1.0, false)")
        assert abs(post_reload_check["simZoneProgressRiver"] - 0.72) < 1e-6
        assert post_reload_check["diffVsS2Off"]["color"]["diffPixels"] == 0

        # =====================================================================
        # 4. CAPTURE ORIGINAL-SPEED SIDE-BY-SIDE T2 VIDEO (24 fps, 1.5s reveal)
        # =====================================================================
        fps = 24
        im_s1_pure = filmstrip_records[0]["imColor"]  # exact t=0.00 (bit-identical to M2_r1_i0 S1!)
        t2_frames = []

        # Segment A (0.0s .. 1.0s, 24 frames): Pre-upgrade S1 hold (both sides identical S1)
        for f in range(24):
            t2_frames.append(compose_t2_video_frame(
                im_s1_pure, im_s1_pure,
                "D3.3 施工动效对照（1/3 · 升级前静态基线）· 河港 S1 浅滩木栈 (M2_r1_i0)",
                "关闭动效（T2 OFF）· 静态 S1",
                "开启 T2 古典模式 · 静态 S1 待命",
                "真实模拟快照：zoneStages.river = 1 → 即将建成货港进入 S2 (zoneProgress = 0.72) | 原速 24 fps 录制",
                header_bg=(24, 38, 34)
            ))

        # Segment B (1.0s .. 2.5s, 36 frames = exact 1.50s original speed): S1 -> S2 Classical Reveal vs instant S2 OFF
        reveal_imgs = []
        for idx in range(36):
            t01 = idx / 35.0
            r = page.evaluate("([t]) => window.D_APP.renderT2VideoFrame(t)", [t01])
            im_step = data_url_to_pil(r["colorOnUrl"])
            reveal_imgs.append((t01, im_step, r["emissiveTotal"], r["diffVsS2OffColorPx"]))
            t2_frames.append(compose_t2_video_frame(
                im_static_s2_off, im_step,
                f"D3.3 施工动效对照（2/3 · 1.5s 原速古典砌筑）· t={t01:.2f} | 模拟 zoneProgress=0.72 不变",
                "关闭动效（T2 OFF）· 瞬间跳变至静态 S2",
                f"开启 T2 古典模式 · 河港 S1→S2 (t={t01:.2f})",
                f"一次性视觉插值 t={t01:.2f}（与模拟 0.72 严格解耦）| 自发光={r['emissiveTotal']}px | 距静态终态={r['diffVsS2OffColorPx']:,}px",
                header_bg=(46, 36, 18)
            ))

        # Segment C (2.5s .. 4.5s, 48 frames): Hold at t=1.00 verifying bit-identical 0-px diff & full S1 retirement
        for f in range(48):
            t2_frames.append(compose_t2_video_frame(
                im_static_s2_off, reveal_imgs[-1][1],
                "D3.3 施工动效对照（2/3 完成）· 终点 t=1.00 与静态 S2 五通道 0 像素差异",
                "关闭动效（T2 OFF）· 静态 S2",
                "开启 T2 古典模式 · t=1.00（旧 S1 100% 退场）",
                "五通道校验 PASS：Color / Depth / Emissive / Cutout / Picking 差异全为 0 px | 零余辉、零残留、模拟零写入",
                header_bg=(22, 54, 40)
            ))

        # Segment D (4.5s .. 5.25s, 18 frames): Replay up to t=0.50 then demonstrate mid-transition scene cut abort!
        for idx in range(18):
            t01, im_step, emi_px, diff_px = reveal_imgs[idx]
            t2_frames.append(compose_t2_video_frame(
                im_static_s2_off, im_step,
                f"D3.3 施工动效对照（3/3 · 中途切景测试）· 施工进行至 t={t01:.2f}，准备切景中断",
                "关闭动效（T2 OFF）· 静态 S2",
                f"开启 T2 古典模式 · 施工中 (t={t01:.2f})",
                f"正在播放一次性砌筑过渡（t={t01:.2f}），即将模拟玩家切镜/切样本/重载中断",
                header_bg=(64, 42, 22)
            ))

        # Segment E (5.25s .. 7.5s, 54 frames): Immediate clean abort to static S2!
        im_aborted = filmstrip_records[-1]["imColor"]
        for f in range(54):
            t2_frames.append(compose_t2_video_frame(
                im_static_s2_off, im_aborted,
                "D3.3 中途切景/重载中断 → 立即收束至真实目标静态 S2（零残影、零漂移）",
                "关闭动效（T2 OFF）· 静态 S2",
                "T2 中断收束 · 与左侧 0 像素差异",
                "中断/重载实测 PASS：Color/Depth/Emissive/Cutout/Picking 全通道 0 px 差异 | 模拟 zoneProgress.river 仍为 0.72",
                header_bg=(26, 56, 72)
            ))

        t2_video_meta = encode_mp4_from_frames(
            t2_frames,
            os.path.join(MOVIES_DIR, "d3_t2_classical_reveal_compare.mp4"),
            fps=fps
        )

        # =====================================================================
        # 5. ORIGINAL-SPEED (1x) HTML5 VIDEO PLAYBACK QA AT 1280x720 & 1920x1080
        # =====================================================================
        playback_results = []
        videos_to_check = [
            "movies/d3_l2_to_l3_and_fallback.mp4",
            "movies/d3_t2_classical_reveal_compare.mp4",
        ]
        resolutions = [(1280, 720), (1920, 1080)]

        # Create a minimal in-memory playback test page via data / route on our local server
        for vw, vh in resolutions:
            page.set_viewport_size({"width": vw, "height": vh})
            for vrel in videos_to_check:
                vurl = f"http://127.0.0.1:{port}/{vrel}"
                page.set_content(f"""
                <!DOCTYPE html>
                <html><body style="margin:0;background:#0d1211;display:flex;align-items:center;justify-content:center;width:100vw;height:100vh;">
                <video id="v" src="{vurl}" muted playsinline preload="auto" style="max-width:100vw;max-height:100vh;width:auto;height:auto;"></video>
                </body></html>
                """, wait_until="load")
                pb = page.evaluate("""async () => {
                    const v = document.getElementById('v');
                    await new Promise((resolve, reject) => {
                        if (v.readyState >= 3) return resolve();
                        v.oncanplaythrough = resolve;
                        v.onerror = () => reject(new Error('video error ' + (v.error ? v.error.code : 'unknown')));
                    });
                    v.playbackRate = 1.0;
                    const t0 = performance.now();
                    await v.play();
                    await new Promise((resolve, reject) => {
                        v.onended = resolve;
                        v.onerror = () => reject(new Error('playback error'));
                        setTimeout(() => resolve(), Math.ceil((v.duration + 3) * 1000));
                    });
                    const wallSec = (performance.now() - t0) / 1000;
                    const q = v.getVideoPlaybackQuality ? v.getVideoPlaybackQuality() : {};
                    return {
                        videoWidth: v.videoWidth,
                        videoHeight: v.videoHeight,
                        durationSec: Number(v.duration.toFixed(3)),
                        wallElapsedSec: Number(wallSec.toFixed(3)),
                        playbackRate: v.playbackRate,
                        ended: v.ended,
                        currentTime: Number(v.currentTime.toFixed(3)),
                        totalVideoFrames: q.totalVideoFrames || 0,
                        droppedVideoFrames: q.droppedVideoFrames || 0,
                        corruptedVideoFrames: q.corruptedVideoFrames || 0
                    };
                }""")
                assert pb["ended"] is True, f"Video did not finish playing at {vw}x{vh}: {vrel} -> {pb}"
                assert pb["corruptedVideoFrames"] == 0, f"Corrupted frames detected: {pb}"
                assert pb["videoWidth"] == 1344 and pb["videoHeight"] == 756
                playback_results.append({
                    "viewport": f"{vw}x{vh}",
                    "video": vrel,
                    **pb
                })

        browser.close()

    httpd.shutdown()

    assert len(page_errors) == 0, f"Browser page errors: {page_errors}"
    assert len(failed_requests) == 0, f"Failed requests: {failed_requests}"

    t2_qa_doc = {
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "staticGatePreconditionVerified": True,
        "sourceRef": {
            "branch": "exp/render-lab-t1-t5",
            "commit": T2_COMMIT,
            "file": "exp_render_lab/modules/t2_construction_reveal.js",
            "sha256": t2_hash,
            "mode": "CLASSICAL_ONLY (uT2Style = 0.0)"
        },
        "transitionTested": {
            "zoneId": "river",
            "fromSample": "M2_r1_i0 (river=S1, center=S2, others=S0)",
            "toSample": "C07_case_B_wharf_s2_no_watermill (river=S2 with harbor_wharf, zoneProgress.river=0.72)",
            "simZoneProgressDecoupledFromT01": True,
            "revealDurationSec": 1.5
        },
        "checkpoints": t2_audit_summary,
        "midCutAbortTag": t2_tag_after_abort,
        "afterReloadSimDispatches": state_after_reload["simDispatchCount"],
        "afterReloadSimZoneProgressRiver": post_reload_check["simZoneProgressRiver"],
        "afterReloadDiffVsS2OffColorPx": post_reload_check["diffVsS2Off"]["color"]["diffPixels"],
        "filmstrip": {
            "path": "shots/d3_t2_classical_filmstrip.png",
            "width": filmstrip_size[0],
            "height": filmstrip_size[1]
        },
        "video": t2_video_meta,
        "browserErrors": {"pageErrors": page_errors, "failedRequests": failed_requests, "consoleCount": len(console_logs)},
        "elapsedSec": round(time.time() - t0, 2)
    }
    with open(os.path.join(DATA_DIR, "d3_t2_qa.json"), "w", encoding="utf-8") as f:
        json.dump(t2_qa_doc, f, ensure_ascii=False, indent=2)

    playback_doc = {
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "disclaimer": "以下数据为离线编码 24 fps H.264 视频在真实 Chrome 浏览器 1280x720 与 1920x1080 原始显示尺寸下的 1.0x 原速回放校验，不代表游戏实时渲染帧率 (FPS)。",
        "results": playback_results
    }
    with open(os.path.join(DATA_DIR, "playback_qa.json"), "w", encoding="utf-8") as f:
        json.dump(playback_doc, f, ensure_ascii=False, indent=2)

    with open(os.path.join(LOGS_DIR, "d3_t2_browser.log"), "w", encoding="utf-8") as f:
        json.dump({"console": console_logs, "pageErrors": page_errors, "failedRequests": failed_requests}, f, ensure_ascii=False, indent=2)

    print(f"D3.3 T2 Classical + Refreshed D2 Boards + Original-Speed Playback QA PASSED in {t2_qa_doc['elapsedSec']}s!")
    print(f"  T2 source SHA-256 locked: {t2_hash}")
    print(f"  T2 checkpoints (0%, 25%, 50%, 75%, 88%, 100%, abort, reload): ALL PASSED (0 px diff vs S1 at t=0, 0 px diff across 5ch vs S2-OFF at t=1 & abort)")
    print(f"  T2 video encoded: {t2_video_meta['path']} ({t2_video_meta['decodedFrames']} frames @ {t2_video_meta['fps']}fps, {t2_video_meta['durationSec']}s)")
    for pr in playback_results:
        print(f"  Playback [{pr['viewport']}] {pr['video']}: ended={pr['ended']} dur={pr['durationSec']}s wall={pr['wallElapsedSec']}s frames={pr['totalVideoFrames']} dropped={pr['droppedVideoFrames']} corrupted={pr['corruptedVideoFrames']}")


if __name__ == "__main__":
    main()
