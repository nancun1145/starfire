# 《星火》下一代 2.5D 美术与工程前沿技术评估报告

> **实验分支**：`exp/tech-frontier-lab`（基于 `exp/style-e-cinema-depth` `b4da78b` 新建）  
> **隔离核查**：零修改 `main`、`civ.html`、`index.html`、`js/world/painterly_*.js`、`poc_style_e_cinema_exp.html` 及 `assets/scenes_e/bronze_land*` 任何既有文件。  
> **综合交互试验台**：`exp_tech_lab/tech_frontier_poc.html`（本地静态服务打开即可一键切换体验 M1–M5 全部特性，并通过 M6 全链路自动化质检 `PASS`，`0` Console/Page/HTTP 报错，严格单活 WebGL2 Ticker `activeRafLoops = 1`）。

![Starfire Next-Gen 2.5D Tech Frontier Lab Overview](./boards/tech_frontier_poc_overview.png)

---

## 一、六大技术模块总览与进主线优先级建议

| 模块 | 核心结论（客观量化） | 实测最大短板 / 限制 | 工程落地建议 |
| :--- | :--- | :--- | :--- |
| **M6 · 自动化视觉回归脚手架** | 5 项红线全自动验收（10× 背景刚性、角色亮度比、水栖 0 暖色、0 报错+单活 Ticker、200% 拼接图板），正反例 6/6 全检出，实跑 `tech_frontier_poc.html` 立即抓出并修复 PixiJS 全局空转 Ticker | 依赖无头 Chromium + 双 Python 环境（脚本已内置自动桥接） | **🟢 立刻进主线 CI / 验收流**（零业务入侵，新时代每出图必跑） |
| **M4 · Web Audio 空间音景** | **26.39 KB**（`< 30 KB` 预算）、**0 外部音频文件**，17/17 声学实测通过，L1/L2/L3 频谱差异鲜明，物理声速滚雷误差 **`1.1 ms`** | 程序化鸟鸣/战号偏印象派氛围质感，尚不能替代真人录制交响乐 | **🟢 立刻进主线**（零包体负担，极大拉升 L1↔L2↔L3 推镜与雷暴沉浸感） |
| **M2 · `PIXI.SimpleMesh` 网格变形** | `4×8`（45 顶点 / 64 三角）刚体船身 + 风动布料彻底分离，狂风极限相位 10× 背景差分严格 **`0.0000`**（`0 / 806,673 px`） | 需给独立 RGBA 物件配置 1 组简单权重行坐标（约 5 分钟/物件）；现有卷帆需配合风幡展现更大动态 | **🟢 立刻进主线（L3 独立大物件）**（零背景畸变、极低顶点开销） |
| **M3 · GPU 实时水面倒影 Pass** | 2-Pass Planar 镜像 + Valve Flowmap 流场扰动，大商船/航船/火盆/天灯/分支闪电实时入水，木栈桥与石岸渗漏严格 **`0/255`**；`0.75×` RT 显存仅 **`2.18 MB`** | 软光栅下 `0.75×` 额外光栅成本约 `+13.9%`（硬件 GPU 约 `<0.35 ms`）；需准确标注局部水面基线 | **🟢 立刻进主线（PC / 中高配默认 `0.75×`，低配提供开关）** |
| **M1 · 白模免费 3 AOV** | 单趟 Blender CPU 154s 导出晨/午/昏长阴影（无损打包 315 KB）+ 0-AA Object-ID（护栏中位对齐 **`1.0 px`**）+ 173 路径点 **0 穿墙/护栏**，全套仅 **416 KB**，比手工快 `12×–47×` | 3 关键帧线性插值在 `09:30` 等中间时段有轻微叠影；若原画已有较重烘焙阴影叠加长投影会略偏暗 | **🟡 随下一时代「白模+NB3」新场景管线同步启用**（新建时代直接白模起步，收益最大） |
| **M5 · KTX2 / Basis Universal** | 2.7K (`2688×1512`) GPU 显存直降 **4×**（UASTC→BC7 `3.88 MB`, **43.65 dB / 0.9928 SSIM**）或 **8×**（ETC1S→ETC2 `1.94 MB`, 磁盘比 WebP 还小 **34%**） | 厚涂油画高熵笔触使 UASTC 磁盘反比 WebP 大 `3.24×`（3.24 MB vs 1.00 MB）；ETC1S 在 200% 放大下细芦苇/岩缝变软（32.46 dB） | **🔵 留给多时代大场景与微信小游戏 / 移动端阶段**（PC 单层首屏保 WebP，多层 2.7K 上 UASTC→BC7，移动端用 ETC1S+ASTC 混合） |

