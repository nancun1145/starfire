# 《星火》统一连贯文明演进架构规范（`civ.html` · 石器 → 青铜 → 铁器无缝演进）

> 响应核心玩家体验升级：复刻官方 Evolve「结束史前选定种族后，文明世界全程连贯、永不清零、建筑原地升级换代」的核心魅力！
> - **史前时代**（`index.html`）：独立的微观生命演化阶段，觉醒智慧定型物种后，无缝步入统一的 **`civ.html`（文明演进）**。
> - **文明演进**（`civ.html`）：**同一个存档、同一个聚落、同一群族人、同一套不断升级的建筑与河谷/礁邦**，从 **第 1 时代·石器时代** → 原地晋升 **第 2 时代·青铜时代** → 原地晋升 **第 3 时代·铁器时代**（并为未来蒸汽/电气/现代核弹重置预留无缝延续）。
> - **绝对保留已打磨的全部 v3 标准**：大字号极简卡片 + `ui_tooltip.js` 悬浮详卡、连续平滑四季轮转（零生硬昼夜黑屏）、水栖 5 族零干陆/明火硬科幻纯度、270 项手绘像素素材全员复用、Evolve 级首轮数值纪律（含 `prestige_core.js` 零声望预埋）。

---

## 一、文件结构与导航入口
- 主入口：
  - `index.html`：第 0 时代 · 史前演化（顶栏 `[史前演化][文明演进]`；通关仪式按钮指向 `./civ.html?from=era0`）
  - `civ.html`：统一连贯文明演进（石器 → 青铜 → 铁器，存档键 `starfire_civ_v1`，顶栏 `[史前演化][文明演进]` + 实时时代进度条 `石器 → 青铜 → 铁器`）
  - `js/civ_data.js`（`window.STARFIRE_CIV_DATA`）
  - `js/civ_engine.js`（`window.STARFIRE_CIV_DEBUG` & `window.__civ`）
  - `js/civ_scene.js`（`window.STARFIRE_CIV_SCENE`）
- 旧链接兼容：`stone.html`、`bronze.html`、`iron.html` 保留为优雅的即时跳转页（`stone.html → ./civ.html`，`bronze.html → ./civ.html?preview=bronze`，`iron.html → ./civ.html?preview=iron`），确保旧书签与历史链接 100% 有效！

---

## 二、渐进解锁、永不清零的资源体系
### 基础资源（10 项，随时代解锁显示，绝不重置清零）
| ID | 陆地名 | 水栖名 | 解锁时机 |
|---|---|---|---|
| `food` | 粮食 | 藻贝粮产 | Era 1 开局 |
| `lumber` | 木材 | 巨藻韧木 | Era 1 开局 |
| `stone` | 石料 | 玄武礁石 | Era 1 骨石工具 |
| `furs` | 毛皮 | 海兽韧皮 | Era 1 编绳织网 |
| `knowledge` | 知识 | 潮汐铭典 | Era 1 巨石日晷 |
| `copper` | 铜矿 | 热泉铜矿 | Era 1 红铜勘探 |
| `tin` | 锡矿 | 海岭锡砂 | Era 2 寻锡探脉 |
| `gold` | 金币国库 | 珠贝国库 | Era 2 铸币通行 |
| `iron_ore` | 铁矿 | 裂谷铁砂 | Era 3 块炼铁法 |
| `coal` | 煤炭 | 热泉硫碳 | Era 3 煤矿勘探 |

### 手工与工业成品（7 项，无上限，部分随时代原地升级名称与产效）
| ID | Era 1 (石器) | Era 2 (青铜) | Era 3 (铁器) | 水栖对应演进 |
|---|---|---|---|---|
| `tools` | 石器骨具 | 青铜农具件 | 精铁工具 | 骨礁工具 → 青铜礁具 → 精钢礁具 |
| `fabric` | 绳网织物 | 精纺织物 | 工业帆布 | 海藻绳网 → 发光藻锦 → 钢丝藻网 |
| `masonry` | 陶砖石坯 | 烧制砖石 | 灰浆水泥 | 礁泥石坯 → 凝结玄武砖 → 火山灰水泥 |
| `bronze` | *(锁)* | 青铜锭 | 青铜锭 | 深海青铜锭 |
| `iron` | *(锁)* | *(锁)* | 熟铁锭 | 淬海熟铁 |
| `steel` | *(锁)* | *(锁)* | 精钢锭 | 深海合金钢 |
| `glass` | *(锁)* | *(锁)* | 光学玻璃 | 热泉晶镜 |

---

