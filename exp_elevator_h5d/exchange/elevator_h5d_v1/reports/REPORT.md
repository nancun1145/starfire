# 星火 04 · 实时 3D ｜ H5d 接入 H6b 精修海岸资产与跨四尺度状态同步 实验报告

> **实验代号**：`H5D_COAST_SWAP_AND_STATE_SYNC`（任务书 `04-H5d-CoastSwapAndStateSync`）  
> **目标分支**：`exp/elevator-h5d`（派生自 H5c `a95d3435731c244cb71cd131955d0814a80cb621`，仅新增 `exp_elevator_h5d/`）  
> **审片入口严格区分**：  
> - **独立离线审片包（无需网络、无需恢复上游、干净目录直接打开）**：`exp_elevator_h5d/exchange/elevator_h5d_v1/review_page.html`  
> - **仓库根实时可操作入口与真机对比（需先只读恢复 H4c / H5 / H6 / H6b / RTX 3050 共 5 组外部上游）**：在仓库根运行 `python3 exp_elevator_h5d/web/serve.py --port 8180` 后访问 `/exp_elevator_h5d/web/index.html`（附加 `?bench=1&compareRtx3050=1` 一键运行基准并与 RTX 3050 实测存档 7 场景并排对比；内置未修改的 H5c / H5b / H4d 独立回退链接）

---

## 1. 正常画幅结论、保留与放弃的方案、剩余风险（先看结论）

### 1.1 正常画幅（1280×720 与按需 1920×1080）核心结论

1. **零拷贝热替换 H6b Style E 精修海岸资产全部过线（Input Audit `9/9` + Eval/Bench `11/11` + Clips `2/2` 全 PASS）**：
   - 在完全不修改 `exp_elevator_h4d/`、`exp_elevator_h5b/`、`exp_elevator_h5c/` 且 **0 拷贝任何上游二进制文件（包括 10 张 H6b 大图 PNG 与 RTX 3050 原始 JSON）** 的前提下，子类 `H5dOrbitCoastPlayer extends H5cOrbitCoastPlayer` 通过 10 挂载只读 `serve.py` 将 Tier 0 海岸默认资产升级为 **H6b Style E C 档 720p（受控局部 F2）**，同时支持 HUD 一键切至 **H6b B 档 720p（纯 3D+F1）** 对照，以及在 Shot 1 基准态按需勾选 **1080p 英雄清版**。
   - **严格门禁全过**：
     - ① 冷启 Tier 1 全球仍恒定 **`141,356 B`**（`0` GLB、`0` H6b PNG、`0` H4c 环图、`1` Draw）；
     - ② 仅从全球进入 Tier 0 海岸并在 **C/B 档、Shot 1/2、基准/`+8.0 m` 改型** 间任意切换，**轨道 GLB 下载增量恒为 `0 B`**（`livePrototypes = 0`）；
     - ③ 全部加载的 H6b 720p 与 1080p 无字成片经 `coast_plate_h5c.frag.glsl` 渲染后的 sRGB 保真度严格 **`MAE = 0.000`（`max_rgb_diff = 0`，`0` 像素偏差）**；
     - ④ 1080p 未勾选时增量严格 **`0 B`**；勾选后仅按需下载单张 `h6b_shot1_tierC_controlledF2_1080p.png`（`+3,351,055 B`，原生 `1920×1080` `MAE = 0.000`），取消勾选时立即调用 `gl.deleteTexture` 释放显存句柄（GPU 句柄 **`10 → 11 → 10`**，`vram` 精确回落至 `14,745,600 B`，`released1080pTexCount = 1`，`coast1080pTexHandles = 0`）。
