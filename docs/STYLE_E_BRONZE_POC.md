# 《星火》方案 E「青铜时代（陆地）」全 5 区 + 奇观 + 全 5 区 L3 活体油画 PoC 说明

> 独立验证分支：**`feat/style-e-bronze-poc`**（基于 `main` `10f97a5` v5.8，未改动 `main` 与主流程 `civ.html`）

---

## 一、交付清单（B1-上完整版，全套运行时资产仅 8.2 MB）

| 类别 | 路径 | 说明 |
|---|---|---|
| **云端 6 通道管线** | `tools/build_painterly_scene.py` | 纯云端 CPU 可运行，支持 `--mode zones`（L2 多区差分裁片 + `diffBaseImage` 基准图奇观差分 + `fillInternalHoles` 实心裁片）与 `--mode single`（L3 独立近景整图）：含亚像素对齐、外围色温平衡、`excludePolygons` 静态烟雾剔除、`strictFireNearSeeds` 严格火源门控、四向暖石墙包围窗灯提取、`build_river_flowmap` 任意样条切向流场打包、`soften_static_water_foam` 河心静态白浪修复、自动提取 `RG16` 深度 / 柔化法线 / 自发光 / 水域流场遮罩 / `wind_mask`（含 `farm` 麦浪模式） |
| **15 帧油画光流精灵管线** | `tools/build_15f_sprite.py` | 5 关键帧 → 闭合白洞剔除与防串格连通域净化 → 双峰稳健脚底锚点配准 → 平滑微分同胚双向稠密光流（`Farneback` + `DISOpticalFlow` + 定点求逆 + 油画动态涂抹回退）合成无缝首尾闭环 `5×3 = 15` 帧 RGBA WebP 精灵表（`1280×768`）与元数据 JSON |
| **L2 全 5 区 + 青铜奇观** | `raw_scenes/bronze_land/` → `assets/scenes_e/bronze_land/`（`3.5 MB`） | 纯荒野母底图 `base_wild.png` + 5 区定点编辑图 + 基于 `edit_center.png` 严格锁构图生成的青铜奇观 `edit_wonder_bronze.png`（`青铜太阳阶梯塔`，`zOrder: 5`）+ 8 方向 × 4 帧桨帆商船图集 `bronze_galley_8dir_4f.{webp,json}` |
| **L3 全 5 区近景特写** | `raw_scenes/bronze_land_l3_{center,farm,industry,quarry,river}/` → `assets/scenes_e/bronze_land_l3_*/`（合计 `4.7 MB`） | 严格沿用「L2 局部裁切放大反喂锚定法」生成的 5 套 16:9 方案 E 厚涂油画近景特写与全套 2.5D 通道，每区各配 1 套同画风 15 帧丝滑循环油画活体主角（`l3_priest_15f` / `l3_farmer_15f` / `l3_smith_15f` / `l3_miner_15f` / `l3_porter_15f`）及专属环境动效 |
| **模块化前端引擎** | `js/world/painterly_zone_engine.js` | `StarfirePainterlyZoneEngine` 统一驱动 L2 多区合成与 L3 单整图渲染：24 槽动态光源与热浪折射、`requiresZone` 奇观前置依赖与级联隐藏、奇观 `1.5s` 盛大金色星火浮现、S 型河道与水渠/河港 Valve 双相 Flowmap 活水与火盆水面倒影、`ACTOR_LIT_FRAG` 任意 `cols×rows` 15 帧角色播放（12–13.5 FPS + `eventFrames` 精准粒子触发 + 深夜暗部融合校色）、`setPausedRender` 后台停帧与完整 WebGL `destroy()` 显存释放 |
| **实机演示页** | `poc_style_e_bronze.html` | 全屏交互演示页：青铜 5 区任意顺序解锁 +「建太阳阶梯塔」奇观联动开关、**全 5 区零剧透 L2↔L3 推镜互联**（点击任意已建区域或顶部快捷入口 `0.45s` 平滑推镜进入，未解锁零剧透禁入、`ESC` 返回、单活跃 L3 按需懒加载/销毁零显存泄漏）、L2/L3 实时昼夜与通道视图双向同步、`window.__styleE` 确定性测试 API |