## 三、26 座统一连贯建筑（10 座核心建筑随时代原地换代升级 + 16 座功能扩展建筑）

> **核心体验**：你在石器时代造的 6 座「简易窝棚」，进入青铜解锁砖砌民居后**原地升级为 6 座「夯砖民居」**（数量、坐标全部保留，人口上限与视觉精灵 `bld_hut → bld_b_house → bld_i_house` 同步跃升！）；后续再新建沿用同一计数。

### A. 10 座原地换代升级核心建筑（跨 3 时代保留数量，阶梯跃升属性与精灵）
| ID | Era 1 形态 & 精灵 | Era 2 升级形态 & 精灵 | Era 3 升级形态 & 精灵 | 水栖精灵演进 |
|---|---|---|---|---|
| `housing` | 简易窝棚 (`bld_hut`/物种变体, +2人) | 夯砖民居 (`bld_b_house`, +3人) | 石砌民宅 (`bld_i_house`, +4人) | `bld_ocean_hut → bld_b_ocean_house → bld_i_ocean_house` |
| `mansion` | 木石长屋 (`bld_longhouse`, +5人) | 柱廊庭院 (`bld_b_villa`, +7人) | 帝国公寓楼 (`bld_i_insula`, +10人) | `bld_ocean_longhouse → bld_b_ocean_villa → bld_i_ocean_insula` |
| `farm` | 开垦农田 (`+12%`农) | 灌溉庄园 (`+16%`农) | 铁犁大庄园 (`+20%`农) | 潮汐藻贝田 → 梯级藻贝田 → 深海轮作藻场 |
| `granary` | 架空粮仓 (`bld_granary`) | 砖砌大粮仓 (`bld_b_granary`) | 钢箍粮库 (`bld_i_silo`) | `bld_ocean_granary → bld_b_ocean_granary → bld_i_ocean_silo` |
| `shed` | 储物棚 (`bld_shed`) | 砖石货栈 (`bld_b_kiln` / 扩容) | 帝国大仓库 (`bld_i_cement` / 大容) | `bld_ocean_granary → bld_b_ocean_granary → bld_i_ocean_silo` |
| `workshop` | 石器工坊 (`bld_workshop`) | 砖纺大工坊 (`bld_b_kiln`) | 精密机械工坊 (`bld_i_cement`) | `bld_ocean_workshop → bld_b_ocean_foundry → bld_i_ocean_turbine` |
| `market` | 易物市集 (`bld_market`, 以物易物) | 城邦集市 (`bld_b_market`, 4:1金币买卖) | 帝国交易所 (`bld_b_market`, 高额商贸) | `bld_ocean_workshop → bld_b_ocean_market → bld_b_ocean_market` |
| `metal_mine` | 露天铜矿 (`bld_mine_portal`, 铜) | 铜锡双矿井 (`bld_b_mine`, 铜+锡) | 深井金属矿 (`bld_i_iron_mine`, 铜+锡+铁) | `bld_ocean_mine → bld_b_ocean_foundry → bld_i_ocean_furnace` |
| `smelter` | 高温陶窑 (`bld_kiln`, 陶砖/初铜) | 青铜铸坊 (`bld_b_foundry`/`bld_b_furnace`) | 双轴鼓风高炉 (`bld_i_furnace`, 铁/钢/燃料轴) | `bld_ocean_smelter → bld_b_ocean_foundry → bld_i_ocean_furnace` |
| `library` | 长老火塘 (`bld_sundial`) | 泥板书库 (`bld_b_library`) | 帝国学院 (`bld_i_academy`) | `bld_ocean_stele → bld_b_ocean_library → bld_i_ocean_academy` |

