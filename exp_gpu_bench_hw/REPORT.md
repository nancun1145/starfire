# Starfire Real-Hardware GPU Benchmark Reports (M5b + H5c · RTX 3050 Laptop GPU)

本分支为只读归档分支，仅包含两项 WebGL2 真机物理硬件 GPU 基准实测的**未修改原始 JSON 报告**、SHA-256 校验清单与实测汇总，未修改任何实验代码。

## 1. 测试源提交与本机实测环境

- **01-M5b 河港统一引擎**：分支 `exp/harbor-m5b` @ `77c1b0eca674c5a0a2489f805d60e38bd49abcd4`
- **04-H5c 四尺度轨道与海岸锚站**：分支 `exp/elevator-h5c` @ `a95d3435731c244cb71cd131955d0814a80cb621`
- **操作系统**：Microsoft Windows 10 家庭中文版（`10.0.19045`，Build `19045`）
- **CPU**：AMD Ryzen 5 5600H with Radeon Graphics（6 核 12 线程，`hardwareConcurrency = 12`）
- **物理 GPU**：NVIDIA GeForce RTX 3050 Laptop GPU（4 GB VRAM，驱动 `32.0.15.6094`，显示输出 `2560×1440 @ 170 Hz`）
- **WebGL2 `WEBGL_debug_renderer_info`**：
  - `UNMASKED_VENDOR_WEBGL`：`Google Inc. (NVIDIA)`
  - `UNMASKED_RENDERER_WEBGL`：`ANGLE (NVIDIA, NVIDIA GeForce RTX 3050 Laptop GPU (0x000025E2) Direct3D11 vs_5_0 ps_5_0, D3D11)`
  - `isSoftwareRenderer = false`；H5c `backendClass = "hardware_gpu"`、`realHardwareGpuTested = true`、`EXT_disjoint_timer_query_webgl2 = true`（`24/24` 有效、`disjoint = false`）
- **浏览器**：Google Chrome `158.0.8127.38`（桌面有头前景最大化窗口，`visibilityState = visible`）
- **DPR / 画布物理像素**：`DPR = 1`；M5b `1344×756`；H5c `2560×1313`

## 2. 原始 JSON 文件与 SHA-256

| 文件 | 大小 | SHA-256 |
| :--- | :---: | :--- |
| `m5b_device_benchmark_hw.json` | 3,790 B | `1a13b22d10c8c62e61c232e085fb37f339d3c6b507fd2ba5ddcdd254b34d9646` |
| `h5c_gpu_bench_hardware_gpu_2026-12-16T04-20-50-660Z.json` | 76,412 B | `f98774729d9025eb4af580ae5e7fcd2fda45119cbe50169db81e4a627c415694` |

## 3. 01-M5b 实测汇总（`B_tail_work`，`1344×756`）

| 后端 | 天气 | Suite A 102f 吞吐（总耗时） | Suite A `p50 / p95`（解/合 `p50`） | GL2 上传 / draw / 栅栏 `p50` | Suite B 按时 / 迟到 / 跳过（总渲染） | Suite B `cut f096` 首帧（最大卡顿） | 峰值内存 CPU / VRAM |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Canvas2D D+ | 晴天 (`S0_off`) | 38.81 fps (2628.0 ms) | 22.1 / 42.2 ms (14.8 / 8.1) | 0 / 0 / 0 ms | 99 / 2 / 1 (101) | 63.6 ms (90.3 ms) | 60.81 / 0.00 MiB |
| Canvas2D D+ | `S3 28 min` | 40.95 fps (2490.8 ms) | 18.9 / 35.5 ms (11.9 / 9.1) | 0 / 0 / 0 ms | 94 / 6 / 2 (100) | 115.4 ms (140.8 ms) | 91.17 / 0.00 MiB |
| WebGL2 GL2 | 晴天 (`S0_off`) | **132.97 fps** (767.1 ms) | **5.7 / 14.7 ms** (1.6 / 2.1) | 0.5 / 0.1 / 2.1 ms | **100 / 2 / 0** (102) | **39.8 ms** (82.8 ms) | 29.83 / 47.30 MiB |
| WebGL2 GL2 | `S3 28 min` | **124.88 fps** (816.8 ms) | **5.8 / 13.8 ms** (1.4 / 3.4) | 0.4 / 0.0 / 3.3 ms | **101 / 1 / 0** (102) | **39.6 ms** (76.4 ms) | 29.50 / 48.76 MiB |

