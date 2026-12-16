# 星火 04 · 实时 3D ｜ H8 戴森群 GPU 实例化扇区扩建与远景分级替代实验报告

> **实验代号**：`04-H8-DysonSectorAndFarLod`（`H8_DYSON_SECTOR_AND_FAR_LOD`）
> **基线起点**：`exp/elevator-h5e`（`7ef1871c059fd322dd755de389cd9bfd98ae966e`）派生独立分支 `exp/dyson-h8`，仅新增 `exp_dyson_h8/`，零改动旧 `exp_elevator_*` 目录、零复制上游资产、零跨分支依赖提取。
> **交付交接包**：`exp_dyson_h8/exchange/dyson_h8_v1/`（离线独立审片入口：`exchange/dyson_h8_v1/review_page.html`）。

---

## 一、正常 720p 画幅下的核心结论、保留/放弃取舍与剩余风险（结论先行）

### 1.1 一句话工程结论
- **GPU 硬件实例化 + 紧凑两带单 VBO（`393,216 B`）+ 单扇区局域 `gl.bufferSubData` + 远景 4 轨透光 `LOD 2` 合并壳层路线在 WebGL2 上完全成立**：在 `512 → 2,048 → 8,192` 三档扩建下，整场总 Draw Call 稳定在 **`3–4`（硬门禁 `<= 8`）**、单 Pass 纹理单元严格为 **`1`（硬门禁 `<= 16`）**；单扇区扩建/改涂装仅局域上传 `24,576 B`（S1/S2）或 `32,784 B`（S3，占 VBO `8.34%`），耗时仅 **`0.050–0.100 ms` p50**，其余 11 个未受影响扇区变动严格 **`0 B`**，且 VBO/VAO 重建次数均为 **`0`**。
- **远景 `View A (Dist=14.0)` 下 `LOD 2` 分级替代收益巨大且抗闪烁效果悬殊**：在 8,192 满载下，开启远景 `LOD 2` 相比 8,192 枚全量实几何（`LOD 0`）将戴森群几何面数从 `1,638,400` 压至 `1,920`（**`853.33×` 戴森群三角缩减 / `793.87×` 整场三角缩减**），云端 SwiftShader 方法 B 同步栅栏帧耗从 **`4,457.4 ms` 降至 `311.8 ms`（提速 `14.30×`，`-93.0%`）**；在 720p 正常画幅下 `32×18` 宏观外观 MAE 仅 **`3.027 / 255`（`1.19%`）**、内侧向阳暖赭金与外侧背阳冷蓝分带（`R - B = +15.70` vs `+13.73`）高度一致；24 帧连续公转时域高频拉普拉斯闪烁 RMS 从反例 `CE-H8-1`（`LOD OFF + AA OFF`）的 **`116.6191`** 压至健康态 `LOD ON + AA` 的 **`5.8149`（降低 `20.055×`）**，`>20` 阶跳变像素率从 **`30.85%` 压至 `0.89%`（降低 `34.706×`）**。
- **稳定性与零泄漏全通**：自动化输入审计 **`5/5` PASS**，全量评测门禁 **`14/14` PASS**，无字 720p30 4.0 s MP4 录制与 PyAV 独立解码校验全部 PASS，3 轮全视角/全规模/单扇区编辑往返 GPU 句柄恒定 **`19 -> 19 -> 19`**（峰值估测 VRAM `1,873.98 KiB`），全部 6 个自动化会话 `disposeAndVerify()` 后残余句柄与活动 RAF 严格归零（`zeroLeak = true`）。

### 1.2 保留方案 vs 放弃方案

