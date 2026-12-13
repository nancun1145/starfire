# 《星火》02 → 05 / E2 正式冻结交接说明 (`HANDOFF.md`)

> **交接版本**：`plate_v1`（状态：`FROZEN_FOR_HANDOFF`）  
> **交接目录**：[`exchange/plate_v1/`](exchange/plate_v1/)  
> **冻结清单**：[`exchange/plate_v1/freeze.json`](exchange/plate_v1/freeze.json)  
> **清单自身 SHA-256**：`404087b3c666ee4fda851cbd90a9da7ccbc768862dc8ff73da150ed91f65c6aa`  
> **冻结规则**：本版本已冻结；后续任何修改均须升版至 `plate_v2` 并重新生成 `freeze.json`。预演与测试合图位于 [`preflight/`](preflight/)，不占用正式交付版本号。

---

## 1. 给 `05`（合成管线）与 `E2`（动态动作层）的核心接口契约

| 项 | 强约束约定（写死在 `freeze.json` 中） |
|---|---|
| **唯一适用视野** | **`Cam_E0_Work`**（35 mm，`36 × 20.25 mm`，`1344 × 756`，俯角 `20.1054°`，全建青铜码头近岸装卸机位）。**严禁**与远景 35 mm（`Cam_L3`）或旧 29 mm 镜头混用。 |
| **像素坐标** | 原点在左上 `(0, 0)`，像素中心 `(u, v)`，`u ∈ [0, 1343]`、`v ∈ [0, 755]`；严格按 `camera.json` 内外参投影（`camera.json` 与上游 `exp/harbor-e1` 逐字节一致，SHA-256 `2c56ba2f...`）。 |
| **世界坐标** | Blender 右手 Z 向上，单位：米；水面 `Z = 0.0 m`，栈桥板面 `Z = 1.50 m`（锁定测试假设）。 |
| **静态深度约定** | **`depth_m.exr`** 为 32-bit float **正向相机光轴深度 `Z_cam`（单位：米，非射线欧氏距）**；有效范围 `[15.1777, 149.0703] m`；无效值 sentinel = **`0.0`**，并配二值掩码 **`depth_valid_mask.png`**（`255`=有效，`0`=无效；本机位全幅 `100.0%` 有效）。同步提供纯静态 16 位对数视差图 `depth_16bit_log_static.png` 供旧工具交叉校验。 |
| **严禁使用的旧通道** | **严禁**将上游 `exp_harbor_e1/data/e0_passes/e0_object_id.png` 或 `e0_depth_16bit.png` 当作静态通道（其含 `ID 8` 船 `33,190 px` + `ID 9` 横凳 `286 px` 及 `29.22 m` 深度污染）。请只读取本冻结包的 `id.png`、`depth_m.exr`、`water.png`！ |
| **抗锯齿覆盖率 (AA)** | `depth_m.exr`、`depth_valid_mask.png`、`depth_16bit_log_static.png`、`normal_cam.png`、`normal_world.exr`、`id.png`、`water.png`、`receiver_deck.png` 及 `occlusion/*.png` 全部为 **0-AA**（Cycles 1 spp, `BOX` 滤镜宽 `0.01`）；`plate.png` 为原生连续油画笔触 RGB。 |
| **Alpha 与色彩传递函数** | `plate.png` 为**不透明 8-bit RGB（无 Alpha）**，色彩传递函数 **sRGB IEC 61966-2-1**（Standard 视图变换，曝光 `0.0 EV`，gamma `1.0`）；EXR/法线/ID/掩码均为 **Linear / Raw 非色彩数据**。参考预演切图（`preflight/e1_dynamic_cutouts/dyn_rgba_f*.png`）为**非预乘直通 Alpha（Straight RGBA）**。 |
| **时间与帧号** | 10.0 秒 @ 24 fps，原始帧号 `f0–f239`；本轮预演验证关键帧取整为 `f0 (0.00s), f91 (3.80s), f120 (5.00s), f126 (5.25s), f136 (5.67s), f156 (6.50s), f204 (8.50s)`。 |
| **太阳光向约定** | 详见 `light.json`：统一记录为**从接收点指向太阳的世界单位向量** **`[+0.551270, -0.521200, +0.651500]`**（方位 `-43.394°`，仰角 `40.655°`，独立桩影复核误差 `1.27° / 3.23°`）。 |
| **动态投影叠加避重** | `plate.png` 已包含全部静态物（栈桥/桩/岸边棚架）的固有油画投影，其精确几何范围记录在 `occlusion/static_shadow_mask.png`（`21,933 px`）。**05 叠加动态船/工人/木箱投影时，请仅在 `static_shadow_mask == 0` 的受光静态面上乘暗，避免静态阴影被二次加深！** |