## 4. 04-H5c 实测汇总（`?bench=1`，`2560×1313`，`170 Hz`）

- **`shaderCompileMs`**：冷重编合计 `201.5 ms`（`planet_orbit_h5b` `175.6 ms` + `coast_plate_h5c` `25.9 ms`，`zeroTempHandleLeak = true`）；首次启动捕获编译合计 `1543.6 ms`（`planet_orbit_h5b` `1193.8` + `planet_orbit_h5b_depth` `18.3` + `coast_plate_h5c` `331.5`）；`totalCompileLinkMs = 1745.1 ms`。

| 层级 / 场景 | 方法 A：`rAF p50 / p95 / p99` (ms) | 方法 A：`TimerQuery GPU p50 / p95 / mean` (ms) | 方法 A Draws | 方法 B：同步栅栏 `p50 / p95` (ms) | 方法 B 等效 FPS (`p50`) | 方法 B Draws |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| T0 `tier0_coast_shot1` | 5.9 / 6.0 / 46.58 | 0.169 / 1.080 / 0.272 | 1 | 0.65 / 1.285 | 1538.46 | 1 |
| T1 `tier1_global_u0` | 5.9 / 6.0 / 6.0 | 0.761 / 0.807 / 0.776 | 1 | 1.60 / 1.910 | 625.00 | 1 |
| T2 `tier2_approach_1800m` | 5.9 / 20.68 / 23.05 | 2.155 / 6.228 / 2.686 | 11 | 3.60 / 3.755 | 277.78 | 20 |
| T3 `tier3_overview_t1p0` | 5.9 / 6.0 / 6.0 | 1.162 / 1.175 / 1.157 | 22 | 2.75 / 3.010 | 363.64 | 42 |
| T3 `tier3_crossing_t4p8_ringOff` | 5.9 / 5.9 / 5.98 | 2.615 / 3.152 / 2.751 | 22 | 4.45 / 5.065 | 224.72 | 62 |
| T3 `tier3_crossing_t4p8_ringAuto` | 5.9 / 6.0 / 6.0 | 2.767 / 3.572 / 3.041 | 22 | 4.65 / 6.145 | 215.05 | 62 |
| T3 `tier3_docked_t9p6` | 5.9 / 6.0 / 6.0 | 1.671 / 1.843 / 1.692 | 22 | 3.30 / 3.710 | 303.03 | 62 |

- **RingAuto 增量（`t = 4.8 s`）**：方法 A `rAF p50` `+0.00 ms`（`170 Hz` 垂直同步满帧）、`TimerQuery GPU p50` `2.615 -> 2.767 ms`（**`+0.152 ms / +5.81%`**）；方法 B 同步栅栏 `p50` `4.45 -> 4.65 ms`（**`+0.20 ms / +4.49%`**）。
- **峰值句柄与释放归零**：峰值句柄 `297`（VAOs `42` / Buffers `141` / Textures `101` / Programs `10` / Framebuffers `3`），估算峰值显存 `89.96 MB`（`94,330,964 B`）；原始 `?bench=1` JSON 中 `lifecycle.status = "live_session_not_disposed"`，下载后于同会话调用 `window.__ELEVATOR_H5C__.disposeAndVerify()` 实测验证 `297 -> 0`（`totalRemainingHandles = 0`、`activeRafCount = 0`、`zeroLeak = true`）。
