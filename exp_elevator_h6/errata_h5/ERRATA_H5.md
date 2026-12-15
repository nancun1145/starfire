# H5 检测记录勘误与复核说明（`errata_h5`，严格基于既有未改 H5 静帧）

> **边界声明**：本勘误严格在不修改 `exp_elevator_h5/`（`f2287c4c03595564b7e9e4a31e2e83c40dddcf3d`）任何文件、不重渲旧短片的前提下完成；所有旧值均在 [`errata_h5_audit.json`](./errata_h5_audit.json) 中原样保留，并与多点可见弧检测、双精度解析球面投影及反向弧反例交叉对照。

## 1. 勘误一：`shot1_end_approach.y_left_px = null` 与全镜头汇总布尔不一致

- **旧记录原貌（原样保留）**：
  - `exp_elevator_h5/deliverables/reports/h5_continuity_audit.json` 中 `overall_3shot_gate_pass = true`，但 `all_horizons_convex_downward_no_flip = false`，且 `shot1_end_approach` 记录 `y_left_px = null`、`y_center_apex_px = 505.0`、`y_right_px = 675.0`、`convex_downward_no_flip = false`。
  - 根因之一是旧代码 `overall_3shot_gate_pass` 的布尔式只校验了 `shot2_end_841m` 与 `shot3_h4b_t1p0`，漏绑 `all_horizons_convex_downward_no_flip`。
- **对未改原图 `exp_elevator_h5/deliverables/frames/shot1_global_end_approach_720p.png` 的三种假设逐一核查**：
  1. **暗侧漏检（已证实 — 100% 根因）**：原函数在 `x = 30%`（`px = 384`）采用固定阈值 `B > 55 & lum > 38 & blue_dom > 12`。由于主光位于右前上方（`[+0.7801, +0.3401, +0.5251]`），左侧 `x = 30%` 落入母星晨昏暗侧，整列最大像素仅为 `B = 50.4, lum = 36.5, blue_dom = 39.8`，刚好低于 `55 / 38` 门槛导致漏检。
  2. **画幅截断 / 球盘外（`x = 30%` 处已排除；仅在 `x ≤ 28%` 与 `x ≥ 72%` 处成立）**：双精度解析球面投影证明，`x = 30%` 处实体球缘位于画幅内的 **`y = 677.37 px < 720 px`**（与右侧 `x = 70%` 处的 `677.37 px` 严格对称）。真正位于球盘之外的 `x = 25%` 与 `x = 75%` 严格标记为 `UNKNOWN_OFF_DISK`，**绝不填 `0`**。
  3. **真实弧线反向（已排除）**：沿可见弧段对 7 个有效翼列 + 2 个中央参考列（左翼 `x = 34%, 38%, 42%`；右翼 `x = 58%, 62%, 66%, 70%`）交叉测量（修订版采样器同时要求 ≥ 8 行连续高蓝光带以滤除背景孤立星点，如 H4b `f = 30` 上 `x = 65%, y = 491` 的 1 px 亮星），左翼实测 `596 / 548 / 518 px`（相对中央 `505.0 px` 严格下沉 `+91 / +43 / +13 px`），右翼实测 `518 / 546 / 593 / 675 px`（严格下沉 `+13 / +41 / +88 / +170 px`），与双精度解析球面投影偏差仅 **`-2.37 ~ +2.39 px`**，弧线完全下凸、零翻面。
- **反向弧反例校验**：[`ce_h5_reversed_arc_720p.png`](./ce_h5_reversed_arc_720p.png) 构造了真实上凹翻面弧线（两翼相对中央上翘 `-5.5 ~ -74.5 px`），修订版多点检测器直接捕获判 **`FAIL_REVERSED_ARC_CONCAVE_UPWARD`**。
- **全局与逐镜头状态显式对齐**：修订后四镜（`shot1_end_approach`、`shot2_mid_1800m`、`shot2_end_841m`、`shot3_h4b_t1p0`）逐镜严格通过（无效样本报 `UNKNOWN`，不填零、不放宽门禁），`revised_all_horizons_convex_downward_pass = true` 与 `revised_overall_3shot_gate_pass = true` 严格一一对应。可视化证据见 [`board_errata_h5_arc_and_apex.png`](./board_errata_h5_arc_and_apex.png)。