2. **跨四尺度统一设施改型状态 `facilityBuildState` 全链路成立**：
   - 建立与运输时钟 `trip_h4b_seg0_to_seg1_local56m` 同级跨四层持久化的 `facilityBuildState`：`coastDeckState`（`"base_18_5m" | "upgraded_26_5m"`）与 `orbitCladdingState`（`"default_ceramic" | "seg5_ochre_upgrade"`）。
   - 在 Tier 0 海岸切换 `orbitCladdingState = "seg5_ochre_upgrade"` 时延迟至进入 Tier 2/3 才下载 `cladding_ochre_service_v1.glb`（`+1,176,552 B`），确保在 Tier 0/1 阶段轨道 GLB 仍恒为 **`0 B`**；同时 Tier 1 全球赤道锚点浮标同步回显 `Deck +8.0m → 26.5m · Orbit seg_5 赭金升级`，Tier 0 海岸 HUD 同步回显 `seg_5 赭金升级 (同步至 Tier 2/3)`。
   - **穿环中途（`t = 4.60 s, y = -1.81 m`）↔ Tier 0 海岸往返**：暂停态像素 **`max_rgb_diff = 0`**，运行态时钟连续推进（`4.60 → coast:5.12 → T3:5.15 s, y = +3.16 m`）绝不重启运输，始终维持唯一攀爬器（`climber_body = 1`）与 `seg_5` 赭金覆盖；**3 轮 × 7 步 = 21 次全四层+双改型往返** 新增下载 **`0 B`**、句柄恒定 **`344 / 344`**（`120.95 MiB`），全页 `disposeAndVerify()` 后归零（`zeroLeak = true`）。
   - **`900 ms` 慢网与 `CE-H5D-1` 反例**：`base_18_5m → upgraded_26_5m` 与 `C → B` 在 `900 ms` 延迟下均原子停留在上一帧（`holdMaxRgbDiff = 0`，零黑帧，落地 `MAE = 0.000`）；快速连切由 `navigationToken` 100% 拦截过时图片；关闭守卫后反例 **`CE-H5D-1`** 成功复现迟到变体劫持并被自动化门禁捕获。
3. **真实 RTX 3050 硬件 GPU 对比与冷编译拆解落地**：
   - 在保持 `schemaVersion: "h5c_gpu_bench_report_v1"` 向前兼容的基础上，新增 **「一键加载只读 RTX 3050 存档 / 导入真机 JSON 并排对比」** 与 **5 项反伪造/损坏 schema 拒绝门禁**（成功拦截损坏 JSON、错误 schema、伪造 SwiftShader 为 `hardware_gpu`、缺场景、负耗时）。
   - 对比真实 **RTX 3050 Laptop GPU（`2560×1313 @ 170 Hz`，3.65× 物理像素）** 与本机 **SwiftShader（`1280×720`）**：7 场景全线锁满 `170 Hz` 垂直同步（`rAF p50 = 5.9 ms`），`EXT_disjoint_timer_query_webgl2` `24/24` 有效（GPU 实耗 `0.169–2.767 ms`，`RingAuto` 增量 `+0.152 ms / +5.81%`），同步栅栏加速 **`231.08× – 736.38×`**（按物理像素归一化达 **`842.80× – 2,685.74×`**）。
   - **首次补齐冷编译与 Tier 2 首入四段拆解遥测**：检测到 Headless SwiftShader `KHR_parallel_shader_compile = false`；Tier 2 首次进入（`3,054.0 ms` 独享基准 / `1,281.9 ms` check2）拆解显示 **`glbParseMs` 主线程 GLB 解析与内嵌 PNG 解码占 64.9%–84.4%**，而真实 RTX 3050（ANGLE D3D11/FXC）的冷启卡顿（`1,543.6 ms`）则由 **`planet_orbit_h5b` 单着色器编译（`1,193.8 ms`，占 77.3%）** 主导——据此给出 3 项可执行优化预案（详见第 4 节）。

### 1.2 保留与放弃的方案

