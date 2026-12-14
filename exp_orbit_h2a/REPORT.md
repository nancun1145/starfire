# 实验 03（H2A）技术美术与三维工程验收报告｜天枢环站正式几何与绘画着色

> **实验目标**：检验既有 H1 英雄概念图（[`concept_art_hero.webp`](file:///home/antigravity/nancun1145/starfire/exp_orbit_station_h1/assets/concept/concept_art_hero.webp)）能否指导一套**可扩建（`cargo_pod_01`）、可换光（`sun_default ↔ sun_relight_stress`）、可换机位（`Cam A ↔ Cam B -20°`）、原速 10 秒旋转（`36°/s`）仍具古典厚涂油画质感（Style E）**的参数化正式三维资产，并优先冻结交付实验 04 所需的可换前罩 `cowl_v1` 与面向实验 06/07 的整站交接包 `station_v1`。  
> **隔离与范围声明**：独立单人完成（未调用子智能体）；以 `exp/orbit-station-h1`（`ffa143041e01e9a947411b73df37603da393df59`）为只读父版本，**仅新增 `exp_orbit_h2a/`**，未修改仓库任何受追踪文件；**仓库状态：已获用户明确授权推送至独立分支 `exp/orbit-h2a`（不强推）**，同时保留可下载冻结包 `cowl_v1.zip` 与 `station_v1.zip`。到 H2A 停止，未执行 04（图生三维试件）、06（候选装回裁决）或 07（离线精绘）。

---

## 一、核心画面与决策总表（先给画面与决策）

### 1.1 关键视觉交付物索引（先看正常窗口 720p/1080p 原速与全貌，再看局部裁切）

| 审片顺序 | 产物文件 | 审片尺度与核心验证内容 |
| :---: | :--- | :--- |
| **1. 正常窗口原速回放** | [`deliverables/h2a_replay_10s_clean.mp4`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/h2a_replay_10s_clean.mp4) | `1280×720`、`30 fps`、`300 帧`、`10.000 s` 无标记无 HUD 基准回放（Cam A + `sun_default` + 空货舱 + F1+选择性 F3），完整展示环体 `360°` 自转、赭金检修段穿越静止轴港遮挡与穿梭船减速滑入中空对接舱 |
| **2. 1080p 干净无标记静态帧** | [`h2a_hero_camA_1080p.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/h2a_hero_camA_1080p.png)、[`h2a_hero_camB_1080p.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/h2a_hero_camB_1080p.png)、[`h2a_relight_camA_1080p.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/h2a_relight_camA_1080p.png)、[`h2a_relight_camB_1080p.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/h2a_relight_camB_1080p.png)、[`h2a_hero_ocean_1080p.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/h2a_hero_ocean_1080p.png) | 全尺寸 `1920×1080` 原图审片：Cam A/B × 双太阳 × 陆/海母星 |
| **3. 原画 / H1 / H2A 同框总览** | [`deliverables/compare_h1_concept_h2a.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/compare_h1_concept_h2a.png) | 上排：概念原画 vs H1 实时同帧 vs H2A 正式三维；下排：Cam B、Cam A 换光、Cam B+换光+货舱全实景动态渲染 |
| **4. 8 态完整矩阵** | [`deliverables/matrix_8state_overview.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/matrix_8state_overview.png) | `Cam A/B × 双太阳 × 有无 cargo_pod_01` 共 8 态同屏总览 |
| **5. 局部与专项实证板** | [`ring_segment_precheck.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/ring_segment_precheck.png)、[`compare_neutral_f1_f3.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/compare_neutral_f1_f3.png)、[`proof_pbr_texture_paths.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/proof_pbr_texture_paths.png)、[`proof_camB_relight.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/proof_camB_relight.png)、[`proof_shuttle_opaque_bore.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/proof_shuttle_opaque_bore.png)、[`proof_f3_tracking_and_portholes.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/proof_f3_tracking_and_portholes.png)、[`h2a_workbench_ui_720p.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/h2a_workbench_ui_720p.png) | 单段 15° 环段预检、中性/F1/F3 局部对比、PBR 真实采样路径证明、B 机位换光修复与错光反例、强制不透明穿舱净空对比 H1 穿模缺陷、F3 物体空间笔触追踪与屏幕锁定反例、舷窗凹框防穿透与中文交互界面 |

### 1.2 验收结论总表（严格区分：通过 / 限用 / 失败 / 未测）

| 评估维度 | 结论状态 | 核心实测证据与边界说明 |
| :--- | :---: | :--- |
| **第一件交付 `cowl_v1`（给实验 04）** | **通过（PASS）** | 已优先冻结（`cowl_v1/freeze.json` SHA `6ea25290...`、`cowl_v1.zip` `8,250,829 B` SHA `97429fd1...`）。`verify_cowl_fit.py --self-test` 全绿：原件面到轴最小净空 `16.20 m >= 16.00 m`、穿梭船扫掠径向净空 `6.2585 m`、固定内衬 `14.53 m >= 14.50 m`、后隔板鼻尖净空 `3.00 m`；堵孔反例与错轴反例 100% 抓获；白底 3/4 视图与非重叠 UV0 核验通过。 |
| **真实 PBR 贴图解码与采样路径** | **通过（PASS）** | `baseColor/emissive` 严格按 sRGB 解码、`metallicRoughness/normal` 按 Linear 读取；实测 `UV 棋盘格` 变 `270,393 px`、`金粗互换` 变 `242,173 px`、`法线开关` 变 `12,333 px`、`H1 旧读法对照` 变 `208,654 px`。 |
| **正式几何、结构净空与可扩建性** | **通过（PASS）** | 24 段 15° 参数化居住环（LOD0 `20,596` 面 / LOD1 `5,368` 面 `-73.9%`）、剥离外罩的完整固定中轴+3 散热翼（`5,204` 面）、可换外甲（`592` 面 / 替换测试罩 `432` 面）、穿梭船（`1,688` 面）、独立侧货舱（`656` 面）。实测轴承径向净空 `3.50 m`、货舱距环 `51.775 m`、散热翼距环 `104.3245 m`、空目录确定性复跑 5 个 GLB 比特级完全一致（`10.586 s`）。 |
| **B 机位实时换光与 8 态双分辨率测试** | **通过（PASS）** | 完整重现 H1 旧缺陷（`720p t=3.5s plates_only`：H1 Cam A 变 `36,277 px`，**H1 Cam B 变 `0 px`**）；H2A `fixedOnly` 锁曝光排天空排运动件实测 **Cam B 变 `43,015 px`** 且双向反转（变亮>12 计 `22,113 px`、变暗<-12 计 `14,686 px`，`right_minus_left` 偏移 `+26.64`）。8 态 × 8 时刻 × `720p/1080p` 全部 `0↔10 s` 回环 `MAE=0.0`，3× 连续循环 `0 px` 漂移，逆序切换/换壳还原 `MAE=0.0`，WebGL2 卸载 `426 → 0` 句柄零泄漏。 |
| **强制不透明穿梭船穿舱净空（`t=6.5..9.1 s`）** | **通过（PASS）** | H2A 强制不透明至 `t=9.1 s` 鼻尖 `z=118.0 m` 距后隔板 `z=115.0 m` 净空 `3.0 m`，无穿壁无穿模；正常版按规格于 `t=8.4 s (0.90) → t=9.1 s (0.00)` 恢复淡出。 |
| **F1 + 选择性 F3 实时厚涂油画风格** | **限用（LIMITED）** | 相对中性 PBR 已建立清晰的“暖骨白受光—焦茶色凹槽 AO—冷青灰母星反照阴影”油画阶调，且物体空间 F3 笔触在 36°/s 旋转中完全随几何锁定（0 游动、0 闪烁）。**限用边界**：为避免 720p/1080p 旋转摩尔纹，远景 F3 经 `mipFade` 克制收敛，整站远景下其手绘厚涂笔触感仍弱于静态手绘概念图；更适合实时交互/多机位/换光基线，若追求剧场级纯手绘厚涂上限需交由实验 07 离线精绘衔接。 |
| **本查看器单 GLB 独立内嵌贴图显存** | **限用（LIMITED）** | 为保障 04/06/07 单文件自包含导入，8 个正式 GLB 各自内嵌 PNG 副本，当前未做跨 GLB 贴图池化的查看器解码上界为 **`417.92 MB`**（贴图 `409.84 MB` + 几何 `8.08 MB`）；正式入游须改用共享材质纹理池（可压降至约 **`~68 MB`** 贴图 + `16 MiB` 阴影图）。 |
| **保留反例与上游 H1 遗留缺陷（预期失败项）** | **失败（FAIL — 已按预期抓获）** | ① H1 `fixed_occluder_proxy.glb` 在 `z=125.7 m` 存在实心封口盖（`CONFLICT-00`，强制不透明飞船撞入 `7.7 m`）与导灯侵入 `0.10 m`（`CONFLICT-02`）；② H1 Cam B `plates_only` 换光 `0 px` 缺陷；③ H2A 刻意开关 `bugCamBWrongLight` 返回 `0 px` 被脚本抓获；④ F3 `f3Mode=2` 屏幕锁笔触产生明显游动（`diff=287,807 px`）；⑤ `verify_cowl_fit.py --self-test` 堵孔（`r=5.67 m`）与错轴（倾角 `2.775°`）反例均被拦截。 |
| **目标实机物理 GPU 帧时与流畅度** | **未测（UNTESTED）** | 本云端虚拟机为 2-vCPU Xeon，无物理 GPU，仅测得 ANGLE SwiftShader CPU 软件光栅化数据（`720p P50 = 829.8 ms`，`1080p P50 = 1313.3 ms`）。**严禁将软件帧时当作实机显卡表现**，真机表现必须由实机设备补测。 |
| **真人艺术与视觉审片意见** | **未测（待真人审片）** | 本报告所有画面观察均属自动化量化与工程师自评，**尚未获得真人艺术总监/玩家审片反馈**，已与自评严格分栏。 |

---

## 二、先看原画，再动模型：可见细节清单、规格取舍与 F 分支迁移审计

### 2.1 上游冻结基准核对

- **父版本**：`nancun1145/starfire` 分支 `exp/orbit-station-h1` 提交 `ffa143041e01e9a947411b73df37603da393df59`（只读验证通过）。
- **规格 SHA-256**：[`exp_orbit_station_h1/station_spec.json`](file:///home/antigravity/nancun1145/starfire/exp_orbit_station_h1/station_spec.json) = `6ed289413f5c29c13e3946ac4b74f0609c3b20eee0f1cf3f37892d5b52dd9a4b`（与指令要求逐字节一致）。
- **概念图 SHA-256**：[`concept_art_hero.webp`](file:///home/antigravity/nancun1145/starfire/exp_orbit_station_h1/assets/concept/concept_art_hero.webp) = `336dd0e5e05181120fab0561eb7436dea759a5407ce42e955b685a7c96f557c8`。
- **真实投影复核**：严格继承 [`station_math.js`](file:///home/antigravity/nancun1145/starfire/exp_orbit_station_h1/js/station_math.js) 与 [`h1_renderer.js`](file:///home/antigravity/nancun1145/starfire/exp_orbit_station_h1/js/h1_renderer.js) 的相机与世界光矩阵（`camera_A` `[-390, 128, 540] → [-12, -18, 4]`、`vfov=37.8°`；`camera_B` `-20°` 环绕；`sun_default=[+0.8226, +0.2408, +0.5150]`、`sun_relight_stress=[-0.8409, +0.2603, -0.4745]`），**零机位作弊、零裁窄、零贴原画覆盖**。

### 2.2 原画可见细节清单与承担载体分工（附透视歧义与规格取舍）

| 原画可见细节 | 图上对应关系 | 优先级 | 承担载体（轮廓几何 / 结构细节 / 材质 / 笔触） | H2A 实现情况与**公开规格取舍** |
| :--- | :--- | :---: | :--- | :--- |
| **1. 外轮廓与八角厚环剪影** | 单座八角倒角居住环（外径 296 m、内径 216 m、厚 38 m）+ 贯穿前后中轴与后部三翼 | **P0** | **轮廓几何** | 24 段 15° 参数化环体 + 精确倒角，严格锁 `station_spec.json`。**取舍**：原画中左下主散热翼拉得更低更显眼；锁规格后在 Cam A 被环体遮挡一半，切到 Cam B（`-20°`）完整露出，不改规格迁就单帧构图。 |
| **2. 环带内侧透空与纵深** | 环内侧退进的暗石墨走廊、沃伦斜撑桁架与环中大片露母星负空间 | **P0** | **轮廓几何 + 结构细节** | `ring_inner_truss_depth_m = 6.4 m`、`ring_inner_promenade_recess_m = 2.4 m`，X 交叉内桁架在旋转中持续透出蓝灰母星与深空。 |
| **3. 三辐开放桁架与止转轴承** | 120° 均布的 3 根立体盒状桁架（`90° / 210° / 330°`）+ 中央定子/转子滑环间隙 | **P0** | **轮廓几何 + 结构细节** | 7 节 X 交叉开放桁架 + 中央输运管；实测定子外径 `26.0 m` 与转子内径 `29.5 m` 保留 `3.50 m` 清晰通光缝隙。 |
| **4. 前轴层叠与中空八角对接舱** | 阶梯式前轴壳体 + 可换八角前外罩（`z=126..158 m`）+ 真实中空深膛与侧空货舱接口 | **P0** | **轮廓几何 + 结构细节 + 材质** | 固定核心与可换外甲彻底解耦（`z=126 m` 共用接缝与石墨加强法兰）；空腔深通至 `z=115 m` 并配备内退导轨与导灯；左下空货舱接口 `[-24,-14,88] m` 独立留空。 |
| **5. 明暗交界与冷暖对比** | 受光面暖骨白象牙色、交界处微暖赭灰过渡、背光面冷青蓝母星反照、接缝焦茶色深 AO | **P0** | **材质 + F1 分组着色** | 实时世界光 + `2048×2048` 9-tap PCF 阴影贴图 + F1 三阶明暗分组。**公开取舍**：概念原画对 Cam A 前轴左舷（背对 `+X` 太阳）手动提亮了暖光以增强视觉冲击；H2A 拒绝伪造假光源，坚持物理一致世界光——因此 Cam A 默认光下前轴左舷诚实落入冷青灰行星反照影，而在换光（`sun_relight_stress`）下该面立即转为明亮暖骨白。 |
| **6. 骨白陶瓷 vs 拉丝石墨 vs 赭金金属差别** | 哑光大块陶瓷装甲瓦、低明度硬朗拉丝石墨骨架、半光泽暖赭金维护区 | **P0** | **材质（PBR 贴图）+ F1 受控高光** | 真实 1024px 四通道贴图分离：`ceramic`（`R=0.72–0.86, M=0.04–0.08`）、`graphite`（`R=0.40–0.58, M=0.72–0.84`）、`ochre`（`R=0.34–0.50, M=0.48–0.58`）；GGX 高光经晨昏门控并压低掠射菲涅耳，消除塑料油光与切线假亮边。 |
| **7. 赭金检修段（`44°–78°`）** | 环体右上非对称 34° 赭金隔热装甲 + 暗石墨龙门加强框架与微弱标识灯 | **P1** | **结构细节 + 材质 + F3 笔触** | 作为旋转方向与追踪地标，随环刚性以 `36°/s` 转动并穿越前轴遮挡边缘，F3 厚涂笔触 1:1 锁死在赭金装甲本地坐标上。 |
| **8. 稀疏暖色舷窗尺度** | 环内廊与检修带克制的暖琥珀色点状舷窗（严禁霓虹灯带） | **P1** | **结构细节（凹框）+ 自发光贴图** | 实建模凹框（深度内退，杜绝穿透外墙漏光），搭配低饱和暖琥珀 `emissiveTexture`（sRGB）。 |
| **9. 表面油画笔触肌理** | 陶瓷与赭金大面上的手工刷痕起伏、颜料冷暖微偏 | **P1** | **选择性 F3 物体空间笔触** | `512×512` 环形无缝 RGBA8 笔触高度/梯度/冷暖图，按局部物体空间三平面采样 + 硬件 Mipmap + `fwidth` 导数预过滤，仅在受光/半影陶瓷与赭金大面生效，保护细桁架与舷窗。 |
| **10. 母星弧面与干净深空** | 左下方弯曲蓝灰行星与大气边缘光 + 大片安静深空 | **P1** | **母星实时球面着色器** | 原样复用项目现役 `planet_albedo_land/ocean.webp` 与解析 3D 射线球体 `gl_FragDepth`。**取舍**：不绘制原画中的装饰性星云雾气，保持项目 L0 真实太空基调。 |

### 2.3 `exp/f-ship-npr`（`feb35f8`）着色器迁移与舍弃清单

严格只读参考提交 `feb35f8dfa5db649a8402b25a6bc08c353e6e18b` 下的 `f1_painterly.frag.glsl` 与 `f3_brushstroke.frag.glsl`：
- **已迁移至 [`f1_station_painterly.frag.glsl`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/shaders/f1_station_painterly.frag.glsl) 与 [`f3_station_brushstroke.frag.glsl`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/shaders/f3_station_brushstroke.frag.glsl)**：
  1. 线性空间三阶明暗分组（无硬阶梯赛璐珞带），将骨白陶瓷/石墨/赭金的受光—交界—阴影关系收束为油画体块；
  2. 晨昏门控受控 GGX 高光（[`evalPainterlySpec`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/shaders/f1_station_painterly.frag.glsl#L82-L102)，`smoothstep(0.03, 0.24, ndlRaw)`、衰减菲涅耳 `0.36`、限制峰值 `2.8`），根治硬科幻金属塑料高光与切线假亮边；
  3. 物体空间厚涂笔触（[`strokeTangentGrad`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/shaders/f3_station_brushstroke.frag.glsl#L90-L102) 与 4 通道 `f3_impasto_brush_512.png`，含 `uF3Mode=1` 独立笔触层与 `uF3Mode=2` 屏幕锁定反例），并针对轨道站环/轴几何改造为局部三平面采样与 `fwidth` 抗闪烁淡出。
- **明确舍弃**：
  1. 青铜港船体特有的水线裁切/湿润变暗（`uClipWaterline` / `uWaterDarken`）、点光源提灯（`uLamp*`）、以及木质/布料材质分支；
  2. 旧交接文档中误写的铁路、枕木与道岔配置（彻底剔除，零残留）。

---

## 三、第一件冻结交付 `cowl_v1`（给实验 04）与 H1 冲突审计

### 3.1 冻结包规格与实测结果

- **交付路径**：[`exp_orbit_h2a/exchange/cowl_v1/`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/exchange/cowl_v1/) 与 [`exp_orbit_h2a/exchange/cowl_v1.zip`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/exchange/cowl_v1.zip)（`8,250,829 B`）。
- **不可静默修改冻结哈希**（已在整站打包阶段再次校验 100% 未变）：
  - `cowl_v1/freeze.json` SHA-256：`6ea252907e514a5f05ca0e9c7557e25bbc7b36322a757868168fe39400971397`
  - `cowl_v1.zip` SHA-256：`97429fd1614819a82ec6a9be1bea24944c00ec923780fddc0ae57bb0d563544f`
  - `cowl.glb` SHA-256：`af4f6fc204e9a0fdd6b6dac0f7602fa11288a4d5090876bb40fa76c5f578b9b3`（`592` 三角面、`1,776` 顶点、3 材质槽 `mat_cowl_ceramic / mat_cowl_graphite / mat_cowl_beacon`、10 张内嵌 PBR 贴图、非重叠 `[0.02..0.98] × [0.04..0.967]` UV0）
  - `fit.json` SHA-256：`f1c728528220f8eaa102d0b2e74ae2c97c812cd6facbe30a6abfcf0b4b03992b`
- **验装脚本自测（[`verify_cowl_fit.py`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/exchange/cowl_v1/verify_cowl_fit.py) `--self-test`，结果见 [`cowl_v1_verify_report.json`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/cowl_v1_verify_report.json)）**：
  - **原件 `cowl.glb`**：几何、索引、UV0、材质、精确三角面到 `+Z` 轴距离（`min_face_r = 16.20 m >= 16.00 m`，高于名义孔径 `14.50 m` 达 `1.70 m`）、共轴对齐（轴倾 `0.0°`、端面质心偏移 `0.0 m`）、63 步 PCHIP 穿梭船扫掠净空（最大扫掠半径 `9.9415 m` → 距外罩净空 **`6.2585 m >= 4.50 m`**，距固定内衬 `14.53 m` 净空 `4.59 m`，后隔板鼻尖净空 `3.00 m`）——**全部 PASS**。
  - **故意堵塞通道反例**：精确面到轴距离跌至 **`5.67 m < 16.00 m`**、飞船扫掠净空 `-4.271 m` —— **已抓获（FAIL）**。
  - **故意错轴反例**：轴倾 **`2.775° > 0.5°`**、后端偏心 `7.420 m`、前端偏心 `5.870 m`、外包络超限 `27.508 m > 26.20 m`、孔径侵入 `9.266 m` —— **已抓获（FAIL）**。

### 3.2 上游 H1 历史冲突清单（以 03 的 `fit.json` 为装配依据，保留旧反例不修改 H1）

通过精确解析“点到三角形平面至 Z 轴最小距离”（而非 H1 原有的仅测面质心法）对只读基线 `exp_orbit_station_h1/assets/meshes/fixed_occluder_proxy.glb` 进行审计，**发现 3 项实质尺寸/接口冲突并全部在 `cowl_v1/fit.json` 登记**：

| 冲突编号 | H1 规格/旧模型现状 | 根因诊断 | H2A 修正方案（不改动 H1 只读文件） |
| :--- | :--- | :--- | :--- |
| **`CONFLICT-00`**<br>实心法兰盖封死对接通道 | H1 `build_station_glbs.py:1476-1483` 对 `z=124.5±1.2 m` 加强肋使用了实心封盖，在 **`z=125.7 m` 彻底封死空腔**（面到轴最小半径 **`r_face = 0.0 m`**，136 个侵入三角面）。 | H1 校验仅测三角形质心（盖板质心位于 `r=17.2 m`），且正常播放下穿梭船于 `t=8.4..9.1 s` 淡出至 `alpha=0`，掩盖了穿墙碰撞！ | H2A `fixed_core_ref` 与 `hub_fixed_body_formal` 将 `z=124.5 m` 接缝环改为真正中空环形放样（内平面距 `14.65 m`），通道畅通至 `z=115.0 m`。保留 H1 旧 GLB 在 [`proof_shuttle_opaque_bore.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/proof_shuttle_opaque_bore.png) 第 6 格作穿模实证。 |
| **`CONFLICT-01`**<br>规范深度 32 m vs 真实空腔 43 m | `station_spec.json` 写明 `docking_bay_interior_depth_m = 32.0`（`z=126..158 m`），但 H1 网格与穿梭船进港轨迹（`t=9.1 s` 中心 `z=140 m`、鼻尖 `z=118.0 m`）需要延至 `z=115.0 m`（总深 `43.0 m`）。 | 若在 `z=126.0 m` 封后壁，不透明穿梭船鼻尖将深撞 `8.0 m`。 | 永久固定核心内膛保持畅通至 `z=115.0 m`（留出 **`3.0 m`** 鼻尖净空）；**可替换外甲 `cowl.glb` 严格占据 `z=+126.0..+158.0 m`（长 `32.0 m`）外层壳体**，与永久内衬解耦。 |
| **`CONFLICT-02`**<br>对接导灯侵入名义孔径 | H1 `build_station_glbs.py:1542` 导灯置于 `r=14.48±0.08 m`，内表面突出至 **`r_face = 14.40 m`**（侵入 `14.50 m` 禁入柱 `0.10 m`，120 个侵入面）。 | 导灯盒体几何尺寸未做内退偏置。 | H2A 将永久导轨内退至 `r_face = 14.56 m`、导灯内退至 **`r_face = 14.53 m`**，严格满足 `>= 14.50 m` 零侵入。 |

---

## 四、正式环站制作：单段预检、纹理路径、着色对照与统一测试

### 4.1 单段 15° 环段放回整站预检与迭代修正

严格按流程先生成单段可重复曲面环段（[`ring_segment_15deg.glb`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/assets/ring_segment_test/ring_segment_15deg.glb)，`716` 面）与单段+单辐条放回整站预览体（[`ring_single_segment_in_station.glb`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/assets/ring_segment_test/ring_single_segment_in_station.glb)，`3,960` 面），再复制到 24 段完整居住环（[`station_build_manifest.json`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/assets/meshes/station_build_manifest.json)）：
- **首轮视觉预检发现的问题**：① 受光面骨白陶瓷在高曝光下略微过曝发白，拉近“白模”观感；② F3 笔触在 Cam A 主视距因 `mipFade` 阈值过窄而过早衰减，远景厚涂感偏弱；③ 截图隐藏 HUD 后右上角仍残留“显示 HUD”按钮。
- **针对性修正后复查（[`ring_segment_precheck.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/ring_segment_precheck.png)）**：将 `exposure` 收至 `1.00`、`groupedDiff` 上限收至 `0.82`、强化凹槽焦茶色 AO 罩染与背光冷青蓝行星反照、放宽笔触尺度 `uStrokeScale = 0.026` 与 `mipFade [0.14, 0.44]`、新增 `capture-clean` 无标记抓图模式。复查确认环段厚度、负空间、内桁架纵深与冷暖层次已脱离 H1 白模质感，满足 24 段阵列复制门槛。

### 4.2 真实 PBR 贴图路径与着色器消融实证

- **贴图路径实证（[`proof_pbr_texture_paths.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/proof_pbr_texture_paths.png)、[`stage1_visual_metrics.json`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/stage1_visual_metrics.json)）**：
  - `UV 棋盘格替换` vs 正常：`270,393 px`（`52.16%`，`MAE=29.77`）—— 证明 UV0 真实驱动贴图采样，非顶点色；
  - `金属度/粗糙度通道对调` vs 正常：`242,173 px`（`46.72%`，`MAE=27.01`）—— 证明 Linear `G=Roughness / B=Metallic` 真实参与光照；
  - `法线贴图关闭` vs 开启：`12,333 px`（`2.38%`，`MAE=0.29`）—— 证明切线空间 Linear 法线贴图真实生效；
  - `保留 H1 旧读法（COLOR_0.a + TEXCOORD_0.y）` vs 正式版：`208,654 px`（`40.25%`）—— 保留同屏对照能力。
- **中性 PBR vs F1 vs F1+选择性 F3（[`compare_neutral_f1_f3.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/compare_neutral_f1_f3.png)）**：
  - **Cam A 整站**：F1 vs 中性改变 `88,144 px`（`9.56%`，`MAE=4.01`），消除暗面死黑与塑料高光；F3 vs F1 改变 `47,285 px`（`5.13%`），在保持远景桁架与轮廓锐利的前提下为陶瓷与赭金大面注入厚涂肌理。
  - **赭金检修段近景**：F1 vs 中性改变 `313,227 px`（`33.99%`），F3 vs F1 改变 **`254,821 px`（`27.65%`，`MAE=2.21`）**，可见清晰的油画刮刀脊线与冷暖颜料变化。
- **F3 物体空间追踪与舷窗检查（[`proof_f3_tracking_and_portholes.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/proof_f3_tracking_and_portholes.png)）**：
  - `t=0.0 s → t=0.4 s`（旋转 `+14.4°`）追踪同一块赭金装甲板：物体空间笔触与板面严格 1:1 刚性随转，无接缝切断、无摩尔纹闪烁；开启反例 `f3Mode=2`（屏幕锁定笔触）立即产生显著“磨砂玻璃游动”缺陷（与正确物体空间版差分 **`287,807 px`**）；内廊凹框舷窗近景验证零外墙穿透漏光。

### 4.3 统一自动化 QA 矩阵实测汇总（[`qa_report.json`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/qa_report.json)）

1. **B 机位换光重现与修复实锤（[`proof_camB_relight.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/proof_camB_relight.png)，`720p, t=3.5s`, 锁曝光, 排除天空与运动件）**：
   - **重现 H1 旧缺陷**：H1 `build_painted_plates.py:6-12` 未生成 `camB_relight` 绘片，导致实测 H1 `plates_only` 换光在 Cam A 变化 **`36,277 px`（>0）/ `32,746 px`（>4）**，而在 **Cam B 精确为 `0 px`（`MAE = 0.0`）**。
   - **验证 H2A 真实几何换光**：H2A `fixedOnly` 换光在 Cam A 变化 `31,555 px`（双向反转：`+15,465 px` 变亮>12、`-10,311 px` 变暗<-12），在 **Cam B 变化 `43,015 px`（`4.67%`，`MAE=2.94`，`Max=191`）**，且受光方向严格反向（左舷面向 `-X` 新太阳明显提亮 **`+22,113 px` (>12)**，对侧倒角压暗 **`-14,686 px` (<-12)**，`right_minus_left` 亮度差由 `+0.79` 翻转为 `+27.43`，净偏移 **`+26.64`**）。
   - **保留故意错光失败例**：勾选交互面板/API 的 `bugCamBWrongLight` 后，Cam B 固定层被强行锁回默认太阳，差分立刻跌为 **`0 px`**，证明检测脚本能够实时抓获该类回归故障。
2. **8 态 × 8 时刻 × 双分辨率（`1280×720` & `1920×1080`）**：
   - 全部 8 态（`S0..S7`：Cam A/B × `sun_default / sun_relight_stress` × `empty / cargo_pod_01`），每次均先恢复基准再单改/交叉改，逐态检查 `t = 0, 2, 3.5, 4, 6, 7.8, 8, 10 s`。
   - **全部 16 组（8 态 × 2 分辨率）的 `0.0 s vs 10.0 s` 回环差均为 `MAE = 0.0000`，`max_abs = 0`**；基线每帧 `32–33` Draw Calls / `28,080` 三角面，安装 `cargo_pod_01` 后 `40` Draw Calls / `28,736` 三角面。
3. **3× 连续循环与尾帧→首帧**：
   - `0 s vs 10 s`、`10 s vs 20 s`、`20 s vs 30 s` 连续三次全部 `0 px` 差异（`MAE = 0.0000`）；末帧 `9.9667 s → 0.0 s` 平滑步进 `MAE = 1.5556`（`70,234 px` 正常 1/30 s 运动步进，零跳变）。
4. **分层隔离、逆序切换、可换外甲与零泄漏卸载**：
   - **分层隔离**：固定层 `t=0 vs t=5 s` `MAE = 0.0`（绝对静止）；隐藏旋转环差分 `85,763 px`；母星陆地↔海洋切换差分 `586,164 px`。
   - **逆序切换与换壳复原**：逆序开关全部状态后归位 `MAE = 0.0`；前罩换为 `cowl_alt_test.glb` 差分 `3,986 px`，隐藏前罩露出永久内衬差分 `4,510 px`，一键还原 `cowl_v1` 后 **`MAE = 0.0`**。
   - **720p HUD 布局**：顶栏 `620×36 px`、右抽屉 `324×700 px`，零重叠、零溢出（[`h2a_workbench_ui_720p.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/h2a_workbench_ui_720p.png)）。
   - **卸载与重载**：销毁前实时托管 `426` 个 WebGL2 对象（`7` Program、`230` Buffer、`35` VAO、`152` Texture、`2` FBO），`dispose()` 后 **`totalLive = 0`**、`activeRafLoops = 0`；重新挂载恢复就绪，全程浏览器控制台错误 **`0`**。

---

## 五、自评与真人反馈分栏（严禁混淆）

### 5.1 工程师与自动化自评（客观优点与坦诚不足）

- **已证明成立的核心能力**：
  1. **架构突破**：在全站实时真三维下彻底解决 H1 2D 固定绘片在 Cam B（`97.27%` 重绘）与换光（`79.84%` 重绘）时的重绘雪崩，并根除 H1 Cam B 换光 `0 px` 静默回退与 `z=125.7 m` 实心穿模两大隐藏缺陷。
  2. **风格迁移可行性**：F1 三阶明暗分组 + 晨昏门控高光 + 选择性物体空间 F3 笔触，确实能把硬科幻骨白陶瓷/石墨/赭金从“冷硬塑料 PBR”拉向“暖光冷影油画体块”，且在 36°/s 原速旋转下完全不泳动、不闪烁。
- **坦诚指出的视觉差距（对比 `concept_art_hero.webp`）**：
  1. **远景手工厚涂密度差距**：概念原画由画师在单帧上自由叠加了浓重的干笔飞白、粗重焦茶色勾边与大气雾晕；H2A 实时三维在 720p/1080p 原速旋转下必须受限于防闪烁与防摩尔纹预过滤，全站中远景的油画手工厚重感仍略逊于静态原画（尤其在细长后散热翼与平滑前轴过渡段）。
  2. **建筑微细节密度**：当前参数化网格（`28,080` 绘制面）保证了极高的剪影与结构净空精度，但在外置天线、管道束、局部检修爬梯等非对称微叙事构件上仍比概念图简洁，后续可在不改主轮廓与 `fit.json` 的前提下在 06/07 或中模精修阶段增补。
  3. **Cam A 默认光前轴偏冷**：因严格遵守世界光向不做假光，Cam A 前轴左舷处于母星冷青反照影中，视觉重心比原画（画师手动补暖）略低调；若美术希望 Cam A 默认光下前轴更跳脱，需通过调优 `station_spec.json` 太阳方位角（需全局升版）而非破坏世界光一致性。

### 5.2 真人反馈

- **当前状态**：**`待真人审片`（未测）**。
- 建议真人审片重点查看：① [`h2a_replay_10s_clean.mp4`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/h2a_replay_10s_clean.mp4) 在正常窗口 100% 缩放原速播放下，厚涂笔触感与环体转速是否舒适；② [`compare_h1_concept_h2a.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/compare_h1_concept_h2a.png) 中 Cam A 前轴背光影调是否可接受；③ [`compare_neutral_f1_f3.png`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/deliverables/compare_neutral_f1_f3.png) 中 F3 笔触强度是否需再微调。

---

## 六、运行测试环境、四类耗时分离与性能分位数

### 6.1 运行测试设备与后端声明

- **设备**：Ubuntu 24.04 远程 Linux 虚拟机，`Intel(R) Xeon(R) CPU @ 2.30GHz`（`2 vCPU / 2 Cores`），`7.8 GiB RAM`，**无物理 GPU**。
- **浏览器与图形后端**：无头 Chromium `159.0.8154.6`，WebGL 2.0（OpenGL ES 3.0 Chromium），渲染器 `ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)`（纯 CPU 软件光栅化）。
- **同步围栏修正说明**：首次测量时发现 Chromium 多进程命令缓冲对 `gl.finish()` 异步返回导致虚报 `0.1 ms`；已立即修正为与 H1 同口径的 **`1×1 gl.readPixels` 同步 GPU 围栏**并全量重测，确保数据真实可信。

### 6.2 离线耗时、视频编码、软件渲染与真机表现四分离表

| 性能类别 | 测试对象与条件 | 实测耗时 / 分位数 | 说明与口径边界 |
| :--- | :--- | :--- | :--- |
| **1. 离线几何生成耗时**（纯 CPU Python） | 空目录确定性复跑 [`build_formal_station.py`](file:///home/antigravity/nancun1145/starfire/exp_orbit_h2a/tools/build_formal_station.py)（产出 5 个正式 GLB + 2 个环段原型 + 净空校验） | **`10.586 s`**（单次全量） | 不含浏览器，比特级复现验证通过 |
| **2. 视频 PNG 解码 + ffmpeg 编码耗时** | `300 帧` `1280×720` PNG 解码并压制 H.264 `yuv420p` CRF 18 `+faststart` | **`11.30 s`**（约 `37.7 ms/帧`） | 与渲染读回严格分离计时 |
| **3. CPU 软件光栅化（ANGLE SwiftShader）— 720p** | 实际画布 `1280×720`，F1+F3 着色，`33` Draw Calls，`28,080` 三角面，预热后采样 `20 帧`（总采样时长 `16,379.7 ms`，`1×1 readPixels` 围栏） | `min = 762.0 ms`<br>**`P50 = 829.8 ms`**<br>**`P95 = 875.8 ms`**<br>`max = 969.5 ms`<br>`mean = 819.0 ms`（`1.22 fps`）<br>切镜重绘母星峰值：`1780.8 ms` | 低于 H1 软件中位帧时（`1161.3 ms`），因 H2A 单 Pass 物体空间 F3 省去了 H1 的全屏 8 扇区 Kuwahara 后处理；300 帧录制总渲染+读回耗时 `375.88 s`（`total_wall = 387.19 s`） |
| **3. CPU 软件光栅化（ANGLE SwiftShader）— 1080p** | 实际画布 `1920×1080`，F1+F3 着色，`33` Draw Calls，`28,080` 三角面，预热后采样 `15 帧`（总采样时长 `20,263.4 ms`，`1×1 readPixels` 围栏） | `min = 1296.8 ms`<br>**`P50 = 1313.3 ms`**（`1.58×` vs 720p）<br>**`P95 = 1462.7 ms`**<br>`max = 1467.9 ms`<br>`mean = 1350.9 ms`（`0.74 fps`）<br>切镜重绘母星峰值：`3203.9 ms` | 同样低于 H1 1080p 软件中位帧时（`2392.1 ms`）；仅作软件回归与相对缩放参考 |
| **4. 实机物理 GPU 表现**（720p / 1080p） | 目标玩家硬件（集显/独显） | **`未测`** | 本环境无物理 GPU，禁止用 SwiftShader 推算真机帧率 |
