# 《星火》实验 E3：河港实景遮挡修复与单太阳单接收面差分受光

本目录为实验 E3（`exp_harbor_e3/`）的独立可查看、可复跑交付目录，不修改 `exp_harbor_e1/`、`exp_harbor_e2/`、`plate_v1/` 或 `main`。

## 快速查看顺序（先看正常画面与原速，再看局部与数值）

1. **无标记 10 秒实景基准片（1344×756）**：`movies/e3_baseline_occluded_shadow_unmarked.mp4`
2. **无标记盲比 X / Y（先看视频再打开映射键）**：
   - `movies/e3_blind_X_720p_unmarked.mp4` vs `movies/e3_blind_Y_720p_unmarked.mp4`
   - `movies/e3_blind_X_1080p_unmarked.mp4` vs `movies/e3_blind_Y_1080p_unmarked.mp4`
   - 盲比解密映射（另存）：`qa/blind_xy_mapping.json`
3. **无标记明牌对照（720p & 1080p）**：`movies/e3_{N,A_T3,B_diff}_{720p,1080p}_unmarked.mp4`
4. **交互式离线审片页**（在 `exp_harbor_e3/` 启动静态服务 `python3 -m http.server 8080` 后打开 `/replay/index.html`）：
   - 支持 `N / A(T3) / B_add / B_rel / 基准全影 / 盲比 X / 盲比 Y` 瞬切与同帧拖动卷帘对比
   - 支持真船 `F1` vs `F1+F3` 切换、独立关闭底图/阴影/船/工人/箱子（精确恢复后方物体）、复现旧 E2 固定层序穿帮、5 项诊断故障注入、`F` 键纯净视图及全只读状态门控
5. **7 张审片画板**：`qa/boards/e3_board1_*.png` ~ `e3_board7_*.png`
6. **代表性无损 32-bit float EXR（`R0`、`R1`、`M`）**：`layers/differential_exr/` 及 `exchange/harbor_final_v1/differential_exr/`
7. **正式中文报告与交接**：`REPORT.md`、`COST.md`、`HANDOFF.md`、`foreground_lock.json`、`exchange/harbor_final_v1/freeze.json`

## 推送状态
已按用户明确授权以非强推方式推送至独立分支 `exp/harbor-e3`（基于父提交 `527d246b96fbe31cb5b63cf31165407db6607922`，仅新增 `exp_harbor_e3/`），并同步保留本地可下载压缩包 `exp_harbor_e3_v1.zip`。
