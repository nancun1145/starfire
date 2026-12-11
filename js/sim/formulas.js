// 星火 Sim Core V2 · 严格守恒经济与数值公式内核
// 彻底封堵 4 个 P0 漏洞：
//  1) 商路严格校验库存/正流入与国库金币，0 余额绝不白嫖进口或印钞，且硬锁防套利红线 sell <= buy * 0.85；
//  2) 蒸汽锅炉按实际可用煤流逐台核算，1 座煤矿绝不养无限锅炉；
//  3) 双轴高炉先算实际点燃燃料槽，再严格裁剪铁矿增幅槽与炼钢槽，0 燃料 = 0% 增幅、0 炼钢；
//  4) 自动工坊改用按权重并联配额池（Proportional Pool），杜绝固定顺序饿死水泥/玻璃；
// 完整落地：3B 精简策略玩具（Era 1 鲜食/备冬或菌床堆肥、Era 2 商路+税率、Era 3 双轴高炉+自定义优先级电网）+ 4A 五大生态机制分歧。
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(require('../data/index'), require('./prestige'));
  } else {
    root.STARFIRE_V2 = root.STARFIRE_V2 || {};
    root.STARFIRE_V2.formulas = factory(root.STARFIRE_V2.data, root.STARFIRE_V2.prestige);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (DATA, PRESTIGE) {
  'use strict';

  function hasDoctrine(state, choiceId) {
    const d = state.doctrines || {};
    for (const k of Object.keys(d)) {
      if (d[k] === choiceId) return true;
    }
    return false;
  }

  function isBaseResUnlocked(state, resId) {
    const def = DATA.BASE_RES_BY_ID[resId];
    if (!def) return false;
    if (def.initialUnlocked) return true;
    if (def.unlockTech && state.techs[def.unlockTech]) return true;
    return (state.res[resId] || 0) > 0;
  }

  function isCraftUnlocked(state, craftId) {
    const def = DATA.CRAFT_RES_BY_ID[craftId];
    if (!def) return false;
    if (def.unlockTech && state.techs[def.unlockTech]) return true;
    return (state.crafts[craftId] || 0) > 0;
  }

  function getSeasonProgress(state) {
    return (((state.seasonProgress || 0) % 4) + 4) % 4;
  }

  function getSeason(state) {
    const idx = Math.floor(getSeasonProgress(state)) % 4;
    return DATA.SEASONS[idx] || DATA.SEASONS[0];
  }

  function getDayInSeason(state) {
    const frac = getSeasonProgress(state) - Math.floor(getSeasonProgress(state));
    return Math.min(DATA.DAYS_PER_SEASON, Math.floor(frac * DATA.DAYS_PER_SEASON) + 1);
  }

  function getWeather(state) {
    return DATA.WEATHERS[state.weather] || DATA.WEATHERS.sunny;
  }

  function getIntegratedProvinceCount(state) {
    let n = 0;
    for (const nb of DATA.NEIGHBORS) {
      const st = state.neighbors && state.neighbors[nb.id];
      if (st && (st.status === 'occupied' || st.status === 'annexed' || st.status === 'purchased')) n++;
    }
    return n;
  }

  function getProvinceGarrisonReq(state, nbId) {
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    if (!nb) return 2;
    let req = nb.garrisonLock;
    if (state.gov === 'empire_monarchy') req -= 1;
    if (state.techs.steel_logistics) req -= 1;
    return Math.max(1, req);
  }

  function getTotalLockedSoldiers(state) {
    if (state.unified) return 0;
    let locked = 0;
    for (const nb of DATA.NEIGHBORS) {
      const st = state.neighbors && state.neighbors[nb.id];
      if (st && st.status === 'occupied') locked += getProvinceGarrisonReq(state, nb.id);
    }
    return locked;
  }

  function getPurchasedUpkeepCount(state) {
    if (state.unified || state.gov === 'federation') return 0;
    let c = 0;
    for (const nb of DATA.NEIGHBORS) {
      const st = state.neighbors && state.neighbors[nb.id];
      if (st && st.status === 'purchased') c++;
    }
    return c;
  }

  function getAnnexStressCount(state) {
    if (state.unified || state.gov === 'federation') return 0;
    let c = 0;
    for (const nb of DATA.NEIGHBORS) {
      const st = state.neighbors && state.neighbors[nb.id];
      if (st && st.status === 'annexed') c++;
    }
    return c;
  }

  function getMaxTaxRate(state) {
    let maxT = 40;
    if (state.techs.mint_reform) maxT += 5;
    if (state.gov === 'oligarchy') maxT = Math.max(maxT, 50);
    if (state.gov === 'guild_commonwealth') maxT = Math.max(maxT, 55);
    if (hasDoctrine(state, 'civic_rites')) maxT -= 5;
    return Math.max(25, maxT);
  }

  function getTradeRouteCap(state, profile) {
    if (!state.techs.river_wharf) return 0;
    const wharfTier = DATA.getBuildingTier('harbor_wharf', state.techs).tier;
    const perWharf = (wharfTier && wharfTier.stats.tradeRoutes) || 2;
    let cap = (state.buildings.harbor_wharf || 0) * perWharf;
    if (profile && profile.mods && profile.mods.freeTradeRoutes) cap += profile.mods.freeTradeRoutes;
    if (state.techs.diplomatic_envoys) cap += 1;
    if (state.techs.merchant_fleet) cap += 1;
    if ((state.wonders.bronze || 0) >= 2) cap += 2;
    if ((state.wonders.iron || 0) >= 2) cap += 2;
    if (hasDoctrine(state, 'maritime_commerce')) cap += 2;
    if (hasDoctrine(state, 'autonomous_provinces')) cap += 2;
    return cap;
  }

  function getUsedTradeRoutes(state) {
    let used = 0;
    for (const k of Object.keys(state.tradeRoutes || {})) {
      used += Math.abs(state.tradeRoutes[k] || 0);
    }
    return used;
  }

  function getTradeDiscountMult(state, profile) {
    let m = (profile && profile.mods && profile.mods.tradeDiscountMult) || 1.0;
    if (state.techs.standard_weights) m *= 0.94;
    if (state.gov === 'oligarchy' || state.gov === 'guild_commonwealth') m *= 0.84;
    if (hasDoctrine(state, 'maritime_commerce')) m *= 0.90;
    if (hasDoctrine(state, 'frontier_hegemony')) m *= 1.06;
    return Math.max(0.60, m);
  }

  function getTradeSellBonusMult(state) {
    let m = 1.0;
    if (state.techs.imperial_exchange) m += 0.12 + Math.min(0.16, (state.buildings.market || 0) * 0.04);
    return Math.min(1.30, m);
  }

  // 防套利绝对红线：任何叠加后严格满足 sellPrice <= buyPrice * 0.85
  function getMarketUnitPrice(state, profile, resId, side) {
    const def = DATA.BASE_RES_BY_ID[resId];
    if (!def || !def.tradeable) return 0;
    const rawSell = Math.max(0.2, def.marketSell * getTradeSellBonusMult(state));
    const rawBuy = Math.max(0.5, def.marketBuy * getTradeDiscountMult(state, profile));
    const safeBuy = Math.max(rawBuy, rawSell / 0.85);
    return side === 'buy' ? safeBuy : rawSell;
  }

  function getPopCap(state, profile) {
    const hSt = DATA.getBuildingTier('housing', state.techs).tier.stats;
    const mSt = DATA.getBuildingTier('mansion', state.techs).tier.stats;
    const builtRaw = (state.buildings.housing || 0) * hSt.popCap + (state.buildings.mansion || 0) * mSt.popCap;
    const mult = (profile && profile.mods && profile.mods.housingCapMult) || 1.0;
    const builtCap = builtRaw > 0 ? Math.max(1, Math.floor(builtRaw * mult)) : 0;
    return 1 + builtCap;
  }

  function getJobCap(state, profile, jobId) {
    const def = DATA.JOB_BY_ID[jobId];
    if (!def) return 0;
    if (def.uncapped) return getPopCap(state, profile);
    const b = state.buildings;
    if (jobId === 'artisan') {
      const wSt = DATA.getBuildingTier('workshop', state.techs).tier.stats;
      return (b.workshop || 0) * wSt.artisanSlots + (b.weaver || 0) * 1 + (b.glass_foundry || 0) * 2;
    }
    if (jobId === 'smelter') {
      const sSt = DATA.getBuildingTier('smelter', state.techs).tier.stats;
      return (b.smelter || 0) * sSt.smelterSlots + (b.steam_boiler || 0) * 1;
    }
    if (jobId === 'banker') {
      const mSt = DATA.getBuildingTier('market', state.techs).tier.stats;
      const bSt = DATA.getBuildingTier('treasury_bank', state.techs).tier.stats;
      return (b.market || 0) * (mSt.bankerSlots || 0) + (b.treasury_bank || 0) * (bSt.bankerSlots || 2) + (b.harbor_wharf || 0) * 1;
    }
    if (jobId === 'scholar') {
      const lSt = DATA.getBuildingTier('library', state.techs).tier.stats;
      return (b.library || 0) * lSt.scholarSlots + (b.observatory || 0) * 1 + (b.printing_hall || 0) * 1;
    }
    if (jobId === 'soldier') {
      const fSt = DATA.getBuildingTier('fortress', state.techs).tier.stats;
      return (b.fortress || 0) * fSt.soldierSlots;
    }
    return 0;
  }

  function getMaxQueue(state, profile) {
    const base = 5 + ((profile && profile.mods && profile.mods.queueCapBonus) || 0) + PRESTIGE.getQueueBonus(state.prestige);
    return base * PRESTIGE.getQueueMult(state.prestige);
  }

  function computeGovDriftPenalty(state) {
    if (state.era < 2 || state.gov !== 'anarchy') return 0;
    const excess = Math.max(0, state.pop - 16);
    return Math.min(0.14, excess * 0.004);
  }

  function computeMorale(state, profile, isStarving) {
    const mods = profile.mods;
    const w = getWeather(state);
    const b = state.buildings;
    const harshMult = (state.challenges && state.challenges.harsh_winter) ? 1.35 : 1.0;

    const mSt = DATA.getBuildingTier('mansion', state.techs).tier.stats;
    const cSt = DATA.getBuildingTier('culture', state.techs).tier.stats;
    const wvSt = DATA.getBuildingTier('weaver', state.techs).tier.stats;
    const irSt = DATA.getBuildingTier('irrigation', state.techs).tier.stats;

    let maxMorale = 125;
    maxMorale += (b.culture || 0) * (cSt.maxMorale || 2);
    if ((state.wonders.stone || 0) >= 1) maxMorale += 4;
    if ((state.wonders.bronze || 0) >= 1) maxMorale += 4;
    if ((state.wonders.iron || 0) >= 1) maxMorale += 5;
    if (state.gov === 'republic') maxMorale += 5;
    if (hasDoctrine(state, 'megalith_ritual')) maxMorale += 3;
    if (hasDoctrine(state, 'civic_rites')) maxMorale += 4;
    if (hasDoctrine(state, 'autonomous_provinces')) maxMorale += 4;
    if ((state.buffs.festival || 0) > 0) maxMorale += 8;
    maxMorale = Math.min(165, maxMorale);

    let pos = 100 + (mods.moraleBonus || 0);
    if (state.techs.fire) pos += 6;
    pos += (b.mansion || 0) * (mSt.morale || 2);
    pos += (b.weaver || 0) * (wvSt.morale || 1.5);
    pos += (b.irrigation || 0) * (irSt.morale || 0);
    pos += (b.sun_temple || 0) * 3;
    const cultScale = state.gov === 'democracy' ? 1.30 : 1.0;
    pos += (b.culture || 0) * (cSt.morale || 5) * cultScale;

    if (state.gov === 'republic') pos += 5;
    if (hasDoctrine(state, 'megalith_ritual')) pos += 4;
    if (hasDoctrine(state, 'civic_rites')) pos += 5;
    if ((state.buffs.festival || 0) > 0) pos += hasDoctrine(state, 'artisan_craft') ? 10 : 14;
    if (state.techs.coinage && state.taxRate < 20) pos += (20 - state.taxRate) * 0.5;
    if (w.moraleMod > 0) pos += w.moraleMod;
    if ((state.buffs.eventMorale || 0) > 0 && (state.buffs.eventMoraleVal || 0) > 0) pos += state.buffs.eventMoraleVal;

    // 先按 maxMorale 封顶正面士气，再减去全部负面压力（杜绝溢出士气白嫖重税）
    let val = Math.min(maxMorale, pos);

    const stressFree = 10 + (b.mansion || 0) * 5;
    const crowdPen = Math.max(0, state.pop - stressFree) * 0.42 * mods.overcrowdMoralePenaltyMult;
    const soldierPen = (state.jobs.soldier || 0) * 0.42 * (mods.soldierMoralePenaltyMult || 1.0);

    let taxPen = 0;
    if (state.techs.coinage && state.taxRate > 20) {
      let penScale = 1.15;
      if (state.gov === 'oligarchy' || state.gov === 'guild_commonwealth') penScale *= 0.60;
      else if (state.gov === 'republic') penScale *= 0.75;
      if (hasDoctrine(state, 'codified_law')) penScale *= 0.80;
      taxPen = (state.taxRate - 20) * penScale;
    }

    let govNeg = 0;
    if (state.gov === 'autocracy' || state.gov === 'empire_monarchy') govNeg = 4;
    const docNeg = hasDoctrine(state, 'codified_law') ? 2 : 0;
    const warPen = (state.buffs.warWeary || 0) > 0 ? 8 : 0;
    const annexPen = getAnnexStressCount(state) * 2.5;
    let weatherNeg = 0;
    if (w.moraleMod < 0) {
      if (!(w.isWet && mods.rainMoraleImmune) && !(w.isDrought && mods.droughtImmune)) {
        weatherNeg = Math.abs(w.moraleMod) * mods.weatherPenaltyMult * harshMult;
      }
    }
    const evNeg = ((state.buffs.eventMorale || 0) > 0 && (state.buffs.eventMoraleVal || 0) < 0) ? Math.abs(state.buffs.eventMoraleVal) : 0;
    const starvePen = isStarving ? 25 : 0;

    val -= (crowdPen + soldierPen + taxPen + govNeg + docNeg + warPen + annexPen + weatherNeg + evNeg + starvePen);
    val = Math.max(50, Math.min(maxMorale, Math.round(val)));

    // Evolve 不对称士气倍率
    const prodMult = val < 100 ? (val / 100) : (1 + (val - 100) / 200);

    return {
      value: val,
      max: Math.round(maxMorale),
      prodMult,
      lowTaxGolden: !!(state.techs.coinage && state.taxRate <= 15 && !isStarving),
      breakdown: {
        pos: Math.round(Math.min(maxMorale, pos)),
        crowd: -Math.round(crowdPen),
        soldier: -Math.round(soldierPen),
        tax: -Math.round(taxPen),
        other: -Math.round(govNeg + docNeg + warPen + annexPen + weatherNeg + evNeg + starvePen)
      }
    };
  }

  function computeArmyPower(state, profile, useOnlyFree) {
    const totalSoldiers = state.jobs.soldier || 0;
    const locked = useOnlyFree ? getTotalLockedSoldiers(state) : 0;
    const effSoldiers = Math.max(0, totalSoldiers - locked);
    const fSt = DATA.getBuildingTier('fortress', state.techs).tier.stats;
    const perSoldier = state.era >= 3 ? 11 : (state.era >= 2 ? 9 : 7);

    let mult = profile.mods.armyPowerMult;
    mult *= 1 + (state.buildings.fortress || 0) * (fSt.armyBonus || 0);
    if (state.techs.phalanx_tactics) mult *= 1.22;
    if (state.techs.meteoric_iron_study) mult *= 1.08;
    if (state.techs.folded_forging_slag) mult *= 1.10;
    if (state.techs.steel_logistics) mult *= 1.20;
    if (state.gov === 'autocracy') mult *= 1.28;
    else if (state.gov === 'empire_monarchy') mult *= 1.32;
    else if (state.gov === 'democracy' || state.gov === 'guild_commonwealth' || state.gov === 'republic') mult *= 0.90;
    if (hasDoctrine(state, 'nomad_hunt')) mult *= 1.16;
    if (hasDoctrine(state, 'agrarian_settle')) mult *= 0.94;
    if (hasDoctrine(state, 'frontier_hegemony')) mult *= 1.18;
    if (hasDoctrine(state, 'maritime_commerce')) mult *= 0.92;
    if (hasDoctrine(state, 'centralized_highways')) mult *= 1.18;
    if ((state.buffs.drill || 0) > 0) mult *= 1.14;

    const mercBonus = (state.buffs.merc || 0) > 0 ? 26 : 0;
    return Math.round(effSoldiers * perSoldier * mult + mercBonus);
  }

  function getNeighborEffectiveMil(state, nbId) {
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    const st = state.neighbors && state.neighbors[nbId];
    if (!nb || !st) return 50;
    let base = state.era >= 3 ? nb.milIron : nb.milBronze;
    if (state.challenges && state.challenges.iron_will) base *= 1.20;
    const intelCut = Math.min(0.24, (st.intel || 0) * 0.08);
    const unrestCut = Math.min(0.20, (st.unrest || 0) * 0.004);
    const docCut = hasDoctrine(state, 'centralized_highways') ? 0.08 : 0;
    return Math.max(12, Math.round(base * (1 - intelCut - unrestCut - docCut)));
  }

  function getProvincePurchaseGold(state, nbId) {
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    const st = state.neighbors && state.neighbors[nbId];
    if (!nb || !st) return 9999;
    let g = nb.purchaseGold;
    if (state.gov === 'guild_commonwealth') g *= 0.85;
    if (hasDoctrine(state, 'autonomous_provinces')) g *= 0.90;
    if (st.status === 'allied') g *= 0.85;
    return Math.round(g);
  }

  function getProvinceAnnexReq(state, nbId) {
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    if (!nb) return { morale: 105, maxHstl: 25, cost: { gold: 2000 } };
    let reqM = nb.annexReqMorale;
    let maxH = nb.annexMaxHstl;
    if (state.gov === 'republic') { reqM -= 3; maxH += 6; }
    if (hasDoctrine(state, 'autonomous_provinces')) { reqM -= 3; maxH += 5; }
    const cost = {};
    const disc = hasDoctrine(state, 'autonomous_provinces') ? 0.90 : 1.0;
    for (const [k, v] of Object.entries(nb.annexCost)) cost[k] = Math.round(v * disc);
    return { morale: reqM, maxHstl: maxH, cost };
  }

  function getPowerModuleMW(state, pmId) {
    const pm = DATA.POWER_MODULE_BY_ID[pmId];
    if (!pm) return 0;
    if (pmId === 'academy') return pm.mw + (state.buildings.observatory || 0);
    return pm.mw;
  }

  function getBuildingCost(state, profile, bldId, level) {
    const def = DATA.BUILDING_BY_ID[bldId];
    if (!def) return {};
    const lv = typeof level === 'number' ? level : (state.buildings[bldId] || 0);
    const mods = profile.mods;
    const ironWillDelta = (state.challenges && state.challenges.iron_will) ? 0.02 : 0;
    const scale = Math.max(1.12, def.costScale + (mods.costScaleDelta || 0) + PRESTIGE.getCreepDelta(state.prestige) + ironWillDelta);
    const mult = Math.pow(scale, lv);

    let disc = mods.buildCostMult;
    if (state.techs.masonry_engineering) disc *= 0.96;
    if (hasDoctrine(state, 'artisan_craft')) disc *= 0.96;
    if (hasDoctrine(state, 'frontier_hegemony')) disc *= 0.96;
    if (hasDoctrine(state, 'heavy_machinery')) disc *= 0.96;
    if (def.fireRelated) disc *= mods.fireSmeltCostMult;

    const cost = {};
    for (const [resId, baseVal] of Object.entries(def.baseCost)) {
      let c = baseVal * mult * disc;
      if (resId === 'stone') c *= mods.stoneBuildCostMult;
      if (resId === 'masonry' && state.techs.iron_rebar) c *= 0.90;
      cost[resId] = Math.max(1, Math.round(c));
    }
    return cost;
  }

  function getTechCost(state, profile, techId) {
    const t = DATA.TECH_BY_ID[techId];
    if (!t) return {};
    const mods = profile.mods;
    let mult = mods.techCostMult;
    if (t.fireRelated) mult *= mods.fireSmeltCostMult;
    const cost = {};
    for (const [k, v] of Object.entries(t.cost)) cost[k] = Math.max(1, Math.round(v * mult));
    return cost;
  }

  function getWonderStageCost(state, wonderKey, stageIdx) {
    const w = DATA.WONDERS[wonderKey];
    if (!w || !w.stages[stageIdx]) return {};
    let disc = 1.0;
    if (state.gov === 'theocracy') disc *= 0.90;
    if (hasDoctrine(state, 'megalith_ritual')) disc *= 0.92;
    if (hasDoctrine(state, 'civic_rites')) disc *= 0.92;
    const cost = {};
    for (const [k, v] of Object.entries(w.stages[stageIdx].cost)) {
      cost[k] = Math.max(1, Math.round(v * disc));
    }
    return cost;
  }

  function getResourceCap(state, profile, resId, academyPowered) {
    const def = DATA.BASE_RES_BY_ID[resId];
    if (!def) return Infinity;
    const mods = profile.mods;
    const storeMult = PRESTIGE.getStorageMult(state.prestige);
    const b = state.buildings;

    const granSt = DATA.getBuildingTier('granary', state.techs).tier.stats;
    const shedSt = DATA.getBuildingTier('shed', state.techs).tier.stats;
    const libSt = DATA.getBuildingTier('library', state.techs).tier.stats;
    const mktSt = DATA.getBuildingTier('market', state.techs).tier.stats;
    const mineSt = DATA.getBuildingTier('metal_mine', state.techs).tier.stats;
    const lumSt = DATA.getBuildingTier('lumber_camp', state.techs).tier.stats;
    const qrySt = DATA.getBuildingTier('quarry_pit', state.techs).tier.stats;
    const bnkSt = DATA.getBuildingTier('treasury_bank', state.techs).tier.stats;

    let cap = def.baseCap;
    if (state.techs.basketry && (resId === 'food' || resId === 'lumber' || resId === 'stone')) cap += 35;

    let bldDelta = 0;
    if (resId === 'food') {
      bldDelta += (b.granary || 0) * granSt.foodCap + (b.pasture || 0) * 130;
    } else if (resId === 'rations') {
      bldDelta += (b.granary || 0) * (granSt.rationsCap || 160);
    } else if (resId === 'lumber') {
      bldDelta += (b.shed || 0) * shedSt.matCap + (b.granary || 0) * granSt.baseResCap + (b.lumber_camp || 0) * lumSt.lumberCap;
    } else if (resId === 'stone') {
      bldDelta += (b.shed || 0) * shedSt.matCap + (b.granary || 0) * granSt.baseResCap + (b.quarry_pit || 0) * qrySt.stoneCap;
    } else if (resId === 'furs') {
      bldDelta += (b.shed || 0) * shedSt.fursCap + (b.hunting_camp || 0) * 45 + (b.pasture || 0) * 55;
    } else if (resId === 'copper' || resId === 'tin' || resId === 'iron_ore') {
      bldDelta += (b.shed || 0) * shedSt.oreCap + (b.metal_mine || 0) * mineSt.oreCap;
    } else if (resId === 'coal') {
      bldDelta += (b.shed || 0) * shedSt.oreCap + (b.coal_mine || 0) * 300;
    } else if (resId === 'gold') {
      bldDelta += (b.market || 0) * (mktSt.goldCap || 0) + (b.treasury_bank || 0) * (bnkSt.goldCap || 700);
    } else if (resId === 'knowledge') {
      bldDelta += (b.library || 0) * libSt.knowCap;
      const obsCap = academyPowered ? 1650 : 420;
      bldDelta += (b.observatory || 0) * obsCap;
      bldDelta += (b.printing_hall || 0) * 560;
      if ((state.wonders.stone || 0) >= 2) bldDelta += 120;
      if ((state.wonders.bronze || 0) >= 3) bldDelta += 350;
      if ((state.wonders.iron || 0) >= 2) bldDelta += 900;
      if (hasDoctrine(state, 'natural_optics')) bldDelta += 500;
    }

    cap += bldDelta * storeMult;

    let mult = 1.0;
    if (resId === 'knowledge') {
      mult *= mods.knowledgeCapMult;
    } else {
      mult *= mods.capMult;
      if (hasDoctrine(state, 'agrarian_settle')) mult *= 1.10;
      if ((state.wonders.iron || 0) >= 1) mult *= 1.12;
    }
    return Math.round(cap * mult);
  }

  function computeCraftYieldMult(state, profile, craftId) {
    const mods = profile.mods;
    const b = state.buildings;
    let y = mods.craftMult;
    if (craftId === 'tools' || craftId === 'bronze' || craftId === 'iron' || craftId === 'steel') y *= mods.metalCraftMult;
    if (craftId === 'glass' || craftId === 'fabric') y *= mods.glassCraftMult;

    let add = 0;
    const wSt = DATA.getBuildingTier('workshop', state.techs).tier.stats;
    add += Math.min(0.12, (b.workshop || 0) * (wSt.craftYield || 0));
    if (craftId === 'fabric') {
      const wvSt = DATA.getBuildingTier('weaver', state.techs).tier.stats;
      add += Math.min(0.12, (b.weaver || 0) * (wvSt.fabricYield || 0.04));
      if (state.techs.weaving) add += 0.06;
    }
    if (craftId === 'masonry') {
      const smSt = DATA.getBuildingTier('smelter', state.techs).tier.stats;
      add += Math.min(0.10, (b.smelter || 0) * (smSt.masonryYield || 0));
    }
    if ((craftId === 'tools' || craftId === 'masonry') && state.techs.alloy_ratio_trials) add += 0.06;
    if (craftId === 'bronze' && state.techs.double_bellows) add += 0.06;
    if ((craftId === 'bronze' || craftId === 'tools') && state.techs.metallurgy_casting) add += 0.08;
    if ((craftId === 'bronze' || craftId === 'tools') && state.techs.bloomery_sponge_iron) add += 0.05;
    if (craftId === 'glass') add += Math.min(0.12, (b.glass_foundry || 0) * 0.05) + (hasDoctrine(state, 'natural_optics') ? 0.12 : 0);
    if ((craftId === 'iron' || craftId === 'steel') && state.techs.high_pressure_vessel) add += 0.08;

    if ((state.wonders.stone || 0) >= 3) add += 0.06;
    if ((state.wonders.bronze || 0) >= 3 && craftId === 'bronze') add += 0.08;
    if ((state.wonders.iron || 0) >= 3 && (craftId === 'steel' || craftId === 'masonry' || craftId === 'glass')) add += 0.10;
    if (state.techs.metallurgy_casting) add += 0.05;
    if (state.techs.folded_forging_slag) add += 0.05;
    if (state.gov === 'guild_commonwealth') add += 0.08;
    if (hasDoctrine(state, 'artisan_craft')) add += 0.05;
    if (hasDoctrine(state, 'codified_law')) add += 0.05;

    const run1Yield = Math.min(1.65, y * (1 + add));
    return run1Yield * PRESTIGE.getCraftYieldMult(state.prestige, state.challenges);
  }

  // =========================================================================
  // 核心经济瞬时速率求解器（严格物质/燃料/货币/电力守恒，支持任意 dt 校验）
  // =========================================================================
  function computeRates(state, profile, dtHint) {
    const dt = Math.max(0.25, Math.min(5.0, dtHint || 1.0));
    const mods = profile.mods;
    const season = getSeason(state);
    const weather = getWeather(state);
    const b = state.buildings;
    const j = state.jobs;
    const harshMult = (state.challenges && state.challenges.harsh_winter) ? 1.35 : 1.0;

    // 饥荒判定：仅当鲜粮与耐储干粮双双见底时触发饥荒！
    const hasRations = (state.res.rations || 0) > 0.05;
    const hasFood = (state.res.food || 0) > 0.05;
    const isStarving = state.pop > 0 && !hasFood && !hasRations;

    const morale = computeMorale(state, profile, isStarving);
    const eraMeta = DATA.ERAS[state.era] || DATA.ERAS[1];

    // 1. 分区加法池 globalBase（严守各时代红线）
    let globalAdd = 0;
    const mktSt = DATA.getBuildingTier('market', state.techs).tier.stats;
    globalAdd += Math.min(0.08, (b.market || 0) * (mktSt.globalBonus || 0.015));
    const templePer = state.gov === 'theocracy' ? 0.04 : 0.02;
    globalAdd += Math.min(state.gov === 'theocracy' ? 0.16 : 0.10, (b.sun_temple || 0) * templePer);
    if ((state.wonders.stone || 0) >= 3) globalAdd += 0.04;
    if ((state.wonders.stone || 0) >= 4) globalAdd += 0.04;
    if ((state.wonders.bronze || 0) >= 4) globalAdd += 0.05;
    if ((state.wonders.iron || 0) >= 4) globalAdd += 0.06;

    let allyTribBonus = 0;
    let provBonus = 0;
    const perProv = state.gov === 'federation' ? 0.04 : 0.03;
    for (const nb of DATA.NEIGHBORS) {
      const st = state.neighbors && state.neighbors[nb.id];
      if (!st) continue;
      if (st.status === 'allied' || st.status === 'tributary') allyTribBonus += 0.025;
      else if (st.status === 'occupied' || st.status === 'annexed' || st.status === 'purchased') provBonus += perProv;
    }
    globalAdd += Math.min(0.075, allyTribBonus) + provBonus;
    if (state.unified) globalAdd += (state.gov === 'federation' ? 0.22 : 0.14);
    if ((state.buffs.prod || 0) > 0) globalAdd += 0.06;

    // 气候、季节与植物光合节律修正
    let weatherMult = weather.prodMult;
    if (weatherMult < 1.0) {
      if ((weather.isWet && mods.rainMoraleImmune) || (weather.isDrought && mods.droughtImmune)) {
        weatherMult = 1.0;
      } else {
        weatherMult = 1 - (1 - weatherMult) * mods.weatherPenaltyMult * harshMult;
      }
    }
    if (weather.isCold && mods.snowImmune) weatherMult = Math.max(1.0, weatherMult);
    if (weather.isWet && !mods.rainMoraleImmune) weatherMult *= mods.rainProdMult;
    if ((weather.isWet || weather.isCold) && mods.cloudyRainProdMult < 1 && !mods.rainMoraleImmune) {
      weatherMult *= mods.cloudyRainProdMult;
    }
    if ((season.winterCold || weather.isWet || weather.isCold) && mods.winterStormProdMult > 1) {
      weatherMult *= mods.winterStormProdMult;
    }
    if (weather.isSunny && season.summerHeat && mods.sunnyDayProdMult < 1) {
      weatherMult *= mods.sunnyDayProdMult;
    }
    if (season.summerHeat && mods.summerProdBonus > 0) {
      weatherMult *= (1 + mods.summerProdBonus);
    }
    // 4A 植物光合昼季节律
    if (profile.cladeRuleId === 'plant_photosyn') {
      if (weather.isSunny && !season.winterCold) weatherMult *= mods.sunnySeasonProdMult;
      else if (weather.isWet || weather.isCold || season.winterCold) weatherMult *= mods.dimSeasonProdMult;
    }

    const govDrift = computeGovDriftPenalty(state);
    const rawGlobalBase = mods.allProdMult * (1 + globalAdd) * (1 - govDrift) * weatherMult * morale.prodMult;
    const globalBase = Math.min(eraMeta.globalBaseCap || 1.95, rawGlobalBase);
    const globalFinal = globalBase * PRESTIGE.getGlobalMult(state.prestige, state.challenges);
    const workerEff = mods.workerEffMult || 1.0;
    const hungerMult = isStarving ? 0.50 : 1.0;

    // 分项明细收集器
    const breakdowns = {};
    for (const r of DATA.BASE_RESOURCES) breakdowns[r.id] = [];
    const pushBd = (resId, label, rate) => {
      if (Math.abs(rate) > 1e-4 && breakdowns[resId]) {
        breakdowns[resId].push({ label, rate: Math.round(rate * 1000) / 1000 });
      }
    };

    // 2. 先算煤炭与基础木材产出（用于锅炉与高炉的严格燃料守恒！）
    const lumSt = DATA.getBuildingTier('lumber_camp', state.techs).tier.stats;
    const qrySt = DATA.getBuildingTier('quarry_pit', state.techs).tier.stats;
    const earlyLumberForage = !state.techs.stone_axe ? (j.farmer || 0) * 0.45 : 0;
    let lumberGross = ((j.lumberjack || 0) * 1.35 * workerEff + earlyLumberForage) * (1 + (b.lumber_camp || 0) * lumSt.lumberBonus) * mods.lumberMult * globalFinal * hungerMult;
    if ((state.wonders.stone || 0) >= 1) lumberGross *= 1.08;
    pushBd('lumber', profile.isAquatic ? '巨藻采割' : '林木采伐', lumberGross);

    const earlyStoneForage = (isBaseResUnlocked(state, 'stone') && !state.techs.quarrying) ? (j.farmer || 0) * 0.35 : 0;
    let stoneGross = ((j.quarry || 0) * 1.25 * workerEff + earlyStoneForage) * (1 + (b.quarry_pit || 0) * qrySt.stoneBonus) * mods.stoneMult * globalFinal * hungerMult;
    if ((state.wonders.stone || 0) >= 1) stoneGross *= 1.08;
    if ((state.wonders.bronze || 0) >= 1) stoneGross *= 1.08;
    pushBd('stone', profile.isAquatic ? '玄武采掘' : '采石场', stoneGross);
    if (mods.sappyStoneBase > 0 || mods.sappyStonePerPop > 0) {
      const rootStone = (mods.sappyStoneBase + state.pop * mods.sappyStonePerPop) * globalFinal;
      stoneGross += rootStone;
      pushBd('stone', '根系矿化', rootStone);
    }

    let huntMult = mods.huntMult * mods.fursMult;
    if (hasDoctrine(state, 'nomad_hunt')) huntMult *= 1.20;
    let fursGross = 0;
    if (isBaseResUnlocked(state, 'furs')) {
      const hb = mods.huntBuildingMult || 1.0;
      fursGross = ((b.hunting_camp || 0) * 0.50 * hb + (b.pasture || 0) * 0.60 * hb + (j.farmer || 0) * ((b.hunting_camp || 0) > 0 ? 0.14 : 0.05)) * huntMult * globalFinal * hungerMult;
      const freeSoldiers = Math.max(0, (j.soldier || 0) - getTotalLockedSoldiers(state));
      if (mods.guardFursPerFreeSoldier > 0 && freeSoldiers > 0) {
        fursGross += freeSoldiers * mods.guardFursPerFreeSoldier * globalFinal * hungerMult;
      }
      pushBd('furs', profile.isAquatic ? '捕捞与养殖' : '渔猎与畜栏', fursGross);
    }

    // 3. 煤炭基础产出（先不含矿井电网增幅，后续电网按实际供电反馈迭代一次精确收敛！）
    let coalBaseNoPower = 0;
    if (isBaseResUnlocked(state, 'coal')) {
      let cMult = mods.coalMult * (1 + (b.coal_mine || 0) * 0.15);
      if (hasDoctrine(state, 'heavy_machinery')) cMult *= 1.10;
      coalBaseNoPower = ((j.coal_miner || 0) * 1.15 * workerEff + (b.coal_mine || 0) * 0.90) * cMult * globalFinal * hungerMult;
    }

    // 4. 严守恒机械/蒸汽优先级配电网格（P0-2 彻底根治：逐台校验真实供煤！）
    const pwrCfg = state.power || { millPowerSlots: 0, boilersEnabled: 0, coalPriority: 'power', modules: {}, priorityOrder: ['mines', 'academy', 'craft', 'cement'] };
    const mills = b.watermill || 0;
    const millPowerSlots = Math.max(0, Math.min(mills, Math.floor(pwrCfg.millPowerSlots || 0)));
    const millFoodSlots = Math.max(0, mills - millPowerSlots);
    const baseMwPerMill = 3 + (state.techs.precision_machinery ? 1 : 0);
    // 温和季节水文/潮汐发电曲线（冬枯/弱潮 0.78×，鼓励备煤或切优先级）
    const hydroMult = season.hydroMult || 1.0;
    const millMW = Math.floor(millPowerSlots * baseMwPerMill * hydroMult * 10) / 10;

    const totalBoilers = b.steam_boiler || 0;
    const requestedBoilers = pwrCfg.boilersEnabled !== undefined
      ? Math.max(0, Math.min(totalBoilers, Math.floor(pwrCfg.boilersEnabled)))
      : totalBoilers;
    const coalPerBoiler = 0.65;

    // 计算锅炉可合法使用的煤流（严禁凭空造煤！）
    const coalStockRate = Math.max(0, (state.res.coal || 0) / dt);
    const availCoalBeforeConsumers = coalBaseNoPower + coalStockRate;

    // 预先估算高炉燃料煤需求（用于 coalPriority === 'furnace' 时礼让）
    const furnaceActive = !!(state.techs.blast_furnace_tech && (b.smelter || 0) > 0);
    const furnaceSlotsTotal = furnaceActive ? (b.smelter || 0) : 0;
    const fCfg = state.furnace || { woodFuel: 0, coalFuel: 0, ironBoost: 0, steelMode: 0 };
    const fWoodSlots = Math.min(furnaceSlotsTotal, Math.max(0, Math.floor(fCfg.woodFuel || 0)));
    const fCoalSlots = state.techs.coal_prospecting ? Math.min(furnaceSlotsTotal - fWoodSlots, Math.max(0, Math.floor(fCfg.coalFuel || 0))) : 0;
    const opCount = j.smelter || 0;
    const opFuelSave = Math.max(0.75, 1 - Math.min(0.15, opCount * 0.015));
    const cokeFuelSave = state.techs.coke_smelting ? 0.85 : 1.0;
    const furnaceFuelCoalNeed = fCoalSlots * 0.35 * opFuelSave * cokeFuelSave;

    const coalAvailForBoilers = (pwrCfg.coalPriority === 'furnace')
      ? Math.max(0, availCoalBeforeConsumers - furnaceFuelCoalNeed)
      : availCoalBeforeConsumers;

    // 核心守恒断言：每激活 1 台锅炉必须 100% 有真实煤炭覆盖（0.65 煤/s）
    const maxAffordableBoilers = Math.floor((coalAvailForBoilers + 1e-9) / coalPerBoiler);
    const activeBoilers = Math.min(requestedBoilers, maxAffordableBoilers);
    const boilerMW = activeBoilers * 6;
    const boilerCoalUse = activeBoilers * coalPerBoiler;

    const wonderMW = (state.wonders.iron || 0) >= 3 ? 3 : 0;
    const powerProd = Math.round((millMW + boilerMW + wonderMW) * 10) / 10;

    // 按玩家自定义优先级 priorityOrder 逐一配电
    const priorityOrder = Array.isArray(pwrCfg.priorityOrder) && pwrCfg.priorityOrder.length === 4
      ? pwrCfg.priorityOrder
      : ['mines', 'academy', 'craft', 'cement'];
    const pwrActive = { mines: false, cement: false, craft: false, academy: false };
    const pwrBrownout = { mines: false, cement: false, craft: false, academy: false };
    let powerUsed = 0;

    if (state.techs.mechanical_power) {
      for (const modId of priorityOrder) {
        if (!DATA.POWER_MODULE_BY_ID[modId]) continue;
        if (!pwrCfg.modules || !pwrCfg.modules[modId]) continue;
        const need = getPowerModuleMW(state, modId);
        if (powerUsed + need <= powerProd + 1e-6) {
          powerUsed += need;
          pwrActive[modId] = true;
        } else {
          pwrBrownout[modId] = true;
        }
      }
    }
    const doctrinePowerScale = hasDoctrine(state, 'heavy_machinery') ? 1.10 : 1.0;

    // 现在计算含电网增幅后的真实煤炭产出
    let coalGross = coalBaseNoPower;
    if (pwrActive.mines && coalGross > 0) {
      coalGross *= (1 + 0.18 * doctrinePowerScale);
    }
    if (coalGross > 0) pushBd('coal', profile.isAquatic ? '硫碳采掘' : '煤炭采掘', coalGross);
    if (boilerCoalUse > 0) pushBd('coal', profile.isAquatic ? '超压涡轮耗碳' : '蒸汽锅炉燃煤', -boilerCoalUse);

    // 5. 严守恒双轴鼓风高炉（P0-3 彻底根治：先算燃料实供点燃槽，再严格裁剪铁矿增幅与炼钢！）
    const availWoodForFurnace = Math.max(0, lumberGross + (state.res.lumber || 0) / dt);
    const availCoalAfterBoilers = Math.max(0, coalGross - boilerCoalUse + (state.res.coal || 0) / dt);

    let furnaceWoodUse = 0;
    let furnaceCoalFuelUse = 0;
    let furnaceCoalSteelUse = 0;
    let furnaceOreUse = 0;
    let furnaceSteelProd = 0;
    let litWoodSlots = 0;
    let litCoalSlots = 0;
    let litIronBoostSlots = 0;
    let activeSteelSlots = 0;
    let furnaceThrottle = 1.0;

    if (furnaceSlotsTotal > 0) {
      const needWood = fWoodSlots * 2.8 * opFuelSave;
      const woodFactor = needWood > 0 ? Math.min(1, availWoodForFurnace / needWood) : 1;
      litWoodSlots = fWoodSlots * woodFactor;
      furnaceWoodUse = needWood * woodFactor;

      const needCoalFuel = furnaceFuelCoalNeed;
      const coalFactor = needCoalFuel > 0 ? Math.min(1, availCoalAfterBoilers / needCoalFuel) : 1;
      litCoalSlots = fCoalSlots * coalFactor;
      furnaceCoalFuelUse = needCoalFuel * coalFactor;

      const totalReqFuelSlots = fWoodSlots + fCoalSlots;
      const litTotalSlots = litWoodSlots + litCoalSlots;
      furnaceThrottle = totalReqFuelSlots > 0 ? (litTotalSlots / totalReqFuelSlots) : 0;

      // 产出轴严格受限于实际点燃的燃料槽数 litTotalSlots！
      const reqIronBoost = Math.min(furnaceSlotsTotal, Math.max(0, Math.floor(fCfg.ironBoost || 0)));
      const reqSteelMode = state.techs.steel_carburizing
        ? Math.min(furnaceSlotsTotal - reqIronBoost, Math.max(0, Math.floor(fCfg.steelMode || 0)))
        : 0;

      litIronBoostSlots = Math.min(reqIronBoost, litTotalSlots);
      const coalHeatRatio = litTotalSlots > 0 ? (litCoalSlots / litTotalSlots) : 0;

      // 计算金属矿（铜 / 锡 / 铁）—— 铁矿增幅严格使用 litIronBoostSlots（0 燃料 => 0% 增幅！）
      var furnaceBoostMult = 1 + litIronBoostSlots * 0.10 * (1 + coalHeatRatio * 0.12);
      var steelCapSlots = Math.min(reqSteelMode, Math.max(0, litTotalSlots - litIronBoostSlots));
      var coalHeatRatioSaved = coalHeatRatio;
    } else {
      var furnaceBoostMult = 1.0;
      var steelCapSlots = 0;
      var coalHeatRatioSaved = 0;
    }

    // 金属矿产出
    const mineSt = DATA.getBuildingTier('metal_mine', state.techs).tier.stats;
    const smSt = DATA.getBuildingTier('smelter', state.techs).tier.stats;
    let oreMult = mods.oreMult * (1 + (b.metal_mine || 0) * mineSt.minerBonus);
    if (state.techs.meteoric_iron_study) oreMult *= 1.06;
    if (state.techs.high_heat_trial) oreMult *= 1.12;
    if (hasDoctrine(state, 'artisan_craft')) oreMult *= 1.10;
    if (hasDoctrine(state, 'frontier_hegemony')) oreMult *= 1.10;
    if (pwrActive.mines) oreMult *= (1 + 0.18 * doctrinePowerScale);

    const copperExtra = 1 + (b.smelter || 0) * (smSt.copperBonus || 0) + (state.techs.alloy_ratio_trials ? 0.10 : 0);
    let copperGross = 0;
    if (isBaseResUnlocked(state, 'copper')) {
      copperGross = ((j.miner || 0) * 0.95 * workerEff + (b.metal_mine || 0) * mineSt.passiveCopper) * oreMult * copperExtra * globalFinal * hungerMult;
      pushBd('copper', '铜矿采掘', copperGross);
    }
    let tinGross = 0;
    if (isBaseResUnlocked(state, 'tin')) {
      tinGross = ((j.miner || 0) * 0.70 * workerEff + (b.metal_mine || 0) * mineSt.passiveTin) * oreMult * globalFinal * hungerMult;
      pushBd('tin', '锡矿采掘', tinGross);
    }
    let ironOreGross = 0;
    if (isBaseResUnlocked(state, 'iron_ore')) {
      const ironDoc = hasDoctrine(state, 'heavy_machinery') ? 1.10 : 1.0;
      ironOreGross = ((j.miner || 0) * 1.15 * workerEff + (b.metal_mine || 0) * mineSt.passiveIron) * oreMult * ironDoc * furnaceBoostMult * globalFinal * hungerMult;
      pushBd('iron_ore', litIronBoostSlots > 0 ? `深井铁矿(高炉+${Math.round((furnaceBoostMult - 1) * 100)}%)` : '深井铁矿', ironOreGross);
    }

    // 高炉炼钢阶段（严格检查可用铁矿 + 剩余还原煤）
    if (steelCapSlots > 0 && state.techs.steel_carburizing) {
      const needOre = steelCapSlots * 2.0;
      const needRedCoal = steelCapSlots * 0.35;
      const availOre = Math.max(0, ironOreGross + (state.res.iron_ore || 0) / dt);
      const availRedCoal = Math.max(0, availCoalAfterBoilers - furnaceCoalFuelUse);
      const matFactor = Math.min(
        1,
        needOre > 0 ? availOre / needOre : 1,
        needRedCoal > 0 ? availRedCoal / needRedCoal : 1
      );
      activeSteelSlots = steelCapSlots * matFactor;
      furnaceOreUse = activeSteelSlots * 2.0;
      furnaceCoalSteelUse = activeSteelSlots * 0.35;

      let perSlot = 0.92 * (1 + coalHeatRatioSaved * 0.12);
      perSlot *= (1 + Math.min(0.15, opCount * 0.03));
      if (state.techs.coke_smelting) perSlot *= 1.18;
      if (state.techs.high_pressure_vessel) perSlot *= 1.08;
      if ((state.wonders.iron || 0) >= 3) perSlot *= 1.10;
      if ((state.buffs.furnace || 0) > 0) perSlot *= 1.15;
      perSlot = Math.min(1.42, perSlot); // 严格守恒红线：0.92–1.42 精钢/炉/s
      furnaceSteelProd = activeSteelSlots * perSlot * hungerMult;
      furnaceThrottle = Math.min(furnaceThrottle, matFactor);
    }

    if (furnaceWoodUse > 0) pushBd('lumber', '高炉木炭燃料', -furnaceWoodUse);
    if (furnaceCoalFuelUse + furnaceCoalSteelUse > 0) pushBd('coal', '高炉燃煤与还原', -(furnaceCoalFuelUse + furnaceCoalSteelUse));
    if (furnaceOreUse > 0) pushBd('iron_ore', '高炉炼钢耗矿', -furnaceOreUse);

    // 6. 粮食产耗 + 4A 生态类群机制 + Era 1 玩具 1A「鲜食/备冬或菌床堆肥」（严格守恒）
    const farmSt = DATA.getBuildingTier('farm', state.techs).tier.stats;
    const irrSt = DATA.getBuildingTier('irrigation', state.techs).tier.stats;
    let seasonFood = season.foodMult;
    if (season.winterCold) {
      let winterDrop = 1 - seasonFood;
      if (mods.winterImmune) winterDrop = 0;
      else {
        winterDrop *= mods.winterPenaltyMult * harshMult;
        if (state.techs.codified_calendar) winterDrop *= 0.80;
        if (mods.winterExtraCold) winterDrop *= 1.15;
      }
      seasonFood = Math.max(0.45, 1 - winterDrop);
    }
    if (weather.isDrought && !mods.droughtImmune) {
      const irrSave = Math.min(0.75, (b.irrigation || 0) * 0.22);
      seasonFood *= (1 - 0.20 * (1 - irrSave));
    }

    const effectiveFarmMult = state.techs.farming ? mods.farmMult : Math.max(1.0, mods.farmMult);
    let farmMult = effectiveFarmMult * (1 + (b.farm || 0) * farmSt.farmBonus + (b.irrigation || 0) * irrSt.foodBonus);
    if (hasDoctrine(state, 'agrarian_settle')) farmMult *= 1.18;
    if (hasDoctrine(state, 'nomad_hunt')) farmMult *= 0.94;
    if (millFoodSlots > 0) farmMult *= (1 + millFoodSlots * 0.16);
    if ((state.buffs.harvest || 0) > 0) farmMult *= 1.15;

    const farmerBase = state.techs.farming ? 1.75 : 1.25;
    let foodFromFarmers = (j.farmer || 0) * farmerBase * workerEff * farmMult * mods.foodMult * seasonFood * globalFinal;
    const hb = mods.huntBuildingMult || 1.0;
    let foodFromBuildings = ((b.farm || 0) * farmSt.passiveFood + (b.hunting_camp || 0) * 0.48 * mods.huntMult * hb + (b.pasture || 0) * 0.72 * hb) * mods.foodMult * globalFinal;

    // 4A 真菌腐殖闭环（林木工/石工自动产腐殖养分）
    let foodFromFungi = 0;
    if (mods.compostMode) {
      foodFromFungi = ((j.lumberjack || 0) * mods.lumberFoodPerWorker + (j.quarry || 0) * mods.quarryFoodPerWorker) * mods.foodMult * globalFinal;
    }
    // 4A 肉食卫兵巡猎供粮
    let foodFromGuards = 0;
    const freeSoldiers = Math.max(0, (j.soldier || 0) - getTotalLockedSoldiers(state));
    if (mods.guardFoodPerFreeSoldier > 0 && freeSoldiers > 0) {
      foodFromGuards = freeSoldiers * mods.guardFoodPerFreeSoldier * mods.foodMult * globalFinal;
    }

    const foodGross = foodFromFarmers + foodFromBuildings + foodFromFungi + foodFromGuards;
    if (foodFromFarmers > 0) pushBd('food', profile.isAquatic ? '藻农耕作' : (mods.compostMode ? '菌床培员' : '农夫耕作'), foodFromFarmers);
    if (foodFromBuildings > 0) pushBd('food', '农牧与捕捞设施', foodFromBuildings);
    if (foodFromFungi > 0) pushBd('food', '菌床腐殖闭环', foodFromFungi);
    if (foodFromGuards > 0) pushBd('food', '卫兵巡猎供肉', foodFromGuards);

    let consumePerPop = (eraMeta.foodPerPop || 0.85) * mods.foodConsumeMult;
    if (state.techs.fire) consumePerPop *= 0.90;
    if (weather.isSunny) consumePerPop *= mods.sunnyFoodConsumeMult;
    if (weather.isDrought) consumePerPop *= mods.droughtFoodConsumeMult;
    const totalFoodConsume = state.pop * consumePerPop;

    // 季节温度驱动鲜粮腐败（干粮/菌丝养分 0% 腐败！）
    const granTier = DATA.getBuildingTier('granary', state.techs).tierIndex;
    let spoilRate = 0.0022 * (season.spoilMult || 1.0) * mods.spoilageMult;
    if ((b.granary || 0) >= 1) spoilRate *= (granTier >= 2 ? 0.25 : (granTier >= 1 ? 0.35 : 0.50));
    const foodSpoil = Math.max(0, (state.res.food || 0) - 80) * spoilRate;
    if (foodSpoil > 0) pushBd('food', '季节自然腐败', -foodSpoil);

    // 鲜粮 vs 耐储干粮口粮分担（缺鲜粮时自动由干粮 1:1 顶替防饥荒！）
    const preRationFoodNet = foodGross - totalFoodConsume - foodSpoil;
    let foodConsumedFromFresh = totalFoodConsume;
    let rationsConsumed = 0;
    if (preRationFoodNet < 0 && (state.res.food || 0) <= 1.0 && (state.res.rations || 0) > 0) {
      const deficit = -preRationFoodNet;
      const availRationRate = (state.res.rations || 0) / dt;
      rationsConsumed = Math.min(deficit, availRationRate);
      foodConsumedFromFresh = Math.max(0, totalFoodConsume - rationsConsumed);
    }
    if (foodConsumedFromFresh > 0) pushBd('food', '人口口粮消耗', -foodConsumedFromFresh);
    if (rationsConsumed > 0) pushBd('rations', '应急顶替口粮', -rationsConsumed);

    // Era 1 玩具 1A：鲜食熏干备冬 / 真菌菌床堆肥（严格质量与燃料守恒！）
    let preserveFoodUse = 0;
    let preserveLumberUse = 0;
    let rationsProd = 0;
    let preserveThrottle = 1.0;
    const preserveRatio = Math.max(0, Math.min(0.60, Number(state.preserveRatio) || 0));
    const rationsCap = getResourceCap(state, profile, 'rations', pwrActive.academy);
    const rationsHasRoom = (state.res.rations || 0) < rationsCap - 0.1;

    if (state.techs.drying_smoke && preserveRatio > 0 && rationsHasRoom) {
      const availLumberNow = Math.max(0, lumberGross - furnaceWoodUse + (state.res.lumber || 0) / dt);
      if (mods.compostMode) {
        // 真菌专属「菌床堆肥」：将富余木材按严格守恒转化为零腐败菌丝养分（1 木材 → 0.85 菌丝养分）
        const targetWood = Math.max(0, (lumberGross - furnaceWoodUse) * preserveRatio);
        const effWood = Math.min(targetWood, availLumberNow);
        preserveThrottle = targetWood > 0 ? (effWood / targetWood) : 0;
        preserveLumberUse = effWood;
        rationsProd = effWood * 0.85;
        if (preserveLumberUse > 0) pushBd('lumber', '菌床堆肥转化', -preserveLumberUse);
        if (rationsProd > 0) pushBd('rations', '菌床腐殖堆肥', rationsProd);
      } else {
        // 标准/肉食/植物/飞行「鲜食熏干 / 冷流盐封」：消耗净盈余鲜粮 + 辅料木材，按 80%（肉食 92%）质量守恒转化
        const surplusFood = Math.max(0, foodGross - foodConsumedFromFresh - foodSpoil);
        const targetRawFood = surplusFood * preserveRatio;
        if (targetRawFood > 1e-4) {
          const fuelPerFood = profile.isAquatic ? 0.12 : 0.15;
          const needFuel = targetRawFood * fuelPerFood;
          preserveThrottle = needFuel > 0 ? Math.min(1, availLumberNow / needFuel) : 1;
          preserveFoodUse = targetRawFood * preserveThrottle;
          preserveLumberUse = needFuel * preserveThrottle;
          rationsProd = preserveFoodUse * (mods.preserveEfficiency || 0.80);
          if (preserveFoodUse > 0) pushBd('food', profile.isAquatic ? '盐封备荒分流' : '熏干备冬分流', -preserveFoodUse);
          if (preserveLumberUse > 0) pushBd('lumber', profile.isAquatic ? '盐封配材' : '熏干耗柴', -preserveLumberUse);
          if (rationsProd > 0) pushBd('rations', profile.isAquatic ? '冷流盐封产出' : '熏干耐储产出', rationsProd);
        }
      }
    }

    // 7. 金币税收（饥荒时司库税收加成失效！）与并购维护
    let taxIncome = 0;
    let goldBaseProd = 0;
    if (isBaseResUnlocked(state, 'gold')) {
      const bnkSt = DATA.getBuildingTier('treasury_bank', state.techs).tier.stats;
      const taxFactor = (state.taxRate || 0) / 100;
      const bankerMult = isStarving ? 1.0 : (1 + (j.banker || 0) * 0.08);
      let taxMult = mods.goldMult * (1 + (b.treasury_bank || 0) * (bnkSt.taxBonus || 0.06));
      if ((state.wonders.bronze || 0) >= 2) taxMult *= 1.10;
      if (hasDoctrine(state, 'maritime_commerce')) taxMult *= 1.08;
      if (hasDoctrine(state, 'centralized_highways')) taxMult *= 1.12;
      if (state.gov === 'federation') taxMult *= 0.92;

      const taxPerPop = state.era >= 3 ? 0.18 : 0.25;
      taxIncome = state.pop * taxPerPop * taxFactor * bankerMult * taxMult * globalFinal * hungerMult;
      goldBaseProd = (j.banker || 0) * (state.era >= 3 ? 0.45 : 0.58) * workerEff * mods.goldMult * globalFinal * hungerMult;
      if (taxIncome > 0) pushBd('gold', `税收(${state.taxRate}%)`, taxIncome);
      if (goldBaseProd > 0) pushBd('gold', '财官铸币', goldBaseProd);
    }
    const purchaseUpkeep = getPurchasedUpkeepCount(state) * 0.95;
    if (purchaseUpkeep > 0) pushBd('gold', '并购行省维护', -purchaseUpkeep);

    // 8. 邻邦/行省产出
    const territoryYield = { food: 0, lumber: 0, stone: 0, copper: 0, tin: 0, iron_ore: 0, coal: 0, gold: 0 };
    const tribBonus = state.techs.diplomatic_envoys ? 1.15 : 1.0;
    for (const nb of DATA.NEIGHBORS) {
      const st = state.neighbors && state.neighbors[nb.id];
      if (!st) continue;
      if (st.status === 'tributary') {
        for (const [k, v] of Object.entries(nb.tributeBronze)) {
          const amt = v * tribBonus;
          territoryYield[k] = (territoryYield[k] || 0) + amt;
          pushBd(k, '邻邦纳贡', amt);
        }
      } else if (st.status === 'occupied' || st.status === 'annexed' || st.status === 'purchased') {
        for (const [k, v] of Object.entries(nb.yieldIron)) {
          territoryYield[k] = (territoryYield[k] || 0) + v;
          pushBd(k, '行省上缴', v);
        }
      }
    }

    // 9. 严守恒被动商路（P0-1 彻底根治：先按实有库存+净产算出口，再按实有金币算进口！）
    const preTradeNet = {
      food: foodGross - foodConsumedFromFresh - foodSpoil - preserveFoodUse + territoryYield.food,
      rations: rationsProd - rationsConsumed,
      lumber: lumberGross - furnaceWoodUse - preserveLumberUse + territoryYield.lumber,
      stone: stoneGross + territoryYield.stone,
      furs: fursGross,
      copper: copperGross + territoryYield.copper,
      tin: tinGross + territoryYield.tin,
      gold: taxIncome + goldBaseProd - purchaseUpkeep + territoryYield.gold,
      iron_ore: ironOreGross - furnaceOreUse + territoryYield.iron_ore,
      coal: coalGross - furnaceCoalFuelUse - furnaceCoalSteelUse - boilerCoalUse + territoryYield.coal
    };

    const routeDelta = { food: 0, lumber: 0, stone: 0, furs: 0, copper: 0, tin: 0, iron_ore: 0, coal: 0, gold: 0 };
    const routeStatus = {};
    let importThrottle = 1.0;

    if (state.techs.river_wharf) {
      const wharfSt = DATA.getBuildingTier('harbor_wharf', state.techs).tier.stats;
      let volMult = mods.tradeVolumeMult * (1 + (b.harbor_wharf || 0) * (wharfSt.tradeVol || 0.04));
      if (state.techs.merchant_fleet) volMult *= 1.20;

      // 阶段 A：出口商路严格受实际可出口供流约束（库存/dt + 贸易前净流入）
      let exportGoldEarned = 0;
      const pendingImports = [];
      for (const r of DATA.BASE_RESOURCES) {
        if (!r.tradeable) continue;
        const cnt = state.tradeRoutes[r.id] || 0;
        if (!cnt) continue;
        const reqVol = r.routeVol * volMult * Math.abs(cnt);
        if (cnt < 0) {
          const availExport = Math.max(0, (state.res[r.id] || 0) / dt + (preTradeNet[r.id] || 0));
          const th = reqVol > 0 ? Math.min(1, availExport / reqVol) : 0;
          const actVol = reqVol * th;
          const goldGain = actVol * getMarketUnitPrice(state, profile, r.id, 'sell');
          routeDelta[r.id] -= actVol;
          exportGoldEarned += goldGain;
          routeStatus[r.id] = { side: 'export', count: -cnt, throttle: th, vol: actVol, goldRate: goldGain };
          if (actVol > 0) pushBd(r.id, '商路出口', -actVol);
        } else {
          const buyUnit = getMarketUnitPrice(state, profile, r.id, 'buy');
          pendingImports.push({ id: r.id, count: cnt, reqVol, reqGold: reqVol * buyUnit });
        }
      }
      routeDelta.gold += exportGoldEarned;
      if (exportGoldEarned > 0) pushBd('gold', '商路出口入账', exportGoldEarned);

      // 阶段 B：进口商路严格受实际可支付金币约束（国库余额/dt + 贸易前净金流 + 出口入账）
      const totalReqGold = pendingImports.reduce((s, it) => s + it.reqGold, 0);
      if (totalReqGold > 0) {
        const availGold = Math.max(0, (state.res.gold || 0) / dt + (preTradeNet.gold || 0) + exportGoldEarned);
        importThrottle = Math.min(1, availGold / totalReqGold);
        let totalGoldSpent = 0;
        for (const it of pendingImports) {
          const actVol = it.reqVol * importThrottle;
          const actGold = it.reqGold * importThrottle;
          routeDelta[it.id] += actVol;
          totalGoldSpent += actGold;
          routeStatus[it.id] = { side: 'import', count: it.count, throttle: importThrottle, vol: actVol, goldRate: -actGold };
          if (actVol > 0) pushBd(it.id, '商路进口', actVol);
        }
        routeDelta.gold -= totalGoldSpent;
        if (totalGoldSpent > 0) pushBd('gold', '商路进口支出', -totalGoldSpent);
      }
    }

    // 10. 知识 / 科学（严守 Evolve 分区加法池，根除 10 项连乘导致 620+/s 爆炸！）
    let knowProd = 0;
    if (isBaseResUnlocked(state, 'knowledge')) {
      const libSt = DATA.getBuildingTier('library', state.techs).tier.stats;
      const baseSundial = state.techs.sundial ? 0.52 : 0;
      const perScholar = state.era >= 3 ? 0.36 : (state.era >= 2 ? 1.00 : 1.15);

      let kAdd = (b.library || 0) * libSt.knowBonus;
      if (pwrActive.academy) {
        kAdd += (0.15 + (b.observatory || 0) * 0.10) * doctrinePowerScale;
      }
      if ((b.printing_hall || 0) > 0) {
        const synScale = state.techs.scientific_method ? 1.20 : 1.0;
        kAdd += Math.min(0.65, (b.printing_hall || 0) * Math.max(1, b.library || 0) * 0.035 * synScale);
      }
      if (state.techs.codified_calendar) kAdd += 0.12;
      if (state.techs.scientific_method) kAdd += 0.14;
      if ((state.wonders.stone || 0) >= 2) kAdd += 0.12;
      if ((state.wonders.bronze || 0) >= 3) kAdd += 0.10;
      if ((state.wonders.iron || 0) >= 2) kAdd += 0.12;
      if (morale.lowTaxGolden) kAdd += 0.08;

      if (state.gov === 'democracy') kAdd += 0.10;
      else if (state.gov === 'republic') kAdd += 0.15;
      else if (state.gov === 'oligarchy') kAdd -= 0.08;
      else if (state.gov === 'theocracy') kAdd -= 0.12;
      else if (state.gov === 'empire_monarchy' || state.gov === 'guild_commonwealth') kAdd -= 0.05;

      if (hasDoctrine(state, 'megalith_ritual')) kAdd += 0.12;
      if (hasDoctrine(state, 'codified_law')) kAdd += 0.10;
      if (hasDoctrine(state, 'natural_optics')) kAdd += 0.12;
      if ((state.buffs.research || 0) > 0) kAdd += 0.20;

      const kMult = mods.knowledgeMult * Math.max(0.5, 1 + kAdd);
      knowProd = (baseSundial + (j.scholar || 0) * perScholar * workerEff) * kMult * globalFinal * hungerMult;
      pushBd('knowledge', '观星与学者研习', knowProd);
    }

    // 合并自动工坊前的基础净速率
    const base = {
      food: preTradeNet.food + routeDelta.food,
      rations: preTradeNet.rations,
      lumber: preTradeNet.lumber + routeDelta.lumber,
      stone: preTradeNet.stone + routeDelta.stone,
      furs: preTradeNet.furs + routeDelta.furs,
      knowledge: knowProd,
      copper: preTradeNet.copper + routeDelta.copper,
      tin: preTradeNet.tin + routeDelta.tin,
      gold: preTradeNet.gold + routeDelta.gold,
      iron_ore: preTradeNet.iron_ore + routeDelta.iron_ore,
      coal: preTradeNet.coal + routeDelta.coal
    };

    // 11. 并联按权重分配池自动工坊（P0-4 彻底根治：绝不因顺序饿死后排水泥/玻璃！）
    const wSt = DATA.getBuildingTier('workshop', state.techs).tier.stats;
    let artSpeed = (j.artisan || 0) * workerEff * (1 + (b.workshop || 0) * (wSt.craftSpeed || 0.10)) * mods.craftSpeedMult * globalFinal * hungerMult * PRESTIGE.getCraftSpeedMult(state.prestige);
    if (hasDoctrine(state, 'artisan_craft')) artSpeed *= 1.18;
    if (hasDoctrine(state, 'megalith_ritual')) artSpeed *= 0.94;
    if (pwrActive.craft) artSpeed *= (1 + 0.18 * doctrinePowerScale);
    if ((state.buffs.craft || 0) > 0) artSpeed *= 1.25;

    let smSpeed = (j.smelter || 0) * workerEff * (1 + (b.smelter || 0) * (smSt.smeltSpeed || 0.10)) * globalFinal * hungerMult * PRESTIGE.getCraftSpeedMult(state.prestige);
    if (state.techs.double_bellows) smSpeed *= 1.16;
    if (state.techs.high_heat_trial) smSpeed *= 1.08;
    if (state.techs.bloomery_sponge_iron) smSpeed *= 1.10;
    if (pwrActive.craft) smSpeed *= (1 + 0.18 * doctrinePowerScale);
    if ((state.buffs.furnace || 0) > 0) smSpeed *= 1.20;

    // 1B Evolve 递增节奏周期：Era 1 轻快 15s / Era 2 稳健 44s / Era 3 厚重 108s
    const artCycleSec = state.era >= 3 ? 108 : (state.era >= 2 ? 44 : 15);
    const smCycleSec = state.era >= 3 ? 96 : 42;

    const crafts = { tools: 0, fabric: 0, masonry: 0, bronze: 0, iron: 0, steel: furnaceSteelProd, glass: 0 };
    const craftThrottles = {};

    // 收集全部待并发执行的自动加工需求（工匠组 + 炉工组联合进入共享原材按比例分配池！）
    const craftJobs = [];
    const artUnlocked = ['tools', 'fabric', 'masonry', 'glass'].filter(id => isCraftUnlocked(state, id));
    if (artSpeed > 0 && artUnlocked.length > 0 && !isStarving) {
      const weights = state.artisanWeights || {};
      let wSum = 0;
      for (const cid of artUnlocked) {
        const w = (state.artisanFocus && state.artisanFocus !== 'auto' && artUnlocked.includes(state.artisanFocus))
          ? (cid === state.artisanFocus ? 1 : 0)
          : Math.max(0, weights[cid] !== undefined ? Number(weights[cid]) : 1);
        wSum += w;
      }
      if (wSum > 0) {
        for (const cid of artUnlocked) {
          const w = (state.artisanFocus && state.artisanFocus !== 'auto' && artUnlocked.includes(state.artisanFocus))
            ? (cid === state.artisanFocus ? 1 : 0)
            : Math.max(0, weights[cid] !== undefined ? Number(weights[cid]) : 1);
          if (w <= 0) continue;
          let bonus = 1.0;
          if (cid === 'masonry' && pwrActive.cement) bonus *= (1 + 0.22 * doctrinePowerScale);
          if (cid === 'glass' && (b.glass_foundry || 0) > 0) bonus *= (1 + (b.glass_foundry || 0) * 0.18);
          craftJobs.push({ cid, reqRate: (artSpeed * (w / wSum) / artCycleSec) * bonus });
        }
      }
    }

    const smUnlocked = ['bronze', 'iron'].filter(id => isCraftUnlocked(state, id));
    if (smSpeed > 0 && smUnlocked.length > 0 && !isStarving) {
      for (const cid of smUnlocked) {
        craftJobs.push({ cid, reqRate: smSpeed / (smCycleSec * smUnlocked.length) });
      }
    }

    if (craftJobs.length > 0) {
      // 第一遍：汇总每种共享原料的总需求，计算每种原料的公平共享缩放因子 resShareFactor[rk] ∈ [0, 1]
      const totalNeedByRes = {};
      for (const job of craftJobs) {
        const def = DATA.CRAFT_RES_BY_ID[job.cid];
        for (const [rk, rv] of Object.entries(def.recipe)) {
          totalNeedByRes[rk] = (totalNeedByRes[rk] || 0) + rv * job.reqRate;
        }
      }
      const resShareFactor = {};
      for (const [rk, totalNeed] of Object.entries(totalNeedByRes)) {
        if (totalNeed <= 0) { resShareFactor[rk] = 1; continue; }
        const cap = getResourceCap(state, profile, rk, pwrActive.academy);
        const stock = state.res[rk] || 0;
        const softReserve = Math.max(35, cap * 0.25);
        // 库存高于 25% 软保底线时可动用 (stock - softReserve)/dt + 正向流入；低于时仅取正向流入的 60% 礼让建房/科研
        let availForCraft = 0;
        if (stock > softReserve) {
          availForCraft = Math.max(0, (stock - softReserve) / dt + Math.max(0, base[rk] || 0));
        } else {
          availForCraft = Math.max(0, (base[rk] || 0) * 0.60);
        }
        resShareFactor[rk] = Math.min(1, availForCraft / totalNeed);
      }

      // 第二遍：每个成品受自身最紧缺原料的公平配额约束，所有成品平等分享共享原料！
      for (const job of craftJobs) {
        const def = DATA.CRAFT_RES_BY_ID[job.cid];
        let th = 1.0;
        for (const rk of Object.keys(def.recipe)) {
          th = Math.min(th, resShareFactor[rk] !== undefined ? resShareFactor[rk] : 1);
        }
        craftThrottles[job.cid] = th;
        const effRate = job.reqRate * th;
        if (effRate > 1e-6) {
          for (const [rk, rv] of Object.entries(def.recipe)) {
            const use = rv * effRate;
            base[rk] = (base[rk] || 0) - use;
            pushBd(rk, `自动制造${DATA.getCraftName(job.cid, state.techs, profile)}`, -use);
          }
          crafts[job.cid] += effRate * computeCraftYieldMult(state, profile, job.cid);
        }
      }
    }

    // 12. 汇总最终资源上限表
    const caps = {};
    for (const r of DATA.BASE_RESOURCES) {
      caps[r.id] = getResourceCap(state, profile, r.id, pwrActive.academy);
    }

    return {
      base,
      crafts,
      caps,
      breakdowns,
      morale,
      isStarving,
      globalBase,
      globalFinal,
      taxIncome,
      routeGold: routeDelta.gold,
      routeStatus,
      importThrottle,
      craftThrottles,
      preserve: {
        active: !!(state.techs.drying_smoke && preserveRatio > 0),
        mode: mods.compostMode ? 'compost' : 'drying',
        ratio: preserveRatio,
        foodUse: preserveFoodUse,
        lumberUse: preserveLumberUse,
        rationsProd,
        rationsConsumed,
        throttle: preserveThrottle,
        efficiency: mods.compostMode ? 0.85 : (mods.preserveEfficiency || 0.80)
      },
      power: {
        mills,
        millPowerSlots,
        millFoodSlots,
        baseMwPerMill,
        hydroMult,
        millMW,
        totalBoilers,
        requestedBoilers,
        activeBoilers,
        boilerMW,
        boilerCoalUse,
        wonderMW,
        powerProd,
        powerUsed,
        powerFree: Math.max(0, Math.round((powerProd - powerUsed) * 10) / 10),
        active: pwrActive,
        brownout: pwrBrownout,
        priorityOrder: priorityOrder.slice(),
        coalPriority: pwrCfg.coalPriority || 'power',
        doctrinePowerScale
      },
      furnace: {
        active: furnaceActive,
        slots: furnaceSlotsTotal,
        litWoodSlots,
        litCoalSlots,
        litIronBoostSlots,
        activeSteelSlots,
        woodUse: furnaceWoodUse,
        coalUse: furnaceCoalFuelUse + furnaceCoalSteelUse,
        oreUse: furnaceOreUse,
        steelProd: furnaceSteelProd,
        throttle: furnaceThrottle,
        ironBoostPct: Math.round((furnaceBoostMult - 1) * 100)
      }
    };
  }

  return {
    hasDoctrine,
    isBaseResUnlocked,
    isCraftUnlocked,
    getSeasonProgress,
    getSeason,
    getDayInSeason,
    getWeather,
    getIntegratedProvinceCount,
    getProvinceGarrisonReq,
    getTotalLockedSoldiers,
    getPurchasedUpkeepCount,
    getAnnexStressCount,
    getMaxTaxRate,
    getTradeRouteCap,
    getUsedTradeRoutes,
    getTradeDiscountMult,
    getTradeSellBonusMult,
    getMarketUnitPrice,
    getPopCap,
    getJobCap,
    getMaxQueue,
    computeGovDriftPenalty,
    computeMorale,
    computeArmyPower,
    getNeighborEffectiveMil,
    getProvincePurchaseGold,
    getProvinceAnnexReq,
    getPowerModuleMW,
    getBuildingCost,
    getTechCost,
    getWonderStageCost,
    getResourceCap,
    computeCraftYieldMult,
    computeRates
  };
});