| 维度 | 保留方案（本轮采用） | 放弃方案与理由 |
| :--- | :--- | :--- |
| **H6b 海岸接入与存证** | 通过 `serve.py` 第 9 挂载点零拷贝只读引用 H6b 10 张锁定 PNG；无损内存校验 `MAE = 0.000` 后，离线审片帧中无字 Tier 0 截图存为紧凑 JPEG（Q=90）以杜绝大原图复制 | 严禁拷贝任何 H6b 大图 PNG 进 `exp_elevator_h5d/`；严禁修改 H4d / H5b / H5c 源码 |
| **默认画质档位与对照** | 默认 **H6b C 档 720p**（油画质感融合最佳），并保留 HUD 一键切 **B 档 720p**（纯 3D+F1 确定性几何对照）与 Shot 1 按需 **1080p**（取消即 `deleteTexture`） | 放弃只挂 C 档而屏蔽 B 档（因目视发现 H6b 镜 2 `+8.0 m` 的 C 档外缘被 F2 柔化，保留一键 B 档对照对审片至关重要） |
| **轨道改型延迟同步** | 在 Tier 0/1 切换 `orbitCladdingState` 仅写入共享状态对象并更新 HUD 回显，首次进入 Tier 2/3 时再按需下载 `cladding_ochre_service_v1.glb` | 放弃在 Tier 0/1 提前下载轨道 GLB（否则破坏“仅看海岸 0 B 轨道 GLB”硬门禁） |
| **冷编译诊断边界** | 非侵入式包装 `fetch`/`createImageBitmap`/`compileShader`/`linkProgram`/`texImage2D` 采集四段耗时并检测 `KHR_parallel_shader_compile`，仅出精准测量与优化预案 | 严守任务书边界：本轮**不强改** H4d / H5b / H5c 着色器源码 |
| **Tier 1 锚点胶囊避让** | 在 1280×720 HUD 展开态检测锚点胶囊右边界碰撞右侧栏时自动左翻（`flip-left`），准星锁定赤道针尖像素 `[640.0, 508.8]`，文字向左侧开阔星空展开 | 放弃固定右展导致 `Deck +8.0m → 26.5m · Orbit seg_5 赭金升级` 被右侧 HUD 面板截断 |

### 1.3 剩余风险与诚实目视发现

1. **【上游 H6b 视觉发现】镜 2 `+8.0 m` 平台改型的 C 档局部 F2 外缘柔化**：主控肉眼逐帧核查 H6b 10 张成片及本轮实拍帧发现，虽然 C 档在基线镜 1/镜 2 上厚涂油画质感显著优于 B 档，但在 **`h6b_shot2_tierC_localEdit_deckUp8m_720p.png`** 中，H6b 的差异遮罩局部 F2 将升位后的赭金维护甲板主体部分淡化融入蓝天（仅顶部吊臂与淡线框较清晰），而 **`h6b_shot2_tierB_localEdit_deckUp8m_720p.png`** 中的 `+8.0 m` 赭金平台实心结构与双吊臂轮廓极其清晰。H5d 通过保留 **一键 C ↔ B 切换** 与 **离线对照板并排展示** 让审片者直观权衡，并建议 05 线后续迭代收紧镜 2 `+8.0 m` C 档 F2 强度或改用 B 档实体叠加。
2. **硬件 GPU 覆盖边界仍不完整**：当前**已实测桌面笔记本独显 RTX 3050 Laptop GPU**（`2560×1313 @ 170 Hz`，Windows 10 Chrome ANGLE D3D11，只读引用 `exp_gpu_bench_hw @ 3532398`），但 **集成核显（Intel/AMD iGPU）、Apple Silicon（Metal/ANGLE）、移动端 GPU（Adreno/Mali）及非 Chromium 浏览器（Firefox/Safari/Edge）仍为未测项**。
3. **冷编译卡顿本轮仅完成拆解测量，尚未落地着色器拆分/Worker 改造**：RTX 3050 启动编译 `1,543.6 ms` 与首次进入 Tier 2 等待 `2,684.7 ms` 需在下一里程碑按第 4 节预案推进优化。
4. **真人视觉与交互体感签收**：本轮全部自动化门禁与主控目视自检通过，最终定档与交互流畅度体感仍**待真人反馈**。

---

## 2. 实测、估算、主观判断与未测项四分表

