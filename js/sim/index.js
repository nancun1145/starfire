// 星火 Sim Core V3 · 统一对外模块入口（支持 Node.js require 与浏览器 window.STARFIRE_V3）
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(
      require('../data/index'),
      require('./prestige'),
      require('./formulas'),
      require('./visibility'),
      require('./engine')
    );
  } else {
    root.STARFIRE_V3 = root.STARFIRE_V3 || {};
    const v3 = root.STARFIRE_V3;
    v3.sim = factory(v3.data, v3.prestige, v3.formulas, v3.visibility, v3.engine);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (data, prestige, formulas, visibility, engine) {
  'use strict';

  return {
    data,
    prestige,
    formulas,
    visibility,
    StarfireSimEngine: engine.StarfireSimEngine,
    createFreshState: engine.createFreshState,
    createEngine: (opts) => new engine.StarfireSimEngine(opts)
  };
});
