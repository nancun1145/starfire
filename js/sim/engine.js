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

      // Era 0 史前演化状态（初期全物种统一线性细胞演化，同源异形基因调控后才开启生命之树分叉，0 跨时代加成）
      evo: {
        rna: 0,
        dna: 0,
        peakRna: 0,
        peakDna: 0,
        dnaUnlocked: false,
        step: 0,
        structs: {
          membrane: 0,
          organelles: 0,
          nucleus: 0,
          eukaryote: 0,
          mitochondria: 0,
          golgi: 0,
          tissue: 0,
          neural_ganglion: 0
        },
        techs: {},
        treeStage: 0,
        history: [],
        kingdom: null,
        medium: null,
        clade: null,
        order: null,
        genusId: null,
        finalBranch: null,
        speciesPool: null,
        pulseCd: 0,
        eventTimer: 42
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
        if (!this.state.evo.techs || typeof this.state.evo.techs !== 'object') this.state.evo.techs = {};
        if (!Array.isArray(this.state.evo.history)) this.state.evo.history = [];
        if (typeof this.state.evo.treeStage !== 'number') this.state.evo.treeStage = 0;
        if (typeof this.state.evo.peakRna !== 'number') this.state.evo.peakRna = this.state.evo.rna || 0;
        if (typeof this.state.evo.peakDna !== 'number') this.state.evo.peakDna = this.state.evo.dna || 0;
        if (this.state.evo.peakRna >= 2 || (this.state.evo.dna || 0) > 0) this.state.evo.dnaUnlocked = true;
        if (typeof this.state.evo.pulseCd !== 'number') this.state.evo.pulseCd = 0;
        if (typeof this.state.evo.eventTimer !== 'number') this.state.evo.eventTimer = 42;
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

    _syncEvoDiscovery() {
      const ev = this.state.evo;
      if (!ev) return;
      if ((ev.rna || 0) > (ev.peakRna || 0)) ev.peakRna = ev.rna;
      if ((ev.dna || 0) > (ev.peakDna || 0)) ev.peakDna = ev.dna;
      if (!ev.dnaUnlocked && (ev.peakRna || 0) >= 2) {
        ev.dnaUnlocked = true;
        this._log('【分子发现】游离 RNA 链发生互补配对——解锁「固化 DNA」双螺旋！');
      }
      const techDone = Object.values(ev.techs || {}).filter(Boolean).length;
      ev.step = techDone + (ev.treeStage || 0);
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

      // ---------- Era 0 史前演化步进 ----------
      if (s.era === 0) {
        const ev = s.evo;
        const st = F.computeEvoStats(s);
        ev.rna = F.clamp((ev.rna || 0) + st.rnaNet * dt, 0, st.rnaCap);
        ev.dna = F.clamp((ev.dna || 0) + st.dnaRate * dt, 0, st.dnaCap);
        if ((ev.pulseCd || 0) > 0) ev.pulseCd = Math.max(0, ev.pulseCd - dt);
        this._syncEvoDiscovery();

        // 研发「催化核酶」后周期触发史前化学汤随机事件（彗星有机雨 / 热泉脉冲 / 紫外复制潮）
        if (ev.techs && ev.techs.ribozyme_catalysis) {
          ev.eventTimer = (ev.eventTimer !== undefined ? ev.eventTimer : 42) - dt;
          if (ev.eventTimer <= 0) {
            ev.eventTimer = 38 + Math.floor(this._rand() * 20);
            const evDef = DATA.EVO_EVENTS[Math.floor(this._rand() * DATA.EVO_EVENTS.length)];
            const mult = ev.techs.chemotaxis ? 2.0 : 1.0;
            if (evDef.target === 'rna') {
              const gain = Math.max(evDef.minGain, Math.round(st.rnaCap * evDef.pctCap * mult));
              ev.rna = Math.min(st.rnaCap, ev.rna + gain);
              this._log(`【行星脉冲·${evDef.name}】${evDef.log}（+${gain} RNA）！`);
            } else if (evDef.target === 'dna') {
              const gain = Math.max(evDef.minGain, Math.round(st.dnaCap * evDef.pctCap * mult));
              ev.dna = Math.min(st.dnaCap, ev.dna + gain);
              this._log(`【行星脉冲·${evDef.name}】${evDef.log}（+${gain} DNA）！`);
            } else {
              const gR = Math.max(evDef.minGain, Math.round(st.rnaCap * evDef.pctCap * mult));
              const gD = Math.max(evDef.minGain, Math.round(st.dnaCap * evDef.pctCap * mult));
              ev.rna = Math.min(st.rnaCap, ev.rna + gR);
              ev.dna = Math.min(st.dnaCap, ev.dna + gD);
              this._log(`【行星脉冲·${evDef.name}】${evDef.log}（+${gR} RNA, +${gD} DNA）！`);
            }
            this._syncEvoDiscovery();
          }
        }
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

      // ---------- Era 0 动作 ----------
      if (type === 'evo_click') {
        if (s.era !== 0) return { ok: false, reason: '已离开史前演化阶段' };
        const st = F.computeEvoStats(s);
        if (action.target === 'dna') {
          if (!s.evo.dnaUnlocked) return { ok: false, reason: '尚未发现 DNA 双螺旋' };
          if ((s.evo.rna || 0) < 2 || (s.evo.dna || 0) >= st.dnaCap) return { ok: false, reason: '需 2 RNA 或 DNA 已满' };
          s.evo.rna -= 2;
          s.evo.dna = Math.min(st.dnaCap, (s.evo.dna || 0) + 1);
          this._syncEvoDiscovery();
          res = { ok: true };
        } else {
          s.evo.rna = Math.min(st.rnaCap, (s.evo.rna || 0) + st.clickRna);
          this._syncEvoDiscovery();
          res = { ok: true };
        }
      } else if (type === 'evo_buy') {
        if (s.era !== 0) return { ok: false, reason: '已离开史前演化阶段' };
        const def = DATA.EVO_STRUCT_BY_ID[action.structId];
        if (!def || !F.isEvoStructUnlocked(s, def)) return { ok: false, reason: '结构未解锁' };
        const cost = F.getEvoStructCost(s, def.id);
        if (!this._payCost(cost, true)) return { ok: false, reason: 'RNA/DNA 不足' };
        s.evo.structs[def.id] = (s.evo.structs[def.id] || 0) + 1;
        this._syncEvoDiscovery();
        res = { ok: true, count: s.evo.structs[def.id] };
      } else if (type === 'evo_research') {
        if (s.era !== 0) return { ok: false, reason: '已离开史前演化阶段' };
        const tDef = DATA.EVO_TECH_BY_ID[action.techId];
        if (!tDef || !F.isEvoTechVisible(s, tDef)) return { ok: false, reason: '该细胞演化科技尚未解锁' };
        const cost = F.getEvoTechCost(s, tDef.id);
        if (!this._payCost(cost, true)) return { ok: false, reason: 'RNA/DNA 不足' };
        if (!s.evo.techs) s.evo.techs = {};
        s.evo.techs[tDef.id] = true;
        this._syncEvoDiscovery();
        this._log(`【细胞科研】突破「${tDef.name}」！`);
        this._emitAudio('tech_researched', { techId: tDef.id, era: 0 });
        res = { ok: true, techId: tDef.id };
      } else if (type === 'evo_pulse') {
        if (s.era !== 0) return { ok: false, reason: '已离开史前演化阶段' };
        if (!s.evo.techs || !s.evo.techs.sexual_reproduction) return { ok: false, reason: '需先研究「有性繁殖与基因重组」' };
        if ((s.evo.pulseCd || 0) > 0) return { ok: false, reason: '诱变脉冲冷却中' };
        const st = F.computeEvoStats(s);
        const dnaRoom = Math.max(0, st.dnaCap - (s.evo.dna || 0));
        const maxRnaSpend = Math.floor((s.evo.rna || 0) * 0.40);
        const dnaGain = Math.min(dnaRoom, Math.floor(maxRnaSpend / 1.5));
        if (dnaGain < 1) return { ok: false, reason: 'RNA 不足或 DNA 已满' };
        const actualRnaCost = Math.ceil(dnaGain * 1.5);
        if ((s.evo.rna || 0) < actualRnaCost) return { ok: false, reason: 'RNA 不足' };
        s.evo.rna -= actualRnaCost;
        s.evo.dna = Math.min(st.dnaCap, (s.evo.dna || 0) + dnaGain);
        s.evo.pulseCd = 25;
        this._syncEvoDiscovery();
        this._log(`【诱变脉冲】耗 ${actualRnaCost} RNA 爆发固化 +${dnaGain} DNA！`);
        res = { ok: true, rnaSpent: actualRnaCost, dnaGain };
      } else if (type === 'evo_choose_branch') {
        if (s.era !== 0) return { ok: false, reason: '已离开史前演化阶段' };
        if (!s.evo.techs || !s.evo.techs.homeobox_reg) return { ok: false, reason: '需先完成细胞期「同源异形基因调控」方能进入生物界分化' };
        const br = DATA.EVO_BRANCH_BY_ID[action.branchId];
        if (!br || br.stage !== (s.evo.treeStage || 0)) return { ok: false, reason: '该演化分叉当前不可选' };
        if (br.req) {
          if (br.req.kingdom && s.evo.kingdom !== br.req.kingdom) return { ok: false, reason: '生物界不匹配' };
          if (br.req.clade && s.evo.clade !== br.req.clade) return { ok: false, reason: '体腔/栖息支系不匹配' };
          if (br.req.order && s.evo.order !== br.req.order) return { ok: false, reason: '纲目支系不匹配' };
        }
        const cost = F.getEvoBranchCost(s, br.id);
        if (!this._payCost(cost, true)) return { ok: false, reason: 'DNA 不足' };
        if (!Array.isArray(s.evo.history)) s.evo.history = [];
        if (!s.evo.history.includes(br.id)) s.evo.history.push(br.id);
        if (br.sets) Object.assign(s.evo, br.sets);
        s.evo.treeStage = br.nextStage;
        this._syncEvoDiscovery();
        this._log(br.isLinear ? `【生命之树】达成谱系定型「${br.name}」！` : `【生命之树】确立演化分支「${br.name}」！`);
        this._emitAudio('evo_branch', { branchId: br.id });
        res = { ok: true, treeStage: s.evo.treeStage };
      } else if (type === 'evo_awaken') {
        if (s.era !== 0 || !s.evo.techs || !s.evo.techs.homeobox_reg || (s.evo.treeStage || 0) < 4) {
          return { ok: false, reason: '尚未抵达神经觉醒阶段' };
        }
        const cands = DATA.getCandidatesForEvolution(s.evo.kingdom, s.evo.medium, s.evo.genusId, s.evo.speciesPool);
        const picked = cands.find(c => c.id === action.speciesId) || cands[0];
        if (!picked) return { ok: false, reason: '无匹配物种' };
        const cost = F.getAwakenCost(s);
        if (!this._payCost(cost, true)) return { ok: false, reason: 'RNA/DNA 不足' };
        this._enterEra1WithOrigin(picked.id, action.habitat, action.planetAffixId);
        res = { ok: true, speciesId: picked.id };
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
