# `weathering_w3b_v1` 通道规范、坐标/色彩约定与三镜（M3 + M4b）合成顺序

## 1. 坐标、帧率与色彩空间约定

- **3D 坐标系**：Blender Z-up 右手系，单位为米（`m`），严格对齐 `scene_m1_shared_proxy.blend`、`scene_m4b_shelter_motion.blend` 与三机位相机标定文件（`camera_e0_work.json`, `camera_m1_lookback.json`, `camera_m4_shelter.json`）。
  - 石岸平面标高：`Z = 1.465 m`
  - 木栈桥平面标高：`Z = 1.500 m`
  - 棚檐屋面代理（`M4_Shelter_Roof_Timber`）：中心 `(-3.5098, 107.9099)`，沿岸长 `3.12 m` × 宽 `2.30 m`（`7.18 m²`），斜顶高 `Z = 3.525..3.845 m`；垂直落雨方向 `-Z`，檐口过渡带 `0.15 m`。
  - 太阳直射方向（Blender Cycles `step1_render_m4b_layers.py`）：`SUN_DIR = (+0.55127, -0.52120, +0.65150)`（仰角 `40.65°`）。
- **像素坐标系与帧率**：左上角原点 `(0, 0)`，`1344×756`（`16:9`），OpenCV 针孔投影 `P = K [R|t]`；世界动画 `24 fps`，统一核查帧 `f111, f136, f145, f161`，统一天气时钟 `dry_time_min ∈ [0, 90]` 与动作帧 `f` 完全解耦。
- **色彩空间**：
  - 原画底图（`work_bridge_plate.png`, `m1_plate.png`, `m4_plate.png`）与最终输出帧：**sRGB 8-bit**。
  - 所有湿润运行图（`*_mask_rgba.png`, `*_writable_l8.png`）：**Linear Non-sRGB**（禁用 sRGB 解码；RGB 已向 `A=0` 外扩 `8 px` 消除双线性采样黑边）。
  - 全部湿润变暗、饱和度、天光冷偏与后续影子/水/动层叠加：**严格在 Linear Rec.709 中运算**，最终一次性转回 sRGB 8-bit。

---

## 2. 区分“能否淋雨”与“太阳能否晒到”（防重复相乘约定）

1. **前置核查**：实测 W3 共享场无任何旧遮雨项（`w3_had_existing_rain_shelter_term = false`），不存在重复相乘风险。
2. **正交物理分解**：
   - **能否淋雨（`rain_exposure ∈ [0, 1]`）**：仅由 3D 屋面代理与重力方向 `-Z` 投影决定（`smoothstep(-0.075m, +0.075m, signed_dist_to_roof_rect)`）。**若某机位画面内存在垂直屋面干区，直接将 `rain_exposure` 折入现有 `A`（可写权）通道，不增第 5 通道！**
   - **太阳能否晒到（`B = sun_exposure ∈ [0.05, 1.0]`）**：由 3D 屋面沿 `-SUN_DIR` 投下的斜向太阳影决定（`shelter_roof_oblique_sun_shadow_exact3d`）。太阳影区仍受直落雨浸湿（`rain_exposure = 1.0`），并在停雨后因无日照而**最晚变干**。
   - **实测几何结果**：在 `Cam_M4_Shelter` 中，屋面垂直雨线 `100%` 落在画面底边外 `≥ 0.946 m`（`0 px` 在画内），而底部暗带 `34,735 px`（可靠石板 `55.3%`）实为棚顶斜向太阳影。因此 **M4 无需任何遮雨通道（`0 B`）**，直接采纳 B 档（复用 W3 共享场 + 精确 3D 棚顶太阳影）。

---

## 3. 三机位最小可行运行通道表

