# exp_harbor_m3b — 星火 01 河港分层回放减负

基于只读父提交 `55e01c79e48a570c1396add3c42a07bddcfd76d3`（`exp_harbor_m3/`），在保持晴天双机位 `1344 × 756 @ 24 fps` **0 LSB 无损画质**与随时切镜能力的前提下，通过资源去重、有界滑窗、跨机位待命窗口、确定性逐出、迟到解码防盖回与 `M3PK` v1 16 帧 GOP 无损小包，实现首帧与切镜等待、请求数及三轮常驻内存的大幅压降。

## 快速审片

在仓库根目录启动本地静态服务：

```bash
python3 -m http.server 8000
```

打开 `http://127.0.0.1:8000/exp_harbor_m3b/replay/index.html`（默认 Mode C，右上/右侧可一键切换 **A 原始基线 / B 仅生命周期 / C 无损小包** 及 **Canvas2D / WebGL2**，亦可点击 `M3 720p 原片` 直接播放 M3 原片）。

## 核心文档与交接目录

- 完整实验报告与冷热 3× 对照数据：[`REPORT.md`](REPORT.md)
- 交接说明与复现命令：[`HANDOFF.md`](HANDOFF.md)
- 冻结交接包与清单：[`exchange/harbor_m3b_v1/freeze.json`](exchange/harbor_m3b_v1/freeze.json)
- 关键对比图：[`qa/boards/m3b_board_abc_comparison.png`](qa/boards/m3b_board_abc_comparison.png)
