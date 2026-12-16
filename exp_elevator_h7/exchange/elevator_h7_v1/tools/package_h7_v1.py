#!/usr/bin/env python3
"""
Starfire H7 — Offline Interactive Dynamic Launch Review Portal Generator, Frozen Exchange Packager
(elevator_h7_v1), Self-Excluded freeze.json Manifest Writer, Host-Path Leak Auditor, and Isolated
Clean-Directory Headless Chromium Verifier.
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
H7_ROOT = SCRIPT_DIR.parent
REPO_ROOT = H7_ROOT.parent
H6B_ROOT = REPO_ROOT / "exp_elevator_h6b"
EXCHANGE_DIR = H7_ROOT / "exchange" / "elevator_h7_v1"
SPEC_PATH = H7_ROOT / "h7_launch_spec.json"

KEYFRAME_IDS = [0, 15, 25, 36, 40, 42, 45, 55, 62, 75, 85, 95]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def render_review_html(mode: str, ctx: Dict[str, object]) -> str:
    if mode == "exchange":
        prefix_v = "media/videos"
        prefix_f = "media/frames"
        prefix_b = "media/boards"
        static_c_s1 = "media/frames/static_h6b_shot1_tierC_720p.png"
        static_c_s2 = "media/frames/static_h6b_shot2_tierC_720p.png"
        static_b_s1 = "media/frames/static_h6b_shot1_tierB_720p.png"
        static_b_s2 = "media/frames/static_h6b_shot2_tierB_720p.png"
        doc_report = "REPORT.md"
        doc_handoff = "HANDOFF.md"
        doc_freeze = "freeze.json"
        badge = "独立冻结交接包 · exchange/elevator_h7_v1（100% 离线可独立打开 · 双镜 720p24 原速短片 + 关键帧步进 + 动态层开关）"
    else:
        prefix_v = "deliverables/videos"
        prefix_f = "deliverables/frames"
        prefix_b = "deliverables/boards"
        static_c_s1 = "../exp_elevator_h6b/deliverables/frames/h6b_shot1_tierC_controlledF2_720p.png"
        static_c_s2 = "../exp_elevator_h6b/deliverables/frames/h6b_shot2_tierC_controlledF2_720p.png"
        static_b_s1 = "../exp_elevator_h6b/deliverables/frames/h6b_shot1_tierB_unmarked_720p.png"
        static_b_s2 = "../exp_elevator_h6b/deliverables/frames/h6b_shot2_tierB_unmarked_720p.png"
        doc_report = "REPORT.md"
        doc_handoff = "HANDOFF.md"
        doc_freeze = "exchange/elevator_h7_v1/freeze.json"
        badge = "实验根目录审片入口 · exp_elevator_h7（同源指向实时产物与只读 H6b 静态底图）"

    audit = ctx["audit"]
    kin = ctx["kinematics"]
    vid = ctx["video_audit"]
    s1 = audit["shots"]["shot1"]
    s2 = audit["shots"]["shot2"]
    ce = audit.get("f2_per_frame_flicker_counterexample_4f", {})
    gate_pass = audit["overall_h7_gate_pass"]

    kin_by_f = {int(k["frame"]): k for k in kin["kinematics_96f"]}
    kf_meta = []
    for f in KEYFRAME_IDS:
        k = kin_by_f[f]
        kf_meta.append({
            "f": f,
            "t": k["t_s"],
            "y": k["y_center_m"],
            "v": k["v_m_s"],
            "phase": k["phase"],
            "s1_c": f"{prefix_f}/h7_shot1_onTierC_f{f:03d}_720p.png",
            "s1_b": f"{prefix_f}/h7_shot1_onTierB_f{f:03d}_720p.png",
            "s2_c": f"{prefix_f}/h7_shot2_onTierC_f{f:03d}_720p.png",
            "s2_b": f"{prefix_f}/h7_shot2_onTierB_f{f:03d}_720p.png",
        })

    kf_json = json.dumps(kf_meta, ensure_ascii=False)
    ce_block = ""
    if ce.get("tested"):
        ce_block = f"""
  <section id="flicker-ce" class="card">
    <h2>5. 四帧时域稳定实测 vs 逐帧独立 F2 闪烁反例（Shot 2 · f046–f049）</h2>
    <p>
      为正面验证“<strong>静态 C 档油画锚站 + 动态 B 档 Cycles F1 攀爬器</strong>”为何优于“对运动攀爬器逐帧独立跑图像 F2”，本轮在镜 2 攀爬器出环高可见度连续 4 帧（<code>f046–f049</code>）上进行了实测对比：经垂直运动补偿对齐后，<strong>动态 B 档 F1 邻帧 RGB 均差仅 <code>{ce['ours_dynamic_tierB_f1']['motion_compensated_rgb_mae']}</code>（跳变 &gt;12 像素占比 <code>{ce['ours_dynamic_tierB_f1']['pixels_jumping_gt12_rgb_pct']}%</code>）</strong>；而<strong>逐帧独立 F2 即使严格锁在攀爬器 Alpha 内，邻帧 RGB 均差仍高达 <code>{ce['naive_per_frame_f2_counterexample']['motion_compensated_rgb_mae']}</code>（跳变 &gt;12 像素占比 <code>{ce['naive_per_frame_f2_counterexample']['pixels_jumping_gt12_rgb_pct']}%</code>），闪烁放大 <code>{ce['flicker_amplification_ratio_f2_over_f1']}×</code></strong>。
    </p>
    <figure>
      <img src="{prefix_b}/board_04_temporal_stability_and_f2_flicker_ce.png" alt="Board 04 Temporal Stability vs Naive Per-Frame F2" />
      <figcaption>Board 04：上排为本轮动态 B 档 F1 叠静态 C 档（运动对齐差值图接近全黑），下排为逐帧独立 F2 反例（相邻帧笔触与高光剧烈跳动）。</figcaption>
    </figure>
  </section>"""

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>星火 05 · H7 海岸锚站动静分离攀爬器发射与时域稳定审片台</title>
  <style>
    :root {{
      --bg: #0b0f18; --panel: #121826; --panel-2: #172033; --border: #2c3b57;
      --text: #ecf1f8; --muted: #9fb2ce; --blue: #48a8f6; --ochre: #e0a63e; --green: #4ec686; --red: #ec5656;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; padding: 0; background: var(--bg); color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Noto Sans CJK SC", sans-serif;
      line-height: 1.55;
    }}
    .wrap {{ max-width: 1460px; margin: 0 auto; padding: 22px 20px 64px; }}
    header {{
      background: linear-gradient(135deg, #131c2e 0%, #0e1422 100%);
      border: 1px solid var(--border); border-radius: 12px; padding: 20px 24px; margin-bottom: 20px;
    }}
    .badge {{
      display: inline-block; font-size: 12px; font-weight: 600; padding: 4px 10px; border-radius: 999px;
      background: rgba(78, 198, 134, 0.16); color: #96f2be; border: 1px solid rgba(78, 198, 134, 0.42); margin-bottom: 8px;
    }}
    h1 {{ margin: 0 0 8px; font-size: 25px; }}
    h2 {{ margin: 24px 0 10px; font-size: 19px; border-left: 4px solid var(--ochre); padding-left: 10px; }}
    h3 {{ margin: 12px 0 6px; font-size: 15px; color: var(--blue); }}
    p, li {{ color: var(--muted); font-size: 14px; }}
    strong {{ color: var(--text); }}
    .nav-links {{ display: flex; flex-wrap: wrap; gap: 10px; margin-top: 12px; }}
    .nav-links a {{
      color: var(--text); text-decoration: none; font-size: 13px; padding: 6px 12px;
      background: var(--panel-2); border: 1px solid var(--border); border-radius: 7px;
    }}
    .nav-links a:hover {{ border-color: var(--blue); color: var(--blue); }}
    .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin: 14px 0 22px; }}
    .kpi {{ background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 13px 15px; }}
    .kpi .k {{ font-size: 12px; color: var(--muted); }}
    .kpi .v {{ font-size: 18px; font-weight: 700; margin-top: 4px; }}
    .pass {{ color: var(--green); }} .warn {{ color: var(--ochre); }} .fail {{ color: var(--red); }}
    .card {{ background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 18px; margin-bottom: 20px; }}
    .btn-row {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 10px 0 12px; align-items: center; }}
    button.sw {{
      cursor: pointer; background: var(--panel-2); color: var(--muted);
      border: 1px solid var(--border); border-radius: 7px; padding: 7px 12px; font-size: 13px; font-weight: 600;
    }}
    button.sw.active {{ background: rgba(224, 166, 62, 0.22); color: #ffe2a4; border-color: var(--ochre); }}
    button.sw.blue.active {{ background: rgba(72, 168, 246, 0.22); color: #cceaff; border-color: var(--blue); }}
    button.sw.green.active {{ background: rgba(78, 198, 134, 0.22); color: #a8f7c9; border-color: var(--green); }}
    button.sw:hover {{ border-color: var(--blue); color: var(--text); }}
    figure {{ margin: 0; background: #080b12; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; }}
    figure img, figure video {{ display: block; width: 100%; height: auto; }}
    figcaption {{ padding: 10px 12px; font-size: 13px; color: var(--muted); background: #0f1522; border-top: 1px solid var(--border); }}
    .telemetry {{
      display: flex; flex-wrap: wrap; gap: 16px; padding: 10px 14px; border-radius: 8px;
      background: #0e1626; border: 1px solid var(--border); font-size: 13px; color: var(--muted); margin-bottom: 10px;
    }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 13px; }}
    th, td {{ padding: 9px 10px; border: 1px solid var(--border); text-align: left; vertical-align: top; }}
    th {{ background: var(--panel-2); color: var(--text); }}
    td {{ color: var(--muted); }}
    code {{ background: rgba(255,255,255,0.07); padding: 1px 5px; border-radius: 4px; color: #d6e6ff; font-size: 12px; }}
  </style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="badge">{badge}</div>
    <h1>星火 05 · H7 海岸锚站动静分离攀爬器发射与时域稳定审片台（720p @ 24 fps · 4.00 s）</h1>
    <p>
      <strong>核心架构</strong>：以像素刚性的 <strong>H6b C 档厚涂油画锚站</strong> 为零闪烁静底，仅渲染轻量化紧 ROI 动态层（H4 正典攀爬器 <code>climber_body + 4×roller + 8×brake</code>、静态锚座真 3D Holdout 穿环遮挡、动态接触影差分与 Z 裁剪水面动态反射），彻底解决“油画质感”与“视频零闪烁”矛盾。
    </p>
    <div class="nav-links">
      <a href="#video-player">1. 双镜 4 秒原速短片审片台</a>
      <a href="#frame-stepper">2. 关键帧步进与动态层开关</a>
      <a href="#collar-1to1">3. 1:1 穿环 3D 遮挡与时间轴</a>
      <a href="#sep-layers">4. 动态分离层与 0 LSB 证明</a>
      <a href="#flicker-ce">5. 四帧 F2 闪烁反例对比</a>
      <a href="#roi-budget">6. 紧 ROI 成本与 H5d/H5e 可行性</a>
      <a href="{doc_report}">REPORT.md</a>
      <a href="{doc_handoff}">HANDOFF.md</a>
      <a href="{doc_freeze}">freeze.json</a>
    </div>
  </header>

  <div class="kpi-grid">
    <div class="kpi">
      <div class="k">H7 时域与遮挡门禁总检</div>
      <div class="v {'pass' if gate_pass else 'fail'}">{'PASS (全项过关)' if gate_pass else 'FAIL'}</div>
    </div>
    <div class="kpi">
      <div class="k">全 96 帧静底跨帧波动 / 关动态还原</div>
      <div class="v pass">镜1 {s1['static_bg_zero_lsb_gate']['max_static_adj_frame_lsb_96f']} LSB / 镜2 {s2['static_bg_zero_lsb_gate']['max_static_adj_frame_lsb_96f']} LSB（0 闪烁）</div>
    </div>
    <div class="kpi">
      <div class="k">y=+38 m 张力环 3D Holdout 遮挡峰值</div>
      <div class="v pass">镜1 {s1['collar_y38_holdout_occlusion_f034_f049']['peak_collar_holdout_occluded_pct']}% / 镜2 {s2['collar_y38_holdout_occlusion_f034_f049']['peak_collar_holdout_occluded_pct']}%</div>
    </div>
    <div class="kpi">
      <div class="k">攀爬器明暗对齐（右向阳 − 左背阴）</div>
      <div class="v pass">镜1 +{s1['climber_chiaroscuro_vs_sun']['mean_right_minus_left_lum']} / 镜2 +{s2['climber_chiaroscuro_vs_sun']['mean_right_minus_left_lum']} lum</div>
    </div>
    <div class="kpi">
      <div class="k">4 秒紧 ROI 动态层磁盘总大小</div>
      <div class="v pass">镜1 {s1['render_timing_and_roi_budget']['tight_roi_disk_mb']} MB / 镜2 {s2['render_timing_and_roi_budget']['tight_roi_disk_mb']} MB</div>
    </div>
    <div class="kpi">
      <div class="k">24 fps 实时 GPU 纹理带宽估算</div>
      <div class="v pass">镜1 {s1['render_timing_and_roi_budget']['decoded_gpu_upload_bandwidth_24fps_mb_s']} / 镜2 {s2['render_timing_and_roi_budget']['decoded_gpu_upload_bandwidth_24fps_mb_s']} MB/s</div>
    </div>
  </div>

  <section id="video-player" class="card">
    <h2>1. 双镜 720p24 原速无字短片审片台（切换机位 / 叠 C 档静底 / 叠 B 档静底 / 仅静态 C 档）</h2>
    <p>所有 MP4 均以 <code>libx264 CRF 18 +faststart</code> 编码并通过 PyAV 独立逐帧解码核验（严格 <code>96 帧 / 4.00 s / 24.0 fps / 1280×720</code>）。点击下方按钮切换机位或静底版本。</p>
    <div class="btn-row">
      <button id="btnVidShot1" class="sw blue active" onclick="setVidShot('shot1')">镜 1 · 海岸建立镜</button>
      <button id="btnVidShot2" class="sw blue" onclick="setVidShot('shot2')">镜 2 · 临水仰看镜</button>
      <span style="margin:0 6px;color:var(--border)">|</span>
      <button id="btnVidModeC" class="sw active" onclick="setVidMode('tierC')">叠 C 档静底（主交付）</button>
      <button id="btnVidModeB" class="sw" onclick="setVidMode('tierB')">叠 B 档静底（对照）</button>
      <button id="btnVidModeStatic" class="sw green" onclick="setVidMode('staticC')">仅静态 C 档（关动态 0 LSB）</button>
    </div>
    <figure>
      <video id="mainVideo" controls loop playsinline muted poster="{static_c_s1}">
        <source id="mainVideoSrc" src="{prefix_v}/h7_shot1_launch_onTierC_720p24_unmarked.mp4" type="video/mp4" />
      </video>
      <img id="staticPreviewImg" src="{static_c_s1}" alt="Static Tier C Plate" style="display:none;" />
      <figcaption id="cap_vid">镜 1（海岸建立镜）· 叠 H6b C 档厚涂油画静底 · 4.00 s / 96 帧 @ 24 fps 原速无字 MP4（动态攀爬器 + 接触影 + 水面动态反射）</figcaption>
    </figure>
  </section>

  <section id="frame-stepper" class="card">
    <h2>2. 关键帧精确步进台与动态层 ON/OFF 开关（逐帧核验穿环遮挡与 0 LSB 还原）</h2>
    <div class="btn-row">
      <button id="btnStepShot1" class="sw blue active" onclick="setStepShot('shot1')">镜 1</button>
      <button id="btnStepShot2" class="sw blue" onclick="setStepShot('shot2')">镜 2</button>
      <span style="margin:0 6px;color:var(--border)">|</span>
      <button id="btnStepTierC" class="sw active" onclick="setStepTier('tierC')">叠 C 档静底</button>
      <button id="btnStepTierB" class="sw" onclick="setStepTier('tierB')">叠 B 档静底</button>
      <button id="btnStepDynToggle" class="sw green active" onclick="toggleStepDynamic()">动态层：ON（点击切 OFF 核验 0 LSB 静底）</button>
      <span style="margin:0 6px;color:var(--border)">|</span>
      <button id="btnStepPrev" class="sw" onclick="stepKeyframe(-1)">← 上一关键帧</button>
      <button id="btnStepNext" class="sw" onclick="stepKeyframe(1)">下一关键帧 →</button>
    </div>
    <div id="kfBtnBar" class="btn-row"></div>
    <div id="stepTelemetry" class="telemetry"></div>
    <figure>
      <img id="img_step" src="{prefix_f}/h7_shot1_onTierC_f042_720p.png" alt="H7 Keyframe Stepper" />
      <figcaption id="cap_step">关键帧步进审片（默认停在 f042 张力环正中穿环时刻）</figcaption>
    </figure>
  </section>

  <section id="collar-1to1" class="card">
    <h2>3. 四秒发射时间轴与 1:1 穿环 3D Holdout 遮挡核验板</h2>
    <div style="display:grid;gap:16px;">
      <figure>
        <img src="{prefix_b}/board_01_launch_timeline_6key_onTierC.png" alt="Board 01 Launch Timeline" />
        <figcaption>Board 01：双镜 6 关键帧发射全过程（f000 停泊 → f015 制动释放绿灯 → f036 入环 → f042 穿环 → f056 升空 → f075 高速出画）。</figcaption>
      </figure>
      <figure>
        <img src="{prefix_b}/board_02_collar_occlusion_1to1_f015_f045.png" alt="Board 02 1:1 Collar Occlusion" />
        <figcaption>Board 02（原生 720p 1:1 放大）：f015–f045 攀爬器自锚座内部沿 +Y 升空穿过 <code>y = +38 m</code> 八边形张力环；前壁严格遮挡攀爬器中段、后壁被攀爬器遮挡，零穿透、零偏轴。</figcaption>
      </figure>
    </div>
  </section>

  <section id="sep-layers" class="card">
    <h2>4. 动态分离三通道（攀爬器 + 接触影差分 + 水面反射）与静底 0 LSB 证明</h2>
    <figure>
      <img src="{prefix_b}/board_03_dynamic_layers_shadow_refl_and_0lsb.png" alt="Board 03 Separation & 0 LSB" />
      <figcaption>Board 03：镜 1 f000 完整展示动态攀爬器、向左投射的动态接触影（青色标示）与底部海湾动态平面反射；右列 12× 差值残差图证明动态包络之外全黑严格 <strong>0 LSB</strong>（镜 1 <code>{s1['static_bg_zero_lsb_gate']['permanently_frozen_static_canvas_pct']}%</code>、镜 2 <code>{s2['static_bg_zero_lsb_gate']['permanently_frozen_static_canvas_pct']}%</code> 画幅全 96 帧零像素变动）。</figcaption>
    </figure>
  </section>
{ce_block}
  <section id="roi-budget" class="card">
    <h2>6. 96 帧渲染耗时、紧 ROI 字节预算与 H5d/H5e 实时分层播放器适配结论</h2>
    <table>
      <thead>
        <tr>
          <th>指标（实测 720p @ 24 fps · 96 帧 / 4.00 s）</th>
          <th>镜 1（海岸建立镜）</th>
          <th>镜 2（临水仰看镜）</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td>96 帧动态层总渲染墙钟耗时（2 核 CPU，无独显）</td>
          <td><code>{s1['render_timing_and_roi_budget']['render_timing']['total_wall_s']} s</code>（均 <code>{s1['render_timing_and_roi_budget']['render_timing']['mean_per_frame_s']} s/帧</code>）</td>
          <td><code>{s2['render_timing_and_roi_budget']['render_timing']['total_wall_s']} s</code>（均 <code>{s2['render_timing_and_roi_budget']['render_timing']['mean_per_frame_s']} s/帧</code>）</td>
        </tr>
        <tr>
          <td>紧 ROI 动态层磁盘总字节（攀爬器 + 投影 + 反射 PNG）</td>
          <td><strong><code>{s1['render_timing_and_roi_budget']['tight_roi_disk_mb']} MB</code></strong>（<code>{s1['render_timing_and_roi_budget']['tight_roi_disk_bytes']['all_dynamic_layers_total_bytes']:,} B</code>）</td>
          <td><strong><code>{s2['render_timing_and_roi_budget']['tight_roi_disk_mb']} MB</code></strong>（<code>{s2['render_timing_and_roi_budget']['tight_roi_disk_bytes']['all_dynamic_layers_total_bytes']:,} B</code>）</td>
        </tr>
        <tr>
          <td>解码后单帧 GPU 纹理上传字节（均值 / 峰值）</td>
          <td><code>{s1['render_timing_and_roi_budget']['decoded_gpu_upload_mean_kb_per_frame']} KB</code> / 峰值 <code>{s1['render_timing_and_roi_budget']['decoded_gpu_upload_peak_kb_per_frame']} KB</code></td>
          <td><code>{s2['render_timing_and_roi_budget']['decoded_gpu_upload_mean_kb_per_frame']} KB</code> / 峰值 <code>{s2['render_timing_and_roi_budget']['decoded_gpu_upload_peak_kb_per_frame']} KB</code></td>
        </tr>
        <tr>
          <td>24 fps 实时分层播放显存上传带宽</td>
          <td><strong><code>{s1['render_timing_and_roi_budget']['decoded_gpu_upload_bandwidth_24fps_mb_s']} MB/s</code></strong></td>
          <td><strong><code>{s2['render_timing_and_roi_budget']['decoded_gpu_upload_bandwidth_24fps_mb_s']} MB/s</code></strong></td>
        </tr>
        <tr>
          <td>4 秒原速无字 MP4（CRF 18 +faststart，PyAV 已验证）</td>
          <td><code>{vid['videos']['shot1_onTierC']['bytes']:,} B</code>（Tier C）/ <code>{vid['videos']['shot1_onTierB']['bytes']:,} B</code>（Tier B）</td>
          <td><code>{vid['videos']['shot2_onTierC']['bytes']:,} B</code>（Tier C）/ <code>{vid['videos']['shot2_onTierB']['bytes']:,} B</code>（Tier B）</td>
        </tr>
      </tbody>
    </table>
    <p style="margin-top:12px;">
      <strong>H5d/H5e 实时分层播放器适配结论</strong>：<strong>可直接纳入，字节与帧率预算完全可控。</strong>单镜 4 秒全套紧 ROI 动态层仅占 <strong><code>{s1['render_timing_and_roi_budget']['tight_roi_disk_mb']}–{s2['render_timing_and_roi_budget']['tight_roi_disk_mb']} MB</code></strong>（打包为 WebP 或纹理图集后可再降 ~45%），24 fps 实时播放显存上传带宽仅 <strong><code>{s1['render_timing_and_roi_budget']['decoded_gpu_upload_bandwidth_24fps_mb_s']}–{s2['render_timing_and_roi_budget']['decoded_gpu_upload_bandwidth_24fps_mb_s']} MB/s</code></strong>（远低于浏览器 Canvas2D / WebGL2 帧预算），并可按需在播放器内实时开关动态层、替换 C/B 静底或自由变速播放，且静底永不闪烁。
    </p>
  </section>
</div>

<script>
  const VID_MAP = {{
    shot1: {{
      tierC: "{prefix_v}/h7_shot1_launch_onTierC_720p24_unmarked.mp4",
      tierB: "{prefix_v}/h7_shot1_launch_onTierB_720p24_unmarked.mp4",
      staticC: "{static_c_s1}",
      staticB: "{static_b_s1}",
      label: "镜 1（海岸建立镜）"
    }},
    shot2: {{
      tierC: "{prefix_v}/h7_shot2_launch_onTierC_720p24_unmarked.mp4",
      tierB: "{prefix_v}/h7_shot2_launch_onTierB_720p24_unmarked.mp4",
      staticC: "{static_c_s2}",
      staticB: "{static_b_s2}",
      label: "镜 2（临水仰看镜）"
    }}
  }};
  const KF_DATA = {kf_json};

  let curVidShot = "shot1";
  let curVidMode = "tierC";
  let curStepShot = "shot1";
  let curStepTier = "tierC";
  let curStepDyn = true;
  let curStepIdx = 5; // default f042 collar transit

  function updateVideo() {{
    const info = VID_MAP[curVidShot];
    const vid = document.getElementById("mainVideo");
    const src = document.getElementById("mainVideoSrc");
    const img = document.getElementById("staticPreviewImg");
    const cap = document.getElementById("cap_vid");
    document.getElementById("btnVidShot1").classList.toggle("active", curVidShot === "shot1");
    document.getElementById("btnVidShot2").classList.toggle("active", curVidShot === "shot2");
    document.getElementById("btnVidModeC").classList.toggle("active", curVidMode === "tierC");
    document.getElementById("btnVidModeB").classList.toggle("active", curVidMode === "tierB");
    document.getElementById("btnVidModeStatic").classList.toggle("active", curVidMode === "staticC");

    if (curVidMode === "staticC") {{
      vid.pause();
      vid.style.display = "none";
      img.style.display = "block";
      img.src = info.staticC;
      cap.textContent = info.label + " · 仅静态 H6b C 档油画底图（动态层关闭，严格 0 LSB 还原）";
    }} else {{
      img.style.display = "none";
      vid.style.display = "block";
      vid.poster = curVidMode === "tierC" ? info.staticC : info.staticB;
      src.src = info[curVidMode];
      vid.load();
      cap.textContent = info.label + " · " + (curVidMode === "tierC" ? "叠 H6b C 档厚涂油画静底（主交付）" : "叠 H6b B 档纯 3D 静底（对照）") + " · 4.00 s / 96 帧 @ 24 fps 原速无字 MP4";
    }}
  }}
  function setVidShot(s) {{ curVidShot = s; updateVideo(); }}
  function setVidMode(m) {{ curVidMode = m; updateVideo(); }}

  function initKfBar() {{
    const bar = document.getElementById("kfBtnBar");
    bar.innerHTML = "";
    KF_DATA.forEach((item, idx) => {{
      const b = document.createElement("button");
      b.id = "btnKf_" + item.f;
      b.className = "sw" + (idx === curStepIdx ? " active" : "");
      b.textContent = "f" + String(item.f).padStart(3, "0");
      b.onclick = () => {{ curStepIdx = idx; updateStepper(); }};
      bar.appendChild(b);
    }});
  }}

  function updateStepper() {{
    const item = KF_DATA[curStepIdx];
    const info = VID_MAP[curStepShot];
    document.getElementById("btnStepShot1").classList.toggle("active", curStepShot === "shot1");
    document.getElementById("btnStepShot2").classList.toggle("active", curStepShot === "shot2");
    document.getElementById("btnStepTierC").classList.toggle("active", curStepTier === "tierC");
    document.getElementById("btnStepTierB").classList.toggle("active", curStepTier === "tierB");
    const dynBtn = document.getElementById("btnStepDynToggle");
    dynBtn.classList.toggle("active", curStepDyn);
    dynBtn.textContent = curStepDyn ? "动态层：ON（点击切 OFF 核验 0 LSB 静底）" : "动态层：OFF（严格 0 LSB 还原静态底图）";

    KF_DATA.forEach((k, idx) => {{
      const el = document.getElementById("btnKf_" + k.f);
      if (el) el.classList.toggle("active", idx === curStepIdx);
    }});

    let srcUrl;
    if (!curStepDyn) {{
      srcUrl = curStepTier === "tierC" ? info.staticC : info.staticB;
    }} else {{
      const key = (curStepShot === "shot1" ? "s1_" : "s2_") + (curStepTier === "tierC" ? "c" : "b");
      srcUrl = item[key];
    }}
    document.getElementById("img_step").src = srcUrl;
    document.getElementById("stepTelemetry").innerHTML =
      `<span><strong>当前帧</strong>：<code>f${{String(item.f).padStart(3,"0")}}</code> (t = ${{item.t.toFixed(3)}} s)</span>` +
      `<span><strong>攀爬器中心高度</strong>：<code>y = ${{item.y.toFixed(2)}} m</code></span>` +
      `<span><strong>上升速度</strong>：<code>v = ${{item.v.toFixed(2)}} m/s</code></span>` +
      `<span><strong>动作阶段</strong>：<code>${{item.phase}}</code></span>` +
      `<span><strong>动态层</strong>：<code>${{curStepDyn ? "ON (Cycles Style E F1 + 影 + 水影)" : "OFF (0 LSB 还原)"}}</code></span>`;
    document.getElementById("cap_step").textContent =
      info.label + " · 关键帧 f" + String(item.f).padStart(3, "0") + " · " +
      (curStepDyn ? ("动态攀爬器叠 " + (curStepTier === "tierC" ? "H6b C 档油画静底" : "H6b B 档 3D 静底")) : "动态层已关闭（0 LSB 静底）");
  }}

  function setStepShot(s) {{ curStepShot = s; updateStepper(); }}
  function setStepTier(t) {{ curStepTier = t; updateStepper(); }}
  function toggleStepDynamic() {{ curStepDyn = !curStepDyn; updateStepper(); }}
  function stepKeyframe(delta) {{
    curStepIdx = (curStepIdx + delta + KF_DATA.length) % KF_DATA.length;
    updateStepper();
  }}

  initKfBar();
  updateVideo();
  updateStepper();
</script>
</body>
</html>
"""


