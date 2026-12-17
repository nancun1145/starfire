// 星火 Sim Core V3 · 数据总入口与 Era 4+ 扩展注册槽位
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(
      require('./evolution'),
      require('./species'),
      require('./resources'),
      require('./buildings'),
      require('./techs'),
      require('./mechanics')
    );
  } else {
    root.STARFIRE_V3 = root.STARFIRE_V3 || {};
    const v3 = root.STARFIRE_V3;
    v3.data = factory(v3.evolution, v3.species, v3.resources, v3.buildings, v3.techs, v3.mechanics);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (evolution, species, resources, buildings, techs, mechanics) {
  'use strict';

  const registeredExtensions = [];

  function registerEraExtension(ext) {
    if (!ext || typeof ext !== 'object' || !ext.eraId) {
      throw new Error('Invalid era extension: missing eraId');
    }
    registeredExtensions.push(ext);
    if (ext.eraMeta) {
      resources.ERAS[ext.eraId] = Object.assign({ id: ext.eraId, implemented: true }, ext.eraMeta);
    }
    if (Array.isArray(ext.baseResources)) {
      for (const r of ext.baseResources) {
        if (!resources.BASE_RES_BY_ID[r.id]) {
          resources.BASE_RESOURCES.push(r);
          resources.BASE_RES_BY_ID[r.id] = r;
        }
      }
    }
    if (Array.isArray(ext.craftResources)) {
      for (const c of ext.craftResources) {
        if (!resources.CRAFT_RES_BY_ID[c.id]) {
          resources.CRAFT_RESOURCES.push(c);
          resources.CRAFT_RES_BY_ID[c.id] = c;
        }
      }
    }
    if (Array.isArray(ext.buildings)) {
      for (const b of ext.buildings) {
        if (!buildings.BUILDING_BY_ID[b.id]) {
          buildings.BUILDINGS.push(b);
          buildings.BUILDING_BY_ID[b.id] = b;
        }
      }
    }
    if (Array.isArray(ext.techs)) {
      for (const t of ext.techs) {
        if (!techs.TECH_BY_ID[t.id]) {
          techs.TECHS.push(t);
          techs.TECH_BY_ID[t.id] = t;
        }
      }
    }
    if (Array.isArray(ext.jobs)) {
      for (const j of ext.jobs) {
        if (!resources.JOB_BY_ID[j.id]) {
          resources.JOBS.push(j);
          resources.JOB_BY_ID[j.id] = j;
        }
      }
    }
    if (Array.isArray(ext.zones)) {
      for (const z of ext.zones) {
        if (!resources.ZONE_BY_ID[z.id]) {
          resources.ZONES.push(z);
          resources.ZONE_BY_ID[z.id] = z;
        }
      }
    }
    if (Array.isArray(ext.surveyNodes)) {
      for (const n of ext.surveyNodes) {
        if (!mechanics.SURVEY_NODE_BY_ID[n.id]) {
          mechanics.SURVEY_NODES.push(n);
          mechanics.SURVEY_NODE_BY_ID[n.id] = n;
        }
      }
    }
    if (Array.isArray(ext.processSlots)) {
      for (const ps of ext.processSlots) {
        if (!mechanics.PROCESS_SLOT_BY_ID[ps.id]) {
          mechanics.PROCESS_SLOTS.push(ps);
          mechanics.PROCESS_SLOT_BY_ID[ps.id] = ps;
        }
      }
    }
    if (Array.isArray(ext.stagedProjects)) {
      for (const sp of ext.stagedProjects) {
        if (!mechanics.PROJECT_BY_ID[sp.id]) {
          mechanics.STAGED_PROJECTS.push(sp);
          mechanics.PROJECT_BY_ID[sp.id] = sp;
        }
      }
    }
    if (Array.isArray(ext.polities)) {
      for (const po of ext.polities) {
        if (!mechanics.POLITY_BY_ID[po.id]) {
          mechanics.POLITIES.push(po);
          mechanics.POLITY_BY_ID[po.id] = po;
        }
      }
    }
    if (Array.isArray(ext.regimes)) {
      for (const rg of ext.regimes) {
        if (!mechanics.REGIME_BY_ID[rg.id]) {
          mechanics.REGIMES.push(rg);
          mechanics.REGIME_BY_ID[rg.id] = rg;
        }
      }
    }
    if (Array.isArray(ext.charters)) {
      for (const ch of ext.charters) {
        if (!mechanics.CHARTER_BY_ID[ch.id]) {
          mechanics.CHARTERS.push(ch);
          mechanics.CHARTER_BY_ID[ch.id] = ch;
        }
      }
    }
    if (Array.isArray(ext.decrees)) {
      for (const dc of ext.decrees) {
        if (!mechanics.DECREE_BY_ID[dc.id]) {
          mechanics.DECREES.push(dc);
          mechanics.DECREE_BY_ID[dc.id] = dc;
        }
      }
    }
    if (ext.prestigeTiers && typeof ext.prestigeTiers === 'object') {
      for (const [k, tier] of Object.entries(ext.prestigeTiers)) {
        mechanics.PRESTIGE_TIERS[k] = Object.assign({ id: k }, mechanics.PRESTIGE_TIERS[k] || {}, tier);
      }
    }
    return true;
  }

  return Object.assign(
    {},
    evolution,
    species,
    resources,
    buildings,
    techs,
    mechanics,
    {
      registerEraExtension,
      getRegisteredExtensions: () => registeredExtensions.slice()
    }
  );
});
