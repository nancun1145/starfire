# `exp_harbor_m8` — M8 陆海双生态全层级实机展示引擎合龙

本目录在 `exp/harbor-m7`（`c3643fa4b07f6809d8a83a65642b90c05df1607b`）基础上完成陆海双生态全层级展示合龙（零拷贝挂载全部 13 条跨分支只读上游素材，不修改任何既有 `exp_*` 目录）：

1. **陆地 L2 铸坊 `02-T2` 实时生长与青铜→铁器时代切换**：新增 `Cam_L2_FoundryEra`，零拷贝挂载 `12,312 B` `foundry_growth_order_l8.png` 与只读 `t2_era_resolver.js`，支持 `S0 → S1 → S2_bronze → S2_iron` 及反向拆除；外部受保护像素 `0 LSB`、`p < 0.95` 炉膛火焰 `0 px`、`era="iron"+S0` 严格锁 `S0`（`0 LSB`）、离开 L2 缓冲归零 `0 B`；软端 C2D D+ 冷/热 `36.43 / 45.50 fps`。
2. **深海 `03-G2` 全套升级（L2 海盆 ↔ L3 洋流商港 + `U0/U1` 跨机位同步 + `G1/G2` 双游动体同屏）**：支持 L2/L3 自由切镜与 `Ocean_Cut`（`f023→f024`），全局 `U0/U1` 跨机位零跳回，双游动体同屏深度遮挡（`ID=52/57`）与 `max()` 阴影并集；**480/480 帧实时扫描 `warm = 0.0000% (0 px)`、`magenta = 0`**；`?eco=ocean` 冷启陆地 `0 req / 0 B`；陆↔海 3 轮往返切屏双后端离场残余均 **`0 B`**；E2 状态闸门全生态 12/12 拦截生效。
3. **M7 零退化、6-Pass `<= 16` 采样器硬红线与真机 RTX 3050 `?bench=1` 就绪**：L3 102 帧零重拉（`M3 dup=0, E7 dup=0, 24,863,462 B, rPx=0`）；L4 E8-L4 全部 6+1 组 W5 预设与动态 `f038` 实现 **C2D === Python === GL2 严格 `0 LSB`**；WebGL2 6-Pass 采样器 **`3 / 6 / 14 / 7 / 9 / 11`（峰值 `14 <= 16`）**；支持 `?bench=1` 一键全 5 场景真机基准导出（schema：`starfire.m8.device_self_benchmark.v1`；RTX 3050 硬件 GPU 实机成绩标为未测待补）。

## 快速导航

- **A. 独立离线审片（无需恢复外部上游即可直看）**：
  - 实验报告：[REPORT.md](REPORT.md) · 交接与恢复指南：[HANDOFF.md](HANDOFF.md)
  - 审片展板 1（陆地 L2/L3/L4 合龙）：[m8_board1_land_l2_t2_l3_l4_unified.png](../qa_boards/m8_board1_land_l2_t2_l3_l4_unified.png)
  - 审片展板 2（深海 G2 L2/L3 与 480f 纯水栖）：[m8_board2_ocean_g2_l2_l3_dual_swimmer.png](../qa_boards/m8_board2_ocean_g2_l2_l3_dual_swimmer.png)
  - 审片展板 3（5 场景基准、6-Pass 采样器与 0 B 回收）：[m8_board3_perf_samplers_and_zero_leak.png](../qa_boards/m8_board3_perf_samplers_and_zero_leak.png)
  - 结构化实测与冻结清单：[m8_parity_and_gates.json](../meta/m8_parity_and_gates.json) · [m8_all_tiers_benchmarks.json](../meta/m8_all_tiers_benchmarks.json) · [freeze.json](../freeze.json)
- **B. 实时交互播放器（先在仓库根执行 `bash exp_harbor_m8/scripts/restore_m8_readonly_inputs.sh` 与 `python3 -m http.server 8000`）**：
  - [replay/index.html](../replay/index.html) · [replay/m8_config.js](../replay/m8_config.js) · [replay/m8_engine.js](../replay/m8_engine.js)
- **可复现恢复与校验脚本**：
  - [restore_m8_readonly_inputs.sh](../scripts/restore_m8_readonly_inputs.sh) · [step1_verify_m8_parity_and_gates.py](../scripts/step1_verify_m8_parity_and_gates.py) · [step2_benchmark_m8_all_tiers.py](../scripts/step2_benchmark_m8_all_tiers.py) · [step3_freeze_m8_handoff.py](../scripts/step3_freeze_m8_handoff.py)
