#!/usr/bin/env python3
"""
Starfire H6b — Blind A/B/C Review Portal Generator, Frozen Exchange Packager (elevator_h6b_v1),
Self-Excluded freeze.json Manifest Writer, Host-Path Leak Auditor, and Isolated Clean-Directory
Headless Chromium Verifier.
"""

from __future__ import annotations

import hashlib
import http.server
import json
import shutil
import socketserver
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
H6B_ROOT = SCRIPT_DIR.parent
REPO_ROOT = H6B_ROOT.parent
H6_ROOT = REPO_ROOT / "exp_elevator_h6"
EXCHANGE_DIR = H6B_ROOT / "exchange" / "elevator_h6b_v1"
SPEC_PATH = H6B_ROOT / "h6b_coast_polish_spec.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def render_review_html(mode: str, ctx: Dict[str, object]) -> str:
    """
    Build standalone offline HTML review page featuring:
      - Normal-window 720p BLIND A/B/C switcher (样本 1 / 2 / 3 with reveal toggle!)
      - Explicit per-channel switcher (Tier A / Tier B / Tier C / 1080p B & C / Shadow OFF / +8.0 m Edit B & C / Clay)
      - 1:1 mandatory 4-region detail crop board & painted palm contour mask verification overlay
    """
    if mode == "exchange":
        P = {
            "s1_a": "media/frames/tierA_h6_shot1_720p.png",
            "s1_b": "media/frames/h6b_shot1_tierB_unmarked_720p.png",
            "s1_c": "media/frames/h6b_shot1_tierC_controlledF2_720p.png",
            "s1_b1080": "media/frames/h6b_shot1_tierB_unmarked_1080p.png",
            "s1_c1080": "media/frames/h6b_shot1_tierC_controlledF2_1080p.png",
            "s1_shoff": "media/frames/h6b_shot1_tierB_shadowOFF_720p.png",
            "s1_bedit": "media/frames/h6b_shot1_tierB_localEdit_deckUp8m_720p.png",
            "s1_cedit": "media/frames/h6b_shot1_tierC_localEdit_deckUp8m_720p.png",
            "s1_clay": "media/frames/shot1_proxy_clay_720p.png",
            "s2_a": "media/frames/tierA_h6_shot2_720p.png",
            "s2_b": "media/frames/h6b_shot2_tierB_unmarked_720p.png",
            "s2_c": "media/frames/h6b_shot2_tierC_controlledF2_720p.png",
            "s2_shoff": "media/frames/h6b_shot2_tierB_shadowOFF_720p.png",
            "s2_bedit": "media/frames/h6b_shot2_tierB_localEdit_deckUp8m_720p.png",
            "s2_cedit": "media/frames/h6b_shot2_tierC_localEdit_deckUp8m_720p.png",
            "s2_clay": "media/frames/shot2_proxy_clay_720p.png",
            "b0": "media/boards/h6b_shot1_fg_cliff_mask_overlay_verify.png",
            "b1": "media/boards/board_01_tiers_A_B_C_720p_overview.png",
            "b2": "media/boards/board_02_1to1_detail_crops_4_defects.png",
            "b3": "media/boards/board_03_waterline_contact_shadow_and_reflection.png",
            "b4": "media/boards/board_04_local_edit_deck_shift_8m_cost.png",
            "report": "REPORT.md",
            "handoff": "HANDOFF.md",
            "freeze": "freeze.json",
            "badge": "独立冻结交接包 · exchange/elevator_h6b_v1（100% 离线可独立打开 · 含 A/B/C 盲切台）",
        }
    else:
        P = {
            "s1_a": "../exp_elevator_h6/deliverables/frames/h6_shot1_final_unmarked_720p.png",
            "s1_b": "deliverables/frames/h6b_shot1_tierB_unmarked_720p.png",
            "s1_c": "deliverables/frames/h6b_shot1_tierC_controlledF2_720p.png",
            "s1_b1080": "deliverables/frames/h6b_shot1_tierB_unmarked_1080p.png",
            "s1_c1080": "deliverables/frames/h6b_shot1_tierC_controlledF2_1080p.png",
            "s1_shoff": "deliverables/frames/h6b_shot1_tierB_shadowOFF_720p.png",
            "s1_bedit": "deliverables/frames/h6b_shot1_tierB_localEdit_deckUp8m_720p.png",
            "s1_cedit": "deliverables/frames/h6b_shot1_tierC_localEdit_deckUp8m_720p.png",
            "s1_clay": "deliverables/passes/shot1_proxy_clay_720p.png",
            "s2_a": "../exp_elevator_h6/deliverables/frames/h6_shot2_final_unmarked_720p.png",
            "s2_b": "deliverables/frames/h6b_shot2_tierB_unmarked_720p.png",
            "s2_c": "deliverables/frames/h6b_shot2_tierC_controlledF2_720p.png",
            "s2_shoff": "deliverables/frames/h6b_shot2_tierB_shadowOFF_720p.png",
            "s2_bedit": "deliverables/frames/h6b_shot2_tierB_localEdit_deckUp8m_720p.png",
            "s2_cedit": "deliverables/frames/h6b_shot2_tierC_localEdit_deckUp8m_720p.png",
            "s2_clay": "deliverables/passes/shot2_proxy_clay_720p.png",
            "b0": "deliverables/boards/h6b_shot1_fg_cliff_mask_overlay_verify.png",
            "b1": "deliverables/boards/board_01_tiers_A_B_C_720p_overview.png",
            "b2": "deliverables/boards/board_02_1to1_detail_crops_4_defects.png",
            "b3": "deliverables/boards/board_03_waterline_contact_shadow_and_reflection.png",
            "b4": "deliverables/boards/board_04_local_edit_deck_shift_8m_cost.png",
            "report": "REPORT.md",
            "handoff": "HANDOFF.md",
            "freeze": "exchange/elevator_h6b_v1/freeze.json",
            "badge": "实验根目录审片入口 · exp_elevator_h6b（同源指向实时产物与只读 H6 基线）",
        }

    audit = ctx["audit"]
    tc_audit = ctx["tier_c_audit"]
    s1 = audit["shots"]["shot1"]
    s2 = audit["shots"]["shot2"]
    fg = audit["shot1_fg_painted_mask_vs_h6_ellipsoid"]
    gate_pass = audit["overall_h6b_gate_pass"]

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>星火 05 · H6b 海岸锚站悬浮感消除与 Style E 油画质感弥合审片台</title>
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
      margin: 0; padding: 0;
      background: var(--bg); color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Noto Sans CJK SC", sans-serif;
      line-height: 1.55;
    }}
    .wrap {{ max-width: 1460px; margin: 0 auto; padding: 22px 20px 64px; }}
    header {{
      background: linear-gradient(135deg, #131c2e 0%, #0e1422 100%);
      border: 1px solid var(--border); border-radius: 12px;
      padding: 20px 24px; margin-bottom: 20px;
    }}
    .badge {{
      display: inline-block; font-size: 12px; font-weight: 600;
      padding: 4px 10px; border-radius: 999px;
      background: rgba(224, 166, 62, 0.16); color: #ffd98a;
      border: 1px solid rgba(224, 166, 62, 0.42); margin-bottom: 8px;
    }}
    h1 {{ margin: 0 0 8px; font-size: 25px; }}
    h2 {{ margin: 26px 0 10px; font-size: 19px; border-left: 4px solid var(--ochre); padding-left: 10px; }}
    h3 {{ margin: 12px 0 6px; font-size: 15px; color: var(--blue); }}
    p, li {{ color: var(--muted); font-size: 14px; }}
    strong {{ color: var(--text); }}
    .nav-links {{ display: flex; flex-wrap: wrap; gap: 10px; margin-top: 12px; }}
    .nav-links a {{
      color: var(--text); text-decoration: none; font-size: 13px;
      padding: 6px 12px; background: var(--panel-2); border: 1px solid var(--border); border-radius: 7px;
    }}
    .nav-links a:hover {{ border-color: var(--blue); color: var(--blue); }}
    .kpi-grid {{
      display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 12px; margin: 14px 0 22px;
    }}
    .kpi {{
      background: var(--panel); border: 1px solid var(--border);
      border-radius: 10px; padding: 13px 15px;
    }}
    .kpi .k {{ font-size: 12px; color: var(--muted); }}
    .kpi .v {{ font-size: 19px; font-weight: 700; margin-top: 4px; }}
    .pass {{ color: var(--green); }}
    .warn {{ color: var(--ochre); }}
    .fail {{ color: var(--red); }}
    .card {{
      background: var(--panel); border: 1px solid var(--border);
      border-radius: 12px; padding: 18px; margin-bottom: 20px;
    }}
    .split-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(560px, 1fr)); gap: 16px; }}
    .btn-row {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 10px 0 12px; align-items: center; }}
    button.sw {{
      cursor: pointer; background: var(--panel-2); color: var(--muted);
      border: 1px solid var(--border); border-radius: 7px;
      padding: 7px 12px; font-size: 13px; font-weight: 600;
    }}
    button.sw.active {{
      background: rgba(224, 166, 62, 0.22); color: #ffe2a4; border-color: var(--ochre);
    }}
    button.sw.blind-btn.active {{
      background: rgba(72, 168, 246, 0.22); color: #cceaff; border-color: var(--blue);
    }}
    button.sw:hover {{ border-color: var(--blue); color: var(--text); }}
    .reveal-box {{
      margin-top: 10px; padding: 10px 14px; border-radius: 8px;
      background: #0e1626; border: 1px dashed var(--border); font-size: 13px; color: var(--muted);
    }}
    figure {{
      margin: 0; background: #080b12; border: 1px solid var(--border);
      border-radius: 8px; overflow: hidden;
    }}
    figure img {{ display: block; width: 100%; height: auto; }}
    figcaption {{
      padding: 10px 12px; font-size: 13px; color: var(--muted);
      background: #0f1522; border-top: 1px solid var(--border);
    }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 13px; }}
    th, td {{ padding: 9px 10px; border: 1px solid var(--border); text-align: left; vertical-align: top; }}
    th {{ background: var(--panel-2); color: var(--text); }}
    td {{ color: var(--muted); }}
    code {{
      background: rgba(255,255,255,0.07); padding: 1px 5px; border-radius: 4px;
      color: #d6e6ff; font-size: 12px;
    }}
  </style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="badge">{P["badge"]}</div>
    <h1>星火 05 · H6b 消除海岸锚站悬浮感并弥合油画质感断层（A / B / C 三档对照）</h1>
    <p>
      <strong>严守不可变契约</strong>：锁定 H6 站点 <code>anchor_eq_coast_01</code>、<code>+Y</code> 垂直主缆、太阳 <code>[+0.7801, +0.3401, +0.5251]</code>、双机位与两张只读无电梯油画底板像素，零重画底板、零改机位。定点修复 R13 审出的水陆悬浮感、镜 1 椭球软切穿帮与素模油画断层，实测对照 <strong>A 档（旧 H6） / B 档（纯确定性 3D+Style E F1） / C 档（受控局部 F2 遮罩锁死）</strong>。
    </p>
    <div class="nav-links">
      <a href="#blind-ab">1. A/B/C 正常画幅盲切台</a>
      <a href="#channel-ab">2. 明牌逐通道审片台</a>
      <a href="#crops-1to1">3. 4 处必查 1:1 局部放大</a>
      <a href="#fg-mask">4. 镜 1 实绘椰林遮罩核验</a>
      <a href="#waterline">5. 接触影 / 3D 水线 / 反射</a>
      <a href="#local-edit">6. +8m 局部改动与 B vs C 成本</a>
      <a href="{P['report']}">REPORT.md</a>
      <a href="{P['handoff']}">HANDOFF.md</a>
      <a href="{P['freeze']}">freeze.json</a>
    </div>
  </header>

  <div class="kpi-grid">
    <div class="kpi">
      <div class="k">H6b 量化门禁总检</div>
      <div class="v {'pass' if gate_pass else 'fail'}">{'PASS (全项过关 → 已补主镜 1080p)' if gate_pass else 'FAIL'}</div>
    </div>
    <div class="kpi">
      <div class="k">镜 2 向阳右 − 背阴左亮度</div>
      <div class="v pass">A {s2['chiaroscuro_tierA_h6']['right_minus_left_lum']:+.1f} → B {s2['chiaroscuro_tierB_h6b']['right_minus_left_lum']:+.1f} / C {s2['tierC_controlledF2']['chiaroscuro']['right_minus_left_lum']:+.1f}</div>
    </div>
    <div class="kpi">
      <div class="k">水线湿暗对比度提升（相对 H6）</div>
      <div class="v pass">镜1 {s1['waterline_darkening_gain_vs_h6_lum']:+.1f} / 镜2 {s2['waterline_darkening_gain_vs_h6_lum']:+.1f} lum</div>
    </div>
    <div class="kpi">
      <div class="k">水面反射可见度提升（相对 H6）</div>
      <div class="v pass">镜1 {s1['reflection_visibility_gain_vs_h6_rgb']:+.1f} / 镜2 {s2['reflection_visibility_gain_vs_h6_rgb']:+.1f} RGB</div>
    </div>
    <div class="kpi">
      <div class="k">镜 1 遮罩沙滩泄漏占比</div>
      <div class="v pass">H6 {fg['h6_old_ellipsoid_mask_720p']['bright_sand_leak_ratio_pct']}% → H6b {fg['h6b_exact_painted_contour_720p']['bright_sand_leak_ratio_pct']}%</div>
    </div>
    <div class="kpi">
      <div class="k">+8.0 m 改动纯油画背景泄漏</div>
      <div class="v pass">B 档 {s1['local_edit_deck_up_8m_tierB']['pure_oil_bg_changed_px']} px / C 档 {s1['tierC_controlledF2']['local_edit_deck_up_8m_bg_leak_px']} px</div>
    </div>
  </div>

  <section id="blind-ab" class="card">
    <h2>1. 三档正常画幅 720p 盲切审片台（先盲看观感，再一键揭晓 A / B / C）</h2>
    <p>为避免先入为主，下方将 <strong>A 档（旧 H6）</strong>、<strong>B 档（纯 3D + Style E F1）</strong> 与 <strong>C 档（受控局部 F2）</strong> 打乱编号为 <code>样本 1 / 2 / 3</code>（同机位 720p 无字成片），点击切换并盲判水陆接地感与油画融合度，最后点击“揭晓盲测编号”。</p>
    <div class="btn-row">
      <button id="btnBlindShot1" class="sw blind-btn active" onclick="setBlindShot('shot1', this)">当前镜头：镜 1（海岸建立镜）</button>
      <button id="btnBlindShot2" class="sw blind-btn" onclick="setBlindShot('shot2', this)">当前镜头：镜 2（临水仰看镜）</button>
      <span style="margin:0 6px;color:var(--border)">|</span>
      <button id="btnBlind1" class="sw active" onclick="setBlindSample(0, this)">样本 1</button>
      <button id="btnBlind2" class="sw" onclick="setBlindSample(1, this)">样本 2</button>
      <button id="btnBlind3" class="sw" onclick="setBlindSample(2, this)">样本 3</button>
      <button id="btnBlindReveal" class="sw" style="margin-left:auto;border-color:var(--green);color:#8cf2b8;" onclick="toggleBlindReveal()">揭晓盲测编号</button>
    </div>
    <figure>
      <img id="img_blind" src="{P['s1_b']}" alt="Blind A/B/C Frame" />
      <figcaption id="cap_blind">盲切模式 · 镜 1 · 当前查看：样本 1（档位已隐藏，点击右上“揭晓盲测编号”查看真实身份）</figcaption>
    </figure>
    <div id="blindRevealBox" class="reveal-box" style="display:none;">
      <strong>盲测揭晓</strong>：
      镜 1：样本 1 = <strong>B 档（纯 3D + Style E F1）</strong> ｜ 样本 2 = <strong>A 档（旧 H6 基线）</strong> ｜ 样本 3 = <strong>C 档（受控局部 F2 遮罩锁死）</strong>；
      镜 2：样本 1 = <strong>C 档（受控局部 F2 遮罩锁死）</strong> ｜ 样本 2 = <strong>B 档（纯 3D + Style E F1）</strong> ｜ 样本 3 = <strong>A 档（旧 H6 基线）</strong>。
    </div>
  </section>

  <section id="channel-ab" class="card">
    <h2>2. 明牌双镜逐通道对照台（720p / 主镜 1080p / 接触影 OFF / +8.0 m 改动 / 3D 白模）</h2>
    <div class="split-2">
      <div>
        <h3>镜 1 · 海岸建立镜（同机位切换 A / B / C / 1080p / 局部改动）</h3>
        <div class="btn-row">
          <button id="btnS1A" class="sw" onclick="setCh('s1','{P['s1_a']}','镜 1 · A 档（旧 H6 基线 720p：左下椭球软切 + 左侧无桩窄条）',this)">A 档旧 H6</button>
          <button id="btnS1B" class="sw" onclick="setCh('s1','{P['s1_b']}','镜 1 · B 档（纯确定性 3D + Style E F1 720p：精确椰林遮罩 + 入水桥墩 + 护岸块石 + 带桩栈桥）',this)">B 档 720p</button>
          <button id="btnS1C" class="sw active" onclick="setCh('s1','{P['s1_c']}','镜 1 · C 档（受控局部 F2 遮罩锁死 720p：设施与水线厚涂笔触融合，外围油画底板 0 px 变动）',this)">C 档 720p</button>
          <button id="btnS1B1080" class="sw" onclick="setCh('s1','{P['s1_b1080']}','镜 1 · B 档 1080p 高清（纯 3D+F1 确定性成品）',this)">B 档 1080p</button>
          <button id="btnS1C1080" class="sw" onclick="setCh('s1','{P['s1_c1080']}','镜 1 · C 档 1080p 高清主成品（双镜 720p 过关后补渲，0 px 背景泄漏）',this)">C 档 1080p 主成品</button>
          <button id="btnS1ShOff" class="sw" onclick="setCh('s1','{P['s1_shoff']}','镜 1 · B 档接触影 OFF（同机位对比）',this)">接触影 OFF</button>
          <button id="btnS1BEdit" class="sw" onclick="setCh('s1','{P['s1_bedit']}','镜 1 · B 档局部改动：平台 +8.0 m（自动重渲 3D/影/水影，背景 0 px 变动）',this)">B 档 +8m</button>
          <button id="btnS1CEdit" class="sw" onclick="setCh('s1','{P['s1_cedit']}','镜 1 · C 档局部改动：平台 +8.0 m（差异遮罩锁死，背景 0 px 且未动设施 0 px 漂移）',this)">C 档 +8m</button>
          <button id="btnS1Clay" class="sw" onclick="setCh('s1','{P['s1_clay']}','镜 1 · H6b 升级后真三维白模代理（6 对桥墩 + 68 块块石 + 钢护栏 + 细化建筑）',this)">3D 白模</button>
        </div>
        <figure>
          <img id="img_s1" src="{P['s1_c']}" alt="H6b Shot 1" />
          <figcaption id="cap_s1">镜 1 · C 档（受控局部 F2 遮罩锁死 720p：设施与水线厚涂笔触融合，外围油画底板 0 px 变动）</figcaption>
        </figure>
      </div>
      <div>
        <h3>镜 2 · 临水仰看镜（同机位切换 A / B / C / 接触影 / 局部改动）</h3>
        <div class="btn-row">
          <button id="btnS2A" class="sw" onclick="setCh('s2','{P['s2_a']}','镜 2 · A 档（旧 H6 基线 720p：无桥墩悬浮 + 上墙白边 + 明暗偏平 R-L=-0.2）',this)">A 档旧 H6</button>
          <button id="btnS2B" class="sw" onclick="setCh('s2','{P['s2_b']}','镜 2 · B 档（纯确定性 3D + Style E F1 720p：2 对可见入水桥墩 + 68 块护岸石 + R-L=+12.1）',this)">B 档 720p</button>
          <button id="btnS2C" class="sw active" onclick="setCh('s2','{P['s2_c']}','镜 2 · C 档（受控局部 F2 遮罩锁死 720p：礁石/堤坝/陶瓷厚涂融合 + 水线湿暗 37.3 lum + 0 px 外围泄漏）',this)">C 档 720p</button>
          <button id="btnS2ShOff" class="sw" onclick="setCh('s2','{P['s2_shoff']}','镜 2 · B 档接触影 OFF（同机位对比，实测差值 60,394 px）',this)">接触影 OFF</button>
          <button id="btnS2BEdit" class="sw" onclick="setCh('s2','{P['s2_bedit']}','镜 2 · B 档局部改动：平台 +8.0 m（背景 0 px 变动）',this)">B 档 +8m</button>
          <button id="btnS2CEdit" class="sw" onclick="setCh('s2','{P['s2_cedit']}','镜 2 · C 档局部改动：平台 +8.0 m（差异遮罩锁死，背景 0 px 且未动设施 0 px 漂移）',this)">C 档 +8m</button>
          <button id="btnS2Clay" class="sw" onclick="setCh('s2','{P['s2_clay']}','镜 2 · H6b 升级后真三维白模代理（细化卡车/控制亭/桁架/护栏/桥墩）',this)">3D 白模</button>
        </div>
        <figure>
          <img id="img_s2" src="{P['s2_c']}" alt="H6b Shot 2" />
          <figcaption id="cap_s2">镜 2 · C 档（受控局部 F2 遮罩锁死 720p：礁石/堤坝/陶瓷厚涂融合 + 水线湿暗 37.3 lum + 0 px 外围泄漏）</figcaption>
        </figure>
      </div>
    </div>
  </section>

  <section id="crops-1to1" class="card">
    <h2>3. 全图 A/B/C 总览与四处必查局部 1:1 放大对照板</h2>
    <div style="display:grid;gap:16px;">
      <figure>
        <img src="{P['b1']}" alt="Board 01 A vs B vs C 720p" />
        <figcaption>Board 01：同机位 A 档（旧 H6） vs B 档（纯 3D + Style E F1） vs C 档（受控局部 F2）全画幅对照。</figcaption>
      </figure>
      <figure>
        <img src="{P['b2']}" alt="Board 02 1:1 Mandatory Crops" />
        <figcaption>Board 02（4 处必查 1:1 放大）：① 镜 1 左下接岸引桥与椰林实绘遮罩；② 镜 2 沉箱水线块石/湿暗/碎浪与入水桥墩；③ 镜 2 右侧向阳与左侧背阴明暗分组；④ 勤务车/控制亭/护栏/码头吊机细节。</figcaption>
      </figure>
    </div>
  </section>

  <section id="fg-mask" class="card">
    <h2>4. 镜 1 精确前景椰林/灌木遮罩叠画核验（废除旧椭球软切穿帮）</h2>
    <figure>
      <img src="{P['b0']}" alt="Shot 1 Painted Foliage Mask Verification" />
      <figcaption>旧 H6 椭球遮罩吞噬沙滩/浪花达 <strong>{fg['h6_old_ellipsoid_mask_720p']['bright_sand_leak_ratio_pct']}%</strong>（<code>{fg['h6_old_ellipsoid_mask_720p']['bright_sand_or_surf_leak_px']:,} px</code>）；H6b 改从只读油画底板精准提取椰叶与灌木实绘轮廓，沙滩泄漏降至 <strong>{fg['h6b_exact_painted_contour_720p']['bright_sand_leak_ratio_pct']}%</strong>（仅绿叶内部高光点），边界亮度跃变达 <strong>+{fg['h6b_exact_painted_contour_720p']['boundary_lum_contrast_out_minus_in']} lum</strong>。</figcaption>
    </figure>
  </section>

  <section id="waterline" class="card">
    <h2>5. 3D 波浪海面切片、真 3D 水线浸泡蒙版、Z 裁剪平面反射与接触影</h2>
    <figure>
      <img src="{P['b3']}" alt="Waterline and Contact Shadow Board" />
      <figcaption>Board 03：Cycles 3D 波浪海面 Holdout 物理切平水下几何，真 3D 水线蒙版（青色）严格锁在海面 0–1.25 m（彻底消灭 H6 上墙假白边），水下 <code>Z &lt; -4.2 m</code> 裁剪使水面反射完整呈现沉箱、桥墩、陶瓷斜撑与赭金平台。</figcaption>
    </figure>
  </section>

  <section id="local-edit" class="card">
    <h2>6. 平台 +8.0 m 局部改动验证与 B 档 vs C 档真实改型成本对比</h2>
    <figure>
      <img src="{P['b4']}" alt="Local Edit +8.0m Board" />
      <figcaption>Board 04：将 <code>Root_maint_deck_01</code> 抬升 <code>+8.0 m</code> 后，B 档纯油画背景变动严格 <strong>0 px</strong>（镜 1 设施/水影变动 <code>{s1['local_edit_deck_up_8m_tierB']['total_3d_and_reflection_changed_px']:,} px</code>，镜 2 <code>{s2['local_edit_deck_up_8m_tierB']['total_3d_and_reflection_changed_px']:,} px</code>）。</figcaption>
    </figure>
    <table>
      <thead>
        <tr>
          <th>管线方案</th>
          <th>正常画幅 / 1:1 视觉表现</th>
          <th>结构改型（如平台 +8.0 m）追加成本（实测）</th>
          <th>适用阶段建议</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td><strong>B 档（纯确定性 3D + Style E F1）</strong></td>
          <td>彻底消灭悬浮、软切穿帮与明暗偏平（镜 2 R−L <code>+12.1</code>）；近看 1:1 时低面数块石三角面与素洁平面仍略带 3D 感</td>
          <td><strong>零 AI 返工</strong>：改 <code>.blend</code> → 重渲 3D 通道（单镜 ~55–120 s CPU）→ 自动合成；纯油画背景泄漏 <strong>0 px</strong>，未动 3D 设施漂移 <strong>0 px</strong></td>
          <td>日常方案迭代、机位与建筑评审、结构高频修改期（管线主力）</td>
        </tr>
        <tr>
          <td><strong>C 档（B 档 + 受控局部 F2 遮罩锁死）</strong></td>
          <td><strong>达到 Style E 成品油画融合水准</strong>：块石、沉箱砖缝、碎浪、陶瓷与卡车均获得一致的厚涂油画笔触；严格遮罩保证外围油画底板 <strong>0 px</strong> 变动且主缆几何零弯曲</td>
          <td><strong>需追加局部精绘 + 差异遮罩锁死</strong>：除重渲 B 档 3D 外，每镜需补跑 1 次局部 F2（~15–20 s）并用 <code>|B_edit − B_base|</code> 差异遮罩局部回填（若不加差异遮罩而直接全设施重绘，实测会在未动部位产生 <strong>{tc_audit['shots']['shot1']['local_edit_8m_tierC']['naive_full_f2_unmoved_fac_drift_px_gt10']:,} / {tc_audit['shots']['shot2']['local_edit_8m_tierC']['naive_full_f2_unmoved_fac_drift_px_gt10']:,} px</strong> 笔触漂移；加差异遮罩后未动设施漂移 <strong>0 px</strong>、背景泄漏 <strong>0 px</strong>）</td>
          <td>最终定稿出图、宣传主视觉、对 1:1 油画质感有严格要求的静态/关键帧交付</td>
        </tr>
      </tbody>
    </table>
  </section>
