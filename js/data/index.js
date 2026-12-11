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
