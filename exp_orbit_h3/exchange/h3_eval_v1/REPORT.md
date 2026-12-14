# 《星火》实验 07（H3）——同一套几何的离线厚涂对照报告

> **一句话结论（决策先行）**：在**锁定主镜头 + 固定太阳方向 + 无频换装配**（仅 `S0_A_def_empty`：Cam A + 默认太阳 + 空货舱）前提下，保留正式三维源做 **Cycles 离线分层（O）+ 真实笔触 UV/静态精绘（K）**，在正常窗口与原速播放下比 H2 实时（P）**明显更接近原画**（`concept_art_hero.webp`），且零轮廓错位、零贴图滑动、零穿舱漏边。但一旦涉及**新增机位（Cam B）、动态换太阳光向（`sun_relight_stress`）或装配新增部件（`cargo_pod_01`）**，Cam A 的 K 静态绘片即刻大面积失效（8.3万–13.6万像素偏差），每增一态需整套重渲与重绘。因此对个人开发者而言，H3 结论为 **【限用：仅推荐用于核心固定主镜 Hero 展示；不推荐作为多机位/换光/高频装配的主渲染路线】**。

---

## 1. 验收分级总览（通过 / 限用 / 失败 / 未测）

| 模块 / 评测项 | 结论分级 | 实测依据与说明 |
| :--- | :---: | :--- |
| **同一冻结输入复现 P（1080p 对齐 H2A）** | **通过** | `t=3.5s` 1080p 与 `exp_orbit_h2a` 冻结 Hero 比对 `MAE = 0.0`、`max_abs = 0`、`changed_gt0_px = 0`（零像素漂移）。 |
| **O 离线 Cycles 投影 / 轴向 / 分层重组** | **通过** | Cam A/B × 720p/1080p 轮廓平均残差 `0.049–0.089 px`（`IoU 0.991–0.997`）；四层深度重组 vs 单通直出 `MAE = 0.3286`。 |
| **K 离线厚涂精绘（Cam A 默认光整段 `S0`）** | **通过（仅限 S0）** | 4 张独立油画厚涂/鬃毛笔刷源（无上传私有资产）；UV 绑定动态环 + 1,500 笔部件/深度裁切静态精绘（39/39 自发光像素保护）；经短片门控抗闪点修复后，桁架重投影残差 `13.90` 低于 O（`16.60`），`f0 vs f300` 回环 `MAE = 0.0`。 |
| **H3 整体路线用于个人开发者生产** | **限用** | **仅限固定主镜头（如 `S0`）**。Cam B / 换光 / 加装货舱会直接使 K 绘片失效；8 态全段若全按 H3 烘焙，单机 CPU 烘焙与人工修图将呈乘数级膨胀（详见 `DECISION.md` 与 `COST.md`）。 |
| **T9 可选时域重投影小试** | **失败（已撤回，未混入主对照）** | 在 `O` 的 `f=220..250` 单独试跑深度+ID+运动矢量重投影（运动模糊关闭），导致细桁架高频边缘能量损失 **`6.68%`**（`max_abs = 54.25`），按规格撤回，P/O/K 主对照绝对未混入任何单边时域滤波。 |
| **故意保留的 5 项失败反例（验证检测有效）** | **已检出（反例保留）** | ① 错用 35mm 横向传感器（`IoU=0.495`, 均值误差 `17.71 px`）；② 忘记 Y-up→Z-up 轴转换（前罩飞离环顶、太阳反向）；③ B 机位错用默认光（P/O 均为 `0 px` 检出，对比 H1 旧缺陷 A `36,277 px` / B `0 px`）；④ 强贴 Cam A K 绘片到 Cam B/换光/货舱（135,946 / 100,642 / 82,875 px 失效）；⑤ 首次 K 精绘法线高频闪点（短片门控拦截并留证）。 |
| **目标实机物理 GPU 实时帧率** | **未测** | 当前远程环境为无物理 GPU 的 `2-vCPU Intel Xeon @ 2.30 GHz / 7.8 GiB RAM` Linux 虚拟机，仅测得 Chromium ANGLE SwiftShader 软件 WebGL2 与 CPU 视频解码。 |
| **真人艺术审片主观反馈** | **未测（待真人审片）** | 本报告所有画质描述均为工程师对照原画的自评与客观指标，**严格独立于真人审片意见**。 |

---

## 2. 画面对照：先看正常屏距与原速，再看 1:1 局部裁切

