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

  function estimateEtaSeconds(state, cost, rates, caps, surveyMet) {
    if (surveyMet === false) return -3; // 未探明地形前置，严禁误导显示倒计时！
    if (!cost) return 0;
    let maxSec = 0;
    for (const [k, v] of Object.entries(cost)) {
      const have = (state.res && state.res[k]) || 0;
      if (have >= v) continue;
      if (caps && caps[k] !== undefined && caps[k] > 0 && v > caps[k] + 1e-6) return -2;
      const r = (rates && rates[k]) || 0;
      if (r <= 0.0001) return null;
      const s = (v - have) / r;
      if (s > maxSec) maxSec = s;
    }
    return Math.ceil(maxSec);
  }

  // =========================================================================
  // 权威函数：computeVisualSnapshot(state, computed, profile)
  // 严守：绝不因 state.era 跳级或单研科技而白嫖满级外观，完全由实际建成数 + 对应时代建筑计算 zoneStages (0/1/2) 与 zoneEraStyle！
  // =========================================================================
  function computeVisualSnapshot(state, computed, profile) {
    const b = state.buildings;
    const t = state.techs;
    const projs = state.projects || {};

    if (state.era === 0) {
      const ev = state.evo || {};
      const st = F.computeEvoStats(state);
      const activeEvents = [];
      if (st.cataclysm) activeEvents.push('cataclysm:' + st.cataclysm.id + ':' + st.cataclysm.phase);
      if (st.reserveDepleted) activeEvents.push('reserve_depleted:' + st.cataclysm.targetRes);
      return {
        schemaVersion: SCHEMA_VERSION,
        era: 0,
        layer: 'L0',
        habitat: 'primordial_soup',
        isAquatic: !!(st.leafSpeciesId && DATA.isAquaticSpecies(st.leafSpeciesId)),
        planetBiome: st.sceneKey,
        evoBiomeId: st.biomes.current.id,
        planetAffix: null,
        unlockedZones: [],
        zoneStages: {},
        zoneProgress: {},
        zoneEraStyle: {},
        buildingTiers: {},
        weather: (st.cataclysm && st.cataclysm.phase === 'peak') ? st.cataclysm.id : st.season.id,
        season: st.season.id,
        dayProgress: (state.simTime % 30) / 30,
        wonderStages: { stone: 0, bronze: 0, iron: 0 },
        eco: { biomass: 100, hydro: 100, atmo: 100 },
        webIntegrity: 0,
        evoStep: ev.step || 0,
        evoStage: st.stageLabel,
        evoTier: st.tierInfo.tier,
        evoRealm: st.tierInfo.realm,
        evoPop: st.pop,
        evoCarryingCap: st.carryingCap,
        evoOxygen: st.biosphere.oxygen,
        evoGlobalTempC: st.biosphere.globalTempC,
        evoAsteroidKm: st.biosphere.asteroidKm,
        evoDustPct: st.biosphere.dustPct,
        evoSunlightPct: st.biosphere.sunlightPct,
        ageMa: Math.round(st.ageMa * 10) / 10,
        kingdom: st.kingdom,
        activeEvents
      };
    }

    const zoneStages = {};
    const zoneProgress = {};
    const zoneEraStyle = {};

    // 1. center（仅在实际落成对应时代建筑时晋升外观阶位，绝不因空研科技白嫖外观！）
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
    zoneEraStyle.center = (b.tenement || 0) > 0 ? 3
      : (((b.townhouse || 0) > 0 || (b.treasury_bank || 0) > 0 || (b.amphitheatre || 0) > 0 || (b.luxury_atelier || 0) > 0) ? 2 : 1);

    // 2. farm
    const farmBuilt = (b.farm || 0) + (b.hunting_camp || 0) + (b.pasture || 0) + (b.irrigation || 0) + (b.forest_nursery || 0);
    if (!isZoneUnlocked(state, 'farm') || farmBuilt === 0) {
      zoneStages.farm = 0; zoneProgress.farm = 0;
    } else if (farmBuilt >= 5 && ((b.irrigation || 0) + (b.pasture || 0) + (b.forest_nursery || 0)) >= 1) {
      zoneStages.farm = 2; zoneProgress.farm = Math.min(1, 0.72 + (farmBuilt - 5) * 0.04);
    } else {
      zoneStages.farm = 1; zoneProgress.farm = Math.min(0.68, 0.16 + farmBuilt * 0.10);
    }
    zoneEraStyle.farm = (farmBuilt > 0 && (b.watermill || 0) > 0 && !!t.geared_shaft) ? 3
      : (((b.irrigation || 0) > 0 || (b.forest_nursery || 0) > 0) ? 2 : 1);

    // 3. industry
    const indBuilt = (b.lumber_camp || 0) + (b.sawmill || 0) + (b.workshop || 0) + (b.kiln || 0) + (b.bronze_smelter || 0) + (b.blast_furnace || 0) + (b.glass_works || 0) + (b.steam_engine || 0);
    if (indBuilt === 0) {
      zoneStages.industry = 0; zoneProgress.industry = 0;
    } else if (((b.workshop || 0) >= 1 && ((b.kiln || 0) + (b.bronze_smelter || 0) + (b.blast_furnace || 0)) >= 1 && indBuilt >= 5) || indBuilt >= 7) {
      zoneStages.industry = 2; zoneProgress.industry = Math.min(1, 0.72 + (indBuilt - 5) * 0.04);
    } else {
      zoneStages.industry = 1; zoneProgress.industry = Math.min(0.68, 0.16 + indBuilt * 0.10);
    }
    zoneEraStyle.industry = ((b.blast_furnace || 0) > 0 || (b.glass_works || 0) > 0 || (b.steam_engine || 0) > 0) ? 3
      : (((b.bronze_smelter || 0) > 0 || (b.sawmill || 0) > 0) ? 2 : 1);

    // 4. quarry
    const qryBuilt = (b.quarry_pit || 0) + (b.stone_works || 0) + (b.metal_mine || 0) + (b.coal_mine || 0);
    if (!isZoneUnlocked(state, 'quarry') || qryBuilt === 0) {
      zoneStages.quarry = 0; zoneProgress.quarry = 0;
    } else if (qryBuilt >= 4 && ((b.metal_mine || 0) + (b.stone_works || 0)) >= 1) {
      zoneStages.quarry = 2; zoneProgress.quarry = Math.min(1, 0.72 + (qryBuilt - 4) * 0.05);
    } else {
      zoneStages.quarry = 1; zoneProgress.quarry = Math.min(0.68, 0.18 + qryBuilt * 0.12);
    }
    zoneEraStyle.quarry = ((b.coal_mine || 0) > 0 || ((b.metal_mine || 0) > 0 && !!t.iron_mining)) ? 3
      : (((b.stone_works || 0) > 0 || ((b.metal_mine || 0) > 0 && !!t.tin_prospecting)) ? 2 : 1);

    // 5. river
    const rivBuilt = (b.barter_post || 0) + (b.harbor_wharf || 0) + (b.watermill || 0) + (b.timber_storehouse || 0) + (b.iron_warehouse || 0) + (b.scrubber_basin || 0);
    if (!isZoneUnlocked(state, 'river') || rivBuilt === 0) {
      zoneStages.river = 0; zoneProgress.river = 0;
    } else if (rivBuilt >= 4 && ((b.harbor_wharf || 0) >= 1 || (b.watermill || 0) >= 1)) {
      zoneStages.river = 2; zoneProgress.river = Math.min(1, 0.72 + (rivBuilt - 4) * 0.05);
    } else {
      zoneStages.river = 1; zoneProgress.river = Math.min(0.68, 0.18 + rivBuilt * 0.12);
    }
    zoneEraStyle.river = ((b.iron_warehouse || 0) > 0 || (b.scrubber_basin || 0) > 0) ? 3
      : (((b.harbor_wharf || 0) > 0 || (b.watermill || 0) > 0 || (b.timber_storehouse || 0) > 0) ? 2 : 1);

    // 6. academy（0 座建成严格保持 1，绝不虚报 Era 2！）
    const acaBuilt = (b.academy || 0) + (b.observatory || 0) + (b.printing_hall || 0);
    if (!isZoneUnlocked(state, 'academy') || acaBuilt === 0) {
      zoneStages.academy = 0; zoneProgress.academy = 0;
    } else if (acaBuilt >= 3 && ((b.observatory || 0) >= 1 || (b.printing_hall || 0) >= 1)) {
      zoneStages.academy = 2; zoneProgress.academy = Math.min(1, 0.72 + (acaBuilt - 3) * 0.06);
    } else {
      zoneStages.academy = 1; zoneProgress.academy = Math.min(0.68, 0.22 + acaBuilt * 0.15);
    }
    zoneEraStyle.academy = acaBuilt === 0 ? 1 : ((b.printing_hall || 0) > 0 ? 3 : 2);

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

    const activeEvents = [];
    if (state.activeEvent) activeEvents.push('petition:' + state.activeEvent.id);
    for (const [did, left] of Object.entries(state.decreeActive || {})) {
      if (left > 0) activeEvents.push('decree:' + did);
    }
    if (computed && computed.ecoM && computed.ecoM.zones) {
      for (const d of ['biomass', 'hydro', 'atmo']) {
        if (computed.ecoM.zones[d] === 'red') activeEvents.push('eco_red:' + d);
      }
    }
    if (computed && computed.web && computed.web.wasteOverflow && computed.web.wasteOverflow.count > 0) {
      for (const w of ['ash', 'slag', 'tar']) {
        if (computed.web.wasteOverflow[w]) activeEvents.push('waste_overflow:' + w);
      }
    }
    if (state.marketShift && state.marketShift.id) activeEvents.push('shift:' + state.marketShift.id);

    const eraMeta = DATA.ERAS[state.era];
    return {
      schemaVersion: SCHEMA_VERSION,
      era: state.era,
      layer: (eraMeta && eraMeta.layer) || 'L2',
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
      dayProgress: ((state.civTime || 0) % DATA.SECONDS_PER_CYCLE_DAY) / DATA.SECONDS_PER_CYCLE_DAY,
      wonderStages,
      eco: {
        biomass: Math.round((state.eco && state.eco.biomass) || 80),
        hydro: Math.round((state.eco && state.eco.hydro) || 80),
        atmo: Math.round((state.eco && state.eco.atmo) || 80)
      },
      webIntegrity: computed.web ? computed.web.integrity : 0,
      activeEvents
    };
  }

  // =========================================================================
  // UI 零剧透完整只读快照（严格屏蔽未解锁时代与未前置系统）
  // =========================================================================
  function computeUISnapshot(state, computed, profile) {
    // ---------- Era 0 史前演化专属视图（100% 零剧透 Era 1+；A1 活体种群 × B 行星生态瓶 × 3 资源 × 32 器官 × 3 场大考） ----------
    if (state.era === 0) {
      const ev = state.evo || {};
      const et = ev.techs || {};
      const st = F.computeEvoStats(state);
      const unlocked = ev.unlockedRes || { gene: true };

      const resources = DATA.EVO_RESOURCES
        .filter(r => !!unlocked[r.id])
        .map(r => ({
          id: r.id,
          name: r.name,
          sub: DATA.getEvoResourceSub(r.id, st.kingdom, st.isMulticell, ev),
          amount: Math.floor((ev[r.id] || 0) * 10) / 10,
          cap: st.caps[r.id] || r.baseCap,
          rate: Math.round((st.rates[r.id] || 0) * 100) / 100,
          grossRate: Math.round((st.grossRates[r.id] || 0) * 100) / 100,
          peakDrain: Math.round((st.peakDrains[r.id] || 0) * 100) / 100
        }));

      const rescueGene = !!(st.rescueActive && st.rescueTargetRes === 'gene');
      const rescueAtp = !!(st.rescueActive && st.rescueTargetRes === 'atp');
      const rescueBio = !!(st.rescueActive && st.rescueTargetRes === 'biomass');
      const clicks = {
        geneGain: rescueGene ? Math.max(st.clickGene, st.emergencyClickGain) : st.clickGene,
        geneCan: (ev.gene || 0) < (st.caps.gene || 65) - 1e-6,
        geneRescue: rescueGene,
        atpUnlocked: !!unlocked.atp,
        atpCost: rescueAtp ? 0 : st.atpClickCost,
        atpGain: rescueAtp ? Math.max(st.atpClickGain, st.emergencyClickGain) : st.atpClickGain,
        atpCan: !!unlocked.atp && (rescueAtp || (ev.gene || 0) + 1e-6 >= st.atpClickCost) && (ev.atp || 0) < (st.caps.atp || 55) - 1e-6,
        atpRescue: rescueAtp,
        biomassUnlocked: !!unlocked.biomass,
        biomassCost: rescueBio ? 0 : st.biomassClickCost,
        biomassGain: rescueBio ? Math.max(st.biomassClickGain, st.emergencyClickGain) : st.biomassClickGain,
        biomassCan: !!unlocked.biomass && (rescueBio || (ev.atp || 0) + 1e-6 >= st.biomassClickCost) && (ev.biomass || 0) < (st.caps.biomass || 65) - 1e-6,
        biomassRescue: rescueBio
      };

      const cataclysm = st.cataclysm ? Object.assign({}, st.cataclysm, {
        remainingSec: Math.ceil(Math.max(0, st.cataclysm.remainingSec || 0)),
        totalSec: Math.ceil(st.cataclysm.totalSec || 30)
      }) : null;

      const completedCataclysms = DATA.EVO_CATACLYSM_ORDER
        .filter(cid => !!(ev.completedCataclysms && ev.completedCataclysms[cid]))
        .map(cid => ({
          id: cid,
          title: DATA.EVO_CATACLYSMS[cid].title,
          boomTitle: DATA.EVO_CATACLYSMS[cid].boomTitle
        }));

      const activeStructs = DATA.EVO_STRUCTURES
        .filter(d => F.isEvoStructUnlocked(ev, d))
        .map(d => {
          const disp = DATA.getStructureDisplayForEvo(d, ev);
          let effectDesc = disp.effectDesc;
          if (d.id === 'lipid_membrane') {
            if (!unlocked.atp && !unlocked.biomass) {
              effectDesc = '遗传上限 +58 · 抗逆护甲 +1';
            } else if (unlocked.atp && !unlocked.biomass) {
              effectDesc = '遗传/ATP 上限 +58/+36 · 抗逆护甲 +1';
            } else {
              effectDesc = '全储备上限 +58/+36/+36 · 抗逆护甲 +1';
            }
          }
          const cost = F.getEvoStructCost(state, d.id);
          return {
            id: d.id,
            name: disp.name,
            tag: disp.tag,
            desc: disp.desc,
            effectDesc,
            count: (ev.structs && ev.structs[d.id]) || 0,
            effScale: F.getEvoStructScale(state, d),
            cost,
            affordable: canAfford(state, cost, true)
          };
        });
      const hasCarryOrganUnlocked = DATA.EVO_STRUCTURES.some(d => d.carryPct && F.isEvoStructUnlocked(ev, d));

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

      const availableMilestones = [];
      const forkMap = {};
      const forkOrder = [];
      for (const n of DATA.EVO_NODES) {
        if (!F.isEvoNodeAvailable(ev, n)) continue;
        const cost = F.getEvoNodeCost(state, n.id);
        const minPop = n.minPop || 0;
        const popMet = !minPop || st.pop >= minPop;
        const minOxygen = n.minOxygen || 0;
        const curOxygen = (st.biosphere && typeof st.biosphere.oxygen === 'number') ? st.biosphere.oxygen : 0;
        const oxyMet = !minOxygen || (curOxygen + 1e-6 >= minOxygen);
        const catGateMet = !n.requiresCataclysm || !!(ev.completedCataclysms && ev.completedCataclysms[n.requiresCataclysm]);
        const catGateTitle = n.requiresCataclysm && DATA.EVO_CATACLYSMS[n.requiresCataclysm]
          ? DATA.EVO_CATACLYSMS[n.requiresCataclysm].title : null;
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
          cataclysm: n.cataclysm || null,
          minPop,
          popMet,
          minOxygen,
          oxyMet,
          catGateMet,
          catGateTitle,
          cost,
          affordable: canAfford(state, cost, true) && popMet && catGateMet && oxyMet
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
      const peakBlockingAwaken = !!(ev.cataclysm && ev.cataclysm.phase === 'peak');
      const doneCat = ev.completedCataclysms || {};
      const missingCatId = DATA.EVO_CATACLYSM_ORDER.find(cid => !doneCat[cid]);
      const canAwaken = !!leafSpecies && !peakBlockingAwaken && !missingCatId;
      let awakenBlockReason = '';
      if (leafSpecies && !canAwaken) {
        if (peakBlockingAwaken) {
          const def = DATA.EVO_CATACLYSMS[ev.cataclysm.id];
          awakenBlockReason = `正在经历「${def ? def.title : ev.cataclysm.id}」大灭绝峰期，请硬扛渡过后再${leafSpecies.isAquatic ? '开启深海星火' : '点亮智慧星火'}！`;
        } else if (missingCatId) {
          const def = DATA.EVO_CATACLYSMS[missingCatId];
          awakenBlockReason = `物种已定型，但尚需经历并渡过地质大考「${def ? def.title : missingCatId}」峰期后方可加冕觉醒！`;
        }
      }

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

      const prestigeVisible = !!(state.prestige && (state.prestige.resets > 0 || state.prestige.embers > 0));
      const crisprShop = prestigeVisible ? DATA.CRISPR_UPGRADES.map(u => {
        const lv = (state.prestige && state.prestige.crispr && state.prestige.crispr[u.id]) || 0;
        return {
          id: u.id, name: u.name, desc: u.desc, level: lv, maxLevel: u.maxLevel,
          nextCost: lv < u.maxLevel ? u.costs[lv] : null,
          affordable: lv < u.maxLevel && ((state.prestige && state.prestige.embers) || 0) >= u.costs[lv]
        };
      }) : [];

      const stepCount = Object.keys(et).length;
      const canToggleChallenges = stepCount === 0;
      const challenges = DATA.CHALLENGE_MODS.map(cm => ({
        id: cm.id,
        name: cm.name,
        desc: cm.desc,
        active: !!(state.challenges && state.challenges[cm.id]),
        run1Starless: cm.id === 'no_ember_prod' && !(state.prestige && state.prestige.resets > 0)
      }));

      return {
        schemaVersion: SCHEMA_VERSION,
        era: 0,
        eraName: DATA.ERAS[0].name,
        simTime: Math.floor(state.simTime),
        prestigeVisible,
        prestige: state.prestige,
        crisprShop,
        canToggleChallenges,
        challenges,
        challengeStars: PRESTIGE.countChallengeStars(state.challenges, state.prestige),
        evolution: {
          step: stepCount,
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
          pop: st.pop,
          carryingCap: st.carryingCap,
          occupancyPct: st.occupancyPct,
          crowdingState: st.crowdingState,
          crowdingLabel: st.crowdingLabel,
          crowdingMult: st.crowdingMult,
          hasCarryOrganUnlocked,
          popGrowthPerSec: st.popGrowthPerSec,
          popMetabolicMult: st.popMetabolicMult,
          popCapMult: st.popCapMult,
          biomes: st.biomes,
          biomesTotal: DATA.EVO_BIOMES.length,
          biosphere: st.biosphere,
          cataclysm,
          completedCataclysms,
          bottlenecks: ev.bottlenecks || 0,
          defenseLv: st.defenseLv,
          armorBenchmark: st.armorBenchmark,
          resiliencePct: st.resiliencePct,
          resources,
          clicks,
          activeStructs,
          solidifiedStructs,
          availableMilestones,
          availableForkGroups,
          pathHistory,
          leafSpecies,
          canAwaken,
          peakBlockingAwaken,
          awakenBlockReason,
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
    const cladeId = profile.cladeRuleId || 'standard';
    const t = state.techs;
    const b = state.buildings;
    const rates = computed.rates;
    const caps = computed.caps;
    const craftCaps = computed.craftCaps || {};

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
          name: DATA.getResName(r.id, isAq, cladeId),
          storageType: r.storageType,
          vol: r.vol,
          isByproduct: !!r.isByproduct,
          isWaste: !!r.isWaste,
          amount: Math.floor(amt * 10) / 10,
          cap,
          dedicatedCap: (computed.storagePool.dedicatedCaps && computed.storagePool.dedicatedCaps[r.id]) || 0,
          generalCap: (computed.storagePool.generalCaps && computed.storagePool.generalCaps[r.id]) || 0,
          allocatedVol: computed.storagePool.allocatedVol[r.id] || 0,
          allocWeight: (computed.storagePool.allocWeights && computed.storagePool.allocWeights[r.id] !== undefined)
            ? computed.storagePool.allocWeights[r.id] : 0,
          rate,
          fullEta,
          breakdown: computed.breakdown[r.id] || [],
          marketPrice: computed.prices[r.id] || null
        };
      });

    // 2. 可见精制品（市场不可买，带合理软库容）
    const craftResources = DATA.CRAFT_RESOURCES
      .filter(c => !c.unlockTech || t[c.unlockTech])
      .map(c => {
        const cap = craftCaps[c.id] || 999;
        const amt = state.res[c.id] || 0;
        return {
          id: c.id,
          name: DATA.getResName(c.id, isAq, cladeId),
          amount: Math.floor(amt * 10) / 10,
          cap,
          rate: Math.round((rates[c.id] || 0) * 100) / 100,
          recipe: c.recipe,
          canManualCraft: !(state.challenges && state.challenges.no_manual_craft) && amt < cap - 1e-6 && canAfford(state, c.recipe, false),
          breakdown: computed.breakdown[c.id] || []
        };
      });

    // 3. 可见岗位（含阶级归属，防卫兵种独立显示防卫/礁卫徽章，水栖/植物/真菌映射专属名称）
    const jobs = DATA.JOBS
      .filter(jb => isJobVisible(state, jb))
      .map(jb => {
        const cdef = DATA.CLASS_BY_ID && DATA.CLASS_BY_ID[jb.classId];
        let classLabel;
        if (jb.roleLabel || jb.oceanRoleLabel) {
          classLabel = isAq ? (jb.oceanRoleLabel || jb.roleLabel) : jb.roleLabel;
        } else {
          classLabel = cdef
            ? (isAq ? (cdef.oceanShortLabel || (cdef.oceanName || '').slice(0, 2)) : (cdef.shortLabel || (cdef.name || '').slice(0, 2)))
            : jb.classId;
        }
        return {
          id: jb.id,
          name: DATA.getJobName(jb.id, isAq, cladeId),
          classId: jb.classId,
          classLabel,
          workers: (state.jobs && state.jobs[jb.id]) || 0,
          cap: computed.popInfo.jobCaps[jb.id] || 0
        };
      });
    const assigned = jobs.reduce((a, x) => a + x.workers, 0);
    const surveyCrew = computed.surveyCrew || F.getSurveyCrewUsage(state);
    const unemployed = F.getUnemployedPop(state);

    // 4. 可见建筑（含演化标签、地形探明前置门控、当前实际成本与倒计时；未探明地形返回 eta = -3）
    const buildings = DATA.BUILDINGS
      .filter(bld => isBuildingVisible(state, bld))
      .map(bld => {
        const cost = F.getBuildingCost(state, bld.id, profile, computed.civic, computed.social);
        const ev = DATA.getBuildingEvolutionInfo(bld, t, isAq);
        const effScale = Math.max(1.12, bld.costScale + ev.creepDelta + profile.mods.costScaleDelta + PRESTIGE.getCreepDelta(state.prestige));
        const reqNode = bld.reqSurveyNode ? DATA.SURVEY_NODE_BY_ID[bld.reqSurveyNode] : null;
        const surveyMet = !bld.reqSurveyNode || (state.discoveredNodes || []).includes(bld.reqSurveyNode);
        const reqSurveyNodeName = reqNode ? (isAq ? reqNode.oceanName : reqNode.name) : null;
        return {
          id: bld.id,
          cat: bld.cat,
          zone: bld.zone,
          era: bld.era,
          name: DATA.getBuildingName(bld.id, t, isAq, cladeId),
          desc: DATA.getBuildingDesc(bld.id, isAq, cladeId),
          count: b[bld.id] || 0,
          evoLevel: ev.evoLevel,
          evoNotes: ev.notes,
          effScale: Math.round(effScale * 100) / 100,
          reqSurveyNode: bld.reqSurveyNode || null,
          reqSurveyNodeName,
          surveyMet,
          cost,
          affordable: surveyMet && canAfford(state, cost, false),
          eta: estimateEtaSeconds(state, cost, rates, caps, surveyMet)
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
          name: DATA.getTechName(tk.id, isAq, cladeId),
          eff: DATA.getTechEff(tk.id, isAq, cladeId),
          cost,
          affordable: canAfford(state, cost, false),
          eta: estimateEtaSeconds(state, cost, rates, caps, true),
          breakthroughPct: Math.round(disc * 100),
          canBreakthrough: !!cost.knowledge && specHave >= 1 && disc < 0.45
        };
      });
    const techsDone = DATA.TECHS
      .filter(tk => !!t[tk.id])
      .map(tk => ({ id: tk.id, era: tk.era, name: DATA.getTechName(tk.id, isAq, cladeId), domain: tk.domain }));

    // 6. 实证样本（含全水栖 oceanDesc 与明确 40 枚馆藏上限提示！）
    const specimensVisible = !!t.quarrying || !!t.clay_archive;
    const archivedSpecTotal = Object.values(state.archivedSpecimens || {}).reduce((a, v) => a + (v || 0), 0);
    const maxArchivedTotal = 40;
    const archiveCapReached = archivedSpecTotal >= maxArchivedTotal;
    const nextArchiveBonus = archiveCapReached ? 0 : (archivedSpecTotal < 16 ? 45 : 20);
    const specimens = specimensVisible ? DATA.SPECIMENS.map(sp => ({
      id: sp.id,
      name: sp.name,
      domainName: sp.domainName,
      desc: (isAq && sp.oceanDesc) ? sp.oceanDesc : sp.desc,
      amount: Math.floor((state.specimens && state.specimens[sp.id]) || 0),
      progress: Math.round((((state.specimens && state.specimens[sp.id]) || 0) % 1) * 100),
      ratePerMin: Math.round((computed.specimenRates[sp.id] || 0) * 60 * 100) / 100,
      archived: (state.archivedSpecimens && state.archivedSpecimens[sp.id]) || 0,
      archivedTotal: archivedSpecTotal,
      maxArchivedTotal,
      archiveCapReached,
      nextArchiveBonus,
      canArchive: !!t.clay_archive && !archiveCapReached && ((state.specimens && state.specimens[sp.id]) || 0) >= 1
    })) : [];

    // 7. 支柱 ① 地形探索与勘探（近郊 0 人直探 vs 远郊派真实人口探险 · Lv.0 待开发(0产出) → Lv.1 粗放高污 → Lv.2 精采减污 → Lv.3 绿色治污 · 支持直升两级）
    const surveyUnlocked = !!t.settlement || !!t.stone_tools || !!t.farming || !!t.quarrying;
    const discoveredSet = new Set(state.discoveredNodes || []);
    const activeSet = new Set(state.activeNodes || []);
    const mapUndiscovered = (n) => {
      const unlockBlds = (n.unlocksBuildings || []).map(bid => DATA.getBuildingName(bid, t, isAq, cladeId));
      const isNear = n.zoneType === 'near';
      const inTask = isNear
        ? !!(state.surveyNearTask && state.surveyNearTask.nodeId === n.id)
        : !!(state.surveyFarTask && state.surveyFarTask.nodeId === n.id);
      return {
        id: n.id,
        zoneType: n.zoneType,
        era: n.era,
        name: isAq ? n.oceanName : n.name,
        desc: (isAq && n.oceanDesc) ? n.oceanDesc : n.desc,
        exploreCrew: n.exploreCrew || 0,
        exploreSec: n.exploreSec || 12,
        crewReq: n.crewReq || 2,
        unlocksBuildingNames: unlockBlds,
        inTask,
        canStart: isNear
          ? !state.surveyNearTask
          : (!state.surveyFarTask && unemployed >= (n.exploreCrew || 2))
      };
    };
    const nearUndiscovered = DATA.SURVEY_NODES
      .filter(n => n.zoneType === 'near' && !discoveredSet.has(n.id) && (!n.unlockTech || t[n.unlockTech]))
      .map(mapUndiscovered);
    const farUndiscovered = DATA.SURVEY_NODES
      .filter(n => n.zoneType === 'far' && !discoveredSet.has(n.id) && (!n.unlockTech || t[n.unlockTech]))
      .map(mapUndiscovered);

    const buildTaskView = (task) => {
      if (!task) return null;
      const nd = DATA.SURVEY_NODE_BY_ID[task.nodeId];
      const total = Math.max(1, task.totalSec || 12);
      const elapsed = Math.min(total, task.elapsed || 0);
      return {
        nodeId: task.nodeId,
        nodeName: nd ? (isAq ? nd.oceanName : nd.name) : task.nodeId,
        crew: task.crew || 0,
        pct: Math.round((elapsed / total) * 100),
        remainingSec: Math.max(0, Math.ceil(total - elapsed))
      };
    };
    const nearTask = buildTaskView(state.surveyNearTask);
    const farTask = buildTaskView(state.surveyFarTask);

    const survey = {
      unlocked: surveyUnlocked,
      activeCount: (state.activeNodes || []).length,
      crewUsage: surveyCrew,
      unemployed,
      nearTask,
      farTask,
      nearUndiscovered,
      farUndiscovered,
      expeditionProgress: farTask ? farTask.pct : (nearTask ? nearTask.pct : 0),
      expeditionRunning: !!(nearTask || farTask),
      undiscoveredCount: nearUndiscovered.length + farUndiscovered.length,
      tradeSpecialtyBonusPct: (computed.surveyBonuses && computed.surveyBonuses.tradeSpecialtyBonusPct) || 0,
      nodes: DATA.SURVEY_NODES
        .filter(n => discoveredSet.has(n.id))
        .map(n => {
          const lv = F.clamp(Math.floor((state.nodeLevels && state.nodeLevels[n.id]) || 0), 0, 3);
          const isActive = activeSet.has(n.id) && lv >= 1;
          const nextLv = lv < 3 ? lv + 1 : null;
          const nextTechId = nextLv === 2 ? n.lv2Tech : (nextLv === 3 ? n.lv3Tech : null);
          const nextTechMet = !nextTechId || !!t[nextTechId];
          const nextCost = nextLv ? DATA.getSurveyUpgradeCost(n, lv, nextLv) : null;
          const curYields = lv === 0 ? {} : (lv === 3 ? n.lv3Yield : (lv === 2 ? n.lv2Yield : n.lv1Yield));
          const nextYields = nextLv === 1 ? n.lv1Yield : (nextLv === 2 ? n.lv2Yield : (nextLv === 3 ? n.lv3Yield : null));
          const curEcoImpact = lv === 0 ? {} : ((n.ecoImpact && n.ecoImpact[lv]) || {});
          const nextEcoImpact = nextLv ? ((n.ecoImpact && n.ecoImpact[nextLv]) || {}) : null;
          const curSpec = lv === 3 ? n.lv3Specimen : (lv === 2 ? n.lv2Specimen : null);

          const jumpLv = lv <= 1 ? lv + 2 : null;
          const jumpTechId = jumpLv === 2 ? n.lv2Tech : (jumpLv === 3 ? n.lv3Tech : null);
          const jumpTechMet = !!jumpLv && (!jumpTechId || !!t[jumpTechId]);
          const jumpCost = jumpLv ? DATA.getSurveyUpgradeCost(n, lv, jumpLv) : null;

          const lvLabel = lv === 0 ? 'Lv.0 已探明·待开发 (0产出)'
            : (lv === 1 ? 'Lv.1 粗放开采（高污）'
            : (lv === 2 ? 'Lv.2 精采减污工程' : 'Lv.3 绿色深井治污'));

          const unlockBlds = (n.unlocksBuildings || []).map(bid => DATA.getBuildingName(bid, t, isAq, cladeId));
          const wonderPr = n.wonderDiscountId ? DATA.PROJECT_BY_ID[n.wonderDiscountId] : null;
          const wonderDiscountName = wonderPr ? (isAq ? wonderPr.oceanName : wonderPr.name) : null;
          const gradeSummary = n.gradeBonus
            ? `${isAq ? n.gradeBonus.oceanLabel : n.gradeBonus.label} ${lv >= 3 ? '+' + n.gradeBonus.lv3Pct + '%' : (lv === 2 ? '+' + n.gradeBonus.lv2Pct + '%' : '待Lv.2激活(+' + n.gradeBonus.lv2Pct + '%/+' + n.gradeBonus.lv3Pct + '%)')}`
            : null;
          const tradeSpecialtySummary = n.tradeSpecialtyBonus
            ? `${isAq ? n.tradeSpecialtyBonus.oceanLabel : n.tradeSpecialtyBonus.label} ${isActive && lv >= 3 ? '+' + n.tradeSpecialtyBonus.lv3Pct + '%' : (isActive && lv === 2 ? '+' + n.tradeSpecialtyBonus.lv2Pct + '%' : '驻队Lv.2+生效(+' + n.tradeSpecialtyBonus.lv2Pct + '%/+' + n.tradeSpecialtyBonus.lv3Pct + '%)')}`
            : null;

          return {
            id: n.id,
            zoneType: n.zoneType,
            depth: n.depth,
            crewReq: n.crewReq || 2,
            name: isAq ? n.oceanName : n.name,
            desc: (isAq && n.oceanDesc) ? n.oceanDesc : n.desc,
            active: isActive,
            canActivate: !isActive && lv >= 1 && unemployed >= (n.crewReq || 2),
            level: lv,
            levelLabel: lvLabel,
            yields: curYields,
            ecoImpact: curEcoImpact,
            specimen: curSpec,
            unlocksBuildingNames: unlockBlds,
            gradeSummary,
            wonderDiscountName,
            wonderDiscountActive: !!wonderDiscountName && lv >= 2,
            tradeSpecialtySummary,
            tradeSpecialtyActive: !!tradeSpecialtySummary && isActive && lv >= 2,
            nextLevel: nextLv,
            nextTechId,
            nextTechName: nextTechId ? DATA.getTechName(nextTechId, isAq, cladeId) : null,
            nextTechMet,
            nextCost,
            nextYields,
            nextEcoImpact,
            upgradeAffordable: !!nextLv && nextTechMet && canAfford(state, nextCost, false),
            jumpLevel: jumpLv,
            jumpTechId,
            jumpTechName: jumpTechId ? DATA.getTechName(jumpTechId, isAq, cladeId) : null,
            jumpTechMet,
            jumpCost,
            jumpAffordable: !!jumpLv && jumpTechMet && canAfford(state, jumpCost, false)
          };
        })
    };

    // 8. 支柱 ② 固定/专属仓容 + 通用仓库 (m³) 滑条分配池
    const storagePool = {
      unlocked: !!t.settlement,
      totalBulkVol: computed.storagePool.totalBulkVol,
      usedVol: computed.storagePool.usedVol,
      allocatedVol: computed.storagePool.allocatedVol,
      dedicatedCaps: computed.storagePool.dedicatedCaps,
      generalCaps: computed.storagePool.generalCaps,
      allocWeights: computed.storagePool.allocWeights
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
            desc: (isAq && r.oceanDesc) ? r.oceanDesc : r.desc
          }))
      }));

    const ecology = computed.web.unlocked ? {
      unlocked: true,
      webIntegrity: computed.web.integrity,
      webSynergyPct: Math.round((computed.web.synergyMult - 1) * 100),
      webKnowPct: Math.round(((computed.web.knowMult || 1) - 1) * 100),
      webGoldPct: Math.round(((computed.web.goldMult || 1) - 1) * 100),
      webLinks: computed.web.links,
      wasteLoadVol: computed.web.wasteLoadVol,
      wasteOverflow: ['ash', 'slag', 'tar']
        .filter(wid => computed.web.wasteOverflow && computed.web.wasteOverflow[wid])
        .map(wid => DATA.getResName(wid, isAq, cladeId)),
      domains: DATA.ECO_DOMAINS.map(d => ({
        id: d.id,
        name: isAq ? d.oceanName : d.name,
        value: Math.round((state.eco && state.eco[d.id]) || 80),
        deltaPerMin: Math.round((computed.ecoDelta[d.id] || 0) * 60 * 10) / 10,
        zone: computed.ecoM.zones[d.id],
        greenDesc: (isAq && d.oceanGreenDesc) ? d.oceanGreenDesc : d.greenDesc,
        redDesc: (isAq && d.oceanRedDesc) ? d.oceanRedDesc : d.redDesc
      })),
      processSlots
    } : { unlocked: false };

    // 10. 支柱 ④ 实时市场、动态商帮契约 & 周边城邦实体派驻设施（驻外商馆 / 联合学社 / 快掠）
    const tradeUnlocked = !!t.barter_law;
    const corridorsUnlocked = !!t.river_port;
    const msDef = state.marketShift ? DATA.MARKET_SHIFT_BY_ID[state.marketShift.id] : null;
    const soldierCount = (state.jobs && state.jobs.soldier) || 0;
    const trade = tradeUnlocked ? {
      unlocked: true,
      corridorsUnlocked,
      noMarketBuy: !!(state.challenges && state.challenges.no_market_buy),
      marketShift: msDef ? {
        name: (isAq && msDef.oceanName) ? msDef.oceanName : msDef.name,
        res: msDef.res,
        resName: DATA.getResName(msDef.res, isAq, cladeId),
        priceMult: msDef.priceMult,
        ttl: Math.ceil(state.marketShift.ttl || 0)
      } : null,
      maxActiveContracts: computed.maxActiveContracts,
      availableContracts: (state.availableContracts || []).map(c => ({
        id: c.id,
        polityId: c.polityId,
        polityName: isAq ? DATA.POLITY_BY_ID[c.polityId].oceanName : DATA.POLITY_BY_ID[c.polityId].name,
        reqRes: c.reqRes,
        reqResName: DATA.getResName(c.reqRes, isAq, cladeId),
        reqAmt: c.reqAmt,
        rewardGold: c.rewardGold,
        rewardKnowledge: c.rewardKnowledge || 0,
        rewardBonusRes: c.rewardBonusRes,
        rewardBonusName: c.rewardBonusRes ? DATA.getResName(c.rewardBonusRes, isAq, cladeId) : null,
        rewardBonusAmt: c.rewardBonusAmt || 0,
        ttl: Math.ceil(c.ttl)
      })),
      activeContracts: (state.activeContracts || []).map(c => ({
        id: c.id,
        polityId: c.polityId,
        polityName: isAq ? DATA.POLITY_BY_ID[c.polityId].oceanName : DATA.POLITY_BY_ID[c.polityId].name,
        reqRes: c.reqRes,
        reqResName: DATA.getResName(c.reqRes, isAq, cladeId),
        reqAmt: c.reqAmt,
        haveAmt: Math.floor(state.res[c.reqRes] || 0),
        canDeliver: (state.res[c.reqRes] || 0) >= c.reqAmt,
        rewardGold: c.rewardGold,
        rewardKnowledge: c.rewardKnowledge || 0,
        rewardBonusRes: c.rewardBonusRes,
        rewardBonusName: c.rewardBonusRes ? DATA.getResName(c.rewardBonusRes, isAq, cladeId) : null,
        rewardBonusAmt: c.rewardBonusAmt || 0,
        ttl: Math.ceil(c.ttl)
      })),
      armyPower: computed.armyPower,
      soldierCount,
      polities: corridorsUnlocked ? DATA.POLITIES.map(p => {
        const ps = (state.polities && state.polities[p.id]) || { influence: 0, defense: p.baseDefense, outposts: { trade_hall: false, academy_hall: false }, unified: false, raidCd: 0 };
        const opMap = ps.outposts || {};
        const winRatio = computed.armyPower / Math.max(1, ps.defense);
        const estWinChance = Math.round(F.clamp(winRatio / (winRatio + 0.85), 0.05, 0.96) * 100);
        const outposts = DATA.POLITY_OUTPOSTS.map(odef => {
          const built = !!opMap[odef.id];
          const techMet = !odef.unlockTech || !!t[odef.unlockTech];
          const cost = DATA.getOutpostCost(p.id, odef.id);
          return {
            id: odef.id,
            name: isAq ? odef.oceanName : odef.name,
            desc: (isAq && odef.oceanDesc) ? odef.oceanDesc : odef.desc,
            built,
            techMet,
            reqTechName: odef.unlockTech ? DATA.getTechName(odef.unlockTech, isAq, cladeId) : null,
            cost,
            affordable: !built && techMet && canAfford(state, cost, false)
          };
        });
        const canUnify = !!t.corridor_hegemony && !ps.unified && ps.influence >= 100;
        const canBuyout = !canUnify && !!t.corridor_hegemony && !ps.unified && (state.res.gold || 0) >= p.unifyGold && ps.influence >= 50;
        const canRaid = !ps.unified && (ps.raidCd || 0) <= 0 && soldierCount >= 1;
        const unifyLockHint = (!ps.unified && ps.influence >= 100 && !t.corridor_hegemony)
          ? `影响力已满 100%，研发「${DATA.getTechName('corridor_hegemony', isAq, cladeId)}」后即可一统并入`
          : null;
        return {
          id: p.id,
          name: isAq ? p.oceanName : p.name,
          influence: Math.round(ps.influence * 10) / 10,
          defense: Math.round(ps.defense),
          outposts,
          unified: !!ps.unified,
          unifyGold: p.unifyGold,
          canUnify,
          canBuyout,
          canRaid,
          unifyLockHint,
          unifyBonusDesc: (isAq && p.oceanUnifyBonusDesc) ? p.oceanUnifyBonusDesc : p.unifyBonusDesc,
          raidCd: Math.ceil(ps.raidCd || 0),
          estWinChance
        };
      }) : []
    } : { unlocked: false };

    // 11. 支柱 ⑤ 三层制度与四大社会阶级（修复 0% 税率误显 15% 与政体水栖文案！）
    const governanceUnlocked = !!t.tribal_customs;
    const taxRateDisplay = (typeof state.taxRate === 'number' && Number.isFinite(state.taxRate)) ? state.taxRate : 15;
    const governance = governanceUnlocked ? {
      unlocked: true,
      classesUnlocked: computed.social.unlocked,
      petitionPressurePct: Math.round(state.petitionPressure || 0),
      taxUnlocked: !!t.coinage_bank,
      taxRate: taxRateDisplay,
      regimeId: state.regime || 'tribal_council',
      regimes: DATA.REGIMES
        .filter(r => !r.unlockTech || t[r.unlockTech])
        .map(r => ({
          id: r.id,
          name: isAq ? r.oceanName : r.name,
          desc: (isAq && r.oceanDesc) ? r.oceanDesc : r.desc,
          active: (state.regime || 'tribal_council') === r.id
        })),
      maxCharterSlots: computed.maxCharterSlots,
      equippedCharters: state.equippedCharters || [],
      charters: DATA.CHARTERS
        .filter(ch => !ch.unlockTech || t[ch.unlockTech])
        .map(ch => ({
          id: ch.id,
          domain: ch.domain,
          name: (isAq && ch.oceanName) ? ch.oceanName : ch.name,
          desc: (isAq && ch.oceanDesc) ? ch.oceanDesc : ch.desc,
          equipped: (state.equippedCharters || []).includes(ch.id)
        })),
      activeResonances: computed.civic.resonances.map(r => ({
        id: r.id,
        name: r.name,
        desc: (isAq && r.oceanDesc) ? r.oceanDesc : r.desc
      })),
      resonanceHints: DATA.CHARTER_RESONANCES
        .filter(resDef => resDef.pair.some(cid => {
          const cd = DATA.CHARTER_BY_ID[cid];
          return cd && (!cd.unlockTech || t[cd.unlockTech]);
        }))
        .map(resDef => {
          const active = computed.civic.resonances.some(ar => ar.id === resDef.id);
          const pairLabels = resDef.pair.map(cid => {
            const cd = DATA.CHARTER_BY_ID[cid];
            const unlocked = cd && (!cd.unlockTech || t[cd.unlockTech]);
            return unlocked ? ((isAq && cd.oceanName) ? cd.oceanName : cd.name) : '???（待解锁法典）';
          });
          return {
            id: resDef.id,
            name: resDef.name,
            desc: (isAq && resDef.oceanDesc) ? resDef.oceanDesc : resDef.desc,
            active,
            pairLabels
          };
        }),
      decrees: DATA.DECREES
        .filter(d => !d.unlockTech || t[d.unlockTech])
        .map(d => ({
          id: d.id,
          name: (isAq && d.oceanName) ? d.oceanName : d.name,
          desc: (isAq && d.oceanDesc) ? d.oceanDesc : d.desc,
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
        const wonderDiscountPct = Math.round(((computed.surveyBonuses && computed.surveyBonuses.wonderDiscounts && computed.surveyBonuses.wonderDiscounts[p.id]) || 0) * 100);
        return {
          id: p.id,
          kind: p.kind,
          name: isAq ? p.oceanName : p.name,
          desc: (isAq && p.oceanDesc) ? p.oceanDesc : p.desc,
          rank: ps.rank,
          maxRank: p.maxRank,
          pct: ps.pct,
          maxed,
          rankBonusDesc: (isAq && p.oceanRankBonusDesc) ? p.oceanRankBonusDesc : p.rankBonusDesc,
          wonderDiscountPct,
          cost1, affordable1: !maxed && canAfford(state, cost1, false),
          cost10, affordable10: !maxed && canAfford(state, cost10, false),
          cost25, affordable25: !maxed && canAfford(state, cost25, false)
        };
      });

    // 13. 星火重置与 CRISPR（仅解锁 spark_ignition 或已有余烬/重置记录时可见）
    const prestigeVisible = !!t.spark_ignition || (state.prestige && (state.prestige.resets > 0 || state.prestige.embers > 0));
    const resetPreview = prestigeVisible ? PRESTIGE.estimateResetReward(state, 'T1_CRITICAL') : null;
    const eraMeta = DATA.ERAS[state.era];
    const challenges = DATA.CHALLENGE_MODS.map(cm => ({
      id: cm.id,
      name: cm.name,
      desc: cm.desc,
      active: !!(state.challenges && state.challenges[cm.id]),
      run1Starless: cm.id === 'no_ember_prod' && !(state.prestige && state.prestige.resets > 0)
    }));

    return {
      schemaVersion: SCHEMA_VERSION,
      era: state.era,
      eraName: eraMeta ? (isAq ? eraMeta.oceanName : eraMeta.name) : ('Era ' + state.era),
      simTime: Math.floor(state.simTime),
      civTime: Math.floor(state.civTime || 0),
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
        cladeRuleId: cladeId,
        cladeName: isAq ? profile.cladeRule.oceanName : profile.cladeRule.name,
        effects: profile.activeEffectsList
      },
      pop: state.pop || 0,
      popCap: computed.popInfo.popCap,
      unemployed,
      surveyCrew,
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
      canToggleChallenges: false,
      challenges,
      challengeStars: PRESTIGE.countChallengeStars(state.challenges, state.prestige),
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
    estimateEtaSeconds,
    computeVisualSnapshot,
    computeUISnapshot
  };
});
