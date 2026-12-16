# 星火 04 · 实时 3D ｜ H5c 真机 GPU 基准与赤道地表锚点跳转预接 实验报告

> **实验代号**：`H5C_GPU_BENCH_AND_COAST_ANCHOR`（任务书 `04-H5c-GpuBenchAndCoast`）  
> **目标分支**：`exp/elevator-h5c`（派生自 H5b `d45d812f1560c6340ba210ce20fc2dadc23fb935`，仅新增 `exp_elevator_h5c/`）  
> **审片入口区分**：  
> - **独立离线审片包（无需恢复上游、干净目录直接打开）**：`exp_elevator_h5c/exchange/elevator_h5c_v1/review_page.html`  
> - **仓库根实时可操作入口与一键真机基准（需先只读恢复 H4c / H5 / H6 上游）**：在仓库根启动 `python3 exp_elevator_h5c/web/serve.py --port 8170` 后访问 `/exp_elevator_h5c/web/index.html`（或附加 `?bench=1` 一键自动跑完硬件 GPU 基准并导出 JSON；内置未修改的 H5b `/exp_elevator_h5b/web/index.html` 与 H4d `/exp_elevator_h4d/web/index.html` 独立回退链接）

---

## 1. 正常画幅结论、取舍与剩余风险（先看结论）

### 1.1 正常画幅（1280×720）核心结论

1. **在不修改原 H4d 与 H5b 的前提下，四尺度双向预接与一键真机 GPU 基准全部跑通并一次通过（Input Audit `9/9` + Eval/Bench `11/11` + Clips `2/2` 全 PASS）**：
   - 继承未修改的 `H5bOrbitPlayer`（及底层的 `ElevatorH4dRenderer` 十节、Mode C、`RingAuto 1.0×`），通过子类 `H5cOrbitCoastPlayer` 扩展出 **Tier 0 赤道海岸锚站（`anchor_eq_coast_01`）** 与 **四层双向跳转（`Tier 0 Coast` ↔ `Tier 1 Global` ↔ `Tier 2 Approach` ↔ `Tier 3 Local Ring`）**。
   - **全球赤道锚点直达与严格零轨道 GLB 隔离**：冷启 Tier 1 全球仍严格保持 **`141,356 B`**（`0` GLB、`0` H6 海岸图、`0` H4c 环图、`1` Draw）；在 Tier 1 全球画布的赤道针尖光点（float64 投影至 `[640.0, 508.8]`）点击即可直接跳入 **Tier 0 海岸建立镜（Shot 1）**，仅增量下载 **`+1,683,140 B`**（切至临水仰看镜 Shot 2 懒下载 **`+1,627,766 B`**），**轨道 GLB 下载增量恒为 `0 B`**（`livePrototypes = 0`，`ringStructLoaded = false`），且两张 H6 720p 无字成片经 WebGL2 全屏渲染后的 sRGB 保真度均达 **`MAE = 0.000`（`max_rgb_diff = 0`）**。
   - **跨四层设施身份、解耦运输时钟与慢网防护全部成立**：从 Tier 3 穿环中途（`localT = 4.60 s`）跳至 Tier 0 海岸再返回 Tier 3，暂停态像素 **`max_rgb_diff = 0`**，运行态时钟跨海岸访问连续推进（`4.60 → coast:5.02 → T3:5.02 s, y = +1.96 m`），始终维持同一设施 ID `sf_orbital_elevator_eq01`、同一任务 ID `trip_h4b_seg0_to_seg1_local56m` 与唯一攀爬器（`climber_body = 1`）。`900 ms` 慢网下 `T1→T0` 与 `T0→T3` 均原子停留在上一张正确画面（`max_rgb_diff = 0`，零黑帧）；快速往返由 `navigationToken` 拦截过时切换；关闭守卫时反例 **`CE-H5C-1`** 成功复现迟到抢镜并被自动捕获。
   - **三轮全四层往返零增长、零泄漏回收**：完整执行 3 轮 `T0(S1)→T0(S2)→T1→T2→T3→T0(S1)`（共 18 次跳转），新增下载 **`0 B`**，峰值与常驻句柄恒定 **`298 / 298`**（估算 VRAM `98,017,364 B ≈ 93.48 MiB`），调用 `disposeAndVerify()` 后全页句柄与 RAF 归零（**`298 → 0, zeroLeak = true`**）。
