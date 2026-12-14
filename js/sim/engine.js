// 星火 Sim Core V3 · 无头纯逻辑模拟核心（Era 0 史前演化 → Era 1 石器 → Era 2 青铜 → Era 3 铁器机械 → T1 临界星火重置）
// 严格铁律：0 DOM / 0 WebGL / 0 音频 / 0 localStorage / 0 离线收益计算 / 100% 经济守恒
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(
      require('../data/index'),
      require('./prestige'),
      require('./formulas'),
      require('./visibility')
    );
  } else {
    root.STARFIRE_V3 = root.STARFIRE_V3 || {};
    const v3 = root.STARFIRE_V3;
    v3.engine = factory(v3.data, v3.prestige, v3.formulas, v3.visibility);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (DATA, PRESTIGE, F, VIS) {
  'use strict';

  function mulberry32(seed) {
    let a = (seed >>> 0) || 104729;
    return function () {
      a |= 0;
      a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function createFreshState(opts) {
    const o = opts || {};
    const prestige = PRESTIGE.sanitizePrestige(o.prestige);
    const seed = typeof o.planetSeed === 'number' && isFinite(o.planetSeed) ? Math.floor(o.planetSeed) : 104729;
    const startAtEra1 = !!o.skipEvolution;

    const origin = startAtEra1
      ? DATA.normalizeOrigin({
          speciesId: o.speciesId || 'homo_sapiens',
          habitat: o.habitat,
          planetAffixId: o.planetAffixId,
          planetSeed: seed,
          source: 'direct'
        })
      : DATA.normalizeOrigin({ speciesId: 'homo_sapiens', planetSeed: seed, planetAffixId: o.planetAffixId, source: 'evolution' });

    const res = {};
    for (const r of DATA.BASE_RESOURCES) res[r.id] = 0;
    for (const c of DATA.CRAFT_RESOURCES) res[c.id] = 0;
    if (startAtEra1) {
      res.food = 24;
      res.lumber = 14;
      res.stone = 10;
    }

    const buildings = {};
    for (const b of DATA.BUILDINGS) buildings[b.id] = 0;

    const jobs = {};
    for (const j of DATA.JOBS) jobs[j.id] = 0;
    if (startAtEra1) jobs.farmer = 1;

    const processRoutes = {};
    for (const sl of DATA.PROCESS_SLOTS) processRoutes[sl.id] = sl.defaultRoute;

    const polities = {};
    for (const p of DATA.POLITIES) {
      polities[p.id] = { influence: 0, defense: p.baseDefense, outposts: { trade_hall: false, academy_hall: false }, unified: false, raidCd: 0 };
    }

    const projects = {};
    for (const p of DATA.STAGED_PROJECTS) projects[p.id] = { rank: 0, pct: 0 };

    return {
      version: 3,
      era: startAtEra1 ? 1 : 0,
      simTime: 0,
      civTime: 0,
      rngState: (seed ^ 0x5A17) >>> 0,
      origin,
      prestige,
      challenges: Object.assign({}, o.challenges || {}),

      // Era 0 史前演化完整状态（A1 活体种群 × B 行星生态瓶 × 3 生物资源 × 32 器官 × 97 古生物节点 × 3 场大灭绝大考）
      evo: {
        gene: 0,
        atp: 0,
        biomass: 0,
        pop: 2,
        biosphere: { nutrients: 86, detritus: 18, rivals: 38, oxygen: 0.2, globalTempC: 16.0, asteroidKm: 0, dustPct: 0 },
        unlockedRes: { gene: true, atp: false, biomass: false },
        structs: Object.fromEntries(DATA.EVO_STRUCTURES.map(d => [d.id, 0])),
        techs: {},
        path: [],
        ageMa: 4000,
        seasonIdx: 0,
        seasonTimer: 55,
        cataclysm: null,
        completedCataclysms: {},
        bottlenecks: 0,
        step: 0
      },

      // 基础文明状态
      pop: startAtEra1 ? 1 : 0,
      popProgress: 0,
      res,
      buildings,
      jobs,
      techs: {},
      techBreakthroughs: {},
      buildQueue: [],

      // 实证样本
      specimens: { geo: 0, bio: 0, eng: 0, soc: 0 },
      archivedSpecimens: { geo: 0, bio: 0, eng: 0, soc: 0 },

      // 支柱 ① 地形探索与勘探（初始仅探明河畔原生林滩 Lv.0 待开发·0产出；近郊直探 / 远郊派真实闲置人口探险；驻队开采占真实人口）
      discoveredNodes: ['alluvial_grove'],
      activeNodes: [],
      nodeLevels: { alluvial_grove: 0 },
      surveyNearTask: null,
      surveyFarTask: null,
      surveyRunning: false,
      surveyProgress: 0,

      // 支柱 ② 通用仓库滑条分配权重（每大宗物资 0..10；废料默认 0）
      warehouseAlloc: {},

      // 支柱 ③ 产业网与三域生态
      processRoutes,
      webIntegrity: 0,
      eco: { biomass: 82, hydro: 84, atmo: 88 },

      // 支柱 ④ 实时市场、商帮大订单与走廊
      marketBias: {},
      marketShift: null,
      availableContracts: [],
      activeContracts: [],
      contractCounter: 0,
      polities,

      // 支柱 ⑤ 三层制度与四大社会阶级
      taxRate: 15,
      regime: 'tribal_council',
      equippedCharters: [],
      decreeActive: {},
      decreeCooldown: {},
      classDrift: { labor: 0, artisan: 0, merchant: 0, scholar: 0 },
      petitionCooldown: 20,
      petitionPressure: 0,
      activeEvent: null,

      // 分期工程
      projects,

      // 历法与天气
      day: 1,
      year: 1,
      seasonIdx: 0,
      weatherIdx: 0,
      weatherTimer: 35,

      // 统计与日志
      stats: {
        knowledgeSpent: 0,
        contractsCompleted: 0,
        starvationSec: 0,
        raidsWon: 0,
        specimensUsed: 0,
        peakPop: startAtEra1 ? 1 : 0
      },
      logs: [
        startAtEra1
          ? `【星火纪元】${origin.speciesName}在${origin.habitatName}（${origin.planetAffixName}）${origin.habitat === 'ocean' ? '点亮第一缕深海文明星火' : '点燃第一缕文明星火'}。`
          : '【Era 0 史前演化】海底热泉化学汤中出现第一条自复制核酸链……点击复制遗传物质开启演化。'
      ]
    };
  }

  class StarfireSimEngine {
    constructor(opts) {
      this.state = createFreshState(opts);
      this._audioQueue = [];
      this._cachedProfile = null;
      this._cachedComputed = null;
      this._refreshDerived();
    }

    _rand() {
      this.state.rngState = (Math.imul(this.state.rngState, 1664525) + 1013904223) >>> 0;
      return this.state.rngState / 4294967296;
    }

    _log(msg) {
      this.state.logs.push(msg);
      if (this.state.logs.length > 80) this.state.logs.splice(0, this.state.logs.length - 80);
    }

    _emitAudio(type, payload) {
      this._audioQueue.push(Object.assign({ type, t: Math.floor(this.state.simTime) }, payload || {}));
      if (this._audioQueue.length > 100) this._audioQueue.shift();
    }

    drainAudioEvents() {
      const out = this._audioQueue.slice();
      this._audioQueue.length = 0;
      return out;
    }

    _refreshDerived() {
      this._cachedProfile = DATA.computeTraitProfile(this.state.origin);
      if (this.state.era >= 1) {
        this._cachedComputed = F.computeRates(this.state, this._cachedProfile);
        this.state.webIntegrity = this._cachedComputed.web.integrity;
      } else {
        this._cachedComputed = null;
      }
    }

    _clampResToCaps() {
      const s = this.state;
      if (s.era < 1) return;
      const profile = this._cachedProfile || DATA.computeTraitProfile(s.origin);
      const comp = F.computeRates(s, profile);
      for (const r of DATA.BASE_RESOURCES) {
        if (!F.isBaseResUnlocked(s, r)) continue;
        const cap = comp.caps[r.id] || 0;
        if ((s.res[r.id] || 0) > cap) s.res[r.id] = cap;
      }
    }

    getProfile() { return this._cachedProfile; }
    getComputed() { return this._cachedComputed; }

    getVisualSnapshot() {
      return VIS.computeVisualSnapshot(this.state, this._cachedComputed, this._cachedProfile);
    }

    getUISnapshot() {
      return VIS.computeUISnapshot(this.state, this._cachedComputed, this._cachedProfile);
    }

    exportState() {
      return JSON.parse(JSON.stringify(this.state));
    }

    // 严格遵守用户决策 5：导入存档绝不计算离线时间收益！
    importState(raw) {
      if (!raw || typeof raw !== 'object') return { ok: false, reason: '无效存档' };
      const fresh = createFreshState({ skipEvolution: raw.era >= 1, prestige: raw.prestige, planetSeed: raw.origin && raw.origin.planetSeed });
      this.state = Object.assign(fresh, JSON.parse(JSON.stringify(raw)));
      this.state.prestige = PRESTIGE.sanitizePrestige(this.state.prestige);
      this.state.origin = DATA.normalizeOrigin(this.state.origin);
      if (typeof this.state.civTime !== 'number' || !isFinite(this.state.civTime)) {
        this.state.civTime = this.state.era >= 1 ? (this.state.simTime || 0) : 0;
      }
      if (typeof this.state.petitionPressure !== 'number' || !isFinite(this.state.petitionPressure)) {
        this.state.petitionPressure = 0;
      }
      if (this.state.evo) {
        this.state.evo.structs = Object.assign({}, fresh.evo.structs, this.state.evo.structs || {});
        this.state.evo.unlockedRes = Object.assign({}, fresh.evo.unlockedRes, this.state.evo.unlockedRes || {});
        this.state.evo.biosphere = Object.assign({}, fresh.evo.biosphere, this.state.evo.biosphere || {});
        if (!this.state.evo.techs || typeof this.state.evo.techs !== 'object') this.state.evo.techs = {};
        if (!Array.isArray(this.state.evo.path)) this.state.evo.path = [];
        if (!this.state.evo.completedCataclysms || typeof this.state.evo.completedCataclysms !== 'object') {
          this.state.evo.completedCataclysms = {};
        }
        if (typeof this.state.evo.pop !== 'number' || !isFinite(this.state.evo.pop) || this.state.evo.pop < 1) {
          this.state.evo.pop = 2;
        }
        if (typeof this.state.evo.ageMa !== 'number') this.state.evo.ageMa = 4000;
        if (typeof this.state.evo.seasonIdx !== 'number') this.state.evo.seasonIdx = 0;
        if (typeof this.state.evo.seasonTimer !== 'number') this.state.evo.seasonTimer = 45;
        if (typeof this.state.evo.bottlenecks !== 'number') this.state.evo.bottlenecks = 0;
        for (const r of DATA.EVO_RESOURCES) {
          if (typeof this.state.evo[r.id] !== 'number') this.state.evo[r.id] = 0;
        }
        delete this.state.evo.perks;
        delete this.state.evo.imprints;
      }
      if (!this.state.nodeLevels || typeof this.state.nodeLevels !== 'object') {
        this.state.nodeLevels = Object.assign({}, fresh.nodeLevels);
      }
      if (!Array.isArray(this.state.discoveredNodes)) this.state.discoveredNodes = ['alluvial_grove'];
      if (!Array.isArray(this.state.activeNodes)) this.state.activeNodes = [];
      // 剔除 Lv.0 未开发节点，严守 Lv.0 不可驻队
      this.state.activeNodes = this.state.activeNodes.filter(nid => (this.state.nodeLevels[nid] || 0) >= 1);
      if (this.state.surveyNearTask === undefined) this.state.surveyNearTask = null;
      if (this.state.surveyFarTask === undefined) this.state.surveyFarTask = null;
      if (!this.state.warehouseAlloc || typeof this.state.warehouseAlloc !== 'object') {
        this.state.warehouseAlloc = {};
      }
      for (const p of DATA.POLITIES) {
        if (!this.state.polities[p.id]) this.state.polities[p.id] = fresh.polities[p.id];
        if (!this.state.polities[p.id].outposts || typeof this.state.polities[p.id].outposts !== 'object') {
          this.state.polities[p.id].outposts = { trade_hall: false, academy_hall: false };
        }
      }
      // 显式忽略 savedAt，不做任何离线补算
      delete this.state.savedAt;
      this._refreshDerived();
      return { ok: true };
    }

    _payCost(cost, isEvo) {
      if (!VIS.canAfford(this.state, cost, isEvo)) return false;
      for (const [k, v] of Object.entries(cost)) {
        if (isEvo) this.state.evo[k] = Math.max(0, (this.state.evo[k] || 0) - v);
        else {
          this.state.res[k] = Math.max(0, (this.state.res[k] || 0) - v);
          if (k === 'knowledge') this.state.stats.knowledgeSpent += v;
        }
      }
      return true;
    }

    _triggerEvoCataclysmIfReady() {
      const ev = this.state.evo;
      if (!ev || ev.cataclysm) return;
      const cid = F.getEvoPendingCataclysm(ev);
      if (!cid) return;
      const def = DATA.EVO_CATACLYSMS[cid];
      if (!def) return;
      const bio = ev.biosphere || (ev.biosphere = { nutrients: 86, detritus: 18, rivals: 38, oxygen: 0.2, globalTempC: 16.0, asteroidKm: 0, dustPct: 0 });
      if (cid === 'great_oxidation') {
        bio.oxygen = Math.max(bio.oxygen || 0.2, 1.4);
      } else if (cid === 'snowball_earth') {
        bio.globalTempC = Math.max(typeof bio.globalTempC === 'number' ? bio.globalTempC : 15.6, 15.6);
      } else if (cid === 'cretaceous_impact') {
        bio.asteroidKm = 38.0;
        bio.dustPct = 0;
      }
      ev.cataclysm = {
        id: cid,
        phase: 'warning',
        remainingSec: def.warnSec,
        totalSec: def.warnSec,
        peakStartPop: Math.max(2, ev.pop || 2),
        bottleneckHit: false,
        thawing: false,
        depletedLogged: false
      };
      if (typeof def.ageMa === 'number') ev.ageMa = Math.min(ev.ageMa, def.ageMa);
      this._log(`⚠ 【行星物理预警 · ${def.title}】${def.warnDesc}`);
      this._emitAudio('cataclysm_warning', { cataclysmId: cid });
    }

    // =========================================================================
    // 核心时间步进 step(dt)（支持 1x–100x 倍速平滑切片）
    // =========================================================================
    step(dtSeconds) {
      let rem = Math.max(0, Number(dtSeconds) || 0);
      if (rem <= 0) return;
      const maxSlice = 1.0;
      while (rem > 1e-6) {
        const dt = Math.min(rem, maxSlice);
        this._stepSlice(dt);
        rem -= dt;
      }
      this._refreshDerived();
    }

    _stepSlice(dt) {
      const s = this.state;
      s.simTime += dt;

      // ---------- Era 0 史前演化步进（Verhulst 活体种群 × 动态行星生态瓶 × 3 生物资源 × 行星物理大考） ----------
      if (s.era === 0) {
        const ev = s.evo;
        const st = F.computeEvoStats(s);
        const unlocked = ev.unlockedRes || { gene: true };
        const isPeak = !!(ev.cataclysm && ev.cataclysm.phase === 'peak');
        const season = st.season;

        // 1. 活体种群 Verhulst S 型繁殖与峰期真实折损（12% 瓶颈保底防死锁，触底则错失大爆发）
        if (st.reserveDepleted && ev.cataclysm && !ev.cataclysm.depletedLogged) {
          ev.cataclysm.depletedLogged = true;
          const rName = (DATA.EVO_RES_BY_ID[st.cataclysm.targetRes] && DATA.EVO_RES_BY_ID[st.cataclysm.targetRes].name) || '血包';
          this._log(`🚨 【${rName}血包归零！】失能穿透触发：种群损耗 ×2.4、其他代谢僵直 ×0.50，请急点手动催化抢救！`);
        } else if (!st.reserveDepleted && ev.cataclysm && ev.cataclysm.depletedLogged) {
          ev.cataclysm.depletedLogged = false;
        }
        const prevPop = Math.max(1, ev.pop || 2);
        let nextPop = prevPop + st.popGrowthPerSec * dt;
        if (isPeak && st.catProfile && !st.catProfile.immune) {
          const floorPop = Math.max(2, (ev.cataclysm.peakStartPop || prevPop) * 0.12);
          if (nextPop <= floorPop) {
            nextPop = floorPop;
            if (!ev.cataclysm.bottleneckHit) {
              ev.cataclysm.bottleneckHit = true;
              ev.bottlenecks = (ev.bottlenecks || 0) + 1;
              this._log('⚠ 【种群瓶颈触底！】群落勉强守住 12% 最小火种度险，但错失本次灾后生态大爆发红利！');
            }
          }
        }
        ev.pop = F.clamp(nextPop, 1, st.carryingCap);

        // 2. 动态行星生态瓶演替（Lotka-Volterra 密度制约 + 拥挤过载压力 + 行星物理仪表演化）
        const bio = ev.biosphere || (ev.biosphere = { nutrients: 86, detritus: 18, rivals: 38, oxygen: 0.2, globalTempC: 16.0, asteroidKm: 0, dustPct: 0 });
        if (typeof bio.globalTempC !== 'number') bio.globalTempC = 16.0;
        if (typeof bio.asteroidKm !== 'number') bio.asteroidKm = 0;
        if (typeof bio.dustPct !== 'number') bio.dustPct = 0;
        const occ = ev.pop / Math.max(1, st.carryingCap);
        const overPress = occ > 0.90 ? (1 + (occ - 0.90) * 5.5) : (occ <= 0.75 ? 0.75 : 1.0);
        const ruleKey = st.kingdom || 'cell';

        // 化学汤：热泉补充 vs 细胞/竞争者消耗（过载时加速压榨）
        const nutIn = 2.5 * (season.nutMult || 1.0) * (1 - (bio.nutrients || 60) / 115);
        const nutOut = (ruleKey === 'cell' ? 1.55 * (0.35 + occ * 0.65) * overPress : 0.45) + ((bio.rivals || 30) / 100) * 0.65;
        bio.nutrients = F.clamp((bio.nutrients || 60) + (nutIn - nutOut) * dt, 20, 100);

        // 原生竞争者：密度制约自然振荡（动物捕食随猎物存量缩放，在 25%~78% 自然波动）
        const curRiv = bio.rivals || 38;
        const rivalNatural = 2.6 * (season.rivalMult || 1.0) * (1 - curRiv / 100) + (curRiv < 32 ? (32 - curRiv) * 0.09 : 0);
        const rivalHunt = ruleKey === 'animal' ? (1.95 * (curRiv / 50) * (0.45 + occ * 0.75) * overPress) : 0;
        const rivalCatLoss = isPeak ? 2.4 * (curRiv / 60) : 0;
        const rivalBoomRebound = (ev.cataclysm && ev.cataclysm.phase === 'boom') ? 1.4 : 0;
        bio.rivals = F.clamp(curRiv + (rivalNatural + rivalBoomRebound - rivalHunt - rivalCatLoss) * dt, 22, 92);

        // 腐殖质：自然凋落 + 动物残骸 + 大考峰期井喷 vs 真菌密度制约分解
        const curDet = bio.detritus || 18;
        const detIn = 1.05 + occ * 0.75 + (ruleKey === 'animal' ? 1.15 : 0) + (isPeak ? (ev.cataclysm.id === 'cretaceous_impact' ? 7.5 : 4.8) : 0);
        const detOut = 0.75 * (curDet / 45) + (ruleKey === 'fungi' ? 1.55 * (curDet / 50) * (0.40 + occ * 0.70) * overPress : 0.25);
        bio.detritus = F.clamp(curDet + (detIn - detOut) * dt, 14, 100);

        // 行星物理参数自然演替（非当前危机主导参数平缓回归常态）
        const activeCatId = ev.cataclysm ? ev.cataclysm.id : null;
        if (activeCatId !== 'great_oxidation') {
          let oxyTarget = ev.completedCataclysms && ev.completedCataclysms.great_oxidation ? 16.8 : (ev.techs && ev.techs.motility ? 1.3 : 0.35);
          if (ruleKey === 'plant') oxyTarget = Math.max(oxyTarget, 22.5);
          bio.oxygen = F.clamp((bio.oxygen || 0.2) + (oxyTarget - (bio.oxygen || 0.2)) * 0.03 * dt, 0.1, 32);
        }
        if (activeCatId !== 'snowball_earth') {
          const tempTarget = 16.5;
          bio.globalTempC = F.clamp(bio.globalTempC + (tempTarget - bio.globalTempC) * 0.04 * dt, -40, 28);
        }
        if (activeCatId !== 'cretaceous_impact') {
          bio.asteroidKm = 0;
          bio.dustPct = Math.max(0, bio.dustPct - 1.2 * dt);
        }

        // 3. 3 大核心生物资源实时净变化（含峰期真实消耗，严格封顶非负；若种群跌落缩容亦即时同步封顶）
        const effCaps = ev.pop < prevPop ? F.computeEvoStats(s).caps : st.caps;
        for (const r of DATA.EVO_RESOURCES) {
          if (!unlocked[r.id]) continue;
          const cap = effCaps[r.id] || r.baseCap;
          ev[r.id] = F.clamp((ev[r.id] || 0) + (st.rates[r.id] || 0) * dt, 0, cap);
        }

        // 4. 3 场行星物理大考状态机（完全由 O₂ % / 全球均温 °C / 轨道距离 km + 尘埃 % 驱动切换！）
        if (ev.cataclysm) {
          const def = DATA.EVO_CATACLYSMS[ev.cataclysm.id];
          let advancePhase = false;
          if (ev.cataclysm.phase === 'warning') {
            if (ev.cataclysm.id === 'great_oxidation') {
              bio.oxygen = Math.min(16.0, (bio.oxygen || 1.4) + (4.6 / def.warnSec) * dt);
              ev.cataclysm.remainingSec = Math.max(0, (6.0 - bio.oxygen) / (4.6 / def.warnSec));
              if (bio.oxygen >= 6.0) advancePhase = true;
            } else if (ev.cataclysm.id === 'snowball_earth') {
              bio.globalTempC -= (15.6 / def.warnSec) * dt;
              ev.cataclysm.remainingSec = Math.max(0, bio.globalTempC / (15.6 / def.warnSec));
              if (bio.globalTempC <= 0.0) { bio.globalTempC = 0.0; advancePhase = true; }
            } else if (ev.cataclysm.id === 'cretaceous_impact') {
              bio.asteroidKm = Math.max(0, bio.asteroidKm - (38.0 / def.warnSec) * dt);
              ev.cataclysm.remainingSec = Math.max(0, bio.asteroidKm / (38.0 / def.warnSec));
              if (bio.asteroidKm <= 0.0) { bio.asteroidKm = 0; advancePhase = true; }
            }
          } else if (ev.cataclysm.phase === 'peak') {
            if (ev.cataclysm.id === 'great_oxidation') {
              bio.oxygen = Math.min(16.2, (bio.oxygen || 6.0) + (10.0 / def.peakSec) * dt);
              ev.cataclysm.remainingSec = Math.max(0, (16.0 - bio.oxygen) / (10.0 / def.peakSec));
              if (bio.oxygen >= 16.0) advancePhase = true;
            } else if (ev.cataclysm.id === 'snowball_earth') {
              const freezeRate = 38.0 / (def.peakSec * 0.64);
              const thawRate = 38.0 / (def.peakSec * 0.36);
              if (!ev.cataclysm.thawing) {
                bio.globalTempC -= freezeRate * dt;
                if (bio.globalTempC <= -38.0) {
                  bio.globalTempC = -38.0;
                  ev.cataclysm.thawing = true;
                  this._log('🌋 【极寒触底 · 火山温室启封】海底火山释放二氧化碳，全球均温开始自 -38°C 缓慢回暖破冰！');
                }
                ev.cataclysm.remainingSec = Math.max(0, (bio.globalTempC + 38.0) / freezeRate + def.peakSec * 0.36);
              } else {
                bio.globalTempC += thawRate * dt;
                ev.cataclysm.remainingSec = Math.max(0, (0 - bio.globalTempC) / thawRate);
                if (bio.globalTempC >= 0.0) { bio.globalTempC = 0.0; advancePhase = true; }
              }
            } else if (ev.cataclysm.id === 'cretaceous_impact') {
              bio.dustPct = Math.max(15.0, bio.dustPct - (80.0 / def.peakSec) * dt);
              ev.cataclysm.remainingSec = Math.max(0, (bio.dustPct - 15.0) / (80.0 / def.peakSec));
              if (bio.dustPct <= 15.0) advancePhase = true;
            }
          } else {
            // boom 生态位填充期
            ev.cataclysm.remainingSec -= dt;
            if (ev.cataclysm.id === 'snowball_earth') bio.globalTempC = Math.min(17.0, bio.globalTempC + 0.36 * dt);
            if (ev.cataclysm.id === 'cretaceous_impact') bio.dustPct = Math.max(0, bio.dustPct - 1.2 * dt);
            if (ev.cataclysm.remainingSec <= 0) advancePhase = true;
          }

          if (advancePhase) {
            if (ev.cataclysm.phase === 'warning') {
              ev.cataclysm.phase = 'peak';
              ev.cataclysm.remainingSec = def.peakSec;
              ev.cataclysm.totalSec = def.peakSec;
              ev.cataclysm.peakStartPop = Math.max(2, ev.pop || 2);
              ev.cataclysm.bottleneckHit = false;
              ev.cataclysm.thawing = false;
              ev.cataclysm.depletedLogged = false;
              if (def.id === 'cretaceous_impact') bio.dustPct = 95.0;
              this._log(`🔥 【大灭绝峰期 · ${def.title}】${def.peakDesc}`);
              this._emitAudio('cataclysm_peak', { cataclysmId: def.id });
            } else if (ev.cataclysm.phase === 'peak') {
              ev.completedCataclysms[def.id] = true;
              if (!ev.cataclysm.bottleneckHit) {
                ev.cataclysm.phase = 'boom';
                ev.cataclysm.remainingSec = def.boomSec;
                ev.cataclysm.totalSec = def.boomSec;
                this._log(`🌟 【${def.boomTitle}！】${def.boomDesc}`);
                this._emitAudio('cataclysm_boom', { cataclysmId: def.id });
              } else {
                ev.cataclysm = null;
                this._log(`【险渡大考 · ${def.title}】种群从瓶颈中喘息复苏，继续演化。`);
                this._triggerEvoCataclysmIfReady();
              }
            } else {
              ev.cataclysm = null;
              this._log(`【生态回归常态】${def.boomTitle}红利期结束，演化继续推进。`);
              this._triggerEvoCataclysmIfReady();
            }
          }
        } else {
          this._triggerEvoCataclysmIfReady();
        }

        // 5. 古气候洋流节律（55s 一季 ≈ 3.7m 一古年）
        ev.seasonTimer = (ev.seasonTimer || 55) - dt;
        if (ev.seasonTimer <= 0) {
          ev.seasonTimer = 55;
          ev.seasonIdx = ((ev.seasonIdx || 0) + 1) % DATA.EVO_SEASONS.length;
        }

        // 6. 地质年代推进（不超过下一可走节点的 ageMa）
        const availNodes = DATA.EVO_NODES.filter(n => F.isEvoNodeAvailable(ev, n) && typeof n.ageMa === 'number');
        if (availNodes.length > 0) {
          const floorMa = Math.max(...availNodes.map(n => n.ageMa));
          if (ev.ageMa > floorMa + 0.5) {
            ev.ageMa = Math.max(floorMa, ev.ageMa - Math.max(0.05, (ev.ageMa - floorMa) * 0.008) * dt);
          }
        }

        ev.step = Object.keys(ev.techs || {}).length;
        return;
      }

      // ---------- Era 1–3 文明步进 ----------
      const profile = this._cachedProfile || DATA.computeTraitProfile(s.origin);
      const isAq = !!profile.isAquatic;
      const comp = F.computeRates(s, profile);
      s.webIntegrity = comp.web.integrity;

      // 1. 日历与天气推进（独立使用 civTime，确保 Era 0 觉醒进 Era 1 必从第 1 年春第 1 天起算）
      s.civTime = (s.civTime || 0) + dt;
      const totalDays = Math.floor(s.civTime / DATA.SECONDS_PER_DAY) + 1;
      s.day = ((totalDays - 1) % DATA.DAYS_PER_SEASON) + 1;
      s.seasonIdx = Math.floor((totalDays - 1) / DATA.DAYS_PER_SEASON) % 4;
      s.year = Math.floor((totalDays - 1) / (DATA.DAYS_PER_SEASON * 4)) + 1;

      s.weatherTimer -= dt;
      if (s.weatherTimer <= 0) {
        s.weatherTimer = 30 + Math.floor(this._rand() * 25);
        const roll = this._rand();
        const droughtP = 0.10 + (profile.mods.droughtChanceBonus || 0);
        if (s.seasonIdx === 3 && roll < 0.30) s.weatherIdx = 4; // storm
        else if (s.seasonIdx === 1 && roll < droughtP) s.weatherIdx = 3; // drought
        else if (roll < 0.45) s.weatherIdx = 0; // sunny
        else if (roll < 0.76) s.weatherIdx = 1; // cloudy
        else s.weatherIdx = 2; // rain
      }

      // 2. 应用资源产耗（严格非负、物理仓容上限封顶）
      for (const r of DATA.BASE_RESOURCES) {
        if (!F.isBaseResUnlocked(s, r)) continue;
        const cap = comp.caps[r.id] || 0;
        const delta = (comp.rates[r.id] || 0) * dt;
        s.res[r.id] = F.clamp((s.res[r.id] || 0) + delta, 0, cap);
      }
      for (const c of DATA.CRAFT_RESOURCES) {
        if (c.unlockTech && !s.techs[c.unlockTech]) continue;
        const delta = (comp.rates[c.id] || 0) * dt;
        s.res[c.id] = Math.max(0, (s.res[c.id] || 0) + delta);
      }

      // 3. 人口增长与饥荒统计（绝不饿死清零，温和停滞）
      if ((s.res.food || 0) <= 0.05 && s.pop > 0 && (comp.rates.food || 0) < 0) {
        s.stats.starvationSec += dt;
      } else if (s.pop < comp.popInfo.popCap) {
        const foodOk = (s.res.food || 0) >= 6 || (comp.rates.food || 0) > 0.15;
        if (foodOk) {
          const gRate = (0.065 + (s.res.food || 0) / Math.max(80, comp.caps.food || 100) * 0.04) *
            profile.mods.popGrowthMult * comp.social.classMods.popGrowthMult;
          s.popProgress += gRate * dt;
          if (s.popProgress >= 1) {
            const add = Math.min(comp.popInfo.popCap - s.pop, Math.floor(s.popProgress));
            s.pop += add;
            s.popProgress -= add;
            if (s.pop > s.stats.peakPop) s.stats.peakPop = s.pop;
            // 新出生人口默认归入农夫保障粮食，若肉食族/农夫充足则归入林木
            const foodNet = comp.rates.food || 0;
            if (foodNet < 1.2) s.jobs.farmer = Math.min(comp.popInfo.jobCaps.farmer, (s.jobs.farmer || 0) + add);
            else s.jobs.lumberjack = Math.min(comp.popInfo.jobCaps.lumberjack, (s.jobs.lumberjack || 0) + add);
          }
        }
      }

      // 4. 实证样本沉淀
      for (const sp of DATA.SPECIMENS) {
        const r = comp.specimenRates[sp.id] || 0;
        if (r > 0) s.specimens[sp.id] = Math.min(25, (s.specimens[sp.id] || 0) + r * dt);
      }

      // 5. 支柱 ① 地形探索与勘探进度（近郊 0 人直探 + 远郊真实人口探险队，探明后落定 Lv.0 待开发）
      this._reconcilePopulationCrew();
      const scoutSpeed = profile.mods.scoutSpeedMult * comp.civic.mods.scoutSpeedMult;
      const completeDiscovery = (nodeId, isFar) => {
        const picked = DATA.SURVEY_NODE_BY_ID[nodeId];
        if (!picked) return;
        if (!s.discoveredNodes.includes(picked.id)) s.discoveredNodes.push(picked.id);
        if (s.nodeLevels[picked.id] === undefined) s.nodeLevels[picked.id] = 0;
        const specId = (picked.id === 'fertile_river_valley' || picked.id === 'fossil_bed') ? 'bio' : 'geo';
        s.specimens[specId] = Math.min(25, (s.specimens[specId] || 0) + (isFar ? 0.75 : 0.45));
        const nName = isAq ? picked.oceanName : picked.name;
        const readyBlds = [];
        const pendingBlds = [];
        for (const bid of (picked.unlocksBuildings || [])) {
          const bdef = DATA.BUILDING_BY_ID[bid];
          const bName = DATA.getBuildingName(bid, s.techs, isAq);
          if (bdef && (!bdef.unlockTech || s.techs[bdef.unlockTech])) readyBlds.push(bName);
          else pendingBlds.push(bName);
        }
        let unlockMsg = '';
        if (readyBlds.length > 0) unlockMsg += `，已解锁主城蓝图【${readyBlds.join('、')}】`;
        if (pendingBlds.length > 0) unlockMsg += `，已满足【${pendingBlds.join('、')}】地形前置（待研发对应科技后解锁）`;
        const crewMsg = isFar ? `（${picked.exploreCrew} 名探险队员已安全归队）` : '';
        this._log(`【地形探明 · Lv.0 待开发】发现「${nName}」${crewMsg}${unlockMsg}；投入开发资金升至 Lv.1 或直升 Lv.2 后即可派驻开采小队！`);
        this._emitAudio('survey_discovered', { nodeId: picked.id, zoneType: picked.zoneType });
      };

      if (s.surveyNearTask) {
        s.surveyNearTask.elapsed += scoutSpeed * dt;
        if (s.surveyNearTask.elapsed >= s.surveyNearTask.totalSec) {
          const doneId = s.surveyNearTask.nodeId;
          s.surveyNearTask = null;
          completeDiscovery(doneId, false);
        }
      }
      if (s.surveyFarTask) {
        s.surveyFarTask.elapsed += scoutSpeed * dt;
        if (s.surveyFarTask.elapsed >= s.surveyFarTask.totalSec) {
          const doneId = s.surveyFarTask.nodeId;
          s.surveyFarTask = null; // 远郊探险队自动归队释放闲置人口！
          completeDiscovery(doneId, true);
        }
      }
      s.surveyRunning = !!(s.surveyNearTask || s.surveyFarTask);
      s.surveyProgress = s.surveyFarTask
        ? F.clamp(s.surveyFarTask.elapsed / Math.max(1, s.surveyFarTask.totalSec), 0, 1)
        : (s.surveyNearTask ? F.clamp(s.surveyNearTask.elapsed / Math.max(1, s.surveyNearTask.totalSec), 0, 1) : 0);

      // 6. 支柱 ③ 三域生态脉搏演化
      if (comp.web.unlocked) {
        for (const d of ['biomass', 'hydro', 'atmo']) {
          const prev = s.eco[d];
          s.eco[d] = F.clamp(prev + (comp.ecoDelta[d] || 0) * dt, 8, 100);
          if (prev >= 40 && s.eco[d] < 40) {
            const dName = isAq ? DATA.ECO_DOMAIN_BY_ID[d].oceanName : DATA.ECO_DOMAIN_BY_ID[d].name;
            this._log(`【生态红线告警】${dName}跌入红区（${Math.round(s.eco[d])}），建议切换闭环工艺或建设复育设施！`);
            this._emitAudio('eco_alert', { domain: d });
          }
        }
      }

      // 7. 支柱 ④ 市场价格均值回归、动态景气事件、商帮大订单与实体派驻设施影响力推进
      for (const k of Object.keys(s.marketBias)) {
        const v = s.marketBias[k];
        if (Math.abs(v) < 0.002) delete s.marketBias[k];
        else s.marketBias[k] = v * Math.pow(0.985, dt);
      }
      if (s.techs.barter_law) {
        if (!s.marketShift || s.marketShift.ttl <= 0) {
          const validShifts = DATA.MARKET_SHIFTS.filter(m => !m.minEra || m.minEra <= s.era);
          const pick = validShifts[Math.floor(this._rand() * validShifts.length)];
          s.marketShift = { id: pick.id, ttl: 150 + Math.floor(this._rand() * 70) };
        } else {
          s.marketShift.ttl -= dt;
        }

        // 刷出可用商帮大订单（最多保留 3 份）
        s.availableContracts = s.availableContracts.filter(c => { c.ttl -= dt; return c.ttl > 0; });
        s.activeContracts = s.activeContracts.filter(c => {
          c.ttl -= dt;
          if (c.ttl <= 0) {
            this._log(`【商帮契约】订单（${DATA.getResName(c.reqRes, isAq)} ×${c.reqAmt}）已逾期失效。`);
            return false;
          }
          return true;
        });
        if (s.availableContracts.length < 3 && this._rand() < 0.014 * dt) {
          this._spawnContract(profile, comp);
        }

        // 实体派驻设施（驻外商馆 / 联合学社）稳步推高影响力与突袭冷却
        for (const pol of DATA.POLITIES) {
          const ps = s.polities[pol.id];
          if (!ps) continue;
          if (ps.raidCd > 0) ps.raidCd = Math.max(0, ps.raidCd - dt);
          if (ps.unified) continue;
          const op = ps.outposts || {};
          if (op.trade_hall) {
            const oDef = DATA.POLITY_OUTPOST_BY_ID.trade_hall;
            ps.influence = Math.min(100, ps.influence + oDef.influenceRate * dt * (comp.civic.mods.contractMult || 1));
          }
          if (op.academy_hall) {
            const oDef = DATA.POLITY_OUTPOST_BY_ID.academy_hall;
            ps.influence = Math.min(100, ps.influence + oDef.influenceRate * dt);
          }
        }
      }

      // 8. 支柱 ⑤ 紧急法令计时、阶级满意度缓归、以及真实阶级请愿压力推进
      let capChanged = false;
      for (const did of Object.keys(s.decreeActive)) {
        s.decreeActive[did] = Math.max(0, s.decreeActive[did] - dt);
        if (s.decreeActive[did] <= 0) {
          delete s.decreeActive[did];
          if (did === 'emergency_storage') capChanged = true;
        }
      }
      for (const did of Object.keys(s.decreeCooldown)) {
        s.decreeCooldown[did] = Math.max(0, s.decreeCooldown[did] - dt);
        if (s.decreeCooldown[did] <= 0) delete s.decreeCooldown[did];
      }
      for (const cid of ['labor', 'artisan', 'merchant', 'scholar']) {
        if (s.classDrift[cid]) s.classDrift[cid] *= Math.pow(0.992, dt);
      }
      if (comp.social.unlocked && !s.activeEvent) {
        s.petitionCooldown = Math.max(0, (s.petitionCooldown || 0) - dt);
        const tenseClasses = Object.values(comp.social.classes).filter(c => c.tense);
        if (tenseClasses.length > 0) {
          tenseClasses.sort((a, b) => a.approval - b.approval);
          if (s.petitionCooldown <= 0) {
            s.petitionPressure = Math.min(100, (s.petitionPressure || 0) + (100 / 28) * dt);
            if (s.petitionPressure >= 100) {
              this._triggerClassPetition(tenseClasses[0], profile);
              s.petitionCooldown = 25;
              s.petitionPressure = 0;
            }
          }
        } else {
          s.petitionPressure = Math.max(0, (s.petitionPressure || 0) - 5 * dt);
        }
      }

      // 9. 建造队列自动消化
      if (s.buildQueue.length > 0) {
        const nextId = s.buildQueue[0];
        const bld = DATA.BUILDING_BY_ID[nextId];
        const surveyOk = !bld || !bld.reqSurveyNode || (s.discoveredNodes || []).includes(bld.reqSurveyNode);
        const cost = F.getBuildingCost(s, nextId, profile, comp.civic, comp.social);
        if (surveyOk && VIS.canAfford(s, cost, false)) {
          s.buildQueue.shift();
          this._buildImmediate(nextId, profile, comp);
        }
      }
      if (capChanged) this._clampResToCaps();
    }

    _reconcilePopulationCrew() {
      const s = this.state;
      if (s.era < 1) return;
      const jobSum = Object.values(s.jobs || {}).reduce((a, v) => a + (v || 0), 0);
      // 清理任何非法 Lv.0 驻队
      s.activeNodes = (s.activeNodes || []).filter(nid => (s.nodeLevels && s.nodeLevels[nid] || 0) >= 1);
      while (jobSum + F.getSurveyCrewUsage(s).totalSurveyCrew > (s.pop || 0)) {
        if (s.activeNodes.length > 0) {
          s.activeNodes.pop();
        } else if (s.surveyFarTask) {
          s.surveyFarTask = null;
        } else {
          break;
        }
      }
    }

    _spawnContract(profile, comp) {
      const s = this.state;
      const pol = DATA.POLITIES[Math.floor(this._rand() * DATA.POLITIES.length)];
      const unlockedWants = pol.wants.filter(rid => {
        const d = DATA.BASE_RES_BY_ID[rid] || DATA.CRAFT_RES_BY_ID[rid];
        return d && (!d.unlockTech || s.techs[d.unlockTech]);
      });
      if (unlockedWants.length === 0) unlockedWants.push('lumber', 'stone');
      const shift = s.marketShift && DATA.MARKET_SHIFT_BY_ID[s.marketShift.id];
      const reqRes = (shift && this._rand() < 0.45 && (!DATA.CRAFT_RES_BY_ID[shift.orderRes] || s.techs[DATA.CRAFT_RES_BY_ID[shift.orderRes].unlockTech]))
        ? shift.orderRes
        : unlockedWants[Math.floor(this._rand() * unlockedWants.length)];

      const isCraft = !!DATA.CRAFT_RES_BY_ID[reqRes];
      const baseDef = DATA.BASE_RES_BY_ID[reqRes] || DATA.CRAFT_RES_BY_ID[reqRes];
      const scale = s.era === 1 ? 1.0 : (s.era === 2 ? 2.1 : 3.8);
      const reqAmt = isCraft
        ? Math.max(4, Math.round((4 + this._rand() * 5) * scale))
        : Math.max(25, Math.round((32 + this._rand() * 36) * scale));

      const mult = (comp.civic.mods.contractMult || 1) * (comp.social.classMods.contractMult || 1) *
        (comp.surveyBonuses ? comp.surveyBonuses.tradeSpecialtyMult : 1.0) *
        (1 + ((s.projects.proj_canal_toll && s.projects.proj_canal_toll.rank) || 0) * 0.10) *
        ((s.projects.wonder_bronze && s.projects.wonder_bronze.rank >= 1) ? 1.20 : 1.0);
      const rewardGold = Math.round(reqAmt * (baseDef.basePrice || 10) * 1.38 * mult);

      const bonusPool = ['copper', 'tin', 'iron_ore', 'coal', 'silica'].filter(id => {
        const d = DATA.BASE_RES_BY_ID[id];
        return d && (!d.unlockTech || s.techs[d.unlockTech]);
      });
      const rewardBonusRes = bonusPool.length > 0 ? bonusPool[Math.floor(this._rand() * bonusPool.length)] : null;
      const rewardBonusAmt = rewardBonusRes ? Math.max(12, Math.round(18 * scale)) : 0;

      s.contractCounter++;
      s.availableContracts.push({
        id: 'ord_' + s.contractCounter,
        polityId: pol.id,
        reqRes,
        reqAmt,
        rewardGold,
        rewardBonusRes,
        rewardBonusAmt,
        ttl: 300
      });
    }

    _triggerClassPetition(cls, profile) {
      const isAq = !!(profile && profile.isAquatic);
      const foodWord = isAq ? '藻贝' : '粮';
      const goldWord = isAq ? '珠贝' : '金';
      const atmoWord = isAq ? '溶氧平衡' : '大气';
      const map = {
        labor: {
          title: `${cls.name}联名陈情`,
          desc: isAq
            ? '高强度采掘或偏高税率令基层采工疲惫不堪，请愿团提出了两条折中方案：'
            : '高强度采掘或偏高税率令基层劳工疲惫不堪，请愿团提出了两条折中方案：',
          options: [
            { id: 'relief', label: `拨${foodWord}减负（耗 60 ${foodWord}，${cls.shortLabel || '劳工'}满意 +16，生态恢复 +8）` },
            { id: 'enforce', label: `维持配额（${cls.shortLabel || '劳工'}满意 -4，短期采掘维持全速）` }
          ]
        },
        artisan: {
          title: `${cls.name}闭环工艺倡议`,
          desc: isAq
            ? '技师行会抗议沉渣滞留与热泉压差失衡，请求拨款优化礁坊设施：'
            : '工匠行会抗议废渣滞留与炉况失衡，请求拨款优化工坊设施：',
          options: [
            { id: 'relief', label: `拨款技改（耗 120 ${goldWord}，${cls.shortLabel || '工匠'}满意 +16，获地矿样本 +1）` },
            { id: 'enforce', label: `暂缓技改（${cls.shortLabel || '工匠'}满意 -4，保留国库储备）` }
          ]
        },
        merchant: {
          title: `${cls.name}商税请愿`,
          desc: isAq
            ? '洋商与城礁市民认为当前税负与管制偏严，请求扶持洋流商贸：'
            : '商帮与城邦市民认为当前税负与管制偏严，请求扶持商贸：',
          options: [
            { id: 'relief', label: `发放通商凭引（降税 3%，${cls.shortLabel || '商贾'}满意 +16，获社会样本 +1）` },
            { id: 'enforce', label: `坚守国库税率（${cls.shortLabel || '商贾'}满意 -4）` }
          ]
        },
        scholar: {
          title: `${cls.name}${isAq ? '清流与经费上书' : '晴空与经费上书'}`,
          desc: isAq
            ? '观测塔与铭典学者联名上书，反映热排浊流或经费紧张影响了实证研究：'
            : '观象台与书院学者联名上书，反映大气烟尘或经费紧张影响了实证研究：',
          options: [
            { id: 'relief', label: `拨付学社专款（耗 140 ${goldWord}，学者满意 +16，获工程样本 +1、${atmoWord} +8）` },
            { id: 'enforce', label: '暂缓专款（学者满意 -4）' }
          ]
        }
      };
      const cfg = map[cls.id];
      this.state.activeEvent = Object.assign({ id: 'pet_' + cls.id, classId: cls.id }, cfg);
      this._log(`【阶级请愿】${cfg.title}`);
    }

    _buildImmediate(bldId, profile, comp) {
      const s = this.state;
      const bld = DATA.BUILDING_BY_ID[bldId];
      if (!bld || !VIS.isBuildingVisible(s, bld)) return { ok: false, reason: '建筑未解锁' };
      if (bld.reqSurveyNode && !(s.discoveredNodes || []).includes(bld.reqSurveyNode)) {
        const nd = DATA.SURVEY_NODE_BY_ID[bld.reqSurveyNode];
        const nName = nd ? (profile.isAquatic ? nd.oceanName : nd.name) : bld.reqSurveyNode;
        return { ok: false, reason: `须先在【地形探索】探明「${nName}」` };
      }
      const cost = F.getBuildingCost(s, bldId, profile, comp.civic, comp.social);
      if (!this._payCost(cost, false)) return { ok: false, reason: '资源不足' };
      s.buildings[bldId] = (s.buildings[bldId] || 0) + 1;
      this._emitAudio('building_built', { buildingId: bldId, count: s.buildings[bldId] });
      return { ok: true, count: s.buildings[bldId] };
    }

    // =========================================================================
    // 唯一写入口：dispatch(action)
    // =========================================================================
    dispatch(action) {
      if (!action || typeof action !== 'object') return { ok: false, reason: '无效动作' };
      const s = this.state;
      const type = action.type;
      let res = { ok: false, reason: `未知动作: ${type}` };

      // ---------- Era 0 动作（3 资源严格守恒催化 × 32 器官建造 × 97 节点演化 × 智慧觉醒） ----------
      if (type === 'evo_click') {
        if (s.era !== 0) return { ok: false, reason: '已离开史前演化阶段' };
        const ev = s.evo;
        const st = F.computeEvoStats(s);
        const target = action.target || 'gene';
        if (target === 'atp') {
          if (!ev.unlockedRes || !ev.unlockedRes.atp) return { ok: false, reason: '尚未解锁 ATP 代谢' };
          if ((ev.gene || 0) + 1e-6 < st.atpClickCost || (ev.atp || 0) >= st.caps.atp - 1e-6) {
            return { ok: false, reason: `需 ${st.atpClickCost} 遗传物质或 ATP 已满` };
          }
          ev.gene = Math.max(0, (ev.gene || 0) - st.atpClickCost);
          ev.atp = Math.min(st.caps.atp, (ev.atp || 0) + st.atpClickGain);
          res = { ok: true, target: 'atp', cost: { gene: st.atpClickCost }, gain: st.atpClickGain };
        } else if (target === 'biomass') {
          if (!ev.unlockedRes || !ev.unlockedRes.biomass) return { ok: false, reason: '尚未解锁生物质积累' };
          if ((ev.atp || 0) + 1e-6 < st.biomassClickCost || (ev.biomass || 0) >= st.caps.biomass - 1e-6) {
            return { ok: false, reason: `需 ${st.biomassClickCost} ATP 或生物质已满` };
          }
          ev.atp = Math.max(0, (ev.atp || 0) - st.biomassClickCost);
          ev.biomass = Math.min(st.caps.biomass, (ev.biomass || 0) + st.biomassClickGain);
          res = { ok: true, target: 'biomass', cost: { atp: st.biomassClickCost }, gain: st.biomassClickGain };
        } else {
          if ((ev.gene || 0) >= st.caps.gene - 1e-6) return { ok: false, reason: '遗传物质已满' };
          ev.gene = Math.min(st.caps.gene, (ev.gene || 0) + st.clickGene);
          if ((ev.pop || 2) < st.carryingCap * 0.5) {
            ev.pop = Math.min(st.carryingCap, (ev.pop || 2) + 0.35);
          }
          res = { ok: true, target: 'gene', gain: st.clickGene };
        }
      } else if (type === 'evo_buy') {
        if (s.era !== 0) return { ok: false, reason: '已离开史前演化阶段' };
        const def = DATA.EVO_STRUCT_BY_ID[action.structId];
        if (!def || !F.isEvoStructUnlocked(s.evo, def)) return { ok: false, reason: '器官尚未解锁或不在当前演化阶位' };
        const cost = F.getEvoStructCost(s, def.id);
        if (!this._payCost(cost, true)) return { ok: false, reason: '生物资源不足' };
        s.evo.structs[def.id] = (s.evo.structs[def.id] || 0) + 1;
        res = { ok: true, structId: def.id, count: s.evo.structs[def.id] };
      } else if (type === 'evo_node') {
        if (s.era !== 0) return { ok: false, reason: '已离开史前演化阶段' };
        const ev = s.evo;
        const n = DATA.EVO_NODE_BY_ID[action.nodeId];
        if (!n) return { ok: false, reason: '未知演化节点' };
        if (!F.isEvoNodeAvailable(ev, n)) return { ok: false, reason: '该节点前置未满足或已被互斥锁闭' };
        if (n.requiresCataclysm && !(ev.completedCataclysms && ev.completedCataclysms[n.requiresCataclysm])) {
          const cd = DATA.EVO_CATACLYSMS[n.requiresCataclysm];
          return { ok: false, reason: `须先渡过地质大考「${cd ? cd.title : n.requiresCataclysm}」峰期方可进入下一纪元！` };
        }
        if (n.minPop && (ev.pop || 0) + 1e-6 < n.minPop) {
          return { ok: false, reason: `活体种群不足：需 N ≥ ${n.minPop.toLocaleString()}（当前 ${Math.floor(ev.pop || 0).toLocaleString()}，请扩 K！）` };
        }
        const cost = F.getEvoNodeCost(s, n.id);
        if (!this._payCost(cost, true)) return { ok: false, reason: '生物资源不足' };
        const prevTier = F.getActiveEvoTier(ev);
        const prevBiome = F.getEvoBiomesStatus(ev).current;
        ev.techs[n.id] = true;
        if (!Array.isArray(ev.path)) ev.path = [];
        if (!ev.path.includes(n.id)) ev.path.push(n.id);
        if (Array.isArray(n.unlockRes)) {
          for (const r of n.unlockRes) ev.unlockedRes[r] = true;
        }
        if (typeof n.ageMa === 'number') ev.ageMa = Math.min(ev.ageMa, n.ageMa);
        ev.step = Object.keys(ev.techs).length;

        if (n.isLeaf) {
          const sp = DATA.SPECIES_BY_ID[n.species];
          this._log(`🌟 【物种定型 · ${sp ? sp.name : n.name}】历经亿万年演化抵达终点形态，准备点燃智慧星火步入 Era 1！`);
        } else if (n.group) {
          const g = DATA.EVO_GROUPS[n.group];
          this._log(`【进化分岔 · ${g ? g.title : n.group}】选择「${n.name}」！`);
        } else {
          this._log(`【演化突破】达成「${n.name}」！`);
        }

        if (n.id === 'aerobic_respiration') {
          this._log('⚡ 【内共生升维】所有「跨膜质子泵」已原地升维为「内共生线粒体」，ATP 产出与上限翻倍！');
        }
        const nextBiome = F.getEvoBiomesStatus(ev).current;
        if (nextBiome.id !== prevBiome.id) {
          this._log(`🌊 【生态带跃迁 · ${nextBiome.name}】种群承载力 K 跃升至 ${nextBiome.baseK.toLocaleString()}，群落即将迎来指数级扩散！`);
        }
        const nextTier = F.getActiveEvoTier(ev);
        if (nextTier.realm !== prevTier.realm) {
          this._log(`【器官跃迁 · ${nextTier.title}】${nextTier.hint}`);
        }
        this._triggerEvoCataclysmIfReady();
        this._emitAudio('evo_node', { nodeId: n.id, isFork: !!n.group, isLeaf: !!n.isLeaf });
        res = {
          ok: true,
          nodeId: n.id,
          tierChanged: nextTier.realm !== prevTier.realm,
          biomeChanged: nextBiome.id !== prevBiome.id,
          leafSpecies: n.isLeaf ? n.species : null
        };
      } else if (type === 'evo_awaken') {
        if (s.era !== 0) return { ok: false, reason: '已离开史前演化阶段' };
        const ev = s.evo;
        const leafId = F.getEvoLeafSpecies(ev);
        if (!leafId) return { ok: false, reason: '请先在进化树抵达终点物种节点' };
        if (ev.cataclysm && ev.cataclysm.phase === 'peak') {
          const def = DATA.EVO_CATACLYSMS[ev.cataclysm.id];
          return { ok: false, reason: `正在经历「${def ? def.title : ev.cataclysm.id}」大考峰期，请硬扛渡过后再觉醒！` };
        }
        const done = ev.completedCataclysms || {};
        const missingCatId = DATA.EVO_CATACLYSM_ORDER.find(cid => !done[cid]);
        if (missingCatId) {
          const def = DATA.EVO_CATACLYSMS[missingCatId];
          return { ok: false, reason: `需先渡过全部 3 场地质大灭绝大考（尚余「${def ? def.title : missingCatId}」）方可觉醒文明！` };
        }
        this._enterEra1WithOrigin(leafId, action.habitat, action.planetAffixId);
        res = { ok: true, speciesId: leafId };
      } else if (type === 'skip_evolution') {
        if (s.era !== 0) return { ok: false, reason: '已处于文明阶段' };
        this._enterEra1WithOrigin(action.speciesId || 'homo_sapiens', action.habitat, action.planetAffixId);
        res = { ok: true, speciesId: s.origin.speciesId };
      } else if (type === 'buy_crispr') {
        const out = PRESTIGE.buyCrisprUpgrade(s.prestige, action.upgradeId);
        if (!out.ok) return out;
        s.prestige = out.prestige;
        this._log(`【CRISPR 基因改造】升级「${DATA.CRISPR_BY_ID[action.upgradeId].name}」至 Lv.${out.newLevel}！`);
        res = { ok: true, newLevel: out.newLevel };
      } else if (type === 'set_challenges') {
        s.challenges = Object.assign({}, action.challenges || {});
        res = { ok: true };
      } else if (s.era >= 1) {
        // ---------- Era 1–3 动作 ----------
        const profile = this._cachedProfile;
        const isAq = !!(profile && profile.isAquatic);
        const goldWord = isAq ? '珠贝' : '金币';
        const comp = this._cachedComputed;

        if (type === 'gather') {
          const rDef = DATA.BASE_RES_BY_ID[action.resId];
          if (!rDef || !rDef.clickYield) return { ok: false, reason: '该资源不可手采' };
          const toolBonus = s.techs.stone_tools ? 1.35 : 1.0;
          const gain = rDef.clickYield * toolBonus * profile.mods.gatherClickMult;
          const cap = comp.caps[rDef.id] || 100;
          s.res[rDef.id] = Math.min(cap, (s.res[rDef.id] || 0) + gain);
          res = { ok: true, gain };
        } else if (type === 'build') {
          res = this._buildImmediate(action.buildingId, profile, comp);
        } else if (type === 'queue_build') {
          const maxQ = (2 + (profile.mods.queueCapBonus || 0) + PRESTIGE.getQueueBonus(s.prestige)) * PRESTIGE.getQueueMult(s.prestige);
          const bld = DATA.BUILDING_BY_ID[action.buildingId];
          if (!bld || !VIS.isBuildingVisible(s, bld)) return { ok: false, reason: '建筑未解锁' };
          if (bld.reqSurveyNode && !(s.discoveredNodes || []).includes(bld.reqSurveyNode)) {
            const nd = DATA.SURVEY_NODE_BY_ID[bld.reqSurveyNode];
            const nName = nd ? (isAq ? nd.oceanName : nd.name) : bld.reqSurveyNode;
            return { ok: false, reason: `须先在【地形探索】探明「${nName}」再加入队列` };
          }
          if (s.buildQueue.length >= maxQ) return { ok: false, reason: `队列已满 (${maxQ})` };
          s.buildQueue.push(action.buildingId);
          res = { ok: true };
        } else if (type === 'remove_queue') {
          const idx = Number(action.index);
          if (idx >= 0 && idx < s.buildQueue.length) { s.buildQueue.splice(idx, 1); res = { ok: true }; }
        } else if (type === 'craft') {
          if (s.challenges && s.challenges.no_manual_craft) return { ok: false, reason: '当前挑战禁止手动精制' };
          const cdef = DATA.CRAFT_RES_BY_ID[action.craftId];
          if (!cdef || (cdef.unlockTech && !s.techs[cdef.unlockTech])) return { ok: false, reason: '该精制品未解锁' };
          const times = Math.max(1, Math.min(25, Math.floor(Number(action.amount) || 1)));
          let crafted = 0;
          const yieldPer = PRESTIGE.getCraftYieldMult(s.prestige, s.challenges) * profile.mods.craftMult;
          for (let i = 0; i < times; i++) {
            if (!this._payCost(cdef.recipe, false)) break;
            s.res[cdef.id] = (s.res[cdef.id] || 0) + yieldPer;
            crafted++;
          }
          res = crafted > 0 ? { ok: true, crafted } : { ok: false, reason: '原料不足' };
        } else if (type === 'set_job') {
          const jdef = DATA.JOB_BY_ID[action.jobId];
          if (!jdef || !VIS.isJobVisible(s, jdef)) return { ok: false, reason: '岗位未解锁' };
          const cur = s.jobs[jdef.id] || 0;
          const cap = comp.popInfo.jobCaps[jdef.id] || 0;
          const free = F.getUnemployedPop(s);
          let target = action.count !== undefined ? Math.floor(Number(action.count)) : cur + Math.floor(Number(action.delta) || 0);
          target = F.clamp(target, 0, Math.min(cap, cur + free));
          s.jobs[jdef.id] = target;
          res = { ok: true, workers: target };
        } else if (type === 'research') {
          const tk = DATA.TECH_BY_ID[action.techId];
          if (!tk || s.techs[tk.id] || !VIS.isTechVisible(s, tk)) return { ok: false, reason: '科技当前不可研发' };
          const cost = F.getTechCost(s, tk.id, profile, comp.civic);
          if (!this._payCost(cost, false)) return { ok: false, reason: '资源或知识不足' };
          s.techs[tk.id] = true;
          this._log(`【科技突破】完成「${DATA.getTechName(tk.id, isAq)}」：${DATA.getTechEff(tk.id, isAq)}`);
          this._emitAudio('tech_researched', { techId: tk.id });
          if (tk.advancesEra && tk.advancesEra > s.era) {
            s.era = tk.advancesEra;
            this._log(`【时代跃迁】文明正式步入 Era ${s.era} · ${isAq ? DATA.ERAS[s.era].oceanName : DATA.ERAS[s.era].name}！`);
            this._emitAudio('era_advance', { era: s.era });
          }
          res = { ok: true, era: s.era };
        } else if (type === 'specimen_breakthrough') {
          const tk = DATA.TECH_BY_ID[action.techId];
          if (!tk || s.techs[tk.id] || !VIS.isTechVisible(s, tk)) return { ok: false, reason: '目标科技不可破壁' };
          const dom = tk.domain;
          if ((s.specimens[dom] || 0) < 1) return { ok: false, reason: '对应领域实证样本不足 1 份' };
          const curDisc = s.techBreakthroughs[tk.id] || 0;
          if (curDisc >= 0.45) return { ok: false, reason: '该科技已达破壁上限 (-45%)' };
          const addDisc = 0.25 + (comp.civic.mods.breakthroughPctBonus || 0);
          s.specimens[dom] -= 1;
          s.techBreakthroughs[tk.id] = Math.min(0.45, curDisc + addDisc);
          s.stats.specimensUsed += 1;
          this._log(`【实证破壁】消耗 1 份${DATA.SPECIMEN_BY_ID[dom].name}，削减「${DATA.getTechName(tk.id, isAq)}」知识门槛！`);
          res = { ok: true, discount: s.techBreakthroughs[tk.id] };
        } else if (type === 'specimen_archive') {
          if (!s.techs.clay_archive) return { ok: false, reason: '需先研发泥板刻录档案馆' };
          const dom = action.domain;
          if (!DATA.SPECIMEN_BY_ID[dom] || (s.specimens[dom] || 0) < 1) return { ok: false, reason: '样本不足 1 份' };
          s.specimens[dom] -= 1;
          s.archivedSpecimens[dom] = (s.archivedSpecimens[dom] || 0) + 1;
          s.stats.specimensUsed += 1;
          this._log(`【样本入馆】永久珍藏 1 份${DATA.SPECIMEN_BY_ID[dom].name}，全局知识上限持续扩容！`);
          res = { ok: true, archived: s.archivedSpecimens[dom] };
        } else if (type === 'survey_explore' || type === 'survey_expedition') {
          if (!s.techs.settlement && !s.techs.stone_tools && !s.techs.farming && !s.techs.quarrying) {
            return { ok: false, reason: '尚未解锁地形探索' };
          }
          const availableNodes = DATA.SURVEY_NODES.filter(n =>
            !s.discoveredNodes.includes(n.id) && (!n.unlockTech || s.techs[n.unlockTech])
          );
          let targetNode = action.nodeId ? DATA.SURVEY_NODE_BY_ID[action.nodeId] : null;
          if (!targetNode && type === 'survey_expedition') {
            // 兼容快捷勘探：优先免人近郊，其次可用闲置人口满足的远郊
            const free = F.getUnemployedPop(s);
            targetNode = availableNodes.find(n => n.zoneType === 'near' && !s.surveyNearTask) ||
              availableNodes.find(n => n.zoneType === 'far' && !s.surveyFarTask && free >= (n.exploreCrew || 2));
          }
          if (!targetNode) return { ok: false, reason: '当前无可供探索的新地形（请先推进相关科技或腾出探险人口）' };
          if (s.discoveredNodes.includes(targetNode.id)) return { ok: false, reason: '该地形已探明' };
          if (targetNode.unlockTech && !s.techs[targetNode.unlockTech]) {
            const tk = DATA.TECH_BY_ID[targetNode.unlockTech];
            return { ok: false, reason: `需先研发「${tk ? DATA.getTechName(tk.id, isAq) : targetNode.unlockTech}」` };
          }
          const nName = isAq ? targetNode.oceanName : targetNode.name;
          if (targetNode.zoneType === 'near') {
            if (s.surveyNearTask) return { ok: false, reason: '近郊踏勘作业进行中' };
            s.surveyNearTask = { nodeId: targetNode.id, elapsed: 0, totalSec: targetNode.exploreSec || 10 };
            s.surveyRunning = true;
            this._log(`【近郊踏勘】开始直接勘察近郊地形「${nName}」（免派探险队，预计 ${targetNode.exploreSec || 10}s）`);
            res = { ok: true, zoneType: 'near', nodeId: targetNode.id };
          } else {
            if (s.surveyFarTask) return { ok: false, reason: '远郊探险队已在行进中' };
            const needCrew = targetNode.exploreCrew || 2;
            const free = F.getUnemployedPop(s);
            if (free < needCrew) {
              return { ok: false, reason: `闲置人口不足：派遣远郊探险队前往「${nName}」需 ${needCrew} 名闲置公民（当前闲置 ${free} 人，请先从岗位或开采小队调出人手）` };
            }
            s.surveyFarTask = { nodeId: targetNode.id, crew: needCrew, elapsed: 0, totalSec: targetNode.exploreSec || 18 };
            s.surveyRunning = true;
            this._log(`【远郊探险】已抽调 ${needCrew} 名公民奔赴远郊探索「${nName}」（预计 ${targetNode.exploreSec || 18}s，完成后自动归队）`);
            res = { ok: true, zoneType: 'far', nodeId: targetNode.id, crew: needCrew };
          }
        } else if (type === 'cancel_expedition') {
          if (action.zoneType === 'near') {
            if (!s.surveyNearTask) return { ok: false, reason: '当前无近郊踏勘任务' };
            s.surveyNearTask = null;
            res = { ok: true, cancelled: 'near' };
          } else {
            if (!s.surveyFarTask) return { ok: false, reason: '当前无远郊探险队' };
            const returned = s.surveyFarTask.crew || 0;
            s.surveyFarTask = null;
            this._log(`【远郊探险撤回】已召回 ${returned} 名探险队员返回闲置人口池。`);
            res = { ok: true, cancelled: 'far', returnedCrew: returned };
          }
          s.surveyRunning = !!(s.surveyNearTask || s.surveyFarTask);
        } else if (type === 'toggle_node') {
          const nid = action.nodeId;
          const node = DATA.SURVEY_NODE_BY_ID[nid];
          if (!node || !s.discoveredNodes.includes(nid)) return { ok: false, reason: '未探明该地形节点' };
          const idx = s.activeNodes.indexOf(nid);
          if (idx >= 0) {
            s.activeNodes.splice(idx, 1);
            res = { ok: true, active: false, freedCrew: node.crewReq || 2 };
          } else {
            const lv = Math.floor((s.nodeLevels && s.nodeLevels[nid]) || 0);
            if (lv < 1) {
              return { ok: false, reason: '该地形仍处 Lv.0（仅探明·0产出），请先投入开发资金建至 Lv.1 或直升 Lv.2 后再派驻开采小队！' };
            }
            const needCrew = node.crewReq || 2;
            const free = F.getUnemployedPop(s);
            if (free < needCrew) {
              return { ok: false, reason: `闲置人口不足：派驻该开采小队需 ${needCrew} 人（当前闲置 ${free} 人，可先撤出其他开采小队或调整主城岗位）` };
            }
            s.activeNodes.push(nid);
            res = { ok: true, active: true, usedCrew: needCrew };
          }
        } else if (type === 'upgrade_node') {
          const nid = action.nodeId;
          const node = DATA.SURVEY_NODE_BY_ID[nid];
          if (!node || !s.discoveredNodes.includes(nid)) return { ok: false, reason: '未探明该地形节点' };
          const curLv = F.clamp(Math.floor((s.nodeLevels && s.nodeLevels[nid]) || 0), 0, 3);
          if (curLv >= 3) return { ok: false, reason: '该地形工程已达最高级 (Lv.3)' };
          const targetLv = action.targetLevel !== undefined
            ? F.clamp(Math.floor(Number(action.targetLevel)), 1, 3)
            : curLv + 1;
          if (targetLv <= curLv || targetLv - curLv > 2) {
            return { ok: false, reason: '仅支持单级升级 (+1) 或统筹直升两级 (+2)' };
          }
          const reqTech = targetLv === 2 ? node.lv2Tech : (targetLv === 3 ? node.lv3Tech : null);
          if (reqTech && !s.techs[reqTech]) {
            const tk = DATA.TECH_BY_ID[reqTech];
            return { ok: false, reason: `升至 Lv.${targetLv} 需先研发「${tk ? DATA.getTechName(tk.id, isAq) : reqTech}」` };
          }
          const cost = DATA.getSurveyUpgradeCost(node, curLv, targetLv);
          if (!cost || !this._payCost(cost, false)) return { ok: false, reason: '工程开发资金或材料不足' };
          s.nodeLevels[nid] = targetLv;
          const lvNames = { 1: 'Lv.1 粗放开采（高污）', 2: 'Lv.2 精采减污工程', 3: 'Lv.3 绿色深井治污' };
          const jumpTag = (targetLv - curLv === 2) ? '⚡ 直升两级 ' : '';
          this._log(`【地形工程${jumpTag}竣工】「${isAq ? node.oceanName : node.name}」自 Lv.${curLv} 升至 ${lvNames[targetLv]}！`);
          this._emitAudio('building_built', { nodeId: nid, level: targetLv, jumped: targetLv - curLv === 2 });
          res = { ok: true, nodeId: nid, fromLevel: curLv, level: targetLv, jumped: targetLv - curLv === 2 };
        } else if (type === 'set_warehouse_alloc') {
          if (action.reset === 'even_non_waste') {
            s.warehouseAlloc = {};
            for (const r of DATA.BASE_RESOURCES) {
              if (r.storageType !== 'bulk' || !F.isBaseResUnlocked(s, r)) continue;
              s.warehouseAlloc[r.id] = r.isWaste ? 0 : 2;
            }
            this._clampResToCaps();
            res = { ok: true, reset: 'even_non_waste' };
          } else if (action.reset) {
            s.warehouseAlloc = {};
            this._clampResToCaps();
            res = { ok: true, reset: true };
          } else {
            const rid = action.resId;
            const rDef = DATA.BASE_RES_BY_ID[rid];
            if (!rDef || rDef.storageType !== 'bulk') return { ok: false, reason: '仅大宗物理资源可分配通用仓容' };
            const w = F.clamp(Math.round(Number(action.weight)), 0, 10);
            if (!isFinite(w)) return { ok: false, reason: '无效滑条权重' };
            s.warehouseAlloc[rid] = w;
            this._clampResToCaps();
            res = { ok: true, resId: rid, weight: w };
          }
        } else if (type === 'set_process_route') {
          const sl = DATA.PROCESS_SLOT_BY_ID[action.slotId];
          if (!sl || (sl.unlockTech && !s.techs[sl.unlockTech])) return { ok: false, reason: '工艺槽未解锁' };
          const rt = sl.routes.find(x => x.id === action.routeId && (!x.unlockTech || s.techs[x.unlockTech]));
          if (!rt) return { ok: false, reason: '该工艺路线未解锁' };
          s.processRoutes[sl.id] = rt.id;
          res = { ok: true, routeId: rt.id };
        } else if (type === 'market_trade') {
          if (!s.techs.barter_law) return { ok: false, reason: '尚未解锁市场贸易' };
          const rid = action.resId;
          const pr = comp.prices[rid];
          if (!pr) return { ok: false, reason: '该资源不可在市场交易' };
          const qty = Math.max(1, Math.min(200, Math.floor(Number(action.amount) || 20)));
          if (action.side === 'buy') {
            if (s.challenges && s.challenges.no_market_buy) return { ok: false, reason: '当前挑战禁止市场直接采购' };
            const totalCost = Math.ceil(pr.buy * qty);
            if ((s.res.gold || 0) < totalCost) return { ok: false, reason: `${goldWord}不足（需 ${totalCost}）` };
            const space = Math.max(0, (comp.caps[rid] || 0) - (s.res[rid] || 0));
            const actualQty = Math.min(qty, Math.floor(space));
            if (actualQty <= 0) return { ok: false, reason: '该资源仓容已满' };
            const actualCost = Math.ceil(pr.buy * actualQty);
            s.res.gold -= actualCost;
            s.res[rid] += actualQty;
            s.marketBias[rid] = F.clamp((s.marketBias[rid] || 0) + actualQty * 0.0025, -0.35, 0.65);
            res = { ok: true, qty: actualQty, goldDelta: -actualCost };
          } else {
            const actualQty = Math.min(qty, Math.floor(s.res[rid] || 0));
            if (actualQty <= 0) return { ok: false, reason: '库存不足' };
            const gain = Math.floor(pr.sell * actualQty);
            s.res[rid] -= actualQty;
            s.res.gold = Math.min(comp.caps.gold || 500, (s.res.gold || 0) + gain);
            s.marketBias[rid] = F.clamp((s.marketBias[rid] || 0) - actualQty * 0.0025, -0.35, 0.65);
            res = { ok: true, qty: actualQty, goldDelta: gain };
          }
        } else if (type === 'accept_contract') {
          if (s.activeContracts.length >= comp.maxActiveContracts) return { ok: false, reason: '已接订单槽位已满' };
          const idx = s.availableContracts.findIndex(c => c.id === action.contractId);
          if (idx < 0) return { ok: false, reason: '该契约已过期' };
          const ord = s.availableContracts.splice(idx, 1)[0];
          ord.ttl = Math.max(ord.ttl, 300);
          s.activeContracts.push(ord);
          res = { ok: true, contractId: ord.id };
        } else if (type === 'deliver_contract') {
          const idx = s.activeContracts.findIndex(c => c.id === action.contractId);
          if (idx < 0) return { ok: false, reason: '未找到该进行中订单' };
          const ord = s.activeContracts[idx];
          if ((s.res[ord.reqRes] || 0) < ord.reqAmt) return { ok: false, reason: '交货物资不足' };
          s.res[ord.reqRes] -= ord.reqAmt;
          s.res.gold = Math.min(comp.caps.gold || 500, (s.res.gold || 0) + ord.rewardGold);
          if (ord.rewardBonusRes && ord.rewardBonusAmt > 0) {
            const bCap = comp.caps[ord.rewardBonusRes] || 500;
            s.res[ord.rewardBonusRes] = Math.min(bCap, (s.res[ord.rewardBonusRes] || 0) + ord.rewardBonusAmt);
          }
          if (s.polities[ord.polityId]) {
            s.polities[ord.polityId].influence = Math.min(100, s.polities[ord.polityId].influence + 18);
          }
          s.specimens.soc = Math.min(25, (s.specimens.soc || 0) + 0.55);
          s.stats.contractsCompleted += 1;
          s.activeContracts.splice(idx, 1);
          this._log(`【商帮交单】顺利履约！进账 ${ord.rewardGold} ${goldWord}、邻邦影响力 +18，并收获社会实证样本！`);
          this._emitAudio('contract_completed', { gold: ord.rewardGold });
          res = { ok: true, rewardGold: ord.rewardGold };
        } else if (type === 'build_outpost') {
          const polId = action.polityId;
          const outId = action.outpostId;
          const ps = s.polities[polId];
          const pdef = DATA.POLITY_BY_ID[polId];
          const odef = DATA.POLITY_OUTPOST_BY_ID[outId];
          if (!ps || !pdef || !odef) return { ok: false, reason: '目标势力或派驻设施无效' };
          if (odef.unlockTech && !s.techs[odef.unlockTech]) {
            const tk = DATA.TECH_BY_ID[odef.unlockTech];
            return { ok: false, reason: `需先研发「${tk ? DATA.getTechName(tk.id, isAq) : odef.unlockTech}」` };
          }
          if (!ps.outposts) ps.outposts = { trade_hall: false, academy_hall: false };
          if (ps.outposts[outId]) return { ok: false, reason: '该城邦已建成此派驻设施' };
          const cost = DATA.getOutpostCost(polId, outId);
          if (!this._payCost(cost, false)) return { ok: false, reason: `修建派驻设施的建材或${goldWord}不足` };
          ps.outposts[outId] = true;
          this._log(`【驻外建设】在「${isAq ? pdef.oceanName : pdef.name}」落成「${isAq ? odef.oceanName : odef.name}」！`);
          this._emitAudio('building_built', { polityId: polId, outpostId: outId });
          res = { ok: true, polityId: polId, outpostId: outId };
        } else if (type === 'launch_raid') {
          if (!s.techs.river_port) return { ok: false, reason: `需先解锁「${DATA.getTechName('river_port', isAq)}」` };
          const ps = s.polities[action.polityId];
          const pdef = DATA.POLITY_BY_ID[action.polityId];
          if (!ps || !pdef || ps.unified) return { ok: false, reason: '目标无效' };
          if (ps.raidCd > 0) return { ok: false, reason: `休整冷却中 (${Math.ceil(ps.raidCd)}s)` };
          if ((s.jobs.soldier || 0) < 1) return { ok: false, reason: `至少需要 1 名${DATA.getJobName('soldier', isAq)}` };
          const winRatio = comp.armyPower / Math.max(1, ps.defense);
          const winChance = F.clamp(winRatio / (winRatio + 0.85), 0.05, 0.96);
          ps.raidCd = 45;
          const won = this._rand() < winChance;
          if (won) {
            const lootGold = Math.round((140 + s.era * 120) * profile.mods.raidLootMult);
            s.res.gold = Math.min(comp.caps.gold || 500, (s.res.gold || 0) + lootGold);
            ps.defense = Math.max(pdef.baseDefense * 0.4, ps.defense * 0.86);
            ps.influence = Math.min(100, ps.influence + 22);
            s.stats.raidsWon += 1;
            this._log(`【战术快掠】大胜${isAq ? pdef.oceanName : pdef.name}（胜率 ${Math.round(winChance * 100)}%），缴获 ${lootGold} ${goldWord}、影响力 +22 并削弱敌防！`);
            res = { ok: true, won: true, lootGold };
          } else {
            this._log(`【战术快掠】进攻${isAq ? pdef.oceanName : pdef.name}受阻撤回（预估胜率 ${Math.round(winChance * 100)}%），需扩编卫士与武装。`);
            res = { ok: true, won: false, lootGold: 0 };
          }
        } else if (type === 'unify_polity') {
          if (!s.techs.corridor_hegemony) return { ok: false, reason: `需先研发「${DATA.getTechName('corridor_hegemony', isAq)}」` };
          const ps = s.polities[action.polityId];
          const pdef = DATA.POLITY_BY_ID[action.polityId];
          if (!ps || !pdef || ps.unified) return { ok: false, reason: '目标无效或已整合' };
          if (action.mode === 'buyout') {
            if (ps.influence < 50 || (s.res.gold || 0) < pdef.unifyGold) return { ok: false, reason: `需影响力≥50且${goldWord}≥${pdef.unifyGold}` };
            s.res.gold -= pdef.unifyGold;
          } else {
            if (ps.influence < 100) return { ok: false, reason: '需将该城邦影响力推满至 100' };
          }
          ps.unified = true;
          const uBonus = (isAq && pdef.oceanUnifyBonusDesc) ? pdef.oceanUnifyBonusDesc : pdef.unifyBonusDesc;
          this._log(`【地缘整合】成功整合「${isAq ? pdef.oceanName : pdef.name}」，永久激活：${uBonus}！`);
          this._emitAudio('polity_unified', { polityId: pdef.id });
          res = { ok: true };
        } else if (type === 'set_tax') {
          if (!s.techs.coinage_bank) return { ok: false, reason: `需先研发「${DATA.getTechName('coinage_bank', isAq)}」解锁税率调节` };
          s.taxRate = F.clamp(Math.round(Number(action.rate) || 15), 0, 35);
          res = { ok: true, taxRate: s.taxRate };
        } else if (type === 'set_regime') {
          const rg = DATA.REGIME_BY_ID[action.regimeId];
          if (!rg || (rg.unlockTech && !s.techs[rg.unlockTech])) return { ok: false, reason: '该根本体制未解锁' };
          s.regime = rg.id;
          const maxSlots = F.getMaxCharterSlots(s);
          if (s.equippedCharters.length > maxSlots) s.equippedCharters.length = maxSlots;
          this._log(`【体制转型】切换为根本体制「${isAq ? rg.oceanName : rg.name}」！`);
          res = { ok: true, regime: s.regime };
        } else if (type === 'equip_charter') {
          const ch = DATA.CHARTER_BY_ID[action.charterId];
          if (!ch || (ch.unlockTech && !s.techs[ch.unlockTech])) return { ok: false, reason: '法典未解锁' };
          if (s.equippedCharters.includes(ch.id)) return { ok: false, reason: '法典已装配' };
          const maxSlots = F.getMaxCharterSlots(s);
          if (s.equippedCharters.length >= maxSlots) return { ok: false, reason: `法典槽位已满 (${maxSlots})` };
          const prevResCount = F.getActiveResonances(s).length;
          s.equippedCharters.push(ch.id);
          const nowRes = F.getActiveResonances(s);
          if (nowRes.length > prevResCount) {
            const newest = nowRes[nowRes.length - 1];
            const rDesc = (isAq && newest.oceanDesc) ? newest.oceanDesc : newest.desc;
            this._log(`【法典共振激活！】${newest.name}：${rDesc}`);
            this._emitAudio('charter_resonance', { resonanceId: newest.id });
          }
          res = { ok: true };
        } else if (type === 'unequip_charter') {
          const idx = s.equippedCharters.indexOf(action.charterId);
          if (idx >= 0) { s.equippedCharters.splice(idx, 1); res = { ok: true }; }
        } else if (type === 'trigger_decree') {
          const d = DATA.DECREE_BY_ID[action.decreeId];
          if (!d || (d.unlockTech && !s.techs[d.unlockTech])) return { ok: false, reason: '法令未解锁' };
          if ((s.decreeCooldown[d.id] || 0) > 0) return { ok: false, reason: '法令冷却中' };
          if (d.cost && !this._payCost(d.cost, false)) return { ok: false, reason: `${goldWord}不足` };
          s.decreeActive[d.id] = d.duration;
          s.decreeCooldown[d.id] = d.cooldown;
          this._log(`【紧急法令】颁布「${(isAq && d.oceanName) ? d.oceanName : d.name}」（持续 ${d.duration}s）`);
          res = { ok: true };
        } else if (type === 'resolve_event') {
          const ev = s.activeEvent;
          if (!ev) return { ok: false, reason: '当前无待处理请愿事件' };
          const cid = ev.classId;
          if (action.optionId === 'relief') {
            if (cid === 'labor') {
              if ((s.res.food || 0) < 60) return { ok: false, reason: `${isAq ? '藻贝' : '粮食'}不足 60` };
              s.res.food -= 60; s.eco.biomass = Math.min(100, s.eco.biomass + 8);
            } else if (cid === 'artisan') {
              if ((s.res.gold || 0) < 120) return { ok: false, reason: `${goldWord}不足 120` };
              s.res.gold -= 120; s.specimens.geo = Math.min(25, (s.specimens.geo || 0) + 1);
            } else if (cid === 'merchant') {
              s.taxRate = Math.max(0, (s.taxRate || 15) - 3); s.specimens.soc = Math.min(25, (s.specimens.soc || 0) + 1);
            } else if (cid === 'scholar') {
              if ((s.res.gold || 0) < 140) return { ok: false, reason: `${goldWord}不足 140` };
              s.res.gold -= 140; s.specimens.eng = Math.min(25, (s.specimens.eng || 0) + 1); s.eco.atmo = Math.min(100, s.eco.atmo + 8);
            }
            s.classDrift[cid] = (s.classDrift[cid] || 0) + 16;
          } else {
            s.classDrift[cid] = (s.classDrift[cid] || 0) - 4;
          }
          s.activeEvent = null;
          res = { ok: true };
        } else if (type === 'invest_project') {
          const pr = DATA.PROJECT_BY_ID[action.projectId];
          if (!pr || (pr.unlockTech && !s.techs[pr.unlockTech])) return { ok: false, reason: '工程未解锁' };
          const ps = s.projects[pr.id];
          if (!ps || ps.rank >= pr.maxRank) return { ok: false, reason: '工程已满级' };
          const stepPct = [1, 10, 25].includes(action.pct) ? action.pct : 10;
          const actualPct = Math.min(stepPct, 100 - ps.pct);
          const cost = F.getProjectStepCost(s, pr.id, actualPct, comp.civic);
          if (!this._payCost(cost, false)) return { ok: false, reason: '工程投料不足' };
          ps.pct += actualPct;
          if (ps.pct >= 100) {
            ps.rank += 1;
            ps.pct = 0;
            const bonusTxt = (isAq && pr.oceanRankBonusDesc) ? pr.oceanRankBonusDesc : pr.rankBonusDesc;
            this._log(`【分期巨构落成！】「${isAq ? pr.oceanName : pr.name}」达成第 ${ps.rank} 级（${bonusTxt}）！`);
            this._emitAudio('project_stage', { projectId: pr.id, rank: ps.rank });
          }
          res = { ok: true, rank: ps.rank, pct: ps.pct };
        } else if (type === 'prestige_reset') {
          const outcome = PRESTIGE.applyPrestigeReset(s.prestige, s, action.tierId || 'T1_CRITICAL');
          if (!outcome.ok) return outcome;
          const nextSeed = (s.origin.planetSeed + 7919) % 999983;
          this.state = createFreshState({
            prestige: outcome.prestige,
            planetSeed: nextSeed,
            skipEvolution: !!action.skipEvolution,
            speciesId: action.nextSpeciesId,
            challenges: action.challenges || s.challenges
          });
          this._log(`【临界星火重置！】收获 +${outcome.reward.embers} 星火余烬，专精 +${outcome.reward.masteryGain}%！开启第 ${outcome.prestige.resets + 1} 周目！`);
          this._emitAudio('prestige_reset', { embers: outcome.reward.embers });
          res = { ok: true, reward: outcome.reward };
        }
      }

      if (res && res.ok) this._refreshDerived();
      return res;
    }

    _enterEra1WithOrigin(speciesId, habitat, planetAffixId) {
      const s = this.state;
      s.origin = DATA.normalizeOrigin({
        speciesId,
        habitat,
        planetAffixId: planetAffixId || s.origin.planetAffixId,
        planetSeed: s.origin.planetSeed,
        source: 'evolution'
      });
      s.era = 1;
      s.civTime = 0;
      s.day = 1;
      s.seasonIdx = 0;
      s.year = 1;
      s.petitionPressure = 0;
      s.petitionCooldown = 10;
      s.pop = 1;
      s.jobs.farmer = 1;
      s.res.food = 24;
      s.res.lumber = 14;
      s.res.stone = 10;
      s.stats.peakPop = 1;
      this._log(`【神经觉醒 · Era 1】「${s.origin.speciesName}」自化学汤中觉醒，落脚于「${s.origin.habitatName}」（地质词缀：${s.origin.planetAffixName}）！`);
      this._emitAudio('evo_awaken', { speciesId: s.origin.speciesId });
    }
  }

  return {
    createFreshState,
    StarfireSimEngine
  };
});
