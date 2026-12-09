# 《星火》开发交接文档 · 阶段三（零剧透收口）与引擎 2.0（程序化星球瓦片地形）路线图

> **更新日期**：2026-12-08  
> **当前代码版本**：`v5.8`（缓存版本 `?v=58`，分支 `main`，已推送至 GitHub）  
> **当前阶段状态**：**阶段一（高清解封 + 动态电影光影）**、**阶段二（跨层全画风大一统 + AoE2:DE 五轨底层重塑 + 视窗画框 HUD）**与**阶段三（未解锁科技与未建建筑零剧透隐藏 · 所见即所建，全层水栖 `0.0000%` 暖色）**已全部完成并通过全量 Playwright 实机验收；作为地球篇封板基线推送后，下一步进入 **引擎 2.0（路线 2：程序化星球瓦片高程引擎 · M1 独立原型）**。

---

## 1. 不可触碰的工程红线（新对话必须严守）

1. **核心玩法与存档 100% 兼容**：严禁破坏现有数值平衡、`starfire_civ_v1` 存档结构与 `window.STARFIRE_CIV_SCENE` 外部接口契约。
2. **水栖 5 族 100% 纯净硬科幻原则**：`octigoran`（章鱼）、`teuthid`（乌贼）、`carcinid`（蟹）、`cetacean`（鲸豚）、`laminarian`（巨藻）全套水下场景、图集、滤镜、粒子、DOM 标签与事件浮字严禁出现干陆、明火、木材、草绿、暖橙黄泄漏，**实机像素核验必须保持 `warm_pct = 0.0000%`、`magenta_px = 0`**。
3. **不破坏第 0 阶段史前演化（`index.html`）**：保持 `index.html` 与 `js/game.js` 零改动；`#pixelStageCanvas.pixel-art-img` 必须保持 `image-rendering: crisp-edges` 像素锐利呈现。
4. **严格分阶段确认**：每完成一个阶段或大里程碑 → 必须用 Playwright 跑实机截图并用 `view_file` 亲自肉眼核图 → 向用户汇报并等待明确确认后再进入下一阶段。
5. **文案风格**：全部界面与提示坚持简洁自然日常中文，无 AI 腔调或晦涩黑话。

---

## 2. 当前已完成基线（v5.7 · 阶段一 + 阶段二 + AoE2:DE 五轨重塑）

