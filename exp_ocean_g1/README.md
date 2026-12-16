# `exp_ocean_g1/` — 星火 G1 深海洋流商港 L3 与非类人海生搬运体首验

- **主审片入口（离线交互审片台）**：启动 `python3 exp_ocean_g1/scripts/serve_replay.py --dir exp_ocean_g1/exchange/ocean_g1_v1/replay --port 8765`，打开 `http://127.0.0.1:8765/index.html`（快捷键 `F` 纯净全画幅）。
- **无字 720p24 原片**：`exchange/ocean_g1_v1/movies/g1_ocean_harbor_swimmer_f000_059_720p_unmarked.mp4`
- **中文技术报告（含陆地→深海迁移账本）**：`REPORT.md`
- **交接与复现指南**：`HANDOFF.md`
- **冻结交接包与清单**：`exchange/ocean_g1_v1/freeze.json`、`exchange/ocean_g1_v1/SHA256SUMS`

## 目录结构
- `scene/`：可编辑 Blender 源 `scene_g1_ocean_harbor.blend`（含深海 L3 代理 + 14 骨 `G1_AquaticCarrierRig` + 60 帧动画）
- `scripts/`：Step 1–6 全套确定性脚本、Chromium 自动化 QA 与本地 HTTP 服务
- `static/`：`1344×756` Style E 纯水栖静态清底、`0-AA RG16+ID`、接收/珊瑚拱掩码与提示词
- `layers/`：60 帧紧 ROI 运行时动态层（`1.431 MiB`）、6 张无损关键帧、灰模四视图与静态引导图
- `movies/`：无字 `720p24` H.264 MP4 原片
- `qa/boards/`：Boards 1–5 高清 QA 对照板
- `data/`：全套结构化审计、浏览器 QA、视频校验与陆地→深海迁移成本账本 JSON
- `replay/`：独立离线审片台工作副本
- `exchange/ocean_g1_v1/`：自包含冻结交接目录（含 `freeze.json` 与 `SHA256SUMS`）
