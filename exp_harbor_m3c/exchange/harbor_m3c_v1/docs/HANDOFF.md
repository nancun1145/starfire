# 星火 01 · M3c 交接说明（HANDOFF）

## 一、交付物定位与固定输入

- **所属分支**：`exp/harbor-m3c`（派生自 M3b 提交 `ab4ad8cb577a515cbabdf0e9cc99353669fc0161`）
- **新增目录**：`exp_harbor_m3c/`（严格只读依赖上游，不改 `exp_harbor_m3/` 与 `exp_harbor_m3b/`，不重复提交上游 PNG 与 `.m3pack`）
- **交接目录**：`exp_harbor_m3c/exchange/harbor_m3c_v1/`（含自校验清单 `freeze.json`，清单严格排除自身）
- **上游固定输入（只读锁定）**：
  - **M3 双镜基线**：提交 `55e01c79e48a570c1396add3c42a07bddcfd76d3`，`exp_harbor_m3/exchange/harbor_m3_v1/freeze.json` SHA-256 = `b6b29c9f622ed6720f84eed3e5d9fff945c9e6caeff7c1177c21ed0c6cfd1516`
  - **M3b 分包与滑窗基线**：提交 `ab4ad8cb577a515cbabdf0e9cc99353669fc0161`，`exp_harbor_m3b/exchange/harbor_m3b_v1/freeze.json` SHA-256 = `30b768ab570a2721cd75f90d7d58d5f1207a065155afe7d7bc552dfb6b0bd9a5`

---

## 二、审片与运行入口区分（重要）

### 2.1 可独立离线查看的审片材料（无需恢复上游即可直接打开）

以下文件已完整冻结在 `exp_harbor_m3c/exchange/harbor_m3c_v1/` 与 `exp_harbor_m3c/` 中，下载后直接打开即可审阅结论、时序与画面质量：

- 实验报告：`exp_harbor_m3c/REPORT.md`（交接副本：`exchange/harbor_m3c_v1/docs/REPORT.md`）
- C / D / D+ 并排连续时序与 3× 冷/热成本对照板：`exp_harbor_m3c/qa/boards/m3c_board_cd_timeline_and_comparison.png`（交接副本：`exchange/harbor_m3c_v1/qa_boards/m3c_board_cd_timeline_and_comparison.png`）
- 步骤 1 原版 M3b Mode C 短时间线剖析板：`exp_harbor_m3c/qa/boards/m3c_board_c_baseline_timeline.png`（交接副本：`exchange/harbor_m3c_v1/qa_boards/m3c_board_c_baseline_timeline.png`）
- 实机浏览器截图（`1280×720`）：
  - `exp_harbor_m3c/qa/browser_screenshots/m3c_modeE_work_f111.png`（默认 D+ 作业镜 `f111`）
  - `exp_harbor_m3c/qa/browser_screenshots/m3c_modeE_lookback_f136.png`（默认 D+ 回望镜 `f136` 落箱）
  - `exp_harbor_m3c/qa/browser_screenshots/m3c_modeC_work_f111.png`（基线 C 作业镜 `f111`）
  - `exp_harbor_m3c/qa/browser_screenshots/m3c_c01_blocked.png`（`C01_river_locked_s0` 阻断零闪现零预取）
- 结构化全量实测 JSON：
  - `exp_harbor_m3c/qa/m3c_step1_c_baseline_timeline.json`
  - `exp_harbor_m3c/qa/m3c_benchmark_and_qa.json`

### 2.2 需恢复上游只读依赖后运行的动态交互回放入口

> **注意**：单独提取 `exp_harbor_m3c/` 或 `exchange/harbor_m3c_v1/` **无法独立播放分层动画**，必须按仓库根相对路径挂载上游 M3b M3PK 小包（`41.26 MiB`）、M3b 索引脚本（`0.56 MiB`）与 M3 运行时散图（缺包 404 回退用，`42.57 MiB`）。

在已检出 `exp/harbor-m3c` 的仓库根目录中，上述上游目录已通过 Git 历史父提交自然存在；若从裸环境或仅含 `exp_harbor_m3c/` 的干净目录恢复依赖，执行：

```bash
git checkout ab4ad8cb577a515cbabdf0e9cc99353669fc0161 -- \
  exp_harbor_m3/layers/runtime \
  exp_harbor_m3/movies/m3_harbor_dual_roundtrip_720p_unmarked.mp4 \
  exp_harbor_m3b/packs_c \
  exp_harbor_m3b/replay/state_gate_e2.js \
  exp_harbor_m3b/replay/m3b_asset_index.js \
  exp_harbor_m3b/replay/m3b_pack_c_index.js
```

启动本地静态 HTTP 服务（必须在仓库根目录启动，保持相对路径 `../../exp_harbor_m3/...` 与 `../../exp_harbor_m3b/...`）：

```bash
python3 -m http.server 8000 --bind 127.0.0.1
```

常用审片与核验 URL：
- **默认推荐档（Mode D+：原生异步浅前瞻 + 有效矩形 Canvas2D）**：
  `http://127.0.0.1:8000/exp_harbor_m3c/replay/index.html?mode=E&cam=Cam_E0_Work&frame=111`
