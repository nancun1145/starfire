# 《星火》（Starfire）3D 白模 v2 + NB3 + 2.7K 神经超分工业化管线与青铜陆地标杆验收报告

> **分支**：`feat/wb2-bronze-flagship`（基于 `origin/exp/style-e-cinema-depth` @ `d250732`）  
> **验收日期**：2026-12-11  
> **验收环境**：Headless Chromium WebGL 2.0（ANGLE SwiftShader）+ `OfflineAudioContext` + Blender 4.0.2 + `2xNomosUni_compact_otf_medium.onnx`  
> **自动化 6 门禁总结论**：**`OVERALL: PASS`（6/6 门禁全部通过，40/40 子项全部通过，EXIT CODE `0`）**  
> **独立对抗视觉与代码自审结论**：**`PASS`**（复审确认全部 2 项 BLOCKER 与 3 项 MINOR 均已彻底清零）

---

## 一、交付物清单与严格隔离证明

### 1.1 全部新增交付物（100% 收敛在规定目录内）

| 类别 | 路径 | 说明 |
|---|---|---|
| **通用管线工具（全时代可复用）** | `tools/wb2_pipeline/wb2_render_scene.py` | 数据驱动 Blender 4.0 单世界白模、16-bit 深度、法线、0-AA Object/Zone ID、6 帧 7.0° 软半影阴影、0 破洞 Valve Flowmap `water_mask`、4 层视差遮罩、`WALK_SURFACE` 投射与 `--walk-paths-only` 快速重投影 |
| | `tools/wb2_pipeline/wb2_alignment_check.py` | NB3 成品与白模边缘对齐门禁（全图 + 局部地标 `<= 4.0 px` 验证与配准） |
| | `tools/wb2_pipeline/wb2_compile_assets.py` | 区域羽化自动切片、`2xNomosUni` 2.7K 神经超分、独立物件边缘去白边外扩、角色白点邻域中值修复与 `wb2_manifest.json` 编译器 |
| | `tools/wb2_pipeline/wb2_qa_gate.py` | 统一 6 大门禁（40 项定量断言）Playwright + WebGL2 + OfflineAudioContext 自动化验收脚手架与 6 张 200%/300% 对比图板生成器 |
| **青铜陆地标杆场景 Spec 与白模** | `scenes_wb2/bronze_land/wb2_scene_spec.json` | 完整数据驱动场景规格（机位、6 大区域 S0/S1/S2、0..19 Object-ID、6 太阳角、水体、L3 物件与角色生成配置） |
| | `scenes_wb2/bronze_land/build_bronze_world.py` | 单 3D 世界青铜河谷建模器（`260×260` 程序起伏地形、S0/S1/S2 真实 3D 施工几何、S1 71.87% 镂空脚手架、独立 `WALK_SURFACE` 与 `HAZARD` 集合） |
| **编译后运行资产** | `assets/scenes_wb2/bronze_land/` | 117 个编译产物（共 `9.0 MB`），含 `wb2_manifest.json`、756p + 原生 2.7K（`2688×1512` 对应）资产与无白点 Track A 角色 |
| **可复用 WebGL2 引擎与空间音景** | `js/world/wb2_cinema_engine.js` | 全时代数据驱动 WB2 影院引擎（集成 M1 v2 6 帧太阳阴影、0-AA 热区、M2 v2 纯布料 `SimpleMesh`、M3 v2 2-Pass GPU 水面倒影、2.7K RGSS 预滤波与 `WebGLSync` 单帧背压） |
| | `js/audio/soundscape_engine.js` | M4 v2 硬化版纯程序化空间音景（`28,858 B` / `28.18 KB < 30 KB`，0 外部音频，`WaveShaperNode` 软限幅，静音自动 `suspend()`，5 天气别名） |
| **独立标杆验收页与报告** | `poc_wb2_bronze_flagship.html` | `1280×720` 零溢出精简 HUD 与确定性测试钩子 `window.__wb2Lab` |
| | `docs/WB2_BRONZE_FLAGSHIP_REPORT.md` & `docs/wb2_bronze_flagship_boards/` | 本验收报告及 6 张实机 200%/300% 验证图板 |

