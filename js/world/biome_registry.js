/* ==========================================================================
 * Starfire Engine 2.0 — Biome Registry (Frozen Contract)
 * Exposes window.STARFIRE_BIOME_REGISTRY with ENGINE_V2_ASSETS, BIOMES,
 * SEASONS, HERO_PROPS_MANIFEST_URL, normalizeBiomeId(id), getBiome(id),
 * listBiomes(), and getSeasonProfile(biomeId, seasonId).
 * ========================================================================== */
(function (global) {
  'use strict';

  var ENGINE_V2_ASSETS = {
    waterNormalUrl: './assets/engine_v2/water_normal.webp',
    atlases: {
      land: './assets/engine_v2/atlases/v2_land.json',
      ocean: './assets/engine_v2/atlases/v2_ocean.json',
      mars: './assets/engine_v2/atlases/v2_mars.json',
      actors: './assets/engine_v2/atlases/v2_actors.json'
    }
  };

  // All 44 NB3 Hero Props are now packed directly into v2_{land,ocean,mars}.json split-channel atlases.
  // Legacy standalone manifest './assets/terrain/props/hero_props.json' is no longer required.
  var HERO_PROPS_MANIFEST_URL = null;

  var SEASONS = ['spring', 'summer', 'autumn', 'winter'];

  var LAND_SPRITE_MAP = {
    hall: 'aoe_e1_longhouse',
    house1: 'aoe_e1_hut',
    house2: 'aoe_e2_house',
    villa: 'aoe_e2_villa',
    insula: 'aoe_e3_insula',
    market: 'aoe_e2_market',
    workshop: 'aoe_e1_workshop',
    kiln: 'aoe_e1_kiln',
    foundry: 'aoe_e2_foundry',
    furnace: 'aoe_e3_furnace',
    granary: 'aoe_e1_granary',
    windmill: 'aoe_e2_windmill',
    mine: 'aoe_e3_mine',
    academy: 'aoe_e3_academy',
    temple: 'aoe_e2_temple',
    fortress: 'aoe_e3_fortress',
    tower: 'aoe_tower_stone',
    harbor: 'aoe_e2_harbor',
    wall_ne: 'aoe_wall_ne',
    wall_nw: 'aoe_wall_nw',
    gate_ne: 'aoe_gate_ne',
    gate_nw: 'aoe_gate_nw',
    aqueduct: 'aoe_aqueduct_arch',
    wonder1: 'aoe_wonder_stone',
    wonder2: 'aoe_wonder_bronze',
    wonder3: 'aoe_wonder_citadel',
    hearth: 'aoe_camp_hearth',
    stump: 'aoe_stump_logs_1',
    actor_citizen: 'hd_cit_human',
    actor_ship: 'hd_prop_galley',
    actor_livestock: 'hd_prop_sheep'
  };

  var OCEAN_SPRITE_MAP = {
    hall: 'aoe_o_e1_hall',
    house1: 'aoe_o_e1_hut',
    house2: 'aoe_o_e2_house',
    villa: 'aoe_o_e2_villa',
    insula: 'aoe_o_e3_insula',
    market: 'aoe_o_e2_market',
    workshop: 'aoe_o_e1_workshop',
    kiln: 'aoe_o_e1_workshop',
    foundry: 'aoe_o_e2_foundry',
    furnace: 'aoe_o_e3_furnace',
    granary: 'aoe_o_e1_granary',
    windmill: 'aoe_o_e2_turbine',
    mine: 'aoe_o_e3_mine',
    academy: 'aoe_o_e3_academy',
    temple: 'aoe_o_e2_temple',
    fortress: 'aoe_o_e3_fortress',
    tower: 'aoe_o_tower',
    harbor: 'aoe_o_e2_port',
    wall_ne: 'aoe_o_wall_ne',
    wall_nw: 'aoe_o_wall_nw',
    gate_ne: 'aoe_o_gate_ne',
    gate_nw: 'aoe_o_gate_nw',
    aqueduct: 'aoe_o_conduit',
    wonder1: 'aoe_o_wonder_1',
    wonder2: 'aoe_o_wonder_2',
    wonder3: 'aoe_o_wonder_3',
    hearth: 'aoe_o_hearth',
    stump: 'aoe_o_cleared_1',
    actor_citizen: 'hd_cit_octigoran',
    actor_ship: 'hd_prop_sub_bronze',
    actor_livestock: 'hd_prop_reef_fish'
  };

  var MARS_SPRITE_MAP = {
    hall: 'mars_habitat_dome',
    house1: 'mars_habitat_dome',
    house2: 'mars_dwelling',
    villa: 'mars_dwelling',
    insula: 'mars_dwelling',
    market: 'mars_bazaar',
    granary: 'mars_biodome',
    windmill: 'mars_windtower',
    workshop: 'mars_habitat_dome',
    kiln: 'mars_smelter',
    foundry: 'mars_smelter',
    furnace: 'mars_smelter',
    mine: 'mars_smelter',
    academy: 'mars_biodome',
    temple: 'mars_citadel',
    fortress: 'mars_fortress',
    tower: 'mars_watchtower',
    harbor: 'mars_bazaar',
    wall_ne: 'mars_watchtower',
    wall_nw: 'mars_watchtower',
    gate_ne: 'mars_fortress',
    gate_nw: 'mars_fortress',
    wonder1: 'mars_habitat_dome',
    wonder2: 'mars_citadel',
    wonder3: 'mars_citadel',
    hearth: 'mars_habitat_dome',
    stump: 'clutter_mars_boulders',
    actor_citizen: 'hd_cit_human',
    actor_ship: 'hd_prop_sub_bronze',
    actor_livestock: 'hd_prop_caravan'
  };

  var BIOMES = {
    temperate_earth: {
      id: 'temperate_earth',
      name: '温带地球',
      subtitle: 'Temperate Mediterranean Basin',
      isOcean: false,
      isMars: false,
      seedDefault: 4201,
      heightAUrl: './assets/engine_v2/biomes/temperate_earth/height_a.webp',
      heightBUrl: './assets/engine_v2/biomes/temperate_earth/height_b.webp',
      textures: [
        {
          id: 'base_ground',
          url: './assets/engine_v2/biomes/temperate_earth/base_ground.webp',
          uvScale: 1.0,
          heightContrast: 0.45,
          bounceRgb: [0.411, 0.475, 0.191]
        },
        {
          id: 'rich_soil',
          url: './assets/engine_v2/biomes/temperate_earth/rich_soil.webp',
          uvScale: 1.15,
          heightContrast: 0.55,
          bounceRgb: [0.333, 0.275, 0.160]
        },
        {
          id: 'cliff_rock',
          url: './assets/engine_v2/biomes/temperate_earth/cliff_rock.webp',
          uvScale: 0.85,
          heightContrast: 0.90,
          bounceRgb: [0.540, 0.474, 0.377]
        },
        {
          id: 'shore_sand',
          url: './assets/engine_v2/biomes/temperate_earth/shore_sand.webp',
          uvScale: 1.05,
          heightContrast: 0.40,
          bounceRgb: [0.807, 0.694, 0.520]
        },
        {
          id: 'cobble_plaza',
          url: './assets/engine_v2/biomes/temperate_earth/cobble_plaza.webp',
          uvScale: 1.35,
          heightContrast: 0.85,
          bounceRgb: [0.754, 0.649, 0.505]
        },
        {
          id: 'farmland_furrow',
          url: './assets/engine_v2/biomes/temperate_earth/farmland_furrow.webp',
          uvScale: 1.25,
          heightContrast: 0.80,
          bounceRgb: [0.444, 0.314, 0.189]
        }
      ],
      lighting: {
        sunDir: [-0.66, -0.46, 0.59],
        sunColor: [1.0, 0.96, 0.85],
        sunStrength: 1.08,
        ambientColor: [0.42, 0.50, 0.62],
        ambientShadowColor: [0.24, 0.32, 0.44],
        ambientStrength: 0.54,
        moistTint: [0.54, 0.80, 0.42],
        shadowColor: [0.15, 0.22, 0.33],
        shadowAlpha: 0.38,
        cliffTint: [0.95, 0.90, 0.80],
        fogColor: [0.84, 0.86, 0.76]
      },
      water: {
        level: 0.0,
        shallowColor: [0.18, 0.68, 0.68],
        deepColor: [0.06, 0.34, 0.48],
        foamColor: [0.94, 0.98, 0.99],
        causticColor: [0.64, 0.96, 0.92],
        skyReflectColor: [0.56, 0.84, 0.94],
        extinction: 1.72,
        rippleSpeed: 1.0,
        opacity: 0.86
      },
      atmosphere: {
        cloudShadowAlpha: 0.13,
        godRayColor: [1.0, 0.95, 0.80],
        godRayAlpha: 0.13,
        moteColor: '#fff6d8',
        skyBgHex: '#1b2b20'
      },
      seasons: {
        spring: {
          id: 'spring',
          name: '春',
          groundBounceRgb: [0.42, 0.56, 0.28],
          sunTint: [1.00, 0.97, 0.88],
          ambientTint: [0.58, 0.76, 0.82],
          foliageTint: [0.86, 1.04, 0.76],
          snowAmount: 0.0,
          gradeSat: 1.06,
          gradeWarmth: 0.02
        },
        summer: {
          id: 'summer',
          name: '夏',
          groundBounceRgb: [0.56, 0.54, 0.34],
          sunTint: [1.00, 0.95, 0.82],
          ambientTint: [0.62, 0.74, 0.86],
          foliageTint: [0.96, 1.00, 0.84],
          snowAmount: 0.0,
          gradeSat: 1.08,
          gradeWarmth: 0.08
        },
        autumn: {
          id: 'autumn',
          name: '秋',
          groundBounceRgb: [0.66, 0.48, 0.24],
          sunTint: [1.00, 0.86, 0.66],
          ambientTint: [0.58, 0.60, 0.72],
          foliageTint: [1.12, 0.82, 0.52],
          snowAmount: 0.0,
          gradeSat: 1.05,
          gradeWarmth: 0.12
        },
        winter: {
          id: 'winter',
          name: '冬',
          groundBounceRgb: [0.76, 0.83, 0.90],
          sunTint: [0.88, 0.93, 1.00],
          ambientTint: [0.54, 0.66, 0.84],
          foliageTint: [0.78, 0.88, 0.96],
          snowAmount: 0.58,
          gradeSat: 0.82,
          gradeWarmth: -0.14
        }
      },
      dynamicBuildCatalog: [
        { id: 'earth_house2', name: '石木民居', role: 'house2', spriteKey: 'aoe_e2_house', radius: 2.0, scale: 0.84, padMat: 'dirt' },
        { id: 'earth_villa', name: '城邦庄园', role: 'villa', spriteKey: 'aoe_e2_villa', radius: 2.3, scale: 0.88, padMat: 'plaza' },
        { id: 'earth_market', name: '集市广场', role: 'market', spriteKey: 'aoe_e2_market', radius: 2.5, scale: 0.90, padMat: 'plaza' },
        { id: 'earth_windmill', name: '磨坊风车', role: 'windmill', spriteKey: 'aoe_e2_windmill', radius: 2.1, scale: 0.86, padMat: 'dirt' },
        { id: 'earth_temple', name: '圣殿神庙', role: 'temple', spriteKey: 'aoe_e2_temple', radius: 2.5, scale: 0.88, padMat: 'plaza' },
        { id: 'earth_tower', name: '瞭望石塔', role: 'tower', spriteKey: 'aoe_tower_stone', radius: 2.0, scale: 0.86, padMat: 'plaza' }
      ],
      buildingAtlas: 'land',
      buildingTint: 0xffffff,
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
        thicket: 'prop_earth_thicket'
      },
      landmarkKeys: {
        ruins: 'prop_earth_ruins',
        jetty: 'prop_earth_jetty',
        cypress: 'prop_earth_cypress'
      },
      floraKeys: [
        { key: 'aoe_grove_green', source: 'atlas', scale: 1.02, weight: 0.18 },
        { key: 'prop_earth_thicket', source: 'atlas', scale: 1.02, weight: 0.22 },
        { key: 'aoe_grove_autumn', source: 'atlas', scale: 0.96, weight: 0.10 },
        { key: 'aoe_tree_oak_1', source: 'atlas', scale: 1.02, weight: 0.18 },
        { key: 'aoe_tree_oak_2', source: 'atlas', scale: 0.98, weight: 0.14 },
        { key: 'aoe_tree_autumn_1', source: 'atlas', scale: 0.95, weight: 0.07 },
        { key: 'aoe_tree_pine_1', source: 'atlas', scale: 0.96, weight: 0.05 },
        { key: 'aoe_tree_cypress_1', source: 'atlas', scale: 0.95, weight: 0.04 },
        { key: 'aoe_bush_rock_1', source: 'atlas', scale: 0.90, weight: 0.02 }
      ],
      spriteMap: LAND_SPRITE_MAP
    },

    pelagic_reef: {
      id: 'pelagic_reef',
      name: '纯水栖深海',
      subtitle: 'Pelagic Abyssal Reef Basin',
      isOcean: true,
      isMars: false,
      seedDefault: 7788,
      heightAUrl: './assets/engine_v2/biomes/pelagic_reef/height_a.webp',
      heightBUrl: './assets/engine_v2/biomes/pelagic_reef/height_b.webp',
      textures: [
        {
          id: 'base_ground',
          url: './assets/engine_v2/biomes/pelagic_reef/base_ground.webp',
          uvScale: 1.0,
          heightContrast: 0.42,
          bounceRgb: [0.321, 0.647, 0.674]
        },
        {
          id: 'rich_soil',
          url: './assets/engine_v2/biomes/pelagic_reef/rich_soil.webp',
          uvScale: 1.15,
          heightContrast: 0.56,
          bounceRgb: [0.149, 0.303, 0.330]
        },
        {
          id: 'cliff_rock',
          url: './assets/engine_v2/biomes/pelagic_reef/cliff_rock.webp',
          uvScale: 0.85,
          heightContrast: 0.92,
          bounceRgb: [0.168, 0.252, 0.293]
        },
        {
          id: 'shore_sand',
          url: './assets/engine_v2/biomes/pelagic_reef/shore_sand.webp',
          uvScale: 1.05,
          heightContrast: 0.40,
          bounceRgb: [0.687, 0.815, 0.810]
        },
        {
          id: 'cobble_plaza',
          url: './assets/engine_v2/biomes/pelagic_reef/cobble_plaza.webp',
          uvScale: 1.30,
          heightContrast: 0.86,
          bounceRgb: [0.384, 0.504, 0.527]
        },
        {
          id: 'farmland_furrow',
          url: './assets/engine_v2/biomes/pelagic_reef/farmland_furrow.webp',
          uvScale: 1.25,
          heightContrast: 0.82,
          bounceRgb: [0.081, 0.369, 0.398]
        }
      ],
      lighting: {
        sunDir: [-0.62, -0.52, 0.58],
        sunColor: [0.76, 0.96, 1.0],
        ambientColor: [0.24, 0.52, 0.62],
        shadowColor: [0.05, 0.16, 0.26],
        shadowAlpha: 0.44,
        cliffTint: [0.68, 0.88, 0.96],
        fogColor: [0.12, 0.42, 0.52]
      },
      water: {
        level: 0.0,
        shallowColor: [0.16, 0.62, 0.74],
        deepColor: [0.04, 0.22, 0.36],
        foamColor: [0.64, 0.95, 1.0],
        causticColor: [0.46, 0.92, 0.98],
        extinction: 1.95,
        rippleSpeed: 0.85,
        opacity: 0.92
      },
      atmosphere: {
        cloudShadowAlpha: 0.12,
        godRayColor: [0.48, 0.92, 0.98],
        godRayAlpha: 0.24,
        moteColor: '#7af0ff',
        skyBgHex: '#0a2230'
      },
      // STRICT OCEAN COOL PURITY: R < G and R < B with generous margin in ALL 4 seasons; snowAmount ALWAYS 0.0; gradeWarmth ALWAYS <= 0.0
      seasons: {
        spring: {
          id: 'spring',
          name: '春',
          groundBounceRgb: [0.24, 0.62, 0.68],
          sunTint: [0.68, 0.96, 1.00],
          ambientTint: [0.24, 0.64, 0.78],
          foliageTint: [0.42, 0.94, 0.92],
          snowAmount: 0.0,
          gradeSat: 1.06,
          gradeWarmth: -0.08
        },
        summer: {
          id: 'summer',
          name: '夏',
          groundBounceRgb: [0.30, 0.66, 0.72],
          sunTint: [0.74, 0.98, 1.00],
          ambientTint: [0.28, 0.68, 0.82],
          foliageTint: [0.48, 0.96, 0.98],
          snowAmount: 0.0,
          gradeSat: 1.08,
          gradeWarmth: -0.05
        },
        autumn: {
          id: 'autumn',
          name: '秋',
          groundBounceRgb: [0.20, 0.54, 0.66],
          sunTint: [0.62, 0.90, 0.98],
          ambientTint: [0.20, 0.56, 0.74],
          foliageTint: [0.34, 0.84, 0.94],
          snowAmount: 0.0,
          gradeSat: 1.02,
          gradeWarmth: -0.12
        },
        winter: {
          id: 'winter',
          name: '冬',
          groundBounceRgb: [0.22, 0.52, 0.70],
          sunTint: [0.58, 0.86, 0.98],
          ambientTint: [0.18, 0.50, 0.72],
          foliageTint: [0.36, 0.80, 0.96],
          snowAmount: 0.0,
          gradeSat: 0.98,
          gradeWarmth: -0.16
        }
      },
      dynamicBuildCatalog: [
        { id: 'ocean_house2', name: '珊瑚居室', role: 'house2', spriteKey: 'aoe_o_e2_house', radius: 2.0, scale: 0.84, padMat: 'dirt' },
        { id: 'ocean_villa', name: '海渊行宫', role: 'villa', spriteKey: 'aoe_o_e2_villa', radius: 2.3, scale: 0.88, padMat: 'plaza' },
        { id: 'ocean_market', name: '深海集市', role: 'market', spriteKey: 'aoe_o_e2_market', radius: 2.5, scale: 0.90, padMat: 'plaza' },
        { id: 'ocean_turbine', name: '洋流涡轮', role: 'windmill', spriteKey: 'aoe_o_e2_turbine', radius: 2.1, scale: 0.86, padMat: 'dirt' },
        { id: 'ocean_temple', name: '潮汐圣殿', role: 'temple', spriteKey: 'aoe_o_e2_temple', radius: 2.5, scale: 0.88, padMat: 'plaza' },
        { id: 'ocean_tower', name: '深渊哨塔', role: 'tower', spriteKey: 'aoe_o_tower', radius: 2.0, scale: 0.86, padMat: 'plaza' }
      ],
      buildingAtlas: 'ocean',
      buildingTint: 0xffffff,
      heroBridgeKey: 'hero_bridge_ocean',
      heroWaterfallKey: 'hero_waterfall_ocean',
      heroPlazaKey: 'hero_plaza_shrine_ocean',
      farmPlotKeys: ['hero_kelp_garden_ocean'],
      clutterKeys: {
        crates: 'clutter_ocean_crates',
        boulders: 'clutter_ocean_boulders',
        reeds: 'clutter_ocean_reeds',
        marker: 'clutter_ocean_lantern',
        thicket: 'prop_ocean_reef_thicket'
      },
      landmarkKeys: {
        ruins: 'prop_ocean_ruins_arch',
        vent: 'prop_ocean_hydro_vent',
        jetty: 'prop_ocean_jetty'
      },
      floraKeys: [
        { key: 'prop_ocean_reef_thicket', source: 'atlas', scale: 1.02, weight: 0.22 },
        { key: 'aoe_o_grove_1', source: 'atlas', scale: 1.00, weight: 0.16 },
        { key: 'aoe_o_grove_2', source: 'atlas', scale: 0.96, weight: 0.14 },
        { key: 'aoe_o_kelp_1', source: 'atlas', scale: 1.00, weight: 0.18 },
        { key: 'aoe_o_kelp_2', source: 'atlas', scale: 0.98, weight: 0.14 },
        { key: 'aoe_o_coral_1', source: 'atlas', scale: 0.95, weight: 0.08 },
        { key: 'aoe_o_coral_2', source: 'atlas', scale: 0.95, weight: 0.08 }
      ],
      spriteMap: OCEAN_SPRITE_MAP
    },

    crimson_mars: {
      id: 'crimson_mars',
      name: '赤红火星',
      subtitle: 'Crimson Regolith Frontier Basin',
      isOcean: false,
      isMars: true,
      seedDefault: 9103,
      heightAUrl: './assets/engine_v2/biomes/crimson_mars/height_a.webp',
      heightBUrl: './assets/engine_v2/biomes/crimson_mars/height_b.webp',
      textures: [
        {
          id: 'base_ground',
          url: './assets/engine_v2/biomes/crimson_mars/base_ground.webp',
          uvScale: 1.0,
          heightContrast: 0.48,
          bounceRgb: [0.673, 0.376, 0.248]
        },
        {
          id: 'rich_soil',
          url: './assets/engine_v2/biomes/crimson_mars/rich_soil.webp',
          uvScale: 1.15,
          heightContrast: 0.58,
          bounceRgb: [0.372, 0.226, 0.156]
        },
        {
          id: 'cliff_rock',
          url: './assets/engine_v2/biomes/crimson_mars/cliff_rock.webp',
          uvScale: 0.85,
          heightContrast: 0.94,
          bounceRgb: [0.495, 0.298, 0.211]
        },
        {
          id: 'shore_sand',
          url: './assets/engine_v2/biomes/crimson_mars/shore_sand.webp',
          uvScale: 1.05,
          heightContrast: 0.42,
          bounceRgb: [0.841, 0.639, 0.463]
        },
        {
          id: 'cobble_plaza',
          url: './assets/engine_v2/biomes/crimson_mars/cobble_plaza.webp',
          uvScale: 1.30,
          heightContrast: 0.86,
          bounceRgb: [0.532, 0.388, 0.299]
        },
        {
          id: 'farmland_furrow',
          url: './assets/engine_v2/biomes/crimson_mars/farmland_furrow.webp',
          uvScale: 1.25,
          heightContrast: 0.82,
          bounceRgb: [0.267, 0.245, 0.184]
        }
      ],
      lighting: {
        sunDir: [-0.62, -0.52, 0.58],
        sunColor: [1.0, 0.84, 0.68],
        ambientColor: [0.54, 0.38, 0.34],
        shadowColor: [0.24, 0.14, 0.16],
        shadowAlpha: 0.42,
        cliffTint: [0.94, 0.72, 0.58],
        fogColor: [0.76, 0.48, 0.36]
      },
      water: {
        level: 0.0,
        shallowColor: [0.32, 0.54, 0.58],
        deepColor: [0.11, 0.24, 0.32],
        foamColor: [0.90, 0.84, 0.78],
        causticColor: [0.64, 0.78, 0.76],
        extinction: 1.80,
        rippleSpeed: 0.92,
        opacity: 0.90
      },
      atmosphere: {
        cloudShadowAlpha: 0.11,
        godRayColor: [1.0, 0.76, 0.56],
        godRayAlpha: 0.15,
        moteColor: '#f5b890',
        skyBgHex: '#2c1712'
      },
      seasons: {
        spring: {
          id: 'spring',
          name: '春',
          groundBounceRgb: [0.64, 0.42, 0.30],
          sunTint: [1.00, 0.88, 0.74],
          ambientTint: [0.62, 0.44, 0.38],
          foliageTint: [0.88, 0.96, 0.78],
          snowAmount: 0.0,
          gradeSat: 1.02,
          gradeWarmth: 0.06
        },
        summer: {
          id: 'summer',
          name: '夏',
          groundBounceRgb: [0.68, 0.38, 0.25],
          sunTint: [1.00, 0.82, 0.64],
          ambientTint: [0.66, 0.40, 0.32],
          foliageTint: [0.96, 0.86, 0.68],
          snowAmount: 0.0,
          gradeSat: 1.10,
          gradeWarmth: 0.14
        },
        autumn: {
          id: 'autumn',
          name: '秋',
          groundBounceRgb: [0.62, 0.36, 0.26],
          sunTint: [0.98, 0.78, 0.60],
          ambientTint: [0.58, 0.36, 0.34],
          foliageTint: [0.94, 0.74, 0.56],
          snowAmount: 0.0,
          gradeSat: 1.04,
          gradeWarmth: 0.10
        },
        winter: {
          id: 'winter',
          name: '冬',
          groundBounceRgb: [0.76, 0.62, 0.56],
          sunTint: [0.94, 0.86, 0.82],
          ambientTint: [0.56, 0.48, 0.52],
          foliageTint: [0.84, 0.86, 0.84],
          snowAmount: 0.26,
          gradeSat: 0.86,
          gradeWarmth: -0.06
        }
      },
      dynamicBuildCatalog: [
        { id: 'mars_dwelling', name: '穹顶民居', role: 'house2', spriteKey: 'mars_dwelling', radius: 2.0, scale: 0.87, padMat: 'dirt' },
        { id: 'mars_habitat', name: '拓荒生态舱', role: 'villa', spriteKey: 'mars_habitat_dome', radius: 2.3, scale: 0.88, padMat: 'plaza' },
        { id: 'mars_bazaar', name: '星港集市', role: 'market', spriteKey: 'mars_bazaar', radius: 2.5, scale: 0.90, padMat: 'plaza' },
        { id: 'mars_windtower', name: '风能气塔', role: 'windmill', spriteKey: 'mars_windtower', radius: 2.1, scale: 0.88, padMat: 'dirt' },
        { id: 'mars_biodome', name: '生态培育穹顶', role: 'temple', spriteKey: 'mars_biodome', radius: 2.4, scale: 0.89, padMat: 'plaza' },
        { id: 'mars_watchtower', name: '赤漠哨塔', role: 'tower', spriteKey: 'mars_watchtower', radius: 2.0, scale: 0.88, padMat: 'plaza' }
      ],
      buildingAtlas: 'mars',
      buildingTint: 0xffffff,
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
        solar: 'clutter_mars_solar'
      },
      landmarkKeys: {
        ruins: 'clutter_mars_condenser',
        station: 'clutter_mars_solar',
        rover: 'clutter_mars_rover'
      },
      floraKeys: [
        { key: 'hero_mars_flora_1', source: 'atlas', scale: 1.00, weight: 0.40 },
        { key: 'hero_mars_flora_2', source: 'atlas', scale: 0.95, weight: 0.38 },
        { key: 'clutter_mars_boulders', source: 'atlas', scale: 0.92, weight: 0.22 }
      ],
      spriteMap: MARS_SPRITE_MAP
    }
  };

  // Backward-compatible alias so legacy references to BIOMES.abyssal_ocean keep working seamlessly.
  BIOMES.abyssal_ocean = BIOMES.pelagic_reef;

  var BIOME_LIST = [
    BIOMES.temperate_earth,
    BIOMES.pelagic_reef,
    BIOMES.crimson_mars
  ];

  function normalizeBiomeId(id) {
    if (!id) return 'temperate_earth';
    var raw = String(id).trim().toLowerCase();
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
    if (
      raw === 'temperate_earth' ||
      raw === 'temperate_land' ||
      raw === 'earth' ||
      raw === 'land' ||
      raw === 'temperate'
    ) {
      return 'temperate_earth';
    }
    return 'temperate_earth';
  }

  function getBiome(id) {
    var norm = normalizeBiomeId(id);
    if (Object.prototype.hasOwnProperty.call(BIOMES, norm)) {
      return BIOMES[norm];
    }
    return BIOMES.temperate_earth;
  }

  function listBiomes() {
    return BIOME_LIST.slice();
  }

  function normalizeSeasonId(seasonId) {
    if (!seasonId) return 'spring';
    var raw = String(seasonId).trim().toLowerCase();
    if (raw === 'spring' || raw === '春') return 'spring';
    if (raw === 'summer' || raw === '夏') return 'summer';
    if (raw === 'autumn' || raw === 'fall' || raw === '秋') return 'autumn';
    if (raw === 'winter' || raw === '冬') return 'winter';
    return 'spring';
  }

  function getSeasonProfile(biomeId, seasonId) {
    var biome = getBiome(biomeId);
    var sid = normalizeSeasonId(seasonId);
    var seasons = biome && biome.seasons ? biome.seasons : BIOMES.temperate_earth.seasons;
    return seasons[sid] || seasons.spring;
  }

  var REGISTRY = {
    ENGINE_V2_ASSETS: ENGINE_V2_ASSETS,
    BIOMES: BIOMES,
    SEASONS: SEASONS.slice(),
    HERO_PROPS_MANIFEST_URL: HERO_PROPS_MANIFEST_URL,
    normalizeBiomeId: normalizeBiomeId,
    getBiome: getBiome,
    listBiomes: listBiomes,
    getSeasonProfile: getSeasonProfile
  };

  global.STARFIRE_BIOME_REGISTRY = REGISTRY;
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = REGISTRY;
  }
})(typeof window !== 'undefined' ? window : globalThis);