---

## 2. 冻结交接文件清单（24 个文件，全部写入 `freeze.json`）

| 相对路径（基于 `exchange/plate_v1/`） | 用途 |
|---|---|
| `plate.png` | 主交付 `1344×756` Style E 纯空油画底图（无船/无人/无箱/无旧动态影，20 关键点盲点最大误差 `1.44 px`） |
| `depth_m.exr` | 32-bit float 正向光轴线性深度（米，无效=`0.0`，0-AA） |
| `depth_valid_mask.png` | 二值有效深度掩码（`100%` 有效） |
| `depth_16bit_log_static.png` | 纯静态 16 位对数深度（兼容 `camera.json` 解码公式） |
| `normal_cam.png` / `normal_world.exr` | 0-AA 相机空间 RGB 法线 / 32-bit float 世界空间单位法线 |
| `id.png` | 0-AA 纯静态对象 ID（`1` 岸、`2` 水、`3` 桥面、`4` 侧板、`5` 近桩、`6` 远桩、`7` 岸边道具；`8/9 = 0 px`） |
| `water.png` / `receiver_deck.png` | 纯静态水面掩码（`791,615 px`，零船洞）/ 栈桥接收板面掩码（`24,001 px`） |
| `occlusion/near_piles_mask.png` | 近桩前景遮挡掩码（`5,650 px`，泊位船体右舷遮挡核心） |
| `occlusion/fg_static_occluder_mask.png` | 近桩+侧板联合前景静态遮挡掩码（`11,561 px`） |
| `occlusion/far_piles_mask.png`、`side_planks_fascia_mask.png`、`occluder_props_mask.png`、`shoreline_mask.png` | 细粒度静态遮挡与岸线掩码 |
| `occlusion/bg_static_behind_berth_mask.png`、`fg_static_infront_berth_mask.png` | 以泊位前沿深度 `Z_cam = 27.14 m` 切分的前后静态深度参考掩码 |
| `occlusion/static_shadow_mask.png` | Lambertian 无噪纯静态投影范围掩码（`21,933 px`，防止动态影重复叠加） |
| `light.json` | 主光向量、色彩空间、曝光、桩影复核误差、固定阴影与 Style E 色阶参考 |
| `landmarks.json` | 事前锁定的 22 关键接触点、作业走廊及旧 E0 深度审计记录 |
| `camera.json` | 上游 `Cam_E0_Work` 相机参数（逐字节锁定） |
| `generation_log.json` | 完整 AI 生图输入、提示词、原始输出、标准化变换与零修补决策记录 |
| `static_scene/e0_static_only.blend` | 剥离全部 30 个动态对象的纯静态 Blender 4.0.2 工程 |
| `static_scene/render_static_channels_and_audit.py` | 经空目录试跑验证（11/11 逐比特一致）的确定性重渲脚本 |

---

## 3. 限用范围与未测边界提示（交接必读）

1. **未做真人美术盲评**：当前美学与画风判定为执行方自评，请下游联调前安排真人审阅 `plate.png` 及 720p/1080p 无标记图。
2. **仅全建单状态**：不包含建造分阶段、E3 差分光、昼夜变化或船体动态水花特效；近桩入水处带有轻微静水弯月细环，叠加动态水面波纹时建议与 `near_piles_mask.png` 边缘柔和过渡。
3. **未测真机 GPU 合成性能**：本实验无独立 GPU，真机实时深测遮挡/投影合成性能须在 `05` 目标运行环境中实测。
4. **严禁运行时平移或局部扭曲底图**：任何动作对齐偏差必须在动态 3D 层查相机/地面假设，禁止拉伸或平移 `plate.png` 迁就动作。
