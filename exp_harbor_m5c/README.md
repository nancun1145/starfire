# Starfire M5c · 活体河港全要素统一与双人双风化实测（`exp_harbor_m5c`）

本目录承接 `M5b` 统一三镜河港引擎（`77c1b0eca674c5a0a2489f805d60e38bd49abcd4`），在固定 `1344×756 @ 24 fps`、`B_tail_work`（`f060–161` / `102` 帧 / `4.25 s`）主剪辑下，只读合入 **W4 石桥立面多时间尺度风化**（`dry / age / maintenance`）与 **E7 第二职业（河港围裙木匠，`max()` 阴影并集）**，并将 WebGL2 拆分为严格满足 Windows D3D11 `<= 16` 采样器红线的三 Pass 管线（`Pass0=3, Pass1=6, Pass2=14 <= 16`），交付“三镜 + 地表/立面双风化 + 双职业同框”的活体河港垂直切片与 `L0 → L3` 四档边际成本消融实测。

## 快速入口导航

### 1. 离线独立审片（无需恢复上游依赖，直接查看）
- 实验结论与完整实测报告：[REPORT.md](REPORT.md)
- 工程交接与复现手册：[HANDOFF.md](HANDOFF.md)
- 视觉对照板 1（`f095 / f111 / f136 / f161` 双镜 `L0 vs L3`、`max()` 阴影并集证明、W4 多时间尺度正交、16× 异后端偏差）：[m5c_board1_living_harbor_and_diff.png](qa/boards/m5c_board1_living_harbor_and_diff.png)
- 视觉对照板 2（`L0 → L3` 四档边际成本表、柱图、同刻度 `L3` 切镜甘特图与 RTX 3050 D3D11 基线参考）：[m5c_board2_l0_l3_ablation_and_gl2.png](qa/boards/m5c_board2_l0_l3_ablation_and_gl2.png)
- 实时审片页 `1280×720` 实机截屏：
  - [m5c_l3_work_f136_c2d.png](qa/browser_screenshots/m5c_l3_work_f136_c2d.png)（`Cam_E0_Work f136` 满载 `L3` · Canvas2D D+）
  - [m5c_l3_lookback_f095_c2d.png](qa/browser_screenshots/m5c_l3_lookback_f095_c2d.png)（`Cam_M1_Lookback f095` 满载 `L3` · 棚下禁选）
  - [m5c_l3_work_f161_gl2.png](qa/browser_screenshots/m5c_l3_work_f161_gl2.png)（`Cam_E0_Work f161` 满载 `L3` · WebGL2 三 Pass `14/16` 采样器）
  - [m5c_shelter_f145_auto_hide_r2.png](qa/browser_screenshots/m5c_shelter_f145_auto_hide_r2.png)（`Cut B2` 棚下 `f145` · 第二职业自动安全隐去）
  - [m5c_c01_blocked.png](qa/browser_screenshots/m5c_c01_blocked.png)（`C01_river_locked_s0` 零闪现零预取闸门阻断）
- 结构化实测记录：[m5c_parity_and_gates.json](qa/m5c_parity_and_gates.json)、[m5c_benchmark_ablation.json](qa/m5c_benchmark_ablation.json)（以及干净目录冻结后核验回执 `qa/m5c_clean_open_check.json`）
- 冻结交接清单：[freeze.json](exchange/harbor_m5c_v1/freeze.json)

### 2. 实时交互审片与真机硬件 GPU 复测（需先按 [HANDOFF.md](HANDOFF.md) 恢复 7 项外部只读上游资产）
1. 在仓库根目录按 [HANDOFF.md](HANDOFF.md) 执行 7 条 `git archive` 命令只读恢复 M4 / M4b / W2b / W3 / W3b / W4 / E7 运行资产（M3 / M3b / M3c / M5b 已在当前分支树内，M5 剪辑元数据已内嵌于 `m5c_config.js`）。
2. 在仓库根目录启动本地 HTTP 服务：
   ```bash
   python3 -m http.server 8000
   ```
3. 浏览器打开实时审片入口：[index.html](replay/index.html)（`http://127.0.0.1:8000/exp_harbor_m5c/replay/index.html`）。
   - 默认参数：`cut=B_tail_work`、`tier=L0`（晴天单人，`w4Bytes = 0 B` / `role2Bytes = 0 B` / `shelterBytes = 0 B`）、`renderer=auto`（硬件 GPU 优先 `WebGL2` 三 Pass，软渲染自动回落 `Canvas2D D+`）。
   - 常用 URL 参数：`?tier=L3`、`?renderer=webgl2`、`?renderer=canvas2d`、`?cut=Cut_B2`、`?sample=C01_river_locked_s0`。
   - 真机硬件 GPU 一键复测：页面右下角勾选 **`L0 晴单`** / **`L3 满载`** 后点击「运行真机 D+ vs GL2 基准并导出 JSON」，导出文件包含 `maxTextureUnits`、`samplersPerPass` 与 `maxSamplersUsedPerPass`。