### B. 16 座连贯扩展建筑（随时代逐步解锁，永久留驻你的文明版图）
- **石器解锁（8）**：`lumber_camp`（伐木营地→大型锯木厂）、`quarry_pit`（采石坑→大石矿）、`hunting_camp`（渔猎营地）、`pasture`（驯化畜栏，`bld_pasture`/`bld_ocean_pen`）、`weaver`（织布坊→精纺染坊，`bld_b_textile`）、`irrigation`（灌溉水渠→石砌高架水渠）、`culture`（图腾广场→露天剧场与神庙，`bld_totem`→`bld_b_theatre`/`bld_b_temple`）、`fortress`（木栅哨塔→城防石墙与兵营→铁甲要塞，`bld_watchtower`→`bld_b_barracks`/`bld_b_wall`→`bld_i_fortress`）
- **青铜新增（3）**：`treasury_bank`（城邦金库→帝国铸币厂，`bld_b_bank`→`bld_i_mint`）、`harbor_wharf`（河港商栈→帝国大港，`bld_b_wharf`→`bld_i_port`）、`sun_temple`（祭司神庙，`bld_b_temple`/`bld_b_ocean_temple`）
- **铁器新增（5）**：`coal_mine`（煤矿竖井，`bld_i_coal_mine`）、`watermill`（水车磨坊/潮汐轮机，`bld_i_watermill`/`bld_i_ocean_turbine`）、`observatory`（观星天文台，`bld_i_observatory`/`bld_i_ocean_observatory`）、`printing_hall`（活字印书坊，`bld_i_printing`）、`glass_foundry`（玻璃工坊，`bld_i_glass`）+ 收官地标 `steam_boiler`（实验蒸汽锅炉，`bld_i_boiler`/`bld_i_ocean_boiler`）—— 共 27 项简洁建筑槽（按当前已解锁显示，零杂乱！）

---

## 四、连贯的 3 时代 × 84 项不重复科技树 + 3 座永久奇观 + 6 组理念 + 36 事件
- **Era 1 · 石器时代（26 项科技，3 幕）**：从原始打制、生火、农耕、仓储、日晷、工坊、织布、易物市集、铜矿、巨石星阵（4 阶奇观）到 **`dawn_of_bronze`（青铜铸冶与城邦黎明）** → 原地无缝晋升 Era 2！
- **Era 2 · 青铜时代（28 项科技，3 幕）**：寻锡探脉、双釜铸铜、夯砖升级、铸币税率、城邦政体（4 政体）、河港商栈与被动商路、泥板书库、城邦金库、露天剧场、祭司神庙、周边 3 城邦外交与甲兵、青铜太阳阶梯塔（4 阶奇观）到 **`dawn_of_iron`（块炼铁法与帝国黎明）** → 原地无缝晋升 Era 3！
- **Era 3 · 铁器时代（30 项科技，3 幕）**：煤矿勘探、深井铁矿与石砌民宅升级、双轴鼓风高炉与炼钢、水车/潮汐机械动力网格、灰浆水泥升级、光学玻璃、帝国学院×观星台×活字印书坊交叉协同、3 大行省三路径整合→帝国大一统、星仪大图书馆与钢铁灯塔（4 阶奇观）、实验蒸汽锅炉到 **`dawn_of_steam`（蒸汽初鸣 · 工业黎明）**！
- **三座永久奇观共存**：
  - Era 1 落成的「巨石星阵」永久保留加成，并在总览/主城留存为先祖圣石遗迹；
  - Era 2 在主城北台筑起「青铜太阳阶梯塔」（4 阶），永久叠加祝福；
  - Era 3 筑起「星仪大图书馆与钢铁灯塔」（4 阶），落成点亮旋转 4×4 Bayer 灯塔光束！

---

## 五、同一片河谷/海礁的 6 大连贯场景演进表
| 区域 ID | Era 1 石器底图（`_wild → built`） | Era 2 青铜原址演进底图 | Era 3 铁器原址演进底图 | 解锁条件 |
|---|---|---|---|---|
| `overview` | `map_stone_overview_*_wild` → `map_stone_overview_*` | `map_bronze_overview_*` | `map_iron_overview_*` | 初始总览 |
| `center` | `map_stone_hearth*_wild` → `map_stone_hearth*` | `map_bronze_acropolis*` | `map_iron_capital*` | Day 1 开放 |
| `industry` | `map_stone_forest*_wild` → `map_stone_forest*` | `map_bronze_foundry*` | `map_iron_steelworks*` | Day 1 开放 |
| `river` | `map_stone_river*_wild` → `map_stone_river*` | `map_bronze_harbor*` | `map_iron_citadel*` | 石器 `club` 开放 |
| `quarry` | `map_stone_quarry*_wild` → `map_stone_quarry*` | `map_bronze_frontier*` | `map_iron_steelworks*` / 矿崖 | 石器 `bone_tools` 开放 |
| `farm` | `map_stone_farm*_wild` → `map_stone_farm*` | `map_bronze_farmland*` | `map_iron_estate*` | 石器 `farming` 开放 |
| `academy` | *(铁器新开辟第 6 区)* | *(未开辟高地)* | `map_iron_academy*` | 铁器 `imperial_academy` 开放 |

- 晋升 Era 2 / Era 3 时，视窗自动触发华丽的 **4×4 Bayer 时代焕新像素溶解转场 + 全城建筑升级金光/青光特效**，呈现真实可感的文明一脉相承！
