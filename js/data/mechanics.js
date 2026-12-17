// 星火 Sim Core V3 · 五大全期贯穿微策略支柱 + ARPA式分期工程 + 星火重置与CRISPR元成长
// 0 DOM / 0 WebGL / 0 外部依赖
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.STARFIRE_V3 = root.STARFIRE_V3 || {};
    root.STARFIRE_V3.mechanics = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  // =========================================================================
  // 支柱 ① 地形探索与勘探（近郊直探 vs 远郊派员探险 · Lv.0待开发(0产出) → Lv.1粗放高污 → Lv.2精采减污 → Lv.3绿色治污 · 支持直升两级）
  // 与主线深度闭环：A(地形解锁主城建筑 + 全球品级增益) + B(产业网副产与治污闭环) + C(商帮奇珍特产溢价 + 奇观基石 -20% 折扣)
  // =========================================================================
  const SURVEY_NODES = [
    // ---------- 近郊地形（zoneType: 'near'，exploreCrew: 0，无需探险队可直接踏勘） ----------
    {
      id: 'alluvial_grove', era: 1, initial: true, depth: 0,
      zoneType: 'near', exploreCrew: 0, exploreSec: 0, crewReq: 1,
      name: '河畔原生林滩', oceanName: '浅礁原生藻带',
      desc: '开局已探明（Lv.0 待开发，0产出）：投入首笔基建后方能派驻 1 人开采小队；升至 Lv.2/3 后治理耗肥并永久抬升主城木材产出！',
      oceanDesc: '开局已探明（Lv.0 待开发，0产出）：投入首笔基建后方能派驻 1 人采礁小队；升至 Lv.2/3 后保育藻床并永久抬升主城巨藻产出！',
      lv1Cost: { lumber: 24, stone: 14 },
      lv1Yield: { lumber: 1.45, food: 0.90 },
      lv2Tech: 'pottery_kiln', lv2Cost: { lumber: 70, stone: 50, tools: 4 },
      lv2Yield: { lumber: 2.15, food: 1.30, clay: 0.48 },
      lv2Specimen: { id: 'bio', rate: 0.016 },
      lv3Tech: 'irrigation_canal', lv3Cost: { gold: 300, pottery_brick: 16, bronze: 6, tools: 8 },
      lv3Yield: { lumber: 3.15, food: 1.85, clay: 0.78 },
      lv3Specimen: { id: 'bio', rate: 0.028 },
      ecoImpact: { 1: { biomass: -0.14 }, 2: { biomass: -0.04 }, 3: { biomass: 0.08 } },
      unlocksBuildings: [],
      gradeBonus: { category: 'lumber', lv2Pct: 18, lv3Pct: 38, label: '主城林木产出', oceanLabel: '主城巨藻产出' }
    },
    {
      id: 'flint_outcrop', era: 1, initial: false, depth: 1, unlockTech: 'stone_tools',
      zoneType: 'near', exploreCrew: 0, exploreSec: 10, crewReq: 2,
      name: '燧石与黑曜石露头', oceanName: '玄武黑曜岩脊',
      desc: '近郊直探地形（免探险队）：投资开发后高产石料与陶土；达 Lv.2+ 成为巨石天象奇观基石（造价 -20%）并全局放大主城采石！',
      oceanDesc: '近海直探地形（免探险队）：投资开发后高产礁石与硅泥；达 Lv.2+ 成为巨礁潮汐奇观基石（造价 -20%）并全局放大主城采礁！',
      lv1Cost: { lumber: 28, stone: 18 },
      lv1Yield: { stone: 1.85 },
      lv2Tech: 'quarrying', lv2Cost: { lumber: 65, stone: 55, tools: 4 },
      lv2Yield: { stone: 2.60, clay: 0.62 },
      lv2Specimen: { id: 'geo', rate: 0.018 },
      lv3Tech: 'deep_quarry', lv3Cost: { gold: 320, pottery_brick: 18, bronze: 6, lumber: 110 },
      lv3Yield: { stone: 3.85, clay: 0.96 },
      lv3Specimen: { id: 'geo', rate: 0.030 },
      ecoImpact: { 1: { hydro: -0.14 }, 2: { hydro: -0.04 }, 3: { hydro: 0.04 } },
      unlocksBuildings: [],
      gradeBonus: { category: 'stone', lv2Pct: 18, lv3Pct: 38, label: '主城采石产出', oceanLabel: '主城采礁产出' },
      wonderDiscountId: 'wonder_stone'
    },
    {
      id: 'fertile_river_valley', era: 1, initial: false, depth: 1, unlockTech: 'farming',
      zoneType: 'near', exploreCrew: 0, exploreSec: 12, crewReq: 2,
      name: '沃土河谷盆地', oceanName: '暖流肥沃海盆',
      desc: '近郊直探地形（免探险队）：探明即解锁主城「引水灌渠」与「育林复育场」；升至 Lv.2/3 后转入生态精耕并大幅放大主城食源！',
      oceanDesc: '近海直探地形（免探险队）：探明即解锁「涌升导流渠」与「巨藻保育床」；升至 Lv.2/3 后反哺海藻床并大幅放大全域藻源！',
      lv1Cost: { lumber: 32, stone: 20 },
      lv1Yield: { food: 2.20, lumber: 0.55 },
      lv2Tech: 'pottery_kiln', lv2Cost: { lumber: 75, stone: 55, tools: 4 },
      lv2Yield: { food: 3.10, lumber: 0.88, clay: 0.36 },
      lv2Specimen: { id: 'bio', rate: 0.018 },
      lv3Tech: 'irrigation_canal', lv3Cost: { gold: 310, pottery_brick: 16, bronze: 6, lumber: 100 },
      lv3Yield: { food: 4.45, lumber: 1.35, clay: 0.58 },
      lv3Specimen: { id: 'bio', rate: 0.032 },
      ecoImpact: { 1: { biomass: -0.16, hydro: -0.08 }, 2: { biomass: 0.04, hydro: 0.02 }, 3: { biomass: 0.14, hydro: 0.10 } },
      unlocksBuildings: ['irrigation', 'forest_nursery'],
      gradeBonus: { category: 'food', lv2Pct: 18, lv3Pct: 38, label: '主城食源产出', oceanLabel: '主城藻源产出' }
    },
    {
      id: 'clay_shoal', era: 1, initial: false, depth: 1, unlockTech: 'quarrying',
      zoneType: 'near', exploreCrew: 0, exploreSec: 12, crewReq: 2,
      name: '冲积高岭黏土滩', oceanName: '深海硅泥冲积盆',
      desc: '近郊直探地形（免探险队）：探明即解锁主城「焙烧窑炉」；开发后高产陶土与毛皮，升级后消除采泥浊水污染并联动实证与全局科研！',
      oceanDesc: '近海直探地形（免探险队）：探明即解锁「热泉沉积腔」；开发后高产硅泥与深海皮质，升级后消除沉降浑浊并联动实证与全局科研！',
      lv1Cost: { lumber: 34, stone: 26 },
      lv1Yield: { clay: 1.40, furs: 0.45 },
      lv2Tech: 'pottery_kiln', lv2Cost: { lumber: 80, stone: 60, tools: 5 },
      lv2Yield: { clay: 2.10, stone: 0.68, furs: 0.68 },
      lv2Specimen: { id: 'geo', rate: 0.018 },
      lv3Tech: 'deep_quarry', lv3Cost: { gold: 360, pottery_brick: 20, bronze: 8 },
      lv3Yield: { clay: 3.15, stone: 1.08, furs: 0.92 },
      lv3Specimen: { id: 'geo', rate: 0.030 },
      ecoImpact: { 1: { hydro: -0.16 }, 2: { hydro: -0.05 }, 3: { hydro: 0.02 } },
      unlocksBuildings: ['kiln']
    },

    // ---------- 远郊地层（zoneType: 'far'，须派真实闲置人口组成探险队探索，完成后归队） ----------
    {
      id: 'copper_vein', era: 1, initial: false, depth: 1, unlockTech: 'copper_mining',
      zoneType: 'far', exploreCrew: 2, exploreSec: 16, crewReq: 3,
      name: '浅层孔雀石铜脉', oceanName: '黑烟囱红铜喷口',
      desc: '远郊矿脉（需派 2 人探险队）：探明即解锁主城「铜锡矿井」；Lv.2+ 享青铜奇观造价 -20%、全局采矿增产并治理尾矿水污！',
      oceanDesc: '深海远域喷口（需派 2 人探险队）：探明即解锁「热泉矿井」；Lv.2+ 享青铜奇观造价 -20%、全局热泉采矿增产并净化尾排！',
      lv1Cost: { lumber: 65, stone: 55, tools: 4 },
      lv1Yield: { copper: 1.60, stone: 0.72 },
      lv2Tech: 'bronze_smelting', lv2Cost: { gold: 210, lumber: 105, pottery_brick: 12, tools: 6 },
      lv2Yield: { copper: 2.35, tin: 0.55, clay: 0.45 },
      lv2Specimen: { id: 'geo', rate: 0.022 },
      lv3Tech: 'iron_smelting', lv3Cost: { gold: 520, pottery_brick: 24, iron: 10, lumber: 160 },
      lv3Yield: { copper: 3.60, tin: 0.98, stone: 1.05 },
      lv3Specimen: { id: 'geo', rate: 0.036 },
      ecoImpact: { 1: { hydro: -0.22 }, 2: { hydro: -0.08 }, 3: { hydro: 0.0 } },
      unlocksBuildings: ['metal_mine'],
      gradeBonus: { category: 'ore', lv2Pct: 18, lv3Pct: 38, label: '主城金属采矿', oceanLabel: '主城热泉采矿' },
      wonderDiscountId: 'wonder_bronze'
    },
    {
      id: 'tin_placer', era: 2, initial: false, depth: 2, unlockTech: 'tin_prospecting',
      zoneType: 'far', exploreCrew: 3, exploreSec: 18, crewReq: 3,
      name: '古河冲积锡砂扇', oceanName: '洋流重砂沉积扇',
      desc: '远郊矿脉（需派 3 人探险队）：探明即解锁主城「青铜坩埚炉」；Lv.2/3 析出硅砂、全局放大冶金产率并消除洗砂泥污！',
      oceanDesc: '远海沉积扇（需派 3 人探险队）：探明即解锁「高压青铜舱」；Lv.2/3 析出晶砂、全局放大高压熔析效率并净化沉降！',
      lv1Cost: { gold: 120, lumber: 85, pottery_brick: 8, tools: 5 },
      lv1Yield: { tin: 1.40, copper: 0.68 },
      lv2Tech: 'bronze_smelting', lv2Cost: { gold: 260, pottery_brick: 16, tools: 8, lumber: 120 },
      lv2Yield: { tin: 2.10, copper: 0.98, silica: 0.42 },
      lv2Specimen: { id: 'geo', rate: 0.024 },
      lv3Tech: 'silica_sifting', lv3Cost: { gold: 580, pottery_brick: 26, iron: 12, bronze: 10 },
      lv3Yield: { tin: 3.20, copper: 1.48, silica: 0.88 },
      lv3Specimen: { id: 'geo', rate: 0.038 },
      ecoImpact: { 1: { hydro: -0.24 }, 2: { hydro: -0.08 }, 3: { hydro: 0.0 } },
      unlocksBuildings: ['bronze_smelter'],
      gradeBonus: { category: 'smelt', lv2Pct: 16, lv3Pct: 35, label: '主城冶金效率', oceanLabel: '主城高压熔析效率' }
    },
    {
      id: 'fossil_bed', era: 2, initial: false, depth: 2, unlockTech: 'tin_prospecting',
      zoneType: 'far', exploreCrew: 3, exploreSec: 18, crewReq: 3,
      name: '古生物化石与树脂层', oceanName: '古海生贝壳沉积层',
      desc: '远郊遗迹层（需派 3 人探险队）：探明即解锁「天象观象台」；驻队开采 Lv.2/3 爆发大量生物实证并激活商帮奇珍特产溢价！',
      oceanDesc: '远海贝壳沉积层（需派 3 人探险队）：探明即解锁「深海潮汐观测塔」；驻队开采 Lv.2/3 爆发大量生物实证并激活洋流奇珍溢价！',
      lv1Cost: { gold: 110, lumber: 75, pottery_brick: 8 },
      lv1Yield: { lumber: 2.25, furs: 0.85 },
      lv2Tech: 'irrigation_canal', lv2Cost: { gold: 240, pottery_brick: 14, tools: 7, lumber: 95 },
      lv2Yield: { lumber: 3.15, furs: 1.28, clay: 0.65 },
      lv2Specimen: { id: 'bio', rate: 0.034 },
      lv3Tech: 'city_academy', lv3Cost: { gold: 520, pottery_brick: 24, bronze: 10, fabric: 12 },
      lv3Yield: { lumber: 4.40, furs: 1.88, clay: 0.98 },
      lv3Specimen: { id: 'bio', rate: 0.052 },
      ecoImpact: { 1: { biomass: -0.16 }, 2: { biomass: 0.04 }, 3: { biomass: 0.14 } },
      unlocksBuildings: ['observatory'],
      tradeSpecialtyBonus: { lv2Pct: 18, lv3Pct: 32, label: '商帮奇珍特产溢价', oceanLabel: '洋流奇珍特产溢价' }
    },
    {
      id: 'magnetite_seam', era: 3, initial: false, depth: 3, unlockTech: 'iron_prospecting',
      zoneType: 'far', exploreCrew: 4, exploreSec: 22, crewReq: 4,
      name: '深层磁铁矿脉', oceanName: '洋壳磁铁岩脉',
      desc: '远郊深矿（需派 4 人探险队）：探明即解锁主城「鼓风高炉」；Lv.2+ 享铁器奇观造价 -20%、大幅加速铁钢冶炼并根治矿水污染！',
      oceanDesc: '洋壳深脉（需派 4 人探险队）：探明即解锁「熔岩压差熔析腔」；Lv.2+ 享深渊奇观造价 -20%、大幅加速铁钢熔析并净化矿排！',
      lv1Cost: { gold: 240, pottery_brick: 16, bronze: 8, lumber: 120 },
      lv1Yield: { iron_ore: 2.60, stone: 1.15 },
      lv2Tech: 'iron_mining', lv2Cost: { gold: 460, pottery_brick: 24, bronze: 12, lumber: 170 },
      lv2Yield: { iron_ore: 3.90, silica: 0.82, stone: 1.50 },
      lv2Specimen: { id: 'geo', rate: 0.032 },
      lv3Tech: 'steel_crucible', lv3Cost: { gold: 920, pottery_brick: 36, iron: 18, steel: 8 },
      lv3Yield: { iron_ore: 5.80, silica: 1.48, stone: 2.05 },
      lv3Specimen: { id: 'geo', rate: 0.050 },
      ecoImpact: { 1: { hydro: -0.28 }, 2: { hydro: -0.10 }, 3: { hydro: 0.0 } },
      unlocksBuildings: ['blast_furnace'],
      gradeBonus: { category: 'iron_steel', lv2Pct: 20, lv3Pct: 42, label: '主城铁钢冶炼', oceanLabel: '主城深渊铁钢熔析' },
      wonderDiscountId: 'wonder_iron'
    },
    {
      id: 'coal_basin', era: 3, initial: false, depth: 3, unlockTech: 'iron_prospecting',
      zoneType: 'far', exploreCrew: 4, exploreSec: 22, crewReq: 4,
      name: '古生代深层煤田', oceanName: '深渊热碳矿床',
      desc: '远郊煤田（需派 4 人探险队）：探明即解锁「深井煤矿」；Lv.1 粗采烟尘极重，升至 Lv.2/3 回收焦油并彻底归零煤田污染！',
      oceanDesc: '深渊热碳床（需派 4 人探险队）：探明即解锁「深渊硫碳井」；Lv.1 粗采热排极重，升至 Lv.2/3 回收沥青胶并归零热排！',
      lv1Cost: { gold: 230, pottery_brick: 16, bronze: 8, lumber: 120 },
      lv1Yield: { coal: 2.80 },
      lv2Tech: 'coal_mining', lv2Cost: { gold: 440, pottery_brick: 24, iron: 10, lumber: 170 },
      lv2Yield: { coal: 4.15, tar: 0.64 },
      lv2Specimen: { id: 'eng', rate: 0.030 },
      lv3Tech: 'steam_power', lv3Cost: { gold: 900, pottery_brick: 36, iron: 18, steel: 8 },
      lv3Yield: { coal: 6.25, tar: 1.08 },
      lv3Specimen: { id: 'eng', rate: 0.048 },
      ecoImpact: { 1: { atmo: -0.36, hydro: -0.16 }, 2: { atmo: -0.10, hydro: -0.05 }, 3: { atmo: 0.0, hydro: 0.0 } },
      unlocksBuildings: ['coal_mine']
    },
    {
      id: 'quartz_ridge', era: 3, initial: false, depth: 3, unlockTech: 'iron_prospecting',
      zoneType: 'far', exploreCrew: 4, exploreSec: 22, crewReq: 4,
      name: '高纯石英硅砂带', oceanName: '深海晶化硅砂岭',
      desc: '远郊晶砂带（需派 4 人探险队）：探明即解锁「光学玻璃窑」；Lv.2/3 零污洗砂、产出工程实证并激活商帮晶砂特产溢价！',
      oceanDesc: '深海晶砂岭（需派 4 人探险队）：探明即解锁「晶镜生物矿化腔」；Lv.2/3 净水洗砂、产出工程实证并激活洋流晶砂溢价！',
      lv1Cost: { gold: 220, pottery_brick: 14, bronze: 8, lumber: 110 },
      lv1Yield: { silica: 2.00, stone: 1.12 },
      lv2Tech: 'silica_sifting', lv2Cost: { gold: 440, pottery_brick: 22, iron: 10, lumber: 150 },
      lv2Yield: { silica: 3.15, copper: 0.68, stone: 1.48 },
      lv2Specimen: { id: 'eng', rate: 0.032 },
      lv3Tech: 'precision_optics', lv3Cost: { gold: 880, pottery_brick: 34, steel: 8, glass: 6 },
      lv3Yield: { silica: 4.90, copper: 1.08, stone: 1.88 },
      lv3Specimen: { id: 'eng', rate: 0.052 },
      ecoImpact: { 1: { hydro: -0.20 }, 2: { hydro: -0.06 }, 3: { hydro: 0.02 } },
      unlocksBuildings: ['glass_works'],
      tradeSpecialtyBonus: { lv2Pct: 18, lv3Pct: 32, label: '商帮晶砂特产溢价', oceanLabel: '洋流晶砂特产溢价' }
    }
  ];

  // 计算地形节点升级成本：支持单级升级 (from->from+1) 与 直升两级 (0->2 或 1->3，统筹折扣且单料绝不低于单级成本)
  function getSurveyUpgradeCost(node, fromLv, toLv) {
    if (!node) return null;
    const f = Math.max(0, Math.min(3, Math.floor(fromLv || 0)));
    const t = Math.max(0, Math.min(3, Math.floor(toLv || 0)));
    if (t <= f || t - f > 2) return null;
    const stepCost = (lv) => (lv === 1 ? node.lv1Cost : (lv === 2 ? node.lv2Cost : node.lv3Cost)) || {};
    if (t - f === 1) return Object.assign({}, stepCost(t));
    // 直升两级：合并两阶工程款，共享料享 92% 折扣且不低于首阶原价，次阶独有料享 90% 折扣（避免单料倒挂低于单级！）
    const s1 = stepCost(f + 1);
    const s2 = stepCost(f + 2);
    const keys = new Set([...Object.keys(s1), ...Object.keys(s2)]);
    const out = {};
    for (const r of keys) {
      const a1 = s1[r] || 0;
      const a2 = s2[r] || 0;
      if (a1 > 0 && a2 > 0) {
        out[r] = Math.max(a1, Math.round((a1 + a2) * 0.92));
      } else if (a1 > 0) {
        out[r] = a1;
      } else {
        out[r] = Math.max(1, Math.round(a2 * 0.90));
      }
    }
    return out;
  }

  // =========================================================================
  // 支柱 ② 固定基础/专属仓容 + 通用仓库（m³）自由分配滑条
  // 收紧基础仓容 (~0.68×)，让仓库 m³ 分配滑条与高蠕变仓储规划真正具有杠杆意义
  // =========================================================================
  const BASE_DEDICATED_CAPS = {
    food: 130,
    lumber: 95,
    stone: 85,
    furs: 60,
    clay: 70,
    ash: 80,
    copper: 75,
    charcoal: 70,
    tin: 60,
    slag: 85,
    tar: 70,
    iron_ore: 90,
    coal: 90,
    silica: 75
  };

  // =========================================================================
  // 支柱 ③ 产业网完整度 × 三域生态脉搏（主产 + 副产 + 废料再利用闭环）
  // =========================================================================
  const ECO_DOMAINS = [
    {
      id: 'biomass', name: '地表肥力与林地', oceanName: '海藻床与生物量',
      greenDesc: '绿区(≥75)：农林产出 +12%，基础劳工满意 +8，加速生物样本沉淀',
      oceanGreenDesc: '绿区(≥75)：藻贝与巨藻产出 +12%，采掘劳工满意 +8，加速生物样本沉淀',
      redDesc: '红区(<40)：农林产出 -15%，劳工满意下降（可建育林场或切灰肥轮作恢复）',
      oceanRedDesc: '红区(<40)：藻贝与巨藻产出 -15%，劳工满意下降（可建巨藻保育床或切矿碱藻床循环恢复）'
    },
    {
      id: 'hydro', name: '流域水文与矿渣', oceanName: '洋流热排与沉降',
      greenDesc: '绿区(≥75)：水车机械功率与河港运力 +12%，采掘维护顺畅',
      oceanGreenDesc: '绿区(≥75)：洋流涡轮功率与商港运力 +12%，深海采掘顺畅',
      redDesc: '红区(<40)：采掘与冶炼损耗 -12%（可用矿渣路基/水泥闭环或沉淀生态站净化）',
      oceanRedDesc: '红区(<40)：采掘与热泉熔析损耗 -12%（可用矿渣填礁/沉降礁泥或沉降净化站修复）'
    },
    {
      id: 'atmo', name: '大气清晰度与热负荷', oceanName: '水体溶氧与热平衡',
      greenDesc: '绿区(≥75)：观象台知识与工程实证样本 +28%，学者满意 +8！',
      oceanGreenDesc: '绿区(≥75)：深海观测塔知识与工程实证样本 +28%，学者满意 +8！',
      redDesc: '红区(<40)：观象台效率 -20%，市民与学者满意下滑（可转水力/洗涤站或透支完还债）',
      oceanRedDesc: '红区(<40)：观测塔效率 -20%，市民与学者满意下滑（可转洋流动力/沉降净化站恢复）'
    }
  ];

  // 5 大核心产业网工艺节点槽（随时代零剧透解锁）
  const PROCESS_SLOTS = [
    {
      id: 'masonry_proc',
      name: '建材与矿渣工艺',
      oceanName: '礁砖与沉降工艺',
      unlockTech: 'pottery_kiln',
      defaultRoute: 'sun_brick',
      routes: [
        {
          id: 'sun_brick', name: '日晒泥胚', oceanName: '冷压硅泥砖', unlockTech: 'pottery_kiln',
          desc: '零燃料零生态消耗，产速标准，不消耗也不产生副产物',
          oceanDesc: '零热流零生态消耗，产速标准，不消耗也不产生副产物',
          brickInput: { stone: 5, clay: 3 }, brickYield: 1.0,
          byproduct: null, consumesWaste: null, ecoDelta: {}
        },
        {
          id: 'kiln_brick', name: '薪柴窑烧陶砖', oceanName: '热泉烧结礁砖', unlockTech: 'pottery_kiln',
          desc: '耗少量木材令陶砖产速 +45%，并稳定副产「草木灰」供农田或玻璃闭环！',
          oceanDesc: '耗少量巨藻硬材令烧结礁砖产速 +45%，并稳定副产「矿碱沉渣」供藻田或晶镜闭环！',
          brickInput: { stone: 4, clay: 3, lumber: 3 }, brickYield: 1.45,
          byproduct: { ash: 0.75 }, consumesWaste: null, ecoDelta: { biomass: -0.10, atmo: -0.06 }
        },
        {
          id: 'slag_roadbed', name: '矿渣路基填料', oceanName: '压差矿渣填礁', unlockTech: 'bronze_smelting',
          desc: '青铜期即可早期消纳「冶炼矿渣」！陶砖产速 +25%，防止矿渣在水泥研发前爆仓并缓和水污',
          oceanDesc: '青铜期即可早期消纳「压差矿渣」！礁砖产速 +25%，防止矿渣在礁泥研发前爆仓并缓和沉降',
          brickInput: { stone: 4, clay: 3, slag: 2 }, brickYield: 1.25,
          byproduct: null, consumesWaste: 'slag', ecoDelta: { hydro: 0.08 }
        },
        {
          id: 'slag_cement_route', name: '矿渣火山灰水泥', oceanName: '沉降矿渣礁泥', unlockTech: 'slag_cement',
          desc: '高阶闭环吃掉上游冶炼废料「矿渣」！陶砖建材产速 +85%，同时大幅净化流域水文并推高产业网完整度',
          oceanDesc: '高阶闭环吃掉上游热泉熔析「压差矿渣」！烧结礁砖产速 +85%，同时大幅净化洋流沉降并推高产业网完整度',
          brickInput: { stone: 3, clay: 2, slag: 3 }, brickYield: 1.85,
          byproduct: null, consumesWaste: 'slag', ecoDelta: { hydro: 0.22 }
        }
      ]
    },
    {
      id: 'agri_proc',
      name: '农林与灰肥闭环',
      oceanName: '藻田与矿碱闭环',
      unlockTech: 'pottery_kiln',
      defaultRoute: 'basic_tillage',
      routes: [
        {
          id: 'basic_tillage', name: '常规耕作', oceanName: '常规采收', unlockTech: 'pottery_kiln',
          desc: '基础稳健耕作，轻微消耗地表肥力',
          oceanDesc: '基础稳健采收，轻微消耗海藻床肥力',
          foodMult: 1.0, consumesWaste: null, ecoDelta: { biomass: -0.05 }
        },
        {
          id: 'ash_rotation', name: '草木灰肥轮作', oceanName: '矿碱藻床循环', unlockTech: 'pottery_kiln',
          desc: '闭环消纳上游「草木灰」！农林食源 +22%、持续恢复地表肥力，大幅提升产业网完整度',
          oceanDesc: '闭环消纳上游「矿碱沉渣」！藻田食源 +22%、持续恢复海藻床肥力，大幅提升产业网完整度',
          foodMult: 1.22, consumesWaste: 'ash', wasteBurnPerSec: 0.45, ecoDelta: { biomass: 0.26 }
        },
        {
          id: 'intensive_terrace', name: '水利精耕梯田', oceanName: '导流立体藻床', unlockTech: 'irrigation_canal',
          desc: '依托灌渠并闭环消纳少量草木灰：高产食源 +32% 且兼顾地表与水文回肥，适合人口扩张期',
          oceanDesc: '依托导流渠并闭环消纳少量矿碱沉渣：高产藻源 +32% 且兼顾藻床与洋流回肥，适合族群扩张期',
          foodMult: 1.32, consumesWaste: 'ash', wasteBurnPerSec: 0.30, ecoDelta: { biomass: 0.16, hydro: 0.08 }
        }
      ]
    },
    {
      id: 'charcoal_proc',
      name: '炭化与炼焦工艺',
      oceanName: '硫碳浓缩工艺',
      unlockTech: 'charcoal_kiln',
      defaultRoute: 'pit_charcoal',
      routes: [
        {
          id: 'pit_charcoal', name: '明窑烧炭', oceanName: '浅泉硫碳富集', unlockTech: 'charcoal_kiln',
          desc: '木材直接烧成炭焦燃料（3.5 木 → 1 炭焦），林地与大气负载偏高',
          oceanDesc: '巨藻硬材经热泉压差富集为浓缩硫碳（3.5 藻材 → 1 硫碳），藻床与水体热负荷偏高',
          input: { lumber: 3.5 }, output: { charcoal: 1.0 },
          byproduct: { ash: 0.35 }, consumesWaste: null, ecoDelta: { biomass: -0.18, atmo: -0.14 }
        },
        {
          id: 'retort_charcoal', name: '焖烧闭环炭窑', oceanName: '闭环压差硫碳舱', unlockTech: 'retort_kiln',
          desc: '大幅省木（2.4 木 → 1.15 炭焦），并回收珍贵副产「木煤焦油」供河港防腐！',
          oceanDesc: '大幅省材（2.4 藻材 → 1.15 硫碳），并回收珍贵副产「深海沥青胶」供洋港封舱！',
          input: { lumber: 2.4 }, output: { charcoal: 1.15 },
          byproduct: { tar: 0.42, ash: 0.20 }, consumesWaste: null, ecoDelta: { biomass: -0.08, atmo: -0.05 }
        },
        {
          id: 'coking_route', name: '深煤干馏炼焦', oceanName: '深渊热碳精馏', unlockTech: 'coking_process',
          desc: '消耗原煤高速干馏高热炭焦（1.6 煤 → 1.6 炭焦），附产「木煤焦油」与「草木矿灰」供玻璃闭环！',
          oceanDesc: '消耗深渊热碳高速精馏浓缩硫碳（1.6 热碳 → 1.6 硫碳），附产「沥青胶」与「矿碱沉渣」供晶镜闭环！',
          input: { coal: 1.6 }, output: { charcoal: 1.60 },
          byproduct: { tar: 0.60, ash: 0.45 }, consumesWaste: null, ecoDelta: { atmo: -0.24, hydro: -0.10 }
        }
      ]
    },
    {
      id: 'smelt_proc',
      name: '冶金炉况与副产路线',
      oceanName: '热泉压差冶金路线',
      unlockTech: 'bronze_smelting',
      defaultRoute: 'standard_smelt',
      routes: [
        {
          id: 'eco_charcoal_smelt', name: '炭焦洁净块炼', oceanName: '低热硫碳缓炼', unlockTech: 'bronze_smelting',
          desc: '省燃料 25%、几乎零大气负载，产速略慢且矿渣极少',
          oceanDesc: '省热源 25%、几乎零水体热负荷，产速略慢且压差矿渣极少',
          smeltSpeedMult: 0.85, fuelCostMult: 0.75, slagPerSmelt: 0.25,
          ecoDelta: { atmo: -0.03, hydro: -0.03 }
        },
        {
          id: 'standard_smelt', name: '常规合铸与出渣', oceanName: '中压合铸沉降', unlockTech: 'bronze_smelting',
          desc: '均衡产速，稳定副产「冶炼矿渣」喂给下游矿渣路基/水泥闭环',
          oceanDesc: '均衡产速，稳定副产「压差矿渣」喂给下游填礁/沉降礁泥闭环',
          smeltSpeedMult: 1.12, fuelCostMult: 1.0, slagPerSmelt: 0.85,
          ecoDelta: { atmo: -0.10, hydro: -0.12 }
        },
        {
          id: 'overdrive_blast', name: '焦煤过载鼓风', oceanName: '超临界高压过载', unlockTech: 'steel_crucible',
          desc: '高爆发！冶金与炼钢产速 +55%、海量矿渣与地矿样本，但消耗 1.45× 燃料并强力透支大气红线！',
          oceanDesc: '高爆发！高压熔析产速 +55%、海量矿渣与地矿样本，但消耗 1.45× 热碳并强力透支溶氧热平衡！',
          smeltSpeedMult: 1.55, fuelCostMult: 1.45, slagPerSmelt: 1.60, geoSpecBonus: 0.018,
          ecoDelta: { atmo: -0.42, hydro: -0.22 }
        },
        {
          id: 'hydro_reduction', name: '水力/热泉洁净精炼', oceanName: '深海热泉超纯合成', unlockTech: 'steel_crucible',
          desc: '依托水车/热泉机械功率零大气污染精炼，额外析出「高纯硅砂」供光学玻璃闭环！',
          oceanDesc: '依托洋流涡轮功率零热排污染精炼，额外析出「晶化硅砂」供深海晶镜闭环！',
          smeltSpeedMult: 1.24, fuelCostMult: 0.80, slagPerSmelt: 0.55, silicaBonus: 0.40,
          ecoDelta: { atmo: 0.05, hydro: -0.06 }
        }
      ]
    },
    {
      id: 'port_glass_proc',
      name: '焦油防腐与光学闭环',
      oceanName: '沥青封舱与晶镜闭环',
      unlockTech: 'retort_kiln',
      defaultRoute: 'standard_maint',
      routes: [
        {
          id: 'standard_maint', name: '常规设施维护', oceanName: '常规礁港维护', unlockTech: 'retort_kiln',
          desc: '无额外消耗，焦油若无去处将堆积占仓',
          oceanDesc: '无额外消耗，沥青胶若无去处将堆积占仓',
          tradeBonus: 0, glassBonus: 0, consumesWaste: null, ecoDelta: {}
        },
        {
          id: 'tar_waterproof', name: '焦油船坞防腐闭环', oceanName: '沥青洋流封舱闭环', unlockTech: 'retort_kiln',
          desc: '闭环吃掉上游「木煤焦油」！商帮运力与订单收益 +18%、物理仓容 +8%，消除焦油堆积！',
          oceanDesc: '闭环吃掉上游「深海沥青胶」！洋流商运与订单收益 +18%、物理仓容 +8%，消除沥青堆积！',
          tradeBonus: 0.18, capBonus: 0.08, consumesWaste: 'tar', wasteBurnPerSec: 0.35, ecoDelta: { hydro: 0.12 }
        },
        {
          id: 'optical_closed_loop', name: '焦油+硅灰双闭环精炼', oceanName: '深海沥青晶镜双闭环', unlockTech: 'optical_glass',
          desc: '同时闭环消纳焦油与草木灰：保持物理仓容 +8%、商运 +15%、光学玻璃产速 +45%，并额外产出工程力学样本！',
          oceanDesc: '同时闭环消纳沥青胶与矿碱沉渣：保持物理仓容 +8%、洋港商运 +15%、深海晶镜产速 +45%，并额外产出工程力学样本！',
          tradeBonus: 0.15, capBonus: 0.08, glassBonus: 0.45, engSpecBonus: 0.014,
          consumesWaste: 'tar', consumesWaste2: 'ash',
          wasteBurnPerSec: 0.35, ecoDelta: { hydro: 0.15, atmo: 0.10 }
        }
      ]
    }
  ];

  // =========================================================================
  // 支柱 ④ 周边势力、动态商帮大订单 × 驻外实体设施博弈
  // =========================================================================
  const POLITIES = [
    {
      id: 'river_league', era: 2,
      name: '河谷农耕同盟', oceanName: '暖坪藻农同盟',
      specialty: 'food', wants: ['tools', 'pottery_brick', 'bronze'],
      baseDefense: 26, unifyGold: 2600,
      unifyBonusDesc: '全局食源 +14%、地表肥力恢复 +25%',
      oceanUnifyBonusDesc: '全局藻源 +14%、海藻床生物量恢复 +25%',
      unifyMods: { foodMult: 1.14, ecoBiomassRegenMult: 1.25 }
    },
    {
      id: 'ridge_guild', era: 2,
      name: '岩脊矿匠邦联', oceanName: '黑烟囱矿匠邦',
      specialty: 'copper', wants: ['food', 'fabric', 'resin_goods', 'iron'],
      baseDefense: 44, unifyGold: 4600,
      unifyBonusDesc: '全矿产 +16%、冶炼与精制效率 +12%',
      oceanUnifyBonusDesc: '全热泉矿产 +16%、高压熔析与精制效率 +12%',
      unifyMods: { oreMult: 1.16, craftMult: 1.12 }
    },
    {
      id: 'tide_syndicate', era: 2,
      name: '潮汐海商议会', oceanName: '洋流远航商会',
      specialty: 'gold', wants: ['bronze', 'resin_goods', 'steel', 'glass'],
      baseDefense: 62, unifyGold: 7200,
      unifyBonusDesc: '全局金币 +18%、商帮订单报酬 +25%、知识上限 +12%',
      oceanUnifyBonusDesc: '全局珠贝 +18%、商帮订单报酬 +25%、铭典上限 +12%',
      unifyMods: { goldMult: 1.18, contractMult: 1.25, knowledgeCapMult: 1.12 }
    }
  ];

  // 周边城邦动态景气波动（全部绑定市场可交易基础料 + 严格前置门控，实时拉动市场价并刷新对应高溢价商帮大单，零剧透！）
  const MARKET_SHIFTS = [
    { id: 'drought_boom', name: '邻邦旱荒求粮', oceanName: '邻邦贫流求藻', res: 'food', priceMult: 1.38, orderRes: 'food', rewardRes: 'stone', unlockTech: 'barter_law', minEra: 1 },
    { id: 'timber_boom', name: '邻邦大兴土木', oceanName: '邻邦大兴礁筑', res: 'lumber', priceMult: 1.35, orderRes: 'pottery_brick', rewardRes: 'lumber', unlockTech: 'pottery_kiln', minEra: 1 },
    { id: 'stone_shortage', name: '城防急缺石材', oceanName: '礁垒急缺玄武岩', res: 'stone', priceMult: 1.35, orderRes: 'tools', rewardRes: 'stone', unlockTech: 'stone_tools', minEra: 1 },
    { id: 'copper_rush', name: '列邦铸器铜矿潮', oceanName: '列邦合铸红铜潮', res: 'copper', priceMult: 1.40, orderRes: 'bronze', rewardRes: 'tin', unlockTech: 'bronze_smelting', minEra: 2 },
    { id: 'iron_demand', name: '行省急购磁铁矿', oceanName: '深海穹顶急购磁铁岩', res: 'iron_ore', priceMult: 1.40, orderRes: 'iron', rewardRes: 'silica', unlockTech: 'iron_smelting', minEra: 3 },
    { id: 'coal_demand', name: '工坊区急缺高热煤', oceanName: '热泉区急缺深渊热碳', res: 'coal', priceMult: 1.42, orderRes: 'steel', rewardRes: 'coal', unlockTech: 'coal_mining', minEra: 3 }
  ];

  // 周边城邦实体派驻设施（3A 实体建设：替代抽象姿态切换，花真实建材与金币修建驻外商馆与联合学社！）
  const POLITY_OUTPOSTS = [
    {
      id: 'trade_hall',
      name: '驻外商馆', oceanName: '洋流驻外商馆',
      unlockTech: 'river_port',
      desc: '耗资在邻邦城内修建常驻商馆：永久带来金币顺差、社会实证样本，并持续推高商业影响力 (+0.26/s)',
      oceanDesc: '耗资在邻邦礁城修建常驻商馆：永久带来珠贝顺差、社会实证样本，并持续推高商业影响力 (+0.26/s)',
      baseCost: { gold: 420, pottery_brick: 16, lumber: 180, bronze: 6 },
      influenceRate: 0.26,
      goldBase: 2.6, goldPerEra: 2.2,
      socSpecRate: 0.014
    },
    {
      id: 'academy_hall',
      name: '联合学社', oceanName: '深海联合学社',
      unlockTech: 'city_academy',
      desc: '耗资与邻邦合办实证学社：永久换回异域知识与社会实证样本，并持续推高外交影响力 (+0.24/s)',
      oceanDesc: '耗资与邻邦合办铭典学社：永久换回异域知识与社会实证样本，并持续推高外交影响力 (+0.24/s)',
      baseCost: { gold: 480, pottery_brick: 18, fabric: 12, bronze: 6 },
      influenceRate: 0.24,
      knowBase: 1.4, knowPerEra: 1.5,
      socSpecRate: 0.018
    }
  ];
  const POLITY_OUTPOST_SCALE = { river_league: 1.0, ridge_guild: 1.25, tide_syndicate: 1.5 };
  function getOutpostCost(polityId, outpostId) {
    const def = POLITY_OUTPOSTS.find(o => o.id === outpostId);
    if (!def) return {};
    const mult = POLITY_OUTPOST_SCALE[polityId] || 1.0;
    const out = {};
    for (const [k, v] of Object.entries(def.baseCost)) {
      out[k] = Math.max(1, Math.round(v * mult));
    }
    return out;
  }

  // =========================================================================
  // 支柱 ⑤ 三层文明制度（彻底统一合并原政体 + 原教义）× 四大社会阶级
  // =========================================================================
  const SOCIAL_CLASSES = [
    {
      id: 'labor', name: '农耕与劳工阶级', oceanName: '藻农与采掘阶级',
      shortLabel: '劳工', oceanShortLabel: '采工',
      desc: '掌握食源、林木与地层采掘底座；主导且满意(≥70%)时大幅拉升基础采集与人口增速',
      oceanDesc: '掌握藻贝食源、巨藻与矿崖采掘底座；主导且满意(≥70%)时大幅拉升基础采集与族群增速',
      bonusLabel: '基础采集 & 人口增速', oceanBonusLabel: '基础采集 & 族群增速'
    },
    {
      id: 'artisan', name: '工匠与技师阶级', oceanName: '礁坊与热泉技师阶级',
      shortLabel: '工匠', oceanShortLabel: '技师',
      desc: '掌握精制品与产业网闭环；主导且满意时放大产业网协同增效并降低老建筑演化成本',
      oceanDesc: '掌握深海精制品与热泉产业网闭环；主导且满意时放大产业网协同增效并降低老设施演化成本',
      bonusLabel: '产业网协同 & 精制效率', oceanBonusLabel: '产业网协同 & 精制效率'
    },
    {
      id: 'merchant', name: '商贾与市民阶级', oceanName: '洋商与城礁市民阶级',
      shortLabel: '商贾', oceanShortLabel: '洋商',
      desc: '掌握金币流通、货港与商帮大单；主导且满意时暴增订单收益、金币上限与市场汇率',
      oceanDesc: '掌握珠贝流通、洋港与商帮大单；主导且满意时暴增订单收益、珠贝上限与市场汇率',
      bonusLabel: '金币上限 & 订单收益', oceanBonusLabel: '珠贝上限 & 订单收益'
    },
    {
      id: 'scholar', name: '学者与工程师阶级', oceanName: '铭典与观测学者阶级',
      shortLabel: '学者', oceanShortLabel: '学者',
      desc: '掌握科研建筑与实证破壁；主导且满意时大幅推高知识上限与实证样本产出',
      oceanDesc: '掌握铭典设施与实证破壁；主导且满意时大幅推高铭典上限与实证样本产出',
      bonusLabel: '知识上限 & 实证产出', oceanBonusLabel: '铭典上限 & 实证产出'
    }
  ];

  // 底层：根本体制底座（5 选 1 + 初始部族长老会；多流派均具差异化科研/工程竞争力，打破单一最优解）
  const REGIMES = [
    {
      id: 'tribal_council', era: 1, unlockTech: null,
      name: '部族长老会', oceanName: '浅礁长老会',
      desc: '初期均衡体制，无明显阶级分化，提供稳定部族凝聚度',
      oceanDesc: '初期均衡城礁体制，无明显阶级分化，提供稳定族群凝聚度',
      extraCharterSlots: 0, favoredClass: 'labor',
      cloutWeights: { labor: 1.2, artisan: 1.0, merchant: 0.8, scholar: 1.0 },
      approvalMods: { labor: 6, artisan: 2, merchant: 0, scholar: 2 },
      mods: { moraleBonus: 3 }
    },
    {
      id: 'artisan_guild', era: 2, unlockTech: 'civic_classes',
      name: '工匠行会邦联', oceanName: '热泉技师邦联',
      desc: '额外 +1 法典槽；扶植工匠话语权，精制效率 +16%、产业网协同 +8%、工坊知识 +7%、实证 +15%，军事略弱',
      oceanDesc: '额外 +1 法典槽；扶植热泉技师话语权，精制效率 +16%、产业网协同 +8%、铭典知识 +7%、实证 +15%，防务略弱',
      extraCharterSlots: 1, favoredClass: 'artisan',
      cloutWeights: { labor: 1.0, artisan: 1.65, merchant: 0.9, scholar: 1.1 },
      approvalMods: { labor: 2, artisan: 14, merchant: -4, scholar: 4 },
      mods: { craftMult: 1.16, webSynergyBonus: 0.08, knowledgeMult: 1.07, specimenMult: 1.15, armyPowerMult: 0.90 }
    },
    {
      id: 'merchant_senate', era: 2, unlockTech: 'civic_classes',
      name: '重商城邦议会', oceanName: '洋流商帮议会',
      desc: '商帮同时可接订单 +1、订单报酬 +32%、金币税收 +24% 与上限 +25%、跨邦学术 +6%；高税更易惹怒劳工',
      oceanDesc: '洋流商帮同时可接订单 +1、订单报酬 +32%、珠贝税收 +24% 与上限 +25%、跨礁铭典 +6%；高税更易惹怒采工',
      extraCharterSlots: 0, favoredClass: 'merchant',
      cloutWeights: { labor: 0.85, artisan: 1.0, merchant: 1.75, scholar: 1.0 },
      approvalMods: { labor: -6, artisan: 2, merchant: 16, scholar: 4 },
      mods: { goldMult: 1.24, goldCapMult: 1.25, contractMult: 1.32, knowledgeMult: 1.06, extraOrders: 1 }
    },
    {
      id: 'rational_republic', era: 2, unlockTech: 'civic_classes',
      name: '学院理性共和', oceanName: '铭典理性共和',
      desc: '额外 +1 法典槽；扶植学者话语权，知识 +11%、知识上限 +14%、实证样本 +22%，基础采掘略降',
      oceanDesc: '额外 +1 法典槽；扶植铭典学者话语权，知识 +11%、铭典上限 +14%、实证样本 +22%，基础采掘略降',
      extraCharterSlots: 1, favoredClass: 'scholar',
      cloutWeights: { labor: 0.85, artisan: 1.05, merchant: 1.0, scholar: 1.75 },
      approvalMods: { labor: -4, artisan: 4, merchant: 4, scholar: 16 },
      mods: { knowledgeMult: 1.11, knowledgeCapMult: 1.14, specimenMult: 1.22, extractMult: 0.93 }
    },
    {
      id: 'central_empire', era: 2, unlockTech: 'civic_classes',
      name: '集权工程帝国', oceanName: '深海集权帝国',
      desc: '分期奇观成本 -18%、建筑造价 -7%、军事战力 +24%、高税容忍度大增、统筹知识 +5%；商贾满意度偏低',
      oceanDesc: '分期巨构成本 -18%、设施造价 -7%、礁卫战力 +24%、高税容忍度大增、统筹铭典 +5%；洋商满意度偏低',
      extraCharterSlots: 0, favoredClass: 'labor',
      cloutWeights: { labor: 1.35, artisan: 1.15, merchant: 0.70, scholar: 0.85 },
      approvalMods: { labor: 6, artisan: 6, merchant: -8, scholar: -4 },
      mods: { armyPowerMult: 1.24, buildCostMult: 0.93, projectCostMult: 0.82, taxPenaltyMult: 0.72, knowledgeMult: 1.05 }
    },
    {
      id: 'eco_commune', era: 2, unlockTech: 'irrigation_canal',
      name: '生态共生公社', oceanName: '深海生态共生盟',
      desc: '三域生态恢复 +50%、绿区红利 ×1.55、博物知识 +8%、食源 +12%、建筑造价 -4%，劳工与学者满意度双高',
      oceanDesc: '三域海洋生态恢复 +50%、绿区红利 ×1.55、生态铭典 +8%、藻源 +12%、设施造价 -4%，采工与学者满意度双高',
      extraCharterSlots: 0, favoredClass: 'labor',
      cloutWeights: { labor: 1.45, artisan: 1.05, merchant: 0.80, scholar: 1.25 },
      approvalMods: { labor: 12, artisan: 4, merchant: -4, scholar: 10 },
      mods: { ecoRegenMult: 1.50, ecoGreenBoost: 1.55, foodMult: 1.12, knowledgeMult: 1.08, buildCostMult: 0.96 }
    }
  ];

  // 中层：可重组分域法典卡（12 张，替代旧 6 组静态教义！）
  const CHARTERS = [
    {
      id: 'communal_granary', domain: 'econ', era: 1, unlockTech: 'tribal_customs',
      name: '公社均粮惯例', oceanName: '公社均藻惯例',
      desc: '食源 +14%、劳工满意 +10，但金币税收 -10%',
      oceanDesc: '藻贝食源 +14%、采掘劳工满意 +10，但珠贝税收 -10%',
      approval: { labor: 10, merchant: -6 },
      mods: { foodMult: 1.14, goldMult: 0.90 }
    },
    {
      id: 'free_barter_port', domain: 'econ', era: 1, unlockTech: 'barter_law',
      name: '重商免税港', oceanName: '洋流免税港',
      desc: '商帮订单报酬 +30%、物理仓容 +12%，但直接人头税 -18%',
      oceanDesc: '洋流订单报酬 +30%、物理仓容 +12%，但直接人头税 -18%',
      approval: { merchant: 12, labor: -6 },
      mods: { contractMult: 1.30, capMult: 1.12, taxYieldMult: 0.82 }
    },
    {
      id: 'standard_weights', domain: 'econ', era: 2, unlockTech: 'coinage_bank',
      name: '统一度量衡',
      desc: '市场买入折让 -8%、卖出溢价 +8%、金币上限 +18%、建筑造价 -4%',
      oceanDesc: '市场买入折让 -8%、卖出溢价 +8%、珠贝上限 +18%、设施造价 -4%',
      approval: { merchant: 8, artisan: 6 },
      mods: { tradeDiscountMult: 0.92, tradeSellBonusMult: 1.08, goldCapMult: 1.18, buildCostMult: 0.96 }
    },
    {
      id: 'guild_apprentices', domain: 'craft', era: 1, unlockTech: 'tribal_customs',
      name: '行会学徒制',
      desc: '工坊与冶炼产率 +18%、工匠满意 +12，但粮食消耗 +6%',
      oceanDesc: '工坊与热泉熔析产率 +18%、技师满意 +12，但藻贝食源消耗 +6%',
      approval: { artisan: 12, labor: -4 },
      mods: { craftMult: 1.18, foodConsumeMult: 1.06 }
    },
    {
      id: 'slag_recycling_act', domain: 'craft', era: 2, unlockTech: 'slag_cement',
      name: '废渣强制回收令',
      desc: '产业网完整度额外 +12%、流域与大气恢复 +25%，但采掘微降 -6%',
      oceanDesc: '产业网完整度额外 +12%、洋流与水体恢复 +25%，但采掘微降 -6%',
      approval: { artisan: 8, scholar: 6, labor: 4 },
      mods: { webIntegrityBonus: 12, ecoRegenMult: 1.25, extractMult: 0.94 }
    },
    {
      id: 'precision_standards', domain: 'craft', era: 3, unlockTech: 'imperial_charter',
      name: '精密公差法典',
      desc: '高碳精钢与光学玻璃 +25%、全实证样本 +25%，但维护耗金增加 (-8%)',
      oceanDesc: '超压精钢与深海晶镜 +25%、全实证样本 +25%，但维护耗珠贝增加 (-8%)',
      approval: { artisan: 10, scholar: 10, merchant: -6 },
      mods: { metalCraftMult: 1.25, glassCraftMult: 1.25, specimenMult: 1.25, goldMult: 0.92 }
    },
    {
      id: 'open_debate', domain: 'sci', era: 1, unlockTech: 'clay_archive',
      name: '开放学派辩论',
      desc: '知识产率 +18%、知识上限 +15%、学者满意 +12，但军力 -10%',
      oceanDesc: '铭典产率 +18%、铭典上限 +15%、学者满意 +12，但礁卫战力 -10%',
      approval: { scholar: 12, labor: -3 },
      mods: { knowledgeMult: 1.18, knowledgeCapMult: 1.15, armyPowerMult: 0.90 }
    },
    {
      id: 'field_empiricism', domain: 'sci', era: 2, unlockTech: 'city_academy',
      name: '实证田野考察', oceanName: '实证海域考察',
      desc: '全领域实证样本产出 +40%、地形探索提速 +25%',
      oceanDesc: '全领域实证样本产出 +40%、海床探索提速 +25%',
      approval: { scholar: 10, artisan: 4 },
      mods: { specimenMult: 1.40, scoutSpeedMult: 1.25 }
    },
    {
      id: 'conscription_act', domain: 'def', era: 1, unlockTech: 'garrison_drill',
      name: '公民征募令', oceanName: '族民征募令',
      desc: '卫士战力 +26%、战术快掠战利品与影响力 +30%，但学者与市民满意 -8',
      oceanDesc: '礁卫战力 +26%、战术快掠战利品与影响力 +30%，但学者与市民满意 -8',
      approval: { labor: 4, scholar: -8, merchant: -8 },
      mods: { armyPowerMult: 1.26, corridorMilMult: 1.30 }
    },
    {
      id: 'wartime_rationing', domain: 'def', era: 2, unlockTech: 'charter_codex',
      name: '总体动员配给',
      desc: '分期工程成本 -18%、物理仓容 +15%，但士气 -4%',
      oceanDesc: '分期巨构成本 -18%、物理仓容 +15%，但士气 -4%',
      approval: { labor: -8, merchant: -8, artisan: 6 },
      mods: { projectCostMult: 0.82, capMult: 1.15, moraleBonus: -4 }
    },
    {
      id: 'eco_fallow_law', domain: 'eco', era: 2, unlockTech: 'irrigation_canal',
      name: '林渔休养法', oceanName: '藻礁休养法',
      desc: '地表肥力与林地恢复 +45%、生物生态样本 +25%，但粗放采伐 -10%',
      oceanDesc: '海藻床生物量恢复 +45%、生物生态样本 +25%，但巨藻采割 -10%',
      approval: { labor: 10, scholar: 8, artisan: -4 },
      mods: { ecoBiomassRegenMult: 1.45, bioSpecMult: 1.25, lumberMult: 0.90 }
    },
    {
      id: 'hydro_compact', domain: 'eco', era: 2, unlockTech: 'charter_codex',
      name: '水文共治公约', oceanName: '洋流共治公约',
      desc: '流域与大气恢复 +35%、水车机械功率 +20%、观象清晰度提升',
      oceanDesc: '洋流沉降与水体恢复 +35%、洋流涡轮功率 +20%、观测清晰度提升',
      approval: { scholar: 10, labor: 6 },
      mods: { ecoHydroRegenMult: 1.35, ecoAtmoRegenMult: 1.35, waterPowerMult: 1.20 }
    }
  ];

  // 6 组「法典共振（Synergy Combos）」——同装特定 2 张法典自动激活！（文案与数值 100% 一致）
  const CHARTER_RESONANCES = [
    {
      id: 'res_free_port', pair: ['free_barter_port', 'standard_weights'],
      name: '共振 · 自由贸易港邦',
      desc: '商帮订单刷新冷却减半、订单报酬 +25%、全局金币 +12%，并使商贾满意 +8',
      oceanDesc: '洋流订单刷新冷却减半、订单报酬 +25%、全局珠贝 +12%，并使洋商满意 +8',
      mods: { contractCdMult: 0.50, contractMult: 1.25, goldMult: 1.12 }, approval: { merchant: 8 }
    },
    {
      id: 'res_lean_guild', pair: ['guild_apprentices', 'slag_recycling_act'],
      name: '共振 · 精益工匠城',
      desc: '产业网协同增效 +12%、全精制品产率 +14%，并使工匠满意 +8',
      oceanDesc: '产业网协同增效 +12%、全精制品产率 +14%，并使技师满意 +8',
      mods: { craftMult: 1.14, webSynergyBonus: 0.12 }, approval: { artisan: 8 }
    },
    {
      id: 'res_enlightenment', pair: ['open_debate', 'field_empiricism'],
      name: '共振 · 启蒙实证思潮',
      desc: '全领域实证样本产出 ×1.45、科技破壁削减门槛提升至 32%（原 25%）',
      mods: { specimenMult: 1.45, breakthroughPctBonus: 0.07 }, approval: { scholar: 10 }
    },
    {
      id: 'res_total_mob', pair: ['conscription_act', 'wartime_rationing'],
      name: '共振 · 总体动员体制',
      desc: '分期奇观施工成本再降 12%、战术快掠战利品与影响力 +40%，但全社会张力升高',
      oceanDesc: '分期巨构施工成本再降 12%、战术快掠战利品与影响力 +40%，但全社会张力升高',
      mods: { projectCostMult: 0.88, corridorMilMult: 1.40 }, approval: { labor: -5, merchant: -5 }
    },
    {
      id: 'res_steady_eco', pair: ['eco_fallow_law', 'hydro_compact'],
      name: '共振 · 稳态生态文明',
      desc: '三域生态回复翻倍 (×2.0)，且所有绿区生态红利再放大 ×1.35！',
      mods: { ecoRegenMult: 2.00, ecoGreenBoost: 1.35 }, approval: { labor: 6, scholar: 6 }
    },
    {
      id: 'res_industrial_precision', pair: ['precision_standards', 'field_empiricism'],
      name: '共振 · 精密科学工业',
      desc: '全局知识与印刷/观象产出 +22%、高碳精钢与光学玻璃 +18%',
      oceanDesc: '全局铭典与刻藏/观测产出 +22%、超压精钢与深海晶镜 +18%',
      mods: { knowledgeMult: 1.22, metalCraftMult: 1.18, glassCraftMult: 1.18 }, approval: { scholar: 6, artisan: 6 }
    }
  ];

  // 顶层：临时紧急法令（短时强力行政阀门，严格能量/原料守恒、有冷却与明确代价）
  const DECREES = [
    {
      id: 'rush_works', era: 2, unlockTech: 'civic_classes',
      name: '举国赶工令', duration: 90, cooldown: 220,
      desc: '90s 内工坊/冶炼运转速率 +40%（按比例消耗原材）、分期工程成本 -18%，代价：期间劳工满意 -12',
      oceanDesc: '90s 内工坊/热泉熔析运转速率 +40%（按比例消耗原材）、分期巨构成本 -18%，代价：期间采工满意 -12',
      mods: { craftSpeedMult: 1.40, projectCostMult: 0.82 }, approvalPenalty: { labor: -12 }
    },
    {
      id: 'emergency_storage', era: 2, unlockTech: 'civic_classes',
      name: '战略征储令', duration: 90, cooldown: 220,
      desc: '90s 内强制征用民仓使全国物理仓容 +38%（方便吃下超大订单/高蠕变建筑），代价：市民满意 -12',
      oceanDesc: '90s 内征用民用礁仓使全域物理仓容 +38%（方便吃下超大订单/高蠕变设施），代价：市民满意 -12',
      mods: { capMult: 1.38 }, approvalPenalty: { merchant: -12 }
    },
    {
      id: 'grand_amnesty', era: 2, unlockTech: 'coinage_bank',
      name: '大赦庆典与补贴', duration: 75, cooldown: 240,
      cost: { gold: 220 },
      desc: '耗费 220 金币举办城邦庆典：75s 内全体 4 大阶级满意 +14、士气 +12%、全产增效',
      oceanDesc: '耗费 220 珠贝举办城礁庆典：75s 内全体 4 大阶级满意 +14、士气 +12%、全产增效',
      mods: { moraleBonus: 12 }, approvalBonus: { labor: 14, artisan: 14, merchant: 14, scholar: 14 }
    },
    {
      id: 'sky_clear_order', era: 3, unlockTech: 'scrubber_ecology',
      name: '晴空禁烟令', oceanName: '清流降排令', duration: 90, cooldown: 240,
      desc: '90s 内三域生态恢复 ×2.2、观象台知识 +45%、全局知识 +22%、学者满意 +10，代价：重工冶炼短暂 -15%',
      oceanDesc: '90s 内三域海洋生态恢复 ×2.2、观测塔知识 +45%、全局知识 +22%、学者满意 +10，代价：高压熔析短暂 -15%',
      mods: { ecoRegenMult: 2.2, obsKnowMult: 1.45, knowledgeMult: 1.22, craftMult: 0.85 }, approvalBonus: { scholar: 10 }
    }
  ];

  // =========================================================================
  // ARPA 式 1% / 10% / 25% 分期工程（3 座时代奇观 + 3 项可重复国家级基建）
  // =========================================================================
  const STAGED_PROJECTS = [
    {
      id: 'wonder_stone', kind: 'wonder', wonderKey: 'stone', era: 1, maxRank: 1,
      unlockTech: 'stone_wonder_plan',
      name: '巨石观象奇观', oceanName: '玄武潮汐圣碑',
      desc: '石器时代标志性巨构（1%/10%/25% 分期投入）：建成后全产出 +6%、知识上限 +15%、解锁文旅税收阶位',
      oceanDesc: '石器浅礁期标志性巨构（1%/10%/25% 分期投入）：建成后全产出 +6%、铭典上限 +15%、解锁共鸣广场税收阶位',
      totalCost: { stone: 900, lumber: 650, pottery_brick: 65, tools: 45 },
      scale: 1.10,
      rankBonusDesc: '全产 +6%，知识上限 +15%，奇观阶位 +4',
      oceanRankBonusDesc: '全产 +6%，铭典上限 +15%，巨构阶位 +4'
    },
    {
      id: 'wonder_bronze', kind: 'wonder', wonderKey: 'bronze', era: 2, maxRank: 1,
      unlockTech: 'bronze_wonder_plan',
      name: '青铜通海大灯塔', oceanName: '热泉导流灯塔',
      desc: '青铜时代标志性巨构（分期投入）：建成后全产出 +8%、金币上限 +25%、商帮订单报酬 +20%',
      oceanDesc: '热泉青铜期标志性巨构（分期投入）：建成后全产出 +8%、珠贝上限 +25%、洋流订单报酬 +20%',
      totalCost: { pottery_brick: 190, bronze: 85, resin_goods: 32, gold: 2600 },
      scale: 1.10,
      rankBonusDesc: '全产 +8%，金币上限 +25%，订单 +20%，奇观阶位 +4',
      oceanRankBonusDesc: '全产 +8%，珠贝上限 +25%，洋流订单 +20%，巨构阶位 +4'
    },
    {
      id: 'wonder_iron', kind: 'wonder', wonderKey: 'iron', era: 3, maxRank: 1,
      unlockTech: 'iron_wonder_plan',
      name: '星火大熔炉穹顶', oceanName: '深渊热核穹顶',
      desc: '铁器时代标志性巨构（分期投入）：建成后全产出 +12%、全上限 +22%、产业网完整度 +10%',
      oceanDesc: '深渊铁器期标志性巨构（分期投入）：建成后全产出 +12%、全上限 +22%、产业网完整度 +10%',
      totalCost: { pottery_brick: 360, iron: 160, steel: 135, glass: 65, gold: 8200 },
      scale: 1.10,
      rankBonusDesc: '全产 +12%，全上限 +22%，产业网 +10%，奇观阶位 +4',
      oceanRankBonusDesc: '全产 +12%，全上限 +22%，产业网 +10%，巨构阶位 +4'
    },
    {
      id: 'proj_canal_toll', kind: 'infra', era: 2, maxRank: 12,
      unlockTech: 'canal_toll_project',
      name: '大运河关税局', oceanName: '深海洋流关税枢纽',
      desc: '可重复分期基建（低蠕变 1.08）：每完成 1 级，金币上限 +12%、商帮订单收益 +10%',
      oceanDesc: '可重复分期基建（低蠕变 1.08）：每完成 1 级，珠贝上限 +12%、洋流订单收益 +10%',
      totalCost: { pottery_brick: 95, bronze: 34, gold: 1250 },
      scale: 1.08,
      rankBonusDesc: '每级：金币上限 +12%，订单收益 +10%',
      oceanRankBonusDesc: '每级：珠贝上限 +12%，洋流订单收益 +10%'
    },
    {
      id: 'proj_civic_monument', kind: 'infra', era: 2, maxRank: 12,
      unlockTech: 'canal_toll_project',
      name: '文明纪元丰碑', oceanName: '深海纪元浮雕碑',
      desc: '可重复分期基建（低蠕变 1.08）：每完成 1 级，士气上限 +2%、全局知识 +4%、剧场文旅税 +18% 并增加星火余烬沉淀',
      oceanDesc: '可重复分期基建（低蠕变 1.08）：每完成 1 级，士气上限 +2%、全局铭典 +4%、共鸣广场洋旅税 +18% 并增加星火余烬沉淀',
      totalCost: { stone: 720, pottery_brick: 85, resin_goods: 18, gold: 950 },
      scale: 1.08,
      rankBonusDesc: '每级：士气上限 +2%，知识 +4%，文旅税 +18%',
      oceanRankBonusDesc: '每级：士气上限 +2%，铭典 +4%，洋旅税 +18%'
    },
    {
      id: 'proj_encyclopedia', kind: 'infra', era: 3, maxRank: 12,
      unlockTech: 'imperial_encyclopedia',
      name: '皇家大典编纂', oceanName: '深海全域总典编纂',
      desc: '可重复分期基建（低蠕变 1.07）：每完成 1 级，全局知识上限 +14%、学者产速 +8%',
      oceanDesc: '可重复分期基建（低蠕变 1.07）：每完成 1 级，全域铭典上限 +14%、铭典学者产速 +8%',
      totalCost: { lumber: 1400, glass: 28, steel: 42, gold: 2800 },
      scale: 1.07,
      rankBonusDesc: '每级：知识上限 +14%，学者产速 +8%',
      oceanRankBonusDesc: '每级：铭典上限 +14%，学者产速 +8%'
    }
  ];

  // =========================================================================
  // 星火重置（T1_CRITICAL 闭环 + T2/T3 预留）+ CRISPR 元成长 + 0-4★ 挑战基因
  // =========================================================================
  const PRESTIGE_TIERS = {
    T1_CRITICAL: {
      id: 'T1_CRITICAL', name: '临界星火重置', oceanName: '临界星火跃迁', unlockTech: 'spark_ignition', implemented: true,
      desc: '在铁器与机械时代终局激活文明星火，沉淀「星火余烬」与专精，开启新物种与 CRISPR 基因改造'
    },
    T2_BIOSEED: {
      id: 'T2_BIOSEED', name: '星际方舟迁徙', unlockTech: 'future_bioseed', implemented: false,
      desc: '预留 Era 5–6 跨星球重置阶位'
    },
    T3_SINGULARITY: {
      id: 'T3_SINGULARITY', name: '戴森奇点跃迁', unlockTech: 'future_singularity', implemented: false,
      desc: '预留 Era 7 跨宇宙重置阶位'
    }
  };

  // 余烬全局产率按「70% 历史累计余烬 + 30% 当前持有余烬」计算，花余烬买 CRISPR 绝不倒亏！
  const CRISPR_UPGRADES = [
    { id: 'creep', name: '遗传记忆（降蠕变）', maxLevel: 5, costs: [22, 60, 150, 360, 720], desc: '每级降低全部建筑造价蠕变 -0.02（直击高蠕变陡墙，大幅提前破墙！）' },
    { id: 'store', name: '空间折叠仓储', maxLevel: 4, costs: [32, 95, 220, 440], desc: '每级永久放大全物理仓容、知识与货币上限 +16%，并随累计星火余烬继续扩容' },
    { id: 'crafty', name: '精工基因强化', maxLevel: 3, costs: [28, 75, 130], desc: '1 级：精制提速 ×1.45 且净产率 ×1.12；2/3 级：不增原料净产率 ×1.35 / ×1.70' },
    { id: 'queue', name: '并行统筹中枢', maxLevel: 2, costs: [45, 115], desc: '1 级：建造队列 +2 格且全建筑造价 -5%；2 级：队列翻倍且造价 -10%' },
    { id: 'evolve', name: '快速演化编码', maxLevel: 4, costs: [15, 38, 85, 165], desc: '每级加速 Era 0 史前演化 +50% 并降低分叉遗传消耗 -18%/级' },
    { id: 'web_mastery', name: '产业网协同记忆', maxLevel: 3, costs: [38, 105, 240], desc: '每级永久提升产业网基准 +8%、实证样本 +25%，且完整度 ≥80% 时全局知识 +8%/级' }
  ];

  const CHALLENGE_MODS = [
    { id: 'no_market_buy', name: '自力更生（禁市场采购）', desc: '禁止市场买入基础料，且市场卖出价 -30%、商帮货币报酬 -20%' },
    { id: 'no_manual_craft', name: '纯机械分工（禁手动精制）', desc: '禁止手动点击合成精制品，全部依赖工坊/窑炉/冶炼产线' },
    { id: 'no_ember_prod', name: '无烬开荒（禁余烬产率）', desc: '屏蔽星火余烬的全局产率加成（需至少完成 1 次星火重置后方计入星级）' },
    { id: 'harsh_ecology', name: '脆弱生物圈（严苛生态）', desc: '三域生态总消耗提高 +45%，逼迫早期精耕与闭环治污' }
  ];

  const SURVEY_NODE_BY_ID = Object.fromEntries(SURVEY_NODES.map(n => [n.id, n]));
  const PROCESS_SLOT_BY_ID = Object.fromEntries(PROCESS_SLOTS.map(s => [s.id, s]));
  const ECO_DOMAIN_BY_ID = Object.fromEntries(ECO_DOMAINS.map(e => [e.id, e]));
  const POLITY_BY_ID = Object.fromEntries(POLITIES.map(p => [p.id, p]));
  const MARKET_SHIFT_BY_ID = Object.fromEntries(MARKET_SHIFTS.map(m => [m.id, m]));
  const POLITY_OUTPOST_BY_ID = Object.fromEntries(POLITY_OUTPOSTS.map(o => [o.id, o]));
  const CLASS_BY_ID = Object.fromEntries(SOCIAL_CLASSES.map(c => [c.id, c]));
  const REGIME_BY_ID = Object.fromEntries(REGIMES.map(r => [r.id, r]));
  const CHARTER_BY_ID = Object.fromEntries(CHARTERS.map(c => [c.id, c]));
  const DECREE_BY_ID = Object.fromEntries(DECREES.map(d => [d.id, d]));
  const PROJECT_BY_ID = Object.fromEntries(STAGED_PROJECTS.map(p => [p.id, p]));
  const CRISPR_BY_ID = Object.fromEntries(CRISPR_UPGRADES.map(c => [c.id, c]));

  return {
    SURVEY_NODES,
    getSurveyUpgradeCost,
    BASE_DEDICATED_CAPS,
    ECO_DOMAINS,
    PROCESS_SLOTS,
    POLITIES,
    MARKET_SHIFTS,
    POLITY_OUTPOSTS,
    getOutpostCost,
    SOCIAL_CLASSES,
    REGIMES,
    CHARTERS,
    CHARTER_RESONANCES,
    DECREES,
    STAGED_PROJECTS,
    PRESTIGE_TIERS,
    CRISPR_UPGRADES,
    CHALLENGE_MODS,
    SURVEY_NODE_BY_ID,
    PROCESS_SLOT_BY_ID,
    ECO_DOMAIN_BY_ID,
    POLITY_BY_ID,
    MARKET_SHIFT_BY_ID,
    POLITY_OUTPOST_BY_ID,
    CLASS_BY_ID,
    REGIME_BY_ID,
    CHARTER_BY_ID,
    DECREE_BY_ID,
    PROJECT_BY_ID,
    CRISPR_BY_ID
  };
});
