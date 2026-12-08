// Starfire · Layer 1: 1280x720 Pixel-CK3 x AoE2 Continent / Deep-Sea Basin Strategy Map
// Registers window.STARFIRE_WORLD_LAYERS.continent
// Strict Dual-Track Purity: 100% Land Continent vs 100% Aquatic Deep-Sea Basin
(function () {
  'use strict';

  window.STARFIRE_WORLD_LAYERS = window.STARFIRE_WORLD_LAYERS || {};

  const WORLD_W = 1280;
  const WORLD_H = 720;
  const REGIONS_URL = './assets/maps/world_continent_regions.json';

  // Exact geographic mapping between world_continent_regions.json IDs and civ_data.js NEIGHBORS
  const NATION_TO_NEIGHBOR_ID = {
    neighbor_1: 'south_granary',
    neighbor_2: 'north_iron',
    neighbor_0: 'east_trade'
  };

  const NEIGHBOR_FALLBACK = {
    south_granary: {
      era2Name: '河谷农邦', era2OceanName: '暖流藻邦',
      era3Name: '南谷粮仓省', era3OceanName: '暖流藻海省',
      specialty: '沃野粮仓 · 石料充沛', oceanSpecialty: '丰沛藻原 · 玄武充沛'
    },
    north_iron: {
      era2Name: '岭南锡矿邦', era2OceanName: '海岭锡礁邦',
      era3Name: '北境铁山省', era3OceanName: '黑烟囱矿省',
      specialty: '富矿山脉 · 军备强悍', oceanSpecialty: '富矿海岭 · 礁甲强悍'
    },
    east_trade: {
      era2Name: '海湾商埠', era2OceanName: '洋流商盟',
      era3Name: '东海商贸省', era3OceanName: '洋流总商省',
      specialty: '通商巨港 · 金库丰盈', oceanSpecialty: '洋流枢纽 · 铭币丰盈'
    }
  };

  const BANNER_KEYS = {
    player: 'map_banner_player',
    neighbor_0: 'map_banner_n0',
    neighbor_1: 'map_banner_n1',
    neighbor_2: 'map_banner_n2'
  };

  // =========================================================================
  // 1. Math, Color & Geometry Utilities
  // =========================================================================
  function clamp(v, min, max) {
    return v < min ? min : (v > max ? max : v);
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function parseColorHex(color, fallback) {
    if (typeof color === 'number' && isFinite(color)) return color;
    if (typeof color === 'string') {
      const s = color.trim();
      if (s.startsWith('#')) {
        const hex = s.slice(1);
        if (hex.length === 3) {
          const r = parseInt(hex[0] + hex[0], 16);
          const g = parseInt(hex[1] + hex[1], 16);
          const b = parseInt(hex[2] + hex[2], 16);
          if (!isNaN(r) && !isNaN(g) && !isNaN(b)) return (r << 16) | (g << 8) | b;
        } else if (hex.length === 6) {
          const n = parseInt(hex, 16);
          if (!isNaN(n)) return n;
        }
      }
    }
    return fallback !== undefined ? fallback : 0x4e9e56;
  }

  function lerpColorHex(c1, c2, t) {
    const k = clamp(t, 0, 1);
    const r1 = (c1 >> 16) & 255, g1 = (c1 >> 8) & 255, b1 = c1 & 255;
    const r2 = (c2 >> 16) & 255, g2 = (c2 >> 8) & 255, b2 = c2 & 255;
    const r = Math.round(r1 + (r2 - r1) * k);
    const g = Math.round(g1 + (g2 - g1) * k);
    const b = Math.round(b1 + (b2 - b1) * k);
    return (r << 16) | (g << 8) | b;
  }

  function brightenColorHex(c, amount) {
    return lerpColorHex(c, 0xffffff, clamp(amount, 0, 1));
  }

  function pointInPoly(px, py, pts) {
    if (!Array.isArray(pts) || pts.length < 3) return false;
    let inside = false;
    for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
      const xi = pts[i][0], yi = pts[i][1];
      const xj = pts[j][0], yj = pts[j][1];
      const intersect = ((yi > py) !== (yj > py)) &&
        (px < ((xj - xi) * (py - yi)) / ((yj - yi) || 1e-9) + xi);
      if (intersect) inside = !inside;
    }
    return inside;
  }

  function normalizePoly(pts, w, h) {
    const out = [];
    if (!Array.isArray(pts)) return out;
    const invW = 1 / (w || WORLD_W);
    const invH = 1 / (h || WORLD_H);
    for (let i = 0; i < pts.length; i++) {
      out.push([pts[i][0] * invW, pts[i][1] * invH]);
    }
    return out;
  }

  function buildPolylineMeta(points, closed) {
    const pts = Array.isArray(points) ? points : [];
    const segLens = [];
    const cumLens = [0];
    let total = 0;
    const count = closed ? pts.length : Math.max(0, pts.length - 1);
    for (let i = 0; i < count; i++) {
      const a = pts[i];
      const b = pts[(i + 1) % pts.length];
      const d = Math.hypot(b[0] - a[0], b[1] - a[1]);
      segLens.push(d);
      total += d;
      cumLens.push(total);
    }
    return { pts: pts, segLens: segLens, cumLens: cumLens, total: Math.max(1e-4, total), closed: !!closed };
  }

  function samplePolyline(meta, u) {
    const pts = meta.pts;
    if (!pts || pts.length === 0) return { x: 0, y: 0, dx: 1, dy: 0 };
    if (pts.length === 1) return { x: pts[0][0], y: pts[0][1], dx: 1, dy: 0 };
    const frac = meta.closed ? (((u % 1) + 1) % 1) : clamp(u, 0, 1);
    const targetDist = frac * meta.total;
    const segCount = meta.segLens.length;
    let idx = 0;
    while (idx < segCount - 1 && meta.cumLens[idx + 1] < targetDist) {
      idx++;
    }
    const segLen = Math.max(1e-4, meta.segLens[idx]);
    const localT = clamp((targetDist - meta.cumLens[idx]) / segLen, 0, 1);
    const a = pts[idx];
    const b = pts[(idx + 1) % pts.length];
    return {
      x: lerp(a[0], b[0], localT),
      y: lerp(a[1], b[1], localT),
      dx: (b[0] - a[0]) / segLen,
      dy: (b[1] - a[1]) / segLen
    };
  }

  function smoothPolyPoints(pts, iterations) {
    if (!Array.isArray(pts) || pts.length < 3) return pts || [];
    const passes = Math.max(0, Math.floor(iterations !== undefined ? iterations : 1));
    let cur = pts;
    for (let p = 0; p < passes; p++) {
      const next = [];
      const len = cur.length;
      for (let i = 0; i < len; i++) {
        const a = cur[i];
        const b = cur[(i + 1) % len];
        next.push([a[0] * 0.75 + b[0] * 0.25, a[1] * 0.75 + b[1] * 0.25]);
        next.push([a[0] * 0.25 + b[0] * 0.75, a[1] * 0.25 + b[1] * 0.75]);
      }
      cur = next;
    }
    return cur;
  }

  function getSmoothedPoly(m, key, rawPoly) {
    if (!Array.isArray(rawPoly) || rawPoly.length < 3) return rawPoly || [];
    if (!m.smoothPolys) m.smoothPolys = {};
    if (!m.smoothPolys[key]) {
      m.smoothPolys[key] = smoothPolyPoints(rawPoly, 1);
    }
    return m.smoothPolys[key];
  }

  function hasDomOverlay(core) {
    return !!(core && core.overlay && typeof core.overlay.syncLabels === 'function');
  }

  function drawClosedPolyPath(gfx, pts) {
    if (!Array.isArray(pts) || pts.length < 3) return;
    gfx.moveTo(pts[0][0], pts[0][1]);
    for (let i = 1; i < pts.length; i++) {
      gfx.lineTo(pts[i][0], pts[i][1]);
    }
    gfx.lineTo(pts[0][0], pts[0][1]);
  }

  function drawFilledPoly(gfx, pts, color, alpha) {
    if (!Array.isArray(pts) || pts.length < 3) return;
    const flat = [];
    for (let i = 0; i < pts.length; i++) {
      flat.push(pts[i][0], pts[i][1]);
    }
    gfx.lineStyle(0);
    gfx.beginFill(color, alpha);
    gfx.drawPolygon(flat);
    gfx.endFill();
  }

  function drawDashedPolyline(gfx, pts, closed, dashLen, gapLen, phaseOffset) {
    if (!Array.isArray(pts) || pts.length < 2) return;
    const period = Math.max(2, dashLen + gapLen);
    let distAcc = ((phaseOffset || 0) % period + period) % period;
    const segCount = closed ? pts.length : pts.length - 1;
    for (let i = 0; i < segCount; i++) {
      const ax = pts[i][0], ay = pts[i][1];
      const bx = pts[(i + 1) % pts.length][0], by = pts[(i + 1) % pts.length][1];
      const segLen = Math.hypot(bx - ax, by - ay);
      if (segLen < 0.01) continue;
      const ux = (bx - ax) / segLen;
      const uy = (by - ay) / segLen;
      let cursor = 0;
      while (cursor < segLen) {
        const modPos = (distAcc + cursor) % period;
        const inDash = modPos < dashLen;
        const step = inDash ? (dashLen - modPos) : (period - modPos);
        const nextCursor = Math.min(segLen, cursor + step);
        if (inDash && nextCursor - cursor > 0.25) {
          gfx.moveTo(ax + ux * cursor, ay + uy * cursor);
          gfx.lineTo(ax + ux * nextCursor, ay + uy * nextCursor);
        }
        cursor = nextCursor;
      }
      distAcc = (distAcc + segLen) % period;
    }
  }

  function drawDottedPolyline(gfx, pts, spacing, radius, color, alpha, outlineColor, outlineAlpha) {
    if (!Array.isArray(pts) || pts.length < 2) return;
    const step = Math.max(4, spacing || 10);
    let carry = step * 0.5;
    for (let i = 0; i < pts.length - 1; i++) {
      const ax = pts[i][0], ay = pts[i][1];
      const bx = pts[i + 1][0], by = pts[i + 1][1];
      const segLen = Math.hypot(bx - ax, by - ay);
      if (segLen < 0.01) continue;
      const ux = (bx - ax) / segLen;
      const uy = (by - ay) / segLen;
      let d = carry;
      while (d <= segLen) {
        const px = ax + ux * d;
        const py = ay + uy * d;
        if (outlineColor !== undefined) {
          gfx.beginFill(outlineColor, outlineAlpha !== undefined ? outlineAlpha : 0.72);
          gfx.drawCircle(px, py, radius + 1.1);
          gfx.endFill();
        }
        gfx.beginFill(color, alpha);
        gfx.drawCircle(px, py, radius);
        gfx.endFill();
        d += step;
      }
      carry = d - segLen;
    }
  }

  // =========================================================================
  // 2. State, Species Track, Reveal & Diplomacy Helpers
  // =========================================================================
  function detectIsOcean(state, profile) {
    if (profile && (profile.isAquatic || profile.isOcean || profile.theme === 'ocean')) return true;
    const spId = state && state.origin && state.origin.speciesId;
    if (spId && window.STARFIRE_SHARED && typeof window.STARFIRE_SHARED.isAquaticSpecies === 'function') {
      if (window.STARFIRE_SHARED.isAquaticSpecies(spId)) return true;
    }
    if (spId && (spId === 'octigoran' || spId === 'teuthid' || spId === 'carcinid' || spId === 'cetacean' || spId === 'laminarian')) {
      return true;
    }
    if (state && state.origin && state.origin.habitat === 'ocean') return true;
    if (state && state.isOcean) return true;
    return false;
  }

  function getEra(state) {
    const raw = state && typeof state.era === 'number' ? Math.floor(state.era) : 1;
    return clamp(raw, 1, 4);
  }

  function getSeasonProgress(state, meta) {
    if (meta && typeof meta.seasonProgress === 'number' && isFinite(meta.seasonProgress)) {
      return (((meta.seasonProgress % 4) + 4) % 4);
    }
    if (state && typeof state.seasonProgress === 'number' && isFinite(state.seasonProgress)) {
      return (((state.seasonProgress % 4) + 4) % 4);
    }
    if (state && typeof state.season === 'number' && isFinite(state.season)) {
      return (((state.season % 4) + 4) % 4);
    }
    return 0.55; // Bright sunlit spring default
  }

  function isNeighborIntegrated(st) {
    if (!st) return false;
    return !!(
      st.status === 'occupied' ||
      st.status === 'annexed' ||
      st.status === 'purchased' ||
      st.annexed === true ||
      st.occupied === true ||
      st.purchased === true
    );
  }

  function isNeighborVassal(st) {
    if (!st) return false;
    return !!(
      st.status === 'tributary' ||
      st.status === 'vassal' ||
      st.status === 'vassalized' ||
      st.vassalized === true ||
      st.tributary === true
    );
  }

  function isNeighborContacted(st) {
    if (!st) return false;
    return !!(
      st.spied ||
      (typeof st.intel === 'number' && st.intel > 0) ||
      st.allied ||
      st.status === 'allied' ||
      isNeighborVassal(st) ||
      isNeighborIntegrated(st)
    );
  }

  function isEmpireUnified(state) {
    if (!state) return false;
    if (state.unified === true) return true;
    const nbs = state.neighbors;
    if (!nbs) return false;
    let integrated = 0;
    const ids = ['south_granary', 'north_iron', 'east_trade'];
    for (let i = 0; i < ids.length; i++) {
      if (isNeighborIntegrated(nbs[ids[i]])) integrated++;
    }
    return integrated >= 3;
  }

  function getPlayerNationName(state, profile, isOcean) {
    if (state && typeof state.civName === 'string' && state.civName.trim()) {
      return state.civName.trim();
    }
    const era = clamp(getEra(state), 1, 3);
    const DATA = window.STARFIRE_CIV_DATA;
    if (DATA && DATA.ERAS && DATA.ERAS[era]) {
      const e = DATA.ERAS[era];
      return isOcean ? (e.oceanTitle || e.title) : e.title;
    }
    if (isOcean) {
      return era >= 3 ? '裂谷海国' : (era === 2 ? '深海礁邦' : '浅礁聚落');
    }
    return era >= 3 ? '铁器帝国' : (era === 2 ? '青铜城邦' : '石器聚落');
  }

  function getNeighborInfo(mapNationId, state, profile, isOcean, isUnified) {
    const nbId = NATION_TO_NEIGHBOR_ID[mapNationId] || null;
    const st = (state && state.neighbors && nbId && state.neighbors[nbId]) || {};
    const era = getEra(state);
    const DATA = window.STARFIRE_CIV_DATA;
    let name = '';
    let specialty = '';

    if (DATA && DATA.NEIGHBOR_BY_ID && nbId && DATA.NEIGHBOR_BY_ID[nbId]) {
      const nb = DATA.NEIGHBOR_BY_ID[nbId];
      if (typeof DATA.getNeighborDisplay === 'function') {
        const disp = DATA.getNeighborDisplay(nb, state, profile || { isAquatic: isOcean });
        name = disp.name;
        specialty = disp.specialty;
      } else {
        name = era >= 3
          ? (isOcean ? nb.era3OceanName : nb.era3Name)
          : (isOcean ? nb.era2OceanName : nb.era2Name);
        specialty = isOcean ? nb.oceanSpecialty : nb.specialty;
      }
    } else if (nbId && NEIGHBOR_FALLBACK[nbId]) {
      const fb = NEIGHBOR_FALLBACK[nbId];
      name = era >= 3
        ? (isOcean ? fb.era3OceanName : fb.era3Name)
        : (isOcean ? fb.era2OceanName : fb.era2Name);
      specialty = isOcean ? fb.oceanSpecialty : fb.specialty;
    }

    const integrated = isUnified || isNeighborIntegrated(st);
    const vassal = !integrated && isNeighborVassal(st);
    const allied = !integrated && !vassal && (st.status === 'allied' || st.allied === true);

    let statusLabel = '中立';
    let statusKind = 'neutral';
    if (integrated) {
      statusLabel = '已统合';
      statusKind = 'integrated';
    } else if (allied) {
      statusLabel = '同盟';
      statusKind = 'allied';
    } else if (vassal) {
      statusLabel = '纳贡';
      statusKind = 'tributary';
    }

    return {
      neighborId: nbId,
      name: name,
      specialty: specialty,
      statusLabel: statusLabel,
      statusKind: statusKind,
      integrated: integrated,
      vassal: vassal,
      allied: allied,
      raw: st
    };
  }

  function computeRevealState(state, profile) {
    const isOcean = detectIsOcean(state, profile);
    const era = getEra(state);
    const techs = (state && state.techs) || {};
    const buildings = (state && state.buildings) || {};
    const nbs = (state && state.neighbors) || {};
    const scoutedCount = (state && typeof state.scoutedCount === 'number') ? state.scoutedCount : 0;
    const isUnified = isEmpireUnified(state);

    const hasBronzeDip = !!(techs.diplomacy || techs.diplomatic_envoys || techs.bronze_casting || techs.bronze_smelting);

    const revN1 = isUnified || era >= 2 ||
      !!(techs.club || techs.scouting || hasBronzeDip) ||
      scoutedCount >= 1 ||
      isNeighborContacted(nbs.south_granary);

    const revN2 = isUnified || era >= 2 ||
      !!(techs.mining || techs.prospecting || techs.tin_prospecting || hasBronzeDip) ||
      scoutedCount >= 2 ||
      isNeighborContacted(nbs.north_iron);

    const revN0 = isUnified || era >= 2 ||
      !!(techs.trade || techs.barter_post || techs.sailing || techs.river_wharf || techs.coinage || hasBronzeDip) ||
      scoutedCount >= 3 ||
      isNeighborContacted(nbs.east_trade);

    const revOcean = isUnified || era >= 2 ||
      !!(techs.sailing || techs.navigation || techs.harbor || techs.river_wharf || techs.merchant_fleet || techs.grand_harbor_tech || techs.bronze_casting || techs.bronze_smelting) ||
      (buildings.harbor_wharf || 0) > 0;

    const showPorts = era >= 2 || (buildings.harbor_wharf || 0) > 0 || !!(techs.river_wharf || techs.sailing || techs.harbor);
    const showCaravans = era >= 2 || isUnified || !!(techs.barter_post || techs.trade || techs.coinage || revN1 || revN2 || revN0);
    const showShips = revOcean && (showPorts || era >= 2 || isUnified);

    const anyExternalRevealed = revN0 || revN1 || revN2 || revOcean;
    const fogSig = [
      isOcean ? 1 : 0,
      isUnified ? 1 : 0,
      revN0 ? 1 : 0,
      revN1 ? 1 : 0,
      revN2 ? 1 : 0,
      revOcean ? 1 : 0
    ].join('|');

    // Full visual state signature for borders, props & plates
    const nbSigParts = ['south_granary', 'north_iron', 'east_trade'].map(function (id) {
      const s = nbs[id] || {};
      return (s.status || 'ind') + ':' + (s.annexed ? 1 : 0) + (s.occupied ? 1 : 0) + (s.vassalized ? 1 : 0) + (s.allied ? 1 : 0);
    }).join(',');

    const visualSig = [
      fogSig,
      era,
      showPorts ? 1 : 0,
      showCaravans ? 1 : 0,
      showShips ? 1 : 0,
      (state && state.civName) || '',
      nbSigParts
    ].join('#');

    return {
      isOcean: isOcean,
      era: era,
      isUnified: isUnified,
      player: true,
      neighbor_0: revN0,
      neighbor_1: revN1,
      neighbor_2: revN2,
      ocean: revOcean,
      anyExternalRevealed: anyExternalRevealed,
      showPorts: showPorts,
      showCaravans: showCaravans,
      showShips: showShips,
      fogSig: fogSig,
      visualSig: visualSig
    };
  }

  function isRegionRevealed(regionId, reveal) {
    if (!reveal) return regionId === 'player';
    if (regionId === 'player') return true;
    if (regionId === 'ocean') return !!reveal.ocean;
    if (regionId === 'east_frontier' || regionId === 'north_archipelago') return !!reveal.ocean;
    return !!reveal[regionId];
  }

  // =========================================================================
  // 3. Sprite Resolution & Texture Helpers
  // =========================================================================
  function getCitySpriteKey(era, isOcean) {
    const e = clamp(era || 1, 1, 3);
    if (isOcean) {
      return e >= 3 ? 'aoe_o_map_city_3' : (e === 2 ? 'aoe_o_map_city_2' : 'aoe_o_map_city_1');
    }
    return e >= 3 ? 'aoe_map_city_iron' : (e === 2 ? 'aoe_map_city_bronze' : 'aoe_map_city_stone');
  }

  function getPortSpriteKey(isOcean) {
    return isOcean ? 'map_port_ocean' : 'map_port_land';
  }

  function resolveActorKey(core, rawKey, isOcean) {
    if (core && core.assets && typeof core.assets.resolveHdActorKey === 'function') {
      return core.assets.resolveHdActorKey(rawKey, isOcean);
    }
    return rawKey;
  }

  function getCaravanSpriteKey(isOcean) {
    return isOcean ? 'spr_ocean_convoy' : 'spr_caravan_cart';
  }

  function getShipSpriteKey(era, isOcean) {
    if (isOcean) {
      return era >= 3 ? 'spr_iron_sub_freighter' : 'spr_bronze_sub_pod';
    }
    return era >= 3 ? 'spr_iron_carrack' : 'spr_bronze_galley';
  }

  function bindSpriteTexture(core, sprite, key, defaultAnchorX, defaultAnchorY, targetH, holder) {
    if (!sprite || !key) return false;
    const tex = core.assets.getTexture(key);
    if (tex && tex.baseTexture && tex.baseTexture.valid) {
      const PIXI = (core && core.PIXI) || window.PIXI;
      if (PIXI && PIXI.SCALE_MODES) {
        tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
      }
      sprite.texture = tex;
      const meta = core.assets.getFrameMeta(key);
      if (meta && typeof meta.anchorX === 'number' && typeof meta.anchorY === 'number') {
        sprite.anchor.set(meta.anchorX, meta.anchorY);
      } else {
        sprite.anchor.set(
          defaultAnchorX !== undefined ? defaultAnchorX : 0.5,
          defaultAnchorY !== undefined ? defaultAnchorY : 0.85
        );
      }
      if (typeof targetH === 'number' && targetH > 0) {
        const frameH = (meta && meta.origH) || (tex.orig && tex.orig.height) || tex.height || 24;
        const sc = targetH / Math.max(1, frameH);
        const signX = sprite.scale.x < 0 ? -1 : 1;
        sprite.scale.set(signX * sc, sc);
        if (holder) holder.baseScale = sc;
      }
      sprite.visible = true;
      return true;
    }
    return false;
  }

  // =========================================================================
  // 4. Mounted Layer Instance & Rendering Pipeline
  // =========================================================================
  let mounted = null;

  function drawFallbackMapBackdrop(gfx, isOcean) {
    gfx.clear();
    // Always keep 100% opaque backing across 1280x720 so GPU filters always sample alpha = 1
    gfx.beginFill(isOcean ? 0x072038 : 0x205d85, 1);
    gfx.drawRect(0, 0, WORLD_W, WORLD_H);
    gfx.endFill();
    // Subtle continental landmass silhouette shown only before WebP finishes decoding
    gfx.beginFill(isOcean ? 0x0e3b5c : 0x5c7c3e, 1);
    gfx.drawRoundedRect(120, 80, 840, 560, 120);
    gfx.endFill();
  }

  function updateFogMask(m, reveal) {
    if (!m.fogMask || !m.regions) return;
    if (m.lastFogSig === reveal.fogSig) return;
    m.lastFogSig = reveal.fogSig;

    const mask = m.fogMask;
    const regs = m.regions;
    const w = regs.width || WORLD_W;
    const h = regs.height || WORLD_H;

    if (reveal.isUnified) {
      // Unification completely clears fog over the entire continent and ocean!
      mask.clear(255);
      mask.upload();
      if (m.fogFilter) {
        m.fogFilter.setOpacity(0.0);
      }
      return;
    }

    if (m.fogFilter) {
      m.fogFilter.setOpacity(1.0);
    }

    mask.clear(0);
    const nations = regs.nations || [];
    for (let i = 0; i < nations.length; i++) {
      const n = nations[i];
      if (!isRegionRevealed(n.id, reveal)) continue;
      const normPoly = m.normPolys[n.id] || normalizePoly(n.poly, w, h);
      m.normPolys[n.id] = normPoly;
      if (n.id === 'player') {
        mask.revealPoly(normPoly, 0.065);
        if (n.capital) {
          mask.revealCircle(n.capital[0] / w, n.capital[1] / h, 0.14, 0.075);
        }
      } else {
        mask.revealPoly(normPoly, 0.074);
        if (n.capital) {
          mask.revealCircle(n.capital[0] / w, n.capital[1] / h, 0.095, 0.06);
        }
      }
    }

    if (reveal.ocean && regs.ocean && regs.ocean.poly) {
      const oceanNorm = m.normPolys.ocean || normalizePoly(regs.ocean.poly, w, h);
      m.normPolys.ocean = oceanNorm;
      mask.revealPoly(oceanNorm, 0.08);
      if (regs.ocean.center) {
        mask.revealCircle(regs.ocean.center[0] / w, regs.ocean.center[1] / h, 0.16, 0.09);
      }
      // Seamlessly open the NE open-ocean horizon without disturbing northern alpine mountain mist
      mask.revealCircle(1135 / w, 68 / h, 0.16, 0.09);
    }

    mask.upload();
  }

  function drawCanvasFogFallback(m, reveal, t) {
    const gfx = m.fogFallbackGfx;
    if (!gfx) return;
    gfx.clear();
    if (m.core.isWebGL || !m.regions || reveal.isUnified) return;

    const isOcean = reveal.isOcean;
    const baseCol = isOcean ? 0x0b253a : 0xebe5d7;
    const puffCol = isOcean ? 0x164a66 : 0xf7f4eb;
    const rimCol = isOcean ? 0x38bdf8 : 0xb6c2cf;
    const driftX = Math.sin(t * 0.25) * 14;
    const driftY = Math.cos(t * 0.18) * 6;

    // Cover unrevealed nations & ocean with soft clustered cloud billows in Canvas fallback
    const targets = [];
    const nations = m.regions.nations || [];
    for (let i = 0; i < nations.length; i++) {
      const n = nations[i];
      if (!isRegionRevealed(n.id, reveal)) {
        targets.push({ poly: n.poly, cx: n.capital[0], cy: n.capital[1], r: 170 });
      }
    }
    if (!reveal.ocean && m.regions.ocean) {
      targets.push({ poly: m.regions.ocean.poly, cx: m.regions.ocean.center[0], cy: m.regions.ocean.center[1], r: 240 });
    }

    for (let i = 0; i < targets.length; i++) {
      const tg = targets[i];
      drawFilledPoly(gfx, tg.poly, baseCol, 0.90);
      for (let k = 0; k < 14; k++) {
        const ang = (k / 14) * Math.PI * 2 + i * 1.1;
        const dist = (k % 3) * (tg.r * 0.28);
        const px = tg.cx + Math.cos(ang) * dist + driftX * (0.6 + (k % 2) * 0.4);
        const py = tg.cy + Math.sin(ang) * dist * 0.72 + driftY;
        const rx = 56 + (k * 17) % 38;
        const ry = 34 + (k * 13) % 22;
        gfx.beginFill(k % 3 === 0 ? rimCol : puffCol, 0.62);
        gfx.drawEllipse(px, py, rx, ry);
        gfx.endFill();
      }
    }
  }

  function getNationFillAndBorderColors(nation, state, profile, reveal) {
    const isOcean = reveal.isOcean;
    const rawHex = parseColorHex(isOcean ? nation.oceanColor : nation.color, isOcean ? 0x35c4ba : 0x4e9e56);
    const imperialBase = isOcean ? 0x22d3ee : 0xeab308;
    const playerBase = isOcean ? 0x35c4ba : 0x5aa854;

    if (nation.id === 'player') {
      return {
        fill: rawHex,
        border: brightenColorHex(rawHex, 0.28),
        dashed: false
      };
    }

    const info = getNeighborInfo(nation.id, state, profile, isOcean, reveal.isUnified);
    if (info.integrated) {
      const merged = lerpColorHex(rawHex, lerpColorHex(playerBase, imperialBase, 0.55), 0.72);
      return {
        fill: merged,
        border: lerpColorHex(playerBase, imperialBase, 0.72),
        dashed: true
      };
    }
    if (info.vassal) {
      const shifted = lerpColorHex(rawHex, playerBase, 0.40);
      return {
        fill: shifted,
        border: brightenColorHex(shifted, 0.25),
        dashed: true
      };
    }
    return {
      fill: rawHex,
      border: brightenColorHex(rawHex, 0.24),
      dashed: false
    };
  }

  function rebuildTerritoryAndRoutes(m, state, profile, reveal) {
    if (!m.regions) return;
    const fillGfx = m.territoryFillGfx;
    const borderGfx = m.borderGfx;
    const routeGfx = m.routeGfx;
    fillGfx.clear();
    borderGfx.clear();
    routeGfx.clear();

    const isOcean = reveal.isOcean;
    const nations = m.regions.nations || [];
    const inkCol = isOcean ? 0x051524 : 0x1b130b;

    if (reveal.isUnified && Array.isArray(m.regions.unifiedPoly) && m.regions.unifiedPoly.length >= 3) {
      // =====================================================================
      // POST-UNIFICATION: Dissolve ALL internal borders into ONE Grand Empire!
      // =====================================================================
      const upoly = getSmoothedPoly(m, 'unified', m.regions.unifiedPoly);
      const impFill = isOcean ? 0x22d3ee : 0xf59e0b;
      const impOuter = isOcean ? 0x0891b2 : 0xd97706;
      const impMain = isOcean ? 0x22d3ee : 0xf59e0b;
      const impHi = isOcean ? 0xa5f3fc : 0xfef08a;

      // Subtle unified imperial territory wash
      drawFilledPoly(fillGfx, upoly, impFill, 0.12);

      // Majestic imperial perimeter (outer golden aura + crisp dark ink + bright gold/cyan + filigree core)
      borderGfx.lineStyle({ width: 9.5, color: impOuter, alpha: 0.22, cap: 'round', join: 'round' });
      drawClosedPolyPath(borderGfx, upoly);

      borderGfx.lineStyle({ width: 5.0, color: inkCol, alpha: 0.72, cap: 'round', join: 'round' });
      drawClosedPolyPath(borderGfx, upoly);

      borderGfx.lineStyle({ width: 3.0, color: impMain, alpha: 0.94, cap: 'round', join: 'round' });
      drawClosedPolyPath(borderGfx, upoly);

      borderGfx.lineStyle({ width: 1.2, color: impHi, alpha: 0.90, cap: 'round', join: 'round' });
      drawClosedPolyPath(borderGfx, upoly);
      borderGfx.lineStyle(0);
    } else {
      // =====================================================================
      // PRE-UNIFICATION: 4 Distinct Nations with Smooth Curved CK3 Borders
      // =====================================================================
      for (let i = 0; i < nations.length; i++) {
        const n = nations[i];
        if (!isRegionRevealed(n.id, reveal)) continue;
        const cols = getNationFillAndBorderColors(n, state, profile, reveal);
        const sPoly = getSmoothedPoly(m, n.id, n.poly);
        drawFilledPoly(fillGfx, sPoly, cols.fill, 0.12);
      }

      // Draw crisp double-stroked natural Chaikin-smoothed borders
      for (let i = 0; i < nations.length; i++) {
        const n = nations[i];
        if (!isRegionRevealed(n.id, reveal)) continue;
        const cols = getNationFillAndBorderColors(n, state, profile, reveal);
        const sPoly = getSmoothedPoly(m, n.id, n.poly);

        // Subtle ink outer edge
        borderGfx.lineStyle({ width: 3.8, color: inkCol, alpha: 0.62, cap: 'round', join: 'round' });
        if (cols.dashed) {
          drawDashedPolyline(borderGfx, sPoly, true, 12, 7, 0);
        } else {
          drawClosedPolyPath(borderGfx, sPoly);
        }

        // Warm heraldic inner color line
        borderGfx.lineStyle({ width: 2.1, color: cols.border, alpha: 0.90, cap: 'round', join: 'round' });
        if (cols.dashed) {
          drawDashedPolyline(borderGfx, sPoly, true, 12, 7, 0);
        } else {
          drawClosedPolyPath(borderGfx, sPoly);
        }
        borderGfx.lineStyle(0);
      }
    }

    // Overland dotted trade roads (only where both endpoints are revealed)
    const roads = m.regions.roads || [];
    const roadDotCol = isOcean
      ? (reveal.isUnified ? 0xa5f3fc : 0x67e8f9)
      : (reveal.isUnified ? 0xfde68a : 0xe9d4a6);
    const roadOutCol = isOcean ? 0x07263b : 0x3b2816;
    for (let i = 0; i < roads.length; i++) {
      const r = roads[i];
      if (!isRegionRevealed(r.from, reveal) || !isRegionRevealed(r.to, reveal)) continue;
      if (reveal.isUnified || reveal.era >= 3) {
        // Upgraded imperial stone highway / bioluminescent main conduit
        routeGfx.lineStyle({ width: 3.4, color: roadOutCol, alpha: 0.36, cap: 'round', join: 'round' });
        drawDashedPolyline(routeGfx, r.points, false, 7, 7, 0);
        routeGfx.lineStyle({ width: 1.8, color: roadDotCol, alpha: 0.78, cap: 'round', join: 'round' });
        drawDashedPolyline(routeGfx, r.points, false, 7, 7, 0);
        routeGfx.lineStyle(0);
      } else {
        drawDottedPolyline(routeGfx, r.points, 11, 1.8, roadDotCol, 0.80, roadOutCol, 0.62);
      }
    }

    // Maritime curved sea-lanes (only where both endpoints are revealed)
    const seaRoutes = m.regions.seaRoutes || [];
    const seaLineCol = isOcean ? 0x7dd3fc : 0xfef3c7;
    const seaOutCol = isOcean ? 0x061b30 : 0x103554;
    for (let i = 0; i < seaRoutes.length; i++) {
      const sr = seaRoutes[i];
      if (!isRegionRevealed(sr.from, reveal) || !isRegionRevealed(sr.to, reveal)) continue;
      routeGfx.lineStyle({ width: 3.2, color: seaOutCol, alpha: 0.34, cap: 'round', join: 'round' });
      drawDashedPolyline(routeGfx, sr.points, false, 8, 8, 0);
      routeGfx.lineStyle({ width: 1.6, color: seaLineCol, alpha: 0.62, cap: 'round', join: 'round' });
      drawDashedPolyline(routeGfx, sr.points, false, 8, 8, 0);
      routeGfx.lineStyle(0);
    }
  }

  function clearContainerSpritesSafely(container) {
    if (!container) return;
    const kids = container.removeChildren();
    for (let i = 0; i < kids.length; i++) {
      try {
        kids[i].destroy({ children: true, texture: false, baseTexture: false });
      } catch (_) { /* ignore */ }
    }
  }

  function clearLabelContainerSafely(container) {
    if (!container) return;
    const kids = container.removeChildren();
    for (let i = 0; i < kids.length; i++) {
      try {
        kids[i].destroy({ children: true, texture: true, baseTexture: true });
      } catch (_) { /* ignore */ }
    }
  }

  function createHeraldicBannerPin(PIXI, fillHex, accentHex, isPlayer, isOcean) {
    const g = new PIXI.Graphics();
    const poleH = isPlayer ? 17 : 14;
    const poleCol = isOcean ? 0x93d5e8 : 0xd8be8a;
    const baseShadow = isOcean ? 0x031320 : 0x1a120a;
    const hiHex = brightenColorHex(fillHex, 0.32);

    // Soft ground contact shadow (zero chunky black outline!)
    g.lineStyle(0);
    g.beginFill(baseShadow, 0.28);
    g.drawEllipse(1, 1, isPlayer ? 5.2 : 4.2, 2.0);
    g.endFill();

    // Slender bronze/pearl mast pole + top finial orb
    g.beginFill(poleCol, 0.94);
    g.drawRect(-0.8, -poleH, 1.6, poleH + 1);
    g.endFill();

    g.beginFill(accentHex, 0.98);
    g.drawCircle(0, -poleH - 1.2, isPlayer ? 1.8 : 1.4);
    g.endFill();

    // Crisp no-outline swallowtail pennant
    const fw = isPlayer ? 13 : 10.5;
    const fh = isPlayer ? 7.5 : 6.2;
    const topY = -poleH + 0.6;
    g.beginFill(fillHex, 0.95);
    g.drawPolygon([
      0.8, topY,
      0.8 + fw, topY + 1.0,
      0.8 + fw - 3.0, topY + fh * 0.5,
      0.8 + fw, topY + fh - 0.6,
      0.8, topY + fh
    ]);
    g.endFill();

    // Soft sunlit upper sheen ribbon + heraldic dot emblem
    g.beginFill(hiHex, 0.65);
    g.drawPolygon([
      0.8, topY,
      0.8 + fw - 1.2, topY + 0.9,
      0.8 + fw - 3.5, topY + 2.4,
      0.8, topY + 2.2
    ]);
    g.endFill();

    g.beginFill(accentHex, 0.92);
    g.drawCircle(0.8 + fw * 0.36, topY + fh * 0.5, isPlayer ? 1.4 : 1.1);
    g.endFill();
    return g;
  }

  function createTinyPierMarker(PIXI, isOcean) {
    const g = new PIXI.Graphics();
    g.lineStyle(0);
    if (isOcean) {
      // Subtle translucent bioluminescent reef docking node (no black outline)
      g.beginFill(0x0c4a6e, 0.38);
      g.drawEllipse(0, 1, 7.5, 3.6);
      g.endFill();
      g.beginFill(0x14b8a6, 0.85);
      g.drawEllipse(0, 0, 4.4, 2.2);
      g.endFill();
      g.beginFill(0xa5f3fc, 0.95);
      g.drawCircle(0, -0.5, 1.7);
      g.endFill();
    } else {
      // Subtle painterly timber jetty dot + warm lantern bollard (no black outline)
      g.beginFill(0x0f2c42, 0.28);
      g.drawEllipse(0, 1.5, 7.2, 3.2);
      g.endFill();
      g.beginFill(0x8d6338, 0.94);
      g.drawRoundedRect(-5.2, -1.8, 10.4, 3.6, 1.2);
      g.drawRoundedRect(-1.8, -3.2, 3.6, 6.2, 1.0);
      g.endFill();
      g.beginFill(0xc69c65, 0.92);
      g.drawRect(-4.4, -1.2, 8.8, 1.4);
      g.endFill();
      g.beginFill(0xfde68a, 0.95);
      g.drawCircle(3.4, -1.6, 1.2);
      g.endFill();
    }
    return g;
  }

  function createImperialCrownGfx(PIXI, isOcean) {
    const g = new PIXI.Graphics();
    const bodyCol = isOcean ? 0x38bdf8 : 0xf59e0b;
    const hiCol = isOcean ? 0xe0f2fe : 0xfef08a;
    const gemCol = isOcean ? 0x2dd4bf : 0xef4444;

    // Subtle painterly crown crest without harsh dark outline
    g.lineStyle(0);
    g.beginFill(0x000000, 0.22);
    g.drawEllipse(0, 5.2, 9.5, 2.5);
    g.endFill();

    g.beginFill(bodyCol, 0.96);
    g.drawPolygon([
      -8.5, 3.5,
      -10, -4,
      -5, -0.5,
      0, -7.5,
      5, -0.5,
      10, -4,
      8.5, 3.5
    ]);
    g.endFill();

    g.beginFill(hiCol, 0.95);
    g.drawRect(-7.5, 1, 15, 1.8);
    g.drawCircle(0, -8.2, 1.6);
    g.drawCircle(-10, -4.8, 1.2);
    g.drawCircle(10, -4.8, 1.2);
    g.endFill();

    g.beginFill(gemCol, 0.95);
    g.drawRect(-1.2, -2.8, 2.4, 2.4);
    g.endFill();
    return g;
  }

  function rebuildWorldPropsAndActors(core, m, state, profile, reveal) {
    const PIXI = core.PIXI || window.PIXI;
    if (!m.regions) return;

    clearContainerSpritesSafely(m.propsLayer);
    clearContainerSpritesSafely(m.actorsLayer);
    m.cityProps = [];
    m.portProps = [];
    m.bannerProps = [];
    m.caravans = [];
    m.ships = [];
    m.ambientActors = [];
    m.imperialCrest = null;
    m.pendingSprites = [];

    const isOcean = reveal.isOcean;
    const era = reveal.era;
    const cityKey = getCitySpriteKey(era, isOcean);
    const nations = m.regions.nations || [];
    const playerCol = isOcean ? 0x22d3ee : 0xeab308;

    for (let i = 0; i < nations.length; i++) {
      const n = nations[i];
      if (!isRegionRevealed(n.id, reveal)) continue;

      const capX = n.capital[0];
      const capY = n.capital[1];
      const isPlayer = n.id === 'player';

      // 1. Miniature AoE2 City Sprite
      const citySpr = new PIXI.Sprite(PIXI.Texture.EMPTY);
      const cityScale = isPlayer ? 1.18 : 1.04;
      citySpr.position.set(Math.round(capX), Math.round(capY));
      citySpr.scale.set(cityScale, cityScale);
      citySpr.zIndex = Math.round(capY);
      if (!bindSpriteTexture(core, citySpr, cityKey, 0.5, 0.86)) {
        citySpr.visible = false;
        m.pendingSprites.push({ sprite: citySpr, key: cityKey, ax: 0.5, ay: 0.86 });
      }
      m.propsLayer.addChild(citySpr);
      m.cityProps.push({
        id: n.id,
        sprite: citySpr,
        x: capX,
        y: capY,
        baseScale: cityScale,
        phase: i * 1.4
      });

      // 2. Crisp No-Outline Heraldic Banner Pin beside Capital
      const nbInfo = isPlayer ? null : getNeighborInfo(n.id, state, profile, isOcean, reveal.isUnified);
      const usePlayerBanner = isPlayer || reveal.isUnified || (nbInfo && nbInfo.integrated);
      const bannerFill = usePlayerBanner
        ? playerCol
        : parseColorHex(isOcean ? n.oceanColor : n.color, isOcean ? 0x38bdf8 : 0xc9893c);
      const bannerAccent = isOcean ? 0xe0f2fe : 0xfef08a;
      const bannerPin = createHeraldicBannerPin(PIXI, bannerFill, bannerAccent, isPlayer, isOcean);
      const bx = capX + (isPlayer ? 25 : 22);
      const by = capY - 2;
      bannerPin.position.set(Math.round(bx), Math.round(by));
      bannerPin.zIndex = Math.round(by + 2);
      m.propsLayer.addChild(bannerPin);
      m.bannerProps.push({
        id: n.id,
        sprite: bannerPin,
        x: bx,
        y: by,
        phase: i * 1.7 + 0.5
      });

      // 3. Subtle Imperial Crown Crest beside Player Capital upon Unification (clear of HiDPI DOM plate)
      if (isPlayer && reveal.isUnified) {
        const crest = createImperialCrownGfx(PIXI, isOcean);
        crest.position.set(Math.round(capX - 24), Math.round(capY - 12));
        crest.zIndex = Math.round(capY + 20);
        m.propsLayer.addChild(crest);
        m.imperialCrest = { node: crest, x: capX - 24, y: capY - 12 };
      }

      // 4. Crisp No-Outline Miniature Coastal/River Pier Dot once Era >= 2 or Harbor built
      if (reveal.showPorts && Array.isArray(n.port)) {
        const px = n.port[0];
        const py = n.port[1];
        const portMarker = createTinyPierMarker(PIXI, isOcean);
        portMarker.position.set(Math.round(px), Math.round(py));
        portMarker.zIndex = Math.round(py);
        m.propsLayer.addChild(portMarker);
        m.portProps.push({
          id: n.id,
          sprite: portMarker,
          x: px,
          y: py,
          phase: i * 2.1
        });
      }
    }

    // 5. Animated Trade Caravans along revealed overland roads
    const roads = m.regions.roads || [];
    if (reveal.showCaravans) {
      const rawCaravanKey = getCaravanSpriteKey(isOcean);
      const caravanKey = resolveActorKey(core, rawCaravanKey, isOcean);
      const caravanTargetH = 16;
      for (let i = 0; i < roads.length; i++) {
        const r = roads[i];
        if (!isRegionRevealed(r.from, reveal) || !isRegionRevealed(r.to, reveal)) continue;
        const polyMeta = buildPolylineMeta(r.points, false);
        const countOnRoad = (reveal.isUnified || era >= 3) ? 2 : 1;
        for (let k = 0; k < countOnRoad; k++) {
          const spr = new PIXI.Sprite(PIXI.Texture.EMPTY);
          const sc = 0.68;
          spr.scale.set(sc, sc);
          const holder = {
            sprite: spr,
            route: polyMeta,
            u: (i * 0.23 + k * 0.52 + 0.15) % 1.0,
            dir: k % 2 === 0 ? 1 : -1,
            speed: (22 + (i % 3) * 4) / polyMeta.total,
            baseScale: sc,
            phase: i * 1.9 + k * 3.1
          };
          if (!bindSpriteTexture(core, spr, caravanKey, 0.5, 0.78, caravanTargetH, holder)) {
            spr.visible = false;
            m.pendingSprites.push({
              sprite: spr,
              key: caravanKey,
              rawKey: rawCaravanKey,
              isOcean: isOcean,
              ax: 0.5,
              ay: 0.78,
              targetH: caravanTargetH,
              holder: holder
            });
          }
          m.actorsLayer.addChild(spr);
          m.caravans.push(holder);
        }
      }
    }

    // 6. Animated Ships / Submersibles along revealed sea routes + Ocean patrol waypoints
    const seaRoutes = m.regions.seaRoutes || [];
    if (reveal.showShips) {
      const rawShipKey = getShipSpriteKey(era, isOcean);
      const shipKey = resolveActorKey(core, rawShipKey, isOcean);
      const routeShipH = era >= 3 ? 21 : 18;
      for (let i = 0; i < seaRoutes.length; i++) {
        const sr = seaRoutes[i];
        if (!isRegionRevealed(sr.from, reveal) || !isRegionRevealed(sr.to, reveal)) continue;
        const polyMeta = buildPolylineMeta(sr.points, false);
        const spr = new PIXI.Sprite(PIXI.Texture.EMPTY);
        const sc = era >= 3 ? 0.72 : 0.68;
        spr.scale.set(sc, sc);
        const holder = {
          sprite: spr,
          route: polyMeta,
          u: (i * 0.19 + 0.22) % 1.0,
          dir: i % 2 === 0 ? 1 : -1,
          speed: (24 + (i % 3) * 5) / polyMeta.total,
          baseScale: sc,
          phase: i * 2.3,
          closed: false
        };
        if (!bindSpriteTexture(core, spr, shipKey, 0.5, 0.72, routeShipH, holder)) {
          spr.visible = false;
          m.pendingSprites.push({
            sprite: spr,
            key: shipKey,
            rawKey: rawShipKey,
            isOcean: isOcean,
            ax: 0.5,
            ay: 0.72,
            targetH: routeShipH,
            holder: holder
          });
        }
        m.actorsLayer.addChild(spr);
        m.ships.push(holder);
      }

      // Dedicated grand patrol vessels looping across the clickable Ocean region
      if (reveal.ocean && m.regions.ocean && Array.isArray(m.regions.ocean.waypoints) && m.regions.ocean.waypoints.length >= 3) {
        const loopMeta = buildPolylineMeta(m.regions.ocean.waypoints, true);
        const patrolShipH = era >= 3 ? 24 : 20;
        for (let k = 0; k < 2; k++) {
          const spr = new PIXI.Sprite(PIXI.Texture.EMPTY);
          const sc = era >= 3 ? 0.78 : 0.74;
          spr.scale.set(sc, sc);
          const holder = {
            sprite: spr,
            route: loopMeta,
            u: (0.18 + k * 0.5) % 1.0,
            dir: 1,
            speed: (28 + k * 4) / loopMeta.total,
            baseScale: sc,
            phase: k * 3.4 + 1.0,
            closed: true
          };
          if (!bindSpriteTexture(core, spr, shipKey, 0.5, 0.72, patrolShipH, holder)) {
            spr.visible = false;
            m.pendingSprites.push({
              sprite: spr,
              key: shipKey,
              rawKey: rawShipKey,
              isOcean: isOcean,
              ax: 0.5,
              ay: 0.72,
              targetH: patrolShipH,
              holder: holder
            });
          }
          m.actorsLayer.addChild(spr);
          m.ships.push(holder);
        }
      }
    }

    // 7. Subtle Ambient Continent Wildlife (Birds over Land valleys / Glowing Jellies in Ocean basin)
    const rawAmbKey = isOcean ? 'spr_jelly_glow' : 'spr_bird_flock';
    const ambKey = resolveActorKey(core, rawAmbKey, isOcean);
    const ambTargetH = isOcean ? 15 : 14;
    const ambAnchors = [
      { cx: 340, cy: 430, rx: 90, ry: 55, req: 'player' },
      { cx: 740, cy: 460, rx: 95, ry: 60, req: 'neighbor_1' },
      { cx: 750, cy: 245, rx: 85, ry: 55, req: 'neighbor_0' },
      { cx: 1090, cy: 360, rx: 80, ry: 85, req: 'ocean' }
    ];
    for (let i = 0; i < ambAnchors.length; i++) {
      const a = ambAnchors[i];
      if (!isRegionRevealed(a.req, reveal)) continue;
      const spr = new PIXI.Sprite(PIXI.Texture.EMPTY);
      const sc = isOcean ? 0.65 : 0.78;
      spr.scale.set(sc, sc);
      spr.alpha = isOcean ? 0.74 : 0.78;
      const holder = {
        sprite: spr,
        cx: a.cx,
        cy: a.cy,
        rx: a.rx,
        ry: a.ry,
        speed: 0.24 + i * 0.05,
        phase: i * 1.9,
        baseScale: sc,
        isOcean: isOcean
      };
      if (!bindSpriteTexture(core, spr, ambKey, 0.5, 0.5, ambTargetH, holder)) {
        spr.visible = false;
        m.pendingSprites.push({
          sprite: spr,
          key: ambKey,
          rawKey: rawAmbKey,
          isOcean: isOcean,
          ax: 0.5,
          ay: 0.5,
          targetH: ambTargetH,
          holder: holder
        });
      }
      m.actorsLayer.addChild(spr);
      m.ambientActors.push(holder);
    }
  }

  function createMapPlate(PIXI, cfg) {
    const cont = new PIXI.Container();
    const bg = new PIXI.Graphics();

    const titleText = new PIXI.Text(cfg.title, {
      fontFamily: 'system-ui, "PingFang SC", "Microsoft YaHei", sans-serif',
      fontSize: cfg.titleSize || 11,
      fontWeight: '700',
      fill: cfg.titleColor || '#fef3c7',
      stroke: '#0b1220',
      strokeThickness: 2.5
    });
    titleText.anchor.set(0.5, 0.5);

    let badgeText = null;
    if (cfg.badge) {
      badgeText = new PIXI.Text(cfg.badge, {
        fontFamily: 'system-ui, "PingFang SC", "Microsoft YaHei", sans-serif',
        fontSize: cfg.badgeSize || 8.5,
        fontWeight: '700',
        fill: cfg.badgeColor || '#fde68a'
      });
      badgeText.anchor.set(0.5, 0.5);
    }

    const padX = cfg.padX || 8;
    const gap = badgeText ? 5 : 0;
    const bw = Math.ceil(titleText.width + (badgeText ? (badgeText.width + gap + 8) : 0) + padX * 2);
    const bh = cfg.height || 19;

    if (badgeText) {
      const totalInner = titleText.width + gap + badgeText.width + 8;
      const startX = -totalInner * 0.5;
      titleText.position.set(Math.round(startX + titleText.width * 0.5), 0);
      badgeText.position.set(Math.round(startX + titleText.width + gap + (badgeText.width + 8) * 0.5), 0);
    } else {
      titleText.position.set(0, 0);
    }

    function drawBg(hovered) {
      bg.clear();
      const fillC = hovered ? cfg.hoverBg : cfg.bg;
      const borderC = hovered ? cfg.hoverBorder : cfg.border;
      const alpha = hovered ? 0.95 : (cfg.alpha !== undefined ? cfg.alpha : 0.84);

      // Soft drop shadow
      bg.beginFill(0x000000, 0.35);
      bg.drawRoundedRect(-bw * 0.5 + 1, -bh * 0.5 + 2, bw, bh, cfg.radius || 5);
      bg.endFill();

      // Main cartographic parchment / deep-sea plate
      bg.lineStyle(hovered ? 1.8 : (cfg.borderWidth || 1.2), borderC, hovered ? 1.0 : 0.88);
      bg.beginFill(fillC, alpha);
      bg.drawRoundedRect(-bw * 0.5, -bh * 0.5, bw, bh, cfg.radius || 5);
      bg.endFill();

      // Optional double gilded inner trim for Grand Unified Empire banner
      if (cfg.doubleTrim) {
        bg.lineStyle(1, cfg.hoverBorder, 0.55);
        bg.drawRoundedRect(-bw * 0.5 + 2.5, -bh * 0.5 + 2.5, bw - 5, bh - 5, Math.max(2, (cfg.radius || 5) - 2));
      }

      // Status badge mini-chip background
      if (badgeText && cfg.badgeBg !== undefined) {
        const chipW = Math.ceil(badgeText.width) + 8;
        const chipH = bh - 6;
        bg.lineStyle(0);
        bg.beginFill(cfg.badgeBg, hovered ? 0.95 : 0.82);
        bg.drawRoundedRect(
          Math.round(badgeText.x - chipW * 0.5),
          Math.round(-chipH * 0.5),
          chipW,
          chipH,
          3
        );
        bg.endFill();
      }
      bg.lineStyle(0);
    }

    drawBg(false);
    cont.addChild(bg);
    cont.addChild(titleText);
    if (badgeText) cont.addChild(badgeText);

    return {
      id: cfg.id,
      node: cont,
      wx: cfg.wx,
      wy: cfg.wy,
      w: bw,
      h: bh,
      hovered: false,
      drawBg: drawBg
    };
  }

  function setHoveredFromDom(m, core, regionId, hovered, state, profile) {
    if (!m || !mounted || mounted !== m) return;
    const activeState = state || m.lastState;
    const activeProfile = profile || m.lastProfile;
    const reveal = m.lastReveal || computeRevealState(activeState, activeProfile);
    const isOcean = reveal.isOcean;

    if (hovered) {
      m.domHoverRegionId = regionId;
      m.hoverRegionId = regionId;
      m.hoverRevealed = isRegionRevealed(regionId, reveal);
      if (core && typeof core.onHoverChange === 'function') {
        if (regionId === 'player') {
          const pName = getPlayerNationName(activeState, activeProfile, isOcean);
          core.onHoverChange({
            id: 'player',
            label: pName,
            hint: isOcean ? '己方主城 · 点击下潜进入主城海盆全景 ↘' : '己方主城 · 点击穿云进入主城全景 ↘'
          });
        } else if (regionId === 'ocean') {
          core.onHoverChange({
            id: 'ocean',
            label: isOcean ? '深渊洋流总道' : '远洋航道',
            hint: isOcean ? '点击进入深海洋流贸易场景 ↘' : '点击进入远洋航道与舰队场景 ↘'
          });
        } else {
          const info = getNeighborInfo(regionId, activeState, activeProfile, isOcean, reveal.isUnified);
          core.onHoverChange({
            id: regionId,
            label: info.name + '（' + info.statusLabel + '）',
            hint: (info.specialty ? info.specialty + ' · ' : '') + '点击打开政商外交面板'
          });
        }
      }
    } else if (m.domHoverRegionId === regionId) {
      m.domHoverRegionId = null;
      if (m.hoverRegionId === regionId) {
        m.hoverRegionId = null;
        m.hoverRevealed = false;
      }
      if (core && typeof core.onHoverChange === 'function') {
        core.onHoverChange(null);
      }
    }
  }

  function handleRegionClickById(m, core, regionId, state, profile, clickWx, clickWy, fromDom) {
    if (!m || !m.regions || !regionId) return false;
    const activeState = state || m.lastState;
    const activeProfile = profile || m.lastProfile;
    const reveal = m.lastReveal || computeRevealState(activeState, activeProfile);
    const isOcean = reveal.isOcean;

    if (regionId === 'ocean') {
      const oc = m.regions.ocean;
      if (!oc) return false;
      const wx = typeof clickWx === 'number' ? clickWx : (oc.center ? oc.center[0] : 1090);
      const wy = typeof clickWy === 'number' ? clickWy : (oc.center ? oc.center[1] : 390);
      if (!reveal.ocean) {
        core.spawnClickBurst(wx, wy, isOcean ? 0x38bdf8 : 0xe2e8f0, 10, true);
        core.spawnFloatingHint(
          '未知迷雾疆域 · 需研发勘探/航海/青铜外交科技驱散云雾',
          wx,
          wy - 14,
          isOcean ? '#bae6fd' : '#f1f5f9',
          true
        );
        const fogPayload = { mapRegionId: 'ocean', neighborId: null, fogged: true };
        if (fromDom && core && typeof core.onZoneAction === 'function') {
          core.onZoneAction('continent', 'scout_frontier', fogPayload);
        }
        return { handled: true, dispatched: !!fromDom, actionId: 'scout_frontier', zoneId: 'continent', payload: fogPayload };
      }

      core.spawnClickBurst(wx, wy, isOcean ? 0x22d3ee : 0x38bdf8, 14, true);
      core.spawnFloatingHint(
        isOcean ? '进入深海洋流总道 ↘' : '启航远洋航道 ↘',
        wx,
        wy - 14,
        '#bae6fd',
        true
      );
      core.startCloudZoomTransition('in', function () {
        const worldApi = window.STARFIRE_WORLD || window.STARFIRE_CIV_SCENE;
        if (worldApi && typeof worldApi.setLayer === 'function') {
          worldApi.setLayer('district', 'ocean');
        }
      }, { isOcean: isOcean, duration: 0.45 });

      return {
        handled: true,
        action: 'enter_ocean_district',
        layer: 'district',
        subId: 'ocean',
        zoneId: 'ocean'
      };
    }

    const nations = m.regions.nations || [];
    let nation = null;
    for (let i = 0; i < nations.length; i++) {
      if (nations[i].id === regionId) {
        nation = nations[i];
        break;
      }
    }
    if (!nation) return false;

    const wx = typeof clickWx === 'number' ? clickWx : (nation.capital ? nation.capital[0] : 560);
    const wy = typeof clickWy === 'number' ? clickWy : (nation.capital ? nation.capital[1] : 360);
    const revealed = isRegionRevealed(nation.id, reveal);

    if (!revealed) {
      core.spawnClickBurst(wx, wy, isOcean ? 0x38bdf8 : 0xe2e8f0, 10, true);
      core.spawnFloatingHint(
        '未知迷雾疆域 · 需研发勘探/航海/青铜外交科技驱散云雾',
        wx,
        wy - 14,
        isOcean ? '#bae6fd' : '#f1f5f9',
        true
      );
      const fogPayload = {
        mapRegionId: nation.id,
        neighborId: NATION_TO_NEIGHBOR_ID[nation.id] || null,
        fogged: true
      };
      if (fromDom && core && typeof core.onZoneAction === 'function') {
        core.onZoneAction('continent', 'scout_frontier', fogPayload);
      }
      return { handled: true, dispatched: !!fromDom, actionId: 'scout_frontier', zoneId: 'continent', payload: fogPayload };
    }

    if (nation.id === 'player') {
      const pName = getPlayerNationName(activeState, activeProfile, isOcean);
      core.spawnClickBurst(wx, wy, isOcean ? 0x22d3ee : 0xfbbf24, 14, true);
      core.spawnFloatingHint(
        (isOcean ? '下潜「' : '进入「') + pName + '」↘',
        wx,
        wy - 14,
        isOcean ? '#a5f3fc' : '#fef08a',
        true
      );
      core.startCloudZoomTransition('in', function () {
        const worldApi = window.STARFIRE_WORLD || window.STARFIRE_CIV_SCENE;
        if (worldApi && typeof worldApi.setLayer === 'function') {
          worldApi.setLayer('capital');
        }
      }, { isOcean: isOcean, duration: 0.45 });

      return {
        handled: true,
        action: 'enter_capital',
        layer: 'capital',
        zoneId: 'continent'
      };
    }

    const info = getNeighborInfo(nation.id, activeState, activeProfile, isOcean, reveal.isUnified);
    core.spawnClickBurst(wx, wy, isOcean ? 0x38bdf8 : 0xf59e0b, 12, true);
    core.spawnFloatingHint(
      '📜 ' + info.name + ' · ' + info.statusLabel,
      wx,
      wy - 14,
      isOcean ? '#a5f3fc' : '#fde68a',
      true
    );
    const diploPayload = {
      neighborId: info.neighborId,
      mapRegionId: nation.id
    };
    if (fromDom) {
      const worldApi = window.STARFIRE_WORLD || window.STARFIRE_CIV_SCENE;
      if (core && typeof core.onZoneAction === 'function') {
        core.onZoneAction('continent', 'open_neighbor_diplo', diploPayload);
      } else if (worldApi && typeof worldApi.onZoneAction === 'function') {
        worldApi.onZoneAction('continent', 'open_neighbor_diplo', diploPayload);
      }
    }
    return {
      handled: true,
      dispatched: !!fromDom,
      actionId: 'open_neighbor_diplo',
      zoneId: 'continent',
      payload: diploPayload
    };
  }

  function syncDomOverlayPlates(core, m, state, profile, reveal, badgesVisible) {
    if (!hasDomOverlay(core)) return false;

    if (m.screenLabelsLayer) {
      m.screenLabelsLayer.visible = false;
    }

    if (badgesVisible === false || !m.regions) {
      core.overlay.syncLabels([]);
      m.domPlateCount = 0;
      return true;
    }

    const isOcean = reveal.isOcean;
    const nations = m.regions.nations || [];
    const overlayItems = [];

    for (let i = 0; i < nations.length; i++) {
      const nation = nations[i];
      if (!isRegionRevealed(nation.id, reveal)) continue;
      const cap = nation.capital || [560, 360];
      const nationId = nation.id;

      let title = '';
      let badge = '';
      let badgeTone = isOcean ? 'teal' : 'gold';

      if (nationId === 'player') {
        title = getPlayerNationName(state, profile, isOcean);
        badge = reveal.isUnified
          ? (isOcean ? '深海帝都 ↘' : '帝国王都 ↘')
          : '己方主城 ↘';
        badgeTone = isOcean ? 'teal' : 'gold';
      } else {
        const info = getNeighborInfo(nationId, state, profile, isOcean, reveal.isUnified);
        title = info.name;
        badge = info.statusLabel;
        if (info.statusKind === 'integrated') {
          badgeTone = isOcean ? 'teal' : 'gold';
        } else if (info.statusKind === 'allied') {
          badgeTone = 'emerald';
        } else if (info.statusKind === 'tributary') {
          badgeTone = 'amber';
        } else {
          badgeTone = 'slate';
        }
      }

      overlayItems.push({
        id: 'cont_' + nationId,
        text: title,
        badge: badge,
        badgeTone: badgeTone,
        x: cap[0],
        y: cap[1] - (nationId === 'player' ? 34 : 30),
        space: 'world',
        align: 'bottom',
        variant: 'nation',
        isOcean: isOcean,
        hovered: (m.hoverRegionId === nationId && m.hoverRevealed),
        clickable: true,
        onClick: function () {
          handleRegionClickById(m, core, nationId, m.lastState, m.lastProfile, cap[0], cap[1], true);
        },
        onHover: function (h) {
          setHoveredFromDom(m, core, nationId, h, m.lastState, m.lastProfile);
        }
      });
    }

    if (reveal.isUnified) {
      overlayItems.push({
        id: 'cont_empire',
        text: isOcean ? '👑 深海一统海国' : '👑 星火大帝国',
        x: 560,
        y: 365,
        space: 'world',
        align: 'center',
        variant: 'empire',
        isOcean: isOcean,
        clickable: false
      });
    }

    if (reveal.ocean && m.regions.ocean) {
      const oceanCenter = m.regions.ocean.center || [1090, 390];
      overlayItems.push({
        id: 'cont_ocean',
        text: isOcean ? '深海洋流' : '远洋航道',
        badge: '进入 ↘',
        badgeTone: 'sky',
        x: oceanCenter[0],
        y: oceanCenter[1] - 6,
        space: 'world',
        align: 'center',
        variant: 'ocean',
        isOcean: isOcean,
        hovered: (m.hoverRegionId === 'ocean' && m.hoverRevealed),
        clickable: true,
        onClick: function () {
          handleRegionClickById(m, core, 'ocean', m.lastState, m.lastProfile, oceanCenter[0], oceanCenter[1], true);
        },
        onHover: function (h) {
          setHoveredFromDom(m, core, 'ocean', h, m.lastState, m.lastProfile);
        }
      });
    }

    core.overlay.syncLabels(overlayItems);
    m.domPlateCount = overlayItems.length;
    return true;
  }

  function rebuildMapPlates(core, m, state, profile, reveal) {
    if (!m.regions || !m.screenLabelsLayer) return;

    clearLabelContainerSafely(m.screenLabelsLayer);
    m.plates = [];

    // Prefer native HiDPI DOM overlay (zero blurry canvas PIXI.Text!)
    if (hasDomOverlay(core)) {
      m.screenLabelsLayer.visible = false;
      syncDomOverlayPlates(core, m, state, profile, reveal, m.badgesVisible !== false);
      return;
    }

    m.screenLabelsLayer.visible = m.badgesVisible !== false;
    const PIXI = core.PIXI || window.PIXI;
    const isOcean = reveal.isOcean;
    const nations = m.regions.nations || [];

    for (let i = 0; i < nations.length; i++) {
      const n = nations[i];
      if (!isRegionRevealed(n.id, reveal)) continue;

      const lx = (n.labelPos && n.labelPos[0]) || n.capital[0];
      const ly = (n.labelPos && n.labelPos[1]) || (n.capital[1] + 40);

      if (n.id === 'player') {
        const playerName = getPlayerNationName(state, profile, isOcean);
        const badge = reveal.isUnified
          ? (isOcean ? '深海帝都 ↘' : '帝国王都 ↘')
          : '己方主城 ↘';
        const plate = createMapPlate(PIXI, {
          id: 'player',
          wx: lx,
          wy: ly,
          title: playerName,
          badge: badge,
          titleColor: isOcean ? '#ecfeff' : '#fef9c3',
          badgeColor: isOcean ? '#042f2e' : '#451a03',
          badgeBg: isOcean ? 0x5eead4 : 0xfbbf24,
          bg: isOcean ? 0x072638 : 0x261a0e,
          hoverBg: isOcean ? 0x0e445e : 0x452d14,
          border: isOcean ? 0x22d3ee : 0xf59e0b,
          hoverBorder: isOcean ? 0xa5f3fc : 0xfef08a
        });
        m.screenLabelsLayer.addChild(plate.node);
        m.plates.push(plate);
      } else {
        const info = getNeighborInfo(n.id, state, profile, isOcean, reveal.isUnified);
        let badgeBg = 0x334155;
        let badgeColor = '#e2e8f0';
        let border = isOcean ? 0x38bdf8 : 0xc9893c;
        if (info.statusKind === 'integrated') {
          badgeBg = isOcean ? 0x0d9488 : 0xd97706;
          badgeColor = '#fef9c3';
          border = isOcean ? 0x2dd4bf : 0xf59e0b;
        } else if (info.statusKind === 'allied') {
          badgeBg = 0x15803d;
          badgeColor = '#dcfce7';
          border = 0x4ade80;
        } else if (info.statusKind === 'tributary') {
          badgeBg = 0xb45309;
          badgeColor = '#fef3c7';
          border = 0xfbbf24;
        } else {
          border = parseColorHex(isOcean ? n.oceanColor : n.color, border);
        }

        const plate = createMapPlate(PIXI, {
          id: n.id,
          wx: lx,
          wy: ly,
          title: info.name,
          badge: info.statusLabel,
          titleColor: isOcean ? '#e0f2fe' : '#fef3c7',
          badgeColor: badgeColor,
          badgeBg: badgeBg,
          bg: isOcean ? 0x081e30 : 0x1f1710,
          hoverBg: isOcean ? 0x0f3752 : 0x382817,
          border: border,
          hoverBorder: isOcean ? 0xa5f3fc : 0xfef08a,
          alpha: reveal.isUnified ? 0.78 : 0.84
        });
        m.screenLabelsLayer.addChild(plate.node);
        m.plates.push(plate);
      }
    }

    // Independent Ocean Scene Title Plate (only when Ocean is revealed)
    if (reveal.ocean && m.regions.ocean) {
      const oc = m.regions.ocean;
      const olx = (oc.labelPos && oc.labelPos[0]) || oc.center[0];
      const oly = (oc.labelPos && oc.labelPos[1]) || (oc.center[1] + 38);
      const plate = createMapPlate(PIXI, {
        id: 'ocean',
        wx: olx,
        wy: oly,
        title: isOcean ? '深海洋流 · 进入 ↘' : '远洋航道 · 进入 ↘',
        titleColor: '#e0f2fe',
        bg: isOcean ? 0x051c30 : 0x0c2d48,
        hoverBg: isOcean ? 0x0c3c5c : 0x154c73,
        border: isOcean ? 0x22d3ee : 0x38bdf8,
        hoverBorder: 0xa5f3fc
      });
      m.screenLabelsLayer.addChild(plate.node);
      m.plates.push(plate);
    }

    // Grand Unified Empire Crown Banner centered majestically over the merged continent!
    if (reveal.isUnified) {
      const empireTitle = isOcean ? '👑 深海一统海国' : '👑 星火大帝国';
      const plate = createMapPlate(PIXI, {
        id: '__unified_banner',
        wx: 562,
        wy: 352,
        title: empireTitle,
        titleSize: 13,
        height: 24,
        padX: 12,
        radius: 6,
        borderWidth: 1.8,
        doubleTrim: true,
        titleColor: isOcean ? '#ecfeff' : '#fef08a',
        bg: isOcean ? 0x06253b : 0x2b1b08,
        hoverBg: isOcean ? 0x06253b : 0x2b1b08,
        border: isOcean ? 0x22d3ee : 0xf59e0b,
        hoverBorder: isOcean ? 0xa5f3fc : 0xfef08a,
        alpha: 0.92
      });
      m.screenLabelsLayer.addChild(plate.node);
      m.plates.push(plate);
    }
  }

  function syncPlatesToScreen(core, m) {
    if (hasDomOverlay(core)) return;
    if (!m.plates || m.plates.length === 0) return;
    const vw = core.VIEW_W || 640;
    const vh = core.VIEW_H || 360;
    for (let i = 0; i < m.plates.length; i++) {
      const p = m.plates[i];
      const pos = core.camera.worldToScreen(p.wx, p.wy);
      const sx = Math.round(pos.x);
      const sy = Math.round(pos.y);
      const halfW = p.w * 0.5;
      const halfH = p.h * 0.5;
      const inView = (sx + halfW >= -8 && sx - halfW <= vw + 8 && sy + halfH >= -8 && sy - halfH <= vh + 8);
      p.node.visible = inView;
      if (inView) {
        p.node.position.set(sx, sy);
      }
      const isH = (p.id === m.hoverRegionId && m.hoverRevealed);
      if (p.hovered !== isH) {
        p.hovered = isH;
        p.drawBg(isH);
      }
    }
  }

  function drawAnimatedOverlays(m, state, profile, reveal, t) {
    const hoverGfx = m.hoverGfx;
    const cloudHoverGfx = m.cloudHoverGfx;
    const shadowGfx = m.shadowGfx;
    hoverGfx.clear();
    cloudHoverGfx.clear();
    shadowGfx.clear();

    const isOcean = reveal.isOcean;

    // 1. Subtle Cartographic Compass Rose in the clickable Ocean region (when revealed)
    if (reveal.ocean && m.regions && m.regions.ocean) {
      const cx = 1170;
      const cy = 602;
      const compCol = isOcean ? 0x67e8f9 : 0xfef3c7;
      const pulse = 0.24 + 0.08 * Math.sin(t * 1.8);
      hoverGfx.lineStyle(1.2, compCol, pulse);
      hoverGfx.drawCircle(cx, cy, 20);
      hoverGfx.drawCircle(cx, cy, 14);
      hoverGfx.moveTo(cx, cy - 26); hoverGfx.lineTo(cx, cy + 26);
      hoverGfx.moveTo(cx - 26, cy); hoverGfx.lineTo(cx + 26, cy);
      hoverGfx.lineStyle(0);
      hoverGfx.beginFill(compCol, pulse + 0.12);
      hoverGfx.drawPolygon([cx, cy - 24, cx + 3.5, cy - 6, cx, cy - 10, cx - 3.5, cy - 6]);
      hoverGfx.endFill();
    }

    // 2. Active Hover Highlight (Strictly ONLY for the 4 nations + ocean; neutral margins NEVER highlight!)
    if (m.hoverRegionId && m.regions) {
      const pulse = 0.5 + 0.5 * Math.sin(t * 5.2);
      if (m.hoverRevealed) {
        if (m.hoverRegionId === 'ocean' && m.regions.ocean) {
          const op = getSmoothedPoly(m, 'ocean', m.regions.ocean.poly);
          drawFilledPoly(hoverGfx, op, isOcean ? 0x22d3ee : 0x38bdf8, 0.12);
          hoverGfx.lineStyle({ width: 2.8, color: isOcean ? 0x67e8f9 : 0xbae6fd, alpha: 0.72 + pulse * 0.22, cap: 'round', join: 'round' });
          drawDashedPolyline(hoverGfx, op, true, 12, 8, -t * 22);
          hoverGfx.lineStyle(0);
        } else {
          const nations = m.regions.nations || [];
          let target = null;
          for (let i = 0; i < nations.length; i++) {
            if (nations[i].id === m.hoverRegionId) { target = nations[i]; break; }
          }
          if (target) {
            const sPoly = getSmoothedPoly(m, target.id, target.poly);
            if (reveal.isUnified) {
              // Post-unification: gentle warm glow inside the hovered province without re-drawing dividing borders
              const gCol = isOcean ? 0x67e8f9 : 0xfef08a;
              drawFilledPoly(hoverGfx, sPoly, gCol, 0.10 + pulse * 0.04);
              // Subtle pulsing imperial beacon ring around that city
              hoverGfx.lineStyle(2.0, gCol, 0.65 + pulse * 0.30);
              hoverGfx.drawCircle(target.capital[0], target.capital[1] - 4, 24 + pulse * 4);
              hoverGfx.lineStyle(0);
            } else {
              // Pre-unification: brighten territorial wash cleanly from 0.12 -> 0.24 (+0.12 additive) + animated dashed glow border!
              const cols = getNationFillAndBorderColors(target, state, profile, reveal);
              drawFilledPoly(hoverGfx, sPoly, cols.fill, 0.12);
              hoverGfx.lineStyle({
                width: 3.0,
                color: isOcean ? 0xa5f3fc : 0xfef08a,
                alpha: 0.72 + pulse * 0.26,
                cap: 'round',
                join: 'round'
              });
              drawDashedPolyline(hoverGfx, sPoly, true, 14, 9, t * 24);
              hoverGfx.lineStyle(0);
            }
          }
        }
      } else {
        // Hovering a still-fogged neighbor or fogged ocean: soft mystery shimmer ABOVE the cloud sea!
        let fx = null, fy = null;
        if (m.hoverRegionId === 'ocean' && m.regions.ocean) {
          fx = m.regions.ocean.center[0];
          fy = m.regions.ocean.center[1];
        } else {
          const nations = m.regions.nations || [];
          for (let i = 0; i < nations.length; i++) {
            if (nations[i].id === m.hoverRegionId) {
              fx = nations[i].capital[0];
              fy = nations[i].capital[1];
              break;
            }
          }
        }
        if (fx !== null && fy !== null) {
          const fogCol = isOcean ? 0x67e8f9 : 0xfef3c7;
          cloudHoverGfx.lineStyle(2.0, fogCol, 0.55 + pulse * 0.30);
          cloudHoverGfx.drawCircle(fx, fy, 26 + pulse * 6);
          cloudHoverGfx.lineStyle(1.2, fogCol, 0.35 + pulse * 0.20);
          cloudHoverGfx.drawCircle(fx, fy, 42 - pulse * 4);
          cloudHoverGfx.lineStyle(0);
        }
      }
    }

    // 3. Miniature City Shadows, Animated Smoke/Bubbles & Port Ripples
    for (let i = 0; i < m.cityProps.length; i++) {
      const cp = m.cityProps[i];
      const isH = (m.hoverRegionId === cp.id && m.hoverRevealed);
      const targetScale = cp.baseScale * (isH ? 1.08 : 1.0);
      cp.sprite.scale.set(targetScale, targetScale);

      // Soft ground shadow under miniature city
      shadowGfx.beginFill(0x000000, isOcean ? 0.34 : 0.28);
      shadowGfx.drawEllipse(cp.x, cp.y + 1, 20 * cp.baseScale, 6.5 * cp.baseScale);
      shadowGfx.endFill();

      // Living chimney smoke wisps (Land Era >= 2) or rising bioluminescent bubbles (Ocean)
      if (isOcean || reveal.era >= 2) {
        for (let k = 0; k < 2; k++) {
          const cycle = (t * 0.45 + cp.phase + k * 0.5) % 1.0;
          const sx = cp.x + (k === 0 ? -5 : 7) + Math.sin(t * 2.2 + cp.phase + k) * 3.5;
          const sy = cp.y - 22 - cycle * 18;
          const a = Math.sin(cycle * Math.PI) * (isOcean ? 0.55 : 0.42);
          shadowGfx.beginFill(isOcean ? 0x67e8f9 : 0xf1f5f9, a);
          shadowGfx.drawCircle(sx, sy, isOcean ? (1.5 + cycle * 1.4) : (2.0 + cycle * 2.5));
          shadowGfx.endFill();
        }
      }
    }

    // Port water ripples
    for (let i = 0; i < m.portProps.length; i++) {
      const pp = m.portProps[i];
      const wave = (t * 0.55 + pp.phase) % 1.0;
      shadowGfx.lineStyle(1.2, isOcean ? 0x67e8f9 : 0xe0f2fe, (1 - wave) * 0.48);
      shadowGfx.drawEllipse(pp.x, pp.y + 3, 10 + wave * 12, 4 + wave * 4);
      shadowGfx.lineStyle(0);
    }

    // 4. Era / Unification shockwave animation
    if (m.eraWaveTimer > 0 && m.regions && m.regions.nations && m.regions.nations[0]) {
      const p = 1 - clamp(m.eraWaveTimer / 1.15, 0, 1);
      const cap = m.regions.nations[0].capital;
      const rad = 18 + p * 360;
      const col = isOcean ? 0x67e8f9 : 0xfef08a;
      hoverGfx.lineStyle(4 * (1 - p) + 1, col, (1 - p) * 0.82);
      hoverGfx.drawCircle(cap[0], cap[1], rad);
      hoverGfx.lineStyle(0);
    }
  }

  function updateLivingActors(core, m, dt, t, reveal) {
    const isOcean = reveal.isOcean;

    // Bind any async sprites once atlases finish loading (re-resolving HD keys cleanly with fallback safety)
    if (m.pendingSprites && m.pendingSprites.length > 0) {
      for (let i = m.pendingSprites.length - 1; i >= 0; i--) {
        const item = m.pendingSprites[i];
        const resolvedKey = item.rawKey ? resolveActorKey(core, item.rawKey, item.isOcean) : item.key;
        if (bindSpriteTexture(core, item.sprite, resolvedKey, item.ax, item.ay, item.targetH, item.holder)) {
          m.pendingSprites.splice(i, 1);
        }
      }
    }

    // 1. Waving Heraldic Banners
    for (let i = 0; i < m.bannerProps.length; i++) {
      const bp = m.bannerProps[i];
      bp.sprite.skew.x = Math.sin(t * 3.2 + bp.phase) * 0.085;
      bp.sprite.y = bp.y + Math.sin(t * 2.4 + bp.phase) * 0.7;
    }

    // 2. Imperial Crown Crest gentle float
    if (m.imperialCrest) {
      const ic = m.imperialCrest;
      ic.node.y = ic.y + Math.sin(t * 2.8) * 2.2;
      const s = 1.0 + 0.05 * Math.sin(t * 3.6);
      ic.node.scale.set(s, s);
    }

    // 3. Overland Trade Caravans / Deep-Sea Convoys
    for (let i = 0; i < m.caravans.length; i++) {
      const cv = m.caravans[i];
      cv.u += cv.dir * cv.speed * dt;
      if (cv.u >= 0.96) { cv.u = 0.96; cv.dir = -1; }
      else if (cv.u <= 0.04) { cv.u = 0.04; cv.dir = 1; }

      const sample = samplePolyline(cv.route, cv.u);
      const moveDx = sample.dx * cv.dir;
      const bounce = isOcean
        ? Math.sin(t * 3.8 + cv.phase) * 1.4
        : Math.abs(Math.sin(t * 7.5 + cv.phase)) * 1.2;

      cv.sprite.position.set(sample.x, sample.y - bounce);
      cv.sprite.scale.set(moveDx < 0 ? -cv.baseScale : cv.baseScale, cv.baseScale);
      cv.sprite.zIndex = Math.round(sample.y);

      m.shadowGfx.beginFill(0x000000, 0.26);
      m.shadowGfx.drawEllipse(sample.x, sample.y + 1, 7, 2.5);
      m.shadowGfx.endFill();
    }

    // 4. Maritime Fleets & Submersibles
    for (let i = 0; i < m.ships.length; i++) {
      const sh = m.ships[i];
      if (sh.closed) {
        sh.u = (sh.u + sh.speed * dt) % 1.0;
      } else {
        sh.u += sh.dir * sh.speed * dt;
        if (sh.u >= 0.96) { sh.u = 0.96; sh.dir = -1; }
        else if (sh.u <= 0.04) { sh.u = 0.04; sh.dir = 1; }
      }

      const sample = samplePolyline(sh.route, sh.u);
      const moveDx = sample.dx * (sh.closed ? 1 : sh.dir);
      const moveDy = sample.dy * (sh.closed ? 1 : sh.dir);
      const heave = Math.sin(t * 3.1 + sh.phase) * 1.6;
      const rock = Math.sin(t * 2.4 + sh.phase) * 0.055;

      sh.sprite.position.set(sample.x, sample.y + heave);
      sh.sprite.scale.set(moveDx < 0 ? -sh.baseScale : sh.baseScale, sh.baseScale);
      sh.sprite.rotation = rock;
      sh.sprite.zIndex = Math.round(sample.y);

      // Trailing sea-foam / cyan propulsion wake behind ship
      const wakeCol = isOcean ? 0x67e8f9 : 0xe0f2fe;
      m.shadowGfx.lineStyle(1.4, wakeCol, 0.45);
      const backX = sample.x - moveDx * 11;
      const backY = sample.y - moveDy * 11 + 3;
      const perpX = -moveDy;
      const perpY = moveDx;
      m.shadowGfx.moveTo(sample.x - moveDx * 3, sample.y + 3);
      m.shadowGfx.lineTo(backX + perpX * 4.5, backY + perpY * 4.5);
      m.shadowGfx.moveTo(sample.x - moveDx * 3, sample.y + 3);
      m.shadowGfx.lineTo(backX - perpX * 4.5, backY - perpY * 4.5);
      m.shadowGfx.lineStyle(0);
    }

    // 5. Ambient Birds / Bioluminescent Reef Jellies
    for (let i = 0; i < m.ambientActors.length; i++) {
      const amb = m.ambientActors[i];
      const ang = t * amb.speed + amb.phase;
      const nx = amb.cx + Math.cos(ang) * amb.rx;
      const ny = amb.cy + Math.sin(ang * 1.3) * amb.ry;
      const vx = -Math.sin(ang) * amb.rx;
      amb.sprite.position.set(nx, ny);
      amb.sprite.scale.set(vx < 0 ? -amb.baseScale : amb.baseScale, amb.baseScale);
      amb.sprite.zIndex = Math.round(ny + 100);
    }
  }

  // =========================================================================
  // 5. Strict Point-in-Polygon Hit-Testing (4 Nations + 1 Ocean ONLY!)
  // =========================================================================
  function hitTestContinent(m, wx, wy, state, profile) {
    if (!m || !m.regions) return null;
    const reveal = m.lastReveal || computeRevealState(state, profile);
    const nations = m.regions.nations || [];

    // 1. Check generous hit circle around revealed capital/port markers inside the 4 nations
    for (let i = 0; i < nations.length; i++) {
      const n = nations[i];
      const rev = isRegionRevealed(n.id, reveal);
      if (rev && Array.isArray(n.capital)) {
        if (Math.hypot(wx - n.capital[0], wy - n.capital[1]) <= 26) {
          return {
            id: n.id,
            kind: 'nation',
            nation: n,
            neighborId: NATION_TO_NEIGHBOR_ID[n.id] || null,
            revealed: true
          };
        }
      }
      if (rev && reveal.showPorts && Array.isArray(n.port)) {
        if (Math.hypot(wx - n.port[0], wy - n.port[1]) <= 18) {
          return {
            id: n.id,
            kind: 'nation',
            nation: n,
            neighborId: NATION_TO_NEIGHBOR_ID[n.id] || null,
            revealed: true
          };
        }
      }
    }

    // 2. Exact point-in-polygon check against the 4 nations
    for (let i = 0; i < nations.length; i++) {
      const n = nations[i];
      if (pointInPoly(wx, wy, n.poly)) {
        return {
          id: n.id,
          kind: 'nation',
          nation: n,
          neighborId: NATION_TO_NEIGHBOR_ID[n.id] || null,
          revealed: isRegionRevealed(n.id, reveal)
        };
      }
    }

    // 3. Exact point-in-polygon check against independent Ocean scene
    const oc = m.regions.ocean;
    if (oc && Array.isArray(oc.poly) && pointInPoly(wx, wy, oc.poly)) {
      return {
        id: 'ocean',
        kind: 'ocean',
        ocean: oc,
        neighborId: null,
        revealed: !!reveal.ocean
      };
    }

    // 4. Neutral outer mountains, northern peaks & margins: strictly non-interactive!
    return null;
  }

  function bindBaseMapTexture(core, m, isOcean) {
    const PIXI = (core && core.PIXI) || window.PIXI;
    const key = isOcean ? 'world_continent_ocean' : 'world_continent_land';
    m.targetMapKey = key;
    if (m.boundMapKey === key) return;

    function fitMapTex(tex) {
      if (PIXI && PIXI.SCALE_MODES && tex.baseTexture) {
        tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
      }
      const tw = (tex.orig && tex.orig.width) || tex.width || WORLD_W;
      const th = (tex.orig && tex.orig.height) || tex.height || WORLD_H;
      m.mapSprite.texture = tex;
      m.mapSprite.scale.set(WORLD_W / Math.max(1, tw), WORLD_H / Math.max(1, th));
      m.mapSprite.width = WORLD_W;
      m.mapSprite.height = WORLD_H;
      m.mapSprite.visible = true;
      m.boundMapKey = key;
    }

    const tex = core.assets.getTexture(key);
    if (tex && tex.baseTexture && tex.baseTexture.valid) {
      fitMapTex(tex);
      return;
    }

    core.assets.loadTexture(key).then(function (loadedTex) {
      if (!mounted || mounted !== m) return;
      if (m.targetMapKey !== key) return;
      if (loadedTex && loadedTex.baseTexture && loadedTex.baseTexture.valid) {
        fitMapTex(loadedTex);
      }
    });
  }

  function applyFullStateRebuild(core, m, state, profile, reveal) {
    m.lastReveal = reveal;
    m.lastVisualSig = reveal.visualSig;

    if (m.isOcean !== reveal.isOcean) {
      m.isOcean = reveal.isOcean;
      drawFallbackMapBackdrop(m.mapFallbackGfx, m.isOcean);
      m.boundMapKey = null;
      bindBaseMapTexture(core, m, m.isOcean);
      if (m.waterFilter) {
        m.waterFilter.setOcean(m.isOcean);
        m.waterFilter.setStrength(m.isOcean ? 0.38 : 0.45);
      }
      if (m.seasonFilter) m.seasonFilter.setOcean(m.isOcean);
      if (m.fogFilter) m.fogFilter.setOcean(m.isOcean);
    }

    if (!m.regions) return;

    updateFogMask(m, reveal);
    rebuildTerritoryAndRoutes(m, state, profile, reveal);
    rebuildWorldPropsAndActors(core, m, state, profile, reveal);
    rebuildMapPlates(core, m, state, profile, reveal);
    syncPlatesToScreen(core, m);
  }

  // =========================================================================
  // 6. Standard Layer Interface Contract (window.STARFIRE_WORLD_LAYERS.continent)
  // =========================================================================
  const continentLayer = {
    id: 'continent',
    worldW: WORLD_W,
    worldH: WORLD_H,
    pannable: true,

    mount: function mount(core, container, subId, state, profile) {
      this.unmount(core);

      const PIXI = core.PIXI || window.PIXI;
      const reveal = computeRevealState(state, profile);
      const isOcean = reveal.isOcean;
      const isEarlyFogged = !reveal.anyExternalRevealed && reveal.era <= 1;

      // Focus warmly on the player's kingdom + cloud fog frontier on Day 1,
      // or frame the full 4-nation continent + ocean cleanly once expanded!
      core.camera.configure({
        worldW: WORLD_W,
        worldH: WORLD_H,
        pannable: true,
        minZoom: 0.50,
        maxZoom: 1.85,
        startX: isEarlyFogged ? 460 : 635,
        startY: isEarlyFogged ? 430 : 375,
        startZoom: isEarlyFogged ? 0.72 : 0.55
      });

      const viewRect = new PIXI.Rectangle(0, 0, core.VIEW_W || 640, core.VIEW_H || 360);

      const root = new PIXI.Container();
      root.name = 'layer1_continent_root';

      // World content container receives SeasonLightFilter + BayerCloudFogFilter
      const worldContentLayer = new PIXI.Container();
      worldContentLayer.name = 'continent_world_content';
      root.addChild(worldContentLayer);

      // 1. Base Map Layer (opaque backing + 1280x720 CK3 map sprite with PixelWaterFilter)
      const mapLayer = new PIXI.Container();
      mapLayer.name = 'continent_map_layer';
      const mapFallbackGfx = new PIXI.Graphics();
      drawFallbackMapBackdrop(mapFallbackGfx, isOcean);
      mapLayer.addChild(mapFallbackGfx);

      const mapSprite = new PIXI.Sprite(PIXI.Texture.EMPTY);
      mapSprite.name = 'continent_base_map';
      mapSprite.width = WORLD_W;
      mapSprite.height = WORLD_H;
      mapSprite.visible = false;
      mapLayer.addChild(mapSprite);
      worldContentLayer.addChild(mapLayer);

      // 2. CK3 Territorial Washes, Borders, Hover Highlights & Trade Routes
      const territoryFillGfx = new PIXI.Graphics();
      territoryFillGfx.name = 'continent_territory_fills';
      worldContentLayer.addChild(territoryFillGfx);

      const borderGfx = new PIXI.Graphics();
      borderGfx.name = 'continent_borders';
      worldContentLayer.addChild(borderGfx);

      const hoverGfx = new PIXI.Graphics();
      hoverGfx.name = 'continent_hover_glow';
      worldContentLayer.addChild(hoverGfx);

      const routeGfx = new PIXI.Graphics();
      routeGfx.name = 'continent_routes';
      worldContentLayer.addChild(routeGfx);

      // 3. Soft Shadows, Wakes, Ripples & Smoke
      const shadowGfx = new PIXI.Graphics();
      shadowGfx.name = 'continent_shadows_fx';
      worldContentLayer.addChild(shadowGfx);

      // 4. Y-Sorted AoE2 Miniature Cities, Ports, Heraldic Banners & Crown
      const propsLayer = new PIXI.Container();
      propsLayer.name = 'continent_props';
      propsLayer.sortableChildren = true;
      worldContentLayer.addChild(propsLayer);

      // 5. Animated Caravans, Sailing Fleets & Ambient Wildlife
      const actorsLayer = new PIXI.Container();
      actorsLayer.name = 'continent_actors';
      actorsLayer.sortableChildren = true;
      worldContentLayer.addChild(actorsLayer);

      // 6. Canvas-only Fog Fallback Overlay (invisible in WebGL)
      const fogFallbackGfx = new PIXI.Graphics();
      fogFallbackGfx.name = 'continent_fog_fallback';
      worldContentLayer.addChild(fogFallbackGfx);

      // 7. Above-Cloud Hover Shimmer for fogged regions
      const cloudHoverGfx = new PIXI.Graphics();
      cloudHoverGfx.name = 'continent_cloud_hover';
      root.addChild(cloudHoverGfx);

      // 8. Crisp 1:1 Screen-Space Map Title Plates (mounted in screenHudContainer, cleaned up on unmount)
      const screenLabelsLayer = new PIXI.Container();
      screenLabelsLayer.name = 'continent_screen_labels';
      screenLabelsLayer.zIndex = 120;
      if (core.screenHudContainer) {
        core.screenHudContainer.addChild(screenLabelsLayer);
      }

      // Dynamic 128x72 GPU Fog-of-War Mask
      const fogMask = core.createFogMask(128, 72);
      fogMask.clear(0);
      fogMask.upload();

      // WebGL Shaders: PixelWaterFilter + SeasonLightFilter + BayerCloudFogFilter
      const shaders = window.STARFIRE_WORLD_SHADERS;
      let waterFilter = null;
      let seasonFilter = null;
      let fogFilter = null;

      if (core.isWebGL && shaders) {
        if (typeof shaders.createPixelWaterFilter === 'function') {
          waterFilter = shaders.createPixelWaterFilter({
            renderer: core.renderer,
            pixelSize: 1.0,
            isOcean: isOcean,
            strength: isOcean ? 0.38 : 0.45,
            autoMask: true
          });
          if (waterFilter) {
            mapSprite.filterArea = viewRect;
            mapSprite.filters = [waterFilter];
          }
        }

        const contentFilters = [];
        if (typeof shaders.createSeasonLightFilter === 'function') {
          seasonFilter = shaders.createSeasonLightFilter({
            renderer: core.renderer,
            season: getSeasonProgress(state),
            warmBoost: 0.08,
            isOcean: isOcean,
            vignette: 0.14
          });
          if (seasonFilter) contentFilters.push(seasonFilter);
        }

        if (typeof shaders.createBayerCloudFogFilter === 'function') {
          fogFilter = shaders.createBayerCloudFogFilter(fogMask.texture, {
            renderer: core.renderer,
            isOcean: isOcean,
            opacity: 1.0,
            pixelSize: 1.0,
            wind: isOcean ? [0.014, 0.005] : [0.018, 0.006]
          });
          if (fogFilter) {
            fogFilter.syncCamera(core.camera);
            contentFilters.push(fogFilter);
          }
        }

        if (contentFilters.length > 0) {
          worldContentLayer.filterArea = viewRect;
          worldContentLayer.filters = contentFilters;
        }
      }

      container.addChild(root);

      const m = {
        core: core,
        container: container,
        root: root,
        worldContentLayer: worldContentLayer,
        mapLayer: mapLayer,
        mapFallbackGfx: mapFallbackGfx,
        mapSprite: mapSprite,
        territoryFillGfx: territoryFillGfx,
        borderGfx: borderGfx,
        hoverGfx: hoverGfx,
        routeGfx: routeGfx,
        shadowGfx: shadowGfx,
        propsLayer: propsLayer,
        actorsLayer: actorsLayer,
        fogFallbackGfx: fogFallbackGfx,
        cloudHoverGfx: cloudHoverGfx,
        screenLabelsLayer: screenLabelsLayer,
        fogMask: fogMask,
        waterFilter: waterFilter,
        seasonFilter: seasonFilter,
        fogFilter: fogFilter,
        isOcean: isOcean,
        targetMapKey: null,
        boundMapKey: null,
        regions: null,
        normPolys: {},
        smoothPolys: {},
        lastReveal: reveal,
        lastFogSig: null,
        lastVisualSig: null,
        lastState: state,
        lastProfile: profile,
        hoverRegionId: null,
        hoverRevealed: false,
        domHoverRegionId: null,
        badgesVisible: true,
        domPlateCount: 0,
        cityProps: [],
        portProps: [],
        bannerProps: [],
        caravans: [],
        ships: [],
        ambientActors: [],
        imperialCrest: null,
        pendingSprites: [],
        plates: [],
        time: 0,
        eraWaveTimer: 0
      };
      mounted = m;

      bindBaseMapTexture(core, m, isOcean);

      // Load regions polygon geometry asynchronously (cached by core.assets.loadJson)
      core.assets.loadJson(REGIONS_URL).then(function (data) {
        if (!mounted || mounted !== m) return;
        if (!data || !Array.isArray(data.nations)) return;
        m.regions = data;
        m.normPolys = {};
        m.smoothPolys = {};
        const latestReveal = computeRevealState(m.lastState, m.lastProfile);
        applyFullStateRebuild(core, m, m.lastState, m.lastProfile, latestReveal);
        drawAnimatedOverlays(m, m.lastState, m.lastProfile, latestReveal, m.time);
        drawCanvasFogFallback(m, latestReveal, m.time);
      });

      // Ensure atlas props bind immediately once boot completes
      if (core.assets && typeof core.assets.waitAtlases === 'function') {
        core.assets.waitAtlases().then(function () {
          if (!mounted || mounted !== m) return;
          if (m.regions) {
            const latestReveal = computeRevealState(m.lastState, m.lastProfile);
            rebuildWorldPropsAndActors(core, m, m.lastState, m.lastProfile, latestReveal);
          }
        });
      }
    },

    unmount: function unmount(core) {
      if (!mounted) return;
      const m = mounted;
      mounted = null;

      const c = core || m.core;
      if (c && c.overlay && typeof c.overlay.clear === 'function') {
        c.overlay.clear(false);
      }

      if (m.mapSprite) m.mapSprite.filters = null;
      if (m.worldContentLayer) m.worldContentLayer.filters = null;

      if (m.fogMask) {
        try { m.fogMask.destroy(); } catch (_) { /* ignore */ }
      }

      if (m.screenLabelsLayer) {
        if (m.screenLabelsLayer.parent) {
          m.screenLabelsLayer.parent.removeChild(m.screenLabelsLayer);
        }
        try {
          m.screenLabelsLayer.destroy({ children: true, texture: true, baseTexture: true });
        } catch (_) { /* ignore */ }
      }

      if (m.root) {
        if (m.root.parent) m.root.parent.removeChild(m.root);
        try {
          m.root.destroy({ children: true, texture: false, baseTexture: false });
        } catch (_) { /* ignore */ }
      }

      if (c && typeof c.setCursor === 'function') {
        c.setCursor('default');
      }
    },

    update: function update(core, dt, t, state, profile, meta) {
      if (!mounted) return;
      const m = mounted;
      const step = clamp(typeof dt === 'number' && isFinite(dt) ? dt : (1 / 60), 0, 0.1);
      m.time = typeof t === 'number' && isFinite(t) ? t : (m.time + step);
      if (m.eraWaveTimer > 0) m.eraWaveTimer = Math.max(0, m.eraWaveTimer - step);

      if (state) m.lastState = state;
      if (profile) m.lastProfile = profile;
      const activeState = state || m.lastState;
      const activeProfile = profile || m.lastProfile;

      const badgesVisible = meta ? (meta.badgesVisible !== false) : true;
      m.badgesVisible = badgesVisible;

      const reveal = computeRevealState(activeState, activeProfile);
      if (reveal.visualSig !== m.lastVisualSig || (m.regions && m.lastFogSig === null)) {
        applyFullStateRebuild(core, m, activeState, activeProfile, reveal);
      } else {
        m.lastReveal = reveal;
      }

      // Retry base map binding if not yet decoded
      if (!m.boundMapKey) {
        bindBaseMapTexture(core, m, m.isOcean);
      }

      // Sync GPU filters every frame (especially fogFilter.syncCamera so clouds stay world-locked!)
      const seasonProgress = getSeasonProgress(activeState, meta);
      if (m.waterFilter) {
        m.waterFilter.setTime(m.time);
        m.waterFilter.setOcean(m.isOcean);
      }
      if (m.seasonFilter) {
        m.seasonFilter.setTime(m.time);
        m.seasonFilter.setSeason(seasonProgress);
        m.seasonFilter.setOcean(m.isOcean);
      }
      if (m.fogFilter) {
        m.fogFilter.setTime(m.time);
        m.fogFilter.setOcean(m.isOcean);
        m.fogFilter.syncCamera(core.camera);
      }

      drawAnimatedOverlays(m, activeState, activeProfile, reveal, m.time);
      updateLivingActors(core, m, step, m.time, reveal);
      drawCanvasFogFallback(m, reveal, m.time);

      if (!syncDomOverlayPlates(core, m, activeState, activeProfile, reveal, badgesVisible)) {
        if (m.screenLabelsLayer) m.screenLabelsLayer.visible = badgesVisible;
        if (badgesVisible) syncPlatesToScreen(core, m);
      }
    },

    onPointerMove: function onPointerMove(core, wx, wy, sx, sy, state, profile) {
      if (!mounted) return null;
      const m = mounted;
      const activeState = state || m.lastState;
      const activeProfile = profile || m.lastProfile;
      m.domHoverRegionId = null;
      const hit = hitTestContinent(m, wx, wy, activeState, activeProfile);

      if (!hit) {
        m.hoverRegionId = null;
        m.hoverRevealed = false;
        core.setCursor('grab');
        return null;
      }

      m.hoverRegionId = hit.id;
      m.hoverRevealed = !!hit.revealed;
      core.setCursor('pointer');

      const reveal = m.lastReveal || computeRevealState(activeState, activeProfile);
      const isOcean = reveal.isOcean;

      if (!hit.revealed) {
        return {
          id: hit.id,
          kind: 'fogged',
          fogged: true,
          label: '未知迷雾疆域',
          hint: '未知迷雾疆域 · 需研发勘探/航海/青铜外交科技驱散云雾',
          cursor: 'pointer',
          wx: wx,
          wy: wy
        };
      }

      if (hit.id === 'player') {
        const pName = getPlayerNationName(activeState, activeProfile, isOcean);
        return {
          id: 'player',
          kind: 'player',
          label: pName,
          hint: isOcean ? '己方主城 · 点击下潜进入主城海盆全景 ↘' : '己方主城 · 点击穿云进入主城全景 ↘',
          cursor: 'pointer',
          wx: wx,
          wy: wy
        };
      }

      if (hit.kind === 'nation') {
        const info = getNeighborInfo(hit.id, activeState, activeProfile, isOcean, reveal.isUnified);
        return {
          id: hit.id,
          kind: 'neighbor',
          neighborId: info.neighborId,
          label: info.name + '（' + info.statusLabel + '）',
          hint: (info.specialty ? info.specialty + ' · ' : '') + '点击打开政商外交面板',
          cursor: 'pointer',
          wx: wx,
          wy: wy
        };
      }

      // Revealed Ocean scene
      return {
        id: 'ocean',
        kind: 'ocean',
        label: isOcean ? '深渊洋流总道' : '远洋航道',
        hint: isOcean ? '点击进入深海洋流贸易场景 ↘' : '点击进入远洋航道与舰队场景 ↘',
        cursor: 'pointer',
        wx: wx,
        wy: wy
      };
    },

    onPointerClick: function onPointerClick(core, wx, wy, sx, sy, state, profile) {
      if (!mounted) return false;
      const m = mounted;
      const activeState = state || m.lastState;
      const activeProfile = profile || m.lastProfile;
      const hit = hitTestContinent(m, wx, wy, activeState, activeProfile);

      // Strictly ignore neutral mountains, northern snow peaks & outer margins!
      if (!hit) return false;

      return handleRegionClickById(m, core, hit.id, activeState, activeProfile, wx, wy, false);
    },

    onEraTransition: function onEraTransition(core, newEra) {
      if (!mounted) return;
      const m = mounted;
      m.eraWaveTimer = 1.15;
      m.lastFogSig = null;
      m.lastVisualSig = null;

      const isOcean = m.isOcean;
      const cap = (m.regions && m.regions.nations && m.regions.nations[0] && m.regions.nations[0].capital) || [360, 470];
      const title = newEra >= 3
        ? (isOcean ? '⚙ 裂谷海国疆域扩展！' : '⚙ 铁器帝国疆域扩展！')
        : (isOcean ? '🌊 迷雾消散 · 探索深海诸邦！' : '☀ 云雾消散 · 探索列邦大陆！');

      core.spawnClickBurst(cap[0], cap[1], isOcean ? 0x22d3ee : 0xfbbf24, 22, true);
      core.spawnFloatingHint(title, cap[0], cap[1] - 32, isOcean ? '#a5f3fc' : '#fef08a', true);

      // Smoothly pull out camera when entering Era 2+ so newly revealed nations & ocean enter full view
      if (newEra >= 2 && core.camera && core.camera.targetZoom > 0.62) {
        core.camera.focusOn(635, 375, 0.55, false);
      }
    },

    getDebugInfo: function getDebugInfo() {
      if (!mounted) return { mounted: false, id: 'continent' };
      const m = mounted;
      const r = m.lastReveal || {};
      return {
        mounted: true,
        id: 'continent',
        worldW: WORLD_W,
        worldH: WORLD_H,
        pannable: true,
        isOcean: m.isOcean,
        era: r.era || 1,
        isUnified: !!r.isUnified,
        regionsLoaded: !!m.regions,
        boundMapKey: m.boundMapKey,
        revealed: {
          player: !!r.player,
          neighbor_0: !!r.neighbor_0,
          neighbor_1: !!r.neighbor_1,
          neighbor_2: !!r.neighbor_2,
          ocean: !!r.ocean
        },
        hoverRegionId: m.hoverRegionId,
        hoverRevealed: m.hoverRevealed,
        cityProps: m.cityProps.length,
        portProps: m.portProps.length,
        bannerProps: m.bannerProps.length,
        caravans: m.caravans.length,
        ships: m.ships.length,
        plates: m.domPlateCount || m.plates.length,
        badgesVisible: m.badgesVisible,
        pendingSprites: m.pendingSprites.length,
        hasWaterFilter: !!m.waterFilter,
        hasSeasonFilter: !!m.seasonFilter,
        hasFogFilter: !!m.fogFilter,
        fogMask: m.fogMask ? m.fogMask.getStats() : null
      };
    }
  };

  window.STARFIRE_WORLD_LAYERS.continent = continentLayer;
})();
