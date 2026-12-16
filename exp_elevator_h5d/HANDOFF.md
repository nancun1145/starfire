# 星火 04 · 实时 3D ｜ H5d 交接、零拷贝只读恢复与复现手册 (`HANDOFF.md`)

> **目标分支**：`exp/elevator-h5d`（从 H5c `a95d3435731c244cb71cd131955d0814a80cb621` 派生，仅新增 `exp_elevator_h5d/`）  
> **交接目录**：`exp_elevator_h5d/exchange/elevator_h5d_v1/`  
> **只读上游零拷贝原则**：未修改任何旧实验（`exp_elevator_h4` / `h4b` / `h4d` / `h5b` / `h5c`），且严禁向本分支拷贝任何上游 `.glb` / `.webp` / H4c / H5 / H6 / **H6b 大图 PNG** 或 **RTX 3050 原始 JSON** 文件。

---

## 1. 两类入口严格区分（独立离线审片 vs 仓库根实时交互与真机对比）

### 1.1 独立离线审片入口（无需网络、无需恢复上游、干净目录直接打开）

将 `exp_elevator_h5d/exchange/elevator_h5d_v1/` 整体拷出到任意独立目录即可直接离线审片（已通过独立临时目录 `file://` 无报错核验）：
- **主审片页**：`exchange/elevator_h5d_v1/review_page.html`（内置 4 组交互 A/B 卷帘滑块：H6b C vs B 档、基线 18.5 m vs +8.0 m 升位、`seg_5` 陶瓷 vs 赭金、900 ms 慢网留帧 vs 落帧；4 张高分辨率拼版；2 段无字 720p30 四尺度与跨层状态同步 MP4；RTX 3050 独显 vs SwiftShader 7 场景并排表；Tier 2 首次进入四段拆解与冷编译优化预案；零外链）。
- **完整性校验**（在 `exchange/elevator_h5d_v1/` 目录内运行）：
  ```bash
  sha256sum -c freeze.json.sha256
  ```
- **交接包文件结构**：
  - `review_page.html`
  - `boards/`（4 张暗色审片拼版 PNG）
  - `clips/`（2 段无字 720p30 WebGL2 MP4 + `clip_manifest.json`）
  - `frames/`（关键实拍帧：无字 Tier 0 海岸截图以紧凑 JPEG 存证以规避 H6b 原图拷贝；3D 与交互 HUD 截图以无损 PNG 存证）
  - `reports/`（`REPORT.md`、`HANDOFF.md`、`h5d_coast_sync_spec.json`、`h5d_inputs_audit.json`、`h5d_eval_report.json`、`h5d_gpu_bench_swiftshader.json`、`h5d_bench_comparison_rtx3050_vs_swiftshader.json`）
  - `freeze.json`（清单排除自身）与 `freeze.json.sha256`

### 1.2 仓库根实时交互入口与 3 步真机 GPU 并排对比流程

实时播放器通过 `exp_elevator_h5d/web/serve.py` 的 **10 个只读挂载**读取全部上游资产：
- 本分支历史树自带只读（5 组）：`exp_elevator_h4/`、`exp_elevator_h4b/`、`exp_elevator_h4d/`、`exp_elevator_h5b/`、`exp_elevator_h5c/`
- 外部独立分支只读提取（5 组，**不合并分支、不提交进本分支**）：
  - **H4c 单环**（`c73b071fcded3661580b9f635198a4b949b66d66`）
  - **H5 参考**（`f2287c4c03595564b7e9e4a31e2e83c40dddcf3d`）
  - **H6 海岸占位对照**（`630eb63e81153818761e1b19c8844dd74c87fa14`）
  - **H6b Style E 精修海岸双档 + `+8.0 m` + 1080p**（`3fce90cf9d2f3808a019e871b4387d2a8e50a96b`）
  - **RTX 3050 真机 GPU 原始存档**（`3532398ad996a6e9dfdecb7f10f42e7e4b6af09d`）

#### 本地启动与 3 步真机基准 / RTX 3050 并排对比

