# 星火 04 · 实时 3D ｜ H5e 冷启/首入优化与接入 H7 海岸攀爬器实时发射 实验报告

> **实验代号**：`H5E_COLDSTART_AND_LIVE_LAUNCH`（任务书 `04-H5e-ColdStartAndLiveLaunch`）  
> **目标分支**：`exp/elevator-h5e`（派生自 H5d `c8627d99ee2c82716bdfc4f3986271e91c6f7755`，仅新增 `exp_elevator_h5e/`）  
> **审片入口严格区分**：  
> - **独立离线审片包（无需网络、无需恢复上游、干净目录直接打开）**：`exp_elevator_h5e/exchange/elevator_h5e_v1/review_page.html`  
> - **仓库根实时可操作入口与真机冷启验证（需先只读恢复 H4c / H5 / H6 / H6b / RTX 3050 / H7 共 6 组外部上游）**：在仓库根运行 `python3 exp_elevator_h5e/web/serve.py --port 8190` 后访问 `/exp_elevator_h5e/web/index.html`（附加 `?bench=1&compareRtx3050=1` 一键运行基准并输出向前兼容 `h5c_gpu_bench_report_v1` JSON，内置未修改的 H5d / H5c / H5b / H4d 四重独立回退入口）

---

## 1. 正常画幅结论、保留与放弃的方案、剩余风险（先看结论）

### 1.1 正常画幅（1280×720）核心结论

1. **在不修改任何旧目录（H4 / H4b / H4d / H5b / H5c / H5d）的前提下，H5d 拆解出的 P0/P1 冷启与首入优化全部落地并经同机前后实测验证（Input Audit `10/10` + Eval/Bench `10/10` + 录屏 `1/1` 全 PASS）**：
   - **优化 A（`planet_orbit_h5e` `#define` 精简拆分 + `KHR_parallel_shader_compile` 非阻塞两阶段协议）**：
     - 将原 `planet_orbit_h5b.frag.glsl`（`19,329` 字符、`25` 阶 `vnoise3`）拆分为 `#define H5E_HAS_ALBEDO_TEX` / `#define H5E_ENABLE_GLOBAL_TETHER` 编译期变体：**`planet_orbit_h5e_display`** 有效字符降至 `18,604`（`-3.75%`，剔除 5 阶死程序化地形分支，`vnoise3` 展开阶数 **`25 → 20 / -20%`**），**`planet_orbit_h5e_true_geo`** 有效字符降至 **`14,582`（`-24.56%`**，再完整剔除全局缆线与 3 个针尖眩光分支）；
     - 双变体相对原 `planet_orbit_h5b` 逐像素对比均达到 **`MAE = 0.000`（`max_rgb_diff = 0`，`921,600 px` 全零偏差）**；
     - 启动期仅同步编译当前视图所需的 1 套精简着色器（将 `planet_orbit_h5e_true_geo`、`planet_orbit_h5b_depth`、`coast_launch_h5e` 交由 `H5eParallelCompile`：硬件支持 `KHR_parallel_shader_compile` 时在空闲期异步预热并用 `COMPLETION_STATUS_KHR` 轮询；本机 SwiftShader 不支持时优雅降级按需懒编并如实上报 `parallelCompileUsed: false`）；
     - **同机冷启实测收益（云端 SwiftShader）**：启动期着色器编译耗时从 **H5d `475.8 ms`（3 套程序）骤降至 H5e `19.0 ms`（独享基准 `16.9 ms`，1 套精简程序），降幅 `-96.01%`（`25.0×`）**；冷启页面到首帧就绪墙钟从 **`2,387.35 ms` 降至 `438.78 ms`（`-81.6%` / `5.44×`）**；同步渲染 P50 亦受益于剔除死分支（Tier 1 全球 `680.85 → 586.05 ms`、Tier 2 逼近 `1,327.70 → 1,119.60 ms`）。
   - **优化 B（独立 Web Worker GLB 解析 + 并行 `ImageBitmap` 零拷贝回传）**：
     - [`h5e_glb_worker.js`](./web/js/h5e_glb_worker.js) 与 [`h5e_glb_worker_client.js`](./web/js/h5e_glb_worker_client.js) 仅在首次进入 Tier 2/3 时懒创建 Worker 池（冷启 Tier 1 与静态 Tier 0 保持 **`0` Worker、`0 B` 额外下载**），通过 `Transferable ArrayBuffer` 将 GLB 二进制解析、节点矩阵求解与 28 张内嵌 PBR 贴图的 `Promise.all(createImageBitmap)` 全部移出主线程并零拷贝回传（Tier 2 首入零拷贝回传 `5,791,684 B` + `28` 张 `ImageBitmap`）；
     - **同机对照实测**：Tier 2 首入**主线程阻塞解析耗时**从 H5d 基线 **`414.8 ms` 压降至 H5e `209.1 ms`（`-49.59%`）**（`974.1 ms` 解析与贴图解码移至后台 Worker 执行；且关闭 Worker 回退 `?worker=0` 或模拟 Worker 异常 `?simulateWorkerFailure=1` 均平滑退回主线程同步加载、渲染与 Worker ON 严格 **`MAE = 0.000`、`max_rgb_diff = 0`**）；同时诚实指出：在云端 2 vCPU 受限环境下，总墙钟由 `960.0 ms` 变为 `991.3 ms`（`+3.26%`，因主线程与 2 个 Worker 共享仅有的 2 核），而多核真机与 D3D11 编译降幅待真机 `?bench=1` 实测确认。
