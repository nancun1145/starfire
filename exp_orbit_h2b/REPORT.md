# 《星火》04 H2B 单件图生三维与保形换材质 — 第一阶段预演报告

> [!IMPORTANT]
> **当前阶段结论：第一阶段（独立开工部分）全部通过；第二阶段（正式 P / R / G 实测对比）阻塞于两项外部输入，尚未产生正式候选，未占用 `exchange/candidates_v1/`。**
> **Git 状态：基于父提交 `ffa143041e01e9a947411b73df37603da393df59` 仅新增 `exp_orbit_h2b/`，已按用户明确授权推送至独立分支 `exp/orbit-h2b`（不强推），同步提供可下载 ZIP。**

---

## 1. 画面一览与总状态表（先看结果与决策）

### 1.1 第一阶段视觉产物（按正常屏距与局部细节分别核验）

| 产出物 | 相对路径 | 画面与用途说明 |
|---|---|---|
| **H1 轮廓控制图（标注版）** | `manual/send/cowl_control_annotated.png` | 严格按 H1 `build_station_glbs.py` 八边形截面（`z=+126..+158 m`）精确投影，锁定 5 个可辨认工业特征 |
| **白底单件概念图（可直接送混元 3D）** | `manual/send/cowl_white.png` | `1024×1024` 无损 PNG；边缘纯白度 `100.0%`、中央八边形贯通孔纯白度 `100.0%`、单一无遮挡主体、零飞船/内芯/阴影/文字 |
| **真实 PBR 读写探针 6 格展板（调试代理）** | `preflight/renders/board_pbr_probes.png` | 证明 `baseColor`/`emissive` sRGB 解码、`metallicRoughness` 线性 G/B 对调、`normal` 线性法线开关、UV0 棋盘、H1 旧读法与中性白模全部独立生效 |
| **多角度装配、穿口剖切与 H1 A/B 机位展板（调试代理）** | `preflight/renders/board_assembly_views.png` | 含 `sun_default` vs `sun_relight_stress` 换光、正视开孔、侧后视 `z=126` 接缝、轴向剖切（清晰可见飞船进舱净空）、H1 Camera A / B |
| **注入故障反例 3/3 捕获展板** | `preflight/renders/board_error_injections.png` | 证明自动检测与渲染探针可同时抓出 **封口（Plugged Bore）**、**坐标偏移（Shifted Origin）**、**UV 错读（UV Misread）** |

![轮廓控制图](manual/send/cowl_control_annotated.png)

![白底单件概念图（已通过 100% 质检，请用于混元 3D Studio）](manual/send/cowl_white.png)

![真实 PBR 读写探针证明展板（仅限调试代理，非 AI 实测）](preflight/renders/board_pbr_probes.png)

![多角度装配、轴向剖切与 H1 机位展板（仅限调试代理）](preflight/renders/board_assembly_views.png)

![注入故障反例 3/3 捕获展板](preflight/renders/board_error_injections.png)

### 1.2 裁决与状态矩阵（严格区分：通过 / 限用 / 失败 / 未测）

| 项目 / 组别 | 判定 | 实测摘要 | 阻塞 / 限制说明 |
|---|---|---|---|
| **H1 基线核对与几何审计** | **通过（含 6 项差异登记）** | `station_spec.json` SHA-256 精确吻合；查出 H1 代码 `zr=124.5` 实心封口缺陷（详见第 2 节） | 上游只读，需同步提醒 03 与 06 避坑 |
| **白底单件概念图 (`manual/send/cowl_white.png`)** | **通过（待真人审阅）** | `1024×1024`，边界纯白 `100.0%`，中央贯通孔纯白 `100.0%`，无飞船/内芯/投影/文字，1 次生成通过 | 待用户目视确认并上传至混元 3D Studio |
| **几何净空与装配门禁 (`tools/inspect_and_fit.py`)** | **通过** | 调试代理 `face_r=14.6500 m`（顶点 `15.8570 m`）、飞船扫掠净空 `4.7085 m`、轴向封口射线 `0` 命中、有向体积 `+22,070.85 m³`；3/3 注入反例 + H1 `z=123.3` 封口全部抓出 | 正式装配尺寸仍待 03 `fit.json` 最终锁定 |
| **WebGL2 真实 PBR 读写探针 (`web/`)** | **通过** | 0 控制台/页面报错；5/5 探针断言通过（棋盘 MAD=63.85、M/R 对调 MAD=15.90、法线开关 MAD=3.07、相对 H1 旧读法 MAD=19.32、外部 Group-R 贴图替换 MAD=63.46） | 仅在调试代理上验证通路，非真实 AI 贴图画质结论 |
| **WebGL2 实时运行性能** | **限用（仅软渲已测；真机未测）** | 720p SwiftShader 同步 P50=`231.8 ms` / P95=`242.4 ms`；1080p P50=`446.4 ms` / P95=`451.2 ms` | 无物理 GPU；真机 GPU 帧率与 10 秒视频解码均为**未测** |
| **组别 P（03 参数化原件）** | **未测** | — | 等待上游 03 `exp/orbit-h2a` (`exp_orbit_h2a/exchange/cowl_v1/`) |
| **组别 R（保形换材质）** | **未测** | 外部换贴图加载通路已验证（`overrideTextures`） | 等待 03 原始网格 P（及可选 G 回件做 `R_transfer`） |
| **组别 G（混元 3D 图生外壳）** | **未测** | — | 等待用户一次手工混元 3D 生成回传 `manual/return/cowl_hunyuan.glb` |

