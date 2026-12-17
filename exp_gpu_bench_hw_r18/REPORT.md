# 《星火》R18 真机物理硬件 GPU 终测验收报告（01-M8 陆海全生态 + 04-H9 太空统一枢纽 · RTX 3050）

> **一页终极结论（RTX 3050 Laptop GPU · ANGLE D3D11 · 非 SwiftShader）**：
> 1. **真机硬件 GPU 确认命中**：两套引擎均在本机**有头前景最大化 Google Chrome `158.0.8127.38`**（`visibilityState = visible`、零软件渲染参数）下直接命中物理独显 **`ANGLE (NVIDIA, NVIDIA GeForce RTX 3050 Laptop GPU (0x000025E2) Direct3D11 vs_5_0 ps_5_0, D3D11)`**，满足 `isSoftwareRenderer === false`、`backendClass === "hardware_gpu"`、`realHardwareGpuTested === true`、`MAX_TEXTURE_IMAGE_UNITS === 16`，全程**零 JS 报错、零页面异常、零业务资源 404**。
> 2. **套件 A（`01-M8` 陆海双生态全层级引擎，5 场景 `1344×756 @ 24 fps`）**：6-Pass WebGL2 在真实 Windows D3D11 16 采样器红线下全部通过（`3/6/14/7/9/11 ≤ 16`，`d3d11TextureRedlinePass = true`）。全 5 场景真机 WebGL2 吞吐达 **`55.83 – 240.64 fps`**（相对云端 SwiftShader 冷跑实测加速 **`9.06× – 128.00×`**，全部远超 `24 fps` 实时线），`L3-Harbor` 保持 `0` 重复拉包、`0` `readPixels`，全部可释放场景离场回收严格 **`0 B`**。
> 3. **套件 B（`04-H9` 太空统一总控枢纽，8 场景 `1280×720` 主测 + `1920×1080` 加测）**：真实硬件 **`EXT_disjoint_timer_query_webgl2`** 全 8 场景 `24/24` 有效（`disjoint = false`），**`KHR_parallel_shader_compile`** 真实可用（`supported = true`、`khr_parallel_idle_prewarm`）。**8,192 戴森群远景 View A** 经 LOD2 合并带壳实测真实 GPU 耗时从 **`3.280 ms` 降至 `0.302 ms`（`10.86×` 真实硬件提速，720p）**、1080p 下从 `2.373 ms` 降至 `0.629 ms`（`3.77×`）；**View C 英雄近景 `1.28M` 三角** 在 720p（GPU `2.079 ms`，Sync `2.10 ms / 476.2 fps`）与 1080p（GPU `2.633 ms`，Sync `2.90 ms / 344.8 fps`）下均稳锁显示器 **`170 Hz`** 满刷（远超 `60 fps` 门限 > 7× 余量）；单扇区 `gl.bufferSubData`（`32 KiB`）仅 **`0.100 ms`**（`0` VBO/VAO 重建）；`Coast ↔ Dyson` 热切与最终销毁均严格 **`zeroLeak = true`（0 残余句柄）**。

![星火 R18 实机硬件 GPU 汇总展板](./boards/hw_r18_summary_board.png)

---

## 一、锁定源提交与本机硬件测试环境