2. **零拷贝按需接入 H7 海岸攀爬器 4.0 s @ 24 fps 实时发射层（Tier 0 活起来）**：
   - 新增 `serve.py` 第 11 组只读上游挂载 `/exp_elevator_h7/*`（严禁拷贝任何 H7 PNG 或 MP4），由 [`coast_launch_h5e.frag.glsl`](./web/shaders/coast_launch_h5e.frag.glsl) 以整数像素 `texelFetch` 精确复现 H7 `refl + shadow + climber` 三通道合成公式，**全程仅占 `4 / 16` 个纹理单元**（远低于 `maxTextureUnits <= 16` 门禁），同时无缝叠合于 **H6b C 档默认** 与 **B 档纯 3D+F1 对照**；
   - **画质与 `0 LSB` 零污染门禁全过**：
     - 抽检双镜 6 关键帧（`f000 / f015 / f036 / f042 / f056 / f075`）及 Tier B `f042` 共 **13 组实拍**：动态包络外静底像素相对静态 H6b 底图 **13/13 严格 `0 LSB`（`max_rgb_diff = 0`，零闪烁）**；全画幅相对 H7 离线参考与上游预导出 PNG 误差 **`MAE ≤ 0.000003`、`max_rgb_diff ≤ 1`**（其中镜 1 `f056/f075` 与镜 2 `f036/f042/f056/f075` 共 6 帧达 **100% 比特零误差 `0 px`**）；关闭动态层开关后严格 **`0 LSB`** 还原静态底图并释放全部动态纹理句柄；
     - **`+8.0 m` 平台升位安全拦截（`CE-H5E-1`）**：当 `coastDeckState === "upgraded_26_5m"` 时自动禁用发射叠加、保持静态 `+8.0 m` 底图 **`0 LSB`** 杜绝基线阴影错叠穿帮，并在 HUD 弹出明确警示与一键 **「切回基准 18.5 m 并发射」** 按钮（实测自动恢复 PASS）；
   - **按需隔离、跨层任务协同与 3 轮零泄漏闭环**：
     - 冷启 Tier 1 恒定 **`141,356 B`**（`0` GLB / `0` H6b / `0` H7 / `0` Worker）；静态进入 Tier 0 海岸 **H7 下载严格 `0 B`**、轨道 GLB **`0 B`**；点击发射后仅按需下载当前镜号紧 ROI（镜 1 **`624,458 B` = `0.596 MB`** / 镜 2 **`1,005,077 B` = `0.959 MB`**，轨道 GLB 仍恒为 `0 B`）；
     - 跨四层联动统一任务态（`coastal_launch → orbital_transit → ring0_crossing → docked_hold`），离开 Tier 0 即时释放 3 张 H7 动态纹理（句柄 `301 → 298`），进入 Tier 3 复用唯一攀爬器（`climber_body = 1`），穿环中途（`t = 4.60 s`）往返海岸发射像素 **`max_rgb_diff = 0`**；3 轮发射 + 四层往返句柄恒定 **`298 → 298`（峰值 `301`）**，全页 `disposeAndVerify()` 后句柄、RAF 与 Web Worker 全部归零（`totalRemainingHandles = 0, activeRafCount = 0, activeWorkerCount = 0, zeroLeak = true`）。

