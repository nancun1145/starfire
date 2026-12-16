# 星火 01 · M7 交接说明（`harbor_m7_v1`）

本文档严格区分 **「可直接独立离线审片的材料」** 与 **「需先恢复上游只读依赖才能运行的实时交互播放器」**，并提供完整复现与 `git archive` 恢复命令。

---

## 1. 入口区分：离线独立审片 vs 交互运行

### A. 独立离线审片入口（无需恢复任何上游分支，解压或单目录即可直看）

位于交接包 `exp_harbor_m7/exchange/harbor_m7_v1/`（顶层目录亦有对应源件）：

- **中文实验报告与交接说明**：[REPORT.md](REPORT.md) · [HANDOFF.md](HANDOFF.md) · [README.md](README.md)
- **双生态与 E8-L4 切换审片板**：[m7_board1_dual_eco_and_e8_l4_audit.png](../qa_boards/m7_board1_dual_eco_and_e8_l4_audit.png)
- **M7 零重拉与双生态性能/回收对比板**：[m7_board2_zero_refetch_and_dual_eco_perf.png](../qa_boards/m7_board2_zero_refetch_and_dual_eco_perf.png)
- **6 张 1280×720 浏览器实拍图**：
  - 陆地 L3 零重拉（`f136`，HUD 实显 `M3:8(复0/退0) · E7:6(复0/退0) · rPx=0 · 海0.0K`）：[m7_l3_zero_refetch_work_f136.png](../qa_captures/m7_l3_zero_refetch_work_f136.png)
  - 仓内 E8-L4 B 档 LOD + 3.33% 青铜 + W5 `stateC_RGB`（`f038` C2D）：[m7_l4_e8_tierB_bronzeB_f038_c2d.png](../qa_captures/m7_l4_e8_tierB_bronzeB_f038_c2d.png)
  - 仓内 E8-L4 B 档 LOD + W5（`f038` WebGL2 Pass 3，`7/16` 采样器）：[m7_l4_e8_tierB_bronzeB_f038_gl2.png](../qa_captures/m7_l4_e8_tierB_bronzeB_f038_gl2.png)
  - 深海 G1 珊瑚拱 `ID=52` 精确遮挡 `2,157 px`（`f008` C2D，`陆0.00M`）：[m7_g1_ocean_f008_coral_arch_c2d.png](../qa_captures/m7_g1_ocean_f008_coral_arch_c2d.png)
  - 深海 G1 停靠触发 `海1`（`f038` WebGL2 Pass 4，`5/16` 采样器，`陆0.00M`）：[m7_g1_ocean_f038_dock_gl2.png](../qa_captures/m7_g1_ocean_f038_dock_gl2.png)
  - E2 状态闸门阻断（`C01_river_locked_s0` + `?eco=ocean`，`0 px / 0 req / 0 B / sim=0`）：[m7_c01_ocean_blocked.png](../qa_captures/m7_c01_ocean_blocked.png)
- **结构化实测 JSON 与冻结清单**：[m7_parity_and_gates.json](../meta/m7_parity_and_gates.json) · [m7_dual_eco_benchmarks.json](../meta/m7_dual_eco_benchmarks.json) · [freeze.json](../freeze.json)

### B. 实时交互播放器入口（需先在仓库根执行下方 10 条只读依赖恢复命令）

- **交互入口页面**：[replay/index.html](../replay/index.html)（由 [replay/m7_config.js](../replay/m7_config.js) 与 [replay/m7_engine.js](../replay/m7_engine.js) 驱动）
- **本地 HTTP 启动命令**（在仓库根目录执行，勿用 `file://`）：
  ```bash
  python3 -m http.server 8000
  ```
