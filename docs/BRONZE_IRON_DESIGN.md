# 《星火》第 2 时代（青铜时代）与第 3 时代（铁器时代）联合设计规范

> 遵循《星火》石器时代 v2 全部美术、数值与交互标准：
> - **视觉标准**：416×234 原生像素画布，PixelOE + 1px Sel-Out 精修底图与 100% 手绘像素建筑/奇观精灵（零几何方块建筑），4×4 Bayer 渐进荒野→建成地图合成，Y 轴遮挡排序，23 物种动态小人，通透明亮暖日光照（前现代时代规则）。
> - **水下硬科幻绝对红线**：水栖 5 族（`octigoran` 章鱼族、`teuthid` 乌贼族、`carcinid` 蟹族、`cetacean` 鲸豚族、`laminarian` 巨藻族）全场景与全部文案 **严禁出现任何明火、干木、柴草、干砖、风车、陆地马车/战车、旱地城墙等干陆元素**，使用独立水下地图、水下建筑精灵与深海热泉/玄武/珊瑚/洋流/潮汐词汇。
> - **节奏与深度标准**：每时代 **38 项四幕科技树**、**18 座可见建筑**、**4 阶奇观大工程**、**1× 速度 24–28 分钟通关**、融合官方 Evolve 中期精髓系统。
> - **跨时代无缝衔接**：顶栏共享 `[史前][石器][青铜][铁器]` 切换；`era0Result` (`starfire_era0_v5`) → `era1Result` (`starfire_era1_handoff`) → `era2Result` (`starfire_era2_handoff`) → `era3Result` (`starfire_era3_handoff`)，且均支持 23 物种 × 6 地形快速开局与 Base64 档案导入。

---

## 一、第 2 时代 · 青铜时代（`bronze.html` · 城邦与商路）

### 1.1 存档与文件架构
- 入口页：`bronze.html`
- 核心文件：`js/bronze_data.js`、`js/bronze_age.js`、`js/bronze_scene.js`
- 独立存档键：`starfire_era2_v1`；读取 `starfire_era1_handoff` / `starfire_era0_v5`；通关写入 `starfire_era2_handoff`（`era2Result`）。
- 顶栏激活色：青铜琥珀/孔雀绿主题（`bg-emerald-800` 或 `bg-amber-800`）。

### 1.2 资源体系（7 基础 + 3 精炼/手工）
| ID | 陆地名 | 水栖名 | 来源与定位 |
|---|---|---|---|
| `food` | 粮食 | 藻贝粮产 | 灌溉庄园、渔获；人口口粮与生长 |
| `lumber` | 木材 | 巨藻韧木 | 林业与贸易；早期熔炉燃料、建材、船材 |
| `stone` | 石料 | 玄武礁石 | 采石与烧砖原料 |
| `copper` | 铜矿 | 热泉铜矿 | 铜锡矿井、贸易进口；青铜主料 |
| `tin` | 锡矿 | 海岭锡砂 | **时代新资源**，铜锡矿井副产/专采与商路进口；青铜配料 |
| `gold` | 金币国库 | 珠贝国库 | **时代新货币**，税收 + 司库 + 出口商路；买原料/雇兵/外交/建筑 |
| `knowledge` | 典籍知识 | 潮汐铭典 | 泥板书库与大书库馆上限门控（Evolve 经典 Cap 门控） |
| `bronze` *(精炼)* | 青铜锭 | 深海青铜锭 | 铸铜坊（铜+锡+燃料）持续熔铸或手工精炼，无上限 |
| `brick` *(手工)* | 烧制砖石 | 烧结玄武砖 | 大砖窑/工匠（石料+燃料）产，城邦核心建材，无上限 |
| `linen` *(手工)* | 精纺织物 | 发光藻锦 | 精纺坊/工匠（粮草纤维/海藻）产，船帆/商贸/民生，无上限 |

### 1.3 青铜时代四大专属新机制（汲取 Evolve 精髓）
1. **税率与城邦国库（Tax ↔ Morale）**：
   - 解锁 `tax_law` 后开启 `0%–40%` 税率滑块（寡头政体可至 `55%`）。
   - `taxIncome/s = workingPop * 0.48 * (1 + 0.12 * bankers) * (taxRate / 20) * globalMult`
   - `moraleDelta = (20 - taxRate) - Math.max(0, taxRate - 35) * 0.5`（寡头减半惩罚）；低税（`<20%`）额外提供最高 `+10%` 士气上限！
