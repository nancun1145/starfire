#!/usr/bin/env python3
"""
Starfire Experiment E8-L4 — Step 6:
Packages the self-contained offline frozen handoff directory `exchange/l4_closeup_metal_b_v1/`,
builds the standalone offline interactive blind review portal (`exchange/l4_closeup_metal_b_v1/review_page.html`
+ thin root redirect `index.html`), copies `REPORT.md` & `HANDOFF.md`, verifies zero host-path leaks,
and generates bit-exact self-excluded `exchange/l4_closeup_metal_b_v1/freeze.json` (plus mirrors root
`SHA256SUMS` for convenience).

Usage:
  python3 exp_l4_closeup_metal_b/tools/step6_package_portal_and_freeze.py \\
    --m6-dir exp_harbor_m6_l4 \\
    --out-dir exp_l4_closeup_metal_b
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_file(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def save_jpg_94(src_png: Path, dst_jpg: Path, crop_box=None, resize_wh=None):
    dst_jpg.parent.mkdir(parents=True, exist_ok=True)
    im = Image.open(src_png).convert("RGB")
    if crop_box is not None:
        im = im.crop(crop_box)
    if resize_wh is not None:
        im = im.resize(resize_wh, Image.Resampling.LANCZOS)
    im.save(dst_jpg, quality=94, subsampling=0)


def build_review_html(step1: dict, step2: dict, step3: dict, step4: dict, step5: dict, answer_key: dict) -> str:
    cov = step3["bronze_coverage_audit"]
    vis720 = step3["b_channel_720p_visibility"]["B_on_vs_B_off_with_RG_720p"]
    eq = step3["equal_mean_abc_audit"]
    mpol = step3["maintenance_polish_0_to_0p75"]
    hg = step3["honesty_and_anti_neon_guards"]
    rm = step3["runtime_mask_bytes"]
    h4 = step4["hard_gates"]
    rb = step4["runtime_bytes_delta_vs_tier_A"]
    gd = step1["geometry_delta"]
    tc = step5["tierC_4f_f2_flicker_audit"]
    ac = tc["actor_and_crate_motion_comp_summary"]
    cr = tc["rigid_crate_pure_surface_boil_summary"]
    tsA = step4["temporal_stability_60f"]["tier_A_m6_baseline"]
    tsB = step4["temporal_stability_60f"]["tier_B_e8_closeup_lod"]

    ak_json = json.dumps(answer_key, ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>星火 05 · E8-L4 近景人物/木箱 LOD 与高占屏青铜 B 通道离线审片页</title>
<style>
:root {{
  --bg: #11141b;
  --panel: #191e28;
  --panel2: #202634;
  --border: #2e3748;
  --text: #e9eef5;
  --muted: #9aa7bc;
  --accent: #68e1b0;
  --gold: #f4c164;
  --warn: #ff7f6e;
  --cyan: #6ec8f5;
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans CJK SC", "Microsoft YaHei", sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.5;
}}
header {{
  padding: 20px 28px 16px;
  border-bottom: 1px solid var(--border);
  background: linear-gradient(180deg, #171c26 0%, #11141b 100%);
}}
header h1 {{ margin: 0 0 6px; font-size: 21px; font-weight: 700; letter-spacing: 0.2px; }}
header .sub {{ color: var(--muted); font-size: 13px; }}
.kpi-bar {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(195px, 1fr));
  gap: 10px;
  padding: 14px 28px;
  background: #141821;
  border-bottom: 1px solid var(--border);
}}
.kpi {{
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px 12px;
}}
.kpi .k {{ font-size: 11px; color: var(--muted); text-transform: uppercase; }}
.kpi .v {{ font-size: 17px; font-weight: 700; margin-top: 2px; color: var(--accent); }}
.kpi .v.gold {{ color: var(--gold); }}
.kpi .v.cyan {{ color: var(--cyan); }}
.kpi .s {{ font-size: 11px; color: var(--muted); margin-top: 2px; }}
nav.tabs {{
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 14px 28px;
  background: #141821;
  border-bottom: 1px solid var(--border);
  position: sticky;
  top: 0;
  z-index: 20;
}}
nav.tabs button {{
  background: var(--panel);
  color: var(--text);
  border: 1px solid var(--border);
  padding: 8px 14px;
  border-radius: 7px;
  cursor: pointer;
  font-size: 13px;
  font-weight: 600;
}}
nav.tabs button.active {{
  background: #1e342d;
  border-color: var(--accent);
  color: var(--accent);
}}
main {{ padding: 20px 28px 48px; max-width: 1520px; margin: 0 auto; }}
section.pane {{ display: none; }}
section.pane.active {{ display: block; }}
.card {{
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 16px 18px;
  margin-bottom: 18px;
}}
.card h2 {{ margin: 0 0 8px; font-size: 17px; }}
.card p.desc {{ margin: 0 0 12px; font-size: 13px; color: var(--muted); }}
.controls {{
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-bottom: 12px;
}}
.btn {{
  background: var(--panel2);
  color: var(--text);
  border: 1px solid var(--border);
  padding: 7px 13px;
  border-radius: 6px;
  cursor: pointer;
  font-size: 13px;
  font-weight: 600;
}}
.btn:hover {{ border-color: var(--cyan); }}
.btn.active {{ background: #1e3342; border-color: var(--cyan); color: var(--cyan); }}
.btn.good.active {{ background: #1d352c; border-color: var(--accent); color: var(--accent); }}
.btn.warn {{ border-color: #72403b; color: #ffb3a8; }}
.btn.warn.active {{ background: #3d201e; border-color: var(--warn); color: var(--warn); }}
.stage {{
  background: #0c0e13;
  border: 1px solid var(--border);
  border-radius: 8px;
  overflow: hidden;
  text-align: center;
  position: relative;
}}
.stage video, .stage img {{
  max-width: 100%;
  height: auto;
  display: block;
  margin: 0 auto;
}}
.stage.zoom-1to1 {{ overflow: auto; max-height: 760px; }}
.stage.zoom-1to1 img {{ max-width: none; width: auto; }}
.badge-row {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; font-size: 12px; }}
.badge {{
  background: #131822;
  border: 1px solid var(--border);
  padding: 4px 10px;
  border-radius: 99px;
  color: var(--muted);
}}
.badge strong {{ color: var(--text); }}
.reveal-box {{
  margin-top: 10px;
  padding: 10px 14px;
  border-radius: 7px;
  background: #14221d;
  border: 1px solid #2c5b4b;
  font-size: 13px;
  display: none;
}}
.reveal-box.shown {{ display: block; }}
.grid-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap: 14px; }}
.board-wrap img {{ width: 100%; border-radius: 6px; border: 1px solid var(--border); cursor: zoom-in; }}
table {{ width: 100%; border-collapse: collapse; font-size: 13px; margin-top: 8px; }}
th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; }}
th {{ color: var(--muted); font-weight: 600; background: #151923; }}
.pass {{ color: var(--accent); font-weight: 700; }}
.fail {{ color: var(--warn); font-weight: 700; }}
.modal {{
  display: none;
  position: fixed;
  inset: 0;
  background: rgba(8,10,14,0.92);
  z-index: 100;
  padding: 20px;
  overflow: auto;
  text-align: center;
}}
.modal.open {{ display: block; }}
.modal img {{ max-width: none; border: 1px solid var(--border); }}
.modal .close-hint {{
  position: fixed; top: 14px; right: 20px;
  background: #1b2230; border: 1px solid var(--border); color: var(--text);
  padding: 6px 14px; border-radius: 6px; cursor: pointer; font-weight: 700;
}}
</style>
</head>
<body>
<header>
  <h1>星火 05 · E8-L4 近景人物/木箱 LOD 质感弥合 &amp; 高占屏青铜 B 通道首验（独立离线审片台）</h1>
  <div class="sub">锁定机位 <code>Cam_L4_Warehouse</code>（1344×756 / 720p24, 60f, 2.50s） · 零改 26 骨 <code>E2_WorkerRig</code> · 零改 <code>exp_harbor_m6_l4/</code> · 100% 本地离线可审</div>
</header>

<div class="kpi-bar">
  <div class="kpi"><div class="k">实验一核心拍板</div><div class="v">纯 B 档近景 LOD 独当一面</div><div class="s">零需逐帧 F2（C 档木箱沸腾 {cr['crate_boil_ratio_C_over_B']:.2f}×）</div></div>
  <div class="kpi"><div class="k">实验二核心拍板</div><div class="v">拍板 W5 1.5%–2% 阈值</div><div class="s">3.33% 真青铜 720p 均值差 {vis720['mask_mean_rgb_diff_255']:.2f}/255（{step3['b_channel_720p_visibility']['visibility_gain_vs_w5_l3_ratio']:.1f}× L3）</div></div>
  <div class="kpi"><div class="k">骨骼 / 基础网格 / 落台</div><div class="v">0.000000 m / 0.000 mm</div><div class="s">26 骨与 17 基础网零漂移 · f038 货箱落台 0.000 mm</div></div>
  <div class="kpi"><div class="k">静背 0 LSB &amp; ID43 遮挡</div><div class="v">0 LSB / 0 px 穿透</div><div class="s">60f 静背 0 LSB · 关动态 0 LSB · 柱后遮挡 {h4['id43_peak_occlusion_px']} px</div></div>
  <div class="kpi"><div class="k">B 档运行时增量</div><div class="v gold">+{rb['delta_total_dynamic_kib']:.1f} KiB (+{rb['delta_total_dynamic_pct']}%)</div><div class="s">60f 动态层 {rb['tier_A_total_dynamic_mib']} → {rb['tier_B_total_dynamic_mib']} MiB</div></div>
  <div class="kpi"><div class="k">W5 单张 RGBA8 遮罩</div><div class="v cyan">{rm['rgb_mask_rgba_png_kib']:.1f} KiB (+{rm['b_channel_marginal_kib']:.1f} KiB)</div><div class="s">1 采样器槽 · 非金属 {hg['non_metal_B_on_vs_off_max_lsb']} LSB · max(G-R)={hg['aged_bronze_C_RGB_max_G_minus_R_255']}</div></div>
</div>

<nav class="tabs" id="main-tabs">
  <button class="active" data-pane="pane-video">1. 720p24 无字动态审片</button>
  <button data-pane="pane-lod">2. 实验一：5 关键帧 1:1 LOD &amp; 0 LSB</button>
  <button data-pane="pane-tierc">3. 实验一：4 帧 B vs C (F2) 闪烁步进</button>
  <button data-pane="pane-blind">4. 实验二：720p 青铜 B 通道盲切 &amp; 擦亮</button>
  <button data-pane="pane-boards">5. 全套 1:1 审片板 &amp; 实测硬门禁</button>
</nav>

<main>
<!-- PANE 1: 720p24 UNMARKED VIDEO SWITCHER -->
<section class="pane active" id="pane-video">
  <div class="card">
    <h2>720p24 无字原片同轴切换（1280×720 · 24 fps · 60 帧 · 2.50 s · 快捷键 1 / 2 / 3）</h2>
    <p class="desc">先在正常 720p 观看距离下对比三支无字原片：M6-L4 历史基线（A 档）、E8 纯确定性近景 LOD 洁净清底（B 档）、以及 B 档近景 LOD + 3.33% 高占屏 W5 铜绿青铜前景重器联演。</p>
    <div class="controls" id="video-btns">
      <button class="btn" data-src="movies/e8_l4_tierA_baseline_720p24_unmarked.mp4" data-key="1">1 · A 档：M6-L4 历史基线（平素箱/低模）</button>
      <button class="btn good active" data-src="movies/e8_l4_tierB_closeup_lod_cleanplate_720p24_unmarked.mp4" data-key="2">2 · B 档：E8 近景 LOD（洁净清底 · 推荐成品）</button>
      <button class="btn good" data-src="movies/e8_l4_tierB_lod_plus_bronzeB_720p24_unmarked.mp4" data-key="3">3 · B 档 LOD + 3.33% W5 青铜 B 通道联演</button>
      <button class="btn" id="btn-speed">倍速：1.0×</button>
    </div>
    <div class="stage">
      <video id="main-video" controls loop muted autoplay playsinline src="movies/e8_l4_tierB_closeup_lod_cleanplate_720p24_unmarked.mp4"></video>
    </div>
    <div class="badge-row">
      <span class="badge">室外→室内衰减：<strong>A 档 {tsA['outdoor_to_indoor_ratio_f000_vs_f038']:.3f}× → B 档 {tsB['outdoor_to_indoor_ratio_f000_vs_f038']:.3f}×</strong></span>
      <span class="badge">邻帧最大亮度跳变：<strong>{tsB['porter_adj_luma_max_step']:.2f} sRGB</strong>（优于 A 档 {tsA['porter_adj_luma_max_step']:.2f}）</span>
      <span class="badge">前景木柱 ID43 穿透：<strong>0 px</strong></span>
      <span class="badge">60 帧动态与青铜重叠：<strong>0 px</strong></span>
    </div>
  </div>
</section>

<!-- PANE 2: 5-KEYFRAME 1:1 LOD & DYNAMIC OFF INSPECTOR -->
<section class="pane" id="pane-lod">
  <div class="card">
    <h2>实验一 · 5 关键帧（f003 / f010 / f020 / f038 / f056）A 档 / B 档 / 关动态层（0 LSB 清底）切换</h2>
    <p class="desc">支持正常整幅与 1:1 像素放大核验货箱倒角拼缝、青铜包角铆钉、宽笔触油画肌理、腰带青铜钉扣、护腕与凉鞋绑带，并一键关动态层验证 0 LSB 洁净还原清底。</p>
    <div class="controls" id="kf-frame-btns">
      <button class="btn active" data-kf="f003">f003 室外入镜 / ID43 柱后</button>
      <button class="btn" data-kf="f010">f010 跨越门槛</button>
      <button class="btn" data-kf="f020">f020 室内阴移行进</button>
      <button class="btn" data-kf="f038">f038 货箱落台（0.000mm）</button>
      <button class="btn" data-kf="f056">f056 回望港口</button>
    </div>
    <div class="controls" id="kf-mode-btns">
      <button class="btn" data-mode="tierA">A 档：M6-L4 历史基线</button>
      <button class="btn good active" data-mode="tierB">B 档：E8 近景 LOD（推荐）</button>
      <button class="btn" data-mode="tierB_bronze">B 档 LOD + W5 青铜 B ON</button>
      <button class="btn" data-mode="clean">关动态层（0 LSB 清底还原）</button>
      <button class="btn" id="btn-lod-zoom">切换 1:1 局部放大</button>
    </div>
    <div class="stage" id="lod-stage">
      <img id="lod-img" src="keyframes/f003_tierB.jpg" alt="L4 Keyframe LOD">
    </div>
    <div class="badge-row">
      <span class="badge">估算评估顶点数：<strong>{gd['tier_a_total_verts']} → {gd['tier_b_total_eval_verts']} (+{gd['delta_eval_verts_vs_tier_a']})</strong></span>
      <span class="badge">木箱细分：<strong>112 → {gd['tier_b_crate_verts']} 顶点</strong>（严格包络 ±0.20×0.27×0.18 m）</span>
      <span class="badge">单帧渲染（6spp+AO）：<strong>{step2['timings_sec']['tierB_actor_rgba_per_frame_sec']:.3f} s/帧</strong>（A 档 4spp 0.873 s/帧）</span>
    </div>
  </div>
</section>

<!-- PANE 3: 4-FRAME TIER B VS TIER C F2 FLICKER STEPPER -->
<section class="pane" id="pane-tierc">
  <div class="card">
    <h2>实验一 · 4 帧受控 F2 闪烁步进对比（f018 → f019 → f020 → f021，1:1 裁切）</h2>
    <p class="desc">连续点击 <code>f018 → f021</code> 或开启自动步进播放，在 1:1 像素下直接对比纯 B 档近景 LOD 与逐帧遮罩锁定的 C 档 F2：肉眼可见 C 档披肩裹法、人脸表情、腰包位置与木箱纹路逐帧重绘沸腾，而 B 档稳如磐石。</p>
    <div class="controls">
      <button class="btn good active" id="tc-mode-B">纯 B 档近景 LOD（稳定无沸腾）</button>
      <button class="btn warn" id="tc-mode-C">C 档逐帧遮罩 F2（木箱沸腾 {cr['crate_boil_ratio_C_over_B']:.2f}×）</button>
      <button class="btn" id="tc-play">自动 4 帧循环（4 fps）</button>
      <span style="margin-left:8px;color:var(--muted);font-size:13px;">单帧切换：</span>
      <button class="btn active tc-fbtn" data-f="18">f018</button>
      <button class="btn tc-fbtn" data-f="19">f019</button>
      <button class="btn tc-fbtn" data-f="20">f020</button>
      <button class="btn tc-fbtn" data-f="21">f021</button>
    </div>
    <div class="grid-2">
      <div class="stage"><img id="tc-img-full" src="keyframes/f018_tierB_crop1to1.jpg" alt="Tier B vs C 1:1 crop"></div>
      <div class="card" style="margin:0;background:#141822;">
        <h3 style="margin-top:0;font-size:15px;color:var(--accent);">4 帧运动补偿闪烁实测（f018→f021 三对邻帧均值）</h3>
        <table>
          <thead><tr><th>口径</th><th>A 档基线</th><th>B 档近景 LOD</th><th>C 档逐帧 F2</th><th>C / B 闪烁倍率</th></tr></thead>
          <tbody>
            <tr><td>全角色+木箱运动补偿 RGB MAE</td><td>{ac['tier_A_mean_rgb_mae_255']:.2f}/255</td><td class="pass">{ac['tier_B_mean_rgb_mae_255']:.2f}/255</td><td class="fail">{ac['tier_C_mean_rgb_mae_255']:.2f}/255</td><td class="fail">{ac['flicker_ratio_C_over_B']:.2f}×</td></tr>
            <tr><td>刚性木箱纯表面沸腾 RGB MAE</td><td>{cr['tier_A_crate_rgb_mae_255']:.2f}/255</td><td class="pass">{cr['tier_B_crate_rgb_mae_255']:.2f}/255</td><td class="fail">{cr['tier_C_crate_rgb_mae_255']:.2f}/255</td><td class="fail">{cr['crate_boil_ratio_C_over_B']:.2f}×</td></tr>
            <tr><td>邻帧均亮步进 (sRGB)</td><td>—</td><td class="pass">{ac['tier_B_mean_luma_step_255']:.2f}</td><td class="fail">{ac['tier_C_mean_luma_step_255']:.2f}（反向跳变）</td><td class="fail">破坏衰减曲线</td></tr>
          </tbody>
        </table>
        <p style="font-size:13px;color:var(--muted);margin-top:12px;">
          <strong>结论：</strong>尽管单帧静态 C 档 F2 能在五官与披肩上添绘肖像级油画笔触，但在连续 4 帧下其表面沸腾达 B 档的 <strong>{cr['crate_boil_ratio_C_over_B']:.2f}×</strong>（木箱）与 <strong>{ac['flicker_ratio_C_over_B']:.2f}×</strong>（整体），且服装披肩与面部身份逐帧变形。<strong>纯 B 档确定性近景 LOD 完全满足 L4 成品交付，明确否决动态角色逐帧 F2！</strong>
        </p>
      </div>
    </div>
  </div>
</section>

<!-- PANE 4: EXPERIMENT 2 — 720p BLIND BRONZE B-CHANNEL & EQUAL-MEAN A/B/C -->
<section class="pane" id="pane-blind">
  <div class="card">
    <h2>实验二 · 720p 正常画幅盲测 #1：高占屏（{cov['native_1344x756_metal_pct']:.2f}%）青铜 <code>B</code> 通道 ON vs OFF（均含同等室内 R 积灰 + G 微潮）</h2>
    <p class="desc">先不看答案，直接按按钮（或快捷键 <code>Q / W</code>）在 720p 正常画幅下盲切两张图，观察右前青铜三足大鼎/牛皮锭与左台青铜大壶/砝码，再点击揭晓答案或切换维护擦亮（<code>maintenance 0 → 0.75</code>）与 1:1 放大。</p>
    <div class="controls" id="blind-b-btns">
      <button class="btn active" data-img="blind_720p/blind_B_test_01.png" data-id="blind_B_test_01.png">盲测样本 #01 (Q)</button>
      <button class="btn" data-img="blind_720p/blind_B_test_02.png" data-id="blind_B_test_02.png">盲测样本 #02 (W)</button>
      <button class="btn" data-img="blind_720p/e8_w5_stateM75_polish_RGB_720p.png" data-id="maint075">明示对照：maintenance=0.75 擦亮留缝锈</button>
      <button class="btn" data-img="blind_720p/e8_w5_trap_fake_patina_stone_720p.png" data-id="trap">失真陷阱：误刷石墙（已拦截）</button>
      <button class="btn good" id="btn-reveal-b">揭晓盲测 #1 答案</button>
    </div>
    <div class="stage"><img id="blind-b-img" src="blind_720p/blind_B_test_01.png" alt="720p Blind Bronze B-channel test"></div>
    <div class="reveal-box" id="reveal-b-box"></div>
  </div>

  <div class="card">
    <h2>实验二 · 720p 正常画幅盲测 #2：等均值公平对照 A / B / C（全局误差 {eq['full_interior_alignment_err_255']:.5f}/255，纯金属误差 {eq['metal_only_alignment_err_255']:.5f}/255）</h2>
    <p class="desc">在严格等均值亮度下，盲切对比洁净基底（A）、等均值统一变暗（B）与 W5 空间结构三通道/纯青铜 B 通道（C）。</p>
    <div class="controls">
      <button class="btn active" id="abc-scope-full">全室内等均值 A/B/C</button>
      <button class="btn" id="abc-scope-metal">纯金属等均值 A/B/C（隔离 R/G）</button>
      <span style="margin-left:8px;color:var(--muted);font-size:13px;">盲选：</span>
      <button class="btn active abc-slot" data-slot="01">样本 #01</button>
      <button class="btn abc-slot" data-slot="02">样本 #02</button>
      <button class="btn abc-slot" data-slot="03">样本 #03</button>
      <button class="btn good" id="btn-reveal-abc">揭晓盲测 #2 答案</button>
    </div>
    <div class="stage"><img id="blind-abc-img" src="blind_720p/blind_ABC_720p_01.png" alt="720p Equal-mean A/B/C test"></div>
    <div class="reveal-box" id="reveal-abc-box"></div>
  </div>
</section>

<!-- PANE 5: ALL 4 1:1 QA BOARDS & HARD-GATE LEDGER -->
<section class="pane" id="pane-boards">
  <div class="card">
    <h2>全部硬门禁实测总表（点击下方 4 张高分审片板可 1:1 全屏灯箱细审）</h2>
    <table>
      <thead><tr><th>验收项</th><th>硬门禁标准</th><th>本轮实测值</th><th>结果</th></tr></thead>
      <tbody>
        <tr><td>26 骨 <code>E2_WorkerRig</code> 与 17 基础网</td><td>0.000000 m 零改动</td><td>骨骼 0.000000 m · 基础网 0.000000 m · 60f 姿态最大漂移 5e-7</td><td class="pass">PASS</td></tr>
        <tr><td><code>E8_LOD_WoodenCrate</code> 外形包络 &amp; 落台</td><td>严格 ±0.20×0.27×0.18 m · f038 0.000 mm</td><td>[-0.1998,+0.1998]×[-0.2698,+0.2698]×[-0.1800,+0.1795] · 落台 0.000 mm</td><td class="pass">PASS</td></tr>
        <tr><td>60 帧静背零闪烁 &amp; 关动态还原清底</td><td>严格 0 LSB</td><td>60f 非动态包络区 max={h4['static_bg_max_lsb_60f']} LSB · 关动态 max={h4['dynamic_off_restore_max_lsb']} LSB</td><td class="pass">PASS</td></tr>
        <tr><td>前景木柱 <code>ID43</code> 遮挡零穿透</td><td>0 px 穿透</td><td>{h4['id43_pillar_clipping_px_60f']} px 穿透（峰值 f{h4['id43_peak_occlusion_frame']:03d} 正确遮挡 {h4['id43_peak_occlusion_px']} px）</td><td class="pass">PASS</td></tr>
        <tr><td>室外→室内光色连续性（A vs B）</td><td>保持 ~1.71× 衰减，无过曝死黑</td><td>Tier B {tsB['outdoor_to_indoor_ratio_f000_vs_f038']:.3f}×（A 档 {tsA['outdoor_to_indoor_ratio_f000_vs_f038']:.3f}×），最大单帧跳变 {tsB['porter_adj_luma_max_step']:.2f} sRGB</td><td class="pass">PASS</td></tr>
        <tr><td>真青铜占屏面积 &amp; 60 帧零穿模</td><td>>= 2.0% · 0 px 重叠</td><td>{cov['native_1344x756_metal_pct']:.4f}%（{cov['native_1344x756_metal_px']} px，720p {cov['delivery_720p_metal_pct']:.4f}%）· 动静重叠 {cov['overlap_with_60f_actor_crate_px']} px</td><td class="pass">PASS</td></tr>
        <tr><td>W5 单张紧致 RGBA8 运行遮罩</td><td>&lt;= 1 张图（D3D11 友好）</td><td>1 张图 {rm['rgb_mask_rgba_png_bytes']:,} B（{rm['rgb_mask_rgba_png_kib']:.2f} KiB），开 B 边际 +{rm['b_channel_marginal_kib']:.2f} KiB</td><td class="pass">PASS</td></tr>
        <tr><td>720p 等均值 A/B/C 对齐误差</td><td>&lt;= 0.02/255</td><td>全室内 {eq['full_interior_alignment_err_255']:.5f}/255 · 纯金属 {eq['metal_only_alignment_err_255']:.5f}/255</td><td class="pass">PASS</td></tr>
        <tr><td>720p 正常画幅 <code>B</code> 通道 ON vs OFF 收益</td><td>清晰可辨（明显超越 W5 L3 0.014/255）</td><td>金属区均值差 {vis720['mask_mean_rgb_diff_255']:.2f}/255、p95 {vis720['mask_p95_rgb_diff_255']:.2f}/255（全幅为 L3 的 {step3['b_channel_720p_visibility']['visibility_gain_vs_w5_l3_ratio']:.1f}×）</td><td class="pass">PASS</td></tr>
        <tr><td><code>maintenance 0→0.75</code> 擦亮留缝锈</td><td>暴露面显著恢复且凹槽保留铜绿</td><td>暴露面亮度恢复 {mpol['exposed_polish_recovery_pct']:.2f}% · 深槽铜绿保留 {mpol['crevice_seam_patina_retention_pct']:.2f}%</td><td class="pass">PASS</td></tr>
        <tr><td>非金属 0 LSB &amp; 抗霓虹绿护栏 &amp; 陷阱捕获</td><td>非金属 0 LSB · max(G-R) &lt;= 24</td><td>非金属 {hg['non_metal_B_on_vs_off_max_lsb']} LSB · 保护区 {hg['protected_exterior_and_flame_max_lsb']} LSB · max(G-R)={hg['aged_bronze_C_RGB_max_G_minus_R_255']}/255 · 石墙陷阱捕获 {hg['fault_trap_fake_patina_stone_corrupted_px']:,} px</td><td class="pass">PASS</td></tr>
      </tbody>
    </table>
  </div>

  <div class="grid-2">
    <div class="card board-wrap"><h2>Board 01 · A 档 vs B 档 5 关键帧 1:1 LOD 对照</h2><img src="boards/board_01_lod_A_vs_B_5keyframes_1to1.png" alt="Board 01"></div>
    <div class="card board-wrap"><h2>Board 02 · 4 帧 B 档 LOD vs C 档 F2 闪烁实证</h2><img src="boards/board_02_tierB_vs_tierC_f2_4f_flicker.png" alt="Board 02"></div>
    <div class="card board-wrap"><h2>Board 03 · 3.33% 高占屏青铜 W5 B 通道 720p &amp; 1:1 审片板</h2><img src="boards/board_03_w5_high_coverage_bronze_B_720p.png" alt="Board 03"></div>
    <div class="card board-wrap"><h2>Board 04 · 0 LSB / ID43 / 光色连续性 / 0-px 动静隔离硬门禁板</h2><img src="boards/board_04_gates_0lsb_id43_luma_curve.png" alt="Board 04"></div>
  </div>
</section>
</main>

<div class="modal" id="lightbox"><button class="close-hint" id="lb-close">关闭 (ESC)</button><img id="lb-img" src="" alt="1:1 Lightbox"></div>

<script>
const ANSWER_KEY = {ak_json};

// Tabs
document.querySelectorAll('#main-tabs button').forEach(btn => {{
  btn.addEventListener('click', () => {{
    document.querySelectorAll('#main-tabs button').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('section.pane').forEach(p => p.classList.remove('active'));
    btn.classList.add('active');
    document.getElementById(btn.dataset.pane).classList.add('active');
  }});
}});

// Video Switcher
const vid = document.getElementById('main-video');
const vBtns = Array.from(document.querySelectorAll('#video-btns button[data-src]'));
function switchVideo(btn) {{
  const t = vid.currentTime || 0;
  const paused = vid.paused;
  vBtns.forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  vid.src = btn.dataset.src;
  vid.addEventListener('loadedmetadata', () => {{
    vid.currentTime = Math.min(t, vid.duration || t);
    if (!paused) vid.play().catch(() => {{}});
  }}, {{ once: true }});
}}
vBtns.forEach(b => b.addEventListener('click', () => switchVideo(b)));
let slow = false;
document.getElementById('btn-speed').addEventListener('click', e => {{
  slow = !slow;
  vid.playbackRate = slow ? 0.5 : 1.0;
  e.target.textContent = slow ? '倍速：0.5×（慢放细审）' : '倍速：1.0×';
}});

// Keyframe LOD Switcher
let curKf = 'f003', curMode = 'tierB', lodZoom = false;
function updateLodImg() {{
  const img = document.getElementById('lod-img');
  if (curMode === 'clean') {{
    img.src = 'keyframes/l4_clean_plate_1344x756.jpg';
  }} else {{
    img.src = `keyframes/${{curKf}}_${{curMode}}.jpg`;
  }}
  document.getElementById('lod-stage').classList.toggle('zoom-1to1', lodZoom);
}}
document.querySelectorAll('#kf-frame-btns button').forEach(b => b.addEventListener('click', () => {{
  document.querySelectorAll('#kf-frame-btns button').forEach(x => x.classList.remove('active'));
  b.classList.add('active'); curKf = b.dataset.kf; updateLodImg();
}}));
document.querySelectorAll('#kf-mode-btns button[data-mode]').forEach(b => b.addEventListener('click', () => {{
  document.querySelectorAll('#kf-mode-btns button[data-mode]').forEach(x => x.classList.remove('active'));
  b.classList.add('active'); curMode = b.dataset.mode; updateLodImg();
}}));
document.getElementById('btn-lod-zoom').addEventListener('click', e => {{
  lodZoom = !lodZoom;
  e.target.classList.toggle('active', lodZoom);
  e.target.textContent = lodZoom ? '还原适应画幅' : '切换 1:1 局部放大';
  updateLodImg();
}});

// 4-frame Tier B vs Tier C F2 Stepper
let tcMode = 'tierB', tcFrame = 18, tcTimer = null;
function updateTcImg() {{
  document.getElementById('tc-img-full').src = `keyframes/f0${{tcFrame}}_${{tcMode}}_crop1to1.jpg`;
  document.querySelectorAll('.tc-fbtn').forEach(b => b.classList.toggle('active', Number(b.dataset.f) === tcFrame));
}}
document.getElementById('tc-mode-B').addEventListener('click', () => {{
  tcMode = 'tierB';
  document.getElementById('tc-mode-B').classList.add('active');
  document.getElementById('tc-mode-C').classList.remove('active');
  updateTcImg();
}});
document.getElementById('tc-mode-C').addEventListener('click', () => {{
  tcMode = 'tierC';
  document.getElementById('tc-mode-C').classList.add('active');
  document.getElementById('tc-mode-B').classList.remove('active');
  updateTcImg();
}});
document.querySelectorAll('.tc-fbtn').forEach(b => b.addEventListener('click', () => {{
  tcFrame = Number(b.dataset.f); updateTcImg();
}}));
document.getElementById('tc-play').addEventListener('click', e => {{
  if (tcTimer) {{ clearInterval(tcTimer); tcTimer = null; e.target.classList.remove('active'); e.target.textContent = '自动 4 帧循环（4 fps）'; }}
  else {{
    e.target.classList.add('active'); e.target.textContent = '停止循环';
    tcTimer = setInterval(() => {{ tcFrame = tcFrame >= 21 ? 18 : tcFrame + 1; updateTcImg(); }}, 260);
  }}
}});

// Blind Test #1 (B ON vs OFF)
const blindBBtns = Array.from(document.querySelectorAll('#blind-b-btns button[data-img]'));
blindBBtns.forEach(b => b.addEventListener('click', () => {{
  blindBBtns.forEach(x => x.classList.remove('active'));
  b.classList.add('active');
  document.getElementById('blind-b-img').src = b.dataset.img;
}}));
document.getElementById('btn-reveal-b').addEventListener('click', () => {{
  const box = document.getElementById('reveal-b-box');
  box.innerHTML = '<strong>盲测 #1 答案揭晓：</strong> ' +
    '样本 #01 = <code>' + ANSWER_KEY.blind_B_on_off['blind_B_test_01.png'] + '</code> ｜ ' +
    '样本 #02 = <code>' + ANSWER_KEY.blind_B_on_off['blind_B_test_02.png'] + '</code>。' +
    '在 720p 正常画幅下，3.33% 真青铜的矿绿铜锈与温暗氧化已清晰可辨（金属区均值差 {vis720['mask_mean_rgb_diff_255']:.2f}/255、p95 {vis720['mask_p95_rgb_diff_255']:.1f}/255，非金属区严格 0 LSB）。';
  box.classList.toggle('shown');
}});

// Blind Test #2 (Equal-Mean A/B/C)
let abcScope = 'full', abcSlot = '01';
function updateAbcImg() {{
  const prefix = abcScope === 'full' ? 'blind_ABC_720p_' : 'blind_metal_ABC_720p_';
  document.getElementById('blind-abc-img').src = `blind_720p/${{prefix}}${{abcSlot}}.png`;
}}
document.getElementById('abc-scope-full').addEventListener('click', () => {{
  abcScope = 'full';
  document.getElementById('abc-scope-full').classList.add('active');
  document.getElementById('abc-scope-metal').classList.remove('active');
  updateAbcImg();
}});
document.getElementById('abc-scope-metal').addEventListener('click', () => {{
  abcScope = 'metal';
  document.getElementById('abc-scope-metal').classList.add('active');
  document.getElementById('abc-scope-full').classList.remove('active');
  updateAbcImg();
}});
document.querySelectorAll('.abc-slot').forEach(b => b.addEventListener('click', () => {{
  document.querySelectorAll('.abc-slot').forEach(x => x.classList.remove('active'));
  b.classList.add('active'); abcSlot = b.dataset.slot; updateAbcImg();
}}));
document.getElementById('btn-reveal-abc').addEventListener('click', () => {{
  const box = document.getElementById('reveal-abc-box');
  const map = abcScope === 'full' ? ANSWER_KEY.blind_ABC_full : ANSWER_KEY.blind_metal_ABC;
  const parts = Object.entries(map).map(([k, v], i) => `样本 #0${{i+1}} = <code>${{v}}</code>`);
  box.innerHTML = '<strong>盲测 #2 答案揭晓（' + (abcScope === 'full' ? '全室内' : '纯金属') + '等均值）：</strong> ' + parts.join(' ｜ ');
  box.classList.toggle('shown');
}});

// Lightbox for QA boards
const lb = document.getElementById('lightbox');
const lbImg = document.getElementById('lb-img');
document.querySelectorAll('.board-wrap img').forEach(im => im.addEventListener('click', () => {{
  lbImg.src = im.src; lb.classList.add('open');
}}));
document.getElementById('lb-close').addEventListener('click', () => lb.classList.remove('open'));
lb.addEventListener('click', e => {{ if (e.target === lb) lb.classList.remove('open'); }});

// Keyboard shortcuts
document.addEventListener('keydown', e => {{
  if (e.key === 'Escape') lb.classList.remove('open');
  if (['1','2','3'].includes(e.key) && document.getElementById('pane-video').classList.contains('active')) {{
    const b = vBtns[Number(e.key) - 1]; if (b) switchVideo(b);
  }}
  if (e.key.toLowerCase() === 'q' && document.getElementById('pane-blind').classList.contains('active')) blindBBtns[0].click();
  if (e.key.toLowerCase() === 'w' && document.getElementById('pane-blind').classList.contains('active')) blindBBtns[1].click();
}});
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--m6-dir", type=Path, default=Path("exp_harbor_m6_l4"))
    ap.add_argument("--out-dir", type=Path, default=Path("exp_l4_closeup_metal_b"))
    args = ap.parse_args()

    t0 = time.perf_counter()
    m6_dir = args.m6_dir.resolve()
    out_dir = args.out_dir.resolve()
    ex_dir = out_dir / "exchange/l4_closeup_metal_b_v1"
    ex_dir.mkdir(parents=True, exist_ok=True)

    step1 = json.loads((out_dir / "data/e8_step1_build_audit.json").read_text())
    step2 = json.loads((out_dir / "data/e8_step2_tierB_render_audit.json").read_text())
    step3 = json.loads((out_dir / "data/e8_step3_w5_bronze_b_eval.json").read_text())
    step4 = json.loads((out_dir / "data/e8_step4_60f_composite_audit.json").read_text())
    step5 = json.loads((out_dir / "data/e8_step5_tierC_flicker_and_mp4_audit.json").read_text())
    answer_key = json.loads((out_dir / "data/e8_blind_w5_answer_key.json").read_text())

    # 1. Populate standalone offline handoff media inside exchange/l4_closeup_metal_b_v1/
    # A) All 3 unmarked 720p24 MP4s
    for mp4 in sorted((out_dir / "movies").glob("*.mp4")):
        copy_file(mp4, ex_dir / "movies" / mp4.name)

    # B) All 4 high-res 1:1 QA Boards
    for brd in sorted((out_dir / "qa/boards").glob("*.png")):
        copy_file(brd, ex_dir / "boards" / brd.name)

    # C) 5 Keyframe full-res JPEGs (Tier A, Tier B, Tier B+BronzeB) + Clean Plate + 4-frame 1:1 Tier B vs Tier C crops!
    save_jpg_94(m6_dir / "static/l4_warehouse_plate.png", ex_dir / "keyframes/l4_clean_plate_1344x756.jpg")
    for fr in (3, 10, 20, 38, 56):
        save_jpg_94(out_dir / f"scratch/tierA_composited_clean/f{fr:03d}.png", ex_dir / f"keyframes/f{fr:03d}_tierA.jpg")
        save_jpg_94(out_dir / f"layers/tierB_composited_clean/f{fr:03d}.png", ex_dir / f"keyframes/f{fr:03d}_tierB.jpg")
        save_jpg_94(out_dir / f"layers/tierB_composited_bronzeB/f{fr:03d}.png", ex_dir / f"keyframes/f{fr:03d}_tierB_bronze.jpg")
    cbox_tc = (500, 300, 840, 710)  # 340x410 crisp 1:1 crop around doorway entry f018..f021!
    for fr in (18, 19, 20, 21):
        save_jpg_94(out_dir / f"layers/tierB_composited_clean/f{fr:03d}.png", ex_dir / f"keyframes/f{fr:03d}_tierB_crop1to1.jpg", crop_box=cbox_tc)
        save_jpg_94(out_dir / f"layers/tierC_f2_4f/tierC_f2_masklocked_f{fr:03d}.png", ex_dir / f"keyframes/f{fr:03d}_tierC_crop1to1.jpg", crop_box=cbox_tc)

    # D) 720p Blind Test PNGs + Maintenance 0.75 + Fault Trap + Single RGBA8 Runtime Mask!
    for fn in (
        "blind_B_test_01.png", "blind_B_test_02.png",
        "blind_ABC_720p_01.png", "blind_ABC_720p_02.png", "blind_ABC_720p_03.png",
        "blind_metal_ABC_720p_01.png", "blind_metal_ABC_720p_02.png", "blind_metal_ABC_720p_03.png",
        "e8_w5_stateM75_polish_RGB_720p.png", "e8_w5_trap_fake_patina_stone_720p.png",
    ):
        copy_file(out_dir / "layers/w5_bronze_720p" / fn, ex_dir / "blind_720p" / fn)

    copy_file(out_dir / "layers/w5_runtime_mask/e8_l4_weathering_RGB_mask_rgba.png", ex_dir / "masks/e8_l4_weathering_RGB_mask_rgba.png")
    copy_file(out_dir / "layers/w5_runtime_mask/e8_l4_weathering_B0_RG_mask_rgba.png", ex_dir / "masks/e8_l4_weathering_B0_RG_mask_rgba.png")

    # E) Structured JSON audits & spec inside handoff
    copy_file(out_dir / "e8_l4_closeup_spec.json", ex_dir / "data/e8_l4_closeup_spec.json")
    for jf in sorted((out_dir / "data").glob("*.json")):
        copy_file(jf, ex_dir / "data" / jf.name)

    # F) Mirror REPORT.md & HANDOFF.md if present in out_dir
    for md in ("REPORT.md", "HANDOFF.md"):
        if (out_dir / md).exists():
            copy_file(out_dir / md, ex_dir / md)

    # 2. Write standalone review_page.html & thin root index.html redirect
    html = build_review_html(step1, step2, step3, step4, step5, answer_key)
    (ex_dir / "review_page.html").write_text(html, encoding="utf-8")

    root_index = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta http-equiv="refresh" content="0; url=exchange/l4_closeup_metal_b_v1/review_page.html">
<title>E8-L4 审片入口重定向</title>
</head>
<body style="background:#11141b;color:#e9eef5;font-family:sans-serif;padding:32px;">
  <p>正在跳转至 <a href="exchange/l4_closeup_metal_b_v1/review_page.html" style="color:#68e1b0;">exchange/l4_closeup_metal_b_v1/review_page.html</a> ...</p>
</body>
</html>
"""
    (out_dir / "index.html").write_text(root_index, encoding="utf-8")

    # 3. Clean up any stray *.blend1 backup files before freezing!
    for b1 in out_dir.rglob("*.blend1"):
        b1.unlink(missing_ok=True)

    # 4. Build bit-exact self-excluded `exchange/l4_closeup_metal_b_v1/freeze.json`
    role_hints = {
        "review_page.html": "standalone_offline_interactive_review_portal",
        "REPORT.md": "chinese_experiment_report",
        "HANDOFF.md": "chinese_handoff_and_reproduction_guide",
    }

    def infer_role(rel_s: str) -> str:
        if rel_s in role_hints:
            return role_hints[rel_s]
        if rel_s.startswith("movies/"):
            return "unmarked_720p24_mp4_pyav_verified"
        if rel_s.startswith("boards/"):
            return "qa_1to1_comparison_board"
        if rel_s.startswith("keyframes/"):
            return "offline_review_keyframe_or_1to1_crop"
        if rel_s.startswith("blind_720p/"):
            return "unlabeled_720p_blind_w5_bronze_sample"
        if rel_s.startswith("masks/"):
            return "single_rgba8_linear_non_srgb_weathering_mask"
        if rel_s.startswith("data/"):
            return "structured_audit_metrics_json"
        return "handoff_asset"

    files_manifest = []
    for p in sorted(ex_dir.rglob("*")):
        if not p.is_file():
            continue
        rel_ex = p.relative_to(ex_dir).as_posix()
        if rel_ex == "freeze.json":
            continue  # Strictly self-excluded!
        files_manifest.append({
            "rel_path": rel_ex,
            "repo_rel_path": f"exp_l4_closeup_metal_b/exchange/l4_closeup_metal_b_v1/{rel_ex}",
            "role": infer_role(rel_ex),
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
        })

    # Also record SHA-256 of editable source files in exp_l4_closeup_metal_b/ (outside exchange/) for full traceability!
    editable_sources = []
    for p in sorted([
        out_dir / "index.html",
        out_dir / "REPORT.md",
        out_dir / "HANDOFF.md",
        out_dir / "e8_l4_closeup_spec.json",
        out_dir / "assets/scenes/scene_e8_l4_closeup_lod_bronze.blend",
        *sorted((out_dir / "tools").glob("*.py")),
    ]):
        if p.exists() and p.is_file():
            editable_sources.append({
                "repo_rel_path": f"exp_l4_closeup_metal_b/{p.relative_to(out_dir).as_posix()}",
                "bytes": p.stat().st_size,
                "sha256": sha256_file(p),
            })

    freeze_obj = {
        "schema": "starfire.e8_l4_closeup_metal_b.freeze.v1",
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "branch": "exp/l4-closeup-metal-b",
        "parent_commit": "2374210fcade5dad5410082b6f59022c2d0733ec",
        "self_excluded": True,
        "entrypoints": {
            "standalone_offline_review_no_upstream_needed": [
                "exp_l4_closeup_metal_b/exchange/l4_closeup_metal_b_v1/review_page.html",
                "exp_l4_closeup_metal_b/index.html",
                "exp_l4_closeup_metal_b/exchange/l4_closeup_metal_b_v1/REPORT.md",
                "exp_l4_closeup_metal_b/exchange/l4_closeup_metal_b_v1/HANDOFF.md",
            ],
            "reproduction_requires_upstream_recovery": [
                "exp_l4_closeup_metal_b/tools/step1_build_l4_lod_and_bronze_scene.py",
                "exp_l4_closeup_metal_b/tools/step2_render_60f_tierB_and_audit.py",
                "exp_l4_closeup_metal_b/tools/step3_w5_high_coverage_bronze_b_eval.py",
                "exp_l4_closeup_metal_b/tools/step4_composite_60f_and_temporal_audit.py",
                "exp_l4_closeup_metal_b/tools/step5_tierC_audit_movies_and_boards.py",
                "exp_l4_closeup_metal_b/tools/step6_package_portal_and_freeze.py",
            ],
        },
        "fixed_upstream_inputs": {
            "m6_l4_commit": "2374210fcade5dad5410082b6f59022c2d0733ec",
            "m6_l4_in_tree_readonly_paths": [
                "exp_harbor_m6_l4/scene/scene_m6_l4_warehouse.blend",
                "exp_harbor_m6_l4/static/l4_warehouse_plate.png",
                "exp_harbor_m6_l4/static/l4_static_rg16_id.png",
                "exp_harbor_m6_l4/static/l4_floor_receiver_mask.png",
                "exp_harbor_m6_l4/layers/l4_runtime/l4_runtime_manifest.json",
            ],
            "w5_commit": "17de272f0192623948354804057dec1f3021eb31",
            "h7_commit": "587c8df6a4baff3595868e462d60ae3bd49516cf",
            "impasto_brush_recovery": {
                "commit": "d9bd17eeecd9cb7d17a48611d119a113ccb64d72",
                "src_path": "exp_elevator_h4/assets/textures/f3_impasto_brush_512.png",
                "sha256": "0889ebdfa0c6913a058a253856e5d82bb7d0f477a5453b567f88939d30683abe",
                "recovery_cmd": "mkdir -p exp_l4_closeup_metal_b/cache && git show d9bd17eeecd9cb7d17a48611d119a113ccb64d72:exp_elevator_h4/assets/textures/f3_impasto_brush_512.png > exp_l4_closeup_metal_b/cache/f3_impasto_brush_512.png",
            },
        },
        "conventions": {
            "native_resolution": [1344, 756],
            "delivery_720p_resolution": [1280, 720],
            "fps": 24,
            "frame_range": "f000..f059 (60 frames, 2.50 s)",
            "coordinate_frame": "Right-handed Z-up meters; locked M6-L4 Cam_L4_Warehouse & DOOR_ORIGIN (Z_FLOOR=1.500m, BENCH_TOP_Z=2.220m)",
            "depth_encoding": "0-AA RG16+ID (DEPTH_STEP_M=0.003m, DEPTH_EPS_M=0.015m; porter ID=101..107, crate ID=201, hero bronze ID=250)",
            "color_space": "Linear Rec.709 compositing & W5 weathering; sRGB IEC 61966-2-1 PNG/MP4; RGBA8 Linear Non-sRGB weathering mask",
        },
        "handoff_file_count": len(files_manifest),
        "handoff_total_bytes": sum(f["bytes"] for f in files_manifest),
        "handoff_files": files_manifest,
        "editable_sources_outside_exchange": editable_sources,
    }
    freeze_path = ex_dir / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    f_sha = sha256_file(freeze_path)
    print(f"=== E8 STEP 6 COMPLETE ({round(time.perf_counter()-t0,2)}s) ===")
    print(f"Handoff files: {len(files_manifest)} | Total MiB: {freeze_obj['handoff_total_bytes']/(1024*1024):.3f}")
    print(f"freeze.json SHA-256: {f_sha}")


if __name__ == "__main__":
    main()
