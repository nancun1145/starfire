# 《星火》Sim Core V3 纯逻辑模拟架构规格书

> **版本**：`3.3.0`（分支 `feat/sim-core-v3`）  
> **职责边界**：0 DOM / 0 WebGL / 0 音频 / 0 `localStorage`，严禁修改旧渲染、Shader、CSS、音效及历史资产文件。

---

## 一、V3.3 核心架构与 QA 闭环升级总览

1. **硬科幻生物圈 Era 0 史前演化（内轴 `N / K` 承载力 × 外轴 3 项行星物理遥测大考 + 血包归零穿透 + 二周目 Era 0 CRISPR）**：
   - **彻底正交的内/外双轴设计**：内轴唯一负责活体种群 `N / K` 增长、生境拥挤过载（`>90%` 扣 `crowdingMult`）、4 处 `minPop` 硬门槛与 5 阶生态带拓殖；外轴彻底剔除冗余的化学汤/竞争者/腐殖质背景条，仅保留与三场大考 100% 同源的 3 项行星物理遥测（`大气氧 O₂ %`、`全球均温 °C`、`表层日照 / 尘埃 %`）联动动/植/菌三界生态位法则；
   - **全部 3 场大灭绝大考全面去倒计时化，改由真实行星物理参数实时驱动状态迁移与连续公式惩罚**：
     - **大考 ① `大氧化毒潮`**：监测大气氧浓度 `O₂ %`（`1.4% → 6.0%` 异动监测 `70s` → `6.0% → 16.0%` 毒潮峰期 `60s`，峰期基准护甲 `Lv.5`）；公式 $\text{severity} = \text{clamp}((O_2 - 4.0) / 12.0,\ 0,\ 1)$ 随 `O₂ %` 连续加深代谢压制；在 `真核细胞` 与 `有氧呼吸（内共生）` 间串联 3 步过渡防御链（`抗氧化酶系` 缓毒减伤 → `过氧化物酶体与核膜加固` 护甲 `+3`/遗传上限 `+18%` → `胞吞囊泡与内吞膜系` 开启内共生前置），且 `有氧呼吸（内共生）` 严设 **大气氧选择压硬门禁 `O₂ ≥ 7.5%`**，解锁后进入 **完全免疫**（0 压制、0 抽血、种群照常繁衍、横幅红翻绿并享至高 `+45%` ATP 增益）；
     - **大考 ② `全球大冰封`**：监测全球均温 `globalTempC`（`+15.6°C → 0.0°C` 降温预警 → `0.0°C → -38.0°C` 反照率失控冰封 → 火山 CO₂ 回温 `-38.0°C → 0.0°C` 解冻，基准护甲 `Lv.22`）；公式 $\text{severity} = \text{clamp}((4.0 - T) / 42.0,\ 0,\ 1)$ 连续作用于全局代谢与热能流失；
     - **大考 ③ `末日小行星撞击`**：监测轨道距地 `asteroidKm`（`38.0 → 0.0 万 km`，`< 10 万 km` 出现潮汐前兆扰动）→ 撞击瞬时扬起核冬天尘埃遮蔽 `dustPct`（`95% → 15%` 并在爆发期沉降至 `0%`，直接联动表层日照 `sunlight` 暗化，基准护甲 `Lv.38`）；公式 $\text{severity} = \text{clamp}((\text{dust} - 15.0) / 80.0,\ 0,\ 1)$ 连续驱动峰期惩罚（真菌腐木狂欢 `+40%`、深海 `-45%`、翼龙 `+35%`）；
   - **大考目标血包归零穿透惩罚（`reserveDepleted`）与种群回落重钳**：非免疫物种在峰期一旦目标被抽资源跌至 `≤ 0.5`，触发血包归零红警（种群流失 `×2.4`、其余资源毛产率 `×0.50`）；人口萎缩导致 `popCapMult` 下降时即时重钳资源上限；
   - **三幕对称双硬闸门 & 二周目 Era 0 CRISPR 商店**：大考 ①/② 双硬闸门杜绝连环大考套娃；3 阶 32 座地道器官（8 域 × 4 座，海洋 Tier 3 按软体/节肢/鲸类细分命名）、101 节点全覆盖 23 物种；二周目起在 Era 0 即开放 `buy_crispr`，玩家可当场购买 `快速演化编码`；严守「真核细胞前 0 早熟分叉」与「Era 0 零跨时代数值残留」。