### 1.2 保留与放弃的方案

| 维度 | 保留方案（本轮采用） | 放弃方案与理由 |
| :--- | :--- | :--- |
| **行星着色器优化** | 在 `exp_elevator_h5e/` 内独立维护 `planet_orbit_h5e.frag.glsl` `#define` 精简变体，启动期仅同步编译活跃 1 套，其余交由 `H5eParallelCompile` 异步/懒编译 | 严禁改动 H5b 原着色器；放弃牺牲画质删减云层/大气散射（坚持 **`MAE = 0.000`** 视觉等价） |
| **GLB Worker 卸载** | 仅在进入 Tier 2/3 时懒启 `min(4, max(2, cores))` Worker 池，Transferable 零拷贝传输几何与 Worker 并行 `createImageBitmap`；保留 `?worker=0` 与异常同步回退 | 放弃在页面启动期预创建 Worker（避免污染冷启资源预算）；放弃在 Worker 内部用 OffscreenCanvas 重写整套 WebGL2 渲染器（改动面过大且风险高） |
| **H7 海岸发射合成** | `serve.py` 第 11 只读挂载零拷贝读取 H7 紧 ROI PNG + 3 纹理复用的整数像素 `texelFetch` 片元合成（`4/16` 纹理单元），严格 `0 LSB` 静底冻结 | 严禁拷贝 H7 PNG 序列或 MP4 进本分支；放弃把 96 帧同时上传为 288 张 GPU 纹理（会造成巨大显存峰值）；放弃用双线性过滤采样 ROI 边缘（会污染 ROI 外静底像素破坏 `0 LSB`） |
| **升位 `+8.0 m` 兼容策略** | 检测 `coastDeckState === "upgraded_26_5m"` 自动禁止 H7 发射并弹出警示 + 一键切回 `base_18_5m` 并发射 | 严禁把 H7 基线锚座 Holdout 与投影硬叠到升位 `+8.0 m` 平台上制造穿帮 |

### 1.3 剩余风险与诚实边界

1. **RTX 3050 真机 D3D11 冷编译降幅与 `KHR_parallel_shader_compile` 实测收益待真机复测**：本云端 Linux VM 为 2 vCPU 无物理 GPU（SwiftShader 实测 `KHR_parallel_shader_compile.supported = false`）；虽然本轮已测得 SwiftShader 启动编译 `475.8 → 19.0 ms (-96.0%)`、有效字符降 `3.75%–24.56%`、`vnoise3` 降 `20%`，且 `?bench=1` JSON 100% 向前兼容 `h5c_gpu_bench_report_v1`，但 **ANGLE D3D11/FXC 上 `planet_orbit_h5e` 相对旧 `1,193.8 ms` 的实际降幅与 `KHR_parallel_shader_compile` 后台预热实测值，以及 6 核/12 线程 CPU 上 Web Worker 的墙钟提速，仍须在真机跑一次 `?bench=1` 最终确认**。
2. **多硬件与浏览器覆盖边界**：已实测桌面独显 **RTX 3050 Laptop GPU**（只读 H5c 基线存档 `2560×1313 @ 170 Hz`）+ 本机 **SwiftShader CPU**（`1280×720`）；**H5e 在 RTX 3050 上的新版实测、集成核显（iGPU）、Apple Silicon、移动端 GPU 及非 Chromium 浏览器仍为未测项**。
3. **H7 发射序列绑定于基线 `base_18_5m` 锚座**：若玩家未来需要在 `+8.0 m` 升位平台上也能发射攀爬器，需 05 线补渲一套针对 `upgraded_26_5m` 几何 Holdout 与接触影的 H7b 动态层。
4. **真人主观观感签收**：全部量化门禁、拼版与无字接力录屏均经主控目视核验通过，最终定档与观感**待真人反馈**。