| 工程决策维度 | 保留方案（本轮最终采纳） | 放弃方案及放弃理由 |
|---|---|---|
| **8,192 实例 VBO 布局** | **单块预分配 `393,216 B` 紧凑两带动态 VBO**（基环 `0..6143` = `12×512`，扩环 `6144..8191` = `8×171 + 4×170`，每实例紧凑 `48 B = 3×vec4` 轨道参数，顶点着色器零 CPU 上传实时开普勒公转） | ① 按扇区顺序连续排布 683 槽（在 S1/S2 档会留下未激活空洞或被迫重建 VBO）；② 每帧 CPU 算 `mat4` 重传 `512 KiB/frame`（带宽与 GC 开销大，且每实例 64 B 比 48 B 大 33%） |
| **远景 `LOD 2` 壳层表达** | **双面剔除两遍半透明 4 轨交错带壳**（`1,920` 唯一三角，先 `cullFace(BACK)` 画背侧向阳暖金内壁、再 `cullFace(FRONT)` 画前侧背阳冷蓝外壁，`fwidth()` 频带限幅过滤公转格栅），`4` Draw Calls（`<= 8`） | 初版不透明单层实心丝带（虽省 1 Draw Call，但在 720p 预览审片中完全遮挡中央恒星、缺乏 8,192 离散集热器的透光网格质感，与 `LOD OFF` 宏观视觉落差大，已通过审片迭代淘汰） |
| **近景 `View C` 英雄构图** | **壳层内缘 3/4 顺光掠飞（`Dist = 1.20` 距 Sector 0 主环、`FOV = 46°`）**：左侧取景恒星日面与日冕，中右侧直接呈现 3/4 顺光照亮的骨白陶瓷龙骨 + 赭金集热帆 + 暖铜聚能核心，同时令 Sector 0 涂装切换在近景对比鲜明 | 初版壳外向内视角（前景英雄收集器全部处于逆光暗背剪影状态，既难以分辨 Style E 骨白/赭金材质细节，又使 Sector 0 涂装切换在近景几不可见，已淘汰） |
| **能量传输光束** | **单 Draw Call 0 纹理克制暖金细丝**（`halfW = 0.011`，`#f2c86b` 琥珀暖金、高斯核心衰减、随距离与建造进度柔和隐现，严格杜绝赛博霓虹光污染） | 初版较宽亮白激光束（`halfW = 0.022`、`intensity = 0.88` 在 View C 近景偏亮抢戏，已收紧一半线宽与 45% 亮度） |
| **上游复用方式** | **树内只读跨目录挂载**（`serve.py` 直接挂载 `exp_elevator_h4/assets/textures/f3_impasto_brush_512.png` 与 `h5c/h5d/h5e` 公共 JS，`0` 复制文件、`0` 跨分支提取） | 复制上游贴图/JS 到 `exp_dyson_h8/`（违反不重交上游铁律，且扩大仓体积） |

### 1.3 剩余风险与待验证项
1. **真机物理 GPU 性能尚未在 H8 实测（硬边界）**：本轮全部 WebGL2 帧耗与时序数据均采集自云端 Linux 2-vCPU SwiftShader（`software_swiftshader`，`realHardwareGpuTested = false`）。独立显卡（如 RTX 3050）、集成核显、Apple Silicon 与移动 GPU 在 H8 8,192 满载（尤其是 View C `1.64M` 实几何与 `KHR_parallel_shader_compile` 真机并发预热）上的实际帧率与编译耗时均属 **`未测`**，需使用本页 `?bench=1` 真机导测补齐。
2. **View C `S3_8192` 全量提交视锥外实例**：当前 View C `LOD 0` 单次 `drawElementsInstanced(..., 8192)` 提交全部 `1,638,400` 戴森群三角（含恒星背面与视锥外扇区）；在 SwiftShader 上同步帧耗达 `3,504.9 ms`（实测）。虽在现代独显上 `1.64M` 轻量实例化三角通常可轻松达 60 fps（属估算，未测），但在低功耗核显/移动端若要满 60 fps，后续阶段可增加按扇区包围球粗剔除或近/中混合分扇区 LOD（近扇区 LOD 0 + 远扇区 LOD 1/2）。
3. **非 Chromium 浏览器与真人主观观感**：Firefox / Safari / WebKit 的 WebGL2 实例化与 `fwidth()` 导数精度差异 **`未测`**；整体美术节奏、公转角速度与 Style E 工业暖金层次的最终美学定稿 **`待真人反馈`**。