| 分类 | 内容与严格口径说明 |
| :--- | :--- |
| **【实测（Measured）】** | • **10 组上游与契约审计（`9/9 PASS`）**：`87/87` 锁定文件字节与 SHA-256 100% 校验通过（含 H6b `10/10` 锁定 PNG 磁盘/IHDR/`freeze.json` 三重对齐与 RTX 3050 原始 JSON `76,412 B`）；`0` 上游二进制或 JSON 复制；`serve.py` 10 挂载、慢网延迟头与禁用故障图 `HTTP 403` 全过<br>• **Check 1（H6b 热替换与 1080p 懒载释放）**：冷启 `141,356 B`（`0` GLB / `0` H6b PNG）；C 档 S1 `+1,727,244 B` / S2 `+1,742,293 B`、B 档 S1 `+1,703,869 B` / S2 `+1,689,624 B` 均 **`MAE = 0.000` (`max_rgb_diff = 0`)** 且轨道 GLB 恒 **`0 B`**；勾选 1080p 前 `0 B`，勾选后仅载单张 `+3,351,055 B`（原生 `1920×1080` `MAE = 0.000`），取消勾选立即释放纹理（句柄 `10→11→10`，`released1080pTexCount = 1`）<br>• **Check 2（跨四层 `facilityBuildState` 同步与 3 轮复用）**：Tier 0 切 `seg5_ochre_upgrade` 时轨道 GLB `0 B`；切 `+8.0 m` 后 C-S1/C-S2/B-S2 均 `MAE = 0.000`；冷入 Tier 2 自动施加 `seg_5` 赭金并实测四段拆解 `1,281.9 ms`（独享基准默认态 `3,054.0 ms`）；穿环中途 `t=4.60 s` 往返 Tier 0 暂停 `diff = 0`、运行 `4.60→5.12→5.15 s (y=+3.16 m)`、`climber_body = 1`；3 轮 21 次跨层+状态切换 `0 B` 增量、句柄恒定 `344/344`（`120.95 MiB`），全部页面 `disposeAndVerify()` 归零（`zeroLeak = true`）<br>• **Check 3（900 ms 慢网、快速中断与 `CE-H5D-1`）**：`base→+8m` 与 `C→B` 等待中 `holdMaxRgbDiff = 0`（零黑帧）、落地 `MAE = 0.000`；双路线快速连切被 `navigationToken` 拦截；`CE-H5D-1` 复现迟到劫持并被捕获；故障图 `HTTP 403`<br>• **Check 4 & 5（防伪造校验、`KHR_parallel_shader_compile`、HUD 与回退）**：5 项损坏/伪造 JSON 均按预期错误码拒绝（`INVALID_JSON` / `INVALID_SCHEMA` / `SPOOFED_HARDWARE_BACKEND` / `MISSING_OR_INVALID_SCENARIOS`）；Headless SwiftShader `KHR_parallel_shader_compile.supported = false`；Tier 1 浮标与 Tier 0 HUD 实时同步；未修改的 H5c / H5b / H4d 回退入口均 `HTTP 200`<br>• **独享 `?bench=1` + 真实 RTX 3050 并排对比**：SwiftShader（`1280×720`）vs RTX 3050（`2560×1313 @ 170 Hz`，3.65× 像素）：同步加速 `231.08×–736.38×`（像素归一化 `842.80×–2,685.74×`）；RTX 3050 `TimerQuery GPU` `0.169–2.767 ms`、`RingAuto` `+0.152 ms (+5.81%)`、`shaderCompileMs` 启动 `1,543.6 ms`（详见第 3 节）<br>• **2 段无字 720p30 MP4 独立 PyAV CPU 解码**：`h6b_4tier_relay` `1,960,833 B` / `208.82 fps`；`state_sync_roundtrip` `1,243,264 B` / `187.02 fps`（返回帧 `f60 vs f15 max_rgb_diff = 0`，`all_gates_passed = true`）<br>• **干净目录 `file://` 离线审片核验**：0 报错、0 破图、全资产通过 `sha256sum -c freeze.json.sha256` |
| **【推算/估算（Estimated）】** | • 估算显存峰值（独享基准默认态 `94,330,964 B ≈ 89.96 MiB`；Check 2 全四层含双档海岸与赭金包壳缓存态 `126,825,620 B ≈ 120.95 MiB`）依据 VBO/IBO 与贴图尺寸推算，WebGL2 无法直接读取显卡驱动底层实占 VRAM<br>• 第 4 节优化预案的收益区间（如 `KHR_parallel_shader_compile` 后台隐藏编译耗时、KTX2 压降 VRAM ~4×）基于实测四段占比与 WebGL2 标准机制推算，尚未在代码中实测验证 |
| **【主观判断（Subjective）】** | • 主控逐图核验全部 HUD 截图、4 张拼版与 2 段解码抽帧条：修复 Tier 1 锚点胶囊左翻后排版极佳无遮挡；H6b C 档在基线镜 1/2 中展现出极强的油画厚涂融合度，显著优于 H6 占位稿；但在镜 2 `+8.0 m` 改型上 C 档 F2 外缘过度柔化，B 档几何清晰度明显更好（见 1.3 节） |
| **【未测项（Untested）】** | • **集成核显（iGPU）、Apple Silicon、移动端 GPU（Android/iOS）**：**未测**<br>• **非 Chromium 浏览器（Firefox / Safari / Edge）与高 DPI 触控交互**：**未测**<br>• **硬件 GPU 上 `KHR_parallel_shader_compile` 的实际返回值与异步编译耗时**：**未测**（本机仅测得 SwiftShader `supported = false`，RTX 3050 存档来自 H5c 未含该字段）<br>• **真人视觉审片与交互体感签收**：**待真人反馈** |