---

## 2. 实测、估算、主观判断与未测项四分表

| 分类 | 内容与严格口径说明 |
| :--- | :--- |
| **【实测（Measured）】** | • **12 组上游与 13 挂载服务审计（`10/10 PASS`）**：`127/127` 锁定文件 + H7 全部 **`267/267` 张紧 ROI PNG**（镜 1 `160` 张 `624,458 B` + 镜 2 `107` 张 `1,005,077 B`）磁盘/字节/IHDR 100% 核验通过；`0` 上游二进制/大图/H7/RTX3050 复制；`serve.py` 13 挂载（含 JS Worker MIME、4 回退入口 `HTTP 200`、`HTTP 403` 故障图）全过<br>• **同机 H5d vs H5e 冷启与 Worker 对照（Cloud SwiftShader `1280×720`）**：冷启着色器编译 **`475.8 → 19.0 ms`（`-96.01%`，独享基准 `16.9 ms`）**；冷启页面到就绪 **`2,387.35 → 438.78 ms`（`-81.6%`）**；`planet_orbit_h5e` 双变体与原 `planet_orbit_h5b` 像素差 **`MAE = 0.000` (`max_rgb_diff = 0`)**；Tier 2 首入主线程 GLB 解析阻塞 **`414.8 → 209.1 ms`（`-49.59%`）**，Worker 后台零拷贝回传 `5,791,684 B` + `28` 张 `ImageBitmap`（Worker 墙钟 `974.1 ms`、总墙钟 `960.0 → 991.3 ms`；`?worker=0` 与模拟失败回退渲染 `MAE = 0.000`）<br>• **H7 海岸实时发射 13 组关键帧与安全门禁**：静态 Tier 0 `h7DownloadBytes = 0 B`；发射按需拉取镜 1 `624,458 B` / 镜 2 `1,005,077 B`（轨道 GLB 恒 `0 B`，纹理单元 `4/16`）；13/13 关键帧 ROI 外静底严格 **`0 LSB`**、全画幅相对参考 **`MAE ≤ 0.000003` (`max_rgb_diff ≤ 1`，6 帧 `0 px` 偏差)**；动态 OFF 严格 **`0 LSB`** 还原；`+8.0 m` 升位自动拦截（`0 LSB`）+ 一键切回基准发射 PASS<br>• **跨层任务协同、3 轮零泄漏与 4 回退**：`coastal_launch → orbital_transit → ring0_crossing → docked_hold` 全通；穿环中途 `t=4.60 s` 往返海岸发射 **`max_rgb_diff = 0`**、`climber_body = 1`；3 轮发射 + 四层往返句柄 **`298 → 298`（峰值 `301`）**，离开 Tier 0 即释 3 张动态纹理，`disposeAndVerify()` 归零（`handles = 0, activeRafCount = 0, activeWorkerCount = 0, zeroLeak = true`）；H5d/H5c/H5b/H4d 回退均 `HTTP 200`<br>• **独享 `?bench=1` + RTX 3050 并排对比**：H5e SwiftShader（`1280×720`）vs RTX 3050 存档（`2560×1313 @ 170 Hz`，3.65× 像素）7 场景同步加速 **`223.80×–680.21×`**（像素归一化 **`816.25×–2,480.88×`**），Tier 1/2 SwiftShader 同步 P50 相对 H5d 提速 `13.9%–15.7%`<br>• **无字 720p30 海岸发射→穿环接力 MP4（`150` 帧 / `5.000 s`）**：`1,617,835 B`，独立 PyAV CPU 解码 **`284.85 fps`**，`verif = PASS`，`zeroLeak = true (workers = 0)`<br>• **干净目录 `file://` 离线审片核验**：0 报错、0 破图、全包通过 `sha256sum -c freeze.json.sha256` |
| **【推算/估算（Estimated）】** | • 在 RTX 3050（ANGLE D3D11）上延迟编译 `coast_launch_h5e`（原 `331.5 ms`）与 `planet_orbit_h5b_depth`（原 `18.3 ms`）并剥离 `planet_orbit_h5e` 5 阶死程序化地形分支后，预计冷启编译耗时可显著低于 H5c 实测的 `1,543.6 ms`（真实数值待真机实跑确认）<br>• 估算显存峰值（`94,330,964 B ≈ 89.96 MiB`；3 张 H7 紧 ROI 活跃纹理瞬态仅增加约 `~18–52 KB`）依据 VBO/IBO 与贴图尺寸推算 |
| **【主观判断（Subjective）】** | • 主控逐图核验 3 张实时 HUD 截图、13 组发射关键帧、4 张审片拼版及 8 格解码抽帧条：H7 攀爬器在 H6b Style E 油画海天中点火升空、穿过八边形张力环前壁遮挡与底部海湾水影位置精准贴合且背景毫无闪烁；`+8.0 m` 升位安全拦截提示清晰明确；无字 5 秒接力短片从赤道海岸点火到近地穿环连贯自然 |
| **【未测项（Untested）】** | • **H5e 在 RTX 3050 真机上的 D3D11 新版冷编译降幅、`KHR_parallel_shader_compile` 空闲预热实测值及多核 Worker 墙钟提速**：**待真机跑 `?bench=1` 复测**<br>• **集成核显（iGPU）、Apple Silicon、移动端 GPU 及非 Chromium 浏览器（Firefox / Safari / Edge）**：**未测**<br>• **真人视觉审片与交互体感签收**：**待真人反馈** |

