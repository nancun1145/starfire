# `weathering_w3_v1` 通道规范、坐标/色彩约定与 M3 双机位合成顺序

## 1. 坐标与色彩空间约定

- **3D 坐标系**：Blender Z-up 右手系，单位为米（`m`），与 `camera_e0_work.json`、`camera_m1_lookback.json`、`scene_m1_shared_proxy.blend` 严格一致。
  - 石岸平面标高：`Z = 1.465 m`
  - 木栈桥平面标高：`Z = 1.500 m`
  - 像素坐标系：左上角原点 `(0, 0)`，`1344×756`，OpenCV 针孔投影 `P = K [R|t]`。
- **色彩空间**：
  - 原画稿（`work_bridge_plate.png`, `m1_plate.png`）与最终输出帧：**sRGB 8-bit**。
  - 所有湿润运行图（`*_mask_rgba.png`, `*_writable_l8.png`）：**Linear Non-sRGB**（禁用 sRGB 解码，RGB 已向 `A=0` 外扩 `8 px` 防止双线性/Mip 黑边）。
  - 所有湿润变暗、饱和度提升、天光偏冷与 M3 动层叠加：**严格在 Linear Rec.709 中计算**，最终一次性转回 sRGB 8-bit。

---

## 2. 双机位通道表（含可省略通道）

### 2.1 `Cam_E0_Work`（作业近景：沿用 W2b `D+D`，W3 零新增）
- `stone_quay_D_mask_rgba.png` (`ROI [760, 404, 584, 352]`, `103,849 B`)：完整 `R(ponding_D) / G(edge_drain) / B(sun_exp) / A(writable)`。
- `wood_jetty_D_mask_rgba.png` (`ROI [596, 350, 472, 128]`, `41,296 B`)：完整 `R / G / B / A`。

### 2.2 `Cam_M1_Lookback`（回望远景：W3 新增精简推荐）

| 表面 | 推荐文件与 ROI | 保留通道 | 省略通道 | 字节数 |
|---|---|---|---|---:|
| **石岸** `stone_quay`<br>(`69,253 px`, `6.82%`) | `m1_stone_quay_C_noG_mask_rgba.png`<br>`ROI [857, 547, 487, 209]` | **R**（3D 世界投影大低洼与主缝）<br>**B**（3D 斜影/棚影/桩影日照暴露度）<br>**A**（可靠可写区，严格剔除岩块/橄榄树/挂牌及 2px 边） | **省略 G**（固定 `255`；岸缘排水在生成 R 时已通过 `(0.44+0.56*edge_drain)` 乘入，单独存 G 多余，S3 实测差 `0.004/255`，省 `4,601 B`） | **`53,409 B`** |
| **木栈桥** `wood_jetty`<br>(`5,971 px`, `0.59%`) | `m1_wood_jetty_B_writable_l8.png`<br>`ROI [744, 578, 263, 61]` | **A（L8 单通道可写掩码）**<br>（也可直接复用 M1 已有 `receiver_deck.png` 腐蚀 1px，占 `0 B`） | **省略全部 R/G/B**（用共用时钟驱动常量标量 `R=103/255, G=210/255, B=210/255`，省 `13,885 B / -96.3%`） | **`534 B`**（或 `0 B`） |

---

## 3. M3 双机位严格合成顺序（`step3_composite_m3_and_verify.py`）

1. **Layer 0（静态底图 + W3 湿润）**：在各自原画底图上按 Linear Rec.709 施加湿润（两镜读取同一个 `dry_time_min`；`S0_off / S1_dry / S4_dried` 严格 `0 LSB` 回退原画）。严禁互烘天空/人物/船影。
2. **Layer 1（动态甲板影）**：
   - `Cam_E0_Work`：`deck_mode = "e6_floor"`，向 `SHADOW_FLOOR_WORK = [0.022, 0.017, 0.012]` 线性混合（`receiver_deck & ~static_shadow_mask`）。
   - `Cam_M1_Lookback`：`deck_mode = "m1_tint"`，沿用本机位影色 `DECK_TINT_M1 = [0.30, 0.36, 0.42]`（`sub * (1 - a) + (sub * tint) * a`）。
3. **Layer 2（动态水面 V2）**：严格裁在各自 `static/water.png` 内（与湿润可写区相交 `= 0 px`）。
4. **Layer 3（前景深度排序动层）**：按 `sort_key = Z + prio * 1e-4` 前到后合成 `ship (2)`、`worker (1)`、`crate (0)`，以 `static_rg16_id.png`（`DEPTH_STEP_M = 0.003 m`, `ZTOL_M = 0.008 m`, `aa_passes = 2`, Work `neighbor8=True` / Lookback `neighbor8=False`）做静态遮挡。
5. **6 桶保护门禁**：桥石 = `0 px`、水域 = `0 px`、非目标地表与远岸棚架（`id=1`）= `0 px`、全不透明动层 = `0 px`、半透明边与甲板影叠湿面单独列账、静止地面跨帧漂移 = `0 LSB`。
