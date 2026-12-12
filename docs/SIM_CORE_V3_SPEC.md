# 《星火》Sim Core V3 纯逻辑模拟架构规格书

> **版本**：`3.2.0`（分支 `feat/sim-core-v3`）  
> **职责边界**：0 DOM / 0 WebGL / 0 音频 / 0 `localStorage`，严禁修改旧渲染、Shader、CSS、音效及历史资产文件。

---

## 一、V3.2 核心架构升级总览

1. **硬科幻生物圈 Era 0 史前演化（行星物理遥测大考 × 连续公式 Debuff × 血包归零穿透 + `N / K` 四位一体 + 动态生态瓶）**：
   - **全部 3 场大灭绝大考全面去倒计时化，改由真实行星物理参数实时驱动状态迁移与连续公式惩罚**：
     - **大考 ① `大氧化毒潮`**：监测大气氧浓度 `O₂ %`（`1.4% → 6.0%` 异动监测 → `6.0% → 16.0%` 毒潮峰期）；公式 $\text{severity} = \text{clamp}((O_2 - 4.0) / 12.0,\ 0,\ 1)$ 随 `O₂ %` 连续加深代谢压制（`有氧呼吸` 反而将 `O₂ %` 转化为至高 `+45%` ATP 正增益）；
     - **大考 ② `全球大冰封`**：监测全球均温 `globalTempC`（`+15.6°C → 0.0°C` 降温预警 → `0.0°C → -38.0°C` 反照率失控冰封 → 火山 CO₂ 回温 `-38.0°C → 0.0°C` 解冻）；公式 $\text{severity} = \text{clamp}((4.0 - T) / 42.0,\ 0,\ 1)$ 连续作用于全局代谢与热能流失；
     - **大考 ③ `末日小行星撞击`**：监测轨道距地 `asteroidKm`（`38.0 → 0.0 万 km`，`< 10 万 km` 出现潮汐前兆扰动）→ 撞击瞬时扬起核冬天尘埃遮蔽 `dustPct`（`95% → 15%`，直接联动生态瓶表层日照 `sunlight` 暗化！）；公式 $\text{severity} = \text{clamp}((\text{dust} - 15.0) / 80.0,\ 0,\ 1)$ 连续驱动峰期惩罚（真菌腐木狂欢 `+40%`、深海 `-45%`、翼龙 `+35%`）；
   - **大考目标血包归零穿透惩罚（`reserveDepleted`）**：非免疫物种在峰期一旦目标被抽资源（`遗传物质 / ATP / 生物质`）跌至 `≤ 0.5`，立即触发血包归零红警：**种群流失率 `×2.4` 穿透直击 `pop`**（逼近 12% 瓶颈底线并面临失去爆发期风险），且**其余资源毛产率遭受 `×0.50` 代谢僵直**；玩家急点手动催化抬升储量 `> 0.5` 可瞬间止血脱险；
   - **活体种群 `N / K` 四位一体 & 三幕对称双硬闸门**：Verhulst S 型繁殖 × 5 阶生态带承载力 `K`、拥挤度 `occ = N/K` 直连生态瓶效率、4 处 `minPop` 硬门槛、大考 ①/② 双硬闸门彻底杜绝连环大考套娃；3 阶 32 座地道器官（8 域 × 4 座）、98 节点全覆盖 23 物种，且严守「真核细胞前 0 早熟分叉」与「Era 0 零跨时代数值残留」。
2. **双轨数值架构：高分化蠕变 + 老建筑纵向演化 × 38 座新建筑横向接力**：
   - 粗放初阶建筑采用 **1.58–1.74 高蠕变**，中坚接力建筑采用 **1.28–1.48 且支持同建筑内非对称原料蠕变**，扩容与分期工程采用 **1.06–1.24**；
   - 老建筑支持 4 种真实纵向演化（`evolutions[]`）：降蠕变破墙、建造成本换料、跨座数阈值追加新料、功能升维（如水车磨坊升级后兼供机械动力、民居加金库上限、采石坑析出副产）；
   - 知识（5 类互补建筑）与金币（5 条创收建筑网）全路径差异化，`采石工` 岗位随 `打制石骨工具` 解锁消除前期手点石料断崖。
