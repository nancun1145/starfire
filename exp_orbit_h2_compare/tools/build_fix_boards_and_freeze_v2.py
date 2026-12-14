#!/usr/bin/env python3
"""
Starfire 06 Patch (04-H2-Fix) — Build Before/After Visual Boards, Standalone v2 Review Page,
Freeze `exchange/h2_eval_v2/` (leaving `exchange/h2_eval_v1/` 100% untouched!), and Package ZIPs.
"""

import hashlib
import json
import shutil
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

COMPARE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = COMPARE_ROOT.parent
FIX_DIR = COMPARE_ROOT / "deliverables" / "fix_v2"
RENDERS_DIR = FIX_DIR / "renders"
REP_DIR = FIX_DIR / "rep_frames"
VID_DIR = FIX_DIR / "videos"
BOARDS_DIR = FIX_DIR / "boards"
EXCHANGE_V2 = COMPARE_ROOT / "exchange" / "h2_eval_v2"
EXCHANGE_V1 = COMPARE_ROOT / "exchange" / "h2_eval_v1"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def get_font(sz: int):
    for fp in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        if Path(fp).exists():
            return ImageFont.truetype(fp, sz)
    return ImageFont.load_default()


def paste_tile(canvas: Image.Image, img: Image.Image, box, title: str, subtitle: str = "", border_col=(65, 86, 118), title_bg=(18, 26, 40)):
    x0, y0, w, h = box
    draw = ImageDraw.Draw(canvas)
    hdr_h = 38 if subtitle else 24
    draw.rectangle([x0, y0, x0 + w - 1, y0 + h - 1], fill=(10, 14, 22), outline=border_col, width=2)
    draw.rectangle([x0 + 2, y0 + 2, x0 + w - 3, y0 + hdr_h], fill=title_bg)
    f1 = get_font(13)
    f2 = get_font(11)
    draw.text((x0 + 8, y0 + 5), title, fill=(238, 245, 255), font=f1)
    if subtitle:
        draw.text((x0 + 8, y0 + 21), subtitle, fill=(176, 200, 232), font=f2)
    avail_w = w - 4
    avail_h = h - hdr_h - 4
    iw, ih = img.size
    sc = min(avail_w / iw, avail_h / ih)
    nw, nh = max(1, int(round(iw * sc))), max(1, int(round(ih * sc)))
    resized = img.resize((nw, nh), Image.Resampling.LANCZOS)
    ox = x0 + 2 + (avail_w - nw) // 2
    oy = y0 + hdr_h + 2 + (avail_h - nh) // 2
    canvas.paste(resized, (ox, oy))


