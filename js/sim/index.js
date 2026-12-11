// 星火 Sim Core V2 · 统一对外模块入口（支持 Node.js require 与浏览器 window.STARFIRE_V2）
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
    root.STARFIRE_V2 = root.STARFIRE_V2 || {};
    const v2 = root.STARFIRE_V2;
    v2.sim = factory(v2.data, v2.prestige, v2.formulas, v2.visibility, v2.engine);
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
