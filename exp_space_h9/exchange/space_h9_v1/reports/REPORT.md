# 星火 04 · 实时 3D ｜ H9 戴森 Style E 标杆对齐、H6b 镜 2 热替换与太空统一枢纽实验报告

> **实验代号**：`04-H9-DysonStyleEAlignAndSpaceUnified`（`H9_DYSON_STYLE_E_ALIGN_AND_SPACE_UNIFIED`）
> **分支血缘**：由 `exp/dyson-h8`（`bea1faa247257715822f5e69a6d18ebe710391c5`）派生独立分支 **`exp/space-h9-unified`**；仅新增 **`exp_space_h9/`** 目录，对 `exp_dyson_h8/`、`exp_elevator_h5e/` 等历史实验目录改动严格为 `0`；严禁批量复制树内或兄弟分支上游二进制资产入库。
> **核心交接包**：`exp_space_h9/exchange/space_h9_v1/`（离线独立审片入口：`exchange/space_h9_v1/review_page.html`，拷贝至任意干净目录双击即看，无需仓库、无需联网、无需 HTTP 服务）。

---

## 一、正常 720p 画幅下的核心结论、保留/放弃取舍与剩余风险（结论先行）

### 1.1 一句话工程结论
1. **实时 WebGL2 戴森群成功对齐 `05-H8b` Style E 古典画册巨构标杆，且全部实时硬预算零退让**：
   - 精确对齐 `h8b_dyson_spec.json` 的 4 条交错轨道（`Band_A_Eq 3.20/0°`、`Band_B_IncP24 3.06/+24°`、`Band_C_IncM28 3.36/-28°`、`Band_D_PolarP52 3.16/+52°`，12×30° 经度扇区，精确开普勒角速度），重构深普鲁士蓝油画深空背景（`#0f2145`）+ 三分法偏左炽金星弧（`#ffe8ad`）+ 程序化纤维状暖琥珀日冕（`#f58524`，0 额外纹理、1 Draw）+ 1 Draw 连续骨白陶瓷主轨道导环与 Hero Sector 0 穹顶空间桁架（`#ded6c4` / `#383d4a`）+ 暗青石墨镶边斜切铜金六角集热帆（`#db9429`，零橄榄绿偏色、零赛博霓虹）。
   - **视觉对齐量化跃升（`H8 旧版 -> H9 实时新版 -> H8b 离线标杆`）**：
     - **`View A`（远景建立镜）**：深普鲁士蓝深空负空间占比从 `H8 8.60%` 跃升至 **`H9 76.98%`**（`H8b Shot 1: 65.79%`）；暖金占比从 `5.55%` 升至 **`13.88%`**（`H8b: 17.16%`）；三分法左侧恒星相对右侧深空明度差从 `H8 +0.20` 跃升至 **`H9 +13.46`**（`H8b: +14.74`），彻底告别居中紧缩“毛线球”。
     - **`View C`（英雄近景仰拍镜）**：深普鲁士蓝负空间从 `H8 1.22%` 跃升至 **`H9 43.91%`**（`H8b Shot 2: 39.65%`）；暖金面积从过满的 `59.16%` 收敛至 **`37.19%`**（`H8b: 32.18%`）；暖冷通道差 `R - B` 从 `+81.10` 精准收敛至 **`+19.88`**（`H8b: +20.00`，近乎完全重合），彻底告别“密铺金色矩形蜂群”。
   - **实时硬预算与抗闪烁硬门禁全绿**：戴森全场景总 Draw Call 稳定在 **`4–5 <= 8`**、单 Pass 采样器严格为 **`1 <= 16`**；8,192 预分配动态实例 VBO 保持单块 **`393,216 B`（`384.0 KiB`）** 零重建，单扇区扩建/换涂装仅局域上传 `24,576 B`（S1/S2，1 次调用，p50 `0.000 ms`）或 `32,784 B`（S3，2 次调用，p50 `0.200 ms`），其余 11 扇区变动严格 **`0 B`**；远景 `View A` 8,192 满载 `LOD 2` 相比全量 `LOD 0` 实现 **`225.41×`** 整场三角缩减（戴森群集热帆 `832.00×`，`1,277,952 -> 1,536`）、SwiftShader 方法 B 同步提速 **`10.44×`**（`4,147.5 ms -> 397.1 ms`，`-90.43%`）；24 帧连续公转拉普拉斯高频闪烁 RMS **`9.7276 <= 10.0`**，相对反例 `CE-H8-1`（`162.8753`）压制 **`16.744× >= 10×`**（`>20` 阶跳变像素率 `0.33%` vs `13.08%`，压制 **`39.674×`**）。
2. **`H8b` 修复版 `H6b 镜 2 +8.0 m` 定稿无损热替换进海岸太空电梯**：
   - 在不修改任何 `exp_elevator_h5e/` 原文件的前提下，经 `space_h9_coast_adapter.js` 默认无损挂载 `H8b` 验收定稿（`1,744,808 B`，SHA-256 `b529a763f85b0cf0e2d82cd0b51c1f4615113eda9dcb81d1297c3bc085a544f2`），并保留前端一键 A/B 切换对照旧版 `H6b` 过柔瑕疵件（`1,726,787 B`，SHA-256 `ce204e605ea238d16174179d974b1549515129ea1357e4c7511b261a9e84ff64`），切换期间 WebGL 句柄严格零增长（`6 -> 6`）。
   - 实时 WebGL2 渲染帧对比两张原始 PNG 的全帧 MAE 严格为 **`0.000`**（零二次重采样误差）；升位甲板 ROI `[690, 275, 910, 425]` 内修复前后 MAE **`23.9645`**（`30.71%` 像素差 `>20`），旧件空心淡出失真被坚实清晰的暖黄悬挑甲板与双龙门吊彻底修复；叠合 `H7` 攀爬器实时发射动态层（`f042`，`1` Draw、`4` Tex、`3` 动态 ROI 纹理，仅 `2,538 px / 0.25%` 局域改动）零天空海浪穿帮、零控制台错误。