2. **城邦政体（Governance）**：
   - 人口 `> 12` 且未立宪前，出现「松散部族治理混乱」（超出人口每人 `-0.5%` 产出，最多 `-15%`），推动玩家研究 `city_charter` 选择政体（切换冷却 90 游戏秒）：
     - `autocracy`（王权专制）：军力 `+32%`，征伐零厌战惩罚；工匠/矿工士气压力略增（全局 `-4%` 士气）。
     - `democracy`（公民议事）：剧场/乐师士气 `+30%`，知识 `+12%`；军力 `-10%`。
     - `oligarchy`（商贾寡头）：高税士气惩罚减半，税率上限 `+15%`，商路价格优惠 `+18%`；知识 `-8%`。
     - `theocracy`（神权祭司）：神庙全局加成翻倍，奇观造价 `-12%`；学者产出 `-15%`。
3. **被动城邦商路（Passive Trade Routes）**：
   - 建造 `market_plaza` 开启手动集市买卖（4:1 买卖价差）；研究 `trade_routes` 并建 `harbor_wharf` 后每座商栈 `+2` 条**被动商路**。
   - 每条商路可给任意基础资源设为 `+1 进口`（每秒扣金币进原料）或 `-1 出口`（每秒卖富余赚金币），实现“出口富余粮木 → 换金币 → 进口紧缺锡矿/铜矿”的立体经济！
4. **3 座周边城邦外交与青铜甲兵（Neighbors & Garrison）**：
   - 3 座城邦（陆：`河谷农邦` / `岭南锡矿邦` / `海湾商埠`；水：`暖流藻邦` / `海岭锡礁邦` / `洋流商盟`），各自带 `mil` 军力、`rel` 关系、`tribute` 贡赋与状态（中立 / 结盟 / 附庸）。
   - 支持 **派遣密探刺探**（降低敌意/暴露弱点）、**赠金商盟**（转为盟邦 + 永久全局 `+5%` & 贸易红利）、**青铜军团奇袭/围城纳贡**（缴获铜/锡/金币，围城收服后永久按秒上贡 + 全局 `+6%`）。

### 1.4 18 座建筑与 9 岗位
- **9 岗位**：`farmer`（农夫/藻农，★默认）、`lumberjack`（伐木工/割藻工）、`miner`（铜锡矿工/热泉采矿员）、`smelter`（铸铜师/合金铸师）、`artisan`（砖纺工匠/礁锦工匠）、`banker`（司库税官/珠贝账官）、`scribe`（书吏学者/铭典学者）、`entertainer`（乐师伶人/声波乐师）、`soldier`（青铜甲兵/礁甲卫士）
- **18 建筑**：`mudbrick_house`、`courtyard_villa`、`irrigated_estate`、`silo_granary`、`copper_tin_mine`、`bronze_foundry`、`brick_kiln`、`textile_hall`、`market_plaza`、`treasury_bank`、`harbor_wharf`、`scribe_library`、`amphitheatre`、`sun_temple`、`bronze_barracks`、`city_wall`、`spy_guild`、`high_furnace`

### 1.5 四幕 38 项科技树
- **第一幕 · 青铜立邦（8 项）**：`tin_prospecting`、`bronze_smelting`、`clay_tablets`、`bronze_plough`、`brick_firing`、`coinage`、`bronze_levy`、`agora_market`
- **第二幕 · 商路与法典（10 项）**：`city_charter`、`tax_law`、`royal_vault`、`river_wharf`、`trade_routes`、`hieroglyph_archive`、`loom_weaving`、`stone_aqueduct`、`city_fortification`、`diplomatic_spies`
- **第三幕 · 匠艺与礼乐（10 项）**：`lost_wax_casting`、`grand_library`、`civic_theatre`、`sailing_rig`、`bronze_chariots`、`standard_weights`、`solar_priesthood`、`lime_mortar`、`guild_apprentices`、`city_league`
- **第四幕 · 太阳阶梯与铁器前夜（10 项）**：`ziggurat_blueprint`（开启 4 阶奇观）、`twin_bellows`（解锁收官前置 `high_furnace`）、`celestial_navigation`、`calendar_astronomy`、`refractory_brick`、`written_code`、`imperial_tribute`、`hematite_study`、`gilded_bronze`、`dawn_of_iron`（收官：需 `high_furnace >= 1` & `wonderStage >= 4`）

