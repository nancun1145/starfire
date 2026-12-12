// 星火 Sim Core V3 · 严格零剧透可见性状态机 (2A) + 权威 computeVisualSnapshot (zoneStages 0/1/2 + 生态/产业网) + UISnapshot 生成器
// 0 DOM / 0 WebGL / 0 音频 / 0 副作用
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(require('../data/index'), require('./formulas'), require('./prestige'));
  } else {
    root.STARFIRE_V3 = root.STARFIRE_V3 || {};
    const v3 = root.STARFIRE_V3;
    v3.visibility = factory(v3.data, v3.formulas, v3.prestige);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (DATA, F, PRESTIGE) {
  'use strict';

  const SCHEMA_VERSION = '3.0.0';

  function isZoneUnlocked(state, zoneId) {
    if (state.era < 1) return false;
    const z = DATA.ZONE_BY_ID[zoneId];
    if (!z) return false;
    if (!z.unlockTech) return true;
    return !!state.techs[z.unlockTech];
  }

  function areTechPrereqsMet(state, tech) {
    if (!tech) return false;
    if (!tech.prereqs || tech.prereqs.length === 0) return true;
    for (const pid of tech.prereqs) {
      if (!state.techs[pid]) return false;
    }
    return true;
  }

  function isTechVisible(state, tech) {
    if (!tech || state.era < 1) return false;
    if (state.techs[tech.id]) return true;
    if (tech.era > state.era) return false;
    return areTechPrereqsMet(state, tech);
  }

  function isBuildingVisible(state, bld) {
    if (!bld || state.era < 1) return false;
    if (!bld.unlockTech) return true;
    return !!state.techs[bld.unlockTech];
  }

  function isJobVisible(state, job) {
    if (!job || state.era < 1) return false;
    if (job.id === 'farmer' || job.id === 'lumberjack') return state.pop > 0 || !!state.techs.settlement;
    if (!job.unlockTech) return true;
    return !!state.techs[job.unlockTech];
  }

  function canAfford(state, cost, isEvo) {
    if (!cost) return true;
    for (const [k, v] of Object.entries(cost)) {
      if (isEvo) {
        const have = (state.evo && state.evo[k]) || 0;
        if (have + 1e-6 < v) return false;
      } else {
        const have = (state.res && state.res[k]) || 0;
        if (have + 1e-6 < v) return false;
      }
    }
    return true;
  }

  function estimateEtaSeconds(state, cost, rates) {
    if (!cost) return 0;
    let maxSec = 0;
    for (const [k, v] of Object.entries(cost)) {
      const have = (state.res && state.res[k]) || 0;
      if (have >= v) continue;
      const r = (rates && rates[k]) || 0;
      if (r <= 0.0001) return null;
      const s = (v - have) / r;
      if (s > maxSec) maxSec = s;
    }
    return Math.ceil(maxSec);
  }

  // =========================================================================
  // 权威函数：computeVisualSnapshot(state, computed, profile)
  // 严守：绝不因 state.era 跳级而白嫖满级外观，完全由实际建成数 + 演化科技计算 zoneStages (0/1/2)！
  // =========================================================================
  function computeVisualSnapshot(state, computed, profile) {
    const b = state.buildings;
    const t = state.techs;
    const projs = state.projects || {};

    if (state.era === 0) {
      const ev = state.evo || {};
      const st = F.computeEvoStats(state);
      const activeEvents = [];
      if (st.activeCrisisDef) activeEvents.push('crisis:' + st.activeCrisisDef.id);
      if (ev.activeThreat && ev.activeThreat.hp > 0) activeEvents.push('threat:' + ev.activeThreat.id);
      if (ev.ecoEvent) activeEvents.push('eco:' + ev.ecoEvent.id);
      return {
        schemaVersion: SCHEMA_VERSION,
        era: 0,
        layer: 'L0',
        habitat: 'primordial_soup',
        planetBiome: st.sceneKey,
        planetAffix: null,
        zoneStages: {},
        zoneProgress: {},
        zoneEraStyle: {},
        buildingTiers: {},
        weather: st.activeCrisisDef ? st.activeCrisisDef.id : st.season.id,
        season: st.season.id,
        dayProgress: (state.simTime % 30) / 30,
        wonderStages: { stone: 0, bronze: 0, iron: 0 },
        eco: { biomass: 100, hydro: 100, atmo: 100 },
        webIntegrity: 0,
        evoStep: ev.step || 0,
        evoStage: st.stageLabel,
        evoTier: st.tierInfo.tier,
        evoRealm: st.tierInfo.realm,
        ageMa: Math.round(st.ageMa * 10) / 10,
        kingdom: st.kingdom,
        activeEvents
      };
    }

    const zoneStages = {};
    const zoneProgress = {};
    const zoneEraStyle = {};

    // 1. center
    const homes = (b.hut || 0) + (b.longhouse || 0) + (b.townhouse || 0) + (b.tenement || 0);
    const centerCivic = (b.hearth_circle || 0) + (b.archive || 0) + (b.treasury_bank || 0) + (b.amphitheatre || 0) + (b.luxury_atelier || 0) + (b.garrison || 0);
    const centerBuilt = homes + centerCivic + (b.cellar || 0) + (b.amphora_depot || 0);
    if (centerBuilt === 0) {
      zoneStages.center = 0; zoneProgress.center = 0;
    } else if (homes >= 4 && centerCivic >= 2 && centerBuilt >= 8) {
      zoneStages.center = 2; zoneProgress.center = Math.min(1, 0.72 + (centerBuilt - 8) * 0.03);
    } else {
      zoneStages.center = 1; zoneProgress.center = Math.min(0.68, 0.14 + centerBuilt * 0.07);
    }
    zoneEraStyle.center = (centerBuilt > 0 && ((b.tenement || 0) > 0 || t.tenement_block)) ? 3
      : ((centerBuilt > 0 && ((b.townhouse || 0) > 0 || t.townhouse_plan)) ? 2 : 1);

    // 2. farm
    const farmBuilt = (b.farm || 0) + (b.hunting_camp || 0) + (b.pasture || 0) + (b.irrigation || 0) + (b.forest_nursery || 0);
    if (!isZoneUnlocked(state, 'farm') || farmBuilt === 0) {
      zoneStages.farm = 0; zoneProgress.farm = 0;
    } else if (farmBuilt >= 5 && ((b.irrigation || 0) + (b.pasture || 0) + (b.forest_nursery || 0)) >= 1) {
      zoneStages.farm = 2; zoneProgress.farm = Math.min(1, 0.72 + (farmBuilt - 5) * 0.04);
    } else {
      zoneStages.farm = 1; zoneProgress.farm = Math.min(0.68, 0.16 + farmBuilt * 0.10);
    }
    zoneEraStyle.farm = (farmBuilt > 0 && t.geared_shaft) ? 3 : ((farmBuilt > 0 && t.irrigation_canal) ? 2 : 1);

    // 3. industry
    const indBuilt = (b.lumber_camp || 0) + (b.sawmill || 0) + (b.workshop || 0) + (b.kiln || 0) + (b.bronze_smelter || 0) + (b.blast_furnace || 0) + (b.glass_works || 0) + (b.steam_engine || 0);
    if (indBuilt === 0) {
      zoneStages.industry = 0; zoneProgress.industry = 0;
    } else if (((b.workshop || 0) >= 1 && ((b.kiln || 0) + (b.bronze_smelter || 0) + (b.blast_furnace || 0)) >= 1 && indBuilt >= 5) || indBuilt >= 7) {
      zoneStages.industry = 2; zoneProgress.industry = Math.min(1, 0.72 + (indBuilt - 5) * 0.04);
    } else {
      zoneStages.industry = 1; zoneProgress.industry = Math.min(0.68, 0.16 + indBuilt * 0.10);
    }
    zoneEraStyle.industry = (indBuilt > 0 && ((b.blast_furnace || 0) > 0 || t.iron_smelting)) ? 3
      : ((indBuilt > 0 && ((b.bronze_smelter || 0) > 0 || t.bronze_smelting)) ? 2 : 1);

    // 4. quarry
    const qryBuilt = (b.quarry_pit || 0) + (b.stone_works || 0) + (b.metal_mine || 0) + (b.coal_mine || 0);
    if (!isZoneUnlocked(state, 'quarry') || qryBuilt === 0) {
      zoneStages.quarry = 0; zoneProgress.quarry = 0;
    } else if (qryBuilt >= 4 && ((b.metal_mine || 0) + (b.stone_works || 0)) >= 1) {
      zoneStages.quarry = 2; zoneProgress.quarry = Math.min(1, 0.72 + (qryBuilt - 4) * 0.05);
    } else {
      zoneStages.quarry = 1; zoneProgress.quarry = Math.min(0.68, 0.18 + qryBuilt * 0.12);
    }
    zoneEraStyle.quarry = (qryBuilt > 0 && ((b.coal_mine || 0) > 0 || t.iron_mining)) ? 3
      : ((qryBuilt > 0 && ((b.stone_works || 0) > 0 || t.deep_quarry)) ? 2 : 1);

    // 5. river
    const rivBuilt = (b.barter_post || 0) + (b.harbor_wharf || 0) + (b.watermill || 0) + (b.timber_storehouse || 0) + (b.iron_warehouse || 0) + (b.scrubber_basin || 0);
    if (!isZoneUnlocked(state, 'river') || rivBuilt === 0) {
      zoneStages.river = 0; zoneProgress.river = 0;
    } else if (rivBuilt >= 4 && ((b.harbor_wharf || 0) >= 1 || (b.watermill || 0) >= 1)) {
      zoneStages.river = 2; zoneProgress.river = Math.min(1, 0.72 + (rivBuilt - 4) * 0.05);
    } else {
      zoneStages.river = 1; zoneProgress.river = Math.min(0.68, 0.18 + rivBuilt * 0.12);
    }
    zoneEraStyle.river = (rivBuilt > 0 && ((b.iron_warehouse || 0) > 0 || t.geared_shaft)) ? 3
      : ((rivBuilt > 0 && (b.harbor_wharf || 0) > 0) ? 2 : 1);

    // 6. academy
    const acaBuilt = (b.academy || 0) + (b.observatory || 0) + (b.printing_hall || 0);
    if (!isZoneUnlocked(state, 'academy') || acaBuilt === 0) {
      zoneStages.academy = 0; zoneProgress.academy = 0;
    } else if (acaBuilt >= 3 && ((b.observatory || 0) >= 1 || (b.printing_hall || 0) >= 1)) {
      zoneStages.academy = 2; zoneProgress.academy = Math.min(1, 0.72 + (acaBuilt - 3) * 0.06);
    } else {
      zoneStages.academy = 1; zoneProgress.academy = Math.min(0.68, 0.22 + acaBuilt * 0.15);
    }
    zoneEraStyle.academy = (acaBuilt > 0 && ((b.printing_hall || 0) > 0 || t.movable_print)) ? 3 : 2;

    // 7. 3 大奇观（分期 0..100% 映射为 0..4 阶视觉成长，zoneStage 0/1/2）
    const wonderStages = {};
    for (const [wk, pid] of [['stone', 'wonder_stone'], ['bronze', 'wonder_bronze'], ['iron', 'wonder_iron']]) {
      const ps = projs[pid] || { rank: 0, pct: 0 };
      const st = ps.rank >= 1 ? 4 : Math.floor((ps.pct || 0) / 25);
      wonderStages[wk] = st;
      const zKey = 'wonder_' + wk;
      if (!isZoneUnlocked(state, zKey) || (ps.rank === 0 && (ps.pct || 0) === 0)) {
        zoneStages[zKey] = 0; zoneProgress[zKey] = 0;
      } else if (ps.rank >= 1) {
        zoneStages[zKey] = 2; zoneProgress[zKey] = 1;
      } else {
        zoneStages[zKey] = 1; zoneProgress[zKey] = Math.min(0.95, (ps.pct || 0) / 100);
      }
      zoneEraStyle[zKey] = wk === 'iron' ? 3 : (wk === 'bronze' ? 2 : 1);
    }

    const buildingTiers = {};
    for (const bld of DATA.BUILDINGS) {
      if ((b[bld.id] || 0) > 0) {
        buildingTiers[bld.id] = 1 + DATA.getBuildingEvolutionInfo(bld, t).evoLevel;
      }
    }

    return {
      schemaVersion: SCHEMA_VERSION,
      era: state.era,
      layer: 'L2',
      habitat: profile.origin.habitat,
      isAquatic: profile.isAquatic,
      planetBiome: profile.origin.habitatBiome,
      planetAffix: profile.origin.planetAffixId,
      unlockedZones: DATA.ZONES.filter(z => isZoneUnlocked(state, z.id)).map(z => z.id),
      zoneStages,
      zoneProgress,
      zoneEraStyle,
      buildingTiers,
      weather: DATA.WEATHERS[state.weatherIdx || 0].id,
      season: DATA.SEASONS[state.seasonIdx || 0].id,
      dayProgress: (state.simTime % DATA.SECONDS_PER_CYCLE_DAY) / DATA.SECONDS_PER_CYCLE_DAY,
      wonderStages,
      eco: {
        biomass: Math.round((state.eco && state.eco.biomass) || 80),
        hydro: Math.round((state.eco && state.eco.hydro) || 80),
        atmo: Math.round((state.eco && state.eco.atmo) || 80)
      },
      webIntegrity: computed.web ? computed.web.integrity : 0,
      activeEvents: state.activeEvent ? [state.activeEvent.id] : []
    };
  }

  // =========================================================================
  // UI 零剧透完整只读快照（严格屏蔽未解锁时代与未前置系统）
  // =========================================================================
  function computeUISnapshot(state, computed, profile) {
    // ---------- Era 0 史前演化专属视图（100% 零剧透 Era 1+ 文明系统 + 完整古生物进化树/3阶构造/大灭绝危机/基因通道） ----------
    if (state.era === 0) {
      const ev = state.evo || {};
      const et = ev.techs || {};
      const st = F.computeEvoStats(state);
      const unlocked = ev.unlockedRes || { rna: true, dna: true };

      const resources = DATA.EVO_RESOURCES
        .filter(r => !!unlocked[r.id])
        .map(r => ({
          id: r.id,
          name: r.name,
          sub: DATA.getEvoResourceSub(r.id, st.kingdom, st.isMulticell),
          amount: Math.floor((ev[r.id] || 0) * 10) / 10,
          cap: st.caps[r.id] || r.baseCap,
          rate: Math.round((st.rates[r.id] || 0) * 100) / 100
        }));

      const clicks = {
        rnaGain: st.clickRna,
        rnaCan: (ev.rna || 0) < (st.caps.rna || 60) - 1e-6,
        dnaCost: st.dnaClickCost,
        dnaGain: st.dnaClickGain,
        dnaCan: (ev.rna || 0) + 1e-6 >= st.dnaClickCost && (ev.dna || 0) < (st.caps.dna || 35) - 1e-6,
        proteinUnlocked: !!unlocked.protein,
        proteinCost: 1.5,
        proteinGain: st.proteinClickGain,
        proteinCan: !!unlocked.protein && (ev.rna || 0) + 1e-6 >= 1.5 && (ev.protein || 0) < (st.caps.protein || 40) - 1e-6,
        biomassUnlocked: !!unlocked.biomass,
        biomassCost: 2.0,
        biomassGain: st.biomassClickGain,
        biomassCan: !!unlocked.biomass && (ev.atp || 0) + 1e-6 >= 2.0 && (ev.biomass || 0) < (st.caps.biomass || 60) - 1e-6
      };

      let activeCrisis = null;
      if (st.activeCrisisDef) {
        const c = st.activeCrisisDef;
        const cost = F.getEvoCrisisCost(state, c.id);
        const missingNodes = (c.reqNodes || [])
          .filter(nid => !et[nid])
          .map(nid => (DATA.EVO_NODE_BY_ID[nid] ? DATA.EVO_NODE_BY_ID[nid].name : nid));
        const reqMet = missingNodes.length === 0;
        activeCrisis = {
          id: c.id,
          title: c.title,
          desc: c.desc,
          penaltyDesc: c.penaltyDesc,
          gate: !!c.gate,
          ageMa: c.ageMa,
          cost,
          missingNodes,
          reqMet,
          affordable: reqMet && canAfford(state, cost, true)
        };
      }

      const activeThreat = (ev.activeThreat && ev.activeThreat.hp > 0) ? {
        id: ev.activeThreat.id,
        name: ev.activeThreat.name,
        hp: ev.activeThreat.hp,
        maxHp: ev.activeThreat.maxHp || ev.activeThreat.hp,
        verb: ev.activeThreat.verb,
        drainPct: Math.round((1 - st.threatDrainFactor) * 100)
      } : null;

      let ecoEvent = null;
      if (ev.ecoEvent) {
        const def = DATA.EVO_ECO_EVENT_BY_ID[ev.ecoEvent.id];
        if (def) {
          const choices = F.computeEvoEcoEventChoices(state, st.caps).map(ch =>
            Object.assign({}, ch, { affordable: canAfford(state, ch.cost, true) })
          );
          ecoEvent = {
            id: def.id,
            name: def.name,
            tag: def.tag,
            desc: def.desc,
            remainingSec: Math.ceil(Math.max(0, ev.ecoEvent.remainingSec || 0)),
            choices
          };
        }
      }

      const ecoBuff = (ev.ecoBuff && ev.ecoBuff.remainingSec > 0) ? {
        label: ev.ecoBuff.label,
        resName: ev.ecoBuff.resId === 'all' ? '全资源' : (DATA.EVO_RES_BY_ID[ev.ecoBuff.resId] ? DATA.EVO_RES_BY_ID[ev.ecoBuff.resId].name : ev.ecoBuff.resId),
        pct: Math.round((ev.ecoBuff.mult - 1) * 100),
        remainingSec: Math.ceil(ev.ecoBuff.remainingSec)
      } : null;

      const genes = {
        unlocked: !!et.rna_translation,
        total: st.totalGenePts,
        used: st.usedGenePts,
        free: Math.max(0, st.totalGenePts - st.usedGenePts),
        channels: DATA.GENE_CHANNELS.map(ch => ({
          id: ch.id,
          name: ch.name,
          desc: ch.desc,
          value: (ev.geneAlloc && ev.geneAlloc[ch.id]) || 0
        }))
      };

      const activeStructs = DATA.EVO_STRUCTURES
        .filter(d => F.isEvoStructUnlocked(ev, d))
        .map(d => {
          const disp = DATA.getStructureDisplayForEvo(d, ev);
          const cost = F.getEvoStructCost(state, d.id);
          return {
            id: d.id,
            name: disp.name,
            tag: disp.tag,
            desc: disp.desc,
            effectDesc: disp.effectDesc,
            count: (ev.structs && ev.structs[d.id]) || 0,
            effScale: F.getEvoStructScale(state, d),
            cost,
            affordable: canAfford(state, cost, true)
          };
        });

      const solidifiedStructs = DATA.EVO_STRUCTURES
        .filter(d => d.realm !== st.tierInfo.realm && ((ev.structs && ev.structs[d.id]) || 0) > 0)
        .map(d => {
          const disp = DATA.getStructureDisplayForEvo(d, ev);
          return {
            id: d.id,
            name: disp.name,
            realm: d.realm,
            tier: d.eraTier,
            count: ev.structs[d.id]
          };
        });

      const blockedByCrisis = !!F.isEvoCrisisBlocking(ev);
      const availableMilestones = [];
      const forkMap = {};
      const forkOrder = [];
      for (const n of DATA.EVO_NODES) {
        if (!F.isEvoNodeAvailable(ev, n, true)) continue;
        const cost = F.getEvoNodeCost(state, n.id);
        const item = {
          id: n.id,
          name: n.name,
          desc: n.desc,
          pro: n.pro || '',
          con: n.con || '',
          group: n.group || null,
          isLeaf: !!n.isLeaf,
          species: n.species || null,
          ageMa: n.ageMa,
          crisis: n.crisis || null,
          cost,
          affordable: !blockedByCrisis && canAfford(state, cost, true)
        };
        if (!n.group) {
          availableMilestones.push(item);
        } else {
          if (!forkMap[n.group]) {
            const g = DATA.EVO_GROUPS[n.group] || { title: n.group };
            forkMap[n.group] = {
              groupId: n.group,
              title: g.title,
              big: !!g.big,
              final: !!g.final,
              options: []
            };
            forkOrder.push(n.group);
          }
          forkMap[n.group].options.push(item);
        }
      }
      const availableForkGroups = forkOrder.map(gid => forkMap[gid]);

      const leafSp = st.leafSpeciesId ? DATA.SPECIES_BY_ID[st.leafSpeciesId] : null;
      const leafSpecies = leafSp ? {
        id: leafSp.id,
        name: leafSp.name,
        clade: leafSp.clade,
        tagline: leafSp.tagline,
        isAquatic: DATA.isAquaticSpecies(leafSp.id)
      } : null;
      const canAwaken = !!leafSpecies && !ev.activeCrisis;

      // 严格零剧透：细胞共同期（真核细胞前）不剧透 23 物种前瞻，真核细胞大分化后开放演化前瞻方便玩家规划路线
      const outlookUnlocked = !!et.eukaryote;
      const reachableSpecies = [];
      let lockedSpeciesCount = 0;
      if (outlookUnlocked) {
        for (const sp of DATA.SPECIES_CATALOG) {
          const rs = F.getEvoSpeciesRouteStatus(ev, sp.id);
          if (rs.status === 'locked') {
            lockedSpeciesCount++;
          } else {
            reachableSpecies.push({
              id: sp.id,
              name: sp.name,
              clade: sp.clade,
              isAquatic: DATA.isAquaticSpecies(sp.id),
              status: rs.status,
              stepsLeft: rs.stepsLeft
            });
          }
        }
        reachableSpecies.sort((a, b) => a.stepsLeft - b.stepsLeft);
      }

      const pathHistory = (ev.path || []).map(nid => {
        const nd = DATA.EVO_NODE_BY_ID[nid];
        return { id: nid, name: nd ? nd.name : nid, isFork: !!(nd && nd.group), isLeaf: !!(nd && nd.isLeaf) };
      });

      const resolvedCrises = Object.entries(ev.resolvedCrises || {})
        .filter(([, v]) => !!v)
        .map(([cid]) => {
          const cd = F.getEvoCrisisDef(cid, ev);
          return { id: cid, title: cd ? cd.title : cid };
        });

      return {
        schemaVersion: SCHEMA_VERSION,
        era: 0,
        eraName: DATA.ERAS[0].name,
        simTime: Math.floor(state.simTime),
        prestige: state.prestige,
        evolution: {
          step: Object.keys(et).length,
          ageMa: Math.round(st.ageMa * 10) / 10,
          ageLabel: DATA.formatAgeMa(st.ageMa),
          stageLabel: st.stageLabel,
          sceneKey: st.sceneKey,
          season: st.season,
          globalMult: st.globalMult,
          tierInfo: st.tierInfo,
          kingdom: st.kingdom,
          kingdomName: st.kingdom ? DATA.KINGDOM_NAMES[st.kingdom] : '未分化（全物种共通细胞期）',
          isMulticell: st.isMulticell,
          defenseLv: st.defenseLv,
          resources,
          clicks,
          activeCrisis,
          resolvedCrises,
          activeThreat,
          ecoEvent,
          ecoBuff,
          genes,
          activeStructs,
          solidifiedStructs,
          blockedByCrisis,
          availableMilestones,
          availableForkGroups,
          pathHistory,
          leafSpecies,
          canAwaken,
          routeOutlook: {
            unlocked: outlookUnlocked,
            reachable: reachableSpecies,
            lockedCount: lockedSpeciesCount
          }
        },
        // 严格零剧透：Era 0 不暴露任何 Era 1+ 建筑、科技、资源、阶级、商帮！
        resources: [],
        craftResources: [],
        buildings: [],
        techsAvailable: [],
        techsDone: [],
        logs: (state.logs || []).slice(-35)
      };
    }

    // ---------- Era 1–3 文明视图 ----------
    const isAq = profile.isAquatic;
    const t = state.techs;
    const b = state.buildings;
    const rates = computed.rates;
    const caps = computed.caps;

    // 1. 可见基础资源（严格过滤未解锁，且绝对无 rations）
    const resources = DATA.BASE_RESOURCES
      .filter(r => F.isBaseResUnlocked(state, r))
      .map(r => {
        const amt = state.res[r.id] || 0;
        const cap = caps[r.id] || 0;
        const rate = Math.round((rates[r.id] || 0) * 100) / 100;
        let fullEta = null;
        if (rate > 0.001 && amt < cap) fullEta = Math.ceil((cap - amt) / rate);
        return {
          id: r.id,
          name: DATA.getResName(r.id, isAq),
          storageType: r.storageType,
          vol: r.vol,
          isByproduct: !!r.isByproduct,
          isWaste: !!r.isWaste,
          amount: Math.floor(amt * 10) / 10,
          cap,
          allocatedVol: computed.storagePool.allocatedVol[r.id] || 0,
          pinned: !!(state.pinnedResources && state.pinnedResources[r.id]),
          rate,
          fullEta,
          breakdown: computed.breakdown[r.id] || [],
          marketPrice: computed.prices[r.id] || null
        };
      });

    // 2. 可见精制品（市场不可买）
    const craftResources = DATA.CRAFT_RESOURCES
      .filter(c => !c.unlockTech || t[c.unlockTech])
      .map(c => ({
        id: c.id,
        name: DATA.getResName(c.id, isAq),
        amount: Math.floor((state.res[c.id] || 0) * 10) / 10,
        rate: Math.round((rates[c.id] || 0) * 100) / 100,
        recipe: c.recipe,
        canManualCraft: !(state.challenges && state.challenges.no_manual_craft) && canAfford(state, c.recipe, false),
        breakdown: computed.breakdown[c.id] || []
      }));

    // 3. 可见岗位（含阶级归属）
    const jobs = DATA.JOBS
      .filter(jb => isJobVisible(state, jb))
      .map(jb => ({
        id: jb.id,
        name: DATA.getJobName(jb.id, isAq),
        classId: jb.classId,
        workers: (state.jobs && state.jobs[jb.id]) || 0,
        cap: computed.popInfo.jobCaps[jb.id] || 0
      }));
    const assigned = jobs.reduce((a, x) => a + x.workers, 0);
    const unemployed = Math.max(0, (state.pop || 0) - assigned);

    // 4. 可见建筑（含演化标签、当前实际成本与倒计时）
    const buildings = DATA.BUILDINGS
      .filter(bld => isBuildingVisible(state, bld))
      .map(bld => {
        const cost = F.getBuildingCost(state, bld.id, profile, computed.civic, computed.social);
        const ev = DATA.getBuildingEvolutionInfo(bld, t);
        const effScale = Math.max(1.12, bld.costScale + ev.creepDelta + profile.mods.costScaleDelta + PRESTIGE.getCreepDelta(state.prestige));
        return {
          id: bld.id,
          cat: bld.cat,
          zone: bld.zone,
          era: bld.era,
          name: DATA.getBuildingName(bld.id, t, isAq),
          desc: bld.desc,
          count: b[bld.id] || 0,
          evoLevel: ev.evoLevel,
          evoNotes: ev.notes,
          effScale: Math.round(effScale * 100) / 100,
          cost,
          affordable: canAfford(state, cost, false),
          eta: estimateEtaSeconds(state, cost, rates)
        };
      });

    // 5. 科技（2A 严格零剧透：只展示当前可研 + 已研）
    const techsAvailable = DATA.TECHS
      .filter(tk => !t[tk.id] && isTechVisible(state, tk))
      .map(tk => {
        const cost = F.getTechCost(state, tk.id, profile, computed.civic);
        const disc = (state.techBreakthroughs && state.techBreakthroughs[tk.id]) || 0;
        const specHave = (state.specimens && state.specimens[tk.domain]) || 0;
        return {
          id: tk.id,
          era: tk.era,
          domain: tk.domain,
          domainName: DATA.SPECIMEN_BY_ID[tk.domain].domainName,
          name: DATA.getTechName(tk.id, isAq),
          eff: tk.eff,
          cost,
          affordable: canAfford(state, cost, false),
          eta: estimateEtaSeconds(state, cost, rates),
          breakthroughPct: Math.round(disc * 100),
          canBreakthrough: !!cost.knowledge && specHave >= 1 && disc < 0.45
        };
      });
    const techsDone = DATA.TECHS
      .filter(tk => !!t[tk.id])
      .map(tk => ({ id: tk.id, era: tk.era, name: DATA.getTechName(tk.id, isAq), domain: tk.domain }));

    // 6. 实证样本（解锁口述学社后可见；入馆需档案馆）
    const specimensVisible = !!t.quarrying || !!t.clay_archive;
    const specimens = specimensVisible ? DATA.SPECIMENS.map(sp => ({
      id: sp.id,
      name: sp.name,
      domainName: sp.domainName,
      desc: sp.desc,
      amount: Math.floor((state.specimens && state.specimens[sp.id]) || 0),
      progress: Math.round((((state.specimens && state.specimens[sp.id]) || 0) % 1) * 100),
      ratePerMin: Math.round((computed.specimenRates[sp.id] || 0) * 60 * 100) / 100,
      archived: (state.archivedSpecimens && state.archivedSpecimens[sp.id]) || 0,
      canArchive: !!t.clay_archive && ((state.specimens && state.specimens[sp.id]) || 0) >= 1
    })) : [];

    // 7. 支柱 ① 地貌勘探与节点
    const surveyUnlocked = !!t.hunting_craft || !!t.quarrying;
    const maxDepth = t.iron_prospecting ? 3 : (t.tin_prospecting ? 2 : (t.hunting_craft ? 1 : 0));
    const undiscoveredCount = DATA.SURVEY_NODES.filter(n => !n.initial && n.depth <= maxDepth && (!n.unlockTech || t[n.unlockTech]) && !(state.discoveredNodes || []).includes(n.id)).length;
    const survey = {
      unlocked: surveyUnlocked,
      canModeSwitch: !!t.quarrying,
      maxActiveNodes: computed.maxActiveNodes,
      activeCount: (state.activeNodes || []).length,
      expeditionProgress: Math.round((state.surveyProgress || 0) * 100),
      expeditionRunning: !!state.surveyRunning,
      undiscoveredCount,
      nodes: DATA.SURVEY_NODES
        .filter(n => (state.discoveredNodes || []).includes(n.id))
        .map(n => ({
          id: n.id,
          depth: n.depth,
          name: isAq ? n.oceanName : n.name,
          desc: n.desc,
          active: (state.activeNodes || []).includes(n.id),
          mode: (state.nodeModes && state.nodeModes[n.id]) || 'coarse',
          coarseYield: n.coarseYield,
          precisionYield: n.precisionYield
        }))
    };

    // 8. 支柱 ② 物理仓容池 (m³)
    const storagePool = {
      unlocked: !!t.settlement,
      totalBulkVol: computed.storagePool.totalBulkVol,
      usedVol: computed.storagePool.usedVol,
      preset: state.storagePreset || 'balanced',
      presets: DATA.STORAGE_PRESETS.filter(p => p.id !== 'order_rush' || !!t.barter_law)
    };

    // 9. 支柱 ③ 产业网完整度 × 三域生态
    const processSlots = DATA.PROCESS_SLOTS
      .filter(sl => !sl.unlockTech || t[sl.unlockTech])
      .map(sl => ({
        id: sl.id,
        name: isAq ? sl.oceanName : sl.name,
        activeRouteId: (F.getActiveProcessRoute(state, sl.id) || {}).id,
        routes: sl.routes
          .filter(r => !r.unlockTech || t[r.unlockTech])
          .map(r => ({
            id: r.id,
            name: isAq ? r.oceanName : r.name,
            desc: r.desc
          }))
      }));

    const ecology = computed.web.unlocked ? {
      unlocked: true,
      webIntegrity: computed.web.integrity,
      webSynergyPct: Math.round((computed.web.synergyMult - 1) * 100),
      webLinks: computed.web.links,
      wasteLoadVol: computed.web.wasteLoadVol,
      domains: DATA.ECO_DOMAINS.map(d => ({
        id: d.id,
        name: isAq ? d.oceanName : d.name,
        value: Math.round((state.eco && state.eco[d.id]) || 80),
        deltaPerMin: Math.round((computed.ecoDelta[d.id] || 0) * 60 * 10) / 10,
        zone: computed.ecoM.zones[d.id],
        greenDesc: d.greenDesc,
        redDesc: d.redDesc
      })),
      processSlots
    } : { unlocked: false };

    // 10. 支柱 ④ 实时市场、动态商帮契约 & 走廊驻留
    const tradeUnlocked = !!t.barter_law;
    const corridorsUnlocked = !!t.river_port;
    const usedCorridors = DATA.POLITIES.filter(p => state.polities && state.polities[p.id] && !state.polities[p.id].unified && state.polities[p.id].posture !== 'idle').length;
    const trade = tradeUnlocked ? {
      unlocked: true,
      corridorsUnlocked,
      noMarketBuy: !!(state.challenges && state.challenges.no_market_buy),
      marketShift: state.marketShift ? {
        name: DATA.MARKET_SHIFT_BY_ID[state.marketShift.id].name,
        res: DATA.MARKET_SHIFT_BY_ID[state.marketShift.id].res,
        resName: DATA.getResName(DATA.MARKET_SHIFT_BY_ID[state.marketShift.id].res, isAq),
        priceMult: DATA.MARKET_SHIFT_BY_ID[state.marketShift.id].priceMult,
        ttl: Math.ceil(state.marketShift.ttl || 0)
      } : null,
      maxActiveContracts: computed.maxActiveContracts,
      availableContracts: (state.availableContracts || []).map(c => ({
        id: c.id,
        polityId: c.polityId,
        polityName: isAq ? DATA.POLITY_BY_ID[c.polityId].oceanName : DATA.POLITY_BY_ID[c.polityId].name,
        reqRes: c.reqRes,
        reqResName: DATA.getResName(c.reqRes, isAq),
        reqAmt: c.reqAmt,
        rewardGold: c.rewardGold,
        rewardBonusRes: c.rewardBonusRes,
        rewardBonusName: c.rewardBonusRes ? DATA.getResName(c.rewardBonusRes, isAq) : null,
        rewardBonusAmt: c.rewardBonusAmt || 0,
        ttl: Math.ceil(c.ttl)
      })),
      activeContracts: (state.activeContracts || []).map(c => ({
        id: c.id,
        polityId: c.polityId,
        polityName: isAq ? DATA.POLITY_BY_ID[c.polityId].oceanName : DATA.POLITY_BY_ID[c.polityId].name,
        reqRes: c.reqRes,
        reqResName: DATA.getResName(c.reqRes, isAq),
        reqAmt: c.reqAmt,
        haveAmt: Math.floor(state.res[c.reqRes] || 0),
        canDeliver: (state.res[c.reqRes] || 0) >= c.reqAmt,
        rewardGold: c.rewardGold,
        rewardBonusRes: c.rewardBonusRes,
        rewardBonusName: c.rewardBonusRes ? DATA.getResName(c.rewardBonusRes, isAq) : null,
        rewardBonusAmt: c.rewardBonusAmt || 0,
        ttl: Math.ceil(c.ttl)
      })),
      maxCorridorSlots: computed.maxCorridorSlots,
      usedCorridors,
      armyPower: computed.armyPower,
      polities: corridorsUnlocked ? DATA.POLITIES.map(p => {
        const ps = (state.polities && state.polities[p.id]) || { influence: 0, defense: p.baseDefense, posture: 'idle', unified: false, raidCd: 0 };
        const winRatio = computed.armyPower / Math.max(1, ps.defense);
        const estWinChance = Math.round(F.clamp(winRatio / (winRatio + 0.85), 0.05, 0.96) * 100);
        return {
          id: p.id,
          name: isAq ? p.oceanName : p.name,
          influence: Math.round(ps.influence * 10) / 10,
          defense: Math.round(ps.defense),
          posture: ps.posture,
          unified: !!ps.unified,
          unifyGold: p.unifyGold,
          canUnify: !!t.corridor_hegemony && !ps.unified && ps.influence >= 100,
          canBuyout: !!t.corridor_hegemony && !ps.unified && (state.res.gold || 0) >= p.unifyGold && ps.influence >= 50,
          unifyBonusDesc: p.unifyBonusDesc,
          raidCd: Math.ceil(ps.raidCd || 0),
          estWinChance
        };
      }) : [],
      postures: DATA.CORRIDOR_POSTURES
    } : { unlocked: false };

    // 11. 支柱 ⑤ 三层制度与四大社会阶级
    const governanceUnlocked = !!t.tribal_customs;
    const governance = governanceUnlocked ? {
      unlocked: true,
      classesUnlocked: computed.social.unlocked,
      taxUnlocked: !!t.coinage_bank,
      taxRate: state.taxRate || 15,
      regimeId: state.regime || 'tribal_council',
      regimes: DATA.REGIMES
        .filter(r => !r.unlockTech || t[r.unlockTech])
        .map(r => ({
          id: r.id,
          name: isAq ? r.oceanName : r.name,
          desc: r.desc,
          active: (state.regime || 'tribal_council') === r.id
        })),
      maxCharterSlots: computed.maxCharterSlots,
      equippedCharters: state.equippedCharters || [],
      charters: DATA.CHARTERS
        .filter(ch => !ch.unlockTech || t[ch.unlockTech])
        .map(ch => ({
          id: ch.id,
          domain: ch.domain,
          name: ch.name,
          desc: ch.desc,
          equipped: (state.equippedCharters || []).includes(ch.id)
        })),
      activeResonances: computed.civic.resonances.map(r => ({ id: r.id, name: r.name, desc: r.desc })),
      decrees: DATA.DECREES
        .filter(d => !d.unlockTech || t[d.unlockTech])
        .map(d => ({
          id: d.id,
          name: d.name,
          desc: d.desc,
          activeLeft: Math.ceil((state.decreeActive && state.decreeActive[d.id]) || 0),
          cooldownLeft: Math.ceil((state.decreeCooldown && state.decreeCooldown[d.id]) || 0),
          affordable: !d.cost || canAfford(state, d.cost, false)
        })),
      classes: computed.social.unlocked ? Object.values(computed.social.classes) : []
    } : { unlocked: false };

    // 12. ARPA 式 1%/10%/25% 分期工程
    const projects = DATA.STAGED_PROJECTS
      .filter(p => !p.unlockTech || t[p.unlockTech])
      .map(p => {
        const ps = (state.projects && state.projects[p.id]) || { rank: 0, pct: 0 };
        const maxed = ps.rank >= p.maxRank;
        const cost1 = maxed ? null : F.getProjectStepCost(state, p.id, 1, computed.civic);
        const cost10 = maxed ? null : F.getProjectStepCost(state, p.id, 10, computed.civic);
        const cost25 = maxed ? null : F.getProjectStepCost(state, p.id, 25, computed.civic);
        return {
          id: p.id,
          kind: p.kind,
          name: isAq ? p.oceanName : p.name,
          desc: p.desc,
          rank: ps.rank,
          maxRank: p.maxRank,
          pct: ps.pct,
          maxed,
          rankBonusDesc: p.rankBonusDesc,
          cost1, affordable1: !maxed && canAfford(state, cost1, false),
          cost10, affordable10: !maxed && canAfford(state, cost10, false),
          cost25, affordable25: !maxed && canAfford(state, cost25, false)
        };
      });

    // 13. 星火重置与 CRISPR（仅解锁 spark_ignition 或已有余烬/重置记录时可见）
    const prestigeVisible = !!t.spark_ignition || (state.prestige && (state.prestige.resets > 0 || state.prestige.embers > 0));
    const resetPreview = prestigeVisible ? PRESTIGE.estimateResetReward(state, 'T1_CRITICAL') : null;

    return {
      schemaVersion: SCHEMA_VERSION,
      era: state.era,
      eraName: isAq ? DATA.ERAS[state.era].oceanName : DATA.ERAS[state.era].name,
      simTime: Math.floor(state.simTime),
      day: state.day || 1,
      year: state.year || 1,
      season: isAq ? computed.morale.season.oceanName : computed.morale.season.name,
      weather: isAq ? computed.morale.weather.oceanName : computed.morale.weather.name,
      origin: {
        speciesId: profile.origin.speciesId,
        speciesName: profile.origin.speciesName,
        genusName: profile.origin.genusName,
        habitatName: profile.origin.habitatName,
        planetAffixName: profile.origin.planetAffixName,
        isAquatic: isAq,
        cladeName: isAq ? profile.cladeRule.oceanName : profile.cladeRule.name,
        effects: profile.activeEffectsList
      },
      pop: state.pop || 0,
      popCap: computed.popInfo.popCap,
      unemployed,
      morale: {
        current: computed.morale.current,
        cap: computed.morale.cap,
        prodPct: Math.round((computed.morale.prodMult - 1) * 100)
      },
      mechPower: computed.mechPower,
      resources,
      craftResources,
      jobs,
      buildings,
      buildQueue: state.buildQueue || [],
      techsAvailable,
      techsDone,
      specimens,
      survey,
      storagePool,
      ecology,
      trade,
      governance,
      projects,
      activeEvent: state.activeEvent || null,
      prestigeVisible,
      prestige: state.prestige,
      resetPreview,
      crisprShop: prestigeVisible ? DATA.CRISPR_UPGRADES.map(u => {
        const lv = (state.prestige && state.prestige.crispr && state.prestige.crispr[u.id]) || 0;
        return {
          id: u.id, name: u.name, desc: u.desc, level: lv, maxLevel: u.maxLevel,
          nextCost: lv < u.maxLevel ? u.costs[lv] : null,
          affordable: lv < u.maxLevel && ((state.prestige && state.prestige.embers) || 0) >= u.costs[lv]
        };
      }) : [],
      logs: (state.logs || []).slice(-40)
    };
  }

  return {
    SCHEMA_VERSION,
    isZoneUnlocked,
    isTechVisible,
    isBuildingVisible,
    isJobVisible,
    canAfford,
    computeVisualSnapshot,
    computeUISnapshot
  };
});