</div>
<script>
  const BLIND_MAP = {{
    shot1: [
      {{ src: "{P['s1_b']}", real: "B 档（纯 3D + Style E F1）" }},
      {{ src: "{P['s1_a']}", real: "A 档（旧 H6 基线）" }},
      {{ src: "{P['s1_c']}", real: "C 档（受控局部 F2 遮罩锁死）" }}
    ],
    shot2: [
      {{ src: "{P['s2_c']}", real: "C 档（受控局部 F2 遮罩锁死）" }},
      {{ src: "{P['s2_b']}", real: "B 档（纯 3D + Style E F1）" }},
      {{ src: "{P['s2_a']}", real: "A 档（旧 H6 基线）" }}
    ]
  }};
  let blindShot = "shot1";
  let blindIdx = 0;
  let blindRevealed = false;

  function renderBlind() {{
    const item = BLIND_MAP[blindShot][blindIdx];
    document.getElementById("img_blind").src = item.src;
    const shotName = blindShot === "shot1" ? "镜 1（海岸建立镜）" : "镜 2（临水仰看镜）";
    const idTxt = blindRevealed ? ("真实身份：" + item.real) : "档位已隐藏，点击右上“揭晓盲测编号”查看真实身份";
    document.getElementById("cap_blind").textContent = "盲切模式 · " + shotName + " · 当前查看：样本 " + (blindIdx + 1) + "（" + idTxt + "）";
  }}
  function setBlindShot(s, btn) {{
    blindShot = s;
    document.getElementById("btnBlindShot1").classList.toggle("active", s === "shot1");
    document.getElementById("btnBlindShot2").classList.toggle("active", s === "shot2");
    renderBlind();
  }}
  function setBlindSample(idx, btn) {{
    blindIdx = idx;
    ["btnBlind1","btnBlind2","btnBlind3"].forEach((id, i) => document.getElementById(id).classList.toggle("active", i === idx));
    renderBlind();
  }}
  function toggleBlindReveal() {{
    blindRevealed = !blindRevealed;
    document.getElementById("blindRevealBox").style.display = blindRevealed ? "block" : "none";
    document.getElementById("btnBlindReveal").textContent = blindRevealed ? "隐藏盲测编号" : "揭晓盲测编号";
    renderBlind();
  }}
  function setCh(shot, src, cap, btn) {{
    document.getElementById("img_" + shot).src = src;
    document.getElementById("cap_" + shot).textContent = cap;
    Array.from(btn.parentElement.querySelectorAll("button.sw")).forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
  }}
