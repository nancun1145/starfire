#!/usr/bin/env node
/**
 * Experiment D1 · Isolated Sim Core V3 Exporter
 * Reads ONLY from isolated worktree /home/antigravity/worktrees/sim_v3 (dba16a53f2fee08301b48b70e4e9090eb637ff45).
 * Produces:
 *   - exp_visual_states_d/data/d1_samples.json        (browser-readable samples + snapshots + hashes + provenance)
 *   - exp_visual_states_d/data/d1_states_archive.json (full exportState() archives for replay/reload checks)
 *   - exp_visual_states_d/logs/d1_export.log
 */
'use strict';

const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const SIM_ROOT = '/home/antigravity/worktrees/sim_v3';
const OUT_DIR = '/home/antigravity/nancun1145/starfire/exp_visual_states_d';
const SIM = require(path.join(SIM_ROOT, 'js/sim/index'));
const D = SIM.data;

const SIM_COMMIT = 'dba16a53f2fee08301b48b70e4e9090eb637ff45';

function stableStringify(obj) {
  if (obj === null || typeof obj !== 'object') return JSON.stringify(obj);
  if (Array.isArray(obj)) return '[' + obj.map(stableStringify).join(',') + ']';
  const keys = Object.keys(obj).sort();
  return '{' + keys.map(k => JSON.stringify(k) + ':' + stableStringify(obj[k])).join(',') + '}';
}

function sha256Obj(obj) {
  return crypto.createHash('sha256').update(stableStringify(obj)).digest('hex');
}

function summarizeState(st) {
  const bNonZero = {};
  for (const [k, v] of Object.entries(st.buildings || {})) {
    if (v > 0) bNonZero[k] = v;
  }
  const keyTechIds = [
    'stone_tools', 'settlement', 'oral_tradition', 'farming', 'quarrying',
    'forestry_camp', 'pottery_kiln', 'barter_law', 'copper_mining', 'charcoal_kiln',
    'bronze_dawn', 'tin_prospecting', 'bronze_smelting', 'civic_classes', 'coinage_bank',
    'river_port', 'bronze_sawmill', 'deep_quarry', 'city_academy', 'townhouse_plan',
    'irrigation_canal', 'slag_cement', 'watermill_wheel', 'bronze_astronomy',
    'canal_toll_project', 'bronze_wonder_plan', 'iron_dawn', 'iron_wonder_plan',
    'stone_wonder_plan'
  ];
  const keyTechs = {};
  for (const tid of keyTechIds) {
    if (st.techs && st.techs[tid]) keyTechs[tid] = true;
  }
  return {
    era: st.era,
    simTime: Math.round((st.simTime || 0) * 100) / 100,
    pop: st.pop,
    origin: st.origin ? {
      speciesId: st.origin.speciesId,
      habitat: st.origin.habitat,
      planetSeed: st.origin.planetSeed
    } : null,
    buildings: bNonZero,
    techCount: Object.values(st.techs || {}).filter(Boolean).length,
    keyTechs,
    projects: st.projects || {},
    weatherIdx: st.weatherIdx,
    seasonIdx: st.seasonIdx,
    activeEvent: st.activeEvent ? st.activeEvent.id : null,
    activeContractsCount: Array.isArray(st.activeContracts) ? st.activeContracts.length : 0,
    availableContractsCount: Array.isArray(st.availableContracts) ? st.availableContracts.length : 0,
    noteOnTaskFieldInSnapshot: 'VisualSnapshot schema 3.0.0 does NOT include active dock cargo/shipment task state.'
  };
}

function captureEngineSample(eng, meta, archives) {
  const st = eng.exportState();
  const snap = eng.getVisualSnapshot();
  // Strip wall-clock savedAt from hash so reproducibility is deterministic
  const stForHash = Object.assign({}, st);
  delete stForHash.savedAt;
  const stateSha256 = sha256Obj(stForHash);
  const snapshotSha256 = sha256Obj(snap);
  archives[meta.id] = st;
  return {
    id: meta.id,
    title: meta.title,
    category: meta.category, // 'fresh_reachable' | 'engine_controlled' | 'handcrafted_stress'
    priorityTag: meta.priorityTag || null,
    group: meta.group || 'general',
    source: meta.source,
    preconditions: meta.preconditions,
    dispatchLog: meta.dispatchLog || [],
    reachabilityVerdict: meta.reachabilityVerdict || meta.category,
    simMeta: {
      simBranch: 'feat/sim-core-v3',
      simCommit: SIM_COMMIT,
      engineReleaseLabel: 'V3.2',
      snapshotSchemaVersion: snap.schemaVersion
    },
    stateSha256,
    snapshotSha256,
    stateSummary: summarizeState(st),
    snapshot: snap,
    notes: meta.notes || ''
  };
}

/**
 * Legitimate public-API-only job balancer (uses ONLY eng.dispatch({ type: 'set_job', ... })).
 */
function dispatchRebalanceJobs(eng, reserveForSurvey) {
  const s = eng.state;
  const comp = eng.getComputed();
  const caps = comp.popInfo.jobCaps;
  const pop = s.pop;
  if (pop <= 0) return;

  const surveyUsed = SIM.formulas.getSurveyCrewUsage(s).totalSurveyCrew;
  const extraReserve = Math.max(0, Math.min(Math.max(0, pop - surveyUsed - 2), Math.floor(reserveForSurvey || 0)));
  const availPop = Math.max(0, pop - surveyUsed - extraReserve);

  // Zero out jobs first through public dispatch
  for (const j of D.JOBS) {
    if ((s.jobs[j.id] || 0) > 0) {
      eng.dispatch({ type: 'set_job', jobId: j.id, count: 0 });
    }
  }
  let rem = availPop;
  const put = (id, wantAdd) => {
    const jdef = D.JOB_BY_ID[id];
    if (!jdef || (jdef.unlockTech && !s.techs[jdef.unlockTech])) return 0;
    const cur = s.jobs[id] || 0;
    const cap = eng.getComputed().popInfo.jobCaps[id] || 0;
    const room = Math.max(0, cap - cur);
    const n = Math.min(rem, room, Math.max(0, Math.floor(wantAdd)));
    if (n > 0) {
      const r = eng.dispatch({ type: 'set_job', jobId: id, count: cur + n });
      if (r.ok) rem -= n;
    }
    return n;
  };

  const foodNeed = Math.max(1, Math.ceil(pop * 0.26));
  put('farmer', foodNeed);
  if (s.techs.stone_tools && (s.res.stone || 0) < 40) {
    put('quarry', 1);
    put('lumberjack', 1);
  } else {
    put('lumberjack', 1);
    if (s.techs.stone_tools) put('quarry', 1);
  }
  put('smelter', Math.min(caps.smelter || 0, 1));
  put('scholar', Math.min(caps.scholar || 0, 1));
  if ((s.buildings.hearth_circle || 0) > 0 || (s.res.lumber || 0) >= 60) {
    put('artisan', Math.min(caps.artisan || 0, 1));
  }
  put('scholar', Math.min(caps.scholar || 0, Math.max(0, Math.floor(availPop * 0.22) - 1)));
  put('smelter', Math.min(caps.smelter || 0, Math.max(0, Math.floor(availPop * 0.14) - 1)));
  if ((s.buildings.hearth_circle || 0) > 0) {
    put('artisan', Math.min(caps.artisan || 0, Math.max(0, Math.floor(availPop * 0.14) - 1)));
  }
  put('banker', Math.min(caps.banker || 0, Math.max(1, Math.floor(availPop * 0.10))));
  put('merchant', Math.min(caps.merchant || 0, Math.max(1, Math.floor(availPop * 0.10))));
  put('miner', Math.min(caps.miner || 0, Math.max(1, Math.floor(availPop * 0.14))));
  const lumShare = Math.ceil(rem * 0.55);
  put('lumberjack', lumShare);
  put('quarry', rem);
  if (rem > 0) put('farmer', rem);

  // Food rescue strictly via dispatch
  let guard = 0;
  const needFoodRescue = () => ((eng.getComputed().rates.food || 0) < 0.2) && ((s.res.food || 0) < 60 || (eng.getComputed().rates.food || 0) < -0.6);
  while (needFoodRescue() && guard < 12) {
    guard++;
    const donors = ['artisan', 'merchant', 'banker', 'miner', 'quarry', 'lumberjack'];
    let moved = false;
    for (const d of donors) {
      if ((s.jobs[d] || 0) > 0 && (s.jobs.farmer || 0) < (eng.getComputed().popInfo.jobCaps.farmer || 0)) {
        eng.dispatch({ type: 'set_job', jobId: d, delta: -1 });
        eng.dispatch({ type: 'set_job', jobId: 'farmer', delta: 1 });
        moved = true;
        break;
      }
    }
    if (!moved) break;
  }
}

/**
 * Constrained legitimate Era 1-2 runner using ONLY public eng.dispatch() & eng.step().
 */