3. **统一太空实时总控枢纽与 8 场景 `?bench=1` 全通**：
   - `exp_space_h9/web/index.html` 单画布无缝切换 **「戴森群 Style E (H9)」 ↔ 「海岸太空电梯 (H5e+修复H6b)」**，过期导航防抢镜 `navigationToken` 实测拦停滞后切换（`abortedStale = true`）；**3 轮完整跨场景往返热切换**后 GPU 句柄严格零增长（Dyson `23 -> 23 -> 23`，Coast `7 -> 7 -> 7`），每次离场与全部自动化会话调用 `disposeAndVerify()` 残余句柄与活动 RAF 严格归零（`zeroLeak = true`）；回退入口 `/exp_elevator_h5e/web/index.html` 与 `/exp_dyson_h8/web/index.html` 均实测 HTTP 200 连通，禁用故障图 HTTP 403 拦截生效。
   - 输入审计 **`6/6` PASS**（54 份锁定上游 + 267 张 H7 ROI 零拷贝核验），全量自动化评测 **`19/19` PASS**，无字 720p30 4.0 s MP4 录制与 PyAV 独立解码校验全部 PASS，8 场景（2 海岸 + 6 戴森）`h5c_gpu_bench_report_v1` 双口径基准已在云端 SwiftShader 独占跑通，就绪等待本地 RTX 3050 一键真机导测。

### 1.2 保留方案 vs 放弃方案

| 工程决策维度 | 保留方案（本轮最终采纳） | 放弃方案及放弃理由 |
|---|---|---|
| **4 轨骨白陶瓷导环与 Hero 穹顶桁架** | **单块静态合并网格 `4,056` 三角（1 Draw Call，0 额外纹理）**，含 4 条 `H8b` 轨道连续骨白主环、周期加强肋以及 Hero Sector 0 雕塑感大跨度主穹顶桁架，片元着色器共享 12 扇区 `uSectorBuild[12]` 随扇区建造同步伸展 | ① 每扇区或每轨道单独提交 Draw Call（会突破 `<= 8` Draw Call 硬红线）；② 给导环增加独立法线/PBR 贴图（增加显存与采样器压力且背离 Style E 厚涂手绘质感） |
| **纤维状暖琥珀日冕与深普鲁士蓝背景** | **全屏单 Draw 写深着色器内单次 Cube-Face 笔触采样 + 2D `fbm2` 油画星空 + 仅在 `rNorm < 2.05` 内启用的 2D 极坐标卷曲纤维日冕**，配合 `smoothstep(3.6, 1.45, rNorm)` 无缝衰减 | 初版 9 次三平面 `uBrushTex` 采样 + 6×4 倍频 3D `fbm3` 覆盖至 `rNorm < 4.2`（不仅在外圈产生隐约圆形硬边，更使 SwiftShader `View A LOD 2` 同步帧耗高达 `702.6 ms`、提速仅 `6.80× < 10×` 硬门禁；重构后零接缝且同步帧耗压至 `397.1 ms`，实现 **`10.44×`** 提速） |
| **集热帆几何与 Style E 材质** | **暗青深石墨镶边 + 温润铜金/赭金正六角集热帆**（`LOD 0 = 156` tri/枚、`LOD 1 = 28` tri/枚，1 Draw 实例化 8,192 枚，完全消除橄榄绿偏色；单扇区经 `gl.bufferSubData` 瞬切骨白陶瓷散热变体） | 沿用 `H8` 200 tri 矩形集热板原型（在 View C 近景中易形成密铺金色矩形方块群，缺乏 `H8b Shot 2` 标志性的暗青镶边正六角工业韵律） |
| **远景 `LOD 2` 抗闪烁与轨道角速度** | **精确对齐 `h8b_dyson_spec.json` 4 轨公转角速度**（`0.01875, 0.022, -0.016, 0.013 rad/s`）+ 双面剔除两遍 `1,536` 三角 `LOD 2` 六角帆阵列带壳 + 收紧 `fwidth()` 频带限幅（`smoothstep(0.025, 0.12, fwCol)`） | 初版沿用 `3×` 过快角速度与偏松 `fwidth` 滤波（导致 24 帧拉普拉斯高频闪烁 RMS 达 `10.48`，略超 `<= 10.0` 硬门禁；对齐 H8b 规范角速度并收紧带限后压至 **`9.7276 <= 10.0`** 且与 `CE-H8-1` 拉开 **`16.744×`**） |
| **单画布双场景上下文复用** | **`resetSharedWebGL2State()` 与 `DysonH9Renderer` 统一显式传入 `preserveDrawingBuffer: true` 构造同一 WebGL2 上下文**，且截图读取直接调用 `canvas.toDataURL()` 而不重绘覆盖 `t` | 初版 `resetSharedWebGL2State()` 提前调用裸 `canvas.getContext('webgl2')` 锁死 `preserveDrawingBuffer: false`，且 `getDataUrl()` 二次调用无参 `renderNow()` 覆盖帧时间戳（导致 24 帧采图全黑且耗时翻倍；修复后零问题） |
| **跨分支 `H8b` 资产与旧 `H5e` 集成** | **`exp_space_h9/web/serve.py` 16 挂载只读映射树内 + `../upstream_refs/` 外部 `git archive` 只读目录**；离线审片包仅用 4 张降采 `960×540` JPEG 缩略图供 `file://` 卷帘对照，严格 `0` 原始上游文件拷贝 | 直接拷贝 `H8b`、`H6b`、`H7` PNG/GLB/JS 进 `exp_space_h9/`（违反不重交上游硬约束，且导致仓体积暴涨） |