---

## 二、实测 / 估算 / 主观判断 / 未测项四分边界表

| 类别 | 明确归属条目 | 证据来源 / 说明 |
|---|---|---|
| **实测（Measured）** | ① 11 个树内只读固定输入 SHA-256 与 512×512 笔触 IHDR 校验（`5/5` PASS）；<br>② 3 规模档 × 3 视角 Draw Calls（`3–4 <= 8`）、采样器（`1 <= 16`）、GL 错误（`0`）；<br>③ 单扇区 `gl.bufferSubData` 局域字节（S1/S2 `24,576 B` 1 次调用 p50 `0.050 ms`；S3 `32,784 B` 2 次调用 p50 `0.100 ms`；其余 11 扇区 `0 B`；VBO/VAO 重建 `0/0`）；<br>④ SwiftShader 6 场景双口径基准（View A 8,192 `LOD 2` 同步提速 `14.30×`、`4,457.4 ms -> 311.8 ms`）；<br>⑤ 24 帧连续公转时域闪烁审计（健康态拉普拉斯 RMS `5.8149` vs `LOD OFF+AA` `108.5231` vs `CE-H8-1` `116.6191`，比值 `20.055×`）；<br>⑥ 720p 宏观一致性（`32×18` MAE `3.027`，全帧 MAE `6.198`）；<br>⑦ `navigationToken` 过期中止（`abortedStale = true`）、`CE-H8-2` 泄漏守卫（`19 -> 20 -> 19`）、3 轮句柄零增长（`19 -> 19 -> 19`）与 6 会话 `disposeAndVerify()` 归零；<br>⑧ 无字 720p30 4.0 s MP4（`120` 帧、`8,851,563 B`、`+faststart`）与 PyAV 独立 CPU 解码速率（`133.89 fps`，严格与 WebGL2 帧率分离）。 | `h8_inputs_audit.json`、`h8_eval_report.json`、`h8_gpu_bench_swiftshader.json`、`h8_shimmer_temporal_audit.json`、`clip_manifest.json` |
| **估算（Estimated）** | ① 浏览器运行时显存占用 `1,918,960 B`（`1,873.98 KiB`）为渲染器按已追踪缓冲与纹理尺寸累加的工程估算值（不含浏览器驱动内部着色器缓存与交换链）；<br>② 独立显卡在 3–4 Draw Calls 与 `2,064–1,638,544` 轻量实例化三角下预计具备显著交互余量（未测，不作为交付承诺）。 | `renderer.getGpuHandleStats().estimatedVramBytes` |
| **主观判断（Subjective）** | 经审片精修后，View A 的 4 轨透光 `LOD 2` 在 720p 下较好地再现了 8,192 枚全几何的内暖外冷层次与星盘透空质感；View C 3/4 顺光构图清晰呈现骨白陶瓷龙骨、赭金集热帆与克制暖金能量束，无赛博霓虹污染。**最终艺术认可仍为 `待真人反馈`**。 | 主对话直接核验 14 张原帧、MP4 抽帧条与 4 张展板 |
| **未测项（Untested）** | ① **H8 真机独立显卡（如 RTX 3050）**：`未测`（支持本页 `?bench=1` 真机一键导测）；<br>② **H8 集成核显（Intel/AMD iGPU）**：`未测`；<br>③ **H8 Apple Silicon（M 系列 Metal ANGLE）**：`未测`；<br>④ **H8 移动 GPU（Android/iOS WebGL2）**：`未测`；<br>⑤ **非 Chromium 浏览器（Firefox / Safari）**：`未测`；<br>⑥ **真机 `KHR_parallel_shader_compile` 非阻塞并发预热实效**（SwiftShader 不暴露该扩展，仅实测了安全降级路径 `sync_on_demand_lazy`）：`未测`；<br>⑦ **与 05 线 `H8b` 离线美术标杆的跨线视觉对标**：`未测`（按任务书解耦并行）。 | `h8_gpu_bench_swiftshader.json#hardwareCoverage` |

