// Starfire · Layer 2: 1280x720 AoE2 Realistic Fine-Pixel Sprawling Capital & Real Wilderness Clearing
// Registers window.STARFIRE_WORLD_LAYERS.capital
// Strict Dual-Track Purity: 100% Land River Valley vs 100% Ocean Coral-Rift Basin (zero dry land/fire/wood leaks!)
(function () {
  'use strict';

  window.STARFIRE_WORLD_LAYERS = window.STARFIRE_WORLD_LAYERS || {};

  const WORLD_W = 1280;
  const WORLD_H = 720;
  const CENTER_X = 640;
  const CENTER_Y = 360;

  // Classic 4x4 Bayer ordered dither matrix (0..15 / 16) for crisp AoE2 fine-pixel terrain transitions
  const BAYER4 = [
    0, 8, 2, 10,
    12, 4, 14, 6,
    3, 11, 1, 9,
    15, 7, 13, 5
  ];

  // =========================================================================
  // 1. Deterministic PRNG & Math Utilities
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

  function hexToRgb(hex) {
    return [(hex >> 16) & 255, (hex >> 8) & 255, hex & 255];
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

  // =========================================================================
  // 2. State Detection & Game-Data Helpers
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
    return 0.55; // Bright sunlit spring default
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
      center: isOcean ? '浅礁营地' : '中心聚落',
      industry: isOcean ? '巨藻工区' : '工坊林区',
      farm: isOcean ? '潮汐礁坪' : '农田沃土',
      quarry: isOcean ? '玄武岩崖' : '矿崖石场',
      river: isOcean ? '洋流海沟' : '河岸猎场',
      academy: isOcean ? '深海博物院' : '帝国学院'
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

  function getBuildingSpriteKey(bldId, state, profile, isOcean) {
    const DATA = window.STARFIRE_CIV_DATA;
    if (DATA && typeof DATA.getBuildingDisplay === 'function') {
      const d = DATA.getBuildingDisplay(bldId, state, profile || { isAquatic: isOcean });
      if (d && d.sprite) return d.sprite;
    }
    return isOcean ? 'bld_ocean_hut' : 'bld_hut';
  }

  // =========================================================================
  // 3. World Geography: River Spline, Districts, Roads, Farm Plots, Building Slots
  // =========================================================================
  // Winding cobalt-turquoise river cutting diagonally across E / SE valley
  const RIVER_CTRL = [
    { x: 1244, y: -24, w: 68 },
    { x: 1196, y: 78, w: 74 },
    { x: 1148, y: 192, w: 80 },
    { x: 1106, y: 312, w: 86 },
    { x: 1078, y: 424, w: 98 },
    { x: 1044, y: 528, w: 114 }, // Expansive harbor bay alongside SE river district
    { x: 968, y: 628, w: 104 },
    { x: 878, y: 746, w: 98 }
  ];

  function buildRiverSamples() {
    const out = [];
    const stepsPerSeg = 10;
    for (let i = 0; i < RIVER_CTRL.length - 1; i++) {
      const p0 = RIVER_CTRL[Math.max(0, i - 1)];
      const p1 = RIVER_CTRL[i];
      const p2 = RIVER_CTRL[i + 1];
      const p3 = RIVER_CTRL[Math.min(RIVER_CTRL.length - 1, i + 2)];
      for (let s = 0; s < stepsPerSeg; s++) {
        const t = s / stepsPerSeg;
        const t2 = t * t;
        const t3 = t2 * t;
        const x = 0.5 * ((2 * p1.x) + (-p0.x + p2.x) * t + (2 * p0.x - 5 * p1.x + 4 * p2.x - p3.x) * t2 + (-p0.x + 3 * p1.x - 3 * p2.x + p3.x) * t3);
        const y = 0.5 * ((2 * p1.y) + (-p0.y + p2.y) * t + (2 * p0.y - 5 * p1.y + 4 * p2.y - p3.y) * t2 + (-p0.y + 3 * p1.y - 3 * p2.y + p3.y) * t3);
        const w = lerp(p1.w, p2.w, t);
        out.push({ x: x, y: y, w: w });
      }
    }
    const last = RIVER_CTRL[RIVER_CTRL.length - 1];
    out.push({ x: last.x, y: last.y, w: last.w });
    return out;
  }

  const RIVER_SAMPLES = buildRiverSamples();

  function sampleRiverAtT(u) {
    const idxF = clamp(u, 0, 1) * (RIVER_SAMPLES.length - 1);
    const i0 = Math.floor(idxF);
    const i1 = Math.min(RIVER_SAMPLES.length - 1, i0 + 1);
    const frac = idxF - i0;
    const a = RIVER_SAMPLES[i0];
    const b = RIVER_SAMPLES[i1];
    return {
      x: lerp(a.x, b.x, frac),
      y: lerp(a.y, b.y, frac),
      w: lerp(a.w, b.w, frac),
      dx: b.x - a.x,
      dy: b.y - a.y
    };
  }

  // Signed distance from river water edge (< 0 means inside water)
  function riverEdgeSignedDist(px, py) {
    let minSigned = Infinity;
    for (let i = 0; i < RIVER_SAMPLES.length - 1; i++) {
      const a = RIVER_SAMPLES[i];
      const b = RIVER_SAMPLES[i + 1];
      const d = distToSegment(px, py, a.x, a.y, b.x, b.y);
      const halfW = (a.w + b.w) * 0.25;
      const sd = d - halfW;
      if (sd < minSigned) minSigned = sd;
    }
    return minSigned;
  }

  // 6 District Definitions (exact canonical positions)
  const DISTRICTS = [
    { id: 'center',   x: 640, y: 360, rx: 148, ry: 96,  bannerY: 326, buildings: ['housing', 'mansion', 'market', 'treasury_bank', 'culture', 'sun_temple', 'library'] },
    { id: 'industry', x: 320, y: 225, rx: 136, ry: 88,  bannerY: 132, buildings: ['lumber_camp', 'workshop', 'weaver', 'smelter', 'glass_foundry', 'steam_boiler', 'shed'] },
    { id: 'farm',     x: 320, y: 505, rx: 158, ry: 98,  bannerY: 432, buildings: ['farm', 'granary', 'pasture', 'irrigation', 'watermill'] },
    { id: 'quarry',   x: 960, y: 225, rx: 118, ry: 80,  bannerY: 132, buildings: ['quarry_pit', 'metal_mine', 'coal_mine'] },
    { id: 'river',    x: 960, y: 505, rx: 122, ry: 86,  bannerY: 432, buildings: ['hunting_camp', 'fortress', 'harbor_wharf'] },
    { id: 'academy',  x: 640, y: 125, rx: 158, ry: 68,  bannerY: 38,  buildings: ['observatory', 'printing_hall'] }
  ];

  const DISTRICT_BY_ID = {};
  for (let i = 0; i < DISTRICTS.length; i++) {
    DISTRICT_BY_ID[DISTRICTS[i].id] = DISTRICTS[i];
  }

  // Organic radiating road polylines from Capital Heart to each District
  const ROAD_PATHS = {
    industry: [[640, 360], [566, 336], [478, 294], [398, 256], [320, 226]],
    farm:     [[640, 360], [564, 396], [478, 444], [398, 480], [320, 504]],
    quarry:   [[640, 360], [716, 334], [804, 294], [882, 256], [956, 226]],
    river:    [[640, 360], [724, 396], [810, 444], [890, 484], [962, 506]],
    academy:  [[640, 360], [640, 304], [640, 248], [640, 198], [640, 128]],
    south:    [[640, 360], [640, 424], [640, 492], [642, 574], [646, 672]]
  };

  // Orderly AoE2 Patchwork Farmland / Sea-Farm Kelp Plots arranged cleanly around orthogonal irrigation alleys!
  // Main horizontal canal sits at y = 576; vertical feeder canals sit at x = 278 and x = 442!
  const FARM_PLOTS = [
    // Row 1 (above main canal, y = 524..564)
    { x: 204, y: 524, w: 64, h: 40, style: 0 },
    { x: 290, y: 524, w: 68, h: 40, style: 1 },
    { x: 364, y: 524, w: 68, h: 40, style: 2 },
    { x: 132, y: 524, w: 64, h: 40, style: 3 },
    // Row 2 (below main canal, y = 588..628)
    { x: 204, y: 588, w: 64, h: 40, style: 2 },
    { x: 290, y: 588, w: 68, h: 40, style: 0 },
    { x: 364, y: 588, w: 68, h: 40, style: 3 },
    { x: 454, y: 588, w: 68, h: 40, style: 1 },
    { x: 132, y: 588, w: 64, h: 40, style: 1 },
    // Row 3 (southern valley flats, y = 636..674)
    { x: 204, y: 636, w: 64, h: 38, style: 0 },
    { x: 290, y: 636, w: 68, h: 38, style: 3 },
    { x: 364, y: 636, w: 68, h: 38, style: 1 },
    { x: 454, y: 636, w: 68, h: 38, style: 2 },
    { x: 132, y: 636, w: 64, h: 38, style: 0 },
    // Outer flank plots (east & west extensions)
    { x: 454, y: 524, w: 66, h: 40, style: 0 },
    { x: 528, y: 588, w: 60, h: 40, style: 3 },
    { x: 64,  y: 524, w: 60, h: 40, style: 1 },
    { x: 64,  y: 588, w: 60, h: 40, style: 2 }
  ];

  // Clean Stone-Lined Irrigation Canals running neatly BETWEEN farm plot rows & columns!
  const IRRIGATION_CANALS = [
    [[546, 514], [442, 576], [122, 576]],               // Main E->W terrace trunk canal between Row 1 & Row 2
    [[442, 576], [442, 682]],                           // East N->S lateral canal
    [[278, 516], [278, 682]]                            // West N->S lateral canal
  ];

  // Hand-crafted Non-Overlapping Building Slots across all 6 Districts (All 27 Buildings!)
  const BUILDING_SLOTS = {
    // Center Core (inside Inner City Wall hexagon)
    housing: [
      { x: 526, y: 392, s: 0.92 }, { x: 754, y: 392, s: 0.92 },
      { x: 478, y: 368, s: 0.90 }, { x: 802, y: 368, s: 0.90 },
      { x: 494, y: 416, s: 0.90 }, { x: 786, y: 416, s: 0.90 },
      { x: 540, y: 436, s: 0.92 }, { x: 740, y: 436, s: 0.92 },
      { x: 454, y: 332, s: 0.88 }, { x: 826, y: 332, s: 0.88 },
      { x: 500, y: 300, s: 0.90 }, { x: 780, y: 300, s: 0.90 }
    ],
    mansion: [
      { x: 586, y: 422, s: 0.96 }, { x: 694, y: 422, s: 0.96 },
      { x: 532, y: 344, s: 0.94 }, { x: 748, y: 344, s: 0.94 },
      { x: 434, y: 392, s: 0.92 }, { x: 846, y: 392, s: 0.92 }
    ],
    market: [
      { x: 574, y: 362, s: 1.00 }, { x: 526, y: 372, s: 0.94 }
    ],
    treasury_bank: [
      { x: 706, y: 362, s: 1.00 }, { x: 754, y: 372, s: 0.94 }
    ],
    culture: [
      { x: 640, y: 294, s: 1.00 }, { x: 552, y: 298, s: 0.94 }
    ],
    sun_temple: [
      { x: 728, y: 298, s: 1.02 }, { x: 786, y: 332, s: 0.96 }
    ],
    // Library sits in Center in Era 1-2, then expands to Acropolis Academy in Era 3!
    library_early: [
      { x: 590, y: 312, s: 0.96 }, { x: 690, y: 312, s: 0.96 }, { x: 640, y: 436, s: 0.94 }
    ],
    library_era3: [
      { x: 586, y: 106, s: 0.98 }, { x: 694, y: 106, s: 0.98 }, { x: 536, y: 112, s: 0.94 }
    ],

    // Industry NW (320, 225)
    lumber_camp: [
      { x: 196, y: 198, s: 0.96 }, { x: 222, y: 164, s: 0.94 }, { x: 182, y: 248, s: 0.94 }
    ],
    workshop: [
      { x: 356, y: 234, s: 0.98 }, { x: 306, y: 254, s: 0.96 }, { x: 254, y: 262, s: 0.94 }
    ],
    weaver: [
      { x: 386, y: 190, s: 0.96 }, { x: 426, y: 214, s: 0.94 }
    ],
    smelter: [
      { x: 278, y: 208, s: 1.02, smoke: true }, { x: 330, y: 194, s: 1.00, smoke: true }, { x: 230, y: 226, s: 0.98, smoke: true }
    ],
    glass_foundry: [
      { x: 336, y: 158, s: 0.96, smoke: true }, { x: 280, y: 162, s: 0.94, smoke: true }
    ],
    steam_boiler: [
      { x: 292, y: 296, s: 1.02, steam: true }, { x: 350, y: 288, s: 1.00, steam: true }
    ],
    shed: [
      { x: 416, y: 256, s: 0.94 }, { x: 228, y: 290, s: 0.92 }, { x: 400, y: 154, s: 0.92 }
    ],

    // Farm SW (320, 505) — cleanly placed on the upper granary terrace & canal sluice!
    granary: [
      { x: 312, y: 478, s: 0.98 }, { x: 364, y: 478, s: 0.96 }, { x: 258, y: 482, s: 0.94 }, { x: 414, y: 484, s: 0.94 }
    ],
    pasture: [
      { x: 194, y: 488, s: 0.96 }, { x: 130, y: 492, s: 0.94 }, { x: 96, y: 656, s: 0.94 }
    ],
    watermill: [
      { x: 452, y: 564, s: 1.02 }, { x: 278, y: 564, s: 0.98 }
    ],

    // Quarry NE (960, 225)
    quarry_pit: [
      { x: 944, y: 220, s: 0.98 }, { x: 896, y: 202, s: 0.96 }, { x: 996, y: 212, s: 0.96 }
    ],
    metal_mine: [
      { x: 948, y: 170, s: 1.02 }, { x: 1006, y: 174, s: 1.00 }, { x: 902, y: 252, s: 0.98 }
    ],
    coal_mine: [
      { x: 966, y: 262, s: 1.02 }, { x: 1024, y: 248, s: 0.98 }
    ],

    // River / Harbor SE (960, 505)
    hunting_camp: [
      { x: 862, y: 572, s: 0.96 }, { x: 906, y: 616, s: 0.94 }
    ],
    fortress: [
      { x: 912, y: 472, s: 1.04 }, { x: 868, y: 512, s: 1.00 }, { x: 918, y: 556, s: 0.98 }
    ],
    harbor_wharf: [
      { x: 992, y: 498, s: 1.06 }, { x: 968, y: 554, s: 1.04 }
    ],

    // Academy Acropolis N (640, 125)
    observatory: [
      { x: 640, y: 88, s: 1.02 }, { x: 744, y: 112, s: 0.96 }
    ],
    printing_hall: [
      { x: 484, y: 120, s: 0.98 }, { x: 794, y: 120, s: 0.98 }
    ]
  };

  // All 3 Permanent Wonders on the Northern Acropolis Ridge (coexist permanently!)
  const WONDER_SLOTS = [
    { key: 'stone',  x: 520, y: 168, scale: 1.08, landS1: 'bld_wonder_land_s1',   landS2: 'bld_wonder_land_s2',   oceanS1: 'bld_wonder_ocean_s1',   oceanS2: 'bld_wonder_ocean_s2' },
    { key: 'bronze', x: 640, y: 152, scale: 1.12, landS1: 'bld_b_wonder_land_s1', landS2: 'bld_b_wonder_land_s2', oceanS1: 'bld_b_wonder_ocean_s1', oceanS2: 'bld_b_wonder_ocean_s2' },
    { key: 'iron',   x: 760, y: 168, scale: 1.10, landS1: 'bld_i_wonder_land_s1', landS2: 'bld_i_wonder_land_s2', oceanS1: 'bld_i_wonder_ocean_s1', oceanS2: 'bld_i_wonder_ocean_s2' }
  ];

  // Foot inset ratios (matching civ_scene.js BLD_SPRITE_META so zero sprites float!)
  const FOOT_INSET = {
    bld_hut: 0.09, bld_hut_plant: 0.08, bld_hut_fungi: 0.09, bld_hut_avian: 0.07,
    bld_longhouse: 0.10, bld_granary: 0.08, bld_granary_fungi: 0.09, bld_shed: 0.10,
    bld_workshop: 0.10, bld_sundial: 0.16, bld_totem: 0.07, bld_kiln: 0.09,
    bld_watchtower: 0.07, bld_mine_portal: 0.09, bld_pasture: 0.12, bld_market: 0.10,
    bld_ocean_hut: 0.09, bld_ocean_longhouse: 0.10, bld_ocean_granary: 0.09,
    bld_ocean_workshop: 0.10, bld_ocean_stele: 0.09, bld_ocean_smelter: 0.10,
    bld_ocean_tower: 0.07, bld_ocean_mine: 0.10, bld_ocean_pen: 0.11,
    bld_prop_logs: 0.12, bld_prop_stones: 0.12, bld_prop_kelp_rack: 0.12,
    bld_wonder_land_s1: 0.11, bld_wonder_land_s2: 0.11, bld_wonder_ocean_s1: 0.11, bld_wonder_ocean_s2: 0.11,
    bld_b_house: 0.04, bld_b_villa: 0.04, bld_b_granary: 0.07, bld_b_foundry: 0.04,
    bld_b_kiln: 0.04, bld_b_textile: 0.04, bld_b_market: 0.04, bld_b_bank: 0.04,
    bld_b_wharf: 0.10, bld_b_library: 0.06, bld_b_theatre: 0.05, bld_b_temple: 0.08,
    bld_b_barracks: 0.08, bld_b_mine: 0.05, bld_b_furnace: 0.05,
    bld_b_wonder_land_s1: 0.05, bld_b_wonder_land_s2: 0.05, bld_b_wonder_ocean_s1: 0.05, bld_b_wonder_ocean_s2: 0.05,
    bld_i_house: 0.05, bld_i_insula: 0.05, bld_i_watermill: 0.05, bld_i_silo: 0.05,
    bld_i_iron_mine: 0.07, bld_i_coal_mine: 0.08, bld_i_furnace: 0.05, bld_i_cement: 0.07,
    bld_i_glass: 0.06, bld_i_academy: 0.07, bld_i_observatory: 0.06, bld_i_mint: 0.05,
    bld_i_port: 0.07, bld_i_fortress: 0.07, bld_i_printing: 0.06, bld_i_boiler: 0.08,
    bld_i_wonder_land_s1: 0.05, bld_i_wonder_land_s2: 0.05, bld_i_wonder_ocean_s1: 0.05, bld_i_wonder_ocean_s2: 0.05
  };

  // =========================================================================
  // 4. Deterministic Pre-Seeded Primeval Wilderness (400+ Trees / Kelp / Corals)
  // =========================================================================
  function generateWildernessProps() {
    const rng = mulberry32(20260719);
    const items = [];
    const minDist = 27;

    const cellSz = 26;
    const grid = new Map();
    function canPlace(x, y, rad) {
      const gx = Math.floor(x / cellSz);
      const gy = Math.floor(y / cellSz);
      for (let dy = -2; dy <= 2; dy++) {
        for (let dx = -2; dx <= 2; dx++) {
          const list = grid.get((gx + dx) + ',' + (gy + dy));
          if (!list) continue;
          for (let i = 0; i < list.length; i++) {
            const p = list[i];
            if (Math.hypot(x - p.x, y - p.y) < rad) return false;
          }
        }
      }
      return true;
    }
    function record(item) {
      const gx = Math.floor(item.x / cellSz);
      const gy = Math.floor(item.y / cellSz);
      const key = gx + ',' + gy;
      if (!grid.has(key)) grid.set(key, []);
      grid.get(key).push(item);
      items.push(item);
    }

    for (let attempt = 0; attempt < 3000 && items.length < 415; attempt++) {
      const x = 16 + rng() * (WORLD_W - 32);
      const y = 22 + rng() * (WORLD_H - 38);

      // Keep clear of winding river channel + immediate sandy shoal
      if (riverEdgeSignedDist(x, y) < 16) continue;

      // Keep Day-1 central campfire clearing open (78x56 around 640,360)
      const cDx = (x - CENTER_X) / 78;
      const cDy = (y - CENTER_Y) / 56;
      if (cDx * cDx + cDy * cDy < 1.0) continue;

      const grove = fbm2(x * 0.0068 + 2.3, y * 0.0075 + 4.1);
      const edgeBoost = (x < 210 || x > 1060 || y < 120 || y > 580) ? 0.18 : 0;
      const northCliff = (y < 155 && x > 430 && x < 860);
      const threshold = northCliff ? 0.44 : 0.24;
      if (grove + edgeBoost + rng() * 0.22 < threshold) continue;

      const spacing = northCliff ? 32 : (grove > 0.60 ? 24 : minDist);
      if (!canPlace(x, y, spacing)) continue;

      const roll = rng();
      let landKey, oceanKey, isRock = false, isBush = false;
      const isQuarryCliff = (x > 845 && y < 290) || (y < 140 && x > 440 && x < 840);

      if (isQuarryCliff && roll < 0.30) {
        isRock = true;
        landKey = roll < 0.16 ? 'rock_boulder_1' : 'rock_boulder_2';
        oceanKey = roll < 0.16 ? 'ocean_basalt_1' : 'ocean_basalt_2';
      } else if (roll < 0.062) {
        isRock = true;
        landKey = roll < 0.032 ? 'rock_boulder_1' : 'rock_boulder_2';
        oceanKey = roll < 0.032 ? 'ocean_basalt_1' : 'ocean_basalt_2';
      } else if (roll < 0.14) {
        isBush = true;
        landKey = 'bush_wild_1';
        oceanKey = 'coral_brain_1';
      } else if (y < 230 || x < 240) {
        const tr = rng();
        if (tr < 0.28) landKey = 'tree_pine_1';
        else if (tr < 0.52) landKey = 'tree_pine_2';
        else if (tr < 0.68) landKey = 'tree_oak_1';
        else if (tr < 0.80) landKey = 'tree_oak_2';
        else if (tr < 0.90) landKey = 'tree_cypress_1';
        else landKey = 'tree_autumn_1';

        if (tr < 0.32) oceanKey = 'kelp_tall_1';
        else if (tr < 0.60) oceanKey = 'kelp_tall_2';
        else if (tr < 0.76) oceanKey = 'coral_spire_1';
        else if (tr < 0.90) oceanKey = 'coral_fan_1';
        else oceanKey = 'coral_brain_1';
      } else {
        const tr = rng();
        if (tr < 0.28) landKey = 'tree_oak_1';
        else if (tr < 0.52) landKey = 'tree_oak_2';
        else if (tr < 0.70) landKey = 'tree_oak_3';
        else if (tr < 0.80) landKey = 'tree_pine_1';
        else if (tr < 0.88) landKey = 'tree_cypress_1';
        else landKey = 'tree_autumn_1';

        if (tr < 0.30) oceanKey = 'kelp_tall_1';
        else if (tr < 0.58) oceanKey = 'kelp_tall_2';
        else if (tr < 0.76) oceanKey = 'coral_fan_1';
        else if (tr < 0.90) oceanKey = 'coral_spire_1';
        else oceanKey = 'coral_brain_1';
      }

      record({
        id: items.length,
        x: Math.round(x),
        y: Math.round(y),
        landKey: landKey,
        oceanKey: oceanKey,
        stumpLand: rng() < 0.52 ? 'tree_stump_1' : 'tree_stump_2',
        stumpOcean: 'kelp_cleared_1',
        isRock: isRock,
        isBush: isBush,
        flipX: rng() < 0.5,
        scale: 0.88 + rng() * 0.24,
        phase: rng() * Math.PI * 2,
        autumnConvert: (!isRock && !isBush && landKey.startsWith('tree_oak_') && rng() < 0.36)
      });
    }

    return items;
  }

  const WILDERNESS_PROPS = generateWildernessProps();

  // =========================================================================
  // 5. Dynamic Clearing, Seamless 2:1 Wall Ring, Aqueduct & Building Computer
  // =========================================================================
  function computeCityMetrics(state, profile, isOcean) {
    const era = clamp(Math.floor((state && state.era) || 1), 1, 3);
    const pop = Math.max(1, Math.round((state && state.pop) || 1));
    const totalBld = getTotalBuildings(state);
    const b = (state && state.buildings) || {};
    const wonders = (state && state.wonders) || {};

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

    let roadTier = 0;
    if (era >= 3 && totalBld >= 12) roadTier = 3;
    else if (era >= 2 || totalBld >= 8) roadTier = 2;
    else if (totalBld >= 1 || unlocked.farm || unlocked.quarry || unlocked.river) roadTier = 1;

    const urbanScore = clamp((totalBld * 10 + Math.max(0, pop - 1) * 3.2 + (era - 1) * 90) / 360, 0, 1);
    let centerRx = lerp(76, 305, Math.pow(urbanScore, 0.72));
    let centerRy = lerp(56, 174, Math.pow(urbanScore, 0.72));
    if (wallTier >= 1) {
      centerRx = Math.max(centerRx, 324);
      centerRy = Math.max(centerRy, 134);
    }
    if (wallTier >= 2) {
      centerRx = Math.max(centerRx, 342);
      centerRy = Math.max(centerRy, 174);
    }

    const clearZones = [
      { id: 'center', x: CENTER_X, y: CENTER_Y, rx: centerRx, ry: centerRy }
    ];

    if (bldIndustry > 0 || (totalBld >= 3 && unlocked.industry)) {
      const k = clamp((bldIndustry * 22 + (era - 1) * 35) / 140, 0.18, 1);
      clearZones.push({ id: 'industry', x: 312, y: 226, rx: lerp(88, 172, k), ry: lerp(64, 118, k) });
    }
    if (bldFarm > 0 || unlocked.farm) {
      const k = clamp((bldFarm * 16 + (b.farm || 0) * 14 + (era - 1) * 30) / 150, 0.25, 1);
      clearZones.push({ id: 'farm', x: 316, y: 545, rx: lerp(110, 236, k), ry: lerp(76, 152, k) });
    }
    if (bldQuarry > 0 || unlocked.quarry) {
      const k = clamp((bldQuarry * 24 + (era - 1) * 35) / 130, 0.22, 1);
      clearZones.push({ id: 'quarry', x: 956, y: 218, rx: lerp(84, 144, k), ry: lerp(62, 100, k) });
    }
    if (bldRiver > 0 || unlocked.river) {
      const k = clamp((bldRiver * 26 + (era - 1) * 35) / 130, 0.24, 1);
      clearZones.push({ id: 'river', x: 938, y: 522, rx: lerp(88, 148, k), ry: lerp(68, 118, k) });
    }
    if (acropolisCarved) {
      const k = clamp((bldAcademy * 28 + wonderStages * 18 + (era >= 3 ? 60 : 0)) / 140, 0.40, 1);
      clearZones.push({ id: 'academy', x: 640, y: 134, rx: lerp(136, 232, k), ry: lerp(54, 86, k) });
    }

    const activeRoads = [];
    if (roadTier >= 1) {
      if (bldIndustry > 0 || totalBld >= 2) activeRoads.push('industry');
      if (unlocked.farm || bldFarm > 0) activeRoads.push('farm');
      if (unlocked.quarry || bldQuarry > 0) activeRoads.push('quarry');
      if (unlocked.river || bldRiver > 0) activeRoads.push('river');
      if (acropolisCarved) activeRoads.push('academy');
      if (wallTier >= 1 || era >= 2) activeRoads.push('south');
    }

    const farmCount = getBuildingCount(state, 'farm');
    let activeFarmPlots = 0;
    if (farmCount > 0) {
      activeFarmPlots = clamp(Math.max(2, Math.round(farmCount * 1.45)), 2, FARM_PLOTS.length);
    } else if (unlocked.farm && !isDayOne) {
      activeFarmPlots = 1;
    }

    return {
      era: era,
      pop: pop,
      totalBld: totalBld,
      isDayOne: isDayOne,
      isOcean: isOcean,
      acropolisCarved: acropolisCarved,
      unlocked: unlocked,
      wallTier: wallTier,
      hasAqueduct: hasAqueduct,
      roadTier: roadTier,
      activeRoads: activeRoads,
      clearZones: clearZones,
      activeFarmPlots: activeFarmPlots,
      irrigationCount: getBuildingCount(state, 'irrigation'),
      marketCount: getBuildingCount(state, 'market'),
      harborCount: getBuildingCount(state, 'harbor_wharf'),
      pastureCount: getBuildingCount(state, 'pasture'),
      smelterCount: getBuildingCount(state, 'smelter'),
      boilerCount: getBuildingCount(state, 'steam_boiler'),
      wonderStages: wonderStages,
      wonders: {
        stone: Math.max(0, Math.floor(wonders.stone || 0)),
        bronze: Math.max(0, Math.floor(wonders.bronze || 0)),
        iron: Math.max(0, Math.floor(wonders.iron || 0))
      },
      districtCounts: {
        center: (b.housing || 0) + (b.mansion || 0) + (b.market || 0) + (b.treasury_bank || 0) + (b.culture || 0) + (b.sun_temple || 0) + (era < 3 ? (b.library || 0) : 0),
        industry: bldIndustry,
        farm: bldFarm,
        quarry: bldQuarry,
        river: bldRiver,
        academy: bldAcademy + wonderStages
      }
    };
  }

  // Pixel-exact 2:1 Isometric City Wall & Gatehouse Layout (stepX=27, stepY=13 matches wall_stone_d1/d2 to the pixel!)
  function computeWallPieces(metrics) {
    const pieces = [];
    if (metrics.wallTier < 1) return pieces;

    const isOcean = metrics.isOcean;
    const kH = isOcean ? 'wall_ocean_h' : 'wall_stone_h';
    const kD1 = isOcean ? 'wall_ocean_d1' : 'wall_stone_d1'; // '/' exact slope (dx=+27, dy=-13)
    const kD2 = isOcean ? 'wall_ocean_d2' : 'wall_stone_d2'; // '\' exact slope (dx=+27, dy=+13)
    const kTower = isOcean ? 'wall_tower_ocean' : 'wall_tower_land';
    const kGate = isOcean ? 'wall_gate_ocean' : 'wall_gate_land';
    const showFlags = metrics.era >= 2;

    // ---- INNER HEXAGONAL AO2 CURTAIN WALL (exact 8-step 2:1 isometric flanks!) ----
    // Horizontal flat: nwX=532 .. neX=748 (width 216px)
    // Diagonal 8 steps of (27, 13): dx=216, dy=104 -> topY=258, midY=362, botY=466, W=316, E=964
    const nwX = 532, neX = 748, topY = 258, midY = 362, botY = 466;
    const wTipX = 316, eTipX = 964;
    const DIAG_STEPS = 8;

    // North horizontal curtain wall + North Gatehouse at (640, 258)
    const hOffs = [-82, -50, 50, 82];
    for (let i = 0; i < hOffs.length; i++) {
      pieces.push({ key: kH, x: 640 + hOffs[i], y: topY, kind: 'wall' });
    }
    pieces.push({ key: kGate, x: 640, y: topY + 2, kind: 'gate', banner: showFlags });

    // South horizontal curtain wall + Grand South Gatehouse at (640, 466)
    for (let i = 0; i < hOffs.length; i++) {
      pieces.push({ key: kH, x: 640 + hOffs[i], y: botY, kind: 'wall' });
    }
    pieces.push({ key: kGate, x: 640, y: botY + 2, kind: 'gate', banner: showFlags });

    // Seamless 2:1 diagonal flank builder (zero sawtooth!)
    function addExactIsoFlank(x0, y0, x1, y1, spriteKey, gapStepIdx) {
      const stepDx = (x1 - x0) / DIAG_STEPS; // ±27
      const stepDy = (y1 - y0) / DIAG_STEPS; // ±13
      for (let i = 0; i < DIAG_STEPS; i++) {
        const mx = Math.round(x0 + (i + 0.5) * stepDx);
        const my = Math.round(y0 + (i + 0.5) * stepDy);
        if (gapStepIdx >= 0 && i === gapStepIdx) {
          // Fortified sally-port road gate framed by twin towers at exact joints
          pieces.push({ key: kTower, x: Math.round(x0 + i * stepDx), y: Math.round(y0 + i * stepDy) + 2, kind: 'tower', scale: 0.90 });
          pieces.push({ key: kTower, x: Math.round(x0 + (i + 1) * stepDx), y: Math.round(y0 + (i + 1) * stepDy) + 2, kind: 'tower', scale: 0.90 });
          continue;
        }
        pieces.push({ key: spriteKey, x: mx, y: my, kind: 'wall' });
      }
    }

    // NW flank: W(316,362) -> NW(532,258), dx=+27, dy=-13 => kD1 ('/')
    addExactIsoFlank(wTipX, midY, nwX, topY, kD1, metrics.activeRoads.includes('industry') ? 4 : -1);
    // NE flank: NE(748,258) -> E(964,362), dx=+27, dy=+13 => kD2 ('\')
    addExactIsoFlank(neX, topY, eTipX, midY, kD2, metrics.activeRoads.includes('quarry') ? 3 : -1);
    // SE flank: SE(748,466) -> E(964,362), dx=+27, dy=-13 => kD1 ('/')
    addExactIsoFlank(neX, botY, eTipX, midY, kD1, metrics.activeRoads.includes('river') ? 3 : -1);
    // SW flank: W(316,362) -> SW(532,466), dx=+27, dy=+13 => kD2 ('\')
    addExactIsoFlank(wTipX, midY, nwX, botY, kD2, metrics.activeRoads.includes('farm') ? 4 : -1);

    // 6 Major Corner Towers
    const corners = [
      { x: nwX, y: topY + 2 },
      { x: neX, y: topY + 2 },
      { x: eTipX, y: midY + 2 },
      { x: neX, y: botY + 2 },
      { x: nwX, y: botY + 2 },
      { x: wTipX, y: midY + 2 }
    ];
    for (let i = 0; i < corners.length; i++) {
      pieces.push({ key: kTower, x: corners[i].x, y: corners[i].y, kind: 'tower', banner: showFlags });
    }

    // ---- OUTER ERA-3 IMPERIAL BASTION CURTAIN WALL (Concentric Byzantium/AoE2 Fortress!) ----
    if (metrics.wallTier >= 2) {
      // Southern Outer Imperial Bulwark (y = 532) with Grand Outer South Gatehouse + seamless 2:1 wing spurs
      const outSY = 532;
      const outSXs = [536, 568, 600, 680, 712, 744];
      for (let i = 0; i < outSXs.length; i++) {
        pieces.push({ key: kH, x: outSXs[i], y: outSY, kind: 'wall' });
      }
      pieces.push({ key: kGate, x: 640, y: outSY + 2, kind: 'gate', banner: true });
      pieces.push({ key: kTower, x: 506, y: outSY + 2, kind: 'tower', banner: true });
      pieces.push({ key: kTower, x: 774, y: outSY + 2, kind: 'tower', banner: true });
      // Exact 2:1 diagonal outer bastion flanks capped cleanly with flanking watchtowers
      pieces.push({ key: kD2, x: 492, y: 525, kind: 'wall' });
      pieces.push({ key: kTower, x: 478, y: 519, kind: 'tower', scale: 0.90 });
      pieces.push({ key: kD1, x: 788, y: 525, kind: 'wall' });
      pieces.push({ key: kTower, x: 802, y: 519, kind: 'tower', scale: 0.90 });

      // Northern Acropolis Retaining Curtain Wall (y = 204) framing all 3 Permanent Wonders
      const acY = 204;
      const acLeft = [464, 496, 528, 560, 592];
      const acRight = [688, 720, 752, 784, 816];
      for (let i = 0; i < acLeft.length; i++) {
        pieces.push({ key: kH, x: acLeft[i], y: acY, kind: 'wall' });
      }
      for (let i = 0; i < acRight.length; i++) {
        pieces.push({ key: kH, x: acRight[i], y: acY, kind: 'wall' });
      }
      pieces.push({ key: kGate, x: 640, y: acY + 2, kind: 'gate', banner: true });
      pieces.push({ key: kTower, x: 438, y: acY + 2, kind: 'tower', banner: true });
      pieces.push({ key: kTower, x: 842, y: acY + 2, kind: 'tower', banner: true });
      // Exact 2:1 Acropolis flank ramparts
      pieces.push({ key: kD1, x: 424, y: 211, kind: 'wall' });
      pieces.push({ key: kTower, x: 410, y: 218, kind: 'tower', scale: 0.90 });
      pieces.push({ key: kD2, x: 856, y: 211, kind: 'wall' });
      pieces.push({ key: kTower, x: 870, y: 218, kind: 'tower', scale: 0.90 });
    }

    return pieces;
  }

  // Elevated Stone Aqueduct arches (NE highland spring into Capital & SW farm conduit)
  function computeAqueductPieces(metrics) {
    const pieces = [];
    if (!metrics.hasAqueduct) return pieces;
    const key = metrics.isOcean ? 'aqueduct_seg_ocean' : 'aqueduct_seg_land';
    for (let i = 0; i < 4; i++) {
      pieces.push({ key: key, x: 750 + i * 38, y: 226, kind: 'aqueduct' });
    }
    if (metrics.irrigationCount >= 3 || metrics.era >= 3) {
      for (let i = 0; i < 3; i++) {
        pieces.push({ key: key, x: 454 + i * 38, y: 492, kind: 'aqueduct' });
      }
    }
    return pieces;
  }

  // Compute all placed structures (all 27 building IDs + all 3 permanent Wonders)
  function computePlacedStructures(state, profile, metrics) {
    const placed = [];
    const era = metrics.era;
    const isOcean = metrics.isOcean;
    const b = (state && state.buildings) || {};

    function placeFromSlots(bldId, slotKey, zoneId) {
      const cnt = Math.max(0, Math.floor(b[bldId] || 0));
      if (cnt <= 0) return;
      const slots = BUILDING_SLOTS[slotKey];
      if (!slots || !slots.length) return;
      const spriteKey = getBuildingSpriteKey(bldId, state, profile, isOcean);
      const disp = (window.STARFIRE_CIV_DATA && typeof window.STARFIRE_CIV_DATA.getBuildingDisplay === 'function')
        ? window.STARFIRE_CIV_DATA.getBuildingDisplay(bldId, state, profile || { isAquatic: isOcean })
        : { name: bldId };
      const shown = Math.min(cnt, slots.length);
      for (let i = 0; i < shown; i++) {
        const sl = slots[i];
        placed.push({
          bldId: bldId,
          zoneId: zoneId,
          spriteKey: spriteKey,
          name: disp.name || bldId,
          count: cnt,
          x: sl.x,
          y: sl.y,
          scale: sl.s || 0.96,
          smoke: !!sl.smoke,
          steam: !!sl.steam,
          isWonder: false
        });
      }
    }

    // Center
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

    // Industry NW
    placeFromSlots('lumber_camp', 'lumber_camp', 'industry');
    placeFromSlots('workshop', 'workshop', 'industry');
    placeFromSlots('weaver', 'weaver', 'industry');
    placeFromSlots('smelter', 'smelter', 'industry');
    placeFromSlots('glass_foundry', 'glass_foundry', 'industry');
    placeFromSlots('steam_boiler', 'steam_boiler', 'industry');
    placeFromSlots('shed', 'shed', 'industry');

    // Farm SW (farm = patchwork plots; irrigation = stone canals + aqueduct)
    placeFromSlots('granary', 'granary', 'farm');
    placeFromSlots('pasture', 'pasture', 'farm');
    placeFromSlots('watermill', 'watermill', 'farm');

    // Quarry NE
    placeFromSlots('quarry_pit', 'quarry_pit', 'quarry');
    placeFromSlots('metal_mine', 'metal_mine', 'quarry');
    placeFromSlots('coal_mine', 'coal_mine', 'quarry');

    // River / Harbor SE
    placeFromSlots('hunting_camp', 'hunting_camp', 'river');
    placeFromSlots('fortress', 'fortress', 'river');
    placeFromSlots('harbor_wharf', 'harbor_wharf', 'river');

    // Academy N
    placeFromSlots('observatory', 'observatory', 'academy');
    placeFromSlots('printing_hall', 'printing_hall', 'academy');

    // All 3 Permanent Wonders on Northern Acropolis Ridge
    const wonders = (state && state.wonders) || {};
    const DATA = window.STARFIRE_CIV_DATA;
    for (let i = 0; i < WONDER_SLOTS.length; i++) {
      const ws = WONDER_SLOTS[i];
      const stage = Math.max(0, Math.floor(wonders[ws.key] || 0));
      if (stage <= 0) continue;
      const isS2 = stage >= 3;
      const spriteKey = isOcean
        ? (isS2 ? ws.oceanS2 : ws.oceanS1)
        : (isS2 ? ws.landS2 : ws.landS1);
      const wd = (DATA && typeof DATA.getWonderDisplay === 'function')
        ? DATA.getWonderDisplay(ws.key, profile || { isAquatic: isOcean })
        : { name: ws.key };
      placed.push({
        bldId: 'wonder_' + ws.key,
        zoneId: 'academy',
        spriteKey: spriteKey,
        name: (wd.name || ws.key) + ' (' + stage + '/4阶)',
        count: stage,
        x: ws.x,
        y: ws.y,
        scale: ws.scale,
        isWonder: true,
        wonderStage: stage,
        completed: stage >= 4
      });
    }

    return placed;
  }

  function evaluateClearanceSignedDist(px, py, metrics, structures, wallPieces, aqueductPieces) {
    let minSigned = Infinity;

    for (let i = 0; i < metrics.clearZones.length; i++) {
      const cz = metrics.clearZones[i];
      const dx = px - cz.x;
      const dy = py - cz.y;
      const ang = Math.atan2(dy, dx);
      const wobble = 1.0 + 0.11 * Math.sin(ang * 5 + cz.x * 0.02) + 0.07 * Math.cos(ang * 3 - cz.y * 0.03);
      const effRx = cz.rx * wobble;
      const effRy = cz.ry * wobble;
      const norm = Math.hypot(dx / effRx, dy / effRy);
      const approxDist = (norm - 1.0) * Math.min(effRx, effRy);
      if (approxDist < minSigned) minSigned = approxDist;
    }

    for (let i = 0; i < metrics.activeRoads.length; i++) {
      const roadPts = ROAD_PATHS[metrics.activeRoads[i]];
      if (!roadPts) continue;
      const rd = distToPolyline(px, py, roadPts) - (metrics.roadTier >= 2 ? 22 : 16);
      if (rd < minSigned) minSigned = rd;
    }

    for (let i = 0; i < metrics.activeFarmPlots; i++) {
      const fp = FARM_PLOTS[i];
      const cx = fp.x + fp.w * 0.5;
      const cy = fp.y + fp.h * 0.5;
      const dx = Math.max(0, Math.abs(px - cx) - fp.w * 0.5 - 10);
      const dy = Math.max(0, Math.abs(py - cy) - fp.h * 0.5 - 10);
      const fd = (dx === 0 && dy === 0) ? -32 : Math.hypot(dx, dy);
      if (fd < minSigned) minSigned = fd;
    }

    for (let i = 0; i < structures.length; i++) {
      const st = structures[i];
      const bd = Math.hypot(px - st.x, (py - st.y) * 1.18) - (st.isWonder ? 52 : 38);
      if (bd < minSigned) minSigned = bd;
    }

    for (let i = 0; i < wallPieces.length; i++) {
      const wp = wallPieces[i];
      const wd = Math.hypot(px - wp.x, (py - wp.y) * 1.15) - 34;
      if (wd < minSigned) minSigned = wd;
    }
    for (let i = 0; i < aqueductPieces.length; i++) {
      const aq = aqueductPieces[i];
      const ad = Math.hypot(px - aq.x, (py - aq.y) * 1.15) - 30;
      if (ad < minSigned) minSigned = ad;
    }

    return minSigned;
  }

  function isOnRoadOrFarm(px, py, metrics) {
    for (let i = 0; i < metrics.activeRoads.length; i++) {
      const roadPts = ROAD_PATHS[metrics.activeRoads[i]];
      if (roadPts && distToPolyline(px, py, roadPts) < 20) return true;
    }
    for (let i = 0; i < metrics.activeFarmPlots; i++) {
      const fp = FARM_PLOTS[i];
      if (px >= fp.x - 10 && px <= fp.x + fp.w + 10 && py >= fp.y - 10 && py <= fp.y + fp.h + 10) return true;
    }
    return false;
  }

  // =========================================================================
  // 6. TerrainBaker Static 1280x720 Painter (Bayer-Dithered Painterly AoE2 Ground!)
  // =========================================================================
  function getLandPalette(habitat, seasonIdx) {
    let grassBase = 0x7ca34b;
    let grassDark = 0x688d3d;
    let grassLight = 0x8db457;
    let forestFloor = 0x527532;
    let dirtWarm = 0xb89c6a;
    let dirtDark = 0x94794b;
    let sandShore = 0xd8c28f;
    let cliffTop = 0xa99e85;
    let cliffMid = 0x8d826b;
    let cliffFace = 0x675e4d;

    if (habitat === 'desert') {
      grassBase = 0xbca668; grassDark = 0xa89256; grassLight = 0xcbb678; forestFloor = 0x907d4b;
    } else if (habitat === 'savanna') {
      grassBase = 0x98a64d; grassDark = 0x859442; grassLight = 0xaab75c; forestFloor = 0x707f38;
    } else if (habitat === 'taiga') {
      grassBase = 0x688f4c; grassDark = 0x577c3f; grassLight = 0x79a059; forestFloor = 0x456633;
    } else if (habitat === 'highland') {
      grassBase = 0x7a9952; grassDark = 0x678544; grassLight = 0x8ba860; forestFloor = 0x546f38;
    }

    if (seasonIdx === 2) {
      grassBase = lerpColorHex(grassBase, 0x9ea248, 0.22);
      grassLight = lerpColorHex(grassLight, 0xb8ad52, 0.25);
    } else if (seasonIdx === 3) {
      grassBase = lerpColorHex(grassBase, 0xa8bcb2, 0.24);
      grassLight = lerpColorHex(grassLight, 0xd7e3df, 0.34);
      cliffTop = lerpColorHex(cliffTop, 0xd8e0e6, 0.35);
    }

    return {
      grassBase: grassBase,
      grassDark: grassDark,
      grassLight: grassLight,
      forestFloor: forestFloor,
      dirtWarm: dirtWarm,
      dirtDark: dirtDark,
      sandShore: sandShore,
      cliffTop: cliffTop,
      cliffMid: cliffMid,
      cliffFace: cliffFace,
      waterShallow: 0x3ea8b6,
      waterDeep: 0x1e6e8c,
      roadDirt: 0xb59867,
      roadFlag: 0xc5ab7e,
      roadCobble: 0xc7bea7,
      roadCurb: 0x8b7e68
    };
  }

  function getOceanPalette(seasonIdx) {
    let deep = 0x0e3d52;
    let mid = 0x124e63;
    let sunlit = 0x18637c;
    let reefFlat = 0x22798a;
    if (seasonIdx === 1) {
      sunlit = 0x1a6e88;
      reefFlat = 0x27889a;
    } else if (seasonIdx === 3) {
      deep = 0x0c374f;
      sunlit = 0x185c78;
      reefFlat = 0x24738b;
    }
    return {
      deep: deep,
      mid: mid,
      sunlit: sunlit,
      reefFlat: reefFlat,
      sandShelf: 0x2c8b9c,
      basaltTop: 0x26546c,
      basaltMid: 0x1c4257,
      basaltFace: 0x112b3b,
      veinGlow: 0x38bdf8,
      currentDeep: 0x092c42,
      currentEdge: 0x1a728c,
      roadDirt: 0x257489,
      roadFlag: 0x346f85,
      roadCobble: 0x3b7890,
      roadCurb: 0x5eead4
    };
  }

  // Paint silky 4x4 Bayer-dithered AoE2 ground base onto a 640x360 pixel canvas (2x crisp fine-pixel scale -> 1280x720!)
  // Eliminates 100% of blocky 16x16 square seams and bakes in ~18ms!
  function buildFinePixelGroundCanvas(metrics, habitat, seasonIdx) {
    const cw = 640;
    const ch = 360;
    const canvas = document.createElement('canvas');
    canvas.width = cw;
    canvas.height = ch;
    const ctx = canvas.getContext('2d');
    const imgData = ctx.createImageData(cw, ch);
    const data = imgData.data;

    const isOcean = metrics.isOcean;
    const lp = isOcean ? null : getLandPalette(habitat, seasonIdx);
    const op = isOcean ? getOceanPalette(seasonIdx) : null;

    // 4-stop continuous dithered ground ramp (deep forest/abyss -> dark -> mid -> sunlit)
    const rampHex = isOcean
      ? [op.deep, op.mid, op.sunlit, op.reefFlat, op.sandShelf]
      : [lp.forestFloor, lp.grassDark, lp.grassBase, lp.grassLight, lerpColorHex(lp.grassLight, 0xc3d574, 0.35)];
    const rampRgb = rampHex.map(hexToRgb);
    const earthRgb = hexToRgb(isOcean ? op.sandShelf : lp.dirtWarm);
    const earthDarkRgb = hexToRgb(isOcean ? op.reefFlat : lp.dirtDark);
    const flowerRgb = hexToRgb(isOcean ? 0x67e8f9 : (seasonIdx === 3 ? 0xeaf4f8 : 0xf4e89a));

    const clearZones = metrics.clearZones;
    const czCount = clearZones.length;

    for (let y = 0; y < ch; y++) {
      const wy = y * 2 + 1;
      const bRow = (y & 3) * 4;
      for (let x = 0; x < cw; x++) {
        const wx = x * 2 + 1;
        const bayer = (BAYER4[bRow + (x & 3)] + 0.5) / 16.0;

        // Multi-octave organic sunlit valley elevation/meadow dappled tone
        const n = fbm2(x * 0.022 + 3.1, y * 0.022 + 1.9);
        const micro = hash2i(x * 3 + 5, y * 3 + 11);

        // Soft organic clearing factor (brightens sunlit meadow & blends warm packed earth inside active clearings!)
        let clearWeight = 0;
        let earthWeight = 0;
        for (let ci = 0; ci < czCount; ci++) {
          const cz = clearZones[ci];
          if (cz.id === 'academy') continue;
          const dx = (wx - cz.x) / cz.rx;
          const dy = (wy - cz.y) / cz.ry;
          const d2 = dx * dx + dy * dy;
          if (d2 < 1.35) {
            const d = Math.sqrt(d2) + (n - 0.5) * 0.22;
            const cwLocal = 1.0 - smoothstep(0.68, 1.08, d);
            if (cwLocal > clearWeight) clearWeight = cwLocal;
            const ewLocal = 1.0 - smoothstep(0.18, 0.88, d);
            if (ewLocal > earthWeight) earthWeight = ewLocal;
          }
        }

        // Map continuous meadow/seabed tone through 4x4 Bayer ordered dithering across 5 subtle AoE2 color stops
        const tone = clamp(n * 3.55 + clearWeight * 0.65 + (micro - 0.5) * 0.16, 0, 3.999);
        const idx0 = Math.floor(tone);
        const frac = tone - idx0;
        const pick = (frac > bayer) ? Math.min(4, idx0 + 1) : idx0;

        let r = rampRgb[pick][0];
        let g = rampRgb[pick][1];
        let b = rampRgb[pick][2];

        // Dithered warm settled earth / reef sand blend inside cleared settlement rings
        if (earthWeight > 0.04) {
          const eBlend = clamp(earthWeight * (isOcean ? 0.58 : 0.64) + (n - 0.5) * 0.15, 0, 0.82);
          if (eBlend > bayer * 0.92) {
            const useDark = (micro < 0.36);
            const er = useDark ? earthDarkRgb[0] : earthRgb[0];
            const eg = useDark ? earthDarkRgb[1] : earthRgb[1];
            const eb = useDark ? earthDarkRgb[2] : earthRgb[2];
            r = Math.round(r + (er - r) * 0.62);
            g = Math.round(g + (eg - g) * 0.62);
            b = Math.round(b + (eb - b) * 0.62);
          }
        }

        // Occasional delicate 1-pixel meadow wildflowers (land) / pale reef pebbles (ocean) outside busy earth
        if (clearWeight < 0.25 && micro > 0.992) {
          r = Math.round((r + flowerRgb[0]) * 0.5);
          g = Math.round((g + flowerRgb[1]) * 0.5);
          b = Math.round((b + flowerRgb[2]) * 0.5);
        }

        const off = (y * cw + x) * 4;
        data[off] = r;
        data[off + 1] = g;
        data[off + 2] = b;
        data[off + 3] = 255;
      }
    }

    ctx.putImageData(imgData, 0, 0);
    return canvas;
  }

  function drawRiverPolygonRibbon(g, extraHalfW, color, alpha) {
    const leftPts = [];
    const rightPts = [];
    for (let i = 0; i < RIVER_SAMPLES.length; i++) {
      const p = RIVER_SAMPLES[i];
      const prev = RIVER_SAMPLES[Math.max(0, i - 1)];
      const next = RIVER_SAMPLES[Math.min(RIVER_SAMPLES.length - 1, i + 1)];
      const tx = next.x - prev.x;
      const ty = next.y - prev.y;
      const len = Math.hypot(tx, ty) || 1;
      const nx = -ty / len;
      const ny = tx / len;
      const hw = p.w * 0.5 + extraHalfW;
      leftPts.push(p.x + nx * hw, p.y + ny * hw);
      rightPts.push(p.x - nx * hw, p.y - ny * hw);
    }
    const poly = [];
    for (let i = 0; i < leftPts.length; i += 2) {
      poly.push(Math.round(leftPts[i]), Math.round(leftPts[i + 1]));
    }
    for (let i = rightPts.length - 2; i >= 0; i -= 2) {
      poly.push(Math.round(rightPts[i]), Math.round(rightPts[i + 1]));
    }
    g.beginFill(color, alpha);
    g.drawPolygon(poly);
    g.endFill();
  }

  function drawThickPolyline(g, pts, width, color, alpha) {
    if (!pts || pts.length < 2) return;
    g.lineStyle({ width: width, color: color, alpha: alpha, cap: 'round', join: 'round' });
    g.moveTo(pts[0][0], pts[0][1]);
    for (let i = 1; i < pts.length; i++) {
      g.lineTo(pts[i][0], pts[i][1]);
    }
    g.lineStyle(0);
  }

  function bakeCapitalTerrain(tempContainer, PIXI, metrics, habitat, seasonIdx, structures, wallPieces, aqueductPieces, stumpList, cleanupList) {
    const isOcean = metrics.isOcean;
    const lp = isOcean ? null : getLandPalette(habitat, seasonIdx);
    const op = isOcean ? getOceanPalette(seasonIdx) : null;

    // 1. Silky 4x4 Bayer-Dithered Fine-Pixel AoE2 Ground Canvas (640x360 scaled 2x crisp NEAREST -> 1280x720!)
    const groundCanvas = buildFinePixelGroundCanvas(metrics, habitat, seasonIdx);
    const groundBt = PIXI.BaseTexture.from(groundCanvas, {
      scaleMode: PIXI.SCALE_MODES.NEAREST,
      mipmap: PIXI.MIPMAP_MODES ? PIXI.MIPMAP_MODES.OFF : 0,
      resolution: 1
    });
    const groundTex = new PIXI.Texture(groundBt);
    const groundSprite = new PIXI.Sprite(groundTex);
    groundSprite.scale.set(2, 2);
    tempContainer.addChild(groundSprite);
    cleanupList.push(function () {
      try { groundTex.destroy(true); } catch (_) { /* ignore */ }
    });

    const g = new PIXI.Graphics();

    // 2. Northern Limestone Bluff / Basalt Ridge & NE Quarry Rocky Outcrop
    const cliffTopCol = isOcean ? op.basaltTop : lp.cliffTop;
    const cliffMidCol = isOcean ? op.basaltMid : lp.cliffMid;
    const cliffFaceCol = isOcean ? op.basaltFace : lp.cliffFace;

    if (metrics.acropolisCarved) {
      // Carved Classical AoE2 Terraced Acropolis Plateau (unlocked once Era 2+ / Academy / Wonders begin!)
      g.beginFill(cliffFaceCol, 0.92);
      g.drawPolygon([418, 198, 862, 198, 892, 174, 872, 68, 408, 68, 388, 174]);
      g.endFill();
      g.beginFill(cliffMidCol, 0.96);
      g.drawPolygon([426, 184, 854, 184, 882, 162, 864, 58, 416, 58, 398, 162]);
      g.endFill();
      g.beginFill(cliffTopCol, 0.96);
      g.drawPolygon([442, 174, 838, 174, 862, 148, 848, 52, 432, 52, 418, 148]);
      g.endFill();

      g.beginFill(isOcean ? 0x2c6e86 : lerpColorHex(lp.grassLight, lp.cliffTop, 0.42), 0.72);
      g.drawRoundedRect(466, 70, 348, 96, 22);
      g.endFill();

      // Ceremonial marble/basalt Acropolis stairs
      for (let s = 0; s < 5; s++) {
        g.beginFill(isOcean ? 0x458ba3 : 0xd6ccb6, 0.94);
        g.drawRect(618 - s * 2, 174 + s * 5, 44 + s * 4, 3);
        g.endFill();
        g.beginFill(cliffFaceCol, 0.55);
        g.drawRect(618 - s * 2, 177 + s * 5, 44 + s * 4, 2);
        g.endFill();
      }

      // Wonder plinths appear neatly for constructed or active wonders
      for (let i = 0; i < WONDER_SLOTS.length; i++) {
        const ws = WONDER_SLOTS[i];
        const stage = metrics.wonders[ws.key] || 0;
        if (stage <= 0 && metrics.era < 3) continue;
        g.beginFill(cliffFaceCol, 0.55);
        g.drawEllipse(ws.x, ws.y + 4, 36, 14);
        g.endFill();
        g.beginFill(isOcean ? 0x3b86a1 : 0xcfc4ac, 0.88);
        g.drawEllipse(ws.x, ws.y + 1, 32, 12);
        g.endFill();
        if (isOcean) {
          g.lineStyle(1, op.veinGlow, 0.45);
          g.drawEllipse(ws.x, ws.y + 1, 28, 10);
          g.lineStyle(0);
        }
      }
    } else {
      // Day-1 Untouched Wild Northern Limestone / Basalt Escarpment (zero man-made stairs or plinths!)
      g.beginFill(cliffFaceCol, 0.65);
      g.drawEllipse(640, 102, 236, 70);
      g.endFill();
      g.beginFill(cliffMidCol, 0.72);
      g.drawEllipse(640, 94, 218, 60);
      g.endFill();
      g.beginFill(isOcean ? op.sunlit : lp.grassDark, 0.62);
      g.drawEllipse(640, 86, 198, 48);
      g.endFill();
    }

    // NE Quarry Rocky Cliff Bluff (organic stratified outcrop around 960, 225)
    g.beginFill(cliffFaceCol, 0.84);
    g.drawEllipse(966, 212, 106, 72);
    g.endFill();
    g.beginFill(cliffMidCol, 0.90);
    g.drawEllipse(962, 204, 96, 64);
    g.endFill();
    g.beginFill(cliffTopCol, 0.88);
    g.drawEllipse(956, 198, 84, 54);
    g.endFill();
    for (let k = 0; k < 14; k++) {
      const kx = 886 + ((k * 37) % 146);
      const ky = 160 + ((k * 23) % 86);
      g.beginFill(isOcean ? op.veinGlow : 0x5c5344, isOcean ? 0.42 : 0.34);
      g.drawRect(kx, ky, 10 + (k % 4) * 4, 3);
      g.endFill();
    }

    // 3. Fresh Tilled Earth Rings under Felled Tree Stumps along the Logging Frontier!
    for (let i = 0; i < stumpList.length; i++) {
      const st = stumpList[i];
      g.beginFill(isOcean ? 0x267e90 : lp.dirtDark, 0.44);
      g.drawEllipse(st.x, st.y + 1, 12, 6.5);
      g.endFill();
      g.beginFill(isOcean ? 0x3596a8 : lp.dirtWarm, 0.42);
      g.drawEllipse(st.x, st.y, 8, 4.5);
      g.endFill();
    }

    // 4. Patchwork Golden Farmland / Bioluminescent Sea-Farm Kelp Plots (SW Valley)
    if (metrics.activeFarmPlots > 0) {
      const landCropBase = [0xd8b354, 0xc69f42, 0xa8c256, 0x997446];
      const landCropRow  = [0xe6c86e, 0xb28a30, 0x8ea93e, 0x7b5c34];
      const oceanCropBase = [0x1d8f86, 0x2bb09e, 0x167478, 0x249b8d];
      const oceanCropRow  = [0x38d9c0, 0x5eead4, 0x22999e, 0x43c6b4];

      for (let i = 0; i < metrics.activeFarmPlots; i++) {
        const fp = FARM_PLOTS[i];
        const stIdx = fp.style % 4;
        const baseC = isOcean ? oceanCropBase[stIdx] : landCropBase[stIdx];
        const rowC = isOcean ? oceanCropRow[stIdx] : landCropRow[stIdx];
        const borderC = isOcean ? 0x144e5c : 0x6f5534;

        g.beginFill(borderC, 0.85);
        g.drawRoundedRect(fp.x - 2, fp.y - 2, fp.w + 4, fp.h + 4, 3);
        g.endFill();

        g.beginFill(baseC, 0.96);
        g.drawRect(fp.x, fp.y, fp.w, fp.h);
        g.endFill();

        for (let fy = fp.y + 4; fy < fp.y + fp.h - 2; fy += 5) {
          g.beginFill(rowC, 0.72);
          g.drawRect(fp.x + 2, fy, fp.w - 4, 2);
          g.endFill();
        }
        g.beginFill(isOcean ? 0x67e8f9 : 0x5e4226, 0.85);
        g.drawRect(fp.x - 1, fp.y - 1, 3, 3);
        g.drawRect(fp.x + fp.w - 2, fp.y - 1, 3, 3);
        g.drawRect(fp.x - 1, fp.y + fp.h - 2, 3, 3);
        g.drawRect(fp.x + fp.w - 2, fp.y + fp.h - 2, 3, 3);
        g.endFill();
      }
    }

    // 5. Stone-Lined Irrigation Canals neatly threading BETWEEN farm plot rows & columns!
    if (metrics.irrigationCount > 0) {
      const canalCount = Math.min(IRRIGATION_CANALS.length, metrics.irrigationCount);
      for (let i = 0; i < canalCount; i++) {
        const pts = IRRIGATION_CANALS[i];
        drawThickPolyline(g, pts, 11, isOcean ? 0x1d5268 : 0x998e78, 0.96);
        drawThickPolyline(g, pts, 7, isOcean ? 0x22d3ee : 0x2b94b4, 0.96);
        drawThickPolyline(g, pts, 2.5, isOcean ? 0x99f6e4 : 0x67d4ea, 0.78);
      }
    }

    // 6. Organic Radiating Road Network & Central Imperial Plaza
    if (metrics.roadTier >= 1) {
      const rW = metrics.roadTier === 1 ? 12 : (metrics.roadTier === 2 ? 18 : 22);
      const edgeCol = isOcean ? 0x19475b : (metrics.roadTier >= 3 ? lp.roadCurb : lp.dirtDark);
      const fillCol = isOcean
        ? (metrics.roadTier === 1 ? op.roadDirt : (metrics.roadTier === 2 ? op.roadFlag : op.roadCobble))
        : (metrics.roadTier === 1 ? lp.roadDirt : (metrics.roadTier === 2 ? lp.roadFlag : lp.roadCobble));

      for (let i = 0; i < metrics.activeRoads.length; i++) {
        const pts = ROAD_PATHS[metrics.activeRoads[i]];
        if (!pts) continue;
        drawThickPolyline(g, pts, rW + 4, edgeCol, 0.85);
      }
      if (metrics.roadTier >= 2) {
        g.lineStyle(18, edgeCol, 0.80);
        g.drawEllipse(CENTER_X, CENTER_Y, 128, 72);
        g.lineStyle(0);
      }
      for (let i = 0; i < metrics.activeRoads.length; i++) {
        const pts = ROAD_PATHS[metrics.activeRoads[i]];
        if (!pts) continue;
        drawThickPolyline(g, pts, rW, fillCol, 0.94);
      }
      if (metrics.roadTier >= 2) {
        g.lineStyle(13, fillCol, 0.92);
        g.drawEllipse(CENTER_X, CENTER_Y, 128, 72);
        g.lineStyle(0);
      }

      if (metrics.roadTier >= 2) {
        const paverLight = isOcean ? 0x5eead4 : 0xe0d7c3;
        const paverDark = isOcean ? 0x1d4b60 : 0x988e79;
        for (let i = 0; i < metrics.activeRoads.length; i++) {
          const pts = ROAD_PATHS[metrics.activeRoads[i]];
          if (!pts) continue;
          for (let s = 0; s < pts.length - 1; s++) {
            const ax = pts[s][0], ay = pts[s][1];
            const bx = pts[s + 1][0], by = pts[s + 1][1];
            const segLen = Math.hypot(bx - ax, by - ay);
            const steps = Math.max(2, Math.floor(segLen / 16));
            for (let k = 1; k < steps; k++) {
              const t = k / steps;
              const rx = Math.round(lerp(ax, bx, t));
              const ry = Math.round(lerp(ay, by, t));
              g.beginFill(k % 2 === 0 ? paverLight : paverDark, metrics.roadTier >= 3 ? 0.55 : 0.35);
              g.drawRect(rx - 3, ry - 1, 6, 2);
              g.endFill();
            }
          }
        }
      }
    }

    // 7. Central Camp Clearing (Day 1 / Era 1) OR Grand Paved Imperial Plaza (Era 2-3!)
    if (metrics.era === 1 || metrics.roadTier <= 1) {
      g.beginFill(isOcean ? 0x20687d : lp.dirtDark, 0.52);
      g.drawEllipse(CENTER_X, CENTER_Y + 2, 46, 30);
      g.endFill();
      g.beginFill(isOcean ? 0x2c8398 : lp.dirtWarm, 0.72);
      g.drawEllipse(CENTER_X, CENTER_Y + 1, 34, 22);
      g.endFill();
      if (isOcean) {
        g.beginFill(0x0c3448, 0.85);
        g.drawEllipse(CENTER_X, CENTER_Y + 2, 22, 12);
        g.endFill();
        g.beginFill(0x22d3ee, 0.45);
        g.drawEllipse(CENTER_X, CENTER_Y + 2, 14, 7);
        g.endFill();
      }
    } else {
      const plazaRx = metrics.roadTier >= 3 ? 74 : 58;
      const plazaRy = metrics.roadTier >= 3 ? 45 : 36;
      g.beginFill(isOcean ? 0x1a4a60 : 0x8d826e, 0.94);
      g.drawEllipse(CENTER_X, CENTER_Y + 2, plazaRx + 4, plazaRy + 3);
      g.endFill();
      g.beginFill(isOcean ? 0x2e6f88 : 0xd4cab4, 0.96);
      g.drawEllipse(CENTER_X, CENTER_Y, plazaRx, plazaRy);
      g.endFill();
      g.lineStyle(2, isOcean ? 0x5eead4 : 0xb3a58c, 0.80);
      g.drawEllipse(CENTER_X, CENTER_Y, plazaRx * 0.68, plazaRy * 0.68);
      g.lineStyle(1, isOcean ? 0x99f6e4 : 0xebe3d2, 0.68);
      g.drawEllipse(CENTER_X, CENTER_Y, plazaRx * 0.36, plazaRy * 0.36);
      g.lineStyle(0);
      for (let a = 0; a < 8; a++) {
        const ang = (Math.PI * 2 * a) / 8;
        g.lineStyle(1, isOcean ? 0x1e566e : 0xa69a82, 0.55);
        g.moveTo(CENTER_X + Math.cos(ang) * 16, CENTER_Y + Math.sin(ang) * 10);
        g.lineTo(CENTER_X + Math.cos(ang) * (plazaRx - 4), CENTER_Y + Math.sin(ang) * (plazaRy - 3));
      }
      g.lineStyle(0);

      // Ornate Central Eternal-Flame Brazier Monument (Land) / Hydrothermal Spire Core (Ocean)
      g.beginFill(isOcean ? 0x133548 : 0x736855, 0.95);
      g.drawEllipse(CENTER_X, CENTER_Y + 4, 22, 12);
      g.endFill();
      g.beginFill(isOcean ? 0x357c96 : 0xcfc2a8, 0.98);
      g.drawEllipse(CENTER_X, CENTER_Y + 1, 18, 9.5);
      g.endFill();
      g.beginFill(isOcean ? 0x102d3e : 0x574d3d, 0.98);
      g.drawEllipse(CENTER_X, CENTER_Y - 1, 12, 6);
      g.endFill();
      g.beginFill(isOcean ? 0x22d3ee : 0xf59e0b, 0.92);
      g.drawEllipse(CENTER_X, CENTER_Y - 2, 8, 4);
      g.endFill();
    }

    // 8. City Wall & Aqueduct Stone Footing Aprons
    if (wallPieces.length > 0) {
      for (let i = 0; i < wallPieces.length; i++) {
        const wp = wallPieces[i];
        g.beginFill(isOcean ? 0x153b4f : 0x7c725d, 0.42);
        g.drawEllipse(wp.x, wp.y + 3, wp.kind === 'gate' ? 28 : 18, wp.kind === 'gate' ? 11 : 7);
        g.endFill();
      }
    }
    if (aqueductPieces.length > 0) {
      for (let i = 0; i < aqueductPieces.length; i++) {
        const aq = aqueductPieces[i];
        g.beginFill(isOcean ? 0x13384a : 0x726956, 0.42);
        g.drawEllipse(aq.x, aq.y + 3, 21, 7);
        g.endFill();
      }
    }

    // 9. Ground Contact Shadows under Placed Structures
    for (let i = 0; i < structures.length; i++) {
      const st = structures[i];
      const rx = st.isWonder ? 32 : 22;
      const ry = st.isWonder ? 11 : 8;
      g.beginFill(isOcean ? 0x071e2d : 0x3b4724, 0.34);
      g.drawEllipse(st.x, st.y + 2, rx, ry);
      g.endFill();
    }

    // 10. Winding River / Deep Current Channel Shoals & Base Waterbed
    drawRiverPolygonRibbon(g, 13, isOcean ? op.sandShelf : lp.sandShore, 0.94);
    drawRiverPolygonRibbon(g, 5, isOcean ? op.currentEdge : lp.waterShallow, 0.96);
    drawRiverPolygonRibbon(g, -6, isOcean ? op.currentDeep : lp.waterDeep, 0.98);

    // Timber / Basalt Harbor Wharf Piers jutting into SE river bay
    if (metrics.harborCount > 0 || (metrics.era >= 2 && metrics.unlocked.river)) {
      const pierCol = isOcean ? 0x31667c : 0x8b6743;
      const pierHi = isOcean ? 0x5eead4 : 0xb58d5e;
      g.beginFill(pierCol, 0.96);
      g.drawRect(988, 498, 36, 12);
      g.drawRect(972, 550, 34, 11);
      g.endFill();
      g.beginFill(pierHi, 0.72);
      g.drawRect(989, 499, 34, 3);
      g.drawRect(973, 551, 32, 3);
      g.endFill();
    }

    tempContainer.addChild(g);
  }

  function drawAnimatedWaterOverlay(waterGfx, metrics) {
    waterGfx.clear();
    const isOcean = metrics.isOcean;
    const shallowCol = isOcean ? 0x1a7894 : 0x329db0;
    const deepCol = isOcean ? 0x0b3650 : 0x1d6c8e;
    drawRiverPolygonRibbon(waterGfx, 4, shallowCol, 0.96);
    drawRiverPolygonRibbon(waterGfx, -7, deepCol, 0.98);

    if (metrics.irrigationCount > 0) {
      const canalCount = Math.min(IRRIGATION_CANALS.length, metrics.irrigationCount);
      for (let i = 0; i < canalCount; i++) {
        drawThickPolyline(waterGfx, IRRIGATION_CANALS[i], 6.5, isOcean ? 0x22b8cf : 0x329eb8, 0.95);
      }
    }
  }

  // =========================================================================
  // 7. Living Citizens, Wildlife, Caravans & Sailing Ships Simulation
  // =========================================================================
  function createLivingActors(metrics, speciesId) {
    const rng = mulberry32(88421 + metrics.era * 131 + metrics.pop * 17);
    const isOcean = metrics.isOcean;
    const citizens = [];
    const targetPop = clamp(Math.round(metrics.pop), 1, 28);
    const roadKeys = metrics.activeRoads.length > 0 ? metrics.activeRoads : [];

    for (let i = 0; i < targetPop; i++) {
      if (metrics.isDayOne || i === 0) {
        const ang = 0.7 + i * 2.1;
        const rad = 28 + (i % 3) * 10;
        citizens.push({
          idx: i,
          speciesId: speciesId,
          mode: 'camp',
          homeX: CENTER_X,
          homeY: CENTER_Y + 4,
          x: CENTER_X + Math.cos(ang) * rad,
          y: CENTER_Y + 4 + Math.sin(ang) * rad * 0.65,
          ang: ang,
          orbitRx: 26 + rng() * 18,
          orbitRy: 16 + rng() * 12,
          speed: 0.42 + rng() * 0.28,
          bobPhase: rng() * Math.PI * 2,
          flipX: false,
          sprite: null
        });
      } else if (roadKeys.length > 0 && i % 3 !== 0) {
        const rk = roadKeys[i % roadKeys.length];
        const pts = ROAD_PATHS[rk];
        const u = rng();
        const dir = rng() < 0.5 ? 1 : -1;
        const pos = samplePolyline(pts, u);
        citizens.push({
          idx: i,
          speciesId: speciesId,
          mode: 'road',
          pts: pts,
          u: u,
          dir: dir,
          laneOff: (rng() - 0.5) * 10,
          speed: 0.045 + rng() * 0.035,
          x: pos.x,
          y: pos.y,
          bobPhase: rng() * Math.PI * 2,
          flipX: dir < 0,
          sprite: null
        });
      } else {
        const cz = metrics.clearZones[i % metrics.clearZones.length];
        const ang = rng() * Math.PI * 2;
        const rx = Math.min(72, cz.rx * 0.45) * (0.4 + rng() * 0.5);
        const ry = Math.min(48, cz.ry * 0.45) * (0.4 + rng() * 0.5);
        citizens.push({
          idx: i,
          speciesId: speciesId,
          mode: 'camp',
          homeX: cz.x,
          homeY: cz.y,
          x: cz.x + Math.cos(ang) * rx,
          y: cz.y + Math.sin(ang) * ry,
          ang: ang,
          orbitRx: rx,
          orbitRy: ry,
          speed: (rng() < 0.5 ? 1 : -1) * (0.28 + rng() * 0.30),
          bobPhase: rng() * Math.PI * 2,
          flipX: false,
          sprite: null
        });
      }
    }

    const wildlife = [];
    const wildSpots = [
      { x: 158, y: 348, r: 44 },
      { x: 196, y: 656, r: 42 },
      { x: 548, y: 642, r: 44 },
      { x: 804, y: 622, r: 46 },
      { x: 1134, y: 610, r: 40 },
      { x: 1100, y: 122, r: 36 }
    ];
    for (let i = 0; i < wildSpots.length; i++) {
      const sp = wildSpots[i];
      if (!isOcean && riverEdgeSignedDist(sp.x, sp.y) < 20) continue;
      const key = isOcean
        ? (i % 3 === 0 ? 'spr_jelly_glow' : (i % 2 === 0 ? 'spr_reef_fish' : 'spr_sea_prey'))
        : 'spr_deer_prey';
      wildlife.push({
        key: key,
        homeX: sp.x,
        homeY: sp.y,
        rx: sp.r * 0.7,
        ry: sp.r * 0.42,
        ang: rng() * Math.PI * 2,
        speed: (rng() < 0.5 ? 1 : -1) * (0.22 + rng() * 0.22),
        x: sp.x,
        y: sp.y,
        scale: isOcean ? 0.92 : 0.86,
        phase: rng() * Math.PI * 2,
        isJelly: key === 'spr_jelly_glow',
        sprite: null
      });
    }

    if (metrics.pastureCount > 0) {
      const pCount = Math.min(5, metrics.pastureCount * 2);
      for (let i = 0; i < pCount; i++) {
        const homeX = 166 + (i % 3) * 26 - 20;
        const homeY = 492 + Math.floor(i / 3) * 18;
        wildlife.push({
          key: isOcean ? 'spr_reef_fish' : 'spr_livestock_sheep',
          homeX: homeX,
          homeY: homeY,
          rx: 16,
          ry: 9,
          ang: rng() * Math.PI * 2,
          speed: 0.35 + rng() * 0.25,
          x: homeX,
          y: homeY,
          scale: 0.82,
          phase: rng() * Math.PI * 2,
          isJelly: false,
          sprite: null
        });
      }
    }

    const caravans = [];
    if (metrics.marketCount > 0 && roadKeys.length > 0) {
      const cCount = clamp(metrics.marketCount + (metrics.era >= 3 ? 1 : 0), 1, 3);
      for (let i = 0; i < cCount; i++) {
        const rk = roadKeys[i % roadKeys.length];
        caravans.push({
          key: isOcean ? 'spr_ocean_convoy' : 'spr_caravan_cart',
          pts: ROAD_PATHS[rk],
          u: (i * 0.37 + 0.15) % 1,
          dir: i % 2 === 0 ? 1 : -1,
          speed: 0.042 + i * 0.006,
          x: CENTER_X,
          y: CENTER_Y,
          sprite: null
        });
      }
    }

    const ships = [];
    if (metrics.harborCount > 0 || (metrics.era >= 2 && metrics.unlocked.river)) {
      const sCount = clamp(Math.max(1, metrics.harborCount + (metrics.era >= 3 ? 1 : 0)), 1, 3);
      const shipKey = isOcean
        ? (metrics.era >= 3 ? 'spr_iron_sub_freighter' : 'spr_bronze_sub_pod')
        : (metrics.era >= 3 ? 'spr_iron_carrack' : 'spr_bronze_galley');
      for (let i = 0; i < sCount; i++) {
        ships.push({
          key: shipKey,
          u: (0.16 + i * 0.31) % 0.92,
          dir: i % 2 === 0 ? 1 : -1,
          speed: 0.024 + i * 0.005,
          laneOff: (i - 1) * 10,
          x: 1044,
          y: 500,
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

  function samplePolyline(pts, u) {
    if (!pts || pts.length === 0) return { x: CENTER_X, y: CENTER_Y, dx: 1, dy: 0 };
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

  // =========================================================================
  // 8. Sprite Helper & Texture Binding
  // =========================================================================
  function createAnchoredSprite(PIXI, core, key, x, y, scale, fallbackAnchorY, pendingList) {
    const tex = core.assets.getTexture(key);
    const sp = new PIXI.Sprite(tex || PIXI.Texture.EMPTY);
    sp.position.set(Math.round(x), Math.round(y));

    function applyAnchorAndScale(loadedTex) {
      const meta = core.assets.getFrameMeta(key);
      if (meta && typeof meta.anchorX === 'number' && typeof meta.anchorY === 'number') {
        sp.anchor.set(meta.anchorX, meta.anchorY);
      } else if (FOOT_INSET[key] !== undefined) {
        sp.anchor.set(0.5, 1.0 - FOOT_INSET[key]);
      } else {
        sp.anchor.set(0.5, fallbackAnchorY !== undefined ? fallbackAnchorY : 0.88);
      }
      if (typeof scale === 'object' && scale && scale.targetH) {
        const h = (meta && meta.origH) || (loadedTex && loadedTex.height) || 48;
        const sc = scale.targetH / Math.max(1, h);
        sp.scale.set(sc, sc);
      } else {
        const sc = typeof scale === 'number' ? scale : 1;
        sp.scale.set(sc, sc);
      }
    }

    applyAnchorAndScale(tex);
    if (!tex && pendingList) {
      pendingList.push({ sprite: sp, key: key, apply: applyAnchorAndScale });
    }
    return sp;
  }

  // =========================================================================
  // 9. District Heraldic Banner Pills (Razor-Sharp Resolution-2 AoE2 Badges)
  // =========================================================================
  function buildDistrictBanners(PIXI, m, state, profile) {
    const oldKids = m.bannerContainer.removeChildren();
    for (let i = 0; i < oldKids.length; i++) {
      try { oldKids[i].destroy({ children: true, texture: true, baseTexture: true }); } catch (_) { /* ignore */ }
    }
    m.banners = [];

    const isOcean = m.metrics.isOcean;
    const isDayOne = m.metrics.isDayOne;

    for (let i = 0; i < DISTRICTS.length; i++) {
      const d = DISTRICTS[i];
      const unlocked = m.metrics.unlocked[d.id];
      const bCount = m.metrics.districtCounts[d.id] || 0;
      const name = getZoneLabel(d.id, state, profile, isOcean);

      const pill = new PIXI.Container();
      pill.name = 'banner_' + d.id;
      const labelStr = unlocked
        ? (bCount > 0 ? name + ' · ' + bCount : name)
        : ('🔒 ' + name);

      const txt = new PIXI.Text(labelStr, {
        fontFamily: 'system-ui, "PingFang SC", "Microsoft YaHei", sans-serif',
        fontSize: 12,
        fontWeight: '700',
        fill: unlocked ? (isOcean ? '#ecfeff' : '#fef9c3') : '#cbd5e1',
        stroke: '#0b1220',
        strokeThickness: 2.5
      });
      txt.resolution = 2;

      const padX = 10;
      const bw = Math.ceil(txt.width) + padX * 2;
      const bh = 22;

      const bg = new PIXI.Graphics();
      function drawBg(isHovered) {
        bg.clear();
        const fillC = unlocked
          ? (isOcean ? (isHovered ? 0x0e4f68 : 0x0b2c3f) : (isHovered ? 0x452d14 : 0x24190d))
          : (isHovered ? 0x1e293b : 0x0f172a);
        const borderC = unlocked
          ? (isOcean ? (isHovered ? 0x67e8f9 : 0x22d3ee) : (isHovered ? 0xfde047 : 0xd97706))
          : 0x64748b;
        const bgAlpha = unlocked ? (isHovered ? 0.94 : 0.82) : (isHovered ? 0.84 : 0.62);
        bg.lineStyle(isHovered ? 2 : 1.5, borderC, unlocked ? 0.95 : 0.55);
        bg.beginFill(fillC, bgAlpha);
        bg.drawRoundedRect(-bw * 0.5, -bh * 0.5, bw, bh, 6);
        bg.endFill();
        bg.lineStyle(0);
        bg.beginFill(borderC, unlocked ? 0.9 : 0.5);
        bg.drawPolygon([-4, bh * 0.5, 4, bh * 0.5, 0, bh * 0.5 + 4]);
        bg.endFill();
      }
      drawBg(false);

      txt.anchor.set(0.5, 0.5);
      txt.position.set(0, 0);
      pill.addChild(bg);
      pill.addChild(txt);

      const bx = d.x;
      const by = d.id === 'center' ? (isDayOne ? 314 : 326) : d.bannerY;
      pill.position.set(bx, by);
      pill.alpha = isDayOne ? (d.id === 'center' ? 0.92 : (unlocked ? 0.72 : 0.46)) : (unlocked ? 0.95 : 0.72);
      m.bannerContainer.addChild(pill);

      m.banners.push({
        id: d.id,
        x: bx,
        y: by,
        w: bw,
        h: bh,
        unlocked: unlocked,
        name: name,
        pill: pill,
        drawBg: drawBg,
        hovered: false
      });
    }
  }

  // =========================================================================
  // 10. Rebuild World Objects (Y-Sorted Trees, Stumps, Walls, Buildings, Wonders, Actors)
  // =========================================================================
  function rebuildCapitalWorld(core, m, state, profile) {
    const PIXI = core.PIXI || window.PIXI;
    const isOcean = detectIsOcean(state, profile);
    const habitat = getHabitatId(state);
    const seasonProgress = getSeasonProgress(state);
    const seasonIdx = Math.floor(seasonProgress) % 4;
    const speciesId = getSpeciesId(state, isOcean);

    const metrics = computeCityMetrics(state, profile, isOcean);
    const structures = computePlacedStructures(state, profile, metrics);
    const wallPieces = computeWallPieces(metrics);
    const aqueductPieces = computeAqueductPieces(metrics);

    m.isOcean = isOcean;
    m.metrics = metrics;
    m.structures = structures;
    m.wallPieces = wallPieces;
    m.aqueductPieces = aqueductPieces;

    const standingTrees = [];
    const stumpList = [];
    const standingRocks = [];

    for (let i = 0; i < WILDERNESS_PROPS.length; i++) {
      const wp = WILDERNESS_PROPS[i];
      const sd = evaluateClearanceSignedDist(wp.x, wp.y, metrics, structures, wallPieces, aqueductPieces);

      if (wp.isRock) {
        if (sd >= -6 && !isOnRoadOrFarm(wp.x, wp.y, metrics)) {
          standingRocks.push(wp);
        }
        continue;
      }

      const manuallyFelled = m.manuallyFelledIds.has(wp.id);

      if (sd < -28) {
        continue;
      } else if ((sd < 0 || manuallyFelled) && !isOnRoadOrFarm(wp.x, wp.y, metrics)) {
        if (!wp.isBush) {
          stumpList.push(wp);
        }
      } else if (sd >= 0 && !manuallyFelled) {
        standingTrees.push(wp);
      }
    }

    m.standingTrees = standingTrees;
    m.stumpList = stumpList;

    // Re-bake static 1280x720 Terrain RenderTexture ONLY when terrain signature changes!
    const bakeSig = [
      isOcean ? 'O' : 'L',
      habitat,
      metrics.era,
      seasonIdx,
      metrics.acropolisCarved ? 1 : 0,
      Math.round(metrics.clearZones[0].rx / 12),
      metrics.clearZones.length,
      metrics.wallTier,
      metrics.hasAqueduct ? 1 : 0,
      metrics.roadTier,
      metrics.activeRoads.join(','),
      metrics.activeFarmPlots,
      metrics.irrigationCount,
      metrics.harborCount,
      metrics.wonderStages,
      stumpList.length,
      structures.length,
      m.manuallyFelledIds.size
    ].join('|');

    if (bakeSig !== m.lastBakeSignature || m.forceRebake) {
      m.forceRebake = false;
      m.lastBakeSignature = bakeSig;
      const cleanupList = [];
      try {
        m.terrainBaker.bake(function (temp) {
          bakeCapitalTerrain(temp, PIXI, metrics, habitat, seasonIdx, structures, wallPieces, aqueductPieces, stumpList, cleanupList);
        });
      } finally {
        for (let i = 0; i < cleanupList.length; i++) {
          cleanupList[i]();
        }
      }
      drawAnimatedWaterOverlay(m.waterGfx, metrics);
    }

    // Clear and rebuild Y-sorted worldObjects container
    const oldObjs = m.worldObjects.removeChildren();
    for (let i = 0; i < oldObjs.length; i++) {
      try { oldObjs[i].destroy({ children: true, texture: false, baseTexture: false }); } catch (_) { /* ignore */ }
    }
    m.pendingTextures = [];
    m.swayTreeNodes = [];
    m.clickableWalls = [];
    m.clickableTrees = [];
    m.smokeEmitters = [];

    // 1. Stumps along the Active Logging Frontier
    for (let i = 0; i < stumpList.length; i++) {
      const st = stumpList[i];
      const key = isOcean ? st.stumpOcean : st.stumpLand;
      const sp = createAnchoredSprite(PIXI, core, key, st.x, st.y, st.scale * 0.95, 0.78, m.pendingTextures);
      if (st.flipX) sp.scale.x = -Math.abs(sp.scale.x);
      sp.zIndex = Math.round(st.y);
      m.worldObjects.addChild(sp);
    }

    // 2. Standing Rocks / Basalt Boulders
    for (let i = 0; i < standingRocks.length; i++) {
      const rk = standingRocks[i];
      const key = isOcean ? rk.oceanKey : rk.landKey;
      const sp = createAnchoredSprite(PIXI, core, key, rk.x, rk.y, rk.scale * 0.96, 0.82, m.pendingTextures);
      if (rk.flipX) sp.scale.x = -Math.abs(sp.scale.x);
      sp.zIndex = Math.round(rk.y);
      m.worldObjects.addChild(sp);
    }

    // 3. Standing Primeval Wilderness Trees / Giant Kelp & Corals
    for (let i = 0; i < standingTrees.length; i++) {
      const tr = standingTrees[i];
      let key = isOcean ? tr.oceanKey : tr.landKey;
      if (!isOcean && seasonIdx === 2 && tr.autumnConvert) {
        key = 'tree_autumn_1';
      }
      const sp = createAnchoredSprite(PIXI, core, key, tr.x, tr.y, tr.scale, 0.88, m.pendingTextures);
      const baseScaleX = tr.flipX ? -Math.abs(sp.scale.x) : Math.abs(sp.scale.x);
      sp.scale.x = baseScaleX;
      sp.zIndex = Math.round(tr.y);
      m.worldObjects.addChild(sp);

      if (!tr.isBush) {
        m.swayTreeNodes.push({ sprite: sp, phase: tr.phase, amp: isOcean ? 0.048 : 0.018 });
        m.clickableTrees.push({ id: tr.id, x: tr.x, y: tr.y, sprite: sp });
      }
    }

    // 4. Central Camp Hearth Sprite (Era 1: iconic camp_hearth_land / camp_hearth_ocean; Era 2-3: Eternal Plaza Brazier baked + animated!)
    if (metrics.era === 1 || metrics.roadTier <= 1) {
      const hearthKey = isOcean ? 'camp_hearth_ocean' : 'camp_hearth_land';
      const hearthSp = createAnchoredSprite(PIXI, core, hearthKey, CENTER_X, CENTER_Y + 4, 1.12, 0.8333, m.pendingTextures);
      hearthSp.zIndex = Math.round(CENTER_Y + 4);
      m.worldObjects.addChild(hearthSp);
      m.hearthSprite = hearthSp;
    } else {
      m.hearthSprite = null;
    }

    // 5. Elevated Stone Aqueduct Arches
    for (let i = 0; i < aqueductPieces.length; i++) {
      const aq = aqueductPieces[i];
      const sp = createAnchoredSprite(PIXI, core, aq.key, aq.x, aq.y, 1.0, 0.875, m.pendingTextures);
      sp.zIndex = Math.round(aq.y);
      m.worldObjects.addChild(sp);
    }

    // 6. Concentric AoE2 City Walls, Towers & Gatehouses
    for (let i = 0; i < wallPieces.length; i++) {
      const wp = wallPieces[i];
      const sc = wp.scale || 1.0;
      const sp = createAnchoredSprite(PIXI, core, wp.key, wp.x, wp.y, sc, 0.85, m.pendingTextures);
      sp.zIndex = Math.round(wp.y);
      m.worldObjects.addChild(sp);

      if (wp.kind === 'tower' || wp.kind === 'gate') {
        m.clickableWalls.push({ x: wp.x, y: wp.y, kind: wp.kind, r: wp.kind === 'gate' ? 28 : 20 });
        if (wp.banner) {
          const fl = createAnchoredSprite(PIXI, core, 'map_banner_player', wp.x + (wp.kind === 'gate' ? 16 : 6), wp.y - (wp.kind === 'gate' ? 36 : 34), 0.72, 0.875, m.pendingTextures);
          fl.zIndex = Math.round(wp.y) + 1;
          m.worldObjects.addChild(fl);
        }
      }
    }

    // 7. All Built Structures & All 3 Permanent Wonders
    for (let i = 0; i < structures.length; i++) {
      const st = structures[i];
      const sp = createAnchoredSprite(PIXI, core, st.spriteKey, st.x, st.y, st.scale, 0.90, m.pendingTextures);
      sp.zIndex = Math.round(st.y);
      m.worldObjects.addChild(sp);

      if (st.smoke || st.steam) {
        m.smokeEmitters.push({
          x: st.x + 2,
          y: st.y - 34 * st.scale,
          steam: !!st.steam,
          phase: i * 1.37
        });
      }
    }

    // 8. Living Citizens, Wildlife, Caravans & Sailing Ships
    const actors = createLivingActors(metrics, speciesId);
    m.actors = actors;

    for (let i = 0; i < actors.citizens.length; i++) {
      const c = actors.citizens[i];
      const sp = createAnchoredSprite(PIXI, core, c.speciesId, c.x, c.y, { targetH: 18 }, 0.90, m.pendingTextures);
      sp.zIndex = Math.round(c.y);
      m.worldObjects.addChild(sp);
      c.sprite = sp;
    }

    for (let i = 0; i < actors.wildlife.length; i++) {
      const w = actors.wildlife[i];
      const sp = createAnchoredSprite(PIXI, core, w.key, w.x, w.y, w.scale, 0.88, m.pendingTextures);
      sp.zIndex = Math.round(w.y);
      m.worldObjects.addChild(sp);
      w.sprite = sp;
    }

    for (let i = 0; i < actors.caravans.length; i++) {
      const cv = actors.caravans[i];
      const sp = createAnchoredSprite(PIXI, core, cv.key, cv.x, cv.y, 0.92, 0.88, m.pendingTextures);
      sp.zIndex = Math.round(cv.y);
      m.worldObjects.addChild(sp);
      cv.sprite = sp;
    }

    for (let i = 0; i < actors.ships.length; i++) {
      const sh = actors.ships[i];
      const sp = createAnchoredSprite(PIXI, core, sh.key, sh.x, sh.y, 0.95, 0.78, m.pendingTextures);
      sp.zIndex = Math.round(sh.y);
      m.worldObjects.addChild(sp);
      sh.sprite = sp;
    }

    if (!isOcean) {
      const birdSp = createAnchoredSprite(PIXI, core, 'spr_bird_flock', 240, 120, 0.95, 0.5, m.pendingTextures);
      birdSp.zIndex = 2000;
      birdSp.alpha = 0.82;
      m.worldObjects.addChild(birdSp);
      m.birdSprite = birdSp;
    } else {
      m.birdSprite = null;
    }

    // 9. District Heraldic Banner Pills
    buildDistrictBanners(PIXI, m, state, profile);
  }

  // =========================================================================
  // 11. Per-Frame Living Animation & Ambient FX Update
  // =========================================================================
  function updateLivingWorld(m, dt, t, seasonProgress) {
    const isOcean = m.isOcean;

    if (m.pendingTextures && m.pendingTextures.length > 0) {
      for (let i = m.pendingTextures.length - 1; i >= 0; i--) {
        const pt = m.pendingTextures[i];
        const tex = m.core.assets.getTexture(pt.key);
        if (tex && tex.baseTexture && tex.baseTexture.valid) {
          pt.sprite.texture = tex;
          const prevSign = pt.sprite.scale.x < 0 ? -1 : 1;
          pt.apply(tex);
          pt.sprite.scale.x = Math.abs(pt.sprite.scale.x) * prevSign;
          m.pendingTextures.splice(i, 1);
        }
      }
    }

    const swaySpeed = isOcean ? 1.85 : 1.35;
    for (let i = 0; i < m.swayTreeNodes.length; i++) {
      const tn = m.swayTreeNodes[i];
      tn.sprite.skew.x = Math.sin(t * swaySpeed + tn.phase) * tn.amp;
    }

    const shadowGfx = m.actorShadowGfx;
    shadowGfx.clear();
    const shadowCol = isOcean ? 0x061d2b : 0x263218;

    const actors = m.actors;
    if (actors) {
      for (let i = 0; i < actors.citizens.length; i++) {
        const c = actors.citizens[i];
        const prevX = c.x;
        if (c.mode === 'camp') {
          c.ang += c.speed * dt;
          c.x = c.homeX + Math.cos(c.ang) * c.orbitRx;
          c.y = c.homeY + Math.sin(c.ang) * c.orbitRy;
        } else {
          c.u += c.dir * c.speed * dt;
          if (c.u >= 0.96) { c.u = 0.96; c.dir = -1; }
          else if (c.u <= 0.04) { c.u = 0.04; c.dir = 1; }
          const pos = samplePolyline(c.pts, c.u);
          c.x = pos.x + c.laneOff;
          c.y = pos.y + c.laneOff * 0.45;
        }

        const bob = Math.abs(Math.sin(t * 7.2 + c.bobPhase)) * 1.6;
        if (c.sprite) {
          c.sprite.position.set(Math.round(c.x), Math.round(c.y - bob));
          const magX = Math.abs(c.sprite.scale.x);
          if (Math.abs(c.x - prevX) > 0.01) {
            c.flipX = c.x < prevX;
          }
          c.sprite.scale.x = c.flipX ? -magX : magX;
          c.sprite.zIndex = Math.round(c.y);
        }
        shadowGfx.beginFill(shadowCol, 0.38);
        shadowGfx.drawEllipse(Math.round(c.x), Math.round(c.y + 1), 6, 2.5);
        shadowGfx.endFill();
      }

      for (let i = 0; i < actors.wildlife.length; i++) {
        const w = actors.wildlife[i];
        const prevX = w.x;
        w.ang += w.speed * dt;
        w.x = w.homeX + Math.cos(w.ang) * w.rx;
        w.y = w.homeY + Math.sin(w.ang * 1.3) * w.ry;
        const bob = w.isJelly
          ? Math.sin(t * 2.8 + w.phase) * 3.5
          : Math.abs(Math.sin(t * 5.0 + w.phase)) * 1.1;
        if (w.sprite) {
          w.sprite.position.set(Math.round(w.x), Math.round(w.y - bob));
          const magX = Math.abs(w.sprite.scale.x);
          if (Math.abs(w.x - prevX) > 0.01) {
            w.sprite.scale.x = (w.x < prevX) ? -magX : magX;
          }
          w.sprite.zIndex = Math.round(w.y);
        }
        shadowGfx.beginFill(shadowCol, 0.30);
        shadowGfx.drawEllipse(Math.round(w.x), Math.round(w.y + 1), 7, 2.5);
        shadowGfx.endFill();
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
        const bounce = Math.sin(t * 9.0 + i) * 0.8;
        if (cv.sprite) {
          cv.sprite.position.set(Math.round(cv.x), Math.round(cv.y - bounce));
          const magX = Math.abs(cv.sprite.scale.x);
          if (Math.abs(cv.x - prevX) > 0.01) {
            cv.sprite.scale.x = (cv.x < prevX) ? -magX : magX;
          }
          cv.sprite.zIndex = Math.round(cv.y);
        }
        shadowGfx.beginFill(shadowCol, 0.36);
        shadowGfx.drawEllipse(Math.round(cv.x), Math.round(cv.y + 1), 11, 4);
        shadowGfx.endFill();
      }

      for (let i = 0; i < actors.ships.length; i++) {
        const sh = actors.ships[i];
        const prevX = sh.x;
        sh.u += sh.dir * sh.speed * dt;
        if (sh.u >= 0.92) { sh.u = 0.92; sh.dir = -1; }
        else if (sh.u <= 0.08) { sh.u = 0.08; sh.dir = 1; }
        const sp = sampleRiverAtT(sh.u);
        sh.x = sp.x + sh.laneOff;
        sh.y = sp.y;
        const rock = Math.sin(t * 3.0 + sh.phase) * 1.4;
        if (sh.sprite) {
          sh.sprite.position.set(Math.round(sh.x), Math.round(sh.y + rock));
          const magX = Math.abs(sh.sprite.scale.x);
          if (Math.abs(sh.x - prevX) > 0.01) {
            sh.sprite.scale.x = (sh.x < prevX) ? -magX : magX;
          }
          sh.sprite.zIndex = Math.round(sh.y);
        }
        shadowGfx.lineStyle(1, isOcean ? 0x67e8f9 : 0xe0f7fa, 0.55);
        shadowGfx.drawEllipse(Math.round(sh.x), Math.round(sh.y + 5), 14 + Math.sin(t * 4 + i) * 2, 4);
        shadowGfx.lineStyle(0);
      }
    }

    if (m.birdSprite) {
      const bx = ((t * 28 + 140) % (WORLD_W + 160)) - 80;
      const by = 88 + Math.sin(t * 0.7) * 26;
      m.birdSprite.position.set(Math.round(bx), Math.round(by));
    }

    const fx = m.ambientFxGfx;
    fx.clear();

    // A. Central Campfire / Imperial Eternal Plaza Brazier / Hydrothermal Vent FX
    const hearthPulse = 0.5 + 0.5 * Math.sin(t * 6.4);
    const stokeBoost = clamp(m.hearthStokeTimer, 0, 1);
    if (m.hearthStokeTimer > 0) m.hearthStokeTimer = Math.max(0, m.hearthStokeTimer - dt * 0.45);
    const isMonument = !m.hearthSprite;
    const hx = isMonument ? CENTER_X : (CENTER_X + 7);
    const hy = isMonument ? (CENTER_Y - 3) : (CENTER_Y - 2);

    if (isOcean) {
      // Bioluminescent cyan hydrothermal vent glow + rising bubble plumes (ZERO fire!)
      fx.beginFill(0x22d3ee, 0.20 + hearthPulse * 0.14 + stokeBoost * 0.22);
      fx.drawEllipse(hx, hy, 22 + hearthPulse * 4 + stokeBoost * 8, 11 + hearthPulse * 2);
      fx.endFill();
      fx.beginFill(0x99f6e4, 0.48 + hearthPulse * 0.22);
      fx.drawCircle(hx, hy - 3, (isMonument ? 6 : 4.5) + hearthPulse * 1.6);
      fx.endFill();
      for (let b = 0; b < 10; b++) {
        const life = (t * 0.55 + b * 0.10) % 1.0;
        const bx = hx + Math.sin(t * 3.2 + b * 2.1) * (3 + life * 7);
        const by = hy - 5 - life * 36;
        const r = b % 3 === 0 ? 2.2 : 1.5;
        fx.beginFill(b % 2 === 0 ? 0x99f6e4 : 0x38bdf8, (1 - life) * (0.82 + stokeBoost * 0.18));
        fx.drawCircle(Math.round(bx), Math.round(by), r);
        fx.endFill();
      }
    } else {
      // Warm crackling campfire / eternal plaza flame glow + embers + smoke wisps
      fx.beginFill(0xf59e0b, 0.18 + hearthPulse * 0.12 + stokeBoost * 0.20);
      fx.drawEllipse(hx, hy, 22 + hearthPulse * 4 + stokeBoost * 8, 11 + hearthPulse * 2);
      fx.endFill();
      fx.beginFill(0xf97316, 0.72 + hearthPulse * 0.20);
      fx.drawPolygon([hx - 5, hy - 1, hx, hy - 11 - hearthPulse * 3, hx + 5, hy - 1]);
      fx.endFill();
      fx.beginFill(0xfef08a, 0.85 + hearthPulse * 0.15);
      fx.drawCircle(hx, hy - 4, 3.5 + hearthPulse * 1.2);
      fx.endFill();
      for (let e = 0; e < 7; e++) {
        const life = (t * 0.92 + e * 0.143) % 1.0;
        const ex = hx + Math.sin(t * 4.5 + e * 2.4) * (2 + life * 6);
        const ey = hy - 8 - life * 28;
        fx.beginFill(e % 2 === 0 ? 0xfde047 : 0xf97316, (1 - life) * 0.92);
        fx.drawRect(Math.round(ex), Math.round(ey), 2, 2);
        fx.endFill();
      }
      for (let s = 0; s < 5; s++) {
        const life = (t * 0.34 + s * 0.20) % 1.0;
        const sx = hx + life * 12 + Math.sin(t * 1.8 + s * 1.7) * 4;
        const sy = hy - 14 - life * 38;
        fx.beginFill(0xe7e5e4, (1 - life) * 0.30);
        fx.drawCircle(Math.round(sx), Math.round(sy), 2.5 + life * 4.5);
        fx.endFill();
      }
    }

    // B. Active Smelter / Glass Foundry / Steam Boiler Smoke or Vent Plumes
    for (let i = 0; i < m.smokeEmitters.length; i++) {
      const em = m.smokeEmitters[i];
      const count = em.steam ? 5 : 4;
      for (let k = 0; k < count; k++) {
        const life = (t * (em.steam ? 0.62 : 0.42) + k / count + em.phase) % 1.0;
        const px = em.x + life * (isOcean ? 4 : 10) + Math.sin(t * 2.5 + k * 2 + em.phase) * 3;
        const py = em.y - life * (em.steam ? 36 : 28);
        if (isOcean) {
          fx.beginFill(em.steam ? 0x67e8f9 : 0x2dd4bf, (1 - life) * 0.52);
          fx.drawCircle(Math.round(px), Math.round(py), 1.5 + life * 2.5);
          fx.endFill();
        } else {
          const col = em.steam ? 0xf1f5f9 : (k === 0 ? 0xfb923c : 0x94a3b8);
          fx.beginFill(col, (1 - life) * (em.steam ? 0.44 : 0.36));
          fx.drawCircle(Math.round(px), Math.round(py), 2 + life * 4);
          fx.endFill();
        }
      }
    }

    // C. Completed Wonder Golden / Bioluminescent Halo Shimmer
    for (let i = 0; i < m.structures.length; i++) {
      const st = m.structures[i];
      if (!st.isWonder || !st.completed) continue;
      const glow = 0.5 + 0.5 * Math.sin(t * 2.4 + i * 1.5);
      fx.beginFill(isOcean ? 0x38bdf8 : 0xfde047, 0.14 + glow * 0.10);
      fx.drawEllipse(st.x, st.y - 26, 26 + glow * 4, 16 + glow * 3);
      fx.endFill();
      for (let p = 0; p < 3; p++) {
        const life = (t * 0.48 + p * 0.33 + i * 0.2) % 1.0;
        const mx = st.x + Math.cos(t * 1.6 + p * 2.2) * 18;
        const my = st.y - 16 - life * 36;
        fx.beginFill(isOcean ? 0x99f6e4 : 0xfef08a, (1 - life) * 0.78);
        fx.drawRect(Math.round(mx), Math.round(my), 2, 2);
        fx.endFill();
      }
    }

    // D. Crisp Pixel-Stepped Water Sparkles along River & Canals
    for (let i = 0; i < 24; i++) {
      const u = ((i * 0.0417) + t * 0.012) % 1.0;
      const sp = sampleRiverAtT(u);
      const off = Math.sin(i * 7.3 + Math.floor(t * 3) * 0.3) * (sp.w * 0.28);
      const blink = Math.sin(t * 3.8 + i * 2.3);
      if (blink > 0.25) {
        fx.beginFill(isOcean ? 0x67e8f9 : 0xf8fafc, (blink - 0.25) * 0.78);
        fx.drawRect(Math.round(sp.x + off), Math.round(sp.y), 4, 1);
        fx.endFill();
      }
    }

    // E. Subtle Seasonal Drift Motes
    const seasonIdx = Math.floor(seasonProgress) % 4;
    if (seasonIdx === 2 || seasonIdx === 3 || isOcean) {
      const moteCol = isOcean ? 0x67e8f9 : (seasonIdx === 3 ? 0xf8fafc : 0xea9838);
      const moteCount = seasonIdx === 3 ? 28 : 16;
      for (let i = 0; i < moteCount; i++) {
        const mx = ((i * 97 + t * (isOcean ? 12 : 24) + Math.sin(t + i) * 18) % WORLD_W + WORLD_W) % WORLD_W;
        const my = ((i * 61 + t * (isOcean ? -9 : 18)) % WORLD_H + WORLD_H) % WORLD_H;
        fx.beginFill(moteCol, isOcean ? 0.30 : (seasonIdx === 3 ? 0.62 : 0.45));
        fx.drawRect(Math.round(mx), Math.round(my), 2, 2);
        fx.endFill();
      }
    }

    // F. Era Transition Shockwave Ring
    if (m.eraWaveTimer > 0) {
      m.eraWaveTimer = Math.max(0, m.eraWaveTimer - dt);
      const p = 1.0 - m.eraWaveTimer / 1.15;
      const rad = 30 + p * 560;
      const col = isOcean ? 0x38bdf8 : 0xfbbf24;
      fx.lineStyle(4 * (1 - p), col, (1 - p) * 0.85);
      fx.drawEllipse(CENTER_X, CENTER_Y, rad, rad * 0.64);
      fx.lineStyle(0);
    }

    drawHoverOverlay(m, t);

    const z = (m.core && m.core.camera && m.core.camera.zoom) || 0.8;
    const invScale = clamp(1.0 / Math.pow(z, 0.55), 0.72, 1.38);
    for (let i = 0; i < m.banners.length; i++) {
      m.banners[i].pill.scale.set(invScale, invScale);
    }
  }

  function drawHoverOverlay(m, t) {
    const g = m.hoverGfx;
    g.clear();
    if (!m.hoverTarget) return;

    const isOcean = m.isOcean;
    const pulse = 0.5 + 0.5 * Math.sin(t * 5.2);
    const ht = m.hoverTarget;

    if (ht.kind === 'district' && ht.zoneId) {
      const d = DISTRICT_BY_ID[ht.zoneId];
      if (!d) return;
      const unlocked = m.metrics.unlocked[d.id];
      const col = unlocked ? (isOcean ? 0x67e8f9 : 0xfde047) : 0x94a3b8;
      const segs = 36;
      g.lineStyle(2, col, 0.58 + pulse * 0.32);
      for (let i = 0; i < segs; i += 2) {
        const a0 = (Math.PI * 2 * i) / segs + t * 0.25;
        const a1 = (Math.PI * 2 * (i + 1)) / segs + t * 0.25;
        g.moveTo(d.x + Math.cos(a0) * d.rx * 0.84, d.y + Math.sin(a0) * d.ry * 0.84);
        g.lineTo(d.x + Math.cos(a1) * d.rx * 0.84, d.y + Math.sin(a1) * d.ry * 0.84);
      }
      g.lineStyle(0);
    } else if (ht.kind === 'prop' && typeof ht.wx === 'number') {
      const col = isOcean ? 0x67e8f9 : 0xfde047;
      g.lineStyle(2, col, 0.72 + pulse * 0.25);
      g.drawEllipse(ht.wx, ht.wy, (ht.r || 20) + pulse * 2, ((ht.r || 20) + pulse * 2) * 0.58);
      g.lineStyle(0);
    }
  }

  // =========================================================================
  // 12. Hit Testing (Banners -> Hearth -> Walls -> Wild Trees -> Districts)
  // =========================================================================
  function hitTestCapital(m, wx, wy, state, profile) {
    const isOcean = m.isOcean;

    const z = (m.core && m.core.camera && m.core.camera.zoom) || 0.8;
    const invScale = clamp(1.0 / Math.pow(z, 0.55), 0.72, 1.38);
    for (let i = 0; i < m.banners.length; i++) {
      const bn = m.banners[i];
      const hw = bn.w * 0.52 * invScale;
      const hh = bn.h * 0.58 * invScale;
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

    if (Math.hypot(wx - CENTER_X, (wy - CENTER_Y) * 1.25) <= 28) {
      return {
        kind: 'prop',
        propType: 'hearth',
        actionId: 'stoke_capital_hearth',
        zoneId: 'center',
        wx: CENTER_X,
        wy: CENTER_Y + 2,
        r: 24,
        id: 'capital_hearth',
        label: isOcean ? '浅礁热泉营心' : (m.hearthSprite ? '主城营地火塘' : '王都圣火广场'),
        hint: isOcean ? '点击疏通热泉暖流，鼓舞礁群活力' : '点击添柴旺火，温暖聚落并鼓舞士气',
        cursor: 'pointer'
      };
    }

    for (let i = 0; i < m.clickableWalls.length; i++) {
      const cw = m.clickableWalls[i];
      if (Math.hypot(wx - cw.x, (wy - (cw.y - 14)) * 1.1) <= cw.r) {
        return {
          kind: 'prop',
          propType: 'wall',
          actionId: 'inspect_city_wall',
          zoneId: 'center',
          wx: cw.x,
          wy: cw.y,
          r: cw.r,
          id: 'city_wall',
          label: isOcean ? (cw.kind === 'gate' ? '深海礁堡主门' : '玄武哨塔') : (cw.kind === 'gate' ? '主城石砌城门' : '城防石砌箭塔'),
          hint: isOcean ? '点击巡检礁壁防线与深海卫团' : '点击巡视城墙防务与守军态势',
          cursor: 'pointer'
        };
      }
    }

    let bestTree = null;
    let bestTreeDist = 20;
    for (let i = 0; i < m.clickableTrees.length; i++) {
      const ct = m.clickableTrees[i];
      const d = Math.hypot(wx - ct.x, (wy - (ct.y - 12)) * 1.1);
      if (d < bestTreeDist) {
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
        r: 18,
        id: 'wild_tree_' + bestTree.id,
        label: isOcean ? '原始巨藻礁林' : '原始荒野古林',
        hint: isOcean ? '点击采割巨藻开荒 (+巨藻韧木)' : '点击伐木清荒 (+木材)',
        cursor: 'pointer'
      };
    }

    for (let i = 0; i < DISTRICTS.length; i++) {
      const d = DISTRICTS[i];
      const nd = Math.hypot((wx - d.x) / d.rx, (wy - d.y) / d.ry);
      if (nd <= 0.92) {
        const unlocked = m.metrics.unlocked[d.id];
        const name = getZoneLabel(d.id, state, profile, isOcean);
        const desc = getZoneDescHint(d.id, state, profile, isOcean);
        return {
          kind: 'district',
          viaBanner: false,
          zoneId: d.id,
          unlocked: unlocked,
          id: 'district_' + d.id,
          label: name,
          hint: unlocked
            ? ((desc ? desc + ' · ' : '') + '点击进入近景 ↘')
            : ('🔒 ' + getZoneLockHint(d.id, profile, isOcean)),
          cursor: 'pointer'
        };
      }
    }

    return null;
  }

  // =========================================================================
  // 13. Layer Lifecycle Implementation (window.STARFIRE_WORLD_LAYERS.capital)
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
    const t = (state && state.techs) || {};
    const tPart = [
      t.brick_housing ? 1 : 0, t.stone_townhouse_tech ? 1 : 0,
      t.courtyard_villa_tech ? 1 : 0, t.iron_rebar ? 1 : 0,
      t.brick_firing ? 1 : 0, t.iron_silos ? 1 : 0,
      t.standard_weights ? 1 : 0, t.pozzolan_cement ? 1 : 0,
      t.precision_machinery ? 1 : 0, t.agora_market ? 1 : 0,
      t.imperial_exchange ? 1 : 0, t.tin_prospecting ? 1 : 0,
      t.deep_iron_mining ? 1 : 0, t.bronze_smelting ? 1 : 0,
      t.blast_furnace_tech ? 1 : 0, t.clay_tablets ? 1 : 0,
      t.imperial_academy ? 1 : 0, t.bronze_sawmill ? 1 : 0,
      t.masonry_engineering ? 1 : 0, t.loom_weaving ? 1 : 0,
      t.stone_aqueduct ? 1 : 0, t.civic_theatre ? 1 : 0,
      t.bronze_levy ? 1 : 0, t.iron_infantry ? 1 : 0,
      t.mint_reform ? 1 : 0, t.grand_harbor_tech ? 1 : 0
    ].join('');
    return [isOcean ? 'O' : 'L', era, pop, hab, spId, seasonIdx, bPart, wPart, uPart, tPart].join('#');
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

      const startZoom = (era === 1 && totalBld <= 3)
        ? 0.85
        : ((era >= 2 || totalBld >= 10) ? 0.62 : 0.74);

      core.camera.configure({
        worldW: WORLD_W,
        worldH: WORLD_H,
        pannable: true,
        minZoom: 0.50,
        maxZoom: 1.85,
        startX: CENTER_X,
        startY: CENTER_Y,
        startZoom: startZoom
      });

      const root = new PIXI.Container();
      root.name = 'layer2_capital_root';

      const sceneLayer = new PIXI.Container();
      sceneLayer.name = 'capital_scene_layer';
      root.addChild(sceneLayer);

      const terrainBaker = core.createTerrainBaker(WORLD_W, WORLD_H);
      sceneLayer.addChild(terrainBaker.sprite);

      const waterLayer = new PIXI.Container();
      waterLayer.name = 'capital_water_layer';
      const waterGfx = new PIXI.Graphics();
      waterLayer.addChild(waterGfx);
      sceneLayer.addChild(waterLayer);

      const actorShadowGfx = new PIXI.Graphics();
      actorShadowGfx.name = 'capital_actor_shadows';
      sceneLayer.addChild(actorShadowGfx);

      const worldObjects = new PIXI.Container();
      worldObjects.name = 'capital_world_objects';
      worldObjects.sortableChildren = true;
      sceneLayer.addChild(worldObjects);

      const ambientFxGfx = new PIXI.Graphics();
      ambientFxGfx.name = 'capital_ambient_fx';
      sceneLayer.addChild(ambientFxGfx);

      const hoverGfx = new PIXI.Graphics();
      hoverGfx.name = 'capital_hover_overlay';
      root.addChild(hoverGfx);

      const bannerContainer = new PIXI.Container();
      bannerContainer.name = 'capital_district_banners';
      root.addChild(bannerContainer);

      const shaders = window.STARFIRE_WORLD_SHADERS;
      let waterFilter = null;
      let seasonFilter = null;
      const viewRect = new PIXI.Rectangle(0, 0, core.VIEW_W || 640, core.VIEW_H || 360);

      if (core.isWebGL && shaders) {
        if (typeof shaders.createPixelWaterFilter === 'function') {
          waterFilter = shaders.createPixelWaterFilter({
            renderer: core.renderer,
            pixelSize: 2.0,
            isOcean: isOcean,
            strength: 0.74,
            autoMask: false
          });
          if (waterFilter) {
            waterLayer.filterArea = viewRect;
            waterLayer.filters = [waterFilter];
          }
        }
        if (typeof shaders.createSeasonLightFilter === 'function') {
          seasonFilter = shaders.createSeasonLightFilter({
            renderer: core.renderer,
            season: getSeasonProgress(state),
            warmBoost: 0.12,
            isOcean: isOcean,
            vignette: 0.14
          });
          if (seasonFilter) {
            sceneLayer.filterArea = viewRect;
            sceneLayer.filters = [seasonFilter];
          }
        }
      }

      container.addChild(root);

      mounted = {
        core: core,
        container: container,
        root: root,
        sceneLayer: sceneLayer,
        terrainBaker: terrainBaker,
        waterLayer: waterLayer,
        waterGfx: waterGfx,
        actorShadowGfx: actorShadowGfx,
        worldObjects: worldObjects,
        ambientFxGfx: ambientFxGfx,
        hoverGfx: hoverGfx,
        bannerContainer: bannerContainer,
        waterFilter: waterFilter,
        seasonFilter: seasonFilter,
        isOcean: isOcean,
        time: 0,
        lastStateSig: null,
        lastBakeSignature: null,
        forceRebake: true,
        manuallyFelledIds: new Set(),
        hearthStokeTimer: 0,
        eraWaveTimer: 0,
        hoverTarget: null,
        banners: [],
        pendingTextures: [],
        swayTreeNodes: [],
        clickableWalls: [],
        clickableTrees: [],
        smokeEmitters: [],
        structures: [],
        wallPieces: [],
        aqueductPieces: [],
        standingTrees: [],
        stumpList: [],
        actors: null,
        metrics: null,
        hearthSprite: null,
        birdSprite: null
      };

      mounted.lastStateSig = computeStateSignature(state, profile);
      rebuildCapitalWorld(core, mounted, state, profile);
      updateLivingWorld(mounted, 0, 0, getSeasonProgress(state));

      if (core.assets && typeof core.assets.waitAtlases === 'function') {
        const ref = mounted;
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

      if (m.waterLayer) m.waterLayer.filters = null;
      if (m.sceneLayer) m.sceneLayer.filters = null;
      if (m.terrainBaker) {
        try { m.terrainBaker.destroy(); } catch (_) { /* ignore */ }
      }
      if (m.root) {
        if (m.root.parent) m.root.parent.removeChild(m.root);
        try {
          m.root.destroy({ children: true, texture: false, baseTexture: false });
        } catch (_) { /* ignore */ }
      }
      if (core && typeof core.setCursor === 'function') {
        core.setCursor('default');
      }
    },

    update: function update(core, dt, t, state, profile, meta) {
      if (!mounted) return;
      const m = mounted;
      const step = clamp(typeof dt === 'number' && isFinite(dt) ? dt : (1 / 60), 0, 0.1);
      m.time = typeof t === 'number' && isFinite(t) ? t : (m.time + step);

      const sig = computeStateSignature(state, profile);
      if (sig !== m.lastStateSig) {
        m.lastStateSig = sig;
        rebuildCapitalWorld(core, m, state, profile);
      }

      const seasonProgress = getSeasonProgress(state, meta);

      if (m.waterFilter) {
        m.waterFilter.setTime(m.time);
        m.waterFilter.setOcean(m.isOcean);
      }
      if (m.seasonFilter) {
        m.seasonFilter.setTime(m.time);
        m.seasonFilter.setSeason(seasonProgress);
        m.seasonFilter.setOcean(m.isOcean);
        const winterDist = Math.min(Math.abs(seasonProgress - 3.5), 4 - Math.abs(seasonProgress - 3.5));
        const winterGlow = winterDist < 1 ? 0.5 * (1 + Math.cos(Math.PI * winterDist)) * 0.45 : 0;
        const hearthWarm = (m.metrics && m.metrics.isDayOne ? 0.25 : 0.14) + m.hearthStokeTimer * 0.45;
        m.seasonFilter.setWarmBoost(clamp(winterGlow + hearthWarm, 0, 1.15));
      }

      updateLivingWorld(m, step, m.time, seasonProgress);
    },

    onPointerMove: function onPointerMove(core, wx, wy, sx, sy, state, profile) {
      if (!mounted) return null;
      const m = mounted;
      const hit = hitTestCapital(m, wx, wy, state, profile);
      m.hoverTarget = hit;

      for (let i = 0; i < m.banners.length; i++) {
        const bn = m.banners[i];
        const isH = !!(hit && hit.kind === 'district' && hit.zoneId === bn.id);
        if (bn.hovered !== isH) {
          bn.hovered = isH;
          bn.drawBg(isH);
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

      if (hit.kind === 'district' && hit.zoneId) {
        const zid = hit.zoneId;
        if (!hit.unlocked) {
          const lockMsg = '🔒 ' + getZoneLockHint(zid, profile, isOcean);
          core.spawnClickBurst(wx, wy, 0x94a3b8, 8, true);
          core.spawnFloatingHint(lockMsg, wx, wy - 12, '#e2e8f0', true);
          return { handled: true, action: 'locked_district', zoneId: zid };
        }

        const burstCol = isOcean ? 0x38bdf8 : 0xfbbf24;
        core.spawnClickBurst(wx, wy, burstCol, 12, true);
        core.spawnFloatingHint('进入「' + hit.label + '」↘', wx, wy - 14, isOcean ? '#a5f3fc' : '#fef08a', true);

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
          m.hearthStokeTimer = 1.0;
          core.spawnClickBurst(CENTER_X, CENTER_Y - 4, isOcean ? 0x22d3ee : 0xf97316, 16, true);
          core.spawnFloatingHint(
            isOcean ? '🫧 疏通热泉暖流！' : '🔥 添柴旺火！',
            CENTER_X,
            CENTER_Y - 22,
            isOcean ? '#67e8f9' : '#fef08a',
            true
          );
          return {
            handled: true,
            actionId: 'stoke_capital_hearth',
            zoneId: 'overview',
            payload: { wx: CENTER_X, wy: CENTER_Y, isOcean: isOcean }
          };
        }

        if (hit.actionId === 'inspect_city_wall') {
          core.spawnClickBurst(hit.wx, hit.wy - 14, isOcean ? 0x38bdf8 : 0xfbbf24, 12, true);
          core.spawnFloatingHint(
            isOcean ? '🛡 巡检礁壁城防！' : '🛡 巡视石砌城防！',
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
      m.eraWaveTimer = 1.15;
      m.forceRebake = true;
      m.lastStateSig = null;

      const isOcean = m.isOcean;
      const title = newEra >= 3
        ? (isOcean ? '⚙ 迈入裂谷海国铁器时代！' : '⚙ 迈入铁器帝国时代！')
        : (isOcean ? '🏛 晋升深海青铜礁邦！' : '🏛 晋升青铜城邦时代！');

      core.spawnClickBurst(CENTER_X, CENTER_Y, isOcean ? 0x38bdf8 : 0xfbbf24, 24, true);
      core.spawnFloatingHint(title, CENTER_X, CENTER_Y - 36, isOcean ? '#a5f3fc' : '#fef08a', true);

      if (newEra >= 2 && core.camera && core.camera.targetZoom > 0.68) {
        core.camera.focusOn(CENTER_X, CENTER_Y, 0.62, false);
      }
    },

    getDebugInfo: function getDebugInfo() {
      if (!mounted) return { mounted: false, id: 'capital' };
      const m = mounted;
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
        felledStumps: m.stumpList.length,
        placedStructures: m.structures.length,
        wallPieces: m.wallPieces.length,
        aqueductPieces: m.aqueductPieces.length,
        citizens: m.actors ? m.actors.citizens.length : 0,
        wildlife: m.actors ? m.actors.wildlife.length : 0,
        caravans: m.actors ? m.actors.caravans.length : 0,
        ships: m.actors ? m.actors.ships.length : 0,
        pendingTextures: m.pendingTextures.length,
        hasWaterFilter: !!m.waterFilter,
        hasSeasonFilter: !!m.seasonFilter,
        terrainBaker: m.terrainBaker ? m.terrainBaker.getStats() : null
      };
    }
  };

  window.STARFIRE_WORLD_LAYERS.capital = capitalLayer;
})();
