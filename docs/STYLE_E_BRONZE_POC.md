# 《星火》方案 E「青铜时代（陆地）」全 5 区 + L2↔L3 活体油画 PoC 说明

> 独立验证分支：**`feat/style-e-bronze-poc`**（基于 `main` `10f97a5` v5.8，未改动 `main` 与主流程 `civ.html`）

---

## 一、交付清单

| 类别 | 路径 | 说明 |
|---|---|---|
| **云端资产管线** | `tools/build_painterly_scene.py` | 纯云端 CPU 可运行，支持 `--mode zones`（L2 多区差分裁片）与 `--mode single`（L3 独立近景整图）：含亚像素对齐、外围色温平衡、`excludePolygons` 静态烟雾剔除、严格四向暖石墙包围窗灯提取（杜绝 L 形墙角/竖线假窗裂缝）、自动提取 `RG16` 深度 / 柔化法线 / 自发光 / 水域遮罩 / `wind_mask` 植被麦田微风遮罩 |
| **L2 全 5 区原图与配置** | `raw_scenes/bronze_land/` | 1 张纯荒野母底图 `base_wild.png` + 5 张严格锁构图定点编辑图（`edit_quarry.png` / `edit_farm.png` / `edit_center.png` / `edit_industry.png` / `edit_river.png`）+ `zone_config.json` |
| **L2 构建产物 + 船队图集** | `assets/scenes_e/bronze_land/` | 全 5 区 6 通道轻量化 WebP/PNG 资产（约 3.3 MB）+ 同风格 8 方向 × 4 帧厚涂油画青铜桨帆商船 RGBA WebP 精灵表 `bronze_galley_8dir_4f.{webp,json}` |
| **L3 青铜铸坊近景资产** | `raw_scenes/bronze_land_l3_industry/` → `assets/scenes_e/bronze_land_l3_industry/` | 严格锚定 L2 `edit_industry.png` 局部生成的近景特写油画、全套 2.5D 通道（约 1.0 MB）+ 同风格 4 帧油画打铁工匠 RGBA WebP 序列帧 `l3_smith_4f.webp` |
| **模块化前端引擎** | `js/world/painterly_zone_engine.js` | `StarfirePainterlyZoneEngine` 同时驱动 L2 多区合成与 L3 单整图渲染：动态 6 通道合成（0 幽灵灯火/阴影）、1.2s 星火尘埃浮现、原生像素微风摇曳（`wind_mask`）、高炉/火盆热浪折射（`Heat Haze`）、2.5D 反透视校正 8 方向划桨商船与 RG16 石桥遮挡、扁椭圆码头涟漪、4 帧柔边油画旗帜、远山雾融飞鸟、L3 4 帧工匠落锤同步溅火 |
| **实机演示页** | `poc_style_e_bronze.html` | 全屏交互演示页：青铜 5 区任意顺序解锁（`2⁵ = 32` 种组合 0 接缝）、零剧透 L2↔L3 推镜过渡（`0.45s` 平滑缩放淡入，`ESC` 返回）、L2/L3 实时昼夜双向同步、通道检查器（含微风遮罩） |

---

## 二、与 `js/civ_data.js` Era 2 青铜时代（陆地）完整 5 区映射

| `zone.id` | 渲染顺序 (`zOrder`) | Era 2 陆地名称 | 触发代表建筑 ID（来自 `js/civ_data.js`） | 激活专属活体动效与交互 |
|---|---:|---|---|---|
| `quarry` | 1 | **铜锡矿堡** | `quarry_pit`（大型石矿场）、`metal_mine`（铜锡双矿井） | 矿洞口暖光火把热浪折射与夜间微光 |
| `farm` | 1 | **灌溉良田** | `farm`（灌溉庄园）、`granary`（砖砌大粮仓）、`irrigation`（高架水渠） | `wind_mask` 原画麦浪起伏摇曳与柔和日光麦浪光泽、粮仓夜灯 |
| `center` | 2 | **城邦王庭** | `housing`（夯砖民居）、`treasury_bank`（城邦金库）、`sun_temple`（祭司神庙） | 4 帧柔边油画王庭布幡、双圣殿火盆热浪与细微火星、规整暖黄窗洞夜灯 |
| `industry` | 3 | **青铜铸坊** | `smelter`（青铜铸坊）、`workshop`（砖纺大工坊） | 3 座高炉热浪折射与上升炊烟（静态烟块已清除）、铁砧溅火；**解锁后点击区域或「🔍 铸坊 L3」按钮推镜进入 L3 近景工坊** |
| `river` | 4 | **河港商栈** | `harbor_wharf`（河港商栈）、`fortress`（石墙兵营） | 8 方向 × 4 帧厚涂油画青铜桨帆船（顺河道切线平稳转向 + RG16 石桥遮挡 + V 形尾波/吃水倒影）、扁椭圆码头涟漪、桥头火盆热浪与水面倒影、烽火台浓烟 |

*常驻动效*：河道柔和波纹反射、山谷橄榄树/芦苇原生像素微风摇曳、远景云影与大峡谷远山雾融飞鸟（纯荒野状态下保持 0 人工光源、0 热浪、0 剧透热区且禁止进入未解锁 L3）。

---

## 三、替换为你自己用 Nano Banana 3 画的原图（一行命令重建）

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
