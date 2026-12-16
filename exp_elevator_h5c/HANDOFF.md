# 星火 04 · 实时 3D ｜ H5c 交接、真机 GPU 实测与复现手册 (`HANDOFF.md`)

> **目标分支**：`exp/elevator-h5c`（从 H5b `d45d812f1560c6340ba210ce20fc2dadc23fb935` 派生，仅新增 `exp_elevator_h5c/`）  
> **交接目录**：`exp_elevator_h5c/exchange/elevator_h5c_v1/`  
> **只读上游零拷贝原则**：未修改任何旧实验（`exp_elevator_h4` / `h4b` / `h4d` / `h5b`），且未向本分支拷贝任何上游 `.glb` / `.webp` / H4c / H5 / H6 二进制文件。

---

## 1. 两类入口严格区分（独立离线审片 vs 仓库根实时交互与真机基准）

### 1.1 独立离线审片入口（无需网络、无需恢复上游、干净目录直接打开）

将 `exp_elevator_h5c/exchange/elevator_h5c_v1/` 整体拷出到任意独立目录即可直接离线审片：
- **主审片页**：`exchange/elevator_h5c_v1/review_page.html`（含 4 组交互 A/B 卷帘滑块、4 张审片拼版、2 段无字 720p30 四尺度录屏、双口径基准表、四层坐标/加载账本与 3 步真机 GPU 复跑指引，零外链）。
- **完整性校验**（在 `exchange/elevator_h5c_v1/` 内运行）：
  ```bash
  sha256sum -c freeze.json.sha256
  ```
- **包含文件结构**：`review_page.html`、`boards/`（4 张拼版）、`clips/`（2 段无字 MP4 + `clip_manifest.json`）、`frames/`（关键实拍帧）、`reports/`（`REPORT.md`、`HANDOFF.md`、`h5c_gpu_coast_spec.json`、`h5c_inputs_audit.json`、`h5c_eval_report.json`、`h5c_gpu_bench_swiftshader.json`）、`freeze.json`（排除自身）与 `freeze.json.sha256`。

### 1.2 仓库根实时交互入口与 3 步真机硬件 GPU 基准收集流程

实时播放器通过 `exp_elevator_h5c/web/serve.py` 的 8 个只读挂载读取上游资产：
- 本分支历史树自带只读：`exp_elevator_h4/`、`exp_elevator_h4b/`、`exp_elevator_h4d/`、`exp_elevator_h5b/`
- 位于外部独立分支、须按只读方式提取（**不合并分支、不提交进本分支**）：
  - **H4c 单环**（`c73b071fcded3661580b9f635198a4b949b66d66`）
  - **H5 参考**（`f2287c4c03595564b7e9e4a31e2e83c40dddcf3d`）
  - **H6 海岸锚站**（`630eb63e81153818761e1b19c8844dd74c87fa14`）

#### 真机硬件 GPU 一键实测与回传（3 步以内完成）

```bash
# 第 1 步：在本地仓库根目录只读提取 H4c / H5 / H6 到仓库外目录（不污染 git 工作区）
git fetch origin exp/elevator-h4c exp/elevator-h5 exp/elevator-h6
mkdir -p ../upstream_refs/h4c_c73b071 ../upstream_refs/h5_f2287c4 ../upstream_refs/h6_630eb63
git archive c73b071fcded3661580b9f635198a4b949b66d66 exp_elevator_h4c | tar -x -C ../upstream_refs/h4c_c73b071
git archive f2287c4c03595564b7e9e4a31e2e83c40dddcf3d exp_elevator_h5 | tar -x -C ../upstream_refs/h5_f2287c4
git archive 630eb63e81153818761e1b19c8844dd74c87fa14 exp_elevator_h6 | tar -x -C ../upstream_refs/h6_630eb63

# 第 2 步：启动 H5c 8 挂载本地静态服务
python3 exp_elevator_h5c/web/serve.py --host 127.0.0.1 --port 8170
```