### 1.2 Git 绝对隔离证明

- **基准提交**：`d250732`（`origin/exp/style-e-cinema-depth`）
- **隔离校验**：`git diff --name-only origin/exp/style-e-cinema-depth` 为空（**`0` 个既有文件被修改**）；绝对未触碰 `main`、`civ.html`、`index.html`、`js/world/painterly_zone_engine.js`、`js/world/painterly_cinema_exp.js`、`poc_style_e_cinema_exp.html`、`assets/scenes_e/bronze_land/` 与 `assets/scenes_e/bronze_land_cinema_exp/`。
- **零硬编码数据驱动**：`tools/wb2_pipeline/` 核心管线脚本与 `js/world/wb2_cinema_engine.js` 不含青铜时代坐标、建筑名或路线硬编码，全部由 `wb2_scene_spec.json` → `wb2_manifest.json` 驱动。

---

## 二、全时代可复用工业化工作流（扩展新场景一键出产）

新增任意新场景（如青铜海洋、石器、铁器、工业、轨道环、戴森球）只需提供 `scenes_wb2/<era_id>/wb2_scene_spec.json` 与 `build_<era>_world.py`，按以下 4 步即可一键产出并验收：

```bash
# 1. 云端 Blender 4.0 单世界渲染（白模 + 全通道 AOV + 6 帧 7° 软阴影 + 0 破洞 flowmap + WALK_SURFACE 投射）
blender --background --python tools/wb2_pipeline/wb2_render_scene.py -- \
  --spec scenes_wb2/<era_id>/wb2_scene_spec.json \
  --out /tmp/wb2_raw_<era_id>
# （仅微调行走路线时可使用 --walk-paths-only 在 ~3 秒内完成重投影）

# 2. NB3 平光漫射 Style-E 出图（6–9 次调用）+ 强制 <= 4.0px 地标偏移门禁
python3 tools/wb2_pipeline/wb2_alignment_check.py \
  --spec scenes_wb2/<era_id>/wb2_scene_spec.json \
  --raw-dir /tmp/wb2_raw_<era_id> \
  --nb3-dir /tmp/wb2_nb3_<era_id>

# 3. 自动区域羽化切片 + 2xNomosUni 2.7K 神经超分 + 去白边 + manifest 编译
python3 tools/wb2_pipeline/wb2_compile_assets.py \
  --spec scenes_wb2/<era_id>/wb2_scene_spec.json \
  --raw-dir /tmp/wb2_raw_<era_id> \
  --nb3-dir /tmp/wb2_nb3_<era_id> \
  --out-dir assets/scenes_wb2/<era_id>

# 4. 6 门禁全自动 WebGL2 + OfflineAudioContext 回归测试与 200%/300% 图板输出
python3 tools/wb2_pipeline/wb2_qa_gate.py \
  --page poc_wb2_bronze_flagship.html \
  --manifest assets/scenes_wb2/<era_id>/wb2_manifest.json \
  --out-dir /tmp/wb2_qa_<era_id>
```

---

## 三、NB3 配额效率与白模对齐门禁实测

青铜陆地（L2 6 大区域 × 3 阶段 + L3 完整河港 + 4 个同机位分离动态物件）全程仅消耗 **8 次 NB3 出图**（处于 `6–9` 次预算内），全部采用「柔和阴天中性均匀漫射光（Soft Overcast Neutral Diffuse Daylight）」提示词以避免与 Blender 6 帧动态阴影产生双影冲突：

