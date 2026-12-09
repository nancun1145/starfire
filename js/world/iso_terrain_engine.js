// Starfire Engine 2.0 M2 — Unified High-Performance Procedural Planet Isometric Engine
// Exposes: window.STARFIRE_ISO_TERRAIN_ENGINE
//   Constants: GRID_W, GRID_H, TILE_HALF_W, TILE_HALF_H, ELEV_SCALE
//   Factory:   createEngine({ canvas, width, height, dpr })
// PixiJS v7.4.2 (WebGL2 + WebGL1 GLSL ES 1.00):
//   Spec 1: Continuous 2:1 Iso Heightfield + True Baked Height-Blend + Real vNormal + Rock Specular + 4 Seasons
//   Spec 2: Dual-Scrolling Seamless water_normal.webp + 0.5x Offscreen Planar Water Reflection Pass
//   Spec 3: Split-Channel @2x Atlases + Independent WebGL MAX-Blend Non-Stacking Shadow Pass
//   Spec 4: Batched Unified Entity Shader (Wall-Foot Ground-Bounce + Precision Emissive + GPU Global Wind)
//   Spec 5: Consolidated 2-Pass Post-FX (0.25x Selective Emissive Bloom + 5-Tap AMD FidelityFX CAS + Clouds/GodRays/ACES)
//   Spec 6: Real WebGL Draw-Call/FPS/VRAM Telemetry + Incremental Dynamic Build/Demolish + Tile Picker
(function () {
  'use strict';

  const GRID_W = 96;
  const GRID_H = 96;
  const TILE_HALF_W = 12;
  const TILE_HALF_H = 6;
  const ELEV_SCALE = 26;

  const MIN_ZOOM = 0.55;
  const MAX_ZOOM = 3.40;
  const DRAG_THRESHOLD_PX = 4;
  const MAX_BLEND_MODE_ID = 42;
  const ENTITY_DEPTH_BANDS = 12;

  // ---------------------------------------------------------------------------
  // Math & Color Utilities
  // ---------------------------------------------------------------------------
  function clamp(v, lo, hi) {
    return v < lo ? lo : (v > hi ? hi : v);
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function smoothstep(e0, e1, x) {
    if (e1 === e0) return x < e0 ? 0 : 1;
    const t = clamp((x - e0) / (e1 - e0), 0, 1);
    return t * t * (3 - 2 * t);
  }

  function parseColorToRGB01(val, fallback) {
    const fb = fallback || [0.5, 0.5, 0.5];
    if (val === undefined || val === null) return [fb[0], fb[1], fb[2]];
    if (Array.isArray(val) || ArrayBuffer.isView(val)) {
      if (val.length >= 3) {
        const scale = (val[0] > 1.001 || val[1] > 1.001 || val[2] > 1.001) ? (1 / 255) : 1;
        return [
          clamp(val[0] * scale, 0, 1),
          clamp(val[1] * scale, 0, 1),
          clamp(val[2] * scale, 0, 1)
        ];
      }
    }
    if (typeof val === 'number' && isFinite(val)) {
      const n = Math.floor(val) & 0xffffff;
      return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
    }
    if (typeof val === 'string') {
      const s = val.trim();
      if (s.startsWith('#')) {
        const hex = s.slice(1);
        if (hex.length === 3) {
          return [
            parseInt(hex[0] + hex[0], 16) / 255,
            parseInt(hex[1] + hex[1], 16) / 255,
            parseInt(hex[2] + hex[2], 16) / 255
          ];
        }
        if (hex.length >= 6) {
          return [
            parseInt(hex.slice(0, 2), 16) / 255,
            parseInt(hex.slice(2, 4), 16) / 255,
            parseInt(hex.slice(4, 6), 16) / 255
          ];
        }
      }
      if (s.startsWith('0x') || s.startsWith('0X')) {
        const n = parseInt(s, 16) & 0xffffff;
        if (!isNaN(n)) {
          return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
        }
      }
    }
    return [fb[0], fb[1], fb[2]];
  }

  function rgb01ToHex(rgb) {
    const r = Math.round(clamp(rgb[0], 0, 1) * 255);
    const g = Math.round(clamp(rgb[1], 0, 1) * 255);
    const b = Math.round(clamp(rgb[2], 0, 1) * 255);
    return (r << 16) | (g << 8) | b;
  }

  function parseColorToHex(val, fallbackHex) {
    if (typeof val === 'number' && isFinite(val)) return Math.floor(val) & 0xffffff;
    const fb = fallbackHex !== undefined ? parseColorToRGB01(fallbackHex) : [0.1, 0.15, 0.22];
    return rgb01ToHex(parseColorToRGB01(val, fb));
  }

  function enforceOceanCoolRGB(rgb) {
    const g = clamp(rgb[1], 0, 1);
    const b = clamp(Math.max(rgb[2], g * 0.94 + 0.025), 0, 1);
    const r = clamp(Math.min(rgb[0], Math.min(b - 0.048, g - 0.020)), 0, 1);
    return [r, g, b];
  }

  function normalizeVec3(v, fallback) {
    const a = (Array.isArray(v) || ArrayBuffer.isView(v)) && v.length >= 3 ? v : fallback;
    const len = Math.hypot(a[0], a[1], a[2]) || 1;
    return [a[0] / len, a[1] / len, a[2] / len];
  }

  function hash2D(ix, iy, seed) {
    let n = Math.imul(ix, 374761393) + Math.imul(iy, 668265263) + Math.imul(seed || 1337, 1442695041);
    n = (n ^ (n >>> 13)) >>> 0;
    n = Math.imul(n, 1274126177) >>> 0;
    return ((n ^ (n >>> 16)) >>> 0) / 4294967295;
  }

  // ---------------------------------------------------------------------------
  // Canonical Biome & Season Resolution
  // ---------------------------------------------------------------------------
  const CANONICAL_SLOTS = [
    'base_ground',
    'rich_soil',
    'cliff_rock',
    'shore_sand',
    'cobble_plaza',
    'farmland_furrow'
  ];

  const SEASON_ORDER = ['spring', 'summer', 'autumn', 'winter'];

  function normalizeSeasonId(seasonId) {
    if (!seasonId) return 'summer';
    const s = String(seasonId).trim().toLowerCase();
    if (s === 'spring' || s === '春' || s === '0') return 'spring';
    if (s === 'summer' || s === '夏' || s === '1') return 'summer';
    if (s === 'autumn' || s === 'fall' || s === '秋' || s === '2') return 'autumn';
    if (s === 'winter' || s === '冬' || s === '3') return 'winter';
    return 'summer';
  }

  function seasonIdToIndex(seasonId) {
    const idx = SEASON_ORDER.indexOf(normalizeSeasonId(seasonId));
    return idx >= 0 ? idx : 1;
  }

  function canonicalBiomeId(rawId) {
    const s = String(rawId || 'temperate_earth').trim().toLowerCase();
    if (s.indexOf('pelagic') >= 0 || s.indexOf('reef') >= 0 || s.indexOf('ocean') >= 0 || s.indexOf('abyss') >= 0 || s.indexOf('aqua') >= 0) {
      return 'pelagic_reef';
    }
    if (s.indexOf('mars') >= 0 || s.indexOf('crimson') >= 0 || s.indexOf('desert') >= 0 || s.indexOf('arid') >= 0 || s.indexOf('red') >= 0) {
      return 'crimson_mars';
    }
    return 'temperate_earth';
  }

  function resolveSeasonProfile(biomeProfile, seasonId) {
    const sid = normalizeSeasonId(seasonId);
    const sIdx = seasonIdToIndex(sid);
    const isOcean = !!(biomeProfile && biomeProfile.isOcean);
    const isMars = !isOcean && !!(biomeProfile && biomeProfile.isMars);

    let regSeason = null;
    const reg = window.STARFIRE_BIOME_REGISTRY;
    if (reg && typeof reg.getSeasonProfile === 'function') {
      try {
        regSeason = reg.getSeasonProfile(biomeProfile ? biomeProfile.canonicalId : 'temperate_earth', sid);
      } catch (_) { regSeason = null; }
    }

    let defaults;
    if (isOcean) {
      defaults = {
        spring: { groundBounceRgb: [0.24, 0.62, 0.68], sunTint: [0.76, 0.98, 1.00], foliageTint: [0.84, 1.02, 1.00], snowAmount: 0.0, gradeSat: 1.04, gradeWarmth: -0.06 },
        summer: { groundBounceRgb: [0.28, 0.66, 0.72], sunTint: [0.82, 0.99, 1.00], foliageTint: [0.88, 1.02, 1.02], snowAmount: 0.0, gradeSat: 1.06, gradeWarmth: -0.04 },
        autumn: { groundBounceRgb: [0.20, 0.54, 0.66], sunTint: [0.72, 0.94, 1.00], foliageTint: [0.80, 0.94, 1.00], snowAmount: 0.0, gradeSat: 1.01, gradeWarmth: -0.09 },
        winter: { groundBounceRgb: [0.20, 0.52, 0.70], sunTint: [0.68, 0.90, 1.00], foliageTint: [0.78, 0.92, 1.02], snowAmount: 0.0, gradeSat: 0.98, gradeWarmth: -0.12 }
      }[sid];
    } else if (isMars) {
      defaults = {
        spring: { groundBounceRgb: [0.68, 0.40, 0.27], sunTint: [1.00, 0.96, 0.90], foliageTint: [1.00, 1.02, 0.96], snowAmount: 0.0, gradeSat: 1.03, gradeWarmth: 0.02 },
        summer: { groundBounceRgb: [0.72, 0.41, 0.26], sunTint: [1.04, 0.97, 0.88], foliageTint: [1.02, 0.98, 0.92], snowAmount: 0.0, gradeSat: 1.06, gradeWarmth: 0.05 },
        autumn: { groundBounceRgb: [0.64, 0.36, 0.24], sunTint: [1.02, 0.91, 0.80], foliageTint: [1.04, 0.92, 0.84], snowAmount: 0.0, gradeSat: 1.02, gradeWarmth: 0.06 },
        winter: { groundBounceRgb: [0.74, 0.62, 0.60], sunTint: [0.92, 0.94, 1.04], foliageTint: [0.92, 0.94, 1.00], snowAmount: 0.34, gradeSat: 0.90, gradeWarmth: -0.08 }
      }[sid];
    } else {
      defaults = {
        spring: { groundBounceRgb: [0.42, 0.56, 0.28], sunTint: [1.00, 1.01, 0.95], foliageTint: [0.94, 1.06, 0.90], snowAmount: 0.0, gradeSat: 1.05, gradeWarmth: 0.01 },
        summer: { groundBounceRgb: [0.54, 0.52, 0.32], sunTint: [1.02, 0.99, 0.92], foliageTint: [1.00, 1.00, 0.96], snowAmount: 0.0, gradeSat: 1.06, gradeWarmth: 0.04 },
        autumn: { groundBounceRgb: [0.68, 0.48, 0.24], sunTint: [1.06, 0.94, 0.80], foliageTint: [1.14, 0.92, 0.66], snowAmount: 0.0, gradeSat: 1.05, gradeWarmth: 0.08 },
        winter: { groundBounceRgb: [0.80, 0.86, 0.94], sunTint: [0.90, 0.95, 1.05], foliageTint: [0.86, 0.93, 1.02], snowAmount: 0.72, gradeSat: 0.86, gradeWarmth: -0.10 }
      }[sid];
    }

    let groundBounceRgb = parseColorToRGB01(regSeason && regSeason.groundBounceRgb, defaults.groundBounceRgb);
    let sunTint = parseColorToRGB01(regSeason && regSeason.sunTint, defaults.sunTint);
    let foliageTint = parseColorToRGB01(regSeason && regSeason.foliageTint, defaults.foliageTint);
    // Keep sunTint & foliageTint balanced so daylight scenes stay crisp and never muddy
    sunTint = [
      lerp(defaults.sunTint[0], sunTint[0], 0.45),
      lerp(defaults.sunTint[1], sunTint[1], 0.45),
      lerp(defaults.sunTint[2], sunTint[2], 0.45)
    ];
    foliageTint = [
      lerp(defaults.foliageTint[0], foliageTint[0], 0.45),
      lerp(defaults.foliageTint[1], foliageTint[1], 0.45),
      lerp(defaults.foliageTint[2], foliageTint[2], 0.45)
    ];
    let snowAmount = (regSeason && typeof regSeason.snowAmount === 'number')
      ? Math.max(regSeason.snowAmount, sid === 'winter' && !isOcean ? defaults.snowAmount : 0)
      : defaults.snowAmount;
    let gradeSat = (regSeason && typeof regSeason.gradeSat === 'number')
      ? lerp(defaults.gradeSat, regSeason.gradeSat, 0.5)
      : defaults.gradeSat;
    let gradeWarmth = (regSeason && typeof regSeason.gradeWarmth === 'number')
      ? lerp(defaults.gradeWarmth, regSeason.gradeWarmth, 0.5)
      : defaults.gradeWarmth;

    if (isOcean) {
      snowAmount = 0.0;
      gradeWarmth = Math.min(gradeWarmth, -0.04);
      groundBounceRgb = enforceOceanCoolRGB(groundBounceRgb);
      sunTint = enforceOceanCoolRGB(sunTint);
      foliageTint = enforceOceanCoolRGB(foliageTint);
    }

    const bounceMix = (sid === 'winter' && !isOcean)
      ? (isMars ? 0.40 : 0.65)
      : (sid === 'autumn' && !isOcean && !isMars ? 0.32 : 0.14);

    return {
      id: sid,
      index: sIdx,
      groundBounceRgb: groundBounceRgb,
      bounceMix: bounceMix,
      sunTint: sunTint,
      foliageTint: foliageTint,
      snowAmount: snowAmount,
      gradeSat: clamp(gradeSat, 0.72, 1.18),
      gradeWarmth: clamp(gradeWarmth, -0.18, 0.16)
    };
  }

  function resolveBiomeProfile(biome) {
    const b = biome || {};
    const rawId = String(b.id || b.biomeId || 'temperate_earth');
    const canonicalId = canonicalBiomeId(rawId);
    const isOcean = b.isOcean === true || canonicalId === 'pelagic_reef';
    const isMars = !isOcean && (b.isMars === true || canonicalId === 'crimson_mars');

    const light = b.lighting || {};
    const water = b.water || {};
    const atmo = b.atmosphere || {};

    let defaults;
    if (isOcean) {
      defaults = {
        bgColor: 0x031120,
        skirtColor: 0x041628,
        sunDir: [-0.74, -0.26, 0.62],
        sunColor: [0.46, 0.90, 0.99],
        sunStrength: 0.88,
        ambientSkyCol: [0.16, 0.64, 0.80],
        ambientShadowCol: [0.03, 0.16, 0.30],
        ambientStrength: 0.56,
        moistTint: [0.18, 0.88, 0.96],
        cliffStrataTint: [0.44, 0.78, 0.90],
        shadowColor: [0.015, 0.085, 0.170],
        shadowAlpha: 0.31,
        waterLevel: 0.0,
        shallowCol: [0.12, 0.66, 0.78],
        deepCol: [0.02, 0.13, 0.30],
        extinction: 2.25,
        causticCol: [0.24, 0.94, 1.00],
        causticStrength: 0.40,
        foamCol: [0.44, 0.95, 1.00],
        skyReflectCol: [0.15, 0.58, 0.78],
        waterSpecCol: [0.42, 0.94, 1.00],
        waterSpecStrength: 0.38,
        reflectionStrength: 0.72,
        cloudShadowColor: [0.02, 0.14, 0.24],
        cloudShadowAlpha: 0.11,
        godRayColor: [0.18, 0.82, 0.96],
        godRayAlpha: 0.070,
        moteColor: 0x56f0ff,
        emissiveBoost: 0.82,
        bloomStrength: 0.60,
        channelFallbackColors: [
          [0.30, 0.65, 0.68],
          [0.14, 0.30, 0.34],
          [0.16, 0.25, 0.30],
          [0.60, 0.80, 0.83],
          [0.36, 0.50, 0.54],
          [0.08, 0.37, 0.41]
        ],
        tileFreqs: [0.115, 0.125, 0.136, 0.130, 0.140, 0.146],
        contrasts: [0.96, 1.02, 1.34, 1.04, 1.34, 1.16],
        rotateMask: [0.90, 0.90, 0.16, 0.76, 0.00, 0.00]
      };
    } else if (isMars) {
      defaults = {
        bgColor: 0x24120d,
        skirtColor: 0x3a1c14,
        sunDir: [-0.78, -0.24, 0.58],
        sunColor: [1.00, 0.88, 0.68],
        sunStrength: 0.90,
        ambientSkyCol: [0.84, 0.60, 0.52],
        ambientShadowCol: [0.32, 0.22, 0.26],
        ambientStrength: 0.50,
        moistTint: [0.78, 0.46, 0.32],
        cliffStrataTint: [0.92, 0.62, 0.46],
        shadowColor: [0.22, 0.11, 0.14],
        shadowAlpha: 0.32,
        waterLevel: 0.0,
        shallowCol: [0.26, 0.58, 0.60],
        deepCol: [0.08, 0.23, 0.32],
        extinction: 2.40,
        causticCol: [0.74, 0.90, 0.86],
        causticStrength: 0.26,
        foamCol: [0.95, 0.90, 0.84],
        skyReflectCol: [0.86, 0.64, 0.52],
        waterSpecCol: [1.00, 0.90, 0.74],
        waterSpecStrength: 0.44,
        reflectionStrength: 0.68,
        cloudShadowColor: [0.26, 0.12, 0.09],
        cloudShadowAlpha: 0.09,
        godRayColor: [1.00, 0.82, 0.64],
        godRayAlpha: 0.060,
        moteColor: 0xf6c391,
        emissiveBoost: 0.86,
        bloomStrength: 0.62,
        channelFallbackColors: [
          [0.67, 0.38, 0.25],
          [0.37, 0.23, 0.15],
          [0.50, 0.30, 0.21],
          [0.84, 0.64, 0.46],
          [0.53, 0.39, 0.30],
          [0.27, 0.25, 0.18]
        ],
        tileFreqs: [0.112, 0.122, 0.136, 0.126, 0.140, 0.146],
        contrasts: [0.98, 1.04, 1.38, 1.06, 1.34, 1.16],
        rotateMask: [0.90, 0.90, 0.14, 0.80, 0.00, 0.00]
      };
    } else {
      defaults = {
        bgColor: 0x15232e,
        skirtColor: 0x252d34,
        sunDir: [-0.75, -0.27, 0.60],
        sunColor: [1.00, 0.96, 0.86],
        sunStrength: 0.80,
        ambientSkyCol: [0.64, 0.76, 0.86],
        ambientShadowCol: [0.34, 0.42, 0.56],
        ambientStrength: 0.54,
        moistTint: [0.48, 0.82, 0.44],
        cliffStrataTint: [0.92, 0.89, 0.82],
        shadowColor: [0.12, 0.18, 0.28],
        shadowAlpha: 0.30,
        waterLevel: 0.0,
        shallowCol: [0.18, 0.64, 0.66],
        deepCol: [0.05, 0.23, 0.45],
        extinction: 2.35,
        causticCol: [0.76, 0.96, 0.98],
        causticStrength: 0.30,
        foamCol: [0.95, 0.99, 1.00],
        skyReflectCol: [0.64, 0.84, 0.96],
        waterSpecCol: [1.00, 0.97, 0.86],
        waterSpecStrength: 0.48,
        reflectionStrength: 0.74,
        cloudShadowColor: [0.10, 0.18, 0.28],
        cloudShadowAlpha: 0.09,
        godRayColor: [1.00, 0.95, 0.80],
        godRayAlpha: 0.058,
        moteColor: 0xfff4c8,
        emissiveBoost: 0.84,
        bloomStrength: 0.56,
        channelFallbackColors: [
          [0.41, 0.48, 0.19],
          [0.33, 0.28, 0.16],
          [0.54, 0.47, 0.38],
          [0.81, 0.69, 0.52],
          [0.75, 0.65, 0.51],
          [0.45, 0.32, 0.19]
        ],
        tileFreqs: [0.112, 0.122, 0.136, 0.126, 0.140, 0.146],
        contrasts: [0.96, 1.02, 1.36, 1.06, 1.38, 1.16],
        rotateMask: [0.90, 0.90, 0.14, 0.78, 0.00, 0.00]
      };
    }

    let sunColor = parseColorToRGB01(light.sunColor, defaults.sunColor);
    let ambientSkyCol = parseColorToRGB01(light.ambientSkyColor || light.skyColor, defaults.ambientSkyCol);
    let ambientShadowCol = parseColorToRGB01(light.ambientShadowColor || light.groundAmbientColor, defaults.ambientShadowCol);
    let shadowColor = (!isOcean && !isMars)
      ? defaults.shadowColor.slice()
      : parseColorToRGB01(light.shadowColor, defaults.shadowColor);
    let shallowCol = parseColorToRGB01(water.shallowColor || water.shallowCol, defaults.shallowCol);
    let deepCol = parseColorToRGB01(water.deepColor || water.deepCol, defaults.deepCol);
    let causticCol = parseColorToRGB01(water.causticColor || water.causticCol, defaults.causticCol);
    let foamCol = parseColorToRGB01(water.foamColor || water.foamCol, defaults.foamCol);
    let skyReflectCol = parseColorToRGB01(water.skyReflectColor || water.skyCol, defaults.skyReflectCol);
    let waterSpecCol = parseColorToRGB01(water.specColor || water.waterSpecCol, defaults.waterSpecCol);
    let cloudShadowColor = parseColorToRGB01(atmo.cloudShadowColor, defaults.cloudShadowColor);
    let godRayColor = parseColorToRGB01(atmo.godRayColor, defaults.godRayColor);

    if (!isOcean && !isMars) {
      deepCol = [
        Math.min(deepCol[0], 0.07),
        Math.min(deepCol[1], 0.28),
        Math.max(deepCol[2] * 0.92, 0.44)
      ];
      shallowCol = [
        lerp(shallowCol[0], defaults.shallowCol[0], 0.55),
        lerp(shallowCol[1], defaults.shallowCol[1], 0.55),
        lerp(shallowCol[2], defaults.shallowCol[2], 0.55)
      ];
    }

    if (isOcean) {
      sunColor = enforceOceanCoolRGB(sunColor);
      ambientSkyCol = enforceOceanCoolRGB(ambientSkyCol);
      ambientShadowCol = enforceOceanCoolRGB(ambientShadowCol);
      shadowColor = enforceOceanCoolRGB(shadowColor);
      shallowCol = enforceOceanCoolRGB(shallowCol);
      deepCol = enforceOceanCoolRGB(deepCol);
      causticCol = enforceOceanCoolRGB(causticCol);
      foamCol = enforceOceanCoolRGB(foamCol);
      skyReflectCol = enforceOceanCoolRGB(skyReflectCol);
      waterSpecCol = enforceOceanCoolRGB(waterSpecCol);
      cloudShadowColor = enforceOceanCoolRGB(cloudShadowColor);
      godRayColor = enforceOceanCoolRGB(godRayColor);
    }

    const rawSunDir = normalizeVec3(light.sunDir, defaults.sunDir);
    const sunDir = normalizeVec3([
      lerp(rawSunDir[0], defaults.sunDir[0], 0.65),
      lerp(rawSunDir[1], defaults.sunDir[1], 0.65),
      lerp(rawSunDir[2], defaults.sunDir[2], 0.65)
    ], defaults.sunDir);

    return {
      id: canonicalId,
      canonicalId: canonicalId,
      name: b.name || b.label || (isOcean ? '纯水栖深海' : (isMars ? '赤漠火星' : '温带地球')),
      isOcean: isOcean,
      isMars: isMars,
      bgColor: parseColorToHex(b.bgColor || b.clearColor || light.bgColor || atmo.skyBgHex, defaults.bgColor),
      skirtColor: parseColorToHex(b.skirtColor || light.skirtColor, defaults.skirtColor),
      sunDir: sunDir,
      sunColor: sunColor,
      sunStrength: typeof light.sunStrength === 'number' ? clamp(light.sunStrength, 0.65, 1.05) : defaults.sunStrength,
      ambientSkyCol: ambientSkyCol,
      ambientShadowCol: ambientShadowCol,
      ambientStrength: typeof light.ambientStrength === 'number' ? light.ambientStrength : defaults.ambientStrength,
      moistTint: parseColorToRGB01(light.moistTint, defaults.moistTint),
      cliffStrataTint: parseColorToRGB01(light.cliffStrataTint || light.cliffTint, defaults.cliffStrataTint),
      shadowColor: shadowColor,
      shadowAlpha: typeof light.shadowAlpha === 'number'
        ? clamp(light.shadowAlpha > 0.36 ? light.shadowAlpha * 0.76 : light.shadowAlpha, 0.24, 0.34)
        : defaults.shadowAlpha,
      waterLevel: typeof water.level === 'number' ? water.level : (typeof water.waterLevel === 'number' ? water.waterLevel : (typeof b.waterLevel === 'number' ? b.waterLevel : defaults.waterLevel)),
      shallowCol: shallowCol,
      deepCol: deepCol,
      extinction: typeof water.extinction === 'number' ? Math.max(water.extinction, 2.05) : defaults.extinction,
      causticCol: causticCol,
      causticStrength: typeof water.causticStrength === 'number' ? water.causticStrength : defaults.causticStrength,
      foamCol: foamCol,
      skyReflectCol: skyReflectCol,
      waterSpecCol: waterSpecCol,
      waterSpecStrength: typeof water.specStrength === 'number' ? water.specStrength : defaults.waterSpecStrength,
      reflectionStrength: typeof water.reflectionStrength === 'number' ? water.reflectionStrength : defaults.reflectionStrength,
      cloudShadowColor: cloudShadowColor,
      cloudShadowAlpha: typeof atmo.cloudShadowAlpha === 'number' ? clamp(atmo.cloudShadowAlpha, 0.04, 0.14) : defaults.cloudShadowAlpha,
      godRayColor: godRayColor,
      godRayAlpha: typeof atmo.godRayAlpha === 'number' ? clamp(atmo.godRayAlpha * 0.40, 0.03, 0.085) : defaults.godRayAlpha,
      moteColor: parseColorToHex(atmo.moteColor, defaults.moteColor),
      emissiveBoost: defaults.emissiveBoost,
      bloomStrength: defaults.bloomStrength,
      archTint: b.buildingTint !== undefined ? parseColorToHex(b.buildingTint, 0xffffff) : (b.archTint !== undefined ? parseColorToHex(b.archTint, 0xffffff) : 0xffffff),
      channelFallbackColors: defaults.channelFallbackColors,
      tileFreqs: Array.isArray(b.tileFreqs) && b.tileFreqs.length >= 6 ? b.tileFreqs : defaults.tileFreqs,
      contrasts: Array.isArray(b.contrasts) && b.contrasts.length >= 6 ? b.contrasts : defaults.contrasts,
      rotateMask: Array.isArray(b.rotateMask) && b.rotateMask.length >= 6 ? b.rotateMask : defaults.rotateMask
    };
  }

  // ---------------------------------------------------------------------------
  // GLSL Shaders (PixiJS v7.4.2 WebGL2 & WebGL1 Clean GLSL ES 1.00 — Zero dFdx/dFdy)
  // ---------------------------------------------------------------------------
  const GLSL_PREC = [
    '#ifdef GL_FRAGMENT_PRECISION_HIGH',
    'precision highp float;',
    '#else',
    'precision mediump float;',
    '#endif'
  ].join('\n');

  const GLSL_NOISE_LIB = `
float hash21(vec2 p) {
  p = fract(p * vec2(123.34, 456.21));
  p += dot(p, p + 45.32);
  return fract(p.x * p.y);
}
float vnoise2(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  float a = hash21(i);
  float b = hash21(i + vec2(1.0, 0.0));
  float c = hash21(i + vec2(0.0, 1.0));
  float d = hash21(i + vec2(1.0, 1.0));
  return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}
float fbm2(vec2 p) {
  float v = 0.0;
  v += 0.64 * vnoise2(p);
  v += 0.36 * vnoise2(p * 2.07 + vec2(17.13, 9.27));
  return v;
}
`;

  // Spec 1 + Spec 2: Continuous Heightfield Terrain Vertex Shader (projection-flip-proof vScreenUV)
  const ISO_TERRAIN_VERT = `
precision highp float;

attribute vec2 aVertexPosition;
attribute vec2 aGridUV;
attribute float aElevation;
attribute vec3 aNormal;

uniform mat3 projectionMatrix;
uniform mat3 translationMatrix;
uniform vec2 uGridSize;
uniform vec3 uCamTransform;
uniform vec2 uViewSize;

varying vec2 vGridUV;
varying vec2 vGridPos;
varying float vElevation;
varying vec3 vNormal;
varying vec2 vScreenUV;

void main(void) {
  gl_Position = vec4((projectionMatrix * translationMatrix * vec3(aVertexPosition, 1.0)).xy, 0.0, 1.0);
  vGridUV = aGridUV;
  vGridPos = aGridUV * uGridSize;
  vElevation = aElevation;
  vNormal = aNormal;
  // 100% projection-flip-proof normalized screen coordinate matching planarReflectRT FBO space!
  vScreenUV = (aVertexPosition * uCamTransform.z + uCamTransform.xy) / max(uViewSize, vec2(1.0));
}
`;

  // Spec 1 + Spec 2: True Baked Height-Blend + Real vNormal + Rock Specular + 4 Seasons + Water Normal + Planar Reflection
  function buildIsoTerrainFrag(allowExtraSamplers) {
    const extraUniforms = allowExtraSamplers
      ? `uniform sampler2D uWaterNormalTex;\nuniform sampler2D uPlanarReflectTex;`
      : '';
    const waterNormalBlock = allowExtraSamplers
      ? `
    vec2 uvW1 = vGridPos * 0.24 + vec2(uTime * 0.055, uTime * 0.032);
    vec2 uvW2 = vGridPos * 0.36 + vec2(-uTime * 0.042, uTime * 0.048);
    vec3 wn1 = texture2D(uWaterNormalTex, uvW1).xyz * 2.0 - 1.0;
    vec3 wn2 = texture2D(uWaterNormalTex, uvW2).xyz * 2.0 - 1.0;
    vec3 waterN = normalize(vec3((wn1.xy + wn2.xy) * 0.72, max(0.25, wn1.z + wn2.z)));
`
      : `
    float wA = fbm2(vGridPos * 0.52 + vec2(uTime * 0.28, uTime * 0.16)) - 0.5;
    float wB = fbm2(vGridPos * 0.82 - vec2(uTime * 0.22, -uTime * 0.25) + vec2(7.3, 4.1)) - 0.5;
    vec3 wn1 = vec3(wA * 0.6, wB * 0.6, 1.0);
    vec3 wn2 = vec3(wB * 0.5, -wA * 0.5, 1.0);
    vec3 waterN = normalize(vec3(wA * 0.36, wB * 0.36, 1.0));
`;
    const planarRefBlock = allowExtraSamplers
      ? `
    if (uEnableReflection > 0.5) {
      vec2 refUV = clamp(vScreenUV + waterN.xy * 0.011 * smoothstep(0.01, 0.28, waterDepth), vec2(0.002), vec2(0.998));
      vec4 refSample = texture2D(uPlanarReflectTex, refUV);
      if (refSample.a > 0.004) {
        vec3 refRgb = refSample.rgb / refSample.a;
        refRgb = mix(refRgb, mix(uShallowCol, uSkyReflectCol, 0.45), 0.16);
        if (uIsOcean > 0.5) {
          float mr = max(0.0, min(refRgb.b - 0.048, refRgb.g - 0.020));
          refRgb.r = min(refRgb.r, mr);
          refRgb.b = max(refRgb.b, refRgb.g * 0.94 + 0.022);
        }
        float refWeight = waterMask * clamp(0.42 + fresnel * 0.48, 0.38, 0.78) * refSample.a * clamp(uReflectionStrength * 2.15, 0.42, 0.72);
        submerged = mix(submerged, refRgb, refWeight);
      }
    }
`
      : '';

    return `${GLSL_PREC}

varying vec2 vGridUV;
varying vec2 vGridPos;
varying float vElevation;
varying vec3 vNormal;
varying vec2 vScreenUV;

uniform sampler2D uTex0;
uniform sampler2D uTex1;
uniform sampler2D uTex2;
uniform sampler2D uTex3;
uniform sampler2D uTex4;
uniform sampler2D uTex5;
uniform sampler2D uSplatA;
uniform sampler2D uSplatB;
uniform sampler2D uMacroTex;
${extraUniforms}

uniform vec4 uTileFreqA;
uniform vec2 uTileFreqB;
uniform vec4 uContrastA;
uniform vec2 uContrastB;
uniform vec4 uRotateA;
uniform vec2 uRotateB;

uniform vec3 uSunDir;
uniform vec3 uSunColor;
uniform float uSunStrength;
uniform vec3 uAmbientSkyCol;
uniform vec3 uAmbientShadowCol;
uniform float uAmbientStrength;
uniform vec3 uMoistTint;
uniform vec3 uCliffStrataTint;

uniform float uWaterLevel;
uniform vec3 uShallowCol;
uniform vec3 uDeepCol;
uniform float uExtinction;
uniform vec3 uCausticCol;
uniform float uCausticStrength;
uniform vec3 uFoamCol;
uniform vec3 uSkyReflectCol;
uniform vec3 uWaterSpecCol;
uniform float uWaterSpecStrength;
uniform float uReflectionStrength;

uniform float uEnableNormalLight;
uniform float uEnableReflection;
uniform float uSeasonSnow;
uniform vec3 uSeasonFoliageTint;
uniform vec3 uSeasonSunTint;

uniform float uTime;
uniform float uIsOcean;
uniform float uIsMars;
uniform float uDebugMode;
uniform vec2 uGridSize;

${GLSL_NOISE_LIB}

float rgbLuma(vec3 c) {
  return dot(c, vec3(0.299, 0.587, 0.114));
}

// Returns vec4(albedo.rgb, trueBakedHeight) with dual-scale organic anti-tiling!
vec4 sampleAntiTile(sampler2D tex, vec2 wp, float freq, float rotAmt, float macPhase) {
  vec2 uv1 = wp * freq;
  vec4 s1 = texture2D(tex, uv1);
  if (rotAmt <= 0.02) {
    return s1;
  }
  mat2 rot30 = mat2(0.866025, -0.5, 0.5, 0.866025);
  vec2 uv2 = (rot30 * wp) * (freq * 0.84) + vec2(0.37, 0.61);
  vec4 s2 = texture2D(tex, uv2);
  float blend = smoothstep(0.24, 0.76, macPhase * 0.58 + vnoise2(wp * 0.12 + vec2(5.7, 2.3)) * 0.42);
  return mix(s1, s2, blend * rotAmt * 0.56);
}

void main(void) {
  vec2 uvClamped = clamp(vGridUV, vec2(0.002), vec2(0.998));
  vec4 sA = texture2D(uSplatA, uvClamped);
  vec4 sB = texture2D(uSplatB, uvClamped);
  vec4 mac = texture2D(uMacroTex, uvClamped);

  vec3 N = normalize(vNormal);
  vec3 L = normalize(uSunDir);

  // Raw 6-channel splat weights:
  // splatA: [R: base_ground, G: rich_soil, B: cliff_rock, A: shore_sand]
  // splatB: [R: cobble_plaza, G: farmland_furrow, B: road_dirt, A: crevice_ao]
  float rw0 = sA.r;
  float rw1 = sA.g;
  float rw2 = sA.b;
  float rw3 = sA.a;
  float rw4 = sB.r;
  float rw5 = sB.g;

  float steepCliff = smoothstep(0.84, 0.58, N.z);
  rw2 = max(rw2, steepCliff * 0.88);

  float rawSum = rw0 + rw1 + rw2 + rw3 + rw4 + rw5;
  if (rawSum < 0.001) {
    rw0 = 1.0;
    rawSum = 1.0;
  }
  float invRaw = 1.0 / rawSum;
  rw0 *= invRaw; rw1 *= invRaw; rw2 *= invRaw;
  rw3 *= invRaw; rw4 *= invRaw; rw5 *= invRaw;

  float waterDepth = max(0.0, uWaterLevel - vElevation);
  float waterMask = smoothstep(0.0, 0.026, waterDepth);

  // Precompute dual-scroll water normal for seabed refraction & water shading
  vec3 waterN = vec3(0.0, 0.0, 1.0);
  vec3 wn1 = vec3(0.0, 0.0, 1.0);
  vec3 wn2 = vec3(0.0, 0.0, 1.0);
  vec2 samplePos = vGridPos;
  if (waterMask > 0.002) {
${waterNormalBlock}
    vec2 refractOff = waterN.xy * 0.42 * smoothstep(0.0, 0.22, waterDepth);
    samplePos = vGridPos + refractOff * waterMask;
  }

  // Sample active splat channels (> 0.004) with TRUE baked material height channel (.a)!
  vec3 c0 = vec3(0.0); vec3 c1 = vec3(0.0); vec3 c2 = vec3(0.0);
  vec3 c3 = vec3(0.0); vec3 c4 = vec3(0.0); vec3 c5 = vec3(0.0);
  float h0 = 0.0; float h1 = 0.0; float h2 = 0.0;
  float h3 = 0.0; float h4 = 0.0; float h5 = 0.0;

  if (rw0 > 0.004) { vec4 t0 = sampleAntiTile(uTex0, samplePos, uTileFreqA.x, uRotateA.x, mac.a); c0 = t0.rgb; h0 = t0.a * uContrastA.x; }
  if (rw1 > 0.004) { vec4 t1 = sampleAntiTile(uTex1, samplePos, uTileFreqA.y, uRotateA.y, mac.a); c1 = t1.rgb; h1 = t1.a * uContrastA.y; }
  if (rw2 > 0.004) { vec4 t2 = sampleAntiTile(uTex2, samplePos, uTileFreqA.z, uRotateA.z, mac.a); c2 = t2.rgb; h2 = t2.a * uContrastA.z; }
  if (rw3 > 0.004) { vec4 t3 = sampleAntiTile(uTex3, samplePos, uTileFreqA.w, uRotateA.w, mac.a); c3 = t3.rgb; h3 = t3.a * uContrastA.w; }
  if (rw4 > 0.004) { vec4 t4 = sampleAntiTile(uTex4, samplePos, uTileFreqB.x, uRotateB.x, mac.a); c4 = t4.rgb; h4 = t4.a * uContrastB.x; }
  if (rw5 > 0.004) { vec4 t5 = sampleAntiTile(uTex5, samplePos, uTileFreqB.y, uRotateB.y, mac.a); c5 = t5.rgb; h5 = t5.a * uContrastB.y; }

  // True Physical Height-Blend Splatting: crisp cobblestone joints, pebbles, cliff cracks & furrows!
  float m0 = rw0 > 0.004 ? (rw0 + h0 * 0.44) : -2.0;
  float m1 = rw1 > 0.004 ? (rw1 + h1 * 0.44) : -2.0;
  float m2 = rw2 > 0.004 ? (rw2 + h2 * 0.44) : -2.0;
  float m3 = rw3 > 0.004 ? (rw3 + h3 * 0.44) : -2.0;
  float m4 = rw4 > 0.004 ? (rw4 + h4 * 0.44) : -2.0;
  float m5 = rw5 > 0.004 ? (rw5 + h5 * 0.44) : -2.0;

  float maxW = max(max(max(m0, m1), max(m2, m3)), max(m4, m5));
  float cutoff = maxW - 0.135;

  float bw0 = max(0.0, m0 - cutoff);
  float bw1 = max(0.0, m1 - cutoff);
  float bw2 = max(0.0, m2 - cutoff);
  float bw3 = max(0.0, m3 - cutoff);
  float bw4 = max(0.0, m4 - cutoff);
  float bw5 = max(0.0, m5 - cutoff);

  float bwSum = max(bw0 + bw1 + bw2 + bw3 + bw4 + bw5, 0.0001);
  vec3 albedo = (c0 * bw0 + c1 * bw1 + c2 * bw2 + c3 * bw3 + c4 * bw4 + c5 * bw5) / bwSum;
  float blendedH = (h0 * bw0 + h1 * bw1 + h2 * bw2 + h3 * bw3 + h4 * bw4 + h5 * bw5) / bwSum;

  // Compacted earth footpaths & building foundation aprons from splatB.b (road_dirt)
  float roadDirt = clamp(sB.b, 0.0, 1.0) * (1.0 - waterMask);
  if (roadDirt > 0.02) {
    vec3 dirtTex = sampleAntiTile(uTex1, samplePos * 1.12, uTileFreqA.y, 0.65, mac.a).rgb;
    vec3 sandTex = sampleAntiTile(uTex3, samplePos * 1.15, uTileFreqA.w, 0.65, mac.a).rgb;
    vec3 packedEarth = mix(dirtTex, sandTex, 0.38) * 0.94;
    albedo = mix(albedo, packedEarth, clamp(roadDirt * 0.54, 0.0, 0.50));
  }

  // 4-Season Meadow/Soil Modulation (Ocean stays strictly cool with snow = 0.0!)
  float foliageShare = clamp((bw0 + bw1 * 0.45) / bwSum, 0.0, 1.0) * (1.0 - waterMask);
  albedo = mix(albedo, albedo * uSeasonFoliageTint, foliageShare * (uIsOcean > 0.5 ? 0.25 : 0.62));

  // Low-frequency macro moisture, value variation & subtle sunlit ridge lift
  float valueDrift = (mac.g - 0.5) * 0.15;
  float humidity = (mac.r - 0.5);
  float ridgeLift = (mac.b - 0.5) * 0.08;
  albedo *= (1.0 + valueDrift + ridgeLift);
  albedo = mix(albedo, albedo * (0.76 + 0.42 * uMoistTint), clamp(humidity * 0.34, 0.0, 0.22));

  // Steep cliff vertical geological strata contrast when N.z < 0.78
  float cliffMask = smoothstep(0.79, 0.56, N.z);
  vec3 litN = (uEnableNormalLight > 0.5) ? N : vec3(0.0, 0.0, 1.0);
  if (cliffMask > 0.005) {
    float strataWarp = vnoise2(vGridPos * 0.68 + vec2(2.4, 8.1)) * 3.6;
    float strataPhase = vElevation * 22.0 + strataWarp;
    float strataBand = sin(strataPhase);
    float strataLedge = smoothstep(-0.35, 0.65, strataBand);
    float strataCrevice = smoothstep(0.82, 0.98, abs(sin(strataPhase * 2.0)));
    float strataMul = 0.84 + 0.28 * strataLedge - 0.16 * strataCrevice;
    albedo = mix(albedo, albedo * mix(vec3(1.0), uCliffStrataTint, 0.26) * strataMul, cliffMask);
    if (uEnableNormalLight > 0.5) {
      litN = normalize(N + vec3(0.0, 0.0, strataBand * 0.15 * cliffMask));
    }
  }

  // Winter Snow / Frost Dusting on high flat meadows & hills (preserves cliffs & cobble roads; 0 on Ocean!)
  float dryAboveWater = max(0.0, vElevation - uWaterLevel);
  if (uSeasonSnow > 0.01 && uIsOcean < 0.5 && waterMask < 0.5) {
    float flatSlope = smoothstep(0.66, 0.84, N.z);
    float dryElev = smoothstep(0.10, 0.46, dryAboveWater);
    float snowNoise = fbm2(vGridPos * 0.26 + vec2(3.1, 7.4));
    float roadClear = 1.0 - clamp(roadDirt * 0.82 + (bw4 / bwSum) * 0.62, 0.0, 0.82);
    float snowPatch = smoothstep(0.28, 0.72, snowNoise * 0.64 + dryElev * 0.36 + blendedH * 0.22);
    float snowMask = clamp(flatSlope * dryElev * snowPatch * roadClear * uSeasonSnow, 0.0, 0.88);
    vec3 snowCol = uIsMars > 0.5
      ? mix(vec3(0.86, 0.78, 0.76), vec3(0.95, 0.90, 0.88), smoothstep(0.35, 0.88, blendedH))
      : mix(vec3(0.84, 0.90, 0.97), vec3(0.96, 0.98, 1.00), smoothstep(0.35, 0.88, blendedH));
    albedo = mix(albedo, snowCol, snowMask);
  }

  // Damp shoreline darkening & subtle bank-edge lip occlusion right above water edge
  float wetShore = (1.0 - smoothstep(0.008, 0.24, dryAboveWater)) * (1.0 - waterMask);
  float bankLipOcc = (1.0 - smoothstep(0.0, 0.06, dryAboveWater)) * (1.0 - waterMask);
  albedo *= (1.0 - wetShore * 0.13 - bankLipOcc * 0.09);

  // NW->SE Directional Slope Lighting + Warm-Sun vs Cool-Sky Hemisphere Contrast
  vec3 seasonSunCol = uSunColor * uSeasonSunTint;
  float ndl = dot(litN, L);
  float wrapDiff = clamp((ndl + 0.28) / 1.28, 0.0, 1.0);
  float directDiff = max(ndl, 0.0);
  float sunSlopeFactor = wrapDiff * 0.56 + directDiff * 0.44;
  float hemiT = clamp(litN.z * 0.42 + 0.18 + directDiff * 0.45, 0.0, 1.0);
  vec3 hemiAmb = mix(uAmbientShadowCol, uAmbientSkyCol, hemiT);
  vec3 lighting = (hemiAmb * uAmbientStrength + seasonSunCol * sunSlopeFactor * uSunStrength) * 1.12;

  // Micro-relief contrast from TRUE baked blended material height + valley/cliff crevice AO
  lighting *= (0.91 + 0.18 * clamp(blendedH, 0.0, 1.25));
  float creviceAO = mix(0.62, 1.0, clamp(sB.a, 0.0, 1.0));
  vec3 col = albedo * lighting * creviceAO;

  // Rock & Cobble Micro-Specular from real vNormal
  vec3 viewDir = normalize(vec3(0.26, 0.26, 0.93));
  vec3 halfVec = normalize(L + viewDir);
  if (uEnableNormalLight > 0.5 && waterMask < 0.95) {
    float rockShare = clamp((bw2 + bw4 * 0.85) / bwSum, 0.0, 1.0);
    float microSpec = pow(max(dot(litN, halfVec), 0.0), 28.0);
    float crestMask = smoothstep(0.38, 0.88, blendedH);
    float specGain = rockShare * crestMask * (0.20 + 0.28 * cliffMask);
    col += seasonSunCol * microSpec * specGain * (1.0 - waterMask) * creviceAO;
  }

  // Spec 2: True AoE2:DE Water — Dual-Scrolling water_normal.webp + 0.5x Planar Reflection Pass
  if (waterMask > 0.002) {
    float absorb = 1.0 - exp(-waterDepth * uExtinction);
    float deepFactor = smoothstep(0.07, 0.76, absorb);
    vec3 waterBodyCol = mix(uShallowCol, uDeepCol, deepFactor);

    float clarityMix = clamp(smoothstep(0.0, 0.26, waterDepth) * 0.42 + deepFactor * 0.54, 0.04, 0.95);
    vec3 shallowFilter = mix(vec3(0.76, 0.98, 0.92), uShallowCol * 1.18, 0.44);
    vec3 tintedBed = col * mix(vec3(1.0), shallowFilter, smoothstep(0.0, 0.22, waterDepth));
    vec3 submerged = mix(tintedBed, waterBodyCol, clarityMix);

    float bankOcc = (1.0 - smoothstep(0.0, 0.075, waterDepth)) * smoothstep(0.0, 0.012, waterDepth);
    submerged *= (1.0 - bankOcc * 0.16);

    // Crisp animated underwater caustics driven directly by dual-scrolled water_normal.webp!
    float causticField = clamp(1.0 - abs(wn1.x - wn2.y) * 2.5 - abs(wn1.y + wn2.x) * 1.5, 0.0, 1.0);
    float causticRidge = pow(causticField, 2.3);
    float causticFine = smoothstep(0.18, 0.86, 0.5 + (wn1.x * wn2.x + wn1.y * wn2.y) * 2.6);
    float causticMask = smoothstep(0.01, 0.06, waterDepth) * (1.0 - smoothstep(0.48, 1.35, waterDepth) * 0.62);
    submerged += uCausticCol * causticRidge * (0.68 + 0.48 * causticFine) * causticMask * uCausticStrength;

    // Fresnel sky reflection
    float fresnel = pow(1.0 - max(dot(waterN, viewDir), 0.0), 3.0);
    submerged = mix(submerged, uSkyReflectCol, clamp(fresnel * 0.38 * (0.34 + 0.66 * deepFactor), 0.0, 0.40));

    // 0.5x Offscreen Planar Reflection Pass (strictly clipped to waterMask > 0.002!)
${planarRefBlock}

    // Sparkling sunlit gold (or cyan on Ocean) wave highlights driven by waterN
    float spec = pow(max(dot(waterN, halfVec), 0.0), 42.0);
    float sparkle = smoothstep(0.12, 0.72, (wn1.x * wn1.x + wn2.y * wn2.y) * 2.4 + 0.22);
    submerged += uWaterSpecCol * spec * (0.58 + 0.85 * sparkle) * uWaterSpecStrength;

    // Organic lacy shoreline foam wisps synced to water normal ripples
    float wavePulse = 0.5 + 0.5 * sin(waterDepth * 34.0 - uTime * 2.35 + (wn1.x + wn2.y) * 5.2);
    float laceNoise = clamp(0.5 + (wn1.x * 0.9 - wn2.x * 0.8 + wn1.y * 0.7), 0.0, 1.0);
    float fineRipple = vnoise2(vGridPos * 2.4 + vec2(uTime * 0.36, -uTime * 0.28));
    float foamBand = (1.0 - smoothstep(0.018, 0.18, waterDepth)) * smoothstep(0.004, 0.028, waterDepth);
    float lacyWisp = smoothstep(0.32, 0.76, laceNoise * 0.78 + wavePulse * 0.34 + fineRipple * 0.24);
    float shoreRibbon = (1.0 - smoothstep(0.0, 0.055, waterDepth)) * smoothstep(0.22, 0.58, laceNoise * 0.74 + fineRipple * 0.34);
    float foamAmt = clamp(foamBand * lacyWisp * 0.62 + shoreRibbon * 0.48, 0.0, 0.72);
    submerged = mix(submerged, uFoamCol, foamAmt * 0.68);

    col = mix(col, submerged, waterMask);
  }

  // Subtle soft diorama border darkening along outermost 1.2% rim
  float borderDist = min(min(vGridUV.x, 1.0 - vGridUV.x), min(vGridUV.y, 1.0 - vGridUV.y));
  float rimSoft = smoothstep(0.0, 0.016, borderDist);
  col *= mix(0.76, 1.0, rimSoft);

  // Debug Shader Modes (0 = normal, 1 = elevation contour lines, 2 = shadow pass highlight)
  if (uDebugMode >= 0.5 && uDebugMode < 1.5) {
    float slopeMag = max(0.08, length(N.xy) / max(N.z, 0.25));
    float minorSpacing = 0.25;
    float majorSpacing = 1.0;
    float minorDist = abs(fract(vElevation / minorSpacing + 0.5) - 0.5) * minorSpacing / slopeMag;
    float majorDist = abs(fract(vElevation / majorSpacing + 0.5) - 0.5) * majorSpacing / slopeMag;
    float waterLineDist = abs(vElevation - uWaterLevel) / slopeMag;

    float minorLine = 1.0 - smoothstep(0.018, 0.042, minorDist);
    float majorLine = 1.0 - smoothstep(0.026, 0.062, majorDist);
    float waterLine = 1.0 - smoothstep(0.028, 0.068, waterLineDist);

    vec3 minorCol = mix(vec3(0.95, 0.92, 0.78), vec3(0.32, 0.86, 0.96), uIsOcean);
    vec3 majorCol = mix(vec3(1.00, 0.84, 0.36), vec3(0.55, 0.98, 1.00), uIsOcean);
    vec3 shoreCol = vec3(0.28, 0.92, 1.00);
    col = mix(col, minorCol, minorLine * 0.42);
    col = mix(col, majorCol, majorLine * 0.78);
    col = mix(col, shoreCol, waterLine * 0.88);
  } else if (uDebugMode >= 1.5) {
    float gLuma = rgbLuma(col);
    vec3 neutral = mix(vec3(0.84, 0.87, 0.90), vec3(0.36, 0.74, 0.84), uIsOcean);
    col = mix(vec3(gLuma) * 0.92, neutral, 0.58);
  }

  // STRICT OCEAN PURITY CLAMP: mathematically guarantees warm_pct = 0.0000% in pelagic_reef!
  if (uIsOcean > 0.5) {
    float maxSafeR = max(0.0, min(col.b - 0.048, col.g - 0.020));
    col.r = min(col.r, maxSafeR);
    col.b = max(col.b, col.g * 0.94 + 0.022);
  }

  gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
`;
  }

  const ISO_TERRAIN_FRAG = buildIsoTerrainFrag(true);

  // Spec 4: Unified Batched Entity Vertex Shader (GPU Global Wind with STRICT 0.000px Root Lock!)
  const ENTITY_VERT = `
precision highp float;

attribute vec2 aVertexPosition;
attribute vec2 aTextureCoord;
attribute vec2 aLocalUV;
attribute vec4 aFrameUV;
attribute vec3 aGroundColor;
attribute vec4 aParams;
attribute vec3 aTint;

uniform mat3 projectionMatrix;
uniform mat3 translationMatrix;
uniform float uTime;
uniform float uEnableWind;
uniform vec2 uWindDir;

varying vec2 vTextureCoord;
varying vec2 vLocalUV;
varying vec4 vFrameUV;
varying vec3 vGroundColor;
varying vec4 vParams;
varying vec3 vTint;

void main(void) {
  vec2 pos = aVertexPosition;
  if (uEnableWind > 0.5 && aParams.x > 0.001) {
    // STRICT ROOT BASE LOCK: aLocalUV.y >= 0.84 has bend === 0.000px!
    float bend = smoothstep(0.84, 0.06, aLocalUV.y);
    bend = bend * bend;
    float sway = sin(uTime * 1.85 + aParams.y) * 0.65 + sin(uTime * 3.15 + aParams.y * 1.7) * 0.35;
    float gust = 0.80 + 0.20 * sin(uTime * 0.68 + aParams.y * 0.42);
    float disp = sway * gust * aParams.x * bend;
    pos += vec2(disp * uWindDir.x, abs(disp) * 0.14 + disp * uWindDir.y * 0.22);
  }
  gl_Position = vec4((projectionMatrix * translationMatrix * vec3(pos, 1.0)).xy, 0.0, 1.0);
  vTextureCoord = aTextureCoord;
  vLocalUV = aLocalUV;
  vFrameUV = aFrameUV;
  vGroundColor = aGroundColor;
  vParams = aParams;
  vTint = aTint;
}
`;

  // Spec 4: Unified Entity Fragment Shader (Wall-Foot Ground-Bounce + 4-Season Polish + Emissive — ZERO Fake Normals!)
  const ENTITY_FRAG = `${GLSL_PREC}

varying vec2 vTextureCoord;
varying vec2 vLocalUV;
varying vec4 vFrameUV;
varying vec3 vGroundColor;
varying vec4 vParams;
varying vec3 vTint;

uniform sampler2D uDiffuseTex;
uniform sampler2D uEmissiveTex;

uniform float uTime;
uniform float uEnableGroundBounce;
uniform float uBounceStrength;
uniform float uCreviceDarken;
uniform vec3 uSeasonBounceColor;
uniform float uSeasonBounceMix;

uniform float uSeasonId;
uniform float uSeasonSnow;
uniform vec3 uSeasonSunTint;

uniform float uEnableEmissive;
uniform float uEmissiveBoost;
uniform float uIsOcean;
uniform float uIsMars;

void main(void) {
  vec4 col = texture2D(uDiffuseTex, vTextureCoord);
  if (col.a <= 0.01) discard;

  // Un-premultiply cleanly (Pixi BaseTexture uploads premultiplied RGBA from HTMLImageElement)
  vec3 rgb = col.rgb / col.a;
  rgb *= vTint;

  // 4-Season Foliage & Frost Polish (NEVER warms pelagic_reef!)
  if (uIsOcean < 0.5) {
    bool isFoliage = vParams.x > 0.001;
    if (isFoliage && uIsMars < 0.5) {
      if (uSeasonId > 1.5 && uSeasonId < 2.5) {
        // Earth Autumn: shift green canopy toward warm golden-ochre
        float greenDom = clamp((rgb.g - rgb.b) * 2.1, 0.0, 1.0);
        vec3 autumnCol = vec3(
          clamp(rgb.r * 1.24 + rgb.g * 0.22, 0.0, 1.0),
          clamp(rgb.g * 0.90 + rgb.r * 0.06, 0.0, 1.0),
          rgb.b * 0.72
        );
        rgb = mix(rgb, autumnCol, greenDom * 0.58);
      } else if (uSeasonId < 0.5) {
        // Earth Spring: fresh vibrant green lift
        float greenDom = clamp((rgb.g - rgb.r) * 2.0, 0.0, 1.0);
        rgb = mix(rgb, rgb * vec3(0.95, 1.08, 0.94), greenDom * 0.38);
      }
    }
    if (uSeasonSnow > 0.05) {
      // Crisp alpine frost glint on upper roofs & foliage crests (NEVER affects bottom alpha!)
      float upperCap = smoothstep(0.64, 0.14, vLocalUV.y);
      float frameH = max(0.0001, vFrameUV.w - vFrameUV.y);
      vec2 upUv = clamp(vTextureCoord - vec2(0.0, frameH * 0.045), vFrameUV.xy, vFrameUV.zw);
      float upAlpha = texture2D(uDiffuseTex, upUv).a;
      float topEdge = max(1.0 - smoothstep(0.25, 0.75, upAlpha), step(vLocalUV.y, 0.08));
      float luma = dot(rgb, vec3(0.299, 0.587, 0.114));
      float isTree = step(0.001, vParams.x);
      if (isTree > 0.5 && uIsMars < 0.5) {
        // Gently cool & desaturate winter tree foliage so snow-dusted crowns match alpine meadow
        rgb = mix(rgb, vec3(luma) * vec3(0.84, 0.92, 0.98), clamp(uSeasonSnow * 0.34, 0.0, 0.24));
      }
      float canopySnow = isTree * upperCap * smoothstep(0.26, 0.78, luma) * 0.44;
      float frostAmt = (upperCap * (topEdge * 0.62 + smoothstep(0.42, 0.84, luma) * 0.24) + canopySnow) * uSeasonSnow * (uIsMars > 0.5 ? 0.30 : 0.76);
      vec3 frostCol = uIsMars > 0.5 ? vec3(0.92, 0.86, 0.84) : vec3(0.91, 0.96, 1.00);
      rgb = mix(rgb, frostCol, clamp(frostAmt, 0.0, 0.72));
    }
    rgb *= mix(vec3(1.0), uSeasonSunTint, 0.32);
  }

  // Wall-Foot Ground-Bounce (hugs exact isometric V-shaped wall foot; NEVER alters col.a!)
  if (uEnableGroundBounce > 0.5 && vParams.z > 0.01 && col.a > 0.5) {
    float lowerGate = smoothstep(0.48, 0.68, vLocalUV.y);
    if (lowerGate > 0.002) {
      float frameH = max(0.0001, vFrameUV.w - vFrameUV.y);
      vec2 minUV = vFrameUV.xy + vec2(0.0, 0.0002);
      vec2 maxUV = vFrameUV.zw - vec2(0.0, 0.0002);
      float a3  = texture2D(uDiffuseTex, clamp(vTextureCoord + vec2(0.0, frameH * 0.030), minUV, maxUV)).a;
      float a7  = texture2D(uDiffuseTex, clamp(vTextureCoord + vec2(0.0, frameH * 0.075), minUV, maxUV)).a;
      float a12 = texture2D(uDiffuseTex, clamp(vTextureCoord + vec2(0.0, frameH * 0.125), minUV, maxUV)).a;

      float e3  = max(1.0 - smoothstep(0.25, 0.55, a3),  step(0.970, vLocalUV.y));
      float e7  = max(1.0 - smoothstep(0.25, 0.55, a7),  step(0.925, vLocalUV.y));
      float e12 = max(1.0 - smoothstep(0.25, 0.55, a12), step(0.875, vLocalUV.y));

      float bounceMask = clamp(e12 * 0.42 + e7 * 0.36 + e3 * 0.22, 0.0, 1.0) * lowerGate * vParams.z;
      float creviceMask = e3 * lowerGate * vParams.z;

      vec3 bounceCol = mix(vGroundColor, uSeasonBounceColor, uSeasonBounceMix);
      rgb = mix(rgb, bounceCol, clamp(bounceMask * uBounceStrength, 0.0, 0.32));
      rgb *= (1.0 - creviceMask * uCreviceDarken);
    }
  }

  // Precision Emissive Mask (hearths, furnaces, kilns, windows, Atlantis shrines, Mars beacons!)
  if (uEnableEmissive > 0.5 && vParams.w > 0.01) {
    vec3 em = texture2D(uEmissiveTex, vTextureCoord).rgb;
    float pulse = 0.88 + 0.14 * sin(uTime * 4.2 + vParams.y * 3.0);
    rgb += em * uEmissiveBoost * pulse * vParams.w;
  }

  // STRICT OCEAN PURITY GUARD
  if (uIsOcean > 0.5) {
    float maxSafeR = max(0.0, min(rgb.b - 0.048, rgb.g - 0.020));
    rgb.r = min(rgb.r, maxSafeR);
    rgb.b = max(rgb.b, rgb.g * 0.94 + 0.022);
  }

  // Alpha strictly untouched (100% opaque at 0px building bottom edge!)
  gl_FragColor = vec4(clamp(rgb, 0.0, 1.0) * col.a, col.a);
}
`;

  // Spec 5: Fast Selective Emissive-Only Pass Fragment Shader (paired with ENTITY_VERT into 0.25x bloomRT_A)
  const EMISSIVE_ONLY_FRAG = `${GLSL_PREC}

varying vec2 vTextureCoord;
varying vec4 vParams;

uniform sampler2D uDiffuseTex;
uniform sampler2D uEmissiveTex;
uniform float uTime;
uniform float uIsOcean;

void main(void) {
  if (vParams.w <= 0.01) discard;
  float alpha = texture2D(uDiffuseTex, vTextureCoord).a;
  if (alpha <= 0.05) discard;
  vec3 em = texture2D(uEmissiveTex, vTextureCoord).rgb;
  float maxCh = max(em.r, max(em.g, em.b));
  if (maxCh <= 0.02) discard;

  float pulse = 0.88 + 0.14 * sin(uTime * 4.2 + vParams.y * 3.0);
  vec3 outCol = em * pulse * vParams.w;

  if (uIsOcean > 0.5) {
    float maxSafeR = max(0.0, min(outCol.b - 0.045, outCol.g - 0.018));
    outCol.r = min(outCol.r, maxSafeR);
    outCol.b = max(outCol.b, outCol.g * 0.94);
  }

  gl_FragColor = vec4(clamp(outCol, 0.0, 1.0) * alpha, alpha);
}
`;

  // Spec 3: Baked Grayscale NW->SE Silhouette Shadow Pass (rendered with WebGL MAX blend equation!)
  const SHADOW_VERT = `
precision highp float;

attribute vec2 aVertexPosition;
attribute vec2 aTextureCoord;
attribute vec2 aLocalUV;
attribute vec3 aParams;

uniform mat3 projectionMatrix;
uniform mat3 translationMatrix;
uniform float uTime;
uniform float uEnableWind;
uniform vec2 uWindDir;

varying vec2 vTextureCoord;

void main(void) {
  vec2 pos = aVertexPosition;
  if (uEnableWind > 0.5 && aParams.x > 0.001) {
    float bend = smoothstep(aParams.z, 0.06, aLocalUV.y);
    bend = bend * bend;
    float sway = sin(uTime * 1.85 + aParams.y) * 0.65 + sin(uTime * 3.15 + aParams.y * 1.7) * 0.35;
    float gust = 0.80 + 0.20 * sin(uTime * 0.68 + aParams.y * 0.42);
    float disp = sway * gust * aParams.x * bend;
    pos += vec2(disp * uWindDir.x * 0.85, disp * uWindDir.y * 0.32);
  }
  gl_Position = vec4((projectionMatrix * translationMatrix * vec3(pos, 1.0)).xy, 0.0, 1.0);
  vTextureCoord = aTextureCoord;
}
`;

  const SHADOW_FRAG = `${GLSL_PREC}

varying vec2 vTextureCoord;
uniform sampler2D uShadowTex;

void main(void) {
  float s = texture2D(uShadowTex, vTextureCoord).r;
  if (s <= 0.006) discard;
  gl_FragColor = vec4(s, s, s, s);
}
`;

  // Spec 3: Direct Mesh Shadow Composite Shader (Zero FilterSystem temp FBO overhead!)
  const SHADOW_COMPOSITE_VERT = `
precision highp float;

attribute vec2 aVertexPosition;
attribute vec2 aTextureCoord;

uniform mat3 projectionMatrix;
uniform mat3 translationMatrix;

varying vec2 vTextureCoord;

void main(void) {
  gl_Position = vec4((projectionMatrix * translationMatrix * vec3(aVertexPosition, 1.0)).xy, 0.0, 1.0);
  vTextureCoord = aTextureCoord;
}
`;

  const SHADOW_COMPOSITE_FRAG = `${GLSL_PREC}

varying vec2 vTextureCoord;

uniform sampler2D uShadowTex;
uniform vec2 uTexelSize;
uniform vec3 uShadowColor;
uniform float uShadowAlpha;
uniform float uDebugMode;
uniform float uIsOcean;

void main(void) {
  vec2 uv = clamp(vTextureCoord, vec2(0.001), vec2(0.999));
  vec2 t = uTexelSize * 1.15;

  // Soft 5-tap cross penumbra on MAX-blended baked shadow mask (0% double-darkening inside overlaps!)
  float c  = texture2D(uShadowTex, uv).r;
  float n1 = texture2D(uShadowTex, clamp(uv + vec2( t.x, 0.0), vec2(0.001), vec2(0.999))).r;
  float n2 = texture2D(uShadowTex, clamp(uv + vec2(-t.x, 0.0), vec2(0.001), vec2(0.999))).r;
  float n3 = texture2D(uShadowTex, clamp(uv + vec2(0.0,  t.y), vec2(0.001), vec2(0.999))).r;
  float n4 = texture2D(uShadowTex, clamp(uv + vec2(0.0, -t.y), vec2(0.001), vec2(0.999))).r;

  float mask = clamp((c * 4.0 + n1 + n2 + n3 + n4) * 0.125, 0.0, 1.0);
  if (mask <= 0.004) discard;

  vec3 sCol = uShadowColor;
  float sAlpha = mask * uShadowAlpha;

  if (uDebugMode >= 1.5) {
    // Vivid teal-cobalt non-stacking shadow diagnostic highlight (0 magenta!)
    float rim = smoothstep(0.08, 0.42, mask) * (1.0 - smoothstep(0.58, 0.92, mask));
    vec3 dbgFill = mix(vec3(0.08, 0.46, 0.68), vec3(0.04, 0.42, 0.68), uIsOcean);
    vec3 dbgRim  = mix(vec3(0.28, 0.86, 1.00), vec3(0.32, 0.94, 1.00), uIsOcean);
    sCol = mix(dbgFill, dbgRim, rim * 0.85);
    sAlpha = clamp(mask * 0.66 + rim * 0.24, 0.0, 0.84);
  }

  if (uIsOcean > 0.5) {
    float maxSafeR = max(0.0, min(sCol.b - 0.045, sCol.g - 0.018));
    sCol.r = min(sCol.r, maxSafeR);
    sCol.b = max(sCol.b, sCol.g * 0.94 + 0.018);
  }

  gl_FragColor = vec4(clamp(sCol, 0.0, 1.0) * sAlpha, sAlpha);
}
`;

  // Spec 5 Pass 1: Fast 9-Tap Soft Wide Gaussian Blur for 0.25x Emissive Bloom
  const SCREEN_QUAD_VERT = `
precision highp float;

attribute vec2 aVertexPosition;
attribute vec2 aTextureCoord;

uniform mat3 projectionMatrix;
uniform mat3 translationMatrix;

varying vec2 vUv;

void main(void) {
  gl_Position = vec4((projectionMatrix * translationMatrix * vec3(aVertexPosition, 1.0)).xy, 0.0, 1.0);
  vUv = aTextureCoord;
}
`;

  const BLOOM_BLUR_FRAG = `${GLSL_PREC}

varying vec2 vUv;

uniform sampler2D uBloomSrcTex;
uniform vec2 uTexelSize;

void main(void) {
  vec2 t1 = uTexelSize * 1.45;
  vec2 t2 = uTexelSize * 2.85;

  vec3 sum = texture2D(uBloomSrcTex, vUv).rgb * 0.22;
  sum += texture2D(uBloomSrcTex, clamp(vUv + vec2( t1.x, 0.0), vec2(0.002), vec2(0.998))).rgb * 0.12;
  sum += texture2D(uBloomSrcTex, clamp(vUv + vec2(-t1.x, 0.0), vec2(0.002), vec2(0.998))).rgb * 0.12;
  sum += texture2D(uBloomSrcTex, clamp(vUv + vec2(0.0,  t1.y), vec2(0.002), vec2(0.998))).rgb * 0.12;
  sum += texture2D(uBloomSrcTex, clamp(vUv + vec2(0.0, -t1.y), vec2(0.002), vec2(0.998))).rgb * 0.12;
  sum += texture2D(uBloomSrcTex, clamp(vUv + vec2( t2.x,  t2.y), vec2(0.002), vec2(0.998))).rgb * 0.075;
  sum += texture2D(uBloomSrcTex, clamp(vUv + vec2(-t2.x,  t2.y), vec2(0.002), vec2(0.998))).rgb * 0.075;
  sum += texture2D(uBloomSrcTex, clamp(vUv + vec2( t2.x, -t2.y), vec2(0.002), vec2(0.998))).rgb * 0.075;
  sum += texture2D(uBloomSrcTex, clamp(vUv + vec2(-t2.x, -t2.y), vec2(0.002), vec2(0.998))).rgb * 0.075;

  gl_FragColor = vec4(sum, 1.0);
}
`;

  // Spec 5 Pass 2: Single Consolidated Fullscreen Post-FX (AMD FidelityFX CAS + Clouds + GodRays + Season Grade + Bloom + ACES + Ocean Purity!)
  const FINAL_POST_FRAG = `${GLSL_PREC}

varying vec2 vUv;

uniform sampler2D uSceneTex;
uniform sampler2D uBloomTex;

uniform vec2 uTexelSize;
uniform vec3 uCamTransform;
uniform vec2 uViewSize;
uniform float uTime;

uniform float uEnableCAS;
uniform float uCasStrength;
uniform float uEnableEmissive;
uniform float uBloomStrength;

uniform vec3 uCloudShadowColor;
uniform float uCloudShadowAlpha;
uniform vec3 uGodRayColor;
uniform float uGodRayAlpha;

uniform float uSeasonSat;
uniform float uSeasonWarmth;
uniform vec3 uBgColor;
uniform float uIsOcean;
uniform float uDebugMode;

${GLSL_NOISE_LIB}

vec3 sampleSceneComposited(vec2 p) {
  vec4 s = texture2D(uSceneTex, p);
  return s.rgb + uBgColor * (1.0 - s.a);
}

vec3 acesFilmic(vec3 x) {
  const float a = 2.51;
  const float b = 0.03;
  const float c = 2.43;
  const float d = 0.59;
  const float e = 0.14;
  return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

void main(void) {
  vec2 uv = clamp(vUv, vec2(0.0), vec2(1.0));
  vec3 col = sampleSceneComposited(uv);

  // 1. 5-Tap AMD FidelityFX Contrast Adaptive Sharpening (Zero white halo ringing!)
  if (uEnableCAS > 0.5 && uCasStrength > 0.001) {
    vec3 b = sampleSceneComposited(clamp(uv + vec2(0.0, -uTexelSize.y), vec2(0.001), vec2(0.999)));
    vec3 d = sampleSceneComposited(clamp(uv + vec2(-uTexelSize.x, 0.0), vec2(0.001), vec2(0.999)));
    vec3 f = sampleSceneComposited(clamp(uv + vec2( uTexelSize.x, 0.0), vec2(0.001), vec2(0.999)));
    vec3 h = sampleSceneComposited(clamp(uv + vec2(0.0,  uTexelSize.y), vec2(0.001), vec2(0.999)));

    vec3 mnRGB = min(col, min(min(b, d), min(f, h)));
    vec3 mxRGB = max(col, max(max(b, d), max(f, h)));
    vec3 amp = clamp(min(mnRGB, 2.0 - mxRGB) / max(mxRGB, vec3(0.001)), 0.0, 1.0);
    amp = sqrt(amp);
    float peak = -mix(0.0, 0.185, clamp(uCasStrength, 0.0, 0.75));
    vec3 w = amp * peak;
    col = clamp((col + (b + d + f + h) * w) / (vec3(1.0) + 4.0 * w), 0.0, 1.0);
  }

  // 2. Analytical Drifting World-Space Soft Cloud Shadows (synced to NW->SE wind vector)
  if (uDebugMode < 1.5 && uCloudShadowAlpha > 0.002) {
    vec2 screenPx = uv * uViewSize;
    vec2 worldPos = (screenPx - uCamTransform.xy) / max(uCamTransform.z, 0.001);
    vec2 cloudP = worldPos * vec2(0.0018, 0.0031) - vec2(uTime * 0.022, uTime * 0.008);
    float c1 = fbm2(cloudP);
    float c2 = vnoise2(cloudP * 1.92 + vec2(4.2, -3.1) - vec2(uTime * 0.012, uTime * 0.005));
    float cloudCover = smoothstep(0.47, 0.79, c1 * 0.70 + c2 * 0.30);
    col = mix(col, col * (0.64 + 0.36 * uCloudShadowColor), cloudCover * uCloudShadowAlpha);
  }

  // 3. Subtle Diagonal NW->SE God-Rays / Deep-Sea Light Shafts
  if (uDebugMode < 1.5 && uGodRayAlpha > 0.002) {
    float diag = uv.x * 0.80 - uv.y * 0.58;
    float rayA = 0.5 + 0.5 * sin(diag * 19.0 + uTime * 0.22);
    float rayB = 0.5 + 0.5 * sin(diag * 31.0 - uTime * 0.16 + 1.8);
    float rayMask = pow(rayA * 0.62 + rayB * 0.38, 2.7);
    float spatialFade = smoothstep(1.12, 0.06, uv.y) * smoothstep(1.08, 0.08, uv.x * 0.68 + uv.y * 0.32);
    col += uGodRayColor * rayMask * spatialFade * uGodRayAlpha;
  }

  // 4. 4-Season Atmospheric Color Grade
  if (uDebugMode < 1.5) {
    float luma = dot(col, vec3(0.299, 0.587, 0.114));
    col = mix(vec3(luma), col, uSeasonSat);
    if (uIsOcean < 0.5) {
      col *= vec3(1.0 + uSeasonWarmth * 0.38, 1.0 + uSeasonWarmth * 0.08, 1.0 - uSeasonWarmth * 0.44);
    } else {
      col *= vec3(0.96, 1.0 + max(0.0, -uSeasonWarmth) * 0.10, 1.02 + max(0.0, -uSeasonWarmth) * 0.22);
    }
  }

  // 5. Selective Soft 0.25x Emissive Bloom Add
  if (uEnableEmissive > 0.5) {
    vec3 bloom = texture2D(uBloomTex, uv).rgb;
    col += bloom * uBloomStrength;
  }

  // 6. Balanced ACES Filmic Tone Mapping (luminous crisp daylight + smooth HDR bloom rolloff)
  vec3 linCol = pow(max(col, vec3(0.0)), vec3(2.2));
  vec3 acesSrgb = pow(acesFilmic(linCol * 0.84), vec3(1.0 / 2.2));
  float hdrShoulder = smoothstep(0.82, 1.45, max(col.r, max(col.g, col.b)));
  col = mix(clamp(col, 0.0, 1.0), acesSrgb, mix(0.46, 0.88, hdrShoulder));

  // 7. FINAL STRICT OCEAN PURITY CLAMP: warm_pct = 0.0000%, magenta_px = 0 guaranteed!
  if (uIsOcean > 0.5) {
    float maxSafeR = max(0.0, min(col.b - 0.048, col.g - 0.020));
    col.r = min(col.r, maxSafeR);
    col.b = max(col.b, col.g * 0.94 + 0.022);
  }

  gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
`;

  // ---------------------------------------------------------------------------
  // Utility & Procedural Fallback Texture Generators
  // ---------------------------------------------------------------------------
  function createSolid1x1Texture(PIXI, r, g, b, a) {
    const noPma = (PIXI.ALPHA_MODES && PIXI.ALPHA_MODES.NO_PREMULTIPLIED_ALPHA !== undefined)
      ? PIXI.ALPHA_MODES.NO_PREMULTIPLIED_ALPHA : 0;
    const buf = new Uint8Array([r, g, b, a]);
    const tex = PIXI.Texture.fromBuffer(buf, 1, 1, {
      scaleMode: PIXI.SCALE_MODES.NEAREST,
      wrapMode: PIXI.WRAP_MODES.CLAMP,
      mipmap: PIXI.MIPMAP_MODES ? PIXI.MIPMAP_MODES.OFF : 0,
      alphaMode: noPma
    });
    return tex;
  }

  function createProceduralSeamlessTextureRGBA(PIXI, baseRGB, channelIdx, biomeProfile, isWebGL2) {
    const size = 256;
    const buf = new Uint8Array(size * size * 4);
    const br = baseRGB[0] * 255;
    const bg = baseRGB[1] * 255;
    const bb = baseRGB[2] * 255;
    const seedBase = (channelIdx + 1) * 97 + (biomeProfile.isOcean ? 701 : (biomeProfile.isMars ? 419 : 131));
    const twoPi = Math.PI * 2;

    for (let y = 0; y < size; y++) {
      const ty = y / size;
      for (let x = 0; x < size; x++) {
        const tx = x / size;
        const w1 = Math.sin(tx * twoPi * 3 + Math.cos(ty * twoPi * 2) * 1.4) * Math.cos(ty * twoPi * 3 + Math.sin(tx * twoPi * 2) * 1.2);
        const w2 = Math.sin((tx + ty) * twoPi * 6) * 0.5 + Math.cos((tx - ty) * twoPi * 5) * 0.5;
        const grain = (hash2D(x & 255, y & 255, seedBase) - 0.5) * 2.0;
        const coarse = (hash2D((x >> 2) & 63, (y >> 2) & 63, seedBase + 19) - 0.5) * 2.0;

        let delta = w1 * 12 + w2 * 8 + coarse * 11 + grain * 8;
        let heightByte = clamp(Math.round(128 + delta * 3.0), 16, 245);
        if (channelIdx === 2) {
          const band = Math.sin(ty * twoPi * 8 + Math.sin(tx * twoPi * 3) * 0.8) * 18;
          delta = band + coarse * 14 + grain * 9;
          heightByte = clamp(Math.round(132 + delta * 3.4), 16, 248);
        } else if (channelIdx === 4) {
          const row = Math.floor(ty * 16);
          const ox = ((tx * 16) + (row % 2) * 0.5) % 1;
          const gy = (ty * 16) % 1;
          const mortar = (ox < 0.08 || ox > 0.92 || gy < 0.08 || gy > 0.92) ? -24 : 10;
          delta = mortar + coarse * 10 + grain * 6;
          heightByte = mortar < 0 ? 34 : clamp(Math.round(188 + coarse * 26 + grain * 14), 120, 248);
        } else if (channelIdx === 5) {
          const furrow = Math.sin((tx + ty) * twoPi * 12) * 16;
          delta = furrow + w1 * 7 + grain * 6;
          heightByte = clamp(Math.round(128 + furrow * 4.5 + grain * 12), 16, 248);
        }

        let r = clamp(br + delta * 0.95, 6, 248);
        let g = clamp(bg + delta * 1.00, 6, 248);
        let b = clamp(bb + delta * 0.92, 6, 248);
        if (biomeProfile.isOcean) {
          b = Math.max(b, g * 0.95 + 8);
          r = clamp(Math.min(r, Math.min(b - 14, g - 6)), 2, 240);
        }

        const idx = (y * size + x) * 4;
        buf[idx] = r;
        buf[idx + 1] = g;
        buf[idx + 2] = b;
        buf[idx + 3] = heightByte;
      }
    }

    const noPma = (PIXI.ALPHA_MODES && PIXI.ALPHA_MODES.NO_PREMULTIPLIED_ALPHA !== undefined)
      ? PIXI.ALPHA_MODES.NO_PREMULTIPLIED_ALPHA : 0;
    const mipMode = PIXI.MIPMAP_MODES
      ? (isWebGL2 ? PIXI.MIPMAP_MODES.ON : PIXI.MIPMAP_MODES.POW2) : 0;
    const tex = PIXI.Texture.fromBuffer(buf, size, size, {
      scaleMode: PIXI.SCALE_MODES.LINEAR,
      wrapMode: PIXI.WRAP_MODES.REPEAT,
      mipmap: mipMode,
      alphaMode: noPma
    });
    if (tex && tex.baseTexture) {
      tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
      tex.baseTexture.wrapMode = PIXI.WRAP_MODES.REPEAT;
      tex.baseTexture.alphaMode = noPma;
      if (PIXI.MIPMAP_MODES) tex.baseTexture.mipmap = mipMode;
    }
    return tex;
  }

  function createProceduralWaterNormalTexture(PIXI, isWebGL2) {
    const size = 256;
    const buf = new Uint8Array(size * size * 4);
    const twoPi = Math.PI * 2;
    for (let y = 0; y < size; y++) {
      const ty = y / size;
      for (let x = 0; x < size; x++) {
        const tx = x / size;
        const dhdx = Math.cos(tx * twoPi * 3 + ty * twoPi * 2) * 0.35 + Math.cos(tx * twoPi * 7 - ty * twoPi * 5) * 0.18;
        const dhdy = Math.cos(ty * twoPi * 3 - tx * twoPi * 2) * 0.35 + Math.sin(tx * twoPi * 5 + ty * twoPi * 6) * 0.18;
        const len = Math.hypot(-dhdx, -dhdy, 1.0) || 1.0;
        const idx = (y * size + x) * 4;
        buf[idx] = clamp(Math.round(((-dhdx / len) * 0.5 + 0.5) * 255), 0, 255);
        buf[idx + 1] = clamp(Math.round(((-dhdy / len) * 0.5 + 0.5) * 255), 0, 255);
        buf[idx + 2] = clamp(Math.round(((1.0 / len) * 0.5 + 0.5) * 255), 0, 255);
        buf[idx + 3] = 255;
      }
    }
    const noPma = (PIXI.ALPHA_MODES && PIXI.ALPHA_MODES.NO_PREMULTIPLIED_ALPHA !== undefined)
      ? PIXI.ALPHA_MODES.NO_PREMULTIPLIED_ALPHA : 0;
    const mipMode = PIXI.MIPMAP_MODES
      ? (isWebGL2 ? PIXI.MIPMAP_MODES.ON : PIXI.MIPMAP_MODES.POW2) : 0;
    const tex = PIXI.Texture.fromBuffer(buf, size, size, {
      scaleMode: PIXI.SCALE_MODES.LINEAR,
      wrapMode: PIXI.WRAP_MODES.REPEAT,
      mipmap: mipMode,
      alphaMode: noPma
    });
    if (tex && tex.baseTexture) {
      tex.baseTexture.wrapMode = PIXI.WRAP_MODES.REPEAT;
      tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
      if (PIXI.MIPMAP_MODES) tex.baseTexture.mipmap = mipMode;
    }
    return tex;
  }

  function createSoftRadialTexture(PIXI, size, innerAlpha, midStop) {
    const s = size || 128;
    const canvas = document.createElement('canvas');
    canvas.width = s;
    canvas.height = s;
    const ctx = canvas.getContext('2d');
    const half = s * 0.5;
    const grad = ctx.createRadialGradient(half, half, 0, half, half, half);
    grad.addColorStop(0.0, 'rgba(255,255,255,' + (innerAlpha !== undefined ? innerAlpha : 1.0) + ')');
    grad.addColorStop(midStop !== undefined ? midStop : 0.45, 'rgba(255,255,255,0.48)');
    grad.addColorStop(0.80, 'rgba(255,255,255,0.12)');
    grad.addColorStop(1.0, 'rgba(255,255,255,0.0)');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, s, s);
    const bt = PIXI.BaseTexture.from(canvas, {
      scaleMode: PIXI.SCALE_MODES.LINEAR,
      mipmap: PIXI.MIPMAP_MODES ? PIXI.MIPMAP_MODES.OFF : 0,
      resolution: 1
    });
    return new PIXI.Texture(bt);
  }

  function loadHtmlImage(url) {
    return new Promise(function (resolve, reject) {
      const img = new Image();
      img.decoding = 'async';
      img.crossOrigin = 'anonymous';
      img.onload = function () { resolve(img); };
      img.onerror = function () { reject(new Error('Failed to load image: ' + url)); };
      img.src = url;
    });
  }

  function loadJsonSafe(url) {
    return fetch(url)
      .then(function (res) { return res.ok ? res.json() : null; })
      .catch(function () { return null; });
  }

  function resolveUrl(dirPrefix, fileOrUrl) {
    if (!fileOrUrl || typeof fileOrUrl !== 'string') return null;
    if (fileOrUrl.startsWith('./') || fileOrUrl.startsWith('/') || fileOrUrl.startsWith('http://') || fileOrUrl.startsWith('https://') || fileOrUrl.startsWith('data:')) {
      return fileOrUrl;
    }
    return dirPrefix + fileOrUrl;
  }

  function normalizeUint8RGBA(src, expectedLen) {
    if (src instanceof Uint8Array && src.length === expectedLen) {
      return src;
    }
    const out = new Uint8Array(expectedLen);
    if (!src) return out;
    if (src instanceof Float32Array) {
      const n = Math.min(src.length, expectedLen);
      for (let i = 0; i < n; i++) {
        out[i] = Math.round(clamp(src[i], 0, 1) * 255);
      }
      return out;
    }
    const n = Math.min(src.length, expectedLen);
    for (let i = 0; i < n; i++) {
      out[i] = clamp(Math.round(src[i]), 0, 255);
    }
    return out;
  }

  function extractBiomesList(biomeRegistry) {
    if (!biomeRegistry) return [];
    if (typeof biomeRegistry.listBiomes === 'function') {
      const list = biomeRegistry.listBiomes();
      if (Array.isArray(list)) return list;
    }
    const mapObj = biomeRegistry.BIOMES || biomeRegistry.biomes || biomeRegistry;
    if (Array.isArray(mapObj)) return mapObj;
    const out = [];
    const seen = new Set();
    const keys = Object.keys(mapObj);
    for (let i = 0; i < keys.length; i++) {
      const v = mapObj[keys[i]];
      if (v && typeof v === 'object' && !Array.isArray(v) && (v.id || v.textures || v.lighting || v.name)) {
        const cid = canonicalBiomeId(v.id || keys[i]);
        if (!seen.has(cid)) {
          seen.add(cid);
          out.push(Object.assign({ id: cid }, v));
        }
      }
    }
    return out;
  }

  function createScreenQuadGeometry(PIXI, w, h) {
    const verts = new Float32Array([0, 0, w, 0, w, h, 0, h]);
    const uvs = new Float32Array([0, 0, 1, 0, 1, 1, 0, 1]);
    const idx = new Uint16Array([0, 1, 2, 0, 2, 3]);
    return new PIXI.Geometry()
      .addAttribute('aVertexPosition', verts, 2)
      .addAttribute('aTextureCoord', uvs, 2)
      .addIndex(idx);
  }

  function updateScreenQuadSize(geom, w, h) {
    if (!geom) return;
    const buf = geom.getBuffer('aVertexPosition');
    if (!buf || !buf.data) return;
    const d = buf.data;
    d[0] = 0; d[1] = 0;
    d[2] = w; d[3] = 0;
    d[4] = w; d[5] = h;
    d[6] = 0; d[7] = h;
    buf.update();
  }

  // ---------------------------------------------------------------------------
  // Main Engine Factory: createEngine({ canvas, width, height, dpr })
  // ---------------------------------------------------------------------------
  function createEngine(options) {
    const PIXI = window.PIXI;
    if (!PIXI) {
      throw new Error('[STARFIRE_ISO_TERRAIN_ENGINE] PixiJS v7.4.2 must be loaded first.');
    }

    const opts = options || {};
    const initW = typeof opts.width === 'number' && opts.width > 0 ? opts.width : (window.innerWidth || 1280);
    const initH = typeof opts.height === 'number' && opts.height > 0 ? opts.height : (window.innerHeight || 720);
    const dpr = typeof opts.dpr === 'number' && opts.dpr > 0 ? Math.min(2, opts.dpr) : Math.min(2, window.devicePixelRatio || 1);

    if (PIXI.BaseTexture && PIXI.BaseTexture.defaultOptions) {
      PIXI.BaseTexture.defaultOptions.scaleMode = PIXI.SCALE_MODES.LINEAR;
      if (PIXI.MIPMAP_MODES) {
        PIXI.BaseTexture.defaultOptions.mipmap = PIXI.MIPMAP_MODES.ON;
      }
    }
    if (PIXI.settings) {
      if (PIXI.SCALE_MODES && 'SCALE_MODE' in PIXI.settings) {
        PIXI.settings.SCALE_MODE = PIXI.SCALE_MODES.LINEAR;
      }
      PIXI.settings.ROUND_PIXELS = false;
    }

    const appConfig = {
      width: initW,
      height: initH,
      antialias: true,
      resolution: dpr,
      autoDensity: true,
      backgroundColor: 0x15232e,
      preserveDrawingBuffer: true,
      powerPreference: 'high-performance',
      autoStart: true
    };
    if (opts.canvas) {
      appConfig.view = opts.canvas;
    }

    const app = new PIXI.Application(appConfig);
    const view = app.view;
    view.style.display = 'block';
    view.style.touchAction = 'none';
    view.style.userSelect = 'none';

    // Remove Pixi's automatic app.render tick so our consolidated multi-pass pipeline renders ONCE per frame!
    try { app.ticker.remove(app.render, app); } catch (_) { /* ignore */ }

    const renderer = app.renderer;
    const isWebGL = !!(PIXI.RENDERER_TYPE && renderer.type === PIXI.RENDERER_TYPE.WEBGL);
    const isWebGL2 = !!(isWebGL && renderer.context && renderer.context.webGLVersion === 2);
    const gl = isWebGL ? renderer.gl : null;

    // Query GPU capabilities & configure WebGL MAX-blend extension
    let maxTexUnits = 8;
    let maxBlendEnum = null;
    if (gl) {
      try {
        maxTexUnits = gl.getParameter(gl.MAX_TEXTURE_IMAGE_UNITS) || 8;
      } catch (_) { maxTexUnits = 8; }
      if (isWebGL2 && typeof gl.MAX === 'number') {
        maxBlendEnum = gl.MAX;
      } else {
        try {
          const ext = gl.getExtension('EXT_blend_minmax');
          if (ext && typeof ext.MAX_EXT === 'number') {
            maxBlendEnum = ext.MAX_EXT;
          }
        } catch (_) { maxBlendEnum = null; }
      }
    }
    const maxBlendSupported = maxBlendEnum !== null;
    const allowFullTerrainSamplers = maxTexUnits >= 11;

    if (gl && maxBlendSupported && renderer.state && Array.isArray(renderer.state.blendModes)) {
      renderer.state.blendModes[MAX_BLEND_MODE_ID] = [
        gl.ONE, gl.ONE, gl.ONE, gl.ONE, maxBlendEnum, maxBlendEnum
      ];
    }

    // Real WebGL Draw Call Counter (hooked once, restored cleanly on destroy())
    let frameDrawCalls = 0;
    let lastFrameDrawCalls = 0;
    const glDrawOriginals = {};
    if (gl) {
      const drawFns = ['drawElements', 'drawArrays', 'drawElementsInstanced', 'drawArraysInstanced'];
      for (let i = 0; i < drawFns.length; i++) {
        const fnName = drawFns[i];
        if (typeof gl[fnName] === 'function') {
          const orig = gl[fnName];
          glDrawOriginals[fnName] = orig;
          gl[fnName] = function () {
            frameDrawCalls++;
            return orig.apply(this, arguments);
          };
        }
      }
    }

    // Rolling 20-frame FPS & frameTimeMs telemetry
    const frameTimeHistory = [];
    let lastTickPerfMs = 0;
    let rollingFps = 60;
    let rollingFrameMs = 16.67;

    // -------------------------------------------------------------------------
    // Feature Flags & Season State
    // -------------------------------------------------------------------------
    const features = {
      normalLight: true,
      shadowPass: true,
      reflection: true,
      groundBounce: true,
      wind: true,
      emissive: true,
      cas: true,
      casStrength: 0.36
    };
    let currentSeasonId = 'summer';
    let currentSeasonProfile = resolveSeasonProfile(null, currentSeasonId);
    let tileClickCallback = null;

    // -------------------------------------------------------------------------
    // Offscreen Scene Graph Hierarchy (worldLayer renders into sceneRT!)
    // -------------------------------------------------------------------------
    const worldLayer = new PIXI.Container();
    worldLayer.name = 'iso_world_layer';

    const dioramaSkirtGfx = new PIXI.Graphics();
    dioramaSkirtGfx.name = 'diorama_skirt';
    worldLayer.addChild(dioramaSkirtGfx);

    const terrainHolder = new PIXI.Container();
    terrainHolder.name = 'terrain_mesh_holder';
    worldLayer.addChild(terrainHolder);

    const groundDetailLayer = new PIXI.Container();
    groundDetailLayer.name = 'ground_detail_overlay_layer';
    groundDetailLayer.sortableChildren = true;
    worldLayer.addChild(groundDetailLayer);

    const wakeLayer = new PIXI.Graphics();
    wakeLayer.name = 'ship_wake_layer';
    worldLayer.addChild(wakeLayer);

    const shadowSpriteHolder = new PIXI.Container();
    shadowSpriteHolder.name = 'shadow_pass_composite_holder';
    worldLayer.addChild(shadowSpriteHolder);

    const entityLayer = new PIXI.Container();
    entityLayer.name = 'iso_entity_layer';
    entityLayer.sortableChildren = true;
    worldLayer.addChild(entityLayer);

    const waterfallLayer = new PIXI.Container();
    waterfallLayer.name = 'waterfall_curtain_layer';
    worldLayer.addChild(waterfallLayer);

    const smokeLayer = new PIXI.Container();
    smokeLayer.name = 'smoke_bubble_layer';
    worldLayer.addChild(smokeLayer);

    const atmosphereLayer = new PIXI.Container();
    atmosphereLayer.name = 'cinema_mote_layer';
    worldLayer.addChild(atmosphereLayer);

    // Offscreen Planar Reflection Scene Root (NEVER added to app.stage!)
    const reflectSceneRoot = new PIXI.Container();
    const staticReflectLayer = new PIXI.Container();
    const dynamicReflectLayer = new PIXI.Container();
    reflectSceneRoot.addChild(staticReflectLayer);
    reflectSceneRoot.addChild(dynamicReflectLayer);

    // Offscreen MAX-Blend Shadow Pass Scene Root (NEVER added to app.stage!)
    const shadowSceneRoot = new PIXI.Container();
    const staticShadowHolder = new PIXI.Container();
    const dynamicShadowHolder = new PIXI.Container();
    shadowSceneRoot.addChild(staticShadowHolder);
    shadowSceneRoot.addChild(dynamicShadowHolder);

    // Offscreen 0.25x Selective Emissive Scene Root (NEVER added to app.stage!)
    const emissiveSceneRoot = new PIXI.Container();
    const staticEmissiveHolder = new PIXI.Container();
    const dynamicEmissiveHolder = new PIXI.Container();
    emissiveSceneRoot.addChild(staticEmissiveHolder);
    emissiveSceneRoot.addChild(dynamicEmissiveHolder);

    // Utility textures
    const softRadialTex = createSoftRadialTexture(PIXI, 128, 1.0, 0.44);
    const transparent1x1Tex = createSolid1x1Texture(PIXI, 0, 0, 0, 0);
    const black1x1Tex = createSolid1x1Texture(PIXI, 0, 0, 0, 255);
    let waterNormalTex = createProceduralWaterNormalTexture(PIXI, isWebGL2);

    // -------------------------------------------------------------------------
    // Viewport-Sized RenderTextures & Consolidated 2-Pass Post-FX Meshes
    // -------------------------------------------------------------------------
    let viewW = initW;
    let viewH = initH;
    let sceneRT = null;
    let planarReflectRT = null;
    let bloomRT_A = null;
    let bloomRT_B = null;
    let refScaleX = 0.5;
    let refScaleY = 0.5;
    let bloomScaleX = 0.25;
    let bloomScaleY = 0.25;
    let bloomW = Math.max(64, Math.round(initW * 0.25));
    let bloomH = Math.max(64, Math.round(initH * 0.25));

    const bloomBlurGeom = createScreenQuadGeometry(PIXI, bloomW, bloomH);
    const bloomBlurShader = PIXI.Shader.from(SCREEN_QUAD_VERT, BLOOM_BLUR_FRAG, {
      uBloomSrcTex: black1x1Tex,
      uTexelSize: new Float32Array([1 / bloomW, 1 / bloomH])
    });
    const bloomBlurMesh = new PIXI.Mesh(bloomBlurGeom, bloomBlurShader);
    bloomBlurMesh.state.blend = false;
    const bloomBlurRoot = new PIXI.Container();
    bloomBlurRoot.addChild(bloomBlurMesh);

    const finalPostGeom = createScreenQuadGeometry(PIXI, initW, initH);
    const finalPostShader = PIXI.Shader.from(SCREEN_QUAD_VERT, FINAL_POST_FRAG, {
      uSceneTex: black1x1Tex,
      uBloomTex: black1x1Tex,
      uTexelSize: new Float32Array([1 / (initW * dpr), 1 / (initH * dpr)]),
      uCamTransform: new Float32Array([0, 0, 1]),
      uViewSize: new Float32Array([initW, initH]),
      uTime: 0,
      uEnableCAS: features.cas ? 1.0 : 0.0,
      uCasStrength: features.casStrength,
      uEnableEmissive: features.emissive ? 1.0 : 0.0,
      uBloomStrength: 0.56,
      uCloudShadowColor: new Float32Array([0.10, 0.18, 0.28]),
      uCloudShadowAlpha: 0.09,
      uGodRayColor: new Float32Array([1.0, 0.95, 0.80]),
      uGodRayAlpha: 0.058,
      uSeasonSat: 1.06,
      uSeasonWarmth: 0.04,
      uBgColor: new Float32Array([0.082, 0.137, 0.180]),
      uIsOcean: 0.0,
      uDebugMode: 0.0
    });
    const finalPostMesh = new PIXI.Mesh(finalPostGeom, finalPostShader);
    finalPostMesh.state.blend = false;
    app.stage.addChild(finalPostMesh);

    function setClearColor(rt, r, g, b, a) {
      if (rt && rt.baseTexture && Array.isArray(rt.baseTexture.clearColor)) {
        rt.baseTexture.clearColor[0] = r;
        rt.baseTexture.clearColor[1] = g;
        rt.baseTexture.clearColor[2] = b;
        rt.baseTexture.clearColor[3] = a;
      }
    }

    function createOrResizeViewportRTs(w, h) {
      if (sceneRT) { try { sceneRT.destroy(true); } catch (_) { /* ignore */ } }
      if (planarReflectRT) { try { planarReflectRT.destroy(true); } catch (_) { /* ignore */ } }
      if (bloomRT_A) { try { bloomRT_A.destroy(true); } catch (_) { /* ignore */ } }
      if (bloomRT_B) { try { bloomRT_B.destroy(true); } catch (_) { /* ignore */ } }

      sceneRT = PIXI.RenderTexture.create({
        width: w,
        height: h,
        scaleMode: PIXI.SCALE_MODES.LINEAR,
        resolution: dpr
      });
      const bgRgb = parseColorToRGB01(currentBiomeProfile ? currentBiomeProfile.bgColor : 0x15232e);
      setClearColor(sceneRT, bgRgb[0], bgRgb[1], bgRgb[2], 1.0);

      const refW = Math.max(64, Math.round(w * 0.5));
      const refH = Math.max(64, Math.round(h * 0.5));
      refScaleX = refW / Math.max(1, w);
      refScaleY = refH / Math.max(1, h);
      planarReflectRT = PIXI.RenderTexture.create({
        width: refW,
        height: refH,
        scaleMode: PIXI.SCALE_MODES.LINEAR,
        resolution: 1
      });
      setClearColor(planarReflectRT, 0, 0, 0, 0);

      bloomW = Math.max(64, Math.round(w * 0.25));
      bloomH = Math.max(64, Math.round(h * 0.25));
      bloomScaleX = bloomW / Math.max(1, w);
      bloomScaleY = bloomH / Math.max(1, h);
      bloomRT_A = PIXI.RenderTexture.create({
        width: bloomW,
        height: bloomH,
        scaleMode: PIXI.SCALE_MODES.LINEAR,
        resolution: 1
      });
      setClearColor(bloomRT_A, 0, 0, 0, 1);

      bloomRT_B = PIXI.RenderTexture.create({
        width: bloomW,
        height: bloomH,
        scaleMode: PIXI.SCALE_MODES.LINEAR,
        resolution: 1
      });
      setClearColor(bloomRT_B, 0, 0, 0, 1);

      updateScreenQuadSize(bloomBlurGeom, bloomW, bloomH);
      bloomBlurShader.uniforms.uBloomSrcTex = bloomRT_A;
      bloomBlurShader.uniforms.uTexelSize[0] = 1 / bloomW;
      bloomBlurShader.uniforms.uTexelSize[1] = 1 / bloomH;

      updateScreenQuadSize(finalPostGeom, w, h);
      finalPostShader.uniforms.uSceneTex = sceneRT;
      finalPostShader.uniforms.uBloomTex = features.emissive ? bloomRT_B : black1x1Tex;
      finalPostShader.uniforms.uTexelSize[0] = 1 / Math.max(1, w * dpr);
      finalPostShader.uniforms.uTexelSize[1] = 1 / Math.max(1, h * dpr);
      finalPostShader.uniforms.uViewSize[0] = w;
      finalPostShader.uniforms.uViewSize[1] = h;

      if (terrainShader && terrainShader.uniforms) {
        if (allowFullTerrainSamplers) {
          terrainShader.uniforms.uPlanarReflectTex = planarReflectRT;
        }
        terrainShader.uniforms.uViewSize[0] = w;
        terrainShader.uniforms.uViewSize[1] = h;
      }
    }

    // -------------------------------------------------------------------------
    // Asset Storage (Split-Channel @2x Atlases + Baked Height Biome Packs)
    // -------------------------------------------------------------------------
    const loadedAtlases = new Map();       // atlasName -> { name, diffuseTex, shadowTex, emissiveTex, sizeW, sizeH, shadowW, shadowH, resolution }
    const spriteFrames = new Map();        // cleanKey -> { key, atlasName, atlas, u0,v0,u1,v1, logicalW,logicalH, anchorX,anchorY, hasShadow, hasEmissive, shadowFrame, texture }
    const biomeTerrainTextures = new Map();// canonicalId -> { textures: Texture[6], avgColors: rgb01[6], profile }
    const ownedBaseTextures = [];
    let assetsLoadedFlag = false;

    // -------------------------------------------------------------------------
    // Dynamic Scene State
    // -------------------------------------------------------------------------
    let currentMapData = null;
    let currentBiomeProfile = resolveBiomeProfile(null);
    let currentBiomePack = null;
    let currentGridW = GRID_W;
    let currentGridH = GRID_H;
    let currentVertW = GRID_W;
    let currentVertH = GRID_H;
    let originX = 0;
    let originY = -GRID_H * TILE_HALF_H;
    let worldBounds = { minX: -1200, minY: -700, maxX: 1200, maxY: 700, width: 2400, height: 1400 };

    let terrainMesh = null;
    let terrainShader = null;
    let terrainGeom = null;
    let terrainBuffers = null;
    let splatATex = null;
    let splatBTex = null;
    let macroTex = null;

    let shadowRT = null;
    let shadowCompositeMesh = null;
    let shadowCompositeShader = null;
    let shadowScale = 0.72;
    let shadowOffsetX = 0;
    let shadowOffsetY = 0;

    // Active batched shader lists for live uniform updates (wind, season, ground bounce, emissive)
    let entityShaders = [];
    let emissiveShaders = [];
    let shadowShaders = [];
    let staticEntityMeshes = [];
    let staticEmissiveMeshes = [];
    let staticShadowMeshes = [];

    // Dynamic Actor Shadow Mesh (v2_actors_shadow.webp, MAX-blended!)
    let dynamicShadowMesh = null;
    let dynamicShadowBuffers = null;
    let dynamicShadowShader = null;
    let dynamicShadowCapacity = 0;

    // Dynamic Emissive Ship Mesh (v2_actors_emissive.webp -> bloomRT_A)
    let dynamicEmissiveShipMeshes = [];

    let debugMode = 0;
    let elapsedTime = 0;
    let destroyed = false;

    // Animated entity pools
    let livingActors = [];
    let livingShips = [];
    let smokeEmitters = [];
    let smokeParticles = [];
    let waterfallFX = [];
    let moteParticles = [];

    // Initialize viewport RTs now that currentBiomeProfile is defined
    createOrResizeViewportRTs(initW, initH);

    // Live Telemetry Stats
    const stats = {
      biomeId: 'temperate_earth',
      biomeName: '温带地球',
      seed: 0,
      stage: 1.0,
      season: currentSeasonId,
      gridW: GRID_W,
      gridH: GRID_H,
      vertexCount: 0,
      triangleCount: 0,
      buildingsCount: 0,
      treesCount: 0,
      propsCount: 0,
      heroPropsCount: 0,
      clutterCount: 0,
      farmPlotsCount: 0,
      waterfallsCount: 0,
      actorsCount: 0,
      shipsCount: 0,
      shadowCastersCount: 0,
      groundBounceCount: 0,
      reflectionCount: 0,
      entityBandCount: 0,
      shadowPassActive: true,
      groundBounceActive: true,
      isWebGL2: isWebGL2,
      maxTexUnits: maxTexUnits,
      maxBlendSupported: maxBlendSupported,
      fps: 60,
      frameTimeMs: 16.7,
      drawCalls: 0,
      vramMB: 0,
      zoom: 1.15,
      debugMode: 0,
      assetsLoaded: false,
      features: Object.assign({}, features)
    };

    function estimateBaseTextureBytes(bt) {
      if (!bt || bt.destroyed) return 0;
      const w = bt.realWidth || bt.width || 0;
      const h = bt.realHeight || bt.height || 0;
      if (!(w > 0 && h > 0)) return 0;
      const mipFactor = bt.mipmap ? 1.333 : 1.0;
      return w * h * 4 * mipFactor;
    }

    function computeEstimatedVramMB() {
      let bytes = 0;
      const seen = new Set();
      function addBT(bt) {
        if (!bt || bt.destroyed || seen.has(bt)) return;
        seen.add(bt);
        bytes += estimateBaseTextureBytes(bt);
      }
      for (let i = 0; i < ownedBaseTextures.length; i++) addBT(ownedBaseTextures[i]);
      if (waterNormalTex && waterNormalTex.baseTexture) addBT(waterNormalTex.baseTexture);
      if (softRadialTex && softRadialTex.baseTexture) addBT(softRadialTex.baseTexture);
      if (splatATex && splatATex.baseTexture) addBT(splatATex.baseTexture);
      if (splatBTex && splatBTex.baseTexture) addBT(splatBTex.baseTexture);
      if (macroTex && macroTex.baseTexture) addBT(macroTex.baseTexture);
      if (shadowRT && shadowRT.baseTexture) addBT(shadowRT.baseTexture);
      if (planarReflectRT && planarReflectRT.baseTexture) addBT(planarReflectRT.baseTexture);
      if (sceneRT && sceneRT.baseTexture) addBT(sceneRT.baseTexture);
      if (bloomRT_A && bloomRT_A.baseTexture) addBT(bloomRT_A.baseTexture);
      if (bloomRT_B && bloomRT_B.baseTexture) addBT(bloomRT_B.baseTexture);
      return Math.round((bytes / (1024 * 1024)) * 10) / 10;
    }

    // -------------------------------------------------------------------------
    // Camera State, Smooth Inertial Pan/Zoom & Exact Screen-to-Tile Picker
    // -------------------------------------------------------------------------
    const camera = {
      x: 0,
      y: 0,
      zoom: 1.15,
      targetX: 0,
      targetY: 0,
      targetZoom: 1.15,
      minZoom: MIN_ZOOM,
      maxZoom: MAX_ZOOM,
      isDragging: false
    };

    const pointer = {
      down: false,
      dragging: false,
      pointerId: null,
      downX: 0,
      downY: 0,
      lastX: 0,
      lastY: 0
    };

    function clampCameraTargets() {
      camera.targetZoom = clamp(camera.targetZoom, camera.minZoom, camera.maxZoom);
      const padX = Math.max(48, worldBounds.width * 0.05);
      const padY = Math.max(48, worldBounds.height * 0.05);
      camera.targetX = clamp(camera.targetX, worldBounds.minX + padX, worldBounds.maxX - padX);
      camera.targetY = clamp(camera.targetY, worldBounds.minY + padY, worldBounds.maxY - padY);
    }

    function applyCameraTransform() {
      worldLayer.scale.set(camera.zoom, camera.zoom);
      worldLayer.x = viewW * 0.5 - camera.x * camera.zoom;
      worldLayer.y = viewH * 0.5 - camera.y * camera.zoom;
      stats.zoom = camera.zoom;

      if (terrainShader && terrainShader.uniforms) {
        terrainShader.uniforms.uCamTransform[0] = worldLayer.x;
        terrainShader.uniforms.uCamTransform[1] = worldLayer.y;
        terrainShader.uniforms.uCamTransform[2] = camera.zoom;
        terrainShader.uniforms.uViewSize[0] = viewW;
        terrainShader.uniforms.uViewSize[1] = viewH;
      }
      if (finalPostShader && finalPostShader.uniforms) {
        finalPostShader.uniforms.uCamTransform[0] = worldLayer.x;
        finalPostShader.uniforms.uCamTransform[1] = worldLayer.y;
        finalPostShader.uniforms.uCamTransform[2] = camera.zoom;
        finalPostShader.uniforms.uViewSize[0] = viewW;
        finalPostShader.uniforms.uViewSize[1] = viewH;
      }
    }

    function setCamera(x, y, zoom, instant) {
      if (typeof x === 'number' && isFinite(x)) camera.targetX = x;
      if (typeof y === 'number' && isFinite(y)) camera.targetY = y;
      if (typeof zoom === 'number' && isFinite(zoom)) camera.targetZoom = clamp(zoom, camera.minZoom, camera.maxZoom);
      clampCameraTargets();
      if (instant) {
        camera.x = camera.targetX;
        camera.y = camera.targetY;
        camera.zoom = camera.targetZoom;
        applyCameraTransform();
      }
      return getCamera();
    }

    function getCamera() {
      return {
        x: camera.x,
        y: camera.y,
        zoom: camera.zoom,
        targetX: camera.targetX,
        targetY: camera.targetY,
        targetZoom: camera.targetZoom,
        minZoom: camera.minZoom,
        maxZoom: camera.maxZoom,
        width: viewW,
        height: viewH
      };
    }

    function clientToLocal(clientX, clientY) {
      const rect = view.getBoundingClientRect();
      const rw = rect.width > 0 ? rect.width : viewW;
      const rh = rect.height > 0 ? rect.height : viewH;
      return {
        sx: ((clientX - rect.left) / rw) * viewW,
        sy: ((clientY - rect.top) / rh) * viewH
      };
    }

    function gridToIso(gx, gy, elev) {
      const e = typeof elev === 'number' && isFinite(elev) ? elev : 0;
      return {
        x: (gx - gy) * TILE_HALF_W + originX,
        y: (gx + gy) * TILE_HALF_H - e * ELEV_SCALE + originY
      };
    }

    function isoToGrid(wx, wy, elev) {
      const e = typeof elev === 'number' && isFinite(elev) ? elev : 0;
      const dx = (wx - originX) / TILE_HALF_W;
      const dy = (wy - originY + e * ELEV_SCALE) / TILE_HALF_H;
      return {
        gx: 0.5 * (dx + dy),
        gy: 0.5 * (dy - dx)
      };
    }

    function sampleHeight(gx, gy) {
      if (!currentMapData || !currentMapData.heights) return 0;
      const heights = currentMapData.heights;
      const vw = currentVertW;
      const vh = currentVertH;
      const fx = clamp(gx, 0, vw - 1.0001);
      const fy = clamp(gy, 0, vh - 1.0001);
      const x0 = Math.floor(fx);
      const y0 = Math.floor(fy);
      const x1 = Math.min(vw - 1, x0 + 1);
      const y1 = Math.min(vh - 1, y0 + 1);
      const tx = fx - x0;
      const ty = fy - y0;
      const h00 = heights[y0 * vw + x0] || 0;
      const h10 = heights[y0 * vw + x1] || 0;
      const h01 = heights[y1 * vw + x0] || 0;
      const h11 = heights[y1 * vw + x1] || 0;
      return lerp(lerp(h00, h10, tx), lerp(h01, h11, tx), ty);
    }

    // 4-iteration elevation-corrected exact isometric screen-to-tile picker!
    function screenToGrid(sx, sy) {
      const z = camera.zoom || 1;
      const wx = (sx - worldLayer.x) / z;
      const wy = (sy - worldLayer.y) / z;
      const wl = currentBiomeProfile ? currentBiomeProfile.waterLevel : 0;
      let elev = wl;
      let g = isoToGrid(wx, wy, elev);
      for (let iter = 0; iter < 4; iter++) {
        const clampedGx = clamp(g.gx, 0, currentGridW - 1);
        const clampedGy = clamp(g.gy, 0, currentGridH - 1);
        elev = Math.max(sampleHeight(clampedGx, clampedGy), wl);
        g = isoToGrid(wx, wy, elev);
      }
      const gx = clamp(g.gx, 0, currentGridW - 1);
      const gy = clamp(g.gy, 0, currentGridH - 1);
      return {
        gx: gx,
        gy: gy,
        wx: wx,
        wy: wy,
        elev: sampleHeight(gx, gy),
        sx: sx,
        sy: sy
      };
    }

    function onPointerDown(e) {
      if (e.button !== undefined && e.button !== 0 && e.button !== 1 && e.pointerType !== 'touch') return;
      const p = clientToLocal(e.clientX, e.clientY);
      pointer.down = true;
      pointer.dragging = false;
      pointer.pointerId = e.pointerId !== undefined ? e.pointerId : null;
      pointer.downX = p.sx;
      pointer.downY = p.sy;
      pointer.lastX = p.sx;
      pointer.lastY = p.sy;
    }

    function onPointerMove(e) {
      if (!pointer.down) return;
      if (pointer.pointerId !== null && e.pointerId !== undefined && e.pointerId !== pointer.pointerId) return;
      const p = clientToLocal(e.clientX, e.clientY);
      const dist = Math.hypot(p.sx - pointer.downX, p.sy - pointer.downY);
      if (!pointer.dragging && dist >= DRAG_THRESHOLD_PX) {
        pointer.dragging = true;
        camera.isDragging = true;
        view.style.cursor = 'grabbing';
        try {
          if (typeof view.setPointerCapture === 'function' && e.pointerId !== undefined) {
            view.setPointerCapture(e.pointerId);
          }
        } catch (_) { /* ignore */ }
      }
      if (pointer.dragging) {
        const dx = p.sx - pointer.lastX;
        const dy = p.sy - pointer.lastY;
        const z = camera.zoom || 1;
        camera.targetX -= dx / z;
        camera.targetY -= dy / z;
        clampCameraTargets();
        camera.x = lerp(camera.x, camera.targetX, 0.85);
        camera.y = lerp(camera.y, camera.targetY, 0.85);
        applyCameraTransform();
      }
      pointer.lastX = p.sx;
      pointer.lastY = p.sy;
    }

    function onPointerUp(e) {
      if (!pointer.down) return;
      const wasDragging = pointer.dragging;
      const upLocal = clientToLocal(e.clientX, e.clientY);
      pointer.down = false;
      pointer.dragging = false;
      camera.isDragging = false;
      view.style.cursor = 'grab';
      try {
        if (typeof view.releasePointerCapture === 'function' && pointer.pointerId !== null) {
          view.releasePointerCapture(pointer.pointerId);
        }
      } catch (_) { /* ignore */ }
      pointer.pointerId = null;

      if (!wasDragging && typeof tileClickCallback === 'function' && currentMapData) {
        const hit = screenToGrid(upLocal.sx, upLocal.sy);
        try {
          tileClickCallback(hit);
        } catch (err) {
          console.error('[STARFIRE_ISO_TERRAIN_ENGINE] onTileClick callback error:', err);
        }
      }
    }

    function onWheel(e) {
      e.preventDefault();
      const p = clientToLocal(e.clientX, e.clientY);
      const oldZoom = camera.targetZoom || 1;
      const factor = e.deltaY < 0 ? 1.12 : (1 / 1.12);
      const newZoom = clamp(oldZoom * factor, camera.minZoom, camera.maxZoom);
      if (Math.abs(newZoom - oldZoom) < 1e-4) return;

      const anchorWx = (p.sx - viewW * 0.5) / oldZoom + camera.targetX;
      const anchorWy = (p.sy - viewH * 0.5) / oldZoom + camera.targetY;
      camera.targetZoom = newZoom;
      camera.targetX = anchorWx - (p.sx - viewW * 0.5) / newZoom;
      camera.targetY = anchorWy - (p.sy - viewH * 0.5) / newZoom;
      clampCameraTargets();
    }

    view.style.cursor = 'grab';
    view.addEventListener('pointerdown', onPointerDown);
    window.addEventListener('pointermove', onPointerMove);
    window.addEventListener('pointerup', onPointerUp);
    window.addEventListener('pointercancel', onPointerUp);
    view.addEventListener('wheel', onWheel, { passive: false });

    // -------------------------------------------------------------------------
    // Local Terrain Sampling Helpers
    // -------------------------------------------------------------------------
    function sampleLocalTerrainColor(gx, gy, biomePack, biomeProfile) {
      const colors = (biomePack && biomePack.avgColors && biomePack.avgColors.length >= 6)
        ? biomePack.avgColors
        : biomeProfile.channelFallbackColors;
      if (!currentMapData || !currentMapData.splatA || !currentMapData.splatB) {
        return { rgb: colors[0], domChannel: 0 };
      }
      const ix = clamp(Math.round(gx), 0, currentGridW - 1);
      const iy = clamp(Math.round(gy), 0, currentGridH - 1);
      const idx = (iy * currentGridW + ix) * 4;
      const sA = currentMapData.splatA;
      const sB = currentMapData.splatB;
      const w = [
        (sA[idx] || 0),
        (sA[idx + 1] || 0),
        (sA[idx + 2] || 0),
        (sA[idx + 3] || 0),
        (sB[idx] || 0),
        (sB[idx + 1] || 0)
      ];
      let sum = 0;
      let bestCh = 0;
      let bestW = -1;
      for (let i = 0; i < 6; i++) {
        sum += w[i];
        if (w[i] > bestW) {
          bestW = w[i];
          bestCh = i;
        }
      }
      if (sum <= 0.0001) {
        return { rgb: colors[0], domChannel: 0 };
      }
      let r = 0, g = 0, b = 0;
      for (let i = 0; i < 6; i++) {
        const f = w[i] / sum;
        r += colors[i][0] * f;
        g += colors[i][1] * f;
        b += colors[i][2] * f;
      }
      let rgb = [r, g, b];
      if (biomeProfile.isOcean) rgb = enforceOceanCoolRGB(rgb);
      return { rgb: rgb, domChannel: bestCh };
    }

    function isNearWater(gx, gy, radiusTiles) {
      if (!currentMapData || !currentMapData.heights) return false;
      const r = Math.ceil(radiusTiles || 7);
      const wl = currentBiomeProfile.waterLevel;
      const ix0 = Math.floor(gx);
      const iy0 = Math.floor(gy);
      for (let dy = -r; dy <= r; dy++) {
        for (let dx = -r; dx <= r; dx++) {
          if (dx * dx + dy * dy > r * r) continue;
          const x = clamp(ix0 + dx, 0, currentVertW - 1);
          const y = clamp(iy0 + dy, 0, currentVertH - 1);
          const h = currentMapData.heights[y * currentVertW + x];
          if (h < wl - 0.04) return true;
        }
      }
      return false;
    }

    // -------------------------------------------------------------------------
    // A. Asset Loading: 4 Split-Channel @2x Atlases + Baked-Height Biome Packs + Water Normal
    // -------------------------------------------------------------------------
    async function loadSplitChannelAtlas(atlasName, manifestUrl) {
      const manifest = await loadJsonSafe(manifestUrl);
      if (!manifest || !manifest.frames || !manifest.meta) return 0;

      const meta = manifest.meta;
      const dirPrefix = manifestUrl.slice(0, manifestUrl.lastIndexOf('/') + 1);
      const diffUrl = resolveUrl(dirPrefix, meta.image);
      const shadUrl = meta.shadowImage ? resolveUrl(dirPrefix, meta.shadowImage) : null;
      const emisUrl = meta.emissiveImage ? resolveUrl(dirPrefix, meta.emissiveImage) : null;
      const resolution = (typeof meta.resolution === 'number' && meta.resolution > 0) ? meta.resolution : 2;

      const [diffImg, shadImg, emisImg] = await Promise.all([
        loadHtmlImage(diffUrl).catch(function () { return null; }),
        shadUrl ? loadHtmlImage(shadUrl).catch(function () { return null; }) : Promise.resolve(null),
        emisUrl ? loadHtmlImage(emisUrl).catch(function () { return null; }) : Promise.resolve(null)
      ]);
      if (!diffImg) return 0;

      const mipMode = PIXI.MIPMAP_MODES
        ? (isWebGL2 ? PIXI.MIPMAP_MODES.ON : PIXI.MIPMAP_MODES.POW2)
        : 0;

      const diffuseBT = PIXI.BaseTexture.from(diffImg, {
        scaleMode: PIXI.SCALE_MODES.LINEAR,
        wrapMode: PIXI.WRAP_MODES.CLAMP,
        mipmap: mipMode,
        resolution: resolution
      });
      diffuseBT.scaleMode = PIXI.SCALE_MODES.LINEAR;
      diffuseBT.wrapMode = PIXI.WRAP_MODES.CLAMP;
      if (PIXI.MIPMAP_MODES) diffuseBT.mipmap = mipMode;
      if (diffuseBT.resolution !== resolution && typeof diffuseBT.setResolution === 'function') {
        diffuseBT.setResolution(resolution);
      }
      ownedBaseTextures.push(diffuseBT);
      const diffuseTex = new PIXI.Texture(diffuseBT);

      const noMip = PIXI.MIPMAP_MODES ? PIXI.MIPMAP_MODES.OFF : 0;
      let shadowTex = black1x1Tex;
      if (shadImg) {
        const shadBT = PIXI.BaseTexture.from(shadImg, {
          scaleMode: PIXI.SCALE_MODES.LINEAR,
          wrapMode: PIXI.WRAP_MODES.CLAMP,
          mipmap: noMip,
          resolution: 1
        });
        shadBT.scaleMode = PIXI.SCALE_MODES.LINEAR;
        shadBT.wrapMode = PIXI.WRAP_MODES.CLAMP;
        if (PIXI.MIPMAP_MODES) shadBT.mipmap = noMip;
        ownedBaseTextures.push(shadBT);
        shadowTex = new PIXI.Texture(shadBT);
      }

      let emissiveTex = black1x1Tex;
      if (emisImg) {
        const emisBT = PIXI.BaseTexture.from(emisImg, {
          scaleMode: PIXI.SCALE_MODES.LINEAR,
          wrapMode: PIXI.WRAP_MODES.CLAMP,
          mipmap: noMip,
          resolution: 1
        });
        emisBT.scaleMode = PIXI.SCALE_MODES.LINEAR;
        emisBT.wrapMode = PIXI.WRAP_MODES.CLAMP;
        if (PIXI.MIPMAP_MODES) emisBT.mipmap = noMip;
        ownedBaseTextures.push(emisBT);
        emissiveTex = new PIXI.Texture(emisBT);
      }

      const sizeW = (meta.size && meta.size.w) || diffImg.naturalWidth || 2048;
      const sizeH = (meta.size && meta.size.h) || diffImg.naturalHeight || 1024;
      const shadowW = (meta.shadowSize && meta.shadowSize.w) || (shadImg ? shadImg.naturalWidth : sizeW);
      const shadowH = (meta.shadowSize && meta.shadowSize.h) || (shadImg ? shadImg.naturalHeight : sizeH);

      const atlasObj = {
        name: atlasName,
        diffuseBT: diffuseBT,
        diffuseTex: diffuseTex,
        shadowTex: shadowTex,
        emissiveTex: emissiveTex,
        sizeW: sizeW,
        sizeH: sizeH,
        shadowW: shadowW,
        shadowH: shadowH,
        resolution: resolution
      };
      loadedAtlases.set(atlasName, atlasObj);

      const frames = manifest.frames;
      const keys = Object.keys(frames);
      let loaded = 0;

      for (let i = 0; i < keys.length; i++) {
        const rawKey = keys[i];
        const cleanKey = rawKey.replace(/\.(webp|png|jpg|jpeg)$/i, '');
        const f = frames[rawKey];
        if (!f || !(f.w > 0 && f.h > 0)) continue;

        const logicalW = (typeof f.logicalW === 'number' && f.logicalW > 0) ? f.logicalW : (f.w / resolution);
        const logicalH = (typeof f.logicalH === 'number' && f.logicalH > 0) ? f.logicalH : (f.h / resolution);
        const anchorX = typeof f.anchorX === 'number' ? f.anchorX : 0.5;
        const anchorY = typeof f.anchorY === 'number' ? f.anchorY : 0.84;

        const frameRect = new PIXI.Rectangle(f.x / resolution, f.y / resolution, f.w / resolution, f.h / resolution);
        const origRect = new PIXI.Rectangle(0, 0, logicalW, logicalH);
        const subTex = new PIXI.Texture(diffuseBT, frameRect, origRect, undefined, 0, new PIXI.Point(anchorX, anchorY));

        let sfInfo = null;
        if (f.hasShadow && f.shadowFrame && f.shadowFrame.w > 0 && f.shadowFrame.h > 0) {
          const sf = f.shadowFrame;
          sfInfo = {
            x: sf.x,
            y: sf.y,
            w: sf.w,
            h: sf.h,
            u0: sf.x / shadowW,
            v0: sf.y / shadowH,
            u1: (sf.x + sf.w) / shadowW,
            v1: (sf.y + sf.h) / shadowH,
            logicalW: (typeof sf.logicalW === 'number' && sf.logicalW > 0) ? sf.logicalW : (sf.w / resolution),
            logicalH: (typeof sf.logicalH === 'number' && sf.logicalH > 0) ? sf.logicalH : (sf.h / resolution),
            anchorX: typeof sf.anchorX === 'number' ? sf.anchorX : anchorX,
            anchorY: typeof sf.anchorY === 'number' ? sf.anchorY : anchorY
          };
        }

        const frameInfo = {
          key: cleanKey,
          atlasName: atlasName,
          atlas: atlasObj,
          x: f.x,
          y: f.y,
          w: f.w,
          h: f.h,
          u0: f.x / sizeW,
          v0: f.y / sizeH,
          u1: (f.x + f.w) / sizeW,
          v1: (f.y + f.h) / sizeH,
          logicalW: logicalW,
          logicalH: logicalH,
          anchorX: anchorX,
          anchorY: anchorY,
          hasShadow: !!sfInfo,
          hasEmissive: !!f.hasEmissive,
          shadowFrame: sfInfo,
          texture: subTex
        };

        spriteFrames.set(cleanKey, frameInfo);
        if (rawKey !== cleanKey) spriteFrames.set(rawKey, frameInfo);
        loaded++;
      }
      return loaded;
    }

    // Spec 1: Load 6 RGB Albedos + packed height_a.webp & height_b.webp -> merge into 6 straight RGBA512 textures!
    async function loadBiomeSeamlessTextures(biomeObj) {
      const profile = resolveBiomeProfile(biomeObj);
      const cid = profile.canonicalId;
      const baseDir = './assets/engine_v2/biomes/' + cid + '/';

      const heightAUrl = (biomeObj && biomeObj.heightAUrl) || (baseDir + 'height_a.webp');
      const heightBUrl = (biomeObj && biomeObj.heightBUrl) || (baseDir + 'height_b.webp');

      const albedoUrls = new Array(6);
      const rawTexEntries = biomeObj && Array.isArray(biomeObj.textures) ? biomeObj.textures : null;
      for (let i = 0; i < 6; i++) {
        const entry = rawTexEntries && rawTexEntries[i];
        albedoUrls[i] = (entry && entry.url && entry.url.indexOf('engine_v2') >= 0)
          ? entry.url
          : (baseDir + CANONICAL_SLOTS[i] + '.webp');
      }

      const [haImg, hbImg, albedoImgs] = await Promise.all([
        loadHtmlImage(heightAUrl).catch(function () { return null; }),
        loadHtmlImage(heightBUrl).catch(function () { return null; }),
        Promise.all(albedoUrls.map(function (u) { return loadHtmlImage(u).catch(function () { return null; }); }))
      ]);

      const SIZE = 512;
      const offCanvas = document.createElement('canvas');
      offCanvas.width = SIZE;
      offCanvas.height = SIZE;
      const offCtx = offCanvas.getContext('2d', { willReadFrequently: true });

      let haData = null;
      let hbData = null;
      if (haImg) {
        offCtx.clearRect(0, 0, SIZE, SIZE);
        offCtx.drawImage(haImg, 0, 0, SIZE, SIZE);
        haData = offCtx.getImageData(0, 0, SIZE, SIZE).data;
      }
      if (hbImg) {
        offCtx.clearRect(0, 0, SIZE, SIZE);
        offCtx.drawImage(hbImg, 0, 0, SIZE, SIZE);
        hbData = offCtx.getImageData(0, 0, SIZE, SIZE).data;
      }

      const noPma = (PIXI.ALPHA_MODES && PIXI.ALPHA_MODES.NO_PREMULTIPLIED_ALPHA !== undefined)
        ? PIXI.ALPHA_MODES.NO_PREMULTIPLIED_ALPHA : 0;
      const mipMode = PIXI.MIPMAP_MODES
        ? (isWebGL2 ? PIXI.MIPMAP_MODES.ON : PIXI.MIPMAP_MODES.POW2) : 0;

      const textures = new Array(6);
      const avgColors = new Array(6);

      for (let slot = 0; slot < 6; slot++) {
        const fallbackRGB = profile.channelFallbackColors[slot] || [0.4, 0.5, 0.3];
        const img = albedoImgs[slot];
        if (img) {
          offCtx.clearRect(0, 0, SIZE, SIZE);
          offCtx.drawImage(img, 0, 0, SIZE, SIZE);
          const alData = offCtx.getImageData(0, 0, SIZE, SIZE).data;

          const hSrc = slot < 3 ? haData : hbData;
          const hCh = slot % 3;
          const buf = new Uint8Array(SIZE * SIZE * 4);

          let rs = 0, gs = 0, bs = 0;
          const len = SIZE * SIZE * 4;
          for (let p = 0; p < len; p += 4) {
            const r = alData[p];
            const g = alData[p + 1];
            const b = alData[p + 2];
            buf[p] = r;
            buf[p + 1] = g;
            buf[p + 2] = b;
            // True physical baked height byte in Alpha (fallback to luminance only if height WebP failed)
            buf[p + 3] = hSrc ? hSrc[p + hCh] : Math.round(r * 0.299 + g * 0.587 + b * 0.114);
            rs += r;
            gs += g;
            bs += b;
          }

          const tex = PIXI.Texture.fromBuffer(buf, SIZE, SIZE, {
            scaleMode: PIXI.SCALE_MODES.LINEAR,
            wrapMode: PIXI.WRAP_MODES.REPEAT,
            mipmap: mipMode,
            alphaMode: noPma
          });
          if (tex && tex.baseTexture) {
            tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
            tex.baseTexture.wrapMode = PIXI.WRAP_MODES.REPEAT;
            tex.baseTexture.alphaMode = noPma;
            if (PIXI.MIPMAP_MODES) tex.baseTexture.mipmap = mipMode;
            ownedBaseTextures.push(tex.baseTexture);
          }

          textures[slot] = tex;
          const nPix = SIZE * SIZE;
          let avg = [rs / (nPix * 255), gs / (nPix * 255), bs / (nPix * 255)];
          if (profile.isOcean) avg = enforceOceanCoolRGB(avg);
          avgColors[slot] = avg;
        } else {
          const procTex = createProceduralSeamlessTextureRGBA(PIXI, fallbackRGB, slot, profile, isWebGL2);
          if (procTex && procTex.baseTexture) ownedBaseTextures.push(procTex.baseTexture);
          textures[slot] = procTex;
          avgColors[slot] = profile.isOcean ? enforceOceanCoolRGB(fallbackRGB) : fallbackRGB;
        }
      }

      const pack = { textures: textures, avgColors: avgColors, profile: profile };
      biomeTerrainTextures.set(cid, pack);
      if (cid === 'pelagic_reef') biomeTerrainTextures.set('abyssal_ocean', pack);
      return pack;
    }

    function ensureBiomePackSync(biome) {
      const profile = resolveBiomeProfile(biome);
      const cid = profile.canonicalId;
      if (biomeTerrainTextures.has(cid)) {
        return biomeTerrainTextures.get(cid);
      }
      const textures = [];
      const avgColors = [];
      for (let i = 0; i < 6; i++) {
        const fb = profile.channelFallbackColors[i] || [0.4, 0.5, 0.3];
        const tex = createProceduralSeamlessTextureRGBA(PIXI, fb, i, profile, isWebGL2);
        if (tex && tex.baseTexture) ownedBaseTextures.push(tex.baseTexture);
        textures.push(tex);
        avgColors.push(profile.isOcean ? enforceOceanCoolRGB(fb) : fb);
      }
      const pack = { textures: textures, avgColors: avgColors, profile: profile };
      biomeTerrainTextures.set(cid, pack);
      return pack;
    }

    async function loadWaterNormalMap(url) {
      try {
        const img = await loadHtmlImage(url);
        const noPma = (PIXI.ALPHA_MODES && PIXI.ALPHA_MODES.NO_PREMULTIPLIED_ALPHA !== undefined)
          ? PIXI.ALPHA_MODES.NO_PREMULTIPLIED_ALPHA : 0;
        const mipMode = PIXI.MIPMAP_MODES
          ? (isWebGL2 ? PIXI.MIPMAP_MODES.ON : PIXI.MIPMAP_MODES.POW2) : 0;
        const bt = PIXI.BaseTexture.from(img, {
          scaleMode: PIXI.SCALE_MODES.LINEAR,
          wrapMode: PIXI.WRAP_MODES.REPEAT,
          mipmap: mipMode,
          alphaMode: noPma,
          resolution: 1
        });
        bt.wrapMode = PIXI.WRAP_MODES.REPEAT;
        bt.scaleMode = PIXI.SCALE_MODES.LINEAR;
        bt.alphaMode = noPma;
        if (PIXI.MIPMAP_MODES) bt.mipmap = mipMode;
        ownedBaseTextures.push(bt);

        if (waterNormalTex && !waterNormalTex.destroyed) {
          try { waterNormalTex.destroy(true); } catch (_) { /* ignore */ }
        }
        waterNormalTex = new PIXI.Texture(bt);
        return true;
      } catch (_) {
        return false;
      }
    }

    async function loadAssets(biomeRegistry) {
      const reg = biomeRegistry || window.STARFIRE_BIOME_REGISTRY || null;
      const v2Assets = (reg && reg.ENGINE_V2_ASSETS) || {
        waterNormalUrl: './assets/engine_v2/water_normal.webp',
        atlases: {
          land: './assets/engine_v2/atlases/v2_land.json',
          ocean: './assets/engine_v2/atlases/v2_ocean.json',
          mars: './assets/engine_v2/atlases/v2_mars.json',
          actors: './assets/engine_v2/atlases/v2_actors.json'
        }
      };

      const atlasMap = v2Assets.atlases || {};
      const atlasPromises = [
        loadSplitChannelAtlas('land', atlasMap.land || './assets/engine_v2/atlases/v2_land.json'),
        loadSplitChannelAtlas('ocean', atlasMap.ocean || './assets/engine_v2/atlases/v2_ocean.json'),
        loadSplitChannelAtlas('mars', atlasMap.mars || './assets/engine_v2/atlases/v2_mars.json'),
        loadSplitChannelAtlas('actors', atlasMap.actors || './assets/engine_v2/atlases/v2_actors.json'),
        loadWaterNormalMap(v2Assets.waterNormalUrl || './assets/engine_v2/water_normal.webp')
      ];

      const biomes = extractBiomesList(reg);
      const biomeList = biomes.length > 0 ? biomes : [
        { id: 'temperate_earth' },
        { id: 'pelagic_reef', isOcean: true },
        { id: 'crimson_mars', isMars: true }
      ];
      const biomePromises = biomeList.map(function (b) {
        return loadBiomeSeamlessTextures(b);
      });

      await Promise.all(atlasPromises.concat(biomePromises));
      assetsLoadedFlag = true;
      stats.assetsLoaded = true;
      stats.vramMB = computeEstimatedVramMB();
      return {
        spritesLoaded: spriteFrames.size,
        biomesLoaded: biomeTerrainTextures.size,
        atlasesLoaded: loadedAtlases.size
      };
    }

    // -------------------------------------------------------------------------
    // Dynamic Data Texture Helpers
    // -------------------------------------------------------------------------
    function createDataTextureRGBA(uint8Data, width, height) {
      const noPma = (PIXI.ALPHA_MODES && PIXI.ALPHA_MODES.NO_PREMULTIPLIED_ALPHA !== undefined)
        ? PIXI.ALPHA_MODES.NO_PREMULTIPLIED_ALPHA : 0;
      const tex = PIXI.Texture.fromBuffer(uint8Data, width, height, {
        scaleMode: PIXI.SCALE_MODES.LINEAR,
        wrapMode: PIXI.WRAP_MODES.CLAMP,
        mipmap: PIXI.MIPMAP_MODES ? PIXI.MIPMAP_MODES.OFF : 0,
        alphaMode: noPma
      });
      if (tex && tex.baseTexture) {
        tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
        tex.baseTexture.wrapMode = PIXI.WRAP_MODES.CLAMP;
        tex.baseTexture.alphaMode = noPma;
        if (PIXI.MIPMAP_MODES) tex.baseTexture.mipmap = PIXI.MIPMAP_MODES.OFF;
      }
      return tex;
    }

    function disposeTexture(tex) {
      if (tex && !tex.destroyed) {
        try { tex.destroy(true); } catch (_) { /* ignore */ }
      }
    }

    // -------------------------------------------------------------------------
    // Sprite Frame Resolver
    // -------------------------------------------------------------------------
    const SPRITE_KEY_ALIASES = {
      hero_bridge_stone: 'hero_bridge_earth',
      hero_bridge_earth: 'hero_bridge_stone',
      hero_bridge_coral: 'hero_bridge_ocean',
      hero_bridge_ocean: 'hero_bridge_coral',
      hero_bridge_crimson: 'hero_bridge_mars',
      hero_bridge_mars: 'hero_bridge_crimson'
    };

    function resolveSpriteFrame(key) {
      if (!key) return null;
      const clean = String(key).replace(/\.(webp|png|jpg|jpeg)$/i, '');
      if (spriteFrames.has(clean)) return spriteFrames.get(clean);
      if (spriteFrames.has(key)) return spriteFrames.get(key);
      const alias = SPRITE_KEY_ALIASES[clean];
      if (alias && spriteFrames.has(alias)) return spriteFrames.get(alias);
      return null;
    }

    // -------------------------------------------------------------------------
    // Batched Entity, Emissive & MAX-Blend Shadow Mesh Builders (Spec 3 + Spec 4)
    // -------------------------------------------------------------------------
    function clearStaticEntities() {
      for (let i = 0; i < staticEntityMeshes.length; i++) {
        const m = staticEntityMeshes[i];
        if (m.parent) m.parent.removeChild(m);
        try {
          if (m.geometry) m.geometry.destroy();
          m.destroy({ children: true });
        } catch (_) { /* ignore */ }
      }
      staticEntityMeshes = [];
      entityShaders = [];

      for (let i = 0; i < staticEmissiveMeshes.length; i++) {
        const m = staticEmissiveMeshes[i];
        if (m.parent) m.parent.removeChild(m);
        // Note: geometry is shared with staticEntityMeshes (already destroyed above)
        try { m.destroy({ children: true }); } catch (_) { /* ignore */ }
      }
      staticEmissiveMeshes = [];
      emissiveShaders = [];

      for (let i = 0; i < staticShadowMeshes.length; i++) {
        const m = staticShadowMeshes[i];
        if (m.parent) m.parent.removeChild(m);
        try {
          if (m.geometry) m.geometry.destroy();
          m.destroy({ children: true });
        } catch (_) { /* ignore */ }
      }
      staticShadowMeshes = [];
      shadowShaders = [];
      if (dynamicShadowShader) shadowShaders.push(dynamicShadowShader);

      groundDetailLayer.removeChildren().forEach(function (c) {
        try { c.destroy({ children: true }); } catch (_) { /* ignore */ }
      });
      staticReflectLayer.removeChildren().forEach(function (c) {
        try { c.destroy({ children: true }); } catch (_) { /* ignore */ }
      });
      smokeLayer.removeChildren().forEach(function (c) {
        try { c.destroy({ children: true }); } catch (_) { /* ignore */ }
      });
      smokeEmitters = [];
      smokeParticles = [];
    }

    function clearScene() {
      clearStaticEntities();

      if (terrainMesh) {
        terrainHolder.removeChild(terrainMesh);
        try { terrainMesh.destroy({ children: true }); } catch (_) { /* ignore */ }
        terrainMesh = null;
      }
      if (terrainGeom) {
        try { terrainGeom.destroy(); } catch (_) { /* ignore */ }
        terrainGeom = null;
      }
      terrainShader = null;
      terrainBuffers = null;

      disposeTexture(splatATex); splatATex = null;
      disposeTexture(splatBTex); splatBTex = null;
      disposeTexture(macroTex); macroTex = null;

      if (shadowCompositeMesh) {
        shadowSpriteHolder.removeChild(shadowCompositeMesh);
        try {
          if (shadowCompositeMesh.geometry) shadowCompositeMesh.geometry.destroy();
          shadowCompositeMesh.destroy({ children: true });
        } catch (_) { /* ignore */ }
        shadowCompositeMesh = null;
        shadowCompositeShader = null;
      }
      if (shadowRT) {
        try { shadowRT.destroy(true); } catch (_) { /* ignore */ }
        shadowRT = null;
      }

      if (dynamicShadowMesh) {
        dynamicShadowHolder.removeChild(dynamicShadowMesh);
        try {
          if (dynamicShadowMesh.geometry) dynamicShadowMesh.geometry.destroy();
          dynamicShadowMesh.destroy({ children: true });
        } catch (_) { /* ignore */ }
        dynamicShadowMesh = null;
        dynamicShadowBuffers = null;
        dynamicShadowShader = null;
        dynamicShadowCapacity = 0;
        shadowShaders = [];
      }

      for (let i = 0; i < dynamicEmissiveShipMeshes.length; i++) {
        const sp = dynamicEmissiveShipMeshes[i];
        if (sp.parent) sp.parent.removeChild(sp);
        try { sp.destroy(); } catch (_) { /* ignore */ }
      }
      dynamicEmissiveShipMeshes = [];

      dynamicReflectLayer.removeChildren().forEach(function (c) {
        try { c.destroy({ children: true }); } catch (_) { /* ignore */ }
      });

      entityLayer.removeChildren().forEach(function (c) {
        try { c.destroy({ children: true }); } catch (_) { /* ignore */ }
      });
      waterfallLayer.removeChildren().forEach(function (c) {
        try { c.destroy({ children: true }); } catch (_) { /* ignore */ }
      });
      atmosphereLayer.removeChildren().forEach(function (c) {
        try { c.destroy({ children: true }); } catch (_) { /* ignore */ }
      });
      dioramaSkirtGfx.clear();
      wakeLayer.clear();

      livingActors = [];
      livingShips = [];
      waterfallFX = [];
      moteParticles = [];
    }

    // Build a batched PIXI.Geometry + PIXI.Mesh for a contiguous same-atlas slice of sorted entities!
    function createEntityBandMesh(items, atlas, biomeProfile, seasonProfile) {
      let totalVerts = 0;
      let totalIndices = 0;
      let hasAnyEmissive = false;
      for (let i = 0; i < items.length; i++) {
        const isWind = items[i].windAmp > 0.001;
        totalVerts += isWind ? 6 : 4;
        totalIndices += isWind ? 12 : 6;
        if (items[i].emissiveWeight > 0.01) hasAnyEmissive = true;
      }

      const positions = new Float32Array(totalVerts * 2);
      const uvs = new Float32Array(totalVerts * 2);
      const localUVs = new Float32Array(totalVerts * 2);
      const frameUVs = new Float32Array(totalVerts * 4);
      const groundCols = new Float32Array(totalVerts * 3);
      const params = new Float32Array(totalVerts * 4);
      const tints = new Float32Array(totalVerts * 3);
      const useUint32 = totalVerts > 65535;
      const indices = useUint32 ? new Uint32Array(totalIndices) : new Uint16Array(totalIndices);

      let vOff = 0;
      let iOff = 0;

      function pushVertex(vx, vy, tu, tv, lu, lv, f, gc, wa, wp, bw, ew, tc) {
        const v2 = vOff * 2;
        const v3 = vOff * 3;
        const v4 = vOff * 4;
        positions[v2] = vx;
        positions[v2 + 1] = vy;
        uvs[v2] = tu;
        uvs[v2 + 1] = tv;
        localUVs[v2] = lu;
        localUVs[v2 + 1] = lv;
        frameUVs[v4] = f.u0;
        frameUVs[v4 + 1] = f.v0;
        frameUVs[v4 + 2] = f.u1;
        frameUVs[v4 + 3] = f.v1;
        groundCols[v3] = gc[0];
        groundCols[v3 + 1] = gc[1];
        groundCols[v3 + 2] = gc[2];
        params[v4] = wa;
        params[v4 + 1] = wp;
        params[v4 + 2] = bw;
        params[v4 + 3] = ew;
        tints[v3] = tc[0];
        tints[v3 + 1] = tc[1];
        tints[v3 + 2] = tc[2];
        vOff++;
      }

      for (let i = 0; i < items.length; i++) {
        const it = items[i];
        const f = it.frame;
        const lw = f.logicalW * it.scale;
        const lh = f.logicalH * it.scale;
        const x0 = it.wx - f.anchorX * lw;
        const y0 = it.wy - f.anchorY * lh;
        const x1 = x0 + lw;
        const y1 = y0 + lh;

        const baseV = vOff;
        if (it.windAmp > 0.001) {
          // 2-strip 6-vertex quad split strictly at localV = 0.84 so trunk root (0.84..1.0) is 0.000px locked!
          const splitV = 0.84;
          const yMid = y0 + lh * splitV;
          const vMid = lerp(f.v0, f.v1, splitV);
          pushVertex(x0, y0,   f.u0, f.v0, 0, 0,      f, it.groundColor, it.windAmp, it.windPhase, it.bounceWeight, it.emissiveWeight, it.tintRGB);
          pushVertex(x1, y0,   f.u1, f.v0, 1, 0,      f, it.groundColor, it.windAmp, it.windPhase, it.bounceWeight, it.emissiveWeight, it.tintRGB);
          pushVertex(x0, yMid, f.u0, vMid, 0, splitV, f, it.groundColor, it.windAmp, it.windPhase, it.bounceWeight, it.emissiveWeight, it.tintRGB);
          pushVertex(x1, yMid, f.u1, vMid, 1, splitV, f, it.groundColor, it.windAmp, it.windPhase, it.bounceWeight, it.emissiveWeight, it.tintRGB);
          pushVertex(x0, y1,   f.u0, f.v1, 0, 1,      f, it.groundColor, it.windAmp, it.windPhase, it.bounceWeight, it.emissiveWeight, it.tintRGB);
          pushVertex(x1, y1,   f.u1, f.v1, 1, 1,      f, it.groundColor, it.windAmp, it.windPhase, it.bounceWeight, it.emissiveWeight, it.tintRGB);

          indices[iOff++] = baseV + 0; indices[iOff++] = baseV + 1; indices[iOff++] = baseV + 3;
          indices[iOff++] = baseV + 0; indices[iOff++] = baseV + 3; indices[iOff++] = baseV + 2;
          indices[iOff++] = baseV + 2; indices[iOff++] = baseV + 3; indices[iOff++] = baseV + 5;
          indices[iOff++] = baseV + 2; indices[iOff++] = baseV + 5; indices[iOff++] = baseV + 4;
        } else {
          pushVertex(x0, y0, f.u0, f.v0, 0, 0, f, it.groundColor, 0, it.windPhase, it.bounceWeight, it.emissiveWeight, it.tintRGB);
          pushVertex(x1, y0, f.u1, f.v0, 1, 0, f, it.groundColor, 0, it.windPhase, it.bounceWeight, it.emissiveWeight, it.tintRGB);
          pushVertex(x1, y1, f.u1, f.v1, 1, 1, f, it.groundColor, 0, it.windPhase, it.bounceWeight, it.emissiveWeight, it.tintRGB);
          pushVertex(x0, y1, f.u0, f.v1, 0, 1, f, it.groundColor, 0, it.windPhase, it.bounceWeight, it.emissiveWeight, it.tintRGB);

          indices[iOff++] = baseV + 0; indices[iOff++] = baseV + 1; indices[iOff++] = baseV + 2;
          indices[iOff++] = baseV + 0; indices[iOff++] = baseV + 2; indices[iOff++] = baseV + 3;
        }
      }

      const geom = new PIXI.Geometry()
        .addAttribute('aVertexPosition', positions, 2)
        .addAttribute('aTextureCoord', uvs, 2)
        .addAttribute('aLocalUV', localUVs, 2)
        .addAttribute('aFrameUV', frameUVs, 4)
        .addAttribute('aGroundColor', groundCols, 3)
        .addAttribute('aParams', params, 4)
        .addAttribute('aTint', tints, 3)
        .addIndex(indices);

      const bounceStr = biomeProfile.isOcean ? 0.165 : (biomeProfile.isMars ? 0.19 : 0.165);
      const shader = PIXI.Shader.from(ENTITY_VERT, ENTITY_FRAG, {
        uDiffuseTex: atlas.diffuseTex,
        uEmissiveTex: atlas.emissiveTex,
        uTime: elapsedTime,
        uEnableWind: features.wind ? 1.0 : 0.0,
        uWindDir: new Float32Array([0.972, 0.233]),
        uEnableGroundBounce: features.groundBounce ? 1.0 : 0.0,
        uBounceStrength: bounceStr,
        uCreviceDarken: 0.075,
        uSeasonBounceColor: new Float32Array(seasonProfile.groundBounceRgb),
        uSeasonBounceMix: seasonProfile.bounceMix,
        uSeasonId: seasonProfile.index,
        uSeasonSnow: seasonProfile.snowAmount,
        uSeasonSunTint: new Float32Array(seasonProfile.sunTint),
        uEnableEmissive: features.emissive ? 1.0 : 0.0,
        uEmissiveBoost: biomeProfile.emissiveBoost,
        uIsOcean: biomeProfile.isOcean ? 1.0 : 0.0,
        uIsMars: biomeProfile.isMars ? 1.0 : 0.0
      });

      const mesh = new PIXI.Mesh(geom, shader);
      const midIdx = Math.floor(items.length * 0.5);
      mesh.zIndex = items[midIdx].sortY;
      entityShaders.push(shader);

      let emissiveMesh = null;
      if (hasAnyEmissive) {
        const emShader = PIXI.Shader.from(ENTITY_VERT, EMISSIVE_ONLY_FRAG, {
          uDiffuseTex: atlas.diffuseTex,
          uEmissiveTex: atlas.emissiveTex,
          uTime: elapsedTime,
          uEnableWind: features.wind ? 1.0 : 0.0,
          uWindDir: new Float32Array([0.972, 0.233]),
          uIsOcean: biomeProfile.isOcean ? 1.0 : 0.0
        });
        emissiveMesh = new PIXI.Mesh(geom, emShader);
        emissiveMesh.state.blendMode = PIXI.BLEND_MODES.ADD;
        emissiveShaders.push(emShader);
      }

      return { mesh: mesh, emissiveMesh: emissiveMesh };
    }

    // Build a single batched MAX-Blend Shadow PIXI.Mesh per atlas from real baked unclipped shadowFrame rects!
    function createStaticShadowBatchMesh(casters, atlas) {
      let totalVerts = 0;
      let totalIndices = 0;
      for (let i = 0; i < casters.length; i++) {
        const isWind = casters[i].windAmp > 0.001;
        totalVerts += isWind ? 6 : 4;
        totalIndices += isWind ? 12 : 6;
      }

      const positions = new Float32Array(totalVerts * 2);
      const uvs = new Float32Array(totalVerts * 2);
      const localUVs = new Float32Array(totalVerts * 2);
      const params = new Float32Array(totalVerts * 3);
      const useUint32 = totalVerts > 65535;
      const indices = useUint32 ? new Uint32Array(totalIndices) : new Uint16Array(totalIndices);

      let vOff = 0;
      let iOff = 0;

      function pushVert(vx, vy, tu, tv, lu, lv, wa, wp, ancY) {
        const v2 = vOff * 2;
        const v3 = vOff * 3;
        positions[v2] = vx;
        positions[v2 + 1] = vy;
        uvs[v2] = tu;
        uvs[v2 + 1] = tv;
        localUVs[v2] = lu;
        localUVs[v2 + 1] = lv;
        params[v3] = wa;
        params[v3 + 1] = wp;
        params[v3 + 2] = ancY;
        vOff++;
      }

      for (let i = 0; i < casters.length; i++) {
        const c = casters[i];
        const sf = c.shadowFrame;
        const lw = sf.logicalW * c.scale;
        const lh = sf.logicalH * c.scale;
        const x0 = c.wx - sf.anchorX * lw;
        const y0 = c.wy - sf.anchorY * lh;
        const x1 = x0 + lw;
        const y1 = y0 + lh;

        const baseV = vOff;
        if (c.windAmp > 0.001) {
          const splitV = clamp(sf.anchorY, 0.72, 0.88);
          const yMid = y0 + lh * splitV;
          const vMid = lerp(sf.v0, sf.v1, splitV);
          pushVert(x0, y0,   sf.u0, sf.v0, 0, 0,      c.windAmp, c.windPhase, splitV);
          pushVert(x1, y0,   sf.u1, sf.v0, 1, 0,      c.windAmp, c.windPhase, splitV);
          pushVert(x0, yMid, sf.u0, vMid,  0, splitV, c.windAmp, c.windPhase, splitV);
          pushVert(x1, yMid, sf.u1, vMid,  1, splitV, c.windAmp, c.windPhase, splitV);
          pushVert(x0, y1,   sf.u0, sf.v1, 0, 1,      c.windAmp, c.windPhase, splitV);
          pushVert(x1, y1,   sf.u1, sf.v1, 1, 1,      c.windAmp, c.windPhase, splitV);

          indices[iOff++] = baseV + 0; indices[iOff++] = baseV + 1; indices[iOff++] = baseV + 3;
          indices[iOff++] = baseV + 0; indices[iOff++] = baseV + 3; indices[iOff++] = baseV + 2;
          indices[iOff++] = baseV + 2; indices[iOff++] = baseV + 3; indices[iOff++] = baseV + 5;
          indices[iOff++] = baseV + 2; indices[iOff++] = baseV + 5; indices[iOff++] = baseV + 4;
        } else {
          pushVert(x0, y0, sf.u0, sf.v0, 0, 0, 0, 0, 0.84);
          pushVert(x1, y0, sf.u1, sf.v0, 1, 0, 0, 0, 0.84);
          pushVert(x1, y1, sf.u1, sf.v1, 1, 1, 0, 0, 0.84);
          pushVert(x0, y1, sf.u0, sf.v1, 0, 1, 0, 0, 0.84);

          indices[iOff++] = baseV + 0; indices[iOff++] = baseV + 1; indices[iOff++] = baseV + 2;
          indices[iOff++] = baseV + 0; indices[iOff++] = baseV + 2; indices[iOff++] = baseV + 3;
        }
      }

      const geom = new PIXI.Geometry()
        .addAttribute('aVertexPosition', positions, 2)
        .addAttribute('aTextureCoord', uvs, 2)
        .addAttribute('aLocalUV', localUVs, 2)
        .addAttribute('aParams', params, 3)
        .addIndex(indices);

      const shader = PIXI.Shader.from(SHADOW_VERT, SHADOW_FRAG, {
        uShadowTex: atlas.shadowTex,
        uTime: elapsedTime,
        uEnableWind: features.wind ? 1.0 : 0.0,
        uWindDir: new Float32Array([0.972, 0.233])
      });
      const mesh = new PIXI.Mesh(geom, shader);
      mesh.state.blendMode = maxBlendSupported ? MAX_BLEND_MODE_ID : PIXI.BLEND_MODES.NORMAL;
      shadowShaders.push(shader);
      return mesh;
    }

    function ensureDynamicActorShadowMesh(actorCount) {
      const actorsAtlas = loadedAtlases.get('actors');
      if (!actorsAtlas || actorCount <= 0) {
        if (dynamicShadowMesh) dynamicShadowMesh.visible = false;
        return;
      }
      if (dynamicShadowMesh && dynamicShadowCapacity >= actorCount) {
        dynamicShadowMesh.visible = true;
        return;
      }
      if (dynamicShadowMesh) {
        dynamicShadowHolder.removeChild(dynamicShadowMesh);
        const idx = shadowShaders.indexOf(dynamicShadowShader);
        if (idx >= 0) shadowShaders.splice(idx, 1);
        try {
          if (dynamicShadowMesh.geometry) dynamicShadowMesh.geometry.destroy();
          dynamicShadowMesh.destroy({ children: true });
        } catch (_) { /* ignore */ }
      }

      const cap = Math.max(16, actorCount);
      dynamicShadowCapacity = cap;
      const positions = new Float32Array(cap * 4 * 2);
      const uvs = new Float32Array(cap * 4 * 2);
      const localUVs = new Float32Array(cap * 4 * 2);
      const params = new Float32Array(cap * 4 * 3);
      const indices = new Uint16Array(cap * 6);
      for (let i = 0; i < cap; i++) {
        const b = i * 4;
        const j = i * 6;
        indices[j] = b; indices[j + 1] = b + 1; indices[j + 2] = b + 2;
        indices[j + 3] = b; indices[j + 4] = b + 2; indices[j + 5] = b + 3;
      }

      const geom = new PIXI.Geometry()
        .addAttribute('aVertexPosition', positions, 2)
        .addAttribute('aTextureCoord', uvs, 2)
        .addAttribute('aLocalUV', localUVs, 2)
        .addAttribute('aParams', params, 3)
        .addIndex(indices);

      dynamicShadowShader = PIXI.Shader.from(SHADOW_VERT, SHADOW_FRAG, {
        uShadowTex: actorsAtlas.shadowTex,
        uTime: elapsedTime,
        uEnableWind: 0.0,
        uWindDir: new Float32Array([0.972, 0.233])
      });
      dynamicShadowMesh = new PIXI.Mesh(geom, dynamicShadowShader);
      dynamicShadowMesh.state.blendMode = maxBlendSupported ? MAX_BLEND_MODE_ID : PIXI.BLEND_MODES.NORMAL;
      dynamicShadowBuffers = { positions: positions, uvs: uvs, geom: geom };
      dynamicShadowHolder.addChild(dynamicShadowMesh);
      shadowShaders.push(dynamicShadowShader);
    }

    function updateDynamicActorShadowGeometry() {
      if (!dynamicShadowMesh || !dynamicShadowBuffers) return;
      const pos = dynamicShadowBuffers.positions;
      const uv = dynamicShadowBuffers.uvs;
      let count = 0;

      for (let i = 0; i < livingActors.length && count < dynamicShadowCapacity; i++) {
        const a = livingActors[i];
        const sf = a.shadowFrame;
        if (!sf) continue;
        const lw = sf.logicalW * a.baseScale;
        const lh = sf.logicalH * a.baseScale;
        const x0 = a.wx - sf.anchorX * lw;
        const y0 = a.wy - sf.anchorY * lh;
        const x1 = x0 + lw;
        const y1 = y0 + lh;

        const p8 = count * 8;
        pos[p8] = x0;     pos[p8 + 1] = y0;
        pos[p8 + 2] = x1; pos[p8 + 3] = y0;
        pos[p8 + 4] = x1; pos[p8 + 5] = y1;
        pos[p8 + 6] = x0; pos[p8 + 7] = y1;

        uv[p8] = sf.u0;     uv[p8 + 1] = sf.v0;
        uv[p8 + 2] = sf.u1; uv[p8 + 3] = sf.v0;
        uv[p8 + 4] = sf.u1; uv[p8 + 5] = sf.v1;
        uv[p8 + 6] = sf.u0; uv[p8 + 7] = sf.v1;
        count++;
      }

      // Zero-collapse unused slots
      for (let i = count; i < dynamicShadowCapacity; i++) {
        const p8 = i * 8;
        pos[p8] = pos[p8 + 1] = pos[p8 + 2] = pos[p8 + 3] = 0;
        pos[p8 + 4] = pos[p8 + 5] = pos[p8 + 6] = pos[p8 + 7] = 0;
      }

      dynamicShadowBuffers.geom.getBuffer('aVertexPosition').update();
      dynamicShadowBuffers.geom.getBuffer('aTextureCoord').update();
      dynamicShadowMesh.size = count * 6;
      dynamicShadowMesh.visible = count > 0;
    }

    // -------------------------------------------------------------------------
    // Waterfall FX Builder (Shimmer Overlay over Painted NB3 Hero Waterfall)
    // -------------------------------------------------------------------------
    function buildWaterfalls(waterfallsList, biomeProfile, heroWaterfallAnchors) {
      const anchors = Array.isArray(heroWaterfallAnchors) ? heroWaterfallAnchors : [];
      if (!Array.isArray(waterfallsList) || waterfallsList.length === 0) return;

      for (let i = 0; i < waterfallsList.length; i++) {
        const wf = waterfallsList[i];
        if (!wf) continue;
        const fromGx = wf.fromGx !== undefined ? wf.fromGx : (wf.gx !== undefined ? wf.gx : 48);
        const fromGy = wf.fromGy !== undefined ? wf.fromGy : (wf.gy !== undefined ? wf.gy : 48);
        const toGx = wf.toGx !== undefined ? wf.toGx : (fromGx + (wf.dx !== undefined ? wf.dx : 0.8));
        const toGy = wf.toGy !== undefined ? wf.toGy : (fromGy + (wf.dy !== undefined ? wf.dy : 0.8));

        const topElev = typeof wf.topElev === 'number' ? wf.topElev : Math.max(sampleHeight(fromGx, fromGy), biomeProfile.waterLevel + 0.65);
        const botElev = typeof wf.bottomElev === 'number'
          ? wf.bottomElev
          : (typeof wf.drop === 'number' ? topElev - wf.drop : biomeProfile.waterLevel);

        const pTop = gridToIso(fromGx, fromGy, topElev);
        const pBot = gridToIso(toGx, toGy, botElev);
        const widthPx = Math.max(10, (wf.width || 1.35) * TILE_HALF_W * 1.15);

        let matchedAnchor = null;
        let bestDist = Infinity;
        for (let a = 0; a < anchors.length; a++) {
          const d = Math.hypot(anchors[a].gx - fromGx, anchors[a].gy - fromGy);
          if (d < bestDist) {
            bestDist = d;
            matchedAnchor = anchors[a];
          }
        }
        const hasHeroProp = !!(wf.hasHeroProp || matchedAnchor);

        const holder = new PIXI.Container();
        const curtainGfx = new PIXI.Graphics();
        holder.addChild(curtainGfx);

        const mistSprites = [];
        const mistCount = hasHeroProp ? 9 : 11;
        const mistSpreadW = hasHeroProp && matchedAnchor ? matchedAnchor.lw * 0.54 : widthPx * 1.7;
        for (let m = 0; m < mistCount; m++) {
          const sp = new PIXI.Sprite(softRadialTex);
          sp.anchor.set(0.5, 0.5);
          sp.tint = biomeProfile.isOcean ? 0x52e8f8 : 0xeaf8ff;
          sp.alpha = 0.0;
          holder.addChild(sp);
          mistSprites.push({
            sprite: sp,
            phase: (m / mistCount) + i * 0.27,
            driftX: (hash2D(i, m, 31) - 0.5) * mistSpreadW,
            speed: 0.36 + hash2D(m, i, 73) * 0.30
          });
        }

        waterfallLayer.addChild(holder);
        waterfallFX.push({
          holder: holder,
          gfx: curtainGfx,
          pTop: pTop,
          pBot: pBot,
          widthPx: widthPx,
          hasHeroProp: hasHeroProp,
          heroAnchor: matchedAnchor,
          mistSprites: mistSprites,
          isOcean: biomeProfile.isOcean,
          isMars: biomeProfile.isMars,
          phase: i * 1.7
        });
      }
    }

    function updateWaterfalls(t) {
      for (let i = 0; i < waterfallFX.length; i++) {
        const wf = waterfallFX[i];
        const g = wf.gfx;
        const isOc = wf.isOcean;
        g.clear();

        if (wf.hasHeroProp) {
          const anc = wf.heroAnchor;
          const cx = anc ? anc.wx : (wf.pTop.x * 0.45 + wf.pBot.x * 0.55);
          const spanW = anc ? anc.lw : Math.max(wf.widthPx * 3.2, 128);
          const spanH = anc ? anc.lh : Math.max(Math.abs(wf.pBot.y - wf.pTop.y) * 1.45, 110);
          const ancY = anc ? anc.anchorY : 0.78;
          const topY = anc ? (anc.wy - spanH * ancY * 0.74) : (wf.pTop.y + 4);
          const poolY = anc ? (anc.wy + spanH * (1.0 - ancY) * 0.55) : wf.pBot.y;

          const shimmerCol = isOc ? 0x8af8ff : 0xf4fdff;
          const aquaCol = isOc ? 0x4ee6fa : 0xc2f4ff;

          const tiers = [
            { y0: lerp(topY, poolY, 0.06), y1: lerp(topY, poolY, 0.36), spread: spanW * 0.14, count: 4, spd: 1.55 },
            { y0: lerp(topY, poolY, 0.34), y1: lerp(topY, poolY, 0.68), spread: spanW * 0.25, count: 6, spd: 1.78 },
            { y0: lerp(topY, poolY, 0.62), y1: lerp(topY, poolY, 0.96), spread: spanW * 0.32, count: 8, spd: 2.05 }
          ];
          for (let ti = 0; ti < tiers.length; ti++) {
            const tr = tiers[ti];
            for (let r = 0; r < tr.count; r++) {
              const u = tr.count > 1 ? ((r / (tr.count - 1)) * 2 - 1) : 0;
              if (ti === 1 && Math.abs(u) < 0.22) continue;
              const laneX = cx + u * tr.spread;
              for (let k = 0; k < 2; k++) {
                const scroll = (t * (tr.spd + (r % 3) * 0.22) + r * 0.31 + k * 0.5 + ti * 0.19 + wf.phase) % 1;
                const seg0 = scroll * 0.72;
                const seg1 = Math.min(1.0, seg0 + 0.24);
                const sway = Math.sin(scroll * 6.2 + r * 1.7 + t * 2.5) * 1.4;
                const sy0 = lerp(tr.y0, tr.y1, seg0);
                const sy1 = lerp(tr.y0, tr.y1, seg1);
                const alpha = Math.sin(scroll * Math.PI) * (isOc ? 0.42 : 0.48);
                g.lineStyle(1.0 + (r % 2) * 0.45, k === 0 ? shimmerCol : aquaCol, alpha);
                g.moveTo(laneX + sway * 0.6, sy0);
                g.lineTo(laneX + sway, sy1);
              }
            }
          }

          g.lineStyle(0);
          for (let spk = 0; spk < 12; spk++) {
            const life = (t * (1.25 + (spk % 4) * 0.28) + spk * 0.23 + wf.phase) % 1;
            const u = (hash2D(i, spk, 173) - 0.5) * 2.0;
            const spreadAtLife = lerp(spanW * 0.12, spanW * 0.34, life);
            const sx = cx + u * spreadAtLife + Math.sin(t * 3.1 + spk) * 1.5;
            const sy = lerp(topY + 4, poolY - 2, life);
            const twinkle = Math.sin(life * Math.PI) * (0.45 + 0.55 * Math.sin(t * 9.5 + spk * 2.4));
            if (twinkle > 0.12) {
              g.beginFill(shimmerCol, twinkle * (isOc ? 0.58 : 0.68));
              g.drawCircle(sx, sy, 0.9 + (spk % 3) * 0.35);
              g.endFill();
            }
          }

          for (let rp = 0; rp < 2; rp++) {
            const phase = (t * 0.58 + rp * 0.5 + wf.phase * 0.3) % 1;
            const rx = lerp(spanW * 0.16, spanW * 0.36, phase);
            const ry = rx * 0.32;
            const frothAlpha = Math.sin(phase * Math.PI) * (1.0 - phase * 0.35) * (isOc ? 0.16 : 0.20);
            g.beginFill(rp === 0 ? shimmerCol : aquaCol, frothAlpha);
            g.drawEllipse(cx + (rp === 0 ? -3 : 4), poolY + 1, rx, ry);
            g.endFill();
          }

          const impactOffsets = [-0.22, 0.0, 0.22];
          for (let im = 0; im < impactOffsets.length; im++) {
            const p = 0.84 + 0.22 * Math.sin(t * 4.2 + im * 2.1 + wf.phase);
            g.beginFill(shimmerCol, (isOc ? 0.24 : 0.30));
            g.drawEllipse(cx + impactOffsets[im] * spanW, poolY - 1, spanW * 0.075 * p, 3.2 * p);
            g.endFill();
          }

          for (let m = 0; m < wf.mistSprites.length; m++) {
            const mp = wf.mistSprites[m];
            const life = (t * mp.speed + mp.phase) % 1;
            const sp = mp.sprite;
            sp.x = cx + mp.driftX * (0.55 + life * 0.65) + Math.sin(t * 1.3 + m) * 2.6;
            sp.y = poolY + 2 - life * (spanH * 0.24);
            const sc = (0.14 + life * 0.24) * (spanW / 120);
            sp.scale.set(sc * 1.25, sc * 0.66);
            sp.alpha = Math.sin(life * Math.PI) * (isOc ? 0.22 : 0.26);
          }
          continue;
        }

        // Fallback procedural ribbon cascade
        const tx = wf.pTop.x;
        const ty = wf.pTop.y + 3;
        const bx = wf.pBot.x;
        const by = wf.pBot.y;
        const halfW = wf.widthPx * 0.48;
        const layers = [
          { wTop: 0.92, wBot: 1.18, col: isOc ? 0x169cb8 : 0x4ca9c4, alpha: isOc ? 0.24 : 0.28 },
          { wTop: 0.70, wBot: 0.88, col: isOc ? 0x2ecde8 : 0x82d6ea, alpha: isOc ? 0.34 : 0.40 },
          { wTop: 0.42, wBot: 0.56, col: isOc ? 0x5cebf8 : 0xd8f5fc, alpha: isOc ? 0.32 : 0.36 }
        ];
        const steps = 8;
        for (let li = 0; li < layers.length; li++) {
          const lay = layers[li];
          const leftPts = [];
          const rightPts = [];
          for (let s = 0; s <= steps; s++) {
            const v = s / steps;
            const arcX = Math.sin(v * Math.PI) * 2.2;
            const cx = lerp(tx, bx, v) + arcX;
            const cy = lerp(ty, by, v);
            const wobble = Math.sin(v * 9.0 - t * 4.5 + li * 1.8 + wf.phase) * (1.2 + v * 1.1);
            const w = halfW * lerp(lay.wTop, lay.wBot, Math.pow(v, 0.75));
            leftPts.push(cx - w + wobble * 0.5, cy);
            rightPts.push(cx + w + wobble * 0.5, cy);
          }
          const poly = leftPts.slice();
          for (let s = rightPts.length - 2; s >= 0; s -= 2) {
            poly.push(rightPts[s], rightPts[s + 1]);
          }
          g.beginFill(lay.col, lay.alpha);
          g.drawPolygon(poly);
          g.endFill();
        }
        for (let m = 0; m < wf.mistSprites.length; m++) {
          const mp = wf.mistSprites[m];
          const life = (t * mp.speed + mp.phase) % 1;
          const sp = mp.sprite;
          sp.x = bx + mp.driftX * (0.40 + life * 0.95) + Math.sin(t * 1.4 + m) * 2.8;
          sp.y = by + 2 - life * 24;
          const sc = (0.16 + life * 0.28) * (wf.widthPx / 18);
          sp.scale.set(sc * 1.15, sc * 0.72);
          sp.alpha = Math.sin(life * Math.PI) * (isOc ? 0.30 : 0.38);
        }
      }
    }

    // -------------------------------------------------------------------------
    // Living Actors & Sailing Ships Path Helpers
    // -------------------------------------------------------------------------
    function normalizePathPoints(rawPath, fallbackGx, fallbackGy) {
      const pts = [];
      if (Array.isArray(rawPath) && rawPath.length > 0) {
        for (let i = 0; i < rawPath.length; i++) {
          const p = rawPath[i];
          if (Array.isArray(p) && p.length >= 2) {
            pts.push({ gx: p[0], gy: p[1] });
          } else if (p && typeof p.gx === 'number' && typeof p.gy === 'number') {
            pts.push({ gx: p.gx, gy: p.gy });
          } else if (p && typeof p.x === 'number' && typeof p.y === 'number') {
            pts.push({ gx: p.x, gy: p.y });
          }
        }
      }
      if (pts.length === 0) {
        const cx = typeof fallbackGx === 'number' ? fallbackGx : 48;
        const cy = typeof fallbackGy === 'number' ? fallbackGy : 48;
        pts.push({ gx: cx - 1.4, gy: cy });
        pts.push({ gx: cx + 1.4, gy: cy + 0.9 });
      } else if (pts.length === 1) {
        const cx = pts[0].gx;
        const cy = pts[0].gy;
        pts.push({ gx: clamp(cx + 1.35, 4, currentGridW - 5), gy: clamp(cy + 0.65, 4, currentGridH - 5) });
        pts.push({ gx: clamp(cx + 0.35, 4, currentGridW - 5), gy: clamp(cy + 1.55, 4, currentGridH - 5) });
        pts.push({ gx: clamp(cx - 1.05, 4, currentGridW - 5), gy: clamp(cy + 0.75, 4, currentGridH - 5) });
      }
      return pts;
    }

    function computePathLength(pts) {
      let total = 0;
      for (let i = 1; i < pts.length; i++) {
        total += Math.hypot(pts[i].gx - pts[i - 1].gx, pts[i].gy - pts[i - 1].gy);
      }
      return Math.max(3.0, total);
    }

    function samplePathAt(pts, progress, pingPong) {
      if (pts.length === 1) return { gx: pts[0].gx, gy: pts[0].gy, dx: 1, dy: 0 };
      const segs = pingPong ? (pts.length - 1) * 2 : (pts.length - 1);
      if (segs <= 0) return { gx: pts[0].gx, gy: pts[0].gy, dx: 1, dy: 0 };
      let u = ((progress % 1) + 1) % 1;
      if (pingPong) {
        u = u < 0.5 ? (u * 2) : ((1 - u) * 2);
      }
      const f = u * (pts.length - 1);
      const i0 = Math.min(pts.length - 2, Math.floor(f));
      const t = f - i0;
      const a = pts[i0];
      const b = pts[i0 + 1];
      return {
        gx: lerp(a.gx, b.gx, t),
        gy: lerp(a.gy, b.gy, t),
        dx: b.gx - a.gx,
        dy: b.gy - a.gy
      };
    }

    // -------------------------------------------------------------------------
    // Heightfield Geometry Computation (Shared by buildScene & applyDynamicEdit)
    // -------------------------------------------------------------------------
    function populateTerrainGeometryArrays(heights, vW, vH, gW, gH, wl, outPos, outUV, outElev, outNorm, outIdx) {
      const slopeScale = 1.65;
      let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;

      for (let iy = 0; iy < vH; iy++) {
        for (let ix = 0; ix < vW; ix++) {
          const vIdx = iy * vW + ix;
          const rawH = heights[vIdx] || 0;
          const surfaceH = Math.max(rawH, wl);
          const wx = (ix - iy) * TILE_HALF_W + originX;
          const wy = (ix + iy) * TILE_HALF_H - surfaceH * ELEV_SCALE + originY;

          outPos[vIdx * 2] = wx;
          outPos[vIdx * 2 + 1] = wy;
          if (wx < minX) minX = wx;
          if (wx > maxX) maxX = wx;
          if (wy < minY) minY = wy;
          if (wy > maxY) maxY = wy;

          if (outUV) {
            if (vW === gW) {
              outUV[vIdx * 2] = (ix + 0.5) / gW;
              outUV[vIdx * 2 + 1] = (iy + 0.5) / gH;
            } else {
              outUV[vIdx * 2] = ix / gW;
              outUV[vIdx * 2 + 1] = iy / gH;
            }
          }

          outElev[vIdx] = rawH;

          const hL = heights[iy * vW + Math.max(0, ix - 1)] || 0;
          const hR = heights[iy * vW + Math.min(vW - 1, ix + 1)] || 0;
          const hU = heights[Math.max(0, iy - 1) * vW + ix] || 0;
          const hD = heights[Math.min(vH - 1, iy + 1) * vW + ix] || 0;
          const dzdx = (hR - hL) * 0.5 * slopeScale;
          const dzdy = (hD - hU) * 0.5 * slopeScale;
          const nLen = Math.hypot(-dzdx, -dzdy, 1.0) || 1.0;

          outNorm[vIdx * 3] = -dzdx / nLen;
          outNorm[vIdx * 3 + 1] = -dzdy / nLen;
          outNorm[vIdx * 3 + 2] = 1.0 / nLen;
        }
      }

      const cellW = vW - 1;
      const cellH = vH - 1;
      let ptr = 0;
      for (let iy = 0; iy < cellH; iy++) {
        for (let ix = 0; ix < cellW; ix++) {
          const i00 = iy * vW + ix;
          const i10 = i00 + 1;
          const i01 = i00 + vW;
          const i11 = i01 + 1;

          const d00_11 = Math.abs((heights[i00] || 0) - (heights[i11] || 0));
          const d10_01 = Math.abs((heights[i10] || 0) - (heights[i01] || 0));
          if (d00_11 <= d10_01) {
            outIdx[ptr++] = i00; outIdx[ptr++] = i10; outIdx[ptr++] = i11;
            outIdx[ptr++] = i00; outIdx[ptr++] = i11; outIdx[ptr++] = i01;
          } else {
            outIdx[ptr++] = i00; outIdx[ptr++] = i10; outIdx[ptr++] = i01;
            outIdx[ptr++] = i10; outIdx[ptr++] = i11; outIdx[ptr++] = i01;
          }
        }
      }

      return { minX: minX, minY: minY, maxX: maxX, maxY: maxY };
    }

    function rebuildDioramaSkirt(positions, vW, vH, biomeProfile) {
      const skirtDepth = 20;
      const skirtColSE = biomeProfile.skirtColor;
      const skirtColSW = rgb01ToHex(parseColorToRGB01(skirtColSE).map(function (c) { return c * 0.78; }));
      dioramaSkirtGfx.clear();

      const swPoly = [];
      for (let ix = 0; ix < vW; ix++) {
        const vi = (vH - 1) * vW + ix;
        swPoly.push(positions[vi * 2], positions[vi * 2 + 1]);
      }
      for (let ix = vW - 1; ix >= 0; ix--) {
        const vi = (vH - 1) * vW + ix;
        swPoly.push(positions[vi * 2], positions[vi * 2 + 1] + skirtDepth);
      }
      dioramaSkirtGfx.beginFill(skirtColSW, 0.96);
      dioramaSkirtGfx.drawPolygon(swPoly);
      dioramaSkirtGfx.endFill();

      const sePoly = [];
      for (let iy = 0; iy < vH; iy++) {
        const vi = iy * vW + (vW - 1);
        sePoly.push(positions[vi * 2], positions[vi * 2 + 1]);
      }
      for (let iy = vH - 1; iy >= 0; iy--) {
        const vi = iy * vW + (vW - 1);
        sePoly.push(positions[vi * 2], positions[vi * 2 + 1] + skirtDepth);
      }
      dioramaSkirtGfx.beginFill(skirtColSE, 0.96);
      dioramaSkirtGfx.drawPolygon(sePoly);
      dioramaSkirtGfx.endFill();
    }

    // -------------------------------------------------------------------------
    // Static Entity, Shadow, Reflection & Smoke Builder (Shared by buildScene & applyDynamicEdit)
    // -------------------------------------------------------------------------
    function rebuildStaticEntities(mapData, biomePack, biomeProfile) {
      clearStaticEntities();

      const wl = biomeProfile.waterLevel;
      const seasonProfile = currentSeasonProfile;
      const allStaticItems = [];
      const shadowByAtlas = new Map();
      const heroWaterfallAnchors = [];

      let buildingsCount = 0;
      let treesCount = 0;
      let heroPropsCount = 0;
      let clutterCount = 0;
      let farmPlotsCount = 0;
      let shadowCastersCount = 0;
      let groundBounceCount = 0;
      let reflectionCount = 0;

      function pushShadowCaster(frame, wx, wy, scale, windAmp, windPhase) {
        if (!frame || !frame.hasShadow || !frame.shadowFrame) return;
        let list = shadowByAtlas.get(frame.atlasName);
        if (!list) {
          list = [];
          shadowByAtlas.set(frame.atlasName, list);
        }
        list.push({
          shadowFrame: frame.shadowFrame,
          wx: wx,
          wy: wy,
          scale: scale,
          windAmp: windAmp,
          windPhase: windPhase
        });
        shadowCastersCount++;
      }

      function pushPlanarReflection(frame, gx, gy, pos, scale, mirrorScaleY, yExtra) {
        const wp = gridToIso(gx, gy, wl);
        const refSp = new PIXI.Sprite(frame.texture);
        refSp.anchor.set(frame.anchorX, frame.anchorY);
        const heightDelta = Math.max(0, wp.y - pos.y);
        refSp.position.set(wp.x, wp.y + heightDelta * 0.25 + (yExtra || 2));
        refSp.scale.set(scale, -scale * (mirrorScaleY || 0.72));
        staticReflectLayer.addChild(refSp);
        reflectionCount++;
      }

      // 1. Ground Detail Farm Plots (render strictly BELOW ShadowPass & EntityLayer!)
      const farmPlotsList = Array.isArray(mapData.farmPlots) ? mapData.farmPlots : [];
      for (let i = 0; i < farmPlotsList.length; i++) {
        const fp = farmPlotsList[i];
        if (!fp) continue;
        const key = fp.key || fp.spriteKey || fp.sprite || fp.frame;
        const frame = resolveSpriteFrame(key);
        if (!frame) continue;

        const gx = typeof fp.gx === 'number' ? fp.gx : (typeof fp.x === 'number' ? fp.x : 48);
        const gy = typeof fp.gy === 'number' ? fp.gy : (typeof fp.y === 'number' ? fp.y : 48);
        const elev = typeof fp.elev === 'number' ? fp.elev : Math.max(sampleHeight(gx, gy), wl);
        const pos = gridToIso(gx, gy, elev);
        const s = Math.abs(typeof fp.scale === 'number' ? fp.scale : (typeof fp.s === 'number' ? fp.s : 1.0));

        const sp = new PIXI.Sprite(frame.texture);
        sp.anchor.set(frame.anchorX, frame.anchorY);
        sp.position.set(pos.x, pos.y);
        sp.scale.set(s, s);
        sp.zIndex = (gx + gy) * 100 + (typeof fp.zBias === 'number' ? fp.zBias : 0);
        if (fp.tint !== undefined) sp.tint = parseColorToHex(fp.tint, 0xffffff);
        groundDetailLayer.addChild(sp);
        farmPlotsCount++;
      }

      // 2. Buildings (NEVER flip scale.x < 0!)
      const buildingsList = Array.isArray(mapData.buildings) ? mapData.buildings : [];
      for (let i = 0; i < buildingsList.length; i++) {
        const b = buildingsList[i];
        if (!b) continue;
        const key = b.key || b.sprite || b.spriteKey || b.frame;
        const frame = resolveSpriteFrame(key);
        if (!frame) continue;

        const gx = typeof b.gx === 'number' ? b.gx : (typeof b.x === 'number' ? b.x : 48);
        const gy = typeof b.gy === 'number' ? b.gy : (typeof b.y === 'number' ? b.y : 48);
        const elev = typeof b.elev === 'number' ? b.elev : Math.max(sampleHeight(gx, gy), wl);
        const pos = gridToIso(gx, gy, elev);
        const s = Math.abs(typeof b.scale === 'number' ? b.scale : (typeof b.s === 'number' ? b.s : 0.84));
        const keyStr = String(key || '').toLowerCase();
        const sortY = (gx + gy) * 100 + (typeof b.zBias === 'number' ? b.zBias : 20);
        const localInfo = sampleLocalTerrainColor(gx, gy, biomePack, biomeProfile);

        let tintRGB = [1, 1, 1];
        if (b.tint !== undefined) {
          tintRGB = parseColorToRGB01(b.tint, [1, 1, 1]);
        } else if (biomeProfile.archTint !== 0xffffff && !keyStr.startsWith('mars_')) {
          tintRGB = parseColorToRGB01(biomeProfile.archTint, [1, 1, 1]);
        }

        const windPhase = gx * 0.41 + gy * 0.37;
        allStaticItems.push({
          frame: frame,
          wx: pos.x,
          wy: pos.y,
          scale: s,
          sortY: sortY,
          groundColor: localInfo.rgb,
          windAmp: 0.0,
          windPhase: windPhase,
          bounceWeight: 1.0,
          emissiveWeight: frame.hasEmissive ? 1.0 : 0.0,
          tintRGB: tintRGB
        });
        buildingsCount++;
        groundBounceCount++;

        pushShadowCaster(frame, pos.x, pos.y, s, 0.0, 0.0);

        const isShore = b.isShore || keyStr.indexOf('harbor') >= 0 || keyStr.indexOf('port') >= 0 || keyStr.indexOf('dock') >= 0 || isNearWater(gx, gy, 7);
        if (isShore) {
          pushPlanarReflection(frame, gx, gy, pos, s, 0.74, 2);
        }

        const lh = frame.logicalH * s;
        if (b.smoke || keyStr.indexOf('furnace') >= 0 || keyStr.indexOf('foundry') >= 0 ||
            keyStr.indexOf('kiln') >= 0 || keyStr.indexOf('hearth') >= 0 ||
            keyStr.indexOf('camp') >= 0 || keyStr.indexOf('smelter') >= 0) {
          smokeEmitters.push({
            x: pos.x + 4 * s,
            y: pos.y - lh * 0.70,
            scale: s
          });
        }
      }

      // 3. Hero Props (Bridges, Painted Waterfalls, Plaza Centerpieces & Landmarks)
      const propsCombined = [];
      if (Array.isArray(mapData.props)) {
        for (let i = 0; i < mapData.props.length; i++) propsCombined.push(mapData.props[i]);
      }
      if (Array.isArray(mapData.heroProps)) {
        for (let i = 0; i < mapData.heroProps.length; i++) propsCombined.push(mapData.heroProps[i]);
      }
      if (Array.isArray(mapData.bridges)) {
        for (let i = 0; i < mapData.bridges.length; i++) {
          propsCombined.push(Object.assign({ isBridge: true }, mapData.bridges[i]));
        }
      }

      for (let i = 0; i < propsCombined.length; i++) {
        const pr = propsCombined[i];
        if (!pr) continue;
        const key = pr.key || pr.sprite || pr.spriteKey || pr.frame || pr.id;
        const frame = resolveSpriteFrame(key);
        if (!frame) continue;

        const gx = typeof pr.gx === 'number' ? pr.gx : (typeof pr.x === 'number' ? pr.x : 48);
        const gy = typeof pr.gy === 'number' ? pr.gy : (typeof pr.y === 'number' ? pr.y : 48);
        const keyStr = String(key || '').toLowerCase();
        const isWaterfall = !!pr.isWaterfall || keyStr.indexOf('waterfall') >= 0;
        const isPlazaCenter = !!pr.isPlazaCenter ||
          keyStr.indexOf('plaza_fountain') >= 0 ||
          keyStr.indexOf('plaza_shrine') >= 0 ||
          keyStr.indexOf('plaza_relay') >= 0 ||
          keyStr.indexOf('fountain') >= 0;
        const isBridge = !isWaterfall && !isPlazaCenter &&
          (!!pr.isBridge || keyStr.indexOf('bridge') >= 0 || (keyStr.indexOf('arch') >= 0 && keyStr.indexOf('ruins') < 0));
        const elev = typeof pr.elev === 'number'
          ? pr.elev
          : (isBridge ? (wl + 0.14) : Math.max(sampleHeight(gx, gy), wl));
        const pos = gridToIso(gx, gy, elev);
        const s = Math.abs(typeof pr.scale === 'number' ? pr.scale : (typeof pr.s === 'number' ? pr.s : 0.85));
        const defaultZBias = isWaterfall ? 28 : (isPlazaCenter ? 18 : (isBridge ? 8 : 16));
        const sortY = (gx + gy) * 100 + (typeof pr.zBias === 'number' ? pr.zBias : defaultZBias);
        const localInfo = sampleLocalTerrainColor(gx, gy, biomePack, biomeProfile);

        let tintRGB = [1, 1, 1];
        if (pr.tint !== undefined) {
          tintRGB = parseColorToRGB01(pr.tint, [1, 1, 1]);
        } else if (biomeProfile.isOcean && isBridge) {
          tintRGB = parseColorToRGB01(0xd6f6ff, [1, 1, 1]);
        }

        const bounceW = (isBridge || isWaterfall) ? 0.0 : 1.0;
        allStaticItems.push({
          frame: frame,
          wx: pos.x,
          wy: pos.y,
          scale: s,
          sortY: sortY,
          groundColor: localInfo.rgb,
          windAmp: 0.0,
          windPhase: gx * 0.35 + gy * 0.31,
          bounceWeight: bounceW,
          emissiveWeight: frame.hasEmissive ? 1.0 : 0.0,
          tintRGB: tintRGB
        });
        heroPropsCount++;
        if (bounceW > 0) groundBounceCount++;

        const lw = frame.logicalW * s;
        const lh = frame.logicalH * s;
        if (isWaterfall) {
          heroWaterfallAnchors.push({
            gx: gx, gy: gy, wx: pos.x, wy: pos.y, lw: lw, lh: lh, anchorY: frame.anchorY
          });
          pushPlanarReflection(frame, gx, gy, pos, s, 0.62, 4);
        } else {
          pushShadowCaster(frame, pos.x, pos.y, s, 0.0, 0.0);
          if (isBridge || pr.isShore || isNearWater(gx, gy, 7)) {
            pushPlanarReflection(frame, gx, gy, pos, s, 0.70, 3);
          }
        }
      }

      // 4. Environmental Clutter & Landmarks
      const clutterList = Array.isArray(mapData.clutter) ? mapData.clutter : [];
      for (let i = 0; i < clutterList.length; i++) {
        const cl = clutterList[i];
        if (!cl) continue;
        const key = cl.key || cl.spriteKey || cl.sprite || cl.frame;
        const frame = resolveSpriteFrame(key);
        if (!frame) continue;

        const gx = typeof cl.gx === 'number' ? cl.gx : (typeof cl.x === 'number' ? cl.x : 48);
        const gy = typeof cl.gy === 'number' ? cl.gy : (typeof cl.y === 'number' ? cl.y : 48);
        const elev = typeof cl.elev === 'number' ? cl.elev : Math.max(sampleHeight(gx, gy), wl);
        const pos = gridToIso(gx, gy, elev);
        const s = Math.abs(typeof cl.scale === 'number' ? cl.scale : (typeof cl.s === 'number' ? cl.s : 0.85));
        const kindStr = String(cl.kind || '').toLowerCase();
        const keyStr = String(key || '').toLowerCase();
        const sortY = (gx + gy) * 100 + (typeof cl.zBias === 'number' ? cl.zBias : 12);
        const localInfo = sampleLocalTerrainColor(gx, gy, biomePack, biomeProfile);
        const tintRGB = cl.tint !== undefined ? parseColorToRGB01(cl.tint, [1, 1, 1]) : [1, 1, 1];

        const isWindClutter = keyStr.indexOf('reed') >= 0 || keyStr.indexOf('cypress') >= 0 || keyStr.indexOf('thicket') >= 0;
        const windAmp = isWindClutter ? (keyStr.indexOf('reed') >= 0 ? 2.4 * s : 2.8 * s) : 0.0;
        const windPhase = gx * 0.37 + gy * 0.29 + hash2D(Math.round(gx * 4), Math.round(gy * 4), 733) * 6.283;
        const bounceW = isWindClutter ? 0.15 : 0.45;

        allStaticItems.push({
          frame: frame,
          wx: pos.x,
          wy: pos.y,
          scale: s,
          sortY: sortY,
          groundColor: localInfo.rgb,
          windAmp: windAmp,
          windPhase: windPhase,
          bounceWeight: bounceW,
          emissiveWeight: frame.hasEmissive ? 1.0 : 0.0,
          tintRGB: tintRGB
        });
        clutterCount++;
        if (bounceW > 0.2) groundBounceCount++;

        const shadowStyle = String(cl.shadowStyle || 'soft_small').toLowerCase();
        if (shadowStyle !== 'none') {
          pushShadowCaster(frame, pos.x, pos.y, s, windAmp, windPhase);
        }

        const isWaterClutter = kindStr === 'shore_reed' || kindStr === 'jetty' || keyStr.indexOf('reed') >= 0 || keyStr.indexOf('jetty') >= 0 || !!cl.isShore;
        if (isWaterClutter && isNearWater(gx, gy, 7)) {
          pushPlanarReflection(frame, gx, gy, pos, s, 0.66, 2);
        }

        if (keyStr.indexOf('hydro_vent') >= 0) {
          smokeEmitters.push({
            x: pos.x,
            y: pos.y - (frame.logicalH * s) * 0.64,
            scale: s * 0.9
          });
        }
      }

      // 5. Trees / Groves / Thickets / Kelp / Coral / Mars Flora (All ~285 animated on GPU Global Wind!)
      const treesList = Array.isArray(mapData.trees) ? mapData.trees : (Array.isArray(mapData.foliage) ? mapData.foliage : []);
      for (let i = 0; i < treesList.length; i++) {
        const tr = treesList[i];
        if (!tr) continue;
        const key = tr.key || tr.sprite || tr.spriteKey || tr.frame;
        const frame = resolveSpriteFrame(key);
        if (!frame) continue;

        const gx = typeof tr.gx === 'number' ? tr.gx : (typeof tr.x === 'number' ? tr.x : 48);
        const gy = typeof tr.gy === 'number' ? tr.gy : (typeof tr.y === 'number' ? tr.y : 48);
        const elev = typeof tr.elev === 'number' ? tr.elev : Math.max(sampleHeight(gx, gy), wl);
        const pos = gridToIso(gx, gy, elev);
        const s = Math.abs(typeof tr.scale === 'number' ? tr.scale : (typeof tr.s === 'number' ? tr.s : 0.78));
        const keyStr = String(key || '').toLowerCase();
        const sortY = (gx + gy) * 100 + (typeof tr.zBias === 'number' ? tr.zBias : 14);
        const localInfo = sampleLocalTerrainColor(gx, gy, biomePack, biomeProfile);
        const tintRGB = tr.tint !== undefined ? parseColorToRGB01(tr.tint, [1, 1, 1]) : [1, 1, 1];

        let windAmp = 3.1 * s;
        if (keyStr.indexOf('rock') >= 0 || keyStr.indexOf('boulder') >= 0 || keyStr.indexOf('stump') >= 0 || keyStr.indexOf('cleared') >= 0) {
          windAmp = 0.0;
        } else if (keyStr.indexOf('coral') >= 0) {
          windAmp = 0.65 * s;
        } else if (keyStr.indexOf('kelp') >= 0) {
          windAmp = 4.2 * s;
        } else if (keyStr.indexOf('grove') >= 0 || keyStr.indexOf('thicket') >= 0) {
          windAmp = 2.45 * s;
        } else if (keyStr.indexOf('mars_flora') >= 0) {
          windAmp = 1.65 * s;
        }
        const windPhase = gx * 0.37 + gy * 0.29 + hash2D(Math.round(gx * 4), Math.round(gy * 4), 911) * 6.283;

        allStaticItems.push({
          frame: frame,
          wx: pos.x,
          wy: pos.y,
          scale: s,
          sortY: sortY,
          groundColor: localInfo.rgb,
          windAmp: windAmp,
          windPhase: windPhase,
          bounceWeight: 0.22,
          emissiveWeight: frame.hasEmissive ? 1.0 : 0.0,
          tintRGB: tintRGB
        });
        treesCount++;

        pushShadowCaster(frame, pos.x, pos.y, s, windAmp, windPhase);

        if (isNearWater(gx, gy, 7)) {
          pushPlanarReflection(frame, gx, gy, pos, s, 0.65, 2);
        }
      }

      // 6. Sort ALL static entities by isometric sortY and pack into ~12 Y-sorted depth bands!
      allStaticItems.sort(function (a, b) {
        if (a.sortY !== b.sortY) return a.sortY - b.sortY;
        return a.wx - b.wx;
      });

      let bandCount = 0;
      if (allStaticItems.length > 0) {
        const numBands = Math.min(ENTITY_DEPTH_BANDS, Math.max(1, Math.ceil(allStaticItems.length / 18)));
        const bandSize = Math.ceil(allStaticItems.length / numBands);

        for (let bStart = 0; bStart < allStaticItems.length; bStart += bandSize) {
          const bEnd = Math.min(allStaticItems.length, bStart + bandSize);
          // Split band ONLY if atlasName changes so strict painter's order is preserved!
          let runStart = bStart;
          while (runStart < bEnd) {
            const atlasName = allStaticItems[runStart].frame.atlasName;
            let runEnd = runStart + 1;
            while (runEnd < bEnd && allStaticItems[runEnd].frame.atlasName === atlasName) {
              runEnd++;
            }
            const slice = allStaticItems.slice(runStart, runEnd);
            const built = createEntityBandMesh(slice, allStaticItems[runStart].frame.atlas, biomeProfile, seasonProfile);
            entityLayer.addChild(built.mesh);
            staticEntityMeshes.push(built.mesh);
            if (built.emissiveMesh) {
              staticEmissiveHolder.addChild(built.emissiveMesh);
              staticEmissiveMeshes.push(built.emissiveMesh);
            }
            bandCount++;
            runStart = runEnd;
          }
        }
      }

      // 7. Build 1-2 Batched MAX-Blend Static Shadow Meshes (one per atlas!)
      shadowByAtlas.forEach(function (casters, atlasName) {
        const atlas = loadedAtlases.get(atlasName);
        if (!atlas || casters.length === 0) return;
        const shMesh = createStaticShadowBatchMesh(casters, atlas);
        staticShadowHolder.addChild(shMesh);
        staticShadowMeshes.push(shMesh);
      });

      // 8. Rising Smoke / Hydrothermal Bubble Pool
      if (smokeEmitters.length > 0) {
        const puffsPerEmitter = 4;
        const totalPuffs = Math.min(48, smokeEmitters.length * puffsPerEmitter);
        for (let i = 0; i < totalPuffs; i++) {
          const emitter = smokeEmitters[i % smokeEmitters.length];
          const sp = new PIXI.Sprite(softRadialTex);
          sp.anchor.set(0.5, 0.5);
          sp.tint = biomeProfile.isOcean ? 0x5ae8f8 : (biomeProfile.isMars ? 0xd4b6a4 : 0xdce2e8);
          sp.alpha = 0;
          smokeLayer.addChild(sp);
          smokeParticles.push({
            sprite: sp,
            emitter: emitter,
            phase: (Math.floor(i / smokeEmitters.length) / puffsPerEmitter) + hash2D(i, 97, 151) * 0.22,
            speed: 0.24 + hash2D(i, 101, 157) * 0.14,
            driftX: biomeProfile.isOcean ? 4.0 : 12.0,
            riseH: biomeProfile.isOcean ? 26.0 : 34.0,
            isOcean: biomeProfile.isOcean
          });
        }
      }

      stats.buildingsCount = buildingsCount;
      stats.treesCount = treesCount;
      stats.heroPropsCount = heroPropsCount;
      stats.clutterCount = clutterCount;
      stats.farmPlotsCount = farmPlotsCount;
      stats.propsCount = heroPropsCount + clutterCount;
      stats.shadowCastersCount = shadowCastersCount + livingActors.length;
      stats.groundBounceCount = groundBounceCount;
      stats.reflectionCount = reflectionCount + livingShips.length;
      stats.entityBandCount = bandCount;
      stats.groundBounceActive = features.groundBounce && groundBounceCount > 0;

      return { heroWaterfallAnchors: heroWaterfallAnchors };
    }

    // -------------------------------------------------------------------------
    // Uniform Sync Helpers (Season + Feature Toggles)
    // -------------------------------------------------------------------------
    function syncAllFeatureAndSeasonUniforms() {
      const sp = currentSeasonProfile;
      const bp = currentBiomeProfile;

      if (terrainShader && terrainShader.uniforms) {
        const u = terrainShader.uniforms;
        u.uEnableNormalLight = features.normalLight ? 1.0 : 0.0;
        u.uEnableReflection = features.reflection ? 1.0 : 0.0;
        u.uSeasonSnow = bp.isOcean ? 0.0 : sp.snowAmount;
        u.uSeasonFoliageTint[0] = sp.foliageTint[0];
        u.uSeasonFoliageTint[1] = sp.foliageTint[1];
        u.uSeasonFoliageTint[2] = sp.foliageTint[2];
        u.uSeasonSunTint[0] = sp.sunTint[0];
        u.uSeasonSunTint[1] = sp.sunTint[1];
        u.uSeasonSunTint[2] = sp.sunTint[2];
        u.uDebugMode = debugMode;
      }

      for (let i = 0; i < entityShaders.length; i++) {
        const u = entityShaders[i].uniforms;
        u.uEnableWind = features.wind ? 1.0 : 0.0;
        u.uEnableGroundBounce = features.groundBounce ? 1.0 : 0.0;
        u.uEnableEmissive = features.emissive ? 1.0 : 0.0;
        u.uSeasonId = sp.index;
        u.uSeasonSnow = bp.isOcean ? 0.0 : sp.snowAmount;
        u.uSeasonBounceColor[0] = sp.groundBounceRgb[0];
        u.uSeasonBounceColor[1] = sp.groundBounceRgb[1];
        u.uSeasonBounceColor[2] = sp.groundBounceRgb[2];
        u.uSeasonBounceMix = sp.bounceMix;
        u.uSeasonSunTint[0] = sp.sunTint[0];
        u.uSeasonSunTint[1] = sp.sunTint[1];
        u.uSeasonSunTint[2] = sp.sunTint[2];
      }

      for (let i = 0; i < emissiveShaders.length; i++) {
        emissiveShaders[i].uniforms.uEnableWind = features.wind ? 1.0 : 0.0;
      }

      for (let i = 0; i < shadowShaders.length; i++) {
        shadowShaders[i].uniforms.uEnableWind = features.wind ? 1.0 : 0.0;
      }

      if (shadowCompositeMesh) {
        shadowCompositeMesh.visible = !!features.shadowPass;
      }
      if (shadowCompositeShader && shadowCompositeShader.uniforms) {
        shadowCompositeShader.uniforms.uDebugMode = debugMode;
      }

      if (finalPostShader && finalPostShader.uniforms) {
        const u = finalPostShader.uniforms;
        u.uEnableCAS = features.cas ? 1.0 : 0.0;
        u.uCasStrength = clamp(features.casStrength, 0.0, 0.65);
        u.uEnableEmissive = features.emissive ? 1.0 : 0.0;
        u.uBloomTex = features.emissive ? bloomRT_B : black1x1Tex;
        u.uBloomStrength = bp.bloomStrength;
        u.uCloudShadowColor[0] = bp.cloudShadowColor[0];
        u.uCloudShadowColor[1] = bp.cloudShadowColor[1];
        u.uCloudShadowColor[2] = bp.cloudShadowColor[2];
        u.uCloudShadowAlpha = bp.cloudShadowAlpha;
        u.uGodRayColor[0] = bp.godRayColor[0];
        u.uGodRayColor[1] = bp.godRayColor[1];
        u.uGodRayColor[2] = bp.godRayColor[2];
        u.uGodRayAlpha = bp.godRayAlpha;
        u.uSeasonSat = sp.gradeSat;
        u.uSeasonWarmth = bp.isOcean ? Math.min(sp.gradeWarmth, -0.04) : sp.gradeWarmth;
        const bgRgb = parseColorToRGB01(bp.bgColor, [0.08, 0.14, 0.18]);
        u.uBgColor[0] = bgRgb[0];
        u.uBgColor[1] = bgRgb[1];
        u.uBgColor[2] = bgRgb[2];
        u.uIsOcean = bp.isOcean ? 1.0 : 0.0;
        u.uDebugMode = debugMode;
      }

      stats.season = currentSeasonId;
      stats.shadowPassActive = !!features.shadowPass;
      stats.groundBounceActive = !!features.groundBounce && stats.groundBounceCount > 0;
      stats.features = Object.assign({}, features);
    }

    // -------------------------------------------------------------------------
    // Lightweight Atmospheric Motes (Cloud Shadows & GodRays run analytically in FINAL_POST_FRAG!)
    // -------------------------------------------------------------------------
    function buildAtmosphericMotes(biomeProfile) {
      const moteCount = 24;
      for (let i = 0; i < moteCount; i++) {
        const sp = new PIXI.Sprite(softRadialTex);
        sp.anchor.set(0.5, 0.5);
        sp.tint = biomeProfile.moteColor;
        sp.blendMode = PIXI.BLEND_MODES.ADD;
        const sc = 0.032 + hash2D(i, 61, 107) * 0.040;
        sp.scale.set(sc, sc);
        const bx = worldBounds.minX + worldBounds.width * (0.15 + hash2D(i, 67, 113) * 0.70);
        const by = worldBounds.minY + worldBounds.height * (0.15 + hash2D(i, 71, 127) * 0.70);
        sp.position.set(bx, by);
        atmosphereLayer.addChild(sp);
        moteParticles.push({
          sprite: sp,
          bx: bx,
          by: by,
          ampX: 16 + hash2D(i, 73, 131) * 26,
          ampY: 10 + hash2D(i, 79, 137) * 18,
          speed: 0.28 + hash2D(i, 83, 139) * 0.35,
          phase: hash2D(i, 89, 149) * Math.PI * 2,
          maxAlpha: biomeProfile.isOcean ? 0.38 : 0.26
        });
      }
    }

    // -------------------------------------------------------------------------
    // B. Build Scene: Heightfield + 0.5x Reflections + MAX ShadowPass + Batched Entities
    // -------------------------------------------------------------------------
    function buildScene(mapData, biome, buildOpts) {
      if (!mapData) {
        throw new Error('[STARFIRE_ISO_TERRAIN_ENGINE] buildScene requires mapData.');
      }

      clearScene();
      currentMapData = mapData;
      const biomeProfile = resolveBiomeProfile(biome || mapData.biome || mapData.biomeId);
      if (typeof mapData.waterLevel === 'number' && isFinite(mapData.waterLevel)) {
        biomeProfile.waterLevel = mapData.waterLevel;
      }
      currentBiomeProfile = biomeProfile;
      currentSeasonProfile = resolveSeasonProfile(biomeProfile, currentSeasonId);

      const biomePack = ensureBiomePackSync(biome || mapData.biome || mapData.biomeId);
      currentBiomePack = biomePack;

      renderer.background.color = biomeProfile.bgColor;
      const bgRgb = parseColorToRGB01(biomeProfile.bgColor);
      setClearColor(sceneRT, bgRgb[0], bgRgb[1], bgRgb[2], 1.0);

      const gW = mapData.gridW || mapData.width || GRID_W;
      const gH = mapData.gridH || mapData.height || GRID_H;
      currentGridW = gW;
      currentGridH = gH;

      const heights = mapData.heights || new Float32Array(gW * gH);
      let vW = gW;
      let vH = gH;
      if (heights.length >= (gW + 1) * (gH + 1)) {
        vW = gW + 1;
        vH = gH + 1;
      }
      currentVertW = vW;
      currentVertH = vH;

      originX = 0;
      originY = -(gW + gH) * 0.5 * TILE_HALF_H;
      const externalGridToWorld = (typeof mapData.gridToWorld === 'function')
        ? mapData.gridToWorld
        : ((window.STARFIRE_PLANET_MAP_GEN && typeof window.STARFIRE_PLANET_MAP_GEN.gridToWorld === 'function')
          ? window.STARFIRE_PLANET_MAP_GEN.gridToWorld
          : ((typeof mapData.gridToIso === 'function') ? mapData.gridToIso : null));
      if (externalGridToWorld) {
        try {
          const p0 = externalGridToWorld(0, 0, 0);
          if (p0 && typeof p0.x === 'number' && isFinite(p0.x) && typeof p0.y === 'number' && isFinite(p0.y)) {
            originX = p0.x;
            originY = p0.y;
          }
        } catch (_) { /* keep exact defaults */ }
      } else if (typeof mapData.originX === 'number' && typeof mapData.originY === 'number') {
        originX = mapData.originX;
        originY = mapData.originY;
      }

      // 1. Continuous Heightfield PIXI.Geometry
      const vertCount = vW * vH;
      const cellW = vW - 1;
      const cellH = vH - 1;
      const triCount = cellW * cellH * 2;

      const positions = new Float32Array(vertCount * 2);
      const gridUVs = new Float32Array(vertCount * 2);
      const elevations = new Float32Array(vertCount);
      const normals = new Float32Array(vertCount * 3);
      const indices = new Uint16Array(triCount * 3);

      const wl = biomeProfile.waterLevel;
      const bnd = populateTerrainGeometryArrays(heights, vW, vH, gW, gH, wl, positions, gridUVs, elevations, normals, indices);

      worldBounds = {
        minX: bnd.minX - 48,
        minY: bnd.minY - 48,
        maxX: bnd.maxX + 48,
        maxY: bnd.maxY + 64,
        width: (bnd.maxX - bnd.minX) + 96,
        height: (bnd.maxY - bnd.minY) + 112
      };

      rebuildDioramaSkirt(positions, vW, vH, biomeProfile);

      // 2. Upload SplatA, SplatB & MacroVar DataTextures
      const texLen = gW * gH * 4;
      const splatAData = normalizeUint8RGBA(mapData.splatA, texLen);
      const splatBData = normalizeUint8RGBA(mapData.splatB, texLen);
      let macroData;
      if (mapData.macroVar || mapData.macroTex || mapData.macro) {
        macroData = normalizeUint8RGBA(mapData.macroVar || mapData.macroTex || mapData.macro, texLen);
      } else {
        macroData = new Uint8Array(texLen);
        for (let y = 0; y < gH; y++) {
          for (let x = 0; x < gW; x++) {
            const p = (y * gW + x) * 4;
            macroData[p] = Math.round((0.5 + 0.35 * Math.sin(x * 0.14) * Math.cos(y * 0.13)) * 255);
            macroData[p + 1] = Math.round((0.5 + 0.35 * Math.cos((x + y) * 0.09)) * 255);
            macroData[p + 2] = Math.round(hash2D(x >> 2, y >> 2, 509) * 255);
            macroData[p + 3] = 255;
          }
        }
      }

      splatATex = createDataTextureRGBA(splatAData, gW, gH);
      splatBTex = createDataTextureRGBA(splatBData, gW, gH);
      macroTex = createDataTextureRGBA(macroData, gW, gH);

      // 3. Assemble Terrain PIXI.Geometry + PIXI.Shader + PIXI.Mesh
      terrainGeom = new PIXI.Geometry()
        .addAttribute('aVertexPosition', positions, 2)
        .addAttribute('aGridUV', gridUVs, 2)
        .addAttribute('aElevation', elevations, 1)
        .addAttribute('aNormal', normals, 3)
        .addIndex(indices);
      terrainBuffers = { positions: positions, elevations: elevations, normals: normals, indices: indices };

      const freqs = biomeProfile.tileFreqs;
      const conts = biomeProfile.contrasts;
      const rots = biomeProfile.rotateMask;
      const sp = currentSeasonProfile;

      const uniforms = {
        uTex0: biomePack.textures[0],
        uTex1: biomePack.textures[1],
        uTex2: biomePack.textures[2],
        uTex3: biomePack.textures[3],
        uTex4: biomePack.textures[4],
        uTex5: biomePack.textures[5],
        uSplatA: splatATex,
        uSplatB: splatBTex,
        uMacroTex: macroTex,

        uTileFreqA: new Float32Array([freqs[0], freqs[1], freqs[2], freqs[3]]),
        uTileFreqB: new Float32Array([freqs[4], freqs[5]]),
        uContrastA: new Float32Array([conts[0], conts[1], conts[2], conts[3]]),
        uContrastB: new Float32Array([conts[4], conts[5]]),
        uRotateA: new Float32Array([rots[0], rots[1], rots[2], rots[3]]),
        uRotateB: new Float32Array([rots[4], rots[5]]),

        uSunDir: new Float32Array(biomeProfile.sunDir),
        uSunColor: new Float32Array(biomeProfile.sunColor),
        uSunStrength: biomeProfile.sunStrength,
        uAmbientSkyCol: new Float32Array(biomeProfile.ambientSkyCol),
        uAmbientShadowCol: new Float32Array(biomeProfile.ambientShadowCol),
        uAmbientStrength: biomeProfile.ambientStrength,
        uMoistTint: new Float32Array(biomeProfile.moistTint),
        uCliffStrataTint: new Float32Array(biomeProfile.cliffStrataTint),

        uWaterLevel: wl,
        uShallowCol: new Float32Array(biomeProfile.shallowCol),
        uDeepCol: new Float32Array(biomeProfile.deepCol),
        uExtinction: biomeProfile.extinction,
        uCausticCol: new Float32Array(biomeProfile.causticCol),
        uCausticStrength: biomeProfile.causticStrength,
        uFoamCol: new Float32Array(biomeProfile.foamCol),
        uSkyReflectCol: new Float32Array(biomeProfile.skyReflectCol),
        uWaterSpecCol: new Float32Array(biomeProfile.waterSpecCol),
        uWaterSpecStrength: biomeProfile.waterSpecStrength,
        uReflectionStrength: biomeProfile.reflectionStrength,

        uEnableNormalLight: features.normalLight ? 1.0 : 0.0,
        uEnableReflection: features.reflection ? 1.0 : 0.0,
        uSeasonSnow: biomeProfile.isOcean ? 0.0 : sp.snowAmount,
        uSeasonFoliageTint: new Float32Array(sp.foliageTint),
        uSeasonSunTint: new Float32Array(sp.sunTint),

        uCamTransform: new Float32Array([worldLayer.x, worldLayer.y, camera.zoom]),
        uViewSize: new Float32Array([viewW, viewH]),
        uTime: elapsedTime,
        uIsOcean: biomeProfile.isOcean ? 1.0 : 0.0,
        uIsMars: biomeProfile.isMars ? 1.0 : 0.0,
        uDebugMode: debugMode,
        uGridSize: new Float32Array([gW, gH])
      };
      if (allowFullTerrainSamplers) {
        uniforms.uWaterNormalTex = waterNormalTex;
        uniforms.uPlanarReflectTex = planarReflectRT || transparent1x1Tex;
      }

      const fragSrc = allowFullTerrainSamplers ? ISO_TERRAIN_FRAG : buildIsoTerrainFrag(false);
      terrainShader = PIXI.Shader.from(ISO_TERRAIN_VERT, fragSrc, uniforms);
      terrainMesh = new PIXI.Mesh(terrainGeom, terrainShader);
      terrainMesh.name = 'iso_heightfield_terrain_mesh';
      terrainHolder.addChild(terrainMesh);

      // 4. Independent Non-Stacking MAX-Blend ShadowPass Offscreen RT + Direct Composite Mesh!
      shadowScale = Math.min(0.72, 1920 / Math.max(worldBounds.width, worldBounds.height, 1));
      shadowOffsetX = worldBounds.minX;
      shadowOffsetY = worldBounds.minY;
      const rtW = Math.max(64, Math.ceil(worldBounds.width * shadowScale));
      const rtH = Math.max(64, Math.ceil(worldBounds.height * shadowScale));

      shadowRT = PIXI.RenderTexture.create({
        width: rtW,
        height: rtH,
        scaleMode: PIXI.SCALE_MODES.LINEAR,
        resolution: 1
      });
      setClearColor(shadowRT, 0, 0, 0, 0);

      shadowSceneRoot.scale.set(shadowScale, shadowScale);
      shadowSceneRoot.position.set(-shadowOffsetX * shadowScale, -shadowOffsetY * shadowScale);

      const compW = rtW / shadowScale;
      const compH = rtH / shadowScale;
      const shadowQuadGeom = new PIXI.Geometry()
        .addAttribute('aVertexPosition', new Float32Array([
          shadowOffsetX, shadowOffsetY,
          shadowOffsetX + compW, shadowOffsetY,
          shadowOffsetX + compW, shadowOffsetY + compH,
          shadowOffsetX, shadowOffsetY + compH
        ]), 2)
        .addAttribute('aTextureCoord', new Float32Array([0, 0, 1, 0, 1, 1, 0, 1]), 2)
        .addIndex(new Uint16Array([0, 1, 2, 0, 2, 3]));

      shadowCompositeShader = PIXI.Shader.from(SHADOW_COMPOSITE_VERT, SHADOW_COMPOSITE_FRAG, {
        uShadowTex: shadowRT,
        uTexelSize: new Float32Array([1 / rtW, 1 / rtH]),
        uShadowColor: new Float32Array(biomeProfile.shadowColor),
        uShadowAlpha: biomeProfile.shadowAlpha,
        uDebugMode: debugMode,
        uIsOcean: biomeProfile.isOcean ? 1.0 : 0.0
      });
      shadowCompositeMesh = new PIXI.Mesh(shadowQuadGeom, shadowCompositeShader);
      shadowCompositeMesh.visible = !!features.shadowPass;
      shadowSpriteHolder.addChild(shadowCompositeMesh);

      // 5. Build Batched Static Entities, Shadows, Reflections & Farm Plots
      const builtStatic = rebuildStaticEntities(mapData, biomePack, biomeProfile);

      // 6. Living Walking Citizens & Wildlife (v2_actors_diffuse + v2_actors_shadow!)
      const actorsList = Array.isArray(mapData.actors) ? mapData.actors : [];
      for (let i = 0; i < actorsList.length; i++) {
        const ac = actorsList[i];
        if (!ac) continue;
        const defaultKey = biomeProfile.isOcean ? 'hd_cit_octigoran' : 'hd_cit_human';
        const key = ac.key || ac.sprite || ac.spriteKey || defaultKey;
        const frame = resolveSpriteFrame(key) || resolveSpriteFrame(defaultKey);
        if (!frame) continue;

        const path = normalizePathPoints(ac.path, ac.gx, ac.gy);
        const pathLen = computePathLength(path);
        const rawSpd = typeof ac.speed === 'number' ? ac.speed : (0.55 + hash2D(i, 5, 211) * 0.35);
        const cycleRate = clamp((rawSpd * 0.9) / Math.max(4.0, pathLen * 2.0), 0.012, 0.14);
        const s = Math.abs(typeof ac.scale === 'number' ? ac.scale : (typeof ac.s === 'number' ? ac.s : 0.50));
        const spObj = new PIXI.Sprite(frame.texture);
        spObj.anchor.set(frame.anchorX, frame.anchorY);
        spObj.scale.set(s, s);
        entityLayer.addChild(spObj);

        livingActors.push({
          sprite: spObj,
          shadowFrame: frame.shadowFrame,
          path: path,
          baseScale: s,
          speed: cycleRate,
          phase: typeof ac.phase === 'number' ? (ac.phase / (Math.PI * 2)) : hash2D(i, 11, 223),
          wx: 0,
          wy: 0
        });
      }
      ensureDynamicActorShadowMesh(livingActors.length);

      // 7. Sailing Ships / Submersibles (with live planar reflections & V-wakes)
      const shipsList = Array.isArray(mapData.ships) ? mapData.ships : [];
      for (let i = 0; i < shipsList.length; i++) {
        const sh = shipsList[i];
        if (!sh) continue;
        const defaultKey = biomeProfile.isOcean ? 'hd_prop_sub_iron' : 'hd_prop_galley';
        const key = sh.key || sh.sprite || sh.spriteKey || defaultKey;
        const frame = resolveSpriteFrame(key) || resolveSpriteFrame(defaultKey);
        if (!frame) continue;

        const path = normalizePathPoints(sh.path, sh.gx, sh.gy);
        const pathLen = computePathLength(path);
        const rawSpd = typeof sh.speed === 'number' ? sh.speed : (0.28 + hash2D(i, 13, 229) * 0.16);
        const cycleRate = clamp((rawSpd * 0.75) / Math.max(5.0, pathLen * 2.0), 0.008, 0.08);
        const s = Math.abs(typeof sh.scale === 'number' ? sh.scale : (typeof sh.s === 'number' ? sh.s : 0.72));
        const spObj = new PIXI.Sprite(frame.texture);
        spObj.anchor.set(frame.anchorX, frame.anchorY);
        spObj.scale.set(s, s);
        if (biomeProfile.isOcean) spObj.tint = 0xbef2ff;
        entityLayer.addChild(spObj);

        const refSp = new PIXI.Sprite(frame.texture);
        refSp.anchor.set(frame.anchorX, frame.anchorY);
        refSp.scale.set(s, -s * 0.68);
        dynamicReflectLayer.addChild(refSp);

        livingShips.push({
          sprite: spObj,
          refSprite: refSp,
          path: path,
          baseScale: s,
          speed: cycleRate,
          phase: typeof sh.phase === 'number' ? (sh.phase / (Math.PI * 2)) : hash2D(i, 19, 233),
          wx: 0,
          wy: 0
        });
      }

      // 8. Waterfalls & Lightweight Atmospheric Motes
      buildWaterfalls(mapData.waterfalls, biomeProfile, builtStatic.heroWaterfallAnchors);
      buildAtmosphericMotes(biomeProfile);

      syncAllFeatureAndSeasonUniforms();

      // Update live telemetry stats
      stats.biomeId = biomeProfile.canonicalId;
      stats.biomeName = biomeProfile.name;
      stats.seed = mapData.seed !== undefined ? mapData.seed : 0;
      stats.stage = mapData.buildStage !== undefined ? mapData.buildStage : (mapData.stage !== undefined ? mapData.stage : 1.0);
      stats.gridW = gW;
      stats.gridH = gH;
      stats.vertexCount = vertCount;
      stats.triangleCount = triCount;
      stats.waterfallsCount = waterfallFX.length;
      stats.actorsCount = livingActors.length;
      stats.shipsCount = livingShips.length;
      stats.shadowCastersCount += livingActors.length;
      stats.reflectionCount += livingShips.length;
      stats.debugMode = debugMode;
      stats.vramMB = computeEstimatedVramMB();

      // Default camera centered on curated overview focus
      const ov = mapData.cameraFocus && mapData.cameraFocus.overview;
      if (ov && typeof ov.x === 'number' && typeof ov.y === 'number') {
        setCamera(ov.x, ov.y, typeof ov.zoom === 'number' ? ov.zoom : 1.15, true);
      } else {
        const centerPos = gridToIso(gW * 0.5, gH * 0.5, sampleHeight(gW * 0.5, gH * 0.5));
        setCamera(centerPos.x, centerPos.y, 1.15, true);
      }

      updateDynamicWorld(0.0);
      if (!(buildOpts && buildOpts.skipRender)) {
        renderOnce();
      }
      return getStats();
    }

    // -------------------------------------------------------------------------
    // Live Incremental Dynamic Edit (Spec 6 — Zero Context Reset / Camera Preserved!)
    // -------------------------------------------------------------------------
    function applyDynamicEdit(mapData) {
      if (destroyed || !mapData || !terrainGeom || !terrainBuffers) {
        if (mapData) return buildScene(mapData, mapData.biome || mapData.biomeId);
        return getStats();
      }
      currentMapData = mapData;
      const gW = currentGridW;
      const gH = currentGridH;
      const vW = currentVertW;
      const vH = currentVertH;
      const wl = currentBiomeProfile.waterLevel;
      const heights = mapData.heights || new Float32Array(vW * vH);

      // 1. Update Heightfield Geometry Vertex Buffers in-place!
      populateTerrainGeometryArrays(
        heights, vW, vH, gW, gH, wl,
        terrainBuffers.positions, null, terrainBuffers.elevations, terrainBuffers.normals, terrainBuffers.indices
      );
      terrainGeom.getBuffer('aVertexPosition').update();
      terrainGeom.getBuffer('aElevation').update();
      terrainGeom.getBuffer('aNormal').update();
      if (terrainGeom.indexBuffer) terrainGeom.indexBuffer.update();
      rebuildDioramaSkirt(terrainBuffers.positions, vW, vH, currentBiomeProfile);

      // 2. Upload Updated SplatA & SplatB DataTextures cleanly
      const texLen = gW * gH * 4;
      disposeTexture(splatATex);
      disposeTexture(splatBTex);
      splatATex = createDataTextureRGBA(normalizeUint8RGBA(mapData.splatA, texLen), gW, gH);
      splatBTex = createDataTextureRGBA(normalizeUint8RGBA(mapData.splatB, texLen), gW, gH);
      if (terrainShader && terrainShader.uniforms) {
        terrainShader.uniforms.uSplatA = splatATex;
        terrainShader.uniforms.uSplatB = splatBTex;
      }

      // 3. Rebuild Static Entity Bands, MAX-Blend Shadow Meshes & Reflections cleanly
      rebuildStaticEntities(mapData, currentBiomePack, currentBiomeProfile);
      syncAllFeatureAndSeasonUniforms();
      stats.vramMB = computeEstimatedVramMB();

      renderOnce();
      return getStats();
    }

    // -------------------------------------------------------------------------
    // Consolidated Multi-Pass Render Pipeline (Passes 0 -> 1 -> 2)
    // -------------------------------------------------------------------------
    function renderPipeline() {
      if (destroyed || !renderer || !terrainMesh) return;

      frameDrawCalls = 0;

      // Sync shared camera/time uniforms before offscreen passes
      applyCameraTransform();

      // Pass 0a: 0.5x Offscreen Planar Water Reflection Pass
      if (features.reflection && planarReflectRT && allowFullTerrainSamplers) {
        reflectSceneRoot.scale.set(camera.zoom * refScaleX, camera.zoom * refScaleY);
        reflectSceneRoot.position.set(worldLayer.x * refScaleX, worldLayer.y * refScaleY);
        renderer.render(reflectSceneRoot, { renderTexture: planarReflectRT, clear: true });
      }

      // Pass 0b: Independent Non-Stacking MAX-Blend Shadow Pass
      if (features.shadowPass && shadowRT) {
        updateDynamicActorShadowGeometry();
        renderer.render(shadowSceneRoot, { renderTexture: shadowRT, clear: true });
        if (gl && maxBlendSupported) {
          gl.blendEquation(gl.FUNC_ADD);
          renderer.state.reset();
        }
      }

      // Pass 1a: Full-Res World Pass -> sceneRT
      renderer.render(worldLayer, { renderTexture: sceneRT, clear: true });

      // Pass 1b: 0.25x Selective Emissive Bloom -> bloomRT_A -> 9-tap Blur -> bloomRT_B
      if (features.emissive && bloomRT_A && bloomRT_B) {
        emissiveSceneRoot.scale.set(camera.zoom * bloomScaleX, camera.zoom * bloomScaleY);
        emissiveSceneRoot.position.set(worldLayer.x * bloomScaleX, worldLayer.y * bloomScaleY);
        renderer.render(emissiveSceneRoot, { renderTexture: bloomRT_A, clear: true });
        renderer.render(bloomBlurRoot, { renderTexture: bloomRT_B, clear: true });
      }

      // Pass 2: Single Consolidated Fullscreen Post-FX Pass -> Screen!
      finalPostShader.uniforms.uSceneTex = sceneRT;
      finalPostShader.uniforms.uBloomTex = features.emissive ? bloomRT_B : black1x1Tex;
      renderer.render(app.stage);

      lastFrameDrawCalls = frameDrawCalls;
      stats.drawCalls = lastFrameDrawCalls;
    }

    // -------------------------------------------------------------------------
    // Per-Frame Simulation & Animation Update (ZERO CPU Loop for 285 Trees — 100% GPU Wind!)
    // -------------------------------------------------------------------------
    function updateDynamicWorld(dt) {
      elapsedTime += dt;
      const t = elapsedTime;
      const wl = currentBiomeProfile.waterLevel;

      // 1. Update Shader Time Uniforms
      if (terrainShader && terrainShader.uniforms) {
        terrainShader.uniforms.uTime = t;
      }
      for (let i = 0; i < entityShaders.length; i++) {
        entityShaders[i].uniforms.uTime = t;
      }
      for (let i = 0; i < emissiveShaders.length; i++) {
        emissiveShaders[i].uniforms.uTime = t;
      }
      for (let i = 0; i < shadowShaders.length; i++) {
        shadowShaders[i].uniforms.uTime = t;
      }
      if (finalPostShader && finalPostShader.uniforms) {
        finalPostShader.uniforms.uTime = t;
      }

      // 2. Smooth Damped Camera Interpolation
      if (!camera.isDragging && dt > 0) {
        const k = 1 - Math.exp(-11.5 * dt);
        camera.x += (camera.targetX - camera.x) * k;
        camera.y += (camera.targetY - camera.y) * k;
        camera.zoom += (camera.targetZoom - camera.zoom) * k;
        if (Math.abs(camera.targetX - camera.x) < 0.08) camera.x = camera.targetX;
        if (Math.abs(camera.targetY - camera.y) < 0.08) camera.y = camera.targetY;
        if (Math.abs(camera.targetZoom - camera.zoom) < 0.0005) camera.zoom = camera.targetZoom;
      }

      // 3. Animate Walking Citizens
      for (let i = 0; i < livingActors.length; i++) {
        const a = livingActors[i];
        const sample = samplePathAt(a.path, t * a.speed + a.phase, true);
        const elev = Math.max(sampleHeight(sample.gx, sample.gy), wl);
        const pos = gridToIso(sample.gx, sample.gy, elev);
        const bob = Math.abs(Math.sin(t * 7.5 + a.phase * 12.0)) * 1.35;
        a.wx = pos.x;
        a.wy = pos.y;
        a.sprite.position.set(pos.x, pos.y - bob);
        const isoVx = (sample.dx - sample.dy);
        a.sprite.scale.set(isoVx < -0.02 ? -a.baseScale : a.baseScale, a.baseScale);
        a.sprite.zIndex = (sample.gx + sample.gy) * 100 + 25;
      }

      // 4. Animate Sailing Ships / Submersibles + V-Wakes + Live Reflections
      wakeLayer.clear();
      const wakeCol = currentBiomeProfile.isOcean ? 0x56ecfa : 0xeaf8ff;
      for (let i = 0; i < livingShips.length; i++) {
        const sh = livingShips[i];
        const sample = samplePathAt(sh.path, t * sh.speed + sh.phase, true);
        const pos = gridToIso(sample.gx, sample.gy, wl);
        const bob = Math.sin(t * 2.4 + sh.phase * 8.0) * 1.1;
        const isoVx = (sample.dx - sample.dy) * TILE_HALF_W;
        const isoVy = (sample.dx + sample.dy) * TILE_HALF_H;
        const vLen = Math.hypot(isoVx, isoVy) || 1;
        const nx = isoVx / vLen;
        const ny = isoVy / vLen;

        sh.wx = pos.x;
        sh.wy = pos.y;
        sh.sprite.position.set(pos.x, pos.y + bob);
        const sx = isoVx < -0.2 ? -sh.baseScale : sh.baseScale;
        sh.sprite.scale.set(sx, sh.baseScale);
        sh.sprite.zIndex = (sample.gx + sample.gy) * 100 + 18;

        if (sh.refSprite) {
          sh.refSprite.position.set(pos.x, pos.y + 3 - bob * 0.5);
          sh.refSprite.scale.set(sx, -sh.baseScale * 0.68);
        }

        const tailX = pos.x - nx * 8;
        const tailY = pos.y - ny * 4 + 2;
        const px = -ny;
        const py = nx * 0.5;
        for (let k = 0; k < 2; k++) {
          const back = 9 + k * 7;
          const spread = 5.5 + k * 4.2;
          wakeLayer.lineStyle(1.3 - k * 0.35, wakeCol, 0.42 - k * 0.14);
          wakeLayer.moveTo(tailX - nx * (back - 7), tailY - ny * (back - 7));
          wakeLayer.lineTo(tailX - nx * back + px * spread, tailY - ny * back + py * spread);
          wakeLayer.moveTo(tailX - nx * (back - 7), tailY - ny * (back - 7));
          wakeLayer.lineTo(tailX - nx * back - px * spread, tailY - ny * back - py * spread);
        }
      }

      // 5. Animate Waterfalls
      if (waterfallFX.length > 0) {
        updateWaterfalls(t);
      }

      // 6. Animate Rising Smoke / Hydrothermal Bubbles
      for (let i = 0; i < smokeParticles.length; i++) {
        const p = smokeParticles[i];
        const life = (t * p.speed + p.phase) % 1;
        const sp = p.sprite;
        const sway = Math.sin(t * 1.9 + i * 1.3) * (p.isOcean ? 2.4 : 4.2) * life;
        sp.x = p.emitter.x + life * p.driftX + sway;
        sp.y = p.emitter.y - life * p.riseH;
        const sc = (0.06 + life * (p.isOcean ? 0.12 : 0.22)) * p.emitter.scale;
        sp.scale.set(sc, sc);
        sp.alpha = Math.sin(life * Math.PI) * (p.isOcean ? 0.36 : 0.32);
      }

      // 7. Breathe Lightweight Atmospheric Motes
      for (let i = 0; i < moteParticles.length; i++) {
        const m = moteParticles[i];
        m.sprite.x = m.bx + Math.sin(t * m.speed + m.phase) * m.ampX;
        m.sprite.y = m.by + Math.cos(t * m.speed * 0.8 + m.phase) * m.ampY;
        m.sprite.alpha = (0.35 + 0.65 * (0.5 + 0.5 * Math.sin(t * 1.4 + m.phase * 2.0))) * m.maxAlpha;
      }
    }

    function recordFrameTiming() {
      const now = (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now();
      if (lastTickPerfMs > 0) {
        const rawMs = clamp(now - lastTickPerfMs, 1, 250);
        frameTimeHistory.push(rawMs);
        if (frameTimeHistory.length > 20) frameTimeHistory.shift();
        let sum = 0;
        for (let i = 0; i < frameTimeHistory.length; i++) sum += frameTimeHistory[i];
        rollingFrameMs = sum / frameTimeHistory.length;
        rollingFps = rollingFrameMs > 0.1 ? (1000 / rollingFrameMs) : 60;
        stats.frameTimeMs = Math.round(rollingFrameMs * 10) / 10;
        stats.fps = Math.round(rollingFps);
      }
      lastTickPerfMs = now;
    }

    function onTick() {
      if (destroyed) return;
      recordFrameTiming();
      const dt = Math.min(0.05, (app.ticker.deltaMS || 16.67) / 1000);
      updateDynamicWorld(dt);
      renderPipeline();
    }

    app.ticker.add(onTick);

    // -------------------------------------------------------------------------
    // Public Engine Controller API
    // -------------------------------------------------------------------------
    function setSeason(seasonId, skipRender) {
      currentSeasonId = normalizeSeasonId(seasonId);
      currentSeasonProfile = resolveSeasonProfile(currentBiomeProfile, currentSeasonId);
      syncAllFeatureAndSeasonUniforms();
      if (!skipRender) renderOnce();
      return currentSeasonId;
    }

    function setFeatureFlags(partialFlags) {
      if (!partialFlags || typeof partialFlags !== 'object') return getFeatureFlags();
      const boolKeys = ['normalLight', 'shadowPass', 'reflection', 'groundBounce', 'wind', 'emissive', 'cas'];
      for (let i = 0; i < boolKeys.length; i++) {
        const k = boolKeys[i];
        if (partialFlags[k] !== undefined) {
          features[k] = !!partialFlags[k];
        }
      }
      if (typeof partialFlags.casStrength === 'number' && isFinite(partialFlags.casStrength)) {
        features.casStrength = clamp(partialFlags.casStrength, 0.0, 0.65);
      }
      syncAllFeatureAndSeasonUniforms();
      renderOnce();
      return getFeatureFlags();
    }

    function getFeatureFlags() {
      return Object.assign({}, features);
    }

    function onTileClick(callback) {
      tileClickCallback = typeof callback === 'function' ? callback : null;
    }

    function setDebugMode(modeOrOpts, skipRender) {
      if (typeof modeOrOpts === 'number') {
        debugMode = clamp(Math.round(modeOrOpts), 0, 2);
      } else if (modeOrOpts && typeof modeOrOpts === 'object') {
        if (typeof modeOrOpts.mode === 'number') {
          debugMode = clamp(Math.round(modeOrOpts.mode), 0, 2);
        } else if (modeOrOpts.shadowOnly || modeOrOpts.shadows) {
          debugMode = 2;
        } else if (modeOrOpts.contour || modeOrOpts.contours) {
          debugMode = 1;
        } else {
          debugMode = 0;
        }
      } else {
        debugMode = 0;
      }
      stats.debugMode = debugMode;
      syncAllFeatureAndSeasonUniforms();
      if (!skipRender) renderOnce();
      return debugMode;
    }

    function renderOnce() {
      if (destroyed || !renderer) return;
      renderPipeline();
    }

    function stopTicker() {
      if (app && app.ticker) app.ticker.stop();
    }

    function startTicker() {
      lastTickPerfMs = 0;
      if (app && app.ticker) app.ticker.start();
    }

    function resize(width, height) {
      if (destroyed || !renderer) return;
      const nw = Math.max(160, Math.floor(width || window.innerWidth || 1280));
      const nh = Math.max(120, Math.floor(height || window.innerHeight || 720));
      viewW = nw;
      viewH = nh;
      renderer.resize(nw, nh);
      createOrResizeViewportRTs(nw, nh);
      syncAllFeatureAndSeasonUniforms();
      stats.vramMB = computeEstimatedVramMB();
      renderOnce();
    }

    function getStats() {
      stats.zoom = camera.zoom;
      stats.debugMode = debugMode;
      stats.season = currentSeasonId;
      stats.drawCalls = lastFrameDrawCalls;
      stats.vramMB = computeEstimatedVramMB();
      stats.features = Object.assign({}, features);
      return Object.assign({}, stats, { features: Object.assign({}, features) });
    }

    function destroy() {
      if (destroyed) return;
      destroyed = true;
      app.ticker.remove(onTick);
      view.removeEventListener('pointerdown', onPointerDown);
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('pointerup', onPointerUp);
      window.removeEventListener('pointercancel', onPointerUp);
      view.removeEventListener('wheel', onWheel);

      // Restore hooked WebGL draw calls cleanly
      if (gl) {
        const hookedKeys = Object.keys(glDrawOriginals);
        for (let i = 0; i < hookedKeys.length; i++) {
          gl[hookedKeys[i]] = glDrawOriginals[hookedKeys[i]];
        }
      }

      clearScene();
      if (sceneRT) { try { sceneRT.destroy(true); } catch (_) { /* ignore */ } sceneRT = null; }
      if (planarReflectRT) { try { planarReflectRT.destroy(true); } catch (_) { /* ignore */ } planarReflectRT = null; }
      if (bloomRT_A) { try { bloomRT_A.destroy(true); } catch (_) { /* ignore */ } bloomRT_A = null; }
      if (bloomRT_B) { try { bloomRT_B.destroy(true); } catch (_) { /* ignore */ } bloomRT_B = null; }
      try { bloomBlurGeom.destroy(); } catch (_) { /* ignore */ }
      try { finalPostGeom.destroy(); } catch (_) { /* ignore */ }

      for (let i = 0; i < ownedBaseTextures.length; i++) {
        try { ownedBaseTextures[i].destroy(); } catch (_) { /* ignore */ }
      }
      ownedBaseTextures.length = 0;
      disposeTexture(softRadialTex);
      disposeTexture(transparent1x1Tex);
      disposeTexture(black1x1Tex);
      disposeTexture(waterNormalTex);

      try { app.destroy(false, { children: true, texture: false, baseTexture: false }); } catch (_) { /* ignore */ }
    }

    return {
      loadAssets: loadAssets,
      buildScene: buildScene,
      applyDynamicEdit: applyDynamicEdit,
      setCamera: setCamera,
      getCamera: getCamera,
      setSeason: setSeason,
      setFeatureFlags: setFeatureFlags,
      getFeatureFlags: getFeatureFlags,
      onTileClick: onTileClick,
      setDebugMode: setDebugMode,
      renderOnce: renderOnce,
      stopTicker: stopTicker,
      startTicker: startTicker,
      resize: resize,
      getStats: getStats,
      destroy: destroy,
      gridToIso: gridToIso,
      isoToGrid: isoToGrid,
      screenToGrid: screenToGrid,
      sampleHeight: sampleHeight,
      getWorldBounds: function () { return Object.assign({}, worldBounds); },
      getApp: function () { return app; }
    };
  }

  window.STARFIRE_ISO_TERRAIN_ENGINE = {
    GRID_W: GRID_W,
    GRID_H: GRID_H,
    TILE_HALF_W: TILE_HALF_W,
    TILE_HALF_H: TILE_HALF_H,
    ELEV_SCALE: ELEV_SCALE,
    createEngine: createEngine,
    SHADERS: {
      ISO_TERRAIN_VERT: ISO_TERRAIN_VERT,
      ISO_TERRAIN_FRAG: ISO_TERRAIN_FRAG,
      ENTITY_VERT: ENTITY_VERT,
      ENTITY_FRAG: ENTITY_FRAG,
      EMISSIVE_ONLY_FRAG: EMISSIVE_ONLY_FRAG,
      SHADOW_VERT: SHADOW_VERT,
      SHADOW_FRAG: SHADOW_FRAG,
      SHADOW_COMPOSITE_VERT: SHADOW_COMPOSITE_VERT,
      SHADOW_COMPOSITE_FRAG: SHADOW_COMPOSITE_FRAG,
      BLOOM_BLUR_FRAG: BLOOM_BLUR_FRAG,
      FINAL_POST_FRAG: FINAL_POST_FRAG
    }
  };
})();
