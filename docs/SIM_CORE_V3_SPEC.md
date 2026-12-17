# 《星火》Sim Core V3 纯逻辑模拟架构规格书

> **版本**：`3.4.0`（分支 `feat/sim-core-v3`）  
> **职责边界**：0 DOM / 0 WebGL / 0 音频 / 0 `localStorage`，严禁修改旧渲染、Shader、CSS、音效及历史资产文件。

---

## 一、V3.4 核心架构与全量审计修复总览

1. **硬科幻生物圈 Era 0 史前演化（内轴 `N / K` 承载力 × 外轴 3 项行星物理遥测大考 + 欠甲穿透与免耗急救 + 二周目 CRISPR）**：
   - **彻底正交的内/外双轴设计**：内轴唯一负责活体种群 `N / K` 增长、生境拥挤过载（`>90%` 扣 `crowdingMult`，开局未达 90% 保持中性无误警）、4 处 `minPop` 硬门槛与 5 阶生态带拓殖；外轴保留与三场大考 100% 同源的 3 项行星物理遥测（`大气氧 O₂ %`、`全球均温 °C`、`表层日照 / 尘埃 %`）联动动/植/菌三界生态位法则；
   - **严格单调的古生物时间轴与年代格式化**：`formatAgeMa()` 修复 100× 错标（`20 Ma → 2000 万年前`，`3800 Ma → 38 亿年前`），`getPathToEvoNode()` 按前置拓扑 + `ageMa` 降序排布确保全 23 条物种谱系严格单调推进；
   - **全部 3 场地质大灭绝由物理参数实时驱动 + 欠甲击穿 + 应急催化抢救**：
     - **大考 ① `大氧化毒潮`**：`O₂ %`（`1.4% → 6.0% → 16.0%`，基准护甲 `Lv.5`），`抗氧化酶系 → 过氧化物酶体 → 胞吞囊泡` 3 步防御链 + `O₂ ≥ 7.5%` 选择压硬门禁解锁 `有氧呼吸（内共生）` 实现彻底免疫并享最高 `+45%` ATP 增益；
     - **大考 ② `古生代全球大冰封`**：`globalTempC`（`+15.6°C → 0.0°C → -38.0°C → 0.0°C`，基准护甲 `Lv.22`），极地地衣（`fungi_lichen`）完全免疫严寒；
     - **大考 ③ `末日小行星撞击`**：`asteroidKm`（`38 万 → 0 km`）→ `dustPct`（`95% → 15% → 0%`，基准护甲 `Lv.38`），真菌腐木盛宴平衡至 `+6%`（满护甲 `+18%`）、深海 `-45%`、翼龙 `+35%`；
   - **欠甲穿透与应急抢救（`reserveDepleted`）**：护甲不足当阶基准时触发连续欠甲击穿倍率 `1 + underArmorRatio × 2.4`；血包归零（`≤ 0.5`）触发种群流失 `×2.4` + 非目标资源代谢僵直 `×0.50`，同时自动开放免耗前置原料的**红色应急催化抢救按钮**杜绝死锁；
   - **生物学与类群定制全覆盖**：3 阶 32 座地道器官（8 域 × 4 座）补全陆生节肢、两栖、蜥形、巨藻、极地地衣专属器官文案；移除不可达死词条 `snow_immune`（迁至 `fungi_lichen`）与 `arachnid` 误入集群昆虫问题。