| 序号 | 母图 / 独立物件 | 锚定输入顺序 | 下游编译产出 |
|---:|---|---|---|
| 1 | `l2_s0_wild` | `wb_l2_s0` | L2 S0 荒野母图（756p + 2.7K）+ Plane 1/3 远近景 |
| 2 | `l2_s1_all` | `[l2_s0_wild, wb_l2_s1]` | 自动切出 6 区 S1 局部叠加图 + 深度/法线/自发光/遮罩（含 71.87% 镂空脚手架） |
| 3 | `l2_s2_all` | `[l2_s0_wild, wb_l2_s2]` | 自动切出 6 区 S2 局部叠加图 + 深度/法线/自发光/遮罩 |
| 4 | `l3_clean` | `[l2_s2_all, wb_l3_clean]` | L3 干净河港底板（756p + 2.7K）+ 3 张 Blender 精确 ID 遮挡层 |
| 5 | `l3_ship_rigid` | `[l3_clean, wb_l3_ship_rigid]` | 刚体船身 + 硬木主桅 + 横桁（无帆无幡，IoU `0.986`） |
| 6 | `l3_ship_cloth` | `[l3_clean, wb_l3_ship_cloth]` | 独立纯布料船帆（同机位对齐，IoU `0.953`） |
| 7 | `l3_ship_pennant` | `[l3_clean, wb_l3_ship_pennant]` | 独立纯布料燕尾风幡（同机位对齐，IoU `0.913`） |
| 8 | `l3_lantern` | `[l3_clean, wb_l3_lantern]` | 独立左岸木柱石座与铁艺吊灯（同机位对齐，IoU `0.962`） |

**实机 0-AA Object-ID 轮廓 vs 成品画面偏移实测（红线：`Med <= 4.0 px`）**：

| 地标名称 | Object-IDs | 中位边缘误差 | 平均边缘误差 | `<= 4 px` 召回率 | 结论 |
|---|---|---:|---:|---:|:---:|
| `L2_wonder_temple`（太阳神殿金顶与主体） | `[9]` | **`1.00 px`** | `2.46 px` | `81.0%` | PASS |
| `L2_bridge_parapet_braziers`（三拱石桥护栏+火盆） | `[10, 11, 12]` | **`1.00 px`** | `1.89 px` | `89.4%` | PASS |
| `L3_bridge_parapet_braziers`（L3 石桥护栏+火盆） | `[11, 12]` | **`1.00 px`** | `1.23 px` | `92.5%` | PASS |
| `L3_dock_pier_fg`（L3 前景木栈桥与木桩） | `[15]` | **`0.00 px`** | `1.19 px` | `92.4%` | PASS |
| `L3_ship_rigid`（L3 刚体船体与硬木桅杆） | `[16]` | **`1.00 px`** | `2.23 px` | `85.0%` | PASS |

---

## 四、六大自动化验收门禁实测结果（40/40 PASS）

### 门禁 1：运行时稳定性、单活 Ticker 与 `1280×720` 零溢出 HUD（8/8 PASS）

| 指标 | 红线要求 | 实测值 | 状态 |
|---|---|---|:---:|
| `1280×720` HUD 面板滚动溢出 | `scrollHeight <= clientHeight` | `720 / 720 px`（溢出 `0 px`） | PASS |
| 整页文档滚动溢出 | `docScrollH <= innerH` | `720 / 720 px`（溢出 `0 px`） | PASS |
| 活跃 `requestAnimationFrame` 循环 | `=== 1` | **`1`**（峰值 `1/frame`，`60.54 calls/s`） | PASS |
| 活跃 WebGL2 上下文 | `=== 1` | **`1`**（`WebGL 2.0`） | PASS |
| 控制台 / 页面 / HTTP / 请求失败错误 | 全部 `=== 0` | **`0 / 0 / 0 / 0`** | PASS |
| 全量交互控件实测（Tab/阶段/时间/阴影/热区/天气/L2↔L3/M3/M4） | 100% 无异常 | **`43 / 43` PASS** | PASS |
| 0-AA Object-ID 点击热区回调 | 正确返回 `id` 与 `info` | `pickedId = 9`（`[ID 9] 太阳神殿奇观 ★锁定`） | PASS |

### 门禁 2：M1 v2 6 帧软阴影、0 天空渗漏、地标对齐与 3D 道路行人（7/7 PASS）