2. **一键真机 GPU 基准套件与自动口径识别已通过端到端实测**：
   - 通过 HUD 内置面板或 `?bench=1` URL 入口一键串行跑完并导出标准 JSON（`schemaVersion: "h5c_gpu_bench_report_v1"`）。
   - 自动采集 `WEBGL_debug_renderer_info`、UA、DPR、物理画布像素、逻辑核心数与 `EXT_disjoint_timer_query_webgl2` 支持状态，本机准确判定为 **`backendClass: "software_swiftshader"`（`realHardwareGpuTested: false`）**。
   - 同步提供 **方法 A（`raf_continuous` + 可选 `EXT_disjoint_timer_query_webgl2`）** 与 **方法 B（`readpixels_sync_h5b_matched` 严格 `1×1 gl.readPixels` 栅栏）** 双口径对照，揭示了无头 SwiftShader 下 `rAF` 异步入队导致 `16.7 ms` 假象与真实同步光栅化耗时（`Tier 0: 145.95 ms`、`Tier 1: 660.0 ms`、`Tier 2: 1268.0 ms`、`Tier 3 t=4.8 s RingOff 3082.3 ms vs RingAuto 3144.3 ms = +62.0 ms / +2.0%`）的本质区别，严防口径混淆。

### 1.2 保留与放弃的方案

| 维度 | 保留方案（本轮采用） | 放弃方案与理由 |
| :--- | :--- | :--- |
| **Tier 0 海岸资产接入** | 仅通过 `serve.py` 第 8 挂载点只读引用 H6 既有 720p 无字成片，由轻量 WebGL2 片元着色器 `coast_plate_h5c.frag.glsl` 1:1 sRGB 渲染，并定义可替换资产包接口 `coast_asset_pack` / `setCoastAssetPack()` 承接未来 H6b 精修稿 | 放弃拷贝 H6 大文件进本分支；放弃重画 H6 或在 WebGL2 中新建 3D 海岸场景（明确超出本轮范围且 05 线正并行精修画风）；绝不在海岸伪造 `842 km` 轨道站可见细节 |
| **四层空间衔接** | 保留清晰硬切协议（Tier 0 ↔ Tier 1 经全球赤道锚点直达；Tier 1→2→3 沿用 H5b 切点），在 `h5c_gpu_coast_spec.json` 完整对齐 H6 `ERRATA_H5.md` 与 `h6_anchor_uv_audit.json` | 放弃编造地表到轨道无切镜一镜到底；不改 `exp_elevator_h4d/` 或 `exp_elevator_h5b/` 任何一行代码 |
| **GPU 基准双口径** | 在同一 JSON 报告中严格分列 `frameIntervals_raf_continuous`（面向真机流畅度与 GPU Timer Query）与 `frameIntervals_readpixels_sync_h5b_matched`（对齐 H5b 同步栅栏软件基线），并强制绑定 `backendClass` 自动分类 | 放弃只测 `rAF`（会在无头 SwiftShader 上因命令队列缓冲误报 `60 FPS`）或把软件耗时/视频 PyAV 解码 FPS 混作硬件 GPU 帧率 |
| **Coast 异常回退** | 404 缺图或 SHA-256 失配时由 `coast_plate_h5c.frag.glsl` 切至程序化赤道天海占位底色（`uFallbackMode = 1`），`0` 崩溃、`0` 未捕获异常，恢复后自动回到 `ready` | 放弃缺图直接黑屏或阻断主播放器初始化 |

### 1.3 剩余风险与边界说明

