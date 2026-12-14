# Starfire M1 交接说明 · `lookback_m1_v1`

本交接包位于 [`exchange/lookback_m1_v1/`](file:///home/antigravity/starfire_harbor_m1/exp_harbor_m1/exchange/lookback_m1_v1/)，对应独立实验分支 **`exp/harbor-m1`**（基于 `a042c28a0f746ebb1b6ecced053f133c31269795`，仅新增 `exp_harbor_m1/` 目录，未修改任何既有分支、主线或上游只读输入）。

---

## 1. 冻结包目录结构与校验入口

完整性校验索引见 [`exchange/lookback_m1_v1/freeze.json`](file:///home/antigravity/starfire_harbor_m1/exp_harbor_m1/exchange/lookback_m1_v1/freeze.json)（登记冻结目录内除 `freeze.json` 本身外全部文件的字节数与 SHA-256）：

| 路径 | 内容与用途 |
|---|---|
| `meta/camera_m1_lookback.json` | 正式新机位 `Cam_M1_Lookback` 完整内参 `K`、外参 `cam_to_world_4x4` / `world_to_cam_4x4`、基向量与世界太阳方向 |
| `meta/m1_space_audit_and_anchors.json` | 全城粗代理↔作业空间 `1:1` 单位映射说明、6 项上游冲突登记、5 项背面设计补全、15 个跨镜头同名锚点（含 3 个留出核验点 `A05/A12/A15`）及 2 类错位漂移反例 |
| `meta/m1_proxy_inventory.json` | 共享代理全量网格清单、对象 ID 拆分表及增量修补记录 |
| `meta/m1_static_channels_meta.json` | `Cam_M1_Lookback` 静态通道深度范围、对象 ID 像素统计与多源重投影覆盖比例 |
| `meta/m1_ai_generation_log.json` | 单次精绘清底的 3 图输入顺序、耗时、哈希与人工审核待验声明 |
| `meta/m1_plate_residual_eval.json` | 新清底油画 vs 新机位 0-AA 代理轮廓边缘残差与清底无船/人/箱核检 |
| `meta/m1_dynamic_manifest.json` | 109 帧（装卸短段 `f060–f164` + `f000/f030/f204/f239`）ROI、去重映射、`motionSource` 解耦配置与渲染耗时 |
| `meta/m1_storage_and_cost_metrics.json` | 原始生产素材 / 审片视频 vs 游戏增量下载精确字节拆分 |
| `m1_static/*` | `m1_plate.png`（`1344×756` 纯净清底）、`m1_white_model.png`、`m1_reproj_visible.png`、`m1_missing_and_grazing_mask.png`、`depth_m.exr`、`depth_16bit_log_static.png`、`static_rg16_id.png`、`normal_cam.png`、`id.png`、`water.png`、`shore_land.png`、`receiver_deck.png`、`fg_occluders.png`、`static_shadow_mask.png` |
| `m1_dynamic/*` | 全新从 `Cam_M1_Lookback` 与 `Cam_M1_Mirror` 重渲的独立层：`ship_rgba/rg16`（35 帧去重）、`crate_rgba/rg16`（79 帧去重）、`worker_rgba/rg16`（109 帧）、`water_V2_rgba`（109 帧）、`deck_A_T3_alpha`（109 帧） |
| `scripts/*` | 全流程零硬编码重建脚本（步骤 1 / 3 / 3b / 4） |

---

## 2. 共享世界坐标系与机位约定

- **坐标系**：与 `Cam_L2`（42 mm）、`Cam_L3`（35 mm）、`Cam_E0_Work`（35 mm）采用**严格 `1:1` 恒等变换**（`R = I, t = [0, 0, 0], s = 1.0`），Blender 右手系、单位米、`Z` 向上、河面 `Z = 0.000 m`、校准木栈桥板面 `Z = 1.500 m`。
- **正式回望机位 `Cam_M1_Lookback`**：
  - 分辨率 `1344 × 756`，传感器 `36.0 × 20.25 mm`，焦距 `35.0 mm`（`f_px = 1306.6667`，主点 `(671.5, 377.5)`）
  - 机位世界坐标 `[-36.5, 75.5, 14.8]`，`yaw = -26.0°`（相对 `Cam_L3` 偏航差 `-20.5°`），`pitch_down = 7.6°`
  - 共用世界太阳 `E0_KeySun`（receiver→sun 单位向量 `[0.55127, -0.52120, 0.65150]`）
- **深度编码约定**：`RG16+ID`（`0.003 m/step`，`zTol = 0.008 m`，2-pass 边缘深度补洞，与 E3/E5 线性 Rec.709 合成器 1:1 兼容）。

---

## 3. 运动源解耦与后续替换 E6 的更新清单

本实验严格遵守**静态清底与动态运动源解耦**原则。当前运动源锁定为只读上游 `exp_harbor_e2 (e2_v1)` + `exp_harbor_e5 (worker_e5_v1)`（`C13_wonder_100pct_complete` 满建终态）。

后续当 **01 号实验（E6 动作优化分支）** 冻结并接入 `Cam_M1_Lookback` 时：

| 资源分类 | 替换 E6 后是否需要更新 | 具体原因与重烘范围 |
|---|---|---|
| **`m1_static/*`（清底油画、深度、法线、ID、岸水/阴影遮罩）** | **无需重绘、无需重烘（0 变动）** | 清底严格零人物/零船/零箱，机位与建筑代理不变 |
| **`m1_dynamic/worker_rgba` & `worker_rg16`** | **必须重烘** | 人物骨架/动作轨迹改变，在 `Cam_M1_Lookback` 紧 ROI 内重渲即可（实测 109 帧仅 `~28 s` CPU） |
| **`m1_dynamic/crate_rgba` & `crate_rg16`** | **必须重烘** | 持箱手位、抛物离手点及落凳节奏随动作调整（实测 79 唯一姿态仅 `~9.3 s` CPU） |
| **`m1_dynamic/deck_A_T3_alpha`** | **必须重烘** | 工人与木箱在木栈桥板面上的动态 T3 太阳投影随新姿态同步更新（`R0` 静态参考帧无需重烘，仅重跑 `R1`） |
| **`m1_dynamic/ship_rgba` & `ship_rg16`** | **若船路不变则无需重烘** | 仅当 E6 修改船体靠泊轨迹时重烘 35 帧去重船体（`~31.4 s` CPU） |
| **`m1_dynamic/water_V2_rgba`** | **若船路不变则无需重烘** | 船体平面镜像与水线接触 AO 仅依赖船体世界姿态；船路不变即可 100% 复用 |
| **`meta/m1_dynamic_manifest.json`** | **必须更新** | 同步新的 `motionSource.currentProvider`、帧数、ROI 与时间戳 |

> **未建态约束**：若后续拓展至非满建阶段（如 `C01_river_locked_s0`），不得复用本 `C13` 清底或作为未建态回退，必须由状态闸门阻断或按对应建造态重绘新清底。

---

## 4. 外部只读依赖清单（重建时需提前具备）

离线审片（`replay/index.html`）仅依赖本分支同仓同根下的只读 `exp_harbor_work_art/`（`plate.png` 与 `l3_coherent_nb3.png`），其余 `Cam_E0_Work` 109 帧紧 ROI 同步层已自带于 `replay/work_e0_layers/`。

若需从零重跑全套 Blender 重建命令，需按固定提交只读检出以下 7 个上游分支：

| 依赖 | 仓库与固定提交 SHA | 用途 |
|---|---|---|
| `exp_harbor_work_art` | `a042c28a0f746ebb1b6ecced053f133c31269795` | `plate_v1`（`plate.png`/`camera.json`/`e0_static_only.blend`）与 `l3_coherent_nb3.png`（SHA-256 `45045522...`） |
| `exp_ai_pipeline` + `exp_concept_proxy` | `0061284fb0228e5b521bb60feac5420ca502f799` | 全城粗代理原脚本 `run_exp1_l2_to_l3.py`、`l2_proxy_meta.json`、`bronze_land` 地形源图 |
| `exp_harbor_e1` | `527d246b96fbe31cb5b63cf31165407db6607922` | 栈桥高度校正 `surfaces.json` 与实测木桩控制点 |
| `exp_harbor_e2` | `9dfab1551e51749aeabc5e1f9d73c162f7ff27f9` | `scene_e2.blend`、`hero_ship_lod.glb`、`motion_e2.json`、`layers_manifest.json` |
| `exp_harbor_e3` | `9901620953a02327b86d47400652cd495a568bad` | F1 船/木箱着色器方法、`f3_brush_512_seed1337.png`、`static_rg16_id.png` |
| `exp_harbor_e4` | `14c41cef36c703a18ac28b4341dcab21c4096641` | E4 平面镜像反射与水线接触 AO 方法、`Cam_E0_Work` 同步水层 `water_V2_rgba` |
| `exp_harbor_e5` | `41dbe3a21f3f94d7215de690f44ecbf0f21b7f07` | 模块化搬运工 `scene_e5_worker.blend` 与 `worker_e5_v1` |
| `exp_visual_states_d` | `d350222a176836585f67b86a150e873ce919b9ac` | `C13_wonder_100pct_complete` 全建状态条件定义 |