## 2. 勘误二：地平线顶点 `544.0 / 541.0 / 542.5` 差异与 `440.5 m` 旧草案残留

- **精确核对（区分“帧号 / 量法 / 带符号差 / 绝对差”）**：
  - **核对帧号**：
    - 镜 2 终点：`exp_elevator_h5/deliverables/frames/shot2_mid_end_841m_720p.png` 与视频切镜前帧 `cut_boundaries/cut2_before_s2_f155.png`（成片第 `155` 帧，`t = 5.17 s`，实际相机 `eye = [351.0, 455.0, 764.0]`，`pitch = -17.31°`）；
    - 镜 3 H4b 起点：`exp_elevator_h5/deliverables/frames/shot3_h4b_reused_t1p0_720p.png` 与视频切镜后帧 `cut_boundaries/cut2_after_s3_h4b_f156.png`（H4b 原片第 `30` 帧，`t_h4b = 1.00 s`，`eye = [351.0, 214.0, 764.0]`，`pitch = -1.43°`）。
  - **量法 A（H5 原固定阈值可见大气晕外缘，`x = 45%` 与 `55%` 两列 5 px 均值合成）**：
    - 镜 2 终点（`eye_y = 455.0 m`）：`y45 = 541.0 px, y55 = 541.0 px` → 合成中央值 **`541.0 px`**；
    - 镜 3 H4b（`f = 30`）：`y45 = 544.0 px, y55 = 541.0 px` → 合成中央值 **`542.5 px`**（右侧因向阳大气晕更亮比左侧高 3 px）；
    - **带符号差（镜 2 − H4b）= `-1.5 px`**，**绝对差 = `1.5 px`**。
    - **旧报告文字勘误**：旧 `exp_elevator_h5/REPORT.md` 误写为 `544.0 vs 542.5`（将 H4b 左列 `544.0` 误套成镜 2 均值、导致差值符号反写），应以 JSON 实测 **`541.0 vs 542.5`（带符号 `-1.5 px`）**为准。
  - **量法 B（`x = 50%` 正中纯解析实体球缘，不含球缘外侧大气光晕）**：
    - H4b 局部构图球（`R = 3,600 m @ [0, -3720, -240]`）：实体球缘 **`553.15 px`**（外侧大气晕向上延展约 `10.65 px` 至 `542.5 px`）；
    - 镜 2 实际 `v2` 终点（`eye_y = 455.0 m`, `-17.31°`）：实体球缘 **`538.95 px`**（带符号差 **`-14.20 px`**）；
    - 镜 2 旧 `v1` 草案（`eye_y = 440.5 m`, `-16.40°`）：实体球缘 **`554.61 px`**（带符号差 **`+1.46 px`**）。
  - **`440.5 m` 来源确认**：`h5_orbit_spec.json` 建议段落（`geo_placement_mismatch_advice`）中残留的 `440.5 m` 确系 `v1`（按实体球缘对齐时的旧草案）未同步清理的文字，而 `shots_and_timeline` 与全部 `v2` 实际渲染静帧/视频均使用的是 **`eye = [351.0, 455.0, 764.0]`**。

## 3. 给 04 实时切镜线的短说明

- 若 04 在实时 WebGL2 切镜中优先对齐**肉眼可见的蓝白大气地平亮缘**（与 H4b `t = 1.00 s` 像素视觉无跳动），请沿用 H5 `v2` 实际相机 **`eye = [351.0, 455.0, 764.0]`（`-17.31°` 俯角）**，其亮缘带符号差为 **`-1.5 px`**（`541.0` 对 `542.5`）；
- 若 04 需要对齐**纯几何实体球面遮挡边界**（不含外晕），请采用 **`eye_y = 440.5 m`（`-16.40°` 俯角）**，此时 `x = 50%` 实体球缘带符号差为 **`+1.46 px`**（`554.61` 对 `553.15`）；两档差异源自外晕厚度而非球体翻面，按实际切镜需求二选一即可。
