# 星火 04 · H9 戴森 Style E 标杆对齐、H6b 镜 2 热替换与太空统一枢纽交接手册（HANDOFF）

> **交接目录**：`exp_space_h9/exchange/space_h9_v1/`
> **独立分支**：`exp/space-h9-unified`（派生自 `exp/dyson-h8` 提交 `bea1faa247257715822f5e69a6d18ebe710391c5`，仅新增 `exp_space_h9/`，不改动任何旧实验目录，不复制任何原始上游资产入库）

---

## 一、审片与运行入口（严格区分离线独立审片 vs 仓库根实时枢纽）

### 1.1 独立离线审片（无需仓库、无需 `git archive`、无需 HTTP 服务、双击即看）
- **入口文件**：`exp_space_h9/exchange/space_h9_v1/review_page.html`（纯相对路径、零外部 CDN）
- **内含离线审片材料**：
  - `boards/`：4 张暗普鲁士蓝中文审片展板（`board_01` 三列 `H8 vs H9 vs H8b` Style E 对齐板、`board_02` 规模/单扇区 `gl.bufferSubData`/远景 `LOD 2` 抗闪板、`board_03` `H8b` 修复版 `H6b 镜 2 +8.0 m` 热替换与 `H7` 发射板、`board_04` 统一枢纽 HUD / 8 场景 `?bench=1` / 3 轮零泄漏与诚实矩阵板）；
  - `clips/h9_space_unified_dyson_styleE_720p30.mp4`：无字 720p30 4.000 s 英雄短片（`120` 帧、`3,682,356 B`、`+faststart`、PyAV `libx264` CRF 18、SHA-256 `fe6545d19d8ac2b069c4903785eb3f0acb4b56f77d83c9cf1b5204d3d334b586`）+ `clip_manifest.json`；
  - `frames/`：16 张无损 1280×720 H9 实时原帧（覆盖戴森 3 视角/3 规模/单扇区编辑/LOD2 与 `CE-H8-1`、海岸修复/旧瑕疵/H7 发射、3 张统一枢纽 HUD）；
  - `ref_thumbs/`：4 张由 `H8` 与 `H8b` 只读派生降采的 `960×540` JPEG 对照缩略图（专供 `file://` 离线卷帘交互对比，非原始上游文件拷贝）；
  - `reports/`：`REPORT.md`、`HANDOFF.md`、`h9_space_unified_spec.json`、`h9_inputs_audit.json`、`h9_eval_report.json`、`h9_gpu_bench_swiftshader.json`、`h9_shimmer_temporal_audit.json`、`h9_style_e_alignment_metrics.json`；
  - `freeze.json` + `freeze.json.sha256`：自排除完整性清单，可在任意干净目录执行 `sha256sum -c freeze.json.sha256` 校验。

### 1.2 仓库根实时总控枢纽与本地 RTX 3050 一键 `?bench=1`
若需在本地机器启动实时 WebGL2 统一枢纽或跑本地 **RTX 3050 真机 8 场景 `?bench=1`**：