---

## 3. 真实 RTX 3050 Laptop GPU vs SwiftShader 七场景并排对比（实测）

> **口径严格区分**：
> - **真实硬件 GPU（已实测）**：只读挂载自 `exp/gpu-bench-hw-rtx3050 @ 3532398` 的原始文件 `h5c_gpu_bench_hardware_gpu_2026-12-16T04-20-50-660Z.json`（`76,412 B`，SHA-256 `f98774729d9025eb4af580ae5e7fcd2fda45119cbe50169db81e4a627c415694`），Windows 10 + AMD R5 5600H + **NVIDIA GeForce RTX 3050 Laptop GPU (`ANGLE D3D11`)**，Chrome `158.0.8127.38`，物理画布 **`2560×1313`（`3,361,280 px = 3.65×` 720p）@ `170 Hz`**；
> - **软件基线（本轮 H5d 实测）**：Linux HeadlessChrome `159.0.8154.6` + **SwiftShader CPU**（`2 vCPU`），物理画布 **`1280×720`（`921,600 px`）**，输出至 [`deliverables/h5d_gpu_bench_swiftshader.json`](./deliverables/h5d_gpu_bench_swiftshader.json)；
> - **硬件覆盖声明**：**已测：RTX 3050 独显 + SwiftShader CPU ｜ 未测：核显 / Apple Silicon / 移动端 / 非 Chromium 浏览器**。

### 3.1 七场景帧耗时、GPU Timer Query 与加速倍率对照