---

## 二、逐模块实测数据与视觉验证

### 模块 1：Track B 进阶 — 白模单趟免费导出 3 类 3D 辅助通道（`exp_tech_lab/m1_whitebox_aovs/`）

复用 `exp_whitebox_nb3/track_b_scene/` 极简 Stage 2 白模与正交/透视机位，单趟 Blender 4.0 CPU 渲染（`153.94 s`，含去光晕阴影比值对）导出全套 5 文件仅 **`415.73 KB`**，并接入 `m1_module.js` 实时驱动 `gen_stage2_city.jpg`：

![Module 1 Whitebox 3 Free AOVs Comparison Board](./boards/m1_whitebox_aovs_board.png)

- **1. 多角度动态长投影（`shadows_packed.webp`, 315.3 KB, 无损 99.0 dB 零串色）**：
  - 地面与建筑阴影覆盖率：**清晨东日 20.5° = `46.17%`**、**正午东南 56° = `15.17%`**、**黄昏西日 19.5° = `41.59%`**；
  - 晨昏光照翻转率达 **`60.23%`**（河面阴影覆盖 `87.9%` 晨 / `24.3%` 午 / `77.5%` 昏），A/B 开关对比（图板 A vs B/D）立体层次提升极为明显。
- **2. 像素级零抗锯齿 Object-ID（`object_id.png`, 8.3 KB + `bridge_parapet_occluder.png`, 4.1 KB）**：
  - 与油画成品强边缘对齐精度：**全建筑+河道中位 `2.0 px`（`≤8px = 95.1%`）**，其中 **`bridge_front_parapet`（ID 4 桥面护栏）均值 `1.65 px` / 中位 `1.0 px`（`≤4px = 89.0%`）**，`sun_temple`（ID 6）`≤8px = 99.4%`；
  - 自动化全套产出 `154 s` vs 人工手工勾勒多边形 `30–60 min`（或全 3 通道 `60–120 min`），提速 **`11.7×–46.8×`**。
- **3. 3D 射线贴地投影行走路径（`walk_paths_3d.json`, 84.0 KB, 173 路径点）**：
  - 覆盖三拱桥面（61 点，`scale 0.992–1.044`，**100% 位于 ID 4 护栏后方**）、河港码头（51 点，`scale 1.137–1.253`）、卫城坡道（61 点，`scale 0.699–0.796`）；
  - 经 3D 表面校验与 2D 区域校验，**穿墙 / 穿护栏 / 落水违规均为 `0`**（图板 F 2.5× 放大清晰可见行人小腿被石桥护栏干净切开）。
- **诚实局限**：3 张阴影图线性插值在 `09:30` 等中间时段属于淡入淡出而非连续旋转（若要做高速延时摄影需增至 5 关键帧）；且对已有烘焙光影的油画底图需配合冷色天光补光，避免叠暗过深。

---

### 模块 2：独立 RGBA 物件轻量 `PIXI.SimpleMesh` 2D 网格变形（`exp_tech_lab/m2_mesh_deform/`）

只读加载 `prop_l3_ship.webp`（`413×507`）与干净底图 `l3_river_clean/base.webp`（`1344×756`），构建 `4×8` 四边形权重网格（`5×9 = 45` 顶点、`64` 三角形）+ 桅顶青铜丝绸风幡（`8×2` 网格、`27` 顶点、`32` 三角形）：

![Module 2 SimpleMesh 4x8 Weighted Cloth Deform Board](./boards/m2_mesh_deform_board.png)

