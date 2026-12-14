#!/usr/bin/env python3
"""
Starfire 06 H2 Compare — Contact Board Generator & Standalone Same-Frame HTML Review Page Builder.

Reads deliverables/compare_qa_report.json, deliverables/renders/*, deliverables/masks/*,
and deliverables/videos/* to produce:
  - 7 crisp labeled contact boards (board_01 .. board_07)
  - Standalone interactive same-frame review page (web/review_page.html)
"""

import json
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

COMPARE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = COMPARE_ROOT.parent
RENDERS_DIR = COMPARE_ROOT / "deliverables" / "renders"
MASKS_DIR = COMPARE_ROOT / "deliverables" / "masks"
QA_PATH = COMPARE_ROOT / "deliverables" / "compare_qa_report.json"
CONCEPT_PATH = REPO_ROOT / "exp_orbit_station_h1" / "assets" / "concept" / "concept_art_hero.webp"


def load_font(size=16):
    for p in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def open_rgb(path: Path) -> Image.Image:
    return Image.open(path).convert("RGB")


def center_crop_rel(im: Image.Image, cx_frac, cy_frac, span_frac) -> Image.Image:
    w, h = im.size
    cw = max(64, int(w * span_frac))
    ch = max(36, int(h * span_frac))
    x0 = max(0, min(w - cw, int(w * cx_frac - cw / 2)))
    y0 = max(0, min(h - ch, int(h * cy_frac - ch / 2)))
    return im.crop((x0, y0, x0 + cw, y0 + ch))


def make_board(tiles, cols, tile_w, tile_h, title, subtitle, out_path: Path):
    rows = (len(tiles) + cols - 1) // cols
    pad = 12
    header_h = 64
    cap_h = 34
    bw = cols * tile_w + (cols + 1) * pad
    bh = header_h + rows * (tile_h + cap_h + pad) + pad
    canvas = Image.new("RGB", (bw, bh), (12, 16, 24))
    draw = ImageDraw.Draw(canvas)
    f_t = load_font(20)
    f_s = load_font(13)
    f_c = load_font(12)

    draw.text((pad, 10), title, fill=(242, 200, 118), font=f_t)
    draw.text((pad, 38), subtitle, fill=(172, 190, 214), font=f_s)

    for idx, (im, label, badge) in enumerate(tiles):
        r, c = divmod(idx, cols)
        x0 = pad + c * (tile_w + pad)
        y0 = header_h + r * (tile_h + cap_h + pad)
        thumb = im.resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        canvas.paste(thumb, (x0, y0))
        draw.rectangle([x0, y0 + tile_h, x0 + tile_w, y0 + tile_h + cap_h], fill=(20, 26, 38))
        if badge:
            draw.rectangle([x0, y0 + tile_h, x0 + 8, y0 + tile_h + cap_h], fill=badge)
            draw.text((x0 + 14, y0 + tile_h + 9), label, fill=(235, 240, 248), font=f_c)
        else:
            draw.text((x0 + 10, y0 + tile_h + 9), label, fill=(235, 240, 248), font=f_c)
        draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + tile_h + cap_h - 1], outline=(56, 70, 96), width=1)

    canvas.save(out_path, optimize=True)
    print(f"Wrote {out_path.name} ({bw}x{bh})")