---

## 三、架构与三大核心目标实测结果

### 3.1 目标 1：参数化戴森群 GPU 实例化与紧凑两带单扇区 `gl.bufferSubData`

- **共享星系坐标与 Style E 配色契约**（与 05 线 H8b 对齐）：右手系 `+Y` 黄道北极，恒星位于 `[0, 0, 0]`、`R_star = 1.0 AU_vis`；戴森壳半径 `R_swarm = 3.2`（`r ∈ [3.02, 3.38]`、轨道倾角 `i ∈ [-34°, +34°]`），共 `12` 个 30° 经度交错倾角扇区。配色严格采用 Style E 工业体系：骨白陶瓷 `#ddd7c8`、赭金集热帆 `#c99235`（可按扇区切换至骨白陶瓷散热变体 `#cfd5de`）、暖铜聚能核心 `#b87c2a`、深冷石板散热背板 `#2a3a52`、深空冷影补光 `#26446e`、克制暖金能量束 `#f2c86b`。
- **单套参数化原型网格与三档 LOD 几何**：
  - `LOD 0`（近景英雄）：`200` 三角/枚（骨白陶瓷主龙骨桁架 + 斜切赭金集热翼 + 暖铜聚能锥体 + 深冷背板散热鳍片），8,192 枚 = `1,638,400` 戴森群三角；
  - `LOD 1`（中景代理）：`28` 三角/枚，512 / 2,048 / 8,192 枚分别为 `14,336` / `57,344` / `229,376` 戴森群三角（`7.14×` 缩减）；
  - `LOD 2`（远景合并分带）：`1,920` 唯一三角（12 扇区 × 2 同心轨层 × 40 环段 × 2 三角，精确映射 4 轨交错分布，两遍面剔除各着色一半球面，**`853.33×`** 缩减）；
  - 暖金能量传输束：`144` 三角（12 扇区 × 6 细丝，1 Draw Call，0 纹理）。
- **紧凑两带 `393,216 B` 动态实例 VBO 与单扇区 `gl.bufferSubData` 实测**：
  - 初始化时一次性分配 `8,192 × 48 B = 393,216 B`（`384.0 KiB`，`3 × vec4` 实例化属性 `divisor = 1`），后续任何规模切换、单扇区扩建或涂装修改均**永不重建 VBO/VAO**；
  - 持续公转在顶点着色器按开普勒角速度 `ω ∝ r^(-1.5)` 与 `uTime` 实时计算，**日常公转 CPU 上传严格为 `0 B/frame`**。

| 测试项 | 规模档 | 操作扇区 | 局域上传字节 | 占总 VBO 比例 | `subData` 调用 | 其余 11 扇区变动 | 实测耗时 (ms) | VBO/VAO 重建 | 句柄前后 | 画面像素差异 (`>10` RGB) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Check 1 建造进度更新 | `S2_2048` | Sector 3 (`50%`) | `24,576 B` | `6.25%` | `1` | **`0 B`** | `0.700`（单次） | `0 / 0` | `19 -> 19` | `19,472 px (2.11%)` |
| Check 1 涂装切换 (View B/C) | `S3_8192` | Sector 0 (陶瓷) | `32,784 B` | `8.34%` | `2` | **`0 B`** | `0.100`（单次） | `0 / 0` | `19 -> 19` | View B `1.78%` / View C `3.57%` |
| `?bench=1` 微基准 (10 轮) | `S2_2048` | Sector 0 | `24,576 B` | `6.25%` | `1` | **`0 B`** | p50 **`0.050`** / p95 `0.310` | `0 / 0` | `19 -> 19` | — |
| `?bench=1` 微基准 (20 轮) | `S3_8192` | Sector 0 | `32,784 B` | `8.34%` | `2` | **`0 B`** | p50 **`0.100`** / p95 `0.900` | `0 / 0` | `19 -> 19` | — |
| 反例 `CE-H8-2` 泄漏守卫 | `S3_8192` | 模拟全量重建泄漏 | 注入 `393,216 B` 孤立 VBO | `100%` | — | — | — | `vboRebuild +1` | `19 -> 20`（检出）`-> 19`（清理） | — |

