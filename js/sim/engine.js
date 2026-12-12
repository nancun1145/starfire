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
      polities[p.id] = { influence: 0, defense: p.baseDefense, posture: 'idle', unified: false, raidCd: 0 };
    }

    const projects = {};
    for (const p of DATA.STAGED_PROJECTS) projects[p.id] = { rank: 0, pct: 0 };

    return {
      version: 3,
      era: startAtEra1 ? 1 : 0,
      simTime: 0,
      rngState: (seed ^ 0x5A17) >>> 0,
      origin,
      prestige,
      challenges: Object.assign({}, o.challenges || {}),

      // Era 0 史前演化完整状态（5 生物资源 × 40 座 3 阶身体构造 × 97 古生物节点 × 6 危机 × 3 基因通道；0 早熟分叉、0 跨时代额外加成）
      evo: {
        rna: 0,
        dna: 0,
        protein: 0,
        atp: 0,
        biomass: 0,
        unlockedRes: { rna: true, dna: true, protein: false, atp: false, biomass: false },
        structs: Object.fromEntries(DATA.EVO_STRUCTURES.map(d => [d.id, 0])),
        techs: {},
        path: [],
        geneAlloc: { replication: 0, synthesis: 0, bioenergy: 0 },
        ageMa: 4000,
        seasonIdx: 0,
        seasonTimer: 45,
        activeCrisis: null,
        resolvedCrises: {},
        activeThreat: null,
        threatCooldown: 28,
        threatAutoTimer: 0,
        ecoEvent: null,
        ecoEventCooldown: 55,
        ecoMomentum: {},
        ecoBuff: null,
        ecoHistory: [],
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

      // 支柱 ① 地貌勘探
      discoveredNodes: ['alluvial_grove', 'flint_outcrop'],
      activeNodes: ['alluvial_grove', 'flint_outcrop'],
      nodeModes: { alluvial_grove: 'coarse', flint_outcrop: 'coarse' },
      surveyRunning: false,
      surveyProgress: 0,

      // 支柱 ② 物理仓容池
      storagePreset: 'balanced',
      pinnedResources: {},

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
      petitionCooldown: 40,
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
          ? `【星火纪元】${origin.speciesName}在${origin.habitatName}（${origin.planetAffixName}）点燃第一缕文明火种。`
          : '【Era 0 史前演化】原始行星的化学汤中出现第一条自复制核酸链……点击合成 RNA 开启演化。'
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
      if (this.state.evo) {
        this.state.evo.structs = Object.assign({}, fresh.evo.structs, this.state.evo.structs || {});
        this.state.evo.unlockedRes = Object.assign({}, fresh.evo.unlockedRes, this.state.evo.unlockedRes || {});
        this.state.evo.geneAlloc = Object.assign({}, fresh.evo.geneAlloc, this.state.evo.geneAlloc || {});
        if (!this.state.evo.techs || typeof this.state.evo.techs !== 'object') this.state.evo.techs = {};
        if (!Array.isArray(this.state.evo.path)) this.state.evo.path = [];
        if (!this.state.evo.resolvedCrises || typeof this.state.evo.resolvedCrises !== 'object') this.state.evo.resolvedCrises = {};
        if (!this.state.evo.ecoMomentum || typeof this.state.evo.ecoMomentum !== 'object') this.state.evo.ecoMomentum = {};
        if (!Array.isArray(this.state.evo.ecoHistory)) this.state.evo.ecoHistory = [];
        if (typeof this.state.evo.ageMa !== 'number') this.state.evo.ageMa = 4000;
        if (typeof this.state.evo.seasonIdx !== 'number') this.state.evo.seasonIdx = 0;
        if (typeof this.state.evo.seasonTimer !== 'number') this.state.evo.seasonTimer = 45;
        if (typeof this.state.evo.threatCooldown !== 'number') this.state.evo.threatCooldown = 28;
        if (typeof this.state.evo.ecoEventCooldown !== 'number') this.state.evo.ecoEventCooldown = 55;
        for (const r of DATA.EVO_RESOURCES) {
          if (typeof this.state.evo[r.id] !== 'number') this.state.evo[r.id] = 0;
        }
        delete this.state.evo.perks;
        delete this.state.evo.imprints;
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

    _triggerEvoCrisisIfReady() {
      const ev = this.state.evo;
      if (!ev || ev.activeCrisis) return;
      const cid = F.getPendingEvoCrisis(ev);
      if (!cid) return;
      const c = F.getEvoCrisisDef(cid, ev);
      if (!c) return;
      ev.activeCrisis = cid;
      if (typeof c.ageMa === 'number') ev.ageMa = Math.min(ev.ageMa, c.ageMa);
      this._log(`⚠ 【大灭绝危机爆发 · ${c.title}】${c.desc}（${c.penaltyDesc}）`);
      this._emitAudio('crisis_start', { crisisId: cid });
    }

    _hitEvoThreat(isAuto) {
      const ev = this.state.evo;
      if (!ev || !ev.activeThreat || ev.activeThreat.hp <= 0) return { ok: false, reason: '当前无外敌袭扰' };
      const th = ev.activeThreat;
      th.hp -= 1;
      if (th.hp > 0) return { ok: true, defeated: false, hp: th.hp };

      // 彻底击退天敌，按上限与掉落乘区发放资源奖励
      const st = F.computeEvoStats(this.state);
      const lootMult = F.getEvoLootMult(ev);
      const unlocked = ev.unlockedRes || { rna: true, dna: true };
      let pool = (th.lootRes || ['rna', 'dna']).filter(r => !!unlocked[r]);
      if (!pool.length) pool = ['rna', 'dna'];
      const pcts = [0.055, 0.045, 0.04];
      const mins = [7, 5, 4];
      const drops = [];
      pool.forEach((r, idx) => {
        const amt = Math.max(mins[Math.min(idx, mins.length - 1)], Math.round((st.caps[r] || 60) * pcts[Math.min(idx, pcts.length - 1)] * lootMult));
        ev[r] = Math.min(st.caps[r] || 60, (ev[r] || 0) + amt);
        drops.push(`${DATA.EVO_RES_BY_ID[r].name}+${amt}`);
      });
      ev.activeThreat = null;
      ev.threatCooldown = 28 + Math.floor(this._rand() * 16);
      ev.threatAutoTimer = 0;
      this._log(`【${isAuto ? '自动防卫' : th.verb}】成功击退「${th.name}」，缴获 ${drops.join('、')}！`);
      return { ok: true, defeated: true, drops };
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

      // ---------- Era 0 史前演化步进（5 资源 × 地质时钟 × 季节 × 天敌自动防卫 × 生态事件） ----------
      if (s.era === 0) {
        const ev = s.evo;
        const st = F.computeEvoStats(s);
        const unlocked = ev.unlockedRes || { rna: true, dna: true };

        // 1. 5 大生物资源产出（严格封顶）
        for (const r of DATA.EVO_RESOURCES) {
          if (!unlocked[r.id]) continue;
          const cap = st.caps[r.id] || r.baseCap;
          ev[r.id] = F.clamp((ev[r.id] || 0) + (st.rates[r.id] || 0) * dt, 0, cap);
        }

        // 2. 史前环境季节节律（45s 一季）
        ev.seasonTimer = (ev.seasonTimer || 45) - dt;
        if (ev.seasonTimer <= 0) {
          ev.seasonTimer = 45;
          ev.seasonIdx = ((ev.seasonIdx || 0) + 1) % DATA.EVO_SEASONS.length;
        }

        // 3. 地质年代缓慢推进（不超过下一可走节点的 ageMa）
        const availNodes = DATA.EVO_NODES.filter(n => F.isEvoNodeAvailable(ev, n, true) && typeof n.ageMa === 'number');
        if (availNodes.length > 0) {
          const floorMa = Math.max(...availNodes.map(n => n.ageMa));
          if (ev.ageMa > floorMa + 0.5) {
            ev.ageMa = Math.max(floorMa, ev.ageMa - Math.max(0.05, (ev.ageMa - floorMa) * 0.008) * dt);
          }
        }

        // 4. 天敌袭扰与自动防卫（形成细胞后启用，危机期间不叠乱）
        if (ev.techs && ev.techs.lipid_vesicle) {
          if (ev.activeThreat && ev.activeThreat.hp > 0) {
            if (st.defenseLv > 0) {
              const hitInterval = Math.max(1.1, 4.2 / Math.sqrt(st.defenseLv));
              ev.threatAutoTimer = (ev.threatAutoTimer || 0) + dt;
              while (ev.threatAutoTimer >= hitInterval && ev.activeThreat && ev.activeThreat.hp > 0) {
                ev.threatAutoTimer -= hitInterval;
                this._hitEvoThreat(true);
              }
            }
          } else if (!ev.activeCrisis) {
            ev.threatCooldown = (ev.threatCooldown !== undefined ? ev.threatCooldown : 28) - dt;
            if (ev.threatCooldown <= 0) {
              const thDef = DATA.EVO_THREATS[st.tierInfo.realm] || DATA.EVO_THREATS.cell;
              ev.activeThreat = Object.assign({ maxHp: thDef.hp }, thDef);
              ev.threatAutoTimer = 0;
              this._log(`【外敌袭扰】「${thDef.name}」闯入领地（产出受抑）！点击反击或升级防卫构造自动驱逐。`);
            }
          }
        }

        // 5. 史前生态三选一事件与限时 buff
        if (ev.ecoBuff && ev.ecoBuff.remainingSec > 0) {
          ev.ecoBuff.remainingSec -= dt;
          if (ev.ecoBuff.remainingSec <= 0) ev.ecoBuff = null;
        }
        if (ev.ecoEvent) {
          ev.ecoEvent.remainingSec -= dt;
          if (ev.ecoEvent.remainingSec <= 0) {
            ev.ecoEvent = null;
            ev.ecoEventCooldown = 50 + Math.floor(this._rand() * 25);
          }
        } else if (!ev.activeCrisis && ev.techs && ev.techs.lipid_vesicle) {
          ev.ecoEventCooldown = (ev.ecoEventCooldown !== undefined ? ev.ecoEventCooldown : 55) - dt;
          if (ev.ecoEventCooldown <= 0) {
            const recent = new Set((ev.ecoHistory || []).slice(-3));
            const pool = DATA.EVO_ECO_EVENTS.filter(e => !recent.has(e.id));
            const list = pool.length ? pool : DATA.EVO_ECO_EVENTS;
            const picked = list[Math.floor(this._rand() * list.length)];
            ev.ecoEvent = { id: picked.id, remainingSec: 45 };
            ev.ecoHistory = (ev.ecoHistory || []).concat(picked.id).slice(-10);
            this._log(`✨ 【生态奇遇 · ${picked.name}】出现演化抉择窗口（45 秒内有效）！`);
          }
        }

        ev.step = Object.keys(ev.techs || {}).length;
        return;
      }

      // ---------- Era 1–3 文明步进 ----------
      const profile = this._cachedProfile || DATA.computeTraitProfile(s.origin);
      const comp = F.computeRates(s, profile);
      s.webIntegrity = comp.web.integrity;

      // 1. 日历与天气推进
      const totalDays = Math.floor(s.simTime / DATA.SECONDS_PER_DAY) + 1;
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

      // 5. 支柱 ① 地貌勘探进度
      if (s.surveyRunning) {
        const speed = 0.032 * profile.mods.scoutSpeedMult * comp.civic.mods.scoutSpeedMult;
        s.surveyProgress += speed * dt;
        if (s.surveyProgress >= 1) {
          s.surveyRunning = false;
          s.surveyProgress = 0;
          const maxDepth = s.techs.iron_prospecting ? 3 : (s.techs.tin_prospecting ? 2 : 1);
          const pool = DATA.SURVEY_NODES.filter(n => !n.initial && n.depth <= maxDepth && (!n.unlockTech || s.techs[n.unlockTech]) && !s.discoveredNodes.includes(n.id));
          if (pool.length > 0) {
            const picked = pool[Math.floor(this._rand() * pool.length)];
            s.discoveredNodes.push(picked.id);
            s.nodeModes[picked.id] = 'coarse';
            if (s.activeNodes.length < comp.maxActiveNodes) s.activeNodes.push(picked.id);
            s.specimens.geo = Math.min(25, (s.specimens.geo || 0) + 0.65);
            this._log(`【地貌勘探】发现新地层节点「${profile.isAquatic ? picked.oceanName : picked.name}」，并带回地矿实证样本！`);
            this._emitAudio('survey_discovered', { nodeId: picked.id });
          }
        }
      }

      // 6. 支柱 ③ 三域生态脉搏演化
      if (comp.web.unlocked) {
        for (const d of ['biomass', 'hydro', 'atmo']) {
          const prev = s.eco[d];
          s.eco[d] = F.clamp(prev + (comp.ecoDelta[d] || 0) * dt, 8, 100);
          if (prev >= 40 && s.eco[d] < 40) {
            this._log(`【生态红线告警】${DATA.ECO_DOMAIN_BY_ID[d].name}跌入红区（${Math.round(s.eco[d])}），建议切换闭环工艺或建设复育设施！`);
            this._emitAudio('eco_alert', { domain: d });
          }
        }
      }

      // 7. 支柱 ④ 市场价格均值回归、动态景气事件、商帮大订单与走廊驻留推进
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
            this._log(`【商帮契约】订单（${DATA.getResName(c.reqRes, profile.isAquatic)} ×${c.reqAmt}）已逾期失效。`);
            return false;
          }
          return true;
        });
        if (s.availableContracts.length < 3 && this._rand() < 0.014 * dt) {
          this._spawnContract(profile, comp);
        }

        // 走廊持续驻留推进与突袭冷却
        for (const pol of DATA.POLITIES) {
          const ps = s.polities[pol.id];
          if (!ps) continue;
          if (ps.raidCd > 0) ps.raidCd = Math.max(0, ps.raidCd - dt);
          if (ps.unified || !s.techs.river_port) continue;
          if (ps.posture === 'trade_monopoly') {
            ps.influence = Math.min(100, ps.influence + 0.48 * dt * (comp.civic.mods.contractMult || 1));
          } else if (ps.posture === 'academic_exchange') {
            ps.influence = Math.min(100, ps.influence + 0.40 * dt);
          } else if (ps.posture === 'military_pressure') {
            const ratio = F.clamp(comp.armyPower / Math.max(10, ps.defense), 0.3, 2.5);
            ps.influence = Math.min(100, ps.influence + 0.52 * ratio * (comp.civic.mods.corridorMilMult || 1) * dt);
            ps.defense = Math.max(pol.baseDefense * 0.45, ps.defense - 0.12 * ratio * dt);
          }
        }
      }

      // 8. 支柱 ⑤ 紧急法令计时、阶级满意度缓归、以及真实阶级请愿事件触发
      for (const did of Object.keys(s.decreeActive)) {
        s.decreeActive[did] = Math.max(0, s.decreeActive[did] - dt);
        if (s.decreeActive[did] <= 0) delete s.decreeActive[did];
      }
      for (const did of Object.keys(s.decreeCooldown)) {
        s.decreeCooldown[did] = Math.max(0, s.decreeCooldown[did] - dt);
        if (s.decreeCooldown[did] <= 0) delete s.decreeCooldown[did];
      }
      for (const cid of ['labor', 'artisan', 'merchant', 'scholar']) {
        if (s.classDrift[cid]) s.classDrift[cid] *= Math.pow(0.992, dt);
      }
      if (comp.social.unlocked && !s.activeEvent) {
        s.petitionCooldown -= dt;
        if (s.petitionCooldown <= 0) {
          const tenseClasses = Object.values(comp.social.classes).filter(c => c.tense);
          if (tenseClasses.length > 0) {
            this._triggerClassPetition(tenseClasses[0], profile);
            s.petitionCooldown = 140;
          } else {
            s.petitionCooldown = 45;
          }
        }
      }

      // 9. 建造队列自动消化
      if (s.buildQueue.length > 0) {
        const nextId = s.buildQueue[0];
        const cost = F.getBuildingCost(s, nextId, profile, comp.civic, comp.social);
        if (VIS.canAfford(s, cost, false)) {
          s.buildQueue.shift();
          this._buildImmediate(nextId, profile, comp);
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
        ttl: 180
      });
    }

    _triggerClassPetition(cls, profile) {
      const map = {
        labor: {
          title: `${cls.name}联名陈情`,
          desc: '高强度采掘或偏高税率令基层劳工疲惫不堪，请愿团提出了两条折中方案：',
          options: [
            { id: 'relief', label: '拨粮减负（耗 60 粮，劳工满意 +16，生态恢复 +8）' },
            { id: 'enforce', label: '维持配额（劳工满意 -4，短期采掘维持全速）' }
          ]
        },
        artisan: {
          title: `${cls.name}闭环工艺倡议`,
          desc: '工匠行会抗议废渣滞留与炉况失衡，请求拨款优化工坊设施：',
          options: [
            { id: 'relief', label: '拨款技改（耗 120 金，工匠满意 +16，获地矿样本 +1）' },
            { id: 'enforce', label: '暂缓技改（工匠满意 -4，保留国库现金）' }
          ]
        },
        merchant: {
          title: `${cls.name}商税请愿`,
          desc: '商帮与城邦市民认为当前税负与管制偏严，请求扶持商贸：',
          options: [
            { id: 'relief', label: '发放通商凭引（降税 3%，商贾满意 +16，获社会样本 +1）' },
            { id: 'enforce', label: '坚守国库税率（商贾满意 -4）' }
          ]
        },
        scholar: {
          title: `${cls.name}晴空与经费上书`,
          desc: '观象台与书院学者联名上书，反映大气烟尘或经费紧张影响了实证研究：',
          options: [
            { id: 'relief', label: '拨付学社专款（耗 140 金，学者满意 +16，获工程样本 +1、大气 +8）' },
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

      // ---------- Era 0 动作（完整史前演化纯逻辑分发） ----------
      if (type === 'evo_click') {
        if (s.era !== 0) return { ok: false, reason: '已离开史前演化阶段' };
        const ev = s.evo;
        const st = F.computeEvoStats(s);
        const target = action.target || 'rna';
        if (target === 'dna') {
          if ((ev.rna || 0) + 1e-6 < st.dnaClickCost || (ev.dna || 0) >= st.caps.dna - 1e-6) {
            return { ok: false, reason: `需 ${st.dnaClickCost} RNA 或 DNA 已满` };
          }
          ev.rna = Math.max(0, (ev.rna || 0) - st.dnaClickCost);
          ev.dna = Math.min(st.caps.dna, (ev.dna || 0) + st.dnaClickGain);
          res = { ok: true, target: 'dna', cost: { rna: st.dnaClickCost }, gain: st.dnaClickGain };
        } else if (target === 'protein') {
          if (!ev.unlockedRes || !ev.unlockedRes.protein) return { ok: false, reason: '尚未解锁蛋白质合成' };
          if ((ev.rna || 0) + 1e-6 < 1.5 || (ev.protein || 0) >= st.caps.protein - 1e-6) {
            return { ok: false, reason: '需 1.5 RNA 或蛋白质已满' };
          }
          ev.rna = Math.max(0, (ev.rna || 0) - 1.5);
          ev.protein = Math.min(st.caps.protein, (ev.protein || 0) + st.proteinClickGain);
          res = { ok: true, target: 'protein', cost: { rna: 1.5 }, gain: st.proteinClickGain };
        } else if (target === 'biomass') {
          if (!ev.unlockedRes || !ev.unlockedRes.biomass) return { ok: false, reason: '尚未解锁生物质积累' };
          if ((ev.atp || 0) + 1e-6 < 2.0 || (ev.biomass || 0) >= st.caps.biomass - 1e-6) {
            return { ok: false, reason: '需 2.0 ATP 或生物质已满' };
          }
          ev.atp = Math.max(0, (ev.atp || 0) - 2.0);
          ev.biomass = Math.min(st.caps.biomass, (ev.biomass || 0) + st.biomassClickGain);
          res = { ok: true, target: 'biomass', cost: { atp: 2.0 }, gain: st.biomassClickGain };
        } else {
          if ((ev.rna || 0) >= st.caps.rna - 1e-6) return { ok: false, reason: 'RNA 已满' };
          ev.rna = Math.min(st.caps.rna, (ev.rna || 0) + st.clickRna);
          res = { ok: true, target: 'rna', gain: st.clickRna };
        }
      } else if (type === 'evo_buy') {
        if (s.era !== 0) return { ok: false, reason: '已离开史前演化阶段' };
        const def = DATA.EVO_STRUCT_BY_ID[action.structId];
        if (!def || !F.isEvoStructUnlocked(s.evo, def)) return { ok: false, reason: '构造尚未解锁或不在当前演化阶位' };
        const cost = F.getEvoStructCost(s, def.id);
        if (!this._payCost(cost, true)) return { ok: false, reason: '生物资源不足' };
        s.evo.structs[def.id] = (s.evo.structs[def.id] || 0) + 1;
        res = { ok: true, structId: def.id, count: s.evo.structs[def.id] };
      } else if (type === 'evo_node') {
        if (s.era !== 0) return { ok: false, reason: '已离开史前演化阶段' };
        const ev = s.evo;
        const n = DATA.EVO_NODE_BY_ID[action.nodeId];
        if (!n) return { ok: false, reason: '未知演化节点' };
        const gate = F.isEvoCrisisBlocking(ev);
        if (gate) return { ok: false, reason: `请先渡过「${gate.title}」大灭绝危机` };
        if (!F.isEvoNodeAvailable(ev, n)) return { ok: false, reason: '该节点前置未满足或已被互斥锁闭' };
        const cost = F.getEvoNodeCost(s, n.id);
        if (!this._payCost(cost, true)) return { ok: false, reason: '生物资源不足' };
        const prevTier = F.getActiveEvoTier(ev);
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

        const nextTier = F.getActiveEvoTier(ev);
        if (nextTier.realm !== prevTier.realm) {
          this._log(`【构造跃迁 · ${nextTier.title}】${nextTier.hint}`);
        }
        this._triggerEvoCrisisIfReady();
        this._emitAudio('evo_node', { nodeId: n.id, isFork: !!n.group, isLeaf: !!n.isLeaf });
        res = { ok: true, nodeId: n.id, tierChanged: nextTier.realm !== prevTier.realm, leafSpecies: n.isLeaf ? n.species : null };
      } else if (type === 'evo_resolve_crisis') {
        if (s.era !== 0) return { ok: false, reason: '已离开史前演化阶段' };
        const ev = s.evo;
        if (!ev.activeCrisis) return { ok: false, reason: '当前无活跃灭绝危机' };
        const cid = ev.activeCrisis;
        const c = F.getEvoCrisisDef(cid, ev);
        if (!c) return { ok: false, reason: '无效危机定义' };
        if ((c.reqNodes || []).some(nid => !ev.techs[nid])) {
          const names = (c.reqNodes || []).map(nid => (DATA.EVO_NODE_BY_ID[nid] ? DATA.EVO_NODE_BY_ID[nid].name : nid)).join('、');
          return { ok: false, reason: `需先完成「${names}」方可应对本场危机` };
        }
        const cost = F.getEvoCrisisCost(s, cid);
        if (!this._payCost(cost, true)) return { ok: false, reason: '应对危机所需生物资源不足' };
        ev.resolvedCrises[cid] = true;
        ev.activeCrisis = null;
        this._log(`✅ 【渡过大灭绝 · ${c.title}】${c.rewardLog || '成功挺过地质剧变！'}`);
        this._emitAudio('crisis_resolved', { crisisId: cid });
        this._triggerEvoCrisisIfReady();
        res = { ok: true, crisisId: cid };
      } else if (type === 'evo_gene') {
        if (s.era !== 0) return { ok: false, reason: '已离开史前演化阶段' };
        const ev = s.evo;
        if (!ev.techs || !ev.techs.rna_translation) return { ok: false, reason: '需先完成「合成蛋白质」解锁自由基因通道' };
        if (action.reset) {
          ev.geneAlloc = { replication: 0, synthesis: 0, bioenergy: 0 };
          res = { ok: true, reset: true };
        } else {
          const chId = action.channelId;
          if (!['replication', 'synthesis', 'bioenergy'].includes(chId)) return { ok: false, reason: '未知基因通道' };
          const delta = Math.trunc(Number(action.delta) || 0);
          if (!delta) return { ok: false, reason: '无效变动值' };
          const total = F.getEvoTotalGenePoints(ev);
          const used = F.getEvoUsedGenePoints(ev);
          const cur = (ev.geneAlloc && ev.geneAlloc[chId]) || 0;
          if (delta > 0) {
            const add = Math.min(delta, Math.max(0, total - used));
            if (add <= 0) return { ok: false, reason: '无剩余自由基因点' };
            ev.geneAlloc[chId] = cur + add;
          } else {
            const sub = Math.min(-delta, cur);
            if (sub <= 0) return { ok: false, reason: '该通道点数已为 0' };
            ev.geneAlloc[chId] = cur - sub;
          }
          res = { ok: true, channelId: chId, value: ev.geneAlloc[chId] };
        }
      } else if (type === 'evo_hit_threat') {
        if (s.era !== 0) return { ok: false, reason: '已离开史前演化阶段' };
        res = this._hitEvoThreat(false);
      } else if (type === 'evo_resolve_eco') {
        if (s.era !== 0) return { ok: false, reason: '已离开史前演化阶段' };
        const ev = s.evo;
        if (!ev.ecoEvent) return { ok: false, reason: '当前无活跃生态奇遇' };
        const st = F.computeEvoStats(s);
        const choices = F.computeEvoEcoEventChoices(s, st.caps);
        const ch = choices[Number(action.choiceIdx)];
        if (!ch) return { ok: false, reason: '无效生态选项' };
        if (ch.cost && Object.keys(ch.cost).length > 0 && !this._payCost(ch.cost, true)) {
          return { ok: false, reason: '生物资源不足' };
        }
        if (ch.kind === 'burst') {
          ev.ecoBuff = { resId: ch.targetRes, mult: ch.mult, remainingSec: ch.duration, label: ch.label };
          this._log(`【生态爆发】${ch.label}：${ch.summary}`);
        } else if (ch.kind === 'momentum') {
          const cap = DATA.ECO_MOMENTUM_CAPS[ch.momKey] || 0.14;
          const cur = (ev.ecoMomentum && ev.ecoMomentum[ch.momKey]) || 0;
          if (cur < cap - 1e-6) {
            ev.ecoMomentum[ch.momKey] = Math.min(cap, Math.round((cur + ch.momAdd) * 1000) / 1000);
            this._log(`【生态动量】${ch.label}（当前累计 +${Math.round(ev.ecoMomentum[ch.momKey] * 100)}%，Era 0 内生效）`);
          } else {
            ev[ch.fallbackRes] = Math.min(st.caps[ch.fallbackRes] || 60, (ev[ch.fallbackRes] || 0) + ch.fallbackAmt);
            this._log(`【生态动量已封顶】转为收获 +${ch.fallbackAmt} ${DATA.EVO_RES_BY_ID[ch.fallbackRes].name}！`);
          }
        } else if (ch.kind === 'instant') {
          for (const [rk, rv] of Object.entries(ch.grants || {})) {
            ev[rk] = Math.min(st.caps[rk] || 60, (ev[rk] || 0) + rv);
          }
          this._log(`【生态采集】${ch.summary}`);
        }
        ev.ecoEvent = null;
        ev.ecoEventCooldown = 50 + Math.floor(this._rand() * 25);
        res = { ok: true, choiceKind: ch.kind };
      } else if (type === 'evo_awaken') {
        if (s.era !== 0) return { ok: false, reason: '已离开史前演化阶段' };
        const ev = s.evo;
        const leafId = F.getEvoLeafSpecies(ev);
        if (!leafId) return { ok: false, reason: '请先在进化树抵达终点物种节点' };
        if (ev.activeCrisis) {
          const c = F.getEvoCrisisDef(ev.activeCrisis, ev);
          return { ok: false, reason: `请先渡过「${c ? c.title : ev.activeCrisis}」大灭绝危机` };
        }
        this._enterEra1WithOrigin(leafId, action.habitat, action.planetAffixId);
        res = { ok: true, speciesId: leafId };
      } else if (type === 'skip_evolution') {
        if (s.era !== 0) return { ok: false, reason: '已处于文明阶段' };
        this._enterEra1WithOrigin(action.speciesId || 'homo_sapiens', action.habitat, action.planetAffixId);
        res = { ok: true, speciesId: s.origin.speciesId };
      } else if (s.era >= 1) {
        // ---------- Era 1–3 动作 ----------
        const profile = this._cachedProfile;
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
          const totalAssigned = Object.values(s.jobs).reduce((a, v) => a + (v || 0), 0);
          const free = Math.max(0, s.pop - totalAssigned);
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
          this._log(`【科技突破】完成「${DATA.getTechName(tk.id, profile.isAquatic)}」：${tk.eff}`);
          this._emitAudio('tech_researched', { techId: tk.id });
          if (tk.advancesEra && tk.advancesEra > s.era) {
            s.era = tk.advancesEra;
            this._log(`【时代跃迁】文明正式步入 Era ${s.era} · ${profile.isAquatic ? DATA.ERAS[s.era].oceanName : DATA.ERAS[s.era].name}！`);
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
          this._log(`【实证破壁】消耗 1 份${DATA.SPECIMEN_BY_ID[dom].name}，削减「${DATA.getTechName(tk.id, profile.isAquatic)}」知识门槛！`);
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
        } else if (type === 'survey_expedition') {
          if (!s.techs.hunting_craft && !s.techs.quarrying) return { ok: false, reason: '尚未解锁地貌勘探' };
          if (s.surveyRunning) return { ok: false, reason: '勘探队正在作业中' };
          const maxDepth = s.techs.iron_prospecting ? 3 : (s.techs.tin_prospecting ? 2 : 1);
          const pool = DATA.SURVEY_NODES.filter(n => !n.initial && n.depth <= maxDepth && (!n.unlockTech || s.techs[n.unlockTech]) && !s.discoveredNodes.includes(n.id));
          if (pool.length === 0) return { ok: false, reason: '当前勘探深度下已无未发现节点' };
          s.surveyRunning = true;
          s.surveyProgress = 0;
          res = { ok: true };
        } else if (type === 'toggle_node') {
          const nid = action.nodeId;
          if (!s.discoveredNodes.includes(nid)) return { ok: false, reason: '未发现该地貌节点' };
          const idx = s.activeNodes.indexOf(nid);
          if (idx >= 0) {
            s.activeNodes.splice(idx, 1);
            res = { ok: true, active: false };
          } else {
            if (s.activeNodes.length >= comp.maxActiveNodes) return { ok: false, reason: `开发营位已满 (${comp.maxActiveNodes})` };
            s.activeNodes.push(nid);
            res = { ok: true, active: true };
          }
        } else if (type === 'set_node_mode') {
          if (!s.techs.quarrying) return { ok: false, reason: '需先解锁精采分选' };
          const nid = action.nodeId;
          if (!s.discoveredNodes.includes(nid)) return { ok: false, reason: '未发现该节点' };
          s.nodeModes[nid] = action.mode === 'precision' ? 'precision' : 'coarse';
          res = { ok: true, mode: s.nodeModes[nid] };
        } else if (type === 'set_storage_preset') {
          if (!DATA.STORAGE_PRESET_BY_ID[action.presetId]) return { ok: false, reason: '未知仓容预设' };
          s.storagePreset = action.presetId;
          res = { ok: true, preset: s.storagePreset };
        } else if (type === 'toggle_pin_resource') {
          const rid = action.resId;
          const rDef = DATA.BASE_RES_BY_ID[rid];
          if (!rDef || rDef.storageType !== 'bulk') return { ok: false, reason: '仅大宗物理资源可钉选' };
          if (s.pinnedResources[rid]) {
            delete s.pinnedResources[rid];
            res = { ok: true, pinned: false };
          } else {
            const keys = Object.keys(s.pinnedResources);
            if (keys.length >= 2) delete s.pinnedResources[keys[0]];
            s.pinnedResources[rid] = true;
            res = { ok: true, pinned: true };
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
            if ((s.res.gold || 0) < totalCost) return { ok: false, reason: `金币不足（需 ${totalCost}）` };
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
          ord.ttl = Math.max(ord.ttl, 180);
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
            s.polities[ord.polityId].influence = Math.min(100, s.polities[ord.polityId].influence + 14);
          }
          s.specimens.soc = Math.min(25, (s.specimens.soc || 0) + 0.55);
          s.stats.contractsCompleted += 1;
          s.activeContracts.splice(idx, 1);
          this._log(`【商帮交单】顺利履约！进账 ${ord.rewardGold} 金币并收获社会实证样本！`);
          this._emitAudio('contract_completed', { gold: ord.rewardGold });
          res = { ok: true, rewardGold: ord.rewardGold };
        } else if (type === 'set_corridor_posture') {
          if (!s.techs.river_port) return { ok: false, reason: '需先解锁河海货港' };
          const ps = s.polities[action.polityId];
          if (!ps || ps.unified) return { ok: false, reason: '势力无效或已统一' };
          if (!DATA.CORRIDOR_POSTURE_BY_ID[action.posture]) return { ok: false, reason: '未知走廊姿态' };
          if (action.posture !== 'idle' && ps.posture === 'idle') {
            const used = DATA.POLITIES.filter(p => s.polities[p.id] && !s.polities[p.id].unified && s.polities[p.id].posture !== 'idle').length;
            if (used >= comp.maxCorridorSlots) return { ok: false, reason: `走廊运力槽已满 (${comp.maxCorridorSlots})` };
          }
          ps.posture = action.posture;
          res = { ok: true, posture: ps.posture };
        } else if (type === 'launch_raid') {
          if (!s.techs.river_port) return { ok: false, reason: '需先解锁城邦走廊' };
          const ps = s.polities[action.polityId];
          const pdef = DATA.POLITY_BY_ID[action.polityId];
          if (!ps || !pdef || ps.unified) return { ok: false, reason: '目标无效' };
          if (ps.raidCd > 0) return { ok: false, reason: `休整冷却中 (${Math.ceil(ps.raidCd)}s)` };
          if ((s.jobs.soldier || 0) < 1) return { ok: false, reason: '至少需要 1 名城邦卫士' };
          const winRatio = comp.armyPower / Math.max(1, ps.defense);
          const winChance = F.clamp(winRatio / (winRatio + 0.85), 0.05, 0.96);
          ps.raidCd = 45;
          const won = this._rand() < winChance;
          if (won) {
            const lootGold = Math.round((140 + s.era * 120) * profile.mods.raidLootMult);
            s.res.gold = Math.min(comp.caps.gold || 500, (s.res.gold || 0) + lootGold);
            ps.defense = Math.max(pdef.baseDefense * 0.4, ps.defense * 0.88);
            ps.influence = Math.min(100, ps.influence + 10);
            s.stats.raidsWon += 1;
            this._log(`【战术快掠】大胜${pdef.name}（预估胜率 ${Math.round(winChance * 100)}%），缴获 ${lootGold} 金币并削弱敌防！`);
            res = { ok: true, won: true, lootGold };
          } else {
            this._log(`【战术快掠】进攻${pdef.name}受阻撤回（预估胜率 ${Math.round(winChance * 100)}%），需扩编卫士或先用走廊施压。`);
            res = { ok: true, won: false, lootGold: 0 };
          }
        } else if (type === 'unify_polity') {
          if (!s.techs.corridor_hegemony) return { ok: false, reason: '需先研发跨流域整合条约' };
          const ps = s.polities[action.polityId];
          const pdef = DATA.POLITY_BY_ID[action.polityId];
          if (!ps || !pdef || ps.unified) return { ok: false, reason: '目标无效或已整合' };
          if (action.mode === 'buyout') {
            if (ps.influence < 50 || (s.res.gold || 0) < pdef.unifyGold) return { ok: false, reason: `需影响力≥50且金币≥${pdef.unifyGold}` };
            s.res.gold -= pdef.unifyGold;
          } else {
            if (ps.influence < 100) return { ok: false, reason: '需将该走廊影响力推满至 100' };
          }
          ps.unified = true;
          ps.posture = 'idle';
          this._log(`【地缘整合】成功整合「${profile.isAquatic ? pdef.oceanName : pdef.name}」，永久激活：${pdef.unifyBonusDesc}！`);
          this._emitAudio('polity_unified', { polityId: pdef.id });
          res = { ok: true };
        } else if (type === 'set_tax') {
          if (!s.techs.coinage_bank) return { ok: false, reason: '需先研发铸币票号解锁税率调节' };
          s.taxRate = F.clamp(Math.round(Number(action.rate) || 15), 0, 35);
          res = { ok: true, taxRate: s.taxRate };
        } else if (type === 'set_regime') {
          const rg = DATA.REGIME_BY_ID[action.regimeId];
          if (!rg || (rg.unlockTech && !s.techs[rg.unlockTech])) return { ok: false, reason: '该根本体制未解锁' };
          s.regime = rg.id;
          const maxSlots = F.getMaxCharterSlots(s);
          if (s.equippedCharters.length > maxSlots) s.equippedCharters.length = maxSlots;
          this._log(`【体制转型】切换为根本体制「${profile.isAquatic ? rg.oceanName : rg.name}」！`);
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
            this._log(`【法典共振激活！】${newest.name}：${newest.desc}`);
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
          if (d.cost && !this._payCost(d.cost, false)) return { ok: false, reason: '金币不足' };
          s.decreeActive[d.id] = d.duration;
          s.decreeCooldown[d.id] = d.cooldown;
          this._log(`【紧急法令】颁布「${d.name}」（持续 ${d.duration}s）`);
          res = { ok: true };
        } else if (type === 'resolve_event') {
          const ev = s.activeEvent;
          if (!ev) return { ok: false, reason: '当前无待处理请愿事件' };
          const cid = ev.classId;
          if (action.optionId === 'relief') {
            if (cid === 'labor') {
              if ((s.res.food || 0) < 60) return { ok: false, reason: '粮食不足 60' };
              s.res.food -= 60; s.eco.biomass = Math.min(100, s.eco.biomass + 8);
            } else if (cid === 'artisan') {
              if ((s.res.gold || 0) < 120) return { ok: false, reason: '金币不足 120' };
              s.res.gold -= 120; s.specimens.geo = Math.min(25, (s.specimens.geo || 0) + 1);
            } else if (cid === 'merchant') {
              s.taxRate = Math.max(0, (s.taxRate || 15) - 3); s.specimens.soc = Math.min(25, (s.specimens.soc || 0) + 1);
            } else if (cid === 'scholar') {
              if ((s.res.gold || 0) < 140) return { ok: false, reason: '金币不足 140' };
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
            this._log(`【分期巨构落成！】「${profile.isAquatic ? pr.oceanName : pr.name}」达成第 ${ps.rank} 级（${pr.rankBonusDesc}）！`);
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
        } else if (type === 'buy_crispr') {
          const out = PRESTIGE.buyCrisprUpgrade(s.prestige, action.upgradeId);
          if (!out.ok) return out;
          s.prestige = out.prestige;
          this._log(`【CRISPR 基因改造】升级「${DATA.CRISPR_BY_ID[action.upgradeId].name}」至 Lv.${out.newLevel}！`);
          res = { ok: true, newLevel: out.newLevel };
        } else if (type === 'set_challenges') {
          s.challenges = Object.assign({}, action.challenges || {});
          res = { ok: true };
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