def build_boards(qa: dict):
    GREEN = (46, 170, 108)
    BLUE = (68, 150, 224)
    AMBER = (226, 164, 58)
    PURPLE = (152, 118, 210)
    RED = (210, 56, 56)

    # Copy concept art as PNG for clean relative review page viewing (NOT pixel-subtracted)
    im_concept = open_rgb(CONCEPT_PATH)
    im_concept.save(RENDERS_DIR / "ref_concept_art_hero.png", optimize=True)

    # Board 1: Concept vs H1 vs P (1080p normal + synced detail crops on fore hub & ring)
    im_h1_1080 = open_rgb(RENDERS_DIR / "h1_camA_default_t0_1080p.png")
    im_P_1080 = open_rgb(RENDERS_DIR / "cand_P_camA_def_t0_1080p.png")
    # Crop around hub + cowl + upper-right ochre ring sector
    c_con = center_crop_rel(im_concept, 0.56, 0.44, 0.44)
    c_h1 = center_crop_rel(im_h1_1080, 0.54, 0.46, 0.36)
    c_P = center_crop_rel(im_P_1080, 0.54, 0.46, 0.36)
    make_board(
        [
            (im_concept, "1. Concept Art Reference (visual target, not pixel-diffed)", AMBER),
            (im_h1_1080, "2. H1 Live Baseline (2D plates + Kuwahara, Cam A t=0s)", PURPLE),
            (im_P_1080, "3. H2 Real-3D P (03 station_v1 + cowl_v1, F1+F3, t=0s)", GREEN),
            (c_con, "4. Concept Detail Crop (ring truss, hub massing, ceramic/ochre)", AMBER),
            (c_h1, "5. H1 Detail Crop (baked 2D hub + Kuwahara soft ring)", PURPLE),
            (c_P, "6. H2 P Detail Crop (real 3D PBR shadows, crisp portholes, F3)", GREEN),
        ],
        cols=3, tile_w=460, tile_h=259,
        title="06 H2 COMPARE — HERO SHOT: CONCEPT vs H1 BASELINE vs H2 REAL-3D (P)",
        subtitle="Exact H1 35mm/37.8 deg Camera A, sun_default, t=0.0s, 1920x1080 source frames. Top: normal framing; Bottom: synced detail crops.",
        out_path=RENDERS_DIR / "board_01_h1_concept_P.png",
    )

    # Board 2: Shader Ablation on P (Neutral PBR vs F1 vs F1+F3)
    ab = qa["shader_ablation_on_P"]
    make_board(
        [
            (open_rgb(RENDERS_DIR / "ablation_P_camA_neutral_720p.png"), "1. Cam A — Neutral GGX PBR", BLUE),
            (open_rgb(RENDERS_DIR / "ablation_P_camA_f1_720p.png"), f"2. Cam A — F1 Painterly (vs Neu MAD={ab['camA_f1_vs_neutral']['mad_rgb_255']})", AMBER),
            (open_rgb(RENDERS_DIR / "ablation_P_camA_f3_720p.png"), f"3. Cam A — F1+F3 Selected (vs F1 MAD={ab['camA_f3_vs_f1']['mad_rgb_255']})", GREEN),
            (open_rgb(RENDERS_DIR / "ablation_P_ochre_neutral.png"), "4. Ochre Close-Up — Neutral PBR", BLUE),
            (open_rgb(RENDERS_DIR / "ablation_P_ochre_f1.png"), f"5. Ochre Close-Up — F1 (vs Neu MAD={ab['ochre_closeup_f1_vs_neutral']['mad_rgb_255']})", AMBER),
            (open_rgb(RENDERS_DIR / "ablation_P_ochre_f3.png"), f"6. Ochre Close-Up — F1+F3 Object-Space (vs F1 MAD={ab['ochre_closeup_f3_vs_f1']['mad_rgb_255']})", GREEN),
        ],
        cols=3, tile_w=460, tile_h=259,
        title="06 H2 COMPARE — SHADER ABLATION ON P (NEUTRAL PBR vs F1 vs F1+F3 FROM feb35f8)",
        subtitle="Retains 03->07 F1+F3 default (strokeStrength=0.90, strokeScale=0.026, normalStrength=1.35, exposure=1.00); zero railway/ship artifacts.",
        out_path=RENDERS_DIR / "board_02_f1_vs_f3_ablation.png",
    )

    # Board 3: Real-PBR Read/Write & Replacement Proof on P
    pd = qa["pbr_and_replacement_probes"]["diffs"]
    make_board(
        [
            (open_rgb(RENDERS_DIR / "probe_P_01_normal.png"), "1. P Real PBR+F3 Baseline (cowl_hero)", GREEN),
            (open_rgb(RENDERS_DIR / "probe_P_02_checker.png"), f"2. UV0 Checker (ROI MAD={pd['cowl_hero_checker_vs_normal']['mad_rgb_255']})", BLUE),
            (open_rgb(RENDERS_DIR / "probe_P_03_mr_swap.png"), f"3. M/R Linear Swap (ROI MAD={pd['cowl_hero_mr_swap_vs_normal']['mad_rgb_255']})", AMBER),
            (open_rgb(RENDERS_DIR / "probe_P_04_normal_off.png"), f"4. Normal Map OFF (max diff={pd['cowl_hero_normal_off_vs_normal']['max_diff']})", AMBER),
            (open_rgb(RENDERS_DIR / "probe_P_05_h1_legacy.png"), f"5. H1 Legacy COLOR_0.a (MAD={pd['cowl_hero_h1_legacy_vs_normal']['mad_rgb_255']})", PURPLE),
            (open_rgb(RENDERS_DIR / "probe_P_06_solid_red.png"), "6. Solid Crimson Replacement (cowl_hero)", RED),
            (open_rgb(RENDERS_DIR / "probe_camA_P_solid_red.png"), f"7. Cam A Solid Red Proof (MAD={pd['camA_solid_red_vs_normal']['mad_rgb_255']})", RED),
            (open_rgb(RENDERS_DIR / "probe_camA_P_hidden.png"), f"8. Cam A Hidden -> 15.95m Core (MAD={pd['camA_hidden_vs_normal']['mad_rgb_255']:.1f})", BLUE),
        ],
        cols=4, tile_w=355, tile_h=200,
        title="06 H2 COMPARE — REAL-PBR READ/WRITE PROBES & IN-PLACE REPLACEMENT VERIFICATION (P)",
        subtitle="Proves sRGB baseColor/emissive, linear M/R & normal sampling, H1 legacy fallback, solid-red swap, and 15.95m core barrel underneath.",
        out_path=RENDERS_DIR / "board_03_pbr_probes_and_replace.png",
    )

    # Board 4: P / R_manual / R_transfer* / G_cleaned* (Normal Distance Crop + Close-Up + Clay Shape Isolation)
    vs_p = qa["candidate_comparisons"]["vs_P_diffs"]
    clay = qa["candidate_comparisons"]["uniform_clay_P_vs_G"]
    cands = ["P", "R_manual", "R_transfer", "G_cleaned"]
    # Crop around cowl on 1080p Cam A using actual mask bbox!
    bbox_1080 = qa["cowl_visibility_and_occlusion"]["1080p"]["camera_A"]["bbox_px"]
    def crop_cowl_1080(im):
        x0, y0, x1, y1 = bbox_1080
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        cw, ch = 480, 270
        lx = max(0, min(1920 - cw, int(cx - cw / 2)))
        ly = max(0, min(1080 - ch, int(cy - ch / 2)))
        return im.crop((lx, ly, lx + cw, ly + ch))

    tiles_b4 = []
    for c in cands:
        im = open_rgb(RENDERS_DIR / f"cand_{c}_camA_def_t0_1080p.png")
        lbl = f"1080p CamA Crop: {c}" if c == "P" else f"1080p Crop: {c} (ROI MAD={vs_p[c]['camA_def_t0_1080p']['cowl_roi']['mad_rgb_255']})"
        badge = GREEN if c in ("P", "R_manual") else AMBER
        tiles_b4.append((crop_cowl_1080(im), lbl, badge))
    for c in cands:
        im = open_rgb(RENDERS_DIR / f"cand_{c}_cowl_hero_rel_720p.png")
        lbl = f"Close-Up: {c} (592t base)" if c == "P" else f"Close-Up: {c} (ROI MAD={vs_p[c]['cowl_hero_rel']['cowl_roi']['mad_rgb_255']})"
        badge = GREEN if c in ("P", "R_manual") else AMBER
        tiles_b4.append((im, lbl, badge))
    tiles_b4.extend([
        (open_rgb(RENDERS_DIR / "clay_P_cowl_hero.png"), "Clay Shape Isolation: P (592 tris)", BLUE),
        (open_rgb(RENDERS_DIR / "clay_G_cleaned_cowl_hero.png"), f"Clay Shape: G_cleaned (8448t, ROI MAD={clay['cowl_hero']['cowl_roi']['mad_rgb_255']})", AMBER),
        (open_rgb(RENDERS_DIR / "cand_P_cowl_rear_rel_720p.png"), "Side-Rear z=126 Seam: P (design supp.)", GREEN),
        (open_rgb(RENDERS_DIR / "cand_G_cleaned_cowl_rear_rel_720p.png"), "Side-Rear z=126 Seam: G_cleaned*", AMBER),
    ])
    make_board(
        tiles_b4, cols=4, tile_w=355, tile_h=200,
        title="06 H2 COMPARE — CANDIDATES: P vs R_manual vs R_transfer* vs G_cleaned* (LOCKED STATION & NPR)",
        subtitle="(*R_transfer & G_cleaned are internal-only comparison refs, non-redistributable). Top: 1080p CamA 4x crop; Mid: Close-up; Bot: Clay shape & rear seam.",
        out_path=RENDERS_DIR / "board_04_prg_clay_and_materials.png",
    )

    # Board 5: Full 8-State Stress Matrix on P (t=3.5s, 720p)
    s_labels = [
        ("S0_A_def_noPod", "S0: Cam A | sun_default | no cargo_pod", GREEN),
        ("S1_A_def_Pod",   "S1: Cam A | sun_default | +cargo_pod_01", BLUE),
        ("S2_A_rel_noPod", "S2: Cam A | sun_relight | no cargo_pod", AMBER),
        ("S3_A_rel_Pod",   "S3: Cam A | sun_relight | +cargo_pod_01", AMBER),
        ("S4_B_def_noPod", "S4: Cam B | sun_default | no cargo_pod", GREEN),
        ("S5_B_def_Pod",   "S5: Cam B | sun_default | +cargo_pod_01", BLUE),
        ("S6_B_rel_noPod", "S6: Cam B | sun_relight | no cargo_pod", AMBER),
        ("S7_B_rel_Pod",   "S7: Cam B | sun_relight | +cargo_pod_01", AMBER),
    ]
    make_board(
        [(open_rgb(RENDERS_DIR / f"state8_P_{k}_t35_720p.png"), lbl, b) for k, lbl, b in s_labels],
        cols=4, tile_w=355, tile_h=200,
        title="06 H2 COMPARE — UNIFIED 8-STATE STRESS MATRIX ON P (t=3.5s, 1280x720)",
        subtitle="Baseline restored before every single/cross switch. Both Camera A & Camera B fixed surfaces & shadows relight live in 3D world space.",
        out_path=RENDERS_DIR / "board_05_8state_matrix_P.png",
    )

    # Board 6: 6.5-9.1s Shuttle Docking (Fade ON/OFF) & 720p/1080p Cowl Part Masks
    v720A = qa["cowl_visibility_and_occlusion"]["720p"]["camera_A"]
    v720B = qa["cowl_visibility_and_occlusion"]["720p"]["camera_B"]
    wt = str(v720A["worst_occluded_t_sec"]).replace(".", "_")
    make_board(
        [
            (open_rgb(RENDERS_DIR / "dock_bore_fadeON_t7_5.png"), "1. Bore Docking t=7.5s (normal approach)", GREEN),
            (open_rgb(RENDERS_DIR / "dock_bore_fadeOFF_t8_8.png"), "2. Bore Docking t=8.8s (Fade OFF forced opaque)", GREEN),
            (open_rgb(RENDERS_DIR / "dock_bore_fadeOFF_t9_1.png"), "3. Bore Deepest t=9.1s (Fade OFF, 0 clip @ z=118m)", GREEN),
            (open_rgb(MASKS_DIR / "mask_camera_A_t0_720p.png"), f"4. Cam A Mask t=0 (720p: {v720A['unoccluded_px']}px, {v720A['unoccluded_pct_frame']}%)", BLUE),
            (open_rgb(MASKS_DIR / f"mask_camera_A_worst_t{wt}_720p.png"), f"5. Cam A Worst Mask t={v720A['worst_occluded_t_sec']}s ({v720A['max_occlusion_pct']}% occ)", AMBER),
            (open_rgb(MASKS_DIR / "mask_camera_B_t0_720p.png"), f"6. Cam B Mask t=0 (720p: {v720B['unoccluded_px']}px, {v720B['unoccluded_pct_frame']}%)", BLUE),
        ],
        cols=3, tile_w=460, tile_h=259,
        title="06 H2 COMPARE — 6.5–9.1s SHUTTLE DOCKING (FADE OFF CLEARANCE) & COWL VISIBILITY MASKS",
        subtitle="Top: Shuttle cleanly clears 14.53m core liner & 16.20m cowl down to z=118m (no fade hiding clipping). Bottom: Exact depth-tested cowl masks.",
        out_path=RENDERS_DIR / "board_06_shuttle_docking_and_masks.png",
    )

    # Board 7: Worst Frame + Live H1 Defect vs H2 Fix + 3 Injected Failure Counterexamples
    h1_b = qa["h1_live_checks"]["camB_plates_only_relight_t35_720p"]
    h2_b = qa["layer_isolation"]["fixedOnly_camB_relight_t35_720p"]
    ces = qa["failure_counterexamples"]
    make_board(
        [
            (open_rgb(RENDERS_DIR / "h1_defect_camB_plates_relight.png"), f"H1 DEFECT: Cam B plates relight = {h1_b['px_gt5']} px (frozen!)", RED),
            (open_rgb(RENDERS_DIR / "layer_fixed_camB_rel_t35.png"), f"H2 FIX: Cam B fixedOnly relight = {h2_b['px_gt12']} px (+{h2_b['pos_luma_gt12']}/-{h2_b['neg_luma_gt12']})", GREEN),
            (open_rgb(RENDERS_DIR / "ce_01_camB_wrong_light.png"), f"CE 1 CAUGHT: bugCamBWrongLight = {ces['ce1_bugCamBWrongLight']['fixedOnly_relight_diff']['px_gt5']} px", RED),
            (open_rgb(RENDERS_DIR / "ce_02_cowl_double_translate.png"), "CE 2 CAUGHT: bugCowlDoubleTranslate (+126m detached!)", RED),
            (open_rgb(RENDERS_DIR / "ce_03_ochre_static_freeze.png"), f"CE 3 CAUGHT: bugOchreStaticFreeze (t0->t3.5 = {ces['ce3_bugOchreStaticFreeze']['ringOnly_t0_vs_t35_diff']['px_gt5']} px)", RED),
            (open_rgb(RENDERS_DIR / "worst_occluded_P_camA_720p.png"), f"Worst Occluded Frame: P Cam A t={v720A['worst_occluded_t_sec']}s ({v720A['max_occlusion_pct']}% occ)", AMBER),
        ],
        cols=3, tile_w=460, tile_h=259,
        title="06 H2 COMPARE — H1 DEFECT PROOF, H2 CAM B FIX, 3 INJECTED COUNTEREXAMPLES & WORST FRAME",
        subtitle="Verifies automated QA catches H1 Cam B 0-px freeze, wrong Cam B light, double-translated cowl, and frozen ochre maintenance sector.",
        out_path=RENDERS_DIR / "board_07_worst_and_counterexamples.png",
    )