```bash
# 第 1 步：在本地仓库根目录只读提取 5 组外部上游到仓库外 ../upstream_refs/（不污染 git 工作区）
git fetch origin exp/elevator-h4c exp/elevator-h5 exp/elevator-h6 exp/elevator-h6b exp/gpu-bench-hw-rtx3050
mkdir -p ../upstream_refs/h4c_c73b071 ../upstream_refs/h5_f2287c4 ../upstream_refs/h6_630eb63 ../upstream_refs/h6b_3fce90c ../upstream_refs/hw_bench_3532398
git archive c73b071fcded3661580b9f635198a4b949b66d66 exp_elevator_h4c | tar -x -C ../upstream_refs/h4c_c73b071
git archive f2287c4c03595564b7e9e4a31e2e83c40dddcf3d exp_elevator_h5  | tar -x -C ../upstream_refs/h5_f2287c4
git archive 630eb63e81153818761e1b19c8844dd74c87fa14 exp_elevator_h6  | tar -x -C ../upstream_refs/h6_630eb63
git archive 3fce90cf9d2f3808a019e871b4387d2a8e50a96b exp_elevator_h6b | tar -x -C ../upstream_refs/h6b_3fce90c
git archive 3532398ad996a6e9dfdecb7f10f42e7e4b6af09d exp_gpu_bench_hw | tar -x -C ../upstream_refs/hw_bench_3532398

# 第 2 步：启动 H5d 10 挂载本地静态服务（默认自动发现 ../upstream_refs/，端口 8180）
python3 exp_elevator_h5d/web/serve.py --host 127.0.0.1 --port 8180
```

- **第 3 步（浏览器打开交互体验 / 一键真机基准与对比）**：
  - **常规四层交互与跨层设施同步体验**：`http://127.0.0.1:8180/exp_elevator_h5d/web/index.html`
    - 在 Tier 1 点击赤道锚点光点进入 **Tier 0 H6b Style E C 档 720p**；可在右侧 HUD 一键切换 **C 档 ↔ B 档**、Shot 1 / Shot 2、Shot 1 基准按需勾选 **1080p 英雄清版**（取消勾选即时释放纹理句柄）；
    - 在任意层切换 **`facilityBuildState`**（`基准 18.5 m` ↔ `升位 +8.0 m (26.5 m)`；`骨白陶瓷` ↔ `seg_5 赭金升级`），往返四层实时可见且绝不重置 `trip_h4b_seg0_to_seg1_local56m`；
    - 支持 `?delay_ms=900` 慢网原子留帧验证与 `?delay_ms=900&ceHijack=1` 迟到变体反例 **`CE-H5D-1`** 验证。
  - **一键真机 GPU 基准 + 自动加载 RTX 3050 存档并排对比**：
    - `http://127.0.0.1:8180/exp_elevator_h5d/web/index.html?bench=1&compareRtx3050=1`
    - 也可先打开 `?bench=1` 跑完本机基准并点击 `Download Benchmark JSON` 导出（保持 `schemaVersion: "h5c_gpu_bench_report_v1"` 向前兼容，附带 `h5dDiagnostics`），再点击 `Load RTX 3050 Laptop Archive` 或 `Import Real-Device JSON` 导入任意真机 JSON 做 7 场景并排对比（含防伪造/损坏 schema 校验）。
  - **未修改的历史独立回退入口（均经 `HTTP 200` 核验）**：
    - H5c 四层基线：`http://127.0.0.1:8180/exp_elevator_h5c/web/index.html`
    - H5b 三层基线：`http://127.0.0.1:8180/exp_elevator_h5b/web/index.html`
    - H4d 近环基线：`http://127.0.0.1:8180/exp_elevator_h4d/web/index.html`

---

## 2. 固定只读上游清单（10 组上游，87 项锁定校验）