> **查看顺序建议**：先原速播放 `deliverables/clip_POK_compare_6p5_9p2.mp4`（2.73s 重点遮挡片段）与 `deliverables/full_POK_compare_10s.mp4`（10s 完整 300 帧同步三栏对比），或本地启动静态服务打开 `exp_orbit_h3/index.html` 按快捷键 `1/2/3` 同帧瞬切 P/O/K，再对照下方全画幅与 1:1 裁切图板。

### 2.1 原画 vs P（实时）vs O（离线分层）vs K（离线精绘）——全画幅正常屏距
- 实物图板：[board_pok_fullframe_gate.png](./deliverables/board_pok_fullframe_gate.png)
- 交互播放器界面（720p 实拍）：[h3_player_ui_720p.png](./deliverables/h3_player_ui_720p.png)
- 原速对比视频：
  - 重点片段（`t = 6.5–9.2s`，82 帧 @ 30fps）：`deliverables/clip_P_6p5_9p2_720p.mp4`、`clip_O_6p5_9p2_720p.mp4`、`clip_K_6p5_9p2_720p.mp4`、`clip_POK_compare_6p5_9p2.mp4`
  - 全段 10 秒（300 帧 @ 30fps）：`deliverables/full_P_10s_720p.mp4`、`full_O_10s_720p.mp4`、`full_K_10s_720p.mp4`、`full_POK_compare_10s.mp4`

**步骤 1 登记的原画两项最明显质感损失与最难时序边界（在 P 中的表现 vs O/K 改善情况）**：
1. **质感损失①——骨白陶瓷机械平铺与前轴偏蓝发粉**：实时 P 中 F3 笔触在 670m 视距受 `mipFade` 衰减，大环陶瓷偏均一冷白，前轴与可换外罩受半球环境光影响呈偏冷灰蓝塑料感。
   - **O 的变化**：Cycles 光线追踪阴影与物理半球母星反光立即压实了空间层级与明暗纵深，但陶瓷与前轴仍偏冷灰 CAD/PBR 观感。
   - **K 的变化（工程师自评）**：UV 绑定油画厚涂底纹 + 焦茶色（Burnt Umber）缝隙油洗 + 静态前轴 1,500 笔方向性干笔高光与倒角塑形后，骨白陶瓷恢复了概念图里的**暖象牙白—灰褐冷暖过渡与手绘块面感**，前轴厚重体量明显更贴近 `concept_art_hero.webp`。
2. **质感损失②——内环沃伦桁架与轴承段明暗发灰、对比不足**：实时 P 单通 2048px 阴影贴图下，内环细桁架与暗石墨轴承偏乳灰发飘。
   - **O / K 的变化（工程师自评）**：Cycles 精确射线遮蔽大幅拉开了深石墨钢构与暖白陶瓷的黑白对比，前轴八边形对接舱口内部深邃且金色导引灯清晰，内环桁架结构辨识度显著强于 P。
3. **最难保持的时序边界**：`t = 7.0–8.6s`（峰值 `t = 7.8s`）**赭金检修段与细辐条桁架从静止前轴/外罩背后穿出**，叠加 `t = 6.5–9.1s` **货运穿梭船滑入中空八边形对接舱口**。
   - O 与 K 将静态层按深度拆为 `fixed_aft`（固定轴+翼+对接舱内衬）与 `fixed_cowl`（可换前罩 `z=126..158m`），配合每像素真实米制深度排序预乘 Alpha 合成，彻底消除了对接舱口边缘漏色与遮挡跳变。

> **自评与真人审片分离声明**：以上对 K 优于 P/O 的画风判断仅代表工程执行侧自评（`自评`）；**真人艺术审片意见尚未收集（`未测 / 待真人审片`）**，不得把本自评替代真人终审。

### 2.2 Exact 1:1 原生像素裁切与边缘/笔触来源核查
- 1:1 像素裁切对比板：[board_pok_crops_1to1_gate.png](./deliverables/board_pok_crops_1to1_gate.png)
- K 精绘溯源（原图 O → 选定编辑区遮罩 → 落笔笔触层 → 修后 K → 5× 差分 → 真实油画笔刷源）：[board_k_overpaint_provenance.png](./deliverables/board_k_overpaint_provenance.png)
- 门控抗闪点返工前后 1:1 对照：[board_k_gate_anti_sparkle_fix.png](./deliverables/board_k_gate_anti_sparkle_fix.png)
- 预乘 Alpha 细丝边缘、舷窗高光与赭金穿遮挡追踪：[board_h3_edges_porthole_truss_audit.png](./deliverables/board_h3_edges_porthole_truss_audit.png)
- 穿梭船入舱（`t=8.4s` / `t=9.1s` 淡出开 vs 强制不透明）：[board_h3_shuttle_bore_opaque.png](./deliverables/board_h3_shuttle_bore_opaque.png)

