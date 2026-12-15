#!/usr/bin/env python3
"""
Starfire H6 — Review Portal Generator, Frozen Exchange Packager (elevator_h6_v1),
Strict freeze.json Manifest Writer (Self-Excluded), Host-Path Leak Auditor, and
Isolated Clean-Directory Headless Chromium Verifier.
"""

from __future__ import annotations

import hashlib
import http.server
import json
import os
import shutil
import socketserver
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
H6_ROOT = SCRIPT_DIR.parent
REPO_ROOT = H6_ROOT.parent
EXCHANGE_DIR = H6_ROOT / "exchange" / "elevator_h6_v1"
SPEC_PATH = H6_ROOT / "h6_coast_spec.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def render_review_html(mode: str, ctx: Dict[str, object]) -> str:
    """
    Build standalone offline HTML review page.
    mode == "exchange": all paths relative inside exchange/elevator_h6_v1/
    mode == "root":     all paths relative inside exp_elevator_h6/
    """
    if mode == "exchange":
        P = {
            "s1_clean": "media/frames/h6_shot1_final_unmarked_720p.png",
            "s1_1080": "media/frames/h6_shot1_final_unmarked_1080p.png",
            "s1_shoff": "media/frames/h6_shot1_shadowOFF_720p.png",
            "s1_edit": "media/frames/h6_shot1_localEdit_deckUp8m_720p.png",
            "s1_clay": "media/frames/shot1_proxy_clay_720p.png",
            "s1_matte": "media/frames/h6_shot1_oil_coast_matte.png",
            "s2_clean": "media/frames/h6_shot2_final_unmarked_720p.png",
            "s2_shoff": "media/frames/h6_shot2_shadowOFF_720p.png",
            "s2_edit": "media/frames/h6_shot2_localEdit_deckUp8m_720p.png",
            "s2_clay": "media/frames/shot2_proxy_clay_720p.png",
            "s2_matte": "media/frames/h6_shot2_oil_coast_matte.png",
            "b1": "media/boards/board_01_h5_to_h6_3shot_unmarked_720p.png",
            "b2": "media/boards/board_02_concept_AB_and_oil_mattes.png",
            "b3": "media/boards/board_03_shadow_off_vs_on_and_reflection.png",
            "b4": "media/boards/board_04_local_edit_deck_shift_8m.png",
            "b5": "media/boards/board_05_camera_coords_masks_sheet.png",
            "err_board": "errata_h5/board_errata_h5_arc_and_apex.png",
            "err_ce": "errata_h5/ce_h5_reversed_arc_720p.png",
            "uv_map": "maps/h6_equatorial_anchor_location_map.png",
            "report": "REPORT.md",
            "handoff": "HANDOFF.md",
            "err_md": "errata_h5/ERRATA_H5.md",
            "concept_md": "concept/CONCEPT_DECISIONS.md",
            "freeze": "freeze.json",
            "badge": "独立冻结交接包 · exchange/elevator_h6_v1（完全离线可独立打开）",
        }
    else:
        P = {
            "s1_clean": "deliverables/frames/h6_shot1_final_unmarked_720p.png",
            "s1_1080": "deliverables/frames/h6_shot1_final_unmarked_1080p.png",
            "s1_shoff": "deliverables/frames/h6_shot1_shadowOFF_720p.png",
            "s1_edit": "deliverables/frames/h6_shot1_localEdit_deckUp8m_720p.png",
            "s1_clay": "deliverables/passes/shot1_proxy_clay_720p.png",
            "s1_matte": "assets/mattes/h6_shot1_oil_coast_matte.png",
            "s2_clean": "deliverables/frames/h6_shot2_final_unmarked_720p.png",
            "s2_shoff": "deliverables/frames/h6_shot2_shadowOFF_720p.png",
            "s2_edit": "deliverables/frames/h6_shot2_localEdit_deckUp8m_720p.png",
            "s2_clay": "deliverables/passes/shot2_proxy_clay_720p.png",
            "s2_matte": "assets/mattes/h6_shot2_oil_coast_matte.png",
            "b1": "deliverables/boards/board_01_h5_to_h6_3shot_unmarked_720p.png",
            "b2": "deliverables/boards/board_02_concept_AB_and_oil_mattes.png",
            "b3": "deliverables/boards/board_03_shadow_off_vs_on_and_reflection.png",
            "b4": "deliverables/boards/board_04_local_edit_deck_shift_8m.png",
            "b5": "deliverables/boards/board_05_camera_coords_masks_sheet.png",
            "err_board": "errata_h5/board_errata_h5_arc_and_apex.png",
            "err_ce": "errata_h5/ce_h5_reversed_arc_720p.png",
            "uv_map": "deliverables/maps/h6_equatorial_anchor_location_map.png",
            "report": "REPORT.md",
            "handoff": "HANDOFF.md",
            "err_md": "errata_h5/ERRATA_H5.md",
            "concept_md": "deliverables/concept/CONCEPT_DECISIONS.md",
            "freeze": "exchange/elevator_h6_v1/freeze.json",
            "badge": "实验根目录审片入口 · exp_elevator_h6（同源指向实时产物）",
        }

    audit = ctx["audit"]
    errata = ctx["errata"]
    uv = ctx["uv"]
    s1 = audit["shots"]["shot1"]
    s2 = audit["shots"]["shot2"]
    gate_pass = audit["overall_2shot_gate_pass"]
    err_pass = errata["revised_global_and_per_shot_alignment"]["revised_overall_3shot_gate_pass"]

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>星火 05 · H6 赤道海岸地表锚站审片台（anchor_eq_coast_01）</title>
  <style>
    :root {{
      --bg: #0b0f18;
      --panel: #121826;
      --panel-2: #172033;
      --border: #2c3b57;
      --text: #ecf1f8;
      --muted: #9fb2ce;
      --blue: #48a8f6;
      --ochre: #e0a63e;
      --green: #4ec686;
      --red: #ec5656;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 0;
      background: var(--bg);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Noto Sans CJK SC", sans-serif;
      line-height: 1.55;
    }}
    .wrap {{
      max-width: 1440px;
      margin: 0 auto;
      padding: 24px 20px 64px;
    }}
    header {{
      background: linear-gradient(135deg, #131c2e 0%, #0e1422 100%);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 22px 26px;
      margin-bottom: 22px;
    }}
    .badge {{
      display: inline-block;
      font-size: 12px;
      font-weight: 600;
      padding: 4px 10px;
      border-radius: 999px;
      background: rgba(72, 168, 246, 0.14);
      color: var(--blue);
      border: 1px solid rgba(72, 168, 246, 0.35);
      margin-bottom: 10px;
    }}
    h1 {{ margin: 0 0 8px; font-size: 26px; letter-spacing: 0.2px; }}
    h2 {{
      margin: 30px 0 12px;
      font-size: 19px;
      border-left: 4px solid var(--ochre);
      padding-left: 10px;
    }}
    h3 {{ margin: 14px 0 8px; font-size: 15px; color: var(--blue); }}
    p, li {{ color: var(--muted); font-size: 14px; }}
    strong {{ color: var(--text); }}
    .nav-links {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-top: 14px;
    }}
    .nav-links a {{
      color: var(--text);
      text-decoration: none;
      font-size: 13px;
      padding: 6px 12px;
      background: var(--panel-2);
      border: 1px solid var(--border);
      border-radius: 7px;
    }}
    .nav-links a:hover {{ border-color: var(--blue); color: var(--blue); }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 12px;
      margin: 16px 0 24px;
    }}
    .kpi {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px 16px;
    }}
    .kpi .k {{ font-size: 12px; color: var(--muted); }}
    .kpi .v {{ font-size: 20px; font-weight: 700; margin-top: 4px; }}
    .pass {{ color: var(--green); }}
    .warn {{ color: var(--ochre); }}
    .fail {{ color: var(--red); }}
    .card {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 18px;
      margin-bottom: 20px;
    }}
    .split-2 {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(560px, 1fr));
      gap: 16px;
    }}
    .btn-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin: 10px 0 12px;
    }}
    button.sw {{
      cursor: pointer;
      background: var(--panel-2);
      color: var(--muted);
      border: 1px solid var(--border);
      border-radius: 7px;
      padding: 7px 12px;
      font-size: 13px;
      font-weight: 600;
    }}
    button.sw.active {{
      background: rgba(224, 166, 62, 0.18);
      color: #ffdd96;
      border-color: var(--ochre);
    }}
    button.sw:hover {{ border-color: var(--blue); color: var(--text); }}
    figure {{
      margin: 0;
      background: #080b12;
      border: 1px solid var(--border);
      border-radius: 8px;
      overflow: hidden;
    }}
    figure img {{
      display: block;
      width: 100%;
      height: auto;
    }}
    figcaption {{
      padding: 10px 12px;
      font-size: 13px;
      color: var(--muted);
      background: #0f1522;
      border-top: 1px solid var(--border);
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      margin-top: 10px;
      font-size: 13px;
    }}
    th, td {{
      padding: 9px 10px;
      border: 1px solid var(--border);
      text-align: left;
      vertical-align: top;
    }}
    th {{ background: var(--panel-2); color: var(--text); }}
    td {{ color: var(--muted); }}
    code {{
      background: rgba(255,255,255,0.07);
      padding: 1px 5px;
      border-radius: 4px;
      color: #d6e6ff;
      font-size: 12px;
    }}
  </style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="badge">{P["badge"]}</div>
    <h1>星火 05 · H6 从赤道海岸认出电梯地表锚站（<code>anchor_eq_coast_01</code>）</h1>
    <p>
      <strong>核心任务</strong>：先在不修改 H5 原片的前提下补清 H5 审核勘误，再沿同一根赤道缆轴 <code>+Y</code> 验证“厚涂油画海岸环境 + 参数化真三维锚站设施”双镜互认、同机位接触影开/关、真三维平面水面反射与局部改动（平台 <code>+8.0 m</code>）背景零污染。
    </p>
    <div class="nav-links">
      <a href="#interactive">1. 双镜交互审片台</a>
      <a href="#cross-scale">2. H5→H6 跨尺度互认</a>
      <a href="#errata-h5">3. H5 勘误实证</a>
      <a href="#uv-map">4. 赤道 UV 定位图</a>
      <a href="#concept">5. Concept-First 与油画底板</a>
      <a href="#shadows-edit">6. 接触影 / 水影 / +8m 局部改动</a>
      <a href="#sheet">7. 机位坐标遮罩与改型成本</a>
      <a href="{P['report']}">REPORT.md</a>
      <a href="{P['handoff']}">HANDOFF.md</a>
      <a href="{P['err_md']}">ERRATA_H5.md</a>
      <a href="{P['freeze']}">freeze.json</a>
    </div>
  </header>

  <div class="kpi-grid">
    <div class="kpi">
      <div class="k">H5 勘误四镜全局对齐</div>
      <div class="v {'pass' if err_pass else 'fail'}">{'PASS (4/4 严格对齐)' if err_pass else 'FAIL'}</div>
    </div>
    <div class="kpi">
      <div class="k">H6 双镜 720p 门禁</div>
      <div class="v {'pass' if gate_pass else 'fail'}">{'PASS → 已补主镜 1080p' if gate_pass else 'FAIL'}</div>
    </div>
    <div class="kpi">
      <div class="k">主缆真实几何线宽 (720p)</div>
      <div class="v">镜1 {s1['tether_geometry_720p']['mean_width_px']} px / 镜2 {s2['tether_geometry_720p']['mean_width_px']} px</div>
    </div>
    <div class="kpi">
      <div class="k">同机位接触影差值 (ON vs OFF)</div>
      <div class="v pass">{s1['contact_shadow_off_vs_on']['changed_px_gt8']:,} / {s2['contact_shadow_off_vs_on']['changed_px_gt8']:,} px</div>
    </div>
    <div class="kpi">
      <div class="k">平台 +8.0 m 改动油画背景泄漏</div>
      <div class="v pass">{s1['local_edit_deck_up_8m_isolation']['pure_oil_bg_changed_px']} px / {s2['local_edit_deck_up_8m_isolation']['pure_oil_bg_changed_px']} px</div>
    </div>
    <div class="kpi">
      <div class="k">842 km 十节站地表视角</div>
      <div class="v warn">{audit['ground_visibility_of_842km_10seg_proof']['h4b_480m_total_tower_px_720p']} px（严格不可见）</div>
    </div>
  </div>

  <section id="interactive" class="card">
    <h2>1. 交互式双镜逐通道审片台（正常 720p 无字成片 / 1080p 主镜 / 接触影关 / 平台 +8 m / 白模代理 / 纯油画底板）</h2>
    <p>点击下方按钮在同一机位切换各独立通道，肉眼核对：接触影接地感、水面平面反射、前景崖壁遮挡、主缆穿过八边形环直通天顶以及局部改动不重绘油画背景。</p>
    <div class="split-2">
      <div>
        <h3>镜 1 · 海岸建立镜（Option A 高位俯瞰，承接 H5 全球镜）</h3>
        <div class="btn-row">
          <button id="btnS1Clean" class="sw active" onclick="setView('s1','{P['s1_clean']}','镜 1 · 720p 无字成片（接触影 ON + 3D 水面反射 + 前景崖壁遮挡）',this)">720p 无字成片</button>
          <button id="btnS1Hero1080" class="sw" onclick="setView('s1','{P['s1_1080']}','镜 1 · 1080p 主镜高清成片（双镜门禁通过后补渲）',this)">1080p 主镜</button>
          <button id="btnS1ShOff" class="sw" onclick="setView('s1','{P['s1_shoff']}','镜 1 · 同机位接触影 OFF（上方设施不向码头投接触影）',this)">接触影 OFF</button>
          <button id="btnS1Edit" class="sw" onclick="setView('s1','{P['s1_edit']}','镜 1 · 局部改动：赭金平台 +8.0 m（仅更新 3D/影/水影，油画背景 0 px 变动）',this)">平台 +8.0 m</button>
          <button id="btnS1Clay" class="sw" onclick="setView('s1','{P['s1_clay']}','镜 1 · 真三维参数化白模代理（无 2D 变形拉伸）',this)">3D 白模代理</button>
          <button id="btnS1Matte" class="sw" onclick="setView('s1','{P['s1_matte']}','镜 1 · 纯油画海岸环境底板（严格无电梯，地平线锁死 50.1%）',this)">纯油画底板</button>
        </div>
        <figure>
          <img id="img_s1" src="{P['s1_clean']}" alt="H6 Shot 1" />
          <figcaption id="cap_s1">镜 1 · 720p 无字成片（接触影 ON + 3D 水面反射 + 前景崖壁遮挡）</figcaption>
        </figure>
      </div>
      <div>
        <h3>镜 2 · 临水仰看镜（Option B 低位海堤，验证主缆穿结构升空）</h3>
        <div class="btn-row">
          <button id="btnS2Clean" class="sw active" onclick="setView('s2','{P['s2_clean']}','镜 2 · 720p 无字成片（1.30 m 主缆穿过开放桁架与 H4 八边形环直通天顶）',this)">720p 无字成片</button>
          <button id="btnS2ShOff" class="sw" onclick="setView('s2','{P['s2_shoff']}','镜 2 · 同机位接触影 OFF（对比码头基座漂浮感）',this)">接触影 OFF</button>
          <button id="btnS2Edit" class="sw" onclick="setView('s2','{P['s2_edit']}','镜 2 · 局部改动：赭金平台 +8.0 m（仅重渲 3D 通道，背景 0 px 泄漏）',this)">平台 +8.0 m</button>
          <button id="btnS2Clay" class="sw" onclick="setView('s2','{P['s2_clay']}','镜 2 · 真三维参数化白模代理（同一 .blend 场景低位相机）',this)">3D 白模代理</button>
          <button id="btnS2Matte" class="sw" onclick="setView('s2','{P['s2_matte']}','镜 2 · 纯油画海岸环境底板（严格无电梯，地平线锁死 68.8%）',this)">纯油画底板</button>
        </div>
        <figure>
          <img id="img_s2" src="{P['s2_clean']}" alt="H6 Shot 2" />
          <figcaption id="cap_s2">镜 2 · 720p 无字成片（1.30 m 主缆穿过开放桁架与 H4 八边形环直通天顶）</figcaption>
        </figure>
      </div>
    </div>
  </section>

  <section id="cross-scale" class="card">
    <h2>2. H5 全球镜 → H6 双镜跨尺度互认总览与白模对照</h2>
    <p>三图沿同一根赤道垂直主缆（<code>+Y</code>）、同一组向光面（太阳位于右前上方 <code>[+0.7801, +0.3401, +0.5251]</code>，阴影投向左后内陆 <code>-X/-Z</code>）与同一海陆方位（内陆 <code>-X/-Z</code>、浅碧海湾 <code>+Z/+X</code>）严格互认；842 km 处的十节轨道站（480 m）在地表 720p（FOV 42°）画面仅占 <strong>{audit['ground_visibility_of_842km_10seg_proof']['h4b_480m_total_tower_px_720p']} px</strong>（单节 <strong>{audit['ground_visibility_of_842km_10seg_proof']['single_48m_segment_px_720p']} px</strong>），按光学诚实原则绝不硬画。</p>
    <figure>
      <img src="{P['b1']}" alt="Board 01 Cross Scale" />
      <figcaption>Board 01：上排为 H5 全球镜 + H6 镜 1 / 镜 2 无字 720p 成片；下排为 H5 全球推近 + H6 双镜真三维白模代理（同一 .blend 场景双机位）。</figcaption>
    </figure>
  </section>

  <section id="errata-h5" class="card">
    <h2>3. H5 检测记录勘误与反向弧反例（严格基于既有未改 H5 静帧）</h2>
    <p>零修改 <code>exp_elevator_h5/</code> 原目录、零重渲旧短片。原样保留 H5 旧值并交叉核实：<code>shot1_end_approach.y_left_px = null</code> 100% 源于晨昏暗侧像素（<code>B=50.4, L=36.5</code>）低于固定阈值（<code>55/38</code>），双精度解析球缘仍在画幅内（<code>y = 677.37 px &lt; 720</code>）；同时新增加 ≥ 8 行连续蓝带过滤孤立星点（消除 H4b 第 30 帧 <code>x=65%, y=491</code> 的 1 px 亮星误触），无效样本严报 <code>UNKNOWN</code> 绝不填零。详细记录与给 04 线的短说明见 <a href="{P['err_md']}" style="color:var(--blue)">ERRATA_H5.md</a>。</p>
    <figure>
      <img src="{P['err_board']}" alt="H5 Errata Proof Board" />
      <figcaption>左：未改原图 <code>shot1_global_end_approach_720p.png</code> 多点采样 + 蓝绿解析曲线 + 暗侧漏检点；中：上凹反向弧反例（<code>ce_h5_reversed_arc_720p.png</code>）被明确判 <code>FAIL_REVERSED_ARC_CONCAVE_UPWARD</code>；右：镜 2 末帧（f=155, <code>541.0 px</code>）对 H4b 原片（f=30, <code>542.5 px</code>）带符号差 <code>-1.5 px</code> 与 <code>440.5 m</code> 旧实体球缘草案对照。</figcaption>
    </figure>
  </section>

  <section id="uv-map" class="card">
    <h2>4. 赤道锚点 UV (0.50, 0.50) 实测核验与局部定位图</h2>
    <p>实测验证 <code>build_equatorial_planet_basis()</code> 将世界天顶 <code>[0, 1, 0]</code> 精确映射到 <code>planet_albedo_land.webp</code>（1024×512，赤道 <strong>{uv['equatorial_ground_sampling_km_per_px']} km/px</strong>）的 <strong>UV (0.5000, 0.5000) / px (512, 256)</strong> 处（赤道赭金半岛陆地尖端，<code>+Z/+X</code> 为碧绿浅海，<code>-X/-Z</code> 为内陆大陆）。因单像素跨度 39.13 km，所有亚公里级海湾、崖壁、防波堤沉箱与工程设备均诚实标注为<strong>补充设计（Supplemental Design）</strong>，绝不伪造逐米全球岸线。</p>
    <figure>
      <img src="{P['uv_map']}" alt="Equatorial Anchor UV Location Map" />
      <figcaption>赤道锚点全局落点与 8 方位实测海陆向量罗盘（Starfire → Blender <code>(X, -Z, Y)</code> 严格右手系）。</figcaption>
    </figure>
  </section>

  <section id="concept" class="card">
    <h2>5. Concept-First 双构图方案（A vs B）与无电梯厚涂油画底板</h2>
    <p>在 3D 终渲前先以方案 A（沿海高位俯瞰，选为主镜 1）与方案 B（临水低位仰看，用于镜 2）锁定视觉焦点、留白与尺度参照，再按 Blender 3D 地平线/岸线导图分别为双机位制作严格不含电梯的厚涂油画环境底板（不将一张图变形冒充运镜）。完整设计决策见 <a href="{P['concept_md']}" style="color:var(--blue)">CONCEPT_DECISIONS.md</a>。</p>
    <figure>
      <img src="{P['b2']}" alt="Concept A/B and Oil Mattes" />
      <figcaption>Board 02：上排为 3D 前概念构图稿（达到原画参考水准）；下排为分别锁死 50.1% 与 68.8% 地平线的无电梯厚涂油画环境底板。</figcaption>
    </figure>
  </section>

  <section id="shadows-edit" class="card">
    <h2>6. 同机位接触影（OFF vs ON）、真三维水面反射与平台 +8.0 m 局部改动验证</h2>
    <div style="display:grid; gap:16px;">
      <figure>
        <img src="{P['b3']}" alt="Contact Shadow OFF vs ON and Reflection" />
        <figcaption>Board 03：左列关接触影（基座漂浮感明显）；中列开真实 Cycles 接触影（镜 1 变化 {s1['contact_shadow_off_vs_on']['changed_px_gt8']:,} px、镜 2 变化 {s2['contact_shadow_off_vs_on']['changed_px_gt8']:,} px，阴影质心分别偏左 {s1['sun_side_3d_facility']['shadow_offset_from_axis_px']} / {s2['sun_side_3d_facility']['shadow_offset_from_axis_px']} px，证明太阳严格在右侧 +X）；右列为独立接触影通道（琥珀色）与镜像相机平面水面反射。</figcaption>
      </figure>
      <figure>
        <img src="{P['b4']}" alt="Local Edit +8m Comparison" />
        <figcaption>Board 04：仅将 <code>Root_maint_deck_01</code> 沿 <code>+Y</code> 抬升 <code>+8.0 m</code>（<code>18.5 → 26.5 m</code>），右列 ×4 放大差异图证明变化严格局限在 3D 设施、接触影与水影区域（镜 1：{s1['local_edit_deck_up_8m_isolation']['total_3d_and_reflection_changed_px']:,} px；镜 2：{s2['local_edit_deck_up_8m_isolation']['total_3d_and_reflection_changed_px']:,} px），未触及的油画天空与岸崖像素变动为严格 <strong>0 px</strong>。</figcaption>
      </figure>
    </div>
  </section>

  <section id="sheet" class="card">
    <h2>7. 一页机位、坐标、遮罩、可编辑源与油画/三维管线复用成本</h2>
    <figure>
      <img src="{P['b5']}" alt="One-Page Engineering Sheet" />
      <figcaption>Board 05：四通道语义遮罩（3D 设施 Alpha / 水面反射蒙版 / 前景崖壁遮挡 / 码头接触影捕捉器）与双机位坐标、可复用地表油画层、必须真三维部件及下一处站点改型成本清单。</figcaption>
    </figure>
    <table>
      <thead>
        <tr>
          <th>管线分层</th>
          <th>包含内容</th>
          <th>是否可跨镜/跨站复用</th>
          <th>下一处海岸站点改型主要成本（估算）</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td><strong>2D 厚涂油画环境层</strong></td>
          <td>远景天空渐变、赤道厚涂积云、远海海平线、背景岸崖植被与沙滩</td>
          <td>同一站点的局部设施改型可 <strong>100% 零重绘复用（实测 0 px 改动）</strong>；换新站点需按新机位 3D 导图重绘</td>
          <td>每新站点 2 张无电梯油画底板（约 15–25 分钟/站美术引导与导图对齐，不涉 3D 地形精雕）</td>
        </tr>
        <tr>
          <td><strong>必须真三维参数化部件</strong></td>
          <td>阶梯玄武岩防波堤沉箱、内陆引桥、四肢外展陶瓷/石墨斜撑、H4 开放桁架与 <code>y=+38 m</code> 八边形张力环、可动赭金检修平台、1.30 m 真实碳缆、勤务车/控制亭参照物、接触影捕捉器与镜像水面反射</td>
          <td>上部核心锚座、H4 精密接口（<code>tether_core.glb</code> / <code>coupling_ring.glb</code> / <code>standard_segment_core.glb</code>）、检修平台与尺度参照物 <strong>100% 跨站直接复用</strong></td>
          <td>仅需按新站点水深/岸向调整底部沉箱标高与引桥偏角（约 30 分钟编辑 <code>h6_coast_anchor_station.blend</code>），随后自动批处理重渲 3D 通道（约 3–5 分钟 CPU）</td>
        </tr>
      </tbody>
    </table>
  </section>
