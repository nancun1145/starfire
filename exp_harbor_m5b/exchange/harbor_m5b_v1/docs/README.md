# exp_harbor_m5b — 统一河港三镜回放与 WebGL2 合成评估（M5b）

本目录是星火 01 实验 **M5b** 的独立交付目录（分支 `exp/harbor-m5b`，派生自 M3c `8a90dd9a31e2a86afe92fddc03d56600101b5556`），只新增 `exp_harbor_m5b/`，未修改任何历史实验目录。

## 快速导览

- **主实验报告**：[`REPORT.md`](REPORT.md)（先给正常画幅结论、统一成本账本、`Canvas2D D+ vs WebGL2 GL2` 3 轮冷/热实测全表与未测项）
- **交接与依赖恢复**：[`HANDOFF.md`](HANDOFF.md)（区分离线独立审片与 `git archive` 恢复上游后的动态运行入口）
- **交互审片与真机一键基准入口**：[`replay/index.html`](../replay/index.html)（核心引擎 [`replay/m5b_engine.js`](../replay/m5b_engine.js) + 锁定配置 [`replay/m5b_config.js`](../replay/m5b_config.js)）
- **离线审片对照板**：
  - 画质一致性与异后端 16× 偏差板：[`qa/boards/m5b_board1_parity_and_gl2_diff.png`](../qa_boards/m5b_board1_parity_and_gl2_diff.png)
  - 同标尺甘特时序与 `D+ vs GL2` 基准矩阵板：[`qa/boards/m5b_board2_dplus_vs_gl2_benchmark.png`](../qa_boards/m5b_board2_dplus_vs_gl2_benchmark.png)
- **结构化实测记录**：[`qa/m5b_parity_and_gates.json`](../meta/m5b_parity_and_gates.json) · [`qa/m5b_benchmark_results.json`](../meta/m5b_benchmark_results.json)
- **冻结交接包**：[`exchange/harbor_m5b_v1/freeze.json`](../freeze.json)（清单自排除）

## 核心一句话结论（1344×756 @ 24 fps，f060–161）

1. **统一引擎默认路线 `B_tail_work` + `Canvas2D Mode D+` 全面达标**：同后端晴天（M3c 16 帧 / M4b 3 帧）与 `S4_dried` 严格 **`0 LSB`**，不可写越界 **`0 px`**，棚下按需加载（默认 `0 B`，切入 `Cut B2` 后 `4.46 MiB`，离开归零 `0 B`），晴天吞吐 **`23.75 fps`（`p95 = 67.7 ms`）**、`S3 28 min` 雨后 **`23.22 fps`（`p95 = 64.5 ms`，仅增 `+194.42 KiB` 掩码）**。
2. **软件后端 `WebGL2 GL2` 实测负收益，实行硬件/软件自动分流**：本机 2 vCPU SwiftShader 即使加脏矩形 `gl.SCISSOR_TEST`，真实完成栅栏仍达 `275.5 ms`（`3.87–3.94 fps`）；但 `GL2` 消除了主线程 `readPixels` 并将 `S3` 同时总内存压低 `-31.7 MiB`（异后端偏差 `max = 1 LSB / >1px = 0`）。默认策略：**软端自动落 `Canvas2D D+`，真机硬件 GPU 自动启用 `WebGL2 GL2`**，并在审片页提供一键真机基准 JSON 导出按钮。
