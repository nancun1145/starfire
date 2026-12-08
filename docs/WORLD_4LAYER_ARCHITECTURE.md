# 《星火》四层统一阳光写实 2.5D 像素世界架构设计（v5 · PixiJS WebGL + 自建轻量管线）

## 1. 视觉美学基准（严格统一）
- **核心美术标尺**：**《帝国时代 II：决定版》的阳光写实 2.5D 等轴画风 + 适度微像素化（注意：只加一点点像素颗粒感，绝不做粗笨 Q 版方块或过粗卡通黑边）**。
- **原生分辨率与大世界尺度**：
  - 视窗逻辑渲染分辨率：**`640 × 360`**（16:9，最近邻像素锁锐 `PIXI.SCALE_MODES.NEAREST`）。
  - 第 1 层（大陆）与第 2 层（主城）世界画布：**`1280 × 720`** 逻辑像素（支持鼠标平滑拖拽平移、惯性阻尼、滚轮与按钮无级缩放 `0.50× ~ 1.85×`）。
- **水陆硬科幻双轨纯净原则**：全部 5 种水栖种族（章鱼/乌贼/蟹/鲸豚/巨藻）拥有 100% 独立深海海盆大陆、浅礁裂谷主城、深海洋流航道与深海建筑室内剖面，严禁任何干陆/明火/木材词汇与贴图泄漏。

---

## 2. 五层世界层级（当前实装 4 层 + 预留第 0 层天文行星地球）

| 层级 | `layerId` | 名称 | 参考风格 | 核心规则与交互 |
| :--- | :--- | :--- | :--- | :--- |
| **第 0 层** *(预留)* | `planet` | 天文行星地球图 *(铁器后解锁)* | 真实轨道天文星球（非纸质地图） | GLSL 球面光线投射着色器（蓝边大气、云层视差、昼夜晨昏线、城市灯火）；铁器时代内锁定提示「铁器时代后解锁天文全球视野」 |
| **第 1 层** | `continent` | 大陆 / 海盆疆域图 | 像素化改编的《十字军之王 3》真实山海大陆 | `1280×720` 可拖拽缩放；大陆仅含 **4 个国家（我方 + 3 邻邦/行省）** + **1 个独立可进入的海洋场景 (`ocean`)**，其余边缘山海不响应点击。<br>未解锁科技前，邻国与远海被 **GPU 4×4 Bayer 云海迷雾** 覆盖；统一前四国各有自然弯曲疆界与国旗，**统一后四国界线消融并合并为一整个大帝国**。<br>点我方主城 → 穿云推镜下钻第 2 层；点邻国 → 跳转政商外交面板并高亮该邦；点海洋 → 下钻第 3 层 `ocean` 场景。 |
| **第 2 层** | `capital` | 主城宏大拓荒全景 | 《帝国时代 II》写实像素，95% 原始荒野真拓荒 | `1280×720` 可拖拽缩放活态河谷（陆）/ 浅礁盆地（海）。<br>**开局真荒芜**：满屏 300+ 棵多品种原始林木/巨藻珊瑚、溪流、岩壁与野生动物，正中央仅 **1 处营火 + 1 名初始族人**。<br>**真实拓荒外扩**：随建造与科技实时砍树清荒（可见树桩与新垦泥地）、自动延展土路 → 石板大道、连片铺开麦田/藻田与引水渠、青铜/铁器逐环筑起石砌城墙/箭塔/城门/水渠、27 种建筑按实际数量与时代原地升级、3 座奇观在北台永久同屏矗立；点击 6 大城区热点直接推镜下钻第 3 层。 |
| **第 3 层** | `district` | 功能城区近景 | 《帝国时代 II》近景微生态 + 海洋独立场景 | 包含原有 6 大城区（`center` / `farm` / `industry` / `quarry` / `river` / `academy`）+ **新增 `ocean`（远洋商路与舰队 / 深海洋流贸易枢纽）**。<br>100% 保留已打磨的 4 阶段 Bresenham 旋转工具工作动画与粒子反馈，并在核心地标建筑上增加「进入室内 ↘」可点击入口下钻第 4 层。 |
| **第 4 层** | `interior` | 核心建筑内部工坊特写 | 仿《帝国时代 II》写实等轴室内剖面 | **4 座核心室内 × 陆海双套 = 8 套精细等轴剖面室内**，装潢与器械随石器 → 青铜 → 铁器升级：<br>① `forge`（冶炼高炉车间 / 深海热液熔铸室）<br>② `academy`（书库与帝国学院大厅 / 深海博物院）<br>③ `harbor`（商栈港务大厅 / 洋流贸易总署）<br>④ `hall`（议事火塘与奇观大殿 / 潮汐圣殿议厅）<br>每个室内含 2～3 项轻度互动与动态工作表现。 |

---

## 3. 自建资产管线与 4 条 GPU 轻量渲染管线

