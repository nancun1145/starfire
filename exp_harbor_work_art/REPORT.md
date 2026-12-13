# 《星火》02 · L3 作业机位（`Cam_E0_Work`）Style E 油画底图实验报告

> **一句话结论**：首张原生 `1344×756` Style E 厚涂油画底图（`plate.png`）与全新无船纯静态三维通道（线性米制相机轴深度 `depth_m.exr`、0-AA 法线、纯静态 ID、水面/接收面/前景近桩遮挡、无噪 Lambertian 静态投影）均达到 **`plate_v1` 正式交接冻结标准**；**技术对齐 PASS**（20 关键接触点盲点最大误差 `1.44 px <= 3.0 px`，全局位移 `(0, 0) px`，三类强制反例 100% 检出），**画风自评 PASS（真人盲评未测）**，**7 关键时刻 E1 动态层预演融合 PASS（正式实时引擎/05 联调与真机 GPU 性能未测）**。

---

## 1. 成品画面与交付决策（先看画面，再看数据）

### 核心视觉成品
- **主交付纯空油画底图（`1344×756` 原生无标记，无船/无人/无箱/无旧动态影）**：[`plate.png`](plate.png)（与冻结交接件 [`exchange/plate_v1/plate.png`](exchange/plate_v1/plate.png) 逐字节一致）
- **7 关键时刻 E1 真实 3D 动态层合图 + 关掉辅助层查空底总览板**：[`shots/e1_7moments_final_composite.png`](shots/e1_7moments_final_composite.png)
- **22 关键接触点独立盲点对齐 + 4× 局部放大检验板**：[`shots/alignment_22landmarks_and_4x_proof.png`](shots/alignment_22landmarks_and_4x_proof.png)
- **三类强制故障注入检出证据板**：[`shots/fault_injection_3cases_proof.png`](shots/fault_injection_3cases_proof.png)
- **Style E 跨尺度风格延续（L2 / L3 / 本底图）+ 5 处 1:1 原生笔触切片**：[`shots/plate_1to1_crops_and_style_compare.png`](shots/plate_1to1_crops_and_style_compare.png)
- **720p 与 1080p 三件套（无标记 / 1:1 原尺寸 / 叠线对照）**：
  - 720p：[`shots/deliverable_720p_unmarked.png`](shots/deliverable_720p_unmarked.png) · [`shots/deliverable_720p_1to1_crop.png`](shots/deliverable_720p_1to1_crop.png) · [`shots/deliverable_720p_wireframe_compare.png`](shots/deliverable_720p_wireframe_compare.png)
  - 1080p：[`shots/deliverable_1080p_unmarked.png`](shots/deliverable_1080p_unmarked.png) · [`shots/deliverable_1080p_1to1_crop.png`](shots/deliverable_1080p_1to1_crop.png) · [`shots/deliverable_1080p_wireframe_compare.png`](shots/deliverable_1080p_wireframe_compare.png)
- **10 秒 24 fps 关键时刻预演视频（离线编码，非真机帧率）**：[`movies/harbor_work_art_preview_24fps.mp4`](movies/harbor_work_art_preview_24fps.mp4)
- **交互式离线检验台**：[`index.html`](index.html)（含纯画全屏 `F` 键、22 点叠线、全部静态通道透明滑块、E1 七关键帧切换、3× 像素放大镜与三类反例页）

### 四态总判定表（严格区分「通过 / 限用 / 失败 / 未测」及三维度分离）