---

## 3. H5d 基线 vs H5e 优化版同机冷启与 Tier 2 首入对照（Cloud SwiftShader 实测）

> **口径声明**：下表来自 [`deliverables/h5e_coldstart_h5d_vs_h5e_comparison.json`](./deliverables/h5e_coldstart_h5d_vs_h5e_comparison.json)，四组均在同一云端 Linux 2-vCPU SwiftShader 环境以独立无缓存（`cache: 'no-store'`）浏览器上下文连续实测；真机 RTX 3050 D3D11 新版收益标注为**待真机验证**。

| 指标 | H5d 基线（未改） | H5e 优化版（Worker ON · 默认） | H5e 回退对照（`?worker=0`） | H5e 相对 H5d 实测变化 | RTX 3050 真机 D3D11 口径 |
| :--- | ---: | ---: | ---: | :---: | :--- |
| **冷启网络下载字节（Tier 1）** | `141,356 B` | **`141,356 B`** (`0` GLB / `0` H6b / `0` H7) | `141,356 B` | `0 B`（严守门禁） | 同左（`141 KB`） |
| **冷启同步编译管线数 / Worker 数** | `3` 管线 / `0` W | **`1` 精简管线 / `0` W**（3 套延迟/异步） | `1` 精简管线 / `0` W | **`-2` 同步管线** | 硬件支持时后台 `KHR_parallel_shader_compile` |
| **冷启着色器编译耗时 (`capturedPlayerBootTotalMs`)** | `475.8 ms` | **`19.0 ms`**（独享基准 **`16.9 ms`**） | `14.5 ms` | **`-456.8 ms (-96.01%)`** | 旧 H5c 实测 `1,543.6 ms`；H5e 新版**待真机复测** |
| **冷启页面到首帧就绪墙钟 (`wallBootToReadyMs`)** | `2,387.35 ms` | **`438.78 ms`** | `428.0 ms` | **`-1,948.57 ms (-81.6%)`** | **待真机复测** |
| **`planet_orbit` 有效字符 / `vnoise3` 展开阶** | `19,329` / `25` 阶 | Display `18,604` / **`20` 阶**；TrueGeo **`14,582`** | 同左 | 字符 **`-3.75% / -24.56%`**；噪点 **`-20%`** | 双变体像素对比 **`MAE = 0.000`** |
| **Tier 2 主线程 GLB 解析阻塞 (`MainThreadBlockingMs`)** | `414.8 ms` | **`209.1 ms`**（零拷贝 `5.79 MB + 28 Bitmaps`） | 主线程同步回退 *(注 1)* | **`-205.7 ms (-49.59%)`** | 多核真机（6C/12T）主线程阻塞更低（**待复测**） |
| **Tier 2 后台 Worker 解析+解码耗时 (`WorkerWallMs`)** | `0 ms`（全在主线程） | **`974.1 ms`**（其中贴图解码 `945.9 ms`） | `0 ms` | 解析与 28 张 PNG 解码移出主线程 | 6C/12T 硬件预计并发显著降墙钟（**待复测**） |
| **Tier 2 首入总墙钟 (`totalTier2FirstEntryMs`)** | `960.0 ms` | `991.3 ms` *(2 vCPU 共享核)* | `3,928.3 ms` | `+31.3 ms (+3.26%)`（2 核受限） | 旧 H5c 实测 `2,684.7 ms`；H5e 新版**待真机复测** |
| **渲染视觉等价性（vs H5b / vs Worker OFF）** | 基线 | **`MAE = 0.000` (`max_rgb_diff = 0`)** | **`MAE = 0.000`** | **100% 比特等价** | — |