- **第 3 步（真机浏览器一键跑完并回传 JSON）**：
  - 在您的真实桌面/笔记本浏览器（建议 Chrome / Edge 桌面端，开启硬件加速，窗口保持前台）直接打开本地地址：  
    `http://127.0.0.1:8170/exp_elevator_h5c/web/index.html?bench=1`
  - 页面会自动识别真实硬件 GPU（右上徽章显示 **`HARDWARE GPU`** 与显卡型号）并串行跑完编译耗时、4 层 `rAF` 连续帧间隔（含 `EXT_disjoint_timer_query_webgl2`）、同步栅栏对比、渐进加载等待与峰值显存；完成后点击面板中的 **`Download Benchmark JSON`**，将下载的 `h5c_gpu_bench_hardware_gpu_*.json` 回传即可完成真机 GPU 口径收口。
  - **常规四层交互体验入口**：`http://127.0.0.1:8170/exp_elevator_h5c/web/index.html`（点击 Tier 1 地球赤道锚点光点或右侧 `0 · Coast Anchor` 进入海岸双镜；支持 `?delay_ms=900` 慢网验证与 `?delay_ms=900&ceHijack=1` 反例验证）。
  - **未修改的历史独立回退入口**：
    - H5b 三层基线：`http://127.0.0.1:8170/exp_elevator_h5b/web/index.html`
    - H4d 近环基线：`http://127.0.0.1:8170/exp_elevator_h4d/web/index.html`

---

## 2. 固定只读上游清单（7 个上游，58 项锁定校验）

| 上游目录 | 固定提交 SHA | 来源方式 | 锁定数量与核心用途 |
| :--- | :--- | :--- | :--- |
| `exp_elevator_h4/` | `d9bd17eeecd9cb7d17a48611d119a113ccb64d72` | 本分支树只读 | 12 项：母星贴图、笔触/UV 图、7 个核心 GLB + 2 个可选/反例 GLB |
| `exp_elevator_h4b/` | `cf17f76a196b02902dd302636d5f070f745d43f7` | 本分支树只读 | 5 项：十节规格、实例表、数学/加载/渲染器基线 |
| `exp_elevator_h4c/` | `c73b071fcded3661580b9f635198a4b949b66d66` | 外部只读提取 | 2 项：`coupling_ring_struct_B_1024.png` 与元数据；故障图强制 `HTTP 403` |
| `exp_elevator_h4d/` | `e248d8eeb1046095da2cfc28f8657a604e52fd97` | 本分支树只读 | 8 项：H4d 规格、近环渲染器、未改回退入口 `web/index.html` 与 `freeze.json` |
| `exp_elevator_h5/` | `f2287c4c03595564b7e9e4a31e2e83c40dddcf3d` | 外部只读提取 | 11 项：轨道规格、连续性审计、双精度球面脚本与参考帧 |
| `exp_elevator_h5b/` | `d45d812f1560c6340ba210ce20fc2dadc23fb935` | 本分支父提交只读 | 11 项：三层玩家父类 `h5b_orbit_player.js`、球面着色器、未改回退入口与 `freeze.json` |
| `exp_elevator_h6/` | `630eb63e81153818761e1b19c8844dd74c87fa14` | 外部只读提取 | 9 项：海岸锚站规格、`ERRATA_H5.md`、UV 审计与两张 720p 无字占位成片（可替换 H6b） |

---

## 3. 未来 H6b 精修海岸资产零代码替换接口

Tier 0 海岸锚站当前挂接 H6 工程布局占位稿（`asset_pack_id: "h6_coast_anchor_v1_placeholder"`）。待 05 线完成 H6b 精修后，有两种无缝替换方式：
1. **配置替换**：在 `exp_elevator_h5c/h5c_gpu_coast_spec.json` 的 `coast_asset_pack` 字段中更新 `asset_pack_id`、`asset_pack_grade` 与 `shots.{coast_establishing,coast_waterline_upward}.{url,bytes,sha256}`；
2. **运行时热替换**：调用 `window.__ELEVATOR_H5C__.player.setCoastAssetPack(newPack)`，自动校验新图 SHA-256 并安全更新纹理缓存（本轮已通过自动化单测验证 `MAE = 0.000`）。

---

## 4. 全链路自动化复现命令（软件基线环境）

```bash
# 1. 校验 58 项锁定上游、零二进制复制、H6 坐标契约、float64 投影与 8 挂载 serve.py
python3 exp_elevator_h5c/tools/verify_h5c_inputs.py

# 2. 运行四层交互压力 QA 与独享 CPU 的 ?bench=1 双口径基准
python3 exp_elevator_h5c/tools/run_h5c_eval.py --phase checks
python3 exp_elevator_h5c/tools/run_h5c_eval.py --phase bench

# 3. 录制 2 段无字 720p30 四尺度 WebGL2 MP4 并执行独立 PyAV 解码审计
python3 exp_elevator_h5c/tools/capture_h5c_clips.py --clip all

# 4. 生成 4 张审片拼版、离线 review_page.html、freeze.json(.sha256) 并执行干净目录隔离核验
python3 exp_elevator_h5c/tools/build_h5c_boards_and_freeze.py --verify-clean-dir
```