---

## 二、与 `js/civ_data.js` Era 2 青铜时代（陆地）全 5 区 + 奇观映射

| `zone.id` | `zOrder` | Era 2 陆地名称 | 对应 L3 近景特写与 15 帧活体主角（资产体积） | 激活专属活体动效与交互 |
|---|---:|---|---|---|
| `quarry` | 1 | **铜锡矿堡** | `bronze_land_l3_quarry` · `l3_miner_15f`（`988 KB`） | L2 矿洞火把热浪；L3 15 帧矿工挥镐凿铜矿脉（第 8–9 帧碎石火星）+ 矿洞口火把热浪与橘红光晕 + 峡谷扬尘 |
| `farm` | 1 | **灌溉良田** | `bronze_land_l3_farm` · `l3_farmer_15f`（`1.2 MB`） | L2 麦浪微风 + 仅限两座粮仓夜灯（麦田 0 误亮）；L3 15 帧农夫挥镰束麦 + 高架石渠 Valve Flowmap 清泉 + 大面积麦浪风场 + 粮仓克制夜灯 |
| `center` | 2 | **城邦王庭** | `bronze_land_l3_center` · `l3_priest_15f`（`596 KB`） | L2 柔边王庭布幡 + 圣殿火盆 + 规整窗灯；L3 15 帧青铜祭司圣火铜盆添香礼赞（上升火星）+ 圣火热浪 + 廊灯夜色 |
| `industry` | 3 | **青铜铸坊** | `bronze_land_l3_industry` · `l3_smith_15f`（`1.1 MB`） | L2 三座高炉热浪与炊烟；L3 15 帧铁匠抡锤打铁（第 8–9 帧铁砧迸火 + 深夜影调与右侧静态助手自然融合）+ 熔铜槽热浪 |
| `river` | 4 | **河港商栈** | `bronze_land_l3_river` · `l3_porter_15f`（`952 KB`） | L2 8 方向桨帆船顺弯划行 + RG16 石桥遮挡 + 码头涟漪；L3 15 帧码头搬运工扛陶罐装船 + 河面 Valve 活水与桥头火盆水面倒影 + 扁椭圆木桩水波纹 |
| `wonder_bronze` | 5 | **青铜太阳阶梯塔**（`WONDERS.bronze`） | 奇观定点层（依赖 `center`，单击可直达王庭 L3） | 仅在 `center` 已解锁时可开启（关闭 `center` 自动级联隐藏），落成触发 `1.5s` 盛大金色星火尘埃浮现动画，黄昏/深夜三座圣火铜盆热浪与鎏金日轮暖金微光 |

---

## 三、S 型河道 Valve 双相流场水体与 15 帧油画光流管线

### 1. S 弯 Valve 流场与静态白浪剔除
- **零额外贴图开销的流场烘焙（`build_river_flowmap`）**：沿河道/石渠样条构建稠密 Catmull-Rom 切向向量场并打包入 `water_mask.webp`（`R = 水域覆盖`，`G/B = flowX/flowY * shore_speed * 0.5 + 0.5`）。
- **静态河心白浪定向清除（`soften_static_water_foam`）**：在河心内部对静态死白浪执行羽化 Telea 修复，完整保留桥洞暗倒影、岸石浪花与木栈桥。
- **双相 Valve Flowmap 着色（`PAINTERLY_LIT_FRAG`）**：平流原画翡翠油画笔触顺流而下，叠加 5-tap 沿流丝纹与 L3 河港高桥火盆水面倒影。