### 3.2 目标 2：三视角跨尺度表现、远景 `LOD 2` 替代对比与 24 帧时域防闪烁审计

在 `View A (Dist=14.0, FOV=38°)` `S3_8192` 满载、1280×720 分辨率下，对比 3 种模式（均在 `r ∈ [88, 305] px`、面积 `268,504 px` 的戴森群环形 ROI 内对连续 24 帧公转 `t = 0.0..2.3 s, dt = 0.1 s` 做逐帧差与 3×3 拉普拉斯高频闪烁审计）：

| View A 8,192 对比模式 | 激活 LOD | Draw Calls | 戴森群三角数 | 整场三角数 | SwiftShader 方法 B 同步 p50 | 相对 `LOD OFF` 提速 | 环形 ROI 均亮 / `R-B` 暖冷差 | 连续帧均值差 `mean_abs` | 高频拉普拉斯闪烁 RMS | `>20` 阶跳变像素率 | 峰值像素跳变 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **健康态 `LOD ON + AA`** | `LOD2_FAR_BAND` | `4` | **`1,920`** | **`2,064`** | **`311.8 ms`** | **`14.30×` (`-93.0%`)** | `43.72` / `+15.70` | **`1.2991`** | **`5.8149`** | **`0.8888%`** | **`35`** |
| 对照 `LOD OFF + AA` | `LOD0_HERO_INSTANCED` | `3` | `1,638,400` | `1,638,544` | `4,457.4 ms` | `1.00×`（基线） | `37.11` / `+13.73` | `13.1907` | `108.5231` | `25.7005%` | `250` |
| **反例 `CE-H8-1` (`LOD OFF + AA OFF`)** | `LOD0_HERO_INSTANCED` | `3` | `1,638,400` | `1,638,544` | —（同全几何负载） | — | `37.43` / `+8.65` | **`15.4088`**（`11.861×`） | **`116.6191`**（**`20.055×`**） | **`30.8468%`**（**`34.706×`**） | **`251`** |

- **720p 静态宏观一致性（`LOD ON` vs `LOD OFF`）**：`32×18` 宏观网格 MAE = **`3.027 / 255`（`1.19%`）**，1280×720 全帧 MAE = **`6.198 / 255`（`2.43%`）**；四象限明暗结构完全同向（向阳上方 `top_left/top_right = 62.6/56.3` vs `48.2/45.1`，背阳下方 `bottom_left/bottom_right = 25.9/30.1` vs `26.4/28.8`）。
- **结论洞察**：即便开启片元 `fwidth()` 距离抗锯齿（`LOD OFF + AA`），8,192 枚亚像素尺度的实几何集热器在 720p 旋转时仍因光栅化覆盖率跳变产生 `108.52` 拉普拉斯闪烁；只有结合 **远景 `LOD 2` 连续解析分带 + `fwidth()` 频带限幅**，才能同时把帧耗砍掉 `93.0%` 并将高频闪烁压低 **`18.66×`–`20.06×`**。

### 3.3 目标 3：双口径 GPU 基准（`?bench=1`，`h5c_gpu_bench_report_v1` 兼容）与零泄漏

运行环境：`ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)`，`1280×720`，2-vCPU 独占运行（套件总耗时 `232.69 s`，零并发干扰，`backendClass = "software_swiftshader"`，`realHardwareGpuTested = false`）：