1. **按需只读恢复外部兄弟分支参考至 `../upstream_refs/`**（树内 `exp_elevator_h4/h5c/h5d/h5e` 与 `exp_dyson_h8` 均已在当前分支内，无需恢复）：
   ```bash
   # 1) H8b 4 份精确锁定文件（H6b 镜 2 +8.0 m 修复定稿 + Shot 1/2 标杆 + 4 轨 Style E 规约）
   mkdir -p ../upstream_refs/h8b_61665ad && git archive 61665adbca89927a20c4eb7a31beb31b840d844e \
     exp_dyson_h8b/exchange/dyson_h8b_v1/h8b_dyson_spec.json \
     exp_dyson_h8b/exchange/dyson_h8b_v1/media/dyson_stills/h8b_shot1_tierC_controlledF2_1080p.png \
     exp_dyson_h8b/exchange/dyson_h8b_v1/media/dyson_stills/h8b_shot2_tierC_controlledF2_720p.png \
     exp_dyson_h8b/exchange/dyson_h8b_v1/media/h6b_shot2_fix/h6b_shot2_tierC_localEdit_deckUp8m_fixed_720p.png \
     | tar -x -C ../upstream_refs/h8b_61665ad

   # 2) 海岸电梯 H6 / H6b / H7 / H4c / H5 / hw_bench 外部只读兄弟参考
   mkdir -p ../upstream_refs/h6_630eb63  && git archive 630eb63e81153818761e1b19c8844dd74c87fa14 exp_elevator_h6  | tar -x -C ../upstream_refs/h6_630eb63
   mkdir -p ../upstream_refs/h6b_3fce90c && git archive 3fce90cf9d2f3808a019e871b4387d2a8e50a96b exp_elevator_h6b | tar -x -C ../upstream_refs/h6b_3fce90c
   mkdir -p ../upstream_refs/h7_587c8df  && git archive 587c8df6a4baff3595868e462d60ae3bd49516cf exp_elevator_h7  | tar -x -C ../upstream_refs/h7_587c8df
   mkdir -p ../upstream_refs/h4c_c73b071 && git archive c73b071fcded3661580b9f635198a4b949b66d66 exp_elevator_h4c | tar -x -C ../upstream_refs/h4c_c73b071
   mkdir -p ../upstream_refs/h5_f2287c4  && git archive f2287c4c03595564b7e9e4a31e2e83c40dddcf3d exp_elevator_h5  | tar -x -C ../upstream_refs/h5_f2287c4
   mkdir -p ../upstream_refs/hw_bench_3532398 && git archive 3532398ad996a6e9dfdecb7f10f42e7e4b6af09d exp_gpu_bench_hw | tar -x -C ../upstream_refs/hw_bench_3532398
   ```
2. **启动 16 挂载只读静态服务**：
   ```bash
   python3 exp_space_h9/web/serve.py --port 8210
   ```
3. **本地浏览器入口**：
   - **戴森群 Style E 实时交互**：`http://127.0.0.1:8210/exp_space_h9/web/index.html?scene=dyson`
   - **海岸电梯（H8b 修复 +8.0 m 默认 & H6b 旧件 A/B & H7 发射）**：`http://127.0.0.1:8210/exp_space_h9/web/index.html?scene=coast`
   - **本地 RTX 3050 一键 8 场景 `?bench=1`**：`http://127.0.0.1:8210/exp_space_h9/web/index.html?bench=1`
     - 完成后点击右侧面板 **「下载 JSON」**，自动输出兼容 `h5c_gpu_bench_report_v1` 的真机硬件报告（自动标注 `backendClass = "hardware_gpu"` 与 `realHardwareGpuTested = true`）。
   - **无损回退入口**：`http://127.0.0.1:8210/exp_elevator_h5e/web/index.html` 与 `http://127.0.0.1:8210/exp_dyson_h8/web/index.html`

---

## 二、关键指标与硬门禁速查

- **全量自动化绿灯**：输入审计 **`6/6` PASS**（30 树内 + 24 外部 + 267 张 H7 ROI + 零复制），评测门禁 **`19/19` PASS**，无字 MP4 录制与解码校验全 PASS，3 轮 `Coast ↔ Dyson` 热切句柄恒定（Dyson `23 -> 23 -> 23`，Coast `7 -> 7 -> 7`），所有会话 `disposeAndVerify()` 残余归零（`zeroLeak = true`）。
- **Style E 量化对齐**：`View A` 普鲁士蓝负空间 `8.60% -> 76.98%`（`H8b 65.79%`）、左减右明度 `+0.20 -> +13.46`（`H8b +14.74`）；`View C` 负空间 `1.22% -> 43.91%`（`H8b 39.65%`）、暖冷 `R-B` `+81.10 -> +19.88`（`H8b +20.00`）。
- **实时硬预算与抗闪烁**：戴森 `Draws = 4–5 <= 8`、`Tex = 1 <= 16`（海岸 H7 `4 <= 16`）；单块 `393,216 B` VBO 零重建，单扇区 `gl.bufferSubData` 仅 `24,576 B` / `32,784 B`（其余 11 扇区 `0 B`）；View A 8,192 `LOD 2` 整场减面 **`225.41×`**、SwiftShader 同步提速 **`10.44×`**（`4,147.5 -> 397.1 ms`）、24 帧拉普拉斯高频闪烁 RMS **`9.7276 <= 10.0`**（较 `CE-H8-1` 压制 **`16.744×`**）。
- **H6b 镜 2 热替换**：默认挂载 `H8b` 定稿（SHA-256 `b529a763...a544f2`），WebGL2 直通 MAE `0.000`，甲板 ROI `[690,275,910,425]` 修复差异 MAE **`23.9645`**（`30.71%` 像素差 `>20`），A/B 切旧件句柄零增长（`6 -> 6`），叠加 `H7` 攀爬器发射零穿帮。