### 1.6 四阶青铜奇观
- 陆地：**「青铜太阳阶梯塔」**（1阶·夯石台基 `+8% 士气上限, +12% 砖石/石料` → 2阶·三层砖阶 `+2 商路, +15% 税收` → 3阶·青铜回廊 `+20% 知识与青铜, +250 知识上限` → 4阶·镀金日轮顶殿 `+22% 全局产出, 解锁铁器收官`）
- 水栖：**「深海青铜潮汐神殿」**（同数值，全程深海热泉/玄武/潮纹文案）

### 1.7 地图与精灵清单（全部新增登记入 `js/assets_manifest.js`）
- **12 张建成底图 + 12 张 1:1 对齐初期底图 (`*_early`) = 24 张 416×234 地图**：
  - 陆地：`map_bronze_overview_land`、`map_bronze_acropolis`、`map_bronze_foundry`、`map_bronze_farmland`、`map_bronze_harbor`、`map_bronze_frontier`（+ 各自 `_early`）
  - 水栖：`map_bronze_overview_ocean`、`map_bronze_acropolis_ocean`、`map_bronze_foundry_ocean`、`map_bronze_farmland_ocean`、`map_bronze_harbor_ocean`、`map_bronze_frontier_ocean`（+ 各自 `_early`）
- **32 张手绘青铜建筑/堆料/奇观精灵**：
  - 陆地 16 张：`bld_b_house`、`bld_b_villa`、`bld_b_granary`、`bld_b_foundry`、`bld_b_kiln`、`bld_b_textile`、`bld_b_market`、`bld_b_bank`、`bld_b_wharf`、`bld_b_library`、`bld_b_theatre`、`bld_b_temple`、`bld_b_barracks`、`bld_b_wall`、`bld_b_mine`、`bld_b_furnace`
  - 水栖 10 张：`bld_b_ocean_house`、`bld_b_ocean_villa`、`bld_b_ocean_granary`、`bld_b_ocean_foundry`、`bld_b_ocean_market`、`bld_b_ocean_wharf`、`bld_b_ocean_library`、`bld_b_ocean_temple`、`bld_b_ocean_barracks`、`bld_b_ocean_furnace`
  - 堆料 2 张：`bld_b_prop_ingots`（青铜锭与铜锡矿堆，陆海通用）、`bld_b_prop_crates`（商港货箱/礁贝货箱）
  - 奇观 4 张：`bld_b_wonder_land_s1`、`bld_b_wonder_land_s2`、`bld_b_wonder_ocean_s1`、`bld_b_wonder_ocean_s2`

### 1.8 子场景渐进解锁规则（与石器时代一致，零开局剧透）
- 开局仅开放 `acropolis`（城邦王庭）与 `foundry`（初期铸坊地）；
- `bronze_plough` 解锁 `farmland`（青铜灌溉良田）；
- `bronze_levy` 解锁 `frontier`（铜锡矿堡与边塞）；
- `river_wharf` 解锁 `harbor`（河港商栈与码头）。

---

## 二、第 3 时代 · 铁器时代（`iron.html` · 帝国与机械黎明）

### 2.1 存档与文件架构
- 入口页：`iron.html`
- 核心文件：`js/iron_data.js`、`js/iron_age.js`、`js/iron_scene.js`
- 独立存档键：`starfire_era3_v1`；读取 `starfire_era2_handoff` / `starfire_era1_handoff` / `starfire_era0_v5`；通关写入 `starfire_era3_handoff`（`era3Result`）。