def generate_review_html(out_path: Path, media_prefix: str, qa: dict):
    """Build self-contained zero-external-dep interactive HTML review page using pure relative paths."""
    v720 = qa["cowl_visibility_and_occlusion"]["720p"]["camera_A"]
    v1080 = qa["cowl_visibility_and_occlusion"]["1080p"]["camera_A"]
    vs_p = qa["candidate_comparisons"]["vs_P_diffs"]
    h1_a = qa["h1_live_checks"]["camA_plates_only_relight_t35_720p"]["px_gt5"]
    h1_b = qa["h1_live_checks"]["camB_plates_only_relight_t35_720p"]["px_gt5"]
    h2_b = qa["layer_isolation"]["fixedOnly_camB_relight_t35_720p"]

    def m(sub):
        return f"{media_prefix}/{sub}"

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<title>《星火》06 H2 实装比较 — 同帧审片页</title>
<style>
  :root {{ --bg:#0b0f17; --card:#131a28; --border:#27354f; --text:#e6ecf5; --muted:#95a8c4; --gold:#e7ad4f; --ok:#38b578; --warn:#e09a3c; --bad:#dc4c4c; }}
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  body {{ background:var(--bg); color:var(--text); font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans SC",sans-serif; line-height:1.5; padding:20px; }}
  header {{ max-width:1440px; margin:0 auto 18px; padding:16px 20px; background:var(--card); border:1px solid var(--border); border-radius:10px; }}
  h1 {{ font-size:20px; color:var(--gold); margin-bottom:6px; }}
  .sub {{ color:var(--muted); font-size:13px; }}
  .tabs {{ max-width:1440px; margin:0 auto 16px; display:flex; flex-wrap:wrap; gap:8px; }}
  .tab {{ padding:8px 14px; background:var(--card); border:1px solid var(--border); border-radius:7px; color:var(--text); cursor:pointer; font-size:13px; }}
  .tab.active {{ background:#22314d; border-color:var(--gold); color:var(--gold); font-weight:600; }}
  section.panel {{ display:none; max-width:1440px; margin:0 auto; background:var(--card); border:1px solid var(--border); border-radius:10px; padding:18px; }}
  section.panel.active {{ display:block; }}
  h2 {{ font-size:16px; color:var(--gold); margin-bottom:10px; }}
  .controls {{ display:flex; flex-wrap:wrap; gap:12px; align-items:center; margin-bottom:12px; padding:10px; background:#0e1420; border-radius:8px; border:1px solid var(--border); }}
  .controls label {{ font-size:12px; color:var(--muted); display:flex; align-items:center; gap:6px; }}
  select, input[type="range"] {{ background:#182336; color:var(--text); border:1px solid var(--border); border-radius:5px; padding:4px 8px; }}
  .wipe-wrap {{ position:relative; width:100%; max-width:1280px; margin:0 auto 16px; aspect-ratio:16/9; overflow:hidden; border-radius:8px; border:1px solid var(--border); background:#000; }}
  .wipe-wrap img {{ position:absolute; inset:0; width:100%; height:100%; object-fit:contain; }}
  #wipeTop {{ clip-path:inset(0 50% 0 0); }}
  #wipeLine {{ position:absolute; top:0; bottom:0; left:50%; width:2px; background:var(--gold); pointer-events:none; }}
  .wipe-tag {{ position:absolute; top:10px; padding:4px 10px; border-radius:5px; background:rgba(10,14,22,0.85); border:1px solid var(--border); font-size:12px; font-weight:600; }}
  .wipe-tag.left {{ left:10px; color:var(--ok); }}
  .wipe-tag.right {{ right:10px; color:var(--gold); }}
  .grid2 {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(460px, 1fr)); gap:14px; }}
  .grid3 {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(360px, 1fr)); gap:14px; }}
  figure {{ background:#0e1420; border:1px solid var(--border); border-radius:8px; overflow:hidden; }}
  figure img, figure video {{ display:block; width:100%; height:auto; }}
  figcaption {{ padding:8px 10px; font-size:12px; color:var(--muted); }}
  table {{ width:100%; border-collapse:collapse; margin-top:12px; font-size:12px; }}
  th, td {{ padding:8px 10px; border:1px solid var(--border); text-align:left; }}
  th {{ background:#182336; color:var(--gold); }}
  .pill {{ display:inline-block; padding:2px 7px; border-radius:4px; font-weight:600; font-size:11px; }}
  .ok {{ background:rgba(56,181,120,0.2); color:var(--ok); }}
  .warn {{ background:rgba(224,154,60,0.2); color:var(--warn); }}
  .bad {{ background:rgba(220,76,76,0.2); color:var(--bad); }}
</style>
</head>
<body>
<header>
  <h1>《星火》06 H2 实装比较与实时路线裁决 — 统一同帧审片页</h1>
  <p class="sub">所有候选均挂载于同一 03 <code>station_v1</code> 实装环站（<code>T(0,0,+126 m)</code>，锁定机位、太阳、环转、飞船、曝光与 F1+F3 着色）。注：<code>R_transfer</code> 与 <code>G_cleaned</code> 仅限内部对照渲染图展示，不公开分发原始外部模型或贴图。</p>
</header>

<nav class="tabs">
  <button class="tab active" data-tab="t-wipe">1. 交互卷帘同帧对比 (H1/概念/P/R/G)</button>
  <button class="tab" data-tab="t-videos">2. 同尺寸无标记 10s 视频对照</button>
  <button class="tab" data-tab="t-boards">3. 候选、白模与 F1/F3 展板</button>
  <button class="tab" data-tab="t-masks">4. PBR 探针、掩码与飞船入舱</button>
  <button class="tab" data-tab="t-stress">5. 八态压测、最差帧与反例</button>
</nav>

<section id="t-wipe" class="panel active">
  <h2>交互卷帘对比（锁定同画面坐标，先看原图再切特写）</h2>
  <div class="controls">
    <label>视角:
      <select id="selView">
        <option value="camA_1080">主镜头 1080p Camera A (t=0s, sun_default)</option>
        <option value="camA_rel_1080">主镜头 1080p Camera A (t=0s, sun_relight)</option>
        <option value="cowl_hero_rel">外甲 3/4 特写 (cowl_hero, sun_relight)</option>
        <option value="cowl_hero_def">外甲 3/4 特写 (cowl_hero, sun_default)</option>
        <option value="cowl_clay">纯外形白模对照 (P vs G_cleaned, cowl_hero)</option>
        <option value="cowl_rear">侧后视 z=126 接缝 (cowl_side_rear)</option>
      </select>
    </label>
    <label>左侧画面: <select id="selLeft"></select></label>
    <label>右侧画面: <select id="selRight"></select></label>
    <label>卷帘位置: <input id="rngWipe" type="range" min="0" max="100" value="50" /></label>
  </div>
  <div class="wipe-wrap">
    <img id="wipeBot" alt="right" />
    <img id="wipeTop" alt="left" />
    <div id="wipeLine"></div>
    <span class="wipe-tag left" id="tagLeft">Left</span>
    <span class="wipe-tag right" id="tagRight">Right</span>
  </div>
  <table>
    <thead><tr><th>对比维度</th><th>720p Camera A 可见面积 / ROI MAD</th><th>1080p Camera A 可见面积 / ROI MAD</th><th>特写 cowl_hero ROI MAD</th><th>说明</th></tr></thead>
    <tbody>
      <tr><td><b>P 可见面积（基准）</b></td><td>{v720['unoccluded_px']} px ({v720['unoccluded_pct_frame']}%, 框 {v720['bbox_size_px'][0]}×{v720['bbox_size_px'][1]})</td><td>{v1080['unoccluded_px']} px ({v1080['unoccluded_pct_frame']}%, 框 {v1080['bbox_size_px'][0]}×{v1080['bbox_size_px'][1]})</td><td>特写全可见</td><td>最大遮挡 {v720['max_occlusion_pct']}% (@ t={v720['worst_occluded_t_sec']}s)，最长连续可辨 {v720['longest_continuous_recognizable_sec']} s</td></tr>
      <tr><td><b>R_manual vs P</b></td><td>ROI MAD = {vs_p.get('R_manual',{}).get('camA_def_t0',{}).get('cowl_roi',{}).get('mad_rgb_255','-')}</td><td>ROI MAD = {vs_p.get('R_manual',{}).get('camA_def_t0_1080p',{}).get('cowl_roi',{}).get('mad_rgb_255','-')}</td><td>ROI MAD = {vs_p.get('R_manual',{}).get('cowl_hero_rel',{}).get('cowl_roi',{}).get('mad_rgb_255','-')}</td><td><span class="pill ok">洁净许可 · 同网格换图</span></td></tr>
      <tr><td><b>R_transfer* vs P</b></td><td>ROI MAD = {vs_p.get('R_transfer',{}).get('camA_def_t0',{}).get('cowl_roi',{}).get('mad_rgb_255','-')}</td><td>ROI MAD = {vs_p.get('R_transfer',{}).get('camA_def_t0_1080p',{}).get('cowl_roi',{}).get('mad_rgb_255','-')}</td><td>ROI MAD = {vs_p.get('R_transfer',{}).get('cowl_hero_rel',{}).get('cowl_roi',{}).get('mad_rgb_255','-')}</td><td><span class="pill warn">内部对照 · 混元表面转贴</span></td></tr>
      <tr><td><b>G_cleaned* vs P</b></td><td>ROI MAD = {vs_p.get('G_cleaned',{}).get('camA_def_t0',{}).get('cowl_roi',{}).get('mad_rgb_255','-')}</td><td>ROI MAD = {vs_p.get('G_cleaned',{}).get('camA_def_t0_1080p',{}).get('cowl_roi',{}).get('mad_rgb_255','-')}</td><td>ROI MAD = {vs_p.get('G_cleaned',{}).get('cowl_hero_rel',{}).get('cowl_roi',{}).get('mad_rgb_255','-')}</td><td><span class="pill warn">内部对照 · 8,448 面重建壳</span></td></tr>
    </tbody>
  </table>
</section>

<section id="t-videos" class="panel">
  <h2>同尺寸无标记 10 秒 30 fps 同步回放（1280 × 720，无 HUD / 水印）</h2>
  <div class="controls">
    <button class="tab" id="btnSyncPlay">同步播放 / 暂停</button>
    <button class="tab" id="btnSyncReset">同步归零 t=0</button>
    <span class="sub">先在正常窗口原速观看，判断环体旋转、飞船入舱、换件辨识度与厚涂稳定性。</span>
  </div>
  <div class="grid3">
    <figure><video class="syncvid" src="{m('videos/h1_10s_720p_clean.mp4')}" controls loop muted playsinline></video><figcaption><b>H1 原始基线</b>（2D 固定定片 + 局部 3D + Kuwahara，1280×720 30fps）</figcaption></figure>
    <figure><video class="syncvid" src="{m('videos/P_10s_720p_clean.mp4')}" controls loop muted playsinline></video><figcaption><b>H2 实装 P（03 参数化外甲）</b>（真实 3D PBR + 动态阴影 + F1+F3，1280×720 30fps）</figcaption></figure>
    <figure><video class="syncvid" src="{m('videos/R_manual_10s_720p_clean.mp4')}" controls loop muted playsinline></video><figcaption><b>H2 实装 R_manual（保形换材质）</b>（P 原网格 + 程序化厚涂 PBR，1280×720 30fps）</figcaption></figure>
  </div>
</section>

<section id="t-boards" class="panel">
  <h2>主镜头对照、F1/F1+F3 消融与 P/R/G 候选展板</h2>
  <div class="grid2">
    <figure><img src="{m('renders/board_01_h1_concept_P.png')}" /><figcaption>图 1：概念参考 vs H1 实时基线 vs H2 实装 P（主景与同位置裁切）</figcaption></figure>
    <figure><img src="{m('renders/board_02_f1_vs_f3_ablation.png')}" /><figcaption>图 2：P 上中性 PBR vs F1 vs F1+F3（迁移自 feb35f8，保留 03→07 默认配置）</figcaption></figure>
  </div>
  <figure style="margin-top:14px;"><img src="{m('renders/board_04_prg_clay_and_materials.png')}" /><figcaption>图 3：P / R_manual / R_transfer* / G_cleaned* 1080p 主镜头 4× 裁切、特写、白模外形分离与 z=126 后部接缝</figcaption></figure>
</section>

<section id="t-masks" class="panel">
  <h2>真实 PBR 读写探针、替换证明、部件掩码与 6.5–9.1 s 飞船入舱</h2>
  <figure style="margin-bottom:14px;"><img src="{m('renders/board_03_pbr_probes_and_replace.png')}" /><figcaption>图 4：P 棋盘格、M/R 对调、法线开关、H1 旧读法、纯红替换与屏蔽外甲露出 15.95 m 固定内衬</figcaption></figure>
  <figure><img src="{m('renders/board_06_shuttle_docking_and_masks.png')}" /><figcaption>图 5：6.5–9.1 s 飞船入舱（关闭淡出确认无穿模）与 720p Camera A/B 深度遮挡掩码</figcaption></figure>
</section>

<section id="t-stress" class="panel">
  <h2>统一八态压测、H1 缺陷对比、注入故障反例与最差帧</h2>
  <p class="sub" style="margin-bottom:10px;">H1 720p t=3.5s <code>plates_only</code> 换光实测：Camera A 改变 <b>{h1_a} px</b>，Camera B 为 <b>{h1_b} px</b>（原缺陷复现）；H2 实装 <code>fixedOnly</code> Camera B 换光改变 <b>{h2_b['px_gt12']} px</b>（+{h2_b['pos_luma_gt12']} / -{h2_b['neg_luma_gt12']} 双向翻转）。</p>
  <figure style="margin-bottom:14px;"><img src="{m('renders/board_05_8state_matrix_P.png')}" /><figcaption>图 6：P 完整八态矩阵（A/B × 双太阳 × 有无 cargo_pod_01，每次先复原基准再切换）</figcaption></figure>
  <figure><img src="{m('renders/board_07_worst_and_counterexamples.png')}" /><figcaption>图 7：H1 Camera B 0 像素缺陷 vs H2 修复 + 3 项注入反例（B 错光 / 双重平移 / 检修带冻结）+ 最差遮挡帧</figcaption></figure>
</section>

<script>
  document.querySelectorAll('.tab[data-tab]').forEach(btn => {{
    btn.addEventListener('click', () => {{
      document.querySelectorAll('.tab[data-tab]').forEach(b => b.classList.remove('active'));
      document.querySelectorAll('section.panel').forEach(p => p.classList.remove('active'));
      btn.classList.add('active');
      document.getElementById(btn.dataset.tab).classList.add('active');
    }});
  }});

  const SETS = {{
    camA_1080: [
      ['H1 基线 (1080p)', '{m("renders/h1_camA_default_t0_1080p.png")}'],
      ['概念原画参考', '{m("renders/ref_concept_art_hero.png")}'],
      ['H2 P (03 原件)', '{m("renders/cand_P_camA_def_t0_1080p.png")}'],
      ['H2 R_manual', '{m("renders/cand_R_manual_camA_def_t0_1080p.png")}'],
      ['H2 R_transfer*', '{m("renders/cand_R_transfer_camA_def_t0_1080p.png")}'],
      ['H2 G_cleaned*', '{m("renders/cand_G_cleaned_camA_def_t0_1080p.png")}'],
    ],
    camA_rel_1080: [
      ['H2 P (Relight)', '{m("renders/cand_P_camA_rel_t0_1080p.png")}'],
      ['H2 R_manual (Relight)', '{m("renders/cand_R_manual_camA_rel_t0_1080p.png")}'],
      ['H2 R_transfer* (Relight)', '{m("renders/cand_R_transfer_camA_rel_t0_1080p.png")}'],
      ['H2 G_cleaned* (Relight)', '{m("renders/cand_G_cleaned_camA_rel_t0_1080p.png")}'],
    ],
    cowl_hero_rel: [
      ['P 特写 (sun_relight)', '{m("renders/cand_P_cowl_hero_rel_720p.png")}'],
      ['R_manual 特写', '{m("renders/cand_R_manual_cowl_hero_rel_720p.png")}'],
      ['R_transfer* 特写', '{m("renders/cand_R_transfer_cowl_hero_rel_720p.png")}'],
      ['G_cleaned* 特写', '{m("renders/cand_G_cleaned_cowl_hero_rel_720p.png")}'],
    ],
    cowl_hero_def: [
      ['P 特写 (sun_default)', '{m("renders/cand_P_cowl_hero_def_720p.png")}'],
      ['R_manual 特写', '{m("renders/cand_R_manual_cowl_hero_def_720p.png")}'],
      ['R_transfer* 特写', '{m("renders/cand_R_transfer_cowl_hero_def_720p.png")}'],
      ['G_cleaned* 特写', '{m("renders/cand_G_cleaned_cowl_hero_def_720p.png")}'],
    ],
    cowl_clay: [
      ['P 中性白模 (592t)', '{m("renders/clay_P_cowl_hero.png")}'],
      ['G_cleaned* 中性白模 (8,448t)', '{m("renders/clay_G_cleaned_cowl_hero.png")}'],
    ],
    cowl_rear: [
      ['P 侧后视 z=126', '{m("renders/cand_P_cowl_rear_rel_720p.png")}'],
      ['R_manual 侧后视', '{m("renders/cand_R_manual_cowl_rear_rel_720p.png")}'],
      ['G_cleaned* 侧后视', '{m("renders/cand_G_cleaned_cowl_rear_rel_720p.png")}'],
    ],
  }};

  const selView = document.getElementById('selView');
  const selLeft = document.getElementById('selLeft');
  const selRight = document.getElementById('selRight');
  const rngWipe = document.getElementById('rngWipe');
  const imgTop = document.getElementById('wipeTop');
  const imgBot = document.getElementById('wipeBot');
  const wipeLine = document.getElementById('wipeLine');
  const tagLeft = document.getElementById('tagLeft');
  const tagRight = document.getElementById('tagRight');

  function populateSides() {{
    const opts = SETS[selView.value];
    selLeft.innerHTML = opts.map((o, i) => `<option value="${{i}}">${{o[0]}}</option>`).join('');
    selRight.innerHTML = opts.map((o, i) => `<option value="${{i}}">${{o[0]}}</option>`).join('');
    selLeft.value = '0';
    selRight.value = String(Math.min(2, opts.length - 1));
    updateWipe();
  }}
  function updateWipe() {{
    const opts = SETS[selView.value];
    const L = opts[parseInt(selLeft.value, 10)] || opts[0];
    const R = opts[parseInt(selRight.value, 10)] || opts[0];
    imgTop.src = L[1];
    imgBot.src = R[1];
    tagLeft.textContent = L[0];
    tagRight.textContent = R[0];
    const pct = parseFloat(rngWipe.value);
    imgTop.style.clipPath = `inset(0 ${{100 - pct}}% 0 0)`;
    wipeLine.style.left = pct + '%';
  }}
  selView.addEventListener('change', populateSides);
  selLeft.addEventListener('change', updateWipe);
  selRight.addEventListener('change', updateWipe);
  rngWipe.addEventListener('input', updateWipe);
  populateSides();

  const vids = Array.from(document.querySelectorAll('.syncvid'));
  document.getElementById('btnSyncPlay').addEventListener('click', () => {{
    const anyPaused = vids.some(v => v.paused);
    vids.forEach(v => anyPaused ? v.play().catch(()=>{{}}) : v.pause());
  }});
  document.getElementById('btnSyncReset').addEventListener('click', () => {{
    vids.forEach(v => {{ v.pause(); v.currentTime = 0; }});
  }});
</script>
</body>
</html>
"""
    out_path.write_text(html, encoding="utf-8")
    print(f"Wrote {out_path}")


def main():
    qa = json.loads(QA_PATH.read_text(encoding="utf-8"))
    build_boards(qa)
    generate_review_html(COMPARE_ROOT / "web" / "review_page.html", "../deliverables", qa)


if __name__ == "__main__":
    main()