| 评估维度 | 状态 | 核心依据与边界说明 |
|---|---|---|
| **1. 技术对齐（几何/通道/反例）** | **通过（PASS）** | 全局栈桥 2D 梯度 NCC 位移 `(0, 0) px`；20 关键接触点无参考线独立盲点中位 `0.68 px`、最大 `1.44 px`（门限 `<= 3.0 px`，标注不确定性 `±0.75 px`）；水域语义 IoU `0.9608`；靠船走廊开放纯水 `100.0%`；纯静态 ID 中 `ID 8/9 = 0 px`，线性深度 `100%` 有效且空目录复跑 11/11 通道逐比特一致；三类强制故障注入 100% 检出。 |
| **2. 画风连续性与视觉纯度（自评）** | **通过（自评 PASS）** | 正常窗口整图先看、再查 1:1 切片：忠实延续 L2/L3 青铜时代暖金石岸、手凿厚涂木栈桥与青绿厚重河水，无塑料质感、无静止水花、无旧影/残船/路人/假地平线/文字框。**注：仅为执行方自评，未开展真人盲评。** |
| **3. 正式动作融合（预演 vs 正式）** | **限用（预演 PASS / 正式联调待 05）** | 用 E1 真实轨迹与真 3D Cycles Holdout 独立重出的动态 RGBA + 无噪 Lambertian 动态影完成 7 关键时刻检验，工人双足实落木板、近桩 P0 真实遮挡船体右舷、落箱 T7 清晰可读。但本轮仅覆盖全建 7 关键时刻静态预演，**正式连续 240 帧实时引擎合图、动态水波交互及 E2 最终动作资产替换须由 05 / E2 联调确认**。 |
| **4. 业务范围边界（全建静态）** | **限用（仅限 `Cam_E0_Work` 全建）** | 仅适用于 `Cam_E0_Work` 35 mm 作业近景全建静态底图；**禁止**直接套用于远景 35 mm（`Cam_L3`）或旧 29 mm 机位；不覆盖建造分阶段、不做 E3 差分光、不做 NPR/科幻化。 |
| **5. 失败项（已发现并留档的残余微瑕）** | **无阻断失败（0 项 FAIL）** | 首轮生图零失败调用；工程自检中曾暴露 3 处中间脚本缺陷（水面光滑材质导致 `DiffDir` 投影噪点、岸线 `np.roll` 边界回绕、QA 本地服务缺 HTTP 206 Range）均已在冻结前根治并复验通过。详见残余微瑕清单（第 6 节）。 |
| **6. 未测项（显式声明，绝不代填）** | **未测** | ① **真人盲评与玩家主观美术验收**（未开展）；② **真机独立 GPU 与目标游戏引擎实时合成帧率/显存占用**（本机为无独立 GPU 容器，仅测软件 2D/SwiftShader）；③ **建造分阶段切换、昼夜/E3 差分光与动态水花/船尾浪特效融合**（不在本轮范围）；④ **与 05 最终管线及 E2 新动作包的端到端联调**（并行开工，尚未合并）。 |

---

## 2. 上游基线锁定与 L2→作业机位几何核查

### 只读基线与字节级 SHA-256 核验
本实验在独立工作副本（分支 `exp/harbor-work-art`，父提交 `527d246b96fbe31cb5b63cf31165407db6607922`）下独立完成，仅新增 `exp_harbor_work_art/`，未修改 `exp_harbor_e1/`、其他实验或游戏代码。三份核心契约文件经 `sha256sum` 逐字节校验与指令完全一致：

| 上游只读文件 | 实测 SHA-256 | 校验状态 |
|---|---|---|
| `exp_harbor_e1/data/camera.json` | `2c56ba2f975908587f78d2d898d6c08973f3adbc57abab22034ad2774ee34215` | 完全匹配 |
| `exp_harbor_e1/data/surfaces.json` | `0a236feb23ffc53d5e6b112b0f448f7c7b2e8f5bb8153289c485b28a7ddc2632` | 完全匹配 |
| `exp_harbor_e1/data/motion.json` | `559efa2814c60cce83cac9ed0d377f0b633d214c778e51fd262792518fa966a2` | 完全匹配 |

跨分支只读参考均锁定至固定提交：`exp/ai-pipeline-t6-t7 @ bfa48f37605fdc0bfb2b61490c8955d09084d2de`（`l2_full_s2.webp`、`l3_coherent_nb3.png`、`run_exp1_l2_to_l3.py`）、`exp/harbor-review-c @ 0061284fb0228e5b521bb60feac5420ca502f799`、`exp/d-35mm-foundry @ 0c307a743ea1f672ce8543a44f3c9740e5f10c5a`。