- **推荐审片 URL**：
  - 陆地青铜河港默认入口：`http://127.0.0.1:8000/exp_harbor_m7/replay/index.html`
  - 仓内 E8-L4 B 档 + 3.33% 青铜 + W5 铜绿直达：`http://127.0.0.1:8000/exp_harbor_m7/replay/index.html?cam=Cam_L4_Warehouse&l4Frame=38&l4Lod=B&e8Preset=stateC_RGB`
  - 深海洋流商港 (`G1`) 零陆地冷启直达：`http://127.0.0.1:8000/exp_harbor_m7/replay/index.html?eco=ocean&oceanFrame=8`
  - 状态闸门深海阻断直测：`http://127.0.0.1:8000/exp_harbor_m7/replay/index.html?sample=C01_river_locked_s0&eco=ocean&oceanFrame=8`

---

## 2. 上游只读依赖恢复命令（10 条 `git archive`，保持零拷贝）

`exp/harbor-m7` 分支树内已自带 M3、M3b（`packs_c/` 与 E2 闸门脚本）、M6b（`packs_e7/` 与索引）等 6 个同祖先只读输入；其余 10 个外部只读兄弟实验素材（含本轮新增的 `E8-L4` 与深海 `G1`）在仓库根目录按以下精确锁定 SHA 恢复（不修改 git 工作树历史）：

```bash
git archive 63673a19e58f0bb990455313e4ea4c377ebdd79e exp_harbor_m4/exchange/shelter_m4_v1/static | tar -x
git archive 3ccf586e3d92759fc71463ee90e9e9c3a2a5ed58 exp_harbor_m4b/layers/runtime_m4b | tar -x
git archive e01107a2e837e45ab7fda5f01d2112c04e83ba93 exp_weathering_w2b/exchange/weathering_w2b_v1/stone_quay_D_mask_rgba.png exp_weathering_w2b/exchange/weathering_w2b_v1/wood_jetty_D_mask_rgba.png | tar -x
git archive e4194d08dae191f5b6bda5b6d730d36f7d1e70d7 exp_weathering_w3/exchange/weathering_w3_v1/m1_stone_quay_C_noG_mask_rgba.png exp_weathering_w3/exchange/weathering_w3_v1/m1_wood_jetty_B_writable_l8.png | tar -x
git archive 48b0f931953168ef03fc63da9ef0de5f9c8429be exp_weathering_w3b/exchange/weathering_w3b_v1/m4_stone_quay_B_mask_rgba.png exp_weathering_w3b/exchange/weathering_w3b_v1/m4_wood_jetty_B_noG_mask_rgba.png exp_weathering_w3b/exchange/weathering_w3b_v1/m1_stone_quay_w3b_synced_rgba.png | tar -x
git archive 706a028b41ff6991d1166d82213c5515560467dc exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_C_mask_rgba.png exp_weathering_w4/exchange/weathering_w4_v1/e0_bridge_waterline_persist_l8.png exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_C_halfres_rgba.png exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_waterline_halfres_l8.png exp_weathering_w4/exchange/weathering_w4_v1/m1_bridge_B_writable_l8.png | tar -x
git archive 2374210fcade5dad5410082b6f59022c2d0733ec exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/static exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/layers/l4_runtime | tar -x
git archive e001a45e5ab84d235bfbec0609a9aa67d7845ce9 exp_harbor_e7/layers/role2_work exp_harbor_e7/layers/role2_lookback | tar -x
git archive 93e46b83be77733909c9702eac8a7205d739f52c exp_l4_closeup_metal_b/layers/bronze_static/l4_plate_with_bronze_base.png exp_l4_closeup_metal_b/exchange/l4_closeup_metal_b_v1/masks/e8_l4_weathering_RGB_mask_rgba.png exp_l4_closeup_metal_b/layers/tierB_runtime | tar -x
git archive b570cfcb24ae26cf4e65ca1cb717630f5206beb6 exp_ocean_g1/static/g1_ocean_plate.png exp_ocean_g1/static/g1_static_rg16_id.png exp_ocean_g1/layers/g1_runtime | tar -x
```