function runLegitPlaythrough(policy) {
  const eng = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens', planetSeed: 104729 });
  const stepDt = 2;
  const maxSec = policy.maxSec || 12000;
  const recentLog = [];
  let totalDispatches = 0;
  const act = (action) => {
    const res = eng.dispatch(action);
    if (res && res.ok) {
      totalDispatches++;
      if (['research', 'build', 'invest_project', 'market_trade', 'survey_explore'].includes(action.type)) {
        recentLog.push({ t: Math.round(eng.state.simTime), action, res });
        if (recentLog.length > 40) recentLog.shift();
      }
    }
    return res;
  };

  if (policy.onTick) policy.onTick(eng, 0, recentLog, totalDispatches, act);

  for (let elapsed = 0; elapsed < maxSec; elapsed += stepDt) {
    const s = eng.state;
    const comp = eng.getComputed();
    const ui = eng.getUISnapshot();

    if (elapsed < 120 || (policy.keepGathering && (s.res.lumber || 0) < 40)) {
      if ((s.res.lumber || 0) < 35) act({ type: 'gather', resId: 'lumber' });
      if ((s.res.stone || 0) < 30) act({ type: 'gather', resId: 'stone' });
      if ((s.res.food || 0) < 30) act({ type: 'gather', resId: 'food' });
    }
    if (s.activeEvent) {
      if (!act({ type: 'resolve_event', optionId: 'relief' }).ok) {
        act({ type: 'resolve_event', optionId: 'enforce' });
      }
    }

    // Survey
    let reserveForFarExp = 0;
    if (ui.survey.unlocked) {
      if (!ui.survey.nearTask && ui.survey.nearUndiscovered.length > 0) {
        const nearPriority = ['clay_shoal', 'fertile_river_valley', 'flint_outcrop'];
        const pickNear = ui.survey.nearUndiscovered.slice().sort((a, b) => {
          const ia = nearPriority.indexOf(a.id); const ib = nearPriority.indexOf(b.id);
          return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
        })[0];
        if (pickNear) act({ type: 'survey_explore', nodeId: pickNear.id });
      }
      if (!ui.survey.farTask && ui.survey.farUndiscovered.length > 0) {
        const farPriority = ['copper_vein', 'tin_placer', 'fossil_bed'];
        const pickFar = ui.survey.farUndiscovered.slice().sort((a, b) => {
          const ia = farPriority.indexOf(a.id); const ib = farPriority.indexOf(b.id);
          return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
        })[0];
        if (pickFar) {
          if (SIM.formulas.getUnemployedPop(s) >= pickFar.exploreCrew) {
            act({ type: 'survey_explore', nodeId: pickFar.id });
          } else if (s.pop >= pickFar.exploreCrew + 2) {
            reserveForFarExp = pickFar.exploreCrew;
          }
        }
      }
      const desiredNodes = s.era === 1
        ? ['clay_shoal', 'copper_vein', 'flint_outcrop', 'fertile_river_valley', 'alluvial_grove']
        : ['tin_placer', 'copper_vein', 'fossil_bed', 'clay_shoal', 'fertile_river_valley', 'flint_outcrop'];
      for (const want of desiredNodes) {
        const nodeUi = ui.survey.nodes.find(x => x.id === want);
        if (!nodeUi) continue;
        if (nodeUi.jumpAffordable) act({ type: 'upgrade_node', nodeId: want, targetLevel: nodeUi.jumpLevel });
        else if (nodeUi.upgradeAffordable) act({ type: 'upgrade_node', nodeId: want, targetLevel: nodeUi.nextLevel });
      }
      const coreJobsReserve = policy.lowPopMining ? (s.pop <= 3 ? 1 : 2) : (s.era === 1 ? 3 : 5);
      const rawMiningBudget = policy.lowPopMining
        ? (s.pop < 3 ? 0 : (s.pop < 5 ? 2 : (s.pop < 7 ? 3 : 4)))
        : (s.pop < 5 ? 0 : (s.pop < 8 ? 2 : (s.pop < 12 ? 4 : Math.min(12, Math.floor(s.pop * 0.28)))));
      const miningBudget = Math.max(0, Math.min(rawMiningBudget, s.pop - coreJobsReserve));
      const targetActive = [];
      let usedCrew = 0;
      for (const nid of desiredNodes) {
        const nd = D.SURVEY_NODE_BY_ID[nid];
        if (!nd || !s.discoveredNodes.includes(nid) || (s.nodeLevels[nid] || 0) < 1) continue;
        const need = nd.crewReq || 2;
        if (usedCrew + need <= miningBudget) { targetActive.push(nid); usedCrew += need; }
      }
      if (reserveForFarExp > 0 && SIM.formulas.getUnemployedPop(s) < reserveForFarExp && s.activeNodes.length > 0) {
        act({ type: 'toggle_node', nodeId: s.activeNodes[s.activeNodes.length - 1] });
      }
      for (const cur of s.activeNodes.slice()) {
        if (!targetActive.includes(cur)) act({ type: 'toggle_node', nodeId: cur });
      }
      if (reserveForFarExp === 0) {
        for (const want of targetActive) {
          if (!s.activeNodes.includes(want)) act({ type: 'toggle_node', nodeId: want });
        }
        const needMoreCrewForActive = targetActive.reduce((acc, nid) => {
          if (s.activeNodes.includes(nid)) return acc;
          return acc + ((D.SURVEY_NODE_BY_ID[nid] && D.SURVEY_NODE_BY_ID[nid].crewReq) || 2);
        }, 0);
        if (needMoreCrewForActive > 0 && s.pop >= 5) {
          reserveForFarExp = Math.min(needMoreCrewForActive, Math.max(2, Math.floor(s.pop * 0.30)));
        }
      }
    }

    // Ecology & Governance
    if (ui.ecology.unlocked) {
      const setProc = (sl, rt) => { if (s.processRoutes[sl] !== rt) act({ type: 'set_process_route', slotId: sl, routeId: rt }); };
      if (s.techs.slag_cement) setProc('masonry_proc', 'slag_cement_route');
      else if (s.techs.pottery_kiln) setProc('masonry_proc', 'kiln_brick');
      if (s.techs.irrigation_canal) setProc('agri_proc', 'intensive_terrace');
      else if (s.techs.pottery_kiln) setProc('agri_proc', 'ash_rotation');
      if (s.techs.retort_kiln) { setProc('charcoal_proc', 'retort_charcoal'); setProc('port_glass_proc', 'tar_waterproof'); }
    }
    if (ui.governance.unlocked) {
      if (s.techs.civic_classes && s.regime === 'tribal_council') act({ type: 'set_regime', regimeId: 'rational_republic' });
      for (const cid of ['open_debate', 'field_empiricism', 'guild_apprentices', 'standard_weights']) {
        if (s.equippedCharters.length >= ui.governance.maxCharterSlots) break;
        const ch = ui.governance.charters.find(x => x.id === cid);
        if (ch && !ch.equipped) act({ type: 'equip_charter', charterId: cid });
      }
      if (ui.governance.taxUnlocked) {
        const targetTax = (s.res.gold || 0) < (comp.caps.gold || 500) * 0.55 ? 18 : 12;
        if (s.taxRate !== targetTax) act({ type: 'set_tax', rate: targetTax });
      }
    }

    // Trade & market (critical for zero-industry run: buy charcoal / tin / copper when needed!)
    if (ui.trade.unlocked) {
      for (const ord of ui.trade.activeContracts) {
        if (ord.canDeliver) act({ type: 'deliver_contract', contractId: ord.id });
      }
      if (ui.trade.activeContracts.length < ui.trade.maxActiveContracts && ui.trade.availableContracts.length > 0) {
        const best = ui.trade.availableContracts.find(c => !D.CRAFT_RES_BY_ID[c.reqRes] || (s.res[c.reqRes] || 0) >= c.reqAmt * 0.5) || ui.trade.availableContracts[0];
        if (best) act({ type: 'accept_contract', contractId: best.id });
      }
      for (const rid of ['lumber', 'stone', 'food']) {
        const cap = comp.caps[rid] || 0;
        if (cap > 0 && (s.res[rid] || 0) > cap * 0.85 && (s.res.gold || 0) < (comp.caps.gold || 500) * 0.90) {
          act({ type: 'market_trade', side: 'sell', resId: rid, amount: 40 });
        }
      }
      if (policy.buyCharcoalAndOres) {
        if (s.techs.charcoal_kiln && (s.res.charcoal || 0) < 120 && (s.res.gold || 0) > 80) {
          act({ type: 'market_trade', side: 'buy', resId: 'charcoal', amount: 25 });
        }
        if (s.techs.tin_prospecting && (s.res.tin || 0) < 80 && (s.res.gold || 0) > 100) {
          act({ type: 'market_trade', side: 'buy', resId: 'tin', amount: 20 });
        }
        if (s.techs.copper_mining && (s.res.copper || 0) < 160 && (s.res.gold || 0) > 100) {
          act({ type: 'market_trade', side: 'buy', resId: 'copper', amount: 25 });
        }
        if (s.techs.pottery_kiln && (s.res.clay || 0) < 60 && (s.res.gold || 0) > 80) {
          act({ type: 'market_trade', side: 'buy', resId: 'clay', amount: 25 });
        }
      }
      if (ui.trade.corridorsUnlocked) {
        for (const p of ui.trade.polities) {
          for (const op of p.outposts) {
            if (!op.built && op.affordable) act({ type: 'build_outpost', polityId: p.id, outpostId: op.id });
          }
        }
      }
    }

    // Specimens
    for (const tk of ui.techsAvailable) {
      if (tk.canBreakthrough && tk.cost.knowledge && tk.cost.knowledge > comp.caps.knowledge * 0.80) {
        act({ type: 'specimen_breakthrough', techId: tk.id });
      }
    }
    for (const sp of ui.specimens) {
      if (sp.canArchive && sp.amount >= 2) act({ type: 'specimen_archive', domain: sp.id });
    }

    // Tech research (respecting policy.forbidTechs)
    for (const tk of ui.techsAvailable) {
      if (policy.forbidTechs && policy.forbidTechs.includes(tk.id)) continue;
      if (tk.id === 'iron_dawn' && !policy.allowEra3) continue;
      if (tk.affordable) act({ type: 'research', techId: tk.id });
    }

    // Manual craft
    const craftTargets = [
      ['tools', (s.buildings.hearth_circle || 0) === 0 ? 2 : 14],
      ['fabric', 18],
      ['pottery_brick', 60],
      ['bronze', 65],
      ['resin_goods', 35]
    ];
    for (const [cid, want] of craftTargets) {
      if (D.CRAFT_RES_BY_ID[cid].unlockTech && !s.techs[D.CRAFT_RES_BY_ID[cid].unlockTech]) continue;
      if (cid === 'tools' && (s.buildings.hearth_circle || 0) === 0 && (s.res.stone || 0) < 38) continue;
      if ((s.res[cid] || 0) < want) act({ type: 'craft', craftId: cid, amount: 5 });
    }

    // Warehouse sliders
    const capBlockedRes = new Set();
    for (const tk of ui.techsAvailable) {
      for (const [r, v] of Object.entries(tk.cost || {})) {
        if (D.BASE_RES_BY_ID[r] && D.BASE_RES_BY_ID[r].storageType === 'bulk' && v > (comp.caps[r] || 0)) {
          capBlockedRes.add(r);
        }
      }
    }
    if (ui.storagePool.unlocked) {
      for (const r of ui.resources) {
        if (r.storageType !== 'bulk') continue;
        const wantW = capBlockedRes.has(r.id) ? 9 : (r.id === 'food' && (s.buildings.cellar || 0) >= 2 ? 1 : (r.isWaste ? 1 : 2));
        if (r.allocWeight !== wantW) act({ type: 'set_warehouse_alloc', resId: r.id, weight: wantW });
      }
    }

    // Build logic with policy constraints
    const nextKnowGoal = ui.techsAvailable.reduce((m, tk) => (tk.cost.knowledge ? Math.min(m, tk.cost.knowledge) : m), Infinity);
    const needKnowCap = isFinite(nextKnowGoal) && nextKnowGoal > (comp.caps.knowledge || 0) * 0.94;
    const needGoldCap = ui.techsAvailable.some(tk => tk.cost.gold && tk.cost.gold > (comp.caps.gold || 0) * 0.94);
    const needPop = s.pop >= comp.popInfo.popCap;

    const buildPriorities = [];
    if (policy.preferBuildings) buildPriorities.push(...policy.preferBuildings);
    for (const must1 of ['hearth_circle', 'hunting_camp', 'farm', 'quarry_pit', 'lumber_camp', 'workshop', 'kiln', 'archive', 'barter_post', 'metal_mine', 'bronze_smelter', 'treasury_bank', 'harbor_wharf', 'academy', 'luxury_atelier', 'amphitheatre', 'observatory', 'watermill', 'forest_nursery', 'irrigation', 'sawmill', 'stone_works']) {
      if ((s.buildings[must1] || 0) === 0) buildPriorities.push(must1);
    }
    if (needKnowCap) buildPriorities.push('observatory', 'academy', 'archive', 'hearth_circle');
    if (needGoldCap) {
      buildPriorities.push('treasury_bank', 'townhouse', 'harbor_wharf', 'amphitheatre', 'barter_post');
      if (s.techs.canal_toll_project && !policy.skipInfra) act({ type: 'invest_project', projectId: 'proj_canal_toll', pct: 25 });
    }
    if (capBlockedRes.size > 0 || comp.storagePool.usedVol > comp.storagePool.totalBulkVol * 0.78) {
      buildPriorities.push('timber_storehouse', 'amphora_depot');
    }
    if ((s.res.food || 0) > (comp.caps.food || 160) * 0.88 && (s.buildings.cellar || 0) < 3) buildPriorities.push('cellar');
    if (needPop) buildPriorities.push('townhouse', 'longhouse', 'hut');

    const softCaps = Object.assign({
      hut: 5, longhouse: 5, townhouse: 6, cellar: 4, amphora_depot: 5, timber_storehouse: 6,
      lumber_camp: 4, quarry_pit: 4, hearth_circle: 4, barter_post: 3,
      farm: 5, hunting_camp: 3, pasture: 3, irrigation: 3, forest_nursery: 3, watermill: 3,
      sawmill: 4, stone_works: 4, metal_mine: 5, workshop: 4, kiln: 3, bronze_smelter: 4,
      luxury_atelier: 3, archive: 10, academy: 6, observatory: 5,
      treasury_bank: 6, harbor_wharf: 3, amphitheatre: 3, garrison: 2
    }, policy.softCaps || {});

    buildPriorities.push(
      'hearth_circle', 'academy', 'observatory', 'archive',
      'farm', 'hunting_camp', 'pasture', 'sawmill', 'stone_works', 'metal_mine',
      'workshop', 'kiln', 'bronze_smelter', 'watermill',
      'treasury_bank', 'harbor_wharf', 'amphitheatre', 'luxury_atelier',
      'forest_nursery', 'irrigation', 'lumber_camp', 'quarry_pit', 'cellar',
      'amphora_depot', 'timber_storehouse', 'barter_post', 'hut', 'longhouse', 'townhouse'
    );

    let builtThisTick = 0;
    const seenB = new Set();
    for (const bid of buildPriorities) {
      if (builtThisTick >= 2 || seenB.has(bid)) continue;
      seenB.add(bid);
      if (policy.canBuild && !policy.canBuild(s, bid)) continue;
      const bObj = ui.buildings.find(x => x.id === bid);
      if (!bObj || !bObj.affordable) continue;
      const capLim = (needKnowCap && ['archive', 'academy', 'observatory'].includes(bid))
        ? (softCaps[bid] || 6) + 5
        : (softCaps[bid] || 5);
      if (bObj.count >= capLim) continue;
      if (act({ type: 'build', buildingId: bid }).ok) builtThisTick++;
    }

    // Wonder investment
    if (policy.investWonder) {
      const pr = ui.projects.find(p => p.id === 'wonder_bronze');
      if (pr && !pr.maxed && policy.investWonder(s, pr)) {
        if (pr.affordable25) act({ type: 'invest_project', projectId: 'wonder_bronze', pct: 25 });
        else if (pr.affordable10) act({ type: 'invest_project', projectId: 'wonder_bronze', pct: 10 });
        else if (pr.affordable1) act({ type: 'invest_project', projectId: 'wonder_bronze', pct: 1 });
      }
    }

    dispatchRebalanceJobs(eng, reserveForFarExp);

    if (policy.onTick && policy.onTick(eng, elapsed, recentLog, totalDispatches, act) === 'STOP') {
      break;
    }

    eng.step(stepDt);
  }
  return { eng, totalDispatches, recentLog };
}

