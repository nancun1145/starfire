# `exp_harbor_m3` — 晴天修桥 + E6 新动作双机位合片

本目录为星火 01 的 **M3 修桥后双机位合片** 美术实验交付目录，首次在同一套晴天分层素材与单一世界时钟（`f060–164` 共 105 帧 @ 24 fps，另含 `f000 / f030 / f204 / f239` 四个段外静帧）下同时保留：
- **作业镜 `Cam_E0_Work`**：M1b 修桥后双桥墩静景、深度与裁剪水掩码 + E6 B 新搬运动作；
- **回望镜 `Cam_M1_Lookback`**：M1 回望静景、原有船/水层 + M2 E6 新搬运动作；
- **浏览器双路径合成**：Canvas2D 线性 Rec.709 基线 + 同源原始 PNG 驱动的 WebGL2 GPU 片元着色器（全 105 帧双机位 `>1 LSB = 0 px`，支持无损自动回退 Canvas2D）。

## 目录导航

- [`REPORT.md`](REPORT.md)：中文实验报告（先给正常画幅视觉结论、默认样片判定与取舍，再列实测/估算/主观/未测、成本、失败尝试与拦截错配）。
- [`HANDOFF.md`](HANDOFF.md)：中文交接文档、固定上游校验锁、本地与实机 GPU 复查入口及从零复现命令。
- `replay/index.html`：可交互双机位浏览器入口（支持暂停/播放任意切镜、单帧拖动、独立开关图层、旧底图回退、C01 零闪现状态闸门、Canvas2D ↔ WebGL2 切换与实机基准）。
- `movies/m3_harbor_dual_roundtrip_720p_unmarked.mp4`：720p 无字原速往返合片（`1280×720`，24 fps，105 帧，`f116` 切回望、`f138` 切回作业）。
- `stills/`：四个段外抽样点（`f000 / f030 / f204 / f239`）双机位无损静帧（共 8 张）。
- `qa/boards/`：两张核心机位对照板、段外 4 抽样板、Canvas2D vs WebGL2 差值对照板、远岸小棚差异记录板（给星火 03）。
- `data/`：逐帧索引 `m3_frame_index.json` 与最小分层来源表 `m3_asset_provenance.json`。
- `exchange/harbor_m3_v1/`：冻结交接包及 `freeze.json`（清单排除自身，不整树复制上游目录）。
- `scripts/`：`step0` 至 `step4` 零硬编码路径可复现脚本。

## 快速审片

```bash
cd exp_harbor_m3
python3 -m http.server 8765 --bind 127.0.0.1
# 默认 Canvas2D 基线：   http://127.0.0.1:8765/replay/index.html
# WebGL2 实机 GPU 复查： http://127.0.0.1:8765/replay/index.html?renderer=webgl2&bench=1
```