### 2. 15 帧丝滑循环油画主角管线（`tools/build_15f_sprite.py`）
- **5 关键帧严格锁脚底 + 留边**：每名主角生成 5 张 1024×1024 纯白底油画关键帧（`kf_0..kf_4.png`），彻底杜绝一次性画 15 格造成的脸部崩坏与裁边。
- **防白洞 + 双峰脚底锚点 + 平滑双向光流**：自动剔除臂弯/工具闭环内的残留白底，以双脚底宽姿中点 `0.5*(p05+p95)` 消除横向跳动（`foot_y_drift ≤ 1px`、`min_clearance = 12..14px`），并融合 `Farneback` + `DISOpticalFlow` 定点求逆生成无缝首尾闭环 `F14→F00` 15 帧精灵表。

---

## 四、一行命令重建与本地预览

```bash
# 1. 重建 L2 青铜时代全 5 区 + 青铜太阳阶梯塔奇观
python3 tools/build_painterly_scene.py --input raw_scenes/bronze_land --output assets/scenes_e/bronze_land

# 2. 重建全部 5 个 L3 近景特写（单整图模式）
for id in center farm industry quarry river; do
  python3 tools/build_painterly_scene.py --mode single --input raw_scenes/bronze_land_l3_$id --output assets/scenes_e/bronze_land_l3_$id
done

# 3. 合成单个 15 帧油画主角精灵表（示例：铸坊铁匠）
python3 tools/build_15f_sprite.py \
  --keyframes raw_scenes/bronze_land_l3_industry/actor_keyframes \
  --output assets/scenes_e/bronze_land_l3_industry/l3_smith_15f.webp \
  --cell-w 256 --cell-h 256 --fps 13.5 --event-frames 8,9

# 4. 启动本地实机预览（真实游戏 & PoC 演示）
python3 -m http.server 8080
# 真实游戏：http://localhost:8080/civ.html
# 独立 PoC：http://localhost:8080/poc_style_e_bronze.html
```

---

## 五、真游戏 `civ.html` 正式接入与可扩展架构（分支 `feat/style-e-civ-integration`）

### 1. 条件精准接管与 100% 安全回退
- `civ.html` 在 `world_manager.js` 之前加载 `js/world/painterly_zone_engine.js`，由 `js/world/world_manager.js` 在 `#bioStage` 内通过 `#styleEStageHost`（`#styleEL2Host` / `#styleEL3Host`）统一托管方案 E 渲染器，严格保留 `#worldLabelOverlay`（`z-index: 20`）与 `.sf-stage-hud`（`z-index: 25`）层级。
- **精确接管条件**：由统一注册表 `STARFIRE_WORLD.STYLE_E_REGISTRY` 按 `(layer, era, habitat, subId)` 查表分派；当前仅启用 **`state.era === 2`（青铜时代）且 `!isOcean`（陆地生态）**：
  - **L2 (`capital`)** → `./assets/scenes_e/bronze_land`
  - **L3 (`district`)** → `center` / `farm` / `industry` / `quarry` / `river` 分别对应 `./assets/scenes_e/bronze_land_l3_<id>`
- **安全回退与零泄漏**：Era 1 石器、Era 3 铁器、全部 5 个深海水栖物种（`ocean`）、L0 轨道、L1 大陆、L4 室内、以及 `academy` / `ocean` 城区自动无缝回退原有 4 层 PixiJS 渲染器；方案 E 激活期间跳过旧版 `core.update`/`core.render`，切离方案 E 时自动暂停（切换层级）或销毁释放 WebGL 上下文（跨时代/切水栖），杜绝双 WebGL2 渲染器同时空转。
- **真实玩法状态映射（所见即所建 · 0 剧透）**：
  - `center`：`housing | mansion | market | treasury_bank | sun_temple` 任一 `>= 1`
  - `farm`：`farm | granary | pasture | irrigation` 任一 `>= 1`
  - `industry`：`lumber_camp | workshop | smelter | weaver` 任一 `>= 1`
  - `quarry`：`quarry_pit | metal_mine` 任一 `>= 1`
  - `river`：`hunting_camp | harbor_wharf | fortress` 任一 `>= 1`
  - `wonder_bronze`：`center` 已解锁 且 `(state.wonders.bronze || 0) >= 4`
  - 读档/重置时通过 `hydrateSave → resetProgressionTracker()` 以 `instant: true` 瞬时同步；游玩中首次 `0 → 1` 或奇观 `3 → 4` 触发 `1.2s / 1.5s` 金色星火尘埃羽化浮现。