2. **双轨数值架构：高分化蠕变 + 老建筑纵向演化 × 38 座新建筑横向接力**：
   - 粗放初阶建筑 **1.58–1.74 高蠕变**，中坚接力建筑 **1.28–1.48 且支持非对称原料蠕变**，扩容与分期工程 **1.06–1.24**；`workshop` 去除 `tools:2` 鸡生蛋依赖以保障 4★ 挑战（含 `no_manual_craft`）100% 可通关；
   - **精制品软库容 (`craftCaps`)**：8 种精制品接入合理软库容（基础 `220–420` 随工坊/熔炉/仓储成长），满仓自动停线不白烧上游原料；
   - **蒸汽机与印刷坊连续燃料守恒**：杜绝 0.51 煤白嫖 10 台蒸汽机 100% 功率，改为按 `min(1, coalAvail / coalNeed)` 连续比例折算输出；水车与蒸汽机械功率共同合法增幅高炉与印刷坊；
   - **23 物种零死修饰符与类群原生体验**：彻底清零 `spoilageMult` / `raidWarnMult` / `queueSpeedMult` 等死词条并接入全部真实倍率；真菌开局自动配 `枯木分解员: 1 / 农夫: 0`，新生儿在粮食非负时默认归闲置；植物/真菌与水栖 5 族拥有独立建筑/资源/岗位名称覆盖。
3. **5 大全期贯穿写实微策略支柱 + 实证科研联动（零剧透 & 零漏洞）**：
   - **支柱 ① 地形探索与勘探**：近郊 4 处 0 人直探 vs 远郊 6 处真人口探险；`copper_vein.lv3Tech` 修正为 `iron_smelting`；未探明地形前置建筑返回 `eta: -3`（显示 `🔒 未探明地形/海床`）；
   - **支柱 ② 固定专属仓容 + 通用仓库（m³）自由滑条**：收紧 `BASE_DEDICATED_CAPS`（约 `0.68×`）强化仓容滑条杠杆，严守 `∑ allocatedVol === totalBulkVol`；
   - **支柱 ③ 产业网完整度 × 三域生态脉搏**：新增 Era 2 早期 `矿渣路基` 闭环路线并内置 `slagReserve` / `ashReserve` 研发储备护栏（`slag_cement` 矿渣门槛调至 `38`），废料满溢扣减置于 `[0,100]` 截断之后彻底根除「100% 完整度 + 满溢」矛盾；`harsh_ecology` 严格仅放大生态毛消耗 `1.45×` 而不放大恢复；产业网完整度同步增幅精制、知识与商贸；
   - **支柱 ④ 实时波动市场 × 900s 商帮大订单 × 实体驻外建设**：`MARKET_SHIFTS` 全量零剧透门控并锁死跨风向低买高卖套利；市场买单先按剩余仓容截断再扣金且未探明铜/煤矿脉禁买；订单附带知识/铭典奖励；0 卫士/礁卫禁用快掠，可和平并入时自动隐藏买断按钮；
   - **支柱 ⑤ 三层制度 × 四大社会阶级**：重平衡全 5 项 Era 2+ 根本体制（通关耗时差距 `< 6%`）；修复 `taxRate = 0%` 在引擎/公式/UI 全链路保真；`resolve_event` 正确重置 `petitionCooldown = 180` 并在工匠让步时清 25% 矿渣 +10 水文；
   - **实证样本**：总馆藏封顶 **40 枚**（前 16 枚 `+45`、后 24 枚 `+20` 知识上限），满馆后清晰提示用于科技实证破壁。
4. **0–4★ 挑战闭环与 `lifetimeEmbers` 星火重置元成长**：
   - **严格挑战锁**：仅 Era 0 开局 `step === 0` 或 `prestige_reset` 入参可配置 0–4★ 挑战，推进首步后全轮锁定；`no_ember_prod` 首周目（`resets === 0`）计 `0★` 防白嫖；
   - **CRISPR 正 ROI 护航**：引入 `lifetimeEmbers`（按 `0.70 × lifetimeEmbers + 0.30 × embers` 折算余烬产量加成），玩家花余烬购买 CRISPR 不再被倒扣产量；重置人口按完整物种+类群 `housingCapMult` 归一化且无卫士重复计次，实测 23 物种首轮均获 `99–102` 余烬、二/三周目买 CRISPR 较囤余烬分别提速 **15.9% / 22.1%**。
5. **严格铁律**：2A 严格零剧透、水栖 5 族全字段（含标本、政体、日志、UI 控件）零干陆/明火禁用词、100% 经济与人口守恒、不计算离线收益（决策 `5`）、全量 22 项不变量测试与 23 物种（±7.8% 半宽、0s 饥荒）双验收通过。