### 为什么不能从 L2 / 远景 L3 直接 UV 投影生成本机位底图？
详见 [`data/l2_projection_audit.json`](data/l2_projection_audit.json) 与图 [`shots/step1_l2_projection_and_lighting_audit.png`](shots/step1_l2_projection_and_lighting_audit.png)：
1. **重投影有效覆盖极低且严重拉伸**：将纯静态 `Cam_E0_Work` 反投影至 `Cam_L2_42mm` 后，虽有 `98.10%` 像素落入 L2 视锥，但 **`91.15%` 处于掠射角或低分辨拉伸区**（中位尺度拉伸 `3.41×`，栈桥木板面拉伸高达 `3.79×`），另有 `1.90%` 视锥外与 `0.15%` 背面/自遮挡，**高置信可用像素仅 `6.80%`**（投至 `Cam_L3_35mm` 时高置信可用更低至 `0.05%`）。
2. **L2 粗代理栈桥存在 1.44–1.84 m 高程悬空**：旧 L2 代理栈桥盒体位于 `Z = 2.944–3.344 m`（较 E0 锁定测试板面 `Z = 1.50 m` 偏高 1.44–1.84 m，Exp C 中 `J` 点误差达 `23.02 px`），绝不可强行贴图投影。
3. **远景地标出框属严格光学必然**：`Cam_E0_Work` 俯角 `20.1054° > 半垂直视场角 16.1344°`，画面最上沿仍俯看水平面以下 `3.97°`。所有城邦远景地标（太阳神庙顶 `v = -632.2`、卫城 `v = -442.9`、三孔石桥 `v = -222.2`、右侧哨塔 `v = -327.1`、铸炉 `u = -2018.1`）均严格位于视锥之外，**严禁往水面里硬塞地平线或神殿**。

因此，本轮采用**“纯静态无标记新白模（严格锁几何与构图）+ L2 全城原画 + 同城地点图（仅继承 Style E 光色、笔触与文明材质）”双参考受控生成方案**。

---

## 3. 纯静态三维通道重渲、主光复核与旧 E0 污染清理

旧 E0 通道（`e0_object_id.png` / `e0_depth_16bit.png`）包含静止船体（`ID 8 = 33,190 px`）与船内 T7 横凳（`ID 9 = 286 px`），合计污染 `33,476 px`，直接删船补零会留下巨大深度洞。本轮通过参数化脚本 [`scripts/render_static_channels_and_audit.py`](scripts/render_static_channels_and_audit.py) 在 Blender 4.0.2 中彻底剥离全部 30 个动态对象（船体、船底、横凳、木箱、E0 工人及阴影），仅保留 7 个静态网格（`ID 1..7`）与 `Cam_E0_Work`、`E0_KeySun`，另存纯静态工程 [`static_scene/e0_static_only.blend`](static_scene/e0_static_only.blend) 并重新渲染完整纯静态通道（总览见 [`shots/step2_static_channels_vs_legacy_e0.png`](shots/step2_static_channels_vs_legacy_e0.png)）：

- **深度通道（`depth_m.exr` + `depth_valid_mask.png` + `depth_16bit_log_static.png`）**：
  - 经与 `Z = 0` 解析水面求交验证（误差 `< 0.001 m`），确认 Blender Cycles `Depth` 输出为**正向光轴相机深度 `Z_cam`（单位：米，非欧氏射线距）**。
  - 有效范围 **`[15.1777, 149.0703] m`**，无效值约定 **`0.0`** 并附 `depth_valid_mask.png`（全幅 `1,016,064 / 1,016,064 px = 100.0%` 有效）。
  - 完整修补旧 E0 `33,476 px` 船/凳空洞为无缝静态水面（`water.png = 791,615 px`）；非船区与旧 16 位对数深度中位误差仅 **`0.00025 m`**，船区原最大深度跳变达 **`29.2167 m`** 已被根除。
- **纯静态对象 ID / 法线 / 遮挡掩码（全部 0-AA `BOX 0.01`, `1 spp`）**：
  - `id.png` 仅含静态 `ID 1..7`（`ID 8 = 0 px`、`ID 9 = 0 px`）；`receiver_deck.png`（`ID 3`）`24,001 px`；前景近桩+侧板遮挡 `fg_static_occluder_mask.png` `11,561 px`（近桩 `5,650 px` + 侧板 `5,911 px`）；`shoreline_mask.png` `2,234 px`。