3. **移除无感的「耐储干粮 (`rations`)」，确立 5 大全期贯穿写实微策略支柱 + 实证科研联动**：
   - **支柱 ① 地形探索与勘探（V3.2 深度主线闭环 A + B + C · 0 弹窗抉择）**：
     - **近郊直探（0 探险队）vs 远郊派真实闲置人口探险**：近郊 4 处（原生林滩 / 燧石露头 / **沃土河谷盆地** / 高岭黏土滩）免派人直接踏勘；远郊 6 处（铜脉 / 锡砂扇 / 古生物化石层 / 磁铁矿脉 / 深层煤田 / 石英硅砂带）须抽调真实闲置人口（`2 / 3 / 4` 人）探索，完成后自动归队（支持随时召回）；
     - **`Lv.0 (已探明·0产出) → Lv.1 (粗放高污) → Lv.2 (精采减污) → Lv.3 (绿色治污)` + 统筹直升两级**：刚探明地形固定为 `Lv.0`（0 产出、0 污染、不可派驻开采小队），必须投入初始开发资金建至 `Lv.1` 或 **⚡ 直升两级（`0→2` / `1→3`，享 92% 统筹折扣并可跳过 `Lv.1` 高污）**；升级逐步根治开采污染，绝不使用弹窗二选一；
     - **真实人口开采小队与前期轮换策略**：已开发地形（`Lv.1–3`）须派驻真实公民开采小队（`2 / 3 / 4` 人）严格守恒占用 `state.pop`；前期人手紧缺须在不同地形间动态切换小队，后期高人口自然实现全线兼顾；
     - **主线 A + B + C 深度耦合**：① **A（地形门控主城建筑 + 全局品级增益）**：9 座核心主城建筑须先探明对应地形蓝图方可建造（如探明 `沃土河谷盆地` 解锁 `引水灌渠` & `育林复育场`，探明 `黏土滩` 解锁 `焙烧窑炉`，探明 `化石层` 解锁 `观象台` 等），达 `Lv.2/3` 永久放大主城对应产线 `+16%~+42%`；② **B（产业网与治污闭环）**：`Lv.2/3` 稳定输出陶土/锡砂/硅砂/焦油并归零矿区污染；③ **C（商帮特产溢价 + 奇观基石 `-20%`）**：驻队开采高阶化石层/硅砂带推高商帮大单报酬 `+18%~+32%`，`燧石露头 / 铜脉 / 磁铁矿脉` 达 `Lv.2+` 直接减免对应时代奇观总造价 `-20%`！
   - **支柱 ② 固定专属仓容 + 通用仓库（m³）自由滑条分配**：专属粮仓仅扩 `foodCap`，通用仓库统一注入 `m³` 池按每物资 `0..10` 滑条零误差守恒分配（`∑ allocatedVol === totalBulkVol`）；
   - **支柱 ③ 产业网完整度 × 三域生态脉搏**：将草木灰 `ash`、矿渣 `slag`、焦油 `tar`、硅砂 `silica` 编织为闭环产业网，结算「产业网完整度（0–100%）」联动三域生态红利；
   - **支柱 ④ 动态商帮大订单 × 实体驻外建设（3A）**：3 个周边势力随动态供需事件刷新限时大宗订单，支持修建实体「驻外商馆」与「联合学社」配合战术快掠完成整合；
   - **支柱 ⑤ 三层文明制度（根本体制 + 可重组法典槽 & 法典共振 + 临时紧急法令）× 四大社会阶级**：统一替代旧版静态教义与扁平政体，涌现农耕劳工 / 工匠技师 / 商贾市民 / 学者工程师四大阶级与动态请愿事件；
   - **配套科研联动 · 实证样本催化**：4 大领域实证样本（地矿/生物/工程/社会），二选一用于「实验破壁」或「永久入馆」。
4. **ARPA 式 `1% / 10% / 25%` 分期工程**：3 座时代奇观与 3 项国家级可重复基建均支持随时分期投料推进。
5. **严格铁律**：2A 严格零剧透、水栖 5 族零明火/零干陆禁用词、100% 经济与人口守恒、不计算离线收益（决策 `5`）、完整 T1 临界星火重置与 CRISPR 元成长闭环。

---

## 二、四轨零冲突接口契约（`schemaVersion: "3.0.0"`）

- **唯一写入口**：`engine.dispatch(action)`
  - Era 0：`evo_click`, `evo_buy`, `evo_node`, `evo_awaken`, `skip_evolution`
  - 采集与建造：`gather`, `build`, `queue_build`, `remove_queue`, `craft`, `set_job`
  - 科研与实证：`research`, `specimen_breakthrough`, `specimen_archive`
  - 支柱 ① 地形探索与勘探：`survey_explore`, `cancel_expedition`, `survey_expedition`, `toggle_node`, `upgrade_node`（支持 `targetLevel` 单级升级或直升两级）
  - 支柱 ② 仓容：`set_warehouse_alloc`
  - 支柱 ③ 产业网：`set_process_route`
  - 支柱 ④ 商帮与驻外：`market_trade`, `accept_contract`, `deliver_contract`, `build_outpost`, `launch_raid`, `unify_polity`
  - 支柱 ⑤ 制度与阶级：`set_tax`, `set_regime`, `equip_charter`, `unequip_charter`, `trigger_decree`, `resolve_event`
  - 分期与重置：`invest_project`, `prestige_reset`, `buy_crispr`, `set_challenges`
- **`Sim → Scene` (`getVisualSnapshot()`)**：
  - `schemaVersion, era, habitat, planetBiome, planetAffix, layer, zoneStages (0/1/2), zoneProgress, zoneEraStyle, buildingTiers, weather, season, dayProgress, wonderStages, eco (biomass/hydro/atmo), webIntegrity, activeEvents`（Era 0 附带 `evoBiomeId, evoPop, evoCarryingCap, evoOxygen, evoGlobalTempC, evoDustPct, evoStage, evoTier, evoRealm, ageMa, kingdom`）
- **`Sim → Audio` (`drainAudioEvents()`)**：
  - 结构化增量音效事件数组（`cataclysm_warning`, `cataclysm_peak`, `cataclysm_boom`, `era_advance`, `evo_awaken`, `building_built`, `tech_researched`, `survey_discovered`, `charter_resonance`, `contract_completed`, `project_stage`, `eco_alert`, `prestige_reset` 等）。
- **`Sim → UI` (`getUISnapshot()`)**：
  - 经过严格零剧透状态机过滤后的全量只读视图，含完整透明产率/上限/专属与通用仓容/地形探索与开采小队占用/士气/生态/阶级/产业网 `breakdown` 与倒计时信息。