| 上游目录 | 固定提交 SHA | 来源方式 | 锁定数量与核心用途 |
| :--- | :--- | :--- | :--- |
| `exp_elevator_h4/` | `d9bd17eeecd9cb7d17a48611d119a113ccb64d72` | 本分支树只读 | 12 项：母星贴图、笔触/UV 图、7 核心 GLB + `cladding_ochre_service_v1.glb` + 反例 GLB |
| `exp_elevator_h4b/` | `cf17f76a196b02902dd302636d5f070f745d43f7` | 本分支树只读 | 5 项：十节规格、实例表、数学/加载/渲染器基线 |
| `exp_elevator_h4c/` | `c73b071fcded3661580b9f635198a4b949b66d66` | 外部只读提取 | 2 项：`coupling_ring_struct_B_1024.png` 与元数据；故障图强制 `HTTP 403` |
| `exp_elevator_h4d/` | `e248d8eeb1046095da2cfc28f8657a604e52fd97` | 本分支树只读 | 8 项：H4d 规格、近环渲染器、未改回退入口 `web/index.html` 与 `freeze.json` |
| `exp_elevator_h5/` | `f2287c4c03595564b7e9e4a31e2e83c40dddcf3d` | 外部只读提取 | 11 项：轨道规格、连续性审计、双精度球面脚本与参考帧 |
| `exp_elevator_h5b/` | `d45d812f1560c6340ba210ce20fc2dadc23fb935` | 本分支树只读 | 11 项：三层父类 `h5b_orbit_player.js`、球面着色器、未改回退入口与 `freeze.json` |
| `exp_elevator_h5c/` | `a95d3435731c244cb71cd131955d0814a80cb621` | 本分支父提交只读 | 11 项：四层父类 `H5cOrbitCoastPlayer`、`coast_plate_h5c.frag.glsl`、`h5c_gpu_bench.js`、未改回退入口与 `freeze.json` |
| `exp_elevator_h6/` | `630eb63e81153818761e1b19c8844dd74c87fa14` | 外部只读提取 | 9 项：海岸锚站规格、`ERRATA_H5.md`、UV 审计与旧 720p 占位成片（保留对照） |
| `exp_elevator_h6b/` | `3fce90cf9d2f3808a019e871b4387d2a8e50a96b` | 外部只读提取 | 15 项：H6b 报告/交接/规格/审计/`freeze.json` 与 **10 张锁定无字成片（C/B 档 × 镜 1/镜 2 × 720p/1080p/+8.0 m）** |
| `exp_gpu_bench_hw/` | `3532398ad996a6e9dfdecb7f10f42e7e4b6af09d` | 外部只读提取 | 3 项：真实 **RTX 3050 Laptop GPU** 原始 JSON（`76,412 B`，SHA-256 `f98774729d9025eb4af580ae5e7fcd2fda45119cbe50169db81e4a627c415694`）、`REPORT.md` 与 `SHA256SUMS.txt` |

---

## 3. 跨四尺度设施同步与防伪造对比接口速查

- **运行时调试句柄**：`window.__ELEVATOR_H5D__`
  - `player.setFacilityBuildState({ coastDeckState, orbitCladdingState })`：统一跨四层同步海岸维护甲板（`base_18_5m` / `upgraded_26_5m`）与轨道包壳（`default_ceramic` / `seg5_ochre_upgrade`）；Tier 0/1 切换 `orbitCladdingState` 延迟至首次进入 Tier 2/3 再下载 `cladding_ochre_service_v1.glb`（保证 Tier 0/1 轨道 GLB 恒为 `0 B`）。
  - `player.setCoastQualityTier('C' | 'B')` / `player.setHero1080pEnabled(true | false)`：零拷贝热切 H6b 双档；取消勾选 1080p 立即 `gl.deleteTexture` 归还纹理句柄。
  - `player.getTier2Breakdown()` / `player.getParallelShaderCompileInfo()`：非侵入式读取首次进入 Tier 2 四段拆解耗时与 `KHR_parallel_shader_compile` 扩展状态。
  - `window.H5dBenchCompare.validateBenchReport(raw)` / `compareReports(base, imported)`：严格校验 `h5c_gpu_bench_report_v1` schema、7 场景完整性、正值范围与防伪造软件后端冒充硬件门禁。

---

## 4. 全链路自动化复现命令（软件基线环境）

```bash
# 1. 校验 10 组上游 87 项锁定输入、10 张 H6b PNG、RTX 3050 JSON、零复制与 10 挂载 serve.py
python3 exp_elevator_h5d/tools/verify_h5d_inputs.py

# 2. 运行跨四层交互/同步/慢网/防伪造 QA（5 组）与独享 CPU 的 ?bench=1 + RTX 3050 实时对比
python3 exp_elevator_h5d/tools/run_h5d_eval.py --phase checks
python3 exp_elevator_h5d/tools/run_h5d_eval.py --phase bench

# 3. 录制 2 段无字 720p30 H6b 四尺度与跨层状态同步 WebGL2 MP4 并执行独立 PyAV 解码审计
python3 exp_elevator_h5d/tools/capture_h5d_clips.py --clip all

# 4. 生成 4 张审片拼版、离线 review_page.html、freeze.json(.sha256) 并执行干净目录隔离核验
python3 exp_elevator_h5d/tools/build_h5d_boards_and_freeze.py --verify-clean-dir
```
