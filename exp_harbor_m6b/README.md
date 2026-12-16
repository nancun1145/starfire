# exp_harbor_m6b — 打包 E7 提速软端与按需接入 L4 仓库内景

本目录为星火 01 线 **M6b** 独立实验交付，从 M5c（`3655a9c4e12fefa0d773c7f37915115ee091a0c3`）派生于独立分支 `exp/harbor-m6b`，完整实现：

1. **E7 第二职业 M3PK 分块打包（`packs_e7/`，8 块 / 360 PNG / `1.277 MiB`）+ WebCodecs `ImageDecoder` 异步零回读软端提速**（`Canvas2D D+` L3 满载同步 `readPixels: 414 -> 0`，同机实测由冷 `11.43` / 热 `12.26 fps` 跃升至冷 **`25.62`** / 热 **`26.49 fps`**，严格 **`0 LSB`**，并保留 `107 readPixels` 单图集回退与 `404` 散图回退）；
2. **零拷贝按需挂接 `Cam_L4_Warehouse`（M6-L4 河港仓库内景）**，打通 **`Lookback ↔ Work ↔ Shelter ↔ L4 Warehouse`** 四机位活体河港与 `L3_to_L4` 108 帧连续路线；室外 `L0–L3` L4 下载严格 **`0 B`**，离场 `releaseL4Cache()` 全回收 **`0 B`**，四 Pass WebGL2 采样器 **`3/6/14/6 <= 16`**，26/26 硬门禁全过。

## 快速索引

- **中文总报告**：[REPORT.md](REPORT.md)
- **交接与依赖恢复手册**：[HANDOFF.md](HANDOFF.md)
- **审片对照板（离线直看）**：
  - [审片板 1 · 四机位画质 / ID=43 木柱遮挡 / 离场回收](qa/boards/m6b_board1_l3_to_l4_and_occlusion.png)
  - [审片板 2 · E7 打包四阶段消融提速与 L4 成本](qa/boards/m6b_board2_e7_pack_speedup_and_l4_cost.png)
- **浏览器实拍（离线直看）**：
  - [L3 打包态作业 f136](qa/browser_screenshots/m6b_l3_packed_work_f136_c2d.png) · [L4 f003 木柱遮挡](qa/browser_screenshots/m6b_l4_warehouse_f003_c2d.png) · [L4 f038 落台(C2D)](qa/browser_screenshots/m6b_l4_warehouse_f038_c2d.png) · [L4 f038 (GL2 Pass 3)](qa/browser_screenshots/m6b_l4_warehouse_f038_gl2.png) · [C01 状态阀门阻断](qa/browser_screenshots/m6b_c01_l4_blocked.png)
- **交互播放器与源码**：[replay/index.html](replay/index.html) · [replay/m6b_config.js](replay/m6b_config.js) · [replay/m6b_engine.js](replay/m6b_engine.js) · [replay/m6b_pack_e7_index.js](replay/m6b_pack_e7_index.js)
- **可复现脚本**：[step0_pack_e7_m3pk.py](scripts/step0_pack_e7_m3pk.py) · [step1_verify_m6b_parity_and_gates.py](scripts/step1_verify_m6b_parity_and_gates.py) · [step2_benchmark_m6b_speedup_and_l4.py](scripts/step2_benchmark_m6b_speedup_and_l4.py) · [step3_freeze_m6b_handoff.py](scripts/step3_freeze_m6b_handoff.py)
- **冻结交接包**：[exchange/harbor_m6b_v1/freeze.json](exchange/harbor_m6b_v1/freeze.json)

## 3 步本地交互启动

1. 按 [HANDOFF.md](HANDOFF.md) 第 2.2 节在仓库根目录运行只读 `git archive` 恢复上游兄弟资产；
2. 启动静态服务器：`python3 -m http.server 8000`；
3. 访问 `http://127.0.0.1:8000/exp_harbor_m6b/replay/index.html`（或 `?tier=L3` / `?cut=L3_to_L4&tier=L3` / `?cam=Cam_L4_Warehouse`）。
