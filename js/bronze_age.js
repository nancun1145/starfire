// 星火 · 第 2 时代（青铜时代 · 城邦与商路）核心模拟引擎、持久 DOM 界面、政商外交与存档系统
(function () {
  'use strict';

  const SHARED = window.STARFIRE_SHARED;
  const DATA = window.STARFIRE_BRONZE_DATA;

  function getPrestige() {
    const P = window.STARFIRE_PRESTIGE;
    if (P) return P;
    return {
      getGlobalMult: () => 1.0,
      getCreepDelta: () => 0.0,
      getStorageMult: () => 1.0,
      getCraftSpeedMult: () => 1.0,
      getCraftYieldMult: () => 1.0,
      getQueueMult: () => 1
    };
  }

  // 安全降级：若 Wave 2 视窗脚本尚未载入，则使用无害空实现防止任何抛错
  const NOOP_SCENE = {
    init() {},
    render() {},
    resize() {},
    enterZone() { return false; },
    exitToOverview() {},
    getActiveZone() { return 'overview'; },
    getZoneList() { return DATA ? DATA.ZONES.map(z => z.id) : []; },
    spawnInteractiveHint() {},
    triggerZoneReveal() {},
    resetProgressionTracker() {},
    getDebugInfo() { return { stub: true, activeZone: 'overview' }; }
  };
  const SCENE = window.STARFIRE_BRONZE_SCENE || NOOP_SCENE;

  const SAVE_KEY = 'starfire_era2_v1';
  const ERA1_HANDOFF_KEY = 'starfire_era1_handoff';
  const ERA1_SAVE_KEY = 'starfire_era1_v1';
  const ERA0_HANDOFF_KEY = 'starfire_era0_handoff';
  const ERA0_SAVE_KEY = 'starfire_era0_v5';
  const ERA2_HANDOFF_KEY = 'starfire_era2_handoff';
  const SAVE_VERSION = 1;

  // =========================================================================
  // 1. 轻量合成音效引擎
  // =========================================================================
  const AudioFX = {
    ctx: null,
    muted: false,
    ensure() {
      if (this.muted) return null;
      if (!this.ctx) {
        const Ctx = window.AudioContext || window.webkitAudioContext;
        if (Ctx) this.ctx = new Ctx();
      }
      if (this.ctx && this.ctx.state === 'suspended') this.ctx.resume().catch(() => {});
      return this.ctx;
    },
    tap(freq = 440, dur = 0.055, type = 'triangle', vol = 0.036) {
      const ctx = this.ensure();
      if (!ctx) return;
      const t = ctx.currentTime;
      const osc = ctx.createOscillator();
      const g = ctx.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freq, t);
      osc.frequency.exponentialRampToValueAtTime(freq * 1.14, t + dur);
      g.gain.setValueAtTime(vol, t);
      g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      osc.connect(g);
      g.connect(ctx.destination);
      osc.start(t);
      osc.stop(t + dur);
    },
    chord() {
      [392, 493.88, 587.33, 783.99].forEach((f, i) => {
        setTimeout(() => this.tap(f, 0.16, 'triangle', 0.038), i * 55);
      });
    },
    alert() {
      [310, 240].forEach((f, i) => {
        setTimeout(() => this.tap(f, 0.15, 'square', 0.024), i * 110);
      });
    }
  };

  // =========================================================================
  // 2. 状态初始化与存档辅助
  // =========================================================================
  function createZeroBuildings() {
    const out = {};
    for (const b of DATA.BUILDINGS) out[b.id] = 0;
    return out;
  }

  function createZeroJobs() {
    const out = {};
    for (const j of DATA.JOBS) out[j.id] = 0;
    return out;
  }

  function createZeroTradeRoutes() {
    return { food: 0, lumber: 0, stone: 0, copper: 0, tin: 0 };
  }

  function createFreshNeighbors() {
    const out = {};
    for (const nb of DATA.NEIGHBORS) {
      out[nb.id] = {
        status: 'neutral', // 'neutral' | 'allied' | 'tributary'
        rel: nb.rel,
        intel: 0,
        cooldown: 0
      };
    }
    return out;
  }

  function normalizeBronzeOrigin(raw, sourceLabel) {
    const base = SHARED.normalizeOrigin(raw, sourceLabel);
    if (!base) return null;
    const src = (raw && raw.era1Result) ? raw.era1Result : raw;
    if (src && typeof src === 'object') {
      if (Number.isFinite(Number(src.wonderStage))) {
        base.era1WonderStage = Math.max(0, Math.min(4, Math.floor(Number(src.wonderStage))));
      } else if (Number.isFinite(Number(src.era1WonderStage))) {
        base.era1WonderStage = Math.max(0, Math.min(4, Math.floor(Number(src.era1WonderStage))));
      }
      if (src.wonderName) base.era1WonderName = String(src.wonderName);
      else if (src.era1WonderName) base.era1WonderName = String(src.era1WonderName);
      if (src.era === 1) base.fromEra1 = true;
    }
    return base;
  }

  function createFreshState(origin) {
    const norm = normalizeBronzeOrigin(origin) || normalizeBronzeOrigin({ speciesId: 'homo_sapiens', habitat: 'valley' });
    const prof = DATA.getTribeProfile(norm);
    const buildings = createZeroBuildings();
    buildings.mudbrick_house = 1; // 初始 1 座民居 -> 3 人口上限

    const jobs = createZeroJobs();
    jobs.farmer = 1;
    jobs.lumberjack = 1;

    const firstTechName = DATA.getTechDisplay(DATA.TECH_BY_ID.tin_prospecting, prof).name;
    const wonderBonusFood = (norm.era1WonderStage >= 4) ? 12 : 0;

    return {
      version: SAVE_VERSION,
      started: true,
      origin: norm,
      resources: {
        food: 24 + wonderBonusFood,
        lumber: 18,
        stone: 16,
        copper: 6,
        tin: 0,
        gold: 0,
        knowledge: 0
      },
      crafts: { bronze: 0, brick: 0, linen: 0 },
      buildings,
      techs: {},
      wonderStage: 0,
      pop: 2,
      popProgress: 0,
      peakPop: 2,
      jobs,
      defaultJob: 'farmer',
      artisanFocus: 'auto', // 'auto' | 'brick' | 'linen'
      taxRate: 0,           // 解锁 tax_law 后自动调为 20%
      gov: 'anarchy',       // 'anarchy' | 'autocracy' | 'democracy' | 'oligarchy' | 'theocracy'
      govCooldown: 0,
      tradeRoutes: createZeroTradeRoutes(),
      neighbors: createFreshNeighbors(),
      mercBoostTimer: 0,
      warWearyTimer: 0,
      queue: [],
      queueTimer: 0,
      totalDays: 1,
      dayTimer: 0,
      seasonProgress: 0.15,
      weatherId: 'sunny',
      weatherTimer: 0,
      festivalTimer: 0,
      festivalCooldown: 0,
      foundryBoostTimer: 0,
      artisanBoostTimer: 0,
      canalBoostTimer: 0,
      granaryAirTimer: 0,
      drillBoostTimer: 0,
      hotspotCooldowns: {},
      doctrines: { fork_expansion: null, fork_order: null },
      activeEvent: null,
      eventCooldown: 95,
      eventHistory: [],
      eventBuffs: [],
      lastStarving: false,
      raid: { phase: 'none', id: '', name: '', zone: 'frontier', power: 0, manualHits: 0, remaining: 0, maxTime: 0, sprite: '', nextIn: 170 },
      era2Completed: false,
      era2Result: null,
      ceremonyShown: false,
      logs: [
        {
          id: 1,
          day: 1,
          cat: 'milestone',
          text: prof.isAquatic
            ? `🌊 【${norm.speciesName}】在${norm.habitatName}立起青铜时代首座深海礁邦！2 位先驱各司其职，先研究「${firstTechName}」开启深海青铜铸造。`
            : `🏛 【${norm.speciesName}】在${norm.habitatName}立起青铜时代首座城邦！2 位先驱各司其职，先研究「${firstTechName}」开启青铜熔铸。`
        }
      ],
      nextLogId: 2,
      lastSavedAt: Date.now()
    };
  }

  let state = createFreshState({ speciesId: 'homo_sapiens', habitat: 'valley' });
  let cachedOriginSig = '';
  let cachedMods = null;
  let cachedProfile = null;

  let activeTab = 'build';
  let bulkMult = 1;
  let speedMult = 1;
  let paused = false;
  let queueMode = false;
  let logFilter = 'all';
  let badgesVisible = true;
  let stageExpanded = false;
  let hoveredKey = null;
  let hoveredFn = null;
  let lastRates = null;

  // 持久 DOM 签名守卫（绝不在 100ms 刷新时破坏按钮/滑块 DOM）
  const sig = {
    baseRes: '',
    craftRes: '',
    wonder: '',
    quickTech: '',
    buildings: '',
    jobs: '',
    artisanFocus: '',
    gov: '',
    doctrines: '',
    market: '',
    tradeRoutes: '',
    neighbors: '',
    techTree: '',
    traits: '',
    queue: '',
    logs: '',
    zoneNav: '',
    eventBuffs: ''
  };

  function originSig(o) {
    if (!o) return '';
    return `${o.speciesId}|${o.habitat}|${(o.imprints || []).join(',')}|${(o.crisesSurvived || []).join(',')}|w${o.era1WonderStage || 0}`;
  }

  function getMods() {
    const s = originSig(state.origin);
    if (s !== cachedOriginSig || !cachedMods) {
      cachedOriginSig = s;
      cachedMods = DATA.computeTraitModifiers(state.origin);
      cachedProfile = DATA.getTribeProfile(state.origin);
    }
    return cachedMods;
  }

  function getProfile() {
    getMods();
    return cachedProfile;
  }

  function fmt(n) {
    if (!isFinite(n)) return '0';
    const abs = Math.abs(n);
    if (abs >= 1e6) return (n / 1e6).toFixed(2) + 'M';
    if (abs >= 1e4) return (n / 1e3).toFixed(1) + 'K';
    if (abs >= 100) return Math.floor(n).toString();
    return Number(n.toFixed(1)).toString();
  }

  function fmtRate(r) {
    if (!isFinite(r) || Math.abs(r) < 0.005) return '0/s';
    const sign = r > 0 ? '+' : '';
    return `${sign}${Math.abs(r) >= 10 ? r.toFixed(1) : r.toFixed(2)}/s`;
  }

  function getResName(resId) {
    const p = getProfile();
    if (p.resNames[resId]) return p.resNames[resId];
    if (p.craftNames[resId]) return p.craftNames[resId];
    const br = DATA.BASE_RES_BY_ID[resId];
    if (br) return p.isAquatic ? br.oceanName : br.defaultName;
    const cr = DATA.CRAFT_RES_BY_ID[resId];
    return cr ? (p.isAquatic ? cr.oceanName : cr.defaultName) : resId;
  }

  function getBldName(bldId) {
    const p = getProfile();
    return (p.buildingNames && p.buildingNames[bldId]) || (DATA.BUILDING_BY_ID[bldId] && DATA.BUILDING_BY_ID[bldId].defaultName) || bldId;
  }

  function getBldDesc(bldId) {
    const p = getProfile();
    return (p.buildingDescs && p.buildingDescs[bldId]) || (DATA.BUILDING_BY_ID[bldId] && DATA.BUILDING_BY_ID[bldId].desc) || '';
  }

  function getBldShortFx(bldId) {
    const p = getProfile();
    return (p.buildingShortFx && p.buildingShortFx[bldId]) || (DATA.BUILDING_BY_ID[bldId] && DATA.BUILDING_BY_ID[bldId].effectShort) || '';
  }

  function getJobName(jobId) {
    const p = getProfile();
    return (p.jobNames && p.jobNames[jobId]) || (DATA.JOB_BY_ID[jobId] && DATA.JOB_BY_ID[jobId].defaultName) || jobId;
  }

  function getJobDesc(jobId) {
    const p = getProfile();
    return (p.jobDescs && p.jobDescs[jobId]) || (DATA.JOB_BY_ID[jobId] && DATA.JOB_BY_ID[jobId].desc) || '';
  }

  function getCraftDesc(craftId) {
    const p = getProfile();
    return (p.craftDescs && p.craftDescs[craftId]) || (DATA.CRAFT_RES_BY_ID[craftId] && DATA.CRAFT_RES_BY_ID[craftId].desc) || '';
  }

  function getTechView(tech) {
    return DATA.getTechDisplay(tech, getProfile());
  }

  function getGovView(govId) {
    const g = DATA.GOV_BY_ID[govId] || DATA.GOV_BY_ID.anarchy;
    return DATA.getGovDisplay(g, getProfile());
  }

  function getNeighborView(nbId) {
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    return DATA.getNeighborDisplay(nb, getProfile());
  }

  function isBaseResUnlocked(resId) {
    if (resId === 'food' || resId === 'lumber' || resId === 'stone' || resId === 'copper') return true;
    if (resId === 'tin') return !!state.techs.tin_prospecting;
    if (resId === 'knowledge') return !!state.techs.clay_tablets;
    if (resId === 'gold') return !!state.techs.coinage;
    return false;
  }

  function isCraftUnlocked(craftId) {
    const cr = DATA.CRAFT_RES_BY_ID[craftId];
    return !!(cr && state.techs[cr.unlockTech]);
  }

  function getResourceStock(id) {
    if (DATA.BASE_RES_BY_ID[id]) return state.resources[id] || 0;
    if (DATA.CRAFT_RES_BY_ID[id]) return state.crafts[id] || 0;
    return 0;
  }

  function addResource(id, delta) {
    if (DATA.BASE_RES_BY_ID[id]) {
      const cap = getResourceCap(id);
      state.resources[id] = Math.max(0, Math.min(cap, (state.resources[id] || 0) + delta));
    } else if (DATA.CRAFT_RES_BY_ID[id]) {
      state.crafts[id] = Math.max(0, (state.crafts[id] || 0) + delta);
    }
  }

  // =========================================================================
  // 3. 确定性数值公式（库容、人口、税率士气耦合、商路价格、军力、产出、理念与事件修正）
  // =========================================================================
  function getDoctrineMods() {
    const out = {
      routeCapBonus: 0,
      tradeDiscountMult: 1.0,
      taxBonus: 0,
      armyMult: 1.0,
      oreMult: 1.0,
      buildCostMult: 1.0,
      highTaxPenMult: 1.0,
      knowledgeMult: 1.0,
      craftYieldBonus: 0,
      moraleDelta: 0,
      maxMoraleBonus: 0,
      wonderCostMult: 1.0,
      maxTaxDelta: 0
    };
    const picked = state.doctrines || {};
    for (const fork of (DATA.DOCTRINES || [])) {
      const cid = picked[fork.id];
      if (!cid) continue;
      const ch = DATA.DOCTRINE_CHOICE_BY_ID && DATA.DOCTRINE_CHOICE_BY_ID[cid];
      if (!ch || !ch.mods) continue;
      const m = ch.mods;
      if (m.routeCapBonus) out.routeCapBonus += m.routeCapBonus;
      if (m.tradeDiscountMult) out.tradeDiscountMult *= m.tradeDiscountMult;
      if (m.taxBonus) out.taxBonus += m.taxBonus;
      if (m.armyMult) out.armyMult *= m.armyMult;
      if (m.oreMult) out.oreMult *= m.oreMult;
      if (m.buildCostMult) out.buildCostMult *= m.buildCostMult;
      if (m.highTaxPenMult) out.highTaxPenMult *= m.highTaxPenMult;
      if (m.knowledgeMult) out.knowledgeMult *= m.knowledgeMult;
      if (m.craftYieldBonus) out.craftYieldBonus += m.craftYieldBonus;
      if (m.moraleDelta) out.moraleDelta += m.moraleDelta;
      if (m.maxMoraleBonus) out.maxMoraleBonus += m.maxMoraleBonus;
      if (m.wonderCostMult) out.wonderCostMult *= m.wonderCostMult;
      if (m.maxTaxDelta) out.maxTaxDelta += m.maxTaxDelta;
    }
    return out;
  }

  function getEventBuffTotals() {
    const out = {
      oreMult: 1.0,
      stoneMult: 1.0,
      armyMult: 1.0,
      craftSpeedMult: 1.0,
      foodMult: 1.0,
      moraleDelta: 0,
      popGrowthMult: 1.0,
      knowledgeMult: 1.0,
      tradeVolMult: 1.0,
      buyDiscMult: 1.0,
      globalBonus: 0,
      taxBonus: 0
    };
    const buffs = Array.isArray(state.eventBuffs) ? state.eventBuffs : [];
    for (const b of buffs) {
      if (!b || (b.timer || 0) <= 0 || !b.mods) continue;
      const m = b.mods;
      if (m.oreMult) out.oreMult *= m.oreMult;
      if (m.stoneMult) out.stoneMult *= m.stoneMult;
      if (m.armyMult) out.armyMult *= m.armyMult;
      if (m.craftSpeedMult) out.craftSpeedMult *= m.craftSpeedMult;
      if (m.foodMult) out.foodMult *= m.foodMult;
      if (m.moraleDelta) out.moraleDelta += m.moraleDelta;
      if (m.popGrowthMult) out.popGrowthMult *= m.popGrowthMult;
      if (m.knowledgeMult) out.knowledgeMult *= m.knowledgeMult;
      if (m.tradeVolMult) out.tradeVolMult *= m.tradeVolMult;
      if (m.buyDiscMult) out.buyDiscMult *= m.buyDiscMult;
      if (m.globalBonus) out.globalBonus += m.globalBonus;
      if (m.taxBonus) out.taxBonus += m.taxBonus;
    }
    return out;
  }

  function getMaxTaxRate() {
    if (!state.techs.tax_law) return 0;
    const doc = getDoctrineMods();
    const base = state.gov === 'oligarchy' ? 55 : 40;
    return Math.max(20, base + (doc.maxTaxDelta || 0));
  }

  function getTradeRouteCap() {
    if (!state.techs.trade_routes) return 0;
    const wharves = state.buildings.harbor_wharf || 0;
    if (wharves < 1) return 0;
    let cap = wharves * 2;
    if (state.techs.sailing_rig) cap += 1;
    if ((state.wonderStage || 0) >= 2) cap += 2;
    if (state.techs.celestial_navigation) cap += 2;
    if (state.techs.maritime_charts) cap += 1;
    cap += (getDoctrineMods().routeCapBonus || 0);
    return cap;
  }

  function getUsedTradeRoutes() {
    let sum = 0;
    for (const k of ['food', 'lumber', 'stone', 'copper', 'tin']) {
      sum += Math.abs(Math.trunc(state.tradeRoutes[k] || 0));
    }
    return sum;
  }

  function getTradeDiscountMult() {
    const mods = getMods();
    const doc = getDoctrineMods();
    const evb = getEventBuffTotals();
    let mult = (mods.tradeDiscountMult || 1.0) * (doc.tradeDiscountMult || 1.0) * (evb.buyDiscMult || 1.0);
    if (state.gov === 'oligarchy') mult *= 0.82;
    if (state.techs.standard_weights) mult *= 0.90;
    if (state.techs.sailing_rig) mult *= 0.90;
    if (state.techs.maritime_charts) mult *= 0.94;
    const spyGuilds = state.buildings.spy_guild || 0;
    if (spyGuilds > 0) mult *= Math.max(0.75, 1 - spyGuilds * 0.05);
    const alliedCount = DATA.NEIGHBORS.filter(n => state.neighbors[n.id]?.status === 'allied').length;
    if (alliedCount > 0) mult *= Math.max(0.76, 1 - alliedCount * 0.06);
    return Math.max(0.45, mult);
  }

  function getTradeSellBonusMult() {
    let mult = 1.0;
    if (state.gov === 'oligarchy') mult *= 1.12;
    if (state.techs.standard_weights) mult *= 1.12;
    return mult;
  }

  function getMarketUnitPrice(resId, side) {
    const def = DATA.BASE_RES_BY_ID[resId];
    if (!def || !def.tradeable) return 0;
    if (side === 'buy') {
      return Math.max(0.3, Number((def.marketBuy * getTradeDiscountMult()).toFixed(2)));
    }
    // 防双向套利：卖价严格低于买价的 75%
    const buyP = Math.max(0.3, def.marketBuy * getTradeDiscountMult());
    const rawSell = def.marketSell * getTradeSellBonusMult();
    return Math.max(0.15, Number(Math.min(buyP * 0.65, rawSell).toFixed(2)));
  }

  function getResourceCap(resId) {
    const def = DATA.BASE_RES_BY_ID[resId];
    if (!def) return Infinity;
    const mods = getMods();
    const b = state.buildings;
    const t = state.techs;
    const ws = state.wonderStage || 0;
    const storeMult = getPrestige().getStorageMult();

    let cap = def.baseCap;
    const mkt = b.market_plaza || 0;
    const wharf = b.harbor_wharf || 0;
    const granary = b.silo_granary || 0;
    const granMult = t.granary_accounting ? 1.15 : 1.0;
    const mine = b.copper_tin_mine || 0;
    const foundry = b.bronze_foundry || 0;
    const kiln = b.brick_kiln || 0;
    const bank = b.treasury_bank || 0;
    const lib = b.scribe_library || 0;
    const furnace = b.high_furnace || 0;

    if (resId === 'food') {
      cap += (granary * 340 * granMult + mkt * 90 + wharf * 130) * storeMult;
    } else if (resId === 'lumber') {
      cap += (granary * 130 * granMult + mkt * 90 + wharf * 130) * storeMult;
    } else if (resId === 'stone') {
      cap += (granary * 130 * granMult + kiln * 120 + mine * 130 + mkt * 90 + wharf * 130) * storeMult;
    } else if (resId === 'copper') {
      cap += (mine * 120 + foundry * 90 + furnace * 180 + mkt * 90 + wharf * 130) * storeMult;
    } else if (resId === 'tin') {
      cap += (mine * 110 + foundry * 80 + furnace * 160 + mkt * 90 + wharf * 130) * storeMult;
    } else if (resId === 'gold') {
      cap += (mkt * 160 + bank * 380 + wharf * 180) * storeMult;
    } else if (resId === 'knowledge') {
      const libMult = t.grand_library ? 1.35 : 1.0;
      cap += (lib * 220 * libMult + furnace * 200) * storeMult + (ws >= 3 ? 200 : 0);
    }

    if (resId !== 'knowledge' && resId !== 'gold') {
      if (t.city_fortification) cap *= 1.12;
      if (t.standard_weights) cap *= 1.15;
      if (t.lime_mortar) cap *= 1.12;
    }
    if (resId === 'gold') {
      if (t.royal_vault) cap *= 1.15;
      if (t.celestial_navigation) cap *= 1.20;
    }
    if (resId === 'knowledge') {
      if (t.hieroglyph_archive) cap *= 1.18;
      if (t.calendar_astronomy) cap *= 1.20;
      cap *= mods.knowledgeCapMult;
    }

    cap *= mods.capMult;
    return Math.round(cap);
  }

  function getPopCap() {
    const houses = state.buildings.mudbrick_house || 0;
    const villas = state.buildings.courtyard_villa || 0;
    const raw = houses * 3 + villas * 7;
    if (raw <= 0) return 0;
    return Math.max(2, Math.round(raw * getMods().housingCapMult));
  }

  function getJobCap(jobId) {
    const j = DATA.JOB_BY_ID[jobId];
    if (!j) return 0;
    if (j.uncapped) return Infinity;
    if (Array.isArray(j.capBuildings)) {
      return j.capBuildings.reduce((acc, cb) => acc + (state.buildings[cb.id] || 0) * (cb.per || 1), 0);
    }
    return 0;
  }

  function isJobVisible(jobId) {
    const j = DATA.JOB_BY_ID[jobId];
    if (!j) return false;
    if (!j.unlockTech) return true;
    return !!state.techs[j.unlockTech];
  }

  function getQueueCap() {
    const mult = getPrestige().getQueueMult();
    return Math.max(1, Math.round((5 + (getMods().queueCapBonus || 0)) * mult));
  }
  const getMaxQueue = getQueueCap;

  function getSeasonProgress() {
    const sp = Number(state.seasonProgress);
    if (!Number.isFinite(sp)) return 0.15;
    return ((sp % 4) + 4) % 4;
  }

  function getSeason() {
    const idx = Math.floor(getSeasonProgress()) % DATA.SEASONS.length;
    return DATA.SEASONS[idx];
  }

  function getDayInSeason() {
    return Math.floor((getSeasonProgress() % 1) * DATA.DAYS_PER_SEASON) + 1;
  }

  function getWeather() {
    return DATA.WEATHERS[state.weatherId] || DATA.WEATHERS.sunny;
  }

  function computeMorale(starvingOverride) {
    const mods = getMods();
    const prof = getProfile();
    const doc = getDoctrineMods();
    const evb = getEventBuffTotals();
    const weather = getWeather();
    const b = state.buildings;
    const j = state.jobs;
    const t = state.techs;
    const ws = state.wonderStage || 0;

    const parts = [];
    let posTotal = 100;
    let negTotal = 0;
    parts.push('基础 100%');

    if (mods.moraleBonus > 0) {
      posTotal += mods.moraleBonus;
      parts.push(`特质 +${mods.moraleBonus}%`);
    } else if (mods.moraleBonus < 0) {
      negTotal += Math.abs(mods.moraleBonus);
      parts.push(`特质 ${mods.moraleBonus}%`);
    }
    if (t.loom_weaving) {
      posTotal += 3;
      parts.push(`${prof.isAquatic ? '藻锦民生' : '精纺服饰'} +3%`);
    }
    if (t.civic_theatre) {
      posTotal += 2;
      parts.push(`${prof.isAquatic ? '声波乐礼' : '城邦剧艺'} +2%`);
    }
    if (t.gilded_frescoes) {
      posTotal += 4;
      parts.push(`${prof.isAquatic ? '荧光浮雕' : '彩绘壁画'} +4%`);
    }
    if (t.gilded_bronze) {
      posTotal += 5;
      parts.push(`${prof.isAquatic ? '辉光礼器' : '鎏金礼器'} +5%`);
    }
    const frescoMult = t.gilded_frescoes ? 1.25 : 1.0;
    if ((b.courtyard_villa || 0) > 0) {
      const vb = Math.round(b.courtyard_villa * 2 * frescoMult);
      posTotal += vb;
      parts.push(`${getBldName('courtyard_villa')} +${vb}%`);
    }
    if ((b.textile_hall || 0) > 0) {
      const tb = b.textile_hall * 2;
      posTotal += tb;
      parts.push(`${getBldName('textile_hall')} +${tb}%`);
    }

    const demTheatreMult = state.gov === 'democracy' ? 1.30 : 1.0;
    if ((b.amphitheatre || 0) > 0) {
      const ab = Math.round(b.amphitheatre * 4 * demTheatreMult * frescoMult);
      posTotal += ab;
      parts.push(`${getBldName('amphitheatre')} +${ab}%`);
    }
    if ((j.entertainer || 0) > 0) {
      const eb = Math.round(j.entertainer * 3 * demTheatreMult);
      posTotal += eb;
      parts.push(`${getJobName('entertainer')} +${eb}%`);
    }
    if ((b.sun_temple || 0) > 0) {
      const sb = b.sun_temple * 3;
      posTotal += sb;
      parts.push(`${getBldName('sun_temple')} +${sb}%`);
    }
    if (state.festivalTimer > 0) {
      posTotal += 10;
      parts.push(`${prof.isAquatic ? '深海和鸣庆典' : '城邦礼乐庆典'} +10%`);
    }
    if (doc.moraleDelta > 0) {
      posTotal += doc.moraleDelta;
      parts.push(`理念 +${doc.moraleDelta}%`);
    }
    if (evb.moraleDelta > 0) {
      posTotal += evb.moraleDelta;
      parts.push(`抉择 +${evb.moraleDelta}%`);
    }

    // 低税正面激励与上限加成（<20%）计入正面士气；高税惩罚（>20%）留到封顶之后强制扣减！
    let taxMoraleDelta = 0;
    let lowTaxCapBonus = 0;
    let highTaxPen = 0;
    const tr = t.tax_law ? Math.max(0, Math.min(getMaxTaxRate(), Number(state.taxRate) || 0)) : 0;
    if (t.tax_law) {
      if (tr < 20) {
        const lowBonus = Math.round((20 - tr) * 0.5);
        posTotal += lowBonus;
        taxMoraleDelta = lowBonus;
        lowTaxCapBonus = Math.min(8, Math.round((20 - tr) * 0.4));
        if (lowBonus > 0) parts.push(`低税(${tr}%) +${lowBonus}%`);
      } else if (tr > 20) {
        highTaxPen = (tr - 20) * 1.0 + Math.max(0, tr - 35) * 0.5;
        if (state.gov === 'oligarchy') highTaxPen *= 0.5;
        if (t.written_code) highTaxPen *= 0.75;
        highTaxPen *= (doc.highTaxPenMult || 1.0);
        taxMoraleDelta = -Math.round(highTaxPen);
      }
    }

    // 天气士气：正面入上限，负面在封顶后扣减
    let wMod = weather.moraleMod || 0;
    if (prof.isAquatic && weather.isWet && wMod < 0) wMod = 0;
    if (wMod < 0) wMod = Math.round(wMod * mods.weatherPenaltyMult);
    if (wMod > 0) {
      posTotal += wMod;
      const wName = prof.isAquatic ? weather.oceanName : weather.landName;
      parts.push(`${wName} +${wMod}%`);
    }

    // 1) 正面士气先按 maxMorale 封顶
    const maxMorale = 105
      + lowTaxCapBonus
      + (b.amphitheatre || 0) * 2
      + (b.sun_temple || 0) * 1
      + (ws >= 1 ? 4 : 0)
      + (t.civic_festivals ? 2 : 0)
      + (doc.maxMoraleBonus || 0)
      + (state.festivalTimer > 0 ? 8 : 0);

    const cappedPos = Math.min(maxMorale, posTotal);
    if (posTotal > maxMorale) parts.push(`正面封顶 ${maxMorale}%`);

    // 2) 全部负面拖累在封顶之后扣除（彻底根除“溢出士气白嫖 40% 重税”漏洞）
    const workerStress = state.pop * 0.22;
    if (workerStress > 0.05) {
      negTotal += workerStress;
      parts.push(`人口劳顿 -${workerStress.toFixed(1)}%`);
    }
    const soldierStress = (j.soldier || 0) * 0.45;
    if (soldierStress > 0.05) {
      negTotal += soldierStress;
      parts.push(`驻军负担 -${soldierStress.toFixed(1)}%`);
    }
    const comfortPop = 22 + (b.courtyard_villa || 0) * 7 + (b.amphitheatre || 0) * 4;
    if (state.pop > comfortPop) {
      const overPen = (state.pop - comfortPop) * 0.5 * mods.overcrowdMoralePenaltyMult;
      if (overPen > 0.05) {
        negTotal += overPen;
        parts.push(`拥挤 -${overPen.toFixed(1)}%`);
      }
    }
    if (highTaxPen > 0) {
      negTotal += highTaxPen;
      parts.push(`重税(${tr}%) -${highTaxPen.toFixed(1)}%`);
    }
    if (doc.moraleDelta < 0) {
      negTotal += Math.abs(doc.moraleDelta);
      parts.push(`理念 ${doc.moraleDelta}%`);
    }
    if (evb.moraleDelta < 0) {
      negTotal += Math.abs(evb.moraleDelta);
      parts.push(`抉择 ${evb.moraleDelta}%`);
    }
    if (state.gov === 'autocracy') {
      negTotal += 4;
      parts.push(`${getGovView('autocracy').name} -4%`);
    }
    if (state.warWearyTimer > 0 && state.gov !== 'autocracy') {
      negTotal += 5;
      parts.push('出征厌战 -5%');
    }
    if (wMod < 0) {
      negTotal += Math.abs(wMod);
      const wName = prof.isAquatic ? weather.oceanName : weather.landName;
      parts.push(`${wName} ${wMod}%`);
    }
    const isStarving = typeof starvingOverride === 'boolean' ? starvingOverride : !!state.lastStarving;
    if (isStarving) {
      negTotal += 10;
      parts.push('缺粮饥荒 -10%');
    }

    const clamped = Math.max(50, Math.min(maxMorale, Math.round(cappedPos - negTotal)));
    const prodMult = clamped < 100 ? clamped / 100 : 1 + (clamped - 100) / 200;
    return { value: clamped, max: maxMorale, prodMult, taxMoraleDelta, lowTaxCapBonus, breakdown: parts.join(' · ') };
  }

  function computeAnarchyPenalty() {
    if (state.gov !== 'anarchy' || state.pop <= 12) return 0;
    return Math.min(0.15, (state.pop - 12) * 0.005);
  }

  function computeArmyPower() {
    const mods = getMods();
    const doc = getDoctrineMods();
    const evb = getEventBuffTotals();
    const soldiers = state.jobs.soldier || 0;
    const barracks = state.buildings.bronze_barracks || 0;
    const walls = state.buildings.city_wall || 0;
    let base = soldiers * 12 + barracks * 5 + walls * 4;
    if (state.mercBoostTimer > 0) base += 20;
    let mult = (1 + barracks * 0.15 + walls * 0.22) * mods.armyPowerMult * (doc.armyMult || 1.0) * (evb.armyMult || 1.0);
    if (state.techs.city_fortification) mult *= 1.15;
    if (state.techs.bronze_chariots) mult *= 1.35;
    if (state.techs.siege_engineering) mult *= 1.18;
    if (state.techs.imperial_tribute) mult *= 1.20;
    if (state.gov === 'autocracy') mult *= 1.32;
    else if (state.gov === 'democracy') mult *= 0.90;
    if (state.drillBoostTimer > 0) mult *= 1.15;
    return Math.round(base * mult);
  }

  function getNeighborEffectiveMil(nbId) {
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    const st = state.neighbors[nbId];
    if (!nb || !st) return 999;
    const intelFactor = Math.max(0.70, 1 - (st.intel || 0) * 0.10);
    const siegeFactor = state.techs.siege_engineering ? 0.90 : 1.0;
    return Math.max(12, Math.round(nb.mil * intelFactor * siegeFactor));
  }

  function getNeighborAllyCost(nbId) {
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    const st = state.neighbors[nbId];
    if (!nb || !st) return {};
    const envoyFactor = state.techs.diplomatic_envoys ? 0.88 : 1.0;
    const discount = Math.max(0.50, (1 - (st.intel || 0) * 0.10 - Math.max(0, (st.rel - 50) * 0.004)) * envoyFactor);
    const cost = {};
    for (const [k, v] of Object.entries(nb.allyCost)) {
      cost[k] = Math.max(1, Math.round(v * discount));
    }
    return cost;
  }

  function getNeighborSpyCost(nbId) {
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    if (!nb) return 110;
    const guilds = state.buildings.spy_guild || 0;
    const mult = Math.max(0.45, 1 - Math.max(0, guilds - 1) * 0.15);
    return Math.max(30, Math.round(nb.spyCost * mult));
  }

  function getBuildingCost(bldId, level) {
    const def = DATA.BUILDING_BY_ID[bldId];
    if (!def) return {};
    const mods = getMods();
    const doc = getDoctrineMods();
    const lv = typeof level === 'number' ? level : (state.buildings[bldId] || 0);
    const mortarDelta = state.techs.lime_mortar ? -0.01 : 0;
    const prestigeCreep = getPrestige().getCreepDelta();
    const scale = Math.max(1.06, def.costScale + mods.costScaleDelta + mortarDelta + prestigeCreep);
    const factor = Math.pow(scale, lv);
    const cost = {};
    for (const [k, v] of Object.entries(def.baseCost)) {
      let val = v * factor * mods.buildCostMult * (doc.buildCostMult || 1.0);
      if (k === 'stone') val *= mods.stoneBuildCostMult;
      if (def.fireRelated) val *= mods.fireSmeltCostMult;
      cost[k] = Math.max(1, Math.round(val));
    }
    return cost;
  }

  function getBulkBuildingCost(bldId, mult) {
    const lv0 = state.buildings[bldId] || 0;
    if (mult === 'max') {
      const running = {};
      let n = 0;
      while (n < 25) {
        const nextC = getBuildingCost(bldId, lv0 + n);
        let ok = true;
        for (const [k, v] of Object.entries(nextC)) {
          if ((running[k] || 0) + v > getResourceStock(k) + 1e-6) { ok = false; break; }
        }
        if (!ok) break;
        for (const [k, v] of Object.entries(nextC)) running[k] = (running[k] || 0) + v;
        n++;
      }
      if (n === 0) return { count: 1, cost: getBuildingCost(bldId, lv0) };
      return { count: n, cost: running };
    }
    const count = Math.max(1, Number(mult) || 1);
    const total = {};
    for (let i = 0; i < count; i++) {
      const c = getBuildingCost(bldId, lv0 + i);
      for (const [k, v] of Object.entries(c)) total[k] = (total[k] || 0) + v;
    }
    return { count, cost: total };
  }

  function getTechCost(techId) {
    const t = DATA.TECH_BY_ID[techId];
    if (!t) return {};
    const mods = getMods();
    const cost = {};
    for (const [k, v] of Object.entries(t.cost)) {
      let val = v * mods.techCostMult;
      if (t.fireRelated) val *= mods.fireSmeltCostMult;
      cost[k] = Math.max(1, Math.round(val));
    }
    return cost;
  }

  function getWonderStageCost(stageIdx) {
    const stg = DATA.WONDER_STAGES[stageIdx];
    if (!stg) return {};
    const mods = getMods();
    const doc = getDoctrineMods();
    let discount = mods.buildCostMult * (doc.wonderCostMult || 1.0);
    if (state.gov === 'theocracy') discount *= 0.88;
    if (state.techs.refractory_brick) discount *= 0.88;
    const cost = {};
    for (const [k, v] of Object.entries(stg.cost)) {
      let val = v * discount;
      if (k === 'stone') val *= mods.stoneBuildCostMult;
      cost[k] = Math.max(1, Math.round(val));
    }
    return cost;
  }

  function canAfford(cost) {
    for (const [k, v] of Object.entries(cost)) {
      if (getResourceStock(k) + 1e-6 < v) return false;
    }
    return true;
  }

  function spendCost(cost) {
    for (const [k, v] of Object.entries(cost)) {
      addResource(k, -v);
    }
  }

  function getCostProgress(cost) {
    let minRatio = 1;
    for (const [k, v] of Object.entries(cost)) {
      if (v <= 0) continue;
      minRatio = Math.min(minRatio, Math.max(0, Math.min(1, getResourceStock(k) / v)));
    }
    return minRatio;
  }

  function getCostEtaText(cost) {
    if (canAfford(cost)) return '资源充足，可立即建造/研究';
    if (!lastRates) return '正在计算耗时...';
    let maxSec = 0;
    for (const [k, v] of Object.entries(cost)) {
      const need = v - getResourceStock(k);
      if (need <= 0) continue;
      const cap = DATA.BASE_RES_BY_ID[k] ? getResourceCap(k) : Infinity;
      if (v > cap) {
        return `需先扩充「${getResName(k)}」上限（需 ${fmt(v)} / 上限 ${fmt(cap)}）`;
      }
      const rate = DATA.BASE_RES_BY_ID[k] ? (lastRates.net[k] || 0) : (lastRates.crafts[k] || 0);
      if (rate <= 0.001) {
        return `缺少「${getResName(k)}」（需指派岗位、开通进口商路或手动打造）`;
      }
      maxSec = Math.max(maxSec, need / rate);
    }
    if (maxSec <= 0) return '资源充足';
    if (maxSec < 60) return `预计还需 ${Math.ceil(maxSec)} 秒`;
    return `预计还需 ${Math.floor(maxSec / 60)}分${Math.ceil(maxSec % 60)}秒`;
  }

  function formatCostInline(cost) {
    return Object.entries(cost).map(([k, v]) => {
      const has = getResourceStock(k);
      const cls = has + 1e-6 >= v ? 'text-stone-700' : 'text-rose-700 font-semibold';
      return `<span class="${cls}">${getResName(k)} ${fmt(v)}</span>`;
    }).join(' · ');
  }

  function getCraftYieldMult(craftId) {
    const mods = getMods();
    const doc = getDoctrineMods();
    const t = state.techs;
    const ws = state.wonderStage || 0;
    let bonus = Math.max(0, (mods.craftMult || 1) - 1) + (doc.craftYieldBonus || 0);
    if (t.guild_apprentices) bonus += 0.10;
    if (craftId === 'bronze') {
      bonus += Math.max(0, (mods.bronzeCraftMult || 1) - 1);
      if (t.alloy_hardening) bonus += 0.04;
      if (t.lost_wax_casting) bonus += 0.12;
      if (t.gilded_bronze) bonus += 0.10;
      if (ws >= 3) bonus += 0.10;
    } else if (craftId === 'brick') {
      bonus += Math.max(0, (mods.brickCraftMult || 1) - 1);
      if (t.lime_mortar) bonus += 0.12;
      if (t.refractory_brick) bonus += 0.14;
      if (ws >= 1) bonus += 0.08;
    } else if (craftId === 'linen') {
      bonus += Math.max(0, (mods.linenCraftMult || 1) - 1);
      if (t.gilded_bronze) bonus += 0.12;
    }
    // 首轮严格锁死在 1.0x–1.65x，杜绝无原料炼金；再乘声望工坊成品倍率
    const baseYield = Math.max(1.0, Math.min(1.65, 1 + bonus));
    return baseYield * getPrestige().getCraftYieldMult();
  }

  function computeRates() {
    const mods = getMods();
    const doc = getDoctrineMods();
    const evb = getEventBuffTotals();
    const season = getSeason();
    const weather = getWeather();
    const b = state.buildings;
    const j = state.jobs;
    const t = state.techs;
    const ws = state.wonderStage || 0;
    const P = getPrestige();
    const morale = computeMorale();

    // 1. 连续四季与天气环境修正 + 单池加法城邦全局乘数
    let envMult = 1.0;
    if (season.winterCold || weather.isWet || weather.isCold) {
      envMult *= (mods.winterStormProdMult || 1.0);
    }
    if (season.summerHeat || weather.isSunny) {
      envMult *= (mods.sunnyDayProdMult || 1.0);
    }

    let wDelta = (weather.prodMult || 1) - 1;
    if (weather.id === 'snow' && mods.snowImmune) wDelta = 0;
    if (weather.isDrought && mods.droughtImmune) wDelta = 0;
    if (wDelta < 0) wDelta *= mods.weatherPenaltyMult;
    envMult *= (1 + wDelta);

    if (weather.isWet) envMult *= mods.rainProdMult;
    if (weather.id === 'cloudy' || weather.isWet || weather.isCold) envMult *= mods.cloudyRainProdMult;
    if (season.summerHeat && mods.summerProdBonus) envMult *= (1 + mods.summerProdBonus);
    if (season.winterCold && !mods.winterImmune) {
      const baseCold = mods.winterExtraCold ? 0.12 : 0.07;
      envMult *= Math.max(0.58, 1 - baseCold * mods.winterPenaltyMult);
    }

    const anarchyPenalty = computeAnarchyPenalty();
    const marketGlobalBonus = (b.market_plaza || 0) * 0.015;
    const templePerBld = state.gov === 'theocracy' ? 0.04 : 0.02;
    const templeGlobalBonus = (b.sun_temple || 0) * templePerBld;
    let diploGlobalBonus = 0;
    let diploPartners = 0;
    for (const nb of DATA.NEIGHBORS) {
      const st = state.neighbors[nb.id];
      if (!st) continue;
      if (st.status === 'allied') {
        diploGlobalBonus += nb.allyProdBonus;
        diploPartners += 1;
      } else if (st.status === 'tributary') {
        diploGlobalBonus += nb.tributeProdBonus;
        diploPartners += 1;
      }
    }
    if (t.city_league && diploPartners > 0) diploGlobalBonus += 0.02;
    const techGlobalBonus = (t.city_league ? 0.04 : 0)
      + (t.written_code ? 0.05 : 0)
      + (t.gilded_bronze ? 0.06 : 0);
    const wonderGlobalBonus = ws >= 4 ? 0.08 : 0;

    const civicGlobalPool = 1 + marketGlobalBonus + templeGlobalBonus + diploGlobalBonus + techGlobalBonus + wonderGlobalBonus + (evb.globalBonus || 0);

    const globalBase = civicGlobalPool
      * mods.allProdMult
      * morale.prodMult
      * envMult
      * (1 - anarchyPenalty)
      * P.getGlobalMult();

    // 季节粮食修正
    let seasonFoodMult = season.foodMult;
    if (season.winterCold) {
      if (mods.winterImmune) seasonFoodMult = 1.0;
      else seasonFoodMult = Math.max(0.50, 1 - (1 - season.foodMult) * mods.winterPenaltyMult);
    }
    if (weather.isDrought && !mods.droughtImmune) {
      const mit = t.stone_aqueduct ? 0.70 : 0.0;
      seasonFoodMult *= (1 - 0.16 * (1 - mit));
    }

    const prod = { food: 0, lumber: 0, stone: 0, copper: 0, tin: 0, gold: 0, knowledge: 0 };
    const drain = { food: 0, lumber: 0, stone: 0, copper: 0, tin: 0, gold: 0, knowledge: 0 };
    const crafts = { bronze: 0, brick: 0, linen: 0 };

    // 2. 农夫 & 灌溉庄园
    const farmerN = j.farmer || 0;
    const estateB = b.irrigated_estate || 0;
    const ploughMult = t.bronze_plough ? 1.25 : 1.0;
    const aqueMult = t.stone_aqueduct ? 1.25 : 1.0;
    const dredgeFoodMult = t.river_dredging ? 1.10 : 1.0;
    const canalMult = state.canalBoostTimer > 0 ? 1.20 : 1.0;
    const estateBonus = 1 + estateB * 0.12;
    const fungiExtra = mods.fungiCompostBonus ? estateB * 0.25 : 0;
    prod.food += (farmerN * 1.25 * estateBonus + estateB * 0.20 + fungiExtra)
      * ploughMult * aqueMult * dredgeFoodMult * canalMult * (evb.foodMult || 1.0) * mods.farmMult * mods.foodMult * seasonFoodMult * globalBase;

    // 3. 矿工附带食物与附庸城邦纳贡
    const minerN = j.miner || 0;
    if (mods.stoneToFoodBonus && minerN > 0) {
      prod.food += minerN * 0.30 * mods.foodMult * globalBase;
    }

    const tributeMult = t.imperial_tribute ? 1.35 : 1.0;
    for (const nb of DATA.NEIGHBORS) {
      const st = state.neighbors[nb.id];
      if (!st || st.status !== 'tributary') continue;
      for (const [rk, rv] of Object.entries(nb.tribute)) {
        if (isBaseResUnlocked(rk)) {
          prod[rk] += rv * tributeMult;
        }
      }
    }

    // 4. 人口吃粮（0.90/人/秒）与余粮腐败 -> 判定 Evolve 级饥荒
    let consumePerPop = 0.90 * mods.foodConsumeMult;
    if (weather.isSunny) consumePerPop *= mods.sunnyFoodConsumeMult;
    if (weather.isDrought) consumePerPop *= mods.droughtFoodConsumeMult;
    const foodConsume = state.pop * consumePerPop;

    let spoilRate = 0.0028 * mods.spoilageMult;
    if ((b.silo_granary || 0) >= 1) {
      spoilRate *= 0.45 * Math.pow(0.82, Math.max(0, (b.silo_granary || 0) - 1));
    }
    if (t.granary_accounting) spoilRate *= 0.80;
    if (state.granaryAirTimer > 0) spoilRate *= 0.50;
    const foodSpoil = state.resources.food > 40 ? (state.resources.food - 30) * spoilRate : 0;
    drain.food += foodConsume + foodSpoil;

    const starving = state.pop > 0 && (state.resources.food || 0) <= 0.05 && (prod.food - drain.food) < 0;
    state.lastStarving = starving;
    const hungerMult = starving ? 0.50 : 1.0;

    // 5. 伐木工 / 割藻工
    const lumN = j.lumberjack || 0;
    const lumTech = (t.bronze_plough ? 1.18 : 1.0) * (t.lime_mortar ? 1.15 : 1.0) * (1 + (b.silo_granary || 0) * 0.05);
    prod.lumber += lumN * 1.25 * lumTech * mods.lumberMult * globalBase;

    // 6. 铜锡矿工 & 铜锡矿井
    const mineB = b.copper_tin_mine || 0;
    const mineBonus = 1 + mineB * 0.12;
    const hemMult = t.hematite_study ? 1.25 : 1.0;
    const oreTechMult = (t.alloy_hardening ? 1.10 : 1.0) * (t.proto_bloomery ? 1.10 : 1.0);
    const w1StoneMult = ws >= 1 ? 1.10 : 1.0;

    prod.stone += minerN * 1.05 * mineBonus * hemMult * w1StoneMult * (evb.stoneMult || 1.0) * mods.stoneMult * globalBase;
    if (mods.sappyStoneRate > 0) {
      prod.stone += mods.sappyStoneRate * (1 + state.pop * 0.10) * globalBase;
    }

    const totalOreMult = hemMult * oreTechMult * (doc.oreMult || 1.0) * (evb.oreMult || 1.0) * mods.oreMult;
    prod.copper += (minerN * 0.40 * mineBonus + mineB * 0.30) * totalOreMult * globalBase;
    if (isBaseResUnlocked('tin')) {
      prod.tin += (minerN * 0.27 * mineBonus + mineB * 0.20) * totalOreMult * globalBase;
    }

    // 7. 书吏学者 & 典籍知识
    if (isBaseResUnlocked('knowledge')) {
      const scribeN = j.scribe || 0;
      const libBonus = 1 + (b.scribe_library || 0) * 0.08;
      const archMult = t.hieroglyph_archive ? 1.15 : 1.0;
      const grandMult = t.grand_library ? 1.18 : 1.0;
      const astroMult = t.calendar_astronomy ? 1.20 : 1.0;
      const chartKnowMult = t.maritime_charts ? 1.08 : 1.0;
      const w3KnowMult = ws >= 3 ? 1.12 : 1.0;
      const govKnowMult = state.gov === 'democracy' ? 1.10 : (state.gov === 'oligarchy' ? 0.92 : 1.0);
      const scribeGovMult = state.gov === 'theocracy' ? 0.85 : 1.0;

      prod.knowledge += (0.10 + scribeN * 0.46 * libBonus * scribeGovMult)
        * archMult * grandMult * astroMult * chartKnowMult * w3KnowMult * govKnowMult
        * (doc.knowledgeMult || 1.0) * (evb.knowledgeMult || 1.0) * mods.knowledgeMult * globalBase;
    }

    // 8. 税收、司库税官与金币国库（饥荒时司库税率加成完全失效）
    let taxIncome = 0;
    if (isBaseResUnlocked('gold')) {
      const bankers = j.banker || 0;
      const effectiveBankers = starving ? 0 : bankers;
      const bankB = b.treasury_bank || 0;
      const taxBonus = (1 + bankB * 0.04
        + (t.standard_weights ? 0.12 : 0)
        + (t.standard_coinage ? 0.08 : 0)
        + (ws >= 2 ? 0.10 : 0)
        + (t.imperial_tribute ? 0.10 : 0)
        + (doc.taxBonus || 0)
        + (evb.taxBonus || 0))
        * mods.goldMult;
      const bankerBase = t.standard_coinage ? 0.35 : 0.28;
      const baseCommerce = (0.15 + effectiveBankers * bankerBase) * taxBonus * globalBase;
      if (t.tax_law && state.taxRate > 0) {
        const workingPop = Math.max(0, state.pop);
        taxIncome = workingPop * 0.34 * (1 + 0.08 * effectiveBankers) * (state.taxRate / 20) * taxBonus * globalBase;
      }
      prod.gold += baseCommerce + taxIncome;
    }

    // 应用 Evolve 饥荒腰斩（全部非粮基础产出 ×0.50）
    if (starving) {
      for (const k of ['lumber', 'stone', 'copper', 'tin', 'gold', 'knowledge']) {
        prod[k] *= hungerMult;
      }
      taxIncome *= hungerMult;
    }

    // 9. 被动城邦商路结算（出口富余赚金币 / 进口紧缺矿料）
    let tradeNetGold = 0;
    const routeVolMult = (t.sailing_rig ? 1.25 : 1.0)
      * (t.river_dredging ? 1.12 : 1.0)
      * (t.celestial_navigation ? 1.20 : 1.0)
      * (evb.tradeVolMult || 1.0)
      * mods.tradeVolumeMult;
    if (getTradeRouteCap() > 0 && isBaseResUnlocked('gold')) {
      for (const resId of ['food', 'lumber', 'stone', 'copper', 'tin']) {
        const cnt = Math.trunc(state.tradeRoutes[resId] || 0);
        if (cnt >= 0 || !isBaseResUnlocked(resId)) continue;
        const routes = -cnt;
        const def = DATA.BASE_RES_BY_ID[resId];
        const vol = routes * def.routeVol * routeVolMult;
        const unitSell = getMarketUnitPrice(resId, 'sell') * 1.15;
        const goldGain = vol * unitSell;
        const canSupply = (prod[resId] - drain[resId]) >= vol * 0.5 || (state.resources[resId] || 0) > vol * 2;
        if (canSupply) {
          drain[resId] += vol;
          prod.gold += goldGain;
          tradeNetGold += goldGain;
        }
      }
      for (const resId of ['food', 'lumber', 'stone', 'copper', 'tin']) {
        const cnt = Math.trunc(state.tradeRoutes[resId] || 0);
        if (cnt <= 0 || !isBaseResUnlocked(resId)) continue;
        const def = DATA.BASE_RES_BY_ID[resId];
        const vol = cnt * def.routeVol * routeVolMult;
        const unitBuy = getMarketUnitPrice(resId, 'buy') * 0.62;
        const goldCost = vol * unitBuy;
        const notFull = (state.resources[resId] || 0) < getResourceCap(resId) - 0.5;
        const canPay = (prod.gold - drain.gold) >= goldCost * 0.5 || (state.resources.gold || 0) > goldCost * 2;
        if (notFull && canPay) {
          drain.gold += goldCost;
          prod[resId] += vol;
          tradeNetGold -= goldCost;
        }
      }
    }

    // 10. 铸铜师自动熔铸青铜锭（严格原料守恒：所有提速等比例增加铜/锡/木消耗）
    const craftSpeedPrestige = P.getCraftSpeedMult() * (evb.craftSpeedMult || 1.0);
    const furnaceSpeedPer = t.proto_bloomery ? 0.35 : 0.20;
    const smelterN = j.smelter || 0;
    if (smelterN > 0 && isCraftUnlocked('bronze') && !starving) {
      const cr = DATA.CRAFT_RES_BY_ID.bronze;
      const foundrySpd = (1 + (b.bronze_foundry || 0) * 0.12 + (b.high_furnace || 0) * furnaceSpeedPer)
        * (t.lost_wax_casting ? 1.15 : 1.0)
        * (t.twin_bellows ? 1.20 : 1.0)
        * (state.foundryBoostTimer > 0 ? 1.25 : 1.0);
      const yieldMult = getCraftYieldMult('bronze');
      const recipeRate = smelterN * 0.025 * foundrySpd * globalBase * craftSpeedPrestige;
      let throttle = 1.0;
      for (const [rk, rv] of Object.entries(cr.recipe)) {
        const need = rv * recipeRate;
        if (need <= 0) continue;
        const reserve = Math.min(24, getResourceCap(rk) * 0.08);
        if ((state.resources[rk] || 0) <= reserve) {
          const availRate = (prod[rk] - drain[rk]);
          if (availRate <= 0) { throttle = 0; break; }
          throttle = Math.min(throttle, Math.min(1, availRate / need));
        }
      }
      const effRate = recipeRate * throttle;
      if (effRate > 1e-6) {
        for (const [rk, rv] of Object.entries(cr.recipe)) drain[rk] += rv * effRate;
        crafts.bronze += effRate * yieldMult;
      }
    }

    // 11. 砖纺工匠自动生产砖石 & 织物（严格原料守恒）
    const artisanN = j.artisan || 0;
    const artisanCrafts = ['brick', 'linen'].filter(id => isCraftUnlocked(id));
    if (artisanN > 0 && artisanCrafts.length > 0 && !starving) {
      const targets = (state.artisanFocus !== 'auto' && isCraftUnlocked(state.artisanFocus))
        ? [state.artisanFocus]
        : artisanCrafts;
      const share = 1 / targets.length;
      const artisanHaste = state.artisanBoostTimer > 0 ? 1.25 : 1.0;
      for (const cid of targets) {
        const cr = DATA.CRAFT_RES_BY_ID[cid];
        const bldSpd = (cid === 'brick'
          ? (1 + (b.brick_kiln || 0) * 0.12 + (b.high_furnace || 0) * furnaceSpeedPer)
          : (1 + (b.textile_hall || 0) * 0.12)) * artisanHaste;
        const yieldMult = getCraftYieldMult(cid);
        const recipeRate = artisanN * share * 0.0245 * bldSpd * globalBase * craftSpeedPrestige;
        let throttle = 1.0;
        for (const [rk, rv] of Object.entries(cr.recipe)) {
          const need = rv * recipeRate;
          if (need <= 0) continue;
          const reserve = rk === 'food'
            ? Math.min(50, getResourceCap(rk) * 0.15)
            : Math.min(24, getResourceCap(rk) * 0.08);
          if ((state.resources[rk] || 0) <= reserve) {
            const availRate = (prod[rk] - drain[rk]);
            if (availRate <= 0) { throttle = 0; break; }
            throttle = Math.min(throttle, Math.min(1, availRate / need));
          }
        }
        const effRate = recipeRate * throttle;
        if (effRate > 1e-6) {
          for (const [rk, rv] of Object.entries(cr.recipe)) drain[rk] += rv * effRate;
          crafts[cid] += effRate * yieldMult;
        }
      }
    }

    const net = {};
    for (const r of DATA.BASE_RESOURCES) {
      net[r.id] = (prod[r.id] || 0) - (drain[r.id] || 0);
    }

    return {
      prod,
      drain,
      net,
      crafts,
      morale,
      starving,
      taxIncome,
      tradeNetGold,
      anarchyPenalty,
      foodConsume,
      foodSpoil,
      envMult,
      civicGlobalPool,
      globalBase,
      routeVolMult
    };
  }

  // =========================================================================
  // 4. 日志、轻提示与核心交互
  // =========================================================================
  function addLog(text, cat = 'info') {
    state.logs.unshift({ id: state.nextLogId++, day: state.totalDays, cat, text });
    if (state.logs.length > 75) state.logs.length = 75;
  }

  let toastTimer = null;
  function showToast(msg) {
    const el = document.getElementById('toast');
    if (!el) return;
    el.textContent = msg;
    el.style.opacity = '1';
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.style.opacity = '0'; }, 2300);
  }

  function getManualGain(type) {
    const mods = getMods();
    const t = state.techs;
    const click = mods.gatherClickMult;
    if (type === 'food') return Math.max(2, Math.round(4.0 * (t.bronze_plough ? 1.25 : 1) * mods.foodMult * click));
    if (type === 'lumber') return Math.max(2, Math.round(3.2 * (t.bronze_plough ? 1.20 : 1) * mods.lumberMult * click));
    if (type === 'stone') return Math.max(2, Math.round(3.2 * (t.hematite_study ? 1.25 : 1) * mods.stoneMult * click));
    if (type === 'ore') {
      const cu = Math.max(1, Math.round(2.4 * (t.hematite_study ? 1.25 : 1) * mods.oreMult * click));
      const ti = isBaseResUnlocked('tin') ? Math.max(1, Math.round(1.6 * (t.hematite_study ? 1.25 : 1) * mods.oreMult * click)) : 0;
      return { copper: cu, tin: ti };
    }
    return 2;
  }

  function doManualGather(type, zoneHint) {
    if (type === 'food') {
      const amt = getManualGain('food');
      addResource('food', amt);
      AudioFX.tap(510, 0.045, 'triangle', 0.032);
      SCENE.spawnInteractiveHint(zoneHint || 'farmland', `+${amt} ${getResName('food')}`, '#bbf7d0');
    } else if (type === 'lumber') {
      const amt = getManualGain('lumber');
      addResource('lumber', amt);
      AudioFX.tap(390, 0.045, 'triangle', 0.032);
      SCENE.spawnInteractiveHint(zoneHint || 'foundry', `+${amt} ${getResName('lumber')}`, '#fde68a');
    } else if (type === 'stone') {
      const amt = getManualGain('stone');
      addResource('stone', amt);
      AudioFX.tap(320, 0.05, 'triangle', 0.034);
      SCENE.spawnInteractiveHint(zoneHint || 'frontier', `+${amt} ${getResName('stone')}`, '#e7e5e4');
    } else if (type === 'ore') {
      const og = getManualGain('ore');
      addResource('copper', og.copper);
      let txt = `+${og.copper} ${getResName('copper')}`;
      if (og.tin > 0) {
        addResource('tin', og.tin);
        txt += ` +${og.tin} ${getResName('tin')}`;
      }
      AudioFX.tap(480, 0.05, 'triangle', 0.036);
      SCENE.spawnInteractiveHint(zoneHint || 'frontier', txt, '#67e8f9');
    }
    refreshFastUI();
  }

  function craftManual(craftId, times = 1) {
    const cr = DATA.CRAFT_RES_BY_ID[craftId];
    if (!cr || !isCraftUnlocked(craftId)) return false;

    const yieldPer = Math.max(1, Number(getCraftYieldMult(craftId).toFixed(2)));
    const maxAttempts = times === 'max' ? 50 : Math.max(1, Number(times) || 1);
    let made = 0;
    for (let i = 0; i < maxAttempts; i++) {
      if (!canAfford(cr.recipe)) break;
      spendCost(cr.recipe);
      addResource(craftId, yieldPer);
      made += yieldPer;
    }
    if (made > 0) {
      AudioFX.tap(580, 0.055, 'triangle', 0.036);
      SCENE.spawnInteractiveHint('foundry', `+${fmt(made)} ${getResName(craftId)}`, '#fef08a');
      refreshFastUI();
      return true;
    }
    return false;
  }

  // =========================================================================
  // 5. 科技研究、建筑建造、奇观施工与建造队列
  // =========================================================================
  function areTechPrereqsMet(tech) {
    if (!tech) return false;
    return (tech.prereqs || []).every(p => !!state.techs[p]);
  }

  function areTechExtraReqsMet(tech) {
    if (!tech) return false;
    if (tech.requiresHighFurnace && (state.buildings.high_furnace || 0) < 1) return false;
    if (tech.requiresWonderStage && (state.wonderStage || 0) < tech.requiresWonderStage) return false;
    return true;
  }

  function getTechExtraReqText(tech) {
    if (!tech) return '';
    const prof = getProfile();
    const reqs = [];
    if (tech.requiresHighFurnace) {
      const k = state.buildings.high_furnace || 0;
      reqs.push(`${getBldName('high_furnace')} ${Math.min(1, k)}/1`);
    }
    if (tech.requiresWonderStage) {
      const ws = state.wonderStage || 0;
      reqs.push(`${prof.wonderName} ${Math.min(tech.requiresWonderStage, ws)}/${tech.requiresWonderStage}`);
    }
    return reqs.join(' · ');
  }

  function isTechAvailable(tech) {
    if (!tech || state.techs[tech.id]) return false;
    return areTechPrereqsMet(tech) && areTechExtraReqsMet(tech);
  }

  function researchTech(techId) {
    const tech = DATA.TECH_BY_ID[techId];
    if (!tech || state.techs[techId]) return false;
    if (!areTechPrereqsMet(tech)) return false;
    if (!areTechExtraReqsMet(tech)) {
      showToast(`需先达成：${getTechExtraReqText(tech)}`);
      return false;
    }
    const cost = getTechCost(techId);
    if (!canAfford(cost)) return false;
    spendCost(cost);
    state.techs[techId] = true;

    const tv = getTechView(tech);
    const prof = getProfile();
    AudioFX.chord();
    addLog(`✨ 研究完成「${tv.name}」：${tv.effectTag}`, 'milestone');

    const unlockedZone = DATA.TECH_UNLOCKS_ZONE && DATA.TECH_UNLOCKS_ZONE[techId];
    if (unlockedZone) {
      const zName = DATA.getZoneDisplayName(unlockedZone, state, prof);
      addLog(`🗺 新区域开辟！已开放「${zName}」，点击总览或顶栏即可进入！`, 'milestone');
      showToast(`🗺 已开辟新区域「${zName}」`);
      if (SCENE.triggerZoneReveal) SCENE.triggerZoneReveal(unlockedZone);
    }

    if (techId === 'tax_law') {
      state.taxRate = 20;
      addLog(`⚖ 已颁布「${tv.name}」！前往「政商外交」调节 0%–40% 税率平衡国库与士气。`, 'milestone');
    } else if (techId === 'city_charter') {
      addLog(`🏛 已颁布「${tv.name}」！前往「政商外交」确立四大城邦政体并消除松散治理减产。`, 'milestone');
    } else if (techId === 'trade_routes') {
      addLog(`${prof.isAquatic ? '🌊' : '⛵'} 「${tv.name}」贯通！建造「${getBldName('harbor_wharf')}」即可在「政商外交」配置被动进出口商路。`, 'milestone');
    } else if (techId === 'bronze_levy') {
      addLog(`🛡 「${tv.name}」编成！周边三大${prof.isAquatic ? '礁邦' : '城邦'}已在「政商外交」现身，可通商结盟或兴兵征伐！`, 'milestone');
    } else if (techId === 'ziggurat_blueprint') {
      addLog(`🏛 四阶青铜奇观「${prof.wonderName}」正式立项！在「城邦建设」顶部即可分段施工。`, 'milestone');
      showToast(`🏛 开启四阶奇观「${prof.wonderName}」！`);
    } else if (techId === 'twin_bellows') {
      addLog(`✨ 「${tv.name}」突破！建造「${getBldName('high_furnace')}」并完工 4/4「${prof.wonderName}」，即可开启铁器黎明！`, 'milestone');
    } else if (techId === 'dawn_of_iron') {
      completeEra2();
    }

    state.queue = state.queue.filter(item => !(item.kind === 'tech' && item.id === techId));
    saveGame();
    renderAllPanels(true);
    return true;
  }

  function buildStructure(bldId, forceSingle = false) {
    const def = DATA.BUILDING_BY_ID[bldId];
    if (!def) return false;
    if (def.unlockTech && !state.techs[def.unlockTech]) return false;
    const mult = forceSingle ? 1 : bulkMult;
    const bundle = getBulkBuildingCost(bldId, mult);
    if (!canAfford(bundle.cost)) return false;

    spendCost(bundle.cost);
    const before = state.buildings[bldId] || 0;
    state.buildings[bldId] = before + bundle.count;
    AudioFX.tap(390 + Math.min(200, state.buildings[bldId] * 12), 0.065, 'triangle', 0.04);

    const bName = getBldName(bldId);
    const prof = getProfile();
    SCENE.spawnInteractiveHint(def.zone, `建成 ${bName} ×${bundle.count}`, '#fef3c7');

    if (bldId === 'market_plaza' && before === 0) {
      addLog(`⚖ 首座「${bName}」开业！可在「政商外交」进行 4:1 集市买卖调剂余缺。`, 'milestone');
    } else if (bldId === 'harbor_wharf' && before === 0) {
      addLog(`${prof.isAquatic ? '🌊' : '⛵'} 首座「${bName}」落成！解锁商路后每座可开启 +2 条被动进出口航线。`, 'milestone');
    } else if (bldId === 'high_furnace' && before === 0) {
      const ws = state.wonderStage || 0;
      const finaleName = getTechView(DATA.TECH_BY_ID.dawn_of_iron).name;
      if (ws >= 4) {
        addLog(`🏆 首座「${bName}」${prof.isAquatic ? '加压运转' : '点火运转'}！全部收官前提已达成，立即研究「${finaleName}」迈向铁器时代！`, 'milestone');
      } else {
        addLog(`✨ 首座「${bName}」落成！再把「${prof.wonderName}」推进至 4/4（现 ${ws}/4），即可研究「${finaleName}」！`, 'milestone');
      }
      showToast(`✨ 「${bName}」落成！`);
    }

    renderAllPanels(true);
    return true;
  }

  function buildWonderStage() {
    if (!state.techs.ziggurat_blueprint) return false;
    const curStage = state.wonderStage || 0;
    if (curStage >= DATA.WONDER_STAGES.length) return false;
    const cost = getWonderStageCost(curStage);
    if (!canAfford(cost)) return false;

    spendCost(cost);
    state.wonderStage = curStage + 1;
    const prof = getProfile();
    const stgView = DATA.getWonderStageDisplay(DATA.WONDER_STAGES[curStage], prof);
    AudioFX.chord();
    addLog(`🏛 「${prof.wonderName}」第 ${state.wonderStage}/4 阶「${stgView.name}」完工！获得${stgView.rewardTag}`, 'milestone');
    showToast(`🏛 ${prof.wonderName} ${state.wonderStage}/4「${stgView.name}」完工！`);
    SCENE.spawnInteractiveHint('acropolis', `${prof.wonderName} ${state.wonderStage}/4 完工!`, '#fde047');
    if (SCENE.triggerZoneReveal) SCENE.triggerZoneReveal('acropolis');

    if (state.wonderStage >= 4) {
      const finaleName = getTechView(DATA.TECH_BY_ID.dawn_of_iron).name;
      if ((state.buildings.high_furnace || 0) >= 1) {
        addLog(`✨ 宏伟奇观「${prof.wonderName}」4/4 圆满落成！现在即可研究「${finaleName}」迈入铁器时代！`, 'milestone');
      } else {
        addLog(`✨ 宏伟奇观「${prof.wonderName}」4/4 圆满落成！再建好「${getBldName('high_furnace')}」即可研究「${finaleName}」！`, 'milestone');
      }
    }

    saveGame();
    renderAllPanels(true);
    return true;
  }

  function enqueueItem(kind, id) {
    const cap = getQueueCap();
    if (state.queue.length >= cap) {
      showToast(`建造队列已满（上限 ${cap} 格）`);
      return false;
    }
    if (kind === 'tech' && (state.techs[id] || state.queue.some(q => q.kind === 'tech' && q.id === id))) {
      showToast('该科技已在队列中或已完成');
      return false;
    }
    state.queue.push({ kind, id });
    AudioFX.tap(480, 0.04, 'triangle', 0.03);
    renderQueue();
    return true;
  }

  function processQueue(dt) {
    if (!state.queue.length) return;
    const mods = getMods();
    state.queueTimer += dt * mods.queueSpeedMult;
    if (state.queueTimer < 0.45) return;
    state.queueTimer = 0;

    const head = state.queue[0];
    if (!head) return;
    if (head.kind === 'tech') {
      if (state.techs[head.id]) {
        state.queue.shift();
        renderQueue();
        return;
      }
      if (isTechAvailable(DATA.TECH_BY_ID[head.id]) && canAfford(getTechCost(head.id))) {
        state.queue.shift();
        researchTech(head.id);
      }
    } else if (head.kind === 'building') {
      const def = DATA.BUILDING_BY_ID[head.id];
      if (!def || (def.unlockTech && !state.techs[def.unlockTech])) return;
      if (canAfford(getBuildingCost(head.id))) {
        state.queue.shift();
        buildStructure(head.id, true);
      }
    }
  }

  // =========================================================================
  // 6. 青铜四大专属机制操作：税率 / 政体 / 集市与被动商路 / 三城邦外交与募兵
  // =========================================================================
  function setTaxRate(val) {
    if (!state.techs.tax_law) return false;
    const maxR = getMaxTaxRate();
    const next = Math.max(0, Math.min(maxR, Math.round(Number(val) || 0)));
    state.taxRate = next;
    const slider = document.getElementById('taxSlider');
    if (slider) {
      slider.max = String(maxR);
      if (Number(slider.value) !== next) slider.value = String(next);
    }
    lastRates = computeRates();
    refreshFastUI();
    return true;
  }

  function selectGovernment(govId) {
    const gov = DATA.GOV_BY_ID[govId];
    if (!gov || !gov.selectable) return false;
    if (!state.techs.city_charter) {
      showToast(`请先研究「${getTechView(DATA.TECH_BY_ID.city_charter).name}」`);
      return false;
    }
    if (state.gov === govId) return false;
    if (state.gov !== 'anarchy' && state.govCooldown > 0) {
      showToast(`政体改制冷却中，还需 ${Math.ceil(state.govCooldown)} 秒`);
      return false;
    }
    const wasAnarchy = state.gov === 'anarchy';
    state.gov = govId;
    state.govCooldown = wasAnarchy ? 0 : 90;
    if (state.taxRate > getMaxTaxRate()) state.taxRate = getMaxTaxRate();

    const gv = getGovView(govId);
    AudioFX.chord();
    addLog(`🏛 城邦确立新政体「${gv.name}」：${gv.pros}`, 'milestone');
    showToast(`🏛 已切换政体为「${gv.name}」`);
    SCENE.spawnInteractiveHint('acropolis', `确立政体: ${gv.name}`, '#fde047');
    saveGame();
    renderAllPanels(true);
    return true;
  }

  function marketTrade(resId, side, qty = 25) {
    if ((state.buildings.market_plaza || 0) < 1 || !isBaseResUnlocked('gold') || !isBaseResUnlocked(resId)) return false;
    const def = DATA.BASE_RES_BY_ID[resId];
    if (!def || !def.tradeable) return false;
    const amount = Math.max(1, Math.round(Number(qty) || 25));

    if (side === 'buy') {
      const unitP = getMarketUnitPrice(resId, 'buy');
      const totalGold = Math.max(1, Math.round(unitP * amount));
      if ((state.resources.gold || 0) + 1e-6 < totalGold) {
        showToast(`${getResName('gold')}不足（需 ${totalGold}）`);
        return false;
      }
      if ((state.resources[resId] || 0) >= getResourceCap(resId) - 0.5) {
        showToast(`${getResName(resId)}已满仓`);
        return false;
      }
      addResource('gold', -totalGold);
      addResource(resId, amount);
      AudioFX.tap(560, 0.05, 'triangle', 0.034);
      SCENE.spawnInteractiveHint('acropolis', `买入 +${amount} ${getResName(resId)}`, '#bbf7d0');
    } else {
      if ((state.resources[resId] || 0) + 1e-6 < amount) {
        showToast(`${getResName(resId)}不足（需 ${amount}）`);
        return false;
      }
      if ((state.resources.gold || 0) >= getResourceCap('gold') - 0.5) {
        showToast(`${getResName('gold')}已满仓`);
        return false;
      }
      const unitP = getMarketUnitPrice(resId, 'sell');
      const totalGold = Math.max(1, Math.round(unitP * amount));
      addResource(resId, -amount);
      addResource('gold', totalGold);
      AudioFX.tap(480, 0.05, 'triangle', 0.034);
      SCENE.spawnInteractiveHint('acropolis', `卖出 +${totalGold} ${getResName('gold')}`, '#fde68a');
    }
    refreshFastUI();
    return true;
  }

  function adjustTradeRoute(resId, delta) {
    if (getTradeRouteCap() <= 0 || !isBaseResUnlocked(resId)) return false;
    if (!(resId in state.tradeRoutes)) return false;
    const cur = Math.trunc(state.tradeRoutes[resId] || 0);
    const next = cur + Math.trunc(delta);
    const cap = getTradeRouteCap();
    const usedOthers = getUsedTradeRoutes() - Math.abs(cur);
    if (usedOthers + Math.abs(next) > cap) {
      showToast(`被动商路配额已满（${cap} 条），可增建「${getBldName('harbor_wharf')}」或先清零其他路线`);
      return false;
    }
    state.tradeRoutes[resId] = next;
    AudioFX.tap(next > cur ? 560 : 420, 0.045, 'triangle', 0.032);
    lastRates = computeRates();
    renderCivicPanel(false);
    refreshFastUI();
    return true;
  }

  function clearTradeRoute(resId) {
    if (!(resId in state.tradeRoutes)) return false;
    if (state.tradeRoutes[resId] === 0) return false;
    state.tradeRoutes[resId] = 0;
    AudioFX.tap(360, 0.04, 'triangle', 0.028);
    lastRates = computeRates();
    renderCivicPanel(false);
    refreshFastUI();
    return true;
  }

  function trimExcessTradeRoutes() {
    const cap = getTradeRouteCap();
    let used = getUsedTradeRoutes();
    if (used <= cap) return;
    for (const k of ['food', 'lumber', 'stone', 'copper', 'tin']) {
      while (used > cap && state.tradeRoutes[k] !== 0) {
        state.tradeRoutes[k] += state.tradeRoutes[k] > 0 ? -1 : 1;
        used--;
      }
    }
  }

  function spyNeighbor(nbId) {
    if (!state.techs.diplomatic_spies || (state.buildings.spy_guild || 0) < 1) {
      showToast(`需研究「${getTechView(DATA.TECH_BY_ID.diplomatic_spies).name}」并建造「${getBldName('spy_guild')}」`);
      return false;
    }
    const st = state.neighbors[nbId];
    if (!st) return false;
    if (st.cooldown > 0) {
      showToast(`该邦外交行动冷却中（剩 ${Math.ceil(st.cooldown)} 秒）`);
      return false;
    }
    const goldCost = getNeighborSpyCost(nbId);
    if ((state.resources.gold || 0) + 1e-6 < goldCost) {
      showToast(`${getResName('gold')}不足（需 ${goldCost}）`);
      return false;
    }
    addResource('gold', -goldCost);
    st.intel = Math.min(3, (st.intel || 0) + 1);
    st.rel = Math.min(100, (st.rel || 40) + 10);
    st.cooldown = Math.round(18 * (state.techs.diplomatic_envoys ? 0.80 : 1.0));
    const knBonus = Math.round(18 * (1 + (state.buildings.spy_guild || 1) * 0.25));
    if (isBaseResUnlocked('knowledge')) addResource('knowledge', knBonus);
    const nv = getNeighborView(nbId);
    const prof = getProfile();
    AudioFX.tap(640, 0.06, 'triangle', 0.036);
    addLog(`🕵 ${prof.isAquatic ? '探子' : '密探'}潜入「${nv.name}」得手！情报升至 Lv.${st.intel}（围攻门槛 -${st.intel * 10}%、结盟省费），获 ${knBonus} ${getResName('knowledge')}。`, 'milestone');
    SCENE.spawnInteractiveHint('harbor', `刺探${nv.name} Lv.${st.intel}!`, '#99f6e4');
    renderCivicPanel(true);
    refreshFastUI();
    return true;
  }

  function allyNeighbor(nbId) {
    if (!state.techs.bronze_levy) return false;
    const st = state.neighbors[nbId];
    if (!st || st.status !== 'neutral') return false;
    const cost = getNeighborAllyCost(nbId);
    if (cost.linen && !isCraftUnlocked('linen')) {
      showToast(`缔结商盟需先研究「${getTechView(DATA.TECH_BY_ID.loom_weaving).name}」备妥${getResName('linen')}`);
      return false;
    }
    if (!canAfford(cost)) {
      showToast('缔结商盟所需物资不足');
      return false;
    }
    spendCost(cost);
    st.status = 'allied';
    st.rel = 100;
    const nv = getNeighborView(nbId);
    const prof = getProfile();
    AudioFX.chord();
    addLog(`🤝 与「${nv.name}」缔结永久商盟！全局产出 +3%（${prof.isAquatic ? '礁邦同盟' : '城邦同盟'}额外协同）且采购再享 -6% 优惠！`, 'milestone');
    showToast(`🤝 与「${nv.name}」正式结盟！`);
    SCENE.spawnInteractiveHint('harbor', `结盟 ${nv.name}!`, '#bbf7d0');
    saveGame();
    renderAllPanels(true);
    return true;
  }

  function raidNeighbor(nbId) {
    if (!state.techs.bronze_levy) return false;
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    const st = state.neighbors[nbId];
    if (!nb || !st) return false;
    if (st.cooldown > 0) {
      showToast(`奇袭休整中（剩 ${Math.ceil(st.cooldown)} 秒）`);
      return false;
    }
    if ((state.jobs.soldier || 0) < 1 && state.mercBoostTimer <= 0) {
      showToast(`需先在「人口岗位」派驻${getJobName('soldier')}或重金募兵`);
      return false;
    }
    const myPower = computeArmyPower();
    const reqPower = Math.max(10, Math.round(getNeighborEffectiveMil(nbId) * 0.72));
    if (myPower < reqPower) {
      showToast(`军力不足！奇袭「${getNeighborView(nbId).name}」需 ${reqPower} 军力（现 ${myPower}）`);
      return false;
    }

    const mods = getMods();
    const lootMult = mods.raidLootMult * (state.techs.bronze_chariots ? 1.20 : 1.0);
    const got = [];
    for (const [k, v] of Object.entries(nb.raidLoot)) {
      if (DATA.BASE_RES_BY_ID[k] && !isBaseResUnlocked(k)) continue;
      const amt = Math.max(1, Math.round(v * lootMult));
      addResource(k, amt);
      got.push(`${getResName(k)} +${amt}`);
    }
    st.rel = Math.max(0, st.rel - 12);
    st.cooldown = Math.round(60 * (state.techs.diplomatic_envoys ? 0.80 : 1.0));
    if (state.gov !== 'autocracy') state.warWearyTimer = 30;

    const nv = getNeighborView(nbId);
    AudioFX.chord();
    addLog(`⚔ 奇袭「${nv.name}」大胜！缴获 ${got.join('、')}。`, 'milestone');
    SCENE.spawnInteractiveHint('frontier', `奇袭${nv.name} 满载而归!`, '#fed7aa');
    renderCivicPanel(true);
    refreshFastUI();
    return true;
  }

  function vassalizeNeighbor(nbId) {
    if (!state.techs.bronze_levy) return false;
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    const st = state.neighbors[nbId];
    if (!nb || !st || st.status === 'tributary') return false;
    if ((state.jobs.soldier || 0) < 1 && state.mercBoostTimer <= 0) {
      showToast(`需先派驻${getJobName('soldier')}才能发起围攻`);
      return false;
    }
    const myPower = computeArmyPower();
    const reqPower = getNeighborEffectiveMil(nbId);
    if (myPower < reqPower) {
      showToast(`军力不足！收服「${getNeighborView(nbId).name}」需 ${reqPower} 军力（现 ${myPower}，可派探子削弱敌防或增兵）`);
      return false;
    }
    st.status = 'tributary';
    st.cooldown = 0;
    if (state.gov !== 'autocracy') state.warWearyTimer = 35;

    const nv = getNeighborView(nbId);
    const tribDesc = Object.entries(nb.tribute).map(([k, v]) => `${getResName(k)} +${v}/s`).join('、');
    AudioFX.chord();
    addLog(`👑 收服「${nv.name}」为纳贡附庸！永久按秒进贡（${tribDesc}）并授予全局产出 +4%！`, 'milestone');
    showToast(`👑 「${nv.name}」已俯首纳贡！`);
    SCENE.spawnInteractiveHint('frontier', `${nv.name} 纳贡归附!`, '#fde047');
    saveGame();
    renderAllPanels(true);
    return true;
  }

  function hireMercenaries() {
    if (!state.techs.bronze_levy || !isBaseResUnlocked('gold')) return false;
    const costGold = 240;
    if ((state.resources.gold || 0) + 1e-6 < costGold) {
      showToast(`重金募兵需要 ${costGold} ${getResName('gold')}`);
      return false;
    }
    addResource('gold', -costGold);
    const popCap = getPopCap();
    const solCap = getJobCap('soldier');
    if (state.pop < popCap && (state.jobs.soldier || 0) < solCap) {
      state.pop += 1;
      state.peakPop = Math.max(state.peakPop, state.pop);
      state.jobs.soldier = (state.jobs.soldier || 0) + 1;
      state.mercBoostTimer = Math.max(state.mercBoostTimer, 45);
      addLog(`⚔ 重金招募 1 名${getJobName('soldier')}入营并鼓舞全军（+20 临时军力 45 秒）！`, 'milestone');
      showToast(`⚔ 募得 1 名${getJobName('soldier')}并全军振奋！`);
    } else {
      state.mercBoostTimer = 75;
      addLog(`⚔ 重金雇佣精锐雇佣先锋助阵！总军力 +20，持续 75 秒。`, 'milestone');
      showToast('⚔ 雇佣先锋就位：总军力 +20（75秒）！');
    }
    AudioFX.chord();
    SCENE.spawnInteractiveHint('frontier', '重金募兵 军力+20!', '#fecdd3');
    renderAllPanels(true);
    return true;
  }

  function getFestivalCost() {
    const base = isBaseResUnlocked('gold') ? { food: 180, gold: 160 } : { food: 180, lumber: 90 };
    const mult = state.techs.civic_festivals ? 0.80 : 1.0;
    const out = {};
    for (const [k, v] of Object.entries(base)) out[k] = Math.max(1, Math.round(v * mult));
    return out;
  }

  function triggerFestival() {
    const prof = getProfile();
    const festName = prof.isAquatic ? '深海和鸣庆典' : '城邦礼乐庆典';
    if (state.festivalCooldown > 0) {
      showToast(`${festName}冷却中，还需 ${Math.ceil(state.festivalCooldown)} 秒`);
      return false;
    }
    const cost = getFestivalCost();
    if (!canAfford(cost)) {
      showToast(`举办${festName}资源不足`);
      return false;
    }
    spendCost(cost);
    const dur = state.techs.civic_festivals ? 55 : 40;
    state.festivalTimer = dur;
    state.festivalCooldown = 120;
    AudioFX.chord();
    addLog(`🎉 全邦举行为期 ${dur} 秒的「${festName}」！士气 +10%、士气上限 +8%。`, 'milestone');
    SCENE.spawnInteractiveHint('acropolis', `${festName} 士气+10%!`, '#fde047');
    refreshFastUI();
    return true;
  }

  // ----- 6B. 2 组互斥城邦理念分岔（Doctrine Forks） -----
  function pickDoctrine(forkId, choiceId) {
    const fork = DATA.DOCTRINE_BY_ID && DATA.DOCTRINE_BY_ID[forkId];
    if (!fork) return false;
    if (fork.unlockTech && !state.techs[fork.unlockTech]) {
      showToast(`请先研究「${getTechView(DATA.TECH_BY_ID[fork.unlockTech]).name}」`);
      return false;
    }
    if (!state.doctrines || typeof state.doctrines !== 'object') {
      state.doctrines = { fork_expansion: null, fork_order: null };
    }
    if (state.doctrines[forkId]) {
      showToast('该项理念路线已永久定型');
      return false;
    }
    const ch = (fork.choices || []).find(c => c.id === choiceId);
    if (!ch) return false;

    state.doctrines[forkId] = choiceId;
    if (state.taxRate > getMaxTaxRate()) state.taxRate = getMaxTaxRate();
    const prof = getProfile();
    const cv = DATA.getDoctrineChoiceDisplay(ch, prof);
    AudioFX.chord();
    addLog(`📜 确立永久路线「${cv.name}」：${cv.shortStat}（代价：${cv.flawShort}）`, 'milestone');
    showToast(`📜 已确立「${cv.name}」`);
    SCENE.spawnInteractiveHint('acropolis', `确立路线：${cv.name}`, '#fde047');
    saveGame();
    renderAllPanels(true);
    return true;
  }

  // ----- 6C. 14 项互动抉择事件（Dilemma Events） -----
  function getEligibleDilemmaEvents() {
    const all = DATA.DILEMMA_EVENTS || [];
    const unlocked = all.filter(ev => !ev.minTech || !!state.techs[ev.minTech]);
    const recent = new Set((state.eventHistory || []).slice(-5));
    const fresh = unlocked.filter(ev => !recent.has(ev.id));
    return fresh.length ? fresh : unlocked;
  }

  function getEffectiveEventCost(choice) {
    const out = {};
    if (!choice || !choice.cost) return out;
    for (const [k, v] of Object.entries(choice.cost)) {
      if (DATA.BASE_RES_BY_ID[k] && !isBaseResUnlocked(k)) continue;
      if (DATA.CRAFT_RES_BY_ID[k] && !isCraftUnlocked(k)) continue;
      out[k] = v;
    }
    return out;
  }

  function triggerDilemmaEvent(forcedId) {
    const all = DATA.DILEMMA_EVENTS || [];
    if (!all.length) return null;
    let ev = null;
    if (forcedId && DATA.DILEMMA_BY_ID && DATA.DILEMMA_BY_ID[forcedId]) {
      ev = DATA.DILEMMA_BY_ID[forcedId];
    } else {
      const pool = getEligibleDilemmaEvents();
      if (!pool.length) return null;
      ev = pool[Math.floor(Math.random() * pool.length)];
    }
    state.activeEvent = { id: ev.id, remaining: 90, maxTime: 90 };
    if (!Array.isArray(state.eventHistory)) state.eventHistory = [];
    state.eventHistory.push(ev.id);
    if (state.eventHistory.length > 10) state.eventHistory.shift();
    state.eventCooldown = 105 + Math.round(Math.random() * 30);

    const view = DATA.getDilemmaEventDisplay(ev, getProfile());
    AudioFX.tap(587, 0.08, 'triangle', 0.036);
    addLog(`📜 时代抉择：「${view.title}」— 点击画面顶栏金色胶囊做出决策！`, 'milestone');
    renderEventPill();
    return state.activeEvent;
  }

  function closeEventModal() {
    const modal = document.getElementById('eventModal');
    if (!modal) return;
    modal.classList.add('hidden');
    modal.classList.remove('flex');
  }

  function openEventModal() {
    if (!state.activeEvent) return false;
    const ev = DATA.DILEMMA_BY_ID && DATA.DILEMMA_BY_ID[state.activeEvent.id];
    if (!ev) {
      state.activeEvent = null;
      renderEventPill();
      return false;
    }
    const modal = document.getElementById('eventModal');
    if (!modal) return false;
    const prof = getProfile();
    const view = DATA.getDilemmaEventDisplay(ev, prof);

    const tagEl = document.getElementById('eventModalTag');
    const titleEl = document.getElementById('eventModalTitle');
    const timerEl = document.getElementById('eventModalTimer');
    const descEl = document.getElementById('eventModalDesc');
    const choicesBox = document.getElementById('eventModalChoices');
    if (tagEl) tagEl.textContent = view.tag;
    if (titleEl) titleEl.textContent = view.title;
    if (timerEl) timerEl.textContent = `${Math.ceil(state.activeEvent.remaining)}s`;
    if (descEl) descEl.textContent = view.desc;

    if (choicesBox) {
      choicesBox.innerHTML = '';
      for (const ch of view.choices) {
        const effCost = getEffectiveEventCost(ch);
        const ok = canAfford(effCost);
        const costKeys = Object.keys(effCost);
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'sf-event-option';
        btn.disabled = !ok;
        btn.dataset.choiceId = ch.id;
        btn.innerHTML = `
          <div class="flex items-center justify-between gap-2">
            <span class="text-sm font-bold text-stone-900">${ch.label}</span>
            ${costKeys.length ? `<span class="text-xs mono shrink-0">${formatCostInline(effCost)}</span>` : '<span class="text-xs px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-900 font-semibold shrink-0">零花费</span>'}
          </div>
          <div class="text-xs text-stone-600 mt-1">${ch.hint}</div>
        `;
        btn.addEventListener('click', () => resolveDilemmaChoice(ch.id));
        choicesBox.appendChild(btn);
      }
    }

    modal.classList.remove('hidden');
    modal.classList.add('flex');
    AudioFX.tap(520, 0.05, 'triangle', 0.03);
    return true;
  }

  function resolveDilemmaChoice(choiceId) {
    if (!state.activeEvent) return false;
    const ev = DATA.DILEMMA_BY_ID && DATA.DILEMMA_BY_ID[state.activeEvent.id];
    if (!ev) return false;
    const prof = getProfile();
    const view = DATA.getDilemmaEventDisplay(ev, prof);
    const ch = view.choices.find(c => c.id === choiceId);
    if (!ch) return false;

    const effCost = getEffectiveEventCost(ch);
    if (!canAfford(effCost)) {
      showToast('所需资源不足');
      return false;
    }
    spendCost(effCost);

    // 发放奖励（若某种进阶资源尚未解锁，自动折算为当前可用资源，确保每次抉择都有实在回报）
    if (ch.reward) {
      for (const [rk, rv] of Object.entries(ch.reward)) {
        if (DATA.BASE_RES_BY_ID[rk]) {
          if (isBaseResUnlocked(rk)) addResource(rk, rv);
          else addResource(rk === 'tin' ? 'copper' : 'stone', Math.max(5, Math.round(rv * 0.7)));
        } else if (DATA.CRAFT_RES_BY_ID[rk]) {
          if (isCraftUnlocked(rk)) addResource(rk, rv);
          else addResource('stone', Math.max(10, Math.round(rv * 4)));
        }
      }
    }

    // 施加时限状态 Buff
    if (ch.buff && ch.buff.id) {
      if (!Array.isArray(state.eventBuffs)) state.eventBuffs = [];
      state.eventBuffs = state.eventBuffs.filter(b => b.id !== ch.buff.id);
      state.eventBuffs.push({
        id: ch.buff.id,
        label: ch.buff.label,
        timer: ch.buff.duration || 60,
        mods: { ...(ch.buff.mods || {}) }
      });
    }

    // 邻邦关系与情报变化
    if (ch.relDelta) {
      for (const nb of DATA.NEIGHBORS) {
        const st = state.neighbors[nb.id];
        if (st) st.rel = Math.max(0, Math.min(100, (st.rel || 40) + ch.relDelta));
      }
    }
    if (ch.intelAll) {
      for (const nb of DATA.NEIGHBORS) {
        const st = state.neighbors[nb.id];
        if (st) st.intel = Math.min(3, (st.intel || 0) + ch.intelAll);
      }
    }

    state.activeEvent = null;
    closeEventModal();
    AudioFX.chord();
    addLog(`📜 【${view.title}】${ch.log}`, 'milestone');
    showToast(`✓ 已决断：${ch.label}`);
    SCENE.spawnInteractiveHint('acropolis', view.title, '#fde047');
    saveGame();
    renderEventPill();
    renderAllPanels(true);
    return true;
  }

  function renderEventPill() {
    const btn = document.getElementById('btnDilemmaEvent');
    const titleEl = document.getElementById('dilemmaPillTitle');
    const timerEl = document.getElementById('dilemmaPillTimer');
    const modalTimerEl = document.getElementById('eventModalTimer');
    if (!btn) return;
    if (!state.activeEvent || !DATA.DILEMMA_BY_ID[state.activeEvent.id]) {
      btn.classList.add('hidden');
      return;
    }
    const ev = DATA.DILEMMA_BY_ID[state.activeEvent.id];
    const view = DATA.getDilemmaEventDisplay(ev, getProfile());
    const sec = Math.max(0, Math.ceil(state.activeEvent.remaining));
    btn.classList.remove('hidden');
    if (titleEl) titleEl.textContent = view.title;
    if (timerEl) timerEl.textContent = `${sec}s`;
    if (modalTimerEl) modalTimerEl.textContent = `${sec}s`;
  }

  function renderEventBuffsStrip() {
    const strip = document.getElementById('eventBuffsStrip');
    if (!strip) return;
    const list = (state.eventBuffs || []).filter(b => b && b.timer > 0.2);
    strip.classList.toggle('hidden', list.length === 0);
    if (!list.length) {
      sig.eventBuffs = '';
      return;
    }
    const s = list.map(b => `${b.id}:${Math.ceil(b.timer)}`).join(',');
    if (s === sig.eventBuffs) return;
    sig.eventBuffs = s;
    strip.innerHTML = list.map(b => {
      const neg = b.mods && ((b.mods.moraleDelta && b.mods.moraleDelta < 0) || (b.mods.foodMult && b.mods.foodMult < 1) || (b.mods.tradeVolMult && b.mods.tradeVolMult < 1));
      const cls = neg
        ? 'bg-rose-50 text-rose-800 border-rose-300'
        : 'bg-emerald-50 text-emerald-900 border-emerald-300';
      return `<span class="text-xs mono px-1.5 py-0.5 rounded border font-semibold ${cls}">${b.label} ${Math.ceil(b.timer)}s</span>`;
    }).join('');
  }

  // =========================================================================
  // 7. 人口与 9 岗位调度
  // =========================================================================
  function syncPopIntegrity() {
    if (!isJobVisible(state.defaultJob) || !DATA.JOB_BY_ID[state.defaultJob]?.uncapped) {
      state.defaultJob = 'farmer';
    }
    let assigned = 0;
    for (const j of DATA.JOBS) {
      const cap = getJobCap(j.id);
      if (state.jobs[j.id] > cap) state.jobs[j.id] = cap;
      if (state.jobs[j.id] < 0) state.jobs[j.id] = 0;
      assigned += state.jobs[j.id];
    }
    if (assigned < state.pop) {
      state.jobs[state.defaultJob] = (state.jobs[state.defaultJob] || 0) + (state.pop - assigned);
    } else if (assigned > state.pop) {
      let extra = assigned - state.pop;
      for (const j of DATA.JOBS) {
        if (extra <= 0) break;
        const take = Math.min(extra, state.jobs[j.id] || 0);
        state.jobs[j.id] -= take;
        extra -= take;
      }
    }
  }

  function assignJob(jobId, delta) {
    if (!isJobVisible(jobId)) return;
    syncPopIntegrity();
    const cur = state.jobs[jobId] || 0;
    const cap = getJobCap(jobId);

    if (delta > 0) {
      const room = cap - cur;
      if (room <= 0) return;
      let want = Math.min(delta, room);
      const donors = [state.defaultJob, 'farmer', 'lumberjack', 'miner']
        .filter((d, i, arr) => d !== jobId && arr.indexOf(d) === i);
      let moved = 0;
      for (const d of donors) {
        if (want <= 0) break;
        const avail = state.jobs[d] || 0;
        if (avail <= 0) continue;
        const take = Math.min(want, avail);
        state.jobs[d] -= take;
        state.jobs[jobId] += take;
        want -= take;
        moved += take;
      }
      if (moved > 0) AudioFX.tap(540, 0.04, 'triangle', 0.032);
    } else if (delta < 0) {
      const take = Math.min(cur, -delta);
      if (take <= 0) return;
      const target = jobId === state.defaultJob
        ? (state.defaultJob === 'farmer' ? 'lumberjack' : 'farmer')
        : state.defaultJob;
      if (target === jobId) return;
      state.jobs[jobId] -= take;
      state.jobs[target] = (state.jobs[target] || 0) + take;
      AudioFX.tap(410, 0.04, 'triangle', 0.028);
    }
    renderJobsPanel(true);
    refreshFastUI();
  }

  function setDefaultJob(jobId) {
    const j = DATA.JOB_BY_ID[jobId];
    if (!j || !j.uncapped || !isJobVisible(jobId)) return;
    state.defaultJob = jobId;
    AudioFX.tap(600, 0.05, 'triangle', 0.034);
    showToast(`已将「${getJobName(jobId)}」设为新人口默认岗位`);
    renderJobsPanel(true);
  }

  // =========================================================================
  // 8. 敌袭预警与驱逐
  // =========================================================================
  function startRaid(forced = false) {
    if (state.raid.phase !== 'none') return;
    const prof = getProfile();
    const mods = getMods();
    const pool = prof.isAquatic ? DATA.RAID_TEMPLATES.ocean : DATA.RAID_TEMPLATES.land;
    const tierIdx = state.pop >= 24 ? 2 : (state.pop >= 14 ? 1 : 0);
    const tpl = pool[Math.min(pool.length - 1, forced ? Math.min(1, pool.length - 1) : tierIdx)];
    const targetZone = DATA.isZoneUnlocked(tpl.zone, state) ? tpl.zone : 'acropolis';
    const warnSec = Math.round(16 * mods.raidWarnMult);
    state.raid = {
      phase: 'warn',
      id: tpl.id,
      name: tpl.name,
      zone: targetZone,
      power: Math.round(tpl.power * (0.85 + Math.min(0.7, state.pop * 0.02))),
      manualHits: 0,
      remaining: warnSec,
      maxTime: warnSec,
      sprite: tpl.sprite,
      nextIn: 180
    };
    AudioFX.alert();
    addLog(`⚠ 边防警报！${tpl.name}正朝${DATA.getZoneDisplayName(targetZone, state, prof)}逼近（${warnSec} 秒预警）！`, 'crisis');
    refreshFastUI();
  }

  function repelRaidClick() {
    if (state.raid.phase === 'none') return;
    state.raid.manualHits = (state.raid.manualHits || 0) + 8;
    AudioFX.tap(460, 0.06, 'square', 0.028);
    SCENE.spawnInteractiveHint(state.raid.zone, '督战迎敌 +8 战力!', '#fecdd3');
    if (state.raid.phase === 'active') {
      const def = computeArmyPower() + state.raid.manualHits;
      if (def >= state.raid.power) finishRaid(true);
    }
    refreshFastUI();
  }

  function finishRaid(victory) {
    const r = state.raid;
    const mods = getMods();
    const prof = getProfile();
    const pool = prof.isAquatic ? DATA.RAID_TEMPLATES.ocean : DATA.RAID_TEMPLATES.land;
    const tpl = pool.find(x => x.id === r.id) || pool[0];

    if (victory) {
      const got = [];
      for (const [k, v] of Object.entries(tpl.loot)) {
        if (DATA.BASE_RES_BY_ID[k] && !isBaseResUnlocked(k)) continue;
        if (DATA.CRAFT_RES_BY_ID[k] && !isCraftUnlocked(k)) continue;
        const amt = Math.max(1, Math.round(v * mods.raidLootMult));
        addResource(k, amt);
        got.push(`${getResName(k)} +${amt}`);
      }
      AudioFX.chord();
      addLog(`🛡 城邦军团击退${r.name}！缴获战利品：${got.join('、')}。`, 'milestone');
      SCENE.spawnInteractiveHint(r.zone, `击退来敌! ${got[0] || ''}`, '#bbf7d0');
    } else {
      const wallMit = Math.pow(0.82, Math.min(4, state.buildings.city_wall || 0));
      const lossRatio = Math.max(0.03, Math.min(0.20, 0.11 * mods.raidLossMult * wallMit));
      const lostFood = Math.round((state.resources.food || 0) * lossRatio);
      const lostGold = isBaseResUnlocked('gold') ? Math.round((state.resources.gold || 0) * lossRatio * 0.8) : 0;
      addResource('food', -lostFood);
      if (lostGold > 0) addResource('gold', -lostGold);
      AudioFX.alert();
      addLog(`💥 ${r.name}洗劫外围抢走 ${getResName('food')} ${lostFood}${lostGold > 0 ? `、${getResName('gold')} ${lostGold}` : ''}（快修${getBldName('city_wall')}并增派${getJobName('soldier')}）。`, 'crisis');
    }

    state.raid = {
      phase: 'none', id: '', name: '', zone: 'frontier', power: 0, manualHits: 0,
      remaining: 0, maxTime: 0, sprite: '', nextIn: 165 + Math.round(Math.random() * 55)
    };
    refreshFastUI();
  }

  // =========================================================================
  // 9. 场景子区交互回调（完整支持 5 子区全部 18 种动作）
  // =========================================================================
  function handleLockedZoneClick(zoneId) {
    const prof = getProfile();
    const info = DATA.getZoneUnlockInfo(zoneId, prof);
    if (!info) return;
    AudioFX.tap(240, 0.055, 'square', 0.022);
    showToast(info.lockedToast);
    setHoverBox({
      title: info.wildLabel,
      tag: '尚未开辟',
      desc: info.lockedToast,
      meta: info.unlockHint
    });
  }

  function getHotspotCooldown(key) {
    if (!state.hotspotCooldowns || typeof state.hotspotCooldowns !== 'object') {
      state.hotspotCooldowns = {};
    }
    return Math.max(0, Number(state.hotspotCooldowns[key]) || 0);
  }

  function consumeHotspotCooldown(key, cdSec, zoneId, hx, hy) {
    const rem = getHotspotCooldown(key);
    if (rem > 0.05) {
      const sec = Math.ceil(rem);
      AudioFX.tap(240, 0.04, 'square', 0.02);
      SCENE.spawnInteractiveHint(zoneId || 'acropolis', `冷却中 (${sec}s)`, '#e7e5e4', hx, hy);
      showToast(`冷却中 (${sec}s)`);
      return false;
    }
    state.hotspotCooldowns[key] = cdSec;
    return true;
  }

  function handleZoneAction(zoneId, actionId, payload) {
    const mods = getMods();
    const prof = getProfile();
    const p = payload || {};
    const hx = typeof p.x === 'number' ? p.x : undefined;
    const hy = typeof p.y === 'number' ? p.y - 12 : undefined;

    if (zoneId && zoneId !== 'overview' && !DATA.isZoneUnlocked(zoneId, state)) {
      handleLockedZoneClick(zoneId);
      return false;
    }

    if (actionId === 'repel_raid') {
      repelRaidClick();
      return true;
    }

    if (actionId === 'inspect_wonder') {
      const ws = state.wonderStage || 0;
      if (activeTab !== 'build') switchTab('build');
      renderWonderPanel(false);
      const panel = document.getElementById('wonderSection');
      if (panel && !panel.classList.contains('hidden')) {
        panel.scrollIntoView({ behavior: 'smooth', block: 'start' });
        panel.classList.add('ring-2', 'ring-amber-400');
        setTimeout(() => panel.classList.remove('ring-2', 'ring-amber-400'), 1100);
      }
      AudioFX.tap(640, 0.06, 'triangle', 0.036);
      SCENE.spawnInteractiveHint('acropolis',
        state.techs.ziggurat_blueprint
          ? (ws >= 4 ? `✨ ${prof.wonderName} 4/4 已落成!` : `🏛 ${prof.wonderName} 第 ${ws}/4 阶`)
          : `研究蓝图后在此立起${prof.wonderName}`,
        '#fde047', hx, hy);
    } else if (actionId === 'collect_tax') {
      if (!consumeHotspotCooldown('collect_tax', 15, 'acropolis', hx, hy)) return false;
      if (isBaseResUnlocked('gold')) {
        const gAmt = Math.max(4, Math.round((4 + state.pop * 0.15) * mods.goldMult));
        addResource('gold', gAmt);
        AudioFX.tap(620, 0.055, 'triangle', 0.035);
        SCENE.spawnInteractiveHint('acropolis', `巡查税关 +${gAmt} ${getResName('gold')}`, '#fde047', hx, hy);
      } else {
        doManualGather('food', 'acropolis');
      }
    } else if (actionId === 'hold_festival') {
      if (!consumeHotspotCooldown('hold_festival', 30, 'acropolis', hx, hy)) return false;
      if (!triggerFestival()) {
        if (isBaseResUnlocked('knowledge')) {
          const kn = Math.max(2, Math.round(2.5 * mods.knowledgeMult));
          addResource('knowledge', kn);
          SCENE.spawnInteractiveHint('acropolis', `礼乐切磋 +${kn} ${getResName('knowledge')}`, '#99f6e4', hx, hy);
        } else {
          doManualGather('food', 'acropolis');
        }
      }
    } else if (actionId === 'visit_market') {
      if (activeTab !== 'civic') switchTab('civic');
      const sec = document.getElementById('marketTradeSection');
      if (sec) {
        sec.scrollIntoView({ behavior: 'smooth', block: 'center' });
        sec.classList.add('ring-2', 'ring-amber-400');
        setTimeout(() => sec.classList.remove('ring-2', 'ring-amber-400'), 1100);
      }
      AudioFX.tap(560, 0.055, 'triangle', 0.035);
      SCENE.spawnInteractiveHint('acropolis', prof.isAquatic ? '巡访暖流广场' : '巡访城邦集市', '#fde68a', hx, hy);
    } else if (actionId === 'stoke_foundry') {
      if (!consumeHotspotCooldown('stoke_foundry', 12, 'foundry', hx, hy)) return false;
      state.foundryBoostTimer = Math.max(state.foundryBoostTimer || 0, 15);
      const cu = Math.max(1, Math.round(2 * mods.oreMult));
      const ti = isBaseResUnlocked('tin') ? Math.max(1, Math.round(1 * mods.oreMult)) : 0;
      addResource('copper', cu);
      if (ti > 0) addResource('tin', ti);
      AudioFX.tap(520, 0.06, 'triangle', 0.038);
      const oreTxt = ti > 0 ? `+${cu}铜/+${ti}锡` : `+${cu}铜`;
      SCENE.spawnInteractiveHint('foundry', prof.isAquatic ? `裂隙增压 +25% (15s) · ${oreTxt}` : `鼓风旺炉 +25% (15s) · ${oreTxt}`, '#fde047', hx, hy);
    } else if (actionId === 'pull_bricks') {
      if (!consumeHotspotCooldown('pull_bricks', 12, 'foundry', hx, hy)) return false;
      state.artisanBoostTimer = Math.max(state.artisanBoostTimer || 0, 15);
      const st = Math.max(2, Math.round(3 * mods.stoneMult));
      addResource('stone', st);
      AudioFX.tap(360, 0.055, 'triangle', 0.036);
      SCENE.spawnInteractiveHint('foundry', `${prof.isAquatic ? '整备玄武岩 +25%(15s)' : '整理窑坯 +25%(15s)'} · +${st}${getResName('stone')}`, '#fed7aa', hx, hy);
    } else if (actionId === 'harvest_crop') {
      const plotKey = `harvest_crop:${p.plotId || 'default'}`;
      if (!consumeHotspotCooldown(plotKey, 8, 'farmland', hx, hy)) return false;
      const mult = p.ripe ? 1.35 : 1.0;
      const amt = Math.max(2, Math.round(getManualGain('food') * mult));
      addResource('food', amt);
      AudioFX.tap(p.ripe ? 610 : 510, 0.055, 'triangle', 0.036);
      SCENE.spawnInteractiveHint('farmland', `${prof.isAquatic ? '藻庄丰收' : '庄园抢收'} +${amt} ${getResName('food')}`, '#bbf7d0', hx, hy);
    } else if (actionId === 'tend_canal') {
      if (!consumeHotspotCooldown('tend_canal', 15, 'farmland', hx, hy)) return false;
      state.canalBoostTimer = Math.max(state.canalBoostTimer || 0, 20);
      const amt = Math.max(2, Math.round(3 * mods.foodMult));
      addResource('food', amt);
      AudioFX.tap(560, 0.06, 'sine', 0.036);
      SCENE.spawnInteractiveHint('farmland', prof.isAquatic ? `疏通暖流渠 +20%(20s) · +${amt}粮` : `疏通水渠 +20%(20s) · +${amt}粮`, '#bae6fd', hx, hy);
    } else if (actionId === 'clear_pest') {
      if (!consumeHotspotCooldown('clear_pest', 10, 'farmland', hx, hy)) return false;
      const amt = Math.max(3, Math.round(getManualGain('food') * 1.2));
      addResource('food', amt);
      AudioFX.tap(620, 0.06, 'triangle', 0.038);
      SCENE.spawnInteractiveHint('farmland', `${prof.isAquatic ? '清除噬藻海胆' : '除害护庄'} +${amt} ${getResName('food')}`, '#86efac', hx, hy);
    } else if (actionId === 'check_granary') {
      if (!consumeHotspotCooldown('check_granary', 15, 'farmland', hx, hy)) return false;
      state.granaryAirTimer = Math.max(state.granaryAirTimer || 0, 30);
      const saved = Math.max(2, Math.round(3 * mods.foodMult));
      addResource('food', saved);
      AudioFX.tap(500, 0.055, 'triangle', 0.035);
      SCENE.spawnInteractiveHint('farmland', prof.isAquatic ? `冷仓巡检 保鲜(30s) +${saved}粮` : `粮仓通风 腐败减半(30s) +${saved}粮`, '#fef08a', hx, hy);
    } else if (actionId === 'unload_cargo') {
      if (!consumeHotspotCooldown('unload_cargo', 15, 'harbor', hx, hy)) return false;
      const lum = Math.max(2, Math.round(3 * mods.lumberMult));
      addResource('lumber', lum);
      let txt = `卸货入库 +${lum}${getResName('lumber')}`;
      if (isBaseResUnlocked('gold')) {
        const g = Math.max(3, Math.round(4 * mods.goldMult));
        addResource('gold', g);
        txt += ` +${g}${getResName('gold')}`;
      }
      AudioFX.tap(520, 0.055, 'triangle', 0.035);
      SCENE.spawnInteractiveHint('harbor', txt, '#fde68a', hx, hy);
    } else if (actionId === 'dispatch_ship') {
      if (!consumeHotspotCooldown('dispatch_ship', 18, 'harbor', hx, hy)) return false;
      if (isBaseResUnlocked('gold')) {
        const g = Math.max(6, Math.round((8 + getUsedTradeRoutes() * 1.5) * mods.goldMult));
        addResource('gold', g);
        AudioFX.tap(600, 0.055, 'triangle', 0.036);
        SCENE.spawnInteractiveHint('harbor', prof.isAquatic ? `催发洋流商舟 +${g}${getResName('gold')}` : `催发商船 +${g}${getResName('gold')}`, '#fde047', hx, hy);
      } else {
        doManualGather('lumber', 'harbor');
      }
    } else if (actionId === 'meet_spy') {
      if (activeTab !== 'civic') switchTab('civic');
      const sec = document.getElementById('neighborsSection');
      if (sec) sec.scrollIntoView({ behavior: 'smooth', block: 'center' });
      if (!consumeHotspotCooldown('meet_spy', 18, 'harbor', hx, hy)) return false;
      if (isBaseResUnlocked('knowledge')) {
        const kn = 3;
        addResource('knowledge', kn);
        SCENE.spawnInteractiveHint('harbor', `${prof.isAquatic ? '暗流密报' : '密探回报'} +${kn} ${getResName('knowledge')}`, '#99f6e4', hx, hy);
      } else {
        SCENE.spawnInteractiveHint('harbor', prof.isAquatic ? '查阅周边礁邦情报' : '查阅周边城邦情报', '#99f6e4', hx, hy);
      }
      AudioFX.tap(640, 0.055, 'triangle', 0.035);
    } else if (actionId === 'mine_ore') {
      if (!consumeHotspotCooldown('mine_ore', 8, 'frontier', hx, hy)) return false;
      doManualGather('ore', 'frontier');
    } else if (actionId === 'drill_garrison') {
      if (!consumeHotspotCooldown('drill_garrison', 15, 'frontier', hx, hy)) return false;
      state.drillBoostTimer = Math.max(state.drillBoostTimer || 0, 25);
      AudioFX.tap(480, 0.06, 'triangle', 0.038);
      SCENE.spawnInteractiveHint('frontier', '演武整军 军力+15%(25s)!', '#fecdd3', hx, hy);
    } else if (actionId === 'patrol_wall') {
      if (state.raid.phase !== 'none') {
        repelRaidClick();
      } else {
        if (!consumeHotspotCooldown('patrol_wall', 15, 'frontier', hx, hy)) return false;
        const st = Math.max(2, Math.round(3 * mods.stoneMult));
        addResource('stone', st);
        AudioFX.tap(360, 0.055, 'triangle', 0.035);
        SCENE.spawnInteractiveHint('frontier', `${prof.isAquatic ? '巡查礁壁' : '巡查城墙'} +${st} ${getResName('stone')}`, '#e7e5e4', hx, hy);
      }
    } else if (actionId === 'inspire_villager') {
      const job = p.job || 'farmer';
      if (!consumeHotspotCooldown(`inspire_villager:${job}`, 10, zoneId || 'acropolis', hx, hy)) return false;
      if (job === 'miner') {
        doManualGather('ore', zoneId);
      } else if (job === 'lumberjack') {
        doManualGather('lumber', zoneId);
      } else if (job === 'scribe' && isBaseResUnlocked('knowledge')) {
        const kn = Math.max(2, Math.round(2.5 * mods.knowledgeMult));
        addResource('knowledge', kn);
        AudioFX.tap(660, 0.055, 'triangle', 0.035);
        SCENE.spawnInteractiveHint(zoneId, `灵感迸发 +${kn} ${getResName('knowledge')}`, '#99f6e4', hx, hy);
      } else if (job === 'banker' && isBaseResUnlocked('gold')) {
        const g = Math.max(3, Math.round(4 * mods.goldMult));
        addResource('gold', g);
        AudioFX.tap(620, 0.055, 'triangle', 0.035);
        SCENE.spawnInteractiveHint(zoneId, `核账增收 +${g} ${getResName('gold')}`, '#fde047', hx, hy);
      } else if (job === 'smelter') {
        // 严禁无原料白送成品：给予短暂工坊提速 + 微量原矿
        state.foundryBoostTimer = Math.max(state.foundryBoostTimer || 0, 12);
        const cu = Math.max(1, Math.round(2 * mods.oreMult));
        addResource('copper', cu);
        const ti = isBaseResUnlocked('tin') ? 1 : 0;
        if (ti > 0) addResource('tin', ti);
        AudioFX.tap(600, 0.055, 'triangle', 0.036);
        SCENE.spawnInteractiveHint(zoneId, `鼓舞铸师 +25%(12s) · +${cu}铜${ti > 0 ? `/+${ti}锡` : ''}`, '#fef08a', hx, hy);
      } else if (job === 'artisan') {
        // 严禁无原料白送成品：给予短暂工坊提速 + 微量原石
        state.artisanBoostTimer = Math.max(state.artisanBoostTimer || 0, 12);
        const st = Math.max(2, Math.round(3 * mods.stoneMult));
        addResource('stone', st);
        AudioFX.tap(600, 0.055, 'triangle', 0.036);
        SCENE.spawnInteractiveHint(zoneId, `鼓舞工匠 +25%(12s) · +${st}${getResName('stone')}`, '#fef08a', hx, hy);
      } else {
        doManualGather('food', zoneId);
      }
    }
    refreshFastUI();
    return true;
  }

  // =========================================================================
  // 10. 收官仪式与铁器时代衔接（era2Result -> starfire_era2_handoff）
  // =========================================================================
  function buildEra2Result() {
    const o = state.origin;
    const sp = SHARED.getSpeciesById(o.speciesId);
    const genus = SHARED.getGenusById(o.genusId);
    const prof = getProfile();
    const alliedCount = DATA.NEIGHBORS.filter(n => state.neighbors[n.id]?.status === 'allied').length;
    const tributaryCount = DATA.NEIGHBORS.filter(n => state.neighbors[n.id]?.status === 'tributary').length;

    return {
      era: 2,
      eraName: '青铜时代',
      speciesId: o.speciesId,
      speciesName: o.speciesName,
      genusId: o.genusId,
      genusName: o.genusName,
      kingdom: o.kingdom,
      habitat: o.habitat,
      habitatName: o.habitatName,
      imprints: o.imprints || [],
      crisesSurvived: o.crisesSurvived || [],
      daysSurvived: state.totalDays,
      peakPop: Math.max(state.peakPop || 0, state.pop),
      techCount: Object.keys(state.techs).filter(k => state.techs[k]).length,
      totalTechs: DATA.TECHS.length,
      wonderStage: state.wonderStage || 0,
      wonderName: prof.wonderName,
      gov: state.gov,
      govName: getGovView(state.gov).name,
      doctrines: { ...(state.doctrines || {}) },
      alliedCount,
      tributaryCount,
      tradeRoutesActive: getUsedTradeRoutes(),
      buildings: { ...state.buildings },
      sharedTrait: genus ? genus.sharedTrait : null,
      posTraits: sp ? sp.posTraits : [],
      negTrait: sp ? sp.negTrait : null,
      exportedAt: Date.now()
    };
  }

  function completeEra2() {
    state.era2Completed = true;
    state.era2Result = buildEra2Result();
    const prof = getProfile();
    AudioFX.chord();
    addLog(prof.isAquatic
      ? `🏆 【${state.origin.speciesName}】在「${prof.wonderName}」落成与「${getBldName('high_furnace')}」运转见证下还原出首批深海熟铁！青铜时代圆满收官，铁器时代大门已敞开！`
      : `🏆 【${state.origin.speciesName}】在「${prof.wonderName}」落成与「${getBldName('high_furnace')}」高温鼓风下锻出首批块炼熟铁！青铜时代圆满收官，铁器时代大门已敞开！`, 'milestone');
    try {
      localStorage.setItem(ERA2_HANDOFF_KEY, JSON.stringify(state.era2Result));
    } catch (_) {}
    saveGame();
    if (!state.ceremonyShown) {
      state.ceremonyShown = true;
      openCeremonyModal();
    }
  }

  function openCeremonyModal() {
    const modal = document.getElementById('ceremonyModal');
    if (!modal) return;
    const res = buildEra2Result();
    state.era2Result = res;
    try {
      localStorage.setItem(ERA2_HANDOFF_KEY, JSON.stringify(res));
    } catch (_) {}
    const prof = getProfile();

    document.getElementById('ceremonyBannerTag').textContent =
      `第 2 时代圆满达成 · ${res.speciesName} · ${res.habitatName}`;
    document.getElementById('ceremonyTitle').textContent = prof.isAquatic
      ? `【${res.speciesName}】筑成${prof.wonderName}，迈向深海铁器时代！`
      : `【${res.speciesName}】筑成${prof.wonderName}，迈向铁器帝国黎明！`;
    document.getElementById('ceremonyDesc').textContent = prof.isAquatic
      ? `历经 ${res.daysSurvived} 天潮汐更迭，深海礁邦发展至 ${res.peakPop} 位族人，以「${res.govName}」治邦，掌握 ${res.techCount}/${DATA.TECHS.length} 项青铜突破、建成「${getBldName('high_furnace')}」并完工 4/4「${prof.wonderName}」，正式跨入铁器时代！`
      : `历经 ${res.daysSurvived} 天春秋更迭，青铜城邦发展至 ${res.peakPop} 位子民，以「${res.govName}」治邦，掌握 ${res.techCount}/${DATA.TECHS.length} 项青铜突破、建成「${getBldName('high_furnace')}」并完工 4/4「${prof.wonderName}」，正式跨入铁器时代！`;

    document.getElementById('ceremonyStats').innerHTML = `
      <div><div class="text-stone-500">历时天数</div><div class="mono font-bold text-teal-800 mt-0.5">第 ${res.daysSurvived} 天</div></div>
      <div><div class="text-stone-500">峰值人口</div><div class="mono font-bold text-amber-800 mt-0.5">${res.peakPop} 人</div></div>
      <div><div class="text-stone-500">青铜突破</div><div class="mono font-bold text-stone-800 mt-0.5">${res.techCount} / ${DATA.TECHS.length}</div></div>
      <div><div class="text-stone-500">${prof.wonderName}</div><div class="mono font-bold text-emerald-900 mt-0.5">${res.wonderStage} / 4 阶</div></div>
    `;

    const imprints = (res.imprints || []).map(id => SHARED.getEarlyImprintById(id)?.name || id);
    const docNames = (DATA.DOCTRINES || [])
      .map(f => {
        const cid = res.doctrines && res.doctrines[f.id];
        const ch = cid && DATA.DOCTRINE_CHOICE_BY_ID[cid];
        return ch ? DATA.getDoctrineChoiceDisplay(ch, prof).name : '';
      })
      .filter(Boolean);
    document.getElementById('ceremonyLegacy').innerHTML = `
      <div class="font-bold text-emerald-950">传承至铁器时代的${prof.isAquatic ? '礁邦' : '城邦'}档案</div>
      <div class="text-stone-700">物种与政体：<strong>${res.speciesName}</strong>（${res.genusName} · ${res.habitatName} · ${res.govName}）</div>
      ${docNames.length ? `<div class="text-stone-700">城邦理念：<strong>${docNames.join(' · ')}</strong></div>` : ''}
      <div class="text-stone-700">奇观与外交：<strong>${prof.wonderName} ${res.wonderStage}/4</strong> · 盟邦 ${res.alliedCount} / 附庸 ${res.tributaryCount}</div>
      <div class="text-stone-700">史前印记：${imprints.length ? imprints.join('、') : '无额外印记'}</div>
    `;
    document.getElementById('ceremonyFeedback').textContent = '';

    modal.classList.remove('hidden');
    modal.classList.add('flex');
  }

  // =========================================================================
  // 11. 模拟步进
  // =========================================================================
  function rollNextWeather() {
    const season = getSeason();
    const mods = getMods();
    const r = Math.random();
    if (season.id === 'winter') {
      state.weatherId = r < 0.42 ? 'snow' : (r < 0.78 ? 'cloudy' : 'sunny');
    } else if (season.id === 'summer') {
      const droughtP = Math.min(0.42, 0.14 + mods.droughtChanceBonus);
      state.weatherId = r < droughtP ? 'drought' : (r < droughtP + 0.44 ? 'sunny' : (r < 0.86 ? 'cloudy' : 'storm'));
    } else if (season.id === 'spring') {
      state.weatherId = r < 0.46 ? 'sunny' : (r < 0.74 ? 'rain' : (r < 0.92 ? 'cloudy' : 'storm'));
    } else {
      state.weatherId = r < 0.44 ? 'sunny' : (r < 0.74 ? 'cloudy' : (r < 0.92 ? 'rain' : 'storm'));
    }
  }

  function stepSimulation(dt) {
    if (paused || dt <= 0) return;
    const simDt = dt * speedMult;
    const mods = getMods();

    // 1. 连续四季（90秒/季）、历法与天气
    state.seasonProgress = (getSeasonProgress() + simDt / DATA.SECONDS_PER_SEASON) % 4.0;
    state.dayTimer += simDt;
    while (state.dayTimer >= DATA.SECONDS_PER_DAY) {
      state.dayTimer -= DATA.SECONDS_PER_DAY;
      state.totalDays += 1;
    }
    state.weatherTimer += simDt;
    if (state.weatherTimer >= 26) {
      state.weatherTimer = 0;
      rollNextWeather();
    }

    // 2. 临时 Buff、抉择状态与冷却递减
    if (state.govCooldown > 0) state.govCooldown = Math.max(0, state.govCooldown - simDt);
    if (state.festivalTimer > 0) state.festivalTimer = Math.max(0, state.festivalTimer - simDt);
    if (state.festivalCooldown > 0) state.festivalCooldown = Math.max(0, state.festivalCooldown - simDt);
    if (state.foundryBoostTimer > 0) state.foundryBoostTimer = Math.max(0, state.foundryBoostTimer - simDt);
    if (state.artisanBoostTimer > 0) state.artisanBoostTimer = Math.max(0, state.artisanBoostTimer - simDt);
    if (state.canalBoostTimer > 0) state.canalBoostTimer = Math.max(0, state.canalBoostTimer - simDt);
    if (state.granaryAirTimer > 0) state.granaryAirTimer = Math.max(0, state.granaryAirTimer - simDt);
    if (state.drillBoostTimer > 0) state.drillBoostTimer = Math.max(0, state.drillBoostTimer - simDt);
    if (state.mercBoostTimer > 0) state.mercBoostTimer = Math.max(0, state.mercBoostTimer - simDt);
    if (state.warWearyTimer > 0) state.warWearyTimer = Math.max(0, state.warWearyTimer - simDt);

    if (Array.isArray(state.eventBuffs) && state.eventBuffs.length) {
      for (const b of state.eventBuffs) {
        if (b && typeof b.timer === 'number') b.timer -= simDt;
      }
      state.eventBuffs = state.eventBuffs.filter(b => b && b.timer > 0.05);
    }

    if (state.activeEvent) {
      state.activeEvent.remaining = (Number(state.activeEvent.remaining) || 0) - simDt;
      if (state.activeEvent.remaining <= 0) {
        const expired = DATA.DILEMMA_BY_ID && DATA.DILEMMA_BY_ID[state.activeEvent.id];
        state.activeEvent = null;
        closeEventModal();
        renderEventPill();
        if (expired) {
          const evView = DATA.getDilemmaEventDisplay(expired, getProfile());
          addLog(`⏳ 抉择事件「${evView.title}」因逾时未决自行散去。`, 'info');
        }
      }
    } else if (state.totalDays >= 5) {
      state.eventCooldown = (Number(state.eventCooldown) || 0) - simDt;
      if (state.eventCooldown <= 0) {
        triggerDilemmaEvent();
      }
    }

    if (state.hotspotCooldowns && typeof state.hotspotCooldowns === 'object') {
      for (const k of Object.keys(state.hotspotCooldowns)) {
        const nextV = (Number(state.hotspotCooldowns[k]) || 0) - simDt;
        if (nextV <= 0.01) delete state.hotspotCooldowns[k];
        else state.hotspotCooldowns[k] = nextV;
      }
    }

    for (const nb of DATA.NEIGHBORS) {
      const st = state.neighbors[nb.id];
      if (st && st.cooldown > 0) st.cooldown = Math.max(0, st.cooldown - simDt);
    }

    // 3. 结算全资源与精炼成品
    trimExcessTradeRoutes();
    const rates = computeRates();
    lastRates = rates;
    for (const r of DATA.BASE_RESOURCES) {
      if (!isBaseResUnlocked(r.id)) continue;
      addResource(r.id, (rates.net[r.id] || 0) * simDt);
    }
    for (const c of DATA.CRAFT_RESOURCES) {
      if (!isCraftUnlocked(c.id)) continue;
      if (rates.crafts[c.id] > 0) addResource(c.id, rates.crafts[c.id] * simDt);
    }

    // 4. 人口自然增长（16s/人，每次新生耗 10 口粮）
    const popCap = getPopCap();
    const evb = getEventBuffTotals();
    if (state.pop < popCap && (state.resources.food || 0) >= 12 && !rates.starving) {
      const interval = 16.0 / (mods.popGrowthMult * (evb.popGrowthMult || 1.0));
      state.popProgress += simDt / interval;
      if (state.popProgress >= 1) {
        state.popProgress = 0;
        addResource('food', -10);
        state.pop += 1;
        state.peakPop = Math.max(state.peakPop || 0, state.pop);
        syncPopIntegrity();
        const prof = getProfile();
        addLog(`🌱 新${prof.isAquatic ? '族人' : '子民'}迁入（现 ${state.pop}/${popCap} 人，耗 10 ${getResName('food')}），自动编入「${getJobName(state.defaultJob)}」。`, 'info');
      }
    } else if (state.pop >= popCap) {
      state.popProgress = 0;
    }

    // 5. 敌袭预警与判定（解锁青铜征召或人口 >= 12 后偶发）
    if (state.raid.phase === 'none') {
      if (state.techs.bronze_levy && state.pop >= 12) {
        state.raid.nextIn -= simDt;
        if (state.raid.nextIn <= 0) startRaid(false);
      }
    } else if (state.raid.phase === 'warn') {
      state.raid.remaining -= simDt;
      if (state.raid.remaining <= 0) {
        state.raid.phase = 'active';
        state.raid.remaining = 14;
        state.raid.maxTime = 14;
        AudioFX.alert();
        addLog(`⚔ ${state.raid.name}已抵近外围！点击上方「集结迎敌」或由驻防军团击退！`, 'crisis');
      }
    } else if (state.raid.phase === 'active') {
      state.raid.remaining -= simDt;
      const def = computeArmyPower() + (state.raid.manualHits || 0);
      if (def >= state.raid.power && state.raid.remaining <= 10) finishRaid(true);
      else if (state.raid.remaining <= 0) finishRaid(def >= state.raid.power);
    }

    // 6. 自动队列
    processQueue(simDt);
  }

  // =========================================================================
  // 12. 存档编码 / 解码 / 跨时代检测
  // =========================================================================
  function encodeJsonBase64(obj) {
    return btoa(unescape(encodeURIComponent(JSON.stringify(obj))));
  }

  function decodeJsonBase64(str) {
    const clean = String(str || '').trim();
    if (!clean) return null;
    if (clean.startsWith('{')) return JSON.parse(clean);
    return JSON.parse(decodeURIComponent(escape(atob(clean))));
  }

  function saveGame() {
    try {
      state.lastSavedAt = Date.now();
      localStorage.setItem(SAVE_KEY, encodeJsonBase64(state));
    } catch (_) {}
  }

  function hydrateSave(raw) {
    if (!raw || typeof raw !== 'object' || !raw.origin || !raw.resources) return false;
    const base = createFreshState(raw.origin);
    state = Object.assign(base, raw);
    state.origin = normalizeBronzeOrigin(raw.origin) || base.origin;
    state.resources = Object.assign(base.resources, raw.resources || {});
    state.crafts = Object.assign(base.crafts, raw.crafts || {});
    state.buildings = Object.assign(createZeroBuildings(), raw.buildings || {});
    state.jobs = Object.assign(createZeroJobs(), raw.jobs || {});
    state.techs = Object.assign({}, raw.techs || {});
    state.tradeRoutes = Object.assign(createZeroTradeRoutes(), raw.tradeRoutes || {});
    const freshNb = createFreshNeighbors();
    if (raw.neighbors && typeof raw.neighbors === 'object') {
      for (const nb of DATA.NEIGHBORS) {
        if (raw.neighbors[nb.id]) freshNb[nb.id] = Object.assign(freshNb[nb.id], raw.neighbors[nb.id]);
      }
    }
    state.neighbors = freshNb;
    state.wonderStage = Number.isFinite(Number(raw.wonderStage))
      ? Math.max(0, Math.min(DATA.WONDER_STAGES.length, Math.floor(Number(raw.wonderStage))))
      : 0;
    if (!DATA.GOV_BY_ID[state.gov]) state.gov = 'anarchy';
    if (!Array.isArray(state.queue)) state.queue = [];
    if (!Array.isArray(state.logs) || !state.logs.length) state.logs = base.logs;
    if (!state.raid || typeof state.raid !== 'object') state.raid = base.raid;
    if (!state.hotspotCooldowns || typeof state.hotspotCooldowns !== 'object') state.hotspotCooldowns = {};
    if (!Number.isFinite(Number(state.artisanBoostTimer))) state.artisanBoostTimer = 0;
    if (!Number.isFinite(Number(raw.seasonProgress))) {
      const td = Math.max(1, Number(state.totalDays) || 1);
      state.seasonProgress = (((td - 1) / DATA.DAYS_PER_SEASON) % 4 + 4) % 4;
    } else {
      state.seasonProgress = ((Number(raw.seasonProgress) % 4) + 4) % 4;
    }
    state.doctrines = Object.assign({ fork_expansion: null, fork_order: null }, raw.doctrines || {});
    if (!Array.isArray(state.eventHistory)) state.eventHistory = [];
    if (!Array.isArray(state.eventBuffs)) state.eventBuffs = [];
    if (!Number.isFinite(Number(state.eventCooldown))) state.eventCooldown = 95;
    if (state.activeEvent && (!DATA.DILEMMA_BY_ID || !DATA.DILEMMA_BY_ID[state.activeEvent.id])) {
      state.activeEvent = null;
    }
    delete state.dayCycle;
    state.lastStarving = false;
    cachedOriginSig = '';
    syncPopIntegrity();
    if (SCENE.resetProgressionTracker) SCENE.resetProgressionTracker();
    if (SCENE.getActiveZone && SCENE.getActiveZone() !== 'overview' && !DATA.isZoneUnlocked(SCENE.getActiveZone(), state)) {
      SCENE.exitToOverview();
    }
    return true;
  }

  function loadSavedGame() {
    try {
      const raw = localStorage.getItem(SAVE_KEY);
      if (!raw) return false;
      const parsed = decodeJsonBase64(raw);
      if (!hydrateSave(parsed)) return false;
      const offlineSec = Math.min(1800, Math.max(0, (Date.now() - (state.lastSavedAt || Date.now())) / 1000));
      if (offlineSec > 4) {
        const steps = Math.min(60, Math.ceil(offlineSec / 5));
        const chunk = offlineSec / steps;
        for (let i = 0; i < steps; i++) stepSimulation(chunk);
        addLog(`⏱ 已按真实时间结算离线 ${Math.round(offlineSec)} 秒城邦产出。`, 'info');
      }
      return true;
    } catch (_) {
      return false;
    }
  }

  function detectPriorOrigin() {
    // 1. 优先读取石器时代收官交接 handoff
    try {
      const s1 = localStorage.getItem(ERA1_HANDOFF_KEY);
      if (s1) {
        const norm = normalizeBronzeOrigin(JSON.parse(s1), 'era1_handoff');
        if (norm) return norm;
      }
    } catch (_) {}
    // 2. 其次读取石器时代本地存档
    try {
      const s1Save = localStorage.getItem(ERA1_SAVE_KEY);
      if (s1Save) {
        const parsed = decodeJsonBase64(s1Save);
        const norm = normalizeBronzeOrigin(parsed && (parsed.era1Result || parsed.origin), 'era1_save');
        if (norm) {
          if (parsed && Number.isFinite(Number(parsed.wonderStage))) norm.era1WonderStage = Number(parsed.wonderStage);
          return norm;
        }
      }
    } catch (_) {}
    // 3. 回退读取史前时代 handoff 或存档
    try {
      const s0 = localStorage.getItem(ERA0_HANDOFF_KEY);
      if (s0) {
        const norm = normalizeBronzeOrigin(JSON.parse(s0), 'era0_handoff');
        if (norm) return norm;
      }
    } catch (_) {}
    try {
      const s0Save = localStorage.getItem(ERA0_SAVE_KEY);
      if (s0Save) {
        const norm = normalizeBronzeOrigin(decodeJsonBase64(s0Save), 'era0_save');
        if (norm) return norm;
      }
    } catch (_) {}
    return null;
  }

  // =========================================================================
  // 13. 持久 DOM 渲染（零高频重建，全部交互丝滑响应）
  // =========================================================================
  function getSettlementTier() {
    const isAq = getProfile().isAquatic;
    if (state.era2Completed || state.techs.dawn_of_iron) return isAq ? '铁器黎明深海强邦' : '铁器黎明霸主城邦';
    if (state.techs.ziggurat_blueprint || (state.wonderStage || 0) >= 1) return isAq ? '青铜神殿大礁邦' : '太阳阶梯青铜大邦';
    if (state.techs.grand_library || state.techs.city_league) return isAq ? '洋流同盟大礁城' : '青铜礼乐强邦';
    if (state.techs.city_charter || state.techs.trade_routes) return isAq ? '宪章商路礁邦' : '宪章商路城邦';
    return isAq ? '初立深海青铜礁' : '初立青铜邑';
  }

  function computeEraProgressPct() {
    const done = DATA.TECHS.filter(t => state.techs[t.id]).length;
    const wonderDone = Math.min(DATA.WONDER_STAGES.length, state.wonderStage || 0);
    const furnaceBonus = (state.buildings.high_furnace || 0) > 0 ? 1 : 0;
    const total = DATA.TECHS.length + DATA.WONDER_STAGES.length + 1;
    return Math.min(100, Math.round(((done + wonderDone + furnaceBonus) / total) * 100));
  }

  function getNextGoalHint() {
    const prof = getProfile();
    const realm = prof.isAquatic ? '礁邦' : '城邦';
    if (state.era2Completed) return `青铜时代已圆满达成！可前往铁器时代或继续扩展${realm}。`;
    if (state.techs.city_charter && state.gov === 'anarchy') {
      return `下一步：前往「政商外交」确立${realm}政体，消除松散治理减产`;
    }
    const finale = DATA.TECH_BY_ID.dawn_of_iron;
    if (finale && areTechPrereqsMet(finale) && !state.techs.dawn_of_iron) {
      if ((state.buildings.high_furnace || 0) < 1) {
        return `收官前提：建造首座「${getBldName('high_furnace')}」（并完工 4/4「${prof.wonderName}」）`;
      }
      if ((state.wonderStage || 0) < 4) {
        return `收官前提：推进奇观「${prof.wonderName}」至 4/4 阶（现 ${state.wonderStage || 0}/4）`;
      }
      return `最后一步：研究「${getTechView(finale).name}」开启铁器黎明！`;
    }
    if (state.techs.ziggurat_blueprint && (state.wonderStage || 0) < 4 && !DATA.TECHS.some(t => t.id !== 'dawn_of_iron' && isTechAvailable(t))) {
      return `推进奇观「${prof.wonderName}」施工（${state.wonderStage || 0}/4 阶）`;
    }
    const nextTech = DATA.TECHS.find(t => isTechAvailable(t));
    if (nextTech) {
      const tv = getTechView(nextTech);
      return `下一步：研究「${tv.name}」— ${tv.effectTag}`;
    }
    return `壮大${realm}人口、调节税率与商路，筹备四阶奇观与「${getBldName('high_furnace')}」`;
  }

  let hoveredEl = null;
  let tipSuppressedByEsc = false;
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') tipSuppressedByEsc = true;
  });

  function setHoverBox(info, opts) {
    const titleEl = document.getElementById('hoverTitle');
    const tagEl = document.getElementById('hoverTag');
    const descEl = document.getElementById('hoverDesc');
    const metaEl = document.getElementById('hoverMeta');
    const tip = window.STARFIRE_TOOLTIP;

    if (!info) {
      if (titleEl) {
        titleEl.textContent = getProfile().isAquatic ? '礁邦指南' : '城邦指南';
        tagEl.textContent = getSettlementTier();
        descEl.textContent = getNextGoalHint();
        metaEl.textContent = '悬停任意建筑、科技、岗位、政体、理念、商路或邻邦查看详情';
      }
      if (tip) tip.hide();
      return;
    }

    if (titleEl) {
      titleEl.textContent = info.title || '说明';
      tagEl.textContent = info.tag || '详情';
      descEl.textContent = info.desc || info.body || '';
      metaEl.textContent = info.meta || info.extra || info.effect || '';
    }

    if (tip) {
      const isRefresh = !!(opts && opts.isRefresh);
      if (isRefresh) {
        if (tipSuppressedByEsc) return;
        const stillHovered = !!(hoveredEl && hoveredEl.isConnected && hoveredEl.matches && hoveredEl.matches(':hover'));
        if (!tip.isActive() && !stillHovered) return;
      }
      const tipInfo = {
        title: info.title || '',
        tag: info.tag || '',
        desc: info.desc || info.body || '',
        effect: info.effect || '',
        lines: info.lines || null,
        costHtml: info.costHtml || '',
        extra: info.extra || info.meta || ''
      };
      tip.show(tipInfo, opts && opts.x, opts && opts.y);
    }
  }

  function bindHover(el, key, infoFn) {
    el.addEventListener('mouseenter', (e) => {
      tipSuppressedByEsc = false;
      hoveredKey = key;
      hoveredEl = el;
      hoveredFn = infoFn;
      setHoverBox(infoFn(), { x: e.clientX, y: e.clientY });
    });
    el.addEventListener('mousemove', (e) => {
      if (hoveredKey === key && !tipSuppressedByEsc && window.STARFIRE_TOOLTIP && !window.STARFIRE_TOOLTIP.isActive()) {
        setHoverBox(infoFn(), { x: e.clientX, y: e.clientY });
      }
    });
    el.addEventListener('mouseleave', () => {
      if (hoveredKey === key) {
        hoveredKey = null;
        hoveredEl = null;
        hoveredFn = null;
        setHoverBox(null);
      }
    });
  }

  // ----- 左侧 7 基础资源 -----
  const baseResEls = {};
  function renderBaseResources() {
    const wrap = document.getElementById('baseResourceList');
    if (!wrap) return;
    const unlocked = DATA.BASE_RESOURCES.filter(r => isBaseResUnlocked(r.id));
    const curSig = originSig(state.origin) + '|' + unlocked.map(r => r.id).join(',');
    if (curSig !== sig.baseRes) {
      sig.baseRes = curSig;
      wrap.innerHTML = '';
      for (const r of unlocked) {
        const row = document.createElement('div');
        row.className = 'rounded-md bg-white/90 border border-stone-300 px-2 py-1 shadow-2xs transition cursor-help';
        row.innerHTML = `
          <div class="flex items-center justify-between text-xs leading-tight">
            <span class="font-bold ${r.textCls}">${getResName(r.id)}</span>
            <span class="mono text-xs font-semibold text-stone-800" data-val>0 / 300</span>
          </div>
          <div class="flex items-center justify-between gap-2 mt-1">
            <div class="flex-1 h-1.5 bg-stone-200 rounded-full overflow-hidden">
              <div class="h-full ${r.barCls} transition-all duration-150" data-bar style="width:0%"></div>
            </div>
            <span class="mono text-xs text-stone-600 shrink-0" data-rate>0/s</span>
          </div>
        `;
        bindHover(row, 'res:' + r.id, () => {
          const cap = getResourceCap(r.id);
          const rates = lastRates || computeRates();
          const rate = rates.net[r.id] || 0;
          const desc = getProfile().resDescs[r.id] || r.desc;
          const lines = [];
          if (r.id === 'food') {
            lines.push(`产出 +${fmt(rates.prod.food)}/s · 口粮 -${fmt(rates.foodConsume)}/s · 损耗 -${fmt(rates.foodSpoil)}/s`);
          } else if (r.id === 'gold') {
            lines.push(`税收 +${fmt(rates.taxIncome)}/s · 商路净额 ${fmtRate(rates.tradeNetGold)}`);
          } else {
            lines.push(`产出 +${fmt(rates.prod[r.id] || 0)}/s · 消耗 -${fmt(rates.drain[r.id] || 0)}/s`);
          }
          return {
            title: getResName(r.id),
            tag: `${fmt(state.resources[r.id] || 0)} / ${fmt(cap)}`,
            desc,
            lines,
            meta: `净变化：${fmtRate(rate)}`
          };
        });
        wrap.appendChild(row);
        baseResEls[r.id] = {
          row,
          val: row.querySelector('[data-val]'),
          bar: row.querySelector('[data-bar]'),
          rate: row.querySelector('[data-rate]')
        };
      }
    }

    const rates = lastRates || computeRates();
    for (const r of unlocked) {
      const refs = baseResEls[r.id];
      if (!refs) continue;
      const cur = state.resources[r.id] || 0;
      const cap = getResourceCap(r.id);
      const pct = Math.max(0, Math.min(100, (cur / Math.max(1, cap)) * 100));
      const net = rates.net[r.id] || 0;
      refs.val.textContent = `${fmt(cur)} / ${fmt(cap)}`;
      refs.bar.style.width = `${pct.toFixed(1)}%`;
      refs.rate.textContent = fmtRate(net);
      refs.rate.className = `mono text-xs shrink-0 ${net < -0.01 ? 'text-rose-700 font-bold' : (net > 0.01 ? 'text-teal-800 font-semibold' : 'text-stone-500')}`;
      refs.row.classList.toggle('cap-near', pct >= 95);
    }
  }

  // ----- 左侧 3 精炼/手工成品 -----
  const craftResEls = {};
  function renderCraftResources() {
    const sec = document.getElementById('craftSection');
    const wrap = document.getElementById('craftResourceList');
    if (!sec || !wrap) return;
    const unlocked = DATA.CRAFT_RESOURCES.filter(c => isCraftUnlocked(c.id));
    sec.classList.toggle('hidden', unlocked.length === 0);
    if (!unlocked.length) return;

    const curSig = originSig(state.origin) + '|' + unlocked.map(c => c.id).join(',');
    if (curSig !== sig.craftRes) {
      sig.craftRes = curSig;
      wrap.innerHTML = '';
      for (const c of unlocked) {
        const row = document.createElement('div');
        row.className = 'rounded-md bg-amber-50/80 border border-amber-300/80 px-2 py-1.5 flex items-center justify-between gap-1.5 shadow-2xs';
        row.innerHTML = `
          <div class="min-w-0">
            <div class="text-xs font-bold ${c.textCls} leading-tight">${getResName(c.id)}</div>
            <div class="mono text-xs text-stone-600"><span data-val>0</span> <span class="text-teal-800" data-rate></span></div>
          </div>
          <div class="flex items-center gap-1 shrink-0">
            <button data-craft1 class="px-2 py-0.5 rounded bg-amber-700 hover:bg-amber-800 text-white text-xs font-bold mono transition disabled:opacity-40">+1</button>
            <button data-craft5 class="px-2 py-0.5 rounded bg-white hover:bg-amber-100 border border-amber-400 text-amber-900 text-xs font-bold mono transition disabled:opacity-40">+5</button>
          </div>
        `;
        const b1 = row.querySelector('[data-craft1]');
        const b5 = row.querySelector('[data-craft5]');
        b1.addEventListener('click', () => craftManual(c.id, 1));
        b5.addEventListener('click', () => craftManual(c.id, 5));
        bindHover(row, 'craft:' + c.id, () => ({
          title: getResName(c.id),
          tag: `成品倍率 ×${getCraftYieldMult(c.id).toFixed(2)}`,
          desc: getCraftDesc(c.id),
          costHtml: `配方：${formatCostInline(c.recipe)}`,
          meta: '手动打造或派驻工匠自动精炼（无库容上限）'
        }));
        wrap.appendChild(row);
        craftResEls[c.id] = { val: row.querySelector('[data-val]'), rate: row.querySelector('[data-rate]'), b1, b5 };
      }
    }

    const rates = lastRates || computeRates();
    for (const c of unlocked) {
      const refs = craftResEls[c.id];
      if (!refs) continue;
      refs.val.textContent = fmt(state.crafts[c.id] || 0);
      const r = rates.crafts[c.id] || 0;
      refs.rate.textContent = r > 0.005 ? `(${fmtRate(r)})` : '';
      const ok = canAfford(c.recipe);
      refs.b1.disabled = !ok;
      refs.b5.disabled = !ok;
    }
  }

  // ----- 四阶青铜奇观面板 -----
  let wonderActionRefs = null;
  function renderWonderPanel(force = false) {
    if (force) sig.wonder = '';
    const sec = document.getElementById('wonderSection');
    if (!sec) return;
    const unlocked = !!state.techs.ziggurat_blueprint;
    sec.classList.toggle('hidden', !unlocked);
    if (!unlocked) return;

    const prof = getProfile();
    const ws = state.wonderStage || 0;
    const hasTheo = state.gov === 'theocracy';
    const hasRef = !!state.techs.refractory_brick;
    const hasRites = !!(state.doctrines && state.doctrines.fork_order === 'civic_rites');
    const curSig = `${originSig(state.origin)}|${ws}|t${hasTheo ? 1 : 0}|r${hasRef ? 1 : 0}|d${hasRites ? 1 : 0}`;

    if (curSig !== sig.wonder) {
      sig.wonder = curSig;
      wonderActionRefs = null;

      const titleEl = document.getElementById('wonderTitle');
      const badgeEl = document.getElementById('wonderStageBadge');
      const discEl = document.getElementById('wonderDiscountBadge');
      const stepsBar = document.getElementById('wonderStepsBar');
      const bonusBox = document.getElementById('wonderActiveBonuses');
      const actionSlot = document.getElementById('wonderActionSlot');

      if (titleEl) titleEl.textContent = `🏛 ${prof.wonderName}`;
      if (badgeEl) {
        badgeEl.textContent = ws >= 4 ? '✨ 4 / 4 落成' : `阶段 ${ws} / 4`;
        badgeEl.className = ws >= 4
          ? 'text-xs mono px-2 py-0.5 rounded-full bg-emerald-700 text-amber-50 font-bold'
          : 'text-xs mono px-2 py-0.5 rounded-full bg-amber-700 text-amber-50 font-bold';
      }
      if (discEl) {
        const tags = [];
        if (hasTheo) tags.push(`${getGovView('theocracy').name} -12%`);
        if (hasRef) tags.push(`${getTechView(DATA.TECH_BY_ID.refractory_brick).name} -12%`);
        if (hasRites) tags.push(`${prof.isAquatic ? '声波礼乐' : '礼乐教化'} -8%`);
        discEl.classList.toggle('hidden', tags.length === 0);
        discEl.textContent = tags.join(' · ');
      }

      if (stepsBar) {
        stepsBar.innerHTML = '';
        DATA.WONDER_STAGES.forEach((st, idx) => {
          const sv = DATA.getWonderStageDisplay(st, prof);
          const done = ws > idx;
          const isCur = ws === idx;
          const cell = document.createElement('div');
          cell.className = `wonder-step cursor-help ${done ? 'is-done' : (isCur ? 'is-current' : 'opacity-65')}`;
          cell.innerHTML = `
            <div class="flex items-center justify-between text-xs font-bold gap-1">
              <span class="truncate">${idx + 1}阶 · ${sv.name.split(' · ')[0]}</span>
              <span class="shrink-0">${done ? '✓' : (isCur ? '施工' : '待建')}</span>
            </div>
          `;
          bindHover(cell, 'wonder_step:' + idx, () => ({
            title: `${prof.wonderName} · 第 ${idx + 1} 阶「${sv.name}」`,
            tag: done ? '已完工' : (isCur ? '当前阶段' : '后续阶段'),
            desc: sv.desc,
            effect: sv.rewardTag
          }));
          stepsBar.appendChild(cell);
        });
      }

      if (bonusBox) {
        bonusBox.classList.toggle('hidden', ws === 0);
        if (ws > 0) {
          const fx = DATA.WONDER_STAGES.slice(0, ws).map(st => DATA.getWonderStageDisplay(st, prof).rewardTag.replace(/^永久：/, ''));
          bonusBox.textContent = `已生效：${fx.join(' ｜ ')}`;
        }
      }

      if (actionSlot) {
        actionSlot.innerHTML = '';
        if (ws < DATA.WONDER_STAGES.length) {
          const nextStg = DATA.WONDER_STAGES[ws];
          const sv = DATA.getWonderStageDisplay(nextStg, prof);
          const btn = document.createElement('button');
          btn.id = 'btnBuildWonderStage';
          btn.className = 'evolve-btn sf-compact-card w-full text-left flex flex-col justify-between';
          btn.innerHTML = `
            <div class="flex flex-wrap items-center justify-between gap-1.5">
              <span class="text-sm font-bold text-amber-950">施工第 ${ws + 1}/4 阶 · ${sv.name}</span>
              <span class="text-xs px-2 py-0.5 rounded bg-amber-100 border border-amber-300 text-amber-900 font-semibold">${sv.rewardTag.replace(/^永久：/, '')}</span>
            </div>
            <div class="text-xs mono mt-1.5 pt-1 border-t border-stone-200/80 leading-tight" data-cost></div>
            <div class="evolve-btn-fill" data-fill style="width:0%"></div>
          `;
          btn.addEventListener('click', () => buildWonderStage());
          bindHover(btn, 'wonder_build:' + ws, () => {
            const c = getWonderStageCost(ws);
            return {
              title: `${prof.wonderName} · 第 ${ws + 1} 阶「${sv.name}」`,
              tag: '四阶青铜奇观',
              desc: sv.desc,
              effect: sv.rewardTag,
              costHtml: formatCostInline(c),
              meta: getCostEtaText(c)
            };
          });
          actionSlot.appendChild(btn);
          wonderActionRefs = {
            stageIdx: ws,
            btn,
            costEl: btn.querySelector('[data-cost]'),
            fillEl: btn.querySelector('[data-fill]'),
            lastCostHtml: ''
          };
        } else {
          const finaleName = getTechView(DATA.TECH_BY_ID.dawn_of_iron).name;
          const doneDiv = document.createElement('div');
          doneDiv.className = 'rounded-md bg-teal-50 border border-teal-400 px-3 py-2 text-xs text-teal-950 font-semibold flex items-center justify-between gap-2';
          doneDiv.innerHTML = `<span>✨ 「${prof.wonderName}」四阶全部落成！</span><span class="mono text-xs text-teal-800 shrink-0">${state.techs.dawn_of_iron ? '铁器已启' : `可研究「${finaleName}」`}</span>`;
          actionSlot.appendChild(doneDiv);
        }
      }
    }

    if (wonderActionRefs && wonderActionRefs.stageIdx === ws && ws < DATA.WONDER_STAGES.length) {
      const cost = getWonderStageCost(ws);
      const ok = canAfford(cost);
      const html = formatCostInline(cost);
      if (wonderActionRefs.lastCostHtml !== html) {
        wonderActionRefs.lastCostHtml = html;
        wonderActionRefs.costEl.innerHTML = html;
      }
      wonderActionRefs.fillEl.style.width = `${Math.round(getCostProgress(cost) * 100)}%`;
      wonderActionRefs.btn.classList.toggle('is-tech-ready', ok);
      wonderActionRefs.btn.classList.toggle('is-disabled', !ok);
    }
  }

  // ----- 城邦建设页（奇观 + 极简可研究突破 + 18 座极简建筑卡） -----
  const quickTechEls = {};
  const bldEls = {};
  function renderBuildPanel(force = false) {
    if (force) {
      sig.wonder = '';
      sig.quickTech = '';
      sig.buildings = '';
    }
    renderWonderPanel(force);

    const prof = getProfile();
    const anarchyStrip = document.getElementById('anarchyAlertStrip');
    const anarchyText = document.getElementById('anarchyAlertText');
    const pen = computeAnarchyPenalty();
    if (anarchyStrip && anarchyText) {
      const showWarn = state.gov === 'anarchy' && (pen > 0 || state.techs.city_charter);
      anarchyStrip.classList.toggle('hidden', !showWarn);
      if (showWarn) {
        const charterName = getTechView(DATA.TECH_BY_ID.city_charter).name;
        anarchyText.textContent = state.techs.city_charter
          ? `⚠ 当前为「${getGovView('anarchy').name}」${pen > 0 ? `（全产出 -${(pen * 100).toFixed(1)}%）` : ''}，前往「政商外交」确立正式政体！`
          : `⚠ 人口 > 12，松散治理全产出 -${(pen * 100).toFixed(1)}%！请研究「${charterName}」。`;
      }
    }

    const qtSec = document.getElementById('quickTechSection');
    const qtGrid = document.getElementById('gridQuickTechs');
    const bGrid = document.getElementById('gridBuildings');
    if (!qtGrid || !bGrid) return;

    const qtHintEl = document.getElementById('quickTechHint');
    if (qtHintEl) {
      const doneN = DATA.TECHS.filter(t => state.techs[t.id]).length;
      qtHintEl.textContent = `已掌握 ${doneN}/${DATA.TECHS.length} · 悬停卡片看详情`;
    }

    const availTechs = DATA.TECHS.filter(t => !state.techs[t.id] && areTechPrereqsMet(t));
    qtSec.classList.toggle('hidden', availTechs.length === 0);
    const qtSig = originSig(state.origin) + '|' + availTechs.map(t => `${t.id}:${areTechExtraReqsMet(t) ? 1 : 0}`).join(',');
    if (qtSig !== sig.quickTech) {
      sig.quickTech = qtSig;
      qtGrid.innerHTML = '';
      for (const t of availTechs) {
        const tv = getTechView(t);
        const extraOk = areTechExtraReqsMet(t);
        const btn = document.createElement('button');
        btn.className = 'evolve-btn sf-compact-card text-left flex flex-col justify-between';
        btn.dataset.techId = t.id;
        btn.innerHTML = `
          <div>
            <div class="flex items-center justify-between gap-1.5">
              <span class="text-sm font-bold text-amber-950 truncate">${tv.name}</span>
              <span class="text-xs px-1.5 py-0.5 rounded ${t.id === 'dawn_of_iron' ? 'bg-emerald-800 text-amber-50' : 'bg-amber-100 border border-amber-300 text-amber-900'} font-semibold shrink-0">${t.id === 'dawn_of_iron' ? '收官' : `第${t.tier}幕`}</span>
            </div>
            ${(t.requiresHighFurnace || t.requiresWonderStage) ? `<div class="text-xs mono mt-1 ${extraOk ? 'text-teal-800 font-semibold' : 'text-rose-700 font-semibold'}" data-extrareq></div>` : ''}
          </div>
          <div class="text-xs mono mt-1.5 pt-1 border-t border-stone-200/80 leading-snug" data-cost></div>
          <div class="evolve-btn-fill" data-fill style="width:0%"></div>
        `;
        btn.addEventListener('click', (e) => {
          if (e.shiftKey || queueMode) enqueueItem('tech', t.id);
          else researchTech(t.id);
        });
        bindHover(btn, 'tech:' + t.id, () => {
          const ex = getTechExtraReqText(t);
          const c = getTechCost(t.id);
          return {
            title: tv.name,
            tag: `第 ${t.tier} 幕突破`,
            desc: tv.desc,
            effect: tv.effectTag,
            costHtml: formatCostInline(c),
            meta: (ex ? `前提：${ex} ｜ ` : '') + getCostEtaText(c)
          };
        });
        qtGrid.appendChild(btn);
        quickTechEls[t.id] = {
          btn,
          costEl: btn.querySelector('[data-cost]'),
          extraEl: btn.querySelector('[data-extrareq]'),
          fillEl: btn.querySelector('[data-fill]'),
          lastCostHtml: ''
        };
      }
    }

    for (const t of availTechs) {
      const refs = quickTechEls[t.id];
      if (!refs) continue;
      const cost = getTechCost(t.id);
      const extraOk = areTechExtraReqsMet(t);
      const ok = extraOk && canAfford(cost);
      if (refs.extraEl) refs.extraEl.textContent = `前提：${getTechExtraReqText(t)}`;
      const html = formatCostInline(cost);
      if (refs.lastCostHtml !== html) {
        refs.lastCostHtml = html;
        refs.costEl.innerHTML = html;
      }
      refs.fillEl.style.width = `${Math.round(getCostProgress(cost) * 100)}%`;
      refs.btn.classList.toggle('is-tech-ready', ok);
      refs.btn.classList.toggle('is-disabled', !ok && !queueMode);
    }

    // 18 座极简建筑卡（名称 + 数量徽标 + 紧凑造价，详述入随行浮卡）
    const unlockedBlds = DATA.BUILDINGS.filter(b => !b.unlockTech || state.techs[b.unlockTech]);
    const bSig = originSig(state.origin) + '|' + unlockedBlds.map(b => b.id).join(',');
    if (bSig !== sig.buildings) {
      sig.buildings = bSig;
      bGrid.innerHTML = '';
      for (const b of unlockedBlds) {
        const btn = document.createElement('button');
        btn.className = 'evolve-btn sf-compact-card text-left flex flex-col justify-between';
        btn.dataset.bldId = b.id;
        btn.innerHTML = `
          <div class="flex items-center justify-between gap-1.5">
            <span class="text-sm font-bold text-stone-900 truncate">${getBldName(b.id)}</span>
            <span class="mono text-xs font-bold px-2 py-0.5 rounded bg-teal-50 border border-teal-300 text-teal-900 shrink-0" data-lvl>0</span>
          </div>
          <div class="text-xs mono mt-1.5 pt-1 border-t border-stone-200/80 leading-snug" data-cost></div>
          <div class="evolve-btn-fill" data-fill style="width:0%"></div>
        `;
        btn.addEventListener('click', (e) => {
          if (e.shiftKey || queueMode) enqueueItem('building', b.id);
          else buildStructure(b.id, false);
        });
        bindHover(btn, 'bld:' + b.id, () => {
          const bundle = getBulkBuildingCost(b.id, bulkMult);
          return {
            title: `${getBldName(b.id)}（现有 ${state.buildings[b.id] || 0}）`,
            tag: prof.zoneNames[b.zone] || (prof.isAquatic ? '礁邦工程' : '城邦建筑'),
            desc: getBldDesc(b.id),
            effect: getBldShortFx(b.id),
            costHtml: formatCostInline(bundle.cost),
            meta: `建 ${bundle.count} 座：${getCostEtaText(bundle.cost)}`
          };
        });
        bGrid.appendChild(btn);
        bldEls[b.id] = {
          btn,
          lvlEl: btn.querySelector('[data-lvl]'),
          costEl: btn.querySelector('[data-cost]'),
          fillEl: btn.querySelector('[data-fill]'),
          lastCostHtml: ''
        };
      }
    }

    let totalBuilt = 0;
    for (const b of unlockedBlds) {
      const cnt = state.buildings[b.id] || 0;
      totalBuilt += cnt;
      const refs = bldEls[b.id];
      if (!refs) continue;
      const bundle = getBulkBuildingCost(b.id, bulkMult);
      const ok = canAfford(bundle.cost);
      refs.lvlEl.textContent = bundle.count > 1 ? `${cnt} (+${bundle.count})` : String(cnt);
      const html = formatCostInline(bundle.cost);
      if (refs.lastCostHtml !== html) {
        refs.lastCostHtml = html;
        refs.costEl.innerHTML = html;
      }
      refs.fillEl.style.width = `${Math.round(getCostProgress(bundle.cost) * 100)}%`;
      refs.btn.classList.toggle('is-disabled', !ok && !queueMode);
    }
    const buildBadge = document.getElementById('buildTabBadge');
    if (buildBadge) buildBadge.textContent = `(${totalBuilt})`;
  }

  // ----- 人口岗位页（9 极简岗位行 + 工匠重心 + 庆典募兵） -----
  const jobEls = {};
  function renderJobsPanel(force = false) {
    if (force) {
      sig.jobs = '';
      sig.artisanFocus = '';
    }
    const list = document.getElementById('jobsList');
    const summary = document.getElementById('jobsHeaderSummary');
    if (!list) return;

    const prof = getProfile();
    const popCap = getPopCap();
    if (summary) summary.textContent = `总人口 ${state.pop} / ${popCap}`;

    const visibleJobs = DATA.JOBS.filter(j => isJobVisible(j.id));
    const curSig = originSig(state.origin) + '|' + state.defaultJob + '|' + visibleJobs.map(j => j.id).join(',');
    if (curSig !== sig.jobs) {
      sig.jobs = curSig;
      list.innerHTML = '';
      for (const j of visibleJobs) {
        const isDef = state.defaultJob === j.id;
        const jDesc = getJobDesc(j.id);
        const card = document.createElement('div');
        card.className = `rounded-lg bg-white border ${isDef ? 'border-teal-600 ring-1 ring-teal-200' : 'border-stone-300'} px-3 py-2 flex items-center justify-between gap-2 shadow-2xs`;
        card.innerHTML = `
          <div class="min-w-0 flex items-center gap-1.5">
            <button data-setdef class="text-left text-sm font-bold ${j.uncapped ? 'text-stone-900 hover:text-teal-800 cursor-pointer' : 'text-stone-800 cursor-default'} flex items-center gap-1.5 truncate">
              <span class="truncate">${getJobName(j.id)}</span>
              ${isDef ? '<span class="text-xs px-1.5 py-0.5 rounded bg-teal-700 text-amber-50 font-semibold shrink-0">★默认</span>' : ''}
            </button>
          </div>
          <div class="flex items-center gap-1 shrink-0">
            <button data-dec class="w-7 h-7 rounded bg-stone-100 hover:bg-stone-200 border border-stone-300 text-stone-800 font-bold text-sm">-</button>
            <span data-cnt class="mono text-xs font-bold text-teal-900 min-w-[44px] text-center">0</span>
            <button data-inc class="w-7 h-7 rounded bg-teal-700 hover:bg-teal-800 text-white font-bold text-sm">+</button>
            <button data-all class="px-2 h-7 rounded bg-amber-50 hover:bg-amber-100 border border-amber-300 text-amber-900 text-xs font-semibold">全派</button>
          </div>
        `;
        const defBtn = card.querySelector('[data-setdef]');
        if (j.uncapped) defBtn.addEventListener('click', () => setDefaultJob(j.id));
        card.querySelector('[data-dec]').addEventListener('click', () => assignJob(j.id, -1));
        card.querySelector('[data-inc]').addEventListener('click', () => assignJob(j.id, 1));
        card.querySelector('[data-all]').addEventListener('click', () => assignJob(j.id, 999));
        bindHover(card, 'job:' + j.id, () => {
          const cap = getJobCap(j.id);
          const capSrc = Array.isArray(j.capBuildings)
            ? j.capBuildings.map(cb => `${getBldName(cb.id)}(+${cb.per})`).join(' / ')
            : '';
          return {
            title: getJobName(j.id),
            tag: j.uncapped ? '不封顶岗位' : `上限 ${cap}`,
            desc: jDesc,
            meta: j.uncapped ? '点击标题可设为新迁人口默认岗位' : `名额来源：${capSrc}`
          };
        });
        list.appendChild(card);
        jobEls[j.id] = { cntEl: card.querySelector('[data-cnt]') };
      }
    }

    for (const j of visibleJobs) {
      const refs = jobEls[j.id];
      if (!refs) continue;
      const n = state.jobs[j.id] || 0;
      const cap = getJobCap(j.id);
      refs.cntEl.textContent = j.uncapped ? String(n) : `${n}/${cap}`;
    }

    // 工匠打造重心
    const afBar = document.getElementById('artisanFocusBar');
    const afBtns = document.getElementById('artisanFocusBtns');
    if (afBar && afBtns) {
      const showAf = isCraftUnlocked('brick') || isCraftUnlocked('linen');
      afBar.classList.toggle('hidden', !showAf);
      if (showAf) {
        const opts = [{ id: 'auto', label: '均衡打造' }];
        if (isCraftUnlocked('brick')) opts.push({ id: 'brick', label: getResName('brick') });
        if (isCraftUnlocked('linen')) opts.push({ id: 'linen', label: getResName('linen') });
        const afSig = originSig(state.origin) + '|' + state.artisanFocus + '|' + opts.map(o => o.id).join(',');
        if (afSig !== sig.artisanFocus) {
          sig.artisanFocus = afSig;
          afBtns.innerHTML = '';
          for (const o of opts) {
            const b = document.createElement('button');
            const act = state.artisanFocus === o.id;
            b.className = `px-2.5 py-1 rounded border text-xs font-semibold transition ${act ? 'bg-teal-700 text-white border-teal-800' : 'bg-white text-stone-700 border-stone-300 hover:bg-amber-50'}`;
            b.textContent = o.label;
            b.addEventListener('click', () => {
              state.artisanFocus = o.id;
              renderJobsPanel(true);
            });
            afBtns.appendChild(b);
          }
        }
      }
    }

    // 庆典与募兵按钮状态
    const festBtn = document.getElementById('btnFestival');
    if (festBtn) {
      const festName = prof.isAquatic ? '深海和鸣庆典' : '城邦礼乐庆典';
      const cost = getFestivalCost();
      const costLbl = Object.entries(cost).map(([k, v]) => `${v}${getResName(k).slice(0, 1)}`).join('/');
      festBtn.disabled = state.festivalCooldown > 0 || !canAfford(cost);
      festBtn.textContent = state.festivalTimer > 0
        ? `🎉 ${festName} (${Math.ceil(state.festivalTimer)}s)`
        : (state.festivalCooldown > 0 ? `${festName}冷却 (${Math.ceil(state.festivalCooldown)}s)` : `🎉 ${festName} (${costLbl})`);
    }
    const recBtn = document.getElementById('btnRecruitGold');
    if (recBtn) {
      const showRec = !!state.techs.bronze_levy && isBaseResUnlocked('gold');
      recBtn.classList.toggle('hidden', !showRec);
      if (showRec) {
        recBtn.disabled = (state.resources.gold || 0) < 240;
        recBtn.textContent = state.mercBoostTimer > 0
          ? `⚔ 雇佣先锋 (${Math.ceil(state.mercBoostTimer)}s)`
          : `⚔ 重金募兵 (240 ${getResName('gold')})`;
      }
    }
  }

  // ----- 政商外交页（税率滑块 / 4政体 / 2理念分岔 / 集市与商路 / 3邻邦外交） -----
  const govEls = {};
  const marketEls = {};
  const routeEls = {};
  const neighborEls = {};

  function renderDoctrines(force = false) {
    if (force) sig.doctrines = '';
    const list = document.getElementById('doctrineList');
    const titleEl = document.getElementById('doctrineSectionTitle');
    const badgeEl = document.getElementById('doctrineCountBadge');
    if (!list) return;

    const prof = getProfile();
    const picked = state.doctrines || {};
    const forks = DATA.DOCTRINES || [];
    const pickedCount = forks.filter(f => !!picked[f.id]).length;
    if (titleEl) titleEl.textContent = prof.isAquatic ? '📜 礁邦理念分岔' : '📜 城邦理念分岔';
    if (badgeEl) badgeEl.textContent = `${pickedCount} / ${forks.length}`;

    const dSig = originSig(state.origin) + '|' + forks.map(f => `${f.id}:${state.techs[f.unlockTech] ? 1 : 0}:${picked[f.id] || ''}`).join(',');
    if (dSig === sig.doctrines) return;
    sig.doctrines = dSig;

    list.innerHTML = '';
    for (const fork of forks) {
      const fv = DATA.getDoctrineForkDisplay(fork, prof);
      const unlocked = !fork.unlockTech || !!state.techs[fork.unlockTech];
      const chosenId = picked[fork.id] || null;
      const reqTechName = fork.unlockTech && DATA.TECH_BY_ID[fork.unlockTech]
        ? getTechView(DATA.TECH_BY_ID[fork.unlockTech]).name
        : '';

      const wrap = document.createElement('div');
      wrap.className = 'space-y-1.5';
      const head = document.createElement('div');
      head.className = 'flex flex-wrap items-center justify-between gap-1 text-xs';
      head.innerHTML = `
        <span class="font-bold text-stone-800">第${fork.act}幕 · ${fv.title}</span>
        <span class="mono text-xs ${chosenId ? 'text-emerald-800 font-bold' : (unlocked ? 'text-amber-900 font-semibold' : 'text-stone-500')}">
          ${chosenId ? '已定型' : (unlocked ? '可二选一' : `需「${reqTechName}」`)}
        </span>
      `;
      wrap.appendChild(head);

      const grid = document.createElement('div');
      grid.className = 'grid grid-cols-1 sm:grid-cols-2 gap-1.5';
      for (const ch of fv.choices) {
        const isPicked = chosenId === ch.id;
        const isLocked = !unlocked || (chosenId && !isPicked);
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.dataset.doctrineId = ch.id;
        btn.className = `doctrine-card sf-compact-card text-left flex flex-col justify-between gap-1 ${isPicked ? 'is-picked' : (isLocked ? 'is-locked' : '')}`;
        btn.disabled = isLocked || isPicked;
        const statusLbl = isPicked ? '已确立' : (chosenId ? '已放弃' : (unlocked ? '抉择' : '未解锁'));
        const statusCls = isPicked
          ? 'bg-emerald-700 text-white'
          : (unlocked && !chosenId ? 'bg-amber-100 text-amber-950 border border-amber-300' : 'bg-stone-200 text-stone-600');
        btn.innerHTML = `
          <div class="flex items-center justify-between gap-1.5">
            <span class="text-sm font-bold ${isPicked ? 'text-emerald-950' : 'text-stone-900'} truncate">${ch.name}</span>
            <span class="text-xs px-1.5 py-0.5 rounded font-semibold shrink-0 ${statusCls}">${statusLbl}</span>
          </div>
          <div class="text-xs text-emerald-900 font-medium leading-snug">${ch.shortStat}</div>
          <div class="text-xs text-rose-800 leading-snug">代价：${ch.flawShort}</div>
        `;
        btn.addEventListener('click', () => pickDoctrine(fork.id, ch.id));
        bindHover(btn, 'doctrine:' + ch.id, () => ({
          title: ch.name,
          tag: `${fv.title} · ${statusLbl}`,
          desc: ch.desc,
          effect: `增益：${ch.shortStat}`,
          lines: [`权衡代价：${ch.flawShort}`],
          meta: isPicked ? '已永久生效' : (chosenId ? '已选择另一路线' : (unlocked ? '点击永久确立该路线（不可更改）' : `研究「${reqTechName}」后开启抉择`))
        }));
        grid.appendChild(btn);
      }
      wrap.appendChild(grid);
      list.appendChild(wrap);
    }
  }

  function renderCivicPanel(force = false) {
    if (force) {
      sig.gov = '';
      sig.doctrines = '';
      sig.market = '';
      sig.tradeRoutes = '';
      sig.neighbors = '';
    }
    const prof = getProfile();
    const rates = lastRates || computeRates();
    const realm = prof.isAquatic ? '礁邦' : '城邦';

    // --- 1. 税率与国库 ---
    const taxUnlocked = !!state.techs.tax_law;
    const taxLock = document.getElementById('taxLockedNotice');
    const taxBody = document.getElementById('taxControlBody');
    const taxPill = document.getElementById('taxRatePill');
    const taxLive = document.getElementById('taxLiveMetrics');
    const taxNote = document.getElementById('taxMoraleNote');
    const slider = document.getElementById('taxSlider');
    const maxLbl = document.getElementById('taxSliderMaxLbl');

    const zeroTaxBtn = document.querySelector('.tax-preset-btn[data-taxset="0"]');
    if (zeroTaxBtn && zeroTaxBtn.textContent !== '0% 休养(+8%上限)') {
      zeroTaxBtn.textContent = '0% 休养(+8%上限)';
    }
    if (taxLock) {
      taxLock.classList.toggle('hidden', taxUnlocked);
      if (!taxUnlocked) {
        const tlName = getTechView(DATA.TECH_BY_ID.tax_law).name;
        const oligName = getGovView('oligarchy').name;
        taxLock.textContent = `研究「${tlName}」开启 0%–40% 税率调节（${oligName}上限 55%）。`;
      }
    }
    if (taxBody) taxBody.classList.toggle('hidden', !taxUnlocked);
    const maxTax = getMaxTaxRate();
    if (taxPill) taxPill.textContent = taxUnlocked ? `${state.taxRate}%` : '未开征';
    if (taxLive) {
      const bankers = state.jobs.banker || 0;
      const bankerTag = rates.starving ? '饥荒失效' : `+${bankers * 8}%`;
      taxLive.textContent = taxUnlocked
        ? `税收 +${fmt(rates.taxIncome)}/s · ${getJobName('banker')} ${bankers}人 (${bankerTag})`
        : `${getResName('gold')}净流 ${fmtRate(rates.net.gold || 0)}`;
    }
    if (taxUnlocked && slider) {
      if (Number(slider.max) !== maxTax) slider.max = String(maxTax);
      if (document.activeElement !== slider && Number(slider.value) !== state.taxRate) {
        slider.value = String(state.taxRate);
      }
      if (maxLbl) maxLbl.textContent = `${maxTax}%`;
    }
    if (taxNote && taxUnlocked) {
      const td = rates.morale.taxMoraleDelta;
      const capB = rates.morale.lowTaxCapBonus;
      taxNote.textContent = `税率士气 ${td >= 0 ? '+' : ''}${td}%${capB > 0 ? ` · 上限 +${capB}%` : ''}`;
    }

    // --- 2. 城邦政体（极简卡片 + 悬停利弊详情） ---
    const govTitle = document.getElementById('govSectionTitle');
    if (govTitle) govTitle.textContent = prof.isAquatic ? '🏛 礁邦政体' : '🏛 城邦政体';
    const govCurBadge = document.getElementById('govCurrentBadge');
    const govCdBadge = document.getElementById('govCooldownBadge');
    const govAnarchy = document.getElementById('govAnarchyInfo');
    const govGrid = document.getElementById('govGrid');
    const curGovView = getGovView(state.gov);
    if (govCurBadge) govCurBadge.textContent = curGovView.name;
    if (govCdBadge) {
      govCdBadge.textContent = !state.techs.city_charter
        ? `需「${getTechView(DATA.TECH_BY_ID.city_charter).name}」`
        : (state.govCooldown > 0 ? `改制冷却 ${Math.ceil(state.govCooldown)}s` : '可切换政体');
    }
    if (govAnarchy) {
      const pen = computeAnarchyPenalty();
      if (state.gov === 'anarchy') {
        govAnarchy.classList.remove('hidden');
        govAnarchy.textContent = pen > 0
          ? `⚠ 「${curGovView.name}」：人口 ${state.pop} > 12，全产出 -${(pen * 100).toFixed(1)}%，研究「${getTechView(DATA.TECH_BY_ID.city_charter).name}」立制。`
          : `当前「${curGovView.name}」：人口 > 12 将减产，研究「${getTechView(DATA.TECH_BY_ID.city_charter).name}」后四选一。`;
      } else {
        govAnarchy.classList.add('hidden');
      }
    }

    if (govGrid) {
      const gSig = `${originSig(state.origin)}|${state.gov}|${state.techs.city_charter ? 1 : 0}`;
      if (gSig !== sig.gov) {
        sig.gov = gSig;
        govGrid.innerHTML = '';
        for (const g of DATA.GOVERNMENTS.filter(x => x.selectable)) {
          const gv = getGovView(g.id);
          const isCur = state.gov === g.id;
          const card = document.createElement('div');
          card.dataset.govId = g.id;
          card.className = `gov-card sf-compact-card rounded-lg border flex flex-col justify-between gap-1.5 ${isCur ? 'is-active' : 'bg-white border-stone-300'}`;
          card.innerHTML = `
            <div>
              <div class="flex items-center justify-between gap-1.5">
                <span class="text-sm font-bold ${isCur ? 'text-emerald-950' : 'text-stone-900'}">${gv.name}</span>
                <span class="text-xs px-1.5 py-0.5 rounded font-bold shrink-0 ${isCur ? 'bg-emerald-700 text-white' : 'bg-stone-100 text-stone-600'}">${isCur ? '执政中' : '可选'}</span>
              </div>
              <div class="text-xs text-stone-600 mt-1 truncate">${gv.shortTag || gv.pros}</div>
            </div>
            <button data-pickgov class="w-full py-1 rounded text-xs font-bold transition ${isCur ? 'bg-emerald-100 text-emerald-900 cursor-default' : 'bg-emerald-700 hover:bg-emerald-800 text-white disabled:opacity-45'}">
              ${isCur ? '当前政体' : `改制`}
            </button>
          `;
          const pickBtn = card.querySelector('[data-pickgov]');
          pickBtn.addEventListener('click', () => selectGovernment(g.id));
          bindHover(card, 'gov:' + g.id, () => ({
            title: gv.name,
            tag: isCur ? '当前执政政体' : `${realm}政体`,
            desc: `核心优势：${gv.pros}`,
            lines: [`代价权衡：${gv.cons}`],
            meta: !state.techs.city_charter
              ? `需先研究「${getTechView(DATA.TECH_BY_ID.city_charter).name}」`
              : (isCur ? '当前正在实施此政体' : (state.gov !== 'anarchy' && state.govCooldown > 0 ? `改制冷却剩 ${Math.ceil(state.govCooldown)} 秒` : '点击按钮立即改制（冷却 90 秒）'))
          }));
          govGrid.appendChild(card);
          govEls[g.id] = { btn: pickBtn };
        }
      }
      for (const g of DATA.GOVERNMENTS.filter(x => x.selectable)) {
        const refs = govEls[g.id];
        if (!refs) continue;
        const isCur = state.gov === g.id;
        refs.btn.disabled = isCur || !state.techs.city_charter || (state.gov !== 'anarchy' && state.govCooldown > 0);
      }
    }

    // --- 2B. 理念分岔（2 组互斥路线） ---
    renderDoctrines(force);

    // --- 3. 集市买卖 (4:1) & 被动商路 ---
    const mktTitle = document.getElementById('marketSectionTitle');
    if (mktTitle) mktTitle.textContent = prof.isAquatic ? '🌊 暖流易货与洋流商路' : '⛵ 集市交易与被动商路';
    const hasMarket = (state.buildings.market_plaza || 0) >= 1 && isBaseResUnlocked('gold');
    const routeCap = getTradeRouteCap();
    const usedRoutes = getUsedTradeRoutes();

    const rcBadge = document.getElementById('tradeRouteCountBadge');
    if (rcBadge) rcBadge.textContent = `商路 ${usedRoutes} / ${routeCap}`;
    const discBadge = document.getElementById('tradeDiscountBadge');
    if (discBadge) {
      const discPct = Math.round((1 - getTradeDiscountMult()) * 100);
      discBadge.textContent = discPct > 0 ? `采购优惠 -${discPct}%` : (discPct < 0 ? `采购溢价 +${-discPct}%` : '标准商贸价');
    }
    const mktLock = document.getElementById('marketLockedNotice');
    if (mktLock) {
      mktLock.classList.toggle('hidden', hasMarket || routeCap > 0);
      if (!hasMarket && routeCap <= 0) {
        mktLock.textContent = `建造「${getBldName('market_plaza')}」开启 4:1 即时交易；研究「${getTechView(DATA.TECH_BY_ID.trade_routes).name}」并建「${getBldName('harbor_wharf')}」开启被动商路。`;
      }
    }

    // 手动 4:1 即时交易
    const mktBox = document.getElementById('marketManualBox');
    const mktGrid = document.getElementById('marketGrid');
    if (mktBox && mktGrid) {
      mktBox.classList.toggle('hidden', !hasMarket);
      if (hasMarket) {
        const tradeable = DATA.BASE_RESOURCES.filter(r => r.tradeable && isBaseResUnlocked(r.id));
        const mSig = `${originSig(state.origin)}|${tradeable.map(r => r.id).join(',')}`;
        if (mSig !== sig.market) {
          sig.market = mSig;
          mktGrid.innerHTML = '';
          for (const r of tradeable) {
            const card = document.createElement('div');
            card.className = 'rounded-lg bg-white border border-stone-300 p-2 space-y-1.5 shadow-2xs';
            card.innerHTML = `
              <div class="flex items-center justify-between text-xs font-bold">
                <span class="${r.textCls}">${getResName(r.id)}</span>
                <span class="mono text-xs text-stone-600" data-stock>0</span>
              </div>
              <div class="grid grid-cols-2 gap-1">
                <button data-buy class="px-1.5 py-1 rounded bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-bold mono transition disabled:opacity-40">买25</button>
                <button data-sell class="px-1.5 py-1 rounded bg-amber-600 hover:bg-amber-700 text-white text-xs font-bold mono transition disabled:opacity-40">卖25</button>
              </div>
            `;
            const buyBtn = card.querySelector('[data-buy]');
            const sellBtn = card.querySelector('[data-sell]');
            buyBtn.addEventListener('click', () => marketTrade(r.id, 'buy', 25));
            sellBtn.addEventListener('click', () => marketTrade(r.id, 'sell', 25));
            bindHover(card, 'mkt:' + r.id, () => ({
              title: `${getResName(r.id)} · 即时交易`,
              tag: '每手 ×25',
              desc: `买入单价 ${getMarketUnitPrice(r.id, 'buy')} ${getResName('gold')} / 卖出单价 ${getMarketUnitPrice(r.id, 'sell')} ${getResName('gold')}。`,
              meta: `当前库存 ${fmt(state.resources[r.id])}/${fmt(getResourceCap(r.id))}`
            }));
            mktGrid.appendChild(card);
            marketEls[r.id] = { stock: card.querySelector('[data-stock]'), buyBtn, sellBtn };
          }
        }
        const goldUnit = getResName('gold').slice(0, 1);
        for (const r of tradeable) {
          const refs = marketEls[r.id];
          if (!refs) continue;
          const buyCost = Math.max(1, Math.round(getMarketUnitPrice(r.id, 'buy') * 25));
          const sellGain = Math.max(1, Math.round(getMarketUnitPrice(r.id, 'sell') * 25));
          refs.stock.textContent = `${fmt(state.resources[r.id])}/${fmt(getResourceCap(r.id))}`;
          refs.buyBtn.textContent = `买 -${buyCost}${goldUnit}`;
          refs.sellBtn.textContent = `卖 +${sellGain}${goldUnit}`;
          refs.buyBtn.disabled = (state.resources.gold || 0) < buyCost || (state.resources[r.id] || 0) >= getResourceCap(r.id) - 0.5;
          refs.sellBtn.disabled = (state.resources[r.id] || 0) < 25 || (state.resources.gold || 0) >= getResourceCap('gold') - 0.5;
        }
      }
    }

    // 被动商路配额
    const trBox = document.getElementById('tradeRoutesBox');
    const trGrid = document.getElementById('tradeRoutesGrid');
    const trNet = document.getElementById('tradeNetGoldBadge');
    if (trBox && trGrid) {
      trBox.classList.toggle('hidden', routeCap <= 0);
      if (trNet) trNet.textContent = `商路净流 ${fmtRate(rates.tradeNetGold || 0)}`;
      if (routeCap > 0) {
        const tradeable = DATA.BASE_RESOURCES.filter(r => r.tradeable && isBaseResUnlocked(r.id));
        const rSig = `${originSig(state.origin)}|${tradeable.map(r => r.id).join(',')}`;
        if (rSig !== sig.tradeRoutes) {
          sig.tradeRoutes = rSig;
          trGrid.innerHTML = '';
          for (const r of tradeable) {
            const row = document.createElement('div');
            row.className = 'rounded-lg bg-white border border-stone-300 px-2.5 py-2 flex items-center justify-between gap-2 shadow-2xs';
            row.innerHTML = `
              <div class="min-w-0">
                <div class="flex items-center gap-1.5">
                  <span class="text-sm font-bold ${r.textCls}">${getResName(r.id)}</span>
                  <span data-badge class="trade-route-badge mono text-xs px-1.5 py-0.5 rounded">0 条</span>
                </div>
                <div data-flow class="mono text-xs text-stone-500 mt-0.5">未分配</div>
              </div>
              <div class="flex items-center gap-1 shrink-0">
                <button data-imp class="px-2 py-1 rounded bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-bold transition disabled:opacity-40">+进</button>
                <button data-exp class="px-2 py-1 rounded bg-amber-600 hover:bg-amber-700 text-white text-xs font-bold transition disabled:opacity-40">-出</button>
                <button data-clr class="px-2 py-1 rounded bg-stone-100 hover:bg-stone-200 border border-stone-300 text-stone-700 text-xs font-semibold transition disabled:opacity-40">0</button>
              </div>
            `;
            const bImp = row.querySelector('[data-imp]');
            const bExp = row.querySelector('[data-exp]');
            const bClr = row.querySelector('[data-clr]');
            bImp.addEventListener('click', () => adjustTradeRoute(r.id, 1));
            bExp.addEventListener('click', () => adjustTradeRoute(r.id, -1));
            bClr.addEventListener('click', () => clearTradeRoute(r.id));
            bindHover(row, 'route:' + r.id, () => {
              const vm = (lastRates && lastRates.routeVolMult) || 1.0;
              const perLine = (r.routeVol * vm).toFixed(1);
              return {
                title: `${getResName(r.id)} · 被动商路`,
                tag: `单线 ${perLine}/s`,
                desc: `进口按秒花${getResName('gold')}自动补货，出口按秒出售富余赚取${getResName('gold')}（单线价优于手动集市）。`,
                meta: `剩余可用配额：${getTradeRouteCap() - getUsedTradeRoutes()} / ${getTradeRouteCap()} 条`
              };
            });
            trGrid.appendChild(row);
            routeEls[r.id] = {
              badge: row.querySelector('[data-badge]'),
              flow: row.querySelector('[data-flow]'),
              bImp, bExp, bClr
            };
          }
        }
        const volMult = rates.routeVolMult || 1.0;
        const goldUnit = getResName('gold').slice(0, 1);
        for (const r of tradeable) {
          const refs = routeEls[r.id];
          if (!refs) continue;
          const cnt = Math.trunc(state.tradeRoutes[r.id] || 0);
          const vol = Math.abs(cnt) * r.routeVol * volMult;
          if (cnt > 0) {
            const gCost = vol * getMarketUnitPrice(r.id, 'buy') * 0.62;
            refs.badge.textContent = `进 ×${cnt}`;
            refs.badge.className = 'trade-route-badge mono text-xs px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-900 border border-emerald-300 font-bold';
            refs.flow.textContent = `+${vol.toFixed(1)}/s · -${gCost.toFixed(1)}${goldUnit}/s`;
          } else if (cnt < 0) {
            const gGain = vol * getMarketUnitPrice(r.id, 'sell') * 1.15;
            refs.badge.textContent = `出 ×${-cnt}`;
            refs.badge.className = 'trade-route-badge mono text-xs px-1.5 py-0.5 rounded bg-amber-100 text-amber-950 border border-amber-300 font-bold';
            refs.flow.textContent = `-${vol.toFixed(1)}/s · +${gGain.toFixed(1)}${goldUnit}/s`;
          } else {
            refs.badge.textContent = '0 条';
            refs.badge.className = 'trade-route-badge mono text-xs px-1.5 py-0.5 rounded bg-stone-100 text-stone-600 border border-stone-300';
            refs.flow.textContent = `单线 ${(r.routeVol * volMult).toFixed(1)}/s`;
          }
          const free = routeCap - usedRoutes;
          refs.bImp.disabled = free <= 0 && cnt >= 0;
          refs.bExp.disabled = free <= 0 && cnt <= 0;
          refs.bClr.disabled = cnt === 0;
        }
      }
    }

    // --- 4. 周边三邻邦外交与军团（极简卡片 + 悬停详卡） ---
    const nbTitle = document.getElementById('neighborsSectionTitle');
    if (nbTitle) nbTitle.textContent = prof.isAquatic ? '🛡 周边三礁邦外交与礁甲军团' : '🛡 周边三城邦外交与青铜军团';
    const armyPower = computeArmyPower();
    const gpPill = document.getElementById('garrisonPowerPill');
    if (gpPill) gpPill.textContent = `军力 ${armyPower} (${getJobName('soldier')} ${state.jobs.soldier || 0}/${getJobCap('soldier')})`;
    const wwBadge = document.getElementById('warWearyBadge');
    if (wwBadge) {
      const showWw = state.warWearyTimer > 0 && state.gov !== 'autocracy';
      wwBadge.classList.toggle('hidden', !showWw);
      if (showWw) wwBadge.textContent = `厌战 -5% (${Math.ceil(state.warWearyTimer)}s)`;
    }
    const mercBtn = document.getElementById('btnHireMercs');
    if (mercBtn) {
      const showMerc = !!state.techs.bronze_levy && isBaseResUnlocked('gold');
      mercBtn.classList.toggle('hidden', !showMerc);
      if (showMerc) {
        mercBtn.disabled = (state.resources.gold || 0) < 240;
        mercBtn.textContent = state.mercBoostTimer > 0
          ? `🪙 雇佣先锋 (${Math.ceil(state.mercBoostTimer)}s)`
          : `🪙 重金募兵 (240${getResName('gold').slice(0, 1)})`;
      }
    }

    const nbUnlocked = !!state.techs.bronze_levy;
    const nbLock = document.getElementById('neighborsLockedNotice');
    const nbGrid = document.getElementById('neighborsGrid');
    if (nbLock) {
      nbLock.classList.toggle('hidden', nbUnlocked);
      if (!nbUnlocked) {
        nbLock.textContent = `研究「${getTechView(DATA.TECH_BY_ID.bronze_levy).name}」后通联周边三大${realm}。`;
      }
    }
    if (nbGrid) {
      nbGrid.classList.toggle('hidden', !nbUnlocked);
      if (nbUnlocked) {
        const nbSig = originSig(state.origin) + '|' + DATA.NEIGHBORS.map(n => state.neighbors[n.id]?.status || 'neutral').join(',');
        if (nbSig !== sig.neighbors) {
          sig.neighbors = nbSig;
          nbGrid.innerHTML = '';
          for (const nb of DATA.NEIGHBORS) {
            const nv = getNeighborView(nb.id);
            const st = state.neighbors[nb.id];
            const card = document.createElement('div');
            card.className = `neighbor-card sf-compact-card rounded-lg border flex flex-col justify-between gap-2 ${
              st.status === 'allied' ? 'bg-emerald-50/85 border-emerald-400'
              : (st.status === 'tributary' ? 'bg-amber-50/85 border-amber-400' : 'bg-white border-stone-300')
            }`;
            const statusText = st.status === 'allied' ? '🤝 商盟' : (st.status === 'tributary' ? '👑 附庸' : '中立');
            const statusCls = st.status === 'allied'
              ? 'bg-emerald-700 text-white'
              : (st.status === 'tributary' ? 'bg-amber-700 text-white' : 'bg-stone-200 text-stone-700');
            const tribPreview = Object.entries(nb.tribute).map(([k, v]) => `${getResName(k)}+${v}/s`).join(' · ');
            card.innerHTML = `
              <div class="space-y-1">
                <div class="flex items-center justify-between gap-1.5">
                  <span class="text-sm font-bold text-stone-900 truncate">${nv.name}</span>
                  <span class="text-xs px-1.5 py-0.5 rounded font-bold shrink-0 ${statusCls}">${statusText}</span>
                </div>
                <div class="flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-xs mono text-stone-700">
                  <span data-mil>守军 ${nb.mil}</span>
                  <span data-rel>关系 ${st.rel}</span>
                  <span data-intel class="text-teal-800 font-semibold">情报 ${st.intel}/3</span>
                </div>
              </div>
              <div class="grid grid-cols-2 gap-1">
                <button data-spy class="px-1.5 py-1 rounded bg-teal-700 hover:bg-teal-800 text-white text-xs font-bold transition disabled:opacity-40">刺探</button>
                <button data-ally class="px-1.5 py-1 rounded bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-bold transition disabled:opacity-40">商盟</button>
                <button data-raid class="px-1.5 py-1 rounded bg-amber-700 hover:bg-amber-800 text-white text-xs font-bold transition disabled:opacity-40">奇袭</button>
                <button data-vassal class="px-1.5 py-1 rounded bg-rose-700 hover:bg-rose-800 text-white text-xs font-bold transition disabled:opacity-40">收服</button>
              </div>
            `;
            const bSpy = card.querySelector('[data-spy]');
            const bAlly = card.querySelector('[data-ally]');
            const bRaid = card.querySelector('[data-raid]');
            const bVassal = card.querySelector('[data-vassal]');
            bSpy.addEventListener('click', () => spyNeighbor(nb.id));
            bAlly.addEventListener('click', () => allyNeighbor(nb.id));
            bRaid.addEventListener('click', () => raidNeighbor(nb.id));
            bVassal.addEventListener('click', () => vassalizeNeighbor(nb.id));
            bindHover(card, 'nb:' + nb.id, () => {
              const effM = getNeighborEffectiveMil(nb.id);
              const allyC = getNeighborAllyCost(nb.id);
              const allyTxt = Object.entries(allyC).map(([k, v]) => `${getResName(k)} ${v}`).join(' + ');
              return {
                title: `${nv.name}（${statusText}）`,
                tag: nv.specialty,
                desc: `结盟需 ${allyTxt}（永久全局 +3% 且采购 -6%）；奇袭需 ${Math.round(effM * 0.72)} 军力；收服纳贡需 ${effM} 军力。`,
                effect: `附庸岁贡：${tribPreview} · 全局 +4%`,
                meta: `${prof.isAquatic ? '派探子' : '派密探'}需 ${getNeighborSpyCost(nb.id)} ${getResName('gold')}（削弱守军与结盟费）`
              };
            });
            nbGrid.appendChild(card);
            neighborEls[nb.id] = {
              milEl: card.querySelector('[data-mil]'),
              relEl: card.querySelector('[data-rel]'),
              intelEl: card.querySelector('[data-intel]'),
              bSpy, bAlly, bRaid, bVassal
            };
          }
        }

        const hasSpy = !!state.techs.diplomatic_spies && (state.buildings.spy_guild || 0) >= 1;
        const goldUnit = getResName('gold').slice(0, 1);
        for (const nb of DATA.NEIGHBORS) {
          const refs = neighborEls[nb.id];
          const st = state.neighbors[nb.id];
          if (!refs || !st) continue;
          const effMil = getNeighborEffectiveMil(nb.id);
          const raidReq = Math.max(10, Math.round(effMil * 0.72));
          const spyCost = getNeighborSpyCost(nb.id);
          const allyCost = getNeighborAllyCost(nb.id);

          refs.milEl.textContent = `守军 ${effMil}`;
          refs.relEl.textContent = `关系 ${st.rel}`;
          refs.intelEl.textContent = `情报 ${st.intel}/3`;

          const cdTxt = st.cooldown > 0 ? `(${Math.ceil(st.cooldown)}s)` : '';
          refs.bSpy.textContent = st.intel >= 3 ? '情报满' : `${prof.isAquatic ? '探子' : '密探'} ${spyCost}${goldUnit}`;
          refs.bSpy.disabled = !hasSpy || st.intel >= 3 || st.cooldown > 0 || (state.resources.gold || 0) < spyCost;

          refs.bAlly.textContent = st.status === 'allied' ? '已结盟' : (st.status === 'tributary' ? '已附庸' : `商盟`);
          refs.bAlly.disabled = st.status !== 'neutral' || !isCraftUnlocked('linen') || !canAfford(allyCost);

          refs.bRaid.textContent = cdTxt ? `休整${cdTxt}` : `奇袭(${raidReq})`;
          refs.bRaid.disabled = st.cooldown > 0 || armyPower < raidReq || ((state.jobs.soldier || 0) < 1 && state.mercBoostTimer <= 0);

          refs.bVassal.textContent = st.status === 'tributary' ? '已纳贡' : `收服(${effMil})`;
          refs.bVassal.disabled = st.status === 'tributary' || armyPower < effMil || ((state.jobs.soldier || 0) < 1 && state.mercBoostTimer <= 0);
        }
      }
    }
  }

  // ----- 四幕 48 项科技树页（极简持久 DOM + 悬浮详卡） -----
  const techTreeEls = {};
  function renderTechTreePanel(force = false) {
    if (force) sig.techTree = '';
    const wrap = document.getElementById('techTreeSections');
    if (!wrap) return;

    const prof = getProfile();
    const ws = state.wonderStage || 0;
    const hfCnt = (state.buildings.high_furnace || 0) > 0 ? 1 : 0;
    const doneKeys = DATA.TECHS.map(t => (state.techs[t.id] ? '2' : (areTechPrereqsMet(t) ? (areTechExtraReqsMet(t) ? '1' : '3') : '0'))).join('');
    const curSig = `${originSig(state.origin)}|${doneKeys}|w${ws}|h${hfCnt}`;

    if (curSig !== sig.techTree) {
      sig.techTree = curSig;
      const tierMeta = DATA.ACT_META[prof.isAquatic ? 'ocean' : 'land'];
      wrap.innerHTML = '';

      for (const tm of tierMeta) {
        const actTechs = DATA.TECHS.filter(x => x.tier === tm.tier);
        const doneCount = actTechs.filter(x => state.techs[x.id]).length;
        const pct = Math.round((doneCount / Math.max(1, actTechs.length)) * 100);
        const allDone = doneCount === actTechs.length;

        const box = document.createElement('div');
        box.className = 'space-y-1.5';
        const badgeCls = allDone
          ? 'bg-emerald-700 text-amber-50'
          : (doneCount > 0 ? 'bg-amber-100 text-amber-900 border border-amber-300' : 'bg-stone-200 text-stone-600');
        const wonderTag = tm.tier === 4 && state.techs.ziggurat_blueprint
          ? `<span class="text-xs mono px-2 py-0.5 rounded ${ws >= 4 ? 'bg-teal-100 text-teal-900 border border-teal-300' : 'bg-amber-50 text-amber-900 border border-amber-300'} font-semibold">${prof.wonderName} ${ws}/4</span>`
          : '';
        box.innerHTML = `
          <div class="act-header-card flex flex-wrap items-center justify-between gap-2">
            <div class="text-sm font-bold text-stone-900">${tm.title}</div>
            <div class="flex items-center gap-2 shrink-0">
              ${wonderTag}
              <span class="text-xs mono px-2 py-0.5 rounded-full font-bold ${badgeCls}">${doneCount} / ${actTechs.length}</span>
              <div class="w-16 h-1.5 bg-stone-200 rounded-full overflow-hidden hidden sm:block">
                <div class="h-full ${allDone ? 'bg-emerald-600' : 'bg-amber-600'}" style="width:${pct}%"></div>
              </div>
            </div>
          </div>
        `;
        const grid = document.createElement('div');
        grid.className = 'grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-1.5';

        for (const t of actTechs) {
          const done = !!state.techs[t.id];
          const prereqOk = areTechPrereqsMet(t);
          const extraOk = areTechExtraReqsMet(t);
          const avail = !done && prereqOk && extraOk;
          const tv = getTechView(t);
          const cost = getTechCost(t.id);
          const card = document.createElement('button');
          card.dataset.techId = t.id;
          card.className = done
            ? 'sf-compact-card rounded-lg bg-teal-50/90 border border-teal-400 text-left cursor-default flex flex-col justify-between'
            : (prereqOk
              ? `evolve-btn sf-compact-card text-left flex flex-col justify-between ${avail && canAfford(cost) ? 'is-tech-ready' : ''}`
              : 'evolve-ghost-card sf-compact-card text-left cursor-default flex flex-col justify-between');

          const missingPrereqs = (t.prereqs || [])
            .filter(pid => !state.techs[pid])
            .map(pid => getTechView(DATA.TECH_BY_ID[pid]).name);
          const statusLabel = done ? '已掌握' : (avail ? '可研究' : (prereqOk ? '待前提' : '待前置'));
          const statusCls = done
            ? 'bg-teal-700 text-white'
            : (avail ? 'bg-amber-100 text-amber-900 border border-amber-300' : (prereqOk ? 'bg-rose-100 text-rose-800 border border-rose-300' : 'bg-stone-200 text-stone-600'));

          card.innerHTML = `
            <div>
              <div class="flex items-center justify-between gap-1.5">
                <span class="text-sm font-bold truncate ${done ? 'text-teal-950' : (prereqOk ? 'text-stone-900' : 'text-stone-500')}">${tv.name}</span>
                <span class="text-xs px-1.5 py-0.5 rounded mono font-semibold shrink-0 ${statusCls}">${statusLabel}</span>
              </div>
              ${!done && missingPrereqs.length ? `<div class="text-xs text-stone-500 mt-1 truncate">前置：${missingPrereqs.join('、')}</div>` : ''}
              ${!done && (t.requiresHighFurnace || t.requiresWonderStage) ? `<div class="text-xs mono mt-1 ${extraOk ? 'text-teal-800 font-semibold' : 'text-rose-700 font-semibold'}">前提：${getTechExtraReqText(t)}</div>` : ''}
            </div>
            ${done
              ? `<div class="text-xs text-teal-800 mt-1 truncate">${tv.effectTag}</div>`
              : `<div class="text-xs mono mt-1.5 pt-1 border-t border-stone-200/70" data-cost>${formatCostInline(cost)}</div>`}
          `;
          if (prereqOk && !done) card.addEventListener('click', () => researchTech(t.id));
          bindHover(card, 'techtree:' + t.id, () => {
            const ex = getTechExtraReqText(t);
            const c = getTechCost(t.id);
            const lines = [];
            if (missingPrereqs.length) lines.push(`需先研究：${missingPrereqs.join('、')}`);
            if (ex) lines.push(`额外前提：${ex}`);
            return {
              title: tv.name,
              tag: done ? `第 ${t.tier} 幕 · 已掌握` : (avail ? `第 ${t.tier} 幕 · 可研究` : `第 ${t.tier} 幕 · 未解锁`),
              desc: tv.desc,
              effect: tv.effectTag,
              lines: lines.length ? lines : null,
              costHtml: done ? '' : formatCostInline(c),
              meta: done ? '效果已永久生效' : getCostEtaText(c)
            };
          });
          grid.appendChild(card);
          techTreeEls[t.id] = { card, done, prereqOk, extraOk, costEl: card.querySelector('[data-cost]'), lastCostHtml: '' };
        }
        box.appendChild(grid);
        wrap.appendChild(box);
      }
    }

    for (const t of DATA.TECHS) {
      const refs = techTreeEls[t.id];
      if (!refs || refs.done) continue;
      const cost = getTechCost(t.id);
      if (refs.costEl) {
        const html = formatCostInline(cost);
        if (refs.lastCostHtml !== html) {
          refs.lastCostHtml = html;
          refs.costEl.innerHTML = html;
        }
      }
      if (refs.prereqOk) {
        const ok = refs.extraOk && canAfford(cost);
        refs.card.classList.toggle('is-tech-ready', ok);
        refs.card.classList.toggle('is-disabled', !ok);
      }
    }
  }

  // ----- 族群特质页 -----
  function renderTraitsPanel(force = false) {
    if (force) sig.traits = '';
    const heroEl = document.getElementById('traitsHeroCard');
    const gridEl = document.getElementById('activeEffectsGrid');
    const countEl = document.getElementById('activeEffectsCount');
    if (!heroEl || !gridEl) return;

    const curSig = originSig(state.origin);
    if (curSig === sig.traits) return;
    sig.traits = curSig;

    const o = state.origin;
    const sp = SHARED.getSpeciesById(o.speciesId) || SHARED.SPECIES_CATALOG[0];
    const genus = SHARED.getGenusById(o.genusId) || SHARED.GENERA[0];
    const hab = SHARED.getHabitatById(o.habitat) || SHARED.HABITAT_OPTIONS[0];
    const mods = getMods();
    const prof = getProfile();
    const spriteUri = SHARED.getSpeciesSpriteUri(sp);

    const spriteHtml = spriteUri
      ? `<img src="${spriteUri}" alt="${sp.name}" class="w-14 h-14 object-contain pixel-art-img rounded-lg bg-emerald-50 border border-emerald-300 p-1 shrink-0" />`
      : `<div class="w-14 h-14 rounded-lg bg-teal-100 border border-teal-300 flex items-center justify-center text-lg font-bold text-teal-900 shrink-0">${sp.name.slice(0, 1)}</div>`;

    const modeTags = [];
    if (prof.isAquatic) modeTags.push('<span class="px-2 py-0.5 rounded bg-teal-100 text-teal-900 border border-teal-300 text-xs font-semibold">🌊 水栖深海青铜礁邦</span>');
    if (prof.isFungi) modeTags.push('<span class="px-2 py-0.5 rounded bg-amber-100 text-amber-900 border border-amber-300 text-xs font-semibold">🍄 菌肥循环庄园</span>');
    if (mods.queueCapBonus > 0) modeTags.push(`<span class="px-2 py-0.5 rounded bg-teal-100 text-teal-900 border border-teal-300 text-xs font-semibold">🐙 队列上限 ${getQueueCap()} 格</span>`);
    if (o.era1WonderStage >= 4) modeTags.push('<span class="px-2 py-0.5 rounded bg-emerald-100 text-emerald-950 border border-emerald-300 text-xs font-semibold">🏛 继承石器奇观</span>');

    heroEl.innerHTML = `
      <div class="flex flex-col sm:flex-row sm:items-center gap-3">
        ${spriteHtml}
        <div class="min-w-0 flex-1 space-y-1">
          <div class="flex flex-wrap items-center gap-1.5">
            <span class="text-base font-bold text-stone-900">${sp.name}</span>
            <span class="text-xs px-2 py-0.5 rounded border ${genus.badgeCls} font-semibold">${genus.name} · ${sp.clade}</span>
            <span class="text-xs px-2 py-0.5 rounded bg-white border border-stone-300 text-stone-700 font-medium">${hab.name}</span>
          </div>
          <p class="text-xs text-stone-600 leading-snug">${sp.lore}</p>
          ${modeTags.length ? `<div class="flex flex-wrap gap-1 pt-0.5">${modeTags.join('')}</div>` : ''}
        </div>
      </div>
    `;

    const list = mods.activeEffectsList || [];
    if (countEl) countEl.textContent = `${list.length} 项生效`;
    gridEl.innerHTML = list.map(fx => {
      const cls = fx.tone === 'pos'
        ? 'bg-emerald-50/85 border-emerald-300 text-emerald-950'
        : (fx.tone === 'neg' ? 'bg-rose-50/85 border-rose-300 text-rose-950' : 'bg-amber-50/85 border-amber-300 text-amber-950');
      const badgeCls = fx.tone === 'pos' ? 'bg-emerald-700 text-white' : (fx.tone === 'neg' ? 'bg-rose-700 text-white' : 'bg-amber-700 text-white');
      return `
        <div class="rounded-lg border p-2.5 ${cls}">
          <div class="flex items-center justify-between gap-1.5">
            <span class="text-sm font-bold">${fx.name}</span>
            <span class="text-xs px-1.5 py-0.5 rounded ${badgeCls} font-semibold shrink-0">${fx.source}</span>
          </div>
          <div class="text-xs opacity-90 mt-1 leading-snug">${fx.desc}</div>
        </div>
      `;
    }).join('');
  }

  // ----- 队列与日志 -----
  function renderQueue() {
    const badge = document.getElementById('queueCountBadge');
    const list = document.getElementById('queueList');
    if (!list) return;
    const cap = getQueueCap();
    if (badge) badge.textContent = `${state.queue.length}/${cap}`;

    const qSig = state.queue.map(q => `${q.kind}:${q.id}`).join(',') + '|' + cap;
    if (qSig === sig.queue) return;
    sig.queue = qSig;

    if (!state.queue.length) {
      list.innerHTML = '<div class="text-stone-400 text-xs py-1 text-center">暂无排队（Q+点可加入）</div>';
      return;
    }
    list.innerHTML = '';
    state.queue.forEach((item, idx) => {
      const row = document.createElement('div');
      row.className = 'flex items-center justify-between gap-1 px-2 py-1 rounded bg-amber-50/80 border border-stone-200 text-xs';
      const label = item.kind === 'tech'
        ? `突破：${getTechView(DATA.TECH_BY_ID[item.id]).name}`
        : `工程：${getBldName(item.id)}`;
      row.innerHTML = `<span class="truncate text-stone-800 font-medium">${idx + 1}. ${label}</span><button class="text-stone-400 hover:text-rose-700 px-1 font-bold">✕</button>`;
      row.querySelector('button').addEventListener('click', () => {
        state.queue.splice(idx, 1);
        renderQueue();
      });
      list.appendChild(row);
    });
  }

  function renderLogs() {
    const box = document.getElementById('logContainer');
    if (!box) return;
    const items = state.logs.filter(l => logFilter === 'all' || l.cat === logFilter);
    const lSig = logFilter + '|' + (items[0] ? items[0].id : 0) + '|' + items.length;
    if (lSig === sig.logs) return;
    sig.logs = lSig;

    box.innerHTML = items.map(l => {
      const cls = l.cat === 'crisis'
        ? 'bg-rose-50/90 border-rose-200 text-rose-950'
        : (l.cat === 'milestone' ? 'bg-emerald-50/90 border-emerald-200 text-stone-800' : 'bg-stone-50/80 border-stone-200/80 text-stone-700');
      return `<div class="rounded px-2 py-1 border ${cls}"><span class="mono text-xs text-stone-400 mr-1">D${l.day}</span>${l.text}</div>`;
    }).join('');
  }

  // ----- 区域导航栏同步 -----
  function syncZoneNavLabels() {
    const prof = getProfile();
    let active = SCENE.getActiveZone();
    if (active !== 'overview' && !DATA.isZoneUnlocked(active, state)) {
      SCENE.exitToOverview();
      active = 'overview';
    }
    const unlockSig = ['bronze_plough', 'bronze_levy', 'river_wharf'].map(k => (state.techs[k] ? '1' : '0')).join('');
    const zSig = originSig(state.origin) + '|' + active + '|' + unlockSig;
    if (zSig === sig.zoneNav) return;
    sig.zoneNav = zSig;

    const shortLabels = {
      overview: '总览',
      acropolis: '王庭',
      foundry: prof.isAquatic ? '铸区' : '铸坊',
      farmland: prof.isAquatic ? '藻庄' : '农庄',
      frontier: '矿堡',
      harbor: prof.isAquatic ? '洋流' : '商栈'
    };
    document.querySelectorAll('.zone-nav-btn').forEach(btn => {
      const zid = btn.getAttribute('data-zone');
      const unlocked = zid === 'overview' || DATA.isZoneUnlocked(zid, state);
      const baseLbl = shortLabels[zid] || zid;
      btn.textContent = unlocked ? baseLbl : `🔒${baseLbl}`;
      btn.dataset.locked = unlocked ? '0' : '1';
      if (unlocked) {
        btn.title = zid === 'overview'
          ? (prof.isAquatic ? '深海礁邦总览' : '青铜城邦总览')
          : DATA.getZoneDisplayName(zid, state, prof);
      } else {
        const lockInfo = DATA.getZoneUnlockInfo(zid, prof);
        btn.title = lockInfo ? lockInfo.lockedToast : '尚未开辟';
      }
      const isAct = unlocked && zid === active;
      btn.classList.toggle('bg-teal-700', isAct);
      btn.classList.toggle('text-white', isAct);
      btn.classList.toggle('font-semibold', isAct);
      btn.classList.toggle('text-stone-700', unlocked && !isAct);
      btn.classList.toggle('hover:bg-amber-100', unlocked && !isAct);
      btn.classList.toggle('opacity-50', !unlocked);
      btn.classList.toggle('text-stone-500', !unlocked);
      btn.classList.toggle('cursor-not-allowed', !unlocked);
    });

    const badge = document.getElementById('zoneStatusBadge');
    const exitBtn = document.getElementById('btnExitZone');
    const quickStatus = document.getElementById('stageQuickStatus');
    const unlockedCount = DATA.ZONES.filter(z => DATA.isZoneUnlocked(z.id, state)).length;
    const realm = prof.isAquatic ? '深海礁区' : '城邦区';
    if (active === 'overview') {
      if (badge) badge.textContent = prof.isAquatic ? '深海礁邦总览' : '青铜城邦总览';
      if (exitBtn) exitBtn.classList.add('hidden');
      if (quickStatus) quickStatus.textContent = `已开辟 ${unlockedCount}/5 ${realm} · 点击进入互动`;
    } else {
      const zName = DATA.getZoneDisplayName(active, state, prof);
      if (badge) badge.textContent = zName;
      if (exitBtn) exitBtn.classList.remove('hidden');
      if (quickStatus) quickStatus.textContent = '点击设施直接互动 · Esc 返回总览';
    }
  }

  // ----- 100ms 轻量文本与数值刷新 -----
  function refreshFastUI() {
    const prof = getProfile();
    const rates = lastRates || computeRates();
    const season = getSeason();
    const popCap = getPopCap();
    const pct = computeEraProgressPct();

    const titleEl = document.getElementById('cityTitle');
    if (titleEl) titleEl.textContent = `${state.origin.speciesName}${prof.cityTitleSuffix}`;
    const tierEl = document.getElementById('tierBadge');
    if (tierEl) tierEl.textContent = getSettlementTier();
    const govHdr = document.getElementById('govHeaderBadge');
    if (govHdr) govHdr.textContent = getGovView(state.gov).name;

    const cwEl = document.getElementById('clockWeatherBadge');
    if (cwEl) {
      cwEl.textContent = prof.isAquatic ? season.oceanBadge : season.landBadge;
    }

    const moraleEl = document.getElementById('moraleBadge');
    if (moraleEl) {
      moraleEl.textContent = `士气 ${rates.morale.value}%`;
    }

    const warnEl = document.getElementById('foodWarnBadge');
    if (warnEl) warnEl.classList.toggle('hidden', !rates.starving);

    // 动态适配水栖/陆地标题（零干陆漏词）
    const lblBaseRes = document.getElementById('lblBaseResTitle');
    if (lblBaseRes) lblBaseRes.textContent = prof.isAquatic ? '礁邦资源' : '城邦资源';
    const lblCitySt = document.getElementById('lblCityStatusTitle');
    if (lblCitySt) lblCitySt.textContent = prof.isAquatic ? '礁邦概况' : '城邦概况';
    const lblBlds = document.getElementById('lblBuildingsSection');
    if (lblBlds) lblBlds.textContent = prof.isAquatic ? '深海礁邦工程（18 座）' : '城邦建筑（18 座）';
    const lblCivicAct = document.getElementById('civicActionTitle');
    if (lblCivicAct) lblCivicAct.textContent = prof.isAquatic ? '深海庆典与动员' : '城邦庆典与动员';
    const logTitle = document.getElementById('logPanelTitle');
    if (logTitle) logTitle.textContent = prof.isAquatic ? '礁邦编年' : '城邦日志';

    // 手动采掘按钮
    document.getElementById('lblGatherFood').textContent = prof.manualLabels.food;
    document.getElementById('hintGatherFood').textContent = `+${getManualGain('food')} ${getResName('food')}`;
    document.getElementById('lblGatherLumber').textContent = prof.manualLabels.lumber;
    document.getElementById('hintGatherLumber').textContent = `+${getManualGain('lumber')} ${getResName('lumber')}`;
    document.getElementById('lblGatherStone').textContent = prof.manualLabels.stone;
    document.getElementById('hintGatherStone').textContent = `+${getManualGain('stone')} ${getResName('stone')}`;
    const og = getManualGain('ore');
    document.getElementById('lblGatherOre').textContent = prof.manualLabels.ore;
    document.getElementById('hintGatherOre').textContent = og.tin > 0 ? `+${og.copper}铜 +${og.tin}锡` : `+${og.copper} ${getResName('copper')}`;

    // 左侧城邦概况
    document.getElementById('statEraPct').textContent = `${pct}%`;
    document.getElementById('eraProgressBar').style.width = `${pct}%`;
    document.getElementById('nextGoalText').textContent = getNextGoalHint();
    document.getElementById('statPop').textContent = `${state.pop} / ${popCap}`;
    document.getElementById('popGrowthBar').style.width = `${Math.round(Math.min(1, state.popProgress) * 100)}%`;
    document.getElementById('statMorale').textContent = `${rates.morale.value}% (×${rates.morale.prodMult.toFixed(2)})`;
    document.getElementById('statTaxRate').textContent = state.techs.tax_law ? `${state.taxRate}% (+${fmt(rates.taxIncome)}/s)` : '未征税';
    document.getElementById('statTradeRoutesMini').textContent = `${getUsedTradeRoutes()} / ${getTradeRouteCap()} 条`;
    document.getElementById('statArmyPower').textContent = String(computeArmyPower());
    document.getElementById('statSpeciesMini').textContent = `${state.origin.speciesName} · ${state.origin.habitatName}`;

    const wonderRow = document.getElementById('wonderStatusRow');
    if (wonderRow) {
      const showW = !!state.techs.ziggurat_blueprint || (state.wonderStage || 0) > 0;
      wonderRow.classList.toggle('hidden', !showW);
      if (showW) {
        document.getElementById('lblWonderMini').textContent = prof.wonderName;
        const ws = state.wonderStage || 0;
        document.getElementById('statWonderMini').textContent = ws >= 4 ? '4 / 4 落成' : `${ws} / 4 阶`;
      }
    }

    const cerBtn = document.getElementById('btnOpenCeremony');
    if (cerBtn) cerBtn.classList.toggle('hidden', !(state.era2Completed || state.techs.dawn_of_iron));

    // 标签页徽标
    const jobsBadge = document.getElementById('jobsTabBadge');
    if (jobsBadge) jobsBadge.textContent = `${state.pop}/${popCap}`;
    const techDone = DATA.TECHS.filter(t => state.techs[t.id]).length;
    const techBadge = document.getElementById('techTabBadge');
    if (techBadge) techBadge.textContent = `${techDone}/${DATA.TECHS.length}`;
    const civicBadge = document.getElementById('civicTabBadge');
    if (civicBadge) {
      civicBadge.textContent = state.techs.tax_law ? `税${state.taxRate}%·路${getUsedTradeRoutes()}` : getGovView(state.gov).name.slice(0, 4);
    }

    // 敌袭横幅
    const raidBanner = document.getElementById('raidBanner');
    if (raidBanner) {
      const r = state.raid;
      const showRaid = r && r.phase !== 'none';
      raidBanner.classList.toggle('hidden', !showRaid);
      if (showRaid) {
        const def = computeArmyPower() + (r.manualHits || 0);
        document.getElementById('raidPhaseTag').textContent = r.phase === 'warn' ? '边防预警' : '敌军抵近';
        document.getElementById('raidTitle').textContent = `${r.name}（目标：${DATA.getZoneDisplayName(r.zone, state, prof)}）`;
        document.getElementById('raidCountdown').textContent = `${Math.ceil(r.remaining)}秒`;
        document.getElementById('raidDesc').textContent = `我方军力 ${def} vs 来犯敌力 ${r.power} — 派${getJobName('soldier')}驻防或点击右侧迎敌！`;
      }
    }

    renderEventPill();
    renderEventBuffsStrip();
    renderBaseResources();
    renderCraftResources();
    syncZoneNavLabels();
    if (activeTab === 'build') renderBuildPanel(false);
    else if (activeTab === 'jobs') renderJobsPanel(false);
    else if (activeTab === 'civic') renderCivicPanel(false);
    else if (activeTab === 'tech') renderTechTreePanel(false);
    else if (activeTab === 'traits') renderTraitsPanel(false);
    renderQueue();
    renderLogs();
    if (hoveredFn) setHoverBox(hoveredFn(), { isRefresh: true });
  }

  function renderAllPanels(force = false) {
    if (force) {
      for (const k of Object.keys(sig)) sig[k] = '';
    }
    lastRates = computeRates();
    renderBaseResources();
    renderCraftResources();
    renderBuildPanel(force);
    renderJobsPanel(force);
    renderCivicPanel(force);
    renderTechTreePanel(force);
    renderTraitsPanel(force);
    renderQueue();
    renderLogs();
    refreshFastUI();
    if (!hoveredKey) setHoverBox(null);
  }

  function switchTab(tabName) {
    if (!['build', 'jobs', 'civic', 'tech', 'traits'].includes(tabName)) return;
    activeTab = tabName;
    document.querySelectorAll('.evolve-tab').forEach(b => {
      b.classList.toggle('active', b.getAttribute('data-tab') === activeTab);
    });
    document.getElementById('panelBuild').classList.toggle('hidden', activeTab !== 'build');
    document.getElementById('panelJobs').classList.toggle('hidden', activeTab !== 'jobs');
    document.getElementById('panelCivic').classList.toggle('hidden', activeTab !== 'civic');
    document.getElementById('panelTech').classList.toggle('hidden', activeTab !== 'tech');
    document.getElementById('panelTraits').classList.toggle('hidden', activeTab !== 'traits');
    const sc = document.getElementById('tabContentScroll');
    if (sc) sc.scrollTop = 0;
    refreshFastUI();
  }

  // =========================================================================
  // 14. 开局继承 / 23 物种 × 6 地形快速开局弹窗
  // =========================================================================
  let quickSelSpeciesId = 'homo_sapiens';
  let quickSelHabitatId = 'valley';
  let quickSelImprint1 = 'fluid_membrane';
  let quickSelImprint2 = 'heterotrophy';
  let quickFilter = 'all';

  function startNewCity(origin) {
    state = createFreshState(origin);
    cachedOriginSig = '';
    if (SCENE.resetProgressionTracker) SCENE.resetProgressionTracker();
    SCENE.exitToOverview();
    saveGame();
    closeStartModal();
    hoveredKey = null;
    hoveredEl = null;
    hoveredFn = null;
    renderAllPanels(true);
    setHoverBox(null);
    showToast(`欢迎【${state.origin.speciesName}】开启青铜时代！`);
  }

  function renderInheritTab() {
    const box = document.getElementById('inheritDetectedBox');
    if (!box) return;
    const detected = detectPriorOrigin();
    if (!detected) {
      box.innerHTML = `
        <div class="text-xs font-bold text-stone-700">未检测到石器或史前时代的物种档案</div>
        <p class="text-[11px] text-stone-600 mt-1">你可以先体验 <a href="./stone.html" class="text-amber-800 underline font-semibold">石器时代</a>，或直接切到右侧「⚡ 快速体验」自由挑选全部 23 族开启青铜城邦！</p>
      `;
      return;
    }
    const sp = SHARED.getSpeciesById(detected.speciesId);
    const genus = SHARED.getGenusById(detected.genusId);
    const spriteUri = SHARED.getSpeciesSpriteUri(sp);
    const impNames = (detected.imprints || []).map(id => SHARED.getEarlyImprintById(id)?.name).filter(Boolean);
    const prof = DATA.getTribeProfile(detected);
    const srcBadge = detected.source && detected.source.startsWith('era1') ? '已检测到石器时代档案' : '已检测到史前档案';

    box.innerHTML = `
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div class="flex items-center gap-3 min-w-0">
          ${spriteUri ? `<img src="${spriteUri}" alt="${sp.name}" class="w-12 h-12 object-contain pixel-art-img rounded-lg bg-emerald-50 border border-emerald-300 p-1 shrink-0" />` : ''}
          <div class="min-w-0">
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="px-1.5 py-0.2 rounded bg-emerald-700 text-white text-[10px] font-bold">${srcBadge}</span>
              <span class="text-sm font-bold text-stone-900">${sp.name}</span>
              <span class="text-[10.5px] text-stone-600">${genus.name} · ${detected.habitatName}</span>
            </div>
            <div class="text-[11px] text-stone-600 mt-0.5">${sp.tagline}${prof.isAquatic ? ' · 深海青铜礁邦' : ''}</div>
            <div class="text-[10.5px] text-teal-800 mt-0.5">早期印记：${impNames.length ? impNames.join('、') : '无'}${detected.era1WonderStage >= 4 ? ` · 继承石器奇观 4/4` : ''}</div>
          </div>
        </div>
        <button id="btnStartInherited" class="px-4 py-2 rounded-lg bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-bold shrink-0 shadow-xs transition">
          继承并开启青铜时代 →
        </button>
      </div>
    `;
    document.getElementById('btnStartInherited').addEventListener('click', () => startNewCity(detected));
  }

  function renderQuickTab() {
    const grid = document.getElementById('quickSpeciesGrid');
    const habBox = document.getElementById('quickHabitatList');
    const impBox = document.getElementById('quickImprintList');
    const sumBox = document.getElementById('quickSummaryText');
    if (!grid || !habBox || !impBox) return;

    const list = SHARED.SPECIES_CATALOG.filter(sp => {
      if (quickFilter === 'all') return true;
      if (quickFilter === 'aquatic') return SHARED.isAquaticSpecies(sp.id);
      if (quickFilter === 'plant') return SHARED.isPlantSpecies(sp.id);
      if (quickFilter === 'fungi') return SHARED.isFungiSpecies(sp.id);
      return !SHARED.isAquaticSpecies(sp.id) && !SHARED.isPlantSpecies(sp.id) && !SHARED.isFungiSpecies(sp.id);
    });

    grid.innerHTML = '';
    for (const sp of list) {
      const sel = sp.id === quickSelSpeciesId;
      const uri = SHARED.getSpeciesSpriteUri(sp);
      const isAq = SHARED.isAquaticSpecies(sp.id);
      const card = document.createElement('button');
      card.className = `rounded-lg border p-1.5 text-left flex items-center gap-2 transition ${sel ? 'bg-emerald-100/90 border-emerald-600 ring-1 ring-emerald-400' : 'bg-white border-stone-300 hover:border-teal-500'}`;
      card.innerHTML = `
        ${uri ? `<img src="${uri}" alt="${sp.name}" class="w-8 h-8 object-contain pixel-art-img shrink-0 rounded bg-amber-50/70 p-0.5" />` : `<div class="w-8 h-8 rounded bg-teal-100 flex items-center justify-center text-xs font-bold shrink-0">${sp.name.slice(0, 1)}</div>`}
        <div class="min-w-0">
          <div class="text-[11px] font-bold text-stone-900 truncate">${sp.name}${isAq ? ' 🌊' : ''}</div>
          <div class="text-[9.5px] text-stone-500 truncate">${sp.clade}</div>
        </div>
      `;
      card.addEventListener('click', () => {
        quickSelSpeciesId = sp.id;
        quickSelHabitatId = SHARED.getRecommendedHabitat(sp);
        renderQuickTab();
      });
      grid.appendChild(card);
    }

    const selSp = SHARED.getSpeciesById(quickSelSpeciesId) || SHARED.SPECIES_CATALOG[0];
    const recHab = SHARED.getRecommendedHabitat(selSp);
    habBox.innerHTML = '';
    for (const h of SHARED.HABITAT_OPTIONS) {
      const sel = h.id === quickSelHabitatId;
      const btn = document.createElement('button');
      btn.className = `rounded-lg border px-2 py-1.5 text-left transition ${sel ? 'bg-teal-50 border-teal-600 text-teal-950' : 'bg-stone-50/70 border-stone-300 text-stone-700 hover:bg-white'}`;
      btn.innerHTML = `
        <div class="text-[11px] font-bold flex items-center justify-between">
          <span>${h.name}</span>
          ${h.id === recHab ? '<span class="text-[9px] text-teal-700">推荐</span>' : ''}
        </div>
        <div class="text-[9.5px] text-stone-500 truncate">${h.desc.split('：')[1] || h.desc}</div>
      `;
      btn.addEventListener('click', () => { quickSelHabitatId = h.id; renderQuickTab(); });
      habBox.appendChild(btn);
    }

    const g1 = SHARED.EARLY_IMPRINTS.filter(x => x.group === 'imprint1');
    const g2 = SHARED.EARLY_IMPRINTS.filter(x => x.group === 'imprint2');
    const renderPair = (label, pair, curVal, onPick) => {
      const wrap = document.createElement('div');
      wrap.className = 'space-y-1';
      wrap.innerHTML = `<div class="text-[10.5px] text-stone-500 font-semibold">${label}</div>`;
      const row = document.createElement('div');
      row.className = 'grid grid-cols-2 gap-1.5';
      for (const imp of pair) {
        const active = curVal === imp.id;
        const b = document.createElement('button');
        b.className = `rounded-lg border px-2 py-1 text-left transition ${active ? 'bg-emerald-50 border-emerald-500 text-emerald-950' : 'bg-stone-50 border-stone-300 text-stone-600'}`;
        b.innerHTML = `<div class="text-[11px] font-bold">${imp.name}</div><div class="text-[9.5px] opacity-80 leading-tight">${imp.stoneEffectDesc}</div>`;
        b.addEventListener('click', () => { onPick(imp.id); renderQuickTab(); });
        row.appendChild(b);
      }
      wrap.appendChild(row);
      return wrap;
    };
    impBox.innerHTML = '';
    impBox.appendChild(renderPair('早期外膜印记', g1, quickSelImprint1, v => { quickSelImprint1 = v; }));
    impBox.appendChild(renderPair('早期代谢印记', g2, quickSelImprint2, v => { quickSelImprint2 = v; }));

    const selHab = SHARED.getHabitatById(quickSelHabitatId) || SHARED.HABITAT_OPTIONS[0];
    const selGenus = SHARED.getGenusById(selSp.genusId);
    const prof = DATA.getTribeProfile({ speciesId: selSp.id });
    if (sumBox) {
      sumBox.innerHTML = `
        <strong>${selSp.name}</strong>（${selGenus.name} · ${selHab.name}）
        ${prof.isAquatic ? '<span class="ml-1 px-1.5 py-0.2 rounded bg-teal-100 text-teal-900 text-[10px] font-semibold">深海青铜礁邦</span>' : ''}
        <div class="text-[11px] text-stone-600 mt-0.5">+${selSp.posTraits.map(t => t.name).join('、+')} · <span class="text-rose-800">-${selSp.negTrait.name}</span></div>
      `;
    }
  }

  function switchStartTab(tab) {
    document.getElementById('startTabInherit').classList.toggle('hidden', tab !== 'inherit');
    document.getElementById('startTabQuick').classList.toggle('hidden', tab !== 'quick');
    document.querySelectorAll('.start-tab-btn').forEach(b => {
      const on = b.getAttribute('data-starttab') === tab;
      b.classList.toggle('bg-[#fcf9f2]', on);
      b.classList.toggle('text-teal-900', on);
      b.classList.toggle('border-stone-300', on);
      b.classList.toggle('font-bold', on);
      b.classList.toggle('border-transparent', !on);
      b.classList.toggle('text-stone-600', !on);
    });
  }

  function openStartModal(allowClose, defaultTab) {
    const modal = document.getElementById('bronzeStartModal');
    const closeBtn = document.getElementById('btnCloseStartModal');
    if (closeBtn) closeBtn.classList.toggle('hidden', !allowClose);
    renderInheritTab();
    renderQuickTab();
    const detected = detectPriorOrigin();
    switchStartTab(defaultTab || (detected ? 'inherit' : 'quick'));
    modal.classList.remove('hidden');
    modal.classList.add('flex');
  }

  function closeStartModal() {
    const modal = document.getElementById('bronzeStartModal');
    if (!modal) return;
    modal.classList.add('hidden');
    modal.classList.remove('flex');
  }

  // =========================================================================
  // 15. 16:9 视窗适配与剪贴板工具
  // =========================================================================
  function fitStageViewport() {
    const stageEl = document.getElementById('bioStage');
    const frameEl = document.getElementById('stageFrame');
    if (!stageEl) return;
    const ratio = 416 / 234;
    const availW = Math.max(280, (frameEl && frameEl.clientWidth) || stageEl.parentElement.clientWidth || 720);
    const maxH = stageExpanded && frameEl
      ? Math.max(220, frameEl.clientHeight || (window.innerHeight - 60))
      : Math.max(190, Math.min(window.innerHeight * 0.44, 420));
    let w = availW;
    let h = w / ratio;
    if (h > maxH) { h = maxH; w = h * ratio; }
    w = Math.floor(w);
    h = Math.floor(h);
    stageEl.style.width = w + 'px';
    stageEl.style.height = h + 'px';
    stageEl.style.aspectRatio = '';
    if (frameEl && !stageExpanded) frameEl.style.height = h + 'px';
    else if (frameEl) frameEl.style.height = '';
    SCENE.resize();
  }

  function setStageExpanded(on) {
    stageExpanded = !!on;
    const wrap = document.getElementById('stageWrap');
    const btn = document.getElementById('btnExpandStage');
    wrap.classList.toggle('is-expanded', stageExpanded);
    btn.textContent = stageExpanded ? '退出大屏' : '大屏视窗';
    requestAnimationFrame(() => fitStageViewport());
  }

  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).catch(() => {});
    }
    const ta = document.createElement('textarea');
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand('copy'); } catch (_) {}
    document.body.removeChild(ta);
    return Promise.resolve();
  }

  // =========================================================================
  // 16. 事件绑定、调试接口与主循环启动
  // =========================================================================
  function bindEvents() {
    document.querySelectorAll('.mult-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const raw = btn.getAttribute('data-mult');
        bulkMult = raw === 'max' ? 'max' : Number(raw);
        document.querySelectorAll('.mult-btn').forEach(b => {
          const on = b === btn;
          b.classList.toggle('bg-white', on);
          b.classList.toggle('text-teal-800', on);
          b.classList.toggle('font-bold', on);
          b.classList.toggle('shadow-2xs', on);
          b.classList.toggle('text-stone-600', !on);
        });
        renderBuildPanel(false);
      });
    });

    document.getElementById('btnPause').addEventListener('click', (e) => {
      paused = !paused;
      e.target.textContent = paused ? '继续' : '暂停';
    });
    document.getElementById('btnSpeed').addEventListener('click', (e) => {
      speedMult = speedMult === 1 ? 2 : (speedMult === 2 ? 5 : 1);
      e.target.textContent = `${speedMult}x`;
    });
    document.getElementById('btnMute').addEventListener('click', (e) => {
      AudioFX.muted = !AudioFX.muted;
      e.target.textContent = AudioFX.muted ? '音效: 关' : '音效: 开';
    });
    document.getElementById('btnSwitchTribe').addEventListener('click', () => openStartModal(true));

    // 手动采掘
    document.getElementById('btnGatherFood').addEventListener('click', () => doManualGather('food'));
    document.getElementById('btnGatherLumber').addEventListener('click', () => doManualGather('lumber'));
    document.getElementById('btnGatherStone').addEventListener('click', () => doManualGather('stone'));
    document.getElementById('btnGatherOre').addEventListener('click', () => doManualGather('ore'));

    // 袭扰、庆典、募兵、立制跳转、仪式、时代抉择弹窗
    document.getElementById('btnRepelRaid').addEventListener('click', repelRaidClick);
    document.getElementById('btnFestival').addEventListener('click', triggerFestival);
    document.getElementById('btnRecruitGold').addEventListener('click', hireMercenaries);
    document.getElementById('btnHireMercs').addEventListener('click', hireMercenaries);
    document.getElementById('btnJumpGov').addEventListener('click', () => switchTab('civic'));
    document.getElementById('btnOpenCeremony').addEventListener('click', openCeremonyModal);

    const dilemmaBtn = document.getElementById('btnDilemmaEvent');
    if (dilemmaBtn) dilemmaBtn.addEventListener('click', openEventModal);
    const closeEvBtn = document.getElementById('btnCloseEventModal');
    if (closeEvBtn) closeEvBtn.addEventListener('click', closeEventModal);
    const evModalEl = document.getElementById('eventModal');
    if (evModalEl) {
      evModalEl.addEventListener('click', (e) => {
        if (e.target === evModalEl) closeEventModal();
      });
    }

    // 顶栏状态徽章与亲手采掘悬浮详卡
    const cwBadge = document.getElementById('clockWeatherBadge');
    if (cwBadge) {
      bindHover(cwBadge, 'hdr:season', () => {
        const prof = getProfile();
        const s = getSeason();
        const w = getWeather();
        const wName = prof.isAquatic ? w.oceanName : w.landName;
        return {
          title: `${prof.isAquatic ? s.oceanBadge : s.landBadge}`,
          tag: `第 ${getDayInSeason()}/${DATA.DAYS_PER_SEASON} 天 · ${wName}`,
          desc: prof.isAquatic ? s.oceanDesc : s.desc,
          lines: [`当前天象：${wName}（产出 ×${(w.prodMult || 1).toFixed(2)}，士气 ${(w.moraleMod || 0) >= 0 ? '+' : ''}${w.moraleMod || 0}%）`],
          meta: `连续四季循环（每季 ${DATA.SECONDS_PER_SEASON}s · 当前累计第 ${state.totalDays} 天）`
        };
      });
    }
    const moraleBadgeEl = document.getElementById('moraleBadge');
    if (moraleBadgeEl) {
      bindHover(moraleBadgeEl, 'hdr:morale', () => {
        const rates = lastRates || computeRates();
        return {
          title: `士气 ${rates.morale.value}%（上限 ${rates.morale.max}%）`,
          tag: `全局效率 ×${rates.morale.prodMult.toFixed(2)}`,
          desc: rates.morale.breakdown,
          meta: '低于 100% 等比减产，高于 100% 每 +2% 增产 +1%；重税与饥荒在封顶后扣减'
        };
      });
    }
    const govHdrEl = document.getElementById('govHeaderBadge');
    if (govHdrEl) {
      bindHover(govHdrEl, 'hdr:gov', () => {
        const gv = getGovView(state.gov);
        return {
          title: gv.name,
          tag: '当前政体',
          desc: `优势：${gv.pros}`,
          lines: [`代价：${gv.cons}`],
          meta: '前往「政商外交」可改制政体与确立理念路线'
        };
      });
    }
    [
      { id: 'btnGatherFood', type: 'food' },
      { id: 'btnGatherLumber', type: 'lumber' },
      { id: 'btnGatherStone', type: 'stone' },
      { id: 'btnGatherOre', type: 'ore' }
    ].forEach(({ id, type }) => {
      const btn = document.getElementById(id);
      if (!btn) return;
      bindHover(btn, 'gather:' + type, () => {
        const prof = getProfile();
        const label = prof.manualLabels[type];
        if (type === 'ore') {
          const og = getManualGain('ore');
          return {
            title: label,
            tag: '亲手采掘',
            desc: `点击立即采掘 +${og.copper} ${getResName('copper')}${og.tin > 0 ? ` 与 +${og.tin} ${getResName('tin')}` : ''}。`,
            meta: '受物种采集特质与矿脉科技加成'
          };
        }
        return {
          title: label,
          tag: '亲手采掘',
          desc: `点击立即获得 +${getManualGain(type)} ${getResName(type)}。`,
          meta: '受物种采集特质与基础科技加成'
        };
      });
    });

    // 税率滑块（一次绑定，绝不被 100ms 刷新覆盖）
    const slider = document.getElementById('taxSlider');
    if (slider) {
      slider.addEventListener('input', (e) => setTaxRate(e.target.value));
      slider.addEventListener('change', (e) => setTaxRate(e.target.value));
    }
    document.querySelectorAll('.tax-preset-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const raw = btn.getAttribute('data-taxset');
        setTaxRate(raw === 'max' ? getMaxTaxRate() : Number(raw));
      });
    });

    // 区域导航
    document.querySelectorAll('.zone-nav-btn').forEach(btn => {
      const z = btn.getAttribute('data-zone');
      btn.addEventListener('click', () => {
        if (z === 'overview') SCENE.exitToOverview();
        else if (!DATA.isZoneUnlocked(z, state)) { handleLockedZoneClick(z); return; }
        else SCENE.enterZone(z);
        syncZoneNavLabels();
      });
    });
    document.getElementById('btnExitZone').addEventListener('click', () => {
      SCENE.exitToOverview();
      syncZoneNavLabels();
    });
    document.getElementById('btnToggleBadges').addEventListener('click', (e) => {
      badgesVisible = !badgesVisible;
      e.target.textContent = badgesVisible ? '标签: 开' : '标签: 关';
    });
    document.getElementById('btnExpandStage').addEventListener('click', () => setStageExpanded(!stageExpanded));

    document.querySelectorAll('.evolve-tab').forEach(btn => {
      btn.addEventListener('click', () => switchTab(btn.getAttribute('data-tab')));
    });

    const chkQ = document.getElementById('chkQueueMode');
    chkQ.addEventListener('change', (e) => {
      queueMode = !!e.target.checked;
      renderBuildPanel(false);
    });
    window.addEventListener('keydown', (e) => {
      if (e.target && (e.target.tagName === 'TEXTAREA' || e.target.tagName === 'INPUT')) return;
      if (e.key === 'q' || e.key === 'Q') {
        queueMode = !queueMode;
        chkQ.checked = queueMode;
        renderBuildPanel(false);
      } else if (e.key === 'Escape') {
        const em = document.getElementById('eventModal');
        if (em && !em.classList.contains('hidden')) {
          closeEventModal();
        } else if (stageExpanded) {
          setStageExpanded(false);
        } else if (SCENE.getActiveZone() !== 'overview') {
          SCENE.exitToOverview();
          syncZoneNavLabels();
        }
      }
    });

    document.querySelectorAll('.log-filter-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        logFilter = btn.getAttribute('data-logfilter') || 'all';
        document.querySelectorAll('.log-filter-btn').forEach(b => {
          const on = b === btn;
          b.classList.toggle('bg-teal-700', on);
          b.classList.toggle('text-white', on);
          b.classList.toggle('text-stone-600', !on);
        });
        renderLogs();
      });
    });

    // 开局弹窗事件
    document.querySelectorAll('.start-tab-btn').forEach(b => {
      b.addEventListener('click', () => switchStartTab(b.getAttribute('data-starttab')));
    });
    document.querySelectorAll('.qfilter-btn').forEach(b => {
      b.addEventListener('click', () => {
        quickFilter = b.getAttribute('data-qfilter');
        document.querySelectorAll('.qfilter-btn').forEach(x => {
          const on = x === b;
          x.classList.toggle('bg-teal-700', on);
          x.classList.toggle('text-white', on);
          x.classList.toggle('font-semibold', on);
          x.classList.toggle('bg-white', !on);
          x.classList.toggle('text-stone-700', !on);
        });
        renderQuickTab();
      });
    });
    document.getElementById('btnQuickStart').addEventListener('click', () => {
      startNewCity({
        speciesId: quickSelSpeciesId,
        habitat: quickSelHabitatId,
        imprints: [quickSelImprint1, quickSelImprint2],
        crisesSurvived: [],
        source: 'quick'
      });
    });
    document.getElementById('btnCloseStartModal').addEventListener('click', closeStartModal);
    document.getElementById('btnParsePriorCode').addEventListener('click', () => {
      const inp = document.getElementById('inheritCodeInput');
      const msg = document.getElementById('inheritCodeMsg');
      try {
        const parsed = decodeJsonBase64(inp.value);
        const norm = normalizeBronzeOrigin(parsed, 'era1_code');
        if (!norm) {
          msg.textContent = '无法识别其中的物种信息，请确认粘贴了完整的第 1 或第 0 时代档案码。';
          return;
        }
        msg.textContent = `解析成功：【${norm.speciesName}】（${norm.habitatName}），正在载入...`;
        startNewCity(norm);
      } catch (_) {
        msg.textContent = '档案码格式有误，请检查是否完整复制。';
      }
    });

    // 存档弹窗
    const saveModal = document.getElementById('saveModal');
    document.getElementById('btnSaveModal').addEventListener('click', () => {
      document.getElementById('saveStringBox').value = encodeJsonBase64(state);
      document.getElementById('saveFeedback').textContent = '';
      saveModal.classList.remove('hidden');
      saveModal.classList.add('flex');
    });
    document.getElementById('btnCloseSaveModal').addEventListener('click', () => {
      saveModal.classList.add('hidden');
      saveModal.classList.remove('flex');
    });
    document.getElementById('btnExportSave').addEventListener('click', () => {
      const str = encodeJsonBase64(state);
      document.getElementById('saveStringBox').value = str;
      copyText(str).then(() => {
        document.getElementById('saveFeedback').textContent = '青铜存档码已复制到剪贴板！';
      });
    });
    document.getElementById('btnImportSave').addEventListener('click', () => {
      try {
        const parsed = decodeJsonBase64(document.getElementById('saveStringBox').value);
        if (!hydrateSave(parsed)) throw new Error('invalid');
        saveGame();
        renderAllPanels(true);
        document.getElementById('saveFeedback').textContent = '存档导入成功！';
      } catch (_) {
        document.getElementById('saveFeedback').textContent = '导入失败：不是有效的青铜时代存档码。';
      }
    });
    document.getElementById('btnHardReset').addEventListener('click', () => {
      try { localStorage.removeItem(SAVE_KEY); } catch (_) {}
      state = createFreshState(state.origin);
      if (SCENE.resetProgressionTracker) SCENE.resetProgressionTracker();
      SCENE.exitToOverview();
      saveGame();
      renderAllPanels(true);
      saveModal.classList.add('hidden');
      saveModal.classList.remove('flex');
      showToast('已重置当前进度');
    });

    // 收官仪式弹窗
    document.getElementById('btnContinueSandbox').addEventListener('click', () => {
      const m = document.getElementById('ceremonyModal');
      m.classList.add('hidden');
      m.classList.remove('flex');
    });
    document.getElementById('btnCopyEra2Seed').addEventListener('click', () => {
      const res = state.era2Result || buildEra2Result();
      copyText(encodeJsonBase64(res)).then(() => {
        document.getElementById('ceremonyFeedback').textContent = '铁器衔接档案码已复制！已同步写入本地交接档案。';
      });
    });

    window.addEventListener('resize', fitStageViewport);
    if (window.ResizeObserver) {
      let lastW = 0;
      const sw = document.getElementById('stageWrap');
      if (sw) {
        new ResizeObserver(() => {
          const w = sw.clientWidth || 0;
          if (Math.abs(w - lastW) < 1) return;
          lastW = w;
          fitStageViewport();
        }).observe(sw);
      }
    }
  }

  // =========================================================================
  // 17. 调试与测试预设接口（window.STARFIRE_BRONZE_DEBUG & window.__bronze）
  // =========================================================================
  function loadPreset(presetName, speciesId, habitatId) {
    const spId = speciesId || state.origin.speciesId || 'homo_sapiens';
    const habId = habitatId || (SHARED.isAquaticSpecies(spId) ? 'coastal' : (speciesId ? SHARED.getRecommendedHabitat(spId) : (state.origin.habitat || SHARED.getRecommendedHabitat(spId))));
    const imprints = state.origin.imprints && state.origin.imprints.length ? state.origin.imprints : ['fluid_membrane', 'heterotrophy'];
    state = createFreshState({ speciesId: spId, habitat: habId, imprints, crisesSurvived: ['oxygen', 'snowball'], source: 'preset' });
    cachedOriginSig = '';

    if (presetName === 'civic') {
      const techs = [
        'tin_prospecting', 'bronze_smelting', 'clay_tablets', 'bronze_plough', 'brick_firing', 'coinage', 'bronze_levy', 'agora_market',
        'alloy_hardening', 'granary_accounting',
        'city_charter', 'tax_law', 'royal_vault', 'river_wharf', 'trade_routes', 'hieroglyph_archive', 'loom_weaving', 'stone_aqueduct',
        'city_fortification', 'diplomatic_spies', 'standard_coinage', 'river_dredging'
      ];
      for (const id of techs) state.techs[id] = true;
      state.buildings = Object.assign(createZeroBuildings(), {
        mudbrick_house: 5, courtyard_villa: 2, irrigated_estate: 4, silo_granary: 2,
        copper_tin_mine: 3, bronze_foundry: 2, brick_kiln: 2, textile_hall: 1,
        market_plaza: 2, treasury_bank: 2, harbor_wharf: 2, scribe_library: 3,
        bronze_barracks: 2, city_wall: 1, spy_guild: 1
      });
      state.gov = 'oligarchy';
      state.taxRate = 25;
      state.tradeRoutes = { food: -1, lumber: 0, stone: 0, copper: 0, tin: 1 };
      state.pop = Math.min(getPopCap(), 26);
      state.peakPop = state.pop;
      state.jobs = Object.assign(createZeroJobs(), {
        farmer: 4, lumberjack: 3, miner: 4, smelter: 3, artisan: 3, banker: 3, scribe: 3, soldier: 3
      });
      syncPopIntegrity();
      state.resources = { food: 720, lumber: 540, stone: 620, copper: 380, tin: 240, gold: 850, knowledge: 520 };
      state.crafts = { bronze: 42, brick: 48, linen: 36 };
      state.totalDays = 56;
      state.seasonProgress = 1.25;
    } else if (presetName === 'wonder') {
      for (const t of DATA.TECHS) {
        if (t.id !== 'dawn_of_iron') state.techs[t.id] = true;
      }
      state.buildings = Object.assign(createZeroBuildings(), {
        mudbrick_house: 6, courtyard_villa: 5, irrigated_estate: 6, silo_granary: 4,
        copper_tin_mine: 5, bronze_foundry: 3, brick_kiln: 3, textile_hall: 2,
        market_plaza: 3, treasury_bank: 5, harbor_wharf: 3, scribe_library: 7,
        amphitheatre: 2, sun_temple: 2, bronze_barracks: 3, city_wall: 2, spy_guild: 2, high_furnace: 1
      });
      state.gov = 'democracy';
      state.taxRate = 20;
      state.doctrines = { fork_expansion: 'maritime_commerce', fork_order: 'civic_rites' };
      state.tradeRoutes = { food: -1, lumber: -1, stone: 0, copper: 1, tin: 1 };
      state.wonderStage = 3;
      state.pop = Math.min(getPopCap(), 48);
      state.peakPop = state.pop;
      state.jobs = Object.assign(createZeroJobs(), {
        farmer: 11, lumberjack: 4, miner: 6, smelter: 6, artisan: 5, banker: 5, scribe: 6, entertainer: 2, soldier: 3
      });
      syncPopIntegrity();
      state.resources = { food: 2200, lumber: 1400, stone: 2800, copper: 1600, tin: 1100, gold: 4100, knowledge: 3500 };
      state.crafts = { bronze: 220, brick: 240, linen: 150 };
      state.totalDays = 210;
      state.seasonProgress = 2.35;
    } else if (presetName === 'iron') {
      for (const t of DATA.TECHS) state.techs[t.id] = true;
      state.buildings = Object.assign(createZeroBuildings(), {
        mudbrick_house: 6, courtyard_villa: 5, irrigated_estate: 6, silo_granary: 4,
        copper_tin_mine: 5, bronze_foundry: 3, brick_kiln: 3, textile_hall: 2,
        market_plaza: 3, treasury_bank: 5, harbor_wharf: 3, scribe_library: 7,
        amphitheatre: 2, sun_temple: 2, bronze_barracks: 3, city_wall: 2, spy_guild: 2, high_furnace: 1
      });
      state.gov = 'theocracy';
      state.taxRate = 20;
      state.doctrines = { fork_expansion: 'frontier_hegemony', fork_order: 'codified_law' };
      state.wonderStage = 4;
      state.pop = Math.min(getPopCap(), 50);
      state.peakPop = state.pop;
      state.era2Completed = true;
      state.era2Result = buildEra2Result();
      state.totalDays = 240;
      state.seasonProgress = 3.25;
    }

    if (SCENE.resetProgressionTracker) SCENE.resetProgressionTracker();
    if (SCENE.getActiveZone && SCENE.getActiveZone() !== 'overview' && !DATA.isZoneUnlocked(SCENE.getActiveZone(), state)) {
      SCENE.exitToOverview();
    }
    saveGame();
    closeStartModal();
    closeEventModal();
    const cm = document.getElementById('ceremonyModal');
    if (cm) { cm.classList.add('hidden'); cm.classList.remove('flex'); }
    hoveredKey = null;
    hoveredEl = null;
    hoveredFn = null;
    renderAllPanels(true);
    setHoverBox(null);
    return state;
  }

  const DEBUG_API = {
    state: () => state,
    mods: () => getMods(),
    profile: () => getProfile(),
    rates: () => lastRates || computeRates(),
    computeRates,
    computeMorale,
    getDoctrineMods,
    getEventBuffTotals,
    getResourceCap,
    getPopCap,
    getJobCap,
    getQueueCap,
    getMaxQueue,
    getCraftYieldMult,
    getHotspotCooldown,
    getTechCost,
    getBuildingCost,
    getWonderStageCost,
    computeArmyPower,
    getTradeRouteCap,
    getUsedTradeRoutes,
    seasonProgress: getSeasonProgress,
    setSeasonProgress(v) {
      state.seasonProgress = (((Number(v) || 0) % 4) + 4) % 4;
      lastRates = computeRates();
      refreshFastUI();
      return state.seasonProgress;
    },
    startWith(speciesId, habitatId, imprints) {
      startNewCity({
        speciesId,
        habitat: habitatId || SHARED.getRecommendedHabitat(speciesId),
        imprints: imprints || ['fluid_membrane', 'heterotrophy'],
        crisesSurvived: ['oxygen', 'snowball'],
        source: 'debug'
      });
      return state;
    },
    loadPreset,
    enterZone: (z) => { const ok = SCENE.enterZone(z); syncZoneNavLabels(); return ok; },
    exitZone: () => { SCENE.exitToOverview(); syncZoneNavLabels(); },
    isZoneUnlocked: (z) => DATA.isZoneUnlocked(z, state),
    researchTech,
    buildStructure: (id, single = true) => buildStructure(id, single),
    buildWonderStage,
    craftManual,
    assignJob,
    setDefaultJob,
    setTaxRate,
    selectGovernment,
    pickDoctrine,
    triggerEvent: triggerDilemmaEvent,
    openEventModal,
    closeEventModal,
    resolveDilemmaChoice,
    marketTrade,
    adjustTradeRoute,
    clearTradeRoute,
    spyNeighbor,
    allyNeighbor,
    raidNeighbor,
    vassalizeNeighbor,
    hireMercenaries,
    triggerFestival,
    triggerRaid: () => startRaid(true),
    handleZoneAction,
    stepSimulation,
    switchTab,
    openCeremony: openCeremonyModal,
    hydrateSave: (raw) => { const ok = hydrateSave(raw); if (ok) renderAllPanels(true); return ok; },
    save: saveGame
  };

  window.STARFIRE_BRONZE_DEBUG = DEBUG_API;
  window.__bronze = DEBUG_API;

  // =========================================================================
  // 18. 启动入口（支持 ?from=era1 衔接、离线追赶与 100ms 持久 DOM 刷新）
  // =========================================================================
  function boot() {
    const canvas = document.getElementById('pixelStageCanvas');
    SCENE.init(canvas, {
      onEnterZone: () => { AudioFX.tap(540, 0.055, 'triangle', 0.032); syncZoneNavLabels(); },
      onExitOverview: () => { AudioFX.tap(420, 0.055, 'triangle', 0.032); syncZoneNavLabels(); },
      onLockedZoneClick: handleLockedZoneClick,
      onZoneAction: handleZoneAction,
      onHoverChange: (info) => { if (!hoveredKey) setHoverBox(info); }
    });

    bindEvents();
    fitStageViewport();

    const params = new URLSearchParams(window.location.search);
    const fromEra1 = params.get('from') === 'era1';
    const loaded = loadSavedGame();

    if (fromEra1) {
      const handoff = detectPriorOrigin();
      if (handoff && (!loaded || state.origin.speciesId !== handoff.speciesId)) {
        renderAllPanels(true);
        openStartModal(loaded, 'inherit');
      } else if (handoff && !loaded) {
        startNewCity(handoff);
      } else {
        renderAllPanels(true);
      }
    } else if (!loaded) {
      renderAllPanels(true);
      openStartModal(false);
    } else {
      renderAllPanels(true);
    }

    let lastWallMs = Date.now();
    let lastUiMs = 0;
    let lastSaveMs = Date.now();
    let lastRafMs = performance.now();

    function frame(nowRaf) {
      const nowWall = Date.now();
      const wallDt = Math.min(120, Math.max(0, (nowWall - lastWallMs) / 1000));
      lastWallMs = nowWall;

      if (wallDt > 0) {
        if (wallDt > 2) {
          const steps = Math.min(40, Math.ceil(wallDt / 1.5));
          const stepDt = wallDt / steps;
          for (let i = 0; i < steps; i++) stepSimulation(stepDt);
        } else {
          stepSimulation(wallDt);
        }
      }

      const rafDt = Math.min(0.1, Math.max(0.001, (nowRaf - lastRafMs) / 1000));
      lastRafMs = nowRaf;

      const rates = lastRates || computeRates();
      SCENE.render(nowRaf, rafDt, state, {
        profile: getProfile(),
        mods: getMods(),
        species: SHARED.getSpeciesById(state.origin.speciesId),
        season: getSeason(),
        seasonProgress: getSeasonProgress(),
        weather: getWeather(),
        morale: rates.morale.value,
        pop: state.pop,
        popCap: getPopCap(),
        wonderStage: state.wonderStage || 0,
        raid: state.raid,
        tradeCount: getUsedTradeRoutes(),
        gov: state.gov,
        neighbors: state.neighbors,
        badgesVisible
      });

      if (nowWall - lastUiMs >= 100) {
        lastUiMs = nowWall;
        refreshFastUI();
      }
      if (nowWall - lastSaveMs >= 10000) {
        lastSaveMs = nowWall;
        saveGame();
      }

      requestAnimationFrame(frame);
    }

    requestAnimationFrame(frame);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
