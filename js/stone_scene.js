// 星火 · 第 1 时代（石器时代）416×234 像素视窗引擎 · Phase S3
// 包含：
//  - 全部 7 张石器地图（2总览 + 5子场景）已核验 .layout.json 精确坐标表 STONE_LAYOUTS
//  - 3 画布平移缩放 + 4×4 Bayer 径向像素溶解转场 SceneNav
//  - 23 物种真实精灵小人动画（陆行/飞行/游动/固着根系菌丝 + 岗位工具粒子 + 悬停/点击鼓舞）
//  - 随建筑数量动态生长的 1px 深描边像素建筑与 5 大可交互子场景
//
// 接口契约（完全向后兼容）：
//   window.STARFIRE_STONE_SCENE = {
//     init(canvas, callbacks),
//     render(nowMs, dt, state, viewData),
//     resize(),
//     enterZone(zoneId),
//     exitToOverview(),
//     getActiveZone(),
//     getZoneList(),
//     spawnInteractiveHint(zoneId, text, color, wx, wy),
//     STONE_LAYOUTS,
//     spawnInteractive(zoneId, kind),
//     getDebugInfo()
//   }
(function () {
  'use strict';

  const WORLD_W = 416;
  const WORLD_H = 234;
  const DATA = window.STARFIRE_STONE_DATA;

  // 4×4 Bayer 有序抖动矩阵（归一化 0..15/16，严格用于像素点光源、水下光束与溶解转场）
  const BAYER4 = [
    [ 0 / 16,  8 / 16,  2 / 16, 10 / 16],
    [12 / 16,  4 / 16, 14 / 16,  6 / 16],
    [ 3 / 16, 11 / 16,  1 / 16,  9 / 16],
    [15 / 16,  7 / 16, 13 / 16,  5 / 16]
  ];

  // =========================================================================
  // 1. 精确多区布局表 STONE_LAYOUTS（全部 7 张 .layout.json 已核验像素坐标）
  // =========================================================================
  const STONE_LAYOUTS = {
    map_stone_overview_land: {
      key: 'map_stone_overview_land',
      view: 'land',
      size: [416, 234],
      firePit: [208, 116],
      clearingBounds: [136, 74, 294, 168],
      zones: {
        hearth: {
          id: 'hearth', label: '篝火营地', x: 208, y: 124, r: 42,
          firePit: [208, 116], badge: [208, 146], focus: [208, 124, 1.8],
          hutSlots: [
            [158, 96], [184, 82], [244, 86], [270, 102],
            [156, 138], [262, 134], [186, 152], [232, 150]
          ],
          sundialPos: [238, 104],
          totemPos: [208, 88],
          workshopPos: [172, 124],
          kilnPos: [248, 132]
        },
        forest: {
          id: 'forest', label: '原始林地', x: 92, y: 68, r: 42,
          badge: [92, 92], focus: [92, 68, 1.8], bounds: [0, 0, 174, 106],
          timberPos: [122, 82]
        },
        farm: {
          id: 'farm', label: '沃土农田', x: 96, y: 162, r: 42,
          badge: [96, 186], focus: [96, 162, 1.8], soilBounds: [12, 142, 164, 222]
        },
        quarry: {
          id: 'quarry', label: '岩崖采石', x: 322, y: 68, r: 42,
          badge: [322, 92], focus: [322, 68, 1.8], bounds: [238, 0, 416, 98],
          oreGlints: [[336, 56], [366, 38], [364, 72]],
          minePos: [346, 58]
        },
        river: {
          id: 'river', label: '河湾猎场', x: 322, y: 164, r: 42,
          badge: [322, 188], focus: [322, 164, 1.8], bounds: [230, 126, 416, 234],
          towerPos: [286, 144],
          campPos: [302, 154]
        }
      },
      roads: {
        forest: [[208, 124], [166, 108], [134, 108], [96, 84]],
        farm:   [[208, 124], [198, 154], [166, 174], [116, 172]],
        quarry: [[208, 124], [250, 106], [288, 92],  [320, 78]],
        river:  [[208, 124], [256, 122], [298, 118], [322, 154]]
      }
    },

    map_stone_overview_ocean: {
      key: 'map_stone_overview_ocean',
      view: 'underwater',
      size: [416, 234],
      firePit: [208, 116],
      ventPit: [208, 116],
      clearingBounds: [136, 74, 294, 168],
      zones: {
        hearth: {
          id: 'hearth', label: '热泉礁穴', x: 208, y: 124, r: 42,
          firePit: [208, 116], ventPit: [208, 116], badge: [208, 146], focus: [208, 124, 1.8],
          hutSlots: [
            [160, 96], [186, 82], [244, 86], [270, 102],
            [156, 138], [262, 134], [186, 152], [232, 150]
          ],
          sundialPos: [238, 104],
          totemPos: [208, 88],
          workshopPos: [172, 124],
          kilnPos: [248, 132]
        },
        forest: {
          id: 'forest', label: '巨藻珊瑚林', x: 92, y: 68, r: 42,
          badge: [92, 92], focus: [92, 68, 1.8], bounds: [0, 0, 198, 108],
          timberPos: [122, 82]
        },
        farm: {
          id: 'farm', label: '潮汐藻贝田', x: 96, y: 162, r: 42,
          badge: [96, 186], focus: [96, 162, 1.8], soilBounds: [10, 140, 168, 222]
        },
        quarry: {
          id: 'quarry', label: '火山矿崖', x: 322, y: 68, r: 42,
          badge: [322, 92], focus: [322, 68, 1.8], bounds: [236, 0, 416, 100],
          oreGlints: [[336, 56], [366, 36], [366, 72], [380, 48]],
          minePos: [348, 56]
        },
        river: {
          id: 'river', label: '洋流海沟', x: 322, y: 164, r: 42,
          badge: [322, 188], focus: [322, 164, 1.8], bounds: [230, 128, 416, 234],
          towerPos: [286, 144],
          campPos: [302, 154]
        }
      },
      roads: {
        forest: [[208, 124], [164, 104], [126, 92],  [94, 74]],
        farm:   [[208, 124], [190, 154], [154, 168], [108, 164]],
        quarry: [[208, 124], [250, 104], [286, 88],  [320, 74]],
        river:  [[208, 124], [258, 124], [298, 124], [322, 156]]
      }
    },

    map_stone_hearth: {
      key: 'map_stone_hearth',
      view: 'land',
      size: [416, 234],
      firePit: [208, 114],
      plazaBounds: [48, 28, 344, 198],
      anvilPos: [78, 168],
      craftPos: [84, 174],
      sundialPos: [336, 54],
      monumentBase: [336, 56],
      kilnPos: [294, 152],
      shedPos: [78, 66],
      patrolRoad: [356, 186],
      hutSlots: [
        [114, 78], [164, 58], [222, 54], [268, 72],
        [84, 114], [134, 114], [284, 114], [318, 116],
        [166, 174], [256, 172]
      ],
      workerZone: [96, 60, 326, 182],
      raiderPath: [[414, 228], [376, 198], [336, 168], [296, 146], [252, 128]],
      guardPatrol: [[352, 184], [312, 168], [280, 190], [334, 200]],
      hotspots: [
        { id: 'stoke_fire',  x: 208, y: 114, r: 32, label: '添柴旺火', oceanLabel: '疏通热泉', desc: '拨旺火塘提升士气 +6%，并收集营地零散口粮', oceanDesc: '疏通海底热泉烟囱，涌出暖流提振士气 +6%，并收集周边藻贝' },
        { id: 'craft_bench', x: 84,  y: 174, r: 30, label: '石砧打磨', oceanLabel: '礁砧打磨', desc: '亲手在石砧上敲制骨石工具或整理建材', oceanDesc: '亲手在玄武礁砧与砗磲台上打磨骨礁工具或整理建材' },
        { id: 'elder_stone', x: 336, y: 54,  r: 34, label: '观晷记事', oceanLabel: '观潮刻石', desc: '在圣石祭台与日晷推演历法，收获知识灵感', oceanDesc: '在潮汐石标与议事礁台记录涨落潮与海流历法，收获潮汐记事灵感' }
      ]
    },

    map_stone_farm: {
      key: 'map_stone_farm',
      view: 'land',
      size: [416, 234],
      storagePad: { id: 'check_granary', label: '粮仓地台', oceanLabel: '冷窖基台', x: 101, y: 64, r: 28, padBounds: [69, 45, 133, 82], steps: [101, 94] },
      sluiceGate: { id: 'tend_canal', label: '引水闸门', oceanLabel: '导流引潮', x: 357, y: 116, r: 28, gateBounds: [328, 94, 386, 138] },
      cropPlots: [
        { id: 'plot_1', row: 0, col: 0, x: 153, y: 43,  w: 46, h: 53, cx: 176, cy: 70 },
        { id: 'plot_2', row: 0, col: 1, x: 207, y: 43,  w: 49, h: 53, cx: 232, cy: 70 },
        { id: 'plot_3', row: 0, col: 2, x: 262, y: 43,  w: 49, h: 53, cx: 286, cy: 70 },
        { id: 'plot_4', row: 1, col: 0, x: 62,  y: 132, w: 78, h: 59, cx: 101, cy: 162 },
        { id: 'plot_5', row: 1, col: 1, x: 148, y: 132, w: 76, h: 59, cx: 186, cy: 162 },
        { id: 'plot_6', row: 1, col: 2, x: 230, y: 132, w: 80, h: 59, cx: 270, cy: 162 }
      ],
      workerZone: [62, 104, 316, 126],
      farmBounds: [62, 43, 312, 191],
      canalBounds: [298, 0, 388, 234],
      canalPath: [[314, 0], [340, 32], [358, 66], [357, 116], [356, 152], [332, 190], [282, 234]]
    },

    map_stone_forest: {
      key: 'map_stone_forest',
      view: 'land',
      size: [416, 234],
      harvestTrees: [
        { id: 'tree_ul',  label: '古橡巨木', oceanLabel: '巨藻丛', x: 92,  y: 66, r: 34, trunkBase: [92, 96] },
        { id: 'tree_top', label: '盘根老树', oceanLabel: '珊瑚林', x: 218, y: 60, r: 34, trunkBase: [218, 92] },
        { id: 'tree_ur',  label: '松柏古林', oceanLabel: '巨藻丛', x: 344, y: 74, r: 34, trunkBase: [338, 114] }
      ],
      timberYard: { x: 148, y: 146, r: 32, padBounds: [78, 110, 212, 178] },
      lumberSlots: [[124, 152], [156, 142], [182, 152], [152, 164]],
      forageNode: { x: 306, y: 172, r: 32, logBounds: [250, 146, 358, 198] },
      wildfireSpots: [[246, 134], [218, 184], [284, 122]],
      workerZone: [128, 102, 268, 156],
      haulPath: [[268, 234], [234, 206], [198, 180], [166, 158]]
    },

    map_stone_quarry: {
      key: 'map_stone_quarry',
      view: 'land',
      size: [416, 234],
      cliffBounds: [0, 12, 416, 134],
      floorBounds: [40, 124, 396, 214],
      flintVein: { x: 84, y: 68, r: 32, veinBounds: [22, 32, 134, 96] },
      copperVein: {
        x: 222, y: 62, r: 32, veinBounds: [170, 20, 286, 90],
        oreGlints: [[224, 32], [218, 62], [254, 48], [196, 72], [274, 34]]
      },
      mineShaft: { x: 340, y: 84, r: 34, portalBase: [344, 84], ledgeBounds: [272, 76, 416, 114] },
      stonePad: { x: 96, y: 164, r: 32, padBounds: [44, 134, 150, 196] },
      stoneSlots: [[70, 154], [114, 154], [74, 178], [118, 178]],
      rockfallSpots: [[228, 156], [284, 158], [254, 184]],
      workerZone: [154, 132, 356, 202],
      haulPath: [[0, 184], [44, 204], [102, 214], [164, 206], [214, 180]]
    },

    map_stone_river: {
      key: 'map_stone_river',
      view: 'land',
      size: [416, 234],
      fishEddy: { x: 126, y: 154, r: 36, eddyBounds: [48, 112, 214, 198] },
      watchtowerPos: { x: 102, y: 46, r: 32, towerBase: [102, 46], summitBounds: [64, 24, 138, 60] },
      huntingMeadow: { x: 296, y: 98, r: 38, meadowBounds: [198, 12, 408, 176] },
      signpostPos: { x: 368, y: 194, r: 30, markerStones: [[374, 174], [396, 166], [344, 212]] },
      huntingCampPos: [360, 44],
      preySpawns: [[248, 96], [312, 76], [286, 136], [346, 78]],
      riverPath: [[0, 92], [44, 118], [96, 146], [134, 156], [174, 168], [212, 198], [248, 234]],
      workerZone: [228, 72, 344, 176],
      scoutPath: [[344, 184], [378, 204], [416, 188]]
    }
  };

  // =========================================================================
  // 2. 引擎状态、3 画布、镜头与 SceneNav 溶解转场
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
  let callbacks = {};

  let activeZone = 'overview';
  let lastState = null;
  let lastView = null;
  let lastBgKey = '';
  let lastBgDedicated = false;
  let lastBgComposited = false;
  let lastWildKey = '';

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
    mode: 'idle', // 'idle' | 'enter' | 'exit' | 'switch'
    prog: 1,
    dur: 0.50,
    fromZone: 'overview',
    toZone: 'overview',
    zoneX: 208,
    zoneY: 124,
    savedCam: { u: 208, v: 117, zoom: 1.0 }
  };

  let pointerWorld = { x: -999, y: -999, inside: false };
  let hoveredTarget = null;
  let lastHoverKey = '';

  // 图片缓存：严守零 404，仅请求 window.STARFIRE_ASSET_PATHS 中已登记的键
  const imgCache = {};
  const mapPixelCache = {}; // key -> { url, u32: Uint32Array }
  const progCanvasCache = {}; // zoneId -> { sig, canvas, ctx, imgData, u32 }
  let progScratchCanvas = null;
  let progScratchCtx = null;
  let prevProgressionFlags = {};
  let prevProgressionOrigin = '';

  const floatingHints = [];
  const fxParticles = [];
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

  // 子场景持久交互模拟状态
  const sceneSim = {
    farmPlots: STONE_LAYOUTS.map_stone_farm.cropPlots.map((p, idx) => ({
      id: p.id,
      growth: [0.96, 0.72, 0.92, 0.94, 0.62, 0.35][idx % 6],
      harvestFlash: 0,
      waterSplash: 0
    })),
    farmPest: { active: false, plotIdx: 0, timer: 0, cooldown: 14 },
    canalSplash: 0,
    granaryFlash: 0,
    forestTreeShake: [0, 0, 0],
    forestForage: { active: true, respawn: 0 },
    forestFire: { active: false, spotIdx: 0, timer: 0, cooldown: 28 },
    quarryFlintFlash: 0,
    quarryCopperFlash: 0,
    quarryRockfall: { active: false, spotIdx: 0, timer: 0, cooldown: 20 },
    riverPrey: { active: true, x: 286, y: 124, tx: 312, ty: 82, flipX: false, life: 22, cooldown: 0, moveTimer: 2 },
    riverFishJump: { active: false, t: 0, x: 126, y: 154, nextIn: 3.0 },
    hearthFireFlare: 0,
    hearthPioneerFlash: 0,
    hearthAnvilFlash: 0,
    hearthSundialFlash: 0,
    raidHitFlash: 0
  };

  const overviewVillagers = [];
  const subVillagers = { hearth: [], farm: [], forest: [], quarry: [], river: [] };
  let villagerIdSeq = 1;

  // =========================================================================
  // 3. 工具函数、图片查找与镜头变换
  // =========================================================================
  function clamp01(v) { return v < 0 ? 0 : (v > 1 ? 1 : v); }
  function easeInCubic(t) { return t * t * t; }
  function easeOutCubic(t) { return 1 - Math.pow(1 - t, 3); }
  function easeInOutQuad(t) { return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2; }

  function isZoneOpen(zoneId, state) {
    if (DATA && DATA.isZoneUnlocked) return DATA.isZoneUnlocked(zoneId, state);
    if (!zoneId || zoneId === 'overview' || zoneId === 'hearth' || zoneId === 'forest') return true;
    const techs = (state && state.techs) || {};
    if (zoneId === 'river') return !!techs.club;
    if (zoneId === 'quarry') return !!techs.bone_tools;
    if (zoneId === 'farm') return !!techs.farming;
    return false;
  }

  function getFarmActivePlots(state) {
    const techs = (state && state.techs) || {};
    const b = (state && state.buildings) || {};
    if (!techs.farming) return 0;
    return Math.min(6, 1 + (b.farm || 0));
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

  function resolveMapImage(zoneId, profile) {
    const isOcean = !!(profile && profile.isAquatic);
    const isFungi = !!(profile && profile.isFungi);
    let dedicatedKeys = [];
    let fallbackKeys = [];

    if (zoneId === 'overview') {
      dedicatedKeys = isOcean ? ['map_stone_overview_ocean'] : ['map_stone_overview_land'];
      fallbackKeys = isOcean ? ['map_ocean_den', 'map_ord_cephalopod_reef'] : (isFungi ? ['map_fungal_underworld', 'map_ceno_grassland'] : ['map_ceno_grassland']);
    } else if (zoneId === 'hearth') {
      dedicatedKeys = isOcean ? ['map_stone_hearth_ocean'] : ['map_stone_hearth'];
      fallbackKeys = isOcean ? ['map_ocean_den', 'map_stone_overview_ocean'] : ['map_stone_overview_land', 'map_ceno_grassland'];
    } else if (zoneId === 'farm') {
      dedicatedKeys = isOcean ? ['map_stone_farm_ocean'] : ['map_stone_farm'];
      fallbackKeys = isOcean ? ['map_ceno_coast', 'map_stone_overview_ocean'] : ['map_stone_farm', 'map_early_land'];
    } else if (zoneId === 'forest') {
      dedicatedKeys = isOcean ? ['map_stone_forest_ocean'] : ['map_stone_forest'];
      fallbackKeys = isOcean ? ['map_kelp_forest', 'map_stone_overview_ocean'] : ['map_meso_forest'];
    } else if (zoneId === 'quarry') {
      dedicatedKeys = isOcean ? ['map_stone_quarry_ocean'] : ['map_stone_quarry'];
      fallbackKeys = isOcean ? ['map_ep1_hadean', 'map_ocean_den'] : ['map_perm_basin'];
    } else if (zoneId === 'river') {
      dedicatedKeys = isOcean ? ['map_stone_river_ocean'] : ['map_stone_river'];
      fallbackKeys = isOcean ? ['map_ord_cephalopod_reef', 'map_ceno_coast'] : ['map_ceno_coast', 'map_sil_tidal'];
    }

    for (const k of dedicatedKeys) {
      const img = getImageByKey(k);
      if (isImgReady(img)) return { img, key: k, isDedicated: true };
    }
    for (const k of fallbackKeys) {
      const img = getImageByKey(k);
      if (isImgReady(img)) return { img, key: k, isDedicated: false };
    }
    return { img: null, key: '', isDedicated: false };
  }

  // =========================================================================
  // 3B. 4×4 Bayer 渐进地图合成器（荒野底图 *_wild + 随科技/建筑逐块揭示的建成底图）
  // =========================================================================
  function computeZoneProgression(zoneId, state) {
    const techs = (state && state.techs) || {};
    const b = (state && state.buildings) || {};
    if (zoneId === 'overview') {
      const flags = {
        fire: !!techs.fire,
        camp: !!techs.shelter && (b.housing || 0) > 0,
        river: isZoneOpen('river', state),
        quarry: isZoneOpen('quarry', state),
        farm: isZoneOpen('farm', state),
        copper: !!techs.prospecting || (b.copper_mine || 0) > 0
      };
      return {
        flags,
        sig: `fire:${flags.fire ? 1 : 0}|camp:${flags.camp ? 1 : 0}|river:${flags.river ? 1 : 0}|quarry:${flags.quarry ? 1 : 0}|farm:${flags.farm ? 1 : 0}|copper:${flags.copper ? 1 : 0}`
      };
    }
    if (zoneId === 'hearth') {
      const flags = {
        fire: !!techs.fire,
        workshop: !!techs.workshop_tech || (b.workshop || 0) > 0,
        sundial: !!techs.sundial || (b.elder_circle || 0) > 0 || (b.totem || 0) > 0,
        road: !!techs.watchtower_tech || (b.housing || 0) >= 3
      };
      return {
        flags,
        sig: `fire:${flags.fire ? 1 : 0}|workshop:${flags.workshop ? 1 : 0}|sundial:${flags.sundial ? 1 : 0}|road:${flags.road ? 1 : 0}`
      };
    }
    if (zoneId === 'farm') {
      const flags = {
        plots: getFarmActivePlots(state),
        granary: (b.granary || 0) > 0 || (b.shed || 0) > 0,
        irrigation: !!techs.irrigation_tech || (b.irrigation || 0) > 0
      };
      return {
        flags,
        sig: `plots:${flags.plots}|granary:${flags.granary ? 1 : 0}|irrigation:${flags.irrigation ? 1 : 0}`
      };
    }
    if (zoneId === 'forest') {
      const flags = {
        stone_axe: !!techs.stone_axe,
        lumber_camp: (b.lumber_camp || 0) > 0
      };
      return {
        flags,
        sig: `lumber_camp:${flags.lumber_camp ? 1 : 0}`
      };
    }
    if (zoneId === 'quarry') {
      const flags = {
        quarry_pit: (b.quarry_pit || 0) > 0,
        copper: !!techs.prospecting || (b.copper_mine || 0) > 0
      };
      return {
        flags,
        sig: `quarry_pit:${flags.quarry_pit ? 1 : 0}|copper:${flags.copper ? 1 : 0}`
      };
    }
    if (zoneId === 'river') {
      const flags = {
        watchtower: !!techs.watchtower_tech || (b.palisade || 0) > 0
      };
      return {
        flags,
        sig: `watchtower:${flags.watchtower ? 1 : 0}`
      };
    }
    return { flags: {}, sig: '' };
  }

  function getProgressionState(state) {
    const st = state || lastState || {};
    const unlockedZones = {
      hearth: isZoneOpen('hearth', st),
      forest: isZoneOpen('forest', st),
      river: isZoneOpen('river', st),
      quarry: isZoneOpen('quarry', st),
      farm: isZoneOpen('farm', st)
    };
    const zones = {};
    for (const zid of ['overview', 'hearth', 'farm', 'forest', 'quarry', 'river']) {
      zones[zid] = computeZoneProgression(zid, st);
    }
    return {
      activeZone,
      unlockedZones,
      compositorActive: lastBgComposited,
      wildKey: lastWildKey,
      zones
    };
  }

  function sdCircle(x, y, cx, cy, r) {
    return Math.hypot(x - cx, y - cy) - r;
  }

  function sdEllipse(x, y, cx, cy, rx, ry) {
    const nx = (x - cx) / rx;
    const ny = (y - cy) / ry;
    return (Math.hypot(nx, ny) - 1) * Math.min(rx, ry);
  }

  function sdRoundRect(x, y, x0, y0, x1, y1, rad) {
    const cx = (x0 + x1) * 0.5;
    const cy = (y0 + y1) * 0.5;
    const hx = Math.max(0, (x1 - x0) * 0.5 - rad);
    const hy = Math.max(0, (y1 - y0) * 0.5 - rad);
    const dx = Math.max(0, Math.abs(x - cx) - hx);
    const dy = Math.max(0, Math.abs(y - cy) - hy);
    return Math.hypot(dx, dy) - rad;
  }

  function sdCapsule(x, y, ax, ay, bx, by, r) {
    const pax = x - ax;
    const pay = y - ay;
    const bax = bx - ax;
    const bay = by - ay;
    const denom = bax * bax + bay * bay;
    const h = denom > 0 ? Math.max(0, Math.min(1, (pax * bax + pay * bay) / denom)) : 0;
    return Math.hypot(pax - bax * h, pay - bay * h) - r;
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
      const u32 = new Uint32Array(data.buffer.slice(0));
      mapPixelCache[key] = { url, u32 };
      return u32;
    } catch (_) {
      return null;
    }
  }

  function evalProgressiveMaskSdf(zoneId, x, y, flags) {
    let d = 9999;
    if (zoneId === 'overview') {
      if (flags.fire) {
        d = Math.min(d, sdCircle(x, y, 208, 116, 34));
      }
      if (flags.camp) {
        d = Math.min(d,
          sdEllipse(x, y, 208, 120, 72, 42),
          sdCapsule(x, y, 0, 118, 152, 118, 16),
          sdCapsule(x, y, 214, 0, 212, 92, 16)
        );
      }
      if (flags.river) {
        d = Math.min(d,
          sdCapsule(x, y, 226, 124, 316, 116, 15),
          sdCapsule(x, y, 316, 116, 408, 108, 14),
          sdCapsule(x, y, 246, 126, 322, 164, 24),
          sdEllipse(x, y, 322, 164, 68, 44)
        );
      }
      if (flags.quarry) {
        d = Math.min(d,
          sdCapsule(x, y, 214, 110, 294, 86, 20),
          sdEllipse(x, y, 298, 78, 46, 26)
        );
      }
      if (flags.copper) {
        d = Math.min(d, sdRoundRect(x, y, 316, 20, 404, 86, 12));
      }
      if (flags.farm) {
        d = Math.min(d,
          sdRoundRect(x, y, 4, 132, 178, 230, 14),
          sdCapsule(x, y, 164, 174, 206, 146, 18),
          sdCapsule(x, y, 206, 140, 194, 232, 14)
        );
      }
    } else if (zoneId === 'hearth') {
      if (flags.fire) {
        d = Math.min(d, sdEllipse(x, y, 208, 114, 38, 30));
      }
      if (flags.workshop) {
        d = Math.min(d, sdEllipse(x, y, 78, 176, 63, 38));
      }
      if (flags.sundial) {
        d = Math.min(d, sdEllipse(x, y, 336, 54, 56, 38));
      }
      if (flags.road) {
        d = Math.min(d, sdRoundRect(x, y, 286, 152, 416, 234, 14));
      }
    } else if (zoneId === 'farm') {
      const plots = STONE_LAYOUTS.map_stone_farm.cropPlots;
      const activeN = flags.plots || 0;
      let maxCorridorX = 0;
      for (let i = 0; i < activeN && i < plots.length; i++) {
        const p = plots[i];
        d = Math.min(d, sdRoundRect(x, y, p.x - 7, p.y - 7, p.x + p.w + 7, p.y + p.h + 7, 6));
        if (p.x + p.w + 6 > maxCorridorX) maxCorridorX = p.x + p.w + 6;
      }
      if (activeN > 0) {
        const corrEnd = flags.irrigation ? 330 : Math.max(206, maxCorridorX);
        d = Math.min(d, sdRoundRect(x, y, 0, 110, corrEnd, 120, 3));
      }
      if (flags.granary) {
        d = Math.min(d,
          sdRoundRect(x, y, 52, 32, 148, 106, 14),
          sdRoundRect(x, y, 10, 6, 154, 106, 10),
          sdRoundRect(x, y, 10, 120, 52, 224, 10),
          sdRoundRect(x, y, 14, 196, 144, 226, 8)
        );
      }
      if (flags.irrigation) {
        d = Math.min(d, sdRoundRect(x, y, 316, 86, 396, 146, 12));
      }
    } else if (zoneId === 'forest') {
      if (flags.lumber_camp) {
        d = Math.min(d,
          sdRoundRect(x, y, 70, 106, 222, 186, 16),
          sdCapsule(x, y, 168, 164, 268, 234, 24)
        );
      }
    } else if (zoneId === 'quarry') {
      if (flags.quarry_pit) {
        d = Math.min(d,
          sdRoundRect(x, y, 30, 126, 164, 206, 10),
          sdCapsule(x, y, 0, 188, 118, 212, 22),
          sdCapsule(x, y, 118, 212, 342, 184, 26)
        );
      }
      if (flags.copper) {
        d = Math.min(d, sdRoundRect(x, y, 164, 16, 294, 94, 12));
      }
    } else if (zoneId === 'river') {
      if (flags.watchtower) {
        d = Math.min(d,
          sdEllipse(x, y, 102, 42, 46, 24),
          sdRoundRect(x, y, 326, 148, 416, 234, 12)
        );
      }
    }
    return d;
  }

  function composeProgressiveMap(entry, zoneId, builtU32, wildU32, prog) {
    const out = entry.u32;
    const flags = prog.flags;
    const feather = 5.5;
    out.set(wildU32);

    // 若当前区域没有任何需要从 built 贴回的已解锁特性，直接保留纯荒野底图（O(N) 极速拷贝！）
    const hasAnyReveal = Object.values(flags).some(v => (typeof v === 'number' ? v > 0 : !!v));
    if (hasAnyReveal) {
      for (let y = 0; y < WORLD_H; y++) {
        const bRow = BAYER4[y & 3];
        const rowOff = y * WORLD_W;
        for (let x = 0; x < WORLD_W; x++) {
          const d = evalProgressiveMaskSdf(zoneId, x, y, flags);
          if (d <= 0) {
            out[rowOff + x] = builtU32[rowOff + x];
          } else if (d < feather) {
            const cov = 1 - d / feather;
            if (cov > bRow[x & 3]) {
              out[rowOff + x] = builtU32[rowOff + x];
            }
          }
        }
      }
    }
    entry.ctx.putImageData(entry.imgData, 0, 0);
  }

  function spawnBayerRevealSparkles(zoneId, cx, cy, isOcean) {
    const cols = isOcean
      ? ['#5eead4', '#ccfbf1', '#fef9c3', '#2dd4bf']
      : ['#fde047', '#fef9c3', '#fb923c', '#86efac'];
    spawnRipple(zoneId, cx, cy, isOcean ? '#99f6e4' : '#fef08a');
    spawnFxBurst(zoneId, cx, cy, cols, 14, { shape: 'star', spdMin: 16, spdSpan: 34, vyBias: -20, grav: 14, life: 0.72, spread: 12 });
    spawnFxBurst(zoneId, cx, cy, cols, 10, { shape: 'pixel', size: 2, spdMin: 10, spdSpan: 24, vyBias: -14, grav: 22, life: 0.58, spread: 16 });
  }

  function triggerZoneReveal(zoneId) {
    const profile = (lastView && lastView.profile) || {};
    const isOcean = !!profile.isAquatic;
    const ovLayout = getOverviewLayout(profile);
    const z = ovLayout && ovLayout.zones && ovLayout.zones[zoneId];
    if (z) {
      spawnBayerRevealSparkles('overview', z.x, z.y, isOcean);
    }
  }

  function resetProgressionTracker() {
    prevProgressionFlags = {};
    prevProgressionOrigin = '';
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
    const ovLayout = getOverviewLayout(profile);
    if (zoneId === 'overview') {
      if (!prev.fire && cur.fire) spawnBayerRevealSparkles('overview', ovLayout.firePit[0], ovLayout.firePit[1], isOcean);
      if (!prev.river && cur.river) spawnBayerRevealSparkles('overview', ovLayout.zones.river.x, ovLayout.zones.river.y, isOcean);
      if (!prev.quarry && cur.quarry) spawnBayerRevealSparkles('overview', ovLayout.zones.quarry.x, ovLayout.zones.quarry.y, isOcean);
      if (!prev.farm && cur.farm) spawnBayerRevealSparkles('overview', ovLayout.zones.farm.x, ovLayout.zones.farm.y, isOcean);
      if (!prev.copper && cur.copper) spawnBayerRevealSparkles('overview', 354, 52, isOcean);
    } else if (zoneId === 'hearth') {
      const L = STONE_LAYOUTS.map_stone_hearth;
      if (!prev.fire && cur.fire) spawnBayerRevealSparkles('hearth', L.firePit[0], L.firePit[1], isOcean);
      if (!prev.workshop && cur.workshop) spawnBayerRevealSparkles('hearth', L.anvilPos[0], L.anvilPos[1], isOcean);
      if (!prev.sundial && cur.sundial) spawnBayerRevealSparkles('hearth', L.sundialPos[0], L.sundialPos[1], isOcean);
      if (!prev.road && cur.road) spawnBayerRevealSparkles('hearth', L.patrolRoad[0], L.patrolRoad[1], isOcean);
    } else if (zoneId === 'farm') {
      const L = STONE_LAYOUTS.map_stone_farm;
      if ((cur.plots || 0) > (prev.plots || 0)) {
        for (let i = (prev.plots || 0); i < cur.plots && i < L.cropPlots.length; i++) {
          spawnBayerRevealSparkles('farm', L.cropPlots[i].cx, L.cropPlots[i].cy, isOcean);
        }
      }
      if (!prev.granary && cur.granary) spawnBayerRevealSparkles('farm', L.storagePad.x, L.storagePad.y, isOcean);
      if (!prev.irrigation && cur.irrigation) spawnBayerRevealSparkles('farm', L.sluiceGate.x, L.sluiceGate.y, isOcean);
    } else if (zoneId === 'forest') {
      const L = STONE_LAYOUTS.map_stone_forest;
      if (!prev.lumber_camp && cur.lumber_camp) spawnBayerRevealSparkles('forest', L.timberYard.x, L.timberYard.y, isOcean);
    } else if (zoneId === 'quarry') {
      const L = STONE_LAYOUTS.map_stone_quarry;
      if (!prev.quarry_pit && cur.quarry_pit) spawnBayerRevealSparkles('quarry', L.stonePad.x, L.stonePad.y, isOcean);
      if (!prev.copper && cur.copper) spawnBayerRevealSparkles('quarry', L.copperVein.x, L.copperVein.y, isOcean);
    } else if (zoneId === 'river') {
      const L = STONE_LAYOUTS.map_stone_river;
      if (!prev.watchtower && cur.watchtower) {
        spawnBayerRevealSparkles('river', L.watchtowerPos.x, L.watchtowerPos.y, isOcean);
        spawnBayerRevealSparkles('river', L.signpostPos.x, L.signpostPos.y, isOcean);
      }
    }
    prevProgressionFlags[zoneId] = { ...cur };
  }

  function getProgressiveMapCanvas(zoneId, state, profile, bg) {
    if (!bg || !bg.isDedicated || !isImgReady(bg.img)) {
      return { source: bg && bg.img ? bg.img : null, composited: false, wildKey: '' };
    }
    const wildKey = bg.key + '_wild';
    const wildImg = getImageByKey(wildKey);
    if (!isImgReady(wildImg)) {
      return { source: bg.img, composited: false, wildKey: '' };
    }

    const builtU32 = getImagePixels(bg.key, bg.img);
    const wildU32 = getImagePixels(wildKey, wildImg);
    if (!builtU32 || !wildU32) {
      return { source: bg.img, composited: false, wildKey: '' };
    }

    const prog = computeZoneProgression(zoneId, state);
    const builtUrl = bg.img._manifestUrl || bg.img.src || '';
    const wildUrl = wildImg._manifestUrl || wildImg.src || '';
    const fullSig = `${bg.key}@${builtUrl}|${wildKey}@${wildUrl}|${prog.sig}`;

    let entry = progCanvasCache[zoneId];
    if (!entry) {
      const c = document.createElement('canvas');
      c.width = WORLD_W;
      c.height = WORLD_H;
      const cx = c.getContext('2d');
      cx.imageSmoothingEnabled = false;
      const imgData = cx.createImageData(WORLD_W, WORLD_H);
      entry = {
        sig: '',
        canvas: c,
        ctx: cx,
        imgData,
        u32: new Uint32Array(imgData.data.buffer)
      };
      progCanvasCache[zoneId] = entry;
    }

    if (entry.sig !== fullSig) {
      composeProgressiveMap(entry, zoneId, builtU32, wildU32, prog);
      entry.sig = fullSig;
    }
    return { source: entry.canvas, composited: true, wildKey };
  }

  function getOverviewLayout(profile) {
    return (profile && profile.isAquatic)
      ? STONE_LAYOUTS.map_stone_overview_ocean
      : STONE_LAYOUTS.map_stone_overview_land;
  }

  function getSpeciesSprite(species) {
    if (!species) return null;
    const spImg = getImageByKey(species.id);
    if (isImgReady(spImg)) return spImg;
    if (species.heroSprite) {
      const fb = getImageByKey(species.heroSprite);
      if (isImgReady(fb)) return fb;
    }
    return null;
  }

  function getSpeciesLocomotion(species, profile) {
    if (!species) return (profile && profile.isAquatic) ? 'swim' : 'walk';
    if (species.sessile || species.move === 'sessile' || species.move === 'sessile_water') return 'sessile';
    if (species.move === 'fly') return 'fly';
    if (species.move === 'swim') return 'swim';
    return 'walk';
  }

  function getViewTransform(customCam) {
    const cw = (displayCanvas && displayCanvas.width) || 832;
    const ch = (displayCanvas && displayCanvas.height) || 468;
    const c = customCam || cam;
    const baseScale = Math.min(cw / WORLD_W, ch / WORLD_H);
    const scale = baseScale * c.zoom;
    const halfW = (cw * 0.5) / scale;
    const halfH = (ch * 0.5) / scale;
    let u = c.u;
    let v = c.v;
    if (!customCam) {
      u = halfW >= WORLD_W * 0.5 ? WORLD_W * 0.5 : Math.max(halfW, Math.min(WORLD_W - halfW, u));
      v = halfH >= WORLD_H * 0.5 ? WORLD_H * 0.5 : Math.max(halfH, Math.min(WORLD_H - halfH, v));
      c.u = u;
      c.v = v;
    }
    return {
      cw, ch, baseScale, scale,
      ox: Math.round(cw * 0.5 - u * scale),
      oy: Math.round(ch * 0.5 - v * scale)
    };
  }

  function clientToWorld(clientX, clientY) {
    if (!displayCanvas) return { x: -999, y: -999 };
    const rect = displayCanvas.getBoundingClientRect();
    if (!rect.width || !rect.height) return { x: -999, y: -999 };
    const dprX = displayCanvas.width / rect.width;
    const dprY = displayCanvas.height / rect.height;
    const cx = (clientX - rect.left) * dprX;
    const cy = (clientY - rect.top) * dprY;
    const vt = getViewTransform();
    return {
      x: (cx - vt.ox) / vt.scale,
      y: (cy - vt.oy) / vt.scale
    };
  }

  // =========================================================================
  // 4. 有机像素美术基元（1px 深色外描边、尖顶屋檐、圆穹顶、有机树冠、Bayer 光源）
  // =========================================================================
  function px(ctx, x, y, color, w = 1, h = 1) {
    ctx.fillStyle = color;
    ctx.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h));
  }

  function drawOutlinedRect(ctx, x, y, w, h, fill, border = '#261e15') {
    const ix = Math.round(x), iy = Math.round(y), iw = Math.round(w), ih = Math.round(h);
    ctx.fillStyle = border;
    ctx.fillRect(ix - 1, iy - 1, iw + 2, ih + 2);
    ctx.fillStyle = fill;
    ctx.fillRect(ix, iy, iw, ih);
  }

  // 有机像素椭圆（自带精确 1px 深色外描边，杜绝方块感）
  function drawPixelOval(ctx, cx, cy, rx, ry, fill, hi, shade, border = '#261e15') {
    const ix = Math.round(cx), iy = Math.round(cy);
    const irx = Math.max(2, Math.round(rx)), iry = Math.max(2, Math.round(ry));
    // 先描 1px 深色轮廓
    ctx.fillStyle = border;
    for (let dy = -iry - 1; dy <= iry + 1; dy++) {
      const span = Math.round((irx + 1) * Math.sqrt(Math.max(0, 1 - (dy * dy) / ((iry + 1.2) * (iry + 1.2)))));
      if (span >= 0) ctx.fillRect(ix - span, iy + dy, span * 2 + 1, 1);
    }
    // 平涂主色 + 左上高光 + 右下暗面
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
        const hiW = Math.max(1, Math.round(span * 1.1));
        ctx.fillStyle = hi;
        ctx.fillRect(ix - span + 1, iy + dy, hiW, 1);
      }
    }
  }

  // 阶梯尖顶/斜坡茅草屋顶（上窄下宽，1px 深描边）
  function drawPitchedRoof(ctx, cx, topY, topHalfW, botHalfW, h, colMain, colHi, colShade, border = '#261e15') {
    const ix = Math.round(cx), ty = Math.round(topY), ih = Math.max(3, Math.round(h));
    for (let r = 0; r < ih; r++) {
      const u = r / Math.max(1, ih - 1);
      const hw = Math.round(topHalfW + (botHalfW - topHalfW) * u);
      const y = ty + r;
      ctx.fillStyle = border;
      ctx.fillRect(ix - hw - 1, y, hw * 2 + 3, 1);
      if (r === 0) ctx.fillRect(ix - hw, y - 1, hw * 2 + 1, 1);
      if (r === ih - 1) ctx.fillRect(ix - hw, y + 1, hw * 2 + 1, 1);
      ctx.fillStyle = r >= ih - 2 ? colShade : colMain;
      ctx.fillRect(ix - hw, y, hw * 2 + 1, 1);
      if (r > 0 && r < ih - 2) {
        ctx.fillStyle = colHi;
        ctx.fillRect(ix - hw + 1, y, Math.max(1, Math.round(hw * 0.9)), 1);
      }
    }
  }

  // 半圆穹顶（珊瑚礁穴 / 蘑菇菌盖 / 蜂窝陶窑）
  function drawPixelDome(ctx, cx, baseY, rx, ry, colMain, colHi, colShade, border = '#261e15') {
    const ix = Math.round(cx), by = Math.round(baseY);
    const irx = Math.max(3, Math.round(rx)), iry = Math.max(3, Math.round(ry));
    for (let dy = -iry; dy <= 0; dy++) {
      const u = dy / iry;
      const hw = Math.round(irx * Math.sqrt(Math.max(0, 1 - u * u)));
      const y = by + dy;
      ctx.fillStyle = border;
      ctx.fillRect(ix - hw - 1, y, hw * 2 + 3, 1);
      if (dy === -iry) ctx.fillRect(ix - hw, y - 1, hw * 2 + 1, 1);
      ctx.fillStyle = dy > -2 ? colShade : colMain;
      ctx.fillRect(ix - hw, y, hw * 2 + 1, 1);
      if (dy < -iry * 0.35 && hw > 2) {
        ctx.fillStyle = colHi;
        ctx.fillRect(ix - hw + 1, y, Math.max(2, Math.round(hw * 0.85)), 1);
      }
    }
    ctx.fillStyle = border;
    ctx.fillRect(ix - irx, by + 1, irx * 2 + 1, 1);
  }

  function drawPixelOvalShadow(ctx, cx, cy, rx, ry) {
    const ix = Math.round(cx), iy = Math.round(cy);
    const irx = Math.max(2, Math.round(rx)), iry = Math.max(1, Math.round(ry));
    ctx.fillStyle = 'rgba(20, 16, 12, 0.34)';
    for (let dy = -iry; dy <= iry; dy++) {
      const span = Math.round(irx * Math.sqrt(Math.max(0, 1 - (dy * dy) / (iry * iry + 0.25))));
      const bRow = BAYER4[(iy + dy) & 3];
      for (let dx = -span; dx <= span; dx++) {
        const edgeDist = (dx * dx) / (span * span + 1);
        if (edgeDist < 0.62 || bRow[(ix + dx) & 3] < 0.5) {
          ctx.fillRect(ix + dx, iy + dy, 1, 1);
        }
      }
    }
  }

  // 纯 4×4 Bayer 有序棋盘格点光源（绝不画模糊半透明圆斑，完整保留 1px 深色描边！）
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
        if (falloff > bRow[pxX & 3] + 0.1) {
          ctx.fillRect(pxX, py, 1, 1);
        }
      }
    }
  }

  function drawBayerSunbeams(ctx, t, intensity = 0.28) {
    const beams = [[58, 22, 120, 0.4], [174, 28, 138, 1.8], [308, 24, 125, 3.1]];
    ctx.fillStyle = 'rgba(204, 251, 241, 0.36)';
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
          if (vFade * hFade > bRow[x & 3] + 0.08) {
            ctx.fillRect(x, y, 1, 1);
          }
        }
      }
    }
  }

  function drawCrispSpritePx(ctx, img, cx, cy, w, h, flipX = false, alpha = 1) {
    if (!isImgReady(img)) return;
    const dw = Math.max(4, Math.round(w));
    const dh = Math.max(4, Math.round(h));
    ctx.save();
    if (alpha < 1) ctx.globalAlpha = alpha;
    ctx.imageSmoothingEnabled = false;
    if (flipX) {
      ctx.translate(Math.round(cx), Math.round(cy - dh * 0.5));
      ctx.scale(-1, 1);
      ctx.drawImage(img, -Math.round(dw * 0.5), 0, dw, dh);
    } else {
      ctx.drawImage(img, Math.round(cx - dw * 0.5), Math.round(cy - dh * 0.5), dw, dh);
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
    const bx = Math.max(2, Math.min(WORLD_W - bw - 2, Math.round(cx - bw / 2)));
    const by = Math.max(2, Math.min(WORLD_H - bh - 2, Math.round(cy - bh / 2)));

    ctx.fillStyle = '#261e15';
    ctx.fillRect(bx - 1, by - 1, bw + 2, bh + 2);
    ctx.fillStyle = o.border || '#92400e';
    ctx.fillRect(bx, by, bw, bh);
    ctx.fillStyle = o.bg || '#fffbeb';
    ctx.fillRect(bx + 1, by + 1, bw - 2, bh - 2);

    ctx.fillStyle = o.fg || '#261e15';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, bx + bw * 0.5, by + bh * 0.5 + 0.5);
    ctx.restore();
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
    if (fxParticles.length > 180) fxParticles.splice(0, fxParticles.length - 180);
  }

  function spawnRipple(zoneId, x, y, color = '#e0f2fe') {
    fxParticles.push({
      zone: zoneId || activeZone,
      x, y, vx: 0, vy: 0, grav: 0,
      color, size: 3, shape: 'ring', age: 0, life: 0.72
    });
  }

  function updateAndRenderFxParticles(ctx, dt, zoneId) {
    for (let i = fxParticles.length - 1; i >= 0; i--) {
      const p = fxParticles[i];
      p.age += dt;
      if (p.age >= p.life) {
        fxParticles.splice(i, 1);
        continue;
      }
      if (p.zone !== zoneId) continue;
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      p.vy += p.grav * dt;

      const prog = p.age / p.life;
      if (p.shape === 'ring') {
        const rx = Math.round(3 + prog * 14);
        const ry = Math.round(1.5 + prog * 6);
        ctx.fillStyle = p.color;
        for (let a = 0; a < 16; a++) {
          const ang = (a / 16) * Math.PI * 2;
          if (prog > 0.65 && (a & 1)) continue;
          ctx.fillRect(Math.round(p.x + Math.cos(ang) * rx), Math.round(p.y + Math.sin(ang) * ry), 1, 1);
        }
      } else if (p.shape === 'star') {
        const ix = Math.round(p.x), iy = Math.round(p.y);
        ctx.fillStyle = '#261e15';
        ctx.fillRect(ix - 1, iy - 1, 3, 3);
        ctx.fillStyle = p.color;
        ctx.fillRect(ix, iy - 1, 1, 3);
        ctx.fillRect(ix - 1, iy, 3, 1);
      } else if (p.shape === 'bubble') {
        const ix = Math.round(p.x), iy = Math.round(p.y);
        ctx.fillStyle = '#0f766e';
        ctx.fillRect(ix - 1, iy - 1, 3, 3);
        ctx.fillStyle = p.color;
        ctx.fillRect(ix, iy, 1, 1);
      } else {
        const ix = Math.round(p.x), iy = Math.round(p.y);
        if (p.size >= 2) {
          ctx.fillStyle = '#261e15';
          ctx.fillRect(ix - 1, iy - 1, p.size + 1, p.size + 1);
        }
        ctx.fillStyle = p.color;
        ctx.fillRect(ix, iy, p.size, p.size);
      }
    }
  }

  // =========================================================================
  // 5. 有机轮廓动态建筑与地标像素绘制库（1px 深色描边、完美贴合手绘底图）
  // =========================================================================
  function drawPixelShelter(ctx, x, y, profile, isNight, scale = 1) {
    const ix = Math.round(x);
    const iy = Math.round(y);
    const s = scale;
    drawPixelOvalShadow(ctx, ix, iy + Math.round(5 * s), Math.round(10 * s), Math.round(3.5 * s));

    if (profile && profile.isAquatic) {
      // 珊瑚圆穹礁穴
      drawPixelDome(ctx, ix, iy + Math.round(4 * s), Math.round(9 * s), Math.round(10 * s), '#0f766e', '#5eead4', '#115e59', '#102a30');
      px(ctx, ix - Math.round(3 * s), iy - Math.round(1 * s), '#102a30', Math.round(6 * s), Math.round(5 * s));
      px(ctx, ix - Math.round(2 * s), iy, isNight ? '#5eead4' : '#082026', Math.round(4 * s), Math.round(4 * s));
      if (isNight) drawBayerPixelLight(ctx, ix, iy + 1, Math.round(13 * s), 'rgba(94,234,212,0.58)', 0.48);
    } else if (profile && profile.isFungi) {
      // 菌盖穹顶巢室
      drawOutlinedRect(ctx, ix - Math.round(4 * s), iy - Math.round(2 * s), Math.round(8 * s), Math.round(6 * s), '#fef3c7', '#291509');
      drawPixelDome(ctx, ix, iy - Math.round(1 * s), Math.round(10 * s), Math.round(8 * s), '#d97706', '#fbbf24', '#92400e', '#291509');
      px(ctx, ix - Math.round(4 * s), iy - Math.round(5 * s), '#fef9c3', 2, 2);
      px(ctx, ix + Math.round(2 * s), iy - Math.round(4 * s), '#fef9c3', 2, 2);
      px(ctx, ix - Math.round(2 * s), iy + 1, isNight ? '#fde047' : '#3f220d', Math.round(4 * s), Math.round(3 * s));
      if (isNight) drawBayerPixelLight(ctx, ix, iy - 2, Math.round(13 * s), 'rgba(253,224,71,0.52)', 0.44);
    } else if (profile && profile.isPlant) {
      // 活木圆冠棚屋
      drawOutlinedRect(ctx, ix - Math.round(5 * s), iy - Math.round(1 * s), Math.round(10 * s), Math.round(5 * s), '#78350f', '#1c1917');
      drawPixelOval(ctx, ix - Math.round(4 * s), iy - Math.round(5 * s), Math.round(6 * s), Math.round(5 * s), '#15803d', '#4ade80', '#166534', '#052e16');
      drawPixelOval(ctx, ix + Math.round(4 * s), iy - Math.round(5 * s), Math.round(6 * s), Math.round(5 * s), '#15803d', '#4ade80', '#166534', '#052e16');
      drawPixelOval(ctx, ix, iy - Math.round(7 * s), Math.round(7 * s), Math.round(5 * s), '#22c55e', '#86efac', '#15803d', '#052e16');
      px(ctx, ix - Math.round(2 * s), iy, isNight ? '#bef264' : '#1c1917', Math.round(4 * s), Math.round(4 * s));
    } else if (profile && profile.isAvian) {
      // 编枝高脚圆巢屋
      px(ctx, ix - Math.round(5 * s), iy + 1, '#261e15', 2, Math.round(5 * s));
      px(ctx, ix + Math.round(3 * s), iy + 1, '#261e15', 2, Math.round(5 * s));
      drawPixelOval(ctx, ix, iy - Math.round(1 * s), Math.round(8 * s), Math.round(4 * s), '#92400e', '#d97706', '#78350f', '#261e15');
      drawPitchedRoof(ctx, ix, iy - Math.round(9 * s), Math.round(2 * s), Math.round(9 * s), Math.round(6 * s), '#b45309', '#f59e0b', '#78350f', '#261e15');
      px(ctx, ix - Math.round(2 * s), iy - Math.round(2 * s), isNight ? '#fde047' : '#261e15', Math.round(4 * s), Math.round(3 * s));
    } else {
      // 尖顶草棚（阶梯式圆锥茅草屋檐 + 木框门洞 + 夜间暖窗光）
      drawOutlinedRect(ctx, ix - Math.round(6 * s), iy - Math.round(2 * s), Math.round(12 * s), Math.round(6 * s), '#854d0e', '#261e15');
      px(ctx, ix - Math.round(5 * s), iy - Math.round(1 * s), '#a16207', Math.round(5 * s), Math.round(4 * s));
      drawPitchedRoof(ctx, ix, iy - Math.round(10 * s), Math.round(1 * s), Math.round(9 * s), Math.round(8 * s), '#d97706', '#fbbf24', '#92400e', '#261e15');
      px(ctx, ix - Math.round(2 * s), iy, isNight ? '#fbbf24' : '#261e15', Math.round(4 * s), Math.round(4 * s));
      if (isNight) drawBayerPixelLight(ctx, ix, iy + 1, Math.round(12 * s), 'rgba(251,191,36,0.55)', 0.45);
    }
  }

  // 篝火（陆地）/ 海底热泉烟囱（水栖：分层玄武岩与矿质环、青金热泉核心、4×4 Bayer 光晕与持续上升气泡）
  function drawHearthFire(ctx, x, y, t, hasFire, isOcean, isNight, stoked, large = false, hasPaintedRing = true) {
    const ix = Math.round(x);
    const iy = Math.round(y);
    const sc = large ? 1.4 : 1.0;

    if (isOcean) {
      // 严禁水下画火焰/柴堆/烟雾！海底热泉烟囱：分层玄武岩与矿质环 + 青金地热核心 + 4×4 Bayer 光晕 + 持续上升气泡
      const boost = (stoked ? 1.32 : 1.0) + Math.min(0.45, sceneSim.hearthFireFlare * 0.45);
      const pulse = Math.sin(t * 4.2) * 0.5 + 0.5;
      const mouthY = hasPaintedRing ? (iy - Math.round(4.5 * sc)) : (iy - Math.round(9 * sc));

      // 1. 若已研究「引热泉取暖」，先铺开 4×4 Bayer 青金热泉光晕（暗海夜晚更耀眼）
      if (hasFire) {
        const glowR = Math.round((isNight ? 58 : 34) * sc * boost);
        drawBayerPixelLight(
          ctx, ix, mouthY, glowR,
          isNight ? 'rgba(45, 212, 191, 0.72)' : 'rgba(94, 234, 212, 0.46)',
          isNight ? 0.72 : 0.44
        );
        drawBayerPixelLight(
          ctx, ix, mouthY - Math.round(1 * sc), Math.round(glowR * 0.52),
          isNight ? 'rgba(253, 230, 138, 0.54)' : 'rgba(254, 249, 195, 0.38)',
          isNight ? 0.56 : 0.36
        );
      }

      if (!hasPaintedRing) {
        // 回退海洋底图：程序化绘制完整分层暗玄武岩 + 浅青矿质结壳环烟囱
        drawPixelOvalShadow(ctx, ix, iy + Math.round(6 * sc), Math.round(16 * sc), Math.round(6 * sc));
        drawPixelOval(ctx, ix, iy + Math.round(2 * sc), Math.round(15 * sc), Math.round(6 * sc), '#243b46', '#4a6b78', '#152730', '#0a161d');
        drawPixelDome(ctx, ix, iy + Math.round(2 * sc), Math.round(10 * sc), Math.round(9 * sc), '#294450', '#587d8c', '#162b34', '#0a161d');
        px(ctx, ix - Math.round(7 * sc), iy - Math.round(1 * sc), '#0f766e', Math.round(14 * sc), Math.max(1, Math.round(2 * sc)));
        px(ctx, ix - Math.round(5 * sc), iy - Math.round(1 * sc), '#5eead4', Math.round(4 * sc), 1);
        drawPixelDome(ctx, ix, iy - Math.round(4 * sc), Math.round(7 * sc), Math.round(6 * sc), '#1e424a', '#4db6ac', '#112930', '#0a161d');
        drawPixelOval(ctx, ix, iy - Math.round(8 * sc), Math.round(5 * sc), Math.round(2.4 * sc), '#14585c', '#99f6e4', '#0d363a', '#0a161d');
      }

      // 2. 热泉喷口核心（未解锁时微弱休眠；解锁后呈现青金地热矿液辉光）
      if (hasFire) {
        if (hasPaintedRing) {
          // 精准嵌入底图手绘玄武岩热泉口内腔的青金地热辉光
          drawPixelOval(ctx, ix, mouthY, Math.round(6.5 * sc), Math.round(2.6 * sc), '#0d9488', '#5eead4', '#115e59', '#0a161d');
          const coreW = Math.max(4, Math.round((stoked ? 9 : 7) * sc));
          const coreH = Math.max(2, Math.round(2.4 * sc));
          px(ctx, ix - Math.floor(coreW / 2), mouthY - 1, '#5eead4', coreW, coreH);
          px(ctx, ix - Math.floor(coreW / 2) + 1, mouthY - 1, pulse > 0.45 ? '#fef9c3' : '#fde68a', Math.max(2, coreW - 2), Math.max(1, coreH - 1));
          if (stoked || pulse > 0.65) {
            px(ctx, ix - Math.round(4 * sc), mouthY + Math.round(2 * sc), '#5eead4', 2, 1);
            px(ctx, ix + Math.round(3 * sc), mouthY + Math.round(3 * sc), '#99f6e4', 2, 1);
          }
        } else {
          const coreW = Math.max(3, Math.round(6 * sc));
          const coreH = Math.max(2, Math.round(2.5 * sc));
          px(ctx, ix - Math.floor(coreW / 2), mouthY, '#2dd4bf', coreW, coreH);
          px(ctx, ix - Math.floor(coreW / 2) + 1, mouthY, pulse > 0.45 ? '#fef9c3' : '#fde68a', Math.max(2, coreW - 2), Math.max(1, coreH - 1));
          px(ctx, ix + Math.round(2 * sc), iy - Math.round(5 * sc), '#5eead4', 1, Math.max(2, Math.round(3 * sc)));
          px(ctx, ix - Math.round(3 * sc), iy - Math.round(3 * sc), '#99f6e4', 1, Math.max(2, Math.round(2 * sc)));
        }
      } else {
        if (!hasPaintedRing) {
          px(ctx, ix - Math.round(2 * sc), mouthY, '#081720', Math.round(4 * sc), Math.max(2, Math.round(2 * sc)));
        }
        px(ctx, ix - Math.round(1.5 * sc), mouthY, '#14b8a6', Math.round(3 * sc), 1);
      }

      // 3. 持续上升的 1–2px 淡青/珍珠气泡柱与暖热微光粒
      const bubbleCount = hasFire ? (stoked ? 10 : 8) : 3;
      const maxRise = Math.round((hasFire ? (stoked ? 34 : 26) : 14) * sc);
      for (let i = 0; i < bubbleCount; i++) {
        const phase = (t * (hasFire ? 0.95 : 0.45) + i / bubbleCount) % 1;
        const bx = ix + Math.round(Math.sin(t * 2.8 + i * 2.1) * (2.5 + phase * 5.0) * sc);
        const by = mouthY - Math.round(2 * sc + phase * maxRise);
        const isBig = (i % 3 === 0) && hasFire && phase < 0.85;
        if (isBig) {
          px(ctx, bx - 1, by - 1, '#0d4a52', 3, 3);
          px(ctx, bx, by, (i % 2 === 0) ? '#e0f2fe' : '#ccfbf1', 2, 2);
          px(ctx, bx, by, '#ffffff', 1, 1);
        } else {
          px(ctx, bx, by, (i % 2 === 0) ? '#ccfbf1' : '#fef9c3', 1, 1);
        }
      }
      if (hasFire) {
        // 上升青金地热微闪点
        for (let k = 0; k < 4; k++) {
          const sp = (t * 1.35 + k * 0.25) % 1;
          const sx = ix + Math.round(Math.cos(t * 3.6 + k * 2.1) * 6 * sc);
          const sy = mouthY - Math.round(3 * sc + sp * 20 * sc);
          px(ctx, sx, sy, k % 2 === 1 ? '#fde68a' : '#5eead4', 1, 1);
        }
      }
      return;
    }

    if (!hasPaintedRing) {
      drawPixelOvalShadow(ctx, ix, iy + 5, Math.round(11 * sc), Math.round(4 * sc));
      drawPixelOval(ctx, ix, iy + 2, Math.round(9 * sc), Math.round(4 * sc), '#78716c', '#a8a29e', '#44403c', '#261e15');
      px(ctx, ix - Math.round(5 * sc), iy + 1, '#292524', Math.round(10 * sc), Math.round(3 * sc));
    }

    if (!hasFire) return;
    const flick = Math.sin(t * 10.5) * 1.5;
    const flick2 = Math.cos(t * 14.2);
    const boost = (stoked ? 1.28 : 1.0) + Math.min(0.45, sceneSim.hearthFireFlare * 0.45);
    const glowR = Math.round((isNight ? 54 : 30) * sc * boost);

    drawBayerPixelLight(ctx, ix, iy - 4, glowR, isNight ? 'rgba(251, 191, 36, 0.78)' : 'rgba(251, 191, 36, 0.48)', isNight ? 0.78 : 0.46);
    const fh = Math.round((8 + (stoked ? 2 : 0)) * sc);
    drawPitchedRoof(ctx, ix, iy - fh, 1, Math.round(5 * sc), fh, '#ea580c', '#facc15', '#c2410c', '#431407');
    px(ctx, ix - Math.round(2 * sc), iy - Math.round(fh * 0.75) + Math.round(flick * 0.7), '#fef08a', Math.round(4 * sc), Math.round(fh * 0.55));
    px(ctx, ix - Math.round(1 * sc), iy - Math.round(fh * 0.45), '#ffffff', Math.round(2 * sc), Math.round(fh * 0.35));
    // 飘升小火星与炊烟
    const emY = iy - Math.round(11 * sc + ((t * 14) % 14));
    px(ctx, ix + Math.round(Math.sin(t * 5) * 4), emY, '#fef08a', 1, 1);
    if (flick2 > 0) px(ctx, ix - Math.round(flick2 * 5), emY - 3, '#fb923c', 1, 1);
    const smY = iy - Math.round(15 * sc + ((t * 9) % 18));
    px(ctx, ix + Math.round(Math.sin(t * 1.8) * 3), smY, 'rgba(226, 232, 240, 0.62)', 2, 2);
  }

  // 海底专属建筑基元：捆扎巨藻束（压浅色海石，替代陆地木堆）
  function drawOceanKelpBundle(ctx, x, y, scale = 1) {
    const ix = Math.round(x), iy = Math.round(y), s = scale;
    drawPixelOvalShadow(ctx, ix, iy + Math.round(4 * s), Math.round(10 * s), Math.round(3 * s));
    // 底层深橄榄绿巨藻束
    drawOutlinedRect(ctx, ix - Math.round(9 * s), iy - Math.round(2 * s), Math.round(18 * s), Math.round(5 * s), '#365314', '#142614');
    px(ctx, ix - Math.round(8 * s), iy - Math.round(1 * s), '#4d7c0f', Math.round(16 * s), Math.max(1, Math.round(2 * s)));
    px(ctx, ix - Math.round(7 * s), iy - Math.round(1 * s), '#84cc16', Math.round(5 * s), 1);
    // 露出两端的藻叶卷梢
    px(ctx, ix - Math.round(11 * s), iy - Math.round(1 * s), '#4d7c0f', Math.round(2 * s), Math.round(3 * s));
    px(ctx, ix + Math.round(9 * s), iy, '#65a30d', Math.round(2 * s), Math.round(2 * s));
    // 上层叠放藻束
    if (s >= 0.85) {
      drawOutlinedRect(ctx, ix - Math.round(7 * s), iy - Math.round(6 * s), Math.round(14 * s), Math.round(4 * s), '#4d7c0f', '#142614');
      px(ctx, ix - Math.round(6 * s), iy - Math.round(5 * s), '#84cc16', Math.round(10 * s), 1);
    }
    // 淡青海藻索捆扎带
    px(ctx, ix - Math.round(4 * s), iy - Math.round((s >= 0.85 ? 6 : 2) * s), '#99f6e4', 1, Math.round((s >= 0.85 ? 9 : 5) * s));
    px(ctx, ix + Math.round(3 * s), iy - Math.round((s >= 0.85 ? 6 : 2) * s), '#99f6e4', 1, Math.round((s >= 0.85 ? 9 : 5) * s));
    // 压在藻束上的浅灰白海石（防止巨藻浮走）
    drawPixelOval(ctx, ix, iy - Math.round((s >= 0.85 ? 6 : 2) * s), Math.max(2, Math.round(3 * s)), Math.max(1, Math.round(2 * s)), '#94a3b8', '#e2e8f0', '#64748b', '#1e293b');
  }

  // 海底专属建筑基元：棘刺珊瑚玄武岩哨戒尖塔 + 发光珍珠灯标（替代木栅哨塔）
  function drawOceanReefTower(ctx, x, y, t, isNight, scale = 1) {
    const ix = Math.round(x), iy = Math.round(y), s = scale;
    const pulse = Math.sin(t * 3.8) * 0.5 + 0.5;
    drawPixelOvalShadow(ctx, ix, iy + Math.round(10 * s), Math.round(20 * s), Math.round(5 * s));

    // 左右刻刺珊瑚礁防线（无棕木桩！）
    const spikeXs = [-16, -11, 11, 16];
    for (let i = 0; i < spikeXs.length; i++) {
      const sx = ix + Math.round(spikeXs[i] * s);
      const sh = Math.round((8 + (i % 2) * 3) * s);
      drawPitchedRoof(ctx, sx, iy + Math.round(4 * s) - sh, 1, Math.max(2, Math.round(3 * s)), sh, '#0f766e', '#5eead4', '#134e4a', '#0a161d');
      px(ctx, sx, iy + Math.round(4 * s) - sh, '#ccfbf1', 1, Math.max(1, Math.round(2 * s)));
    }

    // 中央暗玄武岩+珊瑚哨戒尖塔主体
    drawPixelDome(ctx, ix, iy + Math.round(6 * s), Math.round(9 * s), Math.round(7 * s), '#243b46', '#4a6b78', '#14242c', '#0a161d');
    drawPitchedRoof(ctx, ix, iy - Math.round(17 * s), Math.max(2, Math.round(3 * s)), Math.round(8 * s), Math.round(21 * s), '#1e3a46', '#476b78', '#122630', '#0a161d');
    // 珊瑚纹肋与瞭望暗槽
    px(ctx, ix - Math.round(3 * s), iy - Math.round(8 * s), '#081820', Math.round(6 * s), Math.max(2, Math.round(3 * s)));
    px(ctx, ix - Math.round(4 * s), iy - Math.round(2 * s), '#14b8a6', Math.round(8 * s), Math.max(1, Math.round(2 * s)));
    // 顶部珊瑚托架与发光生物珍珠灯标
    const py = iy - Math.round(20 * s);
    px(ctx, ix - Math.round(3 * s), py + 1, '#0f766e', Math.round(6 * s), Math.max(2, Math.round(2 * s)));
    drawPixelOval(ctx, ix, py - Math.round(1 * s), Math.max(2, Math.round(3.2 * s)), Math.max(2, Math.round(3.2 * s)), '#5eead4', '#ffffff', '#0d9488', '#0a161d');
    if (pulse > 0.35) px(ctx, ix, py - Math.round(1 * s), '#fef9c3', 1, 1);

    const glowR = Math.round((isNight ? 26 : 16) * s);
    drawBayerPixelLight(ctx, ix, py - 1, glowR, isNight ? 'rgba(94, 234, 212, 0.72)' : 'rgba(94, 234, 212, 0.42)', isNight ? 0.62 : 0.36);
  }

  // 海底专属建筑基元：珊瑚拱顶海藻网渔猎站（替代木制渔猎营棚）
  function drawOceanFishingPavilion(ctx, x, y, scale = 1) {
    const ix = Math.round(x), iy = Math.round(y), s = scale;
    drawPixelOvalShadow(ctx, ix, iy + Math.round(6 * s), Math.round(14 * s), Math.round(4 * s));
    drawPixelDome(ctx, ix, iy + Math.round(4 * s), Math.round(12 * s), Math.round(11 * s), '#0f766e', '#5eead4', '#134e4a', '#0a161d');
    px(ctx, ix - Math.round(5 * s), iy - Math.round(1 * s), '#081c24', Math.round(10 * s), Math.round(5 * s));
    // 垂挂的海藻渔网与珍珠贝浮标
    px(ctx, ix - Math.round(9 * s), iy - Math.round(2 * s), '#65a30d', Math.round(4 * s), 1);
    px(ctx, ix - Math.round(8 * s), iy, '#4d7c0f', Math.round(3 * s), Math.round(3 * s));
    px(ctx, ix + Math.round(6 * s), iy - Math.round(2 * s), '#fef9c3', 2, 2);
    px(ctx, ix - Math.round(8 * s), iy - Math.round(4 * s), '#fef9c3', 2, 2);
  }

  // 海底专属建筑基元：火山玄武岩矿洞拱门 + 生物发光矿晶（替代木框矿井）
  function drawOceanBasaltMineArch(ctx, x, y, t, isNight, scale = 1) {
    const ix = Math.round(x), iy = Math.round(y), s = scale;
    drawPixelOvalShadow(ctx, ix, iy + Math.round(4 * s), Math.round(19 * s), Math.round(5 * s));
    // 暗玄武岩矿洞拱门
    drawPixelDome(ctx, ix, iy + Math.round(2 * s), Math.round(18 * s), Math.round(24 * s), '#243b46', '#4a6b78', '#14242c', '#0a161d');
    // 深幽火山岩洞口
    drawPixelDome(ctx, ix, iy + Math.round(2 * s), Math.round(11 * s), Math.round(16 * s), '#071219', '#0e222e', '#040b10', '#0a161d');
    // 拱顶楔石纹
    px(ctx, ix - Math.round(3 * s), iy - Math.round(18 * s), '#64748b', Math.round(6 * s), Math.max(2, Math.round(3 * s)));
    px(ctx, ix - Math.round(14 * s), iy - Math.round(8 * s), '#334155', Math.round(3 * s), Math.round(8 * s));
    px(ctx, ix + Math.round(11 * s), iy - Math.round(8 * s), '#334155', Math.round(3 * s), Math.round(8 * s));

    // 洞口两侧发光青绿矿晶簇
    const gl = Math.sin(t * 4.5) > 0 ? '#ccfbf1' : '#5eead4';
    const drawCrystal = (cx, cy, h) => {
      drawPitchedRoof(ctx, cx, cy - h, 1, Math.max(2, Math.round(3 * s)), h, '#0d9488', gl, '#115e59', '#081820');
      px(ctx, cx, cy - h + 1, '#fef9c3', 1, Math.max(1, Math.round(2 * s)));
    };
    drawCrystal(ix - Math.round(15 * s), iy + Math.round(1 * s), Math.round(9 * s));
    drawCrystal(ix + Math.round(15 * s), iy + Math.round(1 * s), Math.round(10 * s));
    drawCrystal(ix + Math.round(12 * s), iy + Math.round(2 * s), Math.round(6 * s));

    drawBayerPixelLight(
      ctx, ix + Math.round(14 * s), iy - Math.round(4 * s),
      Math.round((isNight ? 24 : 18) * s), 'rgba(45, 212, 191, 0.62)', isNight ? 0.56 : 0.44
    );
    drawBayerPixelLight(
      ctx, ix - Math.round(14 * s), iy - Math.round(3 * s),
      Math.round((isNight ? 20 : 14) * s), 'rgba(94, 234, 212, 0.52)', isNight ? 0.48 : 0.36
    );
  }

  // 海底专属建筑基元：冷流储鲜穹顶窖（珊瑚+玄武岩，总览与藻田复用）
  function drawOceanColdVault(ctx, x, y, count, isNight, flash, scale = 1) {
    const ix = Math.round(x), iy = Math.round(y), s = scale;
    drawPixelOvalShadow(ctx, ix, iy + Math.round(10 * s), Math.round(20 * s), Math.round(5 * s));
    // 玄武岩底环
    drawPixelOval(ctx, ix, iy + Math.round(7 * s), Math.round(18 * s), Math.round(5 * s), '#243b46', '#4a6b78', '#14242c', '#0a161d');
    // 青碧珊瑚冷流穹顶
    drawPixelDome(ctx, ix, iy + Math.round(7 * s), Math.round(16 * s), Math.round(15 * s), '#0f766e', '#5eead4', '#115e59', '#0a161d');
    // 顶部冷流循环通风栅与珍珠封门
    px(ctx, ix - Math.round(5 * s), iy - Math.round(4 * s), '#082026', Math.round(10 * s), Math.max(1, Math.round(2 * s)));
    px(ctx, ix - Math.round(4 * s), iy - Math.round(4 * s), '#99f6e4', Math.round(3 * s), 1);
    px(ctx, ix + Math.round(1 * s), iy - Math.round(4 * s), '#99f6e4', Math.round(3 * s), 1);
    drawPixelDome(ctx, ix, iy + Math.round(7 * s), Math.max(3, Math.round(5 * s)), Math.max(4, Math.round(7 * s)), '#082026', '#164e63', '#041217', '#0a161d');
    px(ctx, ix - 1, iy + Math.round(2 * s), '#5eead4', 2, 2);

    if (count >= 2 && s >= 0.85) {
      drawPixelDome(ctx, ix + Math.round(17 * s), iy + Math.round(7 * s), Math.round(8 * s), Math.round(8 * s), '#115e59', '#2dd4bf', '#0c3e3c', '#0a161d');
      px(ctx, ix + Math.round(15 * s), iy + Math.round(3 * s), '#082026', Math.round(4 * s), Math.round(4 * s));
    }
    if (flash) {
      drawBayerPixelLight(ctx, ix, iy - Math.round(2 * s), Math.round(24 * s), 'rgba(153, 246, 228, 0.72)', 0.65);
    } else if (isNight) {
      drawBayerPixelLight(ctx, ix, iy + Math.round(2 * s), Math.round(16 * s), 'rgba(94, 234, 212, 0.48)', 0.42);
    }
  }

  // 海底专属建筑基元：礁岩储藏洞（热泉子场景西北侧，替代木储物棚）
  function drawOceanStorageCavern(ctx, x, y) {
    const ix = Math.round(x), iy = Math.round(y);
    drawPixelOvalShadow(ctx, ix, iy + 8, 17, 5);
    drawPixelDome(ctx, ix, iy + 6, 15, 13, '#243b46', '#4a6b78', '#14242c', '#0a161d');
    drawPixelDome(ctx, ix, iy + 6, 10, 8, '#081820', '#132e3b', '#040c10', '#0a161d');
    px(ctx, ix - 11, iy - 3, '#0f766e', 22, 2);
    px(ctx, ix - 8, iy - 3, '#5eead4', 6, 1);
    // 洞口整齐堆放的巨藻束与玄武岩块
    drawOutlinedRect(ctx, ix - 7, iy + 1, 6, 4, '#4d7c0f', '#142614');
    drawOutlinedRect(ctx, ix + 1, iy + 1, 6, 4, '#64748b', '#0f172a');
    px(ctx, ix + 2, iy + 2, '#cbd5e1', 4, 1);
  }

  // 架空粮仓 / 冷流储鲜窖 / 孢子大菌仓（坐落于 farm storagePad [101, 64]）
  function drawFarmGranary(ctx, x, y, count, profile, isNight) {
    const ix = Math.round(x);
    const iy = Math.round(y);
    const isOcean = !!(profile && profile.isAquatic);
    if (count <= 0) {
      drawPixelOvalShadow(ctx, ix, iy + 5, 13, 4);
      if (isOcean) {
        // 编织海藻贝筐与珠贝篮（无陆地谷袋）
        drawPixelOval(ctx, ix - 5, iy + 1, 5, 3, '#0f766e', '#5eead4', '#134e4a', '#0a161d');
        px(ctx, ix - 7, iy, '#fef9c3', 3, 2);
        drawPixelOval(ctx, ix + 5, iy + 2, 5, 3, '#365314', '#84cc16', '#1a2e05', '#0a161d');
        px(ctx, ix + 4, iy + 1, '#e0f2fe', 3, 2);
      } else {
        drawPixelOval(ctx, ix - 5, iy + 1, 5, 3, '#eab308', '#fef08a', '#b45309', '#261e15');
        drawPixelOval(ctx, ix + 5, iy + 2, 5, 3, '#d97706', '#fde68a', '#92400e', '#261e15');
      }
      return;
    }
    const flash = sceneSim.granaryFlash > 0;

    if (isOcean) {
      drawOceanColdVault(ctx, ix, iy, count, isNight, flash, 1.0);
      return;
    }

    drawPixelOvalShadow(ctx, ix, iy + 11, 22, 6);
    if (profile && profile.isFungi) {
      drawOutlinedRect(ctx, ix - 11, iy - 3, 22, 13, '#fef3c7', '#291509');
      drawPixelDome(ctx, ix, iy - 1, 19, 13, '#b45309', '#f59e0b', '#78350f', '#291509');
      px(ctx, ix - 8, iy - 8, '#fef9c3', 3, 3);
      px(ctx, ix + 5, iy - 7, '#fef9c3', 3, 3);
      px(ctx, ix - 4, iy + 2, '#451a03', 8, 8);
    } else {
      // 高架防鼠木桩 + 原木仓体 + 阶梯尖顶茅草屋檐
      px(ctx, ix - 13, iy + 5, '#261e15', 3, 6);
      px(ctx, ix + 10, iy + 5, '#261e15', 3, 6);
      px(ctx, ix - 12, iy + 5, '#78350f', 1, 5);
      px(ctx, ix + 11, iy + 5, '#78350f', 1, 5);
      drawOutlinedRect(ctx, ix - 15, iy - 5, 30, 11, '#b45309', '#261e15');
      px(ctx, ix - 14, iy - 2, '#92400e', 28, 1);
      px(ctx, ix - 14, iy + 2, '#78350f', 28, 1);
      drawPitchedRoof(ctx, ix, iy - 17, 6, 20, 12, '#d97706', '#fbbf24', '#92400e', '#261e15');
      // 拱形仓门与门口谷袋
      drawOutlinedRect(ctx, ix - 4, iy - 1, 8, 7, '#3f220d', '#261e15');
      drawPixelOval(ctx, ix - 10, iy + 3, 3, 2, '#facc15', '#fef08a', '#b45309', '#261e15');
      if (count >= 2) {
        drawOutlinedRect(ctx, ix + 16, iy - 1, 10, 8, '#92400e', '#261e15');
        drawPitchedRoof(ctx, ix + 21, iy - 8, 2, 7, 7, '#eab308', '#fef08a', '#b45309', '#261e15');
      }
    }
    if (flash) {
      drawBayerPixelLight(ctx, ix, iy - 4, 24, 'rgba(254, 240, 138, 0.72)', 0.65);
    } else if (isNight) {
      drawBayerPixelLight(ctx, ix, iy + 2, 16, 'rgba(251, 191, 36, 0.45)', 0.4);
    }
  }

  // 巨石日晷与图腾台（陆地）/ 雕刻珊瑚玄武岩潮汐石标与潮汐石碑（水栖）
  function drawSundialAndTotem(ctx, x, y, t, state, viewData, isDedicatedMap) {
    const ix = Math.round(x);
    const iy = Math.round(y);
    const b = state.buildings || {};
    const techs = state.techs || {};
    const isOcean = !!(viewData.profile && viewData.profile.isAquatic);

    if (isOcean) {
      // 珊瑚玄武岩观潮石台基座（无干地日影、无棕木图腾柱！）
      if (!isDedicatedMap) {
        drawPixelOvalShadow(ctx, ix, iy + 8, 22, 8);
        drawPixelOval(ctx, ix, iy + 4, 20, 8, '#1e3a46', '#4a6b78', '#10222b', '#0a161d');
      }

      if (techs.sundial || (b.elder_circle || 0) > 0) {
        // 雕刻珊瑚玄武岩潮汐石柱 + 随潮汐周期上下脉动的发光潮位刻环
        drawPitchedRoof(ctx, ix, iy - 21, 1, 5, 23, '#1e3a46', '#4a6b78', '#122630', '#0a161d');
        const tideLvl = Math.round((Math.sin((viewData.dayPhase || 0.2) * Math.PI * 2 + t * 0.4) * 0.5 + 0.5) * 2);
        const ringYs = [iy - 4, iy - 9, iy - 14];
        for (let r = 0; r < ringYs.length; r++) {
          const lit = r <= tideLvl;
          const rw = 8 - r * 2;
          px(ctx, ix - Math.floor(rw / 2), ringYs[r], lit ? '#5eead4' : '#0f766e', rw, 1);
          if (lit) px(ctx, ix - 1, ringYs[r], '#fef9c3', 2, 1);
        }
        drawBayerPixelLight(ctx, ix, iy - 11, 15, 'rgba(94, 234, 212, 0.45)', 0.36);
      } else {
        drawPixelOval(ctx, ix, iy - 1, 6, 4, '#243b46', '#587d8c', '#14242c', '#0a161d');
      }

      // 热泉议事礁环石凳
      const circles = Math.min(3, b.elder_circle || 0);
      const stoneOffsets = [[-22, 6], [22, 6], [0, 14]];
      for (let i = 0; i < circles; i++) {
        const [ox, oy] = stoneOffsets[i];
        drawPixelOval(ctx, ix + ox, iy + oy, 5, 3, '#1e3a46', '#5eead4', '#10222b', '#0a161d');
      }

      // 潮汐石碑（建成 totem 后矗立于祭台右侧：深玄武岩雕刻碑身 + 发光珊瑚珠冠与潮纹环）
      if ((b.totem || 0) > 0) {
        const tx = ix + 18, ty = iy - 2;
        drawPixelOvalShadow(ctx, tx, ty + 6, 7, 3);
        drawPitchedRoof(ctx, tx, ty - 25, 2, 5, 29, '#1c3540', '#4a6b78', '#10222b', '#0a161d');
        // 两侧雕刻珊瑚翼鳍
        drawOutlinedRect(ctx, tx - 8, ty - 16, 16, 3, '#0f766e', '#0a161d');
        px(ctx, tx - 7, ty - 15, '#5eead4', 14, 1);
        // 碑身发光潮汐纹环与顶端珍珠冠
        px(ctx, tx - 2, ty - 20, '#5eead4', 4, 2);
        px(ctx, tx - 1, ty - 11, '#2dd4bf', 2, 3);
        drawPixelOval(ctx, tx, ty - 27, 3, 3, '#5eead4', '#ffffff', '#0d9488', '#0a161d');
        if (state.festivalTimer > 0) {
          drawBayerPixelLight(ctx, tx, ty - 16, 26, 'rgba(94, 234, 212, 0.72)', 0.65);
          drawBayerPixelLight(ctx, tx, ty - 24, 16, 'rgba(254, 240, 138, 0.58)', 0.52);
        }
      }

      if (sceneSim.hearthSundialFlash > 0) {
        drawBayerPixelLight(ctx, ix, iy - 6, 24, 'rgba(153, 246, 228, 0.75)', 0.65);
      }
      return;
    }

    if (!isDedicatedMap) {
      drawPixelOvalShadow(ctx, ix, iy + 8, 22, 8);
      drawPixelOval(ctx, ix, iy + 4, 20, 8, '#d6d3d1', '#f5f5f4', '#a8a29e', '#261e15');
    }

    // 立石日晷指针 + 随昼夜转动的阴影
    if (techs.sundial || (b.elder_circle || 0) > 0) {
      const sunAng = ((viewData.dayPhase || 0.2) * Math.PI * 1.4) - 0.7;
      const shX = Math.round(Math.sin(sunAng) * 12);
      px(ctx, ix + Math.min(0, shX), iy + 2, 'rgba(28, 25, 23, 0.42)', Math.abs(shX) + 3, 2);
      drawPitchedRoof(ctx, ix, iy - 19, 1, 4, 21, '#78716c', '#e7e5e4', '#44403c', '#261e15');
      px(ctx, ix, iy - 11, '#f59e0b', 1, 3);
      px(ctx, ix, iy - 6, '#2dd4bf', 1, 3);
    } else {
      drawPixelOval(ctx, ix, iy - 1, 6, 4, '#78716c', '#d6d3d1', '#57534e', '#261e15');
    }

    // 长老议事圆石凳（环绕祭台边缘）
    const circles = Math.min(3, b.elder_circle || 0);
    const stoneOffsets = [[-22, 6], [22, 6], [0, 14]];
    for (let i = 0; i < circles; i++) {
      const [ox, oy] = stoneOffsets[i];
      drawPixelOval(ctx, ix + ox, iy + oy, 5, 3, '#a8a29e', '#e7e5e4', '#78716c', '#261e15');
    }

    // 氏族图腾柱（建成 totem 后在祭台右侧矗立）
    if ((b.totem || 0) > 0) {
      const tx = ix + 18, ty = iy - 2;
      drawPixelOvalShadow(ctx, tx, ty + 6, 7, 3);
      drawOutlinedRect(ctx, tx - 3, ty - 22, 6, 26, '#78350f', '#261e15');
      drawPitchedRoof(ctx, tx, ty - 26, 1, 5, 5, '#d97706', '#fde68a', '#92400e', '#261e15');
      drawOutlinedRect(ctx, tx - 8, ty - 16, 16, 4, '#d97706', '#261e15');
      px(ctx, tx - 2, ty - 20, '#fef08a', 4, 3);
      px(ctx, tx - 1, ty - 10, '#2dd4bf', 2, 3);
      const wave = Math.round(Math.sin(t * 4) * 2);
      px(ctx, tx + 8, ty - 15 + wave, '#ef4444', 5, 2);
      if (state.festivalTimer > 0) {
        drawBayerPixelLight(ctx, tx, ty - 12, 24, 'rgba(253, 224, 71, 0.75)', 0.65);
      }
    }

    if (sceneSim.hearthSundialFlash > 0) {
      drawBayerPixelLight(ctx, ix, iy - 6, 24, 'rgba(153, 246, 228, 0.75)', 0.65);
    }
  }

  // 石砧工坊（陆地）/ 玄武岩与巨砗磲礁石工台（水栖：无木棚木柱！）
  function drawStoneAnvilWorkshop(ctx, x, y, workshopCount, isOcean, isDedicatedMap) {
    const ix = Math.round(x);
    const iy = Math.round(y);

    if (isOcean) {
      if (!isDedicatedMap) {
        drawPixelOvalShadow(ctx, ix, iy + 8, 22, 7);
        drawPixelOval(ctx, ix, iy + 4, 20, 7, '#1d3640', '#3d6370', '#10222b', '#0a161d');
      }
      // 玄武岩打磨礁砧 + 旁侧巨砗磲贝工具托盘
      drawPixelOval(ctx, ix - 2, iy + 1, 10, 5, '#243b46', '#64748b', '#14242c', '#0a161d');
      drawOutlinedRect(ctx, ix - 5, iy - 4, 6, 3, '#5eead4', '#0a161d');
      px(ctx, ix - 4, iy - 3, '#ffffff', 3, 1);
      // 巨砗磲贝壳工作托盘（盛放黑曜石楔与贝刃）
      drawPixelOval(ctx, ix + 11, iy + 3, 7, 4, '#cbd5e1', '#f8fafc', '#94a3b8', '#0f172a');
      px(ctx, ix + 8, iy + 2, '#99f6e4', 5, 2);
      px(ctx, ix + 10, iy + 1, '#334155', 2, 2);

      // 建成礁石工坊后：活珊瑚拱骨 + 垂悬发光珍珠灯笼 + 石楔架（绝无木棚顶！）
      if (workshopCount > 0) {
        // 左右玄武珊瑚柱与弧形珊瑚肋拱
        drawPitchedRoof(ctx, ix - 18, iy - 16, 2, 4, 20, '#0f766e', '#5eead4', '#134e4a', '#0a161d');
        drawPitchedRoof(ctx, ix + 18, iy - 16, 2, 4, 20, '#0f766e', '#5eead4', '#134e4a', '#0a161d');
        drawOutlinedRect(ctx, ix - 16, iy - 19, 32, 4, '#115e59', '#0a161d');
        px(ctx, ix - 14, iy - 18, '#5eead4', 28, 1);
        // 悬挂的发光珍珠灯笼
        px(ctx, ix, iy - 15, '#99f6e4', 1, 4);
        drawPixelOval(ctx, ix, iy - 10, 3, 3, '#ccfbf1', '#ffffff', '#2dd4bf', '#0a161d');
        drawBayerPixelLight(ctx, ix, iy - 10, 18, 'rgba(94, 234, 212, 0.56)', 0.45);
        // 挂在右侧珊瑚柱上的玄武石楔与贝刃
        px(ctx, ix + 14, iy - 9, '#94a3b8', 3, 4);
        px(ctx, ix + 15, iy - 5, '#e2e8f0', 1, 5);
      }

      if (sceneSim.hearthAnvilFlash > 0) {
        drawBayerPixelLight(ctx, ix, iy - 4, 22, 'rgba(94, 234, 212, 0.78)', 0.68);
      }
      return;
    }

    if (!isDedicatedMap) {
      drawPixelOvalShadow(ctx, ix, iy + 8, 22, 7);
      drawPixelOval(ctx, ix, iy + 4, 20, 7, '#c2a77d', '#dec79e', '#9e845c', '#422006');
      drawPixelOval(ctx, ix, iy + 1, 11, 6, '#78716c', '#d6d3d1', '#57534e', '#261e15');
    }

    // 砧面磨制中的小石器闪光
    drawOutlinedRect(ctx, ix - 3, iy - 5, 6, 3, '#e7e5e4', '#261e15');
    px(ctx, ix - 2, iy - 4, '#ffffff', 3, 1);

    // 建了石器工坊后在石砧上方架起斜顶木棚与工具架（不遮挡底图石砧！）
    if (workshopCount > 0) {
      px(ctx, ix - 22, iy - 19, '#261e15', 3, 22);
      px(ctx, ix + 19, iy - 19, '#261e15', 3, 22);
      px(ctx, ix - 21, iy - 18, '#78350f', 1, 20);
      px(ctx, ix + 20, iy - 18, '#78350f', 1, 20);
      drawPitchedRoof(ctx, ix, iy - 27, 14, 24, 9, '#b45309', '#f59e0b', '#78350f', '#261e15');
      // 挂在右侧柱上的磨光石斧
      px(ctx, ix + 15, iy - 10, '#d6d3d1', 3, 4);
      px(ctx, ix + 16, iy - 7, '#78350f', 1, 7);
    }

    if (sceneSim.hearthAnvilFlash > 0) {
      drawBayerPixelLight(ctx, ix, iy - 4, 22, 'rgba(251, 146, 60, 0.78)', 0.68);
    }
  }

  // 高温陶窑（陆地）/ 玄武岩热泉熔铸室（水栖：扣在热泉矿脉裂隙上的火山岩穹室 + 青琥珀地热光 + 气泡柱）
  function drawKiln(ctx, x, y, t, isOcean, scale = 1) {
    const ix = Math.round(x);
    const iy = Math.round(y);
    const s = scale;
    drawPixelOvalShadow(ctx, ix, iy + Math.round(8 * s), Math.round(15 * s), Math.round(5 * s));

    if (isOcean) {
      // 4×4 Bayer 青金地热光晕（绝非橙色泥窑！）
      drawBayerPixelLight(ctx, ix, iy + Math.round(1 * s), Math.round(28 * s), 'rgba(45, 212, 191, 0.68)', 0.58);
      drawBayerPixelLight(ctx, ix, iy + Math.round(3 * s), Math.round(15 * s), 'rgba(253, 224, 71, 0.45)', 0.44);
      // 顶部耐压排气矿管
      drawOutlinedRect(ctx, ix - Math.round(3 * s), iy - Math.round(19 * s), Math.max(4, Math.round(6 * s)), Math.max(4, Math.round(7 * s)), '#243b46', '#0a161d');
      px(ctx, ix - Math.round(2 * s), iy - Math.round(18 * s), '#2dd4bf', Math.max(2, Math.round(4 * s)), 1);
      // 封闭暗玄武岩熔铸穹顶
      drawPixelDome(ctx, ix, iy + Math.round(6 * s), Math.round(13 * s), Math.round(19 * s), '#1e313b', '#476573', '#101d24', '#0a161d');
      // 穹顶青铜矿脉紧固石带
      px(ctx, ix - Math.round(10 * s), iy - Math.round(3 * s), '#0f766e', Math.round(20 * s), Math.max(1, Math.round(2 * s)));
      px(ctx, ix - Math.round(7 * s), iy - Math.round(3 * s), '#5eead4', Math.round(5 * s), 1);
      // 底部紧扣热泉裂隙的青琥珀地热熔铸窗口
      const fl = Math.sin(t * 9.5) > 0 ? '#fef9c3' : '#fde68a';
      drawPixelDome(ctx, ix, iy + Math.round(6 * s), Math.max(3, Math.round(5 * s)), Math.max(4, Math.round(6 * s)), '#2dd4bf', fl, '#0f766e', '#0a161d');
      px(ctx, ix - Math.max(1, Math.round(2 * s)), iy + Math.round(3 * s), fl, Math.max(2, Math.round(4 * s)), Math.max(2, Math.round(2 * s)));
      // 从排气矿管持续上升的热泉气泡柱（无炊烟！）
      for (let k = 0; k < 4; k++) {
        const ph = (t * 1.1 + k * 0.25) % 1;
        const bx = ix + Math.round(Math.sin(t * 3 + k * 2) * 2.5 * s);
        const by = iy - Math.round((20 + ph * 16) * s);
        px(ctx, bx, by, k % 2 === 0 ? '#e0f2fe' : '#99f6e4', k === 0 && s >= 0.8 ? 2 : 1, k === 0 && s >= 0.8 ? 2 : 1);
      }
      return;
    }

    drawBayerPixelLight(ctx, ix, iy + Math.round(1 * s), Math.round(28 * s), 'rgba(249,115,22,0.72)', 0.62);
    // 顶部烟囱
    drawOutlinedRect(ctx, ix - Math.round(3 * s), iy - Math.round(19 * s), Math.max(4, Math.round(6 * s)), Math.max(4, Math.round(7 * s)), '#57534e', '#261e15');
    // 蜂窝粘土圆穹窑体
    drawPixelDome(ctx, ix, iy + Math.round(6 * s), Math.round(13 * s), Math.round(19 * s), '#b45309', '#ea580c', '#7c2d12', '#261e15');
    // 拱形耀眼窑口
    const fl = Math.sin(t * 11) > 0 ? '#fef08a' : '#fb923c';
    drawPixelDome(ctx, ix, iy + Math.round(6 * s), Math.max(3, Math.round(5 * s)), Math.max(4, Math.round(6 * s)), fl, '#ffffff', '#ea580c', '#431407');
    const sy = iy - Math.round(23 * s) - Math.round((t * 11) % Math.max(6, Math.round(14 * s)));
    px(ctx, ix + Math.round(Math.sin(t * 2.5) * 3 * s), sy, 'rgba(226,232,240,0.72)', Math.max(2, Math.round(3 * s)), Math.max(1, Math.round(2 * s)));
  }

  // 农田 6 块动态作物畦（严格贴合 map_stone_farm.layout.json 坐标！）
  function drawFarmCropPlot(ctx, plot, plotSim, active, t, viewData, isDedicatedMap = true) {
    if (!active) return;

    const profile = viewData.profile || {};
    const seasonId = (viewData.season && viewData.season.id) || 'spring';
    const isWinter = seasonId === 'winter';
    const isOcean = !!profile.isAquatic;
    const isFungi = !!profile.isFungi;
    const isCarn = !!profile.isCarnivore;

    // 在非专属海底回退底图上，仅为已开垦的潮汐藻贝池勾勒低矮玄武礁围石
    if (isOcean && !isDedicatedMap) {
      drawOutlinedRect(ctx, plot.x + 1, plot.y + 1, plot.w - 2, plot.h - 2, 'rgba(13, 64, 72, 0.52)', '#0c2730');
      px(ctx, plot.x + 2, plot.y + 2, '#1f4e56', plot.w - 4, 2);
    }

    const g = plotSim.growth;
    const isRipe = g >= 0.85;
    const rows = 4;
    const cols = Math.max(4, Math.floor((plot.w - 10) / 9));

    if (isCarn) {
      drawOutlinedRect(ctx, plot.x + 6, plot.y + 10, plot.w - 12, 3, '#78350f', '#261e15');
      drawOutlinedRect(ctx, plot.x + 6, plot.y + plot.h - 16, plot.w - 12, 3, '#78350f', '#261e15');
      for (let c = 0; c < cols; c++) {
        const mx = plot.x + 10 + c * ((plot.w - 20) / Math.max(1, cols - 1));
        const meatCol = isRipe ? '#d97706' : (g > 0.4 ? '#b91c1c' : '#ef4444');
        drawOutlinedRect(ctx, mx - 2, plot.y + 13, 4, 7, meatCol, '#261e15');
        drawOutlinedRect(ctx, mx - 2, plot.y + plot.h - 13, 4, 7, meatCol, '#261e15');
      }
      px(ctx, plot.cx - 3, plot.cy - 1, '#44403c', 6, 4);
      px(ctx, plot.cx - 2, plot.cy, '#f97316', 4, 2);
      const sm = Math.round((t * 8 + plot.cx) % 10);
      px(ctx, plot.cx + Math.round(Math.sin(t * 2 + plot.cx) * 2), plot.cy - 3 - sm, 'rgba(226,232,240,0.65)', 2, 2);
    } else if (isFungi) {
      for (let r = 0; r < 2; r++) {
        const ly = plot.y + 12 + r * (plot.h - 28);
        drawOutlinedRect(ctx, plot.x + 6, ly, plot.w - 12, 7, '#582f0e', '#261e15');
        px(ctx, plot.x + 8, ly + 1, '#4d7c0f', Math.round((plot.w - 18) * 0.6), 2);
        for (let c = 0; c < cols; c++) {
          const mx = plot.x + 10 + c * ((plot.w - 20) / Math.max(1, cols - 1));
          const h = g < 0.35 ? 2 : (g < 0.8 ? 4 : 6);
          px(ctx, mx, ly - h + 2, '#fef3c7', 2, h);
          drawOutlinedRect(ctx, mx - (isRipe ? 2 : 1), ly - h, isRipe ? 6 : 4, 3, isRipe ? '#f59e0b' : '#d97706', '#261e15');
        }
      }
      if (isRipe) drawBayerPixelLight(ctx, plot.cx, plot.cy, 16, 'rgba(253, 224, 71, 0.45)', 0.38);
    } else if (isOcean) {
      for (let r = 0; r < 3; r++) {
        const ry = plot.y + 10 + r * Math.floor((plot.h - 18) / 2);
        for (let c = 0; c < cols; c++) {
          const cx = plot.x + 8 + c * ((plot.w - 16) / Math.max(1, cols - 1));
          const sway = Math.round(Math.sin(t * 2.8 + c + r) * 1.4);
          const h = g < 0.35 ? 4 : (g < 0.8 ? 8 : 11);
          px(ctx, cx + sway - 1, ry - h, '#064e3b', 4, h + 2);
          px(ctx, cx + sway, ry - h + 1, isRipe ? '#2dd4bf' : '#0d9488', 2, h);
          if (isRipe) px(ctx, cx + sway, ry - h + 1, '#fef08a', 2, 2);
          if ((c + r) % 2 === 0) {
            drawOutlinedRect(ctx, cx - 2, ry + 1, 4, 3, isRipe ? '#fef9c3' : '#cbd5e1', '#132a2e');
          }
        }
      }
    } else {
      const stepY = (plot.h - 14) / rows;
      for (let r = 0; r < rows; r++) {
        const ry = plot.y + 8 + r * stepY;
        const stepX = (plot.w - 12) / Math.max(1, cols - 1);
        for (let c = 0; c < cols; c++) {
          const cx = plot.x + 6 + c * stepX;
          const sway = Math.round(Math.sin(t * 3.0 + c * 0.7 + r * 1.1) * (isRipe ? 1.3 : 0.7));
          if (g < 0.35) {
            px(ctx, cx, ry, '#14532d', 2, 3);
            px(ctx, cx - 1, ry - 1, '#86efac', 2, 2);
            px(ctx, cx + 1, ry - 1, '#4ade80', 1, 2);
          } else if (g < 0.85) {
            px(ctx, cx - 1, ry - 5, '#14532d', 4, 7);
            px(ctx, cx + sway, ry - 5, '#22c55e', 2, 6);
            px(ctx, cx + sway - 1, ry - 3, '#86efac', 2, 2);
          } else {
            px(ctx, cx - 1, ry - 6, '#422006', 4, 8);
            px(ctx, cx, ry - 3, '#a16207', 2, 4);
            px(ctx, cx + sway, ry - 7, '#eab308', 2, 5);
            px(ctx, cx + sway, ry - 7, '#fef08a', 2, 2);
          }
        }
      }
    }

    if (isWinter && !isOcean) {
      for (let i = 0; i < 6; i++) {
        px(ctx, plot.x + 6 + ((i * 13) % (plot.w - 10)), plot.y + 6 + ((i * 17) % (plot.h - 10)), 'rgba(241,245,249,0.72)', 2, 1);
      }
    }

    if (isRipe) {
      const sp = Math.sin(t * 5.2 + plot.cx);
      if (sp > 0.25) {
        const sx = plot.cx + Math.round(Math.cos(t * 1.7 + plot.cy) * 10);
        const sy = plot.cy - 4 + Math.round(Math.sin(t * 2.1 + plot.cx) * 6);
        px(ctx, sx, sy - 2, '#fef9c3', 1, 5);
        px(ctx, sx - 2, sy, '#fef9c3', 5, 1);
        px(ctx, sx, sy, '#ffffff', 1, 1);
      }
    }

    if (plotSim.harvestFlash > 0) {
      drawBayerPixelLight(ctx, plot.cx, plot.cy, 20, isOcean ? 'rgba(94, 234, 212, 0.72)' : 'rgba(254, 240, 138, 0.72)', 0.6);
    }
  }

  // 有机多簇树冠大树 / 摇曳海底巨藻丛与珊瑚（仅在 fallback 底图绘制）
  function drawFallbackTree(ctx, x, y, shake, t, isOcean, isHov) {
    const ix = Math.round(x + (shake > 0 ? Math.sin(shake * 55) * 2.2 : 0));
    const iy = Math.round(y);
    drawPixelOvalShadow(ctx, Math.round(x), iy + 24, 18, 6);

    if (isOcean) {
      // 玄武岩礁根座与珊瑚簇
      drawPixelOval(ctx, ix, iy + 22, 13, 5, '#243b46', '#4a6b78', '#14242c', '#0a161d');
      drawPixelOval(ctx, ix - 7, iy + 18, 5, 4, '#0f766e', '#5eead4', '#134e4a', '#0a161d');
      // 摇曳橄榄绿巨藻长带 + 气囊
      for (let i = -2; i <= 2; i++) {
        const bx = ix + i * 5;
        const h = 34 + (i === 0 ? 8 : (Math.abs(i) === 1 ? 4 : -2));
        for (let seg = 0; seg < h; seg += 3) {
          const u = seg / h;
          const sw = Math.round(Math.sin(t * 2.4 + i * 1.1 + u * 2.6) * (2.6 * u));
          const sy = iy + 21 - seg;
          px(ctx, bx + sw - 1, sy, '#142614', 5, 3);
          px(ctx, bx + sw, sy, (i + seg) % 2 === 0 ? '#4d7c0f' : '#65a30d', 3, 3);
          if (seg % 9 === 0) px(ctx, bx + sw + 2, sy, '#a3e635', 2, 2);
        }
      }
    } else {
      // 展根树干
      drawOutlinedRect(ctx, ix - 5, iy + 2, 10, 22, '#78350f', '#261e15');
      px(ctx, ix - 3, iy + 3, '#92400e', 3, 19);
      px(ctx, ix - 9, iy + 20, '#78350f', 5, 4);
      px(ctx, ix + 4, iy + 20, '#78350f', 5, 4);
      // 3 团重叠有机圆叶簇
      drawPixelOval(ctx, ix - 11, iy - 4, 11, 9, '#166534', '#22c55e', '#14532d', '#142614');
      drawPixelOval(ctx, ix + 11, iy - 4, 11, 9, '#166534', '#22c55e', '#14532d', '#142614');
      drawPixelOval(ctx, ix, iy - 13, 14, 11, '#15803d', '#86efac', '#166534', '#142614');
      px(ctx, ix - 8, iy - 16, '#bef264', 7, 2);
    }

    if (isHov) {
      drawBayerPixelLight(ctx, ix, iy - 4, 24, isOcean ? 'rgba(94, 234, 212, 0.52)' : 'rgba(254, 240, 138, 0.52)', 0.42);
    }
  }

  // 采石场阶梯砂岩崖壁 / 海底玄武岩矿崖（仅在 fallback 底图绘制）
  function drawFallbackQuarryCliff(ctx, isOcean) {
    const main = isOcean ? '#243b46' : '#c4a97e';
    const hi = isOcean ? '#4a6b78' : '#e3cfa6';
    const sh = isOcean ? '#14242c' : '#8f7958';
    const bd = isOcean ? '#0a161d' : '#261e15';
    const blocks = [
      [26, 26, 76, 62], [100, 20, 82, 68], [180, 18, 92, 70], [270, 22, 118, 68],
      [44, 62, 68, 38], [126, 58, 74, 42], [208, 60, 72, 40], [286, 68, 108, 38]
    ];
    for (const [bx, by, bw, bh] of blocks) {
      drawOutlinedRect(ctx, bx, by, bw, bh, main, bd);
      px(ctx, bx + 2, by + 1, hi, bw - 4, 5);
      px(ctx, bx + 1, by + bh - 6, sh, bw - 2, 5);
    }
  }

  // =========================================================================
  // 6. 23 物种真实像素小人动画系统（总览 + 五大子场景分工 + 工具粒子 + 交互）
  // =========================================================================
  function getJobDisplayName(jobId, profile) {
    if (profile && profile.jobNames && profile.jobNames[jobId]) return profile.jobNames[jobId];
    if (DATA && DATA.JOB_BY_ID && DATA.JOB_BY_ID[jobId]) return DATA.JOB_BY_ID[jobId].defaultName;
    return '族人';
  }

  function drawVillagerBundle(ctx, x, y, kind, isOcean = false) {
    const ix = Math.round(x), iy = Math.round(y);
    if (kind === 'grain') {
      if (isOcean) {
        drawOutlinedRect(ctx, ix - 2, iy - 2, 5, 4, '#0f766e', '#0a161d');
        px(ctx, ix - 1, iy - 1, '#fef9c3', 3, 2);
      } else {
        drawOutlinedRect(ctx, ix - 2, iy - 2, 5, 4, '#facc15', '#261e15');
        px(ctx, ix - 1, iy - 1, '#fef08a', 3, 1);
        px(ctx, ix, iy - 2, '#92400e', 1, 4);
      }
    } else if (kind === 'log') {
      if (isOcean) {
        drawOutlinedRect(ctx, ix - 3, iy - 2, 6, 3, '#4d7c0f', '#142614');
        px(ctx, ix - 2, iy - 1, '#84cc16', 4, 1);
        px(ctx, ix, iy - 2, '#99f6e4', 1, 3);
      } else {
        drawOutlinedRect(ctx, ix - 3, iy - 2, 6, 3, '#92400e', '#261e15');
        px(ctx, ix - 2, iy - 1, '#d97706', 4, 1);
      }
    } else if (kind === 'stone') {
      drawOutlinedRect(ctx, ix - 2, iy - 2, 5, 4, isOcean ? '#334155' : '#a8a29e', isOcean ? '#0f172a' : '#261e15');
      px(ctx, ix - 1, iy - 1, isOcean ? '#94a3b8' : '#e7e5e4', 2, 1);
    } else if (kind === 'copper') {
      drawOutlinedRect(ctx, ix - 2, iy - 2, 5, 4, '#0d9488', '#132a2e');
      px(ctx, ix - 1, iy - 1, '#5eead4', 2, 2);
    } else if (kind === 'fur') {
      if (isOcean) {
        drawOutlinedRect(ctx, ix - 2, iy - 2, 5, 4, '#0e7490', '#0a161d');
        px(ctx, ix - 1, iy - 1, '#a5f3fc', 2, 2);
      } else {
        drawOutlinedRect(ctx, ix - 2, iy - 2, 5, 4, '#ea580c', '#261e15');
        px(ctx, ix - 1, iy - 1, '#fed7aa', 2, 2);
      }
    }
  }

  function drawVillagerTool(ctx, x, y, job, workPhase, flipX, isOcean) {
    const dir = flipX ? -1 : 1;
    const swing = Math.sin(workPhase);
    const ix = Math.round(x + dir * 10);
    const iy = Math.round(y - 2);

    if (isOcean) {
      // 水下工具：黑曜贝刃、珊瑚长矛、海藻篮、玄武岩楔、海藻抛网与珍珠微光球（绝无木柄、火把或铁叉！）
      if (job === 'crafter') {
        const sy = Math.round(swing * 5);
        px(ctx, ix - 1, iy - 5 + sy, '#0a161d', 3, 8);
        px(ctx, ix, iy - 4 + sy, '#e2e8f0', 1, 6); // 骨柄
        drawOutlinedRect(ctx, ix + (dir > 0 ? 0 : -4), iy - 6 + sy, 5, 3, '#334155', '#0a161d');
        px(ctx, ix + (dir > 0 ? 1 : -3), iy - 5 + sy, '#5eead4', 3, 1);
      } else if (job === 'lumberjack') {
        // 弧形黑曜贝壳割藻刀
        const sy = Math.round(swing * 6);
        px(ctx, ix - 1, iy - 6 + sy, '#0a161d', 3, 9);
        px(ctx, ix, iy - 5 + sy, '#cbd5e1', 1, 7);
        drawOutlinedRect(ctx, ix + (dir > 0 ? 1 : -5), iy - 7 + sy, 4, 5, '#0f766e', '#0a161d');
        px(ctx, ix + (dir > 0 ? 2 : -4), iy - 6 + sy, '#99f6e4', 2, 3);
      } else if (job === 'quarry') {
        // 骨柄玄武岩撬楔
        const sy = Math.round(swing * 6);
        px(ctx, ix - 1, iy - 7 + sy, '#0a161d', 3, 10);
        px(ctx, ix, iy - 6 + sy, '#cbd5e1', 1, 8);
        drawOutlinedRect(ctx, ix - 3, iy - 8 + sy, 7, 2, '#475569', '#0a161d');
        px(ctx, ix - 2, iy - 8 + sy, '#94a3b8', 5, 1);
      } else if (job === 'farmer') {
        // 编织海藻贝筐与贝壳小铲
        const sy = Math.round(swing * 3);
        drawOutlinedRect(ctx, ix - 2, iy - 2 + sy, 6, 5, '#365314', '#0a161d');
        px(ctx, ix - 1, iy - 1 + sy, '#84cc16', 4, 1);
        px(ctx, ix, iy + sy, '#fef9c3', 2, 2);
      } else if (job === 'guard' || job === 'hunter') {
        // 珊瑚骨刺长矛
        const thrust = Math.round(Math.max(0, swing) * 4);
        const sx = ix + dir * thrust;
        px(ctx, sx - 1, iy - 12, '#0a161d', 3, 17);
        px(ctx, sx, iy - 11, '#99f6e4', 1, 15);
        drawOutlinedRect(ctx, sx - 1, iy - 15, 3, 4, '#5eead4', '#0a161d');
        px(ctx, sx, iy - 14, '#ffffff', 1, 2);
      } else if (job === 'fisher') {
        // 编织海藻抛网 + 诱鱼珍珠微光球
        const netX = ix + dir * 3;
        px(ctx, netX, iy - 8, '#14b8a6', 1, 10);
        px(ctx, netX + dir * 2, iy - 6, '#5eead4', 1, 8);
        px(ctx, netX - 1, iy - 4, '#2dd4bf', 5, 1);
        px(ctx, netX - 1, iy - 1, '#2dd4bf', 5, 1);
        px(ctx, netX + dir * 3, iy - 9, '#fef9c3', 2, 2);
      }
      return;
    }

    if (job === 'crafter') {
      const sy = Math.round(swing * 5);
      px(ctx, ix - 1, iy - 6 + sy, '#261e15', 3, 9);
      px(ctx, ix, iy - 5 + sy, '#92400e', 1, 7);
      drawOutlinedRect(ctx, ix + (dir > 0 ? 0 : -4), iy - 7 + sy, 5, 3, '#a8a29e', '#261e15');
    } else if (job === 'lumberjack') {
      const sy = Math.round(swing * 6);
      px(ctx, ix - 1, iy - 7 + sy, '#261e15', 3, 10);
      px(ctx, ix, iy - 6 + sy, '#78350f', 1, 8);
      drawOutlinedRect(ctx, ix + (dir > 0 ? 1 : -5), iy - 7 + sy, 4, 4, '#d6d3d1', '#261e15');
    } else if (job === 'quarry') {
      const sy = Math.round(swing * 6);
      px(ctx, ix - 1, iy - 7 + sy, '#261e15', 3, 10);
      px(ctx, ix, iy - 6 + sy, '#78350f', 1, 8);
      drawOutlinedRect(ctx, ix - 3, iy - 8 + sy, 7, 2, '#94a3b8', '#261e15');
    } else if (job === 'farmer') {
      const sy = Math.round(swing * 4);
      px(ctx, ix - 1, iy - 5 + sy, '#261e15', 2, 10);
      px(ctx, ix, iy - 4 + sy, '#92400e', 1, 8);
      drawOutlinedRect(ctx, ix + (dir > 0 ? 0 : -4), iy + 3 + sy, 4, 2, '#a8a29e', '#261e15');
    } else if (job === 'guard' || job === 'hunter') {
      const thrust = Math.round(Math.max(0, swing) * 4);
      const sx = ix + dir * thrust;
      px(ctx, sx - 1, iy - 12, '#261e15', 3, 17);
      px(ctx, sx, iy - 11, '#78350f', 1, 15);
      drawOutlinedRect(ctx, sx - 1, iy - 15, 3, 4, '#e2e8f0', '#261e15');
    } else if (job === 'fisher') {
      px(ctx, ix, iy - 10, '#78350f', 1, 10);
      px(ctx, ix + dir * 2, iy - 12, '#78350f', 6 * dir, 1);
      px(ctx, ix + dir * 8, iy - 11, '#e0f2fe', 1, 14);
    }
  }

  // 固着植物/真菌的发光地下根须 / 菌丝脉冲连线（高可读性像素细丝 + 游走养分脉冲）
  function drawSessileTendril(ctx, x0, y0, x1, y1, t, seed, profile) {
    const isFungi = !!(profile && profile.isFungi);
    const isOcean = !!(profile && profile.isAquatic);
    const strandDark = isFungi ? 'rgba(120, 53, 15, 0.55)' : (isOcean ? 'rgba(15, 118, 110, 0.55)' : 'rgba(20, 83, 45, 0.55)');
    const strandLite = isFungi ? '#fde68a' : (isOcean ? '#5eead4' : '#86efac');
    const pulseCol = isFungi ? '#fef9c3' : (isOcean ? '#ccfbf1' : '#dcfce7');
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
        ctx.fillStyle = '#261e15';
        ctx.fillRect(pxX - 1, pxY - 1, 4, 4);
        ctx.fillStyle = pulseCol;
        ctx.fillRect(pxX, pxY, 2, 2);
      }
    }
  }

  function drawSpeciesVillager(ctx, v, size, t, species, profile, opts = {}) {
    const isOcean = !!(profile && profile.isAquatic);
    const loco = getSpeciesLocomotion(species, profile);
    const spImg = getSpeciesSprite(species);
    const isMoving = !!opts.isMoving;
    const isSub = size >= 24;
    const jumpDy = v.jumpTimer > 0 ? -Math.sin((v.jumpTimer / 0.45) * Math.PI) * (isSub ? 9 : 5) : 0;

    let drawX = v.x;
    let drawY = v.y + jumpDy;
    let shadowY = v.y + Math.round(size * 0.42);

    if (loco === 'fly') {
      const hover = (isSub ? 7.5 : 5.5) + Math.sin(t * 4.4 + v.seed) * 1.8;
      drawY -= hover;
      shadowY = v.y + Math.round(size * 0.42) + 2;
      drawPixelOvalShadow(ctx, drawX, shadowY, Math.round(size * 0.28), isSub ? 3 : 2);
    } else if (loco === 'swim') {
      drawY += Math.sin(t * 3.2 + v.seed) * 1.4;
      drawPixelOvalShadow(ctx, drawX, shadowY + 2, Math.round(size * 0.30), isSub ? 3 : 2);
    } else if (loco === 'sessile') {
      drawPixelOvalShadow(ctx, drawX, shadowY, Math.round(size * 0.34), isSub ? 3 : 2);
      if (opts.tendrilTarget) {
        drawSessileTendril(ctx, drawX, shadowY, opts.tendrilTarget[0], opts.tendrilTarget[1], t, v.seed, profile);
      }
    } else {
      const hop = isMoving ? -Math.abs(Math.sin(v.phase)) * (isSub ? 2.4 : 1.7) : Math.sin(t * 2.5 + v.seed) * 0.5;
      drawY += hop;
      drawPixelOvalShadow(ctx, drawX, shadowY, Math.round(size * 0.30), isSub ? 3 : 2);
    }

    if (opts.isHovered) {
      ctx.strokeStyle = '#facc15';
      ctx.lineWidth = 1;
      ctx.strokeRect(Math.round(drawX - size * 0.5) - 0.5, Math.round(drawY - size * 0.5) - 0.5, Math.round(size) + 1, Math.round(size) + 1);
    }

    if (spImg) {
      if (loco === 'swim') {
        drawSwimmingSpritePx(ctx, spImg, drawX, drawY, size, size, t + v.seed, 5.2, isSub ? 1.3 : 0.9, v.flipX);
      } else if (loco === 'sessile') {
        drawSwayingSpritePx(ctx, spImg, drawX, drawY, size, size, t, v.seed, v.flipX);
      } else {
        drawCrispSpritePx(ctx, spImg, drawX, drawY, size, size, v.flipX);
      }
    } else {
      const r = Math.max(3, Math.round(size * 0.25));
      drawOutlinedRect(ctx, drawX - r, drawY - r, r * 2, r * 2 + 2, '#0f766e', '#261e15');
      px(ctx, drawX - r + 1, drawY - r - 3, '#fef3c7', r * 2 - 2, 3);
    }

    if (v.carry) {
      const bx = drawX + (v.flipX ? -Math.round(size * 0.36) : Math.round(size * 0.36));
      const by = drawY + Math.round(size * 0.08);
      drawVillagerBundle(ctx, bx, by, v.carry, isOcean);
    }

    if (isSub && opts.showTool) {
      drawVillagerTool(ctx, drawX, drawY, opts.toolKind || v.job, v.workPhase, v.flipX, isOcean);
    } else if (isOcean && opts.isNight) {
      // 水下暗夜携带发光珍珠微光球（绝非火把！）
      const ox = Math.round(drawX + (v.flipX ? -Math.round(size * 0.38) : Math.round(size * 0.38)));
      const oy = Math.round(drawY - 2);
      px(ctx, ox - 1, oy - 1, '#0a161d', 4, 4);
      px(ctx, ox, oy, '#99f6e4', 2, 2);
      px(ctx, ox, oy, '#ffffff', 1, 1);
      drawBayerPixelLight(ctx, ox, oy, isSub ? 9 : 6, 'rgba(94, 234, 212, 0.45)', 0.38);
    }

    if (isSub && v.chatTimer > 0) {
      const bx = Math.round(drawX + 7);
      const by = Math.round(drawY - size * 0.55 - 6);
      if (v.job === 'scholar') {
        px(ctx, bx, by - 2, '#261e15', 3, 7);
        px(ctx, bx - 2, by, '#261e15', 7, 3);
        px(ctx, bx + 1, by - 1, isOcean ? '#5eead4' : '#fef08a', 1, 5);
        px(ctx, bx - 1, by + 1, isOcean ? '#5eead4' : '#fef08a', 5, 1);
      } else {
        drawOutlinedRect(ctx, bx - 4, by - 3, 9, 6, isOcean ? '#f0fdfa' : '#fffbeb', isOcean ? '#0a161d' : '#261e15');
        const dotC = isOcean ? '#0f766e' : '#78350f';
        px(ctx, bx - 2, by, dotC, 1, 1);
        px(ctx, bx, by, dotC, 1, 1);
        px(ctx, bx + 2, by, dotC, 1, 1);
      }
    }
  }

  function updateOverviewVillagers(dt, t, state, viewData) {
    const profile = viewData.profile || {};
    const layout = getOverviewLayout(profile);
    const species = viewData.species;
    const loco = getSpeciesLocomotion(species, profile);
    const pop = Math.max(1, Math.min(16, Math.floor(state.pop || 1)));

    const activeZones = ['farm', 'forest', 'quarry', 'river'].filter(z => {
      if (!isZoneOpen(z, state)) return false;
      const b = state.buildings || {};
      const j = state.jobs || {};
      if (z === 'farm') return (b.farm || 0) > 0 || (j.farmer || 0) > 0 || !!(state.techs && state.techs.farming);
      if (z === 'forest') return true;
      if (z === 'quarry') return (b.quarry_pit || 0) > 0 || (j.quarry || 0) > 0 || !!(state.techs && state.techs.bone_tools);
      if (z === 'river') return (b.hunting_camp || 0) > 0 || (b.palisade || 0) > 0 || (j.hunter || 0) > 0 || (j.guard || 0) > 0 || !!(state.techs && state.techs.club);
      return false;
    });
    // 未解锁区域绝不派小人前往，保底仅走首日开放的原始林地路线
    const routes = activeZones.length ? activeZones : ['forest'];
    const bundleMap = { farm: 'grain', forest: 'log', quarry: (state.techs && state.techs.prospecting) ? 'copper' : 'stone', river: 'fur' };

    while (overviewVillagers.length < pop) {
      const idx = overviewVillagers.length;
      const rz = routes[idx % routes.length];
      const pts = layout.roads[rz] || [[208, 124], [120, 100]];
      const segIdx = Math.floor(idx / routes.length) % (pts.length - 1);
      const frac = ((idx * 0.37) % 0.85) + 0.08;
      const p0 = pts[segIdx], p1 = pts[segIdx + 1];
      const goingBack = (idx % 2 === 1);
      overviewVillagers.push({
        id: villagerIdSeq++,
        routeZone: rz,
        wpIdx: goingBack ? segIdx : segIdx + 1,
        dir: goingBack ? -1 : 1,
        x: p0[0] + (p1[0] - p0[0]) * frac + (Math.random() - 0.5) * 10,
        y: p0[1] + (p1[1] - p0[1]) * frac + (Math.random() - 0.5) * 8,
        speed: 15 + (idx % 4) * 3.5,
        phase: Math.random() * 6,
        carry: goingBack ? (bundleMap[rz] || 'log') : null,
        flipX: false,
        jumpTimer: 0,
        seed: idx * 1.37 + 0.5,
        dustTimer: Math.random() * 0.4
      });
    }
    if (overviewVillagers.length > pop) overviewVillagers.length = pop;

    const isNight = !!viewData.isNight;

    // 固着物种锚点严格限制在已开辟区域内
    const sessileAnchors = [
      [184, 114], [232, 114], [190, 136], [228, 136],
      [96, 74], [116, 84], [166, 108]
    ];
    if (isZoneOpen('farm', state)) sessileAnchors.push([104, 158], [84, 174], [176, 154]);
    if (isZoneOpen('quarry', state)) sessileAnchors.push([312, 74], [336, 82], [250, 106]);
    if (isZoneOpen('river', state)) sessileAnchors.push([312, 156], [334, 170], [258, 134]);

    for (let i = 0; i < overviewVillagers.length; i++) {
      const v = overviewVillagers[i];
      if (v.jumpTimer > 0) v.jumpTimer = Math.max(0, v.jumpTimer - dt);

      if (loco === 'sessile') {
        const a = sessileAnchors[i % sessileAnchors.length];
        v.x = a[0]; v.y = a[1]; v.carry = null;
        continue;
      }

      if (isNight && i < Math.ceil(pop * 0.78)) {
        const ang = (i / Math.max(1, Math.ceil(pop * 0.78))) * Math.PI * 2 + 0.3;
        const tx = layout.firePit[0] + Math.cos(ang) * (20 + (i % 2) * 8);
        const ty = layout.firePit[1] + 8 + Math.sin(ang) * (12 + (i % 2) * 5);
        const dx = tx - v.x, dy = ty - v.y, d = Math.hypot(dx, dy);
        if (d > 2) {
          v.x += (dx / d) * v.speed * dt; v.y += (dy / d) * v.speed * dt;
          v.flipX = dx < 0; v.phase += dt * 7.5;
        } else {
          v.flipX = v.x > layout.firePit[0]; v.carry = null;
        }
        continue;
      }

      if (!routes.includes(v.routeZone)) {
        v.routeZone = routes[i % routes.length];
        const resetPts = layout.roads[v.routeZone] || [[208, 124], [120, 100]];
        v.wpIdx = 1;
        v.dir = 1;
        v.x = resetPts[0][0] + (Math.random() - 0.5) * 14;
        v.y = resetPts[0][1] + (Math.random() - 0.5) * 10;
        v.carry = null;
      }
      const pts = layout.roads[v.routeZone] || [[208, 124], [120, 100]];
      const target = pts[Math.max(0, Math.min(pts.length - 1, v.wpIdx))];
      const tx = target[0] + Math.sin(v.seed * 4) * 5;
      const ty = target[1] + Math.cos(v.seed * 3) * 4;
      const dx = tx - v.x, dy = ty - v.y, d = Math.hypot(dx, dy);

      if (d <= 2.5) {
        v.wpIdx += v.dir;
        if (v.wpIdx >= pts.length) {
          v.wpIdx = pts.length - 2; v.dir = -1;
          v.carry = bundleMap[v.routeZone] || 'log';
        } else if (v.wpIdx < 0) {
          v.wpIdx = 1; v.dir = 1; v.carry = null;
          if (Math.random() < 0.35) v.routeZone = routes[(routes.indexOf(v.routeZone) + 1) % routes.length];
        }
      } else {
        v.x += (dx / d) * v.speed * dt;
        v.y += (dy / d) * v.speed * dt;
        v.flipX = dx < 0;
        v.phase += dt * 8.2;

        v.dustTimer -= dt;
        if (v.dustTimer <= 0) {
          v.dustTimer = 0.48 + Math.random() * 0.35;
          if (loco === 'walk') {
            fxParticles.push({
              zone: 'overview', x: v.x, y: v.y + 6, vx: -dx / d * 3, vy: -3, grav: 0,
              color: '#d6c4a0', size: 1, shape: 'pixel', age: 0, life: 0.32
            });
          } else if (loco === 'swim') {
            fxParticles.push({
              zone: 'overview', x: v.x, y: v.y, vx: 0, vy: -10, grav: 0,
              color: '#ccfbf1', size: 1, shape: 'bubble', age: 0, life: 0.55
            });
          }
        }
      }
    }
  }

  function desiredZoneRoster(zoneId, state, profile) {
    const j = (state && state.jobs) || {};
    const b = (state && state.buildings) || {};
    const techs = (state && state.techs) || {};
    const pop = Math.max(0, state ? (state.pop || 0) : 0);
    const list = [];

    if (zoneId === 'hearth') {
      const hasWorkshop = !!techs.workshop_tech || (b.workshop || 0) > 0;
      const hasSundial = !!techs.sundial || (b.elder_circle || 0) > 0 || (b.totem || 0) > 0;
      const idleN = Math.min(4, Math.max(pop > 0 ? 1 : 0, j.idle || 0));
      for (let i = 0; i < idleN; i++) list.push({ job: 'idle', role: 'warm' });
      const craftN = hasWorkshop ? Math.min(3, (j.crafter || 0) || ((b.workshop || 0) > 0 && pop > 0 ? 1 : 0)) : 0;
      for (let i = 0; i < craftN; i++) list.push({ job: 'crafter', role: 'anvil' });
      const schN = hasSundial ? Math.min(3, (j.scholar || 0) || ((b.elder_circle || 0) > 0 && pop > 0 ? 1 : 0)) : 0;
      for (let i = 0; i < schN; i++) list.push({ job: 'scholar', role: 'sundial' });
      const guardN = Math.min(3, j.guard || 0);
      for (let i = 0; i < guardN; i++) list.push({ job: 'guard', role: 'patrol' });
    } else if (zoneId === 'farm') {
      const activePlots = getFarmActivePlots(state);
      const hasGranary = (b.granary || 0) > 0 || (b.shed || 0) > 0;
      let n = profile && profile.hideFarmer
        ? Math.min(5, Math.max((b.farm || 0) > 0 ? 1 : 0, Math.min(3, (j.idle || 0) + (b.farm || 0))))
        : Math.min(6, (j.farmer || 0));
      if (n === 0 && pop > 0 && activePlots > 0) n = 1;
      for (let i = 0; i < n; i++) {
        const role = (hasGranary && i % 3 === 2) ? 'haul' : (i % 2 === 0 ? 'hoe' : 'water');
        list.push({ job: (profile && profile.hideFarmer) ? 'idle' : 'farmer', role });
      }
    } else if (zoneId === 'forest') {
      const hasCamp = (b.lumber_camp || 0) > 0;
      let n = Math.min(6, j.lumberjack || 0);
      if (n === 0 && pop > 0) n = 1;
      for (let i = 0; i < n; i++) {
        list.push({ job: 'lumberjack', role: (hasCamp && i % 3 === 2) ? 'haul' : 'chop' });
      }
    } else if (zoneId === 'quarry') {
      const hasPit = (b.quarry_pit || 0) > 0;
      const hasCopper = !!techs.prospecting || (b.copper_mine || 0) > 0;
      let n = Math.min(6, j.quarry || 0);
      if (n === 0 && pop > 0) n = 1;
      for (let i = 0; i < n; i++) {
        const role = (hasPit && i % 3 === 2) ? 'haul' : (i % 2 === 1 && hasCopper ? 'copper' : 'flint');
        list.push({ job: 'quarry', role });
      }
    } else if (zoneId === 'river') {
      let huntN = Math.min(4, j.hunter || 0);
      const guardN = Math.min(3, j.guard || 0);
      if (huntN === 0 && guardN === 0 && pop > 0) huntN = 1;
      for (let i = 0; i < huntN; i++) list.push({ job: 'hunter', role: i % 2 === 0 ? 'fish' : 'stalk' });
      for (let i = 0; i < guardN; i++) list.push({ job: 'guard', role: 'patrol' });
    }
    return list;
  }

  function makeSubVillager(zoneId, spec, idx) {
    let x = 208, y = 134;
    if (zoneId === 'hearth') {
      const L = STONE_LAYOUTS.map_stone_hearth;
      if (spec.role === 'anvil') { x = L.anvilPos[0] + 24 + (idx % 2) * 14; y = L.anvilPos[1] + 6 + (idx % 2) * 8; }
      else if (spec.role === 'sundial') { x = L.sundialPos[0] - 24 + (idx % 2) * 34; y = L.sundialPos[1] + 24 + idx * 6; }
      else if (spec.role === 'patrol') { x = L.guardPatrol[idx % L.guardPatrol.length][0]; y = L.guardPatrol[idx % L.guardPatrol.length][1]; }
      else {
        const ang = idx * 1.55 + 0.5;
        x = L.firePit[0] + Math.cos(ang) * 38;
        y = L.firePit[1] + 10 + Math.sin(ang) * 20;
      }
    } else if (zoneId === 'farm') {
      const plots = STONE_LAYOUTS.map_stone_farm.cropPlots;
      const p = plots[idx % plots.length];
      x = spec.role === 'haul' ? 148 : p.cx;
      y = 114 + (idx % 2 === 0 ? -4 : 6);
    } else if (zoneId === 'forest') {
      const trees = STONE_LAYOUTS.map_stone_forest.harvestTrees;
      const tr = trees[idx % trees.length];
      x = spec.role === 'haul' ? 186 : tr.trunkBase[0] + (idx % 2 === 0 ? -20 : 20);
      y = spec.role === 'haul' ? 156 : tr.trunkBase[1] + 12;
    } else if (zoneId === 'quarry') {
      const L = STONE_LAYOUTS.map_stone_quarry;
      if (spec.role === 'copper') { x = L.copperVein.x + (idx % 2 === 0 ? -18 : 18); y = 128 + (idx % 2) * 12; }
      else if (spec.role === 'haul') { x = 166; y = 166; }
      else { x = L.flintVein.x + 22 + (idx % 2) * 18; y = 124 + (idx % 2) * 10; }
    } else if (zoneId === 'river') {
      if (spec.role === 'fish') { x = 186 + (idx % 2) * 14; y = 148 + idx * 10; }
      else if (spec.role === 'stalk') { x = 264 + idx * 18; y = 112 + (idx % 2) * 24; }
      else { x = 236 + idx * 24; y = 164; }
    }
    return {
      id: villagerIdSeq++,
      job: spec.job,
      role: spec.role,
      x, y,
      flipX: false,
      phase: Math.random() * 6,
      workPhase: Math.random() * 6,
      carry: null,
      jumpTimer: 0,
      inspireCd: 0,
      chatTimer: 0,
      stateTimer: 1.5 + Math.random() * 3,
      seed: idx * 1.71 + Math.random(),
      taskText: '正在忙碌'
    };
  }

  function updateSubVillagers(zoneId, dt, t, state, viewData) {
    const profile = viewData.profile || {};
    const species = viewData.species;
    const loco = getSpeciesLocomotion(species, profile);
    const isOcean = !!profile.isAquatic;
    const techs = (state && state.techs) || {};
    const roster = desiredZoneRoster(zoneId, state, profile);
    const list = subVillagers[zoneId];

    const next = [];
    const used = new Set();
    for (let i = 0; i < roster.length; i++) {
      const spec = roster[i];
      let matchIdx = -1;
      for (let k = 0; k < list.length; k++) {
        if (!used.has(k) && list[k].job === spec.job && list[k].role === spec.role) {
          matchIdx = k; break;
        }
      }
      if (matchIdx >= 0) {
        used.add(matchIdx);
        next.push(list[matchIdx]);
      } else {
        next.push(makeSubVillager(zoneId, spec, i));
      }
    }
    subVillagers[zoneId] = next;

    const raid = state && state.raid;
    const raidHere = raid && raid.phase === 'active' && raid.zone === zoneId;

    for (let i = 0; i < next.length; i++) {
      const v = next[i];
      if (v.jumpTimer > 0) v.jumpTimer = Math.max(0, v.jumpTimer - dt);
      if (v.inspireCd > 0) v.inspireCd = Math.max(0, v.inspireCd - dt);
      if (v.chatTimer > 0) v.chatTimer = Math.max(0, v.chatTimer - dt);
      v.stateTimer -= dt;

      const prevSin = Math.sin(v.workPhase);
      v.workPhase += dt * (v.job === 'crafter' ? 7.2 : 5.8);
      const curSin = Math.sin(v.workPhase);
      const struck = prevSin < 0.7 && curSin >= 0.7;

      if (raidHere && v.job === 'guard') {
        const rx = zoneId === 'hearth' ? 328 : 276;
        const ry = zoneId === 'hearth' ? 168 : 138;
        const dx = rx - 22 - v.x, dy = ry + (i - 0.5) * 12 - v.y;
        const d = Math.hypot(dx, dy);
        if (d > 4 && loco !== 'sessile') {
          v.x += (dx / d) * 38 * dt; v.y += (dy / d) * 38 * dt;
          v.phase += dt * 11;
        }
        v.flipX = false;
        v.taskText = '正在迎击袭扰！';
        if (struck) {
          spawnFxBurst(zoneId, v.x + 14, v.y - 4, ['#fef08a', '#fb7185', '#ffffff'], 4, { spdMin: 18, spdSpan: 24, life: 0.3 });
        }
        continue;
      }

      if (zoneId === 'hearth') {
        const L = STONE_LAYOUTS.map_stone_hearth;
        if (v.role === 'anvil') {
          v.flipX = v.x > L.anvilPos[0];
          v.taskText = isOcean ? '正在礁砧打磨' : '正在打制石器';
          if (struck) {
            spawnFxBurst('hearth', L.anvilPos[0] + (Math.random() - 0.5) * 6, L.anvilPos[1] - 4, isOcean ? ['#99f6e4', '#5eead4', '#e0f2fe'] : ['#fef08a', '#fb923c', '#f97316'], 3, { spdMin: 16, spdSpan: 24, vyBias: -24, life: 0.34 });
          }
        } else if (v.role === 'sundial') {
          v.taskText = isOcean ? '正在观潮刻石' : '正在观晷研习';
          if (loco !== 'sessile') {
            const pxX = L.sundialPos[0] + Math.cos(t * 0.65 + v.seed) * 26;
            const pyY = L.sundialPos[1] + 24 + Math.sin(t * 0.65 + v.seed) * 8;
            v.flipX = pxX < v.x;
            v.x += (pxX - v.x) * Math.min(1, dt * 3);
            v.y += (pyY - v.y) * Math.min(1, dt * 3);
            v.phase += dt * 5;
          }
          if (v.stateTimer <= 0) {
            v.stateTimer = 4.2 + Math.random() * 3.5;
            v.chatTimer = 1.6;
            spawnFxBurst('hearth', v.x, v.y - 16, ['#fef08a', '#99f6e4'], 3, { shape: 'star', spdMin: 8, spdSpan: 12, vyBias: -14, grav: 0, life: 0.65 });
          }
        } else if (v.role === 'patrol') {
          const pt = L.guardPatrol[Math.floor((t * 0.35 + i) % L.guardPatrol.length)];
          v.taskText = isOcean ? '持珊瑚矛巡礁' : '持矛外围巡逻';
          if (loco !== 'sessile') {
            const dx = pt[0] - v.x, dy = pt[1] - v.y, d = Math.hypot(dx, dy);
            if (d > 2) {
              v.x += (dx / d) * 20 * dt; v.y += (dy / d) * 20 * dt;
              v.flipX = dx < 0; v.phase += dt * 7;
            }
          }
        } else {
          v.flipX = v.x > L.firePit[0];
          if (!techs.fire) {
            v.taskText = isOcean ? '整理浅礁空地' : '整理初始营地';
          } else {
            v.taskText = viewData.isNight
              ? (isOcean ? '围聚热泉取暖' : '围火夜话取暖')
              : (isOcean ? '整理礁穴物资' : '整理营地物资');
          }
          if (v.stateTimer <= 0) {
            v.stateTimer = 4.5 + Math.random() * 4.5;
            v.chatTimer = 1.8;
          }
        }
      } else if (zoneId === 'farm') {
        const L = STONE_LAYOUTS.map_stone_farm;
        const activePlotCount = Math.max(1, getFarmActivePlots(state));
        const plot = L.cropPlots[i % activePlotCount];

        if (v.role === 'haul' && loco !== 'sessile') {
          const toGranary = v.carry != null;
          const tx = toGranary ? 101 : plot.cx;
          const ty = toGranary ? 96 : 114;
          const dx = tx - v.x, dy = ty - v.y, d = Math.hypot(dx, dy);
          v.taskText = toGranary
            ? (isOcean ? '搬运藻贝入冷窖' : '搬运收成入仓')
            : (isOcean ? '巡礁采收藻贝' : '巡田收割食粮');
          if (d < 3) v.carry = toGranary ? null : 'grain';
          else { v.x += (dx / d) * 24 * dt; v.y += (dy / d) * 24 * dt; v.flipX = dx < 0; v.phase += dt * 8; }
        } else {
          const targetX = plot.cx + (i % 2 === 0 ? -12 : 12);
          const targetY = plot.row === 0 ? 105 : 122;
          if (loco !== 'sessile') {
            const dx = targetX - v.x, dy = targetY - v.y, d = Math.hypot(dx, dy);
            if (d > 2) {
              v.x += (dx / d) * 22 * dt; v.y += (dy / d) * 22 * dt;
              v.flipX = dx < 0; v.phase += dt * 7;
            } else {
              v.flipX = v.x > plot.cx;
            }
          }
          if (v.role === 'water') {
            v.taskText = isOcean ? '导流照料藻田' : '引水浇灌农田';
            if (struck) {
              spawnFxBurst('farm', plot.cx + (Math.random() - 0.5) * 16, plot.cy, isOcean ? ['#5eead4', '#ccfbf1', '#e0f2fe'] : ['#38bdf8', '#bae6fd', '#e0f2fe'], 3, { spdMin: 10, spdSpan: 14, vyBias: -14, life: 0.36 });
            }
          } else {
            v.taskText = isOcean
              ? '照料潮汐藻贝池'
              : (profile.isFungi ? '照料腐木菌床' : (profile.isCarnivore ? '翻烤烟熏肉架' : '挥锄松土耕作'));
            if (struck) {
              spawnFxBurst('farm', v.x + (v.flipX ? -10 : 10), v.y + 4, isOcean ? ['#2dd4bf', '#99f6e4', '#ccfbf1'] : ['#a16207', '#d97706', '#fef08a'], 2, { spdMin: 8, spdSpan: 14, vyBias: -14, life: 0.32 });
            }
          }
        }
      } else if (zoneId === 'forest') {
        const L = STONE_LAYOUTS.map_stone_forest;
        const treeIdx = i % L.harvestTrees.length;
        const tr = L.harvestTrees[treeIdx];
        if (v.role === 'haul' && loco !== 'sessile') {
          const toYard = v.carry != null;
          const tx = toYard ? L.timberYard.x + 12 : tr.trunkBase[0];
          const ty = toYard ? L.timberYard.y + 4 : tr.trunkBase[1] + 12;
          const dx = tx - v.x, dy = ty - v.y, d = Math.hypot(dx, dy);
          v.taskText = isOcean ? '搬运巨藻韧木' : '搬运原木入堆';
          if (d < 3.5) v.carry = toYard ? null : 'log';
          else { v.x += (dx / d) * 22 * dt; v.y += (dy / d) * 22 * dt; v.flipX = dx < 0; v.phase += dt * 8; }
        } else {
          v.flipX = v.x > tr.trunkBase[0];
          v.taskText = techs.stone_axe
            ? (isOcean ? '礁刃收割巨藻' : '挥斧伐木采材')
            : (isOcean ? '捡取漂浮断藻' : '拾取林下枯枝');
          if (struck) {
            sceneSim.forestTreeShake[treeIdx] = Math.max(sceneSim.forestTreeShake[treeIdx], 0.16);
            spawnFxBurst('forest', tr.trunkBase[0] + (v.flipX ? 6 : -6), tr.trunkBase[1] - 4, isOcean ? ['#5eead4', '#84cc16', '#ccfbf1'] : ['#b45309', '#fde68a', '#4ade80'], 3, { spdMin: 14, spdSpan: 22, vyBias: -16, life: 0.38 });
          }
        }
      } else if (zoneId === 'quarry') {
        const L = STONE_LAYOUTS.map_stone_quarry;
        const isCopper = v.role === 'copper';
        const node = isCopper ? L.copperVein : L.flintVein;
        if (v.role === 'haul' && loco !== 'sessile') {
          const toYard = v.carry != null;
          const tx = toYard ? L.stonePad.x + 14 : 210;
          const ty = toYard ? L.stonePad.y + 4 : 134;
          const dx = tx - v.x, dy = ty - v.y, d = Math.hypot(dx, dy);
          v.taskText = isOcean ? '搬运玄武礁石' : '搬运石块堆放';
          if (d < 3.5) v.carry = toYard ? null : (techs.prospecting ? 'copper' : 'stone');
          else { v.x += (dx / d) * 20 * dt; v.y += (dy / d) * 20 * dt; v.flipX = dx < 0; v.phase += dt * 7.5; }
        } else {
          v.flipX = v.x > node.x;
          v.taskText = isCopper
            ? (isOcean ? '撬采热泉铜脉' : '挥镐开采铜脉')
            : (isOcean ? '撬采火山岩块' : '挥镐撬采岩块');
          if (struck) {
            const cols = isCopper ? ['#2dd4bf', '#fef08a', '#5eead4'] : (isOcean ? ['#94a3b8', '#5eead4', '#e2e8f0'] : ['#d6d3d1', '#a8a29e', '#fef9c3']);
            spawnFxBurst('quarry', node.x + (Math.random() - 0.5) * 14, node.y + 18, cols, 3, { spdMin: 16, spdSpan: 24, vyBias: -20, life: 0.36 });
          }
        }
      } else if (zoneId === 'river') {
        const L = STONE_LAYOUTS.map_stone_river;
        if (v.role === 'fish') {
          v.flipX = true;
          v.taskText = isOcean ? '洋流张网捕鱼' : '河湾甩竿捕鱼';
          if (v.stateTimer <= 0) {
            v.stateTimer = 3.0 + Math.random() * 2.4;
            spawnRipple('river', L.fishEddy.x + (Math.random() - 0.5) * 18, L.fishEddy.y + (Math.random() - 0.5) * 10, '#e0f2fe');
            if (Math.random() < 0.45) {
              spawnFxBurst('river', L.fishEddy.x, L.fishEddy.y, ['#bae6fd', '#ffffff', '#38bdf8'], 4, { spdMin: 12, spdSpan: 18, vyBias: -24, life: 0.42 });
            }
          }
        } else if (v.role === 'stalk') {
          v.taskText = isOcean ? '礁滩潜行伏猎' : '草丛潜行追猎';
          if (loco !== 'sessile') {
            const pt = L.preySpawns[Math.floor((t * 0.28 + i) % L.preySpawns.length)];
            const dx = pt[0] - v.x, dy = pt[1] - v.y, d = Math.hypot(dx, dy);
            if (d > 3) { v.x += (dx / d) * 20 * dt; v.y += (dy / d) * 20 * dt; v.flipX = dx < 0; v.phase += dt * 7; }
          }
        } else {
          v.taskText = isOcean ? '海沟礁阵巡逻' : '河岸哨戒巡逻';
          if (loco !== 'sessile') {
            const pxX = 250 + Math.sin(t * 0.6 + v.seed) * 44;
            const pyY = 162 + Math.cos(t * 0.5 + v.seed) * 12;
            v.flipX = pxX < v.x;
            v.x += (pxX - v.x) * Math.min(1, dt * 3);
            v.y += (pyY - v.y) * Math.min(1, dt * 3);
            v.phase += dt * 6;
          }
        }
      }
    }
  }

  // =========================================================================
  // 7. 后台更新所有子场景动态机会/险情
  // =========================================================================
  function stepSceneDynamics(dt, t, state, viewData) {
    const profile = (viewData && viewData.profile) || {};
    const season = (viewData && viewData.season) || { id: 'spring' };
    const weather = (viewData && viewData.weather) || { id: 'sunny' };
    const b = (state && state.buildings) || {};
    const techs = (state && state.techs) || {};

    sceneSim.canalSplash = Math.max(0, sceneSim.canalSplash - dt);
    sceneSim.granaryFlash = Math.max(0, sceneSim.granaryFlash - dt);
    sceneSim.quarryFlintFlash = Math.max(0, sceneSim.quarryFlintFlash - dt);
    sceneSim.quarryCopperFlash = Math.max(0, sceneSim.quarryCopperFlash - dt);
    sceneSim.hearthFireFlare = Math.max(0, sceneSim.hearthFireFlare - dt);
    sceneSim.hearthPioneerFlash = Math.max(0, sceneSim.hearthPioneerFlash - dt);
    sceneSim.hearthAnvilFlash = Math.max(0, sceneSim.hearthAnvilFlash - dt);
    sceneSim.hearthSundialFlash = Math.max(0, sceneSim.hearthSundialFlash - dt);
    sceneSim.raidHitFlash = Math.max(0, sceneSim.raidHitFlash - dt);
    for (let i = 0; i < 3; i++) sceneSim.forestTreeShake[i] = Math.max(0, sceneSim.forestTreeShake[i] - dt);

    // 1. 农田 6 块作物生长（仅在研究原始农耕后逐块生长）
    const activePlots = getFarmActivePlots(state);
    const irrMult = (state && state.canalBoostTimer > 0 ? 1.65 : 1.0) * (1 + (b.irrigation || 0) * 0.25);
    const seasonSpeed = season.id === 'winter' ? 0.52 : (season.id === 'autumn' ? 1.25 : 1.0);
    for (let i = 0; i < sceneSim.farmPlots.length; i++) {
      const ps = sceneSim.farmPlots[i];
      ps.harvestFlash = Math.max(0, ps.harvestFlash - dt);
      ps.waterSplash = Math.max(0, ps.waterSplash - dt);
      if (i < activePlots && ps.growth < 1) {
        ps.growth = Math.min(1, ps.growth + dt * 0.042 * irrMult * seasonSpeed);
      }
    }

    // 2. 农田害虫 / 海胆藻害（仅在已开垦田畦上出现）
    if (activePlots <= 0) {
      sceneSim.farmPest.active = false;
    } else if (!sceneSim.farmPest.active) {
      sceneSim.farmPest.cooldown -= dt;
      if (sceneSim.farmPest.cooldown <= 0) {
        sceneSim.farmPest.active = true;
        sceneSim.farmPest.plotIdx = Math.floor(Math.random() * activePlots);
        sceneSim.farmPest.timer = 26;
      }
    } else {
      if (sceneSim.farmPest.plotIdx >= activePlots) {
        sceneSim.farmPest.active = false;
      } else {
        sceneSim.farmPest.timer -= dt;
        if (sceneSim.farmPest.timer <= 0) {
          sceneSim.farmPest.active = false;
          sceneSim.farmPest.cooldown = 22 + Math.random() * 10;
        }
      }
    }

    // 3. 林地野果/礁贝刷新 & 陆地旱季林缘火星（水下绝对禁火，且需已解锁生火！）
    if (!sceneSim.forestForage.active) {
      sceneSim.forestForage.respawn -= dt;
      if (sceneSim.forestForage.respawn <= 0) sceneSim.forestForage.active = true;
    }
    if (!profile.isAquatic && techs.fire) {
      if (!sceneSim.forestFire.active) {
        const dryMult = (weather.id === 'drought' || season.id === 'summer') ? 1.8 : 0.45;
        sceneSim.forestFire.cooldown -= dt * dryMult;
        if (sceneSim.forestFire.cooldown <= 0) {
          sceneSim.forestFire.active = true;
          sceneSim.forestFire.spotIdx = Math.floor(Math.random() * STONE_LAYOUTS.map_stone_forest.wildfireSpots.length);
          sceneSim.forestFire.timer = 22;
        }
      } else {
        sceneSim.forestFire.timer -= dt;
        if (sceneSim.forestFire.timer <= 0) {
          sceneSim.forestFire.active = false;
          sceneSim.forestFire.cooldown = 34 + Math.random() * 16;
        }
      }
    } else {
      sceneSim.forestFire.active = false;
    }

    // 4. 采石场松动落石（仅在矿崖已开辟后生效）
    if (!isZoneOpen('quarry', state)) {
      sceneSim.quarryRockfall.active = false;
    } else if (!sceneSim.quarryRockfall.active) {
      sceneSim.quarryRockfall.cooldown -= dt;
      if (sceneSim.quarryRockfall.cooldown <= 0) {
        sceneSim.quarryRockfall.active = true;
        sceneSim.quarryRockfall.spotIdx = Math.floor(Math.random() * STONE_LAYOUTS.map_stone_quarry.rockfallSpots.length);
        sceneSim.quarryRockfall.timer = 24;
      }
    } else {
      sceneSim.quarryRockfall.timer -= dt;
      if (sceneSim.quarryRockfall.timer <= 0) {
        sceneSim.quarryRockfall.active = false;
        sceneSim.quarryRockfall.cooldown = 26 + Math.random() * 12;
      }
    }

    // 5. 洄水鱼群与猎物/礁蟹群（仅在河岸猎场已开辟后生效）
    if (!sceneSim.riverFishJump.active) {
      sceneSim.riverFishJump.nextIn -= dt;
      if (sceneSim.riverFishJump.nextIn <= 0) {
        sceneSim.riverFishJump.active = true;
        sceneSim.riverFishJump.t = 0;
        sceneSim.riverFishJump.x = STONE_LAYOUTS.map_stone_river.fishEddy.x + (Math.random() - 0.5) * 24;
        sceneSim.riverFishJump.y = STONE_LAYOUTS.map_stone_river.fishEddy.y + (Math.random() - 0.5) * 10;
        spawnRipple('river', sceneSim.riverFishJump.x, sceneSim.riverFishJump.y, '#e0f2fe');
      }
    } else {
      sceneSim.riverFishJump.t += dt;
      if (sceneSim.riverFishJump.t >= 0.72) {
        spawnRipple('river', sceneSim.riverFishJump.x + 12, sceneSim.riverFishJump.y, '#bae6fd');
        sceneSim.riverFishJump.active = false;
        sceneSim.riverFishJump.nextIn = 2.6 + Math.random() * 2.5;
      }
    }

    const prey = sceneSim.riverPrey;
    const spawns = STONE_LAYOUTS.map_stone_river.preySpawns;
    if (!isZoneOpen('river', state)) {
      prey.active = false;
    } else if (prey.active) {
      prey.life -= dt;
      prey.moveTimer -= dt;
      if (prey.moveTimer <= 0) {
        prey.moveTimer = 2.6 + Math.random() * 2.2;
        const p = spawns[Math.floor(Math.random() * spawns.length)];
        prey.tx = p[0] + (Math.random() - 0.5) * 12;
        prey.ty = p[1] + (Math.random() - 0.5) * 8;
      }
      const dx = prey.tx - prey.x, dy = prey.ty - prey.y, d = Math.hypot(dx, dy);
      if (d > 2) {
        prey.x += (dx / d) * 18 * dt;
        prey.y += (dy / d) * 18 * dt;
        prey.flipX = dx < 0;
      }
      if (prey.life <= 0) {
        prey.active = false;
        prey.cooldown = 18 + Math.random() * 8;
      }
    } else {
      prey.cooldown -= dt;
      if (prey.cooldown <= 0) {
        const p = spawns[Math.floor(Math.random() * spawns.length)];
        prey.active = true;
        prey.x = p[0]; prey.y = p[1];
        prey.tx = p[0]; prey.ty = p[1];
        prey.life = 19;
        prey.moveTimer = 2.0;
      }
    }
  }

  // 总览区实况提示徽标（未开辟区域绝对不显示任何警报或亮点徽标！）
  function getOverviewZoneAlert(zoneId, state, viewData) {
    if (!isZoneOpen(zoneId, state)) return null;
    const profile = (viewData && viewData.profile) || {};
    const isOcean = !!profile.isAquatic;
    const raid = viewData && viewData.raid;
    if (raid && raid.phase !== 'none' && raid.zone === zoneId) {
      return { text: raid.phase === 'warn' ? `⚠ 预警:${raid.name}` : '⚠ 袭扰! 击退', tone: 'danger' };
    }
    if (zoneId === 'farm') {
      const activeN = getFarmActivePlots(state);
      if (activeN <= 0) return null;
      if (sceneSim.farmPest.active && sceneSim.farmPest.plotIdx < activeN) return { text: isOcean ? '🟣 清理海胆' : '🐛 田间除害', tone: 'warn' };
      const hasRipe = sceneSim.farmPlots.slice(0, activeN).some(p => p.growth >= 0.85);
      if (hasRipe) {
        const txt = isOcean ? '✨ 藻贝可收' : (profile.isFungi ? '🍄 菌床熟收' : (profile.isCarnivore ? '🥩 熏肉已成' : '✨ 熟穗可收'));
        return { text: txt, tone: 'gold' };
      }
    } else if (zoneId === 'forest') {
      if (sceneSim.forestFire.active && !isOcean) return { text: '🔥 林缘火星', tone: 'danger' };
      if (sceneSim.forestForage.active) return { text: isOcean ? '🐚 采摘礁贝' : '🫐 林间野果', tone: 'gold' };
    } else if (zoneId === 'quarry') {
      if (sceneSim.quarryRockfall.active) return { text: isOcean ? '🪨 排险清礁' : '🪨 松动落石', tone: 'warn' };
      if (state && state.techs && state.techs.prospecting) return { text: isOcean ? '✨ 热泉铜脉' : '✨ 铜脉闪光', tone: 'teal' };
    } else if (zoneId === 'river') {
      if (sceneSim.riverPrey.active) {
        return { text: isOcean ? '🦀 礁滩伏猎' : '🦌 猎物出没', tone: 'gold' };
      }
    }
    return null;
  }

  // =========================================================================
  // 8. 总览视图渲染（Overview — 陆地与水栖双总览无缝支持）
  // =========================================================================
  function renderOverview(ctx, dt, t, state, viewData, isDedicatedMap) {
    const profile = viewData.profile || {};
    const layout = getOverviewLayout(profile);
    const b = (state && state.buildings) || {};
    const techs = (state && state.techs) || {};
    const isOcean = !!profile.isAquatic;
    const isNight = !!viewData.isNight;
    const seasonId = (viewData.season && viewData.season.id) || 'spring';
    const Z = layout.zones;

    // 1. 农田/藻贝田条纹 + 粮仓/冷流储鲜窖（仅开辟农田后显示）
    const farmOpen = isZoneOpen('farm', state);
    const farmN = farmOpen ? Math.min(5, b.farm || 0) : 0;
    if (farmN > 0) {
      const sb = Z.farm.soilBounds;
      const cropCol = isOcean ? '#2dd4bf'
        : (profile.isFungi ? '#f59e0b'
          : (profile.isCarnivore ? '#b91c1c'
            : (seasonId === 'winter' ? '#b89b5e' : (seasonId === 'autumn' ? '#eab308' : '#4ade80'))));
      for (let i = 0; i < farmN; i++) {
        const rx = sb[0] + 18 + (i % 2) * 58;
        const ry = sb[1] + 12 + Math.floor(i / 2) * 18;
        drawOutlinedRect(ctx, rx, ry, 46, 12, isOcean ? '#0f766e' : '#582f0e', isOcean ? '#0a161d' : '#261e15');
        for (let r = 0; r < 3; r++) {
          px(ctx, rx + 3, ry + 2 + r * 3, cropCol, 40, 2);
          if (seasonId === 'winter' && !isOcean) {
            px(ctx, rx + 6 + r * 11, ry + 2 + r * 3, '#f1f5f9', 4, 1);
          }
        }
      }
      if ((b.granary || 0) > 0) {
        if (isOcean) {
          drawOceanColdVault(ctx, sb[0] + 29, sb[1] - 2, b.granary, isNight, false, 0.56);
        } else {
          drawOutlinedRect(ctx, sb[0] + 22, sb[1] - 3, 14, 9, '#b45309', '#261e15');
          drawPitchedRoof(ctx, sb[0] + 29, sb[1] - 9, 2, 9, 6, '#f59e0b', '#fef08a', '#b45309', '#261e15');
        }
      }
    }

    // 2. 林地伐木柴堆 / 海底捆扎巨藻束
    if ((b.lumber_camp || 0) > 0) {
      const [lx, ly] = Z.forest.timberPos;
      const stacks = Math.min(3, b.lumber_camp);
      for (let i = 0; i < stacks; i++) {
        if (isOcean) {
          drawOceanKelpBundle(ctx, lx - 6 + i * 12, ly + (i % 2) * 4, 0.65);
        } else {
          drawOutlinedRect(ctx, lx - 10 + i * 11, ly + (i % 2) * 3, 10, 5, '#92400e', '#261e15');
          px(ctx, lx - 9 + i * 11, ly + 1 + (i % 2) * 3, '#d97706', 8, 2);
        }
      }
    }

    // 3. 采石矿崖：铜脉闪烁与矿洞口（仅开辟矿崖且解锁探矿/矿井后显示）
    if (isZoneOpen('quarry', state)) {
      if (techs.prospecting || (b.copper_mine || 0) > 0) {
        for (let i = 0; i < Z.quarry.oreGlints.length; i++) {
          const [ox, oy] = Z.quarry.oreGlints[i];
          px(ctx, ox - 2, oy - 1, '#0d9488', 5, 3);
          px(ctx, ox - 1, oy - 1, '#5eead4', 3, 2);
          if (Math.sin(t * 4.5 + i * 2.1) > 0.3) {
            px(ctx, ox, oy - 2, '#fef9c3', 1, 5);
            px(ctx, ox - 2, oy, '#fef9c3', 5, 1);
          }
        }
      }
      if ((b.copper_mine || 0) > 0) {
        const [mx, my] = Z.quarry.minePos;
        if (isOcean) {
          drawOceanBasaltMineArch(ctx, mx, my + 4, t, isNight, 0.56);
        } else {
          drawOutlinedRect(ctx, mx - 8, my - 6, 16, 12, '#78350f', '#261e15');
          px(ctx, mx - 5, my - 3, '#1c1917', 10, 9);
          px(ctx, mx - 7, my - 5, '#d97706', 14, 2);
          if (isNight) drawBayerPixelLight(ctx, mx, my + 2, 14, 'rgba(251,191,36,0.55)', 0.45);
        }
      }
    }

    // 4. 河岸木栅哨塔与渔猎营 / 海沟珊瑚哨戒阵与渔猎站（仅开辟河岸后显示）
    if (isZoneOpen('river', state)) {
      if ((b.palisade || 0) > 0) {
        const [tx, ty] = Z.river.towerPos;
        if (isOcean) {
          drawOceanReefTower(ctx, tx + 6, ty + 2, t, isNight, 0.65);
        } else {
          for (let i = 0; i < 5; i++) {
            drawOutlinedRect(ctx, tx - 14 + i * 5, ty + 2, 3, 10, '#78350f', '#261e15');
          }
          drawOutlinedRect(ctx, tx + 10, ty - 10, 10, 19, '#92400e', '#261e15');
          drawPitchedRoof(ctx, tx + 15, ty - 16, 2, 8, 6, '#d97706', '#fbbf24', '#92400e', '#261e15');
          if (isNight) drawBayerPixelLight(ctx, tx + 15, ty - 12, 16, 'rgba(251,191,36,0.55)', 0.45);
        }
      }
      if ((b.hunting_camp || 0) > 0) {
        const [cx, cy] = Z.river.campPos;
        if (isOcean) {
          drawOceanFishingPavilion(ctx, cx, cy, 0.62);
        } else {
          drawPitchedRoof(ctx, cx, cy - 6, 2, 7, 8, '#b45309', '#fde68a', '#78350f', '#261e15');
        }
      }
    }

    // 5. 核心聚落：8 坑位有机草棚/礁穴 + 日晷/潮汐石标 + 图腾/潮汐石碑 + 工坊 + 陶窑/熔铸室 + 中央篝火/热泉
    const hZ = Z.hearth;
    const hutCount = techs.shelter ? Math.min(hZ.hutSlots.length, b.housing || 0) : 0;
    for (let i = 0; i < hutCount; i++) {
      if (hZ.hutSlots[i][1] < layout.firePit[1]) {
        drawPixelShelter(ctx, hZ.hutSlots[i][0], hZ.hutSlots[i][1], profile, isNight, 0.85);
      }
    }
    if (techs.sundial || (b.elder_circle || 0) > 0) {
      const [sx, sy] = hZ.sundialPos;
      if (isOcean) {
        drawPitchedRoof(ctx, sx, sy - 11, 1, 3, 12, '#1e3a46', '#4a6b78', '#122630', '#0a161d');
        px(ctx, sx - 1, sy - 7, '#5eead4', 3, 1);
        px(ctx, sx - 1, sy - 4, '#2dd4bf', 3, 1);
      } else {
        drawPitchedRoof(ctx, sx, sy - 9, 1, 2, 10, '#78716c', '#e7e5e4', '#57534e', '#261e15');
      }
    }
    if ((b.totem || 0) > 0) {
      const [tx, ty] = hZ.totemPos;
      if (isOcean) {
        drawPitchedRoof(ctx, tx, ty - 13, 1, 3, 15, '#1c3540', '#4a6b78', '#10222b', '#0a161d');
        drawOutlinedRect(ctx, tx - 4, ty - 8, 8, 2, '#0f766e', '#0a161d');
        px(ctx, tx - 1, ty - 14, '#5eead4', 2, 2);
      } else {
        drawOutlinedRect(ctx, tx - 2, ty - 11, 4, 13, '#78350f', '#261e15');
        drawOutlinedRect(ctx, tx - 5, ty - 9, 10, 3, '#f59e0b', '#261e15');
      }
    }
    if ((b.workshop || 0) > 0) {
      const [wx, wy] = hZ.workshopPos;
      if (isOcean) {
        drawPixelOval(ctx, wx - 2, wy + 1, 6, 3, '#243b46', '#64748b', '#14242c', '#0a161d');
        drawPixelOval(ctx, wx + 5, wy + 2, 4, 2, '#cbd5e1', '#f8fafc', '#94a3b8', '#0f172a');
        drawOutlinedRect(ctx, wx - 6, wy - 7, 13, 2, '#0f766e', '#0a161d');
        px(ctx, wx, wy - 5, '#99f6e4', 2, 2);
      } else {
        drawOutlinedRect(ctx, wx - 6, wy - 3, 12, 6, '#78716c', '#261e15');
        drawPitchedRoof(ctx, wx, wy - 8, 3, 8, 5, '#d97706', '#fbbf24', '#92400e', '#261e15');
      }
    }
    if ((b.kiln || 0) > 0) {
      const [kx, ky] = hZ.kilnPos;
      if (isOcean) {
        drawKiln(ctx, kx, ky, t, true, 0.56);
      } else {
        drawBayerPixelLight(ctx, kx, ky, 16, 'rgba(249,115,22,0.6)', 0.52);
        drawPixelDome(ctx, kx, ky + 4, 6, 9, '#b45309', '#ea580c', '#7c2d12', '#261e15');
        px(ctx, kx - 2, ky + 1, '#fef08a', 4, 3);
      }
    }

    // 仅在研究「生火取暖 / 引热泉取暖」后才点燃中央篝火或热泉烟囱（开局零火焰、零气泡柱！）
    if (techs.fire) {
      drawHearthFire(ctx, layout.firePit[0], layout.firePit[1], t, true, isOcean, isNight, (state && state.fireStokeTimer > 0), false, isDedicatedMap);
    }

    for (let i = 0; i < hutCount; i++) {
      if (hZ.hutSlots[i][1] >= layout.firePit[1]) {
        drawPixelShelter(ctx, hZ.hutSlots[i][0], hZ.hutSlots[i][1], profile, isNight, 0.85);
      }
    }

    // 6. 总览种族小人（23物种真实精灵，仅在已开辟区域间活动，按 Y 排序）
    updateOverviewVillagers(dt, t, state, viewData);
    const loco = getSpeciesLocomotion(viewData.species, profile);
    if (loco === 'sessile') {
      for (const rz of ['farm', 'forest', 'quarry', 'river']) {
        if (!isZoneOpen(rz, state)) continue;
        const pts = layout.roads[rz];
        if (!pts || pts.length < 2) continue;
        drawSessileTendril(ctx, pts[0][0], pts[0][1], pts[pts.length - 1][0], pts[pts.length - 1][1], t, rz.length * 1.9, profile);
      }
    }
    const sortedOv = overviewVillagers.slice().sort((a, c) => a.y - c.y);
    for (const v of sortedOv) {
      drawSpeciesVillager(ctx, v, 17, t, viewData.species, profile, {
        isMoving: !isNight || Math.hypot(v.x - 208, v.y - 124) > 30,
        isNight
      });
    }

    // 7. 袭扰敌群
    const raid = viewData.raid;
    if (raid && raid.phase !== 'none') {
      const rz = Z[raid.zone] || Z.hearth;
      const rx = rz.x, ry = rz.y - 18;
      const rImg = getImageByKey(raid.sprite);
      const bounce = Math.sin(t * 7) * 2;
      drawBayerPixelLight(ctx, rx, ry, 22, 'rgba(244, 63, 94, 0.55)', 0.52);
      if (isImgReady(rImg)) drawCrispSpritePx(ctx, rImg, rx, ry + bounce, 24, 24, Math.sin(t * 3) < 0);
      else drawOutlinedRect(ctx, rx - 7, ry - 7 + bounce, 14, 14, '#be123c', '#261e15');
    }

    // 8. 已开辟区域标牌 + 实时机会/警报徽标（未开辟区域绝对零标牌、零脉冲、零提醒！）
    for (const zid of ['hearth', 'forest', 'farm', 'quarry', 'river']) {
      if (!isZoneOpen(zid, state)) continue;
      const z = Z[zid];
      const isHov = hoveredTarget && hoveredTarget.kind === 'zone' && hoveredTarget.id === zid;
      const label = (DATA && DATA.getZoneDisplayName)
        ? DATA.getZoneDisplayName(zid, state, profile)
        : ((profile.zoneNames && profile.zoneNames[zid]) || z.label);

      if (isHov) {
        ctx.save();
        ctx.strokeStyle = '#facc15';
        ctx.lineWidth = 1.5;
        ctx.setLineDash([4, 2]);
        ctx.strokeRect(Math.round(z.x - 34) + 0.5, Math.round(z.y - 24) + 0.5, 68, 48);
        ctx.restore();
      }
      if (viewData.badgesVisible !== false || isHov) {
        drawPixelPill(ctx, z.badge[0], z.badge[1], label, {
          bg: isHov ? '#fef3c7' : '#fffdf5',
          border: isHov ? '#b45309' : (isOcean ? '#0f766e' : '#92400e'),
          fg: isHov ? '#78350f' : '#261e15'
        });
      }

      const alert = getOverviewZoneAlert(zid, state, viewData);
      if (alert) {
        const bob = Math.round(Math.sin(t * 4.5 + z.x) * 1.5);
        const sty = alert.tone === 'danger'
          ? { bg: '#fff1f2', border: '#be123c', fg: '#9f1239' }
          : (alert.tone === 'warn'
            ? { bg: '#fff7ed', border: '#c2410c', fg: '#9a3412' }
            : (alert.tone === 'teal'
              ? { bg: '#f0fdfa', border: '#0f766e', fg: '#115e59' }
              : { bg: '#fefce8', border: '#ca8a04', fg: '#854d0e' }));
        drawPixelPill(ctx, z.x, z.y - 26 + bob, alert.text, sty);
      }
    }
  }

  // =========================================================================
  // 9. 五大子场景精细渲染（完美融合已核验底图 + 动态建筑 + 岗位小人，严格按科技/建筑渐进显现）
  // =========================================================================
  function renderSubScene(ctx, zoneId, dt, t, state, viewData, isDedicatedMap) {
    const profile = viewData.profile || {};
    const b = (state && state.buildings) || {};
    const techs = (state && state.techs) || {};
    const isOcean = !!profile.isAquatic;
    const isNight = !!viewData.isNight;

    updateSubVillagers(zoneId, dt, t, state, viewData);
    const villagers = subVillagers[zoneId] || [];

    if (zoneId === 'hearth') {
      const L = STONE_LAYOUTS.map_stone_hearth;
      const hasFire = !!techs.fire;
      const hasHuts = !!techs.shelter && (b.housing || 0) > 0;
      const hasWorkshop = !!techs.workshop_tech || (b.workshop || 0) > 0;
      const hasSundial = !!techs.sundial || (b.elder_circle || 0) > 0 || (b.totem || 0) > 0;

      // 储物棚 / 礁岩储藏洞（建 shed > 0 后显示于西北侧空地）
      if ((b.shed || 0) > 0) {
        const [sx, sy] = L.shedPos;
        if (isOcean) {
          drawOceanStorageCavern(ctx, sx, sy);
        } else {
          drawPixelOvalShadow(ctx, sx, sy + 8, 16, 5);
          drawOutlinedRect(ctx, sx - 13, sy - 3, 26, 10, '#92400e', '#261e15');
          drawPitchedRoof(ctx, sx, sy - 11, 5, 16, 8, '#d97706', '#fbbf24', '#92400e', '#261e15');
          px(ctx, sx - 9, sy + 1, '#a8a29e', 5, 4);
          px(ctx, sx + 4, sy + 1, '#facc15', 5, 4);
        }
      }

      // 圣石祭台（仅在研究巨石日晷 / 建成议事火塘 / 图腾后才显现！）
      if (hasSundial) {
        drawSundialAndTotem(ctx, L.monumentBase[0], L.monumentBase[1], t, state, viewData, isDedicatedMap);
      }

      // 上排生长居所（仅在研究搭建住所且 housing > 0 后按座显现）
      const hutN = hasHuts ? Math.min(L.hutSlots.length, b.housing || 0) : 0;
      for (let i = 0; i < hutN; i++) {
        if (L.hutSlots[i][1] < L.firePit[1]) {
          drawPixelShelter(ctx, L.hutSlots[i][0], L.hutSlots[i][1], profile, isNight, 1.12);
        }
      }

      // 中央大篝火 / 海底热泉烟囱（研究生火前零火焰零烟囱，改为先驱营地拾枝采果交互点！）
      if (hasFire) {
        drawHearthFire(ctx, L.firePit[0], L.firePit[1], t, true, isOcean, isNight, state.fireStokeTimer > 0, true, isDedicatedMap);
      } else if (sceneSim.hearthPioneerFlash > 0) {
        drawBayerPixelLight(ctx, L.firePit[0], L.firePit[1], 22, isOcean ? 'rgba(94, 234, 212, 0.58)' : 'rgba(254, 240, 138, 0.58)', 0.52);
      }

      // 石砧工坊 / 礁石工坊（仅在研究部落工坊或建成工坊后才显现！）
      if (hasWorkshop) {
        drawStoneAnvilWorkshop(ctx, L.anvilPos[0], L.anvilPos[1], b.workshop || 0, isOcean, isDedicatedMap);
      }

      // 高温陶窑 / 玄武岩热泉熔铸室（建成 kiln > 0 后显现）
      if ((b.kiln || 0) > 0) {
        drawKiln(ctx, L.kilnPos[0], L.kilnPos[1], t, isOcean, 1.0);
      }

      // 下排生长居所
      for (let i = 0; i < hutN; i++) {
        if (L.hutSlots[i][1] >= L.firePit[1]) {
          drawPixelShelter(ctx, L.hutSlots[i][0], L.hutSlots[i][1], profile, isNight, 1.12);
        }
      }

      drawSubSceneRaiders(ctx, 'hearth', t, viewData, 336, 172);

      renderSubVillagerList(ctx, 'hearth', villagers, t, viewData, (v) => {
        if (v.role === 'anvil') return L.anvilPos;
        if (v.role === 'sundial') return L.sundialPos;
        return L.firePit;
      });

      // 严格按已解锁特性绘制顶层交互热点标牌
      if (hasFire) {
        const hFire = L.hotspots[0];
        const isHov = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'stoke_fire';
        drawHotspotCue(ctx, hFire.x, hFire.y, hFire.r, isOcean ? hFire.oceanLabel : hFire.label, isHov, viewData.badgesVisible !== false);
      } else {
        const isHov = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'pioneer_forage';
        drawHotspotCue(ctx, L.firePit[0], L.firePit[1], 30, isOcean ? '整理浅礁' : '整理营地', isHov, viewData.badgesVisible !== false);
      }
      if (hasWorkshop) {
        const hAnv = L.hotspots[1];
        const isHov = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'craft_bench';
        drawHotspotCue(ctx, hAnv.x, hAnv.y, hAnv.r, isOcean ? hAnv.oceanLabel : hAnv.label, isHov, viewData.badgesVisible !== false);
      }
      if (hasSundial) {
        const hSun = L.hotspots[2];
        const isHov = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'elder_stone';
        drawHotspotCue(ctx, hSun.x, hSun.y, hSun.r, isOcean ? hSun.oceanLabel : hSun.label, isHov, viewData.badgesVisible !== false);
      }

    } else if (zoneId === 'farm') {
      const L = STONE_LAYOUTS.map_stone_farm;
      const activePlots = getFarmActivePlots(state);
      const storageCount = (b.granary || 0) + (b.shed || 0);
      const hasGranary = storageCount > 0;
      const hasIrrigation = !!techs.irrigation_tech || (b.irrigation || 0) > 0;

      if (isOcean && !isDedicatedMap) {
        // 回退海底图上绘制自然洋流沟（仅在解锁灌溉导流后绘制闸门基石）
        ctx.save();
        ctx.strokeStyle = 'rgba(13, 148, 136, 0.42)';
        ctx.lineWidth = 14;
        ctx.beginPath();
        L.canalPath.forEach((pt, idx) => idx === 0 ? ctx.moveTo(pt[0], pt[1]) : ctx.lineTo(pt[0], pt[1]));
        ctx.stroke();
        ctx.restore();
        if (hasIrrigation) {
          drawPixelOval(ctx, L.sluiceGate.x, L.sluiceGate.y + 4, 14, 6, '#1e3a46', '#4a6b78', '#10222b', '#0a161d');
          px(ctx, L.sluiceGate.x - 6, L.sluiceGate.y - 2, '#5eead4', 12, 2);
        }
      }

      drawFarmCanalEffects(ctx, L, t, hasIrrigation, hasIrrigation && ((b.irrigation || 0) > 0 || (state && state.canalBoostTimer > 0)), isOcean);

      // 粮仓 / 冷流储鲜窖：建成前完全空白荒草/海床，零谷袋、零建筑！
      if (hasGranary) {
        drawFarmGranary(ctx, L.storagePad.x, L.storagePad.y, storageCount, profile, isNight);
      }

      // 6 块农田按 activePlots = min(6, 1 + b.farm) 逐块开垦；未开垦地块保持荒野原貌
      for (let i = 0; i < L.cropPlots.length; i++) {
        if (i >= activePlots) continue;
        const plot = L.cropPlots[i];
        const ps = sceneSim.farmPlots[i];
        const isHov = hoveredTarget && hoveredTarget.kind === 'plot' && hoveredTarget.plotIdx === i;
        drawFarmCropPlot(ctx, plot, ps, true, t, viewData, isDedicatedMap);
        if (isHov) {
          ctx.save();
          ctx.strokeStyle = '#facc15';
          ctx.lineWidth = 1.5;
          ctx.setLineDash([3, 2]);
          ctx.strokeRect(plot.x + 1, plot.y + 1, plot.w - 2, plot.h - 2);
          ctx.restore();
        }
      }

      if (sceneSim.farmPest.active && sceneSim.farmPest.plotIdx < activePlots) {
        const plot = L.cropPlots[sceneSim.farmPest.plotIdx % L.cropPlots.length];
        const pxX = plot.cx + Math.round(Math.sin(t * 4) * 3);
        const pyY = plot.cy + 2;
        const pestKey = isOcean ? 'enc_urchin' : (profile.isFungi ? 'enc_mold_rival' : 'enc_beetle_pest');
        const pestImg = getImageByKey(pestKey);
        drawPixelOvalShadow(ctx, pxX, pyY + 9, 10, 3);
        drawBayerPixelLight(ctx, pxX, pyY, 16, 'rgba(244, 63, 94, 0.55)', 0.5);
        if (isImgReady(pestImg)) {
          drawCrispSpritePx(ctx, pestImg, pxX, pyY + Math.sin(t * 8) * 1.5, 22, 22, Math.sin(t * 2) < 0);
        } else {
          drawPixelOval(ctx, pxX, pyY, 6, 5, isOcean ? '#581c87' : '#65a30d', isOcean ? '#c084fc' : '#bef264', isOcean ? '#3b0764' : '#365314', '#142614');
        }
        drawPixelPill(ctx, pxX, pyY - 16, isOcean ? '🟣 清理海胆' : '🐛 点击除害', { bg: '#fff1f2', border: '#be123c', fg: '#9f1239' });
      }

      drawSubSceneRaiders(ctx, 'farm', t, viewData, 208, 194);

      if (activePlots > 0) {
        renderSubVillagerList(ctx, 'farm', villagers, t, viewData, (v, idx) => {
          const p = L.cropPlots[idx % activePlots];
          return [p.cx, p.cy];
        });
      }

      // 仅在对应设施解锁/建成后才显示粮仓与闸门标牌！
      if (hasGranary) {
        const hovGran = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'check_granary';
        drawHotspotCue(ctx, L.storagePad.x, L.storagePad.y, 24, isOcean ? '冷窖保鲜' : '通风护粮', hovGran, viewData.badgesVisible !== false);
      }
      if (hasIrrigation) {
        const hovSluice = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'tend_canal';
        drawHotspotCue(ctx, L.sluiceGate.x, L.sluiceGate.y, 24, isOcean ? '导流引潮' : '开闸引水', hovSluice, viewData.badgesVisible !== false);
      }
      // 选一块没有害虫的已开垦成熟田畦挂标牌，避免与害虫标牌堆叠
      if (viewData.badgesVisible !== false && activePlots > 0) {
        const pestIdx = (sceneSim.farmPest.active && sceneSim.farmPest.plotIdx < activePlots) ? sceneSim.farmPest.plotIdx : -1;
        let ripeIdx = sceneSim.farmPlots.findIndex((p, idx) => idx < activePlots && p.growth >= 0.85 && idx !== pestIdx);
        if (ripeIdx < 0) ripeIdx = sceneSim.farmPlots.findIndex((p, idx) => idx < activePlots && p.growth >= 0.85);
        if (ripeIdx >= 0 && ripeIdx !== pestIdx) {
          const rp = L.cropPlots[ripeIdx];
          const ripeLbl = isOcean ? '✨ 藻贝可收' : (profile.isFungi ? '🍄 采收菌菇' : (profile.isCarnivore ? '🥩 收取熏肉' : '✨ 熟穗可收'));
          drawPixelPill(ctx, rp.cx, rp.y - 4 + Math.round(Math.sin(t * 4) * 1.5), ripeLbl, {
            bg: '#fefce8', border: '#ca8a04', fg: '#854d0e'
          });
        }
      }

    } else if (zoneId === 'forest') {
      const L = STONE_LAYOUTS.map_stone_forest;
      const hasAxe = !!techs.stone_axe;

      // 1. 三处天然林木 / 巨藻丛（解锁石斧前拾取枯枝/断藻，解锁石斧后正式伐木/割藻）
      for (let i = 0; i < L.harvestTrees.length; i++) {
        const tr = L.harvestTrees[i];
        const isHov = hoveredTarget && hoveredTarget.kind === 'tree' && hoveredTarget.treeIdx === i;
        if (!isDedicatedMap) {
          drawFallbackTree(ctx, tr.x, tr.y, sceneSim.forestTreeShake[i], t, isOcean, isHov);
        } else {
          if (sceneSim.forestTreeShake[i] > 0) {
            drawBayerPixelLight(ctx, tr.trunkBase[0], tr.trunkBase[1] - 6, 22, isOcean ? 'rgba(94, 234, 212, 0.58)' : 'rgba(254, 240, 138, 0.58)', 0.5);
            const drop = Math.round((0.28 - sceneSim.forestTreeShake[i]) * 55);
            px(ctx, tr.x - 10 + Math.sin(t * 20) * 4, tr.y + drop, isOcean ? '#5eead4' : '#86efac', 2, 2);
            px(ctx, tr.x + 8 - Math.sin(t * 18) * 3, tr.y + 4 + drop, isOcean ? '#84cc16' : '#4ade80', 2, 2);
          }
          if (isHov) {
            drawBayerPixelLight(ctx, tr.x, tr.y, 28, isOcean ? 'rgba(94, 234, 212, 0.45)' : 'rgba(254, 240, 138, 0.45)', 0.38);
          }
        }
      }

      // 2. 原木堆 / 捆扎巨藻束（仅建造伐木营地 / 巨藻采收站后显现）
      const camps = Math.min(L.lumberSlots.length, b.lumber_camp || 0);
      for (let i = 0; i < camps; i++) {
        const [lx, ly] = L.lumberSlots[i];
        if (isOcean) {
          drawOceanKelpBundle(ctx, lx, ly, 1.0);
        } else {
          drawPixelOvalShadow(ctx, lx, ly + 4, 11, 3);
          drawOutlinedRect(ctx, lx - 9, ly - 2, 18, 5, '#92400e', '#261e15');
          px(ctx, lx - 8, ly - 1, '#d97706', 14, 2);
          px(ctx, lx + 6, ly - 1, '#fde68a', 2, 3);
          drawOutlinedRect(ctx, lx - 7, ly - 6, 15, 4, '#b45309', '#261e15');
          px(ctx, lx - 6, ly - 5, '#f59e0b', 11, 1);
        }
      }

      // 3. 倒木野果丛 / 珊瑚礁贝丛 [306, 172]（首日可采！）
      if (sceneSim.forestForage.active) {
        const fn = L.forageNode;
        drawBayerPixelLight(ctx, fn.x, fn.y - 2, 20, isOcean ? 'rgba(94, 234, 212, 0.52)' : 'rgba(254, 240, 138, 0.52)', 0.42);
        if (!isDedicatedMap) {
          drawPixelOvalShadow(ctx, fn.x, fn.y + 8, 16, 5);
          drawPixelOval(ctx, fn.x - 6, fn.y, 10, 7, isOcean ? '#0f766e' : '#15803d', isOcean ? '#5eead4' : '#4ade80', isOcean ? '#134e4a' : '#14532d', '#0a161d');
          drawPixelOval(ctx, fn.x + 7, fn.y + 1, 9, 6, isOcean ? '#243b46' : '#166534', isOcean ? '#99f6e4' : '#22c55e', isOcean ? '#14242c' : '#14532d', '#0a161d');
        }
        const bCols = isOcean ? ['#fef9c3', '#5eead4', '#e0f2fe'] : ['#ef4444', '#f97316', '#fde047'];
        const pts = [[-22, -6], [-12, -2], [-2, -8], [10, 2], [20, -2], [4, 6]];
        for (let k = 0; k < pts.length; k++) {
          const bx = fn.x + pts[k][0], by = fn.y + pts[k][1];
          drawOutlinedRect(ctx, bx, by, 3, 3, bCols[k % bCols.length], isOcean ? '#0a161d' : '#261e15');
          px(ctx, bx, by, '#ffffff', 1, 1);
        }
      }

      // 4. 旱季林缘火星（严格仅陆地且已研究「生火取暖」）
      if (sceneSim.forestFire.active && !isOcean && techs.fire) {
        const [wx, wy] = L.wildfireSpots[sceneSim.forestFire.spotIdx % L.wildfireSpots.length];
        drawBayerPixelLight(ctx, wx, wy - 4, 26, 'rgba(249, 115, 22, 0.72)', 0.65);
        const fl = Math.round(Math.sin(t * 14) * 2);
        drawPitchedRoof(ctx, wx, wy - 10 + fl, 1, 7, 11, '#ea580c', '#facc15', '#c2410c', '#431407');
        px(ctx, wx - 2, wy - 5, '#fef9c3', 4, 4);
      }

      renderSubVillagerList(ctx, 'forest', villagers, t, viewData, (v, idx) => {
        const tr = L.harvestTrees[idx % L.harvestTrees.length];
        return tr.trunkBase;
      });

      // 林地 / 巨藻珊瑚林顶层标牌
      for (let i = 0; i < L.harvestTrees.length; i++) {
        const tr = L.harvestTrees[i];
        const isHov = hoveredTarget && hoveredTarget.kind === 'tree' && hoveredTarget.treeIdx === i;
        if (isHov || (i === 0 && viewData.badgesVisible !== false)) {
          const treeLbl = hasAxe
            ? (isOcean ? (tr.oceanLabel || '巨藻丛') : tr.label)
            : (isOcean ? '捡取断藻' : '拾取枯枝');
          drawPixelPill(ctx, tr.trunkBase[0], tr.trunkBase[1] + 10, treeLbl, {
            bg: isHov ? '#fef3c7' : '#fffdf5', border: isHov ? '#b45309' : (isOcean ? '#0f766e' : '#15803d'), fg: isOcean ? '#134e4a' : '#14532d'
          });
        }
      }
      if (sceneSim.forestForage.active) {
        const fn = L.forageNode;
        const isHov = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'forage_berry';
        drawHotspotCue(ctx, fn.x, fn.y, 22, isOcean ? '采摘礁贝' : '采摘野果', isHov, viewData.badgesVisible !== false);
      }
      if (sceneSim.forestFire.active && !isOcean && techs.fire) {
        const [wx, wy] = L.wildfireSpots[sceneSim.forestFire.spotIdx % L.wildfireSpots.length];
        drawPixelPill(ctx, wx, wy - 19, '🔥 点击扑灭火苗', { bg: '#fff1f2', border: '#be123c', fg: '#9f1239' });
      }

    } else if (zoneId === 'quarry') {
      const L = STONE_LAYOUTS.map_stone_quarry;
      if (!isDedicatedMap) {
        drawFallbackQuarryCliff(ctx, isOcean);
      }

      // 1. 黑燧石脉 / 黑曜燧石脉 [84, 68]
      const hovFlint = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'chip_stone';
      if (!isDedicatedMap) {
        drawPixelOval(ctx, L.flintVein.x, L.flintVein.y, 20, 12, isOcean ? '#1e293b' : '#44403c', isOcean ? '#64748b' : '#a8a29e', isOcean ? '#0f172a' : '#292524', '#0a161d');
      }
      if (Math.sin(t * 3.8) > 0.3) {
        px(ctx, L.flintVein.x - 6, L.flintVein.y - 4, isOcean ? '#ccfbf1' : '#f5f5f4', 1, 5);
        px(ctx, L.flintVein.x - 8, L.flintVein.y - 2, isOcean ? '#ccfbf1' : '#f5f5f4', 5, 1);
      }
      if (sceneSim.quarryFlintFlash > 0) drawBayerPixelLight(ctx, L.flintVein.x, L.flintVein.y, 26, isOcean ? 'rgba(153,246,228,0.75)' : 'rgba(245,245,244,0.75)', 0.65);

      // 2. 孔雀石铜脉 / 热泉铜脉 [222, 62]（研究原始探矿前完全隐藏，零闪光、零标签！）
      const hasCopper = !!techs.prospecting || (b.copper_mine || 0) > 0;
      const hovCopper = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'mine_copper';
      if (hasCopper) {
        if (!isDedicatedMap) {
          drawPixelOval(ctx, L.copperVein.x, L.copperVein.y, 18, 11, '#0f766e', '#5eead4', '#115e59', '#0a161d');
        }
        for (let i = 0; i < L.copperVein.oreGlints.length; i++) {
          const [gx, gy] = L.copperVein.oreGlints[i];
          if (Math.sin(t * 4.8 + i * 1.6) > 0.15) {
            px(ctx, gx, gy - 2, '#fef9c3', 1, 5);
            px(ctx, gx - 2, gy, '#fef9c3', 5, 1);
            px(ctx, gx, gy, '#ffffff', 1, 1);
          }
        }
        drawBayerPixelLight(ctx, L.copperVein.x, L.copperVein.y, 26, 'rgba(45, 212, 191, 0.48)', 0.42);
        if (sceneSim.quarryCopperFlash > 0) drawBayerPixelLight(ctx, L.copperVein.x, L.copperVein.y, 28, 'rgba(94,234,212,0.8)', 0.7);
      }

      // 3. 露天铜矿井木框矿洞口 / 火山玄武岩矿洞拱门+生物发光矿晶（仅建成铜矿井后显现）
      if ((b.copper_mine || 0) > 0) {
        const [mx, my] = L.mineShaft.portalBase;
        if (isOcean) {
          drawOceanBasaltMineArch(ctx, mx, my, t, isNight, 1.0);
        } else {
          drawOutlinedRect(ctx, mx - 20, my - 30, 40, 32, '#78350f', '#261e15');
          px(ctx, mx - 15, my - 25, '#141210', 30, 27);
          px(ctx, mx - 19, my - 29, '#d97706', 38, 4);
          px(ctx, mx - 19, my - 25, '#92400e', 4, 27);
          px(ctx, mx + 15, my - 25, '#92400e', 4, 27);
          px(ctx, mx - 8, my - 2, '#92400e', 16, 2);
          px(ctx, mx - 6, my + 2, '#78350f', 12, 2);
          drawOutlinedRect(ctx, mx + 14, my - 18, 4, 5, '#fef08a', '#261e15');
          drawBayerPixelLight(ctx, mx + 16, my - 16, 18, 'rgba(251, 191, 36, 0.68)', 0.58);
        }
      }

      // 4. 石料堆装场（仅建成采石坑后显现）
      const pits = Math.min(L.stoneSlots.length, b.quarry_pit || 0);
      for (let i = 0; i < pits; i++) {
        const [sx, sy] = L.stoneSlots[i];
        drawPixelOvalShadow(ctx, sx, sy + 5, 11, 3);
        const s1 = isOcean ? '#334155' : '#a8a29e';
        const s2 = isOcean ? '#1e293b' : '#78716c';
        const s3 = isOcean ? '#475569' : '#d6d3d1';
        const hi = isOcean ? '#94a3b8' : '#e7e5e4';
        const bd = isOcean ? '#0a161d' : '#261e15';
        drawOutlinedRect(ctx, sx - 9, sy - 2, 9, 6, s1, bd);
        px(ctx, sx - 8, sy - 1, hi, 7, 2);
        drawOutlinedRect(ctx, sx + 1, sy - 1, 9, 5, s2, bd);
        px(ctx, sx + 2, sy, s3, 7, 2);
        drawOutlinedRect(ctx, sx - 4, sy - 7, 9, 5, s3, bd);
        px(ctx, sx - 3, sy - 6, isOcean ? '#cbd5e1' : '#f5f5f4', 6, 2);
      }

      // 5. 松动落石 / 松动火山岩礁险情
      if (sceneSim.quarryRockfall.active) {
        const [rx, ry] = L.rockfallSpots[sceneSim.quarryRockfall.spotIdx % L.rockfallSpots.length];
        const jit = Math.round(Math.sin(t * 24) * 1.2);
        drawPixelOvalShadow(ctx, rx, ry + 10, 14, 4);
        drawPixelOval(ctx, rx + jit, ry, 11, 9, isOcean ? '#334155' : '#78716c', isOcean ? '#94a3b8' : '#d6d3d1', isOcean ? '#1e293b' : '#44403c', isOcean ? '#0a161d' : '#261e15');
        px(ctx, rx - 3 + jit, ry - 4, '#0a161d', 2, 5);
        px(ctx, rx - 1 + jit, ry, '#0a161d', 4, 2);
        px(ctx, rx + 9, ry + 7, isOcean ? '#64748b' : '#a8a29e', 3, 2);
      }

      renderSubVillagerList(ctx, 'quarry', villagers, t, viewData, (v) => {
        return v.role === 'copper' ? [L.copperVein.x, L.copperVein.y] : [L.flintVein.x, L.flintVein.y];
      });

      // 采石场 / 火山矿崖顶层标牌
      drawHotspotCue(ctx, L.flintVein.x, L.flintVein.y + 4, 24, isOcean ? '撬采黑曜燧石' : '撬采黑燧石', hovFlint, viewData.badgesVisible !== false);
      if (hasCopper) {
        drawHotspotCue(ctx, L.copperVein.x, L.copperVein.y + 4, 24,
          isOcean ? '敲采热泉铜脉' : '敲采孔雀石铜脉',
          hovCopper, viewData.badgesVisible !== false);
      }
      if (sceneSim.quarryRockfall.active) {
        const [rx, ry] = L.rockfallSpots[sceneSim.quarryRockfall.spotIdx % L.rockfallSpots.length];
        drawPixelPill(ctx, rx, ry - 18, isOcean ? '🪨 排险清礁' : '🪨 点击排险采石', { bg: '#fff7ed', border: '#c2410c', fg: '#9a3412' });
      }

    } else if (zoneId === 'river') {
      const L = STONE_LAYOUTS.map_stone_river;
      const hasWatchArea = !!techs.watchtower_tech || (b.palisade || 0) > 0;

      if (!isDedicatedMap) {
        ctx.fillStyle = isOcean ? 'rgba(20, 184, 166, 0.28)' : 'rgba(56, 189, 248, 0.38)';
        ctx.beginPath();
        ctx.moveTo(0, 92);
        ctx.quadraticCurveTo(136, 126, 248, 234);
        ctx.lineTo(148, 234);
        ctx.quadraticCurveTo(78, 174, 0, 152);
        ctx.closePath();
        ctx.fill();
      }

      // 1. 浅滩洄水鱼湾 / 洋流鱼群 [126, 154] + 游鱼动画
      const [fx, fy] = [L.fishEddy.x, L.fishEddy.y];
      const hovFish = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'hunt_fish';
      for (let i = 0; i < 6; i++) {
        const wx = fx - 26 + ((i * 11 + Math.floor(t * 16)) % 52);
        const wy = fy - 12 + (i % 3) * 10;
        px(ctx, wx, wy, isOcean ? 'rgba(153, 246, 228, 0.78)' : 'rgba(240, 249, 255, 0.85)', 8, 1);
      }
      const fishImg = getImageByKey(isOcean ? 'clownfish' : 'tangfish');
      const f1x = fx + Math.cos(t * 1.4) * 18;
      const f1y = fy + Math.sin(t * 2.1) * 8;
      if (isImgReady(fishImg)) {
        drawSwimmingSpritePx(ctx, fishImg, f1x, f1y, 16, 11, t, 6.2, 0.9, -Math.sin(t * 1.4) < 0);
      } else {
        drawPixelOval(ctx, f1x, f1y, 5, 2, '#38bdf8', '#bae6fd', '#0284c7', '#0c4a6e');
      }
      if (sceneSim.riverFishJump.active) {
        const p = sceneSim.riverFishJump.t / 0.72;
        const jx = sceneSim.riverFishJump.x + p * 14;
        const jy = sceneSim.riverFishJump.y - Math.sin(p * Math.PI) * 18;
        drawPixelOval(ctx, jx, jy, 4, 2, '#e0f2fe', '#ffffff', '#7dd3fc', '#0c4a6e');
      }

      // 2. 河湾木栅哨塔 / 珊瑚哨戒尖塔 [102, 46]（仅研究哨戒守卫或建成哨塔后显现！）
      const [wx, wy] = L.watchtowerPos.towerBase;
      const hovWatch = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'patrol_watch';
      if (hasWatchArea) {
        if ((b.palisade || 0) > 0) {
          if (isOcean) {
            drawOceanReefTower(ctx, wx, wy, t, isNight, 1.0);
          } else {
            drawPixelOvalShadow(ctx, wx, wy + 12, 22, 6);
            for (let i = -3; i <= 3; i++) {
              const pxX = wx + i * 6;
              drawOutlinedRect(ctx, pxX - 1, wy + 1, 3, 11, '#78350f', '#261e15');
              px(ctx, pxX, wy - 1, '#d97706', 1, 2);
            }
            drawOutlinedRect(ctx, wx - 9, wy - 14, 18, 17, '#92400e', '#261e15');
            px(ctx, wx - 6, wy - 10, '#261e15', 12, 5);
            drawPitchedRoof(ctx, wx, wy - 24, 2, 14, 10, '#d97706', '#fbbf24', '#92400e', '#261e15');
            const fl = Math.round(Math.sin(t * 5) * 1.5);
            px(ctx, wx + 10, wy - 28, '#261e15', 2, 12);
            px(ctx, wx + 12, wy - 27 + fl, '#ef4444', 6, 3);
            if (isNight) drawBayerPixelLight(ctx, wx, wy - 14, 24, 'rgba(251,191,36,0.65)', 0.55);
          }
        } else if (!isDedicatedMap) {
          drawPixelOval(ctx, wx, wy + 2, 10, 5, isOcean ? '#243b46' : '#78716c', isOcean ? '#5eead4' : '#d6d3d1', isOcean ? '#14242c' : '#57534e', '#0a161d');
        }
      }

      // 3. 渔猎营棚 / 洋流渔猎站（[360, 44]，仅建成渔猎营后显现）
      if ((b.hunting_camp || 0) > 0) {
        const [hx, hy] = L.huntingCampPos;
        if (isOcean) {
          drawOceanFishingPavilion(ctx, hx, hy, 1.0);
        } else {
          drawPixelOvalShadow(ctx, hx, hy + 8, 16, 5);
          drawOutlinedRect(ctx, hx - 11, hy - 3, 22, 10, '#92400e', '#261e15');
          drawPitchedRoof(ctx, hx, hy - 13, 3, 15, 10, '#d97706', '#fde68a', '#92400e', '#261e15');
          px(ctx, hx - 3, hy + 1, '#261e15', 6, 6);
        }
      }

      // 4. 探路石标 / 海沟珊瑚探路标 [368, 194]（仅研究哨戒守卫或建成哨塔后显现！）
      const [sx, sy] = [L.signpostPos.x, L.signpostPos.y];
      const hovScout = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'scout_post';
      if (hasWatchArea) {
        if (isOcean) {
          drawPixelOvalShadow(ctx, sx, sy + 9, 10, 3);
          drawPitchedRoof(ctx, sx, sy - 11, 1, 5, 18, '#1e3a46', '#4a6b78', '#122630', '#0a161d');
          px(ctx, sx - 2, sy - 4, '#2dd4bf', 5, 1);
          drawPixelOval(ctx, sx, sy - 13, 3, 3, '#5eead4', '#ffffff', '#0d9488', '#0a161d');
          drawBayerPixelLight(ctx, sx, sy - 13, 14, 'rgba(94, 234, 212, 0.55)', 0.42);
        } else if (!isDedicatedMap) {
          drawPixelOvalShadow(ctx, sx, sy + 9, 10, 3);
          drawOutlinedRect(ctx, sx - 2, sy - 10, 4, 19, '#78350f', '#261e15');
          drawOutlinedRect(ctx, sx - 10, sy - 8, 20, 5, '#d97706', '#261e15');
        } else {
          const [msx, msy] = L.signpostPos.markerStones[0];
          const wave = Math.round(Math.sin(t * 5) * 1.5);
          px(ctx, msx + 4, msy - 10 + wave, '#ef4444', 6, 2);
          px(ctx, msx + 4, msy - 8 + wave, '#fef08a', 5, 1);
        }
        if (state && state.scout && state.scout.active) {
          drawBayerPixelLight(ctx, sx, sy - 10, 20, 'rgba(45, 212, 191, 0.72)', 0.62);
        }
      }

      // 5. 草滩出没野生猎物 / 海沟礁蟹群（stalk_prey）
      const prey = sceneSim.riverPrey;
      if (prey.active) {
        const preyKey = isOcean ? 'enc_crab_prey' : 'enc_gazelle';
        const preyImg = getImageByKey(preyKey);
        const hop = Math.abs(Math.sin(t * 6)) * 1.8;
        drawPixelOvalShadow(ctx, prey.x, prey.y + 11, 11, 3);
        drawBayerPixelLight(ctx, prey.x, prey.y, 16, isOcean ? 'rgba(94, 234, 212, 0.45)' : 'rgba(254, 240, 138, 0.45)', 0.38);
        if (isImgReady(preyImg)) drawCrispSpritePx(ctx, preyImg, prey.x, prey.y - hop, 26, 26, prey.flipX);
        else drawPixelOval(ctx, prey.x, prey.y - hop, 8, 5, isOcean ? '#ea580c' : '#d4a373', '#fef3c7', '#9c6644', '#261e15');
      }

      drawSubSceneRaiders(ctx, 'river', t, viewData, 286, 148);

      renderSubVillagerList(ctx, 'river', villagers, t, viewData, (v) => {
        return v.role === 'fish' ? [L.fishEddy.x, L.fishEddy.y] : [prey.x, prey.y];
      });

      // 河岸 / 洋流海沟顶层标牌（仅在哨戒解锁后才出现哨塔与探路标！）
      drawHotspotCue(ctx, fx, fy, 26, isOcean ? '洋流捕鱼' : '撒网捕鱼', hovFish, viewData.badgesVisible !== false);
      if (hasWatchArea) {
        drawHotspotCue(ctx, wx, wy + 4, 22, isOcean ? '登礁瞭哨' : '登塔巡哨', hovWatch, viewData.badgesVisible !== false);
        drawHotspotCue(ctx, sx, sy, 22,
          isOcean ? ((state && state.scout && state.scout.active) ? '催促海沟探路队' : '海沟探路标') : ((state && state.scout && state.scout.active) ? '催促探路队' : '探路石标'),
          hovScout, viewData.badgesVisible !== false);
      }
      if (prey.active) {
        const hovPrey = hoveredTarget && hoveredTarget.kind === 'prey';
        if (hovPrey || viewData.badgesVisible !== false) {
          drawPixelPill(ctx, prey.x, prey.y - 18, isOcean ? '🦀 礁滩伏猎' : '🦌 点击伏猎', {
            bg: '#fefce8', border: isOcean ? '#0f766e' : '#b45309', fg: isOcean ? '#134e4a' : '#78350f'
          });
        }
      }
    }
  }

  function drawFarmCanalEffects(ctx, L, t, hasIrrigation, boosted, isOcean) {
    const pts = L.canalPath;
    for (let i = 0; i < pts.length - 1; i++) {
      const a = pts[i], b = pts[i + 1];
      for (let k = 0; k < 2; k++) {
        const u = ((t * (boosted ? 0.85 : 0.48) + i * 0.31 + k * 0.5) % 1);
        const wx = Math.round(a[0] + (b[0] - a[0]) * u);
        const wy = Math.round(a[1] + (b[1] - a[1]) * u);
        px(ctx, wx - 2, wy, boosted ? '#e0f2fe' : 'rgba(224,242,254,0.72)', 5, 1);
        if (boosted) px(ctx, wx, wy + 2, '#7dd3fc', 3, 1);
      }
    }
    if (!hasIrrigation) return;
    if (boosted || sceneSim.canalSplash > 0) {
      const gx = L.sluiceGate.x, gy = L.sluiceGate.y;
      drawBayerPixelLight(ctx, gx - 16, gy, 24, 'rgba(56, 189, 248, 0.58)', 0.5);
      for (let k = 0; k < 4; k++) {
        const shift = Math.round((t * 22 + k * 14) % 42);
        px(ctx, gx - 26 - shift, 100, '#bae6fd', 4, 1);
        px(ctx, gx - 26 - shift, 130, '#bae6fd', 4, 1);
      }
    }
    if (isOcean) drawBayerPixelLight(ctx, L.sluiceGate.x, L.sluiceGate.y, 20, 'rgba(94,234,212,0.5)', 0.42);
  }

  function drawSubSceneRaiders(ctx, zoneId, t, viewData, rx, ry) {
    const raid = viewData && viewData.raid;
    if (!raid || raid.phase === 'none' || raid.zone !== zoneId) return;
    const rImg = getImageByKey(raid.sprite);
    const offsets = [[0, 0], [22, -12], [18, 14]];
    drawBayerPixelLight(ctx, rx + 10, ry, 34, 'rgba(225, 29, 72, 0.55)', 0.55);
    for (let i = 0; i < offsets.length; i++) {
      const bx = rx + offsets[i][0] + Math.sin(t * 5 + i) * 3;
      const by = ry + offsets[i][1] + Math.abs(Math.sin(t * 7 + i)) * -2;
      drawPixelOvalShadow(ctx, bx, by + 12, 11, 3);
      if (isImgReady(rImg)) drawCrispSpritePx(ctx, rImg, bx, by, 28, 28, true);
      else drawOutlinedRect(ctx, bx - 8, by - 8, 16, 16, '#be123c', '#261e15');
    }
    if (sceneSim.raidHitFlash > 0) drawBayerPixelLight(ctx, rx + 8, ry, 28, 'rgba(255,255,255,0.75)', 0.7);
    drawPixelPill(ctx, rx + 8, ry - 24, raid.phase === 'warn' ? `⚠ 逼近: ${raid.name}` : `⚔ 点击击退 ${raid.name}!`, {
      bg: '#fff1f2', border: '#be123c', fg: '#9f1239'
    });
  }

  function renderSubVillagerList(ctx, zoneId, villagers, t, viewData, tendrilFn) {
    const profile = viewData.profile || {};
    const species = viewData.species;
    const isNight = !!(viewData && viewData.isNight);
    const sorted = villagers.slice().sort((a, b) => a.y - b.y);
    for (let i = 0; i < sorted.length; i++) {
      const v = sorted[i];
      const isHov = hoveredTarget && hoveredTarget.kind === 'villager' && hoveredTarget.villagerId === v.id;
      const toolKind = (zoneId === 'river' && v.role === 'fish') ? 'fisher' : v.job;
      const showTool = v.job !== 'idle' && v.job !== 'scholar' && v.role !== 'haul';
      const tendrilTarget = tendrilFn ? tendrilFn(v, i) : null;
      drawSpeciesVillager(ctx, v, 28, t, species, profile, {
        isMoving: v.role === 'haul' || v.role === 'patrol' || v.role === 'stalk' || v.role === 'sundial',
        showTool,
        toolKind,
        tendrilTarget,
        isHovered: isHov,
        isNight
      });
    }
  }

  function drawHotspotCue(ctx, x, y, r, label, isHov, showBadge) {
    if (isHov) {
      ctx.save();
      ctx.strokeStyle = '#facc15';
      ctx.lineWidth = 1.5;
      ctx.setLineDash([3, 2]);
      ctx.beginPath();
      ctx.arc(Math.round(x), Math.round(y), Math.round(r * 0.82), 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }
    if (showBadge || isHov) {
      drawPixelPill(ctx, x, y + Math.round(r * 0.72) + 8, label, {
        bg: isHov ? '#fef3c7' : '#fffdf5',
        border: isHov ? '#b45309' : '#0f766e',
        fg: isHov ? '#78350f' : '#134e4a'
      });
    }
  }

  // =========================================================================
  // 10. 天气、昼夜光效与分区飘字
  // =========================================================================
  function renderAtmosphere(ctx, dt, t, viewData, zoneId) {
    const profile = (viewData && viewData.profile) || {};
    const isOcean = !!profile.isAquatic;
    const weather = (viewData && viewData.weather) || (DATA && DATA.WEATHERS.sunny) || { id: 'sunny' };
    const dayPhase = (viewData && typeof viewData.dayPhase === 'number') ? viewData.dayPhase : 0.2;
    const isColdOcean = isOcean && (weather.id === 'snow' || (viewData.season && viewData.season.id === 'winter'));
    const isStormOcean = isOcean && (weather.id === 'rain' || weather.id === 'storm');

    if (isOcean) {
      if (!viewData.isNight) {
        drawBayerSunbeams(ctx, t, isStormOcean ? 0.14 : 0.24);
        // 全部 6 个水下场景的柔和海底焦散微光像素点
        for (let k = 0; k < 22; k++) {
          const cx = ((k * 43 + Math.sin(t * 0.9 + k * 1.7) * 14) % (WORLD_W - 12) + WORLD_W) % (WORLD_W - 12) + 6;
          const cy = ((k * 29 + Math.cos(t * 0.7 + k * 2.3) * 8) % (WORLD_H - 18) + WORLD_H) % (WORLD_H - 18) + 10;
          const shimmer = Math.sin(t * 2.4 + k * 1.9);
          if (shimmer > 0.25) {
            px(ctx, cx, cy, shimmer > 0.72 ? 'rgba(204, 251, 241, 0.55)' : 'rgba(153, 246, 228, 0.36)', shimmer > 0.72 ? 3 : 2, 1);
          }
        }
      }
      if (isColdOcean) {
        ctx.fillStyle = 'rgba(14, 116, 144, 0.09)';
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }
    }

    if (viewData.isNight) {
      ctx.fillStyle = isOcean ? 'rgba(6, 30, 50, 0.34)' : 'rgba(16, 26, 52, 0.28)';
      ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      const hasFire = !!(lastState && lastState.techs && lastState.techs.fire);
      if (hasFire && (zoneId === 'overview' || zoneId === 'hearth')) {
        const fp = zoneId === 'hearth' ? STONE_LAYOUTS.map_stone_hearth.firePit : getOverviewLayout(profile).firePit;
        const glowR = zoneId === 'hearth' ? 76 : 52;
        drawBayerPixelLight(ctx, fp[0], fp[1] - 4, glowR, isOcean ? 'rgba(94,234,212,0.44)' : 'rgba(251,191,36,0.42)', 0.44);
      }
    } else if (dayPhase > 0.54 && dayPhase < 0.62) {
      ctx.fillStyle = isOcean ? 'rgba(8, 51, 68, 0.14)' : 'rgba(234, 88, 12, 0.08)';
      ctx.fillRect(0, 0, WORLD_W, WORLD_H);
    }

    for (let idx = 0; idx < weatherParticles.length; idx++) {
      const p = weatherParticles[idx];
      if (isOcean) {
        if (isStormOcean && idx % 2 === 0) {
          // 海底暗流风暴：以高速水平海流丝替代陆地雨丝
          p.x -= (weather.id === 'storm' ? 92 : 64) * dt;
          p.y += Math.sin(t * 3 + p.phase) * 5 * dt;
          if (p.x < -8) { p.x = WORLD_W + 6; p.y = Math.random() * WORLD_H; }
          px(ctx, p.x, p.y, 'rgba(165, 243, 252, 0.58)', weather.id === 'storm' ? 6 : 4, 1);
        } else if (isColdOcean && idx % 2 === 0) {
          // 寒潮期：以横移漂浮的冷流浮游微粒替代陆地雪花
          p.x -= 16 * dt;
          p.y += Math.sin(t * 1.4 + p.phase) * 4 * dt;
          if (p.x < -4) { p.x = WORLD_W + 4; p.y = Math.random() * WORLD_H; }
          px(ctx, p.x, p.y, (idx % 4 === 0) ? 'rgba(165, 243, 252, 0.72)' : 'rgba(204, 251, 241, 0.65)', p.size, 1);
        } else {
          // 持续上升的细腻环境气泡
          p.y -= ((isStormOcean ? 14 : 8) + p.size * 5) * dt;
          p.x += (isStormOcean ? -18 : Math.sin(t * 2 + p.phase) * 4) * dt;
          if (p.y < 0) { p.y = WORLD_H; p.x = Math.random() * WORLD_W; }
          if (p.x < 0) p.x = WORLD_W;
          if (p.size >= 2) {
            px(ctx, p.x, p.y, 'rgba(204, 251, 241, 0.62)', 2, 2);
            px(ctx, p.x, p.y, 'rgba(255, 255, 255, 0.85)', 1, 1);
          } else {
            px(ctx, p.x, p.y, 'rgba(204, 251, 241, 0.58)', 1, 1);
          }
        }
      } else if (weather.id === 'rain' || weather.id === 'storm') {
        p.y += (weather.id === 'storm' ? 132 : 92) * dt;
        p.x -= 24 * dt;
        if (p.y > WORLD_H) { p.y = -5; p.x = Math.random() * (WORLD_W + 45); }
        px(ctx, p.x, p.y, 'rgba(186, 230, 253, 0.72)', 1, 5);
        if (Math.random() < 0.015) px(ctx, p.x, Math.min(WORLD_H - 2, p.y + 4), 'rgba(224,242,254,0.65)', 3, 1);
      } else if (weather.id === 'snow' || (viewData.season && viewData.season.id === 'winter')) {
        p.y += 20 * dt;
        p.x += Math.sin(t * 1.4 + p.phase) * 9 * dt;
        if (p.y > WORLD_H) { p.y = -2; p.x = Math.random() * WORLD_W; }
        px(ctx, p.x, p.y, 'rgba(248, 250, 252, 0.88)', p.size, p.size);
      } else if (!viewData.isNight && weather.id === 'sunny') {
        p.y -= 4.5 * dt;
        p.x += Math.sin(t + p.phase) * 3 * dt;
        if (p.y < 0) { p.y = WORLD_H; p.x = Math.random() * WORLD_W; }
        px(ctx, p.x, p.y, 'rgba(254, 249, 195, 0.48)', 1, 1);
      }
    }
  }

  function renderFloatingHints(ctx, dt, zoneId) {
    for (let i = floatingHints.length - 1; i >= 0; i--) {
      const h = floatingHints[i];
      h.age += dt;
      if (h.age >= h.life) {
        floatingHints.splice(i, 1);
        continue;
      }
      if (h.zone && h.zone !== zoneId) continue;
      const alpha = Math.max(0, 1 - Math.pow(h.age / h.life, 1.5));
      const yy = h.y - h.age * 24;
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.font = 'bold 10px "PingFang SC","Microsoft YaHei",sans-serif';
      ctx.textAlign = 'center';
      ctx.fillStyle = '#261e15';
      ctx.fillText(h.text, Math.round(h.x) + 1, Math.round(yy) + 1);
      ctx.fillText(h.text, Math.round(h.x) - 1, Math.round(yy));
      ctx.fillStyle = h.color;
      ctx.fillText(h.text, Math.round(h.x), Math.round(yy));
      ctx.restore();
    }
  }

  // =========================================================================
  // 11. 4×4 Bayer 径向像素溶解转场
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
      const dy = y - centerY;
      const dy2 = dy * dy;
      const rowBase = y * WORLD_W;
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

  function renderZoneToCanvas(targetCtx, zoneId, dt, t, state, viewData) {
    const profile = (viewData && viewData.profile) || {};
    const effectiveZone = (zoneId !== 'overview' && !isZoneOpen(zoneId, state)) ? 'overview' : zoneId;
    const bg = resolveMapImage(effectiveZone, profile);
    const comp = getProgressiveMapCanvas(effectiveZone, state, profile, bg);
    trackProgressionTransitions(effectiveZone, state, profile);

    if (effectiveZone === activeZone) {
      lastBgKey = bg.key || '';
      lastBgDedicated = !!bg.isDedicated;
      lastBgComposited = !!comp.composited;
      lastWildKey = comp.wildKey || '';
    }
    targetCtx.imageSmoothingEnabled = false;
    if (comp.source) {
      targetCtx.drawImage(comp.source, 0, 0, WORLD_W, WORLD_H);
    } else {
      targetCtx.fillStyle = profile.isAquatic ? '#134e4a' : '#5f6f52';
      targetCtx.fillRect(0, 0, WORLD_W, WORLD_H);
    }

    if (effectiveZone === 'overview') {
      renderOverview(targetCtx, dt, t, state, viewData, bg.isDedicated);
    } else {
      renderSubScene(targetCtx, effectiveZone, dt, t, state, viewData, bg.isDedicated);
    }

    updateAndRenderFxParticles(targetCtx, dt, effectiveZone);
    renderAtmosphere(targetCtx, dt, t, viewData, effectiveZone);
  }

  // =========================================================================
  // 12. 命中检测（与 7 张已核验布局坐标 100% 对齐，严格按解锁状态启用交互）
  // =========================================================================
  function hitTest(wx, wy) {
    if (!lastView || !lastState) return null;
    const profile = lastView.profile || {};
    const isOcean = !!profile.isAquatic;
    const b = lastState.buildings || {};
    const techs = lastState.techs || {};

    if (activeZone === 'overview') {
      const layout = getOverviewLayout(profile);
      const Z = layout.zones;
      const raid = lastView.raid;
      if (raid && raid.phase === 'active') {
        const rz = Z[raid.zone] || Z.hearth;
        if (Math.hypot(wx - rz.x, wy - (rz.y - 18)) <= 26) {
          return {
            kind: 'raid', id: 'repel_raid', label: `击退 ${raid.name}`,
            desc: isOcean ? '直接协助守卫驱赶深海掠食者！' : '直接协助守卫驱赶袭扰野兽！',
            x: rz.x, y: rz.y - 18
          };
        }
      }
      for (const zid of ['hearth', 'forest', 'farm', 'quarry', 'river']) {
        const z = Z[zid];
        const zDef = DATA && DATA.ZONE_BY_ID && DATA.ZONE_BY_ID[zid];
        if (Math.hypot(wx - z.x, wy - z.y) <= (z.r || 42)) {
          if (!isZoneOpen(zid, lastState)) {
            const info = (DATA && DATA.getZoneUnlockInfo)
              ? DATA.getZoneUnlockInfo(zid, profile)
              : { wildLabel: '未探索荒野', unlockHint: '研究对应科技后可开辟', lockedToast: '该区域尚未开辟' };
            return {
              kind: 'locked_zone',
              id: zid,
              label: info.wildLabel,
              desc: info.unlockHint || info.wildHint,
              meta: info.lockedToast,
              x: z.x, y: z.y
            };
          }
          const name = (DATA && DATA.getZoneDisplayName)
            ? DATA.getZoneDisplayName(zid, lastState, profile)
            : ((profile.zoneNames && profile.zoneNames[zid]) || z.label);
          let zHint = (profile.zoneHints && profile.zoneHints[zid])
            || (isOcean && zDef && zDef.oceanHint)
            || (zDef && zDef.hint)
            || z.label;
          if (zid === 'hearth' && !techs.fire && DATA && DATA.getZoneUnlockInfo) {
            zHint = DATA.getZoneUnlockInfo('hearth', profile).wildHint;
          }
          return {
            kind: 'zone', id: zid, label: name,
            desc: zHint + '（点击或滚轮放大进入子场景）',
            x: z.x, y: z.y
          };
        }
      }
      return null;
    }

    // 1. 紧急袭扰 / 动态险情 / 猎物
    const raid = lastView.raid;
    if (raid && raid.phase === 'active' && raid.zone === activeZone) {
      const rx = activeZone === 'hearth' ? 336 : (activeZone === 'farm' ? 208 : 286);
      const ry = activeZone === 'hearth' ? 172 : (activeZone === 'farm' ? 194 : 148);
      if (Math.hypot(wx - rx, wy - ry) <= 34) {
        return {
          kind: 'raid', id: 'repel_raid', label: `击退 ${raid.name}`,
          desc: isOcean ? '点击痛击深海掠食者，协助守卫守住海底聚落！' : '点击痛击来犯野兽，协助守卫守住营地！',
          x: rx, y: ry
        };
      }
    }

    if (activeZone === 'farm' && sceneSim.farmPest.active) {
      const activePlots = getFarmActivePlots(lastState);
      if (sceneSim.farmPest.plotIdx < activePlots) {
        const plot = STONE_LAYOUTS.map_stone_farm.cropPlots[sceneSim.farmPest.plotIdx % 6];
        if (Math.hypot(wx - plot.cx, wy - plot.cy) <= 22) {
          return {
            kind: 'pest', id: 'clear_pest',
            label: isOcean ? '清理海胆/海藻害' : '清除田间害虫',
            desc: isOcean ? '点击立即清理啃食巨藻的海胆与杂藻，保护藻贝收成并获额外口粮！' : '点击立即扑灭害虫/杂草，保护作物收成并获额外口粮！',
            x: plot.cx, y: plot.cy
          };
        }
      }
    }

    if (activeZone === 'forest' && sceneSim.forestFire.active && !isOcean && techs.fire) {
      const [fx, fy] = STONE_LAYOUTS.map_stone_forest.wildfireSpots[sceneSim.forestFire.spotIdx % 3];
      if (Math.hypot(wx - fx, wy - fy) <= 22) {
        return { kind: 'wildfire', id: 'douse_fire', label: '扑灭林缘火星', desc: '点击扑灭旱季草火，提振部落士气并收捡木炭建材！', x: fx, y: fy };
      }
    }

    if (activeZone === 'quarry' && sceneSim.quarryRockfall.active) {
      const [rx, ry] = STONE_LAYOUTS.map_stone_quarry.rockfallSpots[sceneSim.quarryRockfall.spotIdx % 3];
      if (Math.hypot(wx - rx, wy - ry) <= 22) {
        return {
          kind: 'rockfall', id: 'clear_rockfall',
          label: isOcean ? '排险清礁' : '排险松动落石',
          desc: isOcean ? '点击安全撬碎松动火山岩块，直接收获一大块礁石！' : '点击安全撬碎松动巨石，直接收获一大块石料！',
          x: rx, y: ry
        };
      }
    }

    if (activeZone === 'river' && sceneSim.riverPrey.active) {
      const pr = sceneSim.riverPrey;
      if (Math.hypot(wx - pr.x, wy - pr.y) <= 22) {
        return {
          kind: 'prey', id: 'stalk_prey',
          label: isOcean ? '礁滩伏猎' : '伏击野羚羊',
          desc: isOcean ? '趁巨型礁蟹在珊瑚丛停留迅速围捕，收获丰厚口粮与海兽皮！' : '趁猎物在草丛停留迅速伏击，收获丰厚食物与毛皮！',
          x: pr.x, y: pr.y
        };
      }
    }

    // 2. 子场景种族小人交互
    const vList = subVillagers[activeZone] || [];
    for (let i = vList.length - 1; i >= 0; i--) {
      const v = vList[i];
      if (Math.hypot(wx - v.x, wy - v.y) <= 16) {
        const jName = getJobDisplayName(v.job, profile);
        const spName = (lastView.species && lastView.species.name) || '族人';
        return {
          kind: 'villager',
          villagerId: v.id,
          villagerRef: v,
          id: 'inspire_villager',
          job: v.job,
          label: `${jName} · ${v.taskText}`,
          desc: `${spName}族人正在忙碌中。点击鼓舞干劲，立刻收获对应资源！`,
          x: v.x, y: v.y
        };
      }
    }

    // 3. 子场景专属地标、作物畦、巨木与矿脉（严格按科技/建筑解锁判定！）
    if (activeZone === 'hearth') {
      const L = STONE_LAYOUTS.map_stone_hearth;
      const hasFire = !!techs.fire;
      const hasWorkshop = !!techs.workshop_tech || (b.workshop || 0) > 0;
      const hasSundial = !!techs.sundial || (b.elder_circle || 0) > 0 || (b.totem || 0) > 0;

      // 中央热点：生火前为先驱寻觅枝果/礁贝，生火后升级为添柴旺火/疏通热泉
      if (Math.hypot(wx - L.firePit[0], wy - L.firePit[1]) <= 32) {
        if (hasFire) {
          const h = L.hotspots[0];
          return {
            kind: 'action', id: 'stoke_fire',
            label: isOcean ? h.oceanLabel : h.label,
            desc: isOcean ? (h.oceanDesc || h.desc) : h.desc,
            x: h.x, y: h.y
          };
        }
        return {
          kind: 'action', id: 'pioneer_forage',
          label: isOcean ? '整理浅礁' : '整理营地',
          desc: isOcean
            ? '在浅礁空地寻觅礁贝与漂浮断藻，收获少量海藻贝肉与海藻韧木。'
            : '在营地空地寻觅野果与散落枯枝，收获少量食物与木材。',
          x: L.firePit[0], y: L.firePit[1]
        };
      }
      if (hasWorkshop) {
        const h = L.hotspots[1];
        if (Math.hypot(wx - h.x, wy - h.y) <= h.r) {
          return {
            kind: 'action', id: h.id,
            label: isOcean ? h.oceanLabel : h.label,
            desc: isOcean ? (h.oceanDesc || h.desc) : h.desc,
            x: h.x, y: h.y
          };
        }
      }
      if (hasSundial) {
        const h = L.hotspots[2];
        if (Math.hypot(wx - h.x, wy - h.y) <= h.r) {
          return {
            kind: 'action', id: h.id,
            label: isOcean ? h.oceanLabel : h.label,
            desc: isOcean ? (h.oceanDesc || h.desc) : h.desc,
            x: h.x, y: h.y
          };
        }
      }
    } else if (activeZone === 'farm') {
      const L = STONE_LAYOUTS.map_stone_farm;
      const hasGranary = (b.granary || 0) > 0 || (b.shed || 0) > 0;
      const hasIrrigation = !!techs.irrigation_tech || (b.irrigation || 0) > 0;

      if (hasGranary && Math.hypot(wx - L.storagePad.x, wy - L.storagePad.y) <= L.storagePad.r) {
        return {
          kind: 'action', id: 'check_granary',
          label: isOcean ? '冷窖保鲜' : '通风护粮',
          desc: isOcean ? '疏通冷流储鲜窖（30 秒内食物腐败减半并抢救余粮）' : '翻晒通风粮仓（30 秒内食物腐败减半并抢救余粮）',
          x: L.storagePad.x, y: L.storagePad.y
        };
      }
      if (hasIrrigation && Math.hypot(wx - L.sluiceGate.x, wy - L.sluiceGate.y) <= L.sluiceGate.r) {
        return {
          kind: 'action', id: 'tend_canal',
          label: isOcean ? '导流引潮' : '开闸引水',
          desc: isOcean ? '开启礁岩潮门引入富营养洋流：20 秒内藻贝产率 +25% 并加快成熟！' : '开闸引水润田：20 秒内农产 +25% 并加快作物成熟！',
          x: L.sluiceGate.x, y: L.sluiceGate.y
        };
      }
      // 仅允许点击已开垦的田畦（i < activePlots）；未开垦地块保持荒野原貌，不可点击收割！
      const activePlots = getFarmActivePlots(lastState);
      for (let i = 0; i < activePlots && i < L.cropPlots.length; i++) {
        const p = L.cropPlots[i];
        if (wx >= p.x && wx <= p.x + p.w && wy >= p.y && wy <= p.y + p.h) {
          const ps = sceneSim.farmPlots[i];
          const ripe = ps.growth >= 0.85;
          return {
            kind: 'plot', plotIdx: i, ripe, id: 'harvest_crop',
            label: ripe
              ? (isOcean ? '藻贝可收' : '抢收金黄熟穗')
              : (isOcean ? `藻贝池 #${i + 1}（成熟度 ${Math.round(ps.growth * 100)}%）` : `田畦 #${i + 1}（成熟度 ${Math.round(ps.growth * 100)}%）`),
            desc: ripe
              ? (isOcean ? '巨藻与贝类已饱满成熟！点击立即采收丰厚口粮。' : '作物已饱满成熟！点击立即收割丰厚口粮。')
              : (isOcean ? '藻贝正在礁池里茁壮生长，点击也可提前采集少量口粮。' : '正在茁壮生长，点击也可提前采集少量食粮。'),
            x: p.cx, y: p.cy
          };
        }
      }
    } else if (activeZone === 'forest') {
      const L = STONE_LAYOUTS.map_stone_forest;
      const hasAxe = !!techs.stone_axe;
      if (sceneSim.forestForage.active) {
        const fn = L.forageNode;
        if (Math.hypot(wx - fn.x, wy - fn.y) <= fn.r) {
          return {
            kind: 'action', id: 'forage_berry',
            label: isOcean ? '采摘礁贝' : '采摘倒木野果',
            desc: isOcean ? '在礁石群间采摘鲜美贝类与海藻，获得口粮与额外海藻木！' : '采集倒木旁的熟果与林产，获得食物与额外建材！',
            x: fn.x, y: fn.y
          };
        }
      }
      for (let i = 0; i < L.harvestTrees.length; i++) {
        const tr = L.harvestTrees[i];
        if (Math.hypot(wx - tr.x, wy - tr.y) <= tr.r || Math.hypot(wx - tr.trunkBase[0], wy - tr.trunkBase[1]) <= 24) {
          if (!hasAxe) {
            return {
              kind: 'tree', treeIdx: i, id: 'chop_timber', twigsOnly: true,
              label: isOcean ? '捡取断藻' : '拾取枯枝',
              desc: isOcean
                ? '在巨藻丛下捡取海流冲断的韧藻枝干，获得海藻韧木！（研究「礁刃采藻」后可砍伐巨藻）'
                : '在古树下拾取散落的枯枝干柴，获得木材！（研究「石斧伐木」后可砍伐巨木）',
              x: tr.trunkBase[0], y: tr.trunkBase[1]
            };
          }
          return {
            kind: 'tree', treeIdx: i, id: 'chop_timber', twigsOnly: false,
            label: isOcean ? `收割${tr.oceanLabel || '巨藻丛'}` : `砍伐${tr.label}`,
            desc: isOcean ? '用礁刃割取粗壮巨藻与硬珊瑚枝，立即获得海藻木建材！' : '挥斧砍伐巨木，木屑飞溅并立即获得木材！',
            x: tr.trunkBase[0], y: tr.trunkBase[1]
          };
        }
      }
    } else if (activeZone === 'quarry') {
      const L = STONE_LAYOUTS.map_stone_quarry;
      const hasCopper = !!techs.prospecting || (b.copper_mine || 0) > 0;
      if (Math.hypot(wx - L.flintVein.x, wy - L.flintVein.y) <= L.flintVein.r) {
        return {
          kind: 'action', id: 'chip_stone',
          label: isOcean ? '撬采黑曜燧石' : '撬采黑燧石脉',
          desc: isOcean ? '沿海底火山岩缝撬裂锋利黑曜燧石，获得礁石料！' : '沿岩缝撬裂优质燧石，获得石料！',
          x: L.flintVein.x, y: L.flintVein.y
        };
      }
      if (hasCopper && Math.hypot(wx - L.copperVein.x, wy - L.copperVein.y) <= L.copperVein.r) {
        return {
          kind: 'action', id: 'mine_copper',
          label: isOcean ? '敲采热泉铜脉' : '敲采孔雀石铜脉',
          desc: isOcean ? '敲采热泉沉淀的富铜硫化物矿脉！' : '敲采闪耀的孔雀石铜矿！',
          x: L.copperVein.x, y: L.copperVein.y
        };
      }
      if ((b.copper_mine || 0) > 0 && Math.hypot(wx - L.mineShaft.x, wy - L.mineShaft.y) <= L.mineShaft.r) {
        return {
          kind: 'action', id: 'mine_copper',
          label: isOcean ? '热泉铜矿坑口' : '露天铜矿井口',
          desc: isOcean ? '巡检玄武岩矿道并运出刚撬采的铜矿石！' : '巡检矿井并运出刚采出的铜矿石！',
          x: L.mineShaft.x, y: L.mineShaft.y
        };
      }
    } else if (activeZone === 'river') {
      const L = STONE_LAYOUTS.map_stone_river;
      const hasWatchArea = !!techs.watchtower_tech || (b.palisade || 0) > 0;
      if (Math.hypot(wx - L.fishEddy.x, wy - L.fishEddy.y) <= L.fishEddy.r) {
        return {
          kind: 'action', id: 'hunt_fish',
          label: isOcean ? '洋流捕鱼' : '河湾撒网捕鱼',
          desc: isOcean ? '向洄游洋流鱼群抛出海藻大网，收获口粮与海兽皮！' : '向洄水鱼群撒网捕捞，水花四溅收获食物与毛皮！',
          x: L.fishEddy.x, y: L.fishEddy.y
        };
      }
      if (hasWatchArea && Math.hypot(wx - L.watchtowerPos.x, wy - L.watchtowerPos.y) <= L.watchtowerPos.r) {
        return {
          kind: 'action', id: 'patrol_watch',
          label: isOcean ? '登礁瞭哨' : '登塔巡哨',
          desc: isOcean ? '登上珊瑚哨礁瞭望洋流与海沟动静，遇袭可助战、平时可巡猎！' : '登高瞭望周边动静，遇袭可助战、平时可巡猎！',
          x: L.watchtowerPos.x, y: L.watchtowerPos.y
        };
      }
      if (hasWatchArea && Math.hypot(wx - L.signpostPos.x, wy - L.signpostPos.y) <= L.signpostPos.r) {
        return {
          kind: 'action', id: 'scout_post',
          label: isOcean ? '海沟探路标' : '探路石标',
          desc: isOcean ? '快速派出浅礁寻贝探路队，或为游弋中的探路小队顺流催程！' : '快速派出近郊寻食探路队，或为行进中的小队加速催程！',
          x: L.signpostPos.x, y: L.signpostPos.y
        };
      }
    }
    return null;
  }

  // =========================================================================
  // 13. SceneNav 导航与点击反馈
  // =========================================================================
  function enterZone(zoneId) {
    if (!zoneId || zoneId === 'overview') {
      exitToOverview();
      return true;
    }
    if (lastState && !isZoneOpen(zoneId, lastState)) {
      if (callbacks.onLockedZoneClick) callbacks.onLockedZoneClick(zoneId);
      return false;
    }
    const profile = lastView && lastView.profile;
    const ovLayout = getOverviewLayout(profile);
    const z = ovLayout.zones[zoneId];
    if (!z || activeZone === zoneId) return false;

    if (activeZone === 'overview') {
      nav.mode = 'enter';
      nav.prog = 0;
      nav.dur = 0.50;
      nav.fromZone = 'overview';
      nav.toZone = zoneId;
      nav.zoneX = z.x;
      nav.zoneY = z.y;
      nav.savedCam = { u: cam.u, v: cam.v, zoom: cam.zoom };
    } else {
      if (worldCtx && subCanvas) {
        worldCtx.clearRect(0, 0, WORLD_W, WORLD_H);
        worldCtx.drawImage(subCanvas, 0, 0);
      }
      nav.mode = 'switch';
      nav.prog = 0;
      nav.dur = 0.34;
      nav.fromZone = activeZone;
      nav.toZone = zoneId;
      nav.zoneX = WORLD_W * 0.5;
      nav.zoneY = WORLD_H * 0.5;
    }
    activeZone = zoneId;
    cam.u = WORLD_W * 0.5;
    cam.v = WORLD_H * 0.5;
    cam.zoom = 1.0;
    hoveredTarget = null;
    emitHover(null);
    if (callbacks.onEnterZone) callbacks.onEnterZone(zoneId);
    return true;
  }

  function exitToOverview() {
    if (activeZone === 'overview') return;
    const profile = lastView && lastView.profile;
    const ovLayout = getOverviewLayout(profile);
    const prevZ = ovLayout.zones[activeZone] || ovLayout.zones.hearth;

    nav.mode = 'exit';
    nav.prog = 0;
    nav.dur = 0.44;
    nav.fromZone = activeZone;
    nav.toZone = 'overview';
    nav.zoneX = prevZ.x;
    nav.zoneY = prevZ.y;
    if (!nav.savedCam) nav.savedCam = { u: WORLD_W * 0.5, v: WORLD_H * 0.5, zoom: 1.0 };

    activeZone = 'overview';
    cam.u = nav.savedCam.u;
    cam.v = nav.savedCam.v;
    cam.zoom = nav.savedCam.zoom;
    hoveredTarget = null;
    emitHover(null);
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
      sceneSim.raidHitFlash = 0.25;
      spawnFxBurst(activeZone, hit.x, hit.y, ['#fef08a', '#fb7185', '#ffffff'], 9, { spdMin: 20, spdSpan: 30 });
      if (callbacks.onZoneAction) callbacks.onZoneAction(activeZone, 'repel_raid', { x: hit.x, y: hit.y });
      return;
    }

    if (hit.kind === 'villager') {
      const v = hit.villagerRef;
      v.jumpTimer = 0.45;
      spawnFxBurst(activeZone, v.x, v.y - 12, ['#fef08a', '#fbbf24', '#ffffff'], 6, { shape: 'star', spdMin: 14, spdSpan: 22, vyBias: -20, grav: 24 });
      if (v.inspireCd > 0) {
        spawnInteractiveHint(activeZone, '干劲十足！', '#fef08a', v.x, v.y - 16);
        return;
      }
      v.inspireCd = 2.5;
      if (callbacks.onZoneAction) callbacks.onZoneAction(activeZone, 'inspire_villager', { job: v.job, x: v.x, y: v.y });
      return;
    }

    if (hit.kind === 'pest') {
      sceneSim.farmPest.active = false;
      sceneSim.farmPest.cooldown = 22 + Math.random() * 10;
      spawnFxBurst('farm', hit.x, hit.y, isOcean ? ['#5eead4', '#a78bfa', '#ccfbf1'] : ['#86efac', '#fef08a', '#fb7185'], 9);
      if (callbacks.onZoneAction) callbacks.onZoneAction('farm', 'clear_pest', { x: hit.x, y: hit.y });
      return;
    }

    if (hit.kind === 'wildfire') {
      sceneSim.forestFire.active = false;
      sceneSim.forestFire.cooldown = 34 + Math.random() * 14;
      spawnFxBurst('forest', hit.x, hit.y, ['#38bdf8', '#e0f2fe', '#a8a29e'], 10);
      if (callbacks.onZoneAction) callbacks.onZoneAction('forest', 'douse_fire', { x: hit.x, y: hit.y });
      return;
    }

    if (hit.kind === 'rockfall') {
      sceneSim.quarryRockfall.active = false;
      sceneSim.quarryRockfall.cooldown = 26 + Math.random() * 12;
      spawnFxBurst('quarry', hit.x, hit.y, isOcean ? ['#94a3b8', '#5eead4', '#e0f2fe'] : ['#d6d3d1', '#78716c', '#fef9c3'], 10);
      if (callbacks.onZoneAction) callbacks.onZoneAction('quarry', 'clear_rockfall', { x: hit.x, y: hit.y });
      return;
    }

    if (hit.kind === 'prey') {
      sceneSim.riverPrey.active = false;
      sceneSim.riverPrey.cooldown = 18 + Math.random() * 8;
      spawnFxBurst('river', hit.x, hit.y, isOcean ? ['#5eead4', '#bae6fd', '#ffffff'] : ['#fed7aa', '#fde047', '#ffffff'], 10);
      if (callbacks.onZoneAction) callbacks.onZoneAction('river', 'stalk_prey', { x: hit.x, y: hit.y });
      return;
    }

    if (hit.kind === 'plot') {
      const ps = sceneSim.farmPlots[hit.plotIdx];
      ps.harvestFlash = 0.35;
      if (hit.ripe) ps.growth = 0.14;
      else ps.growth = Math.max(0.1, ps.growth - 0.15);
      spawnFxBurst(
        'farm', hit.x, hit.y,
        isOcean
          ? (hit.ripe ? ['#5eead4', '#ccfbf1', '#84cc16'] : ['#2dd4bf', '#99f6e4'])
          : (hit.ripe ? ['#facc15', '#fef08a', '#4ade80'] : ['#86efac', '#d97706']),
        hit.ripe ? 10 : 6
      );
      if (callbacks.onZoneAction) callbacks.onZoneAction('farm', 'harvest_crop', { plotId: ps.id, ripe: !!hit.ripe, x: hit.x, y: hit.y });
      return;
    }

    if (hit.kind === 'tree') {
      sceneSim.forestTreeShake[hit.treeIdx] = hit.twigsOnly ? 0.14 : 0.28;
      spawnFxBurst('forest', hit.x, hit.y, isOcean ? ['#5eead4', '#ccfbf1', '#84cc16'] : ['#b45309', '#fde68a', '#4ade80'], hit.twigsOnly ? 6 : 9);
      if (callbacks.onZoneAction) callbacks.onZoneAction('forest', 'chop_timber', { treeIdx: hit.treeIdx, twigsOnly: !!hit.twigsOnly, x: hit.x, y: hit.y });
      return;
    }

    if (hit.id === 'pioneer_forage') {
      sceneSim.hearthPioneerFlash = 0.4;
      spawnFxBurst('hearth', hit.x, hit.y - 4, isOcean ? ['#5eead4', '#ccfbf1', '#fef9c3'] : ['#86efac', '#fde68a', '#d97706'], 8, { vyBias: -18 });
    } else if (hit.id === 'stoke_fire') {
      sceneSim.hearthFireFlare = 1.0;
      spawnFxBurst('hearth', hit.x, hit.y - 6, isOcean ? ['#5eead4', '#ccfbf1', '#fef9c3'] : ['#fef08a', '#fb923c', '#ef4444'], 12, { vyBias: -28, grav: isOcean ? -8 : 24 });
    } else if (hit.id === 'craft_bench') {
      sceneSim.hearthAnvilFlash = 0.35;
      spawnFxBurst('hearth', hit.x, hit.y - 4, isOcean ? ['#99f6e4', '#bae6fd', '#ffffff'] : ['#fef08a', '#fb923c', '#ffffff'], 9, { vyBias: -24 });
    } else if (hit.id === 'elder_stone') {
      sceneSim.hearthSundialFlash = 0.4;
      spawnFxBurst('hearth', hit.x, hit.y - 8, ['#99f6e4', '#fef08a', '#ffffff'], 8, { shape: 'star', vyBias: -18, grav: 8 });
    } else if (hit.id === 'tend_canal') {
      sceneSim.canalSplash = 0.65;
      spawnFxBurst('farm', hit.x, hit.y, ['#38bdf8', '#bae6fd', '#ffffff'], 11, { vyBias: -20 });
      spawnRipple('farm', hit.x - 10, hit.y, '#e0f2fe');
    } else if (hit.id === 'check_granary') {
      sceneSim.granaryFlash = 0.45;
      spawnFxBurst('farm', hit.x, hit.y - 6, isOcean ? ['#5eead4', '#e0f2fe', '#ffffff'] : ['#fef08a', '#facc15', '#ffffff'], 8, { shape: 'star', vyBias: -16, grav: 12 });
    } else if (hit.id === 'forage_berry') {
      sceneSim.forestForage.active = false;
      sceneSim.forestForage.respawn = 16;
      spawnFxBurst('forest', hit.x, hit.y, isOcean ? ['#5eead4', '#fde047', '#ccfbf1'] : ['#f97316', '#fde047', '#4ade80'], 9);
    } else if (hit.id === 'chip_stone') {
      sceneSim.quarryFlintFlash = 0.3;
      spawnFxBurst('quarry', hit.x, hit.y, isOcean ? ['#94a3b8', '#5eead4', '#ffffff'] : ['#d6d3d1', '#a8a29e', '#ffffff'], 9);
    } else if (hit.id === 'mine_copper') {
      sceneSim.quarryCopperFlash = 0.35;
      spawnFxBurst('quarry', hit.x, hit.y, ['#2dd4bf', '#5eead4', '#fef08a'], 10);
    } else if (hit.id === 'hunt_fish') {
      sceneSim.riverFishJump.active = true;
      sceneSim.riverFishJump.t = 0;
      sceneSim.riverFishJump.x = hit.x - 4;
      sceneSim.riverFishJump.y = hit.y;
      spawnRipple('river', hit.x, hit.y, '#e0f2fe');
      spawnFxBurst('river', hit.x, hit.y, ['#38bdf8', '#bae6fd', '#ffffff'], 9, { vyBias: -24 });
    } else if (hit.id === 'scout_post' || hit.id === 'patrol_watch') {
      spawnFxBurst('river', hit.x, hit.y - 6, ['#fef08a', '#5eead4'], 7, { shape: 'star', vyBias: -18, grav: 10 });
    }

    if (callbacks.onZoneAction) callbacks.onZoneAction(activeZone, hit.id, { x: hit.x, y: hit.y });
  }

  function emitHover(hit) {
    const key = hit ? `${hit.kind}:${hit.id}:${hit.villagerId || hit.plotIdx || hit.treeIdx || 0}` : '';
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
          zone: '海域入口', locked_zone: '未探索水域', raid: '紧急防卫', villager: '族人互动',
          pest: '清理藻害', wildfire: '海底静流', rockfall: '礁岩排险',
          prey: '礁滩伏猎', plot: '潮汐藻贝池', tree: '巨藻采割', action: '场景交互'
        } : {
          zone: '区域入口', locked_zone: '未探索荒野', raid: '紧急防卫', villager: '族人互动',
          pest: '田间除害', wildfire: '紧急扑火', rockfall: '矿崖排险',
          prey: '野外伏猎', plot: '作物田畦', tree: '林地采伐', action: '场景交互'
        };
        callbacks.onHoverChange({
          title: hit.label,
          tag: tagMap[hit.kind] || '场景交互',
          desc: hit.desc,
          meta: hit.kind === 'locked_zone'
            ? (hit.meta || hit.desc)
            : (hit.kind === 'zone' ? '点击切入精细子场景 · 滚轮缩放' : '左键点击立即互动收获')
        });
      } else {
        callbacks.onHoverChange(null);
      }
    }
  }

  // =========================================================================
  // 14. 对外公开接口
  // =========================================================================
  function getZoneList() {
    return (DATA && DATA.ZONES ? DATA.ZONES : []).map(z => ({
      id: z.id,
      defaultName: z.defaultName,
      overviewPos: z.overviewPos.slice(),
      hotspotR: z.hotspotR,
      hint: z.hint
    }));
  }

  function getActiveZone() {
    return activeZone;
  }

  function spawnInteractiveHint(zoneId, text, color, wx, wy) {
    const targetZone = zoneId || activeZone;
    if (targetZone !== activeZone && activeZone !== 'overview') return;
    let x = typeof wx === 'number' ? wx : 208;
    let y = typeof wy === 'number' ? wy : 104;
    if (typeof wx !== 'number') {
      if (pointerWorld.inside) {
        x = pointerWorld.x;
        y = pointerWorld.y - 10;
      } else if (activeZone === 'overview' && zoneId && DATA && DATA.ZONE_BY_ID[zoneId]) {
        x = DATA.ZONE_BY_ID[zoneId].overviewPos[0];
        y = DATA.ZONE_BY_ID[zoneId].overviewPos[1] - 14;
      }
    }
    floatingHints.push({
      zone: activeZone,
      x: Math.max(42, Math.min(WORLD_W - 42, x)),
      y: Math.max(24, Math.min(WORLD_H - 20, y)),
      text: String(text || ''),
      color: color || '#fef3c7',
      age: 0,
      life: 1.0
    });
  }

  function spawnInteractive(zoneId, kind) {
    const isOcean = !!(lastView && lastView.profile && lastView.profile.isAquatic);
    if (kind === 'pest' || (zoneId === 'farm' && !kind)) {
      sceneSim.farmPest.active = true;
      sceneSim.farmPest.plotIdx = 0;
      sceneSim.farmPest.timer = 30;
    } else if (kind === 'ripe') {
      for (const p of sceneSim.farmPlots) p.growth = 1.0;
    } else if (kind === 'wildfire') {
      if (isOcean) return false; // 水下禁止出现草火险情
      sceneSim.forestFire.active = true;
      sceneSim.forestFire.spotIdx = 0;
      sceneSim.forestFire.timer = 30;
    } else if (kind === 'forage') {
      sceneSim.forestForage.active = true;
      sceneSim.forestForage.respawn = 0;
    } else if (kind === 'rockfall') {
      sceneSim.quarryRockfall.active = true;
      sceneSim.quarryRockfall.spotIdx = 0;
      sceneSim.quarryRockfall.timer = 30;
    } else if (kind === 'prey') {
      sceneSim.riverPrey.active = true;
      sceneSim.riverPrey.x = 286;
      sceneSim.riverPrey.y = 128;
      sceneSim.riverPrey.life = 30;
    }
    return true;
  }

  function getDebugInfo() {
    const activePlots = getFarmActivePlots(lastState);
    const progression = getProgressionState(lastState);
    return {
      activeZone,
      navMode: nav.mode,
      bgKey: lastBgKey,
      bgDedicated: lastBgDedicated,
      bgComposited: lastBgComposited,
      wildKey: lastWildKey,
      cam: { ...cam },
      overviewVillagerCount: overviewVillagers.length,
      overviewVillagerRoutes: overviewVillagers.map(v => v.routeZone),
      subVillagerCounts: Object.fromEntries(Object.entries(subVillagers).map(([k, v]) => [k, v.length])),
      farmActivePlots: activePlots,
      farmRipeCount: sceneSim.farmPlots.slice(0, activePlots).filter(p => p.growth >= 0.85).length,
      dynamics: {
        farmPest: sceneSim.farmPest.active,
        forestForage: sceneSim.forestForage.active,
        forestFire: sceneSim.forestFire.active,
        quarryRockfall: sceneSim.quarryRockfall.active,
        riverPrey: sceneSim.riverPrey.active
      },
      progression,
      getProgressionState: () => getProgressionState(lastState),
      hitTestWorld: (wx, wy) => hitTest(wx, wy)
    };
  }

  function resize() {
    if (!displayCanvas) return;
    const stageEl = displayCanvas.parentElement;
    if (!stageEl) return;
    const dpr = Math.min(3, Math.max(1, window.devicePixelRatio || 1));
    const w = Math.max(200, stageEl.clientWidth || 416);
    const h = Math.max(112, stageEl.clientHeight || 234);
    displayCanvas.width = Math.round(w * dpr);
    displayCanvas.height = Math.round(h * dpr);
    if (displayCtx) displayCtx.imageSmoothingEnabled = false;
  }

  function init(canvas, cbs) {
    displayCanvas = canvas;
    callbacks = cbs || {};
    displayCtx = displayCanvas.getContext('2d');
    displayCtx.imageSmoothingEnabled = false;

    worldCanvas = document.createElement('canvas');
    worldCanvas.width = WORLD_W;
    worldCanvas.height = WORLD_H;
    worldCtx = worldCanvas.getContext('2d');
    worldCtx.imageSmoothingEnabled = false;

    subCanvas = document.createElement('canvas');
    subCanvas.width = WORLD_W;
    subCanvas.height = WORLD_H;
    subCtx = subCanvas.getContext('2d');
    subCtx.imageSmoothingEnabled = false;

    maskCanvas = document.createElement('canvas');
    maskCanvas.width = WORLD_W;
    maskCanvas.height = WORLD_H;
    maskCtx = maskCanvas.getContext('2d');
    maskCtx.imageSmoothingEnabled = false;

    displayCanvas.addEventListener('pointerdown', (evt) => {
      if (evt.button !== 0 && evt.pointerType === 'mouse') return;
      dragState.active = true;
      dragState.moved = false;
      dragState.startX = evt.clientX;
      dragState.startY = evt.clientY;
      dragState.lastX = evt.clientX;
      dragState.lastY = evt.clientY;
    });

    displayCanvas.addEventListener('pointermove', (evt) => {
      if (dragState.active && nav.mode === 'idle') {
        const dx = evt.clientX - dragState.lastX;
        const dy = evt.clientY - dragState.lastY;
        if (Math.hypot(evt.clientX - dragState.startX, evt.clientY - dragState.startY) > 5) {
          dragState.moved = true;
        }
        if (dragState.moved && cam.zoom > 1.005) {
          const rect = displayCanvas.getBoundingClientRect();
          const dpr = displayCanvas.width / Math.max(1, rect.width);
          const vt = getViewTransform();
          cam.u -= (dx * dpr) / vt.scale;
          cam.v -= (dy * dpr) / vt.scale;
          getViewTransform();
          dragState.lastX = evt.clientX;
          dragState.lastY = evt.clientY;
          return;
        }
      }
      const p = clientToWorld(evt.clientX, evt.clientY);
      pointerWorld.x = p.x;
      pointerWorld.y = p.y;
      pointerWorld.inside = true;
      hoveredTarget = nav.mode === 'idle' ? hitTest(p.x, p.y) : null;
      emitHover(hoveredTarget);
    });

    window.addEventListener('pointerup', () => { dragState.active = false; });

    displayCanvas.addEventListener('pointerleave', () => {
      pointerWorld.inside = false;
      hoveredTarget = null;
      emitHover(null);
    });

    displayCanvas.addEventListener('click', (evt) => {
      if (dragState.moved) { dragState.moved = false; return; }
      if (nav.mode !== 'idle') return;
      const p = clientToWorld(evt.clientX, evt.clientY);
      pointerWorld.x = p.x;
      pointerWorld.y = p.y;
      pointerWorld.inside = true;
      const hit = hitTest(p.x, p.y);
      handleCanvasClick(hit);
    });

    displayCanvas.addEventListener('wheel', (evt) => {
      evt.preventDefault();
      if (nav.mode !== 'idle') return;
      if (activeZone !== 'overview' && evt.deltaY > 0 && cam.zoom <= 1.005) {
        exitToOverview();
        return;
      }
      if (activeZone === 'overview' && evt.deltaY < 0 && cam.zoom >= cam.maxZoom - 0.01) {
        const p = clientToWorld(evt.clientX, evt.clientY);
        const hit = hitTest(p.x, p.y);
        if (hit && hit.kind === 'zone') {
          enterZone(hit.id);
          return;
        }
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
    if (activeZone !== 'overview' && !isZoneOpen(activeZone, state)) {
      activeZone = 'overview';
      nav.mode = 'idle';
      nav.prog = 1;
    }
    const t = nowMs * 0.001;
    const safeDt = Math.min(0.1, Math.max(0.001, dt || 0.016));

    stepSceneDynamics(safeDt, t, state, viewData);

    const cw = displayCanvas.width;
    const ch = displayCanvas.height;
    displayCtx.imageSmoothingEnabled = false;
    displayCtx.fillStyle = (viewData && viewData.profile && viewData.profile.isAquatic) ? '#0e3540' : '#261e15';
    displayCtx.fillRect(0, 0, cw, ch);

    if (nav.mode === 'idle') {
      const targetCtx = activeZone === 'overview' ? worldCtx : subCtx;
      const targetCanvas = activeZone === 'overview' ? worldCanvas : subCanvas;
      renderZoneToCanvas(targetCtx, activeZone, safeDt, t, state, viewData);
      renderFloatingHints(targetCtx, safeDt, activeZone);

      const vt = getViewTransform();
      displayCtx.drawImage(
        targetCanvas,
        0, 0, WORLD_W, WORLD_H,
        vt.ox, vt.oy, Math.round(WORLD_W * vt.scale), Math.round(WORLD_H * vt.scale)
      );
      return;
    }

    nav.prog = Math.min(1, nav.prog + safeDt / nav.dur);

    if (nav.mode === 'enter' || nav.mode === 'exit') {
      const e = nav.mode === 'enter' ? nav.prog : (1 - nav.prog);
      const sc = nav.savedCam || { u: WORLD_W * 0.5, v: WORLD_H * 0.5, zoom: 1.0 };
      const pk = easeInOutQuad(clamp01(e / 0.55));
      const zk = easeInCubic(clamp01(e / 0.78));
      const transCam = {
        u: sc.u + (nav.zoneX - sc.u) * pk,
        v: sc.v + (nav.zoneY - sc.v) * pk,
        zoom: sc.zoom + (DIVE_ZOOM - sc.zoom) * zk
      };
      const ovVt = getViewTransform(transCam);

      renderZoneToCanvas(worldCtx, 'overview', safeDt, t, state, viewData);
      displayCtx.drawImage(
        worldCanvas,
        0, 0, WORLD_W, WORLD_H,
        ovVt.ox, ovVt.oy, Math.round(WORLD_W * ovVt.scale), Math.round(WORLD_H * ovVt.scale)
      );

      const m = clamp01((e - 0.36) / 0.52);
      if (m > 0.001) {
        const subZoneId = nav.mode === 'enter' ? nav.toZone : nav.fromZone;
        renderZoneToCanvas(subCtx, subZoneId, safeDt, t, state, viewData);

        const kPos = easeOutCubic(clamp01((e - 0.36) / 0.64));
        const dCx = nav.zoneX + (WORLD_W * 0.5 - nav.zoneX) * kPos;
        const dCy = nav.zoneY + (WORLD_H * 0.5 - nav.zoneY) * kPos;
        applyRadialBayerDissolve(subCtx, m, dCx, dCy);

        const projX = ovVt.ox + nav.zoneX * ovVt.scale;
        const projY = ovVt.oy + nav.zoneY * ovVt.scale;
        const dstCx = projX + (cw * 0.5 - projX) * kPos;
        const dstCy = projY + (ch * 0.5 - projY) * kPos;
        const subScale = ovVt.baseScale * (0.54 + 0.46 * kPos);
        const dstW = Math.round(WORLD_W * subScale);
        const dstH = Math.round(WORLD_H * subScale);

        displayCtx.drawImage(
          subCanvas,
          0, 0, WORLD_W, WORLD_H,
          Math.round(dstCx - dstW * 0.5), Math.round(dstCy - dstH * 0.5), dstW, dstH
        );
      }
    } else if (nav.mode === 'switch') {
      const baseScale = Math.min(cw / WORLD_W, ch / WORLD_H);
      const baseW = Math.round(WORLD_W * baseScale);
      const baseH = Math.round(WORLD_H * baseScale);
      displayCtx.drawImage(worldCanvas, 0, 0, WORLD_W, WORLD_H, Math.round((cw - baseW) * 0.5), Math.round((ch - baseH) * 0.5), baseW, baseH);

      renderZoneToCanvas(subCtx, nav.toZone, safeDt, t, state, viewData);
      const m = easeOutCubic(nav.prog);
      applyRadialBayerDissolve(subCtx, m, WORLD_W * 0.5, WORLD_H * 0.5);
      const sc = 0.90 + 0.10 * m;
      const dstW = Math.round(baseW * sc);
      const dstH = Math.round(baseH * sc);
      displayCtx.drawImage(subCanvas, 0, 0, WORLD_W, WORLD_H, Math.round((cw - dstW) * 0.5), Math.round((ch - dstH) * 0.5), dstW, dstH);
    }

    if (nav.prog >= 1) {
      nav.mode = 'idle';
      nav.prog = 1;
    }
  }

  window.STARFIRE_STONE_SCENE = {
    init,
    render,
    resize,
    enterZone,
    exitToOverview,
    getActiveZone,
    getZoneList,
    spawnInteractiveHint,
    STONE_LAYOUTS,
    spawnInteractive,
    getDebugInfo,
    getProgressionState,
    triggerZoneReveal,
    resetProgressionTracker
  };
})();