2. **双轨数值架构：高分化蠕变 + 老建筑纵向演化 × 38 座新建筑横向接力**：
   - 粗放初阶建筑采用 **1.58–1.74 高蠕变**，中坚接力建筑采用 **1.28–1.48 且支持同建筑内非对称原料蠕变**，扩容与分期工程采用 **1.06–1.24**；
   - 老建筑支持 4 种真实纵向演化（`evolutions[]`）：降蠕变破墙、建造成本换料（如 `iron_warehouse` 与 `treasury_bank` 在 `iron_warehouse_tech` 期仅用熟铁/青铜，不提前依赖尚未解锁的精钢）、跨座数阈值追加新料、功能升维；
   - **独立文明历法 `civTime`**：Era 0 耗时不再污染 Era 1 历法，觉醒进入 Era 1 必从「第 1 年 春 · 第 1 天」起算；
   - **蒸汽机实战定位（P2-3）**：单座消耗煤 `0.75/s`，提供 `7.5` 机械功率并直接增幅高炉炼铁/炼钢与印刷坊科研 `+18%/座`；
   - 知识（5 类互补建筑）与金币（5 条创收建筑网）全路径差异化，`采石工` 岗位随 `打制石骨工具` 解锁。
3. **移除无感的「耐储干粮 (`rations`)」，确立 5 大全期贯穿写实微策略支柱 + 实证科研联动**：
   - **支柱 ① 地形探索与勘探（V3.3 深度主线闭环 A + B + C · 0 弹窗抉择）**：
     - **近郊直探（0 探险队）vs 远郊派真实闲置人口探险**：近郊 4 处（原生林滩 `crewReq=1` / 燧石露头 / 沃土河谷盆地 / 高岭黏土滩）免派人直探；远郊 6 处（铜脉 / 锡砂扇 / 古生物化石层 / 磁铁矿脉 / 深层煤田 `lv3Tech: steam_power` / 石英硅砂带）须抽调真实闲置人口探索，完成后自动归队；
     - **`Lv.0 (已探明·0产出) → Lv.1 (粗放高污) → Lv.2 (精采减污) → Lv.3 (绿色治污)` + 单调统筹直升两级**：刚探明固定为 `Lv.0`，支持投入开发至 `Lv.1` 或 **⚡ 直升两级（严格保证单项耗材不低于单升一级，绝无反向倒挂）**；
     - **真实人口开采小队与主城队列地形门控**：`build` 与 `queue_build` 均严检 `reqSurveyNode`；已开发地形须派驻真实公民小队；达 `Lv.2/3` 解锁主城品级增益、奇观 `-20%` 造价与商帮特产溢价。
   - **支柱 ② 固定专属仓容 + 通用仓库（m³）自由滑条分配**：专属粮仓仅扩 `foodCap`，通用仓库统一注入 `m³` 池（默认权重废料 `ash/slag/tar` 归 `0`，支持 `reset: 'even_non_waste'` 一键均分非废料），按每物资 `0..10` 滑条零误差守恒分配（`∑ allocatedVol === totalBulkVol`），调低权重或征储令到期时即时截断超限库存；`estimateEtaSeconds` 对 `cost > cap` 返回 `-2`（UI 标红 `🔒 缺上限`）；
   - **支柱 ③ 产业网完整度 × 三域生态脉搏 × 废料满溢惩罚**：将草木灰 `ash`（含 `optical_glass` 28 灰门槛与预留槽）、矿渣 `slag`、焦油 `tar`、硅砂 `silica` 编织为闭环产业网；任一废料堆积 `>75%` 上限将触发 `wasteOverflow` 扣减完整度与对应生态，促使玩家主动闭环或建造洗涤/沉降净化站；
   - **支柱 ④ 动态商帮大订单（300s 有效期）× 实体驻外建设（3A）**：3 个周边势力随动态供需事件刷新限时大宗订单，支持修建实体「驻外商馆」与「联合学社」配合战术快掠完成整合（影响力满 100% 但未研 `corridor_hegemony` 时清晰显示解锁提示 `unifyLockHint`）；
   - **支柱 ⑤ 三层文明制度（根本体制 + 可重组法典槽 & 零剧透共振线索 + 临时紧急法令）× 四大社会阶级**：统一替代旧版静态教义与扁平政体，涌现农耕劳工 / 工匠技师 / 商贾市民 / 学者工程师四大阶级与可观测压力条（满意 `<55%` 且话语 `≥16%` 时蓄压触发真实联名请愿）；
   - **配套科研联动 · 实证样本催化**：4 大领域实证样本（地矿/生物/工程/社会），二选一用于「实验破壁」或「永久入馆」。
