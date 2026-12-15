# exp_harbor_m3c — 星火 01 · 双镜回放解码与合成重叠实验（M3c）

本目录接续 `exp_harbor_m3/`（`55e01c79...`）与 `exp_harbor_m3b/`（`ab4ad8cb...`），在**不修改原画、不降分辨率（1344×756 @ 24 fps）、不烘整帧缓存、不改旧实验目录**的前提下，验证将 PNG 解码与 Canvas2D 合成重叠后，双镜稳定回放能否接近 24 fps 及其字节与内存代价。

## 快速入口

- **完整结论与全部单次实测表**：[`REPORT.md`](REPORT.md)
- **交接边界、上游依赖恢复与复现命令**：[`HANDOFF.md`](HANDOFF.md)
- **离线对照板（无需启动服务可直接打开）**：
  - [`qa/boards/m3c_board_cd_timeline_and_comparison.png`](qa/boards/m3c_board_cd_timeline_and_comparison.png)（C / D / D+ 并排连续时序与 3× 冷/热成本对照）
  - [`qa/boards/m3c_board_c_baseline_timeline.png`](qa/boards/m3c_board_c_baseline_timeline.png)（原版 M3b Mode C 短时间线剖析）
- **交互审片页（需在仓库根启动本地 HTTP 服务，并保留上游 `exp_harbor_m3/` 与 `exp_harbor_m3b/` 只读目录）**：
  - [`replay/index.html`](replay/index.html)（默认 `Mode D+`；页内一键实时切换 `C / D / D+`、同帧换镜、固定双镜路线、独立图层开关、`C01` 状态闸门及 M3 720p 原片对比）
- **自校验交接包**：[`exchange/harbor_m3c_v1/freeze.json`](exchange/harbor_m3c_v1/freeze.json)

## 结论速览（同机无头 Chromium `1280×720`，2 vCPU SwiftShader）

- **Mode D（只改调度重叠）**：强推 105 帧仅由 `14.11 → 15.53 fps`，全屏合成仍占 `37.5 ms`，4.375 s 实播按时仅 `1/105` 帧——证实被合成拖死。
- **Mode D+ / `E`（推荐默认：原生异步 `createImageBitmap` 2 帧浅前瞻 + 仅处理有效矩形 Canvas2D 合成，严格同后端 `0 LSB`）**：
  - 强推 105 帧冷/热启中位吞吐达 **`22.18 / 22.83 fps`**（稳态 `p50 = 38.8 / 39.9 ms < 41.67 ms`），合成 `p50` 降至 **`15.0 / 14.9 ms`（-58.7%）**；
  - 真实 `4.375 s` 实播按时呈现由 `0 → 47–49 / 105`，总呈现由 `65 → 86 / 105`，跳过减半（`40 → 19 帧`），但 `p95 ~90 ms` 与 2 vCPU 偶发抖动仍未能在软后端下全程零丢帧锁死 24 fps；
  - 消除 100% 重复取包，总流量由 `36.85 → 33.95 MiB`（冷启 E#3 低至 `31.11 MiB`），同时在用内存高点 `71.6–74.6 MiB`（始终 `< 76 MiB` 预算）。
- **已放弃方案**：Web Worker 独立线程全解码（`?mode=DW/EW`）因 2 vCPU 下双份软件 WebGL2 上下文争抢 CPU 且峰值内存飙升至 `93.51 MiB` 而弃用为主线。