- **无噪 Lambertian 静态投影掩码与主光独立复核（[`data/light.json`](data/light.json)）**：
  - **关键技术修复**：初期直接读水面材质 `DiffDir` 时，因水面光泽/法线波纹在 1 spp 下随机走反射分支，导致水面对太阳投影出现散斑（仅 `10,832 px`）。改为 `100%` 纯白 Lambertian 漫反射 `material_override` + `0°` 平行光后，静态投影掩码恢复为无噪实心二值图 **`21,933 px`（`2.159%`）**。
  - **主光统一约定（从接收点指向太阳的世界单位向量）**：**`[+0.551270, -0.521200, +0.651500]`**（世界方位角 `-43.394°`、仰角 `40.655°`、Blender 线性色 `[1.0, 0.94, 0.84]`、能量 `2.85`、色彩空间 Linear Rec.709 → sRGB IEC 61966-2-1，曝光 `0.0 EV`）。
  - **独立桩影反算复核**：直接从渲染水面静态影反推太阳方向，近桩 `Pile #0` 影尖角度误差 **`1.272°`**、`Pile #2` 影尖误差 **`3.226°`**（主要来自桩顶倒角与像素量化），在 `light.json` 中诚实标注估计不确定性 **`3.23°`**。
- **空目录确定性复跑实测**：从空目录 `/tmp/repro_check_harbor_art` 执行冻结包内脚本 `exchange/plate_v1/static_scene/render_static_channels_and_audit.py`，`21.6 s` 完成，**11/11 核心通道（含 `depth_m.exr`、`normal_world.exr`、`id.png`、`water.png`、`receiver_deck.png`、`static_shadow_mask.png`）SHA-256 逐比特 100% 一致**。

---

## 4. 生图策略、独立盲点对齐与三类强制反例检验

### 一次成稿与零局部修补决策（[`data/generation_log.json`](data/generation_log.json)）
使用会话内获准图像模型（Nano Banana），输入无标记静态白模 [`control/e0_unmarked_ref.png`](control/e0_unmarked_ref.png) + [`assets_ro/ref/l3_coherent_nb3.png`](assets_ro/ref/l3_coherent_nb3.png) + [`assets_ro/ref/l2_full_s2.webp`](assets_ro/ref/l2_full_s2.webp) 与任务给定首张提示词原文，耗时 **`22.0 s`** 直接原生输出 **`1344×756`**（无缩放、无裁剪、无局部扭曲、无运行时平移）。经全画阅览、22 点无参考线盲点检验及 7 关键时刻 E1 动态合图验证后，所有关键指标一次性达标，判定**无需启动局部修补**（保留 100% 原生连续油画笔触，避免掩码边缘接缝风险，总生成次数 = **1**）。

### 预登记 22 关键接触点独立盲点对齐表（[`data/alignment_and_faults_report.json`](data/alignment_and_faults_report.json)）
所有 22 点均在 AI 生图**之前**锁定于 [`data/landmarks.json`](data/landmarks.json)。验收时将无标记成图裁剪为 22 块带随机偏移的 4× 切片（[`attempts/audit/cand_v1_blind_pick_tiles.png`](attempts/audit/cand_v1_blind_pick_tiles.png)，全程零参考线），独立人工点选同名点后再叠回白模，同时辅以 2D 梯度互相关（NCC，绝不使用最近强边缘作弊）。人工 4× 点选标注不确定性评估为 **`±0.75 px`**。

