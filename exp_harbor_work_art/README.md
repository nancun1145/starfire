# `exp_harbor_work_art/` — 《星火》02 L3 作业机位 Style E 油画底图

- **主报告**：[`REPORT.md`](REPORT.md)
- **成本与耗时**：[`COST.md`](COST.md)
- **给 05 / E2 的冻结交接说明**：[`HANDOFF.md`](HANDOFF.md)
- **正式冻结交接目录**：[`exchange/plate_v1/`](exchange/plate_v1/)（清单 [`exchange/plate_v1/freeze.json`](exchange/plate_v1/freeze.json)，SHA-256 `404087b3c666ee4fda851cbd90a9da7ccbc768862dc8ff73da150ed91f65c6aa`）
- **交互式离线检验台**：[`index.html`](index.html)（任意本地静态 HTTP 服务启动，例如 `python3 -m http.server -d exp_harbor_work_art 8092`）

## 目录结构

```text
exp_harbor_work_art/
├── plate.png                    # 主交付 1344x756 Style E 纯空油画底图
├── REPORT.md / COST.md / HANDOFF.md / SHA256SUMS
├── index.html / app.js          # 离线交互式检验台（无外链）
├── exchange/plate_v1/           # 冻结交接包（24 文件 + freeze.json）
├── preflight/                   # 非正式预演（E1 动态切图与 7 时刻合图，不占版本号）
├── static_passes/               # 纯静态 3D 渲染通道（线性米深度、法线、ID、水面、遮挡、阴影）
├── static_scene/                # 纯静态 Blender 4.0.2 工程 (e0_static_only.blend)
├── control/                     # 生图前无标记白模与带 22 点标记控制图
├── attempts/                    # 原始生图输出与 4x 盲点切片存档
├── data/                        # light.json, landmarks.json, alignment_and_faults_report.json, browser_qa_report.json 等
├── shots/                       # 720p/1080p 交付板、对齐/反例/风格/7时刻证据图与浏览器 QA 截图
├── movies/                      # 10s 24fps H.264 离线预演视频
├── scripts/                     # 全部参数化可复跑脚本（零硬编码机器路径）
├── logs/                        # Chromium 自动化 QA 日志
└── assets_ro/ref/               # 上游固定提交只读参考副本（L2/L3 原画与旧投影脚本）
```