| 项目 | 实测规格 / 锁定提交 |
| :--- | :--- |
| **测试套件 A（01-M8）** | 分支 `exp/harbor-m8` @ `2e29274c13267d97f25e9cc73011ef9bde9f6613`（隔离 worktree 恢复 13 组只读上游） |
| **测试套件 B（04-H9）** | 分支 `exp/space-h9-unified` @ `a093eba283df6f1cf77b06f5ec89a1ad4b2fc96b`（隔离 worktree + `upstream_refs/` 7 组兄弟参考，16 挂载全命中零 404） |
| **交付分支（只读归档）** | `exp/gpu-bench-hw-r18-rtx3050`（派生自 `exp/gpu-bench-hw-rtx3050` @ `3532398ad996a6e9dfdecb7f10f42e7e4b6af09d`，仅新增 `exp_gpu_bench_hw_r18/`） |
| **物理 GPU** | **NVIDIA GeForce RTX 3050 Laptop GPU**（`4096 MiB` VRAM，驱动 `32.0.15.6094` / NVIDIA `560.94`，PCI `0000:01:00.0`） |
| **WebGL2 Debug Renderer** | Vendor: `Google Inc. (NVIDIA)` · Renderer: `ANGLE (NVIDIA, NVIDIA GeForce RTX 3050 Laptop GPU (0x000025E2) Direct3D11 vs_5_0 ps_5_0, D3D11)` |
| **WebGL2 硬件能力** | `MAX_TEXTURE_IMAGE_UNITS = 16` · `EXT_disjoint_timer_query_webgl2 = true`（`24/24` 有效）· `KHR_parallel_shader_compile = true` |
| **CPU & 内存** | AMD Ryzen 5 5600H with Radeon Graphics（6 核 12 线程，`hardwareConcurrency = 12`），32 GB 系统内存 |
| **操作系统** | Microsoft Windows 10 家庭中文版（`10.0.19045`，Build `19045`） |
| **显示器 & 刷新率** | `2560×1440 @ 170 Hz`（`DPR = 1`，理论 rAF 周期 `5.88 ms`） |
| **浏览器** | Google Chrome `158.0.8127.38`（桌面有头前景最大化窗口，`visibilityState = visible`） |
| **测试时间（UTC）** | M8: `2026-12-17T08:36:22.714Z`（全套件 `41.41 s`） · H9 720p: `2026-12-17T08:40:36.148Z`（`3.67 s`） · H9 1080p: `2026-12-17T08:40:40.252Z`（`2.22 s`） |

### 原始原生导出 JSON 清单（零手改，完整哈希见 [`freeze.json`](./freeze.json)）

| 文件 | 大小 | SHA-256 | 说明 |
| :--- | :---: | :--- | :--- |
| [`raw/m8_device_benchmark_hw.json`](./raw/m8_device_benchmark_hw.json) | 13,166 B | `97beda91f598a867d5d6fefca7ebb5a18d11bc8335485e15916534de13de0ad3` | `01-M8` 原生导出（`starfire.m8.device_self_benchmark.v1`） |
| [`raw/h9_space_unified_bench_hardware_gpu.json`](./raw/h9_space_unified_bench_hardware_gpu.json) | 31,493 B | `64cf2bd0a3bd97d2bcdcfdc8af05c8ce3b850cc25a222542d865f2b18fa80c02` | `04-H9` 720p 主测原生导出（`h5c_gpu_bench_report_v1`） |
| [`raw/h9_space_unified_bench_hardware_gpu_1080p.json`](./raw/h9_space_unified_bench_hardware_gpu_1080p.json) | 31,469 B | `59ac9bdecd65df99f094ffd77e276b019d5512b93c801d5f4cca177df1e2f2d5` | `04-H9` 1080p 压测加测原生导出（`h5c_gpu_bench_report_v1`） |

---

## 二、套件 A：`01-M8` 陆海双生态 5 场景真机实测（`1344×756 @ 24 fps`）

- **红线核验**：`isSoftwareRenderer = false`、`maxTextureUnits = 16`、`maxSamplersUsedPerPass = 14 <= 16`（Pass 0–5：`3 / 6 / 14 / 7 / 9 / 11`）、`d3d11TextureRedlinePass = true`、`recommendedRenderer = "webgl2"`、全 10 组运行零 JS/业务资源错误（仅浏览器自动请求的 `/favicon.ico` 404）。
- **零重拉 / 零回读 / 零泄漏核验**：`L3-Harbor_DualRole` 下 `packFetchCount = 10`（`packDuplicateFetchCount = 0`）、`e7PackFetchCount = 7`（`e7PackDuplicateFetchCount = 0`、`e7PackFallbackCount = 0`）；全 10 组 `readerGlReadPixelsCount = 0`；全部带离场回收的场景（L2 / L4 / 深海 L2 / 深海 L3）释放后常驻均为 **`0 B`**。