- **严格刚体/布料分离**：船身吃水线以下 **22 个顶点权重锁死 `0.00`**（仅做整体吃水浮沉 `±3.5 px` 与横摇 `±1.1°`）；上方卷帆、横桁与索具 **23 个顶点权重平滑过渡 `0.18 → 1.00`**，在 `wind = 1.0` 雷暴下产生 **`19.14 px`** 峰值行波鼓动。
- **10× 放大背景刚性实测（`t=0.0` vs `t=1.75`, 狂风相反相位）**：
  - 船体 `sceneRect [834, 155, 413, 507]` 之外全部 **`806,673`** 个背景像素（石桥、民居、石崖、码头）**平均差分 = `0.000000`，最大差分 = `0 / 255`，非零变动像素 = `0`**；
  - 彻底证明独立抠图 + `SimpleMesh` 可以让前景布料大幅狂舞而不产生哪怕 1 个像素的背景果冻扭曲。

---

### 模块 3：GPU 实时水面动态镜像倒影 Pass（`exp_tech_lab/m3_water_reflection/`）

在 L3 河港舞台（`1344×756`）实现 2-Pass WebGL2 实时水面反射：Pass 1 将浮沉的 `SimpleMesh` 大商船、桥下划行桨帆船、码头挂灯、3 座桥头火盆、13 盏浮灯与分支天空闪电按局部物理水线翻转绘制到离屏 `reflectRT`；Pass 2 按 `water_mask.webp`（`R` 覆盖 + `G/B` Valve 流场向量）执行双相流场波纹扰动、菲涅尔衰减与翡翠河水 Beer-Lambert 吸收：

![Module 3 GPU Real-Time Planar Water Reflection Board](./boards/m3_water_reflection_board.png)

- **零码头/石岸渗漏验证（Reflection OFF vs ON）**：
  - 前景木栈桥遮挡区（`l3_occluder_masks.b >= 128`）与全部非水域石桥/建筑像素在 **正午 / 黄昏 / 月夜 / 雷暴闪电** 四种模式下渗漏最大值均为 **`0 / 255`（`0.0000`）**；
  - 河面有效倒影信号均值 Δ：正午 `4.49`（大船龙骨下 `22.62`）、黄昏 `10.83`（龙骨下 `16.18`）、雷暴闪电 `23.53`（闪电分支在河水中清晰折碎成流动电光带）。
- **GPU 耗时与显存实测（Headless Chromium `ANGLE Vulkan SwiftShader` 软光栅，配对 A/B 采样）**：

| `reflectRT` 缩放 | 分辨率 | RT 显存占用 | M3 专属总显存（含 `water_mask`） | `gl.finish()` 提交 Δ | 完整软光栅 Sync Fence Δ（相对开销） |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `0.50×` | `672×378` | `0.97 MB` | `4.85 MB` | `+0.20 ms` | `+91.4 ms` (`+24.3%`) |
| **`0.75×`（推荐默认）** | **`1008×567`** | **`2.18 MB`** | **`6.06 MB`** | **`+0.30 ms`** | **`+66.6 ms` (`+13.9%`)** |
| `1.00×` | `1344×756` | `3.88 MB` | `7.75 MB` | `+2.70 ms` | `+94.6 ms` (`+20.1%`) |

> 注：在真实硬件 GPU（整帧渲染 `~1–2 ms`）上，`0.75×` 的 `+13.9%` 相对光栅开销对应 **`< 0.35 ms`**，同时因水波横向拉丝效应与 `1.00×` 肉眼几乎无差异，却立省 `44%` RT 显存与填充率。

---

### 模块 4：Web Audio API 纯程序化响应式空间音景（`exp_tech_lab/m4_audio_soundscape/`）

`soundscape_engine.js` 精确体积 **`27,020 bytes`（`26.39 KB < 30 KB` 预算）**，**`0` 外部音频文件**，默认静音符合浏览器自动播放策略（`0` console warning），并通过 Chromium `OfflineAudioContext` 17/17 项声学测试：

![Module 4 Procedural Web Audio Spectrogram Verification Board](./boards/m4_audio_spectrogram.png)

