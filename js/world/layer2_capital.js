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
        wonders: [[555, 85], [650, 70], [745, 92]]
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
        wonders: [[565, 80], [655, 68], [745, 88]]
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
    // Center Core (tightly flanking the weathered cobblestone plaza & winding lanes)
    housing: [
      { x: 458, y: 376, s: 0.86 },
      { x: 416, y: 340, s: 0.84 },
      { x: 472, y: 306, s: 0.84 },
      { x: 560, y: 308, s: 0.84 },
      { x: 660, y: 294, s: 0.82 },
      { x: 706, y: 378, s: 0.86 },
      { x: 696, y: 462, s: 0.84 },
      { x: 628, y: 492, s: 0.84 },
      { x: 538, y: 498, s: 0.86 },
      { x: 466, y: 468, s: 0.84 },
      { x: 750, y: 508, s: 0.84 },
      { x: 362, y: 304, s: 0.82 },
      { x: 616, y: 548, s: 0.84 },
      { x: 682, y: 586, s: 0.84 }
    ],
    mansion: [
      { x: 416, y: 266, s: 0.86 },
      { x: 504, y: 256, s: 0.84 },
      { x: 594, y: 250, s: 0.84 },
      { x: 700, y: 326, s: 0.86 },
      { x: 484, y: 536, s: 0.84 },
      { x: 738, y: 558, s: 0.84 }
    ],
    market: [
      { x: 504, y: 424, s: 0.84 },
      { x: 598, y: 456, s: 0.86, forceKey: 'aoe_pavilion_tent' }
    ],
    treasury_bank: [
      { x: 626, y: 398, s: 0.84 },
      { x: 668, y: 432, s: 0.80 }
    ],
    culture: [
      { x: 650, y: 344, s: 0.82 },
      { x: 548, y: 552, s: 0.82 }
    ],
    sun_temple: [
      { x: 522, y: 344, s: 0.86 },
      { x: 658, y: 238, s: 0.82 }
    ],
    library_early: [
      { x: 518, y: 378, s: 0.82 },
      { x: 604, y: 364, s: 0.82 }
    ],
    library_era3: [
      { x: 416, y: 198, s: 0.84, forceKey: 'aoe_e2_villa' },
      { x: 538, y: 196, s: 0.82, forceKey: 'aoe_e2_villa' }
    ],

    // SW Farm Slope (4 stately windmills letting the golden 2:1 diagonal wheat furrows shine!)
    windmill: [
      { x: 208, y: 434, s: 0.90, windmill: true },
      { x: 368, y: 538, s: 0.90, windmill: true },
      { x: 142, y: 570, s: 0.88, windmill: true },
      { x: 488, y: 614, s: 0.88, windmill: true }
    ],
    farmstead: [
      { x: 294, y: 430, s: 0.78 },
      { x: 266, y: 596, s: 0.78 },
      { x: 416, y: 648, s: 0.78 }
    ],
    granary: [
      { x: 382, y: 422, s: 0.86 },
      { x: 334, y: 472, s: 0.84 },
      { x: 434, y: 498, s: 0.82 }
    ],
    pasture: [
      { x: 126, y: 376, s: 0.84 },
      { x: 78, y: 454, s: 0.82 }
    ],

    // NW Industry Quarter (245, 235) — keeps West Gatehouse archway over NW avenue 100% unobstructed!
    lumber_camp: [
      { x: 120, y: 282, s: 0.86 },
      { x: 136, y: 332, s: 0.82 }
    ],
    workshop: [
      { x: 356, y: 266, s: 0.84 },
      { x: 294, y: 326, s: 0.84 }
    ],
    weaver: [
      { x: 392, y: 230, s: 0.82 },
      { x: 346, y: 158, s: 0.82 }
    ],
    smelter: [
      { x: 264, y: 210, s: 0.88, smoke: true },
      { x: 332, y: 236, s: 0.86, smoke: true },
      { x: 226, y: 260, s: 0.84, smoke: true }
    ],
    glass_foundry: [
      { x: 306, y: 184, s: 0.84, smoke: true },
      { x: 232, y: 182, s: 0.82, smoke: true }
    ],
    steam_boiler: [
      { x: 266, y: 286, s: 0.88, steam: true },
      { x: 184, y: 296, s: 0.84, steam: true }
    ],
    shed: [
      { x: 224, y: 328, s: 0.82 },
      { x: 162, y: 268, s: 0.80 }
    ],

    // NE Quarry Cliff (745, 295) — nestled cleanly into limestone bluff west of waterfall
    quarry_pit: [
      { x: 794, y: 286, s: 0.90 },
      { x: 734, y: 256, s: 0.86 }
    ],
    metal_mine: [
      { x: 828, y: 246, s: 0.88 },
      { x: 764, y: 230, s: 0.84 }
    ],
    coal_mine: [
      { x: 754, y: 316, s: 0.86 },
      { x: 702, y: 278, s: 0.84 }
    ],

    // SE River Harbor & Bridge Guard (745, 530 & harborQuay 845, 555)
    harbor_wharf: [
      { x: 822, y: 548, s: 0.94 },
      { x: 772, y: 616, s: 0.86 }
    ],
    fortress: [
      { x: 788, y: 446, s: 0.94 },
      { x: 686, y: 526, s: 0.84, forceKey: 'aoe_pavilion_tent' }
    ],
    hunting_camp: [
      { x: 718, y: 644, s: 0.86 },
      { x: 652, y: 650, s: 0.84 }
    ],

    // Northern Acropolis Academy Wings (1 grand Academy + scholarly villas flanking the 3 Wonders!)
    observatory: [
      { x: 482, y: 148, s: 0.88 },
      { x: 426, y: 128, s: 0.80, forceKey: 'aoe_e2_villa' }
    ],
    printing_hall: [
      { x: 598, y: 174, s: 0.84, forceKey: 'aoe_e2_villa' },
      { x: 656, y: 174, s: 0.80, forceKey: 'aoe_e2_house' }
    ]
  };

  const OCEAN_SLOTS = {
    // Center Core (flanking the glowing pearl-basalt mosaic plaza at 430, 415)
    housing: [
      { x: 322, y: 362, s: 0.84 },
      { x: 286, y: 324, s: 0.84 },
      { x: 368, y: 306, s: 0.84 },
      { x: 462, y: 292, s: 0.82 },
      { x: 594, y: 384, s: 0.84 },
      { x: 646, y: 410, s: 0.84 },
      { x: 590, y: 474, s: 0.84 },
      { x: 518, y: 486, s: 0.84 },
      { x: 342, y: 478, s: 0.84 },
      { x: 272, y: 434, s: 0.82 },
      { x: 654, y: 514, s: 0.84 },
      { x: 252, y: 286, s: 0.82 },
      { x: 550, y: 546, s: 0.82 },
      { x: 622, y: 586, s: 0.82 }
    ],
    mansion: [
      { x: 308, y: 294, s: 0.84 },
      { x: 386, y: 286, s: 0.84 },
      { x: 610, y: 326, s: 0.84 },
      { x: 682, y: 374, s: 0.84 },
      { x: 472, y: 500, s: 0.84 },
      { x: 686, y: 558, s: 0.82 }
    ],
    market: [
      { x: 358, y: 416, s: 0.84 },
      { x: 498, y: 446, s: 0.80 }
    ],
    treasury_bank: [
      { x: 514, y: 382, s: 0.84 },
      { x: 556, y: 412, s: 0.80 }
    ],
    culture: [
      { x: 562, y: 342, s: 0.84 },
      { x: 448, y: 516, s: 0.82 }
    ],
    sun_temple: [
      { x: 426, y: 334, s: 0.86 },
      { x: 584, y: 266, s: 0.82 }
    ],
    library_early: [
      { x: 476, y: 356, s: 0.82 },
      { x: 374, y: 368, s: 0.82 }
    ],
    library_era3: [
      { x: 418, y: 196, s: 0.84, forceKey: 'aoe_o_e2_villa' },
      { x: 536, y: 198, s: 0.80, forceKey: 'aoe_o_e2_villa' }
    ],

    // SW Kelp Furrow Terraces (4 stately tidal turbines so emerald kelp terraces shine!)
    windmill: [
      { x: 262, y: 500, s: 0.90, windmill: true },
      { x: 438, y: 560, s: 0.90, windmill: true },
      { x: 324, y: 618, s: 0.88, windmill: true },
      { x: 534, y: 524, s: 0.88, windmill: true }
    ],
    farmstead: [
      { x: 226, y: 558, s: 0.78 },
      { x: 384, y: 652, s: 0.78 },
      { x: 494, y: 618, s: 0.78 }
    ],
    granary: [
      { x: 298, y: 444, s: 0.84 },
      { x: 366, y: 506, s: 0.84 },
      { x: 490, y: 466, s: 0.82 }
    ],
    pasture: [
      { x: 178, y: 444, s: 0.82 },
      { x: 142, y: 522, s: 0.80 }
    ],

    // NW Hydrothermal Industry Quarter (225, 235)
    lumber_camp: [
      { x: 122, y: 290, s: 0.84 },
      { x: 130, y: 356, s: 0.82 }
    ],
    workshop: [
      { x: 326, y: 272, s: 0.84 },
      { x: 260, y: 336, s: 0.82 }
    ],
    weaver: [
      { x: 366, y: 236, s: 0.82 },
      { x: 280, y: 158, s: 0.82 }
    ],
    smelter: [
      { x: 234, y: 218, s: 0.88, smoke: true },
      { x: 296, y: 244, s: 0.86, smoke: true },
      { x: 200, y: 266, s: 0.84, smoke: true }
    ],
    glass_foundry: [
      { x: 278, y: 192, s: 0.84, smoke: true },
      { x: 212, y: 184, s: 0.82, smoke: true }
    ],
    steam_boiler: [
      { x: 214, y: 300, s: 0.88, steam: true },
      { x: 154, y: 320, s: 0.84, steam: true }
    ],
    shed: [
      { x: 186, y: 362, s: 0.82 },
      { x: 160, y: 274, s: 0.80 }
    ],

    // NE Basalt Cliff Quarries (700, 300)
    quarry_pit: [
      { x: 736, y: 292, s: 0.90 },
      { x: 676, y: 260, s: 0.86 }
    ],
    metal_mine: [
      { x: 786, y: 256, s: 0.88 },
      { x: 724, y: 222, s: 0.84 }
    ],
    coal_mine: [
      { x: 694, y: 330, s: 0.86 },
      { x: 636, y: 286, s: 0.84 }
    ],

    // SE Current Port & Basalt Bridge Guard (675, 500 & harborQuay 795, 585)
    harbor_wharf: [
      { x: 766, y: 578, s: 0.94 },
      { x: 718, y: 636, s: 0.84 }
    ],
    fortress: [
      { x: 736, y: 446, s: 0.94 },
      { x: 628, y: 522, s: 0.80, forceKey: 'aoe_o_e1_hall' }
    ],
    hunting_camp: [
      { x: 656, y: 644, s: 0.84 },
      { x: 586, y: 650, s: 0.82 }
    ],

    // Northern Reef Acropolis Wings (1 grand Ocean Academy + pearl villas!)
    observatory: [
      { x: 480, y: 148, s: 0.88 },
      { x: 424, y: 132, s: 0.80, forceKey: 'aoe_o_e2_villa' }
    ],
    printing_hall: [
      { x: 606, y: 178, s: 0.84, forceKey: 'aoe_o_e2_villa' },
      { x: 660, y: 196, s: 0.80, forceKey: 'aoe_o_e2_house' }
    ]
  };

  // Curated ornamental urban trees & slender cypresses (Land) / bioluminescent coral gardens (Ocean)
  // that weave RIGHT between the city rooftops, Acropolis stairs, plaza, and farm windmills!
  const URBAN_ORNAMENTALS = {
    land: [
      { x: 492, y: 368, key: 'aoe_tree_cypress_1', s: 0.84 },
      { x: 558, y: 344, key: 'aoe_tree_cypress_1', s: 0.82 },
      { x: 616, y: 332, key: 'aoe_tree_oak_2', s: 0.78 },
      { x: 540, y: 274, key: 'aoe_tree_autumn_2', s: 0.82 },
      { x: 678, y: 256, key: 'aoe_tree_cypress_1', s: 0.86 },
      { x: 462, y: 230, key: 'aoe_tree_oak_1', s: 0.80 },
      { x: 376, y: 348, key: 'aoe_tree_autumn_1', s: 0.82 },
      { x: 442, y: 422, key: 'aoe_tree_cypress_1', s: 0.82 },
      { x: 648, y: 454, key: 'aoe_tree_oak_2', s: 0.78 },
      { x: 742, y: 416, key: 'aoe_tree_autumn_2', s: 0.80 },
      { x: 734, y: 472, key: 'aoe_tree_cypress_1', s: 0.84 },
      { x: 582, y: 520, key: 'aoe_tree_oak_2', s: 0.80 },
      { x: 508, y: 576, key: 'aoe_tree_autumn_1', s: 0.82 },
      { x: 256, y: 458, key: 'aoe_tree_cypress_1', s: 0.82 },
      { x: 326, y: 518, key: 'aoe_tree_cypress_1', s: 0.80 },
      { x: 186, y: 526, key: 'aoe_tree_oak_2', s: 0.78 },
      { x: 424, y: 604, key: 'aoe_tree_autumn_2', s: 0.80 },
      { x: 506, y: 112, key: 'aoe_tree_cypress_1', s: 0.84 },
      { x: 786, y: 120, key: 'aoe_tree_cypress_1', s: 0.84 },
      { x: 690, y: 158, key: 'aoe_tree_oak_2', s: 0.76 },
      { x: 318, y: 280, key: 'aoe_tree_autumn_2', s: 0.78 },
      { x: 650, y: 586, key: 'aoe_tree_oak_1', s: 0.80 },
      { x: 374, y: 222, key: 'aoe_tree_oak_2', s: 0.78 },
      { x: 486, y: 288, key: 'aoe_tree_oak_1', s: 0.78 },
      { x: 578, y: 318, key: 'aoe_tree_autumn_2', s: 0.76 },
      { x: 674, y: 356, key: 'aoe_tree_oak_2', s: 0.78 },
      { x: 414, y: 392, key: 'aoe_tree_oak_1', s: 0.78 },
      { x: 562, y: 482, key: 'aoe_tree_cypress_1', s: 0.80 },
      { x: 716, y: 500, key: 'aoe_tree_autumn_2', s: 0.78 },
      { x: 356, y: 488, key: 'aoe_tree_oak_2', s: 0.76 }
    ],
    ocean: [
      { x: 394, y: 356, key: 'aoe_o_coral_1', s: 0.80 },
      { x: 468, y: 326, key: 'aoe_o_kelp_1', s: 0.82 },
      { x: 536, y: 316, key: 'aoe_o_coral_2', s: 0.80 },
      { x: 378, y: 284, key: 'aoe_o_kelp_2', s: 0.78 },
      { x: 626, y: 274, key: 'aoe_o_kelp_1', s: 0.84 },
      { x: 508, y: 114, key: 'aoe_o_kelp_1', s: 0.82 },
      { x: 786, y: 118, key: 'aoe_o_kelp_1', s: 0.82 },
      { x: 310, y: 404, key: 'aoe_o_coral_2', s: 0.78 },
      { x: 558, y: 454, key: 'aoe_o_coral_1', s: 0.80 },
      { x: 690, y: 418, key: 'aoe_o_kelp_2', s: 0.80 },
      { x: 688, y: 484, key: 'aoe_o_coral_2', s: 0.80 },
      { x: 422, y: 506, key: 'aoe_o_coral_1', s: 0.78 },
      { x: 312, y: 552, key: 'aoe_o_kelp_1', s: 0.78 },
      { x: 478, y: 576, key: 'aoe_o_coral_2', s: 0.78 },
      { x: 218, y: 502, key: 'aoe_o_kelp_2', s: 0.78 },
      { x: 586, y: 582, key: 'aoe_o_coral_1', s: 0.80 },
      { x: 280, y: 282, key: 'aoe_o_coral_1', s: 0.78 },
      { x: 636, y: 356, key: 'aoe_o_kelp_1', s: 0.78 }
    ]
  };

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
        flipX: rng() < 0.5,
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
        flipX: rng() < 0.5,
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
        flipX: rng() < 0.5,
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

    // 2. East Acropolis-to-Waterfall Bluff Rampart ('\' 2:1 slope descending cleanly east of Citadel dome!)
    // Zero overlap with golden dome, zero disconnected vertical pieces!
    pieces.push({ key: kGateNW, x: 816, y: 66, kind: 'gate', scale: 0.88 });
    pieces.push({ key: kWallNW, x: 850, y: 83, kind: 'wall', scale: 0.94 });
    pieces.push({ key: kTower, x: 876, y: 100, kind: 'tower', scale: 0.88 });
    // Standalone cliff-crest lookout watchtower overlooking the waterfall plunge pool
    pieces.push({ key: kTower, x: 856, y: 180, kind: 'tower', scale: 0.86 });

    // 3. Era-3 Imperial Bridgehead & Harbor Outpost Ramparts (asymmetric river defense, zero center clutter!)
    if (metrics.wallTier >= 2) {
      if (isOcean) {
        // Basalt bridgehead sentry tower + short flank wall guarding eastern approaches
        pieces.push({ key: kTower, x: 808, y: 368, kind: 'tower', scale: 0.90 });
        pieces.push({ key: kWallNE, x: 780, y: 382, kind: 'wall', scale: 0.90 });
        // Southern reef approach watchtower (cleanly separated from port piers!)
        pieces.push({ key: kTower, x: 662, y: 618, kind: 'tower', scale: 0.86 });
      } else {
        // Dark-roofed stone watchtower overlooking the arched bridge (matching aoe2_pixel_calibration Panel A!)
        pieces.push({ key: kTower, x: 836, y: 344, kind: 'tower', scale: 0.92 });
        pieces.push({ key: kWallNE, x: 808, y: 358, kind: 'wall', scale: 0.90 });
        // Riverside harbor approach watchtower (cleanly separated from quay!)
        pieces.push({ key: kTower, x: 706, y: 544, kind: 'tower', scale: 0.86 });
      }
    }

    return pieces;
  }

  // Elevated Stone Aqueduct / Thermal Conduit Arches
  // Note sprite orientation: aoe_aqueduct_arch slopes '/' (+44, -22), aoe_o_conduit slopes '\' (+44, +22)!
  function computeAqueductPieces(metrics) {
    const pieces = [];
    if (!metrics.hasAqueduct) return pieces;
    const isOcean = metrics.isOcean;
    const key = isOcean ? 'aoe_o_conduit' : 'aoe_aqueduct_arch';
    const count = (metrics.irrigationCount >= 3 || metrics.era >= 3) ? 4 : 3;

    if (isOcean) {
      // '\' descending hydrothermal conduit arches cleanly above the NW villas toward the Acropolis stair foot
      for (let i = 0; i < count; i++) {
        pieces.push({
          key: key,
          x: 328 + i * 44,
          y: 172 + i * 22,
          kind: 'aqueduct',
          scale: 0.88
        });
      }
    } else {
      // '/' ascending Roman stone aqueduct arches seated firmly on the grassy hillside bench SW of the cliff edge
      const landCount = Math.min(3, count);
      for (let i = 0; i < landCount; i++) {
        pieces.push({
          key: key,
          x: 702 + i * 44,
          y: 224 - i * 22,
          kind: 'aqueduct',
          scale: 0.88
        });
      }
    }
    return pieces;
  }

  // Compute all placed structures (ALL 27 building IDs + ALL 3 Permanent Wonders)
  function computePlacedStructures(state, profile, metrics, anc) {
    const placed = [];
    const era = metrics.era;
    const isOcean = metrics.isOcean;
    const b = (state && state.buildings) || {};
    const slotsMap = isOcean ? OCEAN_SLOTS : LAND_SLOTS;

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
      for (let i = 0; i < shown; i++) {
        const sl = slots[i];
        const spriteKey = resolveAoe2BuildingSprite(bldId, era, isOcean, i, sl.forceKey);
        placed.push({
          bldId: bldId,
          zoneId: zoneId,
          spriteKey: spriteKey,
          name: name,
          count: cnt,
          x: sl.x,
          y: sl.y,
          scale: sl.s || 0.86,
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

    // All 3 Permanent Wonders seated cleanly on anchors.acropolis.wonders!
    const wonders = (state && state.wonders) || {};
    const wCoords = (anc.acropolis && anc.acropolis.wonders) || [[555, 85], [650, 70], [745, 92]];
    const wonderSpecs = [
      { key: 'stone',  idx: 0, land: 'aoe_wonder_stone',   ocean: 'aoe_o_wonder_1', scale: 0.78, minY: 84 },
      { key: 'bronze', idx: 1, land: 'aoe_wonder_bronze',  ocean: 'aoe_o_wonder_2', scale: 0.78, minY: 74 },
      { key: 'iron',   idx: 2, land: 'aoe_wonder_citadel', ocean: 'aoe_o_wonder_3', scale: 0.88, minY: 96 }
    ];
    const DATA = window.STARFIRE_CIV_DATA;
    for (let i = 0; i < wonderSpecs.length; i++) {
      const ws = wonderSpecs[i];
      const stage = Math.max(0, Math.floor(wonders[ws.key] || 0));
      if (stage <= 0) continue;
      const pt = wCoords[ws.idx] || wCoords[0];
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
        scale: stage >= 3 ? ws.scale : ws.scale * 0.88,
        isWonder: true,
        wonderStage: stage,
        completed: stage >= 4
      });
    }

    return placed;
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
    if (!m.blendCanvas) {
      m.blendCanvas = document.createElement('canvas');
      m.blendCanvas.width = WORLD_W;
      m.blendCanvas.height = WORLD_H;
      m.maskCanvas = document.createElement('canvas');
      m.maskCanvas.width = WORLD_W;
      m.maskCanvas.height = WORLD_H;
    }

    const bCtx = m.blendCanvas.getContext('2d');
    const mCtx = m.maskCanvas.getContext('2d');
    const isOcean = metrics.isOcean;

    bCtx.clearRect(0, 0, WORLD_W, WORLD_H);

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
      mCtx.clearRect(0, 0, WORLD_W, WORLD_H);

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

        bCtx.drawImage(m.maskCanvas, 0, 0);
      }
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
        const rx = Math.min(54, cz.rx * 0.36) * (0.45 + rng() * 0.45);
        const ry = Math.min(34, cz.ry * 0.36) * (0.45 + rng() * 0.45);
        citizens.push({
          idx: i,
          speciesId: speciesId,
          mode: 'orbit',
          homeX: cz.x,
          homeY: cz.y,
          x: cz.x + Math.cos(ang) * rx,
          y: cz.y + Math.sin(ang) * ry,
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
        targetH: isOcean ? 18 : 16,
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
          targetH: 13,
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
          targetH: 20,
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
          targetH: 26,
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
  function createAnchoredSprite(PIXI, core, key, x, y, scaleOrOpts, fallbackAnchorY, pendingList) {
    const tex = core.assets.getTexture(key);
    const sp = new PIXI.Sprite(tex || PIXI.Texture.EMPTY);
    sp.position.set(Math.round(x), Math.round(y));

    function applyAnchorAndScale(loadedTex) {
      const meta = core.assets.getFrameMeta(key);
      if (meta && typeof meta.anchorX === 'number' && typeof meta.anchorY === 'number') {
        sp.anchor.set(meta.anchorX, meta.anchorY);
      } else {
        sp.anchor.set(0.5, fallbackAnchorY !== undefined ? fallbackAnchorY : 0.85);
      }
      if (typeof scaleOrOpts === 'object' && scaleOrOpts && scaleOrOpts.targetH) {
        const h = (meta && meta.origH) || (loadedTex && loadedTex.height) || 48;
        const sc = scaleOrOpts.targetH / Math.max(1, h);
        sp.scale.set(sc, sc);
      } else {
        const sc = typeof scaleOrOpts === 'number' ? scaleOrOpts : 1.0;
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
    const structures = computePlacedStructures(state, profile, metrics, anc);
    const wallPieces = computeWallPieces(metrics, anc);
    const aqueductPieces = computeAqueductPieces(metrics);

    m.isOcean = isOcean;
    m.trackAnc = anc;
    m.roadMap = roadMap;
    m.metrics = metrics;
    m.structures = structures;
    m.wallPieces = wallPieces;
    m.aqueductPieces = aqueductPieces;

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
        let blocked = false;
        for (let k = 0; k < structures.length; k++) {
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

    // Re-bake static 1280x720 TerrainBaker RenderTexture ONLY when bake signature changes!
    const bakeSig = [
      isOcean ? 'O' : 'L',
      habitat,
      wildImg ? 1 : 0,
      pavedImg ? 1 : 0,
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
      const tempBt = PIXI.BaseTexture.from(composedCanvas, {
        scaleMode: PIXI.SCALE_MODES.NEAREST,
        mipmap: PIXI.MIPMAP_MODES ? PIXI.MIPMAP_MODES.OFF : 0,
        resolution: 1
      });
      const tempTex = new PIXI.Texture(tempBt);
      try {
        m.terrainBaker.bake(function (temp) {
          const sp = new PIXI.Sprite(tempTex);
          temp.addChild(sp);
        });
      } finally {
        try { tempTex.destroy(true); } catch (_) { /* ignore */ }
      }
    }

    // Rebuild Y-sorted worldObjects container cleanly
    const oldObjs = m.worldObjects.removeChildren();
    for (let i = 0; i < oldObjs.length; i++) {
      try { oldObjs[i].destroy({ children: true, texture: false, baseTexture: false }); } catch (_) { /* ignore */ }
    }
    m.pendingTextures = [];
    m.swayTreeNodes = [];
    m.clickableWalls = [];
    m.clickableTrees = [];
    m.smokeEmitters = [];
    m.windmillNodes = [];

    // 1. Felled Tree Stumps & Stacked Logs along Active Logging Frontier
    for (let i = 0; i < stumpList.length; i++) {
      const st = stumpList[i];
      const sp = createAnchoredSprite(PIXI, core, st.stumpKey, st.x, st.y, st.scale * 0.92, 0.76, m.pendingTextures);
      if (st.flipX) sp.scale.x = -Math.abs(sp.scale.x);
      sp.zIndex = Math.round(st.y);
      m.worldObjects.addChild(sp);
    }

    // 2. Low Bushes / Boulders / Reef Corals
    for (let i = 0; i < standingBushes.length; i++) {
      const bsh = standingBushes[i];
      const sp = createAnchoredSprite(PIXI, core, bsh.spriteKey, bsh.x, bsh.y, bsh.scale, 0.80, m.pendingTextures);
      if (bsh.flipX) sp.scale.x = -Math.abs(sp.scale.x);
      sp.zIndex = Math.round(bsh.y);
      m.worldObjects.addChild(sp);
    }

    // 3. Standing Dense Overlapping Groves & Individual Trees (Option-A AoE2 Atlases!)
    for (let i = 0; i < standingTrees.length; i++) {
      const tr = standingTrees[i];
      let key = tr.spriteKey;
      if (!isOcean && seasonIdx === 2 && tr.autumnConvert) {
        key = tr.kind === 'grove' ? 'aoe_grove_autumn' : 'aoe_tree_autumn_1';
      }
      const sp = createAnchoredSprite(PIXI, core, key, tr.x, tr.y, tr.scale, 0.86, m.pendingTextures);
      sp.scale.x = tr.flipX ? -Math.abs(sp.scale.x) : Math.abs(sp.scale.x);
      sp.zIndex = Math.round(tr.y);
      m.worldObjects.addChild(sp);

      m.swayTreeNodes.push({
        sprite: sp,
        phase: tr.phase,
        amp: isOcean ? (tr.kind === 'grove' ? 0.022 : 0.036) : (tr.kind === 'grove' ? 0.008 : 0.015)
      });
      m.clickableTrees.push({
        id: tr.id,
        x: tr.x,
        y: tr.y,
        r: tr.kind === 'grove' ? 30 : 18,
        sprite: sp
      });
    }

    // 4. Ornamental Urban Trees & Slender Cypresses weaving between city houses & plazas!
    for (let i = 0; i < ornamentals.length; i++) {
      const ot = ornamentals[i];
      const sp = createAnchoredSprite(PIXI, core, ot.key, ot.x, ot.y, ot.s, 0.89, m.pendingTextures);
      if (i % 2 === 1) sp.scale.x = -Math.abs(sp.scale.x);
      sp.zIndex = Math.round(ot.y);
      m.worldObjects.addChild(sp);
      m.swayTreeNodes.push({
        sprite: sp,
        phase: i * 1.17,
        amp: isOcean ? 0.028 : 0.012
      });
    }

    // 5. Day-1 / Era-1 Cozy Camp Hearth (aoe_camp_hearth / aoe_o_hearth) at anchors.center!
    if (metrics.era === 1 && metrics.totalBld <= 4) {
      const hearthKey = isOcean ? 'aoe_o_hearth' : 'aoe_camp_hearth';
      const hearthSp = createAnchoredSprite(PIXI, core, hearthKey, anc.center[0], anc.center[1] + 4, 0.96, 0.80, m.pendingTextures);
      hearthSp.zIndex = Math.round(anc.center[1] + 4);
      m.worldObjects.addChild(hearthSp);
      m.hearthSprite = hearthSp;
    } else {
      m.hearthSprite = null;
    }

    // 6. Elevated Stone Aqueduct / Hydrothermal Conduit Arches
    for (let i = 0; i < aqueductPieces.length; i++) {
      const aq = aqueductPieces[i];
      const sp = createAnchoredSprite(PIXI, core, aq.key, aq.x, aq.y, aq.scale || 0.88, 0.78, m.pendingTextures);
      sp.zIndex = Math.round(aq.y);
      m.worldObjects.addChild(sp);
    }

    // 7. Organic Asymmetric Hillside Walls, Dark-Roofed Towers & Grand Gatehouses
    for (let i = 0; i < wallPieces.length; i++) {
      const wp = wallPieces[i];
      const sp = createAnchoredSprite(PIXI, core, wp.key, wp.x, wp.y, wp.scale || 0.92, 0.80, m.pendingTextures);
      sp.zIndex = Math.round(wp.y);
      m.worldObjects.addChild(sp);

      if (wp.kind === 'tower' || wp.kind === 'gate') {
        m.clickableWalls.push({ x: wp.x, y: wp.y, kind: wp.kind, r: wp.kind === 'gate' ? 30 : 22 });
      }
    }

    // 8. All Built Structures & All 3 Permanent Wonders (100% Option-A No-Outline AoE2!)
    for (let i = 0; i < structures.length; i++) {
      const st = structures[i];
      const sp = createAnchoredSprite(PIXI, core, st.spriteKey, st.x, st.y, st.scale, 0.83, m.pendingTextures);
      sp.zIndex = Math.round(st.y);
      m.worldObjects.addChild(sp);

      if (st.smoke || st.steam) {
        m.smokeEmitters.push({
          x: st.x + (isOcean ? 8 : 10) * st.scale,
          y: st.y - (st.spriteKey.indexOf('furnace') >= 0 ? 58 : 44) * st.scale,
          steam: !!st.steam,
          phase: i * 1.43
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

    // 9. Living Citizens (13-16px realistic AoE2 scale!), Wildlife, Caravans & Sailing Boats
    const actors = createLivingActors(metrics, speciesId, anc, roadMap);
    m.actors = actors;

    for (let i = 0; i < actors.citizens.length; i++) {
      const c = actors.citizens[i];
      const sp = createAnchoredSprite(PIXI, core, c.speciesId, c.x, c.y, { targetH: 15 }, 0.90, m.pendingTextures);
      sp.zIndex = Math.round(c.y);
      m.worldObjects.addChild(sp);
      c.sprite = sp;
    }

    for (let i = 0; i < actors.wildlife.length; i++) {
      const w = actors.wildlife[i];
      const sp = createAnchoredSprite(PIXI, core, w.key, w.x, w.y, { targetH: w.targetH || 15 }, 0.88, m.pendingTextures);
      sp.zIndex = Math.round(w.y);
      m.worldObjects.addChild(sp);
      w.sprite = sp;
    }

    for (let i = 0; i < actors.caravans.length; i++) {
      const cv = actors.caravans[i];
      const sp = createAnchoredSprite(PIXI, core, cv.key, cv.x, cv.y, { targetH: cv.targetH || 20 }, 0.88, m.pendingTextures);
      sp.zIndex = Math.round(cv.y);
      m.worldObjects.addChild(sp);
      cv.sprite = sp;
    }

    for (let i = 0; i < actors.ships.length; i++) {
      const sh = actors.ships[i];
      const sp = createAnchoredSprite(PIXI, core, sh.key, sh.x, sh.y, { targetH: sh.targetH || 26 }, 0.78, m.pendingTextures);
      sp.zIndex = Math.round(sh.y);
      m.worldObjects.addChild(sp);
      sh.sprite = sp;
    }

    if (!isOcean) {
      const birdSp = createAnchoredSprite(PIXI, core, 'spr_bird_flock', 240, 108, 0.82, 0.5, m.pendingTextures);
      birdSp.zIndex = 2000;
      birdSp.alpha = 0.74;
      m.worldObjects.addChild(birdSp);
      m.birdSprite = birdSp;
    } else {
      m.birdSprite = null;
    }

    // 10. Clean Uncluttered District Micro-Tags
    buildDistrictMicroTags(PIXI, m, state, profile, anc);
  }

  // =========================================================================
  // 12. Per-Frame Living Animation, Waterfall Spray, Chimney Smoke & Hover FX
  // =========================================================================
  function updateLivingWorld(m, dt, t, seasonProgress) {
    const isOcean = m.isOcean;
    const anc = m.trackAnc || getActiveTrackAnchors(m, isOcean);

    // Resolve any asynchronously loaded textures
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

    // Gentle foliage / kelp current sway
    const swaySpeed = isOcean ? 1.75 : 1.25;
    for (let i = 0; i < m.swayTreeNodes.length; i++) {
      const tn = m.swayTreeNodes[i];
      tn.sprite.skew.x = Math.sin(t * swaySpeed + tn.phase) * tn.amp;
    }

    // Subtle grounded contact shadows under moving actors & ship wakes
    const shadowGfx = m.actorShadowGfx;
    shadowGfx.clear();
    const shadowCol = isOcean ? 0x051a26 : 0x2b2416;

    const actors = m.actors;
    if (actors) {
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

        const bob = Math.abs(Math.sin(t * 7.6 + c.bobPhase)) * 1.2;
        if (c.sprite) {
          c.sprite.position.set(Math.round(c.x), Math.round(c.y - bob));
          const magX = Math.abs(c.sprite.scale.x);
          if (Math.abs(c.x - prevX) > 0.01) c.flipX = c.x < prevX;
          c.sprite.scale.x = c.flipX ? -magX : magX;
          c.sprite.zIndex = Math.round(c.y);
        }
        shadowGfx.beginFill(shadowCol, 0.28);
        shadowGfx.drawEllipse(Math.round(c.x), Math.round(c.y + 1), 4.5, 2);
        shadowGfx.endFill();
      }

      for (let i = 0; i < actors.wildlife.length; i++) {
        const w = actors.wildlife[i];
        const prevX = w.x;
        w.ang += w.speed * dt;
        w.x = w.homeX + Math.cos(w.ang) * w.rx;
        w.y = w.homeY + Math.sin(w.ang * 1.3) * w.ry;
        const bob = w.isJelly ? Math.sin(t * 2.6 + w.phase) * 3.0 : Math.abs(Math.sin(t * 5.2 + w.phase)) * 0.9;
        if (w.sprite) {
          w.sprite.position.set(Math.round(w.x), Math.round(w.y - bob));
          const magX = Math.abs(w.sprite.scale.x);
          if (Math.abs(w.x - prevX) > 0.01) w.sprite.scale.x = (w.x < prevX) ? -magX : magX;
          w.sprite.zIndex = Math.round(w.y);
        }
        shadowGfx.beginFill(shadowCol, 0.24);
        shadowGfx.drawEllipse(Math.round(w.x), Math.round(w.y + 1), 5, 2);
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
        const bounce = Math.sin(t * 8.5 + i) * 0.7;
        if (cv.sprite) {
          cv.sprite.position.set(Math.round(cv.x), Math.round(cv.y - bounce));
          const magX = Math.abs(cv.sprite.scale.x);
          if (Math.abs(cv.x - prevX) > 0.01) cv.sprite.scale.x = (cv.x < prevX) ? -magX : magX;
          cv.sprite.zIndex = Math.round(cv.y);
        }
        shadowGfx.beginFill(shadowCol, 0.28);
        shadowGfx.drawEllipse(Math.round(cv.x), Math.round(cv.y + 1), 9, 3.5);
        shadowGfx.endFill();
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
        const rock = Math.sin(t * 2.8 + sh.phase) * 1.2;
        if (sh.sprite) {
          sh.sprite.position.set(Math.round(sh.x), Math.round(sh.y + rock));
          const magX = Math.abs(sh.sprite.scale.x);
          if (Math.abs(sh.x - prevX) > 0.01) sh.sprite.scale.x = (sh.x < prevX) ? -magX : magX;
          sh.sprite.zIndex = Math.round(sh.y);
        }
        shadowGfx.lineStyle(1, isOcean ? 0x67e8f9 : 0xe0f7fa, 0.48);
        shadowGfx.drawEllipse(Math.round(sh.x), Math.round(sh.y + 4), 12 + Math.sin(t * 3.8 + i) * 2, 3.5);
        shadowGfx.lineStyle(0);
      }
    }

    if (m.birdSprite) {
      const bx = ((t * 26 + 160) % (WORLD_W + 160)) - 80;
      const by = 82 + Math.sin(t * 0.65) * 24;
      m.birdSprite.position.set(Math.round(bx), Math.round(by));
    }

    // Ambient Living FX Layer: Waterfall Foam, River Shimmer, Hearth Embers, Chimney Smoke, Windmill Glints
    const fx = m.ambientFxGfx;
    fx.clear();

    // A. Cascading Waterfall Foam Streaks & Rising Splash Mist (over anchors.waterfall)
    const wfX = anc.waterfall[0];
    const wfY = anc.waterfall[1];
    for (let i = 0; i < 12; i++) {
      const fall = (t * 0.85 + i * 0.083) % 1.0;
      const sx = wfX - 24 + ((i * 19) % 48);
      const sy = wfY - 40 + fall * 70;
      const col = isOcean ? (i % 2 === 0 ? 0x99f6e4 : 0x38bdf8) : (i % 2 === 0 ? 0xffffff : 0xdbf4ff);
      const alpha = Math.sin(fall * Math.PI) * (isOcean ? 0.52 : 0.46);
      fx.beginFill(col, alpha);
      fx.drawRect(Math.round(sx), Math.round(sy), 2, 7);
      fx.endFill();
    }
    // Splash basin mist puffs & spray droplets
    for (let i = 0; i < 9; i++) {
      const life = (t * 0.55 + i * 0.111) % 1.0;
      const px = wfX - 28 + ((i * 23) % 56) + Math.sin(t * 2.4 + i) * 5;
      const py = wfY + 30 - life * (isOcean ? 28 : 16);
      const r = isOcean ? (1.8 + (1 - life) * 2.5) : (3.5 + life * 6.5);
      const col = isOcean ? (i % 2 === 0 ? 0xa5f3fc : 0x22d3ee) : 0xf4fbff;
      fx.beginFill(col, (1 - life) * (isOcean ? 0.44 : 0.28));
      fx.drawCircle(Math.round(px), Math.round(py), r);
      fx.endFill();
    }

    // B. Crisp Pixel-Stepped Water Glints gliding down anchors.riverSpline (skipping bridge deck span)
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
        const off = Math.sin(i * 6.7 + Math.floor(t * 2.5) * 0.35) * 22;
        const blink = Math.sin(t * 3.6 + i * 2.1);
        if (blink > 0.20) {
          fx.beginFill(isOcean ? 0x67e8f9 : 0xf8feff, (blink - 0.20) * (isOcean ? 0.55 : 0.68));
          fx.drawRect(Math.round(p.x + off), Math.round(p.y), 4, 1);
          fx.endFill();
        }
      }
    }

    // C. Central Camp Hearth Embers & Woodsmoke (Land) / Bioluminescent Pearl Bubbles (Ocean)
    const hearthPulse = 0.5 + 0.5 * Math.sin(t * 6.2);
    const stokeBoost = clamp(m.hearthStokeTimer, 0, 1);
    if (m.hearthStokeTimer > 0) m.hearthStokeTimer = Math.max(0, m.hearthStokeTimer - dt * 0.45);

    if (m.hearthSprite || stokeBoost > 0.01) {
      const hx = anc.center[0] + (isOcean ? 0 : 4);
      const hy = anc.center[1] - (isOcean ? 4 : 1);
      if (isOcean) {
        // Pure cyan hydrothermal light pool + rising bubbles (ZERO fire!)
        fx.beginFill(0x22d3ee, 0.16 + hearthPulse * 0.12 + stokeBoost * 0.22);
        fx.drawEllipse(hx, hy + 2, 24 + hearthPulse * 4 + stokeBoost * 8, 12 + hearthPulse * 2);
        fx.endFill();
        for (let b = 0; b < 9; b++) {
          const life = (t * 0.54 + b * 0.111) % 1.0;
          const bx = hx + Math.sin(t * 3.0 + b * 2.1) * (3 + life * 7);
          const by = hy - 4 - life * 34;
          fx.beginFill(b % 2 === 0 ? 0xa5f3fc : 0x38bdf8, (1 - life) * (0.76 + stokeBoost * 0.20));
          fx.drawCircle(Math.round(bx), Math.round(by), b % 3 === 0 ? 2.0 : 1.3);
          fx.endFill();
        }
      } else {
        // Warm crackling campfire ember glow + rising sparks + thin woodsmoke wisps
        fx.beginFill(0xf59e0b, 0.15 + hearthPulse * 0.10 + stokeBoost * 0.22);
        fx.drawEllipse(hx, hy + 2, 20 + hearthPulse * 3 + stokeBoost * 8, 10 + hearthPulse * 2);
        fx.endFill();
        for (let e = 0; e < 6; e++) {
          const life = (t * 0.90 + e * 0.166) % 1.0;
          const ex = hx + Math.sin(t * 4.2 + e * 2.3) * (2 + life * 5);
          const ey = hy - 5 - life * 26;
          fx.beginFill(e % 2 === 0 ? 0xfde047 : 0xf97316, (1 - life) * (0.86 + stokeBoost * 0.14));
          fx.drawRect(Math.round(ex), Math.round(ey), 2, 2);
          fx.endFill();
        }
        for (let s = 0; s < 5; s++) {
          const life = (t * 0.30 + s * 0.20) % 1.0;
          const sx = hx + life * 11 + Math.sin(t * 1.6 + s * 1.9) * 3.5;
          const sy = hy - 12 - life * 36;
          fx.beginFill(0xf1ece3, (1 - life) * 0.24);
          fx.drawCircle(Math.round(sx), Math.round(sy), 2.2 + life * 4.0);
          fx.endFill();
        }
      }
    }

    // D. Active Kiln / Foundry / Furnace Chimney Smoke (Land) or Thermal Vent Plumes (Ocean)
    for (let i = 0; i < m.smokeEmitters.length; i++) {
      const em = m.smokeEmitters[i];
      const count = em.steam ? 5 : 4;
      for (let k = 0; k < count; k++) {
        const life = (t * (em.steam ? 0.52 : 0.36) + k / count + em.phase) % 1.0;
        const px = em.x + life * (isOcean ? 4 : 13) + Math.sin(t * 2.2 + k * 2 + em.phase) * 2.5;
        const py = em.y - life * (em.steam ? 34 : 28);
        if (isOcean) {
          fx.beginFill(em.steam ? 0x99f6e4 : 0x38bdf8, (1 - life) * 0.46);
          fx.drawCircle(Math.round(px), Math.round(py), 1.4 + life * 2.2);
          fx.endFill();
        } else {
          const col = em.steam ? 0xf4f6f8 : 0xd6cfc2;
          fx.beginFill(col, (1 - life) * (em.steam ? 0.34 : 0.26));
          fx.drawCircle(Math.round(px), Math.round(py), 2.0 + life * 3.8);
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
        fx.beginFill(0x67e8f9, 0.16 + pulse * 0.14);
        fx.drawCircle(Math.round(wn.x), Math.round(wn.y), 7 + pulse * 3);
        fx.endFill();
        const bx = wn.x + Math.cos(ang) * 11;
        const by = wn.y + Math.sin(ang) * 11;
        fx.beginFill(0xa5f3fc, 0.55);
        fx.drawCircle(Math.round(bx), Math.round(by), 1.5);
        fx.endFill();
      } else {
        // Subtle sunlit wind-glint orbiting windmill sail tip (never clashes with baked pixel sails!)
        const gx = wn.x + Math.cos(ang) * 14 * wn.scale;
        const gy = wn.y + Math.sin(ang) * 14 * wn.scale;
        fx.beginFill(0xfffbeb, 0.38);
        fx.drawRect(Math.round(gx), Math.round(gy), 2, 2);
        fx.endFill();
      }
    }

    // F. Completed Wonder Golden / Bioluminescent Sunlit Halo Shimmer
    for (let i = 0; i < m.structures.length; i++) {
      const st = m.structures[i];
      if (!st.isWonder || !st.completed) continue;
      const glow = 0.5 + 0.5 * Math.sin(t * 2.2 + i * 1.5);
      fx.beginFill(isOcean ? 0x38bdf8 : 0xfde047, 0.10 + glow * 0.08);
      fx.drawEllipse(st.x, st.y - 38 * st.scale, 26 + glow * 4, 15 + glow * 3);
      fx.endFill();
      for (let p = 0; p < 3; p++) {
        const life = (t * 0.44 + p * 0.33 + i * 0.2) % 1.0;
        const mx = st.x + Math.cos(t * 1.5 + p * 2.2) * 18;
        const my = st.y - 24 - life * 38;
        fx.beginFill(isOcean ? 0xa5f3fc : 0xfef08a, (1 - life) * 0.72);
        fx.drawRect(Math.round(mx), Math.round(my), 2, 2);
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
        fx.beginFill(moteCol, isOcean ? 0.26 : (seasonIdx === 3 ? 0.54 : 0.38));
        fx.drawRect(Math.round(mx), Math.round(my), 2, 2);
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

      const terrainBaker = core.createTerrainBaker(WORLD_W, WORLD_H);
      sceneLayer.addChild(terrainBaker.sprite);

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

      // Subtle crisp daylight SeasonLightFilter (never darkening; matches Option-A sunlit look!)
      const shaders = window.STARFIRE_WORLD_SHADERS;
      let seasonFilter = null;
      const fw = (core.renderer && core.renderer.width) || core.VIEW_W || 640;
      const fh = (core.renderer && core.renderer.height) || core.VIEW_H || 360;
      const viewRect = new PIXI.Rectangle(0, 0, fw, fh);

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
        actorShadowGfx: actorShadowGfx,
        worldObjects: worldObjects,
        ambientFxGfx: ambientFxGfx,
        hoverGfx: hoverGfx,
        bannerContainer: bannerContainer,
        seasonFilter: seasonFilter,
        blendCanvas: null,
        maskCanvas: null,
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
        placedStructures: m.structures.length,
        wallPieces: m.wallPieces.length,
        aqueductPieces: m.aqueductPieces.length,
        citizens: m.actors ? m.actors.citizens.length : 0,
        wildlife: m.actors ? m.actors.wildlife.length : 0,
        caravans: m.actors ? m.actors.caravans.length : 0,
        ships: m.actors ? m.actors.ships.length : 0,
        pendingTextures: m.pendingTextures.length,
        badgesVisible: m.badgesVisible,
        hasSeasonFilter: !!m.seasonFilter,
        bakeCount: bakerStats ? bakerStats.bakeCount : 0,
        terrainBaker: bakerStats
      };
    }
  };

  window.STARFIRE_WORLD_LAYERS.capital = capitalLayer;
})();