| 场景（7/7 匹配 Draws） | SwiftShader `1280×720`<br>方法 A `rAF p50/p95` (ms) | SwiftShader `1280×720`<br>方法 B 同步 `p50/p95` (ms) | RTX 3050 `2560×1313`<br>方法 A `rAF p50/p95` (ms) | RTX 3050 `2560×1313`<br>`TimerQuery GPU p50/p95` (ms) | RTX 3050 `2560×1313`<br>方法 B 同步 `p50/p95` (ms) | 同步加速倍率<br>(`Base/Imp`) | 像素归一化加速<br>(`×3.65 px`) |
| :--- | :---: | :---: | :---: | :---: | :---: | ---: | ---: |
| **1. T0 Coast Shot 1 (H6b C)** | `16.65 / 16.78` | `150.20 / 179.09` | **`5.90 / 6.00`** *(170 Hz)* | **`0.169 / 1.080`** | `0.65 / 1.29` | **`231.08×`** | **`842.80×`** |
| **2. T1 Global `u=0.0`** | `25.05 / 33.38` | `680.85 / 711.75` | **`5.90 / 6.00`** *(170 Hz)* | **`0.761 / 0.807`** | `1.60 / 1.91` | **`425.53×`** | **`1,552.00×`** |
| **3. T2 Approach `1800 m`** | `25.05 / 100.10` | `1,327.70 / 1,424.20` | **`5.90 / 20.68`** *(170 Hz)* | **`2.155 / 6.228`** | `3.60 / 3.76` | **`368.81×`** | **`1,345.13×`** |
| **4. T3 Overview `t=1.0 s`** | `25.00 / 1,141.60` | `670.95 / 718.64` | **`5.90 / 6.00`** *(170 Hz)* | **`1.162 / 1.175`** | `2.75 / 3.01` | **`243.98×`** | **`889.85×`** |
| **5a. T3 Crossing `t=4.8 s` Off** | `16.70 / 16.70` | `3,276.90 / 3,983.61` | **`5.90 / 5.90`** *(170 Hz)* | **`2.615 / 3.152`** | `4.45 / 5.07` | **`736.38×`** | **`2,685.74×`** |
| **5b. T3 Crossing `t=4.8 s` Auto** | `16.70 / 16.70` | `3,207.15 / 3,301.69` | **`5.90 / 6.00`** *(170 Hz)* | **`2.767 / 3.572`** | `4.65 / 6.15` | **`689.71×`** | **`2,515.53×`** |
| **6. T3 Docked `t=9.6 s`** | `16.65 / 16.78` | `1,342.00 / 1,390.83` | **`5.90 / 6.00`** *(170 Hz)* | **`1.671 / 1.843`** | `3.30 / 3.71` | **`406.67×`** | **`1,483.22×`** |

- **成对 `RingAuto`（`t = 4.8 s`, `62/62` Draws 严格一致）真实开销**：RTX 3050 上 `TimerQuery GPU p50` 由 `2.615 → 2.767 ms`（**`+0.152 ms / +5.81%`**），同步栅栏由 `4.45 → 4.65 ms`（**`+0.20 ms / +4.49%`**），`rAF` 维持 `5.90 ms`（`+0.00 ms`，满 170 Hz）；SwiftShader 下软件波动使同步差呈现 `-69.75 ms (-2.13%)`，再次印证真实硬件 GPU 指标不可由软件基线替代。
- **着色器编译反差（关键瓶颈暴露）**：启动期捕获编译耗时（`capturedPlayerBootTotalMs`）在 **RTX 3050 ANGLE D3D11 上高达 `1,543.6 ms`**（`planet_orbit_h5b = 1,193.8 ms`、`coast_plate_h5c = 331.5 ms`、`planet_orbit_h5b_depth = 18.3 ms`），反而高于 SwiftShader 的 **`477.4 ms`**（`16.5 / 454.0 / 6.9 ms`）；冷重编（`coldRecompileTotalMs`）则 RTX 3050 为 `201.5 ms`（驱动着色器缓存命中后回落），SwiftShader 为 `465.1 ms`。

---

## 4. Tier 2 首次进入四段拆解、`KHR_parallel_shader_compile` 与冷启优化预案

### 4.1 非侵入式四段拆解实测（不改 H4d/H5b/H5c 源码）

- **`KHR_parallel_shader_compile` 扩展检测**：本机 Headless Chromium SwiftShader 实测 `supported = false`（`completionStatusEnum = null`），着色器编译/链接严格同步阻塞主线程。
- **Tier 2 首次进入四段拆解实测数据**（对比独享基准默认 6 资产与 Check 2 含赭金包壳 7 资产）：