---

## 三、目录与可编辑源码索引

| 路径 | 用途 |
|---|---|
| `exp_space_h9/h9_space_unified_spec.json` | 4 轨 H8b 契约、6 色 Style E 锚点、54 份锁定输入、H6b 热替换契约、8 场景基准与硬门禁总规范 |
| `exp_space_h9/web/index.html` | 统一太空实时枢纽中文界面（`Coast ↔ Dyson` 顶栏切换、单扇区控制台、H6b 修复 A/B、`?bench=1`、H5e/H8 回退） |
| `exp_space_h9/web/js/dyson_h9_math.js` | H8b 4 轨力学、紧凑两带 384 KiB VBO 分片、单扇区字节范围与 View A/B/C 三分法相机预设（UMD） |
| `exp_space_h9/web/js/dyson_h9_mesh.js` | 参数化骨白陶瓷导环/Hero 穹顶桁架（`4,056` tri）、暗青镶边铜金六角帆 `LOD 0 (156) / LOD 1 (28)`、`LOD 2 (1,536)` 与暖金光束网格 |
| `exp_space_h9/web/js/dyson_h9_renderer.js` | Style E WebGL2 渲染器（单 VBO 局域 `gl.bufferSubData`、`CE-H8-1/2` 钩子、`H5eParallelCompile` 与 `disposeAndVerify()`） |
| `exp_space_h9/web/js/space_h9_coast_adapter.js` | 零改动复用 H5e 海岸播放器并注入 `H8b` 修复版 `H6b 镜 2 +8.0 m` 热替换、SHA-256 实测与 A/B 切换 |
| `exp_space_h9/web/js/space_h9_bench.js` | 兼容 `h5c_gpu_bench_report_v1` 的统一 8 场景双口径基准（2 海岸 + 6 戴森 + 单扇区 `subData` 微基准） |
| `exp_space_h9/web/js/space_h9_hub_app.js` | 单画布 `Coast ↔ Dyson` 热切状态机、`navigationToken` 防抢镜、HUD 同步与 `window.__SPACE_H9__` 自动化桥接 |
| `exp_space_h9/web/shaders/dyson_h9_*.glsl` | 9 个 GLSL ES 3.00 着色器（普鲁士蓝深空与纤维日冕写深、骨白导环、暗青铜金六角帆、带限 `LOD 2` 阵列带壳、暖金光束） |
| `exp_space_h9/web/serve.py` | 端口 `8210` 16 挂载只读静态服务（JS Worker MIME、`?delay_ms=`、禁用图 HTTP 403、302 保留参数重定向） |
| `exp_space_h9/tools/verify_h9_inputs.py` | 54 份锁定输入 + 267 张 H7 ROI + VBO 数学 + 零复制 + `serve.py` 冒烟审计（6/6） |
| `exp_space_h9/tools/run_h9_eval.py` | 全量 19 门禁自动化评估（支持 `--phase check12 / check34 / bench / all`）、24 帧抗闪与独占 8 场景基准 |
| `exp_space_h9/tools/capture_h9_clips.py` | 无字 720p30 4.0 s Style E 短片录制（PyAV `libx264`）与独立解码核验 |
| `exp_space_h9/tools/build_h9_boards_and_freeze.py` | 4 张高清中文展板、离线交接包、`freeze.json` 冻结与干净目录无头核验 |

---

## 四、给下游联调与真机复测的硬边界提醒

1. **严禁混淆硬件与软件口径**：本交接包中所有 WebGL2 耗时均来自 `software_swiftshader`（`realHardwareGpuTested = false`）；`clip_manifest.json` 中的 `180.82 fps` 为纯 CPU PyAV 视频解码速度，**绝非实时渲染帧率**。H9 在独立显卡（RTX 3050）、核显、Apple Silicon、移动 GPU 及 Firefox/Safari 上的表现均为 **`未测`**，最终视觉验收 **`待真人反馈`**。
2. **干净目录完整性核验**：拷贝 `exp_space_h9/exchange/space_h9_v1/` 到任意干净目录后，可在该目录运行 `sha256sum -c freeze.json.sha256` 校验冻结清单哈希。