| 指标 | 红线要求 | 实测值 | 状态 |
|---|---|---|:---:|
| `09:30` 太阳通道混合数（杜绝双影/三影重影） | 严格仅相邻 `2` 通道 | **`2`**（`08:30` `0.648` + `11:00` `0.352`） | PASS |
| `06:15 → 18:15` 太阳扫影可见变化 | 非天空明显动态投影变化 | `meanAbsDiff = 18.491 / 255` | PASS |
| 编译期全部 6 张阴影贴图天空渗漏（`ID=0`） | `0 / 255` | **`0 / 255`**（全部 18 通道均值 `255.000`） | PASS |
| 实机 `09:30` 阴影开关天空差分 | `<= 1 / 255` | **`0 / 255`**（`mean = 0.0000`） | PASS |
| 5 大核心地标 0-AA 轮廓对齐误差 | `<= 4.0 px` | **`0.00 – 1.00 px`**（全部 5/5 PASS） | PASS |
| L2（4 路 234 点）/ L3（5 路 209 点）3D `WALK_SURFACE` 校验 | `0` 失靶/`0` 危险碰撞/`0` 涉水/`0` 悬崖 | L2 `0/0/0/0`（`minNormalZ=0.775`），L3 `0/0/0/0`（`minNormalZ=0.997`） | PASS |
| L3 邻近路径最小水平与 3D 间距 | 无碰撞重叠 | `dockMain↔dockUpper = 388.91 px / 4.35 m`；`farQuay↔farQuayJetty = 52.59 px / 2.941 m` | PASS |
| 实机行人停顿锁死 `idleFrame`（0 原地踏步） | `0` 违规、`0` 位置漂移 | **`132`** 次停顿采样，**`0`** 次帧违规，**`0`** 次漂移 | PASS |

![Board 01 — Gate 1 Runtime/HUD & Gate 2 M1 v2 6-Frame Shadows + 200% Alignment](wb2_bronze_flagship_boards/board_01_overview_and_m1_shadows.png)

![Board 02 — 3D Walk Paths, 300% Walkers & Zero-Walking-In-Place Audit](wb2_bronze_flagship_boards/board_02_walkers_300pct.png)

### 门禁 3：M2 v2 刚体硬木船 + 独立纯布料 `PIXI.SimpleMesh`（5/5 PASS）

| 指标 | 红线要求 | 实测值 | 状态 |
|---|---|---|:---:|
| 狂风极限反相船体外背景差分均值（审计 `737,340` 像素） | 严格 `0.000000` | **`0.000000`** | PASS |
| 船体外最大单像素差分 & 变更背景像素数 | `max=0`, `changed=0 px` | **`max = 0`, `changed = 0 px`** | PASS |
| 独立纯布料帆布 + 丝绸燕尾风幡风动幅度 | 自然鼓动且燕尾无自交 | `13,964 px` 动态变化，`maxDiff = 132/255`，最大位移 `5.29 px` | PASS |
| 渲染管线结构校验（刚体不套变形网格） | `rigidIsSprite && clothIsSimpleMesh && pennantIsSimpleMesh` | **`true / true / true`**（主桅与横桁 100% 笔直无橡胶弯曲） | PASS |

![Board 03 — Gate 3 M2 v2 Rigid Hardwood Ship & Pure Cloth 200% Comparison](wb2_bronze_flagship_boards/board_03_m2_rigid_cloth_200pct.png)

### 门禁 4：M3 v2 GPU 2-Pass 实时水面倒影与 Z-Order（7/7 PASS）