> *注 1*：在 `?worker=0` 与 `?simulateWorkerFailure=1` 同步回退模式中，4 个并发 `Promise.all` GLB 加载在单主线程中串行抢占并累加等待时间（总墙钟 `3,928.3 / 4,094.2 ms`，各 promise 叠加和 `15,036.1 / 15,765.0 ms`），且均零报错完成渲染并与 Worker ON 画面严格 `max_rgb_diff = 0`。

---

## 4. H7 海岸攀爬器 4 秒紧 ROI 实时发射画质与零污染实测账本

| 抽检项（Shot / 档位 / 帧号） | 发射阶段与海拔 `y` | 纹理单元 | ROI 外静底像素数 & 最大差 | ROI 内像素数 & 相对 H7 离线参考 `MAE / max` | 全画幅相对 H7 参考 `MAE / max / >0 px` | 相对 H7 预导出 PNG `MAE` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Shot 1 · Tier C · `f000`** | 停泊抱轨 `17.5 m` (含水影) | `4 / 16` | `917,662 px` · **`0 LSB`** | `3,938 px` · `0.000593 / 1` | `0.000003 / 1 / 5 px` | `0.000003` |
| **Shot 1 · Tier C · `f015`** | 制动释放 `17.5 m` (含水影) | `4 / 16` | `917,646 px` · **`0 LSB`** | `3,954 px` · `0.000590 / 1` | `0.000003 / 1 / 5 px` | `0.000003` |
| **Shot 1 · Tier C · `f036`** | 加速穿环 `29.0 m` | `4 / 16` | `920,112 px` · **`0 LSB`** | `1,488 px` · `0.000448 / 1` | `0.000001 / 1 / 1 px` | `0.000001` |
| **Shot 1 · Tier C · `f042`** | 张力环前壁 3D 遮挡 `36.5 m` | `4 / 16` | `920,503 px` · **`0 LSB`** | `1,097 px` · `0.000304 / 1` | `0.000000 / 1 / 1 px` | `0.000000` |
| **Shot 1 · Tier C · `f056`** | 开阔升空 `61.3 m` | `4 / 16` | `918,857 px` · **`0 LSB`** | `2,743 px` · **`0.000000 / 0`** | **`0.000000 / 0 / 0 px`** | *(离线同源合成)* |
| **Shot 1 · Tier C · `f075`** | 高空加速末段 `111.25 m` | `4 / 16` | `918,760 px` · **`0 LSB`** | `2,840 px` · **`0.000000 / 0`** | **`0.000000 / 0 / 0 px`** | **`0.000000`** |
| **Shot 2 · Tier C · `f000`** | 近景停泊 `17.5 m` | `4 / 16` | `914,221 px` · **`0 LSB`** | `7,379 px` · `0.000316 / 1` | `0.000003 / 1 / 7 px` | `0.000003` |
| **Shot 2 · Tier C · `f015`** | 近景释放 `17.5 m` | `4 / 16` | `914,219 px` · **`0 LSB`** | `7,381 px` · `0.000316 / 1` | `0.000003 / 1 / 7 px` | `0.000003` |
| **Shot 2 · Tier C · `f036`** | 近景入环 `29.0 m` | `4 / 16` | `916,337 px` · **`0 LSB`** | `5,263 px` · **`0.000000 / 0`** | **`0.000000 / 0 / 0 px`** | **`0.000000`** |
| **Shot 2 · Tier C · `f042`** | 近景张力环遮挡 `36.5 m` | `4 / 16` | `919,053 px` · **`0 LSB`** | `2,547 px` · **`0.000000 / 0`** | **`0.000000 / 0 / 0 px`** | **`0.000000`** |
| **Shot 2 · Tier C · `f056`** | 近景出环升空 `61.3 m` | `4 / 16` | `914,860 px` · **`0 LSB`** | `6,740 px` · **`0.000000 / 0`** | **`0.000000 / 0 / 0 px`** | *(离线同源合成)* |
| **Shot 2 · Tier C · `f075`** | 已出画顶（全静底） `111.25 m` | `4 / 16` | `921,600 px` · **`0 LSB`** | `0 px` · **`0.000000 / 0`** | **`0.000000 / 0 / 0 px`** | **`0.000000`** |
| **Shot 1 · Tier B · `f042`** | 纯 3D+F1 对照底图同源叠加 | `4 / 16` | `920,503 px` · **`0 LSB`** | `1,097 px` · `0.000304 / 1` | `0.000000 / 1 / 1 px` | `0.000000` |
| **动态层 OFF 还原（S1-C）** | 立即释放 3 张动态纹理 | `1 / 16` | `921,600 px` · **`0 LSB`** | `dynamicTexHandles = 0` | **`0.000000 / 0 / 0 px`** | — |
| **升位 `+8.0 m` 拦截 (`CE-H5E-1`)** | 拒绝错叠基线阴影 + 一键恢复 | `1 / 16` | `921,600 px` · **`0 LSB`** | `launchBlockedByDeckUpgrade = true` | 相对 H6b `+8.0 m` **`0 LSB`** | — |