4. **ARPA 式 `1% / 10% / 25%` 分期工程**：3 座时代奇观与 3 项国家级可重复基建均支持随时分期投料推进。
5. **严格铁律**：2A 严格零剧透、水栖 5 族全字段（含建筑/科技描述、明细账 `breakdown`、工艺、生态、商帮、制度、工程、海洋器官）零干陆/明火禁用词、100% 经济与人口守恒、不计算离线收益（决策 `5`）、完整 T1 临界星火重置与 CRISPR 元成长闭环。

---

## 二、四轨零冲突接口契约（`schemaVersion: "3.0.0"`）

- **唯一写入口**：`engine.dispatch(action)`
  - Era 0：`evo_click`, `evo_buy`, `evo_node`, `evo_awaken`, `skip_evolution`
  - 跨时代元成长：`buy_crispr`, `set_challenges`（Era 0 与 Era 1–3 均可调用）
  - 采集与建造：`gather`, `build`, `queue_build`, `remove_queue`, `craft`, `set_job`
  - 科研与实证：`research`, `specimen_breakthrough`, `specimen_archive`
  - 支柱 ① 地形探索与勘探：`survey_explore`, `cancel_expedition`, `survey_expedition`, `toggle_node`, `upgrade_node`（支持 `targetLevel` 单级升级或直升两级）
  - 支柱 ② 仓容：`set_warehouse_alloc`（支持 `weight`、`reset: true` 与 `reset: 'even_non_waste'`）
  - 支柱 ③ 产业网：`set_process_route`
  - 支柱 ④ 商帮与驻外：`market_trade`, `accept_contract`, `deliver_contract`, `build_outpost`, `launch_raid`, `unify_polity`
  - 支柱 ⑤ 制度与阶级：`set_tax`, `set_regime`, `equip_charter`, `unequip_charter`, `trigger_decree`, `resolve_event`
  - 分期与重置：`invest_project`, `prestige_reset`
- **`Sim → Scene` (`getVisualSnapshot()`)**：
  - `schemaVersion, era, habitat, planetBiome, planetAffix, layer, zoneStages (0/1/2), zoneProgress, zoneEraStyle, buildingTiers, weather, season, dayProgress, wonderStages, eco (biomass/hydro/atmo), webIntegrity, activeEvents`（Era 0 附带 `evoBiomeId, evoPop, evoCarryingCap, evoOxygen, evoGlobalTempC, evoDustPct, evoStage, evoTier, evoRealm, ageMa, kingdom`）
- **`Sim → Audio` (`drainAudioEvents()`)**：
  - 结构化增量音效事件数组（`cataclysm_warning`, `cataclysm_peak`, `cataclysm_boom`, `era_advance`, `evo_awaken`, `building_built`, `tech_researched`, `survey_discovered`, `charter_resonance`, `contract_completed`, `project_stage`, `eco_alert`, `prestige_reset` 等）。
- **`Sim → UI` (`getUISnapshot()`)**：
  - 经过严格零剧透状态机过滤后的全量只读视图，含完整透明产率/上限/专属与通用仓容/缺上限 `eta: -2`/地形探索与开采小队占用/士气/生态/废料满溢告警/阶级请愿压力/零剧透法典共振线索/产业网 `breakdown` 与倒计时信息（Era 0 在二周目起同步暴露 `prestigeVisible` 与 `crisprShop`）。
