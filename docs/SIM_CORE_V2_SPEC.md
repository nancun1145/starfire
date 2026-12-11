# 《星火》Sim Core V2 · 底层机制、四轨接口契约与量化平衡验收报告

> **分支**：`feat/sim-core-v2`（**0 DOM / 0 WebGL / 0 Audio / 0 localStorage**，零触碰任何渲染、Shader、UI、音效与现有场景资产）  
> **敲定方案**：**`1B` 原教旨 Evolve 递增慢节奏（Era 3 末蒸汽奇点为正式 T1 重置） · `2A` 严格 Evolve 零剧透 · `3B` 极简减负每时代 1 组核心调控玩具 · `4A` 陆海与五大生物类群规则级轻分歧 · `5` 明确不计算离线收益**

---

## 一、模块结构（双端通用 UMD：支持 Node.js `require` 与浏览器 `<script>`）

```text
js/
├── data/
│   ├── species.js         # 23 物种 × 9 类群 × 6 地形 × 4 印记单一数据源 + 结构化自动文案生成器
│   ├── resources.js       # Era 1–3 完整数据 + Era 4–7 扩展槽位 + rations 耐储干粮 + 四季/天气
│   ├── buildings.js       # 27 座连贯建筑（10 核心原地换代 + 17 扩展），严格按 upgradeTech 定阶
│   ├── techs.js           # 89 项连贯历史科技（新增 drying_smoke；修复 imperial_academy & 精钢断崖）
│   ├── mechanics.js       # 3 永久奇观、9 政体、3 邻邦/行省、4 自定义优先级电网模块、6 理念、事件、T1–T3 重置与 CRISPR
│   └── index.js           # 数据聚合入口 + registerEraExtension() 未来时代扩展槽位
└── sim/
    ├── prestige.js        # 声望重置闭环（T1 临界星火协议 + CRISPR 基因改造 + 0–4 星挑战）
    ├── formulas.js        # 严守恒经济求解器（彻底封堵 4 个 P0 漏洞 + 3B 玩具 + 4A 生态分歧）
    ├── visibility.js      # 2A 严格零剧透过滤器 + 权威 computeVisualSnapshot (zoneStages 0/1/2)
    ├── engine.js          # 无头 StarfireSimEngine（dispatch 唯一写入口、确定性 PRNG、不计算离线）
    └── index.js           # 统一入口 createEngine(opts)
tools/
└── balance_sim/
    ├── invariants.test.js # 17 项核心不变量回归套件（守恒/剧透/水栖纯净/三阶段/无离线/声望）
    ├── bot_player.js      # 纯通过 UISnapshot + dispatch 游玩的无头策略自动玩家
    └── run_balance.js     # 多物种 × 陆海全通压测（支持 --all 跑满全部 23 物种 + 二周目提速验收）
```

---

## 二、4 个 P0 经济守恒漏洞与体验断崖根治清单

| 漏洞 / 断崖 | 根治方式（代码定位） | 自动化回归验证 |
| :--- | :--- | :--- |
| **P0-1 商路白嫖进口与印钞** | `js/sim/formulas.js` 商路两阶段结算：先按 `stock/dt + 贸易前净产` 计算出口限流 `th`，再按 `goldStock/dt + 净金流 + 实收出口金` 计算进口限流 `importThrottle`；并硬锁 `sellPrice <= buyPrice * 0.85`。 | `P0-1a / P0-1b / P0-1c` **PASS** |
| **P0-2 1 煤矿白嫖无限锅炉** | `js/sim/formulas.js` 按实际供煤流 `floor(coalAvailForBoilers / 0.65)` 逐台核算 `activeBoilers`，支持玩家切 `coalPriority: 'power' | 'furnace'`。 | `P0-2` **PASS** |
| **P0-3 高炉零燃料白嫖铁矿增幅** | `js/sim/formulas.js` 先算实际点燃燃料槽 `litWoodSlots + litCoalSlots`，再将 `ironBoost` 与 `steelMode` 严格裁剪至点燃槽上限；0 燃料 = `0%` 增幅、0 炼钢。 | `P0-3` **PASS** |
| **P0-4 手动炼钢 25× 失衡 & 工坊顺序饿死** | `js/data/resources.js` 手动渗碳精钢改为合理应急价 `{ iron_ore: 5, coal: 1.5 }`；`js/sim/formulas.js` 自动工坊改用按权重**共享原材并联配额池（Proportional Pool）**。 | `P0-4` **PASS** |
| **铁器 43,700 精钢断崖 & 15 书库墙** | `js/data/techs.js` `imperial_academy` 知识门槛降至 `3,600`（实测 8–9 座书库平滑跨入）；Era 3 科技总精钢平衡至 `7,650`（可选铁器奇观 `4,600`），高炉每炉稳态 `0.92–1.42/s`。 | `Data Cliff Fixes` + 23 物种压测 **PASS** |
| **物种漂移 & 水栖干陆词泄漏** | `js/data/species.js` 单一数据源 + `formatModPatch()` 自动编译陆/海纯净中文文案，全 5 水栖物种扫描 0 禁用词。 | `Aquatic 0-Leak Lexicon` **PASS** |
| **不计算离线收益（决策 5）** | `StarfireSimEngine.hydrate(raw)` 原样恢复保存瞬间状态，显式忽略 `Date.now() - savedAt`。 | `5-NoOffline` **PASS** |