| 场景 ID | 规模档 / 实例数 | 视角 | 激活 LOD | Draws | Tex Units | 整场三角数 | 方法 A `rAF` p50 (ms) | 方法 A `GPU TimerQuery` p50 | 方法 B `readPixels` 同步 p50 (ms) | 方法 B p95 (ms) | 方法 B 折算 FPS |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `dyson_s1_512_viewB` | `S1_512` (512) | View B | `LOD1_MID_INSTANCED` | `3` | `1` | `14,480` | `16.65` | `275.10 ms` (6/6) | **`279.1`** | `314.2` | `3.58` |
| `dyson_s2_2048_viewB` | `S2_2048` (2,048) | View B | `LOD1_MID_INSTANCED` | `3` | `1` | `57,488` | `16.65` | `null` (0/6 队列未回读) | **`491.6`** | `509.4` | `2.03` |
| `dyson_s3_8192_viewA_lodOff` | `S3_8192` (8,192) | View A | `LOD0_HERO_INSTANCED` | `3` | `1` | `1,638,544` | `16.65` | `null` (0/6 队列未回读) | **`4,457.4`** | `4,609.3` | `0.22` |
| `dyson_s3_8192_viewA_lodOn` | `S3_8192` (8,192) | View A | **`LOD2_FAR_BAND`** | **`4`** | `1` | **`2,064`** | `16.65` | `null` (0/6 队列未回读) | **`311.8`** | `316.4` | **`3.21`** |
| `dyson_s3_8192_viewB_lodAuto` | `S3_8192` (8,192) | View B | `LOD1_MID_INSTANCED` | `3` | `1` | `229,520` | `16.65` | `null` (0/6 队列未回读) | **`1,471.0`** | `1,539.7` | `0.68` |
| `dyson_s3_8192_viewC_hero` | `S3_8192` (8,192) | View C | `LOD0_HERO_INSTANCED` | `3` | `1` | `1,638,544` | `16.70` | `null` (0/6 队列未回读) | **`3,504.9`** | `3,721.4` | `0.29` |

> **双口径口径差异说明（诚实披露）**：在无头 SwiftShader 下，浏览器主线程的 `requestAnimationFrame`（方法 A）仍按 60 Hz 节拍（`16.65 ms`）异步提交命令缓冲，导致方法 A `rAF` 间隔无法反映软件光栅化真实排空延迟（且高负载场景下 6 帧窗口内 `EXT_disjoint_timer_query_webgl2` 结果尚未就绪）；而方法 B 的 `1×1 gl.readPixels` 强制同步栅栏准确测出了 `279.1 ms` 至 `4,457.4 ms` 的真实软件渲染耗时，并与 S1 首个可回读场景的 GPU TimerQuery（`275.10 ms` vs `279.1 ms`）高度吻合。这再次证明保留 H5c/H5d/H5e 双口径基准的必要性。

- **冷启动着色器编译实测（4 条管线）**：冷重编译总计 **`128.8 ms`**（`dyson_star_bg` `1.3 ms`、`dyson_collector_instanced` `73.7 ms`、`dyson_far_lod2_band` `35.7 ms`、`dyson_power_beam` `18.1 ms`，零临时句柄泄漏）；默认 View A 首屏仅惰性编译 3 条管线，实测 **`39.0 ms`**。SwiftShader 未暴露 `KHR_parallel_shader_compile`，自动安全降级至 `sync_on_demand_lazy`。
- **无字 720p30 4.0 s MP4 与独立解码**：`deliverables/clips/h8_dyson_sector_expand_and_orbit_720p30.mp4`（`120` 帧、`4.000 s`、`1280×720`、`yuv420p`、PyAV `libx264` CRF 18 `+faststart`、`8,851,563 B`，SHA-256 `752afb21bb1170a52329396fcf418ce01278bcf9205df4c27cd5141db2fb03fe`），完整涵盖 `S1 512 -> S2 2,048 Sector 3 建造 0%->100% -> View A S3 8,192 LOD 2 公转 -> View C Hero LOD 0 掠飞`；独立 PyAV CPU 解码速率 **`133.89 fps`**（严禁当作 WebGL2 帧率）。
- **防抢镜、3 轮零增长与零泄漏**：
  - `navigateViewWithDelay('view_a_far', 420)` 被后发 `setView('view_c_hero')` 抢占后正确中止（`abortedStale = true, applied = false, abortedStaleViews = 1, staleHijackCount = 0`）；
  - 3 轮完整切换 3 视角 × 3 规模 × 单扇区扩建/涂装修改，GPU 句柄严格恒定 **`19 -> 19 -> 19`**（5 VAO + 9 Buffer + 1 Texture + 4 Program），VBO/VAO 重建 `0/0`；
  - 全部 6 个独立会话（Check 1/2/3/4、Solo Bench、MP4 Capture）调用 `disposeAndVerify()` 后均返回 **`totalRemainingHandles = 0, activeRafCount = 0, zeroLeak = true`**；
  - 回退入口 `/exp_elevator_h5e/web/index.html` HTTP 200 连通，禁用故障图 HTTP 403 拦截生效。

