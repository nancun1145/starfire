# 《星火》四层统一高清写实 2.5D 微缩沙盘世界架构（v5.8 · PixiJS WebGL2 + AoE2:DE 管线 + 零剧透所见即所建）

> 地球篇阶段一～三已于 `v5.8` 验收封板；后续「引擎 2.0（瓦片高程 + 程序化星球地形）」详细规划见 **[`docs/HANDOFF_PHASE3_AND_ENGINE_V2.md`](HANDOFF_PHASE3_AND_ENGINE_V2.md)**。

## 1. 视觉美学基准（v5.8 严格统一）
- **核心美术标尺**：**高清精致写实微缩沙盘 2.5D（对标《帝国时代 II：决定版》×《纪元》×《文明》）+ 现代电影级动态光影 + 全图与 HUD 零剧透「所见即所建」**；正式废除旧版 `640×360` 降采样、96~144 色量化、`NEAREST` 锯齿放大与卡通粗黑描边（仅 `index.html` 第 0 阶段史前画布保留 `crisp-edges`）。
- **光照与投影统一铁律**：
  - 全部 78 枚 `@2x` 陆地/水栖建筑与植被精灵统一为 **100% NW→SE 左上受光**、0px 接触暗线 + 5.5% 墙脚 AO + 背光侧自然 SE 地表投影，静态物体全面禁用 `flipX = -1`。
  - L2 主城与 L3 城区统一严格 **2:1 正交等轴投影**，静态建筑移除模糊圆形 AO 椭圆，野生草地/海床改用 2:1 等轴菱形接地过渡裙边。
- **物理高清分辨率与大世界尺度**：
  - 逻辑坐标系保持 `640 × 360`（视窗）与 `1280 × 720`（L1/L2 大世界），实际画布按容器物理尺寸 × `devicePixelRatio`（最高 2×）真高清抗锯齿输出（`antialias: true`，`PIXI.SCALE_MODES.LINEAR`）。
  - L2 主城底图采用 **`2560 × 1440`（2× 物理纹素密度）** 配合 `TerrainBaker (resolution: 2)` 与 WebGL2 硬件三线性 Mipmap，实现与 `@2x` 建筑精灵 **1:1 纹素精度对齐**。
- **水陆硬科幻双轨纯净原则**：全部 5 种水栖种族（章鱼/乌贼/蟹/鲸豚/巨藻）拥有 100% 独立深海海盆大陆、浅礁裂谷主城、深海洋流航道、建筑剖面与青蓝特效/标签/事件浮标，L0–L4 全层实机严格维持 **`0.0000%` 暖色泄漏**。
- **零剧透「所见即所建」原则（v5.8 落地）**：未解锁层级（如铁器前 L0 全球）、未探明迷雾疆域、未解锁城区与未建造的建筑/门牌/室内在画布、悬浮卡片与 HUD 快捷条中 100% 隐藏，绝不露出 `🔒` 或 `（未建成）` 占位牌，随科技研究与真实建造逐步自然显现。

---

## 2. 五层世界层级（当前实装 4 层 + 预留第 0 层天文行星地球）