1. **真实硬件 GPU 数据仍待真机补跑回传**：本云端 Linux VM 无物理 GPU（无 `/dev/dri`），因此本轮导出的 `deliverables/h5c_gpu_bench_swiftshader.json` 仅为 `software_swiftshader` 基线验证稿（`realHardwareGpuTested: false`）；真实独显/核显/Apple Silicon 的编译耗时、rAF 稳态 P95/P99 与 `EXT_disjoint_timer_query_webgl2` 实测数据须在真机浏览器按 [HANDOFF.md](./HANDOFF.md) 3 步流程一键跑完并回传 JSON。
2. **H6 海岸资产当前仍为占位验证稿**：`h6_coast_anchor_v1_placeholder` 定级为“工程布局与空间验证稿”；当 05 线完成 H6b 精修后，仅需替换 `coast_asset_pack` 配置（URL/bytes/SHA-256）或调用 `setCoastAssetPack()` 即可零代码热替换（本轮已通过 mock 替换测试验证）。
3. **无头 SwiftShader 下 `EXT_disjoint_timer_query_webgl2` 延迟就绪**：本机 SwiftShader 虽声明支持该扩展，但在 6 帧无同步 `rAF` 窗口内未刷出已完成查询（`availableCount: 0`）；真机硬件 GPU 下的实际 `gpuP50Ms / gpuP95Ms` 采集表现仍待真机验证。
4. **跨浏览器与真人审片未测**：本轮仅验证 Linux Headless Chromium；Firefox / Safari / Edge 及移动端触控交互**未测**，最终美术与交互体感**待真人反馈**。

---

## 2. 实测、推算、主观判断与未测项四分表

| 分类 | 内容与口径说明 |
| :--- | :--- |
| **【实测】** | • **输入与契约审计（9/9 PASS）**：7 个只读上游共 `58/58` 锁定文件字节与 SHA-256 校验通过；`0` 上游二进制复制；H6 UV `(0.50, 0.50)` / 太阳向量 `[+0.780146, +0.340064, +0.525098]`（与 H5b 差 `0.0`）/ 842 km 可见角 `0.0327° (0.5346 px)` 校验通过；Tier 1 锚点 float64 投影 `[640.0, 508.775]` 与 Node 一致（误差 `0.000271 px`）；`serve.py` 8 挂载、`?delay_ms=150` 实测 `153.38 ms`、故障图 `HTTP 403` 全部通过<br>• **四层交互与压力 QA（6/6 + 5/5 = 11/11 PASS）**：冷启 `141,356 B` (`0` GLB / `0` H6 PNG)；点击全球锚点入 Tier 0 Shot 1 (`+1,683,140 B`, `MAE=0.000`, `orbitalGlbDownloadBytes=0`) 与 Shot 2 (`+1,627,766 B`, `MAE=0.000`, `0` GLB)；6 步加载总计 `11,631,075 B`；3 轮 18 次四层跳转 `0 B` 增量、`298/298` 句柄稳定；穿环往返 Tier 0（暂停 `diff=0` / 运行 `4.60→5.02 s`、`climber_body=1`）；`900 ms` 慢网 `T1→T0` 与 `T0→T3` 留帧 `diff=0`、双路线快速中断拦截、`CE-H5C-1` 捕获；404/SHA 失配安全回退（均亮 `129.45`、`0` 异常）、H6b 替换包验证（`MAE=0.000`）；H5b & H4d 回退入口均 `HTTP 200`；全页销毁 `zeroLeak=true`<br>• **`?bench=1` 端到端基线（`software_swiftshader`）**：冷编译+链接 `418.3 ms`（启动）+ `476.7 ms`（冷重编）= `895.0 ms`；同步栅栏中位耗时 Tier 0 `145.95 ms`、Tier 1 `660.0 ms`、Tier 2 `1267.95 ms`、Tier 3 Overview `621.8 ms`、Tier 3 Crossing RingOff `3082.3 ms` vs RingAuto `3144.3 ms`（`+62.0 ms / +2.0%`, `62/62` draws）、Tier 3 Docked `1299.35 ms`；峰值 `297` 句柄（`89.96 MiB`），清理后 `0` 句柄<br>• **2 段无字 720p30 MP4 独立 PyAV CPU 解码**：`relay4tier` `247.07 fps`（`1,913,736 B`）、`roundtrip` `220.42 fps`（`1,397,641 B`）<br>• **干净目录 `file://` 离线审片页核验**：`0` 真实错误，全部图片、2 段视频与 4 组 A/B 滑块正常加载 |
| **【推算/估算】** | • 估算显存峰值（基准态 `94,330,964 B ≈ 89.96 MiB`，含 1 张 Coast RGBA 纹理 `3,686,400 B`；双 Coast 镜全载态 `98,017,364 B ≈ 93.48 MiB`）依据几何 VBO/IBO 与贴图尺寸推算，WebGL2 无法直接读取驱动内部实际显存占用<br>• 地表看 `842 km` LEO `480 m` 导向段张角 `0.03266°`（720p `42°` 下 `0.5346 px`）由纯球面/透视几何推算 |
| **【主观判断（主控自检）】** | • 肉眼核查全部 HUD 截图、4 张审片拼版及 2 段解码抽帧条：Tier 1 赤道锚点悬浮提示精准落在母星锚点针尖上无偏移；Tier 0 海岸建立镜/临水仰看镜色彩与 H6 原片无可见色差；四层接力与穿环中途跳海岸再返回均能清晰辨识同一座赤道太空电梯且无黑帧闪断 |
| **【未测项】** | • **真实硬件 GPU（桌面独显 / 核显 / 笔记本 / Apple Silicon）基准 JSON 与 `EXT_disjoint_timer_query_webgl2` 实测值**：**未测**（已备齐 3 步一键复跑导出工具）<br>• **非 Chromium 浏览器（Firefox / Safari / Edge）与高 DPI / 移动端触控**：**未测**<br>• **真人视觉与交互体感签收**：**待真人反馈** |