### 2.2 资源体系（7 基础 + 4 高阶工业品）
| ID | 陆地名 | 水栖名 | 来源与定位 |
|---|---|---|---|
| `food` | 粮产 | 轮作藻贝 | 铁犁大庄园、水车磨坊；人口供给 |
| `lumber` | 原木 | 巨藻深木 | 林场与商路；早期高炉燃料、造船、建筑 |
| `stone` | 石料 | 玄武岩块 | 水泥磨坊原料与城建石基 |
| `iron_ore` | 铁矿 | 裂谷铁砂 | **时代主矿**，深井铁矿产，受高炉铁矿模式乘法放大 |
| `coal` | 煤炭 | 热泉硫碳 | **时代燃料与还原剂**，煤矿竖井产，驱动高炉炼钢与锅炉 |
| `gold` | 帝国铸币 | 深海铭币 | 税收 + 铸币厂 + 帝国大港商路；买原料/雇兵/并购行省 |
| `knowledge` | 学院科学 | 深海博物学 | 帝国学院 × 观星台 × 印书坊交叉放大 |
| `iron` *(精炼)* | 熟铁锭 | 淬海熟铁 | 块炼/锻坊消耗铁矿制成，基础工业建材 |
| `steel` *(精炼)* | 精钢锭 | 深海合金钢 | **鼓风高炉炼钢槽**消耗铁矿+煤炭产，核心重工与奇观建材 |
| `cement` *(工业)* | 灰浆水泥 | 火山灰水泥 | 水泥磨坊消耗石料+煤/灰制成，大工程与要塞核心建材 |
| `glass` *(手工)* | 光学玻璃 | 热泉晶镜 | 玻璃工坊消耗石砂+煤/热能制成，观星台、仪器与穹顶必备 |

### 2.3 铁器时代四大专属新机制（Evolve 经典工业前夜精髓）
1. **双轴鼓风高炉分配器（Dual-Axis Blast Furnace）**：
   - 每座 `blast_furnace` 占 1 炉位，玩家自由分配：
     - **燃料轴**：木炭/木材（`2.6/s`） vs 煤炭/硫碳（`0.35/s`，且额外 `+12%` 炉效）；
     - **产出轴**：**增产铁矿模式**（每炉给全铁矿产量 `+12%` 乘法增幅，`hot_blast` 后 `+16%`） vs **精钢冶炼模式**（耗 `2.0 铁矿/s + 0.30 煤炭/s` 产 `1.0 精钢/s`）。
     - 缺燃料时自动先停精钢、保铁矿增幅！
2. **机械动力网格（Waterwheel / Tidal Power Grid）**：
   - `watermill_estate`（水车磨坊/潮汐轮机）可在「磨粮增产模式（粮产 +6%/座）」与「动力输出模式（`+2` 机械动力/座）」之间逐座切换！
   - `steam_boiler`（实验蒸汽锅炉/热泉压气机）每座提供 `+6` 强力动力（耗少量煤/热能）。
   - 动力可一键开关赋能 4 大工业模块（优先级自动配电，动力不足逐项降级）：
     - 矿井传动（耗 2 动力 → 铁/煤 `+22%`）
     - 水泥搅炼（耗 2 动力 → 水泥 `+28%`）
     - 精密工坊（耗 2 动力 → 熟铁/玻璃/手工 `+25%`）
     - 观星学院机械仪（耗 3 动力 → 知识上限 `+45%`、知识产出 `+20%`）
3. **三路径行省整合 → 帝国大一统（3-Path Unification）**：
   - 3 大周边行省（陆：`北境铁山省` / `东海商贸省` / `南谷粮仓省`；水：`黑烟囱矿省` / `洋流总商省` / `暖流藻海省`），各带 `mil`、`hstl`、`eco`、`unrest`、`spies`。
   - 可通过 **铁甲军团围城占领**（锁定常备军）、**高士气外交归附**（需低敌意+高声望）、**帝国国库财政并购**（一次性重金+少量税收维护）三种路径纳入版图！
   - 3 省全部整合后触发 **「帝国大一统」**，免除所有驻军/财政维护费并永久授予 **全局产出 `+25%`、全资源上限 `+50%`、国库上限 `+25%`**！
4. **学院三方交叉科研 + 帝国政体（Academy Synergy & Federation）**：
   - `grand_academy`、`observatory`、`printing_hall` 互相提供乘法协同；政体升级为 **帝国君主 / 共和议会 / 匠师公会 / 大陆联邦**（联邦额外放大行省与一统红利）！