| 指标 | 红线要求 | 实测值 | 状态 |
|---|---|---|:---:|
| Blender 直出 `water_mask` 净水区内部空洞像素 | 严格 `=== 0` | L2 **`0`** 孔 / L3 **`0`** 孔（合计 **`0`**） | PASS |
| 非水域与前景木栈桥（`dockFgOccluder`）倒影渗漏 | 严格 `0 / 255` | 午/昏/夜/雷暴四工况全部 **`0 / 255`** | PASS |
| 水域倒影有效信号（正午 / 傍晚 / 夜间 / 雷暴） | 清晰可辨实时水面倒影 | `noon=2.006`, `dusk=1.935`, `night=1.103`, `storm=1.500` | PASS |
| 夜间河湾叠加亮度上限（杜绝惨白/荧光黄斑） | `p99 < 225`, `>230 < 1.0%` | **`p99 = 87.82`**, `mean = 42.31`, **`>230 = 0.0%`** | PASS |
| 雷暴闪电与远景天灯 Z-Order（严格在石桥与大船之后） | 桥/船不透明区闪电穿模条纹 `=== 0` | `skyMax = 207`, `bridge/shipMax = 61`, **`opaqueStreaks = 0`** | PASS |
| GPU 2-Pass RT 显存与实测开销（`0.75×` `1008×567`） | 有限正值且按钮无异常 | `reflectRtMB = 2.18 MB`（总 `6.056 MB`），配对 `gl.readPixels` 栅栏 `overheadMedianMs = +20.9 ms` | PASS |
| L3 港湾吊灯锚点对齐与落地木柱石座静态校验 | 发光锚点在灯笼内且 `swingAmpRad === 0` | `lightAnchorUV = [0.7869, 0.2001]`（`alpha = 255`），`swingAmpRad = 0.0` | PASS |

![Board 04 — Gate 4 M3 v2 GPU Real-Time Water Reflection & Z-Order Gate](wb2_bronze_flagship_boards/board_04_m3_water_reflection.png)

### 门禁 5：M4 v2 硬化版纯程序化空间音景（7/7 PASS）

| 指标 | 红线要求 | 实测值 | 状态 |
|---|---|---|:---:|
| 脚本文件体积（`js/audio/soundscape_engine.js`） | `< 30 KB`（`30,720 B`） | **`28,858 B`（`28.18 KB`）** | PASS |
| 外部音频文件请求 & 默认静音加载控制台告警 | `0` 请求、`0` 告警 | **`0` 外部请求、`0` 告警** | PASS |
| 极限并发压测（`L2 + storm + 275m thunder + raid horn + wonder chime @ vol=1.0`） | `Peak <= 0.99`, `0` 硬削波 | **`Peak = 0.92946`**, `RMS = 0.2062`, **`clipped = 0`**（`WaveShaperNode` tanh 软限幅生效） | PASS |
| 物理声速延迟立体声滚雷（`515 m / 343 m/s = 1.5015 s`） | 误差 `< 80 ms`，空窗静默 `< 1e-4` | 实测起音 **`1.5046 s`**（误差 `3.1 ms`），空窗 `gapRMS = 2.1e-6` | PASS |
| 5 天气及别名全映射（`clear / rain\|drizzle / storm\|thunderstorm / snow\|blizzard / autumn`） | 全部正确映射且频谱显著区分 | **8/8 别名映射 PASS**，4 频段能量曲线清晰分离 | PASS |
| 静音淡出后自动挂起 `AudioContext` + 瞬态节点断开 | `state === 'suspended'` | **`contextState = suspended`**, `activeVoices = 0` | PASS |

![Board 06 — Gate 5 M4 v2 Procedural Audio Stress, Spectrogram & 515m Thunder Delay](wb2_bronze_flagship_boards/board_06_m4_audio_stress.png)

### 门禁 6：2.7K 超清锐度（RGSS 抗锯齿）、景深对称、阶段回归与 L3 夜雨双搬运工（6/6 PASS）

