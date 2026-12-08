// Starfire · Layer 3: Functional District Close-Up & 7th Ocean Trade District (640x360)
// Registers window.STARFIRE_WORLD_LAYERS.district
// Part A: Seamless zero-regression offscreen bridge for the 6 battle-tested districts
//         (center, industry, farm, quarry, river, academy) + clickable Layer 4 Interior Doorways.
// Part B: Native PixiJS WebGL 7th district ('ocean'): Sunlit Open Sea Trade Fleet / Deep-Sea Current Hub
//         with PixelWaterFilter, SeasonLightFilter, evolving fleet, lighthouse/sonar beacon,
//         species dockworkers, pure land/aquatic wildlife, and 3 interactive hotspots.
(function () {
  'use strict';

  window.STARFIRE_WORLD_LAYERS = window.STARFIRE_WORLD_LAYERS || {};

  const VIEW_W = 640;
  const VIEW_H = 360;
  const LEGACY_W = 416;
  const LEGACY_H = 234;
  const SCALE_X = VIEW_W / LEGACY_W;
  const SCALE_Y = VIEW_H / LEGACY_H;

  const CORE_DISTRICTS = new Set(['center', 'industry', 'farm', 'quarry', 'river', 'academy']);
  const AQUATIC_SPECIES = new Set(['octigoran', 'teuthid', 'carcinid', 'cetacean', 'laminarian']);

  // Strict aquatic purity allowlist for the 'ocean' district (zero land textures/sprites allowed!)
  const OCEAN_DISTRICT_SAFE_SPRITES = new Set([
    'world_ocean_scene_ocean',
    'bld_ocean_workshop', 'bld_ocean_hut', 'bld_ocean_tower',
    'bld_b_ocean_wharf', 'bld_i_ocean_port',
    'bld_b_prop_crates', 'bld_b_prop_ingots', 'bld_i_prop_steel', 'bld_i_prop_gears',
    'spr_bronze_sub_pod', 'spr_iron_sub_freighter', 'spr_ocean_convoy',
    'spr_jelly_glow', 'spr_reef_fish', 'spr_sea_prey',
    'octigoran', 'teuthid', 'carcinid', 'cetacean', 'laminarian'
  ]);

  // Reusable legacy offscreen host (created once, kept across mounts to avoid re-initializing civ_scene.js)
  let offscreenCanvas = null;
  let offscreenBaseTex = null;
  let offscreenTex = null;
  let legacyInitialized = false;
  let initializedLegacyRef = null;

  // Dynamic callbacks supplied by world_manager.js (or standalone harness)
  let bridgeCallbacks = {
    onZoneAction: null,
    onHoverChange: null,
    onZoneChange: null,
    onEnterZone: null,
    onExitOverview: null,
    onLockedZoneClick: null
  };

  // Forwarded callback facade passed once into legacyScene.init(...)
  const forwardedLegacyCallbacks = {
    onZoneAction: function (zoneId, actionId, payload) {
      if (typeof bridgeCallbacks.onZoneAction === 'function') {
        bridgeCallbacks.onZoneAction(zoneId, actionId, payload);
      }
    },
    onHoverChange: function (info, clientX, clientY) {
      if (typeof bridgeCallbacks.onHoverChange === 'function') {
        bridgeCallbacks.onHoverChange(info, clientX, clientY);
      }
    },
    onEnterZone: function (zoneId) {
      if (typeof bridgeCallbacks.onZoneChange === 'function') {
        bridgeCallbacks.onZoneChange(zoneId);
      }
      if (typeof bridgeCallbacks.onEnterZone === 'function') {
        bridgeCallbacks.onEnterZone(zoneId);
      }
    },
    onExitOverview: function () {
      if (typeof bridgeCallbacks.onZoneChange === 'function') {
        bridgeCallbacks.onZoneChange('overview');
      }
      if (typeof bridgeCallbacks.onExitOverview === 'function') {
        bridgeCallbacks.onExitOverview();
      }
    },
    onLockedZoneClick: function (zoneId, hit) {
      if (typeof bridgeCallbacks.onLockedZoneClick === 'function') {
        bridgeCallbacks.onLockedZoneClick(zoneId, hit);
      }
    }
  };

  // Active mounted district state
  let mounted = null;

  // =========================================================================
  // Utility & State Inference Helpers
  // =========================================================================
  function clamp(v, min, max) {
    return v < min ? min : (v > max ? max : v);
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function detectIsOcean(state, profile) {
    if (profile && (profile.isAquatic || profile.isOcean)) return true;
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
    return 0.5;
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

  function resolveSpeciesObj(state, profile, isOcean) {
    const spKey = resolveSpeciesKey(state, profile, isOcean);
    const shared = window.STARFIRE_SHARED;
    if (shared && typeof shared.getSpeciesById === 'function') {
      const found = shared.getSpeciesById(spKey);
      if (found) return found;
    }
    return { id: spKey, sprite: spKey };
  }

  function buildLegacyViewData(state, profile, meta) {
    const m = (meta && meta.viewData && typeof meta.viewData === 'object') ? meta.viewData : (meta || {});
    const isOcean = detectIsOcean(state, profile || m.profile);
    const resolvedProfile = Object.assign(
      { isAquatic: isOcean },
      m.profile || {},
      profile || {}
    );
    if (isOcean) resolvedProfile.isAquatic = true;
    const era = getEra(state, m);
    const resolvedSpecies = m.species || resolveSpeciesObj(state, resolvedProfile, isOcean);
    return Object.assign({}, m, {
      era: era,
      profile: resolvedProfile,
      species: resolvedSpecies,
      season: m.season || { id: 'spring', name: '春' },
      seasonProgress: getSeasonProgress(m),
      weather: m.weather || { id: 'sunny', name: '晴朗' },
      pop: typeof m.pop === 'number' ? m.pop : ((state && typeof state.pop === 'number') ? state.pop : 8),
      popCap: typeof m.popCap === 'number' ? m.popCap : 20,
      wonders: m.wonders || (state && state.wonders) || { stone: 0, bronze: 0, iron: 0 },
      raid: 'raid' in m ? m.raid : (state ? state.raid : null),
      neighbors: m.neighbors || (state && state.neighbors) || {},
      unified: !!(m.unified || (state && state.unified)),
      badgesVisible: m.badgesVisible !== false
    });
  }

  function resolveLegacyScene() {
    if (window.STARFIRE_LEGACY_CIV_SCENE) return window.STARFIRE_LEGACY_CIV_SCENE;
    const sc = window.STARFIRE_CIV_SCENE;
    if (sc && sc !== window.STARFIRE_WORLD && typeof sc.init === 'function') {
      return sc;
    }
    return null;
  }

  function ensureLegacyOffscreen(PIXI) {
    const legacy = resolveLegacyScene();
    if (!legacy) return null;

    if (!offscreenCanvas) {
      offscreenCanvas = document.createElement('canvas');
      offscreenCanvas.width = LEGACY_W;
      offscreenCanvas.height = LEGACY_H;
      const ctx = offscreenCanvas.getContext('2d');
      if (ctx) ctx.imageSmoothingEnabled = false;
    }

    if (!legacyInitialized || initializedLegacyRef !== legacy) {
      legacy.init(offscreenCanvas, forwardedLegacyCallbacks);
      legacyInitialized = true;
      initializedLegacyRef = legacy;
    }

    if (!offscreenBaseTex || offscreenBaseTex.destroyed) {
      offscreenBaseTex = PIXI.BaseTexture.from(offscreenCanvas, {
        scaleMode: PIXI.SCALE_MODES.NEAREST,
        mipmap: PIXI.MIPMAP_MODES ? PIXI.MIPMAP_MODES.OFF : 0,
        resolution: 1
      });
      offscreenBaseTex.scaleMode = PIXI.SCALE_MODES.NEAREST;
      if (PIXI.MIPMAP_MODES) offscreenBaseTex.mipmap = PIXI.MIPMAP_MODES.OFF;
      offscreenTex = new PIXI.Texture(offscreenBaseTex);
    }

    return {
      legacy: legacy,
      canvas: offscreenCanvas,
      baseTex: offscreenBaseTex,
      tex: offscreenTex
    };
  }

  function destroyNodeSafely(node, PIXI) {
    if (!node || node.destroyed) return;
    if (node.filters) node.filters = null;
    if (node.children && node.children.length > 0) {
      const kids = node.children.slice();
      for (let i = 0; i < kids.length; i++) {
        destroyNodeSafely(kids[i], PIXI);
      }
    }
    const isText = typeof PIXI.Text === 'function' && (node instanceof PIXI.Text);
    try {
      node.destroy({
        children: false,
        texture: isText,
        baseTexture: isText
      });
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

  function getOceanSafeTexture(core, key, isOcean) {
    if (!core || !core.assets || !key) return null;
    if (isOcean && !OCEAN_DISTRICT_SAFE_SPRITES.has(key)) {
      return null;
    }
    const tex = core.assets.getTexture(key);
    if (tex && tex.baseTexture && tex.baseTexture.valid) return tex;
    return null;
  }

  // =========================================================================
  // Part A & B Shared: Clickable Layer 4 Interior Doorway Portals (进入室内 ↘)
  // =========================================================================
  function computeCenterLibraryPos(legacy, era, isOcean, buildings) {
    let lx = 336;
    let ly = 56;
    const sub = legacy && legacy.CIV_LAYOUTS && legacy.CIV_LAYOUTS.sub;
    if (sub) {
      if (era === 1 && sub.center_1 && sub.center_1.libraryPos) {
        lx = sub.center_1.libraryPos[0];
        ly = sub.center_1.libraryPos[1];
      } else if (era === 2) {
        const lay = isOcean ? sub.center_2_ocean : sub.center_2_land;
        if (lay) {
          const p = ((buildings.sun_temple || 0) > 0 && lay.libraryAltPos) ? lay.libraryAltPos : lay.templePos;
          if (p) { lx = p[0]; ly = p[1]; }
        }
      }
    }
    return {
      x: clamp(Math.round(lx * SCALE_X), 84, VIEW_W - 86),
      y: clamp(Math.round(ly * SCALE_Y), 44, VIEW_H - 34)
    };
  }

  function computeDoorways(subId, state, profile, legacy) {
    const isOcean = detectIsOcean(state, profile);
    const era = getEra(state);
    const b = (state && state.buildings) || {};
    const list = [];

    if (subId === 'center') {
      list.push({
        id: 'door_hall',
        interiorId: 'hall',
        x: 320,
        y: 146,
        unlocked: true,
        label: isOcean ? '进入潮汐议厅 ↘' : '进入议事大殿 ↘',
        title: isOcean ? '潮汐议厅 · 室内特写' : '议事大殿 · 室内特写',
        desc: isOcean
          ? '潜入主礁圣殿内部，召集群落议事并瞻仰热泉奇观核心。'
          : '步入中枢议事大殿内部，召集群臣议事并瞻仰文明火塘与奇观陈设。',
        lockedHint: ''
      });

      if (era < 3 && (b.library || 0) > 0) {
        const libPos = computeCenterLibraryPos(legacy, era, isOcean, b);
        list.push({
          id: 'door_library_academy',
          interiorId: 'academy',
          x: libPos.x,
          y: libPos.y,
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
        x: 342,
        y: 168,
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
        x: 278,
        y: 178,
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
        x: 318,
        y: 152,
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
        x: 192,
        y: 152,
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

  function createPortalNode(PIXI, portal, isOcean) {
    const container = new PIXI.Container();
    container.name = 'doorway_' + portal.id;

    const gfx = new PIXI.Graphics();
    const text = new PIXI.Text(portal.unlocked ? portal.label : (portal.lockedLabel || portal.lockedHint), {
      fontFamily: 'system-ui, "PingFang SC", "Microsoft YaHei", sans-serif',
      fontSize: 10,
      fontWeight: '700',
      fill: portal.unlocked ? (isOcean ? '#cffafe' : '#fef3c7') : '#cbd5e1',
      stroke: '#0b1120',
      strokeThickness: 2
    });
    text.anchor.set(0.5, 0.5);

    container.addChild(gfx);
    container.addChild(text);

    return {
      id: portal.id,
      container: container,
      gfx: gfx,
      text: text,
      lastText: text.text,
      lastUnlocked: portal.unlocked,
      lastIsOcean: isOcean
    };
  }

  function renderDoorwayPortals(m, t) {
    const PIXI = m.core.PIXI || window.PIXI;
    const isOcean = m.isOcean;
    const portals = m.doorways;

    // Ensure matching display nodes
    const activeIds = new Set();
    for (let i = 0; i < portals.length; i++) {
      const p = portals[i];
      activeIds.add(p.id);
      if (!m.portalNodes[p.id]) {
        const node = createPortalNode(PIXI, p, isOcean);
        m.portalContainer.addChild(node.container);
        m.portalNodes[p.id] = node;
      }
    }
    const existingKeys = Object.keys(m.portalNodes);
    for (let i = 0; i < existingKeys.length; i++) {
      const k = existingKeys[i];
      if (!activeIds.has(k)) {
        const old = m.portalNodes[k];
        if (old && old.container && old.container.parent) {
          old.container.parent.removeChild(old.container);
        }
        destroyNodeSafely(old.container, PIXI);
        delete m.portalNodes[k];
      }
    }

    for (let i = 0; i < portals.length; i++) {
      const p = portals[i];
      const node = m.portalNodes[p.id];
      if (!node) continue;

      const hovered = m.hoveredDoorwayId === p.id;
      const desiredText = p.unlocked ? p.label : (p.lockedLabel || p.lockedHint);
      if (node.lastText !== desiredText || node.lastUnlocked !== p.unlocked || node.lastIsOcean !== isOcean) {
        node.text.text = desiredText;
        node.text.style.fill = p.unlocked
          ? (hovered ? '#ffffff' : (isOcean ? '#cffafe' : '#fef3c7'))
          : '#cbd5e1';
        node.lastText = desiredText;
        node.lastUnlocked = p.unlocked;
        node.lastIsOcean = isOcean;
      } else if (p.unlocked) {
        node.text.style.fill = hovered ? '#ffffff' : (isOcean ? '#cffafe' : '#fef3c7');
      }

      const gfx = node.gfx;
      gfx.clear();

      const pulse = 0.5 + 0.5 * Math.sin(t * 3.6 + i * 1.4);
      const bob = Math.sin(t * 2.8 + i * 1.1) * (p.unlocked ? 1.8 : 0.6);
      const px = Math.round(p.x);
      const py = Math.round(p.y);

      const primaryHex = isOcean ? 0x38bdf8 : 0xfbbf24;
      const brightHex = isOcean ? 0x67e8f9 : 0xfef08a;
      const outerFrameHex = isOcean ? 0x0e7490 : 0x78350f;
      const pillFillHex = p.unlocked
        ? (isOcean ? 0x061a2c : 0x1a120a)
        : 0x0f172a;

      // 1. Diegetic threshold archway beacon at the building doorway anchor (px, py)
      if (p.unlocked) {
        const ringR = 7 + pulse * 4 + (hovered ? 2.5 : 0);
        gfx.lineStyle(1.2, brightHex, (hovered ? 0.85 : 0.52) * (1 - pulse * 0.35));
        gfx.drawEllipse(px, py, ringR, ringR * 0.52);

        // Warm glowing threshold mat / portal arch
        gfx.lineStyle(1, hovered ? brightHex : primaryHex, 0.92);
        gfx.beginFill(primaryHex, hovered ? 0.42 : 0.24 + pulse * 0.14);
        gfx.drawRoundedRect(px - 5, py - 8, 10, 9, 3);
        gfx.endFill();

        // Crisp inner golden/cyan doorway glow core
        gfx.lineStyle(0);
        gfx.beginFill(brightHex, 0.9);
        gfx.drawRect(px - 2, py - 5, 4, 5);
        gfx.endFill();
      } else {
        gfx.lineStyle(1, 0x64748b, 0.55);
        gfx.beginFill(0x1e293b, 0.55);
        gfx.drawCircle(px, py, 4.5);
        gfx.endFill();
      }

      // 2. Floating AoE2-styled doorway pill positioned right above the doorway threshold
      const textW = Math.ceil(node.text.width);
      const iconPad = p.unlocked ? 14 : 6;
      const pillW = Math.max(76, textW + iconPad + 14);
      const pillH = 20;
      const pillX = clamp(Math.round(px - pillW * 0.5), 6, VIEW_W - pillW - 6);
      const pillY = clamp(Math.round(py - 32 + bob), 6, VIEW_H - pillH - 12);
      const stemX = clamp(px, pillX + 10, pillX + pillW - 10);

      // Soft drop shadow
      gfx.lineStyle(0);
      gfx.beginFill(0x000000, p.unlocked ? 0.48 : 0.32);
      gfx.drawRoundedRect(pillX + 1, pillY + 2, pillW, pillH, 5);
      gfx.endFill();

      // Hover outer aura glow
      if (hovered && p.unlocked) {
        gfx.lineStyle(2, brightHex, 0.45 + pulse * 0.25);
        gfx.drawRoundedRect(pillX - 2, pillY - 2, pillW + 4, pillH + 4, 6);
      }

      // Outer bevel border + main dark parchment/abyssal body
      gfx.lineStyle(1.5, p.unlocked ? outerFrameHex : 0x475569, p.unlocked ? 0.95 : 0.72);
      gfx.beginFill(pillFillHex, hovered ? 0.94 : (p.unlocked ? 0.86 : 0.72));
      gfx.drawRoundedRect(pillX, pillY, pillW, pillH, 4);
      gfx.endFill();

      // Inner bright trim border
      if (p.unlocked) {
        gfx.lineStyle(1, hovered ? brightHex : primaryHex, hovered ? 1.0 : 0.78 + pulse * 0.2);
        gfx.drawRoundedRect(pillX + 1, pillY + 1, pillW - 2, pillH - 2, 3);

        // Subtle animated top highlight strip
        gfx.lineStyle(0);
        gfx.beginFill(brightHex, hovered ? 0.32 : 0.16 + pulse * 0.10);
        gfx.drawRect(pillX + 4, pillY + 2, pillW - 8, 2);
        gfx.endFill();

        // Tiny glowing pixel archway icon inside left of pill
        const ix = pillX + 7;
        const iy = pillY + 5;
        gfx.beginFill(primaryHex, 0.95);
        gfx.drawRoundedRect(ix, iy, 7, 10, 2);
        gfx.endFill();
        gfx.beginFill(brightHex, 0.95);
        gfx.drawRect(ix + 2, iy + 3, 3, 6);
        gfx.endFill();
      }

      // Downward pointer caret connecting pill to building doorway
      gfx.lineStyle(1, p.unlocked ? (hovered ? brightHex : primaryHex) : 0x64748b, 0.85);
      gfx.beginFill(pillFillHex, 0.92);
      gfx.moveTo(stemX - 4, pillY + pillH - 1);
      gfx.lineTo(stemX + 4, pillY + pillH - 1);
      gfx.lineTo(stemX, pillY + pillH + 5);
      gfx.closePath();
      gfx.endFill();

      node.text.position.set(
        Math.round(pillX + (p.unlocked ? (iconPad + (pillW - iconPad) * 0.5 - 2) : pillW * 0.5)),
        Math.round(pillY + pillH * 0.5)
      );

      // Save exact hit rect for pointer hit-testing
      p.pillRect = { x: pillX - 2, y: pillY - 2, w: pillW + 4, h: pillH + 8 };
    }
  }

  function hitTestDoorways(m, sx, sy) {
    if (!m || !m.doorways) return null;
    for (let i = m.doorways.length - 1; i >= 0; i--) {
      const p = m.doorways[i];
      const r = p.pillRect;
      if (r && sx >= r.x && sx <= r.x + r.w && sy >= r.y && sy <= r.y + r.h) {
        return p;
      }
      if (Math.hypot(sx - p.x, sy - p.y) <= 18) {
        return p;
      }
    }
    return null;
  }

  function triggerDoorwayClick(m, core, portal) {
    if (!portal) return false;
    const isOcean = m.isOcean;
    if (!portal.unlocked) {
      core.spawnFloatingHint(portal.lockedHint, portal.x, portal.y - 22, '#cbd5e1', true);
      core.spawnClickBurst(portal.x, portal.y, 0x94a3b8, 6, true);
      return {
        handled: true,
        action: 'locked_interior',
        interiorId: portal.interiorId,
        unlocked: false
      };
    }

    if (m.transitioning) {
      return { handled: true, action: 'enter_interior', interiorId: portal.interiorId, busy: true };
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
      action: 'enter_interior',
      layer: 'interior',
      subId: portal.interiorId,
      interiorId: portal.interiorId
    };
  }

  // =========================================================================
  // Part B — 7th District: 'ocean' (Open Sea Trade Fleet / Deep-Sea Current Hub)
  // =========================================================================
  const OCEAN_LIGHTHOUSE_BASE = { x: 128, y: 108 };
  const OCEAN_LIGHTHOUSE_CROWN = { x: 128, y: 68 };
  const OCEAN_DOCKHOUSE_POS = { x: 192, y: 168 };
  const OCEAN_BUOYS = [
    { x: 305, y: 162 }, { x: 392, y: 148 }, { x: 488, y: 164 }, { x: 566, y: 198 },
    { x: 266, y: 258 }, { x: 362, y: 294 }, { x: 468, y: 322 }
  ];

  function drawOceanProceduralFallback(gfx, isOcean) {
    gfx.clear();
    if (!isOcean) {
      // Sunlit Mediterranean AoE2 Open Sea & Coastal Headland fallback
      const bands = [
        [0, 0, 640, 72, 0x165a8a],
        [0, 72, 640, 88, 0x19699c],
        [0, 160, 640, 100, 0x145384],
        [0, 260, 640, 100, 0x0f406b]
      ];
      for (let i = 0; i < bands.length; i++) {
        gfx.beginFill(bands[i][4], 1);
        gfx.drawRect(bands[i][0], bands[i][1], bands[i][2], bands[i][3]);
        gfx.endFill();
      }
      // Shallow turquoise cove around western headland
      gfx.beginFill(0x2ea7b8, 0.72);
      gfx.drawEllipse(170, 220, 115, 95);
      gfx.drawEllipse(180, 75, 85, 70);
      gfx.endFill();

      // Sunlit wave bands
      gfx.beginFill(0x47a3c9, 0.35);
      for (let row = 0; row < 14; row++) {
        const y = 24 + row * 24;
        for (let c = 0; c < 8; c++) {
          const x = ((row * 53 + c * 94) % 560) + 120;
          gfx.drawRoundedRect(x, y, 28 + (c % 3) * 12, 3, 1);
        }
      }
      gfx.endFill();

      // Western rocky headland
      gfx.beginFill(0x7c7450, 1);
      gfx.drawPolygon([0, 0, 198, 0, 210, 96, 195, 148, 128, 172, 104, 240, 56, 286, 0, 288]);
      gfx.endFill();
      gfx.beginFill(0x557537, 0.85);
      gfx.drawPolygon([0, 0, 178, 0, 186, 86, 150, 134, 92, 162, 62, 232, 0, 258]);
      gfx.endFill();

      // Distant rocky islets upper-right
      const islets = [[416, 30, 18, 11], [468, 56, 34, 18], [562, 42, 24, 15], [596, 98, 22, 14]];
      for (let i = 0; i < islets.length; i++) {
        const isl = islets[i];
        gfx.beginFill(0x7dd3fc, 0.55);
        gfx.drawEllipse(isl[0], isl[1], isl[2] + 5, isl[3] + 4);
        gfx.endFill();
        gfx.beginFill(0x8d8258, 1);
        gfx.drawEllipse(isl[0], isl[1], isl[2], isl[3]);
        gfx.endFill();
        gfx.beginFill(0x4b6e34, 0.9);
        gfx.drawEllipse(isl[0] - 2, isl[1] - 2, isl[2] * 0.55, isl[3] * 0.5);
        gfx.endFill();
      }

      // Stone quay & circular lighthouse base
      gfx.beginFill(0x9a8f74, 1);
      gfx.drawPolygon([128, 126, 274, 174, 256, 212, 118, 158]);
      gfx.drawPolygon([186, 188, 222, 200, 206, 234, 172, 220]);
      gfx.endFill();
      gfx.lineStyle(1.5, 0x574c3a, 0.9);
      gfx.beginFill(0xc6ba9b, 1);
      gfx.drawPolygon([132, 130, 268, 176, 256, 198, 124, 148]);
      gfx.endFill();
      gfx.beginFill(0xbeb295, 1);
      gfx.drawEllipse(128, 108, 26, 18);
      gfx.endFill();
      gfx.lineStyle(0);
    } else {
      // Deep-Sea Abyssal Current Trade Hub fallback (100% aquatic!)
      const bands = [
        [0, 0, 640, 90, 0x0b3a5b],
        [0, 90, 640, 110, 0x092c49],
        [0, 200, 640, 160, 0x061d34]
      ];
      for (let i = 0; i < bands.length; i++) {
        gfx.beginFill(bands[i][4], 1);
        gfx.drawRect(bands[i][0], bands[i][1], bands[i][2], bands[i][3]);
        gfx.endFill();
      }
      // Bioluminescent caustic teal shelf near western reef
      gfx.beginFill(0x166d85, 0.55);
      gfx.drawEllipse(165, 185, 135, 115);
      gfx.endFill();

      // Flowing deep current stripes
      gfx.lineStyle(2, 0x1d688a, 0.45);
      for (let r = 0; r < 6; r++) {
        gfx.moveTo(250, 195 + r * 20);
        gfx.lineTo(638, 248 + r * 20);
      }
      gfx.lineStyle(0);

      // Western basalt reef ridges
      gfx.beginFill(0x0c2438, 1);
      gfx.drawPolygon([0, 0, 205, 0, 212, 112, 165, 152, 0, 170]);
      gfx.drawPolygon([0, 218, 165, 224, 195, 310, 184, 360, 0, 360]);
      gfx.endFill();
      gfx.beginFill(0x154d68, 0.72);
      gfx.drawEllipse(74, 72, 62, 52);
      gfx.drawEllipse(88, 294, 68, 48);
      gfx.endFill();

      // Abyssal atolls top-right
      const atolls = [[366, 26, 46, 22], [462, 52, 56, 30], [574, 64, 56, 36]];
      for (let i = 0; i < atolls.length; i++) {
        const a = atolls[i];
        gfx.beginFill(0x071b2d, 1);
        gfx.drawEllipse(a[0], a[1], a[2], a[3]);
        gfx.endFill();
        gfx.beginFill(0x1b6d8a, 0.65);
        gfx.drawEllipse(a[0], a[1] - 2, a[2] * 0.72, a[3] * 0.65);
        gfx.endFill();
      }

      // Basalt-brass underwater quay & sonar platform
      gfx.beginFill(0x3b4f63, 1);
      gfx.drawPolygon([128, 126, 274, 174, 256, 212, 118, 158]);
      gfx.drawPolygon([186, 188, 222, 200, 206, 234, 172, 220]);
      gfx.endFill();
      gfx.lineStyle(1.5, 0x38bdf8, 0.7);
      gfx.beginFill(0x526b80, 1);
      gfx.drawPolygon([132, 130, 268, 176, 256, 198, 124, 148]);
      gfx.endFill();
      gfx.beginFill(0x1e3a52, 1);
      gfx.drawEllipse(128, 108, 26, 18);
      gfx.endFill();
      gfx.beginFill(0x67e8f9, 0.85);
      gfx.drawEllipse(128, 102, 14, 9);
      gfx.endFill();
      gfx.lineStyle(0);
    }
  }

  function drawHeadlandTower(gfx, isOcean, t) {
    gfx.clear();
    const bx = OCEAN_LIGHTHOUSE_BASE.x;
    const by = OCEAN_LIGHTHOUSE_BASE.y;
    const pulse = 0.5 + 0.5 * Math.sin(t * 3.2);

    if (!isOcean) {
      // Sunlit AoE2 Mediterranean Stone Coastal Lighthouse perched on circular tower base
      // Base shadow
      gfx.beginFill(0x0f172a, 0.32);
      gfx.drawEllipse(bx + 3, by + 3, 17, 9);
      gfx.endFill();

      // Tapered stone shaft (pixel-crisp layered masonry)
      gfx.lineStyle(1, 0x45392c, 0.95);
      gfx.beginFill(0xd9ceb2, 1);
      gfx.drawPolygon([bx - 12, by + 1, bx + 12, by + 1, bx + 9, by - 28, bx - 9, by - 28]);
      gfx.endFill();

      // Right-side sunlight shadow band
      gfx.lineStyle(0);
      gfx.beginFill(0xb0a387, 0.72);
      gfx.drawPolygon([bx + 2, by, bx + 11, by, bx + 8, by - 27, bx + 2, by - 27]);
      gfx.endFill();

      // Crimson-terracotta maritime stripe
      gfx.beginFill(0xb45309, 0.92);
      gfx.drawRect(bx - 10, by - 16, 20, 5);
      gfx.endFill();

      // Gallery balcony cornice
      gfx.lineStyle(1, 0x3b2f24, 0.95);
      gfx.beginFill(0x8c7b62, 1);
      gfx.drawRect(bx - 12, by - 31, 24, 4);
      gfx.endFill();

      // Glowing glass lantern room
      gfx.lineStyle(1, 0x573c18, 0.95);
      gfx.beginFill(0xfef08a, 0.88 + pulse * 0.12);
      gfx.drawRect(bx - 7, by - 42, 14, 11);
      gfx.endFill();
      gfx.lineStyle(0);
      gfx.beginFill(0xffffff, 0.95);
      gfx.drawRect(bx - 3, by - 40, 6, 7);
      gfx.endFill();

      // Copper dome cap & finial
      gfx.lineStyle(1, 0x3f2e1f, 0.95);
      gfx.beginFill(0x9a3412, 1);
      gfx.drawPolygon([bx - 9, by - 42, bx + 9, by - 42, bx, by - 51]);
      gfx.endFill();
      gfx.lineStyle(0);
      gfx.beginFill(0xfbbf24, 1);
      gfx.drawRect(bx - 1, by - 54, 2, 4);
      gfx.endFill();
    } else {
      // Abyssal Bioluminescent Sonar Beacon Spire perched on circular pressure dome
      gfx.beginFill(0x020617, 0.38);
      gfx.drawEllipse(bx + 2, by + 3, 18, 9);
      gfx.endFill();

      // Brass-and-basalt pressure spire
      gfx.lineStyle(1, 0x0e7490, 0.9);
      gfx.beginFill(0x1e3a52, 1);
      gfx.drawPolygon([bx - 12, by + 1, bx + 12, by + 1, bx + 8, by - 26, bx - 8, by - 26]);
      gfx.endFill();

      // Bioluminescent vertical conduit strip
      gfx.lineStyle(0);
      gfx.beginFill(0x38bdf8, 0.8 + pulse * 0.2);
      gfx.drawRect(bx - 2, by - 25, 4, 24);
      gfx.endFill();

      // Brass pressure rings
      gfx.beginFill(0xb45309, 0.85);
      gfx.drawRect(bx - 11, by - 10, 22, 2);
      gfx.drawRect(bx - 9, by - 20, 18, 2);
      gfx.endFill();

      // Resonator cradle
      gfx.lineStyle(1, 0x67e8f9, 0.9);
      gfx.beginFill(0x0b2538, 1);
      gfx.drawRect(bx - 10, by - 31, 20, 5);
      gfx.endFill();

      // Glowing crystal sonar core
      gfx.lineStyle(0);
      gfx.beginFill(0x38bdf8, 0.35 + pulse * 0.2);
      gfx.drawCircle(bx, by - 40, 11 + pulse * 2);
      gfx.endFill();
      gfx.beginFill(0x67e8f9, 0.95);
      gfx.drawPolygon([bx, by - 50, bx + 6, by - 40, bx, by - 31, bx - 6, by - 40]);
      gfx.endFill();
      gfx.beginFill(0xffffff, 0.95);
      gfx.drawRect(bx - 1, by - 42, 2, 4);
      gfx.endFill();
    }
  }

  function drawBeaconBeam(gfx, isOcean, t) {
    gfx.clear();
    const cx = OCEAN_LIGHTHOUSE_CROWN.x;
    const cy = OCEAN_LIGHTHOUSE_CROWN.y;

    if (!isOcean) {
      // Sweeping sunlit golden lighthouse beam with soft 3-tier distance falloff
      const sweepAng = 0.28 + Math.sin(t * 0.65) * 0.68;
      const tiers = [
        { len: 310, spread: 0.17, col: 0xfef08a, alpha: 0.045 },
        { len: 225, spread: 0.13, col: 0xfef08a, alpha: 0.075 },
        { len: 145, spread: 0.085, col: 0xfef9c3, alpha: 0.125 }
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

      // Lantern star-flare glints
      const flare = 5 + Math.sin(t * 5.0) * 1.5;
      gfx.beginFill(0xfef08a, 0.45);
      gfx.drawCircle(cx, cy, flare + 3);
      gfx.endFill();
      gfx.beginFill(0xffffff, 0.92);
      gfx.drawRect(cx - flare, cy - 1, flare * 2, 2);
      gfx.drawRect(cx - 1, cy - flare, 2, flare * 2);
      gfx.endFill();
    } else {
      // Deep-sea bioluminescent sonar beacon sweep with graduated falloff + expanding radar rings
      const sweepAng = 0.34 + Math.sin(t * 0.72) * 0.64;
      const tiers = [
        { len: 305, spread: 0.19, col: 0x22d3ee, alpha: 0.05 },
        { len: 220, spread: 0.12, col: 0x38bdf8, alpha: 0.085 },
        { len: 140, spread: 0.065, col: 0x67e8f9, alpha: 0.14 }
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

      // Two staggered expanding circular sonar rings
      for (let r = 0; r < 2; r++) {
        const phase = (t * 0.42 + r * 0.5) % 1.0;
        const rad = 16 + phase * 225;
        const alpha = (1.0 - phase) * 0.36;
        gfx.lineStyle(1.4, 0x67e8f9, alpha);
        gfx.drawCircle(cx, cy, rad);
      }
      gfx.lineStyle(0);
    }
  }

  function createOceanDistrictScene(m, core, state, profile) {
    const PIXI = core.PIXI || window.PIXI;
    const isOcean = m.isOcean;
    const era = m.era;
    const shaders = window.STARFIRE_WORLD_SHADERS;

    const worldContainer = new PIXI.Container();
    worldContainer.name = 'ocean_world_container';
    m.root.addChild(worldContainer);

    // 1. Background container (with PixelWaterFilter)
    const bgContainer = new PIXI.Container();
    bgContainer.name = 'ocean_bg_container';
    worldContainer.addChild(bgContainer);

    const fallbackGfx = new PIXI.Graphics();
    drawOceanProceduralFallback(fallbackGfx, isOcean);
    bgContainer.addChild(fallbackGfx);

    const bgKey = isOcean ? 'world_ocean_scene_ocean' : 'world_ocean_scene_land';
    const bgSprite = new PIXI.Sprite(PIXI.Texture.EMPTY);
    bgSprite.width = VIEW_W;
    bgSprite.height = VIEW_H;
    bgSprite.visible = false;
    bgContainer.addChild(bgSprite);

    let waterFilter = null;
    let seasonFilter = null;
    if (core.isWebGL && shaders) {
      if (typeof shaders.createPixelWaterFilter === 'function') {
        waterFilter = shaders.createPixelWaterFilter({
          renderer: core.renderer,
          autoMask: true,
          strength: 0.68,
          pixelSize: 1.0,
          isOcean: isOcean,
          time: 0
        });
        if (waterFilter) {
          bgContainer.filterArea = new PIXI.Rectangle(0, 0, VIEW_W, VIEW_H);
          bgContainer.filters = [waterFilter];
        }
      }
      if (typeof shaders.createSeasonLightFilter === 'function') {
        seasonFilter = shaders.createSeasonLightFilter({
          renderer: core.renderer,
          season: 0.5,
          warmBoost: isOcean ? 0.36 : 0.42,
          isOcean: isOcean,
          vignette: 0.14,
          time: 0
        });
        if (seasonFilter) {
          worldContainer.filterArea = new PIXI.Rectangle(0, 0, VIEW_W, VIEW_H);
          worldContainer.filters = [seasonFilter];
        }
      }
    }

    // 2. Ambient sea wakes, current ribbons, god-rays, buoy halos & bounty ripples
    const seaFxGfx = new PIXI.Graphics();
    worldContainer.addChild(seaFxGfx);

    // 3. Pier props & harbor dockhouse + headland lighthouse/sonar spire
    const propsContainer = new PIXI.Container();
    worldContainer.addChild(propsContainer);

    const propShadowGfx = new PIXI.Graphics();
    propsContainer.addChild(propShadowGfx);

    const dockhouseSprite = new PIXI.Sprite(PIXI.Texture.EMPTY);
    dockhouseSprite.anchor.set(0.5, 0.85);
    dockhouseSprite.position.set(OCEAN_DOCKHOUSE_POS.x, OCEAN_DOCKHOUSE_POS.y);
    propsContainer.addChild(dockhouseSprite);

    const crate1Sprite = new PIXI.Sprite(PIXI.Texture.EMPTY);
    crate1Sprite.anchor.set(0.5, 0.85);
    crate1Sprite.position.set(238, 184);
    crate1Sprite.scale.set(0.68, 0.68);
    propsContainer.addChild(crate1Sprite);

    const crate2Sprite = new PIXI.Sprite(PIXI.Texture.EMPTY);
    crate2Sprite.anchor.set(0.5, 0.85);
    crate2Sprite.position.set(194, 212);
    crate2Sprite.scale.set(0.64, 0.64);
    propsContainer.addChild(crate2Sprite);

    const towerGfx = new PIXI.Graphics();
    propsContainer.addChild(towerGfx);

    // 4. Fleet container (Flagship + Escorts)
    const fleetContainer = new PIXI.Container();
    worldContainer.addChild(fleetContainer);

    const fleetDefs = [
      {
        id: 'flagship',
        isFlagship: true,
        cx: 418, cy: 202,
        ampX: 108, ampY: 22,
        freq: 0.26, phase: 0.18,
        scale: 1.62,
        boost: 0,
        u: 0
      },
      {
        id: 'escort_1',
        isFlagship: false,
        cx: 342, cy: 266,
        ampX: 74, ampY: 16,
        freq: 0.22, phase: 2.35,
        scale: 1.32,
        boost: 0,
        u: 0
      },
      {
        id: 'escort_2',
        isFlagship: false,
        cx: 492, cy: 136,
        ampX: 82, ampY: 14,
        freq: 0.20, phase: 4.10,
        scale: 1.08,
        boost: 0,
        u: 0
      }
    ];

    const fleet = [];
    for (let i = 0; i < fleetDefs.length; i++) {
      const def = fleetDefs[i];
      const sp = new PIXI.Sprite(PIXI.Texture.EMPTY);
      sp.anchor.set(0.5, 0.72);
      fleetContainer.addChild(sp);
      fleet.push(Object.assign({}, def, {
        sprite: sp,
        spriteKey: '',
        x: def.cx,
        y: def.cy,
        dirX: 1
      }));
    }

    // 5. Pier dockworkers / navigators (player's living species!)
    const workersContainer = new PIXI.Container();
    worldContainer.addChild(workersContainer);

    const workerDefs = [
      { ax: 146, ay: 152, bx: 172, by: 162, speed: 0.34, phase: 0.2 },
      { ax: 214, ay: 178, bx: 256, by: 194, speed: 0.29, phase: 1.9 },
      { ax: 192, ay: 200, bx: 208, by: 210, speed: 0.40, phase: 3.7 }
    ];
    const workers = [];
    for (let i = 0; i < workerDefs.length; i++) {
      const wd = workerDefs[i];
      const sp = new PIXI.Sprite(PIXI.Texture.EMPTY);
      sp.anchor.set(0.5, 0.88);
      sp.scale.set(0.42, 0.42);
      workersContainer.addChild(sp);
      workers.push(Object.assign({}, wd, {
        sprite: sp,
        spriteKey: '',
        x: wd.ax,
        y: wd.ay,
        hopTimer: 0
      }));
    }

    // 6. Wildlife container (Land: seabird flocks ONLY; Ocean: jellyfish & reef fish ONLY!)
    const wildlifeContainer = new PIXI.Container();
    worldContainer.addChild(wildlifeContainer);

    const wildlife = [];
    // Create 7 pooled wildlife slots (3 used for Land birds; 3 jellies + 4 reef fish used for Ocean)
    for (let i = 0; i < 7; i++) {
      const sp = new PIXI.Sprite(PIXI.Texture.EMPTY);
      sp.anchor.set(0.5, 0.5);
      wildlifeContainer.addChild(sp);
      wildlife.push({
        idx: i,
        sprite: sp,
        spriteKey: '',
        kind: i < 3 ? 'primary' : 'secondary',
        x: 240 + (i * 63) % 360,
        y: 52 + (i * 47) % 250,
        vx: (i % 2 === 0 ? 1 : -1) * (14 + (i % 3) * 6),
        baseY: 56 + (i * 44) % 240,
        amp: 7 + (i % 3) * 3,
        freq: 0.9 + (i % 4) * 0.28,
        phase: i * 1.17
      });
    }

    // 7. Lighthouse beam / sonar beacon sweep overlay
    const lightGfx = new PIXI.Graphics();
    worldContainer.addChild(lightGfx);

    // 8. Diegetic hotspot micro-pills (Flagship + Sea Bounty) in screen-crisp overlay below doorways
    const hotspotOverlayGfx = new PIXI.Graphics();
    m.portalContainer.addChildAt(hotspotOverlayGfx, 0);

    const flagshipTag = new PIXI.Text(isOcean ? '深海贸易舰队' : '远洋旗舰商队', {
      fontFamily: 'system-ui, "PingFang SC", "Microsoft YaHei", sans-serif',
      fontSize: 9,
      fontWeight: '700',
      fill: isOcean ? '#bae6fd' : '#fef3c7',
      stroke: '#09111f',
      strokeThickness: 2
    });
    flagshipTag.anchor.set(0.5, 0.5);
    m.portalContainer.addChild(flagshipTag);

    const bountyTag = new PIXI.Text(isOcean ? '洋流富矿热泉' : '丰饶海产渔场', {
      fontFamily: 'system-ui, "PingFang SC", "Microsoft YaHei", sans-serif',
      fontSize: 9,
      fontWeight: '700',
      fill: isOcean ? '#99f6e4' : '#fef08a',
      stroke: '#09111f',
      strokeThickness: 2
    });
    bountyTag.anchor.set(0.5, 0.5);
    m.portalContainer.addChild(bountyTag);

    // Ambient bubble / sea-spray particles
    const motes = [];
    for (let i = 0; i < 26; i++) {
      motes.push({
        x: (i * 79 + 190) % VIEW_W,
        y: (i * 53 + 20) % VIEW_H,
        spd: 10 + (i % 5) * 5,
        size: i % 4 === 0 ? 2 : 1,
        phase: i * 0.9
      });
    }

    m.ocean = {
      worldContainer: worldContainer,
      bgContainer: bgContainer,
      fallbackGfx: fallbackGfx,
      bgSprite: bgSprite,
      bgKey: bgKey,
      bgLoaded: false,
      waterFilter: waterFilter,
      seasonFilter: seasonFilter,
      seaFxGfx: seaFxGfx,
      propShadowGfx: propShadowGfx,
      dockhouseSprite: dockhouseSprite,
      dockhouseKey: '',
      crate1Sprite: crate1Sprite,
      crate2Sprite: crate2Sprite,
      towerGfx: towerGfx,
      fleet: fleet,
      workers: workers,
      wildlife: wildlife,
      lightGfx: lightGfx,
      hotspotOverlayGfx: hotspotOverlayGfx,
      flagshipTag: flagshipTag,
      bountyTag: bountyTag,
      motes: motes,
      bountyPos: isOcean ? { x: 488, y: 286 } : { x: 495, y: 295 },
      bountyFlash: 0,
      hoveredHotspot: null, // 'flagship' | 'bounty' | null
      renderedSpriteKeys: []
    };

    // Kick off immediate asset fetch so textures bind as soon as ready
    core.assets.getTexture(bgKey);
    syncOceanAssetsAndFrame(m, core, 0, 0, state, profile, null);
  }

  function syncOceanAssetsAndFrame(m, core, dt, t, state, profile, meta) {
    const oc = m.ocean;
    if (!oc) return;
    const isOcean = m.isOcean;
    const era = m.era;
    const renderedKeys = new Set();

    // Sync background texture (fallback stays visible until real .webp is valid!)
    const targetBgKey = isOcean ? 'world_ocean_scene_ocean' : 'world_ocean_scene_land';
    if (oc.bgKey !== targetBgKey) {
      oc.bgKey = targetBgKey;
      oc.bgLoaded = false;
      oc.bgSprite.visible = false;
      oc.fallbackGfx.visible = true;
      drawOceanProceduralFallback(oc.fallbackGfx, isOcean);
      oc.bountyPos = isOcean ? { x: 488, y: 286 } : { x: 495, y: 295 };
      oc.flagshipTag.text = isOcean ? '深海贸易舰队' : '远洋旗舰商队';
      oc.flagshipTag.style.fill = isOcean ? '#bae6fd' : '#fef3c7';
      oc.bountyTag.text = isOcean ? '洋流富矿热泉' : '丰饶海产渔场';
      oc.bountyTag.style.fill = isOcean ? '#99f6e4' : '#fef08a';
    }
    if (!oc.bgLoaded) {
      const bgTex = getOceanSafeTexture(core, oc.bgKey, isOcean);
      if (bgTex) {
        oc.bgSprite.texture = bgTex;
        oc.bgSprite.width = VIEW_W;
        oc.bgSprite.height = VIEW_H;
        oc.bgSprite.visible = true;
        oc.fallbackGfx.visible = false;
        oc.bgLoaded = true;
      }
    }
    if (oc.bgLoaded) renderedKeys.add(oc.bgKey);

    // Update GPU shader uniforms
    if (oc.waterFilter) {
      oc.waterFilter.setTime(t);
      oc.waterFilter.setOcean(isOcean);
      oc.waterFilter.setStrength(0.68);
    }
    if (oc.seasonFilter) {
      oc.seasonFilter.setTime(t);
      oc.seasonFilter.setOcean(isOcean);
      oc.seasonFilter.setSeason(getSeasonProgress(meta));
      oc.seasonFilter.setWarmBoost(isOcean ? 0.36 : 0.42);
    }

    // Bind pier dockhouse & cargo props (100% aquatic-pure in Ocean mode!)
    const dockKey = isOcean
      ? (era >= 3 ? 'bld_i_ocean_port' : 'bld_b_ocean_wharf')
      : (era >= 3 ? 'bld_i_port' : 'bld_b_wharf');
    const dockTex = getOceanSafeTexture(core, dockKey, isOcean);
    if (dockTex) {
      oc.dockhouseSprite.texture = dockTex;
      oc.dockhouseSprite.visible = true;
      oc.dockhouseSprite.scale.set(0.88, 0.88);
      oc.dockhouseKey = dockKey;
      renderedKeys.add(dockKey);
    } else {
      oc.dockhouseSprite.visible = false;
    }

    const crate1Key = 'bld_b_prop_crates';
    const crate1Tex = getOceanSafeTexture(core, crate1Key, isOcean);
    if (crate1Tex) {
      oc.crate1Sprite.texture = crate1Tex;
      oc.crate1Sprite.visible = true;
      renderedKeys.add(crate1Key);
    } else {
      oc.crate1Sprite.visible = false;
    }

    const crate2Key = era >= 3 ? 'bld_i_prop_steel' : 'bld_b_prop_ingots';
    const crate2Tex = getOceanSafeTexture(core, crate2Key, isOcean);
    if (crate2Tex) {
      oc.crate2Sprite.texture = crate2Tex;
      oc.crate2Sprite.visible = true;
      renderedKeys.add(crate2Key);
    } else {
      oc.crate2Sprite.visible = false;
    }

    // Ground shadows under dockhouse & cargo props
    const psGfx = oc.propShadowGfx;
    psGfx.clear();
    psGfx.beginFill(0x09111f, 0.34);
    psGfx.drawEllipse(OCEAN_DOCKHOUSE_POS.x, OCEAN_DOCKHOUSE_POS.y + 1, 22, 8);
    psGfx.drawEllipse(238, 185, 11, 4);
    psGfx.drawEllipse(194, 213, 10, 4);
    psGfx.endFill();

    // Update headland lighthouse / abyssal sonar spire & beam
    drawHeadlandTower(oc.towerGfx, isOcean, t);
    drawBeaconBeam(oc.lightGfx, isOcean, t);

    // Update living evolving fleet
    const seaFx = oc.seaFxGfx;
    seaFx.clear();

    // Ocean-only: subtle sunlit underwater god-ray shafts & glowing buoy pulses
    if (isOcean) {
      for (let i = 0; i < 4; i++) {
        const rx = 180 + i * 125 + Math.sin(t * 0.45 + i) * 18;
        const alpha = 0.055 + 0.025 * Math.sin(t * 1.1 + i * 1.7);
        seaFx.beginFill(0x67e8f9, alpha);
        seaFx.drawPolygon([rx, 0, rx + 46, 0, rx - 34, VIEW_H, rx - 88, VIEW_H]);
        seaFx.endFill();
      }
      // Animated deep-sea current streamlines
      for (let s = 0; s < 5; s++) {
        const prog = (t * 0.16 + s * 0.2) % 1.0;
        const lx = lerp(255, 625, prog);
        const ly = 200 + s * 18 + Math.sin(prog * 6.28 + s) * 8;
        const a = Math.sin(prog * Math.PI) * 0.42;
        seaFx.beginFill(0x38bdf8, a);
        seaFx.drawRoundedRect(lx - 18, ly, 36, 2, 1);
        seaFx.endFill();
      }
      // Pulsing cyan halos on the 7 seafloor channel beacons
      for (let i = 0; i < OCEAN_BUOYS.length; i++) {
        const bp = OCEAN_BUOYS[i];
        const p = 0.5 + 0.5 * Math.sin(t * 2.8 + i * 0.9);
        seaFx.lineStyle(1, 0x67e8f9, 0.28 + p * 0.34);
        seaFx.drawEllipse(bp.x, bp.y, 9 + p * 4, 5 + p * 2.2);
      }
      seaFx.lineStyle(0);
    }

    // Update fleet positions, sprites & wake foam trails
    for (let i = 0; i < oc.fleet.length; i++) {
      const sh = oc.fleet[i];
      if (sh.boost > 0) sh.boost = Math.max(0, sh.boost - dt);
      const speedMul = sh.boost > 0 ? 2.4 : 1.0;
      sh.u += dt * sh.freq * speedMul;

      const angle = sh.phase + sh.u;
      const prevX = sh.x;
      sh.x = sh.cx + Math.sin(angle) * sh.ampX;
      sh.y = sh.cy + Math.sin(angle * 2.0) * sh.ampY;
      const dx = sh.x - prevX;
      if (Math.abs(dx) > 0.002) {
        sh.dirX = dx >= 0 ? 1 : -1;
      }

      // Evolving vessel sprite (100% pure Land vs Ocean)
      let vesselKey;
      if (isOcean) {
        if (sh.isFlagship) {
          vesselKey = era >= 3 ? 'spr_iron_sub_freighter' : 'spr_bronze_sub_pod';
        } else if (i === 1) {
          vesselKey = 'spr_ocean_convoy';
        } else {
          vesselKey = era >= 3 ? 'spr_ocean_convoy' : 'spr_bronze_sub_pod';
        }
      } else {
        if (sh.isFlagship) {
          vesselKey = era >= 3 ? 'spr_iron_carrack' : 'spr_bronze_galley';
        } else {
          vesselKey = 'spr_bronze_galley';
        }
      }

      const vTex = getOceanSafeTexture(core, vesselKey, isOcean);
      if (vTex) {
        sh.sprite.texture = vTex;
        sh.sprite.visible = true;
        sh.spriteKey = vesselKey;
        renderedKeys.add(vesselKey);
      } else {
        sh.sprite.visible = false;
      }

      const bob = Math.sin(t * 2.6 + i * 1.7) * 2.0;
      sh.sprite.position.set(Math.round(sh.x), Math.round(sh.y + bob));
      sh.sprite.scale.set(sh.dirX * sh.scale, sh.scale);
      sh.sprite.rotation = Math.cos(t * 2.2 + i) * 0.032;

      // Water shadow + crisp animated V-shaped wake foam / cyan thruster bubbles
      const wakeDir = -sh.dirX;
      const wx0 = sh.x + wakeDir * 14 * sh.scale;
      const wy0 = sh.y + 7 * sh.scale;

      seaFx.beginFill(isOcean ? 0x03111f : 0x0a2e4d, 0.36);
      seaFx.drawEllipse(sh.x, sh.y + 8 * sh.scale, 18 * sh.scale, 5.5 * sh.scale);
      seaFx.endFill();

      const wakeCol = isOcean ? 0x67e8f9 : 0xe0f2fe;
      const trailCount = sh.boost > 0 ? 6 : 4;
      for (let w = 0; w < trailCount; w++) {
        const frac = ((t * (sh.boost > 0 ? 2.4 : 1.3) + w / trailCount) % 1.0);
        const dist = frac * (28 + (sh.boost > 0 ? 16 : 0)) * sh.scale;
        const spreadY = frac * 7.5 * sh.scale;
        const alpha = (1 - frac) * (sh.boost > 0 ? 0.85 : 0.58);
        const sz = Math.max(1.5, (1 - frac * 0.5) * 3);
        seaFx.beginFill(wakeCol, alpha);
        seaFx.drawRect(Math.round(wx0 + wakeDir * dist), Math.round(wy0 - spreadY), sz + 2, 1.5);
        seaFx.drawRect(Math.round(wx0 + wakeDir * dist), Math.round(wy0 + spreadY), sz + 2, 1.5);
        seaFx.endFill();
      }

      // Flagship hover / boost golden or cyan wake halo
      if (sh.isFlagship) {
        const hoverFlag = oc.hoveredHotspot === 'flagship';
        const pFlag = 0.5 + 0.5 * Math.sin(t * 4.0);
        const haloCol = isOcean ? 0x38bdf8 : 0xfbbf24;
        const hiCol = isOcean ? 0x67e8f9 : 0xfef08a;
        if (hoverFlag || sh.boost > 0) {
          seaFx.lineStyle(2, hiCol, 0.88);
          seaFx.drawEllipse(sh.x, sh.y + 5, 34 + pFlag * 4, 15 + pFlag * 2);
          seaFx.lineStyle(1, haloCol, 0.45);
          seaFx.drawEllipse(sh.x, sh.y + 5, 42 + pFlag * 5, 19 + pFlag * 2.5);
          seaFx.lineStyle(0);
        } else {
          seaFx.lineStyle(1, haloCol, 0.30 + pFlag * 0.22);
          seaFx.drawEllipse(sh.x, sh.y + 5, 30 + pFlag * 3, 13 + pFlag * 1.5);
          seaFx.lineStyle(0);
        }
      }
    }

    // Update Rich Fishing / Abyssal Current Bounty hotspot visual
    if (oc.bountyFlash > 0) oc.bountyFlash = Math.max(0, oc.bountyFlash - dt);
    const bp = oc.bountyPos;
    const hoverBounty = oc.hoveredHotspot === 'bounty';
    const bPulse = 0.5 + 0.5 * Math.sin(t * 3.8);
    const bountyRingCol = isOcean ? 0x2dd4bf : 0xfde047;
    const bountyCoreCol = isOcean ? 0x67e8f9 : 0xffffff;

    // Expanding water / mineral rings
    for (let r = 0; r < 2; r++) {
      const rp = (t * 0.72 + r * 0.5) % 1.0;
      const radX = 10 + rp * (hoverBounty ? 30 : 24);
      const radY = radX * 0.54;
      seaFx.lineStyle(hoverBounty ? 1.8 : 1.2, bountyRingCol, (1 - rp) * (hoverBounty ? 0.92 : 0.62));
      seaFx.drawEllipse(bp.x, bp.y, radX, radY);
    }
    seaFx.lineStyle(0);

    // Circling silver fish glints (Land) OR rising mineral plume sparks (Ocean)
    for (let f = 0; f < 6; f++) {
      const ang = t * (oc.bountyFlash > 0 ? 4.4 : 2.1) + (Math.PI * 2 * f) / 6;
      const fx = bp.x + Math.cos(ang) * (12 + (f % 2) * 5);
      const fy = bp.y + Math.sin(ang) * (6 + (f % 2) * 3) - (isOcean ? ((t * 14 + f * 5) % 16) : 0);
      seaFx.beginFill(f % 2 === 0 ? bountyCoreCol : bountyRingCol, 0.82);
      seaFx.drawRect(Math.round(fx), Math.round(fy), isOcean ? 2 : 3, 2);
      seaFx.endFill();
    }
    if (hoverBounty) {
      seaFx.lineStyle(1.6, bountyCoreCol, 0.75 + bPulse * 0.25);
      seaFx.drawEllipse(bp.x, bp.y, 28 + bPulse * 3, 15 + bPulse * 2);
      seaFx.lineStyle(0);
    }

    // Update living species dockworkers on the pier
    const spKey = resolveSpeciesKey(state, profile, isOcean);
    const spTex = getOceanSafeTexture(core, spKey, isOcean);
    for (let i = 0; i < oc.workers.length; i++) {
      const w = oc.workers[i];
      if (w.hopTimer > 0) w.hopTimer = Math.max(0, w.hopTimer - dt);
      const pingPong = 0.5 + 0.5 * Math.sin(t * w.speed + w.phase);
      const prevX = w.x;
      w.x = lerp(w.ax, w.bx, pingPong);
      w.y = lerp(w.ay, w.by, pingPong);
      const facing = (w.x - prevX) >= 0 ? 1 : -1;
      const stepBob = Math.abs(Math.sin(t * 5.2 + i * 1.4)) * 2.0 + (w.hopTimer > 0 ? Math.sin(w.hopTimer * Math.PI * 3) * 5 : 0);

      // Contact shadow on stone/basalt pier
      seaFx.beginFill(0x09111f, 0.35);
      seaFx.drawEllipse(Math.round(w.x), Math.round(w.y + 1), 6, 2.5);
      seaFx.endFill();

      if (spTex) {
        w.sprite.texture = spTex;
        w.sprite.visible = true;
        w.sprite.position.set(Math.round(w.x), Math.round(w.y - stepBob));
        w.sprite.scale.set(facing * 0.40, 0.40);
        w.spriteKey = spKey;
        renderedKeys.add(spKey);
      } else {
        w.sprite.visible = false;
      }
    }

    // Update pure wildlife (Land: seabirds ONLY; Ocean: jellyfish & reef fish ONLY!)
    for (let i = 0; i < oc.wildlife.length; i++) {
      const a = oc.wildlife[i];
      if (!isOcean) {
        // Land mode: only slots 0..2 are active seabird flocks; slots 3..6 hidden!
        if (i >= 3) {
          a.sprite.visible = false;
          continue;
        }
        a.x += a.vx * dt;
        if (a.x > VIEW_W + 24) a.x = -24;
        if (a.x < -24) a.x = VIEW_W + 24;
        const wy = 34 + i * 28 + Math.sin(t * a.freq + a.phase) * a.amp;
        const bTex = getOceanSafeTexture(core, 'spr_bird_flock', false);
        if (bTex) {
          a.sprite.texture = bTex;
          a.sprite.visible = true;
          a.sprite.position.set(Math.round(a.x), Math.round(wy));
          const sc = 0.95 + (i % 2) * 0.22;
          a.sprite.scale.set((a.vx >= 0 ? 1 : -1) * sc, sc * (0.9 + 0.14 * Math.sin(t * 7.5 + i)));
          a.sprite.alpha = 0.92;
          a.spriteKey = 'spr_bird_flock';
          renderedKeys.add('spr_bird_flock');
        } else {
          a.sprite.visible = false;
        }
      } else {
        // Ocean mode: slots 0..2 glowing jellyfish, slots 3..6 darting reef fish shoals!
        const isJelly = i < 3;
        a.x += (isJelly ? a.vx * 0.42 : a.vx * 1.15) * dt;
        if (a.x > VIEW_W + 24) a.x = 180;
        if (a.x < 170) a.x = VIEW_W + 18;

        const key = isJelly ? 'spr_jelly_glow' : 'spr_reef_fish';
        const wy = isJelly
          ? (78 + i * 74 + Math.sin(t * 1.2 + a.phase) * 11)
          : (118 + (i - 3) * 52 + Math.sin(t * 2.1 + a.phase) * 9);
        const wTex = getOceanSafeTexture(core, key, true);
        if (wTex) {
          a.sprite.texture = wTex;
          a.sprite.visible = true;
          a.sprite.position.set(Math.round(a.x), Math.round(wy));
          if (isJelly) {
            const pulseS = 1.0 + 0.12 * Math.sin(t * 3.0 + a.phase);
            a.sprite.scale.set(1.05 * pulseS, 1.05 / Math.sqrt(pulseS));
            a.sprite.alpha = 0.88;
            // Bioluminescent aura glow behind jellyfish
            seaFx.beginFill(0x38bdf8, 0.16 + 0.08 * Math.sin(t * 3.0 + a.phase));
            seaFx.drawCircle(Math.round(a.x), Math.round(wy), 12);
            seaFx.endFill();
          } else {
            a.sprite.scale.set((a.vx >= 0 ? 1 : -1) * 1.05, 1.05);
            a.sprite.alpha = 0.92;
          }
          a.spriteKey = key;
          renderedKeys.add(key);
        } else {
          a.sprite.visible = false;
        }
      }
    }

    // Ambient sea-spray glints (Land) or rising abyssal bubbles (Ocean)
    for (let i = 0; i < oc.motes.length; i++) {
      const mt = oc.motes[i];
      if (isOcean) {
        mt.y -= mt.spd * dt;
        mt.x += Math.sin(t * 1.8 + mt.phase) * 5 * dt;
        if (mt.y < 0) { mt.y = VIEW_H + 4; mt.x = 180 + ((i * 73 + Math.round(t * 20)) % (VIEW_W - 180)); }
        seaFx.beginFill(i % 2 === 0 ? 0x67e8f9 : 0xbae6fd, 0.55);
        seaFx.drawRect(Math.round(mt.x), Math.round(mt.y), mt.size, mt.size);
        seaFx.endFill();
      } else {
        mt.x += mt.spd * 0.7 * dt;
        mt.y += Math.sin(t * 2.0 + mt.phase) * 3 * dt;
        if (mt.x > VIEW_W + 4) mt.x = 180;
        seaFx.beginFill(0xfef9c3, 0.35 + 0.25 * Math.sin(t * 3.2 + mt.phase));
        seaFx.drawRect(Math.round(mt.x), Math.round(mt.y), mt.size, mt.size);
        seaFx.endFill();
      }
    }

    // Update diegetic micro-pills for Flagship & Sea Bounty (with crisp custom pixel emblems)
    const hoGfx = oc.hotspotOverlayGfx;
    hoGfx.clear();

    const flagship = oc.fleet[0];
    if (flagship) {
      const iconW = 12;
      const fw = Math.ceil(oc.flagshipTag.width) + iconW + 12;
      const fh = 16;
      const fx = clamp(Math.round(flagship.x - fw * 0.5), 8, VIEW_W - fw - 8);
      const fy = clamp(Math.round(flagship.y - 34), 8, VIEW_H - fh - 8);
      const hf = oc.hoveredHotspot === 'flagship';
      const borderCol = isOcean ? (hf ? 0x67e8f9 : 0x38bdf8) : (hf ? 0xfef08a : 0xf59e0b);
      hoGfx.lineStyle(1, borderCol, hf ? 0.98 : 0.72);
      hoGfx.beginFill(isOcean ? 0x061a2c : 0x17120c, hf ? 0.92 : 0.78);
      hoGfx.drawRoundedRect(fx, fy, fw, fh, 4);
      hoGfx.endFill();
      // Crisp pixel sail (Land) or cyan hull chevron (Ocean)
      hoGfx.lineStyle(0);
      const ix = fx + 6;
      const iy = fy + 4;
      if (!isOcean) {
        hoGfx.beginFill(0xfef3c7, 0.96);
        hoGfx.drawPolygon([ix + 3, iy, ix + 7, iy + 5, ix + 3, iy + 5]);
        hoGfx.endFill();
        hoGfx.beginFill(0xf59e0b, 0.96);
        hoGfx.drawRect(ix + 1, iy + 6, 7, 2);
        hoGfx.endFill();
      } else {
        hoGfx.beginFill(0x67e8f9, 0.96);
        hoGfx.drawPolygon([ix + 1, iy + 4, ix + 5, iy + 1, ix + 8, iy + 4, ix + 5, iy + 7]);
        hoGfx.endFill();
      }
      oc.flagshipTag.position.set(Math.round(fx + iconW + (fw - iconW) * 0.5 - 1), Math.round(fy + fh * 0.5));
      oc.flagshipPillRect = { x: fx, y: fy, w: fw, h: fh };
    }

    {
      const iconW = 12;
      const bw = Math.ceil(oc.bountyTag.width) + iconW + 12;
      const bh = 16;
      const bx = clamp(Math.round(bp.x - bw * 0.5), 8, VIEW_W - bw - 8);
      const by = clamp(Math.round(bp.y - 26), 8, VIEW_H - bh - 8);
      const hb = oc.hoveredHotspot === 'bounty';
      const borderCol = isOcean ? (hb ? 0x67e8f9 : 0x2dd4bf) : (hb ? 0xfef08a : 0xfacc15);
      hoGfx.lineStyle(1, borderCol, hb ? 0.98 : 0.72);
      hoGfx.beginFill(isOcean ? 0x061a2c : 0x17120c, hb ? 0.92 : 0.78);
      hoGfx.drawRoundedRect(bx, by, bw, bh, 4);
      hoGfx.endFill();
      // Crisp pixel bounty sparkle / crystal emblem
      hoGfx.lineStyle(0);
      const ix = bx + 6;
      const iy = by + 4;
      const embCol = isOcean ? 0x5eead4 : 0xfde047;
      hoGfx.beginFill(embCol, 0.96);
      hoGfx.drawPolygon([ix + 4, iy, ix + 7, iy + 4, ix + 4, iy + 8, ix + 1, iy + 4]);
      hoGfx.endFill();
      hoGfx.beginFill(0xffffff, 0.92);
      hoGfx.drawRect(ix + 3, iy + 3, 2, 2);
      hoGfx.endFill();
      oc.bountyTag.position.set(Math.round(bx + iconW + (bw - iconW) * 0.5 - 1), Math.round(by + bh * 0.5));
      oc.bountyPillRect = { x: bx, y: by, w: bw, h: bh };
    }

    oc.renderedSpriteKeys = Array.from(renderedKeys).sort();
  }

  function hitTestOceanHotspots(m, sx, sy) {
    const oc = m && m.ocean;
    if (!oc) return null;

    // 1. Flagship trade vessel (circle + floating tag rect)
    const flagship = oc.fleet[0];
    if (flagship) {
      const fr = oc.flagshipPillRect;
      const hitTag = fr && sx >= fr.x && sx <= fr.x + fr.w && sy >= fr.y && sy <= fr.y + fr.h;
      const hitShip = Math.hypot(sx - flagship.x, sy - flagship.y) <= 36;
      if (hitTag || hitShip) {
        return {
          kind: 'ocean_hotspot',
          id: 'flagship',
          actionId: 'sail_trade_fleet',
          x: flagship.x,
          y: flagship.y,
          title: m.isOcean ? '深海贸易旗舰编队' : '远洋贸易旗舰商队',
          tag: m.isOcean ? '深海航运' : '远洋商路',
          desc: m.isOcean
            ? '调度深海货艇与护航舰群乘洋流启航，立即结算一笔丰厚贸易收益！'
            : '下令远洋旗舰商队满帆启航，立即结算一笔丰厚海贸收益！',
          extra: '左键点击立即派遣商队'
        };
      }
    }

    // 2. Rich Fishing / Abyssal Current Bounty
    const bp = oc.bountyPos;
    if (bp) {
      const br = oc.bountyPillRect;
      const hitTag = br && sx >= br.x && sx <= br.x + br.w && sy >= br.y && sy <= br.y + br.h;
      const hitSpot = Math.hypot(sx - bp.x, sy - bp.y) <= 34;
      if (hitTag || hitSpot) {
        return {
          kind: 'ocean_hotspot',
          id: 'bounty',
          actionId: 'harvest_sea_bounty',
          x: bp.x,
          y: bp.y,
          title: m.isOcean ? '洋流富矿热泉带' : '外海丰饶渔场',
          tag: m.isOcean ? '深海富产' : '渔获采集',
          desc: m.isOcean
            ? '采集热液洋流携来的稀缺矿脉与发光藻贝补给！'
            : '捕捞阳光海域洄游的丰饶鱼群，立即收获食源与海贸物资！',
          extra: '左键点击立即采集补给'
        };
      }
    }

    // 3. Pier dockworkers (delightful micro-interaction)
    for (let i = 0; i < oc.workers.length; i++) {
      const w = oc.workers[i];
      if (Math.hypot(sx - w.x, sy - (w.y - 8)) <= 15) {
        return {
          kind: 'ocean_worker',
          id: 'worker_' + i,
          workerRef: w,
          x: w.x,
          y: w.y,
          title: m.isOcean ? '洋流港领航员' : '海港码头水手',
          tag: '族人互动',
          desc: m.isOcean ? '正在核对洋流航标与深海货舱清单。' : '正在整备绳索货箱，随时准备随舰出航。',
          extra: '点击鼓舞领航水手'
        };
      }
    }

    return null;
  }

  // =========================================================================
  // Layer 3 Public Module Contract (window.STARFIRE_WORLD_LAYERS.district)
  // =========================================================================
  const districtLayer = {
    id: 'district',
    worldW: VIEW_W,
    worldH: VIEW_H,
    pannable: false,

    setLegacyBridgeCallbacks: function setLegacyBridgeCallbacks(cbs) {
      const c = cbs || {};
      if ('onZoneAction' in c) bridgeCallbacks.onZoneAction = c.onZoneAction || null;
      if ('onHoverChange' in c) bridgeCallbacks.onHoverChange = c.onHoverChange || null;
      if ('onZoneChange' in c) bridgeCallbacks.onZoneChange = c.onZoneChange || null;
      if ('onEnterZone' in c) bridgeCallbacks.onEnterZone = c.onEnterZone || null;
      if ('onExitOverview' in c) bridgeCallbacks.onExitOverview = c.onExitOverview || null;
      if ('onLockedZoneClick' in c) bridgeCallbacks.onLockedZoneClick = c.onLockedZoneClick || null;
    },

    mount: function mount(core, container, subId, state, profile) {
      this.unmount(core);

      const PIXI = core.PIXI || window.PIXI;
      const districtId = (subId === 'ocean' || CORE_DISTRICTS.has(subId)) ? subId : 'center';
      const mode = districtId === 'ocean' ? 'ocean' : 'legacy';
      const isOcean = detectIsOcean(state, profile);
      const era = getEra(state);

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

      const portalContainer = new PIXI.Container();
      portalContainer.name = 'layer3_doorway_portals';

      let legacyHost = null;
      let legacySprite = null;

      if (mode === 'legacy') {
        legacyHost = ensureLegacyOffscreen(PIXI);
        if (legacyHost) {
          if (typeof legacyHost.legacy.setActiveZoneDirect === 'function') {
            legacyHost.legacy.setActiveZoneDirect(districtId);
          } else if (typeof legacyHost.legacy.enterZone === 'function') {
            legacyHost.legacy.enterZone(districtId);
          }
          legacySprite = new PIXI.Sprite(legacyHost.tex);
          legacySprite.width = VIEW_W;
          legacySprite.height = VIEW_H;
          legacySprite.position.set(0, 0);
          legacySprite.roundPixels = true;
          root.addChild(legacySprite);
        } else {
          // Graceful fallback if civ_scene.js wasn't loaded
          const fb = new PIXI.Graphics();
          fb.beginFill(isOcean ? 0x0b2a3e : 0x2e3b2e, 1);
          fb.drawRect(0, 0, VIEW_W, VIEW_H);
          fb.endFill();
          root.addChild(fb);
        }
      }

      container.addChild(root);

      mounted = {
        core: core,
        container: container,
        root: root,
        portalContainer: portalContainer,
        subId: districtId,
        mode: mode,
        isOcean: isOcean,
        era: era,
        legacyHost: legacyHost,
        legacySprite: legacySprite,
        ocean: null,
        doorways: computeDoorways(districtId, state, profile, legacyHost && legacyHost.legacy),
        portalNodes: {},
        hoveredDoorwayId: null,
        lastHoverSig: '',
        hadLegacyHover: false,
        transitioning: false,
        time: 0
      };

      if (mode === 'ocean') {
        createOceanDistrictScene(mounted, core, state, profile);
      }

      // Always keep doorway portals on top of both legacy & ocean world visuals
      root.addChild(portalContainer);

      // Render an initial frame immediately so mounted district is crisp on frame 0
      if (mode === 'legacy' && legacyHost && state) {
        const viewData = buildLegacyViewData(state, profile, null);
        if (typeof legacyHost.legacy.renderSubDirect === 'function') {
          legacyHost.legacy.renderSubDirect(0, 0.016, state, viewData);
        } else {
          legacyHost.legacy.render(0, 0.016, state, viewData);
        }
        legacyHost.baseTex.update();
      }

      renderDoorwayPortals(mounted, 0);
    },

    unmount: function unmount(core) {
      if (!mounted) return;
      const m = mounted;
      mounted = null;

      const PIXI = (core && core.PIXI) || window.PIXI;

      // Clear hover cleanly in legacy scene & UI tooltip
      if (m.legacyHost && m.legacyHost.legacy && typeof m.legacyHost.legacy.pointerMoveWorld === 'function') {
        m.legacyHost.legacy.pointerMoveWorld(-999, -999);
      }
      if (m.lastHoverSig && typeof bridgeCallbacks.onHoverChange === 'function') {
        bridgeCallbacks.onHoverChange(null);
      }

      if (m.ocean) {
        if (m.ocean.bgContainer) m.ocean.bgContainer.filters = null;
        if (m.ocean.worldContainer) m.ocean.worldContainer.filters = null;
      }

      // Detach legacySprite cleanly without destroying reusable offscreenTex/offscreenBaseTex
      if (m.legacySprite) {
        if (m.legacySprite.parent) m.legacySprite.parent.removeChild(m.legacySprite);
        try { m.legacySprite.destroy({ children: false, texture: false, baseTexture: false }); } catch (_) { /* ignore */ }
      }

      if (m.root) {
        if (m.root.parent) m.root.parent.removeChild(m.root);
        destroyNodeSafely(m.root, PIXI);
      }

      if (core && typeof core.setCursor === 'function') {
        core.setCursor('default');
      }
    },

    update: function update(core, dt, t, state, profile, meta) {
      if (!mounted) return;
      const m = mounted;
      const step = clamp(typeof dt === 'number' && isFinite(dt) ? dt : 0.016, 0.001, 0.1);
      m.time = typeof t === 'number' && isFinite(t) ? t : (m.time + step);

      if (state || profile) {
        m.isOcean = detectIsOcean(state, profile);
        m.era = getEra(state, meta);
        m.doorways = computeDoorways(m.subId, state, profile, m.legacyHost && m.legacyHost.legacy);
      }

      if (m.mode === 'legacy' && m.legacyHost) {
        const legacy = m.legacyHost.legacy;
        if (typeof legacy.getActiveZone === 'function' && legacy.getActiveZone() !== m.subId) {
          if (typeof legacy.setActiveZoneDirect === 'function') {
            legacy.setActiveZoneDirect(m.subId);
          }
        }
        const viewData = buildLegacyViewData(state || {}, profile, meta);
        const nowMs = m.time * 1000;
        if (typeof legacy.renderSubDirect === 'function') {
          legacy.renderSubDirect(nowMs, step, state || {}, viewData);
        } else {
          legacy.render(nowMs, step, state || {}, viewData);
        }
        if (m.legacyHost.baseTex && typeof m.legacyHost.baseTex.update === 'function') {
          m.legacyHost.baseTex.update();
        }
      } else if (m.mode === 'ocean') {
        syncOceanAssetsAndFrame(m, core, step, m.time, state || {}, profile, meta);
      }

      renderDoorwayPortals(m, m.time);
    },

    onPointerMove: function onPointerMove(core, wx, wy, sx, sy, state, profile) {
      if (!mounted) return null;
      const m = mounted;
      const client = screenToClient(core, sx, sy);

      // 1. Always test Layer 4 Interior Doorway portals FIRST!
      const doorway = hitTestDoorways(m, sx, sy);
      if (doorway) {
        m.hoveredDoorwayId = doorway.id;
        if (m.ocean) m.ocean.hoveredHotspot = null;

        // Clear any lingering legacy scene hover so tooltips never conflict
        if (m.hadLegacyHover && m.legacyHost && m.legacyHost.legacy && typeof m.legacyHost.legacy.pointerMoveWorld === 'function') {
          m.legacyHost.legacy.pointerMoveWorld(-999, -999);
          m.hadLegacyHover = false;
        }

        const cursor = doorway.unlocked ? 'pointer' : 'help';
        core.setCursor(cursor);

        const hoverInfo = {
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
          cursor: cursor,
          wx: doorway.x,
          wy: doorway.y
        };
        const sig = 'doorway:' + doorway.id + ':' + doorway.unlocked;
        if (sig !== m.lastHoverSig) {
          m.lastHoverSig = sig;
          if (typeof bridgeCallbacks.onHoverChange === 'function') {
            bridgeCallbacks.onHoverChange(hoverInfo, client.clientX, client.clientY);
          }
        }
        return hoverInfo;
      }

      m.hoveredDoorwayId = null;

      // 2. Mode-specific pointer routing
      if (m.mode === 'legacy' && m.legacyHost && typeof m.legacyHost.legacy.pointerMoveWorld === 'function') {
        const lwx = (sx * LEGACY_W) / VIEW_W;
        const lwy = (sy * LEGACY_H) / VIEW_H;
        const hit = m.legacyHost.legacy.pointerMoveWorld(lwx, lwy, client.clientX, client.clientY);
        m.hadLegacyHover = !!hit;
        m.lastHoverSig = hit ? ('legacy:' + hit.kind + ':' + hit.id) : '';
        core.setCursor(hit ? (hit.kind === 'locked_zone' ? 'help' : 'pointer') : 'default');
        if (!hit) return null;
        return {
          kind: hit.kind,
          id: hit.id,
          label: hit.label,
          title: hit.label,
          desc: hit.desc || '',
          cursor: hit.kind === 'locked_zone' ? 'help' : 'pointer',
          wx: hit.x * SCALE_X,
          wy: hit.y * SCALE_Y,
          legacyHit: hit
        };
      }

      if (m.mode === 'ocean') {
        const hit = hitTestOceanHotspots(m, sx, sy);
        if (m.ocean) {
          m.ocean.hoveredHotspot = (hit && hit.kind === 'ocean_hotspot') ? hit.id : null;
        }
        if (hit) {
          core.setCursor('pointer');
          const sig = 'ocean:' + hit.id;
          if (sig !== m.lastHoverSig) {
            m.lastHoverSig = sig;
            if (typeof bridgeCallbacks.onHoverChange === 'function') {
              bridgeCallbacks.onHoverChange({
                title: hit.title,
                tag: hit.tag,
                desc: hit.desc,
                extra: hit.extra,
                meta: hit.extra
              }, client.clientX, client.clientY);
            }
          }
          return Object.assign({}, hit, { label: hit.title, cursor: 'pointer', wx: hit.x, wy: hit.y });
        }
      }

      if (m.lastHoverSig) {
        m.lastHoverSig = '';
        if (typeof bridgeCallbacks.onHoverChange === 'function') {
          bridgeCallbacks.onHoverChange(null);
        }
      }
      core.setCursor('default');
      return null;
    },

    onPointerClick: function onPointerClick(core, wx, wy, sx, sy, state, profile) {
      if (!mounted) return false;
      const m = mounted;
      const client = screenToClient(core, sx, sy);

      // 1. Test Layer 4 Interior Doorway portals FIRST!
      const doorway = hitTestDoorways(m, sx, sy);
      if (doorway) {
        return triggerDoorwayClick(m, core, doorway);
      }

      // 2. Core 6 districts -> map directly to legacyScene.pointerClickWorld(...)
      if (m.mode === 'legacy' && m.legacyHost && typeof m.legacyHost.legacy.pointerClickWorld === 'function') {
        const lwx = (sx * LEGACY_W) / VIEW_W;
        const lwy = (sy * LEGACY_H) / VIEW_H;
        const hit = m.legacyHost.legacy.pointerClickWorld(lwx, lwy, client.clientX, client.clientY);
        if (!hit) return false;
        return {
          handled: true,
          kind: hit.kind,
          action: hit.id,
          zoneId: m.subId,
          legacyHit: hit
        };
      }

      // 3. 7th 'ocean' district hotspots
      if (m.mode === 'ocean' && m.ocean) {
        const hit = hitTestOceanHotspots(m, sx, sy);
        if (!hit) return false;

        if (hit.actionId === 'sail_trade_fleet') {
          const flagship = m.ocean.fleet[0];
          if (flagship) flagship.boost = 3.2;
          core.spawnClickBurst(hit.x, hit.y, m.isOcean ? 0x38bdf8 : 0xfbbf24, 14, true);
          core.spawnFloatingHint(
            m.isOcean ? '🔱 深海货艇乘流启航!' : '⛵ 远洋商队满帆启航!',
            hit.x,
            hit.y - 22,
            m.isOcean ? '#67e8f9' : '#fef08a',
            true
          );
          if (typeof bridgeCallbacks.onZoneAction === 'function') {
            bridgeCallbacks.onZoneAction('ocean', 'sail_trade_fleet', {
              x: hit.x,
              y: hit.y,
              era: m.era,
              isOcean: m.isOcean
            });
          }
          return {
            handled: true,
            action: 'sail_trade_fleet',
            zoneId: 'ocean'
          };
        }

        if (hit.actionId === 'harvest_sea_bounty') {
          m.ocean.bountyFlash = 1.4;
          core.spawnClickBurst(hit.x, hit.y, m.isOcean ? 0x2dd4bf : 0x7dd3fc, 12, true);
          core.spawnFloatingHint(
            m.isOcean ? '💎 采收洋流富矿补给!' : '🐟 收获外海丰饶渔获!',
            hit.x,
            hit.y - 20,
            m.isOcean ? '#99f6e4' : '#fde047',
            true
          );
          if (typeof bridgeCallbacks.onZoneAction === 'function') {
            bridgeCallbacks.onZoneAction('ocean', 'harvest_sea_bounty', {
              x: hit.x,
              y: hit.y,
              era: m.era,
              isOcean: m.isOcean
            });
          }
          return {
            handled: true,
            action: 'harvest_sea_bounty',
            zoneId: 'ocean'
          };
        }

        if (hit.kind === 'ocean_worker' && hit.workerRef) {
          hit.workerRef.hopTimer = 0.55;
          core.spawnClickBurst(hit.x, hit.y - 10, m.isOcean ? 0x67e8f9 : 0xfef08a, 8, true);
          core.spawnFloatingHint(
            m.isOcean ? '✨ 领航员士气高昂!' : '✨ 水手士气高昂!',
            hit.x,
            hit.y - 22,
            m.isOcean ? '#bae6fd' : '#fef3c7',
            true
          );
          if (typeof bridgeCallbacks.onZoneAction === 'function') {
            bridgeCallbacks.onZoneAction('ocean', 'inspire_villager', {
              x: hit.x,
              y: hit.y,
              isOcean: m.isOcean
            });
          }
          return {
            handled: true,
            action: 'inspire_villager',
            zoneId: 'ocean'
          };
        }
      }

      return false;
    },

    onEraTransition: function onEraTransition(core, newEra) {
      if (!mounted) return;
      const m = mounted;
      const targetEra = clamp(Math.floor(Number(newEra) || 2), 1, 3);
      m.era = targetEra;

      if (m.mode === 'legacy' && m.legacyHost && typeof m.legacyHost.legacy.triggerEraTransition === 'function') {
        m.legacyHost.legacy.triggerEraTransition(targetEra);
      } else if (m.mode === 'ocean') {
        const col = m.isOcean ? 0x67e8f9 : 0xfde047;
        const txtCol = m.isOcean ? '#67e8f9' : '#fef08a';
        const title = targetEra >= 3
          ? (m.isOcean ? '✨ 深海远洋舰队铁器升级!' : '✨ 远洋帆船舰队升级!')
          : (m.isOcean ? '✨ 深海青铜航队启航!' : '✨ 青铜航海时代开启!');
        core.spawnClickBurst(418, 202, col, 18, true);
        core.spawnClickBurst(176, 152, col, 14, true);
        core.spawnFloatingHint(title, VIEW_W * 0.5, VIEW_H * 0.38, txtCol, true);
      }
    },

    getDebugInfo: function getDebugInfo() {
      if (!mounted) {
        return { mounted: false, id: 'district' };
      }
      const m = mounted;
      const info = {
        mounted: true,
        id: 'district',
        subId: m.subId,
        mode: m.mode,
        isOcean: m.isOcean,
        era: m.era,
        hoveredDoorwayId: m.hoveredDoorwayId,
        doorways: m.doorways.map(function (d) {
          return {
            id: d.id,
            interiorId: d.interiorId,
            label: d.label,
            x: d.x,
            y: d.y,
            unlocked: d.unlocked,
            pillRect: d.pillRect ? Object.assign({}, d.pillRect) : null
          };
        })
      };

      if (m.mode === 'ocean' && m.ocean) {
        const f0 = m.ocean.fleet[0];
        info.ocean = {
          bgKey: m.ocean.bgKey,
          bgLoaded: m.ocean.bgLoaded,
          hasWaterFilter: !!m.ocean.waterFilter,
          hasSeasonFilter: !!m.ocean.seasonFilter,
          fleetCount: m.ocean.fleet.length,
          flagship: f0 ? {
            x: Math.round(f0.x * 10) / 10,
            y: Math.round(f0.y * 10) / 10,
            spriteKey: f0.spriteKey,
            boost: Math.round(f0.boost * 100) / 100
          } : null,
          bounty: {
            x: m.ocean.bountyPos.x,
            y: m.ocean.bountyPos.y,
            flash: Math.round(m.ocean.bountyFlash * 100) / 100
          },
          workerCount: m.ocean.workers.length,
          hoveredHotspot: m.ocean.hoveredHotspot,
          renderedSpriteKeys: m.ocean.renderedSpriteKeys.slice()
        };
      }

      if (m.mode === 'legacy' && m.legacyHost && typeof m.legacyHost.legacy.getDebugInfo === 'function') {
        info.legacy = m.legacyHost.legacy.getDebugInfo();
      }

      return info;
    }
  };

  window.STARFIRE_WORLD_LAYERS.district = districtLayer;
})();