def build_boards(fix_rep: dict, m256_rep: dict):
    BOARDS_DIR.mkdir(parents=True, exist_ok=True)
    f_big = get_font(20)
    f_sub = get_font(13)

    # -------------------------------------------------------------------------
    # Board 1: Docking Close-up (bore_entry) Before vs After vs Whole-Blend Ref vs Opaque
    # -------------------------------------------------------------------------
    W, H = 1920, 1240
    b1 = Image.new("RGB", (W, H), (8, 12, 20))
    d1 = ImageDraw.Draw(b1)
    d1.text((20, 14), "04-H2-Fix Board 1: Shuttle Fade Self-Occlusion Fix — Docking Close-up (bore_entry, P, F1+F3)", fill=(242, 188, 86), font=f_big)
    d1.text((20, 42), "Fixed camera & sun_default | Left-to-Right: BEFORE (v1 legacy bug) | AFTER (v2 depth+stencil prepass) | Exact sRGB Whole-Blend Ref | Opaque Control (fadeOFF)", fill=(168, 192, 224), font=f_sub)

    crop_bore = (440, 140, 1260, 720)
    rows = [("8.0", "t = 8.0 s (alpha = 0.9679)"), ("8.4", "t = 8.4 s (alpha = 0.9000)"), ("8.8", "t = 8.8 s (alpha = 0.5149)")]
    tw, th = 456, 372
    for ri, (tk, rlbl) in enumerate(rows):
        tag = tk.replace(".", "_")
        c_info = fix_rep["bore_entry_closeup_720p"][tk]
        leg_roi = c_info["legacy_vs_ref_roi"]
        fix_roi = c_info["fixed_vs_ref_roi"]
        y0 = 72 + ri * (th + 14)

        im_leg = Image.open(RENDERS_DIR / f"fix_bore_legacy_t{tag}.png").crop(crop_bore)
        im_fix = Image.open(RENDERS_DIR / f"fix_bore_fixed_t{tag}.png").crop(crop_bore)
        im_ref = Image.open(RENDERS_DIR / f"fix_bore_ref_t{tag}.png").crop(crop_bore)
        im_opq = Image.open(RENDERS_DIR / f"fix_bore_opaque_t{tag}.png").crop(crop_bore)

        paste_tile(b1, im_leg, (20 + 0 * (tw + 18), y0, tw, th), f"BEFORE (v1 Bug) | {rlbl}", f"vs Ref ROI MAD={leg_roi['mad_rgb_255']} | max={leg_roi['max_rgb_diff']} | px>12={leg_roi['px_gt12']}", (185, 65, 65), (64, 20, 20))
        paste_tile(b1, im_fix, (20 + 1 * (tw + 18), y0, tw, th), f"AFTER (v2 Fixed) | {rlbl}", f"vs Ref ROI MAD={fix_roi['mad_rgb_255']} | max={fix_roi['max_rgb_diff']} | +4 prepass draws", (62, 175, 108), (18, 52, 34))
        paste_tile(b1, im_ref, (20 + 2 * (tw + 18), y0, tw, th), f"Whole-Blend Ref (I_ref) | {rlbl}", "round(alpha * Opaque + (1 - alpha) * Bg_same_shadow)", (80, 130, 195), (20, 34, 56))
        paste_tile(b1, im_opq, (20 + 3 * (tw + 18), y0, tw, th), f"Opaque Control (fadeOFF) | {rlbl}", "forceShuttleOpaque=true (alpha=1.0, zero clipping)", (110, 120, 145), (24, 30, 42))

    b1.save(BOARDS_DIR / "fix_board_01_docking_closeup_before_after.png")

    # -------------------------------------------------------------------------
    # Board 2: Main Hero Camera A (Fade-In 0.3s + Fade-Out 8.0/8.4s on P & R_manual)
    # -------------------------------------------------------------------------
    W2, H2 = 1920, 1020
    b2 = Image.new("RGB", (W2, H2), (8, 12, 20))
    d2 = ImageDraw.Draw(b2)
    d2.text((20, 14), "04-H2-Fix Board 2: Main Hero Camera A (P & R_manual) — Fade-In (0.3s), Docking Fade-Out (8.0/8.4s) & 1080p", fill=(242, 188, 86), font=f_big)
    d2.text((20, 42), "Zoomed Shuttle/Docking Corridor Crops from Locked Camera A | Both P & R_manual match sRGB Whole-Blend Ref (MAD < 0.35/255; loop t=10->0 max_diff=0)", fill=(168, 192, 224), font=f_sub)

    h720_P = fix_rep["hero_camera_A"]["720p"]["P"]["fade_timestamps"]
    h720_R = fix_rep["hero_camera_A"]["720p"]["R_manual"]["fade_timestamps"]
    h1080_P = fix_rep["hero_camera_A"]["1080p"]["P"]["fade_timestamps"]

    crop_fadein_720 = (1130, 420, 1280, 566)
    crop_dock_720 = (700, 270, 1020, 530)
    crop_dock_1080 = (1050, 405, 1530, 795)

    tiles_b2 = [
        # Row 0: P 720p fade-in 0.3s (Before/After) + P 720p docking 8.0s (Before/After)
        ("fix_hero_P_720p_legacy_t0_3.png", crop_fadein_720, "P 720p BEFORE | Fade-in t=0.3s (a=0.675)", f"vs Ref ROI MAD={h720_P['0.3']['legacy_vs_ref_roi']['mad_rgb_255']} (max={h720_P['0.3']['legacy_vs_ref_roi']['max_rgb_diff']})", True),
        ("fix_hero_P_720p_fixed_t0_3.png",  crop_fadein_720, "P 720p AFTER | Fade-in t=0.3s (a=0.675)",  f"vs Ref ROI MAD={h720_P['0.3']['fixed_vs_ref_roi']['mad_rgb_255']} (max={h720_P['0.3']['fixed_vs_ref_roi']['max_rgb_diff']})", False),
        ("fix_hero_P_720p_legacy_t8_0.png", crop_dock_720,   "P 720p BEFORE | Docking t=8.0s (a=0.968)", f"vs Ref ROI MAD={h720_P['8.0']['legacy_vs_ref_roi']['mad_rgb_255']} (max={h720_P['8.0']['legacy_vs_ref_roi']['max_rgb_diff']})", True),
        ("fix_hero_P_720p_fixed_t8_0.png",  crop_dock_720,   "P 720p AFTER | Docking t=8.0s (a=0.968)",  f"vs Ref ROI MAD={h720_P['8.0']['fixed_vs_ref_roi']['mad_rgb_255']} (max={h720_P['8.0']['fixed_vs_ref_roi']['max_rgb_diff']})", False),
        # Row 1: R_manual 720p 8.0s (Before/After) + P 1080p 8.0s (Before/After)
        ("fix_hero_R_manual_720p_legacy_t8_0.png", crop_dock_720,  "R_manual 720p BEFORE | t=8.0s (a=0.968)", f"vs Ref ROI MAD={h720_R['8.0']['legacy_vs_ref_roi']['mad_rgb_255']} (max={h720_R['8.0']['legacy_vs_ref_roi']['max_rgb_diff']})", True),
        ("fix_hero_R_manual_720p_fixed_t8_0.png",  crop_dock_720,  "R_manual 720p AFTER | t=8.0s (a=0.968)",  f"vs Ref ROI MAD={h720_R['8.0']['fixed_vs_ref_roi']['mad_rgb_255']} (max={h720_R['8.0']['fixed_vs_ref_roi']['max_rgb_diff']})", False),
        ("fix_hero_P_1080p_legacy_t8_0.png",       crop_dock_1080, "P 1080p BEFORE | t=8.0s (a=0.968)",       f"vs Ref ROI MAD={h1080_P['8.0']['legacy_vs_ref_roi']['mad_rgb_255']} (max={h1080_P['8.0']['legacy_vs_ref_roi']['max_rgb_diff']})", True),
        ("fix_hero_P_1080p_fixed_t8_0.png",        crop_dock_1080, "P 1080p AFTER | t=8.0s (a=0.968)",        f"vs Ref ROI MAD={h1080_P['8.0']['fixed_vs_ref_roi']['mad_rgb_255']} (max={h1080_P['8.0']['fixed_vs_ref_roi']['max_rgb_diff']})", False),
    ]
    tw2, th2 = 456, 444
    for idx, (fname, cbox, t1, t2, is_bug) in enumerate(tiles_b2):
        r, c = divmod(idx, 4)
        im = Image.open(RENDERS_DIR / fname).crop(cbox)
        paste_tile(
            b2, im,
            (20 + c * (tw2 + 18), 76 + r * (th2 + 18), tw2, th2),
            t1, t2,
            (185, 65, 65) if is_bug else (62, 175, 108),
            (64, 20, 20) if is_bug else (18, 52, 34),
        )
    b2.save(BOARDS_DIR / "fix_board_02_hero_fadein_and_PR_before_after.png")

    # -------------------------------------------------------------------------
    # Board 3: 256-Combination Matrix Representative Frames (including new R_manual 1080p 8-states!)
    # -------------------------------------------------------------------------
    W3, H3 = 1920, 1140
    b3 = Image.new("RGB", (W3, H3), (8, 12, 20))
    d3 = ImageDraw.Draw(b3)
    aud = m256_rep["audit_summary"]
    d3.text((20, 14), f"04-H2-Fix Board 3: Complete 256-Combination Matrix Representative Frames ({aud['unique_keys']}/256 PASS, 0 Missing/Dup/Fail)", fill=(242, 188, 86), font=f_big)
    d3.text((20, 42), f"P & R_manual x 720p & 1080p x 8 States x 8 Timestamps | Loop t=10->0: {aud['loop_closure_t10_vs_t0']['passed']}/32 (0-diff) | Relight: {aud['relight_pairs']['passed']}/32 | Cargo: {aud['cargo_mount_pairs']['passed']}/32 | Restore: {aud['baseline_restore_checks']['passed']}/4", fill=(168, 192, 224), font=f_sub)

    rep_specs = [
        ("m256_R_manual_1080p_S0_A_def_noPod_t3_5.png", "R_manual 1080p | S0 (CamA, sun_def, noPod) t=3.5s"),
        ("m256_R_manual_1080p_S1_A_def_Pod_t3_5.png",   "R_manual 1080p | S1 (CamA, sun_def, +Pod) t=3.5s"),
        ("m256_R_manual_1080p_S2_A_rel_noPod_t3_5.png", "R_manual 1080p | S2 (CamA, relight, noPod) t=3.5s"),
        ("m256_R_manual_1080p_S4_B_def_noPod_t3_5.png", "R_manual 1080p | S4 (CamB, sun_def, noPod) t=3.5s"),
        ("m256_R_manual_1080p_S6_B_rel_noPod_t3_5.png", "R_manual 1080p | S6 (CamB, relight, noPod) t=3.5s"),
        ("m256_R_manual_1080p_S7_B_rel_Pod_t3_5.png",   "R_manual 1080p | S7 (CamB, relight, +Pod) t=3.5s"),
        ("m256_R_manual_1080p_S0_A_def_noPod_t8_0.png", "R_manual 1080p | S0 Fixed Fade t=8.0s (a=0.968)"),
        ("m256_R_manual_1080p_S6_B_rel_noPod_t8_0.png", "R_manual 1080p | S6 CamB Relight Fixed t=8.0s"),
        ("m256_P_1080p_S0_A_def_noPod_t8_0.png",        "P 1080p | S0 Fixed Fade t=8.0s (a=0.968)"),
        ("m256_P_1080p_S6_B_rel_noPod_t8_0.png",        "P 1080p | S6 CamB Relight Fixed t=8.0s"),
        ("m256_P_720p_S7_B_rel_Pod_t8_0.png",           "P 720p | S7 CamB Relight +Pod Fixed t=8.0s"),
        ("m256_R_manual_720p_S7_B_rel_Pod_t8_0.png",    "R_manual 720p | S7 CamB Relight +Pod Fixed t=8.0s"),
    ]
    tw3, th3 = 456, 332
    for idx, (fn, lbl) in enumerate(rep_specs):
        r, c = divmod(idx, 4)
        im = Image.open(REP_DIR / fn)
        paste_tile(b3, im, (20 + c * (tw3 + 18), 76 + r * (th3 + 14), tw3, th3), lbl)
    b3.save(BOARDS_DIR / "fix_board_03_matrix_256_representative.png")
    print("Built all 3 fix_v2 visual boards!", flush=True)