---

## 3. 一键真机硬件 GPU 基准结果（本机 `software_swiftshader` 基线）

> **严格口径声明**：下表来自 `?bench=1&w=1280&h=720&benchFrames=6&syncRounds=2&syncFrames=5` 实际导出的 [`deliverables/h5c_gpu_bench_swiftshader.json`](./deliverables/h5c_gpu_bench_swiftshader.json)。本机环境已自动识别为 **`software_swiftshader`**（`ANGLE Vulkan 1.3.0 SwiftShader`，`DPR=1`，`1280×720`，`2 cores`），**严禁当作真实硬件 GPU 帧率**。

### 3.1 着色器编译与管线链接耗时（`shaderCompileMs`）

| 管线 | 阶段 | 编译+链接耗时 (ms) | 临时句柄零泄漏 |
| :--- | :--- | ---: | :--- |
| `planet_orbit_h5b` / `planet_orbit_h5b_depth` / `coast_plate_h5c` | 启动期实录 (`capturedPlayerBootTotalMs`) | `14.9 / 3.3 / 400.1` (**合计 `418.3 ms`**) | — |
| `planet_orbit_h5b` / `coast_plate_h5c` | 冷重编实测 (`coldRecompileTotalMs`) | `5.5 / 471.2` (**合计 `476.7 ms`**) | `zeroTempHandleLeak = true` |

### 3.2 四层七场景双口径帧耗时对照（1280×720）