| 测量批次 | 下载资产数 / 字节 | `networkFetchMs`<br>网络下载 | `glbParseMs`<br>GLB 解析与贴图解码 | `shaderCompileMs`<br>7 套 H4d 着色器编译 | `textureUploadMs`<br>纹理上传 | `meshBuffer + other` | 总冷入耗时<br>`totalTier2FirstEntryMs` |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **独享 `?bench=1`（默认骨白陶瓷）** | `6` / `4,738,477 B` | `161.3 ms` (`5.3%`) | **`2,576.4 ms` (`84.4%`)** | `192.4 ms` (`6.3%`) | `105.9 ms` (`3.5%`) | `18.0 ms` (`0.6%`) | **`3,054.0 ms`** |
| **Check 2（含 `seg_5` 赭金 GLB）** | `7` / `5,915,029 B` | `178.8 ms` (`13.9%`) | **`832.5 ms` (`64.9%`)** | `165.2 ms` (`12.9%`) | `93.7 ms` (`7.3%`) | `11.7 ms` (`0.9%`) | **`1,281.9 ms`** |
| **真实 RTX 3050 存档参考（H5c）** | `6` / `4,738,477 B` | *(H5c 未拆段)* | *(H5c 未拆段)* | *(启动 3 管线已占 `1,543.6 ms`)* | *(H5c 未拆段)* | *(H5c 未拆段)* | **`2,684.7 ms`** *(注：存档 `progressiveLoadWaitsMs.tier2_approach` 实录 `2,684.7 ms`，启动编译 `1,543.6 ms`)* |

- **7 套 H4d 着色器细分编译耗时（独享基准 SwiftShader 实录合计 `192.4 ms`）**：`f1_elevator_painterly` (`50.2 ms`)、`planet_ray_sphere` (`47.0 ms`)、`f3_elevator_brushstroke` (`43.9 ms`)、`clay_neutral` (`28.3 ms`)、`planet_depth` (`11.6 ms`)、`copy_tex` (`6.5 ms`)、`elevator_h4b_shadow` (`4.9 ms`)。

### 4.2 面向下一里程碑的可执行冷编译/首入优化预案（本轮不改 H4d/H5b）

1. **【P0 · 针对 RTX 3050 启动 `1,193.8 ms` 瓶颈】精简 `planet_orbit_h5b` 片元分支与循环，降低 ANGLE D3D11/FXC 编译复杂度**：
   - RTX 3050 在 ANGLE Direct3D11 下单编译 `planet_orbit_h5b`（19,329 字符）即耗时 `1,193.8 ms`（占启动期 77.3%），主因是 FXC 编译器对长片元着色器中的嵌套 ray-sphere/大气散射/多模式条件分支做激进循环展开与寄存器分配。
   - **建议方案**：将 `display_enhanced` 与 `true_geometric` 拆为两个 `#define` 精简变体、将大气散射积分预烘焙为 `64×64` 2D LUT，预计可将 D3D11 单程序冷编译从 `~1.2 s` 压降至 `< 200 ms`。
2. **【P0 · 针对 Tier 2 首入 `2.68 s` 冻结】启用 `KHR_parallel_shader_compile` 非阻塞两阶段编译 + Tier 1 静态浏览空闲期预热**：
   - 在支持 `KHR_parallel_shader_compile` 的硬件浏览器上，启动期仅同步编译当前视图必需的 1 套极简着色器；待 Tier 1 全球首帧渲染完毕进入空闲期后，批量提交 H4d 7 套程序编译并按 `gl.getProgramParameter(p, ext.COMPLETION_STATUS_KHR)` 逐帧非阻塞轮询，不阻塞主线程交互，彻底消除首次切入 Tier 2 的 2.68 s 停顿。
3. **【P1 · 针对实测 `glbParseMs` 占 64.9%–84.4% 瓶颈】GLB 解析迁入 Web Worker + 贴图离线转码 KTX2/BasisU**：
   - 本轮四段拆解首次证明：4 个塔身 GLB（`4.14 MB`）在主线程同步解析与解码内嵌 PNG 是低算力 CPU 上的最大瓶颈（`832.5–2,576.4 ms`）。
   - **建议方案**：将 GLB 二进制解析移入 Web Worker（零拷贝 `Transferable ArrayBuffer` 回传几何），并将内嵌 PBR PNG 离线转码为 **KTX2 / Basis Universal（BC7/ASTC）** 直接 `compressedTexImage2D` 上传 GPU，同步消灭主线程 PNG 解码并将贴图 VRAM 压缩约 `4×`。

---

## 5. 无字 720p30 WebGL2 录屏交付（PyAV `libx264` CRF=18 `+faststart`）