### 1.3 剩余风险与待验证项
1. **H9 全系真机硬件 GPU 尚未实测（硬边界）**：本轮所有 WebGL2 帧耗与基准均采集自云端 Linux 2-vCPU SwiftShader（`backendClass = "software_swiftshader"`，`realHardwareGpuTested = false`）。本地独立显卡（**RTX 3050**，本轮已完整备好一键 `?bench=1` 8 场景套件）、集成核显（Intel/AMD iGPU）、Apple Silicon 与移动 GPU 均为 **`未测`**。
2. **View C `S3_8192` 全量实例化未做分扇区视锥粗剔除**：近景 `View C` 满载 `LOD 0` 一次性提交 8,192 实例（`1,282,104` 整场三角），在 SwiftShader 上同步耗时 `3,348.8 ms`（实测）。尽管在桌面独显上 `1.28M` 轻量实例化三角预期可轻松满足 60 fps（属估算，未测），若未来面向低端移动 GPU 优化，可在渲染器中按 12 扇区包围球实施粗剔除或近/远扇区混合 LOD。
3. **非 Chromium 浏览器与真人审美最终拍板**：Firefox / Safari (WebKit) 下的 WebGL2 实例化、GLSL `fwidth()` 导数及 `H5e` 海岸热切换兼容 **`未测`**；本轮 Style E 色彩层次、日冕强度与 H6b 镜 2 实机衔接的最终美术定稿 **`待真人反馈`**。

---

## 二、实测 / 估算 / 主观判断 / 未测项四分边界表

| 类别 | 明确归属条目 | 证据来源 / 说明 |
|---|---|---|
| **实测（Measured）** | ① **输入与零复制审计（`6/6` PASS）**：30 份树内 + 24 份外部（含 4 份 `H8b`）锁定文件 SHA-256 与 PNG IHDR + 267 张 H7 ROI 零拷贝核验，16 挂载 `serve.py` 13 项冒烟（含 JS Worker MIME、`?delay_ms=100`、路径穿越 404、禁用图 403）全过；<br>② **Style E 量化对齐指标**：`View A` 普鲁士蓝负空间 `8.60% -> 76.98%`（`H8b 65.79%`）、左减右明度 `+0.20 -> +13.46`（`H8b +14.74`）；`View C` 负空间 `1.22% -> 43.91%`（`H8b 39.65%`）、暖冷 `R-B` `+81.10 -> +19.88`（`H8b +20.00`）；<br>③ **戴森硬预算与单扇区 `gl.bufferSubData`**：全规模全视角 `Draws = 4–5 <= 8`、`Tex = 1 <= 16`、`glError = 0`；单扇区上传 S2 `24,576 B`（1 次调用，p50 `0.000 ms`）/ S3 `32,784 B`（2 次调用，p50 `0.200 ms`），其余 11 扇区 `0 B`，VBO/VAO 重建 `0/0`，`CE-H8-2` 泄漏守卫精准检出（`23 -> 24 -> 23`）；<br>④ **远景 `LOD 2` 减面/提速与 24 帧时域防闪烁**：View A 8,192 整场三角缩减 `225.41×`（戴森帆 `832×`）、SwiftShader 方法 B 同步提速 `10.44×`（`4,147.5 ms -> 397.1 ms`）；24 帧健康态拉普拉斯高频闪烁 RMS `9.7276 <= 10.0` vs `LOD OFF+AA` `40.8479` vs `CE-H8-1` `162.8753`（压制 `16.744×`）；<br>⑤ **海岸 `H6b` 修复热替换与 `H7` 发射**：`fixed_h8b` (`b529a763...`) 与 `legacy_h6b` (`ce204e60...`) SHA-256 实测吻合、WebGL2 直通 MAE `0.000`、升位甲板 ROI MAE `23.9645`、A/B 切换句柄零增长（`6 -> 6`）、H7 `f042` 发射 `1` Draw / `4` Tex / 仅 `2,538 px` 局域变动；<br>⑥ **统一枢纽与 8 场景独占 `?bench=1`**：`navigationToken` 拦停过期切换、3 轮 `Coast ↔ Dyson` 句柄恒定（Dyson `23 -> 23 -> 23`、Coast `7 -> 7 -> 7`）、全部自动化会话 `disposeAndVerify()` 严格 `zeroLeak = true`、H5e/H8 回退 HTTP 200、8 场景双口径基准全通（`19/19` 门禁 PASS）；<br>⑦ **无字 720p30 4.0 s MP4 与独立解码**：`120` 帧、`3,682,356 B`、`+faststart`、`yuv420p`、SHA-256 `fe6545d19d8ac2b069c4903785eb3f0acb4b56f77d83c9cf1b5204d3d334b586`，独立 PyAV CPU 解码速率 **`180.82 fps`**（**严禁混淆为 WebGL2 渲染帧率**）；<br>⑧ **离线干净目录开箱验证**：拷贝 `exchange/space_h9_v1/` 至 `/tmp/h9_clean_review_check/space_h9_v1/`，`sha256sum -c freeze.json.sha256`、`file://` 全部图片/视频/5 组卷帘切换 0 错误。 | `h9_inputs_audit.json`、`h9_style_e_alignment_metrics.json`、`h9_shimmer_temporal_audit.json`、`h9_eval_report.json`、`h9_gpu_bench_swiftshader.json`、`clip_manifest.json`、`/tmp/h9_clean_review_check.json` |
| **估算（Estimated）** | ① 运行时估算 GPU 显存占用：戴森场景约 **`2.20 MiB`**（含 `384.0 KiB` 动态实例 VBO 与 512×512 笔触纹理）、海岸含 H7 动态层峰值 **`10,183,509 B`（`9.71 MiB`）**（按已追踪缓冲/纹理尺寸累加，不含驱动内部管线缓存与交换链）；<br>② 在独立显卡（如 RTX 3050）上，`4–5` Draw Calls 与 `5.7K–1.28M` 轻量实例化三角预期具备充裕 60 fps 交互空间（**仅作工程估算，未实测，不作为交付成绩**）。 | `getGpuHandleStats().estimatedVramBytes` |
| **主观判断（Subjective）** | 经目视核对 16 张原帧、MP4 抽帧条与 4 张展板：H9 `View A` 呈现出宽阔深沉的普鲁士蓝油画负空间、偏左炽金日面与纤维状暖琥珀日冕、以及带有精密节奏的四轨骨白导环与铜金帆带；H9 `View C` 呈现出极具纪念碑压迫感的骨白陶瓷主穹顶桁架与暗青镶边斜切铜金六角帆，高度贴近 `H8b Shot 1/2` 视觉气质且无赛博霓虹污染；海岸 `H8b` 修复底板甲板与双吊机清晰坚实。**最终美术认可状态为 `待真人反馈`**。 | 主对话逐张目视核验 16 张原帧、MP4 2×4 抽帧条、4 张展板与干净目录审片页截屏 |
| **未测项（Untested）** | ① **H9 独立显卡（含本地 RTX 3050）**：**`未测`**（已备好一键 8 场景 `?bench=1`，待本地真机导测）；<br>② **H9 集成核显（Intel / AMD iGPU）**：**`未测`**；<br>③ **H9 Apple Silicon（M 系列 Metal ANGLE）**：**`未测`**；<br>④ **H9 移动 GPU（Android / iOS WebGL2）**：**`未测`**；<br>⑤ **非 Chromium 浏览器（Firefox / Safari）**：**`未测`**；<br>⑥ **真机 `KHR_parallel_shader_compile` 非阻塞并发编译收益**（SwiftShader 不暴露该扩展，仅实测了 `sync_on_demand_lazy` 安全回退）：**`未测`**。 | `h9_gpu_bench_swiftshader.json#hardwareCoverage` |

