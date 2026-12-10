// 星火 · 五层统一 2.5D 像素世界总控门面（PixiJS WebGL2 + Legacy 6城区无缝桥接）
// 必须在 civ_scene.js 与 layer0..layer4 之后、civ_engine.js 之前加载。
// 保留 window.STARFIRE_LEGACY_CIV_SCENE，并向 window.STARFIRE_WORLD 与 window.STARFIRE_CIV_SCENE
// 同时暴露全部 15 项向后兼容接口 + 6 项四层导航/摄像机扩展接口。
(function () {
  'use strict';

  const LEGACY = window.STARFIRE_CIV_SCENE || null;
  if (LEGACY) {
    window.STARFIRE_LEGACY_CIV_SCENE = LEGACY;
  }

  const LAYER_ORDER = ['planet', 'continent', 'capital', 'district', 'interior'];
  const LAYER_LABELS = {
    planet:    { land: '全球轨道', ocean: '母星轨道' },
    continent: { land: '大陆疆域', ocean: '深海海盆' },
    capital:   { land: '主城全景', ocean: '主礁全景' },
    district:  { land: '功能城区', ocean: '功能礁区' },
    interior:  { land: '建筑室内', ocean: '舱室内部' }
  };

  const INTERIOR_LABELS = {
    forge:   { land: '冶炼车间', ocean: '热液熔铸室', parentDistrict: 'industry' },
    academy: { land: '学院大厅', ocean: '深海博物厅', parentDistrict: 'academy' },
    harbor:  { land: '商栈港务厅', ocean: '洋流贸易总署', parentDistrict: 'river' },
    hall:    { land: '议事大殿', ocean: '潮汐议厅', parentDistrict: 'center' }
  };

  const CORE_DISTRICTS = new Set(['center', 'industry', 'farm', 'quarry', 'river', 'academy']);

  // =========================================================================
  // Unified Data-Driven Style E Scene Registry (Task 3: Plug-and-Play Slots)
  // Keyed by (layer -> eraKey -> habitat -> subId|'default').
  // Active today: Bronze Land (era2/land) L2 capital + 5 active L3 districts.
  // Pre-reserved slots (enabled: false): L1 continent impasto map, L4 dark
  // interiors, Era 1/3 land, and all deep-sea ocean (habitat: 'ocean') eras.
  // =========================================================================
  function makeReservedEraSlots(eraKey, habitat, prefix) {
    return {
      continent: {
        default: {
          enabled: false,
          sceneDir: null,
          plannedDir: './assets/scenes_e/' + prefix + '_' + habitat + '_l1_continent',
          habitat: habitat,
          mode: 'l1',
          label: eraKey + ' · ' + (habitat === 'ocean' ? '深海海盆舆图 (预留)' : '厚涂战略舆图 (预留)')
        }
      },
      capital: {
        default: {
          enabled: false,
          sceneDir: null,
          plannedDir: './assets/scenes_e/' + prefix + '_' + habitat,
          habitat: habitat,
          mode: 'l2',
          label: eraKey + ' · ' + (habitat === 'ocean' ? '主礁全景 (预留)' : '主城全景 (预留)')
        }
      },
      district: {
        center:   { enabled: false, sceneDir: null, plannedDir: './assets/scenes_e/' + prefix + '_' + habitat + '_l3_center',   habitat: habitat, mode: 'l3' },
        farm:     { enabled: false, sceneDir: null, plannedDir: './assets/scenes_e/' + prefix + '_' + habitat + '_l3_farm',     habitat: habitat, mode: 'l3' },
        industry: { enabled: false, sceneDir: null, plannedDir: './assets/scenes_e/' + prefix + '_' + habitat + '_l3_industry', habitat: habitat, mode: 'l3' },
        quarry:   { enabled: false, sceneDir: null, plannedDir: './assets/scenes_e/' + prefix + '_' + habitat + '_l3_quarry',   habitat: habitat, mode: 'l3' },
        river:    { enabled: false, sceneDir: null, plannedDir: './assets/scenes_e/' + prefix + '_' + habitat + '_l3_river',    habitat: habitat, mode: 'l3' },
        academy:  { enabled: false, sceneDir: null, plannedDir: './assets/scenes_e/' + prefix + '_' + habitat + '_l3_academy',  habitat: habitat, mode: 'l3' }
      },
      interior: {
        hall:    { enabled: false, sceneDir: null, plannedDir: './assets/scenes_e/' + prefix + '_' + habitat + '_l4_hall',    habitat: habitat, mode: 'l4' },
        forge:   { enabled: false, sceneDir: null, plannedDir: './assets/scenes_e/' + prefix + '_' + habitat + '_l4_forge',   habitat: habitat, mode: 'l4' },
        academy: { enabled: false, sceneDir: null, plannedDir: './assets/scenes_e/' + prefix + '_' + habitat + '_l4_academy', habitat: habitat, mode: 'l4' },
        harbor:  { enabled: false, sceneDir: null, plannedDir: './assets/scenes_e/' + prefix + '_' + habitat + '_l4_harbor',  habitat: habitat, mode: 'l4' }
      }
    };
  }

  const _resEra1Land  = makeReservedEraSlots('era1', 'land',  'stone');
  const _resEra1Ocean = makeReservedEraSlots('era1', 'ocean', 'stone');
  const _resEra2Land  = makeReservedEraSlots('era2', 'land',  'bronze');
  const _resEra2Ocean = makeReservedEraSlots('era2', 'ocean', 'bronze');
  const _resEra3Land  = makeReservedEraSlots('era3', 'land',  'iron');
  const _resEra3Ocean = makeReservedEraSlots('era3', 'ocean', 'iron');

  // Enable live Bronze Age Land (era2 / land) L2 + 5 L3 scenes
  _resEra2Land.capital.default = {
    enabled: true,
    sceneDir: './assets/scenes_e/bronze_land',
    habitat: 'land',
    mode: 'l2',
    label: '青铜主城全景'
  };
  _resEra2Land.district.center = {
    enabled: true,
    sceneDir: './assets/scenes_e/bronze_land_l3_center',
    habitat: 'land',
    mode: 'l3',
    focusUV: [0.505, 0.255],
    label: '城邦王庭 · 近景神殿'
  };
  _resEra2Land.district.farm = {
    enabled: true,
    sceneDir: './assets/scenes_e/bronze_land_l3_farm',
    habitat: 'land',
    mode: 'l3',
    focusUV: [0.615, 0.46],
    label: '灌溉良田 · 近景麦田'
  };
  _resEra2Land.district.industry = {
    enabled: true,
    sceneDir: './assets/scenes_e/bronze_land_l3_industry',
    habitat: 'land',
    mode: 'l3',
    focusUV: [0.255, 0.525],
    label: '青铜铸坊 · 近景工坊'
  };
  _resEra2Land.district.quarry = {
    enabled: true,
    sceneDir: './assets/scenes_e/bronze_land_l3_quarry',
    habitat: 'land',
    mode: 'l3',
    focusUV: [0.13, 0.275],
    label: '铜锡矿堡 · 近景矿崖'
  };
  _resEra2Land.district.river = {
    enabled: true,
    sceneDir: './assets/scenes_e/bronze_land_l3_river',
    habitat: 'land',
    mode: 'l3',
    focusUV: [0.56, 0.735],
    label: '河港商栈 · 近景码头'
  };
  _resEra2Land.district.academy.note = '青铜时代未开放学院，自动安全回退原渲染器';

  const STYLE_E_REGISTRY = {
    continent: {
      era1: { land: _resEra1Land.continent, ocean: _resEra1Ocean.continent },
      era2: { land: _resEra2Land.continent, ocean: _resEra2Ocean.continent },
      era3: { land: _resEra3Land.continent, ocean: _resEra3Ocean.continent }
    },
    capital: {
      era1: { land: _resEra1Land.capital, ocean: _resEra1Ocean.capital },
      era2: { land: _resEra2Land.capital, ocean: _resEra2Ocean.capital },
      era3: { land: _resEra3Land.capital, ocean: _resEra3Ocean.capital }
    },
    district: {
      era1: { land: _resEra1Land.district, ocean: _resEra1Ocean.district },
      era2: { land: _resEra2Land.district, ocean: _resEra2Ocean.district },
      era3: { land: _resEra3Land.district, ocean: _resEra3Ocean.district }
    },
    interior: {
      era1: { land: _resEra1Land.interior, ocean: _resEra1Ocean.interior },
      era2: { land: _resEra2Land.interior, ocean: _resEra2Ocean.interior },
      era3: { land: _resEra3Land.interior, ocean: _resEra3Ocean.interior }
    }
  };

  // Real gameplay building/wonder -> Style E L2 zone unlock map (WYSIWYG · 0 spoiler)
  const STYLE_E_ZONE_ORDER = ['quarry', 'farm', 'center', 'industry', 'river', 'wonder_bronze'];
  const STYLE_E_BUILDING_TRIGGERS = {
    center:   ['housing', 'mansion', 'market', 'treasury_bank', 'sun_temple'],
    farm:     ['farm', 'granary', 'pasture', 'irrigation'],
    industry: ['lumber_camp', 'workshop', 'smelter', 'weaver'],
    quarry:   ['quarry_pit', 'metal_mine'],
    river:    ['hunting_camp', 'harbor_wharf', 'fortress']
  };

  let core = null;
  let callbacks = {};
  let activeLayerId = 'capital';
  let activeSubId = null;
  let activeLayerMod = null;
  let mountedContainer = null;

  let lastDistrictSubId = 'center';
  let lastDistrictBeforeInterior = 'center';
  let lastInteriorSubId = 'hall';

  let lastState = null;
  let lastView = null;
  let lastProfile = null;
  let lastRenderedEra = 0;
  let lastRenderedOrigin = '';
  let wasDoorwayHover = false;
  let layerSwapToken = 0;

  // Radial Era Dissolve GPU feedback on active layer
  let eraDissolveFilter = null;
  let eraDissolveProg = 1.0;
  let eraDissolveActive = false;

  // Style E Painterly Zone Engine runtime host state
  let styleEActive = false;
  let styleEMode = null; // 'l2' | 'l3' | null
  let styleECurrentEntry = null;
  let styleEHostEl = null;
  let styleEL2HostEl = null;
  let styleEL3HostEl = null;
  let styleEL2Engine = null;
  let styleEL2InitPromise = null;
  let styleEL2SceneDir = null;
  let styleEL2Habitat = 'land';
  let styleEL2Token = 0;
  let styleEL3Engine = null;
  let styleEL3InitPromise = null;
  let styleEL3ZoneId = null;
  let styleEL3SceneDir = null;
  let styleEL3Token = 0;
  let styleETransitionTimer = null;
  let styleETransitionToken = 0;
  let styleENeedsInstantSync = true;
  let styleELastZoneState = null;
  let styleEHourOverride = null;
  let styleEL3ActorsEnabled = (function () {
    try {
      const sp = new URLSearchParams(window.location.search);
      return sp.get('actors') === '1' || sp.get('actors') === 'true';
    } catch (_) { return false; }
  })();

  function detectIsOcean(state, profile) {
    if (profile && (profile.isAquatic || profile.isOcean)) return true;
    if (state && state.origin && state.origin.habitat === 'ocean') return true;
    if (state && state.isOcean) return true;
    return false;
  }

  function resolveStyleEEntry(layerId, era, isOcean, subId) {
    if (typeof window === 'undefined' || typeof window.StarfirePainterlyZoneEngine !== 'function') {
      return null;
    }
    const eraNum = Number(era) || 1;
    const eraKey = 'era' + eraNum;
    const habKey = isOcean ? 'ocean' : 'land';
    const layerSlot = STYLE_E_REGISTRY[layerId];
    if (!layerSlot || !layerSlot[eraKey] || !layerSlot[eraKey][habKey]) return null;
    const group = layerSlot[eraKey][habKey];
    const entry = (layerId === 'district' || layerId === 'interior')
      ? (subId ? group[subId] : null)
      : group.default;
    if (!entry || entry.enabled !== true || !entry.sceneDir) return null;
    return entry;
  }

  function computeStyleEZoneState(state) {
    const b = (state && state.buildings && typeof state.buildings === 'object') ? state.buildings : {};
    const w = (state && state.wonders && typeof state.wonders === 'object') ? state.wonders : {};
    const hasAny = function (keys) {
      for (let i = 0; i < keys.length; i++) {
        if ((Number(b[keys[i]]) || 0) >= 1) return true;
      }
      return false;
    };
    const center   = hasAny(STYLE_E_BUILDING_TRIGGERS.center);
    const farm     = hasAny(STYLE_E_BUILDING_TRIGGERS.farm);
    const industry = hasAny(STYLE_E_BUILDING_TRIGGERS.industry);
    const quarry   = hasAny(STYLE_E_BUILDING_TRIGGERS.quarry);
    const river    = hasAny(STYLE_E_BUILDING_TRIGGERS.river);
    const wonder_bronze = center && ((Number(w.bronze) || 0) >= 4);
    return {
      center: center,
      farm: farm,
      industry: industry,
      quarry: quarry,
      river: river,
      wonder_bronze: wonder_bronze
    };
  }

  function computeStyleEHour(state) {
    if (typeof styleEHourOverride === 'number' && isFinite(styleEHourOverride)) {
      return ((styleEHourOverride % 24) + 24) % 24;
    }
    if (state && typeof state.dayHour === 'number' && isFinite(state.dayHour)) {
      return ((state.dayHour % 24) + 24) % 24;
    }
    const sp = (state && typeof state.seasonProgress === 'number' && isFinite(state.seasonProgress))
      ? state.seasonProgress
      : 0.15;
    const frac = ((sp % 1) + 1) % 1;
    // Continuous 24h cycle synced to game seasonProgress (0.00=06:00 dawn, 0.15=09:36 morning, 0.49=17:46 dusk, 0.69=22:34 night)
    return (6.0 + frac * 24.0) % 24.0;
  }

  function getLayerRegistry() {
    return window.STARFIRE_WORLD_LAYERS || {};
  }

  function getLayerModule(layerId) {
    const reg = getLayerRegistry();
    return reg[layerId] || null;
  }

  function getZoneDataApi() {
    return window.STARFIRE_CIV_DATA || null;
  }

  function isOceanDistrictUnlocked(state) {
    if (!state) return false;
    if (state.unified === true) return true;
    const era = typeof state.era === 'number' ? state.era : 1;
    if (era >= 2) return true;
    const techs = state.techs || {};
    const buildings = state.buildings || {};
    return !!(
      techs.sailing || techs.navigation || techs.harbor ||
      techs.river_wharf || techs.merchant_fleet || techs.grand_harbor_tech ||
      techs.bronze_casting || techs.bronze_smelting || techs.dawn_of_bronze ||
      (buildings.harbor_wharf || 0) > 0
    );
  }

  function isDistrictUnlocked(zid, state) {
    if (zid === 'ocean') return isOceanDistrictUnlocked(state);
    // In active Style E Bronze Land, any district whose real buildings are constructed is enterable
    if (state && state.era === 2 && !detectIsOcean(state, lastProfile) && STYLE_E_BUILDING_TRIGGERS[zid]) {
      if (computeStyleEZoneState(state)[zid]) return true;
    }
    const DATA = getZoneDataApi();
    if (DATA && typeof DATA.isZoneUnlocked === 'function') {
      return DATA.isZoneUnlocked(zid, state);
    }
    return true;
  }

  function isInteriorBuilt(roomId, state) {
    if (roomId === 'hall') return true;
    if (!state || !state.buildings || typeof state.buildings !== 'object') return false;
    const b = state.buildings;
    if (roomId === 'forge') {
      return (b.smelter || 0) > 0 || (b.workshop || 0) > 0 || (b.glass_foundry || 0) > 0 || (b.steam_boiler || 0) > 0;
    }
    if (roomId === 'academy') {
      return (b.library || 0) > 0 || (b.observatory || 0) > 0 || (b.printing_hall || 0) > 0;
    }
    if (roomId === 'harbor') {
      return (b.harbor_wharf || 0) > 0 || (b.market || 0) > 0 || (b.treasury_bank || 0) > 0;
    }
    return false;
  }

  function getBuiltInteriors(state) {
    return ['hall', 'forge', 'academy', 'harbor'].filter(function (id) {
      return isInteriorBuilt(id, state);
    });
  }

  function getDistrictLabel(zid, state, profile) {
    const isOcean = detectIsOcean(state, profile);
    if (zid === 'ocean') return isOcean ? '深海洋流总道' : '远洋航道';
    const DATA = getZoneDataApi();
    if (DATA && typeof DATA.getZoneDisplayName === 'function') {
      return DATA.getZoneDisplayName(zid, state, profile);
    }
    return zid || '城区';
  }

  function getInteriorLabel(roomId, isOcean) {
    const entry = INTERIOR_LABELS[roomId] || INTERIOR_LABELS.hall;
    return isOcean ? entry.ocean : entry.land;
  }

  function getParentDistrictForInterior(roomId, state) {
    if (lastDistrictBeforeInterior) {
      if (roomId === 'harbor' && ((lastDistrictBeforeInterior === 'ocean' && isOceanDistrictUnlocked(state)) || (lastDistrictBeforeInterior === 'river' && isDistrictUnlocked('river', state)))) {
        return lastDistrictBeforeInterior;
      }
      if (roomId === 'academy' && ((lastDistrictBeforeInterior === 'academy' && isDistrictUnlocked('academy', state)) || lastDistrictBeforeInterior === 'center')) {
        return lastDistrictBeforeInterior;
      }
    }
    const entry = INTERIOR_LABELS[roomId] || INTERIOR_LABELS.hall;
    if (entry.parentDistrict === 'academy' && !isDistrictUnlocked('academy', state)) {
      return 'center';
    }
    if (!isDistrictUnlocked(entry.parentDistrict, state)) {
      return 'center';
    }
    return entry.parentDistrict;
  }

  function buildBreadcrumb() {
    const isOcean = detectIsOcean(lastState, lastProfile);
    const items = [];
    const idx = LAYER_ORDER.indexOf(activeLayerId);

    if (idx === 0) {
      items.push({ layer: 'planet', subId: null, label: isOcean ? '母星轨道' : '全球轨道' });
      return items;
    }

    items.push({ layer: 'continent', subId: null, label: isOcean ? '深海海盆' : '大陆疆域' });
    if (idx >= 2 && !(activeLayerId === 'district' && activeSubId === 'ocean')) {
      items.push({ layer: 'capital', subId: null, label: isOcean ? '主礁全景' : '主城全景' });
    }
    if (idx >= 3) {
      const distId = activeLayerId === 'district'
        ? (activeSubId || 'center')
        : getParentDistrictForInterior(activeSubId || 'hall', lastState);
      items.push({ layer: 'district', subId: distId, label: getDistrictLabel(distId, lastState, lastProfile) });
    }
    if (idx >= 4) {
      const rId = activeSubId || 'hall';
      items.push({ layer: 'interior', subId: rId, label: getInteriorLabel(rId, isOcean) });
    }
    return items;
  }

  // =========================================================================
  // Style E Painterly Zone Engine Host Controller (L2 Capital + L3 District)
  // =========================================================================
  function ensureStyleEDom() {
    if (typeof document === 'undefined') return false;
    if (!styleEHostEl) styleEHostEl = document.getElementById('styleEStageHost');
    if (!styleEL2HostEl) styleEL2HostEl = document.getElementById('styleEL2Host');
    if (!styleEL3HostEl) styleEL3HostEl = document.getElementById('styleEL3Host');
    if (!styleEHostEl) {
      const bio = document.getElementById('bioStage');
      if (!bio) return false;
      styleEHostEl = document.createElement('div');
      styleEHostEl.id = 'styleEStageHost';
      styleEHostEl.className = 'sf-style-e-host';
      styleEL2HostEl = document.createElement('div');
      styleEL2HostEl.id = 'styleEL2Host';
      styleEL2HostEl.className = 'sf-style-e-layer sf-style-e-l2';
      styleEL3HostEl = document.createElement('div');
      styleEL3HostEl.id = 'styleEL3Host';
      styleEL3HostEl.className = 'sf-style-e-layer sf-style-e-l3';
      styleEHostEl.appendChild(styleEL2HostEl);
      styleEHostEl.appendChild(styleEL3HostEl);
      const canvasEl = document.getElementById('pixelStageCanvas');
      if (canvasEl && canvasEl.nextSibling) {
        bio.insertBefore(styleEHostEl, canvasEl.nextSibling);
      } else {
        bio.appendChild(styleEHostEl);
      }
    }
    return !!(styleEHostEl && styleEL2HostEl && styleEL3HostEl);
  }

  function getActiveStyleEEngine() {
    if (!styleEActive) return null;
    if (styleEMode === 'l3' && styleEL3Engine && !styleEL3Engine._destroyed) return styleEL3Engine;
    if (styleEL2Engine && !styleEL2Engine._destroyed) return styleEL2Engine;
    return null;
  }

  function clearStyleETransitionTimer() {
    if (styleETransitionTimer) {
      clearTimeout(styleETransitionTimer);
      styleETransitionTimer = null;
    }
    styleETransitionToken++;
  }

  function destroyStyleEL3Engine() {
    styleEL3Token++;
    styleEL3InitPromise = null;
    styleEL3ZoneId = null;
    styleEL3SceneDir = null;
    if (styleEL3Engine) {
      try { styleEL3Engine.destroy(); } catch (_) { /* ignore */ }
      styleEL3Engine = null;
    }
    if (styleEL3HostEl) {
      styleEL3HostEl.classList.remove('active');
      styleEL3HostEl.innerHTML = '';
    }
  }

  function destroyStyleEL2Engine() {
    styleEL2Token++;
    styleEL2InitPromise = null;
    styleEL2SceneDir = null;
    styleELastZoneState = null;
    styleENeedsInstantSync = true;
    if (styleEL2Engine) {
      try { styleEL2Engine.destroy(); } catch (_) { /* ignore */ }
      styleEL2Engine = null;
    }
    if (styleEL2HostEl) {
      styleEL2HostEl.classList.remove('zoomed-to-l3');
      styleEL2HostEl.innerHTML = '';
    }
  }

  function syncStyleEDomClasses(active) {
    if (typeof document === 'undefined') return;
    if (document.body) {
      document.body.classList.toggle('sf-style-e-active', !!active);
    }
    const wrap = document.getElementById('stageWrap');
    if (wrap) {
      wrap.classList.toggle('is-style-e', !!active);
    }
    const pxCanvas = document.getElementById('pixelStageCanvas');
    if (pxCanvas) {
      pxCanvas.style.visibility = active ? 'hidden' : '';
    }
    if (styleEHostEl) {
      styleEHostEl.classList.toggle('is-active', !!active);
      styleEHostEl.setAttribute('aria-hidden', active ? 'false' : 'true');
    }
  }

  function deactivateStyleE(opts) {
    const destroy = !!(opts && opts.destroy);
    clearStyleETransitionTimer();
    const wasActive = styleEActive;
    styleEActive = false;
    styleEMode = null;
    styleECurrentEntry = null;

    if (styleEL2Engine) {
      styleEL2Engine._clearHover && styleEL2Engine._clearHover();
      styleEL2Engine.setPausedRender(true);
    }
    if (styleEL3Engine) {
      styleEL3Engine.setPausedRender(true);
    }

    if (destroy) {
      destroyStyleEL3Engine();
      destroyStyleEL2Engine();
    } else if (styleEL3Engine) {
      // Leaving Style E to another layer (L1/L4/academy): free L3 VRAM immediately while keeping L2 paused for fast return
      destroyStyleEL3Engine();
      if (styleEL2HostEl) styleEL2HostEl.classList.remove('zoomed-to-l3');
    }

    syncStyleEDomClasses(false);
    if (wasActive && typeof callbacks.onHoverChange === 'function') {
      callbacks.onHoverChange(null);
    }
  }

  function syncStyleEL2Zones(state, forceInstant) {
    if (!styleEL2Engine || styleEL2Engine._destroyed || !styleEL2Engine.app) return;
    const next = computeStyleEZoneState(state);
    const instant = !!(forceInstant || styleENeedsInstantSync || !styleELastZoneState);

    if (instant) {
      // Lock dependents first (reverse order), then unlock built zones in order
      for (let i = STYLE_E_ZONE_ORDER.length - 1; i >= 0; i--) {
        const zid = STYLE_E_ZONE_ORDER[i];
        if (!next[zid]) styleEL2Engine.setZoneUnlocked(zid, false, { instant: true });
      }
      for (let i = 0; i < STYLE_E_ZONE_ORDER.length; i++) {
        const zid = STYLE_E_ZONE_ORDER[i];
        if (next[zid]) styleEL2Engine.setZoneUnlocked(zid, true, { instant: true });
      }
      styleEL2Engine.rebuildCompositeBuffers();
      styleEL2Engine.warmupEffects(28);
      styleENeedsInstantSync = false;
    } else {
      // Live gameplay diff: lock removed zones (wonder first), unlock newly built zones with 1.2s/1.5s Golden Starfire reveal!
      for (let i = STYLE_E_ZONE_ORDER.length - 1; i >= 0; i--) {
        const zid = STYLE_E_ZONE_ORDER[i];
        if (styleELastZoneState[zid] && !next[zid]) {
          styleEL2Engine.setZoneUnlocked(zid, false, { instant: false });
        }
      }
      for (let i = 0; i < STYLE_E_ZONE_ORDER.length; i++) {
        const zid = STYLE_E_ZONE_ORDER[i];
        if (!styleELastZoneState[zid] && next[zid]) {
          styleEL2Engine.setZoneUnlocked(zid, true, { instant: false });
        }
      }
    }
    styleELastZoneState = next;
  }

  function ensureStyleEL2Engine(sceneDir, habitat) {
    if (!ensureStyleEDom()) return Promise.resolve(null);
    const hab = habitat === 'ocean' ? 'ocean' : 'land';
    if (styleEL2Engine && !styleEL2Engine._destroyed && styleEL2SceneDir === sceneDir && styleEL2Habitat === hab) {
      return Promise.resolve(styleEL2Engine);
    }
    if (styleEL2InitPromise && styleEL2SceneDir === sceneDir && styleEL2Habitat === hab) {
      return styleEL2InitPromise;
    }

    destroyStyleEL2Engine();
    styleEL2SceneDir = sceneDir;
    styleEL2Habitat = hab;
    const myTok = ++styleEL2Token;

    const eng = new window.StarfirePainterlyZoneEngine({
      container: styleEL2HostEl,
      sceneDir: sceneDir,
      habitat: hab,
      enableL3Actors: false,
      onZoomChange: function () {
        if (styleEActive && styleEMode === 'l2' && typeof callbacks.onLayerChange === 'function') {
          callbacks.onLayerChange(getLayerState(), activeLayerId, activeSubId);
        }
      },
      onHoverZone: function (zoneMeta, clientX, clientY) {
        if (!styleEActive || styleEMode !== 'l2') {
          if (typeof callbacks.onHoverChange === 'function') callbacks.onHoverChange(null);
          return;
        }
        if (!zoneMeta) {
          if (typeof callbacks.onHoverChange === 'function') callbacks.onHoverChange(null);
          return;
        }
        const targetName = zoneMeta.isWonder ? '城邦王庭' : zoneMeta.name;
        if (typeof callbacks.onHoverChange === 'function') {
          callbacks.onHoverChange({
            title: zoneMeta.name,
            tag: zoneMeta.isWonder ? '青铜奇观' : '青铜城区',
            desc: zoneMeta.hint || '',
            extra: zoneMeta.l3Scene ? ('🔍 单击推镜进入 ' + targetName + ' 近景 (L3)') : ''
          }, clientX, clientY);
        }
      },
      onClickZone: function (zoneMeta) {
        if (!styleEActive || styleEMode !== 'l2' || !zoneMeta) return;
        const targetId = zoneMeta.isWonder ? (zoneMeta.requiresZone || 'center') : zoneMeta.id;
        const focusUV = (zoneMeta.l3Scene && Array.isArray(zoneMeta.l3Scene.focusUV)) ? zoneMeta.l3Scene.focusUV : null;
        setLayer('district', targetId, { animate: true, focusUV: focusUV });
      }
    });

    styleEL2InitPromise = eng.init().then(function () {
      if (myTok !== styleEL2Token || eng._destroyed) {
        try { eng.destroy(); } catch (_) { /* ignore */ }
        return null;
      }
      styleEL2Engine = eng;
      styleEL2InitPromise = null;
      eng.setHour(computeStyleEHour(lastState));
      syncStyleEL2Zones(lastState, true);
      eng.resize();
      if (!styleEActive || styleEMode !== 'l2') {
        eng.setPausedRender(true);
      } else {
        eng.setPausedRender(false);
        eng.step(0.016, false);
        if (typeof callbacks.onLayerChange === 'function') {
          callbacks.onLayerChange(getLayerState(), activeLayerId, activeSubId);
        }
      }
      return eng;
    }).catch(function (err) {
      if (myTok === styleEL2Token) styleEL2InitPromise = null;
      if (console && console.error) console.error('[STARFIRE_WORLD] Style E L2 init error:', err);
      return null;
    });
    return styleEL2InitPromise;
  }

  function ensureStyleEL3Engine(zoneId, entry) {
    if (!ensureStyleEDom() || !entry || !entry.sceneDir) return Promise.resolve(null);
    if (styleEL3Engine && !styleEL3Engine._destroyed && styleEL3ZoneId === zoneId && styleEL3SceneDir === entry.sceneDir) {
      return Promise.resolve(styleEL3Engine);
    }
    if (styleEL3InitPromise && styleEL3ZoneId === zoneId && styleEL3SceneDir === entry.sceneDir) {
      return styleEL3InitPromise;
    }

    destroyStyleEL3Engine();
    styleEL3ZoneId = zoneId;
    styleEL3SceneDir = entry.sceneDir;
    const myTok = ++styleEL3Token;

    const eng = new window.StarfirePainterlyZoneEngine({
      container: styleEL3HostEl,
      sceneDir: entry.sceneDir,
      habitat: entry.habitat || 'land',
      enableL3Actors: styleEL3ActorsEnabled,
      onZoomChange: function () {
        if (styleEActive && styleEMode === 'l3' && typeof callbacks.onLayerChange === 'function') {
          callbacks.onLayerChange(getLayerState(), activeLayerId, activeSubId);
        }
      }
    });

    styleEL3InitPromise = eng.init().then(function () {
      if (myTok !== styleEL3Token || eng._destroyed) {
        try { eng.destroy(); } catch (_) { /* ignore */ }
        return null;
      }
      styleEL3Engine = eng;
      styleEL3InitPromise = null;
      eng.setHour(computeStyleEHour(lastState));
      eng.resetCamera();
      eng.warmupEffects(28);
      eng.resize();
      if (!styleEActive || styleEMode !== 'l3' || activeSubId !== zoneId) {
        eng.setPausedRender(true);
      } else {
        eng.setPausedRender(false);
        eng.step(0.016, false);
        if (typeof callbacks.onLayerChange === 'function') {
          callbacks.onLayerChange(getLayerState(), activeLayerId, activeSubId);
        }
      }
      return eng;
    }).catch(function (err) {
      if (myTok === styleEL3Token) styleEL3InitPromise = null;
      if (console && console.error) console.error('[STARFIRE_WORLD] Style E L3 init error (' + zoneId + '):', err);
      return null;
    });
    return styleEL3InitPromise;
  }

  function applyStyleETransition(mode, opts) {
    const o = opts || {};
    const instant = !!o.instant;
    clearStyleETransitionTimer();
    if (!ensureStyleEDom()) return;

    if (mode === 'l3') {
      const fuv = Array.isArray(o.focusUV) ? o.focusUV : [0.5, 0.5];
      // Immediately pause L2 ticker (preserveDrawingBuffer keeps L2 frame crisp during 0.45s CSS push-in -> strictly 0 dual-ticker overlap!)
      if (styleEL2Engine && !styleEL2Engine._destroyed) {
        styleEL2Engine.setPausedRender(true);
      }
      styleEL2HostEl.style.transformOrigin = (fuv[0] * 100).toFixed(1) + '% ' + (fuv[1] * 100).toFixed(1) + '%';
      if (instant) {
        styleEL2HostEl.style.transition = 'none';
        styleEL3HostEl.style.transition = 'none';
      }
      styleEL2HostEl.classList.add('zoomed-to-l3');
      styleEL3HostEl.classList.add('active');
      if (instant) {
        void styleEL3HostEl.offsetWidth;
        styleEL2HostEl.style.transition = '';
        styleEL3HostEl.style.transition = '';
      }
    } else {
      // Immediately pause L3 ticker (preserveDrawingBuffer keeps L3 frame crisp during 0.45s CSS fade-out -> strictly 0 dual-ticker overlap!)
      if (styleEL3Engine && !styleEL3Engine._destroyed) {
        styleEL3Engine.setPausedRender(true);
      }
      if (instant) {
        styleEL2HostEl.style.transition = 'none';
        styleEL3HostEl.style.transition = 'none';
      }
      styleEL3HostEl.classList.remove('active');
      styleEL2HostEl.classList.remove('zoomed-to-l3');
      if (instant) {
        void styleEL2HostEl.offsetWidth;
        styleEL2HostEl.style.transition = '';
        styleEL3HostEl.style.transition = '';
      }
    }
  }

  function activateStyleE(entry, opts) {
    const o = opts || {};
    if (!ensureStyleEDom() || !entry) return false;
    const prevMode = styleEMode;
    const wasActive = styleEActive;

    // Clear legacy DOM labels so zero pixel-world tags linger over Style E painting
    if (core && core.overlay && typeof core.overlay.clear === 'function') {
      core.overlay.clear(false);
    }
    if (typeof callbacks.onHoverChange === 'function') {
      callbacks.onHoverChange(null);
    }

    styleEActive = true;
    styleECurrentEntry = entry;
    styleEMode = (entry.mode === 'l3') ? 'l3' : 'l2';
    syncStyleEDomClasses(true);

    const curEra = (lastState && lastState.era) || (lastView && lastView.era) || 2;
    const isOcean = detectIsOcean(lastState, lastProfile);
    const l2Entry = resolveStyleEEntry('capital', curEra, isOcean, null);

    if (styleEMode === 'l2') {
      const wantInstant = !wasActive || prevMode !== 'l3' || o.animate === false;
      if (styleEL3Engine && !styleEL3Engine._destroyed) {
        styleEL3Engine.setPausedRender(true);
      }
      ensureStyleEL2Engine(entry.sceneDir, entry.habitat).then(function (eng) {
        if (!eng || !styleEActive || styleEMode !== 'l2') return;
        eng.setHour(computeStyleEHour(lastState));
        syncStyleEL2Zones(lastState, false);
        eng.resize();
        eng.setPausedRender(false);
        eng.step(0.016, false);
      });
      applyStyleETransition('l2', { instant: wantInstant });
    } else {
      const targetSub = activeSubId || 'center';
      const wantInstant = !wasActive || prevMode !== 'l2' || o.animate === false;
      const focusUV = o.focusUV || entry.focusUV || [0.5, 0.5];
      if (styleEL2Engine && !styleEL2Engine._destroyed) {
        styleEL2Engine._clearHover && styleEL2Engine._clearHover();
        // Pause L2 immediately while L3 initializes so WebGL2 never contends on two active tickers
        styleEL2Engine.setPausedRender(true);
      }
      // Keep L2 initialized & paused in background if available for instant pull-out return
      if (l2Entry && !styleEL2Engine && !styleEL2InitPromise) {
        ensureStyleEL2Engine(l2Entry.sceneDir, l2Entry.habitat);
      }
      ensureStyleEL3Engine(targetSub, entry).then(function (eng) {
        if (!eng || !styleEActive || styleEMode !== 'l3' || activeSubId !== targetSub) return;
        eng.setHour(computeStyleEHour(lastState));
        eng.resetCamera();
        eng.resize();
        eng.setPausedRender(false);
        eng.step(0.016, false);
        applyStyleETransition('l3', { instant: wantInstant, focusUV: focusUV });
      });
      if (styleEL3Engine && styleEL3ZoneId === targetSub && !styleEL3Engine._destroyed) {
        styleEL3Engine.setHour(computeStyleEHour(lastState));
        styleEL3Engine.resetCamera();
        styleEL3Engine.resize();
        styleEL3Engine.setPausedRender(false);
        styleEL3Engine.step(0.016, false);
        applyStyleETransition('l3', { instant: wantInstant, focusUV: focusUV });
      }
    }
    return true;
  }

  function spawnStyleEFloatingHint(text, color) {
    if (typeof document === 'undefined' || !text) return;
    const overlayEl = document.getElementById('worldLabelOverlay');
    if (!overlayEl) return;
    const el = document.createElement('div');
    el.className = 'sf-whint sf-whint-css';
    el.textContent = String(text);
    el.style.left = '50%';
    el.style.top = '34%';
    if (color) el.style.color = color;
    overlayEl.appendChild(el);
    setTimeout(function () {
      if (el.parentNode) el.parentNode.removeChild(el);
    }, 1700);
  }

  function getLayerState() {
    const cam = core ? core.camera : null;
    const isOcean = detectIsOcean(lastState, lastProfile);
    const planetMod = getLayerModule('planet');
    const planetUnlocked = !!(planetMod && typeof planetMod.isUnlocked === 'function' && planetMod.isUnlocked(lastState));
    const oceanUnlocked = isOceanDistrictUnlocked(lastState);
    const builtInteriors = getBuiltInteriors(lastState);
    const hasBuiltInterior = builtInteriors.length > 0;

    let pannable = !!(cam && cam.pannable);
    let zoom = cam ? cam.zoom : 1.0;
    let panX = cam ? Math.round(cam.x) : 320;
    let panY = cam ? Math.round(cam.y) : 180;
    let canZoomIn = pannable && cam && cam.targetZoom < cam.maxZoom - 0.01;
    let canZoomOut = pannable && cam && cam.targetZoom > cam.minZoom + 0.01;

    if (styleEActive) {
      const eng = getActiveStyleEEngine();
      pannable = true;
      zoom = eng ? eng.state.zoom : 1.0;
      panX = eng ? Math.round(eng.state.panX) : 0;
      panY = eng ? Math.round(eng.state.panY) : 0;
      canZoomIn = zoom < 2.39;
      canZoomOut = zoom > 0.86;
    }

    let displayTitle = (LAYER_LABELS[activeLayerId] && (isOcean ? LAYER_LABELS[activeLayerId].ocean : LAYER_LABELS[activeLayerId].land)) || activeLayerId;
    if (activeLayerId === 'district') {
      displayTitle = getDistrictLabel(activeSubId || 'center', lastState, lastProfile);
    } else if (activeLayerId === 'interior') {
      displayTitle = getInteriorLabel(activeSubId || 'hall', isOcean);
    }

    return {
      layer: activeLayerId,
      subId: activeSubId,
      displayTitle: displayTitle,
      styleE: styleEActive,
      zoom: Math.round(zoom * 100) / 100,
      panX: panX,
      panY: panY,
      pannable: pannable,
      canZoomIn: canZoomIn,
      canZoomOut: canZoomOut,
      canGoUp: activeLayerId !== 'planet' && (activeLayerId !== 'continent' || planetUnlocked),
      planetUnlocked: planetUnlocked,
      oceanUnlocked: oceanUnlocked,
      hasBuiltInterior: hasBuiltInterior,
      builtInteriors: builtInteriors,
      breadcrumb: buildBreadcrumb()
    };
  }

  function notifyLayerChanged(prevLayer, prevSub) {
    if (typeof callbacks.onLayerChange === 'function') {
      try { callbacks.onLayerChange(getLayerState(), prevLayer, prevSub); } catch (_) { /* ignore */ }
    }
    if (activeLayerId === 'district') {
      if (typeof callbacks.onEnterZone === 'function') {
        try { callbacks.onEnterZone(activeSubId || 'center'); } catch (_) { /* ignore */ }
      }
    } else if (prevLayer === 'district' && activeLayerId === 'capital') {
      if (typeof callbacks.onExitOverview === 'function') {
        try { callbacks.onExitOverview(); } catch (_) { /* ignore */ }
      }
    }
  }

  function normalizeHoverInfo(info) {
    if (!info) return null;
    const title = info.title || info.label || '';
    const desc = info.desc || info.hint || '';
    if (!title && !desc) return null;
    return {
      title: title,
      tag: info.tag || '',
      desc: desc,
      extra: info.extra || ''
    };
  }

  function syncLegacyDistrictCallbacks() {
    const distMod = getLayerModule('district');
    if (distMod && typeof distMod.setLegacyBridgeCallbacks === 'function') {
      distMod.setLegacyBridgeCallbacks({
        onZoneAction: function (zoneId, actionId, payload) {
          if (typeof callbacks.onZoneAction === 'function') {
            callbacks.onZoneAction(zoneId, actionId, payload);
          }
        },
        onHoverChange: function (info, px, py) {
          if (activeLayerId !== 'district' || styleEActive) return;
          if (typeof callbacks.onHoverChange === 'function') {
            callbacks.onHoverChange(info, px, py);
          }
        },
        onLockedZoneClick: function (zid) {
          if (typeof callbacks.onLockedZoneClick === 'function') {
            callbacks.onLockedZoneClick(zid);
          }
        },
        onEnterZone: function (zid) {
          if (typeof callbacks.onEnterZone === 'function') {
            callbacks.onEnterZone(zid);
          }
        },
        onExitOverview: function () {
          if (typeof callbacks.onExitOverview === 'function') {
            callbacks.onExitOverview();
          }
        }
      });
    }
  }

  function unmountActiveLayer() {
    if (!core) return;
    if (activeLayerMod && typeof activeLayerMod.unmount === 'function') {
      try { activeLayerMod.unmount(core); } catch (err) {
        if (console && console.warn) console.warn('[STARFIRE_WORLD] layer unmount error:', err);
      }
    }
    if (core && core.overlay && typeof core.overlay.clear === 'function') {
      core.overlay.clear(false);
    }
    activeLayerMod = null;
    if (mountedContainer) {
      if (mountedContainer.parent) mountedContainer.parent.removeChild(mountedContainer);
      try {
        mountedContainer.destroy({ children: true, texture: false, baseTexture: false });
      } catch (_) { /* ignore */ }
      mountedContainer = null;
    }
    // Clear any leftover children on worldLayerContainer safely
    while (core.worldLayerContainer.children.length > 0) {
      const child = core.worldLayerContainer.removeChildAt(0);
      try { child.destroy({ children: true, texture: false, baseTexture: false }); } catch (_) { /* ignore */ }
    }
    wasDoorwayHover = false;
    if (typeof callbacks.onHoverChange === 'function') {
      callbacks.onHoverChange(null);
    }
  }

  function mountLayerNow(layerId, subId) {
    if (!core) return false;
    const mod = getLayerModule(layerId);
    if (!mod) {
      if (console && console.warn) console.warn('[STARFIRE_WORLD] Layer module not registered:', layerId);
      return false;
    }

    const prevLayer = activeLayerId;
    const prevSub = activeSubId;

    unmountActiveLayer();

    activeLayerId = layerId;
    activeSubId = subId || null;
    activeLayerMod = mod;

    if (layerId === 'district' && activeSubId) {
      lastDistrictSubId = activeSubId;
    } else if (layerId === 'interior' && activeSubId) {
      lastInteriorSubId = activeSubId;
      if (prevLayer === 'district' && prevSub) {
        lastDistrictBeforeInterior = prevSub;
      } else {
        lastDistrictBeforeInterior = getParentDistrictForInterior(activeSubId, lastState);
      }
    }

    const PIXI = core.PIXI || window.PIXI;
    mountedContainer = new PIXI.Container();
    mountedContainer.name = 'layer_host_' + layerId;
    core.worldLayerContainer.addChild(mountedContainer);

    if (layerId === 'district') {
      syncLegacyDistrictCallbacks();
    }

    try {
      mod.mount(core, mountedContainer, activeSubId, lastState, lastProfile);
    } catch (err) {
      if (console && console.error) console.error('[STARFIRE_WORLD] Layer mount error (' + layerId + '):', err);
      return false;
    }

    notifyLayerChanged(prevLayer, prevSub);
    return true;
  }

  function setLayer(layerId, subId, opts) {
    const o = opts || {};
    const targetLayer = LAYER_ORDER.indexOf(layerId) >= 0 ? layerId : 'capital';
    let targetSub = subId !== undefined && subId !== null ? subId : null;

    if (targetLayer === 'planet') {
      const planetMod = getLayerModule('planet');
      const unlocked = !!(planetMod && typeof planetMod.isUnlocked === 'function' && planetMod.isUnlocked(lastState));
      if (!unlocked && !o.force) {
        return false;
      }
    }

    const curEra = (lastState && lastState.era) || (lastView && lastView.era) || 1;
    const isOcean = detectIsOcean(lastState, lastProfile);

    if (targetLayer === 'district') {
      const explicitSub = subId !== undefined && subId !== null;
      targetSub = targetSub || lastDistrictSubId || 'center';
      if (!explicitSub && curEra === 2 && !isOcean && lastState) {
        const zst = computeStyleEZoneState(lastState);
        if (!zst[targetSub]) {
          const prefOrder = ['center', 'industry', 'river', 'farm', 'quarry'];
          for (let i = 0; i < prefOrder.length; i++) {
            if (zst[prefOrder[i]]) {
              targetSub = prefOrder[i];
              break;
            }
          }
        }
      }
      if ((CORE_DISTRICTS.has(targetSub) || targetSub === 'ocean') && lastState && !isDistrictUnlocked(targetSub, lastState) && !o.force) {
        if (!explicitSub) {
          targetSub = 'center';
        } else {
          return false;
        }
      }
    } else if (targetLayer === 'interior') {
      const explicitSub = subId !== undefined && subId !== null;
      targetSub = targetSub || lastInteriorSubId || 'hall';
      if (!INTERIOR_LABELS[targetSub]) targetSub = 'hall';
      if (lastState && !isInteriorBuilt(targetSub, lastState) && !o.force) {
        if (!explicitSub) {
          const built = getBuiltInteriors(lastState);
          if (built.length === 0) return false;
          targetSub = built[0];
        } else {
          return false;
        }
      }
    } else {
      targetSub = null;
    }

    if (!core) {
      activeLayerId = targetLayer;
      activeSubId = targetSub;
      return true;
    }

    const nextStyleE = lastState ? resolveStyleEEntry(targetLayer, curEra, isOcean, targetSub) : null;

    if (nextStyleE) {
      if (styleEActive && activeLayerId === targetLayer && activeSubId === targetSub) {
        const eng = getActiveStyleEEngine();
        if (o.resetCamera && eng) eng.resetCamera();
        return true;
      }
      const prevLayer = activeLayerId;
      const prevSub = activeSubId;
      // Clear any active legacy layer so nothing lingers underneath
      if (activeLayerMod) unmountActiveLayer();
      activeLayerId = targetLayer;
      activeSubId = targetSub;
      if (targetLayer === 'district' && activeSubId) {
        lastDistrictSubId = activeSubId;
      }
      activateStyleE(nextStyleE, { animate: o.animate !== false, focusUV: o.focusUV });
      notifyLayerChanged(prevLayer, prevSub);
      return true;
    }

    // Target layer uses legacy/4-layer Pixi renderer -> pause Style E immediately (0 idle ticks!)
    if (styleEActive) {
      deactivateStyleE({ destroy: false });
      const ok = mountLayerNow(targetLayer, targetSub);
      if (core && typeof core.resize === 'function') core.resize();
      return ok;
    }

    if (activeLayerId === targetLayer && activeSubId === targetSub && activeLayerMod) {
      if (o.resetCamera && core.camera) core.camera.resetCamera(false);
      return true;
    }

    const myToken = ++layerSwapToken;
    const doSwap = function () {
      if (myToken !== layerSwapToken) return;
      mountLayerNow(targetLayer, targetSub);
    };

    if (o.animate && !core.isTransitioning()) {
      const fromIdx = LAYER_ORDER.indexOf(activeLayerId);
      const toIdx = LAYER_ORDER.indexOf(targetLayer);
      const dir = toIdx >= fromIdx ? 'in' : 'out';
      core.startCloudZoomTransition(dir, doSwap, { isOcean: isOcean, duration: 0.38 });
      return true;
    }

    return mountLayerNow(targetLayer, targetSub);
  }

  function goUpLayer(opts) {
    const animate = !(opts && opts.animate === false);
    if (activeLayerId === 'interior') {
      const parentDist = getParentDistrictForInterior(activeSubId || 'hall', lastState);
      return setLayer('district', parentDist, { animate: animate });
    }
    if (activeLayerId === 'district') {
      if (activeSubId === 'ocean') {
        return setLayer('continent', null, { animate: animate });
      }
      return setLayer('capital', null, { animate: animate });
    }
    if (activeLayerId === 'capital') {
      return setLayer('continent', null, { animate: animate });
    }
    if (activeLayerId === 'continent') {
      const planetMod = getLayerModule('planet');
      if (planetMod && typeof planetMod.isUnlocked === 'function' && planetMod.isUnlocked(lastState)) {
        return setLayer('planet', null, { animate: animate });
      }
      return false;
    }
    return false;
  }

  function zoomBy(delta) {
    if (styleEActive) {
      const eng = getActiveStyleEEngine();
      if (!eng) return false;
      const ok = eng.zoomBy(Number(delta) || 0);
      if (typeof callbacks.onLayerChange === 'function') {
        callbacks.onLayerChange(getLayerState(), activeLayerId, activeSubId);
      }
      return ok;
    }
    if (!core || !core.camera) return false;
    if (!core.camera.pannable) return false;
    core.camera.zoomBy(Number(delta) || 0);
    if (typeof callbacks.onLayerChange === 'function') {
      callbacks.onLayerChange(getLayerState(), activeLayerId, activeSubId);
    }
    return true;
  }

  function resetCamera(instant) {
    if (styleEActive) {
      const eng = getActiveStyleEEngine();
      if (!eng) return false;
      eng.resetCamera();
      if (typeof callbacks.onLayerChange === 'function') {
        callbacks.onLayerChange(getLayerState(), activeLayerId, activeSubId);
      }
      return true;
    }
    if (!core || !core.camera) return false;
    core.camera.resetCamera(!!instant);
    if (typeof callbacks.onLayerChange === 'function') {
      callbacks.onLayerChange(getLayerState(), activeLayerId, activeSubId);
    }
    return true;
  }

  // =========================================================================
  // 15 Backward-Compatible STARFIRE_CIV_SCENE Methods
  // =========================================================================
  function init(canvas, cbs) {
    callbacks = cbs || {};
    const CORE_MOD = window.STARFIRE_WORLD_CORE;
    if (!CORE_MOD || typeof CORE_MOD.createCore !== 'function') {
      if (LEGACY && typeof LEGACY.init === 'function') {
        return LEGACY.init(canvas, cbs);
      }
      return;
    }

    deactivateStyleE({ destroy: true });

    if (core) {
      try { core.destroy(); } catch (_) { /* ignore */ }
      core = null;
    }

    const hostEl = canvas || document.getElementById('bioStage') || document.getElementById('pixelStageCanvas');
    core = CORE_MOD.createCore(hostEl, {
      width: 640,
      height: 360,
      canvasId: 'pixelStageCanvas',
      backgroundColor: 0x172636,
      autoStart: false,
      autoUpdate: false
    });

    ensureStyleEDom();

    // Attach direct action & hover bridges for layers and HiDPI DOM overlay pills
    core.onZoneAction = function (zoneId, actionId, payload) {
      if (typeof callbacks.onZoneAction === 'function') {
        callbacks.onZoneAction(zoneId, actionId, payload);
      }
    };
    core.onLockedZoneClick = function (zoneId) {
      if (typeof callbacks.onLockedZoneClick === 'function') {
        callbacks.onLockedZoneClick(zoneId);
      }
    };
    core.onHoverChange = function (info, px, py) {
      if (styleEActive) return;
      if (typeof callbacks.onHoverChange === 'function') {
        callbacks.onHoverChange(normalizeHoverInfo(info), px, py);
      }
    };

    core.setCallbacks({
      onPointerMove: function (wx, wy, sx, sy, evt) {
        if (styleEActive) return;
        if (!activeLayerMod || typeof activeLayerMod.onPointerMove !== 'function') return;
        const info = activeLayerMod.onPointerMove(core, wx, wy, sx, sy, lastState, lastProfile);
        const cx = evt && typeof evt.clientX === 'number' ? evt.clientX : undefined;
        const cy = evt && typeof evt.clientY === 'number' ? evt.clientY : undefined;

        if (activeLayerId === 'district' && activeSubId !== 'ocean') {
          // Legacy 6 districts already fire onHoverChange via bridgeCallbacks;
          // only push doorway hover overrides (and clear when leaving doorway).
          if (info && info.kind === 'doorway') {
            wasDoorwayHover = true;
            if (typeof callbacks.onHoverChange === 'function') {
              callbacks.onHoverChange(normalizeHoverInfo(info), cx, cy);
            }
          } else if (wasDoorwayHover) {
            wasDoorwayHover = false;
            if (!info && typeof callbacks.onHoverChange === 'function') {
              callbacks.onHoverChange(null);
            }
          }
          return;
        }

        if (typeof callbacks.onHoverChange === 'function') {
          callbacks.onHoverChange(normalizeHoverInfo(info), cx, cy);
        }
      },

      onPointerClick: function (wx, wy, sx, sy, evt) {
        if (styleEActive) return;
        if (!activeLayerMod || typeof activeLayerMod.onPointerClick !== 'function') return;
        const res = activeLayerMod.onPointerClick(core, wx, wy, sx, sy, lastState, lastProfile);
        if (!res || typeof res !== 'object') return;

        if (res.action === 'locked_district' && res.zoneId) {
          if (typeof callbacks.onLockedZoneClick === 'function') {
            callbacks.onLockedZoneClick(res.zoneId);
          }
          return;
        }

        if (res.actionId && !res.dispatched && typeof callbacks.onZoneAction === 'function') {
          callbacks.onZoneAction(res.zoneId || getActiveZone(), res.actionId, res.payload || {});
        }
      },

      onPointerLeave: function () {
        if (styleEActive) return;
        wasDoorwayHover = false;
        if (typeof callbacks.onHoverChange === 'function') {
          callbacks.onHoverChange(null);
        }
      },

      onCameraChange: function () {
        if (styleEActive) return;
        if (typeof callbacks.onLayerChange === 'function') {
          callbacks.onLayerChange(getLayerState(), activeLayerId, activeSubId);
        }
      }
    });

    // Optional GPU radial era dissolve filter for era promotions
    const SHADERS = window.STARFIRE_WORLD_SHADERS;
    if (core.isWebGL && SHADERS && typeof SHADERS.createEraDissolveFilter === 'function') {
      eraDissolveFilter = SHADERS.createEraDissolveFilter({
        renderer: core.renderer,
        progress: 1.0,
        pixelSize: 2.0,
        mode: 0
      });
    }

    syncLegacyDistrictCallbacks();
    mountLayerNow(activeLayerId || 'capital', activeSubId);
    if (core && typeof core.resize === 'function') {
      core.resize();
      if (typeof window !== 'undefined' && typeof window.requestAnimationFrame === 'function') {
        const initCoreRef = core;
        window.requestAnimationFrame(function () {
          if (core === initCoreRef && typeof core.resize === 'function') {
            core.resize();
          }
        });
      }
    }
  }

  function render(nowMs, dt, state, viewData) {
    if (!core) return;
    lastState = state || lastState;
    lastView = viewData || lastView;
    lastProfile = (viewData && viewData.profile) || lastProfile || {};

    const curEra = (state && state.era) || (viewData && viewData.era) || 1;
    const isOcean = detectIsOcean(lastState, lastProfile);
    const curOrigin = state && state.origin ? (state.origin.speciesId + '|' + state.origin.habitat) : '';
    if (lastRenderedOrigin && curOrigin === lastRenderedOrigin && lastRenderedEra > 0 && curEra > lastRenderedEra) {
      triggerEraTransition(curEra);
    }
    lastRenderedEra = curEra;
    lastRenderedOrigin = curOrigin;

    // Guard if user reset to Stone Age while inside an unlocked-only district (e.g. academy, ocean) or unbuilt interior
    if (activeLayerId === 'district' && activeSubId && (CORE_DISTRICTS.has(activeSubId) || activeSubId === 'ocean') && state && !isDistrictUnlocked(activeSubId, state)) {
      setLayer('capital', null, { animate: false });
    } else if (activeLayerId === 'interior' && activeSubId && state && !isInteriorBuilt(activeSubId, state)) {
      const built = getBuiltInteriors(state);
      if (built.length > 0) setLayer('interior', built[0], { animate: false });
      else setLayer('capital', null, { animate: false });
    }

    // Check unified Style E registry for current (layer, era, habitat, subId)
    const styleEEntry = resolveStyleEEntry(activeLayerId, curEra, isOcean, activeSubId);
    if (styleEEntry) {
      const needActivate = !styleEActive ||
        !styleECurrentEntry ||
        styleECurrentEntry.sceneDir !== styleEEntry.sceneDir ||
        styleECurrentEntry.habitat !== styleEEntry.habitat;

      if (needActivate) {
        if (activeLayerMod) unmountActiveLayer();
        activateStyleE(styleEEntry, { animate: false });
        notifyLayerChanged(activeLayerId, activeSubId);
      }

      // Sync real gameplay buildings/wonders & continuous Time-of-Day to active Style E engine
      const curHour = computeStyleEHour(lastState);
      if (styleEMode === 'l2' && styleEL2Engine && !styleEL2Engine._destroyed && styleEL2Engine.app) {
        syncStyleEL2Zones(lastState, false);
        styleEL2Engine.setHour(curHour);
      } else if (styleEMode === 'l3' && styleEL3Engine && !styleEL3Engine._destroyed && styleEL3Engine.app) {
        styleEL3Engine.setHour(curHour);
      }

      // Strictly skip legacy core.update / activeLayerMod.update / core.render (zero dual-renderer overhead!)
      return;
    }

    // Not a Style E view: if Style E was previously active (or we left Bronze Land entirely), cleanly pause/destroy it
    if (styleEActive || ((curEra !== 2 || isOcean) && (styleEL2Engine || styleEL3Engine))) {
      const leavingBronzeLand = (curEra !== 2 || isOcean);
      deactivateStyleE({ destroy: leavingBronzeLand });
      if (!activeLayerMod) {
        mountLayerNow(activeLayerId || 'capital', activeSubId);
      }
      if (core && typeof core.resize === 'function') core.resize();
      notifyLayerChanged(activeLayerId, activeSubId);
    }

    if (!activeLayerMod) {
      mountLayerNow(activeLayerId || 'capital', activeSubId);
    }

    const safeDt = Math.min(0.1, Math.max(0.001, dt || 0.016));
    const t = (typeof nowMs === 'number' && isFinite(nowMs)) ? (nowMs * 0.001) : (core.getTime() + safeDt);

    core.update(safeDt);

    const meta = Object.assign({}, viewData || {}, {
      nowMs: typeof nowMs === 'number' ? nowMs : (t * 1000),
      viewData: viewData || null
    });

    if (activeLayerMod && typeof activeLayerMod.update === 'function') {
      try {
        activeLayerMod.update(core, safeDt, t, lastState, lastProfile, meta);
      } catch (err) {
        if (console && console.error) console.error('[STARFIRE_WORLD] Layer update error:', err);
      }
    }

    // Step radial era-promotion GPU shimmer wave if active
    if (eraDissolveActive) {
      eraDissolveProg = Math.min(1.0, eraDissolveProg + safeDt / 0.85);
      if (eraDissolveFilter) {
        eraDissolveFilter.setProgress(eraDissolveProg);
        eraDissolveFilter.setOcean(isOcean);
      }
      if (eraDissolveProg >= 1.0) {
        eraDissolveActive = false;
        if (core.worldLayerContainer && eraDissolveFilter && core.worldLayerContainer.filters) {
          core.worldLayerContainer.filters = core.worldLayerContainer.filters.filter(function (f) { return f !== eraDissolveFilter; });
          if (core.worldLayerContainer.filters.length === 0) core.worldLayerContainer.filters = null;
        }
      }
    }

    core.render();
  }

  function resize() {
    // Dynamically resize physical HD WebGL2 backbuffer to match live #bioStage CSS pixels * DPR
    if (core && typeof core.resize === 'function') {
      core.resize();
    }
    if (core && core.camera && typeof core.camera.applyTransform === 'function') {
      core.camera.applyTransform();
    }
    if (styleEL2Engine && !styleEL2Engine._destroyed && typeof styleEL2Engine.resize === 'function') {
      styleEL2Engine.resize();
    }
    if (styleEL3Engine && !styleEL3Engine._destroyed && typeof styleEL3Engine.resize === 'function') {
      styleEL3Engine.resize();
    }
  }

  function enterZone(zoneId) {
    if (!zoneId || zoneId === 'overview') {
      return exitToOverview();
    }
    const animate = activeLayerId !== 'district';
    return setLayer('district', zoneId, { animate: animate });
  }

  function exitToOverview() {
    const animate = activeLayerId !== 'capital';
    return setLayer('capital', null, { animate: animate });
  }

  function getActiveZone() {
    if (activeLayerId === 'district') {
      return activeSubId || 'center';
    }
    return 'overview';
  }

  function getZoneList() {
    if (LEGACY && typeof LEGACY.getZoneList === 'function') {
      return LEGACY.getZoneList();
    }
    const DATA = getZoneDataApi();
    return (DATA && DATA.ZONES ? DATA.ZONES : []).map(function (z) {
      return { id: z.id, overviewPos: z.overviewPos.slice(), hotspotR: z.hotspotR, unlockTech: z.unlockTech };
    });
  }

  function spawnInteractiveHint(zoneId, text, color, wx, wy) {
    if (!text) return;
    const isO = !!(lastProfile && lastProfile.isAquatic);
    const hintCol = isO
      ? ((!color || /^#(fde|fef|fb|f5|f9|ea|d9)/i.test(String(color))) ? '#67e8f9' : color)
      : (color || '#fef3c7');
    if (styleEActive) {
      spawnStyleEFloatingHint(text, hintCol);
      return;
    }
    if (!core) {
      if (LEGACY && typeof LEGACY.spawnInteractiveHint === 'function') {
        LEGACY.spawnInteractiveHint(zoneId, text, color, wx, wy);
      }
      return;
    }

    let x = core.VIEW_W * 0.5;
    let y = core.VIEW_H * 0.42;
    let isWorld = false;

    if (typeof wx === 'number' && typeof wy === 'number' && isFinite(wx) && isFinite(wy)) {
      if (activeLayerId === 'district' && activeSubId !== 'ocean' && wx <= 420 && wy <= 240) {
        // Legacy 416x234 coordinate -> project cleanly into 640x360 screen space
        x = (wx * core.VIEW_W) / 416;
        y = (wy * core.VIEW_H) / 234 - 10;
        isWorld = false;
      } else if (activeLayerId === 'capital' || activeLayerId === 'continent') {
        x = wx;
        y = wy - 10;
        isWorld = true;
      } else {
        x = Math.max(60, Math.min(core.VIEW_W - 60, wx));
        y = Math.max(28, Math.min(core.VIEW_H - 28, wy - 10));
        isWorld = false;
      }
    } else if (core.pointer && core.pointer.inside) {
      x = Math.max(64, Math.min(core.VIEW_W - 64, core.pointer.sx));
      y = Math.max(28, Math.min(core.VIEW_H - 28, core.pointer.sy - 14));
      isWorld = false;
    }

    core.spawnFloatingHint(String(text), x, y, hintCol, isWorld);
  }

  function spawnInteractive(zoneId, kind) {
    if (LEGACY && typeof LEGACY.spawnInteractive === 'function') {
      LEGACY.spawnInteractive(zoneId, kind);
    }
    const isO = !!(lastProfile && lastProfile.isAquatic);
    const label = kind === 'pest' ? (isO ? '🌊 藻田出现海胆袭扰' : '🐛 农田出现虫害')
      : (kind === 'ripe' ? (isO ? '🪸 巨藻丰茂可采收' : '🌾 作物成熟可抢收')
      : (kind === 'ship' ? (isO ? '⚓ 洋流商舟入港停泊' : '⛵ 商船入港停泊')
      : (kind === 'ore' ? '⛏ 矿脉显露富矿' : '✨ 文明动态')));
    if (styleEActive) {
      spawnStyleEFloatingHint(label, isO ? '#67e8f9' : '#fde68a');
    } else if (core) {
      core.spawnFloatingHint(label, core.VIEW_W * 0.5, core.VIEW_H * 0.34, isO ? '#67e8f9' : '#fde68a', false);
    }
    return true;
  }

  function triggerZoneReveal(zoneId) {
    if (LEGACY && typeof LEGACY.triggerZoneReveal === 'function') {
      LEGACY.triggerZoneReveal(zoneId);
    }
    if (zoneId) {
      const isO = !!(lastProfile && lastProfile.isAquatic);
      const name = getDistrictLabel(zoneId, lastState, lastProfile);
      if (styleEActive) {
        spawnStyleEFloatingHint((isO ? '✦ 新区域开辟：' : '✨ 新区域开辟：') + name, isO ? '#67e8f9' : '#fde047');
      } else if (core) {
        core.spawnFloatingHint((isO ? '✦ 新区域开辟：' : '✨ 新区域开辟：') + name, core.VIEW_W * 0.5, core.VIEW_H * 0.30, isO ? '#67e8f9' : '#fde047', false);
        core.spawnClickBurst(core.VIEW_W * 0.5, core.VIEW_H * 0.34, isO ? 0x38bdf8 : 0xfde047, 14, false);
      }
    }
  }

  function triggerEraTransition(newEra) {
    const eraNum = Math.max(1, Math.min(4, Math.floor(Number(newEra) || 2)));
    if (LEGACY && typeof LEGACY.triggerEraTransition === 'function') {
      LEGACY.triggerEraTransition(eraNum);
    }
    if (activeLayerMod && typeof activeLayerMod.onEraTransition === 'function' && core) {
      try { activeLayerMod.onEraTransition(core, eraNum); } catch (_) { /* ignore */ }
    }
    if (!styleEActive && core && eraDissolveFilter && core.worldLayerContainer) {
      eraDissolveProg = 0.0;
      eraDissolveActive = true;
      eraDissolveFilter.setProgress(0.0);
      eraDissolveFilter.setCenter(0.5, 0.5);
      eraDissolveFilter.setOcean(detectIsOcean(lastState, lastProfile));
      const existing = Array.isArray(core.worldLayerContainer.filters) ? core.worldLayerContainer.filters.slice() : [];
      if (existing.indexOf(eraDissolveFilter) < 0) {
        existing.push(eraDissolveFilter);
        core.worldLayerContainer.filters = existing;
      }
    }
    if (typeof callbacks.onLayerChange === 'function') {
      callbacks.onLayerChange(getLayerState(), activeLayerId, activeSubId);
    }
  }

  function resetProgressionTracker() {
    lastRenderedEra = 0;
    lastRenderedOrigin = '';
    styleENeedsInstantSync = true;
    styleELastZoneState = null;
    if (LEGACY && typeof LEGACY.resetProgressionTracker === 'function') {
      LEGACY.resetProgressionTracker();
    }
  }

  function getProgressionState(st) {
    if (LEGACY && typeof LEGACY.getProgressionState === 'function') {
      return LEGACY.getProgressionState(st || lastState);
    }
    return { stage: 0, ratio: 0 };
  }

  function setStyleEHour(hour) {
    if (hour === null || hour === undefined || !isFinite(Number(hour))) {
      styleEHourOverride = null;
    } else {
      styleEHourOverride = ((Number(hour) % 24) + 24) % 24;
    }
    const h = computeStyleEHour(lastState);
    if (styleEL2Engine && !styleEL2Engine._destroyed) styleEL2Engine.setHour(h);
    if (styleEL3Engine && !styleEL3Engine._destroyed) styleEL3Engine.setHour(h);
    return h;
  }

  function setStyleEL3ActorsEnabled(enabled) {
    styleEL3ActorsEnabled = !!enabled;
    if (styleEL3Engine && !styleEL3Engine._destroyed && typeof styleEL3Engine.setL3ActorsEnabled === 'function') {
      return styleEL3Engine.setL3ActorsEnabled(styleEL3ActorsEnabled);
    }
    return Promise.resolve(styleEL3ActorsEnabled);
  }

  function getStyleEState() {
    const l2Tick = !!(styleEL2Engine && styleEL2Engine.app && styleEL2Engine.app.ticker && styleEL2Engine.app.ticker.started && !styleEL2Engine.pausedRender);
    const l3Tick = !!(styleEL3Engine && styleEL3Engine.app && styleEL3Engine.app.ticker && styleEL3Engine.app.ticker.started && !styleEL3Engine.pausedRender);
    const coreTick = !!(core && core.app && core.app.ticker && core.app.ticker.started);
    return {
      active: styleEActive,
      mode: styleEMode,
      entry: styleECurrentEntry ? {
        layer: activeLayerId,
        subId: activeSubId,
        sceneDir: styleECurrentEntry.sceneDir,
        habitat: styleECurrentEntry.habitat
      } : null,
      hour: Math.round(computeStyleEHour(lastState) * 100) / 100,
      hourOverride: styleEHourOverride,
      l2Ready: !!(styleEL2Engine && styleEL2Engine.app),
      l2Paused: styleEL2Engine ? !!styleEL2Engine.pausedRender : null,
      l2TickerRunning: l2Tick,
      l2UnlockedZones: styleEL2Engine ? styleEL2Engine.getUnlockedIds() : [],
      l2ZoneState: computeStyleEZoneState(lastState),
      l3ZoneId: styleEL3ZoneId,
      l3Ready: !!(styleEL3Engine && styleEL3Engine.app),
      l3Paused: styleEL3Engine ? !!styleEL3Engine.pausedRender : null,
      l3TickerRunning: l3Tick,
      l3ActorsEnabled: styleEL3Engine ? !!styleEL3Engine.enableL3Actors : styleEL3ActorsEnabled,
      l3ActorVisible: !!(styleEL3Engine && styleEL3Engine.smithLayer && styleEL3Engine.smithLayer.visible),
      coreTickerRunning: coreTick,
      activeWebGLTickers: (l2Tick ? 1 : 0) + (l3Tick ? 1 : 0) + (coreTick ? 1 : 0)
    };
  }

  function getDebugInfo() {
    const legacyInfo = (activeLayerId === 'district' && activeSubId !== 'ocean' && !styleEActive && LEGACY && typeof LEGACY.getDebugInfo === 'function')
      ? LEGACY.getDebugInfo()
      : null;
    const layerInfo = (!styleEActive && activeLayerMod && typeof activeLayerMod.getDebugInfo === 'function')
      ? activeLayerMod.getDebugInfo()
      : null;
    return {
      stub: false,
      engine: styleEActive ? 'style-e-painterly' : 'pixi-4layer',
      layer: activeLayerId,
      subId: activeSubId,
      activeZone: getActiveZone(),
      era: (lastState && lastState.era) || 1,
      isOcean: detectIsOcean(lastState, lastProfile),
      layerState: getLayerState(),
      styleE: getStyleEState(),
      core: core ? core.getDebugInfo() : null,
      overlay: core && core.overlay && core.overlay.getStats ? core.overlay.getStats() : null,
      activeLayer: layerInfo,
      legacy: legacyInfo,
      registeredLayers: Object.keys(getLayerRegistry())
    };
  }

  const worldManager = {
    // 15 Backward-Compatible STARFIRE_CIV_SCENE Methods
    init: init,
    render: render,
    resize: resize,
    enterZone: enterZone,
    exitToOverview: exitToOverview,
    getActiveZone: getActiveZone,
    getZoneList: getZoneList,
    spawnInteractiveHint: spawnInteractiveHint,
    spawnInteractive: spawnInteractive,
    triggerZoneReveal: triggerZoneReveal,
    triggerEraTransition: triggerEraTransition,
    resetProgressionTracker: resetProgressionTracker,
    getProgressionState: getProgressionState,
    getDebugInfo: getDebugInfo,
    CIV_LAYOUTS: LEGACY ? LEGACY.CIV_LAYOUTS : {},

    // 4-Layer World Navigation & Camera API
    setLayer: setLayer,
    getLayerState: getLayerState,
    zoomBy: zoomBy,
    resetCamera: resetCamera,
    goUpLayer: goUpLayer,
    getCore: function getCore() { return core; },
    onZoneAction: function onZoneAction(zoneId, actionId, payload) {
      if (typeof callbacks.onZoneAction === 'function') {
        callbacks.onZoneAction(zoneId, actionId, payload);
      }
    },

    // Style E Data-Driven Registry & Runtime Control API
    STYLE_E_REGISTRY: STYLE_E_REGISTRY,
    resolveStyleEEntry: resolveStyleEEntry,
    computeStyleEZoneState: computeStyleEZoneState,
    getStyleEState: getStyleEState,
    getStyleEL2Engine: function () { return styleEL2Engine; },
    getStyleEL3Engine: function () { return styleEL3Engine; },
    setStyleEHour: setStyleEHour,
    clearStyleEHour: function () { return setStyleEHour(null); },
    setStyleEL3ActorsEnabled: setStyleEL3ActorsEnabled
  };

  window.STARFIRE_WORLD = worldManager;
  window.STARFIRE_CIV_SCENE = worldManager;
})();
