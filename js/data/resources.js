// 星火 Sim Core V3 · 资源（含物理密度 vol、副产物/废料、实证样本，彻底移除 rations）、岗位（带社会阶级归属）、时代与气象
// 0 DOM / 0 WebGL / 0 外部依赖
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.STARFIRE_V3 = root.STARFIRE_V3 || {};
    root.STARFIRE_V3.resources = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const ERAS = {
    0: { id: 0, key: 'evolution', name: '史前演化', oceanName: '原海演化', layer: 'L0', implemented: true },
    1: { id: 1, key: 'stone', name: '石器时代', oceanName: '石器浅礁期', layer: 'L2', implemented: true },
    2: { id: 2, key: 'bronze', name: '青铜时代', oceanName: '热泉青铜期', layer: 'L2', implemented: true },
    3: { id: 3, key: 'iron', name: '铁器与机械时代', oceanName: '深渊铁器期', layer: 'L2', implemented: true }
  };

  const FUTURE_ERA_SLOTS = {
    4: { id: 4, key: 'industrial', name: '蒸汽与电气工业', oceanName: '深海热电工业', layer: 'L2', implemented: false },
    5: { id: 5, key: 'orbital', name: '信息与近地轨道', oceanName: '信息与破海轨道', layer: 'L4', implemented: false },
    6: { id: 6, key: 'deepspace', name: '深空与行星改造', oceanName: '深空与海洋改造', layer: 'L4', implemented: false },
    7: { id: 7, key: 'dyson', name: '戴森巨构与星火跃迁', oceanName: '戴森巨构与星海跃迁', layer: 'L4', implemented: false }
  };

  const ZONES = [
    { id: 'center', name: '中心聚落', oceanName: '核心礁城', unlockTech: null },
    { id: 'farm', name: '河谷耕区', oceanName: '潮汐藻田', unlockTech: 'farming' },
    { id: 'industry', name: '工坊窑区', oceanName: '热泉工坊', unlockTech: null },
    { id: 'quarry', name: '矿崖地层', oceanName: '玄武矿崖', unlockTech: 'quarrying' },
    { id: 'river', name: '河港走廊', oceanName: '洋流商港', unlockTech: 'barter_law' },
    { id: 'academy', name: '学术观象台', oceanName: '深海铭典馆', unlockTech: 'city_academy' },
    { id: 'wonder_stone', name: '巨石观象奇观', oceanName: '玄武潮汐碑', unlockTech: 'stone_wonder_plan' },
    { id: 'wonder_bronze', name: '青铜通海奇观', oceanName: '热泉灯塔碑', unlockTech: 'bronze_wonder_plan' },
    { id: 'wonder_iron', name: '星火熔炉奇观', oceanName: '深渊穹顶核', unlockTech: 'iron_wonder_plan' }
  ];

  // =========================================================================
  // 1. 基础资源 + 副产物/废料（物理仓容池 m³，彻底移除无感的 rations！）
  //    storageType:
  //      'bulk'      -> 参与「支柱② 物理仓容池 (m³)」按 vol 占体积动态分配！
  //      'knowledge' -> 独立知识上限体系（由 5 类科研建筑+入馆样本+大典工程决定）
  //      'gold'      -> 独立国库上限体系（由 5 类金税建筑+民户票据+运河工程决定）
  // =========================================================================
  const BASE_RESOURCES = [
    {
      id: 'food', era: 1, storageType: 'bulk', vol: 0.9, baseWeight: 1.5, basePrice: 2.2, market: true,
      name: '粮食', oceanName: '藻贝食源', plantName: '腐殖肥液', fungiName: '腐殖养分', clickYield: 1.2
    },
    {
      id: 'lumber', era: 1, storageType: 'bulk', vol: 1.1, baseWeight: 1.4, basePrice: 2.4, market: true,
      name: '木材', oceanName: '巨藻硬材', plantName: '落枝硬材', clickYield: 1.1
    },
    {
      id: 'stone', era: 1, storageType: 'bulk', vol: 1.4, baseWeight: 1.3, basePrice: 2.8, market: true,
      name: '石料', oceanName: '玄武礁石', clickYield: 1.0
    },
    {
      id: 'furs', era: 1, storageType: 'bulk', vol: 0.8, baseWeight: 0.7, basePrice: 4.5, market: true,
      name: '毛皮', oceanName: '海兽韧皮', plantName: '树皮纤维', unlockTech: 'hunting_craft'
    },
    {
      id: 'clay', era: 1, storageType: 'bulk', vol: 1.2, baseWeight: 0.9, basePrice: 3.6, market: true,
      name: '陶土', oceanName: '深海硅泥', unlockTech: 'pottery_kiln', isByproduct: true
    },
    {
      id: 'ash', era: 1, storageType: 'bulk', vol: 0.6, baseWeight: 0.4, basePrice: 1.8, market: false,
      name: '草木灰', oceanName: '矿碱沉渣', unlockTech: 'pottery_kiln', isWaste: true, ecoDomain: 'biomass'
    },
    {
      id: 'knowledge', era: 1, storageType: 'knowledge', vol: 0, baseWeight: 0, basePrice: 0, market: false,
      name: '知识', oceanName: '铭典知识', unlockTech: 'oral_tradition'
    },
    {
      id: 'gold', era: 1, storageType: 'gold', vol: 0, baseWeight: 0, basePrice: 1, market: false,
      name: '金币', oceanName: '标准珠贝', unlockTech: 'barter_law'
    },
    {
      id: 'copper', era: 1, storageType: 'bulk', vol: 1.0, baseWeight: 1.0, basePrice: 9.0, market: true,
      name: '铜矿', oceanName: '热泉铜矿', unlockTech: 'copper_mining'
    },
    {
      id: 'charcoal', era: 2, storageType: 'bulk', vol: 0.85, baseWeight: 0.8, basePrice: 7.5, market: true,
      name: '炭焦燃料', oceanName: '浓缩硫碳', unlockTech: 'charcoal_kiln'
    },
    {
      id: 'tin', era: 2, storageType: 'bulk', vol: 0.9, baseWeight: 0.8, basePrice: 12.5, market: true,
      name: '锡砂', oceanName: '沉降锡砂', unlockTech: 'tin_prospecting', isByproduct: true
    },
    {
      id: 'slag', era: 2, storageType: 'bulk', vol: 1.3, baseWeight: 0.5, basePrice: 1.5, market: false,
      name: '冶炼矿渣', oceanName: '压差矿渣', unlockTech: 'bronze_smelting', isWaste: true, ecoDomain: 'hydro'
    },
    {
      id: 'tar', era: 2, storageType: 'bulk', vol: 0.7, baseWeight: 0.4, basePrice: 6.5, market: false,
      name: '木煤焦油', oceanName: '深海沥青胶', unlockTech: 'retort_kiln', isWaste: true, ecoDomain: 'hydro'
    },
    {
      id: 'iron_ore', era: 3, storageType: 'bulk', vol: 1.1, baseWeight: 1.1, basePrice: 15.0, market: true,
      name: '铁矿石', oceanName: '磁铁岩矿', unlockTech: 'iron_mining'
    },
    {
      id: 'coal', era: 3, storageType: 'bulk', vol: 1.0, baseWeight: 1.0, basePrice: 11.0, market: true,
      name: '煤炭', oceanName: '深渊热碳', unlockTech: 'coal_mining'
    },
    {
      id: 'silica', era: 3, storageType: 'bulk', vol: 1.0, baseWeight: 0.6, basePrice: 14.0, market: true,
      name: '高纯硅砂', oceanName: '晶化硅砂', unlockTech: 'silica_sifting', isByproduct: true
    }
  ];

  // =========================================================================
  // 2. 精制品（市场不可直接买！靠爆仓手搓 + 工坊/冶炼产线严格消耗原材合成；设合理软库容防后期无限滚雪球）
  // =========================================================================
  const CRAFT_RESOURCES = [
    {
      id: 'tools', era: 1, name: '工具构件', oceanName: '精磨骨具',
      unlockTech: 'stone_tools',
      recipe: { lumber: 6, stone: 4 },
      basePrice: 16, baseCap: 260
    },
    {
      id: 'fabric', era: 1, name: '织物革具', oceanName: '韧膜编织', plantName: '树皮纤维织品',
      unlockTech: 'weaving_craft',
      recipe: { furs: 4, lumber: 3 },
      basePrice: 22, baseCap: 240
    },
    {
      id: 'pottery_brick', era: 1, name: '陶砖建材', oceanName: '烧结礁砖',
      unlockTech: 'pottery_kiln',
      recipe: { stone: 5, clay: 3 },
      basePrice: 24, baseCap: 420
    },
    {
      id: 'bronze', era: 2, name: '青铜锭', oceanName: '高压青铜',
      unlockTech: 'bronze_smelting',
      recipe: { copper: 5, tin: 2, charcoal: 2 },
      basePrice: 68, baseCap: 320
    },
    {
      id: 'resin_goods', era: 2, name: '精工消费品', oceanName: '珠晶工艺品',
      unlockTech: 'atelier_guild',
      recipe: { fabric: 1, furs: 3, clay: 3 },
      basePrice: 85, baseCap: 220
    },
    {
      id: 'iron', era: 3, name: '熟铁锭', oceanName: '深海精铁',
      unlockTech: 'iron_smelting',
      recipe: { iron_ore: 5, charcoal: 2 },
      basePrice: 92, baseCap: 340
    },
    {
      id: 'steel', era: 3, name: '高碳精钢', oceanName: '超压精钢',
      unlockTech: 'steel_crucible',
      recipe: { iron_ore: 5, coal: 2 },
      basePrice: 135, baseCap: 320
    },
    {
      id: 'glass', era: 3, name: '光学玻璃', oceanName: '深海晶镜',
      unlockTech: 'optical_glass',
      recipe: { silica: 4, ash: 2, coal: 1 },
      basePrice: 120, baseCap: 240
    }
  ];

  // =========================================================================
  // 3. 四大硬科幻实证样本（不占物理仓容，二选一：破科技墙 或 入馆扩上限，全水栖零陆词）
  // =========================================================================
  const SPECIMENS = [
    {
      id: 'geo', name: '地矿材料样本', domainName: '地矿与材料',
      desc: '来自地貌精采工程与高完整度冶金闭环',
      oceanDesc: '来自海床精采工程与高完整度热泉冶金闭环'
    },
    {
      id: 'bio', name: '生物生态样本', domainName: '生物与生态',
      desc: '来自生态绿区丰收、农林闭环与生物观测',
      oceanDesc: '来自海藻绿区丰收、藻礁保育与深海生态观测'
    },
    {
      id: 'eng', name: '工程力学样本', domainName: '工程与力学',
      desc: '来自观象台晴空观测、水力机械与分期大工程',
      oceanDesc: '来自深海观测塔清流观测、洋流涡轮与分期巨构'
    },
    {
      id: 'soc', name: '社会统筹样本', domainName: '社会与统筹',
      desc: '来自商帮大订单、驻外联合学社与法典共振',
      oceanDesc: '来自洋流大订单、深海联合学社与法典共振'
    }
  ];

  // =========================================================================
  // 4. 岗位定义（明确归属 4 大社会阶级 classId，防卫兵种独立显示防卫/礁卫徽章！）
  // =========================================================================
  const JOBS = [
    { id: 'farmer', era: 1, classId: 'labor', name: '农夫', oceanName: '采藻工', plantName: '肥培员', fungiName: '菌床培育工', unlockTech: null },
    { id: 'lumberjack', era: 1, classId: 'labor', name: '伐木工', oceanName: '巨藻采割工', plantName: '林材采收员', fungiName: '枯木分解员', unlockTech: null },
    { id: 'quarry', era: 1, classId: 'labor', name: '采石工', oceanName: '玄武采掘工', unlockTech: 'stone_tools' },
    { id: 'artisan', era: 1, classId: 'artisan', name: '工艺技师', oceanName: '礁坊技师', unlockTech: 'stone_tools' },
    { id: 'scholar', era: 1, classId: 'scholar', name: '学者', oceanName: '铭典学者', unlockTech: 'oral_tradition' },
    { id: 'miner', era: 1, classId: 'labor', name: '金属矿工', oceanName: '热泉矿工', unlockTech: 'copper_mining' },
    { id: 'soldier', era: 1, classId: 'labor', roleLabel: '防卫', oceanRoleLabel: '礁卫', name: '城邦卫士', oceanName: '深海礁卫', unlockTech: 'garrison_drill' },
    { id: 'smelter', era: 2, classId: 'artisan', name: '冶金炉工', oceanName: '压差舱技师', unlockTech: 'bronze_smelting' },
    { id: 'banker', era: 2, classId: 'merchant', name: '票号司账', oceanName: '珠贝司账', unlockTech: 'coinage_bank' },
    { id: 'merchant', era: 2, classId: 'merchant', name: '商帮掌柜', oceanName: '洋流商官', unlockTech: 'river_port' },
    { id: 'coal_miner', era: 3, classId: 'labor', name: '深井煤矿工', oceanName: '硫碳采掘工', unlockTech: 'coal_mining' }
  ];

  const DAYS_PER_SEASON = 24;
  const SECONDS_PER_DAY = 5;
  const SECONDS_PER_SEASON = DAYS_PER_SEASON * SECONDS_PER_DAY;
  const SECONDS_PER_CYCLE_DAY = 30;

  const SEASONS = [
    { id: 'spring', name: '春', oceanName: '暖流季', foodMult: 1.06, ecoMult: 1.10, waterMult: 1.10 },
    { id: 'summer', name: '夏', oceanName: '盛流季', foodMult: 1.12, ecoMult: 1.05, waterMult: 0.95 },
    { id: 'autumn', name: '秋', oceanName: '平流季', foodMult: 1.00, ecoMult: 1.00, waterMult: 1.05 },
    { id: 'winter', name: '冬', oceanName: '寒流季', foodMult: 0.72, ecoMult: 0.85, waterMult: 0.85 }
  ];

  const WEATHERS = [
    { id: 'sunny', name: '晴朗', oceanName: '清流', prodMult: 1.04, morale: 2, astroMult: 1.25 },
    { id: 'cloudy', name: '多云', oceanName: '微涌', prodMult: 1.00, morale: 0, astroMult: 0.85 },
    { id: 'rain', name: '雨季', oceanName: '浊流', prodMult: 0.96, morale: -2, astroMult: 0.55, waterMult: 1.22 },
    { id: 'drought', name: '干旱', oceanName: '贫流', prodMult: 0.94, morale: -3, astroMult: 1.15, foodMult: 0.84, waterMult: 0.75 },
    { id: 'storm', name: '风雪', oceanName: '暗流风暴', prodMult: 0.90, morale: -4, astroMult: 0.40, waterMult: 1.18 }
  ];

  const BASE_RES_BY_ID = Object.fromEntries(BASE_RESOURCES.map(r => [r.id, r]));
  const CRAFT_RES_BY_ID = Object.fromEntries(CRAFT_RESOURCES.map(r => [r.id, r]));
  const SPECIMEN_BY_ID = Object.fromEntries(SPECIMENS.map(s => [s.id, s]));
  const JOB_BY_ID = Object.fromEntries(JOBS.map(j => [j.id, j]));
  const ZONE_BY_ID = Object.fromEntries(ZONES.map(z => [z.id, z]));

  function getResName(id, isAquatic, cladeRuleId) {
    const r = BASE_RES_BY_ID[id] || CRAFT_RES_BY_ID[id];
    if (!r) return id;
    if (isAquatic && r.oceanName) return r.oceanName;
    if (!isAquatic && cladeRuleId === 'plant_photosyn' && r.plantName) return r.plantName;
    if (!isAquatic && cladeRuleId === 'fungi_compost' && r.fungiName) return r.fungiName;
    return r.name;
  }

  function getJobName(id, isAquatic, cladeRuleId) {
    const j = JOB_BY_ID[id];
    if (!j) return id;
    if (isAquatic && j.oceanName) return j.oceanName;
    if (!isAquatic && cladeRuleId === 'plant_photosyn' && j.plantName) return j.plantName;
    if (!isAquatic && cladeRuleId === 'fungi_compost' && j.fungiName) return j.fungiName;
    return j.name;
  }

  return {
    ERAS,
    FUTURE_ERA_SLOTS,
    ZONES,
    BASE_RESOURCES,
    CRAFT_RESOURCES,
    SPECIMENS,
    JOBS,
    DAYS_PER_SEASON,
    SECONDS_PER_DAY,
    SECONDS_PER_SEASON,
    SECONDS_PER_CYCLE_DAY,
    SEASONS,
    WEATHERS,
    BASE_RES_BY_ID,
    CRAFT_RES_BY_ID,
    SPECIMEN_BY_ID,
    JOB_BY_ID,
    ZONE_BY_ID,
    getResName,
    getJobName
  };
});