---

## 三、三大核心目标实测结果详表

### 3.1 目标 1：`H8 旧版` vs `H9 实时升级版` vs `H8b 离线标杆` Style E 对齐与单扇区局域更新

#### (1) 三列视觉对齐定量对照（1280×720）

| 视角与指标 | `H8 旧版`（实时基线） | **`H9 新版`（实时 WebGL2）** | `H8b 标杆`（离线 Cycles/F2） | 对齐改善结论 |
|---|---:|---:|---:|---|
| **`View A` 深普鲁士蓝负空间占比** | `8.60%` | **`76.98%`** | `65.79%` | 负空间大幅拉开，摆脱旧版暗黑居中紧缩感 |
| **`View A` 暖金/琥珀色占比** | `5.55%` | **`13.88%`** | `17.16%` | 纤维日冕 + 铜金帆带暖色能量向 `H8b Shot 1` 靠拢 |
| **`View A` 三分法左减右明度差** | `+0.20` | **`+13.46`** | `+14.74` | 恒星偏左黄金分割构图与 `H8b Shot 1` 几乎同向等幅 |
| **`View A` 平均亮度 / 暖冷对比度** | `20.53` / `174.56` | **`54.61` / `128.48`** | `60.06` / `109.36` | 整体油画曝光与暖冷反差全面对齐标杆 |
| **`View C` 深普鲁士蓝负空间占比** | `1.22%` | **`43.91%`** | `39.65%` | 彻底打破旧版铺满屏幕的金色蜂群压迫感 |
| **`View C` 暖金占比** | `59.16%` | **`37.19%`** | `32.18%` | 暖金收敛至与骨白陶瓷桁架均衡的古典工业比例 |
| **`View C` 骨白陶瓷导环/桁架占比** | `0.22%` | **`1.80%`** | `4.11%` | Hero Sector 0 穹顶桁架与连续骨白导环提升 `8.1×` |
| **`View C` 全帧暖冷通道差 (`R - B`)** | `+81.10` | **`+19.88`** | `+20.00` | 与 `H8b Shot 2` 暖冷平衡仅差 `0.12`（几乎完全重合） |