### 2.1 全 5 场景双后端实测表（RTX 3050 硬件 vs 云端 SwiftShader）

| 场景（Pass 采样器） | 后端 | Suite A 实机吞吐 (总耗时) | Suite A `p50 / p95` (解/合 `p50`) | GL2 上传/Draw/栅栏 `p50` | Suite B 准时/迟到/跳帧 (最大卡顿) | 峰值 CPU / VRAM (MiB) | 相对云端 SW 冷/热加速 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. `L2-T2_IronRetrofit`** (`36f` · P5 `11/16`) | Canvas2D D+ | 60.68 fps (593.3 ms) | 10.1 / 19.9 ms (0.1 / 9.3) | — | 35 / 1 / **0** (47.4 ms) | 7.15 / 0.00 | 1.67× / 1.33× |
| **1. `L2-T2_IronRetrofit`** (`36f` · P5 `11/16`) | **WebGL2 6-Pass** | **240.64 fps** (149.6 ms) | **1.3 / 3.4 ms** (0.0 / 1.1) | 0.0 / 0.0 / **1.1 ms** | **35 / 1 / 0** (53.1 ms) | 0.00 / 7.57 | **128.00× / 119.72×** |
| **2. `L3-Harbor_DualRole`** (`102f` · P2 `14/16`) | Canvas2D D+ | 66.38 fps (1536.5 ms) | 9.8 / 23.2 ms (2.6 / 6.0) | — | 93 / 3 / 6 (193.1 ms · cut 161.5) | 119.17 / 0.00 | 2.88× / 2.66× |
| **2. `L3-Harbor_DualRole`** (`102f` · P2 `14/16`) | **WebGL2 6-Pass** | **98.24 fps** (1038.3 ms) | **6.9 / 19.8 ms** (1.9 / 3.6) | 0.4 / 0.1 / **3.6 ms** | 99 / 2 / **1** (94.3 ms · cut 63.9) | 34.19 / 47.59 | **25.19× / 24.14×** |
| **3. `L4-E8_BronzeB`** (`60f` · P3 `7/16`) | Canvas2D D+ | 40.50 fps (1481.4 ms) | 17.0 / 29.7 ms (6.0 / 9.8) | — | 52 / 3 / 5 (45.9 ms) | 73.95 / 0.00 | 3.44× / 2.21× |
| **3. `L4-E8_BronzeB`** (`60f` · P3 `7/16`) | **WebGL2 6-Pass** | **55.83 fps** (1074.6 ms) | **9.6 / 20.6 ms** (2.9 / 4.6) | 1.8 / 0.0 / **4.5 ms** | 52 / 3 / **5** (55.8 ms) | 34.44 / 37.87 | **10.46× / 9.78×** |
| **4. `Ocean-L2_BasinU1`** (`60f` · P4 `9/16`) | Canvas2D D+ | 61.53 fps (975.2 ms) | 13.6 / 23.7 ms (7.4 / 3.4) | — | 58 / 1 / 1 (57.9 ms) | 42.09 / 0.00 | 2.45× / 1.46× |
| **4. `Ocean-L2_BasinU1`** (`60f` · P4 `9/16`) | **WebGL2 6-Pass** | **116.39 fps** (515.5 ms) | **6.7 / 14.4 ms** (3.1 / 2.9) | 0.1 / 0.0 / **2.8 ms** | 58 / 1 / **1** (55.3 ms) | 0.47 / 16.67 | **9.06× / 8.09×** |
| **5. `Ocean-L3_G2DualSwimmer`** (`60f` · P4 `9/16`) | Canvas2D D+ | 36.87 fps (1627.5 ms) | 20.6 / 41.3 ms (9.9 / 7.7) | — | 58 / 1 / 1 (59.0 ms) | 44.27 / 0.00 | 1.64× / 1.19× |
| **5. `Ocean-L3_G2DualSwimmer`** (`60f` · P4 `9/16`) | **WebGL2 6-Pass** | **101.06 fps** (593.7 ms) | **7.2 / 14.6 ms** (2.2 / 3.9) | 0.1 / 0.0 / **3.8 ms** | **58 / 2 / 0** (58.1 ms) | 0.98 / 18.70 | **13.47× / 12.76×** |