| 场景 | 方法 A：`rAF` 连续间隔 P50 / P95 / P99 (ms) *(注 1)* | 方法 B：`1×1 readPixels` 同步栅栏 P50 / P95 (ms) *(强制重绘阴影)* | 同步推算 FPS (SwiftShader) | 同步 Draws (Total / Main / G / L / P / C) | 真实硬件 GPU FPS |
| :--- | :--- | :--- | ---: | :--- | :--- |
| **1. Tier 0 Coast · Shot 1 建立镜** | `16.7 / 16.7 / 16.7` | **`145.95 / 151.90`** | `6.85` | `1` (`0/0/0/0/1`) | **未测** |
| **2. Tier 1 Global · `u=0.0` Display** | `16.7 / 29.15 / 32.47` | **`660.00 / 705.92`** | `1.52` | `1` (`0/0/0/1/0`) | **未测** |
| **3. Tier 2 Approach · `1800 m`** | `83.4 / 112.45 / 115.77` | **`1267.95 / 1346.42`** | `0.79` | `20` (`9/9/0/2/0`) | **未测** |
| **4. Tier 3 Overview · `t=1.0 s` (`w=0`)** | `33.35 / 1270.73 / 1547.35` | **`621.80 / 643.09`** | `1.61` | `42` (`20/20/0/2/0`) | **未测** |
| **5a. Tier 3 Crossing · `t=4.8 s` `RingOff`** | `16.7 / 16.7 / 16.7` | **`3082.30 / 3152.02`** | `0.32` | `62` (`20/20/20/2/0`) | **未测** |
| **5b. Tier 3 Crossing · `t=4.8 s` `RingAuto 1.0×`** | `16.7 / 16.7 / 16.7` | **`3144.30 / 3200.17`** (**`+62.0 ms / +2.0%`**) | `0.32` | `62` (`20/20/20/2/0`) | **未测** |
| **6. Tier 3 Docked · `t=9.6 s` `RingAuto`** | `16.7 / 16.7 / 16.7` | **`1299.35 / 1351.99`** | `0.77` | `62` (`20/20/20/2/0`) | **未测** |

> *注 1*：在 Headless Chromium SwiftShader 中，无同步栅栏的 `rAF` 会按 60 Hz 节拍将命令异步压入软件管线，直到队列反压才在 `Tier 2 (83.4 ms)` 与 `Tier 3 Overview (P95 1270.7 ms)` 暴露阻塞；因此软件环境必须以 **方法 B 同步栅栏**为准，而真机硬件 GPU 上则应以 **方法 A `rAF` + `EXT_disjoint_timer_query_webgl2`** 为准。

---

## 4. 四尺度空间契约、按需加载隔离与压力测试账本

### 4.1 六步按需加载与三轮全四层复用（实测）

| 阶段 | 增量下载字节 | 累计下载字节 | 轨道 GLB 累计 | GPU 句柄 | 估算 VRAM | 关键门禁验证 |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| **Step 1 · 冷启 Tier 1 全球** | `141,356 B` | `141,356 B` | **`0 B` (`0` GLB)** | `6` | `2.67 MiB` | `0` H6 PNG、`0` H4c 环图、`1` Draw |
| **Step 2 · 锚点跳 Tier 0 Shot 1** | `+1,683,140 B` | `1,824,496 B` | **`0 B` (`0` GLB)** | `7` | `6.18 MiB` | `MAE = 0.000` vs H6 Shot 1、SHA 匹配 |
| **Step 3 · 切 Tier 0 Shot 2（懒载）** | `+1,627,766 B` | `3,452,262 B` | **`0 B` (`0` GLB)** | `8` | `9.70 MiB` | `MAE = 0.000` vs H6 Shot 2、`0` 轨道原型 |
| **Step 4 · 进入 Tier 2 中景 (`1800 m`)** | `+4,738,477 B` | `8,190,739 B` | `4` 塔 GLB | `148` | `51.32 MiB` | 首帧 `1073.3 ms`、`ringStructLoaded = false` |
| **Step 5 · 进入 Tier 3 全景 (`t=1.0 s`)** | `+3,117,820 B` | `11,308,559 B` | `7` 完整原型 | `297` | `88.14 MiB` | 首帧 `336.3 ms`、`0 B` H4c 环图 |
| **Step 6 · 近环懒载 (`t=4.8 s`)** | `+322,516 B` | `11,631,075 B` | `7` 原型 + 1 环图 | `298` | `93.48 MiB` | `ring_0 w = 1.000`、额外 Draw = `0` |
| **三轮全四层往返 (`18` 次切换)** | **`0 B`** | `11,631,075 B` | 全部复用 | 峰值 **`298`** / 常驻 **`298`** | `93.48 MiB` | 零重复实例化、零句柄增长 |
| **销毁审计 (`disposeAndVerify()`)** | — | — | 全部释放 | **`298 → 0`** | **`0 B`** | `activeRafCount = 0`, `zeroLeak = true` |