#### (2) 4 条 `H8b` 轨道契约与单扇区局域 `gl.bufferSubData` 实测
- **4 条轨道精确契约**：`Band_A_Eq` (`R=3.20, inc=0°, phase=0°, ω=0.01875 rad/s`)、`Band_B_IncP24` (`R=3.06, inc=+24°, phase=+15°, ω=0.022 rad/s`)、`Band_C_IncM28` (`R=3.36, inc=-28°, phase=-12°, ω=-0.016 rad/s`)、`Band_D_PolarP52` (`R=3.16, inc=+52°, phase=+7.5°, ω=0.013 rad/s`)，12 个 30° 经度扇区；日常公转在顶点着色器按 `uTime` 实时计算，**CPU 上传 `0 B/frame`**。
- **紧凑两带 `393,216 B`（`384 KiB`）动态 VBO 局域更新实测**：

| 测试项 | 规模档 | 操作扇区 | 局域上传字节 | 占总 VBO 比例 | `subData` 调用 | 其余 11 扇区改动 | 实测耗时 (ms) | VBO/VAO 重建 | 句柄前后 | 画面像素变动 (`>10` RGB) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Check 1 建造进度 | `S2_2048` | Sector 3 (`50%`) | `24,576 B` | `6.25%` | `1` | **`0 B`** | `0.500`（单次） | `0 / 0` | `23 -> 23` | `11,402 px (1.24%)` |
| Check 1 涂装热切 | `S3_8192` | Sector 0 (陶瓷) | `32,784 B` | `8.34%` | `2` | **`0 B`** | `0.100`（单次） | `0 / 0` | `23 -> 23` | View B `3.47%` / View C `2.68%` |
| `?bench=1` 微基准 (10 轮) | `S2_2048` | Sector 0 | `24,576 B` | `6.25%` | `1` | **`0 B`** | p50 **`0.000`** / p95 `0.100` | `0 / 0` | `23 -> 23` | — |
| `?bench=1` 微基准 (20 轮) | `S3_8192` | Sector 0 | `32,784 B` | `8.34%` | `2` | **`0 B`** | p50 **`0.200`** / p95 `1.030` | `0 / 0` | `23 -> 23` | — |
| 反例 `CE-H8-2` 守卫 | `S3_8192` | 模拟非法重建泄漏 | 注入孤立 VBO | — | — | — | — | 立即触发检出 | `23 -> 24`（检出）`-> 23`（回收） | — |

#### (3) View A 8,192 远景 `LOD 2` 替代收益与 24 帧连续公转抗闪烁审计
在 `View A` 1280×720 全帧扣除日面核心圆盘（`[550, 366, r=125]`）后的 **`856,203 px`** 完整评估区域（覆盖全部 4 条含 `+52°` 极轨在内的轨道带）对连续 24 帧（`t = 0.0..2.3 s, dt = 0.1 s`）实测：

| View A 8,192 对比模式 | 激活 LOD | Draws | Tex | 整场三角数 | SwiftShader 方法 B 同步 p50 | 相对 `LOD OFF` 提速 | 连续帧均值差 `mean_abs` | 高频拉普拉斯闪烁 RMS | `>20` 阶跳变像素率 | 峰值像素跳变 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **健康态 `LOD ON + AA`** | **`LOD2_FAR_BAND`** | **`5`** | `1` | **`5,688`** | **`397.1 ms`** | **`10.44×` (`-90.43%`)** | **`0.2900`** | **`9.7276`**（`<=10.0` PASS） | **`0.3298%`** | `229` |
| 对照 `LOD OFF + AA` | `LOD0_HERO_INSTANCED` | `4` | `1` | `1,282,104` | `4,147.5 ms` | `1.00×`（基线） | `3.0989` | `40.8479`（`4.20×`） | `8.4411%` | `244` |
| **反例 `CE-H8-1` (`LOD OFF + AA OFF`)** | `LOD0_HERO_INSTANCED` | `4` | `1` | `1,282,104` | —（同全几何负载） | — | **`12.0873`**（**`41.68×`**） | **`162.8753`**（**`16.744×`**） | **`13.0845%`**（**`39.674×`**） | `252` |

### 3.2 目标 2：`H8b` 修复版 `H6b 镜 2 +8.0 m` 热替换与 `H7` 实时攀爬器发射实测

| 审计维度 | 实测结果 | 证据与门禁结论 |
|---|---|---|
| **默认底板 `fixed_h8b`** | `1,744,808 B`，SHA-256 `b529a763f85b0cf0e2d82cd0b51c1f4615113eda9dcb81d1297c3bc085a544f2`，`hash_verified = true` | **PASS**（与 `H8b` 源文件 WebGL2 直通对比全帧 MAE = **`0.000`**） |
| **对照底板 `legacy_h6b`** | `1,726,787 B`，SHA-256 `ce204e605ea238d16174179d974b1549515129ea1357e4c7511b261a9e84ff64`，`hash_verified = true` | **PASS**（A/B 切换自动释放旧纹理，`handles: 6 -> 6` 零增长；直通对比源文件 MAE = **`0.000`**） |
| **升位甲板 ROI 修复强度** | ROI `[690, 275, 910, 425]`（`33,000 px`）：MAE **`23.9645`**，`>20` 差异像素 `10,134 px`（**`30.71%`**），峰值 RGB 差 `208` | **PASS**（`+8.0 m` 暖黄悬挑甲板与双吊机彻底修复为坚实工业油画结构） |
| **外围非编辑区隔离** | 渲染帧外围 `642,240 px` MAE **`0.9648`**，与两份原始 PNG 文件外围差 **`0.9648`** 逐位一致 | **PASS**（WebGL2 零天空/海浪二次泄漏与边缘渗色） |
| **`H7` 实时攀爬器发射** | `f042` 动态叠合：`1` Draw Call、`4` Tex Units（`<= 16`）、`3` 动态 ROI 纹理；相对静帧全帧差异仅 **`2,538 px`（`0.25%`）**、MAE `0.1843` | **PASS**（攀爬器稳定沿缆绳升空，天空/海浪 0 穿帮） |