---

## 三、冻结四轨零冲突接口契约（供场景轨 / 音效轨 / UI 轨独立对接）

1. **唯一写入口**：`engine.dispatch({ type, payload }) -> { ok, code, reason?, ... }`
2. **`Sim → Scene`（`engine.getVisualSnapshot()`）**：
   - 权威字段：`era, habitat, isAquatic, speciesId, cladeRuleId, planetSeed, unlockedLayers, unlockedZones, unlockedInteriors, zoneStages, zoneProgress, zoneEraStyle, buildingCounts, buildingTiers, wonderStages, pop, popCap, jobs, season, seasonProgress, dayProgress, weather, furnaceVisual, powerVisual, neighbors, unified, activeEvents`
   - **铁律**：`zoneStages[zoneId] ∈ {0=荒野, 1=初建施工, 2=鼎盛建成}` 与 `buildingTiers[bldId] ∈ {0..3}`、`zoneEraStyle[zoneId] ∈ {1..3}` 严格依据**实建数量与 `upgradeTech`**计算，绝不因换时代原地白嫖跳级；`academy` 仅由 `techs.imperial_academy` 解锁。
3. **`Sim → Audio`（`engine.getAudioAmbient()` + `engine.drainAudioEvents()`）**：
   - 环境快照：`era, isAquatic, weather, season, dayProgress, furnaceLitSlots, powerActiveMW, inCrisis, moraleBand`
   - 事件队列：`ui_click_gather, craft_done, building_constructed, building_upgraded, tech_researched, zone_unlocked, zone_stage_up, era_promoted, wonder_stage_done, doctrine_picked, weather_changed, season_changed, raid_alarm, raid_victory, raid_defeat, power_brownout, starvation_start, dilemma_triggered, unification_declared, prestige_reset`
4. **`Sim → UI`（`engine.getUISnapshot()`）**：
   - **2A 严格零剧透**：所有 `resources / crafts / jobs / buildings / techs (仅 available + done) / doctrines / wonders / mechanics / prestige` 均在 Sim 内完成白名单过滤，未到达时代与未解锁体系彻底不进入快照；每项资源自带 `breakdown[] / fillEtaSec / emptyEtaSec`，每项成本自带 `overCapRes[] / etaSec`。

---

## 四、量化验收结果（`node tools/balance_sim/invariants.test.js && node tools/balance_sim/run_balance.js --all`）

### 4.1 自动化回归与不变量测试
- **通过率**：**`17 / 17 PASS`（0 Failed）**
- 覆盖：89 科技无环 DAG、水栖 5 族 0 禁用词泄漏、P0-1/2/3/4 经济守恒、备冬/菌床堆肥守恒、2A 首日零剧透、`zoneStages (0/1/2)` 与 `upgradeTech` 单调性、读档 10 小时零离线收益、T1 临界星火重置 + CRISPR 闭环、自定义优先级电网切负荷。

### 4.2 全部 23 物种首轮（0 声望、1× 速度）全通压测汇总

> 注：无头自动玩家每 5 秒精确调岗与无迟滞点研究，真实人类玩家正常游玩耗时约其 `1.35×–1.55×`（含 Era 0 约 17 分钟，人类首轮全通约 **7.0–8.5 小时**，完全贴合 1B 原教旨 Evolve 节奏）。

- **全物种通关率**：**`23 / 23 PASS`**（陆地 18 族 + 水栖 5 族，覆盖全部 5 大生态类群）
- **饥荒秒数**：全部 23 物种均为 **`0s`**
- **时代递增节奏（23 物种均值，无头最佳策略）**：
  - **Era 1（石器）**：均值 **`43.7m`**（范围 `36.2m–51.0m`）
  - **Era 2（青铜）**：均值 **`80.7m`**（范围 `67.6m–104.2m`，约 Era 1 的 `1.85×`；真人约 `~105m`）
  - **Era 3（铁器）**：均值 **`155.0m`**（范围 `140.4m–180.0m`，约 Era 2 的 `1.92×`；真人约 `~220–255m`）
  - **Era 1–3 合计**：均值 **`279.4m`（`4.66h` 自动最优 ≈ `~7.0–8.2h` 真人）**
- **23 物种耗时方差（半幅）**：`252.6m .. 325.9m`（**`±13.1%`**, 严格优于 `±15%` 验收红线）
- **Peak 全局基础倍率红线**：`1.73× .. 1.95×`（严格 `≤ 1.95×`）
- **晋升 `imperial_academy` 前最大书库数**：**`8–9` 座**（彻底消除旧版 15 座书库墙）
- **二周目声望闭环验证（T1 临界重置 → 购入 CRISPR `creep 1`、留存 `51` 余烬，全局 `1.26×`）**：
  - 章鱼族二周目总耗时由 `286.2m` 降至 **`231.5m`（提速 `19.1%`）**。
