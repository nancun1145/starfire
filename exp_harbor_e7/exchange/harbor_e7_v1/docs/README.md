# `exp_harbor_e7` · 复用骨骼做第二职业（河港围裙木匠）与省工比验证

> **核心结论**：严格零改动复用 E5/E6 的 26 骨 `E2_WorkerRig` 与 17 块 `E5_Base_*` 人体（`1.7400 m`、`0.000000 m` 漂移），仅替换 `6` 件 `E7_Role2_*` 模块（新增网格 `-75.0%`、新增顶点 `-55.8%`），在 `Cam_E0_Work` 与 `Cam_M1_Lookback` 双机位免标注一眼辨识且双人同框（`f111/f136/f161`）零穿模；脚滑步 `0.062/0.914/1.120 px` PASS、手槌间隙 `0.000 mm`、膝腿穿模 `0` 帧、均亮 `95.15`（抖动 `0.347/255`）、关层 `0 LSB`；双机位 60 帧运行增量仅 `1.23 MiB`（`Work 0.77 MiB + Lookback 0.46 MiB`）。

## 审片入口（离线零依赖）

1. **交互式离线审片台**（在包含 `exp_harbor_e7/` 的目录运行）：
   ```bash
   python3 exp_harbor_e7/scripts/serve_replay.py --port 8797
   # 本地浏览器访问: http://127.0.0.1:8797/exp_harbor_e7/replay/
   ```
   支持双机位逐帧切换、关层 `0 LSB` 核验、双人同框（`f111/136/161`）、两类错误反例开关、`C01`/`missing-id` 闸门清屏与 `F` 键纯画面无字模式。
2. **双机位无字 720p 原速短片（`1280×720` · `24 fps` · `60f` · `2.50 s`）**：
   - `movies/e7_role2_work_f000_059_720p_unmarked.mp4`
   - `movies/e7_role2_lookback_f000_059_720p_unmarked.mp4`
3. **5 张离线 QA 对照板**：`qa/boards/e7_board1..e7_board5*.png`
4. **完整报告与交接清单**：`REPORT.md`、`HANDOFF.md`、`exchange/harbor_e7_v1/freeze.json`