### 3.3 目标 3：统一太空枢纽 8 场景双口径 `?bench=1` 与 3 轮零泄漏热切换

#### (1) 云端 SwiftShader 独占 8 场景 `?bench=1`（`h5c_gpu_bench_report_v1` 兼容）
运行环境：`ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)`，`1280×720`，2-vCPU 独占运行（套件墙钟 **`242.08 s`**，`backendClass = "software_swiftshader"`，`realHardwareGpuTested = false`）：

| # | 场景 ID | 所属子场景 | 激活 LOD | Draws | Tex | 整场三角数 | 方法 A `rAF` p50 (ms) | 方法 B `readPixels` 同步 p50 (ms) | 方法 B p95 (ms) | 方法 B 折算 FPS |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | `coast_h5e_fixed_h6b_still` | 海岸电梯 (`H5e+H8b`) | `H5E_COAST_PLATE` | `1` | `1` | `1` | `25.00` | **`184.7`** | `219.8` | `5.41` |
| 2 | `coast_h5e_h7_live_launch` | 海岸电梯 (`H7` 发射) | `H5E_COAST_H7_LAUNCH` | `1` | `4` | `1` | `16.65` | **`182.3`** | `195.5` | `5.49` |
| 3 | `dyson_h9_s1_512_viewB` | 戴森 H9 (`S1 512`) | `LOD1_MID_INSTANCED` | `4` | `1` | `18,488` | `16.70` | **`391.1`** | `435.3` | `2.56` |
| 4 | `dyson_h9_s2_2048_viewB` | 戴森 H9 (`S2 2,048`) | `LOD1_MID_INSTANCED` | `4` | `1` | `61,496` | `16.65` | **`613.8`** | `648.6` | `1.63` |
| 5 | `dyson_h9_s3_8192_viewA_lodOff` | 戴森 H9 (`S3 View A`) | `LOD0_HERO_INSTANCED` | `4` | `1` | `1,282,104` | `16.70` | **`4,147.5`** | `4,262.1` | `0.24` |
| 6 | `dyson_h9_s3_8192_viewA_lodOn` | 戴森 H9 (`S3 View A`) | **`LOD2_FAR_BAND`** | **`5`** | `1` | **`5,688`** | `16.70` | **`397.1`** | `435.6` | **`2.52`** |
| 7 | `dyson_h9_s3_8192_viewB_lodAuto` | 戴森 H9 (`S3 View B`) | `LOD1_MID_INSTANCED` | `4` | `1` | `233,528` | `16.70` | **`1,307.6`** | `1,328.7` | `0.76` |
| 8 | `dyson_h9_s3_8192_viewC_hero` | 戴森 H9 (`S3 View C`) | `LOD0_HERO_INSTANCED` | `4` | `1` | `1,282,104` | `16.70` | **`3,348.8`** | `3,457.1` | `0.30` |

> **诚实口径说明**：在无头 SwiftShader 下，方法 A `rAF` 间隔受浏览器 60 Hz 异步命令队列支配（约 `16.65–25.0 ms`）且 6 帧内 `EXT_disjoint_timer_query_webgl2` 回读未就绪；方法 B 的 `1×1 gl.readPixels` 强制同步栅栏准确刻画了软件光栅化真实耗时（`182.3 ms` 至 `4,147.5 ms`），清晰证实 `LOD 2` 相比全量 `LOD 0` 的 **`10.44×`**（`-90.43%`）真实提速。全部真机硬件 GPU 数据待本地运行 `?bench=1` 实测补齐。

- **冷启动着色器编译实测（5 条戴森 H9 管线）**：冷重编译总计 **`46.5 ms`**（`dyson_h9_star_bg 1.1 ms`、`dyson_h9_guide_ring 0.8 ms`、`dyson_h9_hex_sail 9.2 ms`、`dyson_h9_lod2_band 34.7 ms`、`dyson_h9_power_beam 0.7 ms`，零临时句柄泄漏）；首屏 View A 惰性编译 4 条管线仅 **`9.0 ms`**；SwiftShader 未暴露 `KHR_parallel_shader_compile`，自动安全降级至 `sync_on_demand_lazy`。
- **3 轮跨场景零泄漏、防抢镜与回退连通**：
  - 过期切换拦截：`navigationToken` 实测拦停带 `?delay_ms` 滞后切场（`abortedStale = true, abortedStaleSwitches = 1`）；
  - 3 轮完整 `Coast ↔ Dyson` 往返：戴森句柄恒定 **`23 -> 23 -> 23`**，海岸句柄恒定 **`7 -> 7 -> 7`**，每轮离场销毁均返回 `totalRemainingHandles = 0, activeRafCount = 0, zeroLeak = true`；
  - 全部 7 个独立自动化会话（Check 1/2/3/4a/4b、Bench 切场与结束、MP4 Capture）均 **`zeroLeak = true`**、零意外控制台/页面/HTTP/GL 错误；
  - 回退入口 `/exp_elevator_h5e/web/index.html` 与 `/exp_dyson_h8/web/index.html` 均 HTTP 200 连通，禁用故障图 HTTP 403 拦截生效。