| 编号 | 类别 | 容差 | 3D 白模投影 `(u, v)` | 独立盲点 `(u, v)` | 盲点误差 (px) | 梯度 NCC 误差 (px) | 结论 |
|---|---|---:|---|---|---:|---:|---|
| `DK_NW_berth_near` | 关键 | `<=3` | `(593.86, 394.86)` | `(594.0, 394.5)` | `0.39` | `3.16` | PASS |
| `DK_NE_berth_far` | 关键 | `<=3` | `(673.13, 354.01)` | `(673.0, 354.0)` | `0.13` | `0.00` | PASS |
| `DK_SE_shore_far` | 关键 | `<=3` | `(1057.57, 400.59)` | `(1057.0, 401.0)` | `0.70` | `0.00` | PASS |
| `DK_SW_shore_near` | 关键 | `<=3` | `(1049.03, 472.00)` | `(1049.0, 471.5)` | `0.50` | `1.00` | PASS |
| `DK_berth_mid` | 关键 | `<=3` | `(639.10, 371.55)` | `(639.0, 372.0)` | `0.46` | `0.00` | PASS |
| `P0_near_top` | 关键 | `<=3` | `(615.57, 370.69)` | `(616.0, 371.0)` | `0.53` | `0.00` | PASS |
| `P0_near_deck` | 关键 | `<=3` | `(616.00, 397.98)` | `(616.5, 398.0)` | `0.50` | `0.00` | PASS |
| `P0_near_water` | 关键 | `<=3` | `(617.08, 467.14)` | `(617.0, 467.0)` | `0.16` | `1.00` | PASS |
| `P1_near_top` | 关键 | `<=3` | `(725.38, 397.65)` | `(725.5, 398.5)` | `0.86` | `0.00` | PASS |
| `P1_near_deck` | 关键 | `<=3` | `(725.13, 413.56)` | `(725.0, 414.5)` | `0.95` | `0.00` | PASS |
| `P1_near_water` | 关键 | `<=3` | `(724.06, 484.52)` | `(724.5, 485.0)` | `0.65` | `1.00` | PASS |
| `P2_near_top` | 关键 | `<=3` | `(857.21, 411.49)` | `(857.0, 412.5)` | `1.03` | `0.00` | PASS |
| `P2_near_deck` | 关键 | `<=3` | `(856.00, 434.38)` | `(856.0, 435.0)` | `0.62` | `0.00` | PASS |
| `P2_near_water` | 关键 | `<=3` | `(852.15, 507.72)` | `(853.0, 508.5)` | `1.15` | `9.06`（水纹扰动） | PASS |
| `P3_far_top` | 关键 | `<=3` | `(668.64, 340.26)` | `(669.5, 341.0)` | `1.13` | `0.00` | PASS |
| `P3_far_deck` | 关键 | `<=3` | `(668.65, 355.44)` | `(669.5, 355.5)` | `0.85` | `0.00` | PASS |
| `P4_far_top` | 关键 | `<=3` | `(779.27, 345.21)` | `(780.0, 346.0)` | `1.08` | `1.00` | PASS |
| `P4_far_deck` | 关键 | `<=3` | `(778.55, 369.15)` | `(779.5, 369.0)` | `0.96` | `1.00` | PASS |
| `P5_far_top` | 关键 | `<=3` | `(919.17, 355.98)` | `(919.5, 356.5)` | `0.62` | `0.00` | PASS |
| `P5_far_deck` | 关键 | `<=3` | `(917.06, 386.57)` | `(918.5, 386.5)` | `1.44` | `0.00` | PASS |
| `SH_lamp_base` | 近岸参考 | `<=6` | `(1187.93, 455.55)` | `(1185.0, 453.0)` | `3.88` | `1.00` | PASS |
| `SH_stall_post_fl` | 近岸参考 | `<=6` | `(1201.99, 400.19)` | `(1198.0, 402.0)` | `4.38` | `1.41` | PASS |

- **汇总统计**：20 关键点盲点误差中位 **`0.68 px`**、均值 **`0.74 px`**、最大 **`1.44 px`**（加上 `±0.75 px` 标注不确定性上界仍 `< 2.2 px < 3.0 px`）；20 点梯度 NCC 中位 **`0.00 px`**、P90 **`1.22 px`**；水域语义 IoU **`0.9608`**；陆地+栈桥 IoU **`0.8768`**；靠船走廊 `[260..590, 210..550]` 纯开放水面 **`100.0%`**；木板面暖木覆盖率 **`99.67%`**；近桩前景遮挡覆盖 **`99.84%`**。

### 三类强制故障注入反例检验（同一检测器直接读取当前产物）

| 检验用例 | 注入操作 | 检测器判定 | 捕获到的量化故障指标 |
|---|---|---|---|
| **基准（当前交付）** | 读取当前 `plate.png` + `static_passes/*` | **PASS** | `Shift=(0,0)px`, `NCC=0.4893`, `WaterIoU=0.9608`, `ID8/9=0px`, 20点最大 `1.44 px` |
| **反例 1：横移 +48 px** | 对 `plate.png` 整体水平右移 `+48 px`（边缘延展，无黑边作弊） | **FAIL（捕获）** | 检出全局位移 **`[+48, 0] px`**，20 点 NCC 中位误差 **`48.0 px`**，触发 `GLOBAL_SHIFT_FAIL` |
| **反例 2：换入远景地点图** | 以同城 35 mm 地点图 `l3_coherent_nb3.png` 替代底图 | **FAIL（捕获）** | `NCC=0.088 < 0.45`、`WaterIoU=0.163 < 0.78`、顶部亮天空入侵 **`82.9% > 5%`**、船道纯水暴跌至 **`7.7%`**、地标中位误差 **`23.42 px`** |
| **反例 3：保留旧静态船 ID** | 以旧 E0 `e0_object_id.png` + `e0_depth_16bit.png` 替代纯静态通道 | **FAIL（捕获）** | 检出动态船 **`ID 8 = 33,190 px`** + 横凳 **`ID 9 = 286 px`**、水面缺失 **`33,476 px`**、船区深度跳变 **`29.22 m`**、深度有效率跌至 `99.87%` |

