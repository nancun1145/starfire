# E5 河港搬运工 · 实测成本与体积明细

> 严格分开记录：**机器等待耗时 vs 人工工时（未知）**、**原始制作体积 vs 交付仓库体积 vs 游戏额外下载体积**、**软件实测 vs 真机 GPU（未测）**。全流程 **0 付费、0 外部 API 密钥、0 私有素材上传**。

## 1. 机器耗时实测（2 vCPU Intel Xeon @ 2.30 GHz，纯 CPU 无独显）

| 阶段 | 执行命令 / 内容 | 实测机器墙钟耗时 | 备注 |
|---|---|---:|---|
| 建模与四视角转盘 | `build_e5_worker_rig.py`（3 轮迭代验证，末轮 5,371 顶 / 5,750 面） | ~8 s / 轮 | Blender 4.0.2 CPU Cycles |
| 模块化拆解实证板 | `render_e5_modular_swap_proof.py`（4 配置 16-spp） | ~7 s | 生成 `e5_board4_modular_swap_proof.png` |
| 第一步对照渲染 | `e3_clay` (8f) + `e5_clay` (8f) + `e5_fail_chalk` (4f) | ~12 s | 含 RGBA / 深度 / ID / RG16+ID |
| 三段初验渲染与合成 | `e5_f1` 119 帧渲染 (`25.7 s`) + 合成 (`135.5 s`, 含旧 `optimize=True`) | ~161 s | 已在 240 帧前优化中间 PNG 压缩 |
| **240 帧完整正式渲染** | `render_e5_worker_layers.py --frames 0..239`（4-spp RGBA + 0-AA 深度/ID/RG16） | **`53.28 s`** | 平均 `0.222 s / 帧` |
| **240 帧完整线性合成** | `composite_e5_A_T3.py --tag e5_f1`（含重算 T3 甲板投影） | **`96.98 s`** | 平均 `0.404 s / 帧` |
| 240 帧审计 + 8 位阴影导出 | `audit_e5_kinematics_and_occlusion.py` + `build_e5_replay_bundle.py` | ~15 s | 生成 485 KB 8 位阴影 Alpha 与审片包 |
| 10 秒成片 H.264 编码（4 支） | `720p` (`26.6 s`) + `1080p` (`39.6 s`) + `1344p` (`18.1 s`) + `对照 1080p` (`50.3 s`) | **`134.66 s`** | PyAV / libx264 CRF 17–18, faststart |
| 浏览器 Chromium 端到端 QA | `verify_e5_replay_browser.py`（720p/1080p + 192 帧基准 + 3 支 MP4 206 播放） | ~28 s | 0 报错通过 |
| 空目录确定性复现核验 | 5 关键帧（`f030/120/130/136/156`） | **`2.18 s`** | 全通道 `0` 像素差 |
| **单次全 10 秒再生流水线合计** | 建模 + 240f 渲染 + 8 位阴影打包（不含审片对比视频） | **~1.2 分钟（纯机器）** | 人工美术工时：**未知（本轮未测真人手作耗时）** |

## 2. 体积账本（严格区分三类体积）

| 类别 | 构成明细 | 实测精确字节 | 换算体积 |
|---|---|---:|---:|
| **A. 原始制作峰值体积**（清理临时全帧合成 PNG 前） | 含 `comp_e5_f1` (`391.6 MiB`) + `comp_stale` (`184.0 MiB`) + `deck_A_T3` RGB (`28.9 MiB`) + `.blend1` (`14.2 MiB`) + 全部源与成品 | `757,483,358 B` | **`722.39 MiB`** |
| **B. 本实验交付目录体积**（清理可再生全帧中间 PNG 后） | 含 `scene_e5_worker.blend` (`14.2 MiB`) + `movies/` 6 支 MP4 (`11.2 MiB`) + `qa/` 审片板与截图 (`21.6 MiB`) + `layers/keyframes_e5` (`13.9 MiB`) + `exchange/worker_e5_v1` (`4.6 MiB`) + 全部脚本与层 | ~`82,000,000 B` | **`~79 MiB`** |
| **C. 冻结交接包 `exchange/worker_e5_v1/`** | 240f RGBA + RG16+ID + E2 深度/ID + 8 位阴影 Alpha + `worker_e5_modular.glb` (`482 KiB`) + 4 份脚本 + 清单（不含 `freeze.json` 自身） | `4,530,008 B` | **`4.32 MiB`** |
| **D1. 游戏额外下载量（含 8 位 T3 阴影 Alpha）** | `worker_rgba` (`2.07 MiB`) + `worker_rg16_id` (`558 KiB`) + `deck_A_T3_alpha` (`485 KiB`) + `worker_e5_manifest.json` (`123 KiB`) | **`3,367,780 B`** | **`3.21 MiB`** |
| **D2. 游戏额外下载量（若客户端用着色器实时算 T3 影）** | `worker_rgba` (`2.07 MiB`) + `worker_rg16_id` (`558 KiB`) + `worker_e5_manifest.json` (`123 KiB`) | **`2,871,303 B`** | **`2.74 MiB`** |
| **相对 E3 原工人替换净增量** | 替换 E3 `worker_draped_rgba` (`~2.7 MiB`) + `rg16_depth/worker` (`~0.6 MiB`) + `deck_A_T3` RGB (`~38 MiB` → 8 位 Alpha `0.47 MiB`) | **净减少约 `~38 MiB`**（仅工人层净减少 `~0.6 MiB`） | **负增量（更省包体）** |

## 3. 软件运行开销实测（真机 GPU 未测）

- **实测环境**：`Linux 6.18.65` / `Intel Xeon @ 2.30GHz (2 vCPU)` / `Headless Chromium 159.0.8154.6` / 软件 `Canvas2D`（`1344 × 756` 原生画布）。
- **热缓存纯合成帧时**（`f0..95` 共 96 帧）：`p50 = 16.90 ms`，`p95 = 19.40 ms`，`p99 = 21.00 ms`，`max = 21.00 ms`（低于 24 fps 帧预算 `41.67 ms`）。
- **冷解码首轮帧时**（`f0..95` 含首次 PNG 解码）：`p50 = 83.00 ms`，`p95 = 143.50 ms`，`p99 = 160.00 ms`，`max = 219.50 ms`。
- **真机 GPU 表现**：**未测**（正式上线接入引擎 GPU Shader 逐像素合成时，需另行做目标设备真机实测）。