---

## 四、运行字节、耗时、人工干预、返工次数与环境台账

| 台账项 | 实测 / 记录值 |
|---|---|
| **运行所需字节（Web 运行时）** | `exp_dyson_h8/web/` 运行时源码（13 文件，不含 `serve.py`）：**`197,780 B`（`193.1 KiB`）**；`h8_dyson_sector_spec.json`：**`21,177 B`**；树内只读引用 H4 笔触贴图 `f3_impasto_brush_512.png`：**`519,576 B`**；树内只读引用公共 JS（`h5c_gpu_bench.js` `49,500 B` + `h5d_bench_compare.js` `28,110 B` + `h5e_parallel_compile.js` `18,910 B` = **`96,520 B`**）；运行时总网络加载字节约 **`835,053 B`（`815.5 KiB`）**。 |
| **运行所需 GPU 显存（估算）** | 峰值 19 句柄合计 **`1,918,960 B`（`1,873.98 KiB`）**，其中预分配 8,192 实例动态 VBO 占 **`393,216 B`（`384.00 KiB`）**。 |
| **生成与自动化调试墙钟耗时** | ① 输入与接口审计 `verify_h8_inputs.py`：`~2 s`（5/5 PASS）；<br>② 预览截屏与视觉精修校验（2 轮）：`~35 s`；<br>③ 自动化 QA 阶段 `run_h8_eval.py --phase checks`：`580.78 s`（含 72 帧 720p 24 帧×3 模式的软件光栅化时域闪烁审计）+ Check 3 单独复跑 `~15 s`；<br>④ 独占 CPU 双口径基准 `run_h8_eval.py --phase bench`：`234.96 s`（套件内 `232.69 s`）；<br>⑤ 无字 720p30 4.0 s MP4 录制与 PyAV 编码校验：`403 s`（120 帧软件渲染 `390.84 s` + libx264 编码 `11.20 s` + 独立解码校验 `0.90 s`）；<br>⑥ 展板生成、冻结打包与干净目录无头核验：`~15 s`。 |
| **人工干预次数** | **`0` 次**（本轮任务书下达并明确授权推送后，全程自动执行与审片精修，无需人工中途介入）。 |
| **返工次数与明细** | **共 `3` 处局部返工（均在最终交付前收口）**：<br>1. **视觉审片主动精修（1 轮）**：首次预览截屏发现 `View A LOD 2` 实心丝带遮挡恒星且与全几何质感有落差、`View C` 壳外视角导致前景收集器逆光偏暗且能量束偏宽；遂升级为双面剔除两遍 4 轨透光 `LOD 2`、壳内 `Dist=1.20` 3/4 顺光英雄视角与减半线宽暖金光束，复审后画质跃升；<br>2. **Check 3 遥测即时同步修复（1 处）**：`navigateViewWithDelay` 过期中止后 `this.abortedStaleViews` 已递增但未同步至缓存的 `this.lastTelemetry`，导致 `getTelemetry()` 读到旧值 `0`；补齐 4 行同步并实机复跑 Check 3 全绿；<br>3. **`run_h8_eval.py` 校验器零值判假修复（1 处）**：`int(s3_sub.get("untouchedSectorsBytesTotal") or -1) != 0` 在 Python 中将合法值 `0` 误判为 `-1`；改为显式 `is None` 判断后基于同一份独占实测 JSON 复检 14/14 全绿。 |
| **运行环境** | 云端 Linux VM（`Linux-6.18.65-x86_64-with-glibc2.39`，`hardwareConcurrency = 2`）、Python `3.12.16`、Playwright + HeadlessChrome `159.0.8154.6`（`--use-gl=angle --use-angle=swiftshader`）、Pillow `13.0.0`、PyAV `19.0.2`（内置 `libx264`，零系统 `ffmpeg`）、Node.js `22`。 |

