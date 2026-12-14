# 《星火》实验 E4：河港船体与水面接触（`exp_harbor_e4/`）

> **当前交付形态**：独立分支 `exp/harbor-e4`（已按用户明确授权非强推上传，目录 `exp_harbor_e4/`）+ 本地可下载压缩包 `exp_harbor_e4_v1.zip`。  
> **冻结交接清单**：`exchange/water_v1/freeze.json`（SHA-256：`f34ac6f8d4c95a43dd59e5b0066b54cf02f25616f0da0ce9c0a6d71479d0d14c`）

## 1. 先看无标记原速样片（正常 16:9 窗口）
- **全 10 秒旧版 vs 终选候选（24 fps，240 帧）**：
  - 旧版 `V0`（E3 `A_T3` 基线）：`movies/e4_old_V0_A_T3_720p_unmarked.mp4`（`0.9524×`）、`movies/e4_old_V0_A_T3_1080p_unmarked.mp4`（`1.4286×`）
  - 候选 `V2`（单层反射 + 局部吃水暗化）：`movies/e4_candidate_V2_1344p_unmarked.mp4`（原生 `1.0000×`）、`movies/e4_candidate_V2_720p_unmarked.mp4`（`0.9524×`）、`movies/e4_candidate_V2_1080p_unmarked.mp4`（`1.4286×`）
- **短段 1 靠岸减速（`f036..095`，2.50 s）与短段 2 泊定装卸（`f115..174`，2.50 s）**：
  - 位于 `movies/clips/`（含 `V0 / V1 / V2 / V3_wake` 的 720p 与 1080p 无标记对照）。

## 2. 从交付目录直接打开离线审片页（零运行时外部依赖）
解压 `exp_harbor_e4_v1.zip` 或进入 `exp_harbor_e4/` 目录后，启动任意本地静态 HTTP 服务即可独立运行：

```bash
python3 -m http.server 8080 --directory exp_harbor_e4
```
随后在浏览器打开 `http://127.0.0.1:8080/replay/index.html`：
- 支持 `V0 / V1 / V2 / 仅吃水暗化 / V3 速度尾流` 一键切换与同帧拖动卷帘对比；
- 支持独立开关油画底图、E3 `A_T3` 木板影、E4 水面单层、真船、工人、货箱，以及「模拟船移走（同步清零水层）」；
- 内置 3 项失败例演练、只读状态门控（`simDispatch=0`）、后续 E5 四态槽位预留与 `F` 键纯净全屏视图。

## 3. 外部依赖声明
- **打开审片与看片**：**无外部依赖**（已通过 Chromium 仅挂载 `exp_harbor_e4/` 实测通过）。
- **离线重跑全部 3D 渲染与合成脚本**：需只读挂载三个锁定上游提交（`exp_harbor_e2 @ 9dfab155`、`plate_v1 @ a042c28a`、`exp_harbor_e3 @ 99016209`）及 `deps_lock.json` 所列工具链。

## 4. 文档索引
- [REPORT.md](REPORT.md)：核心问题结论、画面画板、验收表、规则与未测声明
- [COST.md](COST.md)：机器等待 vs 人工、原始制作量 vs 游戏额外下载量、软件栈性能与返工记录
- [HANDOFF.md](HANDOFF.md)：单层透明水面接入协议与后续 E5 四态合片防双影规范
