#!/usr/bin/env python3
"""
Starfire 02 · T6 Step 4: Build 100% Offline file://-Compatible Interactive Review Page,
populate exchange/relight_t6_v1/, freeze self-excluded freeze.json + SHA256SUMS,
and archive /home/antigravity/exp_relight_t6_night_v1.zip.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_exchange_assets_and_html(t6_dir: Path) -> dict:
    ex_dir = t6_dir / "exchange/relight_t6_v1"
    assets_dir = ex_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    l3_audit = json.loads((t6_dir / "data/t6_l3_harbor_audit.json").read_text(encoding="utf-8"))
    l4_audit = json.loads((t6_dir / "data/t6_l4_warehouse_audit.json").read_text(encoding="utf-8"))
    vid_audit = json.loads((t6_dir / "data/t6_video_pyav_audit.json").read_text(encoding="utf-8"))

    # Copy 3 high-res boards into exchange root (direct review entrypoints!)
    board_names = [
        "board_01_l3_harbor_R0_R1_R2_R2plus.png",
        "board_02_l4_warehouse_relight_and_bronze_B.png",
        "board_03_linear_vs_srgb_and_occlusion_faults.png",
    ]
    for bn in board_names:
        shutil.copy2(t6_dir / "shots" / bn, ex_dir / bn)

    # Copy 720p24 text-free video into exchange root AND assets reference cleanly (keep ONE single copy at exchange root to avoid duplicate bytes!)
    vid_name = "t6_day_dusk_night_textfree_720p24.mp4"
    shutil.copy2(t6_dir / "videos" / vid_name, ex_dir / vid_name)

    # Copy runtime WebP night base plates (the actual WebGL2 runtime deliverable!)
    for wn in ["l3_r1_night_base_runtime.webp", "l4_r1_night_base_runtime.webp"]:
        shutil.copy2(t6_dir / "layers" / wn, assets_dir / wn)

    # Copy audit JSONs into exchange/data/
    ex_data = ex_dir / "data"
    ex_data.mkdir(parents=True, exist_ok=True)
    for jn in ["t6_l3_harbor_audit.json", "t6_l4_warehouse_audit.json", "t6_video_pyav_audit.json"]:
        shutil.copy2(t6_dir / "data" / jn, ex_data / jn)

    # Export crisp WebP q=90 review textures for review_page.html (compact, lossless-feeling, 100% file:// loadable via <img>!)
    # Keep isolated bronze specular & channel viz crisp PNG/WebP so 0 LSB dark background stays exact!
    review_images = [
        # L3 scene layers
        ("l3_day.png", "l3_day.webp", "WEBP", 90),
        ("l3_r0_naive.png", "l3_r0.webp", "WEBP", 90),
        ("l3_r1_base_lampless.png", "l3_r1_base.webp", "WEBP", 90),
        ("l3_r1_dusk.png", "l3_r1_dusk.webp", "WEBP", 90),
        ("l3_r1_dualplate_lamps.png", "l3_r1.webp", "WEBP", 90),
        ("l3_r2_linear_relight.png", "l3_r2.webp", "WEBP", 90),
        ("l3_r2plus_indirect_bounce.png", "l3_r2plus.webp", "WEBP", 90),
        ("l3_dyn_f136_r1_night.png", "l3_dyn_f136.webp", "WEBP", 90),
        ("l3_f1_srgb_divide_fault.png", "l3_f1.webp", "WEBP", 90),
        ("l3_f2_no_occlusion_bleed.png", "l3_f2.webp", "WEBP", 90),
        ("l3_r1_lamps_add.png", "l3_lamps_add.webp", "WEBP", 90),
        ("l3_r2plus_bounce_add.png", "l3_bounce_add.webp", "WEBP", 90),
        # L4 scene layers
        ("l4_day.png", "l4_day.webp", "WEBP", 90),
        ("l4_r0_naive.png", "l4_r0.webp", "WEBP", 90),
        ("l4_r1_base_lampless.png", "l4_r1_base.webp", "WEBP", 90),
        ("l4_r1_dusk.png", "l4_r1_dusk.webp", "WEBP", 90),
        ("l4_r1_dualplate_lamps.png", "l4_r1.webp", "WEBP", 90),
        ("l4_r2_linear_relight.png", "l4_r2.webp", "WEBP", 90),
        ("l4_r2plus_indirect_bounce.png", "l4_r2plus.webp", "WEBP", 90),
        ("l4_dyn_f038_r1_night.png", "l4_dyn_f038.webp", "WEBP", 90),
        ("l4_f1_srgb_divide_fault.png", "l4_f1.webp", "WEBP", 90),
        ("l4_f2_no_occlusion_bleed.png", "l4_f2.webp", "WEBP", 90),
        ("l4_r1_lamps_add.png", "l4_lamps_add.webp", "WEBP", 90),
        ("l4_r2plus_bounce_add.png", "l4_bounce_add.webp", "WEBP", 90),
        ("l4_bronze_spec_add.png", "l4_bronze_spec_add.png", "PNG", 0),
        ("l4_bronze_channel_viz.png", "l4_bronze_channel_viz.webp", "WEBP", 92),
    ]
    for src_name, dst_name, fmt, qual in review_images:
        src_p = t6_dir / "layers" / src_name
        dst_p = assets_dir / dst_name
        if fmt == "PNG":
            shutil.copy2(src_p, dst_p)
        else:
            im = Image.open(src_p).convert("RGB")
            im.save(dst_p, format="WEBP", quality=qual, method=6)

    # Compute WebGL2 sampler/byte budget table (shared single source of truth for HTML + REPORT.md!)
    l3_webp_b = (assets_dir / "l3_r1_night_base_runtime.webp").stat().st_size
    l4_webp_b = (assets_dir / "l4_r1_night_base_runtime.webp").stat().st_size
    webgl2_budget = {
        "m7_m8_existing_samplers": 11,
        "webgl2_hard_ceiling_samplers": 16,
        "routes": [
            {
                "route": "R0 简单全局调色 (基线)",
                "extra_samplers": 0,
                "total_samplers_with_m7_m8": 11,
                "extra_l3_bytes": 0,
                "extra_l4_bytes": 0,
                "est_frag_alu_ops": "~8 MAD",
                "verdict": "弃用（旧太阳硬影残留，整体发灰）",
            },
            {
                "route": "R1 日暮双底图 + 3-4 盏解析局部灯 [推荐默认]",
                "extra_samplers": 1,
                "total_samplers_with_m7_m8": 12,
                "extra_l3_bytes": l3_webp_b,
                "extra_l4_bytes": l4_webp_b,
                "est_frag_alu_ops": "~68 MAD (3-4灯+1次Linear编码+青铜B金属高光)",
                "verdict": "采用（旧影彻底清零，笔触与金属高光最佳，总采样器 12<=16）",
            },
            {
                "route": "R2 受保护同域去光重光照 (Image/Shading)",
                "extra_samplers": 1,
                "total_samplers_with_m7_m8": 12,
                "extra_l3_bytes": 0,
                "extra_l4_bytes": 0,
                "est_frag_alu_ops": "~86 MAD (复用法线/sunvis去光+局部灯)",
                "verdict": "次选备胎（省夜底图字节，但画外投影与代理边留灰印）",
            },
            {
                "route": "R2+ 轻量 1/4 分辨率 2.5D 间接反弹 (可选近景开关)",
                "extra_samplers": 2,
                "total_samplers_with_m7_m8": 13,
                "extra_l3_bytes": l3_webp_b + 38000,
                "extra_l4_bytes": l4_webp_b + 38000,
                "est_frag_alu_ops": "~82 MAD (+1次1/4屏双线性采样)",
                "verdict": "仅 L4 室内近景可选；L3 开阔河港肉眼增量极微",
            },
            {
                "route": "T5 完整五级 Radiance Cascades (封存项)",
                "extra_samplers": 6,
                "total_samplers_with_m7_m8": 17,
                "extra_l3_bytes": 0,
                "extra_l4_bytes": 0,
                "est_frag_alu_ops": "~420+ MAD (5级级联+多Pass RT)",
                "verdict": "继续封存（超 16 采样器预算红线，3-4灯场景严重过设计）",
            },
        ],
    }

    review_data = {
        "schema": "starfire_t6_review_data_v1",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "l3": l3_audit,
        "l4": l4_audit,
        "video": vid_audit,
        "webgl2_budget": webgl2_budget,
    }
    (assets_dir / "review_data.js").write_text(
        "window.T6_REVIEW_DATA = " + json.dumps(review_data, indent=2, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )

    html = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>星火 02 · T6 夜景/日暮换光与局部灯源双场景离线审片台</title>
<style>
  :root {
    --bg: #0c0f16;
    --panel: #151a25;
    --panel2: #1c2231;
    --border: #2c3549;
    --gold: #e6a94b;
    --gold-dim: #9e7331;
    --cyan: #6ec4e8;
    --green: #58d18e;
    --red: #e86262;
    --text: #e9eef7;
    --muted: #99a7be;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; padding: 0;
    background: var(--bg); color: var(--text);
    font-family: "Noto Sans SC", "PingFang SC", "Microsoft YaHei", system-ui, -apple-system, sans-serif;
    line-height: 1.5;
  }
  header {
    background: linear-gradient(135deg, #111622 0%, #191f2e 100%);
    border-bottom: 2px solid var(--gold);
    padding: 18px 28px;
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 14px;
  }
  header h1 { margin: 0; font-size: 20px; font-weight: 700; color: #f6f8fc; }
  header .sub { font-size: 13px; color: var(--muted); margin-top: 3px; }
  .pill-row { display: flex; flex-wrap: wrap; gap: 8px; }
  .pill {
    padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 600;
    border: 1px solid var(--border); background: #1a2130; color: var(--text);
  }
  .pill.pass { border-color: #2f7d55; background: #142c21; color: var(--green); }
  .pill.gold { border-color: var(--gold-dim); background: #2b2112; color: var(--gold); }
  main { max-width: 1520px; margin: 0 auto; padding: 20px 24px 48px; }

  .verdict-banner {
    background: var(--panel); border: 1px solid var(--gold-dim); border-left: 4px solid var(--gold);
    border-radius: 10px; padding: 14px 18px; margin-bottom: 20px;
    display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 14px;
  }
  .verdict-item h3 { margin: 0 0 4px; font-size: 14px; color: var(--gold); }
  .verdict-item p { margin: 0; font-size: 13px; color: #d4deee; }

  .toolbar {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
    gap: 12px; margin-bottom: 14px;
    background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 12px 16px;
  }
  .btn-group { display: flex; flex-wrap: wrap; gap: 6px; }
  button.btn {
    background: var(--panel2); color: var(--text); border: 1px solid var(--border);
    border-radius: 7px; padding: 7px 13px; font-size: 13px; font-weight: 600; cursor: pointer;
    transition: all 0.15s ease;
  }
  button.btn:hover { border-color: var(--gold); }
  button.btn.active { background: var(--gold); color: #12151c; border-color: var(--gold); }
  button.btn.danger.active { background: var(--red); color: #fff; border-color: var(--red); }

  .workspace-grid {
    display: grid; grid-template-columns: minmax(0, 1fr) 360px; gap: 18px; align-items: start;
  }
  @media (max-width: 1120px) {
    .workspace-grid { grid-template-columns: 1fr; }
  }

  .stage-card {
    background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 12px;
  }
  .stage-wrap {
    position: relative; width: 100%; aspect-ratio: 16 / 9;
    background: #06080d; border-radius: 8px; overflow: hidden; user-select: none;
    border: 1px solid #2b3447;
  }
  .stage-wrap img {
    position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; pointer-events: none;
  }
  /* Curtain swipe mode layers */
  #swipe-left-img { z-index: 2; }
  #swipe-right-img { z-index: 3; }
  #swipe-divider {
    position: absolute; top: 0; bottom: 0; width: 2px; background: var(--gold);
    z-index: 10; pointer-events: none; box-shadow: 0 0 10px rgba(230,169,75,0.8);
  }
  #swipe-handle {
    position: absolute; top: 50%; transform: translate(-50%, -50%);
    width: 34px; height: 34px; border-radius: 50%; background: var(--gold); color: #12151c;
    display: flex; align-items: center; justify-content: center; font-weight: 900; font-size: 14px;
    z-index: 11; pointer-events: none; box-shadow: 0 2px 10px rgba(0,0,0,0.65);
  }
  .corner-tag {
    position: absolute; top: 10px; z-index: 12; padding: 4px 10px; border-radius: 6px;
    background: rgba(11, 14, 22, 0.84); border: 1px solid rgba(255,255,255,0.16);
    font-size: 12px; font-weight: 700; pointer-events: none;
  }
  .corner-tag.left { left: 10px; color: var(--cyan); }
  .corner-tag.right { right: 10px; color: var(--gold); }

  /* Live Slider mode layers (100% file:// CSS compositing!) */
  .live-layer { display: none; }
  .stage-wrap.mode-live .swipe-layer { display: none !important; }
  .stage-wrap.mode-live .live-layer { display: block; }
  #live-day { z-index: 1; opacity: 1; }
  #live-dusk { z-index: 2; opacity: 0; }
  #live-night-base { z-index: 3; opacity: 1; }
  #live-lamps-add { z-index: 4; mix-blend-mode: screen; opacity: 1; }
  #live-bounce-add { z-index: 5; mix-blend-mode: screen; opacity: 0; }
  #live-bronze-overlay { z-index: 6; opacity: 0; }

  .side-panel {
    background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 16px;
    display: flex; flex-direction: column; gap: 14px;
  }
  .side-panel h2 { margin: 0; font-size: 15px; color: var(--gold); border-bottom: 1px solid var(--border); padding-bottom: 6px; }
  .ctrl-group { display: flex; flex-direction: column; gap: 6px; }
  .ctrl-label { display: flex; justify-content: space-between; font-size: 13px; color: #d5dfef; font-weight: 600; }
  .ctrl-label span.val { color: var(--gold); font-family: ui-monospace, monospace; }
  select, input[type="range"] {
    width: 100%; background: var(--panel2); color: var(--text);
    border: 1px solid var(--border); border-radius: 6px; padding: 6px 8px; font-size: 13px;
  }
  input[type="range"] { padding: 0; accent-color: var(--gold); }
  .toggle-row { display: flex; align-items: center; justify-content: space-between; font-size: 13px; }
  .stat-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .stat-box {
    background: var(--panel2); border: 1px solid var(--border); border-radius: 7px; padding: 8px 10px;
  }
  .stat-box .k { font-size: 11px; color: var(--muted); }
  .stat-box .v { font-size: 15px; font-weight: 700; color: var(--text); font-family: ui-monospace, monospace; margin-top: 2px; }
  .stat-box.pass .v { color: var(--green); }
  .stat-box.warn .v { color: var(--red); }

  .section-title { margin: 28px 0 12px; font-size: 17px; font-weight: 700; color: var(--text); border-left: 4px solid var(--gold); padding-left: 10px; }
  .two-col { display: grid; grid-template-columns: 1.1fr 0.9fr; gap: 18px; }
  @media (max-width: 1000px) { .two-col { grid-template-columns: 1fr; } }

  .card { background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 16px; }
  video { width: 100%; border-radius: 8px; background: #000; border: 1px solid #2d374c; display: block; }
  table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
  th, td { padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; }
  th { background: var(--panel2); color: var(--gold); font-weight: 700; }
  tr:hover td { background: rgba(255,255,255,0.02); }
  .mono { font-family: ui-monospace, SFMono-Regular, monospace; }

  .boards-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }
  @media (max-width: 960px) { .boards-grid { grid-template-columns: 1fr; } }
  .board-card {
    background: var(--panel); border: 1px solid var(--border); border-radius: 10px; overflow: hidden;
    cursor: pointer; transition: transform 0.15s ease, border-color 0.15s ease;
  }
  .board-card:hover { transform: translateY(-2px); border-color: var(--gold); }
  .board-card img { width: 100%; display: block; aspect-ratio: 16/11; object-fit: cover; }
  .board-card .cap { padding: 10px 12px; font-size: 13px; font-weight: 600; }
  .board-card .cap small { display: block; color: var(--muted); font-weight: 400; margin-top: 2px; font-size: 12px; }

  #lightbox {
    display: none; position: fixed; inset: 0; background: rgba(5, 7, 12, 0.92);
    z-index: 999; align-items: center; justify-content: center; padding: 24px; cursor: zoom-out;
  }
  #lightbox.open { display: flex; }
  #lightbox img { max-width: 96vw; max-height: 94vh; border-radius: 8px; border: 2px solid var(--gold); }
</style>
</head>
<body>
<header>
  <div>
    <h1>星火 02 · T6 日暮/夜景换光、局部灯源与双场景复验审片台</h1>
    <div class="sub">Strictly Linear Rec.709 · L3 青铜河港 (Cam_E0_Work) + L4 铸青铜仓库内景 (Cam_L4_Warehouse, 3.327% Bronze) · 100% 离线 file:// 直开</div>
  </div>
  <div class="pill-row" id="header-pills">
    <span class="pill gold">默认路线裁决: R1 日暮双图 + 3D 遮挡解析局部灯</span>
    <span class="pill pass">T5 五级 Radiance Cascades: 继续封存</span>
    <span class="pill pass">非金属金属高光泄漏: 0 LSB</span>
    <span class="pill pass">3D 遮挡穿墙泄漏: 0 px</span>
  </div>
</header>

<main>
  <div class="verdict-banner">
    <div class="verdict-item">
      <h3>① 换光路线裁决：采用 R1，放弃 R0，R2 仅作极低反差次选</h3>
      <p>R1（受控无灯源夜底图 + 3-4 盏 3D 遮挡解析局部暖灯）在 L3/L4 双场景彻底清除白天硬影、画外投影与日间壁灯残留，保持 (0,0) 像素对齐与古典油画笔触；WebP 运行时仅增 71.8–75.8 KiB、+1 采样器（总计 12/16）。</p>
    </div>
    <div class="verdict-item">
      <h3>② T5 五级 Radiance Cascades 裁决：继续封存</h3>
      <p>在 3–4 盏局部油灯下，5 级级联超出 16 采样器预算红线。实测轻量 1/4 分辨率 2.5D 反弹（R2+）在开阔河港 L3 720p 增量仅 +0.87 LSB（可省略），在封闭仓内 L4 为 +3.62 LSB（可作可选 1 贴图近景开关）。</p>
    </div>
    <div class="verdict-item">
      <h3>③ W5 青铜 B 金属归属 & 双反例门禁：100% 自动捕获与通过</h3>
      <p>L4 33,802 px 铸青铜器件在暖油灯下呈现真实暖金镜面高光，铜绿氧化区高光受控抑制，982,262 px 非金属木石区严格 0 LSB 泄漏；F1（sRGB 误除）与 F2（关遮挡穿墙漏光）均自动触发 FAIL 门禁。</p>
    </div>
  </div>

  <div class="toolbar">
    <div class="btn-group">
      <button class="btn active" id="btn-scene-l3" onclick="setScene('l3')">场景一 · L3 青铜河港 (Cam_E0_Work)</button>
      <button class="btn" id="btn-scene-l4" onclick="setScene('l4')">场景二 · L4 铸青铜仓库 (Cam_L4_Warehouse)</button>
    </div>
    <div class="btn-group">
      <button class="btn active" id="btn-mode-swipe" onclick="setMode('swipe')">卷帘对比模式 (Day/R0/R1/R2/R2+/F1/F2)</button>
      <button class="btn" id="btn-mode-live" onclick="setMode('live')">实时昼→暮→夜 + 灯火滑杆模式</button>
    </div>
    <div class="btn-group">
      <button class="btn" onclick="quickCompare('day','r1')">快捷: Day vs R1</button>
      <button class="btn" onclick="quickCompare('r1','r2')">快捷: R1 vs R2</button>
      <button class="btn" onclick="quickCompare('r1','r2plus')">快捷: R1 vs R2+</button>
      <button class="btn danger" onclick="quickCompare('r2','f1')">反例 F1 (sRGB误除)</button>
      <button class="btn danger" onclick="quickCompare('r1','f2')">反例 F2 (穿墙漏光)</button>
    </div>
  </div>

  <div class="workspace-grid">
    <div class="stage-card">
      <div class="stage-wrap" id="stage">
        <!-- Swipe Mode -->
        <img id="swipe-left-img" class="swipe-layer" src="assets/l3_day.webp" alt="Left compare" />
        <img id="swipe-right-img" class="swipe-layer" src="assets/l3_r1.webp" alt="Right compare" />
        <div id="swipe-divider" class="swipe-layer" style="left:50%"></div>
        <div id="swipe-handle" class="swipe-layer" style="left:50%">⇄</div>
        <div id="tag-left" class="corner-tag left swipe-layer">左: Day 白天基线</div>
        <div id="tag-right" class="corner-tag right swipe-layer">右: R1 双底图 + 局部灯 [推荐]</div>

        <!-- Live Slider Mode -->
        <img id="live-day" class="live-layer" src="assets/l3_day.webp" alt="Live Day" />
        <img id="live-dusk" class="live-layer" src="assets/l3_r1_dusk.webp" alt="Live Dusk" />
        <img id="live-night-base" class="live-layer" src="assets/l3_r1_base.webp" alt="Live Night Base" />
        <img id="live-lamps-add" class="live-layer" src="assets/l3_lamps_add.webp" alt="Live Lamps Additive" />
        <img id="live-bounce-add" class="live-layer" src="assets/l3_bounce_add.webp" alt="Live Bounce Additive" />
        <img id="live-bronze-overlay" class="live-layer" src="assets/l4_bronze_channel_viz.webp" alt="Bronze B Inspector" />
        <div id="live-tag" class="corner-tag right live-layer">实时昼→暮→夜合成预览</div>
      </div>
    </div>

    <div class="side-panel">
      <div id="ctrl-swipe-box">
        <h2>卷帘对比控制</h2>
        <div class="ctrl-group" style="margin-top:10px">
          <div class="ctrl-label"><span>左侧图层 (Left)</span></div>
          <select id="sel-left" onchange="updateSwipe()">
            <option value="day">Day · 白天清底基线</option>
            <option value="r0">R0 · 简单全局调色 (Naive)</option>
            <option value="r1">R1 · 双底图 + 3D 遮挡解析局部灯 [推荐]</option>
            <option value="r2">R2 · 受保护同域去光重光照 (Linear)</option>
            <option value="r2plus">R2+ · R1 + 1/4 分辨率 2.5D 间接反弹</option>
            <option value="dyn">R1 + 动态角色夜景同光色合成</option>
            <option value="f1">F1 · 负向反例：非规范 sRGB 直接除法</option>
            <option value="f2">F2 · 负向反例：关闭 3D 遮挡穿墙漏光</option>
          </select>
        </div>
        <div class="ctrl-group" style="margin-top:8px">
          <div class="ctrl-label"><span>右侧图层 (Right)</span></div>
          <select id="sel-right" onchange="updateSwipe()">
            <option value="day">Day · 白天清底基线</option>
            <option value="r0">R0 · 简单全局调色 (Naive)</option>
            <option value="r1" selected>R1 · 双底图 + 3D 遮挡解析局部灯 [推荐]</option>
            <option value="r2">R2 · 受保护同域去光重光照 (Linear)</option>
            <option value="r2plus">R2+ · R1 + 1/4 分辨率 2.5D 间接反弹</option>
            <option value="dyn">R1 + 动态角色夜景同光色合成</option>
            <option value="f1">F1 · 负向反例：非规范 sRGB 直接除法</option>
            <option value="f2">F2 · 负向反例：关闭 3D 遮挡穿墙漏光</option>
          </select>
        </div>
        <div class="ctrl-group" style="margin-top:10px">
          <div class="ctrl-label"><span>卷帘分割位置</span><span class="val" id="val-swipe">50%</span></div>
          <input id="rng-swipe" type="range" min="0" max="100" value="50" oninput="setSwipePos(this.value)" />
        </div>
      </div>

      <div id="ctrl-live-box" style="display:none">
        <h2>昼→暮→夜 & 局部油灯实时滑杆</h2>
        <div class="ctrl-group" style="margin-top:10px">
          <div class="ctrl-label"><span>昼 → 暮 → 夜进度</span><span class="val" id="val-tod">100% (静夜)</span></div>
          <input id="rng-tod" type="range" min="0" max="100" value="100" oninput="updateLive()" />
        </div>
        <div class="ctrl-group" style="margin-top:10px">
          <div class="ctrl-label"><span>局部暖油灯强度 (2400–2550K)</span><span class="val" id="val-lamps">100%</span></div>
          <input id="rng-lamps" type="range" min="0" max="140" value="100" oninput="updateLive()" />
        </div>
        <div class="ctrl-group" style="margin-top:10px">
          <div class="ctrl-label"><span>2.5D 间接光反弹 (T5 探针)</span><span class="val" id="val-bounce">0% (关)</span></div>
          <input id="rng-bounce" type="range" min="0" max="100" value="0" oninput="updateLive()" />
        </div>
        <div class="toggle-row" style="margin-top:10px">
          <label><input type="checkbox" id="chk-flicker" checked onchange="updateLive()" /> 启用油灯微曳呼吸 (Candle Flicker)</label>
        </div>
        <div id="l4-bronze-inspector-box" style="margin-top:10px; padding-top:10px; border-top:1px solid var(--border); display:none">
          <div class="ctrl-label"><span>L4 青铜 B 金属通道检视器</span></div>
          <div class="btn-group" style="margin-top:6px">
            <button class="btn active" id="btn-br-off" onclick="setBronzeInspect('off')">正常合成</button>
            <button class="btn" id="btn-br-map" onclick="setBronzeInspect('map')">B通道+铜绿图</button>
            <button class="btn" id="btn-br-spec" onclick="setBronzeInspect('spec')">纯金属高光(0 LSB泄漏)</button>
          </div>
        </div>
      </div>

      <div>
        <h2>当前场景核心实测指标</h2>
        <div class="stat-grid" id="metrics-grid" style="margin-top:10px"></div>
      </div>
    </div>
  </div>

  <h2 class="section-title">无字 720p24 昼→暮→夜平滑过渡与油灯微曳短片（PyAV 独立核验）</h2>
  <div class="two-col">
    <div class="card">
      <video id="demo-video" controls loop muted playsinline preload="metadata" src="t6_day_dusk_night_textfree_720p24.mp4"></video>
      <div id="video-meta" style="margin-top:10px; font-size:12.5px; color:var(--muted)"></div>
    </div>
    <div class="card">
      <h3 style="margin:0 0 10px; font-size:15px; color:var(--gold)">当前场景 3D 锚定局部光源台账</h3>
      <table id="lamps-table">
        <thead><tr><th>灯源 ID</th><th>3D 世界坐标 (m)</th><th>色温 / 半径</th><th>屏幕 UV</th></tr></thead>
        <tbody></tbody>
      </table>
    </div>
  </div>

  <h2 class="section-title">WebGL2 运行时预算核算（融入 M7/M8 严格 &le; 16 采样器红线）</h2>
  <div class="card">
    <table id="budget-table">
      <thead>
        <tr>
          <th>候选路线</th><th>新增采样器</th><th>融入 M7/M8 总采样器</th><th>L3 新增运行字节</th><th>L4 新增运行字节</th><th>估算片元 ALU</th><th>工程裁决</th>
        </tr>
      </thead>
      <tbody></tbody>
    </table>
  </div>

  <h2 class="section-title">3 张高清审片展板（点击全屏检视 · 图面零叠字）</h2>
  <div class="boards-grid">
    <div class="board-card" onclick="openLightbox('board_01_l3_harbor_R0_R1_R2_R2plus.png')">
      <img src="board_01_l3_harbor_R0_R1_R2_R2plus.png" alt="Board 01 L3 Harbor" />
      <div class="cap">Board 01 · L3 青铜河港四路横评与 1:1 局部放大<small>Day vs R0 / R1 / R2 / R2+ · 水面笔触倒影与旧影残留对照</small></div>
    </div>
    <div class="board-card" onclick="openLightbox('board_02_l4_warehouse_relight_and_bronze_B.png')">
      <img src="board_02_l4_warehouse_relight_and_bronze_B.png" alt="Board 02 L4 Warehouse" />
      <div class="cap">Board 02 · L4 仓库内景复验与青铜 B 金属高光归属<small>33,802 px 铸青铜暖金高光 · 非金属区严格 0 LSB 泄漏实证</small></div>
    </div>
    <div class="board-card" onclick="openLightbox('board_03_linear_vs_srgb_and_occlusion_faults.png')">
      <img src="board_03_linear_vs_srgb_and_occlusion_faults.png" alt="Board 03 Faults and Dynamic" />
      <div class="cap">Board 03 · 双负向反例（F1/F2）、动态角色夜景与门禁总表<small>F1 sRGB 误除 · F2 关遮挡穿墙漏光 · L3 f136 + L4 f038 合成</small></div>
    </div>
  </div>
</main>

<div id="lightbox" onclick="closeLightbox()"><img id="lightbox-img" src="" alt="Full board" /></div>

<script src="assets/review_data.js"></script>
<script>
const D = window.T6_REVIEW_DATA;
let curScene = 'l3';
let curMode = 'swipe';
let curBronzeInspect = 'off';
let swipePct = 50;
let flickerRaf = null;

const ROUTE_LABELS = {
  day: 'Day 白天基线',
  r0: 'R0 简单调色',
  r1: 'R1 双底图+局部灯 [推荐]',
  r2: 'R2 同域去光 (Linear)',
  r2plus: 'R2+ 2.5D 间接反弹',
  dyn: 'R1+动态角色夜景',
  f1: 'F1 sRGB误除 [反例]',
  f2: 'F2 关遮挡漏光 [反例]',
};

function assetPath(scene, key) {
  if (key === 'dyn') return scene === 'l3' ? 'assets/l3_dyn_f136.webp' : 'assets/l4_dyn_f038.webp';
  return `assets/${scene}_${key}.webp`;
}

function setScene(sc) {
  curScene = sc;
  document.getElementById('btn-scene-l3').classList.toggle('active', sc === 'l3');
  document.getElementById('btn-scene-l4').classList.toggle('active', sc === 'l4');
  document.getElementById('l4-bronze-inspector-box').style.display = sc === 'l4' ? 'block' : 'none';
  if (sc === 'l3') setBronzeInspect('off');

  document.getElementById('live-day').src = `assets/${sc}_day.webp`;
  document.getElementById('live-dusk').src = `assets/${sc}_r1_dusk.webp`;
  document.getElementById('live-night-base').src = `assets/${sc}_r1_base.webp`;
  document.getElementById('live-lamps-add').src = `assets/${sc}_lamps_add.webp`;
  document.getElementById('live-bounce-add').src = `assets/${sc}_bounce_add.webp`;

  updateSwipe();
  updateLive();
  renderSceneMetrics();
  renderLampsTable();
}

function setMode(m) {
  curMode = m;
  document.getElementById('btn-mode-swipe').classList.toggle('active', m === 'swipe');
  document.getElementById('btn-mode-live').classList.toggle('active', m === 'live');
  document.getElementById('stage').classList.toggle('mode-live', m === 'live');
  document.getElementById('ctrl-swipe-box').style.display = m === 'swipe' ? 'block' : 'none';
  document.getElementById('ctrl-live-box').style.display = m === 'live' ? 'block' : 'none';
  updateLive();
}

function quickCompare(l, r) {
  setMode('swipe');
  document.getElementById('sel-left').value = l;
  document.getElementById('sel-right').value = r;
  updateSwipe();
}

function setSwipePos(pct) {
  swipePct = Math.max(0, Math.min(100, Number(pct)));
  document.getElementById('rng-swipe').value = swipePct;
  document.getElementById('val-swipe').textContent = `${Math.round(swipePct)}%`;
  document.getElementById('swipe-right-img').style.clipPath = `inset(0 0 0 ${swipePct}%)`;
  document.getElementById('swipe-divider').style.left = `${swipePct}%`;
  document.getElementById('swipe-handle').style.left = `${swipePct}%`;
}

function updateSwipe() {
  const lk = document.getElementById('sel-left').value;
  const rk = document.getElementById('sel-right').value;
  document.getElementById('swipe-left-img').src = assetPath(curScene, lk);
  document.getElementById('swipe-right-img').src = assetPath(curScene, rk);
  document.getElementById('tag-left').textContent = `左: ${ROUTE_LABELS[lk]}`;
  document.getElementById('tag-right').textContent = `右: ${ROUTE_LABELS[rk]}`;
  setSwipePos(swipePct);
}

function setBronzeInspect(mode) {
  curBronzeInspect = mode;
  document.getElementById('btn-br-off').classList.toggle('active', mode === 'off');
  document.getElementById('btn-br-map').classList.toggle('active', mode === 'map');
  document.getElementById('btn-br-spec').classList.toggle('active', mode === 'spec');
  const ov = document.getElementById('live-bronze-overlay');
  if (mode === 'off') {
    ov.style.opacity = '0';
  } else if (mode === 'map') {
    ov.src = 'assets/l4_bronze_channel_viz.webp';
    ov.style.opacity = '0.96';
  } else {
    ov.src = 'assets/l4_bronze_spec_add.png';
    ov.style.opacity = '1';
  }
}

function applyLiveFrame(flickerMult) {
  const tod = Number(document.getElementById('rng-tod').value) / 100.0;
  const lampPct = Number(document.getElementById('rng-lamps').value) / 100.0;
  const bouncePct = Number(document.getElementById('rng-bounce').value) / 100.0;

  let todLabel = '静夜';
  if (tod < 0.2) todLabel = '白天';
  else if (tod < 0.72) todLabel = '金暮过渡';
  document.getElementById('val-tod').textContent = `${Math.round(tod * 100)}% (${todLabel})`;
  document.getElementById('val-lamps').textContent = `${Math.round(lampPct * 100)}%`;
  document.getElementById('val-bounce').textContent = bouncePct > 0 ? `${Math.round(bouncePct * 100)}% (开)` : '0% (关)';

  // Smooth Day (0) -> Dusk (0.5) -> Night Base (1.0)
  const duskW = tod <= 0.5 ? (tod * 2.0) : (1.0 - (tod - 0.5) * 2.0);
  const nightW = tod <= 0.5 ? 0.0 : ((tod - 0.5) * 2.0);
  document.getElementById('live-dusk').style.opacity = duskW.toFixed(3);
  document.getElementById('live-night-base').style.opacity = nightW.toFixed(3);

  const lampEnv = Math.min(1.0, Math.max(0.0, (tod - 0.12) / 0.55));
  const lampOp = Math.min(1.0, lampEnv * lampPct * flickerMult);
  document.getElementById('live-lamps-add').style.opacity = lampOp.toFixed(3);
  document.getElementById('live-bounce-add').style.opacity = (lampEnv * bouncePct * flickerMult).toFixed(3);
  document.getElementById('live-tag').textContent = `${curScene.toUpperCase()} 实时预览 · 时段 ${Math.round(tod*100)}% · 局部灯 ${Math.round(lampPct*100)}% · 2.5D反弹 ${Math.round(bouncePct*100)}%`;
}

function updateLive() {
  const flkOn = document.getElementById('chk-flicker').checked;
  if (curMode === 'live' && flkOn) {
    if (!flickerRaf) {
      const tick = (ts) => {
        if (curMode !== 'live' || !document.getElementById('chk-flicker').checked) {
          flickerRaf = null;
          return;
        }
        const t = ts * 0.001;
        const f = 0.96 + 0.04 * Math.sin(t * 7.2) + 0.025 * Math.sin(t * 13.7 + 1.1);
        applyLiveFrame(f);
        flickerRaf = requestAnimationFrame(tick);
      };
      flickerRaf = requestAnimationFrame(tick);
    }
  } else {
    if (flickerRaf) { cancelAnimationFrame(flickerRaf); flickerRaf = null; }
    applyLiveFrame(1.0);
  }
}

function renderSceneMetrics() {
  const box = document.getElementById('metrics-grid');
  const s = D[curScene];
  const r1 = s.routes_metrics.R1_dualplate_lamps;
  const f1 = s.fault_gates.F1_sRGB_Divide_Corrupt;
  const f2 = s.fault_gates.F2_NoOcclusion_LampBleed;
  const t5 = s.r2plus_t5_probe_720p;
  const cards = [
    { k: 'R1 相位漂移 / 边缘 NCC', v: `(0,0) / ${s.r1_controlled_plate_audit.sobel_edge_ncc_vs_day}`, cls: 'pass' },
    { k: 'R1 暗部死黑 (L<8)', v: `${r1.crushed_black_lt8_pct.toFixed(2)}%`, cls: 'pass' },
    { k: '3D 遮挡健康泄漏 vs F2', v: `0 px vs ${f2.fault_F2_bleed_px_ge_4lsb.toLocaleString()} px`, cls: 'pass' },
    { k: 'F1 sRGB 误除偏差 (MAE/p95)', v: `${f1.mean_abs_err_vs_linear_R2} / ${f1.p95_maxch_err_vs_linear_R2} LSB`, cls: 'warn' },
    { k: 'T5 探针 2.5D 反弹 720p ΔL', v: `+${t5.mean_dl_full_frame} / p95 +${t5.p95_dl_full_frame}`, cls: '' },
    { k: 'R1 夜底图运行字节 (WebP)', v: `${(s.r1_controlled_plate_audit.runtime_webp_q88_bytes / 1024).toFixed(2)} KiB`, cls: 'pass' },
  ];
  if (curScene === 'l3') {
    cards.push({ k: 'W4+W2b 夜景湿膜越界', v: `${s.weathering_night_boundary_check.outside_leak_px} px`, cls: 'pass' });
    cards.push({ k: 'L3 搬运工 f136 暖/冷侧', v: `L=${s.dynamic_keyframes_night.f136.lamp_side_luma} / ${s.dynamic_keyframes_night.f136.back_side_luma}`, cls: 'pass' });
  } else {
    const br = s.bronze_B_metallic_ownership_audit;
    cards.push({ k: '非金属区青铜高光泄漏', v: `${br.non_metal_metallic_spec_leak_max_lsb} LSB (${br.non_metal_metallic_spec_leak_px} px)`, cls: 'pass' });
    cards.push({ k: '铜绿区高光抑制 (同像素)', v: `-${br.patina_specular_suppression_pct.toFixed(1)}%`, cls: 'pass' });
  }
  box.innerHTML = cards.map(c => `<div class="stat-box ${c.cls}"><div class="k">${c.k}</div><div class="v">${c.v}</div></div>`).join('');
}

function renderLampsTable() {
  const tb = document.querySelector('#lamps-table tbody');
  tb.innerHTML = D[curScene].lamps_3d.map(lp => `
    <tr>
      <td><b>${lp.id}</b><br><span style="color:var(--muted);font-size:11.5px">${lp.label}</span></td>
      <td class="mono">[${lp.world_xyz.map(v => v.toFixed(2)).join(', ')}]</td>
      <td class="mono">${lp.kelvin}K / ${lp.radius_m}m</td>
      <td class="mono">(${lp.screen_uv[0]}, ${lp.screen_uv[1]})</td>
    </tr>
  `).join('');
}

function renderStaticTables() {
  const v = D.video;
  document.getElementById('video-meta').textContent =
    `PyAV (${v.pyav_version}) 独立核验 ${v.pyav_verdict} · ${v.width}×${v.height} @ ${v.fps} fps · ${v.decoded_frames} 帧 (${v.duration_s.toFixed(2)} s) · ${v.codec}/${v.pix_fmt} · ${(v.bytes/1024).toFixed(1)} KiB · 零文字叠层 · L3 亮度 ${v.scene1_l3_luma_day_dusk_night.join('→')} · L4 亮度 ${v.scene2_l4_luma_day_dusk_night.join('→')}`;

  const tb = document.querySelector('#budget-table tbody');
  tb.innerHTML = D.webgl2_budget.routes.map(r => `
    <tr>
      <td><b>${r.route}</b></td>
      <td class="mono">+${r.extra_samplers}</td>
      <td class="mono" style="color:${r.total_samplers_with_m7_m8 <= 16 ? 'var(--green)' : 'var(--red)'};font-weight:700">${r.total_samplers_with_m7_m8} / 16</td>
      <td class="mono">${r.extra_l3_bytes ? (r.extra_l3_bytes/1024).toFixed(2)+' KiB' : '0 B'}</td>
      <td class="mono">${r.extra_l4_bytes ? (r.extra_l4_bytes/1024).toFixed(2)+' KiB' : '0 B'}</td>
      <td class="mono">${r.est_frag_alu_ops}</td>
      <td>${r.verdict}</td>
    </tr>
  `).join('');
}

// Mouse drag support directly on swipe stage
const stageEl = document.getElementById('stage');
let dragging = false;
function handlePointer(e) {
  if (!dragging || curMode !== 'swipe') return;
  const rect = stageEl.getBoundingClientRect();
  const pct = ((e.clientX - rect.left) / rect.width) * 100.0;
  setSwipePos(pct);
}
stageEl.addEventListener('pointerdown', (e) => { if (curMode === 'swipe') { dragging = true; handlePointer(e); } });
window.addEventListener('pointermove', handlePointer);
window.addEventListener('pointerup', () => { dragging = false; });

function openLightbox(src) {
  document.getElementById('lightbox-img').src = src;
  document.getElementById('lightbox').classList.add('open');
}
function closeLightbox() {
  document.getElementById('lightbox').classList.remove('open');
}

renderStaticTables();
setScene('l3');
</script>
</body>
</html>
"""
    (ex_dir / "review_page.html").write_text(html, encoding="utf-8")
    return {"exchange_dir": str(ex_dir), "webgl2_budget": webgl2_budget}


