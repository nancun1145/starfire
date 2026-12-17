# 星火 01 · M8 交接说明（`harbor_m8_v1`）

本文档严格区分 **「可直接独立离线审片的材料」** 与 **「需先恢复上游只读依赖才能运行的实时交互播放器」**，并提供完整复现、一键只读恢复脚本及 13 条精确锁定 SHA 的 `git archive` 恢复命令。

---

## 1. 入口区分：离线独立审片 vs 交互运行

### A. 独立离线审片入口（无需恢复任何上游分支，解压或单目录即可直看）

位于交接包 `exp_harbor_m8/exchange/harbor_m8_v1/`（顶层目录亦有对应源件）：

- **中文实验报告与交接说明**：[REPORT.md](REPORT.md) · [HANDOFF.md](HANDOFF.md) · [README.md](README.md)
- **3 张高清中文审片展板（零叠字）**：
  - 展板 1（陆地 L2 T2 生长/青铜→铁器改造 + L3 双角色零重拉 + L4 E8 青铜单纹 `0 LSB`）：[m8_board1_land_l2_t2_l3_l4_unified.png](../qa_boards/m8_board1_land_l2_t2_l3_l4_unified.png)
  - 展板 2（深海 G2 L2 海盆 `U0→U1` 跨机位同步 + L3 双游动体同屏 + 480 帧纯水栖 `0.0000%` 实证）：[m8_board2_ocean_g2_l2_l3_dual_swimmer.png](../qa_boards/m8_board2_ocean_g2_l2_l3_dual_swimmer.png)
  - 展板 3（5 场景双后端基准、6-Pass `<= 16` 采样器清点、3 轮跨生态 `0 B` 回收与 RTX 3050 待测矩阵）：[m8_board3_perf_samplers_and_zero_leak.png](../qa_boards/m8_board3_perf_samplers_and_zero_leak.png)
- **9 张 1280×720 浏览器实拍图**：
  - 陆地 L2 铸坊青铜→铁器改造中段 `p=0.50`（C2D D+，`0 px` 早燃）：[m8_l2_t2_retrofit_p050_c2d.png](../qa_captures/m8_l2_t2_retrofit_p050_c2d.png)
  - 陆地 L2 铸坊铁器 `S2` 运营态（WebGL2 Pass 5，`11/16` 采样器）：[m8_l2_iron_s2_op_gl2.png](../qa_captures/m8_l2_iron_s2_op_gl2.png)
  - 陆地 L3 作业机位双角色零重拉 `f136`（`M3 dup=0, E7 dup=0, rPx=0, L2/L4/海=0 B`）：[m8_l3_harbor_dualrole_f136.png](../qa_captures/m8_l3_harbor_dualrole_f136.png)
  - 陆地 L4 仓库 E8-L4 B 档 + 3.33% 铸铜 + W5 `stateC_RGB` `f038`（Canvas2D D+）：[m8_l4_e8_tierB_bronzeB_f038_c2d.png](../qa_captures/m8_l4_e8_tierB_bronzeB_f038_c2d.png)
  - 陆地 L4 仓库 E8-L4 B 档 + W5 `stateC_RGB` `f038`（WebGL2 Pass 3，`7/16` 采样器，与 C2D 严格 `0 LSB`）：[m8_l4_e8_tierB_bronzeB_f038_gl2.png](../qa_captures/m8_l4_e8_tierB_bronzeB_f038_gl2.png)
  - 深海 G2 L2 海盆俯瞰 `U1` 双游动体 `f038`（C2D D+，`陆=0 B`）：[m8_ocean_l2_basin_u1_f038_c2d.png](../qa_captures/m8_ocean_l2_basin_u1_f038_c2d.png)
  - 深海 G2 L3 洋流商港 `U1` 双游动体 `f038`（C2D D+，双体同屏、`陆=0 B`）：[m8_ocean_l3_dual_u1_f038_c2d.png](../qa_captures/m8_ocean_l3_dual_u1_f038_c2d.png)
  - 深海 G2 L3 洋流商港 `U1` 双游动体 `f038`（WebGL2 Pass 4，`9/16` 采样器，与 C2D 严格 `0 LSB`）：[m8_ocean_l3_dual_u1_f038_gl2.png](../qa_captures/m8_ocean_l3_dual_u1_f038_gl2.png)
  - E2 状态闸门阻断（`C01_river_locked_s0` + 深海 L3，`0 px / 0 req / 0 B / sim=0`）：[m8_c01_ocean_g2_blocked.png](../qa_captures/m8_c01_ocean_g2_blocked.png)