- **无字 720p30 4.0 s MP4（`deliverables/clips/h9_space_unified_dyson_styleE_720p30.mp4`）**：`120` 帧、`4.000 s`、`1280×720`、`yuv420p`、PyAV `libx264` CRF 18 `+faststart`、`3,682,356 B`、SHA-256 `fe6545d19d8ac2b069c4903785eb3f0acb4b56f77d83c9cf1b5204d3d334b586`，完整呈现 `View A 远景负空间与纤维日冕 LOD2 公转 (f000..f039) -> View B 中景 Sector 3 0%→100% 导环/六角帆局部 bufferSubData 扩建 (f040..f074) -> View C 英雄仰拍掠飞与 Sector 0 陶瓷热切 (f075..f119)`；独立 PyAV CPU 解码速率 **`180.82 fps`**（严禁写为 WebGL2 帧率）。

---

## 四、运行字节、耗时、人工干预、返工次数与环境台账

| 台账项 | 实测 / 记录值 |
|---|---|
| **运行所需字节（Web 源码与只读依赖）** | `exp_space_h9/web/` 运行时源码（16 文件，不含 `serve.py`）：**`304,425 B`（`297.3 KiB`）**；`h9_space_unified_spec.json`：**`49,715 B`**；`web/serve.py`：**`23,987 B`**。只读挂载树内核心运行依赖：H4 笔触 `f3_impasto_brush_512.png`（`519,576 B`）+ `h5c/h5d/h5e` 公共 JS（`180,042 B`）；按需加载外部海岸底板：`H8b` 修复定稿（`1,744,808 B`）+ `H7` ROI 序列（按帧懒加载）。戴森首屏加载总字节约 **`1,053,758 B`（`1.00 MiB`）**。 |
| **运行所需 GPU 显存（估算）** | 戴森 H9 满载 8,192 峰值 23 句柄约 **`2.20 MiB`**（含 `393,216 B` 预分配动态实例 VBO）；海岸 H5e + H8b 修复底板 + H7 动态层峰值 10 句柄约 **`10,183,509 B`（`9.71 MiB`）**；两场景互斥切换，离场严格归零。 |
| **自动化验证与录制墙钟耗时** | ① 输入与 16 挂载审计 `verify_h9_inputs.py`：`~3 s`（6/6 PASS）；<br>② 视觉对齐预览精修（2 轮）：`~55 s`；<br>③ 自动化 QA `run_h9_eval.py --phase check12` + `--phase check34`：`353.70 s`（含 24 帧×3 模式 72 帧时域闪烁审计、H6b 修复审计与 3 轮热切）；<br>④ 独占 8 场景 `?bench=1` `run_h9_eval.py --phase bench`：`246.83 s`（套件内 `242.08 s`）；<br>⑤ 无字 720p30 4.0 s MP4 录制与 PyAV 核验：`261.01 s`（120 帧软件渲染 `250.11 s` + `libx264` 编码 `10.24 s` + 独立解码核验 `0.66 s`）；<br>⑥ 4 张中文展板生成、离线冻结与干净目录无头验证：`~20 s`。 |
| **人工干预次数** | **`0` 次**（用户下达 R18 任务书并明确授权后，全程自动执行、目视自审并完成局部迭代收口）。 |
| **返工次数与明细** | **共 `4` 处局部返工（均在定稿冻结前彻底闭环）**：<br>1. **日冕外圈接缝与 SwiftShader 性能重构**：初版背景着色器 9 次三平面采样 + 6×3D FBM 导致外圈可见圆环边界且 `View A LOD 2` 仅 `6.80×` 提速（低于 `10×` 红线）；重构为单面笔触 + 2D `fbm2` + 内圈 `rNorm < 2.05` 极坐标卷曲后彻底消除接缝并提速至 **`10.44×`**；<br>2. **单画布上下文 `preserveDrawingBuffer` 与 `getDataUrl()` 重绘 bug 修复**：`resetSharedWebGL2State()` 曾提前裸建 `preserveDrawingBuffer: false` 上下文且 `getDataUrl()` 误调无参 `renderNow()`；补齐显式上下文选项并直读当前缓冲后 24 帧时域差分恢复精准；<br>3. **24 帧拉普拉斯高频闪烁压降与日面核心定位校准**：对齐 `h8b_dyson_spec.json` 精确 4 轨角速度并收紧 `LOD 2` `fwidth()` 带限阈值、将日面核心遮罩锁定至左偏象牙金光球区，使健康态 RMS 从 `10.48` 压降至 **`9.7276 <= 10.0`**、`CE-H8-1` 比值达 **`16.744× >= 10×`**；<br>4. **评测脚本分阶段执行支持**：为 `run_h9_eval.py` 增加 `--phase check12` / `--phase check34` 断点合并机制，确保单次命令行平稳收口不超时。 |
| **运行环境** | 云端 Linux VM（`Linux-6.18.65-x86_64-with-glibc2.39`，`hardwareConcurrency = 2`）、Python `3.12.16`、Playwright `1.65.2` + HeadlessChrome `159.0.8154.6`（`--use-gl=angle --use-angle=swiftshader`）、Pillow `13.0.0`、PyAV `19.0.2`（内置 `libx264`，零系统 `ffmpeg`）、Node.js `22`。 |

---

## 五、独立离线审片入口 vs 仓库根实时枢纽入口（严格区分）

