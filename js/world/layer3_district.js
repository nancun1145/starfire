// Starfire · Layer 3: Complete Native PixiJS WebGL2 Option-A AoE2 District Close-Ups (640x360 logical / 1280x720 HD)
// Registers window.STARFIRE_WORLD_LAYERS.district
// All 7 districts (center, industry, farm, quarry, river, academy, ocean) run natively in PixiJS
// using the 14 Phase-2 HD 1280x720 terrains, @2x HD AoE2 building/prop/tree sprites,
// @2x HD outline-free living actors & species workers, dynamic Era/Wonder progression, GPU lighting/water
// shaders, and independent crisp HiDPI DOM overlay labels (ZERO PIXI.Text!).
(function () {
  'use strict';

  window.STARFIRE_WORLD_LAYERS = window.STARFIRE_WORLD_LAYERS || {};

  const VIEW_W = 640;
  const VIEW_H = 360;
  const LEGACY_HINT_SCALE_X = 416 / VIEW_W;
  const LEGACY_HINT_SCALE_Y = 234 / VIEW_H;

  const CORE_DISTRICTS = new Set(['center', 'industry', 'farm', 'quarry', 'river', 'academy']);
  const ALL_DISTRICTS = new Set(['center', 'industry', 'farm', 'quarry', 'river', 'academy', 'ocean']);
  const AQUATIC_SPECIES = new Set(['octigoran', 'teuthid', 'carcinid', 'cetacean', 'laminarian']);

  // Strict Dual-Track Aquatic Purity Allowlist (ZERO land sprites may EVER render in Ocean mode!)
  const OCEAN_SAFE_SPRITES = new Set([
    'world_ocean_scene_ocean',
    'aoe_o_hearth', 'aoe_o_e1_hut', 'aoe_o_e1_hall', 'aoe_o_e1_granary', 'aoe_o_e1_workshop',
    'aoe_o_e2_house', 'aoe_o_e2_villa', 'aoe_o_e2_temple', 'aoe_o_e2_market', 'aoe_o_e2_foundry',
    'aoe_o_e2_turbine', 'aoe_o_e2_port', 'aoe_o_e3_insula', 'aoe_o_e3_academy', 'aoe_o_e3_fortress',
    'aoe_o_e3_furnace', 'aoe_o_e3_mine', 'aoe_o_wonder_1', 'aoe_o_wonder_2', 'aoe_o_wonder_3',
    'aoe_o_wall_ne', 'aoe_o_wall_nw', 'aoe_o_gate_ne', 'aoe_o_gate_nw', 'aoe_o_tower', 'aoe_o_conduit',
    'aoe_o_coral_1', 'aoe_o_coral_2', 'aoe_o_kelp_1', 'aoe_o_kelp_2', 'aoe_o_grove_1', 'aoe_o_grove_2',
    'aoe_o_cleared_1', 'aoe_o_map_city_1', 'aoe_o_map_city_2', 'aoe_o_map_city_3',
    'spr_bronze_sub_pod', 'spr_iron_sub_freighter', 'spr_ocean_convoy',
    'spr_jelly_glow', 'spr_reef_fish', 'spr_sea_prey', 'spr_raider_ocean', 'spr_pest_urchin',
    'octigoran', 'teuthid', 'carcinid', 'cetacean', 'laminarian',
    'hd_cit_octigoran', 'hd_cit_teuthid', 'hd_cit_carcinid', 'hd_cit_cetacean', 'hd_cit_laminarian',
    'hd_prop_sub_bronze', 'hd_prop_sub_iron', 'hd_prop_ocean_convoy',
    'hd_prop_jelly', 'hd_prop_reef_fish', 'hd_prop_sea_ray', 'hd_prop_raider_ocean'
  ]);

  const OCEAN_BUOYS = [
    { x: 305, y: 162 }, { x: 392, y: 148 }, { x: 488, y: 164 }, { x: 566, y: 198 },
    { x: 266, y: 258 }, { x: 362, y: 294 }, { x: 468, y: 322 }
  ];

  const OCEAN_LAND_LIGHTHOUSE_BASE = { x: 126, y: 132 };
  const OCEAN_LAND_LIGHTHOUSE_CROWN = { x: 126, y: 88 };
  const OCEAN_LAND_DOCKHOUSE_POS = { x: 196, y: 194 };

  const OCEAN_SEA_LIGHTHOUSE_BASE = { x: 128, y: 126 };
  const OCEAN_SEA_LIGHTHOUSE_CROWN = { x: 128, y: 80 };
  const OCEAN_SEA_DOCKHOUSE_POS = { x: 214, y: 204 };

  // Dynamic callbacks supplied by world_manager.js (or standalone harness)
  let bridgeCallbacks = {
    onZoneAction: null,
    onHoverChange: null,
    onZoneChange: null,
    onEnterZone: null,
    onExitOverview: null,
    onLockedZoneClick: null
  };

  let mounted = null;
  let mountSerial = 0;

  // =========================================================================
  // 1. Utility & State Helpers
  // =========================================================================
  function clamp(v, min, max) {
    return v < min ? min : (v > max ? max : v);
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function detectIsOcean(state, profile) {
    if (profile && (profile.isAquatic || profile.isOcean || profile.theme === 'ocean')) return true;
    if (state && state.origin) {
      if (state.origin.habitat === 'ocean') return true;
      if (AQUATIC_SPECIES.has(state.origin.speciesId)) return true;
    }
    if (state && state.isOcean) return true;
    return false;
  }

  function getEra(state, meta) {
    const raw = (state && state.era) || (meta && meta.era) || 1;
    return clamp(Math.floor(Number(raw) || 1), 1, 3);
  }

  function getSeasonProgress(meta, state) {
    const m = (meta && meta.viewData && typeof meta.viewData === 'object') ? meta.viewData : (meta || {});
    if (typeof m.seasonProgress === 'number' && isFinite(m.seasonProgress)) {
      return ((m.seasonProgress % 4) + 4) % 4;
    }
    if (state && typeof state.seasonProgress === 'number' && isFinite(state.seasonProgress)) {
      return ((state.seasonProgress % 4) + 4) % 4;
    }
    if (m.season && m.season.id) {
      const map = { spring: 0.5, summer: 1.5, autumn: 2.5, winter: 3.5 };
      if (map[m.season.id] !== undefined) return map[m.season.id];
    }
    if (state && state.season && state.season.id) {
      const map = { spring: 0.5, summer: 1.5, autumn: 2.5, winter: 3.5 };
      if (map[state.season.id] !== undefined) return map[state.season.id];
    }
    return 1.35;
  }

  function getBadgesVisible(meta) {
    if (!meta) return true;
    if (meta.badgesVisible === false) return false;
    if (meta.viewData && meta.viewData.badgesVisible === false) return false;
    return true;
  }

  function resolveSpeciesKey(state, profile, isOcean) {
    const rawId = (state && state.origin && state.origin.speciesId)
      || (profile && profile.speciesId)
      || '';
    if (isOcean) {
      if (AQUATIC_SPECIES.has(rawId)) return rawId;
      return 'octigoran';
    }
    if (rawId && !AQUATIC_SPECIES.has(rawId)) return rawId;
    return 'homo_sapiens';
  }

  function resolveActorKey(core, rawKey, isOcean) {
    if (core && core.assets && typeof core.assets.resolveHdActorKey === 'function') {
      return core.assets.resolveHdActorKey(rawKey, isOcean);
    }
    return rawKey;
  }

  function computeTargetScale(core, key, tex, targetH, fallbackH) {
    const fm = core && core.assets && typeof core.assets.getFrameMeta === 'function'
      ? core.assets.getFrameMeta(key)
      : null;
    const h = (fm && fm.origH) || (tex && tex.orig && tex.orig.height) || (tex && tex.height) || fallbackH || 32;
    return targetH / Math.max(1, h);
  }

  function getBldCount(state, id) {
    if (!state || !state.buildings) return 0;
    return Math.max(0, Math.floor(Number(state.buildings[id]) || 0));
  }

  function isOceanSafeKey(key) {
    if (!key) return false;
    if (OCEAN_SAFE_SPRITES.has(key)) return true;
    if (key.indexOf('_ocean.webp') >= 0) return true;
    return false;
  }

  function getSafeTexture(core, key, isOcean) {
    if (!core || !core.assets || !key) return null;
    if (isOcean && !isOceanSafeKey(key)) return null;
    const tex = core.assets.getTexture(key);
    if (tex && tex.baseTexture && tex.baseTexture.valid) {
      const PIXI = core.PIXI || window.PIXI;
      if (PIXI && PIXI.SCALE_MODES && tex.baseTexture.scaleMode !== PIXI.SCALE_MODES.LINEAR) {
        tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
      }
      return tex;
    }
    return null;
  }

  function applySpriteAnchor(core, sprite, key, fallbackX, fallbackY) {
    const fm = core && core.assets && typeof core.assets.getFrameMeta === 'function'
      ? core.assets.getFrameMeta(key)
      : null;
    if (fm && typeof fm.anchorX === 'number' && typeof fm.anchorY === 'number') {
      sprite.anchor.set(fm.anchorX, fm.anchorY);
    } else {
      sprite.anchor.set(
        typeof fallbackX === 'number' ? fallbackX : 0.5,
        typeof fallbackY === 'number' ? fallbackY : 0.84
      );
    }
  }

  function destroyNodeSafely(node) {
    if (!node || node.destroyed) return;
    if (node.filters) node.filters = null;
    if (node.children && node.children.length > 0) {
      const kids = node.children.slice();
      for (let i = 0; i < kids.length; i++) {
        destroyNodeSafely(kids[i]);
      }
    }
    try {
      node.destroy({ children: false, texture: false, baseTexture: false });
    } catch (_) { /* ignore */ }
  }

  function screenToClient(core, sx, sy) {
    if (core && core.view && typeof core.view.getBoundingClientRect === 'function') {
      const r = core.view.getBoundingClientRect();
      if (r.width > 0 && r.height > 0) {
        return {
          clientX: r.left + (sx / VIEW_W) * r.width,
          clientY: r.top + (sy / VIEW_H) * r.height
        };
      }
    }
    return { clientX: sx, clientY: sy };
  }

  function getBgKey(subId, isOcean) {
    if (subId === 'ocean') {
      return isOcean ? 'world_ocean_scene_ocean' : 'world_ocean_scene_land';
    }
    return './assets/maps/district_' + subId + '_' + (isOcean ? 'ocean' : 'land') + '.webp';
  }

  function toEngineHintCoords(subId, sx, sy) {
    // world_manager.js maps district (subId !== 'ocean') hint coords from 416x234 -> 640x360;
    // pre-scale cleanly so floating reward hints land at the exact 640x360 hotspot coordinates!
    if (subId !== 'ocean') {
      return {
        x: Math.round(clamp(sx, 20, VIEW_W - 20) * LEGACY_HINT_SCALE_X),
        y: Math.round(clamp(sy, 20, VIEW_H - 20) * LEGACY_HINT_SCALE_Y)
      };
    }
    return { x: Math.round(sx), y: Math.round(sy) };
  }

  function emitHover(m, info, clientX, clientY, sig) {
    if (!m) return;
    const nextSig = info ? (sig || (info.kind + ':' + info.id)) : '';
    if (nextSig === m.lastHoverSig) return;
    m.lastHoverSig = nextSig;
    if (typeof bridgeCallbacks.onHoverChange === 'function') {
      bridgeCallbacks.onHoverChange(info || null, clientX, clientY);
    }
  }

  function dispatchZoneAction(m, zoneId, actionId, payload) {
    const fn = bridgeCallbacks.onZoneAction || (m && m.core && m.core.onZoneAction);
    if (typeof fn === 'function') {
      fn(zoneId, actionId, payload || {});
      return true;
    }
    return false;
  }

  // =========================================================================
  // 2. Procedural Ground Fallbacks (shown only while .webp streams in)
  // =========================================================================
  function drawDistrictFallback(gfx, subId, isOcean) {
    gfx.clear();
    if (isOcean) {
      gfx.beginFill(0x0b2a3e, 1);
      gfx.drawRect(0, 0, VIEW_W, VIEW_H);
      gfx.endFill();
      gfx.beginFill(0x164e63, 0.55);
      gfx.drawEllipse(320, 195, 220, 115);
      gfx.endFill();
      if (subId === 'center') {
        gfx.beginFill(0x28677e, 0.65);
        gfx.drawEllipse(320, 220, 130, 76);
        gfx.drawRect(220, 44, 200, 56);
        gfx.endFill();
      } else if (subId === 'river' || subId === 'ocean') {
        gfx.beginFill(0x082032, 0.9);
        gfx.drawPolygon([300, 360, 640, 140, 640, 360]);
        gfx.endFill();
      }
    } else {
      const baseHex = subId === 'quarry' ? 0xb79972
        : (subId === 'academy' ? 0xd9cdb3
        : (subId === 'ocean' ? 0x165a8a : 0x9b8f55));
      gfx.beginFill(baseHex, 1);
      gfx.drawRect(0, 0, VIEW_W, VIEW_H);
      gfx.endFill();
      if (subId === 'center') {
        gfx.beginFill(0xcfc2a4, 0.85);
        gfx.drawEllipse(320, 220, 130, 78);
        gfx.drawRect(220, 44, 200, 56);
        gfx.endFill();
      } else if (subId === 'farm') {
        gfx.beginFill(0x2da6c7, 0.9);
        gfx.drawPolygon([305, 0, 370, 0, 640, 152, 640, 195]);
        gfx.endFill();
      } else if (subId === 'river') {
        gfx.beginFill(0x2ca0c4, 0.95);
        gfx.drawPolygon([260, 360, 640, 145, 640, 360]);
        gfx.endFill();
      }
    }
  }

  // =========================================================================
  // 3. Layer 4 Interior Doorway Portals (HiDPI DOM Pills + Diegetic Floor Arch)
  // =========================================================================
  function computeDoorways(subId, state, profile) {
    const isOcean = detectIsOcean(state, profile);
    const era = getEra(state);
    const b = (state && state.buildings) || {};
    const list = [];

    if (subId === 'center') {
      const totalHome = (b.housing || 0) + (b.mansion || 0);
      const hasHallUpgrade = era >= 2 || totalHome > 0 || (b.culture || 0) > 0 || (b.sun_temple || 0) > 0;
      list.push({
        id: 'door_hall',
        interiorId: 'hall',
        x: 320,
        y: isOcean ? 186 : 204,
        labelY: isOcean ? 194 : 212,
        labelAlign: 'top',
        unlocked: true,
        label: hasHallUpgrade
          ? (isOcean ? '进入潮汐议厅 ↘' : '进入议事大殿 ↘')
          : (isOcean ? '进入潮汐议环 ↘' : '进入议事火塘 ↘'),
        title: hasHallUpgrade
          ? (isOcean ? '潮汐议厅 · 室内特写' : '议事大殿 · 室内特写')
          : (isOcean ? '浅礁潮汐议环 · 室内特写' : '议事火塘 · 室内特写'),
        desc: isOcean
          ? '潜入主礁议厅内部，召集群落议事并鼓舞族群士气。'
          : '步入中枢议事内部，召集群落议事并振奋营建士气。'
      });

      if (era < 3 && (b.library || 0) > 0) {
        list.push({
          id: 'door_library_academy',
          interiorId: 'academy',
          x: isOcean ? 524 : 502,
          y: isOcean ? 156 : 96,
          labelY: isOcean ? 104 : 42,
          labelAlign: 'bottom',
          unlocked: true,
          label: isOcean ? '进入博物室 ↘' : '进入藏书馆 ↘',
          title: isOcean ? '深海博物室 · 室内特写' : '藏书馆 · 室内特写',
          desc: isOcean
            ? '进入声纹博物典藏室内，查阅海盆海图与深海典籍。'
            : '进入典籍书库内部，翻阅泥板卷轴并激发学术灵感。'
        });
      }
    } else if (subId === 'industry') {
      const hasSmelter = (b.smelter || 0) > 0 || (b.glass_foundry || 0) > 0 || (b.steam_boiler || 0) > 0;
      const hasWorkshop = (b.workshop || 0) > 0;
      if (hasSmelter || hasWorkshop) {
        const dx = hasSmelter ? (isOcean ? 332 : 312) : (isOcean ? 266 : 212);
        const dy = hasSmelter ? (isOcean ? 156 : 158) : (isOcean ? 186 : 194);
        list.push({
          id: 'door_forge',
          interiorId: 'forge',
          x: dx,
          y: dy,
          labelY: dy + 10,
          labelAlign: 'top',
          unlocked: true,
          label: isOcean ? '进入热液熔铸室 ↘' : '进入冶炼车间 ↘',
          title: isOcean ? '深海热液熔铸室 · 室内特写' : '冶炼高炉车间 · 室内特写',
          desc: isOcean
            ? '进入高压热液熔铸室内，调控热流增压精炼矿砂。'
            : '进入冶炼车间内部，亲手鼓风提温加速金属铸造。'
        });
      }
    } else if (subId === 'river') {
      const hasWharf = (b.harbor_wharf || 0) > 0;
      const hasMarket = (b.market || 0) > 0 || (b.treasury_bank || 0) > 0;
      if (hasWharf || hasMarket) {
        const dx = hasWharf ? (isOcean ? 286 : 276) : (isOcean ? 204 : 198);
        const dy = hasWharf ? 184 : (isOcean ? 220 : 224);
        list.push({
          id: 'door_harbor',
          interiorId: 'harbor',
          x: dx,
          y: dy,
          labelY: hasWharf ? (isOcean ? 130 : 128) : (dy - 54),
          labelAlign: 'bottom',
          unlocked: true,
          label: isOcean ? '进入洋流贸易总署 ↘' : '进入港务大厅 ↘',
          title: isOcean ? '洋流贸易总署 · 室内特写' : '商栈港务大厅 · 室内特写',
          desc: isOcean
            ? '进入洋流贸易总署内部，核验货账并调度远洋货艇。'
            : '进入商栈港务大厅内部，核验账簿并调拨商贸货箱。'
        });
      }
    } else if (subId === 'academy') {
      const hasAcademyBld = (b.library || 0) > 0 || (b.observatory || 0) > 0 || (b.printing_hall || 0) > 0;
      if (hasAcademyBld) {
        list.push({
          id: 'door_academy',
          interiorId: 'academy',
          x: 320,
          y: isOcean ? 146 : 140,
          labelY: isOcean ? 156 : 150,
          labelAlign: 'top',
          unlocked: true,
          label: isOcean ? '进入星声博物院 ↘' : '进入帝国学院 ↘',
          title: isOcean ? '星声博物院大厅 · 室内特写' : '帝国学院大厅 · 室内特写',
          desc: isOcean
            ? '步入深海星声博物院内部，校准声纹星盘并研读珍藏典籍。'
            : '步入帝国学院大厅内部，翻阅典籍并校准精密星盘仪器。'
        });
      }
    } else if (subId === 'ocean') {
      const hasOceanHarbor = (b.harbor_wharf || 0) > 0 || (b.market || 0) > 0 || (b.treasury_bank || 0) > 0;
      if (hasOceanHarbor) {
        const dockPos = isOcean ? OCEAN_SEA_DOCKHOUSE_POS : OCEAN_LAND_DOCKHOUSE_POS;
        list.push({
          id: 'door_ocean_harbor',
          interiorId: 'harbor',
          x: dockPos.x,
          y: dockPos.y + 10,
          labelY: isOcean ? 156 : 148,
          labelAlign: 'bottom',
          unlocked: true,
          label: isOcean ? '进入洋流贸易总署 ↘' : '进入港务大厅 ↘',
          title: isOcean ? '洋流贸易总署 · 室内特写' : '海港港务大厅 · 室内特写',
          desc: isOcean
            ? '由礁台航站直接进入洋流贸易总署内部，调度洋流商队与账目。'
            : '由海港石屋直接进入港务大厅内部，核验海贸货账与船运清单。'
        });
      }
    }

    return list;
  }

  function triggerDoorwayClick(m, core, portal) {
    if (!portal || !portal.unlocked) return false;
    const isOcean = m.isOcean;

    if (m.transitioning) {
      return { handled: true, dispatched: true, action: 'enter_interior', interiorId: portal.interiorId, busy: true };
    }
    m.transitioning = true;

    const burstCol = isOcean ? 0x38bdf8 : 0xfbbf24;
    const hintCol = isOcean ? '#67e8f9' : '#fef08a';
    core.spawnClickBurst(portal.x, portal.y, burstCol, 14, true);
    core.spawnFloatingHint(portal.label, portal.x, portal.y - 22, hintCol, true);

    core.startCloudZoomTransition('in', function () {
      if (m) m.transitioning = false;
      const worldApi = window.STARFIRE_WORLD || window.STARFIRE_CIV_SCENE;
      if (worldApi && typeof worldApi.setLayer === 'function') {
        worldApi.setLayer('interior', portal.interiorId);
      }
    }, { isOcean: isOcean, duration: 0.45 });

    return {
      handled: true,
      dispatched: true,
      action: 'enter_interior',
      layer: 'interior',
      subId: portal.interiorId,
      interiorId: portal.interiorId
    };
  }

  // =========================================================================
  // 4. Pixel-Verified Option-A AoE2 Layouts for All 7 Districts (640x360)
  // =========================================================================
  function computeStateSignature(subId, state, isOcean, era) {
    const b = (state && state.buildings) || {};
    const w = (state && state.wonders) || {};
    const t = (state && state.techs) || {};
    const pop = Math.max(1, Math.floor((state && typeof state.pop === 'number') ? state.pop : 1));
    const workerTarget = subId === 'ocean'
      ? clamp(Math.min(pop, 3), 1, 3)
      : clamp(Math.min(pop, Math.max(1, Math.floor(2 + pop / 6))), 1, 9);
    const raidOn = !!(state && state.raid && state.raid.active);
    const spKey = resolveSpeciesKey(state, null, isOcean);
    const keys = [
      'housing', 'mansion', 'farm', 'granary', 'shed', 'workshop', 'market',
      'metal_mine', 'smelter', 'library', 'lumber_camp', 'quarry_pit',
      'hunting_camp', 'pasture', 'weaver', 'irrigation', 'culture', 'fortress',
      'treasury_bank', 'harbor_wharf', 'sun_temple', 'coal_mine', 'watermill',
      'observatory', 'printing_hall', 'glass_foundry', 'steam_boiler'
    ];
    let bSig = '';
    for (let i = 0; i < keys.length; i++) {
      bSig += (b[keys[i]] || 0) + ',';
    }
    const wTechSig = [
      t.megalith_plan ? 1 : 0,
      t.ziggurat_blueprint ? 1 : 0,
      t.iron_wonder_blueprint ? 1 : 0
    ].join('');
    return [
      subId, isOcean ? 'O' : 'L', era, spKey, workerTarget, raidOn ? 1 : 0,
      w.stone || 0, w.bronze || 0, w.iron || 0, wTechSig, bSig
    ].join('|');
  }

  function buildDistrictBlueprint(subId, state, isOcean, era) {
    const structures = [];
    const hotspots = [];
    const waypoints = [];
    const w = (state && state.wonders) || {};
    const techs = (state && state.techs) || {};

    function addStruct(cfg) {
      structures.push(Object.assign({
        scale: 0.88,
        shadowRx: 28,
        shadowRy: 11,
        sortY: cfg.y,
        alpha: 1.0,
        onNaturalGround: false
      }, cfg));
    }

    function addHotspot(cfg) {
      hotspots.push(Object.assign({
        hitR: 32,
        showTag: false,
        tagText: '',
        tagX: cfg.x,
        tagY: cfg.y - 36,
        tagAlign: 'bottom',
        badge: '',
        badgeTone: ''
      }, cfg));
    }

    if (subId === 'center') {
      // --- Northern Wonder Terrace (strict 2:1 diamond terraces; zero spoiler before wonder tech or build) ---
      const wDefs = isOcean
        ? [
            {
              wk: 'stone', stage: w.stone || 0,
              x: 258, y: 44, scale: 0.54,
              key: 'aoe_o_wonder_1',
              name: '潮汐巨环奇观'
            },
            {
              wk: 'bronze', stage: w.bronze || 0,
              x: 320, y: 60, scale: 0.58,
              key: 'aoe_o_wonder_2',
              name: '珊瑚神殿奇观'
            },
            {
              wk: 'iron', stage: w.iron || 0,
              x: 382, y: 44, scale: 0.54,
              key: 'aoe_o_wonder_3',
              name: '深海晶穹圣殿'
            }
          ]
        : [
            {
              wk: 'stone', stage: w.stone || 0,
              x: 268, y: 72, scale: 0.56,
              key: 'aoe_wonder_stone',
              name: '巨石星阵奇观'
            },
            {
              wk: 'bronze', stage: w.bronze || 0,
              x: 320, y: 56, scale: 0.62,
              key: 'aoe_wonder_bronze',
              name: '青铜太阳阶塔'
            },
            {
              wk: 'iron', stage: w.iron || 0,
              x: 372, y: 72, scale: 0.56,
              key: 'aoe_wonder_citadel',
              name: '钢铁星辉穹殿'
            }
          ];
      let anyWonder = false;
      for (let i = 0; i < wDefs.length; i++) {
        const wd = wDefs[i];
        if (wd.stage >= 1) {
          anyWonder = true;
          addStruct({
            id: 'wonder_' + wd.wk,
            spriteKey: wd.key,
            x: wd.x,
            y: wd.y,
            scale: wd.scale,
            shadowRx: 26,
            shadowRy: 9,
            isWonder: true,
            onNaturalGround: false,
            wonderStage: wd.stage,
            completed: wd.stage >= 4,
            alpha: wd.stage >= 4 ? 1.0 : 0.86
          });
        }
      }
      const hasWonderTech = !!(techs.megalith_plan || techs.ziggurat_blueprint || techs.iron_wonder_blueprint);
      if (anyWonder || hasWonderTech) {
        addHotspot({
          id: 'hs_wonder_terrace',
          actionId: 'inspect_wonder',
          x: 320,
          y: isOcean ? 48 : 64,
          hitR: 54,
          showTag: true,
          tagText: isOcean ? '圣礁奇观台' : '奇观圣台',
          tagX: 320,
          tagY: isOcean ? 8 : 10,
          tagAlign: 'top',
          title: isOcean ? '圣礁奇观高台' : '文明奇观圣台',
          tag: anyWonder ? '奇观圣地' : '圣基高台',
          desc: anyWonder
            ? (isOcean ? '瞻仰屹立于北礁高台的深海奇观群，汲取潮汐铭典灵感。' : '瞻仰屹立于北侧圣台的文明奇观，汲取厚重知识灵感。')
            : (isOcean ? '北侧玄武高台已勘定奇观基座，勘测可获基础礁石补给。' : '北侧石砌高台已勘定奇观圣基，勘测可获石料与知识启发。'),
          extra: '点击瞻仰 / 勘测奇观台'
        });
      }

      // --- Centerpiece Main Hall / Tribal Hearth (Day 1 = lone camp hearth; upgrades once homes/culture/temple built) ---
      const totalHome = getBldCount(state, 'housing') + getBldCount(state, 'mansion');
      const hasHallUpgrade = era >= 2 || totalHome > 0 || getBldCount(state, 'culture') > 0 || getBldCount(state, 'sun_temple') > 0;
      const hallY = isOcean ? 178 : 196;

      if (!hasHallUpgrade) {
        addStruct({
          id: 'center_hall',
          spriteKey: isOcean ? 'aoe_o_hearth' : 'aoe_camp_hearth',
          x: 320,
          y: hallY,
          scale: isOcean ? 0.78 : 0.82,
          shadowRx: 24,
          shadowRy: 10,
          isHall: true,
          isHearth: true,
          onNaturalGround: false
        });
        addHotspot({
          id: 'hs_stoke_center',
          actionId: 'stoke_center',
          x: 320,
          y: hallY - 12,
          hitR: 34,
          showTag: true,
          tagText: isOcean ? '浅礁热泉' : '部落火塘',
          tagX: 320,
          tagY: hallY - 46,
          tagAlign: 'bottom',
          title: isOcean ? '浅礁部落热泉' : '部落营地火塘',
          tag: isOcean ? '聚落核心' : '薪火核心',
          desc: isOcean
            ? '疏通浅礁暖泉核心，提振族群干劲并采集基础藻粮。'
            : '添柴旺火凝聚部落人心，提振营建干劲并筹集食源。',
          extra: '点击振奋民心 · 点击入口标签步入室内'
        });
      } else {
        let hallKey;
        let hallScale;
        if (isOcean) {
          hallKey = era <= 1 ? 'aoe_o_e1_hall' : (era === 2 ? 'aoe_o_e2_villa' : 'aoe_o_e2_temple');
          hallScale = 0.82;
        } else {
          hallKey = era <= 1 ? 'aoe_e1_longhouse' : (era === 2 ? 'aoe_e2_villa' : 'aoe_e2_temple');
          hallScale = 0.86;
        }
        addStruct({
          id: 'center_hall',
          spriteKey: hallKey,
          x: 320,
          y: hallY,
          scale: hallScale,
          shadowRx: 36,
          shadowRy: 14,
          isHall: true,
          onNaturalGround: false
        });
        addHotspot({
          id: 'hs_stoke_center',
          actionId: 'stoke_center',
          x: 320,
          y: hallY - 18,
          hitR: 34,
          showTag: false,
          title: isOcean ? '主礁议事圣殿' : '中枢议事大殿',
          tag: isOcean ? '中枢政务' : '文明中枢',
          desc: isOcean
            ? '疏通主礁热泉核心，提振全礁族群生产干劲与粮产补给。'
            : '振奋主城中枢民心，提升全城生产干劲并筹集粮饷补给。',
          extra: '点击振奋民心 · 点击入口标签步入室内'
        });

        // --- Central Hearth / Festival Plaza Ring (appears south of Main Hall once hall upgrades) ---
        const hearthY = isOcean ? 228 : 248;
        addStruct({
          id: 'center_hearth',
          spriteKey: isOcean ? 'aoe_o_hearth' : 'aoe_camp_hearth',
          x: 320,
          y: hearthY,
          scale: isOcean ? 0.70 : 0.74,
          shadowRx: 20,
          shadowRy: 8,
          isHearth: true,
          onNaturalGround: false
        });
        addHotspot({
          id: 'hs_festival',
          actionId: 'hold_festival',
          x: 320,
          y: hearthY,
          hitR: 28,
          showTag: true,
          tagText: isOcean ? '潮汐庆典坛' : '庆典火塘',
          tagX: 320,
          tagY: hearthY + 22,
          tagAlign: 'top',
          title: isOcean ? '主礁潮汐庆典广场' : '中枢广场 · 文明火塘',
          tag: '士气欢庆',
          desc: isOcean
            ? '在发光珍珠喷泉广场举办潮汐欢庆盛典，大幅提振族群士气！'
            : '在中央石砖广场燃旺圣火举办庆典，提振全城居民士气！',
          extra: '点击举办庆典（士气 +5%）'
        });
      }

      // --- West Plaza Market (STRICTLY built-only: market > 0) ---
      if (getBldCount(state, 'market') > 0) {
        const mktKey = isOcean ? 'aoe_o_e2_market' : (era <= 1 ? 'aoe_pavilion_tent' : 'aoe_e2_market');
        const mktX = isOcean ? 158 : 242;
        const mktY = isOcean ? 192 : 218;
        addStruct({
          id: 'center_market',
          spriteKey: mktKey,
          x: mktX,
          y: mktY,
          scale: isOcean ? 0.76 : (mktKey.indexOf('market') >= 0 ? 0.76 : 0.80),
          shadowRx: 32,
          shadowRy: 12,
          onNaturalGround: isOcean
        });
        addHotspot({
          id: 'hs_center_market',
          actionId: 'visit_market',
          x: mktX,
          y: mktY - 12,
          hitR: 32,
          showTag: true,
          tagText: isOcean ? '珠贝市集' : '中枢集市',
          tagX: mktX,
          tagY: mktY - 50,
          tagAlign: 'bottom',
          title: isOcean ? '浅礁珠贝交易市集' : '中枢繁华集市',
          tag: '商贸巡访',
          desc: isOcean
            ? '巡访珊瑚廊市易货商摊，征收珠贝贸易收益或交换藻粮。'
            : '巡访中枢集市商铺摊位，收取商贸税收或调剂食源物资。',
          extra: '点击巡访集市'
        });
      }

      // --- East Plaza Artisan Craft Bench (STRICTLY built-only: workshop > 0 || weaver > 0) ---
      if (getBldCount(state, 'workshop') > 0 || getBldCount(state, 'weaver') > 0) {
        const craftX = isOcean ? 478 : 398;
        const craftY = isOcean ? 192 : 218;
        addStruct({
          id: 'center_craft',
          spriteKey: isOcean ? 'aoe_o_e1_workshop' : 'aoe_e1_workshop',
          x: craftX,
          y: craftY,
          scale: isOcean ? 0.78 : 0.76,
          shadowRx: 26,
          shadowRy: 10,
          onNaturalGround: isOcean
        });
        addHotspot({
          id: 'hs_center_craft',
          actionId: 'craft_bench',
          x: craftX,
          y: craftY - 10,
          hitR: 32,
          showTag: true,
          tagText: isOcean ? '匠作礁台' : '百工器作',
          tagX: craftX,
          tagY: craftY - 46,
          tagAlign: 'bottom',
          title: isOcean ? '中枢匠作工台' : '中枢百工器作坊',
          tag: '工坊加速',
          desc: isOcean
            ? '整备礁石刻刀与贝壳模具，提升手工作坊效率并采收巨藻建材。'
            : '整备器作案台与工具，提升工坊产能并筹集优质建材。',
          extra: '点击整备工坊（+25%效率）'
        });
      }

      // --- NE Treasury / Pre-Era-3 Library Hall (STRICTLY built-only: treasury_bank > 0 || (era < 3 && library > 0)) ---
      const hasTreasury = getBldCount(state, 'treasury_bank') > 0;
      const hasCenterLibrary = era < 3 && getBldCount(state, 'library') > 0;
      if (hasTreasury || hasCenterLibrary) {
        const taxKey = isOcean
          ? (era >= 3 ? 'aoe_o_e3_insula' : (era === 2 ? 'aoe_o_e2_villa' : 'aoe_o_e1_hall'))
          : (era >= 3 ? 'aoe_e3_insula' : (era === 2 ? 'aoe_e2_villa' : 'aoe_e1_longhouse'));
        const taxX = isOcean ? 524 : 502;
        const taxY = isOcean ? 148 : 90;
        addStruct({
          id: 'center_tax_hall',
          spriteKey: taxKey,
          x: taxX,
          y: taxY,
          scale: isOcean ? 0.72 : 0.80,
          shadowRx: 26,
          shadowRy: 10,
          onNaturalGround: true
        });
        if (hasTreasury) {
          addHotspot({
            id: 'hs_center_tax',
            actionId: 'collect_tax',
            x: taxX,
            y: taxY - 12,
            hitR: 30,
            showTag: !hasCenterLibrary,
            tagText: isOcean ? '珠贝税署' : '国库税署',
            tagX: taxX,
            tagY: taxY - 50,
            tagAlign: 'bottom',
            title: isOcean ? '深海税署与金库' : '城邦税署与国库',
            tag: '税关巡查',
            desc: isOcean
              ? '核验礁邦税账与珠贝库藏，按族群规模即时结算一笔国库收益。'
              : '巡查税关与账目簿册，按城邦人口规模即时征收一笔国库税收。',
            extra: '点击巡查税关'
          });
        }
      }

      // --- Dynamic Outer Residences (STRICTLY built-only: 0 homes when totalHome === 0!) ---
      const houseSlots = isOcean
        ? [
            { x: 112, y: 146, s: 0.74 },
            { x: 274, y: 294, s: 0.74 },
            { x: 366, y: 294, s: 0.74 },
            { x: 120, y: 236, s: 0.74 },
            { x: 524, y: 232, s: 0.74 }
          ]
        : [
            { x: 140, y: 90,  s: 0.76 },
            { x: 104, y: 214, s: 0.80 },
            { x: 536, y: 214, s: 0.80 },
            { x: 226, y: 322, s: 0.76 },
            { x: 414, y: 322, s: 0.76 }
          ];
      const homeCount = totalHome <= 0 ? 0 : clamp(Math.ceil(totalHome / 2), 1, houseSlots.length);
      for (let i = 0; i < homeCount; i++) {
        const sl = houseSlots[i];
        let hk;
        if (isOcean) {
          hk = era <= 1 ? 'aoe_o_e1_hut'
            : (era === 2 ? (i % 2 === 0 ? 'aoe_o_e2_house' : 'aoe_o_e2_villa')
            : (i % 2 === 0 ? 'aoe_o_e3_insula' : 'aoe_o_e2_villa'));
        } else {
          hk = era <= 1 ? 'aoe_e1_hut'
            : (era === 2 ? (i % 2 === 0 ? 'aoe_e2_house' : 'aoe_e2_villa')
            : (i % 2 === 0 ? 'aoe_e3_insula' : 'aoe_e2_villa'));
        }
        addStruct({
          id: 'center_home_' + i,
          spriteKey: hk,
          x: sl.x,
          y: sl.y,
          scale: hk.indexOf('insula') >= 0 ? sl.s * 0.86 : sl.s,
          shadowRx: 24,
          shadowRy: 9,
          onNaturalGround: true
        });
      }

      if (!hasHallUpgrade) {
        if (isOcean) {
          waypoints.push(
            { x: 292, y: 188, work: true, kind: 'hearth' },
            { x: 348, y: 188, work: true, kind: 'hearth' },
            { x: 320, y: 206, work: false }
          );
        } else {
          waypoints.push(
            { x: 294, y: 206, work: true, kind: 'hearth' },
            { x: 346, y: 206, work: true, kind: 'hearth' },
            { x: 320, y: 224, work: false }
          );
        }
      } else if (isOcean) {
        waypoints.push(
          { x: 266, y: 184, work: true, kind: 'craft' },
          { x: 374, y: 184, work: true, kind: 'craft' },
          { x: 320, y: 208, work: true, kind: 'hearth' },
          { x: 282, y: 156, work: false },
          { x: 358, y: 156, work: true, kind: 'craft' },
          { x: 206, y: 218, work: true, kind: 'craft' },
          { x: 434, y: 218, work: true, kind: 'craft' },
          { x: 320, y: 272, work: false }
        );
      } else {
        waypoints.push(
          { x: 280, y: 218, work: true, kind: 'craft' },
          { x: 360, y: 218, work: true, kind: 'craft' },
          { x: 320, y: 266, work: true, kind: 'hearth' },
          { x: 284, y: 184, work: false },
          { x: 356, y: 184, work: true, kind: 'craft' },
          { x: 212, y: 158, work: false },
          { x: 428, y: 158, work: false },
          { x: 230, y: 266, work: false },
          { x: 410, y: 266, work: false }
        );
      }
    } else if (subId === 'industry') {
      const smelterCnt = getBldCount(state, 'smelter');
      const glassCnt = getBldCount(state, 'glass_foundry');
      const steamCnt = getBldCount(state, 'steam_boiler');
      const smelterTotal = smelterCnt + glassCnt + steamCnt;
      const workshopCnt = getBldCount(state, 'workshop');
      const weaverCnt = getBldCount(state, 'weaver');
      const lumberCnt = getBldCount(state, 'lumber_camp');
      const shedCnt = getBldCount(state, 'shed');

      // --- Main Smelter / Blast Furnace (STRICTLY built-only: smelter/glass_foundry/steam_boiler > 0) ---
      if (smelterTotal > 0) {
        const mainFurnaceKey = isOcean
          ? (era <= 1 ? 'aoe_o_e1_workshop' : (era === 2 ? 'aoe_o_e2_foundry' : 'aoe_o_e3_furnace'))
          : (era <= 1 ? 'aoe_e1_kiln' : (era === 2 ? 'aoe_e2_foundry' : 'aoe_e3_furnace'));
        const fX = isOcean ? 332 : 312;
        const fY = isOcean ? 148 : 146;
        addStruct({
          id: 'ind_smelter_main',
          spriteKey: mainFurnaceKey,
          x: fX,
          y: fY,
          scale: isOcean ? 0.62 : 0.86,
          shadowRx: isOcean ? 26 : 36,
          shadowRy: isOcean ? 10 : 14,
          onNaturalGround: false,
          smoke: true,
          smokeOx: isOcean ? 0 : -10,
          smokeOy: isOcean ? (era >= 3 ? -46 : -38) : (era >= 3 ? -64 : -52)
        });
        addHotspot({
          id: 'hs_stoke_smelter',
          actionId: 'stoke_smelter',
          x: fX,
          y: fY - 14,
          hitR: 34,
          showTag: true,
          tagText: isOcean ? '热液高炉' : '高炉鼓风',
          tagX: fX,
          tagY: fY - (isOcean ? 50 : 62),
          tagAlign: 'bottom',
          title: isOcean ? '高压热液熔铸核心' : '核心冶炼高炉',
          tag: isOcean ? '热泉增压' : '鼓风旺炉',
          desc: isOcean
            ? '引流深海热泉高压增温，大幅提升金属熔铸速度并采集富矿！'
            : '亲自拉动风箱鼓风提温，加速金属冶炼效率并补充矿料！',
          extra: '点击鼓风增压（冶炼 +15%）'
        });
      }

      // --- West Artisan Workshop (STRICTLY built-only: workshop > 0 || weaver > 0) ---
      if (workshopCnt > 0 || weaverCnt > 0) {
        const wX = isOcean ? 266 : 212;
        const wY = isOcean ? 179 : 186;
        addStruct({
          id: 'ind_workshop',
          spriteKey: isOcean ? 'aoe_o_e1_workshop' : 'aoe_e1_workshop',
          x: wX,
          y: wY,
          scale: isOcean ? 0.66 : 0.84,
          shadowRx: isOcean ? 22 : 28,
          shadowRy: isOcean ? 9 : 11,
          onNaturalGround: false
        });
        addHotspot({
          id: 'hs_ind_craft',
          actionId: 'craft_bench',
          x: wX,
          y: wY - 10,
          hitR: 30,
          showTag: true,
          tagText: isOcean ? '精密礁坊' : '百工工坊',
          tagX: wX,
          tagY: wY - (isOcean ? 38 : 46),
          tagAlign: 'bottom',
          title: isOcean ? '精密贝骨器作礁坊' : '专业化器作工坊',
          tag: '匠作加速',
          desc: isOcean
            ? '检修工具刻槽并整理成品，大幅提升手工作坊制造速度。'
            : '整备工作台与铸模，提升全部手工与工业制造速率。',
          extra: '点击整备工坊（+25%效率）'
        });
      }

      // --- East Secondary Foundry (STRICTLY built-only: smelter + glass + steam >= 2) ---
      if (smelterTotal >= 2) {
        const secKey = isOcean
          ? (era >= 3 ? 'aoe_o_e2_foundry' : 'aoe_o_e1_hall')
          : (era >= 2 ? 'aoe_e2_foundry' : 'aoe_e1_kiln');
        addStruct({
          id: 'ind_foundry_east',
          spriteKey: secKey,
          x: isOcean ? 386 : 424,
          y: isOcean ? 178 : 176,
          scale: isOcean ? 0.62 : 0.84,
          shadowRx: isOcean ? 24 : 34,
          shadowRy: isOcean ? 10 : 12,
          onNaturalGround: false,
          smoke: true,
          steam: steamCnt > 0,
          smokeOx: isOcean ? 2 : 12,
          smokeOy: isOcean ? -40 : -54
        });
      }

      // --- SW Natural Timber / Kelp Gathering Yard (always available; upgrades visually once lumber_camp > 0) ---
      if (isOcean) {
        addStruct({ id: 'ind_kelp_1', spriteKey: 'aoe_o_cleared_1', x: 206, y: 212, scale: 0.92, shadowRx: 16, shadowRy: 6, onNaturalGround: false });
        addStruct({ id: 'ind_kelp_2', spriteKey: 'aoe_o_kelp_2', x: 192, y: 208, scale: 0.48, shadowRx: 10, shadowRy: 4, isFoliage: true, onNaturalGround: false, skipFootpath: true, skipBaseTufts: true });
        addStruct({ id: 'ind_kelp_3', spriteKey: 'aoe_o_coral_1', x: 220, y: 214, scale: 0.44, shadowRx: 10, shadowRy: 4, isFoliage: true, onNaturalGround: false, skipFootpath: true, skipBaseTufts: true });
      } else {
        addStruct({ id: 'ind_logs_1', spriteKey: 'aoe_stump_logs_2', x: 196, y: 254, scale: 0.82, shadowRx: 20, shadowRy: 8, onNaturalGround: false });
        addStruct({ id: 'ind_logs_2', spriteKey: 'aoe_stump_logs_1', x: 224, y: 264, scale: 0.76, shadowRx: 16, shadowRy: 6, onNaturalGround: false, skipFootpath: true });
        if (lumberCnt > 0) {
          addStruct({ id: 'ind_lumber_hut', spriteKey: 'aoe_e1_hut', x: 136, y: 218, scale: 0.76, shadowRx: 20, shadowRy: 8, onNaturalGround: false });
        }
      }
      const lumX = isOcean ? 206 : 196;
      const lumY = isOcean ? 212 : 252;
      addHotspot({
        id: 'hs_gather_industry',
        actionId: 'gather_industry',
        x: lumX,
        y: lumY,
        hitR: 30,
        showTag: true,
        tagText: lumberCnt > 0
          ? (isOcean ? '巨藻材场' : '伐木料场')
          : (isOcean ? '天然巨藻丛' : '原始林木'),
        tagX: lumX,
        tagY: lumY + 24,
        tagAlign: 'top',
        title: lumberCnt > 0
          ? (isOcean ? '巨藻建材堆场' : '原木备料场')
          : (isOcean ? '天然深海巨藻丛' : '原始林木采集点'),
        tag: '建材采收',
        desc: lumberCnt > 0
          ? (isOcean ? '收割并捆扎坚韧的深海巨藻主干，立即补充一批建材储备！' : '装运切锯整齐的优质原木料垛，立即补充一批木材储备！')
          : (isOcean ? '采收天然生长的深海巨藻主干，立即补充基础建材储备。' : '采集林缘自然倒木与枝干，立即补充基础木材储备。'),
        extra: '点击立即采收建材'
      });

      // --- SE Masonry / Basalt Kiln Yard (STRICTLY built-only: smelter > 0 || shed > 0) ---
      if (smelterCnt > 0 || shedCnt > 0) {
        const kilnX = isOcean ? 323 : 416;
        const kilnY = isOcean ? 212 : 256;
        addStruct({
          id: 'ind_masonry_kiln',
          spriteKey: isOcean ? 'aoe_o_e1_hall' : 'aoe_e1_kiln',
          x: kilnX,
          y: kilnY,
          scale: isOcean ? 0.64 : 0.82,
          shadowRx: isOcean ? 22 : 26,
          shadowRy: isOcean ? 9 : 10,
          onNaturalGround: false,
          smoke: !isOcean,
          smokeOx: 0,
          smokeOy: -44
        });
        if (!isOcean) {
          addStruct({
            id: 'ind_masonry_pile',
            spriteKey: 'aoe_bush_rock_1',
            x: 374,
            y: 268,
            scale: 0.82,
            shadowRx: 16,
            shadowRy: 6,
            onNaturalGround: false,
            skipFootpath: true
          });
        }
        addHotspot({
          id: 'hs_pour_masonry',
          actionId: 'pour_masonry',
          x: kilnX,
          y: kilnY - 8,
          hitR: 32,
          showTag: true,
          tagText: isOcean ? '玄武陶台' : '烧砖陶窑',
          tagX: kilnX,
          tagY: kilnY + 22,
          tagAlign: 'top',
          title: isOcean ? '玄武岩浇筑整备台' : '砖石砌料烧制窑',
          tag: '砌料整备',
          desc: isOcean
            ? '整备热液胶结玄武砌料，补充礁石储备并加速工坊营造！'
            : '出窑整备标准烧制砖石，补充石料并加速全城制造效率！',
          extra: '点击整备砌料（石料 + 工坊加速）'
        });
      }

      // --- Extra Storage Shed (STRICTLY built-only: shed > 0 || weaver > 0) ---
      if (shedCnt > 0 || weaverCnt > 0) {
        if (isOcean) {
          addStruct({
            id: 'ind_shed_south',
            spriteKey: 'aoe_o_e1_granary',
            x: 447,
            y: 212,
            scale: 0.62,
            shadowRx: 20,
            shadowRy: 8,
            onNaturalGround: false
          });
        } else if (lumberCnt === 0) {
          addStruct({
            id: 'ind_shed_south',
            spriteKey: 'aoe_e1_granary',
            x: 136,
            y: 218,
            scale: 0.74,
            shadowRx: 22,
            shadowRy: 8,
            onNaturalGround: false
          });
        }
      }

      if (smelterTotal === 0 && workshopCnt === 0 && weaverCnt === 0 && shedCnt === 0) {
        if (isOcean) {
          waypoints.push(
            { x: 228, y: 214, work: true, kind: 'wood' },
            { x: 266, y: 202, work: false },
            { x: 206, y: 230, work: true, kind: 'wood' }
          );
        } else {
          waypoints.push(
            { x: 222, y: 244, work: true, kind: 'wood' },
            { x: 264, y: 236, work: false },
            { x: 186, y: 262, work: true, kind: 'wood' }
          );
        }
      } else if (isOcean) {
        waypoints.push(
          { x: 298, y: 168, work: true, kind: 'forge' },
          { x: 342, y: 176, work: true, kind: 'forge' },
          { x: 318, y: 184, work: false },
          { x: 248, y: 192, work: true, kind: 'craft' },
          { x: 366, y: 204, work: true, kind: 'stone' },
          { x: 274, y: 152, work: true, kind: 'forge' },
          { x: 394, y: 214, work: true, kind: 'wood' }
        );
      } else {
        waypoints.push(
          { x: 256, y: 186, work: true, kind: 'forge' },
          { x: 362, y: 176, work: true, kind: 'forge' },
          { x: 394, y: 204, work: true, kind: 'forge' },
          { x: 222, y: 240, work: true, kind: 'wood' },
          { x: 378, y: 250, work: true, kind: 'stone' },
          { x: 314, y: 216, work: false },
          { x: 272, y: 242, work: true, kind: 'craft' }
        );
      }
    } else if (subId === 'farm') {
      const watermillCount = getBldCount(state, 'watermill');
      const granaryCount = getBldCount(state, 'granary');
      const farmCount = getBldCount(state, 'farm');
      const irrigationCount = getBldCount(state, 'irrigation');

      // --- Primary Windmill / Tidal Turbine (STRICTLY built-only: watermill > 0) ---
      if (watermillCount > 0) {
        const m1X = isOcean ? 206 : 289;
        const m1Y = isOcean ? 152 : 198;
        addStruct({
          id: 'farm_mill_1',
          spriteKey: isOcean ? 'aoe_o_e2_turbine' : 'aoe_e2_windmill',
          x: m1X,
          y: m1Y,
          scale: isOcean ? 0.78 : 0.84,
          shadowRx: 24,
          shadowRy: 9,
          onNaturalGround: true,
          windmill: true
        });
        addHotspot({
          id: 'hs_mill_wheel',
          actionId: 'toggle_mill_wheel',
          x: m1X,
          y: m1Y - 18,
          hitR: 34,
          showTag: true,
          tagText: isOcean ? '潮汐涡轮' : '风车磨坊',
          tagX: m1X,
          tagY: m1Y - 64,
          tagAlign: 'bottom',
          title: isOcean ? '深海潮汐涡轮站' : '谷物风车磨坊',
          tag: '动力传动',
          desc: isOcean
            ? '校准洋流涡轮叶片角度，加速藻粮加工与动力传动（25秒）！'
            : '调紧风车帆布与石磨齿轮，加速农粮研磨与机械传动（25秒）！',
          extra: '点击加速磨坊传动'
        });

        // --- Secondary Windmill / Turbine (STRICTLY built-only: watermill >= 2) ---
        if (watermillCount >= 2) {
          addStruct({
            id: 'farm_mill_2',
            spriteKey: isOcean ? 'aoe_o_e2_turbine' : 'aoe_e2_windmill',
            x: isOcean ? 316 : 213,
            y: isOcean ? 224 : 128,
            scale: isOcean ? 0.76 : 0.80,
            shadowRx: 22,
            shadowRy: 9,
            onNaturalGround: true,
            windmill: true
          });
        }
      }

      // --- Primary & Secondary Granary (STRICTLY built-only: granary > 0 / >= 2) ---
      if (granaryCount > 0) {
        const g1X = isOcean ? 160 : 101;
        const g1Y = isOcean ? 64 : 56;
        addStruct({
          id: 'farm_granary_1',
          spriteKey: isOcean ? 'aoe_o_e1_granary' : 'aoe_e1_granary',
          x: g1X,
          y: g1Y,
          scale: isOcean ? 0.76 : 0.78,
          shadowRx: 22,
          shadowRy: 9,
          onNaturalGround: true
        });
        if (granaryCount >= 2) {
          addStruct({
            id: 'farm_granary_2',
            spriteKey: isOcean ? 'aoe_o_e1_granary' : 'aoe_e1_granary',
            x: isOcean ? 530 : 474,
            y: isOcean ? 58 : 52,
            scale: isOcean ? 0.72 : 0.74,
            shadowRx: 20,
            shadowRy: 8,
            onNaturalGround: true
          });
        }
        addHotspot({
          id: 'hs_granary',
          actionId: 'check_granary',
          x: g1X,
          y: g1Y - 12,
          hitR: 32,
          showTag: true,
          tagText: isOcean ? '冷礁粮仓' : '通风粮仓',
          tagX: g1X,
          tagY: g1Y + 16,
          tagAlign: 'top',
          title: isOcean ? '低温冷礁储粮仓' : '高架通风大粮仓',
          tag: '仓储保鲜',
          desc: isOcean
            ? '巡检冷流保鲜阀并清点藻贝储备，获得保鲜增益与即时粮产！'
            : '开窗通风防潮并清点谷物存粮，获得仓储增益与即时食源！',
          extra: '点击巡检粮仓（30s 增益）'
        });
      }

      // --- Dynamic Farmhouses / Reef Cottages (STRICTLY driven by farmCount, zero Era bypass!) ---
      const cottageSlots = isOcean
        ? [
            { x: 142, y: 119, s: 0.72 },
            { x: 547, y: 303, s: 0.74 },
            { x: 378, y: 255, s: 0.70 }
          ]
        : [
            { x: 424, y: 242, s: 0.74 },
            { x: 93,  y: 229, s: 0.72 },
            { x: 500, y: 143, s: 0.72 }
          ];
      const cottageTarget = farmCount >= 6 ? 3 : (farmCount >= 3 ? 2 : (farmCount >= 1 ? 1 : 0));
      for (let i = 0; i < cottageTarget; i++) {
        const cs = cottageSlots[i];
        addStruct({
          id: i === 0 ? 'farm_cottage' : 'farm_cottage_' + i,
          spriteKey: isOcean
            ? (era >= 2 ? 'aoe_o_e2_house' : 'aoe_o_e1_hut')
            : (era >= 2 ? 'aoe_e2_house' : 'aoe_e1_hut'),
          x: cs.x,
          y: cs.y,
          scale: cs.s,
          shadowRx: 20,
          shadowRy: 8,
          onNaturalGround: true
        });
      }

      // --- Canal Sluice & Bridge Hotspot (STRICTLY built-only: irrigation > 0) ---
      if (irrigationCount > 0) {
        const canalX = 476;
        const canalY = isOcean ? 112 : 102;
        addHotspot({
          id: 'hs_tend_canal',
          actionId: 'tend_canal',
          x: canalX,
          y: canalY,
          hitR: 34,
          showTag: true,
          tagText: isOcean ? '暖流渠桥' : '灌溉水渠',
          tagX: canalX,
          tagY: canalY + 20,
          tagAlign: 'top',
          title: isOcean ? '地热暖流灌溉渠' : '石桥引水灌溉渠',
          tag: '水利增益',
          desc: isOcean
            ? '疏通暖流沟渠让养分均匀浸润每片巨藻梯田，农产 +15%（20秒）！'
            : '开启渠道水闸疏通清流滋润田垄，农粮产出 +15%（20秒）！',
          extra: '点击疏通水渠'
        });
      }

      // --- Natural Wild Valley / Ripe Crop Furrow Hotspot (always interactive once farm zone unlocked) ---
      const cropX = isOcean ? 456 : 500;
      const cropY = isOcean ? 254 : 250;
      addHotspot({
        id: 'hs_harvest_crop',
        actionId: 'harvest_crop',
        x: cropX,
        y: cropY,
        hitR: 38,
        showTag: true,
        tagText: farmCount > 0
          ? (isOcean ? '丰茂巨藻田' : '金黄成熟田')
          : (isOcean ? '天然礁藻' : '野生谷地'),
        tagX: cropX,
        tagY: cropY + 32,
        tagAlign: 'top',
        title: farmCount > 0
          ? (isOcean ? '成熟巨藻梯田' : '饱满成熟农田')
          : (isOcean ? '天然可采礁藻丛' : '野生谷物采集地'),
        tag: farmCount > 0 ? '立即抢收' : '采集食源',
        desc: farmCount > 0
          ? (isOcean ? '发光巨藻已完全成熟随流摇曳，点击立刻抢收一批丰厚藻粮！' : '沉甸甸的金黄麦穗已然熟透，点击立刻抢收一批丰厚粮食！')
          : (isOcean ? '采集暖流边缘天然生长的礁藻，获取基础藻粮补给。' : '在开垦前的河谷谷地收割野生麦穗，获取基础食源。'),
        extra: farmCount > 0 ? '点击抢收丰厚食源' : '点击采集食源'
      });

      if (isOcean) {
        waypoints.push(
          { x: 256, y: 162, work: true, kind: 'farm' },
          { x: 318, y: 180, work: true, kind: 'farm' },
          { x: 382, y: 212, work: true, kind: 'farm' },
          { x: 234, y: 248, work: true, kind: 'farm' },
          { x: 190, y: 120, work: false },
          { x: 336, y: 286, work: true, kind: 'farm' },
          { x: 484, y: 210, work: true, kind: 'farm' }
        );
      } else {
        waypoints.push(
          { x: 288, y: 224, work: true, kind: 'farm' },
          { x: 182, y: 150, work: true, kind: 'farm' },
          { x: 236, y: 180, work: true, kind: 'farm' },
          { x: 350, y: 178, work: true, kind: 'farm' },
          { x: 398, y: 146, work: false },
          { x: 176, y: 268, work: true, kind: 'farm' },
          { x: 344, y: 260, work: true, kind: 'farm' }
        );
      }
    } else if (subId === 'quarry') {
      const quarryCnt = getBldCount(state, 'quarry_pit');
      const metalMineCnt = getBldCount(state, 'metal_mine');
      const coalMineCnt = getBldCount(state, 'coal_mine');
      const fortCnt = getBldCount(state, 'fortress');
      const workshopCnt = getBldCount(state, 'workshop');

      // --- West Cliff Mine (sprite strictly when quarry_pit > 0; natural rockface hotspot always available) ---
      const mwX = isOcean ? 146 : 138;
      const mwY = isOcean ? 158 : 154;
      if (quarryCnt > 0) {
        addStruct({
          id: 'quarry_mine_west',
          spriteKey: isOcean ? 'aoe_o_e3_mine' : 'aoe_e3_mine',
          x: mwX,
          y: mwY,
          scale: isOcean ? 0.88 : 0.90,
          shadowRx: 32,
          shadowRy: 12,
          onNaturalGround: true
        });
      }
      addHotspot({
        id: 'hs_mine_west',
        actionId: 'mine_cliff',
        x: mwX,
        y: mwY - 12,
        hitR: 36,
        showTag: true,
        tagText: quarryCnt > 0
          ? (isOcean ? '晶脉矿坑' : '岩崖矿坑')
          : (isOcean ? '玄武岩壁' : '露头岩崖'),
        tagX: mwX,
        tagY: mwY - (quarryCnt > 0 ? 54 : 30),
        tagAlign: 'bottom',
        title: quarryCnt > 0
          ? (isOcean ? '玄武晶脉矿洞' : '悬崖露天矿坑')
          : (isOcean ? '露头玄武岩壁' : '天然露头岩崖'),
        tag: quarryCnt > 0 ? '矿崖采掘' : '露头采石',
        desc: quarryCnt > 0
          ? (isOcean ? '深入玄武晶脉巷道掘进，立即采收玄武礁石与金属矿砂！' : '深入崖壁矿道开凿富矿，立即采收石料与金属原矿！')
          : (isOcean ? '在露头玄武岩壁敲采原生石块与矿砂。' : '在天然崖壁敲采露头石块与原生原矿。'),
        extra: quarryCnt > 0 ? '点击采掘富矿' : '点击采掘石料'
      });

      // --- Center Cliff Metal Mine (STRICTLY built-only: metal_mine > 0) ---
      if (metalMineCnt > 0) {
        const mcX = isOcean ? 320 : 310;
        const mcY = isOcean ? 126 : 158;
        addStruct({
          id: 'quarry_mine_center',
          spriteKey: isOcean ? 'aoe_o_e3_mine' : 'aoe_e3_mine',
          x: mcX,
          y: mcY,
          scale: isOcean ? 0.90 : 0.92,
          shadowRx: 32,
          shadowRy: 12,
          onNaturalGround: true
        });
        addHotspot({
          id: 'hs_mine_center',
          actionId: 'mine_cliff',
          x: mcX,
          y: mcY - 12,
          hitR: 34,
          showTag: true,
          tagText: isOcean ? '深岭富矿' : '深井富矿',
          tagX: mcX,
          tagY: mcY - 54,
          tagAlign: 'bottom',
          title: isOcean ? '深海裂谷矿道' : '深井金属矿道',
          tag: '富矿掘进',
          desc: isOcean
            ? '敲击闪耀的深海金属晶簇，加速开采铜锡铁矿储备！'
            : '开采深层高品位矿脉，同步补充石料与金属原矿！',
          extra: '点击开采深井富矿'
        });
      }

      // --- Far-East Coal / Deep Metal Mine (STRICTLY built-only: coal_mine > 0 || metal_mine >= 3) ---
      if (coalMineCnt > 0 || metalMineCnt >= 3) {
        addStruct({
          id: 'quarry_mine_east',
          spriteKey: isOcean ? 'aoe_o_e3_mine' : 'aoe_e3_mine',
          x: isOcean ? 504 : 486,
          y: isOcean ? 160 : 152,
          scale: 0.88,
          shadowRx: 28,
          shadowRy: 10,
          onNaturalGround: true
        });
      }

      // --- Garrison Watchtower / Fortress Barracks (STRICTLY built-only: fortress > 0) ---
      if (fortCnt > 0) {
        const upgradedFort = era >= 2 || fortCnt >= 2;
        const fortKey = isOcean
          ? (upgradedFort ? 'aoe_o_e3_fortress' : 'aoe_o_tower')
          : (upgradedFort ? 'aoe_e3_fortress' : 'aoe_tower_stone');
        const fortX = isOcean ? 468 : 462;
        const fortY = isOcean ? 258 : 262;
        addStruct({
          id: 'quarry_fortress',
          spriteKey: fortKey,
          x: fortX,
          y: fortY,
          scale: isOcean ? (upgradedFort ? 0.84 : 0.88) : (upgradedFort ? 0.88 : 0.92),
          shadowRx: upgradedFort ? 44 : 22,
          shadowRy: upgradedFort ? 16 : 9,
          onNaturalGround: true
        });
        addHotspot({
          id: 'hs_drill_fortress',
          actionId: 'drill_fortress',
          x: fortX,
          y: fortY - 20,
          hitR: 42,
          showTag: true,
          tagText: isOcean ? '海防礁堡' : '矿堡演武',
          tagX: fortX,
          tagY: fortY - 80,
          tagAlign: 'bottom',
          title: isOcean ? '玄武海防要塞' : '矿区守备要塞',
          tag: '演武整军',
          desc: isOcean
            ? '召集护礁卫队展开深海战术演练，武装军力 +14%（30秒）！'
            : '校场检阅矿区守备重兵，全城武装军力 +14%（30秒）！',
          extra: '点击演武整军'
        });
      }

      // --- Extraction Workshop (STRICTLY built-only: quarry_pit >= 2 || (quarry_pit > 0 && workshop > 0)) ---
      if (quarryCnt >= 2 || (quarryCnt > 0 && workshopCnt > 0)) {
        const qwX = isOcean ? 178 : 184;
        const qwY = isOcean ? 258 : 274;
        addStruct({
          id: 'quarry_workshop',
          spriteKey: isOcean ? 'aoe_o_e1_workshop' : 'aoe_e1_workshop',
          x: qwX,
          y: qwY,
          scale: isOcean ? 0.86 : 0.88,
          shadowRx: 28,
          shadowRy: 11,
          onNaturalGround: true
        });
        addHotspot({
          id: 'hs_quarry_masonry',
          actionId: 'pour_masonry',
          x: qwX,
          y: qwY - 12,
          hitR: 32,
          showTag: true,
          tagText: isOcean ? '礁石切磨台' : '选矿整备台',
          tagX: qwX,
          tagY: qwY + 24,
          tagAlign: 'top',
          title: isOcean ? '礁石切割分拣台' : '石料分拣整备台',
          tag: '整备砌料',
          desc: isOcean
            ? '分拣刚采出的玄武石块并打磨成标准礁砌，补充礁石与工效！'
            : '分拣粗矿并修整方石砌料，补充石料储备并提升制造效率！',
          extra: '点击整备石料'
        });
      }

      // --- Ore Cart / Skid (only once mining facilities exist) ---
      if (quarryCnt > 0 || metalMineCnt > 0 || coalMineCnt > 0) {
        if (isOcean) {
          addStruct({
            id: 'quarry_ore_skid',
            spriteKey: 'aoe_o_cleared_1',
            x: 320,
            y: 212,
            scale: 1.00,
            shadowRx: 18,
            shadowRy: 7,
            onNaturalGround: true,
            skipFootpath: true,
            skipBaseTufts: true
          });
        } else {
          addStruct({
            id: 'quarry_ore_cart',
            spriteKey: 'spr_caravan_cart',
            rawActorKey: 'spr_caravan_cart',
            targetH: 25,
            x: 318,
            y: 238,
            scale: 1.15,
            shadowRx: 16,
            shadowRy: 6,
            onNaturalGround: true,
            skipFootpath: true,
            skipBaseTufts: true
          });
        }
      }

      if (isOcean) {
        waypoints.push(
          { x: 164, y: 186, work: true, kind: 'stone' },
          { x: 320, y: 156, work: true, kind: 'stone' },
          { x: 484, y: 188, work: true, kind: 'stone' },
          { x: 226, y: 254, work: true, kind: 'stone' },
          { x: 414, y: 258, work: true, kind: 'drill' },
          { x: 320, y: 240, work: false },
          { x: 264, y: 214, work: true, kind: 'stone' }
        );
      } else {
        waypoints.push(
          { x: 158, y: 186, work: true, kind: 'stone' },
          { x: 314, y: 192, work: true, kind: 'stone' },
          { x: 472, y: 184, work: true, kind: 'stone' },
          { x: 242, y: 264, work: true, kind: 'stone' },
          { x: 396, y: 262, work: true, kind: 'drill' },
          { x: 318, y: 218, work: false },
          { x: 210, y: 214, work: true, kind: 'stone' }
        );
      }
    } else if (subId === 'river') {
      const wharfCnt = getBldCount(state, 'harbor_wharf');
      const marketCnt = getBldCount(state, 'market');
      const fortCnt = getBldCount(state, 'fortress');
      const huntCnt = getBldCount(state, 'hunting_camp');

      // --- Quay Harbor Hall / Ocean Current Port (STRICTLY built-only: harbor_wharf > 0) ---
      if (wharfCnt > 0) {
        const rhX = isOcean ? 286 : 276;
        const rhY = isOcean ? 172 : 174;
        addStruct({
          id: 'river_harbor',
          spriteKey: isOcean ? 'aoe_o_e2_port' : 'aoe_e2_villa',
          x: rhX,
          y: rhY,
          scale: 0.84,
          shadowRx: 34,
          shadowRy: 12,
          onNaturalGround: false
        });
        addHotspot({
          id: 'hs_dispatch_ship',
          actionId: 'dispatch_ship',
          x: rhX,
          y: rhY - 10,
          hitR: 38,
          showTag: false,
          title: isOcean ? '洋流深水主港' : '河港港务总署',
          tag: '商舟调度',
          desc: isOcean
            ? '催发靠泊的深海洋流商舟即刻起航，立即结算一笔珠贝贸易收益！'
            : '调度停泊码头的远航商船扬帆起航，立即结算一笔金币商贸收益！',
          extra: '点击催发商船 · 点击入口步入港务大厅'
        });
      }

      // --- Riverside Trade Market (STRICTLY built-only: market > 0) ---
      if (marketCnt > 0) {
        const rmktKey = isOcean
          ? 'aoe_o_e2_market'
          : (era <= 1 ? 'aoe_pavilion_tent' : 'aoe_e2_market');
        const rmX = isOcean ? 204 : 198;
        const rmY = isOcean ? 212 : 218;
        addStruct({
          id: 'river_market',
          spriteKey: rmktKey,
          x: rmX,
          y: rmY,
          scale: isOcean ? 0.80 : (rmktKey.indexOf('market') >= 0 ? 0.82 : 0.88),
          shadowRx: 32,
          shadowRy: 12,
          onNaturalGround: false
        });
        addHotspot({
          id: 'hs_river_market',
          actionId: 'visit_market',
          x: rmX,
          y: rmY - 12,
          hitR: 34,
          showTag: true,
          tagText: isOcean ? '洋流商栈' : '河港商栈',
          tagX: rmX,
          tagY: rmY + 26,
          tagAlign: 'top',
          title: isOcean ? '深海洋流货栈' : '河岸货运商栈',
          tag: '商贸交易',
          desc: isOcean
            ? '查验过境洋流货栈的奇珍海货，立即收获可观贸易税银！'
            : '巡视码头货栈的南来北往商队，立即收获一笔商贸金币！',
          extra: '点击巡访商栈'
        });
      }

      // --- Upper Quay Fortress / Hunting Lodge (STRICTLY built-only: fortress > 0 || hunting_camp > 0) ---
      if (fortCnt > 0 || huntCnt > 0) {
        const isFortGuard = fortCnt > 0;
        addStruct({
          id: 'river_north_guard',
          spriteKey: isOcean
            ? (isFortGuard ? 'aoe_o_e3_fortress' : 'aoe_o_e1_hall')
            : (isFortGuard ? 'aoe_e3_fortress' : 'aoe_e1_longhouse'),
          x: isOcean ? 178 : 162,
          y: isOcean ? 134 : 130,
          scale: isOcean ? 0.82 : 0.84,
          shadowRx: isFortGuard ? 40 : 28,
          shadowRy: isFortGuard ? 14 : 10,
          onNaturalGround: !isOcean
        });
      }

      // --- Upper-East Quay Watchtower / Spy Post (STRICTLY built-only: fortress > 0) ---
      if (fortCnt > 0) {
        const rtX = isOcean ? 372 : 424;
        const rtY = isOcean ? 102 : 96;
        addStruct({
          id: 'river_tower',
          spriteKey: isOcean ? 'aoe_o_tower' : 'aoe_tower_stone',
          x: rtX,
          y: rtY,
          scale: isOcean ? 0.74 : 0.76,
          shadowRx: 18,
          shadowRy: 7,
          onNaturalGround: false
        });
        addHotspot({
          id: 'hs_meet_spy',
          actionId: 'meet_spy',
          x: rtX,
          y: rtY - 20,
          hitR: 32,
          showTag: true,
          tagText: isOcean ? '声呐哨塔' : '哨塔密探',
          tagX: rtX,
          tagY: rtY - 62,
          tagAlign: 'bottom',
          title: isOcean ? '海沟声呐瞭望塔' : '港岸哨塔情报站',
          tag: '密探情报',
          desc: isOcean
            ? '接洽往返各礁邦的深海信使，获取稀缺科技情报与潮汐铭典！'
            : '在哨塔暗室会晤往来商路的密探，获取邻邦情报与知识！',
          extra: '点击接洽密探'
        });
      }

      // --- Waterfront Patrol Hotspot (always available once river zone unlocked) ---
      const patX = isOcean ? 374 : 362;
      const patY = isOcean ? 214 : 204;
      addHotspot({
        id: 'hs_patrol_river',
        actionId: 'patrol_river',
        x: patX,
        y: patY,
        hitR: 34,
        showTag: true,
        tagText: isOcean ? '海沟巡弋' : '巡岸渔渡',
        tagX: patX,
        tagY: patY + 30,
        tagAlign: 'top',
        title: isOcean ? '洋流台阶巡弋点' : '石阶渔渡巡岸点',
        tag: '巡岸渔猎',
        desc: isOcean
          ? '沿洋流台阶布网巡弋，顺手捕捞浅沟藻鱼与海兽韧皮！'
          : '巡视水岸渡口并收拢渔网，收获新鲜食源与优质毛皮！',
        extra: '点击巡岸渔猎'
      });

      if (isOcean) {
        waypoints.push(
          { x: 244, y: 194, work: true, kind: 'craft' },
          { x: 326, y: 162, work: true, kind: 'water' },
          { x: 228, y: 164, work: true, kind: 'craft' },
          { x: 350, y: 126, work: false },
          { x: 168, y: 224, work: true, kind: 'craft' },
          { x: 270, y: 206, work: true, kind: 'drill' }
        );
      } else {
        waypoints.push(
          { x: 244, y: 198, work: true, kind: 'craft' },
          { x: 324, y: 174, work: true, kind: 'water' },
          { x: 222, y: 168, work: true, kind: 'craft' },
          { x: 366, y: 136, work: false },
          { x: 176, y: 236, work: true, kind: 'craft' },
          { x: 274, y: 212, work: true, kind: 'drill' }
        );
      }
    } else if (subId === 'academy') {
      const libCnt = getBldCount(state, 'library');
      const obsCnt = getBldCount(state, 'observatory');
      const printCnt = getBldCount(state, 'printing_hall');

      // --- Grand Imperial Academy / Deep-Sea Observatory (sprite strictly when library > 0) ---
      const amY = isOcean ? 134 : 126;
      if (libCnt > 0) {
        addStruct({
          id: 'acad_main',
          spriteKey: isOcean ? 'aoe_o_e3_academy' : 'aoe_e3_academy',
          x: 320,
          y: amY,
          scale: isOcean ? 0.88 : 0.94,
          shadowRx: 46,
          shadowRy: 15,
          onNaturalGround: false
        });
      }
      addHotspot({
        id: 'hs_debate_academy',
        actionId: 'debate_academy',
        x: 320,
        y: amY - 20,
        hitR: 42,
        showTag: true,
        tagText: libCnt > 0
          ? (isOcean ? '星声博物院' : '格物辩论殿')
          : (isOcean ? '海山听潮' : '星丘研思'),
        tagX: 320,
        tagY: amY - (libCnt > 0 ? 82 : 34),
        tagAlign: 'bottom',
        title: libCnt > 0
          ? (isOcean ? '深海星声博物总院' : '帝国格物总学院')
          : (isOcean ? '海山研思高台' : '高地格物研思台'),
        tag: '学术思辨',
        desc: libCnt > 0
          ? (isOcean ? '主持博物院声纹学术辩论，激发大量潮汐铭典突破灵感！' : '主持学院广场格物思辨大会，收获丰厚前沿科学知识！')
          : (isOcean ? '在海山高台静听洋流潮声并探讨自然规律，收获研究灵感。' : '在卫城高地聚众论学探讨自然规律，收获科研知识灵感。'),
        extra: libCnt > 0 ? '点击主持格物辩论 · 点击入口步入大厅' : '点击主持学术研思'
      });

      // --- West Observatory / Temple (STRICTLY built-only: observatory > 0) ---
      const wingXWest = isOcean ? 196 : 204;
      const wingXEast = isOcean ? 444 : 436;
      const wingY = isOcean ? 138 : 152;
      if (obsCnt > 0) {
        addStruct({
          id: 'acad_observatory',
          spriteKey: isOcean ? 'aoe_o_e2_temple' : 'aoe_e2_temple',
          x: wingXWest,
          y: wingY,
          scale: isOcean ? 0.78 : 0.80,
          shadowRx: 32,
          shadowRy: 12,
          isObservatory: true,
          onNaturalGround: false
        });
        addHotspot({
          id: 'hs_observe_stars',
          actionId: 'observe_stars',
          x: wingXWest,
          y: wingY - 16,
          hitR: 36,
          showTag: true,
          tagText: isOcean ? '晶镜观潮台' : '星象观测台',
          tagX: wingXWest,
          tagY: wingY - 62,
          tagAlign: 'bottom',
          title: isOcean ? '声呐晶镜观潮台' : '高地天文星象台',
          tag: '科研加速',
          desc: isOcean
            ? '透过水晶体棱镜测绘深海潮汐周期，博物研究 +20%（25秒）！'
            : '调校黄铜浑天仪观测黄道星轨，科学产出 +20%（25秒）！',
          extra: '点击星象观测（科研 +20%）'
        });
      }

      // --- East Printing Villa / Acoustic Archive (STRICTLY built-only: printing_hall > 0) ---
      if (printCnt > 0) {
        addStruct({
          id: 'acad_printing',
          spriteKey: isOcean ? 'aoe_o_e2_villa' : 'aoe_e2_villa',
          x: wingXEast,
          y: wingY,
          scale: isOcean ? 0.78 : 0.80,
          shadowRx: 30,
          shadowRy: 11,
          onNaturalGround: false
        });
        addHotspot({
          id: 'hs_press_books',
          actionId: 'press_books',
          x: wingXEast,
          y: wingY - 14,
          hitR: 36,
          showTag: true,
          tagText: isOcean ? '声纹铭印馆' : '活字刊印馆',
          tagX: wingXEast,
          tagY: wingY - 58,
          tagAlign: 'bottom',
          title: isOcean ? '深海声纹铭印档案馆' : '帝国活字刊印书院',
          tag: '典籍刊印',
          desc: isOcean
            ? '批量拓印最新潮汐声纹晶板，全礁博物科研速率 +20%（25秒）！'
            : '开动活字印版大量刊印科学典籍，全城科研速率 +20%（25秒）！',
          extra: '点击刊印典籍（科研 +20%）'
        });
      }

      if (isOcean) {
        waypoints.push(
          { x: 248, y: 168, work: true, kind: 'study' },
          { x: 392, y: 168, work: true, kind: 'study' },
          { x: 286, y: 190, work: true, kind: 'study' },
          { x: 354, y: 190, work: true, kind: 'study' },
          { x: 320, y: 214, work: false },
          { x: 418, y: 202, work: false },
          { x: 266, y: 118, work: false }
        );
      } else {
        waypoints.push(
          { x: 264, y: 162, work: true, kind: 'study' },
          { x: 376, y: 162, work: true, kind: 'study' },
          { x: 320, y: 198, work: true, kind: 'study' },
          { x: 388, y: 196, work: true, kind: 'study' },
          { x: 252, y: 126, work: false },
          { x: 388, y: 126, work: false },
          { x: 320, y: 216, work: false }
        );
      }
    } else if (subId === 'ocean') {
      const wharfCnt = getBldCount(state, 'harbor_wharf');
      const fortCnt = getBldCount(state, 'fortress');
      const marketCnt = getBldCount(state, 'market');
      const treasuryCnt = getBldCount(state, 'treasury_bank');

      // --- 7th District: Open Sea Trade Fleet / Deep-Sea Current Hub (STRICTLY built-only structures) ---
      const towerPos = isOcean ? OCEAN_SEA_LIGHTHOUSE_BASE : OCEAN_LAND_LIGHTHOUSE_BASE;
      const dockPos = isOcean ? OCEAN_SEA_DOCKHOUSE_POS : OCEAN_LAND_DOCKHOUSE_POS;
      if (wharfCnt > 0 || fortCnt > 0 || (w.iron || 0) >= 1) {
        addStruct({
          id: 'ocean_tower',
          spriteKey: isOcean ? 'aoe_o_tower' : 'aoe_tower_stone',
          x: towerPos.x,
          y: towerPos.y,
          scale: isOcean ? 0.70 : 0.68,
          shadowRx: 16,
          shadowRy: 6,
          isLighthouse: true,
          onNaturalGround: false
        });
      }
      if (wharfCnt > 0 || marketCnt > 0 || treasuryCnt > 0) {
        addStruct({
          id: 'ocean_dockhouse',
          spriteKey: isOcean ? 'aoe_o_e2_port' : 'aoe_e2_house',
          x: dockPos.x,
          y: dockPos.y,
          scale: isOcean ? 0.80 : 0.84,
          shadowRx: 30,
          shadowRy: 11,
          onNaturalGround: false
        });
      }

      const bountyX = isOcean ? 488 : 495;
      const bountyY = isOcean ? 286 : 295;
      addHotspot({
        id: 'bounty',
        actionId: 'harvest_sea_bounty',
        x: bountyX,
        y: bountyY,
        hitR: 36,
        showTag: true,
        tagText: isOcean ? '洋流富矿热泉' : '丰饶海产渔场',
        tagX: bountyX,
        tagY: bountyY - 26,
        tagAlign: 'bottom',
        variant: 'ocean',
        title: isOcean ? '洋流富矿热泉带' : '外海丰饶渔场',
        tag: isOcean ? '深海富产' : '渔获采集',
        desc: isOcean
          ? '采集热液洋流携来的稀缺矿脉与发光藻贝补给！'
          : '捕捞阳光海域洄游的丰饶鱼群，立即收获食源与海贸物资！',
        extra: '左键点击立即采集补给'
      });

      if (isOcean) {
        waypoints.push(
          { x: 192, y: 198, work: true, kind: 'water' },
          { x: 210, y: 210, work: false },
          { x: 232, y: 204, work: true, kind: 'craft' },
          { x: 226, y: 192, work: true, kind: 'water' },
          { x: 198, y: 188, work: true, kind: 'craft' }
        );
      } else {
        waypoints.push(
          { x: 164, y: 184, work: true, kind: 'water' },
          { x: 186, y: 198, work: false },
          { x: 218, y: 196, work: true, kind: 'craft' },
          { x: 228, y: 184, work: true, kind: 'water' },
          { x: 178, y: 174, work: true, kind: 'craft' }
        );
      }
    }

    return { structures: structures, hotspots: hotspots, waypoints: waypoints };
  }

  // =========================================================================
  // 4b. AAA 2.5D Isometric Ground-Integration Engine (4 Layers, Zero Per-Frame Alloc)
  // =========================================================================
  function smoothstep(edge0, edge1, x) {
    const t = clamp((x - edge0) / Math.max(0.0001, edge1 - edge0), 0, 1);
    return t * t * (3 - 2 * t);
  }

  function hash2(ix, iy) {
    const s = Math.sin(ix * 127.1 + iy * 311.7) * 43758.5453123;
    return s - Math.floor(s);
  }

  function valueNoise2(x, y) {
    const ix = Math.floor(x);
    const iy = Math.floor(y);
    const fx = x - ix;
    const fy = y - iy;
    const ux = fx * fx * (3 - 2 * fx);
    const uy = fy * fy * (3 - 2 * fy);
    const a = hash2(ix, iy);
    const b = hash2(ix + 1, iy);
    const c = hash2(ix, iy + 1);
    const d = hash2(ix + 1, iy + 1);
    return (a + (b - a) * ux) + ((c + (d - c) * ux) - (a + (b - a) * ux)) * uy;
  }

  function fbm2(x, y) {
    return valueNoise2(x, y) * 0.56
      + valueNoise2(x * 2.03 + 11.7, y * 2.03 + 5.3) * 0.30
      + valueNoise2(x * 4.11 + 23.1, y * 4.11 + 17.9) * 0.14;
  }

  function canvasToLinearTexture(PIXI, canvas, repeat) {
    const bt = PIXI.BaseTexture.from(canvas, {
      scaleMode: PIXI.SCALE_MODES.LINEAR,
      mipmap: PIXI.MIPMAP_MODES ? PIXI.MIPMAP_MODES.OFF : 0,
      resolution: 1
    });
    bt.scaleMode = PIXI.SCALE_MODES.LINEAR;
    if (PIXI.MIPMAP_MODES) bt.mipmap = PIXI.MIPMAP_MODES.OFF;
    if (repeat && PIXI.WRAP_MODES) bt.wrapMode = PIXI.WRAP_MODES.REPEAT;
    return new PIXI.Texture(bt);
  }

  // Layer 1 Pre-Baked 128x64 (2:1 Isometric) Subtle Darkened Compacted-Earth / Seabed-Depression Stain
  // Always darker than surrounding natural terrain (NEVER pale glowing halos!); skipped on stone plazas/piers/terraces!
  function createGroundStainTexture(PIXI, isOcean) {
    const w = 128;
    const h = 64;
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (!ctx) return PIXI.Texture.WHITE;

    const img = ctx.createImageData(w, h);
    const data = img.data;
    const cx = (w - 1) * 0.5;
    const cy = (h - 1) * 0.5;
    const invRx = 1 / (w * 0.44);
    const invRy = 1 / (h * 0.43);

    for (let y = 0; y < h; y++) {
      const dy = (y - cy) * invRy;
      for (let x = 0; x < w; x++) {
        const dx = (x - cx) * invRx;
        // True AoE2 2:1 isometric diamond footprint metric (|dx| + |dy| <= 1) with organic Blendomatic edge warp!
        const baseR = (Math.abs(dx) + Math.abs(dy)) * 0.82 + Math.hypot(dx, dy) * 0.18;
        const edgeWarp = (fbm2(x * 0.11 + 2.3, y * 0.17 + 6.1) - 0.5) * 0.22;
        const r = baseR + edgeWarp;

        let alpha = 0;
        let rr = isOcean ? 8 : 94;
        let gg = isOcean ? 48 : 70;
        let bb = isOcean ? 66 : 38;

        if (r < 0.98) {
          const grain = fbm2(x * 0.18 + 13.4, y * 0.26 + 4.7);
          const fine = valueNoise2(x * 0.52 + 3.1, y * 0.66 + 9.2);
          const outerFade = 1.0 - smoothstep(0.20, 0.96, r);
          alpha = Math.pow(outerFade, 1.45) * (0.86 + 0.14 * grain);

          if (isOcean) {
            // 100% pure aquatic darkened pelagic slate-teal depression stain (strictly R < G < B, 0% warm!)
            const shift = (grain - 0.5) * 10 + (fine - 0.5) * 6;
            rr = clamp(8 + shift * 0.45, 4, 14);
            gg = clamp(48 + shift * 0.90, 38, 56);
            bb = clamp(66 + shift * 1.00, 54, 76);
            gg = Math.max(gg, rr + 26);
            bb = Math.max(bb, gg + 12);
          } else {
            // Warm darkened compacted ochre-brown soil depression stain (rgb(94, 70, 38) core)
            const shift = (grain - 0.5) * 14 + (fine - 0.5) * 8;
            rr = clamp(94 + shift, 74, 106);
            gg = clamp(70 + shift * 0.80, 54, 80);
            bb = clamp(38 + shift * 0.55, 28, 48);
          }
        }

        const idx = (y * w + x) * 4;
        data[idx] = Math.round(clamp(rr, 0, 255));
        data[idx + 1] = Math.round(clamp(gg, 0, 255));
        data[idx + 2] = Math.round(clamp(bb, 0, 255));
        data[idx + 3] = Math.round(clamp(alpha, 0, 1) * 255);
      }
    }

    ctx.putImageData(img, 0, 0);
    return canvasToLinearTexture(PIXI, canvas, false);
  }

  // Layer 2 Pre-Baked Smooth Radial Soft Contact AO Texture (64x64)
  function createSoftShadowTexture(PIXI) {
    const size = 64;
    const canvas = document.createElement('canvas');
    canvas.width = size;
    canvas.height = size;
    const ctx = canvas.getContext('2d');
    if (!ctx) return PIXI.Texture.WHITE;

    const img = ctx.createImageData(size, size);
    const data = img.data;
    const half = (size - 1) * 0.5;
    const invR = 1 / half;
    for (let y = 0; y < size; y++) {
      const dy = (y - half) * invR;
      for (let x = 0; x < size; x++) {
        const dx = (x - half) * invR;
        const r = Math.hypot(dx, dy);
        let a = 0;
        if (r < 1.0) {
          const t = 1.0 - smoothstep(0.14, 1.0, r);
          a = Math.pow(t, 1.55);
        }
        const idx = (y * size + x) * 4;
        data[idx] = 255;
        data[idx + 1] = 255;
        data[idx + 2] = 255;
        data[idx + 3] = Math.round(clamp(a, 0, 1) * 255);
      }
    }
    ctx.putImageData(img, 0, 0);
    return canvasToLinearTexture(PIXI, canvas, false);
  }

  // Layer 3 Pre-Baked Crisp Painterly Micro-Sprig / Pebble Textures (32x18 — sharp 1-2px strokes, ZERO smudges!)
  function createBaseTuftTexture(PIXI, isOcean, isQuarry) {
    const w = 32;
    const h = 18;
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (!ctx) return PIXI.Texture.WHITE;

    ctx.clearRect(0, 0, w, h);

    // Razor-tight root micro-crease directly beneath pebbles/sprigs
    ctx.fillStyle = isOcean ? 'rgba(4, 30, 44, 0.34)' : 'rgba(38, 28, 14, 0.30)';
    ctx.beginPath();
    ctx.ellipse(16, 15.2, isQuarry ? 9.5 : 8.5, 1.6, 0, 0, Math.PI * 2);
    ctx.fill();

    if (!isQuarry) {
      // Crisp 1-1.5px tapered micro-grass blades (Land) or pure aquatic kelp sprigs (Ocean)
      const blades = isOcean
        ? [
            { x0: 9.5,  cx: 7.5,  tx: 5.5,  ty: 9.0,  lw: 1.3, col: '#0b4f64', tip: '#34c2d4' },
            { x0: 12.0, cx: 10.6, tx: 9.2,  ty: 5.8,  lw: 1.4, col: '#0f6076', tip: '#4ad4e0' },
            { x0: 14.8, cx: 14.2, tx: 13.4, ty: 4.5,  lw: 1.5, col: '#137286', tip: '#5eead4' },
            { x0: 17.4, cx: 18.2, tx: 18.6, ty: 5.2,  lw: 1.4, col: '#11697d', tip: '#4fd2e2' },
            { x0: 20.0, cx: 21.6, tx: 23.0, ty: 7.4,  lw: 1.3, col: '#0d5a6f', tip: '#38bfd4' },
            { x0: 22.4, cx: 24.4, tx: 26.4, ty: 10.2, lw: 1.1, col: '#0a4a5e', tip: '#2ca9c0' }
          ]
        : [
            { x0: 9.0,  cx: 7.0,  tx: 5.2,  ty: 9.4,  lw: 1.2, col: '#4a5a28', tip: '#939d48' },
            { x0: 11.4, cx: 10.2, tx: 8.8,  ty: 6.2,  lw: 1.3, col: '#556730', tip: '#a6ae54' },
            { x0: 13.8, cx: 13.0, tx: 12.4, ty: 4.8,  lw: 1.4, col: '#617436', tip: '#b7b95c' },
            { x0: 16.4, cx: 16.4, tx: 16.0, ty: 4.2,  lw: 1.4, col: '#697c3b', tip: '#c2be62' },
            { x0: 18.8, cx: 20.0, tx: 20.6, ty: 5.6,  lw: 1.3, col: '#5e7034', tip: '#b0b258' },
            { x0: 21.0, cx: 22.6, tx: 24.0, ty: 8.0,  lw: 1.2, col: '#51622d', tip: '#9ca34d' },
            { x0: 23.0, cx: 25.0, tx: 26.8, ty: 10.6, lw: 1.1, col: '#485726', tip: '#8c9444' }
          ];

      ctx.lineCap = 'round';
      for (let i = 0; i < blades.length; i++) {
        const b = blades[i];
        const grad = ctx.createLinearGradient(b.x0, 15, b.tx, b.ty);
        grad.addColorStop(0, b.col);
        grad.addColorStop(1, b.tip);
        ctx.strokeStyle = grad;
        ctx.lineWidth = b.lw;
        ctx.beginPath();
        ctx.moveTo(b.x0, 15.0);
        ctx.quadraticCurveTo(b.cx, (15.0 + b.ty) * 0.5, b.tx, b.ty);
        ctx.stroke();
      }
    }

    // Crisp micro-pebbles (quarry uses rock-pebble cluster ONLY; meadow/farm adds 3 small accent pebbles)
    const pebbles = isQuarry
      ? (isOcean
        ? [
            { x: 8.5,  y: 14.6, rx: 2.3, ry: 1.3, base: '#10374a', hi: '#42b8ce' },
            { x: 13.2, y: 13.6, rx: 2.8, ry: 1.6, base: '#17495f', hi: '#52cde0' },
            { x: 18.4, y: 14.8, rx: 2.6, ry: 1.4, base: '#134054', hi: '#4ac4d8' },
            { x: 22.6, y: 13.8, rx: 2.2, ry: 1.3, base: '#195067', hi: '#58d6e6' },
            { x: 15.6, y: 15.5, rx: 2.0, ry: 1.1, base: '#0e3244', hi: '#3aaec4' },
            { x: 25.4, y: 15.0, rx: 1.6, ry: 0.9, base: '#123a4d', hi: '#40b5ca' }
          ]
        : [
            { x: 8.5,  y: 14.6, rx: 2.3, ry: 1.3, base: '#7a6443', hi: '#bfa87e' },
            { x: 13.2, y: 13.6, rx: 2.8, ry: 1.6, base: '#8e7652', hi: '#cfb98e' },
            { x: 18.4, y: 14.8, rx: 2.6, ry: 1.4, base: '#826b49', hi: '#c5af84' },
            { x: 22.6, y: 13.8, rx: 2.2, ry: 1.3, base: '#967e58', hi: '#d6c196' },
            { x: 15.6, y: 15.5, rx: 2.0, ry: 1.1, base: '#725d3e', hi: '#b69f76' },
            { x: 25.4, y: 15.0, rx: 1.6, ry: 0.9, base: '#7e6847', hi: '#c0aa80' }
          ])
      : (isOcean
        ? [
            { x: 10.0, y: 15.0, rx: 2.0, ry: 1.1, base: '#133e52', hi: '#48c4d8' },
            { x: 16.2, y: 15.4, rx: 2.3, ry: 1.2, base: '#184b62', hi: '#58d8e6' },
            { x: 22.4, y: 15.0, rx: 1.8, ry: 1.0, base: '#113a4d', hi: '#3fb5c9' }
          ]
        : [
            { x: 10.0, y: 15.0, rx: 2.0, ry: 1.1, base: '#7d6948', hi: '#bda77c' },
            { x: 16.2, y: 15.4, rx: 2.3, ry: 1.2, base: '#8c7652', hi: '#ccb68b' },
            { x: 22.4, y: 15.0, rx: 1.8, ry: 1.0, base: '#766343', hi: '#b49e74' }
          ]);

    for (let i = 0; i < pebbles.length; i++) {
      const p = pebbles[i];
      ctx.fillStyle = p.base;
      ctx.beginPath();
      ctx.ellipse(p.x, p.y, p.rx, p.ry, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = p.hi;
      ctx.beginPath();
      ctx.ellipse(p.x - p.rx * 0.22, p.y - p.ry * 0.26, p.rx * 0.54, p.ry * 0.44, -0.15, 0, Math.PI * 2);
      ctx.fill();
    }

    // Strict Ocean purity guard: enforce R < G <= B on every visible pixel (0.0000% warm pixels)
    if (isOcean && typeof ctx.getImageData === 'function') {
      const img = ctx.getImageData(0, 0, w, h);
      const d = img.data;
      for (let i = 0; i < d.length; i += 4) {
        if (d[i + 3] > 0) {
          if (d[i + 1] <= d[i]) d[i + 1] = Math.min(255, d[i] + 18);
          if (d[i + 2] < d[i + 1]) d[i + 2] = Math.min(255, d[i + 1] + 6);
        }
      }
      ctx.putImageData(img, 0, 0);
    }

    return canvasToLinearTexture(PIXI, canvas, false);
  }

  // Layer 4a Pre-Baked Seamless Tileable 256x256 Underwater Caustic Light-Web Texture
  function createOceanCausticTexture(PIXI) {
    const size = 256;
    const canvas = document.createElement('canvas');
    canvas.width = size;
    canvas.height = size;
    const ctx = canvas.getContext('2d');
    if (!ctx) return PIXI.Texture.WHITE;

    // Precompute pre-wrapped (n+2)x(n+2) toroidal jittered Worley cell grids (zero modulo in inner loop!)
    function makePaddedGrid(n, seed) {
      const s = n + 2;
      const bx = new Float32Array(n * n);
      const by = new Float32Array(n * n);
      for (let cy = 0; cy < n; cy++) {
        for (let cx = 0; cx < n; cx++) {
          const idx = cy * n + cx;
          bx[idx] = cx + 0.16 + 0.68 * hash2(cx + seed * 17, cy + seed * 31);
          by[idx] = cy + 0.16 + 0.68 * hash2(cx + seed * 53 + 7, cy + seed * 71 + 13);
        }
      }
      const ptsX = new Float32Array(s * s);
      const ptsY = new Float32Array(s * s);
      for (let py = 0; py < s; py++) {
        const cy = py - 1;
        const wy = cy < 0 ? cy + n : (cy >= n ? cy - n : cy);
        const offY = cy - wy;
        for (let px = 0; px < s; px++) {
          const cx = px - 1;
          const wx = cx < 0 ? cx + n : (cx >= n ? cx - n : cx);
          const offX = cx - wx;
          const src = wy * n + wx;
          const dst = py * s + px;
          ptsX[dst] = bx[src] + offX;
          ptsY[dst] = by[src] + offY;
        }
      }
      return { n: n, s: s, x: ptsX, y: ptsY };
    }

    function worleyRidge(u, v, grid) {
      const n = grid.n;
      const s = grid.s;
      const gx = u * n;
      const gy = v * n;
      const ix = gx | 0;
      const iy = gy | 0;
      const px = grid.x;
      const py = grid.y;
      let d1 = 9.0;
      let d2 = 9.0;
      for (let oy = 0; oy < 3; oy++) {
        const row = (iy + oy) * s + ix;
        for (let ox = 0; ox < 3; ox++) {
          const idx = row + ox;
          const dx = px[idx] - gx;
          const dy = py[idx] - gy;
          const dsq = dx * dx + dy * dy;
          if (dsq < d1) {
            d2 = d1;
            d1 = dsq;
          } else if (dsq < d2) {
            d2 = dsq;
          }
        }
      }
      return Math.sqrt(d2) - Math.sqrt(d1);
    }

    const g1 = makePaddedGrid(5, 1);
    const g2 = makePaddedGrid(8, 3);
    const img = ctx.createImageData(size, size);
    const data = img.data;
    const inv = 1 / size;

    for (let y = 0; y < size; y++) {
      const v = y * inv;
      const v2 = v + 0.61 >= 1.0 ? v - 0.39 : v + 0.61;
      for (let x = 0; x < size; x++) {
        const u = x * inv;
        const u2 = u + 0.37 >= 1.0 ? u - 0.63 : u + 0.37;
        const e1 = worleyRidge(u, v, g1);
        const e2 = worleyRidge(u2, v2, g2);
        const web1 = Math.exp(-9.2 * e1);
        const web2 = Math.exp(-10.5 * e2) * 0.56;
        // Soft luminous filament web (pure cool cyan/white for ADD tinting)
        const lum = clamp(web1 * 0.78 + web2 * 0.52 + web1 * web2 * 0.45, 0, 1);
        const shaped = Math.pow(lum, 1.35);
        const idx = (y * size + x) * 4;
        data[idx] = 216;
        data[idx + 1] = 250;
        data[idx + 2] = 255;
        data[idx + 3] = Math.round(shaped * 255);
      }
    }

    ctx.putImageData(img, 0, 0);
    return canvasToLinearTexture(PIXI, canvas, true);
  }

  // Layer 4b Pre-Baked Smooth Volumetric Sunbeam Texture (128x128, Land golden air shaft)
  function createSunbeamTexture(PIXI) {
    const size = 128;
    const canvas = document.createElement('canvas');
    canvas.width = size;
    canvas.height = size;
    const ctx = canvas.getContext('2d');
    if (!ctx) return PIXI.Texture.WHITE;

    const img = ctx.createImageData(size, size);
    const data = img.data;
    const invMax = 1 / (size - 1);
    for (let y = 0; y < size; y++) {
      const v = y * invMax;
      const topFade = smoothstep(0.0, 0.18, v);
      const botFade = Math.pow(1.0 - smoothstep(0.14, 1.0, v), 1.55);
      const vert = topFade * botFade;
      for (let x = 0; x < size; x++) {
        const dx = (x * invMax - 0.5) * 2.0;
        const absDx = Math.abs(dx);
        let a = 0;
        if (absDx < 1.0 && vert > 0.0005) {
          const mainBell = Math.exp(-3.6 * dx * dx);
          const subL = Math.exp(-22.0 * (dx + 0.34) * (dx + 0.34)) * 0.34;
          const subR = Math.exp(-18.0 * (dx - 0.28) * (dx - 0.28)) * 0.38;
          const xEdge = 1.0 - smoothstep(0.68, 1.0, absDx);
          a = clamp((mainBell * 0.78 + subL + subR) * xEdge * vert, 0, 1);
        }
        const idx = (y * size + x) * 4;
        data[idx] = 255;
        data[idx + 1] = 255;
        data[idx + 2] = 255;
        data[idx + 3] = Math.round(a * 255);
      }
    }
    ctx.putImageData(img, 0, 0);
    return canvasToLinearTexture(PIXI, canvas, false);
  }

  function createGroundIntegrationTextures(PIXI) {
    return {
      decalLandStainTex: createGroundStainTexture(PIXI, false),
      decalOceanStainTex: createGroundStainTexture(PIXI, true),
      softShadowTex: createSoftShadowTexture(PIXI),
      landBaseTuftTex: createBaseTuftTexture(PIXI, false, false),
      oceanBaseTuftTex: createBaseTuftTexture(PIXI, true, false),
      landQuarryPebbleTex: createBaseTuftTexture(PIXI, false, true),
      oceanQuarryPebbleTex: createBaseTuftTexture(PIXI, true, true),
      oceanCausticTex: createOceanCausticTexture(PIXI),
      sunbeamTex: createSunbeamTexture(PIXI)
    };
  }

  function destroyGroundIntegrationTextures(groundTex) {
    if (!groundTex) return;
    const white = window.PIXI && window.PIXI.Texture && window.PIXI.Texture.WHITE;
    const empty = window.PIXI && window.PIXI.Texture && window.PIXI.Texture.EMPTY;
    const keys = [
      'decalLandStainTex', 'decalOceanStainTex', 'softShadowTex',
      'landBaseTuftTex', 'oceanBaseTuftTex',
      'landQuarryPebbleTex', 'oceanQuarryPebbleTex',
      'oceanCausticTex', 'sunbeamTex'
    ];
    for (let i = 0; i < keys.length; i++) {
      const tex = groundTex[keys[i]];
      if (tex && tex !== white && tex !== empty) {
        try { tex.destroy(true); } catch (_) { /* ignore */ }
      }
      groundTex[keys[i]] = null;
    }
  }

  // Layer 1a: Subtle Compacted-Earth Footpath Spurs (STRICTLY ONLY open Land grass/dirt yards — NEVER on stone plazas/courtyards/piers!)
  function drawFeatheredFootpath(gfx, PIXI, x0, y0, cx, cy, x1, y1, baseAlpha, seed) {
    const steps = 12;
    const pts = [];
    for (let s = 0; s <= steps; s++) {
      const u = s / steps;
      const iu = 1 - u;
      const bx = iu * iu * x0 + 2 * iu * u * cx + u * u * x1;
      const by = iu * iu * y0 + 2 * iu * u * cy + u * u * y1;
      const wobble = Math.sin(u * Math.PI) * Math.sin(u * Math.PI * 2.5 + seed * 1.9) * 1.4;
      pts.push({ x: bx + wobble * 0.65, y: by + wobble * 0.40 });
    }

    const lineCap = PIXI.LINE_CAP ? PIXI.LINE_CAP.ROUND : 'round';
    const lineJoin = PIXI.LINE_JOIN ? PIXI.LINE_JOIN.ROUND : 'round';

    // Warm compacted-earth tones (darker/natural, NEVER bright pale white!)
    const passes = [
      { width: 13.0, col: 0x8d6c3d, alpha: baseAlpha * 0.22 },
      { width: 8.6,  col: 0x9f7d4b, alpha: baseAlpha * 0.30 },
      { width: 4.8,  col: 0xad8c58, alpha: baseAlpha * 0.28 }
    ];

    for (let p = 0; p < passes.length; p++) {
      const ps = passes[p];
      gfx.lineStyle({
        width: ps.width,
        color: ps.col,
        alpha: ps.alpha,
        cap: lineCap,
        join: lineJoin
      });
      gfx.moveTo(pts[0].x, pts[0].y);
      for (let s = 1; s < pts.length; s++) {
        gfx.lineTo(pts[s].x, pts[s].y);
      }
    }
    gfx.lineStyle(0);
  }

  function buildDistrictFootpaths(gfx, PIXI, subId, isOcean, structures) {
    gfx.clear();
    // Skip footpaths completely in Ocean mode and on all already-paved stone districts
    if (isOcean) return;
    if (subId !== 'center' && subId !== 'farm' && subId !== 'quarry') return;

    if (subId === 'center') {
      // Short subtle beaten-earth spurs from outer grass-meadow buildings to nearest painted 2:1 diagonal boulevard
      const roadTargets = [
        { sx: 502, sy: 90,  ex: 518, ey: 112 },
        { sx: 140, sy: 90,  ex: 124, ey: 112 },
        { sx: 104, sy: 214, ex: 138, ey: 196 },
        { sx: 536, sy: 214, ex: 502, ey: 196 },
        { sx: 226, sy: 322, ex: 204, ey: 298 },
        { sx: 414, sy: 322, ex: 436, ey: 298 }
      ];
      for (let i = 0; i < structures.length; i++) {
        const st = structures[i];
        if (!st.onNaturalGround || st.skipFootpath || st.isFoliage) continue;
        let tgt = null;
        for (let j = 0; j < roadTargets.length; j++) {
          if (Math.hypot(st.x - roadTargets[j].sx, st.y - roadTargets[j].sy) <= 10) {
            tgt = roadTargets[j];
            break;
          }
        }
        if (!tgt) continue;
        const cx = (st.x + tgt.ex) * 0.5;
        const cy = (st.y + 2 + tgt.ey) * 0.5;
        drawFeatheredFootpath(gfx, PIXI, st.x, st.y + 2, cx, cy, tgt.ex, tgt.ey, 0.24, i + 1);
      }
      return;
    }

    if (subId === 'farm') {
      // Short dirt yard spurs ONLY for off-road farmyards (never crossing wheat furrows or the blue irrigation canal!)
      const farmSpurs = [
        { sx: 96,  sy: 72,  ex: 112, ey: 92 },
        { sx: 498, sy: 78,  ex: 484, ey: 90 },
        { sx: 96,  sy: 304, ex: 122, ey: 298 },
        { sx: 422, sy: 324, ex: 446, ey: 314 },
        { sx: 576, sy: 108, ex: 554, ey: 88 }
      ];
      for (let i = 0; i < structures.length; i++) {
        const st = structures[i];
        if (!st.onNaturalGround || st.skipFootpath || st.isFoliage) continue;
        let tgt = null;
        for (let j = 0; j < farmSpurs.length; j++) {
          if (Math.hypot(st.x - farmSpurs[j].sx, st.y - farmSpurs[j].sy) <= 10) {
            tgt = farmSpurs[j];
            break;
          }
        }
        if (!tgt) continue;
        const cx = (st.x + tgt.ex) * 0.5;
        const cy = (st.y + 2 + tgt.ey) * 0.5;
        drawFeatheredFootpath(gfx, PIXI, st.x, st.y + 2, cx, cy, tgt.ex, tgt.ey, 0.22, i + 1);
      }
      return;
    }

    // Land quarry pit dirt: gentle worn cart tracks from mines & yard buildings toward central quarry pit hub
    const hub = { x: 316, y: 212, stopDist: 28 };
    for (let i = 0; i < structures.length; i++) {
      const st = structures[i];
      if (!st.onNaturalGround || st.skipFootpath || st.isFoliage) continue;
      const sx = st.x;
      const sy = st.y + 3;
      const dx = hub.x - sx;
      const dy = hub.y - sy;
      const dist = Math.hypot(dx, dy);
      if (dist < hub.stopDist + 14) continue;

      const endFrac = (dist - hub.stopDist) / dist;
      const ex = sx + dx * endFrac;
      const ey = sy + dy * endFrac;
      const bendSign = (i % 2 === 0) ? 1 : -1;
      const nx = -dy / dist;
      const ny = dx / dist;
      const bend = Math.min(14, dist * 0.09) * bendSign;
      const cx = (sx + ex) * 0.5 + nx * bend;
      const cy = (sy + ey) * 0.5 + ny * bend * 0.55;

      drawFeatheredFootpath(gfx, PIXI, sx, sy, cx, cy, ex, ey, 0.22, i + 1);
    }
  }

  // Layer 1b: Subtle Darkened Natural-Ground Depression Stain (SKIPPED completely on stone plazas/terraces/grid tiles/piers!)
  function createStructureDecalSprite(PIXI, groundTex, subId, isOcean, def, idx) {
    if (!groundTex || !def.onNaturalGround) return null;
    const tex = isOcean ? groundTex.decalOceanStainTex : groundTex.decalLandStainTex;
    if (!tex) return null;

    const sp = new PIXI.Sprite(tex);
    sp.anchor.set(0.5, 0.5);
    sp.position.set(def.x + 1, def.y);

    // Tight 2:1 isometric footprint: rx = shadowRx * 1.35, ry = shadowRy * 1.45 (128x64 effective semi-axes ~54x27)
    const rxMul = def.isFoliage ? 1.18 : 1.35;
    const ryMul = def.isFoliage ? 1.24 : 1.45;
    const jitter = 0.96 + hash2(idx * 3.1, def.x * 0.1) * 0.08;
    const sx = ((def.shadowRx * rxMul) / 54) * jitter;
    const sy = ((def.shadowRy * ryMul) / 27) * jitter;
    const flipX = (hash2(def.x, def.y) > 0.5) ? 1 : -1;
    sp.scale.set(sx * flipX, sy);

    const hA = hash2(idx + 5, def.y * 0.1);
    if (isOcean) {
      sp.alpha = def.isFoliage ? 0.24 : clamp(0.26 + hA * 0.08, 0.26, 0.34);
    } else {
      sp.alpha = def.isFoliage ? 0.22 : clamp(0.24 + hA * 0.08, 0.24, 0.32);
    }
    sp.roundPixels = false;
    sp.visible = false;
    return sp;
  }

  // Static buildings rely 100% on their exact zero-gap NW->SE baked atlas contact crease & shadow
  // (eliminates fuzzy round dark ovals bleeding out past straight 2:1 isometric walls!).
  // Dynamic moving actors still use dynamicAoPool cleanly.
  function createStaticStructureAo() {
    return null;
  }

  function placeDynamicAo(m, slotIdx, x, y, rx, ry, alpha, tint) {
    if (!m.dynamicAoPool || slotIdx >= m.dynamicAoPool.length) return slotIdx;
    const sp = m.dynamicAoPool[slotIdx];
    sp.position.set(x, y);
    sp.scale.set(rx / 24, ry / 24);
    sp.alpha = alpha;
    sp.tint = tint;
    sp.visible = true;
    return slotIdx + 1;
  }

  // Layer 3: Foreground Base-Overlap Micro-Tufts & Quarry Pebbles (STRICTLY ONLY onNaturalGround: true!)
  function createBaseOverlapTufts(PIXI, worldObjects, groundTex, subId, isOcean, def, idx) {
    if (!groundTex || !def.onNaturalGround || def.skipBaseTufts || def.isFoliage) return [];
    const tex = subId === 'quarry'
      ? (isOcean ? groundTex.oceanQuarryPebbleTex : groundTex.landQuarryPebbleTex)
      : (isOcean ? groundTex.oceanBaseTuftTex : groundTex.landBaseTuftTex);
    if (!tex) return [];

    const tufts = [];
    const count = (def.isHearth || def.shadowRx < 20) ? 1 : 2;

    for (let k = 0; k < count; k++) {
      const h1 = hash2(idx * 13 + k * 7, def.x * 0.17 + def.y * 0.11);
      const h2 = hash2(def.y * 0.19 + k * 5, idx * 9 + 3.7);
      let ox;
      let oy;
      if (count === 1) {
        ox = (h1 - 0.5) * def.shadowRx * 0.64;
        oy = def.shadowRy * (0.16 + h2 * 0.20);
      } else {
        const side = k === 0 ? -1 : 1;
        ox = side * def.shadowRx * (0.42 + h1 * 0.20);
        oy = def.shadowRy * (0.12 + h2 * 0.22);
      }

      const sc = lerp(0.34, 0.46, h1);
      const flipX = (k === 0 ? (h2 > 0.45 ? 1 : -1) : (h2 > 0.55 ? -1 : 1));

      const sp = new PIXI.Sprite(tex);
      sp.anchor.set(0.5, 0.86);
      sp.position.set(def.x + ox, def.y + oy);
      sp.scale.set(sc * flipX, sc);
      sp.alpha = lerp(0.58, 0.74, h2);
      sp.tint = 0xffffff;
      sp.zIndex = def.y + 1.5;
      sp.roundPixels = false;
      sp.visible = false;
      worldObjects.addChild(sp);
      tufts.push(sp);
    }

    return tufts;
  }

  // Layer 4: Ocean Live Underwater Caustic Veil + Land Golden Sunlit Atmospheric Shafts
  function createAtmosphereOverlays(PIXI, groundTex) {
    const ADD_BLEND = (PIXI.BLEND_MODES && PIXI.BLEND_MODES.ADD !== undefined) ? PIXI.BLEND_MODES.ADD : 1;

    // Ocean: 2 seamlessly drifting overlapping underwater caustic sheets (ADD, alpha 0.068)
    const oceanCausticOverlay = new PIXI.Container();
    oceanCausticOverlay.name = 'district_ocean_caustic_overlay';
    const causticSheetA = new PIXI.TilingSprite(groundTex.oceanCausticTex, VIEW_W, VIEW_H);
    causticSheetA.blendMode = ADD_BLEND;
    causticSheetA.tint = 0x5eead4;
    causticSheetA.alpha = 0.068;
    causticSheetA.tileScale.set(1.18, 0.72);
    oceanCausticOverlay.addChild(causticSheetA);

    const causticSheetB = new PIXI.TilingSprite(groundTex.oceanCausticTex, VIEW_W, VIEW_H);
    causticSheetB.blendMode = ADD_BLEND;
    causticSheetB.tint = 0x38bdf8;
    causticSheetB.alpha = 0.068;
    causticSheetB.tileScale.set(0.86, 0.56);
    causticSheetB.tilePosition.set(112, 64);
    oceanCausticOverlay.addChild(causticSheetB);

    // Land: Subtle warm NW -> SE Mediterranean afternoon sunlight shafts (ADD, alpha ~0.042, 0xfff0c8)
    const landSunbeamOverlay = new PIXI.Container();
    landSunbeamOverlay.name = 'district_land_sunbeam_overlay';
    const beamConfigs = [
      { bx: 155, by: 165, sx: 1.55, sy: 4.2, baseAlpha: 0.042, phase: 0.4, speed: 0.24, sway: 16 },
      { bx: 350, by: 180, sx: 1.95, sy: 4.6, baseAlpha: 0.044, phase: 2.1, speed: 0.19, sway: 20 },
      { bx: 520, by: 155, sx: 1.45, sy: 4.0, baseAlpha: 0.040, phase: 3.9, speed: 0.22, sway: 14 }
    ];
    const sunbeamSprites = [];
    for (let i = 0; i < beamConfigs.length; i++) {
      const cfg = beamConfigs[i];
      const sp = new PIXI.Sprite(groundTex.sunbeamTex);
      sp.anchor.set(0.5, 0.5);
      sp.blendMode = ADD_BLEND;
      sp.tint = 0xfff0c8;
      sp.rotation = -0.58; // Top points NW (-0.55, -0.84), bottom sweeps SE (+0.55, +0.84)
      sp.scale.set(cfg.sx, cfg.sy);
      sp.position.set(cfg.bx, cfg.by);
      sp.alpha = cfg.baseAlpha;
      landSunbeamOverlay.addChild(sp);
      sunbeamSprites.push({ sprite: sp, cfg: cfg });
    }

    return {
      oceanCausticOverlay: oceanCausticOverlay,
      causticSheetA: causticSheetA,
      causticSheetB: causticSheetB,
      landSunbeamOverlay: landSunbeamOverlay,
      sunbeamSprites: sunbeamSprites
    };
  }

  function updateAtmosphereOverlays(m, t, isOcean) {
    if (!m.oceanCausticOverlay || !m.landSunbeamOverlay) return;
    if (isOcean) {
      m.oceanCausticOverlay.visible = true;
      m.landSunbeamOverlay.visible = false;
      const ax = ((t * 11.5) % 256 + 256) % 256;
      const ay = ((t * 7.2 + Math.sin(t * 0.65) * 8.0) % 256 + 256) % 256;
      const bx = ((112.0 - t * 8.4 + Math.cos(t * 0.52) * 10.0) % 256 + 256) % 256;
      const by = ((64.0 + t * 5.8) % 256 + 256) % 256;
      m.causticSheetA.tilePosition.set(ax, ay);
      m.causticSheetB.tilePosition.set(bx, by);
      m.causticSheetA.alpha = 0.068 * (0.90 + 0.10 * Math.sin(t * 1.15));
      m.causticSheetB.alpha = 0.068 * (0.90 + 0.10 * Math.cos(t * 0.95 + 1.2));
    } else {
      m.oceanCausticOverlay.visible = false;
      m.landSunbeamOverlay.visible = true;
      for (let i = 0; i < m.sunbeamSprites.length; i++) {
        const sb = m.sunbeamSprites[i];
        const cfg = sb.cfg;
        sb.sprite.position.set(
          cfg.bx + Math.sin(t * cfg.speed + cfg.phase) * cfg.sway,
          cfg.by + Math.cos(t * cfg.speed * 0.8 + cfg.phase) * 6.0
        );
        sb.sprite.alpha = cfg.baseAlpha * (0.86 + 0.14 * Math.sin(t * 0.55 + cfg.phase));
      }
    }
  }

  // =========================================================================
  // 5. Scene Construction & Dynamic Rebuild
  // =========================================================================
  function createWorkParticles(m, x, y, kind, isOcean) {
    const colors = isOcean
      ? [0x67e8f9, 0x38bdf8, 0xa5f3fc, 0x2dd4bf]
      : (kind === 'forge' ? [0xfde047, 0xf97316, 0xfef08a]
      : (kind === 'farm' ? [0xfde047, 0xbef264, 0xfef3c7]
      : (kind === 'stone' ? [0xe2e8f0, 0xd6d3d1, 0xfef3c7]
      : (kind === 'water' ? [0xbae6fd, 0x7dd3fc, 0xffffff]
      : [0xfef08a, 0xfbbf24, 0xfde68a]))));

    const count = 4;
    for (let i = 0; i < count; i++) {
      const ang = -Math.PI * 0.85 + Math.random() * Math.PI * 0.7;
      const spd = 16 + Math.random() * 24;
      m.workSparks.push({
        x: x,
        y: y - 7,
        vx: Math.cos(ang) * spd,
        vy: Math.sin(ang) * spd - 8,
        col: colors[i % colors.length],
        size: i % 2 === 0 ? 2 : 1.5,
        age: 0,
        dur: 0.36 + Math.random() * 0.16
      });
    }
    if (m.workSparks.length > 64) {
      m.workSparks.splice(0, m.workSparks.length - 64);
    }
  }

  function clearContainerChildrenSafely(container) {
    if (!container) return;
    while (container.children.length > 0) {
      const ch = container.removeChildAt(0);
      destroyNodeSafely(ch);
    }
  }

  function rebuildDistrictEntities(m, core, state, profile) {
    const PIXI = core.PIXI || window.PIXI;
    const subId = m.subId;
    const isOcean = m.isOcean;
    const era = m.era;

    // Clear old dynamic layer children safely (never destroy shared atlas or procedural ground textures!)
    clearContainerChildrenSafely(m.groundApronLayer);
    clearContainerChildrenSafely(m.staticAoLayer);
    clearContainerChildrenSafely(m.worldObjects);

    const bp = buildDistrictBlueprint(subId, state, isOcean, era);
    m.structures = [];
    m.hotspots = bp.hotspots;
    m.waypoints = bp.waypoints;
    m.smokeEmitters = [];
    m.windmillNodes = [];
    m.ships = [];
    m.workers = [];
    m.raiders = [];
    m.wildlife = [];
    m.pest = null;
    m.groundDecalCount = 0;
    m.baseTuftCount = 0;

    // Layer 1a: Subtle compacted-earth footpath spurs (ONLY open Land grass/dirt yards)
    if (m.groundPathGfx) {
      buildDistrictFootpaths(m.groundPathGfx, PIXI, subId, isOcean, bp.structures);
    }

    // 1. Place Buildings, Wonders & Framing Props (y-sorted) + Natural-Ground Stains, Tight Contact AO & Micro-Tufts
    for (let i = 0; i < bp.structures.length; i++) {
      const def = bp.structures[i];
      const sp = new PIXI.Sprite(PIXI.Texture.EMPTY);
      sp.position.set(def.x, def.y);
      sp.scale.set(def.scale, def.scale);
      sp.alpha = def.alpha;
      sp.zIndex = Math.round(def.sortY);
      sp.roundPixels = false;
      sp.visible = false;
      m.worldObjects.addChild(sp);

      // Layer 1b: Subtle darkened depression stain (STRICTLY ONLY for onNaturalGround structures!)
      const decalSp = createStructureDecalSprite(PIXI, m.groundTex, subId, isOcean, def, i);
      if (decalSp && m.groundApronLayer) {
        m.groundApronLayer.addChild(decalSp);
        m.groundDecalCount++;
      }

      // Layer 2: Tight radial softShadowTex Contact AO reinforcing zero-gap baked atlas shadows
      const aoSp = createStaticStructureAo(PIXI, m.groundTex && m.groundTex.softShadowTex, def, isOcean);
      if (aoSp && m.staticAoLayer) {
        m.staticAoLayer.addChild(aoSp);
      }

      // Layer 3: Crisp foreground micro-tufts / quarry pebbles (STRICTLY ONLY for onNaturalGround structures!)
      const tuftSprites = createBaseOverlapTufts(PIXI, m.worldObjects, m.groundTex, subId, isOcean, def, i);
      m.baseTuftCount += tuftSprites.length;

      const st = Object.assign({}, def, {
        sprite: sp,
        decalSprite: decalSp,
        contactAoSprite: aoSp,
        tuftSprites: tuftSprites,
        boundKey: ''
      });
      m.structures.push(st);

      if (def.smoke || def.steam) {
        m.smokeEmitters.push({
          x: def.x + (def.smokeOx || 0),
          y: def.y + (def.smokeOy || -52),
          steam: !!def.steam,
          phase: i * 0.37
        });
      }
      if (def.windmill) {
        m.windmillNodes.push({
          x: def.x + (isOcean ? 0 : -4),
          y: def.y - 44 * def.scale,
          scale: def.scale,
          phase: i * 1.9
        });
      }
    }

    // 2. Spawn 4-Phase Articulated Living Species Workers (strictly scaled by real pop, 1 on Day 1!)
    const pop = Math.max(1, Math.floor((state && typeof state.pop === 'number') ? state.pop : 1));
    const workerCount = subId === 'ocean'
      ? clamp(Math.min(pop, 3), 1, 3)
      : clamp(Math.min(pop, Math.max(1, Math.floor(2 + pop / 6))), 1, 9);
    const wps = bp.waypoints;
    for (let i = 0; i < workerCount; i++) {
      const startIdx = wps.length > 0 ? (i % wps.length) : 0;
      const nextIdx = wps.length > 1 ? ((i + 1 + (i % 2)) % wps.length) : 0;
      const startWp = wps[startIdx] || { x: 320, y: 220, work: true, kind: 'craft' };
      const sp = new PIXI.Sprite(PIXI.Texture.EMPTY);
      sp.anchor.set(0.5, 0.88);
      sp.roundPixels = false;
      sp.visible = false;
      m.worldObjects.addChild(sp);

      m.workers.push({
        id: 'worker_' + i,
        idx: i,
        sprite: sp,
        boundKey: '',
        x: startWp.x + ((i % 3) - 1) * 8,
        y: startWp.y + (((i + 1) % 3) - 1) * 5,
        targetIdx: nextIdx,
        mode: i % 2 === 0 ? 'work' : 'walk',
        workKind: startWp.kind || 'craft',
        workTimer: 1.8 + (i % 4) * 0.65,
        workCycle: (i * 0.31) % 1.0,
        sparkFired: false,
        speed: 22 + (i % 4) * 4.5,
        facing: i % 2 === 0 ? 1 : -1,
        targetH: subId === 'ocean' ? 20 : 22,
        baseScale: subId === 'ocean' ? 0.40 : 0.44,
        walkPhase: i * 1.4,
        hopTimer: 0
      });
    }

    // 3. District-Specific Living Ships, Livestock, Wildlife & Pests
    if (subId === 'river') {
      const wharfCnt = getBldCount(state, 'harbor_wharf');
      if (wharfCnt > 0) {
        const riverShips = isOcean
          ? [
              { ax: 382, ay: 332, bx: 540, by: 196, speed: 0.10, phase: 0.35, scale: 1.22, targetH: era >= 3 ? 34 : 30, isLead: true },
              { ax: 432, ay: 342, bx: 534, by: 254, speed: 0.08, phase: 3.1, scale: 1.02, targetH: 25, isLead: false }
            ]
          : [
              { ax: 416, ay: 324, bx: 592, by: 204, speed: 0.11, phase: 0.15, scale: 1.24, targetH: era >= 3 ? 34 : 30, isLead: true },
              { ax: 492, ay: 334, bx: 616, by: 254, speed: 0.085, phase: 3.1, scale: 1.04, targetH: 25, isLead: false }
            ];
        const shipLimit = wharfCnt >= 2 ? riverShips.length : 1;
        for (let i = 0; i < shipLimit; i++) {
          const rs = riverShips[i];
          const sp = new PIXI.Sprite(PIXI.Texture.EMPTY);
          sp.anchor.set(0.5, 0.72);
          sp.roundPixels = false;
          sp.visible = false;
          m.worldObjects.addChild(sp);
          m.ships.push(Object.assign({}, rs, {
            id: 'river_ship_' + i,
            sprite: sp,
            boundKey: '',
            x: lerp(rs.ax, rs.bx, 0.5),
            y: lerp(rs.ay, rs.by, 0.5),
            dirX: 1,
            boost: 0,
            u: 0
          }));
        }
      }
    } else if (subId === 'ocean') {
      const wharfCnt = getBldCount(state, 'harbor_wharf');
      const fleetDefs = [
        { id: 'flagship', isLead: true, cx: 418, cy: 202, ampX: 108, ampY: 22, freq: 0.25, phase: 0.18, scale: 1.58, targetH: era >= 3 ? 44 : 38 },
        { id: 'escort_1', isLead: false, cx: 342, cy: 266, ampX: 74, ampY: 16, freq: 0.21, phase: 2.35, scale: 1.28, targetH: 30 },
        { id: 'escort_2', isLead: false, cx: 492, cy: 136, ampX: 82, ampY: 14, freq: 0.19, phase: 4.10, scale: 1.06, targetH: 25 }
      ];
      const fleetLimit = wharfCnt >= 2 || era >= 3 ? 3 : (wharfCnt >= 1 ? 2 : 1);
      for (let i = 0; i < fleetLimit; i++) {
        const fd = fleetDefs[i];
        const sp = new PIXI.Sprite(PIXI.Texture.EMPTY);
        sp.anchor.set(0.5, 0.72);
        sp.roundPixels = false;
        sp.visible = false;
        m.worldObjects.addChild(sp);
        m.ships.push(Object.assign({}, fd, {
          sprite: sp,
          boundKey: '',
          x: fd.cx,
          y: fd.cy,
          dirX: 1,
          boost: 0,
          u: 0
        }));
      }
    }

    if (subId === 'farm') {
      // Livestock sheep strictly when pasture > 0 on Land; natural reef fish in Ocean canal
      const shouldSpawnCritters = isOcean || getBldCount(state, 'pasture') > 0;
      if (shouldSpawnCritters) {
        const critterCoords = isOcean
          ? [{ x: 422, y: 66 }, { x: 534, y: 144 }, { x: 578, y: 170 }]
          : [{ x: 46, y: 256 }, { x: 62, y: 274 }, { x: 42, y: 286 }];
        for (let i = 0; i < critterCoords.length; i++) {
          const cc = critterCoords[i];
          const sp = new PIXI.Sprite(PIXI.Texture.EMPTY);
          sp.anchor.set(0.5, 0.8);
          sp.roundPixels = false;
          sp.visible = false;
          m.worldObjects.addChild(sp);
          m.wildlife.push({
            idx: i,
            sprite: sp,
            boundKey: '',
            baseX: cc.x,
            baseY: cc.y,
            x: cc.x,
            y: cc.y,
            phase: i * 2.1,
            mode: 'farm_critter'
          });
        }
      }

      // Interactive Farm Pest (only once actual farm plots are built)
      if (getBldCount(state, 'farm') > 0) {
        const pestX = isOcean ? 456 : 476;
        const pestY = isOcean ? 240 : 238;
        const pestSp = new PIXI.Sprite(PIXI.Texture.EMPTY);
        pestSp.anchor.set(0.5, 0.78);
        pestSp.roundPixels = false;
        pestSp.visible = false;
        m.worldObjects.addChild(pestSp);
        m.pest = {
          id: 'farm_pest',
          sprite: pestSp,
          boundKey: '',
          baseX: pestX,
          baseY: pestY,
          x: pestX,
          y: pestY,
          respawnTimer: 0,
          alive: true
        };
      }
    } else if (subId === 'ocean') {
      // Pure wildlife: 3 seabird flocks (Land) OR 3 jellyfish + 3 reef fish + 1 sea ray (Ocean)
      const count = isOcean ? 7 : 3;
      for (let i = 0; i < count; i++) {
        const sp = new PIXI.Sprite(PIXI.Texture.EMPTY);
        sp.anchor.set(0.5, 0.5);
        sp.roundPixels = false;
        sp.visible = false;
        m.worldObjects.addChild(sp);
        m.wildlife.push({
          idx: i,
          sprite: sp,
          boundKey: '',
          isJelly: isOcean && i < 3,
          isSeaRay: isOcean && i === 6,
          x: 240 + (i * 63) % 360,
          y: 52 + (i * 47) % 250,
          vx: (i % 2 === 0 ? 1 : -1) * (14 + (i % 3) * 6),
          amp: 7 + (i % 3) * 3,
          freq: 0.9 + (i % 4) * 0.28,
          phase: i * 1.17,
          mode: 'ocean_wildlife'
        });
      }
    }

    // 4. Active Raid Invaders (when state.raid && state.raid.active in center/quarry/river)
    if (state && state.raid && state.raid.active && (subId === 'center' || subId === 'quarry' || subId === 'river')) {
      const rAnchors = subId === 'center'
        ? [{ x: 112, y: 214 }, { x: 528, y: 214 }, { x: 320, y: 318 }]
        : (subId === 'quarry'
          ? [{ x: 124, y: 292 }, { x: 356, y: 304 }]
          : [{ x: 138, y: 274 }, { x: 244, y: 266 }]);
      for (let i = 0; i < rAnchors.length; i++) {
        const ra = rAnchors[i];
        const sp = new PIXI.Sprite(PIXI.Texture.EMPTY);
        sp.anchor.set(0.5, 0.85);
        sp.roundPixels = false;
        sp.visible = false;
        m.worldObjects.addChild(sp);
        m.raiders.push({
          id: 'raider_' + i,
          idx: i,
          sprite: sp,
          boundKey: '',
          baseX: ra.x,
          baseY: ra.y,
          x: ra.x,
          y: ra.y,
          phase: i * 1.9
        });
      }
    }
  }

  function fitBackgroundSprite(m, core, tex) {
    if (!m || !m.bgSprite || !tex || !tex.baseTexture || !tex.baseTexture.valid) return;
    const PIXI = (core && core.PIXI) || window.PIXI;
    if (PIXI && PIXI.SCALE_MODES && tex.baseTexture.scaleMode !== PIXI.SCALE_MODES.LINEAR) {
      tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
    }
    const tw = (tex.orig && tex.orig.width) || tex.width || VIEW_W;
    const th = (tex.orig && tex.orig.height) || tex.height || VIEW_H;
    m.bgSprite.texture = tex;
    m.bgSprite.scale.set(VIEW_W / Math.max(1, tw), VIEW_H / Math.max(1, th));
    m.bgSprite.width = VIEW_W;
    m.bgSprite.height = VIEW_H;
    m.bgSprite.position.set(0, 0);
    m.bgSprite.visible = true;
    m.fallbackGfx.visible = false;
    m.bgLoaded = true;
  }

  function ensureBackgroundTexture(m, core) {
    const targetKey = getBgKey(m.subId, m.isOcean);
    if (m.bgKey !== targetKey) {
      m.bgKey = targetKey;
      m.bgLoaded = false;
      m.bgSprite.visible = false;
      m.fallbackGfx.visible = true;
      drawDistrictFallback(m.fallbackGfx, m.subId, m.isOcean);
    }
    if (m.bgLoaded) {
      if (Math.abs(m.bgSprite.width - VIEW_W) > 0.5 || Math.abs(m.bgSprite.height - VIEW_H) > 0.5) {
        fitBackgroundSprite(m, core, m.bgSprite.texture);
      }
      return;
    }

    const cached = getSafeTexture(core, targetKey, m.isOcean);
    if (cached) {
      fitBackgroundSprite(m, core, cached);
      return;
    }

    if (m.bgPendingKey !== targetKey && core && core.assets && typeof core.assets.loadTexture === 'function') {
      m.bgPendingKey = targetKey;
      const serial = m.serial;
      core.assets.loadTexture(targetKey).then(function (tex) {
        if (!mounted || mounted.serial !== serial) return;
        if (mounted.bgKey !== targetKey) return;
        if (tex && tex.baseTexture && tex.baseTexture.valid) {
          fitBackgroundSprite(mounted, core, tex);
        }
      });
    }
  }

  // =========================================================================
  // 6. Per-Frame Animation, Shaders, Particles & HiDPI DOM Overlay Sync
  // =========================================================================
  function drawLighthouseBeam(gfx, isOcean, t) {
    const crown = isOcean ? OCEAN_SEA_LIGHTHOUSE_CROWN : OCEAN_LAND_LIGHTHOUSE_CROWN;
    const cx = crown.x;
    const cy = crown.y;
    const pulse = 0.5 + 0.5 * Math.sin(t * 3.4);

    if (!isOcean) {
      // Sweeping golden lighthouse cone
      const sweepAng = 0.30 + Math.sin(t * 0.65) * 0.62;
      const tiers = [
        { len: 300, spread: 0.16, col: 0xfef08a, alpha: 0.045 },
        { len: 215, spread: 0.12, col: 0xfef08a, alpha: 0.075 },
        { len: 135, spread: 0.08, col: 0xfef9c3, alpha: 0.12 }
      ];
      for (let i = 0; i < tiers.length; i++) {
        const tr = tiers[i];
        gfx.beginFill(tr.col, tr.alpha);
        gfx.drawPolygon([
          cx, cy,
          cx + Math.cos(sweepAng - tr.spread) * tr.len,
          cy + Math.sin(sweepAng - tr.spread) * tr.len,
          cx + Math.cos(sweepAng + tr.spread) * tr.len,
          cy + Math.sin(sweepAng + tr.spread) * tr.len
        ]);
        gfx.endFill();
      }
      const flare = 4.5 + pulse * 2.0;
      gfx.beginFill(0xfef08a, 0.45);
      gfx.drawCircle(cx, cy, flare + 3);
      gfx.endFill();
      gfx.beginFill(0xffffff, 0.92);
      gfx.drawRect(cx - flare, cy - 1, flare * 2, 2);
      gfx.drawRect(cx - 1, cy - flare, 2, flare * 2);
      gfx.endFill();
    } else {
      // Bioluminescent cyan sonar sweep + expanding radar rings
      const sweepAng = 0.34 + Math.sin(t * 0.72) * 0.60;
      const tiers = [
        { len: 295, spread: 0.18, col: 0x22d3ee, alpha: 0.05 },
        { len: 210, spread: 0.11, col: 0x38bdf8, alpha: 0.085 },
        { len: 130, spread: 0.06, col: 0x67e8f9, alpha: 0.135 }
      ];
      for (let i = 0; i < tiers.length; i++) {
        const tr = tiers[i];
        gfx.beginFill(tr.col, tr.alpha);
        gfx.drawPolygon([
          cx, cy,
          cx + Math.cos(sweepAng - tr.spread) * tr.len,
          cy + Math.sin(sweepAng - tr.spread) * tr.len,
          cx + Math.cos(sweepAng + tr.spread) * tr.len,
          cy + Math.sin(sweepAng + tr.spread) * tr.len
        ]);
        gfx.endFill();
      }
      gfx.beginFill(0x67e8f9, 0.55 + pulse * 0.3);
      gfx.drawCircle(cx, cy, 5 + pulse * 2);
      gfx.endFill();
      for (let r = 0; r < 2; r++) {
        const phase = (t * 0.42 + r * 0.5) % 1.0;
        gfx.lineStyle(1.3, 0x67e8f9, (1 - phase) * 0.34);
        gfx.drawCircle(cx, cy, 14 + phase * 220);
      }
      gfx.lineStyle(0);
    }
  }

  function updateFrame(m, core, dt, t, state, profile, meta) {
    const isOcean = m.isOcean;
    const era = m.era;
    const subId = m.subId;
    const renderedKeys = m._renderedKeySet;
    renderedKeys.clear();

    ensureBackgroundTexture(m, core);
    if (m.bgLoaded) renderedKeys.add(m.bgKey);

    // Update GPU Filters
    if (m.waterFilter) {
      m.waterFilter.setTime(t);
      m.waterFilter.setOcean(isOcean);
    }
    if (m.seasonFilter) {
      m.seasonFilter.setTime(t);
      m.seasonFilter.setOcean(isOcean);
      m.seasonFilter.setSeason(getSeasonProgress(meta, state));
    }

    const fxGfx = m.ambientFxGfx;
    const floorGfx = m.portalFloorGfx;
    const hoverGfx = m.hoverGfx;
    fxGfx.clear();
    floorGfx.clear();
    hoverGfx.clear();

    const aoTint = isOcean ? 0x031624 : 0x1a140c;
    let dynAoIdx = 0;

    // 1. Bind Structures & Sync Natural-Ground Stains, Tight Contact AO & Base Micro-Tufts
    for (let i = 0; i < m.structures.length; i++) {
      const st = m.structures[i];
      const activeKey = st.rawActorKey ? resolveActorKey(core, st.rawActorKey, isOcean) : st.spriteKey;
      const tex = getSafeTexture(core, activeKey, isOcean);
      if (tex) {
        if (st.boundKey !== activeKey || !st.sprite.visible) {
          st.sprite.texture = tex;
          applySpriteAnchor(core, st.sprite, activeKey, 0.5, 0.84);
          if (typeof st.targetH === 'number' && st.targetH > 0) {
            const effScale = computeTargetScale(core, activeKey, tex, st.targetH, 24);
            st.sprite.scale.set(effScale, effScale);
          } else {
            st.sprite.scale.set(st.scale, st.scale);
          }
          st.sprite.visible = true;
          st.boundKey = activeKey;

          // Reveal ground-integration helpers seamlessly as soon as atlas/async texture resolves
          if (st.decalSprite) st.decalSprite.visible = true;
          if (st.contactAoSprite) st.contactAoSprite.visible = true;
          if (st.tuftSprites) {
            for (let k = 0; k < st.tuftSprites.length; k++) {
              st.tuftSprites[k].visible = true;
            }
          }
        }
        renderedKeys.add(activeKey);

        // Completed Wonder aura & motes
        if (st.isWonder) {
          const glow = 0.5 + 0.5 * Math.sin(t * 2.4 + i * 1.4);
          if (st.completed) {
            fxGfx.beginFill(isOcean ? 0x38bdf8 : 0xfde047, 0.11 + glow * 0.08);
            fxGfx.drawEllipse(st.x, st.y - 26, 24 + glow * 3, 12 + glow * 2);
            fxGfx.endFill();
            for (let p = 0; p < 3; p++) {
              const life = (t * 0.45 + p * 0.33 + i * 0.2) % 1.0;
              const mx = st.x + Math.cos(t * 1.6 + p * 2.1) * 16;
              const my = st.y - 16 - life * 32;
              fxGfx.beginFill(isOcean ? 0xa5f3fc : 0xfef08a, (1 - life) * 0.72);
              fxGfx.drawRect(Math.round(mx), Math.round(my), 2, 2);
              fxGfx.endFill();
            }
          } else {
            // Subtle progress scaffolding shimmer for partial wonders (stage 1..3)
            fxGfx.lineStyle(1, isOcean ? 0x67e8f9 : 0xfbbf24, 0.32 + glow * 0.22);
            fxGfx.drawEllipse(st.x, st.y + 1, 26, 9);
            fxGfx.lineStyle(0);
          }
        }

        // Central hearth glow / embers (Land) OR hydrothermal pearl plume (Ocean)
        if (st.isHearth) {
          const hp = 0.5 + 0.5 * Math.sin(t * 6.0);
          const hx = st.x;
          const hy = st.y - 6;
          if (isOcean) {
            fxGfx.beginFill(0x22d3ee, 0.18 + hp * 0.12);
            fxGfx.drawEllipse(hx, hy + 4, 22 + hp * 4, 10 + hp * 2);
            fxGfx.endFill();
            for (let b = 0; b < 8; b++) {
              const life = (t * 0.56 + b * 0.125) % 1.0;
              const bx = hx + Math.sin(t * 3.1 + b * 2.0) * (3 + life * 7);
              const by = hy - life * 28;
              fxGfx.beginFill(b % 2 === 0 ? 0xa5f3fc : 0x38bdf8, (1 - life) * 0.8);
              fxGfx.drawCircle(Math.round(bx), Math.round(by), b % 3 === 0 ? 1.8 : 1.2);
              fxGfx.endFill();
            }
          } else {
            fxGfx.beginFill(0xf59e0b, 0.16 + hp * 0.10);
            fxGfx.drawEllipse(hx, hy + 4, 18 + hp * 3, 9 + hp * 2);
            fxGfx.endFill();
            for (let e = 0; e < 6; e++) {
              const life = (t * 0.9 + e * 0.166) % 1.0;
              const ex = hx + Math.sin(t * 4.4 + e * 2.3) * (2 + life * 5);
              const ey = hy - life * 24;
              fxGfx.beginFill(e % 2 === 0 ? 0xfde047 : 0xf97316, (1 - life) * 0.88);
              fxGfx.drawRect(Math.round(ex), Math.round(ey), 2, 2);
              fxGfx.endFill();
            }
          }
        }

        // Academy observatory celestial astrolabe ring shimmer
        if (st.isObservatory) {
          const op = 0.5 + 0.5 * Math.sin(t * 2.8);
          const ox = st.x;
          const oy = st.y - 44;
          fxGfx.lineStyle(1, isOcean ? 0x67e8f9 : 0xfef08a, 0.34 + op * 0.24);
          fxGfx.drawEllipse(ox, oy, 16 + op * 2, 7);
          fxGfx.lineStyle(0);
          const sa = t * 1.9;
          fxGfx.beginFill(isOcean ? 0xa5f3fc : 0xffffff, 0.9);
          fxGfx.drawRect(Math.round(ox + Math.cos(sa) * 16), Math.round(oy + Math.sin(sa) * 7), 2, 2);
          fxGfx.drawRect(Math.round(ox - Math.cos(sa) * 16), Math.round(oy - Math.sin(sa) * 7), 2, 2);
          fxGfx.endFill();
        }
      }
    }

    // 2. Chimney Smoke / Hydrothermal Vents & Windmill / Turbine Motion
    for (let i = 0; i < m.smokeEmitters.length; i++) {
      const em = m.smokeEmitters[i];
      const count = em.steam ? 6 : 5;
      for (let k = 0; k < count; k++) {
        const life = (t * (em.steam ? 0.52 : 0.38) + k / count + em.phase) % 1.0;
        const px = em.x + life * (isOcean ? 4 : 14) + Math.sin(t * 2.2 + k * 2 + em.phase) * 2.8;
        const py = em.y - life * (em.steam ? 38 : 30);
        if (isOcean) {
          fxGfx.beginFill(em.steam ? 0x99f6e4 : 0x38bdf8, (1 - life) * 0.52);
          fxGfx.drawCircle(Math.round(px), Math.round(py), 1.5 + life * 2.4);
          fxGfx.endFill();
        } else {
          fxGfx.beginFill(em.steam ? 0xf8fafc : 0xd6cfc2, (1 - life) * (em.steam ? 0.36 : 0.28));
          fxGfx.drawCircle(Math.round(px), Math.round(py), 2.2 + life * 4.2);
          fxGfx.endFill();
        }
      }
    }

    for (let i = 0; i < m.windmillNodes.length; i++) {
      const wn = m.windmillNodes[i];
      const ang = t * (isOcean ? 2.1 : 1.55) + wn.phase;
      if (isOcean) {
        const p = 0.5 + 0.5 * Math.sin(ang * 2);
        fxGfx.beginFill(0x67e8f9, 0.16 + p * 0.16);
        fxGfx.drawCircle(Math.round(wn.x), Math.round(wn.y), 8 + p * 3);
        fxGfx.endFill();
        fxGfx.beginFill(0xa5f3fc, 0.72);
        fxGfx.drawCircle(Math.round(wn.x + Math.cos(ang) * 12), Math.round(wn.y + Math.sin(ang) * 12), 1.6);
        fxGfx.endFill();
      } else {
        // Subtle sunlit breeze trail orbiting windmill sails
        for (let b = 0; b < 2; b++) {
          const ba = ang + b * Math.PI;
          fxGfx.beginFill(0xfffbeb, 0.45);
          fxGfx.drawRect(Math.round(wn.x + Math.cos(ba) * 15 * wn.scale), Math.round(wn.y + Math.sin(ba) * 15 * wn.scale), 2, 2);
          fxGfx.endFill();
        }
      }
    }

    // 3. District-Specific Terrain FX (Canal glints, Ore seams, River currents, Ocean god-rays/bounty/beacon)
    if (subId === 'farm') {
      // Animated canal water sparkles along diagonal (322, 16) -> (628, 178)
      for (let s = 0; s < 10; s++) {
        const prog = (t * 0.14 + s * 0.1) % 1.0;
        const cx = lerp(322, 628, prog) + Math.sin(s * 2.4) * 8;
        const cy = lerp(14, 178, prog) + Math.cos(s * 1.9) * 5;
        const a = Math.sin(prog * Math.PI) * (isOcean ? 0.55 : 0.65);
        fxGfx.beginFill(isOcean ? 0x67e8f9 : 0xe0f2fe, a);
        fxGfx.drawRect(Math.round(cx), Math.round(cy), 5, 1.5);
        fxGfx.endFill();
      }
      // Ripe crop golden / emerald shimmer motes (Land: 500,250; Ocean: 456,254)
      const moteBaseX = isOcean ? 432 : 476;
      const moteBaseY = isOcean ? 264 : 262;
      for (let g = 0; g < 6; g++) {
        const life = (t * 0.65 + g * 0.166) % 1.0;
        const gx = moteBaseX + (g * 17) % 52;
        const gy = moteBaseY - life * 18 + Math.sin(g * 2.1) * 7;
        fxGfx.beginFill(isOcean ? 0x5eead4 : 0xfef08a, Math.sin(life * Math.PI) * 0.78);
        fxGfx.drawRect(Math.round(gx), Math.round(gy), 2, 2);
        fxGfx.endFill();
      }
    } else if (subId === 'quarry') {
      // Shimmering cliff ore veins along rock face y=58..108
      const veins = [[148, 86], [232, 72], [298, 92], [412, 78], [504, 96]];
      for (let i = 0; i < veins.length; i++) {
        const blink = 0.5 + 0.5 * Math.sin(t * 3.4 + i * 1.6);
        if (blink > 0.35) {
          fxGfx.beginFill(isOcean ? 0x67e8f9 : 0xfef08a, (blink - 0.35) * 1.1);
          fxGfx.drawRect(veins[i][0] - 2, veins[i][1], 5, 1);
          fxGfx.drawRect(veins[i][0], veins[i][1] - 2, 1, 5);
          fxGfx.endFill();
        }
      }
    } else if (subId === 'river') {
      // Flowing river / pelagic trench streamlines in lower-right water
      for (let s = 0; s < 8; s++) {
        const prog = (t * 0.15 + s * 0.125) % 1.0;
        const lx = lerp(378, 622, prog) + (s % 2) * 26;
        const ly = lerp(340, 206, prog) + (s % 3) * 14;
        const a = Math.sin(prog * Math.PI) * (isOcean ? 0.48 : 0.42);
        fxGfx.beginFill(isOcean ? 0x67e8f9 : 0xe0f2fe, a);
        fxGfx.drawRoundedRect(Math.round(lx - 10), Math.round(ly), 20, 1.5, 1);
        fxGfx.endFill();
      }
    } else if (subId === 'ocean') {
      if (isOcean) {
        // Underwater sunlit god-ray shafts
        for (let i = 0; i < 4; i++) {
          const rx = 180 + i * 125 + Math.sin(t * 0.45 + i) * 18;
          const alpha = 0.05 + 0.024 * Math.sin(t * 1.1 + i * 1.7);
          fxGfx.beginFill(0x67e8f9, alpha);
          fxGfx.drawPolygon([rx, 0, rx + 46, 0, rx - 34, VIEW_H, rx - 88, VIEW_H]);
          fxGfx.endFill();
        }
        // Deep-sea current streamlines
        for (let s = 0; s < 5; s++) {
          const prog = (t * 0.16 + s * 0.2) % 1.0;
          const lx = lerp(255, 625, prog);
          const ly = 200 + s * 18 + Math.sin(prog * 6.28 + s) * 8;
          fxGfx.beginFill(0x38bdf8, Math.sin(prog * Math.PI) * 0.42);
          fxGfx.drawRoundedRect(lx - 18, ly, 36, 2, 1);
          fxGfx.endFill();
        }
        // Pulsing cyan halos on the 7 seafloor channel beacons
        for (let i = 0; i < OCEAN_BUOYS.length; i++) {
          const bp = OCEAN_BUOYS[i];
          const p = 0.5 + 0.5 * Math.sin(t * 2.8 + i * 0.9);
          fxGfx.lineStyle(1, 0x67e8f9, 0.28 + p * 0.34);
          fxGfx.drawEllipse(bp.x, bp.y, 9 + p * 4, 5 + p * 2.2);
        }
        fxGfx.lineStyle(0);
      }

      // Bounty fishing / abyssal vent expanding rings
      if (m.bountyFlash > 0) m.bountyFlash = Math.max(0, m.bountyFlash - dt);
      const bx = isOcean ? 488 : 495;
      const by = isOcean ? 286 : 295;
      const bRing = isOcean ? 0x2dd4bf : 0xfde047;
      const bCore = isOcean ? 0x67e8f9 : 0xffffff;
      for (let r = 0; r < 2; r++) {
        const rp = (t * 0.72 + r * 0.5) % 1.0;
        const radX = 10 + rp * 24;
        fxGfx.lineStyle(1.3, bRing, (1 - rp) * 0.65);
        fxGfx.drawEllipse(bx, by, radX, radX * 0.54);
      }
      fxGfx.lineStyle(0);
      for (let f = 0; f < 6; f++) {
        const ang = t * (m.bountyFlash > 0 ? 4.4 : 2.1) + (Math.PI * 2 * f) / 6;
        const fx = bx + Math.cos(ang) * (12 + (f % 2) * 5);
        const fy = by + Math.sin(ang) * (6 + (f % 2) * 3) - (isOcean ? ((t * 14 + f * 5) % 16) : 0);
        fxGfx.beginFill(f % 2 === 0 ? bCore : bRing, 0.84);
        fxGfx.drawRect(Math.round(fx), Math.round(fy), isOcean ? 2 : 3, 2);
        fxGfx.endFill();
      }

      // Sweeping lighthouse / sonar beacon cone (only when tower/beacon is built)
      if (m.structures.some(function (s) { return !!s.isLighthouse; })) {
        drawLighthouseBeam(fxGfx, isOcean, t);
      }
    }

    // 4. Update Animated Trade Vessels (river & ocean)
    for (let i = 0; i < m.ships.length; i++) {
      const sh = m.ships[i];
      if (sh.boost > 0) sh.boost = Math.max(0, sh.boost - dt);
      const spdMul = sh.boost > 0 ? 2.3 : 1.0;
      const prevX = sh.x;

      if (subId === 'river') {
        sh.u += dt * sh.speed * spdMul;
        const pp = 0.5 + 0.5 * Math.sin(sh.phase + sh.u * Math.PI * 2);
        sh.x = lerp(sh.ax, sh.bx, pp);
        sh.y = lerp(sh.ay, sh.by, pp) + Math.sin(t * 2.2 + i) * 2.5;
      } else {
        sh.u += dt * sh.freq * spdMul;
        const ang = sh.phase + sh.u;
        sh.x = sh.cx + Math.sin(ang) * sh.ampX;
        sh.y = sh.cy + Math.sin(ang * 2.0) * sh.ampY;
      }
      if (Math.abs(sh.x - prevX) > 0.002) sh.dirX = (sh.x - prevX) >= 0 ? 1 : -1;

      let rawVesselKey;
      if (isOcean) {
        rawVesselKey = sh.isLead
          ? (era >= 3 ? 'spr_iron_sub_freighter' : 'spr_bronze_sub_pod')
          : 'spr_ocean_convoy';
      } else {
        rawVesselKey = sh.isLead
          ? (era >= 3 ? 'spr_iron_carrack' : 'spr_bronze_galley')
          : 'spr_bronze_galley';
      }
      const vesselKey = resolveActorKey(core, rawVesselKey, isOcean);
      const vTex = getSafeTexture(core, vesselKey, isOcean);
      if (vTex) {
        if (sh.boundKey !== vesselKey || !sh.sprite.visible) {
          sh.sprite.texture = vTex;
          applySpriteAnchor(core, sh.sprite, vesselKey, 0.5, 0.72);
          sh.sprite.visible = true;
          sh.boundKey = vesselKey;
          sh.effScale = computeTargetScale(core, vesselKey, vTex, sh.targetH || Math.round(sh.scale * 24), 24);
        }
        renderedKeys.add(vesselKey);
        const effScale = sh.effScale || sh.scale;
        const bob = Math.sin(t * 2.6 + i * 1.7) * 1.8;
        sh.sprite.position.set(sh.x, sh.y + bob);
        sh.sprite.scale.set(sh.dirX * effScale, effScale);
        sh.sprite.rotation = Math.cos(t * 2.2 + i) * 0.03;
        sh.sprite.zIndex = Math.round(sh.y);

        // Soft radial water shadow & V-wake trail
        dynAoIdx = placeDynamicAo(
          m, dynAoIdx,
          sh.x, sh.y + 7 * sh.scale,
          18 * sh.scale, 6.2 * sh.scale,
          0.34,
          isOcean ? 0x03111f : 0x0a2e4d
        );

        const wakeDir = -sh.dirX;
        const wx0 = sh.x + wakeDir * 12 * sh.scale;
        const wy0 = sh.y + 6 * sh.scale;
        const wakeCol = isOcean ? 0x67e8f9 : 0xe0f2fe;
        const trailN = sh.boost > 0 ? 6 : 4;
        for (let w = 0; w < trailN; w++) {
          const frac = ((t * (sh.boost > 0 ? 2.4 : 1.3) + w / trailN) % 1.0);
          const dist = frac * (24 + (sh.boost > 0 ? 14 : 0)) * sh.scale;
          const syOff = frac * 6.5 * sh.scale;
          const alpha = (1 - frac) * (sh.boost > 0 ? 0.82 : 0.56);
          fxGfx.beginFill(wakeCol, alpha);
          fxGfx.drawRect(Math.round(wx0 + wakeDir * dist), Math.round(wy0 - syOff), 3.5, 1.5);
          fxGfx.drawRect(Math.round(wx0 + wakeDir * dist), Math.round(wy0 + syOff), 3.5, 1.5);
          fxGfx.endFill();
        }
      }
    }

    // 5. Update 4-Phase Articulated Living Species Workers!
    const rawSpKey = resolveSpeciesKey(state, profile, isOcean);
    const spKey = resolveActorKey(core, rawSpKey, isOcean);
    const spTex = getSafeTexture(core, spKey, isOcean);
    const wps = m.waypoints;

    for (let i = 0; i < m.workers.length; i++) {
      const wk = m.workers[i];
      if (wk.hopTimer > 0) wk.hopTimer = Math.max(0, wk.hopTimer - dt);

      if (spTex && (wk.boundKey !== spKey || !wk.sprite.visible)) {
        wk.sprite.texture = spTex;
        applySpriteAnchor(core, wk.sprite, spKey, 0.5, 0.88);
        wk.baseScale = computeTargetScale(core, spKey, spTex, wk.targetH || (subId === 'ocean' ? 20 : 22), 48);
        wk.sprite.visible = true;
        wk.boundKey = spKey;
      }

      let drawX = wk.x;
      let drawY = wk.y;
      let scaleX = wk.facing * wk.baseScale;
      let scaleY = wk.baseScale;
      let rot = 0;

      if (wk.mode === 'walk' && wps.length > 0) {
        const tgt = wps[wk.targetIdx % wps.length];
        const dx = tgt.x - wk.x;
        const dy = tgt.y - wk.y;
        const dist = Math.hypot(dx, dy);
        if (dist <= 3.5) {
          wk.x = tgt.x;
          wk.y = tgt.y;
          if (tgt.work) {
            wk.mode = 'work';
            wk.workKind = tgt.kind || 'craft';
            wk.workTimer = 2.4 + ((i * 7 + Math.floor(t)) % 3) * 0.65;
            wk.workCycle = 0;
            wk.sparkFired = false;
          } else {
            wk.targetIdx = (wk.targetIdx + 1 + (i % 2)) % wps.length;
          }
        } else {
          const stepDist = Math.min(dist, wk.speed * dt);
          wk.x += (dx / dist) * stepDist;
          wk.y += (dy / dist) * stepDist;
          if (Math.abs(dx) > 0.3) wk.facing = dx >= 0 ? 1 : -1;
          wk.walkPhase += dt * 9.5;
          drawX = wk.x;
          drawY = wk.y - Math.abs(Math.sin(wk.walkPhase)) * 2.2;
          rot = Math.sin(wk.walkPhase) * 0.055;
          scaleX = wk.facing * wk.baseScale;
          scaleY = wk.baseScale;
        }
      } else {
        // 4-Phase Articulated Working Cycle:
        //   0.00..0.24 Anticipation (wind-up crouch)
        //   0.24..0.46 Strike / Action (forward lean + reach)
        //   0.46..0.68 Impact Sparkle / Chip Burst (particle trigger!)
        //   0.68..1.00 Recovery (smooth settle)
        wk.workTimer -= dt;
        const prevCycle = wk.workCycle;
        wk.workCycle = (wk.workCycle + dt * 0.92) % 1.0;
        if (wk.workCycle < prevCycle) wk.sparkFired = false;

        const c = wk.workCycle;
        if (c < 0.24) {
          const p = c / 0.24;
          rot = -0.15 * p * wk.facing;
          scaleX = wk.facing * wk.baseScale * (1 + 0.06 * p);
          scaleY = wk.baseScale * (1 - 0.07 * p);
          drawX = wk.x - wk.facing * 1.2 * p;
        } else if (c < 0.46) {
          const p = (c - 0.24) / 0.22;
          rot = lerp(-0.15, 0.21, p) * wk.facing;
          scaleX = wk.facing * wk.baseScale * lerp(1.06, 0.94, p);
          scaleY = wk.baseScale * lerp(0.93, 1.07, p);
          drawX = wk.x + wk.facing * lerp(-1.2, 2.6, p);
          drawY = wk.y - Math.sin(p * Math.PI) * 2.2;
        } else if (c < 0.68) {
          const p = (c - 0.46) / 0.22;
          if (!wk.sparkFired) {
            wk.sparkFired = true;
            createWorkParticles(m, wk.x + wk.facing * 8, wk.y - 4, wk.workKind, isOcean);
          }
          rot = lerp(0.21, 0.08, p) * wk.facing;
          scaleX = wk.facing * wk.baseScale * lerp(0.94, 1.02, p);
          scaleY = wk.baseScale * lerp(1.07, 0.98, p);
          drawX = wk.x + wk.facing * lerp(2.6, 1.0, p);
        } else {
          const p = (c - 0.68) / 0.32;
          rot = lerp(0.08, 0, p) * wk.facing;
          scaleX = wk.facing * wk.baseScale * lerp(1.02, 1.0, p);
          scaleY = wk.baseScale * lerp(0.98, 1.0, p);
          drawX = wk.x + wk.facing * lerp(1.0, 0, p);
        }

        if (wk.workTimer <= 0 && wps.length > 1) {
          wk.mode = 'walk';
          let nextIdx = (wk.targetIdx + 1 + ((i + Math.floor(t)) % (wps.length - 1))) % wps.length;
          if (nextIdx === wk.targetIdx) nextIdx = (wk.targetIdx + 1) % wps.length;
          wk.targetIdx = nextIdx;
        }
      }

      if (wk.hopTimer > 0) {
        drawY -= Math.abs(Math.sin(wk.hopTimer * Math.PI * 3.2)) * 6.5;
      }

      // Soft radial ground Contact AO
      dynAoIdx = placeDynamicAo(m, dynAoIdx, wk.x, wk.y + 1, 7.6, 3.2, isOcean ? 0.30 : 0.28, aoTint);

      if (spTex) {
        renderedKeys.add(spKey);
        wk.sprite.position.set(drawX, drawY);
        wk.sprite.scale.set(scaleX, scaleY);
        wk.sprite.rotation = rot;
        wk.sprite.zIndex = Math.round(wk.y);
      }
    }

    // 6. Update Work-Cycle Chip/Spark Particles
    for (let i = m.workSparks.length - 1; i >= 0; i--) {
      const sp = m.workSparks[i];
      sp.age += dt;
      if (sp.age >= sp.dur) {
        m.workSparks.splice(i, 1);
        continue;
      }
      sp.x += sp.vx * dt;
      sp.y += sp.vy * dt;
      sp.vy += (isOcean ? -14 : 62) * dt; // bubbles float up in Ocean, chips arc down on Land!
      const alpha = 1 - (sp.age / sp.dur);
      fxGfx.beginFill(sp.col, alpha * 0.92);
      fxGfx.drawRect(Math.round(sp.x), Math.round(sp.y), sp.size, sp.size);
      fxGfx.endFill();
    }

    // 7. Update Livestock / Wildlife & Farm Pest
    for (let i = 0; i < m.wildlife.length; i++) {
      const a = m.wildlife[i];
      if (a.mode === 'farm_critter') {
        const rawKey = isOcean ? 'spr_reef_fish' : 'spr_livestock_sheep';
        const key = resolveActorKey(core, rawKey, isOcean);
        const wTex = getSafeTexture(core, key, isOcean);
        if (wTex) {
          if (a.boundKey !== key || !a.sprite.visible) {
            a.sprite.texture = wTex;
            applySpriteAnchor(core, a.sprite, key, 0.5, 0.80);
            a.effScale = computeTargetScale(core, key, wTex, isOcean ? 15 : 16, 16);
            a.sprite.visible = true;
            a.boundKey = key;
          }
          renderedKeys.add(key);
          const ox = Math.sin(t * (isOcean ? 1.4 : 0.55) + a.phase) * (isOcean ? 16 : 9);
          const oy = Math.cos(t * (isOcean ? 1.8 : 0.7) + a.phase) * (isOcean ? 6 : 3);
          const prevX = a.x;
          a.x = a.baseX + ox;
          a.y = a.baseY + oy;
          const dir = (a.x - prevX) >= 0 ? 1 : -1;
          const sc = a.effScale || 0.95;
          a.sprite.position.set(a.x, a.y);
          a.sprite.scale.set(dir * sc, sc);
          a.sprite.zIndex = Math.round(a.y);
          if (!isOcean) {
            dynAoIdx = placeDynamicAo(m, dynAoIdx, a.x, a.y + 1, 7.0, 3.0, 0.27, aoTint);
          }
        }
      } else if (a.mode === 'ocean_wildlife') {
        if (!isOcean) {
          a.x += a.vx * dt;
          if (a.x > VIEW_W + 24) a.x = -24;
          if (a.x < -24) a.x = VIEW_W + 24;
          const wy = 34 + a.idx * 28 + Math.sin(t * a.freq + a.phase) * a.amp;
          const bKey = resolveActorKey(core, 'spr_bird_flock', false);
          const bTex = getSafeTexture(core, bKey, false);
          if (bTex) {
            if (a.boundKey !== bKey || !a.sprite.visible) {
              a.sprite.texture = bTex;
              applySpriteAnchor(core, a.sprite, bKey, 0.5, 0.5);
              a.effScale = computeTargetScale(core, bKey, bTex, 16 * (0.95 + (a.idx % 2) * 0.22), 16);
              a.sprite.visible = true;
              a.boundKey = bKey;
            }
            renderedKeys.add(bKey);
            a.sprite.position.set(a.x, wy);
            const sc = a.effScale || (0.95 + (a.idx % 2) * 0.22);
            a.sprite.scale.set((a.vx >= 0 ? 1 : -1) * sc, sc * (0.9 + 0.14 * Math.sin(t * 7.5 + a.idx)));
            a.sprite.alpha = 0.92;
            a.sprite.zIndex = 900;
          }
        } else {
          a.x += (a.isJelly ? a.vx * 0.42 : (a.isSeaRay ? a.vx * 0.78 : a.vx * 1.15)) * dt;
          if (a.x > VIEW_W + 24) a.x = 180;
          if (a.x < 170) a.x = VIEW_W + 18;
          const rawKey = a.isJelly ? 'spr_jelly_glow' : (a.isSeaRay ? 'spr_sea_prey' : 'spr_reef_fish');
          const key = resolveActorKey(core, rawKey, true);
          const wy = a.isJelly
            ? (78 + a.idx * 74 + Math.sin(t * 1.2 + a.phase) * 11)
            : (a.isSeaRay
              ? (246 + Math.sin(t * 1.15 + a.phase) * 14)
              : (118 + (a.idx - 3) * 52 + Math.sin(t * 2.1 + a.phase) * 9));
          const wTex = getSafeTexture(core, key, true);
          if (wTex) {
            if (a.boundKey !== key || !a.sprite.visible) {
              a.sprite.texture = wTex;
              a.sprite.anchor.set(0.5, 0.5);
              const tH = a.isJelly ? 22 : (a.isSeaRay ? 22 : 16);
              a.effScale = computeTargetScale(core, key, wTex, tH, a.isJelly ? 20 : 16);
              a.sprite.visible = true;
              a.boundKey = key;
            }
            renderedKeys.add(key);
            a.sprite.position.set(a.x, wy);
            a.sprite.zIndex = Math.round(wy);
            const sc = a.effScale || 1.05;
            if (a.isJelly) {
              const pS = 1.0 + 0.12 * Math.sin(t * 3.0 + a.phase);
              a.sprite.scale.set(sc * pS, sc / Math.sqrt(pS));
              a.sprite.alpha = 0.88;
              fxGfx.beginFill(0x38bdf8, 0.14 + 0.08 * Math.sin(t * 3.0 + a.phase));
              fxGfx.drawCircle(Math.round(a.x), Math.round(wy), 11);
              fxGfx.endFill();
            } else {
              a.sprite.scale.set((a.vx >= 0 ? 1 : -1) * sc, sc);
              a.sprite.alpha = 0.92;
            }
          }
        }
      }
    }

    if (m.pest) {
      if (!m.pest.alive) {
        m.pest.respawnTimer -= dt;
        m.pest.sprite.visible = false;
        if (m.pest.respawnTimer <= 0) m.pest.alive = true;
      }
      if (m.pest.alive) {
        const rawPestKey = isOcean ? 'spr_pest_urchin' : 'spr_pest_locust';
        const pKey = resolveActorKey(core, rawPestKey, isOcean);
        const pTex = getSafeTexture(core, pKey, isOcean);
        if (pTex) {
          if (m.pest.boundKey !== pKey || !m.pest.sprite.visible) {
            m.pest.sprite.texture = pTex;
            applySpriteAnchor(core, m.pest.sprite, pKey, 0.5, 0.78);
            m.pest.sprite.tint = isOcean ? 0x22d3ee : 0xffffff;
            m.pest.sprite.visible = true;
            m.pest.boundKey = pKey;
          }
          renderedKeys.add(pKey);
          const prevX = m.pest.x;
          m.pest.x = m.pest.baseX + Math.sin(t * 1.65) * 20;
          m.pest.y = m.pest.baseY + Math.cos(t * 2.1) * 8;
          const hop = Math.abs(Math.sin(t * 6.2)) * (isOcean ? 1.5 : 4.2);
          m.pest.sprite.position.set(m.pest.x, m.pest.y - hop);
          m.pest.sprite.scale.set(((m.pest.x - prevX) >= 0 ? 1 : -1) * 1.08, 1.08);
          m.pest.sprite.zIndex = Math.round(m.pest.y);

          dynAoIdx = placeDynamicAo(m, dynAoIdx, m.pest.x, m.pest.y + 1, 8.2, 3.5, isOcean ? 0.30 : 0.28, aoTint);

          const pulse = 0.5 + 0.5 * Math.sin(t * 5.0);
          fxGfx.lineStyle(1.2, isOcean ? 0x38bdf8 : 0xf43f5e, 0.42 + pulse * 0.35);
          fxGfx.drawEllipse(Math.round(m.pest.x), Math.round(m.pest.y + 1), 13 + pulse * 3, 6 + pulse * 1.5);
          fxGfx.lineStyle(0);
        }
      }
    }

    // 8. Update Active Raiders (with pulsing warning aura)
    const rawRaiderKey = isOcean ? 'spr_raider_ocean' : 'spr_raider_land';
    const rKey = resolveActorKey(core, rawRaiderKey, isOcean);
    const rTex = m.raiders.length > 0 ? getSafeTexture(core, rKey, isOcean) : null;
    for (let i = 0; i < m.raiders.length; i++) {
      const rd = m.raiders[i];
      const prevX = rd.x;
      rd.x = rd.baseX + Math.sin(t * 1.8 + rd.phase) * 18;
      rd.y = rd.baseY + Math.cos(t * 1.4 + rd.phase) * 7;
      const bounce = Math.abs(Math.sin(t * 7.2 + rd.phase)) * 2.5;
      if (rTex) {
        if (rd.boundKey !== rKey || !rd.sprite.visible) {
          rd.sprite.texture = rTex;
          applySpriteAnchor(core, rd.sprite, rKey, 0.5, 0.85);
          rd.effScale = computeTargetScale(core, rKey, rTex, 26, 24);
          rd.sprite.visible = true;
          rd.boundKey = rKey;
        }
        renderedKeys.add(rKey);
        const rScale = rd.effScale || 1.08;
        rd.sprite.position.set(rd.x, rd.y - bounce);
        rd.sprite.scale.set(((rd.x - prevX) >= 0 ? 1 : -1) * rScale, rScale);
        rd.sprite.zIndex = Math.round(rd.y);
      }
      dynAoIdx = placeDynamicAo(m, dynAoIdx, rd.x, rd.y + 1, 9.2, 3.8, 0.33, aoTint);

      const rp = 0.5 + 0.5 * Math.sin(t * 6.0 + i);
      fxGfx.lineStyle(1.6, isOcean ? 0x38bdf8 : 0xf43f5e, 0.55 + rp * 0.4);
      fxGfx.drawEllipse(Math.round(rd.x), Math.round(rd.y + 1), 15 + rp * 4, 7 + rp * 2);
      fxGfx.lineStyle(0);
    }

    // Hide any unused pooled dynamic Contact AO sprites (zero per-frame allocations)
    if (m.dynamicAoPool) {
      for (let k = dynAoIdx; k < m.dynamicAoPool.length; k++) {
        m.dynamicAoPool[k].visible = false;
      }
    }

    // 9. Atmospheric Pollen/Dust Motes (Land) OR Bioluminescent Plankton/Bubbles (Ocean)
    for (let i = 0; i < m.motes.length; i++) {
      const mt = m.motes[i];
      if (isOcean) {
        mt.y -= mt.spd * dt;
        mt.x += Math.sin(t * 1.6 + mt.phase) * 5.5 * dt;
        if (mt.y < 0) { mt.y = VIEW_H + 4; mt.x = (i * 89 + Math.round(t * 17)) % VIEW_W; }
        fxGfx.beginFill(i % 2 === 0 ? 0x67e8f9 : 0xbae6fd, 0.38 + 0.22 * Math.sin(t * 2.8 + mt.phase));
        fxGfx.drawRect(Math.round(mt.x), Math.round(mt.y), mt.size, mt.size);
        fxGfx.endFill();
      } else {
        mt.x += mt.spd * 0.55 * dt;
        mt.y += Math.sin(t * 1.5 + mt.phase) * 3.2 * dt;
        if (mt.x > VIEW_W + 4) mt.x = -4;
        if (mt.y < 4) mt.y = VIEW_H - 8;
        if (mt.y > VIEW_H - 4) mt.y = 8;
        fxGfx.beginFill(0xfef9c3, 0.24 + 0.18 * Math.sin(t * 2.4 + mt.phase));
        fxGfx.drawRect(Math.round(mt.x), Math.round(mt.y), mt.size, mt.size);
        fxGfx.endFill();
      }
    }

    // 9b. Layer 4: Ocean Live Underwater Caustic Veil / Land Golden Sunlit Atmospheric Shafts
    updateAtmosphereOverlays(m, t, isOcean);

    // 10. Diegetic Glowing Threshold Archway Marks at Every Built Doorway Anchor
    for (let i = 0; i < m.doorways.length; i++) {
      const p = m.doorways[i];
      if (!p.unlocked) continue;
      const hovered = m.hoveredDoorwayId === p.id;
      const pulse = 0.5 + 0.5 * Math.sin(t * 3.6 + i * 1.4);
      const px = Math.round(p.x);
      const py = Math.round(p.y);
      const primaryHex = isOcean ? 0x38bdf8 : 0xfbbf24;
      const brightHex = isOcean ? 0x67e8f9 : 0xfef08a;

      const ringR = 7 + pulse * 4 + (hovered ? 3 : 0);
      floorGfx.lineStyle(1.3, brightHex, (hovered ? 0.88 : 0.54) * (1 - pulse * 0.3));
      floorGfx.drawEllipse(px, py, ringR, ringR * 0.50);
      floorGfx.lineStyle(1, hovered ? brightHex : primaryHex, 0.92);
      floorGfx.beginFill(primaryHex, hovered ? 0.44 : 0.24 + pulse * 0.14);
      floorGfx.drawRoundedRect(px - 5, py - 8, 10, 9, 3);
      floorGfx.endFill();
      floorGfx.lineStyle(0);
      floorGfx.beginFill(brightHex, 0.92);
      floorGfx.drawRect(px - 2, py - 5, 4, 5);
      floorGfx.endFill();
    }

    // 11. Subtle Hover Highlight Aura under Hovered Hotspot / Ship
    if (m.hoveredTarget && m.hoveredTarget.x && m.hoveredTarget.y) {
      const ht = m.hoveredTarget;
      const hp = 0.5 + 0.5 * Math.sin(t * 5.2);
      const hCol = ht.kind === 'raider' || ht.kind === 'pest'
        ? (isOcean ? 0x38bdf8 : 0xf43f5e)
        : (isOcean ? 0x67e8f9 : 0xfef08a);
      const rx = Math.min(38, Math.max(14, (ht.hitR || 26) * 0.88));
      const ry = rx * 0.46;
      hoverGfx.lineStyle(1.8, hCol, 0.72 + hp * 0.26);
      hoverGfx.drawEllipse(Math.round(ht.x), Math.round(ht.y + 4), rx + hp * 2, ry + hp);
      hoverGfx.lineStyle(0);
    }

    // 12. Sync Crisp HiDPI DOM Overlay Labels (ZERO PIXI.Text!)
    syncDomOverlayLabels(m, core);
  }

  function syncDomOverlayLabels(m, core) {
    if (!core || !core.overlay || typeof core.overlay.syncLabels !== 'function') return;

    const isOcean = m.isOcean;
    const badgesVisible = m.badgesVisible;
    const labels = [];

    // A. Interactive Layer 4 Doorway Portals (strictly built & unlocked interiors only)
    for (let i = 0; i < m.doorways.length; i++) {
      const p = m.doorways[i];
      if (!p.unlocked) continue;
      const hovered = m.hoveredDoorwayId === p.id;
      labels.push({
        id: 'l3_' + p.id,
        variant: 'doorway',
        text: p.label,
        x: p.x,
        y: p.labelY !== undefined ? p.labelY : (p.y - 24),
        space: 'world',
        align: p.labelAlign || 'bottom',
        isOcean: isOcean,
        dimmed: false,
        hovered: hovered,
        clickable: true,
        zIndex: 7,
        title: p.title,
        onClick: function () {
          if (!mounted) return;
          triggerDoorwayClick(mounted, core, p);
        },
        onHover: function (enter, evt) {
          if (!mounted) return;
          if (enter) {
            mounted.hoveredDoorwayId = p.id;
            mounted.hoveredTarget = null;
            core.setCursor('pointer');
            const info = buildDoorwayHoverInfo(p);
            const cx = evt && typeof evt.clientX === 'number' ? evt.clientX : undefined;
            const cy = evt && typeof evt.clientY === 'number' ? evt.clientY : undefined;
            emitHover(mounted, info, cx, cy, 'doorway:' + p.id);
          } else if (mounted.hoveredDoorwayId === p.id) {
            mounted.hoveredDoorwayId = null;
            core.setCursor('default');
            emitHover(mounted, null);
          }
        }
      });
    }

    // B. Concise District Focal Hotspot Micro-Tags
    for (let i = 0; i < m.hotspots.length; i++) {
      const hs = m.hotspots[i];
      if (!hs.showTag || !hs.tagText) continue;
      const hovered = !!(m.hoveredTarget && m.hoveredTarget.id === hs.id);
      if (!badgesVisible && !hovered) continue;

      labels.push({
        id: 'l3_hs_' + hs.id,
        variant: hs.variant || (hovered ? 'hotspot' : 'district'),
        text: hs.tagText,
        badge: hs.badge || '',
        badgeTone: hs.badgeTone || (isOcean ? 'sky' : 'gold'),
        x: hs.tagX !== undefined ? hs.tagX : hs.x,
        y: hs.tagY !== undefined ? hs.tagY : (hs.y - 32),
        space: 'world',
        align: hs.tagAlign || 'bottom',
        isOcean: isOcean,
        hovered: hovered,
        clickable: true,
        zIndex: hovered ? 6 : 4,
        title: hs.title,
        onClick: function () {
          if (!mounted) return;
          triggerHotspotAction(mounted, core, hs);
        },
        onHover: function (enter, evt) {
          if (!mounted) return;
          if (enter) {
            mounted.hoveredTarget = hs;
            mounted.hoveredDoorwayId = null;
            core.setCursor('pointer');
            const cx = evt && typeof evt.clientX === 'number' ? evt.clientX : undefined;
            const cy = evt && typeof evt.clientY === 'number' ? evt.clientY : undefined;
            emitHover(mounted, buildHotspotHoverInfo(hs), cx, cy, 'hs:' + hs.id);
          } else if (mounted.hoveredTarget && mounted.hoveredTarget.id === hs.id) {
            mounted.hoveredTarget = null;
            core.setCursor('default');
            emitHover(mounted, null);
          }
        }
      });
    }

    // C. Live Tracking Label for Lead Trade Vessel in 'river' and 'ocean'
    if (m.ships.length > 0 && (m.subId === 'river' || m.subId === 'ocean')) {
      const lead = m.ships[0];
      const shipId = m.subId === 'ocean' ? 'flagship' : 'river_lead_ship';
      const hovered = !!(m.hoveredTarget && m.hoveredTarget.id === shipId);
      if (badgesVisible || hovered) {
        const actionId = m.subId === 'ocean' ? 'sail_trade_fleet' : 'dispatch_ship';
        const shipObj = {
          kind: 'ship',
          id: shipId,
          actionId: actionId,
          shipRef: lead,
          x: lead.x,
          y: lead.y,
          hitR: 34,
          title: m.subId === 'ocean'
            ? (isOcean ? '深海贸易旗舰编队' : '远洋贸易旗舰商队')
            : (isOcean ? '深海洋流商舟' : '河港货运商船'),
          tag: isOcean ? '深海航运' : '商船贸易',
          desc: m.subId === 'ocean'
            ? (isOcean ? '调度深海货艇与护航舰群乘洋流启航，立即结算一笔丰厚贸易收益！' : '下令远洋旗舰商队满帆启航，立即结算一笔丰厚海贸收益！')
            : (isOcean ? '催发深海洋流商舟满载启航，立即结算一笔珠贝商贸收益！' : '催发河港商船扬帆启航，立即结算一笔金币商贸收益！'),
          extra: '左键点击立即派遣商队'
        };
        labels.push({
          id: 'l3_' + shipId,
          variant: m.subId === 'ocean' ? 'ocean' : (hovered ? 'hotspot' : 'district'),
          text: m.subId === 'ocean'
            ? (isOcean ? '深海贸易舰队' : '远洋旗舰商队')
            : (isOcean ? '催发商舟' : '催发商船'),
          x: lead.x,
          y: lead.y - (m.subId === 'ocean' ? 28 : 22),
          space: 'world',
          align: 'bottom',
          isOcean: isOcean,
          hovered: hovered,
          clickable: true,
          zIndex: 5,
          title: shipObj.title,
          onClick: function () {
            if (!mounted) return;
            triggerShipAction(mounted, core, shipObj);
          },
          onHover: function (enter, evt) {
            if (!mounted) return;
            if (enter) {
              mounted.hoveredTarget = shipObj;
              mounted.hoveredDoorwayId = null;
              core.setCursor('pointer');
              const cx = evt && typeof evt.clientX === 'number' ? evt.clientX : undefined;
              const cy = evt && typeof evt.clientY === 'number' ? evt.clientY : undefined;
              emitHover(mounted, buildHotspotHoverInfo(shipObj), cx, cy, 'ship:' + shipId);
            } else if (mounted.hoveredTarget && mounted.hoveredTarget.id === shipId) {
              mounted.hoveredTarget = null;
              core.setCursor('default');
              emitHover(mounted, null);
            }
          }
        });
      }
    }

    // D. Active Farm Pest Urgent Tag
    if (m.pest && m.pest.alive) {
      const hovered = !!(m.hoveredTarget && m.hoveredTarget.id === 'farm_pest');
      if (badgesVisible || hovered) {
        labels.push({
          id: 'l3_farm_pest',
          variant: 'hotspot',
          text: isOcean ? '清除海胆' : '除虫护田',
          badge: '!',
          badgeTone: isOcean ? 'sky' : 'rose',
          x: m.pest.x,
          y: m.pest.y - 18,
          space: 'world',
          align: 'bottom',
          isOcean: isOcean,
          hovered: hovered,
          clickable: true,
          zIndex: 6,
          title: isOcean ? '噬藻海胆袭扰' : '农田害虫袭扰',
          onClick: function () {
            if (!mounted) return;
            triggerPestAction(mounted, core);
          },
          onHover: function (enter, evt) {
            if (!mounted) return;
            if (enter) {
              const info = buildPestHoverInfo(mounted);
              mounted.hoveredTarget = info;
              core.setCursor('pointer');
              const cx = evt && typeof evt.clientX === 'number' ? evt.clientX : undefined;
              const cy = evt && typeof evt.clientY === 'number' ? evt.clientY : undefined;
              emitHover(mounted, info, cx, cy, 'pest:farm');
            } else if (mounted.hoveredTarget && mounted.hoveredTarget.id === 'farm_pest') {
              mounted.hoveredTarget = null;
              core.setCursor('default');
              emitHover(mounted, null);
            }
          }
        });
      }
    }

    // E. Active Raid Alert Tag on Lead Raider
    if (m.raiders.length > 0) {
      const r0 = m.raiders[0];
      labels.push({
        id: 'l3_raid_alert',
        variant: 'hotspot',
        text: isOcean ? '击退深海劫掠' : '击退掠夺者',
        badge: '警报',
        badgeTone: isOcean ? 'sky' : 'rose',
        x: r0.x,
        y: r0.y - 24,
        space: 'world',
        align: 'bottom',
        isOcean: isOcean,
        clickable: true,
        zIndex: 8,
        title: isOcean ? '深海劫掠者进犯' : '外敌掠夺者进犯',
        onClick: function () {
          if (!mounted) return;
          triggerRaidAction(mounted, core, r0);
        }
      });
    }

    m.domLabelCount = labels.length;
    core.overlay.syncLabels(labels);
  }

  // =========================================================================
  // 7. Hover Info Builders, Hit Testing & Interactive Action Dispatch
  // =========================================================================
  function buildDoorwayHoverInfo(doorway) {
    return {
      kind: 'doorway',
      id: doorway.id,
      interiorId: doorway.interiorId,
      unlocked: true,
      label: doorway.label,
      title: doorway.title,
      tag: '室内入口',
      desc: doorway.desc,
      extra: '左键点击步入室内 ↘',
      meta: '左键点击步入室内 ↘',
      cursor: 'pointer',
      wx: doorway.x,
      wy: doorway.y
    };
  }

  function buildHotspotHoverInfo(hs) {
    return {
      kind: hs.kind || 'hotspot',
      id: hs.id,
      actionId: hs.actionId,
      label: hs.title,
      title: hs.title,
      tag: hs.tag || '城区互动',
      desc: hs.desc || '',
      extra: hs.extra || '左键点击互动',
      meta: hs.extra || '左键点击互动',
      cursor: 'pointer',
      wx: hs.x,
      wy: hs.y
    };
  }

  function buildPestHoverInfo(m) {
    return {
      kind: 'pest',
      id: 'farm_pest',
      actionId: 'clear_pest',
      x: m.pest.x,
      y: m.pest.y,
      hitR: 20,
      label: m.isOcean ? '噬藻海胆' : '田间害虫',
      title: m.isOcean ? '噬藻海胆袭扰' : '农田害虫袭扰',
      tag: '紧急除害',
      desc: m.isOcean ? '一群棘刺海胆正在啃食嫩藻，立即驱除可夺回额外藻粮！' : '田间出现蝗虫啃食成熟麦穗，立即驱除可夺回额外粮食！',
      extra: '左键点击立即除害护田',
      meta: '左键点击立即除害护田',
      cursor: 'pointer'
    };
  }

  function triggerHotspotAction(m, core, hs) {
    const isOcean = m.isOcean;
    const burstCol = hs.actionId === 'harvest_sea_bounty'
      ? (isOcean ? 0x2dd4bf : 0x7dd3fc)
      : (isOcean ? 0x38bdf8 : 0xfbbf24);
    core.spawnClickBurst(hs.x, hs.y, burstCol, 12, true);
    if (hs.id === 'bounty') m.bountyFlash = 1.4;

    const hintPt = toEngineHintCoords(m.subId, hs.x, hs.y);
    const payload = {
      x: hintPt.x,
      y: hintPt.y,
      sx: hs.x,
      sy: hs.y,
      era: m.era,
      isOcean: isOcean,
      hotspotId: hs.id
    };
    dispatchZoneAction(m, m.subId, hs.actionId, payload);
    return {
      handled: true,
      dispatched: true,
      action: hs.actionId,
      actionId: hs.actionId,
      zoneId: m.subId,
      payload: payload
    };
  }

  function triggerShipAction(m, core, shipObj) {
    const isOcean = m.isOcean;
    if (shipObj.shipRef) shipObj.shipRef.boost = 3.2;
    core.spawnClickBurst(shipObj.x, shipObj.y, isOcean ? 0x38bdf8 : 0xfbbf24, 14, true);

    const hintPt = toEngineHintCoords(m.subId, shipObj.x, shipObj.y);
    const payload = {
      x: hintPt.x,
      y: hintPt.y,
      sx: shipObj.x,
      sy: shipObj.y,
      era: m.era,
      isOcean: isOcean
    };
    dispatchZoneAction(m, m.subId, shipObj.actionId, payload);
    return {
      handled: true,
      dispatched: true,
      action: shipObj.actionId,
      actionId: shipObj.actionId,
      zoneId: m.subId,
      payload: payload
    };
  }

  function triggerPestAction(m, core) {
    if (!m.pest || !m.pest.alive) return false;
    const px = m.pest.x;
    const py = m.pest.y;
    m.pest.alive = false;
    m.pest.respawnTimer = 12.0;
    m.pest.sprite.visible = false;
    core.spawnClickBurst(px, py, m.isOcean ? 0x2dd4bf : 0x86efac, 14, true);

    const hintPt = toEngineHintCoords(m.subId, px, py);
    const payload = { x: hintPt.x, y: hintPt.y, sx: px, sy: py, isOcean: m.isOcean };
    dispatchZoneAction(m, m.subId, 'clear_pest', payload);
    return {
      handled: true,
      dispatched: true,
      action: 'clear_pest',
      actionId: 'clear_pest',
      zoneId: m.subId,
      payload: payload
    };
  }

  function triggerRaidAction(m, core, raider) {
    core.spawnClickBurst(raider.x, raider.y - 8, 0xf43f5e, 16, true);
    const hintPt = toEngineHintCoords(m.subId, raider.x, raider.y);
    const payload = { x: hintPt.x, y: hintPt.y, sx: raider.x, sy: raider.y, isOcean: m.isOcean };
    dispatchZoneAction(m, m.subId, 'repel_raid', payload);
    return {
      handled: true,
      dispatched: true,
      action: 'repel_raid',
      actionId: 'repel_raid',
      zoneId: m.subId,
      payload: payload
    };
  }

  function triggerWorkerAction(m, core, wk) {
    wk.hopTimer = 0.62;
    createWorkParticles(m, wk.x, wk.y - 6, wk.workKind, m.isOcean);
    core.spawnClickBurst(wk.x, wk.y - 10, m.isOcean ? 0x67e8f9 : 0xfef08a, 9, true);

    const hintPt = toEngineHintCoords(m.subId, wk.x, wk.y);
    const payload = { x: hintPt.x, y: hintPt.y, sx: wk.x, sy: wk.y, isOcean: m.isOcean };
    dispatchZoneAction(m, m.subId, 'inspire_villager', payload);
    return {
      handled: true,
      dispatched: true,
      action: 'inspire_villager',
      actionId: 'inspire_villager',
      zoneId: m.subId,
      payload: payload
    };
  }

  function hitTestScene(m, sx, sy) {
    // 1. Doorway ground thresholds
    for (let i = m.doorways.length - 1; i >= 0; i--) {
      const d = m.doorways[i];
      if (Math.hypot(sx - d.x, sy - d.y) <= 18) {
        return { kind: 'doorway', doorway: d };
      }
    }

    // 2. Raiders (highest urgent priority)
    for (let i = 0; i < m.raiders.length; i++) {
      const r = m.raiders[i];
      if (Math.hypot(sx - r.x, sy - (r.y - 10)) <= 18) {
        return {
          kind: 'raider',
          id: r.id,
          raider: r,
          x: r.x,
          y: r.y,
          hitR: 18,
          title: m.isOcean ? '深海劫掠者' : '外敌掠夺者',
          tag: '紧急防御',
          desc: m.isOcean ? '击退侵扰礁区的深海劫掠者！' : '击退进犯城区的敌军掠夺者！',
          extra: '左键点击立即迎击'
        };
      }
    }

    // 3. Active Farm Pest
    if (m.pest && m.pest.alive && Math.hypot(sx - m.pest.x, sy - (m.pest.y - 6)) <= 20) {
      return buildPestHoverInfo(m);
    }

    // 4. Trade Vessels (river & ocean)
    for (let i = 0; i < m.ships.length; i++) {
      const sh = m.ships[i];
      if (Math.hypot(sx - sh.x, sy - sh.y) <= (sh.isLead ? 36 : 26)) {
        const shipId = (m.subId === 'ocean' && sh.isLead) ? 'flagship' : (sh.id || 'ship_' + i);
        return {
          kind: 'ship',
          id: shipId,
          actionId: m.subId === 'ocean' ? 'sail_trade_fleet' : 'dispatch_ship',
          shipRef: sh,
          x: sh.x,
          y: sh.y,
          hitR: 34,
          title: m.subId === 'ocean'
            ? (m.isOcean ? '深海贸易旗舰编队' : '远洋贸易旗舰商队')
            : (m.isOcean ? '深海洋流商舟' : '河港货运商船'),
          tag: m.isOcean ? '深海航运' : '商贸船队',
          desc: m.subId === 'ocean'
            ? (m.isOcean ? '调度深海货艇与护航舰群乘洋流启航，立即结算一笔丰厚贸易收益！' : '下令远洋旗舰商队满帆启航，立即结算一笔丰厚海贸收益！')
            : (m.isOcean ? '催发洋流商舟起航交易，立即结算一笔珠贝收益！' : '催发河港商船扬帆起航，立即结算一笔金币收益！'),
          extra: '左键点击立即派遣'
        };
      }
    }

    // 5. District Interactive Building & Landmark Hotspots
    for (let i = m.hotspots.length - 1; i >= 0; i--) {
      const hs = m.hotspots[i];
      if (Math.hypot(sx - hs.x, sy - hs.y) <= (hs.hitR || 32)) {
        return Object.assign({ kind: 'hotspot' }, hs);
      }
    }

    // 6. Living Species Workers (delightful micro-interaction)
    for (let i = 0; i < m.workers.length; i++) {
      const wk = m.workers[i];
      if (Math.hypot(sx - wk.x, sy - (wk.y - 9)) <= 16) {
        return {
          kind: 'worker',
          id: wk.id,
          workerRef: wk,
          x: wk.x,
          y: wk.y,
          hitR: 16,
          title: m.isOcean ? '勤劳的礁区族人' : '忙碌的城区百工',
          tag: '族人互动',
          desc: m.isOcean ? '正专注操作深海工具开展日常营造，点击可鼓舞干劲！' : '正挥汗劳作建设繁华城区，点击可鼓舞百工干劲！',
          extra: '点击鼓舞百工（+25%效率）'
        };
      }
    }

    return null;
  }

  // =========================================================================
  // 8. Layer 3 Public Module Contract (window.STARFIRE_WORLD_LAYERS.district)
  // =========================================================================
  function registerCallbacks(cbs) {
    const c = cbs || {};
    if ('onZoneAction' in c) bridgeCallbacks.onZoneAction = c.onZoneAction || null;
    if ('onHoverChange' in c) bridgeCallbacks.onHoverChange = c.onHoverChange || null;
    if ('onZoneChange' in c) bridgeCallbacks.onZoneChange = c.onZoneChange || null;
    if ('onEnterZone' in c) bridgeCallbacks.onEnterZone = c.onEnterZone || null;
    if ('onExitOverview' in c) bridgeCallbacks.onExitOverview = c.onExitOverview || null;
    if ('onLockedZoneClick' in c) bridgeCallbacks.onLockedZoneClick = c.onLockedZoneClick || null;
  }

  const districtLayer = {
    id: 'district',
    worldW: VIEW_W,
    worldH: VIEW_H,
    pannable: false,

    setCallbacks: registerCallbacks,
    setLegacyBridgeCallbacks: registerCallbacks,

    mount: function mount(core, container, subId, state, profile) {
      this.unmount(core);

      const PIXI = core.PIXI || window.PIXI;
      const districtId = ALL_DISTRICTS.has(subId) ? subId : 'center';
      const isOcean = detectIsOcean(state, profile);
      const era = getEra(state);
      const shaders = window.STARFIRE_WORLD_SHADERS;

      core.camera.configure({
        worldW: VIEW_W,
        worldH: VIEW_H,
        pannable: false,
        minZoom: 1.0,
        maxZoom: 1.0,
        startX: VIEW_W * 0.5,
        startY: VIEW_H * 0.5,
        startZoom: 1.0
      });

      const root = new PIXI.Container();
      root.name = 'layer3_district_' + districtId;

      const sceneLayer = new PIXI.Container();
      sceneLayer.name = 'district_scene_layer';
      root.addChild(sceneLayer);

      // 1. Background terrain container
      const bgContainer = new PIXI.Container();
      bgContainer.name = 'district_bg_container';
      sceneLayer.addChild(bgContainer);

      const fallbackGfx = new PIXI.Graphics();
      drawDistrictFallback(fallbackGfx, districtId, isOcean);
      bgContainer.addChild(fallbackGfx);

      const bgSprite = new PIXI.Sprite(PIXI.Texture.EMPTY);
      bgSprite.width = VIEW_W;
      bgSprite.height = VIEW_H;
      bgSprite.visible = false;
      bgSprite.roundPixels = false;
      bgContainer.addChild(bgSprite);

      // 2. Ground-Integration Layers (Pre-Baked Procedural Textures, Zero Per-Frame Allocations!)
      const groundTex = createGroundIntegrationTextures(PIXI);

      // Layer 1: Terrain-Stamped Courtyard Aprons & Connecting Footpaths (above bgSprite, below shadows & buildings!)
      const groundDecalLayer = new PIXI.Container();
      groundDecalLayer.name = 'district_ground_decal_layer';
      sceneLayer.addChild(groundDecalLayer);

      const groundPathGfx = new PIXI.Graphics();
      groundPathGfx.name = 'district_ground_footpaths';
      groundDecalLayer.addChild(groundPathGfx);

      const groundApronLayer = new PIXI.Container();
      groundApronLayer.name = 'district_ground_aprons';
      groundDecalLayer.addChild(groundApronLayer);

      // Layer 2: Smooth Radial Soft Contact AO Layer reinforcing zero-gap baked atlas shadows!
      const contactAoLayer = new PIXI.Container();
      contactAoLayer.name = 'district_contact_ao_layer';
      sceneLayer.addChild(contactAoLayer);

      const staticAoLayer = new PIXI.Container();
      staticAoLayer.name = 'district_static_ao_layer';
      contactAoLayer.addChild(staticAoLayer);

      const dynamicAoLayer = new PIXI.Container();
      dynamicAoLayer.name = 'district_dynamic_ao_layer';
      contactAoLayer.addChild(dynamicAoLayer);

      const dynamicAoPool = [];
      for (let i = 0; i < 32; i++) {
        const aoSp = new PIXI.Sprite(groundTex.softShadowTex);
        aoSp.anchor.set(0.5, 0.5);
        aoSp.roundPixels = false;
        aoSp.visible = false;
        dynamicAoLayer.addChild(aoSp);
        dynamicAoPool.push(aoSp);
      }

      // Y-Sorted World Objects (Buildings, Wonders, Layer 3 Base-Overlap Micro-Tufts at st.y + 1.5, Workers, Ships)
      const worldObjects = new PIXI.Container();
      worldObjects.name = 'district_world_objects';
      worldObjects.sortableChildren = true;
      sceneLayer.addChild(worldObjects);

      const ambientFxGfx = new PIXI.Graphics();
      ambientFxGfx.name = 'district_ambient_fx';
      sceneLayer.addChild(ambientFxGfx);

      // Layer 4: Ocean Live Underwater Caustic Veil / Land Golden Sunlit Atmospheric Shafts (above worldObjects, below labels/HUD!)
      const atmoOverlays = createAtmosphereOverlays(PIXI, groundTex);
      sceneLayer.addChild(atmoOverlays.oceanCausticOverlay);
      sceneLayer.addChild(atmoOverlays.landSunbeamOverlay);

      const portalFloorGfx = new PIXI.Graphics();
      portalFloorGfx.name = 'district_doorway_marks';
      root.addChild(portalFloorGfx);

      const hoverGfx = new PIXI.Graphics();
      hoverGfx.name = 'district_hover_aura';
      root.addChild(hoverGfx);

      // GPU Shaders (matched 1:1 with Layer 2 Option-A sunlit/aquatic color temperature!)
      let waterFilter = null;
      let seasonFilter = null;
      const viewRect = new PIXI.Rectangle(0, 0, core.VIEW_W || VIEW_W, core.VIEW_H || VIEW_H);

      if (core.isWebGL && shaders) {
        const useWaterFilter = districtId === 'ocean' || districtId === 'river' || districtId === 'farm';
        if (useWaterFilter && typeof shaders.createPixelWaterFilter === 'function') {
          waterFilter = shaders.createPixelWaterFilter({
            renderer: core.renderer,
            autoMask: true,
            strength: districtId === 'ocean' ? (isOcean ? 0.42 : 0.56) : (isOcean ? 0.34 : 0.46),
            pixelSize: 1.0,
            isOcean: isOcean,
            time: 0
          });
          if (waterFilter) {
            bgContainer.filterArea = viewRect;
            bgContainer.filters = [waterFilter];
          }
        }
        if (typeof shaders.createSeasonLightFilter === 'function') {
          seasonFilter = shaders.createSeasonLightFilter({
            renderer: core.renderer,
            season: getSeasonProgress(null, state),
            warmBoost: districtId === 'ocean' ? (isOcean ? 0.14 : 0.12) : 0.08,
            isOcean: isOcean,
            vignette: districtId === 'ocean' ? 0.10 : 0.07,
            time: 0
          });
          if (seasonFilter) {
            sceneLayer.filterArea = viewRect;
            sceneLayer.filters = [seasonFilter];
          }
        }
      }

      container.addChild(root);

      // Ambient drifting motes
      const motes = [];
      for (let i = 0; i < 22; i++) {
        motes.push({
          x: (i * 83 + 29) % VIEW_W,
          y: (i * 59 + 17) % VIEW_H,
          spd: 8 + (i % 5) * 4,
          size: i % 4 === 0 ? 2 : 1.5,
          phase: i * 0.95
        });
      }

      mountSerial++;
      mounted = {
        serial: mountSerial,
        core: core,
        container: container,
        root: root,
        sceneLayer: sceneLayer,
        bgContainer: bgContainer,
        fallbackGfx: fallbackGfx,
        bgSprite: bgSprite,
        groundTex: groundTex,
        groundDecalLayer: groundDecalLayer,
        groundPathGfx: groundPathGfx,
        groundApronLayer: groundApronLayer,
        contactAoLayer: contactAoLayer,
        staticAoLayer: staticAoLayer,
        dynamicAoLayer: dynamicAoLayer,
        dynamicAoPool: dynamicAoPool,
        worldObjects: worldObjects,
        ambientFxGfx: ambientFxGfx,
        oceanCausticOverlay: atmoOverlays.oceanCausticOverlay,
        causticSheetA: atmoOverlays.causticSheetA,
        causticSheetB: atmoOverlays.causticSheetB,
        landSunbeamOverlay: atmoOverlays.landSunbeamOverlay,
        sunbeamSprites: atmoOverlays.sunbeamSprites,
        portalFloorGfx: portalFloorGfx,
        hoverGfx: hoverGfx,
        waterFilter: waterFilter,
        seasonFilter: seasonFilter,
        subId: districtId,
        isOcean: isOcean,
        era: era,
        bgKey: '',
        bgPendingKey: '',
        bgLoaded: false,
        stateSig: '',
        structures: [],
        hotspots: [],
        waypoints: [],
        smokeEmitters: [],
        windmillNodes: [],
        ships: [],
        workers: [],
        raiders: [],
        wildlife: [],
        pest: null,
        workSparks: [],
        motes: motes,
        doorways: computeDoorways(districtId, state, profile),
        hoveredDoorwayId: null,
        hoveredTarget: null,
        lastHoverSig: '',
        badgesVisible: true,
        bountyFlash: 0,
        transitioning: false,
        _renderedKeySet: new Set(),
        groundDecalCount: 0,
        baseTuftCount: 0,
        domLabelCount: 0,
        time: 0
      };

      mounted.stateSig = computeStateSignature(districtId, state, isOcean, era);
      rebuildDistrictEntities(mounted, core, state, profile);
      updateFrame(mounted, core, 0, 0, state || {}, profile, null);
    },

    unmount: function unmount(core) {
      if (!mounted) return;
      const m = mounted;
      mounted = null;

      const c = core || m.core;
      if (c && c.overlay && typeof c.overlay.syncLabels === 'function') {
        try { c.overlay.syncLabels([]); } catch (_) { /* ignore */ }
      }
      if (m.lastHoverSig && typeof bridgeCallbacks.onHoverChange === 'function') {
        bridgeCallbacks.onHoverChange(null);
      }

      if (m.bgContainer) m.bgContainer.filters = null;
      if (m.sceneLayer) m.sceneLayer.filters = null;

      if (m.root) {
        if (m.root.parent) m.root.parent.removeChild(m.root);
        destroyNodeSafely(m.root);
      }

      if (m.groundTex) {
        destroyGroundIntegrationTextures(m.groundTex);
        m.groundTex = null;
      }

      if (c && typeof c.setCursor === 'function') {
        c.setCursor('default');
      }
    },

    update: function update(core, dt, t, state, profile, meta) {
      if (!mounted) return;
      const m = mounted;
      const step = clamp(typeof dt === 'number' && isFinite(dt) ? dt : 0.016, 0.001, 0.1);
      m.time = typeof t === 'number' && isFinite(t) ? t : (m.time + step);
      m.badgesVisible = getBadgesVisible(meta);

      if (state || profile) {
        const nextOcean = detectIsOcean(state, profile);
        const nextEra = getEra(state, meta);
        m.isOcean = nextOcean;
        m.era = nextEra;
        m.doorways = computeDoorways(m.subId, state, profile);

        const sig = computeStateSignature(m.subId, state, nextOcean, nextEra);
        if (sig !== m.stateSig) {
          m.stateSig = sig;
          rebuildDistrictEntities(m, core, state, profile);
        }
      }

      updateFrame(m, core, step, m.time, state || {}, profile, meta);
    },

    onPointerMove: function onPointerMove(core, wx, wy, sx, sy) {
      if (!mounted) return null;
      const m = mounted;
      const client = screenToClient(core, sx, sy);

      const hit = hitTestScene(m, sx, sy);
      if (!hit) {
        m.hoveredDoorwayId = null;
        m.hoveredTarget = null;
        emitHover(m, null);
        core.setCursor('default');
        return null;
      }

      if (hit.kind === 'doorway') {
        const d = hit.doorway;
        m.hoveredDoorwayId = d.id;
        m.hoveredTarget = null;
        core.setCursor('pointer');
        const info = buildDoorwayHoverInfo(d);
        emitHover(m, info, client.clientX, client.clientY, 'doorway:' + d.id);
        return info;
      }

      m.hoveredDoorwayId = null;
      m.hoveredTarget = hit;
      core.setCursor('pointer');
      const info = buildHotspotHoverInfo(hit);
      emitHover(m, info, client.clientX, client.clientY, hit.kind + ':' + hit.id);
      return info;
    },

    onPointerClick: function onPointerClick(core, wx, wy, sx, sy) {
      if (!mounted) return false;
      const m = mounted;

      const hit = hitTestScene(m, sx, sy);
      if (!hit) return false;

      if (hit.kind === 'doorway') {
        return triggerDoorwayClick(m, core, hit.doorway);
      }
      if (hit.kind === 'raider' && hit.raider) {
        return triggerRaidAction(m, core, hit.raider);
      }
      if (hit.kind === 'pest') {
        return triggerPestAction(m, core);
      }
      if (hit.kind === 'ship') {
        return triggerShipAction(m, core, hit);
      }
      if (hit.kind === 'hotspot') {
        return triggerHotspotAction(m, core, hit);
      }
      if (hit.kind === 'worker' && hit.workerRef) {
        return triggerWorkerAction(m, core, hit.workerRef);
      }

      return false;
    },

    onEraTransition: function onEraTransition(core, newEra) {
      if (!mounted) return;
      const m = mounted;
      const targetEra = clamp(Math.floor(Number(newEra) || 2), 1, 3);
      m.era = targetEra;
      m.stateSig = ''; // Force layout refresh to upgraded Era buildings on next update!

      const col = m.isOcean ? 0x67e8f9 : 0xfde047;
      const txtCol = m.isOcean ? '#67e8f9' : '#fef08a';
      const title = targetEra >= 3
        ? (m.isOcean ? '✦ 深海礁区迈入裂谷铁器时代!' : '✨ 城区建筑全面升级至铁器时代!')
        : (m.isOcean ? '✦ 深海礁区步入青铜盛世!' : '✨ 城区建筑迈入青铜时代!');
      core.spawnClickBurst(VIEW_W * 0.5, VIEW_H * 0.45, col, 18, true);
      core.spawnFloatingHint(title, VIEW_W * 0.5, VIEW_H * 0.34, txtCol, true);
    },

    getDebugInfo: function getDebugInfo() {
      if (!mounted) {
        return { mounted: false, id: 'district' };
      }
      const m = mounted;
      return {
        mounted: true,
        id: 'district',
        subId: m.subId,
        mode: 'native-option-a',
        isOcean: m.isOcean,
        era: m.era,
        bgKey: m.bgKey,
        bgLoaded: m.bgLoaded,
        hasWaterFilter: !!m.waterFilter,
        hasSeasonFilter: !!m.seasonFilter,
        groundIntegrationReady: !!m.groundTex,
        groundDecalCount: m.groundDecalCount,
        baseTuftCount: m.baseTuftCount,
        causticOverlayActive: !!(m.oceanCausticOverlay && m.oceanCausticOverlay.visible),
        sunbeamOverlayActive: !!(m.landSunbeamOverlay && m.landSunbeamOverlay.visible),
        structureCount: m.structures.length,
        hotspotCount: m.hotspots.length,
        workerCount: m.workers.length,
        shipCount: m.ships.length,
        raiderCount: m.raiders.length,
        domLabelCount: m.domLabelCount,
        pixiTextCount: 0,
        hoveredDoorwayId: m.hoveredDoorwayId,
        hoveredTargetId: m.hoveredTarget ? m.hoveredTarget.id : null,
        doorways: m.doorways.map(function (d) {
          return {
            id: d.id,
            interiorId: d.interiorId,
            label: d.label,
            x: d.x,
            y: d.y,
            unlocked: d.unlocked
          };
        }),
        hotspots: m.hotspots.map(function (h) {
          return { id: h.id, actionId: h.actionId, x: h.x, y: h.y, tagText: h.tagText };
        }),
        renderedSpriteKeys: m._renderedKeySet ? Array.from(m._renderedKeySet).sort() : []
      };
    }
  };

  window.STARFIRE_WORLD_LAYERS.district = districtLayer;
})();