/**
 * Helper to construct a controlled engine sample via importState() + dispatch().
 * Always freezes non-comparison variables (simTime=100, weatherIdx=0 sunny, seasonIdx=0 spring, rngState=12345).
 */
function makeControlledEngine(preset) {
  const baseEng = SIM.createEngine({
    skipEvolution: true,
    speciesId: preset.speciesId || 'homo_sapiens',
    habitat: preset.habitat,
    planetSeed: 104729
  });
  const st = baseEng.exportState();
  st.era = preset.era !== undefined ? preset.era : 2;
  st.simTime = preset.simTime !== undefined ? preset.simTime : 100; // dayProgress = 100%30/30 = 0.3333
  st.weatherIdx = preset.weatherIdx !== undefined ? preset.weatherIdx : 0; // sunny
  st.seasonIdx = preset.seasonIdx !== undefined ? preset.seasonIdx : 0;   // spring
  st.rngState = 12345;
  st.pop = preset.pop !== undefined ? preset.pop : 18;
  st.techs = Object.assign({}, preset.techs || {});
  st.buildings = Object.assign({}, preset.buildings || {});
  st.discoveredNodes = preset.discoveredNodes || ['flint_outcrop', 'clay_shoal', 'fertile_river_valley', 'copper_vein', 'tin_placer', 'fossil_bed'];
  if (preset.projects) {
    for (const [k, v] of Object.entries(preset.projects)) {
      st.projects[k] = Object.assign({ rank: 0, pct: 0 }, v);
    }
  }
  // Abundant resources for controlled dispatch actions
  const richRes = Object.assign({
    food: 5000, lumber: 5000, stone: 5000, furs: 1000, clay: 1000,
    copper: 2000, tin: 1000, charcoal: 2000, tools: 500, fabric: 500,
    pottery_brick: 1000, bronze: 1000, resin_goods: 500, gold: 20000,
    knowledge: 10000, iron_ore: 2000, iron: 500, steel: 500, glass: 300, coal: 2000, silica: 500
  }, preset.res || {});
  st.res = Object.assign(st.res, richRes);

  const eng = SIM.createEngine({ skipEvolution: true, speciesId: preset.speciesId || 'homo_sapiens', habitat: preset.habitat });
  const impRes = eng.importState(st);
  if (!impRes.ok) throw new Error('importState failed: ' + JSON.stringify(impRes));
  const dispatchLog = [{ action: 'importState(controlled_preset)', res: impRes }];

  for (const act of (preset.actions || [])) {
    const r = eng.dispatch(act);
    dispatchLog.push({ action: act, res: r });
    if (!r.ok && !preset.allowFailedAction) {
      throw new Error(`Controlled dispatch failed for ${JSON.stringify(act)}: ${JSON.stringify(r)}`);
    }
  }
  return { eng, dispatchLog };
}

const ALL_BRONZE_TECHS = {
  stone_tools: true, settlement: true, oral_tradition: true, hunting_craft: true, farming: true,
  quarrying: true, forestry_camp: true, weaving_craft: true, pottery_kiln: true, tribal_customs: true,
  timber_frame: true, amphora_storage: true, pasture_taming: true, clay_archive: true, barter_law: true,
  garrison_drill: true, copper_mining: true, quarry_sifting: true, stone_wonder_plan: true, charcoal_kiln: true,
  bronze_dawn: true, tin_prospecting: true, bronze_smelting: true, civic_classes: true, coinage_bank: true,
  river_port: true, bronze_sawmill: true, deep_quarry: true, city_academy: true, townhouse_plan: true,
  retort_kiln: true, irrigation_canal: true, slag_cement: true, atelier_guild: true, civic_theatre: true,
  watermill_wheel: true, civic_notes: true, bronze_astronomy: true, canal_toll_project: true, bronze_wonder_plan: true
};

const CENTER_S2_BUILDINGS = { hut: 2, longhouse: 2, hearth_circle: 1, archive: 2, amphora_depot: 1 }; // homes=4, civic=3, built=8
const CENTER_S1_BUILDINGS = { hut: 2, hearth_circle: 1 }; // homes=2, civic=1, built=3
const RIVER_S2_WHARF_BUILDINGS = { barter_post: 3, harbor_wharf: 1 }; // rivBuilt=4, harbor_wharf=1
const RIVER_S2_WATERMILL_BUILDINGS = { barter_post: 3, watermill: 1 }; // rivBuilt=4, watermill=1, harbor_wharf=0
const INDUSTRY_S2_SMELTER_BUILDINGS = { lumber_camp: 2, workshop: 1, kiln: 1, bronze_smelter: 1 }; // indBuilt=5, workshop>=1, kiln+smelter>=1
const FARM_S2_BUILDINGS = { farm: 4, irrigation: 1 };
const QUARRY_S2_BUILDINGS = { quarry_pit: 3, metal_mine: 1 };

