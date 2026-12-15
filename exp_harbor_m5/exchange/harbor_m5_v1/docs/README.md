# `exp_harbor_m5` · 晴天三镜运输剪辑与棚下机位定位实验

> **一句话结论**：**主流程默认保留两镜，升级采用 `B_tail_work`（`f060–095` 回望交代桥港停船 → `f096–161` 作业近景连贯看清离手、落舱与空手返程）**；**棚下镜头（`Cam_M4_Shelter`）不进当前主流程默认自动剪辑，保留为玩家自由观景与 `f111–161` 同帧手选机位**（无作业时用 B 档慢波观景）。

## 审片入口（离线零依赖）

1. **交互式逐帧切源与一键消融审片台**（在包含 `exp_harbor_m5/` 的目录启动）：
   ```bash
   python3 exp_harbor_m5/scripts/serve_replay.py --port 8799
   # 浏览器访问: http://127.0.0.1:8799/exp_harbor_m5/replay/
   ```
   支持快捷键：`F` 纯画面无字模式、`Space` 播放/暂停、`←/→` 单帧步进。
2. **同长无字 720p 原速短片（`1280×720` · `24 fps` · `102 帧` · `4.25 s`）**：
   - 主对照 A（旧 M3 两镜基线）：`movies/m5_cutA_2cam_f060_161_720p_unmarked.mp4`
   - 主对照 B2（三镜最佳修订 `f096`/`f144`）：`movies/m5_cutB2_3cam_f060_161_720p_unmarked.mp4`
   - 一键消融实片（推荐主流程两镜 `B_tail_work`）：`movies/m5_cutB_tail_work_ablation_f060_161_720p_unmarked.mp4`
3. **离线静态对照板**：`qa/boards/m5_board1..m5_board4*.png`
4. **详细报告与交接指南**：`REPORT.md`、`HANDOFF.md`、`exchange/harbor_m5_v1/freeze.json`

## 目录结构

- `replay/`：独立离线交互审片台（`index.html`、锁定 M3b `state_gate_e2.js`、`e2_samples.json`）
- `movies/`：3 条同长无字 720p 24fps 原速短片（A / B2 / 消融 `B_tail_work`）
- `data/`：可编辑剪辑切换表 `m5_cut_schedule.json`、逐帧世界来源表 `m5_world_frame_table.json` 及 0-LSB/视频/浏览器/成本实测 JSON
- `layers/review_frames_720p/`：由 0-LSB 核验无损帧导出的 720p 交互审片帧（`work` 102f、`lookback` 102f、`shelter` 51f、`faults` 1f）
- `qa/boards/`：4 张静态对照与浏览器验收板
- `scripts/`：无损重建、调度/制板、PyAV 编解码、Playwright 自动化 QA、HTTP Range 服务与交接冻结脚本
- `exchange/harbor_m5_v1/`：冻结交接包与 `freeze.json`（清单排除自身）