### 1.3 自评与真人反馈区分

- **本轮自评（自动化指标 + 代理目视抽检）**：
  - 按正常屏距看整图（`board_assembly_views.png`）：八边形截锥体体量、骨白分瓣、石墨收口、单条不对称赭金检修条在 H1 Camera A/B 与近景 3/4 下均清晰可辨，前口与飞船进舱关系明确，换光（`sun_default` ↔ `sun_relight_stress`）明暗翻转响应充分（独立外罩 MAD=`21.065`）。
  - 按局部裁切看细节（`board_pbr_probes.png`）：M/R 对调后骨白陶瓷明显转为高反光金属质感、法线开关后嵌槽倒角高光彻底消失、H1 旧读法退化为平坦顶点色，证明 PBR 渲染链无静默失效。
  - 按反例展板看拦截力（`board_error_injections.png`）：封口黑板、偏移错位与飞船碰撞、坍缩紫蓝条纹棋盘均肉眼及程序双重抓出。
- **真人反馈（待补充）**：
  - `manual/send/cowl_white.png` 审美与结构是否符合你对星火环站对接罩的预期：**待用户确认**。
  - 混元 3D Studio 实际生成质量与后续第二阶段 P/R/G 画质盲评：**待第二阶段补充**。

---

## 2. H1 只读基线核对与 6 项差异登记

已核验只读基线 `nancun1145/starfire` 提交 `ffa143041e01e9a947411b73df37603da393df59`（分支 `exp/orbit-station-h1`）：
- `exp_orbit_station_h1/station_spec.json` 字节 SHA-256 = `6ed289413f5c29c13e3946ac4b74f0609c3b20eee0f1cf3f37892d5b52dd9a4b`（**完全匹配**）。
- 已审阅 `REPORT_H1.md`、`HANDOFF_H2.md`、`concept_art_hero.webp` 与 `h1_replay_10s.mp4`（`1280×720, 30 fps, 300 帧, 10.00 s`）。

经源码与三角面级实测，登记以下 **6 项必须留痕的基线差异/缺陷**：

1. **[高危缺陷] H1 `fixed_occluder_proxy.glb` 在 `z = 123.3 / 125.7 m` 存在未记录的实心封口盖板**：
   - `exp_orbit_station_h1/tools/build_station_glbs.py:1476` 构建 `zr = 124.5 ± 1.2 m` 加强肋环时误传 `add_lofted_loop(..., cap0=True, cap1=True)`，导致生成了两张封死通道的实心八边形圆盘（`inspect_and_fit.py` 在 `z∈[115,158]` 扫出 `16` 条轴向封口射线命中，`exact_min_face_to_axis = 0.0000 m`！）。由于货运飞船在 `t=9.1 s` 船头最深伸入至 `z = +118.0 m`，该实心盖板实际穿模阻挡飞船。本实验调试核心及可换外罩均严格保持 `z=+115..+158 m` 贯通无封板，并已写入 `HANDOFF.md` 提醒 03 与 06。
2. **名义空腔深度与实际建模深度不一致**：
   - `station_spec.json` 写明 `docking_bay_interior_depth_m = 32.0`（对应 `z = 126..158 m`），而 `build_station_glbs.py` 实际掏空至 `z = 115.0 m`（深度 `43.0 m`），以容纳 44 m 货运飞船船头到达 `z = 118.0 m`。因此可换外甲（`z = +126..+158 m`）后端 `z = +126 m` 处**绝对禁止封底**，必须平滑贯通对接至核心后腔。
