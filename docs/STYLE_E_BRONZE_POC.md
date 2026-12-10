# 《星火》方案 E「青铜时代（陆地）」全 5 区 + L2↔L3 活体油画 PoC 说明

> 独立验证分支：**`feat/style-e-bronze-poc`**（基于 `main` `10f97a5` v5.8，未改动 `main` 与主流程 `civ.html`）

---

## 一、交付清单

| 类别 | 路径 | 说明 |
|---|---|---|
| **云端资产管线** | `tools/build_painterly_scene.py` | 纯云端 CPU 可运行，支持 `--mode zones`（L2 多区差分裁片）与 `--mode single`（L3 独立近景整图）：含亚像素对齐、外围色温平衡、`excludePolygons` 静态烟雾剔除、严格四向暖石墙包围窗灯提取（杜绝 L 形墙角/竖线假窗裂缝）、`build_river_flowmap` S 型河道切向流场零额外贴图打包、`soften_static_water_foam` 河心静态白浪定向修复、自动提取 `RG16` 深度 / 柔化法线 / 自发光 / 水域流场遮罩 / `wind_mask` 植被麦田微风遮罩 |
| **L2 全 5 区原图与配置** | `raw_scenes/bronze_land/` | 1 张纯荒野母底图 `base_wild.png` + 5 张严格锁构图定点编辑图（`edit_quarry.png` / `edit_farm.png` / `edit_center.png` / `edit_industry.png` / `edit_river.png`）+ `zone_config.json` |
| **L2 构建产物 + 船队图集** | `assets/scenes_e/bronze_land/` | 全 5 区 6 通道轻量化 WebP/PNG 资产（约 3.3 MB，其中 `water_mask.webp` / `zone_river_water.webp` 同图打包水域覆盖与 S 弯流场矢量）+ 同风格 8 方向 × 4 帧厚涂油画青铜桨帆商船 RGBA WebP 精灵表 `bronze_galley_8dir_4f.{webp,json}` |
| **L3 青铜铸坊近景资产** | `raw_scenes/bronze_land_l3_industry/` → `assets/scenes_e/bronze_land_l3_industry/` | 严格锚定 L2 `edit_industry.png` 局部生成的近景特写油画、全套 2.5D 通道（约 1.0 MB）+ 同风格 4 帧油画打铁工匠 RGBA WebP 序列帧 `l3_smith_4f.webp` |
| **模块化前端引擎** | `js/world/painterly_zone_engine.js` | `StarfirePainterlyZoneEngine` 同时驱动 L2 多区合成与 L3 单整图渲染：动态 6 通道合成（0 幽灵灯火/阴影）、1.2s 星火尘埃浮现、S 型河道 Valve 双相 Flowmap 原画水体平流与沿流 5-tap 丝纹/波峰闪光（零乳白雾膜）、原生像素微风摇曳（`wind_mask`）、高炉/火盆热浪折射（`Heat Haze`）、2.5D 反透视校正 8 方向划桨商船与 RG16 石桥遮挡、扁椭圆码头涟漪、4 帧柔边油画旗帜、远山雾融飞鸟、L3 4 帧工匠落锤同步溅火 |
| **实机演示页** | `poc_style_e_bronze.html` | 全屏交互演示页：青铜 5 区任意顺序解锁（`2⁵ = 32` 种组合 0 接缝）、零剧透 L2↔L3 推镜过渡（`0.45s` 平滑缩放淡入，`ESC` 返回）、L2/L3 实时昼夜双向同步、通道检查器（视图 `5` 实时展示烘焙的 S 弯流场 RGB、视图 `6` 微风遮罩） |

---

## 二、与 `js/civ_data.js` Era 2 青铜时代（陆地）完整 5 区映射

| `zone.id` | 渲染顺序 (`zOrder`) | Era 2 陆地名称 | 触发代表建筑 ID（来自 `js/civ_data.js`） | 激活专属活体动效与交互 |
|---|---:|---|---|---|
| `quarry` | 1 | **铜锡矿堡** | `quarry_pit`（大型石矿场）、`metal_mine`（铜锡双矿井） | 矿洞口暖光火把热浪折射与夜间微光 |
| `farm` | 1 | **灌溉良田** | `farm`（灌溉庄园）、`granary`（砖砌大粮仓）、`irrigation`（高架水渠） | `wind_mask` 原画麦浪起伏摇曳与柔和日光麦浪光泽、粮仓夜灯 |
| `center` | 2 | **城邦王庭** | `housing`（夯砖民居）、`treasury_bank`（城邦金库）、`sun_temple`（祭司神庙） | 4 帧柔边油画王庭布幡、双圣殿火盆热浪与细微火星、规整暖黄窗洞夜灯 |
| `industry` | 3 | **青铜铸坊** | `smelter`（青铜铸坊）、`workshop`（砖纺大工坊） | 3 座高炉热浪折射与上升炊烟（静态烟块已清除）、铁砧溅火；**解锁后点击区域或「🔍 铸坊 L3」按钮推镜进入 L3 近景工坊** |
| `river` | 4 | **河港商栈** | `harbor_wharf`（河港商栈）、`fortress`（石墙兵营） | 8 方向 × 4 帧厚涂油画青铜桨帆船（顺河道切线平稳转向 + RG16 石桥遮挡 + V 形尾波/吃水倒影）、扁椭圆码头涟漪、桥头火盆热浪与水面倒影、烽火台浓烟 |