### 2.1 渲染管线与美术统一标尺
- **正式废除**旧版 `640×360` 降采样 + `96~144` 色量化 + `NEAREST` 锯齿放大 + 卡通粗黑描边策略。
- **当前唯一标尺**：真高清抗锯齿 WebGL2（`antialias: true`，`PIXI.SCALE_MODES.LINEAR`，按容器物理尺寸与 `devicePixelRatio` 最高 2× 渲染，逻辑世界坐标系 `640×360` 与 L1/L2 `1280×720` 保持不变）+ 无黑边写实微缩沙盘 2.5D（对标《帝国时代 II：决定版》×《纪元》×《文明》）。
- **已落地 5 条 AoE2:DE 底层视觉轨道**：
  1. **轨道 AOE-1（100% NW→SE 统一光照 `@2x` 图集）**：[`tools/build_aoe2_land_atlas.py`](file:///home/antigravity/starfire/tools/build_aoe2_land_atlas.py)（42 帧，`2048×1024`，879 KB）与 [`tools/build_aoe2_ocean_atlas.py`](file:///home/antigravity/starfire/tools/build_aoe2_ocean_atlas.py)（36 帧，`1024×1024`，829 KB，`0.00%` 暖色）已将全部非方向性建筑与植被统一为左上受光（NW→SE），去除底边透明羽化，补齐 5.5% 墙脚 AO、0px 零间隙接触暗线（`0.64–0.66`）与背光侧自然投出的地表 SE 投影。
  2. **轨道 AOE-2（`2560×1440` 2× 物理纹素密度 L2 地表 + `TerrainBaker` 2× 直通）**：[`tools/build_capital_terrains.py`](file:///home/antigravity/starfire/tools/build_capital_terrains.py) 从高清母版直出 `2560×1440` 全真彩 L2 底图（`2.00 texels/world-unit`，与 `@2x` 建筑 1:1 匹配；wild↔paved 结构锁死相关度 `0.9974–0.9982`，`shift=(0,0)`）；[`js/world/world_core.js`](file:///home/antigravity/starfire/js/world/world_core.js) 的 `TerrainBaker` 默认升级为 `resolution: 2` + WebGL2 硬件三线性 Mipmap；[`tools/build_district_maps_land.py`](file:///home/antigravity/starfire/tools/build_district_maps_land.py) 与 [`tools/build_district_maps_ocean.py`](file:///home/antigravity/starfire/tools/build_district_maps_ocean.py) 同步接入 `apply_aoe2_micro_surface_detail()`。
  3. **轨道 AOE-3 & AOE-4（重绘 6 张严格 2:1 正交等轴 L3 底图）**：重制陆地与水栖的 `district_{center,academy,quarry}_{land,ocean}.webp`（母版存 `assets/hd_masters/`，导出 `1280×720` 至 `assets/maps/`，水栖 `0.0000%` 暖色），彻底消除正面一点透视与巨型阶梯冲突，并在 [`js/world/layer3_district.js`](file:///home/antigravity/starfire/js/world/layer3_district.js) 中完成全部 14 个城区坐标、入口门牌、路径与热点逐格对位。
  4. **轨道 AOE-5（L2 接地融合、零镜像反向阴影与微错位清零）**：[`js/world/layer2_capital.js`](file:///home/antigravity/starfire/js/world/layer2_capital.js) 全量删除静态建筑下方的模糊圆形 AO 椭圆；野生草地/海床建筑改用严格 2:1 等轴菱形接地裙边（`decalIsoDirtTex` / `decalIsoScreeTex` / `decalIsoReefTex`）；所有静态建筑/矿洞/植被全面禁止 `flipX = -1`；升级 `composeWildPavedTerrainCanvas()` 保持 `2560×1440` 2× 直通烘焙；微缩化全部走动族人/章鱼（`11.5–12.2px`）并全员补齐贴地柔影；新增 `256×256` 世界空间微颗粒层；修复全部 6 处 L2 微错位（拆悬崖角塔、内收卫城三奇观、删挤缝西北水渠、错开磨坊/粮仓与矿洞、疏散水栖阶梯脚穹顶堆积）。
  5. **跨层级画风大一统与 UI 画框精修**：
     - **L1 大陆/海盆**：[`tools/build_continent_hd.py`](file:///home/antigravity/starfire/tools/build_continent_hd.py) 重绘 CK3 高清立体山海浮雕底图（`world_continent_{land,ocean}.webp`），严格对齐 `world_continent_regions.json`。
     - **L3 海洋场景**：[`tools/build_ocean_scenes_hd.py`](file:///home/antigravity/starfire/tools/build_ocean_scenes_hd.py) 重绘海岸石港与深海海沟洋流港（`world_ocean_scene_{land,ocean}.webp`）。
     - **L4 全 8 套室内剖面**：[`tools/build_interiors_land_hd.py`](file:///home/antigravity/starfire/tools/build_interiors_land_hd.py) 与 [`tools/build_interiors_ocean_hd.py`](file:///home/antigravity/starfire/tools/build_interiors_ocean_hd.py) 重绘无黑边高清写实等轴剖面（`interior_{forge,academy,harbor,hall}_{land,ocean}.webp`）。
     - **活态微缩生灵图集**：[`tools/build_hd_actors_atlas.py`](file:///home/antigravity/starfire/tools/build_hd_actors_atlas.py) 导出 24 帧 `@2x` 无黑边高清族人/章鱼/牲畜/船只/马车图集（`assets/atlases/hd_actors_atlas.{webp,json}`）。
     - **电影氛围 Shader 与视窗画框 HUD**：[`js/world/shaders.js`](file:///home/antigravity/starfire/js/world/shaders.js) 升级柔和体积云海迷雾、高清动态水波/深海焦散、流光时代转场与电影四季调色；[`css/style.css`](file:///home/antigravity/starfire/css/style.css) 与 [`civ.html`](file:///home/antigravity/starfire/civ.html) 落地古铜/深海钛金微缩沙盘画框与磨砂玻璃浮层 HUD；[`js/civ_engine.js`](file:///home/antigravity/starfire/js/civ_engine.js) 与 [`js/world/world_manager.js`](file:///home/antigravity/starfire/js/world/world_manager.js) 拦截水栖模式随机事件/提示暖金色泄漏。

### 2.2 已验证的实机 QA 基线（v5.7）
- 控制台错误 / 页面异常 / HTTP 4xx-5xx：**`0`**
- 全量 20 场景品红紫边像素：`magenta_px = 0`
- 全部 10 个水栖实机场景（含主动触发随机事件浮字）：`warm_pct = 0.0000%`
- 第 0 阶段 `index.html` 回归：`git diff index.html` 为空，`#pixelStageCanvas.pixel-art-img` 保持 `image-rendering: crisp-edges`

---

## 3. 踩坑防复发清单（绝对不要再走回头路）

1. **禁止引入运行时倒置 `scale.y < 0` 投影（`castShadowLayer`）**：在 2:1 等轴建筑底座下会产生刺眼的 V 形空隙与倒影鬼影，是“悬浮感”元凶之一，已在 L2/L3 永久移除。
2. **禁止对建筑底边做 Alpha 透明羽化（如 `alpha[yb] *= 0.62`）或铺亮色浅灰圆垫**：会溶解实体砖石底部、制造悬空光圈。建筑最底像素必须 100% 不透明，用深色 0px 接触暗线 + 暗色调 2:1 菱形泥圈接地。
3. **禁止在静态建筑/矿洞/树林上使用 `flipX = -1`（负 `scale.x`）或模糊圆形 `contactAo` 椭圆**：水平镜像会直接翻转烘焙好的 SE 投影方向；圆形椭圆会溢出平直的 2:1 墙角穿帮。
4. **水栖模式所有动态特效、警报环、DOM 徽章与随机事件浮字必须走 `isOcean` 分支**：严禁残留 `#fde047`、`#fde68a`、`#fef3c7`、`0xf59e0b`、`0xf43f5e`、`badgeTone: 'rose' / 'amber'` 等暖色硬编码。
5. **Playwright 截图注意**：`page.goto(..., wait_until="networkidle")` 后必须显式 `wait_for_function("() => !!(window.STARFIRE_CIV_DEBUG && window.STARFIRE_CIV_SCENE)")`，并在截图前停掉 `core.app.ticker` 以避免动画抖动；另注意本环境未预装 `scipy`，图像处理统一用纯 `NumPy + Pillow`。

---

## 4. 下一步直接执行任务：【阶段三】未解锁科技与未建建筑零剧透隐藏（所见即所建）

### 4.1 阶段三总目标
彻底消除所有「提前剧透」占位元素：**未解锁科技的区域/层级、未建造的建筑/基础设施/室内，在地图画面、悬浮热点、标签与视窗 HUD 上彻底隐藏**，不显示任何 `🔒 未解锁` / `🔒 需xxx解锁` / `（未建成）` 占位牌，真正做到**所见即所建**，随着玩家解锁科技与建造建筑逐步自然显露。

### 4.2 已精确定位的改动清单（按文件）

1. **顶栏与层级切换 HUD（[`civ.html`](file:///home/antigravity/starfire/civ.html)、[`js/civ_engine.js`](file:///home/antigravity/starfire/js/civ_engine.js)、[`js/world/world_manager.js`](file:///home/antigravity/starfire/js/world/world_manager.js)）**
   - `js/civ_engine.js:4490`：铁器后才开放的 `🔒 全球` 按钮，在未解锁时**直接隐藏**（`classList.toggle('hidden', !unlocked)`），不再展示 `🔒 全球` 灰锁按钮。
   - `js/world/world_manager.js:325, 399`：移除/屏蔽面向普通玩家的 `🔒 铁器时代后解锁天文全球视野` 锁屏提示；检查层级条按钮（`大陆` / `主城` / `城区` / `室内`），当玩家尚无已建可用室内或未解锁目标层级时隐藏对应锁定入口（仅保留已开放层级）。
   - 检查 `civ_engine.js:2393`（`showToast('🔒 ...')`）及任何区域跳转按钮，确保未解锁区域不在 UI 快捷条上露出锁牌。

2. **第 1 层 · 大陆 / 海盆图（[`js/world/layer1_continent.js`](file:///home/antigravity/starfire/js/world/layer1_continent.js)）**
   - 核查战争迷雾（GPU 云海迷雾）覆盖下的邻邦、远海航道与海洋场景入口：未探明/未解锁科技前，云海下方**不得露出邻国名牌、`🔒` 锁标、可点击热点或悬浮详卡剧透**；只有云海驱散/科技解锁后才平滑显现。

3. **第 2 层 · 主城全景（[`js/world/layer2_capital.js`](file:///home/antigravity/starfire/js/world/layer2_capital.js)）**
   - **彻底隐藏未解锁城区标签、徽章与点击/悬浮剧透**：重点清理 `L396`、`L3165`、`L3208`、`L3266`、`L3339`、`L4791`、`L4885`——当 `!unlocked` 时，直接跳过标签生成、跳过高亮热点与鼠标手势（不显示 `🔒`、不弹「需研究 XXX 解锁」卡片或飘字）。
   - **严查石器第 1 天开局（`era=1, buildings={}`）的“所见即所建”**：
     - 确认开局 95% 原始荒野底图（`capital_{land,ocean}_wild.webp`）下，所有**未建造的建筑、农田、风车/磨坊、矿洞、城墙、箭塔、城门、水渠、码头、市场、卫城奇观** 100% 隐藏；
     - 特别检查底图 `wild` 上如果仍有预绘的桥/阶梯/码头/广场痕迹是否与 `paved` 遮罩逻辑冲突，确保开局只见到原始营火/热泉核心 + 1 名族人 + 原始林海/巨藻与自然溪谷，随着真实建造逐环砍树、铺路、起屋、建桥/筑城。

4. **第 3 层 · 功能城区近景（[`js/world/layer3_district.js`](file:///home/antigravity/starfire/js/world/layer3_district.js)）**
   - **隐藏未解锁室内门牌**：重点清理 `L349, L354, L367, L372, L3700, L3919-3924`（`door_forge`、`door_harbor`、`door_library_academy`、`door_academy`、`door_ocean_harbor`）——当 `!p.unlocked` 时直接不推入 `doorways` / 不渲染门牌与地上光环，彻底消灭 `🔒 需工坊/熔炉解锁`、`🔒 需码头/市集解锁` 占位牌。
   - **严查 7 大城区内未建建筑的“所见即所建”**（重点排查 `computeBlueprint()`）：
     - 许多城区目前在 `era >= 2` 或默认情况下会无条件生成建筑（例如 `center_market`、`center_craft`、`center_tax_hall`、`quarry_fortress`、`quarry_mine_west/center/east`、`quarry_workshop`、`ind_smelter_main`、`river_harbor`、`farm` 磨坊/粮仓、`academy` 观星台/刊印馆等）。
     - 需要逐一核对每座建筑与 `state.buildings` 的真实数量映射：未建造对应建筑时**不渲染该建筑精灵也不渲染对应建筑交互热点**（仅保留开局/该区解锁时就应存在的自然采集热点，如火塘、原始矿崖采掘、野生林木/河岸渔猎、开垦田地等，确保玩家进入刚解锁的城区依然有自然交互可玩，但绝不凭空提前出现未建房子！）。

5. **第 4 层 · 建筑室内特写（[`js/world/layer4_interior.js`](file:///home/antigravity/starfire/js/world/layer4_interior.js)）**
   - 重点清理 `L142-537`、`L2011`、`L2107`、`L2120`、`L2132-2134`、`L2865-2869`：
     - 底部室内切换条**只显示 `r.built === true` 的已建室内**，彻底移除未建房间的 `🔒` 徽章、`（未建成）` 灰牌与点击锁定提示；若当前只建成 1 座室内（如议事大殿），底栏仅优雅显示该室（或仅显示返回按钮），零剧透。

### 4.3 阶段三验收标准（完成后用 Playwright 截图向用户确认）
- 递增缓存版本号至 **`?v=58`**（[`js/world/world_core.js`](file:///home/antigravity/starfire/js/world/world_core.js) 与 [`civ.html`](file:///home/antigravity/starfire/civ.html)）。
- Playwright 自动化核验以下 4 组实机截图（并 `view_file` 全检）：
  1. **石器第 1 天全新开局（陆地 + 水栖）**：L1（迷雾覆盖无锁牌）、L2（纯荒野+营火+1 族人，零 `🔒` 城区标签、零未建建筑）、L3 `center`（仅初始火塘与原生交互，零未建市集/税署/锁定门牌）、L4 `hall`（底栏零 `🔒`/未建成室内）、HUD（零 `🔒 全球` 按钮）。
  2. **石器中期 / 青铜初期渐进显露对比**：建起工坊/农田/市场/书库后，对应区域、建筑、门牌与室内自然出现。
  3. **铁器繁盛全开局（陆地 + 水栖）**：确认所有内容全解锁后 100% 正常呈现，无误隐藏，且水栖全场景 `warm_pct = 0.0000%`。
  4. **第 0 阶段 `index.html` 零回归** + 全流程 `0` JS/HTTP 错误、`0` 紫边。
- 验收通过并获用户确认后，同步更新 `PROJECT_HANDOFF.md` 与 `docs/WORLD_4LAYER_ARCHITECTURE.md`，**提交并推送至 `main` 作为地球篇完整封板基线**。

---

## 5. 后续核心架构升级规划：【引擎 2.0 · 路线 2】程序化星球瓦片高程引擎（阶段三完成后启动）

### 5.1 本次研究结论与战略决策（已与用户对齐）
- **AoE2:DE 视觉底层调研结论**：《帝国时代 II：决定版》并非实时 3D 引擎，其底层本质仍是 **2D 精灵 + GPU 混合着色器**，核心靠 5 大机制实现无缝融合：① 统一 3D 虚拟摄影棚离线烘焙成 2D 精灵；② `.SLD/.SMX` 多通道分离渲染（独立灰度 Shadow Pass 防止投影叠黑）；③ 无缝平铺瓦片 + Blendomatic 优先级融合 + 真实高度场网格与坡面光照（建筑自动刷出地基瓦片）；④ DX11 局部水面倒影与动态特效；⑤ 克制的对比度层级纪律。
- **引擎选型决策**：**绝不把 PixiJS 换成 Three.js / Unity 实时 3D**（避免低模塑料感与 3D 资产/加载体积爆炸），而是直接在现有 **PixiJS v7 WebGL2** 内部升级为 **路线 2（2:1 等轴瓦片 + 高程网格 + 程序化星球地形引擎）**。
- **战略动因**：用户后续规划包含 **「换星球（多星球扩展）+ 不同星球地形自动生成」**。整张预绘大底图方案每加一颗星球就要手工重绘 9 张大图并重对上百个坐标；升级为路线 2 后，**每颗新星球只需 1 份轻量 Biome 配置 + 6–8 张无缝地形材质（< 500 KB）+ 几枚生态植被精灵**，输入 `planetSeed` 即可自动生成 L1/L2/L3 同源地形且永远 0 错位、0 悬空！

### 5.2 保证“电影级山水构图不缩水”的 4 项设计准则
1. **宏构图蓝图 + 英雄地标组件（Hero Props）**：程序生成器先按构图模板雕出高台卫城、S 形河谷、瀑布断崖与建城盆地，再把石拱桥、瀑布水幕、宏伟长阶、异星地标作为独立高清 2.5D 组件嵌入高程网格。
2. **世界连续 UV 大材质采样 + 低频宏观色差图**：采样 `512×512 / 1024×1024` 宽幅无缝材质并叠加低频湿度/坡向/光照色差调制，彻底消除“重复瓷砖网格感”。
3. **连续高度场 `PIXI.Mesh` + Height-Blend Splatting + 坡面 NW→SE 实时光照**：陡坡自动切崖壁，缓坡按真实法线算阳光明暗，建筑落位自动平整 $N\times N$ 格网并刷出有机地基边界。
4. **继承并增强电影氛围层**：复展现有云影/丁达尔光束/四季调色，并利用精确高度与水深数据新增 **独立建筑阴影 Pass（零叠黑）+ 墙脚实时地表反光融合（Ground-Bounce Shader）+ 真实浅滩透明折射与船只/岸景水面倒影**。

### 5.3 引擎 2.0 分步执行里程碑（阶段三封板后再启动）
- **M1 · 核心瓦片高程引擎与独立原型验证**（不改动正式 `civ.html`）：
  - 编写 `js/world/iso_terrain_engine.js`（`PIXI.Mesh` 高度场 + 4–6 通道 Height-Blend Shader + 坡面 NW→SE 光照 + 真实水深折射/倒影 + 独立 Shadow Pass + 墙脚反光融合）。
  - 准备首套无缝材质库：**温带陆地 + 纯水栖深海 + 1 颗演示异星（如赤漠火星或冰海欧罗巴）**，复用现有 78 枚 `@2x` 建筑精灵。
  - 在独立原型页用同一引擎 + 随机种子生成 3 张完整山水主城并跑 Playwright 2.5× 微距验收，获用户确认后再推进 M2。
- **M2 · 程序化星球地图生成器 + L2/L3 全量接入**：
  - 编写确定性种子生成器 `js/world/planet_map_gen.js`（`planetSeed + biomeId` → 山脉/河谷/桥位/矿崖/农田/A* 自动石路/建筑平整落位与地基刷格）。
  - 无缝替换 L2/L3 底图与落位逻辑（100% 兼容 `STARFIRE_CIV_SCENE` 与 `starfire_civ_v1`），并支持 L1 同源高度场立体浮雕渲染。
- **M3 · 多星球生态扩展体系**：
  - 建立标准化 Biome 资产包规范，后续新增星球只需生成 6–8 张无缝材质 + 少量植被 + 1 份 JSON，零引擎代码改动、零手工对坐标。

---

## 6. 新对话直接可用的开场提示词

开新对话并导入仓库后，直接粘贴以下内容即可无缝续接：

```text
请先完整阅读仓库中的 docs/HANDOFF_PHASE3_AND_ENGINE_V2.md、PROJECT_HANDOFF.md 和 docs/WORLD_4LAYER_ARCHITECTURE.md。

当前《星火》已完成 v5.7（阶段一高清解封 + 阶段二跨层画风大一统 + AoE2:DE 五轨底层视觉重塑）并已验收封板。现在请你直接开始执行【阶段三：未解锁科技与未建建筑零剧透隐藏（所见即所建）】：
1. 严格遵守交接文档中的 5 条红线（不破坏玩法/数值/starfire_civ_v1 存档、水栖 5 族 0.0000% 暖色纯净、不触碰 index.html 史前时代、文案简洁自然）。
2. 按交接文档第 4.2 节的逐文件定位清单，彻底清理 L1/L2/L3/L4 与视窗 HUD 上所有 `🔒 未解锁` / `🔒 需xxx解锁` / `（未建成）` / `🔒 全球` 占位牌，并确保石器第 1 天开局及各功能城区中未建造的建筑与设施彻底隐藏、随真实建造逐步显露。
3. 完成后递增缓存版本号至 ?v=58，用 Playwright 截取「石器第 1 天零剧透开局（陆/海）」「渐进显露对比」「铁器全开（陆/海）」及「index.html 零回归」实机验收图发我确认；确认通过后再封板推进交接文档第 5 节的【引擎 2.0：程序化星球瓦片高程引擎（M1 原型）】。
```
