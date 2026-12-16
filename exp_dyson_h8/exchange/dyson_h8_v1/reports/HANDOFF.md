# 星火 04 · H8 戴森群扇区增量实例化与远景分级替代交接手册（HANDOFF）

> **交接目录**：`exp_dyson_h8/exchange/dyson_h8_v1/`
> **独立分支**：`exp/dyson-h8`（派生自 `exp/elevator-h5e` 提交 `7ef1871c059fd322dd755de389cd9bfd98ae966e`，仅新增 `exp_dyson_h8/`，不改动任何旧实验目录）
> **零跨分支提取声明**：H8 所需的 11 个只读上游文件（H4 笔触贴图、H5c/H5d/H5e 公共基准与并行编译脚本、H5e 回退页）均已直接位于仓库树内，且不依赖 05 线 `H8b` 进度。

---

## 一、审片与运行入口（区分独立离线审片 vs 仓库实时运行）

### 1.1 独立离线审片（无需仓库、无需 HTTP 服务、任意干净目录双击即看）
- **入口文件**：`exp_dyson_h8/exchange/dyson_h8_v1/review_page.html`（零外部 CDN、纯本地相对路径）
- **内含离线审片材料**：
  - `boards/`：4 张暗底中文审片展板（3 视角与 512/2,048/8,192 扩建板、单扇区 `gl.bufferSubData` 建造与涂装切换板、远景 `LOD 2` vs 全几何及 24 帧 `CE-H8-1` 闪烁反例板、双口径 GPU 基准/3 轮零泄漏与 HUD 总览板）；
  - `clips/h8_dyson_sector_expand_and_orbit_720p30.mp4`：1 段无字 720p30 4.0 s 戴森群扩建与公转录屏（`120` 帧、`8,851,563 B`、`+faststart`、PyAV `libx264` CRF 18）；
  - `frames/`：14 张无损 1280×720 PNG（含交互式 A/B 卷帘对比所需的全套成对原帧与 4 张 HUD 界面帧）；
  - `reports/`：`REPORT.md`、`HANDOFF.md`、`h8_dyson_sector_spec.json`、`h8_inputs_audit.json`、`h8_eval_report.json`、`h8_gpu_bench_swiftshader.json`、`h8_shimmer_temporal_audit.json`、`clip_manifest.json`；
  - `freeze.json` + `freeze.json.sha256`：自排除完整性清单，可在任意干净目录运行 `sha256sum -c freeze.json.sha256` 核验。

### 1.2 仓库根实时 WebGL2 交互播放器与真机 `?bench=1` 导测入口
在检出 `exp/dyson-h8` 的仓库根目录运行本地静态服务（自动只读挂载 `/exp_elevator_{h4,h5c,h5d,h5e}/*` 并拦截禁用故障图 HTTP 403）：
```bash
python3 exp_dyson_h8/web/serve.py --port 8200
```
随后在本地浏览器打开：
- **实时交互审片页**：`http://localhost:8200/exp_dyson_h8/web/index.html`
- **真机 GPU 双口径基准模式（建议在 RTX 3050 / iGPU / Apple Silicon 上跑一遍补齐真机数据）**：
  `http://localhost:8200/exp_dyson_h8/web/index.html?bench=1`
  - 跑完后点击右侧面板 **“下载 JSON”** 即可导出与 `h5c_gpu_bench_report_v1` 兼容的真机实测报告（自动标注 `backendClass = "hardware_gpu"` 与 `realHardwareGpuTested = true`）。
- **无损回退入口（H5e 太空电梯四尺度播放器）**：`http://localhost:8200/exp_elevator_h5e/web/index.html`（页面顶栏亦提供一键跳转链接）。

---

## 二、核心结论与关键指标速查

- **硬门禁全通**：输入审计 `5/5` PASS，自动化 QA 门禁 `14/14` PASS，无字 MP4 录制与解码校验全 PASS，3 轮往返 GPU 句柄恒定 `19 -> 19 -> 19`，6 会话 `disposeAndVerify()` 残余句柄与活动 RAF 严格归零（`zeroLeak = true`）。
- **Draw Calls / 采样器预算**：`S1 (512)` / `S2 (2,048)` / `S3 (8,192)` 全规模全视角实测 `Draw Calls = 3–4`（硬门禁 `<= 8`），`maxTextureUnitsUsed = 1`（硬门禁 `<= 16`）。
- **单扇区局域 `gl.bufferSubData`**：单块预分配 `393,216 B` 紧凑两带 VBO 永不重建；改 S1/S2 单扇区仅传 `24,576 B`（`6.25%`，1 次调用，p50 `0.050 ms`），改 S3 单扇区仅传 `32,784 B`（`8.34%`，2 次调用，p50 `0.100 ms`），其余 11 扇区改动 **`0 B`**；`CE-H8-2` 泄漏守卫已验证可自动检出非法重建。
- **远景 `LOD 2` 替代收益（View A 8,192）**：戴森群三角缩减 **`853.33×`**（`1,638,400 -> 1,920`，整场 `793.87×`），SwiftShader 方法 B 同步提速 **`14.30×`**（`4,457.4 ms -> 311.8 ms`，`-93.0%`），720p 宏观 `32×18` MAE 仅 **`3.027 / 255`（`1.19%`）**；24 帧连续旋转高频拉普拉斯闪烁 RMS 相比反例 `CE-H8-1`（`LOD OFF + AA OFF`）降低 **`20.055×`**（`116.6191 -> 5.8149`），`>20` 阶跳变像素率降低 **`34.706×`**（`30.85% -> 0.89%`）。