function main() {
  const samples = [];
  const archives = {};
  const logLines = [];
  const log = (msg) => { console.log(msg); logLines.push(msg); };

  log('=== D1 Exporter Started ===');
  log(`Sim worktree: ${SIM_ROOT} @ ${SIM_COMMIT}`);

  // =========================================================================
  // PART 1: FRESH REACHABLE PLAYTHROUGHS (100% legit dispatch() + step() from Day 0)
  // =========================================================================
  log('\n--- Running Playthrough 1: Standard Bronze Progression ---');
  const p1Hits = {};
  const p1Run = runLegitPlaythrough({
    maxSec: 12000,
    canBuild: (s, bid) => {
      if (bid === 'barter_post' && !p1Hits.barterLawOnly) return false;
      if (['workshop', 'kiln'].includes(bid) && !p1Hits.lumberOnly) return false;
      return true;
    },
    investWonder: (s, pr) => {
      if (!p1Hits.harborNoWonder) return false;
      return true;
    },
    onTick: (eng, elapsed, recentLog, totalDispatches, act) => {
      const s = eng.state;
      const snap = eng.getVisualSnapshot();
      if (!p1Hits.day0) {
        p1Hits.day0 = true;
        samples.push(captureEngineSample(eng, {
          id: 'F01_fresh_era1_day0',
          title: '开局初始荒野 (Era 1 · 全 S0)',
          category: 'fresh_reachable',
          group: 'fresh_core',
          source: 'createEngine({ skipEvolution: true, speciesId: "homo_sapiens" }) @ t=0s',
          preconditions: '无任何前置注入；新档第 0 秒',
          dispatchLog: [],
          notes: '所有 9 个区域均 S0；center 与 industry 初始解锁但建筑数为 0。'
        }, archives));
      }
      if (!p1Hits.lumberOnly && (s.buildings.lumber_camp || 0) >= 1 && (s.buildings.kiln || 0) === 0 && (s.buildings.workshop || 0) === 0 && (s.buildings.bronze_smelter || 0) === 0) {
        p1Hits.lumberOnly = true;
        samples.push(captureEngineSample(eng, {
          id: 'F02_fresh_era1_lumber_only',
          title: '真实开局：仅有伐木林营 (industry S1 · 无窑无炉)',
          category: 'fresh_reachable',
          group: 'fresh_core',
          source: `Legit playthrough #1 @ simTime=${Math.round(s.simTime)}s (${totalDispatches} dispatches)`,
          preconditions: '从开局纯合法动作推进至 forestry_camp 并建造首座 lumber_camp；kiln=0, workshop=0, bronze_smelter=0',
          dispatchLog: recentLog.slice(-8),
          notes: '证明仅建 1 座伐木林营即令 zoneStages.industry=1，但不存在任何冶铜窑炉。'
        }, archives));
      }
      if (!p1Hits.barterLawOnly && s.techs.barter_law && (s.buildings.barter_post || 0) === 0) {
        p1Hits.barterLawOnly = true;
        samples.push(captureEngineSample(eng, {
          id: 'F03_fresh_era1_barter_law_no_facility',
          title: '真实开局：已研 barter_law 但河港无设施 (river 解锁 · S0)',
          category: 'fresh_reachable',
          group: 'fresh_core',
          source: `Legit playthrough #1 @ simTime=${Math.round(s.simTime)}s (${totalDispatches} dispatches)`,
          preconditions: '从开局合法研发 barter_law，尚未建造任何河港设施',
          dispatchLog: recentLog.slice(-8),
          notes: 'river 在 unlockedZones 中但 zoneStages.river===0，与未解锁河港同为 S0 但交互资格不同。'
        }, archives));
      }
      if (!p1Hits.firstBarter && p1Hits.barterLawOnly && (s.buildings.barter_post || 0) === 1 && (s.buildings.harbor_wharf || 0) === 0 && (s.buildings.watermill || 0) === 0) {
        p1Hits.firstBarter = true;
        samples.push(captureEngineSample(eng, {
          id: 'F04_fresh_era1_first_barter_post',
          title: '真实开局：首座易物商栈 (river S1 · 无货港)',
          category: 'fresh_reachable',
          group: 'fresh_core',
          source: `Legit playthrough #1 @ simTime=${Math.round(s.simTime)}s (${totalDispatches} dispatches)`,
          preconditions: '在 F03 基础上合法 build(barter_post)',
          dispatchLog: recentLog.slice(-6),
          notes: '仅 1 座易物商栈触发 river S1（浅滩渔渡木栈与木筏），无货港与石拱桥。'
        }, archives));
      }
      if (!p1Hits.harborNoWonder && s.era === 2 && snap.zoneStages.center === 2 && snap.zoneStages.river === 2 && (s.buildings.harbor_wharf || 0) >= 1 && snap.zoneStages.wonder_bronze === 0) {
        p1Hits.harborNoWonder = true;
        samples.push(captureEngineSample(eng, {
          id: 'F05_fresh_era2_bronze_harbor_no_wonder',
          title: '★优先对照 1：有河港、没有奇观 (真实开局可达)',
          category: 'fresh_reachable',
          priorityTag: 'PRIORITY_1_HARBOR_NO_WONDER',
          group: 'priority_headline',
          source: `Legit playthrough #1 @ simTime=${Math.round(s.simTime)}s (${totalDispatches} dispatches)`,
          preconditions: '从 Day 0 纯合法游玩进入 Era 2 青铜时代，建成 center S2 与含 harbor_wharf 的 river S2，未投入 wonder_bronze',
          dispatchLog: recentLog.slice(-10),
          notes: '核心对照 1：L2 与 L3 均不得出现青铜太阳阶梯塔金顶及奇观火光。'
        }, archives));
      }
      if (!p1Hits.wonder25 && p1Hits.harborNoWonder && snap.zoneStages.wonder_bronze === 1 && snap.wonderStages.bronze >= 1) {
        p1Hits.wonder25 = true;
        samples.push(captureEngineSample(eng, {
          id: 'F07_fresh_era2_wonder_25pct',
          title: '★优先对照 3：奇观施工中 (真实开局可达 · S1)',
          category: 'fresh_reachable',
          priorityTag: 'PRIORITY_3_WONDER_IN_PROGRESS',
          group: 'priority_headline',
          source: `Legit playthrough #1 @ simTime=${Math.round(s.simTime)}s (${totalDispatches} dispatches)`,
          preconditions: '在 F05 基础上合法研发 bronze_wonder_plan 并分期投入 wonder_bronze（未完工）',
          dispatchLog: recentLog.slice(-8),
          notes: '核心对照 3：L2 应仅显示太阳塔基建脚手架（zone_wonder_bronze_s1），绝不显示成品金顶与光芒。'
        }, archives));
      }
      if (!p1Hits.wonderDone && p1Hits.wonder25 && snap.zoneStages.wonder_bronze === 2 && snap.wonderStages.bronze === 4) {
        p1Hits.wonderDone = true;
        samples.push(captureEngineSample(eng, {
          id: 'F08_fresh_era2_wonder_complete',
          title: '真实开局：青铜奇观落成 (rank=1, pct=0 · S2)',
          category: 'fresh_reachable',
          group: 'fresh_core',
          source: `Legit playthrough #1 @ simTime=${Math.round(s.simTime)}s (${totalDispatches} dispatches)`,
          preconditions: '继续分期投入至 100%，引擎执行 rank+=1, pct=0',
          dispatchLog: recentLog.slice(-8),
          notes: '验证 rank=1, pct=0 后 wonderStages.bronze=4 且 zoneStages.wonder_bronze=2。'
        }, archives));
        return 'STOP';
      }
    }
  });
  log('Playthrough 1 hits: ' + JSON.stringify(p1Hits));

  // Playthrough 2: Watermill makes river S2 WITHOUT harbor_wharf
  log('\n--- Running Playthrough 2: Watermill River S2 without Harbor Wharf ---');
  const p2Hits = {};
  runLegitPlaythrough({
    maxSec: 12000,
    preferBuildings: ['barter_post', 'watermill'],
    canBuild: (s, bid) => bid !== 'harbor_wharf',
    onTick: (eng, elapsed, recentLog, totalDispatches) => {
      const s = eng.state;
      const snap = eng.getVisualSnapshot();
      if (!p2Hits.watermillS2 && s.era === 2 && snap.zoneStages.river === 2 && (s.buildings.watermill || 0) >= 1 && (s.buildings.harbor_wharf || 0) === 0 && snap.zoneStages.center === 2) {
        p2Hits.watermillS2 = true;
        samples.push(captureEngineSample(eng, {
          id: 'F06_fresh_era2_watermill_s2_no_wharf',
          title: '★优先对照 2：水磨让河港区成型、没有货港 (真实开局可达)',
          category: 'fresh_reachable',
          priorityTag: 'PRIORITY_2_WATERMILL_NO_WHARF',
          group: 'priority_headline',
          source: `Legit playthrough #2 @ simTime=${Math.round(s.simTime)}s (${totalDispatches} dispatches)`,
          preconditions: '从 Day 0 纯合法游玩进入 Era 2，研发 watermill_wheel，建成 3 易物商栈 + 1 水车磨坊，全程未建 harbor_wharf',
          dispatchLog: recentLog.slice(-10),
          notes: '核心对照 2：zoneStages.river===2 但 buildingTiers.harbor_wharf 缺失且 zoneEraStyle.river===1！不得展示货港专属装船任务或强行进货港满建 L3。'
        }, archives));
        return 'STOP';
      }
    }
  });
  log('Playthrough 2 hits: ' + JSON.stringify(p2Hits));

  // Playthrough 3: Tall-Center S1 + Wonder S1 & S2 (proves center=1 x wonder=1/2 IS genuinely reachable!)
  log('\n--- Running Playthrough 3: Center S1 + Wonder S1/S2 Reachability Proof ---');
  const p3Hits = {};
  runLegitPlaythrough({
    maxSec: 16000,
    buyCharcoalAndOres: true,
    canBuild: (s, bid) => {
      const homes = (s.buildings.hut || 0) + (s.buildings.longhouse || 0) + (s.buildings.townhouse || 0) + (s.buildings.tenement || 0);
      // Keep total homes <= 3 so center NEVER reaches S2 (requires homes >= 4)!
      // Proven reachable from Day 0 in ~9308s with pop=5 (3 huts), reaching wonder_bronze S1 and S2!
      if (['hut', 'longhouse', 'townhouse', 'tenement'].includes(bid) && homes >= 3) return false;
      return true;
    },
    investWonder: () => true,
    onTick: (eng, elapsed, recentLog, totalDispatches) => {
      const s = eng.state;
      const snap = eng.getVisualSnapshot();
      if (!p3Hits.c1w1 && snap.zoneStages.center === 1 && snap.zoneStages.wonder_bronze === 1) {
        p3Hits.c1w1 = true;
        samples.push(captureEngineSample(eng, {
          id: 'F09_fresh_center_s1_wonder_s1',
          title: '真实开局可达证明：center S1 + wonder_bronze S1',
          category: 'fresh_reachable',
          group: 'reachability_proof',
          source: `Legit playthrough #3 @ simTime=${Math.round(s.simTime)}s (${totalDispatches} dispatches)`,
          preconditions: '限制住宅总数 homes<=3（1 窝棚 + 2 联排宅），依靠书院/档案馆/观象台合法研发 bronze_wonder_plan 并投建奇观',
          dispatchLog: recentLog.slice(-10),
          notes: '实证打破旧代码假设！V3 真实规则下无需 center S2 即可合法开工青铜奇观，暴露 stages_manifest requiresStage:2 冲突。'
        }, archives));
      }
      if (!p3Hits.c1w2 && snap.zoneStages.center === 1 && snap.zoneStages.wonder_bronze === 2) {
        p3Hits.c1w2 = true;
        samples.push(captureEngineSample(eng, {
          id: 'F10_fresh_center_s1_wonder_s2',
          title: '真实开局可达证明：center S1 + wonder_bronze S2',
          category: 'fresh_reachable',
          group: 'reachability_proof',
          source: `Legit playthrough #3 @ simTime=${Math.round(s.simTime)}s (${totalDispatches} dispatches)`,
          preconditions: '在 F09 基础上继续合法投入至奇观落成（homes 仍 <= 3）',
          dispatchLog: recentLog.slice(-10),
          notes: '证明 center S1 + wonder S2 在 V3 规则下完全从开局可达！旧逻辑强制补 center S2 或清奇观均违背真实状态。'
        }, archives));
        return 'STOP';
      }
    }
  });
  log('Playthrough 3 hits: ' + JSON.stringify(p3Hits));

  // Playthrough 4: Zero-Industry + River S1 & S2 (proves industry=0 x river=1/2 IS genuinely reachable!)
  log('\n--- Running Playthrough 4: Zero-Industry + River S1/S2 Reachability Proof ---');
  const p4Hits = {};
  const IND_BLDS = ['lumber_camp', 'sawmill', 'workshop', 'kiln', 'bronze_smelter', 'blast_furnace', 'glass_works', 'steam_engine'];
  runLegitPlaythrough({
    maxSec: 18000,
    buyCharcoalAndOres: true,
    preferBuildings: ['barter_post', 'harbor_wharf'],
    canBuild: (s, bid) => !IND_BLDS.includes(bid),
    onTick: (eng, elapsed, recentLog, totalDispatches) => {
      const s = eng.state;
      const snap = eng.getVisualSnapshot();
      if (!p4Hits.i0r1 && snap.zoneStages.industry === 0 && snap.zoneStages.river === 1) {
        p4Hits.i0r1 = true;
        samples.push(captureEngineSample(eng, {
          id: 'F11_fresh_industry_s0_river_s1',
          title: '真实开局可达证明：industry S0 + river S1',
          category: 'fresh_reachable',
          group: 'reachability_proof',
          source: `Legit playthrough #4 @ simTime=${Math.round(s.simTime)}s (${totalDispatches} dispatches)`,
          preconditions: '全程 0 座工业区建筑，靠黏土滩勘探 + 手工精制陶砖解锁 barter_law 并建易物商栈',
          dispatchLog: recentLog.slice(-10),
          notes: '证明零工业建筑下河港 S1 可达。'
        }, archives));
      }
      if (!p4Hits.i0r2 && s.era === 2 && snap.zoneStages.industry === 0 && snap.zoneStages.river === 2 && (s.buildings.harbor_wharf || 0) >= 1) {
        p4Hits.i0r2 = true;
        samples.push(captureEngineSample(eng, {
          id: 'F12_fresh_industry_s0_river_s2',
          title: '真实开局可达证明：industry S0 + river S2 (有货港、零铸炉)',
          category: 'fresh_reachable',
          group: 'reachability_proof',
          source: `Legit playthrough #4 @ simTime=${Math.round(s.simTime)}s (${totalDispatches} dispatches)`,
          preconditions: '全程 0 座工业区建筑，解锁市场后采购木炭与矿石、手工精制青铜，合法建成 3 易物商栈 + 1 河海货港',
          dispatchLog: recentLog.slice(-10),
          notes: '实证 V3 规则下「河港 S2 成型但工业区完全未建 (S0)」从开局完全可达！因此 L3 画面若烘入左岸铸炉即属于真实可达状态的剧透泄露。'
        }, archives));
        return 'STOP';
      }
    }
  });
  log('Playthrough 4 hits: ' + JSON.stringify(p4Hits));

  // Playthrough 5: Industry S2 before River S1, and Industry S1 + River S2
  log('\n--- Running Playthrough 5: Industry S2 + River S0/S1 & Industry S1 + River S2 ---');
  const p5Hits = {};
  runLegitPlaythrough({
    maxSec: 12000,
    preferBuildings: ['lumber_camp', 'workshop', 'kiln'],
    canBuild: (s, bid) => {
      if (bid === 'barter_post' && !p5Hits.i2r0) return false;
      return true;
    },
    onTick: (eng, elapsed, recentLog, totalDispatches) => {
      const s = eng.state;
      const snap = eng.getVisualSnapshot();
      if (!p5Hits.i2r0 && snap.zoneStages.industry === 2 && snap.zoneStages.river === 0) {
        p5Hits.i2r0 = true;
        samples.push(captureEngineSample(eng, {
          id: 'F13_fresh_industry_s2_river_s0',
          title: '真实开局可达证明：industry S2 + river S0',
          category: 'fresh_reachable',
          group: 'reachability_proof',
          source: `Legit playthrough #5 @ simTime=${Math.round(s.simTime)}s (${totalDispatches} dispatches)`,
          preconditions: '先建成工坊+窑炉+伐木营达 industry S2，此时 river 仍 S0',
          dispatchLog: recentLog.slice(-8),
          notes: '证明 industry S2 + river S0 从开局可达。'
        }, archives));
      }
      if (!p5Hits.i2r1 && p5Hits.i2r0 && snap.zoneStages.industry === 2 && snap.zoneStages.river === 1) {
        p5Hits.i2r1 = true;
        samples.push(captureEngineSample(eng, {
          id: 'F14_fresh_industry_s2_river_s1',
          title: '真实开局可达证明：industry S2 + river S1',
          category: 'fresh_reachable',
          group: 'reachability_proof',
          source: `Legit playthrough #5 @ simTime=${Math.round(s.simTime)}s (${totalDispatches} dispatches)`,
          preconditions: '在 F13 基础上建成首座易物商栈',
          dispatchLog: recentLog.slice(-6),
          notes: '证明 industry S2 + river S1 从开局可达。'
        }, archives));
        return 'STOP';
      }
    }
  });
  // Playthrough 6: Industry S1 (only 1 lumber_camp!) + River S2
  const p6Hits = {};
  runLegitPlaythrough({
    maxSec: 18000,
    buyCharcoalAndOres: true,
    preferBuildings: ['lumber_camp', 'barter_post', 'harbor_wharf'],
    canBuild: (s, bid) => {
      if (IND_BLDS.includes(bid)) {
        if (bid === 'lumber_camp' && (s.buildings.lumber_camp || 0) === 0) return true;
        return false; // keep exactly 1 lumber_camp!
      }
      return true;
    },
    onTick: (eng, elapsed, recentLog, totalDispatches) => {
      const s = eng.state;
      const snap = eng.getVisualSnapshot();
      if (!p6Hits.i1r1 && snap.zoneStages.industry === 1 && snap.zoneStages.river === 1) {
        p6Hits.i1r1 = true;
        samples.push(captureEngineSample(eng, {
          id: 'F15_fresh_industry_s1_river_s1',
          title: '真实开局可达证明：industry S1 (仅1伐木营) + river S1',
          category: 'fresh_reachable',
          group: 'reachability_proof',
          source: `Legit playthrough #6 @ simTime=${Math.round(s.simTime)}s (${totalDispatches} dispatches)`,
          preconditions: '仅建 1 座 lumber_camp（无窑无炉），合法建 1 座 barter_post',
          dispatchLog: recentLog.slice(-8),
          notes: '证明 industry S1 + river S1 从开局可达。'
        }, archives));
      }
      if (!p6Hits.i1r2 && s.era === 2 && snap.zoneStages.industry === 1 && snap.zoneStages.river === 2 && (s.buildings.harbor_wharf || 0) >= 1) {
        p6Hits.i1r2 = true;
        samples.push(captureEngineSample(eng, {
          id: 'F16_fresh_industry_s1_lumber_only_river_s2',
          title: '真实开局可达证明：industry S1 (仅1伐木营) + river S2',
          category: 'fresh_reachable',
          group: 'reachability_proof',
          source: `Legit playthrough #6 @ simTime=${Math.round(s.simTime)}s (${totalDispatches} dispatches)`,
          preconditions: '仅保留 1 座 lumber_camp（0 窑炉、0 铸炉），依靠市场采炭+手搓青铜建成 3 易物商栈 + 1 河海货港',
          dispatchLog: recentLog.slice(-10),
          notes: '实证「河港 S2 + 工业区仅有伐木林营」从开局可达！检查 S1 土窑冶营与 L3 铸炉是否提前泄露火光/炉群。'
        }, archives));
        return 'STOP';
      }
    }
  });
  log('Playthrough 5 & 6 hits: ' + JSON.stringify({ p5Hits, p6Hits }));

  // =========================================================================
  // PART 2: ENGINE-CONTROLLED SAMPLES (importState + dispatch, frozen camera/time)
  // =========================================================================
  log('\n--- Generating Engine-Controlled Samples (D1 Counterexamples + D2 Matrices + Order Invariance) ---');

  // C01: River locked S0
  {
    const { eng, dispatchLog } = makeControlledEngine({
      era: 2,
      techs: { stone_tools: true, settlement: true, oral_tradition: true, bronze_dawn: true },
      buildings: Object.assign({}, CENTER_S1_BUILDINGS)
    });
    samples.push(captureEngineSample(eng, {
      id: 'C01_river_locked_s0',
      title: '反例：未解锁河港 (barter_law=false · S0 不可交互)',
      category: 'engine_controlled',
      group: 'counterexample_river',
      source: 'importState() 引擎计算受控样本 (Era 2, barter_law=false)',
      preconditions: 'era=2, barter_law 未研发, 河港 0 建筑',
      dispatchLog,
      notes: 'unlockedZones 不含 river，zoneStages.river=0。交互资格=禁止，不得允许进入 L3 或显示河港建筑名。'
    }, archives));
  }

  // C02: barter_law researched, 0 river buildings -> S0 but unlocked!
  {
    const { eng, dispatchLog } = makeControlledEngine({
      era: 2,
      techs: { stone_tools: true, settlement: true, oral_tradition: true, barter_law: true, bronze_dawn: true },
      buildings: Object.assign({}, CENTER_S1_BUILDINGS)
    });
    samples.push(captureEngineSample(eng, {
      id: 'C02_barter_law_no_facility_s0',
      title: '反例：已研 barter_law 但河港无设施 (S0 · 解锁可建)',
      category: 'engine_controlled',
      group: 'counterexample_river',
      source: 'importState() 引擎计算受控样本 (Era 2, barter_law=true, 0 river buildings)',
      preconditions: 'era=2, barter_law=true, 河港建筑全部为 0',
      dispatchLog,
      notes: '与 C01 同为 zoneStages.river=0（荒野河岸），但 unlockedZones 含 river，视图须分辨交互资格（可查看区位提示，不可进 L3）。'
    }, archives));
  }

  // C03: First barter_post built via dispatch -> S1
  {
    const { eng, dispatchLog } = makeControlledEngine({
      era: 2,
      techs: { stone_tools: true, settlement: true, oral_tradition: true, barter_law: true, bronze_dawn: true },
      buildings: Object.assign({}, CENTER_S1_BUILDINGS),
      actions: [{ type: 'build', buildingId: 'barter_post' }]
    });
    samples.push(captureEngineSample(eng, {
      id: 'C03_first_barter_post_s1',
      title: '反例：首座易物商栈 (dispatch build -> river S1)',
      category: 'engine_controlled',
      group: 'counterexample_river',
      source: 'importState() + dispatch(build: barter_post)',
      preconditions: '在 C02 前置下合法派发 build(barter_post)',
      dispatchLog,
      notes: 'zoneStages.river=1, zoneProgress.river=0.30, buildingTiers.barter_post=1。核验 S1 浅滩渔渡栈桥与木筏能否合理代表早期易物聚落。'
    }, archives));
  }

  // C04: Era jump only (Era 2 & Era 3) with 0 buildings -> all S0
  {
    const { eng, dispatchLog } = makeControlledEngine({
      era: 2,
      techs: { bronze_dawn: true },
      buildings: {}
    });
    samples.push(captureEngineSample(eng, {
      id: 'C04_era_jump_only_zero_buildings',
      title: '反例：仅升时代至青铜但 0 建筑 (全 S0 · 不凭空建造)',
      category: 'engine_controlled',
      group: 'counterexample_river',
      source: 'importState() 引擎计算受控样本 (era=2, buildings={})',
      preconditions: 'era=2，全建筑计数为 0',
      dispatchLog,
      notes: '对应 invariants.test.js #13。所有 zoneStages 严格为 0，L2 仅画 base_wild 荒野底图。'
    }, archives));
  }

  // C05: Reload roundtrip check (12h elapsed savedAt -> bit-identical snapshot)
  {
    const { eng: engA } = makeControlledEngine({
      era: 2,
      techs: ALL_BRONZE_TECHS,
      buildings: Object.assign({}, CENTER_S2_BUILDINGS, RIVER_S2_WHARF_BUILDINGS)
    });
    const exported = engA.exportState();
    const snapBefore = engA.getVisualSnapshot();
    const hashBefore = sha256Obj(snapBefore);
    exported.savedAt = Date.now() - 12 * 3600 * 1000;
    const engB = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
    const impRes = engB.importState(exported);
    const snapAfter = engB.getVisualSnapshot();
    const hashAfter = sha256Obj(snapAfter);
    if (hashBefore !== hashAfter) throw new Error('Reload roundtrip snapshot hash mismatch!');
    samples.push(captureEngineSample(engB, {
      id: 'C05_reload_roundtrip_check',
      title: '反例：重载存档一致性 (离线 12h · 快照零漂移)',
      category: 'engine_controlled',
      group: 'counterexample_river',
      source: 'exportState() -> savedAt-12h -> new Engine.importState()',
      preconditions: '将存档时间戳前推 12 小时后由新引擎实例读入，校验快照 SHA-256 完全一致',
      dispatchLog: [
        { action: 'importState(savedAt - 12h)', res: impRes },
        { action: 'verify_snapshot_sha256', res: { ok: hashBefore === hashAfter, hashBefore, hashAfter } }
      ],
      notes: '验证决策 5（零离线收益）与读档快照唯一确定性：重载前后 snapshotSha256 逐位一致。'
    }, archives));
  }

  // C06: Case A — 3 barter_post + 1 watermill -> river S2, NO harbor_wharf!
  {
    const { eng, dispatchLog } = makeControlledEngine({
      era: 2,
      techs: ALL_BRONZE_TECHS,
      buildings: Object.assign({}, CENTER_S2_BUILDINGS, { barter_post: 3 }),
      actions: [{ type: 'build', buildingId: 'watermill' }]
    });
    samples.push(captureEngineSample(eng, {
      id: 'C06_case_A_watermill_s2_no_wharf',
      title: '必测例 A：3 易物商栈 + 1 水磨 (river S2 · 无货港)',
      category: 'engine_controlled',
      priorityTag: 'CASE_A_WATERMILL_S2',
      group: 'counterexample_wharf',
      source: 'importState(barter_post=3) + dispatch(build: watermill)',
      preconditions: '已研 river_port & watermill_wheel，barter_post=3，派发 build(watermill)，harbor_wharf=0',
      dispatchLog,
      notes: 'zoneStages.river===2, zoneProgress.river===0.72, zoneEraStyle.river===1，buildingTiers 无 harbor_wharf！严禁出现货港专属装船任务。'
    }, archives));
  }

  // C07: Case B — 3 barter_post + 1 harbor_wharf -> river S2, HAS harbor_wharf (no wonder)
  {
    const { eng, dispatchLog } = makeControlledEngine({
      era: 2,
      techs: ALL_BRONZE_TECHS,
      buildings: Object.assign({}, CENTER_S2_BUILDINGS, { barter_post: 3 }),
      actions: [{ type: 'build', buildingId: 'harbor_wharf' }]
    });
    samples.push(captureEngineSample(eng, {
      id: 'C07_case_B_wharf_s2_no_watermill',
      title: '必测例 B：3 易物商栈 + 1 货港 (river S2 · 有货港无奇观)',
      category: 'engine_controlled',
      priorityTag: 'CASE_B_WHARF_S2',
      group: 'counterexample_wharf',
      source: 'importState(barter_post=3) + dispatch(build: harbor_wharf)',
      preconditions: '已研 river_port，barter_post=3，派发 build(harbor_wharf)，watermill=0，wonder_bronze=0',
      dispatchLog,
      notes: '与例 A 同为 zoneStages.river===2 (progress 0.72)，但 buildingTiers.harbor_wharf===1 且 zoneEraStyle.river===2。注意：有货港≠正在发货（快照无任务字段）；且因 wonder_bronze=0 切入 C 满建 L3 会发生金顶泄露！'
    }, archives));
  }

  // C08: S1 with harbor_wharf already built (1 harbor_wharf -> rivBuilt=1 -> S1!)
  {
    const { eng, dispatchLog } = makeControlledEngine({
      era: 2,
      techs: ALL_BRONZE_TECHS,
      buildings: Object.assign({}, CENTER_S2_BUILDINGS),
      actions: [{ type: 'build', buildingId: 'harbor_wharf' }]
    });
    samples.push(captureEngineSample(eng, {
      id: 'C08_river_s1_with_harbor_wharf',
      title: '反例：river S1 但已有 1 座货港 (rivBuilt=1)',
      category: 'engine_controlled',
      group: 'counterexample_wharf',
      source: 'importState(river=0) + dispatch(build: harbor_wharf)',
      preconditions: 'barter_post=0, watermill=0，直接合法建造 1 座 harbor_wharf',
      dispatchLog,
      notes: 'rivBuilt=1 < 4 故 zoneStages.river===1，但 buildingTiers.harbor_wharf===1 且 zoneEraStyle.river===2！证明「有货港」与「river S2」并非等价。'
    }, archives));
  }

  // C09..C13: Wonder progression (0%, 1%, 25%, 75%, 100% complete)
  {
    const wonderBase = Object.assign({}, CENTER_S2_BUILDINGS, RIVER_S2_WHARF_BUILDINGS, INDUSTRY_S2_SMELTER_BUILDINGS, FARM_S2_BUILDINGS, QUARRY_S2_BUILDINGS);
    // 0%
    const w0 = makeControlledEngine({ era: 2, techs: ALL_BRONZE_TECHS, buildings: wonderBase });
    samples.push(captureEngineSample(w0.eng, {
      id: 'C09_wonder_0pct',
      title: '奇观对照：0% 无投入 (wonderStage=0, zoneStage=0)',
      category: 'engine_controlled',
      group: 'counterexample_wonder',
      source: 'importState(5常规区S2 + bronze_wonder_plan, 0%投入)',
      preconditions: '五常规区已 S2，wonder_bronze 解锁但 rank=0, pct=0',
      dispatchLog: w0.dispatchLog,
      notes: '不得出现奇观脚手架或成品金顶；注意核验 zone_center.webp 自带神殿圆顶与奇观太阳顶的区分。'
    }, archives));

    // 1%
    const w1 = makeControlledEngine({
      era: 2, techs: ALL_BRONZE_TECHS, buildings: wonderBase,
      actions: [{ type: 'invest_project', projectId: 'wonder_bronze', pct: 1 }]
    });
    samples.push(captureEngineSample(w1.eng, {
      id: 'C10_wonder_1pct',
      title: '奇观关键反例：投入 1% (wonderStage=0 但 zoneStage=1!)',
      category: 'engine_controlled',
      group: 'counterexample_wonder',
      source: 'importState() + dispatch(invest_project: wonder_bronze, 1%)',
      preconditions: '在 C09 基础上合法投入 1%',
      dispatchLog: w1.dispatchLog,
      notes: '极易踩坑！Math.floor(1/25)=0 导致 wonderStages.bronze===0，但 zoneStages.wonder_bronze 已为 1 (zoneProgress=0.01)。必须同时读取两字段，在建期绝不出成品金顶！'
    }, archives));

    // 25%
    const w25 = makeControlledEngine({
      era: 2, techs: ALL_BRONZE_TECHS, buildings: wonderBase,
      actions: [{ type: 'invest_project', projectId: 'wonder_bronze', pct: 25 }]
    });
    samples.push(captureEngineSample(w25.eng, {
      id: 'C11_wonder_25pct',
      title: '奇观对照：投入 25% (wonderStage=1, zoneStage=1)',
      category: 'engine_controlled',
      group: 'counterexample_wonder',
      source: 'importState() + dispatch(invest_project: wonder_bronze, 25%)',
      preconditions: '合法投入 25%',
      dispatchLog: w25.dispatchLog,
      notes: 'zoneStages.wonder_bronze=1, wonderStages.bronze=1，L2 渲染太阳塔基建脚手架（注：概念复用太阳阶梯塔，非 V3 通海大灯塔正式资产）。'
    }, archives));

    // 75%
    const w75 = makeControlledEngine({
      era: 2, techs: ALL_BRONZE_TECHS, buildings: wonderBase,
      actions: [
        { type: 'invest_project', projectId: 'wonder_bronze', pct: 25 },
        { type: 'invest_project', projectId: 'wonder_bronze', pct: 25 },
        { type: 'invest_project', projectId: 'wonder_bronze', pct: 25 }
      ]
    });
    samples.push(captureEngineSample(w75.eng, {
      id: 'C12_wonder_75pct',
      title: '奇观对照：投入 75% (wonderStage=3, zoneStage=1)',
      category: 'engine_controlled',
      group: 'counterexample_wonder',
      source: 'importState() + 3×dispatch(invest_project: wonder_bronze, 25%)',
      preconditions: '连续 3 次 25% 投入至 75%',
      dispatchLog: w75.dispatchLog,
      notes: 'wonderStages.bronze=3（四阶中第 3 阶），但现有画稿仅有单一 S1 脚手架图，无独立 50%/75% 中间层，仍禁止提前显示成品金顶！'
    }, archives));

    // 100% complete
    const w100 = makeControlledEngine({
      era: 2, techs: ALL_BRONZE_TECHS, buildings: wonderBase,
      actions: [
        { type: 'invest_project', projectId: 'wonder_bronze', pct: 25 },
        { type: 'invest_project', projectId: 'wonder_bronze', pct: 25 },
        { type: 'invest_project', projectId: 'wonder_bronze', pct: 25 },
        { type: 'invest_project', projectId: 'wonder_bronze', pct: 25 }
      ]
    });
    samples.push(captureEngineSample(w100.eng, {
      id: 'C13_wonder_100pct_complete',
      title: '奇观对照：100% 落成 (rank=1, pct=0 · 六区全 S2 正例)',
      category: 'engine_controlled',
      priorityTag: 'POSITIVE_ALL_S2',
      group: 'counterexample_wonder',
      source: 'importState() + 4×dispatch(invest_project: wonder_bronze, 25%)',
      preconditions: '4 次 25% 投入达 100%，引擎将 rank 增至 1 并将 pct 归零',
      dispatchLog: w100.dispatchLog,
      notes: '所有 6 个美术区均 S2 且含 harbor_wharf 与 bronze_smelter。此为唯一与 C 新版 35mm L3 满建图状态匹配的引擎正例（但仍标注灯塔 vs 太阳塔语义未对齐）。'
    }, archives));
  }

  // C14, C15, C16: River S2 + Industry S0 / Industry S1 (lumber only) / Industry S2 (NO bronze_smelter!)
  {
    const baseNoInd = Object.assign({}, CENTER_S2_BUILDINGS, RIVER_S2_WHARF_BUILDINGS);
    const c14 = makeControlledEngine({ era: 2, techs: ALL_BRONZE_TECHS, buildings: baseNoInd });
    samples.push(captureEngineSample(c14.eng, {
      id: 'C14_river_s2_industry_s0',
      title: '反例：河港 S2 成型，工业区未建 (industry S0)',
      category: 'engine_controlled',
      group: 'counterexample_industry',
      source: 'importState(center S2 + river S2 with wharf, industry=0)',
      preconditions: '已由 F12 证明从开局可达；此处为冻结时间/天气的受控基线',
      dispatchLog: c14.dispatchLog,
      notes: '工业区 0 建筑，左岸必须保留纯净荒野山坡，零铸炉、零烟、零炉光、零炉工。'
    }, archives));

    const c15 = makeControlledEngine({
      era: 2, techs: ALL_BRONZE_TECHS, buildings: baseNoInd,
      actions: [{ type: 'build', buildingId: 'lumber_camp' }]
    });
    samples.push(captureEngineSample(c15.eng, {
      id: 'C15_river_s2_industry_s1_lumber_only',
      title: '反例：河港 S2 + 工业区仅有 1 座伐木林营 (industry S1 · 无窑无炉)',
      category: 'engine_controlled',
      group: 'counterexample_industry',
      source: 'importState() + dispatch(build: lumber_camp)',
      preconditions: '已由 F16 证明从开局可达；仅有 lumber_camp=1，kiln=0，bronze_smelter=0',
      dispatchLog: c15.dispatchLog,
      notes: '★关键美术缺口：zoneStages.industry===1，但现有 zone_industry_s1.webp 画的是燃烧土窑+铜矿堆+560 发光像素！属于「仅有伐木场却被 S1 贴图泄露冶铜炉火」的典型反例。'
    }, archives));

    const c16 = makeControlledEngine({
      era: 2, techs: ALL_BRONZE_TECHS,
      buildings: Object.assign({}, baseNoInd, { lumber_camp: 4, sawmill: 2 }),
      actions: [{ type: 'build', buildingId: 'workshop' }]
    });
    samples.push(captureEngineSample(c16.eng, {
      id: 'C16_river_s2_industry_s2_no_smelter',
      title: '反例：河港 S2 + 工业区 S2 但无青铜铸炉 (7 座木工/锯坊)',
      category: 'engine_controlled',
      group: 'counterexample_industry',
      source: 'importState(lumber_camp=4, sawmill=2) + dispatch(build: workshop)',
      preconditions: 'indBuilt=7 触发 visibility.js:161 达 industry S2，但 kiln=0 且 bronze_smelter=0',
      dispatchLog: c16.dispatchLog,
      notes: '工业区 S2 也未必建了青铜铸炉！buildingTiers 无 bronze_smelter 且无 kiln，但 zone_industry.webp 直接画死 3 座燃烧青铜冶炼塔（2918 发光像素）。'
    }, archives));
  }

  // C17, C18: Center S0/S1 + Wonder S1/S2 conflict tests
  {
    const c17 = makeControlledEngine({
      era: 2, techs: ALL_BRONZE_TECHS,
      buildings: Object.assign({}, RIVER_S2_WHARF_BUILDINGS),
      actions: [{ type: 'invest_project', projectId: 'wonder_bronze', pct: 25 }]
    });
    samples.push(captureEngineSample(c17.eng, {
      id: 'C17_center_s0_wonder_s1_conflict',
      title: '冲突压测：center S0 + wonder_bronze S1 (中心依赖不满足)',
      category: 'engine_controlled',
      group: 'counterexample_conflict',
      source: 'importState(center=0, river S2) + dispatch(invest_project: wonder_bronze 25%)',
      preconditions: '受控前置（规则已证明从开局不可达：center=0 无知识产出）；但引擎 invest_project 不校验 center，故可产生合法快照冲突',
      dispatchLog: c17.dispatchLog,
      notes: '旧代理逻辑会偷偷把 center 补成 S2 或清空 wonder。新渲染器必须：保留真实快照值、报告依赖冲突、绝不偷升 center，并采用安全回退。'
    }, archives));

    const c18 = makeControlledEngine({
      era: 2, techs: ALL_BRONZE_TECHS,
      buildings: Object.assign({}, CENTER_S1_BUILDINGS, RIVER_S2_WHARF_BUILDINGS),
      actions: [
        { type: 'invest_project', projectId: 'wonder_bronze', pct: 25 },
        { type: 'invest_project', projectId: 'wonder_bronze', pct: 25 },
        { type: 'invest_project', projectId: 'wonder_bronze', pct: 25 },
        { type: 'invest_project', projectId: 'wonder_bronze', pct: 25 }
      ]
    });
    samples.push(captureEngineSample(c18.eng, {
      id: 'C18_center_s1_wonder_s2_conflict',
      title: '真实可达冲突：center S1 + wonder_bronze S2 (高台木寨 vs 石基阶梯塔)',
      category: 'engine_controlled',
      group: 'counterexample_conflict',
      source: 'importState(center S1, river S2) + 4×dispatch(invest_project: wonder_bronze 25%)',
      preconditions: '已由 F10 证明从开局真实可达；此处为冻结变量的受控对照',
      dispatchLog: c18.dispatchLog,
      notes: 'zone_wonder_bronze.webp 基于 edit_center(S2) 切割，底部带王庭石柱廊；叠加在木寨 center S1 上会出现建筑风格断裂与天际线切片错配，故新逻辑报告冲突并采用安全回退。'
    }, archives));
  }

  // C19, C20, C21: Order invariance trio (A->B, B->A, fresh reload)
  {
    const baseTrio = Object.assign({}, CENTER_S2_BUILDINGS);
    // A = build industry to S2, B = build river to S2
    const actionsA = [
      { type: 'build', buildingId: 'lumber_camp' },
      { type: 'build', buildingId: 'lumber_camp' },
      { type: 'build', buildingId: 'workshop' },
      { type: 'build', buildingId: 'kiln' },
      { type: 'build', buildingId: 'bronze_smelter' }
    ];
    const actionsB = [
      { type: 'build', buildingId: 'barter_post' },
      { type: 'build', buildingId: 'barter_post' },
      { type: 'build', buildingId: 'barter_post' },
      { type: 'build', buildingId: 'harbor_wharf' }
    ];
    const ab = makeControlledEngine({ era: 2, techs: ALL_BRONZE_TECHS, buildings: baseTrio, actions: [...actionsA, ...actionsB] });
    const ba = makeControlledEngine({ era: 2, techs: ALL_BRONZE_TECHS, buildings: baseTrio, actions: [...actionsB, ...actionsA] });
    const engReload = SIM.createEngine({ skipEvolution: true, speciesId: 'homo_sapiens' });
    const impReload = engReload.importState(ab.eng.exportState());

    const hAB = sha256Obj(ab.eng.getVisualSnapshot());
    const hBA = sha256Obj(ba.eng.getVisualSnapshot());
    const hRL = sha256Obj(engReload.getVisualSnapshot());
    log(`Order invariance snapshot SHA-256: AB=${hAB.slice(0, 12)} BA=${hBA.slice(0, 12)} RL=${hRL.slice(0, 12)} equal=${hAB === hBA && hBA === hRL}`);
    if (!(hAB === hBA && hBA === hRL)) throw new Error('Order invariance snapshot mismatch!');

    samples.push(captureEngineSample(ab.eng, {
      id: 'C19_order_AB',
      title: '顺序不变性 A→B：先建工业 S2 再建河港 S2',
      category: 'engine_controlled',
      group: 'order_invariance',
      source: 'importState(center S2, frozen time/weather) + dispatch(industry×5 then river×4)',
      preconditions: '冻结 simTime=100, weather=sunny, season=spring, rngState=12345；先建工业区 5 栋再建河港区 4 栋',
      dispatchLog: ab.dispatchLog,
      notes: '用于 D2.3 与 C20/C21 做逐像素与层级不变性对比。'
    }, archives));

    samples.push(captureEngineSample(ba.eng, {
      id: 'C20_order_BA',
      title: '顺序不变性 B→A：先建河港 S2 再建工业 S2',
      category: 'engine_controlled',
      group: 'order_invariance',
      source: 'importState(center S2, frozen time/weather) + dispatch(river×4 then industry×5)',
      preconditions: '同 C19 冻结变量；相反顺序：先建河港区 4 栋再建工业区 5 栋',
      dispatchLog: ba.dispatchLog,
      notes: `与 C19 快照哈希完全一致 (${hBA.slice(0, 16)}...)。`
    }, archives));

    samples.push(captureEngineSample(engReload, {
      id: 'C21_order_reload',
      title: '顺序不变性：新实例直接读档至相同目标',
      category: 'engine_controlled',
      group: 'order_invariance',
      source: 'new StarfireSimEngine().importState(C19.exportState())',
      preconditions: '全新引擎实例直接导入 C19 最终存档',
      dispatchLog: [{ action: 'importState(C19)', res: impReload }],
      notes: `与 C19/C20 快照哈希完全一致 (${hRL.slice(0, 16)}...)。`
    }, archives));
  }

  // C22: Academy + wonder_stone + wonder_iron (uncovered slots!)
  {
    const c22 = makeControlledEngine({
      era: 3,
      techs: Object.assign({}, ALL_BRONZE_TECHS, { iron_dawn: true, iron_wonder_plan: true }),
      buildings: Object.assign({}, CENTER_S2_BUILDINGS, RIVER_S2_WHARF_BUILDINGS, { academy: 2, observatory: 1 }),
      projects: { wonder_stone: { rank: 1, pct: 0 }, wonder_iron: { rank: 0, pct: 50 } }
    });
    samples.push(captureEngineSample(c22.eng, {
      id: 'C22_academy_and_other_wonders',
      title: '未覆盖槽验证：学院 S2 + 石器奇观 + 铁器奇观在建',
      category: 'engine_controlled',
      group: 'counterexample_uncovered',
      source: 'importState(Era 3, academy=2, observatory=1, wonder_stone=done, wonder_iron=50%)',
      preconditions: '包含 V3 独有的 academy、wonder_stone、wonder_iron；wonder_bronze=0',
      dispatchLog: c22.dispatchLog,
      notes: '验证 academy、wonder_stone、wonder_iron 全部单列为未覆盖，绝不占用 bronze_land 的 6 个槽位；且因 era=3 超出青铜陆地样式，按样式门控保守回退。'
    }, archives));
  }

  // C23: Aquatic ocean Bronze Age (wrong habitat -> must NOT load bronze_land!)
  {
    const c23 = makeControlledEngine({
      era: 2,
      speciesId: 'octigoran',
      habitat: 'ocean',
      techs: ALL_BRONZE_TECHS,
      buildings: Object.assign({}, CENTER_S2_BUILDINGS, RIVER_S2_WHARF_BUILDINGS, INDUSTRY_S2_SMELTER_BUILDINGS)
    });
    samples.push(captureEngineSample(c23.eng, {
      id: 'C23_aquatic_ocean_bronze',
      title: '反例：水栖海洋青铜 (isAquatic=true · 禁止套用陆地满建图)',
      category: 'engine_controlled',
      group: 'counterexample_guard',
      source: 'importState(speciesId="octigoran", habitat="ocean", era=2)',
      preconditions: '海洋生态青铜时代，center/river/industry 均 S2',
      dispatchLog: c23.dispatchLog,
      notes: 'isAquatic=true, habitat="ocean"。严禁加载 bronze_land 陆地厚涂油画，必须走缺图保守回退。'
    }, archives));
  }

  // =========================================================================
  // PART 3: FROZEN-BASELINE 3x3 MATRICES (M1: center x wonder_bronze, M2: river x industry)
  // =========================================================================
  log('\n--- Generating Frozen-Baseline 3x3 Matrix Samples ---');

  // Matrix 1: center (0, 1, 2) x wonder_bronze (0, 1, 2)
  // Fixed baseline: era=2, river=2 (harbor_wharf=1), quarry=0, farm=0, industry=0, frozen time/weather
  const m1Reachability = {
    '0_0': { status: 'reachable_from_fresh', proof: 'F01_fresh_era1_day0 (以及河港0建状态；本格叠加固定 river=2 仅作矩阵控制变量；若同时要求 river=2 且 center=0 则受控于 center=0 零知识规则，详见注记)' },
    '0_1': { status: 'ruled_out_by_sim_rules', proof: 'formulas.js:1142,1962-2000：centerBuilt=0 时 scholarSlots=0 且无 hearth_circle，Era 1 知识产率恒为 0，无法研发 quarrying(20知) 至 bronze_wonder_plan(4400知)；仅可由 importState 受控构造，单列为美术压力测试。' },
    '0_2': { status: 'ruled_out_by_sim_rules', proof: '同 (0,1) 规则排除：center=0 无法产生知识解锁 bronze_wonder_plan；仅作受控/美术压力测试。' },
    '1_0': { status: 'reachable_from_fresh', proof: 'F03/F04/F09 前置（homes<=3，center S1，wonder 0%）真实从开局可达。' },
    '1_1': { status: 'reachable_from_fresh', proof: 'F09_fresh_center_s1_wonder_s1 已从 Day 0 纯合法动作实证可达（homes=3 < 4 保持 center S1，借书院/档案馆达 4400 知识并投建 25% 奇观）！' },
    '1_2': { status: 'reachable_from_fresh', proof: 'F10_fresh_center_s1_wonder_s2 已从 Day 0 纯合法动作实证可达（homes=3 保持 center S1 并完成奇观 100%）！' },
    '2_0': { status: 'reachable_from_fresh', proof: 'F05_fresh_era2_bronze_harbor_no_wonder 从 Day 0 纯合法实证可达（优先对照 1）。' },
    '2_1': { status: 'reachable_from_fresh', proof: 'F07_fresh_era2_wonder_25pct 从 Day 0 纯合法实证可达（优先对照 3）。' },
    '2_2': { status: 'reachable_from_fresh', proof: 'F08_fresh_era2_wonder_complete 从 Day 0 纯合法实证可达。' }
  };

  for (const cStage of [0, 1, 2]) {
    for (const wStage of [0, 1, 2]) {
      const blds = Object.assign({},
        cStage === 1 ? CENTER_S1_BUILDINGS : (cStage === 2 ? CENTER_S2_BUILDINGS : {}),
        RIVER_S2_WHARF_BUILDINGS // keep river S2 fixed across matrix 1 so user always sees harbor context
      );
      const projs = wStage === 0
        ? { wonder_bronze: { rank: 0, pct: 0 } }
        : (wStage === 1 ? { wonder_bronze: { rank: 0, pct: 25 } } : { wonder_bronze: { rank: 1, pct: 0 } });
      const { eng, dispatchLog } = makeControlledEngine({
        era: 2, techs: ALL_BRONZE_TECHS, buildings: blds, projects: projs
      });
      const rInfo = m1Reachability[`${cStage}_${wStage}`];
      samples.push(captureEngineSample(eng, {
        id: `M1_c${cStage}_w${wStage}`,
        title: `矩阵 1 · center=S${cStage} × wonder_bronze=S${wStage}`,
        category: 'engine_controlled',
        group: 'matrix_center_wonder',
        reachabilityVerdict: rInfo.status,
        source: `Matrix 1 controlled cell (c=${cStage}, w=${wStage}; fixed river=S2, quarry=farm=industry=S0)`,
        preconditions: `era=2, simTime=100, weather=sunny, season=spring; center=${cStage}, wonder_bronze=${wStage}`,
        dispatchLog,
        notes: rInfo.proof
      }, archives));
    }
  }

  // Matrix 2: river (0, 1, 2) x industry (0, 1, 2)
  // Fixed baseline: era=2, center=2, wonder_bronze=0, farm=0, quarry=0, frozen time/weather
  // Note: industry S1 uses kiln=1 (actual kiln) vs C15 lumber_camp-only tested separately! Let's specify exact buildings!
  const m2Reachability = {
    '0_0': { status: 'reachable_from_fresh', proof: 'F01/F03 路径可达（仅建中心区，0 河港 0 工业；F03 已证 barter_law 解锁前/后均可 river=0）。' },
    '0_1': { status: 'reachable_from_fresh', proof: 'F02_fresh_era1_lumber_only 从开局纯合法实证可达（river=0, industry=1）。' },
    '0_2': { status: 'reachable_from_fresh', proof: 'F13_fresh_industry_s2_river_s0 从开局纯合法实证可达（river=0, industry=2）。' },
    '1_0': { status: 'reachable_from_fresh', proof: 'F11_fresh_industry_s0_river_s1 从开局纯合法实证可达（黏土滩+手搓陶砖+易物商栈，0 工业建筑）。' },
    '1_1': { status: 'reachable_from_fresh', proof: 'F15_fresh_industry_s1_river_s1 从开局纯合法实证可达（1 伐木营 + 1 易物商栈）。' },
    '1_2': { status: 'reachable_from_fresh', proof: 'F14_fresh_industry_s2_river_s1 从开局纯合法实证可达。' },
    '2_0': { status: 'reachable_from_fresh', proof: 'F12_fresh_industry_s0_river_s2 从开局纯合法实证可达（市场采炭+手搓青铜，0 工业建筑达成含货港河港 S2）！' },
    '2_1': { status: 'reachable_from_fresh', proof: 'F16_fresh_industry_s1_lumber_only_river_s2 从开局纯合法实证可达（1 工业建筑 + 河港 S2）！' },
    '2_2': { status: 'reachable_from_fresh', proof: 'F05_fresh_era2_bronze_harbor_no_wonder 从开局纯合法实证可达（经典双 S2 正常推进）。' }
  };

  for (const rStage of [0, 1, 2]) {
    for (const iStage of [0, 1, 2]) {
      const blds = Object.assign({},
        CENTER_S2_BUILDINGS,
        rStage === 1 ? { barter_post: 1 } : (rStage === 2 ? RIVER_S2_WHARF_BUILDINGS : {}),
        iStage === 1 ? { kiln: 1 } : (iStage === 2 ? INDUSTRY_S2_SMELTER_BUILDINGS : {})
      );
      const { eng, dispatchLog } = makeControlledEngine({
        era: 2, techs: ALL_BRONZE_TECHS, buildings: blds
      });
      const rInfo = m2Reachability[`${rStage}_${iStage}`];
      samples.push(captureEngineSample(eng, {
        id: `M2_r${rStage}_i${iStage}`,
        title: `矩阵 2 · river=S${rStage} × industry=S${iStage}`,
        category: 'engine_controlled',
        group: 'matrix_river_industry',
        reachabilityVerdict: rInfo.status,
        source: `Matrix 2 controlled cell (r=${rStage}, i=${iStage}; fixed center=S2, wonder=farm=quarry=S0)`,
        preconditions: `era=2, simTime=100, weather=sunny, season=spring; river=${rStage} (S2含harbor_wharf), industry=${iStage} (S1含kiln, S2含bronze_smelter)`,
        dispatchLog,
        notes: rInfo.proof
      }, archives));
    }
  }

  // =========================================================================
  // PART 4: HANDCRAFTED / MALFORMED / ART-ONLY STRESS SAMPLES (Strictly separated!)
  // =========================================================================
  log('\n--- Adding Handcrafted / Malformed Stress Samples ---');
  const handcrafted = [
    {
      id: 'H01_malformed_missing_fields',
      title: '手填畸形 JSON：缺关键字段 (无 zoneStages/buildingTiers)',
      category: 'handcrafted_stress',
      group: 'stress_guard',
      reachabilityVerdict: 'handcrafted_malformed',
      source: 'Hand-crafted JSON (未经过引擎)',
      preconditions: '故意缺失 schemaVersion、zoneStages、buildingTiers、unlockedZones',
      dispatchLog: [],
      simMeta: { simBranch: 'none (handcrafted)', simCommit: null, engineReleaseLabel: 'N/A', snapshotSchemaVersion: null },
      stateSha256: null,
      snapshot: { era: 2, layer: 'L2', habitat: 'land' },
      stateSummary: null,
      notes: '缺字段时默认拒绝加载满建画面，进入安全荒野/阻断回退。'
    },
    {
      id: 'H02_unsupported_habitat_volcanic',
      title: '手填压测：不支持的生态/样式 (habitat="volcanic")',
      category: 'handcrafted_stress',
      group: 'stress_guard',
      reachabilityVerdict: 'handcrafted_unsupported',
      source: 'Hand-crafted JSON (未经过引擎)',
      preconditions: 'habitat 改为 volcanic（无对应 Style E 画稿）',
      dispatchLog: [],
      simMeta: { simBranch: 'none (handcrafted)', simCommit: null, engineReleaseLabel: 'N/A', snapshotSchemaVersion: '3.0.0' },
      stateSha256: null,
      snapshot: {
        schemaVersion: '3.0.0', era: 2, layer: 'L2', habitat: 'volcanic', isAquatic: false,
        unlockedZones: ['center', 'river'], zoneStages: { center: 2, river: 2, industry: 2, farm: 2, quarry: 2, wonder_bronze: 2 },
        zoneProgress: { center: 1, river: 1 }, zoneEraStyle: { center: 2, river: 2 },
        buildingTiers: { harbor_wharf: 1 }, wonderStages: { stone: 0, bronze: 4, iron: 0 },
        weather: 'sunny', season: 'spring', dayProgress: 0.33, activeEvents: []
      },
      stateSummary: null,
      notes: '不支持的生态默认不加载 bronze_land 满建画面。'
    },
    {
      id: 'H03_unsupported_era_future',
      title: '手填压测：不支持的未来时代 (era=4)',
      category: 'handcrafted_stress',
      group: 'stress_guard',
      reachabilityVerdict: 'handcrafted_unsupported',
      source: 'Hand-crafted JSON (未经过引擎)',
      preconditions: 'era=4（尚未实现的工业蒸汽时代）',
      dispatchLog: [],
      simMeta: { simBranch: 'none (handcrafted)', simCommit: null, engineReleaseLabel: 'N/A', snapshotSchemaVersion: '3.0.0' },
      stateSha256: null,
      snapshot: {
        schemaVersion: '3.0.0', era: 4, layer: 'L2', habitat: 'land', isAquatic: false,
        unlockedZones: ['center', 'river'], zoneStages: { center: 2, river: 2 },
        zoneProgress: { center: 1, river: 1 }, zoneEraStyle: { center: 3, river: 3 },
        buildingTiers: { harbor_wharf: 1 }, wonderStages: { stone: 0, bronze: 0, iron: 0 },
        weather: 'sunny', season: 'spring', dayProgress: 0.33, activeEvents: []
      },
      stateSummary: null,
      notes: '超出 Style E 陆地青铜支持范围，触发安全回退。'
    },
    {
      id: 'H04_c_art_all_s2_demo',
      title: '手填美术对照：实验 C 六区全 S2 制作条件 (仅美术演示)',
      category: 'handcrafted_stress',
      group: 'art_reference',
      reachabilityVerdict: 'art_demo_only',
      source: 'Hand-crafted JSON matching Exp C HANDOFF_D.md (quarry=farm=center=industry=river=wonder_bronze=2)',
      preconditions: '仅复现实验 C 满建图制作条件；不代表模拟唯一正式状态',
      dispatchLog: [],
      simMeta: { simBranch: 'exp/harbor-review-c (art condition)', simCommit: '0061284fb0228e5b521bb60feac5420ca502f799', engineReleaseLabel: 'Art-Only', snapshotSchemaVersion: '3.0.0' },
      stateSha256: null,
      snapshot: {
        schemaVersion: '3.0.0', era: 2, layer: 'L2', habitat: 'land', isAquatic: false,
        unlockedZones: ['center', 'farm', 'industry', 'quarry', 'river', 'wonder_bronze'],
        zoneStages: { center: 2, farm: 2, industry: 2, quarry: 2, river: 2, academy: 0, wonder_stone: 0, wonder_bronze: 2, wonder_iron: 0 },
        zoneProgress: { center: 1, farm: 1, industry: 1, quarry: 1, river: 1, academy: 0, wonder_stone: 0, wonder_bronze: 1, wonder_iron: 0 },
        zoneEraStyle: { center: 2, farm: 2, industry: 2, quarry: 2, river: 2, academy: 2, wonder_stone: 1, wonder_bronze: 2, wonder_iron: 3 },
        buildingTiers: { hut: 2, townhouse: 1, archive: 2, farm: 2, irrigation: 1, quarry_pit: 2, metal_mine: 2, workshop: 2, kiln: 2, bronze_smelter: 2, barter_post: 2, harbor_wharf: 1 },
        wonderStages: { stone: 0, bronze: 4, iron: 0 },
        weather: 'sunny', season: 'spring', dayProgress: 0.3333, activeEvents: []
      },
      stateSummary: null,
      notes: '仅作实验 C 满建远景美术对照参考；明确标明与真实模拟状态的区别。'
    }
  ];
  for (const h of handcrafted) {
    h.snapshotSha256 = sha256Obj(h.snapshot);
    samples.push(h);
  }

  // Summary counts
  const counts = {
    total: samples.length,
    fresh_reachable: samples.filter(s => s.category === 'fresh_reachable').length,
    engine_controlled: samples.filter(s => s.category === 'engine_controlled').length,
    handcrafted_stress: samples.filter(s => s.category === 'handcrafted_stress').length
  };
  log('\n=== Export Summary ===');
  log(JSON.stringify(counts, null, 2));

  const outObj = {
    generatedAtUtc: new Date().toISOString(),
    simBranch: 'feat/sim-core-v3',
    simCommit: SIM_COMMIT,
    engineReleaseLabel: 'V3.2',
    snapshotSchemaVersion: '3.0.0',
    noteVersioning: 'Sim engine release label is V3.2 (commit dba16a5); computeVisualSnapshot().schemaVersion is 3.0.0. Kept strictly separate.',
    counts,
    samples
  };

  fs.writeFileSync(path.join(OUT_DIR, 'data/d1_samples.json'), JSON.stringify(outObj, null, 2), 'utf8');
  fs.writeFileSync(path.join(OUT_DIR, 'data/d1_states_archive.json'), JSON.stringify(archives, null, 2), 'utf8');
  fs.writeFileSync(path.join(OUT_DIR, 'logs/d1_export.log'), logLines.join('\n') + '\n', 'utf8');
  log('Wrote data/d1_samples.json and data/d1_states_archive.json successfully.');
}

main();