### 4.2 双向跳转、慢网防黑帧、`CE-H5C-1` 与安全回退实测

- **穿环中途（`t = 4.60 s`）↔ Tier 0 海岸**：暂停态往返 `max_rgb_diff = 0`，`climber_body = 1`；运行态跨 420 ms 海岸停留 `t: 4.60 → coast:5.02 → T3:5.02 s (y = +1.96 m)`，任务 ID `trip_h4b_seg0_to_seg1_local56m` 保持不变。
- **`900 ms` 人为慢网与快速中断**：`T1 → T0`（等 `967.3 ms`）与 `T0 → T3`（等 `2705.5 ms`，冷态 `0` 轨道 GLB 起跳）等待期间均 `holdMaxRgbDiff = 0`（零黑帧）；`T1→T0→T1` 与 `T0→T3→T0` 快速折返均被 `navigationToken` 拦截（`abortedStale = true, finalDiff = 0`）。
- **反例 `CE-H5C-1`**：`?delay_ms=900&ceHijack=1` 关闭守卫后复现迟到 Tier 0 劫持用户回退的 Tier 1（`staleHijackCount = 1, finalTier = tier0_coast`），已被自动门禁捕获存档。
- **海岸安全回退与可替换包验证**：404 缺图与 SHA-256 失配均零报错降级至程序化天海占位（均亮 `129.45`）并可恢复；`setCoastAssetPack()` 模拟切换 H6b 资产包实测 `MAE = 0.000`；禁用故障图保持 `HTTP 403`；原 H5b 与 H4d 回退页均 `HTTP 200`。

### 4.3 无字 720p30 WebGL2 录屏交付（PyAV `libx264` CRF=18 `+faststart`）

| 录屏文件 | 时长 / 帧数 | 字节大小 | 离线软件采集耗时 | PyAV 编码耗时 | 独立 PyAV CPU 解码速率 | 验证内容 |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| `h5c_4tier_coast_to_ring_relay_720p30.mp4` | `4.000 s` / `120 f` | `1,913,736 B` | `~314 s` | `8.59 s` | `247.07 fps` | T0 Shot1 → T0 Shot2 → T1 全球 → T2 接近 → T3 穿环四尺度连续接力 |
| `h5c_midcross_coast_roundtrip_720p30.mp4` | `2.000 s` / `60 f` | `1,397,641 B` | `~175 s` | `5.86 s` | `220.42 fps` | T3 穿环 (`4.40–5.03 s`) → 跳 T0 海岸 (`5.07–5.70 s`) → 返回 T3 (`5.73–6.37 s`) 车体平滑上移不重启 |

---

## 5. 成本、返工、人工干预与环境账本

- **运行所需下载字节**：冷启 `141,356 B` → 仅入海岸 Shot 1 `1,824,496 B`（`0 B` 轨道 GLB）→ 含 Shot 2 `3,452,262 B`（`0 B` 轨道 GLB）→ 四层全载含近环结构图 `11,631,075 B`（`11.09 MiB`）。
- **生成与验证耗时**：输入审计 `< 3 s`；四层压力 QA（`--phase checks`）`141.31 s`；独享 `?bench=1` 双口径基准（`--phase bench`）`296.27 s`；2 段无字录屏采集与编码 `489.46 s + 14.45 s`。
- **返工次数**：**0 次**（输入审计 `9/9`、压力 QA + `?bench=1` `11/11`、2 段无字录屏全部一次通过；仅在编写 `run_h5c_eval.py` 时顺手对齐了 `?delay_ms=`/`?syncRounds=`/`?syncFrames=` URL 参数别名）。
- **人工干预**：任务执行全程 **0 次**人工介入。
- **验证环境**：Linux `6.18.65-x86_64`（2 vCPU / 7.8 GiB RAM，无硬件 GPU）、Python `3.12.16`、Playwright `1.65.2`、Pillow `13.0.0`、PyAV `19.0.2`、HeadlessChrome `159.0.8154.6`（`ANGLE Vulkan 1.3.0 SwiftShader` 软件 WebGL2）。
