// 星火 Sim Core V3 · Era 0 史前演化纯逻辑数据源（A1+B 融合定稿版）
// 核心机制：
// - 活体种群 Verhulst S 型繁殖 × 5 阶行星生态带承载力 K 跃升（海底热泉 → 浅海光亮带 → 寒武纪浅礁深渊 → 潮间前沿 → 行星霸主带）
// - 外轴 3 项行星物理遥测（大气氧 O₂ / 全球均温 °C / 日照与尘埃）× 动/植/菌三界生态位法则
// - 3 种核心生物资源（遗传物质 → ATP → 生物质）× 3 阶 32 座地道生物学器官（同屏仅 4 座，前代自动固化）
// - 101 个数据驱动古生物进化节点（40 亿年前 → 新生代 23 个路径决定终点物种）× 3 场行星物理大灭绝大考
//
// 严格遵守两条架构铁律：
// 1) 细胞期初期（形成细胞 → 原核代谢/DNA 复制 → 先天免疫/摆尾游动 → 真核细胞 → 大氧化防线 → 有氧呼吸）全物种 100% 一致，0 早熟分叉；
// 2) Era 0 一切加成、器官与生态大爆发仅在 Era 0 生效，进入 Era 1 后文明特质 100% 仅取决于最终定型物种（及其地形与地质词缀）！
// 0 DOM / 0 WebGL / 0 Audio / 0 外部依赖
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.STARFIRE_V3 = root.STARFIRE_V3 || {};
    root.STARFIRE_V3.evolution = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  // =========================================================================
  // 1. 3 阶核心生物资源（遗传物质 → ATP → 生物质，随演化与生物界动态换称）
  // =========================================================================
  const EVO_RESOURCES = [
    { id: 'gene',    name: '遗传物质', sub: '原始核酸', baseCap: 65 },
    { id: 'atp',     name: 'ATP',     sub: '细胞能量', baseCap: 55 },
    { id: 'biomass', name: '生物质',   sub: '血肉组织', baseCap: 65 }
  ];
  const EVO_RES_BY_ID = Object.fromEntries(EVO_RESOURCES.map(r => [r.id, r]));

  function getEvoResourceSub(resId, kingdom, isMulticell, ev) {
    if (resId === 'gene') {
      if (ev && ev.techs && ev.techs.eukaryote) return '真核染色体';
      if (ev && ev.techs && ev.techs.nucleic_replication) return '双螺旋基因';
      return '原始核酸';
    }
    if (resId === 'atp') {
      if (!isMulticell) return (ev && ev.techs && ev.techs.aerobic_respiration) ? '有氧代谢能' : '质子梯度能';
      if (kingdom === 'plant') return '光合能量';
      if (kingdom === 'fungi') return '分解代谢能';
      return '肌体能量';
    }
    if (resId === 'biomass') {
      if (kingdom === 'plant') return '枝叶组织';
      if (kingdom === 'fungi') return '菌丝实体';
      return '血肉组织';
    }
    return EVO_RES_BY_ID[resId] ? EVO_RES_BY_ID[resId].sub : '';
  }

  // =========================================================================
  // 2. 3 阶 32 座地道生物学命名器官（8 大形态域 × 每域 4 座，同屏永远只见 4 座！）
  //    每阶精准覆盖 4 种真实生态职能：产能代谢 / 承载力 K 拓殖 / 抗逆护甲+储能 / 神经与菌网协同
  //    跨阶时前代所有已建器官自动固化为「底层基础」，产率/上限/抗逆/承载力永久保留！
  // =========================================================================
  const STRUCTURE_REALM_TITLES = {
    cell:         { tier: 1, title: '单细胞器构造', hint: '构筑单细胞基础器室，应对大氧化毒潮并冲出海底热泉' },
    animal_early: { tier: 2, title: '寒武纪早期躯体', hint: '进入多细胞动物时代！旧细胞器已永久固化，从零长出捕食躯体' },
    plant_early:  { tier: 2, title: '多细胞藻植构造', hint: '进入多细胞植物时代！旧细胞器已永久固化，铺开光合枝叶' },
    fungi_early:  { tier: 2, title: '地下菌丝网络',  hint: '进入分解菌丝时代！旧细胞器已永久固化，编织腐生菌网' },
    animal_land:  { tier: 3, title: '陆生霸主躯体',  hint: '登陆大陆新纪元！前两阶器官已永久固化，锻造陆生高等体格' },
    animal_sea:   { tier: 3, title: '深海霸主躯体',  hint: '称霸远洋新纪元！前两阶器官已永久固化，强化深水高速机能' },
    plant_adv:    { tier: 3, title: '高阶维管植体',  hint: '步入高阶植物时代！前两阶组织已永久固化，撑起森林与特化器官' },
    fungi_adv:    { tier: 3, title: '巨型分解菌网',  hint: '步入林下巨菌时代！前两阶菌丝已永久固化，掌控整片大陆腐殖循环' }
  };

  const EVO_STRUCTURES = [
    // ---------- Tier 1 · 单细胞器构造（4 座，全物种 100% 统一） ----------
    {
      id: 'lipid_membrane', eraTier: 1, realm: 'cell',
      name: '磷脂双分子膜', tag: '护甲·储量',
      desc: '半透磷脂外壳围合胞质，大幅扩容并抵御早期环境氧化断链。',
      baseCost: { gene: 14 }, scale: 1.29,
      caps: { gene: 58, atp: 36, biomass: 36 }, defenseLv: 1,
      effectDesc: '全储备上限 +58/+36 · 抗逆护甲 +1',
      unlockCond: { type: 'always' }
    },
    {
      id: 'ribozyme_core', eraTier: 1, realm: 'cell',
      name: '自催化核酶', tag: '遗传复制',
      desc: '自动催化核酸链延伸复制，持续产出遗传物质并加快细胞分裂。',
      baseCost: { gene: 22 }, scale: 1.30,
      rates: { gene: 1.35 }, growthAdd: 0.004,
      effectDesc: '遗传物质 +1.35/秒 · 分裂速率提升',
      unlockCond: { type: 'nodes', nodes: ['lipid_vesicle'] }
    },
    {
      id: 'mitochondrion', eraTier: 1, realm: 'cell',
      name: '跨膜质子泵', tag: '能量代谢',
      desc: '借热泉与跨膜质子梯度合成 ATP；达成「有氧呼吸」后原地升维为内共生线粒体！',
      baseCost: { gene: 56, atp: 12 }, scale: 1.31,
      rates: { atp: 1.15 }, caps: { atp: 45 },
      aeroRates: { atp: 2.35 }, aeroCaps: { atp: 85 },
      effectDesc: 'ATP +1.15/秒 · ATP 上限 +45（有氧呼吸后翻倍升维为线粒体）',
      unlockCond: { type: 'nodes', nodes: ['rna_translation'] }
    },
    {
      id: 'flagellum_cytoskeleton', eraTier: 1, realm: 'cell',
      name: '鞭毛与微管骨架', tag: '生态拓殖',
      desc: '驱动原生质冲出热泉窄域、抬高承载力 K 解除拥挤过载，并强化手动催化与全局协同。',
      baseCost: { gene: 110, atp: 42 }, scale: 1.33,
      carryPct: 0.18, growthAdd: 0.004, clickPct: 0.25, globalPct: 0.04,
      effectDesc: '生态承载力 K +18% · 繁殖提速 · 点击 +25% · 总产出 +4%',
      unlockCond: { type: 'nodes', nodes: ['motility'] }
    },

    // ---------- Tier 2 · 寒武纪早期动物躯体（4 座） ----------
    {
      id: 'ani_gut', eraTier: 2, realm: 'animal_early',
      name: '原始消化腔', tag: '捕食代谢',
      desc: '把吞入体内的原生竞争者高效消化为血肉生物质与遗传原料。',
      baseCost: { gene: 360, atp: 240 }, scale: 1.34,
      rates: { biomass: 2.15, gene: 1.15 }, caps: { biomass: 185 },
      effectDesc: '生物质 +2.15/秒 · 遗传 +1.15/秒 · 生物质上限 +185',
      unlockCond: { type: 'realm', realm: 'animal_early' }
    },
    {
      id: 'ani_muscle', eraTier: 2, realm: 'animal_early',
      name: '体节肌纤维', tag: '拓殖·供能',
      desc: '分节肌束赋予主动追猎与远游能力，大幅抬高承载力 K 解除过载并爆发 ATP。',
      baseCost: { gene: 330, atp: 220, biomass: 150 }, scale: 1.34,
      rates: { atp: 1.75 }, carryPct: 0.18, growthAdd: 0.004,
      effectDesc: 'ATP +1.75/秒 · 生态承载力 K +18% · 繁殖提速',
      unlockCond: { type: 'realm', realm: 'animal_early' }
    },
    {
      id: 'ani_carapace', eraTier: 2, realm: 'animal_early',
      name: '矿化背甲', tag: '抗逆·血包',
      desc: '分泌碳酸钙与几丁质硬壳抵御大冰封严寒，同时扩厚 ATP/生物质血包。',
      baseCost: { gene: 420, atp: 300, biomass: 210 }, scale: 1.36,
      defenseLv: 3, capAllPct: 0.12, caps: { atp: 150, biomass: 150 },
      effectDesc: '抗逆护甲 +3 · 全上限 +12% · ATP/生物质上限 +150',
      unlockCond: { type: 'realm', realm: 'animal_early' }
    },
    {
      id: 'ani_nerve_net', eraTier: 2, realm: 'animal_early',
      name: '网状神经节', tag: '神经协同',
      desc: '串联起全身感官与运动协调，成倍放大多细胞群落的整体代谢与储备协调。',
      baseCost: { gene: 500, atp: 360, biomass: 250 }, scale: 1.36,
      rates: { gene: 1.55 }, capAllPct: 0.09, caps: { gene: 320, atp: 120, biomass: 120 }, globalPct: 0.08,
      effectDesc: '遗传 +1.55/秒 · 全上限 +9% · 遗传/ATP/生物质上限 +320/+120/+120 · 总产出 +8%',
      unlockCond: { type: 'realm', realm: 'animal_early' }
    },

    // ---------- Tier 2 · 多细胞藻植早期构造（4 座） ----------
    {
      id: 'plt_thylakoid', eraTier: 2, realm: 'plant_early',
      name: '叶绿体基粒群', tag: '光合代谢',
      desc: '堆叠致密类囊体膜，把恒星日照高效转化为澎湃 ATP 与枝叶生物质。',
      baseCost: { gene: 350, atp: 230 }, scale: 1.34,
      rates: { atp: 1.95, biomass: 1.95 }, caps: { atp: 165, biomass: 145 },
      effectDesc: 'ATP +1.95/秒 · 生物质 +1.95/秒 · ATP/生物质上限 +165/+145',
      unlockCond: { type: 'realm', realm: 'plant_early' }
    },
    {
      id: 'plt_holdfast', eraTier: 2, realm: 'plant_early',
      name: '固着器与假根', tag: '拓殖·吸收',
      desc: '牢牢锚定礁岩与湿土并汲取矿质，大幅抬高承载力 K 解除过载并稳产遗传物质。',
      baseCost: { gene: 330, atp: 220, biomass: 150 }, scale: 1.34,
      rates: { gene: 1.45 }, caps: { gene: 245 }, carryPct: 0.18, growthAdd: 0.004,
      effectDesc: '遗传 +1.45/秒 · 遗传上限 +245 · 生态承载力 K +18% · 繁殖提速',
      unlockCond: { type: 'realm', realm: 'plant_early' }
    },
    {
      id: 'plt_mucilage', eraTier: 2, realm: 'plant_early',
      name: '多糖胶质胞壁', tag: '抗寒·护甲',
      desc: '厚实多糖胶质层锁水抗冻，显著削减全球大冰封与干涸带来的种群损耗。',
      baseCost: { gene: 410, atp: 295, biomass: 205 }, scale: 1.36,
      defenseLv: 3, caps: { biomass: 160, atp: 145 },
      effectDesc: '抗逆护甲 +3 · 生物质/ATP 上限 +160/+145',
      unlockCond: { type: 'realm', realm: 'plant_early' }
    },
    {
      id: 'plt_vacuole', eraTier: 2, realm: 'plant_early',
      name: '淀粉储能液泡', tag: '巨额储能',
      desc: '在细胞中央囤积巨量淀粉与养分储备，顺风攒血包、逆风硬扛冰封核冬。',
      baseCost: { gene: 490, atp: 350, biomass: 245 }, scale: 1.36,
      capAllPct: 0.24, caps: { gene: 210 }, globalPct: 0.07,
      effectDesc: '全储备上限 +24% · 遗传上限 +210 · 总产出 +7%',
      unlockCond: { type: 'realm', realm: 'plant_early' }
    },

    // ---------- Tier 2 · 地下菌丝网络构造（4 座） ----------
    {
      id: 'fng_hydrolase', eraTier: 2, realm: 'fungi_early',
      name: '胞外水解酶腺', tag: '腐生代谢',
      desc: '向基质分泌强效分解酶，把环境腐殖质与残骸直接化为菌丝生物质与 ATP。',
      baseCost: { gene: 350, atp: 235 }, scale: 1.34,
      rates: { biomass: 2.25, atp: 1.45 }, caps: { biomass: 205, atp: 135 },
      effectDesc: '生物质 +2.25/秒 · ATP +1.45/秒 · 生物质/ATP 上限 +205/+135',
      unlockCond: { type: 'realm', realm: 'fungi_early' }
    },
    {
      id: 'fng_mycelium', eraTier: 2, realm: 'fungi_early',
      name: '蔓延菌丝体', tag: '菌网拓殖',
      desc: '微米级菌丝钻透沉积岩隙与土壤，成倍抬高承载力 K 解除过载并复制遗传物质。',
      baseCost: { gene: 330, atp: 225, biomass: 150 }, scale: 1.34,
      rates: { gene: 1.55 }, caps: { gene: 230 }, carryPct: 0.18, growthAdd: 0.004,
      effectDesc: '遗传 +1.55/秒 · 遗传上限 +230 · 生态承载力 K +18% · 繁殖提速',
      unlockCond: { type: 'realm', realm: 'fungi_early' }
    },
    {
      id: 'fng_spore_cyst', eraTier: 2, realm: 'fungi_early',
      name: '黑色素休眠孢囊', tag: '极端抗逆',
      desc: '致密黑色素外壳无惧严寒与辐射，赋予真菌冠绝三界的灭绝抗逆护甲。',
      baseCost: { gene: 415, atp: 290, biomass: 205 }, scale: 1.36,
      defenseLv: 3, capAllPct: 0.14, caps: { gene: 170, biomass: 155 },
      effectDesc: '抗逆护甲 +3 · 全上限 +14% · 遗传/生物质上限 +170/+155',
      unlockCond: { type: 'realm', realm: 'fungi_early' }
    },
    {
      id: 'fng_anastomosis', eraTier: 2, realm: 'fungi_early',
      name: '菌丝融合节点', tag: '菌网协同',
      desc: '将分散菌丝融通为立体养分与信号大网，全面放大整个菌群的代谢与储量。',
      baseCost: { gene: 495, atp: 345, biomass: 245 }, scale: 1.36,
      rates: { gene: 1.25, atp: 1.15 }, capAllPct: 0.09, caps: { gene: 250, atp: 120, biomass: 120 }, globalPct: 0.08,
      effectDesc: '遗传/ATP +1.25/+1.15/秒 · 全上限 +9% · 基础上限 +250/+120/+120 · 总产出 +8%',
      unlockCond: { type: 'realm', realm: 'fungi_early' }
    },

    // ---------- Tier 3 · 陆生霸主躯体（4 座） ----------
    {
      id: 'land_cardiopulm', eraTier: 3, realm: 'animal_land',
      name: '肺泡与双循环心室', tag: '高氧引擎',
      desc: '直吸高浓度空气氧并高压泵血，令陆生群落的 ATP 与血肉生物质代谢全面跃升。',
      baseCost: { gene: 2600, atp: 2050 }, scale: 1.36,
      rates: { atp: 3.60, biomass: 2.65, gene: 1.70 }, caps: { atp: 980 },
      effectDesc: 'ATP +3.60/秒 · 生物质 +2.65/秒 · 遗传 +1.70/秒 · ATP 上限 +980',
      unlockCond: { type: 'realm', realm: 'animal_land' }
    },
    {
      id: 'land_skeleton', eraTier: 3, realm: 'animal_land',
      name: '横纹肌与内骨骼', tag: '大陆拓殖',
      desc: '克服陆地重力迈向广袤内陆，巨幅抬高行星承载力 K 解除过载并扩张血肉储量。',
      baseCost: { gene: 2950, atp: 2400, biomass: 1950 }, scale: 1.36,
      rates: { biomass: 4.35 }, caps: { biomass: 1220 }, carryPct: 0.20, growthAdd: 0.004,
      effectDesc: '生物质 +4.35/秒 · 生物质上限 +1220 · 承载力 K +20% · 繁殖提速',
      unlockCond: { type: 'realm', realm: 'animal_land' }
    },
    {
      id: 'land_integument', eraTier: 3, realm: 'animal_land',
      name: '角质鳞甲与恒温皮羽', tag: '核冬护甲',
      desc: '锁住体温并抵御撞击火雨与极寒黑夜，是陆生霸主熬过末日撞击大考的核心屏障。',
      baseCost: { gene: 3400, atp: 2800, biomass: 2400 }, scale: 1.37,
      defenseLv: 5, capAllPct: 0.25,
      effectDesc: '抗逆护甲 +5 · 全储备上限 +25%',
      unlockCond: { type: 'realm', realm: 'animal_land' }
    },
    {
      id: 'land_cortex', eraTier: 3, realm: 'animal_land',
      name: '前额叶神经皮层', tag: '智慧涌现',
      desc: '高度折叠的高级神经皮层孕育协作记忆与工具思维，引爆全系统演化乘区。',
      baseCost: { gene: 3900, atp: 3200, biomass: 2700 }, scale: 1.37,
      rates: { gene: 3.55 }, caps: { gene: 1220 }, globalPct: 0.10,
      effectDesc: '遗传 +3.55/秒 · 遗传上限 +1220 · 总产出 +10%',
      unlockCond: { type: 'realm', realm: 'animal_land' }
    },

    // ---------- Tier 3 · 深海霸主躯体（4 座） ----------
    {
      id: 'sea_gill_circ', eraTier: 3, realm: 'animal_sea',
      name: '闭管鳃裂与高效循环', tag: '深水供能',
      desc: '高效载氧血色素与多心室闭管循环，在低温深海依然维持澎湃 ATP 与生物质输出。',
      baseCost: { gene: 2550, atp: 2000 }, scale: 1.36,
      rates: { atp: 3.55, biomass: 2.65, gene: 1.75 }, caps: { atp: 960 },
      effectDesc: 'ATP +3.55/秒 · 生物质 +2.65/秒 · 遗传 +1.75/秒 · ATP 上限 +960',
      unlockCond: { type: 'realm', realm: 'animal_sea' }
    },
    {
      id: 'sea_jet_mantle', eraTier: 3, realm: 'animal_sea',
      name: '深海流体推进肌囊', tag: '远洋拓殖',
      desc: '强韧流体推进肌束横跨整片大洋，巨幅抬高远洋承载力 K 解除过载并扩张组织储量。',
      baseCost: { gene: 2900, atp: 2350, biomass: 1900 }, scale: 1.36,
      rates: { biomass: 4.30 }, caps: { biomass: 1200 }, carryPct: 0.20, growthAdd: 0.004,
      effectDesc: '生物质 +4.30/秒 · 生物质上限 +1200 · 承载力 K +20% · 繁殖提速',
      unlockCond: { type: 'realm', realm: 'animal_sea' }
    },
    {
      id: 'sea_pressure_armor', eraTier: 3, realm: 'animal_sea',
      name: '深渊抗压护层', tag: '抗压·护甲',
      desc: '高密度抗压体壁与矿化防护层隔绝剧变表层海温与深海高压，稳稳渡过灭世撞击。',
      baseCost: { gene: 3350, atp: 2750, biomass: 2350 }, scale: 1.37,
      defenseLv: 5, capAllPct: 0.25,
      effectDesc: '抗逆护甲 +5 · 全储备上限 +25%',
      unlockCond: { type: 'realm', realm: 'animal_sea' }
    },
    {
      id: 'sea_ganglion_hub', eraTier: 3, realm: 'animal_sea',
      name: '深海神经智枢', tag: '深海智脑',
      desc: '高度发达的分布式神经节与深水感官中枢精密协同，加速深海智慧觉醒。',
      baseCost: { gene: 3850, atp: 3150, biomass: 2650 }, scale: 1.37,
      rates: { gene: 3.60 }, caps: { gene: 1220 }, globalPct: 0.10,
      effectDesc: '遗传 +3.60/秒 · 遗传上限 +1220 · 总产出 +10%',
      unlockCond: { type: 'realm', realm: 'animal_sea' }
    },

    // ---------- Tier 3 · 高阶维管植体（4 座，含巨藻/仙人掌/捕蝇草定制名） ----------
    {
      id: 'plt_xylem', eraTier: 3, realm: 'plant_adv',
      name: '木质部维管束', tag: '输液供能',
      desc: '纵向毛细输水管道支撑庞大植体，将阳光与水分高效转化为 ATP 与枝叶。',
      baseCost: { gene: 2550, atp: 2000 }, scale: 1.36,
      rates: { atp: 3.75, biomass: 2.95 }, caps: { atp: 980 },
      effectDesc: 'ATP +3.75/秒 · 生物质 +2.95/秒 · ATP 上限 +980',
      unlockCond: { type: 'realm', realm: 'plant_adv' }
    },
    {
      id: 'plt_canopy_roots', eraTier: 3, realm: 'plant_adv',
      name: '立体树冠与深层根网', tag: '林海拓殖',
      desc: '层叠林冠独占大陆阳光、深根网锚定大地，巨幅抬高承载力 K 与组织储量。',
      baseCost: { gene: 2900, atp: 2350, biomass: 1950 }, scale: 1.36,
      rates: { biomass: 4.25 }, caps: { biomass: 1220 }, carryPct: 0.20, growthAdd: 0.004,
      effectDesc: '生物质 +4.25/秒 · 生物质上限 +1220 · 承载力 K +20% · 繁殖提速',
      unlockCond: { type: 'realm', realm: 'plant_adv' }
    },
    {
      id: 'plt_bark_resin', eraTier: 3, realm: 'plant_adv',
      name: '木栓厚皮与次生毒腺', tag: '抗灾护甲',
      desc: '木栓化厚树皮与树脂防线封存养分、抗寒抗火，守住撞击核冬天的生命火种。',
      baseCost: { gene: 3350, atp: 2750, biomass: 2350 }, scale: 1.37,
      defenseLv: 5, capAllPct: 0.26,
      effectDesc: '抗逆护甲 +5 · 全储备上限 +26%',
      unlockCond: { type: 'realm', realm: 'plant_adv' }
    },
    {
      id: 'plt_woodwide_sig', eraTier: 3, realm: 'plant_adv',
      name: '化学信号与菌根互网', tag: '林网智识',
      desc: '整座森林通过根系电化学脉冲彼此通报险情与调配养分，唤醒植物群体智能。',
      baseCost: { gene: 3850, atp: 3150, biomass: 2650 }, scale: 1.37,
      rates: { gene: 3.55 }, caps: { gene: 1220 }, globalPct: 0.10,
      effectDesc: '遗传 +3.55/秒 · 遗传上限 +1220 · 总产出 +10%',
      unlockCond: { type: 'realm', realm: 'plant_adv' }
    },

    // ---------- Tier 3 · 巨型分解菌网（4 座，含地衣定制名） ----------
    {
      id: 'fng_ligninase', eraTier: 3, realm: 'fungi_adv',
      name: '木质素过氧化物酶系', tag: '腐木分解',
      desc: '掌握分解坚硬木质素的生化钥匙，把整片倒伏古林化为取之不尽的生物质与 ATP。',
      baseCost: { gene: 2550, atp: 2000 }, scale: 1.36,
      rates: { biomass: 4.65, atp: 2.80 }, caps: { atp: 970 },
      effectDesc: '生物质 +4.65/秒 · ATP +2.80/秒 · ATP 上限 +970',
      unlockCond: { type: 'realm', realm: 'fungi_adv' }
    },
    {
      id: 'fng_fruiting_body', eraTier: 3, realm: 'fungi_adv',
      name: '巨型子实体群', tag: '孢子拓殖',
      desc: '随季风播撒亿万孢子占领整片大陆，巨幅抬高承载力 K 与菌体储量。',
      baseCost: { gene: 2900, atp: 2350, biomass: 1950 }, scale: 1.36,
      rates: { biomass: 3.75, gene: 1.60 }, caps: { biomass: 1220 }, carryPct: 0.20, growthAdd: 0.004,
      effectDesc: '生物质 +3.75/秒 · 遗传 +1.60/秒 · 生物质上限 +1220 · 承载力 K +20% · 繁殖提速',
      unlockCond: { type: 'realm', realm: 'fungi_adv' }
    },
    {
      id: 'fng_antimicrobial', eraTier: 3, realm: 'fungi_adv',
      name: '多环抗菌护域', tag: '极端护甲',
      desc: '向周边领地布下精准化学屏障，大幅削弱外部竞争与地质剧变冲击。',
      baseCost: { gene: 3350, atp: 2700, biomass: 2350 }, scale: 1.37,
      defenseLv: 5, capAllPct: 0.25,
      effectDesc: '抗逆护甲 +5 · 全储备上限 +25%',
      unlockCond: { type: 'realm', realm: 'fungi_adv' }
    },
    {
      id: 'fng_bioelectric_net', eraTier: 3, realm: 'fungi_adv',
      name: '林下生物电菌网', tag: '菌网智脑',
      desc: '覆盖大陆地底的生物电脉冲菌丝互联网，最终整合出广域真菌集群意识。',
      baseCost: { gene: 3850, atp: 3100, biomass: 2650 }, scale: 1.37,
      rates: { gene: 3.65 }, caps: { gene: 1240 }, globalPct: 0.10,
      effectDesc: '遗传 +3.65/秒 · 遗传上限 +1240 · 总产出 +10%',
      unlockCond: { type: 'realm', realm: 'fungi_adv' }
    }
  ];

  // =========================================================================
  // 3. 17 组互斥物种进化分叉组（严格不含细胞期早期分叉！从生物界大分化起步）
  // =========================================================================
  const EVO_GROUPS = {
    kingdom:        { id: 'kingdom',        title: '生命大分岔 · 走哪条生命之路', big: true },
    body_plan:      { id: 'body_plan',      kingdom: 'animal', title: '动物分岔 · 身体蓝图', big: true },
    ceph_life:      { id: 'ceph_life',      kingdom: 'animal', title: '头足类 · 独居还是群居', final: true },
    arthro_way:     { id: 'arthro_way',     kingdom: 'animal', title: '节肢动物 · 留海还是登陆' },
    arthro_land:    { id: 'arthro_land',    kingdom: 'animal', title: '登陆节肢 · 六条腿还是八条腿' },
    insect_life:    { id: 'insect_life',    kingdom: 'animal', title: '昆虫 · 怎么过日子', final: true },
    tetrapod_egg:   { id: 'tetrapod_egg',   kingdom: 'animal', title: '四足动物 · 怎么生孩子' },
    amniote_line:   { id: 'amniote_line',   kingdom: 'animal', title: '羊膜动物 · 走哪一支' },
    mammal_order:   { id: 'mammal_order',   kingdom: 'animal', title: '哺乳动物 · 去哪里讨生活' },
    primate_line:   { id: 'primate_line',   kingdom: 'animal', title: '灵长类 · 最后一步', final: true },
    carnivora_line: { id: 'carnivora_line', kingdom: 'animal', title: '食肉类 · 最后一步', final: true },
    sauro_line:     { id: 'sauro_line',     kingdom: 'animal', title: '蜥形类 · 走哪一支' },
    reptile_line:   { id: 'reptile_line',   kingdom: 'animal', title: '爬行类 · 最后一步', final: true },
    plant_way:      { id: 'plant_way',      kingdom: 'plant',  title: '植物分岔 · 留海还是登陆', big: true },
    plant_form:     { id: 'plant_form',     kingdom: 'plant',  title: '维管植物 · 长成什么样' },
    fungi_way:      { id: 'fungi_way',      kingdom: 'fungi',  title: '真菌分岔 · 找谁过日子', big: true },
    fungi_form:     { id: 'fungi_form',     kingdom: 'fungi',  title: '真菌 · 地下还是地上' }
  };

  // =========================================================================
  // 4. 101 个数据驱动古生物进化节点（完整覆盖 40 亿年前冥古宙 → 新生代 23 个终点物种）
  //    所有节点 effects 仅作用于 Era 0 自身，进入 Era 1 绝不携带跨时代额外加成！
  // =========================================================================
  const EVO_NODES = [
    // ---------- 细胞时代（全物种 100% 统一线性/汇聚历程，0 早熟分叉！） ----------
    {
      id: 'lipid_vesicle', kind: 'tech', route: 'cell', tier: 1,
      name: '形成细胞', prereqs: [], cost: { gene: 24 },
      desc: '磷脂分子围合出完整原始细胞外壳：解锁「自催化核酶」，手动复制遗传物质基础值翻倍。',
      effects: { click_gene_base: 2 },
      stage: 'protocell', stageLabel: '原初细胞', scene: 'map_ep1_hadean', ageMa: 3900
    },
    {
      id: 'rna_translation', kind: 'tech', route: 'cell', tier: 2,
      name: '原核代谢与跨膜供能', prereqs: ['lipid_vesicle'], cost: { gene: 60 },
      desc: '密码子翻译与跨膜质子梯度成形：解锁「ATP」能量货币、手动合能与「跨膜质子泵」！',
      unlockRes: ['atp'],
      stage: 'prokaryote', stageLabel: '原核细胞', scene: 'map_ep2_archean', ageMa: 3700
    },
    {
      id: 'nucleic_replication', kind: 'tech', route: 'cell', tier: 2,
      name: '双螺旋复制酶', prereqs: ['lipid_vesicle'], cost: { gene: 135, atp: 28 },
      desc: '遗传物质升级为「双螺旋基因」：手动合成 ATP 耗费 -28%、产出 +45%，遗传产出 +15%。',
      effects: { atp_click_cost: 0.72, atp_click_gain: 1.45, rate_gene: 1.15 },
      stage: 'prokaryote', stageLabel: '稳定基因', scene: 'map_ep2_archean', ageMa: 3700
    },
    {
      id: 'innate_immunity', kind: 'tech', route: 'cell', tier: 3,
      name: '先天防御与修复酶', prereqs: ['rna_translation'], cost: { gene: 210, atp: 65 },
      desc: '核酸修复酶抵御氧化断链与噬菌体侵袭：大考环境损耗 -15%，全资源储备上限 +12%。',
      effects: { drain: 0.85, cap_all: 1.12 },
      ageMa: 3400
    },
    {
      id: 'motility', kind: 'tech', route: 'cell', tier: 3,
      name: '摆尾游动', prereqs: ['rna_translation', 'nucleic_replication'], cost: { gene: 270, atp: 95 },
      desc: '分子马达驱动原生质冲出海底热泉窄域、迈向「浅海光亮带」（K 150 → 1,600），解锁「鞭毛与微管骨架」！',
      ageMa: 3300
    },
    {
      id: 'eukaryote', kind: 'tech', route: 'cell', tier: 4, minPop: 1200,
      name: '真核细胞', prereqs: ['innate_immunity', 'motility'], cost: { gene: 540, atp: 220 },
      desc: '细胞内膜系区室化，遗传升阶为「真核染色体」：全上限 +30%，并迎战蓝藻游离氧引爆的【大氧化毒潮】！（需活体种群 N ≥ 1,200）',
      effects: { cap_all: 1.3 },
      stage: 'eukaryote', stageLabel: '真核细胞', scene: 'map_ep3_proterozoic', ageMa: 2150,
      cataclysm: 'great_oxidation'
    },
    {
      id: 'antioxidant_enzymes', kind: 'tech', route: 'cell', tier: 4,
      name: '抗氧化酶系', prereqs: ['eukaryote'], cost: { gene: 460, atp: 210 },
      desc: '演化出超氧化物歧化酶 (SOD) 与过氧化氢酶清除氧自由基：【大氧化毒潮】氧化压制 -25%、环境抽血 -30%，全资源上限 +10%。',
      effects: { cap_all: 1.10 },
      stageLabel: '抗氧化真核', ageMa: 2100
    },
    {
      id: 'peroxisome_envelope', kind: 'tech', route: 'cell', tier: 4,
      name: '过氧化物酶体与核膜加固', prereqs: ['antioxidant_enzymes'], cost: { gene: 580, atp: 280 },
      desc: '以双层核膜与过氧化物酶体隔离活性氧保护真核染色体：抗逆护甲 +3（直达大氧化基准 Lv.5）、遗传储备上限 +18%。',
      effects: { armor_bonus: 3, cap_gene: 1.18 },
      stageLabel: '护核真核', ageMa: 2050
    },
    {
      id: 'phagocytosis_vesicle', kind: 'tech', route: 'cell', tier: 5,
      name: '胞吞囊泡与内吞膜系', prereqs: ['peroxisome_envelope'], cost: { gene: 680, atp: 340 },
      desc: '细胞膜具备内陷包裹外源好氧细菌的结构前提：手动催化 +25%、遗传与 ATP 产出 +12%。',
      effects: { click: 1.25, rate_gene: 1.12, rate_atp: 1.12 },
      stageLabel: '胞吞真核', ageMa: 2000
    },
    {
      id: 'aerobic_respiration', kind: 'tech', route: 'cell', tier: 5,
      minOxygen: 7.5,
      name: '有氧呼吸（内共生）', prereqs: ['phagocytosis_vesicle'], cost: { gene: 820, atp: 440 },
      desc: '在高氧选择压下收编好氧细菌：「跨膜质子泵」原地升维为「内共生线粒体」（产率与上限翻倍），彻底免疫【大氧化毒潮】扣血与压制，峰期 ATP 反增至高 +45%！（需大气 O₂ ≥ 7.5%）',
      stageLabel: '有氧呼吸', ageMa: 1950
    },
    {
      id: 'sexual_reproduction', kind: 'tech', route: 'cell', tier: 5,
      requiresCataclysm: 'great_oxidation',
      name: '有性生殖与减数分裂', prereqs: ['aerobic_respiration'], cost: { gene: 880, atp: 520 },
      desc: '渡过大氧化纪元后的元古宙大飞跃！同源染色体交换重组令基因多样性井喷（遗传产出 +18%、全上限 +15%），正式开启「生命大分岔」！',
      effects: { rate_gene: 1.18, cap_all: 1.15 },
      stageLabel: '元古宙真核', ageMa: 1500
    },

    // ---------- 生命大分岔（渡过大氧化与有性生殖后的首个分叉，决定三界生态位法则！） ----------
    {
      id: 'kingdom_animal', kind: 'fork', group: 'kingdom', route: 'animal', tier: 6, setsKingdom: 'animal',
      name: '动物 · 吞噬捕食', prereqs: ['sexual_reproduction'], cost: { gene: 1100, atp: 680 },
      desc: '走上高能异养捕食与神经运动之路，生态位增效 +10%，以庞大活体种群与主动催化撬动爆发性成长。',
      effects: { click: 1.2, loot: 1.2, rate_gene: 0.96 },
      pro: '高能异养生态位 +10%、手动催化与采获 +20%', con: '大考峰期需备齐护甲与血包硬扛', ageMa: 1200
    },
    {
      id: 'kingdom_plant', kind: 'fork', group: 'kingdom', route: 'plant', tier: 6, setsKingdom: 'plant',
      name: '植物 · 叶绿体光合', prereqs: ['sexual_reproduction'], cost: { gene: 1100, atp: 680 },
      desc: '收编光合蓝藻直吃行星「表层日照 %」并持续推高大气 O₂，拥有丰沛 ATP 与稳健代谢。',
      effects: { rate_atp: 1.16, rate_gene: 1.06, click: 0.88 },
      pro: '直吃表层日照增效（最高 +24%）、ATP +16%', con: '冰封/撞击尘埃遮蔽日照时减产、点击 -12%', ageMa: 1200
    },
    {
      id: 'kingdom_fungi', kind: 'fork', group: 'kingdom', route: 'fungi', tier: 6, setsKingdom: 'fungi',
      name: '真菌 · 几丁质腐生', prereqs: ['sexual_reproduction'], cost: { gene: 1100, atp: 680 },
      desc: '筑起几丁质细胞壁分泌胞外酶稳态分解：每逢大灭绝峰期万物凋零，反而是真菌的腐生免疫狂欢！',
      effects: { cap_all: 1.12, loot: 1.25, rate_atp: 0.94 },
      pro: '大考峰期生态位飙升 +32%、全上限 +12%、撞击免疫狂欢（至高 +18%）', con: '早期常规供能略缓（ATP -6%）', ageMa: 1200
    },

    // ==================== 动物路线（16 物种） ====================
    {
      id: 'multicellular', kind: 'tech', route: 'animal', kingdom: 'animal', tier: 7, minPop: 2400,
      name: '多细胞动物', prereqs: ['kingdom_animal'], cost: { gene: 1750, atp: 1150 },
      desc: '迈入多细胞时代！解锁「生物质」、Tier 2 寒武纪早期躯体与生态带③「寒武纪浅礁与深渊」（K → 18,000）！（需先扩 K 使活体种群 N ≥ 2,400）',
      unlockRes: ['biomass'], flags: ['multicell'],
      stage: 'multicell', stageLabel: '多细胞动物', scene: 'map_ep4_cambrian', ageMa: 750
    },
    // 寒武纪身体蓝图 3 选 1
    {
      id: 'bp_mollusc', group: 'body_plan', prereqs: ['multicellular'], mix: 'dp', flags: ['neural'],
      name: '软体动物', desc: '身躯柔软、背覆护壳在海底爬行。后续通向头足类：章鱼族 / 乌贼族。',
      effects: { cap_all: 1.08, drain: 0.75, click: 0.92 }, pro: '有壳护身', con: '行动偏慢',
      stage: 'mollusc', stageLabel: '软体动物', scene: 'map_ep4_cambrian', ageMa: 530
    },
    {
      id: 'bp_arthropod', group: 'body_plan', prereqs: ['multicellular'], mix: 'dp', flags: ['neural'],
      name: '节肢动物', desc: '体表分化出分节硬甲与多对附肢。后续通向甲壳蟹族、昆虫或蛛形类。',
      effects: { rate_protein: 1.14, scale: 0.97, rate_rna: 0.94 }, pro: '硬甲分节', con: '甲壳费料',
      stage: 'arthropod', stageLabel: '节肢动物', scene: 'map_ep4_cambrian', ageMa: 530
    },
    {
      id: 'bp_chordate', group: 'body_plan', prereqs: ['multicellular'], mix: 'dp', flags: ['neural'],
      name: '脊索动物', desc: '背部演化出柔韧脊索，游得又快又稳。后续通向鱼类、两栖、恐龙、鸟与哺乳类。',
      effects: { rate_biomass: 1.16, cap_all: 0.96 }, pro: '流线高速', con: '缺乏护甲',
      stage: 'chordate', stageLabel: '脊索动物', scene: 'map_ep4_cambrian', ageMa: 530
    },

    // ---- 软体 → 头足类 → 章鱼族 / 乌贼族 ----
    {
      id: 'mol_shell', prereqs: ['bp_mollusc'], mix: 'pa',
      name: '浮力外壳', desc: '壳内隔出气室，像潜水艇一般自由上浮下沉。',
      effects: { rate_atp: 1.12 }, stage: 'nautiloid', stageLabel: '鹦鹉螺', scene: 'map_ord_cephalopod_reef', ageMa: 485
    },
    {
      id: 'mol_cephalopod', prereqs: ['mol_shell'], mix: 'pab',
      name: '头足类 · 鞘化脱壳', desc: '将沉重外甲内化为鞘骨改靠喷水高速推进，腕足愈发灵巧（步入 Tier 3 海洋进阶躯体，触发【古生代全球大冰封】）。',
      effects: { click: 1.2, rate_biomass: 1.1 }, stage: 'cephalopod', stageLabel: '头足类', ageMa: 445
    },
    {
      id: 'mol_brain', prereqs: ['mol_cephalopod'], mix: 'dab',
      name: '大脑与腕足', desc: '主脑扩张，每条腕足都长出独立神经节协同干活。',
      effects: { rate_dna: 1.14 }, stage: 'cephalopod_brain', stageLabel: '分布式腕足脑', ageMa: 340
    },
    {
      id: 'mol_skin', prereqs: ['mol_brain'], mix: 'dpb',
      name: '变色皮肤', desc: '皮肤遍布色素小囊瞬息拟态伪装（步入终阶前夜，触发【末日小行星撞击】）。',
      effects: { loot: 1.18, drain: 0.75 }, stage: 'cephalopod_skin', stageLabel: '变色伪装', scene: 'map_ocean_den', ageMa: 66
    },
    {
      id: 'leaf_octigoran', group: 'ceph_life', prereqs: ['mol_skin'], mix: 'dpab', isLeaf: true, species: 'octigoran',
      name: '独居 · 八腕巧手（章鱼族）', desc: '栖居深海石洞，八条腕足精密操控工具与热泉压差。',
      effects: { click: 1.15, loot: 0.9 }, pro: '八腕巧手', con: '独居少群（采获 -10%）', habitat: 'water', ageMa: 20
    },
    {
      id: 'leaf_teuthid', group: 'ceph_life', prereqs: ['mol_skin'], mix: 'dpab', isLeaf: true, species: 'teuthid',
      name: '群居 · 发光交流（乌贼族）', desc: '成群巡游礁海，以瞬息闪烁的体表生物荧光编织语言。',
      effects: { global: 1.05, rate_rna: 1.1, click: 0.9 }, pro: '发光交流', con: '身躯偏软', habitat: 'water', ageMa: 20
    },

    // ---- 节肢 → 留海甲壳(蟹族) | 登陆气管(昆虫[蚁/螳螂] / 蛛形[蛛族]) ----
    {
      id: 'arth_sea', group: 'arthro_way', prereqs: ['bp_arthropod'], mix: 'pa',
      name: '留在海里 · 甲壳类', desc: '留在海洋演化厚重甲壳（步入 Tier 3 海洋进阶躯体，触发【古生代全球大冰封】），通向蟹族。',
      effects: { cap_all: 1.1, drain: 0.7, click: 0.9 }, pro: '甲厚安全', con: '略显笨重',
      stage: 'crustacean', stageLabel: '甲壳类', habitat: 'water', scene: 'map_ord_cephalopod_reef', ageMa: 445
    },
    {
      id: 'arth_land', group: 'arthro_way', prereqs: ['bp_arthropod'], mix: 'pab',
      name: '登陆 · 气管呼吸', desc: '演化出细密气管直吸空气爬上潮汐滩涂（步入 Tier 3 陆地进阶躯体，触发【古生代全球大冰封】），通向昆虫或蛛形类。',
      effects: { rate_biomass: 1.14, rate_atp: 1.08, cap_all: 0.94 }, pro: '率先登岸', con: '初期怕干',
      stage: 'arthropod_land', stageLabel: '节肢登陆', habitat: 'land', scene: 'map_sil_tidal', ageMa: 430
    },
    {
      id: 'crust_armor', prereqs: ['arth_sea'], mix: 'pb',
      name: '钙化硬壳', desc: '从海水中沉积碳酸钙，甲壳坚硬如岩：抗逆护甲 +4，遗传产率 +8%。',
      effects: { armor_bonus: 4, rate_gene: 1.08 }, stage: 'crustacean_armor', stageLabel: '钙化硬壳', ageMa: 360
    },
    {
      id: 'crust_tide', prereqs: ['crust_armor'], mix: 'dpb',
      name: '潮汐筑巢', desc: '在潮间礁石间堆筑石巢，随潮汐进退（步入终阶前夜，触发【末日小行星撞击】）。',
      effects: { rate_dna: 1.12, cap_all: 1.06 }, stage: 'crustacean_den', stageLabel: '潮汐筑巢', scene: 'map_sil_tidal', ageMa: 66
    },
    {
      id: 'leaf_carcinid', prereqs: ['crust_tide'], mix: 'dpab', isLeaf: true, species: 'carcinid',
      name: '蟹族 · 大钳与石巢', desc: '双螯既能精准加工也能强悍防卫，建起坚固的海底石巢聚落。',
      effects: { cap_all: 1.06, loot: 1.12 }, habitat: 'water', scene: 'map_ocean_den', ageMa: 20
    },
    {
      id: 'arth_insect', group: 'arthro_land', prereqs: ['arth_land'], mix: 'pab',
      name: '六条腿 · 昆虫', desc: '身躯分为头胸腹三段，六足疾行且繁衍极快。',
      effects: { rate_biomass: 1.12, scale: 0.97, cap_all: 0.94 }, pro: '繁衍迅捷', con: '个体偏小',
      stage: 'insect', stageLabel: '昆虫', ageMa: 400
    },
    {
      id: 'arth_arachnid', group: 'arthro_land', prereqs: ['arth_land'], mix: 'pab',
      name: '八条腿 · 蛛形类', desc: '八条长足配毒螯潜伏暗处设伏捕猎。',
      effects: { loot: 1.25, click: 1.12, rate_biomass: 0.92 }, pro: '伏击大师', con: '繁衍偏慢',
      stage: 'arachnid', stageLabel: '蛛形类', ageMa: 400
    },
    {
      id: 'insect_wings', prereqs: ['arth_insect'], mix: 'pa',
      name: '长出翅膀', desc: '背部演化出两对薄翅，成为地球第一批翱翔天空的生命。',
      effects: { rate_atp: 1.14, click: 1.12 }, stage: 'insect_wing', stageLabel: '有翅昆虫', scene: 'map_carb_swamp', ageMa: 320
    },
    {
      id: 'insect_meta', prereqs: ['insect_wings'], mix: 'dab',
      name: '变态发育与特化附肢', desc: '演化出多样变态发育（全变态/渐变态）与特化捕食/社会口器（步入终阶前夜，触发【末日小行星撞击】）。',
      effects: { rate_biomass: 1.14 }, stage: 'insect_meta', stageLabel: '特化昆虫', scene: 'map_perm_basin', ageMa: 66
    },
    {
      id: 'leaf_antid', group: 'insect_life', prereqs: ['insect_meta'], mix: 'dpab', isLeaf: true, species: 'antid',
      name: '群居 · 完全变态蚁巢（蚁族）', desc: '完全变态幼成错位、千万个体靠信息素高度分工筑巢，秩序井然。',
      effects: { global: 1.06, scale: 0.96, click: 0.9 }, pro: '分工协作', con: '单体较弱', scene: 'map_meso_forest', ageMa: 20
    },
    {
      id: 'leaf_mantis', group: 'insect_life', prereqs: ['insect_meta'], mix: 'dpab', isLeaf: true, species: 'mantis',
      name: '独居 · 渐变态镰刀猎手（螳螂族）', desc: '渐变态若虫直入伏击、前肢特化为迅捷镰刀，精准一击必中。',
      effects: { click: 1.2, loot: 1.18, global: 0.96 }, pro: '快刀伏击', con: '独来独往', scene: 'map_meso_forest', ageMa: 20
    },
    {
      id: 'spider_silk', prereqs: ['arth_arachnid'], mix: 'pa',
      name: '吐丝', desc: '腹部纺器吐出高强度蛋白丝，用于护卵、垂降与筑巢。',
      effects: { cap_all: 1.08 }, stage: 'arachnid_silk', stageLabel: '吐丝', scene: 'map_carb_swamp', ageMa: 340
    },
    {
      id: 'spider_web', prereqs: ['spider_silk'], mix: 'dab',
      name: '织网', desc: '以蛋白丝编织精密力学陷阱网拦截飞虫（步入终阶前夜，触发【末日小行星撞击】）。',
      effects: { loot: 1.18, rate_dna: 1.1 }, stage: 'arachnid_web', stageLabel: '织网', scene: 'map_perm_basin', ageMa: 66
    },
    {
      id: 'leaf_arachnid', prereqs: ['spider_web'], mix: 'dpab', isLeaf: true, species: 'arachnid',
      name: '蛛族 · 丝线巧手', desc: '以丝编绳、织网、搭桥，结构工程与耐性俱是一流。',
      effects: { loot: 1.12, click: 1.1 }, scene: 'map_meso_forest', ageMa: 20
    },

    // ---- 脊索 → 有颌鱼 → 肉鳍鱼 → 提塔利克登陆 → 两栖(绿螈) | 羊膜卵(合弓→哺乳 / 蜥形→爬行/恐龙→鸟/翼龙) ----
    {
      id: 'jawed_fish', prereqs: ['bp_chordate'], mix: 'dp',
      name: '有颌鱼 · 长出下巴', desc: '鳃弓演化出强力开合颌骨称霸古海，捕食代谢跃升。',
      effects: { click: 1.15, rate_protein: 1.1 }, stage: 'fish', stageLabel: '有颌鱼', scene: 'map_ord_cephalopod_reef', ageMa: 440
    },
    {
      id: 'lobe_fin', prereqs: ['jawed_fish'], mix: 'pab',
      name: '肉鳍鱼 · 鳍里长骨头', desc: '胸腹鳍内长出承重骨骼，可在浅水滩底撑起身体爬行。',
      effects: { rate_biomass: 1.12, rate_dna: 1.1 }, stage: 'lobe_fish', stageLabel: '肉鳍鱼', scene: 'map_ep5_devonian', ageMa: 410
    },
    {
      id: 'tetrapod_land', prereqs: ['lobe_fin'], mix: 'dab',
      name: '登陆 · 提塔利克', desc: '长出颈部与四肢雏形，首次探出水面呼吸空气（步入 Tier 3 陆地进阶躯体，触发【古生代全球大冰封】）。',
      effects: { rate_atp: 1.08, cap_all: 1.06 }, stage: 'tetrapod', stageLabel: '四足鱼登陆', habitat: 'land', ageMa: 375
    },
    {
      id: 'tet_amphibian', group: 'tetrapod_egg', prereqs: ['tetrapod_land'], mix: 'pab',
      name: '水里产卵 · 两栖类', desc: '幼体栖水、成体登岸，湿润皮肤辅助呼吸，通向绿螈族。',
      effects: { rate_rna: 1.12, rate_biomass: 1.1, cap_all: 0.94 }, pro: '水陆双栖', con: '离不开水边',
      stage: 'amphibian', stageLabel: '两栖类', habitat: 'land', scene: 'map_carb_swamp', ageMa: 340
    },
    {
      id: 'tet_amniote', group: 'tetrapod_egg', prereqs: ['tetrapod_land'], mix: 'dab',
      name: '带壳的蛋 · 羊膜卵', desc: '羊膜与硬壳锁住胚胎水分，彻底告别水体迈向广袤内陆！',
      effects: { cap_all: 1.1, rate_atp: 1.06, rate_protein: 0.93 }, pro: '彻底征服陆地', con: '繁育耗料',
      stage: 'amniote', stageLabel: '羊膜动物', habitat: 'land', scene: 'map_carb_swamp', ageMa: 312
    },
    {
      id: 'amph_skin', prereqs: ['tet_amphibian'], mix: 'pa',
      name: '会呼吸的皮肤', desc: '半透湿皮直接进行气体交换，泥泽与溪流皆可久居。',
      effects: { rate_atp: 1.08 }, stage: 'amphibian_skin', stageLabel: '湿皮呼吸', ageMa: 280
    },
    {
      id: 'amph_algae', prereqs: ['amph_skin'], mix: 'dab',
      name: '皮里住进绿藻', desc: '让光合绿藻共生于半透皮肤中（步入终阶前夜，触发【末日小行星撞击】）。',
      effects: { rate_rna: 1.12, rate_biomass: 1.08 }, stage: 'amphibian_algae', stageLabel: '藻类共生', ageMa: 66
    },
    {
      id: 'leaf_chlorosalamander', prereqs: ['amph_algae'], mix: 'dpab', isLeaf: true, species: 'chlorosalamander',
      name: '绿螈族 · 晒太阳回血', desc: '表皮绿藻供能省粮，断肢还能惊人再生。',
      effects: { rate_atp: 1.08, cap_all: 1.06 }, scene: 'map_meso_forest', ageMa: 20
    },
    {
      id: 'am_synapsid', group: 'amniote_line', prereqs: ['tet_amniote'], mix: 'dab',
      name: '合弓类 · 似哺乳爬行动物', desc: '牙齿分化且体温趋于恒定，是全体哺乳动物的远祖。',
      effects: { rate_atp: 1.08, click: 1.08, rate_biomass: 0.93 }, pro: '代谢高能', con: '耗能偏大',
      stage: 'synapsid', stageLabel: '合弓类', scene: 'map_perm_basin', ageMa: 280
    },
    {
      id: 'am_sauropsid', group: 'amniote_line', prereqs: ['tet_amniote'], mix: 'dpb',
      name: '蜥形类 · 鳞片护身', desc: '角质鳞甲极度耐旱，通向爬行类、恐龙→鸟类与翼龙。',
      effects: { cap_all: 1.08, drain: 0.75, rate_biomass: 1.08, rate_atp: 0.93 }, pro: '鳞甲耐旱', con: '初期畏寒',
      stage: 'sauropsid', stageLabel: '蜥形类', scene: 'map_perm_basin', ageMa: 280
    },
    {
      id: 'mammal', prereqs: ['am_synapsid'], mix: 'dpb',
      name: '哺乳动物 · 喂奶长毛', desc: '毛发保温配哺乳育幼，恒温代谢令群落在剧变气候中稳健兴盛。',
      effects: { global: 1.06, rate_dna: 1.1 }, stage: 'mammal', stageLabel: '哺乳动物', scene: 'map_meso_forest', ageMa: 210
    },
    {
      id: 'mam_primate', group: 'mammal_order', prereqs: ['mammal'], mix: 'dpab',
      name: '上树 · 灵长类', desc: '攀上树冠演化出抓握五指与双眼立体视觉（步入终阶前夜，触发【末日小行星撞击】）。',
      effects: { rate_dna: 1.12, click: 1.08, rate_biomass: 0.93 }, pro: '手巧脑大', con: '成长偏慢',
      stage: 'primate', stageLabel: '灵长类', scene: 'map_ceno_grassland', ageMa: 66
    },
    {
      id: 'mam_carnivora', group: 'mammal_order', prereqs: ['mammal'], mix: 'dpab',
      name: '打猎 · 食肉类', desc: '裂齿利爪配敏锐嗅觉，以主动围猎立足大地（步入终阶前夜，触发【末日小行星撞击】）。',
      effects: { click: 1.18, loot: 1.18, rate_rna: 0.93 }, pro: '尖牙利爪', con: '代谢耗粮',
      stage: 'carnivore', stageLabel: '食肉类', scene: 'map_ceno_grassland', ageMa: 66
    },
    {
      id: 'mam_cetacean', group: 'mammal_order', prereqs: ['mammal'], mix: 'dpab',
      name: '重返古海 · 鲸豚先祖', desc: '沿海两栖哺乳先祖顺势下水演化鳍状肢，切换至 Tier 3 海洋进阶躯体（步入终阶前夜，迎战【末日小行星撞击】）。',
      effects: { cap_all: 1.1, rate_rna: 1.08, rate_protein: 0.93 }, pro: '深海缓冲避险', con: '告别陆地',
      stage: 'cetacean', stageLabel: '古海鲸豚', habitat: 'water', scene: 'map_ceno_coast', ageMa: 66
    },
    {
      id: 'leaf_homo_sapiens', group: 'primate_line', prereqs: ['mam_primate'], mix: 'dpab', isLeaf: true, species: 'homo_sapiens',
      name: '走出草原 · 人类', desc: '直立双足解放灵巧双手，开启工具、语言与社会协作纪元。',
      effects: { global: 1.05, click: 0.92 }, pro: '泛用创造', con: '缺乏利爪', ageMa: 0.3
    },
    {
      id: 'leaf_homo_borealis', group: 'primate_line', prereqs: ['mam_primate'], mix: 'dpab', isLeaf: true, species: 'homo_borealis',
      name: '留在冰原 · 冰原人', desc: '定居高纬冰缘，体格敦实厚重且代谢稳健（觉醒后享极寒免疫）。',
      effects: { cap_all: 1.08, global: 1.06, rate_biomass: 0.94 }, pro: '厚重储能与极寒血脉', con: '热量消耗高', ageMa: 0.4
    },
    {
      id: 'leaf_lupine', group: 'carnivora_line', prereqs: ['mam_carnivora'], mix: 'dpab', isLeaf: true, species: 'lupine',
      name: '成群打猎 · 狼族', desc: '以家族集群嚎叫协同围猎，纪律与耐力惊人。',
      effects: { loot: 1.18, rate_rna: 0.95 }, pro: '群体围猎', con: '不善农耕', ageMa: 1.0
    },
    {
      id: 'leaf_felid', group: 'carnivora_line', prereqs: ['mam_carnivora'], mix: 'dpab', isLeaf: true, species: 'felid',
      name: '夜里伏击 · 猫族', desc: '夜视敏锐、身手矫健，擅长精准突袭与灵活技艺。',
      effects: { click: 1.2, cap_all: 0.96 }, pro: '夜视伏击', con: '不喜繁重苦役', ageMa: 1.0
    },
    {
      id: 'leaf_cetacean', prereqs: ['mam_cetacean'], mix: 'dpab', isLeaf: true, species: 'cetacean',
      name: '鲸豚族 · 远海歌者', desc: '始新世后彻底称霸远洋，以巨大脑容与跨洋低频声呐合唱构筑海洋声学文明。',
      effects: { rate_rna: 1.08, global: 1.04 }, habitat: 'water', scene: 'map_ceno_coast', ageMa: 5
    },
    {
      id: 'sau_reptile', group: 'sauro_line', prereqs: ['am_sauropsid'], mix: 'dpb',
      name: '低耗变温 · 鳞龙与龟鳖', desc: '鳞龙与龟鳖支系凭低耗能变温策略横跨中生代，直面【末日小行星撞击】大考！',
      effects: { cap_all: 1.08, drain: 0.75, click: 0.92 }, pro: '极度省粮', con: '行动迟缓',
      stage: 'reptile', stageLabel: '爬行类', ageMa: 66
    },
    {
      id: 'sau_dinosaur', group: 'sauro_line', prereqs: ['am_sauropsid'], mix: 'dab',
      name: '站起来跑 · 恐龙', desc: '直立四肢步态高速奔跑，称霸中生代大地，全面拉升群落代谢。',
      effects: { global: 1.07, rate_biomass: 1.1, rate_atp: 0.93 }, pro: '中生代霸主', con: '体型耗能大',
      stage: 'dinosaur', stageLabel: '恐龙', scene: 'map_meso_forest', ageMa: 230
    },
    {
      id: 'sau_pterosaur', group: 'sauro_line', prereqs: ['am_sauropsid'], mix: 'pab',
      name: '张开皮翼 · 翼龙', desc: '超长指骨撑起翼膜，成为最早翱翔天际的脊椎动物（面对终阶【末日小行星撞击】时将更严峻！）。',
      effects: { rate_atp: 1.1, click: 1.12, cap_all: 0.94 }, pro: '率先飞天', con: '撞击危机最严峻',
      stage: 'pterosaur', stageLabel: '翼龙', scene: 'map_meso_forest', ageMa: 228
    },
    {
      id: 'leaf_gecko', group: 'reptile_line', prereqs: ['sau_reptile'], mix: 'dpab', isLeaf: true, species: 'gecko',
      name: '爬墙变色 · 壁虎族', desc: '微米级吸盘足掌攀行绝壁，体表隐匿变色。',
      effects: { drain: 0.8, click: 1.12 }, pro: '攀岩伪装', con: '畏惧严寒', scene: 'map_ceno_grassland', ageMa: 20
    },
    {
      id: 'leaf_tortoisan', group: 'reptile_line', prereqs: ['sau_reptile'], mix: 'dpab', isLeaf: true, species: 'tortoisan',
      name: '背上硬壳 · 陆龟族', desc: '背负厚重骨甲长寿沉稳，擅长深层筑城与采石。',
      effects: { cap_all: 1.1, global: 0.96 }, pro: '重甲长寿', con: '节奏沉缓', scene: 'map_ceno_grassland', ageMa: 20
    },
    {
      id: 'bird', prereqs: ['sau_dinosaur'], mix: 'dpab',
      name: '羽毛与翅膀 · 鸟类', desc: '带羽恐龙支系挺过晚白垩世演进恒温飞翼（步入终阶前夜，触发【末日小行星撞击】）。',
      effects: { rate_atp: 1.12, click: 1.12 }, stage: 'bird', stageLabel: '鸟类', scene: 'map_ceno_grassland', ageMa: 66
    },
    {
      id: 'leaf_corvid', prereqs: ['bird'], mix: 'dpab', isLeaf: true, species: 'corvid',
      name: '鸦族 · 巧嘴智禽', desc: '高密神经元禽脑，善用喙部造物、储粮与高空通商。',
      effects: { rate_dna: 1.1, cap_all: 1.06 }, ageMa: 10
    },
    {
      id: 'ptero_glide', prereqs: ['sau_pterosaur'], mix: 'dpab',
      name: '中空骨与翼膜', desc: '骨骼极端轻量化，乘海岸热气流滑翔千里（步入终阶前夜，迎战【末日小行星撞击】！）。',
      effects: { rate_atp: 1.12, global: 1.04 }, stage: 'pterosaur_glide', stageLabel: '乘风滑翔', scene: 'map_ceno_coast', ageMa: 66
    },
    {
      id: 'leaf_pterosaur', prereqs: ['ptero_glide'], mix: 'dpab', isLeaf: true, species: 'pterosaur',
      name: '翼龙族 · 跨海滑翔', desc: '熬过撞击黑夜的最后翼龙支系，张开巨翼跨越海峡高山。',
      effects: { click: 1.12, rate_atp: 1.08 }, scene: 'map_ceno_coast', ageMa: 20
    },

    // ==================== 植物路线（4 物种） ====================
    {
      id: 'plant_multicell', kind: 'tech', route: 'plant', kingdom: 'plant', tier: 7, minPop: 2400,
      name: '多细胞藻类', prereqs: ['kingdom_plant'], cost: { gene: 1750, atp: 1150 },
      desc: '藻细胞彼此联结成片共沐阳光！解锁「生物质」、Tier 2 多细胞藻植构造与生态带③「寒武纪浅礁与深渊」（K → 18,000）！（需先扩 K 使活体种群 N ≥ 2,400）',
      unlockRes: ['biomass'], flags: ['multicell'],
      stage: 'multicell', stageLabel: '多细胞藻类', scene: 'map_ep4_cambrian', ageMa: 750
    },
    {
      id: 'plant_kelp', group: 'plant_way', prereqs: ['plant_multicell'], mix: 'pa', flags: ['neural'],
      name: '留在海里 · 褐藻巨藻', desc: '独立演化的高光合海洋大型藻（不等鞭毛褐藻分支）扎根浅海岩礁，通向深海巨藻族。',
      effects: { rate_rna: 1.12, rate_atp: 1.08, cap_all: 0.94 }, pro: '绝不缺水', con: '须抗巨浪',
      stage: 'kelp', stageLabel: '海洋巨藻', habitat: 'water', scene: 'map_kelp_forest', ageMa: 480
    },
    {
      id: 'plant_moss', group: 'plant_way', prereqs: ['plant_multicell'], mix: 'pb', flags: ['neural'],
      name: '登陆 · 苔藓', desc: '角质表皮锁水攀上潮湿岸岩，成为陆地第一批绿色拓荒者！',
      effects: { rate_biomass: 1.14, cap_all: 1.06, rate_rna: 0.93 }, pro: '独享陆表阳光', con: '初期畏旱',
      stage: 'land_plant', stageLabel: '登陆苔藓', habitat: 'land', scene: 'map_early_land', ageMa: 470
    },
    {
      id: 'kelp_float', prereqs: ['plant_kelp'], mix: 'pa',
      name: '气囊浮叶', desc: '叶基鼓起气囊托举冠层浮向阳光海面（步入 Tier 3 高阶植物构造，触发【古生代全球大冰封】）。',
      effects: { cap_all: 1.08 }, stage: 'kelp_float', stageLabel: '气囊浮叶', ageMa: 445
    },
    {
      id: 'kelp_forest', prereqs: ['kelp_float'], mix: 'pab',
      name: '海底森林', desc: '连绵巨藻织成海底立体森林，大幅拓展海下光合冠层。',
      effects: { rate_biomass: 1.14, rate_atp: 1.08 }, stage: 'kelp_forest', stageLabel: '海底森林', ageMa: 260
    },
    {
      id: 'kelp_sense', prereqs: ['kelp_forest'], mix: 'dab',
      name: '潮汐感知', desc: '整片巨藻林同步感知潮汐与涌升流节律（步入终阶前夜，触发【末日小行星撞击】）。',
      effects: { rate_dna: 1.12, global: 1.04 }, stage: 'kelp_sense', stageLabel: '潮汐感知', ageMa: 66
    },
    {
      id: 'leaf_laminarian', prereqs: ['kelp_sense'], mix: 'dpab', isLeaf: true, species: 'laminarian',
      name: '巨藻族 · 海底森林', desc: '新生代连绵成片的海底巨藻森林，借生物电共振孕育集体智慧。',
      effects: { cap_all: 1.06, rate_rna: 1.08 }, habitat: 'water', ageMa: 20
    },
    {
      id: 'plant_vascular', prereqs: ['plant_moss'], mix: 'pab',
      name: '维管植物 · 长出茎', desc: '体内分化出输水维管束与木质纤维（步入 Tier 3 高阶植物构造，触发【古生代全球大冰封】）！',
      effects: { rate_biomass: 1.12, rate_rna: 1.1 }, stage: 'vascular', stageLabel: '维管植物', scene: 'map_sil_tidal', ageMa: 415
    },
    {
      id: 'plant_tree', group: 'plant_form', prereqs: ['plant_vascular'], mix: 'dab',
      name: '长成大树', desc: '粗壮木质树干冲向云霄独占整片阳光，通向巨木族。',
      effects: { cap_all: 1.12, scale: 1.04 }, pro: '巍峨高大', con: '成长偏慢',
      stage: 'tree', stageLabel: '树木', scene: 'map_carb_swamp', ageMa: 360
    },
    {
      id: 'plant_succulent', group: 'plant_form', prereqs: ['plant_vascular'], mix: 'dpb',
      name: '肉质储水 · 多肉', desc: '肥厚多汁肉质茎储水抗旱挺进荒漠，通向仙人掌族。',
      effects: { cap_all: 1.06, drain: 0.7, rate_biomass: 0.93 }, pro: '极度耐旱', con: '生长偏慢',
      stage: 'succulent', stageLabel: '多肉植物', scene: 'map_perm_basin', ageMa: 270
    },
    {
      id: 'plant_carnivorous', group: 'plant_form', prereqs: ['plant_vascular'], mix: 'pab',
      name: '会抓虫 · 食虫植物', desc: '叶片特化为捕虫机关在贫瘠湿地补充氮磷，通向捕蝇草族。',
      effects: { click: 1.2, loot: 1.18, cap_all: 0.94 }, pro: '主动捕虫', con: '依赖湿地',
      stage: 'carnivorous_plant', stageLabel: '食虫植物', scene: 'map_meso_forest', ageMa: 110
    },
    {
      id: 'tree_roots', prereqs: ['plant_tree'], mix: 'dpb',
      name: '根系连网', desc: '地下根系互连交换水分、矿质与化学讯号。',
      effects: { global: 1.05, rate_dna: 1.1 }, stage: 'tree_roots', stageLabel: '根系连网', ageMa: 260
    },
    {
      id: 'tree_heart', prereqs: ['tree_roots'], mix: 'dab',
      name: '坚硬心材', desc: '树干核心硬化耐腐抗火（步入终阶前夜，触发【末日小行星撞击】）。',
      effects: { cap_all: 1.08 }, stage: 'tree_heart', stageLabel: '坚硬心材', ageMa: 66
    },
    {
      id: 'leaf_arborean', prereqs: ['tree_heart'], mix: 'dpab', isLeaf: true, species: 'arborean',
      name: '巨木族 · 千年古木', desc: '根系交织成整片古林，长老寿命跨越千年铭记历史。',
      effects: { cap_all: 1.06, rate_dna: 1.08 }, scene: 'map_meso_forest', ageMa: 20
    },
    {
      id: 'succ_store', prereqs: ['plant_succulent'], mix: 'pab',
      name: '厚皮储水', desc: '蜡质厚皮滴水不漏，极端干旱下也能稳稳锁住水分与养分。',
      effects: { cap_all: 1.08 }, stage: 'succ_store', stageLabel: '厚皮储水', ageMa: 180
    },
    {
      id: 'succ_spines', prereqs: ['succ_store'], mix: 'dab',
      name: '叶子变刺', desc: '叶片退化为密布尖刺，既节水又防啃食（步入终阶前夜，触发【末日小行星撞击】）。',
      effects: { drain: 0.75, loot: 1.15 }, stage: 'succ_spines', stageLabel: '叶子变刺', ageMa: 66
    },
    {
      id: 'leaf_cactoid', prereqs: ['succ_spines'], mix: 'dpab', isLeaf: true, species: 'cactoid',
      name: '仙人掌族 · 荒漠储水', desc: '在最炙热干旱的荒漠深扎根脉，一场甘霖足撑数月。',
      effects: { drain: 0.82, cap_all: 1.06 }, scene: 'map_perm_basin', ageMa: 20
    },
    {
      id: 'carn_trap', prereqs: ['plant_carnivorous'], mix: 'pab',
      name: '夹子叶', desc: '双瓣带齿捕虫夹遇触瞬间闭合。',
      effects: { click: 1.15 }, stage: 'carn_trap', stageLabel: '夹子叶', ageMa: 85
    },
    {
      id: 'carn_signal', prereqs: ['carn_trap'], mix: 'dab',
      name: '电信号', desc: '叶脉传导类神经动作电位，反应快若闪电（步入终阶前夜，触发【末日小行星撞击】）。',
      effects: { rate_dna: 1.12 }, stage: 'carn_signal', stageLabel: '电信号', scene: 'map_ceno_grassland', ageMa: 66
    },
    {
      id: 'leaf_dionaean', prereqs: ['carn_signal'], mix: 'dpab', isLeaf: true, species: 'dionaean',
      name: '捕蝇草族 · 电闪捕手', desc: '靠动作电位高速协同的捕食植物智慧体。',
      effects: { click: 1.12, loot: 1.12 }, ageMa: 20
    },

    // ==================== 真菌路线（3 物种） ====================
    {
      id: 'fungi_hyphae', kind: 'tech', route: 'fungi', kingdom: 'fungi', tier: 7, minPop: 2400,
      name: '菌丝', prereqs: ['kingdom_fungi'], cost: { gene: 1750, atp: 1150 },
      desc: '细胞连成细长菌丝四处钻探分解！解锁「生物质」、Tier 2 地下菌丝网络与生态带③「寒武纪浅礁与深渊」（K → 18,000）！（需先扩 K 使活体种群 N ≥ 2,400）',
      unlockRes: ['biomass'], flags: ['multicell'],
      stage: 'multicell', stageLabel: '菌丝体', scene: 'map_ep4_cambrian', ageMa: 750
    },
    {
      id: 'fungi_lichen', group: 'fungi_way', prereqs: ['fungi_hyphae'], mix: 'pa', flags: ['neural'],
      name: '和藻类搭伙 · 地衣', desc: '菌丝包裹绿藻互利共生，光秃岩石与极地皆可存活（完全免疫古生代大冰封，通向地衣族）。',
      effects: { rate_atp: 1.12, cap_all: 1.06, snow_immune: true, rate_biomass: 0.9 }, pro: '大冰封完全免疫', con: '生长偏慢',
      stage: 'lichen', stageLabel: '地衣', habitat: 'land', scene: 'map_early_land', ageMa: 480
    },
    {
      id: 'fungi_land', group: 'fungi_way', prereqs: ['fungi_hyphae'], mix: 'pb', flags: ['neural'],
      name: '登陆 · 腐生', desc: '随早期陆地植物共同登岸分解枯枝残骸，通向地下菌网或伞菌族。',
      effects: { loot: 1.18, rate_biomass: 1.12, rate_atp: 0.93 }, pro: '腐殖丰沛', con: '依赖残骸',
      stage: 'land_fungi', stageLabel: '登陆真菌', habitat: 'land', scene: 'map_early_land', ageMa: 460
    },
    {
      id: 'lichen_rock', prereqs: ['fungi_lichen'], mix: 'pa',
      name: '溶石成土', desc: '分泌有机酸溶蚀裸岩化为地球第一层土壤（步入 Tier 3 进阶真菌构造，触发【古生代全球大冰封】）。',
      effects: { rate_protein: 1.14 }, stage: 'lichen_rock', stageLabel: '溶石成土', ageMa: 420
    },
    {
      id: 'lichen_extreme', prereqs: ['lichen_rock'], mix: 'pab',
      name: '极限求生', desc: '休眠抗干抗冻、逢雨即复生，赋予共生体极高的环境耐受力。',
      effects: { cap_all: 1.1 }, stage: 'lichen_extreme', stageLabel: '极限求生', ageMa: 250
    },
    {
      id: 'lichen_spread', prereqs: ['lichen_extreme'], mix: 'dab',
      name: '粉芽繁殖', desc: '随风播撒菌藻共生粉芽，迅速占领高山与极地（步入终阶前夜，触发【末日小行星撞击】）。',
      effects: { global: 1.05 }, stage: 'lichen_spread', stageLabel: '粉芽繁殖', ageMa: 66
    },
    {
      id: 'leaf_lichenoid', prereqs: ['lichen_spread'], mix: 'dpab', isLeaf: true, species: 'lichenoid',
      name: '地衣族 · 石上先锋', desc: '从冰原到荒漠绝壁皆可安家的顽强共生先锋。',
      effects: { cap_all: 1.06, rate_protein: 1.08 }, scene: 'map_early_land', ageMa: 20
    },
    {
      id: 'fungi_prototaxites', prereqs: ['fungi_land'], mix: 'pab',
      name: '原杉藻巨柱', desc: '矗立志留纪大地的数米高巨型真菌柱（步入 Tier 3 进阶真菌构造，触发【古生代全球大冰封】）！',
      effects: { cap_all: 1.08, rate_biomass: 1.08 }, stage: 'prototaxites', stageLabel: '原杉藻巨柱', ageMa: 420
    },
    {
      id: 'fungi_woodrot', prereqs: ['fungi_prototaxites'], mix: 'dab',
      name: '分解木头', desc: '率先演化出木质素分解酶，遍地倒木化作无尽盛宴。',
      effects: { loot: 1.18, rate_rna: 1.1 }, stage: 'woodrot', stageLabel: '分解木头', scene: 'map_fungal_underworld', ageMa: 300
    },
    {
      id: 'fungi_net', group: 'fungi_form', prereqs: ['fungi_woodrot'], mix: 'dpb',
      name: '地下大网', desc: '菌丝绵延数里与树根互联互通，通向菌网族。',
      effects: { cap_all: 1.1, global: 1.04, click: 0.9 }, pro: '整片林网一体', con: '避光蛰伏',
      stage: 'fungi_net', stageLabel: '地下菌网', ageMa: 220
    },
    {
      id: 'fungi_cap', group: 'fungi_form', prereqs: ['fungi_woodrot'], mix: 'pab',
      name: '冒出伞盖', desc: '林下撑起无数巨型子实体播撒孢子云，通向伞菌族。',
      effects: { rate_biomass: 1.14, loot: 1.15, cap_all: 0.94 }, pro: '扩张迅猛', con: '子实体脆弱',
      stage: 'mushroom', stageLabel: '伞菌', ageMa: 220
    },
    {
      id: 'net_dark', prereqs: ['fungi_net'], mix: 'dab',
      name: '撞击后的黑暗', desc: '步入终阶前夜触发【末日小行星撞击】——大地陷入黑暗、古木倒伏，地下菌网迎来腐木盛宴！',
      effects: { rate_biomass: 1.1 }, stage: 'fungi_net_dark', stageLabel: '撞击后的黑暗', ageMa: 66
    },
    {
      id: 'cap_dark', prereqs: ['fungi_cap'], mix: 'dab',
      name: '撞击后的黑暗', desc: '步入终阶前夜触发【末日小行星撞击】——尘埃遮蔽天日，遍地倒木让蘑菇铺满大陆！',
      effects: { rate_biomass: 1.1 }, stage: 'mushroom_dark', stageLabel: '撞击后的黑暗', ageMa: 66
    },
    {
      id: 'leaf_mycelial', prereqs: ['net_dark'], mix: 'dpab', isLeaf: true, species: 'mycelial',
      name: '菌网族 · 地下大网', desc: '整片森林地下的菌丝神经网合一觉醒，一处异动全网皆知。',
      effects: { global: 1.04, cap_all: 1.06 }, scene: 'map_fungal_underworld', ageMa: 20
    },
    {
      id: 'leaf_agaric', prereqs: ['cap_dark'], mix: 'dpab', isLeaf: true, species: 'agaric',
      name: '伞菌族 · 孢子云', desc: '随风飘散的孢子云与林下伞盖群构成高速扩张的真菌文明。',
      effects: { rate_biomass: 1.08, loot: 1.12 }, scene: 'map_fungal_underworld', ageMa: 20
    }
  ];

  // =========================================================================
  // 5. 节点效果合并规则与 3 资源自动成本均衡计算（保证 23 物种长短路线总耗时约 14–18 分钟）
  // =========================================================================
  const EFFECT_RULES = {
    rate_gene: 'mul', rate_rna: 'mul', rate_dna: 'mul', rate_protein: 'mul',
    rate_atp: 'mul', rate_biomass: 'mul',
    cap_all: 'mul', cap_gene: 'mul', global: 'mul', click: 'mul', loot: 'mul', scale: 'mul', drain: 'mul',
    armor_bonus: 'add',
    atp_click_cost: 'mul', atp_click_gain: 'mul', click_gene_base: 'max', snow_immune: 'flag'
  };
  const EFFECT_DEFAULTS = { click_gene_base: 1 };
  const AUTO_COST_BASE0  = { gene: 2200, atp: 1550, biomass: 1300 };
  const AUTO_COST_BASE10 = { gene: 165000, atp: 130000, biomass: 92000 };
  const TIER3_ENTRY_IDS = new Set([
    'tetrapod_land', 'mol_cephalopod', 'arth_sea', 'arth_land',
    'plant_vascular', 'kelp_float', 'fungi_prototaxites', 'lichen_rock'
  ]);

  const EVO_STRUCT_BY_ID = Object.fromEntries(EVO_STRUCTURES.map(s => [s.id, s]));
  const EVO_NODE_BY_ID = {};
  const EVO_CHILDREN = {};
  const LEAF_BY_SPECIES = {};

  (function finalizeEvoNodes() {
    for (const n of EVO_NODES) {
      if (!n.kind) n.kind = n.group ? 'fork' : 'tech';
      EVO_NODE_BY_ID[n.id] = n;
    }
    const INHERIT = ['route', 'kingdom', 'habitat'];
    for (const n of EVO_NODES) {
      if (n.isLeaf) {
        n.finale = true;
        if (!n.stage) n.stage = 'sapient';
        if (n.minPop == null) n.minPop = 1900000;
      }
      if (TIER3_ENTRY_IDS.has(n.id)) {
        if (n.minPop == null) n.minPop = 28000;
        n.cataclysm = 'snowball_earth';
      }
      const p0 = EVO_NODE_BY_ID[(n.prereqs || [])[0]];
      if (p0) {
        for (const k of INHERIT) {
          if (n[k] == null && p0[k] != null) n[k] = p0[k];
        }
      }
      if (n.tier == null) {
        n.tier = 1 + Math.max(0, ...(n.prereqs || []).map(p => (EVO_NODE_BY_ID[p] && EVO_NODE_BY_ID[p].tier) || 0));
      }
      if (n.isLeaf && n.species) LEAF_BY_SPECIES[n.species] = n;
      for (const p of (n.prereqs || [])) {
        (EVO_CHILDREN[p] = EVO_CHILDREN[p] || []).push(n.id);
      }
    }
    const depth = {};
    const getDepth = (n) => {
      if (depth[n.id] != null) return depth[n.id];
      const ps = (n.prereqs || []).map(p => EVO_NODE_BY_ID[p]).filter(p => p && p.mix);
      depth[n.id] = 1 + Math.max(0, ...ps.map(getDepth));
      return depth[n.id];
    };
    const leavesUnder = (id, acc = new Set()) => {
      const n = EVO_NODE_BY_ID[id];
      if (n.isLeaf) acc.add(id);
      for (const c of (EVO_CHILDREN[id] || [])) leavesUnder(c, acc);
      return acc;
    };
    const distCache = {};
    const getDistToLeaf = (id) => {
      if (distCache[id] != null) return distCache[id];
      const n = EVO_NODE_BY_ID[id];
      if (!n || n.isLeaf) { distCache[id] = 0; return 0; }
      const ch = EVO_CHILDREN[id] || [];
      distCache[id] = ch.length ? (1 + Math.min(...ch.map(getDistToLeaf))) : 99;
      return distCache[id];
    };
    for (const n of EVO_NODES) {
      n.distToLeaf = getDistToLeaf(n.id);
      // 硬闸门 #2：所有终阶前夜节点（distToLeaf === 1）须先渡过【古生代全球大冰封】且在生态带④扩 K 达 290,000 种群，彻底杜绝大考②③连环套娃！
      if (n.distToLeaf === 1) {
        if (!n.requiresCataclysm) n.requiresCataclysm = 'snowball_earth';
        if (!n.cataclysm) n.cataclysm = 'cretaceous_impact';
        if (n.minPop == null) n.minPop = 290000;
      }
      if (!n.mix || n.cost) continue;
      const d = getDepth(n);
      const leaves = [...leavesUnder(n.id)].map(id => getDepth(EVO_NODE_BY_ID[id]));
      if (!leaves.length) leaves.push(d);
      const L = leaves.reduce((s, N) => s + 10 * d / N, 0) / leaves.length;
      const w = n.isLeaf ? 1.0 : leaves.reduce((s, N) => s + Math.pow(5.5 / N, 0.85), 0) / leaves.length;
      n.cost = {};
      const hasD = n.mix.includes('d');
      const hasP = n.mix.includes('p');
      if (hasD || hasP) {
        const gMult = (hasD && hasP) ? 1.18 : 1.0;
        const vg = w * gMult * AUTO_COST_BASE0.gene * Math.pow(AUTO_COST_BASE10.gene / AUTO_COST_BASE0.gene, L / 10);
        n.cost.gene = Math.max(5, Math.round(vg / 5) * 5);
      }
      if (n.mix.includes('a')) {
        const va = w * AUTO_COST_BASE0.atp * Math.pow(AUTO_COST_BASE10.atp / AUTO_COST_BASE0.atp, L / 10);
        n.cost.atp = Math.max(5, Math.round(va / 5) * 5);
      }
      if (n.mix.includes('b')) {
        const vb = w * AUTO_COST_BASE0.biomass * Math.pow(AUTO_COST_BASE10.biomass / AUTO_COST_BASE0.biomass, L / 10);
        n.cost.biomass = Math.max(5, Math.round(vb / 5) * 5);
      }
    }
  })();

  // =========================================================================
  // 6. 5 阶行星生态带承载力 K（A1 Verhulst S 型增长突破阶梯）
  // =========================================================================
  const EVO_BIOMES = [
    {
      id: 'vent', order: 1, name: '海底热泉口', baseK: 150, sunlight: 0.14,
      unlockHint: '初始生境（化能原生汤）',
      desc: '深海碱性热泉喷口，狭窄但富含无机化学能，是原始核酸与原初细胞的摇篮。'
    },
    {
      id: 'photic_sea', order: 2, name: '浅海光亮带', baseK: 1600, sunlight: 0.72,
      unlockHint: '解锁「摆尾游动」',
      desc: '摆脱热泉束缚游向透光浅海，种群承载力 K 跃升 10 倍，迎接大氧化浪潮。'
    },
    {
      id: 'reef_abyss', order: 3, name: '寒武纪浅礁与深渊', baseK: 18000, sunlight: 0.86,
      unlockHint: '步入多细胞时代（需先扩 K 达 N ≥ 2,400）',
      desc: '广阔陆架浅礁与深海海沟全面敞开，生命躯体蓝图进入指数扩张纪元。'
    },
    {
      id: 'intertidal_frontier', order: 4, name: '潮间带与海陆前沿', baseK: 140000, sunlight: 0.96,
      unlockHint: '步入 Tier 3 霸主躯体（需先扩 K 达 N ≥ 28,000）',
      desc: '突破深海陆架或水陆边界，种群规模突破十万级并重塑行星表层生态。'
    },
    {
      id: 'planetary_dominion', order: 5, name: '行星海陆霸主带', baseK: 1000000, sunlight: 1.0,
      unlockHint: '渡过古生代大冰封并突破终阶前夜关键节点（需先扩 K 达 N ≥ 290,000）',
      desc: '百万级优势种群遍布行星大洋与大陆，具备孕育高等智慧文明的种群基座。'
    }
  ];
  const EVO_BIOME_BY_ID = Object.fromEntries(EVO_BIOMES.map(b => [b.id, b]));

  // =========================================================================
  // 7. 生物界生态位法则（与 N/K 内轴、行星物理遥测外轴严格正交，零冗余背景条）
  // =========================================================================
  const EVO_FEEDING_RULES = {
    cell: {
      id: 'cell', name: '原生化能代谢', resourceKey: 'oxygen',
      desc: '依托深海热泉与原始海洋稳态分裂；拓殖扩 K 解除生境过载，突破真核后迎战大氧化毒潮。'
    },
    animal: {
      id: 'animal', name: '高能异养捕食', resourceKey: 'pop',
      desc: '高能异养代谢享 +10% 生态位增效，靠扩 K 养大种群 N 撬动高额代谢乘区，但需备齐护甲迎战大考。'
    },
    plant: {
      id: 'plant', name: '叶绿体光合自养', resourceKey: 'sunlight',
      desc: '直吃行星「表层日照 %」获最高 +24% 增效并持续推高大气 O₂，但畏惧冰封与撞击尘埃遮蔽黑夜。'
    },
    fungi: {
      id: 'fungi', name: '几丁质腐生分解', resourceKey: 'cataclysm',
      desc: '胞外酶稳态分解维生；每逢大灭绝峰期万物凋零，反而迎来腐生营养增效与撞击免疫狂欢！'
    }
  };

  // =========================================================================
  // 8. 3 场硬科幻行星物理大灭绝大考（O₂浓度 / 全球均温 / 轨道距离+尘埃遮蔽率 + 参数驱动连续 Debuff + 缺甲击穿 + 血包应急抢救）
  // =========================================================================
  const EVO_CATACLYSM_ORDER = ['great_oxidation', 'snowball_earth', 'cretaceous_impact'];
  const EVO_CATACLYSMS = {
    great_oxidation: {
      id: 'great_oxidation', order: 1, title: '大氧化毒潮', ageMa: 2150,
      scene: 'map_crisis_oxygen',
      warnSec: 70, peakSec: 60, boomSec: 60,
      reqArmorLv: 5, peakSuppress: 0.72,
      targetRes: 'gene',
      basePopDrain: 0.038, baseResDrain: 0.036,
      warnDesc: '蓝藻释放的游离氧正推高大气 O₂ 浓度！O₂ 超 4.0% 即按公式开始氧化压制，冲破 6.0% 爆发毒潮峰期——请抓紧演化「抗氧化酶系 → 过氧化物酶体 → 胞吞囊泡」并备齐护甲（基准 Lv.5），待峰期 O₂ ≥ 7.5% 后一举突破「有氧呼吸」！',
      peakDesc: '大气 O₂ 正从 6.0% 飙升至 16.0% 富氧稳态！氧化压制与遗传血包抽取随 O₂ 实时加剧（缺甲或无抗氧化防线将触发重度溃损；血包归零时可用手点应急抢救）；O₂ ≥ 7.5% 突破「有氧呼吸（内共生）」即可彻底免疫并化毒为能！',
      boomTitle: '真核大爆发', boomRateMult: 2.0, boomCostMult: 0.88,
      boomDesc: '大气 O₂ 稳定于 16% 富氧新纪元！生态位空窗引爆真核大爆发（全产出 ×2.0、器官造价 -12%），元古宙大门开启！'
    },
    snowball_earth: {
      id: 'snowball_earth', order: 2, title: '古生代全球大冰封',
      scene: 'map_crisis_snowball',
      warnSec: 65, peakSec: 60, boomSec: 65,
      reqArmorLv: 22, peakSuppress: 0.58,
      targetRes: 'atp',
      basePopDrain: 0.032, baseResDrain: 0.022,
      warnDesc: '古生代极地冰盖扩张令全球地表均温持续骤降！低于 +4.0°C 即开始低温代谢压制，跌破 0.0°C 全面冰封——请囤满 ATP 血包并备齐抗寒护甲（本阶基准 Lv.22，缺甲将触发严寒击穿）！',
      peakDesc: '全球均温正下探 -38°C 极寒谷底再由火山温室回暖破冰！低温压制与 ATP 抽取随零下温差动态加剧；一旦 ATP 血包归零将触发 ×2.4 失温冻损（可点击下方应急催化按比例抢救血包）！',
      boomTitle: '古生代陆海大辐射', boomRateMult: 2.2, boomCostMult: 0.85,
      boomDesc: '火山温室冲破 0°C 冰封线！融冰富矿海洋与湿地引爆古生代陆海大辐射（全产出 ×2.2、器官造价 -15%），全面迈向 Tier 3 霸主纪元！'
    },
    cretaceous_impact: {
      id: 'cretaceous_impact', order: 3, title: '末日小行星撞击', ageMa: 66,
      scene: 'map_crisis_impact',
      warnSec: 70, peakSec: 60, boomSec: 70,
      reqArmorLv: 38, peakSuppress: 0.64,
      targetRes: 'biomass',
      basePopDrain: 0.032, baseResDrain: 0.032,
      warnDesc: '直径十公里级小行星正沿撞击轨道逼近（38 万 km → 0 km）！请备齐 Tier 3 护甲（本阶基准 Lv.38，缺甲将触发核冬击穿）、生物质血包与厚实种群 N 迎战撞击核冬。',
      peakDesc: '撞击抛射尘埃将遮蔽率推至 95% 后缓慢沉降至 15%！核冬压制与损血随尘埃遮蔽率实时演算；生物质归零触发 ×2.4 饥荒穿透！真菌享腐木免疫狂欢、深海 -45%、翼龙 +35%。',
      boomTitle: '新生代霸主加冕', boomRateMult: 2.5, boomCostMult: 0.82,
      boomDesc: '大气尘埃沉降至 15% 以下，阳光重返海陆！空旷生态位引爆新生代霸主加冕期（全产出 ×2.5、器官造价 -18%），冲刺 190 万种群觉醒文明！'
    }
  };

  // =========================================================================
  // 9. 古气候洋流节律（每季 55s ≈ 3.7 分钟/古年，Era 0 共历约 5–6 个古地质年）
  // =========================================================================
  const EVO_SEASONS = [
    { id: 'bloom',   name: '暖流繁盛期', sunMult: 1.14, geneMult: 1.07, atpMult: 1.06 },
    { id: 'thermal', name: '热泉涌升期', sunMult: 0.96, geneMult: 1.03, atpMult: 1.10 },
    { id: 'drift',   name: '洋流平缓期', sunMult: 1.02, geneMult: 1.00, atpMult: 1.00 },
    { id: 'chill',   name: '寒流沉降期', sunMult: 0.84, geneMult: 0.95, atpMult: 0.94 }
  ];

  // =========================================================================
  // 10. 星球地质矿脉词缀（8 种硬科幻行星地质特征；nodeMults 仅作用于地形勘探、mods 作用于主城，绝不双重叠乘！）
  // =========================================================================
  const PLANET_AFFIXES = [
    {
      id: 'rich_copper_crust', name: '富铜地壳带', oceanName: '富铜黑烟囱带',
      desc: '地壳铜脉富集（主城采矿 +14%、勘探铜脉 +24%、地矿科研 +5%），但表层黏土略稀（勘探黏土 -10%）',
      oceanDesc: '海底热泉黑烟囱铜脉富集（主城采矿 +14%、勘探热泉铜脉 +24%、地矿科研 +5%），但硅质软泥略稀（-10%）',
      mods: { oreMult: 1.14, knowledgeMult: 1.04 }, nodeMults: { copper: 1.24, clay: 0.90 }
    },
    {
      id: 'magnetic_iron_core', name: '高密磁铁地核', oceanName: '高密磁铁洋壳',
      desc: '重金属沉积丰富（主城采矿 +12%、高炉钢 +12%、勘探铁矿 +26%、工程科研 +4%），重型建筑石料耗费 +5%',
      oceanDesc: '深渊洋壳重金属富集（主城采矿 +12%、超压精钢 +12%、勘探磁铁岩 +26%、工程科研 +4%），重型礁石耗费 +5%',
      mods: { oreMult: 1.12, metalCraftMult: 1.12, knowledgeMult: 1.04, stoneBuildCostMult: 1.05 }, nodeMults: { iron_ore: 1.26 }
    },
    {
      id: 'kaolin_alluvium', name: '高岭黏土河谷', oceanName: '硅藻软泥盆地',
      desc: '冲积黏土与硅砂极丰富（勘探黏土 +30%、硅砂 +25%、光学玻璃 +14%、档案馆知识 +5%）',
      oceanDesc: '深海硅藻软泥与晶砂极丰富（勘探硅泥 +30%、晶砂 +25%、晶镜 +14%、铭典知识 +5%）',
      mods: { glassCraftMult: 1.14, knowledgeMult: 1.05 }, nodeMults: { clay: 1.30, silica: 1.25 }
    },
    {
      id: 'ancient_carbon_basin', name: '古生代富煤盆地', oceanName: '深海甲烷硫碳带',
      desc: '碳氢/煤层厚重（主城采煤 +18%、勘探煤田 +28%、焦油副产 +20%、冶炼 +6%），大气热负荷加重 +10%',
      oceanDesc: '深渊热碳与硫碳层厚重（主城热碳 +18%、勘探热碳床 +28%、沥青副产 +20%、热泉熔析 +6%），表层水气热耗加重 +10%',
      mods: { coalMult: 1.18, craftMult: 1.06 }, nodeMults: { coal: 1.28, tar: 1.20 }, ecoAtmoDrainMult: 1.10
    },
    {
      id: 'quartz_prism_ridge', name: '石英晶体山脊', oceanName: '海底晶石海脊',
      desc: '硅砂与天然晶体遍布（勘探硅砂 +35%、观象科研 +8%），木材略稀 -8%',
      oceanDesc: '海底晶砂与石英海脊遍布（勘探晶砂 +35%、潮汐观测 +8%），巨藻略稀 -8%',
      mods: { knowledgeMult: 1.08, lumberMult: 0.92 }, nodeMults: { silica: 1.35, stone: 1.14 }
    },
    {
      id: 'tin_placer_delta', name: '古河锡砂三角洲', oceanName: '洋流重砂海扇',
      desc: '冲积锡砂与商运河道交错（勘探锡砂 +32%、商运 +16%、金币与商学 +5%）',
      oceanDesc: '洋流沉积重砂与洋流商道交错（勘探重锡砂 +32%、洋流商运 +16%、珠贝与商学 +5%）',
      mods: { tradeVolumeMult: 1.16, goldMult: 1.06, knowledgeMult: 1.04 }, nodeMults: { tin: 1.32, copper: 1.10 }
    },
    {
      id: 'lush_biosphere', name: '高氧丰饶生物圈', oceanName: '富营养涌升流海',
      desc: '生物量恢复极快（地表肥力回复 +30%、食源与木材 +14%、生物科研 +5%），金属矿脉偏深 -8%',
      oceanDesc: '涌升流肥力极佳（藻贝生物量回复 +30%、食源与巨藻 +14%、生物科研 +5%），深渊金属矿偏深 -8%',
      mods: { foodMult: 1.14, lumberMult: 1.14, knowledgeMult: 1.05, oreMult: 0.92 }, ecoBiomassRegenMult: 1.30
    },
    {
      id: 'geothermal_rift', name: '活跃地热裂谷', oceanName: '超临界热泉洋脊',
      desc: '天然地热压差丰沛（冶炼精制 +14%、科研 +5%、水文/热流负载抗性 +15%），轻微地质微震令建筑造价 +4%',
      oceanDesc: '超临界海底热泉压差丰沛（热泉精炼 +14%、科研 +5%、热流负载抗性 +15%），洋脊微震令造价 +4%',
      mods: { craftMult: 1.14, knowledgeMult: 1.05, buildCostMult: 1.04 }, nodeMults: { copper: 1.12, iron_ore: 1.12 }, ecoHydroDrainMult: 0.85
    }
  ];
  const AFFIX_BY_ID = Object.fromEntries(PLANET_AFFIXES.map(a => [a.id, a]));

  // 计算抵达某节点（或某物种终点）的拓扑前置链（含自己）
  const PATH_CACHE = {};
  function getPathToEvoNode(nodeId) {
    if (PATH_CACHE[nodeId]) return PATH_CACHE[nodeId];
    const out = [];
    const seen = new Set();
    const walk = (id) => {
      if (seen.has(id)) return;
      const n = EVO_NODE_BY_ID[id];
      if (!n) return;
      seen.add(id);
      for (const p of (n.prereqs || [])) walk(p);
    };
    walk(nodeId);
    // 严格按前置拓扑顺序且优先最早地质年代 (ageMa 降序) 排布，确保古生物时间轴单调推进
    const remaining = new Set(seen);
    const done = new Set();
    while (remaining.size > 0) {
      const ready = [];
      for (const id of remaining) {
        const nd = EVO_NODE_BY_ID[id];
        if ((nd.prereqs || []).every(p => !seen.has(p) || done.has(p))) ready.push(id);
      }
      if (!ready.length) break;
      ready.sort((a, b) => ((EVO_NODE_BY_ID[b].ageMa || 0) - (EVO_NODE_BY_ID[a].ageMa || 0)));
      const pick = ready[0];
      out.push(pick);
      done.add(pick);
      remaining.delete(pick);
    }
    PATH_CACHE[nodeId] = out;
    return out;
  }

  function getEvolutionPathForSpecies(speciesId) {
    const leaf = LEAF_BY_SPECIES[speciesId];
    return leaf ? getPathToEvoNode(leaf.id).slice() : [];
  }

  function getStructureDisplayForEvo(def, ev) {
    if (!def) return { name: '', tag: '', desc: '', effectDesc: '' };
    const t = (ev && ev.techs) || {};
    if (def.id === 'mitochondrion' && t.aerobic_respiration) {
      return {
        name: '内共生线粒体',
        tag: '有氧供能',
        desc: '被收编的好氧内共生体，彻底免疫大氧化毒潮并将游离氧转化为澎湃 ATP！',
        effectDesc: 'ATP +2.35/秒 · ATP 上限 +85（已原地升维）'
      };
    }
    // Tier 3 陆生霸主躯体：按陆生节肢（气管/外骨骼/几丁甲/神经节）、两栖、蜥形/鸟翼龙精准换名，杜绝昆虫长肺泡内骨骼皮层！
    const isLandArthro = !!(t.arth_land || t.arth_insect || t.arth_arachnid || t.leaf_antid || t.leaf_mantis || t.leaf_arachnid);
    const isAmphibian = !!(t.tet_amphibian || t.amph_skin || t.leaf_chlorosalamander);
    const isSauropsid = !!(t.am_sauropsid || t.sau_reptile || t.sau_dinosaur || t.sau_pterosaur);
    if (def.id === 'land_cardiopulm') {
      if (isLandArthro) {
        return { name: '气管书肺网与背血管', tag: '开管供能', desc: '高密几丁质气管网直通肌肉并由背血管搏动血淋巴，高效泵送 ATP 与生物质。', effectDesc: def.effectDesc };
      }
      if (isAmphibian) {
        return { name: '湿皮肺囊与三腔心室', tag: '双途呼吸', desc: '简易囊肺与半透湿润真皮双途换气，在湿地与浅岸维持稳健 ATP 与组织代谢。', effectDesc: def.effectDesc };
      }
    }
    if (def.id === 'land_skeleton') {
      if (isLandArthro) {
        return { name: '几丁质外骨骼与附肢肌', tag: '陆地拓殖', desc: '分节几丁质外骨骼与高比强度肌腱横扫陆地，巨幅抬高行星承载力 K 与生物储量。', effectDesc: def.effectDesc };
      }
    }
    if (def.id === 'land_integument') {
      if (isLandArthro) {
        return { name: '蜡质角质层与重几丁甲', tag: '陆域护甲', desc: '防水蜡层与多层硬化几丁质甲壳抵御干燥、严寒与撞击核冬，守住物种火种。', effectDesc: def.effectDesc };
      }
      if (isAmphibian) {
        return { name: '黏液真皮与毒腺再生层', tag: '湿域护甲', desc: '富含抗菌黏液、色素保护与再生细胞的厚真皮层，大幅削减极端气候与撞击冲击。', effectDesc: def.effectDesc };
      }
      if (t.sau_reptile) {
        return { name: '角质鳞甲与抗旱真皮', tag: '鳞甲护甲', desc: '致密角质鳞片锁水隔热，硬扛酷暑干旱与撞击尘冬，守住爬行类火种。', effectDesc: def.effectDesc };
      }
    }
    if (def.id === 'land_cortex') {
      if (isLandArthro) {
        return { name: '咽上神经节与复眼中枢', tag: '节肢智枢', desc: '高度整合的头部神经节与精密复眼/触角化学感官协同运作，唤醒节肢群体或伏击智慧。', effectDesc: def.effectDesc };
      }
      if (isAmphibian) {
        return { name: '古皮层与视嗅整合中枢', tag: '湿域智枢', desc: '发达中脑顶盖与端脑古皮层精准统合感知与代谢节律，加速智慧觉醒。', effectDesc: def.effectDesc };
      }
      if (isSauropsid) {
        return { name: '背室嵴高密神经中枢', tag: '蜥形智枢', desc: '端脑背室嵴堆叠极高密度神经元，赋予爬行类、智禽与翼龙敏锐的空间认知与协作思维。', effectDesc: def.effectDesc };
      }
    }
    // Tier 3 深海霸主躯体：覆盖鲸豚、软体与甲壳蟹族（开管叶状鳃！）
    if (def.id === 'sea_gill_circ') {
      if (t.mam_cetacean || t.leaf_cetacean) {
        return { name: '深潜肌红蛋白心肺', tag: '深水供能', desc: '超高浓度肌红蛋白与恒温循环系统，在低温深海依然维持澎湃 ATP 与生物质输出。', effectDesc: def.effectDesc };
      }
      if (t.bp_mollusc) {
        return { name: '三心室蓝血鳃循环', tag: '深水供能', desc: '高效血蓝蛋白与多心室闭管循环，在低温深海依然维持澎湃 ATP 与生物质输出。', effectDesc: def.effectDesc };
      }
      if (t.arth_sea || t.leaf_carcinid) {
        return { name: '甲壳叶状鳃与血腔循环', tag: '深水供能', desc: '发达的几丁质叶状鳃与含血蓝蛋白的开管血腔循环，在低温深海维持澎湃 ATP 与生物质输出。', effectDesc: def.effectDesc };
      }
    }
    if (def.id === 'sea_jet_mantle') {
      if (t.bp_mollusc) {
        return { name: '外套膜喷射肌囊', tag: '远洋拓殖', desc: '外套膜喷水推进横跨整片大洋，巨幅抬高远洋承载力 K 解除过载并扩张组织储量。', effectDesc: def.effectDesc };
      }
      if (t.mam_cetacean || t.leaf_cetacean) {
        return { name: '流线尾鳍与巡航肌', tag: '远洋拓殖', desc: '强健尾鳍肌肉横跨整片大洋，巨幅抬高远洋承载力 K 解除过载并扩张组织储量。', effectDesc: def.effectDesc };
      }
      if (t.arth_sea || t.leaf_carcinid) {
        return { name: '深海步足与泳足群', tag: '海床拓殖', desc: '强韧泳足与步足纵横陆架礁床，巨幅抬高远洋承载力 K 解除过载并扩张组织储量。', effectDesc: def.effectDesc };
      }
    }
    if (def.id === 'sea_pressure_armor') {
      if (t.mam_cetacean || t.leaf_cetacean) {
        return { name: '深渊抗压鲸脂层', tag: '抗压·护甲', desc: '厚实高密度鲸脂锁温抗压，隔绝剧变表层海温稳稳渡过灭世撞击。', effectDesc: def.effectDesc };
      }
      if (t.arth_sea || t.leaf_carcinid) {
        return { name: '矿化抗压重甲壳', tag: '抗压·护甲', desc: '多层碳酸钙与几丁质重甲隔绝深海高压与寒潮，稳稳渡过灭世撞击。', effectDesc: def.effectDesc };
      }
      if (t.bp_mollusc) {
        return { name: '深海抗压真皮膜', tag: '抗压·护甲', desc: '致密弹性真皮与抗压胶原网无惧深海剧变与极寒，稳稳渡过灭世撞击。', effectDesc: def.effectDesc };
      }
    }
    if (def.id === 'sea_ganglion_hub') {
      if (t.bp_mollusc) {
        return { name: '环食管腕足智脑', tag: '深海智脑', desc: '主脑与分布式腕足神经节高度协同，精密操弄工具加速深海智慧觉醒。', effectDesc: def.effectDesc };
      }
      if (t.mam_cetacean || t.leaf_cetacean) {
        return { name: '回声定位脑中枢', tag: '深海智脑', desc: '高度折叠的听觉皮层与跨洋回声定位中枢加速海洋声学智慧觉醒。', effectDesc: def.effectDesc };
      }
      if (t.arth_sea || t.leaf_carcinid) {
        return { name: '腹神经索与复眼智枢', tag: '礁海智枢', desc: '串联双螯触角与复眼的甲壳神经节集群，精密操弄石巢与热泉矿具。', effectDesc: def.effectDesc };
      }
    }
    // Tier 3 植物：全面覆盖海洋褐藻巨藻（杜绝海底长树皮防火/陆地菌根！）
    if (def.id === 'plt_xylem' && (t.plant_kelp || t.leaf_laminarian)) {
      return {
        name: '浮囊导流髓部',
        tag: '海洋导流',
        desc: '柔韧中空藻茎与气体浮囊输送养分并托举叶片沐浴海面阳光。',
        effectDesc: def.effectDesc
      };
    }
    if (def.id === 'plt_canopy_roots') {
      if (t.plant_carnivorous || t.leaf_dionaean) {
        return { name: '捕虫夹阵与诱蜜叶', tag: '捕虫拓殖', desc: '灵敏带齿的捕虫夹连成一片，既晒太阳又能合拢捕虫补肥、扩张生态位。', effectDesc: def.effectDesc };
      }
      if (t.plant_succulent || t.leaf_cactoid) {
        return { name: '厚皮储水茎与浅须根', tag: '荒漠储水', desc: '肥厚绿色肉质茎配合广布浅须根，暴雨一落瞬间吸干储水称霸荒漠。', effectDesc: def.effectDesc };
      }
      if (t.plant_kelp || t.leaf_laminarian) {
        return { name: '巨藻浮叶冠林', tag: '海底林冠', desc: '由气囊托到海面的绵长巨藻叶片构成海底立体森林，尽收整片海域阳光。', effectDesc: def.effectDesc };
      }
    }
    if (def.id === 'plt_bark_resin') {
      if (t.plant_carnivorous || t.leaf_dionaean) {
        return { name: '捕虫毒腺与诱捕', tag: '捕虫护甲', desc: '散发蜜香诱捕猎物并分泌酸液消化养分、筑起化学防线。', effectDesc: def.effectDesc };
      }
      if (t.plant_succulent || t.leaf_cactoid) {
        return { name: '荒漠刺甲', tag: '抗旱护甲', desc: '密布坚硬尖刺与蜡质厚皮，大幅降低蒸腾损耗并硬扛极端灾变。', effectDesc: def.effectDesc };
      }
      if (t.plant_kelp || t.leaf_laminarian) {
        return { name: '藻胶厚壁与多酚抗逆膜', tag: '深海护甲', desc: '富含褐藻胶与抗寒多酚的坚韧外皮抵御冰封寒流与浊浪冲击，守住海底火种。', effectDesc: def.effectDesc };
      }
    }
    if (def.id === 'plt_woodwide_sig' && (t.plant_kelp || t.leaf_laminarian)) {
      return {
        name: '洋流化学素与假根互连网',
        tag: '藻林智识',
        desc: '整片海底巨藻林借海床假根与水溶化学脉冲通报洋流异动与灾变预警，唤醒海洋群体智能。',
        effectDesc: def.effectDesc
      };
    }
    // Tier 3 真菌：全面覆盖极地裸岩地衣（杜绝裸岩地衣分解倒伏古林！）
    if (t.fungi_lichen || t.leaf_lichenoid) {
      if (def.id === 'fng_ligninase') {
        return { name: '地衣酸风化酶与共生藻库', tag: '极域供能', desc: '分泌地衣酸溶蚀裸岩析出矿质并与共生绿藻互供，在冰原绝壁源源产出 ATP 与生物质。', effectDesc: def.effectDesc };
      }
      if (def.id === 'fng_fruiting_body') {
        return { name: '共生耐旱叶状体', tag: '共生拓殖', desc: '真菌与绿藻紧密交织的耐旱叶状体，贴着冰原裸岩也能稳健扩张。', effectDesc: def.effectDesc };
      }
      if (def.id === 'fng_bioelectric_net') {
        return { name: '岩表菌藻信号膜网', tag: '共生智枢', desc: '贯穿冰原岩表的共生菌丝与藻类电化学协同网，整合出顽强的极域群体意识。', effectDesc: def.effectDesc };
      }
    }
    return { name: def.name, tag: def.tag, desc: def.desc, effectDesc: def.effectDesc };
  }

  function formatAgeMa(ageMa) {
    const v = Number(ageMa) || 0;
    if (v >= 100) return (v / 100).toFixed(2).replace(/\.?0+$/, '') + ' 亿年前';
    return Math.max(10, Math.round(v * 100)) + ' 万年前';
  }

  function seededPick(seed, list) {
    const s = Math.abs(Math.floor(Number(seed) || 104729));
    return list[s % list.length];
  }

  return {
    EVO_RESOURCES,
    EVO_RES_BY_ID,
    getEvoResourceSub,
    STRUCTURE_REALM_TITLES,
    EVO_STRUCTURES,
    EVO_STRUCT_BY_ID,
    EVO_GROUPS,
    EVO_NODES,
    EVO_NODE_BY_ID,
    EVO_CHILDREN,
    LEAF_BY_SPECIES,
    TIER3_ENTRY_IDS,
    EFFECT_RULES,
    EFFECT_DEFAULTS,
    EVO_BIOMES,
    EVO_BIOME_BY_ID,
    EVO_FEEDING_RULES,
    EVO_CATACLYSM_ORDER,
    EVO_CATACLYSMS,
    EVO_SEASONS,
    PLANET_AFFIXES,
    AFFIX_BY_ID,
    getPathToEvoNode,
    getEvolutionPathForSpecies,
    getStructureDisplayForEvo,
    formatAgeMa,
    seededPick
  };
});