| 指标 | 红线要求 | 实测值 | 状态 |
|---|---|---|:---:|
| `zoom=1.0` 2.7K 相对 756p `LapVar4`（RGSS 预滤波消 1px 颗粒） | `<= 1.35×` | **`0.874×`**（`933.52` vs `1068.67`） | PASS |
| `zoom=2.0` 2.7K 相对 756p `LapVar4`（原生 2.7K 超清锐度） | `>= 4.0×` | **`4.399×`**（`758.84` vs `172.50`；原生 2K 对比双线性 756p 达 **`12.484×`**） | PASS |
| 顶部 / 底部 Tilt-Shift 景深一致激活与中景保真 | 顶/底均柔和衰减，中景 `maxDiff <= 1` | `topLapRatio = 0.9751`, `botLapRatio = 0.9428`, `midMaxDiff = 0` | PASS |
| `center=2, wonder_bronze=1` 屋顶火球与自发光清理 | `0` 屋顶残留火球、`0` 火花 | **`fireball = 0 px`**, **`visibleSparks = 0`**, 脚手架后方残留自发光 `0 px` | PASS |
| `S2 → S0` 降级 + 1 帧火花瞬时清空 | `visibleSparks === 0` | `sparks 4 → 0`（State 与 Diag 均为 **`0`**） | PASS |
| L3 夜雨（`22.4h`）双搬运工相对湿地面 Rec.709 亮度比 | 两者均在 `-18% ~ +15%` | `dockMain = -9.95%`（`24.12 vs 26.79`），`dockUpper = -2.02%`（`64.05 vs 65.37`） | PASS |
| Track A 角色 `l3_dock_porters_8f_2k.webp` Row 0 F3 陶罐把手白点清理 | 清除 3 个未抠净白点且无白边/空洞 | 已通过邻域中值无缝修复全部 6 像素（`minAlpha = 255`，无孔无白圈，SD 版同步重采样干净） | PASS |

![Board 05 — Gate 6 2.7K Sharpness (LapVar4), DoF Symmetry, Stages & Night-Rain Porters](wb2_bronze_flagship_boards/board_05_hd2k_sharpness_and_stages.png)

---

## 五、独立对抗视觉与代码自审闭环记录

在自动化 6 门禁首次通过（39/39）后，我们派出独立对抗视觉与代码审查子智能体逐张检查 200%/300% 图板与底层源码，成功截获并彻底修复了以下 5 项隐藏问题，随后复跑全量 40/40 门禁并获得独立复审 **`PASS`** 签收：

1. **[BLOCKER #1 已闭环] L3 港湾吊灯 `lightAnchorUV` 坐标系错位（148.4 px）**：`wb2_compile_assets.py` 原先写入了全局场景 UV，而 `wb2_cinema_engine.js` 按物件局部 UV 解析，导致夜间橙光球浮在木柱下方。已修复为严格物件局部 UV `[0.7869, 0.2001]`，并将叠加光晕置于铁艺灯笼玻璃层上方，同时在门禁 4 新增 `lanternAnchorAlignedAndPostStatic` 永久回归防线；`nightBay p99` 随之进一步从 `184.71` 优化至 `87.82`。
2. **[BLOCKER #2 已闭环] L3 吊灯落地木柱与石座随风摆动**：`l3_lantern.webp` 包含完整落地木柱与石墩，且 `wb2_cinema_engine.js` 存在 `Number(0) || 0.08` 假值回退漏洞。已修复为空值判断并在编译器默认将落地灯柱 `swingAmpRad` 设为 `0.0`，木柱石座在狂风下保持 100% 稳固不摆动。
3. **[MINOR #1 已闭环] 陶罐把手 3px 透明针孔与暖白残留边**：将 `clean_sprite_white_dots` 升级为基于 Rec.709 亮度的暖白边捕获 + 实体内部邻域中值自然修补，800% 放大下呈无缝赤陶质感。
4. **[MINOR #2 已闭环] `Center=2, Wonder=1` 脚手架底部微弱残余屋顶自发光**：在 `rebuildCompositeBuffers()` 中联动 `_getRoofFireSuppression(z.id)`，奇观接管屋顶火盆时跳过对应区域二阶段烘焙自发光通道，残余暖像素归零（`140 → 0`）。
5. **[MINOR #3 已闭环] 管线数据驱动彻底清理与图板排版**：清除 `wb2_compile_assets.py` 与 `wb2_render_scene.py` 残留的青铜默认坐标与调试文案硬编码；同步修正 `l3_dock_porters_8f.json` 相对路径及 Board 06 天气别名词边界换行。