| 录屏文件 | 时长 / 帧数 | 字节大小 | 离线软件采集耗时 | PyAV 编码耗时 | 独立 PyAV CPU 解码速率 *(独立指标)* | 验证内容与关键门禁 |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| `h5d_h6b_tierC_4tier_relay_720p30.mp4` | `4.000 s` / `120 f` | `1,960,833 B` | `452.61 s` | `10.25 s` | `208.82 fps` | H6b C 档 S1(15f) → S2(15f) → T1 全球(30f) → T2 接近(30f) → T3 穿环 `4.40–5.37 s` `RingAuto=1.0`(30f)，`verif=PASS` |
| `h5d_state_sync_deck8m_ochre_roundtrip_720p30.mp4` | `2.500 s` / `75 f` | `1,243,264 B` | `~265 s` *(含断点续采)* | `7.04 s` | `187.02 fps` | T0 C `base_18_5m`(15f) → `+8.0 m`(15f) → T2 `1800 m` 赭金(15f) → T3 穿环赭金+`RingAuto`(15f) → 返回 T0 `+8.0 m` (`max_rgb_diff=0` vs f15, `persisted_exact=true`) |

---

## 6. 运行字节、生成与验证耗时、人工干预、返工记录与环境账本

- **运行所需下载字节（实测）**：
  - 冷启 Tier 1 全球：**`141,356 B`**（`0` GLB / `0` H6b PNG）；
  - 仅入海岸 Tier 0 H6b C 档 Shot 1（720p）：**`1,868,600 B`**（`+1,727,244 B`，`0 B` 轨道 GLB）；
  - 按需勾选 Shot 1 **1080p 英雄清版**：追加 **`+3,351,055 B`**（取消勾选即时释放显存，零残留）；
  - 完整四层默认态（含近环结构图）：**`10,047,413 B`**（`9.58 MiB`；若激活 `seg_5` 赭金升级追加 `+1,176,552 B`）。
- **生成与验证耗时（本机 2 核 CPU 实测）**：
  - 10 组上游输入与 10 挂载服务审计（`verify_h5d_inputs.py`）：`< 3 s`（`9/9 PASS`）；
  - 跨层功能/状态同步/慢网/反伪造 QA（`run_h5d_eval.py --phase checks`）：`159.13 s`（`5/5 PASS`）；
  - 独享 CPU `?bench=1` + RTX 3050 实时对比（`run_h5d_eval.py --phase bench`）：`319.12 s`（`11/11 PASS`）；
  - 2 段无字 720p30 录屏采集与 PyAV 编码：总采集约 `~718 s` + 编码 `17.28 s`（`all_gates_passed = true`）。
- **返工次数**：**3 次小闭环修复**（均为自检主动拦截，零带着缺陷过关）：
  1. 主控目视检查 `h5d_ui_hud_tier1_sync.png` 发现赤道锚点胶囊在 1280×720 下与右侧 HUD 重叠 → 新增 `flip-left` 自动避让逻辑并全量重跑 `--phase checks` 目视确认无遮挡；
  2. 独享 `--phase bench` 首次因 300 s 等待上限在 2 核 SwiftShader 下恰好差 ~19 s 超时 → 放宽至零轮询 480 s 上限后 319.12 s 一次全绿；
  3. 录屏合跑因 10 分钟总命令超时导致 `8186` 端口旧服务在续采第 60 帧时收尾触发兜底画面 → 审片门禁与抽帧图第一时间拦下，清理第 59–74 帧于干净端口 `8188` 重采 16 帧后 `max_rgb_diff = 0` 全绿通过。
- **人工干预**：任务执行全程 **0 次**人工介入。
- **验证环境**：Linux `6.18.65-x86_64`（Ubuntu 24.04 VM，2 vCPU / 7.8 GiB RAM，无物理 GPU）、Python `3.12.16`、Node.js `22`、Playwright `1.65.2`、Pillow `13.0.0`、PyAV `19.0.2`、HeadlessChrome `159.0.8154.6`（`ANGLE Vulkan 1.3.0 SwiftShader` 软件 WebGL2）；真实硬件对比数据来自只读存档 `exp/gpu-bench-hw-rtx3050 @ 3532398`（Windows 10 / RTX 3050 Laptop GPU / Chrome `158.0.8127.38`）。