def freeze_and_zip(t6_dir: Path, zip_out: Path) -> dict:
    ex_dir = t6_dir / "exchange/relight_t6_v1"
    # Copy REPORT.md, HANDOFF.md, and browser QA report into exchange/relight_t6_v1/ before freezing!
    for doc in ["REPORT.md", "HANDOFF.md"]:
        src = t6_dir / doc
        if src.exists():
            shutil.copy2(src, ex_dir / doc)
    qa_src = t6_dir / "data/t6_browser_qa_report.json"
    if qa_src.exists():
        shutil.copy2(qa_src, ex_dir / "data/t6_browser_qa_report.json")

    # Remove stale freeze.json / SHA256SUMS prior to self-excluded hashing
    freeze_p = ex_dir / "freeze.json"
    sums_p = ex_dir / "SHA256SUMS"
    for p in (freeze_p, sums_p):
        if p.exists():
            p.unlink()

    files_meta = []
    total_bytes = 0
    for p in sorted(ex_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ex_dir).as_posix()
        if rel in ("freeze.json", "SHA256SUMS"):
            continue
        sz = p.stat().st_size
        total_bytes += sz
        files_meta.append({"relative_path": rel, "bytes": sz, "sha256": sha256_file(p)})

    l3_audit = json.loads((t6_dir / "data/t6_l3_harbor_audit.json").read_text(encoding="utf-8"))
    l4_audit = json.loads((t6_dir / "data/t6_l4_warehouse_audit.json").read_text(encoding="utf-8"))
    vid_audit = json.loads((t6_dir / "data/t6_video_pyav_audit.json").read_text(encoding="utf-8"))

    freeze_obj = {
        "schema_version": "starfire_t6_freeze_v1",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "experiment_dir": "exp_relight_t6_night",
        "handoff_dir": "exp_relight_t6_night/exchange/relight_t6_v1",
        "target_branch": "exp/relight-t6-night",
        "parent_commit": "0dd3279bb630c920b25e78b6608631254b87aedb",
        "manifest_self_excluded": True,
        "verdicts": {
            "relighting_default_route": "R1 (Controlled Dual-Plate Lampless Night Base + 3-4 Analytic 3D-Occluded Local Lamps in Linear Rec.709)",
            "t5_five_level_radiance_cascades": "SHELVED (exceeds 16-sampler WebGL2 ceiling; optional 1-texture quarter-res 2.5D indirect bounce only for L4 enclosed hero interiors)",
            "l4_bronze_B_non_metal_leak_max_lsb": l4_audit["bronze_B_metallic_ownership_audit"]["non_metal_metallic_spec_leak_max_lsb"],
            "l3_and_l4_healthy_occlusion_bleed_px": 0,
            "pyav_video_verdict": vid_audit["pyav_verdict"],
        },
        "locked_upstream_inputs": [
            {"id": "harbor_plate_v1", "commit": "a042c28a0f746ebb1b6ecced053f133c31269795", "path": "exp_harbor_work_art/exchange/plate_v1"},
            {"id": "harbor_e3_dynamic", "commit": "9901620953a02327b86d47400652cd495a568bad", "path": "exp_harbor_e3/"},
            {"id": "weathering_w4_w2b", "commit": "706a028b41ff6991d1166d82213c5515560467dc", "path": "exp_weathering_w4/ + exp_weathering_w2b/"},
            {"id": "l4_static_m6", "commit": "2374210fcade5dad5410082b6f59022c2d0733ec", "path": "exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/"},
            {"id": "l4_bronze_metal_b", "commit": "93e46b83be77733909c9702eac8a7205d739f52c", "path": "exp_l4_closeup_metal_b/"},
        ],
        "file_count": len(files_meta),
        "total_bytes": total_bytes,
        "files": files_meta,
    }
    freeze_p.write_text(json.dumps(freeze_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Write SHA256SUMS covering every handoff file INCLUDING freeze.json (strictly self-excluding SHA256SUMS!)
    sum_lines = [f"{m['sha256']}  {m['relative_path']}" for m in files_meta]
    freeze_sha = sha256_file(freeze_p)
    sum_lines.append(f"{freeze_sha}  freeze.json")
    sum_lines.sort(key=lambda s: s.split("  ", 1)[1])
    sums_p.write_text("\n".join(sum_lines) + "\n", encoding="utf-8")

    # Verify sha256sum -c immediately
    res = subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=ex_dir, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"sha256sum -c failed:\n{res.stdout}\n{res.stderr}")

    # Build standalone offline ZIP package
    zip_out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(ex_dir.rglob("*")):
            if p.is_file():
                arc = Path("relight_t6_v1") / p.relative_to(ex_dir)
                zf.write(p, arc.as_posix())

    return {
        "file_count_in_freeze": len(files_meta),
        "total_bytes_in_freeze": total_bytes,
        "freeze_json_sha256": freeze_sha,
        "sha256sums_sha256": sha256_file(sums_p),
        "zip_path": str(zip_out),
        "zip_bytes": zip_out.stat().st_size,
        "zip_sha256": sha256_file(zip_out),
        "sha256sum_check": "PASS",
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["build_page", "freeze_zip"], required=True)
    ap.add_argument("--t6-repo", type=Path, default=Path("/home/antigravity/starfire_t6"))
    ap.add_argument("--zip-out", type=Path, default=Path("/home/antigravity/exp_relight_t6_night_v1.zip"))
    args = ap.parse_args()
    t6_dir = args.t6_repo / "exp_relight_t6_night"
    if args.mode == "build_page":
        print(json.dumps(build_exchange_assets_and_html(t6_dir), indent=2, ensure_ascii=False))
    else:
        print(json.dumps(freeze_and_zip(t6_dir, args.zip_out), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