> 若要运行 `step1_verify_m7_parity_and_gates.py` 中的上游参考对照，额外再从 `2374210f` 恢复 `exp_harbor_m6_l4/exchange/harbor_m6_l4_v1/layers/l4_key_stills`、从 `93e46b83` 恢复 `exp_l4_closeup_metal_b/layers/w5_bronze_720p/e8_w5_stateC_full_RGB_720p.png` 及从 `b570cfcb` 恢复 `exp_ocean_g1/layers/g1_key_stills` 即可。

---

## 3. 复现脚本与真机自测步骤

1. **复现 Step 1（27 项门禁、60 帧双后端纯水栖扫描、Board 1 与 6 张截图）**：
   ```bash
   python3 exp_harbor_m7/scripts/step1_verify_m7_parity_and_gates.py
   ```
2. **复现 Step 2（同机 3× 冷/热基准与 Board 2，支持 `--phase` 断点续跑）**：
   ```bash
   python3 exp_harbor_m7/scripts/step2_benchmark_m7_dual_eco.py --phase all
   ```
3. **复现 Step 3（19 项上游哈希校验、`freeze.json` 冻结与隔离干净目录开箱验真）**：
   ```bash
   python3 exp_harbor_m7/scripts/step3_freeze_m7_handoff.py
   ```
4. **真机硬件 GPU 一键基准导出**：
   在目标桌面/笔记本浏览器中打开 `replay/index.html`，确认右侧勾选 `L3`、`L4-E8`、`G1-Ocean`，点击 **「▶ 运行真机 D+ vs GL2 基准并导出 JSON」**，自动下载 `m7_device_benchmark_hw.json`（schema：`starfire.m7.device_self_benchmark.v1`）。

---

## 4. 帧、坐标、色彩与采样器约定

- **画幅与帧率**：`1344×756 @ 24 fps`；陆地室外 `f060–f161`（102 帧 / `4.25 s`），仓内 L4 `f000–f059`（60 帧 / `2.50 s`），深海 `G1` `f000–f059`（60 帧 / `2.50 s`）。
- **坐标系**：屏幕左上角 `(0, 0)`、`+x` 向右、`+y` 向下；世界坐标沿用 Blender 右手 Z-up 米制。
- **色彩空间**：底图与输出均为 8-bit sRGB；W3b/W4/W5 风化遮罩与 `RG16+ID` 深度图均为 Linear Non-sRGB；所有阴影、风化与角色合成在 Linear Rec.709 空间完成后单次编码至 sRGB。
- **深度编码与遮挡**：
  - 陆地室外：`RG16+ID` 步长 `0.003 m`，容差 `zTol = 0.008 m`，优先级 `crate(0) < worker(1) < role2(1.5) < ship(2)`；
  - 仓内 L4 / E8-L4：步长 `0.003 m`，`depth_eps = 0.015 m`，`idAct == 0` 边缘做 1-pass 3×3 最小深度填充，阴影严格限 `ID ∈ {21, 41, 45}`；
  - 深海 `G1`：步长 `0.003 m`，`depth_eps = 0.025 m`，3×3 最小深度边缘填充，水下柔和阴影色偏 `[0.020, 0.085, 0.135]`；纯水栖红线 `rRatio=1.15, rDiffMin=18.0, rMin=40.0`、`magenta: R>=140 & B>=140 & G<=min(R,B)*0.55`。
- **WebGL2 D3D11 `<= 16` 采样器硬约束**：`Pass 0 = 3`、`Pass 1 = 6`、`Pass 2 = 14`、`Pass 3 (L4+E8 单 RGBA8 遮罩) = 7`、`Pass 4 (G1 深海) = 5`，峰值 `14 / 16`。
- **19 项锁定上游指纹**：全部记录在 [freeze.json](../freeze.json) 的 `fixed_inputs` 字段中并经 SHA-256 自动核验。