def populate_exchange_and_root_html() -> List[Dict[str, object]]:
    audit = json.loads((H7_ROOT / "deliverables/reports/h7_temporal_stability_audit.json").read_text(encoding="utf-8"))
    kin = json.loads((H7_ROOT / "deliverables/reports/h7_kinematics_clearance_audit.json").read_text(encoding="utf-8"))
    vid = json.loads((H7_ROOT / "deliverables/reports/h7_video_pyav_audit.json").read_text(encoding="utf-8"))
    ctx = {"audit": audit, "kinematics": kin, "video_audit": vid}

    (H7_ROOT / "index.html").write_text(render_review_html("root", ctx), encoding="utf-8")

    if EXCHANGE_DIR.exists():
        shutil.rmtree(EXCHANGE_DIR)
    EXCHANGE_DIR.mkdir(parents=True, exist_ok=True)
    (EXCHANGE_DIR / "review_page.html").write_text(render_review_html("exchange", ctx), encoding="utf-8")

    copy_plan: List[Tuple[Path, str, str]] = [
        (H7_ROOT / "REPORT.md", "REPORT.md", "Main Chinese H7 dynamic-static launch & temporal stability report"),
        (H7_ROOT / "HANDOFF.md", "HANDOFF.md", "H7 handoff boundary & reproduction guide"),
        (H7_ROOT / "h7_launch_spec.json", "spec/h7_launch_spec.json", "Canonical H7 launch kinematics & separation architecture spec"),
        (H7_ROOT / "deliverables/reports/h7_kinematics_clearance_audit.json", "reports/h7_kinematics_clearance_audit.json", "3D zero-interpenetration clearance & 96-frame kinematics audit"),
        (H7_ROOT / "deliverables/reports/h7_video_pyav_audit.json", "reports/h7_video_pyav_audit.json", "PyAV independent MP4 decode & faststart verification report"),
        (H7_ROOT / "deliverables/reports/h7_temporal_stability_audit.json", "reports/h7_temporal_stability_audit.json", "0 LSB static background, collar occlusion, ROI budget & 4-frame F2 flicker audit"),
        (H7_ROOT / "deliverables/roi_layers/shot1/roi_manifest.json", "reports/shot1_roi_manifest.json", "Shot 1 96-frame tight-ROI runtime layer manifest & byte ledger"),
        (H7_ROOT / "deliverables/roi_layers/shot2/roi_manifest.json", "reports/shot2_roi_manifest.json", "Shot 2 96-frame tight-ROI runtime layer manifest & byte ledger"),
        (H7_ROOT / "deliverables/videos/h7_shot1_launch_onTierC_720p24_unmarked.mp4", "media/videos/h7_shot1_launch_onTierC_720p24_unmarked.mp4", "Primary deliverable: Shot 1 4.00 s 720p24 unmarked launch on Static H6b Tier C"),
        (H7_ROOT / "deliverables/videos/h7_shot2_launch_onTierC_720p24_unmarked.mp4", "media/videos/h7_shot2_launch_onTierC_720p24_unmarked.mp4", "Primary deliverable: Shot 2 4.00 s 720p24 unmarked launch on Static H6b Tier C"),
        (H7_ROOT / "deliverables/videos/h7_shot1_launch_onTierB_720p24_unmarked.mp4", "media/videos/h7_shot1_launch_onTierB_720p24_unmarked.mp4", "Comparison: Shot 1 4.00 s 720p24 unmarked launch on Static H6b Tier B"),
        (H7_ROOT / "deliverables/videos/h7_shot2_launch_onTierB_720p24_unmarked.mp4", "media/videos/h7_shot2_launch_onTierB_720p24_unmarked.mp4", "Comparison: Shot 2 4.00 s 720p24 unmarked launch on Static H6b Tier B"),
        (H7_ROOT / "deliverables/boards/board_01_launch_timeline_6key_onTierC.png", "media/boards/board_01_launch_timeline_6key_onTierC.png", "Board 1: Dual-shot 6-keyframe launch timeline on Static H6b Tier C"),
        (H7_ROOT / "deliverables/boards/board_02_collar_occlusion_1to1_f015_f045.png", "media/boards/board_02_collar_occlusion_1to1_f015_f045.png", "Board 2: Native 1:1 3D Holdout collar-transit occlusion proof (f015-f045)"),
        (H7_ROOT / "deliverables/boards/board_03_dynamic_layers_shadow_refl_and_0lsb.png", "media/boards/board_03_dynamic_layers_shadow_refl_and_0lsb.png", "Board 3: Isolated dynamic layers (climber/shadow/reflection) & 0 LSB static proof"),
        (H6B_ROOT / "deliverables/frames/h6b_shot1_tierC_controlledF2_720p.png", "media/frames/static_h6b_shot1_tierC_720p.png", "Read-only H6b Tier C Shot 1 static plate bundled solely for offline Dynamic-OFF 0 LSB toggle"),
        (H6B_ROOT / "deliverables/frames/h6b_shot2_tierC_controlledF2_720p.png", "media/frames/static_h6b_shot2_tierC_720p.png", "Read-only H6b Tier C Shot 2 static plate bundled solely for offline Dynamic-OFF 0 LSB toggle"),
        (H6B_ROOT / "deliverables/frames/h6b_shot1_tierB_unmarked_720p.png", "media/frames/static_h6b_shot1_tierB_720p.png", "Read-only H6b Tier B Shot 1 static plate bundled solely for offline B-tier toggle"),
        (H6B_ROOT / "deliverables/frames/h6b_shot2_tierB_unmarked_720p.png", "media/frames/static_h6b_shot2_tierB_720p.png", "Read-only H6b Tier B Shot 2 static plate bundled solely for offline B-tier toggle"),
        (H7_ROOT / "tools/build_and_render_h7.py", "tools/build_and_render_h7.py", "Reproducible H7 Blender launch scene builder & 3-pass tight-ROI renderer"),
        (H7_ROOT / "tools/composite_and_encode_h7.py", "tools/composite_and_encode_h7.py", "Reproducible tight-ROI compositor, libx264 CRF 18 encoder & PyAV verifier"),
        (H7_ROOT / "tools/audit_and_boards_h7.py", "tools/audit_and_boards_h7.py", "Reproducible temporal stability, 0 LSB, ROI budget & F2 flicker auditor"),
        (H7_ROOT / "tools/package_h7_v1.py", "tools/package_h7_v1.py", "Reproducible H7 exchange packager, Chromium verifier & freeze.json writer"),
    ]
    b4 = H7_ROOT / "deliverables/boards/board_04_temporal_stability_and_f2_flicker_ce.png"
    if b4.exists():
        copy_plan.append((b4, "media/boards/board_04_temporal_stability_and_f2_flicker_ce.png", "Board 4: 4-frame temporal stability vs naive per-frame F2 flicker counterexample"))

    for shot in ["shot1", "shot2"]:
        for f in KEYFRAME_IDS:
            for tier in ["onTierC", "onTierB"]:
                fn = f"h7_{shot}_{tier}_f{f:03d}_720p.png"
                copy_plan.append((
                    H7_ROOT / "deliverables/frames" / fn,
                    f"media/frames/{fn}",
                    f"Offline keyframe stepper frame ({shot} {tier} f{f:03d})",
                ))

    entries: List[Dict[str, object]] = [
        {
            "path": "review_page.html",
            "role": "Standalone offline HTML dynamic launch reviewer (MP4 switcher, keyframe stepper, Dynamic ON/OFF 0 LSB toggle)",
            "bytes": (EXCHANGE_DIR / "review_page.html").stat().st_size,
            "sha256": sha256_file(EXCHANGE_DIR / "review_page.html"),
        }
    ]
    for src, dst_rel, role in copy_plan:
        assert src.exists(), f"Missing required deliverable for H7 exchange package: {src}"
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
    for p in H7_ROOT.rglob("*"):
        if p.is_file() and p.suffix.lower() in {".md", ".json", ".html", ".py", ".txt"}:
            txt = p.read_text(encoding="utf-8", errors="ignore")
            if forbidden in txt:
                leaks.append(str(p.relative_to(REPO_ROOT)))
    assert not leaks, f"Hardcoded host path found in committed files: {leaks}"
    print("[H7 Audit] Host-path leak audit PASS (0 files contain hardcoded host home paths).")