**1:1 裁切诚实记录的剩余瑕疵**：
- 受远程 Ubuntu Blender 4.0.2 无 OpenImageDenoise 降噪器与 2-vCPU 算力限制，动态旋转环在 `16 spp` 下，赭金检修段在 1:1 放大时仍保留轻微路径追踪颗粒感（`ochre_reproj_mae_u8 = 22.28`，已从首轮 `28.74` 降低 22.5%），但原速 720p 正常屏距下无明显闪烁、无滑动、无轮廓断裂。
- 预乘 Alpha 细丝跨越亮母星大气边缘（`board_h3_edges_porthole_truss_audit.png` 第 1 行）无黑边镶边；前轴 39 个自发光舷窗/导引灯像素 100% 保护未涂糊。
- `t=9.1s` 暂时关闭淡出（强制穿梭船不透明）后，P（`diff=638 px`）、O（`472 px`）、K（`462 px`）均完整呈现在八边形中空对接舱内部，**零穿模**。

---

## 3. 几何对齐、AOV 通道与保留的负例证据

### 3.1 O vs P 投影对齐实测（[o_alignment_report.json](./exchange/h3_eval_v1/deliverables/o_alignment_report.json)）
- 坐标换算：`glTF (+Y up, +Z forward)` → `Blender (+Z up, -Y forward)` 严格采用共轭变换 `M_b = Rx(+90°) @ M_yup @ Rx(-90°)`；相机采用 `sensor_fit='VERTICAL'`、`sensor_height=24.0mm`、`lens = 12 / tan(37.8° / 2)`、主点 `(0, 0)`。
- 实物证据板：[board_o_alignment_and_negatives.png](./deliverables/board_o_alignment_and_negatives.png) 与 [board_o_aov_passes_and_layers.png](./deliverables/board_o_aov_passes_and_layers.png)，以及关闭动态件后的底层静态补全图 [o_fixed_dynamic_off_completion_720p.png](./deliverables/o_fixed_dynamic_off_completion_720p.png)。

| 对齐项 | Silhouette IoU | 质心残差 (px) | 轮廓均值误差 (px) | 轮廓 P95 (px) | 结论 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Cam A 固定层 (720p / 1080p) | 0.99439 / 0.99616 | 0.441 / 0.371 | 0.049 / 0.049 | 0.000 / 0.000 | **通过** |
| Cam B 固定层 (720p / 1080p) | 0.99498 / 0.99673 | 0.266 / 0.268 | 0.049 / 0.050 | 0.000 / 0.000 | **通过** |
| Cam A 整站 t=0.0 / 3.5 / 7.8s (720p) | 0.9926 / 0.9925 / 0.9930 | 0.077 / 0.085 / 0.089 | 0.063 / 0.064 / 0.066 | 1.000 | **通过** |
| Cam A 整站 t=3.5s (1080p) | 0.99447 | 0.095 | 0.071 | 1.000 | **通过** |
| **负例 NEG-1**：错用 35mm 横向传感器 | **0.49475** | **7.177** | **17.705** | **41.049** | **已检出（保留）** |
| **负例 NEG-2**：忘记 Y-up→Z-up 轴转换 | **0.98624**（前罩飞离） | **1.005** | **0.182**（max 11.18） | 1.000 | **已检出（保留）** |

- **四层独立重组误差**（`fixed_aft` + `fixed_cowl` + `ring` + `shuttle` 深度排序合成 vs Cycles 单通直出，t=7.8s）：`MAE = 0.3286`（视觉不可辨）。

---

## 4. 8 态统一测试、Cam B 换光对比与未覆盖策略

### 4.1 机位与光向支持覆盖表（严格不偷偷回落）
- 8 态 O 代表帧总览：[board_h3_8state_o_matrix.png](./deliverables/board_h3_8state_o_matrix.png)
- K 静片强贴失效审计（3×3 真 O vs 错贴 Cam A K vs 差分热图）：[board_h3_k_invalidation_audit.png](./deliverables/board_h3_k_invalidation_audit.png)