1. **完全独立离线审片包（零外部依赖，拷贝至任意干净目录双击即看）**：
   - **入口**：`exp_space_h9/exchange/space_h9_v1/review_page.html`（直接用浏览器 `file://` 打开，**无需仓库、无需 `git archive`、无需 HTTP 服务、无需联网**）。
   - **内含**：5 组交互式 A/B 卷帘对照（`H8 旧版 vs H9 View A`、`H9 View A vs H8b Shot 1`、`H8 旧版 vs H9 View C`、`H9 View C vs H8b Shot 2`、`H6b 旧瑕疵件 vs H8b 修复定稿`）、1 段无字 720p30 4.0 s MP4 播放器、8 场景双口径 `?bench=1` 表、24 帧时域闪烁表、单扇区 `gl.bufferSubData` 表、4 张高清中文展板与 16 张原帧灯箱。
2. **仓库根实时总控枢纽与本地 RTX 3050 一键 `?bench=1` 入口**：
   - 检出独立分支 **`exp/space-h9-unified`** 后，若需同时运行海岸 `H8b` 修复底板与 `H6/H6b/H7` 跨分支只读资产，先在仓库根目录执行单次只读恢复（零拷贝进 `exp_space_h9/`）：
     ```bash
     # 恢复 H8b 4 份锁定参考与修复底板
     mkdir -p ../upstream_refs/h8b_61665ad && git archive 61665adbca89927a20c4eb7a31beb31b840d844e \
       exp_dyson_h8b/exchange/dyson_h8b_v1/h8b_dyson_spec.json \
       exp_dyson_h8b/exchange/dyson_h8b_v1/media/dyson_stills/h8b_shot1_tierC_controlledF2_1080p.png \
       exp_dyson_h8b/exchange/dyson_h8b_v1/media/dyson_stills/h8b_shot2_tierC_controlledF2_720p.png \
       exp_dyson_h8b/exchange/dyson_h8b_v1/media/h6b_shot2_fix/h6b_shot2_tierC_localEdit_deckUp8m_fixed_720p.png \
       | tar -x -C ../upstream_refs/h8b_61665ad
     # 恢复海岸 H6 / H6b / H7 / H4c / H5 / hw_bench 只读兄弟参考（仅未曾提取时需执行）
     mkdir -p ../upstream_refs/h6_630eb63  && git archive 630eb63e81153818761e1b19c8844dd74c87fa14 exp_elevator_h6  | tar -x -C ../upstream_refs/h6_630eb63
     mkdir -p ../upstream_refs/h6b_3fce90c && git archive 3fce90cf9d2f3808a019e871b4387d2a8e50a96b exp_elevator_h6b | tar -x -C ../upstream_refs/h6b_3fce90c
     mkdir -p ../upstream_refs/h7_587c8df  && git archive 587c8df6a4baff3595868e462d60ae3bd49516cf exp_elevator_h7  | tar -x -C ../upstream_refs/h7_587c8df
     mkdir -p ../upstream_refs/h4c_c73b071 && git archive c73b071fcded3661580b9f635198a4b949b66d66 exp_elevator_h4c | tar -x -C ../upstream_refs/h4c_c73b071
     mkdir -p ../upstream_refs/h5_f2287c4  && git archive f2287c4c03595564b7e9e4a31e2e83c40dddcf3d exp_elevator_h5  | tar -x -C ../upstream_refs/h5_f2287c4
     mkdir -p ../upstream_refs/hw_bench_3532398 && git archive 3532398ad996a6e9dfdecb7f10f42e7e4b6af09d exp_gpu_bench_hw | tar -x -C ../upstream_refs/hw_bench_3532398
     ```
   - 启动本地 16 挂载只读服务：
     ```bash
     python3 exp_space_h9/web/serve.py --port 8210
     ```
   - 在本地浏览器打开：
     - **戴森 Style E 实时交互**：`http://127.0.0.1:8210/exp_space_h9/web/index.html?scene=dyson`
     - **海岸电梯（H8b 修复 +8.0 m & H7 发射）**：`http://127.0.0.1:8210/exp_space_h9/web/index.html?scene=coast`
     - **真机 RTX 3050 一键 8 场景 `?bench=1`**：`http://127.0.0.1:8210/exp_space_h9/web/index.html?bench=1`
     - **零改动回退入口**：`http://127.0.0.1:8210/exp_elevator_h5e/web/index.html` 与 `http://127.0.0.1:8210/exp_dyson_h8/web/index.html`

---

## 六、一键复现命令

```bash
# 1. 54 份锁定输入 + 267 张 H7 ROI + VBO 数学 + 零复制 + 16 挂载服务冒烟审计（6/6）
python3 exp_space_h9/tools/verify_h9_inputs.py

# 2. 全量 19 门禁自动化评估、24 帧时域闪烁审计、H6b 修复审计、3 轮热切与独占 8 场景 ?bench=1
python3 exp_space_h9/tools/run_h9_eval.py --phase check12 --port 8214
python3 exp_space_h9/tools/run_h9_eval.py --phase check34 --port 8214
python3 exp_space_h9/tools/run_h9_eval.py --phase bench   --port 8214

# 3. 无字 720p30 4.0 s Style E 戴森群短片录制与 PyAV 独立解码校验
python3 exp_space_h9/tools/capture_h9_clips.py --clip dyson_styleE --port 8216

# 4. 生成 4 张高清中文展板、离线交接包、freeze.json 并在干净临时目录完成开箱核验
python3 exp_space_h9/tools/build_h9_boards_and_freeze.py --verify-clean-dir
```
