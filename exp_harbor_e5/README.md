# `exp_harbor_e5` · 河港搬运工融入原画（独立实验目录）

本目录基于父提交 `exp/harbor-e3 @ 9901620953a02327b86d47400652cd495a568bad` 建立，仅修改单个搬运工的**人体体块剪影**、**可独立替换的 7 件模块化服饰**与**角色 F1 分组油画着色**，严格保持 35 mm 河港油画底图、F1 真船、独立货箱、E2 26 骨动作轨迹、单主光、T3 太阳投影算法、逐像素线性深度合成与只读状态门控完全一致。

## 1. 先看无标记原速样片（推荐顺序）

所有成片位于 `movies/`，24 fps、10.0 秒（`f0..239`），原速播放：

| 文件 | 分辨率 | 相对原生 `1344×756` 缩放 | 用途 |
|---|---|---|---|
| `movies/e5_A_T3_720p_unmarked.mp4` | `1280 × 720` | `0.9524×`（LANCZOS 缩小） | 普通窗口 720p 原速直看（对应 E3 `e3_A_T3_720p_unmarked.mp4`） |
| `movies/e5_A_T3_1080p_unmarked.mp4` | `1920 × 1080` | `1.4286×`（LANCZOS 放大） | 1080p 原速直看（对应 E3 `e3_A_T3_1080p_unmarked.mp4`） |
| `movies/e5_A_T3_native1344_unmarked.mp4` | `1344 × 756` | `1.0000×`（无缩放原生像素） | 逐像素无损比例审片 |
| `movies/e5_vs_e3_A_T3_compare_1080p.mp4` | `1920 × 1080` | 并排 + 同步 `2.5×` 追踪放大 | E3 `A_T3` 基准 vs E5 `A_T3` 候选同帧原速对照 |
| `movies/e5_3segments_unmarked_720p.mp4` | `1280 × 720` | `0.9524×` | 第一阶段三代表段（`f15..50 / f114..139 / f154..210`）无标记样片 |
| `movies/e5_vs_e3_3segments_compare_720p.mp4` | `1280 × 720` | 并排对照 | 三代表段 E3 vs E5 对比 |

## 2. 交付目录本地打开方式与外部只读依赖

- **外部只读依赖**：逐帧深度合成台（`replay/index.html`）复用了本分支同级只读目录 `../exp_harbor_e3/`（固定提交 `9901620953a02327b86d47400652cd495a568bad`：静态油画 `plate.png`、静态深度 `static_rg16_id.png`、甲板接收面 `receiver_deck.png`、E3 `F1` 船体、货箱与 E3 原人基准）。
- **独立运行能力**：若仅解压 `exp_harbor_e5/` 且旁侧不存在 `exp_harbor_e3/`，打开 `replay/index.html` 将自动降级至「`1.0× 原速无标记样片`」标签页，仍可直接观看全部 E5 成片，并明示缺失的同级依赖路径。
- **推荐启动命令（在仓库根目录执行，提供 HTTP 206 Byte-Range 支持）**：
  ```bash
  # 在包含 exp_harbor_e3/ 与 exp_harbor_e5/ 的仓库根目录启动本地 HTTP 服务：
  python3 -m http.server 8765
  # 浏览器打开：
  # http://127.0.0.1:8765/exp_harbor_e5/replay/index.html
  # 或直接运行带 HTTP 206 Range 支持的端到端 Chromium 核验脚本：
  python3 exp_harbor_e5/scripts/verify_e5_replay_browser.py --repo-root . --out-dir exp_harbor_e5
  ```
- **快捷键**：`Space` 播放/暂停，`←`/`→` 逐帧步进，`F` 切换纯净无标记全屏视图，支持同帧拖动 `E3 vs E5` 分屏帘、独立关层（全部关闭精确回到 `plate.png`，差值 `0`）、反例切换与只读状态门控测试（`?sample=C01_river_locked_s0`）。

## 3. 目录结构

- `REPORT.md` — 结论报告、三段与 10 秒对照、失败例、上游 E2 动作问题另报与下一职业复用方案
- `COST.md` — 实测机时、原始制作量 vs 交付量 vs 游戏额外下载量、人工与费用边界
- `HANDOFF.md` — 面向原对话一的 `worker_e5_v1` 独立图层交接规范与替换步骤
- `exchange/worker_e5_v1/` — 冻结交接包（240 帧 RGBA / 深度 / ID / RG16+ID / 8 位 T3 阴影 Alpha / `worker_e5_modular.glb` / 全部脚本 / `freeze.json`）
- `scene/` — 关键源文件：`scene_e5_worker.blend` 与可移植模块化 `worker_e5_modular.glb`
- `layers/` — 搬运工各变体独立层（`worker_e5_f1_*`、`worker_e5_clay_*`、`worker_e3_clay_*`、`worker_e5_fail_chalk_*`）、8 位 `deck_A_T3_alpha_e5_f1/` 与关键帧对照 `keyframes_e5/`
- `replay/` — 离线审片页 `index.html`、`e5_replay_bundle.js` 与只读状态门控 `state_gate_e2.js`
- `qa/` — 审片总览板（`qa/boards/e5_board1..4`）、四视角转盘图与 Chromium 720p/1080p 实测截图
- `scripts/` — 全套无硬编码路径的可复现脚本（建模、渲染、合成、出片、冻结、浏览器 QA）
- `data/` — 全部实测 JSON（240 帧运动/遮挡审计、合成 QA、浏览器实测报告、视频清单）
- `SHA256SUMS` — 目录完整校验清单

## 4. 固定只读上游输入

- `01 · exp_harbor_e2 @ 9dfab1551e51749aeabc5e1f9d73c162f7ff27f9` (`e2_v1/freeze.json` SHA-256: `13d8002fc56e7499ec86f624cf051377e70d03e6146f4d69cca42a1661af255b`)
- `02 · exp_harbor_work_art @ a042c28a0f746ebb1b6ecced053f133c31269795` (`plate_v1/freeze.json` SHA-256: `404087b3c666ee4fda851cbd90a9da7ccbc768862dc8ff73da150ed91f65c6aa`)
- `05 · exp_harbor_e3 @ 9901620953a02327b86d47400652cd495a568bad` (`harbor_final_v1/freeze.json` SHA-256: `7a630885ed1393beb8f8c9aff4136577570f3a590a7657c5891207c091eeca4a`)
