// 星火 Sim Core V2 · 纯逻辑无头模拟引擎（0 DOM / 0 WebGL / 0 Audio / 0 localStorage）
// 唯一写入口 dispatch(action) + 确定性 PRNG + 严格不计算离线收益（5-NoOffline）+ 完整星火重置闭环
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(
      require('../data/index'),
      require('./prestige'),
      require('./formulas'),
      require('./visibility')
    );
  } else {
    root.STARFIRE_V2 = root.STARFIRE_V2 || {};
    const v2 = root.STARFIRE_V2;
    v2.engine = factory(v2.data, v2.prestige, v2.formulas, v2.visibility);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (DATA, PRESTIGE, F, VIS) {
  'use strict';

  // 确定性 Mulberry32 PRNG，保证自动化平衡压测与回归测试 100% 可复现
  function mulberry32(seed) {
    let a = (seed >>> 0) || 0x9e3779b9;
    return function () {
      a |= 0;
      a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function createZeroMap(list) {
    const o = {};
    for (const item of list) o[item.id] = 0;
    return o;
  }

  function createFreshNeighbors() {
    const o = {};
    for (const nb of DATA.NEIGHBORS) {
      o[nb.id] = { status: 'neutral', rel: nb.initRel, hstl: nb.initHstl, unrest: nb.initUnrest, intel: 0, raidCd: 0 };
    }
    return o;
  }

  function createFreshState(rawOrigin, rawPrestige, rawChallenges) {
    const origin = DATA.normalizeOrigin(rawOrigin);
    const prestige = PRESTIGE.sanitizePrestige(rawPrestige);
    const res = createZeroMap(DATA.BASE_RESOURCES);
    res.food = 18;
    res.lumber = 6;

    const crafts = createZeroMap(DATA.CRAFT_RESOURCES);
    const buildings = createZeroMap(DATA.BUILDINGS);
    const jobs = createZeroMap(DATA.JOBS);
    jobs.farmer = 1;

    const tradeRoutes = {};
    for (const r of DATA.BASE_RESOURCES) {
      if (r.tradeable) tradeRoutes[r.id] = 0;
    }

    const challenges = {};
    if (rawChallenges && typeof rawChallenges === 'object') {
      for (const cm of DATA.CHALLENGE_MODS) {
        if (rawChallenges[cm.id]) challenges[cm.id] = true;
      }
    }

    return {
      version: 2,
      origin,
      prestige,
      challenges,
      era: 1,
      totalPlaySec: 0,
      seasonProgress: 0.15,
      weather: 'sunny',
      weatherTimer: 65,
      pop: 1,
      popProgress: 0,
      defaultJob: 'farmer',
      res,
      crafts,
      buildings,
      jobs,
      techs: {},
      wonders: { stone: 0, bronze: 0, iron: 0 },
      doctrines: {},
      // Era 1 玩具 1A：鲜食熏干 / 真菌堆肥分配比例（0..0.60）
      preserveRatio: 0,
      // 自动工坊并联权重（默认均衡 1:1:1:1）
      artisanFocus: 'auto',
      artisanWeights: { tools: 1, fabric: 1, masonry: 1, glass: 1 },
      // Era 2 政商外交
      gov: 'anarchy',
      govCooldown: 0,
      taxRate: 20,
      tradeRoutes,
      neighbors: createFreshNeighbors(),
      unified: false,
      // Era 3 双轴高炉与优先级配电网格
      furnace: { woodFuel: 0, coalFuel: 0, ironBoost: 0, steelMode: 0 },
      power: {
        millPowerSlots: 0,
        boilersEnabled: 0,
        coalPriority: 'power',
        priorityOrder: ['mines', 'academy', 'craft', 'cement'],
        modules: { mines: true, cement: true, craft: true, academy: true }
      },
      // 动态事件、探路、袭扰、增益与队列
      buffs: { prod: 0, harvest: 0, craft: 0, furnace: 0, research: 0, festival: 0, drill: 0, merc: 0, warWeary: 0, eventMorale: 0, eventMoraleVal: 0 },
      hotspotCooldowns: {},
      scout: null,
      raid: null,
      raidCooldown: 240,
      activeEvent: null,
      eventCooldown: 180,
      seenEvents: [],
      queue: [],
      eraTimestamps: { 1: 0 },
      stats: {
        manualClicks: 0,
        knowledgeSpent: 0,
        buildingsBuilt: 0,
        techsResearched: 0,
        raidsWon: 0
      },
      savedAt: null
    };
  }

  class StarfireSimEngine {
    constructor(options) {
      const opts = options || {};
      this.rngSeed = opts.seed !== undefined ? (opts.seed >>> 0) : 20261211;
      this.rng = mulberry32(this.rngSeed);
      this.disableRandomEvents = !!opts.disableRandomEvents;
      this.disableRaids = !!opts.disableRaids;

      this.state = createFreshState(opts.origin, opts.prestige, opts.challenges);
      this.profile = DATA.computeTraitProfile(this.state.origin);
      this.audioSeq = 0;
      this.audioQueue = [];
      this.prevZoneStages = {};
      this.prevBrownoutSig = '';
      this.prevStarving = false;
      this.lastRates = F.computeRates(this.state, this.profile, 1.0);
      this._captureVisualMilestones(false);
    }

    _emitAudio(type, extra) {
      this.audioSeq += 1;
      const ev = Object.assign({ seq: this.audioSeq, type }, extra || {});
      this.audioQueue.push(ev);
      if (this.audioQueue.length > 120) this.audioQueue.shift();
      return ev;
    }

    drainAudioEvents() {
      const out = this.audioQueue.slice();
      this.audioQueue.length = 0;
      return out;
    }

    getRates() {
      return this.lastRates;
    }

    getVisualSnapshot() {
      return VIS.computeVisualSnapshot(this.state, this.lastRates, this.profile);
    }

    getUISnapshot() {
      return VIS.buildUISnapshot(this.state, this.lastRates, this.profile);
    }

    getAudioAmbient() {
      return VIS.buildAudioAmbient(this.state, this.lastRates, this.profile);
    }

    // =========================================================================
    // 存档序列化 / 读档恢复（严格遵守决策 5：不计算离线收益！）
    // =========================================================================
    serialize(nowMs) {
      return JSON.parse(JSON.stringify(Object.assign({}, this.state, {
        savedAt: typeof nowMs === 'number' ? nowMs : Date.now()
      })));
    }

    hydrate(raw) {
      if (!raw || typeof raw !== 'object') return false;
      const fresh = createFreshState(raw.origin, raw.prestige, raw.challenges);
      // 严禁按 Date.now() - raw.savedAt 计算任何离线收益！仅原样恢复保存瞬间状态。
      this.state = Object.assign({}, fresh, raw, {
        origin: fresh.origin,
        prestige: fresh.prestige,
        challenges: fresh.challenges,
        res: Object.assign({}, fresh.res, raw.res || {}),
        crafts: Object.assign({}, fresh.crafts, raw.crafts || {}),
        buildings: Object.assign({}, fresh.buildings, raw.buildings || {}),
        jobs: Object.assign({}, fresh.jobs, raw.jobs || {}),
        techs: Object.assign({}, raw.techs || {}),
        wonders: Object.assign({}, fresh.wonders, raw.wonders || {}),
        doctrines: Object.assign({}, raw.doctrines || {}),
        artisanWeights: Object.assign({}, fresh.artisanWeights, raw.artisanWeights || {}),
        tradeRoutes: Object.assign({}, fresh.tradeRoutes, raw.tradeRoutes || {}),
        furnace: Object.assign({}, fresh.furnace, raw.furnace || {}),
        power: Object.assign({}, fresh.power, raw.power || {}, {
          modules: Object.assign({}, fresh.power.modules, (raw.power && raw.power.modules) || {}),
          priorityOrder: (raw.power && Array.isArray(raw.power.priorityOrder) && raw.power.priorityOrder.length === 4)
            ? raw.power.priorityOrder.slice()
            : fresh.power.priorityOrder.slice()
        }),
        buffs: Object.assign({}, fresh.buffs, raw.buffs || {}),
        eraTimestamps: Object.assign({}, fresh.eraTimestamps, raw.eraTimestamps || {}),
        stats: Object.assign({}, fresh.stats, raw.stats || {}),
        neighbors: (() => {
          const out = createFreshNeighbors();
          if (raw.neighbors) {
            for (const k of Object.keys(out)) {
              if (raw.neighbors[k]) out[k] = Object.assign({}, out[k], raw.neighbors[k]);
            }
          }
          return out;
        })(),
        queue: Array.isArray(raw.queue) ? raw.queue.slice(0, 20) : [],
        seenEvents: Array.isArray(raw.seenEvents) ? raw.seenEvents.slice(0, 30) : []
      });
      this.state.pop = Math.max(1, Math.floor(this.state.pop || 1));
      this.profile = DATA.computeTraitProfile(this.state.origin);
      this._syncSlotsAndPop();
      this.lastRates = F.computeRates(this.state, this.profile, 1.0);
      this._captureVisualMilestones(false);
      return true;
    }

    _getStock(id) {
      if (DATA.BASE_RES_BY_ID[id]) return this.state.res[id] || 0;
      if (DATA.CRAFT_RES_BY_ID[id]) return this.state.crafts[id] || 0;
      return 0;
    }

    _addStock(id, delta) {
      if (!delta || !isFinite(delta)) return;
      if (DATA.BASE_RES_BY_ID[id]) {
        const cap = this.lastRates && this.lastRates.caps && this.lastRates.caps[id] !== undefined
          ? this.lastRates.caps[id]
          : F.getResourceCap(this.state, this.profile, id, false);
        const cur = this.state.res[id] || 0;
        this.state.res[id] = Math.max(0, Math.min(cap, cur + delta));
      } else if (DATA.CRAFT_RES_BY_ID[id]) {
        const cur = this.state.crafts[id] || 0;
        this.state.crafts[id] = Math.max(0, cur + delta);
      }
    }

    _canAfford(cost) {
      if (!cost) return true;
      for (const [k, v] of Object.entries(cost)) {
        if (this._getStock(k) + 1e-6 < v) return false;
      }
      return true;
    }

    _spendCost(cost) {
      if (!this._canAfford(cost)) return false;
      for (const [k, v] of Object.entries(cost)) {
        this._addStock(k, -v);
      }
      return true;
    }

    _syncSlotsAndPop() {
      const s = this.state;
      // 1. 校验炉槽总数（保留闲置关炉能力，仅当超出总高炉数时裁剪）
      const totalFurnaces = s.techs.blast_furnace_tech ? (s.buildings.smelter || 0) : 0;
      const f = s.furnace;
      f.woodFuel = Math.max(0, Math.floor(f.woodFuel || 0));
      f.coalFuel = s.techs.coal_prospecting ? Math.max(0, Math.floor(f.coalFuel || 0)) : 0;
      f.ironBoost = Math.max(0, Math.floor(f.ironBoost || 0));
      f.steelMode = s.techs.steel_carburizing ? Math.max(0, Math.floor(f.steelMode || 0)) : 0;
      while (f.woodFuel + f.coalFuel > totalFurnaces) {
        if (f.woodFuel > 0) f.woodFuel--;
        else if (f.coalFuel > 0) f.coalFuel--;
      }
      while (f.ironBoost + f.steelMode > totalFurnaces) {
        if (f.steelMode > 0) f.steelMode--;
        else if (f.ironBoost > 0) f.ironBoost--;
      }

      // 2. 校验水车与锅炉槽
      const mills = s.buildings.watermill || 0;
      s.power.millPowerSlots = Math.max(0, Math.min(mills, Math.floor(s.power.millPowerSlots || 0)));
      const boilers = s.buildings.steam_boiler || 0;
      s.power.boilersEnabled = Math.max(0, Math.min(boilers, Math.floor(s.power.boilersEnabled || 0)));

      // 3. 校验商路配额上限
      const routeCap = F.getTradeRouteCap(s, this.profile);
      let used = F.getUsedTradeRoutes(s);
      if (used > routeCap) {
        for (const k of Object.keys(s.tradeRoutes)) {
          while (s.tradeRoutes[k] !== 0 && used > routeCap) {
            s.tradeRoutes[k] += s.tradeRoutes[k] > 0 ? -1 : 1;
            used -= 1;
          }
        }
      }

      // 4. 校验岗位人数总和 === state.pop 且不超过各岗位上限
      let sum = 0;
      for (const j of DATA.JOBS) {
        const cap = F.getJobCap(s, this.profile, j.id);
        const minLocked = j.id === 'soldier' ? F.getTotalLockedSoldiers(s) : 0;
        const cur = Math.max(minLocked, Math.min(cap, Math.floor(s.jobs[j.id] || 0)));
        s.jobs[j.id] = cur;
        sum += cur;
      }
      const defJob = (DATA.JOB_BY_ID[s.defaultJob] && DATA.JOB_BY_ID[s.defaultJob].uncapped) ? s.defaultJob : 'farmer';
      if (sum < s.pop) {
        s.jobs[defJob] = (s.jobs[defJob] || 0) + (s.pop - sum);
      } else if (sum > s.pop) {
        let excess = sum - s.pop;
        const order = [defJob, 'farmer', 'lumberjack', 'quarry', 'miner', 'coal_miner', 'artisan', 'smelter', 'banker', 'scholar', 'soldier'];
        for (const jid of order) {
          if (excess <= 0) break;
          const minLocked = jid === 'soldier' ? F.getTotalLockedSoldiers(s) : 0;
          const take = Math.min(excess, Math.max(0, (s.jobs[jid] || 0) - minLocked));
          s.jobs[jid] -= take;
          excess -= take;
        }
      }
    }

    _captureVisualMilestones(emitEvents) {
      const snap = VIS.computeVisualSnapshot(this.state, this.lastRates, this.profile);
      if (emitEvents) {
        for (const [zid, stg] of Object.entries(snap.zoneStages)) {
          const prev = this.prevZoneStages[zid] || 0;
          if (stg > prev) {
            this._emitAudio('zone_stage_up', { zoneId: zid, stage: stg });
          }
        }
      }
      this.prevZoneStages = Object.assign({}, snap.zoneStages);
    }

    _rollNextWeather() {
      const s = this.state;
      const season = F.getSeason(s);
      const r = this.rng();
      const prev = s.weather;
      if (season.winterCold) {
        s.weather = r < 0.45 ? 'snow' : (r < 0.78 ? 'cloudy' : 'sunny');
      } else if (season.summerHeat) {
        const dr = 0.16 + (this.profile.mods.droughtChanceBonus || 0);
        s.weather = r < dr ? 'drought' : (r < dr + 0.54 ? 'sunny' : (r < dr + 0.78 ? 'cloudy' : 'storm'));
      } else {
        s.weather = r < 0.48 ? 'sunny' : (r < 0.74 ? 'cloudy' : (r < 0.92 ? 'rain' : 'storm'));
      }
      s.weatherTimer = 55 + this.rng() * 45;
      if (s.weather !== prev) this._emitAudio('weather_changed', { weather: s.weather });
    }

    // =========================================================================
    // 主模拟步进（大 dt 自动细分步进以保持严格数值守恒）
    // =========================================================================
    tick(rawDt) {
      if (!rawDt || rawDt <= 0 || !isFinite(rawDt)) return this.lastRates;
      let rem = Math.min(120, rawDt);
      while (rem > 1e-6) {
        const step = Math.min(1.0, rem);
        this._stepOne(step);
        rem -= step;
      }
      return this.lastRates;
    }

    _stepOne(dt) {
      const s = this.state;
      const prevSeasonIdx = Math.floor(F.getSeasonProgress(s));
      s.totalPlaySec += dt;
      s.seasonProgress = (s.seasonProgress + dt / DATA.SECONDS_PER_SEASON) % 4;
      const newSeasonIdx = Math.floor(F.getSeasonProgress(s));
      if (newSeasonIdx !== prevSeasonIdx) {
        this._emitAudio('season_changed', { season: F.getSeason(s).id });
      }

      s.weatherTimer -= dt;
      if (s.weatherTimer <= 0) this._rollNextWeather();

      if (s.govCooldown > 0) s.govCooldown = Math.max(0, s.govCooldown - dt);
      for (const k of Object.keys(s.buffs)) {
        if (k === 'eventMoraleVal') continue;
        if (s.buffs[k] > 0) s.buffs[k] = Math.max(0, s.buffs[k] - dt);
      }
      for (const k of Object.keys(s.hotspotCooldowns)) {
        s.hotspotCooldowns[k] -= dt;
        if (s.hotspotCooldowns[k] <= 0) delete s.hotspotCooldowns[k];
      }
      for (const nb of DATA.NEIGHBORS) {
        const st = s.neighbors[nb.id];
        if (st && st.raidCd > 0) st.raidCd = Math.max(0, st.raidCd - dt);
      }

      const rates = F.computeRates(s, this.profile, dt);
      this.lastRates = rates;

      // 应用基础资源（严格按 dt 积分并钳位在 [0, cap]）
      for (const r of DATA.BASE_RESOURCES) {
        if (!F.isBaseResUnlocked(s, r.id)) continue;
        const d = rates.base[r.id] || 0;
        if (d !== 0) this._addStock(r.id, d * dt);
      }

      // 应用手工与工业成品（原料已在 rates.base 中严格扣除）
      for (const c of DATA.CRAFT_RESOURCES) {
        if (!F.isCraftUnlocked(s, c.id)) continue;
        const d = rates.crafts[c.id] || 0;
        if (d > 0) this._addStock(c.id, d * dt);
      }

      // 人口自然生长（鲜食盈余驱动，低税黄金时代 +12%，不瞬间满人）
      const popCap = F.getPopCap(s, this.profile);
      if (s.pop < popCap && !rates.isStarving) {
        let growSec = 18 / (this.profile.mods.popGrowthMult || 1.0);
        if (s.techs.herbalism) growSec /= 1.15;
        if (F.hasDoctrine(s, 'agrarian_settle')) growSec /= 1.16;
        if (rates.morale.lowTaxGolden) growSec /= 1.12;
        if (s.pop <= 1) growSec = Math.min(growSec, 6);
        s.popProgress += dt / growSec;
        if (s.popProgress >= 1) {
          s.popProgress -= 1;
          s.pop += 1;
          this._addStock('food', -Math.min(s.res.food, 8));
          this._syncSlotsAndPop();
        }
      } else if (s.pop >= popCap) {
        s.popProgress = 0;
      }

      // 探路队结算
      if (s.scout) {
        s.scout.left -= dt;
        if (s.scout.left <= 0) this._finishScout();
      }

      // 袭扰结算
      if (!this.disableRaids) {
        if (s.raid) {
          s.raid.left -= dt;
          if (s.raid.left <= 0) {
            const won = F.computeArmyPower(s, this.profile, true) >= s.raid.power;
            this._finishRaid(won);
          }
        } else if (s.pop >= 6 && s.techs.watchtower_tech) {
          s.raidCooldown -= dt;
          if (s.raidCooldown <= 0) {
            this._startRaid();
            s.raidCooldown = 210 + this.rng() * 110;
          }
        }
      }

      // 抉择事件触发
      if (!this.disableRandomEvents && !s.activeEvent && s.pop >= 2) {
        s.eventCooldown -= dt;
        if (s.eventCooldown <= 0) {
          this._triggerDilemmaEvent();
          s.eventCooldown = 160 + this.rng() * 80;
        }
      }

      // 队列推进
      this._processQueue(dt);

      // 警报音频边沿触发
      if (rates.isStarving && !this.prevStarving) this._emitAudio('starvation_start');
      this.prevStarving = rates.isStarving;
      const bSig = Object.keys(rates.power.brownout).filter(k => rates.power.brownout[k]).join(',');
      if (bSig && bSig !== this.prevBrownoutSig) {
        this._emitAudio('power_brownout', { modules: bSig.split(',') });
      }
      this.prevBrownoutSig = bSig;
    }

    _finishScout() {
      const s = this.state;
      if (!s.scout) return;
      const m = DATA.SCOUT_BY_ID[s.scout.missionId];
      s.scout = null;
      if (!m) return;
      for (const [k, range] of Object.entries(m.rewards)) {
        if (!F.isBaseResUnlocked(s, k)) continue;
        const amt = Math.round((range[0] + this.rng() * (range[1] - range[0])) * this.profile.mods.raidLootMult);
        this._addStock(k, amt);
      }
    }

    _startRaid() {
      const s = this.state;
      const power = Math.max(8, Math.round((s.era * 12 + s.pop * 0.9) * (0.85 + this.rng() * 0.3)));
      const warnSec = Math.round(18 * (this.profile.mods.raidWarnMult || 1.0));
      s.raid = { power, left: warnSec };
      this._emitAudio('raid_alarm', { power });
    }

    _finishRaid(won) {
      const s = this.state;
      if (!s.raid) return;
      const pwr = s.raid.power;
      s.raid = null;
      if (won) {
        s.stats.raidsWon += 1;
        const lootScale = this.profile.mods.raidLootMult || 1.0;
        this._addStock('food', Math.round(pwr * 1.4 * lootScale));
        if (F.isBaseResUnlocked(s, 'furs')) this._addStock('furs', Math.round(pwr * 0.6 * lootScale));
        if (F.isBaseResUnlocked(s, 'gold')) this._addStock('gold', Math.round(pwr * 1.6 * lootScale));
        this._emitAudio('raid_victory');
      } else {
        const lossMult = (this.profile.mods.raidLossMult || 1.0) * Math.max(0.4, 1 - (s.buildings.fortress || 0) * 0.12);
        this._addStock('food', -Math.round(Math.min(s.res.food * 0.18, pwr * 2.2 * lossMult)));
        this._addStock('lumber', -Math.round(Math.min(s.res.lumber * 0.15, pwr * 1.5 * lossMult)));
        this._emitAudio('raid_defeat');
      }
    }

    _triggerDilemmaEvent() {
      const s = this.state;
      const pool = DATA.DILEMMA_EVENTS.filter(ev => ev.era === s.era && s.pop >= ev.minPop && !s.seenEvents.includes(ev.id));
      if (!pool.length) return;
      const picked = pool[Math.floor(this.rng() * pool.length)];
      s.activeEvent = picked;
      s.seenEvents.push(picked.id);
      if (s.seenEvents.length > 20) s.seenEvents.shift();
      this._emitAudio('dilemma_triggered', { eventId: picked.id });
    }

    _processQueue(dt) {
      const s = this.state;
      if (!s.queue.length) return;
      const head = s.queue[0];
      if (!head) return;
      if (head.kind === 'building') {
        const cost = F.getBuildingCost(s, this.profile, head.id);
        if (this._canAfford(cost)) {
          this.dispatch({ type: 'BUILD', payload: { id: head.id } });
          s.queue.shift();
        }
      } else if (head.kind === 'tech') {
        if (s.techs[head.id]) { s.queue.shift(); return; }
        const tech = DATA.TECH_BY_ID[head.id];
        if (!tech || !VIS.isTechVisible(s, tech)) return;
        const cost = F.getTechCost(s, this.profile, head.id);
        if (VIS.areTechExtraReqsMet(s, tech) && this._canAfford(cost)) {
          this.dispatch({ type: 'RESEARCH', payload: { id: head.id } });
          s.queue.shift();
        }
      }
    }

    // =========================================================================
    // 唯一写入口：dispatch(action)
    // =========================================================================
    dispatch(action) {
      if (!action || typeof action !== 'object' || !action.type) {
        return { ok: false, code: 'INVALID_ACTION', reason: '缺少 action.type' };
      }
      const type = action.type;
      const p = action.payload || {};
      const s = this.state;
      const fail = (code, reason) => ({ ok: false, code, reason });
      const ok = (extra) => {
        this._syncSlotsAndPop();
        this.lastRates = F.computeRates(s, this.profile, 1.0);
        this._captureVisualMilestones(true);
        return Object.assign({ ok: true, code: 'OK' }, extra || {});
      };

      switch (type) {
        case 'MANUAL_GATHER': {
          const kind = p.kind || 'food';
          let gain = 2;
          if (s.techs.club && (kind === 'food' || kind === 'lumber')) gain *= 1.5;
          if (s.techs.bone_tools) gain *= 1.25;
          if (s.techs.basketry) gain *= 1.25;
          if (s.era >= 2) gain *= 1.8;
          if (s.era >= 3) gain *= 1.8;
          if (kind === 'ore') gain *= 0.65;
          gain = Math.max(1, Math.round(gain * (this.profile.mods.gatherClickMult || 1.0)));
          s.stats.manualClicks += 1;

          if (kind === 'food') {
            this._addStock('food', gain);
            if (F.isBaseResUnlocked(s, 'furs')) this._addStock('furs', Math.max(1, Math.round(gain * 0.3)));
          } else if (kind === 'lumber') {
            this._addStock('lumber', gain);
          } else if (kind === 'stone') {
            if (!F.isBaseResUnlocked(s, 'stone')) return fail('LOCKED', '石料尚未解锁');
            this._addStock('stone', gain);
          } else if (kind === 'ore') {
            if (F.isBaseResUnlocked(s, 'iron_ore')) {
              this._addStock('iron_ore', gain);
              if (F.isBaseResUnlocked(s, 'coal')) this._addStock('coal', Math.max(1, Math.round(gain * 0.7)));
            } else if (F.isBaseResUnlocked(s, 'copper')) {
              this._addStock('copper', gain);
              if (F.isBaseResUnlocked(s, 'tin')) this._addStock('tin', Math.max(1, Math.round(gain * 0.65)));
            } else {
              return fail('LOCKED', '矿石尚未解锁');
            }
          } else {
            return fail('INVALID_KIND', '未知采集类别');
          }
          this._emitAudio('ui_click_gather', { kind });
          return ok({ gain });
        }

        case 'MANUAL_CRAFT': {
          const cid = p.id;
          const times = Math.max(1, Math.min(100, Math.floor(Number(p.times) || 1)));
          const def = DATA.CRAFT_RES_BY_ID[cid];
          if (!def || !F.isCraftUnlocked(s, cid)) return fail('LOCKED', '该成品尚未解锁');
          const yMult = F.computeCraftYieldMult(s, this.profile, cid);
          let made = 0;
          for (let i = 0; i < times; i++) {
            if (!this._canAfford(def.recipe)) break;
            this._spendCost(def.recipe);
            this._addStock(cid, yMult);
            made += yMult;
          }
          if (made <= 0) return fail('INSUFFICIENT_RES', '原料不足');
          this._emitAudio('craft_done', { craftId: cid, amount: made });
          return ok({ made });
        }

        case 'BUILD': {
          const bid = p.id;
          const def = DATA.BUILDING_BY_ID[bid];
          if (!def || !VIS.isBuildingVisible(s, def)) return fail('LOCKED', '建筑尚未解锁');
          const cost = F.getBuildingCost(s, this.profile, bid);
          if (!this._spendCost(cost)) return fail('INSUFFICIENT_RES', '资源不足');
          s.buildings[bid] = (s.buildings[bid] || 0) + 1;
          s.stats.buildingsBuilt += 1;
          // 首次建高炉自动按可用燃料合理初始化槽位（不强行覆盖已有配置）
          if (bid === 'smelter' && s.techs.blast_furnace_tech) {
            if (s.techs.coal_prospecting && (s.buildings.coal_mine || 0) > 0) s.furnace.coalFuel += 1;
            else s.furnace.woodFuel += 1;
            s.furnace.ironBoost += 1;
          }
          if (bid === 'steam_boiler') {
            s.power.boilersEnabled = (s.power.boilersEnabled || 0) + 1;
          }
          this._emitAudio('building_constructed', { buildingId: bid, count: s.buildings[bid] });
          return ok({ count: s.buildings[bid] });
        }

        case 'RESEARCH': {
          const tid = p.id;
          const tech = DATA.TECH_BY_ID[tid];
          if (!tech) return fail('UNKNOWN_TECH', '未知科技');
          if (s.techs[tid]) return fail('ALREADY_DONE', '已研究');
          if (!VIS.isTechVisible(s, tech)) return fail('LOCKED', '前置科技未完成或未达对应时代');
          if (!VIS.areTechExtraReqsMet(s, tech)) return fail('EXTRA_REQ', '未满足额外建筑前提');
          const cost = F.getTechCost(s, this.profile, tid);
          if (!this._spendCost(cost)) return fail('INSUFFICIENT_RES', '资源不足');

          s.techs[tid] = true;
          s.stats.techsResearched += 1;
          if (cost.knowledge) s.stats.knowledgeSpent += cost.knowledge;

          // 解锁高炉科技时为既有铸坊默认分配燃料与增铁槽
          if (tid === 'blast_furnace_tech' && (s.buildings.smelter || 0) > 0) {
            const n = s.buildings.smelter;
            if (s.techs.coal_prospecting && (s.buildings.coal_mine || 0) > 0) {
              s.furnace.coalFuel = n;
              s.furnace.woodFuel = 0;
            } else {
              s.furnace.woodFuel = n;
              s.furnace.coalFuel = 0;
            }
            s.furnace.ironBoost = n;
            s.furnace.steelMode = 0;
          }

          // 检查是否触发时代原地晋升
          let promotedTo = null;
          if (tech.promotesToEra && tech.promotesToEra > s.era) {
            s.era = tech.promotesToEra;
            s.eraTimestamps[s.era] = Math.round(s.totalPlaySec);
            promotedTo = s.era;
            this._emitAudio('era_promoted', { era: s.era, isAquatic: this.profile.isAquatic });
          }

          // 检查建筑原地换代升级音频
          for (const bdef of DATA.BUILDINGS) {
            if ((s.buildings[bdef.id] || 0) > 0 && bdef.tiers.some(tr => tr.upgradeTech === tid)) {
              this._emitAudio('building_upgraded', { buildingId: bdef.id, techId: tid });
            }
          }
          // 检查区域解锁音频
          for (const z of DATA.ZONES) {
            if (z.unlockTech === tid) this._emitAudio('zone_unlocked', { zoneId: z.id });
          }
          this._emitAudio('tech_researched', { techId: tid });
          return ok({ techId: tid, promotedTo });
        }

        case 'BUILD_WONDER': {
          const wk = p.id;
          const wDef = DATA.WONDERS[wk];
          if (!wDef || !s.techs[wDef.unlockTech]) return fail('LOCKED', '奇观蓝图尚未解锁');
          const cur = s.wonders[wk] || 0;
          if (cur >= wDef.stages.length) return fail('MAX_STAGE', '奇观已完工');
          const cost = F.getWonderStageCost(s, wk, cur);
          if (!this._spendCost(cost)) return fail('INSUFFICIENT_RES', '资源不足');
          s.wonders[wk] = cur + 1;
          if (cost.knowledge) s.stats.knowledgeSpent += cost.knowledge;
          this._emitAudio('wonder_stage_done', { wonderId: wk, stage: s.wonders[wk] });
          return ok({ stage: s.wonders[wk] });
        }

        case 'ASSIGN_JOB': {
          const jid = p.id;
          const delta = Math.trunc(Number(p.delta) || 0);
          const def = DATA.JOB_BY_ID[jid];
          if (!def || !VIS.isJobVisible(s, def)) return fail('LOCKED', '岗位未解锁');
          if (delta === 0) return ok();
          const defJob = s.defaultJob;
          if (jid === defJob) return fail('DEFAULT_JOB', '无法直接增减默认补位岗位，请调整其他岗位或切换默认岗位');
          if (delta > 0) {
            const cap = F.getJobCap(s, this.profile, jid);
            const room = Math.max(0, cap - (s.jobs[jid] || 0));
            const availFromDef = Math.max(0, s.jobs[defJob] || 0);
            const move = Math.min(delta, room, availFromDef);
            if (move <= 0) return fail('NO_WORKERS', '可用默认人口或岗位空位不足');
            s.jobs[jid] = (s.jobs[jid] || 0) + move;
            s.jobs[defJob] -= move;
          } else {
            const minLocked = jid === 'soldier' ? F.getTotalLockedSoldiers(s) : 0;
            const movable = Math.max(0, (s.jobs[jid] || 0) - minLocked);
            const move = Math.min(-delta, movable);
            if (move <= 0) return fail('LOCKED_WORKERS', '无可用调出人口');
            s.jobs[jid] -= move;
            s.jobs[defJob] = (s.jobs[defJob] || 0) + move;
          }
          return ok({ count: s.jobs[jid] });
        }

        case 'SET_DEFAULT_JOB': {
          const jid = p.id;
          const def = DATA.JOB_BY_ID[jid];
          if (!def || !def.uncapped || !VIS.isJobVisible(s, def)) return fail('INVALID_JOB', '仅已解锁的无上限岗位可设为默认');
          s.defaultJob = jid;
          return ok({ defaultJob: jid });
        }

        case 'SET_PRESERVE_RATIO': {
          if (!s.techs.drying_smoke) return fail('LOCKED', '尚未研究熏干备冬/冷流封藏');
          const r = Math.max(0, Math.min(0.60, Math.round((Number(p.ratio) || 0) * 10) / 10));
          s.preserveRatio = r;
          return ok({ preserveRatio: r });
        }

        case 'SET_ARTISAN_WEIGHTS': {
          if (p.focus !== undefined) s.artisanFocus = p.focus;
          if (p.weights && typeof p.weights === 'object') {
            for (const cid of ['tools', 'fabric', 'masonry', 'glass']) {
              if (p.weights[cid] !== undefined) {
                s.artisanWeights[cid] = Math.max(0, Math.min(10, Number(p.weights[cid]) || 0));
              }
            }
          }
          return ok();
        }

        case 'SET_TAX_RATE': {
          if (!s.techs.coinage) return fail('LOCKED', '尚未解锁铸币税率');
          const maxT = F.getMaxTaxRate(s);
          s.taxRate = Math.max(0, Math.min(maxT, Math.round(Number(p.rate) || 0)));
          return ok({ taxRate: s.taxRate });
        }

        case 'SELECT_GOV': {
          const gid = p.id;
          const g = DATA.GOV_BY_ID[gid];
          if (!g || !g.selectable || (g.unlockTech && !s.techs[g.unlockTech])) return fail('LOCKED', '该政体尚未解锁');
          if (s.gov === gid) return ok({ gov: gid });
          if (s.gov !== 'anarchy' && s.govCooldown > 0) return fail('COOLDOWN', '改制冷却中');
          s.gov = gid;
          s.govCooldown = 90;
          s.taxRate = Math.min(s.taxRate, F.getMaxTaxRate(s));
          return ok({ gov: gid });
        }

        case 'SELECT_DOCTRINE': {
          const fork = DATA.DOCTRINE_BY_ID[p.forkId];
          if (!fork || !s.techs[fork.unlockTech]) return fail('LOCKED', '理念尚未启迪');
          if (s.doctrines[fork.id]) return fail('ALREADY_PICKED', '该理念已永久确立');
          if (!fork.choices.some(ch => ch.id === p.choiceId)) return fail('INVALID_CHOICE', '无效理念选项');
          s.doctrines[fork.id] = p.choiceId;
          s.taxRate = Math.min(s.taxRate, F.getMaxTaxRate(s));
          this._emitAudio('doctrine_picked', { forkId: fork.id, choiceId: p.choiceId });
          return ok();
        }

        case 'BARTER': {
          if (s.challenges && s.challenges.no_manual_trade) return fail('CHALLENGE_LOCKED', '自给自足挑战禁用手动易物');
          if ((s.buildings.market || 0) < 1) return fail('LOCKED', '需先建成易物市集');
          const tr = DATA.BARTER_BY_ID[p.id];
          if (!tr || !F.isBaseResUnlocked(s, tr.from) || !F.isBaseResUnlocked(s, tr.to)) return fail('LOCKED', '资源未解锁');
          if (this._getStock(tr.from) < tr.fromAmt) return fail('INSUFFICIENT_RES', '原材不足');
          const bonusPct = Math.min(24, (s.buildings.market || 0) * 4);
          const outAmt = Math.round(tr.toAmt * (1 + bonusPct / 100));
          this._addStock(tr.from, -tr.fromAmt);
          this._addStock(tr.to, outAmt);
          return ok({ outAmt });
        }

        case 'MARKET_TRADE': {
          if (s.challenges && s.challenges.no_manual_trade) return fail('CHALLENGE_LOCKED', '自给自足挑战禁用手动集市买卖');
          if (!s.techs.agora_market || (s.buildings.market || 0) < 1) return fail('LOCKED', '需先解锁城邦集市');
          const resId = p.resId;
          const side = p.side;
          const qty = Math.max(1, Math.floor(Number(p.qty) || 25));
          const def = DATA.BASE_RES_BY_ID[resId];
          if (!def || !def.tradeable || !F.isBaseResUnlocked(s, resId)) return fail('INVALID_RES', '不可交易资源');
          const unit = F.getMarketUnitPrice(s, this.profile, resId, side);
          if (side === 'buy') {
            const totalGold = Math.round(unit * qty);
            if (this._getStock('gold') < totalGold) return fail('INSUFFICIENT_GOLD', '国库金币不足');
            this._addStock('gold', -totalGold);
            this._addStock(resId, qty);
            return ok({ goldDelta: -totalGold, qty });
          } else if (side === 'sell') {
            if (this._getStock(resId) < qty) return fail('INSUFFICIENT_RES', '库存不足');
            const totalGold = Math.round(unit * qty);
            this._addStock(resId, -qty);
            this._addStock('gold', totalGold);
            return ok({ goldDelta: totalGold, qty });
          }
          return fail('INVALID_SIDE', '无效方向');
        }

        case 'SET_TRADE_ROUTE': {
          if (!s.techs.river_wharf) return fail('LOCKED', '尚未解锁被动商路');
          const resId = p.resId;
          const def = DATA.BASE_RES_BY_ID[resId];
          if (!def || !def.tradeable || !F.isBaseResUnlocked(s, resId)) return fail('INVALID_RES', '不可设商路');
          const cur = s.tradeRoutes[resId] || 0;
          const next = p.value !== undefined ? Math.trunc(Number(p.value) || 0) : (cur + Math.trunc(Number(p.delta) || 0));
          const cap = F.getTradeRouteCap(s, this.profile);
          const otherUsed = F.getUsedTradeRoutes(s) - Math.abs(cur);
          if (otherUsed + Math.abs(next) > cap) return fail('ROUTE_CAP', '商路配额不足');
          s.tradeRoutes[resId] = next;
          return ok({ routes: s.tradeRoutes[resId] });
        }

        case 'SET_FURNACE_SLOTS': {
          if (!s.techs.blast_furnace_tech || (s.buildings.smelter || 0) <= 0) return fail('LOCKED', '双轴高炉尚未解锁');
          const total = s.buildings.smelter;
          if (p.woodFuel !== undefined) s.furnace.woodFuel = Math.max(0, Math.min(total, Math.floor(Number(p.woodFuel) || 0)));
          if (p.coalFuel !== undefined) {
            s.furnace.coalFuel = s.techs.coal_prospecting ? Math.max(0, Math.min(total - s.furnace.woodFuel, Math.floor(Number(p.coalFuel) || 0))) : 0;
          }
          if (p.ironBoost !== undefined) s.furnace.ironBoost = Math.max(0, Math.min(total, Math.floor(Number(p.ironBoost) || 0)));
          if (p.steelMode !== undefined) {
            s.furnace.steelMode = s.techs.steel_carburizing ? Math.max(0, Math.min(total - s.furnace.ironBoost, Math.floor(Number(p.steelMode) || 0))) : 0;
          }
          return ok({ furnace: Object.assign({}, s.furnace) });
        }

        case 'SET_POWER_MILL_SLOTS': {
          if (!s.techs.mechanical_power) return fail('LOCKED', '机械动力尚未解锁');
          const mills = s.buildings.watermill || 0;
          const next = p.value !== undefined ? Math.floor(Number(p.value) || 0) : ((s.power.millPowerSlots || 0) + Math.trunc(Number(p.delta) || 0));
          s.power.millPowerSlots = Math.max(0, Math.min(mills, next));
          return ok({ millPowerSlots: s.power.millPowerSlots });
        }

        case 'SET_BOILERS_ENABLED': {
          if (!s.techs.experimental_steam) return fail('LOCKED', '蒸汽锅炉尚未解锁');
          const maxB = s.buildings.steam_boiler || 0;
          s.power.boilersEnabled = Math.max(0, Math.min(maxB, Math.floor(Number(p.count) || 0)));
          return ok({ boilersEnabled: s.power.boilersEnabled });
        }

        case 'TOGGLE_POWER_MODULE': {
          if (!s.techs.mechanical_power) return fail('LOCKED', '机械动力尚未解锁');
          const mid = p.id;
          if (!DATA.POWER_MODULE_BY_ID[mid]) return fail('UNKNOWN_MODULE', '未知动力模块');
          s.power.modules[mid] = p.enabled !== undefined ? Boolean(p.enabled) : !s.power.modules[mid];
          return ok({ module: mid, enabled: s.power.modules[mid] });
        }

        case 'REORDER_POWER_PRIORITY': {
          if (!s.techs.mechanical_power) return fail('LOCKED', '机械动力尚未解锁');
          if (!Array.isArray(p.order) || p.order.length !== 4) return fail('INVALID_ORDER', '需传入全部 4 个模块排序');
          const validIds = new Set(DATA.POWER_MODULES.map(m => m.id));
          if (new Set(p.order).size !== 4 || !p.order.every(id => validIds.has(id))) {
            return fail('INVALID_ORDER', '模块 ID 无效或重复');
          }
          s.power.priorityOrder = p.order.slice();
          return ok({ priorityOrder: s.power.priorityOrder.slice() });
        }

        case 'SET_POWER_COAL_PRIORITY': {
          if (p.priority !== 'power' && p.priority !== 'furnace') return fail('INVALID', '仅支持 power 或 furnace');
          s.power.coalPriority = p.priority;
          return ok({ coalPriority: p.priority });
        }

        case 'NEIGHBOR_ACTION': {
          if (!s.techs.bronze_levy) return fail('LOCKED', '外交与军制尚未解锁');
          const nb = DATA.NEIGHBOR_BY_ID[p.neighborId];
          const nst = nb && s.neighbors[nb.id];
          if (!nb || !nst) return fail('UNKNOWN_NEIGHBOR', '未知邻邦');
          const op = p.op;
          if (op === 'spy') {
            const costG = s.era >= 3 ? nb.spyCostIron : nb.spyCostBronze;
            if (!this._spendCost({ gold: costG })) return fail('INSUFFICIENT_GOLD', '金币不足');
            nst.intel = Math.min(3, (nst.intel || 0) + 1);
            nst.hstl = Math.max(0, nst.hstl - 8);
            nst.unrest = Math.min(50, nst.unrest + 8);
            return ok();
          }
          if (op === 'ally') {
            if (nst.status !== 'neutral') return fail('INVALID_STATUS', '当前状态不可结盟');
            if (!this._spendCost(nb.allyCost)) return fail('INSUFFICIENT_RES', '结盟物资不足');
            nst.status = 'allied';
            nst.rel = Math.min(100, nst.rel + 25);
            nst.hstl = Math.max(0, nst.hstl - 25);
            return ok();
          }
          if (op === 'raid') {
            if (nst.raidCd > 0) return fail('COOLDOWN', '整军冷却中');
            const myMil = F.computeArmyPower(s, this.profile, true);
            const effMil = F.getNeighborEffectiveMil(s, nb.id);
            if (myMil < effMil) return fail('WEAK_ARMY', '可用战力不足');
            nst.raidCd = 45;
            nst.hstl = Math.min(100, nst.hstl + 12);
            const loot = s.era >= 3 ? nb.raidLootIron : nb.raidLootBronze;
            for (const [k, v] of Object.entries(loot)) {
              if (F.isBaseResUnlocked(s, k)) this._addStock(k, Math.round(v * this.profile.mods.raidLootMult));
            }
            if (s.gov !== 'autocracy' && s.gov !== 'empire_monarchy') s.buffs.warWeary = Math.max(s.buffs.warWeary, 30);
            return ok();
          }
          if (op === 'tribute') {
            if (nst.status !== 'neutral') return fail('INVALID_STATUS', '已结盟或已纳贡');
            const myMil = F.computeArmyPower(s, this.profile, true);
            const effMil = Math.round(F.getNeighborEffectiveMil(s, nb.id) * 1.15);
            if (myMil < effMil) return fail('WEAK_ARMY', '战力不足以迫其纳贡');
            nst.status = 'tributary';
            if (s.gov !== 'autocracy' && s.gov !== 'empire_monarchy') s.buffs.warWeary = Math.max(s.buffs.warWeary, 45);
            return ok();
          }
          if (op === 'occupy') {
            if (!s.techs.provincial_governor) return fail('LOCKED', '尚未解锁行省整合');
            if (nst.status === 'occupied' || nst.status === 'annexed' || nst.status === 'purchased') return fail('ALREADY_INTEGRATED', '已整合');
            const needGarrison = F.getProvinceGarrisonReq(s, nb.id);
            const freeSoldiers = Math.max(0, (s.jobs.soldier || 0) - F.getTotalLockedSoldiers(s));
            if (freeSoldiers < needGarrison) return fail('GARRISON', `需至少 ${needGarrison} 名空闲驻军`);
            const myMil = F.computeArmyPower(s, this.profile, true);
            const effMil = Math.round(F.getNeighborEffectiveMil(s, nb.id) * 1.20);
            if (myMil < effMil) return fail('WEAK_ARMY', '战力不足');
            nst.status = 'occupied';
            return ok();
          }
          if (op === 'annex') {
            if (!s.techs.provincial_governor) return fail('LOCKED', '尚未解锁行省整合');
            if (nst.status === 'occupied' || nst.status === 'annexed' || nst.status === 'purchased') return fail('ALREADY_INTEGRATED', '已整合');
            const req = F.getProvinceAnnexReq(s, nb.id);
            if (this.lastRates.morale.value < req.morale) return fail('MORALE_LOW', `需士气 ≥ ${req.morale}%`);
            if (nst.hstl > req.maxHstl) return fail('HSTL_HIGH', `需敌意 ≤ ${req.maxHstl}`);
            if (!this._spendCost(req.cost)) return fail('INSUFFICIENT_RES', '归附物资不足');
            nst.status = 'annexed';
            return ok();
          }
          if (op === 'purchase') {
            if (!s.techs.provincial_governor) return fail('LOCKED', '尚未解锁行省整合');
            if (nst.status === 'occupied' || nst.status === 'annexed' || nst.status === 'purchased') return fail('ALREADY_INTEGRATED', '已整合');
            const gold = F.getProvincePurchaseGold(s, nb.id);
            if (!this._spendCost({ gold })) return fail('INSUFFICIENT_GOLD', '金币不足');
            nst.status = 'purchased';
            return ok();
          }
          return fail('UNKNOWN_OP', '未知邻邦指令');
        }

        case 'UNIFY_EMPIRE': {
          if (s.unified) return fail('ALREADY_UNIFIED', '已完成帝国大一统');
          if (F.getIntegratedProvinceCount(s) < DATA.NEIGHBORS.length) return fail('NOT_READY', '尚未整合全部 3 个行省');
          s.unified = true;
          this._emitAudio('unification_declared');
          return ok({ unified: true });
        }

        case 'START_SCOUT': {
          if (!s.techs.watchtower_tech) return fail('LOCKED', '探路队尚未解锁');
          if (s.scout) return fail('BUSY', '探路队正在外执行任务');
          const m = DATA.SCOUT_BY_ID[p.missionId];
          if (!m) return fail('UNKNOWN_MISSION', '未知探路任务');
          if ((s.jobs.soldier || 0) < m.minSoldiers) return fail('NO_SOLDIERS', '卫兵不足');
          let dur = m.baseDuration / (this.profile.mods.scoutSpeedMult || 1.0);
          if (F.hasDoctrine(s, 'nomad_hunt')) dur /= 1.20;
          s.scout = { missionId: m.id, left: Math.max(8, dur) };
          return ok({ duration: s.scout.left });
        }

        case 'TRIGGER_FESTIVAL': {
          if (!s.techs.totem_rite) return fail('LOCKED', '尚未解锁庆典');
          if ((s.buffs.festival || 0) > 0) return fail('ACTIVE', '庆典进行中');
          const cost = { food: Math.round(55 + s.pop * 3.5) };
          if (!this._spendCost(cost)) return fail('INSUFFICIENT_RES', '口粮不足');
          s.buffs.festival = 75;
          return ok();
        }

        case 'RESOLVE_EVENT': {
          if (!s.activeEvent) return fail('NO_EVENT', '当前无待处理事件');
          const ev = s.activeEvent;
          const ch = ev.choices.find(c => c.id === p.choiceId);
          if (!ch) return fail('INVALID_CHOICE', '无效选项');
          if (ch.cost && !this._spendCost(ch.cost)) return fail('INSUFFICIENT_RES', '资源不足');
          const fx = ch.effects || {};
          if (fx.addPopOrMorale) {
            if (s.pop < F.getPopCap(s, this.profile)) {
              s.pop += 1;
            } else {
              s.buffs.eventMorale = fx.moraleSec || 60;
              s.buffs.eventMoraleVal = fx.moraleDelta || 6;
            }
          } else if (fx.moraleDelta) {
            s.buffs.eventMorale = fx.moraleSec || 60;
            s.buffs.eventMoraleVal = fx.moraleDelta;
          }
          if (fx.res) {
            let anyApplied = false;
            for (const [k, v] of Object.entries(fx.res)) {
              if (F.isBaseResUnlocked(s, k)) { this._addStock(k, v); anyApplied = true; }
            }
            if (!anyApplied && fx.fallbackRes) {
              for (const [k, v] of Object.entries(fx.fallbackRes)) {
                if (F.isBaseResUnlocked(s, k)) this._addStock(k, v);
              }
            }
          }
          if (fx.crafts) {
            for (const [k, v] of Object.entries(fx.crafts)) {
              if (F.isCraftUnlocked(s, k)) this._addStock(k, v);
            }
          }
          if (fx.buffs) {
            for (const [bk, sec] of Object.entries(fx.buffs)) {
              s.buffs[bk] = Math.max(s.buffs[bk] || 0, sec);
            }
          }
          s.activeEvent = null;
          return ok();
        }

        case 'QUEUE_ADD': {
          if (s.queue.length >= F.getMaxQueue(s, this.profile)) return fail('QUEUE_FULL', '建造队列已满');
          if (p.kind !== 'building' && p.kind !== 'tech') return fail('INVALID_KIND', '未知队列类型');
          s.queue.push({ kind: p.kind, id: p.id });
          return ok({ length: s.queue.length });
        }

        case 'QUEUE_REMOVE': {
          const idx = Math.floor(Number(p.index));
          if (idx < 0 || idx >= s.queue.length) return fail('OUT_OF_RANGE', '索引越界');
          s.queue.splice(idx, 1);
          return ok({ length: s.queue.length });
        }

        // =====================================================================
        // 星火重置闭环 & CRISPR 购入
        // =====================================================================
        case 'BUY_CRISPR': {
          const res = PRESTIGE.buyCrisprUpgrade(s.prestige, p.id);
          if (!res.ok) return fail('CRISPR_FAILED', res.reason);
          s.prestige = res.prestige;
          return ok({ id: p.id, newLevel: res.newLevel, embersLeft: s.prestige.embers });
        }

        case 'PRESTIGE_RESET': {
          const tierId = p.tierId || 'T1_CRITICAL';
          const res = PRESTIGE.applyPrestigeReset(s.prestige, s, tierId);
          if (!res.ok) return fail('PRESTIGE_LOCKED', res.reason);
          const nextOrigin = p.nextOrigin || s.origin;
          const nextChallenges = p.nextChallenges !== undefined ? p.nextChallenges : s.challenges;
          this.state = createFreshState(nextOrigin, res.prestige, nextChallenges);
          this.profile = DATA.computeTraitProfile(this.state.origin);
          this._emitAudio('prestige_reset', { tierId, embersEarned: res.reward.embers, resets: res.prestige.resets });
          this.prevZoneStages = {};
          this.prevBrownoutSig = '';
          this.prevStarving = false;
          return ok({ reward: res.reward, prestige: Object.assign({}, res.prestige) });
        }

        default:
          return fail('UNKNOWN_ACTION', `未知动作类型: ${type}`);
      }
    }
  }

  return {
    StarfireSimEngine,
    createFreshState
  };
});
