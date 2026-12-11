// 星火 Sim Core V2 · 27 座连贯建筑（10 核心原地换代 + 17 扩展）+ 严格按 upgradeTech 决定视觉与数值阶位
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.STARFIRE_V2 = root.STARFIRE_V2 || {};
    root.STARFIRE_V2.buildings = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const BUILDING_CATEGORIES = [
    { id: 'housing',  name: '居住与人口',     oceanName: '礁居与族群' },
    { id: 'food',     name: '农粮与供给',     oceanName: '藻粮与捕捞' },
    { id: 'storage',  name: '仓储与后勤',     oceanName: '礁窖与仓储' },
    { id: 'resource', name: '资源采掘',       oceanName: '礁矿与采割' },
    { id: 'industry', name: '工坊与动力',     oceanName: '工室与动力' },
    { id: 'science',  name: '科研与文教',     oceanName: '铭典与礼乐' },
    { id: 'civic',    name: '商贸市政与军防', oceanName: '商盟与海防' }
  ];

  const BUILDINGS = [
    // ---------- A. 10 座原地换代升级核心建筑 ----------
    {
      id: 'housing', category: 'housing', core: true, isHousing: true, era: 1, zone: 'center',
      unlockTech: 'shelter', baseCost: { lumber: 24, stone: 12 }, costScale: 1.24,
      tiers: [
        { era: 1, upgradeTech: null, landName: '简易窝棚', oceanName: '浅礁居穴', stats: { popCap: 2 } },
        { era: 2, upgradeTech: 'brick_housing', landName: '夯砖民居', oceanName: '珊瑚民居', stats: { popCap: 3 } },
        { era: 3, upgradeTech: 'stone_townhouse_tech', landName: '石砌民宅', oceanName: '玄武礁居', stats: { popCap: 4 } }
      ]
    },
    {
      id: 'mansion', category: 'housing', core: true, isHousing: true, era: 1, zone: 'center',
      unlockTech: 'longhouse_tech', baseCost: { lumber: 125, stone: 115, tools: 5, fabric: 5 }, costScale: 1.29,
      tiers: [
        { era: 1, upgradeTech: null, landName: '木石长屋', oceanName: '珊瑚大穴', stats: { popCap: 5, morale: 2 } },
        { era: 2, upgradeTech: 'courtyard_villa_tech', landName: '柱廊庭院', oceanName: '拱顶礁宅', stats: { popCap: 7, morale: 2.5 } },
        { era: 3, upgradeTech: 'iron_rebar', landName: '帝国公寓楼', oceanName: '多层钢骨礁厦', stats: { popCap: 10, morale: 3 } }
      ]
    },
    {
      id: 'farm', category: 'food', core: true, era: 1, zone: 'farm',
      unlockTech: 'farming', baseCost: { lumber: 24, food: 20 }, costScale: 1.28,
      tiers: [
        { era: 1, upgradeTech: null, landName: '开垦农田', oceanName: '潮汐藻贝田', stats: { farmBonus: 0.12, passiveFood: 0.15 } },
        { era: 2, upgradeTech: 'bronze_plough', landName: '灌溉庄园', oceanName: '梯级藻贝田', stats: { farmBonus: 0.16, passiveFood: 0.28 } },
        { era: 3, upgradeTech: 'iron_plough', landName: '铁犁大庄园', oceanName: '深海轮作藻场', stats: { farmBonus: 0.20, passiveFood: 0.45 } }
      ]
    },
    {
      id: 'granary', category: 'storage', core: true, isStorage: true, era: 1, zone: 'farm',
      unlockTech: 'storage', baseCost: { lumber: 44, stone: 30 }, costScale: 1.28,
      tiers: [
        { era: 1, upgradeTech: null, landName: '架空粮仓', oceanName: '冷流储鲜窖', stats: { foodCap: 260, rationsCap: 160, baseResCap: 45 } },
        { era: 2, upgradeTech: 'brick_firing', landName: '砖砌大粮仓', oceanName: '承压保鲜仓', stats: { foodCap: 500, rationsCap: 320, baseResCap: 110 } },
        { era: 3, upgradeTech: 'iron_silos', landName: '钢箍粮库', oceanName: '钢骨保鲜仓', stats: { foodCap: 920, rationsCap: 580, baseResCap: 220 } }
      ]
    },
    {
      id: 'shed', category: 'storage', core: true, isStorage: true, era: 1, zone: 'center',
      unlockTech: 'storage', baseCost: { lumber: 48, stone: 36 }, costScale: 1.28,
      tiers: [
        { era: 1, upgradeTech: null, landName: '储物棚', oceanName: '珊瑚储洞', stats: { matCap: 120, fursCap: 70, oreCap: 65 } },
        { era: 2, upgradeTech: 'standard_weights', landName: '砖石货栈', oceanName: '玄武货栈', stats: { matCap: 260, fursCap: 130, oreCap: 160 } },
        { era: 3, upgradeTech: 'pozzolan_cement', landName: '帝国大仓库', oceanName: '深海钢骨仓', stats: { matCap: 540, fursCap: 240, oreCap: 420 } }
      ]
    },
    {
      id: 'workshop', category: 'industry', core: true, era: 1, zone: 'industry',
      unlockTech: 'workshop_tech', baseCost: { lumber: 58, stone: 52, tools: 2 }, costScale: 1.30,
      tiers: [
        { era: 1, upgradeTech: null, landName: '石器工坊', oceanName: '礁石工坊', stats: { artisanSlots: 1, craftSpeed: 0.10, craftYield: 0 } },
        { era: 2, upgradeTech: 'brick_firing', landName: '砖纺大工坊', oceanName: '热泉压砖工室', stats: { artisanSlots: 2, craftSpeed: 0.14, craftYield: 0.02 } },
        { era: 3, upgradeTech: 'precision_machinery', landName: '精密机械工坊', oceanName: '深海精密工室', stats: { artisanSlots: 2, craftSpeed: 0.20, craftYield: 0.035 } }
      ]
    },
    {
      id: 'market', category: 'civic', core: true, isStorage: true, era: 1, zone: 'center',
      unlockTech: 'barter_post', baseCost: { lumber: 130, stone: 115, masonry: 5, fabric: 6 }, costScale: 1.34,
      tiers: [
        { era: 1, upgradeTech: null, landName: '易物市集', oceanName: '浅礁易货台', stats: { globalBonus: 0.015, bankerSlots: 0, goldCap: 0 } },
        { era: 2, upgradeTech: 'agora_market', landName: '城邦集市', oceanName: '暖流易货广场', stats: { globalBonus: 0.02, bankerSlots: 1, goldCap: 300 } },
        { era: 3, upgradeTech: 'imperial_exchange', landName: '帝国交易所', oceanName: '深海总商所', stats: { globalBonus: 0.025, bankerSlots: 2, goldCap: 780 } }
      ]
    },
    {
      id: 'metal_mine', category: 'resource', core: true, isStorage: true, era: 1, zone: 'quarry',
      unlockTech: 'prospecting', baseCost: { lumber: 120, stone: 145, tools: 6, fabric: 5 }, costScale: 1.35,
      tiers: [
        { era: 1, upgradeTech: null, landName: '露天铜矿', oceanName: '热泉铜矿口', stats: { oreCap: 70, minerBonus: 0.10, passiveCopper: 0.65, passiveTin: 0, passiveIron: 0 } },
        { era: 2, upgradeTech: 'tin_prospecting', landName: '铜锡双矿井', oceanName: '海岭铜锡矿', stats: { oreCap: 160, minerBonus: 0.14, passiveCopper: 0.85, passiveTin: 0.58, passiveIron: 0 } },
        { era: 3, upgradeTech: 'deep_iron_mining', landName: '深井金属矿', oceanName: '裂谷深井矿', stats: { oreCap: 360, minerBonus: 0.18, passiveCopper: 1.0, passiveTin: 0.75, passiveIron: 1.35 } }
      ]
    },
    {
      id: 'smelter', category: 'industry', core: true, era: 1, zone: 'industry', fireRelated: true,
      unlockTech: 'high_kiln', baseCost: { stone: 260, masonry: 14, copper: 130, tools: 10 }, costScale: 1.36,
      tiers: [
        { era: 1, upgradeTech: null, landName: '高温陶窑', oceanName: '热泉高温腔', stats: { smelterSlots: 1, copperBonus: 0.14, masonryYield: 0.05 } },
        { era: 2, upgradeTech: 'bronze_smelting', landName: '青铜铸坊', oceanName: '深海青铜铸室', stats: { smelterSlots: 2, copperBonus: 0.18, smeltSpeed: 0.12 } },
        { era: 3, upgradeTech: 'blast_furnace_tech', landName: '双轴鼓风高炉', oceanName: '双轴热泉高炉', stats: { smelterSlots: 2, copperBonus: 0.22, smeltSpeed: 0.16, furnaceEnabled: true } }
      ]
    },
    {
      id: 'library', category: 'science', core: true, isStorage: true, era: 1, zone: 'center',
      unlockTech: 'oral_tradition', baseCost: { lumber: 66, stone: 70, fabric: 3 }, costScale: 1.28,
      tiers: [
        { era: 1, upgradeTech: null, landName: '长老火塘', oceanName: '热泉议事礁', stats: { scholarSlots: 1, knowCap: 120, knowBonus: 0.05 } },
        { era: 2, upgradeTech: 'clay_tablets', landName: '泥板书库', oceanName: '潮汐铭典馆', stats: { scholarSlots: 2, knowCap: 460, knowBonus: 0.09 } },
        { era: 3, upgradeTech: 'imperial_academy', landName: '帝国学院', oceanName: '深海博物总院', stats: { scholarSlots: 2, knowCap: 1450, knowBonus: 0.14 } }
      ]
    },

    // ---------- B. 17 座连贯扩展建筑 ----------
    {
      id: 'lumber_camp', category: 'resource', core: false, isStorage: true, era: 1, zone: 'industry',
      unlockTech: 'stone_axe', baseCost: { lumber: 32, stone: 18 }, costScale: 1.30,
      tiers: [
        { era: 1, upgradeTech: null, landName: '伐木营地', oceanName: '巨藻采割棚', stats: { lumberBonus: 0.10, lumberCap: 65 } },
        { era: 2, upgradeTech: 'bronze_sawmill', landName: '大型锯木厂', oceanName: '巨藻成材室', stats: { lumberBonus: 0.15, lumberCap: 170 } }
      ]
    },
    {
      id: 'quarry_pit', category: 'resource', core: false, isStorage: true, era: 1, zone: 'quarry',
      unlockTech: 'quarrying', baseCost: { lumber: 34, stone: 24 }, costScale: 1.30,
      tiers: [
        { era: 1, upgradeTech: null, landName: '采石坑', oceanName: '玄武采礁坑', stats: { stoneBonus: 0.10, stoneCap: 65 } },
        { era: 2, upgradeTech: 'masonry_engineering', landName: '大型石矿场', oceanName: '深海玄武采场', stats: { stoneBonus: 0.15, stoneCap: 170 } }
      ]
    },
    {
      id: 'hunting_camp', category: 'food', core: false, era: 1, zone: 'river',
      unlockTech: 'cordage', baseCost: { lumber: 52, stone: 26, furs: 8 }, costScale: 1.32,
      tiers: [
        { era: 1, upgradeTech: null, landName: '渔猎营棚', oceanName: '洋流捕捞站', stats: { passiveFood: 0.48, passiveFurs: 0.50, fursCap: 45 } }
      ]
    },
    {
      id: 'pasture', category: 'food', core: false, isStorage: true, era: 1, zone: 'farm',
      unlockTech: 'animal_taming', baseCost: { lumber: 90, food: 75, fabric: 4 }, costScale: 1.34,
      tiers: [
        { era: 1, upgradeTech: null, landName: '驯化畜栏', oceanName: '深海养殖栏', stats: { passiveFood: 0.72, passiveFurs: 0.60, foodCap: 130, fursCap: 55 } }
      ]
    },
    {
      id: 'weaver', category: 'industry', core: false, era: 1, zone: 'industry',
      unlockTech: 'weaving', baseCost: { lumber: 88, furs: 38, fabric: 5 }, costScale: 1.32,
      tiers: [
        { era: 1, upgradeTech: null, landName: '织布坊', oceanName: '藻网织室', stats: { artisanSlots: 1, fabricYield: 0.04, morale: 1.5 } },
        { era: 2, upgradeTech: 'loom_weaving', landName: '精纺染坊', oceanName: '发光藻锦坊', stats: { artisanSlots: 1, fabricYield: 0.06, morale: 2.5 } }
      ]
    },
    {
      id: 'irrigation', category: 'food', core: false, era: 1, zone: 'farm',
      unlockTech: 'irrigation_tech', baseCost: { stone: 85, lumber: 55, tools: 4 }, costScale: 1.34,
      tiers: [
        { era: 1, upgradeTech: null, landName: '灌溉水渠', oceanName: '洋流导流渠', stats: { foodBonus: 0.15 } },
        { era: 2, upgradeTech: 'stone_aqueduct', landName: '石砌高架水渠', oceanName: '承压暖流干渠', stats: { foodBonus: 0.22, morale: 1 } }
      ]
    },
    {
      id: 'culture', category: 'science', core: false, era: 1, zone: 'center',
      unlockTech: 'totem_rite', baseCost: { stone: 130, lumber: 95, masonry: 5, furs: 36 }, costScale: 1.36,
      tiers: [
        { era: 1, upgradeTech: null, landName: '图腾广场', oceanName: '圣石礁台', stats: { morale: 5, maxMorale: 2 } },
        { era: 2, upgradeTech: 'civic_theatre', landName: '露天剧场', oceanName: '声波礼堂', stats: { morale: 7.5, maxMorale: 3 } }
      ]
    },
    {
      id: 'fortress', category: 'civic', core: false, era: 1, zone: 'river',
      unlockTech: 'watchtower_tech', baseCost: { lumber: 78, stone: 56, fabric: 4 }, costScale: 1.36,
      tiers: [
        { era: 1, upgradeTech: null, landName: '木栅哨塔', oceanName: '珊瑚哨塔', stats: { soldierSlots: 2, defBonus: 0.20, armyBonus: 0 } },
        { era: 2, upgradeTech: 'bronze_levy', landName: '石墙兵营', oceanName: '礁甲军营', stats: { soldierSlots: 3, defBonus: 0.30, armyBonus: 0.05 } },
        { era: 3, upgradeTech: 'iron_infantry', landName: '铁甲要塞', oceanName: '深海钢堡', stats: { soldierSlots: 4, defBonus: 0.45, armyBonus: 0.08 } }
      ]
    },
    {
      id: 'treasury_bank', category: 'civic', core: false, isStorage: true, era: 2, zone: 'center',
      unlockTech: 'coinage', baseCost: { stone: 190, masonry: 14, bronze: 8, gold: 120 }, costScale: 1.38,
      tiers: [
        { era: 2, upgradeTech: null, landName: '城邦金库', oceanName: '珠贝司库', stats: { bankerSlots: 2, goldCap: 950, taxBonus: 0.06 } },
        { era: 3, upgradeTech: 'mint_reform', landName: '帝国铸币厂', oceanName: '深海铭币署', stats: { bankerSlots: 2, goldCap: 3000, taxBonus: 0.10 } }
      ]
    },
    {
      id: 'harbor_wharf', category: 'civic', core: false, era: 2, zone: 'river',
      unlockTech: 'river_wharf', baseCost: { lumber: 240, stone: 190, bronze: 14, fabric: 10, gold: 220 }, costScale: 1.38,
      tiers: [
        { era: 2, upgradeTech: null, landName: '河港商栈', oceanName: '洋流商栈', stats: { tradeRoutes: 2, bankerSlots: 1, tradeVol: 0.04 } },
        { era: 3, upgradeTech: 'grand_harbor_tech', landName: '帝国大港', oceanName: '洋流总港', stats: { tradeRoutes: 3, bankerSlots: 1, tradeVol: 0.08 } }
      ]
    },
    {
      id: 'sun_temple', category: 'civic', core: false, era: 2, zone: 'center',
      unlockTech: 'sun_cult', baseCost: { stone: 280, masonry: 24, bronze: 18, gold: 320 }, costScale: 1.42,
      tiers: [
        { era: 2, upgradeTech: null, landName: '祭司神庙', oceanName: '潮汐圣殿', stats: { globalBonus: 0.02, morale: 3 } }
      ]
    },
    {
      id: 'coal_mine', category: 'resource', core: false, isStorage: true, era: 3, zone: 'quarry',
      unlockTech: 'coal_prospecting', baseCost: { lumber: 260, stone: 320, iron: 14, gold: 450 }, costScale: 1.36,
      tiers: [
        { era: 3, upgradeTech: null, landName: '煤矿竖井', oceanName: '热泉硫碳井', stats: { passiveCoal: 0.90, coalBonus: 0.15, coalCap: 300 } }
      ]
    },
    {
      id: 'watermill', category: 'industry', core: false, era: 3, zone: 'farm',
      unlockTech: 'mechanical_power', baseCost: { lumber: 300, stone: 340, iron: 20, masonry: 16, gold: 580 }, costScale: 1.36,
      tiers: [
        { era: 3, upgradeTech: null, landName: '水车磨坊', oceanName: '潮汐轮机站', stats: { foodModeBonus: 0.16, mwPerSlot: 3 } }
      ]
    },
    {
      id: 'observatory', category: 'science', core: false, isStorage: true, era: 3, zone: 'academy',
      unlockTech: 'optical_astronomy', baseCost: { stone: 440, masonry: 26, glass: 14, steel: 110, gold: 1100 }, costScale: 1.38,
      tiers: [
        { era: 3, upgradeTech: null, landName: '观星天文台', oceanName: '晶镜观潮台', stats: { scholarSlots: 1, baseKnowCap: 420, poweredKnowCap: 1650, poweredKnowBonus: 0.10 } }
      ]
    },
    {
      id: 'printing_hall', category: 'science', core: false, isStorage: true, era: 3, zone: 'academy',
      unlockTech: 'movable_type', baseCost: { lumber: 360, iron: 24, steel: 95, fabric: 22, gold: 980 }, costScale: 1.38,
      tiers: [
        { era: 3, upgradeTech: null, landName: '活字印书坊', oceanName: '声纹铭印厅', stats: { scholarSlots: 1, knowCap: 560, academySynergy: 0.035 } }
      ]
    },
    {
      id: 'glass_foundry', category: 'industry', core: false, era: 3, zone: 'industry', fireRelated: true,
      unlockTech: 'glass_blowing', baseCost: { stone: 340, coal: 150, iron: 18, masonry: 18, gold: 760 }, costScale: 1.36,
      tiers: [
        { era: 3, upgradeTech: null, landName: '玻璃工坊', oceanName: '热泉晶镜室', stats: { artisanSlots: 2, glassSpeed: 0.18, glassYield: 0.05 } }
      ]
    },
    {
      id: 'steam_boiler', category: 'industry', core: false, era: 3, zone: 'industry', fireRelated: true,
      unlockTech: 'experimental_steam', baseCost: { steel: 180, iron: 85, masonry: 60, coal: 620, gold: 2900 }, costScale: 1.46,
      tiers: [
        { era: 3, upgradeTech: null, landName: '实验蒸汽锅炉', oceanName: '热泉超压涡轮', stats: { mw: 6, coalPerSec: 0.65, smelterSlots: 1 } }
      ]
    }
  ];

  const BUILDING_BY_ID = Object.fromEntries(BUILDINGS.map(b => [b.id, b]));
  const BUILDING_CAT_BY_ID = Object.fromEntries(BUILDING_CATEGORIES.map(c => [c.id, c]));

  // 严格按 upgradeTech 决定建筑阶位（永不按 state.era 偷跑跳级）
  function getBuildingTier(bldId, techs) {
    const def = BUILDING_BY_ID[bldId];
    if (!def) return { tierIndex: 0, tierNumber: 1, tier: null };
    const t = techs || {};
    let idx = 0;
    for (let i = 1; i < def.tiers.length; i++) {
      const ut = def.tiers[i].upgradeTech;
      if (ut && t[ut]) idx = i;
    }
    return { tierIndex: idx, tierNumber: idx + 1, tier: def.tiers[idx] };
  }

  function getBuildingName(bldId, techs, isAquatic) {
    const { tier } = getBuildingTier(bldId, techs);
    if (!tier) return bldId;
    return isAquatic ? tier.oceanName : tier.landName;
  }

  return {
    BUILDING_CATEGORIES,
    BUILDINGS,
    BUILDING_BY_ID,
    BUILDING_CAT_BY_ID,
    getBuildingTier,
    getBuildingName
  };
});
