// 星火 Sim Core V2 · 纯逻辑星火重置（Prestige / Ascension）与 CRISPR 元成长核心
// 0 localStorage 依赖；严格支持首轮 0 声望返回中性值（0 / 1.0），并在 Era 3 末接通 T1 临界星火重置与多周目闭环。
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(require('../data/mechanics'));
  } else {
    root.STARFIRE_V2 = root.STARFIRE_V2 || {};
    root.STARFIRE_V2.prestige = factory(root.STARFIRE_V2.mechanics);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (mechanics) {
  'use strict';

  const LN_50 = Math.log(50);

  function createDefaultPrestige() {
    return {
      version: 2,
      embers: 0,           // 星火余烬（对应 Evolve Plasmids，对数软上限）
      phage: 0,            // 基因源质（对应 Evolve Phage，T2 方舟预留）
      darkSparks: 0,       // 奇点暗能（T3 跨宇宙预留）
      masteryPct: 0,       // 成就专精百分比（按物种/挑战星级永久累计）
      resets: 0,
      completedSpecies: {}, // { [speciesId]: maxChallengeStars (0..4) }
      unlockedTiers: {},    // { T1_CRITICAL: count, ... }
      crispr: {
        creep: 0,   // 0..5：建筑涨价 -0.01/级
        store: 0,   // 0..4：仓容折叠扩容
        crafty: 0,  // 0..3：1=2x速, 2=1.5x效, 3=2.0x效
        queue: 0,   // 0..2：1=+2格, 2=队列容量×2
        evolve: 0   // 0..4：史前成本与速度加速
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
    return d;
  }

  // Evolve 对数软上限余烬加成（embers=0 -> 0）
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
    return -0.01 * ((p && p.crispr && p.crispr.creep) || 0);
  }

  function getStorageMult(p) {
    const lv = (p && p.crispr && p.crispr.store) || 0;
    if (lv <= 0) return 1.0;
    const P = (p && p.embers) || 0;
    const Ph = (p && p.phage) || 0;
    if (lv === 1) return 1 + P / 2500;
    if (lv === 2) return 1 + P / 1666;
    if (lv === 3) return 1 + P / 1250;
    return 1 + (P + Ph) / 1250;
  }

  function getCraftSpeedMult(p) {
    return ((p && p.crispr && p.crispr.crafty) || 0) >= 1 ? 2.0 : 1.0;
  }

  function getCraftYieldMult(p, activeChallenges) {
    if (!p) return 1.0;
    const eb = getEmberBonus(p, activeChallenges);
    const mp = (p.masteryPct || 0) / 100;
    const lv = (p.crispr && p.crispr.crafty) || 0;
    const crisprMult = lv >= 3 ? 2.0 : (lv >= 2 ? 1.5 : 1.0);
    return (1 + eb / 8) * (1 + mp) * crisprMult;
  }

  function getQueueBonus(p) {
    return ((p && p.crispr && p.crispr.queue) || 0) >= 1 ? 2 : 0;
  }

  function getQueueMult(p) {
    return ((p && p.crispr && p.crispr.queue) || 0) >= 2 ? 2 : 1;
  }

  function countChallengeStars(activeChallenges) {
    if (!activeChallenges || typeof activeChallenges !== 'object') return 0;
    let n = 0;
    for (const cm of mechanics.CHALLENGE_MODS) {
      if (activeChallenges[cm.id]) n++;
    }
    return n;
  }

  // 估算重置奖励（复刻 Evolve MAD 几何知识梯 + 人口 + 奇观/一统加成 + 150 软上限）
  function estimateResetReward(state, tierId) {
    const tier = mechanics.PRESTIGE_TIERS[tierId || 'T1_CRITICAL'];
    if (!tier || tier.implemented === false) {
      return { eligible: false, reason: '该重置阶位尚未开放', embers: 0, masteryGain: 0, stars: 0 };
    }
    const eligible = !!(state.techs && state.techs[tier.unlockTech]);
    const totalPop = Math.max(0, state.pop || 0) + Math.max(0, (state.jobs && state.jobs.soldier) || 0);
    const totalKnow = Math.max(0, (state.stats && state.stats.knowledgeSpent) || 0);

    const popPart = Math.round(totalPop / 2.2);
    let kPart = 0;
    let rem = totalKnow;
    let step = 6500;
    while (rem >= step && kPart < 140) {
      rem -= step;
      kPart += 1;
      step *= 1.10;
    }
    const wonderStages = (state.wonders.stone || 0) + (state.wonders.bronze || 0) + (state.wonders.iron || 0);
    const milestoneBonus = Math.round(wonderStages * 1.5 + (state.unified ? 12 : 0));

    const stars = countChallengeStars(state.challenges);
    const starMults = [1.0, 1.08, 1.18, 1.32, 1.50];
    const raw = Math.round((popPart + kPart + milestoneBonus) * starMults[stars]);
    const cap = Math.floor(150 * (1 + stars / 6));
    let embers = raw;
    if (raw > cap) {
      const ov = raw - cap;
      embers = cap + Math.floor((ov / (ov + cap)) * cap);
    }

    // 成就专精增量：首次完成物种给 +1.5%，按挑战星级每提高 1 星额外 +0.5%（最高 +3.5%/物种）
    const spId = state.origin && state.origin.speciesId;
    const prevStars = (state.prestige && state.prestige.completedSpecies && state.prestige.completedSpecies[spId] !== undefined)
      ? state.prestige.completedSpecies[spId]
      : -1;
    let masteryGain = 0;
    if (prevStars < 0) {
      masteryGain = 1.5 + stars * 0.5;
    } else if (stars > prevStars) {
      masteryGain = (stars - prevStars) * 0.5;
    }

    return {
      eligible,
      tierId: tier.id,
      stars,
      embers: eligible ? Math.max(15, embers) : 0,
      masteryGain: eligible ? Math.round(masteryGain * 100) / 100 : 0,
      breakdown: { popPart, kPart, milestoneBonus, starMult: starMults[stars] }
    };
  }

  function applyPrestigeReset(prevPrestige, state, tierId) {
    const p = sanitizePrestige(prevPrestige);
    const reward = estimateResetReward(state, tierId);
    if (!reward.eligible) {
      return { ok: false, reason: '尚未达成重置前置科技', prestige: p, reward };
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
    countChallengeStars,
    estimateResetReward,
    applyPrestigeReset,
    buyCrisprUpgrade
  };
});
