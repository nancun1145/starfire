// 星火 Sim Core V2 · 无头真实策略自动玩家（纯通过 UISnapshot + dispatch 游玩，零作弊）
'use strict';

const SIM = require('../../js/sim/index');
const DATA = SIM.data;

function runBotPlaythrough(options) {
  const opts = options || {};
  const eng = SIM.createEngine({
    origin: opts.origin || { speciesId: 'homo_sapiens' },
    prestige: opts.prestige || null,
    challenges: opts.challenges || null,
    seed: opts.seed || 20261211,
    disableRandomEvents: opts.disableRandomEvents || false,
    disableRaids: opts.disableRaids || false
  });

  const maxSimSec = opts.maxSimSec || 12 * 3600; // 最长模拟 12 小时防死循环
  const stepSec = opts.stepSec || 5;
  const strategy = opts.strategy || 'balanced';
  const buildWonders = opts.buildWonders !== false;

  const metrics = {
    speciesId: eng.state.origin.speciesId,
    habitat: eng.state.origin.habitat,
    isAquatic: eng.profile.isAquatic,
    cladeRuleId: eng.profile.cladeRuleId,
    completed: false,
    era2Sec: null,
    era3Sec: null,
    steamDawnSec: null,
    starvingSec: 0,
    peakGlobalBase: 1.0,
    peakGlobalFinal: 1.0,
    peakPop: 1,
    maxLibrariesBeforeAcademy: 0,
    maxLibrariesTotal: 0,
    minMorale: 100,
    wondersBuilt: { stone: 0, bronze: 0, iron: 0 },
    unified: false,
    finalBuildings: {},
    bottleneckSamples: {}
  };

  function getResMap(ui) {
    const m = {};
    for (const r of ui.resources) m[r.id] = r;
    for (const c of ui.crafts) m[c.id] = c;
    return m;
  }

  function getBldMap(ui) {
    const m = {};
    for (const b of ui.buildings) m[b.id] = b;
    return m;
  }

  function pickTargetTech(ui) {
    if (!ui.techs.available.length) return null;
    // 优先核心进度科技（非奇观蓝图优先，直到末期顺带买奇观）
    const priorityIds = [
      'club', 'bone_tools', 'shelter', 'fire', 'basketry', 'sundial', 'farming',
      'stone_axe', 'quarrying', 'storage', 'drying_smoke', 'cordage', 'oral_tradition',
      'workshop_tech', 'pottery', 'prospecting', 'high_kiln', 'alloy_ratio_trials', 'dawn_of_bronze',
      'tin_prospecting', 'bronze_smelting', 'brick_firing', 'clay_tablets', 'coinage',
      'agora_market', 'city_charter', 'river_wharf', 'bronze_levy', 'standard_weights', 'dawn_of_iron',
      'bloomery_iron', 'coal_prospecting', 'deep_iron_mining', 'blast_furnace_tech', 'pozzolan_cement',
      'glass_blowing', 'provincial_governor', 'imperial_academy', 'steel_carburizing',
      'mechanical_power', 'movable_type', 'optical_astronomy', 'precision_machinery',
      'coke_smelting', 'scientific_method', 'high_pressure_vessel', 'experimental_steam', 'dawn_of_steam'
    ];
    for (const pid of priorityIds) {
      const found = ui.techs.available.find(t => t.id === pid);
      if (found) return found;
    }
    const nonWonder = ui.techs.available.filter(t => !t.optionalWonder);
    const list = nonWonder.length ? nonWonder : ui.techs.available;
    // 按知识或总成本排序挑最容易攻克的
    return list.slice().sort((a, b) => {
      const ca = (a.cost.knowledge || 0) + (a.cost.steel || 0) * 5 + (a.cost.gold || 0) * 0.2;
      const cb = (b.cost.knowledge || 0) + (b.cost.steel || 0) * 5 + (b.cost.gold || 0) * 0.2;
      return ca - cb;
    })[0];
  }

  function tryBuild(bid, ui) {
    const b = getBldMap(ui)[bid];
    if (!b || !b.affordable) return false;
    return eng.dispatch({ type: 'BUILD', payload: { id: bid } }).ok;
  }

  function manageDoctrinesAndGov(ui) {
    for (const fork of ui.doctrines) {
      if (fork.picked) continue;
      const prefMap = {
        stone_subsistence: eng.profile.cladeRuleId === 'carnivore_hunt' ? 'nomad_hunt' : 'agrarian_settle',
        stone_ethos: 'artisan_craft',
        bronze_expansion: (strategy === 'trade' || eng.profile.cladeRuleId === 'avian_sky') ? 'maritime_commerce' : 'frontier_hegemony',
        bronze_order: 'codified_law',
        iron_school: 'natural_optics',
        iron_empire: 'autonomous_provinces'
      };
      const ch = prefMap[fork.id] || fork.choices[0].id;
      eng.dispatch({ type: 'SELECT_DOCTRINE', payload: { forkId: fork.id, choiceId: ch } });
    }
    if (ui.mechanics.government && ui.mechanics.government.cooldownSec === 0) {
      const cur = ui.mechanics.government.current;
      const avail = new Set(ui.mechanics.government.available.map(g => g.id));
      let want = cur;
      if (avail.has('federation')) want = 'federation';
      else if (avail.has('republic')) want = 'republic';
      else if (avail.has('democracy') && cur === 'anarchy') want = 'democracy';
      if (want !== cur && avail.has(want)) {
        eng.dispatch({ type: 'SELECT_GOV', payload: { id: want } });
      }
    }
  }

  function managePreserve(ui) {
    if (!ui.unlockedSystems.preserve) return;
    const res = getResMap(ui);
    const rations = res.rations;
    if (!rations) return;
    const isWinter = ui.header.seasonId === 'winter';
    const isFungi = ui.species.cladeRuleId === 'fungi_compost';
    let targetRatio = 0;
    if (isFungi) {
      if (rations.stock < rations.cap * 0.90 && res.lumber && res.lumber.netRate > 1.5) {
        targetRatio = (res.food && res.food.netRate < 0) ? 0.5 : 0.2;
      }
    } else {
      if (!isWinter && rations.stock < rations.cap * 0.85 && res.food && res.food.netRate > 1.5 && res.lumber && res.lumber.stock > 45) {
        targetRatio = 0.2;
      } else {
        targetRatio = 0;
      }
    }
    if (Math.abs((ui.mechanics.preserve.ratio || 0) - targetRatio) > 0.01) {
      eng.dispatch({ type: 'SET_PRESERVE_RATIO', payload: { ratio: targetRatio } });
    }
  }

  function manageJobs(ui, targetTech) {
    const pop = ui.header.pop;
    if (pop <= 1) return;
    const res = getResMap(ui);
    const jobMap = Object.fromEntries(ui.jobs.map(j => [j.id, j]));
    const isFungi = ui.species.cladeRuleId === 'fungi_compost';
    const isCarnivore = ui.species.cladeRuleId === 'carnivore_hunt';

    const desired = {};
    for (const j of ui.jobs) desired[j.id] = 0;

    // 1. 动态核算实际保粮所需农夫数（彻底杜绝饿死僵局）
    const curFarmers = jobMap.farmer ? jobMap.farmer.count : 0;
    const totalFoodNet = (res.food ? res.food.netRate : 0) + (res.rations ? res.rations.netRate : 0);
    const rationsSafe = res.rations && res.rations.stock > pop * 12;
    const baseFarmerRatio = isFungi ? 0.08 : (isCarnivore ? 0.16 : 0.24);
    let wantFarmers = Math.max(isFungi ? 0 : 1, Math.ceil(pop * baseFarmerRatio));
    if (!eng.state.techs.farming && !isFungi) {
      // 农耕解锁前单农夫产粮有限，需确保 >= 55% 人口采食
      wantFarmers = Math.max(wantFarmers, Math.ceil(pop * 0.62));
    }
    if (totalFoodNet < 0.6 && !rationsSafe) {
      const deficit = 1.2 - totalFoodNet;
      const add = Math.max(1, Math.ceil(deficit / 1.1));
      wantFarmers = Math.min(pop, Math.max(wantFarmers, curFarmers + add));
    } else if (res.food && res.food.stock < 35 && !rationsSafe) {
      wantFarmers = Math.min(pop, Math.max(wantFarmers, curFarmers + 1));
    } else if (totalFoodNet > 4.0 && res.food && res.food.stock > res.food.cap * 0.70) {
      wantFarmers = Math.max(isFungi ? 0 : 1, Math.min(wantFarmers, curFarmers - 1));
    } else {
      wantFarmers = Math.max(wantFarmers, Math.min(curFarmers, Math.ceil(pop * 0.45)));
    }
    desired.farmer = Math.min(pop, wantFarmers);
    let remaining = pop - desired.farmer;

    // 至少保留 30% 基础采掘人力给伐木/采石/矿工，绝不让专家岗吸干基础原材！
    const minGatherers = pop >= 6 ? Math.max(2, Math.floor(pop * 0.30)) : (pop >= 3 ? 1 : 0);
    let specBudget = Math.max(0, remaining - minGatherers);

    const assignSpec = (jid, want) => {
      const jm = jobMap[jid];
      if (!jm || specBudget <= 0) return;
      const cap = jm.uncapped ? pop : jm.cap;
      const take = Math.min(specBudget, cap, Math.max(0, want));
      desired[jid] += take;
      specBudget -= take;
      remaining -= take;
    };

    // 保留最低守卫防袭扰（肉食类多配卫兵巡猎供肉！）
    if (jobMap.soldier) {
      const locked = jobMap.soldier.locked || 0;
      const wantSoldiers = Math.max(
        locked,
        isCarnivore ? Math.min(jobMap.soldier.cap, Math.max(2, Math.ceil(pop * 0.14)))
          : (ui.header.era >= 3 ? Math.min(6, Math.ceil(pop * 0.08)) : (ui.header.era === 2 ? Math.min(4, Math.ceil(pop * 0.08)) : (pop >= 8 ? 2 : 1)))
      );
      assignSpec('soldier', wantSoldiers);
    }

    // 学者（知识满仓 99% 时暂停腾人手去采木/采矿！）
    if (jobMap.scholar) {
      const knowFull = res.knowledge && res.knowledge.stock >= res.knowledge.cap * 0.99;
      assignSpec('scholar', knowFull ? 0 : jobMap.scholar.cap);
    }
    // 炉工（青铜/铁器关键）
    if (jobMap.smelter) assignSpec('smelter', Math.min(jobMap.smelter.cap, ui.header.era >= 3 ? 8 : 4));
    // 工匠
    if (jobMap.artisan) assignSpec('artisan', Math.min(jobMap.artisan.cap, Math.max(2, Math.ceil(pop * 0.14))));
    // 财官
    if (jobMap.banker) {
      const goldFull = res.gold && res.gold.stock >= res.gold.cap * 0.98;
      assignSpec('banker', goldFull ? 0 : Math.min(jobMap.banker.cap, Math.max(2, Math.ceil(pop * 0.12))));
    }

    // 分配剩余无上限基础采集岗位（按紧缺权重分配）
    const uncappedPool = ['lumberjack', 'quarry', 'miner', 'coal_miner'].filter(id => !!jobMap[id]);
    if (uncappedPool.length > 0 && remaining > 0) {
      const weights = {
        lumberjack: isFungi ? 2.8 : (ui.header.era === 1 ? 1.8 : 1.1),
        quarry: isFungi ? 2.2 : (ui.header.era === 1 ? 1.6 : 1.3),
        miner: ui.header.era >= 3 ? 2.8 : (ui.header.era === 2 ? 2.2 : 1.5),
        coal_miner: ui.header.era >= 3 ? 2.6 : 0
      };
      if (targetTech && targetTech.cost) {
        if (targetTech.cost.lumber && res.lumber && res.lumber.stock < targetTech.cost.lumber) weights.lumberjack += 1.4;
        if (targetTech.cost.stone && res.stone && res.stone.stock < targetTech.cost.stone) weights.quarry += 1.4;
        if ((targetTech.cost.copper || targetTech.cost.tin || targetTech.cost.iron_ore || targetTech.cost.steel) && jobMap.miner) weights.miner += 1.8;
        if ((targetTech.cost.coal || targetTech.cost.steel || targetTech.cost.glass) && jobMap.coal_miner) weights.coal_miner += 2.0;
      }
      if (res.lumber && res.lumber.stock >= res.lumber.cap * 0.95 && !isFungi) weights.lumberjack *= 0.35;
      if (res.stone && res.stone.stock >= res.stone.cap * 0.95 && !isFungi) weights.quarry *= 0.35;
      if (res.coal && res.coal.netRate < 0.2 && jobMap.coal_miner) weights.coal_miner += 2.5;
      if (res.iron_ore && res.iron_ore.netRate < 0.5 && jobMap.miner) weights.miner += 2.5;

      const wSum = uncappedPool.reduce((s, id) => s + (weights[id] || 0.5), 0);
      let left = remaining;
      for (let i = 0; i < uncappedPool.length; i++) {
        const id = uncappedPool[i];
        const share = i === uncappedPool.length - 1 ? left : Math.round(remaining * ((weights[id] || 0.5) / wSum));
        const take = Math.min(left, Math.max(0, share));
        desired[id] += take;
        left -= take;
      }
      if (left > 0) desired.farmer += left;
    } else if (remaining > 0) {
      desired.farmer += remaining;
    }

    if (eng.state.defaultJob !== 'farmer') {
      eng.dispatch({ type: 'SET_DEFAULT_JOB', payload: { id: 'farmer' } });
    }
    for (const j of ui.jobs) {
      if (j.id === 'farmer') continue;
      const diff = (desired[j.id] || 0) - j.count;
      if (diff < 0) eng.dispatch({ type: 'ASSIGN_JOB', payload: { id: j.id, delta: diff } });
    }
    for (const j of ui.jobs) {
      if (j.id === 'farmer') continue;
      const diff = (desired[j.id] || 0) - j.count;
      if (diff > 0) eng.dispatch({ type: 'ASSIGN_JOB', payload: { id: j.id, delta: diff } });
    }
  }

  function manageEconomyControls(ui, targetTech) {
    const res = getResMap(ui);

    // Era 2 税率动态调控
    if (ui.mechanics.tax) {
      const goldLow = res.gold && res.gold.stock < res.gold.cap * 0.65;
      const mor = ui.header.morale.value;
      let targetTax = 20;
      if (!goldLow && mor >= 100) targetTax = 15; // 低税黄金时代加快人口与科研！
      else if (goldLow && mor >= 104) targetTax = Math.min(ui.mechanics.tax.maxRate, 28);
      else if (goldLow && mor >= 96) targetTax = 24;
      else targetTax = 18;
      if (Math.abs(ui.mechanics.tax.rate - targetTax) >= 2) {
        eng.dispatch({ type: 'SET_TAX_RATE', payload: { rate: targetTax } });
      }
    }

    // Era 2+ 严守恒被动商路调配
    if (ui.mechanics.tradeRoutes && ui.mechanics.tradeRoutes.cap > 0) {
      const cap = ui.mechanics.tradeRoutes.cap;
      const routes = ui.mechanics.tradeRoutes.routes;
      // 简单稳健策略：最多 1/3 出口满仓粮木石换金，2/3 进口紧缺锡/铜/铁/煤
      const exportCand = ['food', 'lumber', 'stone'].filter(id => res[id] && res[id].stock > res[id].cap * 0.80 && res[id].netRate > 2.0);
      const importCand = (ui.header.era >= 3 ? ['iron_ore', 'coal', 'stone'] : ['tin', 'copper', 'stone'])
        .filter(id => res[id] && res[id].stock < res[id].cap * 0.75);

      const wantRoutes = {};
      for (const k of Object.keys(routes)) wantRoutes[k] = 0;
      let left = cap;
      if (exportCand.length && res.gold && res.gold.stock < res.gold.cap * 0.85) {
        const expSlots = Math.min(left, Math.max(1, Math.floor(cap / 3)));
        wantRoutes[exportCand[0]] = -expSlots;
        left -= expSlots;
      }
      if (importCand.length && left > 0 && res.gold && (res.gold.stock > 180 || res.gold.netRate > 4)) {
        const impSlots = Math.min(left, res.gold.stock > 600 ? left : Math.max(1, Math.floor(left / 2)));
        wantRoutes[importCand[0]] = impSlots;
      }
      // 先释放再分配
      for (const [k, cur] of Object.entries(routes)) {
        if (Math.abs(wantRoutes[k] || 0) < Math.abs(cur)) {
          eng.dispatch({ type: 'SET_TRADE_ROUTE', payload: { resId: k, value: wantRoutes[k] || 0 } });
        }
      }
      for (const [k, want] of Object.entries(wantRoutes)) {
        if ((routes[k] || 0) !== want) {
          eng.dispatch({ type: 'SET_TRADE_ROUTE', payload: { resId: k, value: want } });
        }
      }
    }

    // Era 2+ 外交结盟与 Era 3 财政并购→帝国大一统
    if (ui.mechanics.diplomacy) {
      if (ui.mechanics.diplomacy.canUnify) {
        eng.dispatch({ type: 'UNIFY_EMPIRE' });
      }
      for (const nb of ui.mechanics.diplomacy.neighbors) {
        if (nb.status === 'neutral' && res.gold && res.gold.stock > 1200) {
          eng.dispatch({ type: 'NEIGHBOR_ACTION', payload: { neighborId: nb.id, op: 'ally' } });
        } else if (ui.unlockedSystems.provinces && (nb.status === 'neutral' || nb.status === 'allied' || nb.status === 'tributary')) {
          if (nb.purchaseGold && res.gold && res.gold.stock >= nb.purchaseGold * 1.1) {
            eng.dispatch({ type: 'NEIGHBOR_ACTION', payload: { neighborId: nb.id, op: 'purchase' } });
          }
        }
      }
    }

    // Era 3 双轴鼓风高炉智能调配
    if (ui.mechanics.blastFurnace && ui.mechanics.blastFurnace.slots > 0) {
      const total = ui.mechanics.blastFurnace.slots;
      const hasCoal = !!res.coal;
      const hasSteel = !!eng.state.techs.steel_carburizing;
      const coalFlow = res.coal ? (res.coal.stock > 120 ? 10 : Math.max(0, res.coal.netRate + ui.mechanics.blastFurnace.coalUse)) : 0;
      const wantCoalFuel = hasCoal ? Math.min(total, Math.max(1, Math.floor(coalFlow / 0.55))) : 0;
      const wantWoodFuel = Math.min(total - wantCoalFuel, (res.lumber && res.lumber.stock > 100) ? total - wantCoalFuel : 0);
      const litCap = wantCoalFuel + wantWoodFuel;

      let wantSteel = 0;
      let wantIronBoost = litCap;
      if (hasSteel && litCap > 0) {
        const oreHealthy = res.iron_ore && (res.iron_ore.stock > 250 || res.iron_ore.netRate > 2.5);
        const coalHealthy = res.coal && (res.coal.stock > 160 || res.coal.netRate > 0.8);
        if (oreHealthy && coalHealthy) {
          wantSteel = Math.max(1, Math.min(litCap, Math.ceil(litCap * 0.72)));
          wantIronBoost = litCap - wantSteel;
        } else if (res.iron_ore && res.iron_ore.stock > 100 && res.coal && res.coal.stock > 80) {
          wantSteel = Math.max(1, Math.floor(litCap * 0.5));
          wantIronBoost = litCap - wantSteel;
        }
      }
      const cfg = ui.mechanics.blastFurnace.config;
      if (cfg.woodFuel !== wantWoodFuel || cfg.coalFuel !== wantCoalFuel || cfg.ironBoost !== wantIronBoost || cfg.steelMode !== wantSteel) {
        eng.dispatch({
          type: 'SET_FURNACE_SLOTS',
          payload: { woodFuel: wantWoodFuel, coalFuel: wantCoalFuel, ironBoost: wantIronBoost, steelMode: wantSteel }
        });
      }
    }

    // Era 3 自定义优先级配电网格调配
    if (ui.mechanics.powerGrid) {
      const pg = ui.mechanics.powerGrid;
      // 优先保证学院通电（观星台 +1650 科限！）与矿井传动
      if (pg.priorityOrder[0] !== 'academy') {
        eng.dispatch({ type: 'REORDER_POWER_PRIORITY', payload: { order: ['academy', 'mines', 'craft', 'cement'] } });
      }
      const needMW = pg.modules.filter(m => m.enabled).reduce((s, m) => s + m.mw, 0);
      const boilerMW = pg.boilerMW || 0;
      const wonderMW = pg.wonderMW || 0;
      const remMW = Math.max(0, needMW - boilerMW - wonderMW);
      const perMill = Math.max(2, pg.baseMwPerMill * (pg.hydroMult || 1));
      const wantMills = Math.min(pg.mills, Math.ceil(remMW / perMill));
      if (wantMills !== pg.millPowerSlots) {
        eng.dispatch({ type: 'SET_POWER_MILL_SLOTS', payload: { value: wantMills } });
      }
    }
  }

  function manageBuildingsAndCraft(ui, targetTech) {
    const res = getResMap(ui);
    const bMap = getBldMap(ui);
    const isFungi = ui.species.cladeRuleId === 'fungi_compost';
    const isCarnivore = ui.species.cladeRuleId === 'carnivore_hunt';

    // 1. 优先解决当前目标科技的 extraReq 建筑与上限卡点（overCapRes）
    if (targetTech) {
      if (targetTech.extraReq && targetTech.extraReq.buildings) {
        for (const [bid, reqCnt] of Object.entries(targetTech.extraReq.buildings)) {
          if ((bMap[bid] ? bMap[bid].count : 0) < reqCnt) {
            if (tryBuild(bid, ui)) return;
          }
        }
      }
      if (targetTech.overCapRes && targetTech.overCapRes.length > 0) {
        for (const oc of targetTech.overCapRes) {
          metrics.bottleneckSamples[oc.id] = (metrics.bottleneckSamples[oc.id] || 0) + 1;
          if (oc.id === 'knowledge') {
            if (bMap.observatory && bMap.observatory.count < 5 && tryBuild('observatory', ui)) return;
            if (bMap.printing_hall && bMap.printing_hall.count < 5 && tryBuild('printing_hall', ui)) return;
            if (tryBuild('library', ui)) return;
            // 若观星台缺电未发挥 +1650 上限，赶紧造水车/锅炉
            if (bMap.watermill && tryBuild('watermill', ui)) return;
          } else if (oc.id === 'gold') {
            if (tryBuild('treasury_bank', ui) || tryBuild('market', ui)) return;
          } else if (oc.id === 'food') {
            if (tryBuild('granary', ui) || tryBuild('pasture', ui)) return;
          } else if (oc.id === 'coal') {
            if (tryBuild('coal_mine', ui) || tryBuild('shed', ui)) return;
          } else if (oc.id === 'copper' || oc.id === 'tin' || oc.id === 'iron_ore') {
            if (tryBuild('metal_mine', ui) || tryBuild('shed', ui)) return;
          } else if (oc.id === 'lumber') {
            if (tryBuild('shed', ui) || tryBuild('lumber_camp', ui)) return;
          } else if (oc.id === 'stone') {
            if (tryBuild('shed', ui) || tryBuild('quarry_pit', ui)) return;
          } else {
            if (tryBuild('shed', ui)) return;
          }
        }
      }
    }

    // 2. 人口与粮食基础设施（农耕前限制早期窝棚数防饥荒，粮流为正才扩房）
    const foodOkToGrow = (ui.header.pop <= 3 && res.food && res.food.netRate > 0.02)
      || (res.food && res.food.netRate > 0.35)
      || (res.rations && res.rations.stock > 60);
    const earlyHutCap = (!eng.state.techs.farming && !isFungi) ? 3 : (ui.header.era >= 3 ? 11 : (ui.header.era === 2 ? 9 : 7));
    if (ui.header.pop >= ui.header.popCap - 1 && foodOkToGrow) {
      const wantMansion = bMap.mansion && (bMap.mansion.count < (ui.header.era >= 3 ? 6 : (ui.header.era === 2 ? 4 : 2)));
      if (wantMansion && tryBuild('mansion', ui)) return;
      if (bMap.housing && bMap.housing.count < earlyHutCap && tryBuild('housing', ui)) return;
    }

    if (res.food && res.food.netRate < 1.5 && !isFungi) {
      if (isCarnivore) {
        if (bMap.pasture && bMap.pasture.count < 5 && tryBuild('pasture', ui)) return;
        if (bMap.hunting_camp && bMap.hunting_camp.count < 5 && tryBuild('hunting_camp', ui)) return;
      }
      if (bMap.irrigation && bMap.irrigation.count < 4 && tryBuild('irrigation', ui)) return;
      if (bMap.farm && bMap.farm.count < (ui.header.era >= 3 ? 9 : 7) && tryBuild('farm', ui)) return;
    }

    // 3. 按时代推进核心功能建筑配额（理性建城，不过度浪费目标科技资源）
    const targetsByEra = {
      1: {
        housing: earlyHutCap, mansion: 2, farm: isFungi ? 2 : 5, granary: 3, shed: 4,
        lumber_camp: 3, quarry_pit: 3, hunting_camp: isCarnivore ? 4 : 2, pasture: isCarnivore ? 3 : 2,
        irrigation: isFungi ? 1 : 2, workshop: 3, weaver: 2, library: 5, culture: 2,
        fortress: 2, market: 1, metal_mine: 3, smelter: 2
      },
      2: {
        housing: 8, mansion: 4, farm: isFungi ? 3 : 6, granary: 4, shed: 5,
        lumber_camp: 4, quarry_pit: 4, hunting_camp: isCarnivore ? 4 : 2, pasture: isCarnivore ? 4 : 2,
        irrigation: isFungi ? 1 : 3, workshop: 4, weaver: 2, library: 7, culture: 3,
        fortress: 3, market: 3, treasury_bank: 3, harbor_wharf: 3, sun_temple: 2,
        metal_mine: 5, smelter: 4
      },
      3: {
        housing: 10, mansion: 6, farm: isFungi ? 3 : 7, granary: 5, shed: 6,
        lumber_camp: 5, quarry_pit: 5, workshop: 5, weaver: 3, library: 8,
        observatory: 4, printing_hall: 4, culture: 4, fortress: 4, market: 4,
        treasury_bank: 5, harbor_wharf: 4, sun_temple: 3, metal_mine: 7,
        coal_mine: 6, smelter: 6, glass_foundry: 3, watermill: 5, steam_boiler: 2
      }
    };

    const capsMap = targetsByEra[ui.header.era] || targetsByEra[3];
    const buildOrder = [
      'library', 'observatory', 'printing_hall', 'smelter', 'coal_mine', 'metal_mine',
      'watermill', 'steam_boiler', 'glass_foundry', 'workshop', 'shed', 'granary',
      'treasury_bank', 'harbor_wharf', 'market', 'mansion', 'housing', 'culture',
      'sun_temple', 'lumber_camp', 'quarry_pit', 'irrigation', 'pasture', 'hunting_camp',
      'farm', 'weaver', 'fortress'
    ];
    for (const bid of buildOrder) {
      const b = bMap[bid];
      if (!b || !b.affordable) continue;
      if (b.count >= (capsMap[bid] || 0)) continue;
      if (bid === 'housing' && !foodOkToGrow) continue;
      // 保护当前目标科技紧缺的成品，避免非必要建筑把砖/钢/青铜花光导致卡科技
      const isEssential = (bid === 'steam_boiler' || bid === 'observatory' || bid === 'printing_hall' || bid === 'library' || bid === 'treasury_bank');
      if (targetTech && targetTech.cost && !isEssential) {
        let conflicts = false;
        for (const [ck, need] of Object.entries(targetTech.cost)) {
          if (DATA.CRAFT_RES_BY_ID[ck] && b.cost[ck] && res[ck] && res[ck].stock < need + b.cost[ck]) {
            conflicts = true;
            break;
          }
        }
        if (conflicts) continue;
      }
      if (tryBuild(bid, ui)) return;
    }

    // 4. 顺手建造可选奇观（仅在石器/青铜富余时）
    if (buildWonders) {
      for (const w of ui.wonders) {
        if (w.nextStage && w.nextStage.affordable && w.id !== 'iron') {
          eng.dispatch({ type: 'BUILD_WONDER', payload: { id: w.id } });
          return;
        }
      }
    }

    // 5. 拟人手工辅助：当关键建筑（如首座书库/工坊/铸坊）或目标科技缺成品且原材充裕时手点制造（绝不手点精钢绕过高炉）
    const craftDemand = {};
    const collectCraftNeed = (cost) => {
      if (!cost) return;
      for (const [k, v] of Object.entries(cost)) {
        if (k !== 'steel' && DATA.CRAFT_RES_BY_ID[k]) craftDemand[k] = Math.max(craftDemand[k] || 0, v);
      }
    };
    if (targetTech) collectCraftNeed(targetTech.cost);
    for (const urgentBid of ['library', 'workshop', 'smelter', 'metal_mine', 'coal_mine', 'observatory', 'printing_hall', 'steam_boiler', 'treasury_bank', 'harbor_wharf']) {
      const ub = bMap[urgentBid];
      if (ub && ub.count < (capsMap[urgentBid] || 1)) collectCraftNeed(ub.cost);
    }
    for (const [cid, need] of Object.entries(craftDemand)) {
      const cInfo = res[cid];
      if (!cInfo || cInfo.stock >= need || !cInfo.canCraftManual) continue;
      const zeroAuto = (cInfo.netRate || 0) < 0.01;
      const inputsAbundant = Object.entries(cInfo.recipe).every(([rk, rv]) => res[rk] && (zeroAuto ? res[rk].stock >= rv : res[rk].stock >= res[rk].cap * 0.62));
      if (inputsAbundant) {
        eng.dispatch({ type: 'MANUAL_CRAFT', payload: { id: cid, times: zeroAuto ? 3 : 2 } });
        break;
      }
    }
  }

  // 主模拟循环
  for (let elapsed = 0; elapsed < maxSimSec; elapsed += stepSec) {
    eng.tick(stepSec);
    const ui = eng.getUISnapshot();
    const rates = eng.getRates();

    if (rates.isStarving) metrics.starvingSec += stepSec;
    if (rates.globalBase > metrics.peakGlobalBase) metrics.peakGlobalBase = rates.globalBase;
    if (rates.globalFinal > metrics.peakGlobalFinal) metrics.peakGlobalFinal = rates.globalFinal;
    if (ui.header.pop > metrics.peakPop) metrics.peakPop = ui.header.pop;
    if (ui.header.morale.value < metrics.minMorale) metrics.minMorale = ui.header.morale.value;

    const libCnt = eng.state.buildings.library || 0;
    if (!eng.state.techs.imperial_academy && libCnt > metrics.maxLibrariesBeforeAcademy) {
      metrics.maxLibrariesBeforeAcademy = libCnt;
    }
    if (libCnt > metrics.maxLibrariesTotal) metrics.maxLibrariesTotal = libCnt;

    // 处理抉择事件
    if (ui.activeEvent && ui.activeEvent.choices.length) {
      const picked = ui.activeEvent.choices.find(ch => !ch.cost) || ui.activeEvent.choices[0];
      eng.dispatch({ type: 'RESOLVE_EVENT', payload: { choiceId: picked.id } });
    }

    // 早期前 180 秒温和手动采集（模拟新手前 3 分钟点击）
    if (elapsed < 180) {
      const res = getResMap(ui);
      const kind = (res.stone && res.stone.stock < 45) ? 'stone'
        : ((res.lumber && res.lumber.stock < 55) ? 'lumber' : 'food');
      eng.dispatch({ type: 'MANUAL_GATHER', payload: { kind } });
      eng.dispatch({ type: 'MANUAL_GATHER', payload: { kind } });
    }

    // 优先研究可负担的科技
    const targetTech = pickTargetTech(ui);
    let researched = false;
    for (const t of ui.techs.available) {
      if (t.affordable && (!t.optionalWonder || ui.header.era >= t.era)) {
        const res = eng.dispatch({ type: 'RESEARCH', payload: { id: t.id } });
        if (res.ok) {
          researched = true;
          if (t.id === 'dawn_of_bronze' && metrics.era2Sec === null) metrics.era2Sec = Math.round(eng.state.totalPlaySec);
          if (t.id === 'dawn_of_iron' && metrics.era3Sec === null) metrics.era3Sec = Math.round(eng.state.totalPlaySec);
          if (t.id === 'dawn_of_steam') {
            metrics.steamDawnSec = Math.round(eng.state.totalPlaySec);
            metrics.completed = true;
          }
        }
      }
    }

    if (metrics.completed) break;

    const ui2 = researched ? eng.getUISnapshot() : ui;
    manageDoctrinesAndGov(ui2);
    managePreserve(ui2);
    manageJobs(ui2, targetTech);
    manageEconomyControls(ui2, targetTech);
    manageBuildingsAndCraft(ui2, targetTech);

    // 若已开探路队偶尔派一下
    if (ui2.unlockedSystems.scout && !eng.state.scout && (eng.state.jobs.soldier || 0) >= 2 && (elapsed % 60 === 0)) {
      eng.dispatch({ type: 'START_SCOUT', payload: { missionId: eng.state.techs.prospecting ? 'ore_survey' : 'hunt_furs' } });
    }
  }

  metrics.wondersBuilt = Object.assign({}, eng.state.wonders);
  metrics.unified = !!eng.state.unified;
  metrics.finalBuildings = Object.assign({}, eng.state.buildings);
  metrics.finalEra = eng.state.era;
  metrics.techsDone = Object.keys(eng.state.techs).length;
  metrics.t1Reward = SIM.prestige.estimateResetReward(eng.state, 'T1_CRITICAL');
  metrics.engine = eng;
  return metrics;
}

module.exports = { runBotPlaythrough };
