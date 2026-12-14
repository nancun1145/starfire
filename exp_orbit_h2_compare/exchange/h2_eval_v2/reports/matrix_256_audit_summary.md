# 256 组合（八态 × 八时点 × 双分辨率 × 双候选）自动查缺、查重与失败审计简表

- **总判定**：`PASS`（实跑耗时 `347.43 s`，控制台/页面报错 `0`）
- **组合覆盖**：应测 `256` / 实录 `256` / 唯一键 `256` / **缺项 `0`** / **重复项 `0`** / **失败项 `0`**
- **同状态回环 (`t=10.0 s` vs `t=0.0 s`)**：`32 / 32` 全部 `max_rgb_diff = 0`
- **换光交叉验证 (`sun_default` ↔ `sun_relight_stress`, Cam A/B × 有无货舱 × t=3.5/8.0s)**：`32 / 32` 双向翻转通过
- **货舱装卸验证 (`cargo_pod_01` ±8 draws / ±656 tris)**：`32 / 32` 通过
- **基准复原 (`resetBaseline` → `S0 t=0`)**：`4 / 4` `max_rgb_diff = 0`
- **与 `h2_eval_v1` 未受影响帧像素追溯复验**：`8 / 8` 全部 `max_rgb_diff = 0`（证明修复零副作用）
- **卸载零泄漏 (`dispose`)**：`344 -> 0` 句柄 (`zeroLeak=True`)

## 按 `(候选 × 分辨率 × 状态)` 32 组轨迹汇总表（每组 8 时点：`0, 2, 3.5, 4, 6, 7.8, 8, 10 s`）

| 候选 | 分辨率 | 状态 | 覆盖时点数 | 缺/重/败 | `t=10→0` 最大差 | `t=7.8/8.0` 淡出模式 | 证据来源构成 | 判定 |
|---|---|---|---:|---:|---:|---|---|---|
| `P` | `720p` | `S0_A_def_noPod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:6 / 修复复验:2 / 新增:0` | **PASS** |
| `P` | `720p` | `S1_A_def_Pod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `P` | `720p` | `S2_A_rel_noPod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `P` | `720p` | `S3_A_rel_Pod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `P` | `720p` | `S4_B_def_noPod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `P` | `720p` | `S5_B_def_Pod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `P` | `720p` | `S6_B_rel_noPod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `P` | `720p` | `S7_B_rel_Pod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `P` | `1080p` | `S0_A_def_noPod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:6 / 修复复验:2 / 新增:0` | **PASS** |
| `P` | `1080p` | `S1_A_def_Pod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `P` | `1080p` | `S2_A_rel_noPod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `P` | `1080p` | `S3_A_rel_Pod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `P` | `1080p` | `S4_B_def_noPod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `P` | `1080p` | `S5_B_def_Pod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `P` | `1080p` | `S6_B_rel_noPod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `P` | `1080p` | `S7_B_rel_Pod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `R_manual` | `720p` | `S0_A_def_noPod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:6 / 修复复验:2 / 新增:0` | **PASS** |
| `R_manual` | `720p` | `S1_A_def_Pod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `R_manual` | `720p` | `S2_A_rel_noPod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `R_manual` | `720p` | `S3_A_rel_Pod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `R_manual` | `720p` | `S4_B_def_noPod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `R_manual` | `720p` | `S5_B_def_Pod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `R_manual` | `720p` | `S6_B_rel_noPod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `R_manual` | `720p` | `S7_B_rel_Pod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:1 / 修复复验:2 / 新增:5` | **PASS** |
| `R_manual` | `1080p` | `S0_A_def_noPod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:0 / 修复复验:2 / 新增:6` | **PASS** |
| `R_manual` | `1080p` | `S1_A_def_Pod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:0 / 修复复验:2 / 新增:6` | **PASS** |
| `R_manual` | `1080p` | `S2_A_rel_noPod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:0 / 修复复验:2 / 新增:6` | **PASS** |
| `R_manual` | `1080p` | `S3_A_rel_Pod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:0 / 修复复验:2 / 新增:6` | **PASS** |
| `R_manual` | `1080p` | `S4_B_def_noPod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:0 / 修复复验:2 / 新增:6` | **PASS** |
| `R_manual` | `1080p` | `S5_B_def_Pod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:0 / 修复复验:2 / 新增:6` | **PASS** |
| `R_manual` | `1080p` | `S6_B_rel_noPod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:0 / 修复复验:2 / 新增:6` | **PASS** |
| `R_manual` | `1080p` | `S7_B_rel_Pod` | `8/8` | `0/0/0` | `0` | `fixed_depth_stencil` (+4d) | `v1追溯:0 / 修复复验:2 / 新增:6` | **PASS** |

## 未覆盖项声明

- 本次 256 组合覆盖率 **`100%`（256 / 256），未覆盖项 = `0`**。
