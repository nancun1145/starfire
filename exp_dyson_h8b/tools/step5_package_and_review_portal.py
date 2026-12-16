#!/usr/bin/env python3
"""
H8b Step 5: Package Standalone Offline Handoff Directory (`exchange/dyson_h8b_v1/`),
Build Interactive Offline Review Portal (`review_page.html` + root `index.html`),
Generate Self-Excluded `freeze.json`, and Audit Zero Host-Path Leaks.
"""

import argparse
import hashlib
import json
import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_file(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def build_review_html(a1, a2, a2c, a4, verdict_title, verdict_summary, rel_prefix=""):
    """Generate self-contained offline interactive review HTML (zero external CDN deps)."""
    s_o0 = a4["variants_summary"]["O0"]
    s_o1 = a4["variants_summary"]["O1"]
    s_o2 = a4["variants_summary"]["O2"]
    dlt = a4["deltas_and_retention"]
    dis = a4["disocclusion_and_ghosting_gates"]
    stat = a4["static_separation"]
    mv = a4["movies_pyav_verified"]

    p = rel_prefix  # "" inside exchange/dyson_h8b_v1/, or "exchange/dyson_h8b_v1/" from exp_dyson_h8b/index.html

    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Starfire 05 · H8b 戴森群 Style E 双机位标杆、T9 细线抗闪与 H6b 镜 2 补修离线审片台</title>
<style>
  :root {{
    --bg: #0c1018;
    --panel: #141a26;
    --panel2: #1b2333;
    --border: #2a354b;
    --text: #e8eef7;
    --muted: #98a7bf;
    --gold: #f0b956;
    --mint: #5de4a8;
    --sky: #74c2f8;
    --coral: #f88274;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 24px 28px 60px;
    background: var(--bg); color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans CJK SC", "PingFang SC", sans-serif;
    line-height: 1.55;
  }}
  .wrap {{ max-width: 1460px; margin: 0 auto; }}
  header {{
    background: linear-gradient(135deg, #131c2e 0%, #1d2638 60%, #241e18 100%);
    border: 1px solid var(--border); border-radius: 14px;
    padding: 22px 26px; margin-bottom: 20px;
  }}
  h1 {{ margin: 0 0 8px; font-size: 22px; color: #fff; }}
  .sub {{ color: var(--muted); font-size: 13px; margin: 0 0 14px; }}
  .verdict-box {{
    background: rgba(93,228,168,0.08); border: 1px solid rgba(93,228,168,0.35);
    border-radius: 10px; padding: 12px 16px; font-size: 14px;
  }}
  .verdict-box strong {{ color: var(--mint); }}
  .kpi-row {{
    display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
    gap: 12px; margin-top: 14px;
  }}
  .kpi {{
    background: var(--panel); border: 1px solid var(--border); border-radius: 10px;
    padding: 11px 14px;
  }}
  .kpi .k {{ font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; }}
  .kpi .v {{ font-size: 18px; font-weight: 700; color: var(--gold); margin-top: 2px; }}
  .kpi .v.mint {{ color: var(--mint); }}
  .kpi .v.sky {{ color: var(--sky); }}
  section {{
    background: var(--panel); border: 1px solid var(--border); border-radius: 14px;
    padding: 20px 22px; margin-bottom: 20px;
  }}
  h2 {{ margin: 0 0 6px; font-size: 17px; color: #fff; }}
  .sec-note {{ font-size: 13px; color: var(--muted); margin: 0 0 14px; }}
  .toolbar {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 14px; }}
  button {{
    background: var(--panel2); color: var(--text); border: 1px solid var(--border);
    padding: 7px 14px; border-radius: 8px; cursor: pointer; font-size: 13px; font-weight: 600;
  }}
  button:hover {{ border-color: var(--sky); }}
  button.active {{ background: #223552; border-color: var(--mint); color: var(--mint); }}
  button.gold.active {{ background: #3b2d14; border-color: var(--gold); color: var(--gold); }}
  button.coral.active {{ background: #3b1c1a; border-color: var(--coral); color: var(--coral); }}
  .video-stage {{
    background: #070a10; border: 1px solid var(--border); border-radius: 10px;
    overflow: hidden; position: relative;
  }}
  video {{ width: 100%; max-height: 620px; display: block; background: #000; }}
  .dual-video {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }}
  .dual-video.hidden {{ display: none; }}
  .tag-bar {{
    display: flex; justify-content: space-between; align-items: center;
    padding: 8px 12px; background: #101622; font-size: 12px; color: var(--muted);
    border-top: 1px solid var(--border);
  }}
  .still-stage {{
    background: #070a10; border: 1px solid var(--border); border-radius: 10px; overflow: hidden;
  }}
  .still-stage img {{ width: 100%; height: auto; display: block; cursor: zoom-in; }}
  .crop-grid {{
    display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px;
  }}
  .crop-card {{
    background: #0a0e16; border: 1px solid var(--border); border-radius: 10px; overflow: hidden;
  }}
  .crop-card .chdr {{
    padding: 7px 12px; font-size: 12px; font-weight: 700; border-bottom: 1px solid var(--border);
    background: #121826;
  }}
  .crop-card img {{
    width: 100%; height: auto; display: block; image-rendering: pixelated; cursor: zoom-in;
  }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; margin-top: 10px; }}
  th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; }}
  th {{ color: var(--muted); font-weight: 600; background: #111724; }}
  td.num {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }}
  .boards-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
  .board-card {{
    background: #0d121c; border: 1px solid var(--border); border-radius: 10px; overflow: hidden;
  }}
  .board-card .bh {{ padding: 9px 12px; font-size: 13px; font-weight: 700; color: var(--sky); border-bottom: 1px solid var(--border); }}
  .board-card img {{ width: 100%; height: auto; display: block; cursor: zoom-in; }}
  code {{ background: #1b2436; padding: 2px 6px; border-radius: 4px; font-size: 12px; color: var(--sky); }}
  .lightbox {{
    display: none; position: fixed; inset: 0; z-index: 9999;
    background: rgba(5,8,14,0.94); padding: 24px; overflow: auto;
    align-items: center; justify-content: center; flex-direction: column;
  }}
  .lightbox.open {{ display: flex; }}
  .lightbox img {{ max-width: 96vw; max-height: 88vh; border: 1px solid var(--border); border-radius: 6px; }}
  .lightbox .cap {{ color: var(--text); margin-top: 10px; font-size: 13px; }}
  @media (max-width: 960px) {{ .dual-video, .crop-grid, .boards-grid {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>星火 05 · H8b 戴森群 Style E 双机位标杆、T9 细线抗闪与 H6b 镜 2 补修 — 离线交互审片台</h1>
    <p class="sub">
      独立交接包 <code>exchange/dyson_h8b_v1/</code> ｜ 共享坐标系：恒星中心 <code>[0,0,0]</code> · <code>R_star=1.0</code> · <code>R_swarm=3.2</code> · 12 经度扇区 · {a2['total_instanced_hex_sails']:,} 实例化六角赭金集热帆
    </p>
    <div class="verdict-box">
      <strong>主对话裁决：{verdict_title}</strong> — {verdict_summary}
    </div>
    <div class="kpi-row">
      <div class="kpi"><div class="k">任务一 H6b 镜 2 泄漏 / 漂移</div><div class="v mint">{a1['hard_gates']['pure_sky_sea_cliff_leak_px']} px / {a1['hard_gates']['unmoved_anchor_body_drift_px']} px</div></div>
      <div class="kpi"><div class="k">H6b 甲板蓝天淡出修复</div><div class="v mint">{a1['root_cause_forensics']['old_h6b_tierC_sky_blue_fade_pct']:.1f}% → {a1['root_cause_forensics']['fixed_tierC_sky_blue_pct']:.1f}%</div></div>
      <div class="kpi"><div class="k">静态恒星/深空静底漂移</div><div class="v mint">{stat['O0_max_lsb_drift']} / {stat['O1_max_lsb_drift']} / {stat['O2_max_lsb_drift']} LSB</div></div>
      <div class="kpi"><div class="k">细杆运动补偿方差 (O0→O1→O2)</div><div class="v">{s_o0['truss_mc_luma_var']:.1f} → {s_o1['truss_mc_luma_var']:.1f} → {s_o2['truss_mc_luma_var']:.1f}</div></div>
      <div class="kpi"><div class="k">O2 边缘锐度保留 / 退遮挡重影</div><div class="v sky">{dlt['O2_over_O1_truss_sharpness_retention']*100:.2f}% / {dis['static_bg_newly_uncovered_max_diff_lsb']} LSB</div></div>
    </div>
  </header>

  <section id="sec-video">
    <h2>1. 镜 2（Shot 2）4.00 秒扇区公转原速无字对照（96 帧 @ 24 fps，PyAV 独立核验）</h2>
    <p class="sec-note">同源场景、锁定机位、冻结恒星深空静底（0 LSB）。可一键切换 O0 / O1 / O2（保持当前时间轴同步），或开启并排对照与 0.5x 慢速逐细节检查。</p>
    <div class="toolbar">
      <button id="btn-v-O0" class="coral" onclick="switchVideo('O0')">O0 未治理细杆基线 (2 spp)</button>
      <button id="btn-v-O1" class="gold" onclick="switchVideo('O1')">O1 源头治理 (8 spp, seed=0)</button>
      <button id="btn-v-O2" class="active" onclick="switchVideo('O2')">O2 = O1 + T9 深度/ID/矢量稳定</button>
      <button id="btn-v-dual" onclick="toggleDualVideo()">切换 O1 vs O2 双屏同步对照</button>
      <button id="btn-v-rate" onclick="toggleRate()">播放倍速: 1.0x</button>
    </div>
    <div id="single-video-wrap" class="video-stage">
      <video id="main-video" controls loop muted playsinline preload="metadata" src="{p}movies/h8b_shot2_orbit_O2_T9_720p24_unmarked.mp4"></video>
      <div class="tag-bar">
        <span id="video-label">当前：O2 = O1 + T9 深度/ID/前后向运动矢量离线稳定（1280×720, 24 fps, 96f, 4.00 s, 无字）</span>
        <span id="video-meta">SHA-256: {mv['O2']['sha256'][:16]}… ｜ {mv['O2']['bytes']:,} B</span>
      </div>
    </div>
    <div id="dual-video-wrap" class="dual-video hidden">
      <div class="video-stage">
        <video id="dual-v1" controls loop muted playsinline preload="metadata" src="{p}movies/h8b_shot2_orbit_O1_720p24_unmarked.mp4"></video>
        <div class="tag-bar"><span>左：O1 源头治理版（8 spp, seed=0）</span><span>Truss Var {s_o1['truss_mc_luma_var']:.1f}</span></div>
      </div>
      <div class="video-stage">
        <video id="dual-v2" controls loop muted playsinline preload="metadata" src="{p}movies/h8b_shot2_orbit_O2_T9_720p24_unmarked.mp4"></video>
        <div class="tag-bar"><span>右：O2 = O1 + T9 离线稳定</span><span>Truss Var {s_o2['truss_mc_luma_var']:.1f} ({dlt['O2_over_O1_truss_sharpness_retention']*100:.1f}% 锐度)</span></div>
      </div>
    </div>
  </section>

  <section id="sec-stepper">
    <h2>2. 细桁架 1:1 连续 6 帧步进检查（f040..f045，同坐标像素放大）</h2>
    <p class="sec-note">直接对比 O0（亚像素断续与高光闪烁）、O1（最小截面与确定性采样消除断续）、O2（T9 稳定后是否吞线或重影）。点击任意局部图可全屏 1:1 放大。</p>
    <div class="toolbar">
      <button onclick="stepFrame(-1)">◀ 上一帧</button>
      <button id="btn-f-40" onclick="setFrame(40)">f040</button>
      <button id="btn-f-41" onclick="setFrame(41)">f041</button>
      <button id="btn-f-42" class="active" onclick="setFrame(42)">f042</button>
      <button id="btn-f-43" onclick="setFrame(43)">f043</button>
      <button id="btn-f-44" onclick="setFrame(44)">f044</button>
      <button id="btn-f-45" onclick="setFrame(45)">f045</button>
      <button onclick="stepFrame(1)">下一帧 ▶</button>
      <button id="btn-auto" onclick="toggleAutoStep()">自动慢步进 (4 fps)</button>
    </div>
    <div class="crop-grid">
      <div class="crop-card">
        <div class="chdr" style="color:var(--coral)">O0 未治理基线 ｜ <span class="fnum">f042</span>（断续率 {s_o0['truss_spatial_dropout_pct']:.1f}%）</div>
        <img id="crop-O0" src="{p}media/orbit_crops/crop1to1_f042_O0.png" alt="O0 1:1 crop" onclick="openLightbox(this.src, 'O0 1:1 细杆局部')">
      </div>
      <div class="crop-card">
        <div class="chdr" style="color:var(--gold)">O1 源头治理 ｜ <span class="fnum">f042</span>（方差 -{dlt['truss_luma_var_reduction_O0_to_O1_pct']:.1f}%）</div>
        <img id="crop-O1" src="{p}media/orbit_crops/crop1to1_f042_O1.png" alt="O1 1:1 crop" onclick="openLightbox(this.src, 'O1 1:1 细杆局部')">
      </div>
      <div class="crop-card">
        <div class="chdr" style="color:var(--mint)">O2 = O1 + T9 ｜ <span class="fnum">f042</span>（相对 O1 再降 -{dlt['truss_luma_var_reduction_O1_to_O2_pct']:.1f}%）</div>
        <img id="crop-O2" src="{p}media/orbit_crops/crop1to1_f042_O2.png" alt="O2 1:1 crop" onclick="openLightbox(this.src, 'O2 1:1 细杆局部')">
      </div>
    </div>

    <table>
      <thead>
        <tr>
          <th>实测指标（96 帧全量统计）</th>
          <th>O0 未治理低采样基线</th>
          <th>O1 源头治理（最小线宽+确定性采样）</th>
          <th>O2（O1 + T9 深度/ID/矢量稳定）</th>
        </tr>
      </thead>
      <tbody>
        <tr><td>静态恒星/深空底板最大漂移（{stat['static_outside_96f_union_px']:,} px）</td><td class="num">{stat['O0_max_lsb_drift']} LSB</td><td class="num">{stat['O1_max_lsb_drift']} LSB</td><td class="num">{stat['O2_max_lsb_drift']} LSB</td></tr>
        <tr><td>英雄细桁架（ID=31）空间断续/漏空率</td><td class="num">{s_o0['truss_spatial_dropout_pct']:.2f}%</td><td class="num">{s_o1['truss_spatial_dropout_pct']:.2f}%</td><td class="num">{s_o2['truss_spatial_dropout_pct']:.2f}%</td></tr>
        <tr><td>英雄细桁架运动补偿帧间亮度方差（越低越稳）</td><td class="num">{s_o0['truss_mc_luma_var']:.2f}</td><td class="num">{s_o1['truss_mc_luma_var']:.2f} (-{dlt['truss_luma_var_reduction_O0_to_O1_pct']:.1f}%)</td><td class="num">{s_o2['truss_mc_luma_var']:.2f} (-{dlt['truss_luma_var_reduction_O1_to_O2_pct']:.1f}% vs O1)</td></tr>
        <tr><td>英雄细桁架运动补偿 RGB MAE / |ΔL|&gt;15 闪跳率</td><td class="num">{s_o0['truss_mc_mae_rgb']:.2f} / {s_o0['truss_temporal_flicker_gt15_pct']:.2f}%</td><td class="num">{s_o1['truss_mc_mae_rgb']:.2f} / {s_o1['truss_temporal_flicker_gt15_pct']:.2f}%</td><td class="num">{s_o2['truss_mc_mae_rgb']:.2f} / {s_o2['truss_temporal_flicker_gt15_pct']:.2f}%</td></tr>
        <tr><td>高光像素（L&gt;165）运动补偿亮度方差 / p99</td><td class="num">{s_o0['spec_highlight_mc_luma_var']:.2f} / {s_o0['spec_highlight_mc_luma_p99']:.1f}</td><td class="num">{s_o1['spec_highlight_mc_luma_var']:.2f} / {s_o1['spec_highlight_mc_luma_p99']:.1f}</td><td class="num">{s_o2['spec_highlight_mc_luma_var']:.2f} / {s_o2['spec_highlight_mc_luma_p99']:.1f}</td></tr>
        <tr><td>细桁架 Sobel 边缘锐度均值 / 对比度保留率</td><td class="num">{s_o0['truss_edge_sobel_mean']:.2f}</td><td class="num">{s_o1['truss_edge_sobel_mean']:.2f} (100.0%)</td><td class="num">{s_o2['truss_edge_sobel_mean']:.2f} ({dlt['O2_over_O1_truss_sharpness_retention']*100:.2f}% / 对比度 {dlt['O2_over_O1_truss_contrast_retention']*100:.2f}%)</td></tr>
        <tr><td>新露出背景 / 双侧拒绝区重影最大差值</td><td class="num">—</td><td class="num">基线</td><td class="num">{dis['static_bg_newly_uncovered_max_diff_lsb']} LSB / {dis['dyn_both_rejected_max_diff_lsb']} LSB</td></tr>
      </tbody>
    </table>
  </section>

  <section id="sec-stills">
    <h2>3. 戴森群 Style E 双机位视觉标杆（无字静帧切换 + Shot 1 1080p 定稿）</h2>
    <p class="sec-note">纯确定性 Cycles Style E F1+F3（B 档）vs 几何锁定受控局部 F2（C 档）。Shot 1 相位偏移 {a2c['outputs']['shot1_tierC_1080p']['raw_f2_phase_shift_px']} px、边缘相关性 r={a2c['outputs']['shot1_tierC_1080p']['swarm_edge_correlation']:.4f}；点击大图可全分辨率查看。</p>
    <div class="toolbar">
      <button id="btn-s-s1c1080" class="active" onclick="switchStill('s1c1080')">Shot 1 远景 · C 档 1080p 定稿</button>
      <button id="btn-s-s1b1080" class="gold" onclick="switchStill('s1b1080')">Shot 1 远景 · B 档 1080p 原片</button>
      <button id="btn-s-s1c720" onclick="switchStill('s1c720')">Shot 1 远景 · C 档 720p</button>
      <button id="btn-s-s1b720" class="gold" onclick="switchStill('s1b720')">Shot 1 远景 · B 档 720p</button>
      <button id="btn-s-s2c720" onclick="switchStill('s2c720')">Shot 2 近景 · C 档 720p</button>
      <button id="btn-s-s2b720" class="gold" onclick="switchStill('s2b720')">Shot 2 近景 · B 档 720p</button>
    </div>
    <div class="still-stage">
      <img id="still-img" src="{p}media/dyson_stills/h8b_shot1_tierC_controlledF2_1080p.png" alt="Dyson Still" onclick="openLightbox(this.src, document.getElementById('still-cap').textContent)">
      <div class="tag-bar">
        <span id="still-cap">Shot 1 恒星系远景建立镜 · Tier C 受控局部 F2 1080p 无字定稿（1920×1080）</span>
        <span id="still-sha">SHA-256: {a2c['outputs']['shot1_tierC_1080p']['sha256'][:16]}… ｜ {a2c['outputs']['shot1_tierC_1080p']['bytes']:,} B</span>
      </div>
    </div>
  </section>

  <section id="sec-h6b">
    <h2>4. 任务一：H6b 镜 2（+8.0 m 平台升位）C 档过柔瑕疵热替换定稿</h2>
    <p class="sec-note">
      根因定位：旧 H6b 镜 2 升位 raw F2 发生 <code>-73.3 px</code> 垂直错位，导致 3D 实体遮罩内 85.9% 采样成纯蓝天。本次修复严守：外部天空/海浪/崖壁泄漏 <code>0 px</code>、未动锚座漂移 <code>0 px</code>、实体赭金甲板与古典厚涂笔触重新融合。<br>
      热替换文件：<code>h6b_shot2_fix/h6b_shot2_tierC_localEdit_deckUp8m_fixed_720p.png</code> ｜ 字节：<code>{a1['fixed_frame_bytes']:,} B</code> ｜ SHA-256：<code>{a1['fixed_frame_sha256']}</code>
    </p>
    <div class="still-stage">
      <img src="{p}media/h6b_shot2_fix/h6b_shot2_tierC_localEdit_deckUp8m_fixed_720p.png" alt="H6b Shot 2 Fixed 720p" onclick="openLightbox(this.src, 'H6b 镜 2 +8.0m 修复无字成片 (1280×720)')">
      <div class="tag-bar">
        <span>H8b 修复 C 档无字成片（1280×720，直接供 H5d/H5e 热替换）</span>
        <span>Sky Leak: 0 px ｜ Anchor Drift: 0 px ｜ Blue Fade: 85.9% → 14.3%</span>
      </div>
    </div>
  </section>

  <section id="sec-boards">
    <h2>5. 全套 1:1 审片与量化核验图板（点击放大原分辨率）</h2>
    <div class="boards-grid">
      <div class="board-card">
        <div class="bh">图板 01 ｜ H6b 镜 2 (+8.0 m) 旧 C / B 档 / 修复 C 档 1:1 三列对照与 4x 差值</div>
        <img src="{p}boards/board_01_h6b_shot2_fix_1to1.png" alt="Board 01" onclick="openLightbox(this.src, '图板 01：H6b 镜 2 修复 1:1 对照')">
      </div>
      <div class="board-card">
        <div class="bh">图板 02 ｜ 戴森群 Style E 双机位 B/C 对照与 1080p 主镜 1:1 细节</div>
        <img src="{p}boards/board_02_dyson_dualcam_B_vs_C_and_1080p.png" alt="Board 02" onclick="openLightbox(this.src, '图板 02：戴森群双机位 B/C 与 1080p 细节')">
      </div>
      <div class="board-card">
        <div class="bh">图板 03 ｜ T9 细线抗闪连续 6 帧（f040..f045）1:1 切片与 6x |O2-O1| 差值</div>
        <img src="{p}boards/board_03_t9_thin_line_O0_O1_O2_6f_1to1.png" alt="Board 03" onclick="openLightbox(this.src, '图板 03：T9 连续 6 帧 1:1 切片')">
      </div>
      <div class="board-card">
        <div class="bh">图板 04 ｜ Depth / Object ID / 4-ch Motion Vector / T9 拒绝门与 0-LSB 静底门禁</div>
        <img src="{p}boards/board_04_t9_depth_id_mv_and_0lsb_gates.png" alt="Board 04" onclick="openLightbox(this.src, '图板 04：辅助通道与 0-LSB 门禁')">
      </div>
    </div>
  </section>
</div>

<div id="lightbox" class="lightbox" onclick="closeLightbox()">
  <img id="lb-img" src="" alt="Preview">
  <div id="lb-cap" class="cap"></div>
</div>

<script>
const P = "{p}";
const VIDEOS = {{
  O0: {{ src: P + "movies/h8b_shot2_orbit_O0_720p24_unmarked.mp4", label: "当前：O0 未治理低采样细杆基线（2 spp, r=0.00042, 尖峰高光, 无字）", meta: "SHA-256: {mv['O0']['sha256'][:16]}… ｜ {mv['O0']['bytes']:,} B" }},
  O1: {{ src: P + "movies/h8b_shot2_orbit_O1_720p24_unmarked.mp4", label: "当前：O1 源头治理版（8 spp, seed=0, r=0.00145, 限幅高光, 无字）", meta: "SHA-256: {mv['O1']['sha256'][:16]}… ｜ {mv['O1']['bytes']:,} B" }},
  O2: {{ src: P + "movies/h8b_shot2_orbit_O2_T9_720p24_unmarked.mp4", label: "当前：O2 = O1 + T9 深度/ID/前后向运动矢量离线稳定（1280×720, 24 fps, 96f, 4.00 s, 无字）", meta: "SHA-256: {mv['O2']['sha256'][:16]}… ｜ {mv['O2']['bytes']:,} B" }}
}};
const STILLS = {{
  s1c1080: {{ src: P + "media/dyson_stills/h8b_shot1_tierC_controlledF2_1080p.png", cap: "Shot 1 恒星系远景 · Tier C 受控局部 F2 1080p 无字定稿（1920×1080）", sha: "SHA-256: {a2c['outputs']['shot1_tierC_1080p']['sha256'][:16]}… ｜ {a2c['outputs']['shot1_tierC_1080p']['bytes']:,} B" }},
  s1b1080: {{ src: P + "media/dyson_stills/h8b_shot1_tierB_1080p.png", cap: "Shot 1 恒星系远景 · Tier B 纯 Cycles Style E F1+F3 1080p 原片（1920×1080）", sha: "1920×1080 确定性 16 spp seed=0" }},
  s1c720:  {{ src: P + "media/dyson_stills/h8b_shot1_tierC_controlledF2_720p.png", cap: "Shot 1 恒星系远景 · Tier C 受控局部 F2 720p 无字版（1280×720）", sha: "SHA-256: {a2c['outputs']['shot1_tierC_720p']['sha256'][:16]}… ｜ {a2c['outputs']['shot1_tierC_720p']['bytes']:,} B" }},
  s1b720:  {{ src: P + "media/dyson_stills/h8b_shot1_tierB_720p.png", cap: "Shot 1 恒星系远景 · Tier B 纯 Cycles Style E F1+F3 720p（1280×720）", sha: "1280×720 确定性 16 spp seed=0" }},
  s2c720:  {{ src: P + "media/dyson_stills/h8b_shot2_tierC_controlledF2_720p.png", cap: "Shot 2 英雄扇区近景 · Tier C 受控局部 F2 720p 无字版（1280×720）", sha: "SHA-256: {a2c['outputs']['shot2_tierC_720p']['sha256'][:16]}… ｜ {a2c['outputs']['shot2_tierC_720p']['bytes']:,} B" }},
  s2b720:  {{ src: P + "media/dyson_stills/h8b_shot2_tierB_720p.png", cap: "Shot 2 英雄扇区近景 · Tier B 纯 Cycles Style E F1+F3 720p（1280×720）", sha: "1280×720 确定性 16 spp seed=0" }}
}};

let curRate = 1.0, dualMode = false, curFrame = 42, autoTimer = null;

function switchVideo(k) {{
  const v = document.getElementById('main-video');
  const t = v.currentTime || 0;
  const wasPlaying = !v.paused;
  v.src = VIDEOS[k].src;
  v.playbackRate = curRate;
  v.onloadedmetadata = () => {{ v.currentTime = Math.min(t, v.duration || t); if (wasPlaying) v.play().catch(()=>{{}}); }};
  document.getElementById('video-label').textContent = VIDEOS[k].label;
  document.getElementById('video-meta').textContent = VIDEOS[k].meta;
  ['O0','O1','O2'].forEach(id => document.getElementById('btn-v-' + id).classList.toggle('active', id === k));
}}
function toggleDualVideo() {{
  dualMode = !dualMode;
  document.getElementById('single-video-wrap').style.display = dualMode ? 'none' : 'block';
  document.getElementById('dual-video-wrap').classList.toggle('hidden', !dualMode);
  document.getElementById('btn-v-dual').classList.toggle('active', dualMode);
  if (dualMode) {{
    const v1 = document.getElementById('dual-v1'), v2 = document.getElementById('dual-v2');
    v1.currentTime = 0; v2.currentTime = 0;
    v1.playbackRate = curRate; v2.playbackRate = curRate;
    v1.play().catch(()=>{{}}); v2.play().catch(()=>{{}});
  }}
}}
function toggleRate() {{
  curRate = curRate === 1.0 ? 0.5 : 1.0;
  document.getElementById('btn-v-rate').textContent = '播放倍速: ' + curRate.toFixed(1) + 'x';
  ['main-video','dual-v1','dual-v2'].forEach(id => {{ const el = document.getElementById(id); if (el) el.playbackRate = curRate; }});
}}
function setFrame(f) {{
  curFrame = f;
  const tag = 'f0' + f;
  ['O0','O1','O2'].forEach(k => {{
    document.getElementById('crop-' + k).src = P + 'media/orbit_crops/crop1to1_' + tag + '_' + k + '.png';
  }});
  document.querySelectorAll('.fnum').forEach(el => el.textContent = tag);
  for (let i = 40; i <= 45; i++) document.getElementById('btn-f-' + i).classList.toggle('active', i === f);
}}
function stepFrame(d) {{
  let nf = curFrame + d;
  if (nf > 45) nf = 40;
  if (nf < 40) nf = 45;
  setFrame(nf);
}}
function toggleAutoStep() {{
  const btn = document.getElementById('btn-auto');
  if (autoTimer) {{ clearInterval(autoTimer); autoTimer = null; btn.classList.remove('active'); }}
  else {{ autoTimer = setInterval(() => stepFrame(1), 250); btn.classList.add('active'); }}
}}
function switchStill(k) {{
  const s = STILLS[k];
  document.getElementById('still-img').src = s.src;
  document.getElementById('still-cap').textContent = s.cap;
  document.getElementById('still-sha').textContent = s.sha;
  Object.keys(STILLS).forEach(id => document.getElementById('btn-s-' + id).classList.toggle('active', id === k));
}}
function openLightbox(src, cap) {{
  document.getElementById('lb-img').src = src;
  document.getElementById('lb-cap').textContent = cap + '（点击任意处或按 Esc 关闭）';
  document.getElementById('lightbox').classList.add('open');
}}
function closeLightbox() {{ document.getElementById('lightbox').classList.remove('open'); }}
document.addEventListener('keydown', e => {{ if (e.key === 'Escape') closeLightbox(); }});
</script>
</body>
</html>
"""
    return html


def main():
    t0 = time.perf_counter()
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp-dir", required=True)
    ap.add_argument("--verdict-title", required=True)
    ap.add_argument("--verdict-summary", required=True)
    args = ap.parse_args()

    exp_dir = Path(args.exp_dir).resolve()
    ex_dir = exp_dir / "exchange" / "dyson_h8b_v1"
    if ex_dir.exists():
        shutil.rmtree(ex_dir)
    ex_dir.mkdir(parents=True, exist_ok=True)

    # Load verified audits
    a1 = json.loads((exp_dir / "data" / "h8b_step1_h6b_fix_audit.json").read_text(encoding="utf-8"))
    a2 = json.loads((exp_dir / "data" / "h8b_step2_scene_build_audit.json").read_text(encoding="utf-8"))
    a2c = json.loads((exp_dir / "data" / "h8b_step2c_tierC_controlled_f2_audit.json").read_text(encoding="utf-8"))
    a4 = json.loads((exp_dir / "data" / "h8b_step4_t9_antiflicker_audit.json").read_text(encoding="utf-8"))

    # Copy standalone offline review assets into exchange/dyson_h8b_v1/
    copy_file(exp_dir / "h6b_shot2_fix" / "h6b_shot2_tierC_localEdit_deckUp8m_fixed_720p.png",
              ex_dir / "media" / "h6b_shot2_fix" / "h6b_shot2_tierC_localEdit_deckUp8m_fixed_720p.png")

    for fn in (
        "h8b_shot1_tierB_720p.png",
        "h8b_shot1_tierB_1080p.png",
        "h8b_shot1_tierC_controlledF2_720p.png",
        "h8b_shot1_tierC_controlledF2_1080p.png",
        "h8b_shot2_tierB_720p.png",
        "h8b_shot2_tierC_controlledF2_720p.png",
    ):
        copy_file(exp_dir / "dyson_stills" / fn, ex_dir / "media" / "dyson_stills" / fn)

    copy_file(exp_dir / "dyson_orbit_96f" / "h8b_shot2_star_space_plate_720p.png",
              ex_dir / "media" / "orbit_crops" / "h8b_shot2_star_space_plate_720p.png")

    for p_crop in sorted((exp_dir / "dyson_orbit_96f" / "key_stills").glob("*.png")):
        copy_file(p_crop, ex_dir / "media" / "orbit_crops" / p_crop.name)

    for p_mp4 in sorted((exp_dir / "movies").glob("*.mp4")):
        copy_file(p_mp4, ex_dir / "movies" / p_mp4.name)

    for p_brd in sorted((exp_dir / "qa" / "boards").glob("*.png")):
        copy_file(p_brd, ex_dir / "boards" / p_brd.name)

    for p_json in sorted((exp_dir / "data").glob("*.json")):
        copy_file(p_json, ex_dir / "data" / p_json.name)

    copy_file(exp_dir / "h8b_dyson_spec.json", ex_dir / "h8b_dyson_spec.json")
    for doc_name in ("REPORT.md", "HANDOFF.md"):
        dp = exp_dir / doc_name
        if dp.exists():
            copy_file(dp, ex_dir / doc_name)

    # Write standalone offline review_page.html (inside exchange/dyson_h8b_v1/) AND exp_dyson_h8b/index.html
    (ex_dir / "review_page.html").write_text(
        build_review_html(a1, a2, a2c, a4, args.verdict_title, args.verdict_summary, rel_prefix=""),
        encoding="utf-8",
    )
    (exp_dir / "index.html").write_text(
        build_review_html(a1, a2, a2c, a4, args.verdict_title, args.verdict_summary, rel_prefix="exchange/dyson_h8b_v1/"),
        encoding="utf-8",
    )

    # Clean any *.blend1 backup files inside exp_dyson_h8b/
    for bk in exp_dir.rglob("*.blend1"):
        bk.unlink()

    # Scan for forbidden host-path leaks across all text files in exp_dyson_h8b (excluding cache/scratch)
    leaks = []
    text_exts = {".py", ".json", ".md", ".html", ".txt", ".gitignore"}
    for fp in sorted(exp_dir.rglob("*")):
        if not fp.is_file():
            continue
        rel = fp.relative_to(exp_dir).as_posix()
        if rel.startswith(("cache/", "scratch/", "dyson_orbit_96f/raw_exr/", "dyson_orbit_96f/O0_", "dyson_orbit_96f/O1_", "dyson_orbit_96f/O2_")):
            continue
        if fp.suffix.lower() in text_exts:
            txt = fp.read_text(encoding="utf-8", errors="ignore")
            tok_a = "/ho" + "me/" + "anti" + "gravity"
            tok_b = "/Us" + "ers/"
            if tok_a in txt or tok_b in txt:
                leaks.append(rel)
    assert not leaks, f"Host path leak detected in: {leaks}"

    # Build self-excluded freeze.json inside exchange/dyson_h8b_v1/freeze.json
    # Lists every frozen deliverable in exchange/dyson_h8b_v1/ + key editable sources in exp_dyson_h8b/!
    purpose_map = {
        "review_page.html": "Standalone offline interactive review portal (can be opened from any clean copy of exchange/dyson_h8b_v1/)",
        "REPORT.md": "Chinese technical & visual review report (conclusions, kept/dropped, O0/O1/O2 T9 verdict, H6b Shot 2 fix)",
        "HANDOFF.md": "Chinese handoff & reproduction guide distinguishing standalone offline review vs upstream-restored regeneration",
        "h8b_dyson_spec.json": "Shared Dyson Swarm coordinate system, 4 orbital bands, Style E palette, and O0/O1/O2 parameters",
    }

    exchange_files = []
    total_ex_bytes = 0
    for fp in sorted(ex_dir.rglob("*")):
        if not fp.is_file() or fp.name == "freeze.json":
            continue
        rel = fp.relative_to(ex_dir).as_posix()
        sz = fp.stat().st_size
        total_ex_bytes += sz
        purpose = purpose_map.get(rel, "")
        if not purpose:
            if rel.startswith("movies/"):
                purpose = "Unmarked 720p24 (96f, 4.00 s) Shot 2 sector orbit MP4, PyAV-verified"
            elif rel.startswith("boards/"):
                purpose = "High-resolution 1:1 visual & quantitative QA verification board"
            elif rel.startswith("media/h6b_shot2_fix/"):
                purpose = "Task 1 drop-in fixed H6b Shot 2 +8.0 m deck-up Tier C unmarked 720p PNG for H5d/H5e hot-swap"
            elif rel.startswith("media/dyson_stills/"):
                purpose = "Task 2 Dyson Swarm Style E dual-camera unmarked still (Tier B / Tier C / 1080p master)"
            elif rel.startswith("media/orbit_crops/"):
                purpose = "Shot 2 frozen static star+space plate or f040..f045 1:1 thin-strut temporal slice still"
            elif rel.startswith("data/"):
                purpose = "Structured JSON quantitative measurement & gate audit record"
        exchange_files.append({
            "rel_path": rel,
            "purpose": purpose,
            "bytes": sz,
            "sha256": sha256_file(fp),
        })

    editable_sources = []
    for rel_src, desc in [
        ("assets/scenes/h8b_dyson_swarm_styleE.blend", "Editable Blender 4.0.2 Cycles Style E Dyson Swarm scene (4,299 instanced sails, packed F3 brush, 2 locked cameras)"),
        ("h6b_shot2_fix/h6b_shot2_tierC_localEdit_deckUp8m_fixed_720p.png", "Primary Task 1 hot-swap deliverable at exp_dyson_h8b/h6b_shot2_fix/"),
        ("tools/step1_fix_h6b_shot2_deck_up8m.py", "Task 1 H6b Shot 2 +8.0 m deck-up surgical fix & 3-gate verifier"),
        ("tools/step2_build_dyson_swarm_scene.py", "Task 2 parametric Style E Dyson Swarm Blender scene builder"),
        ("tools/step2b_render_stills_tierB.py", "Task 2 Shot 1 (720p/1080p) & Shot 2 (720p) Tier B + static plate + mask renderer"),
        ("tools/step2c_build_tierC_controlled_f2.py", "Task 2 geometry-locked Controlled Local F2 Tier C fusion & board 02 builder"),
        ("tools/step3_render_shot2_96f_O0_O1.py", "Task 2 96f Shot 2 O0/O1 + native 4-channel Depth/IndexOB/Vector EXR renderer"),
        ("tools/step4_t9_stabilize_and_quantify.py", "Task 2 T9 bidirectional Depth/ID/Vector stabilization (O2), 96f audit, MP4 encoder & boards 03/04"),
        ("tools/step5_package_and_review_portal.py", "Offline handoff packager, interactive portal builder & freeze.json generator"),
        ("index.html", "Root entry page inside exp_dyson_h8b/ redirecting/embedding the interactive review portal"),
    ]:
        sp = exp_dir / rel_src
        if sp.exists():
            editable_sources.append({
                "rel_path_from_exp_dyson_h8b": rel_src,
                "purpose": desc,
                "bytes": sp.stat().st_size,
                "sha256": sha256_file(sp),
            })

    freeze = {
        "schema": "starfire.h8b.freeze_manifest.v1",
        "self_excluded": True,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "experiment_id": "exp_dyson_h8b",
        "handoff_dir_rel": "exp_dyson_h8b/exchange/dyson_h8b_v1",
        "branch": "exp/dyson-h8b",
        "parent_commit": "587c8df6a4baff3595868e462d60ae3bd49516cf",
        "fixed_upstream_inputs": [
            {
                "name": "exp_elevator_h6b (read-only tree inheritance)",
                "commit": "3fce90cf9d2f3808a019e871b4387d2a8e50a96b",
                "inherited_via_parent": "587c8df6a4baff3595868e462d60ae3bd49516cf",
                "used_files": [
                    "exp_elevator_h6b/deliverables/frames/h6b_shot2_tierB_localEdit_deckUp8m_720p.png",
                    "exp_elevator_h6b/deliverables/frames/h6b_shot2_tierC_controlledF2_720p.png",
                    "exp_elevator_h6b/deliverables/frames/h6b_shot2_tierC_localEdit_deckUp8m_720p.png",
                    "exp_elevator_h6b/deliverables/passes/shot2_720p_facility_rgba.png",
                    "exp_elevator_h6b/deliverables/passes/shot2_720p_localEdit_facility_rgba.png",
                ],
            },
            {
                "name": "exp_elevator_h4 f3_impasto_brush_512.png (read-only recovery + packed inside .blend)",
                "commit": "d9bd17eeecd9cb7d17a48611d119a113ccb64d72",
                "rel_path": "exp_elevator_h4/assets/f3_impasto_brush_512.png",
                "sha256": "0889ebdfa0c6913a058a253856e5d82bb7d0f477a5453b567f88939d30683abe",
                "restore_command": "git show d9bd17eeecd9cb7d17a48611d119a113ccb64d72:exp_elevator_h4/assets/f3_impasto_brush_512.png > exp_dyson_h8b/cache/f3_impasto_brush_512.png",
            },
            {
                "name": "exp_elevator_h7 temporal stability audit methodology",
                "commit": "587c8df6a4baff3595868e462d60ae3bd49516cf",
            },
        ],
        "coordinate_frame_and_color_conventions": {
            "shared_dyson_coords": {"star_center_xyz": [0.0, 0.0, 0.0], "R_star": 1.0, "R_swarm": 3.2, "longitude_sectors": 12},
            "shot2_orbit_timing": {"fps": 24, "frames": 96, "frame_range": [0, 95], "duration_sec": 4.0},
            "color_management": "Blender 4.0.2 Filmic / Medium High Contrast -> 8-bit sRGB PNG & yuv420p CRF 18 H.264 MP4; 32-bit float linear Multilayer EXR for Depth/IndexOB/Vector",
            "cycles_vector_sign_empirically_verified": a4["vector_sign_calibration"],
        },
        "entrypoints": {
            "standalone_offline_review": "exchange/dyson_h8b_v1/review_page.html (runs directly in any browser from an isolated copy of exchange/dyson_h8b_v1/, zero upstream restore required)",
            "repo_root_review": "exp_dyson_h8b/index.html",
            "upstream_dependent_regeneration": "Requires exp_elevator_h6b/ (present on branch) + restoring exp_dyson_h8b/cache/f3_impasto_brush_512.png via git show (or using texture already packed inside h8b_dyson_swarm_styleE.blend)",
        },
        "summary_counts": {
            "exchange_file_count_excl_freeze": len(exchange_files),
            "exchange_total_bytes_excl_freeze": total_ex_bytes,
            "host_path_leaks": 0,
        },
        "exchange_files": exchange_files,
        "editable_sources_in_exp_dyson_h8b": editable_sources,
    }

    freeze_path = ex_dir / "freeze.json"
    freeze_path.write_text(json.dumps(freeze, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    freeze_sha = sha256_file(freeze_path)
    freeze_bytes = freeze_path.stat().st_size

    print("=== H8B STEP 5 PACKAGE & FREEZE COMPLETE ===")
    print(json.dumps({
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "exchange_file_count": len(exchange_files),
        "exchange_total_bytes": total_ex_bytes,
        "freeze_json_bytes": freeze_bytes,
        "freeze_json_sha256": freeze_sha,
        "host_path_leaks": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