- **L1 / L2 / L3 空间层级滤镜（`0.8s` 无咔嗒声平滑过渡）**：
  - `L1` 高空宏大风声：频谱质心 **`864.6 Hz`**，`20–120 Hz` 极低频占比 **`90.3%`**；
  - `L2` 山谷流水+远方打铁+鸟鸣：频谱质心 **`2842.4 Hz`**，定时触发金属谐波打铁与立体声鸟鸣；
  - `L3` 河港拍水+木船缆绳吱呀：频谱质心 **`1501.3 Hz`**，最高节律调制指数 **`ModIndex = 0.361`**。
- **四天气实时混音（`1.0s` 淡变）**：细雨高频段 `2–12 kHz` 跃升 `+26.2 dB`；雷暴极低频轰鸣抬升 `+4.5 dB`；暴雪中频高 Q 呼啸 `+9.5 dB`、高频冰风 `+29.8 dB` 且自动静默 L2 鸟鸣（`birdCount = 0`）。
- **物理声速延迟立体声滚雷（`c = 343 m/s`）**：输入 `515 m`（理论延迟 `1.5015 s`），PCM 实测前沿起跳 **`1.5026 s`（误差仅 `1.1 ms`）**，闪电到滚雷之间传播静音期 RMS `0.000002`，随后呈现左右山谷交替立体声回声（`L/R = 0.21/0.09 → 0.06/0.08 → 0.05/0.02`）。
- **仪式音效**：烽火青铜战号（`91.5 Hz` 基频及 2/3/5 铜管泛音，峰值 `0.699` 不削波）与奇观落成和弦（`Dmaj9` + 青铜圣钟泛音，峰值 `0.804`）。

---

### 模块 5：KTX2 / Basis Universal GPU 压缩纹理压测（`exp_tech_lab/m5_ktx2_bench/`）

使用官方 Khronos `KTX-Software v4.4.2`（`ktx` CLI）将 `l2_base_wild_2k.webp`（`2688×1512`, `1,001.7 KB`）编码为真 KTX2，并在 Headless Chromium WebGL2（检测到 `BPTC/BC7`, `ASTC 4×4`, `ETC2`, `S3TC`, `RGTC` 7 项原生压缩扩展）下使用 Khronos `msc_basis_transcoder.wasm + fzstd`（运行时总计 `481.1 KB`）实测 `gl.compressedTexImage2D` 真实上传与 GPU 回读像素画质：

![Module 5 KTX2 200% Oil Brushstroke Quality and Benchmark Board](./boards/m5_ktx2_quality_200pct.png)

| 格式 / WebGL2 原生目标 | 磁盘体积（相对 WebP） | GPU 显存（基础 / +Mip） | 显存节省 | 5 次中位耗时 *(空载 VM 参考)* | GPU 采样 PSNR | GPU 采样 SSIM | MAE / P99 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **原 WebP → RGBA8** | `1,001.7 KB` (`1.00×`) | `15.50 MB` (`20.67 MB`) | `1.0×` | `814.7 ms` *(`305.1 ms`)* | Ref (∞) | `1.00000` | `0.00 / 0` |
| **KTX2 UASTC+Zstd (λ=0.5) → BC7 [PC]** | `3,244.1 KB` (`3.24×`) | **`3.88 MB`** (`5.17 MB`) | **`4.0×`** | `748.8 ms` *(`397.9 ms`, GPU `16ms`)* | **`43.65 dB`** | **`0.99279`** | `1.10 / 6` |
| **KTX2 UASTC+Zstd (λ=0.5) → ASTC 4×4 [Mob]** | `3,244.1 KB` (`3.24×`) | **`3.88 MB`** (`5.17 MB`) | **`4.0×`** | `690.1 ms` *(`343.9 ms`, GPU `16ms`)* | **`44.15 dB`** | **`0.99336`** | `1.02 / 5` |
| **KTX2 ETC1S+BasisLZ (q220) → ETC2 [Mob]** | **`656.4 KB` (`0.66×`)** | **`1.94 MB`** (`2.58 MB`) | **`8.0×`** | **`122.0 ms`** *(**`74.2 ms`**, GPU `7ms`)* | `32.46 dB` | `0.93167` | `4.06 / 22` |
| **KTX2 ETC1S+BasisLZ (q220) → BC1 [PC旧卡]** | **`656.4 KB` (`0.66×`)** | **`1.94 MB`** (`2.58 MB`) | **`8.0×`** | `193.2 ms` *(`92.6 ms`, GPU `10ms`)* | `32.32 dB` | `0.92903` | `4.15 / 22` |