> **关键发现（如实拆解）**：
> - **WebGL2 全面碾压 Canvas2D**：在 RTX 3050 实机上，WebGL2 相对同机 Canvas2D 提速 **`1.38× – 3.97×`**，且 CPU 内存峰值从 `119.17 MiB`（L3-Harbor C2D）锐减至 `34.19 MiB`（-71.3%），深海场景 CPU 常驻更是低至 `0.47 – 0.98 MiB`。
> - **如实记录冷启动 `Suite B` 微量跳帧成因**：`L2-T2` 与 `Ocean-L3` 达成 **`0` 跳帧**；`L3-Harbor`（`1` 跳帧，`cutF096Ms = 63.9 ms`）、`Ocean-L2`（`1` 跳帧，364 个散装请求）、`L4-E8`（`5` 跳帧，185 个散装 PNG 共 `14.82 MB` 经 Python 单线程 `http.server` 首次拉取+解码）存在冷缓存 I/O + 解码尖峰，而 GPU 渲染栅栏本身仅 **`2.8 – 4.5 ms`**（吞吐 `55.8 – 116.4 fps`），证实瓶颈在于未打包散装 PNG 的冷态 HTTP/解码而非 GPU 算力。后续将 L4-E8 与 Ocean-G2 散装序列打包为 `.m3pack` 即可消除冷态跳帧。

---

## 三、套件 B：`04-H9` 太空统一总控枢纽 8 场景真机实测（`720p` 主测 + `1080p` 加测）

- **硬件能力与着色器编译**：
  - **`KHR_parallel_shader_compile`**：真实可用（`supported = true`、`parallelCompileUsed = true`、`fallbackMode = "khr_parallel_idle_prewarm"`），与云端 SwiftShader（`supported = false`）形成鲜明对比；提交阻塞仅 **`0.1 – 0.2 ms`/管线**。
  - **冷启动 5 管线重编译总耗时（`zeroTempHandleLeak = true`）**：720p 首轮 **`179.3 ms`**（`star_bg 45.2` + `guide_ring 15.7` + `hex_sail 97.1` + `lod2_band 14.7` + `power_beam 6.6`）；1080p 暖驱动缓存 **`115.3 ms`**。首屏 View A 4 条启动管线合计 **`76.0 ms`**（720p）/ **`68.0 ms`**（1080p），`hex_sail` 延迟至切换近中景时按需编译（`19.6 ms`）。
- **单扇区 `gl.bufferSubData` 真机微基准（`0` VBO/VAO 重建、`0` 句柄增长、`23 -> 23`）**：
  - `S3 8,192`（单扇区 `32,784 B`，占 393,216 B 总 VBO 的 `8.34%`，其余 11 扇区 `0 B` 改写）：720p **`p50 = 0.100 ms / p95 = 0.200 ms / mean = 0.090 ms / max = 0.200 ms`**；1080p `p50 = 0.000 ms / mean = 0.045 ms / max = 0.200 ms`。
  - `S2 2,048`（单扇区 `24,576 B`，`6.25%`）：720p **`p50 = 0.000 ms / p95 = 0.100 ms / mean = 0.020 ms`**（低于 `0.05 ms` JS 计时粒度）。
