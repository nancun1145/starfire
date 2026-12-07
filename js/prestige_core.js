// 星火 · 跨时代声望与重置数学预埋核心（参考官方 Evolve Plasmids / Mastery / CRISPR 模型）
// 当前处于「首轮 0 声望」阶段：默认所有声望/专精/基因改造均为 0，接口严格返回中性值（0 / 1.0），
// 供史前 / 石器 / 青铜 / 铁器 4 个时代统一接入，后续上线重置界面即可无缝激活多周目体验。
(function () {
  'use strict';

  const STORAGE_KEY = 'starfire_prestige_v1';
  const LN_50 = Math.log(50);

  function createDefaultPrestige() {
    return {
      version: 1,
      embers: 0,       // 星火余烬（对应 Evolve Plasmids，对数软上限）
      phage: 0,        // 基因源质（对应 Evolve Phage，提高余烬软上限）
      masteryPct: 0,   // 成就专精百分比（对应 Evolve Mastery，0..200）
      resets: 0,       // 已完成重置周目数
      crispr: {
        creep: 0,      // 0..5：建筑涨价指数每级 -0.01（对应 Evolve Creep 1..5）
        store: 0,      // 0..4：仓储建筑空间折叠扩容（对应 Evolve Spatial Reasoning）
        crafty: 0,     // 0..3：1=自动工坊 2x 速度，2=1.5x 产出，3=2.0x 产出（对应 Artificer/Detail/Rigorous）
        evolve: 0,     // 0..4：1=史前 RNA/DNA 费用 -20%（对应 Morphogenesis）
        queue: 0       // 0..2：2=建造队列容量翻倍（对应 Architect）
      }
    };
  }

  function sanitize(raw) {
    const d = createDefaultPrestige();
    if (!raw || typeof raw !== 'object') return d;
    d.embers = Math.max(0, Number(raw.embers) || 0);
    d.phage = Math.max(0, Number(raw.phage) || 0);
    d.masteryPct = Math.max(0, Number(raw.masteryPct) || 0);
    d.resets = Math.max(0, Math.floor(Number(raw.resets) || 0));
    const c = raw.crispr || {};
    d.crispr.creep = Math.max(0, Math.min(5, Math.floor(Number(c.creep) || 0)));
    d.crispr.store = Math.max(0, Math.min(4, Math.floor(Number(c.store) || 0)));
    d.crispr.crafty = Math.max(0, Math.min(3, Math.floor(Number(c.crafty) || 0)));
    d.crispr.evolve = Math.max(0, Math.min(4, Math.floor(Number(c.evolve) || 0)));
    d.crispr.queue = Math.max(0, Math.min(2, Math.floor(Number(c.queue) || 0)));
    return d;
  }

  let cache = createDefaultPrestige();
  try {
    const rawStr = localStorage.getItem(STORAGE_KEY);
    if (rawStr) cache = sanitize(JSON.parse(rawStr));
  } catch (_) {}

  function getState() {
    return cache;
  }

  function setState(next, persist) {
    cache = sanitize(next);
    if (persist) {
      try { localStorage.setItem(STORAGE_KEY, JSON.stringify(cache)); } catch (_) {}
    }
    return cache;
  }

  // 严格复刻 Evolve plasmidBonus()：对数增长 + 250+phage 软上限（首轮 embers=0 -> 0）
  function getEmberBonus() {
    const P = cache.embers || 0;
    if (P <= 0) return 0;
    const cap = 250 + (cache.phage || 0);
    const below = (p) => Math.round((Math.log(p + 50) - LN_50) * 100000) / 100000 / 2.888;
    if (P <= cap) return below(P);
    return below(cap) + Math.log2(P + 1 - cap) / 250;
  }

  // 全局产出倍率（首轮 = 1.0）
  function getGlobalMult() {
    const eb = getEmberBonus();
    const mp = (cache.masteryPct || 0) / 100;
    return (1 + eb) * (1 + mp);
  }

  // 建筑涨价指数减免（首轮 = 0；Creep 1..5 -> -0.01..-0.05）
  function getCreepDelta() {
    return -0.01 * (cache.crispr.creep || 0);
  }

  // 仓储建筑扩容倍率（复刻 Evolve Spatial Reasoning；首轮 = 1.0）
  function getStorageMult() {
    const lv = cache.crispr.store || 0;
    if (lv <= 0) return 1.0;
    const P = cache.embers || 0;
    const Ph = cache.phage || 0;
    if (lv === 1) return 1 + P / 2500;
    if (lv === 2) return 1 + P / 1666;
    if (lv === 3) return 1 + P / 1250;
    return 1 + (P + Ph) / 1250;
  }

  // 自动工匠加工速度倍率（首轮 = 1.0；Artificer = 2.0）
  function getCraftSpeedMult() {
    return (cache.crispr.crafty || 0) >= 1 ? 2.0 : 1.0;
  }

  // 自动工匠成品效率倍率（首轮 = 1.0；含余烬 1/8 + 专精 + Detail/Rigorous）
  function getCraftYieldMult() {
    const eb = getEmberBonus();
    const mp = (cache.masteryPct || 0) / 100;
    const lv = cache.crispr.crafty || 0;
    const crisprMult = lv >= 3 ? 2.0 : (lv >= 2 ? 1.5 : 1.0);
    return (1 + eb / 8) * (1 + mp) * crisprMult;
  }

  // 史前时代重置加速接口（首轮均为 1.0）
  function getEvoCostMult() {
    return (cache.crispr.evolve || 0) >= 1 ? 0.80 : 1.0;
  }

  function getEvoRapidMult() {
    return (cache.resets || 0) >= 1 ? 2.0 : 1.0;
  }

  // 队列上限倍率（首轮 = 1）
  function getQueueMult() {
    return (cache.crispr.queue || 0) >= 2 ? 2 : 1;
  }

  // 预估首轮/多周目重置可获得的星火余烬（复刻 Evolve MAD 几何知识梯 + 150 软上限）
  function estimateResetEmbers(totalPop, totalKnowledgeSpent, challengeStars) {
    const popPart = Math.round(Math.max(0, totalPop || 0) / 3);
    let kPart = 0;
    let rem = Math.max(0, totalKnowledgeSpent || 0);
    let step = 10000;
    while (rem >= step && kPart < 120) {
      rem -= step;
      kPart += 1;
      step *= 1.12;
    }
    const starMults = [1.0, 1.05, 1.12, 1.25, 1.45];
    const stars = Math.max(0, Math.min(4, Math.floor(challengeStars || 0)));
    const raw = Math.round((popPart + kPart) * starMults[stars]);
    const cap = Math.floor(150 * (1 + stars / 8));
    if (raw <= cap) return raw;
    const ov = raw - cap;
    return cap + Math.floor((ov / (ov + cap)) * cap);
  }

  window.STARFIRE_PRESTIGE = {
    STORAGE_KEY,
    getState,
    setState,
    getEmberBonus,
    getGlobalMult,
    getCreepDelta,
    getStorageMult,
    getCraftSpeedMult,
    getCraftYieldMult,
    getEvoCostMult,
    getEvoRapidMult,
    getQueueMult,
    estimateResetEmbers
  };
})();