- **明确分端选型结论**：
  1. **PC 2.7K 多层影院场景** → **`KTX2 UASTC + Zstd (q2, λ=0.5 或 No-RDO) → BC7`**（配合 Web Worker 异步转码）：4 层 2.7K 场景显存从 **`62.0 MB`（含 Mip `82.7 MB`）暴降至 `15.5 MB`**，且 200% 放大岩壁厚涂笔触与原图几乎无肉眼差异（`43.65 dB / 0.9928`）；单层首屏预览图则保留 **WebP**（磁盘小 `3.24×`）。
  2. **微信小游戏 / 移动端 Web** → **分层混合策略**：远山、天空、视差与二级图用 **`KTX2 ETC1S → ETC2`**（磁盘比 WebP 还小 **`34%`**、显存直降 **`8×`**、端到端加载快 **`4–6×`**）；近景核心舞台层用 **`KTX2 UASTC → ASTC 4×4`**（原生 1:1 零损转码，`44.15 dB` 保油画灵魂）。

---

### 模块 6：可复用自动化视觉回归质检脚手架（`exp_tech_lab/qa_verify_harness.py`）

单文件 CLI 工具（自动桥接双 Python 环境，支持 JSON 配置 + CLI 覆盖），已在 6 组正反例合成用例（1px 背景抖动、亮度越界、单像素 1×1 橙色暖点、404/报错/双 Ticker 泄漏）上证明 **0 漏报**，并直接实跑新建的 `exp_tech_lab/tech_frontier_poc.html`（配置文件 `exp_tech_lab/qa_tech_frontier_config.json`，报告 `exp_tech_lab/qa_tech_frontier_report.json`）：

![Module 6 Live QA Regression Board on tech_frontier_poc.html](./boards/m6_qa_regression_board.png)

- **实机全链路验收结果（`exit = 0`，5/5 项全通过）**：
  - **Check 1（10× 背景刚性）**：`PASS` — `mean = 0.000000 (<= 0.01)`、`max = 0.00`、`changedBgPx = 0`；
  - **Check 2（前景/地表亮度比）**：`PASS` — `2/2`（船帆 vs 石桥 `-13.69%`，码头遮挡裁片 vs 木栈桥 `-15.33%`，均在 `-18% ~ +15%` 区间）；
  - **Check 3（水栖 0 暖色红线）**：`PASS` — `warm = 0.0000% (0 / 921,600 px)`；
  - **Check 4（运行时 0 报错 + 单活 Ticker）**：`PASS` — `consoleErr = 0, pageErr = 0, httpErr = 0, reqFail = 0, activeRafLoops = 1 (max=1), activeWebGL2 = 1`（初跑时该脚本成功揪出 PixiJS v7 默认空转的全局 `Ticker.system` 导致 `rAF = 2`，在 `tech_frontier_poc.html` 显式停用后立降至严格单活 `1`！）；
  - **Check 5（200% 最近邻比对图板 + JSON）**：`PASS` — 输出 `exp_tech_lab/boards/m6_qa_regression_board.png` 与 `exp_tech_lab/qa_tech_frontier_report.json`。

---

## 三、本地复现命令

```bash
# 1. 本地预览一站式交互试验台（M1 / M2 / M3 / M4 音景 / M5 KTX2）
python3 -m http.server 8080
# 浏览器打开 http://localhost:8080/exp_tech_lab/tech_frontier_poc.html

# 2. 一键复用 M6 自动化视觉回归质检脚手架
/usr/bin/python3 exp_tech_lab/qa_verify_harness.py \
  --config exp_tech_lab/qa_tech_frontier_config.json
```
