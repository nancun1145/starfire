// Starfire · Layer 2: 1280x720 Option-A Age of Empires II: DE Sunlit Capital & Organic Wilderness
// Registers window.STARFIRE_WORLD_LAYERS.capital
// Ground-up remake using 1:1 pixel-locked wild<->paved sculpted terrains + 78 Option-A no-outline AoE2 sprites.
// Strict Dual-Track Purity: 100% Sunlit Land River Valley vs 100% Bioluminescent Ocean Reef Basin.
(function () {
  'use strict';

  window.STARFIRE_WORLD_LAYERS = window.STARFIRE_WORLD_LAYERS || {};

  const WORLD_W = 1280;
  const WORLD_H = 720;

  // =========================================================================
  // 1. Inline Fallback Anchors (1:1 exact copy of assets/maps/capital_layout_anchors.json)
  // =========================================================================
  const DEFAULT_ANCHORS = {
    width: 1280,
    height: 720,
    land: {
      center: [560, 430],
      waterfall: [1015, 250],
      bridge: [985, 330],
      riverSpline: [
        [890, 0], [965, 50], [1070, 100], [1100, 150], [1050, 200],
        [1015, 250], [975, 315], [1005, 385], [1050, 450], [990, 515],
        [915, 580], [855, 650], [795, 720]
      ],
      riverAvoidRects: [
        { x: 835, y: 0, w: 205, h: 85 },
        { x: 975, y: 75, w: 180, h: 130 },
        { x: 845, y: 195, w: 365, h: 145 },
        { x: 890, y: 330, w: 265, h: 140 },
        { x: 870, y: 465, w: 255, h: 110 },
        { x: 805, y: 575, w: 175, h: 70 },
        { x: 730, y: 645, w: 185, h: 75 },
        { x: 1140, y: 325, w: 140, h: 395 }
      ],
      districts: {
        center: { x: 560, y: 430, r: 125 },
        industry: { x: 245, y: 235, r: 120 },
        farm: { x: 265, y: 540, r: 165 },
        quarry: { x: 745, y: 295, r: 80 },
        river: { x: 745, y: 530, r: 100 },
        academy: { x: 650, y: 85, r: 115 }
      },
      farmZone: { cx: 270, cy: 545, rx: 245, ry: 155 },
      acropolis: {
        cx: 650,
        cy: 85,
        wonders: [[552, 78], [638, 66], [720, 82]]
      },
      wallRidge: [
        [40, 295], [145, 220], [270, 155], [410, 95],
        [510, 22], [775, 25], [855, 115], [870, 210]
      ],
      harborQuay: [845, 555]
    },
    ocean: {
      center: [430, 415],
      waterfall: [1010, 255],
      bridge: [975, 385],
      riverSpline: [
        [890, 0], [965, 50], [1075, 100], [1100, 155], [1045, 205],
        [1010, 255], [965, 325], [975, 425], [1025, 480], [965, 540],
        [890, 610], [840, 670], [800, 720]
      ],
      riverAvoidRects: [
        { x: 835, y: 0, w: 210, h: 85 },
        { x: 975, y: 75, w: 180, h: 130 },
        { x: 845, y: 195, w: 370, h: 155 },
        { x: 820, y: 345, w: 345, h: 125 },
        { x: 865, y: 470, w: 240, h: 100 },
        { x: 815, y: 570, w: 170, h: 80 },
        { x: 740, y: 650, w: 160, h: 70 },
        { x: 1135, y: 340, w: 145, h: 380 }
      ],
      districts: {
        center: { x: 430, y: 415, r: 120 },
        industry: { x: 225, y: 235, r: 115 },
        farm: { x: 385, y: 545, r: 155 },
        quarry: { x: 700, y: 300, r: 90 },
        river: { x: 675, y: 500, r: 95 },
        academy: { x: 650, y: 85, r: 115 }
      },
      farmZone: { cx: 385, cy: 545, rx: 220, ry: 110 },
      acropolis: {
        cx: 650,
        cy: 85,
        wonders: [[556, 84], [648, 72], [718, 84]]
      },
      wallRidge: [
        [45, 290], [155, 215], [285, 150], [415, 95],
        [510, 22], [775, 25], [855, 115], [870, 210]
      ],
      harborQuay: [795, 585]
    }
  };

  // Sculpted road & promenade polylines matching capital_land_paved.webp & capital_ocean_paved.webp
  const TRACK_ROADS = {
    land: {
      nw: [[540, 405], [450, 360], [360, 315], [265, 265], [160, 224], [60, 202], [12, 195]],
      bridge: [[625, 424], [730, 412], [838, 372], [936, 338], [1032, 305], [1118, 280]],
      harbor: [[620, 444], [706, 474], [786, 520], [835, 550]],
      acropolis: [[584, 386], [592, 332], [636, 278], [696, 232], [736, 174], [712, 122]],
      farm: [[482, 456], [406, 502], [312, 542], [218, 594], [134, 650]]
    },
    ocean: {
      nw: [[396, 382], [326, 326], [260, 268], [212, 218], [194, 178]],
      bridge: [[516, 424], [636, 446], [750, 420], [848, 392], [975, 380], [1110, 386]],
      harbor: [[568, 446], [646, 504], [728, 556], [788, 584]],
      acropolis: [[490, 344], [516, 286], [542, 222], [568, 152], [590, 118]],
      farm: [[358, 454], [288, 504], [212, 560], [140, 626]]
    }
  };

  // Subtle low-profile micro-tag anchor offsets (tucked neatly at quiet ground aprons, never covering roofs!)
  const BANNER_POS = {
    land: {
      center: [558, 456],
      industry: [248, 346],
      farm: [264, 668],
      quarry: [766, 348],
      river: [818, 592],
      academy: [650, 126]
    },
    ocean: {
      center: [430, 444],
      industry: [212, 346],
      farm: [376, 668],
      quarry: [718, 352],
      river: [754, 622],
      academy: [650, 124]
    }
  };

  // =========================================================================
  // 2. Deterministic Math & Geometry Utilities
  // =========================================================================
  function clamp(v, min, max) {
    return v < min ? min : (v > max ? max : v);
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function smoothstep(e0, e1, x) {
    if (e1 === e0) return x < e0 ? 0 : 1;
    const t = clamp((x - e0) / (e1 - e0), 0, 1);
    return t * t * (3 - 2 * t);
  }

  function mulberry32(seed) {
    let a = seed >>> 0;
    return function () {
      a |= 0;
      a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function hash2i(ix, iy) {
    let h = Math.imul(ix, 374761393) + Math.imul(iy, 668265263);
    h = Math.imul(h ^ (h >>> 13), 1274126177);
    return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
  }

  function vnoise2(x, y) {
    const ix = Math.floor(x);
    const iy = Math.floor(y);
    const fx = x - ix;
    const fy = y - iy;
    const ux = fx * fx * (3 - 2 * fx);
    const uy = fy * fy * (3 - 2 * fy);
    const a = hash2i(ix, iy);
    const b = hash2i(ix + 1, iy);
    const c = hash2i(ix, iy + 1);
    const d = hash2i(ix + 1, iy + 1);
    return lerp(lerp(a, b, ux), lerp(c, d, ux), uy);
  }

  function fbm2(x, y) {
    return vnoise2(x, y) * 0.60 + vnoise2(x * 2.07 + 13.7, y * 2.07 + 7.3) * 0.28 + vnoise2(x * 4.19 + 5.1, y * 4.19 + 19.4) * 0.12;
  }

  function distToSegment(px, py, ax, ay, bx, by) {
    const vx = bx - ax;
    const vy = by - ay;
    const wx = px - ax;
    const wy = py - ay;
    const len2 = vx * vx + vy * vy;
    const t = len2 > 1e-6 ? clamp((wx * vx + wy * vy) / len2, 0, 1) : 0;
    return Math.hypot(px - (ax + t * vx), py - (ay + t * vy));
  }

  function distToPolyline(px, py, pts) {
    let best = Infinity;
    for (let i = 0; i < pts.length - 1; i++) {
      const d = distToSegment(px, py, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]);
      if (d < best) best = d;
    }
    return best;
  }

  function samplePolyline(pts, u) {
    if (!pts || pts.length === 0) return { x: 560, y: 430, dx: 1, dy: 0 };
    if (pts.length === 1) return { x: pts[0][0], y: pts[0][1], dx: 1, dy: 0 };
    const segF = clamp(u, 0, 1) * (pts.length - 1);
    const i0 = Math.floor(segF);
    const i1 = Math.min(pts.length - 1, i0 + 1);
    const f = segF - i0;
    const a = pts[i0];
    const b = pts[i1];
    return {
      x: lerp(a[0], b[0], f),
      y: lerp(a[1], b[1], f),
      dx: b[0] - a[0],
      dy: b[1] - a[1]
    };
  }

  function isInRiverAvoid(x, y, anc, pad) {
    const p = pad || 0;
    const rects = anc.riverAvoidRects || [];
    for (let i = 0; i < rects.length; i++) {
      const r = rects[i];
      if (x >= r.x - p && x <= r.x + r.w + p && y >= r.y - p && y <= r.y + r.h + p) {
        return true;
      }
    }
    if (anc.riverSpline && distToPolyline(x, y, anc.riverSpline) < 38 + p) {
      return true;
    }
    if (anc.waterfall && Math.hypot(x - anc.waterfall[0], y - anc.waterfall[1]) < 72 + p) {
      return true;
    }
    if (anc.bridge && Math.hypot((x - anc.bridge[0]) * 0.72, y - anc.bridge[1]) < 62 + p) {
      return true;
    }
    return false;
  }

  function isOnAcropolisPlatform(x, y) {
    return y < 140 && x > 440 && x < 820;
  }

  function isOnPavedPlaza(x, y, isOcean, isDayOne) {
    if (isDayOne) return false;
    if (isOcean) {
      const dx = (x - 428) / 122;
      const dy = (y - 412) / 64;
      return (dx * dx + dy * dy) < 1.0;
    }
    const dx = (x - 552) / 108;
    const dy = (y - 434) / 56;
    return (dx * dx + dy * dy) < 1.0;
  }

  function isOnStoneQuayOrStairs(x, y, isOcean) {
    if (isOcean) {
      if (x >= 448 && x <= 600 && y >= 130 && y <= 338 && distToSegment(x, y, 566, 138, 474, 328) < 42) return true;
      if (x >= 675 && x <= 888 && y >= 512 && y <= 672) return true;
      if (x >= 805 && x <= 1135 && y >= 340 && y <= 445) return true;
      return false;
    }
    if (x >= 680 && x <= 775 && y >= 112 && y <= 202) return true;
    if (x >= 630 && x <= 735 && y >= 192 && y <= 276) return true;
    if (x >= 555 && x <= 630 && y >= 314 && y <= 400) return true;
    if (distToSegment(x, y, 650, 266, 594, 318) < 22) return true;
    if (x >= 746 && x <= 930 && y >= 486 && y <= 645) return true;
    if (x >= 820 && x <= 1140 && y >= 265 && y <= 405) return true;
    return false;
  }

  function isInHardBuildingExclusion(x, y, isOcean) {
    if (isOcean) {
      if (x >= 440 && x <= 760 && y >= 130 && y <= 225) return true;
      if (x >= 760 && x <= 855 && y >= 125 && y <= 215) return true;
      if (x >= 455 && x <= 595 && y >= 136 && y <= 332 && distToSegment(x, y, 566, 138, 474, 328) < 38) return true;
      if (distToPolyline(x, y, [[530, 425], [636, 446], [748, 418], [815, 392]]) < 24) return true;
      if (x >= 725 && x <= 845 && y >= 535 && y <= 620) return true;
      return false;
    }
    if (x >= 435 && x <= 695 && y >= 115 && y <= 215) return true;
    if (x >= 765 && x <= 855 && y >= 120 && y <= 210) return true;
    if (x >= 685 && x <= 770 && y >= 115 && y <= 198) return true;
    if (x >= 635 && x <= 730 && y >= 195 && y <= 272) return true;
    if (x >= 560 && x <= 625 && y >= 318 && y <= 395) return true;
    if (distToSegment(x, y, 650, 266, 594, 318) < 22) return true;
    if (distToPolyline(x, y, [[630, 428], [730, 412], [845, 368]]) < 24) return true;
    if (distToPolyline(x, y, [[635, 444], [710, 478], [786, 522]]) < 20) return true;
    if (x >= 805 && x <= 905 && y >= 518 && y <= 576) return true;
    return false;
  }

  // =========================================================================
  // 3. State Detection & Game-Data Helpers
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

  function getHabitatId(state) {
    return (state && state.origin && state.origin.habitat) || 'valley';
  }

  function getSpeciesId(state, isOcean) {
    const sp = state && state.origin && state.origin.speciesId;
    if (sp) return sp;
    return isOcean ? 'octigoran' : 'homo_sapiens';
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
    return 1.35; // Crisp golden sunlit late-spring / summer afternoon default
  }

  function getBuildingCount(state, id) {
    if (!state || !state.buildings) return 0;
    return Math.max(0, Math.floor(state.buildings[id] || 0));
  }

  function getTotalBuildings(state) {
    if (!state || !state.buildings) return 0;
    let sum = 0;
    const keys = Object.keys(state.buildings);
    for (let i = 0; i < keys.length; i++) {
      sum += Math.max(0, Math.floor(state.buildings[keys[i]] || 0));
    }
    return sum;
  }

  function checkZoneUnlocked(zoneId, state) {
    const DATA = window.STARFIRE_CIV_DATA;
    if (DATA && typeof DATA.isZoneUnlocked === 'function') {
      return !!DATA.isZoneUnlocked(zoneId, state);
    }
    if (zoneId === 'center' || zoneId === 'industry') return true;
    const techs = (state && state.techs) || {};
    if (zoneId === 'river') return !!techs.club;
    if (zoneId === 'quarry') return !!techs.bone_tools;
    if (zoneId === 'farm') return !!techs.farming;
    if (zoneId === 'academy') return !!techs.imperial_academy || ((state && state.era) || 1) >= 3;
    return false;
  }

  function getZoneLabel(zoneId, state, profile, isOcean) {
    const DATA = window.STARFIRE_CIV_DATA;
    if (DATA && typeof DATA.getZoneDisplayName === 'function') {
      return DATA.getZoneDisplayName(zoneId, state, profile || { isAquatic: isOcean });
    }
    const fallback = {
      center: isOcean ? '浅礁王庭' : '主城核心',
      industry: isOcean ? '热液工区' : '工坊林区',
      farm: isOcean ? '巨藻梯田' : '麦田风车',
      quarry: isOcean ? '玄武矿崖' : '石崖矿场',
      river: isOcean ? '海沟港湾' : '河桥商港',
      academy: isOcean ? '深海神殿' : '卫城学院'
    };
    return fallback[zoneId] || zoneId;
  }

  function getZoneDescHint(zoneId, state, profile, isOcean) {
    const DATA = window.STARFIRE_CIV_DATA;
    if (DATA && typeof DATA.getZoneHint === 'function') {
      return DATA.getZoneHint(zoneId, state, profile || { isAquatic: isOcean });
    }
    return '';
  }

  function getZoneLockHint(zoneId, profile, isOcean) {
    const DATA = window.STARFIRE_CIV_DATA;
    if (DATA && typeof DATA.getZoneUnlockInfo === 'function') {
      const info = DATA.getZoneUnlockInfo(zoneId, profile || { isAquatic: isOcean });
      if (info && info.techName) return '需研究「' + info.techName + '」解锁';
    }
    return '研究对应科技后解锁';
  }

  // =========================================================================
  // 4. Option-A No-Outline AoE2 Building Slot Layouts (Land & Ocean Dedicated)
  // =========================================================================
  // Every single slot is hand-tuned against capital_land_paved.webp & capital_ocean_paved.webp
  // so roads, stairs, plaza heart, bridge, waterfall, and river stay crystal clear!
  const LAND_SLOTS = {
    // Center Core (strictly on flat grassy urban terraces — ZERO buildings blocking plaza center, bridge/harbor/NW roads, stairs, cliffs, or wheat!)
    housing: [
      { x: 468, y: 350, s: 0.84 },
      { x: 400, y: 314, s: 0.84 },
      { x: 506, y: 292, s: 0.84 },
      { x: 702, y: 380, s: 0.84 },
      { x: 714, y: 446, s: 0.82 },
      { x: 826, y: 468, s: 0.82 },
      { x: 834, y: 424, s: 0.82 },
      { x: 688, y: 544, s: 0.84 },
      { x: 644, y: 582, s: 0.84 },
      { x: 604, y: 656, s: 0.84 },
      { x: 736, y: 522, s: 0.82 },
      { x: 786, y: 492, s: 0.82 },
      { x: 658, y: 656, s: 0.82 },
      { x: 716, y: 648, s: 0.82 }
    ],
    mansion: [
      { x: 468, y: 266, s: 0.84 },
      { x: 432, y: 332, s: 0.84 },
      { x: 668, y: 616, s: 0.84 },
      { x: 722, y: 604, s: 0.84 },
      { x: 562, y: 664, s: 0.82 },
      { x: 748, y: 562, s: 0.82 }
    ],
    market: [
      { x: 504, y: 422, s: 0.82 },
      { x: 574, y: 464, s: 0.82, forceKey: 'aoe_pavilion_tent' }
    ],
    treasury_bank: [
      { x: 750, y: 372, s: 0.82 },
      { x: 694, y: 584, s: 0.80 }
    ],
    culture: [
      { x: 462, y: 306, s: 0.80 },
      { x: 612, y: 616, s: 0.80 }
    ],
    sun_temple: [
      { x: 514, y: 338, s: 0.84 },
      { x: 664, y: 368, s: 0.82 }
    ],
    library_early: [
      { x: 458, y: 344, s: 0.82 },
      { x: 658, y: 374, s: 0.82 }
    ],
    library_era3: [
      { x: 416, y: 256, s: 0.82, forceKey: 'aoe_e2_villa' },
      { x: 516, y: 242, s: 0.80, forceKey: 'aoe_e2_villa' }
    ],

    // SW Farm Slope (strictly on open dirt tracks & grassy margins — ZERO buildings crushing painted golden wheat plots!)
    windmill: [
      { x: 206, y: 386, s: 0.88, windmill: true },
      { x: 316, y: 514, s: 0.88, windmill: true },
      { x: 136, y: 650, s: 0.86, windmill: true },
      { x: 462, y: 594, s: 0.86, windmill: true }
    ],
    farmstead: [
      { x: 256, y: 646, s: 0.78 },
      { x: 512, y: 618, s: 0.78 },
      { x: 382, y: 368, s: 0.78 }
    ],
    granary: [
      { x: 96, y: 408, s: 0.84 },
      { x: 392, y: 584, s: 0.82 },
      { x: 556, y: 626, s: 0.82 }
    ],
    pasture: [
      { x: 122, y: 364, s: 0.82 },
      { x: 56, y: 396, s: 0.80 }
    ],

    // NW Industry Quarter — strictly inside NW wall, clear of NW cobblestone road and Parcel 1 furrows!
    lumber_camp: [
      { x: 96, y: 294, s: 0.84 },
      { x: 136, y: 338, s: 0.80 }
    ],
    workshop: [
      { x: 378, y: 274, s: 0.82 },
      { x: 318, y: 266, s: 0.82 }
    ],
    weaver: [
      { x: 428, y: 294, s: 0.80 },
      { x: 278, y: 246, s: 0.80 }
    ],
    smelter: [
      { x: 244, y: 224, s: 0.86, smoke: true },
      { x: 314, y: 226, s: 0.84, smoke: true },
      { x: 280, y: 204, s: 0.82, smoke: true }
    ],
    glass_foundry: [
      { x: 354, y: 234, s: 0.82, smoke: true },
      { x: 352, y: 282, s: 0.80, smoke: true }
    ],
    steam_boiler: [
      { x: 130, y: 266, s: 0.84, steam: true },
      { x: 168, y: 310, s: 0.82, steam: true }
    ],
    shed: [
      { x: 184, y: 272, s: 0.80 },
      { x: 64, y: 326, s: 0.80 }
    ],

    // NE Quarry Rocky Hillside Terrace (x=675..830, y=220..340) — tucked tightly into rocky limestone cliff terrain, strict NW->SE light (flipX: false!)
    quarry_pit: [
      { x: 780, y: 288, s: 0.90, flipX: false, tint: 0xffffff },
      { x: 722, y: 282, s: 0.85, flipX: false, tint: 0xf3eee4 }
    ],
    metal_mine: [
      { x: 822, y: 224, s: 0.86, flipX: false, tint: 0xe9e4d8 },
      { x: 764, y: 232, s: 0.82, flipX: false, tint: 0xf6f1e8 }
    ],
    coal_mine: [
      { x: 742, y: 332, s: 0.88, flipX: false, tint: 0xebe6db },
      { x: 684, y: 322, s: 0.82, flipX: false, tint: 0xf4efe6 }
    ],

    // SE River Harbor & Bridge Fortress — harbor wharf right AT stone quay waterline, fortress on wide grassy knoll below bridge road!
    harbor_wharf: [
      { x: 828, y: 586, s: 0.92 },
      { x: 774, y: 636, s: 0.84 }
    ],
    fortress: [
      { x: 772, y: 438, s: 0.90 },
      { x: 650, y: 540, s: 0.80, forceKey: 'aoe_pavilion_tent' }
    ],
    hunting_camp: [
      { x: 526, y: 668, s: 0.84 },
      { x: 686, y: 678, s: 0.82 }
    ],

    // Northern Academy & Scholarly Terraces — 100% flat buildable ground (ZERO buildings on Acropolis vertical cliff x=435..695, y=115..215!)
    observatory: [
      { x: 384, y: 204, s: 0.84 },
      { x: 462, y: 232, s: 0.80, forceKey: 'aoe_e2_villa' }
    ],
    printing_hall: [
      { x: 576, y: 242, s: 0.82, forceKey: 'aoe_e2_villa' },
      { x: 546, y: 284, s: 0.80, forceKey: 'aoe_e2_house' }
    ]
  };

  const OCEAN_SLOTS = {
    // Center Core (flanking pearl-basalt plaza — well-spaced foundations, ZERO dome overlaps, ZERO blocking plaza/roads/stairs/cliff/kelp!)
    housing: [
      { x: 226, y: 418, s: 0.80 },
      { x: 204, y: 540, s: 0.80 },
      { x: 784, y: 514, s: 0.80 },
      { x: 528, y: 388, s: 0.78 },
      { x: 596, y: 396, s: 0.80 },
      { x: 324, y: 678, s: 0.80 },
      { x: 256, y: 676, s: 0.80 },
      { x: 810, y: 462, s: 0.80 },
      { x: 524, y: 474, s: 0.80 },
      { x: 166, y: 424, s: 0.80 },
      { x: 610, y: 622, s: 0.80 },
      { x: 300, y: 632, s: 0.80 },
      { x: 530, y: 672, s: 0.80 },
      { x: 592, y: 672, s: 0.80 }
    ],
    mansion: [
      { x: 368, y: 294, s: 0.78 },
      { x: 462, y: 674, s: 0.78 },
      { x: 618, y: 334, s: 0.78 },
      { x: 746, y: 388, s: 0.78 },
      { x: 424, y: 632, s: 0.80 },
      { x: 716, y: 510, s: 0.76 }
    ],
    market: [
      { x: 368, y: 412, s: 0.82 },
      { x: 484, y: 438, s: 0.78 }
    ],
    treasury_bank: [
      { x: 668, y: 392, s: 0.78 },
      { x: 396, y: 486, s: 0.78 }
    ],
    culture: [
      { x: 660, y: 474, s: 0.78 },
      { x: 544, y: 622, s: 0.78 }
    ],
    sun_temple: [
      { x: 292, y: 386, s: 0.80 },
      { x: 548, y: 322, s: 0.78 }
    ],
    library_early: [
      { x: 408, y: 334, s: 0.78 },
      { x: 548, y: 322, s: 0.78 }
    ],
    library_era3: [
      { x: 572, y: 254, s: 0.78, forceKey: 'aoe_o_e2_villa' },
      { x: 636, y: 260, s: 0.76, forceKey: 'aoe_o_e2_villa' }
    ],

    // SW Kelp Furrow Terraces — strictly on clear sandy pathways & clearings (ZERO buildings crushing kelp rows!)
    windmill: [
      { x: 298, y: 562, s: 0.88, windmill: true },
      { x: 466, y: 488, s: 0.88, windmill: true },
      { x: 362, y: 634, s: 0.86, windmill: true },
      { x: 576, y: 578, s: 0.86, windmill: true }
    ],
    farmstead: [
      { x: 234, y: 624, s: 0.78 },
      { x: 484, y: 628, s: 0.78 },
      { x: 184, y: 648, s: 0.78 }
    ],
    granary: [
      { x: 194, y: 476, s: 0.82 },
      { x: 274, y: 464, s: 0.82 },
      { x: 436, y: 574, s: 0.80 }
    ],
    pasture: [
      { x: 128, y: 558, s: 0.80 },
      { x: 146, y: 484, s: 0.80 }
    ],

    // NW Hydrothermal Industry Quarter — strictly inside NW wall, clear of NW road, conduit, and NW kelp strip!
    lumber_camp: [
      { x: 112, y: 296, s: 0.82 },
      { x: 158, y: 306, s: 0.80 }
    ],
    workshop: [
      { x: 274, y: 298, s: 0.82 },
      { x: 148, y: 348, s: 0.80 }
    ],
    weaver: [
      { x: 276, y: 236, s: 0.80 },
      { x: 106, y: 378, s: 0.78 }
    ],
    smelter: [
      { x: 244, y: 222, s: 0.86, smoke: true },
      { x: 312, y: 248, s: 0.84, smoke: true },
      { x: 280, y: 198, s: 0.82, smoke: true }
    ],
    glass_foundry: [
      { x: 350, y: 242, s: 0.82, smoke: true },
      { x: 312, y: 288, s: 0.80, smoke: true }
    ],
    steam_boiler: [
      { x: 130, y: 264, s: 0.84, steam: true },
      { x: 212, y: 288, s: 0.82, steam: true }
    ],
    shed: [
      { x: 174, y: 266, s: 0.80 },
      { x: 76, y: 326, s: 0.80 }
    ],

    // NE Basalt Cliff Quarries — strictly on flat basalt terrace below reef cliff (y >= 238) & strict NW->SE light (flipX: false!)
    quarry_pit: [
      { x: 754, y: 306, s: 0.90, flipX: false, tint: 0xffffff },
      { x: 702, y: 264, s: 0.84, flipX: false, tint: 0xdcf6ff }
    ],
    metal_mine: [
      { x: 804, y: 250, s: 0.86, flipX: false, tint: 0xccebf5 },
      { x: 748, y: 240, s: 0.80, flipX: false, tint: 0xe8f9ff }
    ],
    coal_mine: [
      { x: 712, y: 348, s: 0.86, flipX: false, tint: 0xd6f3fc },
      { x: 680, y: 316, s: 0.80, flipX: false, tint: 0xc8e9f5 }
    ],

    // SE Current Port & Basalt Bridge Guard — port strictly on flat southern pier & west quay landing (ZERO on underwater stairs!)
    harbor_wharf: [
      { x: 752, y: 658, s: 0.86 },
      { x: 696, y: 576, s: 0.84 }
    ],
    fortress: [
      { x: 740, y: 452, s: 0.88 },
      { x: 662, y: 620, s: 0.78, forceKey: 'aoe_o_e1_hall' }
    ],
    hunting_camp: [
      { x: 650, y: 676, s: 0.80 },
      { x: 392, y: 678, s: 0.80 }
    ],

    // Northern Reef Acropolis Scholarly Wings — 100% flat seabed (relocated off steep NW sandy slope onto flat plaza-north terrace!)
    observatory: [
      { x: 408, y: 334, s: 0.78 },
      { x: 202, y: 372, s: 0.76, forceKey: 'aoe_o_e2_villa' }
    ],
    printing_hall: [
      { x: 630, y: 558, s: 0.76, forceKey: 'aoe_o_e2_villa' },
      { x: 340, y: 476, s: 0.78, forceKey: 'aoe_o_e2_house' }
    ]
  };

  // Curated ornamental urban trees & slender cypresses (Land) / bioluminescent coral gardens (Ocean)
  // placed cleanly along grassy margins & sandy lanes (ZERO on stairs, cliffs, roads, or wheat/kelp furrows!)
  const URBAN_ORNAMENTALS = {
    land: [
      { x: 492, y: 368, key: 'aoe_tree_cypress_1', s: 0.82 },
      { x: 540, y: 318, key: 'aoe_tree_cypress_1', s: 0.80 },
      { x: 642, y: 342, key: 'aoe_tree_oak_2', s: 0.78 },
      { x: 544, y: 244, key: 'aoe_tree_autumn_2', s: 0.80 },
      { x: 440, y: 234, key: 'aoe_tree_oak_1', s: 0.78 },
      { x: 362, y: 348, key: 'aoe_tree_autumn_1', s: 0.80 },
      { x: 742, y: 458, key: 'aoe_tree_cypress_1', s: 0.82 },
      { x: 804, y: 478, key: 'aoe_tree_autumn_2', s: 0.78 },
      { x: 586, y: 618, key: 'aoe_tree_oak_2', s: 0.80 },
      { x: 642, y: 618, key: 'aoe_tree_autumn_1', s: 0.80 },
      { x: 246, y: 386, key: 'aoe_tree_cypress_1', s: 0.80 },
      { x: 346, y: 562, key: 'aoe_tree_cypress_1', s: 0.78 },
      { x: 184, y: 654, key: 'aoe_tree_oak_2', s: 0.78 },
      { x: 468, y: 604, key: 'aoe_tree_autumn_2', s: 0.78 },
      { x: 506, y: 102, key: 'aoe_tree_cypress_1', s: 0.80 },
      { x: 782, y: 102, key: 'aoe_tree_cypress_1', s: 0.80 },
      { x: 696, y: 526, key: 'aoe_tree_oak_1', s: 0.78 },
      { x: 488, y: 288, key: 'aoe_tree_oak_1', s: 0.76 },
      { x: 682, y: 356, key: 'aoe_tree_oak_2', s: 0.76 },
      { x: 726, y: 492, key: 'aoe_tree_autumn_2', s: 0.76 }
    ],
    ocean: [
      { x: 398, y: 354, key: 'aoe_o_coral_1', s: 0.78 },
      { x: 536, y: 316, key: 'aoe_o_coral_2', s: 0.78 },
      { x: 378, y: 282, key: 'aoe_o_kelp_2', s: 0.76 },
      { x: 626, y: 284, key: 'aoe_o_kelp_1', s: 0.80 },
      { x: 508, y: 104, key: 'aoe_o_kelp_1', s: 0.78 },
      { x: 782, y: 104, key: 'aoe_o_kelp_1', s: 0.78 },
      { x: 298, y: 410, key: 'aoe_o_coral_2', s: 0.76 },
      { x: 558, y: 464, key: 'aoe_o_coral_1', s: 0.78 },
      { x: 690, y: 468, key: 'aoe_o_kelp_2', s: 0.78 },
      { x: 774, y: 488, key: 'aoe_o_coral_2', s: 0.78 },
      { x: 432, y: 488, key: 'aoe_o_coral_1', s: 0.76 },
      { x: 322, y: 566, key: 'aoe_o_kelp_1', s: 0.76 },
      { x: 502, y: 632, key: 'aoe_o_coral_2', s: 0.76 },
      { x: 218, y: 472, key: 'aoe_o_kelp_2', s: 0.76 },
      { x: 598, y: 604, key: 'aoe_o_coral_1', s: 0.78 },
      { x: 280, y: 274, key: 'aoe_o_coral_1', s: 0.76 },
      { x: 616, y: 368, key: 'aoe_o_kelp_1', s: 0.76 }
    ]
  };

  // Compact ornamental rock, bush, timber & crystal coral accents tucked cleanly beside dense
  // residential, industrial, and quarry clusters (strict flipX: false to preserve uniform NW->SE cast shadows!)
  const CLUSTER_ACCENT_PROPS = {
    land: [
      { x: 294, y: 222, key: 'aoe_bush_rock_1',  s: 0.64, flipX: false, zone: 'industry', tint: 0xf6f1e8 },
      { x: 196, y: 286, key: 'aoe_stump_logs_1', s: 0.68, flipX: false, zone: 'industry', tint: 0xf8f3ea },
      { x: 494, y: 312, key: 'aoe_bush_rock_1',  s: 0.60, flipX: false, zone: 'center',   tint: 0xffffff },
      { x: 638, y: 626, key: 'aoe_bush_rock_1',  s: 0.62, flipX: false, zone: 'center',   tint: 0xf4efe6 },
      { x: 752, y: 282, key: 'aoe_bush_rock_1',  s: 0.70, flipX: false, zone: 'quarry',   tint: 0xeee8dc },
      { x: 778, y: 318, key: 'aoe_bush_rock_1',  s: 0.66, flipX: false, zone: 'quarry',   tint: 0xf3eee4 }
    ],
    ocean: [
      { x: 266, y: 236, key: 'aoe_o_coral_1',   s: 0.46, flipX: false, zone: 'industry', tint: 0xe6f8ff },
      { x: 184, y: 286, key: 'aoe_o_cleared_1', s: 0.72, flipX: false, zone: 'industry', tint: 0xdcf6ff },
      { x: 404, y: 318, key: 'aoe_o_coral_2',   s: 0.44, flipX: false, zone: 'center',   tint: 0xffffff },
      { x: 554, y: 478, key: 'aoe_o_coral_1',   s: 0.44, flipX: false, zone: 'center',   tint: 0xdbf2fb },
      { x: 720, y: 286, key: 'aoe_o_cleared_1', s: 0.76, flipX: false, zone: 'quarry',   tint: 0xdcf6ff },
      { x: 766, y: 274, key: 'aoe_o_coral_2',   s: 0.46, flipX: false, zone: 'quarry',   tint: 0xccebf5 }
    ]
  };

  // Anti-copy-paste deterministic building variation rules:
  // Repeatable residential/craft/mine/granary/smelter slots get ±5% scale jitter, safe ±3..4px staggered spacing,
  // and subtle warm/stone tint diversity. Horizontal flipping is STRICTLY FORBIDDEN so 100% of baked NW->SE shadows align!
  const ORGANIC_VARIATION_BLDS = new Set([
    'housing', 'mansion', 'granary', 'lumber_camp', 'workshop', 'shed',
    'smelter', 'glass_foundry', 'steam_boiler', 'farmstead', 'pasture',
    'weaver', 'hunting_camp', 'quarry_pit', 'metal_mine', 'coal_mine'
  ]);
  const LAND_BLD_TINTS = [0xffffff, 0xf8f3ea, 0xf2ece2, 0xfffbf4, 0xf5efe6];
  const OCEAN_BLD_TINTS = [0xffffff, 0xe6f8ff, 0xdbf2fb, 0xf0fbff, 0xe2f5fc];
  const LAND_MINE_TINTS = [0xffffff, 0xf3eee4, 0xe9e4d8, 0xf6f1e8, 0xebe6db];
  const OCEAN_MINE_TINTS = [0xffffff, 0xdcf6ff, 0xccebf5, 0xe8f9ff, 0xd6f3fc];

  function hashSlotVar(str, idx, salt) {
    let h = (2166136261 ^ Math.imul(idx + 1, 374761393) ^ Math.imul((salt || 0) + 1, 668265263)) >>> 0;
    for (let i = 0; i < str.length; i++) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 16777619) >>> 0;
    }
    h ^= h >>> 13;
    h = Math.imul(h, 1274126177) >>> 0;
    return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
  }

  function resolveActorKey(core, rawKey, isOcean) {
    if (core && core.assets && typeof core.assets.resolveHdActorKey === 'function') {
      return core.assets.resolveHdActorKey(rawKey, isOcean);
    }
    return rawKey;
  }

  function resolveAoe2BuildingSprite(bldId, era, isOcean, slotIdx, forceKey) {
    if (forceKey) return forceKey;
    if (isOcean) {
      switch (bldId) {
        case 'housing':
          if (era <= 1) return 'aoe_o_e1_hut';
          if (era === 2) return (slotIdx % 4 === 3) ? 'aoe_o_e2_villa' : 'aoe_o_e2_house';
          return (slotIdx % 3 === 0) ? 'aoe_o_e3_insula' : 'aoe_o_e2_house';
        case 'mansion':
          if (era <= 1) return 'aoe_o_e1_hall';
          if (era === 2) return 'aoe_o_e2_villa';
          return (slotIdx % 2 === 0) ? 'aoe_o_e3_insula' : 'aoe_o_e2_villa';
        case 'market': return 'aoe_o_e2_market';
        case 'treasury_bank': return era >= 3 ? 'aoe_o_e3_insula' : 'aoe_o_e2_villa';
        case 'culture': return era <= 1 ? 'aoe_o_e1_hall' : 'aoe_o_e2_temple';
        case 'sun_temple': return 'aoe_o_e2_temple';
        case 'library': return era >= 3 ? 'aoe_o_e3_academy' : 'aoe_o_e2_villa';
        case 'farm':
        case 'watermill': return 'aoe_o_e2_turbine';
        case 'farmstead': return era <= 1 ? 'aoe_o_e1_hut' : 'aoe_o_e2_house';
        case 'granary': return 'aoe_o_e1_granary';
        case 'pasture': return 'aoe_o_e1_workshop';
        case 'lumber_camp': return 'aoe_o_e1_workshop';
        case 'shed': return era <= 1 ? 'aoe_o_e1_hall' : 'aoe_o_e1_workshop';
        case 'weaver': return 'aoe_o_e1_hall';
        case 'workshop': return era <= 1 ? 'aoe_o_e1_workshop' : 'aoe_o_e2_house';
        case 'smelter':
          if (era <= 1) return 'aoe_o_e1_workshop';
          return era >= 3 ? 'aoe_o_e3_furnace' : 'aoe_o_e2_foundry';
        case 'glass_foundry': return era >= 3 ? 'aoe_o_e3_furnace' : 'aoe_o_e2_foundry';
        case 'steam_boiler': return 'aoe_o_e3_furnace';
        case 'quarry_pit':
        case 'metal_mine':
        case 'coal_mine': return 'aoe_o_e3_mine';
        case 'harbor_wharf': return 'aoe_o_e2_port';
        case 'fortress': return 'aoe_o_e3_fortress';
        case 'hunting_camp': return 'aoe_o_e1_hut';
        case 'observatory': return 'aoe_o_e3_academy';
        case 'printing_hall': return era >= 3 ? 'aoe_o_e3_academy' : 'aoe_o_e2_villa';
        default: return 'aoe_o_e2_house';
      }
    }

    switch (bldId) {
      case 'housing':
        if (era <= 1) return 'aoe_e1_hut';
        if (era === 2) return (slotIdx % 5 === 4) ? 'aoe_e2_villa' : 'aoe_e2_house';
        return (slotIdx % 3 === 0) ? 'aoe_e3_insula' : 'aoe_e2_house';
      case 'mansion':
        if (era <= 1) return 'aoe_e1_longhouse';
        if (era === 2) return 'aoe_e2_villa';
        return (slotIdx % 2 === 0) ? 'aoe_e3_insula' : 'aoe_e2_villa';
      case 'market': return 'aoe_e2_market';
      case 'treasury_bank': return era >= 3 ? 'aoe_e3_insula' : 'aoe_e2_villa';
      case 'culture': return era <= 1 ? 'aoe_pavilion_tent' : 'aoe_e2_temple';
      case 'sun_temple': return 'aoe_e2_temple';
      case 'library': return era >= 3 ? 'aoe_e3_academy' : 'aoe_e2_villa';
      case 'farm':
      case 'watermill': return 'aoe_e2_windmill';
      case 'farmstead': return era <= 1 ? 'aoe_e1_hut' : 'aoe_e2_house';
      case 'granary': return 'aoe_e1_granary';
      case 'pasture': return 'aoe_e1_workshop';
      case 'lumber_camp': return 'aoe_e1_workshop';
      case 'shed': return era <= 1 ? 'aoe_e1_longhouse' : 'aoe_e1_workshop';
      case 'weaver': return (slotIdx % 2 === 0) ? 'aoe_pavilion_tent' : 'aoe_e1_longhouse';
      case 'workshop': return era <= 1 ? 'aoe_e1_workshop' : 'aoe_e2_house';
      case 'smelter':
        if (era <= 1) return 'aoe_e1_kiln';
        return era >= 3 ? 'aoe_e3_furnace' : 'aoe_e2_foundry';
      case 'glass_foundry': return era <= 1 ? 'aoe_e1_kiln' : 'aoe_e2_foundry';
      case 'steam_boiler': return 'aoe_e3_furnace';
      case 'quarry_pit':
      case 'metal_mine':
      case 'coal_mine': return 'aoe_e3_mine';
      case 'harbor_wharf': return 'aoe_e2_harbor';
      case 'fortress': return 'aoe_e3_fortress';
      case 'hunting_camp': return era <= 1 ? 'aoe_e1_hut' : 'aoe_pavilion_tent';
      case 'observatory': return 'aoe_e3_academy';
      case 'printing_hall': return era >= 3 ? 'aoe_e3_academy' : 'aoe_e2_villa';
      default: return 'aoe_e2_house';
    }
  }

  // =========================================================================
  // 5. Dense Overlapping AoE2 Primeval Woodland Generator (Land & Ocean!)
  // =========================================================================
  const wildernessCache = { land: null, ocean: null };

  function generateWildernessForTrack(anc, isOcean) {
    const rng = mulberry32(isOcean ? 20261209 : 20261208);
    const items = [];
    const centerX = anc.center[0];
    const centerY = anc.center[1];
    const acX = anc.acropolis.cx;
    const acY = anc.acropolis.cy;

    function isInsideAcropolisTop(x, y) {
      return x > acX - 140 && x < acX + 145 && y > acY - 58 && y < acY + 46;
    }
    function isInsideCampClearing(x, y, rx, ry) {
      // Shift slightly south so tall canopies south of center never cover the Day-1 camp hearth or pioneer!
      const dx = (x - centerX) / rx;
      const dy = (y - (centerY + 14)) / ry;
      return (dx * dx + dy * dy) < 1.0;
    }

    // Spatial hash helper for organic spacing
    function makeGrid(cellSz) {
      const map = new Map();
      return {
        canPlace: function (x, y, rad) {
          const gx = Math.floor(x / cellSz);
          const gy = Math.floor(y / cellSz);
          for (let dy = -2; dy <= 2; dy++) {
            for (let dx = -2; dx <= 2; dx++) {
              const list = map.get((gx + dx) + ',' + (gy + dy));
              if (!list) continue;
              for (let i = 0; i < list.length; i++) {
                if (Math.hypot(x - list[i].x, y - list[i].y) < rad) return false;
              }
            }
          }
          return true;
        },
        add: function (pt) {
          const key = Math.floor(pt.x / cellSz) + ',' + Math.floor(pt.y / cellSz);
          if (!map.has(key)) map.set(key, []);
          map.get(key).push(pt);
        }
      };
    }

    // Tier 1: ~112 Big Overlapping Multi-Tree Groves (124x96 clusters blanket the valley on Day 1!)
    const groveGrid = makeGrid(48);
    let groveCount = 0;
    for (let attempt = 0; attempt < 2600 && groveCount < 112; attempt++) {
      const x = 18 + rng() * (WORLD_W - 36);
      const y = 32 + rng() * (WORLD_H - 42);

      if (isInRiverAvoid(x, y, anc, 14)) continue;
      if (isInsideCampClearing(x, y, 88, 68)) continue;
      if (isInsideAcropolisTop(x, y)) continue;

      // Slightly tighter canopy overlap in deep woodland, natural breathing around cliff face
      const spacing = (x < 340 || y > 470 || x > 1130) ? 48 : 54;
      if (!groveGrid.canPlace(x, y, spacing)) continue;

      const patchN = fbm2(x * 0.0065 + 1.9, y * 0.0072 + 4.3);
      // ~74% lush AoE2 olive/emerald green woodland accented with ~26% warm autumn gold-amber (Panel A balance!)
      const isAutumnGrove = !isOcean && (patchN > 0.68 || rng() < 0.16);
      const spriteKey = isOcean
        ? (rng() < 0.52 ? 'aoe_o_grove_1' : 'aoe_o_grove_2')
        : (isAutumnGrove ? 'aoe_grove_autumn' : 'aoe_grove_green');

      const pt = {
        id: items.length,
        kind: 'grove',
        x: Math.round(x),
        y: Math.round(y),
        spriteKey: spriteKey,
        stumpKey: isOcean ? 'aoe_o_cleared_1' : (rng() < 0.55 ? 'aoe_stump_logs_1' : 'aoe_stump_logs_2'),
        flipX: false,
        scale: 0.80 + rng() * 0.28,
        phase: rng() * Math.PI * 2,
        autumnConvert: (!isOcean && spriteKey === 'aoe_grove_green' && rng() < 0.42)
      };
      groveGrid.add(pt);
      items.push(pt);
      groveCount++;
    }

    // Tier 2: ~145 Individual Sculpted Trees / Kelp & Corals weaving between groves & ridges!
    const treeGrid = makeGrid(28);
    let treeCount = 0;
    for (let attempt = 0; attempt < 2800 && treeCount < 145; attempt++) {
      const x = 14 + rng() * (WORLD_W - 28);
      const y = 26 + rng() * (WORLD_H - 34);

      if (isInRiverAvoid(x, y, anc, 8)) continue;
      if (isInsideCampClearing(x, y, 74, 58)) continue;
      if (isInsideAcropolisTop(x, y)) continue;

      if (!treeGrid.canPlace(x, y, 30)) continue;

      const roll = rng();
      let spriteKey;
      if (isOcean) {
        if (roll < 0.30) spriteKey = 'aoe_o_kelp_1';
        else if (roll < 0.58) spriteKey = 'aoe_o_kelp_2';
        else if (roll < 0.80) spriteKey = 'aoe_o_coral_1';
        else spriteKey = 'aoe_o_coral_2';
      } else {
        if (y < 220 && roll < 0.26) spriteKey = 'aoe_tree_pine_1';
        else if (roll < 0.34) spriteKey = 'aoe_tree_oak_1';
        else if (roll < 0.62) spriteKey = 'aoe_tree_oak_2';
        else if (roll < 0.74) spriteKey = 'aoe_tree_autumn_1';
        else if (roll < 0.84) spriteKey = 'aoe_tree_autumn_2';
        else if (roll < 0.93) spriteKey = 'aoe_tree_cypress_1';
        else spriteKey = 'aoe_tree_pine_1';
      }

      const pt = {
        id: items.length,
        kind: 'tree',
        x: Math.round(x),
        y: Math.round(y),
        spriteKey: spriteKey,
        stumpKey: isOcean ? 'aoe_o_cleared_1' : (rng() < 0.50 ? 'aoe_stump_logs_1' : 'aoe_stump_logs_2'),
        flipX: false,
        scale: 0.76 + rng() * 0.26,
        phase: rng() * Math.PI * 2,
        autumnConvert: (!isOcean && (spriteKey === 'aoe_tree_oak_1' || spriteKey === 'aoe_tree_oak_2') && rng() < 0.45)
      };
      treeGrid.add(pt);
      items.push(pt);
      treeCount++;
    }

    // Tier 3: ~34 Low Bush/Boulder Clusters (Land) & Coral Mounds (Ocean) along slopes & fringes
    let bushCount = 0;
    for (let attempt = 0; attempt < 900 && bushCount < 34; attempt++) {
      const x = 20 + rng() * (WORLD_W - 40);
      const y = 34 + rng() * (WORLD_H - 42);
      if (isInRiverAvoid(x, y, anc, 6)) continue;
      if (isInsideCampClearing(x, y, 56, 40)) continue;
      if (isInsideAcropolisTop(x, y)) continue;
      if (!treeGrid.canPlace(x, y, 22)) continue;

      const pt = {
        id: items.length,
        kind: 'bush',
        x: Math.round(x),
        y: Math.round(y),
        spriteKey: isOcean ? 'aoe_o_coral_2' : 'aoe_bush_rock_1',
        stumpKey: null,
        flipX: false,
        scale: 0.72 + rng() * 0.28,
        phase: rng() * Math.PI * 2,
        autumnConvert: false
      };
      treeGrid.add(pt);
      items.push(pt);
      bushCount++;
    }

    return items;
  }

  function getWildernessProps(anc, isOcean) {
    const key = isOcean ? 'ocean' : 'land';
    if (!wildernessCache[key]) {
      wildernessCache[key] = generateWildernessForTrack(anc, isOcean);
    }
    return wildernessCache[key];
  }

  // =========================================================================
  // 6. City Metrics, Organic Ridge Walls, Aqueduct & Placed Structure Planner
  // =========================================================================
  function computeCityMetrics(state, profile, isOcean, anc) {
    const era = clamp(Math.floor((state && state.era) || 1), 1, 3);
    const pop = Math.max(1, Math.round((state && state.pop) || 1));
    const totalBld = getTotalBuildings(state);
    const b = (state && state.buildings) || {};
    const wonders = (state && state.wonders) || {};

    const bldCenter = (b.housing || 0) + (b.mansion || 0) + (b.market || 0) + (b.treasury_bank || 0) + (b.culture || 0) + (b.sun_temple || 0) + (era < 3 ? (b.library || 0) : 0);
    const bldIndustry = (b.lumber_camp || 0) + (b.workshop || 0) + (b.weaver || 0) + (b.smelter || 0) + (b.glass_foundry || 0) + (b.steam_boiler || 0) + (b.shed || 0);
    const bldFarm = (b.farm || 0) + (b.granary || 0) + (b.pasture || 0) + (b.irrigation || 0) + (b.watermill || 0);
    const bldQuarry = (b.quarry_pit || 0) + (b.metal_mine || 0) + (b.coal_mine || 0);
    const bldRiver = (b.hunting_camp || 0) + (b.fortress || 0) + (b.harbor_wharf || 0);
    const bldAcademy = (b.observatory || 0) + (b.printing_hall || 0) + (era >= 3 ? (b.library || 0) : 0);
    const wonderStages = (wonders.stone || 0) + (wonders.bronze || 0) + (wonders.iron || 0);

    const unlocked = {
      center: true,
      industry: checkZoneUnlocked('industry', state),
      farm: checkZoneUnlocked('farm', state),
      quarry: checkZoneUnlocked('quarry', state),
      river: checkZoneUnlocked('river', state),
      academy: checkZoneUnlocked('academy', state)
    };

    const isDayOne = (era === 1 && totalBld === 0 && wonderStages === 0);

    let wallTier = 0;
    if ((b.fortress || 0) > 0 || (era >= 2 && totalBld >= 10)) {
      wallTier = 1;
    }
    if (era >= 3 && ((b.fortress || 0) >= 2 || totalBld >= 18)) {
      wallTier = 2;
    }

    const hasAqueduct = (b.irrigation || 0) >= 2 || (b.watermill || 0) > 0;
    const acropolisCarved = (era >= 2 || unlocked.academy || wonderStages > 0 || bldAcademy > 0);
    const bridgeRevealed = (!isDayOne && (era >= 2 || (b.harbor_wharf || 0) > 0 || unlocked.river));
    const harborRevealed = (!isDayOne && (era >= 2 || (b.harbor_wharf || 0) > 0 || bldRiver > 0 || unlocked.river));
    const nwRoadRevealed = (!isDayOne && (bldIndustry > 0 || totalBld >= 2 || era >= 2));

    const farmCount = getBuildingCount(state, 'farm');
    const farmRevealRatio = isDayOne
      ? 0
      : (farmCount > 0 ? clamp(0.28 + (farmCount / 8) * 0.72, 0.28, 1.0) : (bldFarm > 0 ? 0.25 : 0));

    let roadTier = 0;
    if (era >= 3 && totalBld >= 12) roadTier = 3;
    else if (era >= 2 || totalBld >= 6) roadTier = 2;
    else if (totalBld >= 1) roadTier = 1;

    const urbanRatio = isDayOne ? 0 : clamp((totalBld * 10 + Math.max(0, pop - 1) * 2.6 + (era - 1) * 75) / 300, 0.12, 1.0);

    // Active cleared ellipses for ring-by-ring forest felling
    const d = anc.districts;
    const clearZones = [
      {
        id: 'center',
        x: d.center.x,
        y: d.center.y,
        rx: isDayOne ? 68 : lerp(108, 224, urbanRatio),
        ry: isDayOne ? 50 : lerp(78, 152, urbanRatio)
      }
    ];
    if (!isDayOne && (bldIndustry > 0 || totalBld >= 5)) {
      const k = clamp((bldIndustry * 24 + (era - 1) * 35) / 140, 0.25, 1.0);
      clearZones.push({ id: 'industry', x: d.industry.x, y: d.industry.y, rx: lerp(78, 146, k), ry: lerp(56, 98, k) });
    }
    if (farmRevealRatio > 0) {
      const fz = anc.farmZone;
      clearZones.push({
        id: 'farm',
        x: lerp(d.center.x - 95, fz.cx, farmRevealRatio),
        y: lerp(d.center.y + 75, fz.cy, farmRevealRatio),
        rx: fz.rx * lerp(0.45, 0.96, farmRevealRatio),
        ry: fz.ry * lerp(0.45, 0.94, farmRevealRatio)
      });
    }
    if (!isDayOne && (bldQuarry > 0 || unlocked.quarry)) {
      const k = clamp((bldQuarry * 28 + (era - 1) * 30) / 120, 0.24, 1.0);
      clearZones.push({ id: 'quarry', x: d.quarry.x, y: d.quarry.y, rx: lerp(62, 108, k), ry: lerp(46, 76, k) });
    }
    if (harborRevealed) {
      const k = clamp((bldRiver * 28 + (era - 1) * 35) / 120, 0.28, 1.0);
      clearZones.push({ id: 'river', x: d.river.x, y: d.river.y, rx: lerp(68, 124, k), ry: lerp(52, 92, k) });
      // Keep the carved stone harbor quay & piers completely clear of overhanging kelp/trees
      clearZones.push({ id: 'quay', x: anc.harborQuay[0] - 12, y: anc.harborQuay[1] + 10, rx: 86, ry: 74 });
    }
    if (acropolisCarved) {
      clearZones.push({ id: 'academy', x: anc.acropolis.cx, y: anc.acropolis.cy + 14, rx: 195, ry: 92 });
    }

    const activeRoads = [];
    if (nwRoadRevealed) activeRoads.push('nw');
    if (bridgeRevealed) activeRoads.push('bridge');
    if (harborRevealed) activeRoads.push('harbor');
    if (acropolisCarved) activeRoads.push('acropolis');
    if (farmRevealRatio > 0) activeRoads.push('farm');

    return {
      era: era,
      pop: pop,
      totalBld: totalBld,
      isDayOne: isDayOne,
      isOcean: isOcean,
      urbanRatio: urbanRatio,
      acropolisCarved: acropolisCarved,
      bridgeRevealed: bridgeRevealed,
      harborRevealed: harborRevealed,
      nwRoadRevealed: nwRoadRevealed,
      farmCount: farmCount,
      farmRevealRatio: farmRevealRatio,
      unlocked: unlocked,
      wallTier: wallTier,
      hasAqueduct: hasAqueduct,
      roadTier: roadTier,
      activeRoads: activeRoads,
      clearZones: clearZones,
      irrigationCount: getBuildingCount(state, 'irrigation'),
      watermillCount: getBuildingCount(state, 'watermill'),
      marketCount: getBuildingCount(state, 'market'),
      harborCount: getBuildingCount(state, 'harbor_wharf'),
      pastureCount: getBuildingCount(state, 'pasture'),
      fortressCount: getBuildingCount(state, 'fortress'),
      wonderStages: wonderStages,
      wonders: {
        stone: Math.max(0, Math.floor(wonders.stone || 0)),
        bronze: Math.max(0, Math.floor(wonders.bronze || 0)),
        iron: Math.max(0, Math.floor(wonders.iron || 0))
      },
      districtCounts: {
        center: bldCenter,
        industry: bldIndustry,
        farm: bldFarm,
        quarry: bldQuarry,
        river: bldRiver,
        academy: bldAcademy + wonderStages
      }
    };
  }

  // Organic Asymmetric AoE2 Hillside Ridge Walls, Dark-Roofed Towers & Grand Gatehouses!
  // Zero cookie-cutter symmetric boxes — hugs natural wallRidge contour & bridgehead just like AoE2:DE!
  function computeWallPieces(metrics, anc) {
    const pieces = [];
    if (metrics.wallTier < 1) return pieces;

    const isOcean = metrics.isOcean;
    const kWallNE = isOcean ? 'aoe_o_wall_ne' : 'aoe_wall_ne';   // '/' slope (dx > 0, dy < 0)
    const kWallNW = isOcean ? 'aoe_o_wall_nw' : 'aoe_wall_nw';   // '\' slope (dx > 0, dy > 0)
    const kGateNE = isOcean ? 'aoe_o_gate_ne' : 'aoe_gate_ne';   // '/' arched gatehouse
    const kGateNW = isOcean ? 'aoe_o_gate_nw' : 'aoe_gate_nw';   // '\' arched gatehouse
    const kTower = isOcean ? 'aoe_o_tower' : 'aoe_tower_stone';  // dark-roofed stone / pearl tower

    // 1. West Hillside Ridge Wall (exact 2:1 '/' isometric rampart climbing from W flank to Acropolis shoulder!)
    // Tight 34/-17 isometric cadence with tucked tower/gate joints (ZERO gaps!)
    const wStartX = isOcean ? 46 : 40;
    const wStartY = isOcean ? 290 : 292;
    const stepX = 34;
    const stepY = -17;
    const westSteps = 13;

    // West terminal watchtower
    pieces.push({ key: kTower, x: wStartX, y: wStartY + 4, kind: 'tower', scale: 0.88 });

    for (let i = 0; i < westSteps; i++) {
      const mx = Math.round(wStartX + (i + 0.5) * stepX);
      const my = Math.round(wStartY + (i + 0.5) * stepY);
      if (i === 3) {
        // Grand West Road Gatehouse straddling the NW cobblestone avenue!
        pieces.push({ key: kGateNE, x: mx, y: my + 4, kind: 'gate', scale: 0.90 });
        continue;
      }
      if (i === 2) {
        // Flush curtain wall joining left tower of West Gatehouse
        pieces.push({ key: kWallNE, x: mx - 3, y: my + 2, kind: 'wall', scale: 0.96 });
        continue;
      }
      if (i === 4) {
        // Flush curtain wall joining right tower of West Gatehouse
        pieces.push({ key: kWallNE, x: mx + 3, y: my - 2, kind: 'wall', scale: 0.96 });
        continue;
      }
      if (i === 6) {
        // Flush curtain wall bridging SW wall and mid-ridge sentry tower with zero gap
        pieces.push({ key: kWallNE, x: mx + 2, y: my - 1, kind: 'wall', scale: 0.98 });
        continue;
      }
      if (i === 7) {
        // Mid-ridge dark-roofed sentry tower
        pieces.push({ key: kTower, x: mx, y: my + 3, kind: 'tower', scale: 0.88 });
        continue;
      }
      if (i === 8) {
        // Flush curtain wall bridging mid-ridge sentry tower and NE wall with zero gap
        pieces.push({ key: kWallNE, x: mx - 2, y: my + 1, kind: 'wall', scale: 0.98 });
        continue;
      }
      pieces.push({ key: kWallNE, x: mx, y: my, kind: 'wall', scale: 0.97 });
    }
    // Acropolis NW Shoulder Bastion Tower — seated flush against terminal wall segment
    const nwEndX = wStartX + westSteps * stepX;
    const nwEndY = wStartY + westSteps * stepY;
    pieces.push({ key: kTower, x: Math.round(nwEndX - 2), y: Math.round(nwEndY) + 2, kind: 'tower', scale: 0.90 });

    // 2. Era-3 Imperial Bridgehead Watchtower (firmly grounded on flat bank, clear of boulders, bridge parapet, and harbor road!)
    if (metrics.wallTier >= 2) {
      if (isOcean) {
        pieces.push({ key: kTower, x: 794, y: 362, kind: 'tower', scale: 0.88 });
      } else {
        pieces.push({ key: kTower, x: 814, y: 348, kind: 'tower', scale: 0.88 });
      }
    }

    return pieces;
  }

  // Elevated Hydrothermal Conduit Arches (Ocean only — Land valley already features a natural river & waterfall,
  // avoiding cluttered aqueduct segments squeezed between NW blast furnaces and the ridge wall!)
  function computeAqueductPieces(metrics) {
    const pieces = [];
    if (!metrics.hasAqueduct) return pieces;
    if (!metrics.isOcean) return pieces;

    const key = 'aoe_o_conduit';
    const segCount = 3;
    // '\' descending hydrothermal conduit arches strictly WEST of x = 445 (ZERO collision with Grand Ocean Staircase!)
    for (let i = 0; i < segCount; i++) {
      pieces.push({
        key: key,
        x: 314 + i * 44,
        y: 196 + i * 22,
        kind: 'aqueduct',
        scale: 0.86
      });
    }
    return pieces;
  }

  // Compute all placed structures (ALL 27 building IDs + ALL 3 Permanent Wonders)
  function computePlacedStructures(state, profile, metrics, anc, roadMap) {
    const placed = [];
    const era = metrics.era;
    const isOcean = metrics.isOcean;
    const b = (state && state.buildings) || {};
    const slotsMap = isOcean ? OCEAN_SLOTS : LAND_SLOTS;
    const activeRoadList = [];
    if (roadMap && metrics.activeRoads) {
      for (let r = 0; r < metrics.activeRoads.length; r++) {
        const pts = roadMap[metrics.activeRoads[r]];
        if (pts) activeRoadList.push(pts);
      }
    }

    function isNudgeSafe(px, py) {
      if (isInRiverAvoid(px, py, anc, 8)) return false;
      if (isInHardBuildingExclusion(px, py, isOcean)) return false;
      for (let r = 0; r < activeRoadList.length; r++) {
        if (distToPolyline(px, py, activeRoadList[r]) < 26) return false;
      }
      if (anc && anc.center && Math.hypot(px - anc.center[0], (py - anc.center[1]) * 1.15) < 46) {
        return false;
      }
      return true;
    }

    function getDispName(bldId) {
      if (window.STARFIRE_CIV_DATA && typeof window.STARFIRE_CIV_DATA.getBuildingDisplay === 'function') {
        const d = window.STARFIRE_CIV_DATA.getBuildingDisplay(bldId, state, profile || { isAquatic: isOcean });
        if (d && d.name) return d.name;
      }
      return bldId;
    }

    function placeFromSlots(bldId, slotKey, zoneId, customCount, maxCap) {
      const cnt = customCount !== undefined ? customCount : Math.max(0, Math.floor(b[bldId] || 0));
      if (cnt <= 0) return;
      const slots = slotsMap[slotKey];
      if (!slots || !slots.length) return;
      const name = getDispName(bldId);
      const shown = Math.min(cnt, maxCap || slots.length, slots.length);
      const isMine = (bldId === 'quarry_pit' || bldId === 'metal_mine' || bldId === 'coal_mine');
      const allowVar = ORGANIC_VARIATION_BLDS.has(bldId);
      const tintPalette = isMine
        ? (isOcean ? OCEAN_MINE_TINTS : LAND_MINE_TINTS)
        : (isOcean ? OCEAN_BLD_TINTS : LAND_BLD_TINTS);

      for (let i = 0; i < shown; i++) {
        const sl = slots[i];
        const spriteKey = resolveAoe2BuildingSprite(bldId, era, isOcean, i, sl.forceKey);
        const baseScale = sl.s || 0.86;
        let finalScale = baseScale;
        let px = sl.x;
        let py = sl.y;
        // Strict NW->SE directional lighting contract: NEVER horizontally flip static buildings or mines!
        const flipX = false;
        let tint = typeof sl.tint === 'number' ? sl.tint : 0xffffff;

        if (allowVar) {
          // Deterministic ±5% scale diversity (0.95..1.05; mines cap gently within 0.78..0.95)
          const hScale = hashSlotVar(bldId, i, 1);
          const scaleMul = isMine ? lerp(0.97, 1.03, hScale) : lerp(0.95, 1.05, hScale);
          finalScale = isMine ? clamp(baseScale * scaleMul, 0.78, 0.95) : (baseScale * scaleMul);

          // Safe subtle positional micro-nudge (±3..4px) that never encroaches on roads, plaza or water
          if (!isMine) {
            const nx = Math.round((hashSlotVar(bldId, i, 2) - 0.5) * 9); // -4..+4px
            const ny = Math.round((hashSlotVar(bldId, i, 3) - 0.5) * 7); // -3..+3px
            if ((nx !== 0 || ny !== 0) && isNudgeSafe(sl.x + nx, sl.y + ny)) {
              px = sl.x + nx;
              py = sl.y + ny;
            }
          }

          // Subtle natural stone/roof micro-tint diversity
          if (typeof sl.tint !== 'number') {
            const tIdx = Math.floor(hashSlotVar(bldId, i, 5) * tintPalette.length);
            tint = tintPalette[tIdx] || 0xffffff;
          }
        }

        placed.push({
          bldId: bldId,
          zoneId: zoneId,
          spriteKey: spriteKey,
          name: name,
          count: cnt,
          x: px,
          y: py,
          scale: finalScale,
          flipX: flipX,
          tint: tint,
          smoke: !!sl.smoke,
          steam: !!sl.steam,
          windmill: !!sl.windmill,
          isWonder: false
        });
      }
    }

    // Center Town Core
    placeFromSlots('housing', 'housing', 'center');
    placeFromSlots('mansion', 'mansion', 'center');
    placeFromSlots('market', 'market', 'center');
    placeFromSlots('treasury_bank', 'treasury_bank', 'center');
    placeFromSlots('culture', 'culture', 'center');
    placeFromSlots('sun_temple', 'sun_temple', 'center');
    if (era >= 3) {
      placeFromSlots('library', 'library_era3', 'academy');
    } else {
      placeFromSlots('library', 'library_early', 'center');
    }

    // Western Isometric Farm Slope (1..4 windmills from farms + up to 2 from watermill + farmsteads)
    const farmCnt = getBuildingCount(state, 'farm');
    const millCnt = getBuildingCount(state, 'watermill');
    let totalWindmills = 0;
    if (farmCnt >= 7) totalWindmills = 4;
    else if (farmCnt >= 5) totalWindmills = 3;
    else if (farmCnt >= 3) totalWindmills = 2;
    else if (farmCnt >= 1) totalWindmills = 1;
    totalWindmills = Math.min(slotsMap.windmill.length, totalWindmills + Math.min(2, millCnt));
    if (totalWindmills > 0) {
      placeFromSlots(millCnt > 0 ? 'watermill' : 'farm', 'windmill', 'farm', totalWindmills);
    }
    if (farmCnt >= 2) {
      const farmsteadCount = Math.min(3, Math.floor(farmCnt / 2));
      placeFromSlots('farmstead', 'farmstead', 'farm', farmsteadCount);
    }
    placeFromSlots('granary', 'granary', 'farm');
    placeFromSlots('pasture', 'pasture', 'farm');

    // NW Industrial & Craft Quarter
    placeFromSlots('lumber_camp', 'lumber_camp', 'industry');
    placeFromSlots('workshop', 'workshop', 'industry');
    placeFromSlots('weaver', 'weaver', 'industry');
    placeFromSlots('smelter', 'smelter', 'industry');
    placeFromSlots('glass_foundry', 'glass_foundry', 'industry');
    placeFromSlots('steam_boiler', 'steam_boiler', 'industry');
    placeFromSlots('shed', 'shed', 'industry');

    // NE Cliff Quarries & Mines
    placeFromSlots('quarry_pit', 'quarry_pit', 'quarry');
    placeFromSlots('metal_mine', 'metal_mine', 'quarry');
    placeFromSlots('coal_mine', 'coal_mine', 'quarry');

    // SE River Harbor & Bridge Fortress
    placeFromSlots('harbor_wharf', 'harbor_wharf', 'river');
    placeFromSlots('fortress', 'fortress', 'river');
    placeFromSlots('hunting_camp', 'hunting_camp', 'river');

    // Northern Acropolis Wings
    placeFromSlots('observatory', 'observatory', 'academy');
    placeFromSlots('printing_hall', 'printing_hall', 'academy');

    // All 3 Permanent Wonders locked strictly INSIDE the flat paved Acropolis top with generous stone rim margin!
    const wonders = (state && state.wonders) || {};
    const wCoords = isOcean
      ? [[556, 84], [648, 72], [718, 84]]
      : [[552, 78], [638, 66], [720, 82]];
    const wonderSpecs = [
      { key: 'stone',  idx: 0, land: 'aoe_wonder_stone',   ocean: 'aoe_o_wonder_1', landScale: 0.72, oceanScale: 0.74, minY: 64 },
      { key: 'bronze', idx: 1, land: 'aoe_wonder_bronze',  ocean: 'aoe_o_wonder_2', landScale: 0.72, oceanScale: 0.74, minY: 64 },
      { key: 'iron',   idx: 2, land: 'aoe_wonder_citadel', ocean: 'aoe_o_wonder_3', landScale: 0.74, oceanScale: 0.72, minY: 64 }
    ];
    const DATA = window.STARFIRE_CIV_DATA;
    for (let i = 0; i < wonderSpecs.length; i++) {
      const ws = wonderSpecs[i];
      const stage = Math.max(0, Math.floor(wonders[ws.key] || 0));
      if (stage <= 0) continue;
      const pt = wCoords[ws.idx] || wCoords[0];
      const baseScale = isOcean ? ws.oceanScale : ws.landScale;
      const wd = (DATA && typeof DATA.getWonderDisplay === 'function')
        ? DATA.getWonderDisplay(ws.key, profile || { isAquatic: isOcean })
        : { name: ws.key };
      placed.push({
        bldId: 'wonder_' + ws.key,
        zoneId: 'academy',
        spriteKey: isOcean ? ws.ocean : ws.land,
        name: (wd.name || ws.key) + ' (' + stage + '/4阶)',
        count: stage,
        x: pt[0],
        y: Math.max(ws.minY, pt[1]),
        scale: stage >= 3 ? baseScale : baseScale * 0.88,
        flipX: false,
        tint: 0xffffff,
        isWonder: true,
        wonderStage: stage,
        completed: stage >= 4
      });
    }

    return placed;
  }

  // Automatic scattered quarry boulders/rubble/timber piles around & between built mines
  // PLUS compact ornamental bush/rock/coral accents tucked beside dense city clusters!
  function computeQuarryAndClusterAccents(metrics, structures, wallPieces, aqueductPieces, anc, roadMap) {
    const accents = [];
    if (metrics.isDayOne) return accents;
    const isOcean = metrics.isOcean;

    function isClear(px, py, minBldDist) {
      if (px < 24 || px > WORLD_W - 24 || py < 28 || py > WORLD_H - 24) return false;
      if (isInRiverAvoid(px, py, anc, 10)) return false;
      if (isInHardBuildingExclusion(px, py, isOcean)) return false;
      for (let i = 0; i < metrics.activeRoads.length; i++) {
        const pts = roadMap[metrics.activeRoads[i]];
        if (pts && distToPolyline(px, py, pts) < 22) return false;
      }
      for (let i = 0; i < structures.length; i++) {
        const st = structures[i];
        const minD = st.isWonder ? 44 : minBldDist;
        if (Math.hypot(px - st.x, (py - st.y) * 1.12) < minD) return false;
      }
      for (let i = 0; i < wallPieces.length; i++) {
        if (Math.hypot(px - wallPieces[i].x, py - wallPieces[i].y) < 22) return false;
      }
      for (let i = 0; i < aqueductPieces.length; i++) {
        if (Math.hypot(px - aqueductPieces[i].x, py - aqueductPieces[i].y) < 24) return false;
      }
      for (let i = 0; i < accents.length; i++) {
        if (Math.hypot(px - accents[i].x, py - accents[i].y) < 20) return false;
      }
      return true;
    }

    // 1. Dynamic quarry limestone boulders, crushed rock piles & coral accents around & between built mines
    const mines = [];
    for (let i = 0; i < structures.length; i++) {
      const st = structures[i];
      if (st.bldId === 'quarry_pit' || st.bldId === 'metal_mine' || st.bldId === 'coal_mine') {
        mines.push(st);
      }
    }
    if (mines.length > 0) {
      const landKeys = ['aoe_bush_rock_1', 'aoe_bush_rock_1', 'aoe_stump_logs_1', 'aoe_bush_rock_1'];
      const oceanKeys = ['aoe_o_cleared_1', 'aoe_o_coral_1', 'aoe_o_coral_2', 'aoe_o_cleared_1'];
      const landTints = [0xffffff, 0xf3eee4, 0xeae5d9, 0xf6f1e8];
      const oceanTints = [0xffffff, 0xdcf6ff, 0xccebf5, 0xe8f9ff];

      // A. Shoulder limestone rock / coral scatter flanking each built mine (strict flipX: false!)
      for (let i = 0; i < mines.length; i++) {
        const mn = mines[i];
        const sideDir = (i % 2 === 0) ? 1 : -1;
        const offsets = [
          { dx: sideDir * 30, dy: 14, kindIdx: 0 },
          { dx: -sideDir * 28, dy: 18, kindIdx: 1 }
        ];
        for (let k = 0; k < offsets.length; k++) {
          const off = offsets[k];
          const jx = Math.round((hashSlotVar('qscat', i * 4 + k, 1) - 0.5) * 10);
          const jy = Math.round((hashSlotVar('qscat', i * 4 + k, 2) - 0.5) * 8);
          const ax = mn.x + off.dx + jx;
          const ay = mn.y + off.dy + jy;
          if (!isClear(ax, ay, 24)) continue;
          const key = isOcean
            ? oceanKeys[(i + off.kindIdx) % oceanKeys.length]
            : landKeys[(i + off.kindIdx) % landKeys.length];
          const isCoral = key.indexOf('coral') >= 0;
          const sc = isCoral
            ? lerp(0.42, 0.56, hashSlotVar('qscat', i * 4 + k, 3))
            : lerp(0.58, 0.78, hashSlotVar('qscat', i * 4 + k, 3));
          const tintArr = isOcean ? oceanTints : landTints;
          accents.push({
            x: ax,
            y: ay,
            key: key,
            s: sc,
            flipX: false,
            tint: tintArr[(i + k) % tintArr.length],
            sway: isCoral
          });
        }
      }

      // B. Midpoint crushed-rock / coral clusters weaving naturally BETWEEN adjacent quarry mines
      for (let i = 0; i < mines.length; i++) {
        for (let j = i + 1; j < mines.length; j++) {
          const d = Math.hypot(mines[i].x - mines[j].x, mines[i].y - mines[j].y);
          if (d < 54 || d > 118) continue;
          const mx = Math.round((mines[i].x + mines[j].x) * 0.5 + (hashSlotVar('qmid', i * 7 + j, 1) - 0.5) * 12);
          const my = Math.round((mines[i].y + mines[j].y) * 0.5 + (hashSlotVar('qmid', i * 7 + j, 2) - 0.5) * 8);
          if (!isClear(mx, my, 24)) continue;
          const key = isOcean
            ? ((i + j) % 2 === 0 ? 'aoe_o_coral_1' : 'aoe_o_cleared_1')
            : 'aoe_bush_rock_1';
          const isCoral = key.indexOf('coral') >= 0;
          accents.push({
            x: mx,
            y: my,
            key: key,
            s: isCoral ? 0.48 : 0.68,
            flipX: false,
            tint: isOcean ? 0xdcf6ff : 0xf2ece2,
            sway: isCoral
          });
        }
      }
    }

    // 2. Curated ornamental bush/rock/coral accents tucked beside dense city/industrial/quarry clusters
    const clusterList = isOcean ? CLUSTER_ACCENT_PROPS.ocean : CLUSTER_ACCENT_PROPS.land;
    for (let i = 0; i < clusterList.length; i++) {
      const ca = clusterList[i];
      if ((metrics.districtCounts[ca.zone] || 0) <= 0) continue;
      if (!isClear(ca.x, ca.y, 22)) continue;
      accents.push({
        x: ca.x,
        y: ca.y,
        key: ca.key,
        s: ca.s,
        flipX: false,
        tint: ca.tint || 0xffffff,
        sway: ca.key.indexOf('coral') >= 0
      });
    }

    return accents;
  }

  // Compute signed distance to active cleared footprints (negative = cleared, 0..+24 = active logging edge!)
  function evaluateClearanceSignedDist(px, py, metrics, structures, wallPieces, aqueductPieces, roadMap) {
    let minSigned = Infinity;

    for (let i = 0; i < metrics.clearZones.length; i++) {
      const cz = metrics.clearZones[i];
      const dx = px - cz.x;
      const dy = py - cz.y;
      const ang = Math.atan2(dy, dx);
      const wobble = 1.0 + 0.12 * Math.sin(ang * 5 + cz.x * 0.02) + 0.08 * Math.cos(ang * 3 - cz.y * 0.03);
      const effRx = cz.rx * wobble;
      const effRy = cz.ry * wobble;
      const norm = Math.hypot(dx / effRx, dy / effRy);
      const approxDist = (norm - 1.0) * Math.min(effRx, effRy);
      if (approxDist < minSigned) minSigned = approxDist;
    }

    for (let i = 0; i < metrics.activeRoads.length; i++) {
      const roadPts = roadMap[metrics.activeRoads[i]];
      if (!roadPts) continue;
      const rd = distToPolyline(px, py, roadPts) - (metrics.roadTier >= 2 ? 26 : 18);
      if (rd < minSigned) minSigned = rd;
    }

    for (let i = 0; i < structures.length; i++) {
      const st = structures[i];
      const rad = st.isWonder ? 56 : (st.windmill ? 34 : 42);
      const bd = Math.hypot(px - st.x, (py - st.y) * 1.15) - rad;
      if (bd < minSigned) minSigned = bd;
    }

    for (let i = 0; i < wallPieces.length; i++) {
      const wp = wallPieces[i];
      const wd = Math.hypot(px - wp.x, (py - wp.y) * 1.15) - 34;
      if (wd < minSigned) minSigned = wd;
    }

    for (let i = 0; i < aqueductPieces.length; i++) {
      const aq = aqueductPieces[i];
      const ad = Math.hypot(px - aq.x, (py - aq.y) * 1.15) - 28;
      if (ad < minSigned) minSigned = ad;
    }

    return minSigned;
  }

  function isOnRoadOrFarmInterior(px, py, metrics, anc, roadMap) {
    for (let i = 0; i < metrics.activeRoads.length; i++) {
      const roadPts = roadMap[metrics.activeRoads[i]];
      if (roadPts && distToPolyline(px, py, roadPts) < 22) return true;
    }
    if (metrics.farmRevealRatio > 0.05) {
      const fz = anc.farmZone;
      const rx = fz.rx * metrics.farmRevealRatio * 0.90;
      const ry = fz.ry * metrics.farmRevealRatio * 0.88;
      const dx = (px - fz.cx) / Math.max(1, rx);
      const dy = (py - fz.cy) / Math.max(1, ry);
      if (dx * dx + dy * dy < 0.88) return true;
    }
    // Keep central cobblestone plaza clean of stumps once paved
    if (!metrics.isDayOne) {
      const dx = (px - anc.center[0]) / 96;
      const dy = (py - anc.center[1]) / 66;
      if (dx * dx + dy * dy < 1.0) return true;
    }
    return false;
  }

  // =========================================================================
  // 7. Dynamic TerrainBaker: 1:1 Pixel-Locked Wild <-> Paved Organic Blending!
  // =========================================================================
  function getTexImageSource(tex) {
    if (!tex || !tex.baseTexture || !tex.baseTexture.valid) return null;
    const res = tex.baseTexture.resource;
    if (res && res.source) return res.source;
    return null;
  }

  function paintFeatheredDisc(ctx, cx, cy, rx, ry, peakAlpha) {
    ctx.save();
    ctx.translate(cx, cy);
    ctx.scale(1, ry / Math.max(1, rx));
    const grad = ctx.createRadialGradient(0, 0, rx * 0.36, 0, 0, rx);
    grad.addColorStop(0, 'rgba(255,255,255,' + clamp(peakAlpha, 0, 1).toFixed(3) + ')');
    grad.addColorStop(0.66, 'rgba(255,255,255,' + clamp(peakAlpha * 0.78, 0, 1).toFixed(3) + ')');
    grad.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(0, 0, rx, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }

  function paintFeatheredPolyline(ctx, pts, radius, peakAlpha) {
    if (!pts || pts.length < 2) return;
    for (let i = 0; i < pts.length - 1; i++) {
      const ax = pts[i][0], ay = pts[i][1];
      const bx = pts[i + 1][0], by = pts[i + 1][1];
      const dist = Math.hypot(bx - ax, by - ay);
      const steps = Math.max(2, Math.ceil(dist / (radius * 0.42)));
      for (let s = 0; s <= steps; s++) {
        const t = s / steps;
        paintFeatheredDisc(ctx, lerp(ax, bx, t), lerp(ay, by, t), radius, radius * 0.78, peakAlpha);
      }
    }
  }

  function composeWildPavedTerrainCanvas(m, metrics, anc, wildImg, pavedImg, roadMap, stumpList) {
    const srcW = Math.max(
      (wildImg && (wildImg.naturalWidth || wildImg.width)) || 0,
      (pavedImg && (pavedImg.naturalWidth || pavedImg.width)) || 0
    );
    const texScale = srcW >= WORLD_W * 1.75 ? 2 : 1;
    const targetW = WORLD_W * texScale;
    const targetH = WORLD_H * texScale;

    if (!m.blendCanvas || m.blendCanvas.width !== targetW || m.blendCanvas.height !== targetH) {
      m.blendCanvas = document.createElement('canvas');
      m.blendCanvas.width = targetW;
      m.blendCanvas.height = targetH;
      m.maskCanvas = document.createElement('canvas');
      m.maskCanvas.width = targetW;
      m.maskCanvas.height = targetH;
    }
    m.blendCanvasScale = texScale;

    const bCtx = m.blendCanvas.getContext('2d');
    const mCtx = m.maskCanvas.getContext('2d');
    const isOcean = metrics.isOcean;

    bCtx.clearRect(0, 0, targetW, targetH);
    bCtx.save();
    if (texScale > 1) bCtx.scale(texScale, texScale);

    // 1. Base layer: 100% sculpted wild terrain (or clean fallback tint while async WebP finishes loading)
    if (wildImg) {
      bCtx.drawImage(wildImg, 0, 0, WORLD_W, WORLD_H);
    } else {
      bCtx.fillStyle = isOcean ? '#16536a' : '#b79f5e';
      bCtx.fillRect(0, 0, WORLD_W, WORLD_H);
    }

    // 2. Dynamic Organic Wild <-> Paved Composite (ZERO seams because 1:1 pixel-locked!)
    if (pavedImg) {
      mCtx.globalCompositeOperation = 'source-over';
      mCtx.clearRect(0, 0, targetW, targetH);
      mCtx.save();
      if (texScale > 1) mCtx.scale(texScale, texScale);

      const cx = anc.center[0];
      const cy = anc.center[1];

      if (metrics.isDayOne) {
        // Day 1: 99%+ PURE WILD! Only a tiny subtle 44px trodden clearing warmth under camp hearth
        // (Zero stone plaza, zero bridge, zero stairs, zero wheat furrows!)
        const grad = bCtx.createRadialGradient(cx, cy + 2, 6, cx, cy + 2, 46);
        if (isOcean) {
          grad.addColorStop(0, 'rgba(66, 206, 224, 0.20)');
          grad.addColorStop(0.55, 'rgba(28, 134, 156, 0.10)');
          grad.addColorStop(1, 'rgba(28, 134, 156, 0)');
        } else {
          grad.addColorStop(0, 'rgba(154, 118, 66, 0.24)');
          grad.addColorStop(0.60, 'rgba(154, 118, 66, 0.10)');
          grad.addColorStop(1, 'rgba(154, 118, 66, 0)');
        }
        bCtx.fillStyle = grad;
        bCtx.beginPath();
        bCtx.ellipse(cx, cy + 2, 46, 32, 0, 0, Math.PI * 2);
        bCtx.fill();
      } else {
        // A. Central Cobblestone / Pearl-Basalt Plaza (grows organically with totalBuildings!)
        const plazaK = clamp((metrics.totalBld + (metrics.era - 1) * 5) / 10, 0.25, 1.0);
        paintFeatheredDisc(mCtx, cx, cy, lerp(78, 175, plazaK), lerp(54, 118, plazaK), 1.0);

        // B. Winding Cobblestone Avenues radiating to unlocked districts
        if (metrics.nwRoadRevealed && roadMap.nw) {
          const nwK = clamp((metrics.districtCounts.industry * 2 + metrics.totalBld * 0.4 + (metrics.era - 1) * 4) / 10, 0.45, 1.0);
          paintFeatheredPolyline(mCtx, roadMap.nw, lerp(34, 62, nwK), 1.0);
        }

        // C. SW 2:1 Isometric Diagonal Wheat / Kelp Furrows (grows 0% -> 100% around farmZone!)
        if (metrics.farmRevealRatio > 0) {
          const fz = anc.farmZone;
          const fr = metrics.farmRevealRatio;
          // Anchor inner growth near plaza & expand outward smoothly across entire diagonal slope
          const fCx = lerp(cx - 120, fz.cx, fr);
          const fCy = lerp(cy + 70, fz.cy, fr);
          paintFeatheredDisc(mCtx, fCx, fCy, fz.rx * lerp(0.55, 1.24, fr), fz.ry * lerp(0.55, 1.24, fr), 1.0);
          if (fr >= 0.45 && roadMap.farm) {
            paintFeatheredPolyline(mCtx, roadMap.farm, 54 * fr, 1.0);
          }
          if (fr >= 0.72) {
            // Reveal outer wheat terraces (including upper-west & SE-of-plaza plots on Land, SW terraces on Ocean)
            if (isOcean) {
              paintFeatheredDisc(mCtx, 275, 360, 115 * fr, 85 * fr, 1.0);
              paintFeatheredDisc(mCtx, 515, 555, 140 * fr, 105 * fr, 1.0);
            } else {
              paintFeatheredDisc(mCtx, 285, 365, 155 * fr, 110 * fr, 1.0);
              paintFeatheredDisc(mCtx, 560, 560, 160 * fr, 110 * fr, 1.0);
              paintFeatheredDisc(mCtx, 110, 540, 165 * fr, 130 * fr, 1.0);
            }
          }
        }

        // D. Arched Stone / Basalt Bridge & East Road
        if (metrics.bridgeRevealed) {
          if (roadMap.bridge) paintFeatheredPolyline(mCtx, roadMap.bridge, 66, 1.0);
          paintFeatheredDisc(mCtx, anc.bridge[0], anc.bridge[1], 165, 105, 1.0);
        }

        // E. Carved River Quay & SE Harbor Road
        if (metrics.harborRevealed) {
          if (roadMap.harbor) paintFeatheredPolyline(mCtx, roadMap.harbor, 58, 1.0);
          paintFeatheredDisc(mCtx, anc.harborQuay[0] - 18, anc.harborQuay[1] + 6, 132, 98, 1.0);
        }

        // F. Carved Acropolis Paved Terrace & Ceremonial Stone Stairs
        if (metrics.acropolisCarved) {
          paintFeatheredDisc(mCtx, anc.acropolis.cx, anc.acropolis.cy + 12, 225, 118, 1.0);
          if (roadMap.acropolis) paintFeatheredPolyline(mCtx, roadMap.acropolis, 62, 1.0);
        }

        // Composite sculpted paved texture cleanly through the soft organic mask!
        mCtx.globalCompositeOperation = 'source-in';
        mCtx.drawImage(pavedImg, 0, 0, WORLD_W, WORLD_H);
        mCtx.globalCompositeOperation = 'source-over';

        bCtx.drawImage(m.maskCanvas, 0, 0, WORLD_W, WORLD_H);
      }
      mCtx.restore();
    }

    // 3. Subtle freshly disturbed soil / cleared reef ring beneath active logging stumps
    if (stumpList && stumpList.length > 0) {
      bCtx.save();
      for (let i = 0; i < stumpList.length; i++) {
        const st = stumpList[i];
        const grad = bCtx.createRadialGradient(st.x, st.y + 1, 2, st.x, st.y + 1, 16);
        if (isOcean) {
          grad.addColorStop(0, 'rgba(42, 146, 166, 0.24)');
          grad.addColorStop(1, 'rgba(42, 146, 166, 0)');
        } else {
          grad.addColorStop(0, 'rgba(116, 86, 46, 0.26)');
          grad.addColorStop(1, 'rgba(116, 86, 46, 0)');
        }
        bCtx.fillStyle = grad;
        bCtx.beginPath();
        bCtx.ellipse(st.x, st.y + 1, 16, 9, 0, 0, Math.PI * 2);
        bCtx.fill();
      }
      bCtx.restore();
    }

    bCtx.restore();
    return m.blendCanvas;
  }

  // =========================================================================
  // 8. Living Citizens, Bridge Crossers, Caravans, Boats & Wildlife
  // =========================================================================
  function createLivingActors(metrics, speciesId, anc, roadMap) {
    const rng = mulberry32(88421 + metrics.era * 131 + metrics.pop * 17);
    const isOcean = metrics.isOcean;
    const cx = anc.center[0];
    const cy = anc.center[1];
    const citizens = [];
    const targetPop = clamp(Math.round(metrics.pop), 1, 28);

    const activeRoadKeys = metrics.activeRoads.length > 0 ? metrics.activeRoads : [];

    for (let i = 0; i < targetPop; i++) {
      if (metrics.isDayOne || i === 0) {
        const ang = 0.8 + i * 2.1;
        const rad = 24 + (i % 3) * 8;
        citizens.push({
          idx: i,
          speciesId: speciesId,
          mode: 'orbit',
          homeX: cx,
          homeY: cy + 4,
          x: cx + Math.cos(ang) * rad,
          y: cy + 4 + Math.sin(ang) * rad * 0.62,
          ang: ang,
          orbitRx: 22 + rng() * 14,
          orbitRy: 14 + rng() * 10,
          speed: 0.44 + rng() * 0.26,
          bobPhase: rng() * Math.PI * 2,
          flipX: false,
          sprite: null
        });
      } else if (activeRoadKeys.length > 0 && i % 3 !== 0) {
        // Assign walkers along winding avenues, Acropolis stairs, farm lanes, and RIGHT ACROSS THE BRIDGE!
        const rk = activeRoadKeys[i % activeRoadKeys.length];
        const pts = roadMap[rk];
        const u = 0.08 + rng() * 0.84;
        const dir = rng() < 0.5 ? 1 : -1;
        const pos = samplePolyline(pts, u);
        citizens.push({
          idx: i,
          speciesId: speciesId,
          mode: 'road',
          pts: pts,
          u: u,
          dir: dir,
          laneOff: rk === 'bridge' ? (rng() - 0.5) * 6 : (rng() - 0.5) * 10,
          speed: 0.036 + rng() * 0.028,
          x: pos.x,
          y: pos.y,
          bobPhase: rng() * Math.PI * 2,
          flipX: dir < 0,
          sprite: null
        });
      } else {
        const cz = metrics.clearZones[i % metrics.clearZones.length];
        const ang = rng() * Math.PI * 2;
        const isAcropolisOrbit = cz.id === 'academy';
        const homeX = cz.x;
        const homeY = isAcropolisOrbit ? 86 : cz.y;
        const rx = isAcropolisOrbit
          ? (30 + rng() * 24)
          : (Math.min(54, cz.rx * 0.36) * (0.45 + rng() * 0.45));
        const ry = isAcropolisOrbit
          ? (10 + rng() * 8)
          : (Math.min(34, cz.ry * 0.36) * (0.45 + rng() * 0.45));
        citizens.push({
          idx: i,
          speciesId: speciesId,
          mode: 'orbit',
          homeX: homeX,
          homeY: homeY,
          x: homeX + Math.cos(ang) * rx,
          y: homeY + Math.sin(ang) * ry,
          ang: ang,
          orbitRx: rx,
          orbitRy: ry,
          speed: (rng() < 0.5 ? 1 : -1) * (0.28 + rng() * 0.26),
          bobPhase: rng() * Math.PI * 2,
          flipX: false,
          sprite: null
        });
      }
    }

    // Wild deer / reef creatures tucked organically near woods & quiet banks
    const wildlife = [];
    const wildSpots = isOcean
      ? [
          { x: 136, y: 156, r: 34 },
          { x: 118, y: 616, r: 36 },
          { x: 938, y: 545, r: 34 },
          { x: 1185, y: 122, r: 28 }
        ]
      : [
          { x: 112, y: 126, r: 32 },
          { x: 96, y: 635, r: 34 },
          { x: 565, y: 655, r: 32 },
          { x: 1182, y: 115, r: 26 }
        ];
    for (let i = 0; i < wildSpots.length; i++) {
      const sp = wildSpots[i];
      if (!isOcean && isInRiverAvoid(sp.x, sp.y, anc, 6)) continue;
      const key = isOcean
        ? (i % 3 === 0 ? 'spr_jelly_glow' : (i % 2 === 0 ? 'spr_reef_fish' : 'spr_sea_prey'))
        : 'spr_deer_prey';
      wildlife.push({
        key: key,
        homeX: sp.x,
        homeY: sp.y,
        rx: sp.r * 0.65,
        ry: sp.r * 0.40,
        ang: rng() * Math.PI * 2,
        speed: (rng() < 0.5 ? 1 : -1) * (0.22 + rng() * 0.20),
        x: sp.x,
        y: sp.y,
        targetH: isOcean ? 14 : 13,
        phase: rng() * Math.PI * 2,
        isJelly: key === 'spr_jelly_glow',
        sprite: null
      });
    }

    // Grazing pasture livestock (tiny AoE2 sheep / reef fish shoals)
    if (metrics.pastureCount > 0) {
      const pCount = Math.min(5, metrics.pastureCount * 2 + 1);
      const pBase = isOcean ? { x: 174, y: 468 } : { x: 120, y: 410 };
      for (let i = 0; i < pCount; i++) {
        const hx = pBase.x + (i % 3) * 20 - 16;
        const hy = pBase.y + Math.floor(i / 3) * 16;
        wildlife.push({
          key: isOcean ? 'spr_reef_fish' : 'spr_livestock_sheep',
          homeX: hx,
          homeY: hy,
          rx: 14,
          ry: 8,
          ang: rng() * Math.PI * 2,
          speed: 0.34 + rng() * 0.22,
          x: hx,
          y: hy,
          targetH: 10.5,
          phase: rng() * Math.PI * 2,
          isJelly: false,
          sprite: null
        });
      }
    }

    // Merchant Caravans / Ocean Convoys rolling along NW street & across the arched bridge!
    const caravans = [];
    const cartRoutes = [];
    if (metrics.bridgeRevealed && roadMap.bridge) cartRoutes.push(roadMap.bridge);
    if (metrics.nwRoadRevealed && roadMap.nw) cartRoutes.push(roadMap.nw);
    if (metrics.harborRevealed && roadMap.harbor) cartRoutes.push(roadMap.harbor);

    if (metrics.marketCount > 0 && cartRoutes.length > 0) {
      const cCount = clamp(metrics.marketCount + (metrics.era >= 3 ? 1 : 0), 1, 3);
      for (let i = 0; i < cCount; i++) {
        const pts = cartRoutes[i % cartRoutes.length];
        caravans.push({
          key: isOcean ? 'spr_ocean_convoy' : 'spr_caravan_cart',
          pts: pts,
          u: (0.22 + i * 0.33) % 0.86,
          dir: i % 2 === 0 ? 1 : -1,
          speed: 0.032 + i * 0.005,
          x: cx,
          y: cy,
          targetH: 17.5,
          sprite: null
        });
      }
    }

    // Sailing Ships / Submersibles gliding gracefully along LOWER river spline (strictly below bridge!)
    const ships = [];
    if (metrics.harborCount > 0 || (metrics.era >= 2 && metrics.unlocked.river)) {
      const sCount = clamp(Math.max(1, metrics.harborCount + (metrics.era >= 3 ? 1 : 0)), 1, 2);
      const shipKey = isOcean
        ? (metrics.era >= 3 ? 'spr_iron_sub_freighter' : 'spr_bronze_sub_pod')
        : (metrics.era >= 3 ? 'spr_iron_carrack' : 'spr_bronze_galley');
      const spline = anc.riverSpline;
      // Lower river segment strictly below bridge: indices 7..12
      const lowerSpline = spline.slice(7);
      for (let i = 0; i < sCount; i++) {
        ships.push({
          key: shipKey,
          pts: lowerSpline,
          u: 0.18 + i * 0.44,
          dir: i % 2 === 0 ? 1 : -1,
          speed: 0.022 + i * 0.004,
          x: 960,
          y: 540,
          targetH: 24,
          phase: i * 1.9,
          sprite: null
        });
      }
    }

    return {
      citizens: citizens,
      wildlife: wildlife,
      caravans: caravans,
      ships: ships
    };
  }

  // =========================================================================
  // 9. Sprite Helper & Crisp Texture Binding
  // =========================================================================
  function createAnchoredSprite(PIXI, core, key, x, y, scaleOrOpts, fallbackAnchorY, pendingList, resolveOpts) {
    const tex = core.assets.getTexture(key);
    const sp = new PIXI.Sprite(tex || PIXI.Texture.EMPTY);
    sp.position.set(x, y);

    function applyAnchorAndScale(loadedTex, boundKey) {
      const activeKey = boundKey || key;
      const meta = core.assets.getFrameMeta(activeKey);
      if (meta && typeof meta.anchorX === 'number' && typeof meta.anchorY === 'number') {
        sp.anchor.set(meta.anchorX, meta.anchorY);
      } else {
        sp.anchor.set(0.5, fallbackAnchorY !== undefined ? fallbackAnchorY : 0.85);
      }
      if (typeof scaleOrOpts === 'object' && scaleOrOpts && scaleOrOpts.targetH) {
        const h = (meta && meta.origH) || (loadedTex && loadedTex.height) || 48;
        const sc = scaleOrOpts.targetH / Math.max(1, h);
        sp.scale.set(sc, sc);
        sp._baseScaleY = Math.abs(sc);
      } else {
        const sc = typeof scaleOrOpts === 'number' ? scaleOrOpts : 1.0;
        sp.scale.set(sc, sc);
        sp._baseScaleY = Math.abs(sc);
      }
      if (resolveOpts && resolveOpts.oceanTintFallback) {
        sp.tint = (typeof activeKey === 'string' && activeKey.startsWith('hd_'))
          ? 0xffffff
          : resolveOpts.oceanTintFallback;
      }
    }

    applyAnchorAndScale(tex, key);
    if (!tex && pendingList) {
      pendingList.push({
        sprite: sp,
        key: key,
        rawKey: resolveOpts && resolveOpts.rawKey ? resolveOpts.rawKey : null,
        isOcean: !!(resolveOpts && resolveOpts.isOcean),
        apply: applyAnchorAndScale
      });
    }
    return sp;
  }

  // =========================================================================
  // 9b. Pre-Baked Smooth Offscreen Atmosphere Textures & Zero-Alloc Pools
  // =========================================================================
  function canvasToLinearTexture(PIXI, canvas) {
    const bt = PIXI.BaseTexture.from(canvas, {
      scaleMode: PIXI.SCALE_MODES.LINEAR,
      mipmap: PIXI.MIPMAP_MODES ? PIXI.MIPMAP_MODES.OFF : 0,
      resolution: 1
    });
    bt.scaleMode = PIXI.SCALE_MODES.LINEAR;
    if (PIXI.MIPMAP_MODES) bt.mipmap = PIXI.MIPMAP_MODES.OFF;
    return new PIXI.Texture(bt);
  }

  function createSoftGlowTexture(PIXI) {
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
        const r2 = dx * dx + dy * dy;
        let a = 0;
        if (r2 < 1.0) {
          const edge = 1.0 - r2;
          a = Math.exp(-4.2 * r2) * edge * edge;
        }
        const idx = (y * size + x) * 4;
        data[idx] = 255;
        data[idx + 1] = 255;
        data[idx + 2] = 255;
        data[idx + 3] = Math.round(clamp(a, 0, 1) * 255);
      }
    }
    ctx.putImageData(img, 0, 0);
    return canvasToLinearTexture(PIXI, canvas);
  }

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
          const t = 1.0 - smoothstep(0.16, 1.0, r);
          a = Math.pow(t, 1.45);
        }
        const idx = (y * size + x) * 4;
        data[idx] = 255;
        data[idx + 1] = 255;
        data[idx + 2] = 255;
        data[idx + 3] = Math.round(clamp(a, 0, 1) * 255);
      }
    }
    ctx.putImageData(img, 0, 0);
    return canvasToLinearTexture(PIXI, canvas);
  }

  function createSoftCloudTexture(PIXI) {
    const size = 128;
    const canvas = document.createElement('canvas');
    canvas.width = size;
    canvas.height = size;
    const ctx = canvas.getContext('2d');
    if (!ctx) return PIXI.Texture.WHITE;

    const lobes = [
      { cx: 64, cy: 65, rx: 38, ry: 27, w: 0.72 },
      { cx: 43, cy: 56, rx: 28, ry: 23, w: 0.62 },
      { cx: 85, cy: 58, rx: 27, ry: 21, w: 0.58 },
      { cx: 62, cy: 44, rx: 26, ry: 20, w: 0.54 },
      { cx: 28, cy: 67, rx: 22, ry: 17, w: 0.46 },
      { cx: 99, cy: 68, rx: 21, ry: 17, w: 0.44 },
      { cx: 56, cy: 78, rx: 30, ry: 18, w: 0.46 },
      { cx: 79, cy: 76, rx: 24, ry: 16, w: 0.40 }
    ];

    const img = ctx.createImageData(size, size);
    const data = img.data;
    const half = (size - 1) * 0.5;
    for (let y = 0; y < size; y++) {
      for (let x = 0; x < size; x++) {
        const edgeR = Math.hypot((x - half) / 60, (y - half) / 56);
        let a = 0;
        if (edgeR < 1.0) {
          let acc = 0;
          for (let k = 0; k < lobes.length; k++) {
            const lb = lobes[k];
            const d = Math.hypot((x - lb.cx) / lb.rx, (y - lb.cy) / lb.ry);
            if (d < 1.0) {
              const p = 1.0 - smoothstep(0.08, 1.0, d);
              const la = p * p * lb.w;
              acc = 1.0 - (1.0 - acc) * (1.0 - la);
            }
          }
          if (acc > 0.001) {
            const organic = 0.86 + 0.28 * fbm2(x * 0.055 + 3.1, y * 0.055 + 7.4);
            const edgeMask = 1.0 - smoothstep(0.74, 1.0, edgeR);
            a = clamp(acc * organic * edgeMask, 0, 1);
          }
        }
        const idx = (y * size + x) * 4;
        data[idx] = 255;
        data[idx + 1] = 255;
        data[idx + 2] = 255;
        data[idx + 3] = Math.round(a * 255);
      }
    }
    ctx.putImageData(img, 0, 0);
    return canvasToLinearTexture(PIXI, canvas);
  }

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
    return canvasToLinearTexture(PIXI, canvas);
  }

  function createDecalIsoDirtTexture(PIXI) {
    // True 2:1 isometric diamond packed-earth foundation pad (AoE2 Blendomatic-style speckled edge skirt,
    // strictly darker compacted ochre-earth, NEVER a round oval or bright halo!)
    const w = 128;
    const h = 64;
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (!ctx) return PIXI.Texture.EMPTY;

    const img = ctx.createImageData(w, h);
    const data = img.data;
    const cx = (w - 1) * 0.5;
    const cy = (h - 1) * 0.5;
    const invRx = 1 / (w * 0.46);
    const invRy = 1 / (h * 0.46);

    for (let y = 0; y < h; y++) {
      const dy = (y - cy) * invRy;
      const absDy = Math.abs(dy);
      if (absDy >= 1.04) continue;
      for (let x = 0; x < w; x++) {
        const dx = (x - cx) * invRx;
        const absDx = Math.abs(dx);
        const dIso = absDx + absDy;
        if (dIso >= 1.12 || absDx >= 1.04) continue;

        // 94% crisp straight 2:1 isometric diamond walls + 6% gentle tip feathering
        const dDiamond = dIso * 0.94 + Math.hypot(dx, dy) * 0.06;
        const macroEdge = (fbm2(x * 0.09 + 4.4, y * 0.14 + 9.1) - 0.5) * 0.16;
        const speck = vnoise2(x * 0.42 + 6.2, y * 0.54 + 3.3);
        const dEff = dDiamond + macroEdge + (speck - 0.5) * 0.18;

        let fade = (1.0 - smoothstep(0.56, 0.98, dEff)) * (1.0 - smoothstep(0.92, 1.12, dIso));
        if (fade <= 0.002) continue;
        if (dIso > 0.52) {
          fade *= clamp(0.68 + speck * 0.58, 0, 1);
        }

        const coreK = 1.0 - smoothstep(0.18, 0.84, dDiamond);
        const soil = vnoise2(x * 0.22 + 1.9, y * 0.30 + 7.4) - 0.5;
        const cr = lerp(114, 94, coreK) + soil * 12;
        const cg = lerp(90, 72, coreK) + soil * 10;
        const cb = lerp(52, 40, coreK) + soil * 8;

        const idx = (y * w + x) * 4;
        data[idx] = Math.round(clamp(cr, 74, 120));
        data[idx + 1] = Math.round(clamp(cg, 54, 96));
        data[idx + 2] = Math.round(clamp(cb, 28, 58));
        data[idx + 3] = Math.round(clamp(fade * (0.88 + soil * 0.20), 0, 1) * 255);
      }
    }

    ctx.putImageData(img, 0, 0);
    return canvasToLinearTexture(PIXI, canvas);
  }

  function createDecalIsoScreeTexture(PIXI) {
    // True 2:1 isometric diamond limestone scree foundation pad for Land quarry mines (NEVER bright white or round!)
    const w = 128;
    const h = 64;
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (!ctx) return PIXI.Texture.EMPTY;

    const img = ctx.createImageData(w, h);
    const data = img.data;
    const cx = (w - 1) * 0.5;
    const cy = (h - 1) * 0.5;
    const invRx = 1 / (w * 0.46);
    const invRy = 1 / (h * 0.46);

    for (let y = 0; y < h; y++) {
      const dy = (y - cy) * invRy;
      const absDy = Math.abs(dy);
      if (absDy >= 1.04) continue;
      for (let x = 0; x < w; x++) {
        const dx = (x - cx) * invRx;
        const absDx = Math.abs(dx);
        const dIso = absDx + absDy;
        if (dIso >= 1.12 || absDx >= 1.04) continue;

        const dDiamond = dIso * 0.94 + Math.hypot(dx, dy) * 0.06;
        const macroEdge = (fbm2(x * 0.10 + 7.5, y * 0.15 + 2.3) - 0.5) * 0.18;
        const speck = vnoise2(x * 0.52 + 1.7, y * 0.68 + 4.9);
        const dEff = dDiamond + macroEdge + (speck - 0.5) * 0.20;

        let fade = (1.0 - smoothstep(0.54, 0.98, dEff)) * (1.0 - smoothstep(0.92, 1.12, dIso));
        if (fade <= 0.002) continue;
        if (dIso > 0.52) {
          fade *= clamp(0.65 + speck * 0.62, 0, 1);
        }

        const dust = vnoise2(x * 0.16 + 3.1, y * 0.24 + 6.4) - 0.5;
        const coreK = 1.0 - smoothstep(0.18, 0.84, dDiamond);
        let cr = lerp(118, 102, coreK) + dust * 14;
        let cg = lerp(96, 82, coreK) + dust * 12;
        let cb = lerp(66, 52, coreK) + dust * 10;

        if (speck > 0.78) {
          const hi = smoothstep(0.78, 0.96, speck);
          cr = lerp(cr, 128, hi * 0.42);
          cg = lerp(cg, 106, hi * 0.42);
          cb = lerp(cb, 74, hi * 0.42);
        } else if (speck < 0.24) {
          const sh = 1.0 - smoothstep(0.05, 0.24, speck);
          cr = lerp(cr, 78, sh * 0.48);
          cg = lerp(cg, 62, sh * 0.48);
          cb = lerp(cb, 40, sh * 0.48);
        }

        const idx = (y * w + x) * 4;
        data[idx] = Math.round(clamp(cr, 70, 130));
        data[idx + 1] = Math.round(clamp(cg, 54, 108));
        data[idx + 2] = Math.round(clamp(cb, 34, 76));
        data[idx + 3] = Math.round(clamp(fade * (0.88 + dust * 0.20), 0, 1) * 255);
      }
    }

    ctx.putImageData(img, 0, 0);
    return canvasToLinearTexture(PIXI, canvas);
  }

  function createDecalIsoReefTexture(PIXI) {
    // True 2:1 isometric diamond compacted pelagic sea-sand foundation pad (100% pure aquatic, strict R < G < B!)
    const w = 128;
    const h = 64;
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (!ctx) return PIXI.Texture.EMPTY;

    const img = ctx.createImageData(w, h);
    const data = img.data;
    const cx = (w - 1) * 0.5;
    const cy = (h - 1) * 0.5;
    const invRx = 1 / (w * 0.46);
    const invRy = 1 / (h * 0.46);

    for (let y = 0; y < h; y++) {
      const dy = (y - cy) * invRy;
      const absDy = Math.abs(dy);
      if (absDy >= 1.04) continue;
      for (let x = 0; x < w; x++) {
        const dx = (x - cx) * invRx;
        const absDx = Math.abs(dx);
        const dIso = absDx + absDy;
        if (dIso >= 1.12 || absDx >= 1.04) continue;

        const dDiamond = dIso * 0.94 + Math.hypot(dx, dy) * 0.06;
        const macroEdge = (fbm2(x * 0.09 + 3.2, y * 0.14 + 8.5) - 0.5) * 0.16;
        const speck = vnoise2(x * 0.44 + 5.1, y * 0.56 + 2.8);
        const dEff = dDiamond + macroEdge + (speck - 0.5) * 0.18;

        let fade = (1.0 - smoothstep(0.56, 0.98, dEff)) * (1.0 - smoothstep(0.92, 1.12, dIso));
        if (fade <= 0.002) continue;
        if (dIso > 0.52) {
          fade *= clamp(0.68 + speck * 0.58, 0, 1);
        }

        const grain = vnoise2(x * 0.22 + 5.1, y * 0.30 + 2.8) - 0.5;
        const coreK = 1.0 - smoothstep(0.18, 0.84, dDiamond);

        const outR = Math.round(clamp(lerp(13, 8, coreK) + grain * 4, 4, 18));
        const outG = Math.max(outR + 12, Math.round(clamp(lerp(66, 48, coreK) + grain * 10, 36, 74)));
        const outB = Math.max(outG + 10, Math.round(clamp(lerp(86, 66, coreK) + grain * 12, 54, 96)));

        const idx = (y * w + x) * 4;
        data[idx] = outR;
        data[idx + 1] = outG;
        data[idx + 2] = outB;
        data[idx + 3] = Math.round(clamp(fade * (0.88 + grain * 0.20), 0, 1) * 255);
      }
    }

    ctx.putImageData(img, 0, 0);
    return canvasToLinearTexture(PIXI, canvas);
  }

  function createLandBaseTuftTexture(PIXI) {
    // Crisp painterly micro-grass blades & tiny pebbles (sharp 1-2px tapered strokes, NOT blurry blobs!)
    const w = 24;
    const h = 14;
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (!ctx) return PIXI.Texture.EMPTY;

    const blades = [
      { bx: 5.5,  tx: 2.0,  ty: 5.2, cx: 3.4,  cy: 7.8, lw: 1.15, col: '#566428' },
      { bx: 8.8,  tx: 7.0,  ty: 2.6, cx: 7.6,  cy: 6.4, lw: 1.25, col: '#61712e' },
      { bx: 12.2, tx: 11.8, ty: 1.8, cx: 11.9, cy: 6.0, lw: 1.25, col: '#7b8c3b' },
      { bx: 14.8, tx: 16.8, ty: 3.0, cx: 15.8, cy: 6.6, lw: 1.15, col: '#6a7a33' },
      { bx: 18.0, tx: 21.4, ty: 5.0, cx: 19.8, cy: 7.8, lw: 1.10, col: '#5a682b' },
      { bx: 10.4, tx: 9.2,  ty: 4.0, cx: 9.6,  cy: 7.4, lw: 1.00, col: '#95a349' },
      { bx: 13.8, tx: 14.9, ty: 4.4, cx: 14.4, cy: 7.6, lw: 1.00, col: '#9fac4e' }
    ];
    ctx.lineCap = 'butt';
    for (let i = 0; i < blades.length; i++) {
      const b = blades[i];
      ctx.strokeStyle = b.col;
      ctx.lineWidth = b.lw;
      ctx.beginPath();
      ctx.moveTo(b.bx, 11.4);
      ctx.quadraticCurveTo(b.cx, b.cy, b.tx, b.ty);
      ctx.stroke();
    }

    // Crisp tiny angular pebbles at root base
    ctx.fillStyle = '#9c8b6e';
    ctx.fillRect(6, 10, 2, 1.5);
    ctx.fillStyle = '#c4b596';
    ctx.fillRect(6, 9.5, 1.5, 1);
    ctx.fillStyle = '#8e7e62';
    ctx.fillRect(15.5, 10, 2.2, 1.5);
    ctx.fillStyle = '#bcae8f';
    ctx.fillRect(15.5, 9.5, 1.5, 1);

    return canvasToLinearTexture(PIXI, canvas);
  }

  function createLandRubbleSprigTexture(PIXI) {
    // Crisp tiny angular limestone rock pebbles for quarry mines (ZERO green grass, ZERO blurry ovals!)
    const w = 20;
    const h = 12;
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (!ctx) return PIXI.Texture.EMPTY;

    const rocks = [
      { pts: [[4, 9.5], [5.5, 6.2], [8.6, 5.8], [10.4, 8.8], [8.8, 10.2]], base: '#9e8d70', hi: '#c7b89c' },
      { pts: [[10.8, 9.4], [12.0, 7.0], [14.8, 7.2], [15.8, 9.6], [13.2, 10.4]], base: '#8c7c62', hi: '#b8a88c' },
      { pts: [[7.8, 10.0], [9.2, 8.4], [11.4, 8.6], [11.8, 10.4]], base: '#7d6e55', hi: '#aa9b80' }
    ];
    for (let i = 0; i < rocks.length; i++) {
      const r = rocks[i];
      ctx.fillStyle = r.base;
      ctx.beginPath();
      ctx.moveTo(r.pts[0][0], r.pts[0][1]);
      for (let j = 1; j < r.pts.length; j++) ctx.lineTo(r.pts[j][0], r.pts[j][1]);
      ctx.closePath();
      ctx.fill();

      ctx.fillStyle = r.hi;
      ctx.beginPath();
      ctx.moveTo(r.pts[0][0] + 0.8, r.pts[0][1] - 1.2);
      ctx.lineTo(r.pts[1][0], r.pts[1][1]);
      ctx.lineTo(r.pts[2][0], r.pts[2][1]);
      ctx.closePath();
      ctx.fill();
    }

    return canvasToLinearTexture(PIXI, canvas);
  }

  function createOceanBaseTuftTexture(PIXI) {
    // Crisp 100% pure aquatic micro-kelp blades & basalt pebbles (sharp 1-2px strokes, strictly R < G < B, ZERO warm hues!)
    const w = 24;
    const h = 14;
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (!ctx) return PIXI.Texture.EMPTY;

    const blades = [
      { bx: 5.6,  tx: 2.2,  ty: 5.0, cx: 3.4,  cy: 7.6, lw: 1.15, col: '#0e5264' },
      { bx: 8.8,  tx: 7.0,  ty: 2.4, cx: 7.6,  cy: 6.2, lw: 1.25, col: '#146b7e' },
      { bx: 12.2, tx: 11.6, ty: 1.8, cx: 11.8, cy: 5.8, lw: 1.25, col: '#1f8ea2' },
      { bx: 14.8, tx: 16.8, ty: 3.0, cx: 15.8, cy: 6.4, lw: 1.15, col: '#187c90' },
      { bx: 18.0, tx: 21.2, ty: 4.8, cx: 19.6, cy: 7.6, lw: 1.10, col: '#0f5a6c' },
      { bx: 10.6, tx: 9.4,  ty: 3.8, cx: 9.8,  cy: 7.2, lw: 1.00, col: '#32b0c2' },
      { bx: 13.6, tx: 14.8, ty: 4.2, cx: 14.2, cy: 7.4, lw: 1.00, col: '#48c8d8' }
    ];
    ctx.lineCap = 'butt';
    for (let i = 0; i < blades.length; i++) {
      const b = blades[i];
      ctx.strokeStyle = b.col;
      ctx.lineWidth = b.lw;
      ctx.beginPath();
      ctx.moveTo(b.bx, 11.4);
      ctx.quadraticCurveTo(b.cx, b.cy, b.tx, b.ty);
      ctx.stroke();
    }

    // Crisp tiny dark-basalt seabed pebbles (strictly R < G < B)
    ctx.fillStyle = '#104658';
    ctx.fillRect(6, 10, 2, 1.5);
    ctx.fillStyle = '#2d8fa4';
    ctx.fillRect(6, 9.5, 1.5, 1);
    ctx.fillStyle = '#0d3e4e';
    ctx.fillRect(15.5, 10, 2.2, 1.5);
    ctx.fillStyle = '#268096';
    ctx.fillRect(15.5, 9.5, 1.5, 1);

    return canvasToLinearTexture(PIXI, canvas);
  }

  function createOceanRubbleSprigTexture(PIXI) {
    // Crisp tiny angular dark-basalt seabed pebbles for Ocean quarry mines (strictly R < G < B, ZERO warm hues!)
    const w = 20;
    const h = 12;
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (!ctx) return PIXI.Texture.EMPTY;

    const rocks = [
      { pts: [[4, 9.5], [5.5, 6.2], [8.6, 5.8], [10.4, 8.8], [8.8, 10.2]], base: '#124a5e', hi: '#2b869e' },
      { pts: [[10.8, 9.4], [12.0, 7.0], [14.8, 7.2], [15.8, 9.6], [13.2, 10.4]], base: '#0e3f52', hi: '#24768e' },
      { pts: [[7.8, 10.0], [9.2, 8.4], [11.4, 8.6], [11.8, 10.4]], base: '#0b3648', hi: '#1e687e' }
    ];
    for (let i = 0; i < rocks.length; i++) {
      const r = rocks[i];
      ctx.fillStyle = r.base;
      ctx.beginPath();
      ctx.moveTo(r.pts[0][0], r.pts[0][1]);
      for (let j = 1; j < r.pts.length; j++) ctx.lineTo(r.pts[j][0], r.pts[j][1]);
      ctx.closePath();
      ctx.fill();

      ctx.fillStyle = r.hi;
      ctx.beginPath();
      ctx.moveTo(r.pts[0][0] + 0.8, r.pts[0][1] - 1.2);
      ctx.lineTo(r.pts[1][0], r.pts[1][1]);
      ctx.lineTo(r.pts[2][0], r.pts[2][1]);
      ctx.closePath();
      ctx.fill();
    }

    return canvasToLinearTexture(PIXI, canvas);
  }

  function createOceanCausticTexture(PIXI) {
    const size = 256;
    const canvas = document.createElement('canvas');
    canvas.width = size;
    canvas.height = size;
    const ctx = canvas.getContext('2d');
    if (!ctx) return PIXI.Texture.EMPTY;

    // Seamless periodic 5x5 jittered Worley caustic light-web (100% tileable across X & Y!)
    const cells = 5;
    const rng = mulberry32(90421);
    const ptsX = new Float32Array(cells * cells);
    const ptsY = new Float32Array(cells * cells);
    for (let cy = 0; cy < cells; cy++) {
      for (let cx = 0; cx < cells; cx++) {
        const idx = cy * cells + cx;
        ptsX[idx] = cx + 0.16 + rng() * 0.68;
        ptsY[idx] = cy + 0.16 + rng() * 0.68;
      }
    }

    const img = ctx.createImageData(size, size);
    const data = img.data;
    const invSize = 1 / size;
    const TWO_PI = Math.PI * 2;
    const cosU3 = new Float32Array(size);
    const cosU2 = new Float32Array(size);
    for (let x = 0; x < size; x++) {
      const u = x * invSize;
      cosU3[x] = 0.014 * Math.cos(u * TWO_PI * 3.0 - 0.4);
      cosU2[x] = 0.026 * Math.cos(u * TWO_PI * 2.0 + 1.3);
    }

    const invFil = 1 / 0.145;
    const invHalo = 1 / 0.42;
    const invNode = 1 / 0.30;

    for (let y = 0; y < size; y++) {
      const v = y * invSize;
      const sinV2 = 0.026 * Math.sin(v * TWO_PI * 2.0 + 0.7);
      const sinV3 = 0.014 * Math.sin(v * TWO_PI * 3.0 + 0.9);
      const rowOff = y * size;
      for (let x = 0; x < size; x++) {
        const u = x * invSize;
        let wu = u + sinV2 + cosU3[x];
        let wv = v + cosU2[x] + sinV3;
        if (wu < 0) wu += 1; else if (wu >= 1) wu -= 1;
        if (wv < 0) wv += 1; else if (wv >= 1) wv -= 1;

        const gx = wu * cells;
        const gy = wv * cells;
        const ix = gx | 0;
        const iy = gy | 0;

        let d1Sq = 99;
        let d2Sq = 99;
        let d3Sq = 99;
        for (let oy = -1; oy <= 1; oy++) {
          let ny = iy + oy;
          let wrapY = 0;
          if (ny < 0) { ny += cells; wrapY = -cells; }
          else if (ny >= cells) { ny -= cells; wrapY = cells; }
          const rowCell = ny * cells;
          for (let ox = -1; ox <= 1; ox++) {
            let nx = ix + ox;
            let wrapX = 0;
            if (nx < 0) { nx += cells; wrapX = -cells; }
            else if (nx >= cells) { nx -= cells; wrapX = cells; }
            const pIdx = rowCell + nx;
            const dx = (ptsX[pIdx] + wrapX) - gx;
            const dy = (ptsY[pIdx] + wrapY) - gy;
            const distSq = dx * dx + dy * dy;
            if (distSq < d1Sq) {
              d3Sq = d2Sq;
              d2Sq = d1Sq;
              d1Sq = distSq;
            } else if (distSq < d2Sq) {
              d3Sq = d2Sq;
              d2Sq = distSq;
            } else if (distSq < d3Sq) {
              d3Sq = distSq;
            }
          }
        }

        const d1 = Math.sqrt(d1Sq);
        const edge = Math.sqrt(d2Sq) - d1;
        const tri = Math.sqrt(d3Sq) - d1;
        const ef = edge * invFil;
        const eh = edge * invHalo;
        const tn = tri * invNode;
        const val = clamp(Math.exp(-ef * ef) * 0.86 + Math.exp(-eh * eh) * 0.26 + Math.exp(-tn * tn) * 0.42, 0, 1);

        const idx = (rowOff + x) * 4;
        data[idx] = 196;
        data[idx + 1] = 248;
        data[idx + 2] = 255;
        data[idx + 3] = Math.round(val * 255);
      }
    }

    ctx.putImageData(img, 0, 0);
    const tex = canvasToLinearTexture(PIXI, canvas);
    if (tex && tex.baseTexture && PIXI.WRAP_MODES && PIXI.WRAP_MODES.REPEAT !== undefined) {
      tex.baseTexture.wrapMode = PIXI.WRAP_MODES.REPEAT;
    }
    return tex;
  }

  function createMicroGrainTexture(PIXI, isOcean) {
    // Seamless periodic 256x256 world-space micro-grain overlay (keeps 2.2x zoom terrain tactility crisp!)
    // Land: subtle warm sandstone/earth micro-grain; Ocean: 100% pure cool pelagic basalt/sand (strict R < G < B!)
    const size = 256;
    const canvas = document.createElement('canvas');
    canvas.width = size;
    canvas.height = size;
    const ctx = canvas.getContext('2d');
    if (!ctx) return PIXI.Texture.EMPTY;

    const img = ctx.createImageData(size, size);
    const data = img.data;
    const seedOff = isOcean ? 731 : 211;

    function periodicVNoise(x, y, period, s) {
      const fx = (x / size) * period;
      const fy = (y / size) * period;
      const ix0 = Math.floor(fx) % period;
      const iy0 = Math.floor(fy) % period;
      const ix1 = (ix0 + 1) % period;
      const iy1 = (iy0 + 1) % period;
      const tx = fx - Math.floor(fx);
      const ty = fy - Math.floor(fy);
      const ux = tx * tx * (3 - 2 * tx);
      const uy = ty * ty * (3 - 2 * ty);
      const a = hash2i(ix0 + s, iy0 + s * 3);
      const b = hash2i(ix1 + s, iy0 + s * 3);
      const c = hash2i(ix0 + s, iy1 + s * 3);
      const d = hash2i(ix1 + s, iy1 + s * 3);
      return lerp(lerp(a, b, ux), lerp(c, d, ux), uy);
    }

    for (let y = 0; y < size; y++) {
      const rowOff = y * size;
      for (let x = 0; x < size; x++) {
        const fine = hash2i((x & 255) + seedOff, (y & 255) + seedOff * 5);
        const mid = periodicVNoise(x, y, 64, seedOff + 19);
        const broad = periodicVNoise(x, y, 16, seedOff + 47);
        const n = fine * 0.42 + mid * 0.38 + broad * 0.20;
        const idx = (rowOff + x) * 4;
        if (isOcean) {
          const outR = Math.round(clamp(16 + n * 28, 6, 48));
          const outG = Math.max(outR + 18, Math.round(clamp(74 + n * 66, 44, 148)));
          const outB = Math.max(outG + 14, Math.round(clamp(104 + n * 74, 70, 186)));
          data[idx] = outR;
          data[idx + 1] = outG;
          data[idx + 2] = outB;
          data[idx + 3] = 185;
        } else {
          data[idx] = Math.round(clamp(104 + n * 74, 96, 184));
          data[idx + 1] = Math.round(clamp(92 + n * 68, 84, 168));
          data[idx + 2] = Math.round(clamp(68 + n * 54, 60, 130));
          data[idx + 3] = 185;
        }
      }
    }

    ctx.putImageData(img, 0, 0);
    const tex = canvasToLinearTexture(PIXI, canvas);
    if (tex && tex.baseTexture && PIXI.WRAP_MODES && PIXI.WRAP_MODES.REPEAT !== undefined) {
      tex.baseTexture.wrapMode = PIXI.WRAP_MODES.REPEAT;
    }
    return tex;
  }

  function createAtmosphereTextures(PIXI) {
    return {
      softGlowTex: createSoftGlowTexture(PIXI),
      softShadowTex: createSoftShadowTexture(PIXI),
      softCloudTex: createSoftCloudTexture(PIXI),
      sunbeamTex: createSunbeamTexture(PIXI),
      decalIsoDirtTex: createDecalIsoDirtTexture(PIXI),
      decalIsoScreeTex: createDecalIsoScreeTexture(PIXI),
      decalIsoReefTex: createDecalIsoReefTexture(PIXI),
      landBaseTuftTex: createLandBaseTuftTexture(PIXI),
      landRubbleSprigTex: createLandRubbleSprigTexture(PIXI),
      oceanBaseTuftTex: createOceanBaseTuftTexture(PIXI),
      oceanRubbleSprigTex: createOceanRubbleSprigTexture(PIXI),
      oceanCausticTex: createOceanCausticTexture(PIXI),
      landMicroGrainTex: createMicroGrainTexture(PIXI, false),
      oceanMicroGrainTex: createMicroGrainTexture(PIXI, true)
    };
  }

  function destroyAtmosphereTextures(atmoTex) {
    if (!atmoTex) return;
    const white = window.PIXI && window.PIXI.Texture && window.PIXI.Texture.WHITE;
    const empty = window.PIXI && window.PIXI.Texture && window.PIXI.Texture.EMPTY;
    const keys = [
      'softGlowTex', 'softShadowTex', 'softCloudTex', 'sunbeamTex',
      'decalIsoDirtTex', 'decalIsoScreeTex', 'decalIsoReefTex',
      'landBaseTuftTex', 'landRubbleSprigTex', 'oceanBaseTuftTex', 'oceanRubbleSprigTex',
      'oceanCausticTex', 'landMicroGrainTex', 'oceanMicroGrainTex'
    ];
    for (let i = 0; i < keys.length; i++) {
      const tex = atmoTex[keys[i]];
      if (tex && tex !== white && tex !== empty) {
        try { tex.destroy(true); } catch (_) { /* ignore */ }
      }
      atmoTex[keys[i]] = null;
    }
  }

  function createAtmospherePools(PIXI, atmoTex) {
    const ADD_BLEND = (PIXI.BLEND_MODES && PIXI.BLEND_MODES.ADD !== undefined) ? PIXI.BLEND_MODES.ADD : 1;

    // 0. World-space seamless 256x256 terrain micro-grain overlay (above terrainBaker, below farm ripples/decals)
    let terrainMicroDetailLayer = null;
    if (atmoTex.landMicroGrainTex) {
      if (typeof PIXI.TilingSprite === 'function') {
        terrainMicroDetailLayer = new PIXI.TilingSprite(atmoTex.landMicroGrainTex, WORLD_W, WORLD_H);
        terrainMicroDetailLayer.tileScale.set(0.5, 0.5);
      } else {
        terrainMicroDetailLayer = new PIXI.Sprite(atmoTex.landMicroGrainTex);
        terrainMicroDetailLayer.width = WORLD_W;
        terrainMicroDetailLayer.height = WORLD_H;
      }
      terrainMicroDetailLayer.name = 'capital_terrain_micro_detail';
      terrainMicroDetailLayer.alpha = 0.055;
    }

    // 1. Farm wheat / kelp wind-wave shimmer band pool (3 sprites, ADD blend)
    const farmRippleLayer = new PIXI.Container();
    farmRippleLayer.name = 'capital_farm_ripple_layer';
    const farmRippleSprites = [];
    for (let i = 0; i < 3; i++) {
      const sp = new PIXI.Sprite(atmoTex.softCloudTex);
      sp.anchor.set(0.5, 0.5);
      sp.blendMode = ADD_BLEND;
      sp.visible = false;
      farmRippleLayer.addChild(sp);
      farmRippleSprites.push(sp);
    }

    // 1b. True 2:1 isometric diamond packed-earth / sea-sand foundation pads (wild grass/seabed buildings ONLY!)
    const groundDecalLayer = new PIXI.Container();
    groundDecalLayer.name = 'capital_ground_decal_layer';

    // 2. Empty compatibility container — ZERO runtime fuzzy round ovals under static buildings/walls/wonders/trees!
    //    (Baked @2x atlas contact creases + unified NW->SE cast shadows replace all static AO ellipses!)
    const contactAoLayer = new PIXI.Container();
    contactAoLayer.name = 'capital_contact_ao_layer';

    // 3. Moving actor soft shadow pool (64 sprites, zero per-frame allocations) + smooth wake Graphics
    const actorShadowLayer = new PIXI.Container();
    actorShadowLayer.name = 'capital_actor_shadow_layer';
    const actorShadowPool = [];
    for (let i = 0; i < 64; i++) {
      const sp = new PIXI.Sprite(atmoTex.softShadowTex);
      sp.anchor.set(0.5, 0.5);
      sp.visible = false;
      actorShadowLayer.addChild(sp);
      actorShadowPool.push(sp);
    }
    const actorShadowGfx = new PIXI.Graphics();
    actorShadowGfx.name = 'capital_actor_wakes';
    actorShadowLayer.addChild(actorShadowGfx);

    // 4. Slow NW -> SE valley cloud shadows (5 large organic sprites) + soaring flock ground shadows (7 sprites)
    const cloudShadowLayer = new PIXI.Container();
    cloudShadowLayer.name = 'capital_cloud_shadow_layer';
    const cloudConfigs = [
      { ox: 140, oy: 120, scale: 3.6, aspectX: 1.34, aspectY: 0.82, rot: 0.34, speed: 12.5, alpha: 0.155, phase: 0.4 },
      { ox: 690, oy: 80,  scale: 2.8, aspectX: 1.28, aspectY: 0.86, rot: 0.28, speed: 15.2, alpha: 0.132, phase: 1.9 },
      { ox: 1120, oy: 290, scale: 4.1, aspectX: 1.38, aspectY: 0.80, rot: 0.38, speed: 10.6, alpha: 0.165, phase: 3.1 },
      { ox: 360, oy: 470, scale: 3.2, aspectX: 1.30, aspectY: 0.84, rot: 0.31, speed: 13.8, alpha: 0.145, phase: 4.6 },
      { ox: 910, oy: 560, scale: 2.5, aspectX: 1.24, aspectY: 0.88, rot: 0.26, speed: 16.4, alpha: 0.125, phase: 5.7 }
    ];
    const cloudShadowSprites = [];
    for (let i = 0; i < cloudConfigs.length; i++) {
      const cfg = cloudConfigs[i];
      const sp = new PIXI.Sprite(atmoTex.softCloudTex);
      sp.anchor.set(0.5, 0.5);
      sp.rotation = cfg.rot;
      sp.scale.set(cfg.scale * cfg.aspectX, cfg.scale * cfg.aspectY);
      cloudShadowLayer.addChild(sp);
      cloudShadowSprites.push({ sprite: sp, cfg: cfg });
    }

    // 2 soaring flocks (4 + 3 = 7 birds on Land / 7 bioluminescent reef-rays & fish on Ocean)
    const birdFlocks = [
      {
        startX: -140,
        startY: 225,
        vx: 27.5,
        vy: -5.4,
        spanX: WORLD_W + 340,
        waveAmp: 22,
        waveFreq: 0.24,
        phase: 0.7,
        members: [
          { dx: 0,   dy: 0,   size: 1.04, flapFreq: 5.4, phase: 0.0,  isJelly: false },
          { dx: -17, dy: -10, size: 0.92, flapFreq: 5.8, phase: 1.1,  isJelly: false },
          { dx: -19, dy: 11,  size: 0.90, flapFreq: 5.6, phase: 2.3,  isJelly: false },
          { dx: -34, dy: -18, size: 0.84, flapFreq: 6.1, phase: 3.4,  isJelly: true  }
        ]
      },
      {
        startX: 520,
        startY: 465,
        vx: 21.5,
        vy: -8.6,
        spanX: WORLD_W + 360,
        waveAmp: 18,
        waveFreq: 0.20,
        phase: 3.5,
        members: [
          { dx: 0,   dy: 0,   size: 0.96, flapFreq: 5.2, phase: 0.6,  isJelly: false },
          { dx: -16, dy: -9,  size: 0.86, flapFreq: 5.7, phase: 1.9,  isJelly: true  },
          { dx: -18, dy: 10,  size: 0.84, flapFreq: 5.5, phase: 3.1,  isJelly: false }
        ]
      }
    ];

    const totalBirdCount = 7;
    const birdShadowSprites = [];
    for (let i = 0; i < totalBirdCount; i++) {
      const sp = new PIXI.Sprite(atmoTex.softShadowTex);
      sp.anchor.set(0.5, 0.5);
      sp.visible = false;
      cloudShadowLayer.addChild(sp);
      birdShadowSprites.push(sp);
    }

    // 5. Dynamic waterfall mist & plunge spray layer (14 softCloudTex puffs + 10 softGlowTex shimmers)
    const waterfallMistLayer = new PIXI.Container();
    waterfallMistLayer.name = 'capital_waterfall_mist_layer';
    const waterfallMistSprites = [];
    for (let i = 0; i < 14; i++) {
      const sp = new PIXI.Sprite(atmoTex.softCloudTex);
      sp.anchor.set(0.5, 0.5);
      waterfallMistLayer.addChild(sp);
      waterfallMistSprites.push(sp);
    }
    const waterfallShimmerSprites = [];
    for (let i = 0; i < 10; i++) {
      const sp = new PIXI.Sprite(atmoTex.softGlowTex);
      sp.anchor.set(0.5, 0.5);
      sp.blendMode = ADD_BLEND;
      waterfallMistLayer.addChild(sp);
      waterfallShimmerSprites.push(sp);
    }

    // 6. Silky rising chimney smoke, hearth woodsmoke & hydrothermal plumes (56 softCloudTex puffs)
    const smokeLayer = new PIXI.Container();
    smokeLayer.name = 'capital_smoke_layer';
    const smokeSprites = [];
    for (let i = 0; i < 56; i++) {
      const sp = new PIXI.Sprite(atmoTex.softCloudTex);
      sp.anchor.set(0.5, 0.5);
      sp.visible = false;
      smokeLayer.addChild(sp);
      smokeSprites.push(sp);
    }

    // 6b. Ocean live underwater caustic light-web veil OVER buildings & seabed (hidden on Land for zero cost!)
    const oceanCausticOverlay = new PIXI.Container();
    oceanCausticOverlay.name = 'capital_ocean_caustic_overlay';
    oceanCausticOverlay.visible = false;
    let oceanCausticA = null;
    let oceanCausticB = null;
    if (atmoTex.oceanCausticTex) {
      if (typeof PIXI.TilingSprite === 'function') {
        oceanCausticA = new PIXI.TilingSprite(atmoTex.oceanCausticTex, WORLD_W, WORLD_H);
        oceanCausticA.tileScale.set(1.35, 0.82);
        oceanCausticA.blendMode = ADD_BLEND;
        oceanCausticA.tint = 0x5eead4;
        oceanCausticA.alpha = 0.058;
        oceanCausticOverlay.addChild(oceanCausticA);

        oceanCausticB = new PIXI.TilingSprite(atmoTex.oceanCausticTex, WORLD_W, WORLD_H);
        oceanCausticB.tileScale.set(1.85, 1.12);
        oceanCausticB.blendMode = ADD_BLEND;
        oceanCausticB.tint = 0x38bdf8;
        oceanCausticB.alpha = 0.048;
        oceanCausticOverlay.addChild(oceanCausticB);
      } else {
        oceanCausticA = new PIXI.Sprite(atmoTex.oceanCausticTex);
        oceanCausticA.width = WORLD_W + 160;
        oceanCausticA.height = WORLD_H + 120;
        oceanCausticA.blendMode = ADD_BLEND;
        oceanCausticA.tint = 0x5eead4;
        oceanCausticA.alpha = 0.058;
        oceanCausticOverlay.addChild(oceanCausticA);

        oceanCausticB = new PIXI.Sprite(atmoTex.oceanCausticTex);
        oceanCausticB.width = WORLD_W + 160;
        oceanCausticB.height = WORLD_H + 120;
        oceanCausticB.blendMode = ADD_BLEND;
        oceanCausticB.tint = 0x38bdf8;
        oceanCausticB.alpha = 0.048;
        oceanCausticOverlay.addChild(oceanCausticB);
      }
    }

    // 7. Restrained soft additive bloom glow pool (36 softGlowTex sprites, ADD blend)
    const bloomLayer = new PIXI.Container();
    bloomLayer.name = 'capital_bloom_layer';
    const bloomSprites = [];
    for (let i = 0; i < 36; i++) {
      const sp = new PIXI.Sprite(atmoTex.softGlowTex);
      sp.anchor.set(0.5, 0.5);
      sp.blendMode = ADD_BLEND;
      sp.visible = false;
      bloomLayer.addChild(sp);
      bloomSprites.push(sp);
    }

    // 8. High-altitude soaring bird flocks / deep-sea bioluminescent reef-ray shoals
    const birdFlockLayer = new PIXI.Container();
    birdFlockLayer.name = 'capital_bird_flock_layer';
    const birdOceanGlows = [];
    for (let i = 0; i < totalBirdCount; i++) {
      const sp = new PIXI.Sprite(atmoTex.softGlowTex);
      sp.anchor.set(0.5, 0.5);
      sp.blendMode = ADD_BLEND;
      sp.visible = false;
      birdFlockLayer.addChild(sp);
      birdOceanGlows.push(sp);
    }
    const birdFlockGfx = new PIXI.Graphics();
    birdFlockGfx.name = 'capital_bird_flock_gfx';
    birdFlockLayer.addChild(birdFlockGfx);

    // 9. Soft diagonal volumetric Tyndall sunbeams (5 wide light shafts, NW -> SE, ADD blend)
    const sunbeamLayer = new PIXI.Container();
    sunbeamLayer.name = 'capital_sunbeam_layer';
    const sunbeamConfigs = [
      { bx: 215, by: 235, sx: 1.75, sy: 5.2, baseAlpha: 0.068, phase: 0.4, speed: 0.24, sway: 26 },
      { bx: 515, by: 270, sx: 2.20, sy: 5.8, baseAlpha: 0.084, phase: 1.7, speed: 0.20, sway: 32 },
      { bx: 745, by: 195, sx: 1.55, sy: 4.8, baseAlpha: 0.064, phase: 2.9, speed: 0.27, sway: 22 },
      { bx: 970, by: 280, sx: 2.05, sy: 5.5, baseAlpha: 0.088, phase: 4.1, speed: 0.22, sway: 28 },
      { bx: 365, by: 455, sx: 1.85, sy: 4.9, baseAlpha: 0.062, phase: 5.2, speed: 0.25, sway: 24 }
    ];
    const sunbeamSprites = [];
    for (let i = 0; i < sunbeamConfigs.length; i++) {
      const cfg = sunbeamConfigs[i];
      const sp = new PIXI.Sprite(atmoTex.sunbeamTex);
      sp.anchor.set(0.5, 0.5);
      sp.blendMode = ADD_BLEND;
      sp.scale.set(cfg.sx, cfg.sy);
      sunbeamLayer.addChild(sp);
      sunbeamSprites.push({ sprite: sp, cfg: cfg });
    }

    return {
      terrainMicroDetailLayer: terrainMicroDetailLayer,
      farmRippleLayer: farmRippleLayer,
      farmRippleSprites: farmRippleSprites,
      groundDecalLayer: groundDecalLayer,
      contactAoLayer: contactAoLayer,
      actorShadowLayer: actorShadowLayer,
      actorShadowPool: actorShadowPool,
      actorShadowGfx: actorShadowGfx,
      cloudShadowLayer: cloudShadowLayer,
      cloudShadowSprites: cloudShadowSprites,
      birdShadowSprites: birdShadowSprites,
      birdFlocks: birdFlocks,
      waterfallMistLayer: waterfallMistLayer,
      waterfallMistSprites: waterfallMistSprites,
      waterfallShimmerSprites: waterfallShimmerSprites,
      smokeLayer: smokeLayer,
      smokeSprites: smokeSprites,
      oceanCausticOverlay: oceanCausticOverlay,
      oceanCausticA: oceanCausticA,
      oceanCausticB: oceanCausticB,
      bloomLayer: bloomLayer,
      bloomSprites: bloomSprites,
      birdFlockLayer: birdFlockLayer,
      birdOceanGlows: birdOceanGlows,
      birdFlockGfx: birdFlockGfx,
      sunbeamLayer: sunbeamLayer,
      sunbeamSprites: sunbeamSprites
    };
  }

  function addGroundDecalSprite(PIXI, container, tex, x, y, rx, ry, alpha, tint) {
    if (!container || !tex) return null;
    const sp = new PIXI.Sprite(tex);
    sp.anchor.set(0.5, 0.5);
    sp.position.set(x, y);
    sp.scale.set(Math.abs(rx) / 64, Math.abs(ry) / 32);
    sp.alpha = alpha;
    sp.tint = tint !== undefined ? tint : 0xffffff;
    container.addChild(sp);
    return sp;
  }

  function addBaseOverlapTuft(PIXI, worldObjects, tex, x, y, zIndex, scale, alpha, tint) {
    if (!worldObjects || !tex) return null;
    const sp = new PIXI.Sprite(tex);
    sp.anchor.set(0.5, 0.78);
    sp.position.set(x, y);
    sp.scale.set(Math.abs(scale), Math.abs(scale));
    sp.alpha = alpha;
    sp.tint = tint !== undefined ? tint : 0xffffff;
    sp.zIndex = zIndex;
    worldObjects.addChild(sp);
    return sp;
  }


  // =========================================================================
  // 10. Crisp HiDPI DOM District Micro-Tags (Zero Blurry Canvas PIXI.Text!)
  // =========================================================================
  function hasDomOverlay(core) {
    return !!(core && core.overlay && typeof core.overlay.syncLabels === 'function');
  }

  function triggerDistrictClick(m, core, zid, state, profile, clickWx, clickWy, fromDom) {
    if (!m || !core || !zid) return false;
    const isOcean = m.isOcean;
    const activeState = state || m.lastState;
    const activeProfile = profile || m.lastProfile;
    const anc = m.trackAnc || getActiveTrackAnchors(m, isOcean);
    const posMap = isOcean ? BANNER_POS.ocean : BANNER_POS.land;
    const fallbackPt = posMap[zid] || (anc.districts && anc.districts[zid] ? [anc.districts[zid].x, anc.districts[zid].y] : [640, 360]);
    const wx = typeof clickWx === 'number' ? clickWx : fallbackPt[0];
    const wy = typeof clickWy === 'number' ? clickWy : fallbackPt[1];
    const unlocked = !!(m.metrics && m.metrics.unlocked[zid]);
    const label = getZoneLabel(zid, activeState, activeProfile, isOcean);

    if (!unlocked) {
      const lockMsg = '🔒 ' + getZoneLockHint(zid, activeProfile, isOcean);
      core.spawnClickBurst(wx, wy, 0x94a3b8, 8, true);
      core.spawnFloatingHint(lockMsg, wx, wy - 12, '#e2e8f0', true);
      if (fromDom && typeof core.onLockedZoneClick === 'function') {
        core.onLockedZoneClick(zid);
      }
      return { handled: true, action: 'locked_district', zoneId: zid };
    }

    const burstCol = isOcean ? 0x38bdf8 : 0xfbbf24;
    core.spawnClickBurst(wx, wy, burstCol, 12, true);
    core.spawnFloatingHint('进入「' + label + '」↘', wx, wy - 14, isOcean ? '#a5f3fc' : '#fef08a', true);

    core.startCloudZoomTransition('in', function () {
      const worldApi = window.STARFIRE_WORLD || window.STARFIRE_CIV_SCENE;
      if (worldApi && typeof worldApi.setLayer === 'function') {
        worldApi.setLayer('district', zid);
      } else if (worldApi && typeof worldApi.enterZone === 'function') {
        worldApi.enterZone(zid);
      }
    }, { isOcean: isOcean, duration: 0.45 });

    return {
      handled: true,
      action: 'enter_district',
      layer: 'district',
      subId: zid,
      zoneId: zid
    };
  }

  function setDistrictHoverFromDom(m, core, zid, hovered, state, profile) {
    if (!m || !mounted || mounted !== m) return;
    const activeState = state || m.lastState;
    const activeProfile = profile || m.lastProfile;
    const isOcean = m.isOcean;

    if (hovered) {
      const unlocked = !!(m.metrics && m.metrics.unlocked[zid]);
      const name = getZoneLabel(zid, activeState, activeProfile, isOcean);
      const desc = getZoneDescHint(zid, activeState, activeProfile, isOcean);
      const hint = unlocked
        ? ((desc ? desc + ' · ' : '') + '点击进入近景 ↘')
        : ('🔒 ' + getZoneLockHint(zid, activeProfile, isOcean));
      m.domHoverZoneId = zid;
      m.hoverTarget = {
        kind: 'district',
        viaBanner: true,
        zoneId: zid,
        unlocked: unlocked,
        id: 'district_' + zid,
        label: name,
        hint: hint,
        cursor: 'pointer'
      };
      if (core && typeof core.onHoverChange === 'function') {
        core.onHoverChange(m.hoverTarget);
      }
    } else if (m.domHoverZoneId === zid) {
      m.domHoverZoneId = null;
      if (m.hoverTarget && m.hoverTarget.zoneId === zid) {
        m.hoverTarget = null;
      }
      if (core && typeof core.onHoverChange === 'function') {
        core.onHoverChange(null);
      }
    }
  }

  function syncCapitalDomOverlay(core, m, state, profile, badgesVisible) {
    if (!hasDomOverlay(core)) return false;

    if (m.bannerContainer) {
      m.bannerContainer.visible = false;
    }

    if (badgesVisible === false || !m.metrics) {
      core.overlay.syncLabels([]);
      return true;
    }

    const activeState = state || m.lastState;
    const activeProfile = profile || m.lastProfile;
    const isOcean = m.metrics.isOcean;
    const anc = m.trackAnc || getActiveTrackAnchors(m, isOcean);
    const posMap = isOcean ? BANNER_POS.ocean : BANNER_POS.land;
    const districtIds = ['center', 'industry', 'farm', 'quarry', 'river', 'academy'];
    const items = [];

    for (let i = 0; i < districtIds.length; i++) {
      const zid = districtIds[i];
      const unlocked = !!m.metrics.unlocked[zid];
      const count = m.metrics.districtCounts[zid] || 0;
      const label = getZoneLabel(zid, activeState, activeProfile, isOcean);
      const pt = posMap[zid] || (anc.districts && anc.districts[zid] ? [anc.districts[zid].x, anc.districts[zid].y + 42] : [640, 360]);
      const tagPos = { x: pt[0], y: pt[1] };
      const isHovered = !!(m.hoverTarget && m.hoverTarget.zoneId === zid);

      items.push({
        id: 'cap_dist_' + zid,
        text: label,
        badge: count > 0 ? String(count) : (unlocked ? '' : '🔒'),
        badgeTone: unlocked ? (isOcean ? 'teal' : 'gold') : 'slate',
        x: tagPos.x,
        y: tagPos.y,
        space: 'world',
        align: 'center',
        variant: 'district',
        isOcean: isOcean,
        hovered: isHovered,
        dimmed: !unlocked,
        clickable: true,
        onClick: function () {
          triggerDistrictClick(m, core, zid, m.lastState, m.lastProfile, tagPos.x, tagPos.y, true);
        },
        onHover: function (h) {
          setDistrictHoverFromDom(m, core, zid, h, m.lastState, m.lastProfile);
        }
      });
    }

    core.overlay.syncLabels(items);
    return true;
  }

  function buildDistrictMicroTags(PIXI, m, state, profile, anc) {
    const oldKids = m.bannerContainer.removeChildren();
    for (let i = 0; i < oldKids.length; i++) {
      try { oldKids[i].destroy({ children: true, texture: true, baseTexture: true }); } catch (_) { /* ignore */ }
    }
    m.banners = [];

    const isOcean = m.metrics.isOcean;
    const isDayOne = m.metrics.isDayOne;
    const posMap = isOcean ? BANNER_POS.ocean : BANNER_POS.land;
    const districtIds = ['center', 'industry', 'farm', 'quarry', 'river', 'academy'];

    // Prefer native HiDPI DOM overlay (zero blurry canvas PIXI.Text!)
    if (hasDomOverlay(m.core)) {
      m.bannerContainer.visible = false;
      for (let i = 0; i < districtIds.length; i++) {
        const zid = districtIds[i];
        const unlocked = m.metrics.unlocked[zid];
        const name = getZoneLabel(zid, state, profile, isOcean);
        const pt = posMap[zid] || [anc.districts[zid].x, anc.districts[zid].y + 42];
        m.banners.push({
          id: zid,
          x: pt[0],
          y: pt[1],
          w: 72,
          h: 18,
          unlocked: unlocked,
          name: name,
          pill: null,
          baseAlpha: 1,
          drawBg: null,
          hovered: false
        });
      }
      syncCapitalDomOverlay(m.core, m, state, profile, m.badgesVisible !== false);
      return;
    }

    for (let i = 0; i < districtIds.length; i++) {
      const zid = districtIds[i];
      const unlocked = m.metrics.unlocked[zid];
      const bCount = m.metrics.districtCounts[zid] || 0;
      const name = getZoneLabel(zid, state, profile, isOcean);

      const pill = new PIXI.Container();
      pill.name = 'micro_tag_' + zid;

      const labelStr = unlocked
        ? (bCount > 0 ? name + ' · ' + bCount : name)
        : ('🔒 ' + name);

      const txt = new PIXI.Text(labelStr, {
        fontFamily: 'system-ui, "PingFang SC", "Microsoft YaHei", sans-serif',
        fontSize: 9.5,
        fontWeight: '600',
        fill: unlocked ? (isOcean ? '#d8fbff' : '#fbf1d4') : '#cbd5e1',
        stroke: '#0d141d',
        strokeThickness: 2
      });
      txt.resolution = 2;

      const padX = 6;
      const bw = Math.ceil(txt.width) + padX * 2;
      const bh = 15;

      const bg = new PIXI.Graphics();
      function drawBg(isHovered) {
        bg.clear();
        const fillC = unlocked
          ? (isOcean ? (isHovered ? 0x0c435a : 0x072333) : (isHovered ? 0x3b2812 : 0x1e160c))
          : (isHovered ? 0x1e293b : 0x0f172a);
        const borderC = unlocked
          ? (isOcean ? (isHovered ? 0x67e8f9 : 0x22d3ee) : (isHovered ? 0xfde047 : 0xc99a44))
          : 0x64748b;
        const fillAlpha = unlocked ? (isHovered ? 0.86 : 0.58) : (isHovered ? 0.72 : 0.44);
        const lineAlpha = unlocked ? (isHovered ? 0.92 : 0.62) : 0.40;
        bg.lineStyle(1, borderC, lineAlpha);
        bg.beginFill(fillC, fillAlpha);
        bg.drawRoundedRect(-bw * 0.5, -bh * 0.5, bw, bh, 4);
        bg.endFill();
      }
      drawBg(false);

      txt.anchor.set(0.5, 0.5);
      txt.position.set(0, -0.3);
      pill.addChild(bg);
      pill.addChild(txt);

      const pt = posMap[zid] || [anc.districts[zid].x, anc.districts[zid].y + 42];
      pill.position.set(pt[0], pt[1]);
      pill.alpha = isDayOne
        ? (zid === 'center' ? 0.80 : (unlocked ? 0.56 : 0.36))
        : (unlocked ? 0.78 : 0.52);

      m.bannerContainer.addChild(pill);
      m.banners.push({
        id: zid,
        x: pt[0],
        y: pt[1],
        w: bw,
        h: bh,
        unlocked: unlocked,
        name: name,
        pill: pill,
        baseAlpha: pill.alpha,
        drawBg: drawBg,
        hovered: false
      });
    }
  }

  // =========================================================================
  // 11. Rebuild Y-Sorted Capital World (TerrainBaker + Groves + Walls + Buildings + Actors)
  // =========================================================================
  function getActiveTrackAnchors(m, isOcean) {
    const src = m.anchors || DEFAULT_ANCHORS;
    return isOcean ? (src.ocean || DEFAULT_ANCHORS.ocean) : (src.land || DEFAULT_ANCHORS.land);
  }

  function rebuildCapitalWorld(core, m, state, profile) {
    const PIXI = core.PIXI || window.PIXI;
    const isOcean = detectIsOcean(state, profile);
    const habitat = getHabitatId(state);
    const seasonProgress = getSeasonProgress(state);
    const seasonIdx = Math.floor(seasonProgress) % 4;
    const speciesId = getSpeciesId(state, isOcean);
    const anc = getActiveTrackAnchors(m, isOcean);
    const roadMap = isOcean ? TRACK_ROADS.ocean : TRACK_ROADS.land;

    // Kick off async texture loads for this track's wild & paved terrains
    const wildKey = isOcean ? 'capital_ocean_wild' : 'capital_land_wild';
    const pavedKey = isOcean ? 'capital_ocean_paved' : 'capital_land_paved';
    const wildTex = core.assets.getTexture(wildKey);
    const pavedTex = core.assets.getTexture(pavedKey);
    const wildImg = getTexImageSource(wildTex);
    const pavedImg = getTexImageSource(pavedTex);

    if (!wildImg && core.assets.loadTexture) {
      const ref = m;
      core.assets.loadTexture(wildKey).then(function () {
        if (mounted === ref) ref.forceRebake = true;
      });
    }
    if (!pavedImg && core.assets.loadTexture) {
      const ref = m;
      core.assets.loadTexture(pavedKey).then(function () {
        if (mounted === ref) ref.forceRebake = true;
      });
    }

    const metrics = computeCityMetrics(state, profile, isOcean, anc);
    const structures = computePlacedStructures(state, profile, metrics, anc, roadMap);
    const wallPieces = computeWallPieces(metrics, anc);
    const aqueductPieces = computeAqueductPieces(metrics);
    const clusterAccents = computeQuarryAndClusterAccents(metrics, structures, wallPieces, aqueductPieces, anc, roadMap);

    m.isOcean = isOcean;
    m.trackAnc = anc;
    m.roadMap = roadMap;
    m.metrics = metrics;
    m.structures = structures;
    m.wallPieces = wallPieces;
    m.aqueductPieces = aqueductPieces;
    m.clusterAccents = clusterAccents;

    // Evaluate real ring-by-ring forest clearing & active logging edge stumps!
    const allWild = getWildernessProps(anc, isOcean);
    const standingTrees = [];
    const stumpList = [];
    const standingBushes = [];

    for (let i = 0; i < allWild.length; i++) {
      const wp = allWild[i];
      const sd = evaluateClearanceSignedDist(wp.x, wp.y, metrics, structures, wallPieces, aqueductPieces, roadMap);

      if (wp.kind === 'bush') {
        if (sd >= -4 && !isOnRoadOrFarmInterior(wp.x, wp.y, metrics, anc, roadMap)) {
          standingBushes.push(wp);
        }
        continue;
      }

      const manuallyFelled = m.manuallyFelledIds.has(wp.id);

      if (sd < -22) {
        // Fully cleared interior
        continue;
      } else if ((sd < 16 || manuallyFelled) && !isOnRoadOrFarmInterior(wp.x, wp.y, metrics, anc, roadMap)) {
        // Active 38px ragged logging frontier band -> felled stumps & stacked logs!
        // Keep stumps outside water and not directly overlapping structures/walls
        let collides = false;
        for (let k = 0; k < structures.length; k++) {
          if (Math.hypot(wp.x - structures[k].x, wp.y - structures[k].y) < 34) { collides = true; break; }
        }
        if (!collides) {
          for (let k = 0; k < wallPieces.length; k++) {
            if (Math.hypot(wp.x - wallPieces[k].x, wp.y - wallPieces[k].y) < 26) { collides = true; break; }
          }
        }
        if (!collides && wp.stumpKey) {
          stumpList.push(wp);
        }
      } else if (sd >= 16 && !manuallyFelled) {
        standingTrees.push(wp);
      }
    }

    // Curated ornamental urban oaks, autumn maples & slender cypresses (survive inside city!)
    const ornamentals = [];
    if (!metrics.isDayOne) {
      const cand = isOcean ? URBAN_ORNAMENTALS.ocean : URBAN_ORNAMENTALS.land;
      for (let i = 0; i < cand.length; i++) {
        const ot = cand[i];
        let blocked = isInHardBuildingExclusion(ot.x, ot.y, isOcean);
        for (let k = 0; !blocked && k < structures.length; k++) {
          const st = structures[k];
          if (Math.hypot(ot.x - st.x, (ot.y - st.y) * 1.15) < (st.isWonder ? 46 : 28)) {
            blocked = true;
            break;
          }
        }
        if (!blocked) {
          for (let k = 0; k < wallPieces.length; k++) {
            if (Math.hypot(ot.x - wallPieces[k].x, ot.y - wallPieces[k].y) < 22) {
              blocked = true;
              break;
            }
          }
        }
        if (!blocked) {
          ornamentals.push(ot);
        }
      }
    }

    m.standingTrees = standingTrees;
    m.stumpList = stumpList;
    m.urbanTrees = ornamentals;

    // Re-bake static TerrainBaker RenderTexture (2560x1440 physical -> 1280x720 logical) ONLY when bake signature changes!
    const wildW = wildImg ? (wildImg.naturalWidth || wildImg.width || 1) : 0;
    const pavedW = pavedImg ? (pavedImg.naturalWidth || pavedImg.width || 1) : 0;
    const bakeSig = [
      isOcean ? 'O' : 'L',
      habitat,
      wildW,
      pavedW,
      metrics.era,
      metrics.isDayOne ? 1 : 0,
      Math.min(20, metrics.totalBld),
      Math.round(metrics.farmRevealRatio * 10),
      metrics.acropolisCarved ? 1 : 0,
      metrics.bridgeRevealed ? 1 : 0,
      metrics.harborRevealed ? 1 : 0,
      metrics.nwRoadRevealed ? 1 : 0,
      stumpList.length,
      m.manuallyFelledIds.size
    ].join('|');

    if (bakeSig !== m.lastBakeSignature || m.forceRebake) {
      m.forceRebake = false;
      m.lastBakeSignature = bakeSig;
      const composedCanvas = composeWildPavedTerrainCanvas(m, metrics, anc, wildImg, pavedImg, roadMap, stumpList);
      const bakedRes = m.blendCanvasScale || 1;
      const tempBt = PIXI.BaseTexture.from(composedCanvas, {
        scaleMode: PIXI.SCALE_MODES.LINEAR,
        mipmap: PIXI.MIPMAP_MODES ? PIXI.MIPMAP_MODES.POW2 : 0,
        resolution: bakedRes
      });
      tempBt.scaleMode = PIXI.SCALE_MODES.LINEAR;
      const tempTex = new PIXI.Texture(tempBt);
      try {
        m.terrainBaker.bake(function (temp) {
          const sp = new PIXI.Sprite(tempTex);
          // Always lock logical coverage to exact 1280x720 world bounds (zero 2x crop/zoom bug!)
          sp.width = WORLD_W;
          sp.height = WORLD_H;
          temp.addChild(sp);
        });
      } finally {
        try { tempTex.destroy(true); } catch (_) { /* ignore */ }
      }
    }

    // Bind seamless 256x256 world-space terrain micro-grain overlay (Land warm stone/earth vs Ocean cool pelagic basalt)
    if (m.terrainMicroDetailLayer && m.atmoTex) {
      const grainTex = isOcean ? m.atmoTex.oceanMicroGrainTex : m.atmoTex.landMicroGrainTex;
      if (grainTex && m.terrainMicroDetailLayer.texture !== grainTex) {
        m.terrainMicroDetailLayer.texture = grainTex;
      }
      m.terrainMicroDetailLayer.alpha = 0.055;
      m.terrainMicroDetailLayer.tint = 0xffffff;
    }

    // Rebuild Y-sorted worldObjects & 2:1 isometric diamond wild-ground foundation pads cleanly (never destroy shared textures!)
    const oldObjs = m.worldObjects.removeChildren();
    for (let i = 0; i < oldObjs.length; i++) {
      try { oldObjs[i].destroy({ children: true, texture: false, baseTexture: false }); } catch (_) { /* ignore */ }
    }
    if (m.groundDecalLayer) {
      const oldDecals = m.groundDecalLayer.removeChildren();
      for (let i = 0; i < oldDecals.length; i++) {
        try { oldDecals[i].destroy({ children: true, texture: false, baseTexture: false }); } catch (_) { /* ignore */ }
      }
    }
    // Keep contactAoLayer strictly empty for static structures (zero runtime fuzzy round ovals under buildings/walls/wonders/trees!)
    if (m.contactAoLayer) {
      const oldAo = m.contactAoLayer.removeChildren();
      for (let i = 0; i < oldAo.length; i++) {
        try { oldAo[i].destroy({ children: true, texture: false, baseTexture: false }); } catch (_) { /* ignore */ }
      }
    }
    const decalLayer = m.groundDecalLayer;
    const decalIsoScreeTex = m.atmoTex ? m.atmoTex.decalIsoScreeTex : null;
    const decalIsoDirtTex = m.atmoTex ? m.atmoTex.decalIsoDirtTex : null;
    const decalIsoReefTex = m.atmoTex ? m.atmoTex.decalIsoReefTex : null;
    const baseTuftTex = m.atmoTex ? (isOcean ? m.atmoTex.oceanBaseTuftTex : m.atmoTex.landBaseTuftTex) : null;
    const rubbleTuftTex = m.atmoTex ? (isOcean ? m.atmoTex.oceanRubbleSprigTex : m.atmoTex.landRubbleSprigTex) : null;

    function getBaseFootprintW(spriteKey, scale, fallbackLogicalW) {
      const fm = core && core.assets && typeof core.assets.getFrameMeta === 'function'
        ? core.assets.getFrameMeta(spriteKey)
        : null;
      const lw = (fm && typeof fm.logicalW === 'number' && fm.logicalW > 0)
        ? fm.logicalW
        : ((fm && typeof fm.origW === 'number' && fm.origW > 0) ? fm.origW * 0.5 : fallbackLogicalW);
      return lw * (scale || 1.0);
    }

    function isOnStoneSurface(px, py) {
      if (isOnAcropolisPlatform(px, py)) return true;
      if (isOnPavedPlaza(px, py, isOcean, metrics.isDayOne)) return true;
      if (isOnStoneQuayOrStairs(px, py, isOcean)) return true;
      return false;
    }

    function isNearActiveRoad(px, py, pad) {
      for (let r = 0; r < metrics.activeRoads.length; r++) {
        const pts = roadMap[metrics.activeRoads[r]];
        if (pts && distToPolyline(px, py, pts) < pad) return true;
      }
      return false;
    }

    function tuckForegroundTufts(seedKey, idx, x, y, spreadX, sc, opts) {
      const o = opts || {};
      // STRICTLY SKIP tufts on Acropolis stone platform, central cobblestone/pearl plaza, stone quays/piers/bridges/stairs!
      if (o.isWonder || o.isHarbor) return;
      if (isOnAcropolisPlatform(x, y)) return;
      if (isOnPavedPlaza(x, y, isOcean, metrics.isDayOne)) return;
      if (isOnStoneQuayOrStairs(x, y, isOcean)) return;

      // For barren quarry mines: crisp tiny angular limestone/basalt rock pebbles flanking mine mouths, NEVER green grass!
      const isMine = !!o.isMine;
      const activeTex = isMine ? rubbleTuftTex : baseTuftTex;
      if (!activeTex) return;

      const count = isMine
        ? 2
        : (o.count !== undefined ? o.count : (hashSlotVar(seedKey, idx, 11) < 0.65 ? 2 : 1));
      const baseSide = hashSlotVar(seedKey, idx, 12) < 0.5 ? -1 : 1;

      for (let k = 0; k < count; k++) {
        const side = count === 2 ? (k === 0 ? -1 : 1) : baseSide;
        const hX = hashSlotVar(seedKey, idx * 4 + k, 13);
        const hY = hashSlotVar(seedKey, idx * 4 + k, 14);
        const hS = hashSlotVar(seedKey, idx * 4 + k, 15);
        const hA = hashSlotVar(seedKey, idx * 4 + k, 16);
        const hT = hashSlotVar(seedKey, idx * 4 + k, 17);

        const tx = x + side * spreadX * lerp(0.42, 0.68, hX);
        const ty = y + lerp(1.0, 3.2, hY) + (o.slopeDy ? side * o.slopeDy : 0);
        if (isInRiverAvoid(tx, ty, anc, -2)) continue;
        if (isOnStoneSurface(tx, ty)) continue;
        if (isNearActiveRoad(tx, ty, 20)) continue;

        let tint = 0xffffff;
        if (isOcean) {
          tint = isMine
            ? (hT < 0.5 ? 0xa5e8f4 : 0xc2f2fc)
            : (hT < 0.40 ? 0xffffff : (hT < 0.75 ? 0xcffafe : 0xbae6fd));
        } else if (isMine) {
          tint = hT < 0.5 ? 0xf2ebe0 : 0xe4dac8;
        } else if (o.ashMuted) {
          tint = hT < 0.5 ? 0xd8d2c0 : 0xe2dcc8;
        } else {
          tint = hT < 0.55 ? 0xffffff : 0xf2eed8;
        }

        const tuftSc = isMine ? lerp(0.36, 0.44, hS) : lerp(0.34, 0.48, hS);
        const tuftAlpha = lerp(0.60, 0.75, hA);
        addBaseOverlapTuft(PIXI, m.worldObjects, activeTex, tx, ty, y + 1.5, tuftSc, tuftAlpha, tint);
      }
    }

    m.pendingTextures = [];
    m.swayTreeNodes = [];
    m.clickableWalls = [];
    m.clickableTrees = [];
    m.smokeEmitters = [];
    m.windmillNodes = [];
    m.bloomAnchors = [];

    // 1. Felled Tree Stumps & Stacked Logs along Active Logging Frontier (strict positive scale.x!)
    for (let i = 0; i < stumpList.length; i++) {
      const st = stumpList[i];
      const sp = createAnchoredSprite(PIXI, core, st.stumpKey, st.x, st.y, st.scale * 0.92, 0.76, m.pendingTextures);
      sp.scale.x = Math.abs(sp.scale.x);
      sp.zIndex = st.y;
      m.worldObjects.addChild(sp);
    }

    // 2. Low Bushes / Boulders / Reef Corals (strict positive scale.x!)
    for (let i = 0; i < standingBushes.length; i++) {
      const bsh = standingBushes[i];
      const sp = createAnchoredSprite(PIXI, core, bsh.spriteKey, bsh.x, bsh.y, bsh.scale, 0.80, m.pendingTextures);
      sp.scale.x = Math.abs(sp.scale.x);
      sp.zIndex = bsh.y;
      m.worldObjects.addChild(sp);
    }

    // 3. Standing Dense Overlapping Groves & Individual Trees (Option-A AoE2 Atlases, strict NW->SE shadow alignment!)
    for (let i = 0; i < standingTrees.length; i++) {
      const tr = standingTrees[i];
      let key = tr.spriteKey;
      if (!isOcean && seasonIdx === 2 && tr.autumnConvert) {
        key = tr.kind === 'grove' ? 'aoe_grove_autumn' : 'aoe_tree_autumn_1';
      }
      const sp = createAnchoredSprite(PIXI, core, key, tr.x, tr.y, tr.scale, 0.86, m.pendingTextures);
      sp.scale.x = Math.abs(sp.scale.x);
      sp.zIndex = tr.y;
      m.worldObjects.addChild(sp);

      const isGrove = tr.kind === 'grove';
      m.swayTreeNodes.push({
        sprite: sp,
        phase: tr.phase,
        spatial: tr.x * 0.0085 + tr.y * 0.0055,
        amp: isOcean ? (isGrove ? 0.025 : 0.042) : (isGrove ? 0.009 : 0.017)
      });
      m.clickableTrees.push({
        id: tr.id,
        x: tr.x,
        y: tr.y,
        r: isGrove ? 30 : 18,
        sprite: sp
      });
    }

    // 4. Ornamental Urban Trees & Slender Cypresses weaving between city houses & plazas (strict NW->SE shadow alignment!)
    for (let i = 0; i < ornamentals.length; i++) {
      const ot = ornamentals[i];
      const sp = createAnchoredSprite(PIXI, core, ot.key, ot.x, ot.y, ot.s, 0.89, m.pendingTextures);
      sp.scale.x = Math.abs(sp.scale.x);
      sp.zIndex = ot.y;
      m.worldObjects.addChild(sp);

      m.swayTreeNodes.push({
        sprite: sp,
        phase: i * 1.17,
        spatial: ot.x * 0.0085 + ot.y * 0.0055,
        amp: isOcean ? 0.032 : 0.014
      });
    }

    // 4b. Quarry Boulders/Rubble/Timber & Dense-Cluster Ornamental Rock/Bush/Coral Accents (strict positive scale.x!)
    for (let i = 0; i < clusterAccents.length; i++) {
      const acc = clusterAccents[i];
      const sp = createAnchoredSprite(PIXI, core, acc.key, acc.x, acc.y, acc.s, 0.80, m.pendingTextures);
      sp.scale.x = Math.abs(sp.scale.x);
      if (acc.tint && acc.tint !== 0xffffff) sp.tint = acc.tint;
      sp.zIndex = acc.y;
      m.worldObjects.addChild(sp);

      if (acc.sway) {
        m.swayTreeNodes.push({
          sprite: sp,
          phase: i * 1.63 + 0.4,
          spatial: acc.x * 0.009 + acc.y * 0.006,
          amp: 0.028
        });
      }
    }

    // 5. Day-1 / Era-1 Cozy Camp Hearth (aoe_camp_hearth / aoe_o_hearth) at anchors.center!
    if (metrics.era === 1 && metrics.totalBld <= 4) {
      const hearthKey = isOcean ? 'aoe_o_hearth' : 'aoe_camp_hearth';
      const hx = anc.center[0];
      const hy = anc.center[1] + 4;
      const hearthSp = createAnchoredSprite(PIXI, core, hearthKey, hx, hy, 0.96, 0.80, m.pendingTextures);
      hearthSp.scale.x = Math.abs(hearthSp.scale.x);
      hearthSp.zIndex = hy;
      m.worldObjects.addChild(hearthSp);
      m.hearthSprite = hearthSp;

      const hearthBaseW = getBaseFootprintW(hearthKey, 0.96, 68);
      if (!isOnStoneSurface(hx, hy) && !isNearActiveRoad(hx, hy, 22)) {
        const hRx = hearthBaseW * 0.44;
        addGroundDecalSprite(
          PIXI, decalLayer, isOcean ? decalIsoReefTex : decalIsoDirtTex,
          hx, hy + 1, hRx, hRx * 0.5,
          isOcean ? 0.28 : 0.26, 0xffffff
        );
      }
      tuckForegroundTufts('hearth', 0, hx, hy, hearthBaseW * 0.36, 0.92, { count: 2 });
    } else {
      m.hearthSprite = null;
    }

    // 6. Elevated Hydrothermal Conduit Arches (Ocean only; zero static runtime AO ovals or blocky pads!)
    for (let i = 0; i < aqueductPieces.length; i++) {
      const aq = aqueductPieces[i];
      const aqSc = aq.scale || 0.86;
      const sp = createAnchoredSprite(PIXI, core, aq.key, aq.x, aq.y, aqSc, 0.78, m.pendingTextures);
      sp.scale.x = Math.abs(sp.scale.x);
      sp.zIndex = aq.y;
      m.worldObjects.addChild(sp);

      const aqBaseW = getBaseFootprintW(aq.key, aqSc, 76);
      tuckForegroundTufts('aqueduct', i, aq.x, aq.y, aqBaseW * 0.32, aqSc, { count: 1, slopeDy: isOcean ? 3.5 : -3.5 });
    }

    // 7. Organic Asymmetric Hillside Walls, Dark-Roofed Towers & Grand Gatehouses (baked NW->SE shadows only!)
    for (let i = 0; i < wallPieces.length; i++) {
      const wp = wallPieces[i];
      const wpSc = wp.scale || 0.92;
      const sp = createAnchoredSprite(PIXI, core, wp.key, wp.x, wp.y, wpSc, 0.80, m.pendingTextures);
      sp.scale.x = Math.abs(sp.scale.x);
      sp.zIndex = wp.y;
      m.worldObjects.addChild(sp);

      const isWallNE = wp.key.indexOf('_ne') >= 0;
      const isWallNW = wp.key.indexOf('_nw') >= 0;
      const wHash = hashSlotVar('wall_dec', i, 1);
      const wpFallbackW = wp.kind === 'gate' ? 88 : (wp.kind === 'tower' ? 54 : 60);
      const wpBaseW = getBaseFootprintW(wp.key, wpSc, wpFallbackW);
      // Only square watchtowers on wild grass/seabed get a subtle 2:1 diamond pad (NEVER thin curtain walls or roads!)
      if (wp.kind === 'tower' && !isOnStoneSurface(wp.x, wp.y) && !isNearActiveRoad(wp.x, wp.y, 22)) {
        const twRx = wpBaseW * 0.42;
        addGroundDecalSprite(
          PIXI, decalLayer, isOcean ? decalIsoReefTex : decalIsoDirtTex,
          wp.x, wp.y + 1, twRx, twRx * 0.5,
          lerp(0.24, 0.29, wHash), 0xffffff
        );
      }

      tuckForegroundTufts('wall', i, wp.x, wp.y, wpBaseW * 0.30, wpSc, {
        count: 1,
        slopeDy: isWallNE ? -3.5 : (isWallNW ? 3.5 : 0)
      });

      if (wp.kind === 'tower' || wp.kind === 'gate') {
        m.clickableWalls.push({ x: wp.x, y: wp.y, kind: wp.kind, r: wp.kind === 'gate' ? 30 : 22 });
        m.bloomAnchors.push({
          kind: wp.kind === 'gate' ? 'gate_brazier' : 'tower_brazier',
          x: wp.x,
          y: wp.y - (wp.kind === 'gate' ? 30 : 34) * wpSc,
          scale: (wp.kind === 'gate' ? 0.56 : 0.48) * wpSc,
          baseAlpha: wp.kind === 'gate' ? 0.27 : 0.24,
          phase: i * 1.37
        });
      }
    }

    // 8. All Built Structures & All 3 Permanent Wonders (100% Option-A No-Outline AoE2, unified NW->SE light!)
    const largeFootprintIds = {
      fortress: 1, harbor_wharf: 1, observatory: 1, printing_hall: 1, mansion: 1,
      sun_temple: 1, market: 1, treasury_bank: 1, smelter: 1, glass_foundry: 1,
      steam_boiler: 1, quarry_pit: 1, metal_mine: 1, coal_mine: 1
    };
    const mineIds = { quarry_pit: 1, metal_mine: 1, coal_mine: 1 };

    for (let i = 0; i < structures.length; i++) {
      const st = structures[i];
      const sp = createAnchoredSprite(PIXI, core, st.spriteKey, st.x, st.y, st.scale, 0.83, m.pendingTextures);
      sp.scale.x = Math.abs(sp.scale.x);
      if (st.tint && st.tint !== 0xffffff) sp.tint = st.tint;
      sp.zIndex = st.y;
      m.worldObjects.addChild(sp);

      const isMine = !!mineIds[st.bldId];
      const isHarbor = st.bldId === 'harbor_wharf';
      const fallbackLogicalW = st.isWonder ? 124 : (largeFootprintIds[st.bldId] ? 96 : 68);
      const baseW = getBaseFootprintW(st.spriteKey, st.scale, fallbackLogicalW);
      const hDecAlpha = hashSlotVar('dec_' + st.bldId, i, 1);

      // Layer 1: True 2:1 Isometric Diamond packed-earth / sea-sand foundation pad (AoE2 Blendomatic-style skirt)
      // Stamped STRICTLY ONLY on buildings sitting on natural wild grass/meadow/seabed (NEVER on plazas, Acropolis, quays, or roads!)
      if (!st.isWonder && !isHarbor && !isOnStoneSurface(st.x, st.y) && !isNearActiveRoad(st.x, st.y, 22)) {
        const decTex = isOcean ? decalIsoReefTex : (isMine ? decalIsoScreeTex : decalIsoDirtTex);
        const decRx = baseW * (isMine ? 0.48 : 0.44);
        const decRy = decRx * 0.5;
        const decAlpha = lerp(0.24, 0.31, hDecAlpha);
        addGroundDecalSprite(PIXI, decalLayer, decTex, st.x, st.y + 1, decRx, decRy, decAlpha, 0xffffff);
      }

      // Layer 2: Crisp tiny Foreground Base-Overlap Micro-Tufts & Quarry Limestone/Basalt Pebbles at zIndex = st.y + 1.5!
      tuckForegroundTufts('bld_' + st.bldId, i, st.x, st.y, baseW * 0.38, st.scale, {
        isMine: isMine,
        isWonder: !!st.isWonder,
        isHarbor: isHarbor,
        ashMuted: !!(st.smoke || st.steam)
      });

      if (st.smoke || st.steam) {
        const isFurnace = st.spriteKey.indexOf('furnace') >= 0;
        m.smokeEmitters.push({
          x: st.x + (isOcean ? 8 : 10) * st.scale,
          y: st.y - (isFurnace ? 58 : 44) * st.scale,
          steam: !!st.steam,
          furnace: isFurnace,
          phase: i * 1.43
        });
        m.bloomAnchors.push({
          kind: st.steam ? 'boiler' : 'furnace',
          x: st.x + (isOcean ? 2 : 3) * st.scale,
          y: st.y - (isFurnace ? 22 : 16) * st.scale,
          scale: (isFurnace ? 0.96 : 0.78) * st.scale,
          baseAlpha: st.steam ? 0.24 : 0.30,
          phase: i * 1.71
        });
      }
      if (st.isWonder && st.completed) {
        m.bloomAnchors.push({
          kind: 'wonder',
          x: st.x,
          y: st.y - 36 * st.scale,
          scale: 1.55 * st.scale,
          baseAlpha: 0.30,
          phase: i * 2.13
        });
      }
      if (st.windmill) {
        m.windmillNodes.push({
          x: st.x + 2,
          y: st.y - 36 * st.scale,
          scale: st.scale,
          phase: i * 1.3
        });
      }
    }

    // 9. Living Citizens (@2x HD outline-free AoE2 miniature villager scale ~0.72x!), Wildlife, Caravans & Sailing Boats
    const actors = createLivingActors(metrics, speciesId, anc, roadMap);
    m.actors = actors;
    const citizenTargetH = isOcean ? 11.5 : 12.2;

    for (let i = 0; i < actors.citizens.length; i++) {
      const c = actors.citizens[i];
      const citKey = resolveActorKey(core, c.speciesId, isOcean);
      const sp = createAnchoredSprite(
        PIXI, core, citKey, c.x, c.y,
        { targetH: citizenTargetH }, 0.90, m.pendingTextures,
        { rawKey: c.speciesId, isOcean: isOcean }
      );
      sp.zIndex = c.y;
      m.worldObjects.addChild(sp);
      c.sprite = sp;
    }

    for (let i = 0; i < actors.wildlife.length; i++) {
      const w = actors.wildlife[i];
      const wKey = resolveActorKey(core, w.key, isOcean);
      const sp = createAnchoredSprite(
        PIXI, core, wKey, w.x, w.y,
        { targetH: w.targetH || 13 }, 0.88, m.pendingTextures,
        { rawKey: w.key, isOcean: isOcean, oceanTintFallback: isOcean ? 0x76e8f8 : 0 }
      );
      sp.zIndex = w.y;
      m.worldObjects.addChild(sp);
      w.sprite = sp;
    }

    for (let i = 0; i < actors.caravans.length; i++) {
      const cv = actors.caravans[i];
      const cvKey = resolveActorKey(core, cv.key, isOcean);
      const sp = createAnchoredSprite(
        PIXI, core, cvKey, cv.x, cv.y,
        { targetH: cv.targetH || 17.5 }, 0.88, m.pendingTextures,
        { rawKey: cv.key, isOcean: isOcean, oceanTintFallback: isOcean ? 0x80ecfa : 0 }
      );
      sp.zIndex = cv.y;
      m.worldObjects.addChild(sp);
      cv.sprite = sp;
    }

    for (let i = 0; i < actors.ships.length; i++) {
      const sh = actors.ships[i];
      const shKey = resolveActorKey(core, sh.key, isOcean);
      const sp = createAnchoredSprite(
        PIXI, core, shKey, sh.x, sh.y,
        { targetH: sh.targetH || 24 }, 0.78, m.pendingTextures,
        { rawKey: sh.key, isOcean: isOcean, oceanTintFallback: isOcean ? 0x86f0fc : 0 }
      );
      sp.zIndex = sh.y;
      m.worldObjects.addChild(sp);
      sh.sprite = sp;
    }

    // Replaced by dedicated multi-flock animated sky birds / bioluminescent reef-ray shoals
    m.birdSprite = null;

    // 10. Clean Uncluttered District Micro-Tags
    buildDistrictMicroTags(PIXI, m, state, profile, anc);
  }

  // =========================================================================
  // 12. Per-Frame Living Animation, HD Shadows, Volumetric Light & Atmosphere
  // =========================================================================
  function updateLivingWorld(m, dt, t, seasonProgress) {
    const isOcean = m.isOcean;
    const anc = m.trackAnc || getActiveTrackAnchors(m, isOcean);

    // Resolve any asynchronously loaded textures cleanly
    if (m.pendingTextures && m.pendingTextures.length > 0) {
      for (let i = m.pendingTextures.length - 1; i >= 0; i--) {
        const pt = m.pendingTextures[i];
        const resolvedKey = pt.rawKey ? resolveActorKey(m.core, pt.rawKey, pt.isOcean) : pt.key;
        const tex = m.core.assets.getTexture(resolvedKey);
        if (tex && tex.baseTexture && tex.baseTexture.valid) {
          pt.sprite.texture = tex;
          const prevSign = pt.sprite.scale.x < 0 ? -1 : 1;
          pt.apply(tex, resolvedKey);
          pt.sprite.scale.x = Math.abs(pt.sprite.scale.x) * prevSign;
          m.pendingTextures.splice(i, 1);
        }
      }
    }

    // 1. Dual-frequency organic canopy / kelp current sway (skew.x + subtle scale.y breathing)
    const primaryFreq = isOcean ? 1.48 : 1.15;
    const secondaryFreq = isOcean ? 2.85 : 2.45;
    const breathRatio = isOcean ? 0.56 : 0.42;
    for (let i = 0; i < m.swayTreeNodes.length; i++) {
      const tn = m.swayTreeNodes[i];
      const sp = tn.sprite;
      const spatial = tn.spatial || 0;
      const w1 = Math.sin(t * primaryFreq + tn.phase + spatial);
      const w2 = Math.sin(t * secondaryFreq + tn.phase * 1.55 - spatial * 0.65);
      const swaySkew = (w1 * 0.74 + w2 * 0.26) * tn.amp;
      sp.skew.x = swaySkew;
      const baseSy = sp._baseScaleY || Math.abs(sp.scale.y) || 1;
      sp.scale.y = baseSy * (1.0 + (w1 * 0.65 - w2 * 0.35) * (tn.amp * breathRatio));
    }

    // 2. Smooth subpixel moving actors + crisp grounded contact shadows (y + 1, alpha = 0.34) & ship wakes
    const shadowPool = m.actorShadowPool || [];
    const shadowGfx = m.actorShadowGfx;
    shadowGfx.clear();
    const actorAoTint = isOcean ? 0x031828 : 0x1e180e;
    let shadowIdx = 0;

    function assignActorShadow(x, y, scaleX, scaleY, alpha) {
      if (shadowIdx >= shadowPool.length) return;
      const sp = shadowPool[shadowIdx++];
      sp.visible = true;
      sp.tint = actorAoTint;
      sp.position.set(x, y);
      sp.scale.set(scaleX, scaleY);
      sp.alpha = alpha;
    }

    const actors = m.actors;
    if (actors) {
      const citShSx = isOcean ? 0.28 : 0.24;
      const citShSy = isOcean ? 0.13 : 0.11;
      for (let i = 0; i < actors.citizens.length; i++) {
        const c = actors.citizens[i];
        const prevX = c.x;
        if (c.mode === 'orbit') {
          c.ang += c.speed * dt;
          c.x = c.homeX + Math.cos(c.ang) * c.orbitRx;
          c.y = c.homeY + Math.sin(c.ang) * c.orbitRy;
        } else {
          c.u += c.dir * c.speed * dt;
          if (c.u >= 0.96) { c.u = 0.96; c.dir = -1; }
          else if (c.u <= 0.04) { c.u = 0.04; c.dir = 1; }
          const pos = samplePolyline(c.pts, c.u);
          c.x = pos.x + c.laneOff;
          c.y = pos.y + c.laneOff * 0.42;
        }

        const bob = Math.abs(Math.sin(t * 7.6 + c.bobPhase)) * 1.0;
        if (c.sprite) {
          c.sprite.position.set(c.x, c.y - bob);
          const magX = Math.abs(c.sprite.scale.x);
          if (Math.abs(c.x - prevX) > 0.005) c.flipX = c.x < prevX;
          c.sprite.scale.x = c.flipX ? -magX : magX;
          c.sprite.zIndex = c.y;
        }
        const bobScale = 1.0 - bob * 0.06;
        assignActorShadow(c.x + 0.8, c.y + 1.0, citShSx * bobScale, citShSy * bobScale, 0.34 * bobScale);
      }

      for (let i = 0; i < actors.wildlife.length; i++) {
        const w = actors.wildlife[i];
        const prevX = w.x;
        w.ang += w.speed * dt;
        w.x = w.homeX + Math.cos(w.ang) * w.rx;
        w.y = w.homeY + Math.sin(w.ang * 1.3) * w.ry;
        const bob = w.isJelly ? Math.sin(t * 2.6 + w.phase) * 2.6 : Math.abs(Math.sin(t * 5.2 + w.phase)) * 0.8;
        if (w.sprite) {
          w.sprite.position.set(w.x, w.y - bob);
          const magX = Math.abs(w.sprite.scale.x);
          if (Math.abs(w.x - prevX) > 0.005) w.sprite.scale.x = (w.x < prevX) ? -magX : magX;
          w.sprite.zIndex = w.y;
        }
        assignActorShadow(w.x + 0.8, w.y + 1.0, 0.26, 0.12, w.isJelly ? 0.22 : 0.34);
      }

      for (let i = 0; i < actors.caravans.length; i++) {
        const cv = actors.caravans[i];
        const prevX = cv.x;
        cv.u += cv.dir * cv.speed * dt;
        if (cv.u >= 0.94) { cv.u = 0.94; cv.dir = -1; }
        else if (cv.u <= 0.06) { cv.u = 0.06; cv.dir = 1; }
        const pos = samplePolyline(cv.pts, cv.u);
        cv.x = pos.x;
        cv.y = pos.y;
        const bounce = Math.sin(t * 8.5 + i) * 0.6;
        if (cv.sprite) {
          cv.sprite.position.set(cv.x, cv.y - bounce);
          const magX = Math.abs(cv.sprite.scale.x);
          if (Math.abs(cv.x - prevX) > 0.005) cv.sprite.scale.x = (cv.x < prevX) ? -magX : magX;
          cv.sprite.zIndex = cv.y;
        }
        assignActorShadow(cv.x + 1.2, cv.y + 1.0, 0.44, 0.19, 0.34);
      }

      for (let i = 0; i < actors.ships.length; i++) {
        const sh = actors.ships[i];
        const prevX = sh.x;
        sh.u += sh.dir * sh.speed * dt;
        if (sh.u >= 0.92) { sh.u = 0.92; sh.dir = -1; }
        else if (sh.u <= 0.08) { sh.u = 0.08; sh.dir = 1; }
        const sp = samplePolyline(sh.pts, sh.u);
        sh.x = sp.x;
        sh.y = sp.y;
        const rock = Math.sin(t * 2.8 + sh.phase) * 1.1;
        if (sh.sprite) {
          sh.sprite.position.set(sh.x, sh.y + rock);
          const magX = Math.abs(sh.sprite.scale.x);
          if (Math.abs(sh.x - prevX) > 0.005) sh.sprite.scale.x = (sh.x < prevX) ? -magX : magX;
          sh.sprite.zIndex = sh.y;
        }
        assignActorShadow(sh.x + 1.0, sh.y + 2.2, 0.42, 0.16, isOcean ? 0.28 : 0.24);
        const wakePulse = Math.sin(t * 3.4 + i * 1.7);
        const wakeCol = isOcean ? 0x67e8f9 : 0xe0f7fa;
        shadowGfx.lineStyle(1.1, wakeCol, 0.42);
        shadowGfx.drawEllipse(sh.x, sh.y + 4.0, 12.2 + wakePulse * 1.8, 3.6);
        shadowGfx.lineStyle(0.8, isOcean ? 0xa5f3fc : 0xffffff, 0.22);
        shadowGfx.drawEllipse(sh.x, sh.y + 4.4, 16.5 + wakePulse * 2.6, 4.9);
        shadowGfx.lineStyle(0);
      }
    }
    for (let i = shadowIdx; i < shadowPool.length; i++) {
      shadowPool[i].visible = false;
    }

    // 3. Farm Wheat / Kelp Wind-Wave Light Ripple (active when farmRevealRatio > 0.1)
    const farmRipples = m.farmRippleSprites || [];
    const fr = m.metrics ? m.metrics.farmRevealRatio : 0;
    if (farmRipples.length > 0) {
      if (fr > 0.1 && anc.farmZone) {
        const fz = anc.farmZone;
        const fCx = lerp(anc.center[0] - 120, fz.cx, fr);
        const fCy = lerp(anc.center[1] + 70, fz.cy, fr);
        const fRx = fz.rx * lerp(0.42, 0.88, fr);
        const fRy = fz.ry * lerp(0.42, 0.86, fr);
        const revealFade = smoothstep(0.10, 0.42, fr);
        const rippleTint = isOcean ? 0x5eead4 : 0xfef3c7;
        for (let i = 0; i < farmRipples.length; i++) {
          const rsp = farmRipples[i];
          const u = (t * 0.13 + i / farmRipples.length) % 1.0;
          const travel = (u - 0.5) * 2.0;
          const env = Math.sin(u * Math.PI);
          rsp.visible = true;
          rsp.tint = rippleTint;
          rsp.rotation = -0.4636; // exact 2:1 isometric diagonal furrow axis
          rsp.position.set(fCx + travel * fRx * 0.36, fCy + travel * fRy * 0.62);
          rsp.scale.set((fRx * 1.12) / 64, (fRy * 0.25) / 64);
          rsp.alpha = (0.056 + 0.014 * Math.sin(t * 0.9 + i * 2.1)) * env * revealFade;
        }
      } else {
        for (let i = 0; i < farmRipples.length; i++) {
          farmRipples[i].visible = false;
        }
      }
    }

    // 4. Slow Diagonal Drifting Valley Cloud Shadows (NW -> SE across 1280x720 valley)
    const cloudList = m.cloudShadowSprites || [];
    const cloudTint = isOcean ? 0x03111f : 0x182638;
    const wrapW = WORLD_W + 640;
    const wrapH = WORLD_H + 440;
    for (let i = 0; i < cloudList.length; i++) {
      const entry = cloudList[i];
      const sp = entry.sprite;
      const cfg = entry.cfg;
      const rawX = cfg.ox + t * cfg.speed * 0.84;
      const rawY = cfg.oy + t * cfg.speed * 0.54;
      const cx = ((rawX + 320) % wrapW + wrapW) % wrapW - 320;
      const cy = ((rawY + 220) % wrapH + wrapH) % wrapH - 220;
      const fadeX = smoothstep(-320, -40, cx) * (1.0 - smoothstep(WORLD_W + 40, WORLD_W + 320, cx));
      const fadeY = smoothstep(-220, -30, cy) * (1.0 - smoothstep(WORLD_H + 30, WORLD_H + 220, cy));
      const breath = 0.92 + 0.08 * Math.sin(t * 0.22 + cfg.phase);
      sp.position.set(cx, cy);
      sp.tint = cloudTint;
      sp.alpha = cfg.alpha * breath * fadeX * fadeY;
    }

    // 5. Soft Diagonal Volumetric Tyndall Sunbeams (NW -> SE, ADD blend, 100% Ocean purity!)
    const sunbeams = m.sunbeamSprites || [];
    const beamTint = isOcean ? 0x6ee7f7 : 0xfff0c8;
    const beamRot = isOcean ? -0.42 : -0.56;
    for (let i = 0; i < sunbeams.length; i++) {
      const entry = sunbeams[i];
      const sp = entry.sprite;
      const cfg = entry.cfg;
      const sway = Math.sin(t * cfg.speed + cfg.phase) * cfg.sway;
      const breath = 0.78 + 0.22 * Math.sin(t * (cfg.speed * 1.35) + cfg.phase * 1.4);
      sp.tint = beamTint;
      sp.rotation = beamRot;
      sp.position.set(cfg.bx + sway, cfg.by + sway * 0.18);
      sp.alpha = cfg.baseAlpha * breath;
    }

    // 5b. Ocean Live Underwater Caustic Veil OVER buildings & seabed (100% hidden & zero cost on Land!)
    if (m.oceanCausticOverlay) {
      if (isOcean) {
        m.oceanCausticOverlay.visible = true;
        const cA = m.oceanCausticA;
        const cB = m.oceanCausticB;
        if (cA) {
          if (cA.tilePosition) {
            const pAx = 256 * 1.35;
            const pAy = 256 * 0.82;
            cA.tilePosition.x = ((t * 14.5 + Math.sin(t * 0.42) * 18) % pAx + pAx) % pAx;
            cA.tilePosition.y = ((t * 9.2 + Math.cos(t * 0.36) * 12) % pAy + pAy) % pAy;
          } else {
            cA.position.set(-80 + Math.sin(t * 0.32) * 44, -60 + Math.cos(t * 0.26) * 28);
          }
          cA.alpha = 0.058 + 0.009 * Math.sin(t * 0.85);
        }
        if (cB) {
          if (cB.tilePosition) {
            const pBx = 256 * 1.85;
            const pBy = 256 * 1.12;
            cB.tilePosition.x = ((-t * 10.8 + Math.cos(t * 0.38 + 1.4) * 16) % pBx + pBx) % pBx;
            cB.tilePosition.y = ((t * 12.6 + Math.sin(t * 0.31 + 0.9) * 14) % pBy + pBy) % pBy;
          } else {
            cB.position.set(-80 + Math.cos(t * 0.28 + 1.1) * 40, -60 + Math.sin(t * 0.24 + 0.8) * 26);
          }
          cB.alpha = 0.048 + 0.008 * Math.cos(t * 0.72 + 1.1);
        }
      } else {
        m.oceanCausticOverlay.visible = false;
      }
    }

    // 6. High-Altitude Soaring Bird Flocks + Ground Shadows (Land) / Deep-Sea Reef-Ray Shoals (Ocean)
    const birdGfx = m.birdFlockGfx;
    const birdShadows = m.birdShadowSprites || [];
    const birdOceanGlows = m.birdOceanGlows || [];
    const flocks = m.birdFlocks || [];
    if (birdGfx) {
      birdGfx.clear();
      let bIdx = 0;
      for (let f = 0; f < flocks.length; f++) {
        const fl = flocks[f];
        const speedMul = isOcean ? 0.62 : 1.0;
        const wrapped = ((fl.startX + t * fl.vx * speedMul + 140) % fl.spanX + fl.spanX) % fl.spanX;
        const leadX = wrapped - 140;
        const frac = wrapped / fl.spanX;
        const leadY = fl.startY + (frac - 0.5) * fl.vy * 14 + Math.sin(t * fl.waveFreq + fl.phase) * fl.waveAmp;

        for (let j = 0; j < fl.members.length; j++) {
          const mem = fl.members[j];
          const bx = leadX + mem.dx + Math.sin(t * 1.1 + mem.phase) * 2.4;
          const by = leadY + mem.dy + Math.cos(t * 0.95 + mem.phase) * 2.0;
          const edgeAlpha = smoothstep(-115, 25, bx) * (1.0 - smoothstep(WORLD_W - 25, WORLD_W + 115, bx));
          const shSp = birdShadows[bIdx];
          const glowSp = birdOceanGlows[bIdx];
          bIdx++;

          if (edgeAlpha <= 0.01) {
            if (shSp) shSp.visible = false;
            if (glowSp) glowSp.visible = false;
            continue;
          }

          if (isOcean) {
            // Translucent bioluminescent reef-rays & glowing jellyfish shoals (100% pure cyan/aqua!)
            const pulse = 0.5 + 0.5 * Math.sin(t * 2.8 + mem.phase);
            const sz = mem.size * 6.4;
            if (mem.isJelly) {
              // Translucent luminous jellyfish bell + flowing cyan filaments
              const bellH = sz * (0.58 + 0.14 * pulse);
              birdGfx.beginFill(0x67e8f9, 0.42 * edgeAlpha);
              birdGfx.drawEllipse(bx, by, sz * 0.56, bellH * 0.52);
              birdGfx.endFill();
              birdGfx.beginFill(0xa5f3fc, 0.60 * edgeAlpha);
              birdGfx.drawEllipse(bx + 0.6, by - bellH * 0.12, sz * 0.28, bellH * 0.24);
              birdGfx.endFill();
              birdGfx.lineStyle(0.85, 0x5eead4, 0.46 * edgeAlpha);
              for (let tr = -1; tr <= 1; tr++) {
                const sw = Math.sin(t * 4.2 + mem.phase + tr) * 2.2;
                birdGfx.moveTo(bx + tr * 1.8, by + bellH * 0.35);
                birdGfx.quadraticCurveTo(bx - sz * 0.45 + tr * 1.4, by + bellH * 0.55 + sw, bx - sz * 1.15, by + bellH * 0.4 + sw * 0.7);
              }
              birdGfx.lineStyle(0);
            } else {
              // Graceful undulating diamond reef-ray silhouette gliding smoothly right-upward
              const und = Math.sin(t * 3.2 + mem.phase) * sz * 0.22;
              birdGfx.beginFill(0x67e8f9, 0.46 * edgeAlpha);
              birdGfx.moveTo(bx + sz * 0.85, by - sz * 0.14);
              birdGfx.lineTo(bx - sz * 0.05, by - sz * 0.78 + und);
              birdGfx.lineTo(bx - sz * 0.68, by + sz * 0.12);
              birdGfx.lineTo(bx + sz * 0.05, by + sz * 0.68 - und * 0.8);
              birdGfx.closePath();
              birdGfx.endFill();

              birdGfx.beginFill(0xa5f3fc, 0.62 * edgeAlpha);
              birdGfx.drawEllipse(bx + sz * 0.12, by - sz * 0.04, sz * 0.36, sz * 0.16);
              birdGfx.endFill();

              birdGfx.lineStyle(0.95, 0x5eead4, 0.48 * edgeAlpha);
              birdGfx.moveTo(bx - sz * 0.64, by + sz * 0.11);
              birdGfx.quadraticCurveTo(bx - sz * 1.18, by + sz * 0.24 + und * 0.6, bx - sz * 1.65, by + sz * 0.28 - und * 0.4);
              birdGfx.lineStyle(0);
            }

            if (glowSp) {
              glowSp.visible = true;
              glowSp.tint = mem.isJelly ? 0x5eead4 : 0x67e8f9;
              glowSp.position.set(bx, by);
              glowSp.scale.set(0.38 * mem.size, 0.28 * mem.size);
              glowSp.alpha = (0.18 + 0.08 * pulse) * edgeAlpha;
            }
            if (shSp) {
              shSp.visible = true;
              shSp.tint = 0x04121d;
              shSp.position.set(bx + 18, by + 26);
              shSp.scale.set(0.28 * mem.size, 0.14 * mem.size);
              shSp.alpha = 0.19 * edgeAlpha;
            }
          } else {
            // Land: delicate animated wing-flapping soaring birds + gliding ground shadow across hills & rooftops!
            const glideEnv = 0.55 + 0.45 * Math.sin(t * 0.85 + mem.phase);
            const flap = Math.sin(t * mem.flapFreq + mem.phase) * glideEnv;
            const sz = mem.size * 5.2;
            const bodyY = by + flap * 0.65;

            // Subtle crisp dark-slate wing silhouette
            birdGfx.lineStyle(1.35 * mem.size, 0x262c38, 0.82 * edgeAlpha);
            birdGfx.moveTo(bx - sz * 0.96, by - sz * (0.44 + flap * 0.48));
            birdGfx.quadraticCurveTo(bx - sz * 0.36, by - sz * (0.36 + flap * 0.20), bx, bodyY);
            birdGfx.quadraticCurveTo(bx + sz * 0.40, by - sz * (0.28 + flap * 0.16), bx + sz * 0.92, by - sz * (0.32 + flap * 0.44));
            // Delicate sunlit upper wing gleam
            birdGfx.lineStyle(0.75 * mem.size, 0xfef3c7, 0.42 * edgeAlpha);
            birdGfx.moveTo(bx - sz * 0.65, by - sz * (0.38 + flap * 0.34) - 0.6);
            birdGfx.quadraticCurveTo(bx, bodyY - 0.8, bx + sz * 0.62, by - sz * (0.28 + flap * 0.30) - 0.6);
            birdGfx.lineStyle(0);

            if (glowSp) glowSp.visible = false;
            if (shSp) {
              shSp.visible = true;
              shSp.tint = 0x16110a;
              shSp.position.set(bx + 36, by + 48);
              shSp.scale.set((0.23 - flap * 0.03) * mem.size, 0.10 * mem.size);
              shSp.alpha = 0.16 * edgeAlpha;
            }
          }
        }
      }
    }

    // 7. Dynamic Waterfall Mist & Plunge Spray (softCloudTex puffs + softGlowTex shimmers + smooth droplets)
    const wfX = anc.waterfall[0];
    const wfY = anc.waterfall[1];
    const wfPuffs = m.waterfallMistSprites || [];
    for (let i = 0; i < wfPuffs.length; i++) {
      const sp = wfPuffs[i];
      const life = (t * (isOcean ? 0.34 : 0.42) + i / wfPuffs.length) % 1.0;
      const spread = ((i * 37) % 100) / 100 - 0.5; // -0.5 .. +0.5
      const driftX = spread * (28 + life * 42) + Math.sin(t * 1.4 + i * 1.7) * 5.5;
      const riseY = isOcean ? (26 - life * 58) : (26 - life * 32 + Math.sin(life * Math.PI) * 5);
      const env = Math.sin(life * Math.PI);
      const sc = isOcean ? (0.16 + life * 0.28) : (0.18 + life * 0.36);
      sp.position.set(wfX + driftX, wfY + riseY);
      sp.scale.set(sc * 1.18, sc * 0.88);
      sp.rotation = spread * 0.8 + life * 0.45;
      sp.tint = isOcean ? (i % 2 === 0 ? 0x67e8f9 : 0x38bdf8) : (i % 2 === 0 ? 0xf0f9ff : 0xe0f2fe);
      sp.alpha = env * (isOcean ? 0.27 : 0.34);
    }

    const wfShimmers = m.waterfallShimmerSprites || [];
    for (let i = 0; i < wfShimmers.length; i++) {
      const sp = wfShimmers[i];
      const life = (t * (isOcean ? 0.46 : 0.62) + i / wfShimmers.length) % 1.0;
      const env = Math.sin(life * Math.PI);
      const lane = (((i * 29) % 100) / 100 - 0.5) * 44;
      if (isOcean) {
        // Bioluminescent cyan hydrothermal micro-particles ascending from cascade & basin
        const px = wfX + lane + Math.sin(t * 2.4 + i * 1.9) * 7.5;
        const py = wfY + 30 - life * 72;
        const sc = 0.14 + (1.0 - life) * 0.12;
        sp.position.set(px, py);
        sp.scale.set(sc, sc);
        sp.tint = i % 2 === 0 ? 0x67e8f9 : 0x5eead4;
        sp.alpha = env * 0.44;
      } else {
        // Subtle sunlit mist shimmer dancing over plunge basin
        const px = wfX + lane * 1.15 + Math.sin(t * 1.9 + i * 2.1) * 4.5;
        const py = wfY + 24 - life * 24;
        const sc = 0.26 + life * 0.20;
        sp.position.set(px, py);
        sp.scale.set(sc, sc * 0.72);
        sp.tint = 0xf0f9ff;
        sp.alpha = env * 0.24;
      }
    }

    // 8. Restrained Soft Additive Bloom (hearth, kilns/foundries/furnaces/boilers, Wonders, braziers/beacons)
    const hearthPulse = 0.5 + 0.5 * Math.sin(t * 6.2);
    const stokeBoost = clamp(m.hearthStokeTimer, 0, 1);
    if (m.hearthStokeTimer > 0) m.hearthStokeTimer = Math.max(0, m.hearthStokeTimer - dt * 0.45);

    const bloomPool = m.bloomSprites || [];
    let bloomIdx = 0;

    function assignBloom(x, y, sx, sy, alpha, tint) {
      if (bloomIdx >= bloomPool.length) return;
      const sp = bloomPool[bloomIdx++];
      sp.visible = true;
      sp.position.set(x, y);
      sp.scale.set(sx, sy);
      sp.alpha = clamp(alpha, 0, 0.75);
      sp.tint = tint;
    }

    if (m.hearthSprite || stokeBoost > 0.01) {
      const hx = anc.center[0] + (isOcean ? 0 : 4);
      const hy = anc.center[1] - (isOcean ? 4 : 1);
      const outerTint = isOcean ? 0x22d3ee : 0xffb347;
      const coreTint = isOcean ? 0x67e8f9 : 0xffe082;
      const outerScale = 1.25 + hearthPulse * 0.14 + stokeBoost * 0.42;
      const coreScale = 0.62 + hearthPulse * 0.08 + stokeBoost * 0.22;
      assignBloom(hx, hy + 1, outerScale, outerScale * 0.68, 0.26 + hearthPulse * 0.08 + stokeBoost * 0.20, outerTint);
      assignBloom(hx, hy - 1, coreScale, coreScale * 0.76, 0.28 + hearthPulse * 0.10 + stokeBoost * 0.18, coreTint);
    }

    const bAnchors = m.bloomAnchors || [];
    for (let i = 0; i < bAnchors.length; i++) {
      const ba = bAnchors[i];
      if (ba.kind === 'wonder') {
        const pulse = 0.5 + 0.5 * Math.sin(t * 2.1 + ba.phase);
        const sc = ba.scale * (0.94 + pulse * 0.12);
        assignBloom(ba.x, ba.y, sc, sc * 0.72, ba.baseAlpha * (0.80 + pulse * 0.28), isOcean ? 0x67e8f9 : 0xffe082);
      } else if (ba.kind === 'furnace' || ba.kind === 'boiler') {
        const flicker = 0.5 + 0.5 * Math.sin(t * (ba.kind === 'boiler' ? 3.2 : 5.4) + ba.phase);
        const sc = ba.scale * (0.92 + flicker * 0.14);
        const tint = isOcean ? (ba.kind === 'boiler' ? 0x5eead4 : 0x22d3ee) : (ba.kind === 'boiler' ? 0xffe082 : 0xffb347);
        assignBloom(ba.x, ba.y, sc, sc * 0.76, ba.baseAlpha * (0.80 + flicker * 0.28), tint);
      } else {
        // Watchtower / gatehouse brazier (Land) or rhythmic Ocean sonar beacon
        const pulse = isOcean
          ? Math.pow(0.5 + 0.5 * Math.sin(t * 2.4 + ba.phase), 2.0)
          : (0.5 + 0.5 * Math.sin(t * 6.8 + ba.phase));
        const sc = ba.scale * (0.90 + pulse * 0.18);
        const tint = isOcean ? (ba.kind === 'gate_brazier' ? 0x67e8f9 : 0x22d3ee) : 0xffb347;
        assignBloom(ba.x, ba.y, sc, sc * 0.85, ba.baseAlpha * (0.76 + pulse * 0.34), tint);
      }
    }
    for (let i = bloomIdx; i < bloomPool.length; i++) {
      bloomPool[i].visible = false;
    }

    // 9. Silky Rising Chimney Smoke, Hearth Woodsmoke & Hydrothermal Vent Plumes (softCloudTex pool)
    const smokePool = m.smokeSprites || [];
    let smokeIdx = 0;

    function assignSmokePuff(x, y, scaleX, scaleY, rot, alpha, tint) {
      if (smokeIdx >= smokePool.length) return;
      const sp = smokePool[smokeIdx++];
      sp.visible = true;
      sp.position.set(x, y);
      sp.scale.set(scaleX, scaleY);
      sp.rotation = rot;
      sp.alpha = alpha;
      sp.tint = tint;
    }

    if (!isOcean && (m.hearthSprite || stokeBoost > 0.01)) {
      const hx = anc.center[0] + 4;
      const hy = anc.center[1] - 4;
      const puffCount = 6;
      for (let s = 0; s < puffCount; s++) {
        const life = (t * 0.26 + s / puffCount) % 1.0;
        const fadeIn = Math.min(1.0, life * 4.2);
        const fadeOut = Math.pow(1.0 - life, 1.3);
        const sx = hx + life * 16 + Math.sin(t * 1.4 + s * 1.9) * 3.8;
        const sy = hy - 8 - life * 42;
        const sc = 0.08 + life * 0.20;
        assignSmokePuff(sx, sy, sc * 1.15, sc * 0.92, s * 0.9 + life * 0.8, fadeIn * fadeOut * (0.34 + stokeBoost * 0.10), 0xa89f92);
      }
    }

    for (let i = 0; i < m.smokeEmitters.length; i++) {
      const em = m.smokeEmitters[i];
      const count = em.steam ? 6 : 5;
      for (let k = 0; k < count; k++) {
        const life = (t * (em.steam ? 0.44 : 0.31) + k / count + em.phase) % 1.0;
        const fadeIn = Math.min(1.0, life * 4.5);
        const fadeOut = Math.pow(1.0 - life, 1.25);
        const px = em.x + life * (isOcean ? 6 : 20) + Math.sin(t * 1.9 + k * 2.1 + em.phase) * 3.2;
        const py = em.y - life * (em.steam ? 42 : 38);
        const sc = (em.steam ? 0.095 : 0.09) + life * (em.steam ? 0.26 : 0.23);
        const tint = isOcean
          ? (em.steam ? 0x5eead4 : 0x38bdf8)
          : (em.steam ? 0xedf5fc : 0x988f84);
        const peakAlpha = isOcean ? (em.steam ? 0.30 : 0.26) : (em.steam ? 0.40 : 0.36);
        assignSmokePuff(px, py, sc * 1.16, sc * 0.90, em.phase + k * 0.7 + life * 0.75, fadeIn * fadeOut * peakAlpha, tint);
      }
    }
    for (let i = smokeIdx; i < smokePool.length; i++) {
      smokePool[i].visible = false;
    }

    // 10. Crisp Antialiased Micro-FX (Fine Cascade Wisps, Smooth River Glints, Rising Embers/Bubbles, Motes)
    const fx = m.ambientFxGfx;
    fx.clear();

    // A. Delicate Waterfall Cascade Foam Wisps & Fine Plunge Spray / Ocean Hydrothermal Bubbles
    for (let i = 0; i < 12; i++) {
      const fall = (t * (isOcean ? 0.72 : 0.92) + i * 0.0833) % 1.0;
      const sx = wfX - 24 + ((i * 19) % 48) + Math.sin(t * 2.1 + i) * 1.2;
      const sy = wfY - 38 + fall * 64;
      const col = isOcean ? (i % 2 === 0 ? 0x99f6e4 : 0x38bdf8) : (i % 2 === 0 ? 0xffffff : 0xe0f2fe);
      const alpha = Math.sin(fall * Math.PI) * (isOcean ? 0.22 : 0.20);
      fx.beginFill(col, alpha);
      fx.drawEllipse(sx, sy, 0.75, 4.2);
      fx.endFill();
    }
    if (isOcean) {
      // Rising translucent cyan hydrothermal bubbles from cascade plunge pool (ZERO warm tint!)
      for (let i = 0; i < 14; i++) {
        const life = (t * 0.48 + i * 0.0714) % 1.0;
        const bx = wfX - 26 + ((i * 23) % 52) + Math.sin(t * 2.8 + i * 1.7) * 5.2;
        const by = wfY + 28 - life * 54;
        const rad = 1.0 + (i % 3) * 0.55;
        const a = Math.sin(life * Math.PI) * 0.56;
        fx.lineStyle(0.75, i % 2 === 0 ? 0xa5f3fc : 0x67e8f9, a);
        fx.beginFill(0x22d3ee, a * 0.24);
        fx.drawCircle(bx, by, rad);
        fx.endFill();
      }
      fx.lineStyle(0);
    } else {
      // Fine shimmering cascade splash droplets arching gracefully from the plunge basin
      for (let i = 0; i < 12; i++) {
        const life = (t * 0.85 + i * 0.0833) % 1.0;
        const dir = ((i % 7) - 3) * 0.35;
        const dx = wfX + dir * 24 + dir * life * 20;
        const dy = wfY + 26 - Math.sin(life * Math.PI) * (12 + (i % 3) * 4);
        const a = Math.sin(life * Math.PI) * 0.44;
        fx.beginFill(i % 2 === 0 ? 0xffffff : 0xe0f2fe, a);
        fx.drawCircle(dx, dy, 0.72 + (1.0 - life) * 0.48);
        fx.endFill();
      }
    }

    // B. Subtle Translucent Elliptical River Glints gliding down anchors.riverSpline (skipping bridge deck)
    const spline = anc.riverSpline || [];
    const brX = anc.bridge[0];
    const brY = anc.bridge[1];
    if (spline.length >= 2) {
      for (let i = 0; i < 24; i++) {
        const u = ((i * 0.0417) + t * 0.015) % 1.0;
        const p = samplePolyline(spline, u);
        if (m.metrics && m.metrics.bridgeRevealed && Math.hypot((p.x - brX) * 0.65, p.y - brY) < 42) {
          continue; // hide water sparkle underneath stone bridge deck
        }
        const off = Math.sin(i * 6.7 + t * 0.68) * 20;
        const blink = 0.5 + 0.5 * Math.sin(t * 3.1 + i * 2.1);
        if (blink > 0.42) {
          const k = Math.pow((blink - 0.42) / 0.58, 1.6);
          const gx = p.x + off;
          const gy = p.y;
          const rx = 3.2 + k * 2.0;
          const ry = 0.68 + k * 0.25;
          fx.beginFill(isOcean ? 0x67e8f9 : 0xe0f7fa, k * (isOcean ? 0.26 : 0.30));
          fx.drawEllipse(gx, gy, rx, ry);
          fx.endFill();
          fx.beginFill(isOcean ? 0xa5f3fc : 0xffffff, k * (isOcean ? 0.46 : 0.54));
          fx.drawEllipse(gx, gy, rx * 0.50, ry * 0.58);
          fx.endFill();
        }
      }
    }

    // C. Central Camp Hearth Rising Embers (Land) / Bioluminescent Bubble Beads (Ocean)
    if (m.hearthSprite || stokeBoost > 0.01) {
      const hx = anc.center[0] + (isOcean ? 0 : 4);
      const hy = anc.center[1] - (isOcean ? 4 : 1);
      if (isOcean) {
        // Pure cyan hydrothermal rising bubbles (ZERO fire!)
        for (let b = 0; b < 10; b++) {
          const life = (t * 0.50 + b * 0.10) % 1.0;
          const bx = hx + Math.sin(t * 2.8 + b * 2.1) * (3 + life * 7.5);
          const by = hy - 3 - life * 36;
          const r = b % 3 === 0 ? 1.85 : 1.2;
          const a = Math.sin(life * Math.PI) * (0.72 + stokeBoost * 0.22);
          fx.lineStyle(0.75, b % 2 === 0 ? 0xa5f3fc : 0x67e8f9, a);
          fx.beginFill(0x22d3ee, a * 0.35);
          fx.drawCircle(bx, by, r);
          fx.endFill();
        }
        fx.lineStyle(0);
      } else {
        // Crisp warm golden-amber rising spark embers
        for (let e = 0; e < 8; e++) {
          const life = (t * 0.84 + e * 0.125) % 1.0;
          const ex = hx + Math.sin(t * 3.8 + e * 2.3) * (2.2 + life * 5.8) + life * 4.0;
          const ey = hy - 5 - life * 30;
          const a = Math.sin(life * Math.PI) * (0.85 + stokeBoost * 0.15);
          fx.beginFill(e % 2 === 0 ? 0xffe082 : 0xffb347, a);
          fx.drawCircle(ex, ey, 1.0 + (1.0 - life) * 0.45);
          fx.endFill();
        }
      }
    }

    // D. Active Chimney Embers (Land smelters/furnaces) & Hydrothermal Bubble Beads (Ocean)
    for (let i = 0; i < m.smokeEmitters.length; i++) {
      const em = m.smokeEmitters[i];
      if (isOcean) {
        for (let k = 0; k < 3; k++) {
          const life = (t * 0.56 + k * 0.333 + em.phase) % 1.0;
          const bx = em.x + Math.sin(t * 2.6 + k * 2.3 + em.phase) * 3.4;
          const by = em.y - life * 36;
          fx.beginFill(k % 2 === 0 ? 0xa5f3fc : 0x5eead4, Math.sin(life * Math.PI) * 0.68);
          fx.drawCircle(bx, by, 1.15);
          fx.endFill();
        }
      } else if (!em.steam) {
        for (let k = 0; k < 2; k++) {
          const life = (t * 0.72 + k * 0.5 + em.phase) % 1.0;
          const ex = em.x + life * 10 + Math.sin(t * 3.4 + k * 2.7 + em.phase) * 2.8;
          const ey = em.y - life * 26;
          fx.beginFill(k % 2 === 0 ? 0xffe082 : 0xffb347, Math.sin(life * Math.PI) * 0.76);
          fx.drawCircle(ex, ey, 0.95);
          fx.endFill();
        }
      }
    }

    // E. Subtle Windmill Breeze Glints (Land) / Tidal Turbine Cyan Pulses (Ocean)
    for (let i = 0; i < m.windmillNodes.length; i++) {
      const wn = m.windmillNodes[i];
      const ang = t * (isOcean ? 1.8 : 1.35) + wn.phase;
      if (isOcean) {
        const pulse = 0.5 + 0.5 * Math.sin(ang * 2);
        fx.beginFill(0x67e8f9, 0.14 + pulse * 0.12);
        fx.drawCircle(wn.x, wn.y, 6.5 + pulse * 2.8);
        fx.endFill();
        const bx = wn.x + Math.cos(ang) * 11;
        const by = wn.y + Math.sin(ang) * 11;
        fx.beginFill(0xa5f3fc, 0.56);
        fx.drawCircle(bx, by, 1.45);
        fx.endFill();
      } else {
        const gx = wn.x + Math.cos(ang) * 14 * wn.scale;
        const gy = wn.y + Math.sin(ang) * 14 * wn.scale;
        fx.beginFill(0xfffbeb, 0.40);
        fx.drawCircle(gx, gy, 1.15);
        fx.endFill();
      }
    }

    // F. Completed Wonder Rising Golden / Bioluminescent Shimmer Motes
    for (let i = 0; i < m.structures.length; i++) {
      const st = m.structures[i];
      if (!st.isWonder || !st.completed) continue;
      for (let p = 0; p < 4; p++) {
        const life = (t * 0.40 + p * 0.25 + i * 0.2) % 1.0;
        const mx = st.x + Math.cos(t * 1.4 + p * 1.9) * 19;
        const my = st.y - 24 - life * 40;
        fx.beginFill(isOcean ? 0xa5f3fc : 0xffe082, Math.sin(life * Math.PI) * 0.72);
        fx.drawCircle(mx, my, 1.15);
        fx.endFill();
      }
    }

    // G. Subtle Seasonal Drift Motes (autumn leaves / crisp snow / bioluminescent plankton)
    const seasonIdx = Math.floor(seasonProgress) % 4;
    if (seasonIdx === 2 || seasonIdx === 3 || isOcean) {
      const moteCol = isOcean ? 0x67e8f9 : (seasonIdx === 3 ? 0xf8fafc : 0xe89b3c);
      const moteCount = seasonIdx === 3 ? 24 : 14;
      for (let i = 0; i < moteCount; i++) {
        const mx = ((i * 97 + t * (isOcean ? 11 : 22) + Math.sin(t + i) * 16) % WORLD_W + WORLD_W) % WORLD_W;
        const my = ((i * 61 + t * (isOcean ? -8 : 16)) % WORLD_H + WORLD_H) % WORLD_H;
        fx.beginFill(moteCol, isOcean ? 0.28 : (seasonIdx === 3 ? 0.52 : 0.40));
        if (!isOcean && seasonIdx === 2) {
          fx.drawEllipse(mx, my, 1.8, 1.0);
        } else {
          fx.drawCircle(mx, my, seasonIdx === 3 ? 1.15 : 1.05);
        }
        fx.endFill();
      }
    }

    // H. Era Transition Shockwave Ring
    if (m.eraWaveTimer > 0) {
      m.eraWaveTimer = Math.max(0, m.eraWaveTimer - dt);
      const p = 1.0 - m.eraWaveTimer / 1.15;
      const rad = 30 + p * 560;
      const col = isOcean ? 0x38bdf8 : 0xfbbf24;
      fx.lineStyle(4 * (1 - p), col, (1 - p) * 0.85);
      fx.drawEllipse(anc.center[0], anc.center[1], rad, rad * 0.64);
      fx.lineStyle(0);
    }

    // Hover architectural ground glow
    drawHoverOverlay(m, t, anc);

    // Subtle zoom compensation for legacy canvas micro-tags (skipped when HiDPI DOM overlay is active)
    if (m.bannerContainer && m.bannerContainer.visible) {
      const z = (m.core && m.core.camera && m.core.camera.zoom) || 0.7;
      const invScale = clamp(1.0 / Math.pow(z, 0.45), 0.78, 1.24);
      for (let i = 0; i < m.banners.length; i++) {
        if (m.banners[i].pill) m.banners[i].pill.scale.set(invScale, invScale);
      }
    }
  }

  function drawHoverOverlay(m, t, anc) {
    const g = m.hoverGfx;
    g.clear();
    if (!m.hoverTarget) return;

    const isOcean = m.isOcean;
    const pulse = 0.5 + 0.5 * Math.sin(t * 5.0);
    const ht = m.hoverTarget;

    if (ht.kind === 'district' && ht.zoneId) {
      const d = anc.districts && anc.districts[ht.zoneId];
      if (!d) return;
      const unlocked = m.metrics && m.metrics.unlocked[ht.zoneId];
      const col = unlocked ? (isOcean ? 0x67e8f9 : 0xfde047) : 0x94a3b8;
      const rx = d.r * 0.92;
      const ry = d.r * 0.60;

      // Soft warm golden / cyan ground wash glow
      g.beginFill(col, 0.06 + pulse * 0.04);
      g.drawEllipse(d.x, d.y, rx, ry);
      g.endFill();

      // Delicate rotating dashed architectural ring
      const segs = 32;
      g.lineStyle(1.6, col, 0.52 + pulse * 0.30);
      for (let i = 0; i < segs; i += 2) {
        const a0 = (Math.PI * 2 * i) / segs + t * 0.22;
        const a1 = (Math.PI * 2 * (i + 1)) / segs + t * 0.22;
        g.moveTo(d.x + Math.cos(a0) * rx, d.y + Math.sin(a0) * ry);
        g.lineTo(d.x + Math.cos(a1) * rx, d.y + Math.sin(a1) * ry);
      }
      g.lineStyle(0);
    } else if (ht.kind === 'prop' && typeof ht.wx === 'number') {
      const col = isOcean ? 0x67e8f9 : 0xfde047;
      g.lineStyle(1.8, col, 0.68 + pulse * 0.24);
      g.drawEllipse(ht.wx, ht.wy, (ht.r || 20) + pulse * 2, ((ht.r || 20) + pulse * 2) * 0.56);
      g.lineStyle(0);
    }
  }

  // =========================================================================
  // 13. Hit Testing (Micro-Tags -> Hearth -> Walls -> Wild Trees -> Districts)
  // =========================================================================
  function hitTestCapital(m, wx, wy, state, profile) {
    const isOcean = m.isOcean;
    const anc = m.trackAnc || getActiveTrackAnchors(m, isOcean);

    // 1. District Micro-Tags (only when visible)
    if (m.bannerContainer && m.bannerContainer.visible) {
      const z = (m.core && m.core.camera && m.core.camera.zoom) || 0.7;
      const invScale = clamp(1.0 / Math.pow(z, 0.45), 0.78, 1.24);
      for (let i = 0; i < m.banners.length; i++) {
        const bn = m.banners[i];
        const hw = bn.w * 0.56 * invScale;
        const hh = bn.h * 0.66 * invScale;
        if (Math.abs(wx - bn.x) <= hw && Math.abs(wy - bn.y) <= hh) {
          return {
            kind: 'district',
            viaBanner: true,
            zoneId: bn.id,
            unlocked: bn.unlocked,
            id: 'district_' + bn.id,
            label: bn.name,
            hint: bn.unlocked
              ? ('点击推镜进入「' + bn.name + '」近景 ↘')
              : ('🔒 ' + getZoneLockHint(bn.id, profile, isOcean)),
            cursor: 'pointer'
          };
        }
      }
    }

    // 2. Central Hearth / Plaza Heart
    const cx = anc.center[0];
    const cy = anc.center[1];
    if (Math.hypot(wx - cx, (wy - cy) * 1.22) <= 28) {
      return {
        kind: 'prop',
        propType: 'hearth',
        actionId: 'stoke_capital_hearth',
        zoneId: 'center',
        wx: cx,
        wy: cy + 2,
        r: 24,
        id: 'capital_hearth',
        label: isOcean ? '浅礁热泉营心' : (m.hearthSprite ? '主城营地火塘' : '王都石砌广场'),
        hint: isOcean ? '点击疏通热泉暖流，鼓舞礁群活力' : '点击添柴旺火，温暖聚落并鼓舞士气',
        cursor: 'pointer'
      };
    }

    // 3. City Walls, Dark-Roofed Towers & Grand Gatehouses
    for (let i = 0; i < m.clickableWalls.length; i++) {
      const cw = m.clickableWalls[i];
      if (Math.hypot(wx - cw.x, (wy - (cw.y - 16)) * 1.1) <= cw.r) {
        return {
          kind: 'prop',
          propType: 'wall',
          actionId: 'inspect_city_wall',
          zoneId: 'center',
          wx: cw.x,
          wy: cw.y,
          r: cw.r,
          id: 'city_wall',
          label: isOcean ? (cw.kind === 'gate' ? '深海玄武城门' : '深海哨塔') : (cw.kind === 'gate' ? '主城双塔城门' : '城防石砌箭塔'),
          hint: isOcean ? '点击巡检玄武礁壁防线与深海卫团' : '点击巡视山脊城墙防务与守军态势',
          cursor: 'pointer'
        };
      }
    }

    // 4. Standing Wild Trees & Groves (fell on click!)
    let bestTree = null;
    let bestTreeDist = Infinity;
    for (let i = 0; i < m.clickableTrees.length; i++) {
      const ct = m.clickableTrees[i];
      const d = Math.hypot(wx - ct.x, (wy - (ct.y - 14)) * 1.1);
      if (d <= ct.r && d < bestTreeDist) {
        bestTreeDist = d;
        bestTree = ct;
      }
    }
    if (bestTree) {
      return {
        kind: 'prop',
        propType: 'tree',
        actionId: 'fell_wild_tree',
        treeId: bestTree.id,
        zoneId: 'overview',
        wx: bestTree.x,
        wy: bestTree.y,
        r: bestTree.r,
        id: 'wild_tree_' + bestTree.id,
        label: isOcean ? '原始巨藻礁林' : '原始荒野古林',
        hint: isOcean ? '点击采割巨藻开荒 (+巨藻韧木)' : '点击伐木清荒 (+木材)',
        cursor: 'pointer'
      };
    }

    // 5. Six Districts (elliptical zones anchored to capital_layout_anchors.json)
    const districtIds = ['academy', 'quarry', 'river', 'industry', 'farm', 'center'];
    for (let i = 0; i < districtIds.length; i++) {
      const zid = districtIds[i];
      const d = anc.districts && anc.districts[zid];
      if (!d) continue;
      const nd = Math.hypot((wx - d.x) / (d.r * 1.05), (wy - d.y) / (d.r * 0.72));
      if (nd <= 1.0) {
        const unlocked = m.metrics && m.metrics.unlocked[zid];
        const name = getZoneLabel(zid, state, profile, isOcean);
        const desc = getZoneDescHint(zid, state, profile, isOcean);
        return {
          kind: 'district',
          viaBanner: false,
          zoneId: zid,
          unlocked: unlocked,
          id: 'district_' + zid,
          label: name,
          hint: unlocked
            ? ((desc ? desc + ' · ' : '') + '点击进入近景 ↘')
            : ('🔒 ' + getZoneLockHint(zid, profile, isOcean)),
          cursor: 'pointer'
        };
      }
    }

    return null;
  }

  // =========================================================================
  // 14. Layer Lifecycle Implementation (window.STARFIRE_WORLD_LAYERS.capital)
  // =========================================================================
  let mounted = null;

  function computeStateSignature(state, profile) {
    const isOcean = detectIsOcean(state, profile);
    const era = (state && state.era) || 1;
    const pop = Math.round((state && state.pop) || 1);
    const hab = getHabitatId(state);
    const spId = getSpeciesId(state, isOcean);
    const seasonIdx = Math.floor(getSeasonProgress(state)) % 4;
    const b = (state && state.buildings) || {};
    const bKeys = Object.keys(b).sort();
    let bPart = '';
    for (let i = 0; i < bKeys.length; i++) {
      const k = bKeys[i];
      if (b[k]) bPart += k + ':' + Math.floor(b[k]) + ',';
    }
    const w = (state && state.wonders) || {};
    const wPart = (w.stone || 0) + ',' + (w.bronze || 0) + ',' + (w.iron || 0);
    const uPart = [
      checkZoneUnlocked('farm', state) ? 1 : 0,
      checkZoneUnlocked('quarry', state) ? 1 : 0,
      checkZoneUnlocked('river', state) ? 1 : 0,
      checkZoneUnlocked('academy', state) ? 1 : 0
    ].join('');
    return [isOcean ? 'O' : 'L', era, pop, hab, spId, seasonIdx, bPart, wPart, uPart].join('#');
  }

  const capitalLayer = {
    id: 'capital',
    worldW: WORLD_W,
    worldH: WORLD_H,
    pannable: true,

    mount: function mount(core, container, subId, state, profile) {
      this.unmount(core);

      const PIXI = core.PIXI || window.PIXI;
      const isOcean = detectIsOcean(state, profile);
      const totalBld = getTotalBuildings(state);
      const era = (state && state.era) || 1;
      const anc = isOcean ? DEFAULT_ANCHORS.ocean : DEFAULT_ANCHORS.land;

      const isDayOne = (era === 1 && totalBld <= 2);
      const startZoom = isDayOne ? 0.78 : ((era >= 2 || totalBld >= 8) ? 0.56 : 0.68);
      const startX = isDayOne ? anc.center[0] : 610;
      const startY = isDayOne ? anc.center[1] : 360;

      core.camera.configure({
        worldW: WORLD_W,
        worldH: WORLD_H,
        pannable: true,
        minZoom: 0.50,
        maxZoom: 1.85,
        startX: startX,
        startY: startY,
        startZoom: startZoom
      });

      const root = new PIXI.Container();
      root.name = 'layer2_capital_root';

      const sceneLayer = new PIXI.Container();
      sceneLayer.name = 'capital_scene_layer';
      root.addChild(sceneLayer);

      // Pre-bake smooth offscreen radial soft-sprite textures once per mount (destroyed cleanly in unmount!)
      const atmoTex = createAtmosphereTextures(PIXI);
      const pools = createAtmospherePools(PIXI, atmoTex);

      const terrainBaker = core.createTerrainBaker(WORLD_W, WORLD_H, { resolution: 2 });
      sceneLayer.addChild(terrainBaker.sprite);
      if (pools.terrainMicroDetailLayer) {
        sceneLayer.addChild(pools.terrainMicroDetailLayer);
      }
      sceneLayer.addChild(pools.farmRippleLayer);
      sceneLayer.addChild(pools.groundDecalLayer);
      sceneLayer.addChild(pools.contactAoLayer);
      sceneLayer.addChild(pools.actorShadowLayer);

      const worldObjects = new PIXI.Container();
      worldObjects.name = 'capital_world_objects';
      worldObjects.sortableChildren = true;
      sceneLayer.addChild(worldObjects);

      sceneLayer.addChild(pools.cloudShadowLayer);
      sceneLayer.addChild(pools.waterfallMistLayer);
      sceneLayer.addChild(pools.smokeLayer);
      sceneLayer.addChild(pools.oceanCausticOverlay);

      const ambientFxGfx = new PIXI.Graphics();
      ambientFxGfx.name = 'capital_ambient_fx';
      sceneLayer.addChild(ambientFxGfx);

      sceneLayer.addChild(pools.bloomLayer);
      sceneLayer.addChild(pools.birdFlockLayer);
      sceneLayer.addChild(pools.sunbeamLayer);

      const hoverGfx = new PIXI.Graphics();
      hoverGfx.name = 'capital_hover_overlay';
      root.addChild(hoverGfx);

      const bannerContainer = new PIXI.Container();
      bannerContainer.name = 'capital_district_banners';
      root.addChild(bannerContainer);

      // Logical 640x360 viewport filterArea (CRITICAL: must remain logical coords when renderer.resolution > 1!)
      const shaders = window.STARFIRE_WORLD_SHADERS;
      let waterFilter = null;
      let seasonFilter = null;
      const viewRect = new PIXI.Rectangle(0, 0, core.VIEW_W || 640, core.VIEW_H || 360);

      // Upgraded HD water ripple, shoreline foam & caustics on river & coastline
      if (core.isWebGL && shaders && typeof shaders.createPixelWaterFilter === 'function') {
        waterFilter = shaders.createPixelWaterFilter({
          renderer: core.renderer,
          autoMask: true,
          isOcean: isOcean,
          strength: isOcean ? 0.34 : 0.46,
          pixelSize: 1.0
        });
        if (waterFilter) {
          terrainBaker.sprite.filterArea = viewRect;
          terrainBaker.sprite.filters = [waterFilter];
        }
      }

      // Subtle crisp daylight SeasonLightFilter (never darkening; matches Option-A sunlit look!)
      if (core.isWebGL && shaders && typeof shaders.createSeasonLightFilter === 'function') {
        seasonFilter = shaders.createSeasonLightFilter({
          renderer: core.renderer,
          season: getSeasonProgress(state),
          warmBoost: 0.08,
          isOcean: isOcean,
          vignette: 0.07
        });
        if (seasonFilter) {
          sceneLayer.filterArea = viewRect;
          sceneLayer.filters = [seasonFilter];
        }
      }

      container.addChild(root);

      mounted = {
        core: core,
        container: container,
        root: root,
        sceneLayer: sceneLayer,
        terrainBaker: terrainBaker,
        terrainMicroDetailLayer: pools.terrainMicroDetailLayer,
        atmoTex: atmoTex,
        farmRippleLayer: pools.farmRippleLayer,
        farmRippleSprites: pools.farmRippleSprites,
        groundDecalLayer: pools.groundDecalLayer,
        contactAoLayer: pools.contactAoLayer,
        actorShadowLayer: pools.actorShadowLayer,
        actorShadowPool: pools.actorShadowPool,
        actorShadowGfx: pools.actorShadowGfx,
        worldObjects: worldObjects,
        cloudShadowLayer: pools.cloudShadowLayer,
        cloudShadowSprites: pools.cloudShadowSprites,
        birdShadowSprites: pools.birdShadowSprites,
        birdFlocks: pools.birdFlocks,
        waterfallMistLayer: pools.waterfallMistLayer,
        waterfallMistSprites: pools.waterfallMistSprites,
        waterfallShimmerSprites: pools.waterfallShimmerSprites,
        smokeLayer: pools.smokeLayer,
        smokeSprites: pools.smokeSprites,
        oceanCausticOverlay: pools.oceanCausticOverlay,
        oceanCausticA: pools.oceanCausticA,
        oceanCausticB: pools.oceanCausticB,
        ambientFxGfx: ambientFxGfx,
        bloomLayer: pools.bloomLayer,
        bloomSprites: pools.bloomSprites,
        birdFlockLayer: pools.birdFlockLayer,
        birdOceanGlows: pools.birdOceanGlows,
        birdFlockGfx: pools.birdFlockGfx,
        sunbeamLayer: pools.sunbeamLayer,
        sunbeamSprites: pools.sunbeamSprites,
        hoverGfx: hoverGfx,
        bannerContainer: bannerContainer,
        waterFilter: waterFilter,
        seasonFilter: seasonFilter,
        blendCanvas: null,
        maskCanvas: null,
        blendCanvasScale: 1,
        anchors: DEFAULT_ANCHORS,
        trackAnc: anc,
        roadMap: isOcean ? TRACK_ROADS.ocean : TRACK_ROADS.land,
        isOcean: isOcean,
        badgesVisible: true,
        time: 0,
        lastStateSig: null,
        lastBakeSignature: null,
        forceRebake: true,
        manuallyFelledIds: new Set(),
        hearthStokeTimer: 0,
        eraWaveTimer: 0,
        hoverTarget: null,
        domHoverZoneId: null,
        lastState: state || null,
        lastProfile: profile || null,
        banners: [],
        pendingTextures: [],
        swayTreeNodes: [],
        clickableWalls: [],
        clickableTrees: [],
        smokeEmitters: [],
        windmillNodes: [],
        bloomAnchors: [],
        structures: [],
        wallPieces: [],
        aqueductPieces: [],
        standingTrees: [],
        stumpList: [],
        urbanTrees: [],
        actors: null,
        metrics: null,
        hearthSprite: null,
        birdSprite: null
      };

      const ref = mounted;

      // Async load canonical anchors JSON (inline DEFAULT_ANCHORS already guarantees Frame-1 correctness)
      if (core.assets && typeof core.assets.loadJson === 'function') {
        core.assets.loadJson('./assets/maps/capital_layout_anchors.json').then(function (data) {
          if (mounted === ref && data && data.land && data.ocean) {
            ref.anchors = data;
            wildernessCache.land = null;
            wildernessCache.ocean = null;
            ref.forceRebake = true;
            ref.lastStateSig = null;
          }
        });
      }

      // Preload both wild & paved terrain images + wait for AoE2 atlases
      if (core.assets && typeof core.assets.loadTexture === 'function') {
        const wKey = isOcean ? 'capital_ocean_wild' : 'capital_land_wild';
        const pKey = isOcean ? 'capital_ocean_paved' : 'capital_land_paved';
        Promise.all([
          core.assets.loadTexture(wKey),
          core.assets.loadTexture(pKey)
        ]).then(function () {
          if (mounted === ref) {
            ref.forceRebake = true;
          }
        });
      }

      mounted.lastStateSig = computeStateSignature(state, profile);
      rebuildCapitalWorld(core, mounted, state, profile);
      updateLivingWorld(mounted, 0, 0, getSeasonProgress(state));
      syncCapitalDomOverlay(core, mounted, state, profile, true);

      if (core.assets && typeof core.assets.waitAtlases === 'function') {
        core.assets.waitAtlases().then(function () {
          if (mounted === ref && ref.pendingTextures.length > 0) {
            updateLivingWorld(ref, 0, ref.time, getSeasonProgress(state));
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

      if (m.terrainBaker && m.terrainBaker.sprite) {
        m.terrainBaker.sprite.filters = null;
      }
      if (m.sceneLayer) m.sceneLayer.filters = null;
      m.waterFilter = null;
      m.seasonFilter = null;

      if (m.terrainBaker) {
        try { m.terrainBaker.destroy(); } catch (_) { /* ignore */ }
      }
      if (m.root) {
        if (m.root.parent) m.root.parent.removeChild(m.root);
        try {
          m.root.destroy({ children: true, texture: false, baseTexture: false });
        } catch (_) { /* ignore */ }
      }
      if (m.atmoTex) {
        destroyAtmosphereTextures(m.atmoTex);
        m.atmoTex = null;
      }
      m.blendCanvas = null;
      m.maskCanvas = null;
      if (c && typeof c.setCursor === 'function') {
        c.setCursor('default');
      }
    },

    update: function update(core, dt, t, state, profile, meta) {
      if (!mounted) return;
      const m = mounted;
      const step = clamp(typeof dt === 'number' && isFinite(dt) ? dt : (1 / 60), 0, 0.1);
      m.time = typeof t === 'number' && isFinite(t) ? t : (m.time + step);

      if (state) m.lastState = state;
      if (profile) m.lastProfile = profile;
      const activeState = state || m.lastState;
      const activeProfile = profile || m.lastProfile;

      // Respect badgesVisible toggle cleanly (100% pure AoE2 painting when false!)
      const showBadges = meta ? (meta.badgesVisible !== false) : true;
      m.badgesVisible = showBadges;
      if (m.bannerContainer) {
        m.bannerContainer.visible = !hasDomOverlay(core) && showBadges;
      }

      const sig = computeStateSignature(activeState, activeProfile);
      if (sig !== m.lastStateSig || m.forceRebake) {
        m.lastStateSig = sig;
        rebuildCapitalWorld(core, m, activeState, activeProfile);
      }

      const seasonProgress = getSeasonProgress(activeState, meta);

      if (m.waterFilter) {
        m.waterFilter.setTime(m.time);
        m.waterFilter.setOcean(m.isOcean);
        if (typeof m.waterFilter.setStrength === 'function') {
          m.waterFilter.setStrength(m.isOcean ? 0.34 : 0.46);
        }
      }

      if (m.seasonFilter) {
        m.seasonFilter.setTime(m.time);
        m.seasonFilter.setSeason(seasonProgress);
        m.seasonFilter.setOcean(m.isOcean);
        const winterDist = Math.min(Math.abs(seasonProgress - 3.5), 4 - Math.abs(seasonProgress - 3.5));
        const winterGlow = winterDist < 1 ? 0.5 * (1 + Math.cos(Math.PI * winterDist)) * 0.30 : 0;
        const hearthWarm = (m.metrics && m.metrics.isDayOne ? 0.14 : 0.08) + m.hearthStokeTimer * 0.38;
        m.seasonFilter.setWarmBoost(clamp(winterGlow + hearthWarm, 0, 0.95));
      }

      updateLivingWorld(m, step, m.time, seasonProgress);
      syncCapitalDomOverlay(core, m, activeState, activeProfile, showBadges);
    },

    onPointerMove: function onPointerMove(core, wx, wy, sx, sy, state, profile) {
      if (!mounted) return null;
      const m = mounted;
      m.domHoverZoneId = null;
      const hit = hitTestCapital(m, wx, wy, state, profile);
      m.hoverTarget = hit;

      for (let i = 0; i < m.banners.length; i++) {
        const bn = m.banners[i];
        const isH = !!(hit && hit.kind === 'district' && hit.zoneId === bn.id);
        if (bn.hovered !== isH) {
          bn.hovered = isH;
          if (bn.drawBg) bn.drawBg(isH);
          if (bn.pill) bn.pill.alpha = isH ? 0.96 : bn.baseAlpha;
        }
      }

      if (hit) {
        core.setCursor(hit.cursor || 'pointer');
        return {
          id: hit.id,
          label: hit.label,
          hint: hit.hint,
          cursor: hit.cursor || 'pointer',
          kind: hit.kind,
          zoneId: hit.zoneId
        };
      }

      core.setCursor('grab');
      return null;
    },

    onPointerClick: function onPointerClick(core, wx, wy, sx, sy, state, profile) {
      if (!mounted) return false;
      const m = mounted;
      const hit = hitTestCapital(m, wx, wy, state, profile);
      if (!hit) return false;

      const isOcean = m.isOcean;
      const anc = m.trackAnc || getActiveTrackAnchors(m, isOcean);

      if (hit.kind === 'district' && hit.zoneId) {
        return triggerDistrictClick(m, core, hit.zoneId, state, profile, wx, wy, false);
      }

      if (hit.kind === 'prop') {
        if (hit.actionId === 'fell_wild_tree') {
          m.manuallyFelledIds.add(hit.treeId);
          m.forceRebake = true;
          rebuildCapitalWorld(core, m, state, profile);
          core.spawnClickBurst(hit.wx, hit.wy - 8, isOcean ? 0x2dd4bf : 0xb45309, 12, true);
          core.spawnFloatingHint(
            isOcean ? '🌿 采割巨藻开荒！' : '🪓 伐木清荒！',
            hit.wx,
            hit.wy - 20,
            isOcean ? '#99f6e4' : '#fde68a',
            true
          );
          return {
            handled: true,
            actionId: 'fell_wild_tree',
            zoneId: 'overview',
            payload: { wx: hit.wx, wy: hit.wy, treeId: hit.treeId, isOcean: isOcean }
          };
        }

        if (hit.actionId === 'stoke_capital_hearth') {
          const cx = anc.center[0];
          const cy = anc.center[1];
          m.hearthStokeTimer = 1.0;
          core.spawnClickBurst(cx, cy - 4, isOcean ? 0x22d3ee : 0xf97316, 16, true);
          core.spawnFloatingHint(
            isOcean ? '🫧 疏通热泉暖流！' : '🔥 添柴旺火！',
            cx,
            cy - 22,
            isOcean ? '#67e8f9' : '#fef08a',
            true
          );
          return {
            handled: true,
            actionId: 'stoke_capital_hearth',
            zoneId: 'overview',
            payload: { wx: cx, wy: cy, isOcean: isOcean }
          };
        }

        if (hit.actionId === 'inspect_city_wall') {
          core.spawnClickBurst(hit.wx, hit.wy - 14, isOcean ? 0x38bdf8 : 0xfbbf24, 12, true);
          core.spawnFloatingHint(
            isOcean ? '🛡 巡检玄武礁壁！' : '🛡 巡视山脊城防！',
            hit.wx,
            hit.wy - 26,
            isOcean ? '#bae6fd' : '#fef3c7',
            true
          );
          return {
            handled: true,
            actionId: 'inspect_city_wall',
            zoneId: 'overview',
            payload: { wx: hit.wx, wy: hit.wy, wallTier: m.metrics ? m.metrics.wallTier : 1, isOcean: isOcean }
          };
        }
      }

      return false;
    },

    onEraTransition: function onEraTransition(core, newEra) {
      if (!mounted) return;
      const m = mounted;
      const isOcean = m.isOcean;
      const anc = m.trackAnc || getActiveTrackAnchors(m, isOcean);

      m.eraWaveTimer = 1.15;
      m.forceRebake = true;
      m.lastStateSig = null;

      const title = newEra >= 3
        ? (isOcean ? '⚙ 迈入裂谷海国铁器时代！' : '⚙ 迈入铁器帝国时代！')
        : (isOcean ? '🏛 晋升深海青铜礁邦！' : '🏛 晋升青铜城邦时代！');

      core.spawnClickBurst(anc.center[0], anc.center[1], isOcean ? 0x38bdf8 : 0xfbbf24, 24, true);
      core.spawnFloatingHint(title, anc.center[0], anc.center[1] - 36, isOcean ? '#a5f3fc' : '#fef08a', true);

      if (newEra >= 2 && core.camera && core.camera.targetZoom > 0.62) {
        core.camera.focusOn(610, 360, 0.56, false);
      }
    },

    getDebugInfo: function getDebugInfo() {
      if (!mounted) return { mounted: false, id: 'capital' };
      const m = mounted;
      const bakerStats = m.terrainBaker ? m.terrainBaker.getStats() : null;
      return {
        mounted: true,
        id: 'capital',
        worldW: WORLD_W,
        worldH: WORLD_H,
        isOcean: m.isOcean,
        isDayOne: m.metrics ? m.metrics.isDayOne : true,
        era: m.metrics ? m.metrics.era : 1,
        pop: m.metrics ? m.metrics.pop : 1,
        totalBuildings: m.metrics ? m.metrics.totalBld : 0,
        wallTier: m.metrics ? m.metrics.wallTier : 0,
        hasAqueduct: m.metrics ? m.metrics.hasAqueduct : false,
        roadTier: m.metrics ? m.metrics.roadTier : 0,
        standingTrees: m.standingTrees.length,
        stumps: m.stumpList.length,
        felledStumps: m.stumpList.length,
        urbanTrees: m.urbanTrees ? m.urbanTrees.length : 0,
        clusterAccents: m.clusterAccents ? m.clusterAccents.length : 0,
        placedStructures: m.structures.length,
        wallPieces: m.wallPieces.length,
        aqueductPieces: m.aqueductPieces.length,
        citizens: m.actors ? m.actors.citizens.length : 0,
        wildlife: m.actors ? m.actors.wildlife.length : 0,
        caravans: m.actors ? m.actors.caravans.length : 0,
        ships: m.actors ? m.actors.ships.length : 0,
        pendingTextures: m.pendingTextures.length,
        badgesVisible: m.badgesVisible,
        hasWaterFilter: !!m.waterFilter,
        hasSeasonFilter: !!m.seasonFilter,
        hasAtmosphereTextures: !!m.atmoTex,
        contactAoCount: m.contactAoLayer ? m.contactAoLayer.children.length : 0,
        bloomAnchors: m.bloomAnchors ? m.bloomAnchors.length : 0,
        cloudShadows: m.cloudShadowSprites ? m.cloudShadowSprites.length : 0,
        sunbeams: m.sunbeamSprites ? m.sunbeamSprites.length : 0,
        birdFlocks: m.birdFlocks ? m.birdFlocks.length : 0,
        bakeCount: bakerStats ? bakerStats.bakeCount : 0,
        terrainBaker: bakerStats
      };
    }
  };

  window.STARFIRE_WORLD_LAYERS.capital = capitalLayer;
})();
