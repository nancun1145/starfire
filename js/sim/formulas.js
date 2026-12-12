// 星火 Sim Core V3 · 纯数学公式核心（Era 0 演化、老建筑演化与高蠕变、物理仓容池 m³、产业网完整度与三域生态、三层制度与四大阶级、严格守恒产耗与透明账本）
// 0 DOM / 0 WebGL / 0 副作用
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(require('../data/index'), require('./prestige'));
  } else {
    root.STARFIRE_V3 = root.STARFIRE_V3 || {};
    const v3 = root.STARFIRE_V3;
    v3.formulas = factory(v3.data, v3.prestige);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (DATA, PRESTIGE) {
  'use strict';

  function clamp(v, lo, hi) { return v < lo ? lo : (v > hi ? hi : v); }

  // =========================================================================
  // 0. Era 0 史前演化数学公式（8 渐进细胞结构 × 9 全物种统一细胞科技 × 4 层生命之树）
  // =========================================================================
  function isEvoStructUnlocked(state, def) {
    if (!def) return false;
    const ev = state.evo || {};
    const structs = ev.structs || {};
    if ((structs[def.id] || 0) > 0) return true;
    const rule = def.unlockRule;
    if (!rule) return true;
    if (rule.type === 'peak_rna') return Math.max(ev.peakRna || 0, ev.rna || 0) >= rule.value;
    if (rule.type === 'peak_dna') return Math.max(ev.peakDna || 0, ev.dna || 0) >= rule.value;
    if (rule.type === 'struct') return (structs[rule.id] || 0) >= (rule.count || 1);
    if (rule.type === 'tech') return !!(ev.techs && ev.techs[rule.id]);
    return false;
  }

  function isEvoTechVisible(state, def) {
    if (!def) return false;
    const ev = state.evo || {};
    const techs = ev.techs || {};
    if (techs[def.id]) return false;
    if (def.reqTechs) {
      for (const reqId of def.reqTechs) {
        if (!techs[reqId]) return false;
      }
    }
    if (def.reqStruct) {
      const structs = ev.structs || {};
      if ((structs[def.reqStruct.id] || 0) < (def.reqStruct.count || 1)) return false;
    }
    if (def.reqTreeStage !== undefined && (ev.treeStage || 0) < def.reqTreeStage) return false;
    return true;
  }

  function getEvoStructScale(state, def) {
    const techs = (state.evo && state.evo.techs) || {};
    if (def.reducedScaleTech && techs[def.reducedScaleTech]) return def.reducedScale;
    return def.scale;
  }

  function getEvoStructCost(state, structId) {
    const def = DATA.EVO_STRUCT_BY_ID[structId];
    if (!def) return {};
    const n = (state.evo && state.evo.structs && state.evo.structs[structId]) || 0;
    const effScale = getEvoStructScale(state, def);
    const mult = PRESTIGE.getEvoCostMult(state.prestige);
    const out = {};
    for (const [k, base] of Object.entries(def.baseCost)) {
      out[k] = Math.max(1, Math.round(base * Math.pow(effScale, n) * mult));
    }
    return out;
  }

  function getEvoTechCost(state, techId) {
    const def = DATA.EVO_TECH_BY_ID[techId];
    if (!def) return {};
    const mult = PRESTIGE.getEvoCostMult(state.prestige);
    const out = {};
    for (const [k, v] of Object.entries(def.cost)) {
      out[k] = Math.max(1, Math.round(v * mult));
    }
    return out;
  }

  function getEvoBranchCost(state, branchId) {
    const def = DATA.EVO_BRANCH_BY_ID[branchId];
    if (!def) return {};
    const mult = PRESTIGE.getEvoCostMult(state.prestige);
    const out = {};
    for (const [k, v] of Object.entries(def.cost)) {
      out[k] = Math.max(1, Math.round(v * mult));
    }
    return out;
  }

  function getAwakenCost(state) {
    const mult = PRESTIGE.getEvoCostMult(state.prestige);
    const ganglia = (state.evo && state.evo.structs && state.evo.structs.neural_ganglion) || 0;
    const ganglionDiscount = Math.max(0.76, 1 - ganglia * 0.06);
    return {
      rna: Math.max(20, Math.round(DATA.AWAKEN_COST.rna * mult * ganglionDiscount)),
      dna: Math.max(20, Math.round(DATA.AWAKEN_COST.dna * mult * ganglionDiscount))
    };
  }

  function computeEvoStats(state) {
    const ev = state.evo || {};
    const s = ev.structs || {};
    const et = ev.techs || {};
    const mem = s.membrane || 0;
    const org = s.organelles || 0;
    const nuc = s.nucleus || 0;
    const euk = s.eukaryote || 0;
    const mito = s.mitochondria || 0;
    const golgi = s.golgi || 0;
    const tissue = s.tissue || 0;
    const ganglia = s.neural_ganglion || 0;

    const speedMult = PRESTIGE.getEvoSpeedMult(state.prestige);
    const mitoPower = et.homeostasis ? 1.35 : 1.0;
    const memBaseMult = et.endosymbiosis ? 1.20 : 1.0;
    const totalCapMult = et.encephalization ? 1.25 : 1.0;

    // 1. RNA 与 DNA 双上限（线粒体回溯放大所有已建细胞膜与真核核膜！）
    const memEach = (14 + mito * 8 * mitoPower) * memBaseMult;
    const eukEach = (22 + mito * 14 * mitoPower) * memBaseMult;
    const rnaCap = Math.round((24 + mem * memEach + golgi * 24 + tissue * 36 + ganglia * 95) * totalCapMult);
    const dnaCap = Math.round((20 + euk * eukEach + golgi * 20 + tissue * 52 + ganglia * 95) * totalCapMult);

    // 2. RNA 自动合成速率
    const globalEvoMult = (1 + golgi * 0.14) * (et.chemotaxis ? 1.28 : 1.0) * (et.encephalization ? 1.35 : 1.0) * speedMult;
    const orgBase = 0.95 + (et.sexual_reproduction ? 0.75 : 0);
    const orgTechMult = et.ribozyme_catalysis ? 1.35 : 1.0;
    const rnaGross = org * orgBase * orgTechMult * (1 + mito * 0.16 * mitoPower) * globalEvoMult;

    // 3. RNA -> DNA 自动转录与组织复制（严格 RNA 守恒，0 RNA 绝不白嫖 DNA！）
    const nucBurnPer = et.dna_proofreading ? 1.35 : 1.80;
    const desiredRnaBurn = (nuc * nucBurnPer + tissue * 1.10) * speedMult;
    const rnaStock = ev.rna || 0;
    const canSustain = rnaGross >= desiredRnaBurn || rnaStock > 0.5;
    const rnaRatio = desiredRnaBurn <= 0 ? 0 : (canSustain ? 1.0 : clamp(rnaGross / desiredRnaBurn, 0, 1));
    const rnaBurn = desiredRnaBurn * rnaRatio;

    const dnaTechMult = (et.dna_proofreading ? 1.25 : 1.0) * (et.homeobox_reg ? 1.85 : 1.0);
    const dnaRate = (nuc * 0.85 + tissue * 1.25) * dnaTechMult * (1 + mito * 0.20 * mitoPower + ganglia * 0.18) * globalEvoMult * rnaRatio;
    const rnaNet = rnaGross - rnaBurn;

    const clickRna = Math.round((1.5 + mito * 0.6 * mitoPower) * (et.ribozyme_catalysis ? 1.45 : 1.0) * (et.sexual_reproduction ? 1.25 : 1.0) * speedMult * 10) / 10;

    return {
      rnaCap,
      dnaCap,
      rnaGross,
      rnaBurn,
      rnaNet,
      dnaRate,
      clickRna,
      memEach: Math.round(memEach),
      eukEach: Math.round(eukEach)
    };
  }

  // =========================================================================
  // 1. 制度（体制 + 法典槽 + 法典共振 + 紧急法令）与 四大社会阶级
  // =========================================================================
  function getMaxCharterSlots(state) {
    if (!state.techs.tribal_customs) return 0;
    let slots = 1;
    if (state.techs.civic_classes) slots = 2;
    if (state.techs.charter_codex) slots = 3;
    if (state.techs.imperial_charter) slots = 4;
    const regime = DATA.REGIME_BY_ID[state.regime] || DATA.REGIME_BY_ID.tribal_council;
    slots += (regime.extraCharterSlots || 0);
    return Math.min(5, slots);
  }

  function getActiveResonances(state) {
    const eq = new Set(state.equippedCharters || []);
    const active = [];
    for (const r of DATA.CHARTER_RESONANCES) {
      if (eq.has(r.pair[0]) && eq.has(r.pair[1])) active.push(r);
    }
    return active;
  }

  function mergeMods(acc, mods) {
    if (!mods) return;
    for (const [k, v] of Object.entries(mods)) {
      if (k.endsWith('Mult') || k.endsWith('Boost')) {
        acc[k] = (acc[k] !== undefined ? acc[k] : 1.0) * v;
      } else {
        acc[k] = (acc[k] || 0) + v;
      }
    }
  }

  function computeCivicMods(state) {
    const acc = {
      foodMult: 1, lumberMult: 1, extractMult: 1, craftMult: 1, metalCraftMult: 1, glassCraftMult: 1,
      goldMult: 1, goldCapMult: 1, taxYieldMult: 1, taxPenaltyMult: 1, tradeDiscountMult: 1,
      contractMult: 1, knowledgeMult: 1, knowledgeCapMult: 1, specimenMult: 1, scoutSpeedMult: 1,
      armyPowerMult: 1, corridorMilMult: 1, projectCostMult: 1, buildCostMult: 1, capMult: 1,
      foodConsumeMult: 1, waterPowerMult: 1, ecoRegenMult: 1, ecoBiomassRegenMult: 1,
      ecoHydroRegenMult: 1, ecoAtmoRegenMult: 1, ecoGreenBoost: 1,
      moraleBonus: 0, webSynergyBonus: 0, webIntegrityBonus: 0, extraOrders: 0, breakthroughPctBonus: 0
    };

    const regime = DATA.REGIME_BY_ID[state.regime] || DATA.REGIME_BY_ID.tribal_council;
    mergeMods(acc, regime.mods);

    for (const cid of (state.equippedCharters || [])) {
      const ch = DATA.CHARTER_BY_ID[cid];
      if (ch) mergeMods(acc, ch.mods);
    }

    const resonances = getActiveResonances(state);
    for (const res of resonances) mergeMods(acc, res.mods);

    // 活跃紧急法令
    const activeDecrees = [];
    for (const [did, timer] of Object.entries(state.decreeActive || {})) {
      if (timer > 0) {
        const d = DATA.DECREE_BY_ID[did];
        if (d) {
          activeDecrees.push(d);
          mergeMods(acc, d.mods);
        }
      }
    }

    // 城邦一统永久红利
    let unifiedCount = 0;
    for (const pol of DATA.POLITIES) {
      const ps = state.polities && state.polities[pol.id];
      if (ps && ps.unified) {
        unifiedCount++;
        mergeMods(acc, pol.unifyMods);
      }
    }
    if (state.techs.planetary_unification) {
      const uMult = 1 + (unifiedCount >= 3 ? 0.14 : 0.06);
      acc.foodMult *= uMult;
      acc.extractMult *= uMult;
      acc.craftMult *= uMult;
      acc.goldMult *= uMult;
      acc.knowledgeMult *= uMult;
      acc.knowledgeCapMult *= (unifiedCount >= 3 ? 1.24 : 1.14);
    }

    return { regime, resonances, activeDecrees, unifiedCount, mods: acc };
  }

  // 计算四大社会阶级：话语权 (clout) × 满意度 (approval) → 黄金红利
  function computeSocialClasses(state, civic, profile) {
    const unlocked = !!state.techs.civic_classes;
    const b = state.buildings;
    const j = state.jobs;
    const regime = civic.regime;
    const eco = state.eco || { biomass: 82, hydro: 84, atmo: 88 };

    // 1. 话语权按实际岗位 + 相关建筑 + 政体权重自然计算
    const rawClout = {
      labor: (3 + (j.farmer || 0) + (j.lumberjack || 0) + (j.quarry || 0) + (j.miner || 0) + (j.coal_miner || 0) + (b.farm || 0) * 0.7 + (b.metal_mine || 0) * 0.8) * (regime.cloutWeights.labor || 1),
      artisan: (1.5 + (j.artisan || 0) * 1.6 + (j.smelter || 0) * 1.8 + (b.workshop || 0) * 1.1 + (b.bronze_smelter || 0) * 1.4 + (b.blast_furnace || 0) * 1.8) * (regime.cloutWeights.artisan || 1),
      merchant: (1.2 + (j.banker || 0) * 1.8 + (j.merchant || 0) * 1.8 + (b.treasury_bank || 0) * 1.5 + (b.harbor_wharf || 0) * 1.5 + (b.amphitheatre || 0) * 1.0) * (regime.cloutWeights.merchant || 1),
      scholar: (1.2 + (j.scholar || 0) * 1.9 + (b.archive || 0) * 0.8 + (b.academy || 0) * 1.6 + (b.observatory || 0) * 1.6 + (b.printing_hall || 0) * 1.8) * (regime.cloutWeights.scholar || 1)
    };
    const sumClout = Math.max(1, rawClout.labor + rawClout.artisan + rawClout.merchant + rawClout.scholar);

    // 2. 满意度
    const taxDelta = (15 - (state.taxRate || 15)) * 0.85 * (civic.mods.taxPenaltyMult || 1);
    const hasLux = (state.res.resin_goods || 0) >= 2 || (b.luxury_atelier || 0) > 0;
    const amphBoost = Math.min(18, (b.amphitheatre || 0) * 4);

    const approval = {
      labor: 62 + taxDelta * 0.9 + (eco.biomass >= 75 ? 8 : (eco.biomass < 40 ? -14 : 0)),
      artisan: 60 + taxDelta * 0.6 + (eco.hydro >= 75 ? 6 : (eco.hydro < 40 ? -10 : 0)) + ((state.webIntegrity || 0) >= 75 ? 8 : 0),
      merchant: 58 + taxDelta * 1.1 + amphBoost * 0.6 + (hasLux ? 8 : 0),
      scholar: 60 + taxDelta * 0.5 + (eco.atmo >= 75 ? 9 : (eco.atmo < 40 ? -14 : 0)) + Math.min(12, ((b.archive || 0) + (b.academy || 0)) * 2)
    };

    // 叠加政体、法典、共振、法令、请愿修正
    for (const cid of ['labor', 'artisan', 'merchant', 'scholar']) {
      if (regime.approvalMods && regime.approvalMods[cid]) approval[cid] += regime.approvalMods[cid];
      for (const chId of (state.equippedCharters || [])) {
        const ch = DATA.CHARTER_BY_ID[chId];
        if (ch && ch.approval && ch.approval[cid]) approval[cid] += ch.approval[cid];
      }
      for (const res of civic.resonances) {
        if (res.approval && res.approval[cid]) approval[cid] += res.approval[cid];
      }
      for (const dec of civic.activeDecrees) {
        if (dec.approvalBonus && dec.approvalBonus[cid]) approval[cid] += dec.approvalBonus[cid];
        if (dec.approvalPenalty && dec.approvalPenalty[cid]) approval[cid] += dec.approvalPenalty[cid];
      }
      if (state.classDrift && state.classDrift[cid]) approval[cid] += state.classDrift[cid];
      approval[cid] = Math.round(clamp(approval[cid], 5, 100));
    }

    const classes = {};
    const classMods = {
      foodMult: 1, extractMult: 1, popGrowthMult: 1,
      craftMult: 1, webSynergyBonus: 0, buildCostMult: 1,
      goldMult: 1, goldCapMult: 1, contractMult: 1,
      knowledgeMult: 1, knowledgeCapMult: 1, specimenMult: 1
    };

    for (const def of DATA.SOCIAL_CLASSES) {
      const id = def.id;
      const clout = rawClout[id] / sumClout;
      const app = approval[id];
      const golden = unlocked && app >= 70;
      const tense = unlocked && app < 35 && clout >= 0.20;
      // 高话语权 + 高满意按 clout 缩放黄金红利
      const strength = golden ? (0.06 + clout * 0.36) * ((app - 60) / 40) : 0;

      if (golden) {
        if (id === 'labor') {
          classMods.foodMult *= (1 + strength * 0.65);
          classMods.extractMult *= (1 + strength * 0.55);
          classMods.popGrowthMult *= (1 + strength * 0.45);
        } else if (id === 'artisan') {
          classMods.craftMult *= (1 + strength * 0.75);
          classMods.webSynergyBonus += strength * 0.22;
          classMods.buildCostMult *= Math.max(0.88, 1 - strength * 0.25);
        } else if (id === 'merchant') {
          classMods.goldMult *= (1 + strength * 0.75);
          classMods.goldCapMult *= (1 + strength * 0.65);
          classMods.contractMult *= (1 + strength * 0.70);
        } else if (id === 'scholar') {
          classMods.knowledgeMult *= (1 + strength * 0.70);
          classMods.knowledgeCapMult *= (1 + strength * 0.60);
          classMods.specimenMult *= (1 + strength * 0.85);
        }
      }

      classes[id] = {
        id,
        name: profile.isAquatic && def.oceanName ? def.oceanName : def.name,
        clout: Math.round(clout * 1000) / 10, // 0..100 %
        approval: app,
        golden,
        tense,
        bonusPct: Math.round(strength * 65),
        bonusLabel: def.bonusLabel
      };
    }

    return { unlocked, classes, classMods };
  }

  // =========================================================================
  // 2. 老建筑纵向演化 + 高分化/非对称原料蠕变造价公式
  // =========================================================================
  function getBuildingCost(state, bldId, profile, civic, social) {
    const bld = DATA.BUILDING_BY_ID[bldId];
    if (!bld) return {};
    const count = state.buildings[bldId] || 0;
    const ev = DATA.getBuildingEvolutionInfo(bld, state.techs);
    const creepDelta = ev.creepDelta + profile.mods.costScaleDelta + PRESTIGE.getCreepDelta(state.prestige);
    const isHighTemp = ['kiln', 'bronze_smelter', 'blast_furnace', 'glass_works', 'steam_engine'].includes(bldId);
    const globalCostMult = profile.mods.buildCostMult *
      (civic ? civic.mods.buildCostMult : 1) *
      (social ? social.classMods.buildCostMult : 1) *
      (isHighTemp ? profile.mods.fireSmeltCostMult : 1);

    const out = {};
    for (const [rawRes, baseAmt] of Object.entries(bld.baseCost)) {
      let targetRes = rawRes;
      let amt = baseAmt;
      if (ev.costReplacements[rawRes]) {
        targetRes = ev.costReplacements[rawRes].to;
        amt = baseAmt * ev.costReplacements[rawRes].mult;
      }
      const rawScale = (bld.scaleMap && bld.scaleMap[rawRes]) || bld.costScale || 1.35;
      const effScale = Math.max(1.12, rawScale + creepDelta);
      let val = amt * Math.pow(effScale, count) * globalCostMult;
      if (targetRes === 'stone') val *= profile.mods.stoneBuildCostMult;
      out[targetRes] = Math.max(1, Math.round(val));
    }

    // 跨阈值追料（前易后难）
    if (bld.thresholdExtras) {
      for (const ex of bld.thresholdExtras) {
        if (count >= ex.fromCount && (!ex.reqTech || state.techs[ex.reqTech])) {
          const steps = count - ex.fromCount;
          const effScale = Math.max(1.12, (ex.scale || 1.35) + creepDelta);
          for (const [r, baseAmt] of Object.entries(ex.cost)) {
            const val = Math.max(1, Math.round(baseAmt * Math.pow(effScale, steps) * globalCostMult));
            out[r] = (out[r] || 0) + val;
          }
        }
      }
    }
    return out;
  }

  function getBuildingEffectiveEffects(bld, techs) {
    const ev = DATA.getBuildingEvolutionInfo(bld, techs);
    const eff = Object.assign({}, bld.effects || {});
    for (const [k, v] of Object.entries(ev.extraEffects)) {
      eff[k] = (eff[k] || 0) + v;
    }
    return { eff, ev };
  }

  // =========================================================================
  // 3. 科技成本（含实证样本破壁折扣！）与 分期工程成本
  // =========================================================================
  function getTechCost(state, techId, profile, civic) {
    const tech = DATA.TECH_BY_ID[techId];
    if (!tech) return {};
    const disc = (state.techBreakthroughs && state.techBreakthroughs[techId]) ? state.techBreakthroughs[techId] : 0;
    const out = {};
    for (const [r, v] of Object.entries(tech.cost || {})) {
      let val = v * profile.mods.techCostMult;
      if (r === 'knowledge') val *= (1 - clamp(disc, 0, 0.45));
      out[r] = Math.max(1, Math.round(val));
    }
    return out;
  }

  function getProjectStepCost(state, projectId, pctStep, civic) {
    const pr = DATA.PROJECT_BY_ID[projectId];
    if (!pr) return {};
    const ps = (state.projects && state.projects[projectId]) || { rank: 0, pct: 0 };
    const rankMult = Math.pow(pr.scale || 1.08, ps.rank || 0);
    const civicMult = (civic && civic.mods.projectCostMult) || 1.0;
    const actualPct = Math.min(pctStep, Math.max(0, 100 - (ps.pct || 0)));
    const ratio = actualPct / 100;
    const out = {};
    for (const [r, v] of Object.entries(pr.totalCost)) {
      out[r] = Math.max(1, Math.round(v * rankMult * civicMult * ratio));
    }
    return out;
  }

  // =========================================================================
  // 4. 人口上限、岗位槽位与 支柱② 物理仓容池 (m³) 动态配额计算
  // =========================================================================
  function computePopAndJobsCap(state, profile) {
    const b = state.buildings;
    let rawPopCap = 2;
    let artisanSlots = 1;
    let scholarSlots = 0;
    let minerSlots = 0;
    let coalMinerSlots = 0;
    let smelterSlots = 0;
    let bankerSlots = 0;
    let merchantSlots = 0;
    let soldierSlots = 0;

    for (const bld of DATA.BUILDINGS) {
      const cnt = b[bld.id] || 0;
      if (cnt <= 0) continue;
      const { eff } = getBuildingEffectiveEffects(bld, state.techs);
      if (eff.popCap) rawPopCap += eff.popCap * cnt;
      if (eff.artisanSlots) artisanSlots += eff.artisanSlots * cnt;
      if (eff.scholarSlots) scholarSlots += eff.scholarSlots * cnt;
      if (eff.minerSlots) minerSlots += eff.minerSlots * cnt;
      if (eff.coalMinerSlots) coalMinerSlots += eff.coalMinerSlots * cnt;
      if (eff.smelterSlots) smelterSlots += eff.smelterSlots * cnt;
      if (eff.bankerSlots) bankerSlots += eff.bankerSlots * cnt;
      if (eff.merchantSlots) merchantSlots += eff.merchantSlots * cnt;
      if (eff.soldierSlots) soldierSlots += eff.soldierSlots * cnt;
    }

    const popCap = Math.max(2, Math.round(rawPopCap * profile.mods.housingCapMult));
    return {
      popCap,
      jobCaps: {
        farmer: popCap,
        lumberjack: popCap,
        quarry: popCap,
        artisan: artisanSlots,
        scholar: scholarSlots,
        miner: minerSlots,
        coal_miner: coalMinerSlots,
        smelter: smelterSlots,
        banker: bankerSlots,
        merchant: merchantSlots,
        soldier: soldierSlots
      }
    };
  }

  function isBaseResUnlocked(state, resDef) {
    if (!resDef.unlockTech) return true;
    return !!state.techs[resDef.unlockTech];
  }

  function computeCaps(state, profile, civic, social) {
    const b = state.buildings;
    const projs = state.projects || {};
    const storeCrispr = PRESTIGE.getStorageMult(state.prestige);
    const wonderStone = (projs.wonder_stone && projs.wonder_stone.rank >= 1) ? 1 : 0;
    const wonderBronze = (projs.wonder_bronze && projs.wonder_bronze.rank >= 1) ? 1 : 0;
    const wonderIron = (projs.wonder_iron && projs.wonder_iron.rank >= 1) ? 1 : 0;

    // 1. 物理大宗仓容池（m³）
    let rawBulkVol = 280;
    let rawKnowCap = 45;
    let rawGoldCap = 240;

    for (const bld of DATA.BUILDINGS) {
      const cnt = b[bld.id] || 0;
      if (cnt <= 0) continue;
      const { eff } = getBuildingEffectiveEffects(bld, state.techs);
      if (eff.bulkVol) rawBulkVol += eff.bulkVol * cnt;
      if (eff.knowledgeCap) rawKnowCap += eff.knowledgeCap * cnt;
      if (eff.goldCap) rawGoldCap += eff.goldCap * cnt;
    }

    // 焦油防腐闭环仓容加成
    const portRoute = getActiveProcessRoute(state, 'port_glass_proc');
    const portCapBonus = (portRoute && portRoute.capBonus && (state.res.tar || 0) > 0.2) ? (1 + portRoute.capBonus) : 1.0;

    const totalBulkVol = Math.round(
      rawBulkVol *
      profile.mods.capMult *
      civic.mods.capMult *
      portCapBonus *
      (state.techs.continental_grid ? 1.18 : 1.0) *
      (wonderIron ? 1.22 : 1.0) *
      storeCrispr
    );

    // 2. 按「支柱② 战略配额盘 + 钉选资源」分配 m³（严格零和守恒！）
    const preset = DATA.STORAGE_PRESET_BY_ID[state.storagePreset] || DATA.STORAGE_PRESET_BY_ID.balanced;
    const pinned = state.pinnedResources || {};
    const activeOrderNeeds = new Set();
    for (const ord of (state.activeContracts || [])) {
      if (ord && ord.reqRes) activeOrderNeeds.add(ord.reqRes);
    }

    const bulkDefs = DATA.BASE_RESOURCES.filter(r => r.storageType === 'bulk' && isBaseResUnlocked(state, r));
    const weights = {};
    let sumW = 0;
    for (const r of bulkDefs) {
      let w = r.baseWeight || 1.0;
      if (preset.weights && preset.weights[r.id] !== undefined) w *= preset.weights[r.id];
      if (preset.dynamicOrderBoost && activeOrderNeeds.has(r.id)) w *= preset.dynamicOrderBoost;
      if (pinned[r.id]) w *= 2.35;
      weights[r.id] = w;
      sumW += w;
    }

    const caps = {};
    const allocatedVol = {};
    let usedVol = 0;
    for (const r of DATA.BASE_RESOURCES) {
      if (r.storageType === 'bulk') {
        if (!isBaseResUnlocked(state, r)) {
          caps[r.id] = 0;
          allocatedVol[r.id] = 0;
        } else {
          const shareVol = totalBulkVol * (weights[r.id] / Math.max(0.01, sumW));
          allocatedVol[r.id] = Math.round(shareVol);
          caps[r.id] = Math.max(45, Math.floor(shareVol / (r.vol || 1)));
          usedVol += (state.res[r.id] || 0) * (r.vol || 1);
        }
      }
    }

    // 3. 知识上限（5 类互补科研建筑 + 入馆实证样本 + 皇家大典分期工程 + 奇观 + 学者阶级）
    const archivedSpecTotal = Object.values(state.archivedSpecimens || {}).reduce((a, v) => a + (v || 0), 0);
    const encyRank = (projs.proj_encyclopedia && projs.proj_encyclopedia.rank) || 0;
    const specCapBonus = Math.min(16, archivedSpecTotal) * 45 + Math.min(24, Math.max(0, archivedSpecTotal - 16)) * 20;
    rawKnowCap += specCapBonus;
    caps.knowledge = Math.round(
      rawKnowCap *
      profile.mods.knowledgeCapMult *
      civic.mods.knowledgeCapMult *
      social.classMods.knowledgeCapMult *
      (1 + encyRank * 0.14) *
      (wonderStone ? 1.15 : 1.0) *
      (wonderIron ? 1.22 : 1.0) *
      storeCrispr
    );

    // 4. 金币上限（5 条金税建筑 + 民户票据 + 大运河分期工程 + 商贾阶级）
    const canalRank = (projs.proj_canal_toll && projs.proj_canal_toll.rank) || 0;
    const citizenSafeBonus = state.techs.civic_notes ? (state.pop || 0) * 35 : 0;
    caps.gold = Math.round(
      (rawGoldCap + citizenSafeBonus) *
      civic.mods.goldCapMult *
      social.classMods.goldCapMult *
      (1 + canalRank * 0.12) *
      (wonderBronze ? 1.25 : 1.0) *
      (wonderIron ? 1.22 : 1.0) *
      storeCrispr
    );

    return {
      caps,
      totalBulkVol,
      usedVol: Math.round(usedVol),
      allocatedVol
    };
  }

  // =========================================================================
  // 5. 支柱 ③ 产业网完整度 (0–100%) 与 三域生态红利
  // =========================================================================
  function getActiveProcessRoute(state, slotId) {
    const slot = DATA.PROCESS_SLOT_BY_ID[slotId];
    if (!slot) return null;
    if (slot.unlockTech && !state.techs[slot.unlockTech]) return null;
    const chosenId = (state.processRoutes && state.processRoutes[slotId]) || slot.defaultRoute;
    const r = slot.routes.find(x => x.id === chosenId && (!x.unlockTech || state.techs[x.unlockTech]));
    return r || slot.routes[0];
  }

  function computeIndustrialWeb(state, civic, social, capInfo) {
    if (!state.techs.pottery_kiln) {
      return {
        unlocked: false,
        integrity: 0,
        synergyMult: 1.0,
        links: [],
        wasteLoadVol: 0
      };
    }

    const masonryR = getActiveProcessRoute(state, 'masonry_proc');
    const agriR = getActiveProcessRoute(state, 'agri_proc');
    const charR = getActiveProcessRoute(state, 'charcoal_proc');
    const smeltR = getActiveProcessRoute(state, 'smelt_proc');
    const portR = getActiveProcessRoute(state, 'port_glass_proc');
    const scrubbers = state.buildings.scrubber_basin || 0;

    const links = [];
    let score = 38 + PRESTIGE.getWebBaseBonus(state.prestige) + (civic.mods.webIntegrityBonus || 0);
    if (state.projects && state.projects.wonder_iron && state.projects.wonder_iron.rank >= 1) score += 10;

    // 闭环 1：草木灰（焙烧/烧炭副产 → 灰肥农田 / 光学玻璃闭环）
    const ashProduced = (masonryR && masonryR.id === 'kiln_brick') || !!charR;
    const ashConsumed = (agriR && (agriR.id === 'ash_rotation' || agriR.id === 'intensive_terrace')) || (portR && portR.id === 'optical_closed_loop') || (state.buildings.glass_works || 0) > 0;
    if (ashProduced) {
      if (ashConsumed) {
        score += 18;
        links.push({ id: 'ash_loop', label: '草木灰 → 灰肥/玻璃闭环', status: 'closed' });
      } else {
        score -= 8;
        links.push({ id: 'ash_loop', label: '草木灰未闭环（滞留占仓）', status: 'open' });
      }
    }

    // 闭环 2：冶炼矿渣（青铜/高炉副产 → 矿渣火山灰水泥 / 洗涤站）
    if (state.techs.bronze_smelting) {
      const slagConsumed = (masonryR && masonryR.id === 'slag_cement_route') || scrubbers > 0;
      if (slagConsumed) {
        score += 20;
        links.push({ id: 'slag_loop', label: '冶炼矿渣 → 火山灰水泥闭环', status: 'closed' });
      } else {
        score -= 10;
        links.push({ id: 'slag_loop', label: '冶炼矿渣未闭环（污染水文且占仓）', status: 'open' });
      }
    }

    // 闭环 3：木/煤焦油（焖烧/焦化副产 → 河港防腐 / 光学双闭环 / 洗涤站）
    if (state.techs.retort_kiln && charR && (charR.id === 'retort_charcoal' || charR.id === 'coking_route')) {
      const tarConsumed = (portR && (portR.id === 'tar_waterproof' || portR.id === 'optical_closed_loop')) || scrubbers > 0;
      if (tarConsumed) {
        score += 16;
        links.push({ id: 'tar_loop', label: '木煤焦油 → 港务防腐闭环', status: 'closed' });
      } else {
        score -= 8;
        links.push({ id: 'tar_loop', label: '木煤焦油未闭环（滞留占仓）', status: 'open' });
      }
    }

    // 闭环 4：高纯硅砂与光学玻璃（Era 3）
    if (state.techs.optical_glass) {
      if ((state.buildings.glass_works || 0) > 0 && (state.buildings.observatory || 0) > 0) {
        score += 14;
        links.push({ id: 'optical_loop', label: '硅砂+灰碱 → 光学玻璃→观象/印刷', status: 'closed' });
      } else {
        links.push({ id: 'optical_loop', label: '光学玻璃链待接通', status: 'partial' });
      }
    }

    // 闭环 5：生态洗涤站主动兜底
    if (scrubbers > 0) {
      score += Math.min(14, scrubbers * 5);
    }

    // 检查废料堆积罚分（若废料积压超过对应上限 80%，说明闭环吃不完）
    let wasteLoadVol = 0;
    for (const wid of ['ash', 'slag', 'tar']) {
      const amt = state.res[wid] || 0;
      const cap = (capInfo.caps && capInfo.caps[wid]) || 0;
      const def = DATA.BASE_RES_BY_ID[wid];
      wasteLoadVol += amt * (def ? def.vol : 1);
      if (cap > 0 && amt > cap * 0.85) score -= 5;
    }

    const integrity = Math.round(clamp(score, 0, 100));
    const maxSynergy = 0.28 + (state.techs.continental_grid ? 0.12 : 0) + (civic.mods.webSynergyBonus || 0) + (social.classMods.webSynergyBonus || 0);
    const synergyMult = 1 + (integrity / 100) * maxSynergy;

    return {
      unlocked: true,
      integrity,
      synergyMult,
      links,
      wasteLoadVol: Math.round(wasteLoadVol),
      routes: { masonryR, agriR, charR, smeltR, portR }
    };
  }

  function computeEcoMultipliers(state, civic) {
    const eco = state.eco || { biomass: 82, hydro: 84, atmo: 88 };
    const greenBoost = civic.mods.ecoGreenBoost || 1.0;

    const biomassZone = eco.biomass >= 75 ? 'green' : (eco.biomass < 40 ? 'red' : 'yellow');
    const hydroZone = eco.hydro >= 75 ? 'green' : (eco.hydro < 40 ? 'red' : 'yellow');
    const atmoZone = eco.atmo >= 75 ? 'green' : (eco.atmo < 40 ? 'red' : 'yellow');

    return {
      zones: { biomass: biomassZone, hydro: hydroZone, atmo: atmoZone },
      foodLumberMult: biomassZone === 'green' ? (1 + 0.12 * greenBoost) : (biomassZone === 'red' ? 0.85 : 1.0),
      hydroExtractMult: hydroZone === 'green' ? (1 + 0.10 * greenBoost) : (hydroZone === 'red' ? 0.88 : 1.0),
      hydroTradeMult: hydroZone === 'green' ? (1 + 0.12 * greenBoost) : (hydroZone === 'red' ? 0.90 : 1.0),
      atmoObsMult: atmoZone === 'green' ? (1 + 0.28 * greenBoost) : (atmoZone === 'red' ? 0.80 : 1.0),
      bioSpecGreenBonus: biomassZone === 'green' ? 0.010 * greenBoost : 0,
      engSpecGreenBonus: atmoZone === 'green' ? 0.012 * greenBoost : 0
    };
  }

  // =========================================================================
  // 6. 实时市场价格（含景气波动 + 买卖滑点防止无限印钞！）
  // =========================================================================
  function getMarketPrices(state, profile, civic) {
    const shift = state.marketShift && DATA.MARKET_SHIFT_BY_ID[state.marketShift.id];
    const wharves = state.buildings.harbor_wharf || 0;
    const rateImprove = Math.min(0.28, wharves * 0.04);
    const buyDisc = (profile.mods.tradeDiscountMult || 1) * (civic.mods.tradeDiscountMult || 1) * (1 - rateImprove * 0.45);
    const sellBoost = 1 + rateImprove * 0.40;
    const prices = {};
    for (const r of DATA.BASE_RESOURCES) {
      if (!r.market) continue;
      const shiftMult = (shift && shift.res === r.id) ? shift.priceMult : 1.0;
      const bias = clamp((state.marketBias && state.marketBias[r.id]) || 0, -0.35, 0.65);
      const mid = r.basePrice * shiftMult * (1 + bias);
      // 严守买价恒大于卖价（至少 1.35× 价差），从数学上杜绝无限倒买倒卖印钞！
      const buy = Math.max(1, Math.round(mid * 1.28 * buyDisc * 10) / 10);
      const sell = Math.max(0.5, Math.min(buy * 0.72, Math.round(mid * 0.62 * sellBoost * 10) / 10));
      prices[r.id] = { buy, sell, mid: Math.round(mid * 10) / 10, shiftMult };
    }
    return prices;
  }

  // =========================================================================
  // 7. 士气与战力计算
  // =========================================================================
  function computeMorale(state, profile, civic, social) {
    const b = state.buildings;
    const projs = state.projects || {};
    const season = DATA.SEASONS[state.seasonIdx || 0];
    const weather = DATA.WEATHERS[state.weatherIdx || 0];
    const monRank = (projs.proj_civic_monument && projs.proj_civic_monument.rank) || 0;

    let cap = 106 + (b.amphitheatre || 0) * 4 + monRank * 2;
    let m = 100 + (profile.mods.moraleBonus || 0) + (civic.mods.moraleBonus || 0);
    m += (b.amphitheatre || 0) * 5;

    // 税率影响
    const taxPen = ((state.taxRate || 15) - 10) * 0.55 * (civic.mods.taxPenaltyMult || 1);
    m -= taxPen;

    // 天气与水栖豁免
    let wMorale = weather.morale || 0;
    if (wMorale < 0 && profile.mods.rainMoraleImmune && (weather.id === 'rain' || weather.id === 'storm')) {
      wMorale = 0;
    }
    m += wMorale;

    // 兵力压力（肉食族减半）
    const soldiers = (state.jobs && state.jobs.soldier) || 0;
    if (soldiers > 0) {
      m -= soldiers * 0.45 * (profile.mods.soldierMoralePenaltyMult || 1);
    }

    // 消费品供给与阶级整体凝聚
    if ((state.res.resin_goods || 0) >= 2) m += 4;
    if (social.unlocked) {
      const avgApp = (social.classes.labor.approval + social.classes.artisan.approval + social.classes.merchant.approval + social.classes.scholar.approval) / 4;
      m += (avgApp - 60) * 0.22;
    }

    // 饥荒重罚
    if ((state.res.food || 0) <= 0.1 && state.pop > 0) m -= 18;

    const raw = Math.round(m);
    const current = Math.round(clamp(m, 55, cap));
    // 士气转为产率乘区（100% -> 1.00，125% -> 1.18，70% -> 0.85）
    const prodMult = current >= 100 ? (1 + (current - 100) * 0.0072) : (1 - (100 - current) * 0.005);

    return { current, raw, cap, prodMult, season, weather };
  }

  function computeArmyPower(state, profile, civic) {
    const soldiers = (state.jobs && state.jobs.soldier) || 0;
    const garrisons = state.buildings.garrison || 0;
    const gEff = getBuildingEffectiveEffects(DATA.BUILDING_BY_ID.garrison, state.techs).eff;
    const techMult = 1 + (state.techs.bronze_smelting ? 0.35 : 0) + (state.techs.iron_smelting ? 0.45 : 0) + (state.techs.steel_crucible ? 0.35 : 0);
    const power = (soldiers * 6.5 + garrisons * (gEff.defenseFlat || 6)) * techMult * profile.mods.armyPowerMult * civic.mods.armyPowerMult;
    return Math.round(power * 10) / 10;
  }

  // =========================================================================
  // 8. 核心全量产耗计算（严格守恒 + 完整透明 breakdown 账本）
  // =========================================================================
  function computeRates(state, profile) {
    const b = state.buildings;
    const j = state.jobs;
    const t = state.techs;
    const projs = state.projects || {};
    const civic = computeCivicMods(state);
    const social = computeSocialClasses(state, civic, profile);
    const capInfo = computeCaps(state, profile, civic, social);
    const web = computeIndustrialWeb(state, civic, social, capInfo);
    const ecoM = computeEcoMultipliers(state, civic);
    const morale = computeMorale(state, profile, civic, social);
    const popInfo = computePopAndJobsCap(state, profile);
    const prices = getMarketPrices(state, profile, civic);

    const globalPreMult = PRESTIGE.getGlobalMult(state.prestige, state.challenges);
    const wonderStone = (projs.wonder_stone && projs.wonder_stone.rank >= 1) ? 1.06 : 1.0;
    const wonderBronze = (projs.wonder_bronze && projs.wonder_bronze.rank >= 1) ? 1.08 : 1.0;
    const wonderIron = (projs.wonder_iron && projs.wonder_iron.rank >= 1) ? 1.12 : 1.0;
    const wonderGlobal = wonderStone * wonderBronze * wonderIron;

    // 季节与天气乘区
    const season = morale.season;
    const weather = morale.weather;
    let seasonFoodMult = season.foodMult;
    if (season.id === 'winter') {
      if (profile.mods.winterImmune) seasonFoodMult = 1.0;
      else {
        const drop = (1 - seasonFoodMult) * profile.mods.winterPenaltyMult * (profile.mods.winterExtraCold ? 1.18 : 1.0);
        seasonFoodMult = Math.max(0.48, 1 - drop);
      }
    }
    if (weather.id === 'drought' && !profile.mods.droughtImmune) {
      seasonFoodMult *= (weather.foodMult || 0.84);
    }

    let weatherProdMult = weather.prodMult || 1.0;
    if (weatherProdMult < 1.0) {
      if (weather.id === 'storm' && profile.mods.snowImmune) weatherProdMult = 1.0;
      else weatherProdMult = 1 - (1 - weatherProdMult) * profile.mods.weatherPenaltyMult;
    }
    if (profile.mods.winterStormProdMult !== 1 && (season.id === 'winter' || weather.id === 'storm')) {
      weatherProdMult *= profile.mods.winterStormProdMult;
    }
    if (profile.mods.sunnyDayProdMult !== 1 && weather.id === 'sunny' && season.id === 'summer') {
      weatherProdMult *= profile.mods.sunnyDayProdMult;
    }
    if (profile.mods.cloudyRainProdMult !== 1 && (weather.id === 'cloudy' || weather.id === 'rain')) {
      weatherProdMult *= profile.mods.cloudyRainProdMult;
    }
    if (profile.mods.rainProdMult !== 1 && weather.id === 'rain') {
      weatherProdMult *= profile.mods.rainProdMult;
    }
    if (profile.mods.summerProdBonus && (season.id === 'summer' || season.id === 'spring')) {
      weatherProdMult *= (1 + profile.mods.summerProdBonus);
    }
    // 植物类群光合节律
    if (profile.cladeRuleId === 'plant_photosyn') {
      if (season.id === 'spring' || season.id === 'summer' || weather.id === 'sunny') {
        weatherProdMult *= profile.mods.sunnySeasonProdMult;
      } else if (season.id === 'winter' || weather.id === 'rain' || weather.id === 'storm') {
        weatherProdMult *= profile.mods.dimSeasonProdMult;
      }
    }

    const baseProdMult = globalPreMult * profile.mods.allProdMult * wonderGlobal * morale.prodMult * weatherProdMult;
    const workerEff = profile.mods.workerEffMult || 1.0;

    // 机械功率（严格守恒：水车纵向升维零燃料；蒸汽机必须实际烧煤才出功率！）
    const wmEff = getBuildingEffectiveEffects(DATA.BUILDING_BY_ID.watermill, t).eff;
    const waterPower = (b.watermill || 0) * (wmEff.mechPower || 0) * (season.waterMult || 1) * (weather.waterMult || 1) * (civic.mods.waterPowerMult || 1) * (ecoM.zones.hydro === 'green' ? 1.12 : 1.0);
    const steamCount = b.steam_engine || 0;
    const steamCoalNeed = steamCount * 0.75;
    const hasCoalForSteam = steamCount > 0 && ((state.res.coal || 0) >= 0.5);
    const steamActiveRatio = steamCount <= 0 ? 0 : (hasCoalForSteam ? 1.0 : 0.0);
    const steamPower = steamCount * 4.5 * steamActiveRatio;
    const totalMechPower = waterPower + steamPower;
    // 机械功率平滑放大采掘与加工（对数软上限防爆炸）
    const mechBoostMult = 1 + Math.min(0.55, Math.log1p(totalMechPower * 0.35) * 0.24);

    // 初始化产耗字典与透明账本
    const rates = {};
    const breakdown = {};
    const addRate = (resId, delta, label) => {
      if (!delta || Math.abs(delta) < 1e-6) return;
      rates[resId] = (rates[resId] || 0) + delta;
      if (!breakdown[resId]) breakdown[resId] = [];
      breakdown[resId].push({ label, delta: Math.round(delta * 100) / 100 });
    };

    const specimenRates = { geo: 0, bio: 0, eng: 0, soc: 0 };
    const ecoDelta = { biomass: 0.16, hydro: 0.18, atmo: 0.22 }; // 自然地球/海洋基础自净回复

    // ---------- A. 支柱 ① 地貌勘探激活节点产出 ----------
    const activeNodes = state.activeNodes || [];
    const nodeMults = profile.mods.nodeMults || {};
    const extractBaseMult = baseProdMult * civic.mods.extractMult * social.classMods.extractMult * ecoM.hydroExtractMult * mechBoostMult;
    for (const nid of activeNodes) {
      const node = DATA.SURVEY_NODE_BY_ID[nid];
      if (!node) continue;
      const mode = (state.nodeModes && state.nodeModes[nid]) || 'coarse';
      const yieldMap = mode === 'precision' ? node.precisionYield : node.coarseYield;
      for (const [rId, amt] of Object.entries(yieldMap)) {
        const def = DATA.BASE_RES_BY_ID[rId];
        if (def && def.unlockTech && !t[def.unlockTech]) continue;
        const affixM = nodeMults[rId] || 1.0;
        const rMult = (rId === 'food' ? profile.mods.foodMult * ecoM.foodLumberMult
          : rId === 'lumber' ? profile.mods.lumberMult * ecoM.foodLumberMult
          : rId === 'stone' ? profile.mods.stoneMult
          : (rId === 'copper' || rId === 'tin' || rId === 'iron_ore') ? profile.mods.oreMult
          : rId === 'coal' ? profile.mods.coalMult : 1.0);
        addRate(rId, amt * affixM * rMult * extractBaseMult, `地貌(${mode === 'precision' ? '精采' : '粗放'}):${profile.isAquatic ? node.oceanName : node.name}`);
      }
      if (mode === 'precision' && node.precisionSpecimen) {
        specimenRates[node.precisionSpecimen.id] += node.precisionSpecimen.rate;
      }
      const ecoMap = (node.ecoImpact && node.ecoImpact[mode]) || {};
      for (const [d, v] of Object.entries(ecoMap)) ecoDelta[d] += v;
    }

    // ---------- B. 食源与人口消耗（严守无 rations、四大类群真实分歧！） ----------
    const agriR = web.routes && web.routes.agriR;
    const ashReserve = t.optical_glass ? 18 : 2;
    const ashAvail = (state.res.ash || 0) >= ashReserve;
    const agriClosed = agriR && agriR.consumesWaste === 'ash' && ashAvail;
    const agriFoodMult = agriR ? (agriClosed ? agriR.foodMult : (agriR.consumesWaste ? 1.08 : agriR.foodMult)) : 1.0;
    if (agriClosed && agriR.wasteBurnPerSec) {
      addRate('ash', -agriR.wasteBurnPerSec, '灰肥轮作消纳');
    }
    if (agriR && agriR.ecoDelta) {
      for (const [d, v] of Object.entries(agriR.ecoDelta)) {
        ecoDelta[d] += (agriR.consumesWaste && !agriClosed && v > 0) ? v * 0.25 : v;
      }
    }

    const farmEff = getBuildingEffectiveEffects(DATA.BUILDING_BY_ID.farm, t).eff;
    const farmFoodMult = (1 + (b.irrigation || 0) * 0.10 + (b.watermill || 0) * 0.12) * agriFoodMult * profile.mods.foodMult * civic.mods.foodMult * social.classMods.foodMult * ecoM.foodLumberMult * seasonFoodMult * baseProdMult;
    const farmerPer = profile.cladeRuleId === 'carnivore_hunt'
      ? (1.32 * (1 + (b.hunting_camp || 0) * 0.16) * workerEff)
      : ((t.farming ? 1.45 * profile.mods.farmMult : 1.35) * (1 + (b.farm || 0) * 0.12) * workerEff);
    if ((j.farmer || 0) > 0) addRate('food', j.farmer * farmerPer * farmFoodMult, profile.cladeRuleId === 'carnivore_hunt' ? '围猎采食' : '农夫/采集');
    if ((b.farm || 0) > 0) addRate('food', b.farm * (farmEff.foodFlat || 0.65) * profile.mods.farmMult * farmFoodMult, '农田基产');
    if ((b.hunting_camp || 0) > 0) {
      const hMult = profile.mods.huntMult * profile.mods.huntBuildingMult * baseProdMult * profile.mods.foodMult;
      addRate('food', b.hunting_camp * 0.72 * hMult, '围猎营');
      if (t.hunting_craft) addRate('furs', b.hunting_camp * 0.34 * hMult, '围猎营');
    }
    if ((b.pasture || 0) > 0) {
      const pMult = profile.mods.huntBuildingMult * baseProdMult * profile.mods.foodMult;
      addRate('food', b.pasture * 1.15 * pMult, '蓄牧围栏');
      if (t.hunting_craft) addRate('furs', b.pasture * 0.48 * pMult, '蓄牧围栏');
      specimenRates.bio += b.pasture * 0.008;
    }

    // 类群结构规则：真菌腐殖、肉食卫士巡猎、植物根系矿化
    if (profile.mods.lumberFoodPerWorker > 0 && (j.lumberjack || 0) > 0) {
      addRate('food', j.lumberjack * profile.mods.lumberFoodPerWorker * baseProdMult, '菌丝腐殖(林)');
    }
    if (profile.mods.quarryFoodPerWorker > 0 && (j.quarry || 0) > 0) {
      addRate('food', j.quarry * profile.mods.quarryFoodPerWorker * baseProdMult, '菌丝腐殖(石)');
    }
    if (profile.mods.guardFoodPerFreeSoldier > 0 && (j.soldier || 0) > 0) {
      addRate('food', j.soldier * profile.mods.guardFoodPerFreeSoldier * profile.mods.huntMult * baseProdMult, '卫士巡猎');
      if (t.hunting_craft) addRate('furs', j.soldier * profile.mods.guardFursPerFreeSoldier * baseProdMult, '卫士巡猎');
    }
    if (profile.mods.sappyStoneBase > 0) {
      addRate('stone', (profile.mods.sappyStoneBase + (state.pop || 0) * profile.mods.sappyStonePerPop) * baseProdMult, '根系树脂矿化');
    }

    // 人口口粮消耗
    let consumeMult = profile.mods.foodConsumeMult * civic.mods.foodConsumeMult;
    if (weather.id === 'sunny') consumeMult *= profile.mods.sunnyFoodConsumeMult;
    if (weather.id === 'drought') consumeMult *= profile.mods.droughtFoodConsumeMult;
    const foodConsume = (state.pop || 0) * 0.62 * consumeMult;
    if (foodConsume > 0) addRate('food', -foodConsume, '人口口粮');

    // ---------- C. 林木、采石、矿井、煤矿 ----------
    const sawEff = getBuildingEffectiveEffects(DATA.BUILDING_BY_ID.sawmill, t).eff;
    const lumberMult = (1 + (b.lumber_camp || 0) * 0.10 + (b.sawmill || 0) * ((sawEff.lumberMultPct || 18) / 100)) * profile.mods.lumberMult * civic.mods.lumberMult * ecoM.foodLumberMult * extractBaseMult;
    if ((j.lumberjack || 0) > 0) addRate('lumber', j.lumberjack * 1.15 * workerEff * lumberMult, '伐木工');
    if ((b.lumber_camp || 0) > 0) addRate('lumber', b.lumber_camp * 0.78 * lumberMult, '伐木林营');
    if ((b.sawmill || 0) > 0) addRate('lumber', b.sawmill * 1.25 * lumberMult, '锯木工坊');
    if ((b.forest_nursery || 0) > 0) {
      addRate('lumber', b.forest_nursery * 1.10 * baseProdMult * ecoM.foodLumberMult, '育林复育场');
      ecoDelta.biomass += b.forest_nursery * 0.32;
      specimenRates.bio += b.forest_nursery * 0.006;
    }

    const qEff = getBuildingEffectiveEffects(DATA.BUILDING_BY_ID.quarry_pit, t).eff;
    const swEff = getBuildingEffectiveEffects(DATA.BUILDING_BY_ID.stone_works, t).eff;
    const stoneMult = (1 + (b.quarry_pit || 0) * 0.10 + (b.stone_works || 0) * 0.14) * profile.mods.stoneMult * extractBaseMult;
    if ((j.quarry || 0) > 0) addRate('stone', j.quarry * 1.05 * workerEff * stoneMult, '采石工');
    if ((b.quarry_pit || 0) > 0) {
      addRate('stone', b.quarry_pit * 0.68 * stoneMult, '浅层采石坑');
      if (qEff.clayFlat && t.pottery_kiln) addRate('clay', b.quarry_pit * qEff.clayFlat * stoneMult * (nodeMults.clay || 1), '采石筛分陶土');
    }
    if ((b.stone_works || 0) > 0) {
      addRate('stone', b.stone_works * 1.45 * stoneMult, '深层采石场');
      if (t.pottery_kiln) addRate('clay', b.stone_works * 0.62 * stoneMult * (nodeMults.clay || 1), '深层石场副产');
      if (swEff.silicaFlat && t.silica_sifting) addRate('silica', b.stone_works * swEff.silicaFlat * stoneMult * (nodeMults.silica || 1), '硅砂分选副产');
    }

    const mmEff = getBuildingEffectiveEffects(DATA.BUILDING_BY_ID.metal_mine, t).eff;
    const oreMult = profile.mods.oreMult * extractBaseMult;
    if ((j.miner || 0) > 0 && t.copper_mining) {
      addRate('copper', j.miner * 0.62 * workerEff * oreMult * (nodeMults.copper || 1), '金属矿工(铜)');
      if (t.tin_prospecting) addRate('tin', j.miner * 0.34 * workerEff * oreMult * (nodeMults.tin || 1), '金属矿工(锡)');
      if (t.iron_mining) addRate('iron_ore', j.miner * 0.68 * workerEff * oreMult * (nodeMults.iron_ore || 1), '金属矿工(铁)');
    }
    if ((b.metal_mine || 0) > 0) {
      addRate('copper', b.metal_mine * 0.42 * oreMult * (nodeMults.copper || 1), '铜锡矿井');
      if (mmEff.tinFlat && t.tin_prospecting) addRate('tin', b.metal_mine * mmEff.tinFlat * oreMult * (nodeMults.tin || 1), '矿井伴生锡');
      if (mmEff.ironOreFlat && t.iron_mining) addRate('iron_ore', b.metal_mine * mmEff.ironOreFlat * oreMult * (nodeMults.iron_ore || 1), '深井伴生铁');
    }

    const coalMult = profile.mods.coalMult * extractBaseMult * (nodeMults.coal || 1);
    if ((j.coal_miner || 0) > 0 && t.coal_mining) addRate('coal', j.coal_miner * 0.92 * workerEff * coalMult, '深井煤矿工');
    if ((b.coal_mine || 0) > 0) addRate('coal', b.coal_mine * 0.85 * coalMult, '深井煤矿');

    // 蒸汽机耗煤（严格守恒）
    if (steamActiveRatio > 0 && steamCoalNeed > 0) {
      addRate('coal', -steamCoalNeed * steamActiveRatio, '蒸汽机耗煤');
      ecoDelta.atmo -= steamCount * 0.55 * steamActiveRatio;
    }

    // ---------- D. 炭化/炼焦窑炉（严格守恒 + 满仓自动怠速，绝不空烧耗尽林木/原煤！） ----------
    const charR = web.routes && web.routes.charR;
    const kilns = b.kiln || 0;
    if (charR && kilns > 0 && t.charcoal_kiln) {
      const craftMultAll = baseProdMult * profile.mods.craftMult * civic.mods.craftMult * social.classMods.craftMult * web.synergyMult * mechBoostMult;
      const charFull = (state.res.charcoal || 0) >= (capInfo.caps.charcoal || 100) * 0.96;
      const runScale = kilns * (charFull ? 0.14 : 0.48) * craftMultAll;
      const inKey = Object.keys(charR.input)[0];
      const desiredNeed = charR.input[inKey] * runScale;
      const grossIn = Math.max(0, rates[inKey] || 0);
      const inStock = state.res[inKey] || 0;
      const inCap = capInfo.caps[inKey] || 200;
      // 严守：原料未达 70% 满仓前，炭窑最多占用当前毛产的 50%，绝不阻断木材/煤炭正常攒料建城！
      const maxAllowedBurn = inStock >= inCap * 0.70 ? desiredNeed : Math.max(0, grossIn * 0.50);
      const burnRatio = desiredNeed <= 0 ? 0 : clamp(maxAllowedBurn / desiredNeed, 0, 1);
      if (burnRatio > 0.02) {
        addRate(inKey, -desiredNeed * burnRatio, `炭窑:${charR.name}`);
        addRate('charcoal', charR.output.charcoal * runScale * burnRatio, `炭窑:${charR.name}`);
        if (charR.byproduct) {
          for (const [bp, bpAmt] of Object.entries(charR.byproduct)) {
            const bpDef = DATA.BASE_RES_BY_ID[bp];
            if (bpDef && bpDef.unlockTech && !t[bpDef.unlockTech]) continue;
            addRate(bp, bpAmt * runScale * burnRatio * (nodeMults[bp] || 1), `副产:${charR.name}`);
          }
        }
        if (charR.ecoDelta) {
          for (const [d, v] of Object.entries(charR.ecoDelta)) ecoDelta[d] += v * Math.min(3.0, kilns * 0.50) * burnRatio;
        }
      }
    }

    // ---------- E. 工坊/窑炉/高炉/玻璃窑 自动精制品产线（严格原料守恒 + 公平配额防饿死！） ----------
    const wsEff = getBuildingEffectiveEffects(DATA.BUILDING_BY_ID.workshop, t).eff;
    const craftYieldMult = PRESTIGE.getCraftYieldMult(state.prestige, state.challenges) * profile.mods.craftMult * civic.mods.craftMult * social.classMods.craftMult * web.synergyMult * (1 + (b.workshop || 0) * ((wsEff.craftEffPct || 8) / 100));
    const craftSpeedMult = PRESTIGE.getCraftSpeedMult(state.prestige) * profile.mods.craftSpeedMult * mechBoostMult * (t.thermodynamic_law ? 1.16 : 1.0);
    const masonryR = web.routes && web.routes.masonryR;
    const smeltR = web.routes && web.routes.smeltR;
    const portR = web.routes && web.routes.portR;

    // 焦油防腐闭环消耗
    const tarAvail = (state.res.tar || 0) >= 0.3;
    const portTarClosed = portR && portR.consumesWaste === 'tar' && tarAvail;
    if (portTarClosed && portR.wasteBurnPerSec) {
      addRate('tar', -portR.wasteBurnPerSec, '港务防腐消纳');
    }
    if (portR && portR.ecoDelta && (!portR.consumesWaste || portTarClosed)) {
      for (const [d, v] of Object.entries(portR.ecoDelta)) ecoDelta[d] += v;
    }

    // 洗涤生态站：主动回收矿渣/焦油并恢复生态
    if ((b.scrubber_basin || 0) > 0) {
      const sc = b.scrubber_basin;
      ecoDelta.hydro += sc * 0.45;
      ecoDelta.atmo += sc * 0.45;
      if ((state.res.slag || 0) > 1) addRate('slag', -Math.min(sc * 0.60, (state.res.slag || 0) * 0.25), '洗涤站回收');
      if ((state.res.tar || 0) > 1) addRate('tar', -Math.min(sc * 0.35, (state.res.tar || 0) * 0.25), '洗涤站回收');
    }
    if ((b.irrigation || 0) > 0) {
      ecoDelta.biomass += b.irrigation * 0.16;
      ecoDelta.hydro += b.irrigation * 0.14;
    }
    if ((b.watermill || 0) > 0) ecoDelta.hydro += b.watermill * 0.08;

    // 工匠精制（tools, fabric, pottery_brick, resin_goods, glass）按解锁公平平分产能，绝不让靠后产线饿死！
    const artisans = (j.artisan || 0) * workerEff;
    const activeArtisanLines = [];
    if (t.stone_tools) activeArtisanLines.push('tools');
    if (t.weaving_craft) activeArtisanLines.push('fabric');
    if (t.pottery_kiln) activeArtisanLines.push('pottery_brick');
    if (t.atelier_guild && (b.luxury_atelier || 0) > 0) activeArtisanLines.push('resin_goods');
    if (t.optical_glass && (b.glass_works || 0) > 0) activeArtisanLines.push('glass');

    if (artisans > 0 && activeArtisanLines.length > 0) {
      const share = artisans / activeArtisanLines.length;
      for (const cid of activeArtisanLines) {
        const cdef = DATA.CRAFT_RES_BY_ID[cid];
        let recipe = Object.assign({}, cdef.recipe);
        let lineMult = 1.0;
        let lineByproduct = null;

        if (cid === 'pottery_brick' && masonryR) {
          recipe = Object.assign({}, masonryR.brickInput);
          lineMult = masonryR.brickYield * (1 + (b.kiln || 0) * 0.22);
          lineByproduct = masonryR.byproduct;
          // 如果选了矿渣水泥但没矿渣，自动降级为普通石+陶土（绝不白嫖也不彻底停产！）
          if (masonryR.id === 'slag_cement_route' && (state.res.slag || 0) < 0.8) {
            recipe = { stone: 5, clay: 3 };
            lineMult = 1.0;
          } else if (masonryR.ecoDelta) {
            for (const [d, v] of Object.entries(masonryR.ecoDelta)) ecoDelta[d] += v;
          }
        } else if (cid === 'resin_goods') {
          lineMult = 0.75 + (b.luxury_atelier || 0) * 0.35;
        } else if (cid === 'glass') {
          lineMult = (0.70 + (b.glass_works || 0) * 0.40) * profile.mods.glassCraftMult * civic.mods.glassCraftMult * (portR && portR.glassBonus ? (1 + portR.glassBonus) : 1.0);
        }

        const baseOps = share * 0.16 * craftSpeedMult * lineMult;
        // 严格守恒检查：原料库存充裕(>=18)时全速加工；低库存时最多占用净产 45%，防工坊抽干基建原材！
        let affordRatio = 1.0;
        for (const [inR, needPerOp] of Object.entries(recipe)) {
          const totalNeed = needPerOp * baseOps;
          const stock = state.res[inR] || 0;
          if (stock < 18) {
            const safeFlow = Math.max(0, rates[inR] || 0) * 0.45 + stock * 0.15;
            affordRatio = Math.min(affordRatio, clamp(safeFlow / Math.max(0.01, totalNeed), 0, 1));
          }
        }
        if (affordRatio > 0.01) {
          const ops = baseOps * affordRatio;
          for (const [inR, needPerOp] of Object.entries(recipe)) {
            addRate(inR, -needPerOp * ops, `工坊制${cdef.name}`);
          }
          addRate(cid, ops * craftYieldMult, '工艺工坊');
          if (lineByproduct) {
            for (const [bp, bpAmt] of Object.entries(lineByproduct)) {
              addRate(bp, bpAmt * ops, `副产(${cdef.name})`);
            }
          }
        }
      }
    }

    // 冶金炉工产线（bronze, iron, steel — 严格消耗矿与燃料并按炉况产矿渣！）
    const smelters = (j.smelter || 0) * workerEff;
    const activeSmeltLines = [];
    if (t.bronze_smelting && (b.bronze_smelter || 0) > 0) activeSmeltLines.push('bronze');
    if (t.iron_smelting && (b.blast_furnace || 0) > 0) activeSmeltLines.push('iron');
    if (t.steel_crucible && (b.blast_furnace || 0) > 0) activeSmeltLines.push('steel');

    if (smelters > 0 && activeSmeltLines.length > 0 && smeltR) {
      const share = smelters / activeSmeltLines.length;
      const fuelM = smeltR.fuelCostMult || 1.0;
      const metalMult = craftYieldMult * profile.mods.metalCraftMult * civic.mods.metalCraftMult;
      const furnacePower = (b.bronze_smelter || 0) * 0.20 + (b.blast_furnace || 0) * 0.35;

      // 预先统计多条冶炼产线（如青铜+熟铁共享木炭、熟铁+精钢共享铁矿）的公平配额，杜绝靠后产线饿死！
      const smeltDemandCount = {};
      const smeltInitGross = {};
      for (const mid of activeSmeltLines) {
        const mdef = DATA.CRAFT_RES_BY_ID[mid];
        for (const inR of Object.keys(mdef.recipe)) {
          smeltDemandCount[inR] = (smeltDemandCount[inR] || 0) + 1;
          if (smeltInitGross[inR] === undefined) smeltInitGross[inR] = Math.max(0, rates[inR] || 0);
        }
      }

      for (const mid of activeSmeltLines) {
        const mdef = DATA.CRAFT_RES_BY_ID[mid];
        const recipe = {};
        for (const [inR, amt] of Object.entries(mdef.recipe)) {
          const isFuel = (inR === 'charcoal' || inR === 'coal');
          recipe[inR] = isFuel ? amt * fuelM : amt;
        }
        // 高炉热泉洁净流额外受益于水力机械功率
        const hydroBonus = (smeltR.id === 'hydro_reduction') ? (1 + Math.min(0.35, waterPower * 0.05)) : 1.0;
        const baseOps = share * 0.16 * craftSpeedMult * smeltR.smeltSpeedMult * (1 + furnacePower) * hydroBonus;

        // 严格守恒 + 低库存平滑留余：
        // 1) 绝不超出本产线分得的「库存份额 + 毛产份额」，彻底堵死 0 库存免费冶炼；
        // 2) 当燃料/矿石库存低于仓容 45% 且正在持续产出时，最多占用毛产份额的 72%，保留 28% 稳步入库供科技与建城。
        let affordRatio = 1.0;
        for (const [inR, needPerOp] of Object.entries(recipe)) {
          const totalNeed = needPerOp * baseOps;
          const cnt = smeltDemandCount[inR] || 1;
          const stock = state.res[inR] || 0;
          const stockShare = stock / cnt;
          const grossShare = (smeltInitGross[inR] || 0) / cnt;
          const inCap = capInfo.caps[inR] || 200;
          const strictMax = stockShare + grossShare;
          let allowed = strictMax;
          if (stock < inCap * 0.45) {
            allowed = grossShare > 0.04
              ? Math.min(strictMax, grossShare * 0.72)
              : Math.min(strictMax, Math.max(0, stockShare - 2) * 0.35);
          }
          if (allowed < totalNeed) {
            affordRatio = Math.min(affordRatio, clamp(allowed / Math.max(0.01, totalNeed), 0, 1));
          }
        }
        if (affordRatio > 0.01) {
          const ops = baseOps * affordRatio;
          for (const [inR, needPerOp] of Object.entries(recipe)) {
            addRate(inR, -needPerOp * ops, `冶炼${mdef.name}`);
          }
          addRate(mid, ops * metalMult, `冶金:${smeltR.name}`);
          // 稳定副产矿渣与可选硅砂/样本
          if (smeltR.slagPerSmelt) addRate('slag', ops * smeltR.slagPerSmelt, '冶炼矿渣副产');
          if (smeltR.silicaBonus && t.silica_sifting) addRate('silica', ops * smeltR.silicaBonus, '水力精炼副产硅砂');
          if (smeltR.geoSpecBonus) specimenRates.geo += smeltR.geoSpecBonus * affordRatio;
        }
      }
      if (smeltR.ecoDelta) {
        const scale = Math.min(3.0, ((b.bronze_smelter || 0) + (b.blast_furnace || 0)) * 0.45);
        for (const [d, v] of Object.entries(smeltR.ecoDelta)) ecoDelta[d] += v * scale;
      }
    }

    // ---------- F. 知识 5 类互补联动产率（彻底告别单一图书馆！） ----------
    if (t.oral_tradition) {
      const obsEff = getBuildingEffectiveEffects(DATA.BUILDING_BY_ID.observatory, t).eff;
      const encyRank = (projs.proj_encyclopedia && projs.proj_encyclopedia.rank) || 0;
      const archives = b.archive || 0;
      const prints = b.printing_hall || 0;

      // 印刷坊耗木严格守恒
      const printLumberNeed = prints * 0.65;
      const printActive = prints > 0 && ((state.res.lumber || 0) >= 0.5 || (rates.lumber || 0) > printLumberNeed);
      if (printActive) addRate('lumber', -printLumberNeed, '活字印刷耗纸木');

      // 学者单人产率 = 基础 × (1 + 档案馆×6% + 大典×8%) × (印刷坊 × 学者协同)
      const scholarAmp = 1 + archives * 0.06 + encyRank * 0.08 + (printActive ? prints * Math.max(1, j.scholar || 0) * 0.045 : 0);
      // 温和加法池，防后期知识指数失控
      const knowGlobalMult = globalPreMult * profile.mods.knowledgeMult * civic.mods.knowledgeMult * social.classMods.knowledgeMult * morale.prodMult * (t.thermodynamic_law ? 1.16 : 1.0);

      if ((j.scholar || 0) > 0) {
        addRate('knowledge', j.scholar * 0.72 * workerEff * scholarAmp * knowGlobalMult, '学者研学');
      }
      if ((b.hearth_circle || 0) > 0) addRate('knowledge', b.hearth_circle * 0.25 * knowGlobalMult, '口述学社');
      if ((b.academy || 0) > 0) addRate('knowledge', b.academy * 0.85 * knowGlobalMult, '城邦书院');
      if ((b.observatory || 0) > 0) {
        // 观象台直吃大气清晰度绿区红利 + 天气观测系数！
        const obsRate = b.observatory * (obsEff.astroKnow || 1.35) * ecoM.atmoObsMult * (weather.astroMult || 1.0) * knowGlobalMult;
        addRate('knowledge', obsRate, '天象观象台');
        specimenRates.eng += b.observatory * (obsEff.engSpecBonus || 0.015) * ecoM.atmoObsMult;
      }
      // 走廊「联合学社」持续换回异域知识
      let acadCorridors = 0;
      for (const pol of DATA.POLITIES) {
        const ps = state.polities && state.polities[pol.id];
        if (ps && !ps.unified && ps.posture === 'academic_exchange') acadCorridors++;
      }
      if (acadCorridors > 0) {
        addRate('knowledge', acadCorridors * (1.2 + state.era * 1.4) * knowGlobalMult, '走廊联合学社');
        specimenRates.soc += acadCorridors * 0.016;
      }
    }

    // ---------- G. 金币 5 条差异化创收链 ----------
    if (t.barter_law) {
      const goldGlobalMult = globalPreMult * profile.mods.goldMult * civic.mods.goldMult * social.classMods.goldMult * morale.prodMult;
      const taxRate = state.taxRate !== undefined ? state.taxRate : 15;
      const bankerAmp = 1 + (j.banker || 0) * 0.16 * workerEff;
      // 1. 税收 + 票号司账
      const taxIncome = (state.pop || 0) * (taxRate / 100) * 0.95 * bankerAmp * civic.mods.taxYieldMult * goldGlobalMult;
      if (taxIncome > 0) addRate('gold', taxIncome, '城邦税收与票号');
      // 2. 易物栈与掌柜商贸
      if ((b.barter_post || 0) > 0) addRate('gold', b.barter_post * 0.55 * goldGlobalMult, '易物商栈');
      if ((j.merchant || 0) > 0) {
        const portTarBoost = portTarClosed ? (1 + (portR.tradeBonus || 0)) : 1.0;
        addRate('gold', j.merchant * 1.35 * workerEff * profile.mods.tradeVolumeMult * ecoM.hydroTradeMult * portTarBoost * goldGlobalMult, '河海货港掌柜');
      }
      // 3. 精工消费品作坊现汇
      if ((b.luxury_atelier || 0) > 0) {
        addRate('gold', b.luxury_atelier * 1.8 * goldGlobalMult, '消费品作坊售汇');
      }
      // 4. 剧场广场按奇观 + 分期丰碑阶数收商旅文旅税！
      if ((b.amphitheatre || 0) > 0) {
        const monRank = (projs.proj_civic_monument && projs.proj_civic_monument.rank) || 0;
        const wRankTotal = ['wonder_stone', 'wonder_bronze', 'wonder_iron'].reduce((a, k) => a + ((projs[k] && projs[k].rank) || 0) * 4, 0);
        const tourRate = b.amphitheatre * 1.2 * (1 + wRankTotal * 0.25 + monRank * 0.18) * goldGlobalMult;
        addRate('gold', tourRate, '剧场奇观文旅税');
      }
      // 5. 走廊「商队控盘」持续顺差
      let tradeCorridors = 0;
      for (const pol of DATA.POLITIES) {
        const ps = state.polities && state.polities[pol.id];
        if (ps && !ps.unified && ps.posture === 'trade_monopoly') tradeCorridors++;
      }
      if (tradeCorridors > 0) {
        addRate('gold', tradeCorridors * (2.5 + state.era * 2.2) * profile.mods.tradeVolumeMult * goldGlobalMult, '走廊商队控盘');
        specimenRates.soc += tradeCorridors * 0.012;
      }
    }

    // ---------- H. 实证样本总产率（含高完整度产业网 + 绿区生态 + 法典/政体/阶级加成） ----------
    if (web.unlocked && web.integrity >= 70) {
      const webSpec = ((web.integrity - 65) / 35) * 0.016;
      specimenRates.geo += webSpec;
      specimenRates.eng += webSpec * 0.85;
    }
    specimenRates.bio += ecoM.bioSpecGreenBonus;
    specimenRates.eng += ecoM.engSpecGreenBonus;
    const specMult = 0.16 * civic.mods.specimenMult * social.classMods.specimenMult * PRESTIGE.getSpecimenMult(state.prestige);
    for (const k of Object.keys(specimenRates)) {
      specimenRates[k] = Math.round(specimenRates[k] * specMult * 10000) / 10000;
    }

    // ---------- I. 三域生态最终净变化率 ----------
    const harshEco = (state.challenges && state.challenges.harsh_ecology) ? 1.35 : 1.0;
    const applyEcoRegen = (raw, regenMult, drainMult) => raw >= 0 ? raw * regenMult : raw * drainMult * harshEco;
    ecoDelta.biomass = Math.round(applyEcoRegen(ecoDelta.biomass, civic.mods.ecoRegenMult * civic.mods.ecoBiomassRegenMult * profile.mods.ecoBiomassRegenMult, 1.0) * 100) / 100;
    ecoDelta.hydro = Math.round(applyEcoRegen(ecoDelta.hydro, civic.mods.ecoRegenMult * civic.mods.ecoHydroRegenMult, profile.mods.ecoHydroDrainMult) * 100) / 100;
    ecoDelta.atmo = Math.round(applyEcoRegen(ecoDelta.atmo, civic.mods.ecoRegenMult * civic.mods.ecoAtmoRegenMult, profile.mods.ecoAtmoDrainMult) * 100) / 100;

    return {
      rates,
      breakdown,
      specimenRates,
      ecoDelta,
      caps: capInfo.caps,
      storagePool: {
        totalBulkVol: capInfo.totalBulkVol,
        usedVol: capInfo.usedVol,
        allocatedVol: capInfo.allocatedVol
      },
      popInfo,
      civic,
      social,
      web,
      ecoM,
      morale,
      prices,
      mechPower: {
        water: Math.round(waterPower * 10) / 10,
        steam: Math.round(steamPower * 10) / 10,
        total: Math.round(totalMechPower * 10) / 10,
        boostMult: Math.round(mechBoostMult * 100) / 100
      },
      armyPower: computeArmyPower(state, profile, civic),
      maxCharterSlots: getMaxCharterSlots(state),
      maxActiveNodes: 2 + (t.copper_mining ? 1 : 0) + (t.tin_prospecting ? 1 : 0) + (t.iron_prospecting ? 1 : 0),
      maxCorridorSlots: (t.river_port ? 1 : 0) + (b.harbor_wharf || 0) + (profile.mods.freeTradeRoutes || 0) + (t.continental_grid ? 2 : 0),
      maxActiveContracts: (t.barter_law ? 1 : 0) + (t.river_port ? 1 : 0) + (civic.mods.extraOrders || 0)
    };
  }

  return {
    clamp,
    isEvoStructUnlocked,
    isEvoTechVisible,
    getEvoStructScale,
    getEvoStructCost,
    getEvoTechCost,
    getEvoBranchCost,
    getAwakenCost,
    computeEvoStats,
    getMaxCharterSlots,
    getActiveResonances,
    computeCivicMods,
    computeSocialClasses,
    getBuildingCost,
    getBuildingEffectiveEffects,
    getTechCost,
    getProjectStepCost,
    computePopAndJobsCap,
    isBaseResUnlocked,
    computeCaps,
    getActiveProcessRoute,
    computeIndustrialWeb,
    computeEcoMultipliers,
    getMarketPrices,
    computeMorale,
    computeArmyPower,
    computeRates
  };
});
