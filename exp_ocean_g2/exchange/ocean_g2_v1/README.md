# `exp_ocean_g2/` — 星火 G2 深海海盆 L2 跨机位升级与 14 骨第二海生职业复用

- **主审片入口（离线交互审片台）**：启动 `python3 exp_ocean_g2/scripts/serve_replay.py --dir exp_ocean_g2/exchange/ocean_g2_v1/replay --port 8766`，打开 `http://127.0.0.1:8766/index.html`（快捷键 `F` 纯净全画幅；支持 `L2→L3 切镜 / L2 俯瞰 / L3 双海生同框`、`U0↔U1` 升级切换、0 LSB 关层、两例机检反例与 E2 门控）。
- **两支无字 720p24 原片**：
  - L2→L3 跨机位 U1 连续切镜：`exchange/ocean_g2_v1/movies/g2_l2_to_l3_cut_copresence_f000_059_720p_unmarked.mp4`
  - L3 全程 60 帧双海生同框：`exchange/ocean_g2_v1/movies/g2_l3_dual_swimmer_copresence_f000_059_720p_unmarked.mp4`
- **中文技术报告（含“深海首件 G1 vs 复用件 G2”实测省工账本）**：`REPORT.md`
- **交接与复现指南**：`HANDOFF.md`
- **冻结交接包与清单**：`exchange/ocean_g2_v1/freeze.json`、`exchange/ocean_g2_v1/SHA256SUMS`

## 目录结构
- `scene/`：可编辑 Blender 源 `scene_g2_ocean_basin.blend`（零漂移继承 G1 世界坐标与地标 + 外围海沟补充设计 `ID=58` + 设施升级 `U1_CurrentRingBeacon` `ID=57` + 零改动 14 骨 `G2_Role2_Rig` 巡检鳐 + R16 Rest-Locked ORCO F3 着色器）
- `scripts/`：Step 1–6 全套确定性脚本、Chromium 自动化 QA 与本地 HTTP 服务
- `static/`：`1344×756` 海盆 L2 Style E 纯水栖清底（`U0` / `U1`）、L3 升级清底（`U1`）、L2 `0-AA RG16+ID`、独立 `U1` 双机位 RGBA & `RG16+ID`、接收掩码与提示词
- `layers/`：60 帧紧 ROI 增量动态层（`l3_role2` + `l2_role2` + `l2_g1_carrier`，L3 零重复直接只读复用 `exp_ocean_g1/layers/g1_runtime/`）、12 张无损双机位关键帧、灰模剪影与 ORCO 2× 近景对照图
- `movies/`：两支无字 `720p24` H.264 MP4 原片（解码回检 `warm_px = 0, magenta_px = 0`）
- `qa/boards/`：Boards 1–5 高清 QA 对照板
- `data/`：全套结构化审计、浏览器 QA、视频校验、R16 近景质感对比与 G1 vs G2 实测省工账本 JSON
- `replay/`：独立离线审片台工作副本
- `exchange/ocean_g2_v1/`：自包含冻结交接目录（含 `freeze.json` 与 `SHA256SUMS`）