---

## 5. RTX 3050 硬件基线 vs H5e SwiftShader 七场景对照与无字接力录屏

### 5.1 七场景基准对照（保持 `schemaVersion: "h5c_gpu_bench_report_v1"` 向前兼容）

| 场景（7/7 匹配 Draws） | Draws (`rAF/Sync`) | H5e SwiftShader `1280×720`<br>方法 B 同步 `p50` (ms) | RTX 3050 存档 `2560×1313`<br>`rAF p50` / `TimerQuery GPU p50` | RTX 3050 存档<br>同步 `p50` (ms) | 同步加速倍率<br>（原始 / `3.65×` 像素归一化） |
| :--- | :---: | ---: | :---: | ---: | ---: |
| **1. T0 Coast Shot 1 (H6b C)** | `1 / 1` | `201.05 ms` | `5.90 ms` / **`0.169 ms`** | `0.65 ms` | **`309.31×` / `1,128.12×`** |
| **2. T1 Global `u=0.0`** | `1 / 1` | **`586.05 ms`** *(较 H5d `-13.9%`)* | `5.90 ms` / **`0.761 ms`** | `1.60 ms` | **`366.28×` / `1,335.90×`** |
| **3. T2 Approach `1800 m`** | `11 / 20` | **`1,119.60 ms`** *(较 H5d `-15.7%`)* | `5.90 ms` / **`2.155 ms`** | `3.60 ms` | **`311.00×` / `1,134.29×`** |
| **4. T3 Overview `t=1.0 s`** | `22 / 42` | `615.45 ms` | `5.90 ms` / **`1.162 ms`** | `2.75 ms` | **`223.80×` / `816.25×`** |
| **5a. T3 Crossing `t=4.8 s` Off** | `22 / 62` | `3,026.95 ms` | `5.90 ms` / **`2.615 ms`** | `4.45 ms` | **`680.21×` / `2,480.88×`** |
| **5b. T3 Crossing `t=4.8 s` Auto** | `22 / 62` | `3,111.45 ms` (`+84.50 ms / +2.79%`) | `5.90 ms` / **`2.767 ms`** (`+0.152 ms / +5.81%`) | `4.65 ms` | **`669.13×` / `2,440.47×`** |
| **6. T3 Docked `t=9.6 s`** | `22 / 62` | `1,301.25 ms` | `5.90 ms` / **`1.671 ms`** | `3.30 ms` | **`394.32×` / `1,438.17×`** |