3. **面到轴最小净空 vs 顶点半径与代码注释偏差**：
   - 在 `z > 125.9 m` 段，H1 `fixed_occluder_proxy.glb` 的最小顶点半径为 `14.4105 m`，而**真实面到轴最小距离为 `14.4000 m`**（12 盏引导灯中心 `r=14.48 ± 0.08 m` 略微凸入名义 `14.5 m` 内侧 `0.10 m`；导轨内沿 `14.78 - 0.28 = 14.50 m` 与代码注释 `14.42 m` 不符；八边形平面中点距轴比外接圆顶点近 `cos(22.5°) = 0.9239`，即近 `8.24%`）。相对货运飞船扫掠外包络 `r_max = 9.9415 m`，真实最小净空仍达 `4.4585 m`（调试代理外罩 `14.6500 m`，净空 `4.7085 m`）。
4. **35 mm 镜头标称与 `vertical_fov_deg = 37.8°` 投影差异**：
   - 全画幅 35 mm 镜头在 16:9（36×20.25 mm）下的严格垂直视场为 `32.27°`，但 `station_spec.json` 与 `js/station_math.js` 实际采用 3:2 垂直片高对应的 `37.8°`。本试装台严格以 H1 真实投影 `37.8°` 为准。
5. **`camera_B` 描述与实际旋转符号差异**：
   - `station_spec.json` 注释写 `+20.0 deg azimuth`，实际字段为 `orbit_delta_deg_about_world_y = -20.0`（坐标 `[-551.171, 128.0, 374.046]`）。本试装台严格读取坐标原值。
6. **H1 `js/glb_loader.js` 旧版限制**：
   - H1 加载器仅绑定 `POSITION/NORMAL/COLOR_0/TEXCOORD_0`，并复用 `COLOR_0.a` 编码材质标签、`TEXCOORD_0.y` 编码层 ID，UV 面积坍缩率为 `100%`（`uv_area = 0.0`），完全不采样任何 glTF PBR 贴图或 `TANGENT`。本实验新建 `web/js/glb_pbr_loader.js` 实现真实 PBR 采样，并在着色器中保留 `probe_h1_legacy` 对照模式。

---

## 3. 关键指标与探针实测数据

### 3.1 几何净空与故障门禁 (`preflight/geometry_audit.json`)

| 试件 / 样本 | 三角面 | 面到轴最小距离 | 顶点最小半径 | 飞船扫掠净空 | 轴向封口命中 | 有向体积 (m³) | 门禁结果 | 抓出的故障 |
|---|---:|---:|---:|---:|---:|---:|---|---|
| `debug_cowl_proxy`（调试代理） | 128 | **14.6500 m** | 15.8570 m | **+4.7085 m** | 0 | +22,070.85 | **PASS** | 无（流形闭合、零坍缩 UV、4 张 PBR 贴图齐备） |
| `err_plugged_bore`（注入反例 1） | 144 | 0.0000 m | 0.0000 m | -9.9415 m | **16** (z=152m) | +22,070.85 | **FAIL (已捕获)** | `BORE_PLUGGED`, `BORE_UNDERSIZED`, `SHUTTLE_CLEARANCE_FAIL`, `NON_MANIFOLD_EDGES` |
| `err_shifted_origin`（注入反例 2） | 128 | 10.1154 m | 10.9790 m | +0.1739 m | **6** (z=135m) | +22,070.85 | **FAIL (已捕获)** | `BORE_PLUGGED`, `BORE_UNDERSIZED`, `SHUTTLE_CLEARANCE_FAIL`, `FIT_ALIGNMENT_FAIL` (`xy=2.563m, z_front=6.305m`) |
| `err_uv_misread`（注入反例 3） | 128 | 14.6500 m | 15.8570 m | +4.7085 m | 0 | +22,070.85 | **FAIL (已捕获)** | `UV_MISREAD_OR_COLLAPSE_FAIL` (`u_span=0.010, v_span=0.020, uv_area=0.0128, flipped=0.875`) |
| `h1_fixed_occluder` (`z∈[126,158]`) | 5,196 | 14.4000 m | 14.4105 m | +4.4585 m | 0 | — | 审计参考 | 检出 H1 坍缩 UV (`collapsed=1.0, uv_area=0.0`) 与引导灯凸入 `0.10 m` |
| `h1_fixed_occluder` (`z∈[115,158]`) | 5,196 | 0.0000 m | 0.0000 m | -9.9415 m | **16** (z=123.3m) | — | **检出 H1 缺陷** | 精确抓出 H1 `zr=124.5` 实心肋板封口缺陷 |

### 3.2 WebGL2 真实 PBR 读写探针实测 (`preflight/preflight_qa_report.json`)