| 层级 | `layerId` | 名称 | 参考风格 | 核心规则与交互 |
| :--- | :--- | :--- | :--- | :--- |
| **第 0 层** *(铁器后解锁)* | `planet` | 天文行星地球图 *(未解锁时 HUD 隐藏)* | 真实轨道天文星球（非纸质地图） | GLSL 球面经纬度光线投射着色器（1024×512 无缝行星贴图、蓝边大气、云层视差、晨昏线、城市灯火/深海荧光，水栖星点纯冷蓝白） |
| **第 1 层** | `continent` | 大陆 / 海盆疆域图 | 《十字军之王 3》高清立体山海浮雕 | `1280×720` 高清手绘立体浮雕底图（`world_continent_{land,ocean}.webp`），严格对齐 `world_continent_regions.json` 中的 **4 国 + 1 海洋 (`ocean`)**；柔和体积云海迷雾下的未探明区零标签/零悬浮/零点击剧透，大一统后内部疆界消融。 |
| **第 2 层** | `capital` | 主城宏大拓荒全景 | 《帝国时代 II：决定版》2× 高清写实河谷/珊瑚裂谷 | `2560×1440` 2× 物理底图（`1280×720` 逻辑坐标，wild↔paved 1:1 锁齐 `>0.997`）；开局 95% 原始林海/巨藻林 + 单营火/热泉与 1 族人，未解锁城区零标签零手势，城墙/桥梁/码头/风车/河船/卫城严格随真实建造逐步显露；24 帧 `@2x` 活态微缩生灵（`11.5–12.2px`）全员贴地柔影。 |
| **第 3 层** | `district` | 功能城区近景（7 场景） | 《帝国时代 II：决定版》严格 2:1 正交等轴近景 | 原生 PixiJS WebGL2 渲染全部 7 大城区（`center` / `farm` / `industry` / `quarry` / `river` / `academy` + `ocean`），12 张 `1280×720` 城区底图 + 2 张重制海洋港；每座建筑精灵、热点、室内门牌、商船、牧畜与灯塔光束严格绑定 `state.buildings` 真实数量（未建仅保留原生采集/渔猎互动），人口按真实值缩放（开局 1 人）。 |
| **第 4 层** | `interior` | 核心建筑内部工坊特写 | 无黑边高清写实等轴建筑剖面 | **4 座核心室内 × 陆海双套 = 8 套无黑边写实等轴剖面**（`interior_{forge,academy,harbor,hall}_{land,ocean}.webp`），底栏仅显示已建房间（单室时只显 `← 走出室内`），奇观案台严格按奇观科技解锁显现；配体积窗光、热泉/炉火反射、动态星盘/货秤与 16 项平衡互动。 |

---

## 3. 自建资产管线与 GPU 实时渲染管线（v5.7）

### 3.1 离线高清资产管线（`tools/`）
1. **`tools/build_capital_terrains.py`**：从 `assets/hd_masters/capital_*`（1376×768）高质量导出 `2560×1440` 全真彩 2× 物理纹素 L2 底图，含周期微颗粒细节、wild↔paved 1:1 锁定与水栖 0.0000% 纯净门禁。
2. **`tools/build_aoe2_land_atlas.py` & `tools/build_aoe2_ocean_atlas.py`**：导出 42 枚陆地与 36 枚水栖 `@2x` 无损高清建筑/树丛图集（0% 紫边、100% NW→SE 统一光向、墙脚 AO + 0px 接触暗线 + SE 地表投影）。
3. **`tools/build_hd_actors_atlas.py`**：导出 24 帧 `@2x` 无黑边高清微缩族人/章鱼/船只/马车/牲畜图集（`assets/atlases/hd_actors_atlas.{webp,json}`）。
4. **`tools/build_continent_hd.py`、`tools/build_ocean_scenes_hd.py`、`tools/build_district_maps_{land,ocean}.py`、`tools/build_interiors_{land,ocean}_hd.py`**：分别导出 L1 CK3 浮雕大陆、L3 海洋港、12 张带世界尺度微颗粒的 L3 `1280×720` 城区底图与 L4 全 8 套高清等轴室内剖面。

### 3.2 GPU 实时自定义管线（`js/world/shaders.js` + `js/world/world_core.js`）
1. **2× 高清地形离屏烘焙管线 (`TerrainBaker`)**：默认 `resolution: 2`（`2560×1440` 物理 RenderTexture + 硬件三线性 Mipmap，`1280×720` 逻辑输出），支持 `bakeWildPaved()` 直通无损合成。
2. **柔和体积云海迷雾 (`BayerCloudFogFilter`)**：多倍频域扭曲柔和云海 / 深海暗流迷雾与羽化边界（已去除旧 4×4 棋盘格马赛克）。
3. **高清写实动态水体 (`PixelWaterFilter`)**：细腻波纹流动、阳光碎金闪烁、岸边拍浪白沫；水栖版本为深海焦散光网与暗流微光。
4. **电影四季光影与流光转场 (`SeasonLightFilter` / `EraDissolveFilter`)** + L2 大场景动态云影、丁达尔体积光束、瀑布水雾/热液气泡、建筑微光晕、飞鸟/鱼群微动。
5. **行星球面光线投射 (`PlanetSphereFilter`)**：第 0 层真实经纬度球体着色器。
6. **后续演进（引擎 2.0 · 阶段三完成后启动）**：计划在 PixiJS v7 WebGL2 内部新增 `iso_terrain_engine.js`（`PIXI.Mesh` 高度场 + 4–6 通道 Height-Blend + 独立 Shadow Pass + 墙脚反光融合）与 `planet_map_gen.js`（种子程序化地形生成器），以支撑后续「换星球」多生态自动生成地图。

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