- **暗黑青铜 UI 协调 + 「🎬 影院全屏」**：方案 E 激活时为 `body` 附加 `.sf-style-e-active` 暗曜石与古青铜边框皮肤（不污染石器/铁器/水栖与 `index.html`）；主视口右上角提供 **「🎬 影院全屏」**（`#btnCinemaFullscreen`）一键隐藏左右侧栏与下方面板，再点或按 `ESC` 还原。

### 2. L3 热插拔角色开关 + 60fps 场景物理微动
- **角色精灵热插拔（默认关闭重影站桩小人）**：`StarfirePainterlyZoneEngine` 新增 `enableL3Actors` 配置项（默认 `false`），可通过 URL 参数 `?actors=1` 或运行时 `STARFIRE_WORLD.setStyleEL3ActorsEnabled(true)` 热加载开启；底层 15 帧精灵加载/播放接口与清单字段完整保留，后续替换无重影新资产零返工。
- **5 张 L3 原画物理微动（`manifest.fx.microMotion` 驱动，0 生图 / 0 畸变）**：
  - `bronze_land_l3_center`：柱廊 4 面暗红大挂旗顶缘锚定风摆（`banner_drape`）+ 圣火铜盆热浪与细微火星 + 阳光微尘。
  - `bronze_land_l3_farm`：高架石拱水渠两级跌水瀑布加速流场与水沫微光（`waterfall_cascade`）+ 落水雾粒 + 细腻麦浪 `wind_mask`。
  - `bronze_land_l3_quarry`：崖顶两台木质起重吊车悬吊巨石顶缘锚定轻荡（`pendulum_sway`）+ 矿洞双火把热浪、深洞暖光呼吸与峡谷微尘。
  - `bronze_land_l3_river`：靠泊大青铜商船柔和吃水起伏轻摇（`ship_bob`，严格排除刚性木栈桥与水面）+ 码头挂灯微晃与点光源同步摆动 + 河面 Valve Flowmap 与桥头火盆倒影。
  - `bronze_land_l3_industry`：左下角熔融青铜石槽炽热液流明暗波纹与铸模脉动（`molten_flow`）+ 三座石炉热浪、柔和炊烟与稀疏飞溅火星。

### 3. `habitat: "land" | "ocean"` 双轨着色器与 `STYLE_E_REGISTRY` 预留槽位
- **深海生物光硬红线（`warm_pct = 0.0000%`）**：`StarfirePainterlyZoneEngine` 支持 `habitat: "land" | "ocean"`（从 `scene_manifest.json` 或构造函数读取，运行时可调用 `setHabitat()`）。当 `habitat === 'ocean'` 时，自动切入 `TOD_KEYS_OCEAN` 靛蓝/翡翠青生物光曲线，并在着色器层对全部点光源、自发光、太阳高光、大气雾与粒子染色硬编码锁死 `R <= max(G, B) * 0.72`，物理杜绝任何橙黄/火红暖色污染。
- **即插即用注册表（`STARFIRE_WORLD.STYLE_E_REGISTRY`）**：已预留完整槽位矩阵，后续配额恢复生成新图放入 `assets/scenes_e/` 后，仅需将对应槽位改为 `enabled: true` 并填写 `sceneDir` 即可生效：
  - **L1 (`continent`)**：`era1..3` × `land | ocean`（厚涂战略舆图 / 深海海盆舆图）
  - **L2 (`capital`)**：`era1`（石器陆地/水栖）、`era2`（青铜水栖）、`era3`（铁器陆地/水栖）
  - **L3 (`district`)**：`era1/3` 陆地与 `era1..3` 深海 6 城区
  - **L4 (`interior`)**：`era1..3` × `land | ocean` × `{ hall, forge, academy, harbor }` 暗调厚涂室内

