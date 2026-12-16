# 星火 04 · 实时 3D ｜ H5e 交接、12 组上游只读恢复与复现手册 (`HANDOFF.md`)

> **目标分支**：`exp/elevator-h5e`（从 H5d `c8627d99ee2c82716bdfc4f3986271e91c6f7755` 派生，仅新增 `exp_elevator_h5e/`）  
> **交接目录**：`exp_elevator_h5e/exchange/elevator_h5e_v1/`  
> **只读上游零拷贝原则**：未修改任何旧实验目录（`exp_elevator_h4` / `h4b` / `h4d` / `h5b` / `h5c` / `h5d`），且严禁向本分支拷贝任何上游 `.glb` / `.webp` / H4c / H5 / H6 / **H6b 大图 PNG** / **RTX 3050 原始 JSON** 或 **H7 PNG 序列与 MP4**。

---

## 1. 两类入口严格区分（独立离线审片 vs 仓库根实时交互与真机验证）

### 1.1 独立离线审片入口（无需网络、无需恢复上游、干净目录直接打开）

将 `exp_elevator_h5e/exchange/elevator_h5e_v1/` 整体拷出到任意独立干净目录即可直接离线审片（已通过独立临时目录 `file://` 无报错核验）：
- **主审片页**：`exchange/elevator_h5e_v1/review_page.html`
  - 4 组交互 A/B 卷帘滑块（H7 `f042` 动态层 ON vs OFF `0 LSB` 还原、Shot 1 `f042` 叠 C 档 vs 叠 B 档、`f000` 停泊 vs `f056` 高空爬升、Tier 3 穿环中途往返 Before vs After `diff = 0`）；
  - 1 段无字 720p30 海岸发射→近地穿环连续接力 MP4（`h5e_coast_launch_to_ring_relay_720p30.mp4`，`150` 帧 / `5.000 s`）；
  - 4 张暗色高分辨率审片拼版（H5d vs H5e 冷启/Worker 拆解、H7 发射六关键帧与 `0 LSB` 保真、交互 HUD/`+8.0 m` 安全拦截与三轮零泄漏、RTX 3050 vs SwiftShader 七场景与 4 组回退审计）；
  - 完整结构化报告、17 张实拍帧灯箱画廊与 6 组外部只读上游 `git archive` 恢复命令，零 CDN 外链。
- **完整性校验**（在 `exchange/elevator_h5e_v1/` 目录内运行）：
  ```bash
  sha256sum -c freeze.json.sha256
  ```
- **交接包文件结构**：`review_page.html`、`boards/`（4 张拼版）、`clips/`（1 段无字 MP4 + `clip_manifest.json`）、`frames/`（17 张实拍帧：无字 Tier 0 海岸与发射帧采用紧凑 JPEG 存证以杜绝拷贝 H6b/H7 原图 PNG；3D 与 HUD 采用无损 PNG）、`reports/`（`REPORT.md`、`HANDOFF.md`、`h5e_coldstart_launch_spec.json`、`h5e_inputs_audit.json`、`h5e_eval_report.json`、`h5e_coldstart_h5d_vs_h5e_comparison.json`、`h5e_gpu_bench_swiftshader.json`、`h5e_bench_comparison_rtx3050_vs_swiftshader.json`）、`freeze.json`（排除自身）与 `freeze.json.sha256`。

### 1.2 仓库根实时交互入口与 RTX 3050 真机一键复测流程

实时播放器通过 `exp_elevator_h5e/web/serve.py` 的 **13 个挂载点（本目录 + 12 组只读上游）**读取全部上游资产：
- 本分支历史树自带只读（6 组）：`exp_elevator_h4/`、`exp_elevator_h4b/`、`exp_elevator_h4d/`、`exp_elevator_h5b/`、`exp_elevator_h5c/`、`exp_elevator_h5d/`
- 外部独立分支只读提取（6 组，**不合并分支、不提交进本分支**）：
  - **H4c 单环**（`c73b071fcded3661580b9f635198a4b949b66d66`）
  - **H5 参考**（`f2287c4c03595564b7e9e4a31e2e83c40dddcf3d`）
  - **H6 海岸占位对照**（`630eb63e81153818761e1b19c8844dd74c87fa14`）
  - **H6b Style E 精修海岸双档 + `+8.0 m` + 1080p**（`3fce90cf9d2f3808a019e871b4387d2a8e50a96b`）
  - **RTX 3050 真机 GPU 原始存档**（`3532398ad996a6e9dfdecb7f10f42e7e4b6af09d`）
  - **H7 海岸攀爬器 4 秒紧 ROI 动态发射层（新增第 11 组只读上游）**（`587c8df6a4baff3595868e462d60ae3bd49516cf`）