---

## 三、可编辑源与目录索引

| 路径 | 用途 |
|---|---|
| `exp_dyson_h8/h8_dyson_sector_spec.json` | 共享星系坐标、12 扇区两带 VBO 分片、Style E 配色、3 视角与反例机器可读契约 |
| `exp_dyson_h8/web/index.html` | 中文交互式 WebGL2 播放器与 `?bench=1` 真机基准页 |
| `exp_dyson_h8/web/js/dyson_h8_math.js` | 12 扇区轨道力学、紧凑两带 VBO 打包、单扇区字节切片与 3 视角预设（UMD） |
| `exp_dyson_h8/web/js/dyson_h8_mesh.js` | 参数化 Style E 集热器 LOD 0 (`200` tri) / LOD 1 (`28` tri) / LOD 2 合并带壳 (`1,920` tri) 与暖金光束网格 |
| `exp_dyson_h8/web/js/dyson_h8_renderer.js` | WebGL2 渲染器（单 VBO 局域 `gl.bufferSubData`、`navigationToken` 防抢镜、`H5eParallelCompile`、`CE-H8-1/2` 钩子与 `disposeAndVerify()`） |
| `exp_dyson_h8/web/js/dyson_h8_bench.js` | 兼容 `h5c_gpu_bench_report_v1` 的 6 场景双口径基准与单扇区 `subData` 微基准 |
| `exp_dyson_h8/web/js/dyson_h8_app.js` | HUD 交互控制与 `window.__DYSON_H8__` 自动化桥接接口 |
| `exp_dyson_h8/web/shaders/*.glsl` | 7 个 GLSL ES 3.00 着色器（恒星日面写深、LOD 0/1 实例化 Style E 三阶着彩、LOD 2 4 轨透光解析带壳、暖金工业光束） |
| `exp_dyson_h8/web/serve.py` | 端口 `8200` 多挂载只读静态服务（带 `?delay_ms=` 与禁用图 HTTP 403 守卫） |
| `exp_dyson_h8/tools/verify_h8_inputs.py` | 11 个树内固定输入哈希、VBO 分片数学、零复制与服务冒烟验证 |
| `exp_dyson_h8/tools/run_h8_eval.py` | 全量 14 门禁自动化评估、24 帧时域闪烁审计与独占 `?bench=1` 采集 |
| `exp_dyson_h8/tools/capture_h8_clips.py` | 无字 720p30 4.0 s MP4 录制（PyAV `libx264`）与独立解码核验 |
| `exp_dyson_h8/tools/build_h8_boards_and_freeze.py` | 4 张审片展板生成、离线审片包组装、`freeze.json` 冻结与干净目录无头核验 |

---

## 四、给下游联调与真机复测的注意事项

1. **诚实口径不可混淆**：本交接包中的所有帧耗均为 `software_swiftshader` 软件基线；MP4 校验中的 `133.89 fps` 为纯 CPU PyAV 视频解码速度，严禁写为渲染帧率。H8 在独立显卡（RTX 3050）、核显、Apple Silicon、移动 GPU 及非 Chromium 浏览器上的表现均为 **`未测`**，最终视觉定稿 **`待真人反馈`**。
2. **与 05 线 `H8b` 后续对接接口**：本实现已按 `h8_dyson_sector_spec.json` 严格锁定 `[0,0,0]` 恒星、`R_star = 1.0`、`R_swarm = 3.2`、`12 × 30°` 扇区经度与 Style E 6 色板；后续若替换参数化集热器原型为 05 线精模 GLB，仅需替换 `dyson_h8_mesh.js` 的 LOD 0/1 几何构建源，无需修改 `393,216 B` 实例化 VBO、单扇区 `gl.bufferSubData` 协议与 `LOD 2` 远景壳层管线。
3. **干净目录完整性核验命令**：
   ```bash
   (cd exp_dyson_h8/exchange/dyson_h8_v1 && sha256sum -c freeze.json.sha256)
   ```