| 机位 | 表面 | 推荐文件与 ROI | 通道定义 | 省略通道 | 运行字节 | W3b 增量 |
|---|---|---|---|---|---:|---:|
| **`Cam_E0_Work`** | 石岸 + 木板 | 沿用 W2b `stone_quay_D_mask_rgba.png` + `wood_jetty_D_mask_rgba.png` | `R/G/B/A` 全通道 | 无 | `145,145 B` | **`0 B`**（屋面干区与可写面交集 `0 px`） |
| **`Cam_M1_Lookback`** | 石岸 + 木板 | W3 冻结版：`m1_stone_quay_C_noG_mask_rgba.png` + `m1_wood_jetty_B_writable_l8.png`<br>（或同步版 `m1_stone_quay_w3b_synced_rgba.png`） | 石：`R/B/A`；木：`A(L8)` + 常量标量 | 石省 `G`；木省 `R/G/B`；遮雨直接折入 `A`（**0 新通道**） | `53,943 B`（同步版 `52,780 B`） | **`0 B`**（同步版 **`-1,163 B`**） |
| **`Cam_M4_Shelter`** | 石岸 `stone_quay`<br>(`62,836 px`, `6.18%`) | `m4_stone_quay_B_mask_rgba.png`<br>`ROI [0, 610, 947, 146]` | `R`(W3 共享石缝/低洼) + `G`(排水) + `B`(含 3D 棚顶斜影) + `A`(可靠可写面，2px 边裁除) | 保留 `G`（省 `G` 差 `0.201/255, p95=1.0`）；**无遮雨通道**（画内 `0 px`） | **`42,112 B`** | **`+42,112 B`** |
| **`Cam_M4_Shelter`** | 木栈桥 `wood_jetty`<br>(`48,473 px`, `4.77%`) | `m4_wood_jetty_B_noG_mask_rgba.png`<br>`ROI [0, 442, 684, 191]` | `R`(W3 共享板缝/湿区) + `B`(日照) + `A`(可靠可写面，2px 边裁除) | **省略 `G`**（固定 `255`；S3 实测差 `0.0515/255, p95=0.0`，省 `10,057 B`）；**无遮雨通道** | **`39,580 B`** | **`+39,580 B`** |
| **三镜合计** | 6 个地表 ROI | + `w3b_shared_world_state.json` + `presets_w3b.json` (`24,653 B`) | 统一 `dry_time_min ∈ [0, 90]` | 零专用遮雨通道 | **`280,780 B`** (`274.2 KiB`) | **M4 净增 `81,692 B` (`79.8 KiB`)** |

---

## 4. `Cam_M4_Shelter`（M4b Tier C）严格合成顺序（`step3_composite_m4b_and_tricam_verify.py`）

1. **Layer 0（静态底图 + W3b 线性湿润）**：在 `m4_plate.png` 的 Linear Rec.709 缓冲中，仅对 `stone_quay` 与 `wood_jetty` 的 `A > 0` 可靠像素按 `w3b_shared_world_state.json` 与全局 `dry_time_min` 计算湿润。`S0_off / S1_dry / S4_dried` 严格 `0 LSB` 回退原画。
2. **Layer 1（动态水面 `water_b`）**：严格按 `WATER_ROI = [150, 380, 760, 290]` 线性 `src_over` 合成（与 M4 可写湿面交集 `0 px`）。
3. **Layer 2（Cycles 甲板接触影 `deck_shadow_c`）**：按 `DYN_ROI = [400, 260, 320, 290]` 线性 `src_over` 叠在已湿润的木栈桥上方（人物/木箱阴影自然加深湿木板）。
4. **Layer 3（前景深度排序动层）**：按 `sort_key = Z + prio * 1e-4` 深度排序合成 `crate (0, cf=min(f,136))`、`worker (1)`、`ship_cached (2)`，以 `static_rg16_id.png`（`DEPTH_STEP_M=0.003 m, Z_TOL_M=0.008 m`，2 轮 8 邻域 AA 深度外扩）做静态遮挡。
5. **保护与回零硬门禁**：
   - `f111, f136, f161` 干画与上游 `m4b_tierC_f*.png` 对位最大差 `= 0 LSB`；
   - `S0 / S1 / S4` 四关键帧回零最大差 `= 0 LSB`；
   - 9 个静态不可写桶（屋面 `id=32`、立柱 `id=31`、木桩/边梁 `id=24/25/26`、前景遮挡、水域、桥石 `id=7`、天空 `id=0`、崖岸 `id=1`、`all_non_writable_static = 904,755 px`）与全部不透明动层（`alpha == 255`）变更 `= 0 px`；
   - 透明/半透明边缘（`deck_shadow_c` 与 `0 < alpha < 255` 人物/木箱 AA 边）按覆盖关系单独列账；
   - 未被动态遮挡的 `103,029 px` 静止湿地面跨 `f111/136/145/161` 漂移 `= 0 LSB`。