</script>
</body>
</html>
"""


def populate_exchange_and_root_html() -> List[Dict[str, object]]:
    audit = json.loads((H6B_ROOT / "deliverables/reports/h6b_polish_audit.json").read_text(encoding="utf-8"))
    tc_audit = json.loads((H6B_ROOT / "deliverables/reports/h6b_tierC_f2_audit.json").read_text(encoding="utf-8"))
    ctx = {"audit": audit, "tier_c_audit": tc_audit}

    (H6B_ROOT / "index.html").write_text(render_review_html("root", ctx), encoding="utf-8")

    if EXCHANGE_DIR.exists():
        shutil.rmtree(EXCHANGE_DIR)
    EXCHANGE_DIR.mkdir(parents=True, exist_ok=True)
    (EXCHANGE_DIR / "review_page.html").write_text(render_review_html("exchange", ctx), encoding="utf-8")

    # Curated standalone exchange bundle (includes ONLY the 2 Tier A baseline PNGs needed for offline A/B/C blind switch; ZERO upstream GLB/video/H5 duplication!)
    copy_plan: List[Tuple[Path, str, str]] = [
        (H6B_ROOT / "REPORT.md", "REPORT.md", "Main Chinese H6b polish report, A/B/C verdict, Style E minimum steps & cost"),
        (H6B_ROOT / "HANDOFF.md", "HANDOFF.md", "H6b handoff boundary & reproduction guide"),
        (H6B_ROOT / "h6b_coast_polish_spec.json", "spec/h6b_coast_polish_spec.json", "Canonical H6b locked contracts & R13 defect fix spec"),
        (H6B_ROOT / "deliverables/reports/h6b_polish_audit.json", "reports/h6b_polish_audit.json", "Quantitative gate audit (chiaroscuro, waterline darkening, reflection gain, +8m edit leak)"),
        (H6B_ROOT / "deliverables/reports/h6b_tierC_f2_audit.json", "reports/h6b_tierC_f2_audit.json", "Tier C controlled F2 mask-lock & delta-locked vs naive edit drift audit"),
        (H6B_ROOT / "assets/masks/shot1_fg_mask_audit.json", "reports/shot1_fg_mask_audit.json", "Shot 1 painted palm contour mask vs old H6 ellipsoid sand-leak audit"),
        (H6B_ROOT / "deliverables/passes/render_passes_720p_timing.json", "reports/render_passes_720p_timing.json", "Measured CPU wall time for H6b 720p passes"),
        (H6B_ROOT / "deliverables/passes/render_hero_1080p_timing.json", "reports/render_hero_1080p_timing.json", "Measured CPU wall time for Shot 1 1080p hero passes"),
        (H6B_ROOT / "deliverables/boards/h6b_shot1_fg_cliff_mask_overlay_verify.png", "media/boards/h6b_shot1_fg_cliff_mask_overlay_verify.png", "Shot 1 foreground painted palm contour vs old H6 ellipsoid overlay verification"),
        (H6B_ROOT / "deliverables/boards/board_01_tiers_A_B_C_720p_overview.png", "media/boards/board_01_tiers_A_B_C_720p_overview.png", "Board 1: Full-frame 720p Tier A vs Tier B vs Tier C comparison"),
        (H6B_ROOT / "deliverables/boards/board_02_1to1_detail_crops_4_defects.png", "media/boards/board_02_1to1_detail_crops_4_defects.png", "Board 2: Mandatory 1:1 detail crops on all 4 R13 regions (A vs B vs C)"),
        (H6B_ROOT / "deliverables/boards/board_03_waterline_contact_shadow_and_reflection.png", "media/boards/board_03_waterline_contact_shadow_and_reflection.png", "Board 3: Contact Shadow OFF vs ON + 3D waterline mask & Z-clipped reflection"),
        (H6B_ROOT / "deliverables/boards/board_04_local_edit_deck_shift_8m_cost.png", "media/boards/board_04_local_edit_deck_shift_8m_cost.png", "Board 4: +8.0 m maint_deck_01 local edit isolation (0 px oil bg leak)"),
        (H6_ROOT / "deliverables/frames/h6_shot1_final_unmarked_720p.png", "media/frames/tierA_h6_shot1_720p.png", "Read-only Tier A baseline (H6 Shot 1 720p) bundled solely for standalone offline blind A/B/C comparison"),
        (H6_ROOT / "deliverables/frames/h6_shot2_final_unmarked_720p.png", "media/frames/tierA_h6_shot2_720p.png", "Read-only Tier A baseline (H6 Shot 2 720p) bundled solely for standalone offline blind A/B/C comparison"),
        (H6B_ROOT / "deliverables/frames/h6b_shot1_tierB_unmarked_720p.png", "media/frames/h6b_shot1_tierB_unmarked_720p.png", "Shot 1 Tier B (pure 3D + Style E F1) 720p unmarked"),
        (H6B_ROOT / "deliverables/frames/h6b_shot1_tierC_controlledF2_720p.png", "media/frames/h6b_shot1_tierC_controlledF2_720p.png", "Shot 1 Tier C (controlled local F2 mask-locked) 720p unmarked"),
        (H6B_ROOT / "deliverables/frames/h6b_shot1_tierB_unmarked_1080p.png", "media/frames/h6b_shot1_tierB_unmarked_1080p.png", "Shot 1 Tier B 1080p hero unmarked"),
        (H6B_ROOT / "deliverables/frames/h6b_shot1_tierC_controlledF2_1080p.png", "media/frames/h6b_shot1_tierC_controlledF2_1080p.png", "Shot 1 Tier C 1080p hero unmarked (final visual winner, 0 px outer bg leak)"),
        (H6B_ROOT / "deliverables/frames/h6b_shot1_tierB_shadowOFF_720p.png", "media/frames/h6b_shot1_tierB_shadowOFF_720p.png", "Shot 1 Tier B contact shadow OFF comparison"),
        (H6B_ROOT / "deliverables/frames/h6b_shot1_tierB_localEdit_deckUp8m_720p.png", "media/frames/h6b_shot1_tierB_localEdit_deckUp8m_720p.png", "Shot 1 Tier B +8.0 m local edit comparison"),
        (H6B_ROOT / "deliverables/frames/h6b_shot1_tierC_localEdit_deckUp8m_720p.png", "media/frames/h6b_shot1_tierC_localEdit_deckUp8m_720p.png", "Shot 1 Tier C +8.0 m delta-locked local edit comparison"),
        (H6B_ROOT / "deliverables/passes/shot1_proxy_clay_720p.png", "media/frames/shot1_proxy_clay_720p.png", "Shot 1 H6b upgraded 3D parametric clay proxy"),
        (H6B_ROOT / "deliverables/frames/h6b_shot2_tierB_unmarked_720p.png", "media/frames/h6b_shot2_tierB_unmarked_720p.png", "Shot 2 Tier B (pure 3D + Style E F1) 720p unmarked"),
        (H6B_ROOT / "deliverables/frames/h6b_shot2_tierC_controlledF2_720p.png", "media/frames/h6b_shot2_tierC_controlledF2_720p.png", "Shot 2 Tier C (controlled local F2 mask-locked) 720p unmarked"),
        (H6B_ROOT / "deliverables/frames/h6b_shot2_tierB_shadowOFF_720p.png", "media/frames/h6b_shot2_tierB_shadowOFF_720p.png", "Shot 2 Tier B contact shadow OFF comparison"),
        (H6B_ROOT / "deliverables/frames/h6b_shot2_tierB_localEdit_deckUp8m_720p.png", "media/frames/h6b_shot2_tierB_localEdit_deckUp8m_720p.png", "Shot 2 Tier B +8.0 m local edit comparison"),
        (H6B_ROOT / "deliverables/frames/h6b_shot2_tierC_localEdit_deckUp8m_720p.png", "media/frames/h6b_shot2_tierC_localEdit_deckUp8m_720p.png", "Shot 2 Tier C +8.0 m delta-locked local edit comparison"),
        (H6B_ROOT / "deliverables/passes/shot2_proxy_clay_720p.png", "media/frames/shot2_proxy_clay_720p.png", "Shot 2 H6b upgraded 3D parametric clay proxy"),
        (H6B_ROOT / "tools/extract_fg_cliff_mask_h6b.py", "tools/extract_fg_cliff_mask_h6b.py", "Reproducible Shot 1 painted foliage contour mask extractor"),
        (H6B_ROOT / "tools/build_and_render_h6b.py", "tools/build_and_render_h6b.py", "Reproducible Style E Blender 4.0.2 builder, pass renderer & Tier B compositor"),
        (H6B_ROOT / "tools/build_tier_c_controlled_f2.py", "tools/build_tier_c_controlled_f2.py", "Reproducible Tier C strict mask-locked F2 compositor & delta-edit auditor"),
        (H6B_ROOT / "tools/audit_and_boards_h6b.py", "tools/audit_and_boards_h6b.py", "Reproducible H6b quantitative audit & 1:1 boards generator"),
        (H6B_ROOT / "tools/package_h6b_v1.py", "tools/package_h6b_v1.py", "Reproducible H6b blind review portal, packager, Chromium verifier & freeze.json writer"),
    ]

    entries: List[Dict[str, object]] = [
        {
            "path": "review_page.html",
            "role": "Standalone offline HTML blind A/B/C & per-channel reviewer (verified from isolated clean directory)",
            "bytes": (EXCHANGE_DIR / "review_page.html").stat().st_size,
            "sha256": sha256_file(EXCHANGE_DIR / "review_page.html"),
        }
    ]
    for src, dst_rel, role in copy_plan:
        assert src.exists(), f"Missing required deliverable for H6b exchange package: {src}"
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
    for p in H6B_ROOT.rglob("*"):
        if p.is_file() and p.suffix.lower() in {".md", ".json", ".html", ".py", ".txt"}:
            txt = p.read_text(encoding="utf-8", errors="ignore")
            if forbidden in txt:
                leaks.append(str(p.relative_to(REPO_ROOT)))
    assert not leaks, f"Hardcoded host path found in committed files: {leaks}"
    print("[H6b Audit] Host-path leak audit PASS (0 files contain hardcoded host home paths).")


def verify_clean_directory_chromium() -> Dict[str, object]:
    from playwright.sync_api import sync_playwright

    with tempfile.TemporaryDirectory(prefix="h6b_clean_verify_") as tmp_str:
        iso_dir = Path(tmp_str) / "elevator_h6b_v1"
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
        threading.Thread(target=httpd.serve_forever, daemon=True).start()

        console_errors: List[str] = []
        page_errors: List[str] = []
        failed_requests: List[str] = []
        btns_clicked = 0

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
                page = browser.new_page(viewport={"width": 1380, "height": 900})
                page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: page_errors.append(str(e)))
                page.on("response", lambda r: failed_requests.append(f"{r.status} {r.url}") if r.status >= 400 else None)

                page.goto(f"http://127.0.0.1:{port}/review_page.html", wait_until="networkidle")
                page.wait_for_timeout(400)

                # Exercise BOTH Blind Switcher (all 6 shot/sample combinations + reveal!) AND all 16 channel buttons!
                all_btns = [
                    "#btnBlind2", "#btnBlind3", "#btnBlindShot2", "#btnBlind1", "#btnBlind2", "#btnBlind3", "#btnBlindReveal",
                    "#btnS1A", "#btnS1B", "#btnS1B1080", "#btnS1C1080", "#btnS1ShOff", "#btnS1BEdit", "#btnS1CEdit", "#btnS1Clay", "#btnS1C",
                    "#btnS2A", "#btnS2B", "#btnS2ShOff", "#btnS2BEdit", "#btnS2CEdit", "#btnS2Clay", "#btnS2C",
                ]
                for bid in all_btns:
                    page.click(bid)
                    page.wait_for_timeout(120)
                    btns_clicked += 1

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
            "interactive_and_blind_buttons_exercised": btns_clicked,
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
        print(f"[H6b Clean-Dir Verify] PASS={result['pass']} | imgs={img_stats['total']} broken={len(img_stats['broken'])} | btns={btns_clicked} | 404s={len(failed_requests)}")
        assert result["pass"], f"Clean-directory verification FAILED: {json.dumps(result, indent=2)}"
        return result


def write_freeze_manifest(entries: List[Dict[str, object]], clean_verify: Dict[str, object]) -> Path:
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    audit = json.loads((H6B_ROOT / "deliverables/reports/h6b_polish_audit.json").read_text(encoding="utf-8"))
    tc_audit = json.loads((H6B_ROOT / "deliverables/reports/h6b_tierC_f2_audit.json").read_text(encoding="utf-8"))

    upstream_rel_paths = [
        ("exp_elevator_h6/h6_coast_spec.json", "630eb63e81153818761e1b19c8844dd74c87fa14", "Immutable H6 locked cameras, sun, site & coordinate contract"),
        ("exp_elevator_h6/assets/scenes/h6_coast_anchor_station.blend", "630eb63e81153818761e1b19c8844dd74c87fa14", "Read-only H6 baseline parametric scene"),
        ("exp_elevator_h6/assets/mattes/h6_shot1_oil_coast_matte.png", "630eb63e81153818761e1b19c8844dd74c87fa14", "Immutable read-only Shot 1 elevator-free oil matte plate"),
        ("exp_elevator_h6/assets/mattes/h6_shot2_oil_coast_matte.png", "630eb63e81153818761e1b19c8844dd74c87fa14", "Immutable read-only Shot 2 elevator-free oil matte plate"),
        ("exp_elevator_h6/deliverables/frames/h6_shot1_final_unmarked_720p.png", "630eb63e81153818761e1b19c8844dd74c87fa14", "Read-only Tier A baseline (Shot 1 720p)"),
        ("exp_elevator_h6/deliverables/frames/h6_shot2_final_unmarked_720p.png", "630eb63e81153818761e1b19c8844dd74c87fa14", "Read-only Tier A baseline (Shot 2 720p)"),
        ("exp_elevator_h6/deliverables/concept/h6_concept_optA_high_coast.jpg", "630eb63e81153818761e1b19c8844dd74c87fa14", "Art-direction concept reference Option A"),
        ("exp_elevator_h6/deliverables/concept/h6_concept_optB_low_waterfront.jpg", "630eb63e81153818761e1b19c8844dd74c87fa14", "Art-direction concept reference Option B"),
        ("exp_elevator_h4/assets/meshes/tether_core.glb", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "Canonical 1.30 m continuous vertical carbon tether"),
        ("exp_elevator_h4/assets/meshes/coupling_ring.glb", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "Canonical 24.8 m octagonal tension collar reused at y=+38 m"),
        ("exp_elevator_h4/assets/meshes/standard_segment_core.glb", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "Canonical open dark-graphite central guide truss"),
        ("exp_elevator_h4/assets/textures/f3_impasto_brush_512.png", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "Canonical H4 impasto oil brushstroke texture"),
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
        ("exp_elevator_h6b/assets/scenes/h6b_coast_anchor_station_styleE.blend", "Editable Blender 4.0.2 Style E coastal anchor scene (6 piers, 68 riprap boulders, piled jetty+workboat, detailed kiosk/truck/handrails/Warren truss, tidal shaders)"),
        ("exp_elevator_h6b/assets/masks/shot1_fg_painted_foliage_mask_720p.png", "Pixel-accurate painted palm/bush foreground occlusion mask (720p)"),
        ("exp_elevator_h6b/assets/masks/shot1_fg_painted_foliage_mask_1080p.png", "Pixel-accurate painted palm/bush foreground occlusion mask (1080p)"),
        ("exp_elevator_h6b/index.html", "Experiment-root blind A/B/C & channel reviewer"),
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
        "version": "elevator_h6b_v1",
        "status": "frozen_verified_pass_offline_cpu_human_review_pending",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "manifest_self_excluded": True,
        "inputs": {
            "upstream_repository": "nancun1145/starfire",
            "parent_commit_h6": "630eb63e81153818761e1b19c8844dd74c87fa14",
            "pinned_h4_commit": "d9bd17eeecd9cb7d17a48611d119a113ccb64d72",
            "reference_h4d_commit_read_only_not_merged": "e248d8eeb1046095da2cfc28f8657a604e52fd97",
            "dependency_recovery_commands": [
                "git checkout 630eb63e81153818761e1b19c8844dd74c87fa14 -- exp_elevator_h6/ exp_elevator_h4/",
                "python3 exp_elevator_h6b/tools/extract_fg_cliff_mask_h6b.py",
                "blender --background --python-exit-code 1 --python exp_elevator_h6b/tools/build_and_render_h6b.py -- --mode build_and_guides",
                "blender --background --python-exit-code 1 --python exp_elevator_h6b/tools/build_and_render_h6b.py -- --mode render_passes --shot shot1",
                "blender --background --python-exit-code 1 --python exp_elevator_h6b/tools/build_and_render_h6b.py -- --mode render_passes --shot shot2",
                "blender --background --python-exit-code 1 --python exp_elevator_h6b/tools/build_and_render_h6b.py -- --mode composite_b",
                "python3 exp_elevator_h6b/tools/build_tier_c_controlled_f2.py",
                "python3 exp_elevator_h6b/tools/audit_and_boards_h6b.py",
                "blender --background --python-exit-code 1 --python exp_elevator_h6b/tools/build_and_render_h6b.py -- --mode hero_1080p",
                "python3 exp_elevator_h6b/tools/build_tier_c_controlled_f2.py",
                "python3 exp_elevator_h6b/tools/package_h6b_v1.py",
            ],
            "zero_upstream_binary_duplication_policy": "Zero upstream GLB/video/H5/matte duplication; ONLY the 2 Tier A baseline 720p PNGs are included in exchange/media/frames/ so the offline blind A/B/C switcher works cleanly in an isolated directory.",
            "external_read_only_dependencies_count": len(upstream_deps),
            "external_read_only_dependencies": upstream_deps,
        },
        "clean_directory_boundary": {
            "standalone_from_exchange_dir": [
                "review_page.html (full blind A/B/C normal-window switcher, per-channel toggles, 1080p Tier B/C heroes, 1:1 4-defect crop board, and Shot 1 painted mask overlay load cleanly from an isolated copy of exchange/elevator_h6b_v1/ with 0 external requests)",
                "REPORT.md, HANDOFF.md, spec/h6b_coast_polish_spec.json, reports/h6b_polish_audit.json, reports/h6b_tierC_f2_audit.json, reports/shot1_fg_mask_audit.json",
            ],
            "requires_experiment_root_or_upstream_repo": [
                "exp_elevator_h6b/assets/scenes/h6b_coast_anchor_station_styleE.blend, assets/masks/, assets/f2_raw/, and deliverables/passes/",
                "Re-running scripts requires repo root with read-only exp_elevator_h6/ and exp_elevator_h4/assets/",
            ],
            "experiment_root_editable_sources": editable_sources,
        },
        "conventions": {
            "coordinate_system": "Right-handed meters; Starfire (X,Y,Z) -> Blender (X,-Z,Y); anchor_eq_coast_01 @ [0,0,0], sea y=-4.2 m, +Y vertical zenith tether",
            "locked_cameras_and_sun": spec["inherited_immutable_contract_from_h6"]["cameras_locked_identical_to_h6"],
            "sun_dir_world_sf": spec["inherited_immutable_contract_from_h6"]["sun_dir_world_sf"],
            "color_management": "Blender 4.0.2 Cycles AgX (Medium High Contrast, exposure 0.14) for Style E 3D passes + deterministic sRGB F1 compositor (Tier B) + strict alpha/waterline/tether mask-locked local F2 overpaint (Tier C); PNG 8-bit lossless sRGB",
            "frame_resolutions": {
                "gate_and_blind_tiers": "1280x720 unmarked",
                "hero_shot1_only": "1920x1080 unmarked (both Tier B deterministic & Tier C mask-locked F2 hero)",
            },
        },
        "summary_gates": {
            "overall_h6b_gate_pass": audit["overall_h6b_gate_pass"],
            "tier_c_enabled": audit["tier_c_enabled"],
            "shot1_right_minus_left_lum_A_B_C": [
                audit["shots"]["shot1"]["chiaroscuro_tierA_h6"]["right_minus_left_lum"],
                audit["shots"]["shot1"]["chiaroscuro_tierB_h6b"]["right_minus_left_lum"],
                audit["shots"]["shot1"]["tierC_controlledF2"]["chiaroscuro"]["right_minus_left_lum"],
            ],
            "shot2_right_minus_left_lum_A_B_C": [
                audit["shots"]["shot2"]["chiaroscuro_tierA_h6"]["right_minus_left_lum"],
                audit["shots"]["shot2"]["chiaroscuro_tierB_h6b"]["right_minus_left_lum"],
                audit["shots"]["shot2"]["tierC_controlledF2"]["chiaroscuro"]["right_minus_left_lum"],
            ],
            "waterline_darkening_gain_vs_h6_lum": [
                audit["shots"]["shot1"]["waterline_darkening_gain_vs_h6_lum"],
                audit["shots"]["shot2"]["waterline_darkening_gain_vs_h6_lum"],
            ],
            "reflection_visibility_gain_vs_h6_rgb": [
                audit["shots"]["shot1"]["reflection_visibility_gain_vs_h6_rgb"],
                audit["shots"]["shot2"]["reflection_visibility_gain_vs_h6_rgb"],
            ],
            "shot1_fg_mask_sand_leak_pct_h6_vs_h6b": [
                audit["shot1_fg_painted_mask_vs_h6_ellipsoid"]["h6_old_ellipsoid_mask_720p"]["bright_sand_leak_ratio_pct"],
                audit["shot1_fg_painted_mask_vs_h6_ellipsoid"]["h6b_exact_painted_contour_720p"]["bright_sand_leak_ratio_pct"],
            ],
            "local_edit_8m_oil_bg_leak_px_tierB_and_tierC": {
                "shot1_tierB": audit["shots"]["shot1"]["local_edit_deck_up_8m_tierB"]["pure_oil_bg_changed_px"],
                "shot2_tierB": audit["shots"]["shot2"]["local_edit_deck_up_8m_tierB"]["pure_oil_bg_changed_px"],
                "shot1_tierC": audit["shots"]["shot1"]["tierC_controlledF2"]["local_edit_deck_up_8m_bg_leak_px"],
                "shot2_tierC": audit["shots"]["shot2"]["tierC_controlledF2"]["local_edit_deck_up_8m_bg_leak_px"],
                "tierC_delta_locked_unmoved_drift_px": [
                    tc_audit["shots"]["shot1"]["local_edit_8m_tierC"]["delta_locked_unmoved_fac_drift_px"],
                    tc_audit["shots"]["shot2"]["local_edit_8m_tierC"]["delta_locked_unmoved_fac_drift_px"],
                ],
                "tierC_naive_full_f2_unmoved_drift_px": [
                    tc_audit["shots"]["shot1"]["local_edit_8m_tierC"]["naive_full_f2_unmoved_fac_drift_px_gt10"],
                    tc_audit["shots"]["shot2"]["local_edit_8m_tierC"]["naive_full_f2_unmoved_fac_drift_px_gt10"],
                ],
            },
            "clean_directory_chromium_verify": clean_verify,
            "frozen_file_count": len(entries),
            "frozen_total_bytes": sum(int(e["bytes"]) for e in entries),
        },
        "untested_or_pending": {
            "human_blind_review": "待真人使用盲切页对 A/B/C 三档做主观盲评与最终风格定档",
            "realtime_engine_hw_gpu_perf": "未测（本轮严格为离线 Cycles CPU + 分层合成 / 受控局部 F2 对比，未接实时引擎或动态运镜帧间一致性测试）",
            "structural_and_canon": "未测（防波堤块石、高架引桥与带桩栈桥为亚公里级美术补充设计，非海洋结构力学仿真或世界观正史定稿）",
        },
        "files": entries,
    }

    freeze_path = EXCHANGE_DIR / "freeze.json"
    freeze_path.write_text(json.dumps(freeze_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    manifest = json.loads(freeze_path.read_text(encoding="utf-8"))
    for item in manifest["files"]:
        fp = EXCHANGE_DIR / item["path"]
        assert fp.exists() and fp.stat().st_size == item["bytes"] and sha256_file(fp) == item["sha256"]
    assert not any(item["path"] == "freeze.json" for item in manifest["files"])
    f_sha = sha256_file(freeze_path)
    print(f"[H6b Package] Wrote {freeze_path} ({len(entries)} frozen files, {freeze_obj['summary_gates']['frozen_total_bytes']:,} bytes)")
    print(f"[H6b Package] freeze.json SHA-256 = {f_sha}")
    return freeze_path


def main() -> None:
    entries = populate_exchange_and_root_html()
    audit_zero_host_path_leaks()
    clean_verify = verify_clean_directory_chromium()
    write_freeze_manifest(entries, clean_verify)


if __name__ == "__main__":
    main()
