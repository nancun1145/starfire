// 星火 · 第 1 时代（石器时代）核心模拟循环、持久 DOM 界面、存档与事件系统
(function () {
  'use strict';

  const SHARED = window.STARFIRE_SHARED;
  const DATA = window.STARFIRE_STONE_DATA;
  const SCENE = window.STARFIRE_STONE_SCENE;

  const SAVE_KEY = 'starfire_era1_v1';
  const ERA0_HANDOFF_KEY = 'starfire_era0_handoff';
  const ERA0_SAVE_KEY = 'starfire_era0_v5';
  const ERA1_HANDOFF_KEY = 'starfire_era1_handoff';
  const SAVE_VERSION = 1;

  // =========================================================================
  // 1. 轻量合成音效引擎（与第 0 时代保持统一听感）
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
    tap(freq = 440, dur = 0.055, type = 'triangle', vol = 0.038) {
      const ctx = this.ensure();
      if (!ctx) return;
      const t = ctx.currentTime;
      const osc = ctx.createOscillator();
      const g = ctx.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freq, t);
      osc.frequency.exponentialRampToValueAtTime(freq * 1.15, t + dur);
      g.gain.setValueAtTime(vol, t);
      g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      osc.connect(g);
      g.connect(ctx.destination);
      osc.start(t);
      osc.stop(t + dur);
    },
    chord() {
      [392, 493.88, 587.33, 783.99].forEach((f, i) => {
        setTimeout(() => this.tap(f, 0.16, 'triangle', 0.04), i * 55);
      });
    },
    alert() {
      [310, 240].forEach((f, i) => {
        setTimeout(() => this.tap(f, 0.15, 'square', 0.025), i * 110);
      });
    }
  };

  // =========================================================================
  // 2. 状态结构与存档编码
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

  function createFreshState(origin) {
    const norm = SHARED.normalizeOrigin(origin) || SHARED.normalizeOrigin({ speciesId: 'homo_sapiens', habitat: 'valley' });
    const prof = DATA.getTribeProfile(norm);
    return {
      version: SAVE_VERSION,
      started: true,
      origin: norm,
      resources: { food: 12, lumber: 6, stone: 0, furs: 0, knowledge: 0, copper: 0 },
      crafts: { tools: 0, rope: 0, brick: 0 },
      buildings: createZeroBuildings(),
      techs: {},
      pop: 0,
      popProgress: 0,
      peakPop: 0,
      jobs: createZeroJobs(),
      defaultJob: 'idle',
      crafterFocus: 'auto', // 'auto' | 'tools' | 'rope' | 'brick'
      queue: [],
      queueTimer: 0,
      totalDays: 1,
      dayTimer: 0,
      dayCycle: 0.14, // 白昼清晨开局
      weatherId: 'sunny',
      weatherTimer: 0,
      festivalTimer: 0,
      festivalCooldown: 0,
      fireStokeTimer: 0,
      canalBoostTimer: 0,
      granaryAirTimer: 0,
      douseBonusTimer: 0,
      raid: { phase: 'none', id: '', name: '', zone: 'river', power: 0, manualHits: 0, remaining: 0, maxTime: 0, sprite: '', nextIn: 140 },
      scout: { active: false, missionId: '', name: '', remaining: 0, duration: 0 },
      era1Completed: false,
      era1Result: null,
      ceremonyShown: false,
      logs: [
        {
          id: 1,
          day: 1,
          cat: 'milestone',
          text: prof.isAquatic
            ? `🌊 【${norm.speciesName}】抵达${norm.habitatName}，在${DATA.getZoneDisplayName('hearth', { techs: {} }, prof)}扎下第一座海底营地！先${prof.manualLabels.food}、${prof.manualLabels.lumber}，研究「${DATA.getTechDisplay(DATA.TECH_BY_ID.club, prof).name}」。`
            : `🔥 【${norm.speciesName}】抵达${norm.habitatName}，在${DATA.getZoneDisplayName('hearth', { techs: {} }, prof)}扎下第一座石器营地！先${prof.manualLabels.food}、${prof.manualLabels.lumber}，研究「${DATA.getTechDisplay(DATA.TECH_BY_ID.club, prof).name}」。`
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
  let bulkMult = 1; // 1 | 5 | 10 | 'max'
  let speedMult = 1; // 1 | 2 | 5
  let paused = false;
  let queueMode = false;
  let logFilter = 'all';
  let badgesVisible = true;
  let stageExpanded = false;
  let hoveredKey = null;
  let hoveredFn = null;
  let lastRates = null;

  // 持久 DOM 签名缓存（杜绝高频整块重写 DOM）
  const sig = {
    baseRes: '',
    craftRes: '',
    quickTech: '',
    buildings: '',
    jobs: '',
    crafterFocus: '',
    scout: '',
    techTree: '',
    traits: '',
    queue: '',
    logs: '',
    zoneNav: ''
  };

  function originSig(o) {
    if (!o) return '';
    return `${o.speciesId}|${o.habitat}|${(o.imprints || []).join(',')}|${(o.crisesSurvived || []).join(',')}`;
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
    if (abs >= 10) return Number(n.toFixed(1)).toString();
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
    if (br) return br.defaultName;
    const cr = DATA.CRAFT_RES_BY_ID[resId];
    return cr ? cr.defaultName : resId;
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
    if (bldId === 'farm' && p.useCompost) return '自动堆肥产粮（无需农民）';
    if (bldId === 'farm' && p.useSmokehouse) return '肉食防腐 · 强化渔猎产出';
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

  function getScoutView(mission) {
    return DATA.getScoutDisplay(mission, getProfile());
  }

  function isBaseResUnlocked(resId) {
    if (resId === 'food' || resId === 'lumber') return true;
    if (resId === 'stone') return !!state.techs.bone_tools;
    if (resId === 'knowledge') return !!state.techs.sundial;
    if (resId === 'furs') return !!state.techs.cordage;
    if (resId === 'copper') return !!state.techs.prospecting;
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
  // 3. 确定性数值公式（库容、人口、士气、成本、产出）
  // =========================================================================
  function getResourceCap(resId) {
    const def = DATA.BASE_RES_BY_ID[resId];
    if (!def) return Infinity;
    const mods = getMods();
    const b = state.buildings;
    let cap = def.baseCap;
    if (resId === 'food') {
      cap += (b.granary || 0) * 450;
    } else if (resId === 'lumber') {
      cap += (b.lumber_camp || 0) * 120 + (b.shed || 0) * 140;
    } else if (resId === 'stone') {
      cap += (b.quarry_pit || 0) * 120 + (b.shed || 0) * 140;
    } else if (resId === 'furs') {
      cap += (b.shed || 0) * 90 + (b.hunting_camp || 0) * 45;
    } else if (resId === 'knowledge') {
      cap += (b.elder_circle || 0) * 160;
    } else if (resId === 'copper') {
      cap += (b.copper_mine || 0) * 120 + (b.shed || 0) * 80;
    }
    if (state.techs.pottery) cap *= 1.30;
    cap *= mods.capMult;
    if (resId === 'knowledge') cap *= mods.knowledgeCapMult;
    return Math.round(cap);
  }

  function getPopCap() {
    const houses = state.buildings.housing || 0;
    if (houses <= 0) return 0;
    const mods = getMods();
    const raw = houses * 2 * mods.housingCapMult;
    return Math.max(2, Math.round(raw));
  }

  function getJobCap(jobId) {
    const j = DATA.JOB_BY_ID[jobId];
    if (!j) return 0;
    if (j.uncapped) return Infinity;
    if (!j.capBuilding) return 0;
    return (state.buildings[j.capBuilding] || 0) * (j.capPerBld || 1);
  }

  function isJobVisible(jobId) {
    const j = DATA.JOB_BY_ID[jobId];
    const p = getProfile();
    if (!j) return false;
    if (jobId === 'farmer' && p.hideFarmer) return false;
    return !!state.techs[j.unlockTech];
  }

  function getQueueCap() {
    return 5 + (getMods().queueCapBonus || 0);
  }

  function getSeason() {
    const idx = Math.floor(((state.totalDays - 1) / DATA.DAYS_PER_SEASON)) % DATA.SEASONS.length;
    return DATA.SEASONS[idx];
  }

  function getDayInSeason() {
    return ((state.totalDays - 1) % DATA.DAYS_PER_SEASON) + 1;
  }

  function getWeather() {
    return DATA.WEATHERS[state.weatherId] || DATA.WEATHERS.sunny;
  }

  function isNightTime() {
    return (state.dayCycle || 0) >= 0.62;
  }

  function computeMorale() {
    const mods = getMods();
    const prof = getProfile();
    const weather = getWeather();
    const b = state.buildings;

    const parts = [];
    let total = 100;
    parts.push('基础 100%');

    if (mods.moraleBonus) {
      total += mods.moraleBonus;
      parts.push(`特质 ${mods.moraleBonus > 0 ? '+' : ''}${mods.moraleBonus}%`);
    }
    if (state.techs.fire) {
      total += 10;
      parts.push(`${prof.isAquatic ? '热泉保暖' : '篝火温暖'} +10%`);
    }
    if (state.fireStokeTimer > 0) {
      total += 6;
      parts.push(`${prof.isAquatic ? '热泉涌暖' : '火塘旺盛'} +6%`);
    }
    if (state.douseBonusTimer > 0) {
      total += 4;
      parts.push(`${prof.isAquatic ? '疏通海流' : '扑灭林火'} +4%`);
    }
    if ((b.totem || 0) > 0) {
      const tb = b.totem * 10;
      total += tb;
      parts.push(`${getBldName('totem')} +${tb}%`);
    }
    if (state.festivalTimer > 0) {
      total += 18;
      parts.push(`${prof.isAquatic ? '丰潮庆典' : '丰收祭典'} +18%`);
    }

    // 天气士气（水栖免疫降雨/暴雨士气减益）
    let wMod = weather.moraleMod || 0;
    if (prof.isAquatic && weather.isWet && wMod < 0) wMod = 0;
    if (wMod < 0) wMod = Math.round(wMod * mods.weatherPenaltyMult);
    if (wMod !== 0) {
      total += wMod;
      const wName = prof.isAquatic ? weather.oceanName : weather.landName;
      parts.push(`${wName} ${wMod > 0 ? '+' : ''}${wMod}%`);
    }

    // 高人口轻微拥挤压力（节肢类群减半）
    if (state.pop > 14) {
      const pen = Math.floor((state.pop - 14) * 1.5 * mods.overcrowdMoralePenaltyMult);
      if (pen > 0) {
        total -= pen;
        parts.push(`人多拥挤 -${pen}%`);
      }
    }

    const maxMorale = 120 + (b.totem || 0) * 4 + (state.festivalTimer > 0 ? 15 : 0);
    const clamped = Math.max(50, Math.min(maxMorale, Math.round(total)));
    const prodMult = clamped < 100 ? clamped / 100 : 1 + (clamped - 100) / 200;
    return { value: clamped, max: maxMorale, prodMult, breakdown: parts.join(' · ') };
  }

  function getBuildingCost(bldId, level) {
    const def = DATA.BUILDING_BY_ID[bldId];
    if (!def) return {};
    const mods = getMods();
    const lv = typeof level === 'number' ? level : (state.buildings[bldId] || 0);
    const scale = Math.max(1.06, def.costScale + mods.costScaleDelta);
    const factor = Math.pow(scale, lv);
    const cost = {};
    for (const [k, v] of Object.entries(def.baseCost)) {
      let val = v * factor * mods.buildCostMult;
      if (k === 'stone') val *= mods.stoneBuildCostMult;
      if (def.fireRelated) val *= mods.fireSmeltCostMult;
      cost[k] = Math.max(1, Math.round(val));
    }
    return cost;
  }

  function getBulkBuildingCost(bldId, mult) {
    const lv0 = state.buildings[bldId] || 0;
    let count = 1;
    if (mult === 'max') {
      // 最多算到能买起的件数（至少显示 1 件的价格）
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
    } else {
      count = Math.max(1, Number(mult) || 1);
      const total = {};
      for (let i = 0; i < count; i++) {
        const c = getBuildingCost(bldId, lv0 + i);
        for (const [k, v] of Object.entries(c)) total[k] = (total[k] || 0) + v;
      }
      return { count, cost: total };
    }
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
        return `缺少「${getResName(k)}」（需手动采集或派人生产）`;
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

  function computeGuardPower() {
    const mods = getMods();
    const guards = state.jobs.guard || 0;
    const palisade = state.buildings.palisade || 0;
    const base = guards * 10 * (1 + palisade * 0.25) + palisade * 4;
    return Math.round(base * mods.guardPowerMult);
  }

  function computeRates() {
    const mods = getMods();
    const prof = getProfile();
    const season = getSeason();
    const weather = getWeather();
    const night = isNightTime();
    const b = state.buildings;
    const j = state.jobs;
    const morale = computeMorale();

    // 环境总产出系数
    let envMult = 1.0;
    if (night) {
      envMult *= mods.nightProdMult;
    } else if (weather.isSunny) {
      envMult *= mods.sunnyDayProdMult;
    }
    // 天气对全局产出影响
    let wDelta = (weather.prodMult || 1) - 1;
    if (weather.id === 'snow' && mods.snowImmune) wDelta = 0;
    if (weather.isDrought && mods.droughtImmune) wDelta = 0;
    if (wDelta < 0) wDelta *= mods.weatherPenaltyMult;
    envMult *= (1 + wDelta);

    if (weather.isWet) envMult *= mods.rainProdMult;
    if (weather.id === 'cloudy' || weather.isWet || weather.isCold) envMult *= mods.cloudyRainProdMult;
    if (season.summerHeat && mods.summerProdBonus) envMult *= (1 + mods.summerProdBonus);
    if (season.winterCold && !mods.winterImmune) {
      const baseCold = mods.winterExtraCold ? 0.14 : 0.08;
      envMult *= Math.max(0.55, 1 - baseCold * mods.winterPenaltyMult);
    }

    const globalBase = mods.allProdMult * morale.prodMult * envMult;

    // 食物季节系数（灌溉水渠显著缓解干旱）
    let seasonFoodMult = season.foodMult;
    if (season.winterCold) {
      if (mods.winterImmune) {
        seasonFoodMult = 1.0;
      } else {
        const drop = (1 - season.foodMult) * mods.winterPenaltyMult;
        seasonFoodMult = Math.max(0.45, 1 - drop);
      }
    }
    if (weather.isDrought && !mods.droughtImmune) {
      const irrMit = Math.min(0.85, (b.irrigation || 0) * 0.35);
      seasonFoodMult *= (1 - 0.18 * (1 - irrMit));
    }

    const prod = { food: 0, lumber: 0, stone: 0, furs: 0, knowledge: 0, copper: 0 };
    const drain = { food: 0, lumber: 0, stone: 0, furs: 0, knowledge: 0, copper: 0 };
    const crafts = { tools: 0, rope: 0, brick: 0 };

    // 1. 闲置人口：常规采果拾柴；狼族自动转打猎！
    const idleN = j.idle || 0;
    if (idleN > 0) {
      if (mods.idleAutoHunt) {
        prod.food += idleN * 1.25 * mods.huntMult * mods.foodMult * globalBase;
        if (isBaseResUnlocked('furs')) {
          prod.furs += idleN * 0.32 * mods.huntMult * mods.fursMult * globalBase;
        }
      } else {
        prod.food += idleN * 0.55 * mods.foodMult * globalBase;
        prod.lumber += idleN * 0.35 * mods.lumberMult * globalBase;
      }
    }

    // 2. 食物区（农田 / 腐木菌床堆肥 / 烟熏狩猎架）
    const irrBonus = (1 + (b.irrigation || 0) * 0.35) * (state.canalBoostTimer > 0 ? 1.25 : 1.0);
    if (prof.useCompost) {
      // 真菌：无需农民，每座腐木菌床自动分解少量木屑/落叶产粮
      const beds = b.farm || 0;
      if (beds > 0) {
        const needLum = beds * 0.22;
        const hasLum = state.resources.lumber > 1 || (j.lumberjack || 0) > 0;
        if (hasLum) drain.lumber += needLum;
        const eff = hasLum ? 1.0 : 0.62;
        prod.food += beds * 2.45 * eff * irrBonus * mods.compostMult * mods.foodMult * seasonFoodMult * globalBase;
      }
    } else if (prof.useSmokehouse) {
      // 食肉类：烟熏猎手 + 烟熏狩猎架加成
      const farmB = b.farm || 0;
      const farmerN = j.farmer || 0;
      const smokeBonus = 1 + farmB * 0.18;
      prod.food += (farmerN * 1.55 * smokeBonus + farmB * 0.55) * irrBonus * mods.farmMult * mods.huntMult * 0.92 * mods.foodMult * seasonFoodMult * globalBase;
      if (isBaseResUnlocked('furs') && farmerN > 0) {
        prod.furs += farmerN * 0.24 * mods.huntMult * mods.fursMult * globalBase;
      }
    } else {
      // 常规农田与农民
      const farmB = b.farm || 0;
      const farmerN = j.farmer || 0;
      const farmBonus = 1 + farmB * 0.20;
      prod.food += (farmerN * 1.65 * farmBonus + farmB * 0.60) * irrBonus * mods.farmMult * mods.foodMult * seasonFoodMult * globalBase;
    }

    // 3. 伐木工 / 采藻工
    const lumN = j.lumberjack || 0;
    const lumBonus = 1 + (b.lumber_camp || 0) * 0.12;
    prod.lumber += lumN * 1.38 * lumBonus * mods.lumberMult * globalBase;

    // 4. 石工（解锁探矿后兼采表层铜矿；地衣族石工顺带溶石成土产粮！）
    const quarryN = j.quarry || 0;
    const quarryBonus = 1 + (b.quarry_pit || 0) * 0.12;
    if (isBaseResUnlocked('stone')) {
      prod.stone += quarryN * 1.22 * quarryBonus * mods.quarryMult * globalBase;
      if (mods.sappyStoneRate > 0 && state.pop > 0) {
        prod.stone += mods.sappyStoneRate * (1 + state.pop * 0.12) * globalBase;
      }
      if (mods.stoneToFoodBonus && quarryN > 0) {
        prod.food += quarryN * 0.42 * mods.foodMult * globalBase;
      }
    }
    if (isBaseResUnlocked('copper')) {
      const kilnCopperMult = 1 + (b.kiln || 0) * 0.25;
      prod.copper += (quarryN * 0.26 + (b.copper_mine || 0) * 1.25) * kilnCopperMult * mods.copperMult * globalBase;
    }

    // 5. 渔猎手
    const huntN = j.hunter || 0;
    const huntBldBonus = 1 + (b.hunting_camp || 0) * 0.12 + (prof.useSmokehouse ? (b.farm || 0) * 0.12 : 0);
    if (huntN > 0) {
      prod.food += huntN * 1.95 * huntBldBonus * mods.huntMult * mods.foodMult * globalBase;
      if (isBaseResUnlocked('furs')) {
        prod.furs += huntN * 0.82 * huntBldBonus * mods.huntMult * mods.fursMult * globalBase;
      }
    }

    // 6. 守卫（除防卫外，平时巡猎产出食物与毛皮）
    const guardN = j.guard || 0;
    if (guardN > 0) {
      prod.food += guardN * 0.78 * mods.huntMult * mods.foodMult * globalBase;
      if (isBaseResUnlocked('furs')) {
        prod.furs += guardN * 0.34 * mods.huntMult * mods.fursMult * globalBase;
      }
    }

    // 7. 学者与日晷基线知识
    if (isBaseResUnlocked('knowledge')) {
      const schN = j.scholar || 0;
      const oralMult = state.techs.oral_tradition ? 1.20 : 1.0;
      prod.knowledge += (0.42 + schN * 1.20) * oralMult * mods.knowledgeMult * globalBase;
    }

    // 8. 人口吃粮与粮仓腐败
    let consumePerPop = 0.42 * mods.foodConsumeMult;
    if (state.techs.fire) consumePerPop *= 0.85;
    if (weather.isSunny && !night) consumePerPop *= mods.sunnyFoodConsumeMult;
    if (weather.isDrought) consumePerPop *= mods.droughtFoodConsumeMult;
    const foodConsume = state.pop * consumePerPop;

    let spoilRate = 0.0038 * mods.spoilageMult;
    if ((b.granary || 0) >= 1) {
      spoilRate *= 0.50 * Math.pow(0.84, Math.max(0, (b.granary || 0) - 1));
    }
    if (prof.useSmokehouse && (b.farm || 0) > 0) {
      spoilRate *= Math.pow(0.82, Math.min(5, b.farm));
    }
    if (state.granaryAirTimer > 0) {
      spoilRate *= 0.50;
    }
    const foodSpoil = state.resources.food > 28 ? (state.resources.food - 20) * spoilRate : 0;
    drain.food += foodConsume + foodSpoil;

    // 缺粮检测：食物见底且净产出为负 -> 非食物产出 -50%
    const starving = state.pop > 0 && state.resources.food <= 0.05 && (prod.food - drain.food) < 0;
    if (starving) {
      prod.lumber *= 0.5;
      prod.stone *= 0.5;
      prod.furs *= 0.5;
      prod.knowledge *= 0.5;
      prod.copper *= 0.5;
    }

    // 9. 工匠自动打造（消耗原材料，产出无上限成品）
    const crafterN = j.crafter || 0;
    const unlockedCrafts = DATA.CRAFT_RESOURCES.filter(c => isCraftUnlocked(c.id));
    if (crafterN > 0 && unlockedCrafts.length > 0 && !starving) {
      const wsMult = 1 + (b.workshop || 0) * 0.12;
      const targets = (state.crafterFocus !== 'auto' && isCraftUnlocked(state.crafterFocus))
        ? [DATA.CRAFT_RES_BY_ID[state.crafterFocus]]
        : unlockedCrafts;
      const share = 1 / targets.length;
      for (const cr of targets) {
        let spMult = mods.craftMult;
        if (cr.id === 'tools') spMult *= mods.toolsCraftMult;
        if (cr.id === 'rope') spMult *= mods.ropeCraftMult;
        if (cr.id === 'brick') spMult *= mods.brickCraftMult * (1 + (b.kiln || 0) * 0.25);
        const speed = crafterN * share * 0.22 * wsMult * spMult * globalBase;
        // 只有原材料充足（库存>15 或有正产出）才自动扣除原料打造
        let canFeed = true;
        for (const [rk, rv] of Object.entries(cr.recipe)) {
          const needPerSec = rv * speed;
          if ((state.resources[rk] || 0) < Math.max(4, needPerSec * 1.5) && (prod[rk] - drain[rk]) < needPerSec) {
            canFeed = false;
            break;
          }
        }
        if (canFeed) {
          for (const [rk, rv] of Object.entries(cr.recipe)) {
            drain[rk] += rv * speed;
          }
          crafts[cr.id] += speed;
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
      foodConsume,
      foodSpoil,
      envMult,
      globalBase
    };
  }

  // =========================================================================
  // 4. 日志、飘字与核心交互动作
  // =========================================================================
  function addLog(text, cat = 'info') {
    state.logs.unshift({
      id: state.nextLogId++,
      day: state.totalDays,
      cat,
      text
    });
    if (state.logs.length > 70) state.logs.length = 70;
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
    const clubBonus = state.techs.club ? 1.5 : 1.0;
    const boneBonus = state.techs.bone_tools ? 1.25 : 1.0;
    const click = mods.gatherClickMult;
    if (type === 'food') return Math.max(1, Math.round(2.4 * clubBonus * mods.foodMult * click));
    if (type === 'lumber') return Math.max(1, Math.round(2.2 * clubBonus * mods.lumberMult * click));
    if (type === 'stone') return Math.max(1, Math.round(2.2 * boneBonus * mods.quarryMult * click));
    if (type === 'hunt') return {
      food: Math.max(2, Math.round(3.6 * clubBonus * mods.huntMult * mods.foodMult * click)),
      furs: isBaseResUnlocked('furs') ? Math.max(1, Math.round(1.6 * mods.huntMult * mods.fursMult * click)) : 0
    };
    return 1;
  }

  function doManualGather(type, zoneHint) {
    if (type === 'food') {
      const amt = getManualGain('food');
      addResource('food', amt);
      AudioFX.tap(510, 0.045, 'triangle', 0.032);
      SCENE.spawnInteractiveHint(zoneHint || 'farm', `+${amt} ${getResName('food')}`, '#bbf7d0');
    } else if (type === 'lumber') {
      const amt = getManualGain('lumber');
      addResource('lumber', amt);
      AudioFX.tap(390, 0.045, 'triangle', 0.034);
      SCENE.spawnInteractiveHint(zoneHint || 'forest', `+${amt} ${getResName('lumber')}`, '#fde68a');
    } else if (type === 'stone') {
      if (!isBaseResUnlocked('stone')) return;
      const amt = getManualGain('stone');
      addResource('stone', amt);
      AudioFX.tap(320, 0.05, 'triangle', 0.036);
      SCENE.spawnInteractiveHint(zoneHint || 'quarry', `+${amt} ${getResName('stone')}`, '#e7e5e4');
    } else if (type === 'hunt') {
      if (!state.techs.club) return;
      const gain = getManualGain('hunt');
      addResource('food', gain.food);
      let txt = `+${gain.food} ${getResName('food')}`;
      if (gain.furs > 0) {
        addResource('furs', gain.furs);
        txt += ` +${gain.furs} ${getResName('furs')}`;
      }
      AudioFX.tap(560, 0.05, 'triangle', 0.034);
      SCENE.spawnInteractiveHint(zoneHint || 'river', txt, '#fed7aa');
    }
    refreshFastUI();
  }

  function craftManual(craftId, times = 1) {
    const cr = DATA.CRAFT_RES_BY_ID[craftId];
    if (!cr || !isCraftUnlocked(craftId)) return false;
    const mods = getMods();
    let yieldPer = 1;
    if (craftId === 'tools') yieldPer *= mods.craftMult * mods.toolsCraftMult;
    if (craftId === 'rope') yieldPer *= mods.craftMult * mods.ropeCraftMult;
    if (craftId === 'brick') yieldPer *= mods.craftMult * mods.brickCraftMult;
    yieldPer = Math.max(1, Number(yieldPer.toFixed(2)));

    const maxAttempts = times === 'max' ? 50 : Math.max(1, Number(times) || 1);
    let made = 0;
    for (let i = 0; i < maxAttempts; i++) {
      if (!canAfford(cr.recipe)) break;
      spendCost(cr.recipe);
      addResource(craftId, yieldPer);
      made += yieldPer;
    }
    if (made > 0) {
      AudioFX.tap(580, 0.055, 'triangle', 0.038);
      SCENE.spawnInteractiveHint('hearth', `+${fmt(made)} ${getResName(craftId)}`, '#fef08a');
      refreshFastUI();
      return true;
    }
    return false;
  }

  function isTechAvailable(tech) {
    if (!tech || state.techs[tech.id]) return false;
    return (tech.prereqs || []).every(p => !!state.techs[p]);
  }

  function researchTech(techId) {
    const tech = DATA.TECH_BY_ID[techId];
    if (!tech || !isTechAvailable(tech)) return false;
    const cost = getTechCost(techId);
    if (!canAfford(cost)) return false;
    spendCost(cost);
    state.techs[techId] = true;
    const tv = getTechView(tech);
    const prof = getProfile();
    AudioFX.chord();
    addLog(`✨ 研究完成「${tv.name}」：${tv.effectTag}`, 'milestone');

    // 关键节点即时回馈（新区域开辟 + 篝火/热泉点亮 + 住所与青铜突破）
    const unlockedZone = DATA.TECH_UNLOCKS_ZONE && DATA.TECH_UNLOCKS_ZONE[techId];
    if (unlockedZone) {
      const zName = DATA.getZoneDisplayName(unlockedZone, state, prof);
      addLog(`🗺 新区域开辟！已发现「${zName}」，点击总览或顶栏即可进入！`, 'milestone');
      showToast(`🗺 新区域开辟！已发现「${zName}」`);
      if (SCENE.triggerZoneReveal) SCENE.triggerZoneReveal(unlockedZone);
    }
    if (techId === 'fire') {
      const hName = DATA.getZoneDisplayName('hearth', state, prof);
      addLog(prof.isAquatic
        ? `♨ 浅礁营地引通海底热泉，升级为「${hName}」！进入即可疏通热泉提振士气。`
        : `🔥 部落火种燃起，营地升级为「${hName}」！进入即可添柴旺火提振士气。`, 'milestone');
      showToast(prof.isAquatic ? `♨ 「${hName}」热泉已点亮！` : `🔥 「${hName}」篝火已燃起！`);
      if (SCENE.triggerZoneReveal) SCENE.triggerZoneReveal('hearth');
    } else if (techId === 'shelter' && state.buildings.housing === 0) {
      addLog(`🏠 现在建造首座「${getBldName('housing')}」，马上就能迎来第一批族人！`, 'milestone');
    } else if (techId === 'bronze_smelt') {
      addLog(prof.isAquatic
        ? `✨ ${tv.name}突破完成！建造首座「${getBldName('kiln')}」即可在海底提纯赤铜、举行石器时代收官仪式！`
        : `🔥 ${tv.name}技术突破！建造首座「${getBldName('kiln')}」即可点燃青铜曙光、举行石器时代收官仪式！`, 'milestone');
    }

    // 清理队列里已完成项
    state.queue = state.queue.filter(item => !(item.kind === 'tech' && item.id === techId));
    saveGame();
    renderAllPanels(true);
    return true;
  }

  function buildStructure(bldId, forceSingle = false) {
    const def = DATA.BUILDING_BY_ID[bldId];
    if (!def || !state.techs[def.unlockTech]) return false;
    const mult = forceSingle ? 1 : bulkMult;
    const bundle = getBulkBuildingCost(bldId, mult);
    if (!canAfford(bundle.cost)) return false;
    spendCost(bundle.cost);
    const before = state.buildings[bldId] || 0;
    state.buildings[bldId] = before + bundle.count;
    AudioFX.tap(390 + Math.min(200, state.buildings[bldId] * 14), 0.065, 'triangle', 0.042);

    const bName = getBldName(bldId);
    SCENE.spawnInteractiveHint(def.zone, `建成 ${bName} ×${bundle.count}`, '#fef3c7');

    // 首座窝棚加速迎来前两位开营族人
    if (bldId === 'housing' && before === 0 && state.pop === 0) {
      state.pop = 2;
      state.peakPop = Math.max(state.peakPop, 2);
      state.jobs[state.defaultJob] = (state.jobs[state.defaultJob] || 0) + 2;
      addLog(`👥 首座「${bName}」落成，2 位先驱族人入驻营地！前往「人口岗位」安排分工。`, 'milestone');
    } else if (bldId === 'kiln' && !state.era1Completed) {
      completeEra1();
    }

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
      if (!def || !state.techs[def.unlockTech]) return;
      if (canAfford(getBuildingCost(head.id))) {
        state.queue.shift();
        buildStructure(head.id, true);
      }
    }
  }

  // =========================================================================
  // 5. 人口与岗位调度
  // =========================================================================
  function syncPopIntegrity() {
    const p = getProfile();
    if (p.hideFarmer && (state.jobs.farmer || 0) > 0) {
      state.jobs.idle = (state.jobs.idle || 0) + state.jobs.farmer;
      state.jobs.farmer = 0;
    }
    if (!isJobVisible(state.defaultJob) || !DATA.JOB_BY_ID[state.defaultJob]?.uncapped) {
      state.defaultJob = 'idle';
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
      // 从默认岗位（若目标即默认岗位则从 idle，再从其他不封顶岗位）抽人
      const room = cap - cur;
      if (room <= 0) return;
      let want = Math.min(delta, room);
      const donors = ['idle', state.defaultJob, 'farmer', 'lumberjack', 'quarry']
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
      const target = jobId === 'idle' ? (state.defaultJob !== 'idle' ? state.defaultJob : 'idle') : 'idle';
      if (target === jobId) return;
      state.jobs[jobId] -= take;
      state.jobs[target] = (state.jobs[target] || 0) + take;
      AudioFX.tap(410, 0.04, 'triangle', 0.03);
    }
    renderJobsPanel(true);
    refreshFastUI();
  }

  function setDefaultJob(jobId) {
    const j = DATA.JOB_BY_ID[jobId];
    if (!j || !j.uncapped || !isJobVisible(jobId)) return;
    state.defaultJob = jobId;
    AudioFX.tap(600, 0.05, 'triangle', 0.035);
    showToast(`已将「${getJobName(jobId)}」设为新族人默认岗位`);
    renderJobsPanel(true);
  }

  // =========================================================================
  // 6. 探路队、丰收祭典与野兽袭扰
  // =========================================================================
  function startScoutMission(missionId) {
    const prof = getProfile();
    if (state.scout.active) {
      showToast(prof.isAquatic ? '已有海沟探路队正在巡游' : '已有探路小队正在野外行进');
      return false;
    }
    const m = DATA.SCOUT_MISSIONS.find(x => x.id === missionId);
    if (!m) return false;
    if ((state.jobs.guard || 0) < m.minGuards) {
      showToast(`需至少指派 ${m.minGuards} 位${getJobName('guard')}才能出发`);
      return false;
    }
    const sv = getScoutView(m);
    const mods = getMods();
    const dur = Math.max(8, Math.round(m.baseDuration / mods.scoutSpeedMult));
    state.scout = {
      active: true,
      missionId: m.id,
      name: sv.name,
      remaining: dur,
      duration: dur
    };
    AudioFX.tap(520, 0.06, 'triangle', 0.036);
    addLog(`🧭 派出「${sv.name}」小队，预计 ${dur} 秒后携物资归来。`, 'info');
    renderJobsPanel(true);
    return true;
  }

  function resolveScoutMission() {
    const m = DATA.SCOUT_MISSIONS.find(x => x.id === state.scout.missionId);
    state.scout = { active: false, missionId: '', name: '', remaining: 0, duration: 0 };
    if (!m) return;
    const sv = getScoutView(m);
    const mods = getMods();
    const got = [];
    for (const [rk, range] of Object.entries(m.rewards)) {
      if (DATA.BASE_RES_BY_ID[rk] && !isBaseResUnlocked(rk)) continue;
      const base = range[0] + Math.random() * (range[1] - range[0]);
      const amt = Math.max(1, Math.round(base * mods.scoutMult));
      addResource(rk, amt);
      got.push(`${getResName(rk)} +${amt}`);
    }
    AudioFX.chord();
    addLog(`🎒 探路小队完成「${sv.name}」满载而归：${got.join('、')}！`, 'milestone');
    SCENE.spawnInteractiveHint('river', `探路归来! ${got[0] || ''}`, '#a7f3d0');
    renderJobsPanel(true);
  }

  function triggerFestival() {
    if (!state.techs.totem_rite) return false;
    const prof = getProfile();
    const festName = prof.isAquatic ? '丰潮庆典' : '丰收祭典';
    if (state.festivalCooldown > 0) {
      showToast(`${festName}冷却中，还需 ${Math.ceil(state.festivalCooldown)} 秒`);
      return false;
    }
    const cost = { food: 65, furs: 18 };
    if (!canAfford(cost)) {
      showToast(`举办${festName}需要 ${getResName('food')} 65、${getResName('furs')} 18`);
      return false;
    }
    spendCost(cost);
    state.festivalTimer = 45;
    state.festivalCooldown = 95;
    AudioFX.chord();
    addLog(`🎉 全族在${getBldName('totem')}举行${festName}！士气大涨 +18%，持续 45 秒。`, 'milestone');
    SCENE.spawnInteractiveHint('hearth', `${festName} 士气+18%!`, '#fde047');
    renderJobsPanel(true);
    return true;
  }

  function startRaid(forced = false) {
    if (state.raid.phase !== 'none') return;
    const prof = getProfile();
    const mods = getMods();
    const pool = prof.isAquatic ? DATA.RAID_TEMPLATES.ocean : DATA.RAID_TEMPLATES.land;
    const tierIdx = state.pop >= 12 ? 2 : (state.pop >= 7 ? 1 : 0);
    const tpl = pool[Math.min(pool.length - 1, forced ? Math.min(1, pool.length - 1) : tierIdx)];
    const targetZone = DATA.isZoneUnlocked(tpl.zone, state) ? tpl.zone : 'hearth';
    const warnSec = Math.round(16 * mods.raidWarnMult);
    state.raid = {
      phase: 'warn',
      id: tpl.id,
      name: tpl.name,
      zone: targetZone,
      power: Math.round(tpl.power * (0.85 + Math.min(0.8, state.pop * 0.04))),
      manualHits: 0,
      remaining: warnSec,
      maxTime: warnSec,
      sprite: tpl.sprite,
      nextIn: 145
    };
    AudioFX.alert();
    addLog(`⚠ 哨声响起！${tpl.name}正朝${DATA.getZoneDisplayName(targetZone, state, prof)}逼近（${warnSec} 秒预警）！`, 'crisis');
    refreshFastUI();
  }

  function repelRaidClick() {
    if (state.raid.phase === 'none') return;
    state.raid.manualHits = (state.raid.manualHits || 0) + 6;
    AudioFX.tap(460, 0.06, 'square', 0.03);
    SCENE.spawnInteractiveHint(state.raid.zone, '驱赶 +6 战力!', '#fecdd3');
    if (state.raid.phase === 'active') {
      const def = computeGuardPower() + state.raid.manualHits;
      if (def >= state.raid.power) {
        finishRaid(true);
      }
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
      addLog(`🛡 成功击退${r.name}！缴获战利品：${got.join('、')}。`, 'milestone');
      SCENE.spawnInteractiveHint(r.zone, `击退袭扰! ${got[0] || ''}`, '#bbf7d0');
    } else {
      const lossRatio = Math.max(0.04, Math.min(0.22, 0.12 * mods.raidLossMult));
      const lostFood = Math.round((state.resources.food || 0) * lossRatio);
      const lostLum = Math.round((state.resources.lumber || 0) * lossRatio * 0.8);
      addResource('food', -lostFood);
      addResource('lumber', -lostLum);
      AudioFX.alert();
      addLog(`💥 ${r.name}突破外围抢走 ${getResName('food')} ${lostFood}、${getResName('lumber')} ${lostLum}（快造${getBldName('palisade')}并指派${getJobName('guard')}）。`, 'crisis');
    }

    state.raid = {
      phase: 'none', id: '', name: '', zone: 'river', power: 0, manualHits: 0,
      remaining: 0, maxTime: 0, sprite: '', nextIn: 125 + Math.round(Math.random() * 55)
    };
    refreshFastUI();
  }

  // =========================================================================
  // 7. 场景子区交互回调（与 js/stone_scene.js 解耦衔接）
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

  function handleZoneAction(zoneId, actionId, payload) {
    const mods = getMods();
    const prof = getProfile();
    const p = payload || {};
    const hx = typeof p.x === 'number' ? p.x : undefined;
    const hy = typeof p.y === 'number' ? p.y - 12 : undefined;

    if (zoneId && zoneId !== 'overview' && !DATA.isZoneUnlocked(zoneId, state)) {
      handleLockedZoneClick(zoneId);
      return;
    }

    if (actionId === 'repel_raid') {
      repelRaidClick();
      return;
    }

    if (actionId === 'inspire_villager') {
      const job = p.job || 'idle';
      let txt = '';
      let col = '#fef08a';
      if (job === 'farmer') {
        const amt = Math.max(2, Math.round(getManualGain('food') * 1.15));
        addResource('food', amt);
        txt = `鼓舞干劲! +${amt} ${getResName('food')}`;
        col = '#bbf7d0';
      } else if (job === 'lumberjack') {
        const amt = Math.max(2, Math.round(getManualGain('lumber') * 1.15));
        addResource('lumber', amt);
        txt = `鼓舞干劲! +${amt} ${getResName('lumber')}`;
        col = '#fde68a';
      } else if (job === 'quarry') {
        if (isBaseResUnlocked('copper') && Math.random() < 0.45) {
          const cu = Math.max(1, Math.round(1.6 * mods.copperMult * mods.gatherClickMult));
          addResource('copper', cu);
          txt = `鼓舞干劲! +${cu} ${getResName('copper')}`;
          col = '#67e8f9';
        } else if (isBaseResUnlocked('stone')) {
          const amt = Math.max(2, Math.round(getManualGain('stone') * 1.15));
          addResource('stone', amt);
          txt = `鼓舞干劲! +${amt} ${getResName('stone')}`;
          col = '#e7e5e4';
        } else {
          const amt = getManualGain('lumber');
          addResource('lumber', amt);
          txt = `鼓舞干劲! +${amt} ${getResName('lumber')}`;
        }
      } else if (job === 'hunter' || job === 'guard') {
        if (job === 'guard' && state.raid.phase !== 'none') {
          repelRaidClick();
          return;
        }
        const hg = getManualGain('hunt');
        addResource('food', hg.food);
        txt = `鼓舞干劲! +${hg.food} ${getResName('food')}`;
        if (hg.furs > 0) {
          addResource('furs', hg.furs);
          txt += ` +${hg.furs}${getResName('furs')}`;
        }
        col = '#fed7aa';
      } else if (job === 'scholar') {
        if (isBaseResUnlocked('knowledge')) {
          const kn = Math.max(1, Math.round(2.4 * mods.knowledgeMult * mods.gatherClickMult));
          addResource('knowledge', kn);
          txt = `灵感迸发! +${kn} ${getResName('knowledge')}`;
          col = '#99f6e4';
        } else {
          const amt = getManualGain('food');
          addResource('food', amt);
          txt = `鼓舞干劲! +${amt} ${getResName('food')}`;
        }
      } else if (job === 'crafter') {
        const focus = (state.crafterFocus !== 'auto' && isCraftUnlocked(state.crafterFocus))
          ? state.crafterFocus
          : (isCraftUnlocked('tools') ? 'tools' : (isCraftUnlocked('rope') ? 'rope' : (isCraftUnlocked('brick') ? 'brick' : '')));
        if (focus) {
          addResource(focus, 1);
          txt = `巧手加速! +1 ${getResName(focus)}`;
          col = '#fef08a';
        } else {
          const lum = getManualGain('lumber');
          addResource('lumber', lum);
          txt = `鼓舞干劲! +${lum} ${getResName('lumber')}`;
        }
      } else {
        const fAmt = Math.max(1, Math.round(getManualGain('food') * 0.85));
        const lAmt = Math.max(1, Math.round(getManualGain('lumber') * 0.85));
        addResource('food', fAmt);
        addResource('lumber', lAmt);
        txt = prof.isAquatic ? `干劲倍增! +${fAmt}贝 +${lAmt}藻` : `干劲倍增! +${fAmt}食 +${lAmt}木`;
      }
      AudioFX.tap(660, 0.055, 'triangle', 0.036);
      SCENE.spawnInteractiveHint(zoneId, txt, col, hx, hy);
    } else if (actionId === 'pioneer_forage') {
      const fAmt = Math.max(1, Math.round(getManualGain('food') * 0.7));
      const lAmt = Math.max(1, Math.round(getManualGain('lumber') * 0.7));
      addResource('food', fAmt);
      addResource('lumber', lAmt);
      AudioFX.tap(480, 0.05, 'triangle', 0.032);
      SCENE.spawnInteractiveHint('hearth', prof.isAquatic
        ? `寻获礁贝与海藻 +${fAmt}${getResName('food')} +${lAmt}${getResName('lumber')}`
        : `寻觅枝果 +${fAmt}${getResName('food')} +${lAmt}${getResName('lumber')}`, '#bbf7d0', hx, hy);
    } else if (actionId === 'stoke_fire') {
      if (!state.techs.fire) return;
      state.fireStokeTimer = 25;
      const bonus = Math.max(1, Math.round(2 * mods.gatherClickMult));
      addResource('food', bonus);
      AudioFX.tap(520, 0.06, 'triangle', 0.038);
      SCENE.spawnInteractiveHint('hearth', prof.isAquatic
        ? `疏通热泉，暖流涌动！士气 +6% · +${bonus}${getResName('food')}`
        : `火塘旺盛 士气+6% · +${bonus}${getResName('food')}`, '#fde047', hx, hy);
    } else if (actionId === 'craft_bench') {
      if (!state.techs.workshop_tech && !(state.buildings.workshop > 0)) return;
      const targetCraft = (state.crafterFocus !== 'auto' && isCraftUnlocked(state.crafterFocus))
        ? state.crafterFocus
        : (isCraftUnlocked('tools') ? 'tools' : (isCraftUnlocked('rope') ? 'rope' : (isCraftUnlocked('brick') ? 'brick' : '')));
      if (targetCraft && DATA.CRAFT_RES_BY_ID[targetCraft] && canAfford(DATA.CRAFT_RES_BY_ID[targetCraft].recipe)) {
        craftManual(targetCraft, 1);
        return;
      }
      const lum = Math.max(1, Math.round(2 * mods.lumberMult * mods.gatherClickMult));
      addResource('lumber', lum);
      let txt = `+${lum} ${getResName('lumber')}`;
      if (isBaseResUnlocked('stone')) {
        const st = Math.max(1, Math.round(2 * mods.quarryMult * mods.gatherClickMult));
        addResource('stone', st);
        txt += ` +${st} ${getResName('stone')}`;
      }
      AudioFX.tap(430, 0.055, 'triangle', 0.035);
      SCENE.spawnInteractiveHint('hearth', txt, prof.isAquatic ? '#99f6e4' : '#fed7aa', hx, hy);
    } else if (actionId === 'elder_stone') {
      if (!state.techs.sundial && !(state.buildings.elder_circle > 0)) return;
      if (isBaseResUnlocked('knowledge')) {
        const kn = Math.max(1, Math.round(2.5 * mods.knowledgeMult * mods.gatherClickMult));
        addResource('knowledge', kn);
        AudioFX.tap(640, 0.055, 'triangle', 0.034);
        SCENE.spawnInteractiveHint('hearth', `+${kn} ${getResName('knowledge')}`, '#99f6e4', hx, hy);
      } else {
        doManualGather('food', 'hearth');
      }
    } else if (actionId === 'harvest_crop') {
      if (!state.techs.farming) return;
      const ripeMult = p.ripe ? 1.85 : 0.95;
      const amt = Math.max(2, Math.round(getManualGain('food') * ripeMult));
      addResource('food', amt);
      AudioFX.tap(p.ripe ? 610 : 510, 0.055, 'triangle', 0.036);
      SCENE.spawnInteractiveHint('farm', `${p.ripe ? (prof.isAquatic ? '藻贝丰收! ' : '丰收抢割! ') : ''}+${amt} ${getResName('food')}`, p.ripe ? '#fde047' : '#bbf7d0', hx, hy);
    } else if (actionId === 'tend_canal') {
      if (!state.techs.irrigation_tech && !(state.buildings.irrigation > 0)) return;
      state.canalBoostTimer = 20;
      const amt = Math.max(2, Math.round(getManualGain('food') * 1.1));
      addResource('food', amt);
      AudioFX.tap(560, 0.06, 'sine', 0.036);
      SCENE.spawnInteractiveHint('farm', prof.isAquatic
        ? `导流引潮 +25% (20s) · +${amt}${getResName('food')}`
        : `引水润田 +25% (20s) · +${amt}${getResName('food')}`, '#bae6fd', hx, hy);
    } else if (actionId === 'clear_pest') {
      if (!state.techs.farming) return;
      const amt = Math.max(3, Math.round(getManualGain('food') * 1.55));
      addResource('food', amt);
      AudioFX.tap(620, 0.06, 'triangle', 0.038);
      SCENE.spawnInteractiveHint('farm', `${prof.isAquatic ? '清理海胆保藻' : '除害保收'}! +${amt} ${getResName('food')}`, '#86efac', hx, hy);
    } else if (actionId === 'check_granary') {
      if (!((state.buildings.granary || 0) > 0 || (state.buildings.shed || 0) > 0)) return;
      state.granaryAirTimer = 30;
      const saved = Math.max(2, Math.round(getManualGain('food') * 1.15));
      addResource('food', saved);
      AudioFX.tap(500, 0.055, 'triangle', 0.035);
      SCENE.spawnInteractiveHint('farm', prof.isAquatic
        ? `冷窖保鲜 腐败减半(30s) · +${saved}${getResName('food')}`
        : `通风护粮 腐败减半(30s) · +${saved}${getResName('food')}`, '#fef08a', hx, hy);
    } else if (actionId === 'chop_timber') {
      const twigsOnly = !!p.twigsOnly || !state.techs.stone_axe;
      const amt = twigsOnly ? Math.max(1, Math.round(getManualGain('lumber') * 0.75)) : getManualGain('lumber');
      addResource('lumber', amt);
      AudioFX.tap(twigsOnly ? 440 : 390, 0.05, 'triangle', 0.036);
      SCENE.spawnInteractiveHint('forest', twigsOnly
        ? `${prof.isAquatic ? '捡取断藻' : '拾取枯枝'} +${amt} ${getResName('lumber')}`
        : `+${amt} ${getResName('lumber')}`, prof.isAquatic ? '#99f6e4' : '#fde68a', hx, hy);
    } else if (actionId === 'forage_berry') {
      const fAmt = Math.max(2, Math.round(getManualGain('food') * 1.35));
      const lAmt = Math.max(1, Math.round(getManualGain('lumber') * 0.75));
      addResource('food', fAmt);
      addResource('lumber', lAmt);
      let txt = `${prof.isAquatic ? '礁林丰获' : '林间丰获'}! +${fAmt}${getResName('food')} +${lAmt}${getResName('lumber')}`;
      if (isBaseResUnlocked('furs')) {
        const fu = Math.max(1, Math.round(1.2 * mods.fursMult));
        addResource('furs', fu);
        txt += ` +${fu}${getResName('furs')}`;
      }
      AudioFX.tap(550, 0.055, 'triangle', 0.035);
      SCENE.spawnInteractiveHint('forest', txt, '#bbf7d0', hx, hy);
    } else if (actionId === 'douse_fire') {
      if (!state.techs.fire) return;
      state.douseBonusTimer = 25;
      const lum = Math.max(3, Math.round(getManualGain('lumber') * 1.4));
      addResource('lumber', lum);
      AudioFX.tap(480, 0.065, 'sine', 0.038);
      SCENE.spawnInteractiveHint('forest', `扑灭火星 士气+4% · +${lum}${getResName('lumber')}`, '#7dd3fc', hx, hy);
    } else if (actionId === 'chip_stone') {
      if (isBaseResUnlocked('stone')) {
        const amt = getManualGain('stone');
        addResource('stone', amt);
        AudioFX.tap(320, 0.05, 'triangle', 0.036);
        SCENE.spawnInteractiveHint('quarry', `+${amt} ${getResName('stone')}`, '#e7e5e4', hx, hy);
      } else {
        doManualGather('lumber', 'quarry');
      }
    } else if (actionId === 'mine_copper') {
      if (!state.techs.prospecting) return;
      if (isBaseResUnlocked('copper')) {
        const cu = Math.max(1, Math.round(2.4 * mods.copperMult * mods.gatherClickMult));
        addResource('copper', cu);
        AudioFX.tap(490, 0.055, 'triangle', 0.038);
        SCENE.spawnInteractiveHint('quarry', `+${cu} ${getResName('copper')}`, '#67e8f9', hx, hy);
      } else if (isBaseResUnlocked('stone')) {
        const amt = getManualGain('stone');
        addResource('stone', amt);
        AudioFX.tap(340, 0.05, 'triangle', 0.036);
        SCENE.spawnInteractiveHint('quarry', `+${amt} ${getResName('stone')}`, '#e7e5e4', hx, hy);
      } else {
        doManualGather('lumber', 'quarry');
      }
    } else if (actionId === 'clear_rockfall') {
      const target = isBaseResUnlocked('stone') ? 'stone' : 'lumber';
      const amt = Math.max(4, Math.round(getManualGain(target) * 1.9));
      addResource(target, amt);
      AudioFX.tap(290, 0.065, 'triangle', 0.04);
      SCENE.spawnInteractiveHint('quarry', `${prof.isAquatic ? '排险清礁' : '排险采石'}! +${amt} ${getResName(target)}`, '#fef08a', hx, hy);
    } else if (actionId === 'hunt_fish') {
      if (state.techs.club) {
        const hg = getManualGain('hunt');
        addResource('food', hg.food);
        let txt = `+${hg.food} ${getResName('food')}`;
        if (hg.furs > 0) {
          addResource('furs', hg.furs);
          txt += ` +${hg.furs} ${getResName('furs')}`;
        }
        AudioFX.tap(560, 0.055, 'triangle', 0.036);
        SCENE.spawnInteractiveHint('river', txt, '#bae6fd', hx, hy);
      } else {
        doManualGather('food', 'river');
      }
    } else if (actionId === 'stalk_prey') {
      const hg = getManualGain('hunt');
      const fAmt = Math.max(4, Math.round(hg.food * 1.65));
      addResource('food', fAmt);
      let txt = `${prof.isAquatic ? '礁滩伏猎得手' : '伏猎得手'}! +${fAmt}${getResName('food')}`;
      if (isBaseResUnlocked('furs')) {
        const fu = Math.max(2, Math.round((hg.furs || 2) * 1.65));
        addResource('furs', fu);
        txt += ` +${fu}${getResName('furs')}`;
      }
      AudioFX.chord();
      SCENE.spawnInteractiveHint('river', txt, '#fed7aa', hx, hy);
    } else if (actionId === 'scout_post') {
      if (!state.techs.watchtower_tech && !(state.buildings.palisade > 0)) return;
      if (state.scout.active) {
        state.scout.remaining = Math.max(0.5, state.scout.remaining - 3);
        AudioFX.tap(620, 0.055, 'triangle', 0.036);
        SCENE.spawnInteractiveHint('river', prof.isAquatic ? '顺流催程! 探路耗时 -3秒' : '快马催程! 探路耗时 -3秒', '#5eead4', hx, hy);
      } else if (state.techs.watchtower_tech && (state.jobs.guard || 0) >= 1) {
        if (startScoutMission('forage')) {
          SCENE.spawnInteractiveHint('river', prof.isAquatic ? '派出浅礁寻贝探路队!' : '派出近郊寻食探路队!', '#99f6e4', hx, hy);
        }
      } else {
        const fAmt = Math.max(2, Math.round(getManualGain('food') * 0.9));
        const lAmt = Math.max(1, Math.round(getManualGain('lumber') * 0.8));
        addResource('food', fAmt);
        addResource('lumber', lAmt);
        AudioFX.tap(510, 0.05, 'triangle', 0.034);
        SCENE.spawnInteractiveHint('river', prof.isAquatic ? `海沟搜寻 +${fAmt}贝 +${lAmt}藻` : `沿途搜寻 +${fAmt}食 +${lAmt}木`, '#fef3c7', hx, hy);
      }
    } else if (actionId === 'patrol_watch') {
      if (!state.techs.watchtower_tech && !(state.buildings.palisade > 0)) return;
      if (state.raid.phase !== 'none') {
        repelRaidClick();
      } else if (state.techs.club) {
        doManualGather('hunt', 'river');
      } else {
        doManualGather('food', 'river');
      }
    }
    refreshFastUI();
  }

  // =========================================================================
  // 8. 时代收官仪式（青铜曙光）
  // =========================================================================
  function buildEra1Result() {
    const o = state.origin;
    const sp = SHARED.getSpeciesById(o.speciesId);
    const genus = SHARED.getGenusById(o.genusId);
    return {
      era: 1,
      eraName: '石器时代',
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
      buildings: { ...state.buildings },
      sharedTrait: genus ? genus.sharedTrait : null,
      posTraits: sp ? sp.posTraits : [],
      negTrait: sp ? sp.negTrait : null,
      exportedAt: Date.now()
    };
  }

  function completeEra1() {
    state.era1Completed = true;
    state.era1Result = buildEra1Result();
    const prof = getProfile();
    AudioFX.chord();
    addLog(prof.isAquatic
      ? `🏆 【${state.origin.speciesName}】在${getBldName('kiln')}借海底热泉完成熔铸、提纯出首批赤铜！石器时代圆满收官，青铜时代的大门已敞开！`
      : `🏆 【${state.origin.speciesName}】在${getBldName('kiln')}炼出首批赤铜！石器时代圆满收官，青铜时代的大门已敞开！`, 'milestone');
    try {
      localStorage.setItem(ERA1_HANDOFF_KEY, JSON.stringify(state.era1Result));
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
    const res = state.era1Result || buildEra1Result();
    state.era1Result = res;
    const prof = getProfile();

    document.getElementById('ceremonyBannerTag').textContent =
      `第 1 时代圆满达成 · ${res.speciesName} · ${res.habitatName}`;
    document.getElementById('ceremonyTitle').textContent =
      prof.isAquatic
        ? `【${res.speciesName}】在热泉熔铸室点亮海底青铜曙光！`
        : `【${res.speciesName}】告别蒙昧石器，步入青铜黎明！`;
    document.getElementById('ceremonyDesc').textContent = prof.isAquatic
      ? `历经 ${res.daysSurvived} 天潮汐与四季更迭，海底部落发展至 ${res.peakPop} 位族人，掌握 ${res.techCount} 项深海石器突破并建成「${getBldName('kiln')}」，借海底热泉裂隙锻压出首批赤铜。复制下方档案码即可衔接未来的青铜时代。`
      : `历经 ${res.daysSurvived} 天四季更迭，部落发展至 ${res.peakPop} 位族人，掌握 ${res.techCount} 项石器突破并建成「${getBldName('kiln')}」。复制下方档案码即可衔接未来的青铜时代。`;

    document.getElementById('ceremonyStats').innerHTML = `
      <div><div class="text-stone-500">历时天数</div><div class="mono font-bold text-teal-800 mt-0.5">第 ${res.daysSurvived} 天</div></div>
      <div><div class="text-stone-500">峰值人口</div><div class="mono font-bold text-amber-800 mt-0.5">${res.peakPop} 人</div></div>
      <div><div class="text-stone-500">石器突破</div><div class="mono font-bold text-stone-800 mt-0.5">${res.techCount} / ${DATA.TECHS.length}</div></div>
    `;

    const imprints = (res.imprints || []).map(id => {
      const imp = SHARED.getEarlyImprintById(id);
      return imp ? imp.name : id;
    });
    document.getElementById('ceremonyLegacy').innerHTML = `
      <div class="font-bold text-amber-950">传承至青铜时代的族群档案</div>
      <div class="text-stone-700">物种：<strong>${res.speciesName}</strong>（${res.genusName} · ${res.habitatName}）</div>
      <div class="text-stone-700">史前印记：${imprints.length ? imprints.join('、') : '无额外印记'}</div>
    `;
    document.getElementById('ceremonyFeedback').textContent = '';

    modal.classList.remove('hidden');
    modal.classList.add('flex');
  }

  // =========================================================================
  // 9. 模拟步进（真实时钟差，支持切后台离线追赶）
  // =========================================================================
  function rollNextWeather() {
    const season = getSeason();
    const mods = getMods();
    const r = Math.random();
    if (season.id === 'winter') {
      state.weatherId = r < 0.45 ? 'snow' : (r < 0.78 ? 'cloudy' : 'sunny');
    } else if (season.id === 'summer') {
      const droughtP = Math.min(0.45, 0.16 + mods.droughtChanceBonus);
      state.weatherId = r < droughtP ? 'drought' : (r < droughtP + 0.42 ? 'sunny' : (r < 0.86 ? 'cloudy' : 'storm'));
    } else if (season.id === 'spring') {
      state.weatherId = r < 0.45 ? 'sunny' : (r < 0.72 ? 'rain' : (r < 0.90 ? 'cloudy' : 'storm'));
    } else {
      state.weatherId = r < 0.42 ? 'sunny' : (r < 0.72 ? 'cloudy' : (r < 0.90 ? 'rain' : 'storm'));
    }
  }

  function stepSimulation(dt) {
    if (paused || dt <= 0) return;
    const simDt = dt * speedMult;
    const mods = getMods();

    // 1. 昼夜、历法与天气
    state.dayCycle = (state.dayCycle + simDt / DATA.DAY_CYCLE_SECONDS) % 1.0;
    if (state.techs.sundial) {
      state.dayTimer += simDt;
      while (state.dayTimer >= DATA.SECONDS_PER_DAY) {
        state.dayTimer -= DATA.SECONDS_PER_DAY;
        state.totalDays += 1;
      }
      state.weatherTimer += simDt;
      if (state.weatherTimer >= 24) {
        state.weatherTimer = 0;
        rollNextWeather();
      }
    }

    // 2. 临时 Buff 计时
    if (state.festivalTimer > 0) state.festivalTimer = Math.max(0, state.festivalTimer - simDt);
    if (state.festivalCooldown > 0) state.festivalCooldown = Math.max(0, state.festivalCooldown - simDt);
    if (state.fireStokeTimer > 0) state.fireStokeTimer = Math.max(0, state.fireStokeTimer - simDt);
    if (state.canalBoostTimer > 0) state.canalBoostTimer = Math.max(0, state.canalBoostTimer - simDt);
    if (state.granaryAirTimer > 0) state.granaryAirTimer = Math.max(0, state.granaryAirTimer - simDt);
    if (state.douseBonusTimer > 0) state.douseBonusTimer = Math.max(0, state.douseBonusTimer - simDt);

    // 3. 资源产出结算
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

    // 4. 人口自然增长
    const popCap = getPopCap();
    if (state.pop < popCap && state.resources.food > 2 && !rates.starving) {
      const interval = (state.pop < 2 ? 3.5 : 8.5) / mods.popGrowthMult;
      state.popProgress += simDt / interval;
      if (state.popProgress >= 1) {
        state.popProgress = 0;
        state.pop += 1;
        state.peakPop = Math.max(state.peakPop || 0, state.pop);
        syncPopIntegrity();
        addLog(`🌱 新族人加入部落（现 ${state.pop}/${popCap} 人），自动编入「${getJobName(state.defaultJob)}」。`, 'info');
      }
    } else if (state.pop >= popCap) {
      state.popProgress = 0;
    }

    // 5. 探路队结算
    if (state.scout.active) {
      state.scout.remaining -= simDt;
      if (state.scout.remaining <= 0) {
        resolveScoutMission();
      }
    }

    // 6. 袭扰系统（至少 4 位族人且解锁哨戒或已度过第 16 天后才会随机触发）
    if (state.raid.phase === 'none') {
      if (state.pop >= 4 && (state.techs.watchtower_tech || state.totalDays >= 16)) {
        state.raid.nextIn -= simDt;
        if (state.raid.nextIn <= 0) {
          startRaid(false);
        }
      }
    } else if (state.raid.phase === 'warn') {
      state.raid.remaining -= simDt;
      if (state.raid.remaining <= 0) {
        state.raid.phase = 'active';
        state.raid.remaining = 14;
        state.raid.maxTime = 14;
        AudioFX.alert();
        addLog(`⚔ ${state.raid.name}已抵近营地！点击上方「集结驱赶」或直接点击地图上的敌群！`, 'crisis');
      }
    } else if (state.raid.phase === 'active') {
      state.raid.remaining -= simDt;
      const def = computeGuardPower() + (state.raid.manualHits || 0);
      if (def >= state.raid.power && state.raid.remaining <= 10) {
        finishRaid(true);
      } else if (state.raid.remaining <= 0) {
        finishRaid(def >= state.raid.power);
      }
    }

    // 7. 自动建造队列
    processQueue(simDt);
  }

  // =========================================================================
  // 10. 存档编码 / 解码 / 持久化（与第 0 时代独立隔离）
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
    state.origin = SHARED.normalizeOrigin(raw.origin) || base.origin;
    state.resources = Object.assign(base.resources, raw.resources || {});
    state.crafts = Object.assign(base.crafts, raw.crafts || {});
    state.buildings = Object.assign(createZeroBuildings(), raw.buildings || {});
    state.jobs = Object.assign(createZeroJobs(), raw.jobs || {});
    state.techs = Object.assign({}, raw.techs || {});
    if (!Array.isArray(state.queue)) state.queue = [];
    if (!Array.isArray(state.logs) || !state.logs.length) state.logs = base.logs;
    if (!state.raid || typeof state.raid !== 'object') state.raid = base.raid;
    if (!state.scout || typeof state.scout !== 'object') state.scout = base.scout;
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
      // 离线时间追赶（最多追赶 30 分钟，分步推进）
      const offlineSec = Math.min(1800, Math.max(0, (Date.now() - (state.lastSavedAt || Date.now())) / 1000));
      if (offlineSec > 4) {
        const steps = Math.min(60, Math.ceil(offlineSec / 5));
        const chunk = offlineSec / steps;
        for (let i = 0; i < steps; i++) stepSimulation(chunk);
        addLog(`⏱ 已按真实时间结算离线 ${Math.round(offlineSec)} 秒部落产出。`, 'info');
      }
      return true;
    } catch (_) {
      return false;
    }
  }

  function detectEra0Origin() {
    // 1. 优先读取从第 0 时代仪式直跳写入的 handoff
    try {
      const handoffStr = localStorage.getItem(ERA0_HANDOFF_KEY);
      if (handoffStr) {
        const parsed = JSON.parse(handoffStr);
        const norm = SHARED.normalizeOrigin(parsed, 'era0_handoff');
        if (norm) return norm;
      }
    } catch (_) {}

    // 2. 其次读取本地第 0 时代存档 starfire_era0_v5
    try {
      const era0Raw = localStorage.getItem(ERA0_SAVE_KEY);
      if (era0Raw) {
        const parsed = decodeJsonBase64(era0Raw);
        const norm = SHARED.normalizeOrigin(parsed, 'era0_save');
        if (norm) return norm;
      }
    } catch (_) {}

    return null;
  }

  // =========================================================================
  // 11. 持久 DOM 渲染（结构签名保护，零按钮失灵！）
  // =========================================================================
  function getSettlementTier() {
    const isAq = getProfile().isAquatic;
    if (state.era1Completed || state.techs.bronze_smelt || state.pop >= 16) return isAq ? '青铜前夜礁城' : '青铜前夜城镇';
    if (state.pop >= 10 || state.techs.workshop_tech) return isAq ? '海底石器村落' : '石器村落';
    if (state.pop >= 4 || state.techs.farming) return isAq ? '礁穴氏族聚落' : '氏族聚落';
    return isAq ? '海底原始营地' : '原始营地';
  }

  function computeEraProgressPct() {
    const done = DATA.TECHS.filter(t => state.techs[t.id]).length;
    const kilnBonus = (state.buildings.kiln || 0) > 0 ? 1 : 0;
    return Math.min(100, Math.round(((done + kilnBonus) / (DATA.TECHS.length + 1)) * 100));
  }

  function getNextGoalHint() {
    if (state.era1Completed) return '石器时代已圆满达成！可随时复制青铜衔接档案码或继续自由建设。';
    if (state.techs.bronze_smelt && (state.buildings.kiln || 0) === 0) {
      return `最后一步：建造首座「${getBldName('kiln')}」，开启石器时代收官仪式！`;
    }
    if (state.techs.shelter && (state.buildings.housing || 0) === 0) {
      return `下一步：建造首座「${getBldName('housing')}」迎来首批族人`;
    }
    const nextTech = DATA.TECHS.find(t => isTechAvailable(t));
    if (nextTech) {
      const tv = getTechView(nextTech);
      return `下一步：研究「${tv.name}」— ${tv.effectTag}`;
    }
    return '继续积累资源、壮大部落人口与分工';
  }

  function setHoverBox(info) {
    const titleEl = document.getElementById('hoverTitle');
    const tagEl = document.getElementById('hoverTag');
    const descEl = document.getElementById('hoverDesc');
    const metaEl = document.getElementById('hoverMeta');
    if (!titleEl) return;
    if (!info) {
      titleEl.textContent = '营地指南';
      tagEl.textContent = getSettlementTier();
      descEl.textContent = getNextGoalHint();
      metaEl.textContent = '指向任意科技、建筑、岗位或视窗区域可查看详情与耗时';
      return;
    }
    titleEl.textContent = info.title || '说明';
    tagEl.textContent = info.tag || '详情';
    descEl.textContent = info.desc || '';
    metaEl.textContent = info.meta || '';
  }

  function bindHover(el, key, infoFn) {
    el.addEventListener('mouseenter', () => {
      hoveredKey = key;
      hoveredFn = infoFn;
      setHoverBox(infoFn());
    });
    el.addEventListener('mouseleave', () => {
      if (hoveredKey === key) {
        hoveredKey = null;
        hoveredFn = null;
        setHoverBox(null);
      }
    });
  }

  // ----- 左侧基础资源栏（持久 DOM） -----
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
            <span class="mono text-[10.5px] font-semibold text-stone-800" data-val>0 / 180</span>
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
          const rate = lastRates ? (lastRates.net[r.id] || 0) : 0;
          let extra = `当前库存 ${fmt(state.resources[r.id])} / 上限 ${fmt(cap)}`;
          if (r.id === 'food' && lastRates) {
            extra = `产出 +${fmt(lastRates.prod.food)}/s · 口粮 -${fmt(lastRates.foodConsume)}/s · 腐败 -${fmt(lastRates.foodSpoil)}/s`;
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

  // ----- 左侧手工成品栏（持久 DOM，带 +1 手动打造按钮） -----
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
        row.className = 'rounded-md bg-amber-50/80 border border-amber-300/80 px-2 py-1 flex items-center justify-between gap-1.5 shadow-2xs';
        row.innerHTML = `
          <div class="min-w-0">
            <div class="text-[11px] font-bold ${c.textCls} leading-tight">${getResName(c.id)}</div>
            <div class="mono text-[10px] text-stone-600"><span data-val>0</span> <span class="text-teal-800" data-rate></span></div>
          </div>
          <div class="flex items-center gap-1 shrink-0">
            <button data-craft1 class="px-1.5 py-0.5 rounded bg-amber-700 hover:bg-amber-800 text-white text-[10px] font-bold mono transition disabled:opacity-40">+1</button>
            <button data-craft5 class="px-1.5 py-0.5 rounded bg-white hover:bg-amber-100 border border-amber-400 text-amber-900 text-[10px] font-bold mono transition disabled:opacity-40">+5</button>
          </div>
        `;
        const b1 = row.querySelector('[data-craft1]');
        const b5 = row.querySelector('[data-craft5]');
        b1.addEventListener('click', () => craftManual(c.id, 1));
        b5.addEventListener('click', () => craftManual(c.id, 5));
        bindHover(row, 'craft:' + c.id, () => ({
          title: getResName(c.id),
          tag: '手工成品（无上限）',
          desc: getCraftDesc(c.id),
          meta: '配方：' + Object.entries(c.recipe).map(([rk, rv]) => `${getResName(rk)} ${rv}`).join(' + ')
        }));
        wrap.appendChild(row);
        craftResEls[c.id] = {
          val: row.querySelector('[data-val]'),
          rate: row.querySelector('[data-rate]'),
          b1,
          b5
        };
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

  // ----- 营地建设页：可研究突破 + 14 种建筑（持久 DOM） -----
  const quickTechEls = {};
  const bldEls = {};

  function renderBuildPanel(force = false) {
    if (force) {
      sig.quickTech = '';
      sig.buildings = '';
    }
    const qtSec = document.getElementById('quickTechSection');
    const qtGrid = document.getElementById('gridQuickTechs');
    const bGrid = document.getElementById('gridBuildings');
    if (!qtGrid || !bGrid) return;

    const prof = getProfile();
    const qtHintEl = document.getElementById('quickTechHint');
    if (qtHintEl) {
      qtHintEl.textContent = prof.isAquatic
        ? '优先解锁礁穴、藻贝养殖、礁石工坊与热泉炼铜'
        : '优先解锁住所、农耕、工坊与初铜冶炼';
    }

    // 1. 可研究科技
    const availTechs = DATA.TECHS.filter(t => isTechAvailable(t));
    qtSec.classList.toggle('hidden', availTechs.length === 0);
    const qtSig = originSig(state.origin) + '|' + availTechs.map(t => t.id).join(',');
    if (qtSig !== sig.quickTech) {
      sig.quickTech = qtSig;
      qtGrid.innerHTML = '';
      for (const t of availTechs) {
        const tv = getTechView(t);
        const btn = document.createElement('button');
        btn.className = 'evolve-btn p-2 text-left flex flex-col justify-between min-h-[72px]';
        btn.innerHTML = `
          <div>
            <div class="flex items-center justify-between gap-1">
              <span class="text-xs font-bold text-amber-950">${tv.name}</span>
              <span class="text-[9.5px] px-1.5 py-0.2 rounded bg-amber-100 border border-amber-300 text-amber-900 font-semibold shrink-0">突破</span>
            </div>
            <div class="text-[10.5px] text-stone-600 mt-0.5 leading-snug">${tv.effectTag}</div>
          </div>
          <div class="text-[10px] mono mt-1.5 pt-1 border-t border-stone-200/80 leading-tight" data-cost></div>
          <div class="evolve-btn-fill" data-fill style="width:0%"></div>
        `;
        btn.addEventListener('click', (e) => {
          if (e.shiftKey || queueMode) {
            enqueueItem('tech', t.id);
          } else {
            researchTech(t.id);
          }
        });
        bindHover(btn, 'tech:' + t.id, () => ({
          title: tv.name,
          tag: `第 ${t.tier} 阶石器科技`,
          desc: tv.desc,
          meta: getCostEtaText(getTechCost(t.id))
        }));
        qtGrid.appendChild(btn);
        quickTechEls[t.id] = {
          btn,
          costEl: btn.querySelector('[data-cost]'),
          fillEl: btn.querySelector('[data-fill]')
        };
      }
    }

    for (const t of availTechs) {
      const refs = quickTechEls[t.id];
      if (!refs) continue;
      const cost = getTechCost(t.id);
      const ok = canAfford(cost);
      const html = formatCostInline(cost);
      if (refs.lastCostHtml !== html) {
        refs.lastCostHtml = html;
        refs.costEl.innerHTML = html;
      }
      refs.fillEl.style.width = `${Math.round(getCostProgress(cost) * 100)}%`;
      refs.btn.classList.toggle('is-tech-ready', ok);
      refs.btn.classList.toggle('is-disabled', !ok && !queueMode);
    }

    // 2. 已解锁建筑
    const unlockedBlds = DATA.BUILDINGS.filter(b => state.techs[b.unlockTech]);
    const bSig = originSig(state.origin) + '|' + unlockedBlds.map(b => b.id).join(',');
    if (bSig !== sig.buildings) {
      sig.buildings = bSig;
      bGrid.innerHTML = '';
      if (!unlockedBlds.length) {
        const t1 = getTechView(DATA.TECH_BY_ID.club).name;
        const t2 = getTechView(DATA.TECH_BY_ID.bone_tools).name;
        const t3 = getTechView(DATA.TECH_BY_ID.shelter).name;
        bGrid.innerHTML = `<div class="col-span-full rounded-lg bg-stone-200/65 border border-dashed border-stone-400 p-3 text-center text-xs text-stone-600">先研究上方「${t1} → ${t2} → ${t3}」，即可开始建设营地建筑！</div>`;
      } else {
        for (const b of unlockedBlds) {
          const btn = document.createElement('button');
          btn.className = 'evolve-btn p-2 text-left flex flex-col justify-between min-h-[78px]';
          const shortFx = getBldShortFx(b.id);
          btn.innerHTML = `
            <div>
              <div class="flex items-center justify-between gap-1">
                <span class="text-xs font-bold text-stone-900">${getBldName(b.id)}</span>
                <span class="mono text-[10.5px] font-bold px-1.5 py-0.2 rounded bg-teal-50 border border-teal-300 text-teal-900" data-lvl>0</span>
              </div>
              <div class="text-[10.5px] text-stone-600 mt-0.5 leading-snug">${shortFx}</div>
            </div>
            <div class="text-[10px] mono mt-1.5 pt-1 border-t border-stone-200/80 leading-tight" data-cost></div>
            <div class="evolve-btn-fill" data-fill style="width:0%"></div>
          `;
          btn.addEventListener('click', (e) => {
            if (e.shiftKey || queueMode) {
              enqueueItem('building', b.id);
            } else {
              buildStructure(b.id, false);
            }
          });
          bindHover(btn, 'bld:' + b.id, () => {
            const bundle = getBulkBuildingCost(b.id, bulkMult);
            return {
              title: `${getBldName(b.id)} (现有 ${state.buildings[b.id] || 0})`,
              tag: prof.zoneNames[b.zone] || '营地建筑',
              desc: getBldDesc(b.id),
              meta: `建 ${bundle.count} 座：${getCostEtaText(bundle.cost)}`
            };
          });
          bGrid.appendChild(btn);
          bldEls[b.id] = {
            btn,
            lvlEl: btn.querySelector('[data-lvl]'),
            costEl: btn.querySelector('[data-cost]'),
            fillEl: btn.querySelector('[data-fill]')
          };
        }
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

  // ----- 人口岗位页（持久 DOM） -----
  const jobEls = {};
  function renderJobsPanel(force = false) {
    if (force) {
      sig.jobs = '';
      sig.crafterFocus = '';
      sig.scout = '';
    }
    const locked = document.getElementById('jobsLockedNotice');
    const list = document.getElementById('jobsList');
    const summary = document.getElementById('jobsHeaderSummary');
    if (!list) return;

    const prof = getProfile();
    const popCap = getPopCap();
    if (summary) summary.textContent = `总人口 ${state.pop} / ${popCap}`;
    const hasShelter = !!state.techs.shelter && popCap > 0;
    if (locked) {
      locked.classList.toggle('hidden', hasShelter);
      if (!hasShelter) {
        const shTech = getTechView(DATA.TECH_BY_ID.shelter).name;
        locked.innerHTML = `先研究 <strong>${shTech}</strong> 并建造首座${getBldName('housing')}，即可迎来首批族人并分配岗位。`;
      }
    }

    const visibleJobs = hasShelter ? DATA.JOBS.filter(j => isJobVisible(j.id)) : [];
    const curSig = originSig(state.origin) + '|' + state.defaultJob + '|' + visibleJobs.map(j => j.id).join(',');
    if (curSig !== sig.jobs) {
      sig.jobs = curSig;
      list.innerHTML = '';
      for (const j of visibleJobs) {
        const isDef = state.defaultJob === j.id;
        const jDesc = getJobDesc(j.id);
        const card = document.createElement('div');
        card.className = `rounded-lg bg-white border ${isDef ? 'border-teal-600 ring-1 ring-teal-200' : 'border-stone-300'} px-2.5 py-2 flex items-center justify-between gap-2 shadow-2xs`;
        card.innerHTML = `
          <div class="min-w-0">
            <button data-setdef class="text-left text-xs font-bold ${j.uncapped ? 'text-stone-900 hover:text-teal-800 cursor-pointer' : 'text-stone-800 cursor-default'} flex items-center gap-1">
              <span>${getJobName(j.id)}</span>
              ${isDef ? '<span class="text-[10px] px-1 py-0.2 rounded bg-teal-700 text-amber-50 font-semibold">★默认</span>' : (j.uncapped ? '<span class="text-[9.5px] text-stone-400 font-normal">设为默认</span>' : '')}
            </button>
            <div class="text-[10.5px] text-stone-500 truncate mt-0.5">${jDesc}</div>
          </div>
          <div class="flex items-center gap-1 shrink-0">
            <button data-dec class="w-6 h-6 rounded bg-stone-100 hover:bg-stone-200 border border-stone-300 text-stone-800 font-bold text-xs">-</button>
            <span data-cnt class="mono text-xs font-bold text-teal-900 min-w-[40px] text-center">0</span>
            <button data-inc class="w-6 h-6 rounded bg-teal-700 hover:bg-teal-800 text-white font-bold text-xs">+</button>
            <button data-all class="px-1.5 h-6 rounded bg-amber-50 hover:bg-amber-100 border border-amber-300 text-amber-900 text-[10px] font-semibold">全派</button>
          </div>
        `;
        const defBtn = card.querySelector('[data-setdef]');
        if (j.uncapped) defBtn.addEventListener('click', () => setDefaultJob(j.id));
        card.querySelector('[data-dec]').addEventListener('click', () => assignJob(j.id, -1));
        card.querySelector('[data-inc]').addEventListener('click', () => assignJob(j.id, 1));
        card.querySelector('[data-all]').addEventListener('click', () => assignJob(j.id, 999));
        bindHover(card, 'job:' + j.id, () => {
          const cap = getJobCap(j.id);
          return {
            title: getJobName(j.id),
            tag: j.uncapped ? '不封顶岗位' : `岗位上限 ${cap}`,
            desc: jDesc,
            meta: j.uncapped ? '点击标题可设为新族人默认岗位' : `由「${getBldName(j.capBuilding)}」提供岗位名额`
          };
        });
        list.appendChild(card);
        jobEls[j.id] = {
          cntEl: card.querySelector('[data-cnt]')
        };
      }
    }

    for (const j of visibleJobs) {
      const refs = jobEls[j.id];
      if (!refs) continue;
      const n = state.jobs[j.id] || 0;
      const cap = getJobCap(j.id);
      refs.cntEl.textContent = j.uncapped ? String(n) : `${n}/${cap}`;
    }

    // 工匠打造重心选择
    const cfBar = document.getElementById('crafterFocusBar');
    const cfBtns = document.getElementById('crafterFocusBtns');
    if (cfBar && cfBtns) {
      const showCf = !!state.techs.workshop_tech;
      cfBar.classList.toggle('hidden', !showCf);
      if (showCf) {
        const opts = [{ id: 'auto', label: '均衡打造' }];
        for (const c of DATA.CRAFT_RESOURCES) {
          if (isCraftUnlocked(c.id)) opts.push({ id: c.id, label: getResName(c.id) });
        }
        const cfSig = originSig(state.origin) + '|' + state.crafterFocus + '|' + opts.map(o => o.id).join(',');
        if (cfSig !== sig.crafterFocus) {
          sig.crafterFocus = cfSig;
          cfBtns.innerHTML = '';
          for (const o of opts) {
            const b = document.createElement('button');
            const active = state.crafterFocus === o.id;
            b.className = `px-2 py-0.5 rounded border text-[11px] font-semibold transition ${active ? 'bg-teal-700 text-white border-teal-800' : 'bg-white text-stone-700 border-stone-300 hover:bg-amber-50'}`;
            b.textContent = o.label;
            b.addEventListener('click', () => {
              state.crafterFocus = o.id;
              renderJobsPanel(true);
            });
            cfBtns.appendChild(b);
          }
        }
      }
    }

    // 探路队与庆典/祭典
    const scPanel = document.getElementById('scoutAndRitePanel');
    const scTitle = document.getElementById('scoutAndRiteTitle');
    const scList = document.getElementById('scoutList');
    const scBadge = document.getElementById('scoutActiveBadge');
    const festBtn = document.getElementById('btnFestival');
    if (scPanel && scList) {
      const showSc = !!state.techs.watchtower_tech || !!state.techs.totem_rite;
      scPanel.classList.toggle('hidden', !showSc);
      if (scTitle) {
        scTitle.textContent = prof.isAquatic ? '海沟探路队与丰潮庆典' : '探路队与部落祭典';
      }
      if (showSc) {
        if (scBadge) {
          scBadge.classList.toggle('hidden', !state.scout.active);
          if (state.scout.active) {
            scBadge.textContent = `🧭 ${state.scout.name}中 · 剩 ${Math.ceil(state.scout.remaining)}秒`;
          }
        }
        if (festBtn) {
          const festName = prof.isAquatic ? '丰潮庆典' : '丰收祭典';
          const costTag = prof.isAquatic ? '65贝/18皮' : '65食/18皮';
          festBtn.classList.toggle('hidden', !state.techs.totem_rite);
          festBtn.disabled = state.festivalCooldown > 0 || !canAfford({ food: 65, furs: 18 });
          festBtn.textContent = state.festivalTimer > 0
            ? `🎉 ${festName}进行中 (${Math.ceil(state.festivalTimer)}s)`
            : (state.festivalCooldown > 0 ? `${festName}冷却 (${Math.ceil(state.festivalCooldown)}s)` : `🎉 ${festName} (${costTag})`);
        }

        const scSig = originSig(state.origin) + '|' + (state.techs.watchtower_tech ? '1' : '0') + '|' + (state.scout.active ? '1' : '0') + '|' + (state.jobs.guard || 0);
        if (scSig !== sig.scout) {
          sig.scout = scSig;
          scList.innerHTML = '';
          if (state.techs.watchtower_tech) {
            const mods = getMods();
            for (const m of DATA.SCOUT_MISSIONS) {
              const sv = getScoutView(m);
              const dur = Math.max(8, Math.round(m.baseDuration / mods.scoutSpeedMult));
              const canSend = !state.scout.active && (state.jobs.guard || 0) >= m.minGuards;
              const btn = document.createElement('button');
              btn.className = `evolve-btn p-2 text-left ${canSend ? '' : 'is-disabled'}`;
              btn.disabled = !canSend;
              btn.innerHTML = `
                <div class="flex items-center justify-between gap-1">
                  <span class="text-xs font-bold text-stone-900">${sv.name}</span>
                  <span class="mono text-[10px] text-teal-800">${dur}秒</span>
                </div>
                <div class="text-[10px] text-stone-600 mt-0.5 leading-snug">${sv.desc}</div>
                <div class="text-[10px] mono text-amber-800 mt-1">需 ${m.minGuards} 名${getJobName('guard')}</div>
              `;
              btn.addEventListener('click', () => startScoutMission(m.id));
              scList.appendChild(btn);
            }
          }
        }
      }
    }
  }

  // ----- 科技树总览页（持久 DOM） -----
  function renderTechTreePanel(force = false) {
    if (force) sig.techTree = '';
    const wrap = document.getElementById('techTreeSections');
    if (!wrap) return;
    const doneKeys = DATA.TECHS.map(t => (state.techs[t.id] ? '2' : (isTechAvailable(t) ? '1' : '0'))).join('');
    const curSig = originSig(state.origin) + '|' + doneKeys;
    if (curSig === sig.techTree) return;
    sig.techTree = curSig;

    const prof = getProfile();
    const tierMeta = prof.isAquatic ? [
      { tier: 1, title: '一阶 · 礁穴营地（贝刃引热、营建礁穴）' },
      { tier: 2, title: '二阶 · 海底聚落（藻贝养殖、礁坊哨阵）' },
      { tier: 3, title: '三阶 · 深海青铜前夜（导流胶砖、热泉炼铜）' }
    ] : [
      { tier: 1, title: '一阶 · 原始营地（打石生火、搭建住所）' },
      { tier: 2, title: '二阶 · 农耕定居（耕作采伐、工坊哨戒）' },
      { tier: 3, title: '三阶 · 青铜前夜（灌溉烧砖、探矿炼铜）' }
    ];

    wrap.innerHTML = '';
    for (const tm of tierMeta) {
      const box = document.createElement('div');
      box.className = 'space-y-1.5';
      box.innerHTML = `<div class="text-[11px] font-bold text-stone-700 px-0.5">${tm.title}</div>`;
      const grid = document.createElement('div');
      grid.className = 'grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-1.5';

      for (const t of DATA.TECHS.filter(x => x.tier === tm.tier)) {
        const done = !!state.techs[t.id];
        const avail = isTechAvailable(t);
        const tv = getTechView(t);
        const cost = getTechCost(t.id);
        const card = document.createElement('button');
        card.className = done
          ? 'rounded-lg bg-teal-50/90 border border-teal-400 p-2 text-left cursor-default'
          : (avail
            ? `evolve-btn p-2 text-left ${canAfford(cost) ? 'is-tech-ready' : ''}`
            : 'evolve-ghost-card p-2 text-left cursor-default');
        card.innerHTML = `
          <div class="flex items-center justify-between gap-1">
            <span class="text-xs font-bold ${done ? 'text-teal-950' : (avail ? 'text-stone-900' : 'text-stone-500')}">${tv.name}</span>
            <span class="text-[9.5px] px-1.5 py-0.2 rounded mono font-semibold ${done ? 'bg-teal-700 text-white' : (avail ? 'bg-amber-100 text-amber-900 border border-amber-300' : 'bg-stone-200 text-stone-600')}">
              ${done ? '已掌握' : (avail ? '可研究' : '待前置')}
            </span>
          </div>
          <div class="text-[10.5px] ${done ? 'text-teal-900/80' : 'text-stone-600'} mt-0.5 leading-snug">${tv.effectTag}</div>
          ${done ? '' : `<div class="text-[10px] mono mt-1 pt-1 border-t border-stone-200/70">${formatCostInline(cost)}</div>`}
        `;
        if (avail) {
          card.addEventListener('click', () => researchTech(t.id));
        }
        bindHover(card, 'techtree:' + t.id, () => ({
          title: tv.name,
          tag: done ? '已完成' : (avail ? '可研究' : '前置未解锁'),
          desc: tv.desc,
          meta: done ? tv.effectTag : getCostEtaText(cost)
        }));
        grid.appendChild(card);
      }
      box.appendChild(grid);
      wrap.appendChild(box);
    }
  }

  // ----- 部落特质页（透明展示 23 物种 / 9 类群 / 6 地形 / 早期印记全修正） -----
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
      ? `<img src="${spriteUri}" alt="${sp.name}" class="w-14 h-14 object-contain pixel-art-img rounded-lg bg-amber-50 border border-amber-300 p-1 shrink-0" />`
      : `<div class="w-14 h-14 rounded-lg bg-teal-100 border border-teal-300 flex items-center justify-center text-lg font-bold text-teal-900 shrink-0">${sp.name.slice(0, 1)}</div>`;

    const modeTags = [];
    if (prof.isAquatic) modeTags.push('<span class="px-1.5 py-0.2 rounded bg-teal-100 text-teal-900 border border-teal-300 text-[10px] font-semibold">🌊 水栖海底石器风貌</span>');
    if (prof.isFungi) modeTags.push('<span class="px-1.5 py-0.2 rounded bg-amber-100 text-amber-900 border border-amber-300 text-[10px] font-semibold">🍄 腐木菌床自动堆肥</span>');
    if (prof.isCarnivore) modeTags.push('<span class="px-1.5 py-0.2 rounded bg-orange-100 text-orange-900 border border-orange-300 text-[10px] font-semibold">🥩 烟熏狩猎营</span>');
    if (prof.isPlant) modeTags.push('<span class="px-1.5 py-0.2 rounded bg-emerald-100 text-emerald-900 border border-emerald-300 text-[10px] font-semibold">🌿 光合省粮与根系产石</span>');
    if (prof.isAvian) modeTags.push('<span class="px-1.5 py-0.2 rounded bg-sky-100 text-sky-900 border border-sky-300 text-[10px] font-semibold">🪶 高空双倍预警 · 省石</span>');
    if (mods.queueCapBonus > 0) modeTags.push(`<span class="px-1.5 py-0.2 rounded bg-teal-100 text-teal-900 border border-teal-300 text-[10px] font-semibold">🐙 队列上限 ${getQueueCap()} 格</span>`);

    heroEl.innerHTML = `
      <div class="flex flex-col sm:flex-row sm:items-center gap-3">
        ${spriteHtml}
        <div class="min-w-0 flex-1 space-y-1">
          <div class="flex flex-wrap items-center gap-1.5">
            <span class="text-sm font-bold text-stone-900">${sp.name}</span>
            <span class="text-[10.5px] px-1.5 py-0.2 rounded border ${genus.badgeCls} font-semibold">${genus.name} · ${sp.clade}</span>
            <span class="text-[10.5px] px-1.5 py-0.2 rounded bg-white border border-stone-300 text-stone-700 font-medium">地形：${hab.name}</span>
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
        : (fx.tone === 'neg'
          ? 'bg-rose-50/85 border-rose-300 text-rose-950'
          : 'bg-amber-50/85 border-amber-300 text-amber-950');
      const badgeCls = fx.tone === 'pos'
        ? 'bg-emerald-700 text-white'
        : (fx.tone === 'neg'
          ? 'bg-rose-700 text-white'
          : 'bg-amber-700 text-white');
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

  // ----- 右侧队列与部落日志（持久 DOM 签名守卫） -----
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
      row.className = 'flex items-center justify-between gap-1 px-1.5 py-1 rounded bg-amber-50/80 border border-stone-200';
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
        : (l.cat === 'milestone'
          ? 'bg-amber-50/90 border-amber-200 text-stone-800'
          : 'bg-stone-50/80 border-stone-200/80 text-stone-700');
      return `<div class="rounded px-1.5 py-1 border ${cls}"><span class="mono text-[9.5px] text-stone-400 mr-1">D${l.day}</span>${l.text}</div>`;
    }).join('');
  }

  // ----- 顶栏、手动按钮与左侧概况卡片高频更新 -----
  function syncZoneNavLabels() {
    const prof = getProfile();
    let active = SCENE.getActiveZone();
    if (active !== 'overview' && !DATA.isZoneUnlocked(active, state)) {
      SCENE.exitToOverview();
      active = 'overview';
    }
    const unlockSig = ['fire', 'club', 'bone_tools', 'farming'].map(k => (state.techs[k] ? '1' : '0')).join('');
    const zSig = originSig(state.origin) + '|' + active + '|' + unlockSig;
    if (zSig === sig.zoneNav) return;
    sig.zoneNav = zSig;

    const shortLabels = {
      overview: '总览',
      hearth: state.techs.fire ? (prof.isAquatic ? '热泉' : '篝火') : (prof.isAquatic ? '浅礁' : '营地'),
      farm: prof.isAquatic ? '藻田' : (prof.isFungi ? '菌床' : (prof.isCarnivore ? '熏肉' : '农田')),
      forest: prof.isAquatic ? '藻林' : '林地',
      quarry: '矿崖',
      river: prof.isAquatic ? '海沟' : '河岸'
    };
    document.querySelectorAll('.zone-nav-btn').forEach(btn => {
      const zid = btn.getAttribute('data-zone');
      const unlocked = zid === 'overview' || DATA.isZoneUnlocked(zid, state);
      const baseLbl = shortLabels[zid] || zid;
      btn.textContent = unlocked ? baseLbl : `🔒${baseLbl}`;
      btn.dataset.locked = unlocked ? '0' : '1';
      if (unlocked) {
        btn.title = zid === 'overview'
          ? (prof.isAquatic ? '海底部落总览' : '部落总览')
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
      btn.classList.toggle('hover:bg-stone-200/60', !unlocked);
    });

    const badge = document.getElementById('zoneStatusBadge');
    const exitBtn = document.getElementById('btnExitZone');
    const quickStatus = document.getElementById('stageQuickStatus');
    const unlockedCount = ['hearth', 'farm', 'forest', 'quarry', 'river'].filter(z => DATA.isZoneUnlocked(z, state)).length;
    if (active === 'overview') {
      if (badge) badge.textContent = prof.isAquatic ? '海底部落总览' : '部落总览';
      if (exitBtn) exitBtn.classList.add('hidden');
      if (quickStatus) quickStatus.textContent = `已开辟 ${unlockedCount}/5 个区域 · 点击已开辟区域进入互动 · 滚轮缩放`;
    } else {
      const zName = DATA.getZoneDisplayName(active, state, prof);
      if (badge) badge.textContent = `子场景：${zName}`;
      if (exitBtn) exitBtn.classList.remove('hidden');
      if (quickStatus) {
        quickStatus.textContent = prof.isAquatic
          ? '点击地标、藻田或干活族人鼓舞收获 · 滚轮缩小 / Esc 返回总览'
          : '点击地标、作物或干活族人鼓舞收获 · 滚轮缩小 / Esc 返回总览';
      }
    }
  }

  function refreshFastUI() {
    const prof = getProfile();
    const rates = lastRates || computeRates();
    const season = getSeason();
    const weather = getWeather();
    const night = isNightTime();
    const popCap = getPopCap();
    const pct = computeEraProgressPct();

    // 顶栏信息
    const titleEl = document.getElementById('tribeTitle');
    if (titleEl) titleEl.textContent = `${state.origin.speciesName}部落`;
    const tierEl = document.getElementById('tierBadge');
    if (tierEl) tierEl.textContent = getSettlementTier();

    const cwEl = document.getElementById('clockWeatherBadge');
    if (cwEl) {
      const wName = prof.isAquatic ? weather.oceanName : weather.landName;
      const dn = night ? '🌙 夜' : '☀ 昼';
      cwEl.textContent = state.techs.sundial
        ? `${dn} · ${season.icon}${season.name} 第${getDayInSeason()}天 · ${wName}`
        : `${dn} · ${wName}（${prof.isAquatic ? '立潮汐石标开启历法' : '建日晷开启历法'}）`;
    }

    const moraleEl = document.getElementById('moraleBadge');
    if (moraleEl) {
      moraleEl.textContent = `士气 ${rates.morale.value}%`;
      moraleEl.title = rates.morale.breakdown;
    }

    // 缺粮提示
    const warnEl = document.getElementById('foodWarnBadge');
    if (warnEl) warnEl.classList.toggle('hidden', !rates.starving);

    // 左侧手动采集按钮文案与显示
    document.getElementById('lblGatherFood').textContent = prof.manualLabels.food;
    document.getElementById('hintGatherFood').textContent = `+${getManualGain('food')} ${getResName('food')}`;
    document.getElementById('lblGatherLumber').textContent = prof.manualLabels.lumber;
    document.getElementById('hintGatherLumber').textContent = `+${getManualGain('lumber')} ${getResName('lumber')}`;

    const btnStone = document.getElementById('btnGatherStone');
    btnStone.classList.toggle('hidden', !isBaseResUnlocked('stone'));
    document.getElementById('lblGatherStone').textContent = prof.manualLabels.stone;
    document.getElementById('hintGatherStone').textContent = `+${getManualGain('stone')} ${getResName('stone')}`;

    const btnHunt = document.getElementById('btnGatherHunt');
    btnHunt.classList.toggle('hidden', !state.techs.club);
    const hg = getManualGain('hunt');
    document.getElementById('lblGatherHunt').textContent = prof.manualLabels.hunt;
    document.getElementById('hintGatherHunt').textContent = hg.furs > 0
      ? (prof.isAquatic ? `+${hg.food}贝 +${hg.furs}皮` : `+${hg.food}食 +${hg.furs}皮`)
      : `+${hg.food} ${getResName('food')}`;

    // 左侧部落概况卡片
    document.getElementById('statEraPct').textContent = `${pct}%`;
    document.getElementById('eraProgressBar').style.width = `${pct}%`;
    document.getElementById('nextGoalText').textContent = getNextGoalHint();
    document.getElementById('statPop').textContent = `${state.pop} / ${popCap}`;
    document.getElementById('popGrowthBar').style.width = `${Math.round(Math.min(1, state.popProgress) * 100)}%`;
    document.getElementById('statMorale').textContent = `${rates.morale.value}% (×${rates.morale.prodMult.toFixed(2)})`;
    const foodLbl = document.getElementById('lblFoodState');
    if (foodLbl) foodLbl.textContent = prof.isAquatic ? '储鲜状态' : '粮仓状态';
    document.getElementById('statFoodState').textContent = rates.starving
      ? '缺粮减产 -50%'
      : (rates.foodSpoil > 0.05 ? `腐败 -${fmt(rates.foodSpoil)}/s` : (prof.isAquatic ? '冷窖保鲜稳固' : '储粮稳固'));
    document.getElementById('statGuardPower').textContent = String(computeGuardPower());
    document.getElementById('statSpeciesMini').textContent = `${state.origin.speciesName} · ${state.origin.habitatName}`;

    const cerBtn = document.getElementById('btnOpenCeremony');
    if (cerBtn) cerBtn.classList.toggle('hidden', !(state.era1Completed || state.techs.bronze_smelt));

    // 标签页小徽标
    const jobsBadge = document.getElementById('jobsTabBadge');
    if (jobsBadge) jobsBadge.textContent = `${state.pop}/${popCap}`;
    const techDone = DATA.TECHS.filter(t => state.techs[t.id]).length;
    const techBadge = document.getElementById('techTabBadge');
    if (techBadge) techBadge.textContent = `${techDone}/${DATA.TECHS.length}`;

    // 袭扰警报横幅
    const raidBanner = document.getElementById('raidBanner');
    if (raidBanner) {
      const r = state.raid;
      const showRaid = r && r.phase !== 'none';
      raidBanner.classList.toggle('hidden', !showRaid);
      if (showRaid) {
        const def = computeGuardPower() + (r.manualHits || 0);
        document.getElementById('raidPhaseTag').textContent = r.phase === 'warn' ? '袭扰预警' : '正在袭扰';
        document.getElementById('raidTitle').textContent = `${r.name}（目标：${DATA.getZoneDisplayName(r.zone, state, prof)}）`;
        document.getElementById('raidCountdown').textContent = `${Math.ceil(r.remaining)}秒`;
        document.getElementById('raidDesc').textContent = `我方战力 ${def} vs 敌群战力 ${r.power} — 派守卫上岗或点击右侧按钮亲自协助驱赶！`;
      }
    }

    // 刷新各持久列表
    renderBaseResources();
    renderCraftResources();
    syncZoneNavLabels();
    if (activeTab === 'build') renderBuildPanel(false);
    else if (activeTab === 'jobs') renderJobsPanel(false);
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
    renderJobsPanel(force);
    renderTechTreePanel(force);
    renderTraitsPanel(force);
    renderQueue();
    renderLogs();
    refreshFastUI();
    if (!hoveredKey) setHoverBox(null);
  }

  function switchTab(tabName) {
    if (!['build', 'jobs', 'tech', 'traits'].includes(tabName)) return;
    activeTab = tabName;
    document.querySelectorAll('.evolve-tab').forEach(b => {
      b.classList.toggle('active', b.getAttribute('data-tab') === activeTab);
    });
    document.getElementById('panelBuild').classList.toggle('hidden', activeTab !== 'build');
    document.getElementById('panelJobs').classList.toggle('hidden', activeTab !== 'jobs');
    document.getElementById('panelTech').classList.toggle('hidden', activeTab !== 'tech');
    document.getElementById('panelTraits').classList.toggle('hidden', activeTab !== 'traits');
    const sc = document.getElementById('tabContentScroll');
    if (sc) sc.scrollTop = 0;
    refreshFastUI();
  }

  // =========================================================================
  // 12. 开局 / 继承史前存档 / 23 物种快速体验弹窗
  // =========================================================================
  let quickSelSpeciesId = 'homo_sapiens';
  let quickSelHabitatId = 'valley';
  let quickSelImprint1 = 'fluid_membrane';
  let quickSelImprint2 = 'heterotrophy';
  let quickFilter = 'all';

  function startNewTribe(origin) {
    state = createFreshState(origin);
    cachedOriginSig = '';
    if (SCENE.resetProgressionTracker) SCENE.resetProgressionTracker();
    SCENE.exitToOverview();
    saveGame();
    closeStartModal();
    renderAllPanels(true);
    setHoverBox(null);
    showToast(`欢迎【${state.origin.speciesName}】开启石器时代！`);
  }

  function renderInheritTab() {
    const box = document.getElementById('inheritDetectedBox');
    if (!box) return;
    const detected = detectEra0Origin();
    if (!detected) {
      box.innerHTML = `
        <div class="text-xs font-bold text-stone-700">未检测到已完成的史前物种档案</div>
        <p class="text-[11px] text-stone-600 mt-1">你可以先去 <a href="./index.html" class="text-teal-800 underline font-semibold">史前时代</a> 演化出自己的物种，或直接切到右侧「⚡ 快速体验」自由挑选全部 23 族立即游玩！</p>
      `;
      return;
    }
    const sp = SHARED.getSpeciesById(detected.speciesId);
    const genus = SHARED.getGenusById(detected.genusId);
    const spriteUri = SHARED.getSpeciesSpriteUri(sp);
    const impNames = (detected.imprints || []).map(id => SHARED.getEarlyImprintById(id)?.name).filter(Boolean);
    const prof = DATA.getTribeProfile(detected);

    box.innerHTML = `
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div class="flex items-center gap-3 min-w-0">
          ${spriteUri ? `<img src="${spriteUri}" alt="${sp.name}" class="w-12 h-12 object-contain pixel-art-img rounded-lg bg-amber-50 border border-amber-300 p-1 shrink-0" />` : ''}
          <div class="min-w-0">
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="px-1.5 py-0.2 rounded bg-teal-700 text-white text-[10px] font-bold">已检测到史前档案</span>
              <span class="text-sm font-bold text-stone-900">${sp.name}</span>
              <span class="text-[10.5px] text-stone-600">${genus.name} · ${detected.habitatName}</span>
            </div>
            <div class="text-[11px] text-stone-600 mt-0.5">${sp.tagline}${prof.isAquatic ? ' · 海底石器风貌' : ''}</div>
            <div class="text-[10.5px] text-teal-800 mt-0.5">早期印记：${impNames.length ? impNames.join('、') : '无'} · 熬过 ${detected.crisesSurvived.length} 场危机</div>
          </div>
        </div>
        <button id="btnStartInherited" class="px-4 py-2 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-bold shrink-0 shadow-xs transition">
          继承并开启石器时代 →
        </button>
      </div>
    `;
    document.getElementById('btnStartInherited').addEventListener('click', () => {
      startNewTribe(detected);
    });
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
      card.className = `rounded-lg border p-1.5 text-left flex items-center gap-2 transition ${sel ? 'bg-amber-100/90 border-amber-600 ring-1 ring-amber-400' : 'bg-white border-stone-300 hover:border-teal-500'}`;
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
      btn.addEventListener('click', () => {
        quickSelHabitatId = h.id;
        renderQuickTab();
      });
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
        b.className = `rounded-lg border px-2 py-1 text-left transition ${active ? 'bg-amber-50 border-amber-500 text-amber-950' : 'bg-stone-50 border-stone-300 text-stone-600'}`;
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
        ${prof.isAquatic ? '<span class="ml-1 px-1.5 py-0.2 rounded bg-teal-100 text-teal-900 text-[10px] font-semibold">海底石器风貌</span>' : ''}
        ${prof.isFungi ? '<span class="ml-1 px-1.5 py-0.2 rounded bg-amber-100 text-amber-900 text-[10px] font-semibold">腐木菌床堆肥</span>' : ''}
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
    const modal = document.getElementById('stoneStartModal');
    const closeBtn = document.getElementById('btnCloseStartModal');
    if (closeBtn) closeBtn.classList.toggle('hidden', !allowClose);
    renderInheritTab();
    renderQuickTab();
    const detected = detectEra0Origin();
    switchStartTab(defaultTab || (detected ? 'inherit' : 'quick'));
    modal.classList.remove('hidden');
    modal.classList.add('flex');
  }

  function closeStartModal() {
    const modal = document.getElementById('stoneStartModal');
    if (!modal) return;
    modal.classList.add('hidden');
    modal.classList.remove('flex');
  }

  // =========================================================================
  // 13. 视窗 16:9 适配与大屏切换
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
  // 14. 事件绑定、调试接口与主循环启动
  // =========================================================================
  function bindEvents() {
    // 批量购买按钮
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

    // 暂停 / 倍速 / 音效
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

    // 手动采集
    document.getElementById('btnGatherFood').addEventListener('click', () => doManualGather('food'));
    document.getElementById('btnGatherLumber').addEventListener('click', () => doManualGather('lumber'));
    document.getElementById('btnGatherStone').addEventListener('click', () => doManualGather('stone'));
    document.getElementById('btnGatherHunt').addEventListener('click', () => doManualGather('hunt'));

    // 驱赶袭扰 / 丰收祭典 / 重开仪式
    document.getElementById('btnRepelRaid').addEventListener('click', repelRaidClick);
    document.getElementById('btnFestival').addEventListener('click', triggerFestival);
    document.getElementById('btnOpenCeremony').addEventListener('click', openCeremonyModal);

    // 区域快捷切换 & 返回总览 & 标签开关 & 大屏
    document.querySelectorAll('.zone-nav-btn').forEach(btn => {
      const z = btn.getAttribute('data-zone');
      btn.addEventListener('click', () => {
        if (z === 'overview') {
          SCENE.exitToOverview();
        } else if (!DATA.isZoneUnlocked(z, state)) {
          handleLockedZoneClick(z);
          return;
        } else {
          SCENE.enterZone(z);
        }
        syncZoneNavLabels();
      });
      bindHover(btn, 'zonenav_' + z, () => {
        const prof = getProfile();
        if (z === 'overview') {
          return {
            title: prof.isAquatic ? '海底部落总览' : '部落总览',
            tag: '全景地图',
            desc: '俯瞰整座营地与周边荒野，观察随着科技解锁而逐步开辟的区域与地貌变化。',
            meta: '点击已开辟区域即可切入子场景'
          };
        }
        if (!DATA.isZoneUnlocked(z, state)) {
          const info = DATA.getZoneUnlockInfo(z, prof);
          return {
            title: info ? info.wildLabel : '未探索荒野',
            tag: '尚未开辟',
            desc: info ? info.lockedToast : '尚未满足开辟条件',
            meta: info ? info.unlockHint : ''
          };
        }
        return {
          title: DATA.getZoneDisplayName(z, state, prof),
          tag: '已开辟区域',
          desc: '点击切入该子场景，直接互动采集或鼓舞劳作中的族人。',
          meta: '快捷键 Esc 可随时返回部落总览'
        };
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

    // 主标签切换
    document.querySelectorAll('.evolve-tab').forEach(btn => {
      btn.addEventListener('click', () => switchTab(btn.getAttribute('data-tab')));
    });

    // 排队模式与键盘快捷键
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
        if (stageExpanded) setStageExpanded(false);
        else if (SCENE.getActiveZone() !== 'overview') {
          SCENE.exitToOverview();
          syncZoneNavLabels();
        }
      }
    });

    // 日志筛选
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

    // 开局弹窗控制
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
      startNewTribe({
        speciesId: quickSelSpeciesId,
        habitat: quickSelHabitatId,
        imprints: [quickSelImprint1, quickSelImprint2],
        crisesSurvived: [],
        source: 'quick'
      });
    });
    document.getElementById('btnCloseStartModal').addEventListener('click', closeStartModal);
    document.getElementById('btnParseEra0Code').addEventListener('click', () => {
      const inp = document.getElementById('inheritCodeInput');
      const msg = document.getElementById('inheritCodeMsg');
      try {
        const parsed = decodeJsonBase64(inp.value);
        const norm = SHARED.normalizeOrigin(parsed, 'era0_code');
        if (!norm) {
          msg.textContent = '无法识别其中的物种信息，请确认粘贴了完整的第 0 时代档案码。';
          return;
        }
        msg.textContent = `解析成功：【${norm.speciesName}】（${norm.habitatName}），正在载入...`;
        startNewTribe(norm);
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
        document.getElementById('saveFeedback').textContent = '石器存档码已复制到剪贴板！';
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
        document.getElementById('saveFeedback').textContent = '导入失败：不是有效的石器时代存档码。';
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
      showToast('已重置当前部落进度');
    });

    // 收官仪式弹窗
    document.getElementById('btnContinueSandbox').addEventListener('click', () => {
      const m = document.getElementById('ceremonyModal');
      m.classList.add('hidden');
      m.classList.remove('flex');
    });
    document.getElementById('btnCopyEra1Seed').addEventListener('click', () => {
      const res = state.era1Result || buildEra1Result();
      copyText(encodeJsonBase64(res)).then(() => {
        document.getElementById('ceremonyFeedback').textContent = '青铜衔接档案码已复制！已同步写入本地交接档案。';
      });
    });

    window.addEventListener('resize', fitStageViewport);
    if (window.ResizeObserver) {
      let lastW = 0;
      new ResizeObserver(() => {
        const w = document.getElementById('stageWrap')?.clientWidth || 0;
        if (Math.abs(w - lastW) < 1) return;
        lastW = w;
        fitStageViewport();
      }).observe(document.getElementById('stageWrap'));
    }
  }

  // 调试与测试预设接口（window.__stone）
  function loadPreset(presetName, speciesId, habitatId) {
    const spId = speciesId || state.origin.speciesId || 'homo_sapiens';
    const habId = habitatId || state.origin.habitat || SHARED.getRecommendedHabitat(spId);
    const imprints = state.origin.imprints && state.origin.imprints.length ? state.origin.imprints : ['fluid_membrane', 'heterotrophy'];
    state = createFreshState({ speciesId: spId, habitat: habId, imprints, crisesSurvived: ['oxygen', 'snowball'], source: 'preset' });
    cachedOriginSig = '';

    if (presetName === 'early') {
      state.techs = { club: true, bone_tools: true, fire: true, shelter: true, sundial: true, farming: true };
      state.buildings.housing = 2;
      state.buildings.farm = 2;
      state.pop = 4;
      state.peakPop = 4;
      state.resources = { food: 90, lumber: 85, stone: 70, furs: 0, knowledge: 30, copper: 0 };
      if (getProfile().hideFarmer) {
        state.jobs.idle = 4;
      } else {
        state.jobs.farmer = 2;
        state.jobs.idle = 2;
      }
      state.totalDays = 6;
    } else if (presetName === 'village') {
      const techs = ['club', 'bone_tools', 'fire', 'shelter', 'sundial', 'farming', 'stone_axe', 'quarrying', 'storage', 'cordage', 'workshop_tech', 'oral_tradition', 'watchtower_tech'];
      for (const t of techs) state.techs[t] = true;
      state.buildings = Object.assign(createZeroBuildings(), {
        housing: 6, farm: 4, lumber_camp: 2, quarry_pit: 2, shed: 2, granary: 2,
        hunting_camp: 2, workshop: 2, elder_circle: 2, palisade: 2
      });
      state.pop = Math.min(getPopCap(), 12);
      state.peakPop = state.pop;
      state.jobs = createZeroJobs();
      if (getProfile().hideFarmer) {
        state.jobs.lumberjack = 3;
        state.jobs.quarry = 2;
        state.jobs.hunter = 2;
        state.jobs.crafter = 2;
        state.jobs.scholar = 1;
        state.jobs.guard = 2;
      } else {
        state.jobs.farmer = 3;
        state.jobs.lumberjack = 2;
        state.jobs.quarry = 2;
        state.jobs.hunter = 1;
        state.jobs.crafter = 1;
        state.jobs.scholar = 1;
        state.jobs.guard = 2;
      }
      syncPopIntegrity();
      state.resources = { food: 380, lumber: 260, stone: 240, furs: 95, knowledge: 120, copper: 0 };
      state.crafts = { tools: 8, rope: 8, brick: 0 };
      state.totalDays = 28;
    } else if (presetName === 'bronze') {
      for (const t of DATA.TECHS) state.techs[t.id] = true;
      state.buildings = Object.assign(createZeroBuildings(), {
        housing: 9, farm: 5, lumber_camp: 3, quarry_pit: 3, shed: 3, granary: 2,
        hunting_camp: 2, workshop: 2, irrigation: 2, elder_circle: 3, palisade: 2,
        totem: 2, copper_mine: 2, kiln: 1
      });
      state.pop = Math.min(getPopCap(), 17);
      state.peakPop = state.pop;
      state.jobs = createZeroJobs();
      state.jobs.lumberjack = 3;
      state.jobs.quarry = 3;
      state.jobs.hunter = 2;
      state.jobs.crafter = 2;
      state.jobs.scholar = 3;
      state.jobs.guard = 2;
      if (!getProfile().hideFarmer) state.jobs.farmer = 2;
      else state.jobs.idle = 2;
      syncPopIntegrity();
      state.resources = { food: 650, lumber: 420, stone: 460, furs: 180, knowledge: 420, copper: 160 };
      state.crafts = { tools: 18, rope: 15, brick: 16 };
      state.totalDays = 64;
      state.era1Completed = true;
      state.era1Result = buildEra1Result();
    }

    if (SCENE.resetProgressionTracker) SCENE.resetProgressionTracker();
    if (SCENE.getActiveZone && SCENE.getActiveZone() !== 'overview' && !DATA.isZoneUnlocked(SCENE.getActiveZone(), state)) {
      SCENE.exitToOverview();
    }
    saveGame();
    closeStartModal();
    renderAllPanels(true);
    return state;
  }

  window.__stone = {
    state: () => state,
    mods: () => getMods(),
    profile: () => getProfile(),
    rates: () => lastRates || computeRates(),
    startWith(speciesId, habitatId, imprints) {
      startNewTribe({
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
    researchTech: (id) => researchTech(id),
    buildStructure: (id, single = true) => buildStructure(id, single),
    triggerRaid: () => startRaid(true),
    spawnSceneInteractive: (zoneId, kind) => SCENE.spawnInteractive && SCENE.spawnInteractive(zoneId, kind),
    setNight: (on) => { state.dayCycle = on ? 0.78 : 0.22; refreshFastUI(); return state.dayCycle; },
    sceneInfo: () => SCENE.getDebugInfo && SCENE.getDebugInfo(),
    openCeremony: () => openCeremonyModal(),
    save: saveGame
  };

  function boot() {
    // 1. 初始化像素视窗引擎
    const canvas = document.getElementById('pixelStageCanvas');
    SCENE.init(canvas, {
      onEnterZone: () => {
        AudioFX.tap(540, 0.055, 'triangle', 0.032);
        syncZoneNavLabels();
      },
      onExitOverview: () => {
        AudioFX.tap(420, 0.055, 'triangle', 0.032);
        syncZoneNavLabels();
      },
      onLockedZoneClick: handleLockedZoneClick,
      onZoneAction: handleZoneAction,
      onHoverChange: (info) => {
        if (!hoveredKey) setHoverBox(info);
      }
    });

    bindEvents();
    fitStageViewport();

    // 2. 启动策略：支持 ?from=era0 直达继承、自动载入本地 Era 1 存档、或首次引导弹窗
    const params = new URLSearchParams(window.location.search);
    const fromEra0 = params.get('from') === 'era0';
    const loaded = loadSavedGame();

    if (fromEra0) {
      const handoff = detectEra0Origin();
      if (handoff && (!loaded || state.origin.speciesId !== handoff.speciesId)) {
        // 如果从史前直达，自动打开继承确认弹窗（一键继承当前史前物种）
        renderAllPanels(true);
        openStartModal(loaded, 'inherit');
      } else if (handoff && !loaded) {
        startNewTribe(handoff);
      } else {
        renderAllPanels(true);
      }
    } else if (!loaded) {
      renderAllPanels(true);
      openStartModal(false);
    } else {
      renderAllPanels(true);
    }

    // 3. 真实时钟差主循环 + 100ms 持久 DOM 刷新 + 10s 自动存档
    let lastWallMs = Date.now();
    let lastUiMs = 0;
    let lastSaveMs = Date.now();
    let lastRafMs = performance.now();

    function frame(nowRaf) {
      const nowWall = Date.now();
      const wallDt = Math.min(120, Math.max(0, (nowWall - lastWallMs) / 1000));
      lastWallMs = nowWall;

      if (wallDt > 0) {
        // 大时间差（切后台返回）分小步平滑结算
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
        weather: getWeather(),
        isNight: isNightTime(),
        dayPhase: state.dayCycle,
        morale: rates.morale.value,
        pop: state.pop,
        popCap: getPopCap(),
        raid: state.raid,
        scout: state.scout,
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