---

## 5. E1 七关键时刻动态融合检查与双分辨率阅览记录

### 阅览顺序说明（先正常窗口整图与原速，再看局部）
1. **正常窗口整图 + 1.0× 原速视频首看**：在 720p 与 1080p 正常视窗下先审纯空底图 [`plate.png`](plate.png) 及 1.0× 原速播放 [`movies/harbor_work_art_preview_24fps.mp4`](movies/harbor_work_art_preview_24fps.mp4)，确认大明暗结构、冷暖水域、石岸透视、无天际线构图和 7 关键时刻的整体可读性。
2. **局部 1:1 切片与 4× 接触复查**：随后核查 [`shots/deliverable_1080p_1to1_crop.png`](shots/deliverable_1080p_1to1_crop.png)、[`shots/e1_7moments_final_composite.png`](shots/e1_7moments_final_composite.png) 与 7 帧全分辨合图（[`preflight/e1_7moments_final/`](preflight/e1_7moments_final/)）：
   - **`0.00 s (f=0)`**：工人持箱自赭石码头步上木栈桥，脚底紧贴石岸/木板接缝；9 m 木船在完全空旷的青绿河道中驶近。
   - **`3.80 s (f=91)`**：木船靠泊停稳，前景近桩 `P0` 经 Cycles 真 3D Holdout 精确遮挡船体右舷，无半像素渗边或叠重影。
   - **`5.00 s (f=120)`**：泊位发力离手瞬间，工人浅色麻衣在深青绿背景河水上剪影锐利（720p 人高 ~76–84 px），船身、桅杆与工人在水面/木板投下的独立 Lambertian 动态影与油画静态桩影方向一致。
   - **`5.25 s (f=126)`**：木箱越过船舷抛物飞行，高光箱体在深色水体与木船间辨识清晰。
   - **`5.67 s (f=136)`**：木箱稳稳落定 T7 横凳，箱角、船舷、近桩 `P0` 前后次序无误。
   - **`6.50 s (f=156)` & `8.50 s (f=204)`**：工人转身完毕空手沿木桥返回，动态投影随步伐平滑移动，留置 T7 横凳的木箱始终可见。
   - **关掉全部动态/辅助层检查空底**：回复至纯空 `plate.png`，确认零工人、零船体、零货箱、零残影、零静止水花。

---

## 6. 诚实自评、残余微瑕与画风/真人边界

- **自评结果（非真人评审）**：油画笔触尺度（2–6 px 实笔厚涂）、冷暖对比（暖金木板/赭石岸 vs 深青绿河水与冷调反照）、无塑料感与无旧影洁净度均达到直接交付 05 开展联调的水准。**本项目尚未开展真人盲评或外部美术总监评审（状态：未测）**，最终美术定版仍需真人检视 [`shots/deliverable_720p_unmarked.png`](shots/deliverable_720p_unmarked.png) 与 [`shots/deliverable_1080p_unmarked.png`](shots/deliverable_1080p_unmarked.png)。
- **如实记录的 4 处非阻断微瑕**：
  1. 近岸非接触道具 `SH_lamp_base`（`3.88 px`）与 `SH_stall_post_fl`（`4.38 px`）略微左移（均在 6 px 参考容差内，且工人/货箱/船均不接触该区）。
  2. `DK_SE_shore_far`（靠岸远角 `x≈1058, y≈406`）外侧留有一小段约 `3–4 px` 的装饰性木沿端头，对通行无遮挡。
  3. 三根近桩入水处绘有极轻的静态水面弯月细环（非动态溅起水花，位于泊船走廊外侧；若 05 后续叠加强动态水波着色器，建议沿 `near_piles_mask.png` 底部柔化融合）。
  4. 画面最右下角石岸带有一片自然延续自框外屋檐的深阴影块，与太阳光向一致但比纯白模略深，非工人走线区。

---

## 7. 运行检验与性能记录（严格拆分四类开销）

详细原始数据见 [`data/browser_qa_report.json`](data/browser_qa_report.json) 与 [`logs/browser_qa.log`](logs/browser_qa.log)。

