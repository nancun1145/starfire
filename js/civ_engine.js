// 星火 · 统一连贯文明演进引擎（石器 → 青铜 → 铁器，单存档永不清零、核心建筑原地升级、全系统平滑协同）
(function () {
  'use strict';

  const SHARED = window.STARFIRE_SHARED;
  const DATA = window.STARFIRE_CIV_DATA;
  const PRESTIGE = window.STARFIRE_PRESTIGE || {
    getGlobalMult: () => 1.0,
    getCreepDelta: () => 0.0,
    getStorageMult: () => 1.0,
    getCraftSpeedMult: () => 1.0,
    getCraftYieldMult: () => 1.0,
    getQueueMult: () => 1
  };
  const NOOP_SCENE = {
    init() {}, render() {}, resize() {},
    enterZone: () => false, exitToOverview() {},
    getActiveZone: () => 'overview', getZoneList: () => [],
    spawnInteractiveHint() {}, spawnInteractive() {},
    triggerZoneReveal() {}, triggerEraTransition() {},
    resetProgressionTracker() {},
    getProgressionState: () => ({ era: 1, activeZone: 'overview', unlockedZones: ['center', 'industry'] }),
    getDebugInfo: () => ({ stub: true })
  };
  const SCENE = window.STARFIRE_CIV_SCENE || NOOP_SCENE;

  const SAVE_KEY = 'starfire_civ_v1';
  const ERA0_SAVE_KEY = 'starfire_era0_v5';
  const ERA0_HANDOFF_KEY = 'starfire_era0_handoff';
  const CIV_HANDOFF_KEY = 'starfire_civ_handoff';
  const ERA3_HANDOFF_KEY = 'starfire_era3_handoff';

  // =========================================================================
  // 1. 轻量 Web Audio 反馈
  // =========================================================================
  const AudioFX = {
    ctx: null,
    muted: false,
    ensure() {
      if (this.muted) return null;
      if (!this.ctx && typeof window !== 'undefined') {
        const AC = window.AudioContext || window.webkitAudioContext;
        if (AC) { try { this.ctx = new AC(); } catch (_) {} }
      }
      if (this.ctx && this.ctx.state === 'suspended') {
        try { this.ctx.resume(); } catch (_) {}
      }
      return this.ctx;
    },
    tap(freq = 480, dur = 0.06, type = 'triangle', gainVal = 0.04) {
      const c = this.ensure();
      if (!c) return;
      try {
        const osc = c.createOscillator();
        const g = c.createGain();
        osc.type = type;
        osc.frequency.setValueAtTime(freq, c.currentTime);
        g.gain.setValueAtTime(gainVal, c.currentTime);
        g.gain.exponentialRampToValueAtTime(0.0008, c.currentTime + dur);
        osc.connect(g);
        g.connect(c.destination);
        osc.start();
        osc.stop(c.currentTime + dur);
      } catch (_) {}
    },
    chime(freqs = [440, 554, 659]) {
      freqs.forEach((f, i) => setTimeout(() => this.tap(f, 0.14, 'sine', 0.045), i * 75));
    }
  };

  // =========================================================================
  // 2. 状态构造器与持久化结构（单世界跨 3 时代永不清零！）
  // =========================================================================
  function createZeroBuildings() {
    const o = {};
    for (const b of DATA.BUILDINGS) o[b.id] = 0;
    return o;
  }

  function createZeroJobs() {
    const o = {};
    for (const j of DATA.JOBS) o[j.id] = 0;
    return o;
  }

  function createZeroTradeRoutes() {
    const o = {};
    for (const r of DATA.BASE_RESOURCES) if (r.tradeable) o[r.id] = 0;
    return o;
  }

  function createFreshNeighbors() {
    const o = {};
    for (const n of DATA.NEIGHBORS) {
      o[n.id] = {
        intel: 0,
        rel: n.initRel,
        hstl: n.initHstl,
        unrest: n.initUnrest,
        status: 'independent', // independent | allied | tributary | occupied | annexed | purchased
        raidCd: 0
      };
    }
    return o;
  }

  function createDefaultFurnace() {
    return { woodFuel: 0, coalFuel: 0, ironBoost: 0, steelMode: 0 };
  }

  function createDefaultPower() {
    return {
      millPowerSlots: 0,
      modules: { mines: true, cement: true, craft: true, academy: true }
    };
  }

  function createDefaultOrigin() {
    return SHARED.normalizeOrigin({
      speciesId: 'homo_sapiens',
      habitat: 'valley',
      imprints: ['fluid_membrane', 'heterotrophy'],
      crisesSurvived: ['oxygen'],
      ageMa: 0.2,
      source: 'default'
    }, 'default');
  }

  function createFreshState(origin) {
    const norm = SHARED.normalizeOrigin(origin, origin && origin.source) || createDefaultOrigin();
    const initJobs = createZeroJobs();
    initJobs.farmer = 1;
    return {
      version: 1,
      era: 1,
      completed: false,
      origin: norm,
      res: {
        food: 16, lumber: 4, stone: 0, furs: 0, knowledge: 0,
        copper: 0, tin: 0, gold: 0, iron_ore: 0, coal: 0
      },
      crafts: {
        tools: 0, fabric: 0, masonry: 0, bronze: 0, iron: 0, steel: 0, glass: 0
      },
      buildings: createZeroBuildings(),
      jobs: initJobs,
      defaultJob: 'farmer',
      pop: 1,
      popProgress: 0,
      techs: {},
      wonders: { stone: 0, bronze: 0, iron: 0 },
      doctrines: {},
      gov: 'anarchy',
      govCooldown: 0,
      taxRate: 20,
      tradeRoutes: createZeroTradeRoutes(),
      neighbors: createFreshNeighbors(),
      unified: false,
      furnace: createDefaultFurnace(),
      power: createDefaultPower(),
      artisanFocus: 'auto',
      artisanAcc: 0,
      smelterAcc: 0,
      scout: null,
      raid: null,
      raidCooldown: 150,
      seasonProgress: 0.15,
      weather: 'sunny',
      weatherTimer: 65,
      buffs: {
        festival: 0, merc: 0, drill: 0, craft: 0, furnace: 0,
        research: 0, harvest: 0, mill: 0, silo: 0, prod: 0,
        warWeary: 0, eventMorale: 0, eventMoraleVal: 0
      },
      activeEvent: null,
      eventCooldown: 90,
      seenEvents: [],
      queue: [],
      queueMode: false,
      hotspotCooldowns: {},
      totalPlaySec: 0,
      eraTimestamps: { 1: 0, 2: null, 3: null, done: null },
      stats: { manualClicks: 0, techResearched: 0, buildingsBuilt: 0, raidsRepelled: 0 },
      logs: []
    };
  }

  let state = createFreshState();
  let paused = false;
  let simSpeed = 1;
  let buyMult = 1;
  let activeTab = 'build';
  let techEraFilter = 'current';
  let buildCategoryFilter = 'all';
  const collapsedBuildCats = new Set();
  let logFilter = 'all';
  let badgesVisible = true;
  let stageExpanded = false;
  let cinemaFullscreen = false;
  let qKeyDown = false;
  let lastRates = null;
  let hoveredKey = null;
  let hoveredFn = null;

  // Cached mods & profile
  let cachedOriginKey = '';
  let cachedMods = null;
  let cachedProfile = null;

  function originSig(o) {
    if (!o) return '';
    return `${o.speciesId}|${o.habitat}|${(o.imprints || []).join(',')}|${(o.crisesSurvived || []).join(',')}`;
  }

  function getMods() {
    const sig = originSig(state.origin);
    if (sig !== cachedOriginKey || !cachedMods) {
      cachedOriginKey = sig;
      cachedMods = DATA.computeTraitModifiers(state.origin);
      cachedProfile = DATA.getTribeProfile(state.origin);
    }
    return cachedMods;
  }

  function getProfile() {
    getMods();
    return cachedProfile;
  }

  // =========================================================================
  // 3. 格式化与动态命名辅助函数
  // =========================================================================
  function fmt(n) {
    if (n == null || !isFinite(n)) return '0';
    const abs = Math.abs(n);
    if (abs >= 1e6) return (n / 1e6).toFixed(2) + 'M';
    if (abs >= 1e4) return (n / 1e3).toFixed(1) + 'k';
    if (abs >= 100) return Math.floor(n).toString();
    if (abs >= 10) return (Math.round(n * 10) / 10).toString();
    return (Math.round(n * 100) / 100).toString();
  }

  function fmtRate(r) {
    if (!isFinite(r) || Math.abs(r) < 0.005) return '0/s';
    const sign = r > 0 ? '+' : '';
    if (Math.abs(r) >= 100) return sign + Math.round(r) + '/s';
    if (Math.abs(r) >= 10) return sign + r.toFixed(1) + '/s';
    return sign + r.toFixed(2) + '/s';
  }

  function getResName(resId) {
    const prof = getProfile();
    if (DATA.BASE_RES_BY_ID[resId]) return prof.resNames[resId] || DATA.BASE_RES_BY_ID[resId].defaultName;
    if (DATA.CRAFT_RES_BY_ID[resId]) return DATA.getCraftDisplay(resId, state, prof).name;
    return resId;
  }

  function getBldView(bldId) {
    return DATA.getBuildingDisplay(bldId, state, getProfile());
  }

  function getJobView(jobId) {
    return DATA.getJobDisplay(jobId, state, getProfile());
  }

  function getTechView(tech) {
    return DATA.getTechDisplay(tech, getProfile());
  }

  function isBaseResUnlocked(resId) {
    const def = DATA.BASE_RES_BY_ID[resId];
    if (!def) return false;
    if (def.initialUnlocked) return true;
    if (def.unlockTech && state.techs[def.unlockTech]) return true;
    return (state.res[resId] || 0) > 0;
  }

  function isCraftUnlocked(craftId) {
    const def = DATA.CRAFT_RES_BY_ID[craftId];
    if (!def) return false;
    return !!(state.techs[def.unlockTech] || (state.crafts[craftId] || 0) > 0);
  }

  function getResourceStock(id) {
    if (DATA.BASE_RES_BY_ID[id]) return state.res[id] || 0;
    if (DATA.CRAFT_RES_BY_ID[id]) return state.crafts[id] || 0;
    return 0;
  }

  function addResource(id, delta) {
    if (!isFinite(delta) || delta === 0) return 0;
    if (DATA.BASE_RES_BY_ID[id]) {
      const cap = getResourceCap(id);
      const before = state.res[id] || 0;
      const after = Math.max(0, Math.min(cap, before + delta));
      state.res[id] = after;
      return after - before;
    }
    if (DATA.CRAFT_RES_BY_ID[id]) {
      const before = state.crafts[id] || 0;
      const after = Math.max(0, before + delta);
      state.crafts[id] = after;
      return after - before;
    }
    return 0;
  }

  function hasDoctrine(choiceId) {
    for (const k of Object.keys(state.doctrines || {})) {
      if (state.doctrines[k] === choiceId) return true;
    }
    return false;
  }

  function getUnpickedUnlockedDoctrineFork() {
    for (const f of DATA.DOCTRINES) {
      if (state.techs[f.unlockTech] && !state.doctrines[f.id]) return f;
    }
    return null;
  }

  function getEraInfo(eraNum) {
    const e = DATA.ERAS[eraNum || state.era] || DATA.ERAS[1];
    const isAq = getProfile().isAquatic;
    return {
      id: e.id,
      key: e.key,
      name: isAq ? e.oceanName : e.name,
      title: isAq ? e.oceanTitle : e.title,
      subtitle: isAq ? e.oceanSubtitle : e.subtitle,
      badgeCls: e.badgeCls,
      foodPerPop: e.foodPerPop,
      acts: isAq ? e.acts.ocean : e.acts.land
    };
  }

  // =========================================================================
  // 4. 双轴高炉与机械动力网格核心计算
  // =========================================================================
  function isBlastFurnaceActive() {
    return !!(state.techs.blast_furnace_tech && (state.buildings.smelter || 0) > 0);
  }

  function syncFurnaceSlots() {
    const total = state.techs.blast_furnace_tech ? (state.buildings.smelter || 0) : 0;
    const f = state.furnace || (state.furnace = createDefaultFurnace());
    f.woodFuel = Math.max(0, Math.floor(f.woodFuel || 0));
    f.coalFuel = Math.max(0, Math.floor(f.coalFuel || 0));
    f.ironBoost = Math.max(0, Math.floor(f.ironBoost || 0));
    f.steelMode = Math.max(0, Math.floor(f.steelMode || 0));
    if (!state.techs.coal_prospecting) f.coalFuel = 0;
    if (!state.techs.steel_carburizing) f.steelMode = 0;

    while (f.woodFuel + f.coalFuel > total) {
      if (f.woodFuel > 0) f.woodFuel--;
      else if (f.coalFuel > 0) f.coalFuel--;
    }
    if (f.woodFuel + f.coalFuel < total && total > 0) {
      if (state.techs.coal_prospecting && (state.buildings.coal_mine || 0) > 0) f.coalFuel += total - (f.woodFuel + f.coalFuel);
      else f.woodFuel += total - (f.woodFuel + f.coalFuel);
    }

    while (f.ironBoost + f.steelMode > total) {
      if (f.steelMode > 0) f.steelMode--;
      else if (f.ironBoost > 0) f.ironBoost--;
    }
    if (f.ironBoost + f.steelMode < total && total > 0) {
      f.ironBoost += total - (f.ironBoost + f.steelMode);
    }
  }

  function syncPowerSlots() {
    const mills = state.buildings.watermill || 0;
    const p = state.power || (state.power = createDefaultPower());
    p.millPowerSlots = Math.max(0, Math.min(mills, Math.floor(p.millPowerSlots || 0)));
  }

  function getPowerModuleMW(pm) {
    if (pm.id === 'academy') return pm.mw + (state.buildings.observatory || 0);
    return pm.mw;
  }

  function computePowerState() {
    syncPowerSlots();
    const p = state.power;
    const mills = state.buildings.watermill || 0;
    const millPowerSlots = p.millPowerSlots;
    const millFoodSlots = Math.max(0, mills - millPowerSlots);
    const mwPerMill = 3 + (state.techs.precision_machinery ? 1 : 0);
    const millMW = millPowerSlots * mwPerMill;

    const boilers = state.buildings.steam_boiler || 0;
    const coalPerBoiler = 0.65;
    const hasCoalForBoiler = boilers > 0 && ((state.res.coal || 0) > 0.5 || (state.buildings.coal_mine || 0) > 0 || (state.jobs.coal_miner || 0) > 0);
    const activeBoilers = hasCoalForBoiler ? boilers : 0;
    const boilerMW = activeBoilers * 6;
    const boilerCoalNeed = activeBoilers * coalPerBoiler;

    const wonderMW = (state.wonders.iron || 0) >= 3 ? 3 : 0;
    const powerProd = millMW + boilerMW + wonderMW;

    const active = { mines: false, cement: false, craft: false, academy: false };
    const brownout = { mines: false, cement: false, craft: false, academy: false };
    let used = 0;

    if (state.techs.mechanical_power) {
      for (const pm of DATA.POWER_MODULES) {
        if (!p.modules[pm.id]) continue;
        const need = getPowerModuleMW(pm);
        if (used + need <= powerProd) {
          used += need;
          active[pm.id] = true;
        } else {
          brownout[pm.id] = true;
        }
      }
    }

    const doctrinePowerScale = hasDoctrine('heavy_machinery') ? 1.10 : 1.0;

    return {
      mills,
      millPowerSlots,
      millFoodSlots,
      mwPerMill,
      millMW,
      boilers,
      activeBoilers,
      boilerMW,
      boilerCoalNeed,
      wonderMW,
      powerProd,
      powerUsed: used,
      powerFree: Math.max(0, powerProd - used),
      active,
      brownout,
      doctrinePowerScale
    };
  }

  // =========================================================================
  // 5. 人口、岗位、税率、商路、行省与容量上限（真硬门控 + PRESTIGE 挂钩）
  // =========================================================================
  function getIntegratedProvinceCount() {
    let n = 0;
    for (const id of Object.keys(state.neighbors || {})) {
      const st = state.neighbors[id].status;
      if (st === 'occupied' || st === 'annexed' || st === 'purchased') n++;
    }
    return n;
  }

  function getTotalLockedSoldiers() {
    if (state.unified) return 0;
    let locked = 0;
    for (const nb of DATA.NEIGHBORS) {
      const st = state.neighbors[nb.id];
      if (st && st.status === 'occupied') locked += getProvinceGarrisonReq(nb.id);
    }
    return locked;
  }

  function getPurchasedUpkeepCount() {
    if (state.unified || state.gov === 'federation') return 0;
    let c = 0;
    for (const id of Object.keys(state.neighbors || {})) {
      if (state.neighbors[id].status === 'purchased') c++;
    }
    return c;
  }

  function getAnnexStressCount() {
    if (state.unified || state.gov === 'federation') return 0;
    let c = 0;
    for (const id of Object.keys(state.neighbors || {})) {
      if (state.neighbors[id].status === 'annexed') c++;
    }
    return c;
  }

  function getMaxTaxRate() {
    let maxT = 40;
    if (state.techs.mint_reform) maxT += 5;
    if (state.gov === 'oligarchy') maxT = Math.max(maxT, 50);
    if (state.gov === 'guild_commonwealth') maxT = Math.max(maxT, 55);
    if (hasDoctrine('civic_rites')) maxT -= 5;
    return Math.max(25, maxT);
  }

  function getTradeRouteCap() {
    if (!state.techs.river_wharf) return 0;
    const wharfTier = DATA.getBuildingTier('harbor_wharf', state).tier;
    const perWharf = (wharfTier && wharfTier.stats.tradeRoutes) || 2;
    let cap = (state.buildings.harbor_wharf || 0) * perWharf;
    if (state.techs.diplomatic_envoys) cap += 1;
    if (state.techs.merchant_fleet) cap += 1;
    if ((state.wonders.bronze || 0) >= 2) cap += 2;
    if ((state.wonders.iron || 0) >= 2) cap += 2;
    if (hasDoctrine('maritime_commerce')) cap += 2;
    if (hasDoctrine('autonomous_provinces')) cap += 2;
    return cap;
  }

  function getUsedTradeRoutes() {
    let used = 0;
    for (const k of Object.keys(state.tradeRoutes || {})) used += Math.abs(state.tradeRoutes[k] || 0);
    return used;
  }

  function getTradeDiscountMult() {
    const mods = getMods();
    let m = mods.tradeDiscountMult;
    if (state.techs.standard_weights) m *= 0.94;
    if (state.gov === 'oligarchy' || state.gov === 'guild_commonwealth') m *= 0.84;
    if (hasDoctrine('maritime_commerce')) m *= 0.90;
    if (hasDoctrine('frontier_hegemony')) m *= 1.06;
    return Math.max(0.55, m);
  }

  function getTradeSellBonusMult() {
    let m = 1.0;
    if (state.techs.imperial_exchange) m += 0.12 + Math.min(0.16, (state.buildings.market || 0) * 0.04);
    return m;
  }

  function getMarketUnitPrice(resId, side) {
    const def = DATA.BASE_RES_BY_ID[resId];
    if (!def || !def.tradeable) return 0;
    if (side === 'buy') return Math.max(0.5, def.marketBuy * getTradeDiscountMult());
    return Math.max(0.2, def.marketSell * getTradeSellBonusMult());
  }

  function getResourceCap(resId) {
    const def = DATA.BASE_RES_BY_ID[resId];
    if (!def) return Infinity;
    const mods = getMods();
    const storeMult = PRESTIGE.getStorageMult();
    const pwr = computePowerState();

    const b = state.buildings;
    const granSt = DATA.getBuildingTier('granary', state).tier.stats;
    const shedSt = DATA.getBuildingTier('shed', state).tier.stats;
    const libSt = DATA.getBuildingTier('library', state).tier.stats;
    const mktSt = DATA.getBuildingTier('market', state).tier.stats;
    const mineSt = DATA.getBuildingTier('metal_mine', state).tier.stats;
    const lumSt = DATA.getBuildingTier('lumber_camp', state).tier.stats;
    const qrySt = DATA.getBuildingTier('quarry_pit', state).tier.stats;
    const bnkSt = DATA.getBuildingTier('treasury_bank', state).tier.stats;

    let cap = def.baseCap;
    if (state.techs.basketry && (resId === 'food' || resId === 'lumber' || resId === 'stone')) cap += 35;

    let bldDelta = 0;
    if (resId === 'food') {
      bldDelta += (b.granary || 0) * granSt.foodCap + (b.pasture || 0) * 120;
    } else if (resId === 'lumber') {
      bldDelta += (b.shed || 0) * shedSt.matCap + (b.granary || 0) * granSt.baseResCap + (b.lumber_camp || 0) * lumSt.lumberCap;
    } else if (resId === 'stone') {
      bldDelta += (b.shed || 0) * shedSt.matCap + (b.granary || 0) * granSt.baseResCap + (b.quarry_pit || 0) * qrySt.stoneCap;
    } else if (resId === 'furs') {
      bldDelta += (b.shed || 0) * shedSt.fursCap + (b.hunting_camp || 0) * 40 + (b.pasture || 0) * 50;
    } else if (resId === 'copper' || resId === 'tin' || resId === 'iron_ore') {
      bldDelta += (b.shed || 0) * shedSt.oreCap + (b.metal_mine || 0) * mineSt.oreCap;
    } else if (resId === 'coal') {
      bldDelta += (b.shed || 0) * shedSt.oreCap + (b.coal_mine || 0) * 280;
    } else if (resId === 'gold') {
      bldDelta += (b.market || 0) * (mktSt.goldCap || 0) + (b.treasury_bank || 0) * (bnkSt.goldCap || 650);
    } else if (resId === 'knowledge') {
      bldDelta += (b.library || 0) * libSt.knowCap;
      const obsCap = pwr.active.academy ? 1650 : 400;
      bldDelta += (b.observatory || 0) * obsCap;
      bldDelta += (b.printing_hall || 0) * 520;
      if ((state.wonders.stone || 0) >= 2) bldDelta += 120;
      if ((state.wonders.bronze || 0) >= 3) bldDelta += 350;
      if ((state.wonders.iron || 0) >= 2) bldDelta += 900;
      if (hasDoctrine('natural_optics')) bldDelta += 500;
    }

    cap += bldDelta * storeMult;

    let mult = 1.0;
    if (resId === 'knowledge') {
      mult *= mods.knowledgeCapMult;
    } else {
      mult *= mods.capMult;
      if (hasDoctrine('agrarian_settle')) mult *= 1.10;
      if ((state.wonders.iron || 0) >= 1) mult *= 1.12;
    }

    return Math.round(cap * mult);
  }

  function getPopCap() {
    const mods = getMods();
    const hSt = DATA.getBuildingTier('housing', state).tier.stats;
    const mSt = DATA.getBuildingTier('mansion', state).tier.stats;
    const builtRaw = (state.buildings.housing || 0) * hSt.popCap + (state.buildings.mansion || 0) * mSt.popCap;
    const builtCap = builtRaw > 0 ? Math.max(1, Math.floor(builtRaw * mods.housingCapMult)) : 0;
    return 1 + builtCap;
  }

  function getJobCap(jobId) {
    const def = DATA.JOB_BY_ID[jobId];
    if (!def) return 0;
    if (def.uncapped) return getPopCap();
    const b = state.buildings;
    if (jobId === 'artisan') {
      const wSt = DATA.getBuildingTier('workshop', state).tier.stats;
      return (b.workshop || 0) * wSt.artisanSlots + (b.weaver || 0) * 1 + (b.glass_foundry || 0) * 2;
    }
    if (jobId === 'smelter') {
      const sSt = DATA.getBuildingTier('smelter', state).tier.stats;
      return (b.smelter || 0) * sSt.smelterSlots + (b.steam_boiler || 0) * 1;
    }
    if (jobId === 'banker') {
      const mSt = DATA.getBuildingTier('market', state).tier.stats;
      const bSt = DATA.getBuildingTier('treasury_bank', state).tier.stats;
      return (b.market || 0) * (mSt.bankerSlots || 0) + (b.treasury_bank || 0) * (bSt.bankerSlots || 2) + (b.harbor_wharf || 0) * 1;
    }
    if (jobId === 'scholar') {
      const lSt = DATA.getBuildingTier('library', state).tier.stats;
      return (b.library || 0) * lSt.scholarSlots + (b.observatory || 0) * 1 + (b.printing_hall || 0) * 1;
    }
    if (jobId === 'soldier') {
      const fSt = DATA.getBuildingTier('fortress', state).tier.stats;
      return (b.fortress || 0) * fSt.soldierSlots;
    }
    return 0;
  }

  function isJobVisible(jobId) {
    const def = DATA.JOB_BY_ID[jobId];
    if (!def) return false;
    if (jobId === 'farmer') return state.pop > 0 || !!state.techs.shelter;
    if (def.unlockTech && !state.techs[def.unlockTech]) return false;
    return true;
  }

  function getMaxQueue() {
    return (5 + (getMods().queueCapBonus || 0)) * PRESTIGE.getQueueMult();
  }

  // =========================================================================
  // 6. 连续四季、天气、行政松弛、士气（Evolve 不对称 + 后置重税扣减）与军力
  // =========================================================================
  function getSeasonProgress() {
    return (((state.seasonProgress || 0) % 4) + 4) % 4;
  }

  function getSeason() {
    const idx = Math.floor(getSeasonProgress()) % 4;
    return DATA.SEASONS[idx] || DATA.SEASONS[0];
  }

  function getDayInSeason() {
    const frac = getSeasonProgress() - Math.floor(getSeasonProgress());
    return Math.min(DATA.DAYS_PER_SEASON, Math.floor(frac * DATA.DAYS_PER_SEASON) + 1);
  }

  function getWeather() {
    return DATA.WEATHERS[state.weather] || DATA.WEATHERS.sunny;
  }

  function computeGovDriftPenalty() {
    if (state.era < 2 || state.gov !== 'anarchy') return 0;
    const excess = Math.max(0, state.pop - 16);
    return Math.min(0.14, excess * 0.004);
  }

  function computeMorale(isStarving = false) {
    const mods = getMods();
    const w = getWeather();
    const b = state.buildings;

    const mSt = DATA.getBuildingTier('mansion', state).tier.stats;
    const cSt = DATA.getBuildingTier('culture', state).tier.stats;
    const wvSt = DATA.getBuildingTier('weaver', state).tier.stats;
    const irSt = DATA.getBuildingTier('irrigation', state).tier.stats;

    let maxMorale = 125;
    maxMorale += (b.culture || 0) * (cSt.maxMorale || 2);
    if ((state.wonders.stone || 0) >= 1) maxMorale += 4;
    if ((state.wonders.bronze || 0) >= 1) maxMorale += 4;
    if ((state.wonders.iron || 0) >= 1) maxMorale += 5;
    if (state.gov === 'republic') maxMorale += 5;
    if (hasDoctrine('megalith_ritual')) maxMorale += 3;
    if (hasDoctrine('civic_rites')) maxMorale += 4;
    if (hasDoctrine('autonomous_provinces')) maxMorale += 4;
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
    if (hasDoctrine('megalith_ritual')) pos += 4;
    if (hasDoctrine('civic_rites')) pos += 5;
    if ((state.buffs.festival || 0) > 0) pos += hasDoctrine('artisan_craft') ? 10 : 14;
    if (state.techs.coinage && state.taxRate < 20) pos += (20 - state.taxRate) * 0.5;
    if (w.moraleMod > 0) pos += w.moraleMod;
    if ((state.buffs.eventMorale || 0) > 0 && (state.buffs.eventMoraleVal || 0) > 0) pos += state.buffs.eventMoraleVal;

    // 先按 maxMorale 封顶正面士气，再减去负面压力（彻底修复溢出士气白嫖 40% 重税！）
    let val = Math.min(maxMorale, pos);

    const stressFree = 10 + (b.mansion || 0) * 5;
    const crowdPen = Math.max(0, state.pop - stressFree) * 0.42 * mods.overcrowdMoralePenaltyMult;
    const soldierPen = (state.jobs.soldier || 0) * 0.42;

    let taxPen = 0;
    if (state.techs.coinage && state.taxRate > 20) {
      let penScale = 1.15;
      if (state.gov === 'oligarchy' || state.gov === 'guild_commonwealth') penScale *= 0.60;
      else if (state.gov === 'republic') penScale *= 0.75;
      if (hasDoctrine('codified_law')) penScale *= 0.80;
      taxPen = (state.taxRate - 20) * penScale;
    }

    let govNeg = 0;
    if (state.gov === 'autocracy' || state.gov === 'empire_monarchy') govNeg = 4;
    const docNeg = hasDoctrine('codified_law') ? 2 : 0;
    const warPen = (state.buffs.warWeary || 0) > 0 ? 8 : 0;
    const annexPen = getAnnexStressCount() * 2.5;
    let weatherNeg = 0;
    if (w.moraleMod < 0) {
      if (!(w.isWet && mods.rainMoraleImmune)) {
        weatherNeg = Math.abs(w.moraleMod) * mods.weatherPenaltyMult;
      }
    }
    const evNeg = ((state.buffs.eventMorale || 0) > 0 && (state.buffs.eventMoraleVal || 0) < 0) ? Math.abs(state.buffs.eventMoraleVal) : 0;
    const starvePen = isStarving ? 25 : 0;

    val -= (crowdPen + soldierPen + taxPen + govNeg + docNeg + warPen + annexPen + weatherNeg + evNeg + starvePen);
    val = Math.max(50, Math.min(maxMorale, Math.round(val)));

    // Evolve 不对称士气倍率：<100% 1:1 扣减，>=100% 收益折半
    const prodMult = val < 100 ? (val / 100) : (1 + (val - 100) / 200);

    return {
      value: val,
      max: Math.round(maxMorale),
      prodMult,
      crowdPen: Math.round(crowdPen),
      soldierPen: Math.round(soldierPen),
      taxPen: Math.round(taxPen)
    };
  }

  function computeArmyPower(useOnlyFree = false) {
    const mods = getMods();
    const totalSoldiers = state.jobs.soldier || 0;
    const locked = useOnlyFree ? getTotalLockedSoldiers() : 0;
    const effSoldiers = Math.max(0, totalSoldiers - locked);
    const fSt = DATA.getBuildingTier('fortress', state).tier.stats;
    const perSoldier = state.era >= 3 ? 11 : (state.era >= 2 ? 9 : 7);

    let mult = mods.armyPowerMult;
    mult *= 1 + (state.buildings.fortress || 0) * (fSt.armyBonus || 0);
    if (state.techs.phalanx_tactics) mult *= 1.22;
    if (state.techs.meteoric_iron_study) mult *= 1.08;
    if (state.techs.folded_forging_slag) mult *= 1.10;
    if (state.techs.steel_logistics) mult *= 1.20;
    if (state.gov === 'autocracy') mult *= 1.28;
    else if (state.gov === 'empire_monarchy') mult *= 1.32;
    else if (state.gov === 'democracy' || state.gov === 'guild_commonwealth' || state.gov === 'republic') mult *= 0.90;
    if (hasDoctrine('nomad_hunt')) mult *= 1.16;
    if (hasDoctrine('agrarian_settle')) mult *= 0.94;
    if (hasDoctrine('frontier_hegemony')) mult *= 1.18;
    if (hasDoctrine('maritime_commerce')) mult *= 0.92;
    if (hasDoctrine('centralized_highways')) mult *= 1.18;
    if ((state.buffs.drill || 0) > 0) mult *= 1.14;

    const mercBonus = (state.buffs.merc || 0) > 0 ? 26 : 0;
    return Math.round(effSoldiers * perSoldier * mult + mercBonus);
  }

  function getProvinceGarrisonReq(nbId) {
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    if (!nb) return 2;
    let req = nb.garrisonLock;
    if (state.gov === 'empire_monarchy') req -= 1;
    if (state.techs.steel_logistics) req -= 1;
    return Math.max(1, req);
  }

  function getNeighborEffectiveMil(nbId) {
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    const st = state.neighbors[nbId];
    if (!nb || !st) return 50;
    const base = state.era >= 3 ? nb.milIron : nb.milBronze;
    const intelCut = Math.min(0.24, (st.intel || 0) * 0.08);
    const unrestCut = Math.min(0.20, (st.unrest || 0) * 0.004);
    const docCut = hasDoctrine('centralized_highways') ? 0.08 : 0;
    return Math.max(12, Math.round(base * (1 - intelCut - unrestCut - docCut)));
  }

  function getProvincePurchaseGold(nbId) {
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    const st = state.neighbors[nbId];
    if (!nb || !st) return 9999;
    let g = nb.purchaseGold;
    if (state.gov === 'guild_commonwealth') g *= 0.85;
    if (hasDoctrine('autonomous_provinces')) g *= 0.90;
    if (st.status === 'allied') g *= 0.85;
    return Math.round(g);
  }

  function getProvinceAnnexReq(nbId) {
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    if (!nb) return { morale: 105, maxHstl: 25, cost: { gold: 2000 } };
    let reqM = nb.annexReqMorale;
    let maxH = nb.annexMaxHstl;
    if (state.gov === 'republic') { reqM -= 3; maxH += 6; }
    if (hasDoctrine('autonomous_provinces')) { reqM -= 3; maxH += 5; }
    const cost = {};
    const disc = hasDoctrine('autonomous_provinces') ? 0.90 : 1.0;
    for (const [k, v] of Object.entries(nb.annexCost)) cost[k] = Math.round(v * disc);
    return { morale: reqM, maxHstl: maxH, cost };
  }

  // =========================================================================
  // 7. 造价、批量建造、成品转化率与全局产出计算（严守 Evolve 数学纪律）
  // =========================================================================
  function getBuildingCost(bldId, level) {
    const def = DATA.BUILDING_BY_ID[bldId];
    if (!def) return {};
    const lv = typeof level === 'number' ? level : (state.buildings[bldId] || 0);
    const mods = getMods();
    const scale = Math.max(1.12, def.costScale + (mods.costScaleDelta || 0) + PRESTIGE.getCreepDelta());
    const mult = Math.pow(scale, lv);

    let disc = mods.buildCostMult;
    if (state.techs.masonry_engineering) disc *= 0.96;
    if (hasDoctrine('artisan_craft')) disc *= 0.96;
    if (hasDoctrine('frontier_hegemony')) disc *= 0.96;
    if (hasDoctrine('heavy_machinery')) disc *= 0.96;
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

  function getBulkBuildingCost(bldId, multSetting) {
    const cur = state.buildings[bldId] || 0;
    if (multSetting === 'max') {
      let count = 0;
      const total = {};
      for (let i = 0; i < 25; i++) {
        const nextC = getBuildingCost(bldId, cur + i);
        const test = { ...total };
        for (const [k, v] of Object.entries(nextC)) test[k] = (test[k] || 0) + v;
        if (canAfford(test)) {
          count++;
          Object.assign(total, test);
        } else {
          break;
        }
      }
      if (count === 0) return { count: 1, cost: getBuildingCost(bldId, cur) };
      return { count, cost: total };
    }
    const n = Math.max(1, Math.floor(Number(multSetting) || 1));
    const total = {};
    for (let i = 0; i < n; i++) {
      const c = getBuildingCost(bldId, cur + i);
      for (const [k, v] of Object.entries(c)) total[k] = (total[k] || 0) + v;
    }
    return { count: n, cost: total };
  }

  function getTechCost(techId) {
    const t = DATA.TECH_BY_ID[techId];
    if (!t) return {};
    const mods = getMods();
    let mult = mods.techCostMult;
    if (t.fireRelated) mult *= mods.fireSmeltCostMult;
    const cost = {};
    for (const [k, v] of Object.entries(t.cost)) cost[k] = Math.max(1, Math.round(v * mult));
    return cost;
  }

  function getWonderStageCost(wonderKey, stageIdx) {
    const w = DATA.WONDERS[wonderKey];
    if (!w || !w.stages[stageIdx]) return {};
    let disc = 1.0;
    if (state.gov === 'theocracy') disc *= 0.90;
    if (hasDoctrine('megalith_ritual')) disc *= 0.92;
    if (hasDoctrine('civic_rites')) disc *= 0.92;
    const cost = {};
    for (const [k, v] of Object.entries(w.stages[stageIdx].cost)) {
      cost[k] = Math.max(1, Math.round(v * disc));
    }
    return cost;
  }

  function canAfford(cost) {
    if (!cost) return true;
    for (const [k, v] of Object.entries(cost)) {
      if (getResourceStock(k) + 1e-6 < v) return false;
    }
    return true;
  }

  function spendCost(cost) {
    if (!canAfford(cost)) return false;
    for (const [k, v] of Object.entries(cost)) {
      addResource(k, -v);
    }
    return true;
  }

  function getCostProgress(cost) {
    if (!cost) return 1;
    let minRatio = 1;
    for (const [k, v] of Object.entries(cost)) {
      if (v <= 0) continue;
      minRatio = Math.min(minRatio, Math.min(1, getResourceStock(k) / v));
    }
    return Math.max(0, minRatio);
  }

  function formatCostInline(cost) {
    if (!cost) return '';
    return Object.entries(cost).map(([k, v]) => {
      const ok = getResourceStock(k) + 1e-6 >= v;
      const cap = DATA.BASE_RES_BY_ID[k] ? getResourceCap(k) : Infinity;
      const overCap = v > cap;
      const cls = overCap ? 'text-rose-700 font-bold' : (ok ? 'text-teal-800' : 'text-amber-900');
      return `<span class="${cls}">${getResName(k)} ${fmt(v)}${overCap ? '⚠' : ''}</span>`;
    }).join(' · ');
  }

  function getCostEtaText(cost) {
    if (!cost) return '可立即执行';
    const rates = lastRates || computeRates();
    let maxSec = 0;
    const blockers = [];
    for (const [k, v] of Object.entries(cost)) {
      const stock = getResourceStock(k);
      if (stock + 1e-6 >= v) continue;
      const cap = DATA.BASE_RES_BY_ID[k] ? getResourceCap(k) : Infinity;
      if (v > cap) {
        blockers.push(`${getResName(k)}上限不足(${fmt(cap)}/${fmt(v)})`);
        continue;
      }
      const r = DATA.BASE_RES_BY_ID[k] ? (rates.base[k] || 0) : (rates.crafts[k] || 0);
      if (r <= 0.001) {
        blockers.push(`需产${getResName(k)}`);
      } else {
        maxSec = Math.max(maxSec, (v - stock) / r);
      }
    }
    if (blockers.length) return blockers.join(' · ');
    if (maxSec <= 0.5) return '资源已就绪！';
    if (maxSec < 60) return `约 ${Math.ceil(maxSec)} 秒攒齐`;
    return `约 ${Math.floor(maxSec / 60)}分${Math.ceil(maxSec % 60)}秒攒齐`;
  }

  // 成品转化效率倍率（首轮严格压在 1.0x ~ 1.65x，再乘 PRESTIGE.getCraftYieldMult()）
  function computeCraftYieldMult(craftId) {
    const mods = getMods();
    const b = state.buildings;
    let y = mods.craftMult;
    if (craftId === 'tools' || craftId === 'bronze' || craftId === 'iron' || craftId === 'steel') y *= mods.metalCraftMult;
    if (craftId === 'glass' || craftId === 'fabric') y *= mods.glassCraftMult;

    let add = 0;
    const wSt = DATA.getBuildingTier('workshop', state).tier.stats;
    add += Math.min(0.12, (b.workshop || 0) * (wSt.craftYield || 0));
    if (craftId === 'fabric') {
      const wvSt = DATA.getBuildingTier('weaver', state).tier.stats;
      add += Math.min(0.12, (b.weaver || 0) * (wvSt.fabricYield || 0.04));
      if (state.techs.weaving) add += 0.06;
    }
    if (craftId === 'masonry') {
      const smSt = DATA.getBuildingTier('smelter', state).tier.stats;
      add += Math.min(0.10, (b.smelter || 0) * (smSt.masonryYield || 0));
    }
    if ((craftId === 'tools' || craftId === 'masonry') && state.techs.alloy_ratio_trials) add += 0.06;
    if (craftId === 'bronze' && state.techs.double_bellows) add += 0.06;
    if ((craftId === 'bronze' || craftId === 'tools') && state.techs.metallurgy_casting) add += 0.08;
    if ((craftId === 'bronze' || craftId === 'tools') && state.techs.bloomery_sponge_iron) add += 0.05;
    if (craftId === 'glass') add += Math.min(0.12, (b.glass_foundry || 0) * 0.05) + (hasDoctrine('natural_optics') ? 0.12 : 0);
    if ((craftId === 'iron' || craftId === 'steel') && state.techs.high_pressure_vessel) add += 0.08;

    if ((state.wonders.stone || 0) >= 3) add += 0.06;
    if ((state.wonders.bronze || 0) >= 3 && craftId === 'bronze') add += 0.08;
    if ((state.wonders.iron || 0) >= 3 && (craftId === 'steel' || craftId === 'masonry' || craftId === 'glass')) add += 0.10;
    if (state.techs.metallurgy_casting) add += 0.05;
    if (state.techs.folded_forging_slag) add += 0.05;
    if (state.gov === 'guild_commonwealth') add += 0.08;
    if (hasDoctrine('artisan_craft')) add += 0.05;
    if (hasDoctrine('codified_law')) add += 0.05;

    const run1Yield = Math.min(1.65, y * (1 + add));
    return run1Yield * PRESTIGE.getCraftYieldMult();
  }

  function computeRates() {
    syncFurnaceSlots();
    const mods = getMods();
    const season = getSeason();
    const weather = getWeather();
    const pwr = computePowerState();
    const b = state.buildings;
    const j = state.jobs;

    const isStarving = state.pop > 0 && (state.res.food || 0) <= 0.05;
    const morale = computeMorale(isStarving);

    // 统一分区加法池控制 globalBase（首轮严格 ≤ 2.0x！）
    let globalAdd = 0;
    const mktSt = DATA.getBuildingTier('market', state).tier.stats;
    globalAdd += Math.min(0.08, (b.market || 0) * (mktSt.globalBonus || 0.015));
    const templePer = state.gov === 'theocracy' ? 0.04 : 0.02;
    globalAdd += Math.min(state.gov === 'theocracy' ? 0.16 : 0.10, (b.sun_temple || 0) * templePer);
    if ((state.wonders.stone || 0) >= 3) globalAdd += 0.04;
    if ((state.wonders.stone || 0) >= 4) globalAdd += 0.04;
    if ((state.wonders.bronze || 0) >= 4) globalAdd += 0.05;
    if ((state.wonders.iron || 0) >= 4) globalAdd += 0.06;

    // 邻邦/行省红利
    let allyTribBonus = 0;
    let provBonus = 0;
    const perProv = state.gov === 'federation' ? 0.04 : 0.03;
    for (const nb of DATA.NEIGHBORS) {
      const st = state.neighbors[nb.id];
      if (!st) continue;
      if (st.status === 'allied' || st.status === 'tributary') allyTribBonus += 0.025;
      else if (st.status === 'occupied' || st.status === 'annexed' || st.status === 'purchased') provBonus += perProv;
    }
    globalAdd += Math.min(0.075, allyTribBonus) + provBonus;
    if (state.unified) globalAdd += (state.gov === 'federation' ? 0.22 : 0.14);
    if ((state.buffs.prod || 0) > 0) globalAdd += 0.06;

    // 气候与季节全局修正
    let weatherMult = weather.prodMult;
    if (weatherMult < 1.0) weatherMult = 1 - (1 - weatherMult) * mods.weatherPenaltyMult;
    if (weather.isCold && mods.snowImmune) weatherMult = Math.max(1.0, weatherMult);
    if (weather.isWet) weatherMult *= mods.rainProdMult;
    if ((weather.isWet || weather.isCold) && mods.cloudyRainProdMult < 1) weatherMult *= mods.cloudyRainProdMult;
    if ((season.winterCold || weather.isWet || weather.isCold) && mods.winterStormProdMult > 1) weatherMult *= mods.winterStormProdMult;
    if (weather.isSunny && season.summerHeat && mods.sunnyDayProdMult < 1) weatherMult *= mods.sunnyDayProdMult;
    if (season.summerHeat && mods.summerProdBonus > 0) weatherMult *= (1 + mods.summerProdBonus);

    const govDrift = computeGovDriftPenalty();
    const globalBase = Math.min(2.0, mods.allProdMult * (1 + globalAdd) * (1 - govDrift) * weatherMult * morale.prodMult);
    const globalFinal = globalBase * PRESTIGE.getGlobalMult();
    const hungerMult = isStarving ? 0.50 : 1.0;

    // ----- 1. 粮食产耗 -----
    const farmSt = DATA.getBuildingTier('farm', state).tier.stats;
    const irrSt = DATA.getBuildingTier('irrigation', state).tier.stats;
    let seasonFood = season.foodMult;
    if (season.winterCold) {
      let winterDrop = 1 - seasonFood;
      if (mods.winterImmune) winterDrop = 0;
      else {
        winterDrop *= mods.winterPenaltyMult;
        if (state.techs.codified_calendar) winterDrop *= 0.80;
        if (mods.winterExtraCold) winterDrop *= 1.15;
      }
      seasonFood = Math.max(0.45, 1 - winterDrop);
    }
    if (weather.isDrought && !mods.droughtImmune) {
      const irrSave = Math.min(0.75, (b.irrigation || 0) * 0.22);
      seasonFood *= (1 - 0.20 * (1 - irrSave));
    }

    let farmMult = mods.farmMult * (1 + (b.farm || 0) * farmSt.farmBonus + (b.irrigation || 0) * irrSt.foodBonus);
    if (hasDoctrine('agrarian_settle')) farmMult *= 1.18;
    if (hasDoctrine('nomad_hunt')) farmMult *= 0.94;
    if (pwr.millFoodSlots > 0) farmMult *= (1 + pwr.millFoodSlots * 0.16 * ((state.buffs.mill || 0) > 0 ? 1.2 : 1.0));
    if ((state.buffs.harvest || 0) > 0) farmMult *= 1.15;

    const farmerBase = state.techs.farming ? 1.75 : 1.25;
    let foodProd = (j.farmer || 0) * farmerBase * farmMult * mods.foodMult * seasonFood * globalFinal;
    foodProd += ((b.farm || 0) * farmSt.passiveFood + (b.hunting_camp || 0) * 0.45 * mods.huntMult + (b.pasture || 0) * 0.70) * mods.foodMult * globalFinal;
    if (mods.stoneToFoodBonus) foodProd += (j.quarry || 0) * 0.35 * globalFinal;

    const eraInfo = getEraInfo();
    let consumePerPop = eraInfo.foodPerPop * mods.foodConsumeMult;
    if (state.techs.fire) consumePerPop *= 0.90;
    if (weather.isSunny) consumePerPop *= mods.sunnyFoodConsumeMult;
    if (weather.isDrought) consumePerPop *= mods.droughtFoodConsumeMult;
    const foodConsume = state.pop * consumePerPop;

    // 食物腐败
    const granTier = DATA.getBuildingTier('granary', state).tierIndex;
    let spoilRate = 0.0022 * mods.spoilageMult;
    if ((b.granary || 0) >= 1) spoilRate *= (granTier >= 2 ? 0.25 : (granTier >= 1 ? 0.35 : 0.50));
    if ((state.buffs.silo || 0) > 0) spoilRate *= 0.50;
    const foodSpoil = Math.max(0, (state.res.food || 0) - 80) * spoilRate;

    // ----- 2. 木材 / 石料 / 毛皮 -----
    const lumSt = DATA.getBuildingTier('lumber_camp', state).tier.stats;
    const qrySt = DATA.getBuildingTier('quarry_pit', state).tier.stats;
    const earlyLumberForage = !state.techs.stone_axe ? (j.farmer || 0) * 0.45 : 0;
    let lumberProd = ((j.lumberjack || 0) * 1.35 + earlyLumberForage) * (1 + (b.lumber_camp || 0) * lumSt.lumberBonus) * mods.lumberMult * globalFinal * hungerMult;
    if ((state.wonders.stone || 0) >= 1) lumberProd *= 1.08;

    const earlyStoneForage = (isBaseResUnlocked('stone') && !state.techs.quarrying) ? (j.farmer || 0) * 0.35 : 0;
    let stoneProd = ((j.quarry || 0) * 1.25 + earlyStoneForage) * (1 + (b.quarry_pit || 0) * qrySt.stoneBonus) * mods.stoneMult * globalFinal * hungerMult;
    if ((state.wonders.stone || 0) >= 1) stoneProd *= 1.08;
    if ((state.wonders.bronze || 0) >= 1) stoneProd *= 1.08;
    if (mods.sappyStoneRate > 0) stoneProd += mods.sappyStoneRate * (1 + state.pop * 0.05) * globalFinal;

    let huntMult = mods.huntMult * mods.fursMult;
    if (hasDoctrine('nomad_hunt')) huntMult *= 1.20;
    let fursProd = 0;
    if (isBaseResUnlocked('furs')) {
      fursProd = ((b.hunting_camp || 0) * 0.48 + (b.pasture || 0) * 0.58 + (j.farmer || 0) * ((b.hunting_camp || 0) > 0 ? 0.14 : 0.05)) * huntMult * globalFinal * hungerMult;
    }

    // ----- 3. 金属矿（铜 / 锡 / 铁）与煤炭 -----
    const mineSt = DATA.getBuildingTier('metal_mine', state).tier.stats;
    const smSt = DATA.getBuildingTier('smelter', state).tier.stats;
    let oreMult = mods.oreMult * (1 + (b.metal_mine || 0) * mineSt.minerBonus);
    if (state.techs.meteoric_iron_study) oreMult *= 1.06;
    if (state.techs.high_heat_trial) oreMult *= 1.12;
    if (hasDoctrine('artisan_craft')) oreMult *= 1.10;
    if (hasDoctrine('frontier_hegemony')) oreMult *= 1.10;
    if (pwr.active.mines) oreMult *= (1 + 0.18 * pwr.doctrinePowerScale);

    const copperExtra = 1 + (b.smelter || 0) * (smSt.copperBonus || 0) + (state.techs.alloy_ratio_trials ? 0.10 : 0);
    let copperProd = 0;
    if (isBaseResUnlocked('copper')) {
      copperProd = ((j.miner || 0) * 0.95 + (b.metal_mine || 0) * mineSt.passiveCopper) * oreMult * copperExtra * globalFinal * hungerMult;
    }
    let tinProd = 0;
    if (isBaseResUnlocked('tin')) {
      tinProd = ((j.miner || 0) * 0.68 + (b.metal_mine || 0) * mineSt.passiveTin) * oreMult * globalFinal * hungerMult;
    }
    // 铁矿 + 双轴高炉铁矿增幅槽
    const f = state.furnace;
    const furnaceSlots = isBlastFurnaceActive() ? (b.smelter || 0) : 0;
    const coalFuelRatio = furnaceSlots > 0 ? (f.coalFuel / furnaceSlots) : 0;
    const furnaceBoostMult = 1 + (f.ironBoost || 0) * 0.10 * (1 + coalFuelRatio * 0.08);
    let ironOreProd = 0;
    if (isBaseResUnlocked('iron_ore')) {
      const ironDoc = hasDoctrine('heavy_machinery') ? 1.10 : 1.0;
      ironOreProd = ((j.miner || 0) * 1.10 + (b.metal_mine || 0) * mineSt.passiveIron) * oreMult * ironDoc * furnaceBoostMult * globalFinal * hungerMult;
    }
    let coalProd = 0;
    if (isBaseResUnlocked('coal')) {
      let cMult = mods.coalMult * (1 + (b.coal_mine || 0) * 0.14);
      if (hasDoctrine('heavy_machinery')) cMult *= 1.10;
      if (pwr.active.mines) cMult *= (1 + 0.18 * pwr.doctrinePowerScale);
      coalProd = ((j.coal_miner || 0) * 1.10 + (b.coal_mine || 0) * 0.80) * cMult * globalFinal * hungerMult;
    }

    // ----- 4. 双轴鼓风高炉严守原料守恒（燃料 + 精钢冶炼）-----
    let furnaceWoodUse = 0;
    let furnaceCoalUse = 0;
    let furnaceOreUse = 0;
    let furnaceSteelProd = 0;
    let furnaceThrottle = 1.0;

    if (furnaceSlots > 0) {
      const opCount = j.smelter || 0;
      const opFuelSave = Math.max(0.75, 1 - Math.min(0.15, opCount * 0.015));
      const cokeFuelSave = state.techs.coke_smelting ? 0.85 : 1.0;
      const needWood = f.woodFuel * 3.0 * opFuelSave;
      const needFuelCoal = f.coalFuel * 0.30 * opFuelSave * cokeFuelSave;

      // 估算可用燃料供流
      let fuelFactor = 1.0;
      if (needWood > 0 && (state.res.lumber || 0) < 1 && lumberProd < needWood) {
        fuelFactor = Math.min(fuelFactor, Math.max(0, lumberProd / needWood));
      }
      if (needFuelCoal > 0 && (state.res.coal || 0) < 1 && coalProd < needFuelCoal) {
        fuelFactor = Math.min(fuelFactor, Math.max(0, coalProd / needFuelCoal));
      }

      furnaceWoodUse = needWood * fuelFactor;
      furnaceCoalUse = needFuelCoal * fuelFactor;
      furnaceThrottle = fuelFactor;

      if (f.steelMode > 0 && state.techs.steel_carburizing && fuelFactor > 0) {
        const needSteelOre = f.steelMode * 2.0 * fuelFactor;
        const needSteelCoal = f.steelMode * 0.35 * fuelFactor;
        let matFactor = 1.0;
        if ((state.res.iron_ore || 0) < 2 && ironOreProd < needSteelOre) {
          matFactor = Math.min(matFactor, Math.max(0, ironOreProd / needSteelOre));
        }
        const availCoal = Math.max(0, coalProd - furnaceCoalUse);
        if ((state.res.coal || 0) < 1 && availCoal < needSteelCoal) {
          matFactor = Math.min(matFactor, Math.max(0, availCoal / needSteelCoal));
        }
        const effFactor = fuelFactor * matFactor;
        furnaceThrottle = Math.min(furnaceThrottle, effFactor);
        furnaceOreUse = f.steelMode * 2.0 * effFactor;
        furnaceCoalUse += f.steelMode * 0.35 * effFactor;

        let perSlot = 1.05 * (1 + coalFuelRatio * 0.08);
        perSlot *= (1 + Math.min(0.15, opCount * 0.03));
        if (state.techs.coke_smelting) perSlot *= 1.18;
        if (state.techs.high_pressure_vessel) perSlot *= 1.08;
        if ((state.wonders.iron || 0) >= 3) perSlot *= 1.10;
        if ((state.buffs.furnace || 0) > 0) perSlot *= 1.15;
        perSlot = Math.min(1.85, perSlot); // 严格守恒红线：1.00–1.85 精钢/炉/s！
        furnaceSteelProd = f.steelMode * perSlot * effFactor * hungerMult;
      }
    }

    // 锅炉耗煤
    const boilerCoalUse = pwr.boilerCoalNeed;

    // ----- 5. 金币税收（饥荒时司库税收加成失效！）-----
    let taxIncome = 0;
    let goldBaseProd = 0;
    if (isBaseResUnlocked('gold')) {
      const bnkSt = DATA.getBuildingTier('treasury_bank', state).tier.stats;
      const taxFactor = (state.taxRate || 0) / 100;
      const bankerMult = isStarving ? 1.0 : (1 + (j.banker || 0) * 0.08);
      let taxMult = mods.goldMult * (1 + (b.treasury_bank || 0) * (bnkSt.taxBonus || 0.06));
      if ((state.wonders.bronze || 0) >= 2) taxMult *= 1.10;
      if (hasDoctrine('maritime_commerce')) taxMult *= 1.08;
      if (hasDoctrine('centralized_highways')) taxMult *= 1.12;
      if (state.gov === 'federation') taxMult *= 0.92;

      taxIncome = state.pop * 0.24 * taxFactor * bankerMult * taxMult * globalFinal * hungerMult;
      goldBaseProd = (j.banker || 0) * 0.55 * mods.goldMult * globalFinal * hungerMult;
    }

    // 财政并购行省维护费
    const purchaseUpkeep = getPurchasedUpkeepCount() * 0.95;

    // ----- 6. 被动商路与邻邦/行省贡赋 -----
    const routeDelta = { food: 0, lumber: 0, stone: 0, furs: 0, copper: 0, tin: 0, iron_ore: 0, coal: 0, gold: 0 };
    if (state.techs.river_wharf) {
      const wharfSt = DATA.getBuildingTier('harbor_wharf', state).tier.stats;
      let volMult = mods.tradeVolumeMult * (1 + (b.harbor_wharf || 0) * (wharfSt.tradeVol || 0.04));
      if (state.techs.merchant_fleet) volMult *= 1.20;
      for (const r of DATA.BASE_RESOURCES) {
        if (!r.tradeable) continue;
        const cnt = state.tradeRoutes[r.id] || 0;
        if (!cnt) continue;
        const vol = r.routeVol * volMult * Math.abs(cnt);
        if (cnt > 0) {
          routeDelta[r.id] += vol;
          routeDelta.gold -= vol * getMarketUnitPrice(r.id, 'buy');
        } else {
          routeDelta[r.id] -= vol;
          routeDelta.gold += vol * getMarketUnitPrice(r.id, 'sell');
        }
      }
    }

    const territoryYield = { food: 0, lumber: 0, stone: 0, copper: 0, tin: 0, iron_ore: 0, coal: 0, gold: 0 };
    const tribBonus = state.techs.diplomatic_envoys ? 1.15 : 1.0;
    for (const nb of DATA.NEIGHBORS) {
      const st = state.neighbors[nb.id];
      if (!st) continue;
      if (st.status === 'tributary') {
        for (const [k, v] of Object.entries(nb.tributeBronze)) territoryYield[k] = (territoryYield[k] || 0) + v * tribBonus;
      } else if (st.status === 'occupied' || st.status === 'annexed' || st.status === 'purchased') {
        for (const [k, v] of Object.entries(nb.yieldIron)) territoryYield[k] = (territoryYield[k] || 0) + v;
      }
    }

    // ----- 7. 知识 / 科学（学院 × 观星台 × 活字印书坊三重协同！）-----
    let knowProd = 0;
    if (isBaseResUnlocked('knowledge')) {
      const libSt = DATA.getBuildingTier('library', state).tier.stats;
      const baseSundial = state.techs.sundial ? 0.38 : 0;
      const perScholar = state.era >= 3 ? 2.40 : (state.era >= 2 ? 1.45 : 0.85);
      let kMult = mods.knowledgeMult * (1 + (b.library || 0) * libSt.knowBonus);

      // 学院 × 观星台 × 印书坊协同
      if (pwr.active.academy) {
        kMult *= (1 + (0.15 + (b.observatory || 0) * 0.10) * pwr.doctrinePowerScale);
      }
      if ((b.printing_hall || 0) > 0) {
        const synScale = state.techs.scientific_method ? 1.20 : 1.0;
        kMult *= (1 + Math.min(0.65, (b.printing_hall || 0) * Math.max(1, b.library || 0) * 0.035 * synScale));
      }
      if (state.techs.codified_calendar) kMult *= 1.12;
      if (state.techs.scientific_method) kMult *= 1.14;
      if ((state.wonders.stone || 0) >= 2) kMult *= 1.12;
      if ((state.wonders.bronze || 0) >= 3) kMult *= 1.10;
      if ((state.wonders.iron || 0) >= 2) kMult *= 1.12;

      if (state.gov === 'democracy') kMult *= 1.10;
      else if (state.gov === 'republic') kMult *= 1.15;
      else if (state.gov === 'oligarchy') kMult *= 0.92;
      else if (state.gov === 'theocracy') kMult *= 0.88;
      else if (state.gov === 'empire_monarchy' || state.gov === 'guild_commonwealth') kMult *= 0.95;

      if (hasDoctrine('megalith_ritual')) kMult *= 1.12;
      if (hasDoctrine('codified_law')) kMult *= 1.10;
      if (hasDoctrine('natural_optics')) kMult *= 1.12;
      if ((state.buffs.research || 0) > 0) kMult *= 1.20;

      knowProd = (baseSundial + (j.scholar || 0) * perScholar) * kMult * globalFinal * hungerMult;
    }

    // 合并基础资源净速率
    const base = {
      food: foodProd - foodConsume - foodSpoil + routeDelta.food + territoryYield.food,
      lumber: lumberProd - furnaceWoodUse + routeDelta.lumber + territoryYield.lumber,
      stone: stoneProd + routeDelta.stone + territoryYield.stone,
      furs: fursProd + routeDelta.furs,
      knowledge: knowProd,
      copper: copperProd + routeDelta.copper + territoryYield.copper,
      tin: tinProd + routeDelta.tin + territoryYield.tin,
      gold: taxIncome + goldBaseProd - purchaseUpkeep + routeDelta.gold + territoryYield.gold,
      iron_ore: ironOreProd - furnaceOreUse + routeDelta.iron_ore + territoryYield.iron_ore,
      coal: coalProd - furnaceCoalUse - boilerCoalUse + routeDelta.coal + territoryYield.coal
    };

    // ----- 8. 自动工匠 / 炉工（严格原料守恒 + 显式计入净速率 + 低库存礼让防卡死）-----
    const wSt = DATA.getBuildingTier('workshop', state).tier.stats;
    let artSpeed = (j.artisan || 0) * (1 + (b.workshop || 0) * (wSt.craftSpeed || 0.10)) * mods.craftSpeedMult * globalFinal * hungerMult * PRESTIGE.getCraftSpeedMult();
    if (hasDoctrine('artisan_craft')) artSpeed *= 1.18;
    if (hasDoctrine('megalith_ritual')) artSpeed *= 0.94;
    if (pwr.active.craft) artSpeed *= (1 + 0.18 * pwr.doctrinePowerScale);
    if ((state.buffs.craft || 0) > 0) artSpeed *= 1.25;

    let smSpeed = (j.smelter || 0) * (1 + (b.smelter || 0) * (smSt.smeltSpeed || 0.10)) * globalFinal * hungerMult * PRESTIGE.getCraftSpeedMult();
    if (state.techs.double_bellows) smSpeed *= 1.16;
    if (state.techs.high_heat_trial) smSpeed *= 1.08;
    if (state.techs.bloomery_sponge_iron) smSpeed *= 1.10;
    if (pwr.active.craft) smSpeed *= (1 + 0.18 * pwr.doctrinePowerScale);
    if ((state.buffs.furnace || 0) > 0) smSpeed *= 1.20;

    // 慢速自动工坊节奏（Evolve 风格：单工匠 ~36-48s/件，严守原料守恒）
    const artCycleSec = state.era >= 3 ? 48 : (state.era >= 2 ? 40 : 34);
    const smCycleSec = state.era >= 3 ? 44 : 36;

    const crafts = { tools: 0, fabric: 0, masonry: 0, bronze: 0, iron: 0, steel: furnaceSteelProd, glass: 0 };

    function applyCraftStream(cid, recipeRate) {
      if (recipeRate <= 0) return;
      const def = DATA.CRAFT_RES_BY_ID[cid];
      let throttle = 1.0;
      for (const [rk, rv] of Object.entries(def.recipe)) {
        const need = rv * recipeRate;
        if (need <= 0) continue;
        const cap = getResourceCap(rk);
        const stock = state.res[rk] || 0;
        const softReserve = Math.max(40, cap * 0.28);
        if (stock <= softReserve) {
          // 库存低于 28% 上限时最多占用当前正向流入的 55%，避免工坊吸干原材导致卡建/卡科技
          const availInflow = Math.max(0, (base[rk] || 0) * 0.55);
          if (availInflow <= 0) { throttle = 0; break; }
          throttle = Math.min(throttle, Math.min(1, availInflow / need));
        }
      }
      const effRate = recipeRate * throttle;
      if (effRate > 1e-6) {
        for (const [rk, rv] of Object.entries(def.recipe)) {
          base[rk] = (base[rk] || 0) - rv * effRate;
        }
        crafts[cid] += effRate * computeCraftYieldMult(cid);
      }
    }

    const artUnlocked = ['tools', 'fabric', 'masonry', 'glass'].filter(id => isCraftUnlocked(id));
    if (artSpeed > 0 && artUnlocked.length > 0 && !isStarving) {
      const targets = (state.artisanFocus !== 'auto' && artUnlocked.includes(state.artisanFocus)) ? [state.artisanFocus] : artUnlocked;
      const share = artSpeed / (artCycleSec * targets.length);
      for (const cid of targets) {
        let bonus = 1.0;
        if (cid === 'masonry' && pwr.active.cement) bonus *= (1 + 0.22 * pwr.doctrinePowerScale);
        if (cid === 'glass' && (b.glass_foundry || 0) > 0) bonus *= (1 + (b.glass_foundry || 0) * 0.18);
        applyCraftStream(cid, share * bonus);
      }
    }
    const smUnlocked = ['bronze', 'iron'].filter(id => isCraftUnlocked(id));
    if (smSpeed > 0 && smUnlocked.length > 0 && !isStarving) {
      const share = smSpeed / (smCycleSec * smUnlocked.length);
      for (const cid of smUnlocked) applyCraftStream(cid, share);
    }

    return {
      base,
      crafts,
      morale,
      power: pwr,
      isStarving,
      globalBase,
      globalFinal,
      taxIncome,
      routeGold: routeDelta.gold,
      artSpeed,
      artCycleSec,
      smSpeed,
      smCycleSec,
      furnace: {
        slots: furnaceSlots,
        woodUse: furnaceWoodUse,
        coalUse: furnaceCoalUse,
        oreUse: furnaceOreUse,
        steelProd: furnaceSteelProd,
        throttle: furnaceThrottle,
        ironBoostPct: Math.round((furnaceBoostMult - 1) * 100)
      }
    };
  }

  // =========================================================================
  // 8. 天气与主模拟步进（stepSimulation）
  // =========================================================================
  function rollNextWeather() {
    const season = getSeason();
    const mods = getMods();
    const r = Math.random();
    if (season.winterCold) {
      state.weather = r < 0.45 ? 'snow' : (r < 0.78 ? 'cloudy' : 'sunny');
    } else if (season.summerHeat) {
      const dr = 0.18 + (mods.droughtChanceBonus || 0);
      state.weather = r < dr ? 'drought' : (r < dr + 0.52 ? 'sunny' : (r < dr + 0.78 ? 'cloudy' : 'storm'));
    } else {
      state.weather = r < 0.46 ? 'sunny' : (r < 0.72 ? 'cloudy' : (r < 0.92 ? 'rain' : 'storm'));
    }
    state.weatherTimer = 50 + Math.random() * 45;
  }

  function stepSimulation(rawDt) {
    if (paused || rawDt <= 0) return;
    const dt = Math.min(12, rawDt * simSpeed);
    state.totalPlaySec += dt;

    // 连续平滑四季轮转（0.0 → 4.0）
    state.seasonProgress = (state.seasonProgress + dt / DATA.SECONDS_PER_SEASON) % 4;
    state.weatherTimer -= dt;
    if (state.weatherTimer <= 0) rollNextWeather();

    // 计时器与冷却衰减
    if (state.govCooldown > 0) state.govCooldown = Math.max(0, state.govCooldown - dt);
    for (const k of Object.keys(state.buffs)) {
      if (k === 'eventMoraleVal') continue;
      if (state.buffs[k] > 0) state.buffs[k] = Math.max(0, state.buffs[k] - dt);
    }
    for (const k of Object.keys(state.hotspotCooldowns)) {
      state.hotspotCooldowns[k] -= dt;
      if (state.hotspotCooldowns[k] <= 0) delete state.hotspotCooldowns[k];
    }
    for (const nb of DATA.NEIGHBORS) {
      const st = state.neighbors[nb.id];
      if (st && st.raidCd > 0) st.raidCd = Math.max(0, st.raidCd - dt);
    }

    const rates = computeRates();
    lastRates = rates;

    // 应用基础资源净速率（含高炉与自动工坊原料扣减）
    for (const r of DATA.BASE_RESOURCES) {
      if (!isBaseResUnlocked(r.id)) continue;
      const d = rates.base[r.id] || 0;
      if (d !== 0) addResource(r.id, d * dt);
    }

    // 应用自动工坊与高炉精钢产出（全部已在 rates.base 中严格扣除原料！）
    for (const c of DATA.CRAFT_RESOURCES) {
      if (!isCraftUnlocked(c.id)) continue;
      const d = rates.crafts[c.id] || 0;
      if (d > 0) addResource(c.id, d * dt);
    }

    // 人口增长（消耗少量口粮，不瞬间满人）
    const popCap = getPopCap();
    if (state.pop < popCap && !rates.isStarving) {
      const mods = getMods();
      let growSec = 18 / mods.popGrowthMult;
      if (state.techs.herbalism) growSec /= 1.15;
      if (hasDoctrine('agrarian_settle')) growSec /= 1.16;
      if (state.pop <= 1) growSec = Math.min(growSec, 6); // 建成首座居所后迅速迎来第二名族人
      state.popProgress += dt / growSec;
      if (state.popProgress >= 1) {
        state.popProgress -= 1;
        state.pop += 1;
        addResource('food', -Math.min(state.res.food, 8));
        syncPopIntegrity();
      }
    } else if (state.pop >= popCap) {
      state.popProgress = 0;
    }

    // 探路队结算
    if (state.scout) {
      state.scout.left -= dt;
      if (state.scout.left <= 0) finishScoutMission();
    }

    // 袭扰倒计时与自动触发
    if (state.raid) {
      state.raid.left -= dt;
      if (state.raid.left <= 0) finishRaid(computeArmyPower(true) + (state.raid.clickPower || 0) >= state.raid.power);
    } else if (state.pop >= 6 && state.techs.watchtower_tech) {
      state.raidCooldown -= dt;
      if (state.raidCooldown <= 0) {
        startRaid(false);
        state.raidCooldown = 190 + Math.random() * 110;
      }
    }

    // 交互抉择事件定时触发
    if (!state.activeEvent && state.pop >= 2) {
      state.eventCooldown -= dt;
      if (state.eventCooldown <= 0) {
        triggerEvent();
        state.eventCooldown = 135 + Math.random() * 75;
      }
    }

    // 自动队列处理
    processQueue(dt);
  }

  // =========================================================================
  // 9. 核心玩家交互操作（建造、研究、原地晋升、奇观、双轴高炉、动力、政商外交）
  // =========================================================================
  function addLog(text, cat = 'info') {
    const s = getSeason();
    state.logs.unshift({ time: `${s.icon}第${getDayInSeason()}天`, text, cat });
    if (state.logs.length > 60) state.logs.pop();
    renderLogs();
  }

  let toastTimer = null;
  function showToast(msg) {
    const el = document.getElementById('toast');
    if (!el) return;
    el.textContent = msg;
    el.classList.remove('opacity-0');
    el.classList.add('opacity-100');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      el.classList.remove('opacity-100');
      el.classList.add('opacity-0');
    }, 2400);
  }

  function getManualGain(type) {
    const mods = getMods();
    let base = 2;
    if (state.techs.club && (type === 'food' || type === 'lumber')) base *= 1.5;
    if (state.techs.bone_tools) base *= 1.25;
    if (state.techs.basketry) base *= 1.25;
    if (state.era >= 2) base *= 1.8;
    if (state.era >= 3) base *= 1.8;
    if (type === 'ore') base = Math.max(1, Math.round(base * 0.65));
    return Math.max(1, Math.round(base * mods.gatherClickMult));
  }

  function doManualGather(type, zoneHint) {
    const amt = getManualGain(type);
    state.stats.manualClicks = (state.stats.manualClicks || 0) + 1;
    AudioFX.tap(460, 0.05, 'triangle', 0.03);
    if (type === 'food') {
      addResource('food', amt);
      if (isBaseResUnlocked('furs')) addResource('furs', Math.max(1, Math.round(amt * 0.3)));
      SCENE.spawnInteractiveHint(zoneHint || 'farm', `+${amt} ${getResName('food')}`, '#bbf7d0');
    } else if (type === 'lumber') {
      addResource('lumber', amt);
      SCENE.spawnInteractiveHint(zoneHint || 'industry', `+${amt} ${getResName('lumber')}`, '#fde68a');
    } else if (type === 'stone') {
      if (!isBaseResUnlocked('stone')) return;
      addResource('stone', amt);
      SCENE.spawnInteractiveHint(zoneHint || 'quarry', `+${amt} ${getResName('stone')}`, '#e7e5e4');
    } else if (type === 'ore') {
      if (isBaseResUnlocked('iron_ore')) {
        addResource('iron_ore', amt);
        if (isBaseResUnlocked('coal')) addResource('coal', Math.max(1, Math.round(amt * 0.7)));
        SCENE.spawnInteractiveHint(zoneHint || 'quarry', `+${amt} ${getResName('iron_ore')}`, '#cbd5e1');
      } else if (isBaseResUnlocked('copper')) {
        addResource('copper', amt);
        if (isBaseResUnlocked('tin')) addResource('tin', Math.max(1, Math.round(amt * 0.65)));
        SCENE.spawnInteractiveHint(zoneHint || 'quarry', `+${amt} ${getResName('copper')}`, '#67e8f9');
      }
    }
    refreshFastUI();
  }

  function craftManual(craftId, times = 1) {
    const def = DATA.CRAFT_RES_BY_ID[craftId];
    if (!def || !isCraftUnlocked(craftId)) return 0;
    let made = 0;
    const yieldMult = computeCraftYieldMult(craftId);
    for (let i = 0; i < times; i++) {
      if (!canAfford(def.recipe)) break;
      spendCost(def.recipe);
      const gain = yieldMult;
      addResource(craftId, gain);
      made += gain;
    }
    if (made > 0) {
      AudioFX.tap(620, 0.06, 'sine', 0.035);
      SCENE.spawnInteractiveHint('industry', `+${fmt(made)} ${getResName(craftId)}`, '#fef08a');
      refreshFastUI();
    }
    return made;
  }

  // 双轴高炉调控
  function adjustFurnaceFuel(fuelType, delta) {
    syncFurnaceSlots();
    const total = isBlastFurnaceActive() ? (state.buildings.smelter || 0) : 0;
    if (total <= 0) return false;
    const f = state.furnace;
    if (fuelType === 'coal') {
      if (!state.techs.coal_prospecting) return false;
      const next = Math.max(0, Math.min(total, f.coalFuel + delta));
      f.coalFuel = next;
      f.woodFuel = total - next;
    } else {
      const next = Math.max(0, Math.min(total, f.woodFuel + delta));
      f.woodFuel = next;
      f.coalFuel = state.techs.coal_prospecting ? (total - next) : 0;
    }
    renderIndustryPanel(true);
    return true;
  }

  function adjustFurnaceOutput(modeType, delta) {
    syncFurnaceSlots();
    const total = isBlastFurnaceActive() ? (state.buildings.smelter || 0) : 0;
    if (total <= 0) return false;
    const f = state.furnace;
    if (modeType === 'steel') {
      if (!state.techs.steel_carburizing) return false;
      const next = Math.max(0, Math.min(total, f.steelMode + delta));
      f.steelMode = next;
      f.ironBoost = total - next;
    } else {
      const next = Math.max(0, Math.min(total, f.ironBoost + delta));
      f.ironBoost = next;
      f.steelMode = state.techs.steel_carburizing ? (total - next) : 0;
    }
    renderIndustryPanel(true);
    return true;
  }

  function applyFurnacePreset(preset) {
    syncFurnaceSlots();
    const total = isBlastFurnaceActive() ? (state.buildings.smelter || 0) : 0;
    if (total <= 0) return;
    const f = state.furnace;
    if (preset === 'iron') {
      f.ironBoost = total;
      f.steelMode = 0;
    } else if (preset === 'steel' && state.techs.steel_carburizing) {
      f.steelMode = total;
      f.ironBoost = 0;
    } else if (preset === 'balanced' && state.techs.steel_carburizing) {
      f.steelMode = Math.floor(total / 2);
      f.ironBoost = total - f.steelMode;
    }
    renderIndustryPanel(true);
  }

  // 机械动力网格调控
  function adjustMillPowerSlots(delta) {
    syncPowerSlots();
    const mills = state.buildings.watermill || 0;
    state.power.millPowerSlots = Math.max(0, Math.min(mills, state.power.millPowerSlots + delta));
    renderIndustryPanel(true);
    refreshFastUI();
  }

  function togglePowerModule(modId) {
    if (!DATA.POWER_MODULE_BY_ID[modId]) return;
    state.power.modules[modId] = !state.power.modules[modId];
    renderIndustryPanel(true);
    refreshFastUI();
  }

  // 科技前置与额外条件检查
  function areTechPrereqsMet(tech) {
    if (!tech) return false;
    if (tech.era > state.era) return false;
    for (const p of (tech.prereqs || [])) {
      if (!state.techs[p]) return false;
    }
    return true;
  }

  function areTechExtraReqsMet(tech) {
    if (!tech || !tech.extraReq) return true;
    const er = tech.extraReq;
    if (er.wonderStone && (state.wonders.stone || 0) < er.wonderStone) return false;
    if (er.wonderBronze && (state.wonders.bronze || 0) < er.wonderBronze) return false;
    if (er.wonderIron && (state.wonders.iron || 0) < er.wonderIron) return false;
    if (er.buildings) {
      for (const [bid, cnt] of Object.entries(er.buildings)) {
        if ((state.buildings[bid] || 0) < cnt) return false;
      }
    }
    return true;
  }

  function getTechExtraReqText(tech) {
    if (!tech || !tech.extraReq) return '';
    const er = tech.extraReq;
    const prof = getProfile();
    const parts = [];
    if (er.wonderStone) {
      const wn = DATA.getWonderDisplay('stone', prof).name;
      parts.push(`${wn} ${state.wonders.stone || 0}/${er.wonderStone}阶`);
    }
    if (er.wonderBronze) {
      const wn = DATA.getWonderDisplay('bronze', prof).name;
      parts.push(`${wn} ${state.wonders.bronze || 0}/${er.wonderBronze}阶`);
    }
    if (er.wonderIron) {
      const wn = DATA.getWonderDisplay('iron', prof).name;
      parts.push(`${wn} ${state.wonders.iron || 0}/${er.wonderIron}阶`);
    }
    if (er.buildings) {
      for (const [bid, cnt] of Object.entries(er.buildings)) {
        const bv = getBldView(bid);
        parts.push(`${bv.name} ${state.buildings[bid] || 0}/${cnt}`);
      }
    }
    return parts.join(' · ');
  }

  function isTechAvailable(tech) {
    if (!tech || state.techs[tech.id]) return false;
    return areTechPrereqsMet(tech);
  }

  function showEraPromotionBanner(newEra) {
    const banner = document.getElementById('eraPromoBanner');
    const titleEl = document.getElementById('eraPromoTitle');
    const descEl = document.getElementById('eraPromoDesc');
    const ei = getEraInfo(newEra);
    if (banner && titleEl && descEl) {
      titleEl.textContent = `✨ 文明原地晋升：第 ${newEra} 时代 · ${ei.name}！`;
      if (newEra === 2) {
        const t1 = getTechView(DATA.TECH_BY_ID.tin_prospecting).name;
        const t2 = getTechView(DATA.TECH_BY_ID.brick_housing).name;
        const t3 = getTechView(DATA.TECH_BY_ID.coinage).name;
        descEl.textContent = `你的全部人口、资源与建筑 100% 保留！立即研究「${t1}」「${t2}」「${t3}」开启青铜城邦与原地建筑换代升级！`;
      } else {
        const t1 = getTechView(DATA.TECH_BY_ID.bloomery_iron).name;
        const t2 = getTechView(DATA.TECH_BY_ID.blast_furnace_tech).name;
        const t3 = getTechView(DATA.TECH_BY_ID.mechanical_power).name;
        descEl.textContent = `你的全部人口、资源、建筑与邦交 100% 保留！立即研究「${t1}」「${t2}」「${t3}」开启铁器帝国时代！`;
      }
      banner.classList.remove('hidden');
    }
  }

  function researchTech(techId) {
    const tech = DATA.TECH_BY_ID[techId];
    if (!tech || state.techs[techId]) return false;
    if (!areTechPrereqsMet(tech) || !areTechExtraReqsMet(tech)) return false;
    const cost = getTechCost(techId);
    if (!spendCost(cost)) return false;

    state.techs[techId] = true;
    state.stats.techResearched = (state.stats.techResearched || 0) + 1;
    const tv = getTechView(tech);
    AudioFX.chime([523, 659, 784]);
    addLog(`研究突破「${tv.name}」：${tv.effectTag}`, 'milestone');

    // 检查是否触发了某座既有核心建筑原地换代升级！
    const upgradedNames = [];
    for (const b of DATA.BUILDINGS) {
      const cnt = state.buildings[b.id] || 0;
      const hitTier = b.tiers.find(tr => tr.upgradeTech === techId);
      if (hitTier) {
        const bv = getBldView(b.id);
        if (cnt > 0) {
          upgradedNames.push(`${cnt}座→${bv.name}`);
          SCENE.spawnInteractiveHint(b.zone, `⬆ 原地升级 ${bv.name} ×${cnt}!`, '#fde047');
        }
      }
    }
    if (upgradedNames.length) {
      showToast(`✨ 原地建筑换代升级：${upgradedNames.join(' · ')}`);
      addLog(`既有建筑原地换代升级（保留全部数量）：${upgradedNames.join('，')}`, 'milestone');
    }

    // 检查是否开辟新场景区域
    const unlockedZone = DATA.TECH_UNLOCKS_ZONE[techId];
    if (unlockedZone) {
      const zName = DATA.getZoneDisplayName(unlockedZone, state, getProfile());
      addLog(`开辟全新场景区域「${zName}」！`, 'milestone');
      if (SCENE.triggerZoneReveal) SCENE.triggerZoneReveal(unlockedZone);
    }

    // 检查是否原地晋升时代（零清零！）
    if (techId === 'dawn_of_bronze' && state.era < 2) {
      state.era = 2;
      state.eraTimestamps[2] = Math.round(state.totalPlaySec);
      const ei = getEraInfo(2);
      addLog(`★ 历史性飞跃！聚落原地晋升为第 2 时代「${ei.name}」，所有人口、建筑与资源 100% 继承！`, 'milestone');
      showToast(`✨ 原地晋升 ${ei.name}！（零清零）`);
      showEraPromotionBanner(2);
      if (SCENE.triggerEraTransition) SCENE.triggerEraTransition(2);
    } else if (techId === 'dawn_of_iron' && state.era < 3) {
      state.era = 3;
      state.eraTimestamps[3] = Math.round(state.totalPlaySec);
      // 保留青铜外交成果：曾结盟或纳贡的邻邦在铁器时代起始敌意更低！
      for (const nb of DATA.NEIGHBORS) {
        const st = state.neighbors[nb.id];
        if (!st) continue;
        if (st.status === 'allied') {
          st.hstl = Math.max(8, st.hstl - 18);
          st.intel = Math.max(1, st.intel);
        } else if (st.status === 'tributary') {
          st.hstl = Math.max(12, st.hstl - 10);
          st.intel = Math.max(1, st.intel);
        }
      }
      const ei = getEraInfo(3);
      addLog(`★ 历史性飞跃！城邦原地晋升为第 3 时代「${ei.name}」，全部建筑、人口与列邦邦交完整延续！`, 'milestone');
      showToast(`✨ 原地晋升 ${ei.name}！（零清零）`);
      showEraPromotionBanner(3);
      if (SCENE.triggerEraTransition) SCENE.triggerEraTransition(3);
    } else if (techId === 'dawn_of_steam') {
      completeCivilization();
    }

    syncFurnaceSlots();
    syncPopIntegrity();
    renderAllPanels(true);
    return true;
  }

  function buildStructure(bldId, forceSingle = false) {
    const def = DATA.BUILDING_BY_ID[bldId];
    if (!def) return 0;
    if (def.unlockTech && !state.techs[def.unlockTech]) return 0;
    const bundle = getBulkBuildingCost(bldId, forceSingle ? 1 : buyMult);
    if (!spendCost(bundle.cost)) return 0;

    const prevCount = state.buildings[bldId] || 0;
    state.buildings[bldId] = prevCount + bundle.count;
    state.stats.buildingsBuilt = (state.stats.buildingsBuilt || 0) + bundle.count;

    // 防御兜底：确保人口至少为 1
    if (state.pop < 1) {
      state.pop = 1;
      state.jobs.farmer = 1;
    }

    syncFurnaceSlots();
    syncPowerSlots();
    syncPopIntegrity();

    const bv = getBldView(bldId);
    AudioFX.tap(520, 0.06, 'triangle', 0.04);
    SCENE.spawnInteractiveHint(def.zone, `建成 ${bv.name} ×${bundle.count}`, '#fef3c7');
    renderAllPanels(true);
    return bundle.count;
  }

  function getActiveWonderKey() {
    if (state.techs.iron_wonder_blueprint && (state.wonders.iron || 0) < 4) return 'iron';
    if (state.techs.ziggurat_blueprint && (state.wonders.bronze || 0) < 4) return 'bronze';
    if (state.techs.megalith_plan && (state.wonders.stone || 0) < 4) return 'stone';
    return null;
  }

  function buildWonderStage(explicitKey) {
    const wk = explicitKey || getActiveWonderKey();
    if (!wk || !DATA.WONDERS[wk]) return false;
    const wDef = DATA.WONDERS[wk];
    if (!state.techs[wDef.unlockTech]) return false;
    const curStage = state.wonders[wk] || 0;
    if (curStage >= 4) return false;
    const cost = getWonderStageCost(wk, curStage);
    if (!spendCost(cost)) return false;

    state.wonders[wk] = curStage + 1;
    const wd = DATA.getWonderDisplay(wk, getProfile());
    const stObj = wd.stages[curStage];
    AudioFX.chime([523, 659, 784, 1046]);
    addLog(`🏛 奇观工程「${wd.name}」第 ${state.wonders[wk]}/4 阶「${stObj.name}」完工！${stObj.rewardTag}`, 'milestone');
    showToast(`🏛 ${wd.name} ${state.wonders[wk]}/4 完工！`);
    SCENE.spawnInteractiveHint('center', `${wd.name} ${state.wonders[wk]}/4 完工!`, '#fde047');
    if (SCENE.triggerZoneReveal) SCENE.triggerZoneReveal('center');
    renderAllPanels(true);
    return true;
  }

  function enqueueItem(kind, id) {
    const cap = getMaxQueue();
    if (state.queue.length >= cap) {
      showToast(`建造队列已满 (${state.queue.length}/${cap})`);
      return false;
    }
    state.queue.push({ kind, id });
    renderQueue();
    showToast('已加入自动队列');
    return true;
  }

  function processQueue(dt) {
    if (!state.queue.length) return;
    const head = state.queue[0];
    if (head.kind === 'building') {
      const c = getBuildingCost(head.id);
      if (canAfford(c)) {
        if (buildStructure(head.id, true) > 0) {
          state.queue.shift();
          renderQueue();
        }
      }
    } else if (head.kind === 'tech') {
      const t = DATA.TECH_BY_ID[head.id];
      if (!t || state.techs[head.id]) {
        state.queue.shift();
        renderQueue();
        return;
      }
      if (areTechPrereqsMet(t) && areTechExtraReqsMet(t) && canAfford(getTechCost(head.id))) {
        if (researchTech(head.id)) {
          state.queue.shift();
          renderQueue();
        }
      }
    }
  }

  // 以物易物 (Era 1)
  function doBarterTrade(barterId) {
    const tr = DATA.BARTER_BY_ID[barterId];
    if (!tr || (state.buildings.market || 0) < 1) return false;
    if (!isBaseResUnlocked(tr.from) || !isBaseResUnlocked(tr.to)) return false;
    const bonus = Math.min(0.24, (state.buildings.market || 0) * 0.04);
    const outAmt = Math.round(tr.toAmt * (1 + bonus));
    if (getResourceStock(tr.from) < tr.fromAmt) return false;
    addResource(tr.from, -tr.fromAmt);
    addResource(tr.to, outAmt);
    AudioFX.tap(560, 0.05, 'sine', 0.03);
    SCENE.spawnInteractiveHint('center', `换得 +${outAmt} ${getResName(tr.to)}`, '#fde68a');
    refreshFastUI();
    return true;
  }

  // 税率、政体、理念
  function setTaxRate(val) {
    if (!state.techs.coinage) return false;
    const maxT = getMaxTaxRate();
    state.taxRate = Math.max(0, Math.min(maxT, Math.round(Number(val) || 0)));
    renderCivicPanel(true);
    refreshFastUI();
    return true;
  }

  function selectGovernment(govId) {
    const g = DATA.GOV_BY_ID[govId];
    if (!g || !g.selectable) return false;
    if (g.unlockTech && !state.techs[g.unlockTech]) return false;
    if (state.gov === govId) return false;
    if (state.gov !== 'anarchy' && state.govCooldown > 0) {
      showToast(`改制冷却中（剩余 ${Math.ceil(state.govCooldown)} 秒）`);
      return false;
    }
    state.gov = govId;
    state.govCooldown = 45;
    state.taxRate = Math.min(state.taxRate, getMaxTaxRate());
    const gv = DATA.getGovDisplay(g, getProfile());
    AudioFX.chime([440, 587, 740]);
    addLog(`🏛 确立新政体「${gv.name}」：${gv.shortTag}`, 'milestone');
    SCENE.spawnInteractiveHint('center', `确立政体：${gv.name}`, '#fde047');
    renderAllPanels(true);
    return true;
  }

  function selectDoctrine(forkId, choiceId) {
    const fork = DATA.DOCTRINE_BY_ID[forkId];
    if (!fork || !state.techs[fork.unlockTech]) return false;
    if (state.doctrines[forkId]) return false; // 互斥永久锁定！
    const choice = fork.choices.find(c => c.id === choiceId);
    if (!choice) return false;
    state.doctrines[forkId] = choiceId;
    state.taxRate = Math.min(state.taxRate, getMaxTaxRate());
    const cv = DATA.getDoctrineChoiceDisplay(choice, getProfile());
    AudioFX.chime([493, 659, 784]);
    addLog(`🧭 确立永久文明理念「${cv.name}」：${cv.shortStat}`, 'milestone');
    SCENE.spawnInteractiveHint('center', `确立理念：${cv.name}`, '#fde047');
    renderAllPanels(true);
    return true;
  }

  // 4:1 金币市场与被动商路
  function marketTrade(resId, side, qty = 25) {
    if (!state.techs.agora_market || !isBaseResUnlocked('gold') || !isBaseResUnlocked(resId)) return false;
    const unit = getMarketUnitPrice(resId, side);
    if (unit <= 0) return false;
    if (side === 'buy') {
      const totalGold = Math.round(unit * qty);
      if (getResourceStock('gold') < totalGold) return false;
      addResource('gold', -totalGold);
      addResource(resId, qty);
      SCENE.spawnInteractiveHint('center', `买入 +${qty} ${getResName(resId)}`, '#bbf7d0');
    } else {
      if (getResourceStock(resId) < qty) return false;
      const totalGold = Math.round(unit * qty);
      addResource(resId, -qty);
      addResource('gold', totalGold);
      SCENE.spawnInteractiveHint('center', `卖出 +${totalGold} ${getResName('gold')}`, '#fde68a');
    }
    AudioFX.tap(580, 0.05, 'triangle', 0.03);
    refreshFastUI();
    return true;
  }

  function adjustTradeRoute(resId, delta) {
    if (!state.techs.river_wharf || !isBaseResUnlocked(resId)) return false;
    const cur = state.tradeRoutes[resId] || 0;
    const next = cur + delta;
    const usedWithout = getUsedTradeRoutes() - Math.abs(cur);
    if (usedWithout + Math.abs(next) > getTradeRouteCap()) return false;
    state.tradeRoutes[resId] = next;
    renderCivicPanel(true);
    refreshFastUI();
    return true;
  }

  function clearTradeRoute(resId) {
    state.tradeRoutes[resId] = 0;
    renderCivicPanel(true);
    refreshFastUI();
  }

  function trimExcessTradeRoutes() {
    let cap = getTradeRouteCap();
    while (getUsedTradeRoutes() > cap) {
      const k = Object.keys(state.tradeRoutes).find(id => state.tradeRoutes[id] !== 0);
      if (!k) break;
      state.tradeRoutes[k] += state.tradeRoutes[k] > 0 ? -1 : 1;
    }
  }

  // 周边邻邦外交 (Era 2) → 三路径行省整合与大一统 (Era 3)
  function spyNeighbor(nbId) {
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    const st = state.neighbors[nbId];
    if (!nb || !st || !state.techs.bronze_levy) return false;
    let cost = state.era >= 3 ? nb.spyCostIron : nb.spyCostBronze;
    if (state.techs.diplomatic_envoys) cost = Math.round(cost * 0.80);
    if (!spendCost({ gold: cost })) return false;
    st.intel = Math.min(3, (st.intel || 0) + 1);
    st.hstl = Math.max(0, (st.hstl || 40) - 10);
    st.unrest = Math.min(50, (st.unrest || 10) + 12);
    st.rel = Math.min(100, (st.rel || 50) + 8);
    const nv = DATA.getNeighborDisplay(nb, state, getProfile());
    addLog(`🕵 派出密探经略「${nv.name}」：情报 Lv.${st.intel}，敌意降至 ${st.hstl}！`, 'info');
    SCENE.spawnInteractiveHint('river', `刺探 ${nv.name} Lv.${st.intel}!`, '#99f6e4');
    renderCivicPanel(true);
    return true;
  }

  function allyNeighbor(nbId) {
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    const st = state.neighbors[nbId];
    if (!nb || !st || st.status !== 'independent') return false;
    if (!spendCost(nb.allyCost)) return false;
    st.status = 'allied';
    st.rel = Math.min(100, st.rel + 25);
    st.hstl = Math.max(0, st.hstl - 20);
    const nv = DATA.getNeighborDisplay(nb, state, getProfile());
    AudioFX.chime([523, 659, 784]);
    addLog(`🤝 与「${nv.name}」缔结商贸同盟！永久全局产出 +2.5%，铁器并购再享折扣！`, 'milestone');
    SCENE.spawnInteractiveHint('river', `结盟 ${nv.name}!`, '#bbf7d0');
    renderCivicPanel(true);
    return true;
  }

  function raidNeighbor(nbId) {
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    const st = state.neighbors[nbId];
    if (!nb || !st || st.raidCd > 0) return false;
    if (st.status === 'occupied' || st.status === 'annexed' || st.status === 'purchased') return false;
    const availMil = computeArmyPower(true);
    const needMil = Math.round(getNeighborEffectiveMil(nbId) * 0.72);
    if (availMil < needMil) {
      showToast(`可用军力不足（需 ${needMil}，当前 ${availMil}）`);
      return false;
    }
    const lootTable = state.era >= 3 ? nb.raidLootIron : nb.raidLootBronze;
    const lm = getMods().raidLootMult;
    const got = [];
    for (const [k, v] of Object.entries(lootTable)) {
      if (!isBaseResUnlocked(k)) continue;
      const amt = Math.round(v * lm);
      addResource(k, amt);
      got.push(`+${amt}${getResName(k)}`);
    }
    st.hstl = Math.min(100, st.hstl + 16);
    st.rel = Math.max(0, st.rel - 18);
    st.raidCd = 45;
    if (state.gov !== 'autocracy' && state.gov !== 'empire_monarchy') state.buffs.warWeary = 30;
    const nv = DATA.getNeighborDisplay(nb, state, getProfile());
    AudioFX.tap(360, 0.12, 'sawtooth', 0.04);
    addLog(`⚔ 奇袭「${nv.name}」得胜：${got.join(' · ')}`, 'info');
    SCENE.spawnInteractiveHint('river', `奇袭 ${nv.name} 得胜!`, '#fed7aa');
    renderCivicPanel(true);
    return true;
  }

  function tributeNeighbor(nbId) {
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    const st = state.neighbors[nbId];
    if (!nb || !st || st.status !== 'independent') return false;
    const availMil = computeArmyPower(true);
    const needMil = getNeighborEffectiveMil(nbId);
    if (availMil < needMil) {
      showToast(`军力不足（需 ${needMil}，当前 ${availMil}）`);
      return false;
    }
    st.status = 'tributary';
    if (state.gov !== 'autocracy' && state.gov !== 'empire_monarchy') state.buffs.warWeary = 35;
    const nv = DATA.getNeighborDisplay(nb, state, getProfile());
    AudioFX.chime([440, 554, 659]);
    addLog(`🛡 迫使「${nv.name}」称臣纳贡！持续输送贡赋并获全局 +2.5%！`, 'milestone');
    SCENE.spawnInteractiveHint('river', `${nv.name} 纳贡归附!`, '#fde047');
    renderCivicPanel(true);
    return true;
  }

  // Era 3 三路径行省整合
  function occupyProvince(nbId) {
    if (!state.techs.iron_infantry) return false;
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    const st = state.neighbors[nbId];
    if (!nb || !st || ['occupied', 'annexed', 'purchased'].includes(st.status)) return false;
    const availMil = computeArmyPower(true);
    const needMil = getNeighborEffectiveMil(nbId);
    const reqGar = getProvinceGarrisonReq(nbId);
    const freeSoldiers = (state.jobs.soldier || 0) - getTotalLockedSoldiers();
    if (availMil < needMil || freeSoldiers < reqGar) {
      showToast(`需军力 ${needMil} 且空闲兵员 ${reqGar} 名`);
      return false;
    }
    st.status = 'occupied';
    if (state.gov !== 'empire_monarchy' && state.gov !== 'autocracy') state.buffs.warWeary = 35;
    const nv = DATA.getNeighborDisplay(nb, state, getProfile());
    AudioFX.chime([440, 554, 659, 880]);
    addLog(`⚔ 武力占领并整合「${nv.name}」（驻军锁定 ${reqGar} 名，大一统后免除）！`, 'milestone');
    renderCivicPanel(true);
    return true;
  }

  function annexProvince(nbId) {
    if (!state.techs.iron_infantry) return false;
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    const st = state.neighbors[nbId];
    if (!nb || !st || ['occupied', 'annexed', 'purchased'].includes(st.status)) return false;
    const req = getProvinceAnnexReq(nbId);
    const curMorale = computeMorale().value;
    if (curMorale < req.morale || st.hstl > req.maxHstl) {
      showToast(`和平归附需士气 ≥${req.morale}% 且敌意 ≤${req.maxHstl}`);
      return false;
    }
    if (!spendCost(req.cost)) return false;
    st.status = 'annexed';
    const nv = DATA.getNeighborDisplay(nb, state, getProfile());
    AudioFX.chime([523, 659, 784, 1046]);
    addLog(`🕊 「${nv.name}」心悦诚服和平归附帝国版图！`, 'milestone');
    renderCivicPanel(true);
    return true;
  }

  function purchaseProvince(nbId) {
    if (!state.techs.iron_infantry) return false;
    const nb = DATA.NEIGHBOR_BY_ID[nbId];
    const st = state.neighbors[nbId];
    if (!nb || !st || ['occupied', 'annexed', 'purchased'].includes(st.status)) return false;
    const gCost = getProvincePurchaseGold(nbId);
    if (!spendCost({ gold: gCost })) return false;
    st.status = 'purchased';
    const nv = DATA.getNeighborDisplay(nb, state, getProfile());
    AudioFX.chime([587, 740, 880]);
    addLog(`🪙 财政并购「${nv.name}」纳入帝国直辖版图！`, 'milestone');
    renderCivicPanel(true);
    return true;
  }

  function declareUnification() {
    if (state.unified || getIntegratedProvinceCount() < 3) return false;
    state.unified = true;
    AudioFX.chime([523, 659, 784, 1046]);
    const prof = getProfile();
    addLog(prof.isAquatic ? '👑 深海大一统宣告成立！免除全部海省驻军锁定与并购维护，全海国产出飙升！' : '👑 帝国大一统宣告成立！免除全部行省驻军锁定与并购维护，全帝国产出飙升！', 'milestone');
    showToast('👑 宣告大一统成功！');
    SCENE.spawnInteractiveHint('center', '👑 帝国大一统!', '#fde047');
    renderAllPanels(true);
    return true;
  }

  function hireMercenaries() {
    if (!isBaseResUnlocked('gold')) return false;
    const gCost = state.era >= 3 ? 320 : 180;
    if (!spendCost({ gold: gCost })) return false;
    state.buffs.merc = 60;
    addLog(`🪙 重金招募先锋雇佣卫队：额外军力 +26（持续 60 秒）！`, 'info');
    SCENE.spawnInteractiveHint('river', '重金募军 +26 战力!', '#fecdd3');
    refreshFastUI();
    return true;
  }

  function triggerFestival() {
    const cost = state.era >= 3 ? { food: 180, gold: 180 } : (state.era >= 2 ? { food: 120, gold: 90 } : { food: 75, lumber: 40 });
    if (!spendCost(cost)) return false;
    state.buffs.festival = 60;
    AudioFX.chime([523, 659, 784]);
    addLog('🎉 举办全境欢庆盛典：士气 +14%、士气上限 +8%（持续 60 秒）！', 'milestone');
    SCENE.spawnInteractiveHint('center', '🎉 全境盛典 士气+14%!', '#fde047');
    refreshFastUI();
    return true;
  }

  // 探路队 (Era 1+)
  function startScoutMission(missionId) {
    if (state.scout) return false;
    const m = DATA.SCOUT_BY_ID[missionId];
    if (!m || (state.jobs.soldier || 0) < m.minSoldiers) return false;
    const mods = getMods();
    let speed = mods.scoutSpeedMult;
    if (hasDoctrine('nomad_hunt')) speed *= 1.20;
    const dur = Math.max(8, Math.round(m.baseDuration / speed));
    state.scout = { missionId, left: dur, total: dur };
    renderIndustryPanel(true);
    return true;
  }

  function finishScoutMission() {
    if (!state.scout) return;
    const m = DATA.SCOUT_BY_ID[state.scout.missionId];
    state.scout = null;
    if (!m) return;
    const got = [];
    for (const [k, range] of Object.entries(m.rewards)) {
      if (!isBaseResUnlocked(k)) continue;
      const amt = Math.round(range[0] + Math.random() * (range[1] - range[0]));
      addResource(k, amt);
      got.push(`+${amt}${getResName(k)}`);
    }
    addLog(`🧭 探路队凯旋：${got.join(' · ')}`, 'info');
    SCENE.spawnInteractiveHint('river', `探路凯旋 ${got[0] || ''}`, '#bbf7d0');
    renderIndustryPanel(true);
  }

  // 人口岗位分配
  function syncPopIntegrity() {
    const cap = getPopCap();
    if (state.pop > cap && cap > 0) state.pop = cap;
    // 确保受上限岗位不超限
    for (const j of DATA.JOBS) {
      if (!j.uncapped) {
        const jc = getJobCap(j.id);
        if ((state.jobs[j.id] || 0) > jc) state.jobs[j.id] = jc;
      }
    }
    const defJob = DATA.JOB_BY_ID[state.defaultJob] && isJobVisible(state.defaultJob) ? state.defaultJob : 'farmer';
    state.defaultJob = defJob;

    let assigned = 0;
    for (const j of DATA.JOBS) assigned += (state.jobs[j.id] || 0);
    if (assigned < state.pop) {
      state.jobs[defJob] = (state.jobs[defJob] || 0) + (state.pop - assigned);
    } else if (assigned > state.pop) {
      let excess = assigned - state.pop;
      for (const j of [...DATA.JOBS].reverse()) {
        if (excess <= 0) break;
        const take = Math.min(state.jobs[j.id] || 0, excess);
        state.jobs[j.id] -= take;
        excess -= take;
      }
    }
  }

  function assignJob(jobId, delta) {
    if (!DATA.JOB_BY_ID[jobId] || !isJobVisible(jobId)) return false;
    const defJob = state.defaultJob || 'farmer';
    if (delta > 0) {
      const cap = getJobCap(jobId);
      const cur = state.jobs[jobId] || 0;
      const canAdd = Math.min(delta, cap - cur);
      if (canAdd <= 0) return false;
      // 优先从默认岗位抽调，否则从其他非锁定岗位抽调
      let rem = canAdd;
      const donors = [defJob, 'farmer', 'lumberjack', 'quarry', 'miner', 'coal_miner'].filter(id => id !== jobId);
      for (const d of donors) {
        if (rem <= 0) break;
        const take = Math.min(state.jobs[d] || 0, rem);
        if (take > 0) {
          state.jobs[d] -= take;
          state.jobs[jobId] = (state.jobs[jobId] || 0) + take;
          rem -= take;
        }
      }
      if (rem === canAdd) return false;
    } else if (delta < 0) {
      const cur = state.jobs[jobId] || 0;
      const minKeep = jobId === 'soldier' ? getTotalLockedSoldiers() : 0;
      const canSub = Math.min(-delta, Math.max(0, cur - minKeep));
      if (canSub <= 0) return false;
      const target = jobId === defJob ? 'farmer' : defJob;
      if (target === jobId) return false;
      state.jobs[jobId] -= canSub;
      state.jobs[target] = (state.jobs[target] || 0) + canSub;
    }
    syncPopIntegrity();
    renderIndustryPanel(true);
    refreshFastUI();
    return true;
  }

  function setDefaultJob(jobId) {
    const def = DATA.JOB_BY_ID[jobId];
    if (!def || !def.uncapped || !isJobVisible(jobId)) return false;
    state.defaultJob = jobId;
    renderIndustryPanel(true);
    return true;
  }

  // 外敌袭扰
  function startRaid(forced = false) {
    if (state.raid) return false;
    const prof = getProfile();
    const eraKey = Math.max(1, Math.min(3, state.era));
    const list = DATA.RAID_TEMPLATES[eraKey][prof.isAquatic ? 'ocean' : 'land'];
    const tpl = list[Math.floor(Math.random() * list.length)];
    const warnSec = Math.round(16 * getMods().raidWarnMult);
    state.raid = { ...tpl, left: warnSec, total: warnSec, clickPower: 0 };
    addLog(`⚠ 警讯：「${tpl.name}」逼近外围（战力 ${tpl.power}）！`, 'crisis');
    renderRaidBanner();
    return true;
  }

  function repelRaidClick() {
    if (!state.raid) return false;
    state.raid.clickPower = (state.raid.clickPower || 0) + 10;
    AudioFX.tap(340, 0.08, 'sawtooth', 0.04);
    SCENE.spawnInteractiveHint(state.raid.zone, '督战迎敌 +10 战力!', '#fecdd3');
    if (computeArmyPower(true) + state.raid.clickPower >= state.raid.power) {
      finishRaid(true);
    } else {
      renderRaidBanner();
    }
    return true;
  }

  function finishRaid(victory) {
    const r = state.raid;
    if (!r) return;
    state.raid = null;
    if (victory) {
      state.stats.raidsRepelled = (state.stats.raidsRepelled || 0) + 1;
      const lm = getMods().raidLootMult;
      const got = [];
      for (const [k, v] of Object.entries(r.loot || {})) {
        if (!isBaseResUnlocked(k)) continue;
        const amt = Math.round(v * lm);
        addResource(k, amt);
        got.push(`+${amt}${getResName(k)}`);
      }
      AudioFX.chime([523, 659, 784]);
      addLog(`🛡 击退「${r.name}」，缴获：${got.join(' · ') || '全境平安'}！`, 'milestone');
      SCENE.spawnInteractiveHint(r.zone, `击退来敌! ${got[0] || ''}`, '#bbf7d0');
    } else {
      let lossPct = 0.08 * getMods().raidLossMult;
      const fSt = DATA.getBuildingTier('fortress', state).tier.stats;
      const defRed = Math.min(0.65, (state.buildings.fortress || 0) * (fSt.defBonus || 0.20) * 0.4);
      if (state.techs.herbalism) lossPct *= 0.85;
      if (state.techs.phalanx_tactics) lossPct *= 0.85;
      lossPct *= (1 - defRed);
      addResource('food', -Math.round((state.res.food || 0) * lossPct));
      addResource('lumber', -Math.round((state.res.lumber || 0) * lossPct));
      addLog(`⚠ 未能完全拦住「${r.name}」，外围仓储备略有损（-${Math.round(lossPct * 100)}%）。`, 'crisis');
    }
    renderRaidBanner();
    refreshFastUI();
  }

  // =========================================================================
  // 10. 丰富场景热点互动桥（严格独立冷却 6–30s，严禁零原料白送成品！）
  // =========================================================================
  function handleLockedZoneClick(_zoneId) {
    // Zero-spoiler Phase 3: locked zones are completely hidden; keep callback stub for interface compatibility.
  }

  function checkAndStartHotspotCooldown(cdKey, durationSec, zoneId, hx, hy) {
    const rem = state.hotspotCooldowns[cdKey] || 0;
    if (rem > 0.1) {
      SCENE.spawnInteractiveHint(zoneId || 'center', `冷却中 (${Math.ceil(rem)}s)`, '#e7e5e4', hx, hy);
      return false;
    }
    state.hotspotCooldowns[cdKey] = durationSec;
    return true;
  }

  function handleZoneAction(zoneId, actionId, payload) {
    const p = payload || {};
    const hx = typeof p.x === 'number' ? p.x : undefined;
    const hy = typeof p.y === 'number' ? p.y : undefined;
    const prof = getProfile();
    const g = getManualGain('food');

    switch (actionId) {
      case 'inspect_wonder': {
        if (!checkAndStartHotspotCooldown('inspect_wonder', 15, zoneId, hx, hy)) return false;
        const kn = Math.max(4, Math.round(g * (state.era >= 3 ? 4 : 2)));
        if (isBaseResUnlocked('knowledge')) {
          addResource('knowledge', kn);
          SCENE.spawnInteractiveHint(zoneId, `瞻仰奇观 +${kn} ${getResName('knowledge')}`, '#fde047', hx, hy);
        } else {
          addResource('stone', g);
          SCENE.spawnInteractiveHint(zoneId, `勘测圣基 +${g} ${getResName('stone')}`, '#fde047', hx, hy);
        }
        return true;
      }
      case 'stoke_center': {
        if (!checkAndStartHotspotCooldown('stoke_center', 10, zoneId, hx, hy)) return false;
        state.buffs.prod = Math.max(state.buffs.prod, 15);
        addResource('food', g);
        SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? `疏通主礁热泉 +${g} ${getResName('food')}` : `振奋中枢民心 +${g} ${getResName('food')}`, '#fde68a', hx, hy);
        return true;
      }
      case 'craft_bench': {
        if (!checkAndStartHotspotCooldown('craft_bench', 12, zoneId, hx, hy)) return false;
        state.buffs.craft = Math.max(state.buffs.craft, 18);
        addResource('lumber', g);
        SCENE.spawnInteractiveHint(zoneId, `整备工坊 +25%(18s) · +${g}${getResName('lumber')}`, '#fef08a', hx, hy);
        return true;
      }
      case 'visit_market': {
        if (!checkAndStartHotspotCooldown('visit_market', 12, zoneId, hx, hy)) return false;
        if (isBaseResUnlocked('gold')) {
          const goldAmt = Math.max(12, Math.round(g * 4));
          addResource('gold', goldAmt);
          SCENE.spawnInteractiveHint(zoneId, `巡访集市 +${goldAmt} ${getResName('gold')}`, '#fde047', hx, hy);
        } else {
          addResource('food', g);
          SCENE.spawnInteractiveHint(zoneId, `巡访易货 +${g} ${getResName('food')}`, '#fde68a', hx, hy);
        }
        return true;
      }
      case 'collect_tax': {
        if (!checkAndStartHotspotCooldown('collect_tax', 18, zoneId, hx, hy)) return false;
        if (isBaseResUnlocked('gold')) {
          const goldAmt = Math.max(18, Math.round(state.pop * 1.4));
          addResource('gold', goldAmt);
          SCENE.spawnInteractiveHint(zoneId, `巡查税关 +${goldAmt} ${getResName('gold')}`, '#fde047', hx, hy);
        }
        return true;
      }
      case 'hold_festival': {
        if (!checkAndStartHotspotCooldown('hold_festival', 25, zoneId, hx, hy)) return false;
        state.buffs.eventMorale = 25;
        state.buffs.eventMoraleVal = 5;
        SCENE.spawnInteractiveHint(zoneId, '欢聚助威 士气+5%(25s)', '#fde047', hx, hy);
        return true;
      }
      case 'harvest_crop': {
        if (!checkAndStartHotspotCooldown('harvest_crop', 8, zoneId, hx, hy)) return false;
        const amt = Math.round(g * 1.4);
        addResource('food', amt);
        SCENE.spawnInteractiveHint(zoneId, `抢收 +${amt} ${getResName('food')}`, '#bbf7d0', hx, hy);
        return true;
      }
      case 'tend_canal': {
        if (!checkAndStartHotspotCooldown('tend_canal', 15, zoneId, hx, hy)) return false;
        state.buffs.harvest = Math.max(state.buffs.harvest, 20);
        addResource('food', g);
        SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? `疏通暖流渠 +15%(20s)` : `疏通灌溉渠 +15%(20s)`, '#bae6fd', hx, hy);
        return true;
      }
      case 'clear_pest': {
        if (!checkAndStartHotspotCooldown('clear_pest', 12, zoneId, hx, hy)) return false;
        const amt = Math.round(g * 1.6);
        addResource('food', amt);
        SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? `清除噬藻海胆 +${amt}` : `除害护田 +${amt}`, '#86efac', hx, hy);
        return true;
      }
      case 'check_granary': {
        if (!checkAndStartHotspotCooldown('check_granary', 20, zoneId, hx, hy)) return false;
        state.buffs.silo = Math.max(state.buffs.silo, 30);
        addResource('food', g);
        SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? '冷仓保鲜 (30s)' : '粮仓通风防潮 (30s)', '#fef08a', hx, hy);
        return true;
      }
      case 'toggle_mill_wheel': {
        if (!checkAndStartHotspotCooldown('toggle_mill_wheel', 15, zoneId, hx, hy)) return false;
        state.buffs.mill = Math.max(state.buffs.mill, 25);
        SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? '潮汐涡轮加速 (25s)' : '磨坊传动加速 (25s)', '#bae6fd', hx, hy);
        return true;
      }
      case 'gather_industry': {
        if (!checkAndStartHotspotCooldown('gather_industry', 8, zoneId, hx, hy)) return false;
        addResource('lumber', Math.round(g * 1.3));
        SCENE.spawnInteractiveHint(zoneId, `采收 +${Math.round(g * 1.3)} ${getResName('lumber')}`, '#fde68a', hx, hy);
        return true;
      }
      case 'stoke_smelter': {
        if (!checkAndStartHotspotCooldown('stoke_smelter', 15, zoneId, hx, hy)) return false;
        state.buffs.furnace = Math.max(state.buffs.furnace, 20);
        if (isBaseResUnlocked('iron_ore')) addResource('iron_ore', g);
        else if (isBaseResUnlocked('copper')) addResource('copper', g);
        SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? '热泉增压 +15%(20s)' : '鼓风旺炉 +15%(20s)', '#fde047', hx, hy);
        return true;
      }
      case 'pour_masonry': {
        if (!checkAndStartHotspotCooldown('pour_masonry', 14, zoneId, hx, hy)) return false;
        state.buffs.craft = Math.max(state.buffs.craft, 15);
        if (isBaseResUnlocked('stone')) addResource('stone', g);
        SCENE.spawnInteractiveHint(zoneId, `整备砌料 +25%(15s) · +${g}${getResName('stone')}`, '#fed7aa', hx, hy);
        return true;
      }
      case 'mine_cliff': {
        if (!checkAndStartHotspotCooldown('mine_cliff', 8, zoneId, hx, hy)) return false;
        if (isBaseResUnlocked('stone')) addResource('stone', Math.round(g * 1.3));
        if (isBaseResUnlocked('iron_ore')) addResource('iron_ore', g);
        else if (isBaseResUnlocked('copper')) addResource('copper', g);
        SCENE.spawnInteractiveHint(zoneId, `采掘矿崖 +${Math.round(g * 1.3)} ${getResName('stone')}`, '#cbd5e1', hx, hy);
        return true;
      }
      case 'drill_fortress': {
        if (!checkAndStartHotspotCooldown('drill_fortress', 20, zoneId, hx, hy)) return false;
        state.buffs.drill = Math.max(state.buffs.drill, 30);
        SCENE.spawnInteractiveHint(zoneId, '演武整军 军力+14%(30s)!', '#fecdd3', hx, hy);
        return true;
      }
      case 'patrol_river': {
        if (!checkAndStartHotspotCooldown('patrol_river', 10, zoneId, hx, hy)) return false;
        addResource('food', g);
        if (isBaseResUnlocked('furs')) addResource('furs', Math.max(2, Math.round(g * 0.6)));
        SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? `洋流巡弋 +${g}${getResName('food')}` : `巡岸渔猎 +${g}${getResName('food')}`, '#bae6fd', hx, hy);
        return true;
      }
      case 'dispatch_ship': {
        if (!checkAndStartHotspotCooldown('dispatch_ship', 18, zoneId, hx, hy)) return false;
        if (isBaseResUnlocked('gold')) {
          const goldAmt = Math.max(15, Math.round(g * 4));
          addResource('gold', goldAmt);
          SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? `催发洋流商舟 +${goldAmt}${getResName('gold')}` : `催发商船 +${goldAmt}${getResName('gold')}`, '#fde047', hx, hy);
        }
        return true;
      }
      case 'meet_spy': {
        if (!checkAndStartHotspotCooldown('meet_spy', 20, zoneId, hx, hy)) return false;
        if (isBaseResUnlocked('knowledge')) {
          const kn = Math.max(8, Math.round(g * 3));
          addResource('knowledge', kn);
          SCENE.spawnInteractiveHint(zoneId, `密探回报 +${kn}${getResName('knowledge')}`, '#99f6e4', hx, hy);
        }
        return true;
      }
      case 'observe_stars': {
        if (!checkAndStartHotspotCooldown('observe_stars', 15, zoneId, hx, hy)) return false;
        state.buffs.research = Math.max(state.buffs.research, 25);
        if (isBaseResUnlocked('knowledge')) addResource('knowledge', Math.max(12, Math.round(g * 4)));
        SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? '晶镜观潮 博物+20%(25s)' : '星象观测 科学+20%(25s)', '#99f6e4', hx, hy);
        return true;
      }
      case 'debate_academy': {
        if (!checkAndStartHotspotCooldown('debate_academy', 18, zoneId, hx, hy)) return false;
        if (isBaseResUnlocked('knowledge')) {
          const kn = Math.max(15, Math.round(g * 5));
          addResource('knowledge', kn);
          SCENE.spawnInteractiveHint(zoneId, `格物辩论 +${kn}${getResName('knowledge')}`, '#99f6e4', hx, hy);
        }
        return true;
      }
      case 'press_books': {
        if (!checkAndStartHotspotCooldown('press_books', 18, zoneId, hx, hy)) return false;
        state.buffs.research = Math.max(state.buffs.research, 25);
        SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? '声纹铭印 博物+20%(25s)' : '活字刊印 科学+20%(25s)', '#fde68a', hx, hy);
        return true;
      }
      case 'repel_raid': {
        return repelRaidClick();
      }
      case 'inspire_villager': {
        if (!checkAndStartHotspotCooldown('inspire_villager', 10, zoneId, hx, hy)) return false;
        // 严禁零原料白送成品！提供局部效率鼓舞 + 少量基础原料
        state.buffs.craft = Math.max(state.buffs.craft, 12);
        addResource('lumber', Math.max(2, Math.round(g * 0.7)));
        SCENE.spawnInteractiveHint(zoneId, `鼓舞百工 +25%(12s) · +${Math.max(2, Math.round(g * 0.7))}${getResName('lumber')}`, '#fef08a', hx, hy);
        return true;
      }
      case 'scout_frontier': {
        if (!checkAndStartHotspotCooldown('scout_frontier', 8, zoneId, hx, hy)) return false;
        if (isBaseResUnlocked('knowledge')) {
          const kn = Math.max(3, Math.round(g * 1.1));
          addResource('knowledge', kn);
          SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? `测绘暗流迷雾 +${kn}${getResName('knowledge')}` : `勘察迷雾边疆 +${kn}${getResName('knowledge')}`, '#bae6fd', hx, hy);
        } else {
          addResource('food', Math.max(2, Math.round(g * 0.8)));
          SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? `探寻外海礁缘 +${Math.max(2, Math.round(g * 0.8))}${getResName('food')}` : `探寻边疆荒野 +${Math.max(2, Math.round(g * 0.8))}${getResName('food')}`, '#fde68a', hx, hy);
        }
        return true;
      }
      case 'open_neighbor_diplo': {
        const nbId = p.neighborId;
        const canDiplo = state.era >= 2 || !!state.techs.diplomacy || !!state.techs.city_charter;
        if (!canDiplo) {
          showToast(prof.isAquatic ? '需步入深海青铜时代并建立礁邦宪章后，方可与邻礁开展正式外交。' : '需步入青铜时代并开启城邦外交后，方可与邻邦正式建交。');
          return true;
        }
        switchTab('civic');
        renderAllPanels(true);
        if (nbId && typeof document !== 'undefined') {
          const card = document.querySelector(`[data-neighbor-id="${nbId}"]`);
          if (card) {
            try { card.scrollIntoView({ behavior: 'smooth', block: 'center' }); } catch (_) { /* ignore */ }
            card.classList.add('ring-2', 'ring-amber-500', 'bg-amber-50/70');
            setTimeout(() => {
              card.classList.remove('ring-2', 'ring-amber-500', 'bg-amber-50/70');
            }, 1800);
          }
        }
        AudioFX.tap(560, 0.05, 'triangle', 0.03);
        return true;
      }
      case 'sail_trade_fleet': {
        if (!checkAndStartHotspotCooldown('sail_trade_fleet', 16, zoneId, hx, hy)) return false;
        if (isBaseResUnlocked('gold')) {
          const goldAmt = Math.max(16, Math.round(g * 4.2));
          addResource('gold', goldAmt);
          SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? `深海航队返航 +${goldAmt}${getResName('gold')}` : `远洋商队返航 +${goldAmt}${getResName('gold')}`, '#fde047', hx, hy);
        } else {
          const amt = Math.max(3, Math.round(g * 1.2));
          addResource('food', amt);
          addResource('lumber', Math.max(2, Math.round(g * 0.8)));
          SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? `洋流航运补给 +${amt}${getResName('food')}` : `近海航运补给 +${amt}${getResName('food')}`, '#bae6fd', hx, hy);
        }
        return true;
      }
      case 'harvest_sea_bounty': {
        if (!checkAndStartHotspotCooldown('harvest_sea_bounty', 10, zoneId, hx, hy)) return false;
        const foodAmt = Math.max(3, Math.round(g * 1.3));
        addResource('food', foodAmt);
        if (isBaseResUnlocked('iron_ore')) addResource('iron_ore', Math.max(1, Math.round(g * 0.5)));
        else if (isBaseResUnlocked('copper')) addResource('copper', Math.max(1, Math.round(g * 0.6)));
        else if (isBaseResUnlocked('stone')) addResource('stone', Math.max(1, Math.round(g * 0.6)));
        SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? `采收洋流富矿 +${foodAmt}${getResName('food')}` : `收获外海渔获 +${foodAmt}${getResName('food')}`, '#99f6e4', hx, hy);
        return true;
      }
      case 'fell_wild_tree': {
        if (!checkAndStartHotspotCooldown('fell_wild_tree', 6, zoneId, hx, hy)) return false;
        const amt = Math.max(2, Math.round(g * 1.15));
        addResource('lumber', amt);
        SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? `采割巨藻开荒 +${amt}${getResName('lumber')}` : `伐木拓荒 +${amt}${getResName('lumber')}`, '#fde68a', p.wx, p.wy);
        return true;
      }
      case 'stoke_capital_hearth': {
        if (!checkAndStartHotspotCooldown('stoke_capital_hearth', 12, zoneId, hx, hy)) return false;
        state.buffs.prod = Math.max(state.buffs.prod, 15);
        addResource('food', g);
        SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? `疏通主礁热泉 +15%(15s) · +${g}${getResName('food')}` : `添柴旺火 +15%(15s) · +${g}${getResName('food')}`, '#fde047', p.wx, p.wy);
        return true;
      }
      case 'inspect_city_wall': {
        if (!checkAndStartHotspotCooldown('inspect_city_wall', 16, zoneId, hx, hy)) return false;
        state.buffs.drill = Math.max(state.buffs.drill, 20);
        SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? '巡检礁壁防线 军力+14%(20s)' : '巡视石砌城防 军力+14%(20s)', '#bae6fd', p.wx, p.wy);
        return true;
      }
      case 'interior_forge_stoke': {
        if (!checkAndStartHotspotCooldown('interior_forge_stoke', 14, zoneId, hx, hy)) return false;
        state.buffs.furnace = Math.max(state.buffs.furnace, 22);
        state.buffs.craft = Math.max(state.buffs.craft, 15);
        if (isBaseResUnlocked('iron_ore')) addResource('iron_ore', Math.max(2, Math.round(g * 0.9)));
        else if (isBaseResUnlocked('copper')) addResource('copper', Math.max(2, Math.round(g * 0.9)));
        else addResource('stone', Math.max(2, Math.round(g * 0.9)));
        SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? '热液柱增压 熔铸+15%(22s)' : '鼓风提温 冶炼+15%(22s)', '#fde047', hx, hy);
        return true;
      }
      case 'interior_academy_study': {
        if (!checkAndStartHotspotCooldown('interior_academy_study', 15, zoneId, hx, hy)) return false;
        state.buffs.research = Math.max(state.buffs.research, 22);
        if (isBaseResUnlocked('knowledge')) {
          const kn = Math.max(6, Math.round(g * (state.era >= 3 ? 3.5 : 2.0)));
          addResource('knowledge', kn);
          SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? `校准声纹星图 +${kn}${getResName('knowledge')}` : `校准星盘研读 +${kn}${getResName('knowledge')}`, '#99f6e4', hx, hy);
        } else {
          addResource('food', g);
          SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? '整理礁石刻记 研学鼓舞(22s)' : '整理卷宗典籍 研学鼓舞(22s)', '#fef08a', hx, hy);
        }
        return true;
      }
      case 'interior_harbor_audit': {
        if (!checkAndStartHotspotCooldown('interior_harbor_audit', 16, zoneId, hx, hy)) return false;
        state.buffs.craft = Math.max(state.buffs.craft, 15);
        if (isBaseResUnlocked('gold')) {
          const goldAmt = Math.max(15, Math.round(g * 3.8));
          addResource('gold', goldAmt);
          SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? `核验洋流货单 +${goldAmt}${getResName('gold')}` : `核验商栈货账 +${goldAmt}${getResName('gold')}`, '#fde047', hx, hy);
        } else {
          addResource('lumber', Math.max(2, Math.round(g * 1.1)));
          SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? `调拨礁港物资 +${Math.max(2, Math.round(g * 1.1))}${getResName('lumber')}` : `清点商栈建材 +${Math.max(2, Math.round(g * 1.1))}${getResName('lumber')}`, '#fef08a', hx, hy);
        }
        return true;
      }
      case 'interior_hall_council': {
        if (!checkAndStartHotspotCooldown('interior_hall_council', 22, zoneId, hx, hy)) return false;
        state.buffs.eventMorale = 25;
        state.buffs.eventMoraleVal = 5;
        state.buffs.prod = Math.max(state.buffs.prod, 15);
        SCENE.spawnInteractiveHint(zoneId, prof.isAquatic ? '潮汐共鸣议事 士气+5%(25s)' : '大殿议事鼓舞 士气+5%(25s)', '#fde047', hx, hy);
        return true;
      }
      default:
        return false;
    }
  }

  // =========================================================================
  // 11. 时代筛选交互抉择事件系统（36 事件：12 石器 + 12 青铜 + 12 铁器）
  // =========================================================================
  function pickEligibleEvent(forcedId) {
    if (forcedId && DATA.DILEMMA_BY_ID[forcedId]) return DATA.DILEMMA_BY_ID[forcedId];
    const pool = DATA.DILEMMA_EVENTS.filter(ev => {
      if (ev.era !== state.era) return false;
      if (ev.minPop && state.pop < ev.minPop) return false;
      if (ev.reqTech && !state.techs[ev.reqTech]) return false;
      return true;
    });
    if (!pool.length) return null;
    const unseen = pool.filter(ev => !state.seenEvents.includes(ev.id));
    const list = unseen.length ? unseen : pool;
    return list[Math.floor(Math.random() * list.length)];
  }

  function triggerEvent(forcedId) {
    const ev = pickEligibleEvent(forcedId);
    if (!ev) return false;
    state.activeEvent = { id: ev.id, spawnedAt: state.totalPlaySec };
    if (!state.seenEvents.includes(ev.id)) state.seenEvents.push(ev.id);
    if (state.seenEvents.length > 24) state.seenEvents.shift();
    const prof = getProfile();
    const view = DATA.getDilemmaEventDisplay(ev, prof);
    AudioFX.chime([587, 740]);
    addLog(`⚡ 文明抉择「${view.title}」已触发，请点击顶栏金色按钮裁定！`, 'milestone');
    SCENE.spawnInteractiveHint('center', view.title, (prof && prof.isAquatic) ? '#67e8f9' : '#fde047');
    refreshFastUI();
    return true;
  }

  function closeEventModal() {
    const m = document.getElementById('eventModal');
    if (m) { m.classList.add('hidden'); m.classList.remove('flex'); }
  }

  function openEventModal() {
    if (!state.activeEvent) return false;
    const ev = DATA.DILEMMA_BY_ID[state.activeEvent.id];
    if (!ev) return false;
    const view = DATA.getDilemmaEventDisplay(ev, getProfile());
    const m = document.getElementById('eventModal');
    if (!m) return false;

    const tagEl = document.getElementById('eventModalTag');
    const titleEl = document.getElementById('eventModalTitle');
    const descEl = document.getElementById('eventModalDesc');
    const choicesEl = document.getElementById('eventModalChoices');
    if (tagEl) tagEl.textContent = view.tag;
    if (titleEl) titleEl.textContent = view.title;
    if (descEl) descEl.textContent = view.desc;

    if (choicesEl) {
      choicesEl.innerHTML = '';
      view.choices.forEach((ch, idx) => {
        const affordable = !ch.cost || canAfford(ch.cost);
        const btn = document.createElement('button');
        btn.className = 'sf-event-option';
        btn.disabled = !affordable;
        btn.innerHTML = `
          <div class="flex items-center justify-between gap-2">
            <span class="text-sm font-bold text-stone-900">${ch.label}</span>
            ${ch.cost ? `<span class="text-xs mono">${formatCostInline(ch.cost)}</span>` : '<span class="text-xs text-teal-700 font-semibold">零耗费</span>'}
          </div>
          <div class="text-xs text-stone-600 mt-1">${ch.hint}</div>
        `;
        btn.addEventListener('click', () => resolveEventChoice(idx));
        choicesEl.appendChild(btn);
      });
    }
    m.classList.remove('hidden');
    m.classList.add('flex');
    return true;
  }

  function resolveEventChoice(choiceIdx) {
    if (!state.activeEvent) return false;
    const ev = DATA.DILEMMA_BY_ID[state.activeEvent.id];
    if (!ev || !ev.choices[choiceIdx]) return false;
    const view = DATA.getDilemmaEventDisplay(ev, getProfile());
    const ch = view.choices[choiceIdx];
    if (ch.cost && !spendCost(ch.cost)) return false;

    const fx = ch.effects || {};
    let grantedAnyRes = false;
    if (fx.res) {
      for (const [k, v] of Object.entries(fx.res)) {
        if (isBaseResUnlocked(k)) { addResource(k, v); grantedAnyRes = true; }
      }
    }
    if (!grantedAnyRes && fx.fallbackRes) {
      for (const [k, v] of Object.entries(fx.fallbackRes)) {
        if (isBaseResUnlocked(k)) addResource(k, v);
      }
    }
    if (fx.crafts) {
      for (const [k, v] of Object.entries(fx.crafts)) {
        if (isCraftUnlocked(k)) addResource(k, v);
      }
    }
    if (fx.addPopOrBuff) {
      if (state.pop < getPopCap()) {
        state.pop += 1;
        syncPopIntegrity();
      } else if (fx.moraleDelta) {
        state.buffs.eventMorale = fx.moraleSec || 60;
        state.buffs.eventMoraleVal = fx.moraleDelta;
      }
    } else if (fx.moraleDelta) {
      state.buffs.eventMorale = fx.moraleSec || 45;
      state.buffs.eventMoraleVal = fx.moraleDelta;
    }
    if (fx.popProgress) {
      state.popProgress += fx.popProgress;
      if (state.popProgress >= 1 && state.pop < getPopCap()) {
        state.popProgress -= 1;
        state.pop += 1;
        syncPopIntegrity();
      }
    }
    if (fx.buffs) {
      for (const [bk, sec] of Object.entries(fx.buffs)) {
        state.buffs[bk] = Math.max(state.buffs[bk] || 0, sec);
      }
    }
    if (fx.relAll || fx.intelAll || fx.hstlAll || fx.unrestAll) {
      for (const nb of DATA.NEIGHBORS) {
        const st = state.neighbors[nb.id];
        if (!st) continue;
        if (fx.relAll) st.rel = Math.min(100, (st.rel || 50) + fx.relAll);
        if (fx.intelAll) st.intel = Math.min(3, (st.intel || 0) + fx.intelAll);
        if (fx.hstlAll && !['occupied', 'annexed', 'purchased'].includes(st.status)) st.hstl = Math.max(0, (st.hstl || 40) + fx.hstlAll);
        if (fx.unrestAll && !['occupied', 'annexed', 'purchased'].includes(st.status)) st.unrest = Math.min(60, (st.unrest || 10) + fx.unrestAll);
      }
    }

    state.activeEvent = null;
    closeEventModal();
    AudioFX.chime([523, 659]);
    addLog(`📜 抉择「${view.title}」→ ${ch.label}`, 'milestone');
    renderAllPanels(true);
    return true;
  }

  // =========================================================================
  // 12. 通关仪式、跨时代存档与史前继承
  // =========================================================================
  function buildCivHandoff() {
    const sp = SHARED.getSpeciesById(state.origin.speciesId);
    const prof = getProfile();
    return {
      version: 1,
      from: 'civ_unified',
      eraCompleted: 3,
      speciesId: state.origin.speciesId,
      speciesName: sp ? sp.name : state.origin.speciesName,
      habitat: state.origin.habitat,
      imprints: state.origin.imprints || [],
      crisesSurvived: state.origin.crisesSurvived || [],
      pop: state.pop,
      wonders: { ...state.wonders },
      doctrines: { ...state.doctrines },
      gov: state.gov,
      unified: !!state.unified,
      eraTimestamps: { ...state.eraTimestamps },
      totalPlaySec: Math.round(state.totalPlaySec),
      era3WonderStage: state.wonders.iron || 0,
      era3WonderName: DATA.getWonderDisplay('iron', prof).name
    };
  }

  function completeCivilization() {
    state.completed = true;
    state.eraTimestamps.done = Math.round(state.totalPlaySec);
    const handoff = buildCivHandoff();
    try {
      localStorage.setItem(CIV_HANDOFF_KEY, JSON.stringify(handoff));
      localStorage.setItem(ERA3_HANDOFF_KEY, JSON.stringify(handoff));
    } catch (_) {}
    saveGame();
    AudioFX.chime([523, 659, 784, 1046]);
    addLog('🌟 达成石器 → 青铜 → 铁器三时代连贯大圆满！工业黎明盛典开启！', 'milestone');
    openCeremonyModal();
  }

  function openCeremonyModal() {
    const m = document.getElementById('ceremonyModal');
    if (!m) return;
    const sp = SHARED.getSpeciesById(state.origin.speciesId);
    const prof = getProfile();
    const titleEl = document.getElementById('ceremonyTitle');
    const descEl = document.getElementById('ceremonyDesc');
    const statsEl = document.getElementById('ceremonyStats');
    const legacyEl = document.getElementById('ceremonyLegacy');

    if (titleEl) titleEl.textContent = `${sp ? sp.name : '智慧生命'} · 工业纪元黎明`;
    if (descEl) {
      const hasIronW = (state.wonders.iron || 0) >= 4;
      descEl.textContent = prof.isAquatic
        ? `从第一座浅礁营心到双轴热泉高炉${hasIronW ? '与钢骨观测穹顶' : '与双级循环热泉动力机'}，你的海国全程一脉相承、永未中断，此刻超压动力轰鸣响彻海渊！`
        : `从第一簇可控火塘到汉代水排双轴高炉${hasIronW ? '与旋转钢铁灯塔' : '与瓦特分离冷凝蒸汽机'}，你的文明全程一脉相承、永未清零，此刻蒸汽初鸣响彻大陆！`;
    }
    if (statsEl) {
      const mins = Math.max(1, Math.round(state.totalPlaySec / 60));
      const techCnt = Object.keys(state.techs).filter(k => state.techs[k]).length;
      statsEl.innerHTML = `
        <div><div class="text-stone-500">最终人口</div><div class="font-bold mono text-teal-800">${state.pop} / ${getPopCap()}</div></div>
        <div><div class="text-stone-500">可选奇观</div><div class="font-bold mono text-amber-800">石${state.wonders.stone} 青${state.wonders.bronze} 铁${state.wonders.iron}</div></div>
        <div><div class="text-stone-500">科技突破</div><div class="font-bold mono text-slate-800">${techCnt} / ${DATA.TECHS.length}</div></div>
        <div><div class="text-stone-500">演化历时</div><div class="font-bold mono text-stone-800">${mins} 分钟</div></div>
      `;
    }
    if (legacyEl) {
      const pickedDocs = DATA.DOCTRINES.filter(f => state.doctrines[f.id]).map(f => {
        const ch = f.choices.find(c => c.id === state.doctrines[f.id]);
        return ch ? DATA.getDoctrineChoiceDisplay(ch, prof).name : '';
      }).filter(Boolean);
      legacyEl.innerHTML = `
        <div class="font-bold text-amber-950">文明传承印记（已写入 starfire_civ_handoff）</div>
        <div>最终政体：<strong>${DATA.getGovDisplay(DATA.GOV_BY_ID[state.gov], prof).name}</strong>${state.unified ? ' · 👑 已实现大一统' : ''}</div>
        <div>永久理念：${pickedDocs.length ? pickedDocs.join(' · ') : '自由演进'}</div>
      `;
    }
    m.classList.remove('hidden');
    m.classList.add('flex');
  }

  function encodeJsonBase64(obj) {
    try { return btoa(unescape(encodeURIComponent(JSON.stringify(obj)))); } catch (_) { return ''; }
  }

  function decodeJsonBase64(str) {
    try { return JSON.parse(decodeURIComponent(escape(atob(String(str || '').trim())))); } catch (_) { return null; }
  }

  function saveGame() {
    try {
      localStorage.setItem(SAVE_KEY, JSON.stringify({ ...state, savedAt: Date.now() }));
    } catch (_) {}
  }

  function hydrateSave(raw) {
    if (!raw || typeof raw !== 'object' || !raw.origin) return false;
    const base = createFreshState(raw.origin);
    state = {
      ...base,
      ...raw,
      origin: SHARED.normalizeOrigin(raw.origin, raw.origin.source) || base.origin,
      res: { ...base.res, ...(raw.res || {}) },
      crafts: { ...base.crafts, ...(raw.crafts || {}) },
      buildings: { ...base.buildings, ...(raw.buildings || {}) },
      jobs: { ...base.jobs, ...(raw.jobs || {}) },
      techs: { ...(raw.techs || {}) },
      wonders: { ...base.wonders, ...(raw.wonders || {}) },
      doctrines: { ...(raw.doctrines || {}) },
      tradeRoutes: { ...base.tradeRoutes, ...(raw.tradeRoutes || {}) },
      neighbors: (() => {
        const out = createFreshNeighbors();
        for (const k of Object.keys(out)) {
          if (raw.neighbors && raw.neighbors[k]) out[k] = { ...out[k], ...raw.neighbors[k] };
        }
        return out;
      })(),
      furnace: { ...base.furnace, ...(raw.furnace || {}) },
      power: {
        ...base.power,
        ...(raw.power || {}),
        modules: { ...base.power.modules, ...((raw.power && raw.power.modules) || {}) }
      },
      buffs: { ...base.buffs, ...(raw.buffs || {}) },
      eraTimestamps: { ...base.eraTimestamps, ...(raw.eraTimestamps || {}) },
      stats: { ...base.stats, ...(raw.stats || {}) },
      queue: Array.isArray(raw.queue) ? raw.queue.slice(0, 15) : [],
      seenEvents: Array.isArray(raw.seenEvents) ? raw.seenEvents.slice(0, 30) : [],
      logs: Array.isArray(raw.logs) ? raw.logs.slice(0, 60) : []
    };
    state.pop = Math.max(1, Math.floor(state.pop || 0));
    cachedOriginKey = '';
    syncFurnaceSlots();
    syncPowerSlots();
    syncPopIntegrity();
    if (SCENE.resetProgressionTracker) SCENE.resetProgressionTracker();
    return true;
  }

  function loadSavedGame() {
    try {
      const s = localStorage.getItem(SAVE_KEY);
      if (!s) return false;
      return hydrateSave(JSON.parse(s));
    } catch (_) { return false; }
  }

  function detectEra0Origin() {
    try {
      const h = localStorage.getItem(ERA0_HANDOFF_KEY);
      if (h) {
        const norm = SHARED.normalizeOrigin(JSON.parse(h), 'era0_handoff');
        if (norm) return norm;
      }
      const s0 = localStorage.getItem(ERA0_SAVE_KEY);
      if (s0) {
        const norm = SHARED.normalizeOrigin(JSON.parse(s0), 'era0_save');
        if (norm) return norm;
      }
    } catch (_) {}
    return null;
  }

  // 快速体验快照（支持 ?preview=bronze 与 ?preview=iron）
  function buildPreviewState(previewEra, origin) {
    const st = createFreshState(origin);
    if (previewEra === 'bronze' || previewEra === 'iron') {
      for (const t of DATA.TECHS) if (t.era === 1) st.techs[t.id] = true;
      st.era = 2;
      st.wonders.stone = 4;
      st.doctrines.stone_subsistence = 'agrarian_settle';
      st.doctrines.stone_ethos = 'artisan_craft';
      Object.assign(st.buildings, {
        housing: 6, mansion: 2, farm: 5, granary: 3, shed: 3, workshop: 2,
        market: 1, metal_mine: 2, smelter: 1, library: 4, lumber_camp: 2,
        quarry_pit: 2, hunting_camp: 1, pasture: 1, weaver: 1, irrigation: 1,
        culture: 1, fortress: 1
      });
      st.pop = 20;
      st.jobs = { farmer: 6, lumberjack: 3, quarry: 3, miner: 2, coal_miner: 0, smelter: 0, artisan: 2, banker: 0, scholar: 3, soldier: 1 };
      Object.assign(st.res, { food: 420, lumber: 320, stone: 340, furs: 140, knowledge: 380, copper: 210 });
      Object.assign(st.crafts, { tools: 20, fabric: 18, masonry: 24 });
    }
    if (previewEra === 'iron') {
      for (const t of DATA.TECHS) if (t.era <= 2) st.techs[t.id] = true;
      st.era = 3;
      st.wonders.bronze = 4;
      st.gov = 'democracy';
      st.doctrines.bronze_expansion = 'maritime_commerce';
      st.doctrines.bronze_order = 'codified_law';
      Object.assign(st.buildings, {
        housing: 8, mansion: 4, farm: 6, granary: 4, shed: 4, workshop: 3,
        market: 2, metal_mine: 4, smelter: 3, library: 6, lumber_camp: 3,
        quarry_pit: 3, hunting_camp: 2, pasture: 2, weaver: 2, irrigation: 2,
        culture: 2, fortress: 2, treasury_bank: 2, harbor_wharf: 2, sun_temple: 1
      });
      st.pop = 44;
      st.jobs = { farmer: 12, lumberjack: 5, quarry: 5, miner: 6, coal_miner: 0, smelter: 4, artisan: 3, banker: 3, scholar: 4, soldier: 2 };
      Object.assign(st.res, { food: 950, lumber: 820, stone: 900, furs: 260, knowledge: 2600, copper: 540, tin: 340, gold: 1800 });
      Object.assign(st.crafts, { tools: 45, fabric: 42, masonry: 65, bronze: 70 });
    }
    return st;
  }

  // =========================================================================
  // 13. 悬浮详卡集成（window.STARFIRE_TOOLTIP + 右侧指南栏同步）
  // =========================================================================
  function setHoverBox(info, ptrX, ptrY) {
    const tip = window.STARFIRE_TOOLTIP;
    const tEl = document.getElementById('hoverTitle');
    const tagEl = document.getElementById('hoverTag');
    const dEl = document.getElementById('hoverDesc');
    const mEl = document.getElementById('hoverMeta');
    if (!info) {
      if (tip) tip.hide();
      return;
    }
    if (tEl) tEl.textContent = info.title || '文明指南';
    if (tagEl) tagEl.textContent = info.tag || getEraInfo().name;
    if (dEl) dEl.textContent = info.desc || '';
    if (mEl) mEl.textContent = info.extra || info.effect || '';
    if (tip) tip.show(info, ptrX, ptrY);
  }

  function bindHover(el, key, infoFn) {
    if (!el) return;
    el.addEventListener('mouseenter', (e) => {
      hoveredKey = key;
      hoveredFn = infoFn;
      setHoverBox(infoFn(), e.clientX, e.clientY);
    });
    el.addEventListener('mousemove', (e) => {
      if (hoveredKey === key && hoveredFn) {
        const tip = window.STARFIRE_TOOLTIP;
        if (tip && !tip.isActive()) setHoverBox(hoveredFn(), e.clientX, e.clientY);
      }
    });
    el.addEventListener('mouseleave', () => {
      if (hoveredKey === key) {
        hoveredKey = null;
        hoveredFn = null;
        setHoverBox(null);
      }
    });
  }

  // =========================================================================
  // 14. 持久 DOM 签名渲染器（严禁 100ms 暴力销毁重建按钮！）
  // =========================================================================
  let baseResSig = '';
  let craftResSig = '';
  let wonderSig = '';
  let buildCatBarSig = '';
  let buildSig = '';
  let quickTechSig = '';
  let jobsSig = '';
  let powerModSig = '';
  let scoutSig = '';
  let barterSig = '';
  let govSig = '';
  let marketSig = '';
  let routesSig = '';
  let neighborsSig = '';
  let techTreeSig = '';
  let doctrinesSig = '';
  let traitsSig = '';

  function resetAllUISignatures() {
    baseResSig = craftResSig = wonderSig = buildCatBarSig = buildSig = quickTechSig = '';
    jobsSig = powerModSig = scoutSig = barterSig = govSig = marketSig = '';
    routesSig = neighborsSig = techTreeSig = doctrinesSig = traitsSig = '';
  }

  function computeEraProgressPct() {
    if (state.completed) return 100;
    const coreTechs = DATA.TECHS.filter(t => !t.optionalWonder);
    const done = coreTechs.filter(t => state.techs[t.id]).length;
    return Math.min(99, Math.round((done / Math.max(1, coreTechs.length)) * 100));
  }

  function getNextGoalHint() {
    const prof = getProfile();
    const availCore = DATA.TECHS.find(t => !t.optionalWonder && isTechAvailable(t) && areTechExtraReqsMet(t));
    if (availCore) {
      const tv = getTechView(availCore);
      return `下一步：${tv.goalHint || `研究「${tv.name}」`}`;
    }
    const blocked = DATA.TECHS.find(t => isTechAvailable(t) && !areTechExtraReqsMet(t));
    if (blocked) {
      const tv = getTechView(blocked);
      return `晋升条件：${getTechExtraReqText(blocked)} → 「${tv.name}」`;
    }
    const availOpt = DATA.TECHS.find(t => t.optionalWonder && isTechAvailable(t) && areTechExtraReqsMet(t));
    if (availOpt) {
      const tv = getTechView(availOpt);
      return `可选奇观：${tv.goalHint || `研究「${tv.name}」`}`;
    }
    const wk = getActiveWonderKey();
    if (wk) {
      const wd = DATA.getWonderDisplay(wk, prof);
      return `可选奇观：推进「${wd.name}」至 ${(state.wonders[wk] || 0) + 1}/4 阶`;
    }
    if (state.completed) return '🌟 三时代大圆满达成！可继续扩建你的伟大文明。';
    return '稳步建设建筑、分配人口并推进科技树。';
  }

  function renderBaseResources() {
    const list = document.getElementById('baseResourceList');
    if (!list) return;
    const unlocked = DATA.BASE_RESOURCES.filter(r => isBaseResUnlocked(r.id));
    const sig = unlocked.map(r => r.id).join(',') + '|' + originSig(state.origin);
    if (sig !== baseResSig) {
      baseResSig = sig;
      list.innerHTML = '';
      for (const r of unlocked) {
        const row = document.createElement('div');
        row.dataset.resRow = r.id;
        row.className = 'rounded-md bg-white/90 border border-stone-300 px-2 py-1 text-xs cursor-help transition';
        row.innerHTML = `
          <div class="flex items-center justify-between gap-1">
            <span class="font-bold ${r.textCls} truncate" data-rname="${r.id}">${getResName(r.id)}</span>
            <span class="mono font-bold text-stone-800 shrink-0" data-rval="${r.id}">0/0</span>
          </div>
          <div class="flex items-center justify-between gap-1 mt-0.5">
            <div class="flex-1 h-1.5 bg-stone-200 rounded-full overflow-hidden">
              <div data-rbar="${r.id}" class="h-full ${r.barCls} transition-all duration-150" style="width:0%"></div>
            </div>
            <span class="mono text-xs text-stone-600 shrink-0 min-w-[54px] text-right" data-rrate="${r.id}">0/s</span>
          </div>
        `;
        bindHover(row, 'res_' + r.id, () => {
          const cap = getResourceCap(r.id);
          const rate = (lastRates && lastRates.base[r.id]) || 0;
          return {
            title: getResName(r.id),
            tag: `${fmt(state.res[r.id] || 0)} / ${fmt(cap)}`,
            desc: getProfile().resDescs[r.id] || r.desc,
            effect: `当前净变化：${fmtRate(rate)}`
          };
        });
        list.appendChild(row);
      }
    }

    const rates = lastRates || computeRates();
    for (const r of unlocked) {
      const val = state.res[r.id] || 0;
      const cap = getResourceCap(r.id);
      const rate = rates.base[r.id] || 0;
      const pct = cap > 0 ? Math.min(100, Math.round((val / cap) * 100)) : 0;
      const row = list.querySelector(`[data-res-row="${r.id}"]`);
      const vEl = list.querySelector(`[data-rval="${r.id}"]`);
      const bEl = list.querySelector(`[data-rbar="${r.id}"]`);
      const rtEl = list.querySelector(`[data-rrate="${r.id}"]`);
      if (vEl) vEl.textContent = `${fmt(val)}/${fmt(cap)}`;
      if (bEl) bEl.style.width = pct + '%';
      if (rtEl) {
        rtEl.textContent = fmtRate(rate);
        rtEl.className = `mono text-xs shrink-0 min-w-[54px] text-right ${rate < -0.01 ? 'text-rose-700 font-bold' : (rate > 0.01 ? 'text-teal-800' : 'text-stone-500')}`;
      }
      if (row) row.classList.toggle('cap-near', pct >= 95);
    }
  }

  function renderCraftResources() {
    const sec = document.getElementById('craftSection');
    const list = document.getElementById('craftResourceList');
    if (!sec || !list) return;
    const unlocked = DATA.CRAFT_RESOURCES.filter(c => isCraftUnlocked(c.id));
    sec.classList.toggle('hidden', unlocked.length === 0);
    if (!unlocked.length) return;

    const sig = unlocked.map(c => `${c.id}:${DATA.getCraftDisplay(c.id, state, getProfile()).eraLevel}`).join(',') + '|' + originSig(state.origin);
    if (sig !== craftResSig) {
      craftResSig = sig;
      list.innerHTML = '';
      for (const c of unlocked) {
        const cd = DATA.getCraftDisplay(c.id, state, getProfile());
        const row = document.createElement('div');
        row.dataset.craftRow = c.id;
        row.className = 'rounded-md bg-white/92 border border-stone-300 px-2 py-1 text-xs flex items-center justify-between gap-1.5 cursor-help';
        row.innerHTML = `
          <div class="min-w-0">
            <div class="flex items-center gap-1">
              <span class="font-bold ${c.textCls} truncate">${cd.icon} ${cd.name}</span>
              <span class="mono font-bold text-stone-900" data-cval="${c.id}">0</span>
            </div>
            <div class="mono text-xs text-teal-800" data-crate="${c.id}">0/s</div>
          </div>
          <div class="flex items-center gap-1 shrink-0">
            <button data-craft1="${c.id}" class="px-1.5 py-0.5 rounded bg-amber-100 hover:bg-amber-200 border border-amber-400 text-amber-950 font-bold text-xs disabled:opacity-40">+1</button>
            <button data-craft5="${c.id}" class="px-1.5 py-0.5 rounded bg-stone-100 hover:bg-stone-200 border border-stone-300 text-stone-800 font-bold text-xs disabled:opacity-40">+5</button>
          </div>
        `;
        row.querySelector(`[data-craft1="${c.id}"]`).addEventListener('click', (e) => { e.stopPropagation(); craftManual(c.id, 1); });
        row.querySelector(`[data-craft5="${c.id}"]`).addEventListener('click', (e) => { e.stopPropagation(); craftManual(c.id, 5); });
        bindHover(row, 'craft_' + c.id, () => {
          const curCd = DATA.getCraftDisplay(c.id, state, getProfile());
          const y = computeCraftYieldMult(c.id);
          return {
            title: `${curCd.icon} ${curCd.name}`,
            tag: `转化 ×${y.toFixed(2)}`,
            desc: curCd.desc,
            costHtml: `单次配方：${formatCostInline(c.recipe)}`,
            extra: c.id === 'steel' ? '推荐由双轴高炉「精钢冶炼槽」自动持续冶炼！' : '可点击 +1/+5 即时制造，或分配工匠/炉工按原料自动加工。'
          };
        });
        list.appendChild(row);
      }
    }

    const rates = lastRates || computeRates();
    for (const c of unlocked) {
      const vEl = list.querySelector(`[data-cval="${c.id}"]`);
      const rEl = list.querySelector(`[data-crate="${c.id}"]`);
      const b1 = list.querySelector(`[data-craft1="${c.id}"]`);
      const b5 = list.querySelector(`[data-craft5="${c.id}"]`);
      if (vEl) vEl.textContent = fmt(state.crafts[c.id] || 0);
      if (rEl) rEl.textContent = fmtRate(rates.crafts[c.id] || 0);
      const ok1 = canAfford(c.recipe);
      if (b1) b1.disabled = !ok1;
      if (b5) b5.disabled = !ok1;
    }
  }

  function renderRaidBanner() {
    const b = document.getElementById('raidBanner');
    if (!b) return;
    if (!state.raid) { b.classList.add('hidden'); return; }
    b.classList.remove('hidden');
    const r = state.raid;
    const tEl = document.getElementById('raidTitle');
    const cEl = document.getElementById('raidCountdown');
    const dEl = document.getElementById('raidDesc');
    const curPow = computeArmyPower(true) + (r.clickPower || 0);
    if (tEl) tEl.textContent = r.name;
    if (cEl) cEl.textContent = `${Math.ceil(r.left)}秒`;
    if (dEl) dEl.textContent = `我方迎敌战力 ${curPow} / 敌方 ${r.power} · 点击右侧迎敌可紧急增援！`;
  }

  function renderWonderPanel(force = false) {
    const doneBar = document.getElementById('completedWondersBar');
    const sec = document.getElementById('wonderSection');
    if (!doneBar || !sec) return;
    const prof = getProfile();
    const wk = getActiveWonderKey();
    const sig = `${state.wonders.stone}:${state.wonders.bronze}:${state.wonders.iron}|${wk}|${state.gov}|${Object.values(state.doctrines).join(',')}|${originSig(state.origin)}`;

    if (force || sig !== wonderSig) {
      wonderSig = sig;
      // 1. 已落成永久古迹徽章栏
      const completed = ['stone', 'bronze', 'iron'].filter(k => (state.wonders[k] || 0) >= 4);
      doneBar.classList.toggle('hidden', completed.length === 0);
      doneBar.innerHTML = completed.map(k => {
        const wd = DATA.getWonderDisplay(k, prof);
        return `<span class="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-amber-100 border border-amber-400 text-amber-950 text-xs font-bold shadow-2xs" data-tip-title="🏛 已落成古迹：${wd.name}" data-tip-body="${wd.subtitle}" data-tip-effect="4/4 阶全部永久祝福持续生效！">🏛 ${wd.name} ✓</span>`;
      }).join('');

      // 2. 当前活跃施工奇观卡
      if (!wk) {
        sec.classList.add('hidden');
        return;
      }
      sec.classList.remove('hidden');
      const wd = DATA.getWonderDisplay(wk, prof);
      const stg = state.wonders[wk] || 0;
      const titleEl = document.getElementById('wonderTitle');
      const badgeEl = document.getElementById('wonderStageBadge');
      const stepsEl = document.getElementById('wonderStepsBar');
      const bonusEl = document.getElementById('wonderActiveBonuses');
      const actionSlot = document.getElementById('wonderActionSlot');
      if (titleEl) titleEl.textContent = `🏛 ${wd.name}`;
      if (badgeEl) badgeEl.textContent = `${stg} / 4 阶`;

      if (stepsEl) {
        stepsEl.innerHTML = wd.stages.map((s, idx) => {
          const cls = idx < stg ? 'is-done' : (idx === stg ? 'is-current' : '');
          return `<div class="wonder-step ${cls} text-xs"><div class="font-bold truncate">${idx + 1}. ${s.name}</div><div class="text-stone-600 truncate">${idx < stg ? '✓ 已完工' : (idx === stg ? '施工中' : '待建')}</div></div>`;
        }).join('');
      }
      if (bonusEl) {
        const unlockedB = wd.stages.slice(0, stg).map(s => s.rewardTag);
        bonusEl.classList.toggle('hidden', unlockedB.length === 0);
        bonusEl.textContent = unlockedB.join(' ｜ ');
      }
      if (actionSlot) {
        actionSlot.innerHTML = '';
        if (stg < 4) {
          const nextObj = wd.stages[stg];
          const cost = getWonderStageCost(wk, stg);
          const btn = document.createElement('button');
          btn.id = 'btnBuildWonderStage';
          btn.className = 'evolve-btn sf-compact-card w-full text-left';
          btn.innerHTML = `
            <div class="flex items-center justify-between gap-2">
              <span class="text-xs font-bold text-amber-950">开工第 ${stg + 1}/4 阶：${nextObj.name}</span>
              <span class="text-xs font-bold text-teal-800">${nextObj.rewardTag}</span>
            </div>
            <div class="text-xs mono mt-1" id="wonderNextCostInline">${formatCostInline(cost)}</div>
            <div class="evolve-btn-fill" id="wonderNextFill" style="width:0%"></div>
          `;
          btn.addEventListener('click', () => buildWonderStage(wk));
          bindHover(btn, 'wonder_' + wk + '_' + stg, () => ({
            title: `${wd.name} · 第 ${stg + 1} 阶「${nextObj.name}」`,
            tag: '可选奇观 · 不卡晋升',
            desc: nextObj.desc,
            effect: nextObj.rewardTag,
            costHtml: formatCostInline(getWonderStageCost(wk, stg)),
            extra: `可选奇观 · 永久全局加成（不卡时代晋升）｜${getCostEtaText(getWonderStageCost(wk, stg))}`
          }));
          actionSlot.appendChild(btn);
        }
      }
    }

    // 轻量动态刷新奇观按钮可用状态与进度条
    if (wk) {
      const stg = state.wonders[wk] || 0;
      const btn = document.getElementById('btnBuildWonderStage');
      if (btn && stg < 4) {
        const cost = getWonderStageCost(wk, stg);
        const ok = canAfford(cost);
        btn.classList.toggle('is-disabled', !ok);
        btn.classList.toggle('is-tech-ready', ok);
        const cEl = document.getElementById('wonderNextCostInline');
        const fEl = document.getElementById('wonderNextFill');
        if (cEl) cEl.innerHTML = formatCostInline(cost);
        if (fEl) fEl.style.width = Math.round(getCostProgress(cost) * 100) + '%';
      }
    }
  }

  function setBuildCategoryFilter(catId) {
    const next = (catId && (catId === 'all' || DATA.BUILDING_CAT_BY_ID[catId])) ? catId : 'all';
    buildCategoryFilter = next;
    if (next !== 'all') collapsedBuildCats.delete(next);
    renderBuildPanel(true);
  }

  function toggleBuildCategory(catId) {
    if (!catId || !DATA.BUILDING_CAT_BY_ID[catId]) return;
    if (collapsedBuildCats.has(catId)) collapsedBuildCats.delete(catId);
    else collapsedBuildCats.add(catId);
    renderBuildPanel(true);
  }

  function renderBuildPanel(force = false) {
    renderWonderPanel(force);
    const prof = getProfile();

    // 行政松弛与理念提醒条
    const driftStrip = document.getElementById('govDriftAlertStrip');
    const driftPen = computeGovDriftPenalty();
    if (driftStrip) {
      driftStrip.classList.toggle('hidden', driftPen <= 0);
      if (driftPen > 0) {
        const dt = document.getElementById('govDriftAlertText');
        if (dt) dt.textContent = `⚠ 部族共治人口超 16 导致全局产出 -${Math.round(driftPen * 100)}%，请研究法典并前往确立政体！`;
      }
    }
    const docStrip = document.getElementById('doctrineAlertStrip');
    const unpicked = getUnpickedUnlockedDoctrineFork();
    if (docStrip) {
      docStrip.classList.toggle('hidden', !unpicked);
      if (unpicked) {
        const fd = DATA.getDoctrineForkDisplay(unpicked, prof);
        const dTxt = document.getElementById('doctrineAlertText');
        if (dTxt) dTxt.textContent = `🧭 新的永久文明理念分岔已解锁：「${fd.title}」，二选一跨时代生效！`;
      }
    }

    // 1. 可研究科技快选（简洁卡片 .sf-compact-card，优先展示主线/冶金突破，可选奇观标明不卡晋升）
    const qtSec = document.getElementById('quickTechSection');
    const qtGrid = document.getElementById('gridQuickTechs');
    const availTechs = DATA.TECHS.filter(t => isTechAvailable(t))
      .sort((a, b) => (a.optionalWonder ? 1 : 0) - (b.optionalWonder ? 1 : 0))
      .slice(0, 6);
    if (qtSec && qtGrid) {
      qtSec.classList.toggle('hidden', availTechs.length === 0);
      const qSig = availTechs.map(t => `${t.id}:${areTechExtraReqsMet(t) ? 1 : 0}`).join(',') + '|' + originSig(state.origin);
      if (force || qSig !== quickTechSig) {
        quickTechSig = qSig;
        qtGrid.innerHTML = '';
        for (const t of availTechs) {
          const tv = getTechView(t);
          const extraOk = areTechExtraReqsMet(t);
          const isEraAdvance = t.id === 'dawn_of_bronze' || t.id === 'dawn_of_iron' || t.id === 'dawn_of_steam';
          const badgeCls = isEraAdvance
            ? 'bg-amber-200 text-amber-950 font-bold'
            : (t.optionalWonder ? 'bg-teal-100 text-teal-900 font-semibold' : 'bg-stone-200 text-stone-700');
          const badgeTxt = t.optionalWonder ? '可选奇观' : `E${t.era}·M${t.act}`;
          const btn = document.createElement('button');
          btn.dataset.qtech = t.id;
          btn.className = 'evolve-btn sf-compact-card text-left';
          btn.innerHTML = `
            <div class="flex items-center justify-between gap-1">
              <span class="text-xs font-bold ${isEraAdvance ? 'text-amber-900' : 'text-stone-900'} truncate">${isEraAdvance ? '★ ' : ''}${tv.name}</span>
              <span class="text-xs mono px-1.5 rounded ${badgeCls} shrink-0">${badgeTxt}</span>
            </div>
            ${!extraOk ? `<div class="text-xs text-rose-700 font-semibold mt-0.5 truncate">需：${getTechExtraReqText(t)}</div>` : ''}
            <div class="text-xs mono mt-1 truncate" data-qtcost="${t.id}"></div>
            <div class="evolve-btn-fill" data-qtfill="${t.id}" style="width:0%"></div>
          `;
          btn.addEventListener('click', () => {
            if (qKeyDown || state.queueMode) enqueueItem('tech', t.id);
            else researchTech(t.id);
          });
          bindHover(btn, 'qtech_' + t.id, () => {
            const c = getTechCost(t.id);
            const curTv = getTechView(t);
            return {
              title: curTv.name,
              tag: t.optionalWonder ? '可选奇观 · 不卡时代晋升' : `Era ${t.era} · 第 ${t.act} 幕`,
              desc: curTv.desc,
              effect: curTv.effectTag,
              costHtml: formatCostInline(c),
              extra: !areTechExtraReqsMet(t) ? `前提未满：${getTechExtraReqText(t)}` : getCostEtaText(c)
            };
          });
          qtGrid.appendChild(btn);
        }
      }
      for (const t of availTechs) {
        const btn = qtGrid.querySelector(`[data-qtech="${t.id}"]`);
        if (!btn) continue;
        const c = getTechCost(t.id);
        const ok = areTechExtraReqsMet(t) && canAfford(c);
        btn.classList.toggle('is-disabled', !ok);
        btn.classList.toggle('is-tech-ready', ok);
        const cEl = btn.querySelector(`[data-qtcost="${t.id}"]`);
        const fEl = btn.querySelector(`[data-qtfill="${t.id}"]`);
        if (cEl) cEl.innerHTML = formatCostInline(c);
        if (fEl) fEl.style.width = Math.round(getCostProgress(c) * 100) + '%';
      }
    }

    // 2. Evolve 风格分类建筑栏（快选胶囊 + 可折叠分类分组，严格持久 DOM 签名更新）
    const catBar = document.getElementById('buildCatFilterBar');
    const bGrid = document.getElementById('gridBuildings');
    if (!bGrid) return;

    const unlockedBlds = DATA.BUILDINGS.filter(b => !b.unlockTech || state.techs[b.unlockTech]);
    const byCat = new Map();
    for (const cat of DATA.BUILDING_CATEGORIES) {
      const list = unlockedBlds.filter(b => b.category === cat.id);
      if (list.length > 0) byCat.set(cat.id, list);
    }
    const unlockedCats = DATA.BUILDING_CATEGORIES.filter(cat => byCat.has(cat.id));
    if (buildCategoryFilter !== 'all' && !byCat.has(buildCategoryFilter)) {
      buildCategoryFilter = 'all';
    }

    // 2a. 顶部快速分类筛选胶囊栏（仅显示已解锁分类 + 全部）
    if (catBar) {
      catBar.classList.toggle('hidden', unlockedCats.length === 0);
      const catBarSig = `${unlockedCats.map(c => c.id).join(',')}|${buildCategoryFilter}|${originSig(state.origin)}`;
      if (force || catBarSig !== buildCatBarSig) {
        buildCatBarSig = catBarSig;
        catBar.innerHTML = '';
        if (unlockedCats.length > 0) {
          const allBtn = document.createElement('button');
          allBtn.type = 'button';
          allBtn.dataset.catpill = 'all';
          allBtn.className = `bld-cat-pill ${buildCategoryFilter === 'all' ? 'is-active' : ''}`;
          allBtn.innerHTML = `<span>全部</span><span class="bld-cat-pill-cnt mono" data-catpill-cnt="all">0</span>`;
          allBtn.addEventListener('click', () => setBuildCategoryFilter('all'));
          catBar.appendChild(allBtn);

          for (const cat of unlockedCats) {
            const cName = prof.isAquatic ? cat.oceanName : cat.name;
            const pill = document.createElement('button');
            pill.type = 'button';
            pill.dataset.catpill = cat.id;
            pill.className = `bld-cat-pill ${buildCategoryFilter === cat.id ? 'is-active' : ''}`;
            pill.innerHTML = `<span>${cat.icon} ${cName}</span><span class="bld-cat-pill-cnt mono" data-catpill-cnt="${cat.id}">0</span>`;
            pill.addEventListener('click', () => setBuildCategoryFilter(cat.id));
            catBar.appendChild(pill);
          }
        }
      }

      // 动态刷新胶囊徽标计数（不重建按钮）
      if (unlockedCats.length > 0) {
        let totalBuiltAll = 0;
        for (const cat of unlockedCats) {
          const list = byCat.get(cat.id) || [];
          const builtSum = list.reduce((s, b) => s + (state.buildings[b.id] || 0), 0);
          totalBuiltAll += builtSum;
          const cntEl = catBar.querySelector(`[data-catpill-cnt="${cat.id}"]`);
          if (cntEl) cntEl.textContent = String(builtSum);
        }
        const allCntEl = catBar.querySelector('[data-catpill-cnt="all"]');
        if (allCntEl) allCntEl.textContent = String(totalBuiltAll);
      }
    }

    // 2b. 分组可折叠建筑区域（选择「全部」按分类分组，点击单分类瞬时过滤）
    const catsToShow = buildCategoryFilter === 'all'
      ? unlockedCats
      : unlockedCats.filter(c => c.id === buildCategoryFilter);
    const collapsedKey = [...collapsedBuildCats].sort().join(',');
    const bSig = `${unlockedBlds.map(b => `${b.id}:${DATA.getBuildingTier(b.id, state).tierIndex}`).join(',')}|${buyMult}|${buildCategoryFilter}|${collapsedKey}|${originSig(state.origin)}`;

    if (force || bSig !== buildSig) {
      buildSig = bSig;
      bGrid.innerHTML = '';

      if (unlockedBlds.length === 0) {
        const emptyEl = document.createElement('div');
        emptyEl.className = 'evolve-ghost-card px-3 py-2.5 text-xs text-stone-600';
        const shName = getTechView(DATA.TECH_BY_ID.shelter).name;
        const axName = getTechView(DATA.TECH_BY_ID.stone_axe).name;
        emptyEl.textContent = `尚未解锁聚落建筑：请先研究「${shName}」或「${axName}」开启首座建设！`;
        bGrid.appendChild(emptyEl);
        return;
      }

      for (const cat of catsToShow) {
        const list = byCat.get(cat.id) || [];
        const cName = prof.isAquatic ? cat.oceanName : cat.name;
        const isCollapsed = buildCategoryFilter === 'all' && collapsedBuildCats.has(cat.id);
        const builtSum = list.reduce((s, b) => s + (state.buildings[b.id] || 0), 0);

        const sec = document.createElement('div');
        sec.className = 'bld-cat-section';
        sec.dataset.catsec = cat.id;

        const header = document.createElement('button');
        header.type = 'button';
        header.dataset.cathead = cat.id;
        header.className = `bld-cat-header ${cat.accentCls}`;
        header.innerHTML = `
          <div class="flex items-center gap-1.5 min-w-0">
            <span>${cat.icon}</span>
            <span class="truncate">${cName}</span>
            <span class="text-xs font-normal text-stone-500">(${list.length} 种)</span>
          </div>
          <div class="flex items-center gap-2 shrink-0">
            <span class="mono text-xs font-bold px-1.5 py-0.5 rounded bg-white/90 border border-stone-300 text-stone-700" data-cat-sum="${cat.id}">已建 ${builtSum}</span>
            ${buildCategoryFilter === 'all' ? `<span class="mono text-xs text-stone-600 font-bold" data-cat-chev="${cat.id}">${isCollapsed ? '▸' : '▾'}</span>` : ''}
          </div>
        `;
        if (buildCategoryFilter === 'all') {
          header.addEventListener('click', () => toggleBuildCategory(cat.id));
        } else {
          header.addEventListener('click', () => setBuildCategoryFilter('all'));
        }
        sec.appendChild(header);

        if (!isCollapsed) {
          const cardsGrid = document.createElement('div');
          cardsGrid.className = 'grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-1.5 mt-1.5';
          for (const b of list) {
            const bv = getBldView(b.id);
            const tierBadge = bv.maxTiers > 1
              ? `<span class="text-xs mono px-1 rounded ${bv.tierNum >= 3 ? 'bg-indigo-100 text-indigo-900' : (bv.tierNum === 2 ? 'bg-emerald-100 text-emerald-900' : 'bg-amber-100 text-amber-900')} font-bold">T${bv.tierNum}</span>`
              : '';
            const btn = document.createElement('button');
            btn.dataset.bld = b.id;
            btn.className = 'evolve-btn sf-compact-card text-left';
            btn.innerHTML = `
              <div class="flex items-center justify-between gap-1">
                <div class="flex items-center gap-1 min-w-0">
                  <span class="text-xs font-bold text-stone-900 truncate" data-bname="${b.id}">${bv.name}</span>
                  ${tierBadge}
                </div>
                <span class="text-xs mono font-extrabold px-1.5 rounded bg-stone-200 text-stone-900 shrink-0" data-bcnt="${b.id}">${state.buildings[b.id] || 0}</span>
              </div>
              <div class="text-xs mono mt-1 truncate" data-bcost="${b.id}"></div>
              <div class="evolve-btn-fill" data-bfill="${b.id}" style="width:0%"></div>
            `;
            btn.addEventListener('click', () => {
              if (qKeyDown || state.queueMode) enqueueItem('building', b.id);
              else buildStructure(b.id, false);
            });
            bindHover(btn, 'bld_' + b.id, () => {
              const curBv = getBldView(b.id);
              const bundle = getBulkBuildingCost(b.id, buyMult);
              const nextTier = b.tiers[curBv.tierIndex + 1];
              const upgLine = nextTier && nextTier.upgradeTech
                ? `下一代升级：研究「${getTechView(DATA.TECH_BY_ID[nextTier.upgradeTech]).name}」后全部既有建筑原地升级！`
                : (curBv.maxTiers > 1 ? '已升至最高现代形态！' : '');
              return {
                title: `${curBv.name}（已建 ${state.buildings[b.id] || 0} 座）`,
                tag: curBv.maxTiers > 1 ? `原地升级 T${curBv.tierNum}/${curBv.maxTiers}` : `${cName} · 时代 ${b.era}`,
                desc: curBv.desc,
                effect: curBv.shortFx,
                lines: upgLine ? [upgLine] : [],
                costHtml: `建造 ×${bundle.count}：${formatCostInline(bundle.cost)}`,
                extra: getCostEtaText(bundle.cost)
              };
            });
            cardsGrid.appendChild(btn);
          }
          sec.appendChild(cardsGrid);
        }

        bGrid.appendChild(sec);
      }
    }

    // 2c. 轻量就地更新可见建筑与分组汇总（100ms 刷新零闪烁）
    for (const cat of catsToShow) {
      const list = byCat.get(cat.id) || [];
      const builtSum = list.reduce((s, b) => s + (state.buildings[b.id] || 0), 0);
      const sumEl = bGrid.querySelector(`[data-cat-sum="${cat.id}"]`);
      if (sumEl) sumEl.textContent = `已建 ${builtSum}`;
      for (const b of list) {
        const btn = bGrid.querySelector(`[data-bld="${b.id}"]`);
        if (!btn) continue;
        const bundle = getBulkBuildingCost(b.id, buyMult);
        const ok = canAfford(bundle.cost);
        btn.classList.toggle('is-disabled', !ok);
        const cntEl = btn.querySelector(`[data-bcnt="${b.id}"]`);
        const costEl = btn.querySelector(`[data-bcost="${b.id}"]`);
        const fillEl = btn.querySelector(`[data-bfill="${b.id}"]`);
        if (cntEl) cntEl.textContent = String(state.buildings[b.id] || 0);
        if (costEl) costEl.innerHTML = formatCostInline(bundle.cost);
        if (fillEl) fillEl.style.width = Math.round(getCostProgress(bundle.cost) * 100) + '%';
      }
    }
  }

  function renderIndustryPanel(force = false) {
    const prof = getProfile();
    const rates = lastRates || computeRates();

    // 1. Era 3 双轴鼓风高炉面板
    const fPanel = document.getElementById('furnacePanel');
    const showFurnace = isBlastFurnaceActive();
    if (fPanel) {
      fPanel.classList.toggle('hidden', !showFurnace);
      if (showFurnace) {
        syncFurnaceSlots();
        const total = state.buildings.smelter || 0;
        const f = state.furnace;
        const setTxt = (id, v) => { const e = document.getElementById(id); if (e) e.textContent = v; };
        setTxt('furnaceTitle', prof.isAquatic ? '⚙ 双轴热泉高炉分配器' : '⚙ 双轴鼓风高炉分配器');
        setTxt('furnaceSlotBadge', `${total} 座高炉`);
        setTxt('furnaceStatusBadge', `效率 ${Math.round(rates.furnace.throttle * 100)}%`);
        setTxt('furnaceFuelSumBadge', `${f.woodFuel + f.coalFuel} / ${total} 炉`);
        setTxt('furnaceOutSumBadge', `${f.ironBoost + f.steelMode} / ${total} 炉`);
        setTxt('lblFuelWood', `${getResName('lumber')}供能`);
        setTxt('lblFuelCoal', `${getResName('coal')}高能供能`);
        setTxt('lblModeIron', `${getResName('iron_ore')}增幅模式`);
        setTxt('lblModeSteel', `${getResName('steel')}冶炼模式`);
        setTxt('furnaceWoodCount', String(f.woodFuel));
        setTxt('furnaceCoalCount', String(f.coalFuel));
        setTxt('furnaceIronCount', String(f.ironBoost));
        setTxt('furnaceSteelCount', String(f.steelMode));
        setTxt('furnaceLiveSummary', `增铁 +${rates.furnace.ironBoostPct}% ｜ 炼钢 ${fmtRate(rates.furnace.steelProd)} (耗矿 ${fmt(rates.furnace.oreUse)}/s · 耗煤 ${fmt(rates.furnace.coalUse)}/s)`);

        const tb = document.getElementById('furnaceThrottleBanner');
        if (tb) {
          const throttled = rates.furnace.throttle < 0.98;
          tb.classList.toggle('hidden', !throttled);
          if (throttled) tb.textContent = `⚠ 燃料或矿石不足，高炉已按原料守恒自动节流至 ${Math.round(rates.furnace.throttle * 100)}%`;
        }
        const dis = (id, flag) => { const e = document.getElementById(id); if (e) e.disabled = flag; };
        dis('btnFurnaceWoodDec', f.woodFuel <= 0 || !state.techs.coal_prospecting);
        dis('btnFurnaceWoodInc', f.woodFuel >= total);
        dis('btnFurnaceCoalDec', f.coalFuel <= 0);
        dis('btnFurnaceCoalInc', f.coalFuel >= total || !state.techs.coal_prospecting);
        dis('btnFurnaceIronDec', f.ironBoost <= 0 || !state.techs.steel_carburizing);
        dis('btnFurnaceIronInc', f.ironBoost >= total);
        dis('btnFurnaceSteelDec', f.steelMode <= 0);
        dis('btnFurnaceSteelInc', f.steelMode >= total || !state.techs.steel_carburizing);
      }
    }

    // 2. Era 3 机械/潮汐动力网格面板
    const pPanel = document.getElementById('powerGridPanel');
    const showPower = !!state.techs.mechanical_power;
    if (pPanel) {
      pPanel.classList.toggle('hidden', !showPower);
      if (showPower) {
        const pwr = rates.power;
        const setTxt = (id, v) => { const e = document.getElementById(id); if (e) e.textContent = v; };
        setTxt('powerGridTitle', prof.isAquatic ? '⚡ 深海潮汐动力网格' : '⚡ 机械动力网格');
        setTxt('powerBalanceBadge', `${pwr.powerUsed} / ${pwr.powerProd} MW`);
        setTxt('powerBoilerBadge', pwr.boilers > 0 ? `${getBldView('steam_boiler').name} ${pwr.activeBoilers}/${pwr.boilers} (+${pwr.boilerMW}MW)` : '');
        setTxt('lblMillSwitcher', `${getBldView('watermill').name}双模式切换`);
        setTxt('millGrindInfo', `增粮模式 ${pwr.millFoodSlots} 座 (+${pwr.millFoodSlots * 16}% ${getResName('food')})`);
        setTxt('millPowerCount', `${pwr.millPowerSlots}/${pwr.mills} 动力`);
        setTxt('millPowerInfo', `+${pwr.millMW} MW`);
        setTxt('powerEfficiencyNote', pwr.wonderMW > 0 ? `奇观额外 +${pwr.wonderMW} MW` : '');
        const decBtn = document.getElementById('btnMillPowerDec');
        const incBtn = document.getElementById('btnMillPowerInc');
        if (decBtn) decBtn.disabled = pwr.millPowerSlots <= 0;
        if (incBtn) incBtn.disabled = pwr.millPowerSlots >= pwr.mills;

        const pmGrid = document.getElementById('powerModulesGrid');
        const pmSig = DATA.POWER_MODULES.map(pm => `${pm.id}:${state.power.modules[pm.id] ? 1 : 0}:${pwr.active[pm.id] ? 1 : 0}:${getPowerModuleMW(pm)}`).join('|') + '|' + originSig(state.origin);
        if (pmGrid && (force || pmSig !== powerModSig)) {
          powerModSig = pmSig;
          pmGrid.innerHTML = '';
          DATA.POWER_MODULES.forEach((pm, idx) => {
            const view = DATA.getPowerModuleDisplay(pm, prof);
            const mwNeed = getPowerModuleMW(pm);
            const isOn = !!state.power.modules[pm.id];
            const isAct = !!pwr.active[pm.id];
            const cls = !isOn ? 'is-off' : (isAct ? 'is-powered' : 'is-brownout');
            const btn = document.createElement('button');
            btn.className = `power-module-btn ${cls}`;
            btn.innerHTML = `
              <div class="flex items-center justify-between gap-1">
                <span class="text-xs font-bold text-slate-900">${idx + 1}. ${view.name}</span>
                <span class="mono text-xs font-bold ${isAct ? 'text-teal-800' : (isOn ? 'text-rose-700' : 'text-stone-500')}">${mwNeed} MW · ${!isOn ? '关闭' : (isAct ? '通电' : '缺电')}</span>
              </div>
              <div class="text-xs text-stone-600 mt-0.5 truncate">${view.effect}</div>
            `;
            btn.addEventListener('click', () => togglePowerModule(pm.id));
            bindHover(btn, 'pmod_' + pm.id, () => ({
              title: view.name,
              tag: `优先级 ${idx + 1} · 需 ${mwNeed} MW`,
              desc: view.effect,
              extra: '点击切换开关；动力不足时按优先级 1→4 依次配电。'
            }));
            pmGrid.appendChild(btn);
          });
        }
      }
    }

    // 3. 10 项连贯人口岗位
    const jList = document.getElementById('jobsList');
    const visJobs = DATA.JOBS.filter(j => isJobVisible(j.id));
    const jSig = visJobs.map(j => `${j.id}:${state.jobs[j.id] || 0}:${getJobCap(j.id)}:${state.defaultJob === j.id ? 1 : 0}`).join('|') + `|${state.era}|${originSig(state.origin)}`;
    const jHead = document.getElementById('jobsHeaderSummary');
    if (jHead) jHead.textContent = `总人口 ${state.pop} / ${getPopCap()}`;

    if (jList && (force || jSig !== jobsSig)) {
      jobsSig = jSig;
      jList.innerHTML = '';
      for (const j of visJobs) {
        const jv = getJobView(j.id);
        const cnt = state.jobs[j.id] || 0;
        const cap = getJobCap(j.id);
        const isDef = state.defaultJob === j.id;
        const card = document.createElement('div');
        card.className = `rounded-lg bg-white/95 border ${isDef ? 'border-amber-500 bg-amber-50/40' : 'border-stone-300'} px-2.5 py-1.5 flex items-center justify-between gap-2`;
        card.innerHTML = `
          <div class="min-w-0">
            <button data-setdef="${j.id}" class="text-xs font-bold ${isDef ? 'text-amber-900' : 'text-stone-900'} hover:text-teal-800 text-left truncate">${isDef ? '★ ' : ''}${jv.name}</button>
            <div class="text-xs mono text-stone-500">${j.uncapped ? '无岗位上限' : `岗位上限 ${cap}`}</div>
          </div>
          <div class="flex items-center gap-1 shrink-0">
            <button data-jdec="${j.id}" class="w-7 h-7 rounded bg-stone-200 hover:bg-stone-300 text-stone-800 font-bold text-xs disabled:opacity-40">-</button>
            <span class="mono text-xs font-extrabold text-stone-900 min-w-[36px] text-center">${cnt}${j.uncapped ? '' : '/' + cap}</span>
            <button data-jinc="${j.id}" class="w-7 h-7 rounded bg-teal-700 hover:bg-teal-800 text-white font-bold text-xs disabled:opacity-40">+</button>
          </div>
        `;
        const defBtn = card.querySelector(`[data-setdef="${j.id}"]`);
        if (j.uncapped && defBtn) defBtn.addEventListener('click', () => setDefaultJob(j.id));
        const dBtn = card.querySelector(`[data-jdec="${j.id}"]`);
        const iBtn = card.querySelector(`[data-jinc="${j.id}"]`);
        if (dBtn) {
          dBtn.disabled = cnt <= (j.id === 'soldier' ? getTotalLockedSoldiers() : 0) || isDef;
          dBtn.addEventListener('click', () => assignJob(j.id, -1));
        }
        if (iBtn) {
          iBtn.disabled = cnt >= cap || state.pop <= 0;
          iBtn.addEventListener('click', () => assignJob(j.id, 1));
        }
        bindHover(card, 'job_' + j.id, () => ({
          title: jv.name,
          tag: j.uncapped ? '无上限基础岗位' : `上限 ${getJobCap(j.id)}`,
          desc: jv.desc,
          extra: j.uncapped ? '点击岗位名称可设为 ★ 新人口默认补位岗位。' : '建造或升级对应设施可扩充岗位上限。'
        }));
        jList.appendChild(card);
      }
    }

    // 4. 工匠打造重心
    const focusBar = document.getElementById('artisanFocusBar');
    const focusBtns = document.getElementById('artisanFocusBtns');
    const artCrafts = ['tools', 'fabric', 'masonry', 'glass'].filter(id => isCraftUnlocked(id));
    if (focusBar && focusBtns) {
      focusBar.classList.toggle('hidden', artCrafts.length < 2);
      if (artCrafts.length >= 2) {
        focusBtns.innerHTML = '';
        ['auto', ...artCrafts].forEach(cid => {
          const btn = document.createElement('button');
          const active = state.artisanFocus === cid;
          btn.className = `px-2 py-0.5 rounded border text-xs font-semibold ${active ? 'bg-teal-700 text-white border-teal-800' : 'bg-white text-stone-700 border-stone-300 hover:bg-stone-100'}`;
          btn.textContent = cid === 'auto' ? '均衡自动' : getResName(cid);
          btn.addEventListener('click', () => { state.artisanFocus = cid; renderIndustryPanel(true); });
          focusBtns.appendChild(btn);
        });
      }
    }

    // 5. 探路队面板 (watchtower_tech 解锁)
    const scPanel = document.getElementById('scoutPanel');
    const scGrid = document.getElementById('scoutGrid');
    if (scPanel && scGrid) {
      scPanel.classList.toggle('hidden', !state.techs.watchtower_tech);
      if (state.techs.watchtower_tech) {
        const stBadge = document.getElementById('scoutStatusBadge');
        if (stBadge) {
          if (state.scout) {
            const sm = DATA.SCOUT_BY_ID[state.scout.missionId];
            stBadge.textContent = `执行中：${prof.isAquatic ? sm.oceanName : sm.name} (${Math.ceil(state.scout.left)}s)`;
          } else {
            stBadge.textContent = `待命 · 卫兵 ${state.jobs.soldier || 0} 名`;
          }
        }
        const sSig = `${state.scout ? state.scout.missionId : 'idle'}|${state.jobs.soldier || 0}|${originSig(state.origin)}`;
        if (force || sSig !== scoutSig) {
          scoutSig = sSig;
          scGrid.innerHTML = '';
          for (const m of DATA.SCOUT_MISSIONS) {
            const canGo = !state.scout && (state.jobs.soldier || 0) >= m.minSoldiers;
            const btn = document.createElement('button');
            btn.className = `evolve-btn sf-compact-card text-left ${canGo ? '' : 'is-disabled'}`;
            btn.disabled = !canGo;
            btn.innerHTML = `
              <div class="flex items-center justify-between gap-1">
                <span class="text-xs font-bold text-stone-900">${prof.isAquatic ? m.oceanName : m.name}</span>
                <span class="mono text-xs text-stone-600">需${m.minSoldiers}兵</span>
              </div>
              <div class="text-xs text-stone-500 mt-0.5 truncate">${prof.isAquatic ? m.oceanDesc : m.desc}</div>
            `;
            btn.addEventListener('click', () => startScoutMission(m.id));
            scGrid.appendChild(btn);
          }
        }
      }
    }

    // 6. 盛典与募军条
    const civicAct = document.getElementById('civicActionPanel');
    if (civicAct) {
      civicAct.classList.toggle('hidden', !state.techs.totem_rite && state.era < 2);
      const recBtn = document.getElementById('btnRecruitGold');
      if (recBtn) recBtn.classList.toggle('hidden', !isBaseResUnlocked('gold') || !state.techs.bronze_levy);
    }
  }

  function renderCivicPanel(force = false) {
    const prof = getProfile();
    const rates = lastRates || computeRates();

    // 1. Era 1 以物易物
    const bSec = document.getElementById('barterSection');
    const bGrid = document.getElementById('barterGrid');
    if (bSec && bGrid) {
      const showBarter = (state.buildings.market || 0) >= 1;
      bSec.classList.toggle('hidden', !showBarter);
      if (showBarter) {
        const bonusPct = Math.min(24, (state.buildings.market || 0) * 4);
        const note = document.getElementById('barterRateNote');
        if (note) note.textContent = `市集溢价 +${bonusPct}%`;
        const availB = DATA.BARTER_TRADES.filter(tr => isBaseResUnlocked(tr.from) && isBaseResUnlocked(tr.to));
        const bSig = availB.map(tr => tr.id).join(',') + '|' + bonusPct + '|' + originSig(state.origin);
        if (force || bSig !== barterSig) {
          barterSig = bSig;
          bGrid.innerHTML = '';
          for (const tr of availB) {
            const outAmt = Math.round(tr.toAmt * (1 + bonusPct / 100));
            const btn = document.createElement('button');
            btn.dataset.barter = tr.id;
            btn.className = 'barter-btn text-xs';
            btn.innerHTML = `<div class="font-bold text-stone-800">${tr.fromAmt} ${getResName(tr.from)} → <span class="text-teal-800">+${outAmt} ${getResName(tr.to)}</span></div>`;
            btn.addEventListener('click', () => doBarterTrade(tr.id));
            bGrid.appendChild(btn);
          }
        }
        for (const tr of availB) {
          const btn = bGrid.querySelector(`[data-barter="${tr.id}"]`);
          if (btn) btn.disabled = getResourceStock(tr.from) < tr.fromAmt;
        }
      }
    }

    // 2. Era 2+ 税率滑块
    const tCard = document.getElementById('taxCard');
    if (tCard) {
      tCard.classList.toggle('hidden', !state.techs.coinage);
      if (state.techs.coinage) {
        const maxT = getMaxTaxRate();
        const slider = document.getElementById('taxSlider');
        const maxLbl = document.getElementById('taxSliderMaxLbl');
        const pill = document.getElementById('taxRatePill');
        const live = document.getElementById('taxLiveMetrics');
        const note = document.getElementById('taxMoraleNote');
        if (slider) { slider.max = String(maxT); slider.value = String(state.taxRate); }
        if (maxLbl) maxLbl.textContent = maxT + '%';
        if (pill) pill.textContent = state.taxRate + '%';
        if (live) live.textContent = `税收 ${fmtRate(rates.taxIncome)}`;
        if (note) {
          note.textContent = state.taxRate > 20
            ? `高税扣减士气 -${rates.morale.taxPen}%（上限外实扣！）`
            : (state.taxRate < 20 ? `轻税提升士气 +${Math.round((20 - state.taxRate) * 0.5)}%` : '标准税率 · 无士气惩罚');
        }
      }
    }

    // 3. Era 2+ 政体切换
    const gSec = document.getElementById('govSection');
    const gGrid = document.getElementById('govGrid');
    if (gSec && gGrid) {
      gSec.classList.toggle('hidden', !state.techs.city_charter);
      if (state.techs.city_charter) {
        const curG = DATA.getGovDisplay(DATA.GOV_BY_ID[state.gov], prof);
        const curBadge = document.getElementById('govCurrentBadge');
        const cdBadge = document.getElementById('govCooldownBadge');
        if (curBadge) curBadge.textContent = curG.name;
        if (cdBadge) cdBadge.textContent = state.govCooldown > 0 && state.gov !== 'anarchy' ? `改制冷却 ${Math.ceil(state.govCooldown)}s` : '可随时改制';

        const unlockedGovs = DATA.GOVERNMENTS.filter(g => g.selectable && (!g.unlockTech || state.techs[g.unlockTech]));
        const gSig = unlockedGovs.map(g => g.id).join(',') + '|' + state.gov + '|' + (state.govCooldown > 0 ? 1 : 0) + '|' + originSig(state.origin);
        if (force || gSig !== govSig) {
          govSig = gSig;
          gGrid.innerHTML = '';
          for (const g of unlockedGovs) {
            const gv = DATA.getGovDisplay(g, prof);
            const active = state.gov === g.id;
            const btn = document.createElement('button');
            btn.className = `gov-card rounded-lg border p-2 text-left ${active ? 'is-active' : 'bg-white border-stone-300 hover:border-teal-600'}`;
            btn.innerHTML = `
              <div class="flex items-center justify-between gap-1">
                <span class="text-xs font-bold text-stone-900">${gv.name}</span>
                <span class="text-xs mono px-1.5 rounded ${active ? 'bg-teal-700 text-white font-bold' : 'bg-stone-200 text-stone-600'}">${active ? '当前' : 'E' + g.era}</span>
              </div>
              <div class="text-xs text-teal-900 font-semibold mt-0.5 truncate">${gv.shortTag}</div>
            `;
            btn.addEventListener('click', () => selectGovernment(g.id));
            bindHover(btn, 'gov_' + g.id, () => ({
              title: gv.name,
              tag: `第 ${g.era} 时代政体`,
              desc: `优势：${gv.pros}`,
              extra: `代价：${gv.cons}`
            }));
            gGrid.appendChild(btn);
          }
        }
      }
    }

    // 4. Era 2+ 4:1 金币市场与被动商路
    const mSec = document.getElementById('marketTradeSection');
    if (mSec) {
      mSec.classList.toggle('hidden', !state.techs.agora_market);
      if (state.techs.agora_market) {
        const tradeable = DATA.BASE_RESOURCES.filter(r => r.tradeable && isBaseResUnlocked(r.id));
        const discPct = Math.round((1 - getTradeDiscountMult()) * 100);
        const discEl = document.getElementById('tradeDiscountBadge');
        if (discEl) discEl.textContent = discPct > 0 ? `采购优惠 -${discPct}%` : '';

        const mGrid = document.getElementById('marketGrid');
        const mSig = tradeable.map(r => `${r.id}:${getMarketUnitPrice(r.id, 'buy').toFixed(2)}`).join(',') + '|' + originSig(state.origin);
        if (mGrid && (force || mSig !== marketSig)) {
          marketSig = mSig;
          mGrid.innerHTML = '';
          for (const r of tradeable) {
            const buyP = Math.round(getMarketUnitPrice(r.id, 'buy') * 25);
            const sellP = Math.round(getMarketUnitPrice(r.id, 'sell') * 25);
            const card = document.createElement('div');
            card.className = 'rounded-md bg-white border border-stone-300 px-2 py-1.5 text-xs flex items-center justify-between gap-1';
            card.innerHTML = `
              <span class="font-bold ${r.textCls} truncate">${getResName(r.id)}</span>
              <div class="flex items-center gap-1 shrink-0">
                <button data-mbuy="${r.id}" class="px-1.5 py-0.5 rounded bg-teal-50 hover:bg-teal-100 border border-teal-400 text-teal-900 font-semibold mono">买 ${buyP}</button>
                <button data-msell="${r.id}" class="px-1.5 py-0.5 rounded bg-amber-50 hover:bg-amber-100 border border-amber-400 text-amber-900 font-semibold mono">卖 +${sellP}</button>
              </div>
            `;
            card.querySelector(`[data-mbuy="${r.id}"]`).addEventListener('click', () => marketTrade(r.id, 'buy', 25));
            card.querySelector(`[data-msell="${r.id}"]`).addEventListener('click', () => marketTrade(r.id, 'sell', 25));
            mGrid.appendChild(card);
          }
        }

        // 被动商路
        const rBox = document.getElementById('tradeRoutesBox');
        const rGrid = document.getElementById('tradeRoutesGrid');
        const cap = getTradeRouteCap();
        const used = getUsedTradeRoutes();
        const cntBadge = document.getElementById('tradeRouteCountBadge');
        const netBadge = document.getElementById('tradeNetGoldBadge');
        if (cntBadge) cntBadge.textContent = `商路 ${used} / ${cap}`;
        if (netBadge) netBadge.textContent = `商路净收支 ${fmtRate(rates.routeGold)}`;
        if (rBox && rGrid) {
          rBox.classList.toggle('hidden', !state.techs.river_wharf);
          if (state.techs.river_wharf) {
            const rSig = tradeable.map(r => `${r.id}:${state.tradeRoutes[r.id] || 0}`).join(',') + `|${cap}|${originSig(state.origin)}`;
            if (force || rSig !== routesSig) {
              routesSig = rSig;
              rGrid.innerHTML = '';
              for (const r of tradeable) {
                const cnt = state.tradeRoutes[r.id] || 0;
                const row = document.createElement('div');
                row.className = 'rounded-md bg-white border border-stone-300 px-2 py-1 text-xs flex items-center justify-between gap-1';
                row.innerHTML = `
                  <span class="font-bold ${r.textCls} truncate">${getResName(r.id)}</span>
                  <div class="flex items-center gap-1 shrink-0">
                    <button data-rdec="${r.id}" class="px-1.5 py-0.5 rounded bg-amber-100 hover:bg-amber-200 text-amber-950 font-bold">出口</button>
                    <span class="mono font-bold min-w-[46px] text-center ${cnt > 0 ? 'text-teal-800' : (cnt < 0 ? 'text-amber-800' : 'text-stone-500')}">${cnt > 0 ? '进+' + cnt : (cnt < 0 ? '出' + cnt : '0')}</span>
                    <button data-rinc="${r.id}" class="px-1.5 py-0.5 rounded bg-teal-100 hover:bg-teal-200 text-teal-950 font-bold">进口</button>
                  </div>
                `;
                row.querySelector(`[data-rdec="${r.id}"]`).addEventListener('click', () => adjustTradeRoute(r.id, -1));
                row.querySelector(`[data-rinc="${r.id}"]`).addEventListener('click', () => adjustTradeRoute(r.id, 1));
                rGrid.appendChild(row);
              }
            }
          }
        }
      }
    }

    // 5. Era 2->3 周边领土（青铜外交 → 铁器三路径整合与大一统）
    const nSec = document.getElementById('neighborsSection');
    const nGrid = document.getElementById('neighborsGrid');
    if (nSec && nGrid) {
      nSec.classList.toggle('hidden', !state.techs.bronze_levy);
      if (state.techs.bronze_levy) {
        const isIronMode = !!state.techs.iron_infantry;
        const nTitle = document.getElementById('neighborsSectionTitle');
        if (nTitle) nTitle.textContent = isIronMode ? (prof.isAquatic ? '🛡 三海省整合与大一统' : '🛡 三省整合与大一统') : (prof.isAquatic ? '🛡 周边礁邦外交' : '🛡 周边城邦外交');

        const powPill = document.getElementById('garrisonPowerPill');
        if (powPill) powPill.textContent = `可用军力 ${computeArmyPower(true)} (总 ${computeArmyPower(false)})`;
        const ww = document.getElementById('warWearyBadge');
        if (ww) ww.classList.toggle('hidden', (state.buffs.warWeary || 0) <= 0);
        const mercBtn = document.getElementById('btnHireMercs');
        if (mercBtn) mercBtn.classList.toggle('hidden', !isBaseResUnlocked('gold'));

        // 大一统横幅
        const uBan = document.getElementById('unificationBanner');
        if (uBan) {
          uBan.classList.toggle('hidden', !isIronMode);
          if (isIronMode) {
            const intCnt = getIntegratedProvinceCount();
            uBan.classList.toggle('is-unified', !!state.unified);
            const uT = document.getElementById('unificationTitle');
            const uD = document.getElementById('unificationDesc');
            const uB = document.getElementById('btnDeclareUnification');
            if (uT) uT.textContent = state.unified ? '👑 大一统盛世已成！' : `👑 三省整合进度：${intCnt} / 3`;
            if (uD) uD.textContent = state.unified ? '已免除全部驻军锁定与财政维护，享受永久全局红利！' : '通过占领、和平归附或财政并购整合全部三省后即可宣告大一统！';
            if (uB) {
              uB.classList.toggle('hidden', !!state.unified);
              uB.disabled = intCnt < 3;
            }
          }
        }

        const nSig = DATA.NEIGHBORS.map(nb => {
          const st = state.neighbors[nb.id];
          return `${nb.id}:${st.status}:${st.intel}:${st.hstl}:${st.rel}:${st.raidCd > 0 ? 1 : 0}`;
        }).join('|') + `|${isIronMode ? 1 : 0}|${state.era}|${originSig(state.origin)}`;

        if (force || nSig !== neighborsSig) {
          neighborsSig = nSig;
          nGrid.innerHTML = '';
          const statusMap = {
            independent: { txt: '独立', cls: 'bg-stone-200 text-stone-800' },
            allied: { txt: '商贸盟邦', cls: 'bg-emerald-100 text-emerald-900' },
            tributary: { txt: '称臣纳贡', cls: 'bg-amber-100 text-amber-900' },
            occupied: { txt: '军管行省', cls: 'bg-rose-100 text-rose-900' },
            annexed: { txt: '和平归附', cls: 'bg-teal-100 text-teal-900' },
            purchased: { txt: '财政并购', cls: 'bg-sky-100 text-sky-900' }
          };
          for (const nb of DATA.NEIGHBORS) {
            const st = state.neighbors[nb.id];
            const nv = DATA.getNeighborDisplay(nb, state, prof);
            const sm = statusMap[st.status] || statusMap.independent;
            const effMil = getNeighborEffectiveMil(nb.id);
            const isIntegrated = ['occupied', 'annexed', 'purchased'].includes(st.status);
            const spyCost = Math.round((state.era >= 3 ? nb.spyCostIron : nb.spyCostBronze) * (state.techs.diplomatic_envoys ? 0.80 : 1));
            const card = document.createElement('div');
            card.className = 'neighbor-card rounded-lg bg-white border border-stone-300 p-2.5 space-y-1.5 text-xs transition-all duration-300';
            card.setAttribute('data-neighbor-id', nb.id);
            let actionHtml = '';
            if (isIntegrated) {
              actionHtml = `<div class="text-teal-800 font-semibold">✓ 已整合入版图，持续贡献行省贡赋与全局红利！</div>`;
            } else if (isIronMode) {
              const annReq = getProvinceAnnexReq(nb.id);
              const purG = getProvincePurchaseGold(nb.id);
              actionHtml = `
                <div class="grid grid-cols-2 gap-1">
                  <button data-nb-spy="${nb.id}" class="px-2 py-1 rounded bg-stone-100 hover:bg-stone-200 border border-stone-300 font-semibold">🕵 密探 (${spyCost})</button>
                  <button data-nb-raid="${nb.id}" class="px-2 py-1 rounded bg-amber-50 hover:bg-amber-100 border border-amber-300 text-amber-950 font-semibold">⚔ 奇袭</button>
                  <button data-nb-occ="${nb.id}" class="px-2 py-1 rounded bg-rose-700 hover:bg-rose-800 text-white font-bold">⚔ 占领 (需${effMil})</button>
                  <button data-nb-ann="${nb.id}" class="px-2 py-1 rounded bg-teal-700 hover:bg-teal-800 text-white font-bold">🕊 归附 (士≥${annReq.morale})</button>
                  <button data-nb-pur="${nb.id}" class="col-span-2 px-2 py-1 rounded bg-sky-700 hover:bg-sky-800 text-white font-bold">🪙 财政并购 (${purG} ${getResName('gold')})</button>
                </div>
              `;
            } else {
              actionHtml = `
                <div class="grid grid-cols-2 gap-1">
                  <button data-nb-spy="${nb.id}" class="px-2 py-1 rounded bg-stone-100 hover:bg-stone-200 border border-stone-300 font-semibold">🕵 密探 (${spyCost})</button>
                  <button data-nb-raid="${nb.id}" class="px-2 py-1 rounded bg-amber-50 hover:bg-amber-100 border border-amber-300 text-amber-950 font-semibold">⚔ 奇袭</button>
                  ${st.status === 'independent' ? `
                    <button data-nb-ally="${nb.id}" class="px-2 py-1 rounded bg-emerald-700 hover:bg-emerald-800 text-white font-bold">🤝 商盟</button>
                    <button data-nb-trib="${nb.id}" class="px-2 py-1 rounded bg-rose-700 hover:bg-rose-800 text-white font-bold">🛡 纳贡 (${effMil})</button>
                  ` : `<div class="col-span-2 text-emerald-800 font-semibold">✓ 已确立邦交关系（晋升铁器后可升级行省整合）</div>`}
                </div>
              `;
            }
            card.innerHTML = `
              <div class="flex items-center justify-between gap-1">
                <span class="font-bold text-stone-900">${nv.name}</span>
                <span class="px-1.5 py-0.5 rounded font-bold ${sm.cls}">${sm.txt}</span>
              </div>
              <div class="text-stone-600">${nv.specialty}</div>
              <div class="mono text-stone-700">守军 ${effMil} · 情报 Lv.${st.intel} · ${isIronMode ? '敌意 ' + st.hstl : '关系 ' + st.rel}</div>
              ${actionHtml}
            `;
            const bind = (sel, fn) => { const el = card.querySelector(sel); if (el) el.addEventListener('click', fn); };
            bind(`[data-nb-spy="${nb.id}"]`, () => spyNeighbor(nb.id));
            bind(`[data-nb-raid="${nb.id}"]`, () => raidNeighbor(nb.id));
            bind(`[data-nb-ally="${nb.id}"]`, () => allyNeighbor(nb.id));
            bind(`[data-nb-trib="${nb.id}"]`, () => tributeNeighbor(nb.id));
            bind(`[data-nb-occ="${nb.id}"]`, () => occupyProvince(nb.id));
            bind(`[data-nb-ann="${nb.id}"]`, () => annexProvince(nb.id));
            bind(`[data-nb-pur="${nb.id}"]`, () => purchaseProvince(nb.id));
            nGrid.appendChild(card);
          }
        }
      }
    }
  }

  function renderTechTreePanel(force = false) {
    const container = document.getElementById('techTreeSections');
    if (!container) return;
    const doneCnt = DATA.TECHS.filter(t => state.techs[t.id]).length;
    const sumEl = document.getElementById('techProgressSummary');
    if (sumEl) sumEl.textContent = `${doneCnt} / ${DATA.TECHS.length} 已研究`;

    // 动态同步时代筛选按钮科技数
    const filterBar = document.getElementById('techEraFilterBar');
    if (filterBar) {
      const c1 = DATA.TECHS.filter(t => t.era === 1).length;
      const c2 = DATA.TECHS.filter(t => t.era === 2).length;
      const c3 = DATA.TECHS.filter(t => t.era === 3).length;
      const setBtn = (k, txt) => { const b = filterBar.querySelector(`[data-techera="${k}"]`); if (b && b.textContent !== txt) b.textContent = txt; };
      setBtn('1', `石器 (${c1})`);
      setBtn('2', `青铜 (${c2})`);
      setBtn('3', `铁器 (${c3})`);
      setBtn('all', `全部 (${DATA.TECHS.length})`);
    }

    const erasToShow = techEraFilter === 'all' ? [1, 2, 3]
      : (techEraFilter === 'current' ? [state.era] : [Number(techEraFilter) || state.era]);
    const sig = `${erasToShow.join(',')}|${state.era}|${doneCnt}|${state.wonders.stone}:${state.wonders.bronze}:${state.wonders.iron}|${originSig(state.origin)}`;
    if (force || sig !== techTreeSig) {
      techTreeSig = sig;
      container.innerHTML = '';
      for (const eraNum of erasToShow) {
        const ei = getEraInfo(eraNum);
        const eraWrap = document.createElement('div');
        eraWrap.className = 'space-y-2';
        const eraHeader = document.createElement('div');
        eraHeader.className = 'act-header-card flex items-center justify-between';
        const eraDone = DATA.TECHS.filter(t => t.era === eraNum && state.techs[t.id]).length;
        const eraTot = DATA.TECHS.filter(t => t.era === eraNum).length;
        eraHeader.innerHTML = `
          <div>
            <span class="text-sm font-extrabold text-stone-900">第 ${eraNum} 时代 · ${ei.name}</span>
            <span class="text-xs text-stone-600 ml-2">${ei.subtitle}</span>
          </div>
          <span class="mono text-xs font-bold px-2 py-0.5 rounded bg-white border border-stone-300 text-teal-900">${eraDone}/${eraTot}</span>
        `;
        eraWrap.appendChild(eraHeader);

        for (const actObj of ei.acts) {
          const actTechs = DATA.TECHS.filter(t => t.era === eraNum && t.act === actObj.act);
          const sec = document.createElement('div');
          sec.className = 'space-y-1.5';
          sec.innerHTML = `<div class="text-xs font-bold text-stone-700 px-1">${actObj.title} <span class="font-normal text-stone-500">· ${actObj.subtitle}</span></div>`;
          const grid = document.createElement('div');
          grid.className = 'grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-1.5';
          for (const t of actTechs) {
            const tv = getTechView(t);
            const done = !!state.techs[t.id];
            const avail = !done && isTechAvailable(t);
            const isEraAdv = t.id === 'dawn_of_bronze' || t.id === 'dawn_of_iron' || t.id === 'dawn_of_steam';
            const btn = document.createElement('button');
            btn.dataset.treeTech = t.id;
            btn.className = done
              ? 'rounded-lg bg-teal-50/90 border border-teal-400 px-2.5 py-2 text-left text-xs'
              : (avail ? 'evolve-btn sf-compact-card text-left' : 'evolve-ghost-card px-2.5 py-2 text-left text-xs');
            const c = getTechCost(t.id);
            const rightTag = done
              ? '<span class="text-teal-700 font-bold shrink-0">完成</span>'
              : (t.optionalWonder ? '<span class="text-xs px-1 rounded bg-teal-100 text-teal-900 font-semibold shrink-0">可选奇观</span>'
                : (isEraAdv ? '<span class="text-xs px-1 rounded bg-amber-200 text-amber-950 font-bold shrink-0">时代晋升</span>' : ''));
            btn.innerHTML = `
              <div class="flex items-center justify-between gap-1">
                <span class="font-bold ${done ? 'text-teal-950' : (isEraAdv ? 'text-amber-950' : 'text-stone-900')} truncate">${done ? '✓ ' : (isEraAdv ? '★ ' : '')}${tv.name}</span>
                ${rightTag}
              </div>
              <div class="text-xs text-stone-600 truncate mt-0.5">${tv.effectTag}</div>
              ${!done ? `<div class="text-xs mono mt-0.5 truncate" data-ttcost="${t.id}">${formatCostInline(c)}</div>` : ''}
            `;
            if (avail) {
              btn.addEventListener('click', () => {
                if (qKeyDown || state.queueMode) enqueueItem('tech', t.id);
                else researchTech(t.id);
              });
            }
            bindHover(btn, 'tt_' + t.id, () => {
              const curTv = getTechView(t);
              const prereqNames = (t.prereqs || []).map(pid => getTechView(DATA.TECH_BY_ID[pid]).name);
              const lines = [];
              if (prereqNames.length) lines.push(`前置科技：${prereqNames.join(' + ')}`);
              if (t.extraReq) lines.push(`额外前提：${getTechExtraReqText(t)}`);
              if (t.optionalWonder) lines.push('可选奇观 · 永久全局加成（不卡时代晋升）');
              return {
                title: curTv.name,
                tag: done ? '已掌握' : (t.optionalWonder ? '可选奇观 · 不卡晋升' : (avail ? '可研究' : `第 ${t.era} 时代`)),
                desc: curTv.desc,
                effect: curTv.effectTag,
                lines,
                costHtml: done ? '' : formatCostInline(getTechCost(t.id)),
                extra: done ? '已永久生效' : getCostEtaText(getTechCost(t.id))
              };
            });
            grid.appendChild(btn);
          }
          sec.appendChild(grid);
          eraWrap.appendChild(sec);
        }
        container.appendChild(eraWrap);
      }
    }

    // 刷新可点科技高亮
    container.querySelectorAll('[data-tree-tech]').forEach(btn => {
      const tid = btn.dataset.treeTech;
      if (state.techs[tid]) return;
      const t = DATA.TECH_BY_ID[tid];
      if (!isTechAvailable(t)) return;
      const c = getTechCost(tid);
      const ok = areTechExtraReqsMet(t) && canAfford(c);
      btn.classList.toggle('is-disabled', !ok);
      btn.classList.toggle('is-tech-ready', ok);
      const cEl = btn.querySelector(`[data-ttcost="${tid}"]`);
      if (cEl) cEl.innerHTML = formatCostInline(c);
    });
  }

  function renderDoctrinesSection(force = false) {
    const container = document.getElementById('doctrinesContainer');
    const badge = document.getElementById('doctrinesStatusBadge');
    if (!container) return;
    const pickedCnt = Object.keys(state.doctrines || {}).filter(k => state.doctrines[k]).length;
    if (badge) badge.textContent = `${pickedCnt} / ${DATA.DOCTRINES.length} 已确立`;
    const sig = DATA.DOCTRINES.map(f => `${f.id}:${state.techs[f.unlockTech] ? 1 : 0}:${state.doctrines[f.id] || ''}`).join('|') + '|' + originSig(state.origin);
    if (!force && sig === doctrinesSig) return;
    doctrinesSig = sig;
    container.innerHTML = '';
    const prof = getProfile();

    for (const fork of DATA.DOCTRINES) {
      const fd = DATA.getDoctrineForkDisplay(fork, prof);
      const unlocked = !!state.techs[fork.unlockTech];
      const picked = state.doctrines[fork.id] || null;
      const wrap = document.createElement('div');
      wrap.className = 'rounded-lg bg-white/90 border border-stone-300 p-2.5 space-y-1.5';
      const reqName = getTechView(DATA.TECH_BY_ID[fork.unlockTech]).name;
      wrap.innerHTML = `
        <div class="flex items-center justify-between gap-2">
          <span class="text-xs font-bold text-stone-900">${fd.title}</span>
          <span class="text-xs mono ${picked ? 'text-teal-800 font-bold' : (unlocked ? 'text-amber-800 font-bold' : 'text-stone-500')}">${picked ? '✓ 已永久确立' : (unlocked ? '可二选一' : `研究「${reqName}」解锁`)}</span>
        </div>
      `;
      const row = document.createElement('div');
      row.className = 'grid grid-cols-1 sm:grid-cols-2 gap-1.5';
      for (const ch of fd.choices) {
        const isPicked = picked === ch.id;
        const isLockedOut = !unlocked || (picked && !isPicked);
        const btn = document.createElement('button');
        btn.dataset.doctrineFork = fork.id;
        btn.dataset.doctrineChoice = ch.id;
        btn.className = `doctrine-card ${isPicked ? 'is-picked' : (isLockedOut ? 'is-locked' : '')}`;
        btn.disabled = isLockedOut || isPicked;
        btn.innerHTML = `
          <div class="flex items-center justify-between gap-1">
            <span class="text-xs font-bold text-stone-900">${isPicked ? '✓ ' : ''}${ch.name}</span>
          </div>
          <div class="text-xs text-teal-900 font-semibold mt-0.5">${ch.shortStat}</div>
        `;
        btn.addEventListener('click', () => selectDoctrine(fork.id, ch.id));
        bindHover(btn, 'doc_' + ch.id, () => ({
          title: ch.name,
          tag: isPicked ? '已永久生效' : (picked ? '互斥锁定' : '二选一理念'),
          desc: ch.desc,
          effect: ch.effectTag
        }));
        row.appendChild(btn);
      }
      wrap.appendChild(row);
      container.appendChild(wrap);
    }
  }

  function renderTraitsPanel(force = false) {
    renderDoctrinesSection(force);
    const sig = originSig(state.origin);
    if (!force && sig === traitsSig) return;
    traitsSig = sig;
    const sp = SHARED.getSpeciesById(state.origin.speciesId) || SHARED.SPECIES_CATALOG[0];
    const genus = SHARED.getGenusById(sp.genusId) || SHARED.GENERA[0];
    const hab = SHARED.getHabitatById(state.origin.habitat) || SHARED.HABITAT_OPTIONS[0];
    const mods = getMods();

    const hero = document.getElementById('traitsHeroCard');
    if (hero) {
      const spriteUri = SHARED.getSpeciesSpriteUri(sp);
      hero.innerHTML = `
        <div class="flex items-center gap-3">
          ${spriteUri ? `<img src="${spriteUri}" alt="${sp.name}" class="w-12 h-12 rounded-lg border border-stone-300 bg-white p-1 pixel-art-img shrink-0" />` : ''}
          <div class="min-w-0">
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="text-sm font-extrabold text-stone-900">${sp.name}</span>
              <span class="text-xs px-2 py-0.5 rounded-full border font-semibold ${genus.badgeCls}">${genus.name}</span>
              <span class="text-xs px-2 py-0.5 rounded-full bg-stone-200 text-stone-800 font-semibold">${hab.name}</span>
            </div>
            <p class="text-xs text-stone-600 mt-1">${sp.tagline}</p>
          </div>
        </div>
      `;
    }
    const cntEl = document.getElementById('activeEffectsCount');
    const grid = document.getElementById('activeEffectsGrid');
    if (cntEl) cntEl.textContent = `${mods.activeEffectsList.length} 项生效`;
    if (grid) {
      grid.innerHTML = mods.activeEffectsList.map(fx => {
        const cls = fx.tone === 'neg' ? 'bg-rose-50/90 border-rose-300 text-rose-950' : (fx.tone === 'env' ? 'bg-amber-50/90 border-amber-300 text-amber-950' : 'bg-white border-teal-300 text-stone-900');
        return `
          <div class="rounded-lg border p-2 text-xs ${cls}">
            <div class="flex items-center justify-between gap-1">
              <span class="font-bold">${fx.name}</span>
              <span class="text-xs opacity-75">${fx.source}</span>
            </div>
            <div class="mt-0.5 opacity-90">${fx.desc}</div>
          </div>
        `;
      }).join('');
    }
  }

  function renderQueue() {
    const badge = document.getElementById('queueCountBadge');
    const list = document.getElementById('queueList');
    if (badge) badge.textContent = `${state.queue.length}/${getMaxQueue()}`;
    if (!list) return;
    if (!state.queue.length) {
      list.innerHTML = '<div class="text-stone-400 py-1">队列为空（勾选排队或按住 Q 点击加入）</div>';
      return;
    }
    list.innerHTML = '';
    state.queue.forEach((item, idx) => {
      const label = item.kind === 'building' ? getBldView(item.id).name : getTechView(DATA.TECH_BY_ID[item.id]).name;
      const row = document.createElement('div');
      row.className = 'flex items-center justify-between gap-1 bg-stone-100 rounded px-2 py-0.5';
      row.innerHTML = `<span class="truncate">${idx + 1}. ${item.kind === 'tech' ? '🔬' : '🏗'} ${label}</span><button class="text-rose-700 font-bold px-1">✕</button>`;
      row.querySelector('button').addEventListener('click', () => { state.queue.splice(idx, 1); renderQueue(); });
      list.appendChild(row);
    });
  }

  function renderLogs() {
    const c = document.getElementById('logContainer');
    if (!c) return;
    const filtered = logFilter === 'all' ? state.logs : state.logs.filter(l => l.cat === logFilter);
    c.innerHTML = filtered.slice(0, 35).map(l => {
      const cls = l.cat === 'milestone' ? 'text-teal-900 font-semibold' : (l.cat === 'crisis' ? 'text-rose-800 font-semibold' : 'text-stone-700');
      return `<div class="${cls}"><span class="mono text-stone-400 mr-1">${l.time}</span>${l.text}</div>`;
    }).join('');
  }

  function syncZoneNavLabels() {
    const prof = getProfile();
    const isAq = !!prof.isAquatic;
    const active = SCENE.getActiveZone();
    const ls = typeof SCENE.getLayerState === 'function' ? SCENE.getLayerState() : null;
    const curLayer = ls ? ls.layer : (active === 'overview' ? 'capital' : 'district');
    const wrap = document.getElementById('stageWrap');
    const badge = document.getElementById('zoneStatusBadge');
    const exitBtn = document.getElementById('btnExitZone');
    const quick = document.getElementById('stageQuickStatus');
    const subRow = document.getElementById('zoneSubNavRow');
    const zoomGroup = document.getElementById('stageZoomControls');
    const zoomReset = document.getElementById('btnZoomReset');

    if (wrap) {
      wrap.classList.toggle('is-ocean-hud', isAq);
    }
    if (badge) {
      badge.textContent = ls ? ls.displayTitle : DATA.getZoneDisplayName(active, state, prof);
    }
    if (exitBtn) {
      const showUp = ls ? ls.canGoUp : (active !== 'overview');
      exitBtn.classList.toggle('hidden', !showUp);
      if (showUp && ls) {
        const upLabel = curLayer === 'interior' ? (isAq ? '↑ 返回礁区' : '↑ 返回城区')
          : (curLayer === 'district' ? (ls.subId === 'ocean' ? (isAq ? '↑ 返回海盆' : '↑ 返回大陆') : (isAq ? '↑ 返回主礁' : '↑ 返回主城'))
          : (curLayer === 'capital' ? (isAq ? '↑ 返回海盆' : '↑ 返回大陆') : '↑ 返回轨道'));
        exitBtn.textContent = upLabel;
      }
    }
    if (zoomGroup && ls) {
      zoomGroup.classList.toggle('hidden', !ls.pannable);
      if (zoomReset && ls.pannable) {
        zoomReset.textContent = `${Math.round((ls.zoom || 1) * 100)}%`;
      }
    }
    if (subRow) {
      subRow.classList.toggle('hidden', curLayer !== 'district');
    }

    // Sync 4-Layer + Unlocked Planet Breadcrumb Buttons (zero-spoiler: hide locked layers!)
    const planetUnlocked = !!(ls && ls.planetUnlocked);
    const showPlanetBtn = planetUnlocked || curLayer === 'planet';
    const showInteriorBtn = !ls || ls.hasBuiltInterior !== false || curLayer === 'interior';
    const sepPlanet = document.getElementById('sepLayerPlanet');
    const sepInterior = document.getElementById('sepLayerInterior');
    if (sepPlanet) sepPlanet.classList.toggle('hidden', !showPlanetBtn);
    if (sepInterior) sepInterior.classList.toggle('hidden', !showInteriorBtn);

    document.querySelectorAll('.world-layer-btn').forEach(btn => {
      const lid = btn.getAttribute('data-layer');
      const isCur = lid === curLayer;
      if (lid === 'planet') {
        btn.textContent = isAq ? '🌐 母星' : '🌐 全球';
        btn.className = `world-layer-btn${isCur ? ' is-active is-planet-active' : ''}${!showPlanetBtn ? ' hidden' : ''}`;
        return;
      }
      if (lid === 'interior') {
        btn.textContent = isAq ? '🔨 舱室' : '🔨 室内';
        btn.className = `world-layer-btn${isCur ? ' is-active' : ''}${!showInteriorBtn ? ' hidden' : ''}`;
        return;
      }
      if (lid === 'continent') btn.textContent = isAq ? '🗺️ 海盆' : '🗺️ 大陆';
      else if (lid === 'capital') btn.textContent = isAq ? '🏰 主礁' : '🏰 主城';
      else if (lid === 'district') btn.textContent = isAq ? '🏘️ 礁区' : '🏘️ 城区';
      btn.className = `world-layer-btn${isCur ? ' is-active' : ''}`;
    });

    const styleEZones = (state.era === 2 && !isAq && typeof SCENE.computeStyleEZoneState === 'function')
      ? SCENE.computeStyleEZoneState(state)
      : null;
    const unlockedZones = DATA.ZONES.filter(z => DATA.isZoneUnlocked(z.id, state) || !!(styleEZones && styleEZones[z.id]));
    const oceanUnlocked = !!(ls && ls.oceanUnlocked);
    const openRegionCount = unlockedZones.length + (oceanUnlocked ? 1 : 0);
    if (quick) quick.textContent = `已开辟 ${openRegionCount} 处区域`;

    document.querySelectorAll('.zone-nav-btn').forEach(btn => {
      const z = btn.getAttribute('data-zone');
      if (z === 'overview') {
        btn.textContent = isAq ? '主礁' : '主城';
        btn.className = `zone-nav-btn${curLayer === 'capital' ? ' is-active' : ''}`;
        return;
      }
      if (z === 'ocean') {
        const isOceanActive = curLayer === 'district' && active === 'ocean';
        if (!oceanUnlocked && !isOceanActive) {
          btn.className = 'zone-nav-btn is-ocean-btn hidden';
          return;
        }
        btn.textContent = isAq ? '深海洋流' : '远洋航道';
        btn.className = `zone-nav-btn is-ocean-btn${isOceanActive ? ' is-active' : ''}`;
        return;
      }
      const unlocked = DATA.isZoneUnlocked(z, state) || !!(styleEZones && styleEZones[z]);
      if (!unlocked) {
        btn.className = 'zone-nav-btn hidden';
        return;
      }
      btn.textContent = DATA.getZoneDisplayName(z, state, prof).slice(0, 4);
      btn.className = `zone-nav-btn${curLayer === 'district' && active === z ? ' is-active' : ''}`;
    });
  }

  function refreshFastUI() {
    const rates = computeRates();
    lastRates = rates;
    const prof = getProfile();
    const ei = getEraInfo();

    // 顶栏状态与时代进度条
    const titleEl = document.getElementById('civTitle');
    if (titleEl) titleEl.textContent = ei.title;

    document.querySelectorAll('[data-erastep]').forEach(sp => {
      const stepEra = Number(sp.getAttribute('data-erastep'));
      if (stepEra < state.era) {
        sp.className = 'px-1.5 py-0.5 rounded-full bg-teal-100 text-teal-900 font-bold';
      } else if (stepEra === state.era) {
        const activeCls = stepEra === 1 ? 'bg-amber-600 text-white' : (stepEra === 2 ? 'bg-emerald-700 text-white' : 'bg-slate-800 text-amber-50');
        sp.className = `px-1.5 py-0.5 rounded-full ${activeCls} font-bold`;
      } else {
        sp.className = 'px-1.5 py-0.5 rounded-full text-stone-400';
      }
    });

    const govBadge = document.getElementById('govHeaderBadge');
    if (govBadge) {
      govBadge.classList.toggle('hidden', state.era < 2 && !state.techs.city_charter);
      govBadge.textContent = DATA.getGovDisplay(DATA.GOV_BY_ID[state.gov], prof).name;
    }

    const pwrBadge = document.getElementById('powerHeaderBadge');
    if (pwrBadge) {
      pwrBadge.classList.toggle('hidden', !state.techs.mechanical_power);
      pwrBadge.textContent = `⚡ ${rates.power.powerUsed}/${rates.power.powerProd} MW`;
    }

    const season = getSeason();
    const weather = getWeather();
    const cwBadge = document.getElementById('clockWeatherBadge');
    if (cwBadge) {
      cwBadge.textContent = `${prof.isAquatic ? season.oceanChip : season.chip} · ${weather.icon}${prof.isAquatic ? weather.oceanName : weather.landName}`;
    }

    const mBadge = document.getElementById('moraleBadge');
    if (mBadge) {
      mBadge.textContent = `士气 ${rates.morale.value}%`;
      mBadge.className = `inline-flex items-center gap-1 text-xs px-2.5 py-0.5 rounded-full border font-semibold mono cursor-help ${rates.morale.value < 85 ? 'bg-rose-50 text-rose-800 border-rose-300' : (rates.morale.value >= 115 ? 'bg-emerald-50 text-emerald-900 border-emerald-300' : 'bg-white/90 text-stone-800 border-stone-300')}`;
    }

    // 左侧资源、成品、手动采集按钮
    renderBaseResources();
    renderCraftResources();
    const fWarn = document.getElementById('foodWarnBadge');
    if (fWarn) fWarn.classList.toggle('hidden', !rates.isStarving);

    const setTxt = (id, v) => { const e = document.getElementById(id); if (e) e.textContent = v; };
    setTxt('lblGatherFood', prof.manualLabels.food);
    setTxt('hintGatherFood', `+${getManualGain('food')} ${getResName('food')}`);
    setTxt('lblGatherLumber', prof.manualLabels.lumber);
    setTxt('hintGatherLumber', `+${getManualGain('lumber')} ${getResName('lumber')}`);
    const stBtn = document.getElementById('btnGatherStone');
    if (stBtn) {
      stBtn.classList.toggle('hidden', !isBaseResUnlocked('stone'));
      setTxt('lblGatherStone', prof.manualLabels.stone);
      setTxt('hintGatherStone', `+${getManualGain('stone')} ${getResName('stone')}`);
    }
    const oreBtn = document.getElementById('btnGatherOre');
    if (oreBtn) {
      const oreOpen = isBaseResUnlocked('copper') || isBaseResUnlocked('iron_ore');
      oreBtn.classList.toggle('hidden', !oreOpen);
      setTxt('lblGatherOre', prof.manualLabels.ore);
      setTxt('hintGatherOre', `+${getManualGain('ore')} ${isBaseResUnlocked('iron_ore') ? getResName('iron_ore') : getResName('copper')}`);
    }

    // 左侧文明概况卡
    const pct = computeEraProgressPct();
    setTxt('statEraPct', pct + '%');
    const bar = document.getElementById('eraProgressBar');
    if (bar) bar.style.width = pct + '%';
    setTxt('nextGoalText', getNextGoalHint());
    setTxt('statPop', `${state.pop} / ${getPopCap()}`);
    const pBar = document.getElementById('popGrowthBar');
    if (pBar) pBar.style.width = Math.min(100, Math.round((state.popProgress || 0) * 100)) + '%';
    setTxt('statMorale', `${rates.morale.value}% (上限 ${rates.morale.max}%)`);
    setTxt('statGlobalMult', `${Math.round(rates.globalFinal * 100)}%`);

    const pRow = document.getElementById('statPowerRow');
    if (pRow) {
      pRow.classList.toggle('hidden', !state.techs.mechanical_power);
      setTxt('statPowerMini', `${rates.power.powerUsed} / ${rates.power.powerProd} MW`);
    }
    const tRow = document.getElementById('statTaxRow');
    if (tRow) {
      tRow.classList.toggle('hidden', !state.techs.coinage);
      setTxt('statTaxRate', `${state.taxRate}% (${fmtRate(rates.taxIncome)})`);
    }
    const aRow = document.getElementById('statArmyRow');
    if (aRow) {
      aRow.classList.toggle('hidden', !state.techs.watchtower_tech);
      setTxt('statArmyPower', String(computeArmyPower(false)));
    }
    setTxt('statWondersMini', `石${state.wonders.stone} 青${state.wonders.bronze} 铁${state.wonders.iron}`);
    const sp = SHARED.getSpeciesById(state.origin.speciesId);
    const hab = SHARED.getHabitatById(state.origin.habitat);
    setTxt('statSpeciesMini', `${sp ? sp.name : '人类'} · ${hab ? hab.name : '河谷平原'}`);
    const cerBtn = document.getElementById('btnOpenCeremony');
    if (cerBtn) cerBtn.classList.toggle('hidden', !state.completed);

    // 政商外交页签按进度显露（Era 2+ 或已建成市集）
    const civicTabBtn = document.getElementById('tabCivicBtn');
    if (civicTabBtn) {
      const showCivic = state.era >= 2 || (state.buildings.market || 0) >= 1 || !!state.techs.barter_post;
      civicTabBtn.classList.toggle('hidden', !showCivic);
    }

    // 页签徽标计数
    const totBld = Object.values(state.buildings).reduce((s, v) => s + (v || 0), 0);
    setTxt('buildTabBadge', `(${totBld})`);
    setTxt('jobsTabBadge', `${state.pop}/${getPopCap()}`);
    const civicBadge = document.getElementById('civicTabBadge');
    if (civicBadge) {
      civicBadge.textContent = state.techs.iron_infantry ? `${getIntegratedProvinceCount()}/3省` : (state.techs.coinage ? `${state.taxRate}%税` : '易物');
    }
    const doneTechs = DATA.TECHS.filter(t => state.techs[t.id]).length;
    setTxt('techTabBadge', `${doneTechs}/${DATA.TECHS.length}`);
    const pickedDoc = Object.keys(state.doctrines || {}).filter(k => state.doctrines[k]).length;
    setTxt('traitsTabBadge', `${pickedDoc}/${DATA.DOCTRINES.length}`);

    // 事件药丸按钮
    const evPill = document.getElementById('btnEventPill');
    if (evPill) {
      evPill.classList.toggle('hidden', !state.activeEvent);
      if (state.activeEvent) {
        const ev = DATA.DILEMMA_BY_ID[state.activeEvent.id];
        if (ev) evPill.textContent = `⚡ ${DATA.getDilemmaEventDisplay(ev, prof).title}`;
      }
    }

    renderRaidBanner();
    syncZoneNavLabels();

    if (activeTab === 'build') renderBuildPanel(false);
    else if (activeTab === 'industry') renderIndustryPanel(false);
    else if (activeTab === 'civic') renderCivicPanel(false);
    else if (activeTab === 'tech') renderTechTreePanel(false);
    else if (activeTab === 'traits') renderTraitsPanel(false);
  }

  function renderAllPanels(force = false) {
    if (force) resetAllUISignatures();
    renderBuildPanel(true);
    renderIndustryPanel(true);
    renderCivicPanel(true);
    renderTechTreePanel(true);
    renderTraitsPanel(true);
    renderQueue();
    renderLogs();
    refreshFastUI();
  }

  function switchTab(tabName) {
    if (!['build', 'industry', 'civic', 'tech', 'traits'].includes(tabName)) return;
    activeTab = tabName;
    hoveredKey = null;
    hoveredFn = null;
    setHoverBox(null);
    document.querySelectorAll('.evolve-tab').forEach(b => b.classList.toggle('active', b.getAttribute('data-tab') === activeTab));
    document.getElementById('panelBuild').classList.toggle('hidden', activeTab !== 'build');
    document.getElementById('panelIndustry').classList.toggle('hidden', activeTab !== 'industry');
    document.getElementById('panelCivic').classList.toggle('hidden', activeTab !== 'civic');
    document.getElementById('panelTech').classList.toggle('hidden', activeTab !== 'tech');
    document.getElementById('panelTraits').classList.toggle('hidden', activeTab !== 'traits');
    refreshFastUI();
  }

  // =========================================================================
  // 15. 开局/继承/23物种快选模态框
  // =========================================================================
  let quickSelSpecies = 'homo_sapiens';
  let quickSelHabitat = 'valley';
  let quickSelImprints = ['fluid_membrane', 'heterotrophy'];
  let quickFilter = 'all';

  function startNewCiv(origin, previewEra = 'stone') {
    state = previewEra === 'bronze' || previewEra === 'iron'
      ? buildPreviewState(previewEra, origin)
      : createFreshState(origin);
    cachedOriginKey = '';
    const sp = SHARED.getSpeciesById(state.origin.speciesId);
    const ei = getEraInfo();
    addLog(`🔥 「${sp ? sp.name : '智慧生命'}」在${SHARED.getHabitatById(state.origin.habitat).name}启程，步入「${ei.name}」！`, 'milestone');
    if (SCENE.resetProgressionTracker) SCENE.resetProgressionTracker();
    SCENE.exitToOverview();
    saveGame();
    closeStartModal();
    renderAllPanels(true);
    return state;
  }

  function renderInheritTab() {
    const box = document.getElementById('inheritDetectedBox');
    if (!box) return;
    const found = detectEra0Origin();
    if (!found) {
      box.innerHTML = `
        <div class="text-sm font-bold text-stone-800">未检测到本机史前演化存档</div>
        <p class="text-xs text-stone-600 mt-1">你可以先去「史前演化」定型种族，或切换到右侧「自由选族」任选 23 物种立即启程！</p>
      `;
      return;
    }
    const sp = SHARED.getSpeciesById(found.speciesId);
    const hab = SHARED.getHabitatById(found.habitat);
    box.innerHTML = `
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <div class="text-xs font-bold text-teal-800">✓ 检测到本机史前演化物种档案</div>
          <div class="text-sm font-extrabold text-stone-900 mt-0.5">${sp ? sp.name : found.speciesId} · ${hab ? hab.name : found.habitat}</div>
          <div class="text-xs text-stone-600 mt-0.5">携印记 ${(found.imprints || []).length} 项 · 渡过大危机 ${(found.crisesSurvived || []).length} 场</div>
        </div>
        <button id="btnStartInherited" class="px-4 py-2 rounded-lg bg-teal-700 hover:bg-teal-800 text-white text-xs font-bold shrink-0">继承并从石器时代启程 →</button>
      </div>
    `;
    const btn = document.getElementById('btnStartInherited');
    if (btn) btn.addEventListener('click', () => startNewCiv(found, 'stone'));
  }

  function renderQuickTab() {
    const grid = document.getElementById('quickSpeciesGrid');
    const habList = document.getElementById('quickHabitatList');
    const impList = document.getElementById('quickImprintList');
    const sumEl = document.getElementById('quickSummaryText');
    if (!grid || !habList || !impList) return;

    const list = SHARED.SPECIES_CATALOG.filter(sp => {
      if (quickFilter === 'all') return true;
      const isAq = SHARED.isAquaticSpecies(sp.id);
      const g = SHARED.getGenusById(sp.genusId);
      if (quickFilter === 'aquatic') return isAq;
      if (quickFilter === 'plant') return g && g.kingdom === 'plant';
      if (quickFilter === 'fungi') return g && g.kingdom === 'fungi';
      return !isAq && g && g.kingdom === 'animal';
    });

    grid.innerHTML = '';
    for (const sp of list) {
      const sel = sp.id === quickSelSpecies;
      const btn = document.createElement('button');
      btn.className = `rounded-lg border p-2 text-left text-xs transition ${sel ? 'bg-teal-50 border-teal-600 ring-1 ring-teal-500' : 'bg-white border-stone-300 hover:border-amber-500'}`;
      const uri = SHARED.getSpeciesSpriteUri(sp);
      btn.innerHTML = `
        <div class="flex items-center gap-1.5">
          ${uri ? `<img src="${uri}" alt="${sp.name}" class="w-7 h-7 pixel-art-img shrink-0" />` : ''}
          <div class="min-w-0">
            <div class="font-bold text-stone-900 truncate">${sp.name}</div>
            <div class="text-stone-500 truncate">${sp.clade}</div>
          </div>
        </div>
      `;
      btn.addEventListener('click', () => {
        quickSelSpecies = sp.id;
        quickSelHabitat = SHARED.getRecommendedHabitat(sp);
        renderQuickTab();
      });
      grid.appendChild(btn);
    }

    habList.innerHTML = '';
    for (const h of SHARED.HABITAT_OPTIONS) {
      const sel = h.id === quickSelHabitat;
      const btn = document.createElement('button');
      btn.className = `rounded-lg border px-2 py-1.5 text-left text-xs ${sel ? 'bg-amber-50 border-amber-500 font-bold text-amber-950' : 'bg-stone-50 border-stone-300 text-stone-700'}`;
      btn.textContent = h.name;
      btn.addEventListener('click', () => { quickSelHabitat = h.id; renderQuickTab(); });
      habList.appendChild(btn);
    }

    impList.innerHTML = '';
    for (const imp of SHARED.EARLY_IMPRINTS) {
      const checked = quickSelImprints.includes(imp.id);
      const row = document.createElement('label');
      row.className = 'flex items-center gap-2 text-xs text-stone-700 cursor-pointer';
      row.innerHTML = `<input type="checkbox" class="accent-teal-700" ${checked ? 'checked' : ''} /> <span class="font-bold">${imp.name}</span><span class="text-stone-500 truncate">${imp.stoneEffectDesc}</span>`;
      row.querySelector('input').addEventListener('change', (e) => {
        if (e.target.checked) {
          quickSelImprints = quickSelImprints.filter(id => SHARED.getEarlyImprintById(id).group !== imp.group);
          quickSelImprints.push(imp.id);
        } else {
          quickSelImprints = quickSelImprints.filter(id => id !== imp.id);
        }
        renderQuickTab();
      });
      impList.appendChild(row);
    }

    if (sumEl) {
      const sp = SHARED.getSpeciesById(quickSelSpecies);
      const hab = SHARED.getHabitatById(quickSelHabitat);
      sumEl.innerHTML = `已选：<strong>${sp.name}</strong> · 地形 <strong>${hab.name}</strong> · 印记 ${quickSelImprints.length} 项`;
    }
  }

  function switchStartTab(tab) {
    document.querySelectorAll('.start-tab-btn').forEach(b => {
      const on = b.getAttribute('data-starttab') === tab;
      b.className = `start-tab-btn px-3 py-1.5 rounded-t-lg text-xs border border-b-0 ${on ? 'font-bold border-stone-300 bg-[#fcf9f2] text-teal-900' : 'font-semibold border-transparent text-stone-600 hover:text-stone-900'}`;
    });
    document.getElementById('startTabInherit').classList.toggle('hidden', tab !== 'inherit');
    document.getElementById('startTabQuick').classList.toggle('hidden', tab !== 'quick');
    if (tab === 'inherit') renderInheritTab();
    else renderQuickTab();
  }

  function openStartModal(allowClose, defaultTab) {
    const m = document.getElementById('startModal');
    if (!m) return;
    const cBtn = document.getElementById('btnCloseStartModal');
    if (cBtn) cBtn.classList.toggle('hidden', !allowClose);
    const hasEra0 = !!detectEra0Origin();
    switchStartTab(defaultTab || (hasEra0 ? 'inherit' : 'quick'));
    m.classList.remove('hidden');
    m.classList.add('flex');
  }

  function closeStartModal() {
    const m = document.getElementById('startModal');
    if (m) { m.classList.add('hidden'); m.classList.remove('flex'); }
  }

  // =========================================================================
  // 16. 视窗适配与事件绑定
  // =========================================================================
  function fitStageViewport() {
    const frame = document.getElementById('stageFrame');
    const stage = document.getElementById('bioStage');
    if (!frame || !stage) return;
    if (cinemaFullscreen) {
      stage.style.width = '100%';
      stage.style.height = '100%';
      SCENE.resize();
      return;
    }
    const maxH = stageExpanded
      ? Math.max(300, window.innerHeight - 76)
      : Math.min(720, Math.max(260, Math.round(window.innerHeight * 0.56)));
    const w = frame.clientWidth || 640;
    const targetW = Math.min(w, Math.round(maxH * (640 / 360)));
    stage.style.width = targetW + 'px';
    stage.style.height = Math.round(targetW * (360 / 640)) + 'px';
    SCENE.resize();
  }

  function setStageExpanded(on) {
    stageExpanded = !!on;
    if (stageExpanded && cinemaFullscreen) {
      cinemaFullscreen = false;
      if (document.body) document.body.classList.remove('sf-cinema-mode');
      const cbtn = document.getElementById('btnCinemaFullscreen');
      if (cbtn) {
        cbtn.textContent = '🎬 影院全屏';
        cbtn.classList.remove('is-active');
      }
    }
    const wrap = document.getElementById('stageWrap');
    if (wrap) {
      wrap.classList.toggle('is-expanded', stageExpanded);
      if (stageExpanded) wrap.classList.remove('is-cinema');
    }
    const btn = document.getElementById('btnExpandStage');
    if (btn) btn.textContent = stageExpanded ? '还原' : '大屏';
    fitStageViewport();
    if (typeof window !== 'undefined' && window.requestAnimationFrame) {
      window.requestAnimationFrame(fitStageViewport);
    }
  }

  function setCinemaFullscreen(on) {
    cinemaFullscreen = !!on;
    if (cinemaFullscreen && stageExpanded) {
      stageExpanded = false;
      const ebtn = document.getElementById('btnExpandStage');
      if (ebtn) ebtn.textContent = '大屏';
    }
    if (document.body) {
      document.body.classList.toggle('sf-cinema-mode', cinemaFullscreen);
    }
    const wrap = document.getElementById('stageWrap');
    if (wrap) {
      wrap.classList.toggle('is-cinema', cinemaFullscreen);
      if (cinemaFullscreen) wrap.classList.remove('is-expanded');
    }
    const btn = document.getElementById('btnCinemaFullscreen');
    if (btn) {
      btn.textContent = cinemaFullscreen ? '🎬 退出影院' : '🎬 影院全屏';
      btn.classList.toggle('is-active', cinemaFullscreen);
    }
    fitStageViewport();
    if (typeof window !== 'undefined' && window.requestAnimationFrame) {
      window.requestAnimationFrame(fitStageViewport);
    }
    return cinemaFullscreen;
  }

  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).catch(() => {});
    }
    return Promise.resolve();
  }

  function bindEvents() {
    const on = (id, ev, fn) => { const el = document.getElementById(id); if (el) el.addEventListener(ev, fn); };

    document.querySelectorAll('.evolve-tab').forEach(b => {
      b.addEventListener('click', () => switchTab(b.getAttribute('data-tab')));
    });
    document.querySelectorAll('.mult-btn').forEach(b => {
      b.addEventListener('click', () => {
        const v = b.getAttribute('data-mult');
        buyMult = v === 'max' ? 'max' : (Number(v) || 1);
        document.querySelectorAll('.mult-btn').forEach(x => {
          const onM = x.getAttribute('data-mult') === v;
          x.className = `mult-btn px-1.5 py-0.5 rounded ${onM ? 'bg-white text-teal-800 font-bold shadow-2xs' : 'text-stone-600 hover:text-stone-900'}`;
        });
        renderBuildPanel(true);
      });
    });

    on('btnPause', 'click', () => {
      paused = !paused;
      const b = document.getElementById('btnPause');
      if (b) b.textContent = paused ? '继续' : '暂停';
    });
    on('btnSpeed', 'click', () => {
      simSpeed = simSpeed === 1 ? 2 : (simSpeed === 2 ? 5 : 1);
      const b = document.getElementById('btnSpeed');
      if (b) b.textContent = simSpeed + 'x';
    });
    on('btnMute', 'click', () => {
      AudioFX.muted = !AudioFX.muted;
      const b = document.getElementById('btnMute');
      if (b) b.textContent = AudioFX.muted ? '音效: 关' : '音效: 开';
    });
    on('btnSwitchTribe', 'click', () => openStartModal(true, 'quick'));

    // 手动采集
    on('btnGatherFood', 'click', () => doManualGather('food'));
    on('btnGatherLumber', 'click', () => doManualGather('lumber'));
    on('btnGatherStone', 'click', () => doManualGather('stone'));
    on('btnGatherOre', 'click', () => doManualGather('ore'));

    // 四层世界层级导航 + 摄像机缩放
    document.querySelectorAll('.world-layer-btn').forEach(btn => {
      btn.addEventListener('click', (e) => {
        const lid = btn.getAttribute('data-layer');
        if (typeof SCENE.setLayer === 'function') {
          const ok = SCENE.setLayer(lid, undefined, { animate: true, force: lid === 'planet' && !!e.shiftKey });
          if (ok) AudioFX.tap(lid === 'continent' || lid === 'planet' ? 420 : 540, 0.055, 'triangle', 0.032);
        }
        syncZoneNavLabels();
      });
    });
    on('btnZoomIn', 'click', () => { if (typeof SCENE.zoomBy === 'function') SCENE.zoomBy(0.18); syncZoneNavLabels(); });
    on('btnZoomOut', 'click', () => { if (typeof SCENE.zoomBy === 'function') SCENE.zoomBy(-0.18); syncZoneNavLabels(); });
    on('btnZoomReset', 'click', () => { if (typeof SCENE.resetCamera === 'function') SCENE.resetCamera(false); syncZoneNavLabels(); });

    // 城区子场景导航
    document.querySelectorAll('.zone-nav-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const z = btn.getAttribute('data-zone');
        if (z === 'overview') SCENE.exitToOverview();
        else SCENE.enterZone(z);
        syncZoneNavLabels();
      });
    });
    on('btnExitZone', 'click', () => {
      if (typeof SCENE.goUpLayer === 'function') SCENE.goUpLayer({ animate: true });
      else SCENE.exitToOverview();
      AudioFX.tap(420, 0.055, 'triangle', 0.032);
      syncZoneNavLabels();
    });
    on('btnToggleBadges', 'click', () => {
      badgesVisible = !badgesVisible;
      const b = document.getElementById('btnToggleBadges');
      if (b) b.textContent = badgesVisible ? '标签: 开' : '标签: 关';
    });
    on('btnExpandStage', 'click', () => setStageExpanded(!stageExpanded));
    on('btnCinemaFullscreen', 'click', () => setCinemaFullscreen(!cinemaFullscreen));
    on('btnCloseEraPromo', 'click', () => { const e = document.getElementById('eraPromoBanner'); if (e) e.classList.add('hidden'); });
    on('btnRepelRaid', 'click', repelRaidClick);
    on('btnEventPill', 'click', openEventModal);
    on('btnDismissEvent', 'click', closeEventModal);
    on('btnJumpGov', 'click', () => switchTab('civic'));
    on('btnJumpDoctrine', 'click', () => switchTab('traits'));

    // 高炉与动力按钮
    on('btnFurnaceWoodDec', 'click', () => adjustFurnaceFuel('wood', -1));
    on('btnFurnaceWoodInc', 'click', () => adjustFurnaceFuel('wood', 1));
    on('btnFurnaceCoalDec', 'click', () => adjustFurnaceFuel('coal', -1));
    on('btnFurnaceCoalInc', 'click', () => adjustFurnaceFuel('coal', 1));
    on('btnFurnaceIronDec', 'click', () => adjustFurnaceOutput('iron', -1));
    on('btnFurnaceIronInc', 'click', () => adjustFurnaceOutput('iron', 1));
    on('btnFurnaceSteelDec', 'click', () => adjustFurnaceOutput('steel', -1));
    on('btnFurnaceSteelInc', 'click', () => adjustFurnaceOutput('steel', 1));
    on('btnFurnacePresetIron', 'click', () => applyFurnacePreset('iron'));
    on('btnFurnacePresetBal', 'click', () => applyFurnacePreset('balanced'));
    on('btnFurnacePresetSteel', 'click', () => applyFurnacePreset('steel'));
    on('btnMillPowerDec', 'click', () => adjustMillPowerSlots(-1));
    on('btnMillPowerInc', 'click', () => adjustMillPowerSlots(1));

    // 政商外交按钮
    on('taxSlider', 'input', (e) => setTaxRate(e.target.value));
    document.querySelectorAll('.tax-preset-btn').forEach(b => {
      b.addEventListener('click', () => {
        const v = b.getAttribute('data-taxset');
        setTaxRate(v === 'max' ? getMaxTaxRate() : Number(v));
      });
    });
    on('btnFestival', 'click', triggerFestival);
    on('btnRecruitGold', 'click', hireMercenaries);
    on('btnHireMercs', 'click', hireMercenaries);
    on('btnDeclareUnification', 'click', declareUnification);

    // 科技时代过滤
    document.querySelectorAll('.tech-era-btn').forEach(b => {
      b.addEventListener('click', () => {
        techEraFilter = b.getAttribute('data-techera');
        document.querySelectorAll('.tech-era-btn').forEach(x => {
          const act = x.getAttribute('data-techera') === techEraFilter;
          x.className = `tech-era-btn px-2.5 py-1 rounded text-xs ${act ? 'bg-teal-700 text-white font-bold' : 'bg-white border border-stone-300 text-stone-700'}`;
        });
        renderTechTreePanel(true);
      });
    });

    // 队列与日志过滤
    on('chkQueueMode', 'change', (e) => { state.queueMode = !!e.target.checked; });
    document.querySelectorAll('.log-filter-btn').forEach(b => {
      b.addEventListener('click', () => {
        logFilter = b.getAttribute('data-logfilter');
        document.querySelectorAll('.log-filter-btn').forEach(x => {
          const act = x.getAttribute('data-logfilter') === logFilter;
          x.className = `log-filter-btn px-1.5 py-0.5 rounded ${act ? 'bg-teal-800 text-white font-medium' : 'text-stone-600 hover:bg-stone-200'}`;
        });
        renderLogs();
      });
    });

    // 开局模态框
    document.querySelectorAll('.start-tab-btn').forEach(b => {
      b.addEventListener('click', () => switchStartTab(b.getAttribute('data-starttab')));
    });
    document.querySelectorAll('.qfilter-btn').forEach(b => {
      b.addEventListener('click', () => {
        quickFilter = b.getAttribute('data-qfilter');
        document.querySelectorAll('.qfilter-btn').forEach(x => {
          const act = x.getAttribute('data-qfilter') === quickFilter;
          x.className = `qfilter-btn px-2 py-0.5 rounded text-xs ${act ? 'bg-teal-800 text-white font-semibold' : 'bg-white border border-stone-300 text-stone-700'}`;
        });
        renderQuickTab();
      });
    });
    on('btnCloseStartModal', 'click', closeStartModal);
    on('btnQuickStart', 'click', () => {
      const selEl = document.getElementById('quickStartEraSelect');
      const eraMode = selEl ? selEl.value : 'stone';
      startNewCiv({
        speciesId: quickSelSpecies,
        habitat: quickSelHabitat,
        imprints: [...quickSelImprints],
        crisesSurvived: ['oxygen'],
        source: 'quick'
      }, eraMode);
    });
    on('btnParsePriorCode', 'click', () => {
      const inp = document.getElementById('inheritCodeInput');
      const msg = document.getElementById('inheritCodeMsg');
      const decoded = decodeJsonBase64(inp ? inp.value : '');
      const norm = SHARED.normalizeOrigin(decoded, 'code_import');
      if (!norm) {
        if (msg) msg.textContent = '档案码格式无效，请检查后重试。';
        return;
      }
      startNewCiv(norm, 'stone');
    });

    // 存档模态框
    on('btnSaveModal', 'click', () => {
      const m = document.getElementById('saveModal');
      const box = document.getElementById('saveStringBox');
      if (box) box.value = encodeJsonBase64(state);
      if (m) { m.classList.remove('hidden'); m.classList.add('flex'); }
    });
    on('btnCloseSaveModal', 'click', () => {
      const m = document.getElementById('saveModal');
      if (m) { m.classList.add('hidden'); m.classList.remove('flex'); }
    });
    on('btnExportSave', 'click', () => {
      const str = encodeJsonBase64(state);
      const box = document.getElementById('saveStringBox');
      if (box) box.value = str;
      copyText(str).then(() => { const f = document.getElementById('saveFeedback'); if (f) f.textContent = '存档已复制到剪贴板！'; });
    });
    on('btnImportSave', 'click', () => {
      const box = document.getElementById('saveStringBox');
      const raw = decodeJsonBase64(box ? box.value : '');
      const f = document.getElementById('saveFeedback');
      if (hydrateSave(raw)) {
        saveGame();
        renderAllPanels(true);
        if (f) f.textContent = '导入成功！';
      } else if (f) {
        f.textContent = '导入失败：无效的存档字符串。';
      }
    });
    on('btnHardReset', 'click', () => {
      try { localStorage.removeItem(SAVE_KEY); } catch (_) {}
      startNewCiv(state.origin, 'stone');
      const m = document.getElementById('saveModal');
      if (m) { m.classList.add('hidden'); m.classList.remove('flex'); }
      showToast('已重置文明进度至石器时代开局');
    });

    // 通关盛典模态框
    on('btnOpenCeremony', 'click', openCeremonyModal);
    on('btnContinueSandbox', 'click', () => {
      const m = document.getElementById('ceremonyModal');
      if (m) { m.classList.add('hidden'); m.classList.remove('flex'); }
    });
    on('btnCopyCivSeed', 'click', () => {
      const code = encodeJsonBase64(buildCivHandoff());
      copyText(code).then(() => { const f = document.getElementById('ceremonyFeedback'); if (f) f.textContent = '工业传承档案码已复制！'; });
    });

    // 键盘快捷键
    window.addEventListener('keydown', (e) => {
      if (e.key === 'q' || e.key === 'Q') qKeyDown = true;
      if (e.key === 'Escape') {
        if (cinemaFullscreen) setCinemaFullscreen(false);
        else if (stageExpanded) setStageExpanded(false);
        else if (typeof SCENE.goUpLayer === 'function') { SCENE.goUpLayer({ animate: true }); syncZoneNavLabels(); }
        else if (SCENE.getActiveZone() !== 'overview') { SCENE.exitToOverview(); syncZoneNavLabels(); }
        closeEventModal();
      }
    });
    window.addEventListener('keyup', (e) => { if (e.key === 'q' || e.key === 'Q') qKeyDown = false; });
    window.addEventListener('resize', fitStageViewport);
  }

  // =========================================================================
  // 17. 调试与自动化测试接口（window.STARFIRE_CIV_DEBUG & window.__civ）
  // =========================================================================
  const DEBUG_API = {
    state: () => state,
    mods: () => getMods(),
    profile: () => getProfile(),
    rates: () => lastRates || computeRates(),
    getPowerState: computePowerState,
    getResourceCap,
    getPopCap,
    getJobCap,
    getMaxQueue,
    computeCraftYieldMult,
    getBuildingCost,
    getBuildingTier: (id) => DATA.getBuildingTier(id, state),
    getBuildingDisplay: (id) => getBldView(id),
    getTechCost,
    getWonderStageCost,
    computeArmyPower,
    getTradeRouteCap,
    getUsedTradeRoutes,
    startWith(speciesId, habitatId, imprints, previewEra = 'stone') {
      return startNewCiv({
        speciesId: speciesId || 'homo_sapiens',
        habitat: habitatId || SHARED.getRecommendedHabitat(speciesId || 'homo_sapiens'),
        imprints: imprints || ['fluid_membrane', 'heterotrophy'],
        crisesSurvived: ['oxygen'],
        source: 'debug'
      }, previewEra);
    },
    loadPreview(previewEra, speciesId, habitatId) {
      return startNewCiv({
        speciesId: speciesId || state.origin.speciesId || 'homo_sapiens',
        habitat: habitatId || state.origin.habitat || SHARED.getRecommendedHabitat(speciesId || 'homo_sapiens'),
        imprints: state.origin.imprints || ['fluid_membrane', 'heterotrophy'],
        crisesSurvived: ['oxygen'],
        source: 'preview'
      }, previewEra);
    },
    enterZone: (z) => { const ok = SCENE.enterZone(z); syncZoneNavLabels(); return ok; },
    exitZone: () => { SCENE.exitToOverview(); syncZoneNavLabels(); },
    setLayer: (l, sub, opts) => { const ok = typeof SCENE.setLayer === 'function' ? SCENE.setLayer(l, sub, opts) : false; syncZoneNavLabels(); return ok; },
    getLayerState: () => (typeof SCENE.getLayerState === 'function' ? SCENE.getLayerState() : null),
    goUpLayer: (opts) => { const ok = typeof SCENE.goUpLayer === 'function' ? SCENE.goUpLayer(opts) : false; syncZoneNavLabels(); return ok; },
    zoomBy: (d) => { const ok = typeof SCENE.zoomBy === 'function' ? SCENE.zoomBy(d) : false; syncZoneNavLabels(); return ok; },
    resetCamera: (instant) => { const ok = typeof SCENE.resetCamera === 'function' ? SCENE.resetCamera(instant) : false; syncZoneNavLabels(); return ok; },
    setCinemaFullscreen,
    isCinemaFullscreen: () => cinemaFullscreen,
    setDayHour: (h) => (typeof SCENE.setStyleEHour === 'function' ? SCENE.setStyleEHour(h) : null),
    getStyleEState: () => (typeof SCENE.getStyleEState === 'function' ? SCENE.getStyleEState() : null),
    getSceneDebug: () => (typeof SCENE.getDebugInfo === 'function' ? SCENE.getDebugInfo() : null),
    isZoneUnlocked: (z) => DATA.isZoneUnlocked(z, state),
    doManualGather,
    researchTech,
    buildStructure,
    buildWonderStage,
    craftManual,
    assignJob,
    setDefaultJob,
    adjustFurnaceFuel,
    adjustFurnaceOutput,
    applyFurnacePreset,
    adjustMillPowerSlots,
    togglePowerModule,
    doBarterTrade,
    setTaxRate,
    selectGovernment,
    selectDoctrine,
    marketTrade,
    adjustTradeRoute,
    clearTradeRoute,
    spyNeighbor,
    allyNeighbor,
    raidNeighbor,
    tributeNeighbor,
    occupyProvince,
    annexProvince,
    purchaseProvince,
    declareUnification,
    hireMercenaries,
    triggerFestival,
    startScoutMission,
    triggerEvent,
    openEventModal,
    closeEventModal,
    resolveEventChoice,
    triggerRaid: () => startRaid(true),
    repelRaidClick,
    handleZoneAction,
    stepSimulation,
    switchTab,
    setBuildCategoryFilter,
    toggleBuildCategory,
    openCeremony: openCeremonyModal,
    setSeasonProgress(v) {
      state.seasonProgress = (((Number(v) || 0) % 4) + 4) % 4;
      refreshFastUI();
      return state.seasonProgress;
    },
    hydrateSave(raw) { const ok = hydrateSave(raw); if (ok) renderAllPanels(true); return ok; },
    renderAll(force = true) { renderAllPanels(force); },
    save: saveGame
  };

  window.STARFIRE_CIV_DEBUG = DEBUG_API;
  window.__civ = DEBUG_API;

  // =========================================================================
  // 18. 启动入口（支持 ?from=era0、?preview=bronze / ?preview=iron）
  // =========================================================================
  function boot() {
    if (typeof document === 'undefined') return;
    const canvas = document.getElementById('pixelStageCanvas');
    SCENE.init(canvas, {
      onEnterZone: () => { AudioFX.tap(540, 0.055, 'triangle', 0.032); syncZoneNavLabels(); },
      onExitOverview: () => { AudioFX.tap(420, 0.055, 'triangle', 0.032); syncZoneNavLabels(); },
      onLayerChange: () => { syncZoneNavLabels(); },
      onLockedZoneClick: handleLockedZoneClick,
      onZoneAction: handleZoneAction,
      onHoverChange: (info, px, py) => { if (!hoveredKey) setHoverBox(info, px, py); }
    });

    bindEvents();
    fitStageViewport();

    const params = new URLSearchParams(window.location.search);
    const fromEra0 = params.get('from') === 'era0';
    const preview = params.get('preview'); // 'bronze' | 'iron'
    const loaded = loadSavedGame();

    if (preview === 'bronze' || preview === 'iron') {
      const origin = (loaded && state.origin) || detectEra0Origin() || createDefaultOrigin();
      startNewCiv(origin, preview);
    } else if (fromEra0) {
      const era0 = detectEra0Origin();
      if (era0 && !loaded) {
        startNewCiv(era0, 'stone');
      } else if (era0 && loaded && state.origin.speciesId !== era0.speciesId) {
        renderAllPanels(true);
        openStartModal(true, 'inherit');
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
        era: state.era,
        profile: getProfile(),
        mods: getMods(),
        species: SHARED.getSpeciesById(state.origin.speciesId),
        season: getSeason(),
        seasonProgress: getSeasonProgress(),
        weather: getWeather(),
        morale: rates.morale.value,
        pop: state.pop,
        popCap: getPopCap(),
        wonders: state.wonders,
        raid: state.raid,
        tradeCount: getUsedTradeRoutes(),
        gov: state.gov,
        neighbors: state.neighbors,
        unified: !!state.unified,
        powerProd: rates.power.powerProd,
        powerUsed: rates.power.powerUsed,
        millPowerSlots: rates.power.millPowerSlots,
        millTotal: rates.power.mills,
        powerActive: rates.power.active,
        activeBoilers: rates.power.activeBoilers,
        furnace: rates.furnace,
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

  if (typeof document !== 'undefined') {
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
    else boot();
  }
})();