- **结构化实测 JSON 与冻结清单**：[m8_parity_and_gates.json](../meta/m8_parity_and_gates.json) · [m8_all_tiers_benchmarks.json](../meta/m8_all_tiers_benchmarks.json) · [freeze.json](../freeze.json)

### B. 实时交互播放器入口（需先在仓库根执行下方只读依赖恢复脚本或 13 条 `git archive` 命令）

- **交互入口页面**：[replay/index.html](../replay/index.html)（由 [replay/m8_config.js](../replay/m8_config.js) 与 [replay/m8_engine.js](../replay/m8_engine.js) 驱动）
- **本地 HTTP 启动命令**（在仓库根目录执行，勿用 `file://`）：
  ```bash
  bash exp_harbor_m8/scripts/restore_m8_readonly_inputs.sh
  python3 -m http.server 8000
  ```
- **支持的 URL 直达参数**：
  - `?eco=land|ocean`
  - `?cam=L2_Foundry|L3_Work|L3_Lookback|L4_E8|Ocean_L2|Ocean_L3`（亦兼容 `Cam_L2_FoundryEra / Cam_E0_Work / Cam_M1_Lookback / Cam_M4_Shelter / Cam_L4_Warehouse / Cam_G2_BasinOverview / Cam_G1_OceanHarbor`）
  - `?era=bronze|iron`、`?l2Stage=S0|S1|S2`、`?l2Trans=static|s0_to_s1|s1_to_s2|retrofit_bronze_to_iron|demolish_iron_to_bronze|demolish_s2_to_s1|demolish_s1_to_s0`、`?l2P=0..1`
  - `?upgrade=u0|u1`、`?oceanFrame=0..59`、`?l4Frame=0..59`、`?l4Lod=A|B`、`?e8Preset=clean|bronze_clean|stateC_RGB|stateC_Boff|stateC_Bonly|stateM75_RGB|stateM75_Bonly`
  - `?bench=1`（页面就绪后自动运行 5 场景 C2D vs WebGL2 全生态基准并触发下载 `m8_device_benchmark_hw.json`）
- **推荐审片直达 URL**：
  - 陆地默认展示入口：`http://127.0.0.1:8000/exp_harbor_m8/replay/index.html`
  - 陆地 L2 铸坊青铜→铁器改造 `p=0.50`：`http://127.0.0.1:8000/exp_harbor_m8/replay/index.html?cam=L2_Foundry&era=iron&l2Stage=S2&l2Trans=retrofit_bronze_to_iron&l2P=0.50`
  - 陆地 L4 E8-L4 B 档 + 3.33% 铸铜 + W5 铜绿：`http://127.0.0.1:8000/exp_harbor_m8/replay/index.html?cam=L4_E8&l4Frame=38&l4Lod=B&e8Preset=stateC_RGB`
  - 深海 G2 L2 海盆俯瞰 `U1`（陆地 `0 B` 冷启）：`http://127.0.0.1:8000/exp_harbor_m8/replay/index.html?eco=ocean&cam=Ocean_L2&upgrade=u1&oceanFrame=38`
  - 深海 G2 L3 洋流商港 `U1` 双游动体（陆地 `0 B` 冷启）：`http://127.0.0.1:8000/exp_harbor_m8/replay/index.html?eco=ocean&cam=Ocean_L3&upgrade=u1&oceanFrame=38`
  - 真机 RTX 3050 一键全生态自动跑测：`http://127.0.0.1:8000/exp_harbor_m8/replay/index.html?bench=1`
  - E2 状态闸门阻断核验：`http://127.0.0.1:8000/exp_harbor_m8/replay/index.html?sample=C01_river_locked_s0&eco=ocean&cam=Ocean_L3`

---

## 2. 上游只读依赖恢复（一键脚本 / 13 条精确锁定 `git archive`）

`exp/harbor-m8` 分支树内已自带 M3、M3b（`packs_c/` 与 E2 状态闸门脚本）、M6b（`packs_e7/` 与索引）及 M7 等 7 个同祖先只读输入；其余 13 个跨分支只读兄弟实验素材（沿用 M7 的 10 条 + 本轮新增的 `02-T2`、`S1`、`03-G2` 3 条）**严禁拷贝进 `exp_harbor_m8/`**，直接运行一键脚本 [restore_m8_readonly_inputs.sh](../scripts/restore_m8_readonly_inputs.sh) 或在仓库根目录按以下精确锁定 SHA 执行只读恢复：