### 2.4 18 座建筑与 10 岗位
- **10 岗位**：`farmer`（★默认）、`lumberjack`、`iron_miner`、`coal_miner`、`furnace_op`（炉工）、`cement_worker`（水泥工）、`artisan`（铁镜工匠）、`banker`（帝国财官）、`scholar`（学院学者）、`soldier`（铁甲军团）
- **18 建筑**：`stone_townhouse`、`grand_insula`、`watermill_estate`、`mechanized_farm`、`iron_silo`、`iron_mine`、`coal_mine`、`blast_furnace`、`cement_mill`、`glass_foundry`、`grand_academy`、`observatory`、`imperial_mint`、`grand_port`、`iron_fortress`、`field_hospital`、`printing_hall`、`steam_boiler`

### 2.5 四幕 38 项科技树
- **第一幕 · 黑铁初锻（8 项）**：`bloomery_iron`、`iron_plough`、`coal_prospecting`、`wrought_forging`、`waterwheel_drive`、`imperial_roads`、`iron_infantry`、`mint_reform`
- **第二幕 · 高炉与水泥（10 项）**：`blast_furnace_tech`、`steel_carburizing`、`pozzolan_cement`、`iron_rebar`、`mechanical_gears`、`lumber_sawmill`、`grand_harbor_tech`、`provincial_governor`、`civic_republic`、`glass_blowing`
- **第三幕 · 精钢与学院（10 项）**：`crucible_steel`、`bessemer_proto`、`imperial_academy`、`optical_lenses`、`academic_journals`、`crane_hoists`、`heavy_cataphracts`、`field_medicine`、`black_powder_mining`、`continental_federation`
- **第四幕 · 钢铁巨构与蒸汽黎明（10 项）**：`lighthouse_blueprint`（开启 4 阶奇观）、`movable_type`、`grand_astrolabe`、`mine_drainage_pump`、`hot_blast_stove`、`rail_canal_grid`、`mechanical_clock`、`high_pressure_boiler`（解锁 `steam_boiler`）、`steel_dome_craft`、`dawn_of_steam`（收官：需 `steam_boiler >= 1` & `wonderStage >= 4`）

### 2.6 四阶铁器奇观
- 陆地：**「星仪大图书馆与钢铁灯塔」**（1阶·水泥巨基 → 2阶·拱券书库回廊 → 3阶·精钢星仪穹架 → 4阶·镜光旋转灯塔落成）
- 水栖：**「裂谷钢骨观测穹顶」**（1阶·玄武水泥基盘 → 2阶·深海钢肋拱架 → 3阶·晶镜压力穹壁 → 4阶·热泉声呐光核落成）

### 2.7 地图与精灵清单
- **12 张建成底图 + 12 张 1:1 对齐初期底图 (`*_early`) = 24 张 416×234 地图**：
  - 陆地：`map_iron_overview_land`、`map_iron_capital`、`map_iron_steelworks`、`map_iron_academy`、`map_iron_estate`、`map_iron_citadel`（+ `_early`）
  - 水栖：`map_iron_overview_ocean`、`map_iron_capital_ocean`、`map_iron_steelworks_ocean`、`map_iron_academy_ocean`、`map_iron_estate_ocean`、`map_iron_citadel_ocean`（+ `_early`）
- **32 张手绘铁器建筑/堆料/奇观精灵**：
  - 陆地 16 张：`bld_i_house`、`bld_i_insula`、`bld_i_watermill`、`bld_i_silo`、`bld_i_iron_mine`、`bld_i_coal_mine`、`bld_i_furnace`、`bld_i_cement`、`bld_i_glass`、`bld_i_academy`、`bld_i_observatory`、`bld_i_mint`、`bld_i_port`、`bld_i_fortress`、`bld_i_printing`、`bld_i_boiler`
  - 水栖 10 张：`bld_i_ocean_house`、`bld_i_ocean_insula`、`bld_i_ocean_turbine`、`bld_i_ocean_silo`、`bld_i_ocean_furnace`、`bld_i_ocean_academy`、`bld_i_ocean_observatory`、`bld_i_ocean_port`、`bld_i_ocean_fortress`、`bld_i_ocean_boiler`
  - 堆料 2 张：`bld_i_prop_steel`（精钢锭与煤炭堆）、`bld_i_prop_gears`（齿轮与水泥石块堆）
  - 奇观 4 张：`bld_i_wonder_land_s1`、`bld_i_wonder_land_s2`、`bld_i_wonder_ocean_s1`、`bld_i_wonder_ocean_s2`
