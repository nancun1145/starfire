/**
 * 《星火》 Engine 2.0 — Procedural Planet Tile Elevation Map Generator
 * Module: js/world/planet_map_gen.js
 * Exposes: window.STARFIRE_PLANET_MAP_GEN (and CommonJS module.exports)
 *
 * Generates a deterministic 96×96 isometric elevation terrain, normalized 6-material + 2-detail
 * splat maps, low-frequency macro variation map, A* road network, Hero Bridge, Waterfall Cliff,
 * flattened non-overlapping districts/buildings, dense natural flora, ships, and living actors.
 */
(function (root) {
  'use strict';

  // =========================================================================
  // 1. FROZEN ENGINE CONSTANTS (MUST match js/world/iso_terrain_engine.js)
  // =========================================================================
  const GRID_W = 96;
  const GRID_H = 96;
  const TILE_W = 24;
  const TILE_H = 12;
  const TILE_HALF_W = 12;
  const TILE_HALF_H = 6;
  const ELEV_SCALE = 26;
  const WATER_LEVEL = 0.0;

  // Occupancy grid codes
  const OCC_FREE = 0;
  const OCC_WATER = 1;
  const OCC_CLIFF = 2;
  const OCC_ROAD = 3;
  const OCC_BUILDING = 4;
  const OCC_FARM = 5;
  const OCC_BRIDGE = 6;

  function gridToWorld(gx, gy, elev) {
    const e = elev || 0;
    const dx = gx - GRID_W * 0.5;
    const dy = gy - GRID_H * 0.5;
    return {
      x: (dx - dy) * TILE_HALF_W,
      y: (dx + dy) * TILE_HALF_H - e * ELEV_SCALE,
    };
  }

  function worldToGrid(wx, wy, elev) {
    const e = elev || 0;
    const adjY = wy + e * ELEV_SCALE;
    const dx = (wx / TILE_HALF_W + adjY / TILE_HALF_H) * 0.5;
    const dy = (adjY / TILE_HALF_H - wx / TILE_HALF_W) * 0.5;
    return {
      gx: dx + GRID_W * 0.5,
      gy: dy + GRID_H * 0.5,
    };
  }

  // =========================================================================
  // 2. MATH & DETERMINISTIC SEEDED PRNG + GRADIENT FBM / DOMAIN WARP NOISE
  // =========================================================================
  function clamp(v, lo, hi) {
    return v < lo ? lo : (v > hi ? hi : v);
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function smoothstep(edge0, edge1, x) {
    if (edge0 === edge1) return x < edge0 ? 0 : 1;
    const t = clamp((x - edge0) / (edge1 - edge0), 0, 1);
    return t * t * (3 - 2 * t);
  }

  function hashSeed(seed, salt) {
    let h = ((seed | 0) ^ 0x9e3779b9) >>> 0;
    if (salt !== undefined && salt !== null) {
      if (typeof salt === 'string') {
        for (let i = 0; i < salt.length; i++) {
          h = Math.imul(h ^ salt.charCodeAt(i), 0x85ebca6b) >>> 0;
          h ^= h >>> 13;
        }
      } else {
        h = Math.imul(h ^ (salt | 0), 0x85ebca6b) >>> 0;
      }
    }
    h = Math.imul(h ^ (h >>> 16), 0x85ebca6b) >>> 0;
    h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35) >>> 0;
    return (h ^ (h >>> 16)) >>> 0;
  }

  function createSeededRng(seed, salt) {
    let a = hashSeed(seed, salt) || 1;
    return function rng() {
      a |= 0;
      a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function createNoise2D(seed, salt) {
    const rng = createSeededRng(seed, salt || 'noise');
    const perm = new Uint8Array(512);
    const p = new Uint8Array(256);
    for (let i = 0; i < 256; i++) p[i] = i;
    for (let i = 255; i > 0; i--) {
      const j = Math.floor(rng() * (i + 1));
      const tmp = p[i];
      p[i] = p[j];
      p[j] = tmp;
    }
    for (let i = 0; i < 512; i++) perm[i] = p[i & 255];

    // 16 evenly spaced unit gradients for smooth isotropic derivatives
    const gxGrad = new Float32Array(16);
    const gyGrad = new Float32Array(16);
    for (let i = 0; i < 16; i++) {
      const ang = (i / 16) * Math.PI * 2;
      gxGrad[i] = Math.cos(ang);
      gyGrad[i] = Math.sin(ang);
    }

    function fade(t) {
      return t * t * t * (t * (t * 6 - 15) + 10);
    }

    function grad(hash, x, y) {
      const idx = hash & 15;
      return gxGrad[idx] * x + gyGrad[idx] * y;
    }

    function noise2D(x, y) {
      const xi = Math.floor(x);
      const yi = Math.floor(y);
      const X = xi & 255;
      const Y = yi & 255;
      const xf = x - xi;
      const yf = y - yi;
      const u = fade(xf);
      const v = fade(yf);

      const aa = perm[perm[X] + Y];
      const ab = perm[perm[X] + Y + 1];
      const ba = perm[perm[X + 1] + Y];
      const bb = perm[perm[X + 1] + Y + 1];

      const x1 = lerp(grad(aa, xf, yf), grad(ba, xf - 1, yf), u);
      const x2 = lerp(grad(ab, xf, yf - 1), grad(bb, xf - 1, yf - 1), u);
      return lerp(x1, x2, v);
    }

    function fbm(x, y, octaves, lacunarity, gain) {
      const oct = octaves || 4;
      const lac = lacunarity || 2.02;
      const gn = gain || 0.5;
      let sum = 0;
      let amp = 0.5;
      let freq = 1.0;
      let norm = 0;
      for (let i = 0; i < oct; i++) {
        sum += amp * noise2D(x * freq, y * freq);
        norm += amp;
        freq *= lac;
        amp *= gn;
      }
      return norm > 0 ? sum / norm : 0;
    }

    function ridged(x, y, octaves) {
      const oct = octaves || 4;
      let sum = 0;
      let amp = 0.5;
      let freq = 1.0;
      let norm = 0;
      for (let i = 0; i < oct; i++) {
        const n = 1.0 - Math.abs(noise2D(x * freq, y * freq));
        sum += amp * n * n;
        norm += amp;
        freq *= 2.05;
        amp *= 0.5;
      }
      return norm > 0 ? sum / norm : 0;
    }

    function warpedFbm(x, y, octaves, warpScale, warpAmp) {
      const ws = warpScale || 0.7;
      const wa = warpAmp || 0.55;
      const wx = fbm(x * ws + 5.2, y * ws + 1.3, 3);
      const wy = fbm(x * ws + 13.7, y * ws + 9.4, 3);
      return fbm(x + wx * wa, y + wy * wa, octaves || 4);
    }

    return { noise2D, fbm, ridged, warpedFbm };
  }

  // Smooth step quantization for Martian mesa strata / agricultural terraces
  function smoothTerrace(h, step, sharpness) {
    const s = h / step;
    const base = Math.floor(s);
    const frac = s - base;
    const k = clamp(sharpness, 0.05, 0.95);
    const t = smoothstep(0.5 - k * 0.5, 0.5 + k * 0.5, frac);
    return (base + t) * step;
  }

  // =========================================================================
  // 3. BUILT-IN SAFE FALLBACK BIOMES (100% REAL VALID ATLAS SPRITE KEYS)
  //    Verified against:
  //      - assets/atlases/aoe2_land_atlas.json
  //      - assets/atlases/aoe2_ocean_atlas.json
  //      - assets/atlases/hd_actors_atlas.json
  // =========================================================================
  const LAND_SPRITE_MAP = {
    hearth: 'aoe_camp_hearth',
    hut: 'aoe_e1_hut',
    longhouse: 'aoe_e1_longhouse',
    house: 'aoe_e2_house',
    villa: 'aoe_e2_villa',
    townHall: 'aoe_e2_villa',
    insula: 'aoe_e3_insula',
    granary: 'aoe_e1_granary',
    workshop: 'aoe_e1_workshop',
    kiln: 'aoe_e1_kiln',
    windmill: 'aoe_e2_windmill',
    market: 'aoe_e2_market',
    foundry: 'aoe_e2_foundry',
    temple: 'aoe_e2_temple',
    harbor: 'aoe_e2_harbor',
    furnace: 'aoe_e3_furnace',
    academy: 'aoe_e3_academy',
    fortress: 'aoe_e3_fortress',
    mine: 'aoe_e3_mine',
    wonderStone: 'aoe_wonder_stone',
    wonderBronze: 'aoe_wonder_bronze',
    wonderCitadel: 'aoe_wonder_citadel',
    tower: 'aoe_tower_stone',
    wallNe: 'aoe_wall_ne',
    wallNw: 'aoe_wall_nw',
    gateNe: 'aoe_gate_ne',
    gateNw: 'aoe_gate_nw',
    aqueduct: 'aoe_aqueduct_arch',
    pavilion: 'aoe_pavilion_tent',
    trees: [
      'aoe_tree_oak_1',
      'aoe_tree_oak_2',
      'aoe_tree_pine_1',
      'aoe_tree_cypress_1',
      'aoe_tree_autumn_1',
      'aoe_tree_autumn_2',
    ],
    groves: ['aoe_grove_green', 'aoe_grove_autumn'],
    rocks: ['aoe_bush_rock_1'],
    stumps: ['aoe_stump_logs_1', 'aoe_stump_logs_2'],
    actors: ['hd_cit_human', 'hd_cit_human', 'hd_cit_beast', 'hd_cit_avian'],
    caravan: 'hd_prop_caravan',
    wildlife: ['hd_prop_sheep', 'hd_prop_deer'],
    ships: ['hd_prop_galley', 'hd_prop_carrack'],
  };

  const OCEAN_SPRITE_MAP = {
    hearth: 'aoe_o_hearth',
    hut: 'aoe_o_e1_hut',
    longhouse: 'aoe_o_e1_hall',
    house: 'aoe_o_e2_house',
    villa: 'aoe_o_e2_villa',
    townHall: 'aoe_o_e2_villa',
    insula: 'aoe_o_e3_insula',
    granary: 'aoe_o_e1_granary',
    workshop: 'aoe_o_e1_workshop',
    kiln: 'aoe_o_e1_workshop',
    windmill: 'aoe_o_e2_turbine',
    market: 'aoe_o_e2_market',
    foundry: 'aoe_o_e2_foundry',
    temple: 'aoe_o_e2_temple',
    harbor: 'aoe_o_e2_port',
    furnace: 'aoe_o_e3_furnace',
    academy: 'aoe_o_e3_academy',
    fortress: 'aoe_o_e3_fortress',
    mine: 'aoe_o_e3_mine',
    wonderStone: 'aoe_o_wonder_1',
    wonderBronze: 'aoe_o_wonder_2',
    wonderCitadel: 'aoe_o_wonder_3',
    tower: 'aoe_o_tower',
    wallNe: 'aoe_o_wall_ne',
    wallNw: 'aoe_o_wall_nw',
    gateNe: 'aoe_o_gate_ne',
    gateNw: 'aoe_o_gate_nw',
    aqueduct: 'aoe_o_conduit',
    pavilion: 'aoe_o_e1_hut',
    trees: ['aoe_o_kelp_1', 'aoe_o_kelp_2', 'aoe_o_coral_1', 'aoe_o_coral_2'],
    groves: ['aoe_o_grove_1', 'aoe_o_grove_2'],
    rocks: ['aoe_o_coral_1', 'aoe_o_coral_2'],
    stumps: ['aoe_o_cleared_1'],
    actors: [
      'hd_cit_octigoran',
      'hd_cit_teuthid',
      'hd_cit_carcinid',
      'hd_cit_cetacean',
      'hd_cit_laminarian',
    ],
    caravan: 'hd_prop_ocean_convoy',
    wildlife: ['hd_prop_reef_fish', 'hd_prop_jelly', 'hd_prop_sea_ray'],
    ships: ['hd_prop_sub_bronze', 'hd_prop_sub_iron', 'hd_prop_ocean_convoy'],
  };

  const MARS_SPRITE_MAP = {
    hearth: 'mars_habitat_dome',
    hut: 'mars_habitat_dome',
    house1: 'mars_habitat_dome',
    longhouse: 'mars_habitat_dome',
    hall: 'mars_habitat_dome',
    house: 'mars_dwelling',
    house2: 'mars_dwelling',
    villa: 'mars_dwelling',
    townHall: 'mars_dwelling',
    insula: 'mars_dwelling',
    granary: 'mars_biodome',
    workshop: 'mars_habitat_dome',
    kiln: 'mars_smelter',
    windmill: 'mars_windtower',
    market: 'mars_bazaar',
    foundry: 'mars_smelter',
    temple: 'mars_citadel',
    harbor: 'mars_bazaar',
    furnace: 'mars_smelter',
    academy: 'mars_biodome',
    fortress: 'mars_fortress',
    mine: 'mars_smelter',
    wonder1: 'mars_habitat_dome',
    wonder2: 'mars_citadel',
    wonder3: 'mars_citadel',
    wonderStone: 'mars_habitat_dome',
    wonderBronze: 'mars_citadel',
    wonderCitadel: 'mars_citadel',
    tower: 'mars_watchtower',
    wall_ne: 'mars_watchtower',
    wall_nw: 'mars_watchtower',
    wallNe: 'mars_watchtower',
    wallNw: 'mars_watchtower',
    gate_ne: 'mars_fortress',
    gate_nw: 'mars_fortress',
    gateNe: 'mars_fortress',
    gateNw: 'mars_fortress',
    aqueduct: 'mars_biodome',
    pavilion: 'mars_habitat_dome',
    trees: ['hero_mars_flora_1', 'hero_mars_flora_2', 'clutter_mars_boulders'],
    groves: ['hero_mars_flora_1', 'hero_mars_flora_2'],
    rocks: ['clutter_mars_boulders'],
    stumps: ['clutter_mars_boulders'],
    actors: ['hd_cit_human', 'hd_cit_reptile', 'hd_cit_insect'],
    caravan: 'hd_prop_caravan',
    wildlife: ['hd_prop_deer'],
    ships: ['hd_prop_sub_bronze', 'hd_prop_sub_iron'],
  };

  const FALLBACK_BIOMES = {
    temperate_earth: {
      id: 'temperate_earth',
      name: '温带地球',
      isOcean: false,
      isMars: false,
      heroBridgeKey: 'hero_bridge_earth',
      heroWaterfallKey: 'hero_waterfall_earth',
      heroPlazaKey: 'hero_plaza_fountain_earth',
      farmPlotKeys: ['hero_wheat_field_earth', 'hero_vineyard_earth'],
      clutterKeys: {
        crates: 'clutter_earth_crates',
        boulders: 'clutter_earth_boulders',
        reeds: 'clutter_earth_reeds',
        marker: 'clutter_earth_obelisk',
        cypress: 'prop_earth_cypress',
        thicket: 'prop_earth_thicket',
      },
      landmarkKeys: {
        ruins: 'prop_earth_ruins',
        jetty: 'prop_earth_jetty',
        cypress: 'prop_earth_cypress',
      },
      // Exact NB3 measured averages: [base_ground, rich_soil, cliff_rock, shore_sand, cobble_plaza, farmland_furrow]
      bounceRgb: [
        [0.411, 0.475, 0.191],
        [0.333, 0.275, 0.160],
        [0.540, 0.474, 0.377],
        [0.807, 0.694, 0.520],
        [0.754, 0.649, 0.505],
        [0.444, 0.314, 0.189],
      ],
      buildingTint: 0xffffff,
      treeTint: 0xffffff,
      dynamicBuildCatalog: [
        { id: 'earth_house2', name: '石木民居', role: 'house2', spriteKey: 'aoe_e2_house', radius: 2.0, scale: 0.84, padMat: 'dirt' },
        { id: 'earth_villa', name: '城邦庄园', role: 'villa', spriteKey: 'aoe_e2_villa', radius: 2.3, scale: 0.88, padMat: 'plaza' },
        { id: 'earth_market', name: '集市广场', role: 'market', spriteKey: 'aoe_e2_market', radius: 2.5, scale: 0.90, padMat: 'plaza' },
        { id: 'earth_windmill', name: '磨坊风车', role: 'windmill', spriteKey: 'aoe_e2_windmill', radius: 2.1, scale: 0.86, padMat: 'dirt' },
        { id: 'earth_temple', name: '圣殿神庙', role: 'temple', spriteKey: 'aoe_e2_temple', radius: 2.5, scale: 0.88, padMat: 'plaza' },
        { id: 'earth_tower', name: '瞭望石塔', role: 'tower', spriteKey: 'aoe_tower_stone', radius: 2.0, scale: 0.86, padMat: 'plaza' },
      ],
      floraKeys: [
        { key: 'aoe_grove_green', source: 'atlas', scale: 1.02, weight: 0.18 },
        { key: 'prop_earth_thicket', source: 'atlas', scale: 1.02, weight: 0.22 },
        { key: 'aoe_grove_autumn', source: 'atlas', scale: 0.96, weight: 0.10 },
        { key: 'aoe_tree_oak_1', source: 'atlas', scale: 1.02, weight: 0.18 },
        { key: 'aoe_tree_oak_2', source: 'atlas', scale: 0.98, weight: 0.14 },
        { key: 'aoe_tree_autumn_1', source: 'atlas', scale: 0.95, weight: 0.07 },
        { key: 'aoe_tree_pine_1', source: 'atlas', scale: 0.96, weight: 0.05 },
        { key: 'aoe_tree_cypress_1', source: 'atlas', scale: 0.95, weight: 0.04 },
        { key: 'aoe_bush_rock_1', source: 'atlas', scale: 0.90, weight: 0.02 },
      ],
      spriteMap: LAND_SPRITE_MAP,
    },
    pelagic_reef: {
      id: 'pelagic_reef',
      name: '纯水栖深海',
      isOcean: true,
      isMars: false,
      heroBridgeKey: 'hero_bridge_ocean',
      heroWaterfallKey: 'hero_waterfall_ocean',
      heroPlazaKey: 'hero_plaza_shrine_ocean',
      farmPlotKeys: ['hero_kelp_garden_ocean'],
      clutterKeys: {
        crates: 'clutter_ocean_crates',
        boulders: 'clutter_ocean_boulders',
        reeds: 'clutter_ocean_reeds',
        marker: 'clutter_ocean_lantern',
        thicket: 'prop_ocean_reef_thicket',
      },
      landmarkKeys: {
        ruins: 'prop_ocean_ruins_arch',
        vent: 'prop_ocean_hydro_vent',
        jetty: 'prop_ocean_jetty',
      },
      // Exact NB3 measured averages — strictly cool cyan/teal/blue
      bounceRgb: [
        [0.321, 0.647, 0.674],
        [0.149, 0.303, 0.330],
        [0.168, 0.252, 0.293],
        [0.687, 0.815, 0.810],
        [0.384, 0.504, 0.527],
        [0.081, 0.369, 0.398],
      ],
      buildingTint: 0xffffff,
      treeTint: 0xdff6ff,
      dynamicBuildCatalog: [
        { id: 'ocean_house2', name: '珊瑚居室', role: 'house2', spriteKey: 'aoe_o_e2_house', radius: 2.0, scale: 0.84, padMat: 'dirt' },
        { id: 'ocean_villa', name: '海渊行宫', role: 'villa', spriteKey: 'aoe_o_e2_villa', radius: 2.3, scale: 0.88, padMat: 'plaza' },
        { id: 'ocean_market', name: '深海集市', role: 'market', spriteKey: 'aoe_o_e2_market', radius: 2.5, scale: 0.90, padMat: 'plaza' },
        { id: 'ocean_turbine', name: '洋流涡轮', role: 'windmill', spriteKey: 'aoe_o_e2_turbine', radius: 2.1, scale: 0.86, padMat: 'dirt' },
        { id: 'ocean_temple', name: '潮汐圣殿', role: 'temple', spriteKey: 'aoe_o_e2_temple', radius: 2.5, scale: 0.88, padMat: 'plaza' },
        { id: 'ocean_tower', name: '深渊哨塔', role: 'tower', spriteKey: 'aoe_o_tower', radius: 2.0, scale: 0.86, padMat: 'plaza' },
      ],
      floraKeys: [
        { key: 'prop_ocean_reef_thicket', source: 'atlas', scale: 1.02, weight: 0.22 },
        { key: 'aoe_o_grove_1', source: 'atlas', scale: 1.00, weight: 0.16 },
        { key: 'aoe_o_grove_2', source: 'atlas', scale: 0.96, weight: 0.14 },
        { key: 'aoe_o_kelp_1', source: 'atlas', scale: 1.00, weight: 0.18 },
        { key: 'aoe_o_kelp_2', source: 'atlas', scale: 0.98, weight: 0.14 },
        { key: 'aoe_o_coral_1', source: 'atlas', scale: 0.95, weight: 0.08 },
        { key: 'aoe_o_coral_2', source: 'atlas', scale: 0.95, weight: 0.08 },
      ],
      spriteMap: OCEAN_SPRITE_MAP,
    },
    crimson_mars: {
      id: 'crimson_mars',
      name: '赤红火星',
      isOcean: false,
      isMars: true,
      heroBridgeKey: 'hero_bridge_mars',
      heroWaterfallKey: 'hero_waterfall_mars',
      heroPlazaKey: 'hero_plaza_relay_mars',
      farmPlotKeys: ['hero_mars_greenhouse_plot'],
      clutterKeys: {
        crates: 'clutter_mars_solar',
        boulders: 'clutter_mars_boulders',
        reeds: 'clutter_mars_boulders',
        marker: 'clutter_mars_condenser',
        rover: 'clutter_mars_rover',
        solar: 'clutter_mars_solar',
      },
      landmarkKeys: {
        ruins: 'clutter_mars_condenser',
        station: 'clutter_mars_solar',
        rover: 'clutter_mars_rover',
      },
      // Exact NB3 measured averages
      bounceRgb: [
        [0.673, 0.376, 0.248],
        [0.372, 0.226, 0.156],
        [0.495, 0.298, 0.211],
        [0.841, 0.639, 0.463],
        [0.532, 0.388, 0.299],
        [0.267, 0.245, 0.184],
      ],
      buildingTint: 0xffffff,
      treeTint: 0xffffff,
      dynamicBuildCatalog: [
        { id: 'mars_dwelling', name: '穹顶民居', role: 'house2', spriteKey: 'mars_dwelling', radius: 2.0, scale: 0.87, padMat: 'dirt' },
        { id: 'mars_habitat', name: '拓荒生态舱', role: 'villa', spriteKey: 'mars_habitat_dome', radius: 2.3, scale: 0.88, padMat: 'plaza' },
        { id: 'mars_bazaar', name: '星港集市', role: 'market', spriteKey: 'mars_bazaar', radius: 2.5, scale: 0.90, padMat: 'plaza' },
        { id: 'mars_windtower', name: '风能气塔', role: 'windmill', spriteKey: 'mars_windtower', radius: 2.1, scale: 0.88, padMat: 'dirt' },
        { id: 'mars_biodome', name: '生态培育穹顶', role: 'temple', spriteKey: 'mars_biodome', radius: 2.4, scale: 0.89, padMat: 'plaza' },
        { id: 'mars_watchtower', name: '赤漠哨塔', role: 'tower', spriteKey: 'mars_watchtower', radius: 2.0, scale: 0.88, padMat: 'plaza' },
      ],
      floraKeys: [
        { key: 'hero_mars_flora_1', source: 'atlas', scale: 1.00, weight: 0.40 },
        { key: 'hero_mars_flora_2', source: 'atlas', scale: 0.95, weight: 0.38 },
        { key: 'clutter_mars_boulders', source: 'atlas', scale: 0.92, weight: 0.22 },
      ],
      spriteMap: MARS_SPRITE_MAP,
    },
  };

  // Backward-compatible alias for legacy abyssal_ocean callers
  FALLBACK_BIOMES.abyssal_ocean = FALLBACK_BIOMES.pelagic_reef;

  function normalizeBiomeId(biomeId) {
    if (!biomeId) return 'temperate_earth';
    const raw = String(biomeId).trim().toLowerCase();
    if (
      raw === 'temperate_earth' ||
      raw === 'temperate_land' ||
      raw === 'earth' ||
      raw === 'land' ||
      raw === 'temperate'
    ) {
      return 'temperate_earth';
    }
    if (
      raw === 'pelagic_reef' ||
      raw === 'abyssal_ocean' ||
      raw === 'ocean' ||
      raw === 'deep_ocean' ||
      raw === 'ocean_abyss' ||
      raw === 'pelagic' ||
      raw.indexOf('pelagic') >= 0 ||
      raw.indexOf('reef') >= 0 ||
      raw.indexOf('ocean') >= 0 ||
      raw.indexOf('abyss') >= 0
    ) {
      return 'pelagic_reef';
    }
    if (
      raw === 'crimson_mars' ||
      raw === 'mars' ||
      raw === 'red_mars' ||
      raw === 'martian' ||
      raw === 'martian_desert' ||
      raw.indexOf('mars') >= 0 ||
      raw.indexOf('crimson') >= 0
    ) {
      return 'crimson_mars';
    }
    return biomeId;
  }

  function getFallbackBiome(biomeId) {
    const norm = normalizeBiomeId(biomeId);
    return FALLBACK_BIOMES[norm] || FALLBACK_BIOMES.temperate_earth;
  }

  function resolveBiome(biomeId, explicitBiome) {
    const normRequested = normalizeBiomeId(biomeId);
    const fallback = getFallbackBiome(normRequested);
    let regBiome = explicitBiome || null;
    if (!regBiome && root && root.STARFIRE_BIOME_REGISTRY) {
      const reg = root.STARFIRE_BIOME_REGISTRY;
      if (typeof reg.getBiome === 'function') {
        regBiome = reg.getBiome(normRequested) || reg.getBiome(biomeId) || null;
      } else if (reg.BIOMES) {
        regBiome = reg.BIOMES[normRequested] || reg.BIOMES[biomeId] || null;
      }
    }
    if (!regBiome) return fallback;

    // Extract 6 bounceRgb vectors cleanly regardless of registry schema shape
    const bounceRgb = extractBounceRgb(regBiome, fallback.bounceRgb);
    const mergedSpriteMap = Object.assign({}, fallback.spriteMap, regBiome.spriteMap || {});
    if (Array.isArray(regBiome.treeKeys) && regBiome.treeKeys.length) {
      mergedSpriteMap.trees = regBiome.treeKeys;
    }
    if (Array.isArray(regBiome.groveKeys) && regBiome.groveKeys.length) {
      mergedSpriteMap.groves = regBiome.groveKeys;
    }
    if (Array.isArray(regBiome.rockKeys) && regBiome.rockKeys.length) {
      mergedSpriteMap.rocks = regBiome.rockKeys;
    }
    if (Array.isArray(regBiome.actorKeys) && regBiome.actorKeys.length) {
      mergedSpriteMap.actors = regBiome.actorKeys;
    }
    if (Array.isArray(regBiome.shipKeys) && regBiome.shipKeys.length) {
      mergedSpriteMap.ships = regBiome.shipKeys;
    }

    const rawId = regBiome.id || fallback.id;
    const id = normalizeBiomeId(rawId);
    const isOcean =
      typeof regBiome.isOcean === 'boolean'
        ? regBiome.isOcean
        : id === 'pelagic_reef';
    const isMars =
      typeof regBiome.isMars === 'boolean'
        ? regBiome.isMars
        : id === 'crimson_mars';

    return Object.assign({}, fallback, regBiome, {
      id,
      isOcean,
      isMars,
      heroBridgeKey: regBiome.heroBridgeKey || fallback.heroBridgeKey,
      heroWaterfallKey: regBiome.heroWaterfallKey || fallback.heroWaterfallKey,
      heroPlazaKey: regBiome.heroPlazaKey || fallback.heroPlazaKey,
      farmPlotKeys: Array.isArray(regBiome.farmPlotKeys) && regBiome.farmPlotKeys.length
        ? regBiome.farmPlotKeys.slice()
        : fallback.farmPlotKeys.slice(),
      clutterKeys: Object.assign({}, fallback.clutterKeys || {}, regBiome.clutterKeys || {}),
      landmarkKeys: Object.assign({}, fallback.landmarkKeys || {}, regBiome.landmarkKeys || {}),
      floraKeys: Array.isArray(regBiome.floraKeys) && regBiome.floraKeys.length
        ? regBiome.floraKeys
        : fallback.floraKeys,
      dynamicBuildCatalog: Array.isArray(regBiome.dynamicBuildCatalog) && regBiome.dynamicBuildCatalog.length
        ? regBiome.dynamicBuildCatalog.slice()
        : fallback.dynamicBuildCatalog.slice(),
      bounceRgb,
      spriteMap: mergedSpriteMap,
    });
  }

  function extractBounceRgb(biome, fallbackBounce) {
    const out = [];
    const mats = biome.textures || biome.materials || biome.channels || biome.terrainMaterials || null;
    const direct = biome.bounceRgb || biome.bounceColors || null;

    for (let i = 0; i < 6; i++) {
      let c = null;
      if (Array.isArray(direct) && Array.isArray(direct[i]) && direct[i].length >= 3) {
        c = direct[i];
      } else if (Array.isArray(mats) && mats[i]) {
        const m = mats[i];
        if (Array.isArray(m.bounceRgb) && m.bounceRgb.length >= 3) c = m.bounceRgb;
        else if (Array.isArray(m.bounce) && m.bounce.length >= 3) c = m.bounce;
        else if (Array.isArray(m.rgb) && m.rgb.length >= 3) c = m.rgb;
      } else if (mats && typeof mats === 'object') {
        const keys = [
          'base_ground',
          'rich_soil',
          'cliff_rock',
          'shore_sand',
          'cobble_plaza',
          'farmland_furrow',
        ];
        const m = mats[keys[i]];
        if (m && Array.isArray(m.bounceRgb) && m.bounceRgb.length >= 3) c = m.bounceRgb;
        else if (Array.isArray(m) && m.length >= 3) c = m;
      }
      if (c) {
        const scale = (c[0] > 1.01 || c[1] > 1.01 || c[2] > 1.01) ? 1 / 255 : 1;
        out.push([
          clamp(Number(c[0]) * scale, 0, 1),
          clamp(Number(c[1]) * scale, 0, 1),
          clamp(Number(c[2]) * scale, 0, 1),
        ]);
      } else {
        out.push(fallbackBounce[i].slice());
      }
    }
    return out;
  }

  function pickSpriteKey(spriteMap, aliases, fallbackKey) {
    if (spriteMap) {
      for (let i = 0; i < aliases.length; i++) {
        const val = spriteMap[aliases[i]];
        if (typeof val === 'string' && val.length > 0) return val;
      }
    }
    return fallbackKey;
  }

  function pickArrayKey(arr, rng, fallbackKey) {
    if (Array.isArray(arr) && arr.length > 0) {
      return arr[Math.floor(rng() * arr.length) % arr.length];
    }
    return fallbackKey;
  }

  // =========================================================================
  // 4. GRID A* COST-FIELD ROAD PATHFINDER (BINARY MIN-HEAP)
  // =========================================================================
  function findRoadPathAStar(startGx, startGy, goalGx, goalGy, ctx) {
    const sx = clamp(Math.round(startGx), 4, GRID_W - 5);
    const sy = clamp(Math.round(startGy), 4, GRID_H - 5);
    const gx = clamp(Math.round(goalGx), 4, GRID_W - 5);
    const gy = clamp(Math.round(goalGy), 4, GRID_H - 5);

    const N = GRID_W * GRID_H;
    const startIdx = sy * GRID_W + sx;
    const goalIdx = gy * GRID_W + gx;
    if (startIdx === goalIdx) return [{ gx: sx, gy: sy }];

    const gScore = new Float32Array(N);
    gScore.fill(1e9);
    const cameFrom = new Int32Array(N);
    cameFrom.fill(-1);
    const closed = new Uint8Array(N);

    // Binary min-heap of [nodeIdx, fScore] packed in parallel arrays
    const heapNode = new Int32Array(N * 2);
    const heapF = new Float32Array(N * 2);
    let heapLen = 0;

    function heapPush(node, f) {
      let i = heapLen++;
      heapNode[i] = node;
      heapF[i] = f;
      while (i > 0) {
        const p = (i - 1) >> 1;
        if (heapF[p] <= heapF[i]) break;
        const tn = heapNode[p];
        const tf = heapF[p];
        heapNode[p] = heapNode[i];
        heapF[p] = heapF[i];
        heapNode[i] = tn;
        heapF[i] = tf;
        i = p;
      }
    }

    function heapPop() {
      const top = heapNode[0];
      heapLen--;
      if (heapLen > 0) {
        heapNode[0] = heapNode[heapLen];
        heapF[0] = heapF[heapLen];
        let i = 0;
        while (true) {
          const l = (i << 1) + 1;
          const r = l + 1;
          let smallest = i;
          if (l < heapLen && heapF[l] < heapF[smallest]) smallest = l;
          if (r < heapLen && heapF[r] < heapF[smallest]) smallest = r;
          if (smallest === i) break;
          const tn = heapNode[i];
          const tf = heapF[i];
          heapNode[i] = heapNode[smallest];
          heapF[i] = heapF[smallest];
          heapNode[smallest] = tn;
          heapF[smallest] = tf;
          i = smallest;
        }
      }
      return top;
    }

    const { heights, slopes, occ, roadNoise, rampMask } = ctx;
    const DIRS = [
      [1, 0, 1.0],
      [-1, 0, 1.0],
      [0, 1, 1.0],
      [0, -1, 1.0],
      [1, 1, 1.4142],
      [1, -1, 1.4142],
      [-1, 1, 1.4142],
      [-1, -1, 1.4142],
    ];

    function heuristic(x, y) {
      const dx = Math.abs(x - gx);
      const dy = Math.abs(y - gy);
      return Math.max(dx, dy) + 0.4142 * Math.min(dx, dy);
    }

    function tileCost(nx, ny, nIdx) {
      if (nx < 4 || nx >= GRID_W - 4 || ny < 4 || ny >= GRID_H - 4) return 1e9;
      if (nIdx === goalIdx || nIdx === startIdx) return 1.0;

      const o = occ[nIdx];
      if (o === OCC_BRIDGE) return 0.55; // Strong funnel across Hero Bridge
      if (o === OCC_BUILDING) return 1e9;
      if (o === OCC_WATER) return 1e9;

      const h = heights[nIdx];
      if (h <= WATER_LEVEL + 0.16) return 1e9;

      const sl = slopes[nIdx];
      const onRamp = rampMask && rampMask[nIdx] > 0.35;
      if (!onRamp && sl > 0.42) return 1e9;

      let cost = 1.0;
      if (o === OCC_ROAD) {
        cost = 0.48; // Natural road trunk reuse
      } else if (o === OCC_FARM) {
        cost = 3.2; // Prefer routing around fields
      } else if (onRamp) {
        cost = 0.62; // Funnel cleanly up carved Acropolis ceremonial ramp
      }

      // Slope gradient penalty
      if (!onRamp) {
        if (sl > 0.24) {
          cost += 34.0 * (sl - 0.20) + 12.0 * sl * sl;
        } else {
          cost += 5.5 * sl * sl;
        }
      }

      // Gentle buffer from shoreline water tiles
      if (h < 0.32 && !onRamp) {
        cost += (0.32 - h) * 8.0;
      }

      // Subtle organic wobble so paths curve like medieval roads
      if (roadNoise) {
        cost += roadNoise[nIdx] * 0.32;
      }
      return cost;
    }

    gScore[startIdx] = 0;
    heapPush(startIdx, heuristic(sx, sy));

    let bestReached = startIdx;
    let bestH = heuristic(sx, sy);
    let iterations = 0;
    const maxIterations = 24000;

    while (heapLen > 0 && iterations++ < maxIterations) {
      const cur = heapPop();
      if (closed[cur]) continue;
      closed[cur] = 1;

      if (cur === goalIdx) {
        bestReached = cur;
        break;
      }

      const cx = cur % GRID_W;
      const cy = (cur / GRID_W) | 0;
      const hCur = heuristic(cx, cy);
      if (hCur < bestH) {
        bestH = hCur;
        bestReached = cur;
      }

      const curG = gScore[cur];

      for (let d = 0; d < 8; d++) {
        const dx = DIRS[d][0];
        const dy = DIRS[d][1];
        const stepDist = DIRS[d][2];
        const nx = cx + dx;
        const ny = cy + dy;
        if (nx < 4 || nx >= GRID_W - 4 || ny < 4 || ny >= GRID_H - 4) continue;
        const nIdx = ny * GRID_W + nx;
        if (closed[nIdx]) continue;

        // Prevent diagonal corner cutting through water or buildings
        if (dx !== 0 && dy !== 0) {
          const o1 = occ[cy * GRID_W + nx];
          const o2 = occ[ny * GRID_W + cx];
          if (
            o1 === OCC_WATER ||
            o2 === OCC_WATER ||
            o1 === OCC_BUILDING ||
            o2 === OCC_BUILDING
          ) {
            continue;
          }
        }

        const c = tileCost(nx, ny, nIdx);
        if (c >= 1e8) continue;

        const dh = Math.abs(heights[nIdx] - heights[cur]);
        const stepElevPenalty = dh > 0.16 ? dh * 14.0 : dh * 2.5;
        const tentativeG = curG + stepDist * c + stepElevPenalty;

        if (tentativeG < gScore[nIdx]) {
          gScore[nIdx] = tentativeG;
          cameFrom[nIdx] = cur;
          heapPush(nIdx, tentativeG + heuristic(nx, ny) * 1.08);
        }
      }
    }

    // Reconstruct path (even if partially blocked, only accept if we reached goal or within 3 tiles)
    const endNode = bestReached === goalIdx || bestH <= 3.0 ? bestReached : -1;
    if (endNode < 0) return [];

    const path = [];
    let cur = endNode;
    let safety = 0;
    while (cur >= 0 && safety++ < 2048) {
      path.push({ gx: cur % GRID_W, gy: (cur / GRID_W) | 0 });
      if (cur === startIdx) break;
      cur = cameFrom[cur];
    }
    path.reverse();
    return path;
  }

  // =========================================================================
  // 5. MAIN GENERATOR: generatePlanetCapital
  // =========================================================================
  function generatePlanetCapital(options) {
    const opts = options || {};
    const seed = Number.isFinite(opts.seed) ? (opts.seed | 0) : 4201;
    const rawBiomeId = opts.biomeId || (opts.biome && opts.biome.id) || 'temperate_earth';
    const biome = resolveBiome(rawBiomeId, opts.biome || null);
    const biomeId = biome.id;
    const rawStage =
      opts.buildStage !== undefined && opts.buildStage !== null
        ? opts.buildStage
        : (opts.stage !== undefined && opts.stage !== null ? opts.stage : 1.0);
    const buildStage = clamp(Number(rawStage), 0.0, 1.0);
    const era = clamp(
      Math.round(
        opts.era !== undefined && opts.era !== null
          ? Number(opts.era)
          : (buildStage < 0.25 ? 1 : (buildStage < 0.72 ? 2 : 3))
      ),
      1,
      3
    );

    const isOcean = !!biome.isOcean;
    const isMars = !!biome.isMars;
    const spriteMap = biome.spriteMap;
    const bounceRgb = biome.bounceRgb;

    // Independent deterministic RNG streams so terrain is invariant across buildStage
    const rngMacro = createSeededRng(seed, 'macro:' + biomeId);
    const rngLayout = createSeededRng(seed, 'layout:' + biomeId);
    const rngForest = createSeededRng(seed, 'forest:' + biomeId);
    const rngClutter = createSeededRng(seed, 'clutter:' + biomeId);
    const rngLife = createSeededRng(seed, 'life:' + biomeId);

    const noiseMain = createNoise2D(seed, 'terrain:' + biomeId);
    const noiseDetail = createNoise2D(seed, 'detail:' + biomeId);
    const noiseVar = createNoise2D(seed, 'macrovar:' + biomeId);

    function randRange(rng, lo, hi) {
      return lo + rng() * (hi - lo);
    }

    const N = GRID_W * GRID_H;
    const heights = new Float32Array(N);
    const slopes = new Float32Array(N);
    const occ = new Uint8Array(N);
    const rampMask = new Float32Array(N);
    const upperStreamMask = new Float32Array(N);
    const waterfallFaceMask = new Float32Array(N);
    const roadNoise = new Float32Array(N);

    // -----------------------------------------------------------------------
    // STAGE 1: MACRO COMPOSITION BLUEPRINT ANCHORS (Seed-varied, AoE2/Anno)
    // -----------------------------------------------------------------------
    // 1. Acropolis Highland Plateau (N/NW quadrant, positioned cleanly inside full-bleed viewport below top HUD!)
    const acroGx = 33.8 + randRange(rngMacro, -2.0, 2.2);
    const acroGy = 28.8 + randRange(rngMacro, -1.8, 2.0);
    const acroRx = 8.4 + randRange(rngMacro, -0.4, 0.5);
    const acroRy = 7.8 + randRange(rngMacro, -0.4, 0.5);
    const acroElev = 2.18 + randRange(rngMacro, -0.06, 0.14); // 2.12..2.32

    // 2. Central Settlement Basin (gx ≈ 45..52, gy ≈ 46..53)
    const basinGx = 47.6 + randRange(rngMacro, -2.0, 2.0);
    const basinGy = 49.0 + randRange(rngMacro, -2.0, 2.0);
    const basinElev = 0.94 + randRange(rngMacro, -0.06, 0.08); // 0.88..1.02

    // 3. Meandering S-Curve River parameters (E/SE half, gx ≈ 59..77)
    const riverBaseX = 67.5 + randRange(rngMacro, -2.0, 2.6);
    const riverAmp1 = 4.4 + randRange(rngMacro, -1.0, 1.7);
    const riverAmp2 = 1.8 + randRange(rngMacro, -0.5, 0.7);
    const riverPhase = randRange(rngMacro, -0.65, 0.65);
    const riverDrift = randRange(rngMacro, -0.06, 0.06);

    // 4. Waterfall Cliff & Upper Highland Tributary anchor (NE/E shoulder)
    const wfGy = Math.round(25.2 + randRange(rngMacro, -2.0, 2.4)); // 23..28
    const poolGy = wfGy + 3.2;
    const wfTargetElev = 1.56 + randRange(rngMacro, 0.0, 0.32); // 1.56..1.88 natural seed variation

    function rawRiverCenterX(gy) {
      const t = gy / GRID_H;
      let x =
        riverBaseX +
        (t - 0.5) * 14.0 * riverDrift +
        Math.sin(t * Math.PI * 2.0 + riverPhase) * riverAmp1 +
        Math.cos(t * Math.PI * 3.6 - riverPhase * 1.25) * riverAmp2;
      // Keep the upper river cleanly east of the waterfall plateau lip while entering from NE
      const northPush = smoothstep(32, 10, gy) * 3.8;
      x += northPush;
      // Ensure comfortable clearance east of Central Settlement Basin
      const basinProximity = Math.exp(-Math.pow((gy - basinGy) / 13.5, 2));
      const minEastOfBasin = basinGx + 16.0;
      if (x < minEastOfBasin) {
        x = lerp(x, minEastOfBasin, basinProximity);
      }
      return clamp(x, 58.0, 77.5);
    }

    const poolRiverX = rawRiverCenterX(poolGy);
    const wfGx = clamp(Math.round(poolRiverX - 5.6 + randRange(rngMacro, -1.8, 1.4)), 50, 68);
    const poolGx = wfGx + 1.8;

    // 5. Harbor Bend anchor (SE west bank downstream of bridge)
    const harborGy = Math.round(clamp(basinGy + 13.2 + randRange(rngMacro, -1.8, 2.2), 59, 68));

    // 6. Quarry Cliff Ridge (E/NE highland behind river)
    const quarryGy = Math.round(38.0 + randRange(rngMacro, -2.8, 3.2));
    const quarryGx = clamp(Math.round(rawRiverCenterX(quarryGy) + 12.0 + randRange(rngMacro, -1.2, 1.4)), 76, 85);

    // 7. Fertile Agricultural Valley (W/SW lowlands, gx ≈ 24..44, gy ≈ 56..74)
    const farmGx = 33.2 + randRange(rngMacro, -2.4, 2.4);
    const farmGy = 64.0 + randRange(rngMacro, -2.2, 2.2);

    // 8. NW Industry / Smelter Quarter (west-NW foothill shelf)
    const indGx = 30.8 + randRange(rngMacro, -2.0, 2.0);
    const indGy = 43.2 + randRange(rngMacro, -2.0, 2.0);

    // Acropolis ceremonial ramp endpoints (SE shoulder of Acropolis -> NW plaza approach)
    const rampTopGx = acroGx + acroRx * 0.62;
    const rampTopGy = acroGy + acroRy * 0.62;
    const rampBotGx = basinGx - 6.0;
    const rampBotGy = basinGy - 6.0;

    function riverHalfW(gy) {
      const base = 3.35 + 0.5 * Math.sin(gy * 0.11 + riverPhase) + 0.22 * Math.cos(gy * 0.24);
      // Slight natural pinch near central crossing for crisp Hero Bridge span
      const pinch = -0.35 * Math.exp(-Math.pow((gy - basinGy) / 6.5, 2));
      // Broaden subtly at Waterfall Plunge Pool and SE Harbor Basin
      const poolExpand = 1.25 * Math.exp(-Math.pow((gy - poolGy) / 4.2, 2));
      const harborExpand = 0.95 * Math.exp(-Math.pow((gy - harborGy) / 5.5, 2));
      return clamp(base + pinch + poolExpand + harborExpand, 2.85, 5.1);
    }

    // Helper: signed distance to line segment + projection parameter t in [0, 1]
    function distToSegment(px, py, ax, ay, bx, by) {
      const abx = bx - ax;
      const aby = by - ay;
      const lenSq = abx * abx + aby * aby;
      const t = lenSq > 1e-6 ? clamp(((px - ax) * abx + (py - ay) * aby) / lenSq, 0, 1) : 0;
      const cx = ax + abx * t;
      const cy = ay + aby * t;
      return { dist: Math.hypot(px - cx, py - cy), t };
    }

    // -----------------------------------------------------------------------
    // STAGE 2: CONTINUOUS 96×96 HEIGHTFIELD SCULPTING
    // -----------------------------------------------------------------------
    for (let gy = 0; gy < GRID_H; gy++) {
      const rCx = rawRiverCenterX(gy);
      const rHw = riverHalfW(gy);

      for (let gx = 0; gx < GRID_W; gx++) {
        const idx = gy * GRID_W + gx;

        // Deterministic organic road wobble noise
        roadNoise[idx] = 0.5 + 0.5 * noiseDetail.noise2D(gx * 0.24 + 3.1, gy * 0.24 + 7.9);

        // (a) Base rolling hills + outer wilderness frame
        const baseFbm = noiseMain.warpedFbm(gx * 0.042, gy * 0.042, 4, 0.65, 0.65);
        const ridgeVal = noiseMain.ridged(gx * 0.055 + 11.4, gy * 0.055 + 4.2, 3);
        const fineUndul = noiseDetail.fbm(gx * 0.13, gy * 0.13, 2) * 0.06;

        let h = 0.78 + baseFbm * 0.36 + fineUndul;

        // Outer wilderness framing hills: elevated NW/NE mountain horizon + gentle low SE/SW foreground rim
        const edgeX = Math.min(gx, GRID_W - 1 - gx);
        const edgeY = Math.min(gy, GRID_H - 1 - gy);
        const edgeDist = Math.min(edgeX, edgeY);
        const riverClear = smoothstep(rHw + 2.5, rHw + 8.5, Math.abs(gx - rCx));
        const edgeHillMask = smoothstep(15.0, 1.2, edgeDist) * riverClear;
        const backRimBias = smoothstep(76, 14, gy) * 0.62 + 0.34;
        h += edgeHillMask * (0.52 + ridgeVal * 0.94) * backRimBias;
        // Elevated scenic NW & NE back rim (gx < 7 or gy < 7) + eased SE & SW front diorama rim (gx > 89 or gy > 89)
        const topRimMask = smoothstep(7.5, 0.0, Math.min(gx, gy)) * riverClear;
        h += topRimMask * 0.62;
        const frontRimMask = smoothstep(88.0, 95.0, Math.max(gx, gy)) * riverClear;
        h = lerp(h, Math.min(h, 0.36 + fineUndul), frontRimMask * 0.85);

        // (b) SW Fertile Agricultural Valley (gently terraced rolling lowlands 0.48..0.82)
        const fDx = (gx - farmGx) / 15.5;
        const fDy = (gy - farmGy) / 14.5;
        const fDist = Math.hypot(fDx, fDy);
        const farmZone = 1.0 - smoothstep(0.64, 1.18, fDist);
        if (farmZone > 0) {
          const gentleSlope = 0.56 + 0.18 * smoothstep(farmGy + 12, farmGy - 12, gy) + baseFbm * 0.08;
          const terraced = smoothTerrace(gentleSlope, 0.14, 0.42);
          h = lerp(h, clamp(terraced, 0.46, 0.84), farmZone * 0.90);
        }

        // (c) Central Settlement Basin (flat-terraced plateau h ≈ 0.88..1.04)
        const bDx = (gx - basinGx) / 12.2;
        const bDy = (gy - basinGy) / 11.8;
        const bWarp = noiseDetail.noise2D(gx * 0.11, gy * 0.11) * 0.09;
        const bDist = Math.hypot(bDx, bDy) + bWarp;
        const basinMask = 1.0 - smoothstep(0.60, 1.10, bDist);
        if (basinMask > 0) {
          const targetBasin = basinElev + fineUndul * 0.40;
          h = lerp(h, targetBasin, basinMask * 0.95);
        }

        // (d) NW Industry / Smelter Quarter shelf (h ≈ 0.85..1.05)
        const iDist = Math.hypot((gx - indGx) / 7.2, (gy - indGy) / 6.2);
        const indMask = 1.0 - smoothstep(0.55, 1.10, iDist);
        if (indMask > 0) {
          const targetInd = basinElev - 0.02 + fineUndul * 0.5;
          h = lerp(h, targetInd, indMask * 0.85);
        }

        // (e) Acropolis Highland Plateau (sculpted dramatic mesa h ≈ 2.16..2.40)
        const aWarp = noiseDetail.fbm(gx * 0.14 + 2.3, gy * 0.14 + 6.7, 2) * 0.14;
        const aNormR = Math.hypot((gx - acroGx) / acroRx, (gy - acroGy) / acroRy) + aWarp;
        // Sharp cliff rim between r=0.80 and r=1.18
        const acroMask = 1.0 - smoothstep(0.78, 1.18, aNormR);
        if (acroMask > 0) {
          const flatTop = acroElev + fineUndul * 0.22 * (1.0 - smoothstep(0.0, 0.72, aNormR));
          h = lerp(h, flatTop, acroMask);
        }

        // (f) Carved Grand Ceremonial Ramp / Stairway (Acropolis SE -> Basin NW)
        const seg = distToSegment(gx, gy, rampTopGx, rampTopGy, rampBotGx, rampBotGy);
        const rampCore = 1.0 - smoothstep(1.45, 3.05, seg.dist);
        if (rampCore > 0) {
          // Smooth S-eased linear grade from acroElev down to basinElev
          const gradeT = seg.t * 0.85 + smoothstep(0, 1, seg.t) * 0.15;
          const rampH = lerp(acroElev, basinElev, gradeT);
          h = lerp(h, rampH, rampCore * 0.96);
          rampMask[idx] = rampCore;
        }

        // (g) Upper Highland Tributary Plateau & Waterfall Cliff (NE/E shoulder)
        const tribStreamCenter =
          wfGx - 0.25 * Math.max(0, wfGy - gy) + Math.sin((wfGy - gy) * 0.22) * 1.15;
        const wfPlatDx = (gx - (wfGx - 1.2)) / 9.2;
        const wfPlatNorth = smoothstep(poolGy - 0.4, wfGy - 0.4, gy); // sharp front-facing cliff drop at wfGy!
        const wfPlatTopCap = smoothstep(2.0, 8.0, gy);
        const wfPlatSide = 1.0 - smoothstep(0.68, 1.15, Math.abs(wfPlatDx));
        const wfPlatMask = wfPlatNorth * wfPlatTopCap * wfPlatSide;
        if (wfPlatMask > 0.001) {
          const platH = 1.98 + ridgeVal * 0.42 + fineUndul * 0.4;
          h = Math.max(h, lerp(h, platH, wfPlatMask));
        }

        // Carve upper highland tributary stream bed leading straight to the waterfall lip (wfGx, wfGy)
        if (gy >= 4 && gy <= wfGy + 0.8) {
          const dStream = Math.abs(gx - tribStreamCenter);
          const streamCarve = (1.0 - smoothstep(0.9, 2.5, dStream)) * smoothstep(3.5, 8.0, gy);
          if (streamCarve > 0.01) {
            const streamElev = 1.62 + 0.08 * smoothstep(wfGy, 6, gy);
            h = lerp(h, streamElev, streamCarve * 0.92);
            upperStreamMask[idx] = Math.max(upperStreamMask[idx], streamCarve);
          }
        }

        // Mark front-facing Waterfall Cliff cascade zone directly below lip
        const wfSeg = distToSegment(gx, gy, wfGx, wfGy, poolGx, poolGy);
        if (wfSeg.dist < 2.2) {
          waterfallFaceMask[idx] = 1.0 - smoothstep(0.9, 2.2, wfSeg.dist);
        }

        // (h) Quarry Cliff Ridge (E/NE highland behind east bank of river)
        const eastOfRiver = smoothstep(rCx + rHw + 2.8, rCx + rHw + 8.5, gx);
        if (eastOfRiver > 0) {
          const qDx = (gx - (quarryGx + 2.5)) / 12.5;
          const qDy = (gy - quarryGy) / 18.5;
          const qRadial = 1.0 - smoothstep(0.42, 1.18, Math.hypot(qDx, qDy));
          const qPeakH = 1.72 + ridgeVal * 0.98 + noiseDetail.fbm(gx * 0.09, gy * 0.09, 2) * 0.16;
          h = lerp(h, Math.max(h, qPeakH), eastOfRiver * qRadial * 0.92);

          // Terraced Quarry Mining & Fortress Bench (h ≈ 1.68..1.82)
          const benchDist = Math.hypot((gx - quarryGx) / 5.4, (gy - quarryGy) / 6.2);
          const benchMask = (1.0 - smoothstep(0.52, 1.05, benchDist)) * eastOfRiver;
          if (benchMask > 0) {
            h = lerp(h, 1.72 + fineUndul * 0.3, benchMask * 0.85);
          }

          // Gentle East Bridgehead landing & road approach ramp down from Quarry
          const bridgeApproachDist = Math.hypot(
            (gx - (rawRiverCenterX(basinGy) + 6.5)) / 6.8,
            (gy - basinGy) / 7.5
          );
          const approachMask = 1.0 - smoothstep(0.45, 1.08, bridgeApproachDist);
          if (approachMask > 0) {
            h = lerp(h, 0.72 + fineUndul * 0.3, approachMask * 0.82);
          }
        }

        // Biome-specific geological strata flavor
        if (isMars && h > 1.05 && basinMask < 0.4 && rampCore < 0.3) {
          h = lerp(h, smoothTerrace(h, 0.38, 0.36), 0.55);
        } else if (isOcean && h > 0.45 && basinMask < 0.4) {
          // Subtle volcanic seamount ribs
          h += (ridgeVal - 0.5) * 0.12 * (1.0 - basinMask);
        }

        // (i) Meandering S-Curve River & Waterfall Plunge Pool Carving
        const shoreNoise = noiseDetail.fbm(gx * 0.14 + 19.2, gy * 0.14 + 3.7, 2) * 0.14;
        const dRiverNorm = Math.abs(gx - rCx) / rHw + shoreNoise;

        // Also include the Waterfall Plunge Pool alcove seamlessly merging into the main river
        const dPoolNorm = Math.hypot((gx - poolGx) / 3.4, (gy - poolGy) / 3.0) + shoreNoise * 0.6;

        // Prevent main river bank softening from eroding the waterfall lip directly north of wfGy
        const protectLip =
          gy <= wfGy + 0.3 && Math.abs(gx - wfGx) < 4.5 ? smoothstep(wfGy + 0.4, wfGy - 0.8, gy) : 0;

        const dWater = Math.min(dRiverNorm, dPoolNorm);
        if (dWater < 1.95) {
          const carveFactor = 1.0 - protectLip;
          if (dWater < 1.0) {
            // Inside water channel: deep mid-channel (-0.96) rising smoothly to 0.0 at d=1.0
            const tDepth = smoothstep(0.28, 1.0, dWater);
            const channelH = lerp(-0.96, 0.0, tDepth);
            h = lerp(h, channelH, carveFactor);
          } else {
            // Sloping sandy riverbank apron (0.0 up to natural surrounding land)
            const tBank = smoothstep(1.0, 1.95, dWater);
            const bankTarget = lerp(0.02, h, tBank * tBank * (2.0 - tBank));
            h = lerp(h, bankTarget, carveFactor * (1.0 - 0.5 * tBank));
          }
        }

        heights[idx] = h;
      }
    }

    // Ensure Waterfall Cliff Lip has crisp dramatic elevation drop >= 1.45 into the plunge pool
    const wfLipGx = clamp(Math.round(wfGx), 8, GRID_W - 9);
    const wfLipGy = clamp(Math.round(wfGy), 8, GRID_H - 9);
    const wfLipIdx = wfLipGy * GRID_W + wfLipGx;
    if (heights[wfLipIdx] < wfTargetElev) {
      for (let dy = -2; dy <= 0; dy++) {
        for (let dx = -2; dx <= 2; dx++) {
          const x = wfLipGx + dx;
          const y = wfLipGy + dy;
          const d = Math.hypot(dx, dy);
          if (d <= 2.2) {
            const w = 1.0 - smoothstep(0.8, 2.2, d);
            const ii = y * GRID_W + x;
            heights[ii] = Math.max(heights[ii], lerp(heights[ii], wfTargetElev, w));
          }
        }
      }
    }

    // Recompute slope helper
    function recomputeSlopes() {
      for (let gy = 0; gy < GRID_H; gy++) {
        const ym = gy > 0 ? gy - 1 : 0;
        const yp = gy < GRID_H - 1 ? gy + 1 : GRID_H - 1;
        const dySpan = yp - ym || 1;
        for (let gx = 0; gx < GRID_W; gx++) {
          const xm = gx > 0 ? gx - 1 : 0;
          const xp = gx < GRID_W - 1 ? gx + 1 : GRID_W - 1;
          const dxSpan = xp - xm || 1;
          const dhdx = (heights[gy * GRID_W + xp] - heights[gy * GRID_W + xm]) / dxSpan;
          const dhdy = (heights[yp * GRID_W + gx] - heights[ym * GRID_W + gx]) / dySpan;
          slopes[gy * GRID_W + gx] = Math.hypot(dhdx, dhdy);
        }
      }
    }

    recomputeSlopes();

    // Initialize occupancy grid from initial terrain
    for (let i = 0; i < N; i++) {
      if (heights[i] <= WATER_LEVEL + 0.16) {
        occ[i] = OCC_WATER;
      } else if (slopes[i] > 0.27 && rampMask[i] < 0.35) {
        occ[i] = OCC_CLIFF;
      } else {
        occ[i] = OCC_FREE;
      }
    }

    // Record exact Waterfall descriptor (width in tiles to match iso_terrain_engine.js)
    const wfTopElev = heights[wfLipIdx];
    const wfBotElev = WATER_LEVEL;
    const wfPoolGxInt = clamp(Math.round(poolGx), 6, GRID_W - 7);
    const wfPoolGyInt = clamp(Math.round(poolGy), 6, GRID_H - 7);
    const wfPoolBedElev = Math.min(WATER_LEVEL, heights[wfPoolGyInt * GRID_W + wfPoolGxInt]);
    const wfDropH = Math.max(1.35, wfTopElev - WATER_LEVEL);
    const wfWidthTiles = 1.9 + randRange(rngMacro, 0.0, 0.55);
    const wfWorld = gridToWorld(wfLipGx, wfLipGy, wfTopElev);
    const wfPoolWorld = gridToWorld(poolGx, poolGy, WATER_LEVEL);

    const waterfalls = [
      {
        id: 'waterfall_main',
        gx: wfLipGx,
        gy: wfLipGy,
        fromGx: wfLipGx,
        fromGy: wfLipGy,
        toGx: Number((wfLipGx + 1.15).toFixed(2)),
        toGy: Number((wfLipGy + 2.45).toFixed(2)),
        elev: Number(wfTopElev.toFixed(3)),
        wx: wfWorld.x,
        wy: wfWorld.y,
        dropH: Number(wfDropH.toFixed(3)),
        drop: Number(wfDropH.toFixed(3)),
        width: Number(wfWidthTiles.toFixed(2)), // in grid tiles (engine scales by TILE_HALF_W * 1.15)
        widthPx: Number((wfWidthTiles * TILE_HALF_W * 1.15).toFixed(1)),
        topElev: Number(wfTopElev.toFixed(3)),
        bottomElev: wfBotElev,
        poolBedElev: Number(wfPoolBedElev.toFixed(3)),
        poolGx: Number(poolGx.toFixed(2)),
        poolGy: Number(poolGy.toFixed(2)),
        poolWx: wfPoolWorld.x,
        poolWy: wfPoolWorld.y,
        hasHeroProp: true,
      },
    ];

    // -----------------------------------------------------------------------
    // STAGE 3: FOOTPRINT FLATTENING & FOUNDATION PAINTING REGISTRY
    // -----------------------------------------------------------------------
    const foundationPatches = []; // { minGx, maxGx, minGy, maxGy, feather, paveStyle, radius }

    function flattenAndPaintFootprint(minGx, maxGx, minGy, maxGy, targetH, options) {
      const fOpts = options || {};
      const feather = fOpts.feather !== undefined ? fOpts.feather : 2.5;
      const paveStyle = fOpts.paveStyle || 'dirt';
      const padRadius = Math.ceil(feather);

      const x0 = clamp(minGx - padRadius, 1, GRID_W - 2);
      const x1 = clamp(maxGx + padRadius, 1, GRID_W - 2);
      const y0 = clamp(minGy - padRadius, 1, GRID_H - 2);
      const y1 = clamp(maxGy + padRadius, 1, GRID_H - 2);

      for (let gy = y0; gy <= y1; gy++) {
        for (let gx = x0; gx <= x1; gx++) {
          const dx = gx < minGx ? minGx - gx : (gx > maxGx ? gx - maxGx : 0);
          const dy = gy < minGy ? minGy - gy : (gy > maxGy ? gy - maxGy : 0);
          const dist = Math.hypot(dx, dy);
          const idx = gy * GRID_W + gx;

          if (dist === 0) {
            heights[idx] = targetH;
          } else if (dist <= feather) {
            const o = occ[idx];
            if (o !== OCC_BUILDING && o !== OCC_BRIDGE && o !== OCC_WATER && heights[idx] > WATER_LEVEL + 0.16) {
              const t = smoothstep(0, feather, dist);
              heights[idx] = lerp(targetH, heights[idx], t);
            }
          }
        }
      }

      foundationPatches.push({
        minGx,
        maxGx,
        minGy,
        maxGy,
        feather,
        paveStyle,
      });
    }

    // -----------------------------------------------------------------------
    // STAGE 4: HERO BRIDGE CROSSING SCAN, ABUTMENT FLATTENING & HERO WATERFALL
    // -----------------------------------------------------------------------
    const heroProps = [];
    let bridgeInfo = null;
    let heroBridgeProp = null;

    (function findHeroBridgeCrossing() {
      let best = null;
      const yMin = clamp(Math.round(basinGy - 5), 34, 58);
      const yMax = clamp(Math.round(basinGy + 6), 38, 62);

      for (let gy = yMin; gy <= yMax; gy++) {
        const rCx = Math.round(rawRiverCenterX(gy));
        if (heights[gy * GRID_W + rCx] > WATER_LEVEL - 0.15) continue;

        // Walk west until solid dry bank (h >= 0.30 for 3 tiles)
        let westEdge = rCx;
        while (westEdge > 40 && heights[gy * GRID_W + westEdge] <= 0.22) westEdge--;
        const westBank = westEdge - 1;

        // Walk east until solid dry bank
        let eastEdge = rCx;
        while (eastEdge < GRID_W - 8 && heights[gy * GRID_W + eastEdge] <= 0.22) eastEdge++;
        const eastBank = eastEdge + 1;

        const span = eastBank - westBank;
        if (span < 5 || span > 14) continue;

        const hW = heights[gy * GRID_W + westBank];
        const hE = heights[gy * GRID_W + eastBank];
        const sW = slopes[gy * GRID_W + westBank];
        const sE = slopes[gy * GRID_W + eastBank];
        if (hW < 0.25 || hE < 0.25 || sW > 0.35 || sE > 0.35) continue;

        const score =
          Math.abs(span - 8.5) * 2.4 +
          Math.abs(hW - hE) * 4.5 +
          Math.abs(gy - basinGy) * 0.45 +
          (sW + sE) * 3.0;

        if (!best || score < best.score) {
          best = {
            score,
            gy,
            westBank,
            eastBank,
            westEdge,
            eastEdge,
            span,
            centerGx: (westBank + eastBank) * 0.5,
            abutmentH: clamp((hW + hE) * 0.5, 0.44, 0.86),
          };
        }
      }

      if (!best) {
        // Deterministic safe fallback at basinGy
        const gy = Math.round(basinGy);
        const rCx = Math.round(rawRiverCenterX(gy));
        const hw = Math.ceil(riverHalfW(gy)) + 1;
        best = {
          gy,
          westBank: rCx - hw - 1,
          eastBank: rCx + hw + 1,
          westEdge: rCx - hw,
          eastEdge: rCx + hw,
          span: (hw + 1) * 2,
          centerGx: rCx,
          abutmentH: 0.56,
        };
      }
      bridgeInfo = best;

      if (buildStage >= 0.35) {
        const pave = buildStage >= 0.55 ? 'plaza' : 'dirt';
        // Flatten west & east bridge abutments (3×3 dry pads without raising channel water)
        flattenAndPaintFootprint(
          best.westBank - 1,
          best.westBank + 1,
          best.gy - 1,
          best.gy + 1,
          best.abutmentH,
          { feather: 2.5, paveStyle: pave }
        );
        flattenAndPaintFootprint(
          best.eastBank - 1,
          best.eastBank + 1,
          best.gy - 1,
          best.gy + 1,
          best.abutmentH,
          { feather: 2.5, paveStyle: pave }
        );

        // Mark river span + generous NW/SE approach plazas as OCC_BRIDGE (6) so buildings/trees never tuck behind parapet
        for (let gy = best.gy - 2; gy <= best.gy + 2; gy++) {
          for (let gx = best.westBank - 3; gx <= best.eastBank + 3; gx++) {
            if (gx >= 0 && gx < GRID_W && gy >= 0 && gy < GRID_H) {
              if (occ[gy * GRID_W + gx] !== OCC_WATER) {
                occ[gy * GRID_W + gx] = OCC_BRIDGE;
              }
            }
          }
        }
        for (let gy = best.gy - 1; gy <= best.gy + 1; gy++) {
          for (let gx = best.westBank; gx <= best.eastBank; gx++) {
            if (gx >= 0 && gx < GRID_W && gy >= 0 && gy < GRID_H) {
              occ[gy * GRID_W + gx] = OCC_BRIDGE;
            }
          }
        }

        const bw = gridToWorld(best.centerGx, best.gy, best.abutmentH);
        const bridgeScale = clamp((best.span / 10.6), 0.78, 1.00);

        heroBridgeProp = {
          id: 'hero_bridge_main',
          kind: 'bridge',
          isBridge: true,
          propKey: biome.heroBridgeKey,
          spriteKey: biome.heroBridgeKey,
          key: biome.heroBridgeKey,
          gx: Number(best.centerGx.toFixed(2)),
          gy: best.gy,
          elev: Number(best.abutmentH.toFixed(3)),
          wx: bw.x,
          wy: bw.y,
          scale: Number(bridgeScale.toFixed(3)),
          spanTiles: best.span,
          westBank: { gx: best.westBank, gy: best.gy },
          eastBank: { gx: best.eastBank, gy: best.gy },
          orientation: 'ew',
          groundColor: bounceRgb[4].slice(),
        };
        heroProps.push(heroBridgeProp);
      }
    })();

    // Hero Painted Multi-Tier Waterfall Cliff Prop (ALWAYS present, merges with cliff face & plunge pool)
    const wfPropGx = Number((wfLipGx + 0.6).toFixed(2));
    const wfPropGy = Number((wfLipGy + 1.4).toFixed(2));
    const wfPropElev = Number((wfBotElev + 0.15).toFixed(3));
    const wfPropWorld = gridToWorld(wfPropGx, wfPropGy, wfPropElev);
    const heroWaterfallKey =
      biome.heroWaterfallKey ||
      (isOcean ? 'hero_waterfall_ocean' : (isMars ? 'hero_waterfall_mars' : 'hero_waterfall_earth'));
    heroProps.push({
      id: 'hero_waterfall_main',
      kind: 'waterfall',
      isWaterfall: true,
      propKey: heroWaterfallKey,
      spriteKey: heroWaterfallKey,
      key: heroWaterfallKey,
      gx: wfPropGx,
      gy: wfPropGy,
      elev: wfPropElev,
      wx: wfPropWorld.x,
      wy: wfPropWorld.y,
      scale: 0.92,
      zBias: 28,
      groundColor: bounceRgb[2].slice(),
    });

    recomputeSlopes();

    // -----------------------------------------------------------------------
    // STAGE 5: DISTRICT & BUILDING PLACEMENT (ZERO OVERLAP, STRICT DRY FLAT)
    // -----------------------------------------------------------------------
    const buildings = [];
    let plazaCenterReserve = null;
    let heroPlazaProp = null;
    let marsConduitAnchor = null;

    // Reserve a crisp 3x3 ceremonial heart in Central Plaza for Hero Plaza Fountain / Shrine / Relay
    if (buildStage >= 0.45) {
      const pcGx = clamp(Math.round(basinGx + 0.5), 14, GRID_W - 15);
      const pcGy = clamp(Math.round(basinGy + 0.5), 14, GRID_H - 15);
      let sumH = 0;
      let cnt = 0;
      for (let dy = -1; dy <= 1; dy++) {
        for (let dx = -1; dx <= 1; dx++) {
          sumH += heights[(pcGy + dy) * GRID_W + (pcGx + dx)];
          cnt++;
        }
      }
      const pcElev = Math.max(0.45, sumH / Math.max(1, cnt));
      flattenAndPaintFootprint(pcGx - 1, pcGx + 1, pcGy - 1, pcGy + 1, pcElev, {
        feather: 2.5,
        paveStyle: 'plaza',
      });
      plazaCenterReserve = {
        minGx: pcGx - 1,
        maxGx: pcGx + 1,
        minGy: pcGy - 1,
        maxGy: pcGy + 1,
        gx: pcGx,
        gy: pcGy,
        elev: Number(pcElev.toFixed(4)),
      };
      const pcWorld = gridToWorld(pcGx, pcGy, pcElev);
      const heroPlazaKey =
        biome.heroPlazaKey ||
        (isOcean ? 'hero_plaza_shrine_ocean' : (isMars ? 'hero_plaza_relay_mars' : 'hero_plaza_fountain_earth'));
      heroPlazaProp = {
        id: 'hero_plaza_center',
        kind: 'plaza_center',
        isPlazaCenter: true,
        propKey: heroPlazaKey,
        spriteKey: heroPlazaKey,
        key: heroPlazaKey,
        gx: pcGx,
        gy: pcGy,
        elev: Number(pcElev.toFixed(4)),
        wx: pcWorld.x,
        wy: pcWorld.y,
        scale: 0.88,
        zBias: 16,
        groundColor: bounceRgb[4].slice(),
      };
      heroProps.push(heroPlazaProp);
    }

    function canPlaceFootprint(minGx, maxGx, minGy, maxGy, pad, minElev, maxSlope, opts) {
      const cOpts = opts || {};
      const allowChainGroup = cOpts.chainGroup || null;
      if (minGx - pad < 5 || maxGx + pad > GRID_W - 6 || minGy - pad < 5 || maxGy + pad > GRID_H - 6) {
        return false;
      }

      // Never encroach on reserved Hero Plaza Centerpiece 3x3 square
      if (plazaCenterReserve) {
        if (
          minGx <= plazaCenterReserve.maxGx + 1 &&
          maxGx >= plazaCenterReserve.minGx - 1 &&
          minGy <= plazaCenterReserve.maxGy + 1 &&
          maxGy >= plazaCenterReserve.minGy - 1
        ) {
          return false;
        }
      }

      // Check padded bounding box against water, bridges, buildings, farms
      for (let gy = minGy - pad; gy <= maxGy + pad; gy++) {
        for (let gx = minGx - pad; gx <= maxGx + pad; gx++) {
          const idx = gy * GRID_W + gx;
          const o = occ[idx];
          const inCore = gx >= minGx && gx <= maxGx && gy >= minGy && gy <= maxGy;
          if (inCore) {
            if (o === OCC_BUILDING || o === OCC_BRIDGE || o === OCC_FARM || o === OCC_WATER) return false;
            if (heights[idx] < minElev) return false;
            if (slopes[idx] > maxSlope) return false;
            if (rampMask[idx] > (cOpts.maxRamp !== undefined ? cOpts.maxRamp : 0.52)) return false;
          } else {
            if (o === OCC_BRIDGE || o === OCC_FARM) return false;
            if (o === OCC_BUILDING && !allowChainGroup) return false;
            // Keep at least 1 tile buffer from water on immediate outer ring
            const edgeDist = Math.max(
              minGx - gx,
              gx - maxGx,
              minGy - gy,
              gy - maxGy
            );
            if (edgeDist <= 1 && (o === OCC_WATER || heights[idx] <= WATER_LEVEL + 0.16)) {
              return false;
            }
          }
        }
      }

      // Secondary explicit AABB separation check against all placed buildings
      for (let i = 0; i < buildings.length; i++) {
        const b = buildings[i];
        const sameChain = allowChainGroup && b.chainGroup === allowChainGroup;
        const sep = sameChain ? 0 : Math.max(1, pad);
        if (
          minGx <= b.maxGx + sep &&
          maxGx >= b.minGx - sep &&
          minGy <= b.maxGy + sep &&
          maxGy >= b.minGy - sep
        ) {
          return false;
        }
      }
      return true;
    }

    function commitBuildingFootprint(spec, minGx, maxGx, minGy, maxGy, targetH) {
      const footW = maxGx - minGx + 1;
      const footH = maxGy - minGy + 1;
      const paveStyle = spec.paveStyle || (buildStage >= 0.55 ? 'plaza' : 'dirt');

      flattenAndPaintFootprint(minGx, maxGx, minGy, maxGy, targetH, {
        feather: spec.feather !== undefined ? spec.feather : 2.5,
        paveStyle,
      });

      // Lock core footprint into occupancy grid
      for (let gy = minGy; gy <= maxGy; gy++) {
        for (let gx = minGx; gx <= maxGx; gx++) {
          occ[gy * GRID_W + gx] = OCC_BUILDING;
        }
      }

      const centerGx = (minGx + maxGx) * 0.5;
      const centerGy = (minGy + maxGy) * 0.5;
      const worldPos = gridToWorld(centerGx, centerGy, targetH);

      const entry = {
        id: spec.id,
        role: spec.role,
        district: spec.district,
        spriteKey: spec.spriteKey,
        gx: Number(centerGx.toFixed(2)),
        gy: Number(centerGy.toFixed(2)),
        elev: Number(targetH.toFixed(4)),
        wx: worldPos.x,
        wy: worldPos.y,
        scale: spec.scale || 0.84,
        footW,
        footH,
        minGx,
        maxGx,
        minGy,
        maxGy,
        paveStyle,
        chainGroup: spec.chainGroup || null,
        tint: spec.tint !== undefined ? spec.tint : (biome.buildingTint !== undefined ? biome.buildingTint : 0xffffff),
        flipX: false, // Never mirror static architectural sprites (AOE-5 NW->SE light rule)
        groundColor: bounceRgb[0].slice(),
      };

      buildings.push(entry);
      return entry;
    }

    function tryPlaceBuilding(spec) {
      const footW = spec.footW || 3;
      const footH = spec.footH || 3;
      const pad = spec.pad !== undefined ? spec.pad : 1;
      const minElev = spec.minElev !== undefined ? spec.minElev : 0.30;
      const maxSlope = spec.maxSlope !== undefined ? spec.maxSlope : 0.25;
      const searchRadius = spec.searchRadius !== undefined ? spec.searchRadius : 9;

      const baseGx = Math.round(spec.gx);
      const baseGy = Math.round(spec.gy);
      const halfW0 = Math.floor((footW - 1) / 2);
      const halfW1 = footW - 1 - halfW0;
      const halfH0 = Math.floor((footH - 1) / 2);
      const halfH1 = footH - 1 - halfH0;

      let chosen = null;

      // Concentric spiral search prioritizing minimal displacement & flattest terrain
      for (let r = 0; r <= searchRadius && !chosen; r++) {
        let bestAtRing = null;
        for (let dy = -r; dy <= r; dy++) {
          for (let dx = -r; dx <= r; dx++) {
            if (r > 0 && Math.abs(dx) !== r && Math.abs(dy) !== r) continue;
            const cx = baseGx + dx;
            const cy = baseGy + dy;
            const minGx = cx - halfW0;
            const maxGx = cx + halfW1;
            const minGy = cy - halfH0;
            const maxGy = cy + halfH1;

            if (!canPlaceFootprint(minGx, maxGx, minGy, maxGy, pad, minElev, maxSlope)) continue;

            // Evaluate flatness & elevation quality
            let sumH = 0;
            let sumS = 0;
            let cnt = 0;
            for (let gy = minGy; gy <= maxGy; gy++) {
              for (let gx = minGx; gx <= maxGx; gx++) {
                const idx = gy * GRID_W + gx;
                sumH += heights[idx];
                sumS += slopes[idx];
                cnt++;
              }
            }
            const meanH = sumH / cnt;
            const meanS = sumS / cnt;
            let ringScore = Math.hypot(dx, dy) * 0.45 + meanS * 8.0;
            if (spec.preferElev !== undefined) {
              ringScore += Math.abs(meanH - spec.preferElev) * 3.0;
            }
            if (!bestAtRing || ringScore < bestAtRing.score) {
              bestAtRing = { minGx, maxGx, minGy, maxGy, meanH, score: ringScore };
            }
          }
        }
        if (bestAtRing) chosen = bestAtRing;
      }

      if (!chosen) return null;

      const targetH = Math.max(minElev, chosen.meanH);
      return commitBuildingFootprint(spec, chosen.minGx, chosen.maxGx, chosen.minGy, chosen.maxGy, targetH);
    }

    // Resolve Harbor bank coordinate right on the west shore of river at harborGy so pier extends over water
    let harborBankGx = Math.round(rawRiverCenterX(harborGy) - riverHalfW(harborGy) - 1.8);
    while (
      harborBankGx > 44 &&
      (heights[harborGy * GRID_W + harborBankGx] < 0.20 ||
        heights[harborGy * GRID_W + (harborBankGx - 1)] < 0.26)
    ) {
      harborBankGx--;
    }

    // Build curated capital roster depending on buildStage & era (canonical registry keys checked FIRST!)
    const keyHearth = pickSpriteKey(spriteMap, ['hearth', 'camp_hearth'], isMars ? 'mars_habitat_dome' : (isOcean ? 'aoe_o_hearth' : 'aoe_camp_hearth'));
    const keyHut = pickSpriteKey(spriteMap, ['house1', 'hut', 'e1_hut'], isMars ? 'mars_habitat_dome' : (isOcean ? 'aoe_o_e1_hut' : 'aoe_e1_hut'));
    const keyLonghouse = pickSpriteKey(spriteMap, ['hall', 'longhouse', 'e1_hall'], isMars ? 'mars_habitat_dome' : (isOcean ? 'aoe_o_e1_hall' : 'aoe_e1_longhouse'));
    const keyHouse = pickSpriteKey(spriteMap, ['house2', 'house', 'e2_house'], isMars ? 'mars_dwelling' : (isOcean ? 'aoe_o_e2_house' : 'aoe_e2_house'));
    const keyVilla = pickSpriteKey(spriteMap, ['villa', 'townHall', 'town_hall'], isMars ? 'mars_dwelling' : (isOcean ? 'aoe_o_e2_villa' : 'aoe_e2_villa'));
    const keyInsula = pickSpriteKey(spriteMap, ['insula', 'e3_insula'], isMars ? 'mars_dwelling' : (isOcean ? 'aoe_o_e3_insula' : 'aoe_e3_insula'));
    const keyGranary = pickSpriteKey(spriteMap, ['granary', 'e1_granary'], isMars ? 'mars_biodome' : (isOcean ? 'aoe_o_e1_granary' : 'aoe_e1_granary'));
    const keyWorkshop = pickSpriteKey(spriteMap, ['workshop', 'e1_workshop'], isMars ? 'mars_habitat_dome' : (isOcean ? 'aoe_o_e1_workshop' : 'aoe_e1_workshop'));
    const keyKiln = pickSpriteKey(spriteMap, ['kiln', 'e1_kiln'], isMars ? 'mars_smelter' : (isOcean ? 'aoe_o_e1_workshop' : 'aoe_e1_kiln'));
    const keyWindmill = pickSpriteKey(spriteMap, ['windmill', 'turbine', 'e2_windmill'], isMars ? 'mars_windtower' : (isOcean ? 'aoe_o_e2_turbine' : 'aoe_e2_windmill'));
    const keyMarket = pickSpriteKey(spriteMap, ['market', 'e2_market'], isMars ? 'mars_bazaar' : (isOcean ? 'aoe_o_e2_market' : 'aoe_e2_market'));
    const keyFoundry = pickSpriteKey(spriteMap, ['foundry', 'e2_foundry'], isMars ? 'mars_smelter' : (isOcean ? 'aoe_o_e2_foundry' : 'aoe_e2_foundry'));
    const keyTemple = pickSpriteKey(spriteMap, ['temple', 'e2_temple'], isMars ? 'mars_citadel' : (isOcean ? 'aoe_o_e2_temple' : 'aoe_e2_temple'));
    const keyHarbor = pickSpriteKey(spriteMap, ['harbor', 'port', 'e2_harbor'], isMars ? 'mars_bazaar' : (isOcean ? 'aoe_o_e2_port' : 'aoe_e2_harbor'));
    const keyFurnace = pickSpriteKey(spriteMap, ['furnace', 'e3_furnace'], isMars ? 'mars_smelter' : (isOcean ? 'aoe_o_e3_furnace' : 'aoe_e3_furnace'));
    const keyAcademy = pickSpriteKey(spriteMap, ['academy', 'e3_academy'], isMars ? 'mars_biodome' : (isOcean ? 'aoe_o_e3_academy' : 'aoe_e3_academy'));
    const keyFortress = pickSpriteKey(spriteMap, ['fortress', 'e3_fortress'], isMars ? 'mars_fortress' : (isOcean ? 'aoe_o_e3_fortress' : 'aoe_e3_fortress'));
    const keyMine = pickSpriteKey(spriteMap, ['mine', 'e3_mine'], isMars ? 'mars_smelter' : (isOcean ? 'aoe_o_e3_mine' : 'aoe_e3_mine'));
    const keyWonder1 = pickSpriteKey(spriteMap, ['wonder1', 'wonderStone', 'wonder_stone'], isMars ? 'mars_habitat_dome' : (isOcean ? 'aoe_o_wonder_1' : 'aoe_wonder_stone'));
    const keyWonder2 = pickSpriteKey(spriteMap, ['wonder2', 'wonderBronze', 'wonder_bronze'], isMars ? 'mars_citadel' : (isOcean ? 'aoe_o_wonder_2' : 'aoe_wonder_bronze'));
    const keyWonder3 = pickSpriteKey(spriteMap, ['wonder3', 'wonderCitadel', 'wonder_citadel'], isMars ? 'mars_citadel' : (isOcean ? 'aoe_o_wonder_3' : 'aoe_wonder_citadel'));
    const keyTower = pickSpriteKey(spriteMap, ['tower', 'tower_stone'], isMars ? 'mars_watchtower' : (isOcean ? 'aoe_o_tower' : 'aoe_tower_stone'));
    const keyWallNe = pickSpriteKey(spriteMap, ['wall_ne', 'wallNe'], isMars ? 'mars_watchtower' : (isOcean ? 'aoe_o_wall_ne' : 'aoe_wall_ne'));
    const keyWallNw = pickSpriteKey(spriteMap, ['wall_nw', 'wallNw'], isMars ? 'mars_watchtower' : (isOcean ? 'aoe_o_wall_nw' : 'aoe_wall_nw'));
    const keyGateNe = pickSpriteKey(spriteMap, ['gate_ne', 'gateNe'], isMars ? 'mars_fortress' : (isOcean ? 'aoe_o_gate_ne' : 'aoe_gate_ne'));
    const keyAqueduct = pickSpriteKey(spriteMap, ['aqueduct', 'conduit'], isOcean ? 'aoe_o_conduit' : 'aoe_aqueduct_arch');

    // Calibrated logical scale helper so bespoke Martian buildings match Earth/Ocean silhouettes
    function bScale(spriteKey, fallbackScale) {
      if (!isMars) return fallbackScale;
      if (spriteKey === 'mars_citadel') return fallbackScale >= 0.90 ? 0.95 : 0.74;
      if (spriteKey === 'mars_fortress') return 0.92;
      if (spriteKey === 'mars_bazaar') return 0.90;
      if (spriteKey === 'mars_biodome') return 0.89;
      if (spriteKey === 'mars_habitat_dome') return 0.88;
      if (spriteKey === 'mars_dwelling') return 0.87;
      if (spriteKey === 'mars_smelter') return 0.88;
      if (spriteKey === 'mars_windtower') return 0.88;
      if (spriteKey === 'mars_watchtower') return 0.88;
      return fallbackScale;
    }

    // Named landmark handles for A* roads, clutter & camera presets
    let bTownHall = null;
    let bMarket = null;
    let bAcroMain = null;
    let bFarmMain = null;
    let bFarmGranary = null;
    let bIndMain = null;
    let bHarborMain = null;
    let bQuarryMain = null;
    let bCityGate = null;
    const wallChainBuildings = [];

    if (buildStage < 0.10) {
      // Primeval Day-1 Wilderness: ONLY 1 Central Camp Hearth / Martian Outpost Dome!
      bTownHall = tryPlaceBuilding({
        id: 'center_hearth',
        role: 'hearth',
        district: 'center',
        spriteKey: keyHearth,
        gx: basinGx,
        gy: basinGy,
        footW: 3,
        footH: 3,
        pad: 1,
        scale: bScale(keyHearth, 0.88),
        paveStyle: 'wild',
        searchRadius: 6,
      });
    } else {
      // Progressive Settlement Builder (buildStage 0.10 .. 1.00)
      const jitter = (amt) => randRange(rngLayout, -amt, amt);
      const pcX = plazaCenterReserve ? plazaCenterReserve.gx : basinGx;
      const pcY = plazaCenterReserve ? plazaCenterReserve.gy : basinGy;

      // ---- 1. CENTRAL SETTLEMENT BASIN (Civic Core framing Hero Plaza Centerpiece) ----
      const townHallKey = era === 1 ? keyLonghouse : keyVilla;
      bTownHall = tryPlaceBuilding({
        id: 'center_town_hall',
        role: 'townHall',
        district: 'center',
        spriteKey: townHallKey,
        gx: pcX - 4.0,
        gy: pcY - 3.6,
        footW: 4,
        footH: 4,
        pad: 1,
        scale: bScale(townHallKey, 0.92),
        paveStyle: buildStage >= 0.40 ? 'plaza' : 'dirt',
        searchRadius: 6,
      });

      if (buildStage >= 0.35) {
        bMarket = tryPlaceBuilding({
          id: 'center_market',
          role: 'market',
          district: 'center',
          spriteKey: keyMarket,
          gx: pcX + 4.4,
          gy: pcY + 0.8,
          footW: 4,
          footH: 4,
          pad: 1,
          scale: bScale(keyMarket, 0.90),
          paveStyle: 'plaza',
          searchRadius: 7,
        });
      }

      if (buildStage >= 0.15 && buildStage < 0.75) {
        tryPlaceBuilding({
          id: 'center_hearth_altar',
          role: 'hearth',
          district: 'center',
          spriteKey: keyHearth,
          gx: pcX - 3.6,
          gy: pcY + 3.8,
          footW: 3,
          footH: 3,
          pad: 1,
          scale: bScale(keyHearth, 0.82),
          paveStyle: buildStage >= 0.45 ? 'plaza' : 'dirt',
          searchRadius: 7,
        });
      } else if (buildStage >= 0.75) {
        // Grand civic monument flanking SW edge of Central Plaza square
        const monKey = isMars ? keyBiodomeOrMonument(keyAcademy, keyWonder2) : keyWonder2;
        tryPlaceBuilding({
          id: 'center_wonder_bronze',
          role: 'monument',
          district: 'center',
          spriteKey: monKey,
          gx: pcX - 3.8,
          gy: pcY + 4.4,
          footW: 4,
          footH: 4,
          pad: 1,
          scale: bScale(monKey, 0.78),
          paveStyle: 'plaza',
          searchRadius: 8,
        });
      }

      function keyBiodomeOrMonument(a, b) {
        return a || b;
      }

      // ---- 1B. CONTINUOUS FORTIFIED CITY CURTAIN WALL CHAIN (buildStage >= 0.65) ----
      // Guarding the NE/E city flank above the bridge:
      // Earth & Ocean: Corner Tower -> Wall -> Wall -> Grand Gate (aligned with road!) -> Wall -> Wall -> Watchtower
      // Mars: Cohesive Martian Frontier Bastion Line (Watchtower -> Fortress -> Watchtower)
      if (buildStage >= 0.65) {
        const bGyRef = bridgeInfo ? bridgeInfo.gy : Math.round(basinGy);
        const startWallGx = bridgeInfo ? Math.min(bridgeInfo.westBank - 4, Math.round(basinGx + 11)) : Math.round(basinGx + 10);

        if (!isMars) {
          // 7 contiguous segments along constant gx ([wallGx, wallGx + 1]), zero tile overlap, flush masonry join
          const segDefs7 = [
            { id: 'center_wall_tower_n', role: 'tower', key: keyTower, dy0: -8, dy1: -7, scale: 0.86 },
            { id: 'center_wall_ne_1', role: 'wall', key: keyWallNe, dy0: -6, dy1: -5, scale: 0.90 },
            { id: 'center_wall_ne_2', role: 'wall', key: keyWallNe, dy0: -4, dy1: -3, scale: 0.90 },
            { id: 'center_east_gate', role: 'gate', key: keyGateNe, dy0: -2, dy1: 0, scale: 0.90 },
            { id: 'center_wall_ne_3', role: 'wall', key: keyWallNe, dy0: 1, dy1: 2, scale: 0.90 },
            { id: 'center_wall_ne_4', role: 'wall', key: keyWallNe, dy0: 3, dy1: 4, scale: 0.90 },
            { id: 'center_wall_tower_s', role: 'tower', key: keyTower, dy0: 5, dy1: 6, scale: 0.86 },
          ];
          const segDefs5 = [
            { id: 'center_wall_tower_n', role: 'tower', key: keyTower, dy0: -6, dy1: -5, scale: 0.86 },
            { id: 'center_wall_ne_1', role: 'wall', key: keyWallNe, dy0: -4, dy1: -3, scale: 0.90 },
            { id: 'center_east_gate', role: 'gate', key: keyGateNe, dy0: -2, dy1: 0, scale: 0.90 },
            { id: 'center_wall_ne_2', role: 'wall', key: keyWallNe, dy0: 1, dy1: 2, scale: 0.90 },
            { id: 'center_wall_tower_s', role: 'tower', key: keyTower, dy0: 3, dy1: 4, scale: 0.86 },
          ];

          const tryCommitWallChain = function (segDefs) {
            const xOffsets = [0, -1, 1, -2, 2, -3, -4, -5];
            const gyOffsets = [-5, -4, -6, -3, -7, -2, -8, -1, 0, 1];
            for (let oi = 0; oi < gyOffsets.length; oi++) {
              const gRef = bGyRef + gyOffsets[oi];
              for (let ox = 0; ox < xOffsets.length; ox++) {
                const wx = startWallGx + xOffsets[ox];
                let allOk = true;
                let sumH = 0;
                let cntH = 0;
                for (let s = 0; s < segDefs.length; s++) {
                  const sd = segDefs[s];
                  const minGy = gRef + sd.dy0;
                  const maxGy = gRef + sd.dy1;
                  if (!canPlaceFootprint(wx, wx + 1, minGy, maxGy, 1, 0.32, 0.36, { chainGroup: 'east_curtain_wall' })) {
                    allOk = false;
                    break;
                  }
                  for (let gy = minGy; gy <= maxGy; gy++) {
                    for (let gx = wx; gx <= wx + 1; gx++) {
                      sumH += heights[gy * GRID_W + gx];
                      cntH++;
                    }
                  }
                }
                if (allOk && cntH > 0) {
                  const wallElev = Math.max(0.42, sumH / cntH);
                  for (let s = 0; s < segDefs.length; s++) {
                    const sd = segDefs[s];
                    const entry = commitBuildingFootprint(
                      {
                        id: sd.id,
                        role: sd.role,
                        district: 'center',
                        spriteKey: sd.key,
                        scale: sd.scale,
                        paveStyle: 'plaza',
                        chainGroup: 'east_curtain_wall',
                        feather: 2.0,
                      },
                      wx,
                      wx + 1,
                      gRef + sd.dy0,
                      gRef + sd.dy1,
                      wallElev
                    );
                    wallChainBuildings.push(entry);
                    if (sd.role === 'gate') bCityGate = entry;
                  }
                  return true;
                }
              }
            }
            return false;
          };

          if (!tryCommitWallChain(segDefs7)) {
            tryCommitWallChain(segDefs5);
          }
        } else {
          // Mars Frontier Perimeter Defense Line (100% native mars_* bastions & watchtowers)
          bCityGate = tryPlaceBuilding({
            id: 'center_east_gate',
            role: 'fortress',
            district: 'center',
            spriteKey: keyFortress,
            gx: startWallGx,
            gy: bGyRef - 4,
            footW: 4,
            footH: 4,
            pad: 1,
            scale: bScale(keyFortress, 0.90),
            paveStyle: 'plaza',
            searchRadius: 6,
          });
          const mTowerN = tryPlaceBuilding({
            id: 'center_wall_tower_n',
            role: 'tower',
            district: 'center',
            spriteKey: keyTower,
            gx: startWallGx,
            gy: bGyRef - 9,
            footW: 2,
            footH: 2,
            pad: 1,
            scale: bScale(keyTower, 0.88),
            paveStyle: 'plaza',
            searchRadius: 6,
          });
          const mTowerS = tryPlaceBuilding({
            id: 'center_wall_tower_s',
            role: 'tower',
            district: 'center',
            spriteKey: keyTower,
            gx: startWallGx,
            gy: bGyRef + 1,
            footW: 2,
            footH: 2,
            pad: 1,
            scale: bScale(keyTower, 0.88),
            paveStyle: 'plaza',
            searchRadius: 6,
          });
          if (mTowerN) wallChainBuildings.push(mTowerN);
          if (bCityGate) wallChainBuildings.push(bCityGate);
          if (mTowerS) wallChainBuildings.push(mTowerS);
        }

        // ---- 1C. CONNECTED 3-ARCH AQUEDUCT (Earth & Ocean; Mars uses solar/condenser relay ridge) ----
        const aqBaseGx = Math.round(lerp(acroGx + 4.5, basinGx - 2.0, 0.45));
        const aqBaseGy = Math.round(lerp(acroGy + 6.5, basinGy - 8.5, 0.48));
        marsConduitAnchor = { gx: aqBaseGx, gy: aqBaseGy };

        if (!isMars) {
          let placedAq = false;
          for (let r = 0; r <= 7 && !placedAq; r++) {
            for (let dy = -r; dy <= r && !placedAq; dy++) {
              for (let dx = -r; dx <= r && !placedAq; dx++) {
                if (r > 0 && Math.abs(dx) !== r && Math.abs(dy) !== r) continue;
                const sx = aqBaseGx + dx;
                const sy = aqBaseGy + dy;
                // 3 contiguous 2x2 arches: Earth aoe_aqueduct_arch runs SW->NE (-gy), Ocean aoe_o_conduit runs NW->SE (+gx)
                const aqStepX = isOcean ? 2 : 0;
                const aqStepY = isOcean ? 0 : -2;
                let ok = true;
                const segMeans = [];
                for (let k = 0; k < 3; k++) {
                  const x0 = sx + k * aqStepX;
                  const x1 = x0 + 1;
                  const y0 = sy + k * aqStepY;
                  const y1 = y0 + 1;
                  if (!canPlaceFootprint(x0, x1, y0, y1, 1, 0.50, 0.36, { chainGroup: 'acropolis_aqueduct', maxRamp: 0.45 })) {
                    ok = false;
                    break;
                  }
                  const mH =
                    (heights[y0 * GRID_W + x0] +
                      heights[y0 * GRID_W + x1] +
                      heights[y1 * GRID_W + x0] +
                      heights[y1 * GRID_W + x1]) *
                    0.25;
                  segMeans.push(mH);
                }
                if (ok) {
                  // Smooth uniform/gently-stepped water grade across all 3 arches
                  const avgH = (segMeans[0] + segMeans[1] + segMeans[2]) / 3;
                  for (let k = 0; k < 3; k++) {
                    const x0 = sx + k * aqStepX;
                    const y0 = sy + k * aqStepY;
                    const stepH = Math.max(0.55, avgH + (1 - k) * 0.05);
                    commitBuildingFootprint(
                      {
                        id: 'center_aqueduct_' + k,
                        role: 'aqueduct',
                        district: 'center',
                        spriteKey: keyAqueduct,
                        scale: 0.90,
                        paveStyle: 'plaza',
                        chainGroup: 'acropolis_aqueduct',
                        feather: 2.0,
                      },
                      x0,
                      x0 + 1,
                      y0,
                      y0 + 1,
                      stepH
                    );
                  }
                  placedAq = true;
                }
              }
            }
          }
        }
      }

      // Residential & Craft Ring around Central Plaza (nestled organically inside the walled quarter)
      const resOffsets = [
        { dx: -7.5, dy: -1.5, minS: 0.18, role: 'house', key: buildStage >= 0.78 && era >= 3 ? keyInsula : (buildStage >= 0.45 ? keyHouse : keyHut), f: 3, s: 0.84 },
        { dx: -6.8, dy: 4.0, minS: 0.25, role: 'house', key: buildStage >= 0.78 && era >= 3 ? keyInsula : (buildStage >= 0.45 ? keyHouse : keyHut), f: 3, s: 0.84 },
        { dx: 1.5, dy: -6.2, minS: 0.32, role: 'villa', key: buildStage >= 0.50 ? keyVilla : keyLonghouse, f: 3, s: 0.82 },
        { dx: -0.5, dy: 7.4, minS: 0.45, role: 'house', key: buildStage >= 0.75 ? keyHouse : keyHut, f: 3, s: 0.82 },
        { dx: 4.8, dy: -4.8, minS: 0.55, role: 'workshop', key: keyWorkshop, f: 3, s: 0.82 },
        { dx: 4.5, dy: 6.4, minS: 0.72, role: 'insula', key: keyInsula, f: 3, s: 0.84 },
      ];
      for (let i = 0; i < resOffsets.length; i++) {
        const ro = resOffsets[i];
        if (buildStage < ro.minS) continue;
        tryPlaceBuilding({
          id: 'center_res_' + i,
          role: ro.role,
          district: 'center',
          spriteKey: ro.key,
          gx: pcX + ro.dx + jitter(0.9),
          gy: pcY + ro.dy + jitter(0.9),
          footW: ro.f,
          footH: ro.f,
          pad: 1,
          scale: bScale(ro.key, ro.s),
          paveStyle: buildStage >= 0.50 ? 'plaza' : 'dirt',
          searchRadius: 8,
        });
      }

      // ---- 2. ACROPOLIS HIGHLAND PLATEAU (Wonders, Academy, Temple) ----
      if (buildStage >= 0.42) {
        const mainAcroKey = buildStage >= 0.78 ? keyWonder3 : (buildStage >= 0.55 ? keyTemple : keyWonder1);
        bAcroMain = tryPlaceBuilding({
          id: 'acropolis_citadel',
          role: 'wonder',
          district: 'acropolis',
          spriteKey: mainAcroKey,
          gx: acroGx - 0.8,
          gy: acroGy - 1.2,
          footW: buildStage >= 0.78 ? 5 : 4,
          footH: buildStage >= 0.78 ? 5 : 4,
          pad: 1,
          scale: bScale(mainAcroKey, buildStage >= 0.78 ? 0.95 : 0.88),
          paveStyle: 'plaza',
          minElev: 1.72,
          maxSlope: 0.30,
          preferElev: acroElev,
          searchRadius: 6,
        });

        if (buildStage >= 0.70) {
          tryPlaceBuilding({
            id: 'acropolis_academy',
            role: 'academy',
            district: 'acropolis',
            spriteKey: keyAcademy,
            gx: acroGx - 4.6,
            gy: acroGy + 3.2,
            footW: 4,
            footH: 4,
            pad: 1,
            scale: bScale(keyAcademy, 0.86),
            paveStyle: 'plaza',
            minElev: 1.65,
            maxSlope: 0.32,
            preferElev: acroElev,
            searchRadius: 6,
          });

          const acroTempleKey = isMars ? keyHabitatOrBiodome(keyWorkshop, keyTemple) : keyTemple;
          tryPlaceBuilding({
            id: 'acropolis_temple',
            role: 'temple',
            district: 'acropolis',
            spriteKey: acroTempleKey,
            gx: acroGx + 4.4,
            gy: acroGy - 2.6,
            footW: 4,
            footH: 4,
            pad: 1,
            scale: bScale(acroTempleKey, 0.84),
            paveStyle: 'plaza',
            minElev: 1.65,
            maxSlope: 0.32,
            preferElev: acroElev,
            searchRadius: 6,
          });
        }

        function keyHabitatOrBiodome(a, b) {
          return a || b;
        }

        if (buildStage >= 0.82) {
          tryPlaceBuilding({
            id: 'acropolis_guard_tower',
            role: 'tower',
            district: 'acropolis',
            spriteKey: keyTower,
            gx: acroGx + 5.2,
            gy: acroGy + 1.8,
            footW: 3,
            footH: 3,
            pad: 1,
            scale: bScale(keyTower, 0.84),
            paveStyle: 'plaza',
            minElev: 1.50,
            maxSlope: 0.32,
            searchRadius: 6,
          });
        }
      }

      // ---- 3. SW FERTILE AGRICULTURAL VALLEY (Flanking open diamond farm quilt!) ----
      if (buildStage >= 0.25) {
        const farmWinKey = buildStage >= 0.42 ? keyWindmill : keyGranary;
        bFarmMain = tryPlaceBuilding({
          id: 'farm_windmill',
          role: 'windmill',
          district: 'farms',
          spriteKey: farmWinKey,
          gx: farmGx + 2.0 + jitter(1.0),
          gy: farmGy - 7.5 + jitter(1.0),
          footW: 3,
          footH: 3,
          pad: 1,
          scale: bScale(farmWinKey, 0.88),
          paveStyle: 'dirt',
          searchRadius: 7,
        });

        bFarmGranary = tryPlaceBuilding({
          id: 'farm_granary',
          role: 'granary',
          district: 'farms',
          spriteKey: keyGranary,
          gx: farmGx + 9.2 + jitter(1.0),
          gy: farmGy - 1.5 + jitter(1.0),
          footW: 3,
          footH: 3,
          pad: 1,
          scale: bScale(keyGranary, 0.86),
          paveStyle: 'dirt',
          searchRadius: 7,
        });

        if (buildStage >= 0.50) {
          const cottageKey = buildStage >= 0.72 ? keyHouse : keyHut;
          tryPlaceBuilding({
            id: 'farm_cottage_1',
            role: 'house',
            district: 'farms',
            spriteKey: cottageKey,
            gx: farmGx - 8.2 + jitter(1.0),
            gy: farmGy - 5.0 + jitter(1.0),
            footW: 3,
            footH: 3,
            pad: 1,
            scale: bScale(cottageKey, 0.80),
            paveStyle: 'dirt',
            searchRadius: 7,
          });
        }
        if (buildStage >= 0.78) {
          tryPlaceBuilding({
            id: 'farm_windmill_2',
            role: 'windmill',
            district: 'farms',
            spriteKey: keyWindmill,
            gx: farmGx - 9.0 + jitter(1.2),
            gy: farmGy + 5.8 + jitter(1.2),
            footW: 3,
            footH: 3,
            pad: 1,
            scale: bScale(keyWindmill, 0.84),
            paveStyle: 'dirt',
            searchRadius: 7,
          });
        }
      }

      // ---- 4. NW INDUSTRY / SMELTER QUARTER ----
      if (buildStage >= 0.28) {
        const indMainKey = buildStage >= 0.78 ? keyFurnace : (buildStage >= 0.45 ? keyFoundry : keyKiln);
        bIndMain = tryPlaceBuilding({
          id: 'industry_foundry',
          role: 'foundry',
          district: 'industry',
          spriteKey: indMainKey,
          gx: indGx + jitter(1.2),
          gy: indGy + jitter(1.2),
          footW: 4,
          footH: 4,
          pad: 1,
          scale: bScale(indMainKey, 0.88),
          paveStyle: 'dirt',
          searchRadius: 8,
        });

        if (buildStage >= 0.45) {
          tryPlaceBuilding({
            id: 'industry_workshop',
            role: 'workshop',
            district: 'industry',
            spriteKey: keyWorkshop,
            gx: indGx + 5.0 + jitter(1.2),
            gy: indGy + 2.5 + jitter(1.2),
            footW: 3,
            footH: 3,
            pad: 1,
            scale: bScale(keyWorkshop, 0.84),
            paveStyle: 'dirt',
            searchRadius: 8,
          });
        }

        if (buildStage >= 0.72) {
          tryPlaceBuilding({
            id: 'industry_smelter_2',
            role: 'foundry',
            district: 'industry',
            spriteKey: keyFoundry,
            gx: indGx - 4.5 + jitter(1.2),
            gy: indGy + 4.2 + jitter(1.2),
            footW: 3,
            footH: 3,
            pad: 1,
            scale: bScale(keyFoundry, 0.84),
            paveStyle: 'dirt',
            searchRadius: 8,
          });
        }
      }

      // ---- 5. SE HARBOR QUAY (West Riverbank) ----
      if (buildStage >= 0.40) {
        bHarborMain = tryPlaceBuilding({
          id: 'harbor_quay_main',
          role: 'harbor',
          district: 'harbor',
          spriteKey: keyHarbor,
          gx: harborBankGx,
          gy: harborGy,
          footW: 4,
          footH: 4,
          pad: 1,
          scale: bScale(keyHarbor, 0.88),
          paveStyle: 'harbor',
          minElev: 0.28,
          maxSlope: 0.28,
          searchRadius: 8,
        });

        if (buildStage >= 0.72 && bHarborMain) {
          tryPlaceBuilding({
            id: 'harbor_warehouse',
            role: 'granary',
            district: 'harbor',
            spriteKey: keyGranary,
            gx: bHarborMain.gx - 5.2,
            gy: bHarborMain.gy + 1.5,
            footW: 3,
            footH: 3,
            pad: 1,
            scale: bScale(keyGranary, 0.82),
            paveStyle: 'harbor',
            searchRadius: 7,
          });
        }
      }

      // ---- 6. EAST QUARRY CLIFF RIDGE (Mines & Garrison Fortress) ----
      if (buildStage >= 0.45) {
        bQuarryMain = tryPlaceBuilding({
          id: 'quarry_mine_1',
          role: 'mine',
          district: 'quarry',
          spriteKey: keyMine,
          gx: quarryGx - 1.5,
          gy: quarryGy - 1.5,
          footW: 3,
          footH: 3,
          pad: 1,
          scale: bScale(keyMine, 0.86),
          paveStyle: 'quarry',
          minElev: 0.65,
          maxSlope: 0.36,
          searchRadius: 10,
        });

        if (buildStage >= 0.72) {
          tryPlaceBuilding({
            id: 'quarry_fortress',
            role: 'fortress',
            district: 'quarry',
            spriteKey: keyFortress,
            gx: quarryGx - 1.0,
            gy: quarryGy + 7.5,
            footW: 5,
            footH: 5,
            pad: 1,
            scale: bScale(keyFortress, 0.90),
            paveStyle: 'quarry',
            minElev: 0.55,
            maxSlope: 0.34,
            searchRadius: 10,
          });

          tryPlaceBuilding({
            id: 'quarry_mine_2',
            role: 'mine',
            district: 'quarry',
            spriteKey: keyMine,
            gx: quarryGx + 3.2,
            gy: quarryGy - 5.5,
            footW: 3,
            footH: 3,
            pad: 1,
            scale: bScale(keyMine, 0.84),
            paveStyle: 'quarry',
            minElev: 0.75,
            maxSlope: 0.38,
            searchRadius: 10,
          });
        } else {
          tryPlaceBuilding({
            id: 'quarry_outpost_tower',
            role: 'tower',
            district: 'quarry',
            spriteKey: keyTower,
            gx: quarryGx - 2.0,
            gy: quarryGy + 5.5,
            footW: 3,
            footH: 3,
            pad: 1,
            scale: bScale(keyTower, 0.84),
            paveStyle: 'quarry',
            minElev: 0.55,
            maxSlope: 0.34,
            searchRadius: 9,
          });
        }
      }
    }

    recomputeSlopes();

    // -----------------------------------------------------------------------
    // STAGE 6: A* COST-FIELD STONE ROAD NETWORK (buildStage >= 0.15)
    // -----------------------------------------------------------------------
    const roads = [];
    const roadCoreStrength = new Float32Array(N);
    const roadEdgeStrength = new Float32Array(N);

    function findNearestWalkableTile(gx, gy) {
      const ix = clamp(Math.round(gx), 5, GRID_W - 6);
      const iy = clamp(Math.round(gy), 5, GRID_H - 6);
      for (let r = 0; r <= 8; r++) {
        for (let dy = -r; dy <= r; dy++) {
          for (let dx = -r; dx <= r; dx++) {
            if (r > 0 && Math.abs(dx) !== r && Math.abs(dy) !== r) continue;
            const x = ix + dx;
            const y = iy + dy;
            if (x < 5 || x >= GRID_W - 5 || y < 5 || y >= GRID_H - 5) continue;
            const idx = y * GRID_W + x;
            const o = occ[idx];
            if (o !== OCC_BUILDING && o !== OCC_WATER && heights[idx] > WATER_LEVEL + 0.20) {
              return { gx: x, gy: y };
            }
          }
        }
      }
      return { gx: ix, gy: iy };
    }

    function paintRoadPath(name, path, widthScale) {
      if (!path || path.length < 2) return;
      const halfCore = (0.95 + 0.25 * buildStage) * (widthScale || 1.0); // ~1.0..1.25 -> total ~2.0..2.5 tiles
      const halfEdge = halfCore + 0.95;
      const rPad = Math.ceil(halfEdge);

      const worldPts = [];
      for (let i = 0; i < path.length; i++) {
        const pt = path[i];
        const idxC = pt.gy * GRID_W + pt.gx;
        if (occ[idxC] === OCC_FREE || occ[idxC] === OCC_CLIFF) {
          occ[idxC] = OCC_ROAD;
        }
        const elev = heights[idxC];
        const wp = gridToWorld(pt.gx, pt.gy, elev);
        worldPts.push({ gx: pt.gx, gy: pt.gy, elev, wx: wp.x, wy: wp.y });

        for (let dy = -rPad; dy <= rPad; dy++) {
          for (let dx = -rPad; dx <= rPad; dx++) {
            const nx = pt.gx + dx;
            const ny = pt.gy + dy;
            if (nx < 1 || nx >= GRID_W - 1 || ny < 1 || ny >= GRID_H - 1) continue;
            const nIdx = ny * GRID_W + nx;
            if (heights[nIdx] <= WATER_LEVEL + 0.14) continue;

            const nWobble = (roadNoise[nIdx] - 0.5) * 0.35;
            const dist = Math.hypot(dx, dy) + nWobble;
            if (dist <= halfCore) {
              const s = 1.0 - smoothstep(halfCore * 0.45, halfCore, dist);
              if (s > roadCoreStrength[nIdx]) roadCoreStrength[nIdx] = s;
              if (dist <= 0.95 && occ[nIdx] === OCC_FREE) {
                occ[nIdx] = OCC_ROAD;
              }
            }
            if (dist <= halfEdge) {
              const e = 1.0 - smoothstep(halfCore * 0.5, halfEdge, dist);
              if (e > roadEdgeStrength[nIdx]) roadEdgeStrength[nIdx] = e;
            }
          }
        }
      }

      roads.push({
        id: 'road_' + name,
        name,
        points: worldPts,
      });
    }

    if (buildStage >= 0.15) {
      const astarCtx = { heights, slopes, occ, roadNoise, rampMask };
      const plazaHub = plazaCenterReserve
        ? findNearestWalkableTile(plazaCenterReserve.gx + 1.5, plazaCenterReserve.gy + 1.5)
        : findNearestWalkableTile(basinGx + 1.5, basinGy + 0.5);

      // 1. Central Plaza <-> Acropolis Stairway (via Ceremonial Ramp)
      const acroTarget = bAcroMain
        ? findNearestWalkableTile(bAcroMain.gx + 2.5, bAcroMain.gy + 2.5)
        : findNearestWalkableTile(rampTopGx, rampTopGy);
      if (buildStage >= 0.38) {
        const pAcro = findRoadPathAStar(plazaHub.gx, plazaHub.gy, acroTarget.gx, acroTarget.gy, astarCtx);
        paintRoadPath('plaza_to_acropolis', pAcro, 1.15);
      }

      // 2. Central Plaza <-> Grand City Gate <-> Hero Bridge <-> Far Bank / Quarry
      if (bridgeInfo && buildStage >= 0.35) {
        const wEntry = findNearestWalkableTile(bridgeInfo.westBank - 1, bridgeInfo.gy);
        const eExit = findNearestWalkableTile(bridgeInfo.eastBank + 1, bridgeInfo.gy);

        if (bCityGate && bCityGate.role === 'gate') {
          const gateY = Math.round(bCityGate.gy);
          const gateWest = findNearestWalkableTile(bCityGate.minGx - 1, gateY);
          const gateEast = findNearestWalkableTile(bCityGate.maxGx + 1, gateY);
          const pPlazaToGate = findRoadPathAStar(plazaHub.gx, plazaHub.gy, gateWest.gx, gateWest.gy, astarCtx);
          const pGateToBridge = findRoadPathAStar(gateEast.gx, gateEast.gy, wEntry.gx, wEntry.gy, astarCtx);
          paintRoadPath('plaza_to_gate', pPlazaToGate, 1.15);
          paintRoadPath('gate_to_bridge', pGateToBridge, 1.15);
        } else {
          const pToBridge = findRoadPathAStar(plazaHub.gx, plazaHub.gy, wEntry.gx, wEntry.gy, astarCtx);
          paintRoadPath('plaza_to_bridge', pToBridge, 1.15);
        }

        // Straight bridge deck connection across span (for actor waypoints)
        const bridgePts = [];
        for (let gx = bridgeInfo.westBank - 1; gx <= bridgeInfo.eastBank + 1; gx++) {
          bridgePts.push({ gx, gy: bridgeInfo.gy });
        }
        roads.push({
          id: 'road_bridge_span',
          name: 'bridge_span',
          points: bridgePts.map((p) => {
            const wp = gridToWorld(p.gx, p.gy, bridgeInfo.abutmentH);
            return { gx: p.gx, gy: p.gy, elev: bridgeInfo.abutmentH, wx: wp.x, wy: wp.y };
          }),
        });

        const quarryTarget = bQuarryMain
          ? findNearestWalkableTile(bQuarryMain.gx - 2.0, bQuarryMain.gy + 2.0)
          : findNearestWalkableTile(quarryGx - 2, quarryGy);
        const pToQuarry = findRoadPathAStar(eExit.gx, eExit.gy, quarryTarget.gx, quarryTarget.gy, astarCtx);
        paintRoadPath('bridge_to_quarry', pToQuarry, 1.0);
      }

      // 3. Central Plaza <-> SW Farm Valley (terminates at Windmill edge, leaving diamond farm quilt unbroken)
      if (buildStage >= 0.25) {
        const farmTarget = bFarmMain
          ? findNearestWalkableTile(bFarmMain.gx + 1.5, bFarmMain.gy + 1.8)
          : findNearestWalkableTile(farmGx + 2, farmGy - 5);
        const pFarm = findRoadPathAStar(plazaHub.gx, plazaHub.gy, farmTarget.gx, farmTarget.gy, astarCtx);
        paintRoadPath('plaza_to_farms', pFarm, 0.95);
      }

      // 4. Central Plaza <-> NW Industry / Smelter Quarter
      if (buildStage >= 0.28) {
        const indTarget = bIndMain
          ? findNearestWalkableTile(bIndMain.gx + 2.5, bIndMain.gy + 1.5)
          : findNearestWalkableTile(indGx, indGy);
        const pInd = findRoadPathAStar(plazaHub.gx, plazaHub.gy, indTarget.gx, indTarget.gy, astarCtx);
        paintRoadPath('plaza_to_industry', pInd, 0.95);
      }

      // 5. Central Plaza <-> SE Harbor Quay
      if (buildStage >= 0.40) {
        const harborTarget = bHarborMain
          ? findNearestWalkableTile(bHarborMain.gx - 2.5, bHarborMain.gy - 1.5)
          : findNearestWalkableTile(harborBankGx - 2, harborGy);
        const pHarbor = findRoadPathAStar(plazaHub.gx, plazaHub.gy, harborTarget.gx, harborTarget.gy, astarCtx);
        paintRoadPath('plaza_to_harbor', pHarbor, 1.05);
      }
    }

    // -----------------------------------------------------------------------
    // STAGE 7: LUSH AoE2:DE ISOMETRIC DIAMOND FARM PLOTS (buildStage >= 0.25)
    // -----------------------------------------------------------------------
    const farmMask = new Float32Array(N);
    const farmPathMask = new Float32Array(N);
    const farmPlots = [];

    if (buildStage >= 0.25) {
      const farmKeys =
        Array.isArray(biome.farmPlotKeys) && biome.farmPlotKeys.length > 0
          ? biome.farmPlotKeys
          : (isOcean
              ? ['hero_kelp_garden_ocean']
              : (isMars ? ['hero_mars_greenhouse_plot'] : ['hero_wheat_field_earth', 'hero_vineyard_earth']));

      const targetPlotCount = buildStage >= 0.72 ? 6 : (buildStage >= 0.45 ? 5 : 4);
      const fBaseGx = Math.round(farmGx - 1.0);
      const fBaseGy = Math.round(farmGy + 1.0);

      // Clean staggered isometric diamond grid (spacing 6 tiles -> 5x5 core + crisp 1-tile dirt footpath)
      const gridOffsets = [
        { dx: -3, dy: -2, keyIdx: 0 },
        { dx: 3, dy: -2, keyIdx: 1 },
        { dx: -3, dy: 4, keyIdx: 0 },
        { dx: 3, dy: 4, keyIdx: 0 },
        { dx: -9, dy: 1, keyIdx: 1 },
        { dx: 3, dy: 10, keyIdx: 0 },
        { dx: -3, dy: 10, keyIdx: 1 },
        { dx: 9, dy: 4, keyIdx: 0 },
        { dx: -9, dy: 7, keyIdx: 0 },
        { dx: -9, dy: -5, keyIdx: 1 },
      ];

      function canPlaceFarmPlot(minGx, maxGx, minGy, maxGy) {
        if (minGx < 6 || maxGx > GRID_W - 7 || minGy < 6 || maxGy > GRID_H - 7) return false;
        for (let gy = minGy - 1; gy <= maxGy + 1; gy++) {
          for (let gx = minGx - 1; gx <= maxGx + 1; gx++) {
            const idx = gy * GRID_W + gx;
            const o = occ[idx];
            const inCore = gx >= minGx && gx <= maxGx && gy >= minGy && gy <= maxGy;
            if (o === OCC_BUILDING || o === OCC_BRIDGE || o === OCC_WATER) return false;
            if (inCore) {
              if (o === OCC_FARM) return false;
              if (heights[idx] < 0.28) return false;
              if (slopes[idx] > 0.28) return false;
              if (roadCoreStrength[idx] > 0.35) return false;
            } else if (heights[idx] <= WATER_LEVEL + 0.14) {
              return false;
            }
          }
        }
        // Strict non-overlap with buildings (1-tile clearance) & other farm plots (0.5-tile footpath clearance)
        for (let i = 0; i < buildings.length; i++) {
          const b = buildings[i];
          if (
            minGx <= b.maxGx + 1 &&
            maxGx >= b.minGx - 1 &&
            minGy <= b.maxGy + 1 &&
            maxGy >= b.minGy - 1
          ) {
            return false;
          }
        }
        for (let i = 0; i < farmPlots.length; i++) {
          const fp = farmPlots[i];
          if (
            minGx <= fp.maxGx &&
            maxGx >= fp.minGx &&
            minGy <= fp.maxGy &&
            maxGy >= fp.minGy
          ) {
            return false;
          }
        }
        return true;
      }

      for (let i = 0; i < gridOffsets.length && farmPlots.length < targetPlotCount; i++) {
        const go = gridOffsets[i];
        const cx = fBaseGx + go.dx;
        const cy = fBaseGy + go.dy;
        let chosen = null;

        // Try exact diamond grid node first, then allow subtle 1-2 tile shift if blocked by a road/slope
        for (let r = 0; r <= 2 && !chosen; r++) {
          for (let sy = -r; sy <= r && !chosen; sy++) {
            for (let sx = -r; sx <= r && !chosen; sx++) {
              if (r > 0 && Math.abs(sx) !== r && Math.abs(sy) !== r) continue;
              const minGx = cx + sx - 2;
              const maxGx = cx + sx + 2;
              const minGy = cy + sy - 2;
              const maxGy = cy + sy + 2;
              if (canPlaceFarmPlot(minGx, maxGx, minGy, maxGy)) {
                chosen = { minGx, maxGx, minGy, maxGy };
              }
            }
          }
        }
        if (!chosen) continue;

        // Compute gentle terrace mean elevation across 5x5 core
        let sumH = 0;
        let cnt = 0;
        for (let gy = chosen.minGy; gy <= chosen.maxGy; gy++) {
          for (let gx = chosen.minGx; gx <= chosen.maxGx; gx++) {
            sumH += heights[gy * GRID_W + gx];
            cnt++;
          }
        }
        const plotElev = Math.max(0.36, sumH / Math.max(1, cnt));

        // Gently flatten 5x5 core + feathered dirt border so isometric diamond sits flush without hill clipping
        for (let gy = chosen.minGy - 2; gy <= chosen.maxGy + 2; gy++) {
          for (let gx = chosen.minGx - 2; gx <= chosen.maxGx + 2; gx++) {
            if (gx < 2 || gx >= GRID_W - 2 || gy < 2 || gy >= GRID_H - 2) continue;
            const idx = gy * GRID_W + gx;
            const inCore = gx >= chosen.minGx && gx <= chosen.maxGx && gy >= chosen.minGy && gy <= chosen.maxGy;
            const dx = gx < chosen.minGx ? chosen.minGx - gx : (gx > chosen.maxGx ? gx - chosen.maxGx : 0);
            const dy = gy < chosen.minGy ? chosen.minGy - gy : (gy > chosen.maxGy ? gy - chosen.maxGy : 0);
            const dist = Math.hypot(dx, dy);

            if (inCore) {
              occ[idx] = OCC_FARM;
              farmMask[idx] = 1.0;
              heights[idx] = lerp(heights[idx], plotElev, 0.90);
            } else if (dist <= 1.5) {
              if (occ[idx] === OCC_FREE && heights[idx] > WATER_LEVEL + 0.16) {
                farmPathMask[idx] = Math.max(farmPathMask[idx], 0.72);
                heights[idx] = lerp(heights[idx], plotElev, 0.42);
              }
            } else if (dist <= 2.3) {
              if (occ[idx] === OCC_FREE && heights[idx] > WATER_LEVEL + 0.16) {
                heights[idx] = lerp(heights[idx], plotElev, 0.18);
              }
            }
          }
        }

        const plotCx = (chosen.minGx + chosen.maxGx) * 0.5;
        const plotCy = (chosen.minGy + chosen.maxGy) * 0.5;
        const plotKey = farmKeys[go.keyIdx % farmKeys.length];
        const plotScale = Number(randRange(rngLayout, 0.80, 0.86).toFixed(3));
        const wp = gridToWorld(plotCx, plotCy, plotElev);

        farmPlots.push({
          id: 'farm_plot_' + farmPlots.length,
          kind: 'farm_plot',
          spriteKey: plotKey,
          key: plotKey,
          propKey: plotKey,
          gx: Number(plotCx.toFixed(2)),
          gy: Number(plotCy.toFixed(2)),
          elev: Number(plotElev.toFixed(4)),
          wx: wp.x,
          wy: wp.y,
          scale: plotScale,
          footW: 5,
          footH: 5,
          minGx: chosen.minGx,
          maxGx: chosen.maxGx,
          minGy: chosen.minGy,
          maxGy: chosen.maxGy,
          tint: 0xffffff,
          flipX: false,
          zBias: -18,
          groundColor: bounceRgb[5].slice(),
        });
      }
    }

    // -----------------------------------------------------------------------
    // STAGE 8: FINAL BUILDING FOOTPRINT FLATNESS LOCK PASS (STRICT ZERO TILT)
    // -----------------------------------------------------------------------
    // Guarantees max(|h - hCenter|) < 0.001 (<< 0.02) inside EVERY building's core footprint!
    if (plazaCenterReserve) {
      for (let gy = plazaCenterReserve.minGy; gy <= plazaCenterReserve.maxGy; gy++) {
        for (let gx = plazaCenterReserve.minGx; gx <= plazaCenterReserve.maxGx; gx++) {
          heights[gy * GRID_W + gx] = plazaCenterReserve.elev;
        }
      }
    }
    for (let i = 0; i < buildings.length; i++) {
      const b = buildings[i];
      for (let gy = b.minGy; gy <= b.maxGy; gy++) {
        for (let gx = b.minGx; gx <= b.maxGx; gx++) {
          heights[gy * GRID_W + gx] = b.elev;
        }
      }
      // Smooth 1-tile immediate non-building ring to prevent micro-steps from adjacent farm terracing
      for (let gy = b.minGy - 1; gy <= b.maxGy + 1; gy++) {
        for (let gx = b.minGx - 1; gx <= b.maxGx + 1; gx++) {
          if (gx >= b.minGx && gx <= b.maxGx && gy >= b.minGy && gy <= b.maxGy) continue;
          const idx = gy * GRID_W + gx;
          if (occ[idx] !== OCC_BUILDING && occ[idx] !== OCC_BRIDGE && occ[idx] !== OCC_WATER && heights[idx] > WATER_LEVEL + 0.18) {
            const diff = heights[idx] - b.elev;
            if (Math.abs(diff) > 0.16) {
              heights[idx] = b.elev + Math.sign(diff) * 0.16;
            }
          }
        }
      }
      const wp = gridToWorld(b.gx, b.gy, b.elev);
      b.wx = wp.x;
      b.wy = wp.y;
    }

    recomputeSlopes();

    // -----------------------------------------------------------------------
    // STAGE 9: NORMALIZED 6-MATERIAL SPLAT MAPS (splatA, splatB) & macroVar
    // -----------------------------------------------------------------------
    // splatA: [R: base_ground, G: rich_soil, B: cliff_rock, A: shore_sand]
    // splatB: [R: cobble_plaza, G: farmland_furrow, B: road_dirt, A: crevice_ao]
    const splatA = new Uint8Array(N * 4);
    const splatB = new Uint8Array(N * 4);
    const macroVar = new Uint8Array(N * 4);

    // Pre-accumulate organic foundation paving weights from placed buildings
    const foundPlaza = new Float32Array(N);
    const foundDirt = new Float32Array(N);
    const foundQuarry = new Float32Array(N);

    for (let i = 0; i < foundationPatches.length; i++) {
      const fp = foundationPatches[i];
      const padR = Math.ceil(fp.feather + 0.5);
      const x0 = clamp(fp.minGx - padR, 1, GRID_W - 2);
      const x1 = clamp(fp.maxGx + padR, 1, GRID_W - 2);
      const y0 = clamp(fp.minGy - padR, 1, GRID_H - 2);
      const y1 = clamp(fp.maxGy + padR, 1, GRID_H - 2);

      for (let gy = y0; gy <= y1; gy++) {
        for (let gx = x0; gx <= x1; gx++) {
          const idx = gy * GRID_W + gx;
          if (heights[idx] <= WATER_LEVEL + 0.12) continue;
          const dx = gx < fp.minGx ? fp.minGx - gx : (gx > fp.maxGx ? gx - fp.maxGx : 0);
          const dy = gy < fp.minGy ? fp.minGy - gy : (gy > fp.maxGy ? gy - fp.maxGy : 0);
          const noiseBreak = (noiseDetail.noise2D(gx * 0.42 + 7.1, gy * 0.42 + 2.9)) * 0.65;
          const dist = Math.hypot(dx, dy) + noiseBreak;

          if (fp.paveStyle === 'plaza' || fp.paveStyle === 'harbor') {
            const wP = 1.0 - smoothstep(0.35, 1.85, dist);
            if (wP > foundPlaza[idx]) foundPlaza[idx] = wP;
            const wD = (1.0 - smoothstep(0.85, 2.55, dist)) * 0.55;
            if (wD > foundDirt[idx]) foundDirt[idx] = wD;
          } else if (fp.paveStyle === 'quarry') {
            const wQ = 1.0 - smoothstep(0.35, 2.1, dist);
            if (wQ > foundQuarry[idx]) foundQuarry[idx] = wQ;
            const wD = (1.0 - smoothstep(0.6, 2.4, dist)) * 0.65;
            if (wD > foundDirt[idx]) foundDirt[idx] = wD;
          } else {
            // 'dirt' or 'wild' rural foundation skirt
            const wD = 1.0 - smoothstep(0.30, fp.paveStyle === 'wild' ? 1.55 : 2.15, dist);
            if (wD > foundDirt[idx]) foundDirt[idx] = wD;
          }
        }
      }
    }

    const wBuf = new Float64Array(6);
    const uBuf = new Uint8Array(6);
    const remBuf = new Float64Array(6);

    function normalizeSixTo255(w0, w1, w2, w3, w4, w5) {
      wBuf[0] = w0 > 0 ? w0 : 0;
      wBuf[1] = w1 > 0 ? w1 : 0;
      wBuf[2] = w2 > 0 ? w2 : 0;
      wBuf[3] = w3 > 0 ? w3 : 0;
      wBuf[4] = w4 > 0 ? w4 : 0;
      wBuf[5] = w5 > 0 ? w5 : 0;

      let sum = wBuf[0] + wBuf[1] + wBuf[2] + wBuf[3] + wBuf[4] + wBuf[5];
      if (sum <= 1e-8) {
        wBuf[0] = 1.0;
        sum = 1.0;
      }

      let intSum = 0;
      const scale = 255.0 / sum;
      for (let k = 0; k < 6; k++) {
        const exact = wBuf[k] * scale;
        const fl = Math.floor(exact);
        uBuf[k] = fl;
        remBuf[k] = exact - fl;
        intSum += fl;
      }

      // Largest-remainder distribution guarantees exact sum === 255
      let rem = 255 - intSum;
      while (rem > 0) {
        let bestK = 0;
        let bestR = -1;
        for (let k = 0; k < 6; k++) {
          if (remBuf[k] > bestR) {
            bestR = remBuf[k];
            bestK = k;
          }
        }
        uBuf[bestK]++;
        remBuf[bestK] = -1;
        rem--;
      }
    }

    for (let gy = 0; gy < GRID_H; gy++) {
      const ym = gy > 0 ? gy - 1 : 0;
      const yp = gy < GRID_H - 1 ? gy + 1 : GRID_H - 1;
      for (let gx = 0; gx < GRID_W; gx++) {
        const xm = gx > 0 ? gx - 1 : 0;
        const xp = gx < GRID_W - 1 ? gx + 1 : GRID_W - 1;
        const idx = gy * GRID_W + gx;

        const h = heights[idx];
        const sl = slopes[idx];

        const nSoil = 0.5 + 0.5 * noiseMain.fbm(gx * 0.075 + 21.3, gy * 0.075 + 9.1, 3);
        const nMicro = 0.5 + 0.5 * noiseDetail.noise2D(gx * 0.34 + 4.7, gy * 0.34 + 13.3);
        const nMacroLow = noiseVar.warpedFbm(gx * 0.032 + 1.9, gy * 0.032 + 8.4, 3, 0.7, 0.5);

        // 1. Cliff rock (auto-driven by local slope gradient |∇h| > 0.24 AND high peaks / quarry / waterfall face)
        let wCliff =
          smoothstep(0.20, 0.38, sl + (nMicro - 0.5) * 0.06) * 1.15 +
          smoothstep(1.92, 2.55, h + (nSoil - 0.5) * 0.18) * 0.75 +
          foundQuarry[idx] * 0.65 +
          waterfallFaceMask[idx] * 0.95;
        // Don't let cliff rock overpower paved Acropolis flat top
        if (sl < 0.14 && foundPlaza[idx] > 0.4) {
          wCliff *= 0.25;
        }
        wCliff = clamp(wCliff, 0, 1.4);

        // 2. Shore sand (smoothly driven along riverbanks & shallow underwater beds h ∈ [-0.8, +0.28])
        let wShore = 0;
        if (h >= -0.92 && h <= 0.36) {
          const lowSide = smoothstep(-0.90, -0.35, h);
          const highSide = 1.0 - smoothstep(0.06, 0.32 + (nMicro - 0.5) * 0.08, h);
          wShore = lowSide * highSide * 1.05;
        }
        // Upper highland tributary wet stone/shore bed
        if (upperStreamMask[idx] > 0.1) {
          wShore = Math.max(wShore, upperStreamMask[idx] * 0.72);
        }

        // 3. Cobble plaza (city center square, acropolis terrace, harbor quay, A* stone roads, civic foundations)
        let wCobble = 0;
        if (buildStage >= 0.25 && h > WATER_LEVEL + 0.14) {
          // Central civic plaza paving (grows organically with buildStage)
          if (buildStage >= 0.38) {
            const plazaRad = lerp(3.4, 7.2, smoothstep(0.38, 1.0, buildStage));
            const pDist = Math.hypot(gx - basinGx, gy - basinGy) + (nMicro - 0.5) * 1.35;
            const plazaCoat = (1.0 - smoothstep(plazaRad * 0.55, plazaRad, pDist)) * smoothstep(0.36, 0.72, buildStage);
            wCobble = Math.max(wCobble, plazaCoat * 0.92);
          }
          // Acropolis grand ceremonial terrace paving
          if (buildStage >= 0.50 && h > 1.85 && sl < 0.18) {
            const aDist = Math.hypot((gx - acroGx) / (acroRx * 0.78), (gy - acroGy) / (acroRy * 0.78)) + (nMicro - 0.5) * 0.22;
            const acroCoat = (1.0 - smoothstep(0.55, 0.96, aDist)) * smoothstep(0.45, 0.85, buildStage);
            wCobble = Math.max(wCobble, acroCoat * 0.88);
          }
          // SE Harbor stone quay
          if (buildStage >= 0.45 && bHarborMain) {
            const hDist = Math.hypot(gx - bHarborMain.gx, gy - bHarborMain.gy) + (nMicro - 0.5) * 1.1;
            wCobble = Math.max(wCobble, (1.0 - smoothstep(1.8, 4.4, hDist)) * 0.88);
          }
          // A* stone road network (transitions from dirt track -> grand cobble road with buildStage)
          const stoneRoadRatio = smoothstep(0.28, 0.72, buildStage);
          wCobble = Math.max(wCobble, roadCoreStrength[idx] * stoneRoadRatio * 0.96);
          // Ceremonial ramp grand stone stairway
          if (buildStage >= 0.45 && rampMask[idx] > 0.25) {
            wCobble = Math.max(wCobble, rampMask[idx] * smoothstep(0.42, 0.78, buildStage) * 0.86);
          }
          // Civic building foundations
          wCobble = Math.max(wCobble, foundPlaza[idx] * 0.90);

          // Dampen cobble on sheer cliffs
          wCobble *= 1.0 - smoothstep(0.28, 0.42, sl);
        }

        // 4. Farmland furrows (SW terraced agricultural valley when buildStage >= 0.25)
        let wFarm = buildStage >= 0.25 ? farmMask[idx] * 1.05 : 0;
        wFarm *= 1.0 - smoothstep(0.18, 0.28, sl);
        if (wCobble > 0.35) wFarm *= 1.0 - wCobble;

        // 5. Rich soil (fertile lowlands, valley loam, deep riverbed silt, dirt skirts)
        const valleyRichness =
          smoothstep(1.35, 0.50, h) * 0.42 +
          smoothstep(0.42, 0.78, nSoil) * 0.46 +
          smoothstep(-0.35, -0.92, h) * 0.78; // deep channel silt/kelp bed
        let wRich = valleyRichness + foundDirt[idx] * 0.45 + roadEdgeStrength[idx] * 0.35;
        if (isMars) {
          wRich *= 0.88;
        }

        // 6. Base ground (meadow grass / coral seabed / Martian regolith)
        let wBase = 0.78 - smoothstep(0.55, 0.90, nSoil) * 0.32 + (nMicro - 0.5) * 0.14;
        if (h < -0.25) {
          wBase *= smoothstep(-0.85, -0.15, h);
        }
        wBase = Math.max(0.05, wBase);

        // Priority attenuation so crisp features (cliff, cobble, farm, shore) read cleanly without muddiness
        const featureDominance = clamp(wCliff * 0.85 + wCobble * 0.92 + wFarm * 0.92 + wShore * 0.78, 0, 0.96);
        const groundRemain = 1.0 - featureDominance;
        wBase *= groundRemain;
        wRich *= groundRemain + foundDirt[idx] * 0.35;

        normalizeSixTo255(wBase, wRich, wCliff, wShore, wCobble, wFarm);

        const o4 = idx * 4;
        splatA[o4 + 0] = uBuf[0]; // base_ground
        splatA[o4 + 1] = uBuf[1]; // rich_soil
        splatA[o4 + 2] = uBuf[2]; // cliff_rock
        splatA[o4 + 3] = uBuf[3]; // shore_sand
        splatB[o4 + 0] = uBuf[4]; // cobble_plaza
        splatB[o4 + 1] = uBuf[5]; // farmland_furrow

        // Detail channel B (6): road_dirt (compacted earth footpaths & building foundation skirts)
        let roadDirt = 0;
        if (h > WATER_LEVEL + 0.12) {
          // Dirt track weight in early-mid eras + worn edges flanking stone roads
          const dirtRoadBias = 1.0 - smoothstep(0.45, 0.88, buildStage) * 0.55;
          roadDirt = Math.max(
            roadCoreStrength[idx] * dirtRoadBias * 0.85,
            roadEdgeStrength[idx] * 0.72,
            foundDirt[idx] * 0.85,
            farmPathMask[idx] * 0.68
          );
          // Reduce dirt right over solid cobble core so stone reads crisp
          roadDirt *= 1.0 - wCobble * 0.65;
        }
        splatB[o4 + 2] = clamp(Math.round(roadDirt * 255), 0, 255);

        // Detail channel A (7): crevice_ao (concave valley / cliff-foot / shoreline ambient occlusion)
        const avgNeighbors =
          (heights[gy * GRID_W + xm] +
            heights[gy * GRID_W + xp] +
            heights[ym * GRID_W + gx] +
            heights[yp * GRID_W + gx]) *
          0.25;
        const concavity = Math.max(0, avgNeighbors - h); // >0 in valleys & cliff feet
        const cliffFootAo = smoothstep(0.015, 0.18, concavity) * 0.72;
        const slopeDark = smoothstep(0.24, 0.58, sl) * 0.22;
        const shoreAo = h >= -0.35 && h <= 0.18 ? (1.0 - Math.abs(h + 0.06) / 0.29) * 0.28 : 0;
        const creviceVal = clamp(cliffFootAo + slopeDark + shoreAo, 0, 1);
        // AO visibility: 255 = open sunlit ground, lower = concave cliff-foot / valley / shoreline AO
        splatB[o4 + 3] = clamp(Math.round((1.0 - creviceVal) * 255), 0, 255);

        // macroVar: [R: moisture, G: warm/cool hue shift, B: elevation/ridge mask, A: micro-breakup]
        const riverProx = Math.exp(-Math.pow((gx - rawRiverCenterX(gy)) / 14.0, 2));
        const moisture = clamp(
          0.42 + riverProx * 0.42 + smoothstep(1.6, 0.2, h) * 0.22 + nMacroLow * 0.22,
          0,
          1
        );
        const hueShift = clamp(0.5 + nMacroLow * 0.42 + (nSoil - 0.5) * 0.14, 0, 1);
        const convexity = Math.max(0, h - avgNeighbors);
        const ridgeMask = clamp((h + 1.0) / 3.8 + smoothstep(0.01, 0.14, convexity) * 0.28, 0, 1);
        const microBreak = clamp(
          0.5 + 0.48 * noiseDetail.noise2D(gx * 0.55 + 17.3, gy * 0.55 + 31.7),
          0,
          1
        );

        macroVar[o4 + 0] = Math.round(moisture * 255);
        macroVar[o4 + 1] = Math.round(hueShift * 255);
        macroVar[o4 + 2] = Math.round(ridgeMask * 255);
        macroVar[o4 + 3] = Math.round(microBreak * 255);
      }
    }

    // -----------------------------------------------------------------------
    // HELPER: Weighted 6-Material Ground-Bounce RGB Sampler
    // -----------------------------------------------------------------------
    function sampleGroundColor(gx, gy) {
      const ix = clamp(Math.round(gx), 0, GRID_W - 1);
      const iy = clamp(Math.round(gy), 0, GRID_H - 1);
      const o4 = (iy * GRID_W + ix) * 4;
      const w0 = splatA[o4 + 0];
      const w1 = splatA[o4 + 1];
      const w2 = splatA[o4 + 2];
      const w3 = splatA[o4 + 3];
      const w4 = splatB[o4 + 0];
      const w5 = splatB[o4 + 1];
      const inv = 1.0 / Math.max(1, w0 + w1 + w2 + w3 + w4 + w5);

      const r =
        (w0 * bounceRgb[0][0] +
          w1 * bounceRgb[1][0] +
          w2 * bounceRgb[2][0] +
          w3 * bounceRgb[3][0] +
          w4 * bounceRgb[4][0] +
          w5 * bounceRgb[5][0]) *
        inv;
      const g =
        (w0 * bounceRgb[0][1] +
          w1 * bounceRgb[1][1] +
          w2 * bounceRgb[2][1] +
          w3 * bounceRgb[3][1] +
          w4 * bounceRgb[4][1] +
          w5 * bounceRgb[5][1]) *
        inv;
      const b =
        (w0 * bounceRgb[0][2] +
          w1 * bounceRgb[1][2] +
          w2 * bounceRgb[2][2] +
          w3 * bounceRgb[3][2] +
          w4 * bounceRgb[4][2] +
          w5 * bounceRgb[5][2]) *
        inv;

      return [
        Number(clamp(r, 0, 1).toFixed(4)),
        Number(clamp(g, 0, 1).toFixed(4)),
        Number(clamp(b, 0, 1).toFixed(4)),
      ];
    }

    // Update groundColor for all placed buildings, heroProps & farmPlots
    for (let i = 0; i < buildings.length; i++) {
      buildings[i].groundColor = sampleGroundColor(buildings[i].gx, buildings[i].gy);
    }
    for (let i = 0; i < heroProps.length; i++) {
      const hp = heroProps[i];
      const sampleX = hp.westBank ? hp.westBank.gx : hp.gx;
      const sampleY = hp.westBank ? hp.westBank.gy : hp.gy;
      hp.groundColor = sampleGroundColor(sampleX, sampleY);
    }
    for (let i = 0; i < farmPlots.length; i++) {
      farmPlots[i].groundColor = sampleGroundColor(farmPlots[i].gx, farmPlots[i].gy);
    }

    // -----------------------------------------------------------------------
    // STAGE 10: DENSE CLUSTERED MULTI-LAYER AoE2:DE FORESTS & FLORA GROVES
    //           (STRICT ZERO OVERLAP WITH BUILDINGS, ROADS, FARMS, BRIDGES, WATER)
    // -----------------------------------------------------------------------
    const trees = [];
    const treeKeys = spriteMap.trees || LAND_SPRITE_MAP.trees;
    const groveKeys = spriteMap.groves || LAND_SPRITE_MAP.groves;
    const rockKeys = spriteMap.rocks || LAND_SPRITE_MAP.rocks;

    function isTreeTileClear(gx, gy) {
      const ix = Math.round(gx);
      const iy = Math.round(gy);
      if (ix < 3 || ix >= GRID_W - 3 || iy < 3 || iy >= GRID_H - 3) return false;
      const idx = iy * GRID_W + ix;
      if (occ[idx] !== OCC_FREE) return false;
      if (heights[idx] < 0.26) return false;
      if (slopes[idx] > 0.28) return false;
      if (roadCoreStrength[idx] > 0.14) return false;
      if (farmMask[idx] > 0.04) return false;
      if (rampMask[idx] > 0.22) return false;

      // Keep waterfall face & cliff drop unobstructed
      if (Math.hypot(gx - (wfLipGx + 0.8), gy - (wfLipGy + 1.5)) < 3.6) return false;

      // Keep Hero Plaza Centerpiece square unobstructed
      if (plazaCenterReserve && Math.hypot(gx - plazaCenterReserve.gx, gy - plazaCenterReserve.gy) < 3.2) {
        return false;
      }

      // Ensure 1-tile neighborhood has zero buildings, bridges, water, or farms
      for (let dy = -1; dy <= 1; dy++) {
        for (let dx = -1; dx <= 1; dx++) {
          const nIdx = (iy + dy) * GRID_W + (ix + dx);
          const no = occ[nIdx];
          if (no === OCC_BUILDING || no === OCC_BRIDGE || no === OCC_WATER || no === OCC_FARM) {
            return false;
          }
          if (heights[nIdx] <= WATER_LEVEL + 0.14) return false;
        }
      }

      // Explicit AABB check against every placed building with 1.5-tile safety clearance
      for (let i = 0; i < buildings.length; i++) {
        const b = buildings[i];
        if (
          gx >= b.minGx - 1.5 &&
          gx <= b.maxGx + 1.5 &&
          gy >= b.minGy - 1.5 &&
          gy <= b.maxGy + 1.5
        ) {
          return false;
        }
      }

      // Keep diamond farm plots framed cleanly without trees poking into crops
      for (let i = 0; i < farmPlots.length; i++) {
        const fp = farmPlots[i];
        if (
          gx >= fp.minGx - 0.8 &&
          gx <= fp.maxGx + 0.8 &&
          gy >= fp.minGy - 0.8 &&
          gy <= fp.maxGy + 0.8
        ) {
          return false;
        }
      }
      return true;
    }

    (function scatterDenseClusteredForests() {
      const isPrimeval = buildStage < 0.10;
      const cellStep = isMars ? 2 : 2;
      const maxTrees = isMars
        ? (isPrimeval ? 185 : Math.round(lerp(155, 128, buildStage)))
        : (isPrimeval ? 355 : Math.round(lerp(325, 285, buildStage)));

      // Partition biome floraKeys into dense canopy groves/thickets vs single/accent trees
      const floraList = Array.isArray(biome.floraKeys) && biome.floraKeys.length > 0 ? biome.floraKeys : [];
      const denseFlora = floraList.filter(function (f) {
        const k = String(f.key || '');
        return k.indexOf('grove') >= 0 || k.indexOf('thicket') >= 0 || k.indexOf('mars_flora_1') >= 0;
      });
      const singleFlora = floraList.filter(function (f) {
        const k = String(f.key || '');
        return k.indexOf('grove') < 0 && k.indexOf('thicket') < 0;
      });

      function pickWeightedFlora(list, roll01) {
        if (!list || list.length === 0) return null;
        let totalW = 0;
        for (let i = 0; i < list.length; i++) totalW += Number(list[i].weight || 1);
        let r = roll01 * (totalW || 1);
        for (let i = 0; i < list.length; i++) {
          r -= Number(list[i].weight || 1);
          if (r <= 0) return list[i];
        }
        return list[list.length - 1];
      }

      // Collect fine-grid candidates & deterministically shuffle
      const candidates = [];
      for (let gy = 3; gy < GRID_H - 3; gy += cellStep) {
        for (let gx = 3; gx < GRID_W - 3; gx += cellStep) {
          const jx = Number((gx + randRange(rngForest, -0.85, 0.85)).toFixed(2));
          const jy = Number((gy + randRange(rngForest, -0.85, 0.85)).toFixed(2));
          candidates.push({ gx: jx, gy: jy });
        }
      }
      for (let i = candidates.length - 1; i > 0; i--) {
        const j = Math.floor(rngForest() * (i + 1));
        const tmp = candidates[i];
        candidates[i] = candidates[j];
        candidates[j] = tmp;
      }

      // Two-pass grove-first scattering: Pass 0 fills dense clustered woodland groves; Pass 1 feathers edges
      for (let pass = 0; pass < 2 && trees.length < maxTrees; pass++) {
        for (let i = 0; i < candidates.length && trees.length < maxTrees; i++) {
          const cx = candidates[i].gx;
          const cy = candidates[i].gy;
          if (!isTreeTileClear(cx, cy)) continue;

          const ix = Math.round(cx);
          const iy = Math.round(cy);
          const idx = iy * GRID_W + ix;
          const h = heights[idx];

          // Preserve open civic plaza & farm meadow vistas
          const dBasin = Math.hypot(cx - basinGx, cy - basinGy);
          if (isPrimeval && dBasin < 4.5) continue;
          if (!isPrimeval && dBasin < lerp(5.5, 11.2, buildStage) && rngForest() < 0.90) continue;

          // Keep a sunlit scenic vista around the agricultural valley heart
          const dFarm = Math.hypot(cx - farmGx, cy - farmGy);
          if (!isPrimeval && buildStage >= 0.25 && dFarm < 9.5 && rngForest() < 0.80) continue;

          // Low-frequency warped FBM grove mask for authentic clustered AoE2 woodland masses!
          const edgeDist = Math.min(ix, GRID_W - 1 - ix, iy, GRID_H - 1 - iy);
          const frameBoost = smoothstep(21, 5, edgeDist) * 0.56;
          const hillBoost = smoothstep(1.10, 1.85, h) * 0.28;
          const riverDist = Math.abs(cx - rawRiverCenterX(cy)) - riverHalfW(cy);
          const riverBendBoost = riverDist > 1.8 && riverDist < 7.5 && Math.abs(cy - basinGy) > 8 ? 0.18 : 0.0;
          const groveNoise = 0.5 + 0.5 * noiseMain.warpedFbm(cx * 0.068 + 41.2, cy * 0.068 + 15.8, 3, 0.62, 0.52);
          const groveScore = clamp(groveNoise + frameBoost + hillBoost + riverBendBoost, 0, 1.35);

          if (pass === 0) {
            // Pass 0: Only dense grove cores & perimeter mountain forests
            const coreThresh = isMars ? 0.62 : (isPrimeval ? 0.44 : 0.50);
            if (groveScore < coreThresh) continue;
          } else {
            // Pass 1: Grove fringes & occasional copse accents (leaving open meadows where groveScore < 0.36)
            const edgeThresh = isMars ? 0.48 : (isPrimeval ? 0.30 : 0.36);
            if (groveScore < edgeThresh) continue;
            if (rngForest() > (isMars ? 0.32 : 0.52)) continue;
          }

          // Tighter overlapping canopy spacing inside groves; breathing room on sunlit edges
          const inDenseCore = groveScore > 0.66 || edgeDist < 12;
          const localMinSpacing = isMars
            ? (inDenseCore ? 2.10 : 2.85)
            : (inDenseCore ? (isPrimeval ? 1.38 : 1.48) : 2.10);

          let tooClose = false;
          for (let t = 0; t < trees.length; t++) {
            if (Math.hypot(cx - trees[t].gx, cy - trees[t].gy) < localMinSpacing) {
              tooClose = true;
              break;
            }
          }
          if (tooClose) continue;

          let spriteKey;
          let kind = 'tree';
          let scale = randRange(rngForest, 0.76, 0.96);
          let floraTint = biome.treeTint || 0xffffff;
          const rPick = rngForest();

          if (floraList.length > 0) {
            // Layer lush groves/thickets inside forest cores, individual oaks/pines/cypresses along edges
            let pool = floraList;
            if (inDenseCore && denseFlora.length > 0 && rPick < (isMars ? 0.58 : 0.52)) {
              pool = denseFlora;
            } else if (!inDenseCore && singleFlora.length > 0 && rPick < 0.78) {
              pool = singleFlora;
            }
            const chosenFk = pickWeightedFlora(pool, rngForest()) || floraList[0];
            spriteKey = chosenFk.key;
            const baseSc = Number(chosenFk.scale || 1.0);
            scale = randRange(rngForest, inDenseCore ? 0.80 : 0.72, inDenseCore ? 1.02 : 0.92) * baseSc;
            const sk = String(spriteKey || '');
            if (sk.indexOf('thicket') >= 0) {
              kind = 'grove';
              floraTint = 0xffffff;
            } else if (sk.indexOf('mars_flora') >= 0) {
              kind = 'flora';
              floraTint = 0xffffff;
            } else if (sk.indexOf('grove') >= 0) {
              kind = 'grove';
            } else if (sk.indexOf('rock') >= 0 || sk.indexOf('bush') >= 0 || sk.indexOf('boulder') >= 0) {
              kind = 'rock';
              if (isMars) floraTint = 0xffffff;
            } else if (chosenFk.source === 'prop') {
              kind = 'flora';
              floraTint = 0xffffff;
            } else {
              kind = isOcean ? 'kelp' : 'tree';
            }
          } else if (isMars) {
            spriteKey = pickArrayKey(rPick < 0.65 ? rockKeys : treeKeys, rngForest, 'hero_mars_flora_1');
            kind = rPick < 0.65 ? 'rock' : 'flora';
            floraTint = 0xffffff;
          } else {
            spriteKey = pickArrayKey(inDenseCore && rPick < 0.45 ? groveKeys : treeKeys, rngForest, isOcean ? 'aoe_o_kelp_1' : 'aoe_tree_oak_1');
            kind = inDenseCore && rPick < 0.45 ? 'grove' : (isOcean ? 'kelp' : 'tree');
          }

          const wp = gridToWorld(cx, cy, h);
          trees.push({
            id: 'flora_' + trees.length,
            kind,
            spriteKey,
            gx: Number(cx.toFixed(2)),
            gy: Number(cy.toFixed(2)),
            elev: Number(h.toFixed(4)),
            wx: wp.x,
            wy: wp.y,
            scale: Number(scale.toFixed(3)),
            tint: floraTint,
            flipX: false,
            groundColor: sampleGroundColor(cx, cy),
          });
        }
      }
    })();

    // -----------------------------------------------------------------------
    // STAGE 10B: RICH AoE2:DE MICRO-CLUTTER, SHORELINE ECOLOGY & SCENIC LANDMARKS
    //            (55-90 curated props at buildStage=1.0, >=48 even at buildStage=0.0!)
    // -----------------------------------------------------------------------
    const clutter = [];
    const ck = biome.clutterKeys || {};
    const lk = biome.landmarkKeys || {};

    const keyClutterCrates = ck.crates || (isOcean ? 'clutter_ocean_crates' : (isMars ? 'clutter_mars_solar' : 'clutter_earth_crates'));
    const keyClutterBoulders = ck.boulders || (isOcean ? 'clutter_ocean_boulders' : (isMars ? 'clutter_mars_boulders' : 'clutter_earth_boulders'));
    const keyClutterReeds = ck.reeds || (isOcean ? 'clutter_ocean_reeds' : (isMars ? 'clutter_mars_boulders' : 'clutter_earth_reeds'));
    const keyClutterMarker = ck.marker || (isOcean ? 'clutter_ocean_lantern' : (isMars ? 'clutter_mars_condenser' : 'clutter_earth_obelisk'));
    const keyClutterRover = ck.rover || 'clutter_mars_rover';
    const keyClutterSolar = ck.solar || 'clutter_mars_solar';
    const keyLandmarkRuins = lk.ruins || (isOcean ? 'prop_ocean_ruins_arch' : (isMars ? 'clutter_mars_condenser' : 'prop_earth_ruins'));
    const keyLandmarkJetty = lk.jetty || (isOcean ? 'prop_ocean_jetty' : 'prop_earth_jetty');
    const keyLandmarkCypress = lk.cypress || ck.cypress || 'prop_earth_cypress';
    const keyLandmarkVent = lk.vent || 'prop_ocean_hydro_vent';

    function canPlaceClutterAt(gx, gy, mode, minDist) {
      const ix = Math.round(gx);
      const iy = Math.round(gy);
      if (ix < 4 || ix >= GRID_W - 4 || iy < 4 || iy >= GRID_H - 4) return false;
      const idx = iy * GRID_W + ix;
      const h = heights[idx];
      const o = occ[idx];

      if (o === OCC_BUILDING) return false;
      if (mode === 'jetty') {
        if (h < -0.14 || h > 0.30) return false;
        if (o === OCC_BRIDGE) return false;
      } else if (mode === 'shore') {
        if (h < 0.02 || h > 0.42) return false;
        if (o === OCC_BRIDGE || o === OCC_FARM) return false;
      } else {
        if (o === OCC_WATER || o === OCC_FARM) return false;
        if (h < 0.24) return false;
        if (slopes[idx] > 0.38) return false;
        if (mode !== 'bridge_plaza' && o === OCC_BRIDGE) return false;
      }

      // Strictly zero overlap with building footprints
      const bPad = mode === 'street' ? 0.55 : 0.90;
      for (let i = 0; i < buildings.length; i++) {
        const b = buildings[i];
        if (
          gx >= b.minGx - bPad &&
          gx <= b.maxGx + bPad &&
          gy >= b.minGy - bPad &&
          gy <= b.maxGy + bPad
        ) {
          return false;
        }
      }

      // Keep diamond farm plot interiors clear
      for (let i = 0; i < farmPlots.length; i++) {
        const fp = farmPlots[i];
        if (gx >= fp.minGx - 0.3 && gx <= fp.maxGx + 0.3 && gy >= fp.minGy - 0.3 && gy <= fp.maxGy + 0.3) {
          return false;
        }
      }

      // Keep Hero Plaza Centerpiece core clear
      if (plazaCenterReserve && Math.hypot(gx - plazaCenterReserve.gx, gy - plazaCenterReserve.gy) < 1.70) {
        return false;
      }

      // Keep bridge central river deck clear
      if (bridgeInfo && Math.abs(gy - bridgeInfo.gy) <= 1.4 && gx >= bridgeInfo.westBank && gx <= bridgeInfo.eastBank) {
        return false;
      }

      // Minimum clutter-to-clutter spacing
      const sep = minDist || 1.85;
      for (let i = 0; i < clutter.length; i++) {
        if (Math.hypot(gx - clutter[i].gx, gy - clutter[i].gy) < sep) {
          return false;
        }
      }
      return true;
    }

    function addClutterItem(gx, gy, spec) {
      const ix = clamp(Math.round(gx), 0, GRID_W - 1);
      const iy = clamp(Math.round(gy), 0, GRID_H - 1);
      const rawH = heights[iy * GRID_W + ix];
      const elev = spec.mode === 'jetty' ? Math.max(WATER_LEVEL + 0.04, rawH) : Math.max(WATER_LEVEL + 0.02, rawH);
      const wp = gridToWorld(gx, gy, elev);
      const item = {
        id: 'clutter_' + clutter.length,
        kind: spec.kind || 'prop',
        spriteKey: spec.key,
        key: spec.key,
        propKey: spec.key,
        gx: Number(gx.toFixed(2)),
        gy: Number(gy.toFixed(2)),
        elev: Number(elev.toFixed(4)),
        wx: wp.x,
        wy: wp.y,
        scale: Number((spec.scale || 0.85).toFixed(3)),
        tint: 0xffffff,
        flipX: false,
        shadowStyle: spec.shadowStyle || 'soft_small',
        zBias: spec.zBias !== undefined ? spec.zBias : 12,
        groundColor: sampleGroundColor(gx, gy),
      };
      clutter.push(item);
      return item;
    }

    function tryPlaceClutterNear(baseGx, baseGy, spec, searchR) {
      const maxR = searchR !== undefined ? searchR : 3;
      for (let r = 0; r <= maxR; r++) {
        for (let dy = -r; dy <= r; dy++) {
          for (let dx = -r; dx <= r; dx++) {
            if (r > 0 && Math.abs(dx) !== r && Math.abs(dy) !== r) continue;
            const gx = baseGx + dx;
            const gy = baseGy + dy;
            if (canPlaceClutterAt(gx, gy, spec.mode || 'land', spec.minDist || 1.85)) {
              return addClutterItem(gx, gy, spec);
            }
          }
        }
      }
      return null;
    }

    (function populateMicroClutter() {
      // 1. SCENIC VISTA LANDMARKS (Natural vents always; built ruins/cypress garden walls/Mars probes only when buildStage >= 0.35!)
      if (!isMars && buildStage >= 0.35) {
        // Two scenic hillside classical ruins arches (Earth) / Atlantis arches (Ocean)
        tryPlaceClutterNear(
          acroGx - 9.5,
          acroGy + 11.0,
          { key: keyLandmarkRuins, kind: 'ruins', scale: 0.90, shadowStyle: 'tall', minDist: 3.0 },
          5
        );
        tryPlaceClutterNear(
          quarryGx - 4.5,
          quarryGy + 15.5,
          { key: keyLandmarkRuins, kind: 'ruins', scale: 0.88, shadowStyle: 'tall', minDist: 3.0 },
          6
        );
      }

      if (!isOcean && !isMars) {
        // Earth Mediterranean ornamental cypresses + garden wall flanking Acropolis ramp (only once civilization grows!)
        if (buildStage >= 0.35) {
          const cypressSpots = [
            { gx: rampBotGx - 2.2, gy: rampBotGy + 1.8 },
            { gx: rampBotGx + 2.2, gy: rampBotGy - 1.8 },
            { gx: (rampTopGx + rampBotGx) * 0.5 - 2.8, gy: (rampTopGy + rampBotGy) * 0.5 + 2.2 },
            { gx: (rampTopGx + rampBotGx) * 0.5 + 2.8, gy: (rampTopGy + rampBotGy) * 0.5 - 2.2 },
            { gx: acroGx - 5.5, gy: acroGy - 4.5 },
            { gx: acroGx + 5.8, gy: acroGy - 4.2 },
          ];
          for (let i = 0; i < cypressSpots.length; i++) {
            tryPlaceClutterNear(
              cypressSpots[i].gx,
              cypressSpots[i].gy,
              { key: keyLandmarkCypress, kind: 'cypress', scale: randRange(rngClutter, 0.84, 0.96), shadowStyle: 'tall', minDist: 2.2 },
              3
            );
          }
        }
      } else if (isOcean) {
        // Natural Ocean hydrothermal vents along rocky trenches & cliffs (ALWAYS present)
        const ventSpots = [
          { gx: wfLipGx - 4.5, gy: wfLipGy + 4.0 },
          { gx: quarryGx - 5.0, gy: quarryGy - 7.0 },
          { gx: acroGx + 8.5, gy: acroGy + 3.0 },
          { gx: indGx - 7.5, gy: indGy - 4.0 },
          { gx: farmGx + 11.0, gy: farmGy + 10.5 },
        ];
        for (let i = 0; i < ventSpots.length; i++) {
          tryPlaceClutterNear(
            ventSpots[i].gx,
            ventSpots[i].gy,
            { key: keyLandmarkVent, kind: 'vent', scale: randRange(rngClutter, 0.84, 0.96), shadowStyle: 'rock', minDist: 2.6 },
            4
          );
        }
      } else if (buildStage >= 0.35) {
        // Mars expedition survey probes & canyon beacons (when colony establishes)
        const marsRelics = [
          { gx: acroGx - 9.0, gy: acroGy + 10.5, key: keyClutterMarker, kind: 'marker' },
          { gx: quarryGx - 4.5, gy: quarryGy + 14.5, key: keyClutterRover, kind: 'rover' },
          { gx: indGx - 7.0, gy: indGy - 5.0, key: keyClutterSolar, kind: 'solar' },
          { gx: farmGx - 11.5, gy: farmGy + 9.0, key: keyClutterRover, kind: 'rover' },
          { gx: wfLipGx - 5.5, gy: wfLipGy + 5.0, key: keyClutterMarker, kind: 'marker' },
        ];
        for (let i = 0; i < marsRelics.length; i++) {
          tryPlaceClutterNear(
            marsRelics[i].gx,
            marsRelics[i].gy,
            { key: marsRelics[i].key, kind: marsRelics[i].kind, scale: randRange(rngClutter, 0.82, 0.92), shadowStyle: 'soft_small', minDist: 2.6 },
            4
          );
        }
      }

      // 2. LUSH SHORELINE ECOLOGY: Reeds & Riverbank Boulders hugging BOTH banks + Waterfall Plunge Pool (ALWAYS!)
      const wfRimSpots = [
        { gx: poolGx - 3.6, gy: poolGy + 0.8, isBoulder: true },
        { gx: poolGx + 3.4, gy: poolGy + 1.2, isBoulder: true },
        { gx: poolGx - 2.8, gy: poolGy + 3.2, isBoulder: false },
        { gx: poolGx + 3.0, gy: poolGy + 3.4, isBoulder: false },
      ];
      for (let i = 0; i < wfRimSpots.length; i++) {
        const rs = wfRimSpots[i];
        tryPlaceClutterNear(
          rs.gx,
          rs.gy,
          {
            key: rs.isBoulder ? keyClutterBoulders : keyClutterReeds,
            kind: rs.isBoulder ? 'boulders' : 'reeds',
            mode: 'shore',
            scale: randRange(rngClutter, 0.82, 0.96),
            shadowStyle: rs.isBoulder ? 'rock' : 'soft_small',
            minDist: 1.9,
          },
          3
        );
      }

      // Walk both west & east riverbanks from gy=9 to gy=86 to place 22-26 reeds & bank boulders
      let shorePlaced = 0;
      const shoreTarget = 24;
      for (let gy = 9; gy <= GRID_H - 9 && shorePlaced < shoreTarget; gy += 3) {
        const rCx = rawRiverCenterX(gy);
        const rHw = riverHalfW(gy);
        for (let side = -1; side <= 1; side += 2) {
          if (shorePlaced >= shoreTarget) break;
          // Scan outward from water edge to exact damp shoreline band (h in [0.04, 0.36])
          let bankGx = Math.round(rCx + side * (rHw + 0.6));
          for (let step = 0; step < 5; step++) {
            const testX = clamp(bankGx + side * step, 5, GRID_W - 6);
            const hTest = heights[gy * GRID_W + testX];
            if (hTest >= 0.04 && hTest <= 0.38) {
              bankGx = testX;
              break;
            }
          }
          const useBoulders = isMars || rngClutter() < 0.36;
          const placed = tryPlaceClutterNear(
            bankGx,
            gy + randRange(rngClutter, -0.6, 0.6),
            {
              key: useBoulders ? keyClutterBoulders : keyClutterReeds,
              kind: useBoulders ? 'boulders' : 'reeds',
              mode: 'shore',
              scale: randRange(rngClutter, 0.78, 0.96),
              shadowStyle: useBoulders ? 'rock' : 'soft_small',
              minDist: 2.3,
            },
            2
          );
          if (placed) shorePlaced++;
        }
      }

      // 3. HILLSIDE, CLIFF-FOOT & MEADOW BOULDERS (ALWAYS PRESENT!)
      let boulderPlaced = 0;
      const boulderTarget = isMars ? 22 : 18;
      for (let attempt = 0; attempt < 180 && boulderPlaced < boulderTarget; attempt++) {
        const gx = randRange(rngClutter, 8, GRID_W - 9);
        const gy = randRange(rngClutter, 8, GRID_H - 9);
        const idx = Math.round(gy) * GRID_W + Math.round(gx);
        const h = heights[idx];
        const sl = slopes[idx];
        // Prefer scenic cliff feet, rocky shelves, quarry slopes & meadow outcrops
        const isScenicRock = (sl > 0.14 && sl < 0.36) || h > 1.30 || rngClutter() < 0.28;
        if (!isScenicRock) continue;
        if (Math.hypot(gx - basinGx, gy - basinGy) < 8.5) continue;
        if (canPlaceClutterAt(gx, gy, 'land', 3.4)) {
          addClutterItem(gx, gy, {
            key: keyClutterBoulders,
            kind: 'boulders',
            scale: randRange(rngClutter, 0.76, 0.96),
            shadowStyle: 'rock',
          });
          boulderPlaced++;
        }
      }

      // 4. RIVERSIDE FISHING JETTY / ATLANTIS SEA DOCK (buildStage >= 0.45, Earth & Ocean)
      if (buildStage >= 0.45 && !isMars) {
        const jettyLatitudes = [
          harborGy + 4,
          bHarborMain ? Math.round(bHarborMain.gy - 4) : harborGy - 4,
        ];
        let jettiesPlaced = 0;
        for (let j = 0; j < jettyLatitudes.length && jettiesPlaced < 2; j++) {
          const jGy = clamp(jettyLatitudes[j], 16, GRID_H - 14);
          if (bridgeInfo && Math.abs(jGy - bridgeInfo.gy) < 5) continue;
          // Walk west from river center to exact water's edge
          let edgeGx = Math.round(rawRiverCenterX(jGy));
          while (edgeGx > 44 && heights[jGy * GRID_W + edgeGx] < -0.06) edgeGx--;
          const placed = tryPlaceClutterNear(
            edgeGx,
            jGy,
            {
              key: keyLandmarkJetty,
              kind: 'jetty',
              mode: 'jetty',
              scale: 0.92,
              shadowStyle: 'soft_small',
              zBias: 10,
              minDist: 3.5,
            },
            2
          );
          if (placed) jettiesPlaced++;
        }
      }

      // 5. PLAZA, MARKET, FARM, GATE & BRIDGE STREET LIFE (buildStage >= 0.40)
      if (buildStage >= 0.40) {
        // (a) Market, Harbor, Farm, Industry & Bridge Crates / Martian Solar & Rovers
        const crateAnchors = [];
        if (bMarket) {
          crateAnchors.push({ gx: bMarket.minGx - 1.2, gy: bMarket.gy + 0.8, alt: false });
          crateAnchors.push({ gx: bMarket.gx + 0.5, gy: bMarket.maxGy + 1.2, alt: true });
          crateAnchors.push({ gx: bMarket.maxGx + 1.2, gy: bMarket.gy - 0.6, alt: false });
        }
        if (bHarborMain) {
          crateAnchors.push({ gx: bHarborMain.minGx - 1.2, gy: bHarborMain.gy + 0.4, alt: false });
          crateAnchors.push({ gx: bHarborMain.gx - 0.4, gy: bHarborMain.maxGy + 1.2, alt: true });
        }
        if (bFarmMain) {
          crateAnchors.push({ gx: bFarmMain.maxGx + 1.1, gy: bFarmMain.gy + 0.5, alt: false });
          crateAnchors.push({ gx: bFarmMain.gx - 0.5, gy: bFarmMain.maxGy + 1.1, alt: true });
        }
        if (bFarmGranary) {
          crateAnchors.push({ gx: bFarmGranary.minGx - 1.1, gy: bFarmGranary.gy + 0.8, alt: false });
        }
        if (bIndMain) {
          crateAnchors.push({ gx: bIndMain.maxGx + 1.2, gy: bIndMain.gy + 0.6, alt: true });
          crateAnchors.push({ gx: bIndMain.gx + 0.4, gy: bIndMain.maxGy + 1.2, alt: false });
        }
        if (bQuarryMain) {
          crateAnchors.push({ gx: bQuarryMain.minGx - 1.2, gy: bQuarryMain.gy + 0.6, alt: true });
        }
        if (bridgeInfo) {
          crateAnchors.push({ gx: bridgeInfo.westBank - 2.2, gy: bridgeInfo.gy + 2.4, alt: false });
          crateAnchors.push({ gx: bridgeInfo.eastBank + 2.2, gy: bridgeInfo.gy - 2.4, alt: true });
        }

        for (let i = 0; i < crateAnchors.length && clutter.length < 88; i++) {
          const ca = crateAnchors[i];
          const itemKey = isMars ? (ca.alt ? keyClutterRover : keyClutterSolar) : keyClutterCrates;
          const itemKind = isMars ? (ca.alt ? 'rover' : 'solar') : 'crates';
          tryPlaceClutterNear(
            ca.gx,
            ca.gy,
            {
              key: itemKey,
              kind: itemKind,
              mode: 'street',
              scale: randRange(rngClutter, 0.78, 0.90),
              shadowStyle: 'soft_small',
              minDist: 1.75,
            },
            2
          );
        }

        // (b) Tasteful flanking Obelisks / Abyssal Lanterns / Martian Condensers
        // Framing Acropolis Ramp entrance & Bridge approach (keeping central Fountain square airy and unobstructed!)
        const markerSpots = [];
        markerSpots.push({ gx: rampBotGx - 2.0, gy: rampBotGy + 2.0 });
        markerSpots.push({ gx: rampBotGx + 2.0, gy: rampBotGy - 2.0 });
        if (bridgeInfo) {
          markerSpots.push({ gx: bridgeInfo.westBank - 2.2, gy: bridgeInfo.gy - 2.2, mode: 'bridge_plaza' });
          markerSpots.push({ gx: bridgeInfo.westBank - 2.2, gy: bridgeInfo.gy + 2.2, mode: 'bridge_plaza' });
        }
        // Mars bonus: solar & atmospheric condenser relay pipeline along the Acropolis hillside (in place of aqueduct)
        if (isMars && marsConduitAnchor) {
          markerSpots.push({ gx: marsConduitAnchor.gx, gy: marsConduitAnchor.gy, key: keyClutterSolar, kind: 'solar' });
          markerSpots.push({ gx: marsConduitAnchor.gx + 2.6, gy: marsConduitAnchor.gy + 1.2, key: keyClutterMarker, kind: 'marker' });
          markerSpots.push({ gx: marsConduitAnchor.gx + 5.2, gy: marsConduitAnchor.gy + 2.4, key: keyClutterSolar, kind: 'solar' });
        }

        for (let i = 0; i < markerSpots.length && clutter.length < 90; i++) {
          const ms = markerSpots[i];
          tryPlaceClutterNear(
            ms.gx,
            ms.gy,
            {
              key: ms.key || keyClutterMarker,
              kind: ms.kind || 'marker',
              mode: ms.mode || 'street',
              scale: randRange(rngClutter, 0.78, 0.88),
              shadowStyle: 'tall',
              minDist: 2.4,
            },
            2
          );
        }
      }
    })();

    // -----------------------------------------------------------------------
    // STAGE 11: ACTORS (18-26 CITIZENS, CARAVANS, WILDLIFE) & 4 NAVIGABLE SHIPS
    // -----------------------------------------------------------------------
    const actors = [];
    const ships = [];

    const actorKeys = spriteMap.actors || (isOcean ? OCEAN_SPRITE_MAP.actors : LAND_SPRITE_MAP.actors);
    const wildlifeKeys = spriteMap.wildlife || (isOcean ? OCEAN_SPRITE_MAP.wildlife : LAND_SPRITE_MAP.wildlife);
    const caravanKey = spriteMap.caravan || (isOcean ? OCEAN_SPRITE_MAP.caravan : LAND_SPRITE_MAP.caravan);
    const shipKeys = spriteMap.ships || (isOcean ? OCEAN_SPRITE_MAP.ships : LAND_SPRITE_MAP.ships);

    // Citizens patrolling A* roads, central plaza square, bridge & farm lanes
    const targetCitizens = buildStage < 0.10 ? 3 : Math.round(lerp(12, 24, buildStage));
    for (let i = 0; i < targetCitizens; i++) {
      let ax, ay, pathPts;
      if (roads.length > 0 && i < Math.min(targetCitizens - 4, roads.length * 3)) {
        const rd = roads[i % roads.length];
        const idxPt = Math.floor(rngLife() * rd.points.length);
        const p0 = rd.points[idxPt];
        ax = p0.gx;
        ay = p0.gy;
        pathPts = rd.points.filter((_, k) => k % 3 === 0 || k === rd.points.length - 1);
      } else if (buildStage >= 0.30 && i % 3 === 0 && farmPlots.length > 0) {
        // Farm hands strolling beside the diamond farm plots
        const fp = farmPlots[i % farmPlots.length];
        const spot = findNearestWalkableTile(fp.maxGx + 1, fp.gy);
        const spot2 = findNearestWalkableTile(fp.minGx - 1, fp.gy);
        ax = spot.gx;
        ay = spot.gy;
        const w1 = gridToWorld(ax, ay, heights[ay * GRID_W + ax]);
        const w2 = gridToWorld(spot2.gx, spot2.gy, heights[spot2.gy * GRID_W + spot2.gx]);
        pathPts = [
          { gx: ax, gy: ay, wx: w1.x, wy: w1.y },
          { gx: spot2.gx, gy: spot2.gy, wx: w2.x, wy: w2.y },
        ];
      } else {
        const centerX = plazaCenterReserve ? plazaCenterReserve.gx : basinGx;
        const centerY = plazaCenterReserve ? plazaCenterReserve.gy : basinGy;
        const ang = rngLife() * Math.PI * 2;
        const rad = randRange(rngLife, 2.0, 5.5);
        const spot = findNearestWalkableTile(centerX + Math.cos(ang) * rad, centerY + Math.sin(ang) * rad);
        ax = spot.gx;
        ay = spot.gy;
        const spot2 = findNearestWalkableTile(centerX - Math.cos(ang) * rad * 0.75, centerY - Math.sin(ang) * rad * 0.75);
        const w1 = gridToWorld(ax, ay, heights[ay * GRID_W + ax]);
        const w2 = gridToWorld(spot2.gx, spot2.gy, heights[spot2.gy * GRID_W + spot2.gx]);
        pathPts = [
          { gx: ax, gy: ay, wx: w1.x, wy: w1.y },
          { gx: spot2.gx, gy: spot2.gy, wx: w2.x, wy: w2.y },
        ];
      }

      const hA = heights[clamp(Math.round(ay), 0, GRID_H - 1) * GRID_W + clamp(Math.round(ax), 0, GRID_W - 1)];
      if (hA <= WATER_LEVEL + 0.15) continue;
      const wp = gridToWorld(ax, ay, hA);
      actors.push({
        id: 'actor_cit_' + actors.length,
        kind: 'citizen',
        spriteKey: pickArrayKey(actorKeys, rngLife, isOcean ? 'hd_cit_octigoran' : 'hd_cit_human'),
        gx: Number(ax.toFixed(2)),
        gy: Number(ay.toFixed(2)),
        elev: Number(hA.toFixed(4)),
        wx: wp.x,
        wy: wp.y,
        scale: Number(randRange(rngLife, 0.44, 0.52).toFixed(3)), // Crisp ~12px miniature AoE2 scale
        speed: Number(randRange(rngLife, 0.036, 0.068).toFixed(4)),
        phase: Number(rngLife().toFixed(4)),
        path: pathPts,
        groundColor: sampleGroundColor(ax, ay),
      });
    }

    // Trade Caravans along primary A* roads (buildStage >= 0.45)
    if (buildStage >= 0.45 && roads.length > 0) {
      const caravanCount = buildStage >= 0.80 ? 2 : 1;
      for (let c = 0; c < caravanCount; c++) {
        const rd = roads[c % roads.length];
        if (!rd || rd.points.length < 4) continue;
        const pMid = rd.points[Math.floor(rd.points.length * (0.35 + c * 0.3))];
        actors.push({
          id: 'actor_caravan_' + c,
          kind: 'caravan',
          spriteKey: caravanKey,
          gx: pMid.gx,
          gy: pMid.gy,
          elev: Number(pMid.elev.toFixed(4)),
          wx: pMid.wx,
          wy: pMid.wy,
          scale: 0.62,
          speed: 0.028,
          phase: Number(rngLife().toFixed(4)),
          path: rd.points.filter((_, k) => k % 2 === 0 || k === rd.points.length - 1),
          groundColor: sampleGroundColor(pMid.gx, pMid.gy),
        });
      }
    }

    // Wildlife (meadow deer/sheep flanking farm valley for Earth/Mars; swimming fish/jelly/ray for Ocean)
    const wildTarget = isMars ? 3 : 8;
    for (let w = 0; w < wildTarget; w++) {
      let wxG, wyG, hW;
      if (isOcean) {
        const gyW = clamp(Math.round(randRange(rngLife, 18, 80)), 10, GRID_H - 10);
        const gxW = clamp(Math.round(rawRiverCenterX(gyW) + randRange(rngLife, -12, 10)), 8, GRID_W - 8);
        wxG = gxW;
        wyG = gyW;
        hW = Math.max(WATER_LEVEL + 0.15, heights[wyG * GRID_W + wxG] + 0.18);
      } else {
        const candX = clamp(Math.round(farmGx + randRange(rngLife, -14, 13)), 8, GRID_W - 8);
        const candY = clamp(Math.round(farmGy + randRange(rngLife, -13, 14)), 8, GRID_H - 8);
        const spot = findNearestWalkableTile(candX, candY);
        wxG = spot.gx;
        wyG = spot.gy;
        hW = heights[wyG * GRID_W + wxG];
        if (hW < 0.28 || occ[wyG * GRID_W + wxG] === OCC_BUILDING) continue;
      }

      const wp = gridToWorld(wxG, wyG, hW);
      actors.push({
        id: 'actor_wild_' + w,
        kind: 'wildlife',
        spriteKey: pickArrayKey(wildlifeKeys, rngLife, isOcean ? 'hd_prop_reef_fish' : 'hd_prop_sheep'),
        gx: wxG,
        gy: wyG,
        elev: Number(hW.toFixed(4)),
        wx: wp.x,
        wy: wp.y,
        scale: isOcean ? 0.56 : 0.48,
        speed: isOcean ? 0.032 : 0.018,
        phase: Number(rngLife().toFixed(4)),
        path: [{ gx: wxG, gy: wyG, wx: wp.x, wy: wp.y }],
        groundColor: sampleGroundColor(wxG, wyG),
      });
    }

    // 4 Navigable River Ships / Submersibles (strictly deep water, clear of bridge & waterfall)
    if (buildStage >= 0.38) {
      const bGy = bridgeInfo ? bridgeInfo.gy : Math.round(basinGy);
      const upperMid = clamp(Math.round((poolGy + 6 + bGy - 4) * 0.5), Math.round(poolGy + 5), bGy - 4);
      const midLower = clamp(Math.round((bGy + 4 + harborGy - 1) * 0.5), bGy + 4, harborGy - 2);
      const shipSpecs = [
        // 0: moored/cruising right off SE Harbor Quay
        { gy: clamp(harborGy + 1, bGy + 5, GRID_H - 14), upper: false, sc: 0.78, spd: 0.016 },
        // 1: cruising lower S-curve river bend
        { gy: clamp(harborGy + 12, bGy + 14, GRID_H - 8), upper: false, sc: 0.72, spd: 0.032 },
        // 2: cruising upper river north of bridge, south of waterfall plunge pool
        { gy: upperMid, upper: true, sc: 0.70, spd: 0.028 },
        // 3: cruising mid-river between Hero Bridge and SE Harbor
        { gy: midLower, upper: false, sc: 0.72, spd: 0.026 },
      ];
      const shipLimit = buildStage >= 0.65 ? 4 : 2;

      for (let s = 0; s < shipSpecs.length && ships.length < shipLimit; s++) {
        const spSpec = shipSpecs[s];
        const sGy = spSpec.gy;
        const sGx = rawRiverCenterX(sGy);
        const ix = clamp(Math.round(sGx), 4, GRID_W - 5);
        const iy = clamp(Math.round(sGy), 4, GRID_H - 5);
        if (heights[iy * GRID_W + ix] > -0.22) continue;
        if (Math.abs(iy - bGy) < 3) continue;

        const routePts = [];
        const yStart = spSpec.upper ? Math.max(Math.round(poolGy + 5), sGy - 5) : Math.max(bGy + 4, sGy - 6);
        const yEnd = spSpec.upper ? Math.min(bGy - 4, sGy + 5) : Math.min(GRID_H - 7, sGy + 6);
        for (let py = yStart; py <= yEnd; py += 2) {
          const px = rawRiverCenterX(py);
          const wp = gridToWorld(px, py, WATER_LEVEL);
          routePts.push({ gx: Number(px.toFixed(2)), gy: py, wx: wp.x, wy: wp.y });
        }

        const wp = gridToWorld(sGx, sGy, WATER_LEVEL);
        ships.push({
          id: 'ship_' + ships.length,
          kind: isOcean ? 'submersible' : 'vessel',
          spriteKey: shipKeys[s % shipKeys.length],
          gx: Number(sGx.toFixed(2)),
          gy: sGy,
          elev: WATER_LEVEL,
          wx: wp.x,
          wy: wp.y,
          scale: spSpec.sc,
          speed: spSpec.spd,
          phase: Number(rngLife().toFixed(4)),
          path: routePts,
          groundColor: sampleGroundColor(sGx, sGy),
        });
      }
    }

    // -----------------------------------------------------------------------
    // STAGE 12: CURATED DYNAMIC CAMERA FOCUS PRESETS
    //           (overview 1.16 full-bleed, panorama 0.88, plaza 1.95, macro 2.50, acropolis 1.48)
    // -----------------------------------------------------------------------
    const basinWorld = gridToWorld(basinGx, basinGy, basinElev);
    const acroWorld = gridToWorld(acroGx, acroGy, acroElev);
    const farmWorld = gridToWorld(farmGx, farmGy, 0.65);
    const bridgeWorld = bridgeInfo
      ? gridToWorld(bridgeInfo.centerGx, bridgeInfo.gy, bridgeInfo.abutmentH)
      : gridToWorld(rawRiverCenterX(basinGy), basinGy, WATER_LEVEL);

    // Panorama (0.88x): full tabletop diorama overview of entire sculpted island
    const panoX = basinWorld.x * 0.50 + bridgeWorld.x * 0.24 + acroWorld.x * 0.16 + farmWorld.x * 0.10;
    const panoY = basinWorld.y * 0.48 + bridgeWorld.y * 0.18 + acroWorld.y * 0.26 + farmWorld.y * 0.08;

    // Default Overview (1.16x): full-bleed framing showing complete Acropolis dome + city + wheat farms + bridge + waterfall
    // Clamped strictly inside the isometric diamond safe-envelope so 1280x720 has ZERO black void corners!
    const overviewX = clamp(
      basinWorld.x * 0.50 + bridgeWorld.x * 0.24 + acroWorld.x * 0.16 + farmWorld.x * 0.10,
      -6.0,
      6.0
    );
    const overviewY = clamp(
      basinWorld.y * 0.50 + bridgeWorld.y * 0.18 + acroWorld.y * 0.24 + farmWorld.y * 0.08,
      -42.0,
      -34.0
    );

    // Plaza (1.95x): centered directly on the Hero Plaza Fountain/Shrine/Relay + Town Hall + Market
    let plazaTargetX = basinWorld.x;
    let plazaTargetY = basinWorld.y;
    if (heroPlazaProp) {
      const thX = bTownHall ? bTownHall.wx : heroPlazaProp.wx;
      const thY = bTownHall ? bTownHall.wy : heroPlazaProp.wy;
      const mkX = bMarket ? bMarket.wx : heroPlazaProp.wx;
      const mkY = bMarket ? bMarket.wy : heroPlazaProp.wy;
      plazaTargetX = heroPlazaProp.wx * 0.52 + thX * 0.24 + mkX * 0.24;
      plazaTargetY = heroPlazaProp.wy * 0.52 + thY * 0.24 + mkY * 0.24;
    } else if (bTownHall && bMarket) {
      plazaTargetX = (bTownHall.wx + bMarket.wx) * 0.5;
      plazaTargetY = (bTownHall.wy + bMarket.wy) * 0.5;
    } else if (bTownHall) {
      plazaTargetX = bTownHall.wx;
      plazaTargetY = bTownHall.wy;
    }

    // Macro (2.50x): dense Market / Plaza / Curtain Wall Gate / Hero Bridge / Riverfront seam
    let macroX, macroY;
    if (buildStage >= 0.35 && bMarket && heroBridgeProp) {
      if (bCityGate) {
        macroX = bCityGate.wx * 0.48 + heroBridgeProp.wx * 0.34 + bMarket.wx * 0.18;
        macroY = bCityGate.wy * 0.48 + heroBridgeProp.wy * 0.34 + bMarket.wy * 0.18;
      } else {
        macroX = bMarket.wx * 0.56 + heroBridgeProp.wx * 0.44;
        macroY = bMarket.wy * 0.56 + heroBridgeProp.wy * 0.44;
      }
    } else if (heroPlazaProp) {
      macroX = heroPlazaProp.wx;
      macroY = heroPlazaProp.wy;
    } else if (bTownHall) {
      macroX = bTownHall.wx;
      macroY = bTownHall.wy;
    } else {
      macroX = basinWorld.x;
      macroY = basinWorld.y;
    }

    // Acropolis (1.48x): framing Acropolis Citadel + Hero Painted Waterfall Cliff & Plunge Pool together
    const acroAnchorX = bAcroMain ? bAcroMain.wx : acroWorld.x;
    const acroAnchorY = bAcroMain ? bAcroMain.wy : acroWorld.y;
    const acroCamX = acroAnchorX * 0.48 + wfPropWorld.x * 0.52;
    const acroCamY = acroAnchorY * 0.50 + (wfPropWorld.y - 12) * 0.50;

    const cameraFocus = {
      overview: {
        x: Number(overviewX.toFixed(1)),
        y: Number(overviewY.toFixed(1)),
        wx: Number(overviewX.toFixed(1)),
        wy: Number(overviewY.toFixed(1)),
        zoom: 1.16,
      },
      panorama: {
        x: Number(panoX.toFixed(1)),
        y: Number(panoY.toFixed(1)),
        wx: Number(panoX.toFixed(1)),
        wy: Number(panoY.toFixed(1)),
        zoom: 0.88,
      },
      plaza: {
        x: Number(plazaTargetX.toFixed(1)),
        y: Number(plazaTargetY.toFixed(1)),
        wx: Number(plazaTargetX.toFixed(1)),
        wy: Number(plazaTargetY.toFixed(1)),
        zoom: 1.95,
      },
      macro: {
        x: Number(macroX.toFixed(1)),
        y: Number(macroY.toFixed(1)),
        wx: Number(macroX.toFixed(1)),
        wy: Number(macroY.toFixed(1)),
        zoom: 2.5,
      },
      acropolis: {
        x: Number(acroCamX.toFixed(1)),
        y: Number(acroCamY.toFixed(1)),
        wx: Number(acroCamX.toFixed(1)),
        wy: Number(acroCamY.toFixed(1)),
        zoom: 1.48,
      },
    };

    // Summary metadata
    let minH = Infinity;
    let maxH = -Infinity;
    let waterTiles = 0;
    let roadTiles = 0;
    let farmTiles = 0;
    for (let i = 0; i < N; i++) {
      if (heights[i] < minH) minH = heights[i];
      if (heights[i] > maxH) maxH = heights[i];
      if (heights[i] <= WATER_LEVEL) waterTiles++;
      if (occ[i] === OCC_ROAD) roadTiles++;
      if (occ[i] === OCC_FARM) farmTiles++;
    }

    return {
      seed,
      biomeId,
      biome,
      buildStage,
      stage: buildStage,
      era,
      gridW: GRID_W,
      gridH: GRID_H,
      tileW: TILE_W,
      tileH: TILE_H,
      elevScale: ELEV_SCALE,
      waterLevel: WATER_LEVEL,
      originX: 0,
      originY: -GRID_H * TILE_HALF_H,
      gridToWorld,
      gridToIso: gridToWorld,
      heights,
      slopes,
      splatA,
      splatB,
      macroVar,
      occ,
      buildings,
      heroProps,
      farmPlots,
      clutter,
      trees,
      actors,
      ships,
      waterfalls,
      roads,
      districts: {
        acropolis: { gx: Number(acroGx.toFixed(2)), gy: Number(acroGy.toFixed(2)), elev: Number(acroElev.toFixed(3)) },
        basin: { gx: Number(basinGx.toFixed(2)), gy: Number(basinGy.toFixed(2)), elev: Number(basinElev.toFixed(3)) },
        plazaCenter: plazaCenterReserve
          ? { gx: plazaCenterReserve.gx, gy: plazaCenterReserve.gy, elev: plazaCenterReserve.elev }
          : null,
        waterfall: { gx: wfLipGx, gy: wfLipGy, dropH: waterfalls[0].dropH },
        quarry: { gx: quarryGx, gy: quarryGy },
        farms: { gx: Number(farmGx.toFixed(2)), gy: Number(farmGy.toFixed(2)) },
        industry: { gx: Number(indGx.toFixed(2)), gy: Number(indGy.toFixed(2)) },
        harbor: { gx: harborBankGx, gy: harborGy },
        bridge: bridgeInfo
          ? {
              gx: Number(bridgeInfo.centerGx.toFixed(2)),
              gy: bridgeInfo.gy,
              westBank: bridgeInfo.westBank,
              eastBank: bridgeInfo.eastBank,
              span: bridgeInfo.span,
            }
          : null,
      },
      cameraFocus,
      stats: {
        minElev: Number(minH.toFixed(3)),
        maxElev: Number(maxH.toFixed(3)),
        waterTiles,
        roadTiles,
        farmTiles,
        buildingCount: buildings.length,
        heroPropCount: heroProps.length,
        farmPlotCount: farmPlots.length,
        clutterCount: clutter.length,
        treeCount: trees.length,
        actorCount: actors.length,
        shipCount: ships.length,
        waterfallCount: waterfalls.length,
        roadSpokes: roads.length,
      },
    };
  }

  // =========================================================================
  // 6. RUNTIME DYNAMIC EDITING: dynamicBuildAt & dynamicDemolishAt
  // =========================================================================
  const DYNAMIC_ROLE_ALIASES = {
    house2: ['house2', 'house', 'e2_house'],
    house: ['house2', 'house', 'e2_house'],
    house1: ['house1', 'hut', 'e1_hut'],
    hut: ['house1', 'hut', 'e1_hut'],
    hall: ['hall', 'longhouse', 'e1_hall'],
    longhouse: ['hall', 'longhouse', 'e1_hall'],
    villa: ['villa', 'townHall', 'town_hall'],
    townHall: ['villa', 'townHall', 'town_hall'],
    insula: ['insula', 'e3_insula'],
    market: ['market', 'e2_market'],
    windmill: ['windmill', 'turbine', 'e2_windmill'],
    turbine: ['windmill', 'turbine', 'e2_windmill'],
    temple: ['temple', 'e2_temple'],
    tower: ['tower', 'tower_stone'],
    furnace: ['furnace', 'e3_furnace', 'foundry'],
    foundry: ['foundry', 'e2_foundry', 'furnace'],
    kiln: ['kiln', 'e1_kiln', 'workshop'],
    workshop: ['workshop', 'e1_workshop'],
    granary: ['granary', 'e1_granary'],
    academy: ['academy', 'e3_academy'],
    fortress: ['fortress', 'e3_fortress'],
    harbor: ['harbor', 'port', 'e2_harbor'],
    mine: ['mine', 'e3_mine'],
    hearth: ['hearth', 'camp_hearth'],
  };

  const DYNAMIC_DEFAULT_RADIUS = {
    tower: 2.0,
    house1: 2.0,
    house2: 2.0,
    house: 2.0,
    hut: 2.0,
    windmill: 2.1,
    granary: 2.1,
    workshop: 2.1,
    kiln: 2.1,
    villa: 2.3,
    insula: 2.3,
    foundry: 2.3,
    furnace: 2.3,
    mine: 2.2,
    market: 2.5,
    temple: 2.5,
    academy: 2.5,
    fortress: 2.6,
    harbor: 2.5,
  };

  function normalizeSixChannelsInto(w0, w1, w2, w3, w4, w5, splatA, splatB, o4) {
    const weights = [
      Number.isFinite(w0) && w0 > 0 ? w0 : 0,
      Number.isFinite(w1) && w1 > 0 ? w1 : 0,
      Number.isFinite(w2) && w2 > 0 ? w2 : 0,
      Number.isFinite(w3) && w3 > 0 ? w3 : 0,
      Number.isFinite(w4) && w4 > 0 ? w4 : 0,
      Number.isFinite(w5) && w5 > 0 ? w5 : 0,
    ];
    let sum = weights[0] + weights[1] + weights[2] + weights[3] + weights[4] + weights[5];
    if (!Number.isFinite(sum) || sum <= 1e-8) {
      weights[0] = 1.0;
      sum = 1.0;
    }

    const ints = [0, 0, 0, 0, 0, 0];
    const rems = [0, 0, 0, 0, 0, 0];
    let intSum = 0;
    const scale = 255.0 / sum;
    for (let k = 0; k < 6; k++) {
      const exact = weights[k] * scale;
      const fl = Math.floor(exact);
      ints[k] = fl;
      rems[k] = exact - fl;
      intSum += fl;
    }

    let rem = 255 - intSum;
    while (rem > 0) {
      let bestK = 0;
      let bestR = -1;
      for (let k = 0; k < 6; k++) {
        if (rems[k] > bestR) {
          bestR = rems[k];
          bestK = k;
        }
      }
      ints[bestK]++;
      rems[bestK] = -1;
      rem--;
    }

    splatA[o4 + 0] = ints[0];
    splatA[o4 + 1] = ints[1];
    splatA[o4 + 2] = ints[2];
    splatA[o4 + 3] = ints[3];
    splatB[o4 + 0] = ints[4];
    splatB[o4 + 1] = ints[5];
  }

  function recomputeSlopesInBounds(heights, slopes, gridW, gridH, minGx, maxGx, minGy, maxGy) {
    const x0 = clamp(minGx, 0, gridW - 1);
    const x1 = clamp(maxGx, 0, gridW - 1);
    const y0 = clamp(minGy, 0, gridH - 1);
    const y1 = clamp(maxGy, 0, gridH - 1);
    for (let gy = y0; gy <= y1; gy++) {
      const ym = gy > 0 ? gy - 1 : 0;
      const yp = gy < gridH - 1 ? gy + 1 : gridH - 1;
      const dySpan = yp - ym || 1;
      for (let gx = x0; gx <= x1; gx++) {
        const xm = gx > 0 ? gx - 1 : 0;
        const xp = gx < gridW - 1 ? gx + 1 : gridW - 1;
        const dxSpan = xp - xm || 1;
        const dhdx = (heights[gy * gridW + xp] - heights[gy * gridW + xm]) / dxSpan;
        const dhdy = (heights[yp * gridW + gx] - heights[ym * gridW + gx]) / dySpan;
        slopes[gy * gridW + gx] = Math.hypot(dhdx, dhdy);
      }
    }
  }

  function sampleGroundColorFromBuffers(splatA, splatB, gridW, gridH, gx, gy, bounceRgb) {
    const ix = clamp(Math.round(gx), 0, gridW - 1);
    const iy = clamp(Math.round(gy), 0, gridH - 1);
    const o4 = (iy * gridW + ix) * 4;
    const w0 = splatA[o4 + 0];
    const w1 = splatA[o4 + 1];
    const w2 = splatA[o4 + 2];
    const w3 = splatA[o4 + 3];
    const w4 = splatB[o4 + 0];
    const w5 = splatB[o4 + 1];
    const inv = 1.0 / Math.max(1, w0 + w1 + w2 + w3 + w4 + w5);

    const r =
      (w0 * bounceRgb[0][0] +
        w1 * bounceRgb[1][0] +
        w2 * bounceRgb[2][0] +
        w3 * bounceRgb[3][0] +
        w4 * bounceRgb[4][0] +
        w5 * bounceRgb[5][0]) *
      inv;
    const g =
      (w0 * bounceRgb[0][1] +
        w1 * bounceRgb[1][1] +
        w2 * bounceRgb[2][1] +
        w3 * bounceRgb[3][1] +
        w4 * bounceRgb[4][1] +
        w5 * bounceRgb[5][1]) *
      inv;
    const b =
      (w0 * bounceRgb[0][2] +
        w1 * bounceRgb[1][2] +
        w2 * bounceRgb[2][2] +
        w3 * bounceRgb[3][2] +
        w4 * bounceRgb[4][2] +
        w5 * bounceRgb[5][2]) *
      inv;

    return [
      Number(clamp(r, 0, 1).toFixed(4)),
      Number(clamp(g, 0, 1).toFixed(4)),
      Number(clamp(b, 0, 1).toFixed(4)),
    ];
  }

  function organicApronBreak(gx, gy) {
    return (
      0.42 * Math.sin(gx * 0.87 + gy * 0.61) * Math.cos(gx * 0.43 - gy * 0.91) +
      0.22 * Math.sin(gx * 1.73 - gy * 1.29)
    );
  }

  function resolveDynamicBuildSpec(mapData, biome, roleOrSpec) {
    const fallbackBiome = getFallbackBiome(biome && biome.id ? biome.id : mapData.biomeId);
    const catalog =
      biome && Array.isArray(biome.dynamicBuildCatalog) && biome.dynamicBuildCatalog.length > 0
        ? biome.dynamicBuildCatalog
        : fallbackBiome.dynamicBuildCatalog;
    const spriteMap = (biome && biome.spriteMap) || fallbackBiome.spriteMap;
    const isMars = !!(biome && biome.isMars);
    const isOcean = !!(biome && biome.isOcean);

    function findInCatalog(keyStr) {
      if (!keyStr || !Array.isArray(catalog)) return null;
      const needle = String(keyStr).trim().toLowerCase();
      for (let i = 0; i < catalog.length; i++) {
        const c = catalog[i];
        if (!c) continue;
        if (
          String(c.role || '').toLowerCase() === needle ||
          String(c.id || '').toLowerCase() === needle ||
          String(c.spriteKey || '').toLowerCase() === needle
        ) {
          return c;
        }
      }
      return null;
    }

    function resolveSpriteForRole(roleStr) {
      const key = String(roleStr || 'house2').trim();
      const aliases = DYNAMIC_ROLE_ALIASES[key] || DYNAMIC_ROLE_ALIASES[key.toLowerCase()] || [key];
      const fallbackKey = isMars ? 'mars_dwelling' : (isOcean ? 'aoe_o_e2_house' : 'aoe_e2_house');
      return pickSpriteKey(spriteMap, aliases, fallbackKey);
    }

    let chosen = null;
    if (roleOrSpec && typeof roleOrSpec === 'object') {
      const matched =
        findInCatalog(roleOrSpec.id) ||
        findInCatalog(roleOrSpec.role) ||
        findInCatalog(roleOrSpec.spriteKey);
      const role = roleOrSpec.role || (matched && matched.role) || 'house2';
      const spriteKey =
        (typeof roleOrSpec.spriteKey === 'string' && roleOrSpec.spriteKey.length > 0
          ? roleOrSpec.spriteKey
          : null) ||
        (matched && matched.spriteKey) ||
        resolveSpriteForRole(role);
      const radius = clamp(
        Number(
          roleOrSpec.radius !== undefined
            ? roleOrSpec.radius
            : (matched && matched.radius !== undefined
                ? matched.radius
                : (DYNAMIC_DEFAULT_RADIUS[role] || 2.2))
        ),
        1.8,
        3.0
      );
      const scale = clamp(
        Number(
          roleOrSpec.scale !== undefined
            ? roleOrSpec.scale
            : (matched && matched.scale !== undefined ? matched.scale : 0.86)
        ),
        0.55,
        1.25
      );
      const padMat = roleOrSpec.padMat || (matched && matched.padMat) || (radius >= 2.3 ? 'plaza' : 'dirt');
      const name = roleOrSpec.name || (matched && matched.name) || role;
      chosen = { role, spriteKey, radius, scale, padMat, name };
    } else if (typeof roleOrSpec === 'string' && roleOrSpec.trim().length > 0) {
      const roleStr = roleOrSpec.trim();
      const matched = findInCatalog(roleStr);
      if (matched) {
        chosen = {
          role: matched.role,
          spriteKey: matched.spriteKey,
          radius: clamp(Number(matched.radius) || 2.2, 1.8, 3.0),
          scale: clamp(Number(matched.scale) || 0.86, 0.55, 1.25),
          padMat: matched.padMat || 'plaza',
          name: matched.name || matched.role,
        };
      } else {
        const spriteKey = resolveSpriteForRole(roleStr);
        const radius = clamp(Number(DYNAMIC_DEFAULT_RADIUS[roleStr.toLowerCase()]) || 2.2, 1.8, 3.0);
        const padMat =
          roleStr === 'market' || roleStr === 'temple' || roleStr === 'villa' || roleStr === 'tower' || roleStr === 'academy' || roleStr === 'fortress'
            ? 'plaza'
            : 'dirt';
        chosen = {
          role: roleStr,
          spriteKey,
          radius,
          scale: isMars ? 0.88 : 0.86,
          padMat,
          name: roleStr,
        };
      }
    } else {
      // Default: cycle through biome's civic/housing catalog so repeated clicks look richly varied
      const seqIdx = (mapData._dynamicCatalogCursor || 0) % catalog.length;
      mapData._dynamicCatalogCursor = (mapData._dynamicCatalogCursor || 0) + 1;
      const item = catalog[seqIdx] || catalog[0];
      chosen = {
        role: item.role,
        spriteKey: item.spriteKey,
        radius: clamp(Number(item.radius) || 2.2, 1.8, 3.0),
        scale: clamp(Number(item.scale) || 0.86, 0.55, 1.25),
        padMat: item.padMat || 'plaza',
        name: item.name || item.role,
      };
    }

    return chosen;
  }

  function dynamicBuildAt(mapData, gx, gy, roleOrSpec) {
    if (
      !mapData ||
      !mapData.heights ||
      !mapData.slopes ||
      !mapData.splatA ||
      !mapData.splatB ||
      !mapData.occ ||
      !Array.isArray(mapData.buildings)
    ) {
      return { ok: false, reason: 'invalid_map_data' };
    }
    if (!Number.isFinite(gx) || !Number.isFinite(gy)) {
      return { ok: false, reason: 'invalid_coordinates' };
    }

    const gridW = mapData.gridW || GRID_W;
    const gridH = mapData.gridH || GRID_H;
    const waterLevel = mapData.waterLevel !== undefined ? mapData.waterLevel : WATER_LEVEL;
    const heights = mapData.heights;
    const slopes = mapData.slopes;
    const splatA = mapData.splatA;
    const splatB = mapData.splatB;
    const occ = mapData.occ;
    const buildings = mapData.buildings;

    // 1. Validate safe buildable margin [8, GRID_W - 9]
    if (gx < 8 || gx > gridW - 9 || gy < 8 || gy > gridH - 9) {
      return { ok: false, reason: 'out_of_bounds' };
    }

    const ix = clamp(Math.round(gx), 0, gridW - 1);
    const iy = clamp(Math.round(gy), 0, gridH - 1);
    const centerIdx = iy * gridW + ix;
    const hCenter = heights[centerIdx];

    // 2. Reject underwater / shoreline channel tiles
    if (!Number.isFinite(hCenter) || hCenter <= waterLevel + 0.08 || occ[centerIdx] === OCC_WATER) {
      return { ok: false, reason: 'underwater' };
    }

    // 3. Reject collision with waterfall lip / plunge pool
    if (Array.isArray(mapData.waterfalls)) {
      for (let i = 0; i < mapData.waterfalls.length; i++) {
        const wf = mapData.waterfalls[i];
        if (!wf) continue;
        if (Math.hypot(gx - wf.gx, gy - wf.gy) < 4.0) {
          return { ok: false, reason: 'waterfall_collision' };
        }
        if (Number.isFinite(wf.poolGx) && Number.isFinite(wf.poolGy) && Math.hypot(gx - wf.poolGx, gy - wf.poolGy) < 3.6) {
          return { ok: false, reason: 'waterfall_collision' };
        }
      }
    }
    if (Array.isArray(mapData.heroProps)) {
      for (let i = 0; i < mapData.heroProps.length; i++) {
        const hp = mapData.heroProps[i];
        if (!hp) continue;
        if ((hp.isWaterfall || hp.kind === 'waterfall') && Math.hypot(gx - hp.gx, gy - hp.gy) < 3.6) {
          return { ok: false, reason: 'waterfall_collision' };
        }
        if ((hp.isBridge || hp.kind === 'bridge') && Math.hypot(gx - hp.gx, gy - hp.gy) < 3.6) {
          return { ok: false, reason: 'bridge_collision' };
        }
      }
    }

    // 4. Reject collision with Hero Bridge span & approaches
    if (occ[centerIdx] === OCC_BRIDGE) {
      return { ok: false, reason: 'bridge_collision' };
    }
    const bridgeDistInfo = mapData.districts && mapData.districts.bridge;
    if (
      bridgeDistInfo &&
      Math.abs(gy - bridgeDistInfo.gy) <= 2.6 &&
      gx >= bridgeDistInfo.westBank - 2.5 &&
      gx <= bridgeDistInfo.eastBank + 2.5
    ) {
      return { ok: false, reason: 'bridge_collision' };
    }

    // 5. Reject collision with existing buildings (dist < 2.8)
    if (occ[centerIdx] === OCC_BUILDING) {
      return { ok: false, reason: 'building_collision' };
    }
    for (let i = 0; i < buildings.length; i++) {
      const b = buildings[i];
      if (!b) continue;
      if (Math.hypot(gx - b.gx, gy - b.gy) < 2.8) {
        return { ok: false, reason: 'building_collision' };
      }
    }

    // 6. Resolve biome & dynamic building spec
    const biome = resolveBiome(mapData.biomeId || (mapData.biome && mapData.biome.id), mapData.biome || null);
    const bounceRgb = biome.bounceRgb || getFallbackBiome(biome.id).bounceRgb;
    const spec = resolveDynamicBuildSpec(mapData, biome, roleOrSpec);
    const coreR = spec.radius;
    const skirtR = coreR + 2.4;

    const padTiles = Math.ceil(skirtR) + 1;
    const minGx = clamp(Math.floor(gx - padTiles), 1, gridW - 2);
    const maxGx = clamp(Math.ceil(gx + padTiles), 1, gridW - 2);
    const minGy = clamp(Math.floor(gy - padTiles), 1, gridH - 2);
    const maxGy = clamp(Math.ceil(gy + padTiles), 1, gridH - 2);

    // 7. Compute local average dry height inside core disc & clamp above WATER_LEVEL + 0.14
    let sumH = 0;
    let cntH = 0;
    for (let y = minGy; y <= maxGy; y++) {
      for (let x = minGx; x <= maxGx; x++) {
        if (Math.hypot(x - gx, y - gy) <= coreR) {
          const hVal = heights[y * gridW + x];
          if (Number.isFinite(hVal) && hVal > waterLevel + 0.08) {
            sumH += hVal;
            cntH++;
          }
        }
      }
    }
    const targetH = Math.max(waterLevel + 0.16, cntH > 0 ? sumH / cntH : hCenter);

    // 8. Smoothly flatten core (dist <= coreR) + feathered skirt (dist <= coreR + 2.4)
    for (let y = minGy; y <= maxGy; y++) {
      for (let x = minGx; x <= maxGx; x++) {
        const dist = Math.hypot(x - gx, y - gy);
        if (dist > skirtR) continue;
        const idx = y * gridW + x;
        const o = occ[idx];
        if (o === OCC_BUILDING || o === OCC_BRIDGE) continue;

        if (dist <= coreR) {
          if (o === OCC_WATER && heights[idx] < waterLevel - 0.18) continue;
          heights[idx] = targetH;
        } else {
          if (o === OCC_WATER || heights[idx] <= waterLevel + 0.08) continue;
          const t = smoothstep(coreR, skirtR, dist);
          heights[idx] = Math.max(waterLevel + 0.14, lerp(targetH, heights[idx], t));
        }
      }
    }

    // 9. Recompute slopes in the affected bounding box (+1 stencil ring)
    recomputeSlopesInBounds(heights, slopes, gridW, gridH, minGx - 1, maxGx + 1, minGy - 1, maxGy + 1);

    // 10. Paint organic stone/dirt foundation apron into splatA / splatB (exact 6-channel sum === 255!)
    const isPlazaPad = spec.padMat !== 'dirt';
    for (let y = minGy; y <= maxGy; y++) {
      for (let x = minGx; x <= maxGx; x++) {
        const idx = y * gridW + x;
        const h = heights[idx];
        if (!Number.isFinite(h) || h <= waterLevel + 0.10) continue;

        const dist = Math.hypot(x - gx, y - gy);
        if (dist > skirtR + 0.5) continue;

        const dOrg = dist + organicApronBreak(x, y);
        const coreW = 1.0 - smoothstep(coreR * 0.45, coreR + 0.70, dOrg);
        const skirtW = 1.0 - smoothstep(coreR * 0.55, skirtR + 0.25, dOrg);
        if (coreW <= 0.001 && skirtW <= 0.001) continue;

        const o4 = idx * 4;
        let w0 = splatA[o4 + 0] / 255;
        let w1 = splatA[o4 + 1] / 255;
        let w2 = splatA[o4 + 2] / 255;
        let w3 = splatA[o4 + 3] / 255;
        let w4 = splatB[o4 + 0] / 255;
        let w5 = splatB[o4 + 1] / 255;

        const cobbleBoost = coreW * (isPlazaPad ? 0.86 : 0.62);
        const atten = 1.0 - cobbleBoost * 0.82;
        w0 *= atten;
        w1 *= atten;
        w2 *= atten;
        w3 *= atten;
        w5 *= 1.0 - coreW * 0.90;
        w4 = Math.max(w4, w4 * (1.0 - coreW * 0.3) + cobbleBoost);

        // Organic compacted earth / rich soil skirt transition
        const skirtOnly = skirtW * (1.0 - coreW * 0.65);
        w1 += skirtOnly * (isPlazaPad ? 0.24 : 0.36);

        normalizeSixChannelsInto(w0, w1, w2, w3, w4, w5, splatA, splatB, o4);

        // Boost road_dirt (splatB.b) on the skirt while keeping core stone crisp
        const dirtBoost = clamp(skirtW * (1.0 - coreW * (isPlazaPad ? 0.60 : 0.25)) * 0.85, 0, 1);
        const dirtByte = Math.round(dirtBoost * 255);
        if (dirtByte > splatB[o4 + 2]) {
          splatB[o4 + 2] = dirtByte;
        }
      }
    }

    // 11. Remove overlapping trees & clutter inside (radius + 1.0) in-place
    const clearR = coreR + 1.0;
    if (Array.isArray(mapData.trees)) {
      let writeIdx = 0;
      for (let i = 0; i < mapData.trees.length; i++) {
        const t = mapData.trees[i];
        if (t && Math.hypot(t.gx - gx, t.gy - gy) > clearR) {
          mapData.trees[writeIdx++] = t;
        }
      }
      mapData.trees.length = writeIdx;
    }
    if (Array.isArray(mapData.clutter)) {
      let writeIdx = 0;
      for (let i = 0; i < mapData.clutter.length; i++) {
        const c = mapData.clutter[i];
        if (c && Math.hypot(c.gx - gx, c.gy - gy) > clearR) {
          mapData.clutter[writeIdx++] = c;
        }
      }
      mapData.clutter.length = writeIdx;
    }

    // 12. Mark core building footprint in occ as OCC_BUILDING
    const halfFoot = Math.max(1, Math.round(coreR * 0.65));
    const bMinGx = clamp(ix - halfFoot, 1, gridW - 2);
    const bMaxGx = clamp(ix + halfFoot, 1, gridW - 2);
    const bMinGy = clamp(iy - halfFoot, 1, gridH - 2);
    const bMaxGy = clamp(iy + halfFoot, 1, gridH - 2);
    for (let y = bMinGy; y <= bMaxGy; y++) {
      for (let x = bMinGx; x <= bMaxGx; x++) {
        const idx = y * gridW + x;
        if (occ[idx] !== OCC_BRIDGE && occ[idx] !== OCC_WATER) {
          occ[idx] = OCC_BUILDING;
        }
      }
    }

    // 13. Build & append new building entry
    const seqNum = (mapData._dynamicBuildIdSeq || 0) + 1;
    mapData._dynamicBuildIdSeq = seqNum;
    const worldPos = gridToWorld(gx, gy, targetH);
    const groundColor = sampleGroundColorFromBuffers(splatA, splatB, gridW, gridH, gx, gy, bounceRgb);

    const building = {
      id: 'dyn_' + seqNum + '_' + spec.role,
      name: spec.name,
      role: spec.role,
      district: 'custom',
      spriteKey: spec.spriteKey,
      key: spec.spriteKey,
      gx: Number(gx.toFixed(2)),
      gy: Number(gy.toFixed(2)),
      elev: Number(targetH.toFixed(4)),
      wx: worldPos.x,
      wy: worldPos.y,
      radius: Number(coreR.toFixed(2)),
      scale: Number(spec.scale.toFixed(3)),
      footW: bMaxGx - bMinGx + 1,
      footH: bMaxGy - bMinGy + 1,
      minGx: bMinGx,
      maxGx: bMaxGx,
      minGy: bMinGy,
      maxGy: bMaxGy,
      paveStyle: spec.padMat,
      tint: biome.buildingTint !== undefined ? biome.buildingTint : 0xffffff,
      flipX: false,
      groundColor,
      isDynamic: true,
    };

    buildings.push(building);

    // 14. Sync summary stats
    if (mapData.stats && typeof mapData.stats === 'object') {
      mapData.stats.buildingCount = buildings.length;
      if (Array.isArray(mapData.trees)) mapData.stats.treeCount = mapData.trees.length;
      if (Array.isArray(mapData.clutter)) mapData.stats.clutterCount = mapData.clutter.length;
    }

    return {
      ok: true,
      building,
      affectedBounds: { minGx, maxGx, minGy, maxGy },
    };
  }

  function dynamicDemolishAt(mapData, gx, gy, maxDistOrOpts, extraOpts) {
    if (
      !mapData ||
      !mapData.splatA ||
      !mapData.splatB ||
      !mapData.occ ||
      !Array.isArray(mapData.buildings)
    ) {
      return { ok: false, reason: 'invalid_map_data' };
    }
    if (!Number.isFinite(gx) || !Number.isFinite(gy)) {
      return { ok: false, reason: 'invalid_coordinates' };
    }

    let maxDist = 4.2;
    let protectCore = false;
    if (maxDistOrOpts && typeof maxDistOrOpts === 'object') {
      if (Number.isFinite(maxDistOrOpts.maxDist)) maxDist = maxDistOrOpts.maxDist;
      protectCore = !!maxDistOrOpts.protectCore;
    } else {
      if (Number.isFinite(maxDistOrOpts) && maxDistOrOpts > 0) maxDist = maxDistOrOpts;
      if (extraOpts && typeof extraOpts === 'object') {
        protectCore = !!extraOpts.protectCore;
      }
    }

    const gridW = mapData.gridW || GRID_W;
    const gridH = mapData.gridH || GRID_H;
    const waterLevel = mapData.waterLevel !== undefined ? mapData.waterLevel : WATER_LEVEL;
    const heights = mapData.heights;
    const splatA = mapData.splatA;
    const splatB = mapData.splatB;
    const occ = mapData.occ;
    const buildings = mapData.buildings;

    // Find nearest eligible building within maxDist (refuse bridge/waterfall; optionally protect Wonder/Acropolis)
    let bestIdx = -1;
    let bestDist = Infinity;
    let sawProtectedCore = false;

    for (let i = 0; i < buildings.length; i++) {
      const b = buildings[i];
      if (!b) continue;
      if (b.isBridge || b.isWaterfall || b.role === 'bridge' || b.role === 'waterfall') continue;
      const d = Math.hypot(b.gx - gx, b.gy - gy);
      if (d > maxDist) continue;
      if (protectCore && (b.role === 'wonder' || b.district === 'acropolis')) {
        sawProtectedCore = true;
        continue;
      }
      if (d < bestDist) {
        bestDist = d;
        bestIdx = i;
      }
    }

    if (bestIdx < 0) {
      return { ok: false, reason: sawProtectedCore ? 'protected_core' : 'no_building_nearby' };
    }

    const removed = buildings.splice(bestIdx, 1)[0];

    // Clear OCC_BUILDING cells of the demolished footprint (unless covered by another remaining building)
    const fallbackHalf = Math.max(1, Math.round((removed.radius || 2.0) * 0.65));
    const bMinGx = clamp(
      Number.isFinite(removed.minGx) ? removed.minGx : Math.round(removed.gx) - fallbackHalf,
      1,
      gridW - 2
    );
    const bMaxGx = clamp(
      Number.isFinite(removed.maxGx) ? removed.maxGx : Math.round(removed.gx) + fallbackHalf,
      1,
      gridW - 2
    );
    const bMinGy = clamp(
      Number.isFinite(removed.minGy) ? removed.minGy : Math.round(removed.gy) - fallbackHalf,
      1,
      gridH - 2
    );
    const bMaxGy = clamp(
      Number.isFinite(removed.maxGy) ? removed.maxGy : Math.round(removed.gy) + fallbackHalf,
      1,
      gridH - 2
    );

    function isCoveredByRemainingBuilding(x, y) {
      for (let i = 0; i < buildings.length; i++) {
        const b = buildings[i];
        if (!b) continue;
        const mnX = Number.isFinite(b.minGx) ? b.minGx : Math.round(b.gx) - 1;
        const mxX = Number.isFinite(b.maxGx) ? b.maxGx : Math.round(b.gx) + 1;
        const mnY = Number.isFinite(b.minGy) ? b.minGy : Math.round(b.gy) - 1;
        const mxY = Number.isFinite(b.maxGy) ? b.maxGy : Math.round(b.gy) + 1;
        if (x >= mnX && x <= mxX && y >= mnY && y <= mxY) return true;
      }
      return false;
    }

    for (let y = bMinGy; y <= bMaxGy; y++) {
      for (let x = bMinGx; x <= bMaxGx; x++) {
        const idx = y * gridW + x;
        if (occ[idx] === OCC_BUILDING && !isCoveredByRemainingBuilding(x, y)) {
          occ[idx] = OCC_FREE;
        }
      }
    }

    // Gently soften cobble/dirt foundation splat back toward base_ground / rich_soil (exact sum === 255!)
    const baseR = Number.isFinite(removed.radius)
      ? removed.radius
      : Math.max((bMaxGx - bMinGx + 1) * 0.5, (bMaxGy - bMinGy + 1) * 0.5, 2.0);
    const clearR = baseR + 2.2;
    const padTiles = Math.ceil(clearR) + 1;
    const minGx = clamp(Math.floor(removed.gx - padTiles), 1, gridW - 2);
    const maxGx = clamp(Math.ceil(removed.gx + padTiles), 1, gridW - 2);
    const minGy = clamp(Math.floor(removed.gy - padTiles), 1, gridH - 2);
    const maxGy = clamp(Math.ceil(removed.gy + padTiles), 1, gridH - 2);

    for (let y = minGy; y <= maxGy; y++) {
      for (let x = minGx; x <= maxGx; x++) {
        const idx = y * gridW + x;
        const o = occ[idx];
        if (o === OCC_BUILDING || o === OCC_BRIDGE || o === OCC_WATER || o === OCC_ROAD) continue;
        if (heights && heights[idx] <= waterLevel + 0.10) continue;

        const dist = Math.hypot(x - removed.gx, y - removed.gy);
        if (dist > clearR) continue;

        const fade = 1.0 - smoothstep(0.4, clearR, dist);
        if (fade <= 0.001) continue;

        const o4 = idx * 4;
        let w0 = splatA[o4 + 0] / 255;
        let w1 = splatA[o4 + 1] / 255;
        const w2 = splatA[o4 + 2] / 255;
        const w3 = splatA[o4 + 3] / 255;
        let w4 = splatB[o4 + 0] / 255;
        const w5 = splatB[o4 + 1] / 255;

        const freed = w4 * fade * 0.72;
        w4 -= freed;
        w0 += freed * 0.65;
        w1 += freed * 0.35;

        normalizeSixChannelsInto(w0, w1, w2, w3, w4, w5, splatA, splatB, o4);

        // Gently relax compacted road_dirt apron back into natural meadow
        splatB[o4 + 2] = clamp(Math.round(splatB[o4 + 2] * (1.0 - fade * 0.60)), 0, 255);
      }
    }

    if (mapData.stats && typeof mapData.stats === 'object') {
      mapData.stats.buildingCount = buildings.length;
    }

    return {
      ok: true,
      removed,
      affectedBounds: { minGx, maxGx, minGy, maxGy },
    };
  }

  // =========================================================================
  // 7. PUBLIC MODULE API
  // =========================================================================
  const api = {
    GRID_W,
    GRID_H,
    TILE_W,
    TILE_H,
    TILE_HALF_W,
    TILE_HALF_H,
    ELEV_SCALE,
    WATER_LEVEL,
    OCC_FREE,
    OCC_WATER,
    OCC_CLIFF,
    OCC_ROAD,
    OCC_BUILDING,
    OCC_FARM,
    OCC_BRIDGE,
    gridToWorld,
    gridToIso: gridToWorld,
    worldToGrid,
    createSeededRng,
    createNoise2D,
    normalizeBiomeId,
    getFallbackBiome,
    FALLBACK_BIOMES,
    generatePlanetCapital,
    dynamicBuildAt,
    dynamicDemolishAt,
  };

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.STARFIRE_PLANET_MAP_GEN = api;
  }
})(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this));