| 状态 ID | 机位 | 太阳预设 | `cargo_pod_01` | P 实时（300f 720p/1080p） | O 离线分层 | K 离线精绘 | 强贴 Cam A K 失效像素（>10 u8） |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`S0_A_def_empty`** | Cam A | `sun_default` | 空 | **通过（300f 全段）** | **已批准全段（300f）** | **已批准全段（300f）** | 基准（0） |
| `S1_A_def_cargo` | Cam A | `sun_default` | 加装 | **通过（300f 全段）** | 仅 `t=3.5s` 代表帧（全段**未覆盖**） | **未覆盖**（弹窗拦截） | **82,875 px**（缺货舱与接触阴影） |
| `S2_A_rel_empty` | Cam A | `sun_relight_stress` | 空 | **通过（300f 全段）** | 仅 `t=3.5s` 代表帧（全段**未覆盖**） | **未覆盖**（弹窗拦截） | **100,642 px**（受光面与本影全反转） |
| `S3_A_rel_cargo` | Cam A | `sun_relight_stress` | 加装 | **通过（300f 全段）** | 仅 `t=3.5s` 代表帧（全段**未覆盖**） | **未覆盖**（弹窗拦截） | >100,000 px（光向+装配双重失效） |
| `S4_B_def_empty` | Cam B | `sun_default` | 空 | **通过（300f 全段）** | 仅 `t=3.5s` 代表帧（全段**未覆盖**） | **未覆盖**（弹窗拦截） | **135,946 px**（-20° 透视轮廓全错位） |
| `S5_B_def_cargo` | Cam B | `sun_default` | 加装 | **通过（300f 全段）** | 仅 `t=3.5s` 代表帧（全段**未覆盖**） | **未覆盖**（弹窗拦截） | >135,000 px（视角+装配双重失效） |
| `S6_B_rel_empty` | Cam B | `sun_relight_stress` | 空 | **通过（300f 全段）** | 仅 `t=3.5s` 代表帧（全段**未覆盖**） | **未覆盖**（弹窗拦截） | >140,000 px（视角+光向双重失效） |
| `S7_B_rel_cargo` | Cam B | `sun_relight_stress` | 加装 | **通过（300f 全段）** | 仅 `t=3.5s` 代表帧（全段**未覆盖**） | **未覆盖**（弹窗拦截） | >140,000 px（三因素全失效） |

> **未覆盖防护实测**：在 `exp_orbit_h3/index.html` 与 `run_qa_h3.py` 中，切换到 `S1–S7` 的 K 模式或 O 非 `t=3.5s` 帧时，播放器强制显示红色警示横幅说明失效原因，**绝对禁止静默回落到 Cam A K 绘片**；仅当用户主动勾选反例开关 `bugForceWrongKPlate` 时才呈现失效对比。

### 4.2 H1 旧 Cam B `0 px` 缺陷 vs 新 P / O Cam B 固定件真实换光（锁曝光、排天空运动件）
- 实物证据板：[board_h3_camB_relight_and_failures.png](./deliverables/board_h3_camB_relight_and_failures.png)
- **复现 H1 旧基线**（720p, `t=3.5s`, `plates_only`）：Cam A 变化 **`36,277 px`**，Cam B 变化 **`0 px`**（精确复现规格所述 H1 缺陷）。
- **P 实时新 Cam B 固定件换光**（锁曝光 `1.12`，关闭天空与运动件）：真实变化 **`43,015 px`**（增亮 >12 级 `22,116 px`，变暗 <-12 级 `14,395 px`，左右亮度差偏移 `+26.62`）；勾选**故意错用默认光反例**后精确检出 **`0 px`**。
- **O 离线 Cycles 新 Cam B 固定件换光**（锁曝光 `1.12`，`S4_fixed` vs `S6_fixed`）：真实变化 **`43,491 px`**（增亮 `34,556 px`，变暗 `4,604 px`，左右偏移 `+3.05`）；勾选**故意错用默认光反例**后精确检出 **`0 px`**。

### 4.3 独立层隔离、逆序切换、复原与零泄漏生命周期
- 静态固定层 `t=0s vs t=5s`：`MAE = 0.0`（绝对静止）。
- 旋转环 / 穿梭船 / 陆地↔海洋母星独立层开关：`86,790 px` / `2,335 px` / `558,164 px` 独立响应。
- 逆序切换（`split_pk + CamB + relight + cargo` → `o + CamB` → `p + CamA + relight` → `k + CamA`）并复位基准：`MAE = 0.0`。
- `dispose()` 卸载与 `remount()` 重载：卸载前 P 活跃 GPU 句柄 `250`、O/K 活跃 `14` → 卸载后 **`0 / 0`**，`RAF = 0`，重载成功且 `consoleErrors = 0`。

