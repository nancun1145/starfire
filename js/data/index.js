// 星火 Sim Core V2 · 数据总入口与 Era 4+ 扩展注册槽位
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(
      require('./species'),
      require('./resources'),
      require('./buildings'),
      require('./techs'),
      require('./mechanics')
    );
  } else {
    root.STARFIRE_V2 = root.STARFIRE_V2 || {};
    const v2 = root.STARFIRE_V2;
    v2.data = factory(v2.species, v2.resources, v2.buildings, v2.techs, v2.mechanics);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (species, resources, buildings, techs, mechanics) {
  'use strict';

  const registeredExtensions = [];

  // 预留 Era 4–7 动态扩展接口（新资源/建筑/科技/奇观/时代可通过此入口零侵入注入）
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