| 探针对照项（相对 `pbr_npr` 基准） | RGB 平均绝对差 (MAD / 255) | 最大通道差 (/ 255) | 显著变化像素占比 (\|Δ\|>5) | 验证结论 |
|---|---:|---:|---:|---|
| **UV0 棋盘格覆写** (`probe_checkerboard`) | 63.847 | 216 | 92.52% | **通过** — 确认真实采样 `TEXCOORD_0` 与 `SRGB8_ALPHA8` |
| **金属度/粗糙度对调** (`probe_mr_swap`) | 15.902 | 67 | 73.38% | **通过** — 确认线性 `RGBA8` 纹理 G(粗糙)/B(金属) 通道独立驱动高光与漫反射 |
| **法线贴图关闭对照** (`probe_normal_off`) | 3.067 | 123 | 11.36% | **通过** — 确认线性切线空间法线 + `TANGENT` 真实扰动接缝倒角光照 |
| **相对 H1 旧读法** (`probe_h1_legacy`) | 19.316 | 213 | 57.26% | **通过** — 保留 H1 顶点标签旧路径且与真实 PBR 明显可区分 |
| **外部贴图替换路径** (`overrideTextures` 预演 Group R) | 63.458 | 171 | 93.42% | **通过** — 未修改 GLB 几何即可动态替换外部 PBR 贴图 |
| **独立外罩换光响应** (`sun_default` ↔ `sun_relight_stress`) | 21.065 | 186 | 31.36% | **通过** — 3D 世界空间实时重照，无死阴影锁死 |
| **正视前口贯通度 vs 封口反例** | 干净中心亮度 `243.65/255` | 封口中心亮度 `48.19/255` | — | **通过** — 视觉与像素双重拦截封口 |

### 3.3 运行环境与性能遥测（严格区分软件渲染与真机）

- **设备与系统**：云端 Linux VM（`Linux-6.18.65-x86_64`，2-vCPU Intel Xeon @ 2.30 GHz，无物理 GPU）。
- **浏览器与后端**：Headless Chrome `159.0.8154.6`，WebGL 2.0，`ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)`（纯 CPU 软件渲染）。
- **同步测量口径**：`1×1 gl.readPixels` 强制渲染完成同步屏障（杜绝无头 Chromium 异步 `rAF` 虚报 `16.67 ms`），完整装配场景（母星球面背景 + H1 旋转环 + 局部核心 + 外罩 + 货运飞船，Camera A）。
  - **1280 × 720**（采样 24 帧，总时长 `5.64 s`）：**P50 = 231.8 ms**，**P95 = 242.4 ms**，Mean = 234.83 ms，Min = 228.5 ms，Max = 271.4 ms（约 `4.31 FPS`）。
  - **1920 × 1080**（采样 16 帧，总时长 `7.15 s`）：**P50 = 446.4 ms**，**P95 = 451.2 ms**，Mean = 446.83 ms，Min = 434.1 ms，Max = 466.5 ms（约 `2.24 FPS`）。
- **离线耗时**：轮廓图 ~1.2 s；代理建模与几何审计 ~2.5 s；全套 21 图 + 3 展板 + 40 帧压测 ~55 s。
- **视频解码表现**：**未测**（第一阶段无 10 s 对照视频）。
- **真机硬件 GPU 表现**：**未测**（本环境无独立/核显物理 GPU）。

---

## 4. 清单校验与从空目录复跑命令

- **第一阶段预演清单**：`exp_orbit_h2b/preflight/freeze_preflight.json`（含 45 个文件，排除清单自身），清单字节 SHA-256 =
  `6c55f26be7dfca1e2c4a83a414bf850e034629dafa405a07a3fffe13dd429ea0`
- **正式交接目录**：`exp_orbit_h2b/exchange/candidates_v1/` **未占用**（留待第二阶段收到 03 后生成正式 `freeze.json`）。

### 可复跑命令（在仓库独立工作副本的 `exp_orbit_h2b/` 目录下执行）

```bash
# 1. 重建 H1 八边形轮廓约束图（需依赖只读基线 ../exp_orbit_station_h1/）
python3 tools/draw_contour_control.py

# 2. 重建调试代理 GLB、3 个注入故障反例与 PBR 探针贴图
python3 tools/build_debug_proxy.py

# 3. 执行精确面到轴净空、飞船扫掠体与拓扑/UV 审计（输出 preflight/geometry_audit.json）
python3 tools/inspect_and_fit.py

# 4. 运行无头 Playwright WebGL2 PBR 探针、多角度装配渲染与 720p/1080p 软渲遥测
python3 tools/run_probe_qa.py

# 5. 生成第一阶段预演冻结清单与可下载 ZIP 包
python3 tools/freeze_candidates.py --mode preflight
python3 tools/package_zip.py
```

*(交互浏览试装台：在支持浏览器的本地机器上运行 `python3 web/serve.py --port 8124`，访问 `/exp_orbit_h2b/web/index.html`。)*