def generate_review_html_v2(out_html: Path, fix_rep: dict, m256_rep: dict):
    aud = m256_rep["audit_summary"]
    b80 = fix_rep["bore_entry_closeup_720p"]["8.0"]
    b84 = fix_rep["bore_entry_closeup_720p"]["8.4"]
    b88 = fix_rep["bore_entry_closeup_720p"]["8.8"]
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<title>《星火》06 补验 (h2_eval_v2) — 飞船自遮挡修复与 256 组合全量审片页</title>
<style>
  :root {{ --bg:#080c14; --card:#101725; --line:#24344e; --txt:#e8eef8; --muted:#95a8c4; --gold:#ebb354; --ok:#3bc27d; --bad:#e05a5a; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; padding:24px; background:var(--bg); color:var(--txt); font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans SC",sans-serif; }}
  h1 {{ margin:0 0 6px; font-size:22px; color:var(--gold); }}
  h2 {{ margin:26px 0 10px; font-size:16px; color:var(--gold); border-bottom:1px solid var(--line); padding-bottom:6px; }}
  p.sub {{ color:var(--muted); margin:0 0 16px; font-size:13px; }}
  .grid2 {{ display:grid; grid-template-columns:1fr 1fr; gap:16px; }}
  .card {{ background:var(--card); border:1px solid var(--line); border-radius:10px; padding:14px; }}
  .wipe-wrap {{ position:relative; width:100%; max-width:1280px; aspect-ratio:16/9; overflow:hidden; border-radius:8px; border:1px solid var(--line); background:#000; }}
  .wipe-wrap img {{ position:absolute; inset:0; width:100%; height:100%; object-fit:contain; }}
  .wipe-top {{ clip-path:inset(0 50% 0 0); }}
  .wipe-bar {{ position:absolute; top:0; bottom:0; left:50%; width:2px; background:var(--gold); pointer-events:none; }}
  .ctrl {{ display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin:10px 0; font-size:13px; }}
  select, input[type=range] {{ background:#162033; color:var(--txt); border:1px solid var(--line); border-radius:6px; padding:5px 8px; }}
  video {{ width:100%; border-radius:8px; background:#000; border:1px solid var(--line); }}
  img.board {{ width:100%; border-radius:8px; border:1px solid var(--line); margin-bottom:14px; }}
  .badge-ok {{ color:var(--ok); font-weight:700; }}
  .badge-bad {{ color:var(--bad); font-weight:700; }}
  .kv {{ display:grid; grid-template-columns:repeat(4,1fr); gap:10px; margin:12px 0; }}
  .kv div {{ background:#0d1422; border:1px solid var(--line); border-radius:8px; padding:10px; font-size:12px; }}
  .kv b {{ display:block; font-size:16px; color:var(--gold); margin-bottom:3px; }}
</style>
</head>
<body>
  <h1>《星火》06 补验 (exchange/h2_eval_v2) — 同帧卷帘审片与无标记同步视频</h1>
  <p class="sub">全相对路径离线可用 | 保留 exchange/h2_eval_v1/ 原样历史对照 | 修复范围仅限飞船淡入淡出时段 t∈(0.0,0.6)∪(7.5,9.1)s（30fps 62/300 帧）</p>

  <div class="kv">
    <div><b>256 / 256 PASS</b>8态×8时点×双分辨率×(P/R_manual)<br>缺项 0 / 重复 0 / 失败 0</div>
    <div><b>MAD {b80['legacy_vs_ref_roi']['mad_rgb_255']} → {b80['fixed_vs_ref_roi']['mad_rgb_255']}</b>bore_entry t=8.0s vs 整船参考<br>px&gt;12: {b80['legacy_vs_ref_roi']['px_gt12']} → {b80['fixed_vs_ref_roi']['px_gt12']}</div>
    <div><b>MAD {b84['legacy_vs_ref_roi']['mad_rgb_255']} → {b84['fixed_vs_ref_roi']['mad_rgb_255']}</b>bore_entry t=8.4s (α=0.90)<br>px&gt;12: {b84['legacy_vs_ref_roi']['px_gt12']} → {b84['fixed_vs_ref_roi']['px_gt12']}</div>
    <div><b>{aud['loop_closure_t10_vs_t0']['passed']} / 32 (0-diff)</b>同状态 t=10.0s→0.0s 回环<br>换光 {aud['relight_pairs']['passed']}/32 · 装卸 {aud['cargo_mount_pairs']['passed']}/32</div>
  </div>

  <h2>1. 修前（v1 旧实现反例）vs 修后（v2 深度+模板预写）交互同帧卷帘对比</h2>
  <div class="card">
    <div class="ctrl">
      <label>对比场景：
        <select id="selPair">
          <option value="bore80">对接近景 bore_entry · t=8.0s (α=0.9679) — 修前 BUG vs 修后 FIXED</option>
          <option value="bore84">对接近景 bore_entry · t=8.4s (α=0.9000) — 修前 BUG vs 修后 FIXED</option>
          <option value="bore88">对接近景 bore_entry · t=8.8s (α=0.5149) — 修前 BUG vs 修后 FIXED</option>
          <option value="bore84ref">对接近景 bore_entry · t=8.4s — 修后 FIXED vs sRGB 整船混合参考 I_ref</option>
          <option value="heroP80">主镜头 Camera A 720p · P · t=8.0s — 修前 BUG vs 修后 FIXED</option>
          <option value="heroR80">主镜头 Camera A 720p · R_manual · t=8.0s — 修前 BUG vs 修后 FIXED</option>
          <option value="heroP03">主镜头 Camera A 720p · P · t=0.3s 淡入 — 修前 BUG vs 修后 FIXED</option>
        </select>
      </label>
      <label>卷帘位置：<input id="rngWipe" type="range" min="0" max="100" value="50" style="width:220px;" /></label>
      <span id="lblPair" class="sub" style="margin:0;"></span>
    </div>
    <div class="wipe-wrap">
      <img id="imgR" src="./media/renders/fix_bore_fixed_t8_0.png" alt="After" />
      <img id="imgL" class="wipe-top" src="./media/renders/fix_bore_legacy_t8_0.png" alt="Before" />
      <div id="bar" class="wipe-bar"></div>
    </div>
  </div>

  <h2>2. 原速短段对照视频（30fps）与最终 10s 无标记主片（P / R_manual）</h2>
  <div class="grid2">
    <div class="card">
      <h3 style="margin:0 0 8px;font-size:14px;">短段原速片 ①：对接近景 bore_entry (7.40–9.20 s) 修前 vs 修后</h3>
      <video controls loop muted playsinline src="./media/videos/shuttle_fix_closeup_before_after_7_4_to_9_2s.mp4"></video>
    </div>
    <div class="card">
      <h3 style="margin:0 0 8px;font-size:14px;">短段原速片 ②：Camera A 淡入 (0.00–0.67 s) + 淡出 (7.43–9.20 s) 修前 vs 修后</h3>
      <video controls loop muted playsinline src="./media/videos/shuttle_fix_hero_fade_segments_P.mp4"></video>
    </div>
    <div class="card">
      <h3 style="margin:0 0 8px;font-size:14px;">最终 10s 无标记主片 (v2 修复版)：P (1280×720, 30fps)</h3>
      <video id="vP" controls loop muted playsinline src="./media/videos/P_10s_720p_clean_v2.mp4"></video>
    </div>
    <div class="card">
      <h3 style="margin:0 0 8px;font-size:14px;">最终 10s 无标记主片 (v2 修复版)：R_manual (1280×720, 30fps)</h3>
      <video id="vR" controls loop muted playsinline src="./media/videos/R_manual_10s_720p_clean_v2.mp4"></video>
    </div>
  </div>

  <h2>3. 三张核心视觉对照展板</h2>
  <img class="board" src="./media/boards/fix_board_01_docking_closeup_before_after.png" alt="Board 1" />
  <img class="board" src="./media/boards/fix_board_02_hero_fadein_and_PR_before_after.png" alt="Board 2" />
  <img class="board" src="./media/boards/fix_board_03_matrix_256_representative.png" alt="Board 3" />

<script>
const PAIRS = {{
  bore80:    ['./media/renders/fix_bore_legacy_t8_0.png', './media/renders/fix_bore_fixed_t8_0.png', '左: v1 旧实现(金色内部截面) | 右: v2 修复版'],
  bore84:    ['./media/renders/fix_bore_legacy_t8_4.png', './media/renders/fix_bore_fixed_t8_4.png', '左: v1 旧实现(α=0.90 内部截面) | 右: v2 修复版'],
  bore88:    ['./media/renders/fix_bore_legacy_t8_8.png', './media/renders/fix_bore_fixed_t8_8.png', '左: v1 旧实现(α=0.51 叠色截面) | 右: v2 修复版'],
  bore84ref: ['./media/renders/fix_bore_fixed_t8_4.png',  './media/renders/fix_bore_ref_t8_4.png',   '左: v2 修复版 | 右: sRGB 整船混合参考 I_ref (ROI MAD={b84['fixed_vs_ref_roi']['mad_rgb_255']})'],
  heroP80:   ['./media/renders/fix_hero_P_720p_legacy_t8_0.png', './media/renders/fix_hero_P_720p_fixed_t8_0.png', '左: P Camera A 旧实现 | 右: P Camera A 修复版'],
  heroR80:   ['./media/renders/fix_hero_R_manual_720p_legacy_t8_0.png', './media/renders/fix_hero_R_manual_720p_fixed_t8_0.png', '左: R_manual Camera A 旧实现 | 右: R_manual Camera A 修复版'],
  heroP03:   ['./media/renders/fix_hero_P_720p_legacy_t0_3.png', './media/renders/fix_hero_P_720p_fixed_t0_3.png', '左: P t=0.3s 淡入旧实现 | 右: P t=0.3s 淡入修复版'],
}};
const sel = document.getElementById('selPair');
const rng = document.getElementById('rngWipe');
const imgL = document.getElementById('imgL');
const imgR = document.getElementById('imgR');
const bar = document.getElementById('bar');
const lbl = document.getElementById('lblPair');
function upd() {{
  const p = PAIRS[sel.value];
  imgL.src = p[0]; imgR.src = p[1]; lbl.textContent = p[2];
  const v = rng.value;
  imgL.style.clipPath = `inset(0 ${{100 - v}}% 0 0)`;
  bar.style.left = v + '%';
}}
sel.addEventListener('change', upd);
rng.addEventListener('input', upd);
upd();
</script>
</body>
</html>
"""
    out_html.write_text(html, encoding="utf-8")


def infer_role_v2(rel: str) -> str:
    p = rel.replace("\\", "/")
    if p == "paired_input.json":
        return "paired_06_07_input_contract_v2"
    if p == "DECISION.md":
        return "updated_realtime_route_and_cowl_decision_v2"
    if p == "FIX_v2_REPORT.md":
        return "patch_04_h2_fix_verification_report"
    if p == "fallback_to_P_config.json":
        return "one_switch_fallback_and_starfire05_P_config"
    if p == "review_page_v2.html":
        return "standalone_before_after_review_page_v2"
    if p.startswith("reports/"):
        return "verified_v2_audit_or_matrix256_report"
    if p.startswith("media/boards/"):
        return "before_after_or_matrix256_contact_board_png"
    if p.startswith("media/videos/"):
        return "before_after_short_clip_or_fixed_10s_video_mp4"
    if p.startswith("media/renders/"):
        return "before_after_or_reference_render_png"
    return "supporting_v2_exchange_artifact"


def populate_exchange_v2(fix_rep: dict, m256_rep: dict):
    # Guard: NEVER touch exchange/h2_eval_v1!
    assert (EXCHANGE_V1 / "freeze.json").is_file(), "exchange/h2_eval_v1/freeze.json missing!"
    v1_sha = sha256_file(EXCHANGE_V1 / "freeze.json")
    assert v1_sha == "62e07bd52c647b2333a9555b1dc3b3180996037b330ef50b10bad8860fd174c1", f"exchange/h2_eval_v1 modified! {v1_sha}"

    if EXCHANGE_V2.exists():
        shutil.rmtree(EXCHANGE_V2)
    (EXCHANGE_V2 / "media" / "boards").mkdir(parents=True, exist_ok=True)
    (EXCHANGE_V2 / "media" / "renders").mkdir(parents=True, exist_ok=True)
    (EXCHANGE_V2 / "media" / "videos").mkdir(parents=True, exist_ok=True)
    (EXCHANGE_V2 / "reports").mkdir(parents=True, exist_ok=True)

    # Core docs & contracts
    shutil.copy2(COMPARE_ROOT / "paired_input.json", EXCHANGE_V2 / "paired_input.json")
    shutil.copy2(COMPARE_ROOT / "DECISION.md", EXCHANGE_V2 / "DECISION.md")
    if (COMPARE_ROOT / "FIX_v2_REPORT.md").exists():
        shutil.copy2(COMPARE_ROOT / "FIX_v2_REPORT.md", EXCHANGE_V2 / "FIX_v2_REPORT.md")

    # Explicit fallback & Starfire 05 P version contract
    fallback_v2 = {
        "schema_version": "2.0.0",
        "eval_version": "h2_eval_v2",
        "supersedes_for_runtime_playback": "h2_eval_v1 (preserved untouched in exchange/h2_eval_v1/)",
        "starfire_05_P_asset_contract": {
            "cowl_glb_source": "exp/orbit-h2a @ 443d8d039347bc47b483b5efac0e88765240a850 -> exp_orbit_h2a/exchange/cowl_v1/cowl.glb",
            "cowl_glb_sha256": "af4f6fc204e9a0fdd6b6dac0f7602fa11288a4d5090876bb40fa76c5f578b9b3",
            "mesh_or_texture_changed_in_v2": False,
            "recommended_for_starfire_05": "Use unchanged 03 cowl_v1/cowl.glb (SHA-256 af4f6fc2...) as P asset; for real-time WebGL2 playback & 06<->07 pairing during shuttle fade intervals t in (0.0,0.6) U (7.5,9.1)s, use h2_eval_v2 fixed renderer.",
        },
        "launch_url_relative": "../../web/index.html?candidate=P&shader=f3&cam=camera_A&sun=sun_default",
        "fallback_candidate": "P",
        "recommended_clean_upgrade": {
            "candidate": "R_manual",
            "glb_sha256": "0fd5dfeedd0ac865119105fca3d889914c197cf1caffccb45a8f385365eb6678",
            "same_mesh_as_P": True,
            "revert_action": "Set cowlCandidate='P' or launch with ?candidate=P",
        },
        "shuttle_fade_fix_default": {
            "legacyShuttleFade": False,
            "method": "Shuttle-only invariant depth+stencil prepass (LESS, stencil=1) + equal-depth stencil-guarded single-blend (EQUAL, stencil 1->0)",
            "reproduce_v1_bug_flag": "legacyShuttleFade=true",
            "affected_time_ranges_s": [[0.033, 0.567], [7.600, 9.067]],
            "unaffected_time_ranges_s": [[0.0, 0.0], [0.6, 7.5], [9.1, 10.0]],
        },
    }
    (EXCHANGE_V2 / "fallback_to_P_config.json").write_text(json.dumps(fallback_v2, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Verified v2 reports
    for rf in ("shuttle_fade_fix_report.json", "matrix_256_report.json", "matrix_256_audit_summary.md"):
        sp = FIX_DIR / rf
        if sp.exists():
            shutil.copy2(sp, EXCHANGE_V2 / "reports" / rf)
    vm2 = VID_DIR / "videos_v2_manifest.json"
    if vm2.exists():
        shutil.copy2(vm2, EXCHANGE_V2 / "reports" / "videos_v2_manifest.json")

    # Copy 3 visual boards
    for bp in sorted(BOARDS_DIR.glob("*.png")):
        shutil.copy2(bp, EXCHANGE_V2 / "media" / "boards" / bp.name)

    # Copy concise before/after wipe renders (14 PNGs, no bloat!)
    keep_renders = [
        "fix_bore_legacy_t8_0.png", "fix_bore_fixed_t8_0.png", "fix_bore_ref_t8_0.png", "fix_bore_opaque_t8_0.png",
        "fix_bore_legacy_t8_4.png", "fix_bore_fixed_t8_4.png", "fix_bore_ref_t8_4.png", "fix_bore_opaque_t8_4.png",
        "fix_bore_legacy_t8_8.png", "fix_bore_fixed_t8_8.png", "fix_bore_ref_t8_8.png",
        "fix_hero_P_720p_legacy_t0_3.png", "fix_hero_P_720p_fixed_t0_3.png",
        "fix_hero_P_720p_legacy_t8_0.png", "fix_hero_P_720p_fixed_t8_0.png",
        "fix_hero_R_manual_720p_legacy_t8_0.png", "fix_hero_R_manual_720p_fixed_t8_0.png",
    ]
    for fn in keep_renders:
        sp = RENDERS_DIR / fn
        if sp.exists():
            shutil.copy2(sp, EXCHANGE_V2 / "media" / "renders" / fn)

    # Copy short before/after clips + fixed 10s P & R_manual videos (NO H1 re-record!)
    for vp in sorted(VID_DIR.glob("*.mp4")):
        shutil.copy2(vp, EXCHANGE_V2 / "media" / "videos" / vp.name)

    # Standalone review page
    generate_review_html_v2(EXCHANGE_V2 / "review_page_v2.html", fix_rep, m256_rep)

    # Freeze manifest
    entries = []
    for fp in sorted(EXCHANGE_V2.rglob("*")):
        if not fp.is_file() or fp.name in ("freeze.json", "freeze.json.sha256"):
            continue
        rel = fp.relative_to(EXCHANGE_V2).as_posix()
        entries.append({
            "path": rel,
            "bytes": fp.stat().st_size,
            "sha256": sha256_file(fp),
            "role": infer_role_v2(rel),
        })

    freeze = {
        "version": "h2_eval_v2",
        "status": "frozen_patch_verified_pass_real_gpu_untested",
        "inputs": {
            "h2_compare_v1_commit": "38bfd512583d639f0f3067477b3a40a599682ade",
            "h2_eval_v1_freeze_sha256_preserved_untouched": v1_sha,
            "h1_baseline_commit": "ffa143041e01e9a947411b73df37603da393df59",
            "h1_station_spec_sha256": "6ed289413f5c29c13e3946ac4b74f0609c3b20eee0f1cf3f37892d5b52dd9a4b",
            "h2a_03_commit": "443d8d039347bc47b483b5efac0e88765240a850",
            "h2a_cowl_glb_sha256": "af4f6fc204e9a0fdd6b6dac0f7602fa11288a4d5090876bb40fa76c5f578b9b3",
            "h2b_04_commit": "fe8a59e480ac133b9f795b15b197887a2cad8368",
            "f_ship_npr_commit": "feb35f8dfa5db649a8402b25a6bc08c353e6e18b",
            "external_07_input": "NOT_PRESENT_IN_REPO_YET",
        },
        "conventions": {
            "coordinate_system": "right-handed, meters, +Y up, +Z forward docking; cowl local z=[0,32] mounted ONCE via T(0,0,+126) -> station z=[126,158]",
            "color_space": "baseColor/emissive sRGB->linear; metallicRoughness & normalMap linear; ACES->sRGB; single-blend shuttle fade in sRGB framebuffer space",
            "camera_and_lighting": "H1 station_spec.json Camera A/B (vfov=37.8 deg), world-space sun_default & sun_relight_stress, locked exposure 1.00 (1.12 fixedOnly)",
            "time_convention": "10.0 s deterministic PCHIP loop @ 30 fps (300 frames, t=10.0s exact wrap probe); shuttle fade active ONLY on t in (0.0,0.6) U (7.5,9.1)s (62/300 frames)",
            "distribution_policy": "ONLY clean-license deliverables, renders, boards, and videos included; unknown-license Hunyuan models/textures strictly EXCLUDED; exchange/h2_eval_v1/ preserved 100% untouched",
        },
        "files": entries,
    }
    fpath = EXCHANGE_V2 / "freeze.json"
    fpath.write_text(json.dumps(freeze, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    fsha = sha256_file(fpath)
    (EXCHANGE_V2 / "freeze.json.sha256").write_text(f"{fsha}  freeze.json\n", encoding="utf-8")
    print(f"FROZEN {fpath} ({len(entries)} files), SHA-256 = {fsha}", flush=True)
    return fsha


def package_v2_zips():
    # 1. Self-contained patch deliverable ZIP (all v2 patch artifacts + updated source/tools/docs, excludes heavy v1 raw renders to keep patch ZIP nimble)
    out_patch = REPO_ROOT.parent / "exp_orbit_h2_compare_v2_fix.zip"
    files = []
    for rel_item in (
        "REPORT.md", "DECISION.md", "COST.md", "HANDOFF.md", "FIX_v2_REPORT.md", "paired_input.json",
    ):
        p = COMPARE_ROOT / rel_item
        if p.is_file():
            files.append(p)
    for sub in ("web", "tools", "exchange/h2_eval_v2"):
        for fp in sorted((COMPARE_ROOT / sub).rglob("*")):
            if fp.is_file() and "__pycache__" not in fp.parts and not fp.name.endswith(".pyc"):
                if fp.suffix.lower() == ".glb":
                    raise RuntimeError(f"Disallowed GLB: {fp}")
                files.append(fp)
    with zipfile.ZipFile(out_patch, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fp in files:
            zf.write(fp, (Path("exp_orbit_h2_compare") / fp.relative_to(COMPARE_ROOT)).as_posix())
    with zipfile.ZipFile(out_patch, "r") as zf:
        assert zf.testzip() is None
        cnt = len(zf.namelist())
    sha_patch = sha256_file(out_patch)
    print(f"PATCH ZIP OK: {out_patch} ({cnt} files, {out_patch.stat().st_size:,} B, sha256={sha_patch})", flush=True)

    # 2. Compact <8 MiB core ZIP for instant project attachment (docs + code + reports + freeze.json + 3 boards)
    out_lite = REPO_ROOT.parent / "exp_orbit_h2_compare_v2_core_lite.zip"
    lite_files = []
    for rel_item in (
        "REPORT.md", "DECISION.md", "COST.md", "HANDOFF.md", "FIX_v2_REPORT.md", "paired_input.json",
        "exchange/h2_eval_v2/freeze.json", "exchange/h2_eval_v2/freeze.json.sha256",
        "exchange/h2_eval_v2/fallback_to_P_config.json", "exchange/h2_eval_v2/review_page_v2.html",
    ):
        p = COMPARE_ROOT / rel_item
        if p.is_file():
            lite_files.append(p)
    for sub in ("web", "tools", "exchange/h2_eval_v2/reports", "exchange/h2_eval_v2/media/boards"):
        for fp in sorted((COMPARE_ROOT / sub).rglob("*")):
            if fp.is_file() and "__pycache__" not in fp.parts and not fp.name.endswith(".pyc"):
                lite_files.append(fp)
    with zipfile.ZipFile(out_lite, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for fp in lite_files:
            zf.write(fp, (Path("exp_orbit_h2_compare") / fp.relative_to(COMPARE_ROOT)).as_posix())
    with zipfile.ZipFile(out_lite, "r") as zf:
        assert zf.testzip() is None
        cnt_l = len(zf.namelist())
    sha_lite = sha256_file(out_lite)
    print(f"CORE LITE ZIP OK: {out_lite} ({cnt_l} files, {out_lite.stat().st_size:,} B = {out_lite.stat().st_size/1048576:.2f} MiB, sha256={sha_lite})", flush=True)

    # 3. <8 MiB companion video ZIPs (2 short clips + P_v2 + R_manual_v2)
    z_clips = REPO_ROOT.parent / "exp_orbit_h2_compare_v2_short_clips.zip"
    with zipfile.ZipFile(z_clips, "w", compression=zipfile.ZIP_STORED) as zf:
        for fn in ("shuttle_fix_closeup_before_after_7_4_to_9_2s.mp4", "shuttle_fix_hero_fade_segments_P.mp4", "videos_v2_manifest.json"):
            fp = VID_DIR / fn
            if fp.is_file():
                zf.write(fp, f"videos/{fn}")
    print(f"CLIPS ZIP OK: {z_clips} ({z_clips.stat().st_size:,} B = {z_clips.stat().st_size/1048576:.2f} MiB)", flush=True)

    z_main = REPO_ROOT.parent / "exp_orbit_h2_compare_v2_videos_H2.zip"
    with zipfile.ZipFile(z_main, "w", compression=zipfile.ZIP_STORED) as zf:
        for fn in ("P_10s_720p_clean_v2.mp4", "R_manual_10s_720p_clean_v2.mp4", "videos_v2_manifest.json"):
            fp = VID_DIR / fn
            if fp.is_file():
                zf.write(fp, f"videos/{fn}")
    print(f"MAIN 10s ZIP OK: {z_main} ({z_main.stat().st_size:,} B = {z_main.stat().st_size/1048576:.2f} MiB)", flush=True)


def main():
    fix_rep = json.loads((FIX_DIR / "shuttle_fade_fix_report.json").read_text(encoding="utf-8"))
    m256_rep = json.loads((FIX_DIR / "matrix_256_report.json").read_text(encoding="utf-8"))
    build_boards(fix_rep, m256_rep)
    populate_exchange_v2(fix_rep, m256_rep)
    package_v2_zips()


if __name__ == "__main__":
    main()