- **纯调度重叠对照（Mode D：未改全屏合成）**：
  `http://127.0.0.1:8000/exp_harbor_m3c/replay/index.html?mode=D&cam=Cam_E0_Work&frame=111`
- **M3b 串行基线对照（Mode C）**：
  `http://127.0.0.1:8000/exp_harbor_m3c/replay/index.html?mode=C&cam=Cam_E0_Work&frame=111`
- **已放弃 Worker 消融对照（仅供复现验证）**：
  `http://127.0.0.1:8000/exp_harbor_m3c/replay/index.html?mode=EW&cam=Cam_E0_Work&frame=111`
- **`C01_river_locked_s0` 阻断态验证（零画面、零预取、`simDispatch=0`）**：
  `http://127.0.0.1:8000/exp_harbor_m3c/replay/index.html?mode=E&sample=C01_river_locked_s0`
- **缺包 404 自动散图回退验证**：
  `http://127.0.0.1:8000/exp_harbor_m3c/replay/index.html?mode=E&packBase=../missing_packs_404/&cam=Cam_E0_Work&frame=111`

---

## 三、帧、坐标、深度与色彩技术约定

| 约定项 | 精确规范（与 M3 / M3b 100% 一致） |
|---|---|
| 画幅与帧率 | `1344 × 756`（16:9，无降采样），`24 fps`（槽宽 `41.667 ms`） |
| 世界帧范围与切镜点 | 连续装运段 `f060–f164`（105 帧 / `4.375 s`），`f116` 切 `Cam_M1_Lookback`，`f138` 切回 `Cam_E0_Work`，`f136` 为唯一落箱计次帧；另有段外抽样静帧 `f000 / f030 / f204 / f239` |
| 空间坐标系 | 右手 Z-up，单位米（m）；机位固定 `Cam_E0_Work` 与 `Cam_M1_Lookback` |
| RG16 深度编码与遮挡容差 | `code = (R << 8) | G`；`depth_m = (code > 0) ? code * 0.003 : Infinity`（`0.003 m / LSB`）；`B` 通道为对象 ID；遮挡容差 `ZTOL = 0.008 m`；角色 AA 边缘执行 2-pass 邻域深度回填（作业镜 4 邻域、回望镜 8 邻域） |
| 色彩空间与合成精度 | 输入直通 Alpha PNG（半透明层经 WebGL2 `UNPACK_PREMULTIPLY_ALPHA_WEBGL = false` 零预乘读回）；IEC 61966-2-1 sRGB → 线性空间合成；线性 → sRGB 量化使用 4096 项 LUT（`i / 4095`），与上游 M3b Mode C 达成严格 **`0 LSB`** 逐像素一致 |
| 运行时解耦与状态门禁 | 始终 `simDispatch = 0`；一次正向有效运输跨 `f136` 仅计 `1` 次交付，拖动与回看不重复记账，显式重播清零复臂；`C01_river_locked_s0` 彻底清屏、零网络请求、零后台预取 |

---

## 四、全流程复现命令

在仓库根目录执行（需 Python 3.12 + `playwright` / Chromium + `numpy` + `Pillow` + `node`）：

```bash
# 1. 步骤 1：对未修改上游 M3b Mode C 进行同机短时间线剖析与旧指标审计
python3 exp_harbor_m3c/scripts/step1_profile_c_baseline.py

# 2. 步骤 2 & 3：执行全部 0-LSB 逐像素核对、交互/404/迟到/C01 门禁、3x 冷/热双套基准与对照板生成
python3 exp_harbor_m3c/scripts/step2_benchmark_m3c_full.py

# 3. 冻结交接包 freeze.json（排除自身），并在隔离临时干净目录完成 100% 哈希核验与无头打开检查
python3 exp_harbor_m3c/scripts/step3_freeze_m3c_handoff.py
```

---

## 五、交接包目录结构

```text
exp_harbor_m3c/exchange/harbor_m3c_v1/
├── freeze.json                                 # 自校验清单（排除自身），含固定输入、依赖恢复命令与全部 SHA-256
├── docs/
│   ├── REPORT.md
│   ├── HANDOFF.md
│   └── README.md
├── meta/
│   ├── m3c_step1_c_baseline_timeline.json
│   └── m3c_benchmark_and_qa.json
├── qa_boards/
│   ├── m3c_board_c_baseline_timeline.png
│   └── m3c_board_cd_timeline_and_comparison.png
├── qa_screenshots/
│   ├── m3c_modeE_work_f111.png
│   ├── m3c_modeE_lookback_f136.png
│   ├── m3c_modeC_work_f111.png
│   └── m3c_c01_blocked.png
├── replay/
│   ├── index.html
│   ├── m3c_engine.js
│   └── m3c_decode_worker.js
└── scripts/
    ├── step1_profile_c_baseline.py
    ├── step2_benchmark_m3c_full.py
    └── step3_freeze_m3c_handoff.py
```