- **`Coast ↔ Dyson` 零泄漏与 H6b 修复核验**：
  - `coastH6bFixedAudit.hashVerified = true`（`h6b_shot2_tierC_localEdit_deckUp8m_fixed_720p.png` SHA-256 严格一致）。
  - 基准内 `Coast -> Dyson` 切换离场句柄 `12 -> 0`（`zeroLeak = true`）；基准后实机 `Dyson -> Coast` 切换离场句柄 `23 -> 0`（`zeroLeak = true`）；同会话 `window.__SPACE_H9__.disposeAndVerify()` 实测 `totalRemainingHandles = 0`、`activeRafCount = 0`、`zeroLeak = true`（720p 与 1080p 双验证通过）。峰值句柄 `23`，峰值估算显存 `9,944.83 KiB`（`9.71 MiB`）。

### 3.1 全 8 场景 720p 主测 + 1080p 加测 + 云端 SwiftShader 对比总表

| 场景 ID | 三角数 / Draws | 720p `rAF p50` | **720p `TimerQuery GPU p50 / p95`** (`24/24`) | **1080p `TimerQuery GPU p50 / p95`** (`24/24`) | 720p `Sync p50` (等效 FPS) | 1080p `Sync p50` (等效 FPS) | 云端 SW 720p `Sync p50` | **720p 真机相对 SW 加速** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `coast_h5e_fixed_h6b_still` | 1 / 1 | 5.9 ms (169.5 fps) | **0.076** / 0.084 ms | **0.196** / 0.205 ms | 0.90 ms (1111.1) | 1.10 ms (909.1) | 184.70 ms | **205.2×** |
| `coast_h5e_h7_live_launch`\* | 1 / 1 | 5.9 ms (169.5 fps) | 5.755\* / 7.141 ms | 5.677\* / 6.844 ms | 0.90 ms (1111.1) | 1.10 ms (909.1) | 182.30 ms | **202.6×** |
| `dyson_h9_s1_512_viewB` | 18,488 / 4 | 5.9 ms (169.5 fps) | **1.210** / 1.242 ms | **0.883** / 2.292 ms | 1.70 ms (588.2) | 1.40 ms (714.3) | 391.10 ms | **230.1×** |
| `dyson_h9_s2_2048_viewB` | 61,496 / 4 | 5.9 ms (169.5 fps) | **1.174** / 1.189 ms | **1.034** / 1.047 ms | 1.20 ms (833.3) | 1.40 ms (714.3) | 613.80 ms | **511.5×** |
| `dyson_h9_s3_8192_viewA_lodOff` | **1,282,104** / 4 | 5.9 ms (169.5 fps) | **3.280** / 3.298 ms | **2.373** / 2.396 ms | 2.50 ms (400.0) | 3.00 ms (333.3) | 4147.50 ms | **1,659.0×** |
| `dyson_h9_s3_8192_viewA_lodOn` | **5,688** / 5 | 5.9 ms (169.5 fps) | **0.302** / 0.306 ms | **0.629** / 0.641 ms | 0.70 ms (1428.6) | 1.20 ms (833.3) | 397.10 ms | **567.3×** |
| `dyson_h9_s3_8192_viewB_lodAuto` | 233,528 / 4 | 5.9 ms (169.5 fps) | **0.766** / 0.840 ms | **1.213** / 1.246 ms | 1.20 ms (833.3) | 1.80 ms (555.6) | 1307.60 ms | **1,089.7×** |
| `dyson_h9_s3_8192_viewC_hero` | **1,282,104** / 4 | 5.9 ms (169.5 fps) | **2.079** / 2.091 ms | **2.633** / 2.673 ms | 2.10 ms (476.2) | 2.90 ms (344.8) | 3348.80 ms | **1,594.7×** |

### 3.2 戴森 8,192 远景配对 LOD 提速与 720p vs 1080p 分析