```bash
# 1–10. 沿用 M7 的 10 条只读上游（M4 / M4b / W2b / W3 / W3b / W4 / M6-L4 / E7 / E8-L4 / G1）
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

# 11. M8 新增 — 02-T2 施工生长与青铜→铁器局部改造 (0dd3279b)
git archive 0dd3279bb630c920b25e78b6608631254b87aedb exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_growth_order_l8.png exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_s2_iron_crop.png exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_s2_iron_thermal_l8.png exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_s2_iron_weathering_rgba.png exp_era_t2_growth/exchange/era_t2_growth_v1/foundry_s2_iron_picking_id.png exp_era_t2_growth/exchange/era_t2_growth_v1/t2_era_resolver.js exp_era_t2_growth/exchange/era_t2_growth_v1/t2_era_state.json exp_era_t2_growth/exchange/era_t2_growth_v1/t2_samples_curated.json | tar -x

# 12. M8 新增 — S1 L2 首都底图与 S0/S1/S2_bronze 局部切片 (2956858e)
git archive 2956858e84e654143df093613df5bf7ad81abd9c exp_visual_states_s1/shots/s1_base_plate.png exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s0_bare_crop.png exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s1_construction_crop.png exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s2_complete_crop.png exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s1_picking_id.png exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s2_picking_id.png exp_visual_states_s1/exchange/visual_states_s1_v1/foundry_s2_water_bounce_l8.png exp_visual_states_s1/exchange/visual_states_s1_v1/summit_s0_crop.png exp_visual_states_s1/exchange/visual_states_s1_v1/summit_s1_crop.png exp_visual_states_s1/exchange/visual_states_s1_v1/summit_s2_crop.png exp_visual_states_s1/layers/workbench/w5_foundry_leftbank_B0_rgba.png exp_visual_states_s1/layers/workbench/w5_foundry_leftbank_thermal_l8.png | tar -x

# 13. M8 新增 — 03-G2 深海 L2 海盆 + U0/U1 跨机位同步 + 棘鳐二号角色 60 帧 (55e2dfcd)
git archive 55e2dfcd43cbc88f28df5c1f85a57cfd2fd0ac8f exp_ocean_g2/exchange/ocean_g2_v1/static/g2_basin_l2_plate_u0.png exp_ocean_g2/exchange/ocean_g2_v1/static/g2_basin_l2_plate_u1.png exp_ocean_g2/exchange/ocean_g2_v1/static/g2_harbor_l3_plate_u1.png exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l2_static_rg16_id.png exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l2_seabed_receiver_mask.png exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l2_u1_beacon_rgba.png exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l2_u1_rg16_id.png exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l3_u1_beacon_rgba.png exp_ocean_g2/exchange/ocean_g2_v1/static/g2_l3_u1_rg16_id.png exp_ocean_g2/exchange/ocean_g2_v1/data/g2_runtime_manifest.json exp_ocean_g2/exchange/ocean_g2_v1/data/cameras_g2_ocean.json exp_ocean_g2/layers/g2_runtime | tar -x
```

---

## 3. 复现脚本与真机 RTX 3050 一键导测步骤

1. **复现 Step 1（20 项复合硬门禁、480 帧双后端纯水栖扫描、展板 1–2 与 9 张 1280×720 实拍）**：
   ```bash
   python3 exp_harbor_m8/scripts/step1_verify_m8_parity_and_gates.py
   ```
   对应脚本：[step1_verify_m8_parity_and_gates.py](../scripts/step1_verify_m8_parity_and_gates.py)
2. **复现 Step 2（同机 5 场景 × 3 冷 / 3 热双后端 SwiftShader 基准与展板 3，支持 `--phase` 断点续跑）**：
   ```bash
   python3 exp_harbor_m8/scripts/step2_benchmark_m8_all_tiers.py --phase all
   # 或按阶段分段运行：--phase l2_t2 / l3_harbor / l4_e8 / ocean_l2 / ocean_l3 / finalize
   ```
   对应脚本：[step2_benchmark_m8_all_tiers.py](../scripts/step2_benchmark_m8_all_tiers.py)
3. **复现 Step 3（23 项上游 SHA-256 锁定校验、零宿主路径/零拷贝审计、自排除 `freeze.json` 打包与隔离干净目录无头开箱验真）**：
   ```bash
   python3 exp_harbor_m8/scripts/step3_freeze_m8_handoff.py
   ```
   对应脚本：[step3_freeze_m8_handoff.py](../scripts/step3_freeze_m8_handoff.py)
