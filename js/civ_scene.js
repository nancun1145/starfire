// 星火 · 统一连贯文明演进 416×234 2.5D 像素视窗引擎（石器 → 青铜 → 铁器无缝原地演进）
// window.STARFIRE_CIV_SCENE (15 成员完整契约):
//   init, render, resize, enterZone, exitToOverview, getActiveZone, getZoneList,
//   spawnInteractiveHint, spawnInteractive, triggerZoneReveal, triggerEraTransition,
//   resetProgressionTracker, getProgressionState, getDebugInfo, CIV_LAYOUTS
(function () {
  'use strict';

  const WORLD_W = 416;
  const WORLD_H = 234;
  const DATA = window.STARFIRE_CIV_DATA;

  // 4×4 Bayer 有序抖动矩阵（严格用于点光源、灯塔旋转光束、水下光柱、渐进底图与时代溶解转场）
  const BAYER4 = [
    [ 0 / 16,  8 / 16,  2 / 16, 10 / 16],
    [12 / 16,  4 / 16, 14 / 16,  6 / 16],
    [ 3 / 16, 11 / 16,  1 / 16,  9 / 16],
    [15 / 16,  7 / 16, 13 / 16,  5 / 16]
  ];

  // =========================================================================
  // 1. 严格水下硬科幻纯净守卫表 & 全部三时代像素建筑精灵元数据
  // =========================================================================
  const OCEAN_SAFE_SPRITES = new Set([
    // Era 1 水栖建筑 / 通用礁石道具 / 水栖奇观
    'bld_ocean_hut', 'bld_ocean_longhouse', 'bld_ocean_granary',
    'bld_ocean_workshop', 'bld_ocean_stele', 'bld_ocean_smelter',
    'bld_ocean_tower', 'bld_ocean_mine', 'bld_ocean_pen',
    'bld_prop_kelp_rack', 'bld_ocean_basalt_blocks',
    'bld_wonder_ocean_s1', 'bld_wonder_ocean_s2',
    // Era 2 水栖建筑 / 通用金属货箱 / 水栖奇观
    'bld_b_ocean_house', 'bld_b_ocean_villa', 'bld_b_ocean_granary',
    'bld_b_ocean_foundry', 'bld_b_ocean_market', 'bld_b_ocean_wharf',
    'bld_b_ocean_library', 'bld_b_ocean_temple', 'bld_b_ocean_barracks',
    'bld_b_ocean_furnace',
    'bld_b_prop_ingots', 'bld_b_prop_crates',
    'bld_b_wonder_ocean_s1', 'bld_b_wonder_ocean_s2',
    // Era 3 水栖建筑 / 通用精钢齿轮 / 水栖奇观
    'bld_i_ocean_house', 'bld_i_ocean_insula', 'bld_i_ocean_turbine',
    'bld_i_ocean_silo', 'bld_i_ocean_furnace', 'bld_i_ocean_academy',
    'bld_i_ocean_observatory', 'bld_i_ocean_port', 'bld_i_ocean_fortress',
    'bld_i_ocean_boiler',
    'bld_i_prop_steel', 'bld_i_prop_gears',
    'bld_i_wonder_ocean_s1', 'bld_i_wonder_ocean_s2',
    // 全三时代水栖动态实体精灵
    'spr_bronze_sub_pod', 'spr_iron_sub_freighter', 'spr_ocean_convoy',
    'spr_reef_fish', 'spr_sea_prey', 'spr_jelly_glow',
    'spr_raider_ocean', 'spr_pest_urchin'
  ]);

  const PRELOAD_SPRITE_KEYS = [
    'spr_bird_flock', 'spr_bronze_galley', 'spr_bronze_sub_pod',
    'spr_caravan_cart', 'spr_deer_prey', 'spr_iron_carrack',
    'spr_iron_sub_freighter', 'spr_jelly_glow', 'spr_livestock_sheep',
    'spr_ocean_convoy', 'spr_pest_locust', 'spr_pest_urchin',
    'spr_raider_land', 'spr_raider_ocean', 'spr_reef_fish', 'spr_sea_prey'
  ];

  const BLD_SPRITE_META = {
    // Era 1 Land & Ocean
    bld_hut:                 { footInsetRatio: 0.09, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.36, doorOffY: 0.78 },
    bld_hut_plant:           { footInsetRatio: 0.08, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.42, doorOffY: 0.76 },
    bld_hut_fungi:           { footInsetRatio: 0.09, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 1, doorOffX: 0.64, doorOffY: 0.80 },
    bld_hut_avian:           { footInsetRatio: 0.07, shadowRxRatio: 0.36, shadowRyRatio: 0.13, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.56 },
    bld_longhouse:           { footInsetRatio: 0.10, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.65, doorOffY: 0.72 },
    bld_granary:             { footInsetRatio: 0.08, shadowRxRatio: 0.40, shadowRyRatio: 0.14, shadowYOff: 1, doorOffX: 0.56, doorOffY: 0.68 },
    bld_granary_fungi:       { footInsetRatio: 0.09, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.62, doorOffY: 0.78 },
    bld_shed:                { footInsetRatio: 0.10, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.52, doorOffY: 0.68 },
    bld_workshop:            { footInsetRatio: 0.10, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.68 },
    bld_sundial:             { footInsetRatio: 0.18, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.50, doorOffY: 0.50 },
    bld_totem:               { footInsetRatio: 0.07, shadowRxRatio: 0.32, shadowRyRatio: 0.12, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.45 },
    bld_kiln:                { footInsetRatio: 0.09, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.34, doorOffY: 0.78 },
    bld_watchtower:          { footInsetRatio: 0.07, shadowRxRatio: 0.36, shadowRyRatio: 0.13, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.24 },
    bld_mine_portal:         { footInsetRatio: 0.09, shadowRxRatio: 0.46, shadowRyRatio: 0.14, shadowYOff: 1, doorOffX: 0.56, doorOffY: 0.66 },
    bld_pasture:             { footInsetRatio: 0.12, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0, doorOffX: 0.50, doorOffY: 0.55 },
    bld_market:              { footInsetRatio: 0.10, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.64 },
    bld_ocean_hut:           { footInsetRatio: 0.09, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.36, doorOffY: 0.78 },
    bld_ocean_longhouse:     { footInsetRatio: 0.10, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.62, doorOffY: 0.76 },
    bld_ocean_granary:       { footInsetRatio: 0.09, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.30, doorOffY: 0.72 },
    bld_ocean_workshop:      { footInsetRatio: 0.10, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.18 },
    bld_ocean_stele:         { footInsetRatio: 0.09, shadowRxRatio: 0.36, shadowRyRatio: 0.13, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.42 },
    bld_ocean_smelter:       { footInsetRatio: 0.10, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.38, doorOffY: 0.78 },
    bld_ocean_tower:         { footInsetRatio: 0.07, shadowRxRatio: 0.34, shadowRyRatio: 0.12, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.12 },
    bld_ocean_mine:          { footInsetRatio: 0.10, shadowRxRatio: 0.46, shadowRyRatio: 0.14, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.64 },
    bld_ocean_pen:           { footInsetRatio: 0.11, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0, doorOffX: 0.50, doorOffY: 0.50 },
    bld_prop_logs:           { footInsetRatio: 0.12, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 0 },
    bld_prop_stones:         { footInsetRatio: 0.12, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 0 },
    bld_prop_kelp_rack:      { footInsetRatio: 0.12, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 0 },
    bld_wonder_land_s1:      { footInsetRatio: 0.11, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0 },
    bld_wonder_land_s2:      { footInsetRatio: 0.11, shadowRxRatio: 0.48, shadowRyRatio: 0.16, shadowYOff: 0 },
    bld_wonder_ocean_s1:     { footInsetRatio: 0.11, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0 },
    bld_wonder_ocean_s2:     { footInsetRatio: 0.11, shadowRxRatio: 0.48, shadowRyRatio: 0.16, shadowYOff: 0 },
    // Era 2 Land & Ocean
    bld_b_house:             { footInsetRatio: 0.04, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 1, doorOffX: 0.38, doorOffY: 0.74 },
    bld_b_villa:             { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.52, doorOffY: 0.72 },
    bld_b_granary:           { footInsetRatio: 0.07, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.48, doorOffY: 0.70 },
    bld_b_foundry:           { footInsetRatio: 0.04, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.58, doorOffY: 0.68 },
    bld_b_kiln:              { footInsetRatio: 0.04, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.30, doorOffY: 0.74 },
    bld_b_textile:           { footInsetRatio: 0.04, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.42, doorOffY: 0.72 },
    bld_b_market:            { footInsetRatio: 0.04, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.46, doorOffY: 0.68 },
    bld_b_bank:              { footInsetRatio: 0.04, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.44, doorOffY: 0.72 },
    bld_b_wharf:             { footInsetRatio: 0.11, shadowRxRatio: 0.44, shadowRyRatio: 0.14, shadowYOff: -1, doorOffX: 0.36, doorOffY: 0.68 },
    bld_b_library:           { footInsetRatio: 0.06, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.36, doorOffY: 0.72 },
    bld_b_theatre:           { footInsetRatio: 0.05, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.56 },
    bld_b_temple:            { footInsetRatio: 0.08, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.44 },
    bld_b_barracks:          { footInsetRatio: 0.09, shadowRxRatio: 0.44, shadowRyRatio: 0.14, shadowYOff: -1, doorOffX: 0.36, doorOffY: 0.76 },
    bld_b_wall:              { footInsetRatio: 0.05, shadowRxRatio: 0.34, shadowRyRatio: 0.13, shadowYOff: 0, doorOffX: 0.50, doorOffY: 0.34 },
    bld_b_mine:              { footInsetRatio: 0.05, shadowRxRatio: 0.46, shadowRyRatio: 0.14, shadowYOff: 0, doorOffX: 0.56, doorOffY: 0.66 },
    bld_b_furnace:           { footInsetRatio: 0.05, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.50, doorOffY: 0.80 },
    bld_b_ocean_house:       { footInsetRatio: 0.05, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.62, doorOffY: 0.72 },
    bld_b_ocean_villa:       { footInsetRatio: 0.05, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.50, doorOffY: 0.74 },
    bld_b_ocean_granary:     { footInsetRatio: 0.05, shadowRxRatio: 0.38, shadowRyRatio: 0.14, shadowYOff: 0, doorOffX: 0.50, doorOffY: 0.72 },
    bld_b_ocean_foundry:     { footInsetRatio: 0.06, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.34, doorOffY: 0.72 },
    bld_b_ocean_market:      { footInsetRatio: 0.05, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.50, doorOffY: 0.64 },
    bld_b_ocean_wharf:       { footInsetRatio: 0.06, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.50, doorOffY: 0.66 },
    bld_b_ocean_library:     { footInsetRatio: 0.05, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.50, doorOffY: 0.62 },
    bld_b_ocean_temple:      { footInsetRatio: 0.05, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.50, doorOffY: 0.34 },
    bld_b_ocean_barracks:    { footInsetRatio: 0.06, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.58, doorOffY: 0.78 },
    bld_b_ocean_furnace:     { footInsetRatio: 0.06, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.36, doorOffY: 0.78 },
    bld_b_prop_ingots:       { footInsetRatio: 0.06, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 0 },
    bld_b_prop_crates:       { footInsetRatio: 0.08, shadowRxRatio: 0.40, shadowRyRatio: 0.13, shadowYOff: -1 },
    bld_b_wonder_land_s1:    { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0 },
    bld_b_wonder_land_s2:    { footInsetRatio: 0.04, shadowRxRatio: 0.48, shadowRyRatio: 0.16, shadowYOff: 0 },
    bld_b_wonder_ocean_s1:   { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0 },
    bld_b_wonder_ocean_s2:   { footInsetRatio: 0.04, shadowRxRatio: 0.48, shadowRyRatio: 0.16, shadowYOff: 0 },
    // Era 3 Land & Ocean
    bld_i_house:             { footInsetRatio: 0.05, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 0, doorOffX: 0.36, doorOffY: 0.72 },
    bld_i_insula:            { footInsetRatio: 0.05, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.36, doorOffY: 0.68 },
    bld_i_watermill:         { footInsetRatio: 0.05, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.34, doorOffY: 0.72 },
    bld_i_silo:              { footInsetRatio: 0.05, shadowRxRatio: 0.38, shadowRyRatio: 0.14, shadowYOff: 0, doorOffX: 0.46, doorOffY: 0.78 },
    bld_i_iron_mine:         { footInsetRatio: 0.07, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 0, doorOffX: 0.48, doorOffY: 0.72 },
    bld_i_coal_mine:         { footInsetRatio: 0.08, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.42, doorOffY: 0.66 },
    bld_i_furnace:           { footInsetRatio: 0.05, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 0, doorOffX: 0.48, doorOffY: 0.80 },
    bld_i_cement:            { footInsetRatio: 0.07, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.48, doorOffY: 0.62 },
    bld_i_glass:             { footInsetRatio: 0.06, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.32, doorOffY: 0.70 },
    bld_i_academy:           { footInsetRatio: 0.07, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.40, doorOffY: 0.70 },
    bld_i_observatory:       { footInsetRatio: 0.06, shadowRxRatio: 0.38, shadowRyRatio: 0.14, shadowYOff: 0, doorOffX: 0.48, doorOffY: 0.80 },
    bld_i_mint:              { footInsetRatio: 0.05, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.42, doorOffY: 0.70 },
    bld_i_port:              { footInsetRatio: 0.07, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.46, doorOffY: 0.70 },
    bld_i_fortress:          { footInsetRatio: 0.07, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.44, doorOffY: 0.76 },
    bld_i_printing:          { footInsetRatio: 0.06, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.38, doorOffY: 0.72 },
    bld_i_boiler:            { footInsetRatio: 0.08, shadowRxRatio: 0.44, shadowRyRatio: 0.14, shadowYOff: -1, doorOffX: 0.36, doorOffY: 0.64 },
    bld_i_ocean_house:       { footInsetRatio: 0.05, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.74, doorOffY: 0.68 },
    bld_i_ocean_insula:      { footInsetRatio: 0.05, shadowRxRatio: 0.42, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.50, doorOffY: 0.78 },
    bld_i_ocean_turbine:     { footInsetRatio: 0.05, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.50, doorOffY: 0.30 },
    bld_i_ocean_silo:        { footInsetRatio: 0.05, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 0, doorOffX: 0.56, doorOffY: 0.68 },
    bld_i_ocean_furnace:     { footInsetRatio: 0.06, shadowRxRatio: 0.40, shadowRyRatio: 0.14, shadowYOff: 0, doorOffX: 0.46, doorOffY: 0.62 },
    bld_i_ocean_academy:     { footInsetRatio: 0.06, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.46, doorOffY: 0.54 },
    bld_i_ocean_observatory: { footInsetRatio: 0.06, shadowRxRatio: 0.36, shadowRyRatio: 0.14, shadowYOff: 0, doorOffX: 0.54, doorOffY: 0.18 },
    bld_i_ocean_port:        { footInsetRatio: 0.06, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.52, doorOffY: 0.68 },
    bld_i_ocean_fortress:    { footInsetRatio: 0.06, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0, doorOffX: 0.42, doorOffY: 0.74 },
    bld_i_ocean_boiler:      { footInsetRatio: 0.07, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.38, doorOffY: 0.72 },
    bld_i_prop_steel:        { footInsetRatio: 0.06, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 0 },
    bld_i_prop_gears:        { footInsetRatio: 0.07, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 0 },
    bld_i_wonder_land_s1:    { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0 },
    bld_i_wonder_land_s2:    { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0 },
    bld_i_wonder_ocean_s1:   { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0 },
    bld_i_wonder_ocean_s2:   { footInsetRatio: 0.04, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0 }
  };

  // =========================================================================
  // 2. 统一三时代精确坐标布局表 CIV_LAYOUTS
  // =========================================================================
  const FARM_PLOTS_SHARED = [
    { id: 'plot_1', row: 0, col: 0, x: 153, y: 43,  w: 49, h: 52, cx: 177, cy: 69 },
    { id: 'plot_2', row: 0, col: 1, x: 207, y: 43,  w: 49, h: 52, cx: 231, cy: 69 },
    { id: 'plot_3', row: 0, col: 2, x: 261, y: 43,  w: 50, h: 52, cx: 286, cy: 69 },
    { id: 'plot_4', row: 1, col: 0, x: 62,  y: 132, w: 78, h: 58, cx: 101, cy: 161 },
    { id: 'plot_5', row: 1, col: 1, x: 147, y: 132, w: 77, h: 58, cx: 185, cy: 161 },
    { id: 'plot_6', row: 1, col: 2, x: 229, y: 132, w: 81, h: 58, cx: 269, cy: 161 }
  ];

  const CIV_LAYOUTS = {
    W: WORLD_W,
    H: WORLD_H,
    overviewZones: {
      center:   { x: 208, y: 118, r: 38 },
      industry: { x: 96,  y: 68,  r: 36 },
      river:    { x: 322, y: 166, r: 36 },
      quarry:   { x: 322, y: 68,  r: 36 },
      farm:     { x: 96,  y: 166, r: 36 },
      academy:  { x: 342, y: 54,  r: 36 }
    },
    overview: {
      1: {
        land: {
          centerPos: [208, 118],
          zones: {
            center:   { id: 'center', x: 208, y: 120, r: 42, badge: [208, 156], wonderPos: [208, 76], hutSlots: [[160, 102], [256, 102], [150, 134], [268, 130], [184, 166], [238, 164]], libraryPos: [242, 82], culturePos: [272, 92], workshopPos: [134, 120], smelterPos: [282, 116], marketPos: [168, 148], shedPos: [148, 92] },
            industry: { id: 'industry', x: 94, y: 68, r: 38, badge: [94, 96], lumberSlots: [[108, 80], [134, 80], [122, 66]], weaverPos: [68, 74] },
            farm:     { id: 'farm', x: 96, y: 168, r: 38, badge: [96, 198], soilBounds: [14, 142, 162, 220], granaryPos: [44, 148], pasturePos: [150, 186] },
            quarry:   { id: 'quarry', x: 322, y: 68, r: 38, badge: [322, 96], minePos: [358, 66], stoneSlots: [[292, 80], [312, 84], [282, 70]], oreGlints: [[336, 56], [366, 38], [364, 72]] },
            river:    { id: 'river', x: 322, y: 164, r: 38, badge: [322, 196], fortressPos: [290, 140], campPos: [324, 150], pasturePos: [358, 134] },
            academy:  { id: 'academy', x: 208, y: 36, r: 28, badge: [208, 20], hidden: true }
          },
          roads: {
            industry: [[208, 120], [166, 104], [132, 94], [96, 76]],
            farm:     [[208, 120], [192, 152], [158, 170], [112, 168]],
            quarry:   [[208, 120], [250, 104], [288, 90], [320, 74]],
            river:    [[208, 120], [256, 122], [298, 122], [322, 156]]
          }
        },
        ocean: {
          centerPos: [208, 116],
          zones: {
            center:   { id: 'center', x: 208, y: 120, r: 42, badge: [208, 156], wonderPos: [208, 76], hutSlots: [[160, 102], [256, 102], [150, 134], [268, 130], [184, 166], [238, 164]], libraryPos: [242, 82], culturePos: [272, 92], workshopPos: [134, 120], smelterPos: [282, 116], marketPos: [168, 148], shedPos: [148, 92] },
            industry: { id: 'industry', x: 94, y: 68, r: 38, badge: [94, 96], lumberSlots: [[108, 80], [134, 80], [122, 66]], weaverPos: [68, 74] },
            farm:     { id: 'farm', x: 96, y: 168, r: 38, badge: [96, 198], soilBounds: [12, 142, 166, 220], granaryPos: [44, 148], pasturePos: [150, 186] },
            quarry:   { id: 'quarry', x: 322, y: 68, r: 38, badge: [322, 96], minePos: [358, 66], stoneSlots: [[292, 80], [312, 84], [282, 70]], oreGlints: [[336, 56], [366, 36], [366, 72]] },
            river:    { id: 'river', x: 322, y: 164, r: 38, badge: [322, 196], fortressPos: [290, 142], campPos: [324, 152], pasturePos: [358, 138] },
            academy:  { id: 'academy', x: 208, y: 36, r: 28, badge: [208, 20], hidden: true }
          },
          roads: {
            industry: [[208, 120], [164, 102], [126, 90], [94, 74]],
            farm:     [[208, 120], [188, 152], [152, 168], [108, 164]],
            quarry:   [[208, 120], [250, 102], [286, 88], [320, 74]],
            river:    [[208, 120], [258, 124], [298, 124], [322, 156]]
          }
        }
      },
      2: {
        land: {
          centerPos: [208, 118],
          zones: {
            center:   { id: 'center', x: 208, y: 116, r: 42, badge: [208, 156], wonderPos: [208, 86], stoneWonderPos: [164, 92], libraryPos: [176, 84], templePos: [244, 84], bankPos: [158, 116], marketPos: [258, 116], culturePos: [208, 144], hutSlots: [[180, 106], [236, 106], [178, 134], [238, 134], [154, 138], [262, 138]] },
            industry: { id: 'industry', x: 100, y: 56, r: 38, badge: [98, 96], smelterPos: [100, 48], workshopPos: [130, 56], weaverPos: [68, 56], lumberPos: [100, 36], ingotsPos: [102, 70] },
            farm:     { id: 'farm', x: 94, y: 170, r: 38, badge: [94, 200], granaryPos: [38, 152], pasturePos: [154, 184], fieldBounds: [14, 144, 154, 222] },
            quarry:   { id: 'quarry', x: 320, y: 68, r: 38, badge: [320, 96], minePos: [358, 66], quarryPos: [308, 78], wallPos: [274, 86], oreGlints: [[306, 44], [342, 54], [382, 52]] },
            river:    { id: 'river', x: 320, y: 166, r: 38, badge: [320, 198], wharfPos: [314, 168], fortressPos: [354, 140], cratesPos: [290, 174], shipPath: [[408, 144], [364, 162], [336, 188], [292, 218]] },
            academy:  { id: 'academy', x: 208, y: 34, r: 28, badge: [208, 20], hidden: true }
          },
          roads: {
            industry: [[208, 118], [166, 98], [132, 78], [100, 62]],
            farm:     [[208, 118], [174, 134], [140, 154], [100, 168]],
            quarry:   [[208, 118], [250, 102], [286, 86], [320, 74]],
            river:    [[208, 118], [248, 136], [284, 154], [312, 168]]
          }
        },
        ocean: {
          centerPos: [208, 116],
          zones: {
            center:   { id: 'center', x: 208, y: 116, r: 42, badge: [208, 156], wonderPos: [208, 86], stoneWonderPos: [164, 92], libraryPos: [176, 84], templePos: [244, 84], bankPos: [158, 116], marketPos: [258, 116], culturePos: [208, 144], hutSlots: [[180, 106], [236, 106], [178, 134], [238, 134], [154, 138], [262, 138]] },
            industry: { id: 'industry', x: 96, y: 62, r: 38, badge: [96, 96], smelterPos: [96, 56], workshopPos: [128, 60], weaverPos: [66, 68], lumberPos: [104, 44], ingotsPos: [104, 76] },
            farm:     { id: 'farm', x: 94, y: 170, r: 38, badge: [94, 200], granaryPos: [38, 152], pasturePos: [152, 184], fieldBounds: [14, 146, 160, 218] },
            quarry:   { id: 'quarry', x: 320, y: 68, r: 38, badge: [320, 96], minePos: [358, 66], quarryPos: [308, 78], wallPos: [274, 86], oreGlints: [[306, 44], [342, 54], [382, 52]] },
            river:    { id: 'river', x: 320, y: 166, r: 38, badge: [320, 198], wharfPos: [312, 174], fortressPos: [350, 148], cratesPos: [286, 182], shipPath: [[406, 146], [362, 166], [338, 196], [296, 222]] },
            academy:  { id: 'academy', x: 208, y: 34, r: 28, badge: [208, 20], hidden: true }
          },
          roads: {
            industry: [[208, 118], [164, 98], [128, 80], [98, 68]],
            farm:     [[208, 118], [174, 134], [138, 156], [100, 170]],
            quarry:   [[208, 118], [250, 102], [286, 86], [320, 74]],
            river:    [[208, 118], [248, 138], [282, 160], [308, 176]]
          }
        }
      },
      3: {
        land: {
          centerPos: [208, 118],
          zones: {
            center:   { id: 'center', x: 208, y: 118, r: 42, badge: [208, 158], wonderPos: [208, 88], stoneWonderPos: [158, 96], bronzeWonderPos: [258, 96], bankPos: [256, 118], boilerPos: [158, 118], marketPos: [252, 140], culturePos: [164, 140], hutSlots: [[182, 108], [234, 108], [182, 138], [234, 138]] },
            industry: { id: 'industry', x: 96, y: 58, r: 38, badge: [96, 98], smelterPos: [104, 54], workshopPos: [72, 72], glassPos: [134, 62], boilerPos: [68, 48], steelPos: [112, 72] },
            farm:     { id: 'farm', x: 92, y: 174, r: 38, badge: [92, 200], granaryPos: [36, 150], watermillPos: [150, 182], fieldBounds: [12, 144, 154, 222] },
            quarry:   { id: 'quarry', x: 208, y: 36, r: 30, badge: [208, 20], minePos: [184, 44], coalMinePos: [232, 44], quarryPos: [208, 48], oreGlints: [[174, 34], [242, 34]] },
            academy:  { id: 'academy', x: 344, y: 46, r: 38, badge: [344, 86], academyPos: [344, 46], observatoryPos: [386, 52], printingPos: [302, 46], gearsPos: [348, 62] },
            river:    { id: 'river', x: 320, y: 170, r: 38, badge: [320, 200], fortressPos: [358, 134], wharfPos: [314, 178], campPos: [264, 172], shipPath: [[408, 154], [362, 182], [326, 208], [274, 224]] }
          },
          roads: {
            industry: [[208, 118], [166, 98], [132, 78], [98, 62]],
            farm:     [[208, 118], [174, 136], [140, 154], [98, 168]],
            quarry:   [[208, 118], [208, 86], [208, 60], [208, 42]],
            academy:  [[208, 118], [254, 100], [296, 80], [340, 56]],
            river:    [[208, 118], [248, 138], [284, 154], [312, 174]]
          }
        },
        ocean: {
          centerPos: [208, 116],
          zones: {
            center:   { id: 'center', x: 208, y: 118, r: 42, badge: [208, 158], wonderPos: [208, 88], stoneWonderPos: [158, 96], bronzeWonderPos: [258, 96], bankPos: [256, 118], boilerPos: [158, 118], marketPos: [252, 140], culturePos: [164, 140], hutSlots: [[182, 108], [234, 108], [182, 138], [234, 138]] },
            industry: { id: 'industry', x: 94, y: 66, r: 38, badge: [94, 98], smelterPos: [96, 62], workshopPos: [68, 76], glassPos: [128, 72], boilerPos: [72, 48], steelPos: [100, 82] },
            farm:     { id: 'farm', x: 92, y: 174, r: 38, badge: [92, 200], granaryPos: [38, 150], watermillPos: [150, 180], fieldBounds: [22, 142, 156, 212] },
            quarry:   { id: 'quarry', x: 208, y: 36, r: 30, badge: [208, 20], minePos: [184, 42], coalMinePos: [232, 42], quarryPos: [208, 46], oreGlints: [[174, 32], [242, 32]] },
            academy:  { id: 'academy', x: 326, y: 62, r: 38, badge: [326, 94], academyPos: [324, 58], observatoryPos: [346, 62], printingPos: [302, 60], gearsPos: [326, 74] },
            river:    { id: 'river', x: 322, y: 172, r: 38, badge: [322, 200], fortressPos: [342, 166], wharfPos: [306, 182], campPos: [276, 164], shipPath: [[406, 150], [366, 182], [328, 210], [278, 224]] }
          },
          roads: {
            industry: [[208, 116], [166, 98], [132, 80], [100, 66]],
            farm:     [[208, 116], [174, 136], [138, 156], [98, 168]],
            quarry:   [[208, 116], [208, 84], [208, 56], [208, 40]],
            academy:  [[208, 116], [250, 98], [288, 80], [326, 64]],
            river:    [[208, 116], [248, 138], [284, 156], [312, 174]]
          }
        }
      }
    },

    // Sub-scene layouts across all 3 eras (Land & Ocean)
    sub: {
      center_1: {
        centerPos: [208, 114],
        wonderPos: [208, 66],
        anvilPos: [80, 174],
        marketPos: [146, 188],
        libraryPos: [336, 56],
        smelterPos: [298, 166],
        shedPos: [66, 70],
        patrolRoad: [356, 186],
        hutSlots: [[134, 72], [274, 74], [98, 122], [320, 116], [152, 114], [264, 116], [196, 192], [244, 188]],
        workerZone: [96, 64, 324, 182],
        raidPos: [336, 168],
        guardPatrol: [[352, 184], [312, 194], [280, 198], [344, 202]]
      },
      center_2_land: {
        centerPos: [208, 118],
        wonderPos: [208, 66],
        stoneWonderPos: [84, 68],
        templePos: [338, 72],
        bankPos: [84, 126],
        marketPos: [332, 138],
        culturePos: [208, 206],
        libraryAltPos: [374, 108],
        hutSlots: [[148, 104], [268, 104], [146, 168], [270, 168], [372, 174]],
        workerZone: [116, 86, 300, 174],
        raidPos: [334, 184],
        guardPatrol: [[336, 184], [304, 194], [278, 206], [356, 206]]
      },
      center_2_ocean: {
        centerPos: [208, 118],
        wonderPos: [208, 66],
        stoneWonderPos: [70, 74],
        templePos: [340, 70],
        bankPos: [102, 122],
        marketPos: [318, 142],
        culturePos: [208, 198],
        libraryAltPos: [76, 178],
        hutSlots: [[150, 104], [266, 104], [146, 168], [270, 168], [370, 164]],
        workerZone: [120, 88, 296, 168],
        raidPos: [334, 184],
        guardPatrol: [[334, 184], [302, 196], [276, 206], [356, 204]]
      },
      center_3_land: {
        centerPos: [208, 120],
        wonderPos: [208, 60],
        stoneWonderPos: [74, 68],
        bronzeWonderPos: [370, 176],
        bankPos: [337, 70],
        westPadPos: [84, 128],
        eastPadPos: [332, 138],
        culturePos: [208, 210],
        hutSlots: [[142, 94], [274, 94], [140, 168], [276, 164], [374, 108]],
        workerZone: [118, 86, 298, 174],
        raidPos: [334, 184],
        guardPatrol: [[336, 184], [304, 194], [278, 206], [358, 206]]
      },
      center_3_ocean: {
        centerPos: [208, 120],
        wonderPos: [208, 62],
        stoneWonderPos: [64, 74],
        bronzeWonderPos: [78, 180],
        bankPos: [339, 68],
        westPadPos: [104, 124],
        eastPadPos: [314, 132],
        culturePos: [208, 206],
        hutSlots: [[142, 88], [274, 88], [142, 168], [274, 168], [368, 134]],
        workerZone: [122, 88, 294, 170],
        raidPos: [334, 184],
        guardPatrol: [[334, 184], [302, 196], [276, 206], [356, 204]]
      },

      farm_all: {
        storagePad: { x: 102, y: 64, footY: 78, r: 30, steps: [102, 95] },
        sluicePad:  { x: 355, y: 115, footY: 126, r: 30 },
        pasturePos: [388, 178],
        cropPlots: FARM_PLOTS_SHARED,
        canalPath: [[316, 0], [340, 32], [358, 66], [356, 115], [352, 152], [332, 190], [282, 234]],
        workerZone: [72, 66, 324, 172]
      },

      industry_1: {
        harvestTrees: [
          { id: 'tree_ul',  label: '古橡巨木', oceanLabel: '巨藻丛', x: 92,  y: 66, r: 34 },
          { id: 'tree_top', label: '盘根老树', oceanLabel: '珊瑚林', x: 218, y: 60, r: 34 },
          { id: 'tree_ur',  label: '松柏古林', oceanLabel: '巨藻丛', x: 344, y: 74, r: 34 }
        ],
        timberYard: { x: 148, y: 146, r: 32 },
        lumberSlots: [[114, 158], [154, 146], [186, 162], [148, 174]],
        workshopPos: [152, 148],
        weaverPos: [258, 132],
        smelterPos: [314, 134],
        forageNode: { x: 306, y: 174, r: 30 },
        workerZone: [102, 88, 314, 168],
        raidPos: [220, 148]
      },
      industry_2_land: {
        lumberPos: [104, 76],
        furnacePos: [208, 78],
        cratePos: [312, 76],
        smelterPos: [104, 136],
        anvilPos: [208, 128],
        workshopPos: [312, 136],
        weaverPos: [104, 200],
        ingotSlots: [[208, 198], [312, 198], [208, 136]],
        workerZone: [112, 72, 304, 192],
        raidPos: [208, 144]
      },
      industry_2_ocean: {
        lumberPos: [128, 114],
        smelterPos: [132, 122],
        furnacePos: [222, 92],
        cratePos: [314, 116],
        workshopPos: [312, 124],
        weaverPos: [112, 182],
        ingotSlots: [[234, 178], [316, 180]],
        workerZone: [130, 96, 294, 172],
        raidPos: [212, 138]
      },
      industry_3_land: {
        ironVein: { x: 102, y: 56, r: 30, glints: [[68, 62], [96, 54], [122, 46], [138, 40]] },
        coalVein: { x: 230, y: 52, r: 32, glints: [[194, 58], [224, 50], [254, 42], [276, 32]] },
        ironMinePos: [66, 98],
        coalMinePos: [320, 94],
        workshopPos: [113, 146],
        smelterPos: [213, 150],
        glassPos: [315, 144],
        boilerPos: [142, 192],
        steelPropAltPos: [315, 144],
        gearsPropPos: [286, 192],
        raidPos: [210, 166],
        workerZone: [120, 140, 312, 192]
      },
      industry_3_ocean: {
        ironVein: { x: 82, y: 52, r: 30, glints: [[52, 58], [78, 50], [102, 42], [116, 36]] },
        coalVein: { x: 222, y: 48, r: 32, glints: [[188, 52], [216, 46], [244, 40], [262, 34]] },
        ironMinePos: [66, 88],
        coalMinePos: [324, 88],
        workshopPos: [110, 144],
        smelterPos: [210, 152],
        glassPos: [314, 144],
        boilerPos: [142, 190],
        steelPropAltPos: [314, 144],
        gearsPropPos: [296, 190],
        raidPos: [210, 168],
        workerZone: [116, 134, 310, 188]
      },

      quarry_1: {
        flintVein: { x: 84, y: 68, r: 32 },
        copperVein: { x: 222, y: 62, r: 32, oreGlints: [[224, 32], [218, 62], [254, 48], [196, 72], [274, 34]] },
        mineShaft: { x: 344, y: 84, r: 34 },
        stonePad: { x: 96, y: 164, r: 32 },
        stoneSlots: [[74, 162], [116, 160], [95, 184], [126, 184]],
        workerZone: [72, 124, 338, 178],
        raidPos: [232, 160]
      },
      quarry_23_land: {
        vein1: { x: 80, y: 62, r: 30, glints: [[48, 72], [74, 62], [96, 50], [108, 44]] },
        vein2: { x: 226, y: 56, r: 30, glints: [[196, 68], [224, 56], [254, 42], [276, 30]] },
        minePos: [342, 96],
        leftPadPos: [98, 174],
        midStonePos: [192, 170],
        wallPos: [304, 160],
        wallPos2: [352, 154],
        raidPos: [216, 154],
        workerZone: [76, 128, 336, 176]
      },
      quarry_23_ocean: {
        vein1: { x: 80, y: 62, r: 30, glints: [[48, 72], [74, 62], [96, 50], [108, 44]] },
        vein2: { x: 226, y: 56, r: 30, glints: [[196, 68], [224, 56], [254, 42], [276, 30]] },
        minePos: [342, 96],
        leftPadPos: [101, 178],
        midStonePos: [194, 170],
        wallPos: [308, 160],
        wallPos2: [356, 154],
        raidPos: [216, 154],
        workerZone: [76, 128, 336, 176]
      },

      river_1: {
        fishEddy: { x: 126, y: 154, r: 36 },
        fortressPos: [102, 48],
        pasturePos: [336, 134],
        huntingMeadow: { x: 296, y: 98, r: 36 },
        huntingCampPos: [362, 54],
        signpostPos: { x: 368, y: 194, r: 30 },
        preySpawns: [[232, 92], [284, 76], [254, 138], [296, 98]],
        workerZone: [144, 68, 332, 174],
        raidPos: [262, 128]
      },
      river_2_land: {
        wharfPos: [236, 106],
        spyPos: [298, 82],
        fortressPos: [122, 114],
        warehousePos: [176, 84],
        crateSlots: [[150, 146], [102, 142], [268, 98]],
        dockPoint: [290, 174],
        shipPath: [[412, 128], [358, 156], [312, 184], [244, 206], [164, 226]],
        workerZone: [96, 68, 296, 136],
        raidPos: [212, 112]
      },
      river_2_ocean: {
        wharfPos: [232, 104],
        spyPos: [276, 84],
        fortressPos: [112, 112],
        warehousePos: [172, 82],
        crateSlots: [[138, 124], [166, 134], [176, 100]],
        dockPoint: [274, 174],
        shipPath: [[408, 120], [346, 148], [284, 176], [218, 204], [116, 222]],
        workerZone: [136, 94, 266, 132],
        raidPos: [208, 120]
      },
      river_3_land: {
        fortressPos: [106, 64],
        wharfPos: [144, 168],
        campPos: [224, 106],
        depotPos: [256, 86],
        cratePos: [268, 126],
        provincePos: [364, 186],
        dockPoint: [122, 196],
        shipPath: [[18, 184], [78, 204], [148, 208], [218, 218], [248, 224]],
        workerZone: [184, 78, 294, 136],
        raidPos: [252, 116]
      },
      river_3_ocean: {
        fortressPos: [108, 68],
        wharfPos: [130, 144],
        campPos: [284, 92],
        provincePos: [364, 186],
        dockPoint: [146, 194],
        shipPath: [[20, 184], [88, 198], [156, 202], [220, 216], [254, 224]],
        workerZone: [172, 92, 288, 144],
        raidPos: [262, 136]
      },

      academy_land: {
        centerPos: [208, 122],
        academyPos: [208, 63],
        observatoryPos: [336, 68],
        printingPos: [86, 134],
        gearsPos: [333, 136],
        workerZone: [108, 76, 316, 162],
        raidPos: [208, 128]
      },
      academy_ocean: {
        centerPos: [208, 130],
        academyPos: [114, 108],
        observatoryPos: [304, 104],
        printingPos: [118, 178],
        gearsPos: [298, 178],
        workerZone: [124, 102, 292, 172],
        raidPos: [208, 130]
      }
    }
  };

  // =========================================================================
  // 3. 引擎画布、相机、导航、时代转场快照与动态模拟状态
  // =========================================================================
  let displayCanvas = null;
  let displayCtx = null;
  let worldCanvas = null;
  let worldCtx = null;
  let subCanvas = null;
  let subCtx = null;
  let maskCanvas = null;
  let maskCtx = null;
  let maskImageData = null;
  let maskBuf = null;
  let eraSnapCanvas = null;
  let eraSnapCtx = null;
  let eraNewCanvas = null;
  let eraNewCtx = null;
  let eraMixCanvas = null;
  let eraMixCtx = null;
  let callbacks = {};

  let activeZone = 'overview';
  let lastState = null;
  let lastView = null;
  let lastBgKey = '';
  let lastBgDedicated = false;
  let lastBgComposited = false;
  let lastBaseKey = '';
  let lastRenderedEra = 0;
  let lastRenderedOrigin = '';
  let lastRenderedBuildingSprites = [];
  let lastRenderedActorSprites = [];
  let activeSpriteTracker = null;
  let activeActorTracker = null;

  const cam = {
    u: WORLD_W * 0.5,
    v: WORLD_H * 0.5,
    zoom: 1.0,
    minZoom: 1.0,
    maxZoom: 2.25
  };
  let dragState = { active: false, moved: false, startX: 0, startY: 0, lastX: 0, lastY: 0 };

  const DIVE_ZOOM = 2.35;
  const nav = {
    mode: 'idle',
    prog: 1,
    dur: 0.48,
    fromZone: 'overview',
    toZone: 'overview',
    zoneX: 208,
    zoneY: 118,
    savedCam: { u: 208, v: 117, zoom: 1.0 }
  };

  // 时代原地晋升 1.35 秒 4×4 Bayer 径向黄金/精钢像素溶解转场
  const eraTrans = {
    active: false,
    prog: 1,
    dur: 1.35,
    fromEra: 1,
    toEra: 2,
    hasSnap: false
  };

  let pointerWorld = { x: -999, y: -999, inside: false, clientX: -999, clientY: -999 };
  let hoveredTarget = null;
  let lastHoverKey = '';

  const imgCache = {};
  const mapPixelCache = {};
  const progCanvasCache = {};
  let progScratchCanvas = null;
  let progScratchCtx = null;
  let prevProgressionFlags = {};
  let prevProgressionOrigin = '';

  const floatingHints = [];
  const fxParticles = [];
  const workParticles = [];
  const workGlows = [];
  const weatherParticles = [];
  for (let i = 0; i < 48; i++) {
    weatherParticles.push({
      x: Math.random() * WORLD_W,
      y: Math.random() * WORLD_H,
      vx: -6 + Math.random() * 12,
      vy: 14 + Math.random() * 24,
      phase: Math.random() * Math.PI * 2,
      size: Math.random() < 0.35 ? 2 : 1
    });
  }

  const sceneSim = {
    farmPlots: FARM_PLOTS_SHARED.map((p, idx) => ({
      id: p.id,
      growth: [0.95, 0.78, 0.92, 0.96, 0.68, 0.54][idx % 6],
      harvestFlash: 0
    })),
    farmPest: { active: false, plotIdx: 0, timer: 0, cooldown: 16 },
    canalSplash: 0,
    granaryFlash: 0,
    millFlash: 0,
    wonderPulse: 0,
    centerFlash: 0,
    marketFlash: 0,
    taxFlash: 0,
    festivalFlash: 0,
    craftFlash: 0,
    smelterFlare: 0,
    masonryFlash: 0,
    oreFlash: 0,
    drillFlash: 0,
    wharfFlash: 0,
    spyFlash: 0,
    obsFlash: 0,
    academyFlash: 0,
    pressFlash: 0,
    pastureFlash: 0,
    raidHitFlash: 0,
    forestTreeShake: [0, 0, 0],
    riverPrey: { active: true, x: 254, y: 124, tx: 284, ty: 82, flipX: false, life: 22, cooldown: 0, moveTimer: 2 },
    riverFishJump: { active: false, t: 0, x: 126, y: 154, nextIn: 3.0 },
    ships: [
      { u: 0.42, dir: 1, pause: 0, boost: 0, seed: 0.4, x: 260, y: 196, flipX: false },
      { u: 0.80, dir: -1, pause: 0, boost: 0, seed: 2.3, x: 204, y: 212, flipX: true }
    ],
    convoys: [
      { route: 'river', u: 0.28, dir: 1, speed: 0.085, seed: 0.6 },
      { route: 'industry', u: 0.68, dir: -1, speed: 0.072, seed: 2.1 }
    ],
    wildlife: [
      { kind: 'bird',  x: 64,  y: 34,  vx: 13.0, baseY: 34,  amp: 5, freq: 1.4, seed: 0.3 },
      { kind: 'bird',  x: 254, y: 28,  vx: -11.2, baseY: 28, amp: 4, freq: 1.7, seed: 2.1 },
      { kind: 'fish',  x: 88,  y: 56,  vx: 10.5, baseY: 56,  amp: 6, freq: 1.2, seed: 0.8 },
      { kind: 'fish',  x: 310, y: 126, vx: -9.5, baseY: 126, amp: 7, freq: 1.0, seed: 2.6 },
      { kind: 'jelly', x: 174, y: 84,  vx: 4.2,  baseY: 84,  amp: 8, freq: 0.85, seed: 1.5 },
      { kind: 'jelly', x: 346, y: 66,  vx: -3.8, baseY: 66,  amp: 7, freq: 0.92, seed: 3.4 }
    ]
  };

  const overviewVillagers = [];
  let lastOverviewRouteSig = '';
  const subVillagers = { center: [], industry: [], farm: [], quarry: [], river: [], academy: [] };
  let villagerIdSeq = 1;

  // =========================================================================
  // 4. 基础工具、连续四季余弦插值、时代底图映射与 4×4 Bayer 渐进合成器
  // =========================================================================
  function clamp01(v) { return v < 0 ? 0 : (v > 1 ? 1 : v); }
  function easeInCubic(t) { return t * t * t; }
  function easeOutCubic(t) { return 1 - Math.pow(1 - t, 3); }
  function easeInOutQuad(t) { return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2; }

  function getEra(state, viewData) {
    const raw = (state && state.era) || (viewData && viewData.era) || 1;
    return Math.max(1, Math.min(3, Math.floor(raw)));
  }

  function isZoneOpen(zoneId, state) {
    if (!zoneId || zoneId === 'overview') return true;
    if (DATA && DATA.isZoneUnlocked) return DATA.isZoneUnlocked(zoneId, state);
    if (zoneId === 'center' || zoneId === 'industry') return true;
    const techs = (state && state.techs) || {};
    if (zoneId === 'river') return !!techs.club;
    if (zoneId === 'quarry') return !!techs.bone_tools;
    if (zoneId === 'farm') return !!techs.farming;
    if (zoneId === 'academy') return !!techs.imperial_academy;
    return false;
  }

  function getFarmActivePlots(state) {
    const techs = (state && state.techs) || {};
    const b = (state && state.buildings) || {};
    if (!techs.farming && (b.farm || 0) <= 0) return 0;
    return Math.min(6, Math.max(1, (techs.farming ? 1 : 0) + (b.farm || 0)));
  }

  function getIntegratedProvinceCount(state, viewData) {
    const nbs = (viewData && viewData.neighbors) || (state && state.neighbors) || {};
    let n = 0;
    for (const k of Object.keys(nbs)) {
      const st = nbs[k] && nbs[k].status;
      if (st === 'occupied' || st === 'annexed' || st === 'purchased') n++;
    }
    return n;
  }

  // 连续平滑 C¹ 余弦四季权重（0.0 → 4.0，春夏秋冬平滑过渡，零突兀昼夜切黑！）
  function computeSeasonWeights(viewData) {
    let sp = 0.5;
    if (viewData && Number.isFinite(Number(viewData.seasonProgress))) {
      sp = (((Number(viewData.seasonProgress) % 4) + 4) % 4);
    } else if (viewData && viewData.season && viewData.season.id) {
      const m = { spring: 0.5, summer: 1.5, autumn: 2.5, winter: 3.5 };
      sp = m[viewData.season.id] !== undefined ? m[viewData.season.id] : 0.5;
    }
    const bell = (center) => {
      let d = Math.abs(sp - center);
      if (d > 2) d = 4 - d;
      return d >= 1 ? 0 : 0.5 * (1 + Math.cos(Math.PI * d));
    };
    const spring = bell(0.5);
    const summer = bell(1.5);
    const autumn = bell(2.5);
    const winter = bell(3.5);
    const warmGlow = clamp01(winter * 1.0 + autumn * 0.32);
    return { progress: sp, spring, summer, autumn, winter, warmGlow, cozyGlow: warmGlow, lanternGlow: warmGlow };
  }

  function getImageByKey(key) {
    if (!key) return null;
    const manifest = window.STARFIRE_ASSET_PATHS || {};
    const url = manifest[key];
    if (!url) return null;
    const cached = imgCache[key];
    if (cached && cached._manifestUrl === url) return cached;
    const img = new Image();
    img._manifestUrl = url;
    img.src = url;
    imgCache[key] = img;
    delete mapPixelCache[key];
    return img;
  }

  function isImgReady(img) {
    return !!(img && img.complete && img.naturalWidth > 0);
  }

  function getOverviewLayout(era, profile) {
    const e = Math.max(1, Math.min(3, era || 1));
    const side = (profile && profile.isAquatic) ? 'ocean' : 'land';
    return CIV_LAYOUTS.overview[e][side];
  }

  function getSubLayout(zoneId, era, isOcean) {
    const e = Math.max(1, Math.min(3, era || 1));
    if (zoneId === 'center') {
      if (e === 1) return CIV_LAYOUTS.sub.center_1;
      if (e === 2) return isOcean ? CIV_LAYOUTS.sub.center_2_ocean : CIV_LAYOUTS.sub.center_2_land;
      return isOcean ? CIV_LAYOUTS.sub.center_3_ocean : CIV_LAYOUTS.sub.center_3_land;
    }
    if (zoneId === 'farm') return CIV_LAYOUTS.sub.farm_all;
    if (zoneId === 'industry') {
      if (e === 1) return CIV_LAYOUTS.sub.industry_1;
      if (e === 2) return isOcean ? CIV_LAYOUTS.sub.industry_2_ocean : CIV_LAYOUTS.sub.industry_2_land;
      return isOcean ? CIV_LAYOUTS.sub.industry_3_ocean : CIV_LAYOUTS.sub.industry_3_land;
    }
    if (zoneId === 'quarry') {
      if (e === 1) return CIV_LAYOUTS.sub.quarry_1;
      return isOcean ? CIV_LAYOUTS.sub.quarry_23_ocean : CIV_LAYOUTS.sub.quarry_23_land;
    }
    if (zoneId === 'river') {
      if (e === 1) return CIV_LAYOUTS.sub.river_1;
      if (e === 2) return isOcean ? CIV_LAYOUTS.sub.river_2_ocean : CIV_LAYOUTS.sub.river_2_land;
      return isOcean ? CIV_LAYOUTS.sub.river_3_ocean : CIV_LAYOUTS.sub.river_3_land;
    }
    if (zoneId === 'academy') {
      return isOcean ? CIV_LAYOUTS.sub.academy_ocean : CIV_LAYOUTS.sub.academy_land;
    }
    return CIV_LAYOUTS.sub.center_1;
  }

  // 三时代原地演进底图解析器（Era 1 _wild→built / Era 2 Bronze / Era 3 Iron）
  function resolveMapKeys(zoneId, era, isOcean) {
    const e = Math.max(1, Math.min(3, era || 1));
    const sfx = isOcean ? '_ocean' : '';
    const side = isOcean ? 'ocean' : 'land';

    if (zoneId === 'overview') {
      if (e === 1) return { built: `map_stone_overview_${side}`, base: `map_stone_overview_${side}_wild` };
      if (e === 2) return { built: `map_bronze_overview_${side}`, base: `map_bronze_overview_${side}_early` };
      return { built: `map_iron_overview_${side}`, base: `map_iron_overview_${side}_early` };
    }
    if (zoneId === 'academy') {
      return { built: `map_iron_academy${sfx}`, base: `map_iron_academy${sfx}_early` };
    }
    if (e === 1) {
      const m = { center: 'hearth', industry: 'forest', river: 'river', quarry: 'quarry', farm: 'farm' }[zoneId] || 'hearth';
      return { built: `map_stone_${m}${sfx}`, base: `map_stone_${m}${sfx}_wild` };
    }
    if (e === 2) {
      const m = { center: 'acropolis', industry: 'foundry', river: 'harbor', quarry: 'frontier', farm: 'farmland' }[zoneId] || 'acropolis';
      return { built: `map_bronze_${m}${sfx}`, base: `map_bronze_${m}${sfx}_early` };
    }
    // Era 3: quarry 沿用 map_bronze_frontier（独立岩崖矿堡与边防）并叠加铁煤深井，industry 使用 map_iron_steelworks！
    if (zoneId === 'quarry') {
      return { built: `map_bronze_frontier${sfx}`, base: `map_bronze_frontier${sfx}_early` };
    }
    const m3 = { center: 'capital', industry: 'steelworks', river: 'citadel', farm: 'estate' }[zoneId] || 'capital';
    return { built: `map_iron_${m3}${sfx}`, base: `map_iron_${m3}${sfx}_early` };
  }

  function resolveMapImage(zoneId, era, profile) {
    const isOcean = !!(profile && profile.isAquatic);
    const keys = resolveMapKeys(zoneId, era, isOcean);
    const builtImg = getImageByKey(keys.built);
    const baseImg = getImageByKey(keys.base);
    if (isImgReady(builtImg)) {
      return { img: builtImg, baseImg: isImgReady(baseImg) ? baseImg : null, key: keys.built, baseKey: keys.base, isDedicated: true };
    }
    if (isImgReady(baseImg)) {
      return { img: baseImg, baseImg, key: keys.base, baseKey: keys.base, isDedicated: true };
    }
    const fbKey = isOcean ? 'map_ocean_den' : 'map_ceno_grassland';
    const fbImg = getImageByKey(fbKey);
    return { img: isImgReady(fbImg) ? fbImg : null, baseImg: null, key: fbKey, baseKey: '', isDedicated: false };
  }

  // =========================================================================
  // 4B. 4×4 Bayer SDF 渐进底图合成器（覆盖 Era 1 _wild → built 与 Era 2/3 _early → built）
  // =========================================================================
  function sdCircle(x, y, cx, cy, r) { return Math.hypot(x - cx, y - cy) - r; }
  function sdEllipse(x, y, cx, cy, rx, ry) {
    const nx = (x - cx) / rx, ny = (y - cy) / ry;
    return (Math.hypot(nx, ny) - 1) * Math.min(rx, ry);
  }
  function sdRoundRect(x, y, x0, y0, x1, y1, rad) {
    const cx = (x0 + x1) * 0.5, cy = (y0 + y1) * 0.5;
    const hx = Math.max(0, (x1 - x0) * 0.5 - rad);
    const hy = Math.max(0, (y1 - y0) * 0.5 - rad);
    const dx = Math.max(0, Math.abs(x - cx) - hx);
    const dy = Math.max(0, Math.abs(y - cy) - hy);
    return Math.hypot(dx, dy) - rad;
  }
  function sdCapsule(x, y, ax, ay, bx, by, r) {
    const pax = x - ax, pay = y - ay;
    const bax = bx - ax, bay = by - ay;
    const denom = bax * bax + bay * bay;
    const h = denom > 0 ? Math.max(0, Math.min(1, (pax * bax + pay * bay) / denom)) : 0;
    return Math.hypot(pax - bax * h, pay - bay * h) - r;
  }

  function computeZoneProgression(zoneId, state) {
    const era = getEra(state);
    const techs = (state && state.techs) || {};
    const b = (state && state.buildings) || {};
    const w = (state && state.wonders) || { stone: 0, bronze: 0, iron: 0 };

    if (era === 1) {
      if (zoneId === 'overview') {
        const flags = {
          fire: !!techs.fire,
          camp: !!techs.shelter && ((b.housing || 0) > 0 || (b.mansion || 0) > 0),
          river: isZoneOpen('river', state),
          quarry: isZoneOpen('quarry', state),
          farm: isZoneOpen('farm', state),
          copper: !!techs.prospecting || (b.metal_mine || 0) > 0
        };
        return { flags, sig: `e1|${Object.values(flags).map(v => v ? 1 : 0).join('')}` };
      }
      if (zoneId === 'center') {
        const flags = {
          fire: !!techs.fire,
          workshop: !!techs.workshop_tech || (b.workshop || 0) > 0 || (b.weaver || 0) > 0,
          sundial: !!techs.sundial || (b.library || 0) > 0 || (b.culture || 0) > 0,
          road: !!techs.watchtower_tech || ((b.housing || 0) + (b.mansion || 0)) >= 3
        };
        return { flags, sig: `e1|${Object.values(flags).map(v => v ? 1 : 0).join('')}` };
      }
      if (zoneId === 'farm') {
        const flags = {
          plots: getFarmActivePlots(state),
          granary: (b.granary || 0) > 0 || (b.shed || 0) > 0,
          irrigation: !!techs.irrigation_tech || (b.irrigation || 0) > 0
        };
        return { flags, sig: `e1|p${flags.plots}g${flags.granary ? 1 : 0}i${flags.irrigation ? 1 : 0}` };
      }
      if (zoneId === 'industry') {
        const flags = { lumber_camp: (b.lumber_camp || 0) > 0 || (b.workshop || 0) > 0 };
        return { flags, sig: `e1|l${flags.lumber_camp ? 1 : 0}` };
      }
      if (zoneId === 'quarry') {
        const flags = {
          quarry_pit: (b.quarry_pit || 0) > 0,
          copper: !!techs.prospecting || (b.metal_mine || 0) > 0
        };
        return { flags, sig: `e1|q${flags.quarry_pit ? 1 : 0}c${flags.copper ? 1 : 0}` };
      }
      if (zoneId === 'river') {
        const flags = { watchtower: !!techs.watchtower_tech || (b.fortress || 0) > 0 };
        return { flags, sig: `e1|w${flags.watchtower ? 1 : 0}` };
      }
    }

    if (era === 2) {
      if (zoneId === 'overview') {
        const flags = {
          center: true,
          industry: (b.smelter || 0) > 0 || (b.workshop || 0) > 0 || !!techs.bronze_smelting,
          farm: isZoneOpen('farm', state),
          quarry: isZoneOpen('quarry', state),
          river: isZoneOpen('river', state)
        };
        return { flags, sig: `e2|${Object.values(flags).map(v => v ? 1 : 0).join('')}` };
      }
      if (zoneId === 'center') {
        const flags = {
          plaza: true,
          wonderPad: !!techs.ziggurat_blueprint || (w.bronze || 0) > 0 || (w.stone || 0) >= 4,
          templePad: !!techs.sun_cult || (b.sun_temple || 0) > 0 || (b.library || 0) > 0,
          westPad: (b.treasury_bank || 0) > 0 || !!techs.coinage,
          eastPad: (b.market || 0) > 0 || !!techs.agora_market,
          southPad: (b.culture || 0) > 0 || !!techs.civic_theatre
        };
        return { flags, sig: `e2|${Object.values(flags).map(v => v ? 1 : 0).join('')}` };
      }
      if (zoneId === 'industry') {
        const flags = {
          foundryPad: (b.smelter || 0) > 0 || !!techs.bronze_smelting,
          kilnPad: (b.workshop || 0) > 0 || !!techs.brick_firing,
          textilePad: (b.weaver || 0) > 0 || !!techs.loom_weaving,
          furnacePad: (b.smelter || 0) >= 2 || !!techs.high_heat_trial
        };
        return { flags, sig: `e2|${Object.values(flags).map(v => v ? 1 : 0).join('')}` };
      }
      if (zoneId === 'farm') {
        const flags = {
          plots: getFarmActivePlots(state),
          granary: (b.granary || 0) > 0,
          aqueduct: !!techs.stone_aqueduct || (b.irrigation || 0) > 0
        };
        return { flags, sig: `e2|p${flags.plots}g${flags.granary ? 1 : 0}a${flags.aqueduct ? 1 : 0}` };
      }
      if (zoneId === 'river') {
        const flags = {
          quay: !!techs.river_wharf || (b.harbor_wharf || 0) > 0,
          piers: (b.harbor_wharf || 0) >= 2 || !!techs.merchant_fleet,
          spy: !!techs.diplomatic_envoys || (b.fortress || 0) > 0
        };
        return { flags, sig: `e2|${Object.values(flags).map(v => v ? 1 : 0).join('')}` };
      }
      if (zoneId === 'quarry') {
        const flags = {
          veins: !!techs.tin_prospecting || (b.metal_mine || 0) > 0,
          mine: (b.metal_mine || 0) > 0,
          barracks: !!techs.bronze_levy || (b.fortress || 0) > 0,
          wall: (b.fortress || 0) >= 2 || !!techs.bronze_levy
        };
        return { flags, sig: `e2|${Object.values(flags).map(v => v ? 1 : 0).join('')}` };
      }
    }

    // Era 3
    if (zoneId === 'overview') {
      const flags = {
        center: true,
        industry: (b.smelter || 0) > 0 || (b.workshop || 0) > 0 || !!techs.bloomery_iron,
        farm: isZoneOpen('farm', state),
        river: isZoneOpen('river', state),
        academy: isZoneOpen('academy', state)
      };
      return { flags, sig: `e3|${Object.values(flags).map(v => v ? 1 : 0).join('')}` };
    }
    if (zoneId === 'center') {
      const flags = {
        plaza: true,
        wonderPad: !!techs.iron_wonder_blueprint || (w.iron || 0) > 0 || (w.bronze || 0) >= 4,
        mintPad: (b.treasury_bank || 0) > 0 || !!techs.mint_reform,
        westPad: (b.steam_boiler || 0) > 0 || (b.market || 0) > 0,
        eastPad: (b.market || 0) > 0 || (b.printing_hall || 0) > 0,
        southPad: (b.culture || 0) > 0 || (b.mansion || 0) >= 2
      };
      return { flags, sig: `e3|${Object.values(flags).map(v => v ? 1 : 0).join('')}` };
    }
    if (zoneId === 'industry') {
      const flags = {
        veins: (b.metal_mine || 0) > 0 || (b.coal_mine || 0) > 0 || !!techs.bloomery_iron || !!techs.coal_prospecting,
        yard: (b.smelter || 0) > 0 || !!techs.blast_furnace_tech,
        cementPad: (b.workshop || 0) > 0 || !!techs.pozzolan_cement,
        glassPad: (b.glass_foundry || 0) > 0 || !!techs.glass_blowing,
        boilerPad: (b.steam_boiler || 0) > 0 || !!techs.experimental_steam || (b.smelter || 0) >= 2
      };
      return { flags, sig: `e3|${Object.values(flags).map(v => v ? 1 : 0).join('')}` };
    }
    if (zoneId === 'quarry') {
      const flags = {
        veins: true,
        mine: (b.metal_mine || 0) > 0 || (b.coal_mine || 0) > 0,
        barracks: (b.coal_mine || 0) > 0 || (b.fortress || 0) > 0,
        wall: (b.fortress || 0) > 0
      };
      return { flags, sig: `e3|${Object.values(flags).map(v => v ? 1 : 0).join('')}` };
    }
    if (zoneId === 'farm') {
      const flags = {
        plots: getFarmActivePlots(state),
        silo: (b.granary || 0) > 0,
        watermill: (b.watermill || 0) > 0 || !!techs.mechanical_power
      };
      return { flags, sig: `e3|p${flags.plots}s${flags.silo ? 1 : 0}w${flags.watermill ? 1 : 0}` };
    }
    if (zoneId === 'river') {
      const flags = {
        fortress: (b.fortress || 0) > 0 || !!techs.iron_infantry,
        port: (b.harbor_wharf || 0) > 0 || !!techs.grand_harbor_tech,
        road: (b.hunting_camp || 0) > 0 || getIntegratedProvinceCount(state) > 0 || !!techs.provincial_governor
      };
      return { flags, sig: `e3|${Object.values(flags).map(v => v ? 1 : 0).join('')}` };
    }
    if (zoneId === 'academy') {
      const flags = {
        terrace: (b.library || 0) > 0 || !!techs.imperial_academy,
        obsPad: (b.observatory || 0) > 0 || !!techs.optical_astronomy,
        printPad: (b.printing_hall || 0) > 0 || !!techs.movable_type,
        gearPad: (b.observatory || 0) >= 2 || (b.library || 0) >= 2 || !!techs.iron_wonder_blueprint
      };
      return { flags, sig: `e3|${Object.values(flags).map(v => v ? 1 : 0).join('')}` };
    }
    return { flags: {}, sig: `e${era}` };
  }

  function evalProgressiveMaskSdf(zoneId, era, x, y, flags, isOcean) {
    let d = 9999;
    if (era === 1) {
      if (zoneId === 'overview') {
        if (flags.fire) d = Math.min(d, sdCircle(x, y, 208, 116, 34));
        if (flags.camp) d = Math.min(d, sdEllipse(x, y, 208, 120, 72, 42), sdCapsule(x, y, 0, 118, 152, 118, 16), sdCapsule(x, y, 214, 0, 212, 92, 16));
        if (flags.river) d = Math.min(d, sdCapsule(x, y, 226, 124, 316, 116, 15), sdCapsule(x, y, 316, 116, 408, 108, 14), sdCapsule(x, y, 246, 126, 322, 164, 24), sdEllipse(x, y, 322, 164, 68, 44));
        if (flags.quarry) d = Math.min(d, sdCapsule(x, y, 214, 110, 294, 86, 20), sdEllipse(x, y, 298, 78, 46, 26));
        if (flags.copper) d = Math.min(d, sdRoundRect(x, y, 316, 20, 404, 86, 12));
        if (flags.farm) d = Math.min(d, sdRoundRect(x, y, 4, 132, 178, 230, 14), sdCapsule(x, y, 164, 174, 206, 146, 18), sdCapsule(x, y, 206, 140, 194, 232, 14));
      } else if (zoneId === 'center') {
        if (flags.fire) d = Math.min(d, sdEllipse(x, y, 208, 114, 38, 30));
        if (flags.workshop) d = Math.min(d, sdEllipse(x, y, 78, 176, 63, 38));
        if (flags.sundial) d = Math.min(d, sdEllipse(x, y, 336, 54, 56, 38));
        if (flags.road) d = Math.min(d, sdRoundRect(x, y, 286, 152, 416, 234, 14));
      } else if (zoneId === 'farm') {
        const activeN = flags.plots || 0;
        let maxCorr = 0;
        for (let i = 0; i < activeN && i < FARM_PLOTS_SHARED.length; i++) {
          const p = FARM_PLOTS_SHARED[i];
          d = Math.min(d, sdRoundRect(x, y, p.x - 7, p.y - 7, p.x + p.w + 7, p.y + p.h + 7, 6));
          if (p.x + p.w + 6 > maxCorr) maxCorr = p.x + p.w + 6;
        }
        if (activeN > 0) d = Math.min(d, sdRoundRect(x, y, 0, 110, flags.irrigation ? 330 : Math.max(206, maxCorr), 120, 3));
        if (flags.granary) d = Math.min(d, sdRoundRect(x, y, 52, 32, 148, 106, 14), sdRoundRect(x, y, 10, 6, 154, 106, 10));
        if (flags.irrigation) d = Math.min(d, sdRoundRect(x, y, 316, 86, 396, 146, 12));
      } else if (zoneId === 'industry') {
        if (flags.lumber_camp) d = Math.min(d, sdRoundRect(x, y, 70, 106, 222, 186, 16), sdCapsule(x, y, 168, 164, 268, 234, 24));
      } else if (zoneId === 'quarry') {
        if (flags.quarry_pit) d = Math.min(d, sdRoundRect(x, y, 30, 126, 164, 206, 10), sdCapsule(x, y, 0, 188, 118, 212, 22), sdCapsule(x, y, 118, 212, 342, 184, 26));
        if (flags.copper) d = Math.min(d, sdRoundRect(x, y, 164, 16, 294, 94, 12));
      } else if (zoneId === 'river') {
        if (flags.watchtower) d = Math.min(d, sdEllipse(x, y, 102, 42, 46, 24), sdRoundRect(x, y, 326, 148, 416, 234, 12));
      }
      return d;
    }

    if (era === 2) {
      if (zoneId === 'overview') {
        if (flags.center) d = Math.min(d, sdEllipse(x, y, 208, 118, 70, 40), sdCapsule(x, y, 208, 0, 208, 92, 15), sdCapsule(x, y, 0, 118, 148, 118, 12), sdCapsule(x, y, 268, 118, 416, 118, 12));
        if (flags.industry) d = Math.min(d, sdEllipse(x, y, 96, 56, 78, 48), sdCapsule(x, y, 126, 76, 174, 102, 16));
        if (flags.farm) d = Math.min(d, sdRoundRect(x, y, 2, 126, 184, 232, 14), sdCapsule(x, y, 134, 152, 178, 132, 16));
        if (flags.quarry) d = Math.min(d, sdRoundRect(x, y, 238, 4, 414, 108, 12), sdCapsule(x, y, 246, 98, 298, 78, 18));
        if (flags.river) d = Math.min(d, sdRoundRect(x, y, 250, 126, 414, 232, 14), sdCapsule(x, y, 242, 134, 308, 176, 18));
      } else if (zoneId === 'center') {
        if (flags.plaza) d = Math.min(d, sdEllipse(x, y, 208, 122, 92, 62), sdCapsule(x, y, 260, 152, 414, 234, 28));
        if (flags.wonderPad) d = Math.min(d, sdRoundRect(x, y, 138, 2, 278, 86, 8));
        if (flags.templePad) d = Math.min(d, sdEllipse(x, y, 338, 58, 52, 38));
        if (flags.westPad) d = Math.min(d, sdRoundRect(x, y, 40, 62, 138, 148, 12));
        if (flags.eastPad) d = Math.min(d, sdRoundRect(x, y, 282, 84, 374, 166, 12));
        if (flags.southPad) d = Math.min(d, sdRoundRect(x, y, 132, 162, 284, 234, 12));
      } else if (zoneId === 'industry') {
        if (flags.foundryPad) d = Math.min(d, sdRoundRect(x, y, 48, 88, 268, 156, 10), sdCapsule(x, y, 154, 42, 154, 224, 12));
        if (flags.kilnPad) d = Math.min(d, sdRoundRect(x, y, 264, 88, 372, 156, 10), sdRoundRect(x, y, 154, 148, 276, 214, 10));
        if (flags.textilePad) d = Math.min(d, sdRoundRect(x, y, 48, 150, 158, 214, 10));
        if (flags.furnacePad) d = Math.min(d, sdRoundRect(x, y, 154, 14, 272, 96, 10), sdRoundRect(x, y, 36, 4, 380, 44, 8));
      } else if (zoneId === 'farm') {
        const activeN = flags.plots || 0;
        let maxCorr = 0;
        for (let i = 0; i < activeN && i < FARM_PLOTS_SHARED.length; i++) {
          const p = FARM_PLOTS_SHARED[i];
          d = Math.min(d, sdRoundRect(x, y, p.x - 8, p.y - 8, p.x + p.w + 8, p.y + p.h + 8, 6));
          if (p.x + p.w + 6 > maxCorr) maxCorr = p.x + p.w + 6;
        }
        if (activeN > 0) d = Math.min(d, sdRoundRect(x, y, 0, 108, flags.aqueduct ? 334 : Math.max(210, maxCorr), 122, 3));
        if (flags.granary) d = Math.min(d, sdRoundRect(x, y, 48, 26, 152, 106, 14));
        if (flags.aqueduct) d = Math.min(d, sdRoundRect(x, y, 316, 84, 398, 148, 12), sdCapsule(x, y, 326, 8, 358, 92, 18), sdCapsule(x, y, 356, 136, 286, 230, 18));
      } else if (zoneId === 'river') {
        if (flags.quay) d = Math.min(d, sdCapsule(x, y, 116, 134, 294, 72, 48), sdCapsule(x, y, 158, 14, 236, 62, 26));
        if (flags.piers) d = Math.min(d, sdRoundRect(x, y, 112, 110, 358, 206, 18));
        if (flags.spy) d = Math.min(d, sdEllipse(x, y, 296, 78, 52, 36));
      } else if (zoneId === 'quarry') {
        if (flags.veins) d = Math.min(d, sdRoundRect(x, y, 22, 18, 294, 96, 12));
        if (flags.mine) d = Math.min(d, sdRoundRect(x, y, 250, 56, 412, 124, 12));
        if (flags.barracks) d = Math.min(d, sdRoundRect(x, y, 40, 134, 166, 202, 12));
        if (flags.wall) d = Math.min(d, sdCapsule(x, y, 232, 232, 412, 172, 20));
      }
      return d;
    }

    // Era 3 SDF masks
    if (zoneId === 'overview') {
      if (flags.center) d = Math.min(d, sdEllipse(x, y, 208, 118, 72, 42), sdCapsule(x, y, 208, 0, 208, 92, 16), sdCapsule(x, y, 0, 118, 148, 118, 13), sdCapsule(x, y, 268, 118, 416, 118, 13));
      if (flags.industry) d = Math.min(d, sdRoundRect(x, y, 4, 2, 184, 104, 14), sdCapsule(x, y, 126, 76, 174, 102, 18));
      if (flags.farm) d = Math.min(d, sdRoundRect(x, y, 2, 124, 188, 232, 14), sdCapsule(x, y, 134, 154, 178, 132, 18));
      if (flags.academy) d = Math.min(d, sdRoundRect(x, y, 248, 0, 416, 104, 12), sdCapsule(x, y, 244, 100, 304, 72, 18));
      if (flags.river) d = Math.min(d, sdRoundRect(x, y, 248, 126, 416, 234, 14), sdCapsule(x, y, 242, 134, 312, 176, 20));
    } else if (zoneId === 'center') {
      if (flags.plaza) d = Math.min(d, sdEllipse(x, y, 208, 122, 96, 64), sdCapsule(x, y, 260, 152, 416, 234, 30));
      if (flags.wonderPad) d = Math.min(d, sdRoundRect(x, y, 136, 2, 280, 82, 10));
      if (flags.mintPad) d = Math.min(d, sdEllipse(x, y, 338, 56, 54, 40));
      if (flags.westPad) d = Math.min(d, sdRoundRect(x, y, 32, 64, 144, 154, 12));
      if (flags.eastPad) d = Math.min(d, sdRoundRect(x, y, 280, 82, 378, 168, 12));
      if (flags.southPad) d = Math.min(d, sdRoundRect(x, y, 128, 160, 288, 234, 12));
    } else if (zoneId === 'industry') {
      if (flags.veins) d = Math.min(d, sdRoundRect(x, y, 18, 16, 308, 96, 12));
      if (flags.yard) d = Math.min(d, sdRoundRect(x, y, 20, 106, 394, 224, 14));
      if (flags.cementPad) d = Math.min(d, sdRoundRect(x, y, 54, 104, 170, 168, 10));
      if (flags.glassPad) d = Math.min(d, sdRoundRect(x, y, 256, 104, 372, 168, 10));
      if (flags.boilerPad) d = Math.min(d, sdRoundRect(x, y, 90, 154, 344, 218, 10));
    } else if (zoneId === 'quarry') {
      if (flags.veins) d = Math.min(d, sdRoundRect(x, y, 22, 18, 294, 96, 12));
      if (flags.mine) d = Math.min(d, sdRoundRect(x, y, 250, 56, 412, 124, 12));
      if (flags.barracks) d = Math.min(d, sdRoundRect(x, y, 40, 134, 166, 202, 12));
      if (flags.wall) d = Math.min(d, sdCapsule(x, y, 232, 232, 412, 172, 20));
    } else if (zoneId === 'farm') {
      const activeN = flags.plots || 0;
      let maxCorr = 0;
      for (let i = 0; i < activeN && i < FARM_PLOTS_SHARED.length; i++) {
        const p = FARM_PLOTS_SHARED[i];
        d = Math.min(d, sdRoundRect(x, y, p.x - 8, p.y - 8, p.x + p.w + 8, p.y + p.h + 8, 6));
        if (p.x + p.w + 6 > maxCorr) maxCorr = p.x + p.w + 6;
      }
      if (activeN > 0) d = Math.min(d, sdRoundRect(x, y, 0, 108, flags.watermill ? 336 : Math.max(210, maxCorr), 122, 3));
      if (flags.silo) d = Math.min(d, sdRoundRect(x, y, 48, 24, 152, 104, 14));
      if (flags.watermill) d = Math.min(d, sdRoundRect(x, y, 314, 82, 398, 150, 12), sdCapsule(x, y, 326, 8, 358, 92, 18), sdCapsule(x, y, 356, 136, 286, 230, 18));
    } else if (zoneId === 'river') {
      if (flags.fortress) d = Math.min(d, sdRoundRect(x, y, 14, 10, 214, 118, 14));
      if (flags.port) d = Math.min(d, sdRoundRect(x, y, 16, 110, 266, 232, 14));
      if (flags.road) d = Math.min(d, sdRoundRect(x, y, 186, 62, 414, 230, 16));
    } else if (zoneId === 'academy') {
      if (isOcean) {
        if (flags.terrace) d = Math.min(d, sdEllipse(x, y, 208, 130, 118, 70), sdCircle(x, y, 114, 96, 48));
        if (flags.obsPad) d = Math.min(d, sdCircle(x, y, 306, 88, 50));
        if (flags.printPad) d = Math.min(d, sdCircle(x, y, 118, 170, 50));
        if (flags.gearPad) d = Math.min(d, sdCircle(x, y, 302, 168, 50));
      } else {
        if (flags.terrace) d = Math.min(d, sdEllipse(x, y, 208, 122, 108, 66), sdRoundRect(x, y, 136, 10, 280, 82, 10), sdRoundRect(x, y, 166, 178, 250, 234, 8));
        if (flags.obsPad) d = Math.min(d, sdEllipse(x, y, 336, 58, 54, 42));
        if (flags.printPad) d = Math.min(d, sdRoundRect(x, y, 36, 70, 144, 164, 12));
        if (flags.gearPad) d = Math.min(d, sdRoundRect(x, y, 280, 84, 384, 168, 12));
      }
    }
    return d;
  }

  function getImagePixels(key, img) {
    if (!key || !isImgReady(img)) return null;
    const url = img._manifestUrl || img.src || '';
    const cached = mapPixelCache[key];
    if (cached && cached.url === url) return cached.u32;
    try {
      if (!progScratchCanvas) {
        progScratchCanvas = document.createElement('canvas');
        progScratchCanvas.width = WORLD_W;
        progScratchCanvas.height = WORLD_H;
        progScratchCtx = progScratchCanvas.getContext('2d', { willReadFrequently: true });
        progScratchCtx.imageSmoothingEnabled = false;
      }
      progScratchCtx.clearRect(0, 0, WORLD_W, WORLD_H);
      progScratchCtx.drawImage(img, 0, 0, WORLD_W, WORLD_H);
      const data = progScratchCtx.getImageData(0, 0, WORLD_W, WORLD_H).data;
      if (key === 'map_iron_steelworks_ocean' || key === 'map_iron_steelworks_ocean_early') {
        for (let y = 44; y < 214; y++) {
          const xMin = y < 112 ? 42 : 70;
          const xMax = y < 112 ? 156 : 360;
          const row = y * WORLD_W;
          for (let x = xMin; x < xMax; x++) {
            const idx = (row + x) << 2;
            const r = data[idx], g = data[idx + 1], b = data[idx + 2];
            if (r > 72 && (r - b) > 16) {
              const lum = (r * 0.52 + g * 0.48) / 255;
              if (lum > 0.64) {
                data[idx] = 56; data[idx + 1] = 208; data[idx + 2] = 232;
              } else if (lum > 0.46) {
                data[idx] = 20; data[idx + 1] = 134; data[idx + 2] = 166;
              } else {
                data[idx] = 18; data[idx + 1] = 66; data[idx + 2] = 88;
              }
            }
          }
        }
      }
      const u32 = new Uint32Array(data.buffer.slice(0));
      mapPixelCache[key] = { url, u32 };
      return u32;
    } catch (_) {
      return null;
    }
  }

  function composeProgressiveMap(entry, zoneId, era, builtU32, baseU32, prog, isOcean) {
    const out = entry.u32;
    const flags = prog.flags;
    const feather = 5.5;
    out.set(baseU32);
    const hasAnyReveal = Object.values(flags).some(v => (typeof v === 'number' ? v > 0 : !!v));
    if (hasAnyReveal) {
      for (let y = 0; y < WORLD_H; y++) {
        const bRow = BAYER4[y & 3];
        const rowOff = y * WORLD_W;
        for (let x = 0; x < WORLD_W; x++) {
          const d = evalProgressiveMaskSdf(zoneId, era, x, y, flags, isOcean);
          if (d <= 0) {
            out[rowOff + x] = builtU32[rowOff + x];
          } else if (d < feather) {
            const cov = 1 - d / feather;
            if (cov > bRow[x & 3]) out[rowOff + x] = builtU32[rowOff + x];
          }
        }
      }
    }
    entry.ctx.putImageData(entry.imgData, 0, 0);
  }

  function getProgressiveMapCanvas(zoneId, state, profile, bg) {
    if (!bg || !bg.isDedicated || !bg.img) {
      return { source: bg ? bg.img : null, composited: false, baseKey: '' };
    }
    const era = getEra(state);
    const isOcean = !!(profile && profile.isAquatic);
    if (!bg.baseImg || bg.baseKey === bg.key) {
      return { source: bg.img, composited: false, baseKey: bg.baseKey || '' };
    }
    const builtU32 = getImagePixels(bg.key, bg.img);
    const baseU32 = getImagePixels(bg.baseKey, bg.baseImg);
    if (!builtU32 || !baseU32) {
      return { source: bg.img, composited: false, baseKey: bg.baseKey };
    }
    const prog = computeZoneProgression(zoneId, state);
    const fullSig = `${bg.key}|${bg.baseKey}|${prog.sig}`;
    let entry = progCanvasCache[zoneId];
    if (!entry) {
      const c = document.createElement('canvas');
      c.width = WORLD_W;
      c.height = WORLD_H;
      const cCtx = c.getContext('2d');
      cCtx.imageSmoothingEnabled = false;
      const imgData = cCtx.createImageData(WORLD_W, WORLD_H);
      entry = { sig: '', canvas: c, ctx: cCtx, imgData, u32: new Uint32Array(imgData.data.buffer) };
      progCanvasCache[zoneId] = entry;
    }
    if (entry.sig !== fullSig) {
      composeProgressiveMap(entry, zoneId, era, builtU32, baseU32, prog, isOcean);
      entry.sig = fullSig;
    }
    return { source: entry.canvas, composited: true, baseKey: bg.baseKey };
  }

  function spawnBayerRevealSparkles(zoneId, cx, cy, isOcean) {
    const cols = isOcean
      ? ['#67e8f9', '#ccfbf1', '#fef9c3', '#38bdf8']
      : ['#fde047', '#fef9c3', '#fb923c', '#86efac'];
    spawnRipple(zoneId, cx, cy, isOcean ? '#99f6e4' : '#fef08a');
    spawnFxBurst(zoneId, cx, cy, cols, 14, { shape: 'star', spdMin: 16, spdSpan: 34, vyBias: -20, grav: 14, life: 0.72, spread: 12 });
    spawnFxBurst(zoneId, cx, cy, cols, 10, { shape: 'pixel', size: 2, spdMin: 10, spdSpan: 24, vyBias: -14, grav: 22, life: 0.58, spread: 16 });
  }

  function triggerZoneReveal(zoneId) {
    const profile = (lastView && lastView.profile) || {};
    const isOcean = !!profile.isAquatic;
    const era = getEra(lastState, lastView);
    const ovLayout = getOverviewLayout(era, profile);
    const z = ovLayout && ovLayout.zones && ovLayout.zones[zoneId];
    if (z) spawnBayerRevealSparkles('overview', z.x, z.y, isOcean);
    if (zoneId && zoneId !== 'overview') spawnBayerRevealSparkles(zoneId, WORLD_W * 0.5, WORLD_H * 0.5, isOcean);
  }

  function snapshotCurrentCanvasForEraTransition() {
    if (!eraSnapCtx) return false;
    const src = (activeZone === 'overview') ? worldCanvas : subCanvas;
    if (!src) return false;
    eraSnapCtx.clearRect(0, 0, WORLD_W, WORLD_H);
    eraSnapCtx.drawImage(src, 0, 0, WORLD_W, WORLD_H);
    return true;
  }

  function spawnEraCelebrationSparkles(toEra, isOcean) {
    const cols = toEra >= 3
      ? (isOcean ? ['#67e8f9', '#bae6fd', '#fde047', '#ffffff'] : ['#fde047', '#38bdf8', '#e2e8f0', '#ffffff'])
      : (isOcean ? ['#5eead4', '#fef9c3', '#2dd4bf', '#ffffff'] : ['#fde047', '#fbbf24', '#fb923c', '#ffffff']);
    const pts = activeZone === 'overview'
      ? [[208, 116], [208, 84], [96, 68], [96, 166], [320, 70], [320, 166]]
      : [[208, 118], [208, 62], [104, 128], [320, 134], [148, 102], [268, 102], [208, 198]];
    for (let i = 0; i < pts.length; i++) {
      spawnRipple(activeZone, pts[i][0], pts[i][1], cols[0]);
      spawnFxBurst(activeZone, pts[i][0], pts[i][1], cols, 12, {
        shape: 'star', spdMin: 18, spdSpan: 42, vyBias: -24, grav: 12, life: 0.95, spread: 14
      });
    }
  }

  function triggerEraTransition(newEra) {
    const targetEra = Math.max(2, Math.min(3, Math.floor(Number(newEra) || 2)));
    const isOcean = !!(lastView && lastView.profile && lastView.profile.isAquatic);
    const hasSnap = snapshotCurrentCanvasForEraTransition();
    eraTrans.active = true;
    eraTrans.prog = 0;
    eraTrans.dur = 1.35;
    eraTrans.fromEra = Math.max(1, targetEra - 1);
    eraTrans.toEra = targetEra;
    eraTrans.hasSnap = hasSnap;
    lastRenderedEra = targetEra;
    spawnEraCelebrationSparkles(targetEra, isOcean);
    const title = targetEra === 2
      ? (isOcean ? '✨ 晋升深海青铜时代!' : '✨ 晋升青铜时代!')
      : (isOcean ? '✨ 晋升裂谷铁器时代!' : '✨ 晋升铁器时代!');
    spawnInteractiveHint(activeZone, title, targetEra >= 3 ? '#bae6fd' : '#fde047', WORLD_W * 0.5, WORLD_H * 0.42);
  }

  function resetProgressionTracker() {
    prevProgressionFlags = {};
    prevProgressionOrigin = '';
    lastRenderedEra = 0;
    lastRenderedOrigin = '';
    lastOverviewRouteSig = '';
    overviewVillagers.length = 0;
    eraTrans.active = false;
    eraTrans.prog = 1;
    eraTrans.hasSnap = false;
    floatingHints.length = 0;
    fxParticles.length = 0;
    workParticles.length = 0;
    workGlows.length = 0;
    for (const k of Object.keys(progCanvasCache)) delete progCanvasCache[k];
  }

  function trackProgressionTransitions(zoneId, state, profile) {
    if (!state) return;
    const origKey = state.origin ? `${state.origin.speciesId}|${state.origin.habitat}` : '';
    if (origKey !== prevProgressionOrigin) {
      prevProgressionOrigin = origKey;
      prevProgressionFlags = {};
    }
    const isOcean = !!(profile && profile.isAquatic);
    const cur = computeZoneProgression(zoneId, state).flags;
    const prev = prevProgressionFlags[zoneId];
    if (!prev) {
      prevProgressionFlags[zoneId] = { ...cur };
      return;
    }
    const era = getEra(state);
    if (zoneId === 'overview') {
      const ovL = getOverviewLayout(era, profile);
      for (const zk of ['center', 'industry', 'farm', 'quarry', 'river', 'academy']) {
        if (!prev[zk] && cur[zk] && ovL.zones[zk]) {
          spawnBayerRevealSparkles('overview', ovL.zones[zk].x, ovL.zones[zk].y, isOcean);
        }
      }
      if (!prev.fire && cur.fire) spawnBayerRevealSparkles('overview', 208, 116, isOcean);
    } else if (zoneId === 'farm' && (cur.plots || 0) > (prev.plots || 0)) {
      for (let i = (prev.plots || 0); i < cur.plots && i < FARM_PLOTS_SHARED.length; i++) {
        spawnBayerRevealSparkles('farm', FARM_PLOTS_SHARED[i].cx, FARM_PLOTS_SHARED[i].cy, isOcean);
      }
    }
    prevProgressionFlags[zoneId] = { ...cur };
  }

  function getProgressionState(state) {
    const st = state || lastState || {};
    const era = getEra(st, lastView);
    const unlockedZones = {};
    for (const zid of ['center', 'industry', 'river', 'quarry', 'farm', 'academy']) {
      unlockedZones[zid] = isZoneOpen(zid, st);
    }
    const zones = {};
    for (const zid of ['overview', 'center', 'industry', 'river', 'quarry', 'farm', 'academy']) {
      zones[zid] = computeZoneProgression(zid, st);
    }
    return {
      era,
      activeZone,
      unlockedZones,
      wonders: st.wonders || { stone: 0, bronze: 0, iron: 0 },
      compositorActive: lastBgComposited,
      wildKey: lastBaseKey,
      earlyKey: lastBaseKey,
      eraTransitionActive: eraTrans.active,
      zones
    };
  }

  function getSpeciesSprite(species) {
    if (!species) return null;
    const key = species.sprite || species.id;
    const img = getImageByKey(key);
    if (isImgReady(img)) return img;
    const fb = getImageByKey('homo_sapiens');
    return isImgReady(fb) ? fb : null;
  }

  function getSpeciesLocomotion(species, profile) {
    if (profile && (profile.isPlant || profile.isFungi)) return 'sessile';
    if (profile && profile.isAquatic) return 'swim';
    if (species && (species.locomotion === 'fly' || species.move === 'fly' || species.id === 'corvid' || species.id === 'pterosaur')) return 'fly';
    return 'walk';
  }

  function getViewTransform(customCam) {
    const c = customCam || cam;
    const cw = displayCanvas ? displayCanvas.width : WORLD_W;
    const ch = displayCanvas ? displayCanvas.height : WORLD_H;
    const baseScale = Math.min(cw / WORLD_W, ch / WORLD_H);
    const scale = baseScale * c.zoom;
    const visW = cw / scale;
    const visH = ch / scale;
    const halfW = Math.min(WORLD_W * 0.5, visW * 0.5);
    const halfH = Math.min(WORLD_H * 0.5, visH * 0.5);
    const u = Math.max(halfW, Math.min(WORLD_W - halfW, c.u));
    const v = Math.max(halfH, Math.min(WORLD_H - halfH, c.v));
    if (!customCam) { cam.u = u; cam.v = v; }
    const ox = Math.round(cw * 0.5 - u * scale);
    const oy = Math.round(ch * 0.5 - v * scale);
    return { scale, baseScale, ox, oy, u, v };
  }

  function clientToWorld(clientX, clientY) {
    if (!displayCanvas) return { x: -999, y: -999 };
    const rect = displayCanvas.getBoundingClientRect();
    const dprX = displayCanvas.width / Math.max(1, rect.width);
    const dprY = displayCanvas.height / Math.max(1, rect.height);
    const cx = (clientX - rect.left) * dprX;
    const cy = (clientY - rect.top) * dprY;
    const vt = getViewTransform();
    return { x: (cx - vt.ox) / vt.scale, y: (cy - vt.oy) / vt.scale };
  }

  // =========================================================================
  // 5. 像素基元、Bayer 点光源/旋转光束/日光柱、烟团气泡与粒子系统
  // =========================================================================
  function px(ctx, x, y, color, w = 1, h = 1) {
    ctx.fillStyle = color;
    ctx.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h));
  }

  function drawOutlinedRect(ctx, x, y, w, h, fill, border = '#1e293b') {
    const ix = Math.round(x), iy = Math.round(y), iw = Math.round(w), ih = Math.round(h);
    ctx.fillStyle = border;
    ctx.fillRect(ix - 1, iy - 1, iw + 2, ih + 2);
    ctx.fillStyle = fill;
    ctx.fillRect(ix, iy, iw, ih);
  }

  function drawPixelOval(ctx, cx, cy, rx, ry, fill, hi, shade, border = '#1e293b') {
    const ix = Math.round(cx), iy = Math.round(cy);
    const irx = Math.max(2, Math.round(rx)), iry = Math.max(2, Math.round(ry));
    ctx.fillStyle = border;
    for (let dy = -iry - 1; dy <= iry + 1; dy++) {
      const span = Math.round((irx + 1) * Math.sqrt(Math.max(0, 1 - (dy * dy) / ((iry + 1.2) * (iry + 1.2)))));
      if (span >= 0) ctx.fillRect(ix - span, iy + dy, span * 2 + 1, 1);
    }
    for (let dy = -iry; dy <= iry; dy++) {
      const span = Math.round(irx * Math.sqrt(Math.max(0, 1 - (dy * dy) / (iry * iry + 0.35))));
      if (span < 0) continue;
      ctx.fillStyle = fill;
      ctx.fillRect(ix - span, iy + dy, span * 2 + 1, 1);
      if (shade && dy > iry * 0.25) {
        ctx.fillStyle = shade;
        ctx.fillRect(ix - span, iy + dy, span * 2 + 1, 1);
      }
      if (hi && dy < -iry * 0.25) {
        ctx.fillStyle = hi;
        ctx.fillRect(ix - span + 1, iy + dy, Math.max(1, Math.round(span * 1.1)), 1);
      }
    }
  }

  function drawPixelOvalShadow(ctx, cx, cy, rx, ry) {
    const ix = Math.round(cx), iy = Math.round(cy);
    const irx = Math.max(2, Math.round(rx)), iry = Math.max(1, Math.round(ry));
    ctx.fillStyle = 'rgba(15, 23, 36, 0.36)';
    for (let dy = -iry; dy <= iry; dy++) {
      const span = Math.round(irx * Math.sqrt(Math.max(0, 1 - (dy * dy) / (iry * iry + 0.25))));
      const bRow = BAYER4[(iy + dy) & 3];
      for (let dx = -span; dx <= span; dx++) {
        const edgeDist = (dx * dx) / (span * span + 1);
        if (edgeDist < 0.62 || bRow[(ix + dx) & 3] < 0.5) ctx.fillRect(ix + dx, iy + dy, 1, 1);
      }
    }
  }

  function drawBayerPixelLight(ctx, cx, cy, rad, color, strength = 0.65) {
    const ix = Math.round(cx), iy = Math.round(cy), ir = Math.max(3, Math.round(rad));
    const r2 = ir * ir;
    ctx.fillStyle = color;
    for (let dy = -ir; dy <= ir; dy++) {
      const py = iy + dy;
      if (py < 0 || py >= WORLD_H) continue;
      const bRow = BAYER4[py & 3];
      for (let dx = -ir; dx <= ir; dx++) {
        const d2 = dx * dx + dy * dy * 1.35;
        if (d2 > r2) continue;
        const pxX = ix + dx;
        if (pxX < 0 || pxX >= WORLD_W) continue;
        const falloff = (1.0 - Math.sqrt(d2) / ir) * strength;
        if (falloff > bRow[pxX & 3] + 0.1) ctx.fillRect(pxX, py, 1, 1);
      }
    }
  }

  function drawBayerRotatingBeam(ctx, ox, oy, angle, length, halfSpreadRad, color, strength = 0.62) {
    const ix = Math.round(ox), iy = Math.round(oy);
    const len = Math.max(12, Math.round(length));
    const cosA = Math.cos(angle), sinA = Math.sin(angle);
    const maxW = Math.ceil(len * Math.sin(halfSpreadRad)) + 2;
    const minX = Math.max(0, Math.floor(Math.min(ix, ix + cosA * len) - maxW));
    const maxX = Math.min(WORLD_W - 1, Math.ceil(Math.max(ix, ix + cosA * len) + maxW));
    const minY = Math.max(0, Math.floor(Math.min(iy, iy + sinA * len) - maxW));
    const maxY = Math.min(WORLD_H - 1, Math.ceil(Math.max(iy, iy + sinA * len) + maxW));
    const tanSpread = Math.tan(halfSpreadRad);
    ctx.fillStyle = color;
    for (let y = minY; y <= maxY; y++) {
      const bRow = BAYER4[y & 3];
      const dy = y - iy;
      for (let x = minX; x <= maxX; x++) {
        const dx = x - ix;
        const along = dx * cosA + dy * sinA;
        if (along < 2 || along > len) continue;
        const perp = Math.abs(-dx * sinA + dy * cosA);
        const coneHalf = 1.6 + along * tanSpread;
        if (perp > coneHalf) continue;
        const val = (1 - along / len) * (1 - perp / coneHalf) * strength;
        if (val > bRow[x & 3] + 0.06) ctx.fillRect(x, y, 1, 1);
      }
    }
  }

  function drawBayerSunbeams(ctx, t, intensity = 0.24, color = 'rgba(186, 230, 253, 0.34)') {
    if (intensity <= 0.01) return;
    const beams = [[58, 22, 124, 0.4], [174, 28, 142, 1.8], [308, 24, 128, 3.1]];
    ctx.fillStyle = color;
    for (let i = 0; i < beams.length; i++) {
      const [x0, w, len, ph] = beams[i];
      const shift = Math.sin(t * 0.65 + ph) * 5;
      for (let y = 0; y < len; y++) {
        const vFade = (1 - y / len) * intensity;
        const center = x0 + shift + y * 0.25;
        const halfW = w * 0.5 * (1 + y * 0.004);
        const xs = Math.max(0, Math.round(center - halfW));
        const xe = Math.min(WORLD_W - 1, Math.round(center + halfW));
        const bRow = BAYER4[y & 3];
        for (let x = xs; x <= xe; x++) {
          const hFade = 1 - Math.abs(x - center) / halfW;
          if (vFade * hFade > bRow[x & 3] + 0.08) ctx.fillRect(x, y, 1, 1);
        }
      }
    }
  }

  function drawSmokePuffs(ctx, x, y, t, scale = 1, count = 4, seed = 0) {
    for (let k = 0; k < count; k++) {
      const ph = (t * 0.58 + seed + k / count) % 1;
      const sx = x + Math.round((ph * 4.5 + Math.sin(t * 2.1 + k * 1.9 + seed) * (1.8 + ph * 3.0)) * scale);
      const sy = y - Math.round((2 + ph * 19) * scale);
      const sz = ph > 0.55 ? Math.max(2, Math.round(3.2 * scale)) : Math.max(1, Math.round(2 * scale));
      const col = ph > 0.72 ? 'rgba(226,232,240,0.32)' : (ph > 0.36 ? 'rgba(226,232,240,0.58)' : 'rgba(203,213,225,0.74)');
      px(ctx, sx, sy, col, sz, Math.max(1, sz - 1));
    }
  }

  function drawVentBubbles(ctx, x, y, t, scale = 1, count = 5, seed = 0) {
    for (let k = 0; k < count; k++) {
      const ph = (t * 1.05 + seed + k / count) % 1;
      const bx = x + Math.round(Math.sin(t * 3.4 + k * 2.1 + seed) * (2.2 + ph * 3.0) * scale);
      const by = y - Math.round((2 + ph * 22) * scale);
      const sz = (k % 2 === 0 && scale >= 0.65) ? 2 : 1;
      px(ctx, bx, by, k % 3 === 0 ? '#fef9c3' : (k % 2 === 0 ? '#e0f2fe' : '#5eead4'), sz, sz);
    }
  }

  function drawRoofFrostAccent(ctx, box, winterW) {
    if (!box || winterW <= 0.25 || box.w < 14) return;
    const alpha = Math.min(0.85, (winterW - 0.25) * 1.15);
    const rx = box.x + Math.round(box.w * 0.24);
    const ry = box.y + Math.round(box.h * 0.16);
    const rw = Math.max(4, Math.round(box.w * 0.52));
    px(ctx, rx, ry, `rgba(241, 245, 249, ${alpha.toFixed(2)})`, rw, 1);
    px(ctx, rx + 2, ry + 1, `rgba(224, 242, 254, ${(alpha * 0.75).toFixed(2)})`, Math.max(2, rw - 4), 1);
  }

  function drawCrispSpritePx(ctx, img, cx, cy, w, h, flipX = false, alpha = 1, scaleX = 1, scaleY = 1) {
    if (!isImgReady(img)) return;
    const dw = Math.max(4, Math.round(w * scaleX));
    const dh = Math.max(4, Math.round(h * scaleY));
    const anchorY = Math.round(cy + h * 0.5 - dh);
    ctx.save();
    if (alpha < 1) ctx.globalAlpha = alpha;
    ctx.imageSmoothingEnabled = false;
    if (flipX) {
      ctx.translate(Math.round(cx), anchorY);
      ctx.scale(-1, 1);
      ctx.drawImage(img, -Math.round(dw * 0.5), 0, dw, dh);
    } else {
      ctx.drawImage(img, Math.round(cx - dw * 0.5), anchorY, dw, dh);
    }
    ctx.restore();
  }

  function drawSwimmingSpritePx(ctx, img, cx, cy, w, h, t, freq, ampPx, flipX = false) {
    if (!isImgReady(img)) return;
    const dw = Math.max(8, Math.round(w));
    const dh = Math.max(8, Math.round(h));
    const slices = Math.min(10, Math.max(5, Math.round(dw / 4)));
    const sw = img.naturalWidth / slices;
    const sliceW = dw / slices;
    ctx.save();
    ctx.imageSmoothingEnabled = false;
    ctx.translate(Math.round(cx), Math.round(cy));
    if (flipX) ctx.scale(-1, 1);
    for (let i = 0; i < slices; i++) {
      const u = i / (slices - 1);
      const wy = Math.round(Math.sin(t * freq - u * 3.4) * (1 - u * 0.55) * ampPx);
      const dx = Math.round(-dw * 0.5 + i * sliceW);
      const nextDx = Math.round(-dw * 0.5 + (i + 1) * sliceW);
      ctx.drawImage(img, i * sw, 0, sw, img.naturalHeight, dx, Math.round(-dh * 0.5) + wy, Math.max(1, nextDx - dx), dh);
    }
    ctx.restore();
  }

  function drawSwayingSpritePx(ctx, img, cx, cy, w, h, t, seed, flipX = false) {
    if (!isImgReady(img)) return;
    const dw = Math.max(8, Math.round(w));
    const dh = Math.max(8, Math.round(h));
    const bands = 4;
    const sh = img.naturalHeight / bands;
    const bh = dh / bands;
    const sway = Math.sin(t * 2.1 + seed) * 1.1;
    ctx.save();
    ctx.imageSmoothingEnabled = false;
    ctx.translate(Math.round(cx), Math.round(cy));
    if (flipX) ctx.scale(-1, 1);
    for (let i = 0; i < bands; i++) {
      const topness = 1 - i / (bands - 1);
      const sx = Math.round(sway * topness);
      const dy = Math.round(-dh * 0.5 + i * bh);
      const nextDy = Math.round(-dh * 0.5 + (i + 1) * bh);
      ctx.drawImage(img, 0, i * sh, img.naturalWidth, sh, Math.round(-dw * 0.5) + sx, dy, dw, Math.max(1, nextDy - dy));
    }
    ctx.restore();
  }

  function drawPixelPill(ctx, cx, cy, text, opts) {
    const o = opts || {};
    ctx.save();
    ctx.font = o.font || 'bold 9px "PingFang SC","Microsoft YaHei",sans-serif';
    const tw = Math.ceil(ctx.measureText(text).width);
    const padX = o.padX || 5;
    const bw = tw + padX * 2;
    const bh = o.bh || 13;
    const safeCx = o.clampSafe ? Math.max(42, Math.min(374, cx)) : cx;
    const safeCy = o.clampSafe ? Math.max(18, Math.min(216, cy)) : cy;
    const bx = Math.max(4, Math.min(WORLD_W - bw - 4, Math.round(safeCx - bw / 2)));
    const by = Math.max(10, Math.min(WORLD_H - bh - 4, Math.round(safeCy - bh / 2)));
    ctx.fillStyle = '#0f172a';
    ctx.fillRect(bx - 1, by - 1, bw + 2, bh + 2);
    ctx.fillStyle = o.border || '#475569';
    ctx.fillRect(bx, by, bw, bh);
    ctx.fillStyle = o.bg || '#f8fafc';
    ctx.fillRect(bx + 1, by + 1, bw - 2, bh - 2);
    ctx.fillStyle = o.fg || '#0f172a';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, bx + bw * 0.5, by + bh * 0.5 + 0.5);
    ctx.restore();
  }

  // ---- 精确整数 Bresenham 像素线段与 1px Sel-Out 描边基元（零旋转抗锯齿模糊！） ----
  function plotBresenhamLine(x0, y0, x1, y1, out) {
    let ix0 = Math.round(x0), iy0 = Math.round(y0);
    const ix1 = Math.round(x1), iy1 = Math.round(y1);
    const dx = Math.abs(ix1 - ix0), sx = ix0 < ix1 ? 1 : -1;
    const dy = -Math.abs(iy1 - iy0), sy = iy0 < iy1 ? 1 : -1;
    let err = dx + dy;
    let guard = 0;
    while (guard++ < 96) {
      out.push(ix0, iy0);
      if (ix0 === ix1 && iy0 === iy1) break;
      const e2 = 2 * err;
      if (e2 >= dy) { err += dy; ix0 += sx; }
      if (e2 <= dx) { err += dx; iy0 += sy; }
    }
    return out;
  }

  function drawPixelSegment(ctx, x0, y0, x1, y1, color, outlineColor = '#0f172a', hiColor = null) {
    const pts = plotBresenhamLine(x0, y0, x1, y1, []);
    if (outlineColor) {
      ctx.fillStyle = outlineColor;
      for (let i = 0; i < pts.length; i += 2) {
        const pxX = pts[i], pxY = pts[i + 1];
        ctx.fillRect(pxX - 1, pxY, 3, 1);
        ctx.fillRect(pxX, pxY - 1, 1, 3);
      }
    }
    ctx.fillStyle = color;
    for (let i = 0; i < pts.length; i += 2) {
      ctx.fillRect(pts[i], pts[i + 1], 1, 1);
    }
    if (hiColor && pts.length >= 4) {
      ctx.fillStyle = hiColor;
      for (let i = 2; i < pts.length; i += 4) {
        ctx.fillRect(pts[i], pts[i + 1], 1, 1);
      }
    }
    return pts;
  }

  function spawnFxBurst(zoneId, x, y, colors, count = 7, opts = {}) {
    if (zoneId && zoneId !== activeZone && activeZone !== 'overview') return;
    const cols = Array.isArray(colors) ? colors : [colors];
    for (let i = 0; i < count; i++) {
      const ang = (Math.PI * 2 * i) / count + (Math.random() - 0.5) * 0.65;
      const spd = (opts.spdMin || 14) + Math.random() * (opts.spdSpan || 26);
      fxParticles.push({
        zone: zoneId || activeZone,
        x: x + (Math.random() - 0.5) * (opts.spread || 4),
        y: y + (Math.random() - 0.5) * (opts.spread || 3),
        vx: Math.cos(ang) * spd + (opts.vxBias || 0),
        vy: Math.sin(ang) * spd + (opts.vyBias !== undefined ? opts.vyBias : -16),
        grav: opts.grav !== undefined ? opts.grav : 48,
        color: cols[i % cols.length],
        size: opts.size || (Math.random() < 0.45 ? 2 : 1),
        shape: opts.shape || 'pixel',
        age: 0,
        life: (opts.life || 0.45) + Math.random() * 0.25
      });
    }
    if (fxParticles.length > 220) fxParticles.splice(0, fxParticles.length - 220);
  }

  function spawnRipple(zoneId, x, y, color = '#e0f2fe') {
    fxParticles.push({
      zone: zoneId || activeZone, x, y, vx: 0, vy: 0, grav: 0,
      color, size: 3, shape: 'ring', age: 0, life: 0.72
    });
  }

  function updateAndRenderFxParticles(ctx, dt, zoneId) {
    for (let i = fxParticles.length - 1; i >= 0; i--) {
      const p = fxParticles[i];
      p.age += dt;
      if (p.age >= p.life) { fxParticles.splice(i, 1); continue; }
      if (p.zone !== zoneId) continue;
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      p.vy += p.grav * dt;
      const prog = p.age / p.life;
      if (p.shape === 'ring') {
        const rx = Math.round(3 + prog * 16);
        const ry = Math.round(1.5 + prog * 7);
        ctx.fillStyle = p.color;
        for (let a = 0; a < 16; a++) {
          const ang = (a / 16) * Math.PI * 2;
          if (prog > 0.65 && (a & 1)) continue;
          ctx.fillRect(Math.round(p.x + Math.cos(ang) * rx), Math.round(p.y + Math.sin(ang) * ry), 1, 1);
        }
      } else if (p.shape === 'star') {
        const ix = Math.round(p.x), iy = Math.round(p.y);
        ctx.fillStyle = '#0f172a';
        ctx.fillRect(ix - 1, iy - 1, 3, 3);
        ctx.fillStyle = p.color;
        ctx.fillRect(ix, iy - 1, 1, 3);
        ctx.fillRect(ix - 1, iy, 3, 1);
      } else if (p.shape === 'bubble') {
        const ix = Math.round(p.x), iy = Math.round(p.y);
        ctx.fillStyle = '#0e7490';
        ctx.fillRect(ix - 1, iy - 1, 3, 3);
        ctx.fillStyle = p.color;
        ctx.fillRect(ix, iy, 1, 1);
      } else {
        const ix = Math.round(p.x), iy = Math.round(p.y);
        if (p.size >= 2) {
          ctx.fillStyle = '#0f172a';
          ctx.fillRect(ix - 1, iy - 1, p.size + 1, p.size + 1);
        }
        ctx.fillStyle = p.color;
        ctx.fillRect(ix, iy, p.size, p.size);
      }
    }
  }

  function updateAndRenderWorkParticles(ctx, dt, zoneId) {
    // 1. 短暂锻打/熔炼冲击 Bayer 余烬光晕
    for (let i = workGlows.length - 1; i >= 0; i--) {
      const g = workGlows[i];
      g.age += dt;
      if (g.age >= g.life) { workGlows.splice(i, 1); continue; }
      if (g.zone !== zoneId) continue;
      const k = 1 - g.age / g.life;
      drawBayerPixelLight(ctx, g.x, g.y, Math.max(4, Math.round(g.rad * (0.7 + 0.3 * k))), g.color, g.strength * k);
    }
    // 2. 1px–2px 职业劳动飞溅粒子（木屑/叶瓣/矿石火星/铁砧火花/水滴/气泡/星芒）
    for (let i = workParticles.length - 1; i >= 0; i--) {
      const p = workParticles[i];
      p.age += dt;
      if (p.age >= p.life) { workParticles.splice(i, 1); continue; }
      if (p.zone !== zoneId) continue;
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      p.vy += p.grav * dt;
      if (p.floorY && p.y > p.floorY && p.vy > 0) {
        p.y = p.floorY;
        p.vy = -p.vy * 0.38;
        p.vx *= 0.65;
      }
      const ix = Math.round(p.x), iy = Math.round(p.y);
      if (p.shape === 'spark') {
        ctx.fillStyle = p.outline || '#0f172a';
        ctx.fillRect(ix - 1, iy - 1, p.size + 2, p.size + 2);
        ctx.fillStyle = p.age < p.life * 0.38 ? '#ffffff' : p.color;
        ctx.fillRect(ix, iy, p.size, p.size);
      } else if (p.shape === 'twinkle') {
        const s = p.age < p.life * 0.55 ? 1 : 0;
        ctx.fillStyle = p.outline || '#0f172a';
        ctx.fillRect(ix - s, iy - s, 1 + s * 2, 1 + s * 2);
        ctx.fillStyle = p.color;
        if (s > 0) {
          ctx.fillRect(ix, iy - 1, 1, 3);
          ctx.fillRect(ix - 1, iy, 3, 1);
          ctx.fillStyle = '#ffffff';
        }
        ctx.fillRect(ix, iy, 1, 1);
      } else if (p.shape === 'bubble') {
        ctx.fillStyle = '#0c4a6e';
        ctx.fillRect(ix - 1, iy - 1, 3, 3);
        ctx.fillStyle = p.color;
        ctx.fillRect(ix, iy, 1, 1);
      } else if (p.shape === 'chip') {
        ctx.fillStyle = p.outline || '#0f172a';
        ctx.fillRect(ix - 1, iy - 1, p.w + 2, p.h + 2);
        ctx.fillStyle = p.color;
        ctx.fillRect(ix, iy, p.w, p.h);
      } else {
        if (p.size >= 2) {
          ctx.fillStyle = p.outline || '#0f172a';
          ctx.fillRect(ix - 1, iy - 1, p.size + 1, p.size + 1);
        }
        ctx.fillStyle = p.color;
        ctx.fillRect(ix, iy, p.size, p.size);
      }
    }
  }

  // ---- 深海玄武岩与青蓝矿脉石块（彻底取代水下干燥沙黄 bld_prop_stones！） ----
  function drawOceanBasaltBlocks(ctx, footX, footY, scale = 1, opts = {}) {
    const fx = Math.round(footX), fy = Math.round(footY);
    const sc = Math.max(0.35, scale);
    const w = Math.max(12, Math.round(34 * sc));
    const h = Math.max(10, Math.round(24 * sc));
    const dx = Math.round(fx - w * 0.5);
    const dy = Math.round(fy - h + Math.round(h * 0.14));

    if (activeSpriteTracker && opts.track !== false) {
      activeSpriteTracker.add('bld_ocean_basalt_blocks');
    }
    if (!opts.noShadow) {
      drawPixelOvalShadow(ctx, fx, fy, Math.max(5, Math.round(w * 0.44)), Math.max(2, Math.round(w * 0.15)));
    }
    if (opts.isHovered) {
      drawBayerPixelLight(ctx, fx, Math.round(dy + h * 0.5), Math.round(Math.max(w, h) * 0.62), 'rgba(56, 189, 248, 0.56)', 0.46);
    }

    const bd = '#07151f';
    const drawBlock = (bx, by, bw, bh, veinFlip) => {
      const rx = Math.round(bx), ry = Math.round(by);
      const rw = Math.max(4, Math.round(bw)), rh = Math.max(4, Math.round(bh));
      drawOutlinedRect(ctx, rx, ry, rw, rh, '#1b3547', bd);
      // 顶部玄武岩受光面
      px(ctx, rx, ry, '#325a73', rw, Math.max(1, Math.round(rh * 0.36)));
      px(ctx, rx + 1, ry, '#4e7f9c', Math.max(1, rw - 2), 1);
      // 右下暗面斜切
      px(ctx, rx + Math.round(rw * 0.58), ry + Math.round(rh * 0.36), '#0f2331', Math.max(1, rw - Math.round(rw * 0.58)), Math.max(1, rh - Math.round(rh * 0.36)));
      // 青蓝发光矿脉与微晶高光
      const vx = rx + Math.round(rw * (veinFlip ? 0.28 : 0.52));
      const vy = ry + Math.max(1, Math.round(rh * 0.35));
      px(ctx, vx, vy, '#14b8a6', Math.max(1, Math.round(rw * 0.24)), 1);
      px(ctx, vx + (veinFlip ? 1 : -1), vy + 1, '#67e8f9', Math.max(1, Math.round(rw * 0.18)), 1);
    };

    // 2.5D 堆叠三块深海玄武矿块（前左、前右、顶块）
    const bw = Math.round(13 * sc), bh = Math.round(10 * sc);
    drawBlock(fx - bw + 1, fy - bh - 1, bw, bh, false);
    drawBlock(fx - 1, fy - bh, bw, bh, true);
    drawBlock(fx - Math.round(bw * 0.55), fy - Math.round(bh * 1.65), Math.round(bw * 1.05), Math.round(bh * 0.92), false);

    if (opts.isHovered) {
      ctx.save();
      ctx.strokeStyle = '#38bdf8';
      ctx.lineWidth = 1;
      ctx.setLineDash([3, 2]);
      ctx.strokeRect(dx - 0.5, dy - 0.5, w + 1, h + 1);
      ctx.restore();
    }
    return { key: 'bld_ocean_basalt_blocks', x: dx, y: dy, w, h, footX: fx, footY: fy, doorX: fx, doorY: Math.round(fy - h * 0.35) };
  }

  // ---- 总览地图农田/潮汐藻园等轴作物行（告别裸泥/裸沙方格！） ----
  function drawOverviewFarmCrops(ctx, era, isOcean, activePlots, t, viewData) {
    if (activePlots <= 0) return;
    const profile = (viewData && viewData.profile) || {};
    const isFungi = !isOcean && !!profile.isFungi;
    const isCarn = !isOcean && !!profile.isCarnivore;
    const seasonId = (viewData && viewData.season && viewData.season.id) || 'spring';
    const isWinter = seasonId === 'winter';

    const fillIsoQuad = (q, rows, cols, plotIdx) => {
      const [p0, p1, p2, p3] = q;
      for (let r = 0; r < rows; r++) {
        const v = (r + 0.5) / rows;
        const lx = p0[0] + (p3[0] - p0[0]) * v;
        const ly = p0[1] + (p3[1] - p0[1]) * v;
        const rx = p1[0] + (p2[0] - p1[0]) * v;
        const ry = p1[1] + (p2[1] - p1[1]) * v;
        for (let c = 0; c < cols; c++) {
          const u = (c + 0.5) / cols;
          const x = Math.round(lx + (rx - lx) * u);
          const y = Math.round(ly + (ry - ly) * u);
          const sway = Math.round(Math.sin(t * 2.5 + x * 0.14 + y * 0.11 + plotIdx) * 0.7);
          if (isOcean) {
            px(ctx, x - 1, y, '#064e3b', 3, 2);
            const h = ((r + c + plotIdx) % 3 === 0) ? 4 : 3;
            px(ctx, x + sway, y - h + 1, '#0f766e', 2, h);
            px(ctx, x + sway, y - h + 1, ((c + r) & 1) ? '#5eead4' : '#2dd4bf', 2, 1);
            if (((c + r + plotIdx) % 5 === 0) && Math.sin(t * 3.2 + c + r) > 0.25) {
              px(ctx, x + sway, y - h, '#a3e635', 1, 1);
            }
          } else if (isFungi) {
            px(ctx, x, y - 1, '#fef3c7', 1, 2);
            px(ctx, x - 1, y - 3, '#291509', 3, 2);
            px(ctx, x - 1, y - 2, ((r + c) & 1) ? '#f59e0b' : '#d97706', 3, 1);
          } else if (isCarn) {
            px(ctx, x - 1, y - 2, '#291509', 3, 3);
            px(ctx, x, y - 2, '#b91c1c', 2, 2);
            px(ctx, x, y - 2, '#fdba74', 1, 1);
          } else {
            const ripe = (plotIdx % 2 === 0) || activePlots >= 4;
            if (ripe) {
              px(ctx, x - 1, y, '#422006', 3, 2);
              px(ctx, x + sway - 1, y - 3, '#78350f', 3, 3);
              px(ctx, x + sway, y - 3, isWinter ? '#ca8a04' : '#eab308', 2, 2);
              px(ctx, x + sway, y - 3, '#fef08a', 1, 1);
            } else {
              px(ctx, x - 1, y, '#14532d', 3, 2);
              px(ctx, x + sway, y - 2, isWinter ? '#65a30d' : '#22c55e', 2, 2);
              px(ctx, x + sway, y - 2, '#86efac', 1, 1);
            }
          }
        }
      }
    };

    if (!isOcean && era === 1) {
      fillIsoQuad([[36, 154], [116, 154], [142, 192], [28, 196]], 5, 11, 0);
      fillIsoQuad([[42, 194], [134, 192], [114, 212], [54, 212]], 2, 8, 1);
    } else if (!isOcean && era >= 2) {
      const diamonds = [
        [[82, 148], [108, 160], [82, 172], [56, 160]],
        [[36, 172], [64, 184], [38, 198], [12, 186]],
        [[124, 172], [148, 184], [122, 196], [98, 184]],
        [[84, 196], [110, 208], [84, 218], [58, 208]]
      ];
      const showN = Math.min(4, Math.max(2, activePlots));
      for (let i = 0; i < showN; i++) fillIsoQuad(diamonds[i], 3, 6, i);
    } else if (isOcean && era === 1) {
      fillIsoQuad([[56, 156], [134, 168], [146, 200], [30, 196]], 4, 10, 0);
    } else if (isOcean && era === 2) {
      fillIsoQuad([[64, 150], [140, 178], [104, 204], [28, 176]], 4, 9, 0);
    } else {
      fillIsoQuad([[82, 150], [138, 174], [88, 198], [32, 174]], 4, 9, 0);
    }
  }

  // ---- 工业区主铁砧与淬火槽（精雕手绘像素风格：砧角+铁箍橡木墩+炽热铁坯+水波淬火桶） ----
  function drawMasterAnvilProp(ctx, footX, footY, t, isOcean, era = 2) {
    const fx = Math.round(footX), fy = Math.round(footY);
    const bd = isOcean ? '#07151f' : '#0f172a';
    drawPixelOvalShadow(ctx, fx + 2, fy + 1, 15, 4);
    drawOutlinedRect(ctx, fx - 6, fy - 7, 10, 7, isOcean ? '#1e3a4c' : '#78350f', bd);
    px(ctx, fx - 5, fy - 6, isOcean ? '#325a73' : '#92400e', 8, 2);
    px(ctx, fx - 5, fy - 3, isOcean ? '#0e7490' : '#475569', 8, 1);
    px(ctx, fx - 4, fy - 3, isOcean ? '#67e8f9' : '#94a3b8', 2, 1);
    drawOutlinedRect(ctx, fx - 5, fy - 10, 8, 3, era >= 3 ? '#475569' : '#334155', bd);
    drawOutlinedRect(ctx, fx - 8, fy - 13, 14, 4, era >= 3 ? '#64748b' : '#475569', bd);
    px(ctx, fx - 7, fy - 13, era >= 3 ? '#e2e8f0' : '#cbd5e1', 12, 1);
    px(ctx, fx - 7, fy - 12, era >= 3 ? '#94a3b8' : '#64748b', 12, 1);
    px(ctx, fx - 11, fy - 13, bd, 4, 3);
    px(ctx, fx - 10, fy - 12, '#cbd5e1', 3, 1);
    const pulse = Math.sin(t * 6.4) * 0.5 + 0.5;
    px(ctx, fx - 4, fy - 14, bd, 7, 2);
    px(ctx, fx - 3, fy - 14, isOcean ? (pulse > 0.5 ? '#a5f3fc' : '#22d3ee') : (pulse > 0.45 ? '#fef08a' : '#fb923c'), 5, 2);
    if (pulse > 0.55) px(ctx, fx - 2, fy - 14, '#ffffff', 3, 1);
    drawOutlinedRect(ctx, fx + 9, fy - 7, 8, 7, isOcean ? '#164e63' : '#78350f', bd);
    px(ctx, fx + 10, fy - 4, isOcean ? '#0e7490' : '#475569', 6, 1);
    px(ctx, fx + 10, fy - 6, isOcean ? '#22d3ee' : '#38bdf8', 6, 2);
    px(ctx, fx + 11 + (Math.floor(t * 2) & 1), fy - 6, '#e0f2fe', 3, 1);
  }

  // ---- 学院西露台抄经/印刷工坊 & 海洋声纹典藏台（杜绝西露台大片空白！） ----
  function drawAcademyWestScriptorium(ctx, footX, footY, t, isOcean) {
    const fx = Math.round(footX), fy = Math.round(footY);
    const bd = isOcean ? '#07151f' : '#1e293b';
    drawPixelOvalShadow(ctx, fx, fy + 1, 20, 6);
    if (isOcean) {
      // 深海声纹晶柱典藏台
      drawOutlinedRect(ctx, fx - 16, fy - 8, 32, 8, '#164e63', bd);
      px(ctx, fx - 15, fy - 8, '#0e7490', 30, 3);
      px(ctx, fx - 13, fy - 7, '#67e8f9', 26, 1);
      for (let i = -1; i <= 1; i++) {
        const cx = fx + i * 9;
        const ch = i === 0 ? 18 : 13;
        drawOutlinedRect(ctx, cx - 3, fy - 8 - ch, 6, ch, '#0f766e', bd);
        px(ctx, cx - 2, fy - 7 - ch, '#2dd4bf', 4, ch - 2);
        px(ctx, cx - 1, fy - 6 - ch, '#ccfbf1', 2, Math.max(2, ch - 5));
      }
      const pulse = Math.sin(t * 3.8) * 0.5 + 0.5;
      drawBayerPixelLight(ctx, fx, fy - 18, 14, 'rgba(103, 232, 249, 0.58)', 0.34 + pulse * 0.16);
    } else {
      // 帝国学院活字抄经案台 + 书架 + 浑天仪小架
      drawOutlinedRect(ctx, fx - 18, fy - 18, 36, 10, '#78350f', bd);
      px(ctx, fx - 17, fy - 17, '#92400e', 34, 2);
      // 书架彩色卷轴格
      const cols = ['#fef3c7', '#fde68a', '#bae6fd', '#fca5a5', '#fef3c7', '#a7f3d0'];
      for (let i = 0; i < 6; i++) {
        px(ctx, fx - 15 + i * 5, fy - 15, cols[i], 4, 5);
        px(ctx, fx - 15 + i * 5, fy - 13, '#451a03', 4, 1);
      }
      // 前方雕花大理石抄经印刷桌
      drawOutlinedRect(ctx, fx - 16, fy - 7, 32, 7, '#d6d3d1', bd);
      px(ctx, fx - 15, fy - 7, '#f5f5f4', 30, 2);
      // 展开卷轴与青铜压印架
      drawOutlinedRect(ctx, fx - 11, fy - 11, 10, 4, '#fef9c3', bd);
      px(ctx, fx - 10, fy - 10, '#78350f', 7, 1);
      drawOutlinedRect(ctx, fx + 3, fy - 13, 10, 6, '#92400e', bd);
      px(ctx, fx + 5, fy - 16, bd, 6, 3);
      px(ctx, fx + 6, fy - 15, '#eab308', 4, 2);
      if (Math.sin(t * 4.4) > 0.35) {
        px(ctx, fx + 8, fy - 16, '#fef08a', 2, 1);
      }
    }
  }

  // ---- 帝国学院北大理石高台翼侧灯柱与学者讲台 ----
  function drawAcademyPlinthAccents(ctx, t) {
    const wings = [164, 252];
    for (let i = 0; i < wings.length; i++) {
      const wx = wings[i], wy = 58;
      drawPixelOvalShadow(ctx, wx, wy + 1, 6, 2);
      drawOutlinedRect(ctx, wx - 3, wy - 10, 6, 10, '#e7e5e4', '#1e293b');
      px(ctx, wx - 2, wy - 10, '#fafaf9', 4, 2);
      drawOutlinedRect(ctx, wx - 4, wy - 13, 8, 3, '#b45309', '#1e293b');
      const fl = Math.sin(t * 7.2 + i * 2.1) > 0 ? 1 : 0;
      px(ctx, wx - 1, wy - 15 - fl, '#f59e0b', 3, 2 + fl);
      px(ctx, wx, wy - 15, '#fef08a', 1, 1);
    }
  }

  // ---- E1 Ocean center 东北圆台柔和海床礁缘过渡 ----
  function drawOceanTerraceRimBlend(ctx, cx, cy, rx, ry, t) {
    const ix = Math.round(cx), iy = Math.round(cy);
    const minY = Math.max(0, iy - ry - 6), maxY = Math.min(WORLD_H - 1, iy + ry + 6);
    const minX = Math.max(0, ix - rx - 6), maxX = Math.min(WORLD_W - 1, ix + rx + 6);
    for (let y = minY; y <= maxY; y++) {
      const bRow = BAYER4[y & 3];
      const dy = (y - iy) / ry;
      for (let x = minX; x <= maxX; x++) {
        const dx = (x - ix) / rx;
        const r = Math.hypot(dx, dy);
        if (r > 0.84 && r < 1.22) {
          const edge = 1 - Math.abs(r - 1.0) / 0.22;
          if (edge * 0.78 > bRow[x & 3]) {
            ctx.fillStyle = r > 0.98 ? 'rgba(12, 74, 110, 0.62)' : 'rgba(20, 184, 166, 0.28)';
            ctx.fillRect(x, y, 1, 1);
          }
        }
      }
    }
    const accents = [
      [cx - rx + 3, cy + 7], [cx + rx - 5, cy + 5],
      [cx - 18, cy + ry - 1], [cx + 2, cy + ry + 1], [cx + 18, cy + ry - 2]
    ];
    for (let i = 0; i < accents.length; i++) {
      const ax = Math.round(accents[i][0]), ay = Math.round(accents[i][1]);
      px(ctx, ax - 3, ay, '#0c4a6e', 6, 2);
      px(ctx, ax - 1, ay - 1, i % 2 === 0 ? '#14b8a6' : '#0284c7', 3, 2);
      if (Math.sin(t * 2.4 + i) > 0.25) px(ctx, ax, ay - 1, '#99f6e4', 1, 1);
    }
  }

  // ---- E3 Ocean industry 建筑与章鱼底层青蓝导管脉冲（底图橙线已像素级转换为青蓝，此处仅加柔和流动脉点！） ----
  function drawOceanIndustryConduits(ctx, t) {
    const segs = [
      [126, 146, 198, 152],
      [304, 146, 224, 152],
      [154, 194, 286, 194],
      [152, 182, 198, 160],
      [288, 182, 224, 160]
    ];
    for (let s = 0; s < segs.length; s++) {
      const [x0, y0, x1, y1] = segs[s];
      const u = (t * 0.42 + s * 0.21) % 1;
      const mx = Math.round(x0 + (x1 - x0) * u);
      const my = Math.round(y0 + (y1 - y0) * u);
      px(ctx, mx - 1, my, '#0e7490', 3, 1);
      px(ctx, mx, my, '#a5f3fc', 2, 1);
    }
  }

  // =========================================================================
  // 6. 100% 手绘像素建筑/奇观/活态实体渲染库（严格 OCEAN_SAFE_SPRITES 守卫！）
  // =========================================================================
  function getUpgradedSpriteKey(bldId, state, profile) {
    if (DATA && DATA.getBuildingDisplay) {
      const disp = DATA.getBuildingDisplay(bldId, state, profile);
      if (disp && disp.sprite) return disp.sprite;
    }
    return null;
  }

  function drawBuildingSprite(ctx, key, footX, footY, scale = 1, opts = {}) {
    if (!key) return null;
    if (opts.isOcean && key === 'bld_prop_stones') {
      return drawOceanBasaltBlocks(ctx, footX, footY, scale, opts);
    }
    if (opts.isOcean && !OCEAN_SAFE_SPRITES.has(key)) return null;
    const img = getImageByKey(key);
    if (!isImgReady(img)) return null;

    if (activeSpriteTracker && opts.track !== false) {
      activeSpriteTracker.add(key);
    }

    const meta = BLD_SPRITE_META[key] || {};
    const dw = Math.max(4, Math.round(img.naturalWidth * scale));
    const dh = Math.max(4, Math.round(img.naturalHeight * scale));
    const footInset = opts.footInset !== undefined
      ? Math.round(opts.footInset)
      : Math.round(dh * (meta.footInsetRatio !== undefined ? meta.footInsetRatio : 0.06));
    const fx = Math.round(footX);
    const fy = Math.round(footY);
    const dx = Math.round(footX - dw * 0.5);
    const dy = Math.round(footY - dh + footInset);

    if (!opts.noShadow) {
      const sRx = opts.shadowRx !== undefined ? Math.round(opts.shadowRx) : Math.max(4, Math.round(dw * (meta.shadowRxRatio || 0.44)));
      const sRy = opts.shadowRy !== undefined ? Math.round(opts.shadowRy) : Math.max(2, Math.round(dw * (meta.shadowRyRatio || 0.14)));
      const sYOff = opts.shadowYOff !== undefined ? Math.round(opts.shadowYOff) : Math.round((meta.shadowYOff || 0) * scale);
      drawPixelOvalShadow(ctx, fx, fy + sYOff, sRx, sRy);
    }

    if (opts.isHovered) {
      const hoverCol = opts.isOcean ? 'rgba(56, 189, 248, 0.56)' : 'rgba(250, 204, 21, 0.54)';
      drawBayerPixelLight(ctx, fx, Math.round(dy + dh * 0.52), Math.round(Math.max(dw, dh) * 0.62), hoverCol, 0.46);
    }

    ctx.save();
    ctx.imageSmoothingEnabled = false;
    if (opts.alpha !== undefined && opts.alpha < 1) ctx.globalAlpha = opts.alpha;
    if (opts.flipX) {
      ctx.translate(fx, dy);
      ctx.scale(-1, 1);
      ctx.drawImage(img, -Math.round(dw * 0.5), 0, dw, dh);
    } else {
      ctx.drawImage(img, dx, dy, dw, dh);
    }
    ctx.restore();

    if (opts.isHovered) {
      ctx.save();
      ctx.strokeStyle = opts.isOcean ? '#38bdf8' : '#facc15';
      ctx.lineWidth = 1;
      ctx.setLineDash([3, 2]);
      ctx.strokeRect(dx - 0.5, dy - 0.5, dw + 1, dh + 1);
      ctx.restore();
    }

    return {
      key, x: dx, y: dy, w: dw, h: dh, footX: fx, footY: fy,
      doorX: Math.round(dx + dw * (meta.doorOffX !== undefined ? meta.doorOffX : 0.5)),
      doorY: Math.round(dy + dh * (meta.doorOffY !== undefined ? meta.doorOffY : 0.72))
    };
  }

  function drawActorSprite(ctx, key, cx, cy, w, h, opts = {}) {
    if (!key) return null;
    if (opts.isOcean && !OCEAN_SAFE_SPRITES.has(key)) return null;
    const img = getImageByKey(key);
    if (!isImgReady(img)) return null;

    if (activeActorTracker && opts.track !== false) {
      activeActorTracker.add(key);
    }

    const dw = Math.max(4, Math.round(w || img.naturalWidth));
    const dh = Math.max(4, Math.round(h || img.naturalHeight));
    const ix = Math.round(cx), iy = Math.round(cy);

    if (opts.shadow) {
      const sRx = Math.max(4, Math.round(dw * (opts.shadowRxRatio || 0.38)));
      const sRy = Math.max(2, Math.round(dh * (opts.shadowRyRatio || 0.15)));
      drawPixelOvalShadow(ctx, ix, iy + Math.round(dh * 0.42 + (opts.shadowYOff || 0)), sRx, sRy);
    }
    if (opts.isHovered) {
      drawBayerPixelLight(ctx, ix, iy, Math.round(Math.max(dw, dh) * 0.65),
        opts.isOcean ? 'rgba(56, 189, 248, 0.58)' : 'rgba(250, 204, 21, 0.58)', 0.48);
    }
    if (opts.swim) {
      drawSwimmingSpritePx(ctx, img, ix, iy, dw, dh, opts.t || 0, opts.freq || 5.2, opts.amp || 0.9, !!opts.flipX);
    } else {
      drawCrispSpritePx(ctx, img, ix, iy, dw, dh, !!opts.flipX, opts.alpha !== undefined ? opts.alpha : 1, opts.scaleX || 1, opts.scaleY || 1);
    }
    if (opts.isHovered) {
      ctx.save();
      ctx.strokeStyle = opts.isOcean ? '#38bdf8' : '#facc15';
      ctx.lineWidth = 1;
      ctx.setLineDash([3, 2]);
      ctx.strokeRect(Math.round(ix - dw * 0.5) - 0.5, Math.round(iy - dh * 0.5) - 0.5, dw + 1, dh + 1);
      ctx.restore();
    }
    return { key, x: Math.round(ix - dw * 0.5), y: Math.round(iy - dh * 0.5), w: dw, h: dh };
  }

  function drawFlutteringBanner(ctx, x, y, t, isOcean, scale = 1, seed = 0, imperial = false) {
    const ix = Math.round(x), iy = Math.round(y);
    const poleH = Math.max(5, Math.round(10 * scale));
    const bd = isOcean ? '#0a161d' : '#1e293b';
    const poleCol = isOcean ? '#14b8a6' : (imperial ? '#64748b' : '#b45309');
    const flagMain = isOcean ? (imperial ? '#0284c7' : '#0f766e') : (imperial ? '#b91c1c' : '#c2410c');
    const flagHi = isOcean ? '#67e8f9' : '#facc15';
    const flagTip = isOcean ? '#e0f2fe' : '#fef08a';
    px(ctx, ix - 1, iy - poleH, bd, 3, poleH + 1);
    px(ctx, ix, iy - poleH + 1, poleCol, 1, poleH - 1);
    px(ctx, ix, iy - poleH, flagTip, 1, 1);
    const segs = scale >= 0.7 ? 3 : 2;
    const segW = Math.max(2, Math.round(2.4 * scale));
    const segH = Math.max(2, Math.round(3.4 * scale));
    for (let s = 0; s < segs; s++) {
      const wave = Math.round(Math.sin(t * (isOcean ? 3.4 : 5.4) + seed - s * 1.1) * (0.7 + s * 0.45));
      const fx = ix + 1 + s * segW;
      const fy = iy - poleH + 1 + wave;
      const col = s === segs - 1 ? flagTip : (s === 1 ? flagHi : flagMain);
      px(ctx, fx, fy - 1, bd, segW + 1, segH + 2);
      px(ctx, fx, fy, col, segW, Math.max(1, segH - (s === segs - 1 ? 1 : 0)));
    }
  }

  // ---- 统一原地换代住房渲染（housing / mansion 自动随科技切换 T1→T2→T3 像素精灵！） ----
  function drawUnifiedHousing(ctx, x, y, bldId, state, profile, sw, t, scale = 1) {
    const isOcean = !!(profile && profile.isAquatic);
    const key = getUpgradedSpriteKey(bldId, state, profile);
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean });
    if (!box) return null;
    const glow = sw.warmGlow;
    if (!isOcean && sw.winter > 0.28) drawRoofFrostAccent(ctx, box, sw.winter);
    if (glow > 0.14 || isOcean) {
      const isLarge = bldId === 'mansion';
      const eff = isOcean ? Math.max(0.26, glow) : glow;
      const r = Math.max(7, Math.round((isLarge ? 18 : 13) * scale * (0.68 + eff * 0.42)));
      const col = isOcean ? 'rgba(56, 189, 248, 0.60)' : 'rgba(251, 191, 36, 0.68)';
      drawBayerPixelLight(ctx, box.doorX, box.doorY, r, col, 0.22 + eff * 0.38);
      if (glow > 0.20 && scale >= 0.40) {
        const wc = isOcean ? '#bae6fd' : '#fef08a';
        const sz = scale >= 0.62 ? 2 : 1;
        px(ctx, box.doorX - 1, box.doorY - 1, wc, sz, sz);
        if (isLarge) {
          px(ctx, box.x + Math.round(box.w * 0.32), box.y + Math.round(box.h * 0.48), wc, sz, sz);
          px(ctx, box.x + Math.round(box.w * 0.64), box.y + Math.round(box.h * 0.48), wc, sz, sz);
        }
      }
      if (!isOcean && sw.winter > 0.42 && scale >= 0.65) {
        drawSmokePuffs(ctx, box.footX + Math.round(box.w * 0.14), box.y + Math.round(box.h * 0.12), t, scale * 0.66, 2, (x + y) * 0.013);
      }
    }
    return box;
  }

  // ---- 统一原地升级冶炼建筑（Era 1 陶窑 → Era 2 青铜铸坊 → Era 3 双轴鼓风高炉） ----
  function drawUnifiedSmelter(ctx, x, y, state, profile, sw, t, scale = 1, isHovered = false, forceBronzeFurnace = false) {
    const isOcean = !!(profile && profile.isAquatic);
    let key = getUpgradedSpriteKey('smelter', state, profile);
    if (forceBronzeFurnace && key === 'bld_b_foundry') key = 'bld_b_furnace';
    if (forceBronzeFurnace && key === 'bld_b_ocean_foundry') key = 'bld_b_ocean_furnace';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;

    const steelActive = !!(state && state.techs && state.techs.blast_furnace_tech && state.furnace && state.furnace.steelMode > 0);
    const boosted = !!(state && state.buffs && state.buffs.furnace > 0);
    const pulse = Math.sin(t * (steelActive ? 11.2 : 8.2)) * 0.5 + 0.5;
    const inten = (steelActive ? 1.30 : 1.0) * (boosted ? 1.18 : 1.0) + Math.min(0.4, sceneSim.smelterFlare * 0.5);
    const glowR = Math.round((18 + sw.warmGlow * 9) * scale * inten);

    if (isOcean) {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, glowR,
        steelActive ? 'rgba(56, 189, 248, 0.78)' : 'rgba(45, 212, 191, 0.68)', 0.48 + sw.warmGlow * 0.16);
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.34), Math.round(glowR * 0.62),
        'rgba(254, 240, 138, 0.58)', (steelActive ? 0.46 : 0.32) + pulse * 0.12);
      if (scale >= 0.56) px(ctx, box.doorX - 1, box.doorY - 1, pulse > 0.45 ? '#fef9c3' : '#67e8f9', 3, 2);
      drawVentBubbles(ctx, box.footX, box.y + Math.round(box.h * 0.10), t, scale, scale >= 0.65 ? (steelActive ? 8 : 6) : 3, 0.25);
    } else {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, glowR,
        steelActive ? 'rgba(251, 146, 60, 0.84)' : 'rgba(249, 115, 22, 0.72)', 0.50 + sw.warmGlow * 0.18);
      if (scale >= 0.56) {
        px(ctx, box.doorX - 1, box.doorY - 1, pulse > 0.5 ? '#ffffff' : '#fef08a', scale >= 0.75 ? 4 : 2, 2);
      }
      const chimX = box.x + Math.round(box.w * 0.48);
      const chimY = box.y + Math.round(box.h * 0.08);
      if (key === 'bld_i_furnace') {
        // 铁器鼓风高炉扩张像素烟圈
        const rings = scale >= 0.62 ? 4 : 2;
        for (let k = 0; k < rings; k++) {
          const ph = (t * (steelActive ? 0.92 : 0.66) + k / rings) % 1;
          const rx = Math.max(2, Math.round((2.0 + ph * 4.5) * scale));
          const ry = Math.max(1, Math.round((1.0 + ph * 1.8) * scale));
          const sx = chimX + Math.round(Math.sin(t * 2.2 + k * 1.9) * (1.8 + ph * 4.5) * scale);
          const sy = chimY - Math.round((2 + ph * 22) * scale);
          const col = `rgba(226, 232, 240, ${((1 - ph) * 0.78).toFixed(2)})`;
          px(ctx, sx - rx + 1, sy - ry, col, rx * 2 - 2, 1);
          px(ctx, sx - rx + 1, sy + ry, col, rx * 2 - 2, 1);
          px(ctx, sx - rx, sy - ry + 1, col, 1, Math.max(1, ry * 2 - 1));
          px(ctx, sx + rx - 1, sy - ry + 1, col, 1, Math.max(1, ry * 2 - 1));
        }
      } else {
        drawSmokePuffs(ctx, chimX, chimY, t, scale * 1.05, scale >= 0.65 ? 5 : 3, 0.17);
      }
      if (scale >= 0.62 && (steelActive || boosted || pulse > 0.55)) {
        const spCnt = steelActive ? 4 : 2;
        for (let s = 0; s < spCnt; s++) {
          const ph = (t * 1.55 + s * 0.27) % 1;
          px(ctx, chimX + Math.round(Math.cos(t * 6.5 + s * 2.2) * 5.5 * scale), chimY - Math.round(ph * 18 * scale), s === 0 ? '#ffffff' : '#fef08a', 1, 1);
        }
      }
    }
    return box;
  }

  // ---- 统一原地升级港务码头（Era 2 河港商栈带摇曳吊臂 → Era 3 帝国大港带商旗/航标） ----
  function drawUnifiedWharf(ctx, x, y, state, profile, sw, t, scale = 1, isHovered = false) {
    const isOcean = !!(profile && profile.isAquatic);
    const key = getUpgradedSpriteKey('harbor_wharf', state, profile);
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;

    // 摇曳吊臂动画（青铜与铁器港口皆具活力！）
    if (scale >= 0.42) {
      const sway = Math.sin(t * 1.45) * (scale >= 0.7 ? 2.4 : 1.2);
      const lift = Math.sin(t * 1.45 + 0.8) * (scale >= 0.7 ? 2.2 : 1.0);
      const baseX = box.x + Math.round(box.w * 0.76);
      const baseY = box.y + Math.round(box.h * 0.46);
      const mastH = Math.max(5, Math.round(12 * scale));
      const tipX = Math.round(baseX + (scale >= 0.7 ? 10 : 6) + sway);
      const tipY = Math.round(baseY - mastH - 2 + Math.abs(sway) * 0.35);
      const bd = isOcean ? '#0a161d' : '#1e293b';
      const armCol = isOcean ? '#38bdf8' : (key === 'bld_i_port' ? '#64748b' : '#b45309');
      px(ctx, baseX - 1, baseY - mastH, bd, 3, mastH + 1);
      px(ctx, baseX, baseY - mastH + 1, armCol, 1, mastH - 1);
      const steps = Math.max(5, Math.round(10 * scale));
      for (let i = 0; i <= steps; i++) {
        const u = i / steps;
        const ax = Math.round(baseX + (tipX - baseX) * u);
        const ay = Math.round((baseY - mastH + 2) + (tipY - (baseY - mastH + 2)) * u);
        px(ctx, ax, ay - 1, bd, 2, 3);
        px(ctx, ax, ay, i === steps ? (isOcean ? '#e0f2fe' : '#fef08a') : armCol, 1, 1);
      }
      const ropeLen = Math.max(3, Math.round((6 + lift) * scale));
      const cargoX = tipX + Math.round(Math.sin(t * 2.2) * 0.7);
      px(ctx, tipX, tipY + 1, isOcean ? '#99f6e4' : '#e7e5e4', 1, ropeLen);
      const cw = Math.max(3, Math.round(5 * scale)), ch = Math.max(2, Math.round(4 * scale));
      drawOutlinedRect(ctx, cargoX - Math.floor(cw / 2), tipY + ropeLen, cw, ch, isOcean ? '#0284c7' : '#d97706', bd);
      px(ctx, cargoX - Math.floor(cw / 2) + 1, tipY + ropeLen + 1, isOcean ? '#67e8f9' : '#fef08a', Math.max(1, cw - 2), 1);
    }

    if (scale >= 0.45 && (key === 'bld_i_port' || key === 'bld_i_ocean_port')) {
      drawFlutteringBanner(ctx, box.x + Math.round(box.w * 0.24), box.y + Math.round(box.h * 0.20), t, isOcean, scale * 0.88, 1.4, true);
    }
    if (sceneSim.wharfFlash > 0) {
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.50), Math.round(24 * scale),
        isOcean ? 'rgba(103, 232, 249, 0.74)' : 'rgba(254, 240, 138, 0.74)', 0.64);
    } else if (sw.warmGlow > 0.14 || isOcean) {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((12 + sw.warmGlow * 7) * scale),
        isOcean ? 'rgba(56, 189, 248, 0.56)' : 'rgba(251, 191, 36, 0.56)', 0.24 + sw.warmGlow * 0.32);
    }
    return box;
  }

  // ---- 统一原地升级军事防御（Era 1 哨塔 → Era 2 兵营/城墙 → Era 3 铁甲要塞，飘扬战旗！） ----
  function drawUnifiedFortress(ctx, x, y, state, profile, sw, t, scale = 1, isHovered = false) {
    const isOcean = !!(profile && profile.isAquatic);
    const key = getUpgradedSpriteKey('fortress', state, profile);
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const hasRaid = !!(state && state.raid);
    const boosted = !!(state && state.buffs && state.buffs.drill > 0);
    const isImp = key === 'bld_i_fortress' || key === 'bld_i_ocean_fortress';
    if (scale >= 0.42 && key !== 'bld_watchtower' && key !== 'bld_ocean_tower') {
      drawFlutteringBanner(ctx, box.x + Math.round(box.w * (isImp ? 0.48 : 0.24)), box.y + Math.round(box.h * 0.18), t, isOcean, scale * 0.94, 2.2, isImp);
    }
    if (hasRaid || sceneSim.drillFlash > 0 || boosted) {
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.42), Math.round(26 * scale),
        hasRaid ? 'rgba(244, 63, 94, 0.70)' : (isOcean ? 'rgba(56, 189, 248, 0.66)' : 'rgba(251, 113, 133, 0.60)'),
        hasRaid || sceneSim.drillFlash > 0 ? 0.62 : 0.44);
    } else if (sw.warmGlow > 0.14 || isOcean) {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((12 + sw.warmGlow * 7) * scale),
        isOcean ? 'rgba(56, 189, 248, 0.58)' : 'rgba(251, 191, 36, 0.58)', 0.24 + sw.warmGlow * 0.32);
    }
    return box;
  }

  // ---- 水车磨坊 / 潮汐轮机站（6 辐旋转水车+水花 / 双对转 4 叶转子+青电光环，动力模式大幅提速！） ----
  function drawWatermillSprite(ctx, x, y, t, isOcean, sw, powerSlots, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_i_ocean_turbine' : 'bld_i_watermill';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const isPowerMode = powerSlots > 0 || (lastState && lastState.buffs && lastState.buffs.mill > 0);
    const spinSpd = isPowerMode ? 8.2 : 3.2;

    if (isOcean) {
      const t1x = box.x + Math.round(box.w * 0.30);
      const t2x = box.x + Math.round(box.w * 0.70);
      const ty = box.y + Math.round(box.h * 0.66);
      const rad = Math.max(3, Math.round(6.5 * scale));
      const bladeCol = isPowerMode ? '#38bdf8' : '#2dd4bf';
      const tipCol = isPowerMode ? '#ffffff' : '#ccfbf1';
      const ringR = rad + Math.round((1.5 + Math.sin(t * (isPowerMode ? 8 : 3.5)) * 1.2) * scale);
      for (let a = 0; a < 10; a++) {
        const ang = (a / 10) * Math.PI * 2 + t * (isPowerMode ? 2.8 : 1.1);
        if ((a & 1) === 0 || isPowerMode) {
          px(ctx, t1x + Math.round(Math.cos(ang) * ringR), ty + Math.round(Math.sin(ang) * ringR * 0.78), 'rgba(103, 232, 249, 0.76)', 1, 1);
          px(ctx, t2x + Math.round(Math.cos(-ang) * ringR), ty + Math.round(Math.sin(-ang) * ringR * 0.78), 'rgba(103, 232, 249, 0.76)', 1, 1);
        }
      }
      for (let k = 0; k < 4; k++) {
        const a1 = t * spinSpd + (k * Math.PI) / 2;
        const a2 = -t * spinSpd + (k * Math.PI) / 2;
        for (let r = 2; r <= rad; r += 2) {
          px(ctx, t1x + Math.round(Math.cos(a1) * r), ty + Math.round(Math.sin(a1) * r * 0.78), r >= rad - 1 ? tipCol : bladeCol, 2, 1);
          px(ctx, t2x + Math.round(Math.cos(a2) * r), ty + Math.round(Math.sin(a2) * r * 0.78), r >= rad - 1 ? tipCol : bladeCol, 2, 1);
        }
      }
      px(ctx, t1x - 1, ty - 1, '#0f172a', 3, 3); px(ctx, t1x, ty, tipCol, 1, 1);
      px(ctx, t2x - 1, ty - 1, '#0f172a', 3, 3); px(ctx, t2x, ty, tipCol, 1, 1);
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.34), Math.round((isPowerMode ? 24 : 15) * scale),
        isPowerMode ? 'rgba(56, 189, 248, 0.72)' : 'rgba(45, 212, 191, 0.52)', isPowerMode ? 0.58 : 0.40);
    } else {
      const wx = box.x + Math.round(box.w * 0.76);
      const wy = box.y + Math.round(box.h * 0.64);
      const rad = Math.max(3, Math.round(7.5 * scale));
      for (let a = 0; a < 12; a++) {
        const ang = (a / 12) * Math.PI * 2;
        px(ctx, wx + Math.round(Math.cos(ang) * rad), wy + Math.round(Math.sin(ang) * rad * 0.92), '#1e293b', 2, 2);
      }
      for (let k = 0; k < 6; k++) {
        const ang = t * spinSpd + (k * Math.PI) / 3;
        const spokeCol = isPowerMode ? (k % 2 === 0 ? '#bae6fd' : '#64748b') : (k % 2 === 0 ? '#d97706' : '#92400e');
        for (let r = 2; r <= rad; r += 2) {
          px(ctx, wx + Math.round(Math.cos(ang) * r), wy + Math.round(Math.sin(ang) * r * 0.92), spokeCol, 1, 1);
        }
        px(ctx, wx + Math.round(Math.cos(ang) * (rad + 1)), wy + Math.round(Math.sin(ang) * (rad + 1) * 0.92), isPowerMode ? '#38bdf8' : '#cbd5e1', 2, 1);
      }
      px(ctx, wx - 1, wy - 1, '#0f172a', 3, 3);
      px(ctx, wx, wy, isPowerMode ? '#7dd3fc' : '#facc15', 1, 1);
      const dropCnt = scale >= 0.62 ? (isPowerMode ? 7 : 4) : 2;
      for (let k = 0; k < dropCnt; k++) {
        const ph = (t * (isPowerMode ? 2.6 : 1.4) + k / dropCnt) % 1;
        const sx = wx + Math.round(Math.cos(k * 2.1 + t * 4.5) * 6.5 * scale);
        const sy = wy + Math.round((rad + 1 - Math.sin(ph * Math.PI) * 8) * scale);
        px(ctx, sx, sy, k % 2 === 0 ? '#e0f2fe' : '#38bdf8', 2, 1);
      }
      if (isPowerMode) drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.48), Math.round(20 * scale), 'rgba(56, 189, 248, 0.56)', 0.46);
      else if (sw.warmGlow > 0.14) drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((12 + sw.warmGlow * 6) * scale), 'rgba(251, 191, 36, 0.56)', 0.24 + sw.warmGlow * 0.30);
    }
    if (sceneSim.millFlash > 0) {
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.48), Math.round(24 * scale), 'rgba(125, 211, 252, 0.76)', 0.64);
    }
    return box;
  }

  // ---- 实验蒸汽锅炉 / 热泉超压涡轮 ----
  function drawSteamBoilerSprite(ctx, x, y, t, isOcean, sw, active, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_i_ocean_boiler' : 'bld_i_boiler';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const cadence = Math.pow(Math.max(0, Math.sin(t * (active ? 6.2 : 3.4))), 2);
    if (isOcean) {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((15 + sw.warmGlow * 9 + cadence * 3) * scale), 'rgba(56, 189, 248, 0.68)', 0.44 + sw.warmGlow * 0.22);
      drawVentBubbles(ctx, box.x + Math.round(box.w * 0.50), box.y + Math.round(box.h * 0.12), t, scale, scale >= 0.65 ? 7 : 3, 0.6);
    } else {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((14 + sw.warmGlow * 10 + cadence * 3) * scale), 'rgba(251, 146, 60, 0.74)', 0.46 + sw.warmGlow * 0.24);
      const stX = box.x + Math.round(box.w * 0.64), stY = box.y + Math.round(box.h * 0.08);
      const puffs = scale >= 0.65 ? 6 : 3;
      for (let k = 0; k < puffs; k++) {
        const ph = (t * (active ? 1.28 : 0.72) + k / puffs) % 1;
        const sx = stX + Math.round(Math.sin(t * 2.8 + k * 2.0) * (1.5 + ph * 5.0) * scale);
        const sy = stY - Math.round((2 + ph * 23) * scale);
        const pw = Math.max(2, Math.round((2.2 + ph * 3.6) * scale));
        const col = ph > 0.72 ? 'rgba(241,245,249,0.42)' : (ph > 0.38 ? 'rgba(248,250,252,0.74)' : 'rgba(255,255,255,0.92)');
        px(ctx, sx - Math.floor(pw / 2), sy, col, pw, Math.max(1, Math.round((1.8 + ph * 2.2) * scale)));
      }
    }
    return box;
  }

  // ---- 观星天文台 / 晶镜观潮台 ----
  function drawObservatorySprite(ctx, x, y, t, isOcean, sw, powered, boosted, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_i_ocean_observatory' : 'bld_i_observatory';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const lensX = box.x + Math.round(box.w * (isOcean ? 0.54 : 0.62));
    const lensY = box.y + Math.round(box.h * (isOcean ? 0.18 : 0.22));
    const pulse = Math.sin(t * 4.0) * 0.5 + 0.5;
    if (scale >= 0.55) {
      const sx = box.footX + Math.round(Math.sin(t * (powered ? 1.8 : 0.9)) * box.w * 0.18);
      const sy = box.y + Math.round(box.h * 0.24);
      px(ctx, sx, sy - 2, isOcean ? '#67e8f9' : '#e0f2fe', 1, Math.max(3, Math.round(6 * scale)));
      if (pulse > 0.4) px(ctx, sx, sy, '#ffffff', 2, 1);
    }
    if (powered || boosted || sceneSim.obsFlash > 0 || sw.warmGlow > 0.14 || isOcean) {
      const r = Math.round(((sceneSim.obsFlash > 0 ? 28 : (powered || boosted ? 22 : 14 + sw.warmGlow * 6)) + pulse * 3) * scale);
      drawBayerPixelLight(ctx, lensX, lensY, r, isOcean ? 'rgba(56, 189, 248, 0.74)' : 'rgba(125, 211, 252, 0.68)', sceneSim.obsFlash > 0 ? 0.66 : 0.48);
      if (scale >= 0.55 && (powered || boosted || sceneSim.obsFlash > 0 || sw.warmGlow > 0.4)) {
        const beamAng = isOcean ? (-0.5 + Math.sin(t * 1.1) * 0.35) : (-0.75 + Math.sin(t * 0.85) * 0.30);
        drawBayerRotatingBeam(ctx, lensX, lensY, beamAng, Math.round(38 * scale), 0.18,
          isOcean ? 'rgba(103, 232, 249, 0.48)' : 'rgba(224, 242, 254, 0.48)', 0.42 + sw.warmGlow * 0.18);
      }
    }
    return box;
  }

  // ---- 驯化畜栏（陆地绵羊 spr_livestock_sheep / 水下鱼群 spr_reef_fish） ----
  function drawPastureSprite(ctx, x, y, t, isOcean, sw, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_ocean_pen' : 'bld_pasture';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    if (!box) return null;
    const cnt = scale >= 0.65 ? 3 : 2;
    for (let i = 0; i < cnt; i++) {
      const ang = t * (isOcean ? (0.85 + i * 0.25) : (0.42 + i * 0.16)) + i * 2.15;
      const ax = Math.round(box.footX + Math.cos(ang) * box.w * (0.24 + (i % 2) * 0.08));
      const ay = Math.round(box.y + box.h * 0.56 + Math.sin(ang) * box.h * 0.14);
      const flip = -Math.sin(ang) < 0;
      if (isOcean) {
        drawActorSprite(ctx, 'spr_reef_fish', ax, ay, Math.max(9, Math.round(14 * scale)), Math.max(7, Math.round(11 * scale)), { isOcean: true, flipX: flip, swim: true, t: t + i, freq: 6.2, amp: 0.7 });
      } else {
        const hop = Math.abs(Math.sin(t * 3.8 + i * 1.9)) * (scale >= 0.65 ? 1.4 : 0.7);
        drawActorSprite(ctx, 'spr_livestock_sheep', ax, ay - hop, Math.max(9, Math.round(15 * scale)), Math.max(8, Math.round(13 * scale)), { isOcean: false, flipX: flip, shadow: scale >= 0.65 });
      }
    }
    if (sceneSim.pastureFlash > 0) {
      drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.50), Math.round(22 * scale), isOcean ? 'rgba(94, 234, 212, 0.72)' : 'rgba(254, 240, 138, 0.72)', 0.62);
    }
    return box;
  }

  // ---- 统一四阶奇观渲染器（支持石器巨石星阵 / 青铜阶梯塔 / 铁器旋转钢铁灯塔 & 先祖永久留存！） ----
  function drawEraWonder(ctx, wonderEra, x, y, ws, t, isOcean, sw, opts = {}) {
    const ix = Math.round(x), iy = Math.round(y);
    const isOverview = !!opts.isOverview;
    const isAncestral = !!opts.isAncestral;
    const isHovered = !!opts.isHovered;
    const pulseBoost = sceneSim.wonderPulse > 0 ? 1.32 : 1.0;

    if (ws <= 0) {
      const sc = isOverview ? 0.52 : 1.0;
      const rx = Math.round(25 * sc), ry = Math.round(9 * sc), cy = iy - Math.round(5 * sc);
      drawPixelOvalShadow(ctx, ix, cy + Math.round(3 * sc), rx + 2, ry + 1);
      const stFill = isOcean ? '#1e3a4c' : (wonderEra === 3 ? '#94a3b8' : (wonderEra === 2 ? '#c4a97e' : '#a8a29e'));
      const stHi = isOcean ? '#67e8f9' : '#fef3c7';
      const stBd = isOcean ? '#0a161d' : '#1e293b';
      for (let i = 0; i < 12; i++) {
        const ang = (i / 12) * Math.PI * 2;
        const sx = Math.round(ix + Math.cos(ang) * rx), sy = Math.round(cy + Math.sin(ang) * ry);
        const swW = Math.max(2, Math.round(4 * sc)), shH = Math.max(2, Math.round(3 * sc));
        drawOutlinedRect(ctx, sx - Math.floor(swW / 2), sy - Math.floor(shH / 2), swW, shH, stFill, stBd);
        px(ctx, sx - Math.floor(swW / 2), sy - Math.floor(shH / 2), stHi, Math.max(1, swW - 1), 1);
      }
      const stakes = [[-rx, 0], [rx, 0], [0, -ry], [0, ry]];
      const poleH = Math.max(4, Math.round(10 * sc));
      for (let i = 0; i < stakes.length; i++) {
        const pxX = ix + stakes[i][0], pxY = cy + stakes[i][1];
        px(ctx, pxX - 1, pxY - poleH, stBd, 3, poleH + 1);
        px(ctx, pxX, pxY - poleH + 1, isOcean ? '#0284c7' : '#78350f', 1, poleH - 1);
        px(ctx, pxX + 1, pxY - poleH, isOcean ? '#67e8f9' : (i % 2 === 0 ? '#facc15' : '#38bdf8'), Math.max(2, Math.round(3 * sc)), 2);
      }
      drawBayerPixelLight(ctx, ix, cy - Math.round(2 * sc), Math.round((isOverview ? 16 : 26) * pulseBoost),
        isOcean ? 'rgba(56, 189, 248, 0.46)' : 'rgba(254, 240, 138, 0.44)', (0.34 + Math.sin(t * 2.8) * 0.08) * pulseBoost);
      return null;
    }

    const isS2 = ws >= 3;
    let key;
    if (wonderEra === 1) {
      key = isOcean ? (isS2 ? 'bld_wonder_ocean_s2' : 'bld_wonder_ocean_s1') : (isS2 ? 'bld_wonder_land_s2' : 'bld_wonder_land_s1');
    } else if (wonderEra === 2) {
      key = isOcean ? (isS2 ? 'bld_b_wonder_ocean_s2' : 'bld_b_wonder_ocean_s1') : (isS2 ? 'bld_b_wonder_land_s2' : 'bld_b_wonder_land_s1');
    } else {
      key = isOcean ? (isS2 ? 'bld_i_wonder_ocean_s2' : 'bld_i_wonder_ocean_s1') : (isS2 ? 'bld_i_wonder_land_s2' : 'bld_i_wonder_land_s1');
    }

    let sc = opts.scale;
    if (!sc) {
      if (isAncestral) sc = isOverview ? 0.30 : 0.54;
      else if (isOverview) sc = ws === 1 ? 0.44 : (ws === 2 ? 0.48 : (ws === 3 ? 0.50 : 0.54));
      else sc = ws === 1 ? 0.88 : (ws === 2 ? 0.96 : (ws === 3 ? 0.96 : 1.00));
    }

    if (ws >= 4) {
      const auraY = iy - Math.round(isAncestral ? 14 : (isOverview ? 17 : 32));
      const outerR = Math.round((isAncestral ? 18 : (isOverview ? 24 : 44)) * (0.94 + Math.sin(t * 2.4) * 0.06) * pulseBoost);
      drawBayerPixelLight(ctx, ix, auraY, outerR,
        isOcean ? 'rgba(56, 189, 248, 0.52)' : 'rgba(251, 191, 36, 0.50)',
        (isAncestral ? 0.32 : (0.42 + sw.warmGlow * 0.20)) * pulseBoost);
    }

    const box = drawBuildingSprite(ctx, key, ix, iy, sc, { isOcean, isHovered });
    if (!box) return null;

    if (isAncestral) {
      // 先祖奇观温和恒久徽光
      const coreY = box.y + Math.round(box.h * 0.32);
      drawBayerPixelLight(ctx, ix, coreY, Math.round(11 * (isOverview ? 0.7 : 1.0)),
        isOcean ? 'rgba(103, 232, 249, 0.58)' : 'rgba(254, 240, 138, 0.58)', 0.42);
      return box;
    }

    if (ws === 2) {
      const lineY = box.y + Math.round(box.h * 0.66);
      const span = Math.round(box.w * 0.28);
      px(ctx, ix - span, lineY, isOcean ? '#67e8f9' : '#fde047', span * 2, 1);
    } else if (ws === 3) {
      const ringY = box.y + Math.round(box.h * 0.34);
      drawBayerPixelLight(ctx, ix, ringY, Math.round(26 * sc * pulseBoost),
        isOcean ? 'rgba(56, 189, 248, 0.58)' : 'rgba(251, 191, 36, 0.56)', 0.46);
      for (let k = 0; k < 4; k++) {
        const ang = t * 2.5 + (k * Math.PI * 2) / 4;
        px(ctx, ix + Math.round(Math.cos(ang) * 12 * sc), ringY + Math.round(Math.sin(ang) * 5 * sc), k === 0 ? '#ffffff' : (isOcean ? '#67e8f9' : '#fef08a'), 2, 2);
      }
    } else if (ws >= 4) {
      if (wonderEra === 3) {
        // 铁器 4/4 旋转钢铁灯塔 / 深海声呐观测穹顶 4×4 Bayer 双向扫射光束！
        const crownX = box.x + Math.round(box.w * (isOcean ? 0.52 : 0.50));
        const crownY = box.y + Math.round(box.h * 0.14);
        const sweepAng = 0.22 + Math.sin(t * 0.78) * 0.30;
        const beamLen = isOverview ? 64 : 152;
        const beamCol = isOcean ? 'rgba(103, 232, 249, 0.66)' : 'rgba(254, 243, 199, 0.70)';
        const beamStr = (0.46 + sw.warmGlow * 0.30) * pulseBoost;
        drawBayerRotatingBeam(ctx, crownX, crownY, sweepAng, beamLen, 0.16, beamCol, beamStr);
        drawBayerRotatingBeam(ctx, crownX, crownY, Math.PI - sweepAng, beamLen, 0.16, beamCol, beamStr);
        drawBayerPixelLight(ctx, crownX, crownY, Math.round((isOverview ? 12 : 19) * pulseBoost),
          isOcean ? 'rgba(186, 230, 253, 0.84)' : 'rgba(254, 240, 138, 0.86)', (0.60 + sw.warmGlow * 0.18) * pulseBoost);
        px(ctx, crownX - 1, crownY - 1, '#ffffff', 3, 3);
      } else {
        const coreY = box.y + Math.round(box.h * 0.28);
        drawBayerPixelLight(ctx, ix, coreY, Math.round((isOverview ? 15 : 26) * pulseBoost),
          isOcean ? 'rgba(254, 249, 195, 0.66)' : 'rgba(254, 240, 138, 0.68)', 0.56 * pulseBoost);
      }
      const moteCount = isOverview ? 5 : 9;
      for (let k = 0; k < moteCount; k++) {
        const ph = (t * 0.46 + k / moteCount) % 1;
        const mx = ix + Math.round(Math.sin(t * 1.9 + k * 2.3) * (isOverview ? 14 : 26));
        const my = box.y + Math.round(box.h * 0.52) - Math.round(ph * (isOverview ? 24 : 42));
        if (my < 1) continue;
        const col = (k % 3 === 0) ? '#ffffff' : (isOcean ? (k % 2 === 0 ? '#67e8f9' : '#bae6fd') : (k % 2 === 0 ? '#fef08a' : '#fbbf24'));
        px(ctx, mx, my, col, (k % 2 === 0 && !isOverview) ? 2 : 1, 1);
      }
    }
    return box;
  }

  // 解析主城北台与先祖奇观展示计划（3 座永久奇观全程共存！）
  function resolveWonderDisplayPlan(state) {
    const era = getEra(state);
    const techs = (state && state.techs) || {};
    const w = (state && state.wonders) || { stone: 0, bronze: 0, iron: 0 };

    let hero = null;
    let ancestralStone = false;
    let ancestralBronze = false;

    if (era === 1) {
      if (techs.megalith_plan || (w.stone || 0) > 0) hero = { era: 1, key: 'stone', stage: w.stone || 0 };
    } else if (era === 2) {
      if (techs.ziggurat_blueprint || (w.bronze || 0) > 0) {
        hero = { era: 2, key: 'bronze', stage: w.bronze || 0 };
        if ((w.stone || 0) >= 4) ancestralStone = true;
      } else if ((w.stone || 0) > 0) {
        hero = { era: 1, key: 'stone', stage: w.stone || 0 };
      }
    } else {
      if (techs.iron_wonder_blueprint || (w.iron || 0) > 0) {
        hero = { era: 3, key: 'iron', stage: w.iron || 0 };
        if ((w.stone || 0) >= 4) ancestralStone = true;
        if ((w.bronze || 0) >= 4) ancestralBronze = true;
      } else if ((w.bronze || 0) > 0) {
        hero = { era: 2, key: 'bronze', stage: w.bronze || 0 };
        if ((w.stone || 0) >= 4) ancestralStone = true;
      } else if ((w.stone || 0) > 0) {
        hero = { era: 1, key: 'stone', stage: w.stone || 0 };
      }
    }
    return { hero, ancestralStone, ancestralBronze };
  }

  // ---- 中枢火塘 / 喷泉 / 深海热泉核 ----
  function drawCenterpiece(ctx, x, y, era, t, hasFire, isOcean, sw, stoked, unified, large = false) {
    const ix = Math.round(x), iy = Math.round(y);
    const sc = large ? 1.35 : 1.0;

    if (era === 1) {
      if (!hasFire) return;
      const boost = (stoked ? 1.28 : 1.0) + Math.min(0.45, sceneSim.centerFlash * 0.45);
      if (isOcean) {
        const mouthY = iy - Math.round(4 * sc);
        drawBayerPixelLight(ctx, ix, mouthY, Math.round((34 + sw.warmGlow * 20) * sc * boost), 'rgba(45, 212, 191, 0.64)', 0.44 + sw.warmGlow * 0.26);
        px(ctx, ix - Math.round(3 * sc), mouthY - 1, '#5eead4', Math.round(7 * sc), Math.max(2, Math.round(2 * sc)));
        px(ctx, ix - Math.round(2 * sc), mouthY - 1, '#fef9c3', Math.round(4 * sc), 1);
        drawVentBubbles(ctx, ix, mouthY - 2, t, sc, stoked ? 10 : 7, 0.12);
      } else {
        drawBayerPixelLight(ctx, ix, iy - Math.round(4 * sc), Math.round((30 + sw.warmGlow * 24) * sc * boost), 'rgba(251, 191, 36, 0.68)', 0.44 + sw.warmGlow * 0.30);
        px(ctx, ix - Math.round(4 * sc), iy - 1, '#c2410c', Math.round(8 * sc), Math.max(2, Math.round(2 * sc)));
        const tongues = [{ ox: -3, h: 6.5, w: 2.8, ph: 0.4 }, { ox: 0, h: 10, w: 4.0, ph: 1.7 }, { ox: 3, h: 6, w: 2.6, ph: 3.1 }];
        for (let ti = 0; ti < tongues.length; ti++) {
          const tg = tongues[ti];
          const th = Math.max(4, Math.round((tg.h + (stoked ? 2.2 : 0) + Math.sin(t * 9.5 + tg.ph) * 1.4) * sc));
          for (let r = 0; r < th; r++) {
            const u = r / Math.max(1, th - 1);
            const sway = Math.round(Math.sin(t * 8.2 + tg.ph - u * 2.8) * 1.6 * u * sc);
            const hw = Math.max(0, Math.round(tg.w * sc * (1 - u * 0.9)));
            const cx = ix + Math.round(tg.ox * sc) + sway;
            px(ctx, cx - hw, iy - 1 - r, u > 0.7 ? '#ea580c' : (u > 0.35 ? '#f59e0b' : '#fef08a'), hw * 2 + 1, 1);
          }
        }
        drawSmokePuffs(ctx, ix, iy - Math.round(10 * sc), t, sc * 0.9, large ? 4 : 3, 0.42);
      }
      return;
    }

    // Era 2 / Era 3 中枢喷泉与热泉动力核
    if (isOcean) {
      const pulse = Math.sin(t * 4.4) * 0.5 + 0.5;
      const glowR = Math.round((28 + sw.warmGlow * 18) * (large ? 1.05 : 0.75));
      drawBayerPixelLight(ctx, ix, iy - 4, glowR, era >= 3 ? 'rgba(56, 189, 248, 0.64)' : 'rgba(45, 212, 191, 0.62)', 0.38 + sw.warmGlow * 0.24);
      px(ctx, ix - 4, iy - 5, pulse > 0.45 ? '#fef9c3' : '#67e8f9', 8, 2);
      drawVentBubbles(ctx, ix, iy - 6, t, large ? 1.0 : 0.72, large ? 7 : 4, 0.3);
    } else if (large) {
      for (let k = 0; k < 4; k++) {
        const ph = (t * 1.45 + k * 0.25) % 1;
        const ang = (k / 4) * Math.PI * 2 + t * 0.85;
        const sx = ix + Math.round(Math.cos(ang) * (4 + ph * 10));
        const sy = iy - 4 - Math.round(Math.sin(ph * Math.PI) * 9) + Math.round(Math.sin(ang) * 4);
        px(ctx, sx, sy, ph < 0.5 ? '#e0f2fe' : '#bae6fd', 2, 1);
      }
      px(ctx, ix - 2, iy - 6, '#e0f2fe', 4, 2);
      if (sw.warmGlow > 0.16 || unified || sceneSim.centerFlash > 0) {
        drawBayerPixelLight(ctx, ix, iy - 2, unified ? 40 : Math.round(24 + sw.warmGlow * 14),
          unified ? 'rgba(253, 224, 71, 0.48)' : 'rgba(251, 191, 36, 0.48)', 0.28 + sw.warmGlow * 0.22);
      }
    }
  }

  // ---- 时代演进商船（Era 2 青铜船/货运艇 → Era 3 钢铁卡拉克巨舰/深海重钢潜水货艇！） ----
  function drawEvolvingShip(ctx, x, y, era, t, isOcean, sw, flipX, scale = 1, isHovered = false) {
    const ix = Math.round(x);
    const iy = Math.round(y + Math.sin(t * 3.0 + x * 0.05) * 1.4);
    const dir = flipX ? -1 : 1;
    const isIron = era >= 3;
    const key = isOcean
      ? (isIron ? 'spr_iron_sub_freighter' : 'spr_bronze_sub_pod')
      : (isIron ? 'spr_iron_carrack' : 'spr_bronze_galley');
    const w = Math.round((isIron ? 38 : 34) * scale);
    const h = Math.round((isOcean ? (isIron ? 24 : 22) : (isIron ? 30 : 24)) * scale);

    for (let k = 1; k <= 5; k++) {
      const wx = ix - dir * Math.round((12 + k * 5.0) * scale);
      const wy = iy + Math.round((4 + Math.sin(t * 5.2 + k * 1.1) * 1.4) * scale);
      if (isOcean) {
        px(ctx, wx - 1, wy - (k % 2), k % 2 === 0 ? 'rgba(186, 230, 253, 0.78)' : 'rgba(56, 189, 248, 0.68)', Math.max(2, Math.round(3.5 * scale)), 1);
      } else {
        px(ctx, wx - 2, wy, 'rgba(240, 249, 255, 0.84)', Math.max(2, Math.round((5 - k * 0.5) * scale)), 1);
      }
    }

    drawActorSprite(ctx, key, ix, iy - Math.round(h * 0.22), w, h, {
      isOcean, flipX, isHovered, shadow: true, shadowRxRatio: 0.42, shadowRyRatio: 0.16, shadowYOff: -2
    });

    const prowX = ix + dir * Math.round(w * 0.42);
    if (isOcean) {
      drawBayerPixelLight(ctx, prowX, iy - Math.round(3 * scale), Math.round((11 + sw.warmGlow * 7) * scale), 'rgba(103, 232, 249, 0.64)', 0.38 + sw.warmGlow * 0.22);
    } else if (sw.warmGlow > 0.14) {
      drawBayerPixelLight(ctx, prowX, iy - Math.round(3 * scale), Math.round((10 + sw.warmGlow * 7) * scale), 'rgba(251, 191, 36, 0.64)', 0.24 + sw.warmGlow * 0.32);
    }
  }

  function drawConvoySprite(ctx, x, y, t, isOcean, sw, flipX, scale = 0.74) {
    const ix = Math.round(x);
    const bounce = Math.abs(Math.sin(t * (isOcean ? 3.2 : 6.4) + x * 0.08)) * (isOcean ? 1.2 : 1.0);
    const iy = Math.round(y - bounce);
    const key = isOcean ? 'spr_ocean_convoy' : 'spr_caravan_cart';
    const w = Math.round(28 * scale), h = Math.round((isOcean ? 20 : 22) * scale);
    const dir = flipX ? -1 : 1;
    px(ctx, ix - dir * Math.round(w * 0.48), Math.round(y + 2), isOcean ? 'rgba(125, 211, 252, 0.68)' : 'rgba(226, 232, 240, 0.60)', 2, 1);
    drawActorSprite(ctx, key, ix, iy - Math.round(h * 0.24), w, h, { isOcean, flipX, shadow: true, shadowRxRatio: 0.38, shadowRyRatio: 0.14 });
    if (sw.warmGlow > 0.20 || isOcean) {
      drawBayerPixelLight(ctx, ix + dir * Math.round(w * 0.35), iy - Math.round(h * 0.2), Math.round((7 + sw.warmGlow * 6) * scale),
        isOcean ? 'rgba(103, 232, 249, 0.56)' : 'rgba(253, 224, 71, 0.62)', 0.22 + sw.warmGlow * 0.32);
    }
  }

  function drawAmbientWildlife(ctx, t, isOcean, sw, zoneId) {
    if (zoneId === 'industry' && getEra(lastState) >= 3) return;
    const list = sceneSim.wildlife;
    const sc = zoneId === 'overview' ? 0.78 : 0.94;
    for (let i = 0; i < list.length; i++) {
      const a = list[i];
      if (!isOcean) {
        if (a.kind !== 'bird') continue;
        const vis = clamp01(1 - sw.winter * 0.68);
        if (vis < 0.22) continue;
        const by = a.baseY + Math.sin(t * a.freq + a.seed) * a.amp;
        drawPixelOvalShadow(ctx, a.x + 4, Math.min(WORLD_H - 12, by + 22), Math.round(5 * sc), 2);
        drawActorSprite(ctx, 'spr_bird_flock', a.x, by, Math.round(20 * sc), Math.round(14 * sc), {
          isOcean: false, flipX: a.vx < 0, scaleY: 1 + Math.sin(t * 7.2 + a.seed) * 0.12, alpha: vis * 0.92
        });
      } else {
        if (a.kind === 'bird') continue;
        if (a.kind === 'fish') {
          const fy = a.baseY + Math.sin(t * a.freq + a.seed) * a.amp;
          drawActorSprite(ctx, 'spr_reef_fish', a.x, fy, Math.round(18 * sc), Math.round(14 * sc), { isOcean: true, flipX: a.vx < 0, alpha: 0.90 });
        } else if (a.kind === 'jelly') {
          const pulse = Math.sin(t * 2.6 + a.seed);
          const jy = a.baseY + Math.sin(t * a.freq + a.seed) * a.amp;
          drawBayerPixelLight(ctx, a.x, jy, Math.round(12 * sc), 'rgba(56, 189, 248, 0.42)', 0.32 + sw.winter * 0.16);
          drawActorSprite(ctx, 'spr_jelly_glow', a.x, jy, Math.round(16 * sc), Math.round(20 * sc), {
            isOcean: true, alpha: 0.88, scaleX: 1 - pulse * 0.08, scaleY: 1 + pulse * 0.08
          });
        }
      }
    }
  }

  function drawProvinceMilestone(ctx, x, y, t, isOcean, sw, state, viewData, isHovered = false) {
    const ix = Math.round(x), iy = Math.round(y);
    const nbs = (viewData && viewData.neighbors) || (state && state.neighbors) || {};
    const unified = !!(viewData && viewData.unified) || !!(state && state.unified);
    const ids = ['south_granary', 'north_iron', 'east_trade'];
    if (unified) {
      drawBayerPixelLight(ctx, ix, iy - 6, 30, isOcean ? 'rgba(103, 232, 249, 0.62)' : 'rgba(253, 224, 71, 0.64)', 0.56);
    } else if (isHovered || sw.warmGlow > 0.14 || isOcean) {
      drawBayerPixelLight(ctx, ix, iy - 4, isHovered ? 24 : Math.round(14 + sw.warmGlow * 6),
        isOcean ? 'rgba(56, 189, 248, 0.54)' : 'rgba(251, 191, 36, 0.50)', isHovered ? 0.54 : 0.28 + sw.warmGlow * 0.22);
    }
    for (let i = 0; i < ids.length; i++) {
      const st = (nbs[ids[i]] && nbs[ids[i]].status) || 'independent';
      const fx = ix + (i - 1) * 11, fy = iy - 14;
      const col = st === 'independent' ? '#64748b' : (st === 'occupied' ? '#f43f5e' : (st === 'purchased' ? '#f59e0b' : '#10b981'));
      const hi = st === 'independent' ? '#94a3b8' : '#fef9c3';
      if (isOcean) {
        drawOutlinedRect(ctx, fx - 2, fy - 4, 4, 8, col, '#060c14');
        px(ctx, fx - 1, fy - 3, hi, 2, 2);
      } else {
        const wave = Math.round(Math.sin(t * 4.5 + i * 1.4));
        px(ctx, fx - 1, fy - 6, '#1e293b', 2, 12);
        px(ctx, fx, fy - 5, '#cbd5e1', 1, 10);
        drawOutlinedRect(ctx, fx + 1, fy - 5 + (wave > 0 ? 1 : 0), 6, 4, col, '#0f172a');
        px(ctx, fx + 2, fy - 4 + (wave > 0 ? 1 : 0), hi, 3, 1);
      }
    }
    if (unified) {
      const sy = iy - 24 + Math.round(Math.sin(t * 4) * 1.5);
      px(ctx, ix, sy - 2, '#fef08a', 1, 5);
      px(ctx, ix - 2, sy, '#fef08a', 5, 1);
      px(ctx, ix, sy, '#ffffff', 1, 1);
    }
    if (sceneSim.spyFlash > 0) {
      drawBayerPixelLight(ctx, ix, iy - 6, 26, isOcean ? 'rgba(103, 232, 249, 0.78)' : 'rgba(253, 224, 71, 0.78)', 0.66);
    }
  }

  // ---- 6 地块有机像素农田（贯通石器→青铜→铁器全三时代，支持陆地/水下/真菌/肉食） ----
  function drawFarmCropPlot(ctx, plot, plotSim, active, t, viewData) {
    if (!active) return;
    const profile = (viewData && viewData.profile) || {};
    const seasonId = (viewData && viewData.season && viewData.season.id) || 'spring';
    const isWinter = seasonId === 'winter';
    const isOcean = !!profile.isAquatic;
    const isFungi = !!profile.isFungi;
    const isCarn = !!profile.isCarnivore;
    const g = plotSim.growth;
    const isRipe = g >= 0.85;
    const rows = 4;
    const cols = Math.max(4, Math.floor((plot.w - 8) / 8));

    if (isOcean) {
      for (let r = 0; r < 3; r++) {
        const ry = Math.round(plot.y + 13 + r * ((plot.h - 22) / 2));
        px(ctx, plot.x + 4, ry + 2, 'rgba(10, 34, 42, 0.50)', plot.w - 8, 2);
        for (let c = 0; c < cols; c++) {
          const cx = Math.round(plot.x + 8 + c * ((plot.w - 16) / Math.max(1, cols - 1)));
          const h = g < 0.35 ? 5 : (g < 0.85 ? 9 : 12);
          px(ctx, cx - 1, ry + 1, '#064e3b', 4, 2);
          for (let seg = 0; seg < h; seg += 2) {
            const u = seg / Math.max(1, h);
            const swX = Math.round(Math.sin(t * 2.7 + c * 0.9 + r * 1.4 - u * 2.4) * (2.2 * u));
            px(ctx, cx + swX - 1, ry - seg - 1, '#042f2e', 4, 2);
            px(ctx, cx + swX, ry - seg - 1, u > 0.65 ? (isRipe ? '#5eead4' : '#2dd4bf') : '#0f766e', 2, 2);
            if (isRipe && seg === h - 2) px(ctx, cx + swX, ry - seg - 1, '#a3e635', 1, 1);
          }
          if ((c + r) % 2 === 0) {
            drawOutlinedRect(ctx, cx + 1, ry, 5, 3, isRipe ? '#e2e8f0' : '#94a3b8', '#0a161d');
            px(ctx, cx + 2, ry, '#f8fafc', 3, 1);
          }
        }
      }
      const bubY = plot.y + plot.h - 8 - Math.round((t * 11 + plot.cx) % (plot.h - 14));
      px(ctx, plot.cx + Math.round(Math.sin(t * 2.3 + plot.cy) * 8), bubY, '#ccfbf1', 1, 1);
    } else if (isFungi) {
      for (let r = 0; r < 2; r++) {
        const ly = plot.y + 14 + r * Math.floor(plot.h - 28);
        drawOutlinedRect(ctx, plot.x + 5, ly, plot.w - 10, 7, '#451a03', '#1c1917');
        for (let c = 0; c < cols; c++) {
          const mx = Math.round(plot.x + 10 + c * ((plot.w - 20) / Math.max(1, cols - 1)));
          const h = g < 0.35 ? 3 : (g < 0.8 ? 5 : 7);
          const capW = g < 0.35 ? 4 : (isRipe ? 7 : 5);
          px(ctx, mx, ly - h + 2, '#fef3c7', 2, h - 1);
          drawOutlinedRect(ctx, mx - Math.floor(capW / 2), ly - h - 1, capW, 3, isRipe ? '#f59e0b' : '#d97706', '#291509');
        }
      }
    } else if (isCarn) {
      for (let r = 0; r < 2; r++) {
        const ry = r === 0 ? plot.y + 10 : plot.y + plot.h - 18;
        drawOutlinedRect(ctx, plot.x + 6, ry, plot.w - 12, 3, '#78350f', '#261e15');
        for (let c = 0; c < cols; c++) {
          const mx = Math.round(plot.x + 10 + c * ((plot.w - 20) / Math.max(1, cols - 1)));
          const sway = Math.round(Math.sin(t * 2.0 + c * 0.9 + r) * 0.6);
          drawOutlinedRect(ctx, mx - 2 + sway, ry + 3, 4, 7, isRipe ? '#c2410c' : '#b91c1c', '#261e15');
          px(ctx, mx - 1 + sway, ry + 4, isRipe ? '#fdba74' : '#fca5a5', 1, 4);
        }
      }
    } else {
      const stepY = (plot.h - 12) / rows;
      for (let r = 0; r < rows; r++) {
        const ry = Math.round(plot.y + 9 + r * stepY);
        px(ctx, plot.x + 3, ry + 2, 'rgba(38, 22, 11, 0.50)', plot.w - 6, 2);
        const stepX = (plot.w - 12) / Math.max(1, cols - 1);
        for (let c = 0; c < cols; c++) {
          const cx = Math.round(plot.x + 6 + c * stepX + ((r & 1) ? 1 : -1));
          const wind = Math.round(Math.sin(t * 2.8 + cx * 0.08 + ry * 0.05) * (isRipe ? 1.5 : 0.9));
          if (g < 0.35) {
            px(ctx, cx, ry, '#14532d', 2, 2);
            px(ctx, cx - 1, ry - 2, '#22c55e', 2, 2);
          } else if (g < 0.85) {
            px(ctx, cx - 1, ry - 3, isWinter ? '#3f6212' : '#14532d', 4, 5);
            px(ctx, cx + wind, ry - 6, isWinter ? '#65a30d' : '#16a34a', 2, 4);
            px(ctx, cx + wind - 1, ry - 6, isWinter ? '#bef264' : '#86efac', 2, 2);
          } else {
            px(ctx, cx, ry - 3, '#422006', 2, 5);
            const hx = cx + wind;
            px(ctx, hx - 1, ry - 8, '#422006', 5, 6);
            px(ctx, hx, ry - 7, '#d97706', 3, 4);
            px(ctx, hx, ry - 8, '#eab308', 3, 3);
            px(ctx, hx + (wind >= 0 ? 1 : 0), ry - 8, '#fef08a', 2, 2);
          }
        }
      }
    }
    if (isRipe && Math.sin(t * 5.2 + plot.cx) > 0.25) {
      const sx = plot.cx + Math.round(Math.cos(t * 1.7 + plot.cy) * 10);
      const sy = plot.cy - 4 + Math.round(Math.sin(t * 2.1 + plot.cx) * 6);
      px(ctx, sx, sy - 2, '#fef9c3', 1, 5);
      px(ctx, sx - 2, sy, '#fef9c3', 5, 1);
      px(ctx, sx, sy, '#ffffff', 1, 1);
    }
    if (plotSim.harvestFlash > 0) {
      drawBayerPixelLight(ctx, plot.cx, plot.cy, 20, isOcean ? 'rgba(94, 234, 212, 0.72)' : 'rgba(254, 240, 138, 0.72)', 0.6);
    }
  }

  function drawFarmCanalEffects(ctx, L, t, hasFlowBoost, isOcean) {
    const pts = L.canalPath;
    for (let i = 0; i < pts.length - 1; i++) {
      const a = pts[i], b = pts[i + 1];
      for (let k = 0; k < 2; k++) {
        const u = ((t * (hasFlowBoost ? 0.92 : 0.48) + i * 0.31 + k * 0.5) % 1);
        const wx = Math.round(a[0] + (b[0] - a[0]) * u);
        const wy = Math.round(a[1] + (b[1] - a[1]) * u);
        px(ctx, wx - 2, wy, hasFlowBoost ? '#e0f2fe' : 'rgba(224,242,254,0.72)', 5, 1);
        if (hasFlowBoost) px(ctx, wx, wy + 2, isOcean ? '#38bdf8' : '#7dd3fc', 3, 1);
      }
    }
    if (hasFlowBoost || sceneSim.canalSplash > 0) {
      const gx = L.sluicePad.x, gy = L.sluicePad.y;
      drawBayerPixelLight(ctx, gx - 12, gy, 24, 'rgba(56, 189, 248, 0.56)', 0.48);
      for (let k = 0; k < 4; k++) {
        const shift = Math.round((t * 24 + k * 14) % 42);
        px(ctx, gx - 28 - shift, 100, isOcean ? '#67e8f9' : '#bae6fd', 4, 1);
        px(ctx, gx - 28 - shift, 130, isOcean ? '#67e8f9' : '#bae6fd', 4, 1);
      }
    }
  }

  // =========================================================================
  // 7. 23 物种真实精灵小人动画系统（四阶段工作曲线、Bresenham 旋转像素工具、定点工位与防踩水围栏）
  // =========================================================================
  function getJobDisplayName(jobId, state, profile) {
    if (DATA && DATA.getJobDisplay) return DATA.getJobDisplay(jobId, state, profile).name;
    return '族人';
  }

  function getEraToolMetal(era) {
    if (era >= 3) return { base: '#cbd5e1', hi: '#f8fafc', dark: '#64748b' }; // Era 3 精钢/锻铁
    if (era === 2) return { base: '#d97706', hi: '#fde047', dark: '#92400e' }; // Era 2 青铜
    return { base: '#d6d3d1', hi: '#f5f5f4', dark: '#94a3b8' };               // Era 1 燧石/兽骨
  }

  function getJobCycleSpeed(job) {
    if (job === 'smelter' || job === 'artisan') return 0.86;
    if (job === 'lumberjack' || job === 'quarry' || job === 'miner' || job === 'coal_miner') return 0.72;
    if (job === 'farmer') return 0.66;
    if (job === 'scholar' || job === 'banker') return 0.38;
    if (job === 'soldier') return 0.30;
    return 0.68;
  }

  function evalWorkActionCurve(u, job, dir) {
    if (job === 'scholar') {
      const sway = Math.sin(u * Math.PI * 2);
      return {
        angle: -0.25 + sway * 0.10,
        leanX: dir * 0.45 * sway,
        scaleX: 1.0,
        scaleY: 1.0 + 0.018 * sway,
        handOffX: dir * 0.5 * sway,
        handOffY: -0.4 * sway
      };
    }
    if (job === 'banker') {
      const sway = Math.sin(u * Math.PI * 2);
      return {
        angle: sway * 0.14,
        leanX: 0,
        scaleX: 1.0,
        scaleY: 1.0 + 0.015 * sway,
        handOffX: 0,
        handOffY: -0.3 * sway
      };
    }
    if (job === 'soldier') {
      const breath = Math.sin(u * Math.PI * 2);
      return {
        angle: -Math.PI * 0.5,
        leanX: 0,
        scaleX: 1.0,
        scaleY: 1.0 + 0.015 * breath,
        handOffX: 0,
        handOffY: 0.4 * breath
      };
    }

    // 四阶段力学工作曲线：蓄力 (0.00-0.38) → 极速挥击 (0.38-0.54) → 撞击缓冲回位 (0.54-1.00)
    // 蓄力上举至头顶前上方 (-1.38 rad)，绝不折返遮挡面部，下劈直击目标 (+0.62 rad)！
    const restAng = -0.35;
    const windAng = -1.38;
    const hitAng = 0.62;
    if (u < 0.38) {
      const p = easeOutCubic(u / 0.38);
      return {
        angle: restAng + (windAng - restAng) * p,
        leanX: -dir * 1.1 * p,
        scaleX: 1.0 - 0.03 * p,
        scaleY: 1.0 + 0.04 * p,
        handOffX: -dir * 0.9 * p,
        handOffY: -2.2 * p
      };
    }
    if (u < 0.54) {
      const p = easeInCubic((u - 0.38) / 0.16);
      return {
        angle: windAng + (hitAng - windAng) * p,
        leanX: dir * (-1.1 + 2.8 * p),
        scaleX: 0.97 + 0.10 * p,
        scaleY: 1.04 - 0.11 * p,
        handOffX: dir * (-0.9 + 2.5 * p),
        handOffY: -2.2 + 3.4 * p
      };
    }
    const p = easeOutCubic((u - 0.54) / 0.46);
    return {
      angle: hitAng + (restAng - hitAng) * p,
      leanX: dir * 1.7 * (1 - p),
      scaleX: 1.07 - 0.07 * p,
      scaleY: 0.93 + 0.07 * p,
      handOffX: dir * 1.6 * (1 - p),
      handOffY: 1.2 * (1 - p)
    };
  }

  function getToolContactTip(x, y, job, flipX) {
    const dir = flipX ? -1 : 1;
    const handX = x + dir * 5 + dir * 1.6;
    const handY = y + 1.2;
    if (job === 'scholar' || job === 'banker') {
      return { tipX: Math.round(x + dir * 7), tipY: Math.round(y - 2) };
    }
    const len = (job === 'smelter' || job === 'artisan') ? 9.0 : 10.5;
    const worldAng = dir > 0 ? 0.62 : (Math.PI - 0.62);
    return {
      tipX: Math.round(handX + Math.cos(worldAng) * len),
      tipY: Math.round(handY + Math.sin(worldAng) * len)
    };
  }

  function emitWorkImpactParticles(zoneId, job, tipX, tipY, dir, isOcean, era) {
    if (zoneId !== activeZone) return;
    const pushP = (p) => {
      workParticles.push({
        zone: zoneId,
        x: tipX - dir * (1.2 + Math.random() * 2.2) + (Math.random() - 0.5) * 3.2,
        y: tipY - (1.4 + Math.random() * 2.6),
        vx: p.vx, vy: p.vy, grav: p.grav,
        color: p.color, outline: p.outline || (isOcean ? '#07151f' : '#0f172a'),
        size: p.size || 1, w: p.w || 2, h: p.h || 1,
        shape: p.shape || 'pixel',
        floorY: p.floorY || (tipY + 7),
        age: 0, life: p.life || 0.52
      });
    };

    if (job === 'lumberjack') {
      if (isOcean) {
        const cols = ['#2dd4bf', '#34d399', '#a7f3d0', '#67e8f9'];
        for (let i = 0; i < 5; i++) {
          pushP({
            vx: -dir * (10 + Math.random() * 14) + (Math.random() - 0.5) * 10,
            vy: -14 - Math.random() * 15, grav: 16,
            color: cols[i % cols.length], shape: 'chip', w: 2, h: 2, life: 0.56 + Math.random() * 0.18
          });
        }
        for (let i = 0; i < 3; i++) {
          pushP({
            vx: (Math.random() - 0.5) * 8, vy: -16 - Math.random() * 10, grav: -6,
            color: '#e0f2fe', shape: 'bubble', floorY: 0, life: 0.64
          });
        }
      } else {
        const woodCols = ['#f59e0b', '#fde68a', '#d97706', '#fef3c7'];
        for (let i = 0; i < 5; i++) {
          pushP({
            vx: -dir * (10 + Math.random() * 18) + (Math.random() - 0.5) * 12,
            vy: -20 - Math.random() * 16, grav: 74,
            color: woodCols[i % woodCols.length], shape: 'chip', w: 2, h: 1, life: 0.52 + Math.random() * 0.18
          });
        }
        for (let i = 0; i < 2; i++) {
          pushP({
            vx: -dir * (7 + Math.random() * 11), vy: -22 - Math.random() * 10, grav: 22,
            color: i === 0 ? '#4ade80' : '#86efac', shape: 'chip', w: 2, h: 2, life: 0.64
          });
        }
      }
    } else if (job === 'quarry' || job === 'miner' || job === 'coal_miner') {
      if (isOcean) {
        const spCols = ['#67e8f9', '#ffffff', '#22d3ee', '#a5f3fc'];
        for (let i = 0; i < 5; i++) {
          pushP({
            vx: -dir * (12 + Math.random() * 20) + (Math.random() - 0.5) * 16,
            vy: -20 - Math.random() * 18, grav: 52,
            color: spCols[i % spCols.length], shape: 'spark', size: i < 2 ? 2 : 1, life: 0.46 + Math.random() * 0.16
          });
        }
        for (let i = 0; i < 3; i++) {
          pushP({
            vx: -dir * (8 + Math.random() * 14), vy: -15 - Math.random() * 12, grav: 60,
            color: i === 0 ? '#2dd4bf' : '#325a73', shape: 'chip', w: 2, h: 2, life: 0.56
          });
        }
        for (let i = 0; i < 2; i++) {
          pushP({ vx: (Math.random() - 0.5) * 7, vy: -16 - i * 4, grav: -8, color: '#ccfbf1', shape: 'bubble', floorY: 0, life: 0.62 });
        }
      } else {
        const spCols = ['#ffffff', '#fef08a', '#fb923c', '#fde047'];
        for (let i = 0; i < 5; i++) {
          pushP({
            vx: -dir * (14 + Math.random() * 22) + (Math.random() - 0.5) * 18,
            vy: -24 - Math.random() * 18, grav: 78,
            color: spCols[i % spCols.length], shape: 'spark', size: i < 2 ? 2 : 1, life: 0.46 + Math.random() * 0.16
          });
        }
        const chipCol = job === 'coal_miner' ? '#334155' : (job === 'miner' ? (era >= 3 ? '#fb923c' : '#34d399') : '#e2e8f0');
        for (let i = 0; i < 3; i++) {
          pushP({
            vx: -dir * (8 + Math.random() * 16), vy: -15 - Math.random() * 12, grav: 84,
            color: i === 0 ? chipCol : '#94a3b8', shape: 'chip', w: 2, h: 2, life: 0.56
          });
        }
      }
    } else if (job === 'smelter' || job === 'artisan') {
      if (isOcean) {
        const cols = ['#67e8f9', '#a5f3fc', '#5eead4', '#e0f2fe', '#38bdf8'];
        for (let i = 0; i < 7; i++) {
          pushP({
            vx: (Math.random() - 0.5) * 30 - dir * 6,
            vy: -18 - Math.random() * 18, grav: i % 2 === 0 ? -8 : 32,
            color: cols[i % cols.length], shape: i % 2 === 0 ? 'bubble' : 'spark',
            size: i < 2 ? 2 : 1, floorY: i % 2 === 0 ? 0 : tipY + 7, life: 0.54 + Math.random() * 0.18
          });
        }
        workGlows.push({ zone: zoneId, x: tipX, y: tipY, rad: 12, color: 'rgba(103, 232, 249, 0.78)', strength: 0.64, age: 0, life: 0.24 });
      } else {
        const cols = ['#ffffff', '#fef08a', '#fb923c', '#f97316', '#fde047'];
        for (let i = 0; i < 8; i++) {
          pushP({
            vx: (Math.random() - 0.5) * 36 - dir * 8,
            vy: -24 - Math.random() * 20, grav: 84,
            color: cols[i % cols.length], shape: 'spark', size: i < 3 ? 2 : 1, life: 0.48 + Math.random() * 0.18
          });
        }
        workGlows.push({ zone: zoneId, x: tipX, y: tipY, rad: 13, color: 'rgba(251, 146, 60, 0.82)', strength: 0.68, age: 0, life: 0.24 });
      }
    } else if (job === 'farmer') {
      if (isOcean) {
        const cols = ['#5eead4', '#67e8f9', '#a3e635', '#ccfbf1'];
        for (let i = 0; i < 5; i++) {
          pushP({
            vx: dir * (4 + Math.random() * 10) + (Math.random() - 0.5) * 8,
            vy: -12 - Math.random() * 12, grav: -5,
            color: cols[i % cols.length], shape: i < 2 ? 'bubble' : 'spark', size: 1, floorY: 0, life: 0.60
          });
        }
      } else {
        pushP({ vx: -dir * 9, vy: -16, grav: 64, color: '#92400e', shape: 'chip', w: 2, h: 2, life: 0.48 });
        pushP({ vx: dir * 7, vy: -18, grav: 56, color: '#facc15', shape: 'chip', w: 2, h: 2, life: 0.54 });
        pushP({ vx: (Math.random() - 0.5) * 14, vy: -20, grav: 60, color: '#38bdf8', shape: 'spark', size: 1, life: 0.52 });
        pushP({ vx: dir * 11, vy: -17, grav: 54, color: '#fef08a', shape: 'spark', size: 1, life: 0.52 });
      }
    } else if (job === 'scholar') {
      pushP({
        vx: (Math.random() - 0.5) * 4, vy: -9, grav: -2,
        color: isOcean ? '#67e8f9' : '#7dd3fc', shape: 'twinkle', floorY: 0, life: 0.65
      });
    } else if (job === 'banker') {
      pushP({
        vx: (Math.random() - 0.5) * 4, vy: -8, grav: -2,
        color: isOcean ? '#5eead4' : '#fde047', shape: 'twinkle', floorY: 0, life: 0.60
      });
    }
    if (workParticles.length > 200) workParticles.splice(0, workParticles.length - 200);
    if (workGlows.length > 28) workGlows.splice(0, workGlows.length - 28);
  }

  // ---- 紧凑精致像素肩扛/胸抱物资包（木捆/石板/矿筐/麦束/陶罐/钢箱/海藻捆/珍珠舱） ----
  function drawVillagerBundle(ctx, x, y, kind, isOcean = false) {
    const ix = Math.round(x), iy = Math.round(y);
    const bd = isOcean ? '#07151f' : '#0f172a';
    if (kind === 'grain') {
      if (isOcean) {
        drawOutlinedRect(ctx, ix - 3, iy - 2, 6, 4, '#0f766e', bd);
        px(ctx, ix - 2, iy - 1, '#5eead4', 4, 2);
        px(ctx, ix, iy - 1, '#fef9c3', 1, 2);
      } else {
        drawOutlinedRect(ctx, ix - 3, iy - 2, 6, 4, '#ca8a04', bd);
        px(ctx, ix - 2, iy - 2, '#facc15', 4, 2);
        px(ctx, ix - 2, iy - 1, '#fef08a', 2, 1);
        px(ctx, ix, iy - 2, '#78350f', 1, 4); // 麦束腰绳
      }
    } else if (kind === 'logs') {
      if (isOcean) {
        drawOutlinedRect(ctx, ix - 3, iy - 2, 6, 4, '#065f46', bd);
        px(ctx, ix - 2, iy - 1, '#2dd4bf', 4, 1);
        px(ctx, ix, iy - 2, '#67e8f9', 1, 4);
      } else {
        drawOutlinedRect(ctx, ix - 3, iy - 2, 6, 4, '#78350f', bd);
        px(ctx, ix - 2, iy - 2, '#b45309', 4, 1);
        px(ctx, ix - 2, iy, '#92400e', 4, 1);
        px(ctx, ix, iy - 2, '#fef3c7', 1, 4); // 捆绳
      }
    } else if (kind === 'stone') {
      if (isOcean) {
        drawOutlinedRect(ctx, ix - 3, iy - 2, 6, 4, '#1b3547', bd);
        px(ctx, ix - 2, iy - 2, '#325a73', 4, 1);
        px(ctx, ix - 1, iy, '#67e8f9', 2, 1);
      } else {
        drawOutlinedRect(ctx, ix - 3, iy - 2, 6, 4, '#94a3b8', bd);
        px(ctx, ix - 2, iy - 2, '#e2e8f0', 4, 2);
      }
    } else if (kind === 'ore') {
      if (isOcean) {
        // 深海结晶矿簇（菱形晶体剪影，杜绝双点方盒感）
        px(ctx, ix - 2, iy - 3, bd, 5, 6);
        px(ctx, ix - 3, iy - 1, bd, 7, 3);
        px(ctx, ix - 1, iy - 2, '#0e7490', 3, 4);
        px(ctx, ix - 2, iy, '#22d3ee', 5, 1);
        px(ctx, ix, iy - 2, '#a5f3fc', 1, 3);
      } else {
        drawOutlinedRect(ctx, ix - 3, iy - 2, 6, 4, '#57534e', bd);
        px(ctx, ix - 2, iy - 2, '#fb923c', 2, 2);
        px(ctx, ix + 1, iy - 1, '#cbd5e1', 2, 2);
      }
    } else if (kind === 'steel') {
      drawOutlinedRect(ctx, ix - 3, iy - 2, 6, 4, isOcean ? '#0e7490' : '#475569', bd);
      px(ctx, ix - 2, iy - 2, isOcean ? '#bae6fd' : '#e2e8f0', 4, 1);
      px(ctx, ix - 2, iy, isOcean ? '#38bdf8' : '#94a3b8', 4, 1);
    } else if (kind === 'scroll') {
      drawOutlinedRect(ctx, ix - 3, iy - 2, 6, 3, isOcean ? '#164e63' : '#fef3c7', bd);
      px(ctx, ix - 2, iy - 1, isOcean ? '#67e8f9' : '#b45309', 4, 1);
    } else {
      // 商港货箱 / 陶罐 / 深海珍珠舱
      drawOutlinedRect(ctx, ix - 3, iy - 2, 6, 4, isOcean ? '#0e7490' : '#b45309', bd);
      px(ctx, ix - 2, iy - 2, isOcean ? '#67e8f9' : '#f59e0b', 4, 1);
      px(ctx, ix - 1, iy, isOcean ? '#fef9c3' : '#fde68a', 2, 1);
    }
  }

  // ---- 紧扣角色手部的纯整数 Bresenham 旋转像素工具（零漂浮脱节、零抗锯齿模糊！） ----
  function drawRotatingToolPx(ctx, handX, handY, angle, job, flipX, isOcean, era, u) {
    const dir = flipX ? -1 : 1;
    const bd = isOcean ? '#07151f' : '#0f172a';
    const metal = getEraToolMetal(era);
    const handleCol = isOcean ? '#334155' : '#92400e';
    const handleHi = isOcean ? '#64748b' : '#d97706';

    // 站岗卫兵：稳重竖持长矛/戟/三叉戟 + 贴身盾牌（绝不对空乱戳！）
    if (job === 'soldier') {
      const sx = Math.round(handX + dir * 1);
      const sy = Math.round(handY + 1);
      const poleCol = isOcean ? '#334155' : (era >= 3 ? '#475569' : '#78350f');
      drawPixelSegment(ctx, sx, sy + 5, sx, sy - 10, poleCol, bd, isOcean ? '#64748b' : '#b45309');
      if (isOcean) {
        drawPixelSegment(ctx, sx, sy - 10, sx, sy - 14, '#67e8f9', bd);
        drawPixelSegment(ctx, sx - 2, sy - 11, sx - 2, sy - 13, '#2dd4bf', bd);
        drawPixelSegment(ctx, sx + 2, sy - 11, sx + 2, sy - 13, '#2dd4bf', bd);
        px(ctx, sx - 2, sy - 10, '#67e8f9', 5, 1);
      } else if (era >= 3) {
        drawPixelSegment(ctx, sx, sy - 10, sx, sy - 14, metal.base, bd, metal.hi);
        drawOutlinedRect(ctx, sx + (dir > 0 ? 1 : -3), sy - 12, 3, 4, metal.base, bd);
        px(ctx, sx + (dir > 0 ? 2 : -3), sy - 12, metal.hi, 1, 3);
      } else {
        drawPixelSegment(ctx, sx, sy - 10, sx, sy - 13, metal.base, bd, metal.hi);
        px(ctx, sx, sy - 13, metal.hi, 1, 1);
      }
      const shX = Math.round(handX - dir * 6);
      const shY = Math.round(handY - 2);
      drawOutlinedRect(ctx, shX - 2, shY - 2, 4, 6, isOcean ? '#0e7490' : (era >= 3 ? '#475569' : '#92400e'), bd);
      px(ctx, shX - 1, shY - 1, isOcean ? '#67e8f9' : (era >= 2 ? '#facc15' : '#e2e8f0'), 2, 2);
      return { tipX: sx, tipY: sy - 13 };
    }

    // 学者：沉静持卷研读 / 调校浑天仪（绝不疯狂挥舞！）
    if (job === 'scholar') {
      const ix = Math.round(handX + dir * 2);
      const iy = Math.round(handY - 1);
      if (isOcean) {
        drawOutlinedRect(ctx, ix - 2, iy - 3, 5, 5, '#0e7490', bd);
        px(ctx, ix - 1, iy - 2, '#67e8f9', 3, 1);
        px(ctx, ix - 1, iy, '#ccfbf1', 2, 1);
      } else {
        drawOutlinedRect(ctx, ix - 2, iy - 3, 5, 5, '#fef3c7', bd);
        px(ctx, ix - 1, iy - 2, '#78350f', 3, 1);
        px(ctx, ix - 1, iy, '#0f766e', 2, 1);
      }
      return { tipX: ix, tipY: iy - 2 };
    }

    // 财官：稳持天平/账册（柔和左右微倾，无杂乱黄方块！）
    if (job === 'banker') {
      const ix = Math.round(handX + dir * 2);
      const iy = Math.round(handY - 1);
      const tilt = Math.round(Math.sin((u || 0) * Math.PI * 2) * 1.2);
      drawPixelSegment(ctx, ix, iy + 2, ix, iy - 3, isOcean ? '#475569' : '#92400e', bd);
      drawPixelSegment(ctx, ix - 3, iy - 3 + tilt, ix + 3, iy - 3 - tilt, isOcean ? '#67e8f9' : '#eab308', bd);
      px(ctx, ix - 3, iy - 1 + tilt, isOcean ? '#ccfbf1' : '#fef08a', 2, 1);
      px(ctx, ix + 2, iy - 1 - tilt, isOcean ? '#ccfbf1' : '#fef08a', 2, 1);
      return { tipX: ix, tipY: iy - 3 };
    }

    // 旋转挥击类工具（斧/珊瑚锯、矿镐/热泉压电镐、锻锤/压力钳、锄镰/海藻耙）
    const worldAng = dir > 0 ? angle : (Math.PI - angle);
    const ux = Math.cos(worldAng), uy = Math.sin(worldAng);
    const nx = -dir * uy, ny = dir * ux;

    const len = (job === 'smelter' || job === 'artisan') ? 9.0 : 10.5;
    const gripX = handX - ux * 1.8, gripY = handY - uy * 1.8;
    const tipX = handX + ux * len, tipY = handY + uy * len;

    // 1. 清晰握柄（从掌心自然穿出）
    drawPixelSegment(ctx, gripX, gripY, tipX, tipY, handleCol, bd, handleHi);

    // 2. 时代升级的锐利像素工具头（水栖装备带青蓝能源刃口，在深海甲板上清晰醒目！）
    if (job === 'lumberjack') {
      if (isOcean) {
        const s0x = handX + ux * 4.2, s0y = handY + uy * 4.2;
        drawPixelSegment(ctx, s0x + nx * 1.8, s0y + ny * 1.8, tipX + nx * 2.6, tipY + ny * 2.6, '#22d3ee', bd, '#ccfbf1');
        px(ctx, Math.round(tipX + nx * 2.6), Math.round(tipY + ny * 2.6), '#ffffff', 1, 1);
      } else {
        const b0x = tipX - ux * 2.6, b0y = tipY - uy * 2.6;
        drawPixelSegment(ctx, b0x + nx * 0.8, b0y + ny * 0.8, b0x + nx * 4.0, b0y + ny * 4.0, metal.base, bd);
        drawPixelSegment(ctx, tipX + nx * 0.8, tipY + ny * 0.8, tipX + nx * 4.2, tipY + ny * 4.2, metal.base, bd, metal.hi);
        drawPixelSegment(ctx, b0x + nx * 4.0, b0y + ny * 4.0, tipX + nx * 4.2, tipY + ny * 4.2, metal.hi, bd);
      }
    } else if (job === 'quarry' || job === 'miner' || job === 'coal_miner') {
      const p1x = tipX + nx * 4.2 - ux * 1.4, p1y = tipY + ny * 4.2 - uy * 1.4;
      const p2x = tipX - nx * 3.4 - ux * 1.1, p2y = tipY - ny * 3.4 - uy * 1.1;
      const headCol = isOcean ? '#22d3ee' : metal.base;
      const edgeCol = isOcean ? '#ecfeff' : metal.hi;
      drawPixelSegment(ctx, p2x, p2y, tipX, tipY, headCol, bd);
      drawPixelSegment(ctx, tipX, tipY, p1x, p1y, headCol, bd, edgeCol);
      px(ctx, Math.round(p1x), Math.round(p1y), edgeCol, 1, 1);
    } else if (job === 'smelter' || job === 'artisan') {
      const h1x = tipX - nx * 2.2, h1y = tipY - ny * 2.2;
      const h2x = tipX + nx * 3.0, h2y = tipY + ny * 3.0;
      const b1x = h1x - ux * 1.8, b1y = h1y - uy * 1.8;
      const b2x = h2x - ux * 1.8, b2y = h2y - uy * 1.8;
      const headCol = isOcean ? '#0284c7' : metal.base;
      const faceCol = isOcean ? '#a5f3fc' : (job === 'smelter' ? '#fde047' : metal.hi);
      drawPixelSegment(ctx, b1x, b1y, b2x, b2y, headCol, bd);
      drawPixelSegment(ctx, h1x, h1y, h2x, h2y, headCol, bd, faceCol);
      px(ctx, Math.round(h2x), Math.round(h2y), faceCol, 1, 1);
    } else if (job === 'farmer') {
      if (isOcean) {
        drawPixelSegment(ctx, tipX, tipY, tipX + nx * 4.0, tipY + ny * 4.0, '#2dd4bf', bd, '#ecfeff');
        drawPixelSegment(ctx, tipX - ux * 2.2, tipY - uy * 2.2, tipX - ux * 2.2 + nx * 3.4, tipY - uy * 2.2 + ny * 3.4, '#2dd4bf', bd, '#a5f3fc');
      } else {
        const bladeLen = era >= 2 ? 4.8 : 3.8;
        drawPixelSegment(ctx, tipX, tipY, tipX + nx * bladeLen - ux * 1.4, tipY + ny * bladeLen - uy * 1.4, metal.base, bd, metal.hi);
      }
    }

    return { tipX: Math.round(tipX + nx * 2), tipY: Math.round(tipY + ny * 2) };
  }

  // ---- 隆冬手提小暖灯（仅 winterFactor > 0.45 时握于手中，绝不在春夏秋漂浮杂块！） ----
  function drawWinterLantern(ctx, handX, handY, isOcean, isSub, winterW) {
    const lx = Math.round(handX);
    const ly = Math.round(handY);
    const bd = isOcean ? '#07151f' : '#1e293b';
    px(ctx, lx, ly - 1, bd, 1, 2); // 提环
    drawOutlinedRect(ctx, lx - 1, ly + 1, 3, 3, isOcean ? '#38bdf8' : '#f59e0b', bd);
    px(ctx, lx, ly + 2, isOcean ? '#e0f2fe' : '#fef08a', 1, 1);
    drawBayerPixelLight(ctx, lx, ly + 2, isSub ? 10 : 7,
      isOcean ? 'rgba(56, 189, 248, 0.42)' : 'rgba(251, 191, 36, 0.44)',
      0.24 + clamp01(winterW) * 0.24);
  }

  function drawSessileTendril(ctx, x0, y0, x1, y1, t, seed, profile) {
    const isFungi = !!(profile && profile.isFungi);
    const isOcean = !!(profile && profile.isAquatic);
    const strandDark = isFungi ? 'rgba(120, 53, 15, 0.55)' : (isOcean ? 'rgba(14, 116, 144, 0.55)' : 'rgba(20, 83, 45, 0.55)');
    const strandLite = isFungi ? '#fde68a' : (isOcean ? '#67e8f9' : '#86efac');
    const pulseCol = isFungi ? '#fef9c3' : (isOcean ? '#e0f2fe' : '#dcfce7');
    const dist = Math.hypot(x1 - x0, y1 - y0);
    if (dist < 6) return;
    const steps = Math.min(34, Math.max(8, Math.round(dist / 2.5)));
    const pulseU = (t * 0.58 + seed) % 1;
    for (let i = 1; i < steps; i++) {
      const u = i / steps;
      const curve = Math.sin(u * Math.PI) * Math.sin(seed * 3.1) * 7;
      const pxX = Math.round(x0 + (x1 - x0) * u);
      const pxY = Math.round(y0 + (y1 - y0) * u + curve);
      ctx.fillStyle = (i & 1) ? strandLite : strandDark;
      ctx.fillRect(pxX, pxY, 1, 1);
      if (Math.abs(u - pulseU) < 0.085) {
        ctx.fillStyle = '#0f172a'; ctx.fillRect(pxX - 1, pxY - 1, 4, 4);
        ctx.fillStyle = pulseCol; ctx.fillRect(pxX, pxY, 2, 2);
      }
    }
  }

  function drawSpeciesVillager(ctx, v, size, t, species, profile, opts = {}) {
    const isOcean = !!(profile && profile.isAquatic);
    const loco = getSpeciesLocomotion(species, profile);
    const spImg = getSpeciesSprite(species);
    const isMoving = !!opts.isMoving;
    const isSub = size >= 22;
    const era = opts.era || 1;
    const dir = v.flipX ? -1 : 1;
    const jumpDy = v.jumpTimer > 0 ? -Math.sin((v.jumpTimer / 0.45) * Math.PI) * (isSub ? 9 : 5) : 0;

    // 计算四阶段工作姿态变形（前倾、后仰蓄力与撞击挤压）
    const isWorking = isSub && opts.showTool && !isMoving && !v.carry;
    const workU = ((v.workPhase % 1) + 1) % 1;
    const pose = isWorking ? evalWorkActionCurve(workU, v.job, dir) : null;

    let drawX = v.x + (pose ? pose.leanX : 0);
    let drawY = v.y + jumpDy;
    const shadowY = v.y + Math.round(size * 0.42);
    let bodyScaleX = pose ? pose.scaleX : 1.0;
    let bodyScaleY = pose ? pose.scaleY : 1.0;

    if (loco === 'fly') {
      drawX += Math.cos(t * 2.2 + v.seed) * (isSub ? 0.9 : 0.5);
      drawY -= (isSub ? 7.0 : 5.0) + Math.sin(t * 4.2 + v.seed) * 1.7;
      bodyScaleY *= 1 + Math.sin(t * 9.5 + v.seed) * 0.08;
      drawPixelOvalShadow(ctx, v.x, shadowY + 2, Math.round(size * 0.28), isSub ? 3 : 2);
    } else if (loco === 'swim') {
      drawX += Math.sin(t * 1.8 + v.seed) * (isSub ? 0.65 : 0.4);
      drawY += Math.sin(t * 3.0 + v.seed) * (isMoving ? 1.5 : 1.05);
      drawPixelOvalShadow(ctx, v.x, shadowY + 2, Math.round(size * 0.30), isSub ? 3 : 2);
    } else if (loco === 'sessile') {
      drawPixelOvalShadow(ctx, v.x, shadowY, Math.round(size * 0.34), isSub ? 3 : 2);
      const tTarget = v.workTarget || opts.tendrilTarget;
      if (tTarget) drawSessileTendril(ctx, v.x, shadowY, tTarget[0], tTarget[1], t, v.seed, profile);
    } else {
      const stepWave = Math.pow(Math.abs(Math.sin(v.phase)), 0.78);
      if (isMoving) {
        drawY -= stepWave * (isSub ? 2.1 : 1.4);
        drawX += dir * Math.sin(v.phase * 2) * (isSub ? 0.45 : 0.25);
        const sq = Math.sin(v.phase * 2) * 0.065;
        bodyScaleX *= (1 - sq);
        bodyScaleY *= (1 + sq);
      } else if (!isWorking) {
        drawY += Math.sin(t * 2.3 + v.seed) * (isSub ? 0.45 : 0.30);
      }
      drawPixelOvalShadow(ctx, v.x, shadowY, Math.round(size * 0.30), isSub ? 3 : 2);
    }

    if (opts.isHovered) {
      ctx.strokeStyle = isOcean ? '#38bdf8' : '#facc15';
      ctx.lineWidth = 1;
      ctx.strokeRect(Math.round(drawX - size * 0.5) - 0.5, Math.round(drawY - size * 0.5) - 0.5, Math.round(size) + 1, Math.round(size) + 1);
    }

    if (spImg) {
      if (loco === 'swim') {
        drawSwimmingSpritePx(ctx, spImg, drawX, drawY, size * bodyScaleX, size * bodyScaleY, t + v.seed, isMoving ? 6.0 : 4.6, isSub ? 1.25 : 0.85, v.flipX);
      } else if (loco === 'sessile') {
        drawSwayingSpritePx(ctx, spImg, drawX, drawY, size * bodyScaleX, size * bodyScaleY, t, v.seed, v.flipX);
      } else {
        drawCrispSpritePx(ctx, spImg, drawX, drawY, size, size, v.flipX, 1, bodyScaleX, bodyScaleY);
      }
    }

    // 紧贴胸肩高度的搬运物资包（与步幅同步微震！）
    const handX = drawX + dir * (isSub ? 5 : 3) + (pose ? pose.handOffX : 0);
    const handY = drawY + (pose ? pose.handOffY : 0);
    if (v.carry) {
      drawVillagerBundle(ctx, drawX + dir * (isSub ? 4 : 3), drawY - (isSub ? 1 : 0), v.carry, isOcean);
    }

    // 紧贴角色手部的 Bresenham 旋转像素工具 / 仅隆冬手持暖灯
    const winterFactor = clamp01(opts.winterFactor || 0);
    if (isWorking && pose) {
      drawRotatingToolPx(ctx, handX, handY, pose.angle, v.job, v.flipX, isOcean, era, workU);
    } else if (!v.carry && winterFactor > 0.45) {
      drawWinterLantern(ctx, handX, handY, isOcean, isSub, winterFactor);
    }

    // 稀有温和气泡（彻底移除漂浮黄/蓝调试感方块！）
    if (isSub && v.chatTimer > 0 && !isWorking) {
      const bx = Math.round(drawX + 6), by = Math.round(drawY - size * 0.55 - 5);
      const bd = isOcean ? '#07151f' : '#0f172a';
      if ((opts.morale || 100) >= 105 && ((v.seed * 10) % 1) > 0.55) {
        px(ctx, bx - 2, by - 2, bd, 5, 4);
        px(ctx, bx - 2, by - 1, '#f43f5e', 2, 2);
        px(ctx, bx + 1, by - 1, '#f43f5e', 2, 2);
        px(ctx, bx - 1, by, '#fb7185', 3, 2);
        px(ctx, bx, by + 2, '#f43f5e', 1, 1);
      } else {
        drawOutlinedRect(ctx, bx - 4, by - 3, 9, 5, isOcean ? '#ecfeff' : '#f8fafc', bd);
        px(ctx, bx - 2, by - 1, isOcean ? '#0e7490' : '#475569', 1, 1);
        px(ctx, bx, by - 1, isOcean ? '#0e7490' : '#475569', 1, 1);
        px(ctx, bx + 2, by - 1, isOcean ? '#0e7490' : '#475569', 1, 1);
      }
    }
  }

  function updateOverviewVillagers(dt, t, state, viewData) {
    const profile = (viewData && viewData.profile) || {};
    const era = getEra(state, viewData);
    const layout = getOverviewLayout(era, profile);
    const species = viewData && viewData.species;
    const loco = getSpeciesLocomotion(species, profile);
    const rawPop = Math.floor((state && state.pop) || 0);
    // 总览小人保持清爽疏密（最多 12 名均匀分流至全部已解锁支路，绝不在单条路排成长蛇队列！）
    const pop = Math.max(1, Math.min(12, rawPop ? Math.max(2, Math.ceil(rawPop * 0.45)) : 1));

    const openRoutes = ['industry', 'farm', 'quarry', 'river', 'academy'].filter(z => isZoneOpen(z, state) && layout.roads[z]);
    const routes = openRoutes.length ? openRoutes : ['industry'];
    const routeSig = `${era}|${profile.isAquatic ? 'o' : 'l'}|${routes.join(',')}`;
    if (routeSig !== lastOverviewRouteSig) {
      overviewVillagers.length = 0;
      lastOverviewRouteSig = routeSig;
    }
    const bundleMap = {
      industry: era >= 3 ? 'steel' : (era === 2 ? 'ore' : 'logs'),
      farm: 'grain',
      quarry: era >= 2 ? 'ore' : 'stone',
      river: 'cargo',
      academy: 'scroll'
    };

    while (overviewVillagers.length < pop) {
      const idx = overviewVillagers.length;
      const rz = routes[idx % routes.length];
      const pts = layout.roads[rz] || [[208, 118], [98, 66]];
      const segIdx = Math.floor(idx / routes.length) % Math.max(1, pts.length - 1);
      const p0 = pts[segIdx], p1 = pts[Math.min(pts.length - 1, segIdx + 1)];
      const frac = ((idx * 0.37) % 0.85) + 0.08;
      const goingBack = (idx % 2 === 1);
      overviewVillagers.push({
        id: villagerIdSeq++,
        routeZone: rz,
        wpIdx: goingBack ? segIdx : Math.min(pts.length - 1, segIdx + 1),
        dir: goingBack ? -1 : 1,
        x: p0[0] + (p1[0] - p0[0]) * frac + (Math.random() - 0.5) * 8,
        y: p0[1] + (p1[1] - p0[1]) * frac + (Math.random() - 0.5) * 6,
        speed: 15 + (idx % 4) * 3.5,
        phase: Math.random() * 6,
        workPhase: (idx * 0.23) % 1,
        carry: (rawPop > 0 && goingBack) ? (bundleMap[rz] || 'cargo') : null,
        flipX: false,
        jumpTimer: 0,
        seed: idx * 1.37 + 0.5,
        dustTimer: Math.random() * 0.4
      });
    }
    if (overviewVillagers.length > pop) overviewVillagers.length = pop;

    const sessileAnchors = [[184, 114], [232, 114], [190, 134], [228, 134], [96, 68], [120, 76], [166, 98]];
    if (isZoneOpen('farm', state)) sessileAnchors.push([104, 162], [84, 178]);
    if (isZoneOpen('quarry', state)) sessileAnchors.push([310, 74], [336, 72]);
    if (isZoneOpen('river', state)) sessileAnchors.push([308, 162], [336, 172]);
    if (isZoneOpen('academy', state)) sessileAnchors.push([336, 60], [356, 68]);

    for (let i = 0; i < overviewVillagers.length; i++) {
      const v = overviewVillagers[i];
      if (v.jumpTimer > 0) v.jumpTimer = Math.max(0, v.jumpTimer - dt);
      if (loco === 'sessile') {
        const a = sessileAnchors[i % sessileAnchors.length];
        v.x = a[0]; v.y = a[1]; v.carry = null;
        continue;
      }
      if (!routes.includes(v.routeZone)) {
        v.routeZone = routes[i % routes.length];
        const resetPts = layout.roads[v.routeZone] || [[208, 118], [98, 66]];
        v.wpIdx = 1; v.dir = 1;
        v.x = resetPts[0][0] + (Math.random() - 0.5) * 10;
        v.y = resetPts[0][1] + (Math.random() - 0.5) * 8;
        v.carry = null;
      }
      const pts = layout.roads[v.routeZone] || [[208, 118], [98, 66]];
      const target = pts[Math.max(0, Math.min(pts.length - 1, v.wpIdx))];
      const tx = target[0] + Math.sin(v.seed * 4) * 4;
      const ty = target[1] + Math.cos(v.seed * 3) * 3;
      const dx = tx - v.x, dy = ty - v.y, d = Math.hypot(dx, dy);
      if (d <= 2.5) {
        v.wpIdx += v.dir;
        if (v.wpIdx >= pts.length) {
          v.wpIdx = Math.max(0, pts.length - 2); v.dir = -1;
          v.carry = rawPop > 0 ? (bundleMap[v.routeZone] || 'cargo') : null;
        } else if (v.wpIdx < 0) {
          v.wpIdx = Math.min(pts.length - 1, 1); v.dir = 1; v.carry = null;
          if (Math.random() < 0.35) v.routeZone = routes[(routes.indexOf(v.routeZone) + 1) % routes.length];
        }
      } else {
        v.x += (dx / d) * v.speed * dt;
        v.y += (dy / d) * v.speed * dt;
        v.flipX = dx < 0;
        v.phase += dt * 8.2;
        v.dustTimer -= dt;
        if (v.dustTimer <= 0) {
          v.dustTimer = 0.58 + Math.random() * 0.38;
          if (loco === 'walk' && v.carry) {
            fxParticles.push({ zone: 'overview', x: v.x, y: v.y + 6, vx: -dx / d * 3, vy: -2.5, grav: 0, color: '#d6d3d1', size: 1, shape: 'pixel', age: 0, life: 0.28 });
          } else if (loco === 'swim') {
            fxParticles.push({ zone: 'overview', x: v.x, y: v.y, vx: 0, vy: -9, grav: 0, color: '#bae6fd', size: 1, shape: 'bubble', age: 0, life: 0.48 });
          }
        }
      }
    }
  }

  function desiredZoneRoster(zoneId, state) {
    const j = (state && state.jobs) || {};
    const pop = Math.floor((state && state.pop) || 0);
    const list = [];
    const push = (job, count) => { for (let i = 0; i < count; i++) list.push({ job, slot: i }); };

    if (zoneId === 'center') {
      push('banker', Math.min(2, j.banker || 0));
      push('scholar', Math.min(2, j.scholar || 0));
      push('artisan', Math.min(1, j.artisan || 0));
      push('soldier', Math.min(1, j.soldier || 0));
      push('farmer', Math.max(1, Math.min(2, Math.max(1, pop) - list.length)));
    } else if (zoneId === 'industry') {
      push('smelter', Math.min(3, j.smelter || 0));
      push('artisan', Math.min(2, j.artisan || 0));
      push('lumberjack', Math.min(2, j.lumberjack || 0));
      if (!list.length) push('lumberjack', 1);
    } else if (zoneId === 'farm') {
      push('farmer', Math.max(1, Math.min(6, j.farmer || 1)));
    } else if (zoneId === 'quarry') {
      push('quarry', Math.min(2, j.quarry || 0));
      push('miner', Math.min(2, j.miner || 0));
      push('coal_miner', Math.min(2, j.coal_miner || 0));
      push('soldier', Math.min(1, j.soldier || 0));
      if (!list.length) push('quarry', 1);
    } else if (zoneId === 'river') {
      push('soldier', Math.min(3, j.soldier || 0));
      push('banker', Math.min(2, j.banker || 0));
      push('farmer', Math.min(2, j.farmer || 0));
      if (!list.length) push('farmer', 1);
    } else if (zoneId === 'academy') {
      push('scholar', Math.max(1, Math.min(4, j.scholar || 1)));
      push('artisan', Math.min(1, j.artisan || 0));
    }
    return list.slice(0, 7);
  }

  // ---- 严格地形安全围栏（彻底杜绝河港踩水与奇观底座穿模！） ----
  function clampZoneVillagerPoint(zoneId, era, isOcean, pxVal, pyVal, L, fallbackSeed) {
    let x = Math.max(22, Math.min(WORLD_W - 22, pxVal));
    let y = Math.max(38, Math.min(WORLD_H - 18, pyVal));

    if (zoneId === 'river' && !isOcean) {
      if (era === 1) {
        // E1 河岸：严格限定在北/东干燥草地与芦苇岸线之上，严禁踏入河水！
        x = Math.max(116, Math.min(362, x));
        let maxDryY;
        if (x < 190) maxDryY = 104;
        else if (x < 242) maxDryY = 104 + (x - 190) * 1.38;
        else maxDryY = 192;
        y = Math.max(58, Math.min(maxDryY, y));
      } else if (era === 2) {
        // E2 河港：严格限定于干燥石砌码头多边形（y <= quayWaterEdge(x) - 12px 安全余量！）
        x = Math.max(82, Math.min(306, x));
        const minQuayY = Math.max(48, 120 - (x - 76) * 0.44, 48 + Math.max(0, (x - 234) * 0.36));
        const maxQuayY = Math.min(156, 156 - (x - 132) * 0.455);
        y = Math.max(minQuayY, Math.min(maxQuayY, y));
      } else {
        // E3 铁壁大港：严格限定于主东石砌码头广场或西南栈桥/北堡高台，绝不踩水！
        if (x < 168 && y > 132) {
          // 港口栈桥面
          x = Math.max(122, Math.min(182, x));
          y = Math.max(146, Math.min(172, y));
        } else if (x < 158 && y < 96) {
          // 铁壁高台
          x = Math.max(66, Math.min(152, x));
          y = Math.max(48, Math.min(76, y));
        } else {
          // 主东码头石坪
          x = Math.max(182, Math.min(306, x));
          const minQuayY = 74 + Math.max(0, (x - 246) * 0.42);
          const maxQuayY = Math.min(142, 86 + (x - 172) * 0.45);
          y = Math.max(minQuayY, Math.min(maxQuayY, y));
        }
      }
      return [x, y];
    }

    if (zoneId === 'center' && L) {
      // 避让中枢喷泉/火塘与三大奇观/主建筑底座，确保小人沿铺石环廊自然走动
      const wz = L.workerZone || [110, 82, 304, 176];
      x = Math.max(wz[0], Math.min(wz[2], x));
      y = Math.max(wz[1], Math.min(wz[3], y));
      if (L.centerPos) {
        const avoidRx = era >= 2 ? 52 : 27;
        const avoidRy = era >= 2 ? 36 : 22;
        const dx = x - L.centerPos[0], dy = y - L.centerPos[1];
        const ell = Math.hypot(dx / avoidRx, dy / avoidRy);
        if (ell < 1.0) {
          const ang = ell > 0.02 ? Math.atan2(dy / avoidRy, dx / avoidRx) : fallbackSeed;
          x = L.centerPos[0] + Math.cos(ang) * (avoidRx + 3);
          y = L.centerPos[1] + Math.sin(ang) * (avoidRy + 3);
        }
      }
      const plinths = [L.wonderPos, L.stoneWonderPos, L.bronzeWonderPos, L.culturePos];
      for (let p = 0; p < plinths.length; p++) {
        const pt = plinths[p];
        if (!pt) continue;
        const dx = x - pt[0], dy = y - (pt[1] - 8);
        const dist = Math.hypot(dx, dy);
        if (dist < 22) {
          const ang = dist > 0.5 ? Math.atan2(dy, dx) : (fallbackSeed + p);
          x = pt[0] + Math.cos(ang) * 23;
          y = (pt[1] - 8) + Math.sin(ang) * 23;
        }
      }
      return [Math.max(wz[0], Math.min(wz[2], x)), Math.max(wz[1], Math.min(wz[3], y))];
    }

    return [x, y];
  }

  // ---- 六大子场景全时代真实工位与搬运路线表（直指实际农垄/矿壁/炉砧/树干/讲台/货箱！） ----
  function getZoneWorkStations(zoneId, era, isOcean, state, L) {
    if (zoneId === 'farm') {
      const activeN = Math.max(1, getFarmActivePlots(state));
      // 打破僵硬单排队列：农夫直接站在各农田垄沟旁面向作物耕作，1-2 名挑夫往返西北粮仓，1 名看护东侧水闸/水车！
      const furrowSlots = [
        { x: 147, y: 74,  workTarget: [176, 70],  mode: 'work' },
        { x: 204, y: 70,  workTarget: [232, 68],  mode: 'work' },
        { x: 258, y: 74,  workTarget: [286, 72],  mode: 'work' },
        { x: 142, y: 162, workTarget: [112, 160], mode: 'work' },
        { x: 226, y: 162, workTarget: [194, 160], mode: 'work' },
        { x: 226, y: 152, workTarget: [262, 158], mode: 'work' }
      ];
      const stations = [
        furrowSlots[0],
        furrowSlots[Math.min(1, activeN - 1)],
        // 挑夫：搬运谷束/巨藻捆往返作物与西北粮仓阶梯
        { x: 124, y: 108, workTarget: [102, 82], mode: 'haul', haulFrom: [168, 114], haulTo: [104, 96], carry: 'grain' },
        furrowSlots[Math.min(3, activeN - 1)],
        // 东侧水闸/水车/潮汐轮机技工
        { x: 324, y: 116, workTarget: [352, 114], mode: 'work' },
        furrowSlots[Math.min(4, activeN - 1)]
      ];
      return stations;
    }

    if (zoneId === 'industry') {
      if (era === 1) {
        return [
          { jobPref: 'lumberjack', x: 112, y: 94,  workTarget: [92, 86],   mode: 'work' },
          { jobPref: 'lumberjack', x: 198, y: 90,  workTarget: [220, 84],  mode: 'work' },
          { jobPref: 'smelter',    x: 292, y: 138, workTarget: [314, 130], mode: 'work' },
          { jobPref: 'artisan',    x: 130, y: 152, workTarget: [152, 144], mode: 'work' },
          { jobPref: 'artisan',    x: 236, y: 138, workTarget: [258, 130], mode: 'work' },
          { jobPref: 'smelter',    x: 170, y: 158, workTarget: [152, 146], mode: 'haul', haulFrom: [118, 156], haulTo: [294, 140], carry: 'logs' },
          { jobPref: 'lumberjack', x: 322, y: 96,  workTarget: [344, 88],  mode: 'work' }
        ];
      }
      if (era === 2) {
        if (isOcean) {
          return [
            { jobPref: 'smelter',    x: 196, y: 96,  workTarget: [222, 88],  mode: 'work' },
            { jobPref: 'smelter',    x: 156, y: 124, workTarget: [132, 118], mode: 'work' },
            { jobPref: 'artisan',    x: 286, y: 124, workTarget: [312, 120], mode: 'work' },
            { jobPref: 'artisan',    x: 136, y: 182, workTarget: [112, 178], mode: 'work' },
            { jobPref: 'lumberjack', x: 256, y: 178, workTarget: [234, 174], mode: 'work' },
            { jobPref: 'smelter',    x: 204, y: 146, workTarget: [234, 176], mode: 'haul', haulFrom: [234, 172], haulTo: [142, 124], carry: 'ore' }
          ];
        }
        return [
          { jobPref: 'smelter',    x: 130, y: 134, workTarget: [104, 130], mode: 'work' },
          { jobPref: 'smelter',    x: 182, y: 78,  workTarget: [208, 74],  mode: 'work' },
          { jobPref: 'artisan',    x: 286, y: 134, workTarget: [312, 130], mode: 'work' },
          { jobPref: 'artisan',    x: 188, y: 128, workTarget: [208, 124], mode: 'work' },
          { jobPref: 'lumberjack', x: 130, y: 76,  workTarget: [104, 72],  mode: 'work' },
          { jobPref: 'artisan',    x: 130, y: 198, workTarget: [104, 194], mode: 'work' },
          { jobPref: 'smelter',    x: 234, y: 196, workTarget: [208, 194], mode: 'haul', haulFrom: [212, 192], haulTo: [128, 136], carry: 'ore' }
        ];
      }
      // Era 3 Land & Ocean 钢铁工区：紧贴五大基座高炉/水泥/玻璃/锅炉/齿轮台劳作，绝不挤在过道中央！
      if (isOcean) {
        return [
          { jobPref: 'smelter',    x: 184, y: 146, workTarget: [210, 144], mode: 'work' },
          { jobPref: 'smelter',    x: 236, y: 146, workTarget: [210, 144], mode: 'work' },
          { jobPref: 'artisan',    x: 136, y: 138, workTarget: [110, 136], mode: 'work' },
          { jobPref: 'artisan',    x: 288, y: 138, workTarget: [314, 136], mode: 'work' },
          { jobPref: 'smelter',    x: 168, y: 186, workTarget: [142, 184], mode: 'work' },
          { jobPref: 'lumberjack', x: 270, y: 186, workTarget: [296, 184], mode: 'work' },
          { jobPref: 'lumberjack', x: 88,  y: 92,  workTarget: [66, 86],   mode: 'work' }
        ];
      }
      return [
        { jobPref: 'smelter',    x: 186, y: 148, workTarget: [213, 144], mode: 'work' },
        { jobPref: 'smelter',    x: 240, y: 148, workTarget: [213, 144], mode: 'work' },
        { jobPref: 'artisan',    x: 140, y: 144, workTarget: [113, 140], mode: 'work' },
        { jobPref: 'artisan',    x: 288, y: 144, workTarget: [315, 140], mode: 'work' },
        { jobPref: 'smelter',    x: 170, y: 190, workTarget: [142, 186], mode: 'work' },
        { jobPref: 'lumberjack', x: 258, y: 190, workTarget: [286, 186], mode: 'work' },
        { jobPref: 'lumberjack', x: 92,  y: 98,  workTarget: [66, 94],   mode: 'work' }
      ];
    }

    if (zoneId === 'quarry') {
      if (era === 1) {
        // 紧贴崖壁、矿脉、洞口与石堆采凿！
        return [
          { jobPref: 'quarry',     x: 78,  y: 126, workTarget: [76, 108],  mode: 'work' },
          { jobPref: 'miner',      x: 204, y: 124, workTarget: [214, 104], mode: 'work' },
          { jobPref: 'miner',      x: 246, y: 128, workTarget: [242, 108], mode: 'work' },
          { jobPref: 'quarry',     x: 138, y: 164, workTarget: [116, 160], mode: 'work' },
          { jobPref: 'coal_miner', x: 316, y: 130, workTarget: [336, 114], mode: 'work' },
          { jobPref: 'soldier',    x: 280, y: 162, workTarget: [310, 164], mode: 'work' },
          { jobPref: 'quarry',     x: 164, y: 154, workTarget: [116, 160], mode: 'haul', haulFrom: [204, 130], haulTo: [132, 164], carry: 'stone' }
        ];
      }
      // Era 2 & Era 3 岩崖矿堡：矿工直面岩崖矿脉与竖井洞口，卫兵守卫高台堡垒（绝不踩碎石路！）
      return [
        { jobPref: 'miner',      x: 76,  y: 130, workTarget: [74, 110],  mode: 'work' },
        { jobPref: 'miner',      x: 196, y: 128, workTarget: [212, 106], mode: 'work' },
        { jobPref: 'coal_miner', x: 130, y: 174, workTarget: [100, 170], mode: 'work' },
        { jobPref: 'quarry',     x: 236, y: 130, workTarget: [238, 110], mode: 'work' },
        { jobPref: 'coal_miner', x: 312, y: 102, workTarget: [340, 94],  mode: 'work' },
        { jobPref: 'soldier',    x: 274, y: 158, workTarget: [304, 158], mode: 'work' },
        { jobPref: 'quarry',     x: 168, y: 166, workTarget: [192, 166], mode: 'haul', haulFrom: [196, 132], haulTo: [188, 168], carry: 'ore' }
      ];
    }

    if (zoneId === 'river') {
      if (era === 1) {
        if (isOcean) {
          return [
            { jobPref: 'farmer',  x: 190, y: 112, workTarget: [152, 128], mode: 'work' },
            { jobPref: 'farmer',  x: 242, y: 146, workTarget: [210, 156], mode: 'work' },
            { jobPref: 'soldier', x: 136, y: 66,  workTarget: [164, 72],  mode: 'work' },
            { jobPref: 'soldier', x: 282, y: 112, workTarget: [312, 120], mode: 'work' },
            { jobPref: 'banker',  x: 318, y: 140, workTarget: [338, 134], mode: 'work' },
            { jobPref: 'soldier', x: 332, y: 74,  workTarget: [358, 56],  mode: 'work' }
          ];
        }
        // E1 陆地河岸：渔猎者沿草地河岸与芦苇滩面向河水/晾晒架，哨兵守望哨塔山坡！
        return [
          { jobPref: 'farmer',  x: 184, y: 100, workTarget: [156, 124], mode: 'work' },
          { jobPref: 'farmer',  x: 236, y: 148, workTarget: [204, 158], mode: 'work' },
          { jobPref: 'soldier', x: 138, y: 68,  workTarget: [166, 76],  mode: 'work' },
          { jobPref: 'soldier', x: 266, y: 98,  workTarget: [294, 98],  mode: 'work' },
          { jobPref: 'banker',  x: 310, y: 138, workTarget: [336, 134], mode: 'work' },
          { jobPref: 'soldier', x: 334, y: 68,  workTarget: [360, 56],  mode: 'work' }
        ];
      }
      if (era === 2) {
        if (isOcean) {
          return [
            { jobPref: 'banker',  x: 204, y: 106, workTarget: [232, 102], mode: 'work' },
            { jobPref: 'banker',  x: 158, y: 122, workTarget: [138, 124], mode: 'haul', haulFrom: [146, 124], haulTo: [222, 106], carry: 'cargo' },
            { jobPref: 'soldier', x: 140, y: 108, workTarget: [176, 112], mode: 'work' },
            { jobPref: 'soldier', x: 254, y: 92,  workTarget: [276, 86],  mode: 'work' },
            { jobPref: 'farmer',  x: 184, y: 94,  workTarget: [210, 100], mode: 'work' },
            { jobPref: 'soldier', x: 212, y: 122, workTarget: [238, 114], mode: 'work' }
          ];
        }
        // E2 陆地河港：全部严格站立于干燥石砌码头面之上，搬运工沿码头斜轴往返搬箱！
        return [
          { jobPref: 'banker',  x: 212, y: 104, workTarget: [236, 102], mode: 'work' },
          { jobPref: 'banker',  x: 174, y: 126, workTarget: [152, 140], mode: 'haul', haulFrom: [154, 132], haulTo: [228, 100], carry: 'cargo' },
          { jobPref: 'soldier', x: 148, y: 112, workTarget: [178, 122], mode: 'work' },
          { jobPref: 'soldier', x: 266, y: 78,  workTarget: [294, 80],  mode: 'work' },
          { jobPref: 'farmer',  x: 122, y: 142, workTarget: [148, 144], mode: 'work' },
          { jobPref: 'farmer',  x: 202, y: 84,  workTarget: [178, 82],  mode: 'work' },
          { jobPref: 'soldier', x: 238, y: 74,  workTarget: [262, 82],  mode: 'work' }
        ];
      }
      // Era 3 铁壁大港：干燥东石坪搬运钢箱 + 堡垒卫兵守岗（零踩水！）
      if (isOcean) {
        return [
          { jobPref: 'soldier', x: 138, y: 72,  workTarget: [164, 78],  mode: 'work' },
          { jobPref: 'banker',  x: 252, y: 104, workTarget: [284, 92],  mode: 'work' },
          { jobPref: 'banker',  x: 214, y: 122, workTarget: [130, 144], mode: 'haul', haulFrom: [274, 102], haulTo: [188, 134], carry: 'steel' },
          { jobPref: 'soldier', x: 274, y: 136, workTarget: [306, 148], mode: 'work' },
          { jobPref: 'farmer',  x: 162, y: 142, workTarget: [132, 144], mode: 'work' },
          { jobPref: 'soldier', x: 234, y: 132, workTarget: [264, 136], mode: 'work' }
        ];
      }
      return [
        { jobPref: 'soldier', x: 138, y: 66,  workTarget: [164, 72],  mode: 'work' },
        { jobPref: 'banker',  x: 244, y: 112, workTarget: [224, 106], mode: 'work' },
        { jobPref: 'banker',  x: 216, y: 92,  workTarget: [256, 86],  mode: 'haul', haulFrom: [222, 98], haulTo: [276, 122], carry: 'steel' },
        { jobPref: 'soldier', x: 288, y: 116, workTarget: [314, 126], mode: 'work' },
        { jobPref: 'farmer',  x: 152, y: 158, workTarget: [138, 160], mode: 'work' },
        { jobPref: 'soldier', x: 204, y: 86,  workTarget: [232, 96],  mode: 'work' },
        { jobPref: 'farmer',  x: 284, y: 130, workTarget: [268, 126], mode: 'work' }
      ];
    }

    if (zoneId === 'academy') {
      if (isOcean) {
        return [
          { jobPref: 'scholar', x: 146, y: 108, workTarget: [114, 104], mode: 'work' },
          { jobPref: 'scholar', x: 272, y: 104, workTarget: [304, 100], mode: 'work' },
          { jobPref: 'scholar', x: 150, y: 170, workTarget: [118, 172], mode: 'work' },
          { jobPref: 'scholar', x: 208, y: 114, workTarget: [208, 130], mode: 'work' },
          { jobPref: 'artisan', x: 268, y: 172, workTarget: [298, 174], mode: 'work' }
        ];
      }
      return [
        { jobPref: 'scholar', x: 180, y: 78,  workTarget: [208, 60],  mode: 'work' },
        { jobPref: 'scholar', x: 304, y: 80,  workTarget: [336, 66],  mode: 'work' },
        { jobPref: 'scholar', x: 118, y: 132, workTarget: [86, 130],  mode: 'work' },
        { jobPref: 'scholar', x: 236, y: 124, workTarget: [208, 122], mode: 'work' },
        { jobPref: 'artisan', x: 302, y: 136, workTarget: [333, 134], mode: 'work' }
      ];
    }

    // center：沿中枢铺石环廊分配自然工位（远离奇观与喷泉底座）
    if (era === 1) {
      return [
        { jobPref: 'artisan', x: 104, y: 168, workTarget: [80, 170],  mode: 'work' },
        { jobPref: 'scholar', x: 306, y: 66,  workTarget: [334, 56],  mode: 'work' },
        { jobPref: 'banker',  x: 168, y: 174, workTarget: [146, 182], mode: 'work' },
        { jobPref: 'soldier', x: 320, y: 174, workTarget: [348, 182], mode: 'work' },
        { jobPref: 'farmer',  x: 176, y: 126, workTarget: [208, 114], mode: 'haul', haulFrom: [164, 136], haulTo: [248, 136], carry: 'grain' },
        { jobPref: 'farmer',  x: 248, y: 124, workTarget: [208, 114], mode: 'work' }
      ];
    }
    return [
      { jobPref: 'banker',  x: 122, y: 124, workTarget: [92, 124],  mode: 'work' },
      { jobPref: 'banker',  x: 294, y: 132, workTarget: [324, 134], mode: 'work' },
      { jobPref: 'scholar', x: 296, y: 92,  workTarget: [336, 72],  mode: 'work' },
      { jobPref: 'scholar', x: 162, y: 158, workTarget: [208, 120], mode: 'work' },
      { jobPref: 'artisan', x: 126, y: 146, workTarget: [94, 128],  mode: 'work' },
      { jobPref: 'soldier', x: 288, y: 168, workTarget: [328, 182], mode: 'work' },
      { jobPref: 'farmer',  x: 256, y: 156, workTarget: [208, 120], mode: 'haul', haulFrom: [148, 152], haulTo: [268, 152], carry: 'cargo' }
    ];
  }

  function assignStationsToRoster(roster, stations) {
    const used = new Set();
    const out = new Array(roster.length);
    // 第一轮：优先匹配职业一致的工位
    for (let i = 0; i < roster.length; i++) {
      const job = roster[i].job;
      for (let s = 0; s < stations.length; s++) {
        if (used.has(s)) continue;
        if (stations[s].jobPref === job) {
          used.add(s);
          out[i] = stations[s];
          break;
        }
      }
    }
    // 第二轮：按顺序分配剩余工位
    let cursor = 0;
    for (let i = 0; i < roster.length; i++) {
      if (out[i]) continue;
      while (cursor < stations.length && used.has(cursor)) cursor++;
      const pick = cursor < stations.length ? stations[cursor] : stations[i % stations.length];
      used.add(cursor);
      out[i] = pick;
    }
    return out;
  }

  function updateSubVillagers(zoneId, dt, t, state, viewData) {
    const arr = subVillagers[zoneId];
    if (!arr) return;
    const profile = (viewData && viewData.profile) || {};
    const isOcean = !!profile.isAquatic;
    const era = getEra(state, viewData);
    const L = getSubLayout(zoneId, era, isOcean);
    const roster = desiredZoneRoster(zoneId, state);
    const loco = getSpeciesLocomotion(viewData && viewData.species, profile);
    const stations = getZoneWorkStations(zoneId, era, isOcean, state, L);
    const assigned = assignStationsToRoster(roster, stations);
    const layoutSig = `${zoneId}|${era}|${isOcean ? 'o' : 'l'}`;

    const initWorkPhases = [0.46, 0.22, 0.53, 0.74, 0.38, 0.62, 0.14];

    while (arr.length < roster.length) {
      const idx = arr.length;
      const spec = roster[idx];
      const st = assigned[idx] || { x: 208, y: 120, workTarget: [208, 108], mode: 'work' };
      const [sx, sy] = clampZoneVillagerPoint(zoneId, era, isOcean, st.x, st.y, L, idx * 1.15 + 0.4);
      const isHauler = st.mode === 'haul' && loco !== 'sessile';
      const wPh = initWorkPhases[idx % initWorkPhases.length];
      arr.push({
        id: villagerIdSeq++,
        job: spec.job,
        layoutSig,
        x: sx, y: sy,
        tx: isHauler ? st.haulTo[0] : sx,
        ty: isHauler ? st.haulTo[1] : sy,
        homeX: sx, homeY: sy,
        workTarget: st.workTarget ? st.workTarget.slice() : [sx + 18, sy],
        mode: isHauler ? 'haul' : 'work',
        haulFrom: st.haulFrom ? st.haulFrom.slice() : null,
        haulTo: st.haulTo ? st.haulTo.slice() : null,
        haulLeg: 0,
        haulCarryKind: st.carry || 'cargo',
        speed: isHauler ? (18 + (idx % 3) * 2.5) : (20 + (idx % 3) * 3.0),
        phase: idx * 1.3,
        workPhase: wPh,
        prevWorkU: wPh,
        state: isHauler ? 'move' : 'work',
        stateTimer: 4.5 + (idx % 3) * 1.6,
        flipX: st.workTarget ? (st.workTarget[0] < sx) : (idx % 2 === 1),
        carry: isHauler ? (st.carry || 'cargo') : null,
        jumpTimer: 0,
        inspireCd: 0,
        chatTimer: 0,
        dustTimer: 0.25 + (idx % 3) * 0.18,
        seed: idx * 1.63 + 0.7
      });
    }
    if (arr.length > roster.length) arr.length = roster.length;

    for (let i = 0; i < arr.length; i++) {
      const v = arr[i];
      const st = assigned[i] || { x: 208, y: 120, workTarget: [208, 108], mode: 'work' };
      v.job = roster[i].job;

      // 当时代演进或陆海切换时，立即重绑定到当前布局的精准工位，避免停留在旧坐标或水中！
      if (v.layoutSig !== layoutSig) {
        const [nx, ny] = clampZoneVillagerPoint(zoneId, era, isOcean, st.x, st.y, L, v.seed);
        const isHauler = st.mode === 'haul' && loco !== 'sessile';
        v.layoutSig = layoutSig;
        v.x = nx; v.y = ny;
        v.homeX = nx; v.homeY = ny;
        v.workTarget = st.workTarget ? st.workTarget.slice() : [nx + 18, ny];
        v.mode = isHauler ? 'haul' : 'work';
        v.haulFrom = st.haulFrom ? st.haulFrom.slice() : null;
        v.haulTo = st.haulTo ? st.haulTo.slice() : null;
        v.haulLeg = 0;
        v.haulCarryKind = st.carry || 'cargo';
        v.tx = isHauler && v.haulTo ? v.haulTo[0] : nx;
        v.ty = isHauler && v.haulTo ? v.haulTo[1] : ny;
        v.state = isHauler ? 'move' : 'work';
        v.carry = isHauler ? v.haulCarryKind : null;
        v.flipX = v.workTarget[0] < v.x;
      } else {
        v.workTarget = st.workTarget ? st.workTarget.slice() : v.workTarget;
      }

      if (v.jumpTimer > 0) v.jumpTimer = Math.max(0, v.jumpTimer - dt);
      if (v.inspireCd > 0) v.inspireCd = Math.max(0, v.inspireCd - dt);
      if (v.chatTimer > 0) v.chatTimer = Math.max(0, v.chatTimer - dt);
      else if (Math.random() < dt * 0.045) v.chatTimer = 2.0 + Math.random() * 1.0;

      const cycSpd = getJobCycleSpeed(v.job);
      if (loco === 'sessile') {
        const prevU = ((v.workPhase % 1) + 1) % 1;
        v.workPhase += dt * cycSpd;
        const curU = ((v.workPhase % 1) + 1) % 1;
        v.flipX = v.workTarget ? (v.workTarget[0] < v.x) : v.flipX;
        const [cx2, cy2] = clampZoneVillagerPoint(zoneId, era, isOcean, v.homeX, v.homeY, L, v.seed);
        v.x = cx2; v.y = cy2;
        if (prevU < 0.54 && curU >= 0.54) {
          const tip = getToolContactTip(v.x, v.y, v.job, v.flipX);
          emitWorkImpactParticles(zoneId, v.job, tip.tipX, tip.tipY, v.flipX ? -1 : 1, isOcean, era);
        }
        continue;
      }

      // 搬运工循环模式：在起点与终点之间往返搬运清晰像素货包
      if (v.mode === 'haul' && v.haulFrom && v.haulTo) {
        const tgt = v.haulLeg === 0 ? v.haulTo : v.haulFrom;
        const [clTx, clTy] = clampZoneVillagerPoint(zoneId, era, isOcean, tgt[0], tgt[1], L, v.seed);
        v.tx = clTx; v.ty = clTy;
        const dx = v.tx - v.x, dy = v.ty - v.y, d = Math.hypot(dx, dy);
        if (d <= 2.5) {
          v.haulLeg = v.haulLeg === 0 ? 1 : 0;
          v.carry = v.haulLeg === 0 ? v.haulCarryKind : null;
        } else {
          v.state = 'move';
          v.x += (dx / d) * v.speed * dt;
          v.y += (dy / d) * v.speed * dt;
          v.flipX = dx < 0;
          v.phase += dt * 8.6;
          v.dustTimer -= dt;
          if (v.dustTimer <= 0) {
            v.dustTimer = 0.42 + Math.random() * 0.25;
            if (loco === 'walk') {
              workParticles.push({
                zone: zoneId, x: v.x, y: v.y + 9, vx: -dx / d * 4, vy: -3, grav: 12,
                color: '#d6d3d1', outline: '#1e293b', size: 1, shape: 'pixel', floorY: v.y + 11, age: 0, life: 0.28
              });
            } else if (loco === 'swim') {
              workParticles.push({
                zone: zoneId, x: v.x, y: v.y + 2, vx: -dx / d * 3, vy: -10, grav: -4,
                color: '#bae6fd', shape: 'bubble', floorY: 0, age: 0, life: 0.48
              });
            }
          }
        }
        const [fx, fy] = clampZoneVillagerPoint(zoneId, era, isOcean, v.x, v.y, L, v.seed);
        v.x = fx; v.y = fy;
        continue;
      }

      // 固定工位精耕细作模式（大部分时间面向工位挥动工具 + 偶尔在工位小范围微移调位）
      v.stateTimer -= dt;
      if (v.state === 'move') {
        const dx = v.tx - v.x, dy = v.ty - v.y, d = Math.hypot(dx, dy);
        if (d <= 2.0 || v.stateTimer <= 0) {
          v.state = 'work';
          v.stateTimer = 4.6 + Math.random() * 3.2;
          if (v.workTarget) v.flipX = v.workTarget[0] < v.x;
        } else {
          v.x += (dx / d) * v.speed * dt;
          v.y += (dy / d) * v.speed * dt;
          v.flipX = dx < 0;
          v.phase += dt * 8.2;
          if (loco === 'swim') {
            v.dustTimer -= dt;
            if (v.dustTimer <= 0) {
              v.dustTimer = 0.55;
              workParticles.push({
                zone: zoneId, x: v.x, y: v.y + 2, vx: 0, vy: -9, grav: -4,
                color: '#bae6fd', shape: 'bubble', floorY: 0, age: 0, life: 0.45
              });
            }
          }
        }
      } else {
        // 严格面向实际工位目标！
        if (v.workTarget) v.flipX = v.workTarget[0] < v.x;
        const prevU = ((v.workPhase % 1) + 1) % 1;
        v.workPhase += dt * cycSpd;
        const curU = ((v.workPhase % 1) + 1) % 1;
        v.prevWorkU = prevU;

        // 边沿触发每周期仅发射一次精准撞击粒子！
        const triggerThreshold = (v.job === 'scholar' || v.job === 'banker') ? 0.50 : 0.54;
        if (v.job !== 'soldier' && prevU < triggerThreshold && curU >= triggerThreshold) {
          const tip = getToolContactTip(v.x, v.y, v.job, v.flipX);
          emitWorkImpactParticles(zoneId, v.job, tip.tipX, tip.tipY, v.flipX ? -1 : 1, isOcean, era);
        }

        if (v.stateTimer <= 0) {
          // 仅在工位周边极小范围 ±6px 调整站姿，绝不脱离工位乱跑！
          v.state = 'move';
          v.stateTimer = 1.4 + Math.random() * 0.8;
          const jx = v.homeX + (Math.random() - 0.5) * 10;
          const jy = v.homeY + (Math.random() - 0.5) * 6;
          const [ntx, nty] = clampZoneVillagerPoint(zoneId, era, isOcean, jx, jy, L, v.seed + t);
          v.tx = ntx;
          v.ty = nty;
        }
      }

      const [fx, fy] = clampZoneVillagerPoint(zoneId, era, isOcean, v.x, v.y, L, v.seed);
      v.x = fx; v.y = fy;
    }
  }

  // =========================================================================
  // 8. 场景动力学步进（船队、商车、飞鸟/游鱼/水母、农作物、害虫、猎物与闪光衰减）
  // =========================================================================
  function samplePolyline(pts, u) {
    if (!pts || !pts.length) return { x: 208, y: 118, dx: 1, dy: 0 };
    if (pts.length === 1) return { x: pts[0][0], y: pts[0][1], dx: 1, dy: 0 };
    const cu = clamp01(u);
    const total = pts.length - 1;
    const f = cu * total;
    const idx = Math.min(total - 1, Math.floor(f));
    const local = f - idx;
    const a = pts[idx], b = pts[idx + 1];
    return { x: a[0] + (b[0] - a[0]) * local, y: a[1] + (b[1] - a[1]) * local, dx: b[0] - a[0], dy: b[1] - a[1] };
  }

  function stepSceneDynamics(dt, t, state, viewData) {
    const era = getEra(state, viewData);
    const isOcean = !!(viewData && viewData.profile && viewData.profile.isAquatic);

    // 闪光衰减
    const decayKeys = [
      'canalSplash', 'granaryFlash', 'millFlash', 'wonderPulse', 'centerFlash',
      'marketFlash', 'taxFlash', 'festivalFlash', 'craftFlash', 'smelterFlare',
      'masonryFlash', 'oreFlash', 'drillFlash', 'wharfFlash', 'spyFlash',
      'obsFlash', 'academyFlash', 'pressFlash', 'pastureFlash', 'raidHitFlash'
    ];
    for (let i = 0; i < decayKeys.length; i++) {
      if (sceneSim[decayKeys[i]] > 0) sceneSim[decayKeys[i]] = Math.max(0, sceneSim[decayKeys[i]] - dt);
    }
    for (let i = 0; i < 3; i++) {
      if (sceneSim.forestTreeShake[i] > 0) sceneSim.forestTreeShake[i] = Math.max(0, sceneSim.forestTreeShake[i] - dt);
    }

    // 农田 6 地块生长与害虫
    const activePlots = getFarmActivePlots(state);
    const growRate = (state && state.buffs && state.buffs.harvest > 0) ? 0.048 : 0.028;
    for (let i = 0; i < sceneSim.farmPlots.length; i++) {
      const ps = sceneSim.farmPlots[i];
      if (ps.harvestFlash > 0) ps.harvestFlash = Math.max(0, ps.harvestFlash - dt);
      if (i < activePlots) ps.growth = Math.min(1, ps.growth + growRate * dt * (0.85 + (i % 3) * 0.12));
    }
    if (activePlots > 0) {
      if (sceneSim.farmPest.active) {
        sceneSim.farmPest.timer -= dt;
        if (sceneSim.farmPest.timer <= 0) {
          sceneSim.farmPest.active = false;
          sceneSim.farmPest.cooldown = 22 + Math.random() * 10;
        }
      } else {
        sceneSim.farmPest.cooldown -= dt;
        if (sceneSim.farmPest.cooldown <= 0 && activeZone === 'farm') {
          sceneSim.farmPest.active = true;
          sceneSim.farmPest.plotIdx = Math.floor(Math.random() * activePlots);
          sceneSim.farmPest.timer = 26;
        }
      }
    } else {
      sceneSim.farmPest.active = false;
    }

    // 河岸猎物（Era 1 spr_deer_prey / spr_sea_prey）与跃鱼
    const rp = sceneSim.riverPrey;
    if (rp.active) {
      rp.moveTimer -= dt;
      const dx = rp.tx - rp.x, dy = rp.ty - rp.y, d = Math.hypot(dx, dy);
      if (d <= 3 || rp.moveTimer <= 0) {
        const sp = CIV_LAYOUTS.sub.river_1.preySpawns;
        const pick = sp[Math.floor(Math.random() * sp.length)];
        rp.tx = pick[0] + (Math.random() - 0.5) * 16;
        rp.ty = pick[1] + (Math.random() - 0.5) * 12;
        rp.moveTimer = 3.2 + Math.random() * 2.4;
      } else {
        rp.x += (dx / d) * 14 * dt;
        rp.y += (dy / d) * 14 * dt;
        rp.flipX = dx < 0;
      }
    } else {
      rp.cooldown -= dt;
      if (rp.cooldown <= 0) { rp.active = true; rp.moveTimer = 2.0; }
    }
    const fj = sceneSim.riverFishJump;
    if (fj.active) {
      fj.t += dt * 1.4;
      if (fj.t >= 1) { fj.active = false; fj.nextIn = 2.6 + Math.random() * 2.4; }
    } else {
      fj.nextIn -= dt;
      if (fj.nextIn <= 0) { fj.active = true; fj.t = 0; fj.x = 110 + Math.random() * 34; fj.y = 144 + Math.random() * 18; }
    }

    // 商船动画（Era 2 河港 & Era 3 帝国大港）
    const riverL = getSubLayout('river', Math.max(2, era), isOcean);
    const shipPts = (riverL && riverL.shipPath) || [[408, 128], [312, 184], [164, 224]];
    for (let i = 0; i < sceneSim.ships.length; i++) {
      const sh = sceneSim.ships[i];
      if (sh.boost > 0) sh.boost = Math.max(0, sh.boost - dt);
      if (sh.pause > 0) { sh.pause -= dt; }
      else {
        const spd = (0.068 + i * 0.015) * (sh.boost > 0 ? 1.85 : 1.0);
        sh.u += sh.dir * spd * dt;
        if (sh.u >= 0.96) { sh.u = 0.96; sh.dir = -1; sh.pause = 1.6; }
        else if (sh.u <= 0.04) { sh.u = 0.04; sh.dir = 1; sh.pause = 1.6; }
      }
      const pos = samplePolyline(shipPts, sh.u);
      sh.x = pos.x; sh.y = pos.y;
      sh.flipX = (pos.dx * sh.dir) < 0;
    }

    // 商车 / 深海护航队沿总览大道巡游
    for (let i = 0; i < sceneSim.convoys.length; i++) {
      const c = sceneSim.convoys[i];
      c.u += c.dir * c.speed * dt;
      if (c.u >= 0.95) { c.u = 0.95; c.dir = -1; }
      else if (c.u <= 0.08) { c.u = 0.08; c.dir = 1; }
    }

    // 生态生灵（飞鸟/鱼群/水母）
    for (let i = 0; i < sceneSim.wildlife.length; i++) {
      const w = sceneSim.wildlife[i];
      w.x += w.vx * dt;
      if (w.x > WORLD_W + 24) w.x = -22;
      if (w.x < -24) w.x = WORLD_W + 22;
    }

    // 村民位置步进
    updateOverviewVillagers(dt, t, state, viewData);
    if (activeZone !== 'overview') {
      updateSubVillagers(activeZone, dt, t, state, viewData);
    }
  }

  function getOverviewZoneAlert(zoneId, state, viewData) {
    if (state && state.raid && state.raid.zone === zoneId) return 'raid';
    if (zoneId === 'farm' && sceneSim.farmPest.active) return 'pest';
    return null;
  }

  // =========================================================================
  // 9. 总览地图渲染（Era 1 荒野→聚落 → Era 2 青铜城邦 → Era 3 铁器帝国 + 6 区入口）
  // =========================================================================
  function renderOverview(ctx, dt, t, state, viewData) {
    const profile = (viewData && viewData.profile) || {};
    const isOcean = !!profile.isAquatic;
    const era = getEra(state, viewData);
    const L = getOverviewLayout(era, profile);
    const sw = computeSeasonWeights(viewData);
    const b = (state && state.buildings) || {};
    const techs = (state && state.techs) || {};
    const showBadges = !(viewData && viewData.badgesVisible === false);

    // 总览农田/潮汐藻园作物层（位于建筑与小人之下，彻底告别空泥/空沙地块！）
    const activeOvPlots = Math.max(b.farm || 0, getFarmActivePlots(state));
    if (isZoneOpen('farm', state) && activeOvPlots >= 1) {
      drawOverviewFarmCrops(ctx, era, isOcean, activeOvPlots, t, viewData);
    }

    const drawables = [];
    let seq = 0;
    const pushD = (ySort, fn) => drawables.push({ ySort, seq: seq++, fn });

    // A. 中央主城区（火塘/喷泉 + 住房原地升级 + 核心设施 + 3 座永久奇观共存！）
    const zC = L.zones.center;
    if (era === 1 && techs.fire) {
      pushD(L.centerPos[1] - 1, () => drawCenterpiece(ctx, L.centerPos[0], L.centerPos[1], 1, t, true, isOcean, sw, state.buffs && state.buffs.prod > 0, false, false));
    } else if (era >= 2) {
      pushD(L.centerPos[1] - 1, () => drawCenterpiece(ctx, L.centerPos[0], L.centerPos[1], era, t, true, isOcean, sw, false, !!(state && state.unified), false));
    }

    const wPlan = resolveWonderDisplayPlan(state);
    if (wPlan.hero && zC.wonderPos) {
      pushD(zC.wonderPos[1], () => drawEraWonder(ctx, wPlan.hero.era, zC.wonderPos[0], zC.wonderPos[1], wPlan.hero.stage, t, isOcean, sw, { isOverview: true }));
    }
    if (wPlan.ancestralStone && zC.stoneWonderPos) {
      pushD(zC.stoneWonderPos[1], () => drawEraWonder(ctx, 1, zC.stoneWonderPos[0], zC.stoneWonderPos[1], 4, t, isOcean, sw, { isOverview: true, isAncestral: true, scale: 0.28 }));
    }
    if (wPlan.ancestralBronze && zC.bronzeWonderPos) {
      pushD(zC.bronzeWonderPos[1], () => drawEraWonder(ctx, 2, zC.bronzeWonderPos[0], zC.bronzeWonderPos[1], 4, t, isOcean, sw, { isOverview: true, isAncestral: true, scale: 0.28 }));
    }

    // 住房（housing + mansion 原地升级精灵，舒朗错落布局）
    const totalH = Math.min(zC.hutSlots.length, (b.housing || 0) + (b.mansion || 0));
    const mansionSlots = Math.min(totalH, Math.min(2, b.mansion || 0));
    const houseScale = era === 1 ? 0.48 : (era === 2 ? 0.38 : 0.42);
    for (let i = 0; i < totalH; i++) {
      const slot = zC.hutSlots[i];
      const bldId = i < mansionSlots ? 'mansion' : 'housing';
      pushD(slot[1], () => drawUnifiedHousing(ctx, slot[0], slot[1], bldId, state, profile, sw, t, houseScale));
    }

    if (era === 1) {
      if ((b.library || 0) > 0 && zC.libraryPos) pushD(zC.libraryPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('library', state, profile), zC.libraryPos[0], zC.libraryPos[1], 0.46, { isOcean }));
      if ((b.culture || 0) > 0 && zC.culturePos) pushD(zC.culturePos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('culture', state, profile), zC.culturePos[0], zC.culturePos[1], 0.46, { isOcean }));
      if ((b.workshop || 0) > 0 && zC.workshopPos) pushD(zC.workshopPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('workshop', state, profile), zC.workshopPos[0], zC.workshopPos[1], 0.46, { isOcean }));
      if ((b.smelter || 0) > 0 && zC.smelterPos) pushD(zC.smelterPos[1], () => drawUnifiedSmelter(ctx, zC.smelterPos[0], zC.smelterPos[1], state, profile, sw, t, 0.46));
      if ((b.market || 0) > 0 && zC.marketPos) pushD(zC.marketPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('market', state, profile), zC.marketPos[0], zC.marketPos[1], 0.46, { isOcean }));
      if ((b.shed || 0) > 0 && zC.shedPos) pushD(zC.shedPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('shed', state, profile), zC.shedPos[0], zC.shedPos[1], 0.44, { isOcean }));
    } else if (era === 2) {
      if ((b.library || 0) > 0 && zC.libraryPos) pushD(zC.libraryPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('library', state, profile), zC.libraryPos[0], zC.libraryPos[1], 0.39, { isOcean }));
      if ((b.sun_temple || 0) > 0 && zC.templePos) pushD(zC.templePos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('sun_temple', state, profile), zC.templePos[0], zC.templePos[1], 0.40, { isOcean }));
      if ((b.treasury_bank || 0) > 0 && zC.bankPos) pushD(zC.bankPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('treasury_bank', state, profile), zC.bankPos[0], zC.bankPos[1], 0.39, { isOcean }));
      if ((b.market || 0) > 0 && zC.marketPos) pushD(zC.marketPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('market', state, profile), zC.marketPos[0], zC.marketPos[1], 0.39, { isOcean }));
      if ((b.culture || 0) > 0 && zC.culturePos) pushD(zC.culturePos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('culture', state, profile), zC.culturePos[0], zC.culturePos[1], 0.38, { isOcean }));
    } else {
      if ((b.treasury_bank || 0) > 0 && zC.bankPos) pushD(zC.bankPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('treasury_bank', state, profile), zC.bankPos[0], zC.bankPos[1], 0.40, { isOcean }));
      if ((b.steam_boiler || 0) > 0 && zC.boilerPos) pushD(zC.boilerPos[1], () => drawSteamBoilerSprite(ctx, zC.boilerPos[0], zC.boilerPos[1], t, isOcean, sw, (viewData && viewData.activeBoilers) > 0, 0.40));
      if ((b.market || 0) > 0 && zC.marketPos) pushD(zC.marketPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('market', state, profile), zC.marketPos[0], zC.marketPos[1], 0.40, { isOcean }));
      if ((b.culture || 0) > 0 && zC.culturePos) pushD(zC.culturePos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('culture', state, profile), zC.culturePos[0], zC.culturePos[1], 0.40, { isOcean }));
    }

    // B. 工区（NW 围墙工庭）
    const zI = L.zones.industry;
    if (era === 1) {
      const lc = Math.min(3, b.lumber_camp || 0);
      for (let i = 0; i < lc; i++) {
        const s = zI.lumberSlots[i];
        pushD(s[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('lumber_camp', state, profile), s[0], s[1], 0.46, { isOcean }));
      }
      if ((b.weaver || 0) > 0 && zI.weaverPos) pushD(zI.weaverPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('weaver', state, profile), zI.weaverPos[0], zI.weaverPos[1], 0.44, { isOcean }));
    } else if (era === 2) {
      if ((b.smelter || 0) > 0) pushD(zI.smelterPos[1], () => drawUnifiedSmelter(ctx, zI.smelterPos[0], zI.smelterPos[1], state, profile, sw, t, 0.45));
      if ((b.workshop || 0) > 0) pushD(zI.workshopPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('workshop', state, profile), zI.workshopPos[0], zI.workshopPos[1], 0.42, { isOcean }));
      if ((b.weaver || 0) > 0) pushD(zI.weaverPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('weaver', state, profile), zI.weaverPos[0], zI.weaverPos[1], 0.40, { isOcean }));
      if ((b.smelter || 0) > 0) pushD(zI.ingotsPos[1], () => drawBuildingSprite(ctx, 'bld_b_prop_ingots', zI.ingotsPos[0], zI.ingotsPos[1], 0.44, { isOcean }));
    } else {
      if ((b.smelter || 0) > 0) pushD(zI.smelterPos[1], () => drawUnifiedSmelter(ctx, zI.smelterPos[0], zI.smelterPos[1], state, profile, sw, t, 0.48));
      if ((b.workshop || 0) > 0) pushD(zI.workshopPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('workshop', state, profile), zI.workshopPos[0], zI.workshopPos[1], 0.44, { isOcean }));
      if ((b.glass_foundry || 0) > 0) pushD(zI.glassPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('glass_foundry', state, profile), zI.glassPos[0], zI.glassPos[1], 0.44, { isOcean }));
      else if ((b.workshop || 0) > 0) pushD(zI.glassPos[1], () => drawBuildingSprite(ctx, 'bld_i_prop_gears', zI.glassPos[0], zI.glassPos[1], 0.44, { isOcean }));
      if ((b.steam_boiler || 0) > 0) pushD(zI.boilerPos[1], () => drawSteamBoilerSprite(ctx, zI.boilerPos[0], zI.boilerPos[1], t, isOcean, sw, (viewData && viewData.activeBoilers) > 0, 0.42));
      if ((b.smelter || 0) > 0) pushD(zI.steelPos[1], () => drawBuildingSprite(ctx, 'bld_i_prop_steel', zI.steelPos[0], zI.steelPos[1], 0.46, { isOcean }));
    }

    // C. 农田/水车庄园（SW）
    const zF = L.zones.farm;
    if (isZoneOpen('farm', state)) {
      if ((b.granary || 0) > 0 && zF.granaryPos) {
        pushD(zF.granaryPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('granary', state, profile), zF.granaryPos[0], zF.granaryPos[1], 0.46, { isOcean }));
      }
      if (era >= 3 && (b.watermill || 0) > 0 && zF.watermillPos) {
        pushD(zF.watermillPos[1], () => drawWatermillSprite(ctx, zF.watermillPos[0], zF.watermillPos[1], t, isOcean, sw, (viewData && viewData.millPowerSlots) || 0, 0.46));
      } else if ((b.pasture || 0) > 0 && zF.pasturePos) {
        pushD(zF.pasturePos[1], () => drawPastureSprite(ctx, zF.pasturePos[0], zF.pasturePos[1], t, isOcean, sw, 0.42));
      }
    }

    // D. 矿崖/深井矿区
    const zQ = L.zones.quarry;
    if (isZoneOpen('quarry', state)) {
      if ((b.metal_mine || 0) > 0 && zQ.minePos) {
        pushD(zQ.minePos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('metal_mine', state, profile), zQ.minePos[0], zQ.minePos[1], era >= 3 ? 0.40 : 0.48, { isOcean }));
      }
      if (era >= 3 && (b.coal_mine || 0) > 0 && zQ.coalMinePos) {
        pushD(zQ.coalMinePos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('coal_mine', state, profile), zQ.coalMinePos[0], zQ.coalMinePos[1], 0.40, { isOcean }));
      }
      if (era === 1) {
        const qp = Math.min(3, b.quarry_pit || 0);
        for (let i = 0; i < qp; i++) {
          const s = zQ.stoneSlots[i];
          pushD(s[1], () => drawBuildingSprite(ctx, 'bld_prop_stones', s[0], s[1], 0.48, { isOcean }));
        }
      } else if ((b.quarry_pit || 0) > 0 && zQ.quarryPos) {
        pushD(zQ.quarryPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('quarry_pit', state, profile), zQ.quarryPos[0], zQ.quarryPos[1], 0.38, { isOcean }));
      }
      if (zQ.oreGlints) {
        for (let i = 0; i < zQ.oreGlints.length; i++) {
          if (Math.sin(t * 4.2 + i * 1.9) > 0.45) {
            const g = zQ.oreGlints[i];
            px(ctx, g[0], g[1], era >= 3 ? (isOcean ? '#67e8f9' : '#fb923c') : (isOcean ? '#5eead4' : '#fde047'), 2, 2);
          }
        }
      }
    }

    // E. 河岸/河港/铁壁要塞（SE）
    const zR = L.zones.river;
    if (isZoneOpen('river', state)) {
      if ((b.fortress || 0) > 0 && zR.fortressPos) {
        pushD(zR.fortressPos[1], () => drawUnifiedFortress(ctx, zR.fortressPos[0], zR.fortressPos[1], state, profile, sw, t, 0.46));
      }
      if (era >= 2 && (b.harbor_wharf || 0) > 0 && zR.wharfPos) {
        pushD(zR.wharfPos[1], () => drawUnifiedWharf(ctx, zR.wharfPos[0], zR.wharfPos[1], state, profile, sw, t, 0.46));
      } else if ((b.hunting_camp || 0) > 0 && zR.campPos) {
        pushD(zR.campPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('hunting_camp', state, profile), zR.campPos[0], zR.campPos[1], 0.46, { isOcean }));
      }
      if (era >= 2 && ((b.harbor_wharf || 0) > 0 || (viewData && viewData.tradeCount > 0)) && zR.shipPath) {
        const spPos = samplePolyline(zR.shipPath, sceneSim.ships[0].u);
        const shipFlip = (spPos.dx * sceneSim.ships[0].dir) < 0;
        pushD(spPos.y + 4, () => drawEvolvingShip(ctx, spPos.x, spPos.y, era, t, isOcean, sw, shipFlip, 0.72));
      }
    }

    // F. 第 6 区：帝国学院 / 深海博物院（Era 3 NE 露台居中大气排布！）
    const zA = L.zones.academy;
    if (era >= 3 && zA && !zA.hidden && isZoneOpen('academy', state)) {
      if (((b.library || 0) > 0 || techs.imperial_academy) && zA.academyPos) {
        pushD(zA.academyPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('library', state, profile), zA.academyPos[0], zA.academyPos[1], isOcean ? 0.48 : 0.56, { isOcean }));
      }
      if ((b.observatory || 0) > 0 && zA.observatoryPos) {
        pushD(zA.observatoryPos[1], () => drawObservatorySprite(ctx, zA.observatoryPos[0], zA.observatoryPos[1], t, isOcean, sw, !!(viewData && viewData.powerActive && viewData.powerActive.academy), false, isOcean ? 0.46 : 0.52));
      }
      if ((b.printing_hall || 0) > 0 && zA.printingPos) {
        pushD(zA.printingPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('printing_hall', state, profile), zA.printingPos[0], zA.printingPos[1], isOcean ? 0.44 : 0.50, { isOcean }));
      } else if (!isOcean && zA.printingPos) {
        pushD(zA.printingPos[1], () => drawBuildingSprite(ctx, 'bld_i_prop_gears', zA.printingPos[0], zA.printingPos[1], 0.46, { isOcean: false }));
      }
      if (zA.gearsPos && ((b.observatory || 0) > 0 || (b.printing_hall || 0) > 0)) {
        pushD(zA.gearsPos[1], () => drawBuildingSprite(ctx, 'bld_i_prop_gears', zA.gearsPos[0], zA.gearsPos[1], 0.44, { isOcean }));
      }
    }

    // G. 活跃商车 / 深海洋流商队沿总览大道巡行
    if ((b.market || 0) > 0 || (viewData && viewData.tradeCount > 0)) {
      for (let i = 0; i < sceneSim.convoys.length; i++) {
        const c = sceneSim.convoys[i];
        const rPts = L.roads[c.route] || L.roads.industry;
        if (!rPts) continue;
        const p = samplePolyline(rPts, c.u);
        const flip = (p.dx * c.dir) < 0;
        pushD(p.y, () => drawConvoySprite(ctx, p.x, p.y, t, isOcean, sw, flip, 0.68));
      }
    }

    // H. 23 物种总览小人
    for (let i = 0; i < overviewVillagers.length; i++) {
      const v = overviewVillagers[i];
      pushD(v.y, () => drawSpeciesVillager(ctx, v, 15, t, viewData && viewData.species, profile, {
        isMoving: true, era, winterFactor: sw.winter, morale: viewData && viewData.morale
      }));
    }

    drawables.sort((a, b2) => (a.ySort - b2.ySort) || (a.seq - b2.seq));
    for (let i = 0; i < drawables.length; i++) drawables[i].fn();

    // 生态生灵（飞鸟 / 游鱼 / 荧光水母）
    drawAmbientWildlife(ctx, t, isOcean, sw, 'overview');

    // 区域名牌徽章与警戒提示（严格钳位至 [x: 42..374, y: 18..216]，杜绝切边！）
    if (showBadges) {
      const zOrder = ['center', 'industry', 'farm', 'quarry', 'river', 'academy'];
      for (let i = 0; i < zOrder.length; i++) {
        const zid = zOrder[i];
        const lz = L.zones[zid];
        if (!lz || lz.hidden) continue;
        const unlocked = isZoneOpen(zid, state);
        const isHov = hoveredTarget && (hoveredTarget.kind === 'zone' || hoveredTarget.kind === 'locked_zone') && hoveredTarget.id === zid;
        const name = DATA ? DATA.getZoneDisplayName(zid, state, profile) : zid;
        const alert = getOverviewZoneAlert(zid, state, viewData);
        const bx = Math.max(42, Math.min(374, lz.badge ? lz.badge[0] : lz.x));
        const by = Math.max(18, Math.min(216, lz.badge ? lz.badge[1] : (lz.y + 24)));

        if (isHov) {
          ctx.save();
          ctx.strokeStyle = unlocked ? (isOcean ? '#67e8f9' : '#facc15') : '#cbd5e1';
          ctx.lineWidth = 1;
          ctx.setLineDash([3, 2]);
          ctx.beginPath();
          ctx.arc(lz.x, lz.y, lz.r || 32, 0, Math.PI * 2);
          ctx.stroke();
          ctx.restore();
        }
        drawPixelPill(ctx, bx, by, unlocked ? (alert === 'raid' ? `⚔ ${name}` : name) : `🔒 ${name}`, {
          clampSafe: true,
          bg: alert === 'raid' ? '#ffe4e6' : (isHov ? (isOcean ? '#e0f2fe' : '#fef3c7') : (unlocked ? (isOcean ? '#ecfeff' : '#fffbeb') : '#e7e5e4')),
          border: alert === 'raid' ? '#e11d48' : (unlocked ? (isOcean ? '#0284c7' : '#b45309') : '#78716c'),
          fg: alert === 'raid' ? '#9f1239' : (unlocked ? (isOcean ? '#0c4a6e' : '#451a03') : '#44403c')
        });
      }
    }
  }

  // =========================================================================
  // 10. 六大子场景精细 2.5D Y 排序渲染（center / industry / farm / quarry / river / academy）
  // =========================================================================
  function pushSubVillagers(drawables, seqRef, ctx, zoneId, t, viewData, sw, tendrilTarget, era) {
    const arr = subVillagers[zoneId] || [];
    const profile = (viewData && viewData.profile) || {};
    for (let i = 0; i < arr.length; i++) {
      const v = arr[i];
      const isHov = hoveredTarget && hoveredTarget.kind === 'villager' && hoveredTarget.villagerId === v.id;
      drawables.push({
        ySort: v.y,
        seq: seqRef.n++,
        fn: () => drawSpeciesVillager(ctx, v, 24, t, viewData && viewData.species, profile, {
          isMoving: v.state === 'move',
          showTool: v.state === 'work',
          isHovered: isHov,
          era: era || 1,
          winterFactor: sw.winter,
          morale: viewData && viewData.morale,
          tendrilTarget
        })
      });
    }
  }

  function drawSubRaiders(ctx, zoneId, t, state, isOcean, rx, ry) {
    if (!state || !state.raid || state.raid.zone !== zoneId) return;
    const isHov = hoveredTarget && hoveredTarget.kind === 'raid';
    const key = isOcean ? 'spr_raider_ocean' : 'spr_raider_land';
    for (let i = 0; i < 3; i++) {
      const ox = (i - 1) * 18 + Math.round(Math.sin(t * 4.2 + i * 2.1) * 3);
      const oy = (i % 2) * 8 + Math.round(Math.cos(t * 5.0 + i * 1.4) * 2);
      drawActorSprite(ctx, key, rx + ox, ry + oy, 26, 26, { isOcean, flipX: ox > 0, shadow: true, isHovered: isHov });
    }
    drawPixelPill(ctx, rx, ry - 20, '⚔ 点击击退!', { clampSafe: true, bg: '#ffe4e6', border: '#e11d48', fg: '#9f1239' });
  }

  function renderSubScene(ctx, zoneId, dt, t, state, viewData) {
    const profile = (viewData && viewData.profile) || {};
    const isOcean = !!profile.isAquatic;
    const era = getEra(state, viewData);
    const L = getSubLayout(zoneId, era, isOcean);
    const sw = computeSeasonWeights(viewData);
    const b = (state && state.buildings) || {};
    const techs = (state && state.techs) || {};
    const drawables = [];
    const seqRef = { n: 0 };
    const pushD = (ySort, fn) => drawables.push({ ySort, seq: seqRef.n++, fn });
    const isHovAction = (actId) => !!(hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === actId);

    // ==================== 1. CENTER (石器火塘 → 青铜王庭 → 铁器帝都) ====================
    if (zoneId === 'center') {
      // E1 Ocean center 东北圆台柔和海床礁缘融合（置于所有建筑与角色之下！）
      if (era === 1 && isOcean) {
        drawOceanTerraceRimBlend(ctx, 336, 54, 44, 24, t);
      }

      const wPlan = resolveWonderDisplayPlan(state);
      const hasFire = era >= 2 || !!techs.fire;
      pushD(L.centerPos[1] - 2, () => drawCenterpiece(ctx, L.centerPos[0], L.centerPos[1], era, t, hasFire, isOcean, sw, state.buffs && state.buffs.prod > 0, !!(state && state.unified), true));

      // 主奇观（北台）+ 先祖石器/青铜永久奇观共存！
      if (wPlan.hero) {
        pushD(L.wonderPos[1], () => drawEraWonder(ctx, wPlan.hero.era, L.wonderPos[0], L.wonderPos[1], wPlan.hero.stage, t, isOcean, sw, { isHovered: isHovAction('inspect_wonder') }));
      }
      if (wPlan.ancestralStone && L.stoneWonderPos) {
        pushD(L.stoneWonderPos[1], () => drawEraWonder(ctx, 1, L.stoneWonderPos[0], L.stoneWonderPos[1], 4, t, isOcean, sw, { isAncestral: true, scale: era >= 3 ? 0.50 : 0.55, isHovered: isHovAction('inspect_wonder') }));
      }
      if (wPlan.ancestralBronze && L.bronzeWonderPos) {
        pushD(L.bronzeWonderPos[1], () => drawEraWonder(ctx, 2, L.bronzeWonderPos[0], L.bronzeWonderPos[1], 4, t, isOcean, sw, { isAncestral: true, scale: 0.54, isHovered: isHovAction('inspect_wonder') }));
      }

      // 住房原地升级（housing + mansion）
      const maxH = L.hutSlots.length;
      const totalH = Math.min(maxH, (b.housing || 0) + (b.mansion || 0));
      const mSlots = Math.min(totalH, Math.min(2, b.mansion || 0));
      for (let i = 0; i < totalH; i++) {
        const sl = L.hutSlots[i];
        const bId = i < mSlots ? 'mansion' : 'housing';
        pushD(sl[1], () => drawUnifiedHousing(ctx, sl[0], sl[1], bId, state, profile, sw, t, era === 1 ? 0.84 : 0.72));
      }

      if (era === 1) {
        if ((b.workshop || 0) > 0 || (b.weaver || 0) > 0) {
          pushD(L.anvilPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('workshop', state, profile), L.anvilPos[0], L.anvilPos[1], 0.84, { isOcean, isHovered: isHovAction('craft_bench') }));
        }
        if ((b.market || 0) > 0) {
          pushD(L.marketPos[1], () => {
            const box = drawBuildingSprite(ctx, getUpgradedSpriteKey('market', state, profile), L.marketPos[0], L.marketPos[1], 0.84, { isOcean, isHovered: isHovAction('visit_market') });
            if (box) drawConvoySprite(ctx, box.footX - 30 + Math.sin(t * 0.4) * 14, box.footY + 4, t, isOcean, sw, Math.cos(t * 0.4) < 0, 0.76);
          });
        }
        if (techs.sundial || (b.library || 0) > 0) {
          const lx = L.libraryPos[0] - ((b.culture || 0) > 0 ? 12 : 0);
          const ly = L.libraryPos[1] + (isOcean ? 3 : 0);
          pushD(ly, () => drawBuildingSprite(ctx, getUpgradedSpriteKey('library', state, profile), lx, ly, 0.82, { isOcean, isHovered: isHovAction('observe_stars') }));
        }
        if ((b.culture || 0) > 0) {
          const cx = L.libraryPos[0] + (isOcean ? 15 : 18);
          const cy = L.libraryPos[1] + (isOcean ? 4 : 2);
          pushD(cy, () => drawBuildingSprite(ctx, getUpgradedSpriteKey('culture', state, profile), cx, cy, 0.84, { isOcean, isHovered: isHovAction('hold_festival') }));
        }
        if ((b.smelter || 0) > 0) {
          pushD(L.smelterPos[1], () => drawUnifiedSmelter(ctx, L.smelterPos[0], L.smelterPos[1], state, profile, sw, t, 0.84, isHovAction('stoke_smelter')));
        }
        if ((b.shed || 0) > 0) {
          pushD(L.shedPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('shed', state, profile), L.shedPos[0], L.shedPos[1], 0.80, { isOcean }));
        }
      } else if (era === 2) {
        if ((b.treasury_bank || 0) > 0) {
          pushD(L.bankPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('treasury_bank', state, profile), L.bankPos[0], L.bankPos[1], 0.86, { isOcean, isHovered: isHovAction('collect_tax') }));
        } else if ((b.shed || 0) > 0) {
          pushD(L.bankPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('shed', state, profile), L.bankPos[0], L.bankPos[1], 0.80, { isOcean }));
        }
        if ((b.market || 0) > 0) {
          pushD(L.marketPos[1], () => {
            const box = drawBuildingSprite(ctx, getUpgradedSpriteKey('market', state, profile), L.marketPos[0], L.marketPos[1], 0.86, { isOcean, isHovered: isHovAction('visit_market') });
            if (box) drawFlutteringBanner(ctx, box.x + Math.round(box.w * 0.78), box.y + Math.round(box.h * 0.26), t, isOcean, 0.88, 0.7);
          });
        }
        if ((b.sun_temple || 0) > 0) {
          pushD(L.templePos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('sun_temple', state, profile), L.templePos[0], L.templePos[1], 0.86, { isOcean, isHovered: isHovAction('hold_festival') }));
          if ((b.library || 0) > 0 && L.libraryAltPos) {
            pushD(L.libraryAltPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('library', state, profile), L.libraryAltPos[0], L.libraryAltPos[1], 0.76, { isOcean, isHovered: isHovAction('debate_academy') }));
          }
        } else if ((b.library || 0) > 0) {
          pushD(L.templePos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('library', state, profile), L.templePos[0], L.templePos[1], 0.86, { isOcean, isHovered: isHovAction('debate_academy') }));
        }
        if ((b.culture || 0) > 0) {
          pushD(L.culturePos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('culture', state, profile), L.culturePos[0], L.culturePos[1], 0.84, { isOcean, isHovered: isHovAction('hold_festival') }));
        }
      } else {
        // Era 3 帝国王都
        if ((b.treasury_bank || 0) > 0) {
          pushD(L.bankPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('treasury_bank', state, profile), L.bankPos[0], L.bankPos[1], 0.84, { isOcean, isHovered: isHovAction('collect_tax') }));
        }
        if ((b.steam_boiler || 0) > 0) {
          pushD(L.westPadPos[1], () => drawSteamBoilerSprite(ctx, L.westPadPos[0], L.westPadPos[1], t, isOcean, sw, (viewData && viewData.activeBoilers) > 0, 0.84, isHovAction('stoke_smelter')));
        } else if ((b.market || 0) > 0) {
          pushD(L.westPadPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('market', state, profile), L.westPadPos[0], L.westPadPos[1], 0.84, { isOcean, isHovered: isHovAction('visit_market') }));
        }
        if ((b.market || 0) > 0 && (b.steam_boiler || 0) > 0) {
          pushD(L.eastPadPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('market', state, profile), L.eastPadPos[0], L.eastPadPos[1], 0.84, { isOcean, isHovered: isHovAction('visit_market') }));
        } else if ((b.printing_hall || 0) > 0) {
          pushD(L.eastPadPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('printing_hall', state, profile), L.eastPadPos[0], L.eastPadPos[1], 0.84, { isOcean, isHovered: isHovAction('press_books') }));
        } else if ((b.market || 0) > 0) {
          pushD(L.eastPadPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('market', state, profile), L.eastPadPos[0], L.eastPadPos[1], 0.84, { isOcean, isHovered: isHovAction('visit_market') }));
        }
        if ((b.culture || 0) > 0) {
          pushD(L.culturePos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('culture', state, profile), L.culturePos[0], L.culturePos[1], 0.82, { isOcean, isHovered: isHovAction('hold_festival') }));
        }
      }
    }

    // ==================== 2. FARM (6 地块 + UL 粮仓升级 + 右水渠/水车磨坊 + 东岸开阔牧场) ====================
    else if (zoneId === 'farm') {
      const activeN = getFarmActivePlots(state);
      const hasMill = (b.watermill || 0) > 0;
      const powerSlots = (viewData && viewData.millPowerSlots) || 0;
      const flowBoost = (b.irrigation || 0) > 0 || powerSlots > 0 || (state.buffs && (state.buffs.harvest > 0 || state.buffs.mill > 0));
      drawFarmCanalEffects(ctx, L, t, flowBoost, isOcean);

      for (let i = 0; i < L.cropPlots.length; i++) {
        drawFarmCropPlot(ctx, L.cropPlots[i], sceneSim.farmPlots[i], i < activeN, t, viewData);
      }
      if (sceneSim.farmPest.active && sceneSim.farmPest.plotIdx < activeN) {
        const pp = L.cropPlots[sceneSim.farmPest.plotIdx];
        const pxX = pp.cx + Math.round(Math.sin(t * 5.2) * 8);
        const pxY = pp.cy + Math.round(Math.cos(t * 4.2) * 5);
        const pillY = pxY < 74 ? (pxY + 18) : (pxY - 16);
        pushD(pxY + 12, () => {
          drawActorSprite(ctx, isOcean ? 'spr_pest_urchin' : 'spr_pest_locust', pxX, pxY, 22, 18, { isOcean, shadow: true, isHovered: hoveredTarget && hoveredTarget.kind === 'pest' });
          drawPixelPill(ctx, pxX, pillY, isOcean ? '点击除海胆!' : '点击除害!', { clampSafe: true, bg: '#fef3c7', border: '#d97706', fg: '#78350f' });
        });
      }
      if ((b.granary || 0) > 0 || (b.shed || 0) > 0) {
        const gKey = (b.granary || 0) > 0 ? getUpgradedSpriteKey('granary', state, profile) : getUpgradedSpriteKey('shed', state, profile);
        pushD(L.storagePad.footY, () => {
          const box = drawBuildingSprite(ctx, gKey, L.storagePad.x, L.storagePad.footY, 0.88, { isOcean, isHovered: isHovAction('check_granary') });
          if (box && sceneSim.granaryFlash > 0) drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.45), 24, isOcean ? 'rgba(103,232,249,0.74)' : 'rgba(254,240,138,0.74)', 0.64);
        });
      }
      if (era >= 3 && hasMill) {
        pushD(L.sluicePad.footY, () => drawWatermillSprite(ctx, L.sluicePad.x, L.sluicePad.footY, t, isOcean, sw, powerSlots, 0.90, isHovAction('toggle_mill_wheel')));
      }
      if ((b.pasture || 0) > 0) {
        pushD(L.pasturePos[1], () => drawPastureSprite(ctx, L.pasturePos[0], L.pasturePos[1], t, isOcean, sw, 0.78, isHovAction('harvest_crop')));
      }
    }

    // ==================== 3. INDUSTRY (石器林地 → 青铜九格铸坊 → 铁器五大精钢基座) ====================
    else if (zoneId === 'industry') {
      if (era === 1) {
        const lc = Math.min(4, b.lumber_camp || 0);
        for (let i = 0; i < lc; i++) {
          const sl = L.lumberSlots[i];
          pushD(sl[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('lumber_camp', state, profile), sl[0], sl[1], 0.80, { isOcean, isHovered: i === 0 && isHovAction('gather_industry') }));
        }
        if ((b.workshop || 0) > 0) pushD(L.workshopPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('workshop', state, profile), L.workshopPos[0], L.workshopPos[1], 0.86, { isOcean, isHovered: isHovAction('craft_bench') }));
        if ((b.weaver || 0) > 0) pushD(L.weaverPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('weaver', state, profile), L.weaverPos[0], L.weaverPos[1], 0.82, { isOcean, isHovered: isHovAction('craft_bench') }));
        if ((b.smelter || 0) > 0) pushD(L.smelterPos[1], () => drawUnifiedSmelter(ctx, L.smelterPos[0], L.smelterPos[1], state, profile, sw, t, 0.86, isHovAction('stoke_smelter')));
      } else if (era === 2) {
        // 完整填充 NW / NE / 中央铸砧 / SE 工场庭院，告别空洞角落！
        if (!isOcean) {
          if (L.lumberPos && ((b.lumber_camp || 0) > 0 || (b.workshop || 0) > 0)) {
            const lk = (b.lumber_camp || 0) > 0 ? getUpgradedSpriteKey('lumber_camp', state, profile) : 'bld_workshop';
            pushD(L.lumberPos[1], () => drawBuildingSprite(ctx, lk, L.lumberPos[0], L.lumberPos[1], 0.82, { isOcean: false, isHovered: isHovAction('gather_industry') }));
          }
          if (L.cratePos && ((b.workshop || 0) > 0 || (b.smelter || 0) > 0)) {
            pushD(L.cratePos[1], () => drawBuildingSprite(ctx, 'bld_b_prop_crates', L.cratePos[0], L.cratePos[1], 0.86, { isOcean: false, isHovered: isHovAction('gather_industry') }));
          }
          if (L.anvilPos) {
            pushD(L.anvilPos[1], () => drawMasterAnvilProp(ctx, L.anvilPos[0], L.anvilPos[1], t, false, 2));
          }
          if (L.ingotSlots && L.ingotSlots[1] && ((b.workshop || 0) > 0 || (b.quarry_pit || 0) > 0)) {
            pushD(L.ingotSlots[1][1], () => drawBuildingSprite(ctx, 'bld_prop_stones', L.ingotSlots[1][0], L.ingotSlots[1][1], 0.84, { isOcean: false }));
          }
        } else if (L.ingotSlots && L.ingotSlots[1] && (b.smelter || 0) > 0) {
          pushD(L.ingotSlots[1][1], () => drawBuildingSprite(ctx, 'bld_b_prop_crates', L.ingotSlots[1][0], L.ingotSlots[1][1], 0.82, { isOcean: true }));
        }
        if ((b.smelter || 0) > 0) pushD(L.smelterPos[1], () => drawUnifiedSmelter(ctx, L.smelterPos[0], L.smelterPos[1], state, profile, sw, t, 0.88, isHovAction('stoke_smelter')));
        if ((b.smelter || 0) >= 2 || techs.high_heat_trial) pushD(L.furnacePos[1], () => drawUnifiedSmelter(ctx, L.furnacePos[0], L.furnacePos[1], state, profile, sw, t, 0.86, isHovAction('stoke_smelter'), true));
        else if ((b.lumber_camp || 0) > 0) pushD(L.furnacePos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('lumber_camp', state, profile), L.furnacePos[0], L.furnacePos[1], 0.82, { isOcean, isHovered: isHovAction('gather_industry') }));
        if ((b.workshop || 0) > 0) pushD(L.workshopPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('workshop', state, profile), L.workshopPos[0], L.workshopPos[1], 0.86, { isOcean, isHovered: isHovAction('pour_masonry') }));
        if ((b.weaver || 0) > 0) pushD(L.weaverPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('weaver', state, profile), L.weaverPos[0], L.weaverPos[1], 0.86, { isOcean, isHovered: isHovAction('craft_bench') }));
        if ((b.smelter || 0) > 0 && L.ingotSlots) {
          pushD(L.ingotSlots[0][1], () => drawBuildingSprite(ctx, 'bld_b_prop_ingots', L.ingotSlots[0][0], L.ingotSlots[0][1], 0.82, { isOcean, isHovered: isHovAction('gather_industry') }));
        }
      } else {
        // Era 3 钢铁工区：先铺设深海底层静音水电导管（严格位于所有建筑与章鱼之下！）
        if (isOcean) drawOceanIndustryConduits(ctx, t);

        for (const vein of [L.ironVein, L.coalVein]) {
          for (let i = 0; i < vein.glints.length; i++) {
            if (Math.sin(t * 4.5 + i * 1.7) > 0.35) {
              px(ctx, vein.glints[i][0], vein.glints[i][1], vein === L.ironVein ? (isOcean ? '#67e8f9' : '#fb923c') : '#94a3b8', 2, 2);
            }
          }
        }
        if ((b.metal_mine || 0) > 0) pushD(L.ironMinePos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('metal_mine', state, profile), L.ironMinePos[0], L.ironMinePos[1], 0.82, { isOcean, isHovered: isHovAction('mine_cliff') }));
        if ((b.coal_mine || 0) > 0) pushD(L.coalMinePos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('coal_mine', state, profile), L.coalMinePos[0], L.coalMinePos[1], 0.82, { isOcean, isHovered: isHovAction('mine_cliff') }));
        if ((b.workshop || 0) > 0) pushD(L.workshopPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('workshop', state, profile), L.workshopPos[0], L.workshopPos[1], 0.88, { isOcean, isHovered: isHovAction('pour_masonry') }));
        if ((b.smelter || 0) > 0) pushD(L.smelterPos[1], () => drawUnifiedSmelter(ctx, L.smelterPos[0], L.smelterPos[1], state, profile, sw, t, 0.92, isHovAction('stoke_smelter')));

        // 3 号右上基座：已建玻璃工坊显示玻璃工坊；未建时稳妥放置精钢堆料与锻砧，彻底消除空台且绝不占用过道！
        if ((b.glass_foundry || 0) > 0) {
          pushD(L.glassPos[1], () => {
            const box = drawBuildingSprite(ctx, getUpgradedSpriteKey('glass_foundry', state, profile), L.glassPos[0], L.glassPos[1], 0.88, { isOcean, isHovered: isHovAction('craft_bench') });
            if (box) {
              const gx = box.x + Math.round(box.w * (isOcean ? 0.52 : 0.76)), gy = box.y + Math.round(box.h * 0.58);
              drawBayerPixelLight(ctx, gx, gy, 13, 'rgba(56, 189, 248, 0.64)', 0.48);
            }
          });
        } else if ((b.smelter || 0) > 0 || (b.workshop || 0) > 0) {
          pushD(L.glassPos[1], () => {
            drawBuildingSprite(ctx, 'bld_i_prop_steel', L.glassPos[0] - (isOcean ? 0 : 8), L.glassPos[1], 0.84, { isOcean, isHovered: isHovAction('gather_industry') });
            if (!isOcean) drawMasterAnvilProp(ctx, L.glassPos[0] + 15, L.glassPos[1] - 2, t, false, 3);
          });
        }

        if ((b.steam_boiler || 0) > 0) {
          pushD(L.boilerPos[1], () => drawSteamBoilerSprite(ctx, L.boilerPos[0], L.boilerPos[1], t, isOcean, sw, (viewData && viewData.activeBoilers) > 0, 0.86, isHovAction('stoke_smelter')));
        } else if ((b.smelter || 0) > 0) {
          pushD(L.boilerPos[1], () => drawBuildingSprite(ctx, 'bld_i_prop_steel', L.boilerPos[0], L.boilerPos[1], 0.84, { isOcean, isHovered: isHovAction('gather_industry') }));
        }
        if ((b.workshop || 0) > 0 || (b.lumber_camp || 0) > 0) {
          pushD(L.gearsPropPos[1], () => drawBuildingSprite(ctx, 'bld_i_prop_gears', L.gearsPropPos[0], L.gearsPropPos[1], 0.84, { isOcean, isHovered: isHovAction('gather_industry') }));
        }
      }
    }

    // ==================== 4. QUARRY (石器采石崖 → 青铜铜锡矿堡 → 铁器深井矿带) ====================
    else if (zoneId === 'quarry') {
      if (era === 1) {
        for (let i = 0; i < L.copperVein.oreGlints.length; i++) {
          if (Math.sin(t * 4.4 + i * 1.6) > 0.35) px(ctx, L.copperVein.oreGlints[i][0], L.copperVein.oreGlints[i][1], isOcean ? '#5eead4' : '#34d399', 2, 2);
        }
        if ((b.metal_mine || 0) > 0) pushD(L.mineShaft.y + 8, () => drawBuildingSprite(ctx, getUpgradedSpriteKey('metal_mine', state, profile), L.mineShaft.x, L.mineShaft.y + 8, 0.88, { isOcean, isHovered: isHovAction('mine_cliff') }));
        const qp = Math.min(4, b.quarry_pit || 0);
        for (let i = 0; i < qp; i++) {
          const sl = L.stoneSlots[i];
          pushD(sl[1], () => drawBuildingSprite(ctx, 'bld_prop_stones', sl[0], sl[1], 0.82, { isOcean, isHovered: i === 0 && isHovAction('mine_cliff') }));
        }
      } else {
        for (const v of [L.vein1, L.vein2]) {
          for (let i = 0; i < v.glints.length; i++) {
            if (Math.sin(t * 4.6 + i * 1.8) > 0.35) {
              const col = era >= 3 ? (v === L.vein1 ? (isOcean ? '#67e8f9' : '#fb923c') : '#94a3b8') : (v === L.vein1 ? '#34d399' : '#bae6fd');
              px(ctx, v.glints[i][0], v.glints[i][1], col, 2, 2);
            }
          }
        }
        if ((b.metal_mine || 0) > 0) pushD(L.minePos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('metal_mine', state, profile), L.minePos[0], L.minePos[1], 0.88, { isOcean, isHovered: isHovAction('mine_cliff') }));
        if (era >= 3 && (b.coal_mine || 0) > 0) {
          pushD(L.leftPadPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('coal_mine', state, profile), L.leftPadPos[0], L.leftPadPos[1], 0.88, { isOcean, isHovered: isHovAction('mine_cliff') }));
          if ((b.fortress || 0) > 0) pushD(L.wallPos[1], () => drawUnifiedFortress(ctx, L.wallPos[0], L.wallPos[1], state, profile, sw, t, 0.84, isHovAction('drill_fortress')));
        } else {
          if ((b.fortress || 0) > 0) {
            pushD(L.leftPadPos[1], () => drawUnifiedFortress(ctx, L.leftPadPos[0], L.leftPadPos[1], state, profile, sw, t, 0.86, isHovAction('drill_fortress')));
            if (!isOcean && (b.fortress || 0) >= 2) {
              pushD(L.wallPos[1], () => drawBuildingSprite(ctx, 'bld_b_wall', L.wallPos[0], L.wallPos[1], 0.80, { isOcean: false }));
            }
          }
        }
        if ((b.quarry_pit || 0) > 0) {
          pushD(L.midStonePos[1], () => drawBuildingSprite(ctx, era >= 3 ? 'bld_i_prop_steel' : 'bld_prop_stones', L.midStonePos[0], L.midStonePos[1], 0.82, { isOcean }));
        }
      }
    }

    // ==================== 5. RIVER (石器河岸 → 青铜河港商栈 → 铁器铁壁要塞与大港) ====================
    else if (zoneId === 'river') {
      if (era === 1) {
        if ((b.fortress || 0) > 0) pushD(L.fortressPos[1], () => drawUnifiedFortress(ctx, L.fortressPos[0], L.fortressPos[1], state, profile, sw, t, 0.88, isHovAction('drill_fortress')));
        if ((b.hunting_camp || 0) > 0) pushD(L.huntingCampPos[1], () => drawBuildingSprite(ctx, getUpgradedSpriteKey('hunting_camp', state, profile), L.huntingCampPos[0], L.huntingCampPos[1], 0.82, { isOcean, isHovered: isHovAction('patrol_river') }));
        if ((b.pasture || 0) > 0) pushD(L.pasturePos[1], () => drawPastureSprite(ctx, L.pasturePos[0], L.pasturePos[1], t, isOcean, sw, 0.84, isHovAction('patrol_river')));
        if (sceneSim.riverPrey.active) {
          const rp = sceneSim.riverPrey;
          pushD(rp.y, () => drawActorSprite(ctx, isOcean ? 'spr_sea_prey' : 'spr_deer_prey', rp.x, rp.y, 24, 20, { isOcean, flipX: rp.flipX, shadow: true, swim: isOcean, t }));
        }
        if (sceneSim.riverFishJump.active) {
          const fj = sceneSim.riverFishJump;
          const jy = fj.y - Math.sin(fj.t * Math.PI) * 14;
          drawActorSprite(ctx, 'spr_reef_fish', fj.x, jy, 14, 10, { isOcean: true, track: isOcean });
        }
      } else if (era === 2) {
        if ((b.harbor_wharf || 0) > 0) pushD(L.wharfPos[1], () => drawUnifiedWharf(ctx, L.wharfPos[0], L.wharfPos[1], state, profile, sw, t, 0.88, isHovAction('dispatch_ship')));
        if ((b.fortress || 0) > 0) pushD(L.fortressPos[1], () => drawUnifiedFortress(ctx, L.fortressPos[0], L.fortressPos[1], state, profile, sw, t, 0.80, isHovAction('drill_fortress')));
        // 充实左右码头货场（商栈仓房 + 货箱 + 铜锭堆）
        if ((b.harbor_wharf || 0) > 0 && L.warehousePos) {
          pushD(L.warehousePos[1], () => drawBuildingSprite(ctx, isOcean ? 'bld_b_ocean_market' : 'bld_b_market', L.warehousePos[0], L.warehousePos[1], 0.76, { isOcean, isHovered: isHovAction('patrol_river') }));
        }
        if (techs.diplomatic_envoys || (b.harbor_wharf || 0) > 0) {
          pushD(L.spyPos[1], () => {
            const box = drawBuildingSprite(ctx, isOcean ? 'bld_b_ocean_house' : 'bld_b_house', L.spyPos[0], L.spyPos[1], 0.74, { isOcean, isHovered: isHovAction('meet_spy') });
            if (box) drawBayerPixelLight(ctx, box.x + Math.round(box.w * 0.72), box.y + Math.round(box.h * 0.42), 14, 'rgba(45, 212, 191, 0.64)', 0.50);
          });
        }
        if ((b.harbor_wharf || 0) > 0 && L.crateSlots) {
          pushD(L.crateSlots[0][1], () => drawBuildingSprite(ctx, 'bld_b_prop_crates', L.crateSlots[0][0], L.crateSlots[0][1], 0.82, { isOcean, isHovered: isHovAction('patrol_river') }));
          if (L.crateSlots[1]) pushD(L.crateSlots[1][1], () => drawBuildingSprite(ctx, 'bld_b_prop_ingots', L.crateSlots[1][0], L.crateSlots[1][1], 0.76, { isOcean }));
          if (!isOcean && L.crateSlots[2]) pushD(L.crateSlots[2][1], () => drawBuildingSprite(ctx, 'bld_b_prop_crates', L.crateSlots[2][0], L.crateSlots[2][1], 0.72, { isOcean: false }));
        }
        // 青铜动态商船（spr_bronze_galley / spr_bronze_sub_pod）
        for (let i = 0; i < ((b.harbor_wharf || 0) >= 2 ? 2 : 1); i++) {
          const sh = sceneSim.ships[i];
          const p = samplePolyline(L.shipPath, sh.u);
          pushD(p.y + 8, () => drawEvolvingShip(ctx, p.x, p.y, 2, t, isOcean, sw, (p.dx * sh.dir) < 0, 1.0, isHovAction('dispatch_ship')));
        }
      } else {
        // Era 3 铁壁要塞与帝国大港
        if ((b.fortress || 0) > 0) pushD(L.fortressPos[1], () => drawUnifiedFortress(ctx, L.fortressPos[0], L.fortressPos[1], state, profile, sw, t, 0.90, isHovAction('drill_fortress')));
        if ((b.harbor_wharf || 0) > 0) pushD(L.wharfPos[1], () => drawUnifiedWharf(ctx, L.wharfPos[0], L.wharfPos[1], state, profile, sw, t, 0.90, isHovAction('dispatch_ship')));
        if (!isOcean && L.depotPos && ((b.harbor_wharf || 0) > 0 || (b.hunting_camp || 0) > 0)) {
          pushD(L.depotPos[1], () => drawBuildingSprite(ctx, 'bld_i_house', L.depotPos[0], L.depotPos[1], 0.78, { isOcean: false, isHovered: isHovAction('patrol_river') }));
        }
        if ((b.hunting_camp || 0) > 0 || (b.harbor_wharf || 0) > 0) {
          pushD(L.campPos[1], () => drawBuildingSprite(ctx, 'bld_i_prop_steel', L.campPos[0], L.campPos[1], 0.84, { isOcean, isHovered: isHovAction('patrol_river') }));
        }
        if (!isOcean && L.cratePos && (b.harbor_wharf || 0) > 0) {
          pushD(L.cratePos[1], () => drawBuildingSprite(ctx, 'bld_b_prop_crates', L.cratePos[0], L.cratePos[1], 0.78, { isOcean: false }));
        }
        pushD(L.provincePos[1], () => drawProvinceMilestone(ctx, L.provincePos[0], L.provincePos[1], t, isOcean, sw, state, viewData, isHovAction('meet_spy')));
        // 铁器卡拉克巨舰 / 深海重钢潜水货艇
        for (let i = 0; i < ((b.harbor_wharf || 0) >= 2 ? 2 : 1); i++) {
          const sh = sceneSim.ships[i];
          const p = samplePolyline(L.shipPath, sh.u);
          pushD(p.y + 8, () => drawEvolvingShip(ctx, p.x, p.y, 3, t, isOcean, sw, (p.dx * sh.dir) < 0, 1.0, isHovAction('dispatch_ship')));
        }
      }
    }

    // ==================== 6. ACADEMY (铁器第 6 区：帝国学院 / 深海博物院) ====================
    else if (zoneId === 'academy') {
      const acadPow = !!(viewData && viewData.powerActive && viewData.powerActive.academy);
      const resBoost = !!(state && state.buffs && state.buffs.research > 0);
      if (!isOcean) {
        pushD(58, () => drawAcademyPlinthAccents(ctx, t));
      }
      if ((b.library || 0) > 0 || techs.imperial_academy) {
        pushD(L.academyPos[1], () => {
          const box = drawBuildingSprite(ctx, getUpgradedSpriteKey('library', state, profile), L.academyPos[0], L.academyPos[1], isOcean ? 0.98 : 1.08, { isOcean, isHovered: isHovAction('debate_academy') });
          if (box && (acadPow || sceneSim.academyFlash > 0)) {
            drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.44), 26, isOcean ? 'rgba(103,232,249,0.72)' : 'rgba(153,246,228,0.68)', 0.54);
          }
        });
      }
      if ((b.observatory || 0) > 0) {
        pushD(L.observatoryPos[1], () => drawObservatorySprite(ctx, L.observatoryPos[0], L.observatoryPos[1], t, isOcean, sw, acadPow, resBoost, isOcean ? 0.98 : 1.00, isHovAction('observe_stars')));
      }
      // 西侧石露台 / 西南圆台：已建活字印书坊显示建筑，否则稳妥摆放帝国抄经压印案台 / 深海声纹典藏台！
      if ((b.printing_hall || 0) > 0) {
        pushD(L.printingPos[1], () => {
          const box = drawBuildingSprite(ctx, getUpgradedSpriteKey('printing_hall', state, profile), L.printingPos[0], L.printingPos[1], isOcean ? 0.92 : 0.96, { isOcean, isHovered: isHovAction('press_books') });
          if (box && (resBoost || sceneSim.pressFlash > 0)) {
            drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.48), 22, isOcean ? 'rgba(103,232,249,0.72)' : 'rgba(254,240,138,0.70)', 0.56);
          }
        });
      } else {
        pushD(L.printingPos[1] - 2, () => drawAcademyWestScriptorium(ctx, L.printingPos[0], L.printingPos[1] - 2, t, isOcean));
      }
      if ((b.observatory || 0) > 0 || (b.printing_hall || 0) > 0 || (b.library || 0) >= 1) {
        pushD(L.gearsPos[1], () => drawBuildingSprite(ctx, 'bld_i_prop_gears', L.gearsPos[0], L.gearsPos[1], 0.92, { isOcean }));
      }
    }

    // 23 物种 Y 排序小人 + 袭扰来敌
    const tendrilTarget = L.centerPos || [208, 120];
    pushSubVillagers(drawables, seqRef, ctx, zoneId, t, viewData, sw, tendrilTarget, era);
    if (state && state.raid && state.raid.zone === zoneId && L.raidPos) {
      pushD(L.raidPos[1] + 6, () => drawSubRaiders(ctx, zoneId, t, state, isOcean, L.raidPos[0], L.raidPos[1]));
    }

    drawables.sort((a, b2) => (a.ySort - b2.ySort) || (a.seq - b2.seq));
    for (let i = 0; i < drawables.length; i++) drawables[i].fn();

    drawAmbientWildlife(ctx, t, isOcean, sw, zoneId);
  }

  // =========================================================================
  // 11. 连续平滑四季大气层、流动云影/焦散、隆冬暖灯与 4/4 灯塔旋转光束
  // =========================================================================
  function drawCloudShadows(ctx, t, intensity) {
    if (intensity <= 0.04) return;
    const clouds = [
      { x0: 40, y0: 44, rx: 46, ry: 18, spd: 8.5 },
      { x0: 210, y0: 118, rx: 58, ry: 22, spd: 6.8 },
      { x0: 340, y0: 176, rx: 48, ry: 18, spd: 7.6 }
    ];
    ctx.fillStyle = `rgba(15, 23, 42, ${(0.10 * intensity).toFixed(3)})`;
    for (let i = 0; i < clouds.length; i++) {
      const c = clouds[i];
      const cx = ((c.x0 + t * c.spd) % (WORLD_W + c.rx * 2)) - c.rx;
      const cy = c.y0 + Math.sin(t * 0.25 + i * 2.1) * 5;
      const minY = Math.max(0, Math.floor(cy - c.ry));
      const maxY = Math.min(WORLD_H - 1, Math.ceil(cy + c.ry));
      for (let y = minY; y <= maxY; y += 2) {
        const ny = (y - cy) / c.ry;
        const span = Math.round(c.rx * Math.sqrt(Math.max(0, 1 - ny * ny)));
        const xs = Math.max(0, Math.round(cx - span)), xe = Math.min(WORLD_W - 1, Math.round(cx + span));
        const bRow = BAYER4[y & 3];
        for (let x = xs; x <= xe; x += 2) {
          const nx = (x - cx) / c.rx;
          if (nx * nx + ny * ny < 0.55 || bRow[x & 3] < 0.45) ctx.fillRect(x, y, 2, 2);
        }
      }
    }
  }

  function renderAtmosphere(ctx, dt, t, state, viewData, zoneId) {
    const profile = (viewData && viewData.profile) || {};
    const isOcean = !!profile.isAquatic;
    const weather = (viewData && viewData.weather) || { id: 'sunny' };
    const sw = computeSeasonWeights(viewData);
    const isStorm = weather.id === 'rain' || weather.id === 'storm';
    const isSnowW = weather.id === 'snow';

    // 1. 全年明朗平滑四季光效（严禁突兀黑屏！）
    if (isOcean) {
      drawBayerSunbeams(ctx, t, (0.14 + 0.14 * sw.summer + 0.06 * sw.spring) * (isStorm ? 0.55 : 1.0), 'rgba(186, 230, 253, 0.34)');
      for (let k = 0; k < 22; k++) {
        const cx = ((k * 43 + Math.sin(t * 0.9 + k * 1.7) * 14) % (WORLD_W - 12) + WORLD_W) % (WORLD_W - 12) + 6;
        const cy = ((k * 29 + Math.cos(t * 0.7 + k * 2.3) * 8) % (WORLD_H - 18) + WORLD_H) % (WORLD_H - 18) + 10;
        const shimmer = Math.sin(t * 2.4 + k * 1.9);
        if (shimmer > 0.22) px(ctx, cx, cy, shimmer > 0.70 ? 'rgba(186, 230, 253, 0.56)' : 'rgba(125, 211, 252, 0.36)', shimmer > 0.70 ? 3 : 2, 1);
      }
      if (sw.autumn > 0.05) { ctx.fillStyle = `rgba(217, 119, 6, ${(0.05 * sw.autumn).toFixed(3)})`; ctx.fillRect(0, 0, WORLD_W, WORLD_H); }
      if (sw.winter > 0.05 || isSnowW) { ctx.fillStyle = `rgba(14, 116, 144, ${(0.11 * Math.max(sw.winter, isSnowW ? 0.65 : 0)).toFixed(3)})`; ctx.fillRect(0, 0, WORLD_W, WORLD_H); }
    } else {
      if (sw.spring > 0.05) { ctx.fillStyle = `rgba(253, 242, 248, ${(0.04 * sw.spring).toFixed(3)})`; ctx.fillRect(0, 0, WORLD_W, WORLD_H); }
      if (sw.summer > 0.05) drawBayerSunbeams(ctx, t, 0.24 * sw.summer * (isStorm ? 0.35 : 1.0), 'rgba(254, 243, 199, 0.36)');
      if (sw.autumn > 0.05) { ctx.fillStyle = `rgba(245, 158, 11, ${(0.09 * sw.autumn).toFixed(3)})`; ctx.fillRect(0, 0, WORLD_W, WORLD_H); }
      if (sw.winter > 0.05 || isSnowW) {
        // 冬季清冷银白通透日光（绝不漆黑！）
        ctx.fillStyle = `rgba(186, 214, 244, ${(0.14 * Math.max(sw.winter, isSnowW ? 0.65 : 0)).toFixed(3)})`;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }
      drawCloudShadows(ctx, t, clamp01(sw.spring * 0.65 + sw.summer * 0.90 + sw.autumn * 0.72));
    }

    // 2. 深秋至隆冬 4×4 Bayer 暖窗/炉火/4/4 铁器灯塔光束增强层
    if (sw.warmGlow > 0.14) {
      const g = sw.warmGlow;
      const wPlan = resolveWonderDisplayPlan(state);
      const ironDone = wPlan.hero && wPlan.hero.era === 3 && wPlan.hero.stage >= 4;
      const bCol = isOcean ? 'rgba(103, 232, 249, 0.68)' : 'rgba(254, 243, 199, 0.72)';
      if (zoneId === 'overview' && ironDone) {
        const sweepAng = 0.22 + Math.sin(t * 0.78) * 0.30;
        drawBayerRotatingBeam(ctx, 208, 60, sweepAng, 78, 0.16, bCol, 0.38 + g * 0.34);
        drawBayerRotatingBeam(ctx, 208, 60, Math.PI - sweepAng, 78, 0.16, bCol, 0.38 + g * 0.34);
      } else if (zoneId === 'center' && ironDone) {
        const L = getSubLayout('center', 3, isOcean);
        const cx = L.wonderPos[0] + (isOcean ? 1 : 0), cy = L.wonderPos[1] - 49;
        const sweepAng = 0.22 + Math.sin(t * 0.78) * 0.30;
        drawBayerRotatingBeam(ctx, cx, cy, sweepAng, 172, 0.16, bCol, 0.44 + g * 0.36);
        drawBayerRotatingBeam(ctx, cx, cy, Math.PI - sweepAng, 172, 0.16, bCol, 0.44 + g * 0.36);
        px(ctx, cx - 1, cy - 1, '#ffffff', 3, 3);
      }
    }

    // 3. 四季与气象生态粒子
    for (let idx = 0; idx < weatherParticles.length; idx++) {
      const p = weatherParticles[idx];
      if (isOcean) {
        if (isStorm && idx % 2 === 0) {
          p.x -= 76 * dt; p.y += Math.sin(t * 3 + p.phase) * 5 * dt;
          if (p.x < -8) { p.x = WORLD_W + 6; p.y = Math.random() * WORLD_H; }
          px(ctx, p.x, p.y, 'rgba(165, 243, 252, 0.58)', 5, 1);
        } else if ((sw.winter > 0.30 || isSnowW) && idx % 2 === 0) {
          p.x -= 15 * dt; p.y += (8 + Math.sin(t * 1.4 + p.phase) * 4) * dt;
          if (p.x < -4) p.x = WORLD_W + 4;
          if (p.y > WORLD_H + 4) p.y = -2;
          px(ctx, p.x, p.y, 'rgba(224, 242, 254, 0.74)', p.size, p.size);
        } else if (sw.autumn > 0.32 && idx % 3 === 0) {
          p.x -= 14 * dt; p.y += Math.sin(t * 2.2 + p.phase) * 8 * dt;
          if (p.x < -4) p.x = WORLD_W + 4;
          px(ctx, p.x, p.y, (idx % 2 === 0) ? 'rgba(251, 191, 36, 0.64)' : 'rgba(94, 234, 212, 0.60)', 2, 1);
        } else {
          p.y -= (8 + p.size * 4) * dt; p.x += Math.sin(t * 2 + p.phase) * 4 * dt;
          if (p.y < 0) { p.y = WORLD_H; p.x = Math.random() * WORLD_W; }
          px(ctx, p.x, p.y, sw.spring > 0.35 ? 'rgba(110, 231, 183, 0.66)' : 'rgba(186, 230, 253, 0.60)', p.size, p.size);
        }
      } else if (isStorm) {
        p.y += 108 * dt; p.x -= 24 * dt;
        if (p.y > WORLD_H) { p.y = -5; p.x = Math.random() * (WORLD_W + 45); }
        px(ctx, p.x, p.y, 'rgba(186, 230, 253, 0.72)', 1, 5);
      } else if (sw.winter > 0.28 || isSnowW) {
        p.y += (16 + p.size * 4) * dt; p.x += Math.sin(t * 1.4 + p.phase) * 9 * dt;
        if (p.y > WORLD_H) { p.y = -2; p.x = Math.random() * WORLD_W; }
        px(ctx, p.x, p.y, 'rgba(248, 250, 252, 0.88)', p.size, p.size);
      } else if (sw.autumn > 0.28 && idx % 2 === 0) {
        p.y += (14 + p.size * 3) * dt; p.x += (Math.sin(t * 2.2 + p.phase) * 14 - 8) * dt;
        if (p.y > WORLD_H) { p.y = -3; p.x = Math.random() * (WORLD_W + 30); }
        if (p.x < -4) p.x = WORLD_W + 4;
        px(ctx, p.x, p.y, (idx % 4 === 0) ? 'rgba(234, 88, 12, 0.82)' : 'rgba(245, 158, 11, 0.82)', 2, 1);
      } else if (sw.spring > 0.28 && idx % 2 === 0) {
        p.y += (9 + p.size * 2) * dt; p.x += (Math.sin(t * 1.9 + p.phase) * 11 + 5) * dt;
        if (p.y > WORLD_H) { p.y = -3; p.x = Math.random() * WORLD_W; }
        if (p.x > WORLD_W + 4) p.x = -4;
        px(ctx, p.x, p.y, (idx % 4 === 0) ? 'rgba(251, 207, 232, 0.84)' : 'rgba(255, 241, 242, 0.82)', 2, 1);
      } else if (weather.id === 'sunny') {
        p.y -= 4.5 * dt; p.x += Math.sin(t + p.phase) * 3 * dt;
        if (p.y < 0) { p.y = WORLD_H; p.x = Math.random() * WORLD_W; }
        px(ctx, p.x, p.y, 'rgba(254, 249, 195, 0.52)', 1, 1);
      }
    }
  }

  function renderFloatingHints(ctx, dt, zoneId) {
    for (let i = floatingHints.length - 1; i >= 0; i--) {
      const h = floatingHints[i];
      h.age += dt;
      if (h.age >= h.life) { floatingHints.splice(i, 1); continue; }
      if (h.zone && h.zone !== zoneId) continue;
      const alpha = Math.max(0, 1 - Math.pow(h.age / h.life, 1.5));
      const yy = h.y - h.age * 24;
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.font = 'bold 10px "PingFang SC","Microsoft YaHei",sans-serif';
      ctx.textAlign = 'center';
      ctx.fillStyle = '#0f172a';
      ctx.fillText(h.text, Math.round(h.x) + 1, Math.round(yy) + 1);
      ctx.fillText(h.text, Math.round(h.x) - 1, Math.round(yy));
      ctx.fillStyle = h.color;
      ctx.fillText(h.text, Math.round(h.x), Math.round(yy));
      ctx.restore();
    }
  }

  // =========================================================================
  // 12. 4×4 Bayer 径向像素溶解转场（切区 & 1.35s 时代晋升黄金/精钢溶解波！）
  // =========================================================================
  function applyRadialBayerDissolve(targetCtx, m, centerX, centerY) {
    if (m >= 0.999) return;
    if (!maskImageData) {
      maskImageData = maskCtx.createImageData(WORLD_W, WORLD_H);
      maskBuf = new Uint32Array(maskImageData.data.buffer);
    }
    const buf = maskBuf;
    const maxR = Math.hypot(Math.max(centerX, WORLD_W - centerX), Math.max(centerY, WORLD_H - centerY)) + 1;
    const invMaxR = 1 / maxR;
    for (let y = 0; y < WORLD_H; y++) {
      const bRow = BAYER4[y & 3];
      const dy = y - centerY, dy2 = dy * dy, rowBase = y * WORLD_W;
      for (let x = 0; x < WORLD_W; x++) {
        const dx = x - centerX;
        const dist = Math.min(1, Math.sqrt(dx * dx + dy2) * invMaxR);
        buf[rowBase + x] = (dist * 0.62 + bRow[x & 3] * 0.38 < m) ? 0xffffffff : 0;
      }
    }
    maskCtx.putImageData(maskImageData, 0, 0);
    targetCtx.save();
    targetCtx.globalCompositeOperation = 'destination-in';
    targetCtx.drawImage(maskCanvas, 0, 0);
    targetCtx.restore();
  }

  function drawEraWavefrontRing(ctx, m, toEra, isOcean) {
    const cx = 208, cy = 117;
    const maxR = Math.hypot(208, 117) + 8;
    const curR = m * maxR;
    const band = 14;
    const col = toEra >= 3
      ? (isOcean ? 'rgba(103, 232, 249, 0.78)' : 'rgba(186, 230, 253, 0.78)')
      : (isOcean ? 'rgba(94, 234, 212, 0.78)' : 'rgba(253, 224, 71, 0.80)');
    ctx.fillStyle = col;
    const minY = Math.max(0, Math.floor(cy - curR - band));
    const maxY = Math.min(WORLD_H - 1, Math.ceil(cy + curR + band));
    for (let y = minY; y <= maxY; y++) {
      const bRow = BAYER4[y & 3];
      const dy = y - cy, dy2 = dy * dy;
      for (let x = 0; x < WORLD_W; x++) {
        const d = Math.abs(Math.sqrt((x - cx) * (x - cx) + dy2) - curR);
        if (d < band) {
          const inten = (1 - d / band) * 0.85 * Math.sin(m * Math.PI);
          if (inten > bRow[x & 3] + 0.08) ctx.fillRect(x, y, 1, 1);
        }
      }
    }
  }

  function renderZoneToCanvas(targetCtx, zoneId, dt, t, state, viewData) {
    const profile = (viewData && viewData.profile) || {};
    const era = getEra(state, viewData);
    const effectiveZone = (zoneId !== 'overview' && !isZoneOpen(zoneId, state)) ? 'overview' : zoneId;
    const bg = resolveMapImage(effectiveZone, era, profile);
    const comp = getProgressiveMapCanvas(effectiveZone, state, profile, bg);
    trackProgressionTransitions(effectiveZone, state, profile);

    const isActiveRender = (effectiveZone === activeZone);
    if (isActiveRender) {
      lastBgKey = bg.key || '';
      lastBgDedicated = !!bg.isDedicated;
      lastBgComposited = !!comp.composited;
      lastBaseKey = comp.baseKey || '';
    }
    targetCtx.imageSmoothingEnabled = false;
    if (comp.source) {
      targetCtx.drawImage(comp.source, 0, 0, WORLD_W, WORLD_H);
    } else {
      targetCtx.fillStyle = profile.isAquatic ? '#0c3547' : '#3a4a38';
      targetCtx.fillRect(0, 0, WORLD_W, WORLD_H);
    }

    const bldSet = isActiveRender ? new Set() : null;
    const actSet = isActiveRender ? new Set() : null;
    activeSpriteTracker = bldSet;
    activeActorTracker = actSet;
    try {
      if (effectiveZone === 'overview') renderOverview(targetCtx, dt, t, state, viewData);
      else renderSubScene(targetCtx, effectiveZone, dt, t, state, viewData);
    } finally {
      activeSpriteTracker = null;
      activeActorTracker = null;
      if (isActiveRender && bldSet) lastRenderedBuildingSprites = Array.from(bldSet).sort();
      if (isActiveRender && actSet) lastRenderedActorSprites = Array.from(actSet).sort();
    }

    updateAndRenderWorkParticles(targetCtx, dt, effectiveZone);
    updateAndRenderFxParticles(targetCtx, dt, effectiveZone);
    renderAtmosphere(targetCtx, dt, t, state, viewData, effectiveZone);
  }

  // =========================================================================
  // 13. 精确点击/悬浮判定 hitTest（全覆盖总览 + 6 区 + 全部 24 项 onZoneAction！）
  // =========================================================================
  function hitTest(wx, wy) {
    if (!lastState || !lastView) return null;
    const state = lastState;
    const profile = lastView.profile || {};
    const isOcean = !!profile.isAquatic;
    const era = getEra(state, lastView);
    const b = state.buildings || {};
    const techs = state.techs || {};

    if (activeZone === 'overview') {
      const L = getOverviewLayout(era, profile);
      const zOrder = ['academy', 'quarry', 'industry', 'farm', 'river', 'center'];
      for (let i = 0; i < zOrder.length; i++) {
        const zid = zOrder[i];
        const lz = L.zones[zid];
        if (!lz || lz.hidden) continue;
        const r = lz.r || 34;
        const bx = Math.max(42, Math.min(374, lz.badge ? lz.badge[0] : lz.x));
        const by = Math.max(18, Math.min(216, lz.badge ? lz.badge[1] : (lz.y + 24)));
        const hitBody = Math.hypot(wx - lz.x, wy - lz.y) <= r;
        const hitBadge = Math.abs(wx - bx) <= 34 && Math.abs(wy - by) <= 9;
        if (hitBody || hitBadge) {
          const unlocked = isZoneOpen(zid, state);
          const name = DATA ? DATA.getZoneDisplayName(zid, state, profile) : zid;
          const hint = DATA ? DATA.getZoneHint(zid, state, profile) : '';
          if (!unlocked) {
            const uinfo = DATA ? DATA.getZoneUnlockInfo(zid, profile) : { techName: '' };
            return { kind: 'locked_zone', id: zid, x: lz.x, y: lz.y, label: `🔒 ${name}`, desc: `尚未开辟：需先研究「${uinfo.techName}」解锁此区域。`, meta: `需要科技：${uinfo.techName}` };
          }
          return { kind: 'zone', id: zid, x: lz.x, y: lz.y, label: name, desc: hint, meta: '左键切入精细子场景 · 滚轮缩放' };
        }
      }
      return null;
    }

    const L = getSubLayout(activeZone, era, isOcean);

    // 1. 活跃来敌（所有子场景最高优先级：repel_raid）
    if (state.raid && state.raid.zone === activeZone && L.raidPos) {
      if (Math.hypot(wx - L.raidPos[0], wy - L.raidPos[1]) <= 34) {
        return { kind: 'raid', id: 'repel_raid', x: L.raidPos[0], y: L.raidPos[1], label: '集结击退来敌', desc: '点击立即督战迎敌，提升本场防御战力！', meta: '左键点击立即迎敌' };
      }
    }

    // 2. 害虫（farm 最高优先：clear_pest）
    if (activeZone === 'farm' && sceneSim.farmPest.active) {
      const pp = L.cropPlots[sceneSim.farmPest.plotIdx];
      if (pp && Math.hypot(wx - pp.cx, wy - pp.cy) <= 24) {
        return { kind: 'pest', id: 'clear_pest', x: pp.cx, y: pp.cy, label: isOcean ? '清除噬藻海胆' : '田间除害护苗', desc: isOcean ? '清除啃食藻苗的海胆，立即抢回一批藻贝收成。' : '驱除田间害虫，保护庄稼并抢收一批粮食。' };
      }
    }

    // 3. 中枢核心奇观与圣火/喷泉优先判定（防止散步族人挡住核心地标交互）
    if (activeZone === 'center') {
      const wPlan = resolveWonderDisplayPlan(state);
      if (wPlan.hero && Math.hypot(wx - L.wonderPos[0], wy - (L.wonderPos[1] - 18)) <= 32) {
        const wd = DATA ? DATA.getWonderDisplay(wPlan.hero.key, profile) : { name: '文明奇观' };
        return { kind: 'action', id: 'inspect_wonder', x: L.wonderPos[0], y: L.wonderPos[1] - 16, label: `瞻仰${wd.name} (${wPlan.hero.stage}/4)`, desc: '瞻仰巍峨奇观工程，激发学者灵感收获知识或石料。' };
      }
      if (Math.hypot(wx - L.centerPos[0], wy - L.centerPos[1]) <= 28) {
        return { kind: 'action', id: 'stoke_center', x: L.centerPos[0], y: L.centerPos[1], label: isOcean ? '疏通主礁热泉' : '振奋中枢民心', desc: '鼓舞中枢产出并收获即时食源补给（10s 冷却）。' };
      }
    }

    // 4. 23 物种族人点击鼓舞（inspire_villager）
    const vArr = subVillagers[activeZone] || [];
    for (let i = vArr.length - 1; i >= 0; i--) {
      const v = vArr[i];
      if (Math.hypot(wx - v.x, wy - v.y) <= 13) {
        const jName = getJobDisplayName(v.job, state, profile);
        return { kind: 'villager', id: 'inspire_villager', villagerId: v.id, villagerRef: v, x: v.x, y: v.y, label: `鼓舞${jName}`, desc: `拍拍正在忙碌的${jName}，带来百工效率 +25%(12s) 与顺手整理的建材！` };
      }
    }

    // 5. 六大子场景专属建筑与地标热点（精准覆盖全部 24 项 actionId！）
    if (activeZone === 'center') {
      const wPlan = resolveWonderDisplayPlan(state);
      if (wPlan.hero && Math.hypot(wx - L.wonderPos[0], wy - (L.wonderPos[1] - 18)) <= 34) {
        const wd = DATA ? DATA.getWonderDisplay(wPlan.hero.key, profile) : { name: '文明奇观' };
        return { kind: 'action', id: 'inspect_wonder', x: L.wonderPos[0], y: L.wonderPos[1] - 16, label: `瞻仰${wd.name} (${wPlan.hero.stage}/4)`, desc: '瞻仰巍峨奇观工程，激发学者灵感收获知识或石料。' };
      }
      if (wPlan.ancestralStone && L.stoneWonderPos && Math.hypot(wx - L.stoneWonderPos[0], wy - (L.stoneWonderPos[1] - 12)) <= 24) {
        const wd = DATA ? DATA.getWonderDisplay('stone', profile) : { name: '先祖石器奇观' };
        return { kind: 'action', id: 'inspect_wonder', x: L.stoneWonderPos[0], y: L.stoneWonderPos[1] - 10, label: `先祖遗迹 · ${wd.name}`, desc: '石器时代落成的永恒奇观至今矗立城中，瞻仰可获知识灵感！' };
      }
      if (wPlan.ancestralBronze && L.bronzeWonderPos && Math.hypot(wx - L.bronzeWonderPos[0], wy - (L.bronzeWonderPos[1] - 12)) <= 24) {
        const wd = DATA ? DATA.getWonderDisplay('bronze', profile) : { name: '先祖青铜奇观' };
        return { kind: 'action', id: 'inspect_wonder', x: L.bronzeWonderPos[0], y: L.bronzeWonderPos[1] - 10, label: `先祖圣迹 · ${wd.name}`, desc: '青铜时代落成的永恒圣塔至今庇佑全境，瞻仰可获知识灵感！' };
      }
      if (Math.hypot(wx - L.centerPos[0], wy - L.centerPos[1]) <= 30) {
        return { kind: 'action', id: 'stoke_center', x: L.centerPos[0], y: L.centerPos[1], label: isOcean ? '疏通主礁热泉' : '振奋中枢民心', desc: '鼓舞中枢产出并收获即时食源补给（10s 冷却）。' };
      }
      if (era === 1) {
        if (Math.hypot(wx - L.anvilPos[0], wy - L.anvilPos[1]) <= 28) return { kind: 'action', id: 'craft_bench', x: L.anvilPos[0], y: L.anvilPos[1], label: isOcean ? '礁砧整备工坊' : '石砧整备工坊', desc: '亲手整备器具，加速成品加工 +25%(18s) 并整理建材。' };
        if ((b.market || 0) > 0 && Math.hypot(wx - L.marketPos[0], wy - L.marketPos[1]) <= 28) return { kind: 'action', id: 'visit_market', x: L.marketPos[0], y: L.marketPos[1], label: isOcean ? '巡访浅礁易货台' : '巡访易物市集', desc: '巡访部落市集，收获顺手易得的补给。' };
        if ((b.culture || 0) > 0 && Math.hypot(wx - (L.libraryPos[0] + 16), wy - L.libraryPos[1]) <= 24) return { kind: 'action', id: 'hold_festival', x: L.libraryPos[0] + 16, y: L.libraryPos[1], label: isOcean ? '圣石欢聚助威' : '图腾欢聚助威', desc: '举行氏族欢聚，令全文明士气 +5%(25s)。' };
        if ((techs.sundial || (b.library || 0) > 0) && Math.hypot(wx - L.libraryPos[0], wy - L.libraryPos[1]) <= 28) return { kind: 'action', id: 'observe_stars', x: L.libraryPos[0], y: L.libraryPos[1], label: isOcean ? '观潮刻石记事' : '观晷推演历法', desc: '观测日影与潮汐节律，科研 +20%(25s) 并收获知识！' };
        if ((b.smelter || 0) > 0 && Math.hypot(wx - L.smelterPos[0], wy - L.smelterPos[1]) <= 28) return { kind: 'action', id: 'stoke_smelter', x: L.smelterPos[0], y: L.smelterPos[1], label: isOcean ? '热泉熔腔增压' : '鼓风旺窑', desc: '加速冶炼产出 +15%(20s) 并顺手采收铜矿。' };
      } else if (era === 2) {
        if ((b.treasury_bank || 0) > 0 && Math.hypot(wx - L.bankPos[0], wy - L.bankPos[1]) <= 30) return { kind: 'action', id: 'collect_tax', x: L.bankPos[0], y: L.bankPos[1], label: isOcean ? '巡查珠贝司库' : '巡查城邦税关', desc: '督查财政税账，立即入库一笔可观税款！' };
        if ((b.market || 0) > 0 && Math.hypot(wx - L.marketPos[0], wy - L.marketPos[1]) <= 30) return { kind: 'action', id: 'visit_market', x: L.marketPos[0], y: L.marketPos[1], label: isOcean ? '巡访暖流易货广场' : '巡访城邦集市', desc: '巡访兴旺市集，征收商摊佣金。' };
        if ((b.culture || 0) > 0 && Math.hypot(wx - L.culturePos[0], wy - L.culturePos[1]) <= 30) return { kind: 'action', id: 'hold_festival', x: L.culturePos[0], y: L.culturePos[1], label: isOcean ? '声波礼堂欢聚' : '露天剧场欢聚', desc: '举办全邦欢聚盛演，士气 +5%(25s)。' };
        if ((b.sun_temple || 0) > 0 && Math.hypot(wx - L.templePos[0], wy - L.templePos[1]) <= 30) return { kind: 'action', id: 'hold_festival', x: L.templePos[0], y: L.templePos[1], label: isOcean ? '潮汐圣殿祈福' : '太阳神庙祈福', desc: '在圣殿举行仪式，鼓舞士气 +5%(25s)。' };
        const libP = (b.sun_temple || 0) > 0 ? L.libraryAltPos : L.templePos;
        if ((b.library || 0) > 0 && libP && Math.hypot(wx - libP[0], wy - libP[1]) <= 28) return { kind: 'action', id: 'debate_academy', x: libP[0], y: libP[1], label: isOcean ? '潮汐铭典研辩' : '泥板书库研辩', desc: '与学者辩难典籍，立即收获一批知识！' };
      } else {
        if ((b.treasury_bank || 0) > 0 && Math.hypot(wx - L.bankPos[0], wy - L.bankPos[1]) <= 30) return { kind: 'action', id: 'collect_tax', x: L.bankPos[0], y: L.bankPos[1], label: isOcean ? '巡查深海铭币署' : '巡查帝国铸币厂', desc: '巡查帝国税关与铸币署，立即入库一笔丰厚税款！' };
        if ((b.steam_boiler || 0) > 0 && Math.hypot(wx - L.westPadPos[0], wy - L.westPadPos[1]) <= 30) return { kind: 'action', id: 'stoke_smelter', x: L.westPadPos[0], y: L.westPadPos[1], label: isOcean ? '热泉涡轮增压' : '蒸汽锅炉加压', desc: '加强高热增压，冶炼 +15%(20s) 并补给矿砂。' };
        else if ((b.market || 0) > 0 && Math.hypot(wx - L.westPadPos[0], wy - L.westPadPos[1]) <= 30) return { kind: 'action', id: 'visit_market', x: L.westPadPos[0], y: L.westPadPos[1], label: isOcean ? '巡访深海总商所' : '巡访帝国交易所', desc: '巡访交易所，收获商贸税息。' };
        if ((b.market || 0) > 0 && (b.steam_boiler || 0) > 0 && Math.hypot(wx - L.eastPadPos[0], wy - L.eastPadPos[1]) <= 30) return { kind: 'action', id: 'visit_market', x: L.eastPadPos[0], y: L.eastPadPos[1], label: isOcean ? '巡访深海总商所' : '巡访帝国交易所', desc: '巡访帝国交易所，收获商贸税息。' };
        else if ((b.printing_hall || 0) > 0 && Math.hypot(wx - L.eastPadPos[0], wy - L.eastPadPos[1]) <= 30) return { kind: 'action', id: 'press_books', x: L.eastPadPos[0], y: L.eastPadPos[1], label: isOcean ? '声纹铭印厅刊印' : '活字印书坊刊印', desc: '批量刊印帝国典籍，科研速度 +20%(25s)！' };
        if ((b.culture || 0) > 0 && Math.hypot(wx - L.culturePos[0], wy - L.culturePos[1]) <= 30) return { kind: 'action', id: 'hold_festival', x: L.culturePos[0], y: L.culturePos[1], label: isOcean ? '帝都声波盛典' : '帝都剧场盛典', desc: '举办帝都欢聚，士气 +5%(25s)。' };
      }
    }

    else if (activeZone === 'farm') {
      if (Math.hypot(wx - L.storagePad.x, wy - L.storagePad.y) <= 30) {
        return { kind: 'action', id: 'check_granary', x: L.storagePad.x, y: L.storagePad.y, label: isOcean ? '巡检冷流保鲜仓' : '粮仓通风防潮', desc: '巡检粮仓降低损耗 (30s) 并顺手清点余粮。' };
      }
      if (Math.hypot(wx - L.sluicePad.x, wy - L.sluicePad.y) <= 30) {
        if (era >= 3 && (b.watermill || 0) > 0) {
          return { kind: 'action', id: 'toggle_mill_wheel', x: L.sluicePad.x, y: L.sluicePad.y, label: isOcean ? '潮汐轮机加速' : '水车磨坊传动加速', desc: '加速水车/潮汐轮机运转，增益持续 25 秒！' };
        }
        return { kind: 'action', id: 'tend_canal', x: L.sluicePad.x, y: L.sluicePad.y, label: isOcean ? '疏通暖流导流渠' : '疏通灌溉水渠', desc: '疏通渠闸提升收成 +15%(20s) 并采集食源。' };
      }
      if ((b.pasture || 0) > 0 && Math.hypot(wx - L.pasturePos[0], wy - (L.pasturePos[1] - 10)) <= 24) {
        return { kind: 'action', id: 'harvest_crop', x: L.pasturePos[0], y: L.pasturePos[1] - 8, label: isOcean ? '巡检深海养殖栏' : '巡视驯化畜栏', desc: '照料畜栏兽群，立即收获一批食源！' };
      }
      // 运河上下段仍可点击疏通水渠（Era 3 水车旁也能触发 tend_canal）
      if (wx >= 312 && wx <= 390 && (wy < 80 || wy > 152)) {
        return { kind: 'action', id: 'tend_canal', x: wx, y: wy, label: isOcean ? '疏通暖流干渠' : '疏通水渠河道', desc: '疏通渠流加速农田灌溉 +15%(20s)。' };
      }
      const activeN = getFarmActivePlots(state);
      for (let i = 0; i < activeN && i < L.cropPlots.length; i++) {
        const p = L.cropPlots[i];
        if (wx >= p.x && wx <= p.x + p.w && wy >= p.y && wy <= p.y + p.h) {
          const ripe = sceneSim.farmPlots[i].growth >= 0.85;
          return { kind: 'plot', id: 'harvest_crop', plotIdx: i, ripe, x: p.cx, y: p.cy, label: ripe ? (isOcean ? '抢收成熟藻贝' : '抢收金黄熟麦') : (isOcean ? '照料藻贝池' : '田间抢收照料'), desc: '点击立即抢收田地食源（8s 冷却）。' };
        }
      }
    }

    else if (activeZone === 'industry') {
      if (era === 1) {
        for (let i = 0; i < L.harvestTrees.length; i++) {
          const tr = L.harvestTrees[i];
          if (Math.hypot(wx - tr.x, wy - tr.y) <= tr.r) {
            return { kind: 'action', id: 'gather_industry', treeIdx: i, x: tr.x, y: tr.y, label: isOcean ? `采割${tr.oceanLabel}` : `采伐${tr.label}`, desc: '亲手采伐获取大量基础建材（8s 冷却）。' };
          }
        }
        if ((b.smelter || 0) > 0 && Math.hypot(wx - L.smelterPos[0], wy - L.smelterPos[1]) <= 28) return { kind: 'action', id: 'stoke_smelter', x: L.smelterPos[0], y: L.smelterPos[1], label: isOcean ? '热泉高温腔增压' : '高温陶窑鼓风', desc: '冶炼效率 +15%(20s) 并顺手采收铜矿。' };
        if ((b.workshop || 0) > 0 && Math.hypot(wx - L.workshopPos[0], wy - L.workshopPos[1]) <= 28) return { kind: 'action', id: 'craft_bench', x: L.workshopPos[0], y: L.workshopPos[1], label: isOcean ? '礁石工坊整备' : '石器工坊整备', desc: '百工加速 +25%(18s) 并整理建材。' };
        if (Math.hypot(wx - L.forageNode.x, wy - L.forageNode.y) <= 30) return { kind: 'action', id: 'gather_industry', x: L.forageNode.x, y: L.forageNode.y, label: isOcean ? '整理漂流巨藻' : '拾取倒木建材', desc: '顺手收集林间/礁区建材。' };
      } else if (era === 2) {
        if (Math.hypot(wx - L.smelterPos[0], wy - L.smelterPos[1]) <= 32 || Math.hypot(wx - L.furnacePos[0], wy - L.furnacePos[1]) <= 30) {
          return { kind: 'action', id: 'stoke_smelter', x: L.smelterPos[0], y: L.smelterPos[1], label: isOcean ? '深海青铜铸室增压' : '青铜铸坊鼓风旺炉', desc: '冶炼加速 +15%(20s) 并顺手收获金属矿。' };
        }
        if (Math.hypot(wx - L.workshopPos[0], wy - L.workshopPos[1]) <= 32) return { kind: 'action', id: 'pour_masonry', x: L.workshopPos[0], y: L.workshopPos[1], label: isOcean ? '热泉压砖整备' : '砖窑整备砌料', desc: '加工效率 +25%(15s) 并采收石料。' };
        if (Math.hypot(wx - L.weaverPos[0], wy - L.weaverPos[1]) <= 30 || (L.anvilPos && Math.hypot(wx - L.anvilPos[0], wy - L.anvilPos[1]) <= 26)) {
          return { kind: 'action', id: 'craft_bench', x: wx, y: wy, label: isOcean ? '发光藻锦坊整备' : '铸砧与精纺整备', desc: '工匠加速 +25%(18s) 并整理建材。' };
        }
        if (Math.hypot(wx - 208, wy - 194) <= 32 || (L.lumberPos && Math.hypot(wx - L.lumberPos[0], wy - L.lumberPos[1]) <= 28)) {
          return { kind: 'action', id: 'gather_industry', x: wx, y: wy, label: isOcean ? '整理热泉成材' : '清点堆料工场', desc: '收集一批基础建材。' };
        }
      } else {
        if (Math.hypot(wx - L.ironVein.x, wy - L.ironVein.y) <= 32 || Math.hypot(wx - L.coalVein.x, wy - L.coalVein.y) <= 32 || Math.hypot(wx - L.ironMinePos[0], wy - L.ironMinePos[1]) <= 28 || Math.hypot(wx - L.coalMinePos[0], wy - L.coalMinePos[1]) <= 28) {
          return { kind: 'action', id: 'mine_cliff', x: wx, y: wy, label: isOcean ? '采掘裂谷铁碳脉' : '采掘铁煤矿脉', desc: '亲自采掘矿崖，收获石料与金属矿石！' };
        }
        if (Math.hypot(wx - L.smelterPos[0], wy - L.smelterPos[1]) <= 34 || ((b.steam_boiler || 0) > 0 && Math.hypot(wx - L.boilerPos[0], wy - L.boilerPos[1]) <= 30)) {
          return { kind: 'action', id: 'stoke_smelter', x: L.smelterPos[0], y: L.smelterPos[1], label: isOcean ? '双轴热泉高炉增压' : '双轴鼓风高炉旺炉', desc: '冶炼产出 +15%(20s) 并顺手采收铁矿！' };
        }
        if (Math.hypot(wx - L.workshopPos[0], wy - L.workshopPos[1]) <= 32) return { kind: 'action', id: 'pour_masonry', x: L.workshopPos[0], y: L.workshopPos[1], label: isOcean ? '火山灰水泥搅炼' : '水泥机械工坊整备', desc: '工坊加工 +25%(15s) 并采收石料。' };
        if (Math.hypot(wx - L.glassPos[0], wy - L.glassPos[1]) <= 32) return { kind: 'action', id: (b.glass_foundry || 0) > 0 ? 'craft_bench' : 'gather_industry', x: L.glassPos[0], y: L.glassPos[1], label: (b.glass_foundry || 0) > 0 ? (isOcean ? '热泉晶镜室调校' : '光学玻璃工坊整备') : (isOcean ? '清点精钢配材' : '精钢锻台整备'), desc: '加速工业生产并整理重工建材。' };
        if (Math.hypot(wx - L.gearsPropPos[0], wy - L.gearsPropPos[1]) <= 30) return { kind: 'action', id: 'gather_industry', x: L.gearsPropPos[0], y: L.gearsPropPos[1], label: isOcean ? '清点机械配材' : '清点重工建材', desc: '收集一批工业建材。' };
      }
    }

    else if (activeZone === 'quarry') {
      if (era === 1) {
        if (Math.hypot(wx - L.flintVein.x, wy - L.flintVein.y) <= 34 || Math.hypot(wx - L.copperVein.x, wy - L.copperVein.y) <= 34 || Math.hypot(wx - L.mineShaft.x, wy - L.mineShaft.y) <= 34 || Math.hypot(wx - L.stonePad.x, wy - L.stonePad.y) <= 34) {
          return { kind: 'action', id: 'mine_cliff', x: wx, y: wy, label: isOcean ? '采掘玄武矿崖' : '采掘石料铜脉', desc: '采掘崖壁岩块与铜矿（8s 冷却）。' };
        }
      } else {
        if (Math.hypot(wx - L.vein1.x, wy - L.vein1.y) <= 34 || Math.hypot(wx - L.vein2.x, wy - L.vein2.y) <= 34 || Math.hypot(wx - L.minePos[0], wy - L.minePos[1]) <= 34) {
          return { kind: 'action', id: 'mine_cliff', x: wx, y: wy, label: isOcean ? '采掘深海矿脉' : '采掘深井矿崖', desc: '开凿矿脉，立即收获石料与金属矿！' };
        }
        if (era >= 3 && (b.coal_mine || 0) > 0 && Math.hypot(wx - L.leftPadPos[0], wy - L.leftPadPos[1]) <= 32) {
          return { kind: 'action', id: 'mine_cliff', x: L.leftPadPos[0], y: L.leftPadPos[1], label: isOcean ? '热泉硫碳井掘进' : '煤矿竖井采掘', desc: '加速采掘矿井，收获石料与矿砂。' };
        }
        if ((b.fortress || 0) > 0 && (Math.hypot(wx - L.leftPadPos[0], wy - L.leftPadPos[1]) <= 32 || Math.hypot(wx - L.wallPos[0], wy - L.wallPos[1]) <= 32)) {
          return { kind: 'action', id: 'drill_fortress', x: wx, y: wy, label: isOcean ? '海岭礁甲演武' : '矿堡边防演武', desc: '整军操演，武装军力 +14%(30s)！' };
        }
      }
    }

    else if (activeZone === 'river') {
      if (era === 1) {
        if ((b.fortress || 0) > 0 && Math.hypot(wx - L.fortressPos[0], wy - L.fortressPos[1]) <= 32) return { kind: 'action', id: 'drill_fortress', x: L.fortressPos[0], y: L.fortressPos[1], label: isOcean ? '珊瑚哨塔演武' : '木栅哨塔演武', desc: '巡哨操演，军力 +14%(30s)。' };
        if (Math.hypot(wx - L.signpostPos.x, wy - L.signpostPos.y) <= 32) return { kind: 'action', id: 'meet_spy', x: L.signpostPos.x, y: L.signpostPos.y, label: isOcean ? '海沟探路路标' : '河岸探路界标', desc: '检视探路情报，收获见闻知识！' };
        if (Math.hypot(wx - L.fishEddy.x, wy - L.fishEddy.y) <= 38 || Math.hypot(wx - L.huntingMeadow.x, wy - L.huntingMeadow.y) <= 42 || Math.hypot(wx - L.pasturePos[0], wy - L.pasturePos[1]) <= 30) {
          return { kind: 'action', id: 'patrol_river', x: wx, y: wy, label: isOcean ? '洋流巡弋捕捞' : '巡岸渔猎牧场', desc: '沿河巡猎捕鱼，收获食源与毛皮！' };
        }
      } else {
        // 可点击移动中的商船（dispatch_ship）
        for (let i = 0; i < ((b.harbor_wharf || 0) >= 2 ? 2 : 1); i++) {
          const sh = sceneSim.ships[i];
          const p = samplePolyline(L.shipPath, sh.u);
          if (Math.hypot(wx - p.x, wy - p.y) <= 26) {
            return { kind: 'action', id: 'dispatch_ship', shipIdx: i, x: p.x, y: p.y, label: isOcean ? '催发洋流商舟' : '催发远航商船', desc: '调度商船加帆启航，立即结算一笔商贸金币！' };
          }
        }
        if ((b.harbor_wharf || 0) > 0 && Math.hypot(wx - L.wharfPos[0], wy - L.wharfPos[1]) <= 34) {
          return { kind: 'action', id: 'dispatch_ship', shipIdx: 0, x: L.wharfPos[0], y: L.wharfPos[1], label: isOcean ? '调度洋流总港' : '调度商港码头', desc: '催发商船装货启航，立即进账金币！' };
        }
        if ((b.fortress || 0) > 0 && Math.hypot(wx - L.fortressPos[0], wy - L.fortressPos[1]) <= 34) {
          return { kind: 'action', id: 'drill_fortress', x: L.fortressPos[0], y: L.fortressPos[1], label: isOcean ? '深海钢堡演武' : '要塞军团演武', desc: '校场演武，全军战力 +14%(30s)！' };
        }
        const spyP = era >= 3 ? L.provincePos : L.spyPos;
        if (spyP && Math.hypot(wx - spyP[0], wy - spyP[1]) <= 32) {
          return { kind: 'action', id: 'meet_spy', x: spyP[0], y: spyP[1], label: era >= 3 ? (isOcean ? '检阅三海省信标' : '检阅三行省界碑') : (isOcean ? '暗流密探联络' : '密探行会回报'), desc: '听取周边情报回报，立即收获知识！' };
        }
        if (Math.hypot(wx - 170, wy - 126) <= 36 || (L.campPos && Math.hypot(wx - L.campPos[0], wy - L.campPos[1]) <= 30) || (L.warehousePos && Math.hypot(wx - L.warehousePos[0], wy - L.warehousePos[1]) <= 28)) {
          return { kind: 'action', id: 'patrol_river', x: wx, y: wy, label: isOcean ? '洋流巡弋补给' : '沿岸巡查补给', desc: '巡视港区周边，收获食源与毛皮。' };
        }
      }
    }

    else if (activeZone === 'academy') {
      if ((b.observatory || 0) > 0 && Math.hypot(wx - L.observatoryPos[0], wy - (L.observatoryPos[1] - 12)) <= 34) {
        return { kind: 'action', id: 'observe_stars', x: L.observatoryPos[0], y: L.observatoryPos[1] - 10, label: isOcean ? '晶镜观潮台观测' : '观星天文台观测', desc: '调校精密镜组，科学产出 +20%(25s) 并收获知识！' };
      }
      if (Math.hypot(wx - L.printingPos[0], wy - (L.printingPos[1] - 10)) <= 34) {
        return { kind: 'action', id: (b.printing_hall || 0) > 0 ? 'press_books' : 'debate_academy', x: L.printingPos[0], y: L.printingPos[1] - 10, label: (b.printing_hall || 0) > 0 ? (isOcean ? '声纹铭印厅刊印' : '活字印书坊刊印') : (isOcean ? '声纹典藏台研读' : '抄经卷轴台研读'), desc: '整编典籍并激发学术灵感，收获科研进展！' };
      }
      if (Math.hypot(wx - L.academyPos[0], wy - (L.academyPos[1] - 10)) <= 38 || Math.hypot(wx - L.centerPos[0], wy - L.centerPos[1]) <= 34) {
        return { kind: 'action', id: 'debate_academy', x: L.academyPos[0], y: L.academyPos[1] - 10, label: isOcean ? '博物总院声纹研辩' : '帝国学院格物辩论', desc: '主持学者前沿论辩，立即收获丰厚知识！' };
      }
    }

    return null;
  }

  // =========================================================================
  // 14. 导航、点击反馈与悬浮详卡联动（emitHover → STARFIRE_TOOLTIP！）
  // =========================================================================
  function enterZone(zoneId) {
    if (!zoneId || zoneId === 'overview') { exitToOverview(); return true; }
    if (lastState && !isZoneOpen(zoneId, lastState)) {
      if (callbacks.onLockedZoneClick) callbacks.onLockedZoneClick(zoneId);
      return false;
    }
    const era = getEra(lastState, lastView);
    const ovL = getOverviewLayout(era, lastView && lastView.profile);
    const z = (ovL && ovL.zones && ovL.zones[zoneId]) || { x: 208, y: 118 };
    if (activeZone === zoneId) return true;

    if (activeZone === 'overview') {
      nav.mode = 'enter'; nav.prog = 0; nav.dur = 0.46;
      nav.fromZone = 'overview'; nav.toZone = zoneId;
      nav.zoneX = z.x; nav.zoneY = z.y;
      nav.savedCam = { u: cam.u, v: cam.v, zoom: cam.zoom };
    } else {
      if (worldCtx && subCanvas) {
        worldCtx.clearRect(0, 0, WORLD_W, WORLD_H);
        worldCtx.drawImage(subCanvas, 0, 0);
      }
      nav.mode = 'switch'; nav.prog = 0; nav.dur = 0.34;
      nav.fromZone = activeZone; nav.toZone = zoneId;
      nav.zoneX = WORLD_W * 0.5; nav.zoneY = WORLD_H * 0.5;
    }
    activeZone = zoneId;
    cam.u = WORLD_W * 0.5; cam.v = WORLD_H * 0.5; cam.zoom = 1.0;
    hoveredTarget = null; emitHover(null);
    if (callbacks.onEnterZone) callbacks.onEnterZone(zoneId);
    return true;
  }

  function exitToOverview() {
    if (activeZone === 'overview') return;
    const era = getEra(lastState, lastView);
    const ovL = getOverviewLayout(era, lastView && lastView.profile);
    const prevZ = (ovL && ovL.zones && ovL.zones[activeZone]) || { x: 208, y: 118 };
    nav.mode = 'exit'; nav.prog = 0; nav.dur = 0.42;
    nav.fromZone = activeZone; nav.toZone = 'overview';
    nav.zoneX = prevZ.x; nav.zoneY = prevZ.y;
    if (!nav.savedCam) nav.savedCam = { u: WORLD_W * 0.5, v: WORLD_H * 0.5, zoom: 1.0 };
    activeZone = 'overview';
    cam.u = nav.savedCam.u; cam.v = nav.savedCam.v; cam.zoom = nav.savedCam.zoom;
    hoveredTarget = null; emitHover(null);
    if (callbacks.onExitOverview) callbacks.onExitOverview();
  }

  function handleCanvasClick(hit) {
    if (!hit) return;
    const isOcean = !!(lastView && lastView.profile && lastView.profile.isAquatic);

    if (hit.kind === 'locked_zone') {
      if (callbacks.onLockedZoneClick) callbacks.onLockedZoneClick(hit.id, hit);
      return;
    }
    if (hit.kind === 'zone') { enterZone(hit.id); return; }

    if (hit.kind === 'raid') {
      sceneSim.raidHitFlash = 0.28;
      spawnFxBurst(activeZone, hit.x, hit.y, ['#fef08a', '#fb7185', '#ffffff'], 10);
      if (callbacks.onZoneAction) callbacks.onZoneAction(activeZone, 'repel_raid', { x: hit.x, y: hit.y });
      return;
    }
    if (hit.kind === 'villager') {
      const v = hit.villagerRef;
      v.jumpTimer = 0.45;
      spawnFxBurst(activeZone, v.x, v.y - 12, ['#fef08a', '#38bdf8', '#ffffff'], 6, { shape: 'star', vyBias: -20, grav: 24 });
      if (v.inspireCd <= 0) {
        v.inspireCd = 2.5;
        if (callbacks.onZoneAction) callbacks.onZoneAction(activeZone, 'inspire_villager', { job: v.job, x: v.x, y: v.y });
      }
      return;
    }
    if (hit.kind === 'pest') {
      sceneSim.farmPest.active = false;
      sceneSim.farmPest.cooldown = 22 + Math.random() * 10;
      spawnFxBurst('farm', hit.x, hit.y, isOcean ? ['#5eead4', '#a78bfa', '#ccfbf1'] : ['#86efac', '#fef08a', '#fb7185'], 10);
      if (callbacks.onZoneAction) callbacks.onZoneAction('farm', 'clear_pest', { x: hit.x, y: hit.y });
      return;
    }
    if (hit.kind === 'plot') {
      const ps = sceneSim.farmPlots[hit.plotIdx];
      if (ps) {
        ps.harvestFlash = 0.38;
        ps.growth = hit.ripe ? 0.14 : Math.max(0.1, ps.growth - 0.14);
      }
      spawnFxBurst('farm', hit.x, hit.y, isOcean ? ['#5eead4', '#ccfbf1', '#84cc16'] : ['#facc15', '#fef08a', '#4ade80'], hit.ripe ? 10 : 6);
      if (callbacks.onZoneAction) callbacks.onZoneAction('farm', 'harvest_crop', { plotIdx: hit.plotIdx, ripe: !!hit.ripe, x: hit.x, y: hit.y });
      return;
    }

    // 全部其余 actionId 视觉闪光与粒子反馈
    const id = hit.id;
    if (id === 'inspect_wonder') { sceneSim.wonderPulse = 1.25; spawnRipple(activeZone, hit.x, hit.y + 8, isOcean ? '#67e8f9' : '#fef08a'); spawnFxBurst(activeZone, hit.x, hit.y, ['#fef08a', '#67e8f9', '#ffffff'], 12, { shape: 'star' }); }
    else if (id === 'stoke_center') { sceneSim.centerFlash = 0.75; spawnFxBurst(activeZone, hit.x, hit.y, isOcean ? ['#5eead4', '#fef9c3'] : ['#fb923c', '#fef08a'], 10); }
    else if (id === 'craft_bench') { sceneSim.craftFlash = 0.6; spawnFxBurst(activeZone, hit.x, hit.y, ['#fde047', '#cbd5e1'], 8); }
    else if (id === 'visit_market') { sceneSim.marketFlash = 0.6; spawnFxBurst(activeZone, hit.x, hit.y, ['#fde047', '#fef9c3'], 9, { shape: 'star' }); }
    else if (id === 'collect_tax') { sceneSim.taxFlash = 0.6; spawnFxBurst(activeZone, hit.x, hit.y, ['#fde047', '#f59e0b', '#ffffff'], 10, { shape: 'star' }); }
    else if (id === 'hold_festival') { sceneSim.festivalFlash = 0.8; spawnFxBurst(activeZone, hit.x, hit.y, ['#fde047', '#fb7185', '#5eead4'], 12, { shape: 'star' }); }
    else if (id === 'tend_canal') { sceneSim.canalSplash = 0.7; spawnRipple('farm', hit.x, hit.y, '#bae6fd'); }
    else if (id === 'check_granary') { sceneSim.granaryFlash = 0.55; spawnFxBurst('farm', hit.x, hit.y, ['#fef08a', '#facc15'], 8, { shape: 'star' }); }
    else if (id === 'toggle_mill_wheel') { sceneSim.millFlash = 0.75; spawnRipple('farm', hit.x - 10, hit.y, '#38bdf8'); spawnFxBurst('farm', hit.x, hit.y, ['#38bdf8', '#bae6fd', '#ffffff'], 10); }
    else if (id === 'gather_industry') { if (typeof hit.treeIdx === 'number') sceneSim.forestTreeShake[hit.treeIdx] = 0.45; spawnFxBurst(activeZone, hit.x, hit.y, isOcean ? ['#2dd4bf', '#84cc16'] : ['#d97706', '#86efac'], 8); }
    else if (id === 'stoke_smelter') { sceneSim.smelterFlare = 0.95; spawnFxBurst(activeZone, hit.x, hit.y, isOcean ? ['#38bdf8', '#fef9c3'] : ['#fb923c', '#fef08a'], 12); }
    else if (id === 'pour_masonry') { sceneSim.masonryFlash = 0.55; spawnFxBurst(activeZone, hit.x, hit.y, ['#e2e8f0', '#94a3b8'], 9); }
    else if (id === 'mine_cliff') { sceneSim.oreFlash = 0.55; spawnFxBurst(activeZone, hit.x, hit.y, ['#cbd5e1', '#fb923c', '#fef08a'], 10); }
    else if (id === 'drill_fortress') { sceneSim.drillFlash = 0.65; spawnFxBurst(activeZone, hit.x, hit.y, ['#fb7185', '#fde047', '#ffffff'], 10, { shape: 'star' }); }
    else if (id === 'patrol_river') { sceneSim.pastureFlash = 0.5; spawnFxBurst('river', hit.x, hit.y, ['#bae6fd', '#86efac'], 9); }
    else if (id === 'dispatch_ship') {
      sceneSim.wharfFlash = 0.6;
      const sh = sceneSim.ships[hit.shipIdx || 0];
      if (sh) { sh.pause = 0; sh.boost = 3.5; }
      spawnRipple('river', hit.x, hit.y + 4, '#e0f2fe');
      spawnFxBurst('river', hit.x, hit.y, ['#fde047', '#fef9c3', '#ffffff'], 10, { shape: 'star' });
    }
    else if (id === 'meet_spy') { sceneSim.spyFlash = 0.65; spawnFxBurst('river', hit.x, hit.y, ['#99f6e4', '#fde047'], 9, { shape: 'star' }); }
    else if (id === 'observe_stars') { sceneSim.obsFlash = 0.85; spawnRipple(activeZone, hit.x, hit.y, '#7dd3fc'); spawnFxBurst(activeZone, hit.x, hit.y, ['#7dd3fc', '#e0f2fe', '#fef08a'], 12, { shape: 'star' }); }
    else if (id === 'debate_academy') { sceneSim.academyFlash = 0.65; spawnFxBurst(activeZone, hit.x, hit.y, ['#99f6e4', '#bae6fd'], 9, { shape: 'star' }); }
    else if (id === 'press_books') { sceneSim.pressFlash = 0.65; spawnFxBurst(activeZone, hit.x, hit.y, ['#fde68a', '#99f6e4'], 9, { shape: 'star' }); }

    if (callbacks.onZoneAction) callbacks.onZoneAction(activeZone, id, { x: hit.x, y: hit.y });
  }

  function emitHover(hit) {
    const key = hit ? `${hit.kind}:${hit.id}:${hit.villagerId || hit.plotIdx || hit.shipIdx || 0}` : '';
    if (key === lastHoverKey) return;
    lastHoverKey = key;
    if (displayCanvas) {
      displayCanvas.style.cursor = hit
        ? (hit.kind === 'locked_zone' ? 'help' : 'pointer')
        : (cam.zoom > 1.02 ? 'grab' : 'default');
    }
    if (callbacks.onHoverChange) {
      if (hit) {
        const isOcean = !!(lastView && lastView.profile && lastView.profile.isAquatic);
        const tagMap = isOcean ? {
          zone: '海域入口', locked_zone: '尚未开辟', raid: '紧急防卫', villager: '族人互动',
          pest: '清除藻害', plot: '潮汐藻田', action: '深海互动'
        } : {
          zone: '文明区域', locked_zone: '尚未开辟', raid: '紧急防卫', villager: '族人互动',
          pest: '除害护田', plot: '农耕地块', action: '场景互动'
        };
        const actionHint = hit.meta || (hit.kind === 'zone' ? '左键切入精细子场景 · 滚轮缩放' : '左键点击立即互动收获');
        callbacks.onHoverChange({
          title: hit.label,
          tag: hit.tag || tagMap[hit.kind] || '场景互动',
          desc: hit.desc || '',
          extra: actionHint,
          meta: actionHint
        }, pointerWorld.clientX, pointerWorld.clientY);
      } else {
        callbacks.onHoverChange(null);
      }
    }
  }

  // =========================================================================
  // 15. 15 成员对外公开接口（window.STARFIRE_CIV_SCENE）
  // =========================================================================
  function getZoneList() {
    const era = getEra(lastState, lastView);
    const ovL = getOverviewLayout(era, lastView && lastView.profile);
    return (DATA && DATA.ZONES ? DATA.ZONES : []).map(z => {
      const lz = ovL && ovL.zones && ovL.zones[z.id];
      return {
        id: z.id,
        overviewPos: lz ? [lz.x, lz.y] : z.overviewPos.slice(),
        hotspotR: lz ? (lz.r || z.hotspotR) : z.hotspotR,
        unlockTech: z.unlockTech
      };
    });
  }

  function getActiveZone() { return activeZone; }

  function spawnInteractiveHint(zoneId, text, color, wx, wy) {
    if (!text) return;
    const targetZone = zoneId || activeZone;
    if (targetZone !== activeZone && activeZone !== 'overview' && typeof wx !== 'number') return;
    let x = typeof wx === 'number' ? wx : WORLD_W * 0.5;
    let y = typeof wy === 'number' ? wy : WORLD_H * 0.44;
    if (typeof wx !== 'number') {
      if (pointerWorld.inside) { x = pointerWorld.x; y = pointerWorld.y - 10; }
      else if (activeZone === 'overview' && zoneId) {
        const ovL = getOverviewLayout(getEra(lastState, lastView), lastView && lastView.profile);
        const lz = ovL && ovL.zones && ovL.zones[zoneId];
        if (lz) { x = lz.x; y = lz.y - 14; }
      }
    }
    floatingHints.push({
      zone: activeZone,
      x: Math.max(44, Math.min(WORLD_W - 44, x)),
      y: Math.max(24, Math.min(WORLD_H - 20, y)),
      text: String(text),
      color: color || '#fef3c7',
      age: 0,
      life: 1.15
    });
    if (floatingHints.length > 24) floatingHints.shift();
  }

  function spawnInteractive(zoneId, kind) {
    if (kind === 'pest' || (zoneId === 'farm' && !kind)) {
      sceneSim.farmPest.active = true; sceneSim.farmPest.plotIdx = 0; sceneSim.farmPest.timer = 30;
    } else if (kind === 'ripe') {
      for (const p of sceneSim.farmPlots) p.growth = 1.0;
    } else if (kind === 'ship' || zoneId === 'river') {
      sceneSim.ships[0].u = 0.44; sceneSim.ships[0].pause = 4.0;
    } else if (kind === 'ore' || zoneId === 'quarry') {
      sceneSim.oreFlash = 1.2;
    } else {
      spawnInteractiveHint(zoneId, kind ? `✨ ${kind}` : '✨ 文明事件', '#fde68a');
    }
    return true;
  }

  function getDebugInfo() {
    const era = getEra(lastState, lastView);
    const activePlots = getFarmActivePlots(lastState);
    const progression = getProgressionState(lastState);
    return {
      stub: false,
      era,
      activeZone,
      navMode: nav.mode,
      eraTransitionActive: eraTrans.active,
      eraTransitionProg: eraTrans.prog,
      bgKey: lastBgKey,
      bgDedicated: lastBgDedicated,
      bgComposited: lastBgComposited,
      wildKey: lastBaseKey,
      earlyKey: lastBaseKey,
      renderedBuildingSprites: lastRenderedBuildingSprites.slice(),
      renderedActorSprites: lastRenderedActorSprites.slice(),
      seasonWeights: computeSeasonWeights(lastView),
      cam: { ...cam },
      overviewVillagerCount: overviewVillagers.length,
      subVillagerCounts: Object.fromEntries(Object.entries(subVillagers).map(([k, v]) => [k, v.length])),
      subVillagerStates: (subVillagers[activeZone] || []).map((v) => ({
        job: v.job, x: Math.round(v.x * 10) / 10, y: Math.round(v.y * 10) / 10,
        state: v.state, isWorking: v.state === 'work', isHauler: !!v.isHauler,
        workTarget: v.workTarget ? [Math.round(v.workTarget[0]), Math.round(v.workTarget[1])] : null,
        flipX: !!v.flipX, workPhase: Math.round((v.workPhase || 0) * 100) / 100
      })),
      workParticleCount: workParticles.length,
      farmActivePlots: activePlots,
      progression,
      hitTestWorld: (wx, wy) => hitTest(wx, wy)
    };
  }

  function resize() {
    if (!displayCanvas) return;
    const stageEl = displayCanvas.parentElement;
    if (!stageEl) return;
    const dpr = Math.min(3, Math.max(1, window.devicePixelRatio || 1));
    const w = Math.max(200, stageEl.clientWidth || WORLD_W);
    const h = Math.max(112, stageEl.clientHeight || WORLD_H);
    displayCanvas.width = Math.round(w * dpr);
    displayCanvas.height = Math.round(h * dpr);
    if (displayCtx) displayCtx.imageSmoothingEnabled = false;
  }

  function makeOffscreen() {
    const c = document.createElement('canvas');
    c.width = WORLD_W; c.height = WORLD_H;
    const g = c.getContext('2d');
    g.imageSmoothingEnabled = false;
    return [c, g];
  }

  function init(canvas, cbs) {
    displayCanvas = canvas;
    callbacks = cbs || {};
    if (!displayCanvas) return;
    displayCtx = displayCanvas.getContext('2d');
    displayCtx.imageSmoothingEnabled = false;

    for (let i = 0; i < PRELOAD_SPRITE_KEYS.length; i++) getImageByKey(PRELOAD_SPRITE_KEYS[i]);

    [worldCanvas, worldCtx] = makeOffscreen();
    [subCanvas, subCtx] = makeOffscreen();
    [maskCanvas, maskCtx] = makeOffscreen();
    [eraSnapCanvas, eraSnapCtx] = makeOffscreen();
    [eraNewCanvas, eraNewCtx] = makeOffscreen();
    [eraMixCanvas, eraMixCtx] = makeOffscreen();

    displayCanvas.addEventListener('pointerdown', (evt) => {
      if (evt.button !== 0 && evt.pointerType === 'mouse') return;
      dragState.active = true; dragState.moved = false;
      dragState.startX = evt.clientX; dragState.startY = evt.clientY;
      dragState.lastX = evt.clientX; dragState.lastY = evt.clientY;
    });

    displayCanvas.addEventListener('pointermove', (evt) => {
      if (dragState.active && nav.mode === 'idle') {
        const dx = evt.clientX - dragState.lastX, dy = evt.clientY - dragState.lastY;
        if (Math.hypot(evt.clientX - dragState.startX, evt.clientY - dragState.startY) > 5) dragState.moved = true;
        if (dragState.moved && cam.zoom > 1.005) {
          const rect = displayCanvas.getBoundingClientRect();
          const dpr = displayCanvas.width / Math.max(1, rect.width);
          const vt = getViewTransform();
          cam.u -= (dx * dpr) / vt.scale; cam.v -= (dy * dpr) / vt.scale;
          getViewTransform();
          dragState.lastX = evt.clientX; dragState.lastY = evt.clientY;
          return;
        }
      }
      const p = clientToWorld(evt.clientX, evt.clientY);
      pointerWorld.x = p.x; pointerWorld.y = p.y;
      pointerWorld.clientX = evt.clientX; pointerWorld.clientY = evt.clientY;
      pointerWorld.inside = true;
      hoveredTarget = nav.mode === 'idle' ? hitTest(p.x, p.y) : null;
      emitHover(hoveredTarget);
    });

    window.addEventListener('pointerup', () => { dragState.active = false; });

    displayCanvas.addEventListener('pointerleave', () => {
      pointerWorld.inside = false; hoveredTarget = null; emitHover(null);
    });

    displayCanvas.addEventListener('click', (evt) => {
      if (dragState.moved) { dragState.moved = false; return; }
      if (nav.mode !== 'idle') return;
      const p = clientToWorld(evt.clientX, evt.clientY);
      pointerWorld.x = p.x; pointerWorld.y = p.y;
      pointerWorld.clientX = evt.clientX; pointerWorld.clientY = evt.clientY;
      pointerWorld.inside = true;
      handleCanvasClick(hitTest(p.x, p.y));
    });

    displayCanvas.addEventListener('wheel', (evt) => {
      evt.preventDefault();
      if (nav.mode !== 'idle') return;
      if (activeZone !== 'overview' && evt.deltaY > 0 && cam.zoom <= 1.005) { exitToOverview(); return; }
      if (activeZone === 'overview' && evt.deltaY < 0 && cam.zoom >= cam.maxZoom - 0.01) {
        const p = clientToWorld(evt.clientX, evt.clientY);
        const hit = hitTest(p.x, p.y);
        if (hit && hit.kind === 'zone') { enterZone(hit.id); return; }
      }
      const before = clientToWorld(evt.clientX, evt.clientY);
      cam.zoom = Math.max(cam.minZoom, Math.min(cam.maxZoom, cam.zoom - evt.deltaY * 0.0014));
      if (cam.zoom > 1.01) {
        cam.u += (before.x - cam.u) * 0.12;
        cam.v += (before.y - cam.v) * 0.12;
      }
      getViewTransform();
    }, { passive: false });

    resize();
  }

  function render(nowMs, dt, state, viewData) {
    if (!worldCtx || !displayCtx || !subCtx) return;
    lastState = state;
    lastView = viewData;

    const curEra = getEra(state, viewData);
    const curOrigin = state && state.origin ? `${state.origin.speciesId}|${state.origin.habitat}` : '';
    if (lastRenderedOrigin && curOrigin === lastRenderedOrigin && lastRenderedEra > 0 && curEra > lastRenderedEra && !eraTrans.active) {
      triggerEraTransition(curEra);
    }
    lastRenderedEra = curEra;
    lastRenderedOrigin = curOrigin;

    if (activeZone !== 'overview' && !isZoneOpen(activeZone, state)) {
      activeZone = 'overview'; nav.mode = 'idle'; nav.prog = 1;
    }
    const t = nowMs * 0.001;
    const safeDt = Math.min(0.1, Math.max(0.001, dt || 0.016));
    stepSceneDynamics(safeDt, t, state, viewData);

    const cw = displayCanvas.width, ch = displayCanvas.height;
    const isOcean = !!(viewData && viewData.profile && viewData.profile.isAquatic);
    displayCtx.imageSmoothingEnabled = false;
    displayCtx.fillStyle = isOcean ? '#0a2538' : '#1e293b';
    displayCtx.fillRect(0, 0, cw, ch);

    if (nav.mode === 'idle') {
      const targetCtx = activeZone === 'overview' ? worldCtx : subCtx;
      const targetCanvas = activeZone === 'overview' ? worldCanvas : subCanvas;
      renderZoneToCanvas(targetCtx, activeZone, safeDt, t, state, viewData);
      renderFloatingHints(targetCtx, safeDt, activeZone);

      const vt = getViewTransform();
      if (eraTrans.active) {
        eraTrans.prog = Math.min(1, eraTrans.prog + safeDt / eraTrans.dur);
        const m = easeInOutQuad(eraTrans.prog);
        if (eraTrans.hasSnap && eraMixCtx && eraNewCtx) {
          eraMixCtx.clearRect(0, 0, WORLD_W, WORLD_H);
          eraMixCtx.drawImage(eraSnapCanvas, 0, 0, WORLD_W, WORLD_H);
          eraNewCtx.clearRect(0, 0, WORLD_W, WORLD_H);
          eraNewCtx.drawImage(targetCanvas, 0, 0, WORLD_W, WORLD_H);
          applyRadialBayerDissolve(eraNewCtx, m, 208, 117);
          eraMixCtx.drawImage(eraNewCanvas, 0, 0, WORLD_W, WORLD_H);
          drawEraWavefrontRing(eraMixCtx, m, eraTrans.toEra, isOcean);
          displayCtx.drawImage(eraMixCanvas, 0, 0, WORLD_W, WORLD_H, vt.ox, vt.oy, Math.round(WORLD_W * vt.scale), Math.round(WORLD_H * vt.scale));
        } else {
          displayCtx.drawImage(targetCanvas, 0, 0, WORLD_W, WORLD_H, vt.ox, vt.oy, Math.round(WORLD_W * vt.scale), Math.round(WORLD_H * vt.scale));
        }
        if (eraTrans.prog >= 1) { eraTrans.active = false; eraTrans.hasSnap = false; }
      } else {
        displayCtx.drawImage(targetCanvas, 0, 0, WORLD_W, WORLD_H, vt.ox, vt.oy, Math.round(WORLD_W * vt.scale), Math.round(WORLD_H * vt.scale));
      }
      return;
    }

    nav.prog = Math.min(1, nav.prog + safeDt / nav.dur);
    if (nav.mode === 'enter' || nav.mode === 'exit') {
      const e = nav.mode === 'enter' ? nav.prog : (1 - nav.prog);
      const sc = nav.savedCam || { u: WORLD_W * 0.5, v: WORLD_H * 0.5, zoom: 1.0 };
      const pk = easeInOutQuad(clamp01(e / 0.55));
      const zk = easeInCubic(clamp01(e / 0.78));
      const ovVt = getViewTransform({
        u: sc.u + (nav.zoneX - sc.u) * pk,
        v: sc.v + (nav.zoneY - sc.v) * pk,
        zoom: sc.zoom + (DIVE_ZOOM - sc.zoom) * zk
      });
      renderZoneToCanvas(worldCtx, 'overview', safeDt, t, state, viewData);
      displayCtx.drawImage(worldCanvas, 0, 0, WORLD_W, WORLD_H, ovVt.ox, ovVt.oy, Math.round(WORLD_W * ovVt.scale), Math.round(WORLD_H * ovVt.scale));

      const m = clamp01((e - 0.36) / 0.52);
      if (m > 0.001) {
        const subZoneId = nav.mode === 'enter' ? nav.toZone : nav.fromZone;
        renderZoneToCanvas(subCtx, subZoneId, safeDt, t, state, viewData);
        const kPos = easeOutCubic(clamp01((e - 0.36) / 0.64));
        applyRadialBayerDissolve(subCtx, m, nav.zoneX + (WORLD_W * 0.5 - nav.zoneX) * kPos, nav.zoneY + (WORLD_H * 0.5 - nav.zoneY) * kPos);
        const projX = ovVt.ox + nav.zoneX * ovVt.scale, projY = ovVt.oy + nav.zoneY * ovVt.scale;
        const dstCx = projX + (cw * 0.5 - projX) * kPos, dstCy = projY + (ch * 0.5 - projY) * kPos;
        const subScale = ovVt.baseScale * (0.54 + 0.46 * kPos);
        const dstW = Math.round(WORLD_W * subScale), dstH = Math.round(WORLD_H * subScale);
        displayCtx.drawImage(subCanvas, 0, 0, WORLD_W, WORLD_H, Math.round(dstCx - dstW * 0.5), Math.round(dstCy - dstH * 0.5), dstW, dstH);
      }
    } else if (nav.mode === 'switch') {
      const baseScale = Math.min(cw / WORLD_W, ch / WORLD_H);
      const baseW = Math.round(WORLD_W * baseScale), baseH = Math.round(WORLD_H * baseScale);
      displayCtx.drawImage(worldCanvas, 0, 0, WORLD_W, WORLD_H, Math.round((cw - baseW) * 0.5), Math.round((ch - baseH) * 0.5), baseW, baseH);
      renderZoneToCanvas(subCtx, nav.toZone, safeDt, t, state, viewData);
      const m = easeOutCubic(nav.prog);
      applyRadialBayerDissolve(subCtx, m, WORLD_W * 0.5, WORLD_H * 0.5);
      const sc = 0.90 + 0.10 * m;
      const dstW = Math.round(baseW * sc), dstH = Math.round(baseH * sc);
      displayCtx.drawImage(subCanvas, 0, 0, WORLD_W, WORLD_H, Math.round((cw - dstW) * 0.5), Math.round((ch - dstH) * 0.5), dstW, dstH);
    }

    if (nav.prog >= 1) { nav.mode = 'idle'; nav.prog = 1; }
  }

  // =========================================================================
  // 16. 轻量无侵入桥接（供第 3 层 PixiJS District 容器直连 6 大城区）
  // =========================================================================
  function setActiveZoneDirect(zoneId) {
    activeZone = zoneId || 'overview';
    nav.mode = 'idle';
    nav.prog = 1;
    cam.zoom = 1.0;
    cam.u = WORLD_W * 0.5;
    cam.v = WORLD_H * 0.5;
    hoveredTarget = null;
    lastHoverKey = '';
    emitHover(null);
    return true;
  }

  function pointerMoveWorld(wx, wy, clientX, clientY) {
    if (typeof wx !== 'number' || typeof wy !== 'number' || !isFinite(wx) || !isFinite(wy) || wx < -2 || wy < -2 || wx > WORLD_W + 2 || wy > WORLD_H + 2) {
      pointerWorld.inside = false;
      hoveredTarget = null;
      emitHover(null);
      return null;
    }
    pointerWorld.x = wx;
    pointerWorld.y = wy;
    if (typeof clientX === 'number' && isFinite(clientX)) pointerWorld.clientX = clientX;
    if (typeof clientY === 'number' && isFinite(clientY)) pointerWorld.clientY = clientY;
    pointerWorld.inside = true;
    hoveredTarget = nav.mode === 'idle' ? hitTest(wx, wy) : null;
    emitHover(hoveredTarget);
    return hoveredTarget;
  }

  function pointerClickWorld(wx, wy, clientX, clientY) {
    if (typeof wx !== 'number' || typeof wy !== 'number' || !isFinite(wx) || !isFinite(wy)) return null;
    pointerWorld.x = wx;
    pointerWorld.y = wy;
    if (typeof clientX === 'number' && isFinite(clientX)) pointerWorld.clientX = clientX;
    if (typeof clientY === 'number' && isFinite(clientY)) pointerWorld.clientY = clientY;
    pointerWorld.inside = true;
    if (nav.mode !== 'idle') return null;
    const hit = hitTest(wx, wy);
    handleCanvasClick(hit);
    return hit;
  }

  function renderSubDirect(nowMs, dt, state, viewData) {
    if (!worldCtx || !displayCtx || !subCtx) return null;
    lastState = state;
    lastView = viewData;

    const curEra = getEra(state, viewData);
    const curOrigin = state && state.origin ? `${state.origin.speciesId}|${state.origin.habitat}` : '';
    if (lastRenderedOrigin && curOrigin === lastRenderedOrigin && lastRenderedEra > 0 && curEra > lastRenderedEra && !eraTrans.active) {
      triggerEraTransition(curEra);
    }
    lastRenderedEra = curEra;
    lastRenderedOrigin = curOrigin;

    nav.mode = 'idle';
    nav.prog = 1;
    cam.zoom = 1.0;
    cam.u = WORLD_W * 0.5;
    cam.v = WORLD_H * 0.5;

    const t = nowMs * 0.001;
    const safeDt = Math.min(0.1, Math.max(0.001, dt || 0.016));
    stepSceneDynamics(safeDt, t, state, viewData);

    const targetZone = activeZone && activeZone !== 'overview' ? activeZone : 'center';
    renderZoneToCanvas(subCtx, targetZone, safeDt, t, state, viewData);
    renderFloatingHints(subCtx, safeDt, targetZone);

    const cw = displayCanvas.width || WORLD_W;
    const ch = displayCanvas.height || WORLD_H;
    const isOcean = !!(viewData && viewData.profile && viewData.profile.isAquatic);
    displayCtx.imageSmoothingEnabled = false;
    displayCtx.clearRect(0, 0, cw, ch);
    if (eraTrans.active) {
      eraTrans.prog = Math.min(1, eraTrans.prog + safeDt / eraTrans.dur);
      const m = easeInOutQuad(eraTrans.prog);
      if (eraTrans.hasSnap && eraMixCtx && eraNewCtx) {
        eraMixCtx.clearRect(0, 0, WORLD_W, WORLD_H);
        eraMixCtx.drawImage(eraSnapCanvas, 0, 0, WORLD_W, WORLD_H);
        eraNewCtx.clearRect(0, 0, WORLD_W, WORLD_H);
        eraNewCtx.drawImage(subCanvas, 0, 0, WORLD_W, WORLD_H);
        applyRadialBayerDissolve(eraNewCtx, m, 208, 117);
        eraMixCtx.drawImage(eraNewCanvas, 0, 0, WORLD_W, WORLD_H);
        drawEraWavefrontRing(eraMixCtx, m, eraTrans.toEra, isOcean);
        displayCtx.drawImage(eraMixCanvas, 0, 0, WORLD_W, WORLD_H, 0, 0, cw, ch);
      } else {
        displayCtx.drawImage(subCanvas, 0, 0, WORLD_W, WORLD_H, 0, 0, cw, ch);
      }
      if (eraTrans.prog >= 1) { eraTrans.active = false; eraTrans.hasSnap = false; }
    } else {
      displayCtx.drawImage(subCanvas, 0, 0, WORLD_W, WORLD_H, 0, 0, cw, ch);
    }
    return displayCanvas;
  }

  function getWorldCanvas() {
    return displayCanvas || subCanvas || worldCanvas || null;
  }

  window.STARFIRE_CIV_SCENE = {
    init,
    render,
    resize,
    enterZone,
    exitToOverview,
    getActiveZone,
    getZoneList,
    spawnInteractiveHint,
    spawnInteractive,
    triggerZoneReveal,
    triggerEraTransition,
    resetProgressionTracker,
    getProgressionState,
    getDebugInfo,
    CIV_LAYOUTS,
    setActiveZoneDirect,
    pointerMoveWorld,
    pointerClickWorld,
    renderSubDirect,
    getWorldCanvas
  };
})();