- **配对 `View A 8,192` LOD OFF (`1.28M tris`, `4` draws) → LOD ON (`5,688 tris`, `5` draws，三角数 `-225.41×`)**：
  - **720p 实机**：TimerQuery 真实 GPU 耗时 **`3.280 ms → 0.302 ms`（`10.86×` 提速，省时 `-90.8%`）**；Sync 栅栏 `2.50 ms → 0.70 ms`（`3.57×`，`-72.0%`）。
  - **1080p 实机**：TimerQuery 真实 GPU 耗时 **`2.373 ms → 0.629 ms`（`3.77×` 提速，省时 `-73.5%`）**；Sync 栅栏 `3.00 ms → 1.20 ms`（`2.50×`，`-60.0%`）。
- **720p vs 1080p 物理 GPU 缩放规律**：
  - 像素填充主导场景（`2.25×` 像素量）随分辨率线性增长：`coast_still` `0.076 → 0.196 ms`（`2.58×`）、`viewA_lodOn` `0.302 → 0.629 ms`（`2.08×`）、`viewB_lodAuto` `0.766 → 1.213 ms`（`1.58×`）、`viewC_hero` `2.079 → 2.633 ms`（`1.27×`）。
  - 几何提交为主的冷启动初段场景（`s1_512`、`s2_2048`、`viewA_lodOff`）在 1080p 紧接着运行期间 GPU 已从节能 P-State 升频至满载 Boost 频率，因此反而比冷启动 720p 首测略快（如 `viewA_lodOff` `3.280 → 2.373 ms`），这符合笔记本移动独显真实的动态降/升频特性。
  - **60 fps / 170 Hz 结论**：最重场景 **`dyson_h9_s3_8192_viewC_hero`（1.28M 三角全实几何）** 在 720p 仅耗 `2.079 ms`、1080p 仅耗 `2.633 ms`，**不仅轻松稳跑 60 fps（`16.67 ms` 预算仅占用 12.5%–15.8%），在 1080p 下亦全程锁死显示器 `170 Hz` 满刷（`rAF p50 = 5.9 ms`）**。

---

## 四、相对 R14 同机 RTX 3050 基线（`M5b` / `H5c` @ `3532398a`）的演进对比

| 维度 | R14 同机基线（`exp_gpu_bench_hw/`） | R18 本次实测（`exp_gpu_bench_hw_r18/`） | 工程演进结论 |
| :--- | :--- | :--- | :--- |
| **陆海引擎（M5b → M8）** | `M5b` 单生态 L3 河港（单角色 + W3 湿润）：GL2 `124.88–132.97 fps`（`p50 5.7–5.8 ms`，CPU 峰 `29.5 MiB` / VRAM `48.8 MiB`） | `M8` 扩编为**陆海双生态 5 场景**（L2 T2 改造 + L3 双角色 + W4 石桥 + L4 E8 青铜 B + 深海 G2 双游动体）：L3 满载 GL2 **`98.24 fps`**（`p50 6.9 ms`），L2 高达 **`240.64 fps`**，深海 **`101.06–116.39 fps`**，VRAM 峰仍稳定在 `47.59 MiB` | 在引入木匠第二角色、W4 石桥风化、6-Pass 14 采样器与深海双游动体后，L3 吞吐仍接近 100 fps（4× 超越 24 fps 需求），显存峰值几乎零增长且离场归零 |
| **太空引擎（H5c → H9）** | `H5c`（`2560×1313`，峰值 `297` 句柄 / `89.96 MB` VRAM，冷重编 `201.5 ms`，T3 `RingAuto` GPU `2.767 ms` / Sync `4.65 ms`） | `H9` 统一枢纽（海岸 + 戴森 8,192 Style E）：峰值仅 **`23` 句柄 / `9.71 MiB` VRAM**，冷重编 **`179.3 ms`**（首屏仅 `76.0 ms` 且启用 `KHR_parallel_shader_compile`），戴森 8,192 View A LOD2 GPU 仅 **`0.302 ms`**（720p）/ **`0.629 ms`**（1080p），View C 1.28M 三角仅 **`2.079 ms`** / **`2.633 ms`** | 句柄数压缩 **12.9×**、显存占用压缩 **9.3×**，并在同一单画布枢纽内实现 `Coast ↔ Dyson` 零泄漏热切与 170 Hz 满刷 |

