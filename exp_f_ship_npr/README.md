# 《星火》实验 F（`exp_f_ship_npr`）｜轻量三维货船 WebGL2 绘画着色对照包

本目录为完全独立、可离线本地运行的 WebGL2 实验交付包，基于 `nancun1145/starfire` 分支 `exp/harbor-review-c` 固定提交 `0061284fb0228e5b521bb60feac5420ca502f799` 只读取材，对照同一条 25,937 面货船（`hero_ship_lod.glb`）在 **F0 关**、**F0 开（Kuwahara 0.80）**、**F1（线性明暗大面+收束高光）** 与 **F3（F1+物体空间随形笔触）** 四档着色下的视觉融合、笔触贴附、背景零污染与 720p/1080p 性能代价。

## 快速本地运行（交互对照页）

```bash
cd /home/antigravity/exp_f_ship_npr
python3 serve.py --port 8765
```

在支持 WebGL2 的桌面浏览器中打开 `http://127.0.0.1:8765/`：
- 快捷键 `1`–`4` 实时无延迟切换 `F0 关` / `F0 开` / `F1` / `F3`
- 支持**单图 / A/B 卷帘对比 / 四宫格同步**、`Space` 播放/暂停、`←`/`→` 精确单帧（`1/30 s`）步进、`Z` 切换 `3×/4×` 最近邻像素放大镜
- 展开「诊断与取证」抽屉可即时检查：F3 单独笔触层、屏幕锁定反例、原始 AA 覆盖蒙版、T7 固定裁剪框截断复现、`mat2 SR` 矩阵修复对照、直通 Alpha 黑边对照、22 个表面追踪锚点叠加，以及本地 720p/1080p 实机一键性能基准

## 一键全链路复跑

```bash
cd /home/antigravity/exp_f_ship_npr
./scripts/rerun_all.sh
```

脚本自动完成：输入 SHA-256 校验 → 表面锚点检查 → 无损关键帧/严格蒙版差分审计/22 锚点追踪/8 段 30fps 原速 MP4 编码 → 720p & 1080p 单档三轮基准 → 压缩包重建与 PASS/FAIL 验收汇总。

## 目录清单

- [`REPORT.md`](REPORT.md)：实验 F 完整中文技术报告（首选/淘汰结论、最差画面、追踪与蒙版数据、720p/1080p 性能与资源估算）
- [`HANDOFF_H2.md`](HANDOFF_H2.md)：面向 H2 轨道构件的可迁移材质参数、坐标约定、灯光接口与小尺寸降级方案
- [`inputs_manifest.json`](inputs_manifest.json)：固定提交 `0061284` 溯源记录与全部输入资产 SHA-256 哈希
- `index.html` / `serve.py` / `src/` / `shaders/`：完整本地 WebGL2 对照引擎、交互页面与 9 份 GLSL ES 3.00 着色器源码
- `assets/`：只读取材的 `hero_ship_lod.glb`（1,862,804 B / 25,937 面）、`exp3_metrics.json`、`l3_river_clean_base.webp`
- `keyframes/`：无损 PNG 关键帧、2×2 对照拼图（`contact_sheets/`）、3×/4× 放大图（`zoom_crops/`）、F3 笔触层与最差闪烁取证（`f3_stroke_layers/`）、严格蒙版与反例差分图（`mask_diffs/`）
- `videos/`：8 段 30 fps H.264 原速对照视频（3 段四宫格 10s + 1 段 F3 vs 屏幕锁定反例 5s + 4 段港景全分辨率单档 10s）
- `logs/`：`landmarks.json`、`mask_audit.json`、`tracking_report.json`、`benchmark_720p_1080p.json`、`videos_manifest.json`、`qa_summary.json` 及运行日志
- `scripts/`：`prepare_inputs.py`、`select_landmarks.py`、`run_capture_and_qa.py`、`run_benchmarks.py`、`rerun_all.sh`
- `exp_f_ship_npr_package.zip`：完整自包含交付压缩包