</div>
<script>
  function setView(shot, src, caption, btn) {{
    document.getElementById('img_' + shot).src = src;
    document.getElementById('cap_' + shot).textContent = caption;
    const parent = btn.parentElement;
    Array.from(parent.querySelectorAll('button.sw')).forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
  }}
</script>
</body>
</html>
"""


def populate_exchange_and_root_html() -> List[Dict[str, object]]:
    audit = json.loads((H6_ROOT / "deliverables/reports/h6_coast_audit.json").read_text(encoding="utf-8"))
    errata = json.loads((H6_ROOT / "errata_h5/errata_h5_audit.json").read_text(encoding="utf-8"))
    uv = json.loads((H6_ROOT / "deliverables/maps/h6_anchor_uv_audit.json").read_text(encoding="utf-8"))
    ctx = {"audit": audit, "errata": errata, "uv": uv}

    # Write root index.html first
    (H6_ROOT / "index.html").write_text(render_review_html("root", ctx), encoding="utf-8")

    # Rebuild clean exchange/elevator_h6_v1/
    if EXCHANGE_DIR.exists():
        shutil.rmtree(EXCHANGE_DIR)
    EXCHANGE_DIR.mkdir(parents=True, exist_ok=True)
    (EXCHANGE_DIR / "review_page.html").write_text(render_review_html("exchange", ctx), encoding="utf-8")

    # Copy curated standalone deliverables into exchange/elevator_h6_v1/ (ZERO upstream GLB/video tree duplication!)
    copy_plan: List[Tuple[Path, str, str]] = [
        (H6_ROOT / "REPORT.md", "REPORT.md", "Main Chinese engineering & visual review report"),
        (H6_ROOT / "HANDOFF.md", "HANDOFF.md", "Handoff index distinguishing standalone review vs repo-root reproduction"),
        (H6_ROOT / "h6_coast_spec.json", "spec/h6_coast_spec.json", "Canonical H6 coastal site, camera, coordinate, and asset specification"),
        (H6_ROOT / "errata_h5/ERRATA_H5.md", "errata_h5/ERRATA_H5.md", "H5 audit errata report and technical note for track 04"),
        (H6_ROOT / "errata_h5/errata_h5_audit.json", "errata_h5/errata_h5_audit.json", "Structured H5 errata measurements preserving old H5 values verbatim"),
        (H6_ROOT / "errata_h5/board_errata_h5_arc_and_apex.png", "errata_h5/board_errata_h5_arc_and_apex.png", "H5 errata 3-panel visual proof board"),
        (H6_ROOT / "errata_h5/ce_h5_reversed_arc_720p.png", "errata_h5/ce_h5_reversed_arc_720p.png", "Concave-upward reversed-arc counterexample caught by revised detector"),
        (H6_ROOT / "deliverables/reports/h6_coast_audit.json", "reports/h6_coast_audit.json", "Quantitative 2-shot coastal continuity, shadow, and +8m edit isolation audit"),
        (H6_ROOT / "deliverables/maps/h6_anchor_uv_audit.json", "reports/h6_anchor_uv_audit.json", "Equatorial UV (0.50, 0.50) verification and 8-sector sea/land compass JSON"),
        (H6_ROOT / "deliverables/passes/render_passes_720p_timing.json", "reports/render_passes_720p_timing.json", "Measured CPU wall times for 720p multi-pass Cycles renders"),
        (H6_ROOT / "deliverables/passes/render_hero_1080p_timing.json", "reports/render_hero_1080p_timing.json", "Measured CPU wall time for Shot 1 1080p hero pass"),
        (H6_ROOT / "deliverables/concept/CONCEPT_DECISIONS.md", "concept/CONCEPT_DECISIONS.md", "Concept-First Option A vs B selection & honest art/tech grading"),
        (H6_ROOT / "deliverables/concept/h6_concept_optA_high_coast.jpg", "concept/h6_concept_optA_high_coast.jpg", "Concept-First Option A coastal high vantage thumbnail"),
        (H6_ROOT / "deliverables/concept/h6_concept_optB_low_waterfront.jpg", "concept/h6_concept_optB_low_waterfront.jpg", "Concept-First Option B waterfront low upward thumbnail"),
        (H6_ROOT / "deliverables/maps/h6_equatorial_anchor_location_map.png", "maps/h6_equatorial_anchor_location_map.png", "Equatorial anchor UV (0.50, 0.50) local positioning & compass map"),
        (H6_ROOT / "deliverables/boards/board_01_h5_to_h6_3shot_unmarked_720p.png", "media/boards/board_01_h5_to_h6_3shot_unmarked_720p.png", "Board 1: H5 Global + H6 Shot 1/2 unmarked 720p & 3D clay proxies"),
        (H6_ROOT / "deliverables/boards/board_02_concept_AB_and_oil_mattes.png", "media/boards/board_02_concept_AB_and_oil_mattes.png", "Board 2: Concept A/B thumbnails + elevator-free oil-painting mattes"),
        (H6_ROOT / "deliverables/boards/board_03_shadow_off_vs_on_and_reflection.png", "media/boards/board_03_shadow_off_vs_on_and_reflection.png", "Board 3: Same-camera Contact Shadow OFF vs ON + isolated shadow/reflection"),
        (H6_ROOT / "deliverables/boards/board_04_local_edit_deck_shift_8m.png", "media/boards/board_04_local_edit_deck_shift_8m.png", "Board 4: Local edit test (+8.0 m deck shift, 0 px oil matte leak)"),
        (H6_ROOT / "deliverables/boards/board_05_camera_coords_masks_sheet.png", "media/boards/board_05_camera_coords_masks_sheet.png", "Board 5: One-page cameras, coordinates, masks & reusable pipeline sheet"),
        (H6_ROOT / "deliverables/frames/h6_shot1_final_unmarked_720p.png", "media/frames/h6_shot1_final_unmarked_720p.png", "Shot 1 Coastal Establishing unmarked 720p gate frame"),
        (H6_ROOT / "deliverables/frames/h6_shot1_final_unmarked_1080p.png", "media/frames/h6_shot1_final_unmarked_1080p.png", "Shot 1 Coastal Establishing 1080p hero frame (rendered after 2-shot gate pass)"),
        (H6_ROOT / "deliverables/frames/h6_shot1_shadowOFF_720p.png", "media/frames/h6_shot1_shadowOFF_720p.png", "Shot 1 same-camera Contact Shadows OFF comparison"),
        (H6_ROOT / "deliverables/frames/h6_shot1_localEdit_deckUp8m_720p.png", "media/frames/h6_shot1_localEdit_deckUp8m_720p.png", "Shot 1 local edit comparison (maint_deck_01 shifted +8.0 m)"),
        (H6_ROOT / "deliverables/passes/shot1_proxy_clay_720p.png", "media/frames/shot1_proxy_clay_720p.png", "Shot 1 true 3D parametric clay proxy"),
        (H6_ROOT / "assets/mattes/h6_shot1_oil_coast_matte.png", "media/frames/h6_shot1_oil_coast_matte.png", "Shot 1 pure elevator-free impasto oil coastal matte plate"),
        (H6_ROOT / "deliverables/frames/h6_shot2_final_unmarked_720p.png", "media/frames/h6_shot2_final_unmarked_720p.png", "Shot 2 Waterfront Upward unmarked 720p gate frame"),
        (H6_ROOT / "deliverables/frames/h6_shot2_shadowOFF_720p.png", "media/frames/h6_shot2_shadowOFF_720p.png", "Shot 2 same-camera Contact Shadows OFF comparison"),
        (H6_ROOT / "deliverables/frames/h6_shot2_localEdit_deckUp8m_720p.png", "media/frames/h6_shot2_localEdit_deckUp8m_720p.png", "Shot 2 local edit comparison (maint_deck_01 shifted +8.0 m)"),
        (H6_ROOT / "deliverables/passes/shot2_proxy_clay_720p.png", "media/frames/shot2_proxy_clay_720p.png", "Shot 2 true 3D parametric clay proxy"),
        (H6_ROOT / "assets/mattes/h6_shot2_oil_coast_matte.png", "media/frames/h6_shot2_oil_coast_matte.png", "Shot 2 pure elevator-free impasto oil coastal matte plate"),
        (H6_ROOT / "tools/run_errata_h5.py", "tools/run_errata_h5.py", "Reproducible H5 errata verification script"),
        (H6_ROOT / "tools/audit_anchor_uv_h6.py", "tools/audit_anchor_uv_h6.py", "Reproducible equatorial anchor UV & compass audit script"),
        (H6_ROOT / "tools/build_and_render_h6.py", "tools/build_and_render_h6.py", "Reproducible Blender 4.0.2 parametric coastal anchor & hybrid compositor script"),
        (H6_ROOT / "tools/audit_and_boards_h6.py", "tools/audit_and_boards_h6.py", "Reproducible H6 continuity audit & 5 QA boards script"),
        (H6_ROOT / "tools/package_h6_v1.py", "tools/package_h6_v1.py", "Reproducible exchange packager, clean-dir verifier & freeze.json writer"),
    ]

    entries: List[Dict[str, object]] = [
        {
            "path": "review_page.html",
            "role": "Standalone offline HTML interactive reviewer (verified from isolated clean directory)",
            "bytes": (EXCHANGE_DIR / "review_page.html").stat().st_size,
            "sha256": sha256_file(EXCHANGE_DIR / "review_page.html"),
        }
    ]
    for src, dst_rel, role in copy_plan:
        assert src.exists(), f"Missing required deliverable for exchange package: {src}"
        dst = EXCHANGE_DIR / dst_rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        entries.append({
            "path": dst_rel,
            "role": role,
            "bytes": dst.stat().st_size,
            "sha256": sha256_file(dst),
        })

    entries.sort(key=lambda e: str(e["path"]))
    return entries


def audit_zero_host_path_leaks() -> None:
    forbidden = "/" + "home/" + "antigravity"
    leaks = []
    for p in H6_ROOT.rglob("*"):
        if p.is_file() and p.suffix.lower() in {".md", ".json", ".html", ".py", ".txt"}:
            txt = p.read_text(encoding="utf-8", errors="ignore")
            if forbidden in txt:
                leaks.append(str(p.relative_to(REPO_ROOT)))
    assert not leaks, f"Hardcoded host path found in committed files: {leaks}"
    print("[H6 Audit] Host-path leak audit PASS (0 files contain hardcoded host home paths).")


def verify_clean_directory_chromium() -> Dict[str, object]:
    """Copy ONLY exchange/elevator_h6_v1/ to an isolated temp dir outside repo & test review_page.html in Headless Chromium."""
    from playwright.sync_api import sync_playwright

    with tempfile.TemporaryDirectory(prefix="h6_clean_verify_") as tmp_str:
        iso_dir = Path(tmp_str) / "elevator_h6_v1"
        shutil.copytree(EXCHANGE_DIR, iso_dir)

        http_404s: List[str] = []

        class QuietHandler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(iso_dir), **kwargs)

            def log_message(self, fmt, *args):
                pass

            def send_error(self, code, message=None, explain=None):
                if code == 404:
                    http_404s.append(self.path)
                super().send_error(code, message, explain)

        httpd = socketserver.TCPServer(("127.0.0.1", 0), QuietHandler)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()

        console_errors: List[str] = []
        page_errors: List[str] = []
        failed_requests: List[str] = []
        checked_buttons: List[str] = []

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
                page = browser.new_page(viewport={"width": 1360, "height": 900})
                page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: page_errors.append(str(e)))
                page.on("response", lambda r: failed_requests.append(f"{r.status} {r.url}") if r.status >= 400 else None)

                page.goto(f"http://127.0.0.1:{port}/review_page.html", wait_until="networkidle")
                page.wait_for_timeout(500)

                for btn_id in [
                    "#btnS1Hero1080", "#btnS1ShOff", "#btnS1Edit", "#btnS1Clay", "#btnS1Matte", "#btnS1Clean",
                    "#btnS2ShOff", "#btnS2Edit", "#btnS2Clay", "#btnS2Matte", "#btnS2Clean",
                ]:
                    page.click(btn_id)
                    page.wait_for_timeout(160)
                    checked_buttons.append(btn_id)

                img_stats = page.evaluate("""() => {
                    const imgs = Array.from(document.querySelectorAll('img'));
                    return {
                        total: imgs.length,
                        broken: imgs.filter(i => !i.complete || i.naturalWidth === 0).map(i => i.getAttribute('src'))
                    };
                }""")
                browser.close()
        finally:
            httpd.shutdown()
            httpd.server_close()

        result = {
            "isolated_temp_dir_tested": True,
            "interactive_buttons_exercised": len(checked_buttons),
            "http_404_count": len(http_404s),
            "failed_requests": failed_requests,
            "console_errors": console_errors,
            "page_errors": page_errors,
            "images_checked": img_stats["total"],
            "broken_images": img_stats["broken"],
            "pass": bool(
                len(http_404s) == 0
                and len(failed_requests) == 0
                and len(console_errors) == 0
                and len(page_errors) == 0
                and len(img_stats["broken"]) == 0
            ),
        }
        print(f"[H6 Clean-Dir Verify] PASS={result['pass']} | imgs={img_stats['total']} broken={len(img_stats['broken'])} | btns={len(checked_buttons)} | 404s={len(failed_requests)}")
        assert result["pass"], f"Clean-directory verification FAILED: {json.dumps(result, indent=2)}"
        return result


def write_freeze_manifest(entries: List[Dict[str, object]], clean_verify: Dict[str, object]) -> Path:
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    audit = json.loads((H6_ROOT / "deliverables/reports/h6_coast_audit.json").read_text(encoding="utf-8"))
    errata = json.loads((H6_ROOT / "errata_h5/errata_h5_audit.json").read_text(encoding="utf-8"))
    uv = json.loads((H6_ROOT / "deliverables/maps/h6_anchor_uv_audit.json").read_text(encoding="utf-8"))

    # Pin all read-only upstream dependencies present in repo (zero duplication!)
    upstream_rel_paths = [
        ("exp_elevator_h5/h5_orbit_spec.json", "f2287c4c03595564b7e9e4a31e2e83c40dddcf3d", "H5 orbital continuity spec & camera endpoints"),
        ("exp_elevator_h5/deliverables/reports/h5_continuity_audit.json", "f2287c4c03595564b7e9e4a31e2e83c40dddcf3d", "Untouched H5 audit JSON verified by errata_h5"),
        ("exp_elevator_h5/deliverables/frames/shot1_global_display_720p.png", "f2287c4c03595564b7e9e4a31e2e83c40dddcf3d", "Untouched H5 Global L0 panorama reference"),
        ("exp_elevator_h5/deliverables/frames/shot1_global_end_approach_720p.png", "f2287c4c03595564b7e9e4a31e2e83c40dddcf3d", "Untouched H5 Global push-in end frame audited in errata_h5"),
        ("exp_elevator_h5/deliverables/frames/shot2_mid_end_841m_720p.png", "f2287c4c03595564b7e9e4a31e2e83c40dddcf3d", "Untouched H5 Shot 2 end frame (eye_y=455 m)"),
        ("exp_elevator_h5/deliverables/frames/shot3_h4b_reused_t1p0_720p.png", "f2287c4c03595564b7e9e4a31e2e83c40dddcf3d", "Untouched H4b reused t=1.00 s frame (f=30)"),
        ("exp_elevator_h5/deliverables/frames/cut_boundaries/cut2_before_s2_f155.png", "f2287c4c03595564b7e9e4a31e2e83c40dddcf3d", "Untouched H5 video cut frame 155"),
        ("exp_elevator_h5/deliverables/frames/cut_boundaries/cut2_after_s3_h4b_f156.png", "f2287c4c03595564b7e9e4a31e2e83c40dddcf3d", "Untouched H5 video cut frame 156"),
        ("exp_elevator_h5/tools/planet_ray_sphere_f64.py", "f2287c4c03595564b7e9e4a31e2e83c40dddcf3d", "H5 float64 equatorial basis & ray-sphere projection module"),
        ("exp_elevator_h4/assets/textures/planet_albedo_land.webp", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "Canonical 1024x512 homeworld albedo audited at UV (0.50, 0.50)"),
        ("exp_elevator_h4/assets/textures/f3_impasto_brush_512.png", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "Canonical H4 impasto oil brushstroke texture unifying 3D materials"),
        ("exp_elevator_h4/assets/meshes/tether_core.glb", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "Canonical 1.30 m continuous carbon tether geometry"),
        ("exp_elevator_h4/assets/meshes/coupling_ring.glb", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "Canonical 24.8 m octagonal tension collar reused at y=+38 m"),
        ("exp_elevator_h4/assets/meshes/standard_segment_core.glb", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "Canonical open dark-graphite central guide truss"),
        ("exp_elevator_h4b/elevator_h4b_spec.json", "cf17f76a196b02902dd302636d5f070f745d43f7", "H4b lighting, palette & 10-seg scale contract"),
    ]
    upstream_deps = []
    for rel_p, commit_sha, role in upstream_rel_paths:
        abs_p = REPO_ROOT / rel_p
        assert abs_p.exists(), f"Missing pinned upstream dependency: {abs_p}"
        upstream_deps.append({
            "path": rel_p,
            "pinned_commit": commit_sha,
            "bytes": abs_p.stat().st_size,
            "sha256": sha256_file(abs_p),
            "role": role,
        })

    editable_sources = []
    for rel_b, role in [
        ("exp_elevator_h6/assets/scenes/h6_coast_anchor_station.blend", "Editable Blender 4.0.2 parametric coastal anchor scene (6 clean collections, 2 locked cameras, movable Root_maint_deck_01)"),
        ("exp_elevator_h6/assets/mattes/h6_shot1_oil_coast_matte.png", "Shot 1 pure elevator-free oil-painting coastal environment matte (1344x756)"),
        ("exp_elevator_h6/assets/mattes/h6_shot2_oil_coast_matte.png", "Shot 2 pure elevator-free oil-painting coastal environment matte (1344x756)"),
        ("exp_elevator_h6/index.html", "Experiment-root interactive reviewer"),
    ]:
        ap = REPO_ROOT / rel_b
        assert ap.exists(), f"Missing editable source: {ap}"
        editable_sources.append({
            "path": rel_b,
            "bytes": ap.stat().st_size,
            "sha256": sha256_file(ap),
            "role": role,
        })

    freeze_obj = {
        "version": "elevator_h6_v1",
        "status": "frozen_verified_pass_offline_cpu_human_review_pending",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "manifest_self_excluded": True,
        "inputs": {
            "upstream_repository": "nancun1145/starfire",
            "parent_commit_h5": "f2287c4c03595564b7e9e4a31e2e83c40dddcf3d",
            "pinned_h4_commit": "d9bd17eeecd9cb7d17a48611d119a113ccb64d72",
            "pinned_h4b_commit": "cf17f76a196b02902dd302636d5f070f745d43f7",
            "reference_h4d_commit_read_only_not_merged": "e248d8eeb1046095da2cfc28f8657a604e52fd97",
            "dependency_recovery_commands": [
                "git checkout f2287c4c03595564b7e9e4a31e2e83c40dddcf3d -- exp_elevator_h5/ exp_elevator_h4b/ exp_elevator_h4/",
                "python3 exp_elevator_h6/tools/run_errata_h5.py",
                "python3 exp_elevator_h6/tools/audit_anchor_uv_h6.py",
                "blender --background --python-exit-code 1 --python exp_elevator_h6/tools/build_and_render_h6.py -- --mode build_and_guides",
                "blender --background --python-exit-code 1 --python exp_elevator_h6/tools/build_and_render_h6.py -- --mode render_passes",
                "blender --background --python-exit-code 1 --python exp_elevator_h6/tools/build_and_render_h6.py -- --mode composite",
                "python3 exp_elevator_h6/tools/audit_and_boards_h6.py",
                "blender --background --python-exit-code 1 --python exp_elevator_h6/tools/build_and_render_h6.py -- --mode hero_1080p",
                "python3 exp_elevator_h6/tools/package_h6_v1.py",
            ],
            "zero_upstream_binary_duplication_policy": True,
            "external_read_only_dependencies_count": len(upstream_deps),
            "external_read_only_dependencies": upstream_deps,
        },
        "clean_directory_boundary": {
            "standalone_from_exchange_dir": [
                "review_page.html (all embedded QA boards, 720p/1080p stills, Shadow OFF/ON, +8.0 m Local Edit, 3D Clay Proxies, Oil Mattes, H5 Errata proof, and Equatorial UV map load cleanly from an isolated copy of exchange/elevator_h6_v1/ with 0 external requests)",
                "REPORT.md, HANDOFF.md, errata_h5/ERRATA_H5.md, errata_h5/errata_h5_audit.json, spec/h6_coast_spec.json, reports/h6_coast_audit.json, reports/h6_anchor_uv_audit.json, concept/CONCEPT_DECISIONS.md",
            ],
            "requires_experiment_root_or_upstream_repo": [
                "exp_elevator_h6/assets/scenes/h6_coast_anchor_station.blend & deliverables/passes/ (editable Blender scene & raw separated passes kept at experiment root, not duplicated into exchange/)",
                "Re-running tools/run_errata_h5.py, audit_anchor_uv_h6.py, or build_and_render_h6.py requires repo root containing read-only exp_elevator_h5/, exp_elevator_h4b/, and exp_elevator_h4/assets/",
            ],
            "experiment_root_editable_sources": editable_sources,
        },
        "conventions": {
            "coordinate_system": spec["coordinate_system"],
            "facility_and_site": spec["facility_and_site"],
            "lighting_and_color_space": {
                "sun_dir_world_sf": spec["lighting_and_palette"]["sun_dir_world_sf"],
                "solar_elevation_deg": spec["lighting_and_palette"]["solar_elevation_deg"],
                "color_management": "Blender 4.0.2 Cycles AgX (exposure 0.10) for 3D parametric facility/shadow/reflection passes composited in sRGB over elevator-free impasto oil-painting coastal environment mattes; PNG 8-bit lossless sRGB",
                "frame_resolutions": {
                    "gate_and_comparisons": "1280x720 (16:9 unmarked)",
                    "hero_establishing_only": "1920x1080 (16:9 unmarked, Shot 1 only after 2-shot 720p gate pass)",
                },
            },
        },
        "summary_gates": {
            "h5_errata_revised_4shot_aligned_pass": errata["revised_global_and_per_shot_alignment"]["revised_overall_3shot_gate_pass"],
            "h5_errata_reversed_arc_ce_caught": errata["errata_1_shot1_end_arc_diagnosis"]["reversed_arc_counterexample"]["caught"],
            "h6_uv_050_050_verified": uv["h5_uv_verification"]["uv_exact_match"],
            "h6_two_shot_720p_gate_pass": audit["overall_2shot_gate_pass"],
            "h6_shot1_tether_px_720p": audit["shots"]["shot1"]["tether_geometry_720p"]["mean_width_px"],
            "h6_shot2_tether_px_720p": audit["shots"]["shot2"]["tether_geometry_720p"]["mean_width_px"],
            "h6_contact_shadow_verified_both_shots": bool(
                audit["shots"]["shot1"]["contact_shadow_off_vs_on"]["contact_shadow_verified"]
                and audit["shots"]["shot2"]["contact_shadow_off_vs_on"]["contact_shadow_verified"]
            ),
            "h6_local_edit_zero_oil_bg_leak_both_shots": bool(
                audit["shots"]["shot1"]["local_edit_deck_up_8m_isolation"]["pure_oil_bg_changed_px"] == 0
                and audit["shots"]["shot2"]["local_edit_deck_up_8m_isolation"]["pure_oil_bg_changed_px"] == 0
            ),
            "h6_842km_10seg_ground_px_720p": audit["ground_visibility_of_842km_10seg_proof"]["h4b_480m_total_tower_px_720p"],
            "clean_directory_chromium_verify": clean_verify,
            "frozen_file_count": len(entries),
            "frozen_total_bytes": sum(int(e["bytes"]) for e in entries),
        },
        "untested_or_pending": {
            "human_visual_review": "待真人观影审片反馈（油画底板与参数化 3D 锚站笔触融合主观认可度）",
            "realtime_engine_hw_gpu_perf": "未测（本轮为离线 Cycles + 分层油画合成实验，未接实时引擎或物理 GPU 性能测试）",
            "structural_and_canon": "未测（海岸港湾/沉箱/检修平台属亚公里级补充设计，非力学平衡仿真、海洋工程施工或世界观正史定稿）",
        },
        "files": entries,
    }

    freeze_path = EXCHANGE_DIR / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    # Verify every file listed in freeze.json bit-for-bit!
    manifest = json.loads(freeze_path.read_text(encoding="utf-8"))
    for item in manifest["files"]:
        fp = EXCHANGE_DIR / item["path"]
        assert fp.exists(), f"Missing frozen file: {fp}"
        assert fp.stat().st_size == item["bytes"], f"Byte mismatch: {fp}"
        assert sha256_file(fp) == item["sha256"], f"SHA mismatch: {fp}"
    assert not any(item["path"] == "freeze.json" for item in manifest["files"]), "freeze.json must exclude itself!"
    f_sha = sha256_file(freeze_path)
    print(f"[H6 Package] Wrote {freeze_path} ({len(entries)} frozen files, {freeze_obj['summary_gates']['frozen_total_bytes']:,} bytes)")
    print(f"[H6 Package] freeze.json SHA-256 = {f_sha}")
    return freeze_path


def main() -> None:
    entries = populate_exchange_and_root_html()
    audit_zero_host_path_leaks()
    clean_verify = verify_clean_directory_chromium()
    write_freeze_manifest(entries, clean_verify)


if __name__ == "__main__":
    main()
