# 《星火》Sim Core V3 纯逻辑模拟架构规格书

> **版本**：`3.0.0`（分支 `feat/sim-core-v3`）  
> **职责边界**：0 DOM / 0 WebGL / 0 音频 / 0 `localStorage`，严禁修改旧渲染、Shader、CSS、音效及历史资产文件。

---

## 一、V3 核心架构升级总览

1. **完整 Era 0 史前演化开局 + 星球地质词缀**：
   - 游戏从原始化学汤出发，初期所有细胞沿**统一的线性细胞演化里程碑**推进（`RNA → DNA → 真核细胞形成 → 有性繁殖与线粒体共生`），进入生物界起再展开真正的进化树分叉（`生物界 → 陆/海生态介质 → 纲属体构 → 神经觉醒`），自然演化出 23 个物种之一，并生成本次母星的**生态群系 + 地质矿脉词缀**。
   - **史前隔离**：Era 0 初期无分叉且不向 Era 1–3 附加任何跨时代数值加成，文明期生物特质 100% 取决于最终觉醒物种（及其落脚群系与星球地质词缀）。
   - 同时保留直入接口（`skipEvolution`）用于自动化压测与二周目加速测试。
2. **双轨数值架构：高分化蠕变 + 老建筑纵向演化 × 38 座新建筑横向接力**：
   - 取消旧版“27 座建筑换 3 套皮 + 温吞 1.24–1.38 单一蠕变”；
   - 粗放初阶建筑采用 **1.58–1.74 高蠕变**，中坚接力建筑采用 **1.28–1.48 且支持同建筑内非对称原料蠕变**，扩容与分期工程采用 **1.06–1.24**；
   - 老建筑支持 4 种真实纵向演化（`evolutions[]`）：**降蠕变系数破墙**、**建造成本换料**、**跨座数阈值追加新料**、**功能升维**（如水车磨坊升级后兼供机械动力、民居加户籍金库上限、采石坑析出副产）；
   - 彻底扩充知识（5 类互补建筑：学社/档案馆/书院/观象台/印刷坊）与金币（5 条创收建筑网：易物栈/票号/货港/剧场文旅/工艺品作坊）。
3. **移除无感的「耐储干粮 (`rations`)」，确立 5 大全期贯穿原创微策略支柱 + 实证科研联动**：
   - **支柱 ① 地貌勘探 × 精采/粗放开发**：随勘探与深探发现真实地貌节点，有限开发营位随时切换节点及「粗放主产 / 精采副产」模式；
   - **支柱 ② 物理仓容池（m³）× 战略配额盘**：仓储建筑统一注入全国物理仓容池（物料带真实密度 `vol`），支持一键「均衡 / 基建攻坚 / 订单冲刺 / 过冬安全」战略倾斜及单品钉选；
   - **支柱 ③ 产业网完整度 × 三域生态脉搏**：将主产物、副产物与废料（草木灰 `ash`、矿渣 `slag`、木/煤焦油 `tar`、硅砂 `silica`）编织为闭环产业网，实时结算「产业网完整度（0–100%）」驱动全网协同增效与实证样本产出，联动地表肥力 / 流域水文 / 大气清晰度三域生态红利与透支策略；
   - **支柱 ④ 动态商帮大订单 × 走廊驻留博弈**：3 个周边势力随动态供需事件刷新限时大宗订单，支持派驻商队/使团/驻军持续控盘，保留透明胜率可控风险的战术突袭；
   - **支柱 ⑤ 三层文明制度（根本体制 + 可重组分域法典槽 & 法典共振 + 临时紧急法令）× 四大社会阶级**：正式统一替代旧版静态教义与扁平政体；Era 2 起自动按经济结构涌现农耕劳工 / 工匠技师 / 商贾市民 / 学者工程师四大阶级，以「话语权 × 满意度」驱动阶级黄金红利与真实动态阶级请愿事件；
   - **配套科研联动 · 实证样本催化**：4 大领域实证样本（地矿/生物/工程/社会），二选一用于「实验破壁（直减当前科技 25% 知识门槛并注入进度）」或「永久入馆（扩知识上限与学者效率）」。
4. **ARPA 式 `1% / 10% / 25%` 分期工程**：
   - 3 座时代奇观与 3 项国家级可重复基建（大典编纂 / 运河关税局 / 文明丰碑）均支持随时分期投料推进。
5. **严格铁律**：
   - **2A 严格零剧透**（Era 0 不泄漏 Era 1+；Era 1 不泄漏 Era 2+ 与未分化阶级）；
   - **水栖物理纯度**（5 个水栖物种零明火/零干陆禁用词，以热泉压差、洋流涡轮与沉降矿化对称映射）；
   - **严格经济守恒**（0 白嫖、0 负库存、0 无限印钞）；
   - **不计算离线收益**（用户锁定决策 `5`）；
   - **1B 完整 T1 重置与 CRISPR 元成长闭环**（Era 3 末触发临界星火重置，二周目实测显著提速）。

---

## 二、四轨零冲突接口契约（`schemaVersion: "3.0.0"`）

- **唯一写入口**：`engine.dispatch(action)`
  - Era 0：`evo_click`, `evo_buy`, `evo_choose_branch`, `evo_awaken`, `skip_evolution`
  - 采集与建造：`gather`, `build`, `queue_build`, `remove_queue`, `craft`, `set_job`, `auto_balance_jobs`
  - 科研与实证：`research`, `specimen_breakthrough`, `specimen_archive`
  - 支柱 ① 地貌：`survey_expedition`, `toggle_node`, `set_node_mode`
  - 支柱 ② 仓容：`set_storage_preset`, `toggle_pin_resource`
  - 支柱 ③ 产业网：`set_process_route`
  - 支柱 ④ 商帮走廊：`market_trade`, `accept_contract`, `deliver_contract`, `set_corridor_posture`, `launch_raid`, `unify_polity`
  - 支柱 ⑤ 制度与阶级：`set_tax`, `set_regime`, `equip_charter`, `unequip_charter`, `trigger_decree`, `resolve_event`
  - 分期与重置：`invest_project`, `prestige_reset`, `buy_crispr`, `set_challenges`
- **`Sim → Scene` (`getVisualSnapshot()`)**：
  - `schemaVersion, era, habitat, planetBiome, planetAffix, layer, zoneStages (0/1/2), zoneProgress, zoneEraStyle, buildingTiers, weather, season, dayProgress, wonderStages, eco (biomass/hydro/atmo), webIntegrity, activeEvents`
- **`Sim → Audio` (`drainAudioEvents()`)**：
  - 结构化增量音效事件数组（`era_advance`, `evo_awaken`, `building_built`, `building_evolved`, `tech_researched`, `charter_resonance`, `contract_completed`, `project_stage`, `eco_alert`, `prestige_reset` 等）。
- **`Sim → UI` (`getUISnapshot()`)**：
  - 经过严格零剧透状态机过滤后的全量只读视图，含完整透明产率/上限/士气/生态/阶级/产业网 `breakdown` 与倒计时信息。