---

## 五、离线审片入口 vs 仓库实时运行入口（严格区分）

1. **完全独立离线审片包（无需仓库、无需联网、无需本地服务器）**：
   - 将 `exp_dyson_h8/exchange/dyson_h8_v1/` 拷至任意干净目录，双击或用浏览器打开 **`review_page.html`**（`file://` 即可），内置：4 组交互式 A/B 卷帘对比（LOD 2 vs 全几何、健康态 vs `CE-H8-1`、单扇区建造 50%、单扇区赭金 ↔ 陶瓷）、1 段无字 720p30 4.0 s MP4 播放器、6 场景双口径基准表、24 帧时域闪烁审计表、单扇区 `gl.bufferSubData` 表、4 张审片展板与 14 张无损原帧灯箱。
2. **仓库根实时 WebGL2 播放器与真机 `?bench=1` 入口（零外部跨分支提取！）**：
   - 检出分支 `exp/dyson-h8` 后，由于全部 11 个只读上游依赖（H4 笔触贴图、`h5c/h5d/h5e` 公共 JS 与 H5e 回退页）均已直接位于仓库树内，**无需任何 `git archive` 或跨分支恢复**，在仓库根目录直接运行：
     ```bash
     python3 exp_dyson_h8/web/serve.py --port 8200
     ```
   - 实时交互审片：浏览器访问 `/exp_dyson_h8/web/index.html`（支持 View A/B/C 切换、S1/S2/S3 规模切换、单扇区进度滑块与涂装即时 `gl.bufferSubData` 切换、LOD Auto / LOD OFF / Force LOD2 与 Distance AA 开关、`CE-H8-1` 现场复现，以及顶部回退 H5e 入口 `/exp_elevator_h5e/web/index.html`）。
   - 真机 GPU 一键双口径基准：浏览器访问 `/exp_dyson_h8/web/index.html?bench=1`（自动识别真机物理显卡 `hardware_gpu` 并支持一键导出 `h5c_gpu_bench_report_v1` JSON）。

---

## 六、一键复现命令

```bash
# 1. 输入完整性、VBO 数学分片、零复制与 serve.py 多挂载冒烟审计（5/5）
python3 exp_dyson_h8/tools/verify_h8_inputs.py

# 2. 全量自动化 QA 检查 + 24 帧时域闪烁审计 + 独占 ?bench=1 双口径基准（14/14）
python3 exp_dyson_h8/tools/run_h8_eval.py --phase checks --port 8204
python3 exp_dyson_h8/tools/run_h8_eval.py --phase bench  --port 8204

# 3. 录制无字 720p30 4.0 s 戴森群扩建与公转 MP4 + PyAV 独立解码校验
python3 exp_dyson_h8/tools/capture_h8_clips.py --clip dyson_expand_orbit --port 8206

# 4. 生成 4 张中文审片展板、离线交接包、freeze.json 清单并在干净临时目录完成校验
python3 exp_dyson_h8/tools/build_h8_boards_and_freeze.py --verify-clean-dir
```