#### 本地 3 步启动与 RTX 3050 真机 D3D11 冷启优化实测

```bash
# 第 1 步：在本地仓库根目录只读提取 6 组外部上游到仓库外 ../upstream_refs/（不污染 git 工作区）
git fetch origin exp/elevator-h4c exp/elevator-h5 exp/elevator-h6 exp/elevator-h6b exp/gpu-bench-hw-rtx3050 exp/elevator-h7
mkdir -p ../upstream_refs/h4c_c73b071 ../upstream_refs/h5_f2287c4 ../upstream_refs/h6_630eb63 ../upstream_refs/h6b_3fce90c ../upstream_refs/hw_bench_3532398 ../upstream_refs/h7_587c8df
git archive c73b071fcded3661580b9f635198a4b949b66d66 exp_elevator_h4c | tar -x -C ../upstream_refs/h4c_c73b071
git archive f2287c4c03595564b7e9e4a31e2e83c40dddcf3d exp_elevator_h5  | tar -x -C ../upstream_refs/h5_f2287c4
git archive 630eb63e81153818761e1b19c8844dd74c87fa14 exp_elevator_h6  | tar -x -C ../upstream_refs/h6_630eb63
git archive 3fce90cf9d2f3808a019e871b4387d2a8e50a96b exp_elevator_h6b | tar -x -C ../upstream_refs/h6b_3fce90c
git archive 3532398ad996a6e9dfdecb7f10f42e7e4b6af09d exp_gpu_bench_hw | tar -x -C ../upstream_refs/hw_bench_3532398
git archive 587c8df6a4baff3595868e462d60ae3bd49516cf exp_elevator_h7  | tar -x -C ../upstream_refs/h7_587c8df

# 第 2 步：启动 H5e 13 挂载本地静态服务（默认自动发现 ../upstream_refs/，端口 8190，带正确 JS Worker MIME）
python3 exp_elevator_h5e/web/serve.py --host 127.0.0.1 --port 8190
```

- **第 3 步（浏览器交互体验与真机冷启一键验证）**：
  - **常规四层实时播放器 + H7 海岸发射**：`http://127.0.0.1:8190/exp_elevator_h5e/web/index.html`
    - 点击 Tier 1 赤道锚点进入 Tier 0 H6b C 档 720p（此时 H7 下载严格 `0 B`）；
    - 点击右侧 HUD **`发射攀爬器 (4.0s @ 24fps)`** 按需拉取当前镜号紧 ROI 动态层（镜 1 `624,458 B` / 镜 2 `1,005,077 B`），支持 C/B 档无缝叠加、动态层 ON/OFF（关闭即时释放 `<=3` 张动态纹理并 `0 LSB` 还原）、6 关键帧直达（`f000/f015/f036/f042/f056/f075`）与一键 **`跟随至 Tier 3 穿环`**；
    - 当 `coastDeckState = "upgraded_26_5m"`（平台升位 `+8.0 m`）时自动触发安全拦截提示并提供一键 **`切回基准 18.5 m 并发射`**，严禁错叠基线阴影；
    - 调试参数：`?worker=0`（强制回退主线程 GLB 解析对照）、`?legacyPlanetShader=1`（切换 H5b 原行星着色器对照）、`?delay_ms=900`（慢网留帧验证）。
  - **RTX 3050 真机一键复测 D3D11 冷启优化并导出兼容 JSON**：
    - `http://127.0.0.1:8190/exp_elevator_h5e/web/index.html?bench=1&compareRtx3050=1`
    - 导出 JSON 保持 `schemaVersion: "h5c_gpu_bench_report_v1"` 向前兼容，并附带 `h5dDiagnostics` 与 `h5eOptimizations`（可直接核验真机 D3D11 下 `planet_orbit_h5e` 冷编译耗时、`KHR_parallel_shader_compile` 空闲预热实测值与 6 核/12 线程 Web Worker Tier 2 降幅）。
  - **未修改的 4 组历史独立回退入口（均经 `HTTP 200` 核验）**：
    - H5d 四层同步基线：`http://127.0.0.1:8190/exp_elevator_h5d/web/index.html`
    - H5c 四层海岸基线：`http://127.0.0.1:8190/exp_elevator_h5c/web/index.html`
    - H5b 三层轨道基线：`http://127.0.0.1:8190/exp_elevator_h5b/web/index.html`
    - H4d 近环基线：`http://127.0.0.1:8190/exp_elevator_h4d/web/index.html`

