# 《星火》方案 E「青铜时代（陆地）」最小闭环 PoC 说明

> 独立验证分支：**`feat/style-e-bronze-poc`**（基于 `main` `10f97a5` v5.8，未改动 `main` 与主流程 `civ.html`）

---

## 一、交付清单

| 类别 | 路径 | 说明 |
|---|---|---|
| **云端资产管线** | `tools/build_painterly_scene.py` | 纯云端 CPU 可运行：亚像素背景对齐校验 + 外围羽化环白平衡/曝光对齐 + Lab 感知差分软边裁片 + 自动提取 RG16 深度 / 柔化法线 / 夜灯自发光 / 水域遮罩 + 输出 `scene_manifest.json` |
| **示范原图与配置** | `raw_scenes/bronze_land/` | 1 张纯荒野母底图 `base_wild.png` + 3 张严格锁死同构图定点编辑图（`edit_center.png` / `edit_industry.png` / `edit_river.png`）+ 归一化区域配置 `zone_config.json` |
| **构建产物** | `assets/scenes_e/bronze_land/` | 自动生成的轻量化 WebP 裁片与全套 2.5D 通道（含 `scene_manifest.json`，总计约 2.8 MB） |
| **模块化前端引擎** | `js/world/painterly_zone_engine.js` | 基于 PixiJS v7.4.2 的 `StarfirePainterlyZoneEngine`：动态多通道合成（杜绝幽灵灯火与幽灵阴影）、1.2s 金色星火尘埃浮现动画、油画友好型实时昼夜光照、克制 2.5D 鼠标微视差、RG16 深度遮挡商船、铸坊炊烟与零剧透热区 |
| **实机演示页** | `poc_style_e_bronze.html` | 全屏可交互演示页，提供任意顺序首建解锁、破晓/正午/黄金夕阳/深夜灯火切换与滑块、拖拽缩放（`0.85×～2.4×`）、`2.2×` 桥洞/接缝特写及通道检查器 |

---

## 二、与 `js/civ_data.js` Era 2 青铜时代（陆地）真实映射

| `zone.id` | 渲染顺序 (`zOrder`) | Era 2 陆地名称 | 触发代表建筑 ID（来自 `js/civ_data.js`） | 激活专属活体动效 |
|---:|---:|---|---|---|
| `center` | 1（最远） | **城邦王庭** | `housing`（夯砖民居）、`treasury_bank`（城邦金库）、`sun_temple`（祭司神庙） | 圣殿双火盆火星、万家暖黄窗灯 |
| `industry` | 2（中景） | **青铜铸坊** | `smelter`（青铜铸坊）、`workshop`（砖纺大工坊） | 3 座石砌烟囱柔和上升炊烟、熔炉红光与火星 |
| `river` | 3（前景） | **河港商栈** | `harbor_wharf`（河港商栈）、`fortress`（石墙兵营） | 青铜桨帆商船沿河巡航并读取合成 RG16 深度穿过石拱桥洞遮挡、桥头火盆水面倒影与烽火台火光 |

*常驻动效*：河道柔和波纹反射与远景云影（纯荒野状态下亦常驻，且保持 0 人工光源与 0 剧透热区）。

---

## 三、替换为你自己用 Nano Banana 3 画的原图（一行命令重建）

`raw_scenes/bronze_land/zone_config.json` 全部坐标均采用 `[0..1]` 归一化比例，兼容任意 16:9 分辨率（如 `1344×756`、`1920×1080`、`2560×1440`），且脚本自动识别 `.png` / `.webp` / `.jpg`。

1. 将 Nano Banana 3 生成的 4 张同构图原图覆盖放入 `raw_scenes/bronze_land/`：
   - `base_wild.png`（纯荒野母底图）
   - `edit_center.png`（仅在中央高台定点编辑出城邦王庭）
   - `edit_industry.png`（仅在左侧坡地定点编辑出青铜铸坊）
   - `edit_river.png`（仅在下方河湾定点编辑出河港与石桥）
   *(若新构图中建筑位置或石桥桥洞坐标有较大变化，仅需微调 `raw_scenes/bronze_land/zone_config.json` 中对应的归一化多边形与点位即可。)*

2. 在仓库根目录执行以下**单行命令**即可一键重新完成色温对齐、差分裁片、2.5D 四通道提取与清单生成：

```bash
python3 tools/build_painterly_scene.py --input raw_scenes/bronze_land --output assets/scenes_e/bronze_land
```

3. 启动本地静态服务器即可直接预览实机效果：

```bash
python3 -m http.server 8080
# 打开 http://localhost:8080/poc_style_e_bronze.html
```