*常驻动效*：S 型河道 Valve 双相 Flowmap 顺弯实时流水（自动沿河湾转向、岸边减速且零静态死白浪）、山谷橄榄树/芦苇原生像素微风摇曳、远景云影与大峡谷远山雾融飞鸟（纯荒野状态下保持 0 人工光源、0 热浪、0 剧透热区且禁止进入未解锁 L3）。

---

## 三、S 型河道 Valve 双相流场水体与静态白浪剔除

### 1. 管线与着色器设计

- **零额外贴图开销的 S 弯流场烘焙（`tools/build_painterly_scene.py` → `build_river_flowmap`）**：沿 S 型河道样条（上游 → 下游）构建稠密 Catmull-Rom 切向向量场，直接打包入现有 `water_mask.webp` 与 `zone_river_water.webp`（`R = 水域覆盖度`，`G = flowX * shore_speed * 0.5 + 0.5`，`B = flowY * shore_speed * 0.5 + 0.5`，其中 `shore_speed ∈ [0.32..1.0]` 平滑编码近岸边界层减速）。
- **静态河心白浪定向清除（`tools/build_painterly_scene.py` → `soften_static_water_foam`）**：仅在向内腐蚀后的河心水域内部，对 `base_wild` / `edit_river` 静态底图中烘死的高明度低饱和白浪急流丝带执行 88% 羽化 Telea 修复，100% 保留石桥洞暗倒影、岸石浪花、木栈桥与石桥墩。
- **双相 Valve Flowmap 顺弯水体着色（`js/world/painterly_zone_engine.js` → `PAINTERLY_LIT_FRAG`）**：
  - 解码像素空间下游单位向量 `flowDir` 与流速 `flowSpeed`，转换为宽高比精确步长 `uvFlow = vec2(flowDir.x / aspect, flowDir.y)` 与等比像素坐标 `pUv = vec2(vUv.x * aspect, vUv.y)`。
  - 双相流场平流连续驱动原画自身翡翠水体油画笔触顺流而下（`advAmp = 0.022 * flowSpeed`，差分叠加至 `baseLit` 保证 0% 岸线接缝），叠加透视缩放 5-tap 严格沿局部 `flowDir` 拉伸的流水丝纹、纤细活体油画流丝与 1–2px 锐利波峰闪光，全程零乳白雾膜。
  - 通道检查器视图 `5` 实时可视化烘焙的 S 型河道流场 RGB 矢量场。

### 2. 实机 WebGL 光流与回归验收结果

| 监测区域 / 验收项 | 实机 WebGL 测量值 | 理论 / 预期目标 | 结论 |
|---|---|---|---|
| **Reach 1（上游麦田下河段）** | Farneback `+6.1°` | GPU `+11.6°`（ESE `→↘`） | 通过 |
| **Reach 2（右侧崖壁急弯段）** | Farneback `+83.8°` / Phase-Correlation `+91.0°` | GPU `+89.4°`（正南 `↓`，贴合崖壁过弯） | 通过 |
| **Reach 3（下游石桥与前景段）** | Farneback `+167.1°` / Phase-Correlation `+168.7°` | GPU `+160.0°`（SW `↙`） | 通过 |
| **干地对照（石桥砖石 ROI）** | \|v\| = `0.0001 px/frame` | `0` 干地像素拖影 | 通过 |
| **前景红圈关注区静态白浪** | 残留 `0.00%`（实时帧间均值差分 `1.81 / frame`） | 无静态死白浪且活水连续流动 | 通过 |
| **V2 全套回归体检** | Console `0` · Page `0` · HTTP 404 `0` | 荒野深夜 `0` 幽灵灯火 · L2↔L3 昼夜同步完好 | 通过 |

---

## 四、替换为你自己用 Nano Banana 3 画的原图（一行命令重建）

所有配置坐标均为 `[0..1]` 归一化比例，自动适配任意 16:9 分辨率并兼容 `.png` / `.webp` / `.jpg`：

1. **重建 L2 青铜时代（陆地）全 5 区**：将 `base_wild.png` 与 5 张同构图定点编辑图放入 `raw_scenes/bronze_land/` 后运行：

```bash
python3 tools/build_painterly_scene.py --input raw_scenes/bronze_land --output assets/scenes_e/bronze_land
```

2. **重建 L3 青铜铸坊近景特写（单整图模式）**：将锚定 L2 局部生成的 `base.png` 放入 `raw_scenes/bronze_land_l3_industry/` 后运行：

```bash
python3 tools/build_painterly_scene.py --mode single --input raw_scenes/bronze_land_l3_industry --output assets/scenes_e/bronze_land_l3_industry
```

3. **本地启动实机预览**：

```bash
python3 -m http.server 8080
# 打开 http://localhost:8080/poc_style_e_bronze.html
```
