// 星火 Sim Core V2 · 2A 严格零剧透状态机 + 权威 computeVisualSnapshot (zoneStages 0/1/2) + 四轨只读快照生成器
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(require('../data/index'), require('./formulas'), require('./prestige'));
  } else {
    root.STARFIRE_V2 = root.STARFIRE_V2 || {};
    const v2 = root.STARFIRE_V2;
    v2.visibility = factory(v2.data, v2.formulas, v2.prestige);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (DATA, F, PRESTIGE) {
  'use strict';

  const SCHEMA_VERSION = '2.0.0';

  function isZoneUnlocked(state, zoneId) {
    const z = DATA.ZONE_BY_ID[zoneId];
    if (!z) return false;
    if (!z.unlockTech) return true;
    // 严格只看 unlockTech，彻底杜绝按 state.era >= 3 偷开 academy 的剧透漏洞！
    return !!state.techs[z.unlockTech];
  }

  function areTechPrereqsMet(state, tech) {
    if (!tech) return false;
    if (!tech.prereqs || tech.prereqs.length === 0) return true;
    for (const pid of tech.prereqs) {
      if (!state.techs[pid]) return false;
    }
    return true;
  }

  function areTechExtraReqsMet(state, tech) {
    if (!tech || !tech.extraReq) return true;
    if (tech.extraReq.buildings) {
      for (const [bid, reqCnt] of Object.entries(tech.extraReq.buildings)) {
        if ((state.buildings[bid] || 0) < reqCnt) return false;
      }
    }
    return true;
  }

  // 2A 严格零剧透科技可见性：仅 done 与「前置全满且属于当前/已达时代」的 available 可见
  function isTechVisible(state, tech) {
    if (!tech) return false;
    if (state.techs[tech.id]) return true;
    if (tech.era > state.era) return false;
    return areTechPrereqsMet(state, tech);
  }

  function isBuildingVisible(state, bld) {
    if (!bld) return false;
    if (!bld.unlockTech) return true;
    return !!state.techs[bld.unlockTech];
  }

  function isJobVisible(state, job) {
    if (!job) return false;
    if (job.id === 'farmer') return state.pop > 0 || !!state.techs.shelter;
    if (!job.unlockTech) return true;
    return !!state.techs[job.unlockTech];
  }

  // =========================================================================
  // 权威函数：computeVisualSnapshot(state, rates, profile)
  // 统一输出 zoneStages (0=荒野 / 1=初建施工 / 2=鼎盛建成)、zoneProgress、zoneEraStyle、buildingTiers
  // 绝对铁律：绝不因 state.era 跃升而白嫖跳级外观，严格依据实际已建数量 + upgradeTech 计算！
  // =========================================================================
  function computeZoneVisuals(state) {
    const b = state.buildings;
    const t = state.techs;
    const w = state.wonders;

    const unlockedZones = DATA.ZONES.filter(z => isZoneUnlocked(state, z.id)).map(z => z.id);
    const zoneStages = {};
    const zoneProgress = {};
    const zoneEraStyle = {};

    // 1. center（中心聚落 / 王庭 / 王都）
    const centerBuilt = (b.housing || 0) + (b.mansion || 0) + (b.library || 0) + (b.market || 0) + (b.culture || 0) + (b.treasury_bank || 0) + (b.sun_temple || 0);
    const centerHomes = (b.housing || 0) + (b.mansion || 0);
    const centerCivic = (b.market || 0) + (b.culture || 0) + (b.treasury_bank || 0) + (b.sun_temple || 0);
    if (centerBuilt === 0) {
      zoneStages.center = 0;
      zoneProgress.center = 0;
    } else if (centerHomes >= 3 && (b.library || 0) >= 1 && centerCivic >= 2 && centerBuilt >= 6) {
      zoneStages.center = 2;
      zoneProgress.center = Math.min(1, 0.70 + (centerBuilt - 6) * 0.03);
    } else {
      zoneStages.center = 1;
      zoneProgress.center = Math.min(0.68, 0.14 + centerBuilt * 0.09);
    }
    zoneEraStyle.center = (centerBuilt > 0 && (t.stone_townhouse_tech || t.mint_reform)) ? 3
      : ((centerBuilt > 0 && (t.brick_housing || t.agora_market)) ? 2 : 1);

    // 2. farm（农田 / 灌溉庄园 / 水车庄园）
    const farmBuilt = (b.farm || 0) + (b.granary || 0) + (b.pasture || 0) + (b.irrigation || 0) + (b.watermill || 0);
    if (!isZoneUnlocked(state, 'farm') || farmBuilt === 0) {
      zoneStages.farm = 0;
      zoneProgress.farm = 0;
    } else if ((b.farm || 0) >= 3 && (b.granary || 0) >= 1 && ((b.irrigation || 0) + (b.pasture || 0) + (b.watermill || 0)) >= 1) {
      zoneStages.farm = 2;
      zoneProgress.farm = Math.min(1, 0.70 + (farmBuilt - 5) * 0.04);
    } else {
      zoneStages.farm = 1;
      zoneProgress.farm = Math.min(0.68, 0.15 + farmBuilt * 0.11);
    }
    zoneEraStyle.farm = (farmBuilt > 0 && (t.iron_plough || t.mechanical_power)) ? 3
      : ((farmBuilt > 0 && (t.bronze_plough || t.stone_aqueduct)) ? 2 : 1);

    // 3. industry（工坊林区 / 青铜铸坊 / 钢铁工区）
    const indBuilt = (b.lumber_camp || 0) + (b.workshop || 0) + (b.weaver || 0) + (b.smelter || 0) + (b.glass_foundry || 0) + (b.steam_boiler || 0);
    if (indBuilt === 0) {
      zoneStages.industry = 0;
      zoneProgress.industry = 0;
    } else if (((b.workshop || 0) >= 1 && (b.smelter || 0) >= 1 && indBuilt >= 5) || indBuilt >= 6) {
      zoneStages.industry = 2;
      zoneProgress.industry = Math.min(1, 0.70 + (indBuilt - 5) * 0.04);
    } else {
      zoneStages.industry = 1;
      zoneProgress.industry = Math.min(0.68, 0.15 + indBuilt * 0.11);
    }
    zoneEraStyle.industry = (indBuilt > 0 && (t.blast_furnace_tech || t.precision_machinery)) ? 3
      : ((indBuilt > 0 && (t.bronze_smelting || t.bronze_sawmill)) ? 2 : 1);

    // 4. quarry（矿崖石场 / 铜锡矿堡 / 深井矿区）
    const qryBuilt = (b.quarry_pit || 0) + (b.metal_mine || 0) + (b.coal_mine || 0);
    if (!isZoneUnlocked(state, 'quarry') || qryBuilt === 0) {
      zoneStages.quarry = 0;
      zoneProgress.quarry = 0;
    } else if (((b.quarry_pit || 0) >= 2 && (b.metal_mine || 0) >= 1) || qryBuilt >= 4) {
      zoneStages.quarry = 2;
      zoneProgress.quarry = Math.min(1, 0.70 + (qryBuilt - 3) * 0.05);
    } else {
      zoneStages.quarry = 1;
      zoneProgress.quarry = Math.min(0.68, 0.20 + qryBuilt * 0.16);
    }
    zoneEraStyle.quarry = (qryBuilt > 0 && (t.deep_iron_mining || t.coal_prospecting)) ? 3
      : ((qryBuilt > 0 && (t.tin_prospecting || t.masonry_engineering)) ? 2 : 1);

    // 5. river（河岸猎场 / 河港商栈 / 铁壁要塞）
    const rivBuilt = (b.hunting_camp || 0) + (b.fortress || 0) + (b.harbor_wharf || 0);
    if (!isZoneUnlocked(state, 'river') || rivBuilt === 0) {
      zoneStages.river = 0;
      zoneProgress.river = 0;
    } else if ((b.fortress || 0) >= 1 && ((b.harbor_wharf || 0) >= 1 || (b.hunting_camp || 0) >= 2) && rivBuilt >= 3) {
      zoneStages.river = 2;
      zoneProgress.river = Math.min(1, 0.72 + (rivBuilt - 3) * 0.05);
    } else {
      zoneStages.river = 1;
      zoneProgress.river = Math.min(0.68, 0.22 + rivBuilt * 0.18);
    }
    zoneEraStyle.river = (rivBuilt > 0 && (t.grand_harbor_tech || t.iron_infantry)) ? 3
      : ((rivBuilt > 0 && (t.river_wharf || t.bronze_levy)) ? 2 : 1);

    // 6. academy（帝国学院 / 深海博物院）
    const acaSpecial = (b.observatory || 0) + (b.printing_hall || 0);
    if (!isZoneUnlocked(state, 'academy')) {
      zoneStages.academy = 0;
      zoneProgress.academy = 0;
      zoneEraStyle.academy = 1;
    } else if ((b.observatory || 0) >= 1 && (b.printing_hall || 0) >= 1) {
      zoneStages.academy = 2;
      zoneProgress.academy = Math.min(1, 0.75 + (acaSpecial - 2) * 0.06);
      zoneEraStyle.academy = 3;
    } else if (acaSpecial >= 1 || (b.library || 0) >= 4) {
      zoneStages.academy = 1;
      zoneProgress.academy = Math.min(0.65, 0.25 + acaSpecial * 0.20);
      zoneEraStyle.academy = 3;
    } else {
      zoneStages.academy = 0;
      zoneProgress.academy = 0.08;
      zoneEraStyle.academy = 3;
    }

    // 7. 三座奇观的三阶段投影（0=未建 / 1=施工 1–3 阶 / 2=4/4 落成）
    for (const wk of ['stone', 'bronze', 'iron']) {
      const stg = w[wk] || 0;
      zoneStages['wonder_' + wk] = stg === 0 ? 0 : (stg >= 4 ? 2 : 1);
    }

    return { unlockedZones, zoneStages, zoneProgress, zoneEraStyle };
  }

  function computeVisualSnapshot(state, rates, profile) {
    const b = state.buildings;
    const t = state.techs;
    const zv = computeZoneVisuals(state);

    // 建筑渲染阶位：未建造返回 0；已建造严格按 upgradeTech 返回 1 | 2 | 3
    const buildingCounts = {};
    const buildingTiers = {};
    for (const def of DATA.BUILDINGS) {
      const cnt = b[def.id] || 0;
      if (cnt > 0) {
        buildingCounts[def.id] = cnt;
        buildingTiers[def.id] = DATA.getBuildingTier(def.id, t).tierNumber;
      } else {
        buildingTiers[def.id] = 0;
      }
    }

    // 解锁层级（零剧透：不提前暴露 planet 与未解锁 continent）
    const unlockedLayers = ['capital', 'district', 'interior'];
    if (t.bronze_levy || t.river_wharf || state.era >= 2) unlockedLayers.unshift('continent');
    if (t.optical_astronomy) unlockedLayers.unshift('planet');

    // 已建室内清单（所见即所建，零锁定占位）
    const unlockedInteriors = ['hall'];
    if ((b.workshop || 0) > 0 || (b.smelter || 0) > 0) unlockedInteriors.push('forge');
    if ((b.market || 0) > 0 || (b.harbor_wharf || 0) > 0) unlockedInteriors.push('harbor');
    if ((b.library || 0) > 0 || (b.observatory || 0) > 0 || (b.printing_hall || 0) > 0) unlockedInteriors.push('academy');

    const season = F.getSeason(state);
    const dayProgress = ((state.totalPlaySec || 0) % DATA.SECONDS_PER_CYCLE_DAY) / DATA.SECONDS_PER_CYCLE_DAY;

    // 周边邻邦仅在外交/兵制解锁后显现（零迷雾剧透）
    const diploUnlocked = !!(t.bronze_levy || t.diplomatic_envoys);
    const neighbors = diploUnlocked
      ? DATA.NEIGHBORS.map(nb => {
          const nst = state.neighbors[nb.id] || { status: 'neutral' };
          return {
            id: nb.id,
            name: state.era >= 3
              ? (profile.isAquatic ? nb.era3OceanName : nb.era3Name)
              : (profile.isAquatic ? nb.era2OceanName : nb.era2Name),
            status: nst.status
          };
        })
      : [];

    return {
      schemaVersion: SCHEMA_VERSION,
      tickSec: Math.round((state.totalPlaySec || 0) * 10) / 10,
      era: state.era,
      habitat: profile.origin.habitat,
      isAquatic: profile.isAquatic,
      speciesId: profile.origin.speciesId,
      cladeRuleId: profile.cladeRuleId,
      planetSeed: profile.origin.planetSeed,
      unlockedLayers,
      unlockedZones: zv.unlockedZones,
      unlockedInteriors,
      zoneStages: zv.zoneStages,
      zoneProgress: zv.zoneProgress,
      zoneEraStyle: zv.zoneEraStyle,
      buildingCounts,
      buildingTiers,
      wonderStages: {
        stone: state.wonders.stone || 0,
        bronze: state.wonders.bronze || 0,
        iron: state.wonders.iron || 0
      },
      pop: state.pop,
      popCap: F.getPopCap(state, profile),
      jobs: Object.assign({}, state.jobs),
      season: season.id,
      seasonProgress: F.getSeasonProgress(state),
      dayProgress: Math.round(dayProgress * 1000) / 1000,
      weather: state.weather,
      furnaceVisual: {
        active: rates.furnace.active,
        litSlots: Math.round((rates.furnace.litWoodSlots + rates.furnace.litCoalSlots) * 100) / 100,
        steelSlots: Math.round(rates.furnace.activeSteelSlots * 100) / 100,
        ironBoostPct: rates.furnace.ironBoostPct
      },
      powerVisual: {
        gridUnlocked: !!t.mechanical_power,
        prodMW: rates.power.powerProd,
        usedMW: rates.power.powerUsed,
        brownoutModules: Object.keys(rates.power.brownout).filter(k => rates.power.brownout[k])
      },
      neighbors,
      unified: !!state.unified,
      activeEvents: {
        raid: state.raid ? { power: state.raid.power, leftSec: Math.ceil(state.raid.left) } : null,
        scout: state.scout ? { missionId: state.scout.missionId, leftSec: Math.ceil(state.scout.left) } : null,
        festival: (state.buffs.festival || 0) > 0,
        starving: rates.isStarving
      }
    };
  }

  // =========================================================================
  // Sim → Audio 契约：环境状态只读快照
  // =========================================================================
  function buildAudioAmbient(state, rates, profile) {
    const season = F.getSeason(state);
    const dayProgress = ((state.totalPlaySec || 0) % DATA.SECONDS_PER_CYCLE_DAY) / DATA.SECONDS_PER_CYCLE_DAY;
    return {
      schemaVersion: SCHEMA_VERSION,
      era: state.era,
      isAquatic: profile.isAquatic,
      weather: state.weather,
      season: season.id,
      dayProgress: Math.round(dayProgress * 1000) / 1000,
      furnaceLitSlots: Math.round((rates.furnace.litWoodSlots + rates.furnace.litCoalSlots) * 10) / 10,
      powerActiveMW: rates.power.powerUsed,
      inCrisis: !!(state.raid || rates.isStarving),
      moraleBand: rates.morale.value >= 110 ? 'high' : (rates.morale.value < 85 ? 'low' : 'normal')
    };
  }

  // =========================================================================
  // Sim → UI 契约：2A 严格零剧透只读快照（附带实时 ETA 与瓶颈原因）
  // =========================================================================
  function computeCostDiagnostics(state, rates, cost) {
    const overCapRes = [];
    const missingRates = [];
    let maxSec = 0;
    let affordable = true;

    for (const [k, v] of Object.entries(cost || {})) {
      const isBase = !!DATA.BASE_RES_BY_ID[k];
      const stock = isBase ? (state.res[k] || 0) : (state.crafts[k] || 0);
      if (stock + 1e-6 >= v) continue;
      affordable = false;
      const cap = isBase ? (rates.caps[k] || 0) : Infinity;
      if (v > cap) {
        overCapRes.push({ id: k, need: v, cap });
        continue;
      }
      const r = isBase ? (rates.base[k] || 0) : (rates.crafts[k] || 0);
      if (r <= 1e-4) {
        missingRates.push(k);
      } else {
        maxSec = Math.max(maxSec, (v - stock) / r);
      }
    }

    return {
      affordable,
      overCapRes,
      missingRates,
      etaSec: (overCapRes.length === 0 && missingRates.length === 0) ? Math.ceil(maxSec) : null
    };
  }

  function buildUISnapshot(state, rates, profile) {
    const t = state.techs;
    const eraMeta = DATA.ERAS[state.era] || DATA.ERAS[1];
    const season = F.getSeason(state);
    const weather = F.getWeather(state);
    const isAq = profile.isAquatic;

    const prestigeUnlocked = !!(t.dawn_of_steam || (state.prestige && state.prestige.resets > 0));

    // 子系统显露开关（严格基于已研究科技，零锁牌剧透）
    const unlockedSystems = {
      preserve: !!t.drying_smoke,
      barter: (state.buildings.market || 0) >= 1 && !(state.challenges && state.challenges.no_manual_trade),
      tax: !!t.coinage,
      marketTrade: !!t.agora_market && !(state.challenges && state.challenges.no_manual_trade),
      government: !!t.city_charter,
      tradeRoutes: !!t.river_wharf,
      diplomacy: !!t.bronze_levy,
      provinces: !!t.provincial_governor,
      blastFurnace: !!(t.blast_furnace_tech && (state.buildings.smelter || 0) > 0),
      powerGrid: !!t.mechanical_power,
      scout: !!t.watchtower_tech,
      planetLayer: !!t.optical_astronomy,
      prestige: prestigeUnlocked
    };

    // 1. 已解锁基础资源（零未来资源泄漏）
    const resources = [];
    for (const def of DATA.BASE_RESOURCES) {
      if (!F.isBaseResUnlocked(state, def.id)) continue;
      const stock = state.res[def.id] || 0;
      const cap = rates.caps[def.id] || def.baseCap;
      const net = rates.base[def.id] || 0;
      const fillEtaSec = (net > 1e-4 && stock < cap) ? Math.ceil((cap - stock) / net) : null;
      const emptyEtaSec = (net < -1e-4 && stock > 0) ? Math.ceil(stock / (-net)) : null;
      resources.push({
        id: def.id,
        name: DATA.getResName(def.id, profile),
        stock: Math.round(stock * 100) / 100,
        cap,
        netRate: Math.round(net * 1000) / 1000,
        fillEtaSec,
        emptyEtaSec,
        tradeable: !!def.tradeable,
        breakdown: rates.breakdowns[def.id] || []
      });
    }

    // 2. 已解锁手工/工业成品
    const crafts = [];
    for (const def of DATA.CRAFT_RESOURCES) {
      if (!F.isCraftUnlocked(state, def.id)) continue;
      const diag = computeCostDiagnostics(state, rates, def.recipe);
      crafts.push({
        id: def.id,
        name: DATA.getCraftName(def.id, t, profile),
        stock: Math.round((state.crafts[def.id] || 0) * 100) / 100,
        netRate: Math.round((rates.crafts[def.id] || 0) * 1000) / 1000,
        yieldPerCraft: Math.round(F.computeCraftYieldMult(state, profile, def.id) * 100) / 100,
        recipe: Object.assign({}, def.recipe),
        canCraftManual: diag.affordable,
        throttle: rates.craftThrottles[def.id] !== undefined ? rates.craftThrottles[def.id] : 1
      });
    }

    // 3. 已解锁岗位
    const jobs = [];
    for (const def of DATA.JOBS) {
      if (!isJobVisible(state, def)) continue;
      jobs.push({
        id: def.id,
        name: DATA.getJobName(def.id, state.era, profile),
        count: state.jobs[def.id] || 0,
        cap: F.getJobCap(state, profile, def.id),
        uncapped: !!def.uncapped,
        locked: def.id === 'soldier' ? F.getTotalLockedSoldiers(state) : 0,
        isDefault: state.defaultJob === def.id
      });
    }

    // 4. 已解锁建筑（只返回已解锁项 + 当前 upgradeTech 对应阶位）
    const buildings = [];
    for (const def of DATA.BUILDINGS) {
      if (!isBuildingVisible(state, def)) continue;
      const tierInfo = DATA.getBuildingTier(def.id, t);
      const cost = F.getBuildingCost(state, profile, def.id);
      const diag = computeCostDiagnostics(state, rates, cost);
      buildings.push({
        id: def.id,
        category: def.category,
        zone: def.zone,
        name: isAq ? tierInfo.tier.oceanName : tierInfo.tier.landName,
        tier: tierInfo.tierNumber,
        count: state.buildings[def.id] || 0,
        cost,
        affordable: diag.affordable,
        overCapRes: diag.overCapRes,
        etaSec: diag.etaSec
      });
    }

    // 5. 2A 严格零剧透科技：仅返回 available + done，绝不包含未来/前置未满科技或总科技数！
    const techsAvailable = [];
    const techsDone = [];
    for (const tech of DATA.TECHS) {
      if (!isTechVisible(state, tech)) continue;
      if (t[tech.id]) {
        techsDone.push({
          id: tech.id,
          era: tech.era,
          act: tech.act,
          name: isAq ? tech.oceanName : tech.name,
          effectTag: isAq ? tech.oceanEffectTag : tech.effectTag
        });
      } else {
        const cost = F.getTechCost(state, profile, tech.id);
        const diag = computeCostDiagnostics(state, rates, cost);
        const extraOk = areTechExtraReqsMet(state, tech);
        techsAvailable.push({
          id: tech.id,
          era: tech.era,
          act: tech.act,
          name: isAq ? tech.oceanName : tech.name,
          effectTag: isAq ? tech.oceanEffectTag : tech.effectTag,
          optionalWonder: !!tech.optionalWonder,
          cost,
          extraReq: tech.extraReq || null,
          extraReqMet: extraOk,
          affordable: diag.affordable && extraOk,
          overCapRes: diag.overCapRes,
          etaSec: diag.etaSec
        });
      }
    }

    // 6. 零剧透理念组：仅返回 unlockTech 已完成的理念组，绝不泄露总数（如 0/6）或未来时代组！
    const doctrines = [];
    for (const fork of DATA.DOCTRINES) {
      if (!t[fork.unlockTech]) continue;
      doctrines.push({
        id: fork.id,
        title: isAq ? fork.oceanTitle : fork.title,
        picked: state.doctrines[fork.id] || null,
        choices: fork.choices.map(ch => ({
          id: ch.id,
          name: isAq ? ch.oceanName : ch.name,
          shortStat: isAq ? ch.oceanShortStat : ch.shortStat
        }))
      });
    }

    // 7. 零剧透奇观：仅返回已研究蓝图的奇观，且只暴露已建成阶位 + 下一待建阶位！
    const wonders = [];
    for (const wk of ['stone', 'bronze', 'iron']) {
      const wDef = DATA.WONDERS[wk];
      if (!t[wDef.unlockTech]) continue;
      const curStage = state.wonders[wk] || 0;
      const nextStageDef = wDef.stages[curStage] || null;
      const nextCost = nextStageDef ? F.getWonderStageCost(state, wk, curStage) : null;
      const nextDiag = nextCost ? computeCostDiagnostics(state, rates, nextCost) : null;
      wonders.push({
        id: wk,
        name: isAq ? wDef.oceanName : wDef.landName,
        stage: curStage,
        maxStage: wDef.stages.length,
        completedStages: wDef.stages.slice(0, curStage).map(s => ({
          stage: s.stage,
          name: isAq ? s.oceanName : s.name,
          reward: s.reward
        })),
        nextStage: nextStageDef ? {
          stage: nextStageDef.stage,
          name: isAq ? nextStageDef.oceanName : nextStageDef.name,
          reward: nextStageDef.reward,
          cost: nextCost,
          affordable: nextDiag.affordable,
          overCapRes: nextDiag.overCapRes,
          etaSec: nextDiag.etaSec
        } : null
      });
    }

    // 8. 策略调控面板快照（仅包含已解锁系统）
    const mechanicsSnap = {
      preserve: unlockedSystems.preserve ? Object.assign({}, rates.preserve) : null,
      tax: unlockedSystems.tax ? {
        rate: state.taxRate,
        maxRate: F.getMaxTaxRate(state),
        taxIncome: Math.round(rates.taxIncome * 100) / 100,
        lowTaxGolden: rates.morale.lowTaxGolden
      } : null,
      government: unlockedSystems.government ? {
        current: state.gov,
        cooldownSec: Math.ceil(state.govCooldown || 0),
        available: DATA.GOVERNMENTS
          .filter(g => g.selectable && (!g.unlockTech || t[g.unlockTech]))
          .map(g => ({ id: g.id, name: isAq ? g.oceanName : g.name }))
      } : null,
      tradeRoutes: unlockedSystems.tradeRoutes ? {
        used: F.getUsedTradeRoutes(state),
        cap: F.getTradeRouteCap(state, profile),
        importThrottle: Math.round(rates.importThrottle * 100) / 100,
        routes: Object.assign({}, state.tradeRoutes),
        status: rates.routeStatus
      } : null,
      diplomacy: unlockedSystems.diplomacy ? {
        armyPowerTotal: F.computeArmyPower(state, profile, false),
        armyPowerFree: F.computeArmyPower(state, profile, true),
        unified: !!state.unified,
        canUnify: !state.unified && F.getIntegratedProvinceCount(state) >= DATA.NEIGHBORS.length,
        neighbors: DATA.NEIGHBORS.map(nb => {
          const nst = state.neighbors[nb.id];
          return {
            id: nb.id,
            name: state.era >= 3 ? (isAq ? nb.era3OceanName : nb.era3Name) : (isAq ? nb.era2OceanName : nb.era2Name),
            status: nst.status,
            rel: nst.rel,
            hstl: nst.hstl,
            intel: nst.intel,
            effMil: F.getNeighborEffectiveMil(state, nb.id),
            purchaseGold: unlockedSystems.provinces ? F.getProvincePurchaseGold(state, nb.id) : null,
            annexReq: unlockedSystems.provinces ? F.getProvinceAnnexReq(state, nb.id) : null
          };
        })
      } : null,
      blastFurnace: unlockedSystems.blastFurnace ? Object.assign({}, rates.furnace, {
        config: Object.assign({}, state.furnace)
      }) : null,
      powerGrid: unlockedSystems.powerGrid ? Object.assign({}, rates.power, {
        modules: DATA.POWER_MODULES.map(pm => ({
          id: pm.id,
          name: isAq ? pm.oceanName : pm.name,
          effect: isAq ? pm.oceanEffect : pm.effect,
          mw: F.getPowerModuleMW(state, pm.id),
          enabled: !!(state.power.modules && state.power.modules[pm.id]),
          active: !!rates.power.active[pm.id],
          brownout: !!rates.power.brownout[pm.id]
        }))
      }) : null
    };

    // 9. 实时警报
    const alerts = [];
    if (rates.isStarving) alerts.push({ id: 'starving', tone: 'danger', text: '口粮与耐储干粮双双告罄，非粮产出与知识已腰斩！' });
    if (unlockedSystems.tradeRoutes && rates.importThrottle < 0.99) {
      alerts.push({ id: 'trade_import_throttle', tone: 'warn', text: `国库金币不足，进口商路已降载至 ${Math.round(rates.importThrottle * 100)}%` });
    }
    if (unlockedSystems.blastFurnace && rates.furnace.throttle < 0.99 && (state.furnace.woodFuel + state.furnace.coalFuel) > 0) {
      alerts.push({ id: 'furnace_throttle', tone: 'warn', text: `燃料或原料不足，高炉已降载至 ${Math.round(rates.furnace.throttle * 100)}%` });
    }
    const brownouts = Object.keys(rates.power.brownout).filter(k => rates.power.brownout[k]);
    if (unlockedSystems.powerGrid && brownouts.length > 0) {
      alerts.push({ id: 'power_brownout', tone: 'warn', text: `动力缺口：${brownouts.length} 个低优先级模块已自动切负荷` });
    }

    // 10. 零剧透声望面板（仅在解锁 dawn_of_steam 或已重置周目时显现）
    const prestigeSnap = prestigeUnlocked ? {
      embers: state.prestige.embers,
      masteryPct: state.prestige.masteryPct,
      resets: state.prestige.resets,
      globalMult: Math.round(PRESTIGE.getGlobalMult(state.prestige, state.challenges) * 1000) / 1000,
      crispr: Object.assign({}, state.prestige.crispr),
      t1Preview: PRESTIGE.estimateResetReward(state, 'T1_CRITICAL')
    } : null;

    return {
      schemaVersion: SCHEMA_VERSION,
      header: {
        era: state.era,
        eraName: isAq ? eraMeta.oceanName : eraMeta.name,
        eraTitle: isAq ? eraMeta.oceanTitle : eraMeta.title,
        eraSubtitle: isAq ? eraMeta.oceanSubtitle : eraMeta.subtitle,
        seasonId: season.id,
        seasonName: isAq ? season.oceanName : season.name,
        dayInSeason: F.getDayInSeason(state),
        weatherId: weather.id,
        weatherName: isAq ? weather.oceanName : weather.name,
        pop: state.pop,
        popCap: F.getPopCap(state, profile),
        morale: rates.morale,
        globalMult: Math.round(rates.globalFinal * 1000) / 1000,
        playSec: Math.floor(state.totalPlaySec || 0)
      },
      species: {
        id: profile.origin.speciesId,
        name: profile.species.name,
        genusName: profile.genus.name,
        habitatName: profile.origin.habitatName,
        isAquatic: isAq,
        cladeRuleId: profile.cladeRuleId,
        activeEffects: profile.activeEffectsList
      },
      unlockedSystems,
      resources,
      crafts,
      jobs,
      buildings,
      techs: {
        available: techsAvailable,
        done: techsDone
      },
      doctrines,
      wonders,
      mechanics: mechanicsSnap,
      activeEvent: state.activeEvent ? {
        id: state.activeEvent.id,
        title: isAq ? state.activeEvent.oceanTitle : state.activeEvent.title,
        desc: isAq ? state.activeEvent.oceanDesc : state.activeEvent.desc,
        choices: state.activeEvent.choices.map(ch => ({
          id: ch.id,
          label: isAq ? ch.oceanLabel : ch.label,
          cost: ch.cost || null
        }))
      } : null,
      queue: state.queue.slice(),
      maxQueue: F.getMaxQueue(state, profile),
      alerts,
      prestige: prestigeSnap
    };
  }

  return {
    SCHEMA_VERSION,
    isZoneUnlocked,
    areTechPrereqsMet,
    areTechExtraReqsMet,
    isTechVisible,
    isBuildingVisible,
    isJobVisible,
    computeVisualSnapshot,
    buildAudioAmbient,
    buildUISnapshot
  };
});