### 3.1 离线资产管线（`tools/`）
1. **`tools/pack_atlases.py`**：将 `assets/sprites/` 全部 176 张零散精灵打包为无损 WebP 精灵图集（`assets/atlases/sprites_0.webp` 等 + `assets/atlases/atlas_manifest.json`），WebGL 批处理 1–2 Draw Call 完成全城绘制。
2. **`tools/build_continent_maps.py`**：基于多倍频地形高程、水系冲蚀与微像素量化后处理生成 `1280×720` 像素化 CK3 大陆山海图（`world_continent_land.webp`、`world_continent_ocean.webp`）及 `640×360` 海洋场景底图（`world_ocean_scene_land.webp`、`world_ocean_scene_ocean.webp`）。
3. **`tools/build_interior_and_foliage_assets.py`**：生成 8 套 `640×360` AoE2 写实像素等轴室内剖面底图（`interior_{forge,academy,harbor,hall}_{land,ocean}.webp`）以及主城拓荒专用图集 `assets/atlases/world_props.webp` + `world_props.json`（多形态写实橡树/松树/柏树/树桩、深海巨藻/珊瑚、石砌城墙段、角塔、城门、高架水渠拱桥、石板路砖与麦田微贴图）。

### 3.2 GPU 实时自定义管线（`js/world/shaders.js` + `js/world/world_core.js`）
1. **地形离屏烘焙管线 (`TerrainBaker`)**：第 2 层 `1280×720` 地形/路网/农田/城墙地基仅在建筑或时代变更时烘焙到 `PIXI.RenderTexture`，平时每帧 0 计算开销直出。
2. **GPU 4×4 Bayer 云海战争迷雾管线 (`BayerCloudFogFilter`)**：传入 `128×72` 动态探索遮罩纹理，GPU 实时渲染缓缓飘动的像素云海与 4×4 Bayer 羽化边缘。
3. **像素量化水体与深海焦散管线 (`PixelWaterFilter`)**：GPU 实时驱动海岸拍浪白沫、阶梯像素波纹与水下焦散光斑。
4. **原生像素锁锐 + 四季调色与暖光合成管线 (`SeasonLightFilter`)**：统一连续四季平滑色温、冬日暖窗/炉火/灯塔旋转光束叠加与像素网格锁锐。
5. **预留行星球面管线 (`PlanetSphereFilter`)**：第 0 层天文地球 70 行 GLSL 球体着色器（蓝边大气、云层视差、晨昏线）。

---

## 4. 冻结模块接口契约（并行开发零冲突）

### 4.1 统一对外门面（`window.STARFIRE_CIV_SCENE` 100% 向后兼容 + 扩展）
`js/world/world_manager.js` 挂载在 `window.STARFIRE_CIV_SCENE`（并同时暴露 `window.STARFIRE_WORLD`）：
- **兼容原有 15 项接口**：`init`, `render`, `resize`, `enterZone`, `exitToOverview`, `getActiveZone`, `getZoneList`, `spawnInteractiveHint`, `spawnInteractive`, `triggerZoneReveal`, `triggerEraTransition`, `resetProgressionTracker`, `getProgressionState`, `getDebugInfo`, `CIV_LAYOUTS`（其中 `exitToOverview()` 切到当前默认第 2 层 `capital`，`enterZone(zoneId)` 切到第 3 层对应 `district`）。
- **新增 4 层导航与摄像机接口**：
  - `setLayer(layerId, subId)`：`layerId ∈ 'planet' | 'continent' | 'capital' | 'district' | 'interior'`
  - `getLayerState()` → `{ layer, subId, zoom, panX, panY, breadcrumb, canZoomIn, canZoomOut }`
  - `zoomBy(delta)` / `resetCamera()`
  - `goUpLayer()`（4 → 3 → 2 → 1）

### 4.2 各层子模块标准生命周期（`layer1_continent.js`, `layer2_capital.js`, `layer3_district.js`, `layer4_interior.js`, `layer0_planet.js`）
每个子层模块向 `window.STARFIRE_WORLD_LAYERS[layerId]` 注册同一接口：
```js
{
  id: 'continent' | 'capital' | 'district' | 'interior' | 'planet',
  worldW: 1280 | 640,
  worldH: 720 | 360,
  pannable: true | false,
  mount(core, container, subId, state, profile) {},
  unmount(core) {},
  update(core, dt, t, state, profile, meta) {},
  onPointerMove(core, wx, wy, sx, sy, state, profile) {}, // returns hoverInfo | null
  onPointerClick(core, wx, wy, sx, sy, state, profile) {}, // returns handled bool / navigation / callback
  onEraTransition(core, newEra) {},
  getDebugInfo() {}
}
```

### 4.3 引擎互动回调扩展（`civ_engine.js` `handleZoneAction` 新增 actionId）
- 大陆与海洋互动：`scout_frontier`, `open_neighbor_diplo` (`{ neighborId }`), `sail_trade_fleet`, `harvest_sea_bounty`
- 主城拓荒互动：`fell_wild_tree`, `stoke_capital_hearth`, `inspect_city_wall`
- 室内工坊互动（各自独立 10–18s 冷却，严守首轮平衡）：
  - `interior_forge_stoke`（鼓风提温：冶炼短时提速 + 少量矿渣精炼）
  - `interior_academy_study`（翻阅典籍/校准星盘：小额知识灵感）
  - `interior_harbor_audit`（核验货账/调拨货箱：小额金币/贸易额或建材）
  - `interior_hall_council`（召开议事/鼓舞大殿：小幅士气与建造效率鼓舞）