---

## 2. 固定只读上游清单（12 组上游，127 项锁定校验 + 267 张 H7 ROI PNG）

| 上游目录 | 固定提交 SHA | 来源方式 | 锁定数量与核心用途 |
| :--- | :--- | :--- | :--- |
| `exp_elevator_h4/` | `d9bd17eeecd9cb7d17a48611d119a113ccb64d72` | 本分支树只读 | 12 项：母星贴图、笔触/UV 图、7 核心 GLB + 赭金包壳 + 反例 GLB |
| `exp_elevator_h4b/` | `cf17f76a196b02902dd302636d5f070f745d43f7` | 本分支树只读 | 5 项：十节规格、实例表、数学/加载/渲染器基线 |
| `exp_elevator_h4c/` | `c73b071fcded3661580b9f635198a4b949b66d66` | 外部只读提取 | 2 项：`coupling_ring_struct_B_1024.png` 与元数据；故障图 `HTTP 403` |
| `exp_elevator_h4d/` | `e248d8eeb1046095da2cfc28f8657a604e52fd97` | 本分支树只读 | 8 项：H4d 规格、近环渲染器、未改回退入口与 `freeze.json` |
| `exp_elevator_h5/` | `f2287c4c03595564b7e9e4a31e2e83c40dddcf3d` | 外部只读提取 | 11 项：轨道规格、连续性审计、双精度球面脚本与参考帧 |
| `exp_elevator_h5b/` | `d45d812f1560c6340ba210ce20fc2dadc23fb935` | 本分支树只读 | 11 项：三层父类 `h5b_orbit_player.js`、原行星着色器、未改回退入口 |
| `exp_elevator_h5c/` | `a95d3435731c244cb71cd131955d0814a80cb621` | 本分支树只读 | 11 项：四层父类 `H5cOrbitCoastPlayer`、海岸着色器、`h5c_gpu_bench.js` |
| `exp_elevator_h5d/` | `c8627d99ee2c82716bdfc4f3986271e91c6f7755` | 本分支父提交只读 | 13 项：H5d 父类、H5d 对比引擎、规格、未改回退入口与同机对照基线 |
| `exp_elevator_h6/` | `630eb63e81153818761e1b19c8844dd74c87fa14` | 外部只读提取 | 9 项：海岸锚站规格、`ERRATA_H5.md`、UV 审计与旧占位参考 |
| `exp_elevator_h6b/` | `3fce90cf9d2f3808a019e871b4387d2a8e50a96b` | 外部只读提取 | 15 项：H6b 报告/交接/规格/`freeze.json` 与 10 张锁定无字海岸成片 |
| `exp_gpu_bench_hw/` | `3532398ad996a6e9dfdecb7f10f42e7e4b6af09d` | 外部只读提取 | 3 项：真实 RTX 3050 Laptop GPU 原始 JSON（`76,412 B`）、报告与校验和 |
| `exp_elevator_h7/` | `587c8df6a4baff3595868e462d60ae3bd49516cf` | 外部只读提取 | 27 项锁定文档/清单/参考帧 + **全部 267 张紧 ROI PNG（镜 1 160 张 `624,458 B` / 镜 2 107 张 `1,005,077 B`）** |

---

## 3. 全链路自动化复现命令（软件基线环境）

```bash
# 1. 校验 12 组上游 127 项锁定输入、267 张 H7 ROI PNG 字节与 IHDR、零复制与 13 挂载 serve.py
python3 exp_elevator_h5e/tools/verify_h5e_inputs.py

# 2. 运行 H5d vs H5e 同机冷启/Worker 拆解、H7 六关键帧 0 LSB 与升位拦截、3 轮零泄漏与 4 回退 QA
python3 exp_elevator_h5e/tools/run_h5e_eval.py --phase checks

# 3. 独享 CPU 运行 ?bench=1 基准 + RTX 3050 实时对比（保持 h5c_gpu_bench_report_v1 兼容）
python3 exp_elevator_h5e/tools/run_h5e_eval.py --phase bench

# 4. 录制无字 720p30 海岸发射 -> 近地穿环接力 MP4（150 帧 / 5.000 s）并执行 PyAV 独立解码审计
python3 exp_elevator_h5e/tools/capture_h5e_clips.py --clip all

# 5. 生成 4 张审片拼版、离线 review_page.html、freeze.json(.sha256) 并执行干净目录隔离核验
python3 exp_elevator_h5e/tools/build_h5e_boards_and_freeze.py --verify-clean-dir
```
