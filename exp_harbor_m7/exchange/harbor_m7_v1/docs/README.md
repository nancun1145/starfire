# `exp_harbor_m7` — M7 双生态统一实时引擎与 E8-L4 近景升级热接

本目录在 M6b（`8bcb1cfe327f5b0cd400960ee34ef55ab4ce56e3`）基础上完成三项收口验证（零拷贝挂载所有上游素材，不修改旧实验目录）：

1. **清零 M3 分块偶发重拉**：`MAX_PACK_BUFFERS: 3 → 4` + 未解码静包保护，陆地 `L3`（102 帧）重复拉包 `1 → 0`，总流量回落至 `24,863,462 B (23.712 MiB)`（省 `1.970 MiB`），冷/热吞吐 `24.11 / 24.04 fps`、`0 readPixels`、`0 LSB`。
2. **热接 `E8-L4` 近景 LOD 与单张 `RGBA8` W5 青铜 `B` 通道**：`Cam_L4_Warehouse` 内支持 `A 档 ↔ B 档` 与 `3.33%` 铸铜 + `B ON/OFF` + `maintenance 0..0.75` 擦亮实时控制；原生 `1344×756` 全部 6 组预设 `0 LSB`，非金属 `0 LSB`，`max(G-R) = 15/255 <= 24/255`，WebGL2 Pass 3 仅 `7/16` 采样器，离仓回收 `0 B`。
3. **零拷贝挂载深海 `G1` 商港 L3 实现陆海双生态热切**：顶栏一键切换陆海双生态，严格互隔 `0 B`、双向热切非当前生态归零 `0 B` 且保留陆地时钟与事件计数；C2D/GL2 双后端全 60 帧实拍纯水栖扫描 `warm = 0.0000% (0 px)`、`magenta = 0`，`f008 ID=52 = 2,157 px`，`f038` 单次停靠，C2D 冷/热 `31.12 / 33.95 fps`，WebGL2 Pass 4（`5/16` 采样器）冷/热 `24.44 / 26.73 fps`。

## 快速导航

- **独立离线审片**：
  - 实验报告：[REPORT.md](REPORT.md) · 交接与恢复指南：[HANDOFF.md](HANDOFF.md)
  - 审片板 1（陆海双生态与 E8-L4 切换）：[m7_board1_dual_eco_and_e8_l4_audit.png](../qa_boards/m7_board1_dual_eco_and_e8_l4_audit.png)
  - 审片板 2（零重拉与双生态性能/回收）：[m7_board2_zero_refetch_and_dual_eco_perf.png](../qa_boards/m7_board2_zero_refetch_and_dual_eco_perf.png)
  - 交接包与冻结清单：[freeze.json](../freeze.json)
- **实时交互播放器**（需先按 [HANDOFF.md](HANDOFF.md) 恢复 10 条 `git archive` 上游只读依赖）：
  - [replay/index.html](../replay/index.html) · [replay/m7_config.js](../replay/m7_config.js) · [replay/m7_engine.js](../replay/m7_engine.js)
- **可复现校验脚本**：
  - [step1_verify_m7_parity_and_gates.py](../scripts/step1_verify_m7_parity_and_gates.py) · [step2_benchmark_m7_dual_eco.py](../scripts/step2_benchmark_m7_dual_eco.py) · [step3_freeze_m7_handoff.py](../scripts/step3_freeze_m7_handoff.py)