---

## 5. 四类性能实测分列（严格不混谈）

- **测试设备**：远程 Linux 虚拟机 `Linux 6.18.65 x86_64`，`2-vCPU Intel Xeon @ 2.30 GHz`，`7.8 GiB RAM`，**无物理 GPU**。
- **浏览器与后端**：Playwright Headless Chromium `159.0.8154.6`，WebGL 2.0 `ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)`，`maxTextureSize = 8192`；均含 `1×1 gl.readPixels` 同步 GPU 围栏防止异步虚报。

| 性能类别 | 测试对象与配置 | 实测结果 | 备注 |
| :--- | :--- | :--- | :--- |
| **① 离线烘焙与合成耗时** | Blender 4.0.2 CPU Cycles（720p, 静态 64 spp / 动态 16 spp）+ OpenEXR 合成 | O 全段 300f 渲染 `~43.5 min`；K 全段 300f 渲染 `~44.3 min`（含一次短片门控返工）；8 态 O 代表帧 `192.14s`；300f O+K 合成 `~571s`；Web 分层导出 `580.6s` | 完整逐批次耗时见 `COST.md`。 |
| **② 纯 CPU 视频解码** | FFmpeg 6.1.1 `-f null -` 解码 H.264 720p 300 帧成片 | `full_P`: `0.911s` (**`3.04 ms/f`**)<br>`full_O`: `0.986s` (**`3.29 ms/f`**)<br>`full_K`: `1.034s` (**`3.45 ms/f`**)<br>`clip_K` (82f): `0.366s` (`4.47 ms/f`) | 纯视频解码极轻（CPU ~300 fps），但视频无法按图层开关或实时换母星。 |
| **③ 软件 WebGL2（SwiftShader）交互帧时** | `exp_orbit_h3/index.html` 同步 `readPixels` 围栏（720p 采 12 帧 / 1080p 采 10 帧） | **720p**：<br>• P：`P50=797.2ms`, `P95=834.5ms`, `mean=1035.8ms`（12.43s）<br>• O：`P50=489.5ms`, `P95=572.5ms`, `mean=655.2ms`（7.86s）<br>• K：`P50=491.1ms`, `P95=500.4ms`, `mean=637.9ms`（7.65s）<br>**1080p**：<br>• P：`P50=1356.8ms`, `P95=1436.1ms`, `mean=2102.3ms`（21.02s）<br>• O：`P50=1040.0ms`, `P95=1080.3ms`, `mean=1463.4ms`（14.63s）<br>• K：`P50=1041.2ms`, `P95=1104.2ms`, `mean=1479.8ms`（14.80s） | O/K 在软件 WebGL2 下比全 3D 实时阴影的 P 快约 **23%–39%**；剩余耗时主要来自播放器每帧实时渲染项目母星 Shader 并上传 `texImage2D`。 |
| **④ 实机物理 GPU 表现** | 目标桌面/移动端真机 GPU | **未测** | 本环境无物理 GPU，禁止用软件渲染或视频解码推算真机帧率。 |

---

## 6. 附：T9 可选时域小试记录（严格隔离，已撤回）
- **触发依据**：短片门控用 Cycles 精确 2D 运动矢量 + 深度 + 材质 ID 对 O 旋转环进行反向重投影探针检测，因 720p 下 1.5px 细桁架逐帧位移导致双线性插值残差（O 赭金 `17.11`、桁架 `16.60`，高于阈值 `8.5`），触发 T9 隔离验证。
- **隔离试验**（仅截取 O `f=220..250`，`t=7.33–8.33s`，运动模糊关闭）：[board_t9_optional_trial.png](./deliverables/board_t9_optional_trial.png)。
- **结果与处分**：即使启用深度拒绝、材质 ID 校验与 3×3 邻域色域钳制（保守混合权重 `alpha=0.25`），细桁架 Sobel 高频边缘能量仍损失 **`6.68%`**（`max_abs = 54.25`），出现轻微吞线/发软风险。按实验规范**撤回 T9**，主对照 P/O/K 100% 保持原片无时域滤波。
