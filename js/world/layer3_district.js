// Starfire · Layer 3: Complete Native PixiJS WebGL2 Option-A AoE2 District Close-Ups (640x360)
// Registers window.STARFIRE_WORLD_LAYERS.district
// All 7 districts (center, industry, farm, quarry, river, academy, ocean) run natively in PixiJS
// using the 14 Option-A no-outline 640x360 terrains, 78 Option-A AoE2 building/prop/tree sprites,
// 4-phase articulated living species workers, dynamic Era/Wonder progression, GPU lighting/water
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
    'octigoran', 'teuthid', 'carcinid', 'cetacean', 'laminarian'
  ]);

  const OCEAN_BUOYS = [
    { x: 305, y: 162 }, { x: 392, y: 148 }, { x: 488, y: 164 }, { x: 566, y: 198 },
    { x: 266, y: 258 }, { x: 362, y: 294 }, { x: 468, y: 322 }
  ];

  const OCEAN_LIGHTHOUSE_BASE = { x: 128, y: 108 };
  const OCEAN_LIGHTHOUSE_CROWN = { x: 128, y: 42 };
  const OCEAN_DOCKHOUSE_POS = { x: 198, y: 166 };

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

  function getSeasonProgress(meta) {
    const m = (meta && meta.viewData && typeof meta.viewData === 'object') ? meta.viewData : (meta || {});
    if (typeof m.seasonProgress === 'number' && isFinite(m.seasonProgress)) {
      return ((m.seasonProgress % 4) + 4) % 4;
    }
    if (m.season && m.season.id) {
      const map = { spring: 0.5, summer: 1.5, autumn: 2.5, winter: 3.5 };
      if (map[m.season.id] !== undefined) return map[m.season.id];
    }
    return 1.3;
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
    if (tex && tex.baseTexture && tex.baseTexture.valid) return tex;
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
      list.push({
        id: 'door_hall',
        interiorId: 'hall',
        x: 320,
        y: 194,
        labelY: 204,
        labelAlign: 'top',
        unlocked: true,
        label: isOcean ? '进入潮汐议厅 ↘' : '进入议事大殿 ↘',
        title: isOcean ? '潮汐议厅 · 室内特写' : '议事大殿 · 室内特写',
        desc: isOcean
          ? '潜入主礁圣殿内部，召集群落议事并瞻仰热泉奇观核心。'
          : '步入中枢议事大殿内部，召集群臣议事并瞻仰文明火塘与奇观陈设。',
        lockedHint: ''
      });

      if (era < 3 && (b.library || 0) > 0) {
        list.push({
          id: 'door_library_academy',
          interiorId: 'academy',
          x: 432,
          y: 166,
          labelY: 112,
          labelAlign: 'bottom',
          unlocked: true,
          label: isOcean ? '进入博物室 ↘' : '进入藏书馆 ↘',
          title: isOcean ? '深海博物室 · 室内特写' : '藏书馆 · 室内特写',
          desc: isOcean
            ? '进入声纹博物典藏室内，查阅海盆海图与深海典籍。'
            : '进入典籍书库内部，翻阅泥板卷轴并激发学术灵感。',
          lockedHint: ''
        });
      }
    } else if (subId === 'industry') {
      const unlocked = (b.smelter || 0) > 0 || (b.workshop || 0) > 0 || era >= 2;
      list.push({
        id: 'door_forge',
        interiorId: 'forge',
        x: 320,
        y: 174,
        labelY: 184,
        labelAlign: 'top',
        unlocked: unlocked,
        label: isOcean ? '进入热液熔铸室 ↘' : '进入冶炼车间 ↘',
        lockedLabel: isOcean ? '🔒 需礁坊/熔腔解锁' : '🔒 需工坊/熔炉解锁',
        title: isOcean ? '深海热液熔铸室 · 室内特写' : '冶炼高炉车间 · 室内特写',
        desc: unlocked
          ? (isOcean ? '进入高压热液熔铸室内，调控热流增压精炼矿砂。' : '进入冶炼车间内部，亲手鼓风提温加速金属铸造。')
          : (isOcean ? '建造礁坊/熔腔后解锁室内' : '建造工坊/熔炉后解锁室内'),
        lockedHint: isOcean ? '建造礁坊/熔腔后解锁室内' : '建造工坊/熔炉后解锁室内'
      });
    } else if (subId === 'river') {
      const unlocked = (b.harbor_wharf || 0) > 0 || (b.market || 0) > 0 || era >= 2;
      list.push({
        id: 'door_harbor',
        interiorId: 'harbor',
        x: 274,
        y: 204,
        labelY: 152,
        labelAlign: 'bottom',
        unlocked: unlocked,
        label: isOcean ? '进入洋流贸易总署 ↘' : '进入商栈港务厅 ↘',
        lockedLabel: isOcean ? '🔒 需洋流港/易货台' : '🔒 需码头/市集解锁',
        title: isOcean ? '洋流贸易总署 · 室内特写' : '商栈港务大厅 · 室内特写',
        desc: unlocked
          ? (isOcean ? '进入洋流贸易总署内部，核验货账并调度远洋货艇。' : '进入商栈港务大厅内部，核验账簿并调拨商贸货箱。')
          : (isOcean ? '建造洋流港/易货台后解锁室内' : '建造码头/市集后解锁室内'),
        lockedHint: isOcean ? '建造洋流港/易货台后解锁室内' : '建造码头/市集后解锁室内'
      });
    } else if (subId === 'academy') {
      list.push({
        id: 'door_academy',
        interiorId: 'academy',
        x: 320,
        y: 148,
        labelY: 158,
        labelAlign: 'top',
        unlocked: true,
        label: isOcean ? '进入深海博物大厅 ↘' : '进入帝国学院大厅 ↘',
        title: isOcean ? '深海博物院大厅 · 室内特写' : '帝国学院大厅 · 室内特写',
        desc: isOcean
          ? '步入深海博物总院内部，校准声纹星盘并研读珍藏典籍。'
          : '步入帝国学院大厅内部，翻阅典籍并校准精密星盘仪器。',
        lockedHint: ''
      });
    } else if (subId === 'ocean') {
      list.push({
        id: 'door_ocean_harbor',
        interiorId: 'harbor',
        x: OCEAN_DOCKHOUSE_POS.x,
        y: OCEAN_DOCKHOUSE_POS.y,
        labelY: 120,
        labelAlign: 'bottom',
        unlocked: true,
        label: isOcean ? '进入洋流贸易总署 ↘' : '进入港务大厅 ↘',
        title: isOcean ? '洋流贸易总署 · 室内特写' : '海港港务大厅 · 室内特写',
        desc: isOcean
          ? '由礁台航站直接进入洋流贸易总署内部，调度洋流商队与账目。'
          : '由海港石屋直接进入港务大厅内部，核验海贸货账与船运清单。',
        lockedHint: ''
      });
    }

    return list;
  }

  function triggerDoorwayClick(m, core, portal) {
    if (!portal) return false;
    const isOcean = m.isOcean;
    if (!portal.unlocked) {
      core.spawnFloatingHint(portal.lockedHint, portal.x, portal.y - 22, '#cbd5e1', true);
      core.spawnClickBurst(portal.x, portal.y, 0x94a3b8, 6, true);
      return {
        handled: true,
        dispatched: true,
        action: 'locked_interior',
        interiorId: portal.interiorId,
        unlocked: false
      };
    }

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
    const pop = Math.floor((state && state.pop) || 8);
    const workerTarget = clamp(Math.floor(4 + pop / 8), 4, 9);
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
    return [
      subId, isOcean ? 'O' : 'L', era, spKey, workerTarget, raidOn ? 1 : 0,
      w.stone || 0, w.bronze || 0, w.iron || 0, bSig
    ].join('|');
  }

  function buildDistrictBlueprint(subId, state, isOcean, era) {
    const structures = [];
    const hotspots = [];
    const waypoints = [];
    const w = (state && state.wonders) || {};

    function addStruct(cfg) {
      structures.push(Object.assign({
        scale: 0.88,
        shadowRx: 28,
        shadowRy: 11,
        sortY: cfg.y,
        alpha: 1.0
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
      // --- Northern Wonder Terrace (Land: y=40..92; Ocean: flat terrace y=0..62 above stairs y=62..96) ---
      const wY = isOcean ? 58 : 86;
      const wYMid = isOcean ? 56 : 84;
      const wDefs = [
        {
          wk: 'stone', stage: w.stone || 0,
          x: 254, y: wY, scale: 0.56,
          key: isOcean ? 'aoe_o_wonder_1' : 'aoe_wonder_stone',
          name: isOcean ? '潮汐巨环奇观' : '巨石星阵奇观'
        },
        {
          wk: 'bronze', stage: w.bronze || 0,
          x: 320, y: wYMid, scale: 0.55,
          key: isOcean ? 'aoe_o_wonder_2' : 'aoe_wonder_bronze',
          name: isOcean ? '珊瑚神殿奇观' : '青铜太阳阶塔'
        },
        {
          wk: 'iron', stage: w.iron || 0,
          x: 386, y: wY, scale: 0.50,
          key: isOcean ? 'aoe_o_wonder_3' : 'aoe_wonder_citadel',
          name: isOcean ? '深海晶穹圣殿' : '钢铁星辉穹殿'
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
            wonderStage: wd.stage,
            completed: wd.stage >= 4,
            alpha: wd.stage >= 4 ? 1.0 : 0.86
          });
        }
      }
      addHotspot({
        id: 'hs_wonder_terrace',
        actionId: 'inspect_wonder',
        x: 320,
        y: isOcean ? 52 : 74,
        hitR: 54,
        showTag: true,
        tagText: isOcean ? '圣礁奇观台' : '奇观圣台',
        tagX: 320,
        tagY: isOcean ? 78 : 28,
        tagAlign: 'top',
        title: isOcean ? '圣礁奇观高台' : '文明奇观圣台',
        tag: anyWonder ? '奇观圣地' : '圣基遗址',
        desc: anyWonder
          ? (isOcean ? '瞻仰屹立于北礁高台的深海奇观群，汲取潮汐铭典灵感。' : '瞻仰屹立于北侧圣台的文明奇观，汲取厚重知识灵感。')
          : (isOcean ? '北侧玄武高台已预留奇观基座，勘测可获基础礁石补给。' : '北侧石砌高台已预留奇观圣基，勘测可获石料与知识启发。'),
        extra: '点击瞻仰 / 勘测奇观台'
      });

      // --- Centerpiece Main Hall / Town Center (320, 192) ---
      const totalHome = getBldCount(state, 'housing') + getBldCount(state, 'mansion');
      let hallKey;
      let hallScale = 0.86;
      if (isOcean) {
        hallKey = era <= 1
          ? (totalHome <= 1 ? 'aoe_o_hearth' : 'aoe_o_e1_hall')
          : (era === 2 ? 'aoe_o_e2_villa' : 'aoe_o_e2_temple');
        hallScale = era === 1 ? 0.90 : 0.86;
      } else {
        hallKey = era <= 1
          ? (totalHome <= 1 ? 'aoe_camp_hearth' : 'aoe_e1_longhouse')
          : (era === 2 ? 'aoe_e2_villa' : 'aoe_e2_temple');
        hallScale = era === 1 ? 0.90 : 0.86;
      }
      addStruct({
        id: 'center_hall',
        spriteKey: hallKey,
        x: 320,
        y: 192,
        scale: hallScale,
        shadowRx: 36,
        shadowRy: 14,
        isHall: true
      });
      addHotspot({
        id: 'hs_stoke_center',
        actionId: 'stoke_center',
        x: 320,
        y: 172,
        hitR: 34,
        showTag: false,
        title: isOcean ? '主礁议事圣殿' : '中枢议事大殿',
        tag: isOcean ? '中枢政务' : '文明中枢',
        desc: isOcean
          ? '疏通主礁热泉核心，提振全礁族群生产干劲与粮产补给。'
          : '振奋主城中枢民心，提升全城生产干劲并筹集粮饷补给。',
        extra: '点击振奋民心 · 点击入口标签步入室内'
      });

      // --- Central Hearth / Festival Plaza Ring (320, 240) ---
      addStruct({
        id: 'center_hearth',
        spriteKey: isOcean ? 'aoe_o_hearth' : 'aoe_camp_hearth',
        x: 320,
        y: 242,
        scale: 0.56,
        shadowRx: 18,
        shadowRy: 7,
        isHearth: true
      });
      addHotspot({
        id: 'hs_festival',
        actionId: 'hold_festival',
        x: 320,
        y: 242,
        hitR: 28,
        showTag: true,
        tagText: isOcean ? '潮汐庆典坛' : '庆典火塘',
        tagX: 320,
        tagY: 266,
        tagAlign: 'top',
        title: isOcean ? '主礁潮汐庆典广场' : '中枢广场 · 文明火塘',
        tag: '士气欢庆',
        desc: isOcean
          ? '在发光珍珠喷泉广场举办潮汐欢庆盛典，大幅提振族群士气！'
          : '在中央石砖广场燃旺圣火举办庆典，提振全城居民士气！',
        extra: '点击举办庆典（士气 +5%）'
      });

      // --- West Plaza Market (194, 224) ---
      const mktKey = isOcean
        ? (era <= 1 && getBldCount(state, 'market') === 0 ? 'aoe_o_e1_workshop' : 'aoe_o_e2_market')
        : (era <= 1 && getBldCount(state, 'market') === 0 ? 'aoe_pavilion_tent' : 'aoe_e2_market');
      addStruct({
        id: 'center_market',
        spriteKey: mktKey,
        x: 194,
        y: 224,
        scale: mktKey.indexOf('market') >= 0 ? 0.78 : 0.90,
        shadowRx: 34,
        shadowRy: 13
      });
      addHotspot({
        id: 'hs_center_market',
        actionId: 'visit_market',
        x: 194,
        y: 212,
        hitR: 34,
        showTag: true,
        tagText: isOcean ? '珠贝市集' : '中枢集市',
        tagX: 194,
        tagY: 170,
        tagAlign: 'bottom',
        title: isOcean ? '浅礁珠贝交易市集' : '中枢繁华集市',
        tag: '商贸巡访',
        desc: isOcean
          ? '巡访珊瑚廊市易货商摊，征收珠贝贸易收益或交换藻粮。'
          : '巡访中枢集市商铺摊位，收取商贸税收或调剂食源物资。',
        extra: '点击巡访集市'
      });

      // --- East Plaza Artisan Craft Bench (446, 226) ---
      addStruct({
        id: 'center_craft',
        spriteKey: isOcean ? 'aoe_o_e1_workshop' : 'aoe_e1_workshop',
        x: 446,
        y: 226,
        scale: 0.88,
        shadowRx: 28,
        shadowRy: 11
      });
      addHotspot({
        id: 'hs_center_craft',
        actionId: 'craft_bench',
        x: 446,
        y: 216,
        hitR: 32,
        showTag: true,
        tagText: isOcean ? '匠作礁台' : '百工器作',
        tagX: 446,
        tagY: 180,
        tagAlign: 'bottom',
        title: isOcean ? '中枢匠作工台' : '中枢百工器作坊',
        tag: '工坊加速',
        desc: isOcean
          ? '整备礁石刻刀与贝壳模具，提升手工作坊效率并采收巨藻建材。'
          : '整备器作案台与工具，提升工坊产能并筹集优质建材。',
        extra: '点击整备工坊（+25%效率）'
      });

      // --- NE Plaza Treasury / Library Tax Hall (432, 162) ---
      const taxKey = isOcean
        ? (era >= 3 ? 'aoe_o_e3_insula' : (era === 2 ? 'aoe_o_e2_villa' : 'aoe_o_e1_hall'))
        : (era >= 3 ? 'aoe_e3_insula' : (era === 2 ? 'aoe_e2_villa' : 'aoe_e1_longhouse'));
      addStruct({
        id: 'center_tax_hall',
        spriteKey: taxKey,
        x: 432,
        y: 162,
        scale: 0.72,
        shadowRx: 26,
        shadowRy: 10
      });
      addHotspot({
        id: 'hs_center_tax',
        actionId: 'collect_tax',
        x: 432,
        y: 150,
        hitR: 30,
        showTag: era >= 3 || getBldCount(state, 'library') === 0,
        tagText: isOcean ? '珠贝税署' : '国库税署',
        tagX: 432,
        tagY: 112,
        tagAlign: 'bottom',
        title: isOcean ? '深海税署与典籍室' : '城邦税署与藏书厅',
        tag: '税关巡查',
        desc: isOcean
          ? '核验礁邦税账与珠贝库藏，按族群规模即时结算一笔国库收益。'
          : '巡查税关与账目簿册，按城邦人口规模即时征收一笔国库税收。',
        extra: '点击巡查税关'
      });

      // --- Dynamic Outer Plaza Residences (2..5 scaling with housing + mansion) ---
      const houseSlots = isOcean
        ? [
            { x: 138, y: 176, s: 0.78 },
            { x: 112, y: 266, s: 0.78 },
            { x: 526, y: 266, s: 0.78 },
            { x: 234, y: 294, s: 0.74 },
            { x: 408, y: 294, s: 0.74 }
          ]
        : [
            { x: 128, y: 162, s: 0.78 },
            { x: 132, y: 268, s: 0.80 },
            { x: 512, y: 268, s: 0.80 },
            { x: 222, y: 298, s: 0.76 },
            { x: 420, y: 298, s: 0.76 }
          ];
      const homeCount = clamp(Math.max(2, Math.ceil(totalHome / 2)), 2, houseSlots.length);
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
          shadowRy: 9
        });
      }

      // --- Subtle Far-Corner Framing Foliage (zero plaza clutter!) ---
      const cornerProps = isOcean
        ? [
            { x: 48, y: 152, key: 'aoe_o_coral_1', s: 0.74 },
            { x: 594, y: 152, key: 'aoe_o_kelp_1', s: 0.76 },
            { x: 50, y: 326, key: 'aoe_o_kelp_2', s: 0.74 },
            { x: 590, y: 326, key: 'aoe_o_coral_2', s: 0.74 }
          ]
        : [
            { x: 44, y: 148, key: 'aoe_tree_oak_1', s: 0.76 },
            { x: 596, y: 148, key: 'aoe_tree_cypress_1', s: 0.80 },
            { x: 46, y: 328, key: 'aoe_tree_autumn_2', s: 0.74 },
            { x: 594, y: 328, key: 'aoe_tree_oak_2', s: 0.74 }
          ];
      for (let i = 0; i < cornerProps.length; i++) {
        const cp = cornerProps[i];
        addStruct({
          id: 'center_frame_' + i,
          spriteKey: cp.key,
          x: cp.x,
          y: cp.y,
          scale: cp.s,
          shadowRx: 14,
          shadowRy: 6
        });
      }

      waypoints.push(
        { x: 246, y: 218, work: true, kind: 'craft' },
        { x: 394, y: 222, work: true, kind: 'craft' },
        { x: 320, y: 262, work: true, kind: 'hearth' },
        { x: 274, y: 186, work: false },
        { x: 372, y: 182, work: true, kind: 'craft' },
        { x: 162, y: 236, work: true, kind: 'craft' },
        { x: 478, y: 238, work: true, kind: 'craft' },
        { x: 270, y: 282, work: false },
        { x: 374, y: 280, work: false }
      );
    } else if (subId === 'industry') {
      // --- Main Smelter / Blast Furnace (320, 164) ---
      const mainFurnaceKey = isOcean
        ? (era <= 1 ? 'aoe_o_e1_workshop' : (era === 2 ? 'aoe_o_e2_foundry' : 'aoe_o_e3_furnace'))
        : (era <= 1 ? 'aoe_e1_kiln' : (era === 2 ? 'aoe_e2_foundry' : 'aoe_e3_furnace'));
      addStruct({
        id: 'ind_smelter_main',
        spriteKey: mainFurnaceKey,
        x: 320,
        y: 164,
        scale: era >= 3 ? 0.90 : 0.94,
        shadowRx: 38,
        shadowRy: 14,
        smoke: true,
        smokeOx: isOcean ? 0 : -10,
        smokeOy: era >= 3 ? -66 : -54
      });
      addHotspot({
        id: 'hs_stoke_smelter',
        actionId: 'stoke_smelter',
        x: 320,
        y: 144,
        hitR: 38,
        showTag: true,
        tagText: isOcean ? '热液高炉' : '高炉鼓风',
        tagX: 320,
        tagY: 96,
        tagAlign: 'bottom',
        title: isOcean ? '高压热液熔铸核心' : '核心冶炼高炉',
        tag: isOcean ? '热泉增压' : '鼓风旺炉',
        desc: isOcean
          ? '引流深海热泉高压增温，大幅提升金属熔铸速度并采集富矿！'
          : '亲自拉动风箱鼓风提温，加速金属冶炼效率并补充矿料！',
        extra: '点击鼓风增压（冶炼 +15%）'
      });

      // --- West Artisan Workshop (202, 184) ---
      addStruct({
        id: 'ind_workshop',
        spriteKey: isOcean ? 'aoe_o_e1_workshop' : 'aoe_e1_workshop',
        x: 202,
        y: 184,
        scale: 0.92,
        shadowRx: 30,
        shadowRy: 12
      });
      addHotspot({
        id: 'hs_ind_craft',
        actionId: 'craft_bench',
        x: 202,
        y: 172,
        hitR: 32,
        showTag: true,
        tagText: isOcean ? '精密礁坊' : '百工工坊',
        tagX: 202,
        tagY: 136,
        tagAlign: 'bottom',
        title: isOcean ? '精密贝骨器作礁坊' : '专业化器作工坊',
        tag: '匠作加速',
        desc: isOcean
          ? '检修工具刻槽并整理成品，大幅提升手工作坊制造速度。'
          : '整备工作台与铸模，提升全部手工与工业制造速率。',
        extra: '点击整备工坊（+25%效率）'
      });

      // --- East Secondary Foundry / Glass Foundry / Steam Boiler (438, 178) ---
      const hasSecondForge = era >= 2 || (getBldCount(state, 'smelter') + getBldCount(state, 'glass_foundry') + getBldCount(state, 'steam_boiler')) >= 2;
      if (hasSecondForge) {
        const secKey = isOcean
          ? (era >= 3 ? 'aoe_o_e2_foundry' : 'aoe_o_e1_hall')
          : (era >= 2 ? 'aoe_e2_foundry' : 'aoe_e1_kiln');
        addStruct({
          id: 'ind_foundry_east',
          spriteKey: secKey,
          x: 438,
          y: 178,
          scale: 0.86,
          shadowRx: 34,
          shadowRy: 12,
          smoke: true,
          steam: getBldCount(state, 'steam_boiler') > 0 || era >= 3,
          smokeOx: isOcean ? 2 : 12,
          smokeOy: -56
        });
      }

      // --- SW Lumber / Kelp Timber Yard (154, 256) ---
      if (isOcean) {
        addStruct({ id: 'ind_kelp_1', spriteKey: 'aoe_o_cleared_1', x: 158, y: 258, scale: 1.12, shadowRx: 20, shadowRy: 8 });
        addStruct({ id: 'ind_kelp_2', spriteKey: 'aoe_o_kelp_2', x: 124, y: 248, scale: 0.72, shadowRx: 14, shadowRy: 6 });
        addStruct({ id: 'ind_kelp_3', spriteKey: 'aoe_o_coral_1', x: 192, y: 268, scale: 0.64, shadowRx: 14, shadowRy: 6 });
      } else {
        addStruct({ id: 'ind_logs_1', spriteKey: 'aoe_stump_logs_2', x: 154, y: 256, scale: 1.12, shadowRx: 22, shadowRy: 8 });
        addStruct({ id: 'ind_logs_2', spriteKey: 'aoe_stump_logs_1', x: 190, y: 268, scale: 1.02, shadowRx: 18, shadowRy: 7 });
        if (getBldCount(state, 'lumber_camp') > 0) {
          addStruct({ id: 'ind_lumber_hut', spriteKey: 'aoe_e1_hut', x: 118, y: 224, scale: 0.78, shadowRx: 20, shadowRy: 8 });
        }
      }
      addHotspot({
        id: 'hs_gather_industry',
        actionId: 'gather_industry',
        x: 158,
        y: 254,
        hitR: 34,
        showTag: true,
        tagText: isOcean ? '巨藻材场' : '伐木料场',
        tagX: 158,
        tagY: 278,
        tagAlign: 'top',
        title: isOcean ? '巨藻建材堆场' : '原木备料场',
        tag: '建材采收',
        desc: isOcean
          ? '收割并捆扎坚韧的深海巨藻主干，立即补充一批建材储备！'
          : '装运切锯整齐的优质原木料垛，立即补充一批木材储备！',
        extra: '点击立即采收建材'
      });

      // --- SE Masonry / Basalt Kiln Yard (472, 248) ---
      addStruct({
        id: 'ind_masonry_kiln',
        spriteKey: isOcean ? 'aoe_o_e1_hall' : 'aoe_e1_kiln',
        x: 472,
        y: 248,
        scale: 0.86,
        shadowRx: 28,
        shadowRy: 11,
        smoke: !isOcean,
        smokeOx: 0,
        smokeOy: -46
      });
      addStruct({
        id: 'ind_masonry_pile',
        spriteKey: isOcean ? 'aoe_o_cleared_1' : 'aoe_bush_rock_1',
        x: 424,
        y: 266,
        scale: 0.92,
        shadowRx: 18,
        shadowRy: 7
      });
      addHotspot({
        id: 'hs_pour_masonry',
        actionId: 'pour_masonry',
        x: 468,
        y: 244,
        hitR: 36,
        showTag: true,
        tagText: isOcean ? '玄武砌台' : '烧砖砌窑',
        tagX: 468,
        tagY: 274,
        tagAlign: 'top',
        title: isOcean ? '玄武岩浇筑整备台' : '砖石砌料烧制窑',
        tag: '砌料整备',
        desc: isOcean
          ? '整备热液胶结玄武砌料，补充礁石储备并加速工坊营造！'
          : '出窑整备标准烧制砖石，补充石料并加速全城制造效率！',
        extra: '点击整备砌料（石料 + 工坊加速）'
      });

      // --- Optional Mid-South Weaver / Shed (282, 260) ---
      if (getBldCount(state, 'weaver') + getBldCount(state, 'shed') + getBldCount(state, 'workshop') >= 3) {
        addStruct({
          id: 'ind_shed_south',
          spriteKey: isOcean ? 'aoe_o_e1_granary' : 'aoe_pavilion_tent',
          x: 282,
          y: 262,
          scale: 0.84,
          shadowRx: 22,
          shadowRy: 9
        });
      }

      waypoints.push(
        { x: 242, y: 196, work: true, kind: 'forge' },
        { x: 356, y: 186, work: true, kind: 'forge' },
        { x: 404, y: 196, work: true, kind: 'forge' },
        { x: 186, y: 244, work: true, kind: 'wood' },
        { x: 438, y: 252, work: true, kind: 'stone' },
        { x: 318, y: 226, work: false },
        { x: 256, y: 248, work: true, kind: 'craft' }
      );
    } else if (subId === 'farm') {
      // --- Primary Windmill / Tidal Turbine (308, 174) ---
      addStruct({
        id: 'farm_mill_1',
        spriteKey: isOcean ? 'aoe_o_e2_turbine' : 'aoe_e2_windmill',
        x: 308,
        y: 174,
        scale: 0.90,
        shadowRx: 26,
        shadowRy: 10,
        windmill: true
      });
      addHotspot({
        id: 'hs_mill_wheel',
        actionId: 'toggle_mill_wheel',
        x: 308,
        y: 154,
        hitR: 34,
        showTag: true,
        tagText: isOcean ? '潮汐涡轮' : '风车磨坊',
        tagX: 308,
        tagY: 104,
        tagAlign: 'bottom',
        title: isOcean ? '深海潮汐涡轮站' : '谷物风车磨坊',
        tag: '动力传动',
        desc: isOcean
          ? '校准洋流涡轮叶片角度，加速藻粮加工与动力传动（25秒）！'
          : '调紧风车帆布与石磨齿轮，加速农粮研磨与机械传动（25秒）！',
        extra: '点击加速磨坊传动'
      });

      // --- Secondary Windmill / Turbine (224, 218) ---
      if (era >= 2 || getBldCount(state, 'watermill') > 0 || getBldCount(state, 'farm') >= 3) {
        addStruct({
          id: 'farm_mill_2',
          spriteKey: isOcean ? 'aoe_o_e2_turbine' : 'aoe_e2_windmill',
          x: 224,
          y: 218,
          scale: 0.80,
          shadowRx: 22,
          shadowRy: 9,
          windmill: true
        });
      }

      // --- Granary / Cold-Vault Silo (154, 134) + optional second (388, 286) ---
      addStruct({
        id: 'farm_granary_1',
        spriteKey: isOcean ? 'aoe_o_e1_granary' : 'aoe_e1_granary',
        x: 154,
        y: 134,
        scale: 0.90,
        shadowRx: 26,
        shadowRy: 10
      });
      if (getBldCount(state, 'granary') >= 2) {
        addStruct({
          id: 'farm_granary_2',
          spriteKey: isOcean ? 'aoe_o_e1_granary' : 'aoe_e1_granary',
          x: 392,
          y: 292,
          scale: 0.80,
          shadowRx: 22,
          shadowRy: 9
        });
      }
      addHotspot({
        id: 'hs_granary',
        actionId: 'check_granary',
        x: 154,
        y: 122,
        hitR: 32,
        showTag: true,
        tagText: isOcean ? '冷礁粮仓' : '通风粮仓',
        tagX: 154,
        tagY: 82,
        tagAlign: 'bottom',
        title: isOcean ? '低温冷礁储粮仓' : '高架通风大粮仓',
        tag: '仓储保鲜',
        desc: isOcean
          ? '巡检冷流保鲜阀并清点藻贝储备，获得保鲜增益与即时粮产！'
          : '开窗通风防潮并清点谷物存粮，获得仓储增益与即时食源！',
        extra: '点击巡检粮仓（30s 增益）'
      });

      // --- Optional Farmstead Cottage (124, 266) ---
      if (getBldCount(state, 'farm') >= 2) {
        addStruct({
          id: 'farm_cottage',
          spriteKey: isOcean
            ? (era >= 2 ? 'aoe_o_e2_house' : 'aoe_o_e1_hut')
            : (era >= 2 ? 'aoe_e2_house' : 'aoe_e1_hut'),
          x: 124,
          y: 266,
          scale: 0.80,
          shadowRx: 24,
          shadowRy: 9
        });
      }

      // --- Canal Sluice & Bridge Hotspot (465, 118) ---
      addHotspot({
        id: 'hs_tend_canal',
        actionId: 'tend_canal',
        x: 465,
        y: 118,
        hitR: 34,
        showTag: true,
        tagText: isOcean ? '暖流渠桥' : '灌溉水渠',
        tagX: 465,
        tagY: 84,
        tagAlign: 'bottom',
        title: isOcean ? '地热暖流灌溉渠' : '石桥引水灌溉渠',
        tag: '水利增益',
        desc: isOcean
          ? '疏通暖流沟渠让养分均匀浸润每片巨藻梯田，农产 +15%（20秒）！'
          : '开启渠道水闸疏通清流滋润田垄，农粮产出 +15%（20秒）！',
        extra: '点击疏通水渠'
      });

      // --- Ripe Crop Furrow Hotspot (504, 266 — bright golden wheat / lush emerald kelp patch!) ---
      addHotspot({
        id: 'hs_harvest_crop',
        actionId: 'harvest_crop',
        x: 504,
        y: 266,
        hitR: 38,
        showTag: true,
        tagText: isOcean ? '丰茂巨藻田' : '金黄成熟田',
        tagX: 504,
        tagY: 294,
        tagAlign: 'top',
        title: isOcean ? '成熟巨藻梯田' : '饱满成熟农田',
        tag: '立即抢收',
        desc: isOcean
          ? '发光巨藻已完全成熟随流摇曳，点击立刻抢收一批丰厚藻粮！'
          : '沉甸甸的金黄麦穗已然熟透，点击立刻抢收一批丰厚粮食！',
        extra: '点击抢收丰厚食源'
      });

      waypoints.push(
        { x: 188, y: 174, work: true, kind: 'farm' },
        { x: 274, y: 204, work: true, kind: 'farm' },
        { x: 346, y: 232, work: true, kind: 'farm' },
        { x: 422, y: 196, work: true, kind: 'farm' },
        { x: 236, y: 278, work: true, kind: 'farm' },
        { x: 382, y: 146, work: false },
        { x: 174, y: 236, work: true, kind: 'farm' }
      );
    } else if (subId === 'quarry') {
      // --- West Cliff Mine Entrance (196, 152) ---
      addStruct({
        id: 'quarry_mine_west',
        spriteKey: isOcean ? 'aoe_o_e3_mine' : 'aoe_e3_mine',
        x: 196,
        y: 152,
        scale: 0.90,
        shadowRx: 32,
        shadowRy: 12
      });
      addHotspot({
        id: 'hs_mine_west',
        actionId: 'mine_cliff',
        x: 196,
        y: 140,
        hitR: 36,
        showTag: true,
        tagText: isOcean ? '晶脉矿坑' : '岩崖矿坑',
        tagX: 196,
        tagY: 96,
        tagAlign: 'bottom',
        title: isOcean ? '玄武晶脉矿洞' : '悬崖露天矿坑',
        tag: '矿崖采掘',
        desc: isOcean
          ? '深入玄武晶脉巷道掘进，立即采收玄武礁石与金属矿砂！'
          : '深入崖壁矿道开凿富矿，立即采收石料与金属原矿！',
        extra: '点击采掘富矿'
      });

      // --- Center-East Cliff Mine Entrance (366, 146) ---
      addStruct({
        id: 'quarry_mine_center',
        spriteKey: isOcean ? 'aoe_o_e3_mine' : 'aoe_e3_mine',
        x: 366,
        y: 146,
        scale: 0.90,
        shadowRx: 32,
        shadowRy: 12
      });
      addHotspot({
        id: 'hs_mine_center',
        actionId: 'mine_cliff',
        x: 366,
        y: 136,
        hitR: 34,
        showTag: true,
        tagText: isOcean ? '深岭富矿' : '深井富矿',
        tagX: 366,
        tagY: 90,
        tagAlign: 'bottom',
        title: isOcean ? '深海裂谷矿道' : '深井金属矿道',
        tag: '富矿掘进',
        desc: isOcean
          ? '敲击闪耀的深海金属晶簇，加速开采铜锡铁矿储备！'
          : '开采深层高品位矿脉，同步补充石料与金属原矿！',
        extra: '点击开采深井富矿'
      });

      // --- Optional Far-East Coal / Metal Mine (488, 162) ---
      if (era >= 3 || getBldCount(state, 'coal_mine') > 0 || getBldCount(state, 'metal_mine') >= 3) {
        addStruct({
          id: 'quarry_mine_east',
          spriteKey: isOcean ? 'aoe_o_e3_mine' : 'aoe_e3_mine',
          x: 488,
          y: 162,
          scale: 0.80,
          shadowRx: 28,
          shadowRy: 10
        });
      }

      // --- Garrison Watchtower / Fortress Barracks (454, 260) ---
      const hasFort = getBldCount(state, 'fortress') > 0 || era >= 2;
      const fortKey = isOcean
        ? (hasFort ? 'aoe_o_e3_fortress' : 'aoe_o_tower')
        : (hasFort ? 'aoe_e3_fortress' : 'aoe_tower_stone');
      addStruct({
        id: 'quarry_fortress',
        spriteKey: fortKey,
        x: 454,
        y: 260,
        scale: hasFort ? 0.84 : 0.92,
        shadowRx: hasFort ? 44 : 22,
        shadowRy: hasFort ? 16 : 9
      });
      addHotspot({
        id: 'hs_drill_fortress',
        actionId: 'drill_fortress',
        x: 454,
        y: 240,
        hitR: 42,
        showTag: true,
        tagText: isOcean ? '海防礁堡' : '矿堡演武',
        tagX: 454,
        tagY: 184,
        tagAlign: 'bottom',
        title: isOcean ? '玄武海防要塞' : '矿区守备要塞',
        tag: '演武整军',
        desc: isOcean
          ? '召集护礁卫队展开深海战术演练，武装军力 +14%（30秒）！'
          : '校场检阅矿区守备重兵，全城武装军力 +14%（30秒）！',
        extra: '点击演武整军'
      });

      // --- Extraction Workshop & Ore Cart/Skid on Quarry Floor ---
      addStruct({
        id: 'quarry_workshop',
        spriteKey: isOcean ? 'aoe_o_e1_workshop' : 'aoe_e1_workshop',
        x: 214,
        y: 256,
        scale: 0.86,
        shadowRx: 28,
        shadowRy: 11
      });
      addHotspot({
        id: 'hs_quarry_masonry',
        actionId: 'pour_masonry',
        x: 214,
        y: 244,
        hitR: 32,
        showTag: true,
        tagText: isOcean ? '礁石切磨台' : '选矿整备台',
        tagX: 214,
        tagY: 280,
        tagAlign: 'top',
        title: isOcean ? '礁石切割分拣台' : '石料分拣整备台',
        tag: '整备砌料',
        desc: isOcean
          ? '分拣刚采出的玄武石块并打磨成标准礁砌，补充礁石与工效！'
          : '分拣粗矿并修整方石砌料，补充石料储备并提升制造效率！',
        extra: '点击整备石料'
      });

      if (isOcean) {
        addStruct({
          id: 'quarry_ore_skid',
          spriteKey: 'aoe_o_cleared_1',
          x: 322,
          y: 244,
          scale: 1.05,
          shadowRx: 18,
          shadowRy: 7
        });
      } else {
        addStruct({
          id: 'quarry_ore_cart',
          spriteKey: 'spr_caravan_cart',
          x: 322,
          y: 244,
          scale: 1.15,
          shadowRx: 16,
          shadowRy: 6
        });
      }

      waypoints.push(
        { x: 196, y: 178, work: true, kind: 'stone' },
        { x: 358, y: 174, work: true, kind: 'stone' },
        { x: 266, y: 248, work: true, kind: 'stone' },
        { x: 382, y: 266, work: true, kind: 'drill' },
        { x: 312, y: 214, work: false },
        { x: 472, y: 196, work: true, kind: 'stone' },
        { x: 148, y: 226, work: true, kind: 'stone' }
      );
    } else if (subId === 'river') {
      // --- Harbor Wharf / Ocean Current Port anchored along paved waterfront (274, 200) ---
      addStruct({
        id: 'river_harbor',
        spriteKey: isOcean ? 'aoe_o_e2_port' : 'aoe_e2_harbor',
        x: 274,
        y: 200,
        scale: 0.90,
        shadowRx: 38,
        shadowRy: 14
      });
      addHotspot({
        id: 'hs_dispatch_ship',
        actionId: 'dispatch_ship',
        x: 274,
        y: 188,
        hitR: 38,
        showTag: false, // Doorway sits neatly above; floating ship tag highlights maritime trade!
        title: isOcean ? '洋流深水主港' : '河港商船码头',
        tag: '商舟调度',
        desc: isOcean
          ? '催发靠泊的深海洋流商舟即刻起航，立即结算一笔珠贝贸易收益！'
          : '调度停泊码头的远航商船扬帆起航，立即结算一笔金币商贸收益！',
        extra: '点击催发商船 · 点击入口步入港务大厅'
      });

      // --- Riverside Trade Market (172, 142) ---
      const rmktKey = isOcean
        ? (era <= 1 && getBldCount(state, 'market') === 0 ? 'aoe_o_e1_hall' : 'aoe_o_e2_market')
        : (era <= 1 && getBldCount(state, 'market') === 0 ? 'aoe_pavilion_tent' : 'aoe_e2_market');
      addStruct({
        id: 'river_market',
        spriteKey: rmktKey,
        x: 172,
        y: 142,
        scale: rmktKey.indexOf('market') >= 0 ? 0.80 : 0.92,
        shadowRx: 34,
        shadowRy: 13
      });
      addHotspot({
        id: 'hs_river_market',
        actionId: 'visit_market',
        x: 172,
        y: 128,
        hitR: 34,
        showTag: true,
        tagText: isOcean ? '洋流商栈' : '河港商栈',
        tagX: 172,
        tagY: 86,
        tagAlign: 'bottom',
        title: isOcean ? '深海洋流货栈' : '河岸货运商栈',
        tag: '商贸交易',
        desc: isOcean
          ? '查验过境洋流货栈的奇珍海货，立即收获可观贸易税银！'
          : '巡视码头货栈的南来北往商队，立即收获一笔商贸金币！',
        extra: '点击巡访商栈'
      });

      // --- Dockmaster Watchtower / Spy Post (96, 212) ---
      addStruct({
        id: 'river_tower',
        spriteKey: isOcean ? 'aoe_o_tower' : 'aoe_tower_stone',
        x: 96,
        y: 212,
        scale: 0.90,
        shadowRx: 20,
        shadowRy: 8
      });
      addHotspot({
        id: 'hs_meet_spy',
        actionId: 'meet_spy',
        x: 96,
        y: 186,
        hitR: 32,
        showTag: true,
        tagText: isOcean ? '声呐哨塔' : '哨塔密探',
        tagX: 96,
        tagY: 134,
        tagAlign: 'bottom',
        title: isOcean ? '海沟声呐瞭望塔' : '港岸哨塔情报站',
        tag: '密探情报',
        desc: isOcean
          ? '接洽往返各礁邦的深海信使，获取稀缺科技情报与潮汐铭典！'
          : '在哨塔暗室会晤往来商路的密探，获取邻邦情报与知识！',
        extra: '点击接洽密探'
      });

      // --- North Quay Garrison / Warehouse (318, 108) ---
      if (era >= 2 || getBldCount(state, 'fortress') > 0) {
        const fortHere = getBldCount(state, 'fortress') >= 2;
        addStruct({
          id: 'river_north_guard',
          spriteKey: isOcean
            ? (fortHere ? 'aoe_o_e3_fortress' : 'aoe_o_e2_house')
            : (fortHere ? 'aoe_e3_fortress' : 'aoe_e2_house'),
          x: 318,
          y: 108,
          scale: fortHere ? 0.68 : 0.80,
          shadowRx: fortHere ? 36 : 24,
          shadowRy: fortHere ? 12 : 9
        });
      }

      // --- Waterfront Steps Patrol Hotspot (352, 244) ---
      addHotspot({
        id: 'hs_patrol_river',
        actionId: 'patrol_river',
        x: 352,
        y: 244,
        hitR: 34,
        showTag: true,
        tagText: isOcean ? '海沟巡弋' : '巡岸渔渡',
        tagX: 352,
        tagY: 274,
        tagAlign: 'top',
        title: isOcean ? '洋流台阶巡弋点' : '石阶渔渡巡岸点',
        tag: '巡岸渔猎',
        desc: isOcean
          ? '沿洋流台阶布网巡弋，顺手捕捞浅沟藻鱼与海兽韧皮！'
          : '巡视水岸渡口并收拢渔网，收获新鲜食源与优质毛皮！',
        extra: '点击巡岸渔猎'
      });

      waypoints.push(
        { x: 212, y: 174, work: true, kind: 'craft' },
        { x: 148, y: 214, work: true, kind: 'craft' },
        { x: 298, y: 218, work: true, kind: 'water' },
        { x: 256, y: 132, work: false },
        { x: 186, y: 222, work: true, kind: 'craft' },
        { x: 342, y: 162, work: true, kind: 'drill' }
      );
    } else if (subId === 'academy') {
      // --- Grand Imperial Academy / Deep-Sea Museum (320, 134) ---
      addStruct({
        id: 'acad_main',
        spriteKey: isOcean ? 'aoe_o_e3_academy' : 'aoe_e3_academy',
        x: 320,
        y: 134,
        scale: 0.98,
        shadowRx: 48,
        shadowRy: 16
      });
      addHotspot({
        id: 'hs_debate_academy',
        actionId: 'debate_academy',
        x: 320,
        y: 112,
        hitR: 42,
        showTag: true,
        tagText: isOcean ? '深海博物院' : '格物辩论殿',
        tagX: 320,
        tagY: 50,
        tagAlign: 'bottom',
        title: isOcean ? '深海博物总院' : '帝国格物总学院',
        tag: '学术思辨',
        desc: isOcean
          ? '主持博物院声纹学术辩论，激发大量潮汐铭典突破灵感！'
          : '主持学院广场格物思辨大会，收获丰厚前沿科学知识！',
        extra: '点击主持格物辩论 · 点击入口步入大厅'
      });

      // --- West Observatory / Astral Spire (176, 166) ---
      addStruct({
        id: 'acad_observatory',
        spriteKey: isOcean ? 'aoe_o_e2_temple' : 'aoe_e2_temple',
        x: 176,
        y: 166,
        scale: 0.82,
        shadowRx: 34,
        shadowRy: 13,
        isObservatory: true
      });
      addHotspot({
        id: 'hs_observe_stars',
        actionId: 'observe_stars',
        x: 176,
        y: 150,
        hitR: 36,
        showTag: true,
        tagText: isOcean ? '晶镜观潮台' : '星象观测台',
        tagX: 176,
        tagY: 102,
        tagAlign: 'bottom',
        title: isOcean ? '声呐晶镜观潮台' : '高地天文星象台',
        tag: '科研加速',
        desc: isOcean
          ? '透过水晶体棱镜测绘深海潮汐周期，博物研究 +20%（25秒）！'
          : '调校黄铜浑天仪观测黄道星轨，科学产出 +20%（25秒）！',
        extra: '点击星象观测（科研 +20%）'
      });

      // --- East Printing Hall / Acoustic Archive (464, 166) ---
      addStruct({
        id: 'acad_printing',
        spriteKey: isOcean ? 'aoe_o_e2_villa' : 'aoe_e2_villa',
        x: 464,
        y: 166,
        scale: 0.84,
        shadowRx: 32,
        shadowRy: 12
      });
      addHotspot({
        id: 'hs_press_books',
        actionId: 'press_books',
        x: 464,
        y: 152,
        hitR: 36,
        showTag: true,
        tagText: isOcean ? '声纹铭印馆' : '活字刊印馆',
        tagX: 464,
        tagY: 108,
        tagAlign: 'bottom',
        title: isOcean ? '深海声纹铭印档案馆' : '帝国活字刊印书院',
        tag: '典籍刊印',
        desc: isOcean
          ? '批量拓印最新潮汐声纹晶板，全礁博物科研速率 +20%（25秒）！'
          : '开动活字印版大量刊印科学典籍，全城科研速率 +20%（25秒）！',
        extra: '点击刊印典籍（科研 +20%）'
      });

      // --- Symmetrical Outer Terrace Framing ---
      if (isOcean) {
        addStruct({ id: 'acad_frame_l', spriteKey: 'aoe_o_coral_1', x: 112, y: 124, scale: 0.66, shadowRx: 14, shadowRy: 6 });
        addStruct({ id: 'acad_frame_r', spriteKey: 'aoe_o_coral_2', x: 528, y: 124, scale: 0.66, shadowRx: 14, shadowRy: 6 });
      } else {
        addStruct({ id: 'acad_frame_l', spriteKey: 'aoe_tree_cypress_1', x: 112, y: 124, scale: 0.72, shadowRx: 10, shadowRy: 4 });
        addStruct({ id: 'acad_frame_r', spriteKey: 'aoe_tree_cypress_1', x: 528, y: 124, scale: 0.72, shadowRx: 10, shadowRy: 4 });
      }

      waypoints.push(
        { x: 244, y: 182, work: true, kind: 'study' },
        { x: 396, y: 182, work: true, kind: 'study' },
        { x: 294, y: 204, work: true, kind: 'study' },
        { x: 348, y: 204, work: true, kind: 'study' },
        { x: 218, y: 142, work: false },
        { x: 424, y: 142, work: false },
        { x: 320, y: 230, work: false }
      );
    } else if (subId === 'ocean') {
      // --- 7th District: Open Sea Trade Fleet / Deep-Sea Current Hub (Upgraded to Option-A!) ---
      addStruct({
        id: 'ocean_tower',
        spriteKey: isOcean ? 'aoe_o_tower' : 'aoe_tower_stone',
        x: OCEAN_LIGHTHOUSE_BASE.x,
        y: OCEAN_LIGHTHOUSE_BASE.y,
        scale: 0.84,
        shadowRx: 20,
        shadowRy: 8,
        isLighthouse: true
      });
      addStruct({
        id: 'ocean_dockhouse',
        spriteKey: isOcean ? 'aoe_o_e2_port' : 'aoe_e2_harbor',
        x: OCEAN_DOCKHOUSE_POS.x,
        y: OCEAN_DOCKHOUSE_POS.y,
        scale: 0.78,
        shadowRx: 34,
        shadowRy: 12
      });
      addStruct({
        id: 'ocean_prop_1',
        spriteKey: isOcean ? 'aoe_o_cleared_1' : 'aoe_stump_logs_1',
        x: 242,
        y: 186,
        scale: 0.68,
        shadowRx: 13,
        shadowRy: 5
      });
      addStruct({
        id: 'ocean_prop_2',
        spriteKey: isOcean ? 'aoe_o_coral_1' : 'aoe_pavilion_tent',
        x: 194,
        y: 214,
        scale: isOcean ? 0.46 : 0.56,
        shadowRx: 12,
        shadowRy: 5
      });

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

      waypoints.push(
        { x: 148, y: 152, work: true, kind: 'water' },
        { x: 174, y: 164, work: false },
        { x: 222, y: 180, work: true, kind: 'craft' },
        { x: 254, y: 194, work: true, kind: 'water' },
        { x: 192, y: 204, work: true, kind: 'craft' }
      );
    }

    return { structures: structures, hotspots: hotspots, waypoints: waypoints };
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

  function rebuildDistrictEntities(m, core, state, profile) {
    const PIXI = core.PIXI || window.PIXI;
    const subId = m.subId;
    const isOcean = m.isOcean;
    const era = m.era;

    // Clear old dynamic worldObjects children safely (never destroy shared atlas textures!)
    while (m.worldObjects.children.length > 0) {
      const ch = m.worldObjects.removeChildAt(0);
      destroyNodeSafely(ch);
    }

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

    // 1. Place Buildings, Wonders & Framing Props (y-sorted)
    for (let i = 0; i < bp.structures.length; i++) {
      const def = bp.structures[i];
      const sp = new PIXI.Sprite(PIXI.Texture.EMPTY);
      sp.position.set(Math.round(def.x), Math.round(def.y));
      sp.scale.set(def.scale, def.scale);
      sp.alpha = def.alpha;
      sp.zIndex = Math.round(def.sortY);
      sp.roundPixels = true;
      sp.visible = false;
      m.worldObjects.addChild(sp);

      const st = Object.assign({}, def, {
        sprite: sp,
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

    // 2. Spawn 4-Phase Articulated Living Species Workers (4..9 scaled by pop!)
    const pop = Math.floor((state && state.pop) || 8);
    const workerCount = subId === 'ocean' ? 3 : clamp(Math.floor(4 + pop / 8), 4, 9);
    const wps = bp.waypoints;
    for (let i = 0; i < workerCount; i++) {
      const startIdx = wps.length > 0 ? (i % wps.length) : 0;
      const nextIdx = wps.length > 1 ? ((i + 1 + (i % 2)) % wps.length) : 0;
      const startWp = wps[startIdx] || { x: 320, y: 220, work: true, kind: 'craft' };
      const sp = new PIXI.Sprite(PIXI.Texture.EMPTY);
      sp.anchor.set(0.5, 0.88);
      sp.roundPixels = true;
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
        baseScale: subId === 'ocean' ? 0.40 : 0.44,
        walkPhase: i * 1.4,
        hopTimer: 0
      });
    }

    // 3. District-Specific Living Ships, Livestock, Wildlife & Pests
    if (subId === 'river') {
      const riverShips = isOcean
        ? [
            { ax: 382, ay: 332, bx: 540, by: 196, speed: 0.10, phase: 0.35, scale: 1.22, isLead: true },
            { ax: 432, ay: 342, bx: 534, by: 254, speed: 0.08, phase: 3.1, scale: 1.02, isLead: false }
          ]
        : [
            { ax: 416, ay: 324, bx: 592, by: 204, speed: 0.11, phase: 0.15, scale: 1.24, isLead: true },
            { ax: 492, ay: 334, bx: 616, by: 254, speed: 0.085, phase: 3.1, scale: 1.04, isLead: false }
          ];
      for (let i = 0; i < riverShips.length; i++) {
        const rs = riverShips[i];
        const sp = new PIXI.Sprite(PIXI.Texture.EMPTY);
        sp.anchor.set(0.5, 0.72);
        sp.roundPixels = true;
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
    } else if (subId === 'ocean') {
      const fleetDefs = [
        { id: 'flagship', isLead: true, cx: 418, cy: 202, ampX: 108, ampY: 22, freq: 0.25, phase: 0.18, scale: 1.58 },
        { id: 'escort_1', isLead: false, cx: 342, cy: 266, ampX: 74, ampY: 16, freq: 0.21, phase: 2.35, scale: 1.28 },
        { id: 'escort_2', isLead: false, cx: 492, cy: 136, ampX: 82, ampY: 14, freq: 0.19, phase: 4.10, scale: 1.06 }
      ];
      for (let i = 0; i < fleetDefs.length; i++) {
        const fd = fleetDefs[i];
        const sp = new PIXI.Sprite(PIXI.Texture.EMPTY);
        sp.anchor.set(0.5, 0.72);
        sp.roundPixels = true;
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
      // Calm livestock (Land sheep) or warm-current reef fish (Ocean)
      const critterCoords = isOcean
        ? [{ x: 408, y: 66 }, { x: 526, y: 144 }, { x: 576, y: 170 }]
        : [{ x: 78, y: 206 }, { x: 102, y: 228 }, { x: 74, y: 244 }];
      for (let i = 0; i < critterCoords.length; i++) {
        const cc = critterCoords[i];
        const sp = new PIXI.Sprite(PIXI.Texture.EMPTY);
        sp.anchor.set(0.5, 0.8);
        sp.roundPixels = true;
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

      // Interactive Farm Pest (locust Land / sea-urchin Ocean)
      const pestSp = new PIXI.Sprite(PIXI.Texture.EMPTY);
      pestSp.anchor.set(0.5, 0.78);
      pestSp.roundPixels = true;
      pestSp.visible = false;
      m.worldObjects.addChild(pestSp);
      m.pest = {
        id: 'farm_pest',
        sprite: pestSp,
        boundKey: '',
        baseX: 454,
        baseY: 224,
        x: 454,
        y: 224,
        respawnTimer: 0,
        alive: true
      };
    } else if (subId === 'ocean') {
      // Pure wildlife: 3 seabird flocks (Land) OR 3 jellyfish + 4 reef fish (Ocean)
      const count = isOcean ? 7 : 3;
      for (let i = 0; i < count; i++) {
        const sp = new PIXI.Sprite(PIXI.Texture.EMPTY);
        sp.anchor.set(0.5, 0.5);
        sp.roundPixels = true;
        sp.visible = false;
        m.worldObjects.addChild(sp);
        m.wildlife.push({
          idx: i,
          sprite: sp,
          boundKey: '',
          isJelly: isOcean && i < 3,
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
        sp.roundPixels = true;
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

  function ensureBackgroundTexture(m, core) {
    const targetKey = getBgKey(m.subId, m.isOcean);
    if (m.bgKey !== targetKey) {
      m.bgKey = targetKey;
      m.bgLoaded = false;
      m.bgSprite.visible = false;
      m.fallbackGfx.visible = true;
      drawDistrictFallback(m.fallbackGfx, m.subId, m.isOcean);
    }
    if (m.bgLoaded) return;

    const cached = getSafeTexture(core, targetKey, m.isOcean);
    if (cached) {
      m.bgSprite.texture = cached;
      m.bgSprite.width = VIEW_W;
      m.bgSprite.height = VIEW_H;
      m.bgSprite.visible = true;
      m.fallbackGfx.visible = false;
      m.bgLoaded = true;
      return;
    }

    if (m.bgPendingKey !== targetKey && core && core.assets && typeof core.assets.loadTexture === 'function') {
      m.bgPendingKey = targetKey;
      const serial = m.serial;
      core.assets.loadTexture(targetKey).then(function (tex) {
        if (!mounted || mounted.serial !== serial) return;
        if (mounted.bgKey !== targetKey) return;
        if (tex && tex.baseTexture && tex.baseTexture.valid) {
          mounted.bgSprite.texture = tex;
          mounted.bgSprite.width = VIEW_W;
          mounted.bgSprite.height = VIEW_H;
          mounted.bgSprite.visible = true;
          mounted.fallbackGfx.visible = false;
          mounted.bgLoaded = true;
        }
      });
    }
  }

  // =========================================================================
  // 6. Per-Frame Animation, Shaders, Particles & HiDPI DOM Overlay Sync
  // =========================================================================
  function drawLighthouseBeam(gfx, isOcean, t) {
    const cx = OCEAN_LIGHTHOUSE_CROWN.x;
    const cy = OCEAN_LIGHTHOUSE_CROWN.y;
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
    const renderedKeys = new Set();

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
      m.seasonFilter.setSeason(getSeasonProgress(meta));
    }

    const shadowGfx = m.shadowGfx;
    const fxGfx = m.ambientFxGfx;
    const floorGfx = m.portalFloorGfx;
    const hoverGfx = m.hoverGfx;
    shadowGfx.clear();
    fxGfx.clear();
    floorGfx.clear();
    hoverGfx.clear();

    // 1. Bind & Ground-Shadow all Structures
    for (let i = 0; i < m.structures.length; i++) {
      const st = m.structures[i];
      const tex = getSafeTexture(core, st.spriteKey, isOcean);
      if (tex) {
        if (st.boundKey !== st.spriteKey || !st.sprite.visible) {
          st.sprite.texture = tex;
          applySpriteAnchor(core, st.sprite, st.spriteKey, 0.5, 0.84);
          st.sprite.visible = true;
          st.boundKey = st.spriteKey;
        }
        renderedKeys.add(st.spriteKey);

        // Ground contact shadow
        shadowGfx.beginFill(0x0c141d, 0.28);
        shadowGfx.drawEllipse(Math.round(st.x), Math.round(st.y + 1), st.shadowRx, st.shadowRy);
        shadowGfx.endFill();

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
      // Ripe crop golden / emerald shimmer motes at (504, 266)
      for (let g = 0; g < 6; g++) {
        const life = (t * 0.65 + g * 0.166) % 1.0;
        const gx = 480 + (g * 17) % 52;
        const gy = 278 - life * 18 + Math.sin(g * 2.1) * 7;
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

      // Sweeping lighthouse / sonar beacon cone
      drawLighthouseBeam(fxGfx, isOcean, t);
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

      let vesselKey;
      if (isOcean) {
        vesselKey = sh.isLead
          ? (era >= 3 ? 'spr_iron_sub_freighter' : 'spr_bronze_sub_pod')
          : 'spr_ocean_convoy';
      } else {
        vesselKey = sh.isLead
          ? (era >= 3 ? 'spr_iron_carrack' : 'spr_bronze_galley')
          : 'spr_bronze_galley';
      }
      const vTex = getSafeTexture(core, vesselKey, isOcean);
      if (vTex) {
        if (sh.boundKey !== vesselKey || !sh.sprite.visible) {
          sh.sprite.texture = vTex;
          sh.sprite.visible = true;
          sh.boundKey = vesselKey;
        }
        renderedKeys.add(vesselKey);
        const bob = Math.sin(t * 2.6 + i * 1.7) * 1.8;
        sh.sprite.position.set(Math.round(sh.x), Math.round(sh.y + bob));
        sh.sprite.scale.set(sh.dirX * sh.scale, sh.scale);
        sh.sprite.rotation = Math.cos(t * 2.2 + i) * 0.03;
        sh.sprite.zIndex = Math.round(sh.y);

        // Water shadow & V-wake trail
        shadowGfx.beginFill(isOcean ? 0x03111f : 0x0a2e4d, 0.34);
        shadowGfx.drawEllipse(Math.round(sh.x), Math.round(sh.y + 7 * sh.scale), 16 * sh.scale, 5 * sh.scale);
        shadowGfx.endFill();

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
    const spKey = resolveSpeciesKey(state, profile, isOcean);
    const spTex = getSafeTexture(core, spKey, isOcean);
    const wps = m.waypoints;

    for (let i = 0; i < m.workers.length; i++) {
      const wk = m.workers[i];
      if (wk.hopTimer > 0) wk.hopTimer = Math.max(0, wk.hopTimer - dt);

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

      // Ground contact shadow
      shadowGfx.beginFill(0x0c141d, 0.28);
      shadowGfx.drawEllipse(Math.round(wk.x), Math.round(wk.y + 1), 6.5, 2.6);
      shadowGfx.endFill();

      if (spTex) {
        if (wk.boundKey !== spKey || !wk.sprite.visible) {
          wk.sprite.texture = spTex;
          wk.sprite.visible = true;
          wk.boundKey = spKey;
        }
        renderedKeys.add(spKey);
        wk.sprite.position.set(Math.round(drawX), Math.round(drawY));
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
        const key = isOcean ? 'spr_reef_fish' : 'spr_livestock_sheep';
        const wTex = getSafeTexture(core, key, isOcean);
        if (wTex) {
          if (a.boundKey !== key || !a.sprite.visible) {
            a.sprite.texture = wTex;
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
          a.sprite.position.set(Math.round(a.x), Math.round(a.y));
          a.sprite.scale.set(dir * 0.95, 0.95);
          a.sprite.zIndex = Math.round(a.y);
          if (!isOcean) {
            shadowGfx.beginFill(0x0c141d, 0.26);
            shadowGfx.drawEllipse(Math.round(a.x), Math.round(a.y + 1), 6, 2.5);
            shadowGfx.endFill();
          }
        }
      } else if (a.mode === 'ocean_wildlife') {
        if (!isOcean) {
          a.x += a.vx * dt;
          if (a.x > VIEW_W + 24) a.x = -24;
          if (a.x < -24) a.x = VIEW_W + 24;
          const wy = 34 + a.idx * 28 + Math.sin(t * a.freq + a.phase) * a.amp;
          const bTex = getSafeTexture(core, 'spr_bird_flock', false);
          if (bTex) {
            if (a.boundKey !== 'spr_bird_flock' || !a.sprite.visible) {
              a.sprite.texture = bTex;
              a.sprite.visible = true;
              a.boundKey = 'spr_bird_flock';
            }
            renderedKeys.add('spr_bird_flock');
            a.sprite.position.set(Math.round(a.x), Math.round(wy));
            const sc = 0.95 + (a.idx % 2) * 0.22;
            a.sprite.scale.set((a.vx >= 0 ? 1 : -1) * sc, sc * (0.9 + 0.14 * Math.sin(t * 7.5 + a.idx)));
            a.sprite.alpha = 0.92;
            a.sprite.zIndex = 900;
          }
        } else {
          a.x += (a.isJelly ? a.vx * 0.42 : a.vx * 1.15) * dt;
          if (a.x > VIEW_W + 24) a.x = 180;
          if (a.x < 170) a.x = VIEW_W + 18;
          const key = a.isJelly ? 'spr_jelly_glow' : 'spr_reef_fish';
          const wy = a.isJelly
            ? (78 + a.idx * 74 + Math.sin(t * 1.2 + a.phase) * 11)
            : (118 + (a.idx - 3) * 52 + Math.sin(t * 2.1 + a.phase) * 9);
          const wTex = getSafeTexture(core, key, true);
          if (wTex) {
            if (a.boundKey !== key || !a.sprite.visible) {
              a.sprite.texture = wTex;
              a.sprite.visible = true;
              a.boundKey = key;
            }
            renderedKeys.add(key);
            a.sprite.position.set(Math.round(a.x), Math.round(wy));
            a.sprite.zIndex = Math.round(wy);
            if (a.isJelly) {
              const pS = 1.0 + 0.12 * Math.sin(t * 3.0 + a.phase);
              a.sprite.scale.set(1.05 * pS, 1.05 / Math.sqrt(pS));
              a.sprite.alpha = 0.88;
              fxGfx.beginFill(0x38bdf8, 0.14 + 0.08 * Math.sin(t * 3.0 + a.phase));
              fxGfx.drawCircle(Math.round(a.x), Math.round(wy), 11);
              fxGfx.endFill();
            } else {
              a.sprite.scale.set((a.vx >= 0 ? 1 : -1) * 1.05, 1.05);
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
        const pKey = isOcean ? 'spr_pest_urchin' : 'spr_pest_locust';
        const pTex = getSafeTexture(core, pKey, isOcean);
        if (pTex) {
          if (m.pest.boundKey !== pKey || !m.pest.sprite.visible) {
            m.pest.sprite.texture = pTex;
            m.pest.sprite.visible = true;
            m.pest.boundKey = pKey;
          }
          renderedKeys.add(pKey);
          const prevX = m.pest.x;
          m.pest.x = m.pest.baseX + Math.sin(t * 1.65) * 20;
          m.pest.y = m.pest.baseY + Math.cos(t * 2.1) * 8;
          const hop = Math.abs(Math.sin(t * 6.2)) * (isOcean ? 1.5 : 4.2);
          m.pest.sprite.position.set(Math.round(m.pest.x), Math.round(m.pest.y - hop));
          m.pest.sprite.scale.set(((m.pest.x - prevX) >= 0 ? 1 : -1) * 1.08, 1.08);
          m.pest.sprite.zIndex = Math.round(m.pest.y);

          shadowGfx.beginFill(0x0c141d, 0.28);
          shadowGfx.drawEllipse(Math.round(m.pest.x), Math.round(m.pest.y + 1), 7, 3);
          shadowGfx.endFill();

          const pulse = 0.5 + 0.5 * Math.sin(t * 5.0);
          fxGfx.lineStyle(1.2, 0xf43f5e, 0.42 + pulse * 0.35);
          fxGfx.drawEllipse(Math.round(m.pest.x), Math.round(m.pest.y + 1), 13 + pulse * 3, 6 + pulse * 1.5);
          fxGfx.lineStyle(0);
        }
      }
    }

    // 8. Update Active Raiders (with pulsing warning aura)
    const rKey = isOcean ? 'spr_raider_ocean' : 'spr_raider_land';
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
          rd.sprite.visible = true;
          rd.boundKey = rKey;
        }
        renderedKeys.add(rKey);
        rd.sprite.position.set(Math.round(rd.x), Math.round(rd.y - bounce));
        rd.sprite.scale.set(((rd.x - prevX) >= 0 ? 1 : -1) * 1.08, 1.08);
        rd.sprite.zIndex = Math.round(rd.y);
      }
      shadowGfx.beginFill(0x0c141d, 0.34);
      shadowGfx.drawEllipse(Math.round(rd.x), Math.round(rd.y + 1), 8, 3.2);
      shadowGfx.endFill();

      const rp = 0.5 + 0.5 * Math.sin(t * 6.0 + i);
      fxGfx.lineStyle(1.6, 0xf43f5e, 0.55 + rp * 0.4);
      fxGfx.drawEllipse(Math.round(rd.x), Math.round(rd.y + 1), 15 + rp * 4, 7 + rp * 2);
      fxGfx.lineStyle(0);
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

    // 10. Diegetic Glowing Threshold Archway Marks at Every Doorway Anchor
    for (let i = 0; i < m.doorways.length; i++) {
      const p = m.doorways[i];
      const hovered = m.hoveredDoorwayId === p.id;
      const pulse = 0.5 + 0.5 * Math.sin(t * 3.6 + i * 1.4);
      const px = Math.round(p.x);
      const py = Math.round(p.y);
      const primaryHex = isOcean ? 0x38bdf8 : 0xfbbf24;
      const brightHex = isOcean ? 0x67e8f9 : 0xfef08a;

      if (p.unlocked) {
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
      } else {
        floorGfx.lineStyle(1, 0x64748b, 0.55);
        floorGfx.beginFill(0x1e293b, 0.55);
        floorGfx.drawCircle(px, py, 4.5);
        floorGfx.endFill();
      }
    }

    // 11. Subtle Hover Highlight Aura under Hovered Hotspot / Ship
    if (m.hoveredTarget && m.hoveredTarget.x && m.hoveredTarget.y) {
      const ht = m.hoveredTarget;
      const hp = 0.5 + 0.5 * Math.sin(t * 5.2);
      const hCol = ht.kind === 'raider' || ht.kind === 'pest'
        ? 0xf43f5e
        : (isOcean ? 0x67e8f9 : 0xfef08a);
      const rx = Math.min(38, Math.max(14, (ht.hitR || 26) * 0.88));
      const ry = rx * 0.46;
      hoverGfx.lineStyle(1.8, hCol, 0.72 + hp * 0.26);
      hoverGfx.drawEllipse(Math.round(ht.x), Math.round(ht.y + 4), rx + hp * 2, ry + hp);
      hoverGfx.lineStyle(0);
    }

    // 12. Sync Crisp HiDPI DOM Overlay Labels (ZERO PIXI.Text!)
    syncDomOverlayLabels(m, core);

    m.renderedSpriteKeys = Array.from(renderedKeys).sort();
  }

  function syncDomOverlayLabels(m, core) {
    if (!core || !core.overlay || typeof core.overlay.syncLabels !== 'function') return;

    const isOcean = m.isOcean;
    const badgesVisible = m.badgesVisible;
    const labels = [];

    // A. Interactive Layer 4 Doorway Portals (always visible & clickable!)
    for (let i = 0; i < m.doorways.length; i++) {
      const p = m.doorways[i];
      const hovered = m.hoveredDoorwayId === p.id;
      labels.push({
        id: 'l3_' + p.id,
        variant: 'doorway',
        text: p.unlocked ? p.label : (p.lockedLabel || p.lockedHint),
        x: p.x,
        y: p.labelY !== undefined ? p.labelY : (p.y - 24),
        space: 'world',
        align: p.labelAlign || 'bottom',
        isOcean: isOcean,
        dimmed: !p.unlocked,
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
            core.setCursor(p.unlocked ? 'pointer' : 'help');
            const info = buildDoorwayHoverInfo(p);
            const cx = evt && typeof evt.clientX === 'number' ? evt.clientX : undefined;
            const cy = evt && typeof evt.clientY === 'number' ? evt.clientY : undefined;
            emitHover(mounted, info, cx, cy, 'doorway:' + p.id + ':' + p.unlocked);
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
          badgeTone: 'rose',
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
        badgeTone: 'rose',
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
      unlocked: doorway.unlocked,
      label: doorway.unlocked ? doorway.label : doorway.lockedHint,
      title: doorway.title,
      tag: doorway.unlocked ? '室内入口' : '尚未解锁',
      desc: doorway.desc,
      extra: doorway.unlocked ? '左键点击步入精细室内特写 ↘' : doorway.lockedHint,
      meta: doorway.unlocked ? '左键点击步入精细室内特写 ↘' : doorway.lockedHint,
      cursor: doorway.unlocked ? 'pointer' : 'help',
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
      bgSprite.roundPixels = true;
      bgContainer.addChild(bgSprite);

      // 2. Contact Shadows -> Y-Sorted World Objects -> Ambient FX -> Doorway Marks -> Hover Aura
      const shadowGfx = new PIXI.Graphics();
      shadowGfx.name = 'district_contact_shadows';
      sceneLayer.addChild(shadowGfx);

      const worldObjects = new PIXI.Container();
      worldObjects.name = 'district_world_objects';
      worldObjects.sortableChildren = true;
      sceneLayer.addChild(worldObjects);

      const ambientFxGfx = new PIXI.Graphics();
      ambientFxGfx.name = 'district_ambient_fx';
      sceneLayer.addChild(ambientFxGfx);

      const portalFloorGfx = new PIXI.Graphics();
      portalFloorGfx.name = 'district_doorway_marks';
      root.addChild(portalFloorGfx);

      const hoverGfx = new PIXI.Graphics();
      hoverGfx.name = 'district_hover_aura';
      root.addChild(hoverGfx);

      // GPU Shaders (matched 1:1 with Layer 2 Option-A sunlit look!)
      let waterFilter = null;
      let seasonFilter = null;
      const viewRect = new PIXI.Rectangle(0, 0, VIEW_W, VIEW_H);

      if (core.isWebGL && shaders) {
        const useWaterFilter = districtId === 'ocean' || (!isOcean && (districtId === 'river' || districtId === 'farm'));
        if (useWaterFilter && typeof shaders.createPixelWaterFilter === 'function') {
          waterFilter = shaders.createPixelWaterFilter({
            renderer: core.renderer,
            autoMask: true,
            strength: districtId === 'ocean' ? 0.68 : 0.42,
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
            season: 1.3,
            warmBoost: districtId === 'ocean' ? (isOcean ? 0.28 : 0.32) : 0.08,
            isOcean: isOcean,
            vignette: districtId === 'ocean' ? 0.13 : 0.07,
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
        shadowGfx: shadowGfx,
        worldObjects: worldObjects,
        ambientFxGfx: ambientFxGfx,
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
        renderedSpriteKeys: [],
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
        const cursor = d.unlocked ? 'pointer' : 'help';
        core.setCursor(cursor);
        const info = buildDoorwayHoverInfo(d);
        emitHover(m, info, client.clientX, client.clientY, 'doorway:' + d.id + ':' + d.unlocked);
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
        ? (m.isOcean ? '✨ 深海礁区迈入裂谷铁器时代!' : '✨ 城区建筑全面升级至铁器时代!')
        : (m.isOcean ? '✨ 深海礁区步入青铜盛世!' : '✨ 城区建筑迈入青铜时代!');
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
        renderedSpriteKeys: m.renderedSpriteKeys.slice()
      };
    }
  };

  window.STARFIRE_WORLD_LAYERS.district = districtLayer;
})();