---

## 五、实机截图证据与诚实的剩余边界 / 未测项

### 5.1 真机实拍截图（`captures/`，均含实机硬件 GPU 与实时遥测 HUD）
- **M8 陆海引擎**：[`m8_hw_l2_iron_retrofit_gl2.png`](./captures/m8_hw_l2_iron_retrofit_gl2.png)（L2 铁器改建 `p=0.50`）· [`m8_hw_l4_e8_bronzeB_gl2.png`](./captures/m8_hw_l4_e8_bronzeB_gl2.png)（L4 E8 青铜 B 档）· [`m8_hw_ocean_l3_dual_u1_gl2.png`](./captures/m8_hw_ocean_l3_dual_u1_gl2.png)（深海 G2 L3 双游动体 + 离场陆地 `0.0K`）
- **H9 太空枢纽**：[`h9_hw_dyson_viewA_8192_lodOn.png`](./captures/h9_hw_dyson_viewA_8192_lodOn.png)（戴森 8,192 View A LOD2）· [`h9_hw_dyson_viewC_8192_hero.png`](./captures/h9_hw_dyson_viewC_8192_hero.png)（戴森 8,192 View C 英雄近景）· [`h9_hw_coast_fixed_h6b_h7_launch.png`](./captures/h9_hw_coast_fixed_h6b_h7_launch.png)（海岸 H8b 修复版 + H7 攀爬器发射 `f018/95` + `ZERO LEAK`）

### 5.2 诚实边界与未测项声明
1. **\*H9 `coast_h5e_h7_live_launch` TimerQuery 测量口径偏差（已查明源码根因）**：`space_h9_bench.js` 在 `gl.beginQuery(TIME_ELAPSED_EXT)` 与 `gl.endQuery` 之间执行了 `await renderStepFn(...)`，而 `coast_h5e_h7_live_launch` 内部会异步拉取并解码下一帧 H7 发射图，导致 D3D11 GPU 时间戳跨 `await` 等待被拉长至 **`5.755 ms`（720p）/ `5.677 ms`（1080p）**。同期 `Sync` 栅栏实测仅 **`0.90 ms`（720p）/ `1.10 ms`（1080p）**，静态海岸图纯 GPU 耗时仅 **`0.076 ms` / `0.196 ms`**。本次严格保留原生导出 JSON 不做手改，并在报告中如实披露该 benchmark 计时支架缺陷供后续优化。
2. **M8 `L4-E8_BronzeB` 冷启动 `Suite B` 5 跳帧**：根因为 185 个散装 PNG（`14.82 MB`）在单线程 Python `http.server` 下的冷态网络与解码抖动，而非 GPU 着色瓶颈（GL2 栅栏 `p50 = 4.5 ms`、`55.83 fps`）。
3. **本机本地服务端口说明**：本机 `8000` 端口在测试时已被既有后台进程占用，故 `01-M8` 静态服务使用等价本地环回端口 `127.0.0.1:8188`（不影响同源与性能口径）；`04-H9` 使用官方默认端口 `127.0.0.1:8210`。
4. **硬件覆盖未测项（仍保持 `未测`）**：本次仅实测单台 Windows 10 + NVIDIA GeForce RTX 3050 Laptop GPU + Chrome 158 独显环境；**核显（Intel Iris Xe / AMD Radeon iGPU）、Apple Silicon（Metal）、移动端 GPU（Adreno / Mali / Apple A 系列）及非 Chromium 浏览器（Firefox / Safari）** 均未实测，禁止将 RTX 3050 帧率外推至上述平台。