4. **真机硬件 GPU（RTX 3050 D3D11）一键基准导出**：
   - 方式一（URL 自动运行）：先执行 `restore_m8_readonly_inputs.sh` 并启动 `python3 -m http.server 8000`，随后在真机浏览器打开 `http://127.0.0.1:8000/exp_harbor_m8/replay/index.html?bench=1`，页面将自动按顺序执行全部 5 场景（`L2-T2_IronRetrofit`、`L3-Harbor_DualRole`、`L4-E8_BronzeB`、`Ocean-L2_BasinU1`、`Ocean-L3_G2DualSwimmer`）的 Canvas2D D+ 与 WebGL2 6-Pass 基准并自动导出 `m8_device_benchmark_hw.json`（schema：`starfire.m8.device_self_benchmark.v1`）。
   - 方式二（手动勾选）：打开默认页面，在右侧底部确认勾选 `L2 / L3 / L4 / 海L2 / 海L3`，点击 **「▶ 运行真机全生态基准并导出 JSON」**。

---

## 4. 帧、坐标、色彩、深度与 6-Pass 采样器约定

- **画幅与帧率**：`1344×756 @ 24 fps`；陆地 L2 生长/时代改造段 `36` 帧（`1.50 s`，滑杆 `p ∈ [0, 1]`）；陆地室外 L3 `f060–f161`（102 帧 / `4.25 s`）；仓内 L4 E8 `f000–f059`（60 帧 / `2.50 s`）；深海 G2 L2/L3 `f000–f059`（60 帧 / `2.50 s`，`Ocean_Cut` 在 `f023 → f024` 完成 L2→L3 切镜并保持全局 `U0/U1` 状态）。
- **坐标系**：屏幕左上角 `(0, 0)`、`+x` 向右、`+y` 向下；世界坐标沿用 Blender 右手 Z-up 米制。
- **色彩空间与 `0 LSB` 精度约定**：底图与输出均为 8-bit sRGB；所有风化遮罩（W2b/W3/W3b/W4/W5）、生长序图（`foundry_growth_order_l8.png`）与 `RG16+ID` 深度图均为 Linear Non-sRGB；所有阴影、风化、生长与游动体合成在 Rec.709 线性空间完成后单次编码至 sRGB。WebGL2 Pass 3/4/5 内置严格 IEEE-754 `float32` `SRGB_LUT[256]` 与 `LIN_TH[256]` 二分量化表，使 L4 E8-L4 全部 6 组 W5 预设与动态 `f038` 实现 C2D === Python Ref === WebGL2 严格 **`0 LSB`（`0` 差异像素）**。
- **L2 铸坊 T2 规则**：单张 `12,312 B` `foundry_growth_order_l8.png` 驱动 `S0→S1`、`S1→S2`、`S2_bronze→S2_iron` 及反向拆除；外部受保护像素 `0 LSB`；`p < 0.95` 时高炉炉膛（`x < 248, y ∈ [348, 406)`）火焰/热辉严格 `0 px`（同时保留原有火盆 #12/#13 不受干扰）；只读 `t2_era_resolver.js` 裁决 `era="iron" + S0` 强制锁定 `S0`（`0 LSB`）、未知/非法状态安全回退 `S0`；离开 L2 调用 `releaseL2Cache()` 回收至 `0 B`。
- **深海 G2 规则**：L2 海盆与 L3 洋流商港共享全局 `U0 / U1` 开关（跨机位零跳回），同屏合成 `G1` 墨鱼运输体 + `G2` 棘鳐侦察体及 `max()` 柔和阴影并集（`depth_eps = 0.025 m`，`u1_eps = 0.015 m`，水下阴影色偏 `[0.020, 0.085, 0.135]`）；前景珊瑚拱 `ID=52` 与 `U1` 洋流信标环 `ID=57` 精确遮挡；全 480 帧实拍纯水栖红线（`rRatio=1.15, rDiffMin=18.0, rMin=40.0`；`magenta: R>=140 & B>=140 & G<=min(R,B)*0.55`）全部 `0 px`。
- **WebGL2 D3D11 `<= 16` 采样器硬约束（6-Pass 全部实测断言）**：
  - `Pass 0 (packMasks)` = `3 / 16`
  - `Pass 1 (staticWeather)` = `6 / 16`
  - `Pass 2 (dynamicComposite)` = `14 / 16`
  - `Pass 3 (l4WarehouseE8)` = `7 / 16`
  - `Pass 4 (oceanG2Dual)` = `9 / 16`
  - `Pass 5 (l2FoundryT2)` = `11 / 16`
  - 全引擎单 Pass 峰值 **`14 / 16 <= 16`**。
- **23 项锁定上游指纹**：全部登记在 [freeze.json](../freeze.json) 的 `fixed_inputs` 字段中并经 SHA-256 自动核验。