- **测试设备与环境**：`Linux 6.18.65 (x86_64)` · `Intel(R) Xeon(R) CPU @ 2.30GHz`（2 逻辑核）· `7.77 GB RAM` · **无独立 GPU**。
- **浏览器**：`Chromium 159.0.8154.6`（Playwright Headless）· `console.error = 0` · `pageerror = 0` · `failed_requests = 0`（已为本地服务补齐 HTTP 206 Byte-Range 支持）。
- **四类性能严格分列**：
  1. **离线三维渲染耗时（Blender 4.0.2 CPU Cycles）**：全套纯静态通道 + 审计脚本 **`21.25 s`**（0-AA 几何通道 `1.72 s` + Lambertian 无噪投影 `3.25 s` + 8 spp 静态白模 `10.84 s`）；7 关键时刻 E1 动态 RGBA + Holdout 渲染 **`55.31 s`**（重算 7 帧 Lambertian 动态影仅 `18.79 s`）；PyAV `libx264` 10 s 24 fps 视频编码 **`5.12 s`**。
  2. **离线视频软件解码播放（1.0× 原速，Chromium `<video>`）**：`1344×756` / `10.0 s` / `playbackRate = 1.0`，`1.5 s` 挂钟时间内稳定推进 **`1.500 s`**，无报错（属离线编码视频软件解码，**不代表实时渲染帧率**）。
  3. **浏览器软件光栅化检验台实测（`HTMLCanvasElement 2D`，WebGL 探针为 `ANGLE Vulkan 1.3.0 / SwiftShader` 软件后端）**：
     - **720p 视窗（`1280×720`, `dpr=1`）**：实际画布后端 `1344×756`、CSS 展示 `940×529`；采样 `4.006 s`（`239` 帧）→ **`p50 = 16.7 ms` / `p95 = 16.7 ms` / `p99 = 16.8 ms`**。
     - **1080p 视窗（`1920×1080`, `dpr=1`）**：实际画布后端 `1344×756`、CSS 展示 `1344×756`（精确 1:1）；采样 `4.002 s`（`240` 帧）→ **`p50 = 16.7 ms` / `p95 = 16.7 ms` / `p99 = 16.8 ms`**。
  4. **真机 GPU 与目标游戏引擎实时表现**：**未测**（当前环境无独立 GPU，亦未接入游戏实时渲染管线）。

---

## 8. 冻结交接清单与复跑命令

- **正式冻结交接目录**：[`exchange/plate_v1/`](exchange/plate_v1/)（含 24 个冻结资产文件，不含清单自身，合计 `4.59 MiB`；预演测试件独立存放在 `preflight/`，不占用正式版本号）
- **冻结清单**：[`exchange/plate_v1/freeze.json`](exchange/plate_v1/freeze.json)
- **冻结清单自身 SHA-256**：`404087b3c666ee4fda851cbd90a9da7ccbc768862dc8ff73da150ed91f65c6aa`

### 一键复跑命令（在仓库根目录执行，零硬编码机器路径）
```bash
# 1. 空目录从零确定性复跑全部纯静态三维通道、主光复核与 22 点预登记
mkdir -p /tmp/repro_harbor_art
blender --background --python-exit-code 1 \
  --python exp_harbor_work_art/exchange/plate_v1/static_scene/render_static_channels_and_audit.py -- \
  --e1-dir exp_harbor_e1 \
  --ref-dir exp_harbor_work_art/assets_ro/ref \
  --out-dir /tmp/repro_harbor_art

# 2. 对当前产物执行 22 点对齐检验 + 三类强制故障注入验证
/usr/bin/python3 exp_harbor_work_art/scripts/validate_plate_and_faults.py

# 3. 复跑 E1 七关键时刻真 3D Holdout 动态合图（已缓存 RGBA 时 ~19s）
blender --background --python-exit-code 1 \
  --python exp_harbor_work_art/scripts/render_e1_7moments_cutouts.py -- \
  --plate exp_harbor_work_art/plate.png \
  --out-dir exp_harbor_work_art/preflight/e1_7moments_final \
  --board-out exp_harbor_work_art/shots/e1_7moments_final_composite.png \
  --skip-render-if-cached

# 4. 复跑 24fps 预演视频、720p/1080p 交付板与无头 Chromium QA
python3 exp_harbor_work_art/scripts/encode_preview_video_and_res_boards.py
python3 exp_harbor_work_art/scripts/run_browser_qa.py
```