### 5.2 无字 720p30 海岸发射→近地穿环接力录屏（PyAV `libx264` CRF=18 `+faststart`）

| 录屏文件 | 时长 / 帧数 | 字节大小 | 离线软件采集耗时 | PyAV 编码耗时 | 独立 PyAV CPU 解码速率 *(独立指标)* | 分段与验证内容 |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| `h5e_coast_launch_to_ring_relay_720p30.mp4` | `5.000 s` / `150 f` | `1,617,835 B` | `441.09 s` | `10.62 s` | `284.85 fps` | `f000–069` H7 海岸发射(`h7f=0→82`, `dynTex=3`) → `f070–094` Tier 1 全球(`dynTex=0`) → `f095–119` Tier 2 逼近 → `f120–149` Tier 3 穿环(`t=4.40→5.37 s`, `RingAuto=1.0`, `climber_body=1`)，`verif=PASS` |

---

## 6. 成本、返工、人工干预与环境账本

- **运行所需下载字节（实测）**：
  - 冷启 Tier 1 全球：**`141,356 B`**（`0` GLB / `0` H6b / `0` H7 / `0` Worker）；
  - 仅进入静态 Tier 0 海岸 Shot 1（H6b C 720p）：**`1,868,600 B`**（H7 仍为 **`0 B`**，轨道 GLB **`0 B`**）；
  - 点击发射（按需加载紧 ROI 动态层）：镜 1 追加 **`+624,458 B`**（`0.596 MB` + 清单 `58,666 B`），镜 2 追加 **`+1,005,077 B`**（`0.959 MB` + 清单 `47,460 B`），轨道 GLB 恒为 **`0 B`**；
  - 进入全四层轨道默认态（含近环结构图）：合计约 **`10.05 MB`**（未发射）或 **`10.7 MB`**（含镜 1 发射）。
- **生成与验证耗时（本机 2 核 CPU 实测）**：
  - 12 组上游与 267 张 H7 ROI 输入审计（`verify_h5e_inputs.py`）：`< 3 s`（`10/10 PASS`）；
  - 同机冷启/Worker/H7 发射/3 轮零泄漏 QA（`run_h5e_eval.py --phase checks`）：`149.21 s`（`4/4 PASS`）；
  - 独享 CPU `?bench=1` + RTX 3050 对比（`run_h5e_eval.py --phase bench`）：`306.20 s`（`10/10 PASS`）；
  - 150 帧无字 720p30 海岸发射→穿环接力录屏采集与 PyAV 编码：`441.09 s + 10.62 s`（`all_gates_passed = true`）。
- **返工次数**：**0 次**（输入审计 `10/10`、功能与 H5d vs H5e 同机对照 + 独享 `?bench=1` `10/10`、150 帧无字录屏 `1/1` 全部一次通过）。
- **人工干预**：任务执行全程 **0 次**人工介入。
- **验证环境**：Linux `6.18.65-x86_64`（Ubuntu 24.04 VM，2 vCPU / 7.8 GiB RAM，无物理 GPU）、Python `3.12.16`、Node.js `22`、Playwright `1.65.2`、Pillow `13.0.0`、PyAV `19.0.2`、HeadlessChrome `159.0.8154.6`（`ANGLE Vulkan 1.3.0 SwiftShader` 软件 WebGL2）；真实硬件对照存档来自 `exp/gpu-bench-hw-rtx3050 @ 3532398`（Windows 10 / RTX 3050 Laptop GPU / Chrome `158.0.8127.38`）。
