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

  function detectIsOcean(state, profile) {
    if (profile && (profile.isAquatic || profile.isOcean)) return true;
    if (state && state.origin && state.origin.habitat === 'ocean') return true;
    if (state && state.isOcean) return true;
    return false;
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

  function getLayerState() {
    const cam = core ? core.camera : null;
    const isOcean = detectIsOcean(lastState, lastProfile);
    const planetMod = getLayerModule('planet');
    const planetUnlocked = !!(planetMod && typeof planetMod.isUnlocked === 'function' && planetMod.isUnlocked(lastState));
    const oceanUnlocked = isOceanDistrictUnlocked(lastState);
    const builtInteriors = getBuiltInteriors(lastState);
    const hasBuiltInterior = builtInteriors.length > 0;
    const pannable = !!(cam && cam.pannable);
    const zoom = cam ? cam.zoom : 1.0;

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
      zoom: Math.round(zoom * 100) / 100,
      panX: cam ? Math.round(cam.x) : 320,
      panY: cam ? Math.round(cam.y) : 180,
      pannable: pannable,
      canZoomIn: pannable && cam.targetZoom < cam.maxZoom - 0.01,
      canZoomOut: pannable && cam.targetZoom > cam.minZoom + 0.01,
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
          if (activeLayerId !== 'district') return;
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

    if (targetLayer === 'district') {
      const explicitSub = subId !== undefined && subId !== null;
      targetSub = targetSub || lastDistrictSubId || 'center';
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
      const isOcean = detectIsOcean(lastState, lastProfile);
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
    if (!core || !core.camera) return false;
    if (!core.camera.pannable) return false;
    core.camera.zoomBy(Number(delta) || 0);
    if (typeof callbacks.onLayerChange === 'function') {
      callbacks.onLayerChange(getLayerState(), activeLayerId, activeSubId);
    }
    return true;
  }

  function resetCamera(instant) {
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
      if (typeof callbacks.onHoverChange === 'function') {
        callbacks.onHoverChange(normalizeHoverInfo(info), px, py);
      }
    };

    core.setCallbacks({
      onPointerMove: function (wx, wy, sx, sy, evt) {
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
        wasDoorwayHover = false;
        if (typeof callbacks.onHoverChange === 'function') {
          callbacks.onHoverChange(null);
        }
      },

      onCameraChange: function () {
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
    const curOrigin = state && state.origin ? (state.origin.speciesId + '|' + state.origin.habitat) : '';
    if (lastRenderedOrigin && curOrigin === lastRenderedOrigin && lastRenderedEra > 0 && curEra > lastRenderedEra) {
      triggerEraTransition(curEra);
    }
    lastRenderedEra = curEra;
    lastRenderedOrigin = curOrigin;

    // Guard if user reset to Stone Age while inside an unlocked-only district (e.g. academy, ocean) or unbuilt interior
    if (activeLayerId === 'district' && activeSubId && (CORE_DISTRICTS.has(activeSubId) || activeSubId === 'ocean') && state && !isDistrictUnlocked(activeSubId, state)) {
      mountLayerNow('capital', null);
    } else if (activeLayerId === 'interior' && activeSubId && state && !isInteriorBuilt(activeSubId, state)) {
      const built = getBuiltInteriors(state);
      if (built.length > 0) mountLayerNow('interior', built[0]);
      else mountLayerNow('capital', null);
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
        eraDissolveFilter.setOcean(detectIsOcean(lastState, lastProfile));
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

    const isO = !!(lastProfile && lastProfile.isAquatic);
    const hintCol = isO
      ? ((!color || /^#(fde|fef|fb|f5|f9|ea|d9)/i.test(String(color))) ? '#67e8f9' : color)
      : (color || '#fef3c7');
    core.spawnFloatingHint(String(text), x, y, hintCol, isWorld);
  }

  function spawnInteractive(zoneId, kind) {
    if (LEGACY && typeof LEGACY.spawnInteractive === 'function') {
      LEGACY.spawnInteractive(zoneId, kind);
    }
    if (core) {
      const isO = !!(lastProfile && lastProfile.isAquatic);
      const label = kind === 'pest' ? (isO ? '🌊 藻田出现海胆袭扰' : '🐛 农田出现虫害')
        : (kind === 'ripe' ? (isO ? '🪸 巨藻丰茂可采收' : '🌾 作物成熟可抢收')
        : (kind === 'ship' ? (isO ? '⚓ 洋流商舟入港停泊' : '⛵ 商船入港停泊')
        : (kind === 'ore' ? '⛏ 矿脉显露富矿' : '✨ 文明动态')));
      core.spawnFloatingHint(label, core.VIEW_W * 0.5, core.VIEW_H * 0.34, isO ? '#67e8f9' : '#fde68a', false);
    }
    return true;
  }

  function triggerZoneReveal(zoneId) {
    if (LEGACY && typeof LEGACY.triggerZoneReveal === 'function') {
      LEGACY.triggerZoneReveal(zoneId);
    }
    if (core && zoneId) {
      const isO = !!(lastProfile && lastProfile.isAquatic);
      const name = getDistrictLabel(zoneId, lastState, lastProfile);
      core.spawnFloatingHint((isO ? '✦ 新区域开辟：' : '✨ 新区域开辟：') + name, core.VIEW_W * 0.5, core.VIEW_H * 0.30, isO ? '#67e8f9' : '#fde047', false);
      core.spawnClickBurst(core.VIEW_W * 0.5, core.VIEW_H * 0.34, isO ? 0x38bdf8 : 0xfde047, 14, false);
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
    if (core && eraDissolveFilter && core.worldLayerContainer) {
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

  function getDebugInfo() {
    const legacyInfo = (activeLayerId === 'district' && activeSubId !== 'ocean' && LEGACY && typeof LEGACY.getDebugInfo === 'function')
      ? LEGACY.getDebugInfo()
      : null;
    const layerInfo = (activeLayerMod && typeof activeLayerMod.getDebugInfo === 'function')
      ? activeLayerMod.getDebugInfo()
      : null;
    return {
      stub: false,
      engine: 'pixi-4layer',
      layer: activeLayerId,
      subId: activeSubId,
      activeZone: getActiveZone(),
      era: (lastState && lastState.era) || 1,
      isOcean: detectIsOcean(lastState, lastProfile),
      layerState: getLayerState(),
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
    }
  };

  window.STARFIRE_WORLD = worldManager;
  window.STARFIRE_CIV_SCENE = worldManager;
})();
