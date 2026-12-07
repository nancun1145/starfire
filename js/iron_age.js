// 星火 · 第 3 时代（铁器时代 · 帝国与机械黎明）核心模拟引擎、持久 DOM 界面、高炉动力行省与存档系统
(function () {
  'use strict';

  const SHARED = window.STARFIRE_SHARED;
  const DATA = window.STARFIRE_IRON_DATA;
  const PRESTIGE = window.STARFIRE_PRESTIGE || {
    getGlobalMult: () => 1.0,
    getCreepDelta: () => 0.0,
    getStorageMult: () => 1.0,
    getCraftSpeedMult: () => 1.0,
    getCraftYieldMult: () => 1.0,
    getQueueMult: () => 1
  };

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
  const SCENE = window.STARFIRE_IRON_SCENE || NOOP_SCENE;

  const SAVE_KEY = 'starfire_era3_v1';
  const ERA2_HANDOFF_KEY = 'starfire_era2_handoff';
  const ERA2_SAVE_KEY = 'starfire_era2_v1';
  const ERA1_HANDOFF_KEY = 'starfire_era1_handoff';
  const ERA1_SAVE_KEY = 'starfire_era1_v1';
  const ERA0_HANDOFF_KEY = 'starfire_era0_handoff';
  const ERA0_SAVE_KEY = 'starfire_era0_v5';
  const ERA3_HANDOFF_KEY = 'starfire_era3_handoff';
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
    tap(freq = 420, dur = 0.055, type = 'triangle', vol = 0.035) {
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
      [349.23, 440, 523.25, 698.46].forEach((f, i) => {
        setTimeout(() => this.tap(f, 0.16, 'triangle', 0.038), i * 55);
      });
    },
    alert() {
      [295, 225].forEach((f, i) => {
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
    return { food: 0, lumber: 0, stone: 0, iron_ore: 0, coal: 0 };
  }

  function createFreshProvinces() {
    const out = {};
    for (const p of DATA.PROVINCES) {
      out[p.id] = {
        status: 'independent', // 'independent' | 'occupied' | 'annexed' | 'purchased'
        hstl: p.hstl,
        unrest: p.unrest,
        spies: 0,
        lockedSoldiers: 0,
        cooldown: 0
      };
    }
    return out;
  }

  function createDefaultFurnace() {
    return {
      woodSlots: 0,
      coalSlots: 0,
      ironModeSlots: 0,
      steelModeSlots: 0
    };
  }

  function createDefaultPower() {
    return {
      millPowerSlots: 0,
      enabled: {
        mines: true,
        cement: true,
        craft: true,
        academy: true
      }
    };
  }

  function normalizeIronOrigin(raw, sourceLabel) {
    const base = SHARED.normalizeOrigin(raw, sourceLabel);
    if (!base) return null;
    const src = (raw && raw.era2Result) ? raw.era2Result : ((raw && raw.era1Result) ? raw.era1Result : raw);
    if (src && typeof src === 'object') {
      if (src.era === 2) {
        base.fromEra2 = true;
        if (Number.isFinite(Number(src.wonderStage))) {
          base.era2WonderStage = Math.max(0, Math.min(4, Math.floor(Number(src.wonderStage))));
        }
        if (src.wonderName) base.era2WonderName = String(src.wonderName);
      } else if (src.era === 1) {
        base.fromEra1 = true;
        if (Number.isFinite(Number(src.wonderStage))) {
          base.era1WonderStage = Math.max(0, Math.min(4, Math.floor(Number(src.wonderStage))));
        }
        if (src.wonderName) base.era1WonderName = String(src.wonderName);
      }
      if (Number.isFinite(Number(src.era2WonderStage))) {
        base.era2WonderStage = Math.max(0, Math.min(4, Math.floor(Number(src.era2WonderStage))));
      }
      if (src.era2WonderName) base.era2WonderName = String(src.era2WonderName);
      if (Number.isFinite(Number(src.era1WonderStage))) {
        base.era1WonderStage = Math.max(0, Math.min(4, Math.floor(Number(src.era1WonderStage))));
      }
      if (src.era1WonderName) base.era1WonderName = String(src.era1WonderName);
    }
    return base;
  }

  function createFreshState(origin) {
    const norm = normalizeIronOrigin(origin) || normalizeIronOrigin({ speciesId: 'homo_sapiens', habitat: 'valley' });
    const prof = DATA.getTribeProfile(norm);
    const buildings = createZeroBuildings();
    buildings.stone_townhouse = 1; // Evolve 冷启动：仅 1 座连屋 -> 4 人口上限

    const jobs = createZeroJobs();
    jobs.farmer = 1;
    jobs.lumberjack = 1;
    jobs.iron_miner = 1;

    const firstTechName = DATA.getTechDisplay(DATA.TECH_BY_ID.bloomery_iron, prof).name;
    const legacyGold = (norm.era2WonderStage >= 4) ? 25 : 0;

    return {
      version: SAVE_VERSION,
      started: true,
      origin: norm,
      resources: {
        food: 28,
        lumber: 22,
        stone: 20,
        iron_ore: 8,
        coal: 0,
        gold: 15 + legacyGold,
        knowledge: 0
      },
      crafts: { iron: 0, steel: 0, cement: 0, glass: 0 },
      buildings,
      techs: {},
      doctrines: { school_fork: null, empire_fork: null },
      wonderStage: 0,
      pop: 3,
      popProgress: 0,
      peakPop: 3,
      jobs,
      defaultJob: 'farmer',
      artisanFocus: 'auto', // 'auto' | 'iron' | 'glass'
      furnace: createDefaultFurnace(),
      power: createDefaultPower(),
      taxRate: 0,            // 解锁 mint_reform 后默认设为 20%
      gov: 'city_confederacy',
      govCooldown: 0,
      tradeRoutes: createZeroTradeRoutes(),
      provinces: createFreshProvinces(),
      unified: false,
      mercBoostTimer: 0,
      warWearyTimer: 0,
      queue: [],
      queueTimer: 0,
      totalDays: 1,
      dayTimer: 0,
      seasonProgress: 0.15,  // 连续四季进度 0.0 -> 4.0（每季 ~100s）
      weatherId: 'sunny',
      weatherTimer: 0,
      festivalTimer: 0,
      festivalCooldown: 0,
      furnaceBoostTimer: 0,
      craftBoostTimer: 0,
      millBoostTimer: 0,
      siloAirTimer: 0,
      observeBoostTimer: 0,
      pressBoostTimer: 0,
      drillBoostTimer: 0,
      eventMoraleDelta: 0,
      eventMoraleTimer: 0,
      activeEvent: null,
      eventCooldown: 85,
      eventHistory: [],
      hotspotCooldowns: {},
      raid: { phase: 'none', id: '', name: '', zone: 'citadel', power: 0, manualHits: 0, remaining: 0, maxTime: 0, sprite: '', nextIn: 175 },
      era3Completed: false,
      era3Result: null,
      ceremonyShown: false,
      logs: [
        {
          id: 1,
          day: 1,
          cat: 'milestone',
          text: prof.isAquatic
            ? `🌊 【${norm.speciesName}】在${norm.habitatName}奠基铁器时代首座深海海国！3 位先驱白手起家，先研究「${firstTechName}」迈向裂谷炼钢与潮汐动力。`
            : `⚙ 【${norm.speciesName}】在${norm.habitatName}奠基铁器时代首座帝国王都！3 位先驱白手起家，先研究「${firstTechName}」迈向鼓风炼钢与机械动力。`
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

  // 持久 DOM 签名守卫（绝不在 100ms 刷新时重建交互控件 DOM）
  const sig = {
    baseRes: '',
    craftRes: '',
    wonder: '',
    quickTech: '',
    buildings: '',
    powerMods: '',
    jobs: '',
    artisanFocus: '',
    gov: '',
    doctrines: '',
    market: '',
    tradeRoutes: '',
    provinces: '',
    techTree: '',
    traits: '',
    queue: '',
    logs: '',
    zoneNav: ''
  };

  function originSig(o) {
    if (!o) return '';
    return `${o.speciesId}|${o.habitat}|${(o.imprints || []).join(',')}|${(o.crisesSurvived || []).join(',')}|w2:${o.era2WonderStage || 0}|w1:${o.era1WonderStage || 0}`;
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
    const g = DATA.GOV_BY_ID[govId] || DATA.GOV_BY_ID.city_confederacy;
    return DATA.getGovDisplay(g, getProfile());
  }

  function getProvinceView(provId) {
    const p = DATA.PROVINCE_BY_ID[provId];
    return DATA.getProvinceDisplay(p, getProfile());
  }

  function getPowerModView(modId) {
    const pm = DATA.POWER_MODULE_BY_ID[modId];
    return DATA.getPowerModuleDisplay(pm, getProfile());
  }

  function isBaseResUnlocked(resId) {
    if (resId === 'food' || resId === 'lumber' || resId === 'stone' || resId === 'iron_ore' || resId === 'gold' || resId === 'knowledge') return true;
    if (resId === 'coal') return !!state.techs.coal_prospecting;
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
  // 3. 四大铁器核心机制状态计算（双轴高炉、机械动力网格、三省一统、学院协同）
  // =========================================================================
  function syncFurnaceSlots() {
    if (!state.furnace || typeof state.furnace !== 'object') state.furnace = createDefaultFurnace();
    const total = state.buildings.blast_furnace || 0;
    const f = state.furnace;
    f.woodSlots = Math.max(0, Math.min(total, Math.trunc(f.woodSlots || 0)));
    f.coalSlots = isBaseResUnlocked('coal') ? Math.max(0, Math.min(total, Math.trunc(f.coalSlots || 0))) : 0;
    if (f.woodSlots + f.coalSlots > total) {
      f.woodSlots = Math.max(0, total - f.coalSlots);
    }
    f.ironModeSlots = Math.max(0, Math.min(total, Math.trunc(f.ironModeSlots || 0)));
    f.steelModeSlots = isCraftUnlocked('steel') ? Math.max(0, Math.min(total, Math.trunc(f.steelModeSlots || 0))) : 0;
    if (f.ironModeSlots + f.steelModeSlots > total) {
      f.steelModeSlots = Math.max(0, total - f.ironModeSlots);
    }
    return f;
  }

  function syncPowerSlots() {
    if (!state.power || typeof state.power !== 'object') state.power = createDefaultPower();
    if (!state.power.enabled || typeof state.power.enabled !== 'object') {
      state.power.enabled = { mines: true, cement: true, craft: true, academy: true };
    }
    const mills = state.buildings.watermill_estate || 0;
    state.power.millPowerSlots = Math.max(0, Math.min(mills, Math.trunc(state.power.millPowerSlots || 0)));
    return state.power;
  }

  function hasDoctrine(choiceId) {
    if (!state.doctrines || typeof state.doctrines !== 'object') return false;
    return state.doctrines.school_fork === choiceId || state.doctrines.empire_fork === choiceId;
  }

  function getUnpickedUnlockedDoctrineFork() {
    if (!DATA.DOCTRINES) return null;
    for (const fork of DATA.DOCTRINES) {
      if (state.techs[fork.unlockTech] && !(state.doctrines && state.doctrines[fork.id])) {
        return fork;
      }
    }
    return null;
  }

  function selectDoctrine(forkId, choiceId) {
    const fork = DATA.DOCTRINE_BY_ID && DATA.DOCTRINE_BY_ID[forkId];
    if (!fork) return false;
    if (fork.unlockTech && !state.techs[fork.unlockTech]) {
      showToast(`请先研究「${getTechView(DATA.TECH_BY_ID[fork.unlockTech]).name}」`);
      return false;
    }
    if (!state.doctrines || typeof state.doctrines !== 'object') {
      state.doctrines = { school_fork: null, empire_fork: null };
    }
    if (state.doctrines[forkId]) {
      showToast('该国策分岔已永久确立，无法更改');
      return false;
    }
    const ch = (fork.choices || []).find(c => c.id === choiceId);
    if (!ch) return false;
    state.doctrines[forkId] = choiceId;
    const cv = DATA.getDoctrineChoiceDisplay(ch, getProfile());
    AudioFX.chord();
    addLog(`🧭 永久确立国策「${cv.name}」：${cv.effectTag}`, 'milestone');
    showToast(`🧭 已确立「${cv.name}」`);
    SCENE.spawnInteractiveHint('capital', `国策: ${cv.name}`, '#99f6e4');
    saveGame();
    renderAllPanels(true);
    return true;
  }

  function getPowerModuleMW(pm) {
    if (!pm) return 0;
    if (pm.id === 'academy') {
      return pm.mw + (state.buildings.observatory || 0);
    }
    return pm.mw;
  }

  function computePowerState() {
    syncPowerSlots();
    const mills = state.buildings.watermill_estate || 0;
    const millPowerSlots = state.power.millPowerSlots;
    const millGrindSlots = Math.max(0, mills - millPowerSlots);

    const boilers = state.buildings.steam_boiler || 0;
    const hasCoalForBoiler = boilers > 0 && isBaseResUnlocked('coal') && ((state.resources.coal || 0) > 0.5 || (state.buildings.coal_mine || 0) > 0 || (state.jobs.coal_miner || 0) > 0);
    const activeBoilers = hasCoalForBoiler ? boilers : 0;
    const mwPerBoiler = state.techs.pressure_safety_valves ? 6 : 5;
    const wonderMW = (state.wonderStage || 0) >= 3 ? 3 : 0;

    const powerProd = millPowerSlots * 2 + activeBoilers * mwPerBoiler + wonderMW;
    let remaining = powerProd;
    let powerUsed = 0;
    let powerDemand = 0;

    const active = {};
    const brownout = {};
    const moduleMW = {};
    const gridUnlocked = !!state.techs.waterwheel_drive || powerProd > 0;

    for (const pm of DATA.POWER_MODULES) {
      const needMw = getPowerModuleMW(pm);
      moduleMW[pm.id] = needMw;
      const en = !!state.power.enabled[pm.id];
      if (!gridUnlocked || !en) {
        active[pm.id] = false;
        brownout[pm.id] = false;
        continue;
      }
      powerDemand += needMw;
      if (remaining >= needMw) {
        active[pm.id] = true;
        brownout[pm.id] = false;
        remaining -= needMw;
        powerUsed += needMw;
      } else {
        active[pm.id] = false;
        brownout[pm.id] = true;
      }
    }

    const boostScale = (state.techs.mechanical_gears ? 1.15 : 1.0)
      * (state.techs.brass_bearings ? 1.08 : 1.0)
      * (state.techs.high_pressure_boiler ? 1.10 : 1.0)
      * (hasDoctrine('heavy_machinery') ? 1.10 : 1.0);
    const mineBonusPct = (state.techs.mine_drainage_pump ? 0.24 : 0.18) * boostScale;
    const cementBonusPct = 0.20 * boostScale;
    const craftBonusPct = 0.18 * boostScale;
    const academyRatePct = 0.15 * boostScale;

    return {
      gridUnlocked,
      mills,
      millPowerSlots,
      millGrindSlots,
      boilers,
      activeBoilers,
      mwPerBoiler,
      boilerCoalBurn: activeBoilers * 0.40 * (state.techs.pressure_safety_valves ? 0.85 : 1.0),
      wonderMW,
      powerProd,
      powerUsed,
      powerDemand,
      powerFree: Math.max(0, powerProd - powerUsed),
      moduleMW,
      active,
      brownout,
      boostScale,
      mineBonusPct,
      cementBonusPct,
      craftBonusPct,
      academyRatePct
    };
  }

  function getIntegratedProvinceCount() {
    let n = 0;
    for (const p of DATA.PROVINCES) {
      const st = state.provinces[p.id];
      if (st && st.status !== 'independent') n++;
    }
    return n;
  }

  function getTotalLockedSoldiers() {
    if (state.unified) return 0;
    let sum = 0;
    for (const p of DATA.PROVINCES) {
      const st = state.provinces[p.id];
      if (st && st.status === 'occupied') sum += Math.max(0, Math.trunc(st.lockedSoldiers || 0));
    }
    return sum;
  }

  function getPurchasedUpkeepCount() {
    if (state.unified || state.gov === 'federation') return 0;
    let n = 0;
    for (const p of DATA.PROVINCES) {
      if (state.provinces[p.id]?.status === 'purchased') n++;
    }
    return n;
  }

  function getAnnexStressCount() {
    if (state.unified || state.gov === 'federation') return 0;
    let n = 0;
    for (const p of DATA.PROVINCES) {
      if (state.provinces[p.id]?.status === 'annexed') n++;
    }
    return n;
  }

  function getMaxTaxRate() {
    if (!state.techs.mint_reform) return 0;
    return state.gov === 'guild_commonwealth' ? 55 : 45;
  }

  function getTradeRouteCap() {
    const ports = state.buildings.grand_port || 0;
    if (ports < 1) return 0;
    let cap = ports * 3;
    if ((state.wonderStage || 0) >= 2) cap += 2;
    if (state.techs.rail_canal_grid) cap += 3;
    if (state.techs.naval_compass) cap += 2;
    if (hasDoctrine('autonomous_provinces')) cap += 2;
    return cap;
  }

  function getUsedTradeRoutes() {
    let sum = 0;
    for (const k of ['food', 'lumber', 'stone', 'iron_ore', 'coal']) {
      sum += Math.abs(Math.trunc(state.tradeRoutes[k] || 0));
    }
    return sum;
  }

  function getTradeDiscountMult() {
    const mods = getMods();
    let mult = mods.tradeDiscountMult || 1.0;
    if (state.gov === 'guild_commonwealth') mult *= 0.84;
    if (state.gov === 'federation') mult *= 0.90;
    if (state.techs.standard_iron_coinage) mult *= 0.96;
    if (state.techs.rail_canal_grid) mult *= 0.90;
    const integrated = getIntegratedProvinceCount();
    if (integrated > 0) mult *= Math.max(0.85, 1 - integrated * 0.04);
    return Math.max(0.50, mult);
  }

  function getTradeSellBonusMult() {
    let mult = 1.0;
    if (state.gov === 'guild_commonwealth') mult *= 1.14;
    if (state.techs.naval_compass) mult *= 1.10;
    if (state.techs.rail_canal_grid) mult *= 1.12;
    return mult;
  }

  function getMarketUnitPrice(resId, side) {
    const def = DATA.BASE_RES_BY_ID[resId];
    if (!def || !def.tradeable) return 0;
    const buyP = Math.max(0.3, Number((def.marketBuy * getTradeDiscountMult()).toFixed(2)));
    if (side === 'buy') return buyP;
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
    const pwr = computePowerState();
    const storageMult = PRESTIGE.getStorageMult();

    const silo = b.iron_silo || 0;
    const imine = b.iron_mine || 0;
    const cmine = b.coal_mine || 0;
    const bf = b.blast_furnace || 0;
    const cem = b.cement_mill || 0;
    const gls = b.glass_foundry || 0;
    const mint = b.imperial_mint || 0;
    const port = b.grand_port || 0;
    const acad = b.grand_academy || 0;
    const obs = b.observatory || 0;
    const prt = b.printing_hall || 0;

    if (resId === 'knowledge') {
      // Evolve 真·知识上限墙：学院 + 通电观星台 + 印书坊（总科技/一统倍率严格 ≤ 1.45×）
      const acadSynergy = t.academic_journals ? (1 + 0.03 * prt) : 1.0;
      const acadCap = acad * 550 * acadSynergy;
      const obsPerBld = pwr.active.academy ? (t.grand_astrolabe ? 1200 : 950) : 450;
      const obsCap = obs * obsPerBld;
      const prtPerBld = t.movable_type ? 240 : 180;
      const prtCap = prt * prtPerBld;
      const bldCap = (acadCap + obsCap + prtCap + mint * 220 + port * 220 + gls * 200) * storageMult;
      const flatBonus = (t.imperial_roads ? 220 : 0)
        + (t.provincial_governor ? 320 : 0)
        + (t.civic_republic ? 400 : 0)
        + (t.public_libraries ? 350 : 0)
        + (hasDoctrine('natural_optics') ? 400 : 0)
        + (ws >= 2 ? 600 : 0);
      const knowTechMult = Math.min(1.45, 1
        + (t.imperial_roads ? 0.05 : 0)
        + (t.provincial_governor ? 0.05 : 0)
        + (t.movable_type ? 0.08 : 0)
        + (t.mechanical_clock ? 0.07 : 0)
        + (ws >= 1 ? 0.05 : 0)
        + (state.unified ? 0.15 : 0));
      return Math.round((def.baseCap + flatBonus + bldCap) * knowTechMult * mods.knowledgeCapMult * mods.capMult);
    }

    // 非知识基础资源：仓储建筑增量接入 PRESTIGE.getStorageMult() 与大一统 +35%
    let bldCap = 0;
    if (resId === 'food') {
      bldCap = silo * 480 + port * 180;
    } else if (resId === 'lumber') {
      bldCap = silo * 240 + port * 180;
    } else if (resId === 'stone') {
      bldCap = silo * 240 + imine * 180 + cem * 180 + port * 180;
    } else if (resId === 'iron_ore') {
      bldCap = imine * 180 + bf * 140 + port * 180;
    } else if (resId === 'coal') {
      bldCap = cmine * 180 + bf * 140 + port * 180;
    } else if (resId === 'gold') {
      bldCap = mint * 750 + port * 420;
    }

    const uniStoreMult = state.unified ? 1.35 : 1.0;
    let cap = def.baseCap + bldCap * storageMult * uniStoreMult;

    let techCapAdd = (t.imperial_roads ? 0.10 : 0)
      + (t.iron_rebar ? 0.10 : 0)
      + (t.crane_hoists ? 0.12 : 0)
      + (ws >= 1 ? 0.12 : 0);
    if (resId === 'lumber' && t.lumber_sawmill) techCapAdd += 0.20;
    if ((resId === 'iron_ore' || resId === 'coal') && t.geological_cartography) techCapAdd += 0.12;
    if ((resId === 'iron_ore' || resId === 'coal') && t.mine_drainage_pump) techCapAdd += 0.20;
    if (resId === 'gold' && t.standard_iron_coinage) techCapAdd += 0.15;
    if (resId === 'gold' && t.rail_canal_grid) techCapAdd += 0.25;

    cap *= (1 + techCapAdd);
    if (resId === 'gold' && state.unified) {
      cap *= 1.20;
    }
    cap *= mods.capMult;
    return Math.round(cap);
  }

  function getPopCap() {
    const houses = state.buildings.stone_townhouse || 0;
    const insulae = state.buildings.grand_insula || 0;
    const raw = houses * 4 + insulae * 9;
    if (raw <= 0) return 0;
    return Math.max(4, Math.round(raw * getMods().housingCapMult));
  }

  function getJobCap(jobId) {
    const j = DATA.JOB_BY_ID[jobId];
    if (!j) return 0;
    if (j.uncapped) return Infinity;
    let cap = 0;
    if (j.baseCap) {
      if (!j.unlockTech || state.techs[j.unlockTech]) cap += j.baseCap;
    }
    if (jobId === 'scholar') {
      if (state.techs.imperial_roads) cap += 1;
      if (state.techs.provincial_governor) cap += 2;
      if (state.techs.public_libraries) cap += 2;
    }
    if (Array.isArray(j.capBuildings)) {
      cap += j.capBuildings.reduce((acc, cb) => acc + (state.buildings[cb.id] || 0) * (cb.per || 1), 0);
    }
    return cap;
  }

  function isJobVisible(jobId) {
    const j = DATA.JOB_BY_ID[jobId];
    if (!j) return false;
    if (!j.unlockTech) return true;
    return !!state.techs[j.unlockTech];
  }

  function getQueueCap() {
    return (5 + (getMods().queueCapBonus || 0)) * PRESTIGE.getQueueMult();
  }

  function getMaxQueue() {
    return getQueueCap();
  }

  function getSeasonProgress() {
    const raw = Number(state.seasonProgress);
    if (!Number.isFinite(raw)) return 0.15;
    return ((raw % 4) + 4) % 4;
  }

  function getSeason() {
    const idx = Math.floor(getSeasonProgress()) % DATA.SEASONS.length;
    return DATA.SEASONS[idx];
  }

  function getDayInSeason() {
    return 1 + Math.floor((getSeasonProgress() % 1) * DATA.DAYS_PER_SEASON);
  }

  function getWeather() {
    return DATA.WEATHERS[state.weatherId] || DATA.WEATHERS.sunny;
  }

  function computeConfederacyDrift() {
    if (state.gov !== 'city_confederacy' || state.pop <= 16) return 0;
    return Math.min(0.15, (state.pop - 16) * 0.004);
  }

  function computeMorale() {
    const mods = getMods();
    const prof = getProfile();
    const weather = getWeather();
    const b = state.buildings;
    const t = state.techs;
    const ws = state.wonderStage || 0;

    // Step 1: 正面士气先汇总并按 maxMorale 封顶（杜绝溢出士气白嫖 40% 重税！）
    const parts = [];
    let posTotal = 100;
    let postCapDrag = 0;
    parts.push('基础 100%');

    if (mods.moraleBonus > 0) {
      posTotal += mods.moraleBonus;
      parts.push(`特质 +${mods.moraleBonus}%`);
    } else if (mods.moraleBonus < 0) {
      postCapDrag += -mods.moraleBonus;
      parts.push(`特质 ${mods.moraleBonus}%`);
    }
    if ((b.grand_insula || 0) > 0) {
      const ib = b.grand_insula * 2;
      posTotal += ib;
      parts.push(`${getBldName('grand_insula')} +${ib}%`);
    }
    if ((b.field_hospital || 0) > 0) {
      const hb = b.field_hospital * 4;
      posTotal += hb;
      parts.push(`${getBldName('field_hospital')} +${hb}%`);
    }
    if ((b.grand_academy || 0) > 0) {
      const ab = b.grand_academy * 1;
      posTotal += ab;
      parts.push(`${getBldName('grand_academy')} +${ab}%`);
    }
    if (t.public_libraries) {
      posTotal += 3;
      parts.push(`${getTechView(DATA.TECH_BY_ID.public_libraries).name} +3%`);
    }
    if (state.gov === 'republic') {
      posTotal += 5;
      parts.push(`${getGovView('republic').name} +5%`);
    }
    if (state.unified) {
      posTotal += 8;
      parts.push('帝国大一统 +8%');
    }
    if (state.festivalTimer > 0) {
      posTotal += 14;
      parts.push(`${prof.isAquatic ? '深海庆典' : '帝国盛典'} +14%`);
    }
    if (state.eventMoraleTimer > 0 && state.eventMoraleDelta > 0) {
      posTotal += state.eventMoraleDelta;
      parts.push(`事件抉择 +${state.eventMoraleDelta}%`);
    } else if (state.eventMoraleTimer > 0 && state.eventMoraleDelta < 0) {
      postCapDrag += -state.eventMoraleDelta;
      parts.push(`事件抉择 ${state.eventMoraleDelta}%`);
    }

    // 税率 ↔ 士气耦合：低税 (<20%) 计入正面士气与上限；高税 (>20%) 严格在封顶后扣减！
    let taxMoraleDelta = 0;
    let lowTaxCapBonus = 0;
    if (t.mint_reform) {
      const tr = Math.max(0, Math.min(getMaxTaxRate(), Number(state.taxRate) || 0));
      if (tr < 20) {
        taxMoraleDelta = Math.round(20 - tr);
        posTotal += taxMoraleDelta;
        lowTaxCapBonus = Math.min(6, Math.round((20 - tr) * 0.3));
        parts.push(`轻税(${tr}%) +${taxMoraleDelta}%`);
      } else if (tr > 20) {
        let rawPen = (tr - 20) + Math.max(0, tr - 35) * 0.5;
        if (state.gov === 'guild_commonwealth') rawPen *= 0.60;
        if (state.gov === 'republic') rawPen *= 0.80;
        if (t.civic_republic) rawPen *= 0.85;
        const pen = Math.max(1, Math.round(rawPen));
        taxMoraleDelta = -pen;
        postCapDrag += pen;
        parts.push(`重税(${tr}%) -${pen}%`);
      }
    }

    // 天气士气（正面计入封顶前，负面计入封顶后）
    let wMod = weather.moraleMod || 0;
    if (prof.isAquatic && weather.isWet && wMod < 0) wMod = 0;
    if (wMod > 0) {
      posTotal += wMod;
      const wName = prof.isAquatic ? weather.oceanName : weather.landName;
      parts.push(`${wName} +${wMod}%`);
    } else if (wMod < 0) {
      const wPen = Math.round((-wMod) * mods.weatherPenaltyMult);
      if (wPen > 0) {
        postCapDrag += wPen;
        const wName = prof.isAquatic ? weather.oceanName : weather.landName;
        parts.push(`${wName} -${wPen}%`);
      }
    }

    const rawMaxMorale = 105
      + lowTaxCapBonus
      + Math.min(8, (b.field_hospital || 0) * 2)
      + (t.imperial_postal_relay ? 2 : 0)
      + (t.civic_republic ? 4 : 0)
      + (t.public_libraries ? 2 : 0)
      + (hasDoctrine('autonomous_provinces') ? 4 : 0)
      + (state.gov === 'republic' ? 5 : 0)
      + (t.mechanical_clock ? 4 : 0)
      + (ws >= 1 ? 5 : 0)
      + (state.unified ? 5 : 0)
      + (state.festivalTimer > 0 ? 8 : 0);
    const maxMorale = Math.min(130, rawMaxMorale);

    // Step 2: 封顶后再统一扣除工人压力、驻军压力、重税、集权/厌战/拥挤
    const posClamped = Math.min(maxMorale, Math.round(posTotal));

    const workerStress = Math.round(state.pop * 0.20);
    if (workerStress > 0) {
      postCapDrag += workerStress;
      parts.push(`劳工压力 -${workerStress}%`);
    }
    const garrisonStress = Math.round((state.jobs.soldier || 0) * 0.45);
    if (garrisonStress > 0) {
      postCapDrag += garrisonStress;
      parts.push(`驻军压力 -${garrisonStress}%`);
    }
    if (state.gov === 'empire_monarchy') {
      postCapDrag += 4;
      parts.push(`${getGovView('empire_monarchy').name} -4%`);
    }
    if (!state.unified) {
      const annexStress = getAnnexStressCount();
      if (annexStress > 0) {
        const s = annexStress * 3;
        postCapDrag += s;
        parts.push(`归附行政压力 -${s}%`);
      }
    }
    if (state.warWearyTimer > 0 && state.gov !== 'empire_monarchy') {
      const ww = t.field_medicine ? 2 : 4;
      postCapDrag += ww;
      parts.push(`出征厌战 -${ww}%`);
    }
    const comfortPop = 28 + (b.grand_insula || 0) * 10 + (b.field_hospital || 0) * 5 + (t.arched_aqueduct ? 8 : 0);
    if (state.pop > comfortPop) {
      const ovPen = Math.floor((state.pop - comfortPop) * 0.5 * mods.overcrowdMoralePenaltyMult);
      if (ovPen > 0) {
        postCapDrag += ovPen;
        parts.push(`都会拥挤 -${ovPen}%`);
      }
    }

    const clamped = Math.max(50, Math.round(posClamped - postCapDrag));
    const prodMult = clamped < 100 ? clamped / 100 : 1 + (clamped - 100) / 200;
    return { value: clamped, max: maxMorale, prodMult, taxMoraleDelta, lowTaxCapBonus, breakdown: parts.join(' · ') };
  }

  function computeArmyPower(useOnlyFreeSoldiers = false) {
    const mods = getMods();
    const totalSoldiers = state.jobs.soldier || 0;
    const locked = getTotalLockedSoldiers();
    const effSoldiers = useOnlyFreeSoldiers ? Math.max(0, totalSoldiers - locked) : totalSoldiers;
    const forts = state.buildings.iron_fortress || 0;
    const hosps = state.buildings.field_hospital || 0;
    let base = effSoldiers * 14 + forts * 6 + hosps * 3;
    if (state.mercBoostTimer > 0) base += 24;
    let mult = (1 + forts * 0.18) * mods.armyPowerMult;
    if (state.techs.heavy_cataphracts) mult *= 1.45;
    if (hasDoctrine('centralized_highways')) mult *= 1.18;
    if (state.gov === 'empire_monarchy') mult *= 1.30;
    else if (state.gov === 'guild_commonwealth') mult *= 0.90;
    else if (state.gov === 'republic') mult *= 0.88;
    if (state.drillBoostTimer > 0) mult *= 1.12;
    return Math.round(base * mult);
  }

  function getAvailableArmyPower() {
    return computeArmyPower(true);
  }

  function getProvinceGarrisonReq(provId) {
    const p = DATA.PROVINCE_BY_ID[provId];
    if (!p) return 2;
    let lock = p.garrisonLock;
    if (state.techs.heavy_cataphracts) lock -= 1;
    if (state.gov === 'empire_monarchy') lock -= 1;
    return Math.max(1, lock);
  }

  function getProvinceEffectiveMil(provId) {
    const p = DATA.PROVINCE_BY_ID[provId];
    const st = state.provinces[provId];
    if (!p || !st) return 999;
    const unrestMit = Math.min(0.32, (st.unrest || 0) * 0.0032);
    const spyMit = Math.min(0.18, (st.spies || 0) * 0.06);
    let mil = p.mil * (1 - unrestMit - spyMit);
    if (state.techs.optical_surveying) mil *= 0.95;
    if (hasDoctrine('centralized_highways')) mil *= 0.92;
    return Math.max(15, Math.round(mil));
  }

  function getProvincePurchaseGold(provId) {
    const p = DATA.PROVINCE_BY_ID[provId];
    const st = state.provinces[provId];
    if (!p || !st) return 9999;
    let mult = 1 - Math.min(0.15, (st.spies || 0) * 0.05);
    if (state.gov === 'guild_commonwealth') mult *= 0.85;
    if (state.gov === 'federation') mult *= 0.90;
    if (hasDoctrine('autonomous_provinces')) mult *= 0.90;
    return Math.max(120, Math.round(p.purchaseGold * mult));
  }

  function getProvinceAnnexReq(provId) {
    const p = DATA.PROVINCE_BY_ID[provId];
    const st = state.provinces[provId];
    if (!p || !st) return { morale: 120, maxHstl: 10, cost: {} };
    const reqMorale = p.annexReqMorale
      - (state.gov === 'republic' ? 6 : 0)
      - (state.gov === 'federation' ? 4 : 0)
      - (hasDoctrine('autonomous_provinces') ? 3 : 0);
    const maxHstl = p.annexMaxHstl + (state.gov === 'republic' ? 14 : 0) + (state.gov === 'federation' ? 10 : 0);
    const disc = Math.max(0.60, (1 - (st.spies || 0) * 0.08) * (hasDoctrine('autonomous_provinces') ? 0.90 : 1.0));
    const cost = {};
    for (const [k, v] of Object.entries(p.annexCost)) {
      cost[k] = Math.max(1, Math.round(v * disc));
    }
    return { morale: reqMorale, maxHstl, cost };
  }

  function getBuildingCost(bldId, level) {
    const def = DATA.BUILDING_BY_ID[bldId];
    if (!def) return {};
    const mods = getMods();
    const lv = typeof level === 'number' ? level : (state.buildings[bldId] || 0);
    const craneDelta = state.techs.crane_hoists ? -0.01 : 0;
    const domeHousingDelta = (state.techs.steel_dome_craft && def.isHousing) ? -0.015 : 0;
    const scale = Math.max(1.06, def.costScale + mods.costScaleDelta + craneDelta + domeHousingDelta + PRESTIGE.getCreepDelta());
    const factor = Math.pow(scale, lv);
    const cementDiscount = state.techs.iron_rebar ? 0.90 : 1.0;
    const techBuildDisc = (state.techs.optical_surveying ? 0.96 : 1.0) * (hasDoctrine('heavy_machinery') ? 0.96 : 1.0);

    const cost = {};
    for (const [k, v] of Object.entries(def.baseCost)) {
      let val = v * factor * mods.buildCostMult * techBuildDisc;
      if (k === 'stone') val *= mods.stoneBuildCostMult;
      if (k === 'cement') val *= cementDiscount;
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
    const printingHalls = state.buildings.printing_hall || 0;
    // 每座印书坊省知 -2.5%，严格封顶 -15%（底线 0.85，杜绝 -50% 破限！）
    const printingKnowMult = Math.max(0.85, 1 - printingHalls * 0.025);
    const movDisc = state.techs.movable_type ? 0.95 : 1.0;
    const cementDisc = state.techs.iron_rebar ? 0.90 : 1.0;

    const cost = {};
    for (const [k, v] of Object.entries(t.cost)) {
      let val = v * mods.techCostMult * movDisc;
      if (k === 'knowledge') val *= printingKnowMult;
      if (k === 'cement') val *= cementDisc;
      if (t.fireRelated) val *= mods.fireSmeltCostMult;
      cost[k] = Math.max(1, Math.round(val));
    }
    return cost;
  }

  function getWonderStageCost(stageIdx) {
    const stg = DATA.WONDER_STAGES[stageIdx];
    if (!stg) return {};
    const mods = getMods();
    let discount = mods.buildCostMult;
    if (state.techs.steel_dome_craft) discount *= 0.88;
    const cementDisc = state.techs.iron_rebar ? 0.90 : 1.0;
    const printingKnowMult = Math.max(0.85, 1 - (state.buildings.printing_hall || 0) * 0.025);

    const cost = {};
    for (const [k, v] of Object.entries(stg.cost)) {
      let val = v * discount;
      if (k === 'stone') val *= mods.stoneBuildCostMult;
      if (k === 'cement') val *= cementDisc;
      if (k === 'knowledge') val *= printingKnowMult;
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
        return `缺少「${getResName(k)}」（需指派岗位、调整高炉/商路或手动精炼）`;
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

  // =========================================================================
  // 4. 完整每秒产出与双轴高炉 / 机械动力网格 / 学院协同 / 行省结算
  // =========================================================================
  function computeCraftYieldMult(craftId) {
    const mods = getMods();
    const b = state.buildings;
    const t = state.techs;
    const ws = state.wonderStage || 0;
    let add = Math.max(0, (mods.craftMult || 1) - 1);
    if (state.gov === 'guild_commonwealth') add += 0.08;
    add += Math.min(0.10, (b.steam_boiler || 0) * 0.05);

    if (craftId === 'iron') {
      add += Math.max(0, (mods.ironCraftMult || 1) - 1);
      if (t.wrought_forging) add += 0.12;
      if (t.mechanical_gears) add += 0.08;
      if (t.crucible_steel) add += 0.10;
    } else if (craftId === 'steel') {
      add += Math.max(0, (mods.steelCraftMult || 1) - 1);
      if (t.crucible_steel) add += 0.12;
      if (t.bessemer_proto) add += 0.12;
      if (t.hot_blast_stove) add += 0.12;
      if (t.steel_dome_craft) add += 0.10;
      if (ws >= 3) add += 0.10;
    } else if (craftId === 'cement') {
      add += Math.max(0, (mods.cementCraftMult || 1) - 1);
      if (t.mechanical_gears) add += 0.08;
      if (t.crane_hoists) add += 0.12;
      if (t.steel_dome_craft) add += 0.10;
      if (ws >= 3) add += 0.10;
    } else if (craftId === 'glass') {
      add += Math.max(0, (mods.glassCraftMult || 1) - 1);
      if (t.optical_lenses) add += 0.12;
      if (hasDoctrine('natural_optics')) add += 0.12;
      if (t.steel_dome_craft) add += 0.10;
      if (ws >= 3) add += 0.10;
    }
    const baseYield = Math.min(1.60, 1 + add);
    return baseYield * PRESTIGE.getCraftYieldMult();
  }

  function computeRates() {
    const mods = getMods();
    const season = getSeason();
    const weather = getWeather();
    const b = state.buildings;
    const j = state.jobs;
    const t = state.techs;
    const ws = state.wonderStage || 0;
    const morale = computeMorale();
    const pwr = computePowerState();
    const fur = syncFurnaceSlots();

    // 1. 环境与压缩后的单一加法帝国池（Late Unified Peak 锁定在 1.40×–1.85×！）
    let envMult = 1.0;
    const isWinterOrStorm = season.winterCold || weather.isWet || weather.isCold;
    if (isWinterOrStorm) envMult *= mods.winterStormProdMult;
    if (weather.isSunny && !season.winterCold) envMult *= mods.sunnyDayProdMult;

    let wDelta = (weather.prodMult || 1) - 1;
    if (weather.id === 'snow' && mods.snowImmune) wDelta = 0;
    if (weather.isDrought && mods.droughtImmune) wDelta = 0;
    if (wDelta < 0) wDelta *= mods.weatherPenaltyMult;
    envMult *= (1 + wDelta);

    if (weather.isWet) envMult *= mods.rainProdMult;
    if (weather.id === 'cloudy' || weather.isWet || weather.isCold) envMult *= mods.cloudyRainProdMult;
    if (season.summerHeat && mods.summerProdBonus) envMult *= (1 + mods.summerProdBonus);
    if (season.winterCold && !mods.winterImmune) {
      const baseCold = mods.winterExtraCold ? 0.11 : 0.06;
      envMult *= Math.max(0.60, 1 - baseCold * mods.winterPenaltyMult);
    }

    const driftPenalty = computeConfederacyDrift();
    const integratedCount = getIntegratedProvinceCount();
    const perProvBonus = state.gov === 'federation' ? 0.04 : 0.03;
    const provGlobalBonus = integratedCount * perProvBonus;
    const techGlobalAdd = (t.imperial_roads ? 0.03 : 0)
      + (t.continental_federation ? 0.04 : 0)
      + (t.mechanical_clock ? 0.05 : 0);
    const wonderGlobalAdd = ws >= 4 ? 0.08 : 0;
    const empirePoolMult = 1 + provGlobalBonus + techGlobalAdd + wonderGlobalAdd;
    const unifyGlobalMult = state.unified ? (state.gov === 'federation' ? 1.24 : 1.18) : 1.0;

    const globalBase = mods.allProdMult
      * morale.prodMult
      * envMult
      * (1 - driftPenalty)
      * empirePoolMult
      * unifyGlobalMult
      * PRESTIGE.getGlobalMult();

    let seasonFoodMult = season.foodMult;
    if (season.winterCold) {
      if (mods.winterImmune) seasonFoodMult = 1.0;
      else seasonFoodMult = Math.max(0.55, 1 - (1 - season.foodMult) * mods.winterPenaltyMult);
    }
    if (weather.isDrought && !mods.droughtImmune) {
      seasonFoodMult *= 0.90;
    }

    const prod = { food: 0, lumber: 0, stone: 0, iron_ore: 0, coal: 0, gold: 0, knowledge: 0 };
    const drain = { food: 0, lumber: 0, stone: 0, iron_ore: 0, coal: 0, gold: 0, knowledge: 0 };
    const crafts = { iron: 0, steel: 0, cement: 0, glass: 0 };

    // 2. 农夫、铁犁大农场与水车磨坊（砍掉白送高额无工粮，保留 +5% 农夫磨粮协同）
    const farmerN = j.farmer || 0;
    const farmB = b.mechanized_farm || 0;
    const ploughMult = (t.iron_plough ? 1.20 : 1.0) * (t.arched_aqueduct ? 1.12 : 1.0);
    const gearFoodMult = t.mechanical_gears ? 1.25 : 1.0;
    const millGrindFoodMult = 1 + pwr.millGrindSlots * 0.05 * gearFoodMult;
    const millFlatFood = pwr.millGrindSlots * 0.35 * gearFoodMult;
    const millBoost = state.millBoostTimer > 0 ? 1.15 : 1.0;
    const farmBonus = 1 + farmB * 0.16;
    const fungiExtra = mods.fungiCompostBonus ? farmB * 0.30 : 0;
    prod.food += (farmerN * 3.10 * farmBonus * millGrindFoodMult + farmB * 0.25 + millFlatFood + fungiExtra)
      * ploughMult * millBoost * mods.farmMult * mods.foodMult * seasonFoodMult * globalBase;

    // 3. 原木 / 巨藻深木（加法压缩科技池）
    const lumN = j.lumberjack || 0;
    const lumTech = 1 + (t.wrought_forging ? 0.18 : 0) + (t.lumber_sawmill ? 0.30 : 0) + Math.min(0.28, (b.iron_silo || 0) * 0.04);
    prod.lumber += lumN * 1.95 * lumTech * mods.lumberMult * globalBase;

    // 4. 铁矿工、煤矿工、深井铁矿、煤矿竖井（矿井科技加法合并，杜绝 50x+ 铁矿爆炸）
    const ironMinerN = j.iron_miner || 0;
    const coalMinerN = j.coal_miner || 0;
    const imineB = b.iron_mine || 0;
    const cmineB = b.coal_mine || 0;
    const minePowerBonus = pwr.active.mines ? pwr.mineBonusPct : 0;
    const stoneTechMult = 1 + (t.black_powder_mining ? 0.20 : 0);
    const oreTechMult = 1
      + (t.bloomery_iron ? 0.12 : 0)
      + (t.water_trip_hammer ? 0.08 : 0)
      + (t.geological_cartography ? 0.10 : 0)
      + (hasDoctrine('heavy_machinery') ? 0.10 : 0)
      + (t.black_powder_mining ? 0.20 : 0)
      + (t.mine_drainage_pump ? 0.20 : 0)
      + minePowerBonus;
    const coalTechMult = 1
      + (t.geological_cartography ? 0.10 : 0)
      + (hasDoctrine('heavy_machinery') ? 0.10 : 0)
      + (t.black_powder_mining ? 0.20 : 0)
      + (t.mine_drainage_pump ? 0.20 : 0)
      + minePowerBonus;

    prod.stone += (ironMinerN * 1.35 * (1 + imineB * 0.12) + imineB * 0.45) * stoneTechMult * mods.stoneMult * globalBase;
    if (mods.sappyStoneRate > 0) {
      prod.stone += mods.sappyStoneRate * (1 + state.pop * 0.08) * globalBase;
    }
    if (mods.stoneToFoodBonus && ironMinerN > 0) {
      prod.food += ironMinerN * 0.25 * mods.foodMult * globalBase;
    }

    const baseIronOre = (ironMinerN * 0.90 * (1 + imineB * 0.15) + imineB * 0.55)
      * oreTechMult * mods.oreMult * globalBase;
    prod.iron_ore += baseIronOre;

    if (isBaseResUnlocked('coal')) {
      prod.coal += (coalMinerN * 0.85 * (1 + cmineB * 0.15) + cmineB * 0.45)
        * coalTechMult * mods.coalMult * globalBase;
    }

    // 5. 已整合行省按秒产出
    for (const p of DATA.PROVINCES) {
      const st = state.provinces[p.id];
      if (!st || st.status === 'independent') continue;
      const mult = state.unified ? 1.25 : 1.0;
      for (const [rk, rv] of Object.entries(p.yieldPerSec)) {
        if (isBaseResUnlocked(rk)) prod[rk] += rv * mult;
      }
    }

    // 6. 人口口粮（0.95 粮/s/人）、腐败与实验蒸汽锅炉耗煤（先算饥荒，确保饥荒禁用财官税率加成！）
    let consumePerPop = 0.95 * mods.foodConsumeMult;
    if (weather.isSunny) consumePerPop *= mods.sunnyFoodConsumeMult;
    if (weather.isDrought) consumePerPop *= mods.droughtFoodConsumeMult;
    const foodConsume = state.pop * consumePerPop;

    let spoilRate = 0.0022 * mods.spoilageMult;
    if ((b.iron_silo || 0) >= 1) {
      spoilRate *= 0.40 * Math.pow(0.84, Math.max(0, (b.iron_silo || 0) - 1));
    }
    if (state.siloAirTimer > 0) spoilRate *= 0.50;
    const foodSpoil = state.resources.food > 50 ? (state.resources.food - 40) * spoilRate : 0;
    drain.food += foodConsume + foodSpoil;

    if (pwr.boilerCoalBurn > 0 && isBaseResUnlocked('coal')) {
      drain.coal += pwr.boilerCoalBurn;
    }

    const starving = state.pop > 0 && state.resources.food <= 0.05 && (prod.food - drain.food) < 0;
    const hungerMult = starving ? 0.50 : 1.0;

    // 7. 学院三方协同科研（加法速率池 + 印书坊 +5%/座）
    const scholarN = j.scholar || 0;
    const acadB = b.grand_academy || 0;
    const obsB = b.observatory || 0;
    const prtB = b.printing_hall || 0;
    const knowAdd = prtB * 0.05
      + obsB * 0.03
      + acadB * 0.03
      + (t.glass_blowing ? 0.10 : 0)
      + (t.optical_surveying ? 0.08 : 0)
      + (hasDoctrine('natural_optics') ? 0.12 : 0)
      + (t.grand_astrolabe ? 0.12 : 0)
      + (ws >= 2 ? 0.12 : 0)
      + (pwr.active.academy ? pwr.academyRatePct : 0)
      + (state.observeBoostTimer > 0 ? 0.15 : 0)
      + (state.pressBoostTimer > 0 ? 0.12 : 0);
    const govKnowMult = state.gov === 'republic' ? 1.15
      : (state.gov === 'empire_monarchy' ? 0.95 : (state.gov === 'guild_commonwealth' ? 0.94 : 1.0));

    prod.knowledge += (0.15 + scholarN * 0.48)
      * (1 + knowAdd) * govKnowMult * mods.knowledgeMult * globalBase;

    // 8. 帝国税收、铸币厂与财官（饥荒时严格禁用财官税率加成！）
    const bankers = j.banker || 0;
    const mintB = b.imperial_mint || 0;
    const taxBonus = (1
      + mintB * 0.06
      + (t.standard_iron_coinage ? 0.10 : 0)
      + (hasDoctrine('centralized_highways') ? 0.12 : 0)
      + (t.rail_canal_grid ? 0.20 : 0))
      * (state.gov === 'federation' ? 0.92 : 1.0)
      * mods.goldMult;
    const purchaseUpkeepMult = Math.max(0.40, 1 - getPurchasedUpkeepCount() * 0.12);

    const baseCommerce = (0.40 + bankers * 0.48) * taxBonus * globalBase;
    let taxIncome = 0;
    if (t.mint_reform && state.taxRate > 0) {
      const bankerTaxMult = starving ? 1.0 : (1 + 0.10 * bankers);
      taxIncome = Math.max(0, state.pop) * 0.30 * bankerTaxMult * (state.taxRate / 20) * taxBonus * purchaseUpkeepMult * globalBase * hungerMult;
    }
    prod.gold += baseCommerce * hungerMult + taxIncome;

    // 饥荒腰斩全部非粮非币基础产出与知识（gold 已按 hungerMult 结算）
    if (starving) {
      for (const k of ['lumber', 'stone', 'iron_ore', 'coal', 'knowledge']) {
        prod[k] *= hungerMult;
      }
    }

    // 9. 帝国大港被动商路结算（每座大港 +3 条）
    let tradeNetGold = 0;
    const routeVolMult = (1
      + (t.grand_harbor_tech ? 0.18 : 0)
      + (t.naval_compass ? 0.18 : 0)
      + (t.rail_canal_grid ? 0.25 : 0))
      * mods.tradeVolumeMult;
    if (getTradeRouteCap() > 0) {
      for (const resId of ['food', 'lumber', 'stone', 'iron_ore', 'coal']) {
        const cnt = Math.trunc(state.tradeRoutes[resId] || 0);
        if (cnt >= 0 || !isBaseResUnlocked(resId)) continue;
        const routes = -cnt;
        const def = DATA.BASE_RES_BY_ID[resId];
        const vol = routes * def.routeVol * routeVolMult;
        const unitSell = getMarketUnitPrice(resId, 'sell') * 1.14;
        const goldGain = vol * unitSell;
        const canSupply = (prod[resId] - drain[resId]) >= vol * 0.5 || (state.resources[resId] || 0) > vol * 2;
        if (canSupply) {
          drain[resId] += vol;
          prod.gold += goldGain;
          tradeNetGold += goldGain;
        }
      }
      for (const resId of ['food', 'lumber', 'stone', 'iron_ore', 'coal']) {
        const cnt = Math.trunc(state.tradeRoutes[resId] || 0);
        if (cnt <= 0 || !isBaseResUnlocked(resId)) continue;
        const def = DATA.BASE_RES_BY_ID[resId];
        const vol = cnt * def.routeVol * routeVolMult;
        const unitBuy = getMarketUnitPrice(resId, 'buy') * 0.65;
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

    // 10. 双轴鼓风高炉结算（True Evolve Smelter Math：严格原料守恒 + 加法增铁 + 炼钢上限 ~1.85/槽！）
    const furnaceOps = j.furnace_op || 0;
    const totalFurnaces = b.blast_furnace || 0;
    const furnaceFuelOpMult = Math.max(0.82, 1 - furnaceOps * 0.015);
    const woodBurnPerSlot = 3.00 * (t.lumber_sawmill ? 0.80 : 1.0) * furnaceFuelOpMult;
    const coalBurnPerSlot = 0.30 * (t.bessemer_proto ? 0.85 : 1.0) * (t.pressure_safety_valves ? 0.92 : 1.0) * furnaceFuelOpMult;

    let sustainedCoalSlots = 0;
    if (isBaseResUnlocked('coal') && fur.coalSlots > 0 && !starving) {
      for (let i = 1; i <= fur.coalSlots; i++) {
        const need = i * coalBurnPerSlot;
        if ((prod.coal - drain.coal) >= need * 0.65 || (state.resources.coal || 0) > need * 2.0) {
          sustainedCoalSlots = i;
        } else {
          break;
        }
      }
    }

    let sustainedWoodSlots = 0;
    if (fur.woodSlots > 0 && !starving) {
      for (let i = 1; i <= fur.woodSlots; i++) {
        const need = i * woodBurnPerSlot;
        if ((prod.lumber - drain.lumber) >= need * 0.65 || (state.resources.lumber || 0) > need * 2.0) {
          sustainedWoodSlots = i;
        } else {
          break;
        }
      }
    }

    const activeFueledSlots = Math.min(totalFurnaces, sustainedCoalSlots + sustainedWoodSlots);
    // 缺燃料时严格先保铁矿增幅模式，再供精钢冶炼模式
    const activeIronSlots = Math.min(fur.ironModeSlots, activeFueledSlots);
    const fuelLeftForSteel = Math.max(0, activeFueledSlots - activeIronSlots);
    const fuelFedSteelSlots = Math.min(fur.steelModeSlots, fuelLeftForSteel);

    const coalEffBonus = t.hot_blast_stove ? 0.12 : 0.08;
    const coalShare = activeFueledSlots > 0 ? (sustainedCoalSlots / activeFueledSlots) : 0;
    const coalBonus = coalShare * coalEffBonus;
    const coalEffMult = 1 + coalBonus;

    // 10a. 铁矿增幅模式：加法叠加（每炉 +10% -> +12%），绝不指数爆炸
    const perIronBoost = t.hot_blast_stove ? 0.12 : 0.10;
    const furnaceIronMult = activeIronSlots > 0
      ? (1 + activeIronSlots * perIronBoost * coalEffMult)
      : 1.0;
    if (furnaceIronMult > 1.0001) {
      prod.iron_ore *= furnaceIronMult;
    }

    // 扣除已激活槽位的燃料消耗
    const coalFuelUsedFirst = Math.min(sustainedCoalSlots, activeIronSlots + fuelFedSteelSlots);
    const woodFuelUsedFirst = Math.min(sustainedWoodSlots, Math.max(0, activeIronSlots + fuelFedSteelSlots - coalFuelUsedFirst));
    if (coalFuelUsedFirst > 0) drain.coal += coalFuelUsedFirst * coalBurnPerSlot;
    if (woodFuelUsedFirst > 0) drain.lumber += woodFuelUsedFirst * woodBurnPerSlot;

    // 10b. 精钢冶炼模式：每槽严格耗 2.0 铁矿/s + 0.35 煤炭/s（外加燃料！）→ 产 1.0 × steelYieldMult（封顶 ~1.85/s）
    const steelAdd = coalBonus
      + (t.crucible_steel ? 0.12 : 0)
      + (t.bessemer_proto ? 0.15 : 0)
      + (t.hot_blast_stove ? 0.12 : 0)
      + (ws >= 3 ? 0.10 : 0)
      + (state.gov === 'guild_commonwealth' ? 0.08 : 0)
      + (state.furnaceBoostTimer > 0 ? 0.15 : 0)
      + Math.min(0.10, (b.steam_boiler || 0) * 0.05)
      + Math.max(0, (mods.steelCraftMult || 1) - 1);
    const steelBaseYield = Math.min(1.65, 1 + steelAdd);
    const opBonusPct = Math.min(0.12, furnaceOps * 0.03);
    const steelPerSlot = Math.min(1.85, steelBaseYield * (1 + opBonusPct)) * PRESTIGE.getCraftYieldMult();

    let activeSteelSlots = 0;
    let steelOreThrottled = false;
    if (fuelFedSteelSlots > 0 && isCraftUnlocked('steel') && !starving) {
      for (let i = 1; i <= fuelFedSteelSlots; i++) {
        const oreNeed = i * 2.0;
        const coalNeed = i * 0.35;
        const okOre = (prod.iron_ore - drain.iron_ore) >= oreNeed * 0.65 || (state.resources.iron_ore || 0) > oreNeed * 2.0;
        const okCoal = (prod.coal - drain.coal) >= coalNeed * 0.65 || (state.resources.coal || 0) > coalNeed * 2.0;
        if (okOre && okCoal) activeSteelSlots = i;
        else { steelOreThrottled = true; break; }
      }
      if (activeSteelSlots > 0) {
        drain.iron_ore += activeSteelSlots * 2.0;
        drain.coal += activeSteelSlots * 0.35;
        crafts.steel += activeSteelSlots * steelPerSlot;
      }
    }

    const fuelThrottled = (fur.woodSlots + fur.coalSlots > activeFueledSlots)
      || (fur.ironModeSlots + fur.steelModeSlots > activeFueledSlots && (fur.woodSlots + fur.coalSlots > 0));

    const furnaceStatus = {
      totalFurnaces,
      sustainedWoodSlots,
      sustainedCoalSlots,
      activeFueledSlots,
      activeIronSlots,
      activeSteelSlots,
      woodBurnPerSlot,
      coalBurnPerSlot,
      coalEffMult,
      perIronBoost,
      furnaceIronMult,
      opBonusPct,
      steelPerSlot,
      fuelThrottled,
      steelOreThrottled
    };

    // 11. 水泥工自动生产灰浆水泥（Evolve 慢速周期 ~62s/件，提速同步等比耗料！）
    const craftSpeedPrestige = PRESTIGE.getCraftSpeedMult();
    const craftHasteMult = state.craftBoostTimer > 0 ? 1.12 : 1.0;
    const bearingSpd = t.brass_bearings ? 1.10 : 1.0;
    const cementN = j.cement_worker || 0;
    if (cementN > 0 && isCraftUnlocked('cement') && !starving) {
      const cr = DATA.CRAFT_RES_BY_ID.cement;
      const millSpd = 1 + (b.cement_mill || 0) * 0.08;
      const pwrCemSpd = pwr.active.cement ? (1 + pwr.cementBonusPct) : 1.0;
      const yieldMult = computeCraftYieldMult('cement');
      const recipeRate = cementN * (1 / 62) * millSpd * pwrCemSpd * bearingSpd * craftHasteMult * globalBase * craftSpeedPrestige;
      let canFeed = true;
      for (const [rk, rv] of Object.entries(cr.recipe)) {
        const need = rv * recipeRate;
        const safeFloor = Math.min(60, getResourceCap(rk) * 0.15);
        if ((prod[rk] - drain[rk]) < need * 1.02 && (state.resources[rk] || 0) < Math.max(safeFloor, need * 3)) {
          canFeed = false; break;
        }
      }
      if (canFeed) {
        for (const [rk, rv] of Object.entries(cr.recipe)) drain[rk] += rv * recipeRate;
        crafts.cement += recipeRate * yieldMult;
      }
    }

    // 12. 铁镜工匠（+炉工助锻熟铁）自动生产熟铁锭（~52s）与光学玻璃（~56s），严格按配方耗料！
    const artisanN = j.artisan || 0;
    const effIronWorkers = artisanN + furnaceOps * 0.25;
    const artisanCrafts = ['iron', 'glass'].filter(id => isCraftUnlocked(id));
    if (effIronWorkers > 0 && artisanCrafts.length > 0 && !starving) {
      const targets = (state.artisanFocus !== 'auto' && isCraftUnlocked(state.artisanFocus))
        ? [state.artisanFocus]
        : artisanCrafts;
      const share = 1 / targets.length;
      const pwrCraftSpd = pwr.active.craft ? (1 + pwr.craftBonusPct) : 1.0;

      for (const cid of targets) {
        const cr = DATA.CRAFT_RES_BY_ID[cid];
        const workers = cid === 'iron' ? (artisanN * share + furnaceOps * 0.25) : (artisanN * share);
        if (workers <= 0) continue;
        const baseSec = cid === 'iron' ? 52 : 56;
        const bldSpd = cid === 'iron'
          ? (1 + (b.blast_furnace || 0) * 0.06)
          : (1 + (b.glass_foundry || 0) * 0.12);
        const tripSpd = (cid === 'iron' && t.water_trip_hammer) ? 1.12 : 1.0;
        const yieldMult = computeCraftYieldMult(cid);
        const recipeRate = workers * (1 / baseSec) * bldSpd * pwrCraftSpd * tripSpd * bearingSpd * craftHasteMult * globalBase * craftSpeedPrestige;
        let canFeed = true;
        for (const [rk, rv] of Object.entries(cr.recipe)) {
          const need = rv * recipeRate;
          const safeFloor = Math.min(60, getResourceCap(rk) * 0.15);
          if ((prod[rk] - drain[rk]) < need * 1.02 && (state.resources[rk] || 0) < Math.max(safeFloor, need * 3)) {
            canFeed = false; break;
          }
        }
        if (canFeed) {
          for (const [rk, rv] of Object.entries(cr.recipe)) drain[rk] += rv * recipeRate;
          crafts[cid] += recipeRate * yieldMult;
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
      power: pwr,
      furnace: furnaceStatus,
      starving,
      taxIncome,
      tradeNetGold,
      driftPenalty,
      foodConsume,
      foodSpoil,
      envMult,
      globalBase
    };
  }

  // =========================================================================
  // 5. 日志、轻提示与手动采掘 / 精炼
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
    toastTimer = setTimeout(() => { el.style.opacity = '0'; }, 2400);
  }

  function getManualGain(type) {
    const mods = getMods();
    const t = state.techs;
    const click = mods.gatherClickMult * (t.wrought_forging ? 1.25 : 1.0) * (t.water_trip_hammer ? 1.15 : 1.0);
    if (type === 'food') return Math.max(3, Math.round(5.0 * (t.iron_plough ? 1.25 : 1) * mods.foodMult * click));
    if (type === 'lumber') return Math.max(2, Math.round(4.2 * (t.lumber_sawmill ? 1.25 : 1) * mods.lumberMult * click));
    if (type === 'stone') return Math.max(2, Math.round(4.2 * (t.black_powder_mining ? 1.25 : 1) * mods.stoneMult * click));
    if (type === 'ore') {
      const fe = Math.max(2, Math.round(3.2 * (t.black_powder_mining ? 1.25 : 1) * mods.oreMult * click));
      const co = isBaseResUnlocked('coal') ? Math.max(1, Math.round(2.4 * (t.black_powder_mining ? 1.25 : 1) * mods.coalMult * click)) : 0;
      return { iron_ore: fe, coal: co };
    }
    return 2;
  }

  function doManualGather(type, zoneHint) {
    if (type === 'food') {
      const amt = getManualGain('food');
      addResource('food', amt);
      AudioFX.tap(510, 0.045, 'triangle', 0.032);
      SCENE.spawnInteractiveHint(zoneHint || 'estate', `+${amt} ${getResName('food')}`, '#bbf7d0');
    } else if (type === 'lumber') {
      const amt = getManualGain('lumber');
      addResource('lumber', amt);
      AudioFX.tap(390, 0.045, 'triangle', 0.032);
      SCENE.spawnInteractiveHint(zoneHint || 'estate', `+${amt} ${getResName('lumber')}`, '#fde68a');
    } else if (type === 'stone') {
      const amt = getManualGain('stone');
      addResource('stone', amt);
      AudioFX.tap(320, 0.05, 'triangle', 0.034);
      SCENE.spawnInteractiveHint(zoneHint || 'steelworks', `+${amt} ${getResName('stone')}`, '#e7e5e4');
    } else if (type === 'ore') {
      const og = getManualGain('ore');
      addResource('iron_ore', og.iron_ore);
      let txt = `+${og.iron_ore} ${getResName('iron_ore')}`;
      if (og.coal > 0) {
        addResource('coal', og.coal);
        txt += ` +${og.coal} ${getResName('coal')}`;
      }
      AudioFX.tap(470, 0.05, 'triangle', 0.036);
      SCENE.spawnInteractiveHint(zoneHint || 'steelworks', txt, '#cbd5e1');
    }
    refreshFastUI();
  }

  function craftManual(craftId, times = 1) {
    const cr = DATA.CRAFT_RES_BY_ID[craftId];
    if (!cr || !isCraftUnlocked(craftId)) return false;

    const yieldPer = Math.max(1, Number(computeCraftYieldMult(craftId).toFixed(2)));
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
      SCENE.spawnInteractiveHint('steelworks', `+${fmt(made)} ${getResName(craftId)}`, '#fef08a');
      refreshFastUI();
      return true;
    }
    return false;
  }

  // =========================================================================
  // 6. 双轴高炉 & 机械动力网格交互操作
  // =========================================================================
  function adjustFurnaceFuel(fuelType, delta) {
    const total = state.buildings.blast_furnace || 0;
    if (total <= 0) return false;
    const f = syncFurnaceSlots();
    const d = Math.trunc(delta);
    if (fuelType === 'wood') {
      if (d > 0) {
        const free = total - (f.woodSlots + f.coalSlots);
        if (free > 0) {
          f.woodSlots += Math.min(d, free);
        } else if (f.coalSlots > 0) {
          const shift = Math.min(d, f.coalSlots);
          f.coalSlots -= shift;
          f.woodSlots += shift;
        } else return false;
      } else if (d < 0) {
        if (f.woodSlots <= 0) return false;
        f.woodSlots = Math.max(0, f.woodSlots + d);
      }
    } else if (fuelType === 'coal') {
      if (!isBaseResUnlocked('coal')) return false;
      if (d > 0) {
        const free = total - (f.woodSlots + f.coalSlots);
        if (free > 0) {
          f.coalSlots += Math.min(d, free);
        } else if (f.woodSlots > 0) {
          const shift = Math.min(d, f.woodSlots);
          f.woodSlots -= shift;
          f.coalSlots += shift;
        } else return false;
      } else if (d < 0) {
        if (f.coalSlots <= 0) return false;
        f.coalSlots = Math.max(0, f.coalSlots + d);
      }
    }
    syncFurnaceSlots();
    AudioFX.tap(d > 0 ? 540 : 410, 0.045, 'triangle', 0.032);
    lastRates = computeRates();
    refreshFastUI();
    return true;
  }

  function adjustFurnaceOutput(modeType, delta) {
    const total = state.buildings.blast_furnace || 0;
    if (total <= 0) return false;
    const f = syncFurnaceSlots();
    const d = Math.trunc(delta);
    if (modeType === 'iron') {
      if (d > 0) {
        const free = total - (f.ironModeSlots + f.steelModeSlots);
        if (free > 0) {
          f.ironModeSlots += Math.min(d, free);
        } else if (f.steelModeSlots > 0) {
          const shift = Math.min(d, f.steelModeSlots);
          f.steelModeSlots -= shift;
          f.ironModeSlots += shift;
        } else return false;
      } else if (d < 0) {
        if (f.ironModeSlots <= 0) return false;
        f.ironModeSlots = Math.max(0, f.ironModeSlots + d);
      }
    } else if (modeType === 'steel') {
      if (!isCraftUnlocked('steel')) {
        showToast(`需先研究「${getTechView(DATA.TECH_BY_ID.steel_carburizing).name}」开启精钢冶炼模式`);
        return false;
      }
      if (d > 0) {
        const free = total - (f.ironModeSlots + f.steelModeSlots);
        if (free > 0) {
          f.steelModeSlots += Math.min(d, free);
        } else if (f.ironModeSlots > 0) {
          const shift = Math.min(d, f.ironModeSlots);
          f.ironModeSlots -= shift;
          f.steelModeSlots += shift;
        } else return false;
      } else if (d < 0) {
        if (f.steelModeSlots <= 0) return false;
        f.steelModeSlots = Math.max(0, f.steelModeSlots + d);
      }
    }
    syncFurnaceSlots();
    AudioFX.tap(d > 0 ? 580 : 420, 0.045, 'triangle', 0.032);
    lastRates = computeRates();
    refreshFastUI();
    return true;
  }

  function applyFurnacePreset(preset) {
    const total = state.buildings.blast_furnace || 0;
    if (total <= 0) return false;
    const f = syncFurnaceSlots();
    const hasCoal = isBaseResUnlocked('coal');
    const hasSteel = isCraftUnlocked('steel');
    if (hasCoal) { f.coalSlots = total; f.woodSlots = 0; }
    else { f.woodSlots = total; f.coalSlots = 0; }

    if (preset === 'iron' || !hasSteel) {
      f.ironModeSlots = total;
      f.steelModeSlots = 0;
    } else if (preset === 'balanced') {
      f.steelModeSlots = Math.ceil(total / 2);
      f.ironModeSlots = total - f.steelModeSlots;
    } else if (preset === 'steel') {
      f.steelModeSlots = total;
      f.ironModeSlots = 0;
    }
    syncFurnaceSlots();
    AudioFX.tap(600, 0.05, 'triangle', 0.034);
    lastRates = computeRates();
    refreshFastUI();
    return true;
  }

  function adjustMillPowerSlots(delta) {
    const mills = state.buildings.watermill_estate || 0;
    if (mills <= 0) return false;
    syncPowerSlots();
    const next = Math.max(0, Math.min(mills, state.power.millPowerSlots + Math.trunc(delta)));
    if (next === state.power.millPowerSlots) return false;
    state.power.millPowerSlots = next;
    AudioFX.tap(delta > 0 ? 590 : 440, 0.045, 'triangle', 0.032);
    lastRates = computeRates();
    refreshFastUI();
    return true;
  }

  function togglePowerModule(modId) {
    if (!DATA.POWER_MODULE_BY_ID[modId]) return false;
    syncPowerSlots();
    state.power.enabled[modId] = !state.power.enabled[modId];
    AudioFX.tap(state.power.enabled[modId] ? 620 : 380, 0.045, 'triangle', 0.032);
    lastRates = computeRates();
    refreshFastUI();
    return true;
  }

  // =========================================================================
  // 7. 科技研究、建筑建造、奇观施工与建造队列
  // =========================================================================
  function areTechPrereqsMet(tech) {
    if (!tech) return false;
    return (tech.prereqs || []).every(p => !!state.techs[p]);
  }

  function areTechExtraReqsMet(tech) {
    if (!tech) return false;
    if (tech.requiresSteamBoiler && (state.buildings.steam_boiler || 0) < 1) return false;
    if (tech.requiresWonderStage && (state.wonderStage || 0) < tech.requiresWonderStage) return false;
    return true;
  }

  function getTechExtraReqText(tech) {
    if (!tech) return '';
    const prof = getProfile();
    const reqs = [];
    if (tech.requiresSteamBoiler) {
      const k = state.buildings.steam_boiler || 0;
      reqs.push(`${getBldName('steam_boiler')} ${Math.min(1, k)}/1`);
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

    if (techId === 'mint_reform') {
      state.taxRate = 20;
      addLog(`⚖ 「${tv.name}」施行！前往「帝政与行省」调节 0%–45% 帝国税率平衡财政与士气。`, 'milestone');
    } else if (techId === 'waterwheel_drive') {
      addLog(`⚡ 「${tv.name}」就绪！建造「${getBldName('watermill_estate')}」即可切换磨粮/动力并启用四大机械动力模块！`, 'milestone');
    } else if (techId === 'blast_furnace_tech') {
      addLog(`⚙ 「${tv.name}」落成！建造「${getBldName('blast_furnace')}」后可在双轴高炉分配器自由配置燃料与产出，并可在「${prof.isAquatic ? '海政与海省' : '帝政与行省'}」确立第二幕工艺学派！`, 'milestone');
    } else if (techId === 'imperial_academy') {
      addLog(`🧭 「${tv.name}」落成！前往「${prof.isAquatic ? '海政与海省' : '帝政与行省'}」确立第三幕疆域国策分岔！`, 'milestone');
    } else if (techId === 'steel_carburizing') {
      // 若已有空闲或全铁矿高炉且 ≥2 座，自动转 1 座炼钢让玩家立刻感受到精钢产出！
      const f = syncFurnaceSlots();
      if ((state.buildings.blast_furnace || 0) >= 2 && f.steelModeSlots === 0 && f.ironModeSlots >= 2) {
        f.ironModeSlots -= 1;
        f.steelModeSlots += 1;
      }
      addLog(`🔩 「${tv.name}」突破！双轴高炉现已开放「${getResName('steel')}」冶炼模式！`, 'milestone');
    } else if (techId === 'iron_infantry') {
      addLog(`🛡 「${tv.name}」编成！周边三大${prof.isAquatic ? '海省' : '行省'}已在「帝政与行省」现身，可经略整合直指大一统！`, 'milestone');
    } else if (techId === 'provincial_governor') {
      addLog(`🏛 「${tv.name}」颁布！前往「帝政与行省」确立帝国政体并开启行省外交归附与财政并购！`, 'milestone');
    } else if (techId === 'lighthouse_blueprint') {
      addLog(`🏛 四阶铁器奇观「${prof.wonderName}」正式立项！在「帝国建设」顶部即可分段施工。`, 'milestone');
      showToast(`🏛 开启四阶奇观「${prof.wonderName}」！`);
    } else if (techId === 'high_pressure_boiler') {
      addLog(`⚡ 「${tv.name}」突破！建造「${getBldName('steam_boiler')}」并完工 4/4「${prof.wonderName}」，即可达成收官！`, 'milestone');
    } else if (techId === 'dawn_of_steam') {
      completeEra3();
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
    const after = state.buildings[bldId];
    AudioFX.tap(380 + Math.min(200, after * 12), 0.065, 'triangle', 0.04);

    // 智能自动分配新造高炉与动力磨坊槽位，让玩家立刻收获收益且随时可微调
    if (bldId === 'blast_furnace') {
      const f = syncFurnaceSlots();
      const added = bundle.count;
      const preferCoal = isBaseResUnlocked('coal') && ((state.buildings.coal_mine || 0) >= 1 || (state.jobs.coal_miner || 0) >= 1 || (state.resources.coal || 0) > 20);
      for (let i = 0; i < added; i++) {
        if (preferCoal) f.coalSlots += 1;
        else f.woodSlots += 1;
        if (isCraftUnlocked('steel') && f.steelModeSlots < Math.ceil((f.ironModeSlots + f.steelModeSlots + 1) / 2)) {
          f.steelModeSlots += 1;
        } else {
          f.ironModeSlots += 1;
        }
      }
      syncFurnaceSlots();
    } else if (bldId === 'watermill_estate') {
      syncPowerSlots();
      // 前 4 座轮机磨坊优先切入动力模式（满足 mines+cement+craft+academy 9 MW），后续留作磨粮
      for (let i = 0; i < bundle.count; i++) {
        if (state.power.millPowerSlots < 5) state.power.millPowerSlots += 1;
      }
      syncPowerSlots();
    }

    const bName = getBldName(bldId);
    const prof = getProfile();
    SCENE.spawnInteractiveHint(def.zone, `建成 ${bName} ×${bundle.count}`, '#fef3c7');

    if (bldId === 'blast_furnace' && before === 0) {
      addLog(`⚙ 首座「${bName}」运转！已自动配置燃料与产出槽，可在高炉面板随时调整。`, 'milestone');
    } else if (bldId === 'watermill_estate' && before === 0) {
      addLog(`⚡ 首座「${bName}」就绪！已自动接入 +2 MW 机械动力赋能矿井传动，可在动力网格随时切换！`, 'milestone');
    } else if (bldId === 'grand_port' && before === 0) {
      addLog(`⚓ 首座「${bName}」开港！开放 4:1 港口买卖与 +3 条自动进出口被动商路。`, 'milestone');
    } else if (bldId === 'steam_boiler' && before === 0) {
      const ws = state.wonderStage || 0;
      const finaleName = getTechView(DATA.TECH_BY_ID.dawn_of_steam).name;
      if (ws >= 4) {
        addLog(`🏆 首座「${bName}」(+5 MW) 鸣笛运转！收官前提全部达成，立即研究「${finaleName}」！`, 'milestone');
      } else {
        addLog(`⚡ 首座「${bName}」(+5 MW) 运转！再将「${prof.wonderName}」推进至 4/4（现 ${ws}/4），即可研究「${finaleName}」！`, 'milestone');
      }
      showToast(`⚡ 「${bName}」运转 (+5 MW)！`);
    }

    renderAllPanels(true);
    return true;
  }

  function buildWonderStage() {
    if (!state.techs.lighthouse_blueprint) return false;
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
    SCENE.spawnInteractiveHint('capital', `${prof.wonderName} ${state.wonderStage}/4 完工!`, '#fde047');
    if (SCENE.triggerZoneReveal) SCENE.triggerZoneReveal('capital');

    if (state.wonderStage >= 4) {
      const finaleName = getTechView(DATA.TECH_BY_ID.dawn_of_steam).name;
      if ((state.buildings.steam_boiler || 0) >= 1) {
        addLog(`✨ 宏伟奇观「${prof.wonderName}」4/4 圆满落成！现在即可研究「${finaleName}」开启新纪元！`, 'milestone');
      } else {
        addLog(`✨ 宏伟奇观「${prof.wonderName}」4/4 圆满落成！再建成「${getBldName('steam_boiler')}」即可研究「${finaleName}」！`, 'milestone');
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
  // 8. 帝政与行省操作：税率 / 4帝国政体 / 大港商路 / 3路径整合 -> 大一统
  // =========================================================================
  function setTaxRate(val) {
    if (!state.techs.mint_reform) return false;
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
    if (gov.unlockTech && !state.techs[gov.unlockTech]) {
      showToast(`请先研究「${getTechView(DATA.TECH_BY_ID[gov.unlockTech]).name}」`);
      return false;
    }
    if (state.gov === govId) return false;
    if (state.gov !== 'city_confederacy' && state.govCooldown > 0) {
      showToast(`政体改制冷却中，还需 ${Math.ceil(state.govCooldown)} 秒`);
      return false;
    }
    const wasConfed = state.gov === 'city_confederacy';
    state.gov = govId;
    state.govCooldown = wasConfed ? 0 : 90;
    if (state.taxRate > getMaxTaxRate()) state.taxRate = getMaxTaxRate();

    const gv = getGovView(govId);
    AudioFX.chord();
    addLog(`🏛 帝国确立新政体「${gv.name}」：${gv.pros}`, 'milestone');
    showToast(`🏛 已切换政体为「${gv.name}」`);
    SCENE.spawnInteractiveHint('capital', `新政体: ${gv.name}`, '#fde047');
    saveGame();
    renderAllPanels(true);
    return true;
  }

  function marketTrade(resId, side, qty = 30) {
    if ((state.buildings.grand_port || 0) < 1 || !isBaseResUnlocked(resId)) return false;
    const def = DATA.BASE_RES_BY_ID[resId];
    if (!def || !def.tradeable) return false;
    const amount = Math.max(1, Math.round(Number(qty) || 30));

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
      SCENE.spawnInteractiveHint('citadel', `买入 +${amount} ${getResName(resId)}`, '#bbf7d0');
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
      SCENE.spawnInteractiveHint('citadel', `卖出 +${totalGold} ${getResName('gold')}`, '#fde68a');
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
      showToast(`被动商路配额已满（${cap} 条），可增建「${getBldName('grand_port')}」`);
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
    for (const k of ['food', 'lumber', 'stone', 'iron_ore', 'coal']) {
      while (used > cap && state.tradeRoutes[k] !== 0) {
        state.tradeRoutes[k] += state.tradeRoutes[k] > 0 ? -1 : 1;
        used--;
      }
    }
  }

  function spyProvince(provId) {
    if (!state.techs.iron_infantry) return false;
    const p = DATA.PROVINCE_BY_ID[provId];
    const st = state.provinces[provId];
    if (!p || !st || st.status !== 'independent') return false;
    if (st.cooldown > 0) {
      showToast(`该省谍报行动冷却中（剩 ${Math.ceil(st.cooldown)} 秒）`);
      return false;
    }
    if ((state.resources.gold || 0) + 1e-6 < p.spyCost) {
      showToast(`${getResName('gold')}不足（需 ${p.spyCost}）`);
      return false;
    }
    addResource('gold', -p.spyCost);
    const hstlDrop = (state.gov === 'republic' ? 24 : 18) + (state.techs.geological_cartography ? 4 : 0);
    st.hstl = Math.max(0, (st.hstl || 0) - hstlDrop);
    st.unrest = Math.min(100, (st.unrest || 0) + 20);
    st.spies = Math.min(3, (st.spies || 0) + 1);
    st.cooldown = 12;
    const knGain = 22 + st.spies * 8;
    addResource('knowledge', knGain);
    const pv = getProvinceView(provId);
    AudioFX.tap(640, 0.06, 'triangle', 0.036);
    addLog(`🕵 密探渗透「${pv.name}」成功！敌意降至 ${st.hstl}、动荡升至 ${st.unrest}%（守军与归附门槛大降），获 ${knGain} ${getResName('knowledge')}。`, 'milestone');
    SCENE.spawnInteractiveHint('citadel', `渗透${pv.name} 敌意-${hstlDrop}`, '#99f6e4');
    renderCivicPanel(true);
    refreshFastUI();
    return true;
  }

  function raidProvince(provId) {
    if (!state.techs.iron_infantry) return false;
    const p = DATA.PROVINCE_BY_ID[provId];
    const st = state.provinces[provId];
    if (!p || !st || st.status !== 'independent') return false;
    if (st.cooldown > 0) {
      showToast(`军团突袭休整中（剩 ${Math.ceil(st.cooldown)} 秒）`);
      return false;
    }
    const freeSoldiers = Math.max(0, (state.jobs.soldier || 0) - getTotalLockedSoldiers());
    if (freeSoldiers < 1 && state.mercBoostTimer <= 0) {
      showToast(`需有空闲的${getJobName('soldier')}或重金募军`);
      return false;
    }
    const availPower = getAvailableArmyPower();
    const reqPower = Math.max(12, Math.round(getProvinceEffectiveMil(provId) * 0.68));
    if (availPower < reqPower) {
      showToast(`可用军力不足！突袭「${getProvinceView(provId).name}」需 ${reqPower}（现 ${availPower}）`);
      return false;
    }
    const mods = getMods();
    const lootMult = mods.raidLootMult * (state.techs.heavy_cataphracts ? 1.25 : 1.0);
    const got = [];
    for (const [k, v] of Object.entries(p.raidLoot)) {
      if (DATA.BASE_RES_BY_ID[k] && !isBaseResUnlocked(k)) continue;
      if (DATA.CRAFT_RES_BY_ID[k] && !isCraftUnlocked(k)) continue;
      const amt = Math.max(1, Math.round(v * lootMult));
      addResource(k, amt);
      got.push(`${getResName(k)} +${amt}`);
    }
    st.hstl = Math.min(100, (st.hstl || 0) + 10);
    st.cooldown = 45;
    if (state.gov !== 'empire_monarchy') state.warWearyTimer = 25;

    const pv = getProvinceView(provId);
    AudioFX.chord();
    addLog(`⚔ 突袭「${pv.name}」大捷！缴获 ${got.join('、')}。`, 'milestone');
    SCENE.spawnInteractiveHint('citadel', `突袭${pv.name} 满载归营!`, '#fed7aa');
    renderCivicPanel(true);
    refreshFastUI();
    return true;
  }

  function occupyProvince(provId) {
    if (!state.techs.iron_infantry) return false;
    const p = DATA.PROVINCE_BY_ID[provId];
    const st = state.provinces[provId];
    if (!p || !st || st.status !== 'independent') return false;
    const reqLock = getProvinceGarrisonReq(provId);
    const freeSoldiers = Math.max(0, (state.jobs.soldier || 0) - getTotalLockedSoldiers());
    if (freeSoldiers < reqLock) {
      showToast(`围城占领「${getProvinceView(provId).name}」需锁定 ${reqLock} 名空闲${getJobName('soldier')}（现空闲 ${freeSoldiers} 名）`);
      return false;
    }
    const availPower = getAvailableArmyPower();
    const reqPower = getProvinceEffectiveMil(provId);
    if (availPower < reqPower) {
      showToast(`可用军力不足！占领「${getProvinceView(provId).name}」需 ${reqPower} 军力（现 ${availPower}）`);
      return false;
    }
    st.status = 'occupied';
    st.lockedSoldiers = reqLock;
    st.cooldown = 0;
    if (state.gov !== 'empire_monarchy') state.warWearyTimer = 28;

    const pv = getProvinceView(provId);
    const bonusPct = state.gov === 'federation' ? 4 : 3;
    AudioFX.chord();
    addLog(`⚔ 铁甲围城占领「${pv.name}」！锁定 ${reqLock} 名驻军（大一统后解除），永久全局产出 +${bonusPct}% 并按秒上缴矿粮！`, 'milestone');
    showToast(`⚔ 已占领「${pv.name}」(${getIntegratedProvinceCount()}/3)`);
    SCENE.spawnInteractiveHint('citadel', `占领 ${pv.name}!`, '#fde047');
    saveGame();
    renderAllPanels(true);
    return true;
  }

  function annexProvince(provId) {
    if (!state.techs.provincial_governor) {
      showToast(`请先研究「${getTechView(DATA.TECH_BY_ID.provincial_governor).name}」开启外交归附`);
      return false;
    }
    const p = DATA.PROVINCE_BY_ID[provId];
    const st = state.provinces[provId];
    if (!p || !st || st.status !== 'independent') return false;
    const req = getProvinceAnnexReq(provId);
    const morale = computeMorale();
    if (st.hstl > req.maxHstl) {
      showToast(`「${getProvinceView(provId).name}」敌意过高（现 ${st.hstl}，需 ≤${req.maxHstl}，可先派遣密探渗透降敌意）`);
      return false;
    }
    if (morale.value < req.morale) {
      showToast(`帝国士气声望不足（现 ${morale.value}%，需 ≥${req.morale}%，可降低税率或举办盛典）`);
      return false;
    }
    for (const k of Object.keys(req.cost)) {
      if (DATA.CRAFT_RES_BY_ID[k] && !isCraftUnlocked(k)) {
        showToast(`需先解锁「${getResName(k)}」作为归附礼赠`);
        return false;
      }
    }
    if (!canAfford(req.cost)) {
      showToast('外交归附所需礼赠物资不足');
      return false;
    }
    spendCost(req.cost);
    st.status = 'annexed';
    st.lockedSoldiers = 0;
    st.hstl = 0;
    const pv = getProvinceView(provId);
    const bonusPct = state.gov === 'federation' ? 4 : 3;
    AudioFX.chord();
    addLog(`🕊 「${pv.name}」仰慕声望和平归附！永久全局产出 +${bonusPct}% 并贡献行省产出！`, 'milestone');
    showToast(`🕊 「${pv.name}」和平归附 (${getIntegratedProvinceCount()}/3)`);
    SCENE.spawnInteractiveHint('capital', `${pv.name} 归附!`, '#bbf7d0');
    saveGame();
    renderAllPanels(true);
    return true;
  }

  function purchaseProvince(provId) {
    if (!state.techs.provincial_governor) {
      showToast(`请先研究「${getTechView(DATA.TECH_BY_ID.provincial_governor).name}」开启财政并购`);
      return false;
    }
    const p = DATA.PROVINCE_BY_ID[provId];
    const st = state.provinces[provId];
    if (!p || !st || st.status !== 'independent') return false;
    const goldCost = getProvincePurchaseGold(provId);
    if ((state.resources.gold || 0) + 1e-6 < goldCost) {
      showToast(`${getResName('gold')}不足（并购需 ${goldCost}）`);
      return false;
    }
    addResource('gold', -goldCost);
    st.status = 'purchased';
    st.lockedSoldiers = 0;
    const pv = getProvinceView(provId);
    const bonusPct = state.gov === 'federation' ? 4 : 3;
    const upkeepNote = state.gov === 'federation' ? '（联邦政体免除 12% 维护税！）' : '（税收维护 -12%，联邦或大一统后免除）';
    AudioFX.chord();
    addLog(`💰 国库斥资 ${goldCost} ${getResName('gold')}完成「${pv.name}」财政并购！永久全局产出 +${bonusPct}% ${upkeepNote}`, 'milestone');
    showToast(`💰 已并购「${pv.name}」(${getIntegratedProvinceCount()}/3)`);
    SCENE.spawnInteractiveHint('capital', `并购 ${pv.name}!`, '#fde68a');
    saveGame();
    renderAllPanels(true);
    return true;
  }

  function declareUnification() {
    if (state.unified) return false;
    if (getIntegratedProvinceCount() < DATA.PROVINCES.length) {
      showToast(`需先整合全部 3 座行省（现 ${getIntegratedProvinceCount()}/3）`);
      return false;
    }
    state.unified = true;
    for (const p of DATA.PROVINCES) {
      if (state.provinces[p.id]) state.provinces[p.id].lockedSoldiers = 0;
    }
    const prof = getProfile();
    const gPct = state.gov === 'federation' ? 24 : 18;
    AudioFX.chord();
    addLog(prof.isAquatic
      ? `👑 【深海帝国大一统】宣告达成！一切驻军锁定与财政维护清零，永久获得全局产出 +${gPct}%、仓储建筑库容 +35%、铭币上限 +20%、博物上限 +15%！`
      : `👑 【帝国大一统】宣告达成！一切占领驻军锁定与并购税收维护清零，永久获得全局产出 +${gPct}%、仓储建筑库容 +35%、国库上限 +20%、科学上限 +15%！`, 'milestone');
    showToast(`👑 帝国大一统达成！全局 +${gPct}% · 仓储 +35%！`);
    SCENE.spawnInteractiveHint('capital', `👑 帝国大一统 +${gPct}%!`, '#fde047');
    saveGame();
    renderAllPanels(true);
    return true;
  }

  function hireMercenaries() {
    if (!state.techs.iron_infantry) return false;
    const costGold = 150;
    if ((state.resources.gold || 0) + 1e-6 < costGold) {
      showToast(`重金募军需要 ${costGold} ${getResName('gold')}`);
      return false;
    }
    addResource('gold', -costGold);
    const popCap = getPopCap();
    const solCap = getJobCap('soldier');
    if (state.pop < popCap && (state.jobs.soldier || 0) < solCap) {
      state.pop += 1;
      state.peakPop = Math.max(state.peakPop, state.pop);
      state.jobs.soldier = (state.jobs.soldier || 0) + 1;
      state.mercBoostTimer = Math.max(state.mercBoostTimer, 50);
      addLog(`⚔ 重金招募 1 名${getJobName('soldier')}入营并全军振奋（+24 临时军力 50 秒）！`, 'milestone');
      showToast(`⚔ 募得 1 名${getJobName('soldier')}并全军振奋！`);
    } else {
      state.mercBoostTimer = 75;
      addLog(`⚔ 重金雇佣精锐铁甲先锋助阵！总军力 +24，持续 75 秒。`, 'milestone');
      showToast('⚔ 雇佣先锋就位：总军力 +24（75秒）！');
    }
    AudioFX.chord();
    SCENE.spawnInteractiveHint('citadel', '重金募军 军力+24!', '#fecdd3');
    renderAllPanels(true);
    return true;
  }

  function triggerFestival() {
    const prof = getProfile();
    const festName = prof.isAquatic ? '深海和鸣盛典' : '帝国机械盛典';
    if (state.festivalCooldown > 0) {
      showToast(`${festName}冷却中，还需 ${Math.ceil(state.festivalCooldown)} 秒`);
      return false;
    }
    const cost = { food: 130, gold: 100 };
    if (!canAfford(cost)) {
      showToast(`举办${festName}资源不足（需 130 ${getResName('food')} + 100 ${getResName('gold')}）`);
      return false;
    }
    spendCost(cost);
    state.festivalTimer = 45;
    state.festivalCooldown = 95;
    AudioFX.chord();
    addLog(`🎉 全境举行为期 45 秒的「${festName}」！士气 +14%、士气上限 +8%。`, 'milestone');
    SCENE.spawnInteractiveHint('capital', `${festName} 士气+14%!`, '#fde047');
    refreshFastUI();
    return true;
  }

  // =========================================================================
  // 9. 人口与 10 岗位调度（尊重行省占领锁定驻军）
  // =========================================================================
  function syncPopIntegrity() {
    if (!isJobVisible(state.defaultJob) || !DATA.JOB_BY_ID[state.defaultJob]?.uncapped) {
      state.defaultJob = 'farmer';
    }
    const lockedSoldiers = getTotalLockedSoldiers();
    let assigned = 0;
    for (const j of DATA.JOBS) {
      const cap = getJobCap(j.id);
      if (state.jobs[j.id] > cap) state.jobs[j.id] = cap;
      if (state.jobs[j.id] < 0) state.jobs[j.id] = 0;
      if (j.id === 'soldier' && state.jobs[j.id] < lockedSoldiers) {
        state.jobs[j.id] = Math.min(cap, lockedSoldiers);
      }
      assigned += state.jobs[j.id];
    }
    if (assigned < state.pop) {
      state.jobs[state.defaultJob] = (state.jobs[state.defaultJob] || 0) + (state.pop - assigned);
    } else if (assigned > state.pop) {
      let extra = assigned - state.pop;
      for (const j of DATA.JOBS) {
        if (extra <= 0) break;
        const floor = j.id === 'soldier' ? lockedSoldiers : 0;
        const take = Math.min(extra, Math.max(0, (state.jobs[j.id] || 0) - floor));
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
      const donors = [state.defaultJob, 'farmer', 'lumberjack', 'iron_miner', 'coal_miner']
        .filter((d, i, arr) => d !== jobId && arr.indexOf(d) === i && isJobVisible(d));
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
      const floor = jobId === 'soldier' ? getTotalLockedSoldiers() : 0;
      if (jobId === 'soldier' && cur <= floor && floor > 0) {
        showToast(`有 ${floor} 名${getJobName('soldier')}正在驻防已占领行省（宣告大一统后全部解放）`);
        return;
      }
      const take = Math.min(Math.max(0, cur - floor), -delta);
      if (take <= 0) return;
      const target = jobId === state.defaultJob
        ? (state.defaultJob === 'farmer' ? 'lumberjack' : 'farmer')
        : state.defaultJob;
      if (target === jobId) return;
      state.jobs[jobId] -= take;
      state.jobs[target] = (state.jobs[target] || 0) + take;
      AudioFX.tap(410, 0.04, 'triangle', 0.028);
    }
    renderIndustryPanel(false);
    refreshFastUI();
  }

  function setDefaultJob(jobId) {
    const j = DATA.JOB_BY_ID[jobId];
    if (!j || !j.uncapped || !isJobVisible(jobId)) return;
    state.defaultJob = jobId;
    AudioFX.tap(600, 0.05, 'triangle', 0.034);
    showToast(`已将「${getJobName(jobId)}」设为新人口默认岗位`);
    renderIndustryPanel(true);
  }

  // =========================================================================
  // 10. 敌袭预警与驱逐
  // =========================================================================
  function startRaid(forced = false) {
    if (state.raid.phase !== 'none') return;
    const prof = getProfile();
    const mods = getMods();
    const pool = prof.isAquatic ? DATA.RAID_TEMPLATES.ocean : DATA.RAID_TEMPLATES.land;
    const tierIdx = state.pop >= 28 ? 2 : (state.pop >= 16 ? 1 : 0);
    const tpl = pool[Math.min(pool.length - 1, forced ? Math.min(1, pool.length - 1) : tierIdx)];
    const targetZone = DATA.isZoneUnlocked(tpl.zone, state) ? tpl.zone : 'capital';
    const warnSec = Math.round(16 * mods.raidWarnMult * (state.techs.imperial_postal_relay ? 1.25 : 1.0));
    state.raid = {
      phase: 'warn',
      id: tpl.id,
      name: tpl.name,
      zone: targetZone,
      power: Math.round(tpl.power * (0.85 + Math.min(0.7, state.pop * 0.018))),
      manualHits: 0,
      remaining: warnSec,
      maxTime: warnSec,
      sprite: tpl.sprite,
      nextIn: 185
    };
    AudioFX.alert();
    addLog(`⚠ 边防警报！${tpl.name}正朝${DATA.getZoneDisplayName(targetZone, state, prof)}逼近（${warnSec} 秒预警）！`, 'crisis');
    refreshFastUI();
  }

  function repelRaidClick() {
    if (state.raid.phase === 'none') return;
    state.raid.manualHits = (state.raid.manualHits || 0) + 10;
    AudioFX.tap(460, 0.06, 'square', 0.028);
    SCENE.spawnInteractiveHint(state.raid.zone, '督战迎敌 +10 战力!', '#fecdd3');
    if (state.raid.phase === 'active') {
      const def = computeArmyPower(false) + state.raid.manualHits;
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
      addLog(`🛡 帝国军团击退${r.name}！缴获战利品：${got.join('、')}。`, 'milestone');
      SCENE.spawnInteractiveHint(r.zone, `击退来敌! ${got[0] || ''}`, '#bbf7d0');
    } else {
      const fortMit = Math.pow(0.82, Math.min(4, (state.buildings.iron_fortress || 0) + (state.buildings.field_hospital || 0)));
      const lossRatio = Math.max(0.03, Math.min(0.18, 0.10 * mods.raidLossMult * fortMit));
      const lostFood = Math.round((state.resources.food || 0) * lossRatio);
      const lostGold = Math.round((state.resources.gold || 0) * lossRatio * 0.75);
      addResource('food', -lostFood);
      if (lostGold > 0) addResource('gold', -lostGold);
      AudioFX.alert();
      addLog(`💥 ${r.name}洗劫外围抢走 ${getResName('food')} ${lostFood}${lostGold > 0 ? `、${getResName('gold')} ${lostGold}` : ''}（快修${getBldName('iron_fortress')}并增派${getJobName('soldier')}）。`, 'crisis');
    }

    state.raid = {
      phase: 'none', id: '', name: '', zone: 'citadel', power: 0, manualHits: 0,
      remaining: 0, maxTime: 0, sprite: '', nextIn: 170 + Math.round(Math.random() * 55)
    };
    refreshFastUI();
  }

  // =========================================================================
  // 11. 场景子区交互回调（完整支持 5 子区全部 17 种动作）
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

  function checkAndStartHotspotCooldown(cdKey, durationSec, zoneId, hx, hy) {
    if (!state.hotspotCooldowns || typeof state.hotspotCooldowns !== 'object') {
      state.hotspotCooldowns = {};
    }
    const rem = state.hotspotCooldowns[cdKey] || 0;
    if (rem > 0.05) {
      const msg = `冷却中 (${Math.ceil(rem)}s)`;
      AudioFX.tap(240, 0.04, 'square', 0.02);
      SCENE.spawnInteractiveHint(zoneId || 'capital', msg, '#cbd5e1', hx, hy);
      showToast(msg);
      return false;
    }
    state.hotspotCooldowns[cdKey] = durationSec;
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
      if (state.raid.phase !== 'none') {
        repelRaidClick();
        return true;
      }
      if (!checkAndStartHotspotCooldown('drill_legion', 15, zoneId || 'citadel', hx, hy)) return false;
      state.drillBoostTimer = 25;
      AudioFX.tap(480, 0.055, 'triangle', 0.036);
      SCENE.spawnInteractiveHint(zoneId || 'citadel', '边防戒备 军力+12%(25s)!', '#fecdd3', hx, hy);
      refreshFastUI();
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
      SCENE.spawnInteractiveHint('capital',
        state.techs.lighthouse_blueprint
          ? (ws >= 4 ? `✨ ${prof.wonderName} 4/4 已落成!` : `🏛 ${prof.wonderName} 第 ${ws}/4 阶`)
          : `研究蓝图后在此立起${prof.wonderName}`,
        '#fde047', hx, hy);
    } else if (actionId === 'collect_mint') {
      if (!checkAndStartHotspotCooldown('collect_mint', 15, 'capital', hx, hy)) return false;
      const gAmt = Math.max(5, Math.round((5 + state.pop * 0.15) * mods.goldMult));
      addResource('gold', gAmt);
      AudioFX.tap(620, 0.055, 'triangle', 0.035);
      SCENE.spawnInteractiveHint('capital', `巡查${prof.isAquatic ? '铭币' : '铸币'} +${gAmt} ${getResName('gold')}`, '#fde047', hx, hy);
    } else if (actionId === 'press_books') {
      if (!checkAndStartHotspotCooldown('press_books', 18, 'capital', hx, hy)) return false;
      state.pressBoostTimer = 15;
      const kn = Math.max(4, Math.round(4 * mods.knowledgeMult));
      addResource('knowledge', kn);
      AudioFX.tap(650, 0.055, 'triangle', 0.036);
      SCENE.spawnInteractiveHint('capital', `${prof.isAquatic ? '晶板铭印' : '督印典籍'} +12%(15s) · +${kn}`, '#99f6e4', hx, hy);
    } else if (actionId === 'stoke_blast') {
      if (!checkAndStartHotspotCooldown('stoke_blast', 15, 'steelworks', hx, hy)) return false;
      state.furnaceBoostTimer = 15;
      const rawOre = Math.max(2, Math.round(3 * mods.oreMult));
      addResource('iron_ore', rawOre);
      AudioFX.tap(520, 0.06, 'triangle', 0.038);
      SCENE.spawnInteractiveHint('steelworks',
        prof.isAquatic ? `热泉增压 +15%(15s) · +${rawOre}铁砂` : `炉势助推 +15%(15s) · +${rawOre}铁矿`,
        '#fde047', hx, hy);
    } else if (actionId === 'mine_iron_coal') {
      if (!checkAndStartHotspotCooldown('mine_iron_coal', 8, 'steelworks', hx, hy)) return false;
      doManualGather('ore', 'steelworks');
    } else if (actionId === 'pour_cement') {
      if (!checkAndStartHotspotCooldown('pour_cement', 12, 'steelworks', hx, hy)) return false;
      if (isCraftUnlocked('cement') && canAfford(DATA.CRAFT_RES_BY_ID.cement.recipe)) {
        craftManual('cement', 1);
      } else {
        const st = getManualGain('stone');
        addResource('stone', st);
        AudioFX.tap(360, 0.055, 'triangle', 0.036);
        SCENE.spawnInteractiveHint('steelworks', `${prof.isAquatic ? '采掘玄武粉' : '整备灰浆石'} +${st} ${getResName('stone')}`, '#e7e5e4', hx, hy);
      }
    } else if (actionId === 'observe_stars') {
      if (!checkAndStartHotspotCooldown('observe_stars', 18, 'academy', hx, hy)) return false;
      state.observeBoostTimer = 15;
      const kn = Math.max(5, Math.round(5 * mods.knowledgeMult));
      addResource('knowledge', kn);
      AudioFX.tap(680, 0.055, 'sine', 0.036);
      SCENE.spawnInteractiveHint('academy', `${prof.isAquatic ? '观潮校准' : '观星校准'} +15%(15s) · +${kn}`, '#7dd3fc', hx, hy);
    } else if (actionId === 'debate_academy') {
      if (!checkAndStartHotspotCooldown('debate_academy', 18, 'academy', hx, hy)) return false;
      const kn = Math.max(4, Math.round(4 * mods.knowledgeMult));
      addResource('knowledge', kn);
      AudioFX.tap(620, 0.055, 'triangle', 0.035);
      SCENE.spawnInteractiveHint('academy', `${prof.isAquatic ? '博物论辩' : '学院论辩'} +${kn} ${getResName('knowledge')}`, '#99f6e4', hx, hy);
    } else if (actionId === 'harvest_crop') {
      const plotKey = 'harvest_crop:' + (p.plotId !== undefined && p.plotId !== null ? String(p.plotId) : 'default');
      if (!checkAndStartHotspotCooldown(plotKey, 8, 'estate', hx, hy)) return false;
      const mult = p.ripe ? 1.45 : 1.0;
      const amt = Math.max(3, Math.round(getManualGain('food') * mult));
      addResource('food', amt);
      AudioFX.tap(p.ripe ? 610 : 510, 0.055, 'triangle', 0.036);
      SCENE.spawnInteractiveHint('estate', `${prof.isAquatic ? '藻园采收' : '庄园抢收'} +${amt} ${getResName('food')}`, '#bbf7d0', hx, hy);
    } else if (actionId === 'toggle_mill_wheel') {
      const mills = state.buildings.watermill_estate || 0;
      if (mills > 0) {
        const cur = state.power.millPowerSlots || 0;
        const next = cur >= mills ? 0 : cur + 1;
        state.power.millPowerSlots = next;
        const canBoost = checkAndStartHotspotCooldown('toggle_mill_wheel', 12, 'estate', hx, hy);
        if (canBoost) state.millBoostTimer = 15;
        AudioFX.tap(560, 0.06, 'sine', 0.036);
        SCENE.spawnInteractiveHint('estate', `轮机切换：动力 ${next}/${mills} (+${next * 2}MW)${canBoost ? ' · 增效15s' : ''}`, '#bae6fd', hx, hy);
      } else {
        if (!checkAndStartHotspotCooldown('toggle_mill_wheel', 12, 'estate', hx, hy)) return false;
        const amt = getManualGain('food');
        addResource('food', amt);
        AudioFX.tap(540, 0.055, 'sine', 0.035);
        SCENE.spawnInteractiveHint('estate', `调试轮轴 +${amt} ${getResName('food')}`, '#bae6fd', hx, hy);
      }
    } else if (actionId === 'clear_pest') {
      if (!checkAndStartHotspotCooldown('clear_pest', 10, 'estate', hx, hy)) return false;
      const amt = Math.max(3, Math.round(getManualGain('food') * 1.25));
      addResource('food', amt);
      AudioFX.tap(620, 0.06, 'triangle', 0.038);
      SCENE.spawnInteractiveHint('estate', `${prof.isAquatic ? '清除噬藻海胆' : '除害护庄'} +${amt} ${getResName('food')}`, '#86efac', hx, hy);
    } else if (actionId === 'check_silo') {
      if (!checkAndStartHotspotCooldown('check_silo', 15, 'estate', hx, hy)) return false;
      state.siloAirTimer = 30;
      const saved = Math.max(3, Math.round(getManualGain('food') * 0.85));
      addResource('food', saved);
      AudioFX.tap(500, 0.055, 'triangle', 0.035);
      SCENE.spawnInteractiveHint('estate', prof.isAquatic ? `保鲜仓巡检 减损(30s) +${saved}` : `铁仓通风 腐败减半(30s) +${saved}`, '#fef08a', hx, hy);
    } else if (actionId === 'drill_legion') {
      if (!checkAndStartHotspotCooldown('drill_legion', 15, 'citadel', hx, hy)) return false;
      state.drillBoostTimer = 25;
      AudioFX.tap(480, 0.06, 'triangle', 0.038);
      SCENE.spawnInteractiveHint('citadel', `${prof.isAquatic ? '钢卫演武' : '铁军演武'} 军力+12%(25s)!`, '#fecdd3', hx, hy);
    } else if (actionId === 'dispatch_port') {
      if (!checkAndStartHotspotCooldown('dispatch_port', 18, 'citadel', hx, hy)) return false;
      const g = Math.max(8, Math.round((10 + getUsedTradeRoutes() * 1.5) * mods.goldMult));
      addResource('gold', g);
      AudioFX.tap(600, 0.055, 'triangle', 0.036);
      SCENE.spawnInteractiveHint('citadel', prof.isAquatic ? `催发洋流商舟 +${g}${getResName('gold')}` : `催发大港货轮 +${g}${getResName('gold')}`, '#fde047', hx, hy);
    } else if (actionId === 'inspect_province') {
      if (activeTab !== 'civic') switchTab('civic');
      const sec = document.getElementById('provincesSection');
      if (sec) sec.scrollIntoView({ behavior: 'smooth', block: 'center' });
      if (!checkAndStartHotspotCooldown('inspect_province', 15, 'citadel', hx, hy)) return false;
      const kn = Math.max(3, Math.round(3 * mods.knowledgeMult));
      addResource('knowledge', kn);
      AudioFX.tap(640, 0.055, 'triangle', 0.035);
      SCENE.spawnInteractiveHint('citadel', `${prof.isAquatic ? '检视三海省军情' : '检视三行省军情'} +${kn} ${getResName('knowledge')}`, '#99f6e4', hx, hy);
    } else if (actionId === 'inspire_villager') {
      const job = p.job || 'farmer';
      if (!checkAndStartHotspotCooldown('inspire_villager:' + job, 10, zoneId || 'capital', hx, hy)) return false;
      if (job === 'iron_miner' || job === 'coal_miner') {
        const og = getManualGain('ore');
        addResource('iron_ore', Math.max(2, Math.round(og.iron_ore * 0.75)));
        if (og.coal > 0) addResource('coal', Math.max(1, Math.round(og.coal * 0.75)));
        AudioFX.tap(480, 0.05, 'triangle', 0.034);
        SCENE.spawnInteractiveHint(zoneId, `矿班鼓舞 +${Math.max(2, Math.round(og.iron_ore * 0.75))} ${getResName('iron_ore')}`, '#cbd5e1', hx, hy);
      } else if (job === 'lumberjack') {
        const amt = Math.max(2, Math.round(getManualGain('lumber') * 0.75));
        addResource('lumber', amt);
        AudioFX.tap(420, 0.05, 'triangle', 0.032);
        SCENE.spawnInteractiveHint(zoneId, `采材鼓舞 +${amt} ${getResName('lumber')}`, '#fde68a', hx, hy);
      } else if (job === 'scholar') {
        const kn = Math.max(3, Math.round(3 * mods.knowledgeMult));
        addResource('knowledge', kn);
        AudioFX.tap(660, 0.055, 'triangle', 0.035);
        SCENE.spawnInteractiveHint(zoneId, `格物启迪 +${kn} ${getResName('knowledge')}`, '#99f6e4', hx, hy);
      } else if (job === 'banker') {
        const g = Math.max(5, Math.round(6 * mods.goldMult));
        addResource('gold', g);
        AudioFX.tap(620, 0.055, 'triangle', 0.035);
        SCENE.spawnInteractiveHint(zoneId, `核账增收 +${g} ${getResName('gold')}`, '#fde047', hx, hy);
      } else if (job === 'furnace_op') {
        // 严禁零原料白送精钢/熟铁：改为短暂高炉提效 + 微量铁矿原料
        state.furnaceBoostTimer = Math.max(state.furnaceBoostTimer, 12);
        const oreAmt = Math.max(2, Math.round(3 * mods.oreMult));
        addResource('iron_ore', oreAmt);
        AudioFX.tap(600, 0.055, 'triangle', 0.036);
        SCENE.spawnInteractiveHint(zoneId, `炉班鼓舞 +15%(12s) · +${oreAmt} ${getResName('iron_ore')}`, '#fef08a', hx, hy);
      } else if (job === 'cement_worker') {
        // 严禁零原料白送水泥：改为短暂工坊提速 + 微量石料原料
        state.craftBoostTimer = Math.max(state.craftBoostTimer, 12);
        const stAmt = Math.max(3, Math.round(4 * mods.stoneMult));
        addResource('stone', stAmt);
        AudioFX.tap(580, 0.055, 'triangle', 0.036);
        SCENE.spawnInteractiveHint(zoneId, `拌料提速 +12%(12s) · +${stAmt} ${getResName('stone')}`, '#e7e5e4', hx, hy);
      } else if (job === 'artisan') {
        // 严禁零原料白送熟铁/玻璃：改为短暂工坊提速 + 微量矿石原料
        state.craftBoostTimer = Math.max(state.craftBoostTimer, 12);
        const oreAmt = Math.max(2, Math.round(2 * mods.oreMult));
        const stAmt = Math.max(2, Math.round(3 * mods.stoneMult));
        addResource('iron_ore', oreAmt);
        addResource('stone', stAmt);
        AudioFX.tap(590, 0.055, 'triangle', 0.036);
        SCENE.spawnInteractiveHint(zoneId, `工坊提速 +12%(12s) · +${oreAmt}${getResName('iron_ore')}/+${stAmt}${getResName('stone')}`, '#bae6fd', hx, hy);
      } else {
        const amt = Math.max(3, Math.round(getManualGain('food') * 0.75));
        addResource('food', amt);
        AudioFX.tap(510, 0.045, 'triangle', 0.032);
        SCENE.spawnInteractiveHint(zoneId, `劳作鼓舞 +${amt} ${getResName('food')}`, '#bbf7d0', hx, hy);
      }
    }
    refreshFastUI();
    return true;
  }

  // =========================================================================
  // 12. 收官仪式与工业时代传承档案（era3Result -> starfire_era3_handoff）
  // =========================================================================
  function buildEra3Result() {
    const o = state.origin;
    const sp = SHARED.getSpeciesById(o.speciesId);
    const genus = SHARED.getGenusById(o.genusId);
    const prof = getProfile();
    const pwr = computePowerState();

    const provinceSummary = {};
    for (const p of DATA.PROVINCES) {
      provinceSummary[p.id] = state.provinces[p.id]?.status || 'independent';
    }

    return {
      era: 3,
      eraName: '铁器时代',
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
      doctrines: Object.assign({}, state.doctrines || {}),
      unified: !!state.unified,
      integratedProvinces: getIntegratedProvinceCount(),
      provinceSummary,
      powerProdMW: pwr.powerProd,
      steamBoilers: state.buildings.steam_boiler || 0,
      blastFurnaces: state.buildings.blast_furnace || 0,
      buildings: { ...state.buildings },
      sharedTrait: genus ? genus.sharedTrait : null,
      posTraits: sp ? sp.posTraits : [],
      negTrait: sp ? sp.negTrait : null,
      exportedAt: Date.now()
    };
  }

  function completeEra3() {
    state.era3Completed = true;
    state.era3Result = buildEra3Result();
    const prof = getProfile();
    AudioFX.chord();
    addLog(prof.isAquatic
      ? `🏆 【${state.origin.speciesName}】在「${prof.wonderName}」落成与「${getBldName('steam_boiler')}」澎湃动力见证下完成深海涡轮原型！铁器时代圆满收官，工业动力纪元已启！`
      : `🏆 【${state.origin.speciesName}】在「${prof.wonderName}」光耀四方与「${getBldName('steam_boiler')}」轰鸣运转下成功点亮蒸汽机原型！铁器时代圆满收官，工业蒸汽纪元已启！`, 'milestone');
    try {
      localStorage.setItem(ERA3_HANDOFF_KEY, JSON.stringify(state.era3Result));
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
    const res = buildEra3Result();
    state.era3Result = res;
    try {
      localStorage.setItem(ERA3_HANDOFF_KEY, JSON.stringify(res));
    } catch (_) {}
    const prof = getProfile();

    document.getElementById('ceremonyBannerTag').textContent =
      `第 3 时代圆满达成 · ${res.speciesName} · ${res.habitatName}${res.unified ? ' · 👑大一统' : ''}`;
    document.getElementById('ceremonyTitle').textContent = prof.isAquatic
      ? `【${res.speciesName}】筑成${prof.wonderName}，迈向深海工业动力纪元！`
      : `【${res.speciesName}】筑成${prof.wonderName}，迈向蒸汽工业黎明！`;
    document.getElementById('ceremonyDesc').textContent = prof.isAquatic
      ? `历经 ${res.daysSurvived} 天潮汐更迭，深海海国发展至 ${res.peakPop} 位族人，以「${res.govName}」治国（${res.unified ? '已成三省大一统' : `整合 ${res.integratedProvinces}/3 海省`}），掌握 ${res.techCount}/${DATA.TECHS.length} 项突破、建成「${getBldName('steam_boiler')}」并完工 4/4「${prof.wonderName}」，正式开启工业动力新纪元！`
      : `历经 ${res.daysSurvived} 天春秋更迭，铁器帝国发展至 ${res.peakPop} 位子民，以「${res.govName}」治国（${res.unified ? '已成三省大一统' : `整合 ${res.integratedProvinces}/3 行省`}），掌握 ${res.techCount}/${DATA.TECHS.length} 项突破、建成「${getBldName('steam_boiler')}」并完工 4/4「${prof.wonderName}」，正式开启工业蒸汽新纪元！`;

    document.getElementById('ceremonyStats').innerHTML = `
      <div><div class="text-stone-500">历时天数</div><div class="mono font-bold text-teal-800 mt-0.5">第 ${res.daysSurvived} 天</div></div>
      <div><div class="text-stone-500">峰值人口</div><div class="mono font-bold text-amber-800 mt-0.5">${res.peakPop} 人</div></div>
      <div><div class="text-stone-500">铁器突破</div><div class="mono font-bold text-stone-800 mt-0.5">${res.techCount} / ${DATA.TECHS.length}</div></div>
      <div><div class="text-stone-500">${prof.wonderName}</div><div class="mono font-bold text-slate-900 mt-0.5">${res.wonderStage} / 4 阶</div></div>
    `;

    const imprints = (res.imprints || []).map(id => SHARED.getEarlyImprintById(id)?.name || id);
    document.getElementById('ceremonyLegacy').innerHTML = `
      <div class="font-bold text-slate-900">${prof.isAquatic ? '传承至未来工业/动力时代的深海档案' : '传承至未来工业/蒸汽时代的帝国档案'} (starfire_era3_handoff)</div>
      <div class="text-stone-700">物种与政体：<strong>${res.speciesName}</strong>（${res.genusName} · ${res.habitatName} · ${res.govName}）</div>
      <div class="text-stone-700">奇观与版图：<strong>${prof.wonderName} ${res.wonderStage}/4</strong> · ${res.unified ? '👑 帝国大一统已成' : `已整合 ${res.integratedProvinces}/3 省`} · 动力 ${res.powerProdMW} MW</div>
      <div class="text-stone-700">史前印记：${imprints.length ? imprints.join('、') : '无额外印记'}</div>
    `;
    document.getElementById('ceremonyFeedback').textContent = '';

    modal.classList.remove('hidden');
    modal.classList.add('flex');
  }

  // =========================================================================
  // 12B. 16 项互动帝国抉择事件引擎（脉冲药丸 + 模态弹窗）
  // =========================================================================
  function pickEligibleEvent(forcedId) {
    if (forcedId && DATA.DILEMMA_EVENT_BY_ID && DATA.DILEMMA_EVENT_BY_ID[forcedId]) {
      return DATA.DILEMMA_EVENT_BY_ID[forcedId];
    }
    const pool = (DATA.DILEMMA_EVENTS || []).filter(ev => !ev.reqTech || !!state.techs[ev.reqTech]);
    if (!pool.length) return null;
    const recent = Array.isArray(state.eventHistory) ? state.eventHistory.slice(-4) : [];
    const fresh = pool.filter(ev => !recent.includes(ev.id));
    const list = fresh.length ? fresh : pool;
    return list[Math.floor(Math.random() * list.length)];
  }

  function triggerEvent(forcedId) {
    const ev = pickEligibleEvent(forcedId);
    if (!ev) return null;
    state.activeEvent = { id: ev.id, triggeredDay: state.totalDays };
    state.eventCooldown = 125 + Math.round(Math.random() * 45);
    const prof = getProfile();
    const view = DATA.getDilemmaEventDisplay(ev, prof);
    AudioFX.tap(640, 0.08, 'sine', 0.032);
    addLog(`⚡ 突发抉择「${view.title}」：点击画布顶栏脉冲按钮前往决断！`, 'milestone');
    showToast(`⚡ ${view.tag}：${view.title}`);
    refreshFastUI();
    return ev.id;
  }

  function closeEventModal() {
    const modal = document.getElementById('eventModal');
    if (!modal) return;
    modal.classList.add('hidden');
    modal.classList.remove('flex');
  }

  function openEventModal() {
    const modal = document.getElementById('eventModal');
    if (!modal || !state.activeEvent) return false;
    const ev = DATA.DILEMMA_EVENT_BY_ID && DATA.DILEMMA_EVENT_BY_ID[state.activeEvent.id];
    if (!ev) {
      state.activeEvent = null;
      refreshFastUI();
      return false;
    }
    const prof = getProfile();
    const view = DATA.getDilemmaEventDisplay(ev, prof);
    document.getElementById('eventModalTag').textContent = view.tag;
    document.getElementById('eventModalTitle').textContent = view.title;
    document.getElementById('eventModalDesc').textContent = view.desc;

    const wrap = document.getElementById('eventModalChoices');
    if (wrap) {
      wrap.innerHTML = '';
      view.choices.forEach((ch, idx) => {
        const affordable = !ch.cost || canAfford(ch.cost);
        const btn = document.createElement('button');
        btn.className = 'sf-event-option';
        btn.disabled = !affordable;
        const costTxt = ch.cost
          ? `<span class="text-xs mono ${affordable ? 'text-amber-900' : 'text-rose-700 font-bold'}">消耗：${Object.entries(ch.cost).map(([k, v]) => `${getResName(k)} ${fmt(v)}`).join(' · ')}</span>`
          : '<span class="text-xs mono text-teal-800">零消耗</span>';
        btn.innerHTML = `
          <div class="flex items-center justify-between gap-2">
            <span class="text-sm font-bold text-stone-900">${idx + 1}. ${ch.label}</span>
            ${costTxt}
          </div>
          <div class="text-xs text-stone-600 mt-1 leading-snug">${ch.hint}</div>
        `;
        btn.addEventListener('click', () => resolveEventChoice(idx));
        wrap.appendChild(btn);
      });
    }

    modal.classList.remove('hidden');
    modal.classList.add('flex');
    return true;
  }

  function resolveEventChoice(choiceIdx) {
    if (!state.activeEvent) return false;
    const ev = DATA.DILEMMA_EVENT_BY_ID && DATA.DILEMMA_EVENT_BY_ID[state.activeEvent.id];
    if (!ev) return false;
    const prof = getProfile();
    const view = DATA.getDilemmaEventDisplay(ev, prof);
    const ch = view.choices[choiceIdx];
    if (!ch) return false;

    if (ch.cost && !canAfford(ch.cost)) {
      showToast('当前物资不足，无法执行该抉择');
      return false;
    }
    if (ch.cost) spendCost(ch.cost);

    const fx = ch.effects || {};
    const notes = [];
    const scale = Math.min(2.4, 1 + Math.max(0, state.pop - 6) * 0.028);

    if (fx.res) {
      for (const [rk, rv] of Object.entries(fx.res)) {
        if (!isBaseResUnlocked(rk)) continue;
        const amt = Math.max(1, Math.round(rv * scale));
        addResource(rk, amt);
        notes.push(`${getResName(rk)} +${fmt(amt)}`);
      }
    }
    if (fx.crafts) {
      for (const [ck, cv] of Object.entries(fx.crafts)) {
        if (!isCraftUnlocked(ck)) continue;
        const amt = Math.max(1, Math.round(cv));
        addResource(ck, amt);
        notes.push(`${getResName(ck)} +${amt}`);
      }
    }
    if (fx.buffs) {
      const b = fx.buffs;
      if (b.festival) { state.festivalTimer = Math.max(state.festivalTimer, b.festival); notes.push(`盛典 ${b.festival}s`); }
      if (b.furnace) { state.furnaceBoostTimer = Math.max(state.furnaceBoostTimer, b.furnace); notes.push(`高炉提效 ${b.furnace}s`); }
      if (b.craft) { state.craftBoostTimer = Math.max(state.craftBoostTimer, b.craft); notes.push(`工坊提速 ${b.craft}s`); }
      if (b.mill) { state.millBoostTimer = Math.max(state.millBoostTimer, b.mill); notes.push(`轮机增效 ${b.mill}s`); }
      if (b.silo) { state.siloAirTimer = Math.max(state.siloAirTimer, b.silo); notes.push(`减损 ${b.silo}s`); }
      if (b.observe) { state.observeBoostTimer = Math.max(state.observeBoostTimer, b.observe); notes.push(`观测提速 ${b.observe}s`); }
      if (b.press) { state.pressBoostTimer = Math.max(state.pressBoostTimer, b.press); notes.push(`典籍提速 ${b.press}s`); }
      if (b.drill) { state.drillBoostTimer = Math.max(state.drillBoostTimer, b.drill); notes.push(`演武 +12% (${b.drill}s)`); }
      if (b.merc) { state.mercBoostTimer = Math.max(state.mercBoostTimer, b.merc); notes.push(`先锋 +24力 (${b.merc}s)`); }
    }
    if (fx.moraleDelta && fx.moraleSec) {
      state.eventMoraleDelta = fx.moraleDelta;
      state.eventMoraleTimer = Math.max(state.eventMoraleTimer || 0, fx.moraleSec);
      notes.push(`士气 ${fx.moraleDelta > 0 ? '+' : ''}${fx.moraleDelta}% (${fx.moraleSec}s)`);
    }
    if (fx.hstlAll) {
      for (const p of DATA.PROVINCES) {
        const st = state.provinces[p.id];
        if (st && st.status === 'independent') {
          st.hstl = Math.max(0, Math.min(100, (st.hstl || 0) + fx.hstlAll));
        }
      }
      notes.push(`独立省敌意 ${fx.hstlAll > 0 ? '+' : ''}${fx.hstlAll}`);
    }
    if (fx.unrestAll) {
      for (const p of DATA.PROVINCES) {
        const st = state.provinces[p.id];
        if (st && st.status === 'independent') {
          st.unrest = Math.max(0, Math.min(100, (st.unrest || 0) + fx.unrestAll));
        }
      }
      notes.push(`独立省动荡 +${fx.unrestAll}%`);
    }
    if (fx.popProgress && state.pop < getPopCap()) {
      state.popProgress = Math.min(0.99, (state.popProgress || 0) + fx.popProgress);
      notes.push(`人口进度 +${Math.round(fx.popProgress * 100)}%`);
    }

    if (!Array.isArray(state.eventHistory)) state.eventHistory = [];
    state.eventHistory.push(ev.id);
    if (state.eventHistory.length > 10) state.eventHistory.shift();
    state.activeEvent = null;
    state.eventCooldown = 125 + Math.round(Math.random() * 45);

    closeEventModal();
    AudioFX.chord();
    const summaryTxt = notes.length ? notes.join(' · ') : ch.hint;
    addLog(`⚡ 决断「${view.title}」→【${ch.label}】：${summaryTxt}`, 'milestone');
    showToast(`✓ ${ch.label}：${notes[0] || '已生效'}`);
    SCENE.spawnInteractiveHint('capital', `${ch.label}`, '#fde047');
    saveGame();
    renderAllPanels(true);
    return true;
  }

  // =========================================================================
  // 13. 模拟步进
  // =========================================================================
  function rollNextWeather() {
    const season = getSeason();
    const mods = getMods();
    const r = Math.random();
    if (season.id === 'winter') {
      state.weatherId = r < 0.40 ? 'snow' : (r < 0.76 ? 'cloudy' : 'sunny');
    } else if (season.id === 'summer') {
      const droughtP = Math.min(0.40, 0.13 + mods.droughtChanceBonus);
      state.weatherId = r < droughtP ? 'drought' : (r < droughtP + 0.45 ? 'sunny' : (r < 0.86 ? 'cloudy' : 'storm'));
    } else if (season.id === 'spring') {
      state.weatherId = r < 0.46 ? 'sunny' : (r < 0.74 ? 'rain' : (r < 0.92 ? 'cloudy' : 'storm'));
    } else {
      state.weatherId = r < 0.45 ? 'sunny' : (r < 0.75 ? 'cloudy' : (r < 0.92 ? 'rain' : 'storm'));
    }
  }

  function stepSimulation(dt) {
    if (paused || dt <= 0) return;
    const simDt = dt * speedMult;
    const mods = getMods();

    // 1. 平滑连续四季轮转、历法与天气（无生硬昼夜切黑）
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

    // 2. 临时 Buff 与冷却递减
    if (state.govCooldown > 0) state.govCooldown = Math.max(0, state.govCooldown - simDt);
    if (state.festivalTimer > 0) state.festivalTimer = Math.max(0, state.festivalTimer - simDt);
    if (state.festivalCooldown > 0) state.festivalCooldown = Math.max(0, state.festivalCooldown - simDt);
    if (state.furnaceBoostTimer > 0) state.furnaceBoostTimer = Math.max(0, state.furnaceBoostTimer - simDt);
    if (state.craftBoostTimer > 0) state.craftBoostTimer = Math.max(0, state.craftBoostTimer - simDt);
    if (state.millBoostTimer > 0) state.millBoostTimer = Math.max(0, state.millBoostTimer - simDt);
    if (state.siloAirTimer > 0) state.siloAirTimer = Math.max(0, state.siloAirTimer - simDt);
    if (state.observeBoostTimer > 0) state.observeBoostTimer = Math.max(0, state.observeBoostTimer - simDt);
    if (state.pressBoostTimer > 0) state.pressBoostTimer = Math.max(0, state.pressBoostTimer - simDt);
    if (state.drillBoostTimer > 0) state.drillBoostTimer = Math.max(0, state.drillBoostTimer - simDt);
    if (state.mercBoostTimer > 0) state.mercBoostTimer = Math.max(0, state.mercBoostTimer - simDt);
    if (state.warWearyTimer > 0) state.warWearyTimer = Math.max(0, state.warWearyTimer - simDt);
    if (state.eventMoraleTimer > 0) {
      state.eventMoraleTimer = Math.max(0, state.eventMoraleTimer - simDt);
      if (state.eventMoraleTimer <= 0) state.eventMoraleDelta = 0;
    }

    if (state.hotspotCooldowns && typeof state.hotspotCooldowns === 'object') {
      for (const k of Object.keys(state.hotspotCooldowns)) {
        const next = (state.hotspotCooldowns[k] || 0) - simDt;
        if (next <= 0) delete state.hotspotCooldowns[k];
        else state.hotspotCooldowns[k] = next;
      }
    }

    for (const p of DATA.PROVINCES) {
      const st = state.provinces[p.id];
      if (st && st.cooldown > 0) st.cooldown = Math.max(0, st.cooldown - simDt);
    }

    // 3. 结算资源与 4 工业品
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

    // 4. 人口自然增长（Evolve 节奏：18s/人，每次迁入消耗 12 口粮）
    const popCap = getPopCap();
    if (state.pop < popCap && (state.resources.food || 0) >= 12 && !rates.starving) {
      const medMult = (state.techs.field_medicine ? 1.15 : 1.0)
        * (state.techs.imperial_postal_relay ? 1.10 : 1.0)
        * (state.techs.arched_aqueduct ? 1.10 : 1.0)
        * (1 + (state.buildings.field_hospital || 0) * 0.08);
      const interval = 18.0 / (mods.popGrowthMult * medMult);
      state.popProgress += simDt / interval;
      if (state.popProgress >= 1) {
        state.popProgress = 0;
        addResource('food', -12);
        state.pop += 1;
        state.peakPop = Math.max(state.peakPop || 0, state.pop);
        syncPopIntegrity();
        addLog(`🌱 新子民迁入（现 ${state.pop}/${popCap} 人，消耗 12 ${getResName('food')}），自动编入「${getJobName(state.defaultJob)}」。`, 'info');
      }
    } else if (state.pop >= popCap) {
      state.popProgress = 0;
    }

    // 5. 敌袭预警与判定
    if (state.raid.phase === 'none') {
      if (state.techs.iron_infantry && state.pop >= 14) {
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
        addLog(`⚔ ${state.raid.name}已抵近防线！点击上方「集结迎敌」或由驻防军团击退！`, 'crisis');
      }
    } else if (state.raid.phase === 'active') {
      state.raid.remaining -= simDt;
      const def = computeArmyPower(false) + (state.raid.manualHits || 0);
      if (def >= state.raid.power && state.raid.remaining <= 10) finishRaid(true);
      else if (state.raid.remaining <= 0) finishRaid(def >= state.raid.power);
    }

    // 5B. 周期性帝国抉择事件（非阻断脉冲药丸）
    if (!state.activeEvent && (state.pop >= 4 || state.totalDays >= 3)) {
      state.eventCooldown = (Number.isFinite(Number(state.eventCooldown)) ? state.eventCooldown : 95) - simDt;
      if (state.eventCooldown <= 0) {
        triggerEvent();
      }
    }

    // 6. 自动建造队列
    processQueue(simDt);
  }

  // =========================================================================
  // 14. 存档编码 / 解码 / 跨时代检测（era2 -> era1 -> era0）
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
    state.origin = normalizeIronOrigin(raw.origin) || base.origin;
    state.resources = Object.assign(base.resources, raw.resources || {});
    state.crafts = Object.assign(base.crafts, raw.crafts || {});
    state.buildings = Object.assign(createZeroBuildings(), raw.buildings || {});
    state.jobs = Object.assign(createZeroJobs(), raw.jobs || {});
    state.techs = Object.assign({}, raw.techs || {});
    state.doctrines = Object.assign({ school_fork: null, empire_fork: null }, raw.doctrines || {});
    state.furnace = Object.assign(createDefaultFurnace(), raw.furnace || {});
    state.power = Object.assign(createDefaultPower(), raw.power || {});
    state.power.enabled = Object.assign({ mines: true, cement: true, craft: true, academy: true }, (raw.power && raw.power.enabled) || {});
    state.tradeRoutes = Object.assign(createZeroTradeRoutes(), raw.tradeRoutes || {});
    state.hotspotCooldowns = (raw.hotspotCooldowns && typeof raw.hotspotCooldowns === 'object') ? Object.assign({}, raw.hotspotCooldowns) : {};
    state.craftBoostTimer = Math.max(0, Number(raw.craftBoostTimer) || 0);
    state.eventMoraleDelta = Number.isFinite(Number(raw.eventMoraleDelta)) ? Number(raw.eventMoraleDelta) : 0;
    state.eventMoraleTimer = Math.max(0, Number(raw.eventMoraleTimer) || 0);
    state.seasonProgress = Number.isFinite(Number(raw.seasonProgress))
      ? (((Number(raw.seasonProgress) % 4) + 4) % 4)
      : ((((state.totalDays || 1) / DATA.DAYS_PER_SEASON) % 4 + 4) % 4);
    state.activeEvent = (raw.activeEvent && raw.activeEvent.id && DATA.DILEMMA_EVENT_BY_ID && DATA.DILEMMA_EVENT_BY_ID[raw.activeEvent.id])
      ? { id: raw.activeEvent.id, triggeredDay: raw.activeEvent.triggeredDay || state.totalDays }
      : null;
    state.eventCooldown = Number.isFinite(Number(raw.eventCooldown)) ? Math.max(15, Number(raw.eventCooldown)) : 95;
    state.eventHistory = Array.isArray(raw.eventHistory) ? raw.eventHistory.slice(-10) : [];
    const freshProv = createFreshProvinces();
    if (raw.provinces && typeof raw.provinces === 'object') {
      for (const p of DATA.PROVINCES) {
        if (raw.provinces[p.id]) freshProv[p.id] = Object.assign(freshProv[p.id], raw.provinces[p.id]);
      }
    }
    state.provinces = freshProv;
    state.unified = !!raw.unified;
    state.wonderStage = Number.isFinite(Number(raw.wonderStage))
      ? Math.max(0, Math.min(DATA.WONDER_STAGES.length, Math.floor(Number(raw.wonderStage))))
      : 0;
    if (!DATA.GOV_BY_ID[state.gov]) state.gov = 'city_confederacy';
    if (!Array.isArray(state.queue)) state.queue = [];
    if (!Array.isArray(state.logs) || !state.logs.length) state.logs = base.logs;
    if (!state.raid || typeof state.raid !== 'object') state.raid = base.raid;
    cachedOriginSig = '';
    syncFurnaceSlots();
    syncPowerSlots();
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
        addLog(`⏱ 已按真实时间结算离线 ${Math.round(offlineSec)} 秒帝国产出。`, 'info');
      }
      return true;
    } catch (_) {
      return false;
    }
  }

  function detectPriorOrigin() {
    // 1. 优先读取青铜时代收官交接 handoff
    try {
      const s2 = localStorage.getItem(ERA2_HANDOFF_KEY);
      if (s2) {
        const norm = normalizeIronOrigin(JSON.parse(s2), 'era2_handoff');
        if (norm) return norm;
      }
    } catch (_) {}
    // 2. 其次读取青铜时代存档
    try {
      const s2Save = localStorage.getItem(ERA2_SAVE_KEY);
      if (s2Save) {
        const parsed = decodeJsonBase64(s2Save);
        const norm = normalizeIronOrigin(parsed && (parsed.era2Result || parsed.origin), 'era2_save');
        if (norm) {
          if (parsed && Number.isFinite(Number(parsed.wonderStage))) norm.era2WonderStage = Number(parsed.wonderStage);
          return norm;
        }
      }
    } catch (_) {}
    // 3. 回退石器时代 handoff / 存档
    try {
      const s1 = localStorage.getItem(ERA1_HANDOFF_KEY);
      if (s1) {
        const norm = normalizeIronOrigin(JSON.parse(s1), 'era1_handoff');
        if (norm) return norm;
      }
    } catch (_) {}
    try {
      const s1Save = localStorage.getItem(ERA1_SAVE_KEY);
      if (s1Save) {
        const parsed = decodeJsonBase64(s1Save);
        const norm = normalizeIronOrigin(parsed && (parsed.era1Result || parsed.origin), 'era1_save');
        if (norm) {
          if (parsed && Number.isFinite(Number(parsed.wonderStage))) norm.era1WonderStage = Number(parsed.wonderStage);
          return norm;
        }
      }
    } catch (_) {}
    // 4. 回退史前时代 handoff / 存档
    try {
      const s0 = localStorage.getItem(ERA0_HANDOFF_KEY);
      if (s0) {
        const norm = normalizeIronOrigin(JSON.parse(s0), 'era0_handoff');
        if (norm) return norm;
      }
    } catch (_) {}
    try {
      const s0Save = localStorage.getItem(ERA0_SAVE_KEY);
      if (s0Save) {
        const norm = normalizeIronOrigin(decodeJsonBase64(s0Save), 'era0_save');
        if (norm) return norm;
      }
    } catch (_) {}
    return null;
  }

  // =========================================================================
  // 15. 持久 DOM 渲染（零 100ms 控件破坏，全部交互丝滑响应）
  // =========================================================================
  function getSettlementTier() {
    const isAq = getProfile().isAquatic;
    if (state.era3Completed || state.techs.dawn_of_steam) return isAq ? '工业动力深海帝国' : '蒸汽黎明钢铁帝国';
    if (state.unified) return isAq ? '大一统深海帝国' : '大一统钢铁帝国';
    if (state.techs.lighthouse_blueprint || (state.wonderStage || 0) >= 1) return isAq ? '钢骨穹顶强海国' : '钢铁巨构大帝国';
    if (state.techs.imperial_academy) return isAq ? '深海博物强国' : '学院精钢强国';
    if (state.techs.blast_furnace_tech) return isAq ? '裂谷高炉海国' : '鼓风高炉强邦';
    return isAq ? '黑铁初淬海国' : '黑铁初锻领邦';
  }

  function computeEraProgressPct() {
    const done = DATA.TECHS.filter(t => state.techs[t.id]).length;
    const wonderDone = Math.min(DATA.WONDER_STAGES.length, state.wonderStage || 0);
    const boilerBonus = (state.buildings.steam_boiler || 0) > 0 ? 1 : 0;
    const unifyBonus = state.unified ? 1 : 0;
    const total = DATA.TECHS.length + DATA.WONDER_STAGES.length + 2;
    return Math.min(100, Math.round(((done + wonderDone + boilerBonus + unifyBonus) / total) * 100));
  }

  function getNextGoalHint() {
    const prof = getProfile();
    const civicTabName = prof.isAquatic ? '海政与海省' : '帝政与行省';
    if (state.era3Completed) return prof.isAquatic ? '铁器时代已圆满达成！可导出工业传承档案或继续壮大海国。' : '铁器时代已圆满达成！可导出蒸汽工业传承档案或继续壮大帝国。';
    if (state.techs.provincial_governor && state.gov === 'city_confederacy') {
      return `下一步：前往「${civicTabName}」确立正式政体，消除松散协作损耗`;
    }
    const pendingFork = getUnpickedUnlockedDoctrineFork();
    if (pendingFork) {
      const fv = DATA.getDoctrineForkDisplay(pendingFork, prof);
      return `🧭 「${fv.title}」已解锁！前往「${civicTabName}」二选一确立永久国策`;
    }
    if (!state.unified && getIntegratedProvinceCount() >= DATA.PROVINCES.length) {
      return `👑 三省全部整合完毕！前往「${civicTabName}」点击「宣告大一统」！`;
    }
    const finale = DATA.TECH_BY_ID.dawn_of_steam;
    if (finale && areTechPrereqsMet(finale) && !state.techs.dawn_of_steam) {
      if ((state.buildings.steam_boiler || 0) < 1) {
        return `收官前提：建造首座「${getBldName('steam_boiler')}」（并完工 4/4「${prof.wonderName}」）`;
      }
      if ((state.wonderStage || 0) < 4) {
        return `收官前提：推进奇观「${prof.wonderName}」至 4/4 阶（现 ${state.wonderStage || 0}/4）`;
      }
      return `最后一步：研究「${getTechView(finale).name}」开启新纪元！`;
    }
    if (state.techs.lighthouse_blueprint && (state.wonderStage || 0) < 4 && !DATA.TECHS.some(t => t.id !== 'dawn_of_steam' && isTechAvailable(t))) {
      return `推进奇观「${prof.wonderName}」施工（${state.wonderStage || 0}/4 阶）`;
    }
    const nextTech = DATA.TECHS.find(t => isTechAvailable(t));
    if (nextTech) {
      const tv = getTechView(nextTech);
      return `下一步：研究「${tv.name}」— ${tv.effectTag}`;
    }
    return prof.isAquatic
      ? `平衡双轴热泉高炉与潮汐动力网格，整合三海省大一统并筹建奇观与${getBldName('steam_boiler')}`
      : `平衡双轴高炉与机械动力网格，整合三省大一统并筹建奇观与${getBldName('steam_boiler')}`;
  }

  function setHoverBox(info, ptrX, ptrY) {
    const titleEl = document.getElementById('hoverTitle');
    const tagEl = document.getElementById('hoverTag');
    const descEl = document.getElementById('hoverDesc');
    const metaEl = document.getElementById('hoverMeta');
    const tip = window.STARFIRE_TOOLTIP;
    if (!info) {
      if (titleEl) {
        titleEl.textContent = getProfile().isAquatic ? '海国指南' : '帝国指南';
        tagEl.textContent = getSettlementTier();
        descEl.textContent = getNextGoalHint();
        metaEl.textContent = '移入卡片或场景热点，光标旁弹出完整详卡';
      }
      if (tip && typeof tip.hide === 'function') tip.hide();
      return;
    }
    if (titleEl) {
      titleEl.textContent = info.title || '说明';
      tagEl.textContent = info.tag || '详情';
      descEl.textContent = info.desc || info.effect || '';
      metaEl.textContent = info.extra || info.meta || '';
    }
    if (tip && typeof tip.show === 'function') {
      tip.show({
        title: info.title || '',
        tag: info.tag || '',
        desc: info.desc || '',
        effect: info.effect || '',
        lines: info.lines,
        costHtml: info.costHtml || '',
        extra: info.extra || info.meta || ''
      }, ptrX, ptrY);
    }
  }

  function bindHover(el, key, infoFn) {
    if (!el) return;
    el.addEventListener('mouseenter', (e) => {
      hoveredKey = key;
      hoveredFn = infoFn;
      const x = e && typeof e.clientX === 'number' ? e.clientX : undefined;
      const y = e && typeof e.clientY === 'number' ? e.clientY : undefined;
      setHoverBox(infoFn(), x, y);
    });
    el.addEventListener('mouseleave', () => {
      if (hoveredKey === key) {
        hoveredKey = null;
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
        row.className = 'rounded-md bg-white/90 border border-stone-300 px-2 py-1 shadow-2xs transition';
        row.innerHTML = `
          <div class="flex items-center justify-between text-[11px] leading-tight">
            <span class="font-bold ${r.textCls}">${getResName(r.id)}</span>
            <span class="mono text-[10.5px] font-semibold text-stone-800" data-val>0 / 400</span>
          </div>
          <div class="flex items-center justify-between gap-2 mt-0.5">
            <div class="flex-1 h-1.5 bg-stone-200 rounded-full overflow-hidden">
              <div class="h-full ${r.barCls} transition-all duration-150" data-bar style="width:0%"></div>
            </div>
            <span class="mono text-[10px] text-stone-600 shrink-0" data-rate>0/s</span>
          </div>
        `;
        bindHover(row, 'res:' + r.id, () => {
          const cap = getResourceCap(r.id);
          const rates = lastRates || computeRates();
          const rate = rates.net[r.id] || 0;
          let extra = getProfile().resDescs[r.id] || r.desc;
          if (r.id === 'food') {
            extra = `产出 +${fmt(rates.prod.food)}/s · 口粮 -${fmt(rates.foodConsume)}/s · 腐败 -${fmt(rates.foodSpoil)}/s`;
          } else if (r.id === 'gold') {
            extra = `税收 +${fmt(rates.taxIncome)}/s · 商路净额 ${fmtRate(rates.tradeNetGold)} · 库存 ${fmt(state.resources.gold)}/${fmt(cap)}`;
          } else if (r.id === 'iron_ore') {
            const fm = rates.furnace ? rates.furnace.furnaceIronMult : 1;
            extra = `产出 +${fmt(rates.prod.iron_ore)}/s（高炉铁矿增幅 ×${fm.toFixed(2)}）· 消耗 -${fmt(rates.drain.iron_ore)}/s`;
          }
          return {
            title: getResName(r.id),
            tag: '基础资源',
            desc: extra,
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
      refs.rate.className = `mono text-[10px] shrink-0 ${net < -0.01 ? 'text-rose-700 font-bold' : (net > 0.01 ? 'text-teal-800 font-semibold' : 'text-stone-500')}`;
      refs.row.classList.toggle('cap-near', pct >= 95);
    }
  }

  // ----- 左侧 4 工业/精炼成品 -----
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
        row.className = 'rounded-md bg-slate-100/85 border border-slate-300/90 px-2 py-1 flex items-center justify-between gap-1.5 shadow-2xs';
        row.innerHTML = `
          <div class="min-w-0">
            <div class="text-[11px] font-bold ${c.textCls} leading-tight">${getResName(c.id)}</div>
            <div class="mono text-[10px] text-stone-600"><span data-val>0</span> <span class="text-teal-800 font-semibold" data-rate></span></div>
          </div>
          <div class="flex items-center gap-1 shrink-0">
            <button data-craft1 class="px-1.5 py-0.5 rounded bg-slate-800 hover:bg-slate-900 text-white text-[10px] font-bold mono transition disabled:opacity-40">+1</button>
            <button data-craft5 class="px-1.5 py-0.5 rounded bg-white hover:bg-slate-200 border border-slate-400 text-slate-900 text-[10px] font-bold mono transition disabled:opacity-40">+5</button>
          </div>
        `;
        const b1 = row.querySelector('[data-craft1]');
        const b5 = row.querySelector('[data-craft5]');
        b1.addEventListener('click', () => craftManual(c.id, 1));
        b5.addEventListener('click', () => craftManual(c.id, 5));
        bindHover(row, 'craft:' + c.id, () => ({
          title: getResName(c.id),
          tag: c.id === 'steel' ? '高炉精炼主产（无上限）' : '工业/精炼成品（无上限）',
          desc: getCraftDesc(c.id),
          meta: '手动配方：' + Object.entries(c.recipe).map(([rk, rv]) => `${getResName(rk)} ${rv}`).join(' + ')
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

  // ----- 四阶铁器奇观面板 -----
  let wonderActionRefs = null;
  function renderWonderPanel(force = false) {
    if (force) sig.wonder = '';
    const sec = document.getElementById('wonderSection');
    if (!sec) return;
    const unlocked = !!state.techs.lighthouse_blueprint;
    sec.classList.toggle('hidden', !unlocked);
    if (!unlocked) return;

    const prof = getProfile();
    const ws = state.wonderStage || 0;
    const hasRebar = !!state.techs.iron_rebar;
    const hasDome = !!state.techs.steel_dome_craft;
    const curSig = `${originSig(state.origin)}|${ws}|rb${hasRebar ? 1 : 0}|dm${hasDome ? 1 : 0}`;

    if (curSig !== sig.wonder) {
      sig.wonder = curSig;
      wonderActionRefs = null;

      const titleEl = document.getElementById('wonderTitle');
      const badgeEl = document.getElementById('wonderStageBadge');
      const discEl = document.getElementById('wonderDiscountBadge');
      const stepsBar = document.getElementById('wonderStepsBar');
      const bonusBox = document.getElementById('wonderActiveBonuses');
      const actionSlot = document.getElementById('wonderActionSlot');

      if (titleEl) titleEl.textContent = `🏛 四阶铁器奇观 · ${prof.wonderName}`;
      if (badgeEl) {
        badgeEl.textContent = ws >= 4 ? '✨ 4 / 4 已落成' : `阶段 ${ws} / 4`;
        badgeEl.className = ws >= 4
          ? 'text-[10px] mono px-1.5 py-0.2 rounded-full bg-emerald-700 text-amber-50 font-bold'
          : 'text-[10px] mono px-1.5 py-0.2 rounded-full bg-slate-800 text-amber-50 font-bold';
      }
      if (discEl) {
        const tags = [];
        if (hasRebar) tags.push('水泥 -10%');
        if (hasDome) tags.push('穹顶工艺 -12%');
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
              <span class="shrink-0">${done ? '✓' : (isCur ? '施工中' : '待建')}</span>
            </div>
          `;
          bindHover(cell, 'wonder_step:' + idx, () => ({
            title: `${prof.wonderName} · 第 ${idx + 1} 阶「${sv.name}」`,
            tag: done ? '已完工' : (isCur ? '当前施工阶段' : '后续阶段'),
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
          bonusBox.textContent = `已生效永久加成：${fx.join(' ｜ ')}`;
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
              <span class="text-xs font-bold text-slate-900">推进施工 · 第 ${ws + 1}/4 阶「${sv.name}」</span>
              <span class="text-[11px] px-1.5 py-0.2 rounded bg-amber-100 border border-amber-300 text-amber-900 font-semibold">${sv.rewardTag.replace(/^永久：/, '')}</span>
            </div>
            <div class="text-[11px] mono mt-1 pt-1 border-t border-stone-200/80 leading-tight" data-cost></div>
            <div class="evolve-btn-fill" data-fill style="width:0%"></div>
          `;
          btn.addEventListener('click', () => buildWonderStage());
          bindHover(btn, 'wonder_build:' + ws, () => {
            const c = getWonderStageCost(ws);
            return {
              title: `${prof.wonderName} · 第 ${ws + 1} 阶「${sv.name}」`,
              tag: '四阶铁器奇观',
              desc: sv.desc,
              effect: sv.rewardTag,
              costHtml: formatCostInline(c),
              extra: getCostEtaText(c)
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
          const finaleName = getTechView(DATA.TECH_BY_ID.dawn_of_steam).name;
          const doneDiv = document.createElement('div');
          doneDiv.className = 'rounded-md bg-teal-50 border border-teal-400 px-2.5 py-1.5 text-xs text-teal-950 font-semibold flex items-center justify-between gap-2';
          doneDiv.innerHTML = `<span>✨ 「${prof.wonderName}」四阶全部落成！</span><span class="mono text-[11px] text-teal-800 shrink-0">${state.techs.dawn_of_steam ? '纪元圆满' : `可研究「${finaleName}」`}</span>`;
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

  // ----- TAB 1: 帝国建设（奇观 + 可研究突破 + 18 座建筑） -----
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
    const driftStrip = document.getElementById('confedAlertStrip');
    const driftText = document.getElementById('confedAlertText');
    const pen = computeConfederacyDrift();
    if (driftStrip && driftText) {
      const showWarn = state.gov === 'city_confederacy' && (pen > 0 || state.techs.provincial_governor);
      driftStrip.classList.toggle('hidden', !showWarn);
      if (showWarn) {
        const govTechName = getTechView(DATA.TECH_BY_ID.provincial_governor).name;
        const civicTabName = prof.isAquatic ? '海政与海省' : '帝政与行省';
        driftText.textContent = state.techs.provincial_governor
          ? `⚠ 当前仍为「${getGovView('city_confederacy').name}」${pen > 0 ? `（协作损耗 -${(pen * 100).toFixed(1)}%）` : ''}，快前往「${civicTabName}」确立政体！`
          : `⚠ 人口超 16，松散联盟协作损耗 -${(pen * 100).toFixed(1)}%！请研究「${govTechName}」改制。`;
      }
    }

    const docStrip = document.getElementById('doctrineAlertStrip');
    const docText = document.getElementById('doctrineAlertText');
    if (docStrip && docText) {
      const pendingFork = getUnpickedUnlockedDoctrineFork();
      docStrip.classList.toggle('hidden', !pendingFork);
      if (pendingFork) {
        const fv = DATA.getDoctrineForkDisplay(pendingFork, prof);
        docText.textContent = `🧭 新国策分岔「${fv.title}」已开启，二选一永久确立！`;
      }
    }

    const qtSec = document.getElementById('quickTechSection');
    const qtGrid = document.getElementById('gridQuickTechs');
    const bGrid = document.getElementById('gridBuildings');
    if (!qtGrid || !bGrid) return;

    const qtHintEl = document.getElementById('quickTechHint');
    if (qtHintEl) {
      qtHintEl.textContent = `共 ${DATA.TECHS.length} 项四幕突破 · 悬停看详情`;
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
        btn.innerHTML = `
          <div>
            <div class="flex items-center justify-between gap-1.5">
              <span class="text-xs font-bold text-slate-900 truncate">${tv.name}</span>
              <span class="text-[11px] px-1.5 py-0.2 rounded ${t.id === 'dawn_of_steam' ? 'bg-slate-800 text-amber-50' : 'bg-amber-100 border border-amber-300 text-amber-900'} font-semibold shrink-0">${t.id === 'dawn_of_steam' ? '收官' : `第${t.tier}幕`}</span>
            </div>
            ${(t.requiresSteamBoiler || t.requiresWonderStage) ? `<div class="text-[11px] mono mt-0.5 ${extraOk ? 'text-teal-800 font-semibold' : 'text-rose-700 font-semibold'}" data-extrareq></div>` : ''}
          </div>
          <div class="text-[11px] mono mt-1 pt-1 border-t border-stone-200/80 leading-tight" data-cost></div>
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
            tag: `第 ${t.tier} 幕科技`,
            desc: tv.desc,
            effect: tv.effectTag,
            costHtml: formatCostInline(c),
            extra: (ex ? `前提：${ex} ｜ ` : '') + getCostEtaText(c)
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
            <span class="text-xs font-bold text-stone-900 truncate">${getBldName(b.id)}</span>
            <span class="mono text-[11px] font-bold px-1.5 py-0.2 rounded bg-slate-100 border border-slate-300 text-slate-900 shrink-0" data-lvl>0</span>
          </div>
          <div class="text-[11px] mono mt-1 pt-1 border-t border-stone-200/80 leading-tight" data-cost></div>
          <div class="evolve-btn-fill" data-fill style="width:0%"></div>
        `;
        btn.addEventListener('click', (e) => {
          if (e.shiftKey || queueMode) enqueueItem('building', b.id);
          else buildStructure(b.id, false);
        });
        bindHover(btn, 'bld:' + b.id, () => {
          const bundle = getBulkBuildingCost(b.id, bulkMult);
          return {
            title: `${getBldName(b.id)} (现有 ${state.buildings[b.id] || 0})`,
            tag: prof.zoneNames[b.zone] || (prof.isAquatic ? '深海建筑' : '帝国建筑'),
            desc: getBldDesc(b.id),
            effect: getBldShortFx(b.id),
            costHtml: formatCostInline(bundle.cost),
            extra: `建 ${bundle.count} 座：${getCostEtaText(bundle.cost)}`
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

  // ----- TAB 2: 双轴高炉 + 机械动力网格 + 10 岗位（100% 持久 DOM） -----
  const powerModEls = {};
  const jobEls = {};
  function renderIndustryPanel(force = false) {
    if (force) {
      sig.powerMods = '';
      sig.jobs = '';
      sig.artisanFocus = '';
    }
    const prof = getProfile();
    const rates = lastRates || computeRates();
    const fs = rates.furnace;
    const pwr = rates.power;
    const fur = syncFurnaceSlots();

    // --- 1. 双轴高炉分配器 ---
    const bfTotal = state.buildings.blast_furnace || 0;
    const furTitle = document.getElementById('furnaceTitle');
    if (furTitle) furTitle.textContent = prof.isAquatic ? '⚙ 双轴热泉高炉分配器' : '⚙ 双轴鼓风高炉分配器';
    const furSlotBadge = document.getElementById('furnaceSlotBadge');
    if (furSlotBadge) furSlotBadge.textContent = `${bfTotal} 座高炉`;
    const furStatusBadge = document.getElementById('furnaceStatusBadge');
    if (furStatusBadge) {
      furStatusBadge.textContent = bfTotal > 0
        ? `${getResName('iron_ore')} ×${fs.furnaceIronMult.toFixed(2)} · ${getResName('steel')} ${fmtRate(rates.crafts.steel || 0)}`
        : '未建高炉';
    }
    const furLock = document.getElementById('furnaceLockedNotice');
    const furBody = document.getElementById('furnaceControlBody');
    if (furLock) {
      furLock.classList.toggle('hidden', bfTotal > 0);
      if (bfTotal <= 0) {
        furLock.textContent = `研究「${getTechView(DATA.TECH_BY_ID.blast_furnace_tech).name}」并建造「${getBldName('blast_furnace')}」，开启双轴分配器。`;
      }
    }
    if (furBody) furBody.classList.toggle('hidden', bfTotal <= 0);

    if (bfTotal > 0) {
      const thBanner = document.getElementById('furnaceThrottleBanner');
      if (thBanner) {
        const showTh = fs.fuelThrottled || fs.steelOreThrottled;
        thBanner.classList.toggle('hidden', !showTh);
        if (showTh) {
          thBanner.textContent = fs.fuelThrottled
            ? `⚠ 燃料不足：优先保障${getResName('iron_ore')}增幅 (${fs.activeIronSlots}/${fur.ironModeSlots})，节流${getResName('steel')} (${fs.activeSteelSlots}/${fur.steelModeSlots})`
            : `⚠ ${getResName('iron_ore')}/${getResName('coal')}原料不足：${getResName('steel')}按料节流 (${fs.activeSteelSlots}/${fur.steelModeSlots})`;
        }
      }

      document.getElementById('furnaceFuelSumBadge').textContent = `${fur.woodSlots + fur.coalSlots}/${bfTotal} 炉 (有效 ${fs.activeFueledSlots})`;
      document.getElementById('furnaceOutSumBadge').textContent = `${fur.ironModeSlots + fur.steelModeSlots}/${bfTotal} 炉`;

      document.getElementById('lblFuelWood').textContent = `${getResName('lumber')}供能`;
      document.getElementById('furnaceWoodDesc').textContent = `耗 ${fs.woodBurnPerSlot.toFixed(2)}/s`;
      document.getElementById('furnaceWoodCount').textContent = String(fur.woodSlots);
      document.getElementById('btnFurnaceWoodDec').disabled = fur.woodSlots <= 0;
      document.getElementById('btnFurnaceWoodInc').disabled = fur.woodSlots >= bfTotal;

      const coalPct = state.techs.hot_blast_stove ? 12 : 8;
      document.getElementById('lblFuelCoal').textContent = `${getResName('coal')}供能`;
      document.getElementById('furnaceCoalDesc').textContent = `耗 ${fs.coalBurnPerSlot.toFixed(2)}/s · +${coalPct}%`;
      document.getElementById('furnaceCoalCount').textContent = String(fur.coalSlots);
      document.getElementById('btnFurnaceCoalDec').disabled = fur.coalSlots <= 0;
      document.getElementById('btnFurnaceCoalInc').disabled = !isBaseResUnlocked('coal') || fur.coalSlots >= bfTotal;

      document.getElementById('lblModeIron').textContent = `${getResName('iron_ore')}增幅`;
      document.getElementById('furnaceIronDesc').textContent = `+${Math.round(fs.perIronBoost * fs.coalEffMult * 100)}%/炉 (总 ×${fs.furnaceIronMult.toFixed(2)})`;
      document.getElementById('furnaceIronCount').textContent = String(fur.ironModeSlots);
      document.getElementById('btnFurnaceIronDec').disabled = fur.ironModeSlots <= 0;
      document.getElementById('btnFurnaceIronInc').disabled = fur.ironModeSlots >= bfTotal;

      const steelUnlocked = isCraftUnlocked('steel');
      document.getElementById('lblModeSteel').textContent = `${getResName('steel')}冶炼`;
      document.getElementById('furnaceSteelDesc').textContent = steelUnlocked
        ? `产 ${(fs.steelPerSlot || 1).toFixed(2)}/炉/s`
        : `待解锁「${getTechView(DATA.TECH_BY_ID.steel_carburizing).name}」`;
      document.getElementById('furnaceSteelCount').textContent = String(fur.steelModeSlots);
      document.getElementById('btnFurnaceSteelDec').disabled = fur.steelModeSlots <= 0;
      document.getElementById('btnFurnaceSteelInc').disabled = !steelUnlocked || fur.steelModeSlots >= bfTotal;

      document.getElementById('furnaceLiveSummary').textContent =
        `炉效 ×${fs.coalEffMult.toFixed(2)} · 炉工 ${state.jobs.furnace_op || 0} (+${Math.round((fs.opBonusPct || 0) * 100)}%) · 运行 ${fs.activeIronSlots}铁/${fs.activeSteelSlots}钢`;
      document.getElementById('btnFurnacePresetSteel').disabled = !steelUnlocked;
      document.getElementById('btnFurnacePresetBal').disabled = !steelUnlocked;
    }

    // --- 2. 机械动力网格 ---
    const pwrTitle = document.getElementById('powerGridTitle');
    if (pwrTitle) pwrTitle.textContent = prof.isAquatic ? '⚡ 潮汐机械动力网格' : '⚡ 机械动力网格';
    const pwrBal = document.getElementById('powerBalanceBadge');
    if (pwrBal) {
      pwrBal.textContent = `${pwr.powerUsed} / ${pwr.powerProd} MW`;
      pwrBal.className = pwr.powerDemand > pwr.powerProd
        ? 'text-[11px] mono px-2 py-0.2 rounded-full bg-amber-600 text-white font-bold'
        : 'text-[11px] mono px-2 py-0.2 rounded-full bg-sky-700 text-white font-bold';
    }
    const pwrBoiler = document.getElementById('powerBoilerBadge');
    if (pwrBoiler) {
      const parts = [];
      if (pwr.boilers > 0) parts.push(`${getBldName('steam_boiler')} +${pwr.activeBoilers * pwr.mwPerBoiler} MW`);
      if (pwr.wonderMW > 0) parts.push(`奇观 +${pwr.wonderMW} MW`);
      pwrBoiler.textContent = parts.length ? parts.join(' · ') : `余量 ${pwr.powerFree} MW`;
    }
    const pwrLock = document.getElementById('powerLockedNotice');
    const pwrBody = document.getElementById('powerControlBody');
    if (pwrLock) {
      pwrLock.classList.toggle('hidden', pwr.gridUnlocked);
      if (!pwr.gridUnlocked) {
        pwrLock.textContent = `研究「${getTechView(DATA.TECH_BY_ID.waterwheel_drive).name}」并建造「${getBldName('watermill_estate')}」后开启。`;
      }
    }
    if (pwrBody) pwrBody.classList.toggle('hidden', !pwr.gridUnlocked);

    if (pwr.gridUnlocked) {
      const gearMult = state.techs.mechanical_gears ? 1.25 : 1.0;
      document.getElementById('lblMillSwitcher').textContent = `${getBldName('watermill_estate')} (${pwr.mills} 座)`;
      document.getElementById('millGrindInfo').textContent =
        `${prof.isAquatic ? '加工' : '磨粮'} ${pwr.millGrindSlots} 座 (+${Math.round(pwr.millGrindSlots * 5 * gearMult)}%)`;
      document.getElementById('millPowerCount').textContent = `${pwr.millPowerSlots}/${pwr.mills} 动力`;
      document.getElementById('millPowerInfo').textContent = `+${pwr.millPowerSlots * 2} MW`;
      document.getElementById('btnMillPowerDec').disabled = pwr.millPowerSlots <= 0;
      document.getElementById('btnMillPowerInc').disabled = pwr.millPowerSlots >= pwr.mills;
      document.getElementById('powerEfficiencyNote').textContent =
        pwr.boostScale > 1.01 ? `传动 ×${pwr.boostScale.toFixed(2)}` : '标准传动';

      const pmGrid = document.getElementById('powerModulesGrid');
      const pmSig = originSig(state.origin);
      if (pmGrid && pmSig !== sig.powerMods) {
        sig.powerMods = pmSig;
        pmGrid.innerHTML = '';
        DATA.POWER_MODULES.forEach((pm, idx) => {
          const pv = getPowerModView(pm.id);
          const btn = document.createElement('button');
          btn.className = 'power-module-btn sf-compact-card';
          btn.dataset.powerMod = pm.id;
          btn.innerHTML = `
            <div class="flex items-center justify-between gap-1.5">
              <span class="text-xs font-bold text-slate-900 truncate">${idx + 1}. ${pv.name}</span>
              <span data-status class="text-[11px] mono px-1.5 py-0.2 rounded font-bold shrink-0">开启</span>
            </div>
            <div class="flex items-center justify-between gap-1 mt-1">
              <span data-fx class="text-[11px] text-stone-600 truncate"></span>
              <span data-mw class="mono text-[11px] font-bold text-sky-800 shrink-0">${pm.mw} MW</span>
            </div>
          `;
          btn.addEventListener('click', () => togglePowerModule(pm.id));
          bindHover(btn, 'pwrmod:' + pm.id, () => {
            const pNow = computePowerState();
            const need = (pNow.moduleMW && pNow.moduleMW[pm.id]) || pm.mw;
            const en = !!state.power.enabled[pm.id];
            const act = !!pNow.active[pm.id];
            const stLbl = !en ? '已手动关闭' : (act ? '⚡ 满额通电运转中' : '⚠ 动力不足已降级');
            return {
              title: `${idx + 1}. ${pv.name}`,
              tag: `优先级 ${idx + 1} · ${need} MW`,
              desc: pv.effect,
              effect: `当前状态：${stLbl}`,
              extra: '点击切换开关；动力不足时将按 4→1 逆序自动降级'
            };
          });
          pmGrid.appendChild(btn);
          powerModEls[pm.id] = {
            btn,
            statusEl: btn.querySelector('[data-status]'),
            fxEl: btn.querySelector('[data-fx]'),
            mwEl: btn.querySelector('[data-mw]')
          };
        });
      }

      const obsPowCap = state.techs.grand_astrolabe ? 1200 : 950;
      for (const pm of DATA.POWER_MODULES) {
        const refs = powerModEls[pm.id];
        if (!refs) continue;
        const en = !!state.power.enabled[pm.id];
        const act = !!pwr.active[pm.id];
        const brn = !!pwr.brownout[pm.id];
        refs.btn.classList.toggle('is-powered', act);
        refs.btn.classList.toggle('is-brownout', brn);
        refs.btn.classList.toggle('is-off', !en);
        if (refs.mwEl) {
          refs.mwEl.textContent = `${(pwr.moduleMW && pwr.moduleMW[pm.id]) || pm.mw} MW`;
        }
        if (!en) {
          refs.statusEl.textContent = '已关';
          refs.statusEl.className = 'text-[11px] mono px-1.5 py-0.2 rounded font-bold bg-stone-200 text-stone-600 shrink-0';
        } else if (act) {
          refs.statusEl.textContent = '⚡运转';
          refs.statusEl.className = 'text-[11px] mono px-1.5 py-0.2 rounded font-bold bg-teal-700 text-white shrink-0';
        } else {
          refs.statusEl.textContent = '降级';
          refs.statusEl.className = 'text-[11px] mono px-1.5 py-0.2 rounded font-bold bg-orange-600 text-white shrink-0';
        }
        if (pm.id === 'mines') {
          refs.fxEl.textContent = `矿煤 +${Math.round(pwr.mineBonusPct * 100)}%`;
        } else if (pm.id === 'cement') {
          refs.fxEl.textContent = `水泥 +${Math.round(pwr.cementBonusPct * 100)}%`;
        } else if (pm.id === 'craft') {
          refs.fxEl.textContent = `工坊 +${Math.round(pwr.craftBonusPct * 100)}%`;
        } else if (pm.id === 'academy') {
          refs.fxEl.textContent = `通电+${obsPowCap} · +${Math.round(pwr.academyRatePct * 100)}%`;
        }
      }
    }

    // --- 3. 10 岗位列表（清爽卡片 + 完整悬浮详卡） ---
    const list = document.getElementById('jobsList');
    const summary = document.getElementById('jobsHeaderSummary');
    const popCap = getPopCap();
    if (summary) summary.textContent = `总人口 ${state.pop} / ${popCap}`;
    if (list) {
      const visibleJobs = DATA.JOBS.filter(j => isJobVisible(j.id));
      const curSig = originSig(state.origin) + '|' + state.defaultJob + '|' + visibleJobs.map(j => j.id).join(',');
      if (curSig !== sig.jobs) {
        sig.jobs = curSig;
        list.innerHTML = '';
        for (const j of visibleJobs) {
          const isDef = state.defaultJob === j.id;
          const jDesc = getJobDesc(j.id);
          const card = document.createElement('div');
          card.className = `sf-compact-card rounded-lg bg-white border ${isDef ? 'border-slate-700 ring-1 ring-slate-300' : 'border-stone-300'} flex items-center justify-between gap-2 shadow-2xs`;
          card.innerHTML = `
            <button data-setdef class="text-left text-xs font-bold min-w-0 ${j.uncapped ? 'text-stone-900 hover:text-teal-800 cursor-pointer' : 'text-stone-800 cursor-default'} flex items-center gap-1.5">
              <span class="truncate">${getJobName(j.id)}</span>
              ${isDef ? '<span class="text-[11px] px-1.5 py-0.2 rounded bg-slate-800 text-amber-50 font-semibold shrink-0">★默认</span>' : (j.uncapped ? '<span class="text-[11px] text-stone-400 font-normal shrink-0">设为默认</span>' : '')}
            </button>
            <div class="flex items-center gap-1 shrink-0">
              <button data-dec class="w-6 h-6 rounded bg-stone-100 hover:bg-stone-200 border border-stone-300 text-stone-800 font-bold text-xs">-</button>
              <span data-cnt class="mono text-xs font-bold text-slate-900 min-w-[48px] text-center">0</span>
              <button data-inc class="w-6 h-6 rounded bg-slate-800 hover:bg-slate-900 text-white font-bold text-xs">+</button>
              <button data-all class="px-1.5 h-6 rounded bg-amber-50 hover:bg-amber-100 border border-amber-300 text-amber-900 text-[11px] font-semibold">全派</button>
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
            const lockedNote = j.id === 'soldier' && getTotalLockedSoldiers() > 0 ? `（含 ${getTotalLockedSoldiers()} 名占领省驻军）` : '';
            return {
              title: getJobName(j.id),
              tag: j.uncapped ? '不封顶岗位' : `岗位上限 ${cap}`,
              desc: jDesc + lockedNote,
              extra: j.uncapped ? '点击标题设为新人口默认岗位' : `名额来源：${capSrc || '基础编额'}`
            };
          });
          list.appendChild(card);
          jobEls[j.id] = { cntEl: card.querySelector('[data-cnt]') };
        }
      }

      const lockedSol = getTotalLockedSoldiers();
      for (const j of visibleJobs) {
        const refs = jobEls[j.id];
        if (!refs) continue;
        const n = state.jobs[j.id] || 0;
        const cap = getJobCap(j.id);
        if (j.uncapped) refs.cntEl.textContent = String(n);
        else if (j.id === 'soldier' && lockedSol > 0) refs.cntEl.textContent = `${n}/${cap}(🔒${lockedSol})`;
        else refs.cntEl.textContent = `${n}/${cap}`;
      }
    }

    // 工匠打造重心
    const afBar = document.getElementById('artisanFocusBar');
    const afBtns = document.getElementById('artisanFocusBtns');
    if (afBar && afBtns) {
      const showAf = isCraftUnlocked('iron') && isCraftUnlocked('glass');
      afBar.classList.toggle('hidden', !showAf);
      if (showAf) {
        const opts = [
          { id: 'auto', label: '均衡打造' },
          { id: 'iron', label: getResName('iron') },
          { id: 'glass', label: getResName('glass') }
        ];
        const afSig = originSig(state.origin) + '|' + state.artisanFocus;
        if (afSig !== sig.artisanFocus) {
          sig.artisanFocus = afSig;
          afBtns.innerHTML = '';
          for (const o of opts) {
            const b = document.createElement('button');
            const act = state.artisanFocus === o.id;
            b.className = `px-2 py-0.5 rounded border text-xs font-semibold transition ${act ? 'bg-slate-800 text-white border-slate-900' : 'bg-white text-stone-700 border-stone-300 hover:bg-amber-50'}`;
            b.textContent = o.label;
            b.addEventListener('click', () => {
              state.artisanFocus = o.id;
              renderIndustryPanel(true);
            });
            afBtns.appendChild(b);
          }
        }
      }
    }

    // 盛典与募军
    const festBtn = document.getElementById('btnFestival');
    if (festBtn) {
      const festName = prof.isAquatic ? '深海和鸣盛典' : '帝国机械盛典';
      const cost = { food: 130, gold: 100 };
      festBtn.disabled = state.festivalCooldown > 0 || !canAfford(cost);
      festBtn.textContent = state.festivalTimer > 0
        ? `🎉 ${festName}进行中 (${Math.ceil(state.festivalTimer)}s)`
        : (state.festivalCooldown > 0 ? `${festName}冷却 (${Math.ceil(state.festivalCooldown)}s)` : `🎉 ${festName} (130${prof.isAquatic ? '藻' : '粮'}/100币)`);
    }
    const recBtn = document.getElementById('btnRecruitGold');
    if (recBtn) {
      const showRec = !!state.techs.iron_infantry;
      recBtn.classList.toggle('hidden', !showRec);
      if (showRec) {
        recBtn.disabled = (state.resources.gold || 0) < 150;
        recBtn.textContent = state.mercBoostTimer > 0
          ? `⚔ 雇佣先锋助阵 (${Math.ceil(state.mercBoostTimer)}s)`
          : `⚔ 重金募军 (150 ${getResName('gold')})`;
      }
    }
  }

  // ----- TAB 3: 帝政与行省（税率 / 4政体 / 2国策分岔 / 大港商路 / 3行省三路径整合 -> 大一统） -----
  const govEls = {};
  const marketEls = {};
  const routeEls = {};
  const provinceEls = {};

  function renderDoctrinesSection(force = false) {
    if (force) sig.doctrines = '';
    const container = document.getElementById('doctrinesContainer');
    const badge = document.getElementById('doctrinesStatusBadge');
    if (!container || !DATA.DOCTRINES) return;
    const prof = getProfile();
    const pickedCount = DATA.DOCTRINES.filter(f => !!(state.doctrines && state.doctrines[f.id])).length;
    if (badge) badge.textContent = `${pickedCount} / ${DATA.DOCTRINES.length} 已确立`;

    const dSig = originSig(state.origin) + '|' + DATA.DOCTRINES.map(f => {
      const u = state.techs[f.unlockTech] ? '1' : '0';
      const p = (state.doctrines && state.doctrines[f.id]) || '-';
      return `${f.id}:${u}:${p}`;
    }).join(',');
    if (dSig === sig.doctrines) return;
    sig.doctrines = dSig;

    container.innerHTML = '';
    for (const fork of DATA.DOCTRINES) {
      const fv = DATA.getDoctrineForkDisplay(fork, prof);
      const unlocked = !fork.unlockTech || !!state.techs[fork.unlockTech];
      const pickedId = state.doctrines ? state.doctrines[fork.id] : null;
      const reqTechName = fork.unlockTech ? getTechView(DATA.TECH_BY_ID[fork.unlockTech]).name : '';

      const block = document.createElement('div');
      block.className = 'space-y-1.5';
      const stateTag = pickedId
        ? '<span class="text-[11px] px-1.5 py-0.2 rounded bg-teal-700 text-white font-bold">已确立</span>'
        : (unlocked
          ? '<span class="text-[11px] px-1.5 py-0.2 rounded bg-amber-100 border border-amber-300 text-amber-900 font-bold">待二选一</span>'
          : `<span class="text-[11px] px-1.5 py-0.2 rounded bg-stone-200 text-stone-600 font-semibold">需「${reqTechName}」</span>`);
      block.innerHTML = `
        <div class="flex items-center justify-between gap-2">
          <span class="text-xs font-bold text-stone-800">${fv.title}</span>
          ${stateTag}
        </div>
      `;

      const grid = document.createElement('div');
      grid.className = 'grid grid-cols-1 sm:grid-cols-2 gap-1.5';
      for (const cv of fv.choices) {
        const isPicked = pickedId === cv.id;
        const isLockedOut = (pickedId && !isPicked) || !unlocked;
        const btn = document.createElement('button');
        btn.className = `doctrine-card sf-compact-card text-left w-full ${isPicked ? 'is-picked' : (isLockedOut ? 'is-locked' : '')}`;
        btn.dataset.forkId = fork.id;
        btn.dataset.choiceId = cv.id;
        btn.disabled = isPicked || isLockedOut;
        const pillTxt = isPicked ? '✓ 已确立' : (pickedId ? '已放弃' : (unlocked ? '确立此派' : '未解锁'));
        const pillCls = isPicked
          ? 'bg-teal-700 text-white'
          : (unlocked && !pickedId ? 'bg-slate-800 text-amber-50' : 'bg-stone-200 text-stone-600');
        btn.innerHTML = `
          <div class="flex items-center justify-between gap-1.5">
            <span class="text-xs font-bold text-stone-900 truncate">${cv.name}</span>
            <span class="text-[11px] px-1.5 py-0.2 rounded font-bold shrink-0 ${pillCls}">${pillTxt}</span>
          </div>
          <div class="text-[11px] mono text-teal-900 font-semibold mt-1 truncate">${cv.shortStat}</div>
        `;
        if (unlocked && !pickedId) {
          btn.addEventListener('click', () => selectDoctrine(fork.id, cv.id));
        }
        bindHover(btn, 'doctrine:' + fork.id + ':' + cv.id, () => ({
          title: cv.name,
          tag: isPicked ? '已确立国策' : (pickedId ? '互斥已锁定' : (unlocked ? `第 ${fork.act} 幕二选一` : `需「${reqTechName}」`)),
          desc: cv.desc,
          effect: cv.effectTag,
          extra: isPicked ? '永久生效中' : (unlocked && !pickedId ? '点击永久确立，另一分支将被锁定' : `完成「${reqTechName}」后开启抉择`)
        }));
        grid.appendChild(btn);
      }
      block.appendChild(grid);
      container.appendChild(block);
    }
  }

  function renderCivicPanel(force = false) {
    if (force) {
      sig.gov = '';
      sig.doctrines = '';
      sig.market = '';
      sig.tradeRoutes = '';
      sig.provinces = '';
    }
    const prof = getProfile();
    const rates = lastRates || computeRates();

    // --- 1. 税率 ---
    const taxUnlocked = !!state.techs.mint_reform;
    const taxLock = document.getElementById('taxLockedNotice');
    const taxBody = document.getElementById('taxControlBody');
    const taxPill = document.getElementById('taxRatePill');
    const taxLive = document.getElementById('taxLiveMetrics');
    const taxNote = document.getElementById('taxMoraleNote');
    const slider = document.getElementById('taxSlider');
    const maxLbl = document.getElementById('taxSliderMaxLbl');

    if (taxLock) {
      taxLock.classList.toggle('hidden', taxUnlocked);
      if (!taxUnlocked) {
        taxLock.textContent = `研究「${getTechView(DATA.TECH_BY_ID.mint_reform).name}」后开启 0%–45% 税率调节。`;
      }
    }
    if (taxBody) taxBody.classList.toggle('hidden', !taxUnlocked);
    const maxTax = getMaxTaxRate();
    if (taxPill) taxPill.textContent = taxUnlocked ? `${state.taxRate}%` : '未开征';
    if (taxLive) {
      const bankers = state.jobs.banker || 0;
      const upkeepCnt = getPurchasedUpkeepCount();
      const upTxt = upkeepCnt > 0 ? ` · 维护 -${upkeepCnt * 12}%` : '';
      taxLive.textContent = taxUnlocked
        ? `税收 +${fmt(rates.taxIncome)}/s · ${getJobName('banker')} ${bankers}人${upTxt}`
        : `${getResName('gold')}净收入 ${fmtRate(rates.net.gold || 0)}`;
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

    // --- 2. 政体（清爽卡片 + 悬停详卡） ---
    const govCurBadge = document.getElementById('govCurrentBadge');
    const govCdBadge = document.getElementById('govCooldownBadge');
    const govDrift = document.getElementById('govDriftInfo');
    const govGrid = document.getElementById('govGrid');
    const curGovView = getGovView(state.gov);
    if (govCurBadge) govCurBadge.textContent = curGovView.name;
    if (govCdBadge) {
      govCdBadge.textContent = !state.techs.provincial_governor
        ? `需「${getTechView(DATA.TECH_BY_ID.provincial_governor).name}」`
        : (state.govCooldown > 0 ? `冷却 ${Math.ceil(state.govCooldown)}s` : '可切换政体');
    }
    if (govDrift) {
      const pen = computeConfederacyDrift();
      if (state.gov === 'city_confederacy') {
        govDrift.classList.remove('hidden');
        govDrift.textContent = pen > 0
          ? `⚠ 人口 ${state.pop} > 16，「${curGovView.name}」协作损耗 -${(pen * 100).toFixed(1)}%！请尽快改制。`
          : `当前为「${curGovView.name}」：人口超过 16 后将产生松散协作损耗。`;
      } else {
        govDrift.classList.add('hidden');
      }
    }

    if (govGrid) {
      const gUnlockBits = ['provincial_governor', 'civic_republic', 'continental_federation'].map(k => (state.techs[k] ? '1' : '0')).join('');
      const gSig = `${originSig(state.origin)}|${state.gov}|${gUnlockBits}`;
      if (gSig !== sig.gov) {
        sig.gov = gSig;
        govGrid.innerHTML = '';
        for (const g of DATA.GOVERNMENTS.filter(x => x.selectable)) {
          const gv = getGovView(g.id);
          const isCur = state.gov === g.id;
          const unlocked = !g.unlockTech || !!state.techs[g.unlockTech];
          const reqTechName = g.unlockTech ? getTechView(DATA.TECH_BY_ID[g.unlockTech]).name : '';
          const card = document.createElement('div');
          card.className = `gov-card sf-compact-card rounded-lg border flex flex-col justify-between gap-1.5 ${isCur ? 'is-active' : 'bg-white border-stone-300'}`;
          card.innerHTML = `
            <div>
              <div class="flex items-center justify-between gap-1.5">
                <span class="text-xs font-bold ${isCur ? 'text-emerald-950' : 'text-stone-900'} truncate">${gv.name}</span>
                <span class="text-[11px] px-1.5 py-0.2 rounded font-bold shrink-0 ${isCur ? 'bg-slate-800 text-amber-50' : (unlocked ? 'bg-teal-100 text-teal-900' : 'bg-stone-200 text-stone-600')}">${isCur ? '执政中' : (unlocked ? '可选' : '待解锁')}</span>
              </div>
              <div class="text-[11px] text-stone-600 mt-1 truncate">${gv.shortTag || gv.pros}</div>
            </div>
            <button data-pickgov class="w-full py-1 rounded text-xs font-bold transition ${isCur ? 'bg-emerald-100 text-emerald-900 cursor-default' : 'bg-slate-800 hover:bg-slate-900 text-white disabled:opacity-45'}">
              ${isCur ? '当前政体' : (unlocked ? `改制为「${gv.name}」` : `需「${reqTechName}」`)}
            </button>
          `;
          const pickBtn = card.querySelector('[data-pickgov]');
          pickBtn.addEventListener('click', () => selectGovernment(g.id));
          bindHover(card, 'gov:' + g.id, () => ({
            title: gv.name,
            tag: isCur ? '当前执政政体' : (unlocked ? '可改制政体' : `需「${reqTechName}」`),
            lines: [`▲ 优势：${gv.pros}`, `▼ 代价：${gv.cons}`],
            extra: isCur ? '正以此政体治国' : '首次脱离松散联盟无冷却，后续改制冷却 90 秒'
          }));
          govGrid.appendChild(card);
          govEls[g.id] = { btn: pickBtn, unlocked };
        }
      }
      for (const g of DATA.GOVERNMENTS.filter(x => x.selectable)) {
        const refs = govEls[g.id];
        if (!refs) continue;
        const isCur = state.gov === g.id;
        refs.btn.disabled = isCur || !refs.unlocked || (state.gov !== 'city_confederacy' && state.govCooldown > 0);
      }
    }

    // --- 2b. 帝国学派与国策分岔 ---
    renderDoctrinesSection(force);

    // --- 3. 帝国大港交易与被动商路 ---
    const mktTitle = document.getElementById('marketSectionTitle');
    if (mktTitle) mktTitle.textContent = prof.isAquatic ? '🌊 洋流总港交易与商路' : '⚓ 帝国大港交易与商路';
    const hasPort = (state.buildings.grand_port || 0) >= 1;
    const routeCap = getTradeRouteCap();
    const usedRoutes = getUsedTradeRoutes();

    const rcBadge = document.getElementById('tradeRouteCountBadge');
    if (rcBadge) rcBadge.textContent = `商路 ${usedRoutes} / ${routeCap}`;
    const discBadge = document.getElementById('tradeDiscountBadge');
    if (discBadge) {
      const discPct = Math.round((1 - getTradeDiscountMult()) * 100);
      discBadge.textContent = discPct > 0 ? `采购优惠 -${discPct}%` : '标准港口价';
    }
    const mktLock = document.getElementById('marketLockedNotice');
    if (mktLock) {
      mktLock.classList.toggle('hidden', hasPort);
      if (!hasPort) {
        mktLock.textContent = `研究「${getTechView(DATA.TECH_BY_ID.grand_harbor_tech).name}」并建成「${getBldName('grand_port')}」后开启。`;
      }
    }

    const mktBox = document.getElementById('marketManualBox');
    const mktGrid = document.getElementById('marketGrid');
    if (mktBox && mktGrid) {
      mktBox.classList.toggle('hidden', !hasPort);
      if (hasPort) {
        const tradeable = DATA.BASE_RESOURCES.filter(r => r.tradeable && isBaseResUnlocked(r.id));
        const mSig = `${originSig(state.origin)}|${tradeable.map(r => r.id).join(',')}`;
        if (mSig !== sig.market) {
          sig.market = mSig;
          mktGrid.innerHTML = '';
          for (const r of tradeable) {
            const card = document.createElement('div');
            card.className = 'sf-compact-card rounded-lg bg-white border border-stone-300 space-y-1.5 shadow-2xs';
            card.innerHTML = `
              <div class="flex items-center justify-between text-xs font-bold">
                <span class="${r.textCls}">${getResName(r.id)}</span>
                <span class="mono text-[11px] text-stone-600" data-stock>0</span>
              </div>
              <div class="grid grid-cols-2 gap-1">
                <button data-buy class="px-1.5 py-1 rounded bg-teal-700 hover:bg-teal-800 text-white text-[11px] font-bold mono transition disabled:opacity-40">买30</button>
                <button data-sell class="px-1.5 py-1 rounded bg-amber-600 hover:bg-amber-700 text-white text-[11px] font-bold mono transition disabled:opacity-40">卖30</button>
              </div>
            `;
            const buyBtn = card.querySelector('[data-buy]');
            const sellBtn = card.querySelector('[data-sell]');
            buyBtn.addEventListener('click', () => marketTrade(r.id, 'buy', 30));
            sellBtn.addEventListener('click', () => marketTrade(r.id, 'sell', 30));
            mktGrid.appendChild(card);
            marketEls[r.id] = { stock: card.querySelector('[data-stock]'), buyBtn, sellBtn };
          }
        }
        for (const r of tradeable) {
          const refs = marketEls[r.id];
          if (!refs) continue;
          const buyCost = Math.max(1, Math.round(getMarketUnitPrice(r.id, 'buy') * 30));
          const sellGain = Math.max(1, Math.round(getMarketUnitPrice(r.id, 'sell') * 30));
          refs.stock.textContent = `${fmt(state.resources[r.id])}/${fmt(getResourceCap(r.id))}`;
          refs.buyBtn.textContent = `买30 (-${buyCost}币)`;
          refs.sellBtn.textContent = `卖30 (+${sellGain}币)`;
          refs.buyBtn.disabled = (state.resources.gold || 0) < buyCost || (state.resources[r.id] || 0) >= getResourceCap(r.id) - 0.5;
          refs.sellBtn.disabled = (state.resources[r.id] || 0) < 30 || (state.resources.gold || 0) >= getResourceCap('gold') - 0.5;
        }
      }
    }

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
            row.className = 'sf-compact-card rounded-lg bg-white border border-stone-300 flex items-center justify-between gap-2 shadow-2xs';
            row.innerHTML = `
              <div class="min-w-0">
                <div class="flex items-center gap-1.5">
                  <span class="text-xs font-bold ${r.textCls}">${getResName(r.id)}</span>
                  <span data-badge class="trade-route-badge mono text-[11px] px-1.5 py-0.2 rounded">0 条</span>
                </div>
                <div data-flow class="mono text-[11px] text-stone-500 mt-0.5">未分配</div>
              </div>
              <div class="flex items-center gap-1 shrink-0">
                <button data-imp class="px-1.5 py-1 rounded bg-teal-700 hover:bg-teal-800 text-white text-[11px] font-bold transition disabled:opacity-40">+进</button>
                <button data-exp class="px-1.5 py-1 rounded bg-amber-600 hover:bg-amber-700 text-white text-[11px] font-bold transition disabled:opacity-40">-出</button>
                <button data-clr class="px-1.5 py-1 rounded bg-stone-100 hover:bg-stone-200 border border-stone-300 text-stone-700 text-[11px] font-semibold transition disabled:opacity-40">清</button>
              </div>
            `;
            row.querySelector('[data-imp]').addEventListener('click', () => adjustTradeRoute(r.id, 1));
            row.querySelector('[data-exp]').addEventListener('click', () => adjustTradeRoute(r.id, -1));
            row.querySelector('[data-clr]').addEventListener('click', () => clearTradeRoute(r.id));
            trGrid.appendChild(row);
            routeEls[r.id] = {
              badge: row.querySelector('[data-badge]'),
              flow: row.querySelector('[data-flow]'),
              bImp: row.querySelector('[data-imp]'),
              bExp: row.querySelector('[data-exp]'),
              bClr: row.querySelector('[data-clr]')
            };
          }
        }
        const volMult = (1 + (state.techs.grand_harbor_tech ? 0.18 : 0) + (state.techs.naval_compass ? 0.18 : 0) + (state.techs.rail_canal_grid ? 0.25 : 0)) * getMods().tradeVolumeMult;
        for (const r of tradeable) {
          const refs = routeEls[r.id];
          if (!refs) continue;
          const cnt = Math.trunc(state.tradeRoutes[r.id] || 0);
          const vol = Math.abs(cnt) * r.routeVol * volMult;
          if (cnt > 0) {
            const gCost = vol * getMarketUnitPrice(r.id, 'buy') * 0.65;
            refs.badge.textContent = `进口 ×${cnt}`;
            refs.badge.className = 'trade-route-badge mono text-[11px] px-1.5 py-0.2 rounded bg-teal-100 text-teal-900 border border-teal-300 font-bold';
            refs.flow.textContent = `+${vol.toFixed(1)}/s · -${gCost.toFixed(1)}币/s`;
          } else if (cnt < 0) {
            const gGain = vol * getMarketUnitPrice(r.id, 'sell') * 1.14;
            refs.badge.textContent = `出口 ×${-cnt}`;
            refs.badge.className = 'trade-route-badge mono text-[11px] px-1.5 py-0.2 rounded bg-amber-100 text-amber-950 border border-amber-300 font-bold';
            refs.flow.textContent = `-${vol.toFixed(1)}/s · +${gGain.toFixed(1)}币/s`;
          } else {
            refs.badge.textContent = '0 条';
            refs.badge.className = 'trade-route-badge mono text-[11px] px-1.5 py-0.2 rounded bg-stone-100 text-stone-600 border border-stone-300';
            refs.flow.textContent = `单线 ${(r.routeVol * volMult).toFixed(1)}/s`;
          }
          const free = routeCap - usedRoutes;
          refs.bImp.disabled = free <= 0 && cnt >= 0;
          refs.bExp.disabled = free <= 0 && cnt <= 0;
          refs.bClr.disabled = cnt === 0;
        }
      }
    }

    // --- 4. 周边三行省整合与大一统（清爽卡片 + 悬停详卡） ---
    const provTitle = document.getElementById('provincesSectionTitle');
    if (provTitle) provTitle.textContent = prof.isAquatic ? '🛡 周边三海省与深海大一统' : '🛡 周边三行省与帝国大一统';
    const availPower = getAvailableArmyPower();
    const lockedSol = getTotalLockedSoldiers();
    const freeSol = Math.max(0, (state.jobs.soldier || 0) - lockedSol);
    const gpPill = document.getElementById('garrisonPowerPill');
    if (gpPill) gpPill.textContent = `军力 ${availPower} (闲${freeSol}/${state.jobs.soldier || 0}${lockedSol > 0 ? ` 🔒${lockedSol}` : ''})`;

    const wwBadge = document.getElementById('warWearyBadge');
    if (wwBadge) {
      const showWw = state.warWearyTimer > 0 && state.gov !== 'empire_monarchy';
      wwBadge.classList.toggle('hidden', !showWw);
      if (showWw) wwBadge.textContent = `厌战 (${Math.ceil(state.warWearyTimer)}s)`;
    }
    const mercBtn = document.getElementById('btnHireMercs');
    if (mercBtn) {
      const showMerc = !!state.techs.iron_infantry;
      mercBtn.classList.toggle('hidden', !showMerc);
      if (showMerc) {
        mercBtn.disabled = (state.resources.gold || 0) < 150;
        mercBtn.textContent = state.mercBoostTimer > 0
          ? `🪙 先锋 (${Math.ceil(state.mercBoostTimer)}s)`
          : `🪙 募军 (150币)`;
      }
    }

    const provUnlocked = !!state.techs.iron_infantry;
    const integrated = getIntegratedProvinceCount();
    const unifyBanner = document.getElementById('unificationBanner');
    if (unifyBanner) {
      unifyBanner.classList.toggle('hidden', !provUnlocked);
      if (provUnlocked) {
        unifyBanner.classList.toggle('is-unified', !!state.unified);
        const uTitle = document.getElementById('unificationTitle');
        const uDesc = document.getElementById('unificationDesc');
        const uBtn = document.getElementById('btnDeclareUnification');
        const uniPct = state.gov === 'federation' ? 24 : 18;
        if (state.unified) {
          uTitle.textContent = prof.isAquatic ? `👑 深海大一统已达成（全局 +${uniPct}%）` : `👑 帝国大一统已达成（全局 +${uniPct}%）`;
          uDesc.textContent = `全局 +${uniPct}% · 仓储 +35% · ${getResName('gold')}上限 +20% · ${getResName('knowledge')}上限 +15% · 驻军与维护清零`;
          uBtn.classList.add('hidden');
        } else {
          uTitle.textContent = `👑 ${prof.isAquatic ? '三海省' : '三行省'}整合：${integrated} / 3`;
          uDesc.textContent = `整合三省后宣告大一统：全局 +${uniPct}% · 仓储 +35% · ${getResName('gold')}上限 +20% · ${getResName('knowledge')}上限 +15%`;
          uBtn.classList.remove('hidden');
          uBtn.disabled = integrated < DATA.PROVINCES.length;
        }
      }
    }

    const provLock = document.getElementById('provincesLockedNotice');
    const provGrid = document.getElementById('provincesGrid');
    if (provLock) {
      provLock.classList.toggle('hidden', provUnlocked);
      if (!provUnlocked) {
        provLock.textContent = `研究「${getTechView(DATA.TECH_BY_ID.iron_infantry).name}」后开启周边三大${prof.isAquatic ? '海省' : '行省'}经略。`;
      }
    }
    if (provGrid) {
      provGrid.classList.toggle('hidden', !provUnlocked);
      if (provUnlocked) {
        const pSig = originSig(state.origin) + '|' + (state.unified ? 'U' : '0') + '|' + DATA.PROVINCES.map(p => state.provinces[p.id]?.status || 'independent').join(',');
        if (pSig !== sig.provinces) {
          sig.provinces = pSig;
          provGrid.innerHTML = '';
          for (const p of DATA.PROVINCES) {
            const pv = getProvinceView(p.id);
            const st = state.provinces[p.id];
            const card = document.createElement('div');
            const isInt = st.status !== 'independent';
            card.className = `province-card sf-compact-card rounded-lg border flex flex-col justify-between gap-2 ${
              state.unified ? 'bg-teal-50/85 border-teal-500'
              : (st.status === 'occupied' ? 'bg-rose-50/75 border-rose-400'
                : (st.status === 'annexed' ? 'bg-emerald-50/80 border-emerald-400'
                  : (st.status === 'purchased' ? 'bg-amber-50/80 border-amber-400' : 'bg-white border-stone-300')))
            }`;
            const statusMap = {
              independent: { txt: prof.isAquatic ? '独立海省' : '独立行省', cls: 'bg-stone-200 text-stone-700' },
              occupied: { txt: state.unified ? '👑 一统' : `⚔ 占领(🔒${st.lockedSoldiers})`, cls: 'bg-rose-700 text-white' },
              annexed: { txt: state.unified ? '👑 一统' : '🕊 归附', cls: 'bg-emerald-700 text-white' },
              purchased: { txt: state.unified ? '👑 一统' : '💰 并购', cls: 'bg-amber-700 text-white' }
            };
            const sm = statusMap[st.status] || statusMap.independent;
            const yieldPreview = Object.entries(p.yieldPerSec).map(([k, v]) => `${getResName(k)}+${v}/s`).join(' · ');
            card.innerHTML = `
              <div class="space-y-1">
                <div class="flex items-center justify-between gap-1.5">
                  <span class="text-xs font-bold text-stone-900 truncate">${pv.name}</span>
                  <span class="text-[11px] px-1.5 py-0.2 rounded font-bold shrink-0 ${sm.cls}">${sm.txt}</span>
                </div>
                <div class="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] mono text-stone-700">
                  <span data-mil>守军 ${p.mil}</span>
                  <span data-hstl>敌意 ${st.hstl}</span>
                  <span data-unrest class="text-teal-800 font-semibold">动荡 ${st.unrest}%</span>
                </div>
              </div>
              <div class="${isInt ? 'hidden' : 'space-y-1'}">
                <div class="grid grid-cols-2 gap-1">
                  <button data-spy class="px-1.5 py-1 rounded bg-teal-700 hover:bg-teal-800 text-white text-[11px] font-bold transition disabled:opacity-40">渗透</button>
                  <button data-raid class="px-1.5 py-1 rounded bg-amber-700 hover:bg-amber-800 text-white text-[11px] font-bold transition disabled:opacity-40">突袭</button>
                </div>
                <div class="grid grid-cols-3 gap-1 pt-1 border-t border-stone-200">
                  <button data-occupy class="px-1 py-1 rounded bg-rose-700 hover:bg-rose-800 text-white text-[11px] font-bold transition disabled:opacity-40">占领</button>
                  <button data-annex class="px-1 py-1 rounded bg-emerald-700 hover:bg-emerald-800 text-white text-[11px] font-bold transition disabled:opacity-40">归附</button>
                  <button data-purchase class="px-1 py-1 rounded bg-slate-800 hover:bg-slate-900 text-amber-100 text-[11px] font-bold transition disabled:opacity-40">并购</button>
                </div>
              </div>
              ${isInt ? `<div class="text-[11px] text-teal-900 font-semibold bg-white/85 border border-teal-200 rounded px-2 py-1 text-center">${state.unified ? '已一统 · 产出 +25%' : '已整合 · 持续贡献产出'}</div>` : ''}
            `;
            const bSpy = card.querySelector('[data-spy]');
            const bRaid = card.querySelector('[data-raid]');
            const bOcc = card.querySelector('[data-occupy]');
            const bAnx = card.querySelector('[data-annex]');
            const bPur = card.querySelector('[data-purchase]');
            if (bSpy) bSpy.addEventListener('click', () => spyProvince(p.id));
            if (bRaid) bRaid.addEventListener('click', () => raidProvince(p.id));
            if (bOcc) bOcc.addEventListener('click', () => occupyProvince(p.id));
            if (bAnx) bAnx.addEventListener('click', () => annexProvince(p.id));
            if (bPur) bPur.addEventListener('click', () => purchaseProvince(p.id));
            bindHover(card, 'prov:' + p.id, () => {
              const effM = getProvinceEffectiveMil(p.id);
              const lockR = getProvinceGarrisonReq(p.id);
              const aReq = getProvinceAnnexReq(p.id);
              const aCostTxt = Object.entries(aReq.cost).map(([k, v]) => `${getResName(k)} ${v}`).join(' + ');
              const pGold = getProvincePurchaseGold(p.id);
              return {
                title: `${pv.name}（${sm.txt}）`,
                tag: pv.specialty,
                effect: `整合收益：${yieldPreview} · 全局 +3%（联邦 +4%）`,
                lines: [
                  `① 占领：需 ${effM} 军力并锁定 ${lockR} 名驻军`,
                  `② 归附：敌意 ≤${aReq.maxHstl} · 士气 ≥${aReq.morale}% · ${aCostTxt}`,
                  `③ 并购：需 ${pGold} ${getResName('gold')}（维护税 -12%，联邦/一统免除）`
                ],
                extra: `${prof.isAquatic ? '暗流渗透' : '密探渗透'}需 ${p.spyCost} ${getResName('gold')}（降敌意、增动荡削弱守军）`
              };
            });
            provGrid.appendChild(card);
            provinceEls[p.id] = {
              milEl: card.querySelector('[data-mil]'),
              hstlEl: card.querySelector('[data-hstl]'),
              unrestEl: card.querySelector('[data-unrest]'),
              bSpy, bRaid, bOcc, bAnx, bPur
            };
          }
        }

        const hasGovTech = !!state.techs.provincial_governor;
        const curMorale = rates.morale.value;
        for (const p of DATA.PROVINCES) {
          const refs = provinceEls[p.id];
          const st = state.provinces[p.id];
          if (!refs || !st) continue;
          const effMil = getProvinceEffectiveMil(p.id);
          refs.milEl.textContent = `守军 ${effMil}`;
          refs.hstlEl.textContent = `敌意 ${st.hstl}`;
          refs.unrestEl.textContent = `动荡 ${st.unrest}% (谍${st.spies})`;

          if (st.status !== 'independent') continue;
          const raidReq = Math.max(12, Math.round(effMil * 0.68));
          const lockReq = getProvinceGarrisonReq(p.id);
          const aReq = getProvinceAnnexReq(p.id);
          const pGold = getProvincePurchaseGold(p.id);
          const cdTxt = st.cooldown > 0 ? `(${Math.ceil(st.cooldown)}s)` : '';

          if (refs.bSpy) {
            refs.bSpy.textContent = cdTxt ? `冷却${cdTxt}` : `渗透(${p.spyCost}币)`;
            refs.bSpy.disabled = st.cooldown > 0 || (state.resources.gold || 0) < p.spyCost;
          }
          if (refs.bRaid) {
            refs.bRaid.textContent = cdTxt ? `休整${cdTxt}` : `突袭(${raidReq}力)`;
            refs.bRaid.disabled = st.cooldown > 0 || availPower < raidReq || (freeSol < 1 && state.mercBoostTimer <= 0);
          }
          if (refs.bOcc) {
            refs.bOcc.textContent = `占领(${effMil}/${lockReq})`;
            refs.bOcc.disabled = availPower < effMil || freeSol < lockReq;
          }
          if (refs.bAnx) {
            const canCrafts = Object.keys(aReq.cost).every(k => !DATA.CRAFT_RES_BY_ID[k] || isCraftUnlocked(k));
            refs.bAnx.textContent = `归附(≤${aReq.maxHstl})`;
            refs.bAnx.disabled = !hasGovTech || st.hstl > aReq.maxHstl || curMorale < aReq.morale || !canCrafts || !canAfford(aReq.cost);
          }
          if (refs.bPur) {
            refs.bPur.textContent = `并购(${pGold})`;
            refs.bPur.disabled = !hasGovTech || (state.resources.gold || 0) < pGold;
          }
        }
      }
    }
  }

  // ----- TAB 4: 四幕 48 项科技树页（清爽卡片 + 完整悬浮详卡） -----
  const techTreeEls = {};
  function renderTechTreePanel(force = false) {
    if (force) sig.techTree = '';
    const wrap = document.getElementById('techTreeSections');
    if (!wrap) return;

    const prof = getProfile();
    const ws = state.wonderStage || 0;
    const sbCnt = (state.buildings.steam_boiler || 0) > 0 ? 1 : 0;
    const doneKeys = DATA.TECHS.map(t => (state.techs[t.id] ? '2' : (areTechPrereqsMet(t) ? (areTechExtraReqsMet(t) ? '1' : '3') : '0'))).join('');
    const curSig = `${originSig(state.origin)}|${doneKeys}|w${ws}|b${sbCnt}`;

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
          ? 'bg-slate-800 text-amber-50'
          : (doneCount > 0 ? 'bg-amber-100 text-amber-900 border border-amber-300' : 'bg-stone-200 text-stone-600');
        const wonderTag = tm.tier === 4 && state.techs.lighthouse_blueprint
          ? `<span class="text-[11px] mono px-1.5 py-0.2 rounded ${ws >= 4 ? 'bg-teal-100 text-teal-900 border border-teal-300' : 'bg-amber-50 text-amber-900 border border-amber-300'} font-semibold">${prof.wonderName} ${ws}/4</span>`
          : '';
        box.innerHTML = `
          <div class="act-header-card flex flex-wrap items-center justify-between gap-2">
            <div class="min-w-0">
              <div class="text-xs font-bold text-stone-900">${tm.title}</div>
              <div class="text-[11px] text-stone-500">${tm.subtitle}</div>
            </div>
            <div class="flex items-center gap-1.5 shrink-0">
              ${wonderTag}
              <span class="text-[11px] mono px-2 py-0.2 rounded-full font-bold ${badgeCls}">${doneCount} / ${actTechs.length}</span>
              <div class="w-16 h-1.5 bg-stone-200 rounded-full overflow-hidden hidden sm:block">
                <div class="h-full ${allDone ? 'bg-slate-800' : 'bg-amber-600'}" style="width:${pct}%"></div>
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
            ? 'sf-compact-card rounded-lg bg-teal-50/90 border border-teal-400 text-left cursor-default'
            : (prereqOk
              ? `evolve-btn sf-compact-card text-left flex flex-col justify-between ${avail && canAfford(cost) ? 'is-tech-ready' : ''}`
              : 'evolve-ghost-card sf-compact-card text-left cursor-default');

          const missingPrereqs = (t.prereqs || [])
            .filter(pid => !state.techs[pid])
            .map(pid => getTechView(DATA.TECH_BY_ID[pid]).name);
          const statusLabel = done ? '✓' : (avail ? '可研' : (prereqOk ? '待前提' : '锁定'));
          const statusCls = done
            ? 'bg-teal-700 text-white'
            : (avail ? 'bg-amber-100 text-amber-900 border border-amber-300' : (prereqOk ? 'bg-rose-100 text-rose-800 border border-rose-300' : 'bg-stone-200 text-stone-600'));

          card.innerHTML = `
            <div>
              <div class="flex items-center justify-between gap-1.5">
                <span class="text-xs font-bold truncate ${done ? 'text-teal-950' : (prereqOk ? 'text-stone-900' : 'text-stone-500')}">${tv.name}</span>
                <span class="text-[11px] px-1.5 py-0.2 rounded mono font-semibold shrink-0 ${statusCls}">${statusLabel}</span>
              </div>
              ${!done && missingPrereqs.length ? `<div class="text-[11px] text-stone-500 mt-0.5 truncate">需：${missingPrereqs.join('、')}</div>` : ''}
              ${!done && (t.requiresSteamBoiler || t.requiresWonderStage) ? `<div class="text-[11px] mono mt-0.5 ${extraOk ? 'text-teal-800 font-semibold' : 'text-rose-700 font-semibold'}">前提：${getTechExtraReqText(t)}</div>` : ''}
            </div>
            ${done ? '' : `<div class="text-[11px] mono mt-1 pt-1 border-t border-stone-200/70" data-cost>${formatCostInline(cost)}</div>`}
          `;
          if (prereqOk && !done) card.addEventListener('click', () => researchTech(t.id));
          bindHover(card, 'techtree:' + t.id, () => {
            const ex = getTechExtraReqText(t);
            const c = getTechCost(t.id);
            return {
              title: tv.name,
              tag: done ? `第 ${t.tier} 幕 · 已完成` : (avail ? `第 ${t.tier} 幕 · 可研究` : `第 ${t.tier} 幕 · 未解锁`),
              desc: tv.desc,
              effect: tv.effectTag,
              costHtml: done ? '' : formatCostInline(c),
              extra: done ? '该突破已永久生效' : (ex ? `前提：${ex} ｜ ` : '') + getCostEtaText(c)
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

  // ----- TAB 5: 族群特质页 -----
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
      ? `<img src="${spriteUri}" alt="${sp.name}" class="w-14 h-14 object-contain pixel-art-img rounded-lg bg-slate-100 border border-slate-300 p-1 shrink-0" />`
      : `<div class="w-14 h-14 rounded-lg bg-slate-200 border border-slate-300 flex items-center justify-center text-lg font-bold text-slate-900 shrink-0">${sp.name.slice(0, 1)}</div>`;

    const modeTags = [];
    if (prof.isAquatic) modeTags.push('<span class="px-1.5 py-0.2 rounded bg-teal-100 text-teal-900 border border-teal-300 text-[10px] font-semibold">🌊 深海硬科幻铁器海国</span>');
    if (prof.isFungi) modeTags.push('<span class="px-1.5 py-0.2 rounded bg-amber-100 text-amber-900 border border-amber-300 text-[10px] font-semibold">🍄 菌肥循环农场</span>');
    if (mods.queueCapBonus > 0) modeTags.push(`<span class="px-1.5 py-0.2 rounded bg-teal-100 text-teal-900 border border-teal-300 text-[10px] font-semibold">🐙 队列上限 ${getQueueCap()} 格</span>`);
    if (o.era2WonderStage >= 4) modeTags.push('<span class="px-1.5 py-0.2 rounded bg-emerald-100 text-emerald-950 border border-emerald-300 text-[10px] font-semibold">🏛 继承青铜奇观荣光</span>');
    else if (o.era1WonderStage >= 4) modeTags.push('<span class="px-1.5 py-0.2 rounded bg-amber-100 text-amber-950 border border-amber-300 text-[10px] font-semibold">🏛 继承石器奇观荣光</span>');

    heroEl.innerHTML = `
      <div class="flex flex-col sm:flex-row sm:items-center gap-3">
        ${spriteHtml}
        <div class="min-w-0 flex-1 space-y-1">
          <div class="flex flex-wrap items-center gap-1.5">
            <span class="text-sm font-bold text-stone-900">${sp.name}</span>
            <span class="text-[10.5px] px-1.5 py-0.2 rounded border ${genus.badgeCls} font-semibold">${genus.name} · ${sp.clade}</span>
            <span class="text-[10.5px] px-1.5 py-0.2 rounded bg-white border border-stone-300 text-stone-700 font-medium">建城地形：${hab.name}</span>
          </div>
          <p class="text-[11px] text-stone-600 leading-snug">${sp.lore}</p>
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
        <div class="rounded-lg border p-2 ${cls}">
          <div class="flex items-center justify-between gap-1">
            <span class="text-xs font-bold">${fx.name}</span>
            <span class="text-[9.5px] px-1.5 py-0.2 rounded ${badgeCls} font-semibold shrink-0">${fx.source}</span>
          </div>
          <div class="text-[11px] opacity-90 mt-0.5 leading-snug">${fx.desc}</div>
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
      list.innerHTML = '<div class="text-stone-400 text-[10.5px] py-1 text-center">暂无排队项目（按住 Q 点击可排队）</div>';
      return;
    }
    list.innerHTML = '';
    state.queue.forEach((item, idx) => {
      const row = document.createElement('div');
      row.className = 'flex items-center justify-between gap-1 px-1.5 py-1 rounded bg-slate-100/80 border border-stone-200';
      const label = item.kind === 'tech'
        ? `突破：${getTechView(DATA.TECH_BY_ID[item.id]).name}`
        : `建筑：${getBldName(item.id)}`;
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
        : (l.cat === 'milestone' ? 'bg-slate-100/90 border-slate-300 text-stone-800' : 'bg-stone-50/80 border-stone-200/80 text-stone-700');
      return `<div class="rounded px-1.5 py-1 border ${cls}"><span class="mono text-[9.5px] text-stone-400 mr-1">D${l.day}</span>${l.text}</div>`;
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
    const unlockSig = ['iron_plough', 'iron_infantry', 'imperial_academy'].map(k => (state.techs[k] ? '1' : '0')).join('');
    const zSig = originSig(state.origin) + '|' + active + '|' + unlockSig;
    if (zSig === sig.zoneNav) return;
    sig.zoneNav = zSig;

    const shortLabels = {
      overview: '总览',
      capital: prof.isAquatic ? '帝都' : '王都',
      steelworks: prof.isAquatic ? '熔区' : '工区',
      estate: prof.isAquatic ? '藻园' : '庄园',
      citadel: prof.isAquatic ? '钢堡' : '要塞',
      academy: prof.isAquatic ? '博物' : '学院'
    };
    document.querySelectorAll('.zone-nav-btn').forEach(btn => {
      const zid = btn.getAttribute('data-zone');
      const unlocked = zid === 'overview' || DATA.isZoneUnlocked(zid, state);
      const baseLbl = shortLabels[zid] || zid;
      btn.textContent = unlocked ? baseLbl : `🔒${baseLbl}`;
      btn.dataset.locked = unlocked ? '0' : '1';
      if (unlocked) {
        btn.title = zid === 'overview'
          ? (prof.isAquatic ? '深海海国总览' : '铁器帝国总览')
          : DATA.getZoneDisplayName(zid, state, prof);
      } else {
        const lockInfo = DATA.getZoneUnlockInfo(zid, prof);
        btn.title = lockInfo ? lockInfo.lockedToast : '尚未开辟';
      }
      const isAct = unlocked && zid === active;
      btn.classList.toggle('bg-slate-800', isAct);
      btn.classList.toggle('text-white', isAct);
      btn.classList.toggle('font-semibold', isAct);
      btn.classList.toggle('text-stone-700', unlocked && !isAct);
      btn.classList.toggle('hover:bg-slate-200', unlocked && !isAct);
      btn.classList.toggle('opacity-50', !unlocked);
      btn.classList.toggle('text-stone-500', !unlocked);
      btn.classList.toggle('cursor-not-allowed', !unlocked);
    });

    const badge = document.getElementById('zoneStatusBadge');
    const exitBtn = document.getElementById('btnExitZone');
    const quickStatus = document.getElementById('stageQuickStatus');
    const unlockedCount = DATA.ZONES.filter(z => DATA.isZoneUnlocked(z.id, state)).length;
    if (active === 'overview') {
      if (badge) badge.textContent = prof.isAquatic ? '深海海国总览' : '铁器帝国总览';
      if (exitBtn) exitBtn.classList.add('hidden');
      if (quickStatus) quickStatus.textContent = `已开辟 ${unlockedCount}/5 区域 · 点击进入互动`;
    } else {
      const zName = DATA.getZoneDisplayName(active, state, prof);
      if (badge) badge.textContent = `子场景：${zName}`;
      if (exitBtn) exitBtn.classList.remove('hidden');
      if (quickStatus) quickStatus.textContent = prof.isAquatic
        ? '点击地标与海国设施互动 · 滚轮缩小 / Esc 返回'
        : '点击地标与帝国设施互动 · 滚轮缩小 / Esc 返回';
    }
  }

  // ----- 100ms 轻量文本与数值刷新 -----
  function refreshFastUI() {
    const prof = getProfile();
    const rates = lastRates || computeRates();
    const pwr = rates.power;
    const season = getSeason();
    const weather = getWeather();
    const popCap = getPopCap();
    const pct = computeEraProgressPct();

    const titleEl = document.getElementById('empireTitle');
    if (titleEl) titleEl.textContent = `${state.origin.speciesName}${prof.empireTitleSuffix}`;
    const tierEl = document.getElementById('tierBadge');
    if (tierEl) tierEl.textContent = getSettlementTier();
    const govHdr = document.getElementById('govHeaderBadge');
    if (govHdr) govHdr.textContent = getGovView(state.gov).name;
    const pwrHdr = document.getElementById('powerHeaderBadge');
    if (pwrHdr) pwrHdr.textContent = `⚡ ${pwr.powerUsed}/${pwr.powerProd} MW`;

    const cwEl = document.getElementById('clockWeatherBadge');
    if (cwEl) {
      const sBadge = prof.isAquatic ? season.oceanBadge : season.badge;
      const wName = prof.isAquatic ? weather.oceanName : weather.landName;
      cwEl.textContent = `${sBadge} · ${wName}`;
    }

    const moraleEl = document.getElementById('moraleBadge');
    if (moraleEl) {
      moraleEl.textContent = `士气 ${rates.morale.value}%`;
    }

    // 脉冲事件抉择药丸
    const evPill = document.getElementById('btnEventPill');
    if (evPill) {
      const actEv = state.activeEvent && DATA.DILEMMA_EVENT_BY_ID && DATA.DILEMMA_EVENT_BY_ID[state.activeEvent.id];
      evPill.classList.toggle('hidden', !actEv);
      if (actEv) {
        const view = DATA.getDilemmaEventDisplay(actEv, prof);
        evPill.textContent = `⚡ ${view.title}`;
      }
    }

    const warnEl = document.getElementById('foodWarnBadge');
    if (warnEl) warnEl.classList.toggle('hidden', !rates.starving);

    // 水栖/陆地动态标签适配（确保水栖 DOM 零干陆/明火词）
    const lblBaseRes = document.getElementById('lblBaseResTitle');
    if (lblBaseRes) lblBaseRes.textContent = prof.isAquatic ? '海国资源' : '帝国资源';
    const lblEmpSt = document.getElementById('lblEmpireStatusTitle');
    if (lblEmpSt) lblEmpSt.textContent = prof.isAquatic ? '海国概况' : '帝国概况';
    const lblBlds = document.getElementById('lblBuildingsSection');
    if (lblBlds) lblBlds.textContent = prof.isAquatic ? '深海建筑 (18)' : '帝国建筑 (18)';
    const buildTabLbl = document.getElementById('buildTabLabel');
    if (buildTabLbl) buildTabLbl.textContent = prof.isAquatic ? '海国建设' : '帝国建设';
    const indTabLbl = document.getElementById('industryTabLabel');
    if (indTabLbl) indTabLbl.textContent = prof.isAquatic ? '热泉与岗位' : '高炉与岗位';
    const civicTabLbl = document.getElementById('civicTabLabel');
    if (civicTabLbl) civicTabLbl.textContent = prof.isAquatic ? '海政与海省' : '帝政与行省';
    const lblCivicAct = document.getElementById('civicActionTitle');
    if (lblCivicAct) lblCivicAct.textContent = prof.isAquatic ? '深海盛典与军备动员' : '帝国盛典与军备动员';
    const lblProvMini = document.getElementById('lblProvincesMini');
    if (lblProvMini) lblProvMini.textContent = prof.isAquatic ? '海省整合' : '行省整合';
    const lblLogTitle = document.getElementById('lblLogTitle');
    if (lblLogTitle) lblLogTitle.textContent = prof.isAquatic ? '海国编年' : '帝国编年';
    const lblFurOut = document.getElementById('lblFurnaceOutputAxis');
    if (lblFurOut) lblFurOut.textContent = `② 冶炼产出轴（先保${getResName('iron_ore')}）`;
    const taxTitle = document.getElementById('taxCardTitle');
    if (taxTitle) taxTitle.textContent = prof.isAquatic ? '⚖ 海国税率与财政' : '⚖ 帝国税率与财政';
    const govTitle = document.getElementById('govSectionTitle');
    if (govTitle) govTitle.textContent = prof.isAquatic ? '🏛 海国政体' : '🏛 帝国政体';
    const docTitle = document.getElementById('doctrinesTitle');
    if (docTitle) docTitle.textContent = prof.isAquatic ? '🧭 深海学派与海策分岔' : '🧭 帝国学派与国策分岔';

    // 手动采掘按钮
    document.getElementById('lblGatherFood').textContent = prof.manualLabels.food;
    document.getElementById('hintGatherFood').textContent = `+${getManualGain('food')} ${getResName('food')}`;
    document.getElementById('lblGatherLumber').textContent = prof.manualLabels.lumber;
    document.getElementById('hintGatherLumber').textContent = `+${getManualGain('lumber')} ${getResName('lumber')}`;
    document.getElementById('lblGatherStone').textContent = prof.manualLabels.stone;
    document.getElementById('hintGatherStone').textContent = `+${getManualGain('stone')} ${getResName('stone')}`;
    const og = getManualGain('ore');
    document.getElementById('lblGatherOre').textContent = prof.manualLabels.ore;
    document.getElementById('hintGatherOre').textContent = og.coal > 0
      ? (prof.isAquatic ? `+${og.iron_ore}铁砂 +${og.coal}硫碳` : `+${og.iron_ore}铁 +${og.coal}煤`)
      : `+${og.iron_ore} ${getResName('iron_ore')}`;

    // 左侧帝国概况
    document.getElementById('statEraPct').textContent = `${pct}%`;
    document.getElementById('eraProgressBar').style.width = `${pct}%`;
    document.getElementById('nextGoalText').textContent = getNextGoalHint();
    document.getElementById('statPop').textContent = `${state.pop} / ${popCap}`;
    document.getElementById('popGrowthBar').style.width = `${Math.round(Math.min(1, state.popProgress) * 100)}%`;
    document.getElementById('statMorale').textContent = `${rates.morale.value}% (×${rates.morale.prodMult.toFixed(2)})`;
    document.getElementById('statPowerMini').textContent = `${pwr.powerUsed} / ${pwr.powerProd} MW`;
    document.getElementById('statTaxRate').textContent = state.techs.mint_reform ? `${state.taxRate}% (+${fmt(rates.taxIncome)}/s)` : '未开征';
    const intCnt = getIntegratedProvinceCount();
    document.getElementById('statProvincesMini').textContent = state.unified ? '👑 大一统' : `${intCnt} / 3 省`;
    const lockSol = getTotalLockedSoldiers();
    document.getElementById('statArmyPower').textContent = lockSol > 0
      ? `${getAvailableArmyPower()} (🔒${lockSol}驻军)`
      : String(computeArmyPower(false));
    document.getElementById('statSpeciesMini').textContent = `${state.origin.speciesName} · ${state.origin.habitatName}`;

    const wonderRow = document.getElementById('wonderStatusRow');
    if (wonderRow) {
      const showW = !!state.techs.lighthouse_blueprint || (state.wonderStage || 0) > 0;
      wonderRow.classList.toggle('hidden', !showW);
      if (showW) {
        document.getElementById('lblWonderMini').textContent = prof.wonderName;
        const ws = state.wonderStage || 0;
        document.getElementById('statWonderMini').textContent = ws >= 4 ? '4 / 4 落成' : `${ws} / 4 阶`;
      }
    }

    const cerBtn = document.getElementById('btnOpenCeremony');
    if (cerBtn) cerBtn.classList.toggle('hidden', !(state.era3Completed || state.techs.dawn_of_steam));

    // 标签页徽标
    const jobsBadge = document.getElementById('jobsTabBadge');
    if (jobsBadge) jobsBadge.textContent = `${state.pop}/${popCap}`;
    const techDone = DATA.TECHS.filter(t => state.techs[t.id]).length;
    const techBadge = document.getElementById('techTabBadge');
    if (techBadge) techBadge.textContent = `${techDone}/${DATA.TECHS.length}`;
    const civicBadge = document.getElementById('civicTabBadge');
    if (civicBadge) {
      civicBadge.textContent = state.unified ? '👑大一统' : `${intCnt}/3省`;
    }

    // 敌袭横幅
    const raidBanner = document.getElementById('raidBanner');
    if (raidBanner) {
      const r = state.raid;
      const showRaid = r && r.phase !== 'none';
      raidBanner.classList.toggle('hidden', !showRaid);
      if (showRaid) {
        const def = computeArmyPower(false) + (r.manualHits || 0);
        document.getElementById('raidPhaseTag').textContent = r.phase === 'warn' ? '边防预警' : '敌军抵近';
        document.getElementById('raidTitle').textContent = `${r.name}（目标：${DATA.getZoneDisplayName(r.zone, state, prof)}）`;
        document.getElementById('raidCountdown').textContent = `${Math.ceil(r.remaining)}秒`;
        document.getElementById('raidDesc').textContent = `我方总战力 ${def} vs 来犯敌力 ${r.power} — 派${getJobName('soldier')}驻防或点击右侧督战迎敌！`;
      }
    }

    renderBaseResources();
    renderCraftResources();
    syncZoneNavLabels();
    if (activeTab === 'build') renderBuildPanel(false);
    else if (activeTab === 'industry') renderIndustryPanel(false);
    else if (activeTab === 'civic') renderCivicPanel(false);
    else if (activeTab === 'tech') renderTechTreePanel(false);
    else if (activeTab === 'traits') renderTraitsPanel(false);
    renderQueue();
    renderLogs();
    if (hoveredFn) setHoverBox(hoveredFn());
  }

  function renderAllPanels(force = false) {
    if (force) {
      for (const k of Object.keys(sig)) sig[k] = '';
    }
    lastRates = computeRates();
    renderBaseResources();
    renderCraftResources();
    renderBuildPanel(force);
    renderIndustryPanel(force);
    renderCivicPanel(force);
    renderTechTreePanel(force);
    renderTraitsPanel(force);
    renderQueue();
    renderLogs();
    refreshFastUI();
    if (!hoveredKey) setHoverBox(null);
  }

  function switchTab(tabName) {
    if (!['build', 'industry', 'civic', 'tech', 'traits'].includes(tabName)) return;
    activeTab = tabName;
    document.querySelectorAll('.evolve-tab').forEach(b => {
      b.classList.toggle('active', b.getAttribute('data-tab') === activeTab);
    });
    document.getElementById('panelBuild').classList.toggle('hidden', activeTab !== 'build');
    document.getElementById('panelIndustry').classList.toggle('hidden', activeTab !== 'industry');
    document.getElementById('panelCivic').classList.toggle('hidden', activeTab !== 'civic');
    document.getElementById('panelTech').classList.toggle('hidden', activeTab !== 'tech');
    document.getElementById('panelTraits').classList.toggle('hidden', activeTab !== 'traits');
    const sc = document.getElementById('tabContentScroll');
    if (sc) sc.scrollTop = 0;
    refreshFastUI();
  }

  // =========================================================================
  // 16. 开局继承 / 23 物种 × 6 地形快速开局弹窗
  // =========================================================================
  let quickSelSpeciesId = 'homo_sapiens';
  let quickSelHabitatId = 'valley';
  let quickSelImprint1 = 'fluid_membrane';
  let quickSelImprint2 = 'heterotrophy';
  let quickFilter = 'all';

  function startNewEmpire(origin) {
    state = createFreshState(origin);
    cachedOriginSig = '';
    if (SCENE.resetProgressionTracker) SCENE.resetProgressionTracker();
    SCENE.exitToOverview();
    saveGame();
    closeStartModal();
    hoveredKey = null;
    hoveredFn = null;
    renderAllPanels(true);
    setHoverBox(null);
    showToast(`欢迎【${state.origin.speciesName}】开启铁器时代！`);
  }

  function renderInheritTab() {
    const box = document.getElementById('inheritDetectedBox');
    if (!box) return;
    const detected = detectPriorOrigin();
    if (!detected) {
      box.innerHTML = `
        <div class="text-xs font-bold text-stone-700">未检测到青铜、石器或史前时代的物种档案</div>
        <p class="text-[11px] text-stone-600 mt-1">你可以先体验 <a href="./bronze.html" class="text-emerald-800 underline font-semibold">青铜时代</a>，或直接切到右侧「⚡ 快速体验」自由挑选全部 23 族开启铁器帝国！</p>
      `;
      return;
    }
    const sp = SHARED.getSpeciesById(detected.speciesId);
    const genus = SHARED.getGenusById(detected.genusId);
    const spriteUri = SHARED.getSpeciesSpriteUri(sp);
    const impNames = (detected.imprints || []).map(id => SHARED.getEarlyImprintById(id)?.name).filter(Boolean);
    const prof = DATA.getTribeProfile(detected);
    const srcBadge = detected.source && detected.source.startsWith('era2')
      ? '已检测到青铜时代档案'
      : (detected.source && detected.source.startsWith('era1') ? '已检测到石器时代档案' : '已检测到史前档案');
    const wonderTxt = detected.era2WonderStage >= 4
      ? ' · 继承青铜奇观 4/4'
      : (detected.era1WonderStage >= 4 ? ' · 继承石器奇观 4/4' : '');

    box.innerHTML = `
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div class="flex items-center gap-3 min-w-0">
          ${spriteUri ? `<img src="${spriteUri}" alt="${sp.name}" class="w-12 h-12 object-contain pixel-art-img rounded-lg bg-slate-100 border border-slate-300 p-1 shrink-0" />` : ''}
          <div class="min-w-0">
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="px-1.5 py-0.2 rounded bg-slate-800 text-amber-50 text-[10px] font-bold">${srcBadge}</span>
              <span class="text-sm font-bold text-stone-900">${sp.name}</span>
              <span class="text-[10.5px] text-stone-600">${genus.name} · ${detected.habitatName}</span>
            </div>
            <div class="text-[11px] text-stone-600 mt-0.5">${sp.tagline}${prof.isAquatic ? ' · 深海硬科幻海国' : ''}</div>
            <div class="text-[10.5px] text-teal-800 mt-0.5">早期印记：${impNames.length ? impNames.join('、') : '无'}${wonderTxt}</div>
          </div>
        </div>
        <button id="btnStartInherited" class="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-900 text-amber-50 text-xs font-bold shrink-0 shadow-xs transition">
          继承并开启铁器时代 →
        </button>
      </div>
    `;
    document.getElementById('btnStartInherited').addEventListener('click', () => startNewEmpire(detected));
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
      card.className = `rounded-lg border p-1.5 text-left flex items-center gap-2 transition ${sel ? 'bg-slate-200/90 border-slate-700 ring-1 ring-slate-400' : 'bg-white border-stone-300 hover:border-teal-500'}`;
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
        b.className = `rounded-lg border px-2 py-1 text-left transition ${active ? 'bg-slate-200/80 border-slate-600 text-slate-950' : 'bg-stone-50 border-stone-300 text-stone-600'}`;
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
        ${prof.isAquatic ? '<span class="ml-1 px-1.5 py-0.2 rounded bg-teal-100 text-teal-900 text-[10px] font-semibold">深海铁器海国</span>' : ''}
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
      b.classList.toggle('text-slate-900', on);
      b.classList.toggle('border-stone-300', on);
      b.classList.toggle('font-bold', on);
      b.classList.toggle('border-transparent', !on);
      b.classList.toggle('text-stone-600', !on);
    });
  }

  function openStartModal(allowClose, defaultTab) {
    const modal = document.getElementById('ironStartModal');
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
    const modal = document.getElementById('ironStartModal');
    if (!modal) return;
    modal.classList.add('hidden');
    modal.classList.remove('flex');
  }

  // =========================================================================
  // 17. 16:9 视窗适配与剪贴板工具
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
  // 18. 事件绑定（一次性绑定全部静态持久控件）
  // =========================================================================
  function bindEvents() {
    document.querySelectorAll('.mult-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const raw = btn.getAttribute('data-mult');
        bulkMult = raw === 'max' ? 'max' : Number(raw);
        document.querySelectorAll('.mult-btn').forEach(b => {
          const on = b === btn;
          b.classList.toggle('bg-white', on);
          b.classList.toggle('text-slate-800', on);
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

    // 双轴高炉分配按钮（永久绑定，绝不被刷新摧毁）
    document.getElementById('btnFurnaceWoodDec').addEventListener('click', () => adjustFurnaceFuel('wood', -1));
    document.getElementById('btnFurnaceWoodInc').addEventListener('click', () => adjustFurnaceFuel('wood', 1));
    document.getElementById('btnFurnaceCoalDec').addEventListener('click', () => adjustFurnaceFuel('coal', -1));
    document.getElementById('btnFurnaceCoalInc').addEventListener('click', () => adjustFurnaceFuel('coal', 1));
    document.getElementById('btnFurnaceIronDec').addEventListener('click', () => adjustFurnaceOutput('iron', -1));
    document.getElementById('btnFurnaceIronInc').addEventListener('click', () => adjustFurnaceOutput('iron', 1));
    document.getElementById('btnFurnaceSteelDec').addEventListener('click', () => adjustFurnaceOutput('steel', -1));
    document.getElementById('btnFurnaceSteelInc').addEventListener('click', () => adjustFurnaceOutput('steel', 1));
    document.getElementById('btnFurnacePresetIron').addEventListener('click', () => applyFurnacePreset('iron'));
    document.getElementById('btnFurnacePresetBal').addEventListener('click', () => applyFurnacePreset('balanced'));
    document.getElementById('btnFurnacePresetSteel').addEventListener('click', () => applyFurnacePreset('steel'));

    // 机械动力网格轮机切换按钮
    document.getElementById('btnMillPowerDec').addEventListener('click', () => adjustMillPowerSlots(-1));
    document.getElementById('btnMillPowerInc').addEventListener('click', () => adjustMillPowerSlots(1));

    // 袭扰、盛典、募军、大一统、改制跳转、国策跳转、事件弹窗、仪式
    document.getElementById('btnRepelRaid').addEventListener('click', repelRaidClick);
    document.getElementById('btnFestival').addEventListener('click', triggerFestival);
    document.getElementById('btnRecruitGold').addEventListener('click', hireMercenaries);
    document.getElementById('btnHireMercs').addEventListener('click', hireMercenaries);
    document.getElementById('btnDeclareUnification').addEventListener('click', declareUnification);
    document.getElementById('btnJumpGov').addEventListener('click', () => switchTab('civic'));
    const btnJumpDoc = document.getElementById('btnJumpDoctrine');
    if (btnJumpDoc) {
      btnJumpDoc.addEventListener('click', () => {
        switchTab('civic');
        const sec = document.getElementById('doctrinesSection');
        if (sec) sec.scrollIntoView({ behavior: 'smooth', block: 'center' });
      });
    }
    const btnEvPill = document.getElementById('btnEventPill');
    if (btnEvPill) btnEvPill.addEventListener('click', openEventModal);
    const btnDisEv = document.getElementById('btnDismissEvent');
    if (btnDisEv) btnDisEv.addEventListener('click', closeEventModal);
    document.getElementById('btnOpenCeremony').addEventListener('click', openCeremonyModal);

    // 静态顶栏 / 手动采掘 / 双轴高炉 / 轮机切换悬浮详卡
    bindHover(document.getElementById('clockWeatherBadge'), 'hdr:season', () => {
      const prof = getProfile();
      const s = getSeason();
      const w = getWeather();
      return {
        title: `${prof.isAquatic ? s.oceanBadge : s.badge}`,
        tag: `第 ${getDayInSeason()}/${DATA.DAYS_PER_SEASON} 天 · ${prof.isAquatic ? w.oceanName : w.landName}`,
        desc: prof.isAquatic ? s.oceanDesc : s.desc,
        extra: '四季连续流转（每季约 100 秒），平滑演替光影与生态'
      };
    });
    bindHover(document.getElementById('moraleBadge'), 'hdr:morale', () => {
      const r = lastRates || computeRates();
      return {
        title: `士气 ${r.morale.value}% / 上限 ${r.morale.max}%`,
        tag: `全局效率 ×${r.morale.prodMult.toFixed(2)}`,
        desc: r.morale.breakdown,
        extra: '正士气按上限封顶后再扣除重税/劳工/驻军压力'
      };
    });
    bindHover(document.getElementById('powerHeaderBadge'), 'hdr:power', () => {
      const p = computePowerState();
      return {
        title: `机械动力网格 ${p.powerUsed} / ${p.powerProd} MW`,
        tag: p.powerDemand > p.powerProd ? '负荷超出 · 逆序降级' : `余量 ${p.powerFree} MW`,
        desc: `轮机动力 ${p.millPowerSlots * 2} MW · ${getBldName('steam_boiler')} ${p.activeBoilers * p.mwPerBoiler} MW · 奇观 ${p.wonderMW} MW`,
        extra: '可在「高炉与岗位」页切换轮机分配与四大动力模块'
      };
    });
    bindHover(document.getElementById('govHeaderBadge'), 'hdr:gov', () => {
      const gv = getGovView(state.gov);
      return {
        title: gv.name,
        tag: '当前执政政体',
        lines: [`▲ ${gv.pros}`, `▼ ${gv.cons}`],
        extra: '可在政体面板自由改制'
      };
    });

    bindHover(document.getElementById('furnaceWoodRow'), 'fur:wood', () => {
      const fs = (lastRates || computeRates()).furnace;
      return {
        title: `${getResName('lumber')}供能槽`,
        tag: `已配 ${state.furnace.woodSlots} / ${fs.totalFurnaces} 炉`,
        desc: `每槽消耗 ${fs.woodBurnPerSlot.toFixed(2)} ${getResName('lumber')}/s，提供常规高炉炉效。`,
        extra: '燃料不足时优先保障铁矿增幅槽，再供精钢冶炼槽'
      };
    });
    bindHover(document.getElementById('furnaceCoalRow'), 'fur:coal', () => {
      const fs = (lastRates || computeRates()).furnace;
      const pct = state.techs.hot_blast_stove ? 12 : 8;
      return {
        title: `${getResName('coal')}供能槽`,
        tag: `已配 ${state.furnace.coalSlots} / ${fs.totalFurnaces} 炉`,
        desc: `每槽仅耗 ${fs.coalBurnPerSlot.toFixed(2)} ${getResName('coal')}/s，且额外提供 +${pct}% 高炉炉效。`,
        extra: `当前高炉综合炉效 ×${fs.coalEffMult.toFixed(2)}`
      };
    });
    bindHover(document.getElementById('furnaceIronRow'), 'fur:iron', () => {
      const fs = (lastRates || computeRates()).furnace;
      return {
        title: `${getResName('iron_ore')}增幅模式`,
        tag: `运行 ${fs.activeIronSlots} / ${state.furnace.ironModeSlots} 炉`,
        desc: `每座运转中的高炉加法提升全境 ${getResName('iron_ore')} 产量 +${Math.round(fs.perIronBoost * fs.coalEffMult * 100)}%。`,
        extra: `当前综合增幅 ×${fs.furnaceIronMult.toFixed(2)}（缺燃料时优先保障）`
      };
    });
    bindHover(document.getElementById('furnaceSteelRow'), 'fur:steel', () => {
      const fs = (lastRates || computeRates()).furnace;
      return {
        title: `${getResName('steel')}冶炼模式`,
        tag: `运行 ${fs.activeSteelSlots} / ${state.furnace.steelModeSlots} 炉`,
        desc: `每槽严格消耗 2.0 ${getResName('iron_ore')}/s + 0.35 ${getResName('coal')}/s（另计燃料）→ 稳定产出 ${(fs.steelPerSlot || 1).toFixed(2)} ${getResName('steel')}/s。`,
        extra: '绝不凭空造钢；原料或燃料不足时自动按槽节流'
      };
    });
    bindHover(document.getElementById('millSwitcherRow'), 'pwr:mills', () => {
      const p = computePowerState();
      return {
        title: `${getBldName('watermill_estate')} 模式切换`,
        tag: `磨粮 ${p.millGrindSlots} · 动力 ${p.millPowerSlots}`,
        desc: `切入动力模式每座稳定输出 +2 MW 驱动四大机械模块；留作加工模式提升 ${getJobName('farmer')} 产出 +5%/座。`,
        extra: `当前动力总输出 ${p.powerProd} MW`
      };
    });

    // 税率滑块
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
        const evM = document.getElementById('eventModal');
        if (evM && !evM.classList.contains('hidden')) {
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
          b.classList.toggle('bg-slate-800', on);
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
          x.classList.toggle('bg-slate-800', on);
          x.classList.toggle('text-white', on);
          x.classList.toggle('font-semibold', on);
          x.classList.toggle('bg-white', !on);
          x.classList.toggle('text-stone-700', !on);
        });
        renderQuickTab();
      });
    });
    document.getElementById('btnQuickStart').addEventListener('click', () => {
      startNewEmpire({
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
        const norm = normalizeIronOrigin(parsed, 'prior_code');
        if (!norm) {
          msg.textContent = '无法识别其中的物种信息，请确认粘贴了完整的第 2、1 或 0 时代档案码。';
          return;
        }
        msg.textContent = `解析成功：【${norm.speciesName}】（${norm.habitatName}），正在载入...`;
        startNewEmpire(norm);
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
        document.getElementById('saveFeedback').textContent = '铁器存档码已复制到剪贴板！';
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
        document.getElementById('saveFeedback').textContent = '导入失败：不是有效的铁器时代存档码。';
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
      showToast('已重置当前铁器帝国进度');
    });

    // 收官仪式弹窗
    document.getElementById('btnContinueSandbox').addEventListener('click', () => {
      const m = document.getElementById('ceremonyModal');
      m.classList.add('hidden');
      m.classList.remove('flex');
    });
    document.getElementById('btnCopyEra3Seed').addEventListener('click', () => {
      const res = state.era3Result || buildEra3Result();
      copyText(encodeJsonBase64(res)).then(() => {
        document.getElementById('ceremonyFeedback').textContent = '工业时代传承档案码已复制！已同步写入 starfire_era3_handoff。';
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
  // 19. 调试与测试预设接口（window.STARFIRE_IRON_DEBUG & window.__iron）
  // =========================================================================
  function loadPreset(presetName, speciesId, habitatId) {
    const spId = speciesId || state.origin.speciesId || 'homo_sapiens';
    const habId = habitatId || state.origin.habitat || SHARED.getRecommendedHabitat(spId);
    const imprints = state.origin.imprints && state.origin.imprints.length ? state.origin.imprints : ['fluid_membrane', 'heterotrophy'];
    state = createFreshState({ speciesId: spId, habitat: habId, imprints, crisesSurvived: ['oxygen', 'snowball'], source: 'preset' });
    cachedOriginSig = '';

    if (presetName === 'industrial') {
      const techs = [
        'bloomery_iron', 'iron_plough', 'coal_prospecting', 'wrought_forging', 'waterwheel_drive', 'imperial_roads', 'iron_infantry', 'mint_reform',
        'water_trip_hammer', 'imperial_postal_relay',
        'blast_furnace_tech', 'steel_carburizing', 'pozzolan_cement', 'iron_rebar', 'mechanical_gears', 'lumber_sawmill', 'grand_harbor_tech',
        'provincial_governor', 'civic_republic', 'glass_blowing', 'arched_aqueduct', 'standard_iron_coinage', 'geological_cartography'
      ];
      for (const id of techs) state.techs[id] = true;
      state.buildings = Object.assign(createZeroBuildings(), {
        stone_townhouse: 5, grand_insula: 2, watermill_estate: 4, mechanized_farm: 4, iron_silo: 2,
        iron_mine: 4, coal_mine: 4, blast_furnace: 3, cement_mill: 2, glass_foundry: 2,
        imperial_mint: 2, grand_port: 2, iron_fortress: 2
      });
      state.furnace = { woodSlots: 0, coalSlots: 3, ironModeSlots: 2, steelModeSlots: 1 };
      state.power = { millPowerSlots: 3, enabled: { mines: true, cement: true, craft: true, academy: true } };
      state.gov = 'guild_commonwealth';
      state.taxRate = 25;
      state.pop = Math.min(getPopCap(), 34);
      state.peakPop = state.pop;
      state.jobs = Object.assign(createZeroJobs(), {
        farmer: 5, lumberjack: 4, iron_miner: 5, coal_miner: 4, furnace_op: 4, cement_worker: 3, artisan: 3, banker: 2, scholar: 2, soldier: 2
      });
      syncPopIntegrity();
      state.resources = { food: 950, lumber: 820, stone: 900, iron_ore: 640, coal: 480, gold: 1450, knowledge: 560 };
      state.crafts = { iron: 65, steel: 42, cement: 58, glass: 34 };
      state.totalDays = 68;
    } else if (presetName === 'wonder') {
      for (const t of DATA.TECHS) {
        if (t.id !== 'dawn_of_steam') state.techs[t.id] = true;
      }
      state.buildings = Object.assign(createZeroBuildings(), {
        stone_townhouse: 7, grand_insula: 6, watermill_estate: 6, mechanized_farm: 6, iron_silo: 6,
        iron_mine: 6, coal_mine: 6, blast_furnace: 5, cement_mill: 4, glass_foundry: 4,
        grand_academy: 10, observatory: 7, imperial_mint: 7, grand_port: 6,
        iron_fortress: 3, field_hospital: 3, printing_hall: 7, steam_boiler: 2
      });
      state.furnace = { woodSlots: 0, coalSlots: 5, ironModeSlots: 2, steelModeSlots: 3 };
      state.power = { millPowerSlots: 4, enabled: { mines: true, cement: true, craft: true, academy: true } };
      state.gov = 'federation';
      state.taxRate = 20;
      state.wonderStage = 3;
      for (const p of DATA.PROVINCES) {
        state.provinces[p.id].status = 'annexed';
        state.provinces[p.id].hstl = 0;
      }
      state.unified = true;
      state.pop = Math.min(getPopCap(), 76);
      state.peakPop = state.pop;
      state.jobs = Object.assign(createZeroJobs(), {
        farmer: 10, lumberjack: 6, iron_miner: 10, coal_miner: 9, furnace_op: 6, cement_worker: 6, artisan: 7, banker: 6, scholar: 12, soldier: 4
      });
      syncPopIntegrity();
      state.resources = { food: 2600, lumber: 2400, stone: 3200, iron_ore: 2200, coal: 2400, gold: 18000, knowledge: 28000 };
      state.crafts = { iron: 260, steel: 2200, cement: 460, glass: 340 };
      state.totalDays = 240;
    } else if (presetName === 'steam') {
      for (const t of DATA.TECHS) state.techs[t.id] = true;
      state.buildings = Object.assign(createZeroBuildings(), {
        stone_townhouse: 7, grand_insula: 6, watermill_estate: 6, mechanized_farm: 6, iron_silo: 6,
        iron_mine: 6, coal_mine: 6, blast_furnace: 5, cement_mill: 4, glass_foundry: 4,
        grand_academy: 10, observatory: 8, imperial_mint: 7, grand_port: 6,
        iron_fortress: 3, field_hospital: 3, printing_hall: 7, steam_boiler: 2
      });
      state.furnace = { woodSlots: 0, coalSlots: 5, ironModeSlots: 2, steelModeSlots: 3 };
      state.power = { millPowerSlots: 4, enabled: { mines: true, cement: true, craft: true, academy: true } };
      state.gov = 'federation';
      state.taxRate = 20;
      state.wonderStage = 4;
      for (const p of DATA.PROVINCES) {
        state.provinces[p.id].status = 'annexed';
        state.provinces[p.id].hstl = 0;
      }
      state.unified = true;
      state.pop = Math.min(getPopCap(), 80);
      state.peakPop = state.pop;
      state.era3Completed = true;
      state.era3Result = buildEra3Result();
      state.totalDays = 300;
    }

    syncFurnaceSlots();
    syncPowerSlots();
    syncPopIntegrity();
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
    hoveredFn = null;
    renderAllPanels(true);
    setHoverBox(null);
    const sc = document.getElementById('tabContentScroll');
    if (sc) sc.scrollTop = 0;
    return state;
  }

  const DEBUG_API = {
    state: () => state,
    mods: () => getMods(),
    profile: () => getProfile(),
    rates: () => lastRates || computeRates(),
    getPowerState: computePowerState,
    getResourceCap,
    getQueueCap,
    getMaxQueue,
    computeCraftYieldMult,
    getTechCost,
    getBuildingCost,
    getWonderStageCost,
    computeArmyPower,
    getAvailableArmyPower,
    getTotalLockedSoldiers,
    getIntegratedProvinceCount,
    getTradeRouteCap,
    getUsedTradeRoutes,
    startWith(speciesId, habitatId, imprints) {
      startNewEmpire({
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
    adjustFurnaceFuel,
    adjustFurnaceOutput,
    applyFurnacePreset,
    adjustMillPowerSlots,
    togglePowerModule,
    setTaxRate,
    selectGovernment,
    selectDoctrine,
    triggerEvent,
    openEventModal,
    closeEventModal,
    resolveEventChoice,
    setSeasonProgress: (v) => {
      state.seasonProgress = (((Number(v) || 0) % 4) + 4) % 4;
      refreshFastUI();
      return state.seasonProgress;
    },
    marketTrade,
    adjustTradeRoute,
    clearTradeRoute,
    spyProvince,
    raidProvince,
    occupyProvince,
    annexProvince,
    purchaseProvince,
    declareUnification,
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

  window.STARFIRE_IRON_DEBUG = DEBUG_API;
  window.__iron = DEBUG_API;

  // =========================================================================
  // 20. 启动入口（支持 ?from=era2 衔接、离线追赶与 100ms 持久 DOM 刷新）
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
    const fromEra2 = params.get('from') === 'era2';
    const loaded = loadSavedGame();

    if (fromEra2) {
      const handoff = detectPriorOrigin();
      if (handoff && (!loaded || state.origin.speciesId !== handoff.speciesId)) {
        renderAllPanels(true);
        openStartModal(loaded, 'inherit');
      } else if (handoff && !loaded) {
        startNewEmpire(handoff);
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
        provinces: state.provinces,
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

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
