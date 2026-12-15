# `weathering_w2b_v1` 通道表、宏微分离约定与图集/图层规范

> **设计目标**：「让人先看出雨水停在低处，再注意到细纹」——在 W2 单张线性 RGBA8 通道表之上，用**石/木完全共用**的局部尺度分离 + 8-连通性过滤 + 宏区门控细节，压低石心与木板面上的孤立黑斑与硬边，同时保持 `100%` 兼容 W2 线性混合管线与 M1b/E6 动态合片顺序。

---

## 1. 最少运行图通道定义（每表面单张 Linear Non-sRGB RGBA8）

| 通道 | 名称 | 线性值语义（`0..1`） | W2b `D` 档相对 W2 `C` 档的核心改进 |
|---|---|---|---|
| **R** | **宏微分离积水倾向**（`ponding_D`） | `0` = 干净日照石心/板心；`0.25–0.60` = 柔化潮湿过渡肩；`0.65–1.0` = 大块低洼与连通主缝/木板缝 | `ponding_D = clip(macro_contrib + detail_contrib, 0, 1)`：<br>• `macro_contrib`：先以 `sigma_pre` 滤除颜料颗粒，再经 **8-连通性 + 跨度过滤**（石岸 `≥56 px / 跨度≥18 px`、木板 `≥24 px / 跨度≥13 px`）仅保留连续石缝/板缝，与大块低洼柔和叠加；<br>• `detail_contrib`：经 `smoothstep(gate_lo, gate_hi, macro)` 严格门控，**干石心/干板心细节贡献为 `0`**，仅在湿润低洼与主缝内保留细纹咬合。 |
| **G** | **边缘排水距离场**（`edge_drainage_dist`） | `0` = 临水条石/木板外沿自由排水边；`1` = 慢排水内陆 | 保持「沿岸线不等于整岸都湿」，低频自然衰减，不向河水渗漏。 |
| **B** | **日照暴露度**（`sun_exposure`） | `1` = 直射暖日照（先干）；`0.14–0.24` = 原画斜向投影与桩影（后干） | 完整保留 M1b 新底图原有斜向阴影与明暗，与 M1b `static_shadow_mask.png` 兼容。 |
| **A** | **可写表面蒙版**（`writable_surface`） | `0` = 严禁写入（M1b 更新水域、桥石、补绘区、木桩、石柱、灯柱、棚、罐、绳、绿草）；`1` = 可写 | 经步骤 1 实测与 M1b 补绘域/改色/水/桥石/木桩相交严格 `= 0 px`，直接复用 W2 精确边界；所有 RGB 均向 `A = 0` 外扩 **8 px** 防止双线性/Mip 采样黑边。 |

---

## 2. M1b / E6 合成图层顺序与保护规则

严格沿用 `exp_harbor_m1b/scripts/step4_verify_e6_and_build_movies.py`（提交 `58be51168c2d30f4ef295117f5536641922d4895`）的 Linear Rec.709 合成顺序：

1. **Layer 0（静态底图 + W2b 表面湿润）**：在 `work_bridge_plate.png` 上以 Linear Rec.709 应用 W2b `D` 档湿润（绝不模糊底图笔触；`S0_off` / `S1_dry` / `S4_dried` 严格零差值回退干画）。
2. **Layer 1（E6 甲板动态影）**：`deck_A_T3_alpha_e6/f{f:03d}.png` 严格限定在 `receiver_deck & ~m1b_static_shadow_mask` 内，向 `shadowFloorLin=(0.022, 0.017, 0.012)` 线性混合。
3. **Layer 2（E6 水面动态层）**：`water_V2_rgba/f{f:03d}.png` 严格限定在 M1b 更新后的 `static/water.png` 内（与 W2b 可写区相交为 `0 px`）。
4. **Layer 3（前景深度排序动层）**：按 `(z_m, prio)` 前到后合成 `ship (2)`、`worker (1)`、`crate (0)`，并以 M1b `static_rg16_id.png`（`depthScaleM=0.003 m`, `depthEpsM=0.008 m`）自动裁切被近桩/桥石遮挡的像素。
5. **保护与半透明边约定**：水域、桥石、静态保护区与不透明动层（`actor_alpha == 1`）干湿差值必须为 **`0 px`**；动层抗锯齿半透明边缘（`0 < actor_alpha < 1` 叠在湿木板之上）单独列账汇报，不与不透明保护混淆。
