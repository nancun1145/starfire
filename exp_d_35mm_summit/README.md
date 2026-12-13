# 星火 · D 后可选支线｜35mm 河港远景山顶局部拆层实验 (`exp_d_35mm_summit`)

本目录为独立支线实验产物包（独立分支 `exp/d-35mm-summit`，基于 `exp/visual-states-d @ d350222a176836585f67b86a150e873ce919b9ac`），与主线 `main`、模拟核心、存档及原实验 D 目录 `exp_visual_states_d/` 完全隔离，未改动任何其他实验文件。

## 快速复看

1. **核心技术报告（含战略推广裁决、7 次方案对照、成本与实像素审计）**：[REPORT.md](REPORT.md)
2. **启动独立无损审片页**：在 `exp_d_35mm_summit/` 目录启动本地静态服务后访问 `index.html`（完全自包含，无需外网）：

```bash
cd exp_d_35mm_summit
python3 -m http.server 8766 --bind 127.0.0.1
# 浏览器打开 http://127.0.0.1:8766/index.html
```

页面功能：
- 切换受控主样本 **`C09`（0% 空底） / `C10`（1%） / `C11`（25%） / `C12`（75%） / `C13`（100% 完工）**、真实开局核验 **`F07 / F08`**、样式疑点 **`F05`（保留 L2）** 及必阻断样本 **`C07 / F06`（保留 L2）**；
- 切换 7 次 Nano Banana 对照方案（含 `E-A` / `C-B` / `C-C` 失败反例与 `E-B` / `C-D` 正选）；
- 实时检视 **RGB 实景 / 实像素 RGBA 差分热图 / 锁定蒙版轮廓 / 天际线 Cutout / 状态门控 Picking / 深度前后序（明标估算） / Exp C 18 处遗留标注**；
- 一键执行 **`空底 → 1% → 25% → 75% → 完工 → 回空底`** 无损回放校验；按 `F` 键切换纯画面模式；点击画布定位右侧 `3×` 原像素放大镜。

## 目录结构与复现脚本

- `layers/`：预锁定主蒙版 `summit_master_mask.png`、前景遮挡保护区 `foreground_occlusion_guard_mask.png`、透明边独立分层 `summit_{empty,construction,complete}_{layer,crop}.png`、以及三态天际线 / Picking / 估算深度代理。
- `attempts/`：7 次 Nano Banana 对照尝试的输入图（`inputs/`）、原始输出（`raw/`）与锁蒙版合成图（`composited/`）。
- `shots/`：三态总览板、空底/施工对照板、真实开局与阻断板、非山顶地标零差核验板、辅助通道 3×3 板，以及 720p/1080p UI 与纯画面实拍。
- `movies/summit_roundtrip_replay.mp4`：12.0s 24fps H.264 离线原速往返+重载回放视频（含 720p/1080p 1.0× 实播验证，不代表实时游戏 GPU 帧率）。
- `data/` & `logs/`：`samples_and_inputs.json`、`summit_mask_spec.json`、`attempts_log.json`、`layer_audit.json`、`browser_qa.json`、`logs/browser_qa.log`。
- `SHA256SUMS`：全目录只读输入与输出产物校验哈希清单。

```bash
# 1. 无损拆层、辅助通道重建与全套 0 px RGBA 契约校验
python3 exp_d_35mm_summit/scripts/restore_layers.py

# 2. Playwright 无头 Chrome 实机往返/重载/多分辨率截图/对照板/MP4 编码与 1.0× 实播校验
python3 exp_d_35mm_summit/scripts/run_browser_qa.py
```