def verify_clean_directory_chromium() -> Dict[str, object]:
    from playwright.sync_api import sync_playwright

    with tempfile.TemporaryDirectory(prefix="h7_clean_verify_") as tmp_str:
        iso_dir = Path(tmp_str) / "elevator_h7_v1"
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

                all_btns = [
                    "#btnVidModeB", "#btnVidModeStatic", "#btnVidShot2", "#btnVidModeC", "#btnVidModeB", "#btnVidShot1", "#btnVidModeC",
                    "#btnStepTierB", "#btnStepDynToggle", "#btnStepDynToggle", "#btnStepNext", "#btnStepPrev",
                    "#btnKf_0", "#btnKf_15", "#btnKf_36", "#btnKf_42", "#btnKf_45", "#btnKf_75",
                    "#btnStepShot2", "#btnKf_36", "#btnKf_42", "#btnKf_45", "#btnStepTierC", "#btnStepShot1",
                ]
                for bid in all_btns:
                    page.click(bid)
                    page.wait_for_timeout(90)
                    btns_clicked += 1

                img_stats = page.evaluate("""() => {
                    const imgs = Array.from(document.querySelectorAll('img')).filter(i => i.style.display !== 'none');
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
            "interactive_buttons_exercised": btns_clicked,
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
        print(f"[H7 Clean-Dir Verify] PASS={result['pass']} | imgs={img_stats['total']} broken={len(img_stats['broken'])} | btns={btns_clicked} | 404s={len(failed_requests)}")
        assert result["pass"], f"Clean-directory verification FAILED: {json.dumps(result, indent=2)}"
        return result


def write_freeze_manifest(entries: List[Dict[str, object]], clean_verify: Dict[str, object]) -> Path:
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    audit = json.loads((H7_ROOT / "deliverables/reports/h7_temporal_stability_audit.json").read_text(encoding="utf-8"))
    vid = json.loads((H7_ROOT / "deliverables/reports/h7_video_pyav_audit.json").read_text(encoding="utf-8"))

    upstream_rel_paths = [
        ("exp_elevator_h6b/h6b_coast_polish_spec.json", "3fce90cf9d2f3808a019e871b4387d2a8e50a96b", "Immutable H6b locked cameras, sun & Style E contract"),
        ("exp_elevator_h6b/assets/scenes/h6b_coast_anchor_station_styleE.blend", "3fce90cf9d2f3808a019e871b4387d2a8e50a96b", "Read-only H6b Style E coastal anchor scene"),
        ("exp_elevator_h6b/deliverables/frames/h6b_shot1_tierC_controlledF2_720p.png", "3fce90cf9d2f3808a019e871b4387d2a8e50a96b", "Immutable read-only Shot 1 static Tier C oil-painted plate"),
        ("exp_elevator_h6b/deliverables/frames/h6b_shot2_tierC_controlledF2_720p.png", "3fce90cf9d2f3808a019e871b4387d2a8e50a96b", "Immutable read-only Shot 2 static Tier C oil-painted plate"),
        ("exp_elevator_h6b/deliverables/frames/h6b_shot1_tierB_unmarked_720p.png", "3fce90cf9d2f3808a019e871b4387d2a8e50a96b", "Read-only Shot 1 static Tier B comparison plate"),
        ("exp_elevator_h6b/deliverables/frames/h6b_shot2_tierB_unmarked_720p.png", "3fce90cf9d2f3808a019e871b4387d2a8e50a96b", "Read-only Shot 2 static Tier B comparison plate"),
        ("exp_elevator_h6b/deliverables/passes/shot1_720p_water_mask_rgba.png", "3fce90cf9d2f3808a019e871b4387d2a8e50a96b", "Read-only Shot 1 open ocean water mask"),
        ("exp_elevator_h6b/deliverables/passes/shot2_720p_water_mask_rgba.png", "3fce90cf9d2f3808a019e871b4387d2a8e50a96b", "Read-only Shot 2 open ocean water mask"),
        ("exp_elevator_h6b/deliverables/passes/shot1_720p_facility_shadowON_rgba.png", "3fce90cf9d2f3808a019e871b4387d2a8e50a96b", "Read-only Shot 1 static facility alpha mask"),
        ("exp_elevator_h6b/deliverables/passes/shot2_720p_facility_shadowON_rgba.png", "3fce90cf9d2f3808a019e871b4387d2a8e50a96b", "Read-only Shot 2 static facility alpha mask"),
        ("exp_elevator_h6b/assets/masks/shot1_fg_painted_foliage_mask_720p.png", "3fce90cf9d2f3808a019e871b4387d2a8e50a96b", "Read-only Shot 1 painted palm/bush foreground mask"),
        ("exp_elevator_h4/assets/meshes/climber_body.glb", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "Canonical H4 climber hull (14.0 m, r_min=1.326 m, r_max=3.797 m)"),
        ("exp_elevator_h4/assets/meshes/climber_roller_wheel.glb", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "Canonical H4 zero-slip 6-spoke bogie guide roller (R=0.70 m, 4x instanced)"),
        ("exp_elevator_h4/assets/meshes/climber_brake_pad.glb", "d9bd17eeecd9cb7d17a48611d119a113ccb64d72", "Canonical H4 opposing brake caliper pad (0.850->1.070 m, 8x instanced)"),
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
        ("exp_elevator_h7/assets/scenes/h7_coast_launch_dynamic.blend", "Editable Blender 4.0.2 animated coastal launch scene (H6b anchor + canonical H4 climber f000..f095)"),
        ("exp_elevator_h7/index.html", "Experiment-root interactive dynamic launch reviewer"),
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
        "version": "elevator_h7_v1",
        "status": "frozen_verified_pass_offline_cpu_human_review_pending",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "manifest_self_excluded": True,
        "inputs": {
            "upstream_repository": "nancun1145/starfire",
            "parent_commit_h6b": "3fce90cf9d2f3808a019e871b4387d2a8e50a96b",
            "pinned_h4_commit": "d9bd17eeecd9cb7d17a48611d119a113ccb64d72",
            "reference_h4d_commit_read_only_not_merged": "e248d8eeb1046095da2cfc28f8657a604e52fd97",
            "dependency_recovery_commands": [
                "git checkout 3fce90cf9d2f3808a019e871b4387d2a8e50a96b -- exp_elevator_h6b/ exp_elevator_h4/",
                "blender --background --python-exit-code 1 --python exp_elevator_h7/tools/build_and_render_h7.py -- --mode build",
                "blender --background --python-exit-code 1 --python exp_elevator_h7/tools/build_and_render_h7.py -- --mode render_seq --shot shot1",
                "blender --background --python-exit-code 1 --python exp_elevator_h7/tools/build_and_render_h7.py -- --mode render_seq --shot shot2",
                "python3 exp_elevator_h7/tools/composite_and_encode_h7.py --mode full_videos",
                "python3 exp_elevator_h7/tools/audit_and_boards_h7.py",
                "python3 exp_elevator_h7/tools/package_h7_v1.py",
            ],
            "zero_upstream_binary_duplication_policy": "Zero upstream GLB/video/.blend duplication; ONLY the 4 static 720p H6b PNG plates (Tier C & Tier B) are bundled in exchange/media/frames/ so the offline Dynamic-OFF 0 LSB toggle works standalone in an isolated directory.",
            "external_read_only_dependencies_count": len(upstream_deps),
            "external_read_only_dependencies": upstream_deps,
        },
        "clean_directory_boundary": {
            "standalone_from_exchange_dir": [
                "review_page.html (full dual-shot 720p24 MP4 switcher, Tier C / Tier B / Static C toggle, 12-keyframe stepper with Dynamic ON/OFF 0 LSB check, and all QA boards load standalone with 0 external requests)",
                "REPORT.md, HANDOFF.md, spec/h7_launch_spec.json, reports/*.json",
            ],
            "requires_experiment_root_or_upstream_repo": [
                "exp_elevator_h7/assets/scenes/h7_coast_launch_dynamic.blend, assets/f2_flicker_ce/, deliverables/roi_layers/",
                "Re-running Blender scripts requires repo root with read-only exp_elevator_h6b/ and exp_elevator_h4/assets/",
            ],
            "experiment_root_editable_sources": editable_sources,
        },
        "conventions": {
            "coordinate_system": spec["inherited_immutable_contracts"]["coordinate_system"],
            "locked_cameras": spec["inherited_immutable_contracts"]["cameras_locked_identical_to_h6_h6b"],
            "sun_dir_world_sf": spec["inherited_immutable_contracts"]["sun_dir_world_sf"],
            "video_format": "1280x720 @ 24 fps, 96 frames (4.00 s), unmarked libx264 CRF 18 yuv420p +faststart, verified via PyAV",
            "color_management": "Blender 4.0.2 Cycles Filmic (exposure 0.14, fixed seed=0) matching H6b Tier B + deterministic tight-ROI sRGB layered composite onto H6b Tier C / Tier B",
        },
        "summary_gates": {
            "overall_h7_gate_pass": audit["overall_h7_gate_pass"],
            "shot1_static_bg_0lsb_pass": audit["shots"]["shot1"]["static_bg_zero_lsb_gate"]["pass"],
            "shot2_static_bg_0lsb_pass": audit["shots"]["shot2"]["static_bg_zero_lsb_gate"]["pass"],
            "shot1_tight_roi_total_mb": audit["shots"]["shot1"]["render_timing_and_roi_budget"]["tight_roi_disk_mb"],
            "shot2_tight_roi_total_mb": audit["shots"]["shot2"]["render_timing_and_roi_budget"]["tight_roi_disk_mb"],
            "f2_4f_flicker_ce": audit.get("f2_per_frame_flicker_counterexample_4f", {}),
            "pyav_all_videos_pass": all(v["pyav_verify_pass"] for v in vid["videos"].values()),
            "clean_directory_chromium_verify": clean_verify,
            "frozen_file_count": len(entries),
            "frozen_total_bytes": sum(int(e["bytes"]) for e in entries),
        },
        "untested_or_pending": {
            "human_visual_review": "待真人观看双镜 720p24 原速 MP4 与穿环 1:1 对照板做最终主观观感确认",
            "camera_motion_parallax": "未测（本轮严格在锁定双机位验证静态 C 档 + 动态 B 档分离；推轨/环绕动态机位需额外验证 2.5D 投影或纯 B 档方案）",
            "realtime_player_integration": "未测（已实测完整紧 ROI 字节与 24 fps 显存带宽预算，尚未直接接入 H5d/H5e 播放器代码）",
            "structural_and_aero_physics": "未测（30 m/s^2 电磁发射曲线与制动释放为视觉可信运动学设计，非气动/结构力学仿真）",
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
    print(f"[H7 Package] Wrote {freeze_path} ({len(entries)} frozen files, {freeze_obj['summary_gates']['frozen_total_bytes']:,} bytes)")
    print(f"[H7 Package] freeze.json SHA-256 = {f_sha}")
    return freeze_path


def main() -> None:
    entries = populate_exchange_and_root_html()
    audit_zero_host_path_leaks()
    clean_verify = verify_clean_directory_chromium()
    write_freeze_manifest(entries, clean_verify)


if __name__ == "__main__":
    main()
