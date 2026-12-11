// 星火 Sim Core V3 · 纯逻辑星火重置（Prestige / Ascension）与 CRISPR 元成长核心
// 0 localStorage 依赖；首轮 0 声望严格返回中性值（0 / 1.0），Era 3 末接通 T1 临界星火重置与多周目闭环
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(require('../data/mechanics'));
  } else {
    root.STARFIRE_V3 = root.STARFIRE_V3 || {};
    root.STARFIRE_V3.prestige = factory(root.STARFIRE_V3.mechanics);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (mechanics) {
  'use strict';

  const LN_50 = Math.log(50);

  function createDefaultPrestige() {
    return {
      version: 3,
      embers: 0,
      phage: 0,
      darkSparks: 0,
      masteryPct: 0,
      resets: 0,
      completedSpecies: {},
      unlockedTiers: {},
      crispr: {
        creep: 0,        // 0..5：建筑蠕变 -0.015/级
        store: 0,        // 0..4：物理仓容与上限折叠扩容
        crafty: 0,       // 0..3：1=1.5x速, 2=1.35x效, 3=1.75x效
        queue: 0,        // 0..2：1=+2格, 2=×2
        evolve: 0,       // 0..4：Era 0 演化加速与 DNA 减费
        web_mastery: 0   // 0..3：产业网基准 +6%/级 & 实证样本 +20%/级
      }
    };
  }

  function sanitizePrestige(raw) {
    const d = createDefaultPrestige();
    if (!raw || typeof raw !== 'object') return d;
    d.embers = Math.max(0, Math.floor(Number(raw.embers) || 0));
    d.phage = Math.max(0, Math.floor(Number(raw.phage) || 0));
    d.darkSparks = Math.max(0, Math.floor(Number(raw.darkSparks) || 0));
    d.masteryPct = Math.max(0, Number(raw.masteryPct) || 0);
    d.resets = Math.max(0, Math.floor(Number(raw.resets) || 0));
    if (raw.completedSpecies && typeof raw.completedSpecies === 'object') {
      for (const [sp, stars] of Object.entries(raw.completedSpecies)) {
        d.completedSpecies[sp] = Math.max(0, Math.min(4, Math.floor(Number(stars) || 0)));
      }
    }
    if (raw.unlockedTiers && typeof raw.unlockedTiers === 'object') {
      for (const [k, v] of Object.entries(raw.unlockedTiers)) {
        d.unlockedTiers[k] = Math.max(0, Math.floor(Number(v) || 0));
      }
    }
    const c = raw.crispr || {};
    d.crispr.creep = Math.max(0, Math.min(5, Math.floor(Number(c.creep) || 0)));
    d.crispr.store = Math.max(0, Math.min(4, Math.floor(Number(c.store) || 0)));
    d.crispr.crafty = Math.max(0, Math.min(3, Math.floor(Number(c.crafty) || 0)));
    d.crispr.queue = Math.max(0, Math.min(2, Math.floor(Number(c.queue) || 0)));
    d.crispr.evolve = Math.max(0, Math.min(4, Math.floor(Number(c.evolve) || 0)));
    d.crispr.web_mastery = Math.max(0, Math.min(3, Math.floor(Number(c.web_mastery) || 0)));
    return d;
  }

  function getEmberBonus(p, activeChallenges) {
    if (!p) return 0;
    if (activeChallenges && activeChallenges.no_ember_prod) return 0;
    const P = p.embers || 0;
    if (P <= 0) return 0;
    const cap = 250 + (p.phage || 0);
    const below = (val) => Math.round((Math.log(val + 50) - LN_50) * 100000) / 100000 / 2.888;
    if (P <= cap) return below(P);
    return below(cap) + Math.log2(P + 1 - cap) / 250;
  }

  function getGlobalMult(p, activeChallenges) {
    if (!p) return 1.0;
    const eb = getEmberBonus(p, activeChallenges);
    const mp = (p.masteryPct || 0) / 100;
    return (1 + eb) * (1 + mp);
  }

  function getCreepDelta(p) {
    return -0.015 * ((p && p.crispr && p.crispr.creep) || 0);
  }

  function getStorageMult(p) {
    const lv = (p && p.crispr && p.crispr.store) || 0;
    if (lv <= 0) return 1.0;
    const P = (p && p.embers) || 0;
    const Ph = (p && p.phage) || 0;
    if (lv === 1) return 1 + P / 2200;
    if (lv === 2) return 1 + P / 1500;
    if (lv === 3) return 1 + P / 1100;
    return 1 + (P + Ph) / 1050;
  }

  function getCraftSpeedMult(p) {
    return ((p && p.crispr && p.crispr.crafty) || 0) >= 1 ? 1.50 : 1.0;
  }

  function getCraftYieldMult(p, activeChallenges) {
    if (!p) return 1.0;
    const eb = getEmberBonus(p, activeChallenges);
    const mp = (p.masteryPct || 0) / 100;
    const lv = (p.crispr && p.crispr.crafty) || 0;
    const crisprMult = lv >= 3 ? 1.75 : (lv >= 2 ? 1.35 : 1.0);
    return (1 + eb / 8) * (1 + mp) * crisprMult;
  }

  function getQueueBonus(p) {
    return ((p && p.crispr && p.crispr.queue) || 0) >= 1 ? 2 : 0;
  }

  function getQueueMult(p) {
    return ((p && p.crispr && p.crispr.queue) || 0) >= 2 ? 2 : 1;
  }

  function getEvoSpeedMult(p) {
    const lv = (p && p.crispr && p.crispr.evolve) || 0;
    return 1 + lv * 0.40;
  }

  function getEvoCostMult(p) {
    const lv = (p && p.crispr && p.crispr.evolve) || 0;
    return Math.max(0.40, 1 - lv * 0.15);
  }

  function getWebBaseBonus(p) {
    return ((p && p.crispr && p.crispr.web_mastery) || 0) * 6;
  }

  function getSpecimenMult(p) {
    return 1 + ((p && p.crispr && p.crispr.web_mastery) || 0) * 0.20;
  }

  function countChallengeStars(activeChallenges) {
    if (!activeChallenges || typeof activeChallenges !== 'object') return 0;
    let n = 0;
    for (const cm of mechanics.CHALLENGE_MODS) {
      if (activeChallenges[cm.id]) n++;
    }
    return n;
  }

  function estimateResetReward(state, tierId) {
    const tier = mechanics.PRESTIGE_TIERS[tierId || 'T1_CRITICAL'];
    if (!tier || tier.implemented === false) {
      return { eligible: false, reason: '该重置阶位尚未开放', embers: 0, masteryGain: 0, stars: 0 };
    }
    const eligible = !!(state.techs && state.techs[tier.unlockTech]);
    const totalPop = Math.max(0, state.pop || 0) + Math.max(0, (state.jobs && state.jobs.soldier) || 0);
    const totalKnow = Math.max(0, (state.stats && state.stats.knowledgeSpent) || 0);

    const popPart = Math.round(totalPop / 2.0);
    let kPart = 0;
    let rem = totalKnow;
    let step = 4800;
    while (rem >= step && kPart < 140) {
      rem -= step;
      kPart += 1;
      step *= 1.10;
    }

    const projs = state.projects || {};
    const wonderStages = ['wonder_stone', 'wonder_bronze', 'wonder_iron']
      .reduce((acc, pid) => acc + ((projs[pid] && projs[pid].rank >= 1) ? 4 : Math.floor(((projs[pid] && projs[pid].pct) || 0) / 25)), 0);
    const unifiedCount = Object.values(state.polities || {}).filter(p => p && p.unified).length;
    const milestoneBonus = Math.round(wonderStages * 1.8 + (unifiedCount >= 3 ? 14 : unifiedCount * 3));

    const stars = countChallengeStars(state.challenges);
    const starMults = [1.0, 1.10, 1.22, 1.36, 1.55];
    const raw = Math.round((popPart + kPart + milestoneBonus) * starMults[stars]);
    const cap = Math.floor(150 * (1 + stars / 6));
    let embers = raw;
    if (raw > cap) {
      const ov = raw - cap;
      embers = cap + Math.floor((ov / (ov + cap)) * cap);
    }

    const spId = state.origin && state.origin.speciesId;
    const prevStars = (state.prestige && state.prestige.completedSpecies && state.prestige.completedSpecies[spId] !== undefined)
      ? state.prestige.completedSpecies[spId]
      : -1;
    let masteryGain = 0;
    if (prevStars < 0) masteryGain = 1.5 + stars * 0.5;
    else if (stars > prevStars) masteryGain = (stars - prevStars) * 0.5;

    return {
      eligible,
      tierId: tier.id,
      stars,
      embers: eligible ? Math.max(25, embers) : 0,
      masteryGain: eligible ? Math.round(masteryGain * 100) / 100 : 0,
      breakdown: { popPart, kPart, milestoneBonus, starMult: starMults[stars] }
    };
  }

  function applyPrestigeReset(prevPrestige, state, tierId) {
    const p = sanitizePrestige(prevPrestige);
    const reward = estimateResetReward(state, tierId);
    if (!reward.eligible) {
      return { ok: false, reason: '尚未达成临界星火点火前置科技', prestige: p, reward };
    }
    p.embers += reward.embers;
    p.masteryPct = Math.round((p.masteryPct + reward.masteryGain) * 100) / 100;
    p.resets += 1;
    p.unlockedTiers[reward.tierId] = (p.unlockedTiers[reward.tierId] || 0) + 1;
    const spId = state.origin && state.origin.speciesId;
    if (spId) {
      const prev = p.completedSpecies[spId] !== undefined ? p.completedSpecies[spId] : -1;
      p.completedSpecies[spId] = Math.max(prev, reward.stars);
    }
    return { ok: true, prestige: p, reward };
  }

  function buyCrisprUpgrade(prestige, upgradeId) {
    const p = sanitizePrestige(prestige);
    const def = mechanics.CRISPR_BY_ID[upgradeId];
    if (!def) return { ok: false, reason: '未知 CRISPR 改造项', prestige: p };
    const curLv = p.crispr[upgradeId] || 0;
    if (curLv >= def.maxLevel) return { ok: false, reason: '已升至最高级', prestige: p };
    const cost = def.costs[curLv];
    if (p.embers < cost) return { ok: false, reason: `星火余烬不足（需 ${cost}）`, prestige: p };
    p.embers -= cost;
    p.crispr[upgradeId] = curLv + 1;
    return { ok: true, cost, newLevel: p.crispr[upgradeId], prestige: p };
  }

  return {
    createDefaultPrestige,
    sanitizePrestige,
    getEmberBonus,
    getGlobalMult,
    getCreepDelta,
    getStorageMult,
    getCraftSpeedMult,
    getCraftYieldMult,
    getQueueBonus,
    getQueueMult,
    getEvoSpeedMult,
    getEvoCostMult,
    getWebBaseBonus,
    getSpecimenMult,
    countChallengeStars,
    estimateResetReward,
    applyPrestigeReset,
    buyCrisprUpgrade
  };
});