---

## 二、四轨零冲突接口契约（`schemaVersion: "3.0.0"`）

- **唯一写入口**：`engine.dispatch(action)`
  - Era 0：`evo_click`, `evo_buy`, `evo_node`, `evo_awaken`, `skip_evolution`
  - 跨时代元成长：`buy_crispr`（Era 0 与 Era 1–3 均可调用）, `set_challenges`（仅 Era 0 `step === 0` 可调用，Era 1+ 锁定；新周目请随 `prestige_reset.challenges` 传入）
  - 采集与建造：`gather`, `build`, `queue_build`, `remove_queue`, `craft`, `set_job`
  - 科研与实证：`research`, `specimen_breakthrough`, `specimen_archive`
  - 支柱 ① 地形探索与勘探：`survey_explore`, `cancel_expedition`, `survey_expedition`, `toggle_node`, `upgrade_node`（支持 `targetLevel` 单级升级或直升两级）
  - 支柱 ② 仓容：`set_warehouse_alloc`（支持 `weight`、`reset: true` 与 `reset: 'even_non_waste'`）
  - 支柱 ③ 产业网：`set_process_route`
  - 支柱 ④ 商帮与驻外：`market_trade`, `accept_contract`, `deliver_contract`, `build_outpost`, `launch_raid`, `unify_polity`
  - 支柱 ⑤ 制度与阶级：`set_tax`, `set_regime`, `equip_charter`, `unequip_charter`, `trigger_decree`, `resolve_event`
  - 分期与重置：`invest_project`, `prestige_reset`（支持 `challenges` 字段预设下周目词条）
- **`Sim → Scene` (`getVisualSnapshot()`)**：
  - `schemaVersion, era, layer (由 DATA.ERAS[era] 权威映射), habitat, isAquatic, planetBiome, planetAffix, unlockedZones, zoneStages (0/1/2), zoneProgress, zoneEraStyle (严格按已建建筑计算，0 建筑 academy 恒为 1), buildingTiers, weather, season, dayProgress (由 civTime 驱动), wonderStages, eco (biomass/hydro/atmo), webIntegrity, activeEvents (请愿/法令/红区生态/废料满溢/市场风向)`（Era 0 附带 `evoBiomeId, evoPop, evoCarryingCap, evoOxygen, evoGlobalTempC, evoAsteroidKm, evoDustPct, evoSunlightPct, evoStage, evoTier, evoRealm, ageMa, kingdom`）
- **`Sim → Audio` (`drainAudioEvents()`)**：
  - 独立细分的结构化音效事件数组（`cataclysm_warning`, `cataclysm_peak`, `cataclysm_boom`, `reserve_depleted`, `bottleneck_hit`, `evo_buy`, `evo_awaken`, `era_advance`, `building_built`, `tech_researched`, `survey_discovered`, `survey_upgraded`, `outpost_built`, `raid_resolved`, `regime_changed`, `charter_resonance`, `decree_triggered`, `petition_triggered`, `contract_completed`, `project_stage`（每 25% 阶段触发）, `eco_alert`, `crispr_bought`, `prestige_reset`）。
- **`Sim → UI` (`getUISnapshot()`)**：
  - 经过严格零剧透状态机过滤后的全量只读视图，含完整产率/上限/精制软库容 `craftResources[].cap`/未探明地形 `eta: -3`/缺上限 `eta: -2`/40 枚标本馆藏上限字段/产业网三维度协同（精制/知识/商贸）/城邦 `canRaid` 与 `canBuyout` 互斥门控/订单 `rewardKnowledge`/0–4★ 挑战面板状态 `challenges` 与 `canToggleChallenges`（Era 0 附带紧急催化抢救标记 `clicks.*Rescue`）。
- **Era 4+ 扩展口**：`DATA.registerEraExtension(ext)` 支持完整注册 `resources`, `craftResources`, `jobs`, `zones`, `buildings`, `techs`, `surveyNodes`, `processSlots`, `stagedProjects`, `polities`, `regimes`, `charters`, `decrees`, `prestigeTiers`。

