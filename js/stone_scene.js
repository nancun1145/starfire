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
          wonderPos: [208, 82],
          hutSlots: [
            [168, 94], [260, 92], [142, 134], [274, 114],
            [184, 108], [266, 136], [174, 166], [244, 162]
          ],
          sundialPos: [246, 102],
          totemPos: [232, 94],
          stelePos: [234, 96],
          workshopPos: [172, 126],
          kilnPos: [248, 132],
          marketPos: [164, 148],
          shedPos: [148, 114]
        },
        forest: {
          id: 'forest', label: '原始林地', x: 92, y: 68, r: 42,
          badge: [92, 92], focus: [92, 68, 1.8], bounds: [0, 0, 174, 106],
          timberPos: [122, 82],
          timberSlots: [[118, 84], [134, 86], [126, 74]]
        },
        farm: {
          id: 'farm', label: '沃土农田', x: 96, y: 162, r: 42,
          badge: [96, 186], focus: [96, 162, 1.8], soilBounds: [12, 142, 164, 222],
          granaryPos: [48, 146]
        },
        quarry: {
          id: 'quarry', label: '岩崖采石', x: 322, y: 68, r: 42,
          badge: [322, 92], focus: [322, 68, 1.8], bounds: [238, 0, 416, 98],
          oreGlints: [[336, 56], [366, 38], [364, 72]],
          minePos: [358, 66],
          stoneSlots: [[292, 82], [308, 86], [284, 72]]
        },
        river: {
          id: 'river', label: '河湾猎场', x: 322, y: 164, r: 42,
          badge: [322, 188], focus: [322, 164, 1.8], bounds: [230, 126, 416, 234],
          towerPos: [286, 142],
          campPos: [314, 154],
          pasturePos: [350, 134]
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
          wonderPos: [208, 82],
          hutSlots: [
            [168, 94], [260, 92], [142, 134], [274, 114],
            [184, 108], [266, 136], [174, 166], [244, 162]
          ],
          sundialPos: [246, 102],
          totemPos: [232, 94],
          stelePos: [234, 96],
          workshopPos: [172, 126],
          kilnPos: [248, 132],
          marketPos: [164, 148],
          shedPos: [148, 114]
        },
        forest: {
          id: 'forest', label: '巨藻珊瑚林', x: 92, y: 68, r: 42,
          badge: [92, 92], focus: [92, 68, 1.8], bounds: [0, 0, 198, 108],
          timberPos: [122, 82],
          timberSlots: [[118, 84], [134, 86], [126, 74]]
        },
        farm: {
          id: 'farm', label: '潮汐藻贝田', x: 96, y: 162, r: 42,
          badge: [96, 186], focus: [96, 162, 1.8], soilBounds: [10, 140, 168, 222],
          granaryPos: [48, 146]
        },
        quarry: {
          id: 'quarry', label: '火山矿崖', x: 322, y: 68, r: 42,
          badge: [322, 92], focus: [322, 68, 1.8], bounds: [236, 0, 416, 100],
          oreGlints: [[336, 56], [366, 36], [366, 72], [380, 48]],
          minePos: [358, 66],
          stoneSlots: [[292, 82], [308, 86], [284, 72]]
        },
        river: {
          id: 'river', label: '洋流海沟', x: 322, y: 164, r: 42,
          badge: [322, 188], focus: [322, 164, 1.8], bounds: [230, 128, 416, 234],
          towerPos: [286, 144],
          campPos: [316, 156],
          pasturePos: [354, 144]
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
      wonderPos: [208, 66],
      plazaBounds: [48, 28, 344, 198],
      anvilPos: [80, 174],
      craftPos: [80, 178],
      marketPos: [146, 188],
      sundialPos: [336, 54],
      monumentBase: [336, 62],
      kilnPos: [298, 166],
      shedPos: [66, 70],
      patrolRoad: [356, 186],
      hutSlots: [
        [134, 72], [274, 74], [98, 122], [320, 116],
        [152, 114], [264, 116], [196, 192], [244, 188]
      ],
      workerZone: [96, 60, 326, 182],
      raiderPath: [[414, 228], [376, 198], [336, 168], [296, 146], [252, 128]],
      guardPatrol: [[352, 184], [312, 194], [280, 198], [344, 202]],
      hotspots: [
        { id: 'stoke_fire',  x: 208, y: 114, r: 30, label: '添柴旺火', oceanLabel: '疏通热泉', desc: '拨旺火塘提升士气 +6%，并收集营地零散口粮', oceanDesc: '疏通海底热泉烟囱，涌出暖流提振士气 +6%，并收集周边藻贝' },
        { id: 'craft_bench', x: 80,  y: 174, r: 28, label: '石砧打磨', oceanLabel: '礁砧打磨', desc: '亲手在石砧上敲制骨石工具或整理建材', oceanDesc: '亲手在玄武礁砧与砗磲台上打磨骨礁工具或整理建材' },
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
      lumberSlots: [[116, 156], [154, 144], [186, 160], [148, 170]],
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
      mineShaft: { x: 344, y: 84, r: 34, portalBase: [348, 92], ledgeBounds: [272, 76, 416, 114] },
      stonePad: { x: 96, y: 164, r: 32, padBounds: [44, 134, 150, 196] },
      stoneSlots: [[74, 162], [116, 160], [95, 184], [126, 184]],
      rockfallSpots: [[228, 156], [284, 158], [254, 184]],
      workerZone: [154, 132, 356, 202],
      haulPath: [[0, 184], [44, 204], [102, 214], [164, 206], [214, 180]]
    },

    map_stone_river: {
      key: 'map_stone_river',
      view: 'land',
      size: [416, 234],
      fishEddy: { x: 126, y: 154, r: 36, eddyBounds: [48, 112, 214, 198] },
      watchtowerPos: { x: 102, y: 46, r: 32, towerBase: [102, 58], summitBounds: [64, 24, 138, 60] },
      pasturePos: { id: 'tend_pasture', label: '照料畜栏', oceanLabel: '照料鱼礁栏', x: 336, y: 132, r: 28, foot: [336, 140] },
      huntingMeadow: { x: 296, y: 98, r: 38, meadowBounds: [198, 12, 408, 176] },
      signpostPos: { x: 368, y: 194, r: 30, markerStones: [[374, 174], [396, 166], [344, 212]] },
      huntingCampPos: [362, 54],
      preySpawns: [[232, 92], [284, 76], [254, 138], [296, 98]],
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
    mode: 'idle', // 'idle' | 'enter' | 'exit' | 'switch'
    prog: 1,
    dur: 0.50,
    fromZone: 'overview',
    toZone: 'overview',
    zoneX: 208,
    zoneY: 124,
    savedCam: { u: 208, v: 117, zoom: 1.0 }
  };

  let pointerWorld = { x: -999, y: -999, inside: false, clientX: -999, clientY: -999 };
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
    riverPrey: { active: true, x: 254, y: 124, tx: 284, ty: 82, flipX: false, life: 22, cooldown: 0, moveTimer: 2 },
    riverFishJump: { active: false, t: 0, x: 126, y: 154, nextIn: 3.0 },
    hearthFireFlare: 0,
    hearthPioneerFlash: 0,
    hearthAnvilFlash: 0,
    hearthSundialFlash: 0,
    wonderPulse: 0,
    marketFlash: 0,
    pastureFlash: 0,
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
        camp: !!techs.shelter && ((b.housing || 0) > 0 || (b.longhouse || 0) > 0),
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
        workshop: !!techs.workshop_tech || (b.workshop || 0) > 0 || (b.weaver || 0) > 0,
        sundial: !!techs.sundial || (b.elder_circle || 0) > 0 || (b.totem || 0) > 0,
        road: !!techs.watchtower_tech || ((b.housing || 0) + (b.longhouse || 0)) >= 3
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

  // 连续四季平滑余弦权重（C1 连续、零 4.0->0.0 跳变、恒等于 1 的单位分解）
  function getSeasonWeights(viewData) {
    let sp = 0.5;
    if (viewData && typeof viewData.seasonProgress === 'number' && Number.isFinite(viewData.seasonProgress)) {
      sp = ((viewData.seasonProgress % 4) + 4) % 4;
    } else if (viewData && viewData.season) {
      const idxMap = { spring: 0.5, summer: 1.5, autumn: 2.5, winter: 3.5 };
      sp = idxMap[viewData.season.id] !== undefined ? idxMap[viewData.season.id] : 0.5;
    }
    const centers = [0.5, 1.5, 2.5, 3.5];
    const w = [0, 0, 0, 0];
    for (let i = 0; i < 4; i++) {
      let d = Math.abs(sp - centers[i]);
      if (d > 2) d = 4 - d;
      w[i] = d < 1 ? 0.5 * (1 + Math.cos(Math.PI * d)) : 0;
    }
    return { sp, spring: w[0], summer: w[1], autumn: w[2], winter: w[3] };
  }

  // 柔和炉火/窗口/热泉暖光强度（随冬季与阴雨暴潮平滑渐亮，彻底取代生硬黑夜开关）
  function getWarmGlow(viewData) {
    const sw = getSeasonWeights(viewData);
    const wId = (viewData && viewData.weather && viewData.weather.id) || 'sunny';
    const wAdd = (wId === 'storm' || wId === 'snow') ? 0.34 : (wId === 'rain' ? 0.16 : 0);
    return clamp01(sw.winter * 0.92 + wAdd);
  }

  function drawBayerSunbeams(ctx, t, intensity = 0.28, color = 'rgba(204, 251, 241, 0.36)') {
    if (intensity <= 0.01) return;
    const beams = [[58, 22, 120, 0.4], [174, 28, 138, 1.8], [308, 24, 125, 3.1]];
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
          if (vFade * hFade > bRow[x & 3] + 0.08) {
            ctx.fillRect(x, y, 1, 1);
          }
        }
      }
    }
  }

  // 陆地袅袅像素炊烟（严禁水下调用！）
  function drawSmokePuffs(ctx, x, y, t, scale = 1, count = 4, seed = 0) {
    for (let k = 0; k < count; k++) {
      const ph = (t * 0.52 + k / count + seed) % 1;
      const sx = Math.round(x + Math.sin(t * 1.9 + k * 2.1 + seed * 5) * (1.8 + ph * 4.5) * scale + ph * 3.5 * scale);
      const sy = Math.round(y - (2 + ph * 20) * scale);
      if (sy < 0) continue;
      const sz = Math.max(1, Math.round((1.5 + ph * 2.4) * scale));
      const a = Math.max(0.12, (1 - ph) * 0.58);
      px(ctx, sx, sy, `rgba(235, 240, 245, ${a.toFixed(2)})`, sz, Math.max(1, sz - 1));
      if (sz >= 3 && ph < 0.7) {
        px(ctx, sx + 1, sy - 1, `rgba(255, 255, 255, ${(a * 0.72).toFixed(2)})`, sz - 1, 1);
      }
    }
  }

  // 水下热泉/熔铸室气泡柱（纯净水下物理表现）
  function drawVentBubbles(ctx, x, y, t, scale = 1, count = 5, seed = 0) {
    for (let k = 0; k < count; k++) {
      const ph = (t * 1.05 + k / count + seed) % 1;
      const bx = Math.round(x + Math.sin(t * 3.0 + k * 2.2 + seed * 4) * (2.2 + ph * 3.2) * scale);
      const by = Math.round(y - ph * 22 * scale);
      if (by < 0) continue;
      const big = (k % 2 === 0) && scale >= 0.7;
      px(ctx, bx, by, k % 2 === 0 ? '#e0f2fe' : '#99f6e4', big ? 2 : 1, big ? 2 : 1);
      if (big) px(ctx, bx, by, '#ffffff', 1, 1);
    }
  }

  // 陆地冬季屋檐霜雪点缀（严禁水下调用！）
  function drawRoofFrostAccent(ctx, box, winterW) {
    if (!box || winterW <= 0.25) return;
    const a = Math.min(0.85, (winterW - 0.25) * 1.15);
    const col = `rgba(241, 248, 255, ${a.toFixed(2)})`;
    const hi = `rgba(255, 255, 255, ${(a * 0.92).toFixed(2)})`;
    const rx = box.x + Math.round(box.w * 0.22);
    const rw = Math.max(4, Math.round(box.w * 0.56));
    const ry = box.y + Math.round(box.h * 0.16);
    px(ctx, rx, ry, col, rw, 1);
    px(ctx, rx + 2, ry - 1, hi, Math.max(2, rw - 4), 1);
    if (winterW > 0.55) {
      px(ctx, box.x + Math.round(box.w * 0.14), ry + 2, col, Math.max(2, Math.round(box.w * 0.2)), 1);
      px(ctx, box.x + Math.round(box.w * 0.66), ry + 2, col, Math.max(2, Math.round(box.w * 0.2)), 1);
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

  // 2.5D 弹性挤压拉伸像素精灵（脚底锚定，绝不飘离地面阴影）
  function drawCrispSpriteSquashPx(ctx, img, cx, footY, baseW, baseH, sx = 1, sy = 1, flipX = false, alpha = 1) {
    if (!isImgReady(img)) return;
    const dw = Math.max(4, Math.round(baseW * sx));
    const dh = Math.max(4, Math.round(baseH * sy));
    const dy = Math.round(footY - dh);
    ctx.save();
    if (alpha < 1) ctx.globalAlpha = alpha;
    ctx.imageSmoothingEnabled = false;
    if (flipX) {
      ctx.translate(Math.round(cx), dy);
      ctx.scale(-1, 1);
      ctx.drawImage(img, -Math.round(dw * 0.5), 0, dw, dh);
    } else {
      ctx.drawImage(img, Math.round(cx - dw * 0.5), dy, dw, dh);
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
  // 5. 手绘像素精灵建筑渲染库（全部 32 张 bld_*.webp + 四阶奇观 + 篝火热泉 + 有机农田）
  // =========================================================================
  const OCEAN_SAFE_SPRITES = new Set([
    'bld_ocean_hut', 'bld_ocean_longhouse', 'bld_ocean_granary',
    'bld_ocean_workshop', 'bld_ocean_stele', 'bld_ocean_smelter',
    'bld_ocean_tower', 'bld_ocean_mine', 'bld_ocean_pen',
    'bld_prop_kelp_rack', 'bld_prop_stones',
    'bld_wonder_ocean_s1', 'bld_wonder_ocean_s2',
    'spr_sea_prey', 'spr_reef_fish', 'spr_raider_ocean',
    'spr_pest_urchin', 'spr_jelly_glow', 'spr_ocean_convoy'
  ]);

  // 通用生态/敌群/商队像素精灵渲染器（严格执行 OCEAN_SAFE_SPRITES 水下纯净守卫并纳入调试追踪）
  function drawActorSprite(ctx, key, cx, cy, w, h, opts = {}) {
    if (!key) return false;
    if (opts.isOcean && !OCEAN_SAFE_SPRITES.has(key)) return false;
    const img = getImageByKey(key);
    if (!isImgReady(img)) return false;
    if (activeActorTracker && opts.track !== false) {
      activeActorTracker.add(key);
    }
    const dw = w || img.naturalWidth;
    const dh = h || img.naturalHeight;
    if (opts.shadow) {
      const sRx = Math.max(4, Math.round(dw * 0.38));
      const sRy = Math.max(2, Math.round(dh * 0.14));
      drawPixelOvalShadow(ctx, cx, cy + Math.round(dh * 0.45), sRx, sRy);
    }
    if (opts.swim) {
      drawSwimmingSpritePx(ctx, img, cx, cy, dw, dh, opts.t || 0, opts.freq || 5.4, opts.amp || 0.9, !!opts.flipX);
    } else if (opts.squash) {
      drawCrispSpriteSquashPx(ctx, img, cx, cy + Math.round(dh * 0.5), dw, dh, opts.sx || 1, opts.sy || 1, !!opts.flipX, opts.alpha !== undefined ? opts.alpha : 1);
    } else {
      drawCrispSpritePx(ctx, img, cx, cy, dw, dh, !!opts.flipX, opts.alpha !== undefined ? opts.alpha : 1);
    }
    return true;
  }

  const BLD_SPRITE_META = {
    bld_hut:              { footInsetRatio: 0.09, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.36, doorOffY: 0.78 },
    bld_hut_plant:        { footInsetRatio: 0.08, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.42, doorOffY: 0.76 },
    bld_hut_fungi:        { footInsetRatio: 0.09, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 1, doorOffX: 0.64, doorOffY: 0.80 },
    bld_hut_avian:        { footInsetRatio: 0.07, shadowRxRatio: 0.36, shadowRyRatio: 0.13, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.56 },
    bld_longhouse:        { footInsetRatio: 0.10, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.65, doorOffY: 0.72 },
    bld_granary:          { footInsetRatio: 0.08, shadowRxRatio: 0.40, shadowRyRatio: 0.14, shadowYOff: 1, doorOffX: 0.56, doorOffY: 0.68 },
    bld_granary_fungi:    { footInsetRatio: 0.09, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.62, doorOffY: 0.78 },
    bld_shed:             { footInsetRatio: 0.10, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.52, doorOffY: 0.68 },
    bld_workshop:         { footInsetRatio: 0.10, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.68 },
    bld_sundial:          { footInsetRatio: 0.18, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 0, doorOffX: 0.50, doorOffY: 0.50 },
    bld_totem:            { footInsetRatio: 0.07, shadowRxRatio: 0.32, shadowRyRatio: 0.12, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.45 },
    bld_kiln:             { footInsetRatio: 0.09, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.34, doorOffY: 0.78 },
    bld_watchtower:       { footInsetRatio: 0.07, shadowRxRatio: 0.36, shadowRyRatio: 0.13, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.24 },
    bld_mine_portal:      { footInsetRatio: 0.09, shadowRxRatio: 0.46, shadowRyRatio: 0.14, shadowYOff: 1, doorOffX: 0.56, doorOffY: 0.66 },
    bld_pasture:          { footInsetRatio: 0.12, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0, doorOffX: 0.50, doorOffY: 0.55 },
    bld_market:           { footInsetRatio: 0.10, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.64 },
    bld_ocean_hut:        { footInsetRatio: 0.09, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.36, doorOffY: 0.78 },
    bld_ocean_longhouse:  { footInsetRatio: 0.10, shadowRxRatio: 0.46, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.62, doorOffY: 0.76 },
    bld_ocean_granary:    { footInsetRatio: 0.09, shadowRxRatio: 0.44, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.30, doorOffY: 0.72 },
    bld_ocean_workshop:   { footInsetRatio: 0.10, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.18 },
    bld_ocean_stele:      { footInsetRatio: 0.09, shadowRxRatio: 0.36, shadowRyRatio: 0.13, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.42 },
    bld_ocean_smelter:    { footInsetRatio: 0.10, shadowRxRatio: 0.45, shadowRyRatio: 0.15, shadowYOff: 1, doorOffX: 0.38, doorOffY: 0.78 },
    bld_ocean_tower:      { footInsetRatio: 0.07, shadowRxRatio: 0.34, shadowRyRatio: 0.12, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.12 },
    bld_ocean_mine:       { footInsetRatio: 0.10, shadowRxRatio: 0.46, shadowRyRatio: 0.14, shadowYOff: 1, doorOffX: 0.50, doorOffY: 0.64 },
    bld_ocean_pen:        { footInsetRatio: 0.11, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0, doorOffX: 0.50, doorOffY: 0.50 },
    bld_prop_logs:        { footInsetRatio: 0.12, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 0 },
    bld_prop_stones:      { footInsetRatio: 0.12, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 0 },
    bld_prop_kelp_rack:   { footInsetRatio: 0.12, shadowRxRatio: 0.42, shadowRyRatio: 0.14, shadowYOff: 0 },
    bld_wonder_land_s1:   { footInsetRatio: 0.11, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0 },
    bld_wonder_land_s2:   { footInsetRatio: 0.11, shadowRxRatio: 0.48, shadowRyRatio: 0.16, shadowYOff: 0 },
    bld_wonder_ocean_s1:  { footInsetRatio: 0.11, shadowRxRatio: 0.46, shadowRyRatio: 0.16, shadowYOff: 0 },
    bld_wonder_ocean_s2:  { footInsetRatio: 0.11, shadowRxRatio: 0.48, shadowRyRatio: 0.16, shadowYOff: 0 }
  };

  // 通用手绘像素建筑精灵渲染器（严格整数坐标 + imageSmoothingEnabled=false + 像素阴影 + 调试统计）
  function drawBuildingSprite(ctx, key, footX, footY, scale = 1, opts = {}) {
    if (!key) return null;
    // 水下硬科幻纯净守卫：若传入 isOcean 标志，绝不允许绘制任何干地木火精灵！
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
      : Math.round(dh * (meta.footInsetRatio !== undefined ? meta.footInsetRatio : 0.09));

    const fx = Math.round(footX);
    const fy = Math.round(footY);
    const dx = Math.round(footX - dw * 0.5);
    const dy = Math.round(footY - dh + footInset);

    if (!opts.noShadow) {
      const shadowRx = opts.shadowRx !== undefined
        ? Math.round(opts.shadowRx)
        : Math.max(4, Math.round(dw * (meta.shadowRxRatio || 0.43)));
      const shadowRy = opts.shadowRy !== undefined
        ? Math.round(opts.shadowRy)
        : Math.max(2, Math.round(dw * (meta.shadowRyRatio || 0.14)));
      const shadowYOff = opts.shadowYOff !== undefined
        ? Math.round(opts.shadowYOff)
        : Math.round((meta.shadowYOff || 0) * scale);
      drawPixelOvalShadow(ctx, fx, fy + shadowYOff, shadowRx, shadowRy);
    }

    if (opts.isHovered) {
      const hoverCol = opts.isOcean ? 'rgba(94, 234, 212, 0.52)' : 'rgba(250, 204, 21, 0.52)';
      drawBayerPixelLight(ctx, fx, Math.round(dy + dh * 0.52), Math.round(Math.max(dw, dh) * 0.62), hoverCol, 0.42);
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
      ctx.strokeStyle = opts.isOcean ? '#5eead4' : '#facc15';
      ctx.lineWidth = 1;
      ctx.setLineDash([3, 2]);
      ctx.strokeRect(dx - 0.5, dy - 0.5, dw + 1, dh + 1);
      ctx.restore();
    }

    return {
      key, x: dx, y: dy, w: dw, h: dh, footX: fx, footY: fy,
      doorX: Math.round(dx + dw * (meta.doorOffX !== undefined ? meta.doorOffX : 0.5)),
      doorY: Math.round(dy + dh * (meta.doorOffY !== undefined ? meta.doorOffY : 0.76))
    };
  }

  function getShelterSpriteKey(profile, species, isLonghouse) {
    if (profile && profile.isAquatic) {
      return isLonghouse ? 'bld_ocean_longhouse' : 'bld_ocean_hut';
    }
    if (isLonghouse) return 'bld_longhouse';
    if (profile && profile.isPlant) return 'bld_hut_plant';
    if (profile && profile.isFungi) return 'bld_hut_fungi';
    const isAvianSp = !!(
      (profile && profile.isAvian) ||
      (species && (species.locomotion === 'fly' || species.move === 'fly' || species.id === 'corvid' || species.id === 'pterosaur'))
    );
    if (isAvianSp) return 'bld_hut_avian';
    return 'bld_hut';
  }

  function drawShelterSprite(ctx, x, y, profile, species, isLonghouse, warmGlow, scale = 1, t = 0) {
    const isOcean = !!(profile && profile.isAquatic);
    const key = getShelterSpriteKey(profile, species, isLonghouse);
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean });
    const glow = typeof warmGlow === 'number' ? clamp01(warmGlow) : (warmGlow ? 0.85 : 0);
    const winterW = getSeasonWeights(lastView).winter;

    if (box) {
      if (!isOcean && winterW > 0.28) {
        drawRoofFrostAccent(ctx, box, winterW);
      }
      if (glow > 0.18) {
        const glowR = Math.max(7, Math.round((isLonghouse ? 16 : 12) * scale * (0.7 + glow * 0.35)));
        const lightCol = isOcean ? 'rgba(94, 234, 212, 0.58)' : 'rgba(251, 191, 36, 0.62)';
        drawBayerPixelLight(ctx, box.doorX, box.doorY, glowR, lightCol, 0.24 + glow * 0.30);
        if (scale >= 0.65 && glow > 0.35) {
          px(ctx, box.doorX - 1, box.doorY - 1, isOcean ? '#99f6e4' : '#fde047', 2, 2);
        }
        // 冬季陆地居所屋顶袅袅暖烟（水下绝不画烟！）
        if (!isOcean && winterW > 0.42 && (isLonghouse || scale >= 0.7)) {
          drawSmokePuffs(ctx, box.footX + Math.round(box.w * 0.14), box.y + Math.round(box.h * 0.12), t, scale * 0.68, 2, (x + y) * 0.013);
        }
      }
    }
    return box;
  }

  // 架空粮仓 / 孢子大菌仓 / 储物棚 / 海底冷流储鲜窖
  function drawGranaryOrShedSprite(ctx, x, y, hasGranary, profile, warmGlow, flash, scale = 1) {
    const isOcean = !!(profile && profile.isAquatic);
    let key;
    let sc = scale;
    if (isOcean) {
      key = 'bld_ocean_granary';
      sc = hasGranary ? scale : scale * 0.85;
    } else if (hasGranary) {
      key = (profile && profile.isFungi) ? 'bld_granary_fungi' : 'bld_granary';
    } else {
      key = 'bld_shed';
    }
    const box = drawBuildingSprite(ctx, key, x, y, sc, { isOcean });
    const glow = typeof warmGlow === 'number' ? clamp01(warmGlow) : (warmGlow ? 0.85 : 0);
    const winterW = getSeasonWeights(lastView).winter;
    if (box) {
      if (!isOcean && winterW > 0.28) drawRoofFrostAccent(ctx, box, winterW);
      if (flash) {
        drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.45), Math.round(24 * sc),
          isOcean ? 'rgba(153, 246, 228, 0.72)' : 'rgba(254, 240, 138, 0.72)', 0.62);
      } else if (glow > 0.22) {
        drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round(14 * sc),
          isOcean ? 'rgba(94, 234, 212, 0.50)' : 'rgba(251, 191, 36, 0.48)', 0.20 + glow * 0.28);
      }
    }
    return box;
  }

  // 石器工坊 & 织布坊装饰 / 海底玄武珊瑚工坊 & 海藻织索架
  function drawWorkshopSprite(ctx, x, y, b, techs, t, isOcean, warmGlow, isDedicatedMap, scale = 1, isHovered = false) {
    const hasBuilding = (b.workshop || 0) > 0 || (b.weaver || 0) > 0;
    const ix = Math.round(x);
    const iy = Math.round(y);
    const glow = typeof warmGlow === 'number' ? clamp01(warmGlow) : (warmGlow ? 0.85 : 0);
    const winterW = getSeasonWeights(lastView).winter;

    if (!hasBuilding) {
      if (techs && techs.workshop_tech) {
        if (!isDedicatedMap) {
          drawPixelOvalShadow(ctx, ix, iy + 2, Math.round(16 * scale), Math.round(5 * scale));
          drawPixelOval(ctx, ix, iy - 1, Math.round(14 * scale), Math.round(5 * scale),
            isOcean ? '#243b46' : '#78716c', isOcean ? '#587d8c' : '#d6d3d1',
            isOcean ? '#14242c' : '#57534e', isOcean ? '#0a161d' : '#261e15');
        }
        drawOutlinedRect(ctx, ix - 4, iy - 7, 7, 3, isOcean ? '#5eead4' : '#e7e5e4', isOcean ? '#0a161d' : '#261e15');
        px(ctx, ix - 3, iy - 6, '#ffffff', 4, 1);
        if (sceneSim.hearthAnvilFlash > 0) {
          drawBayerPixelLight(ctx, ix, iy - 5, Math.round(20 * scale),
            isOcean ? 'rgba(94, 234, 212, 0.78)' : 'rgba(251, 146, 60, 0.78)', 0.65);
        }
      }
      return null;
    }

    const key = isOcean ? 'bld_ocean_workshop' : 'bld_workshop';
    const box = drawBuildingSprite(ctx, key, ix, iy, scale, { isOcean, isHovered });

    if (box && !isOcean && winterW > 0.28) drawRoofFrostAccent(ctx, box, winterW);

    // 建成织布坊 / 编藻坊后，在工坊右侧增添鲜明织布彩旗或发光海藻纺索架
    if ((b.weaver || 0) > 0 && box) {
      const wx = box.x + box.w + (scale >= 0.7 ? 2 : 1);
      const wy = box.footY - Math.round(2 * scale);
      const sw = Math.round(Math.sin(t * 3.6) * (scale >= 0.7 ? 1.4 : 0.7));
      if (isOcean) {
        const ph = Math.max(6, Math.round(14 * scale));
        px(ctx, wx - 1, wy - ph, '#0a161d', 3, ph + 1);
        px(ctx, wx, wy - ph + 1, '#0f766e', 1, ph - 1);
        drawOutlinedRect(ctx, wx - 2, wy - ph + 2, Math.max(4, Math.round(6 * scale)), Math.max(3, Math.round(4 * scale)), '#4d7c0f', '#0a161d');
        px(ctx, wx - 1, wy - ph + 3, '#84cc16', Math.max(2, Math.round(4 * scale)), 1);
        px(ctx, wx + 1 + sw, wy - ph + 6, '#5eead4', Math.max(2, Math.round(4 * scale)), 2);
        px(ctx, wx + sw, wy - ph + 8, '#99f6e4', Math.max(2, Math.round(3 * scale)), 1);
      } else {
        const ph = Math.max(7, Math.round(16 * scale));
        px(ctx, wx - 1, wy - ph, '#261e15', 3, ph + 1);
        px(ctx, wx, wy - ph + 1, '#78350f', 1, ph - 1);
        const bw = Math.max(4, Math.round(7 * scale));
        px(ctx, wx + 1, wy - ph + 1, '#261e15', bw + 1, Math.max(5, Math.round(9 * scale)));
        px(ctx, wx + 1, wy - ph + 2, '#dc2626', bw, Math.max(2, Math.round(3 * scale)));
        px(ctx, wx + 1 + sw, wy - ph + 2 + Math.max(2, Math.round(3 * scale)), '#f59e0b', bw, Math.max(2, Math.round(2.5 * scale)));
        px(ctx, wx + 1 + sw, wy - ph + 2 + Math.max(4, Math.round(5.5 * scale)), '#0d9488', Math.max(2, bw - 1), Math.max(2, Math.round(2.5 * scale)));
      }
    }

    if (box) {
      if (sceneSim.hearthAnvilFlash > 0) {
        drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.52), Math.round(22 * scale),
          isOcean ? 'rgba(94, 234, 212, 0.78)' : 'rgba(251, 146, 60, 0.78)', 0.66);
      } else if (glow > 0.18 || isOcean) {
        drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round((12 + glow * 7) * scale),
          isOcean ? 'rgba(94, 234, 212, 0.56)' : 'rgba(251, 191, 36, 0.50)', isOcean ? (0.34 + glow * 0.16) : (0.22 + glow * 0.30));
      }
    }
    return box;
  }

  // 巨石日晷 & 氏族图腾（陆地）/ 潮汐石碑（水栖）
  function drawSundialAndTotemSprites(ctx, x, y, t, state, viewData, scale = 1, isOverview = false, isHovered = false) {
    const b = (state && state.buildings) || {};
    const techs = (state && state.techs) || {};
    const isOcean = !!(viewData && viewData.profile && viewData.profile.isAquatic);
    const hasDial = !!techs.sundial || (b.elder_circle || 0) > 0;
    const hasTotem = (b.totem || 0) > 0;
    if (!hasDial && !hasTotem) return null;

    if (isOcean) {
      const box = drawBuildingSprite(ctx, 'bld_ocean_stele', x, y, scale, { isOcean: true, isHovered });
      if (box) {
        const pulse = Math.sin(t * 3.4) * 0.5 + 0.5;
        if (hasTotem || (state && state.festivalTimer > 0)) {
          const r = Math.round(((state && state.festivalTimer > 0) ? 26 : 18) * scale);
          drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.36), r, 'rgba(94, 234, 212, 0.62)', 0.52);
          if (state && state.festivalTimer > 0) {
            drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.22), Math.round(16 * scale), 'rgba(254, 240, 138, 0.55)', 0.48);
          }
          const ry = box.y + Math.round(box.h * (0.28 + pulse * 0.24));
          px(ctx, box.footX - 1, ry, '#fef9c3', 2, 1);
          px(ctx, box.footX - 3, ry + 3, '#5eead4', 1, 1);
          px(ctx, box.footX + 3, ry - 2, '#99f6e4', 1, 1);
        } else {
          drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.42), Math.round(13 * scale), 'rgba(94, 234, 212, 0.42)', 0.34);
        }
        if (sceneSim.hearthSundialFlash > 0 && !isOverview) {
          drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.45), Math.round(24 * scale), 'rgba(153, 246, 228, 0.75)', 0.64);
        }
      }
      return box;
    }

    let dialBox = null;
    if (hasDial) {
      const dx = hasTotem && !isOverview ? x - Math.round(10 * scale) : x;
      dialBox = drawBuildingSprite(ctx, 'bld_sundial', dx, y, scale, { isOcean: false, isHovered });
      if (dialBox && !isOverview && sceneSim.hearthSundialFlash > 0) {
        drawBayerPixelLight(ctx, dialBox.footX, dialBox.y + Math.round(dialBox.h * 0.45), Math.round(22 * scale), 'rgba(153, 246, 228, 0.72)', 0.62);
      }
    }
    if (hasTotem) {
      const tx = isOverview ? x : (hasDial ? x + Math.round(22 * scale) : x);
      const ty = isOverview ? y : y + Math.round(2 * scale);
      const totemBox = drawBuildingSprite(ctx, 'bld_totem', tx, ty, scale * (isOverview ? 0.96 : 1.02), { isOcean: false, isHovered: isHovered && !hasDial });
      if (totemBox && state && state.festivalTimer > 0) {
        drawBayerPixelLight(ctx, totemBox.footX, totemBox.y + Math.round(totemBox.h * 0.36), Math.round(24 * scale), 'rgba(253, 224, 71, 0.72)', 0.62);
      }
      return totemBox || dialBox;
    }
    return dialBox;
  }

  // 高温陶窑（陆地 bld_kiln + 持续上升像素烟团）/ 玄武岩热泉熔铸室（水栖 bld_ocean_smelter + 气泡柱）
  function drawKilnSprite(ctx, x, y, t, isOcean, scale = 1) {
    const key = isOcean ? 'bld_ocean_smelter' : 'bld_kiln';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean });
    if (!box) return null;

    const pulse = Math.sin(t * 9.5) * 0.5 + 0.5;
    if (isOcean) {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round(22 * scale), 'rgba(45, 212, 191, 0.66)', 0.56);
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round(12 * scale), 'rgba(253, 224, 71, 0.48)', 0.44);
      if (scale >= 0.65) {
        px(ctx, box.doorX - 1, box.doorY - 1, pulse > 0.45 ? '#fef9c3' : '#5eead4', 2, 2);
      }
      drawVentBubbles(ctx, box.footX, box.y + Math.round(box.h * 0.12), t, scale, scale >= 0.7 ? 6 : 4, 0.3);
    } else {
      drawBayerPixelLight(ctx, box.doorX, box.doorY, Math.round(24 * scale), 'rgba(249, 115, 22, 0.70)', 0.60);
      if (scale >= 0.65) {
        px(ctx, box.doorX - 1, box.doorY - 1, pulse > 0.45 ? '#fef08a' : '#fb923c', 2, 2);
      }
      drawSmokePuffs(ctx, box.x + Math.round(box.w * 0.48), box.y + Math.round(box.h * 0.08), t, scale * 1.05, scale >= 0.7 ? 5 : 3, 0.17);
    }
    return box;
  }

  // 易物市集（陆地 bld_market + 往来行商车 spr_caravan_cart）/ 珊瑚珍珠易货台（水栖 + spr_ocean_convoy）
  function drawMarketSprite(ctx, x, y, t, isOcean, warmGlow, scale = 1, isHovered = false) {
    const glow = typeof warmGlow === 'number' ? clamp01(warmGlow) : (warmGlow ? 0.85 : 0);
    const winterW = getSeasonWeights(lastView).winter;
    let box = null;
    if (isOcean) {
      box = drawBuildingSprite(ctx, 'bld_ocean_workshop', x, y, scale * 0.88, { isOcean: true, isHovered });
      if (box) {
        const shimmer = Math.sin(t * 3.8) > 0 ? '#ffffff' : '#fef9c3';
        const py = box.y + Math.round(box.h * 0.54);
        px(ctx, box.footX - Math.round(7 * scale), py, '#fef9c3', Math.max(2, Math.round(3 * scale)), 2);
        px(ctx, box.footX - Math.round(1 * scale), py - 1, shimmer, Math.max(2, Math.round(3 * scale)), 2);
        px(ctx, box.footX + Math.round(5 * scale), py, '#5eead4', Math.max(2, Math.round(3 * scale)), 2);
        const r = Math.round((sceneSim.marketFlash > 0 ? 24 : (13 + glow * 6)) * scale);
        drawBayerPixelLight(ctx, box.footX, py, r, 'rgba(94, 234, 212, 0.58)', sceneSim.marketFlash > 0 ? 0.62 : (0.40 + glow * 0.14));
      }
    } else {
      box = drawBuildingSprite(ctx, 'bld_market', x, y, scale, { isOcean: false, isHovered });
      if (box) {
        if (winterW > 0.28) drawRoofFrostAccent(ctx, box, winterW);
        if (sceneSim.marketFlash > 0) {
          drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.52), Math.round(24 * scale), 'rgba(254, 240, 138, 0.72)', 0.64);
        } else if (glow > 0.2) {
          drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.55), Math.round(17 * scale), 'rgba(251, 191, 36, 0.58)', 0.24 + glow * 0.28);
        }
      }
    }

    // 往来商队（陆地 spr_caravan_cart 缓行停靠 / 水下 spr_ocean_convoy 巡游停靠）
    if (box) {
      const cyc = (t * 0.085) % 1; // 0..0.38 驶来, 0.38..0.68 停泊交易, 0.68..1.0 启程离开
      let dist = 0;
      let flip = false;
      let moving = false;
      if (cyc < 0.38) {
        const u = easeOutCubic(cyc / 0.38);
        dist = (1 - u) * 38 * scale;
        flip = false;
        moving = u < 0.94;
      } else if (cyc < 0.68) {
        dist = 0;
        flip = false;
        moving = false;
      } else {
        const u = easeInCubic((cyc - 0.68) / 0.32);
        dist = u * 40 * scale;
        flip = true;
        moving = true;
      }
      const cx = Math.round(box.footX - (20 * scale) - dist);
      const cy = Math.round(box.footY + (3 * scale) + (moving ? Math.sin(t * (isOcean ? 4.2 : 12)) * (isOcean ? 1.5 : 0.7) : (isOcean ? Math.sin(t * 2.2) * 0.8 : 0)));
      const cw = Math.max(12, Math.round((isOcean ? 26 : 24) * scale));
      const ch = Math.max(10, Math.round((isOcean ? 19 : 19) * scale));
      if (cx > -16 && cx < WORLD_W + 16) {
        drawActorSprite(ctx, isOcean ? 'spr_ocean_convoy' : 'spr_caravan_cart', cx, cy - Math.round(ch * 0.35), cw, ch, {
          isOcean,
          flipX: flip,
          shadow: true,
          swim: isOcean,
          t,
          freq: 4.5,
          amp: 0.7
        });
        if (isOcean && moving && Math.sin(t * 9) > 0.3) {
          px(ctx, cx + (flip ? -Math.round(cw * 0.45) : Math.round(cw * 0.45)), cy - 3, '#ccfbf1', 1, 1);
        }
      }
    }
    return box;
  }

  // 驯化畜栏（陆地 bld_pasture + 漫步绵羊 spr_livestock_sheep）/ 圈养鱼礁栏（水栖 bld_ocean_pen + 游弋鱼群 spr_reef_fish）
  function drawPastureSprite(ctx, x, y, t, isOcean, warmGlow, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_ocean_pen' : 'bld_pasture';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    const glow = typeof warmGlow === 'number' ? clamp01(warmGlow) : (warmGlow ? 0.85 : 0);
    if (box) {
      const critters = scale >= 0.75 ? 3 : 2;
      for (let i = 0; i < critters; i++) {
        const ang = t * (isOcean ? (0.85 + i * 0.25) : (0.42 + i * 0.16)) + i * 2.15;
        const rx = Math.round(box.w * (0.24 + (i % 2) * 0.08));
        const ry = Math.round(box.h * 0.14);
        const ax = Math.round(box.footX + Math.cos(ang) * rx);
        const ay = Math.round(box.y + box.h * 0.56 + Math.sin(ang) * ry);
        const flip = -Math.sin(ang) < 0;
        if (isOcean) {
          const fw = Math.max(9, Math.round(14 * scale));
          const fh = Math.max(7, Math.round(11 * scale));
          drawActorSprite(ctx, 'spr_reef_fish', ax, ay, fw, fh, { isOcean: true, flipX: flip, swim: true, t: t + i, freq: 6.2, amp: 0.7 });
        } else {
          const hop = Math.abs(Math.sin(t * 3.8 + i * 1.9)) * (scale >= 0.75 ? 1.4 : 0.7);
          const sw = Math.max(9, Math.round(15 * scale));
          const sh = Math.max(8, Math.round(13 * scale));
          drawActorSprite(ctx, 'spr_livestock_sheep', ax, ay - hop, sw, sh, { isOcean: false, flipX: flip, shadow: scale >= 0.75 });
        }
      }

      if (sceneSim.pastureFlash > 0) {
        drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.50), Math.round(24 * scale),
          isOcean ? 'rgba(94, 234, 212, 0.72)' : 'rgba(254, 240, 138, 0.72)', 0.64);
      } else if (glow > 0.25 && isOcean) {
        drawBayerPixelLight(ctx, box.footX, box.y + Math.round(box.h * 0.48), Math.round(16 * scale), 'rgba(94, 234, 212, 0.48)', 0.24 + glow * 0.22);
      }
    }
    return box;
  }

  // 木栅哨塔（陆地 bld_watchtower）/ 珊瑚哨戒尖塔（水栖 bld_ocean_tower）
  function drawWatchtowerSprite(ctx, x, y, t, isOcean, warmGlow, hasRaid, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_ocean_tower' : 'bld_watchtower';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    const glow = typeof warmGlow === 'number' ? clamp01(warmGlow) : (warmGlow ? 0.85 : 0);
    if (box && (glow > 0.2 || hasRaid || isOcean)) {
      const beaconY = box.y + Math.round(box.h * (isOcean ? 0.12 : 0.24));
      const pulse = Math.sin(t * (hasRaid ? 9.0 : 3.5)) * 0.5 + 0.5;
      const rad = Math.round(((hasRaid ? 28 : (13 + glow * 9)) + pulse * 4) * scale);
      const col = hasRaid
        ? 'rgba(251, 113, 133, 0.68)'
        : (isOcean ? 'rgba(94, 234, 212, 0.66)' : 'rgba(251, 191, 36, 0.65)');
      drawBayerPixelLight(ctx, box.footX, beaconY, rad, col, hasRaid ? 0.62 : (0.30 + glow * 0.28));
      if (scale >= 0.7 && (glow > 0.35 || hasRaid || pulse > 0.5)) {
        px(ctx, box.footX, beaconY, isOcean ? '#ffffff' : '#fef08a', 2, 2);
      }
    }
    return box;
  }

  // 露天铜矿井口（陆地 bld_mine_portal）/ 玄武岩矿洞拱门（水栖 bld_ocean_mine）
  function drawMinePortalSprite(ctx, x, y, t, isOcean, warmGlow, scale = 1, isHovered = false) {
    const key = isOcean ? 'bld_ocean_mine' : 'bld_mine_portal';
    const box = drawBuildingSprite(ctx, key, x, y, scale, { isOcean, isHovered });
    const glow = typeof warmGlow === 'number' ? clamp01(warmGlow) : (warmGlow ? 0.85 : 0);
    if (box) {
      const pulse = Math.sin(t * 4.2) * 0.5 + 0.5;
      if (isOcean) {
        const rad = Math.round((17 + glow * 7) * scale);
        drawBayerPixelLight(ctx, box.x + Math.round(box.w * 0.20), box.y + Math.round(box.h * 0.64), Math.round(rad * 0.75), 'rgba(94, 234, 212, 0.58)', 0.46);
        drawBayerPixelLight(ctx, box.x + Math.round(box.w * 0.80), box.y + Math.round(box.h * 0.60), Math.round(rad * 0.85), 'rgba(45, 212, 191, 0.64)', 0.52);
        drawVentBubbles(ctx, box.footX, box.y + Math.round(box.h * 0.16), t, scale * 0.85, 3, 0.7);
        if (pulse > 0.55) {
          px(ctx, box.x + Math.round(box.w * 0.80), box.y + Math.round(box.h * 0.56), '#fef9c3', 1, 1);
        }
      } else {
        const rad = Math.round((14 + glow * 8) * scale);
        drawBayerPixelLight(ctx, box.doorX, box.doorY, rad, 'rgba(251, 191, 36, 0.60)', 0.34 + glow * 0.22);
        if (scale >= 0.7 && pulse > 0.4) {
          px(ctx, box.doorX, box.doorY - 1, '#fef08a', 2, 2);
        }
      }
    }
    return box;
  }

  // 四阶奇观大工程（0阶基石圈 -> 1/2阶 s1 -> 3/4阶 s2 + 太阳金环/潮汐光核）
  function drawWonderMonument(ctx, x, y, ws, t, isOcean, warmGlow, isOverview = false, isHovered = false) {
    const ix = Math.round(x);
    const iy = Math.round(y);
    const glow = typeof warmGlow === 'number' ? clamp01(warmGlow) : (warmGlow ? 0.85 : 0);
    const pulseBoost = sceneSim.wonderPulse > 0 ? 1.35 : 1.0;

    if (ws <= 0) {
      const sc = isOverview ? 0.52 : 1.0;
      const rx = Math.round(24 * sc);
      const ry = Math.round(9 * sc);
      const cy = iy - Math.round(5 * sc);
      drawPixelOvalShadow(ctx, ix, cy + Math.round(3 * sc), rx + 2, ry + 1);
      const stones = 12;
      const stFill = isOcean ? '#243b46' : '#a8a29e';
      const stHi = isOcean ? '#5eead4' : '#e7e5e4';
      const stBd = isOcean ? '#0a161d' : '#261e15';
      for (let i = 0; i < stones; i++) {
        const ang = (i / stones) * Math.PI * 2;
        const sx = Math.round(ix + Math.cos(ang) * rx);
        const sy = Math.round(cy + Math.sin(ang) * ry);
        const sw = Math.max(2, Math.round(4 * sc));
        const sh = Math.max(2, Math.round(3 * sc));
        drawOutlinedRect(ctx, sx - Math.floor(sw / 2), sy - Math.floor(sh / 2), sw, sh, stFill, stBd);
        px(ctx, sx - Math.floor(sw / 2), sy - Math.floor(sh / 2), stHi, Math.max(1, sw - 1), 1);
      }
      const stakes = [[-rx, 0], [rx, 0], [0, -ry], [0, ry]];
      const poleH = Math.max(4, Math.round(9 * sc));
      for (let i = 0; i < stakes.length; i++) {
        const pxX = ix + stakes[i][0];
        const pxY = cy + stakes[i][1];
        if (isOcean) {
          px(ctx, pxX - 1, pxY - poleH, '#0a161d', 3, poleH + 1);
          px(ctx, pxX, pxY - poleH + 1, '#0f766e', 1, poleH - 1);
          px(ctx, pxX, pxY - poleH, '#5eead4', 2, 2);
        } else {
          px(ctx, pxX - 1, pxY - poleH, '#261e15', 3, poleH + 1);
          px(ctx, pxX, pxY - poleH + 1, '#78350f', 1, poleH - 1);
          px(ctx, pxX + 1, pxY - poleH, i % 2 === 0 ? '#ef4444' : '#facc15', Math.max(2, Math.round(3 * sc)), 2);
        }
      }
      const shimR = Math.round((isOverview ? 16 : 26) * pulseBoost);
      drawBayerPixelLight(ctx, ix, cy - Math.round(2 * sc), shimR,
        isOcean ? 'rgba(94, 234, 212, 0.42)' : 'rgba(254, 240, 138, 0.42)',
        (0.32 + Math.sin(t * 2.8) * 0.08) * pulseBoost);
      if (isHovered) {
        ctx.save();
        ctx.strokeStyle = isOcean ? '#5eead4' : '#facc15';
        ctx.lineWidth = 1;
        ctx.setLineDash([3, 2]);
        ctx.strokeRect(ix - rx - 4.5, cy - ry - poleH - 2.5, (rx + 4) * 2 + 1, ry * 2 + poleH + 6);
        ctx.restore();
      }
      return null;
    }

    const isS2 = ws >= 3;
    const key = isOcean
      ? (isS2 ? 'bld_wonder_ocean_s2' : 'bld_wonder_ocean_s1')
      : (isS2 ? 'bld_wonder_land_s2' : 'bld_wonder_land_s1');

    let sc;
    if (isOverview) {
      sc = ws === 1 ? 0.48 : (ws === 2 ? 0.54 : (ws === 3 ? 0.56 : 0.60));
    } else {
      sc = ws === 1 ? 0.88 : (ws === 2 ? 1.0 : (ws === 3 ? 0.96 : 1.05));
    }

    if (ws >= 4) {
      const auraY = iy - Math.round((isOverview ? 18 : 34));
      const outerR = Math.round((isOverview ? 26 : 46) * (0.94 + Math.sin(t * 2.4) * 0.06) * pulseBoost);
      drawBayerPixelLight(ctx, ix, auraY, outerR,
        isOcean ? 'rgba(45, 212, 191, 0.54)' : 'rgba(251, 191, 36, 0.52)',
        (0.46 + glow * 0.16) * pulseBoost);
    }

    const box = drawBuildingSprite(ctx, key, ix, iy, sc, { isOcean, isHovered });
    if (!box) return null;

    const midY = box.y + Math.round(box.h * 0.42);

    if (ws === 1) {
      const gPhase = Math.sin(t * 5.4);
      if (gPhase > 0.2) {
        const gx = box.x + Math.round(box.w * (0.34 + 0.32 * (Math.cos(t * 1.4) * 0.5 + 0.5)));
        const gy = box.y + Math.round(box.h * 0.52);
        px(ctx, gx, gy - 2, '#fef9c3', 1, 5);
        px(ctx, gx - 2, gy, '#fef9c3', 5, 1);
        px(ctx, gx, gy, '#ffffff', 1, 1);
      }
      if (sceneSim.wonderPulse > 0) {
        drawBayerPixelLight(ctx, ix, midY, Math.round(28 * sc), isOcean ? 'rgba(94,234,212,0.68)' : 'rgba(254,240,138,0.68)', 0.58);
      }
    } else if (ws === 2) {
      const lineY = box.y + Math.round(box.h * 0.72);
      const lineCol = isOcean ? '#5eead4' : '#fde047';
      const span = Math.round(box.w * 0.30);
      px(ctx, ix - span, lineY, lineCol, span * 2, 1);
      px(ctx, ix - 1, lineY - Math.round(4 * sc), '#ffffff', 2, Math.max(2, Math.round(7 * sc)));
      const pStrength = (0.36 + Math.sin(t * 3.1) * 0.10) * pulseBoost;
      drawBayerPixelLight(ctx, ix, midY, Math.round(26 * sc * pulseBoost),
        isOcean ? 'rgba(94, 234, 212, 0.52)' : 'rgba(251, 191, 36, 0.48)', pStrength);
    } else if (ws === 3) {
      const ringY = box.y + Math.round(box.h * 0.34);
      const pStrength = (0.44 + Math.sin(t * 4.0) * 0.12) * pulseBoost;
      drawBayerPixelLight(ctx, ix, ringY, Math.round(26 * sc * pulseBoost),
        isOcean ? 'rgba(94, 234, 212, 0.58)' : 'rgba(249, 115, 22, 0.56)', pStrength);
      for (let k = 0; k < 3; k++) {
        const ang = t * 2.4 + (k * Math.PI * 2) / 3;
        const sx = ix + Math.round(Math.cos(ang) * 10 * sc);
        const sy = ringY + Math.round(Math.sin(ang) * 5 * sc);
        px(ctx, sx, sy, k === 0 ? '#ffffff' : (isOcean ? '#5eead4' : '#fef08a'), 2, 2);
      }
    } else if (ws >= 4) {
      const coreY = box.y + Math.round(box.h * 0.36);
      const innerR = Math.round((isOverview ? 15 : 26) * (0.92 + Math.sin(t * 3.4) * 0.08) * pulseBoost);
      drawBayerPixelLight(ctx, ix, coreY, innerR,
        isOcean ? 'rgba(254, 249, 195, 0.64)' : 'rgba(254, 240, 138, 0.66)',
        0.58 * pulseBoost);
      const moteCount = isOverview ? 5 : 8;
      for (let k = 0; k < moteCount; k++) {
        const ph = (t * 0.45 + k / moteCount) % 1;
        const mx = ix + Math.round(Math.sin(t * 1.9 + k * 2.3) * (isOverview ? 13 : 24));
        const my = box.y + Math.round(box.h * 0.55) - Math.round(ph * (isOverview ? 26 : 44));
        if (my < 1) continue;
        const col = (k % 3 === 0) ? '#ffffff' : (isOcean ? (k % 2 === 0 ? '#5eead4' : '#fef9c3') : (k % 2 === 0 ? '#fef08a' : '#fbbf24'));
        if (!isOverview && k % 3 === 0 && ph > 0.15 && ph < 0.85) {
          px(ctx, mx, my - 1, col, 1, 3);
          px(ctx, mx - 1, my, col, 3, 1);
        } else {
          px(ctx, mx, my, col, (k % 2 === 0 && !isOverview) ? 2 : 1, 1);
        }
      }
    }

    return box;
  }

  // 篝火（陆地：三色摇曳火舌+炭火+飘升火星与烟团）/ 海底热泉喷口（水栖：矿质辉光流+持续上升气泡柱）
  function drawHearthFire(ctx, x, y, t, hasFire, isOcean, warmGlow, stoked, large = false, hasPaintedRing = true) {
    const ix = Math.round(x);
    const iy = Math.round(y);
    const sc = large ? 1.4 : 1.0;
    const glow = typeof warmGlow === 'number' ? clamp01(warmGlow) : (warmGlow ? 0.85 : 0);

    if (isOcean) {
      const boost = (stoked ? 1.32 : 1.0) + Math.min(0.45, sceneSim.hearthFireFlare * 0.45);
      const pulse = Math.sin(t * 4.2) * 0.5 + 0.5;
      const mouthY = hasPaintedRing ? (iy - Math.round(4.5 * sc)) : (iy - Math.round(9 * sc));

      if (hasFire) {
        const glowR = Math.round((36 + glow * 22) * sc * boost);
        drawBayerPixelLight(ctx, ix, mouthY, glowR, 'rgba(45, 212, 191, 0.64)', 0.44 + glow * 0.28);
        drawBayerPixelLight(ctx, ix, mouthY - Math.round(1 * sc), Math.round(glowR * 0.52), 'rgba(253, 230, 138, 0.50)', 0.36 + glow * 0.20);
      }

      if (!hasPaintedRing) {
        drawPixelOvalShadow(ctx, ix, iy + Math.round(6 * sc), Math.round(16 * sc), Math.round(6 * sc));
        drawPixelOval(ctx, ix, iy + Math.round(2 * sc), Math.round(15 * sc), Math.round(6 * sc), '#243b46', '#4a6b78', '#152730', '#0a161d');
        drawPixelDome(ctx, ix, iy + Math.round(2 * sc), Math.round(10 * sc), Math.round(9 * sc), '#294450', '#587d8c', '#162b34', '#0a161d');
        drawPixelDome(ctx, ix, iy - Math.round(4 * sc), Math.round(7 * sc), Math.round(6 * sc), '#1e424a', '#4db6ac', '#112930', '#0a161d');
        drawPixelOval(ctx, ix, iy - Math.round(8 * sc), Math.round(5 * sc), Math.round(2.4 * sc), '#14585c', '#99f6e4', '#0d363a', '#0a161d');
      }

      if (hasFire) {
        if (hasPaintedRing) {
          drawPixelOval(ctx, ix, mouthY, Math.round(6.5 * sc), Math.round(2.6 * sc), '#0d9488', '#5eead4', '#115e59', '#0a161d');
        }
        const coreW = Math.max(4, Math.round((stoked ? 9 : 7) * sc));
        const coreH = Math.max(2, Math.round(2.4 * sc));
        px(ctx, ix - Math.floor(coreW / 2), mouthY - 1, '#5eead4', coreW, coreH);
        px(ctx, ix - Math.floor(coreW / 2) + 1, mouthY - 1, pulse > 0.45 ? '#fef9c3' : '#fde68a', Math.max(2, coreW - 2), Math.max(1, coreH - 1));

        const plumeH = Math.round((stoked ? 18 : 13) * sc);
        for (let col = -1; col <= 1; col++) {
          const hCol = plumeH - Math.abs(col) * Math.round(3 * sc);
          for (let seg = 0; seg < hCol; seg += 2) {
            const u = seg / Math.max(1, hCol);
            const sway = Math.round(Math.sin(t * 5.2 + col * 1.8 - u * 3.2) * (1.2 + u * 2.4) * sc);
            const pxX = ix + Math.round(col * 3.2 * sc) + sway;
            const pxY = mouthY - 2 - seg;
            const c = u < 0.35 ? 'rgba(254, 249, 195, 0.72)' : (u < 0.7 ? 'rgba(94, 234, 212, 0.62)' : 'rgba(153, 246, 228, 0.36)');
            px(ctx, pxX, pxY, c, u < 0.5 ? 2 : 1, 2);
          }
        }
      } else {
        px(ctx, ix - Math.round(1.5 * sc), mouthY, '#14b8a6', Math.round(3 * sc), 1);
      }

      const bubbleCount = hasFire ? (stoked ? 12 : 10) : 3;
      const maxRise = Math.round((hasFire ? (stoked ? 38 : 30) : 14) * sc);
      for (let i = 0; i < bubbleCount; i++) {
        const phase = (t * (hasFire ? 0.92 : 0.45) + i / bubbleCount) % 1;
        const bx = ix + Math.round(Math.sin(t * 2.8 + i * 2.1) * (2.4 + phase * 5.2) * sc);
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
        for (let k = 0; k < 5; k++) {
          const sp = (t * 1.25 + k * 0.2) % 1;
          const sx = ix + Math.round(Math.cos(t * 3.4 + k * 2.1) * 6.5 * sc);
          const sy = mouthY - Math.round(3 * sc + sp * 22 * sc);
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
    const boost = (stoked ? 1.28 : 1.0) + Math.min(0.45, sceneSim.hearthFireFlare * 0.45);
    const glowR = Math.round((32 + glow * 26) * sc * boost);

    drawBayerPixelLight(ctx, ix, iy - Math.round(4 * sc), glowR, 'rgba(251, 191, 36, 0.68)', 0.44 + glow * 0.34);

    px(ctx, ix - Math.round(5 * sc), iy - Math.round(1 * sc), '#431407', Math.round(10 * sc), Math.max(2, Math.round(3 * sc)));
    px(ctx, ix - Math.round(4 * sc), iy - Math.round(1 * sc), '#c2410c', Math.round(8 * sc), Math.max(1, Math.round(2 * sc)));
    px(ctx, ix - Math.round(2 * sc), iy - Math.round(1 * sc), '#fb923c', Math.round(4 * sc), 1);

    const tongues = [
      { ox: -3.2, h: (6.5 + (stoked ? 2.0 : 0)), w: 3.0, spd: 8.6, ph: 0.4 },
      { ox:  0.0, h: (10.0 + (stoked ? 2.8 : 0)), w: 4.2, spd: 11.2, ph: 1.7 },
      { ox:  3.0, h: (6.0 + (stoked ? 1.8 : 0)), w: 2.8, spd: 9.8, ph: 3.1 }
    ];
    for (let ti = 0; ti < tongues.length; ti++) {
      const tg = tongues[ti];
      const th = Math.max(4, Math.round((tg.h + Math.sin(t * tg.spd + tg.ph) * 1.4) * sc));
      const baseX = ix + Math.round(tg.ox * sc);
      for (let r = 0; r < th; r++) {
        const u = r / Math.max(1, th - 1);
        const sway = Math.round(Math.sin(t * tg.spd * 0.85 + tg.ph - u * 2.8) * (1.8 * u) * sc);
        const halfW = Math.max(0, Math.round(tg.w * sc * (1 - u * 0.92)));
        const py = iy - 1 - r;
        const cx = baseX + sway;
        px(ctx, cx - halfW - 1, py, '#431407', halfW * 2 + 3, 1);
        const col = u > 0.72 ? '#ea580c' : (u > 0.35 ? '#f59e0b' : '#ea580c');
        px(ctx, cx - halfW, py, col, halfW * 2 + 1, 1);
        if (halfW >= 1 && u < 0.78) {
          const iw = Math.max(1, Math.round(halfW * 0.7));
          px(ctx, cx - Math.floor(iw * 0.5), py, u < 0.38 ? '#fef08a' : '#facc15', iw, 1);
        }
        if (ti === 1 && u < 0.34 && halfW >= 1) {
          px(ctx, cx, py, '#ffffff', Math.max(1, Math.round(1.5 * sc)), 1);
        }
      }
    }

    // 飘升像素火星 + 柔和多团轻烟
    const emberCount = large ? 6 : 4;
    for (let e = 0; e < emberCount; e++) {
      const ph = (t * (0.78 + (e % 3) * 0.14) + e / emberCount) % 1;
      const ex = ix + Math.round(Math.sin(t * 4.2 + e * 2.3) * (3.5 + ph * 4.5) * sc);
      const ey = iy - Math.round((8 + ph * 20) * sc);
      px(ctx, ex, ey, e % 2 === 0 ? '#fef08a' : '#fb923c', 1, 1);
    }
    drawSmokePuffs(ctx, ix, iy - Math.round(11 * sc), t, sc * 0.95, large ? 5 : 3, 0.42);
  }

  // 总览地图有机像素农田 / 潮汐藻贝田 / 腐木菌床 / 烟熏肉架（彻底告别扁平绿色横条！）
  function drawOverviewFarmFields(ctx, sb, activePlots, t, viewData) {
    if (activePlots <= 0) return;
    const profile = (viewData && viewData.profile) || {};
    const seasonId = (viewData && viewData.season && viewData.season.id) || 'spring';
    const isWinter = seasonId === 'winter';
    const isOcean = !!profile.isAquatic;
    const isFungi = !!profile.isFungi;
    const isCarn = !!profile.isCarnivore;

    // 在 soilBounds [12, 142, 164, 222] 内均匀布置 2 行 × 3 列共 6 块有机小畦
    const colsGrid = 3;
    const plotW = 40;
    const plotH = 26;
    const startX = sb[0] + 10;
    const startY = sb[1] + 8;
    const gapX = 4;
    const gapY = 5;

    for (let idx = 0; idx < activePlots && idx < 6; idx++) {
      const gr = Math.floor(idx / colsGrid);
      const gc = idx % colsGrid;
      const px0 = startX + gc * (plotW + gapX);
      const py0 = startY + gr * (plotH + gapY);
      const ps = sceneSim.farmPlots[idx] || { growth: 0.85 };
      const g = ps.growth;
      const isRipe = g >= 0.85;

      // 细微翻耕垄沟肌理
      const soilCol = isOcean ? 'rgba(11, 56, 66, 0.72)' : (isFungi ? 'rgba(66, 36, 16, 0.72)' : 'rgba(72, 42, 20, 0.68)');
      const furrowCol = isOcean ? 'rgba(8, 38, 46, 0.75)' : 'rgba(48, 26, 12, 0.75)';
      ctx.fillStyle = soilCol;
      ctx.fillRect(px0, py0, plotW, plotH);
      for (let r = 0; r < 3; r++) {
        ctx.fillStyle = furrowCol;
        ctx.fillRect(px0 + 2, py0 + 5 + r * 8, plotW - 4, 1);
      }

      const tuftsX = 5;
      for (let r = 0; r < 3; r++) {
        const ry = py0 + 6 + r * 8;
        for (let c = 0; c < tuftsX; c++) {
          const cx = px0 + 4 + c * 8 + ((r & 1) ? 1 : 0);
          const wind = Math.round(Math.sin(t * 2.6 + cx * 0.08 + ry * 0.06) * (isRipe ? 1.1 : 0.6));

          if (isOcean && isCarn) {
            // 水下肉食：玄武盐渍礁篮（无火无木！）
            px(ctx, cx - 1, ry - 2, '#0a161d', 4, 4);
            px(ctx, cx, ry - 1, isRipe ? '#5eead4' : '#0f766e', 2, 2);
          } else if (isCarn) {
            // 陆地肉食：微型晾肉木架
            px(ctx, cx - 1, ry - 3, '#261e15', 4, 4);
            px(ctx, cx, ry - 2, isRipe ? '#d97706' : '#b91c1c', 2, 3);
          } else if (isFungi) {
            // 腐木斑点蘑菇簇
            px(ctx, cx, ry - 1, '#fef3c7', 1, 2);
            px(ctx, cx - 1, ry - 3, '#291509', 4, 3);
            px(ctx, cx - 1, ry - 2, isRipe ? '#f59e0b' : '#d97706', 3, 2);
            if (isRipe) px(ctx, cx, ry - 2, '#fef9c3', 1, 1);
          } else if (isOcean) {
            // 摇曳青碧海藻叶 + 珍珠贝壳
            const kh = g < 0.35 ? 2 : (isRipe ? 5 : 4);
            px(ctx, cx + wind, ry - kh, '#064e3b', 2, kh + 1);
            px(ctx, cx + wind, ry - kh, isRipe ? '#2dd4bf' : '#14b8a6', 1, kh);
            if (isRipe && (c + r) % 2 === 0) {
              px(ctx, cx + 2, ry - 1, '#fef9c3', 2, 1);
            }
          } else {
            // 陆地有机谷穗（嫩芽 -> 翠绿麦株 -> 随风摇曳的金黄穗头）
            if (g < 0.35) {
              px(ctx, cx, ry - 1, '#14532d', 2, 2);
              px(ctx, cx, ry - 2, '#86efac', 2, 1);
            } else if (g < 0.85) {
              const gCol = isWinter ? '#65a30d' : '#16a34a';
              const hiCol = isWinter ? '#bef264' : '#86efac';
              px(ctx, cx, ry - 3, '#14532d', 2, 4);
              px(ctx, cx + wind, ry - 4, gCol, 2, 3);
              px(ctx, cx + wind, ry - 4, hiCol, 1, 1);
            } else {
              const headCol = seasonId === 'winter' ? '#ca8a04' : '#eab308';
              px(ctx, cx, ry - 2, '#422006', 2, 3);
              px(ctx, cx + wind, ry - 4, headCol, 2, 3);
              px(ctx, cx + wind, ry - 5, '#fef08a', 2, 1);
            }
          }
        }
      }

      if (isWinter && !isOcean) {
        px(ctx, px0 + 6 + (idx * 7) % 18, py0 + 4, 'rgba(241,245,249,0.72)', 3, 1);
        px(ctx, px0 + 18 + (idx * 5) % 14, py0 + 16, 'rgba(241,245,249,0.72)', 2, 1);
      }
      if (isRipe && Math.sin(t * 4.5 + idx * 1.7) > 0.45) {
        px(ctx, px0 + plotW * 0.5, py0 + plotH * 0.45, '#ffffff', 1, 1);
      }
    }
  }

  // 农田 6 块动态有机像素作物畦（严格贴合 map_stone_farm.layout.json 坐标！）
  function drawFarmCropPlot(ctx, plot, plotSim, active, t, viewData, isDedicatedMap = true) {
    if (!active) return;

    const profile = viewData.profile || {};
    const seasonId = (viewData.season && viewData.season.id) || 'spring';
    const isWinter = seasonId === 'winter';
    const isOcean = !!profile.isAquatic;
    const isFungi = !!profile.isFungi;
    const isCarn = !!profile.isCarnivore;

    if (isOcean && !isDedicatedMap) {
      drawOutlinedRect(ctx, plot.x + 1, plot.y + 1, plot.w - 2, plot.h - 2, 'rgba(13, 64, 72, 0.52)', '#0c2730');
      px(ctx, plot.x + 2, plot.y + 2, '#1f4e56', plot.w - 4, 2);
    }

    const g = plotSim.growth;
    const isRipe = g >= 0.85;
    const rows = 4;
    const cols = Math.max(4, Math.floor((plot.w - 8) / 8));

    if (isCarn && isOcean) {
      // 水下肉食种：玄武岩盐渍礁篮与海藻挂架（严禁火炭、烟雾与旱木！）
      for (let r = 0; r < 2; r++) {
        const ly = plot.y + 12 + r * Math.floor(plot.h - 26);
        drawOutlinedRect(ctx, plot.x + 6, ly, plot.w - 12, 4, '#243b46', '#0a161d');
        px(ctx, plot.x + 7, ly + 1, '#4a6b78', plot.w - 14, 1);
        for (let c = 0; c < cols; c++) {
          const mx = plot.x + 10 + c * ((plot.w - 20) / Math.max(1, cols - 1));
          const sway = Math.round(Math.sin(t * 2.4 + c + r) * 0.8);
          drawOutlinedRect(ctx, mx - 2 + sway, ly + 4, 5, 7, isRipe ? '#0d9488' : '#0f766e', '#0a161d');
          px(ctx, mx - 1 + sway, ly + 5, isRipe ? '#fef9c3' : '#99f6e4', 3, 3);
        }
      }
      // 盐渍滤礁池气泡
      const bx = plot.cx + Math.round(Math.sin(t * 2.5 + plot.cx) * 4);
      const by = plot.cy - Math.round((t * 10 + plot.cy) % 10);
      px(ctx, bx, by, '#ccfbf1', 2, 2);
    } else if (isCarn) {
      // 陆地肉食：原木烟熏晾肉架 + 轻晃肉条 + 微弱石炭盆
      for (let r = 0; r < 2; r++) {
        const ry = r === 0 ? plot.y + 10 : plot.y + plot.h - 18;
        px(ctx, plot.x + 5, ry - 1, '#261e15', 3, 12);
        px(ctx, plot.x + plot.w - 8, ry - 1, '#261e15', 3, 12);
        drawOutlinedRect(ctx, plot.x + 6, ry, plot.w - 12, 3, '#78350f', '#261e15');
        px(ctx, plot.x + 7, ry, '#b45309', plot.w - 14, 1);
        for (let c = 0; c < cols; c++) {
          const mx = plot.x + 10 + c * ((plot.w - 20) / Math.max(1, cols - 1));
          const sway = Math.round(Math.sin(t * 2.0 + c * 0.9 + r) * 0.6);
          const meatCol = isRipe ? '#c2410c' : (g > 0.4 ? '#b91c1c' : '#ef4444');
          const hiCol = isRipe ? '#fdba74' : '#fca5a5';
          drawOutlinedRect(ctx, mx - 2 + sway, ry + 3, 4, 7, meatCol, '#261e15');
          px(ctx, mx - 1 + sway, ry + 4, hiCol, 1, 4);
        }
      }
      drawPixelOval(ctx, plot.cx, plot.cy + 1, 5, 3, '#44403c', '#78716c', '#292524', '#1c1917');
      px(ctx, plot.cx - 2, plot.cy, '#f97316', 4, 2);
      px(ctx, plot.cx - 1, plot.cy, '#fde047', 2, 1);
      const sm = Math.round((t * 8 + plot.cx) % 12);
      px(ctx, plot.cx + Math.round(Math.sin(t * 2 + plot.cx) * 2), plot.cy - 3 - sm, 'rgba(226,232,240,0.62)', 2, 2);
    } else if (isFungi) {
      // 腐木菌床：苔藓腐木畦 + 圆润多帽斑点琥珀蘑菇群
      for (let r = 0; r < 2; r++) {
        const ly = plot.y + 14 + r * Math.floor(plot.h - 28);
        drawOutlinedRect(ctx, plot.x + 5, ly, plot.w - 10, 7, '#451a03', '#1c1917');
        px(ctx, plot.x + 6, ly + 1, '#5c2d0c', plot.w - 12, 2);
        // 畦面翠苔
        for (let m = 0; m < 4; m++) {
          px(ctx, plot.x + 8 + m * Math.floor((plot.w - 18) / 3), ly + 1, '#4d7c0f', 5, 2);
          px(ctx, plot.x + 9 + m * Math.floor((plot.w - 18) / 3), ly + 1, '#84cc16', 2, 1);
        }
        for (let c = 0; c < cols; c++) {
          const mx = Math.round(plot.x + 10 + c * ((plot.w - 20) / Math.max(1, cols - 1)));
          const bob = (c % 2 === 0) ? 0 : 1;
          const h = g < 0.35 ? 3 : (g < 0.8 ? 5 : 7);
          const capW = g < 0.35 ? 4 : (isRipe ? 7 : 5);
          // 主蘑菇茎与圆帽
          px(ctx, mx - 1, ly - h + 2 + bob, '#291509', 4, h);
          px(ctx, mx, ly - h + 2 + bob, '#fef3c7', 2, h - 1);
          drawOutlinedRect(ctx, mx - Math.floor(capW / 2), ly - h - 1 + bob, capW, 3, isRipe ? '#f59e0b' : '#d97706', '#291509');
          px(ctx, mx - Math.floor(capW / 2) + 1, ly - h - 1 + bob, '#fbbf24', Math.max(2, capW - 2), 1);
          if (isRipe) {
            px(ctx, mx - 1, ly - h + bob, '#fef9c3', 1, 1);
            px(ctx, mx + 1, ly - h - 1 + bob, '#fef9c3', 1, 1);
            // 伴生小菇
            px(ctx, mx + 3, ly - 2 + bob, '#fef3c7', 1, 3);
            px(ctx, mx + 2, ly - 3 + bob, '#d97706', 3, 2);
          }
        }
      }
      if (isRipe) {
        drawBayerPixelLight(ctx, plot.cx, plot.cy, 15, 'rgba(253, 224, 71, 0.38)', 0.34);
      }
    } else if (isOcean) {
      // 潮汐藻贝池：起伏海底礁畦 + 多层摇曳海藻长叶（带垂直相位滞后）+ 闪亮珍珠双壳贝
      const rowCount = 3;
      for (let r = 0; r < rowCount; r++) {
        const ry = Math.round(plot.y + 13 + r * ((plot.h - 22) / (rowCount - 1)));
        // 礁石畦线
        px(ctx, plot.x + 4, ry + 2, 'rgba(10, 34, 42, 0.55)', plot.w - 8, 2);
        for (let c = 0; c < cols; c++) {
          const cx = Math.round(plot.x + 8 + c * ((plot.w - 16) / Math.max(1, cols - 1)));
          const h = g < 0.35 ? 5 : (g < 0.85 ? 9 : 12);
          // 根座
          px(ctx, cx - 1, ry + 1, '#064e3b', 4, 2);
          // 分段柔顺摆动的海藻叶片
          for (let seg = 0; seg < h; seg += 2) {
            const u = seg / Math.max(1, h);
            const sw = Math.round(Math.sin(t * 2.7 + c * 0.9 + r * 1.4 - u * 2.4) * (2.2 * u));
            const sy = ry - seg;
            px(ctx, cx + sw - 1, sy - 1, '#042f2e', 4, 2);
            const col = u > 0.65
              ? (isRipe ? '#5eead4' : '#2dd4bf')
              : (u > 0.3 ? '#0d9488' : '#0f766e');
            px(ctx, cx + sw, sy - 1, col, 2, 2);
            if (isRipe && seg === h - 2) {
              px(ctx, cx + sw, sy - 1, '#a3e635', 1, 1);
            }
          }
          // 礁床间嵌着闪耀珍珠的巨型双壳贝
          if ((c + r) % 2 === 0) {
            const bx = cx + 3;
            drawOutlinedRect(ctx, bx - 2, ry, 5, 3, isRipe ? '#e2e8f0' : '#94a3b8', '#0a161d');
            px(ctx, bx - 1, ry, '#f8fafc', 3, 1);
            if (isRipe) {
              px(ctx, bx, ry + 1, Math.sin(t * 5 + c + r) > 0 ? '#ffffff' : '#fef9c3', 2, 1);
            }
          }
        }
      }
      // 藻田上飘起细微氧泡
      const bubY = plot.y + plot.h - 8 - Math.round((t * 11 + plot.cx) % (plot.h - 14));
      px(ctx, plot.cx + Math.round(Math.sin(t * 2.3 + plot.cy) * 8), bubY, '#ccfbf1', 1, 1);
    } else {
      // 陆地有机谷田：细腻深色翻耕垄沟 + 跨田波浪微风摇曳（幼苗 -> 翠绿麦丛 -> 沉甸甸金黄麦穗）
      const stepY = (plot.h - 12) / rows;
      for (let r = 0; r < rows; r++) {
        const ry = Math.round(plot.y + 9 + r * stepY);
        // 深色松土垄沟 + 浅棕土棱
        px(ctx, plot.x + 3, ry + 2, 'rgba(38, 22, 11, 0.55)', plot.w - 6, 2);
        px(ctx, plot.x + 4, ry + 1, 'rgba(92, 58, 30, 0.42)', plot.w - 8, 1);

        const stepX = (plot.w - 12) / Math.max(1, cols - 1);
        for (let c = 0; c < cols; c++) {
          const cx = Math.round(plot.x + 6 + c * stepX + ((r & 1) ? 1 : -1));
          const windPhase = Math.sin(t * 2.8 + cx * 0.08 + ry * 0.05);
          const sway = Math.round(windPhase * (isRipe ? 1.5 : 0.9));

          if (g < 0.35) {
            // 嫩绿分蘖幼苗（左右双叶）
            px(ctx, cx, ry, '#14532d', 2, 2);
            px(ctx, cx - 1, ry - 2, '#22c55e', 2, 2);
            px(ctx, cx + 1, ry - 1, '#86efac', 2, 1);
            px(ctx, cx - 2, ry - 1, '#4ade80', 1, 1);
          } else if (g < 0.85) {
            // 抽穗期茂密绿叶簇
            const baseCol = isWinter ? '#3f6212' : '#14532d';
            const midCol = isWinter ? '#65a30d' : '#16a34a';
            const tipCol = isWinter ? '#bef264' : '#86efac';
            px(ctx, cx - 1, ry - 3, baseCol, 4, 5);
            px(ctx, cx - 2, ry - 2, midCol, 2, 2);
            px(ctx, cx + 2, ry - 2, midCol, 2, 2);
            px(ctx, cx + sway, ry - 6, baseCol, 2, 5);
            px(ctx, cx + sway, ry - 6, midCol, 2, 4);
            px(ctx, cx + sway - 1, ry - 6, tipCol, 2, 2);
          } else {
            // 成熟金黄麦穗：1px 暗褐穗茎 + 饱满垂头金穗 + 阳光高光点
            px(ctx, cx, ry - 3, '#422006', 2, 5);
            px(ctx, cx - 1, ry - 2, '#713f12', 1, 3);
            px(ctx, cx + 2, ry - 2, '#854d0e', 1, 3);
            // 饱满金黄麦穗簇（微微顺风点头）
            const hx = cx + sway;
            px(ctx, hx - 1, ry - 8, '#422006', 5, 6);
            px(ctx, hx, ry - 7, '#d97706', 3, 4);
            px(ctx, hx, ry - 8, '#eab308', 3, 3);
            px(ctx, hx + (sway >= 0 ? 1 : 0), ry - 8, '#fef08a', 2, 2);
            // 旁侧伴穗
            px(ctx, hx - 2, ry - 5, '#ca8a04', 2, 3);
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
    const arcX = Math.round(dir * Math.cos(workPhase) * 2.5);
    const ix = Math.round(x + dir * 10 + arcX);
    const iy = Math.round(y - 2);
    const hitPeak = swing > 0.82;

    if (isOcean) {
      if (job === 'crafter') {
        const sy = Math.round(swing * 5.5);
        px(ctx, ix - 1, iy - 5 + sy, '#0a161d', 3, 8);
        px(ctx, ix, iy - 4 + sy, '#e2e8f0', 1, 6);
        drawOutlinedRect(ctx, ix + (dir > 0 ? 0 : -4), iy - 6 + sy, 5, 3, '#334155', '#0a161d');
        px(ctx, ix + (dir > 0 ? 1 : -3), iy - 5 + sy, '#5eead4', 3, 1);
        if (hitPeak) px(ctx, ix + dir * 4, iy - 5 + sy, '#fef9c3', 2, 1);
      } else if (job === 'lumberjack') {
        const sy = Math.round(swing * 6.5);
        px(ctx, ix - 1, iy - 6 + sy, '#0a161d', 3, 9);
        px(ctx, ix, iy - 5 + sy, '#cbd5e1', 1, 7);
        drawOutlinedRect(ctx, ix + (dir > 0 ? 1 : -5), iy - 7 + sy, 4, 5, '#0f766e', '#0a161d');
        px(ctx, ix + (dir > 0 ? 2 : -4), iy - 6 + sy, '#99f6e4', 2, 3);
        if (hitPeak) px(ctx, ix + dir * 5, iy - 4 + sy, '#ccfbf1', 2, 1);
      } else if (job === 'quarry') {
        const sy = Math.round(swing * 6.5);
        px(ctx, ix - 1, iy - 7 + sy, '#0a161d', 3, 10);
        px(ctx, ix, iy - 6 + sy, '#cbd5e1', 1, 8);
        drawOutlinedRect(ctx, ix - 3, iy - 8 + sy, 7, 2, '#475569', '#0a161d');
        px(ctx, ix - 2, iy - 8 + sy, '#94a3b8', 5, 1);
        if (hitPeak) px(ctx, ix + dir * 3, iy - 8 + sy, '#5eead4', 2, 1);
      } else if (job === 'farmer') {
        const sy = Math.round(swing * 3.5);
        drawOutlinedRect(ctx, ix - 2, iy - 2 + sy, 6, 5, '#365314', '#0a161d');
        px(ctx, ix - 1, iy - 1 + sy, '#84cc16', 4, 1);
        px(ctx, ix, iy + sy, '#fef9c3', 2, 2);
      } else if (job === 'guard' || job === 'hunter') {
        const thrust = Math.round(Math.max(0, swing) * 4.5);
        const sx = ix + dir * thrust;
        px(ctx, sx - 1, iy - 12, '#0a161d', 3, 17);
        px(ctx, sx, iy - 11, '#99f6e4', 1, 15);
        drawOutlinedRect(ctx, sx - 1, iy - 15, 3, 4, '#5eead4', '#0a161d');
        px(ctx, sx, iy - 14, '#ffffff', 1, 2);
      } else if (job === 'fisher') {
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
      const sy = Math.round(swing * 5.5);
      px(ctx, ix - 1, iy - 6 + sy, '#261e15', 3, 9);
      px(ctx, ix, iy - 5 + sy, '#92400e', 1, 7);
      drawOutlinedRect(ctx, ix + (dir > 0 ? 0 : -4), iy - 7 + sy, 5, 3, '#a8a29e', '#261e15');
      if (hitPeak) px(ctx, ix + dir * 4, iy - 6 + sy, '#fef08a', 2, 1);
    } else if (job === 'lumberjack') {
      const sy = Math.round(swing * 6.5);
      px(ctx, ix - 1, iy - 7 + sy, '#261e15', 3, 10);
      px(ctx, ix, iy - 6 + sy, '#78350f', 1, 8);
      drawOutlinedRect(ctx, ix + (dir > 0 ? 1 : -5), iy - 7 + sy, 4, 4, '#d6d3d1', '#261e15');
      if (hitPeak) px(ctx, ix + dir * 5, iy - 5 + sy, '#fef9c3', 2, 1);
    } else if (job === 'quarry') {
      const sy = Math.round(swing * 6.5);
      px(ctx, ix - 1, iy - 7 + sy, '#261e15', 3, 10);
      px(ctx, ix, iy - 6 + sy, '#78350f', 1, 8);
      drawOutlinedRect(ctx, ix - 3, iy - 8 + sy, 7, 2, '#94a3b8', '#261e15');
      if (hitPeak) px(ctx, ix + dir * 3, iy - 8 + sy, '#fef08a', 2, 1);
    } else if (job === 'farmer') {
      const sy = Math.round(swing * 4.5);
      px(ctx, ix - 1, iy - 5 + sy, '#261e15', 2, 10);
      px(ctx, ix, iy - 4 + sy, '#92400e', 1, 8);
      drawOutlinedRect(ctx, ix + (dir > 0 ? 0 : -4), iy + 3 + sy, 4, 2, '#a8a29e', '#261e15');
    } else if (job === 'guard' || job === 'hunter') {
      const thrust = Math.round(Math.max(0, swing) * 4.5);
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
    const isSub = size >= 22;
    const jumpDy = v.jumpTimer > 0 ? -Math.sin((v.jumpTimer / 0.45) * Math.PI) * (isSub ? 9 : 5) : 0;

    let drawX = v.x;
    let drawY = v.y + jumpDy;
    let shadowY = v.y + Math.round(size * 0.42);
    let sx = 1.0;
    let sy = 1.0;

    if (loco === 'fly') {
      const hover = (isSub ? 7.2 : 5.2) + Math.sin(t * 3.8 + v.seed) * 1.8 + Math.cos(t * 1.9 + v.seed) * 0.5;
      drawX += Math.cos(t * 2.2 + v.seed) * (isSub ? 0.9 : 0.5);
      drawY -= hover;
      shadowY = v.y + Math.round(size * 0.42) + 2;
      drawPixelOvalShadow(ctx, drawX, shadowY, Math.round(size * 0.28), isSub ? 3 : 2);
    } else if (loco === 'swim') {
      const glideY = Math.sin(t * 2.8 + v.seed) * 1.35 + Math.cos(t * 1.4 + v.seed * 0.7) * 0.45;
      drawX += Math.sin(t * 1.6 + v.seed) * (isSub ? 0.7 : 0.4);
      drawY += glideY;
      drawPixelOvalShadow(ctx, drawX, shadowY + 2, Math.round(size * 0.30), isSub ? 3 : 2);
    } else if (loco === 'sessile') {
      drawPixelOvalShadow(ctx, drawX, shadowY, Math.round(size * 0.34), isSub ? 3 : 2);
      if (opts.tendrilTarget) {
        drawSessileTendril(ctx, drawX, shadowY, opts.tendrilTarget[0], opts.tendrilTarget[1], t, v.seed, profile);
      }
    } else {
      // 柔和 2.5D 步行起伏 + 弹性挤压拉伸（脚底贴地不浮空）
      const stepWave = Math.pow(Math.abs(Math.sin(v.phase)), 0.78);
      if (isMoving) {
        drawY += -stepWave * (isSub ? 2.4 : 1.6);
        const stretch = (stepWave - 0.45) * 0.14;
        sx = 1 - stretch * 0.65;
        sy = 1 + stretch;
      } else {
        const breath = Math.sin(t * 2.6 + v.seed) * 0.04;
        sx = 1 - breath * 0.5;
        sy = 1 + breath;
      }
      if (v.jumpTimer > 0) {
        sx = 0.92;
        sy = 1.10;
      }
      drawPixelOvalShadow(ctx, drawX, shadowY, Math.round(size * 0.30 * sx), isSub ? 3 : 2);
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
        drawCrispSpriteSquashPx(ctx, spImg, drawX, drawY + Math.round(size * 0.5), size, size, sx, sy, v.flipX);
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

    const warmGlow = typeof opts.warmGlow === 'number' ? opts.warmGlow : 0;
    if (isSub && opts.showTool) {
      drawVillagerTool(ctx, drawX, drawY, opts.toolKind || v.job, v.workPhase, v.flipX, isOcean);
    } else if (isOcean && warmGlow > 0.4) {
      // 深海寒流/浊流期携带发光珍珠微光球（绝非火把！）
      const ox = Math.round(drawX + (v.flipX ? -Math.round(size * 0.38) : Math.round(size * 0.38)));
      const oy = Math.round(drawY - 2);
      px(ctx, ox - 1, oy - 1, '#0a161d', 4, 4);
      px(ctx, ox, oy, '#99f6e4', 2, 2);
      px(ctx, ox, oy, '#ffffff', 1, 1);
      drawBayerPixelLight(ctx, ox, oy, isSub ? 9 : 6, 'rgba(94, 234, 212, 0.45)', 0.25 + warmGlow * 0.20);
    }

    // 偶尔浮现的微型像素表情气泡（子场景对话/灵感 + 总览偶发小喜悦火花）
    const moraleVal = (lastView && lastView.morale) || 100;
    const ovEmote = !isSub && (((t * 0.22 + v.seed * 1.7) % 7.5) < 0.85) && (v.id % 3 === 0);
    if ((isSub && v.chatTimer > 0) || ovEmote) {
      const bx = Math.round(drawX + (isSub ? 7 : 5));
      const by = Math.round(drawY - size * 0.55 - (isSub ? 6 : 4) + Math.sin(t * 5 + v.seed) * 0.8);
      if (v.job === 'scholar') {
        px(ctx, bx, by - 2, '#261e15', 3, 7);
        px(ctx, bx - 2, by, '#261e15', 7, 3);
        px(ctx, bx + 1, by - 1, isOcean ? '#5eead4' : '#fef08a', 1, 5);
        px(ctx, bx - 1, by + 1, isOcean ? '#5eead4' : '#fef08a', 5, 1);
      } else if (moraleVal >= 108 && (v.id % 2 === 0)) {
        // 士气高涨时的微型欢欣菱形/音符泡泡
        drawOutlinedRect(ctx, bx - 3, by - 3, 7, 6, isOcean ? '#f0fdfa' : '#fffbeb', isOcean ? '#0a161d' : '#261e15');
        px(ctx, bx - 1, by - 1, isOcean ? '#0d9488' : '#e11d48', 3, 2);
        px(ctx, bx, by + 1, isOcean ? '#0d9488' : '#e11d48', 1, 1);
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

    const winterW = getSeasonWeights(viewData).winter;
    const warmSeatCount = (winterW > 0.60 && state && state.techs && state.techs.fire) ? Math.min(2, Math.floor(pop * 0.25)) : 0;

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

      // 寒冬时仅少数闲众围炉/围热泉取暖，其余族人始终保持鲜活劳作！
      if (warmSeatCount > 0 && i < warmSeatCount) {
        const ang = (i / Math.max(1, warmSeatCount)) * Math.PI * 2 + 0.6;
        const tx = layout.firePit[0] + Math.cos(ang) * 20;
        const ty = layout.firePit[1] + 8 + Math.sin(ang) * 11;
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
      const hasWorkshop = !!techs.workshop_tech || (b.workshop || 0) > 0 || (b.weaver || 0) > 0;
      const hasSundial = !!techs.sundial || (b.elder_circle || 0) > 0 || (b.totem || 0) > 0;
      const idleN = Math.min(4, Math.max(pop > 0 ? 1 : 0, j.idle || 0));
      for (let i = 0; i < idleN; i++) list.push({ job: 'idle', role: 'warm' });
      const craftN = hasWorkshop ? Math.min(3, (j.crafter || 0) || (((b.workshop || 0) > 0 || (b.weaver || 0) > 0) && pop > 0 ? 1 : 0)) : 0;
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
      if (spec.role === 'anvil') { x = L.anvilPos[0] + 24 + (idx % 2) * 10; y = L.anvilPos[1] + 2 + (idx % 2) * 8; }
      else if (spec.role === 'sundial') { x = L.sundialPos[0] - 18 + (idx % 2) * 30; y = L.sundialPos[1] + 22 + (idx % 2) * 8; }
      else if (spec.role === 'patrol') { x = L.guardPatrol[idx % L.guardPatrol.length][0]; y = L.guardPatrol[idx % L.guardPatrol.length][1]; }
      else {
        const ang = idx * 1.55 + 0.5;
        x = L.firePit[0] + Math.cos(ang) * 32;
        y = L.firePit[1] + 8 + Math.sin(ang) * 18;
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
            const pxX = L.sundialPos[0] + Math.cos(t * 0.65 + v.seed) * 22;
            const pyY = L.sundialPos[1] + 24 + Math.sin(t * 0.65 + v.seed) * 7;
            const k = 1 - Math.exp(-dt * 4.2);
            v.flipX = pxX < v.x;
            v.x += (pxX - v.x) * k;
            v.y += (pyY - v.y) * k;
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
            const isWin = getSeasonWeights(viewData).winter > 0.5;
            v.taskText = isWin
              ? (isOcean ? '围聚热泉取暖' : '围炉烤火御寒')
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
            const pxX = 248 + Math.sin(t * 0.6 + v.seed) * 40;
            const pyY = 166 + Math.cos(t * 0.5 + v.seed) * 10;
            const k = 1 - Math.exp(-dt * 4.2);
            v.flipX = pxX < v.x;
            v.x += (pxX - v.x) * k;
            v.y += (pyY - v.y) * k;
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
    sceneSim.wonderPulse = Math.max(0, sceneSim.wonderPulse - dt);
    sceneSim.marketFlash = Math.max(0, sceneSim.marketFlash - dt);
    sceneSim.pastureFlash = Math.max(0, sceneSim.pastureFlash - dt);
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
  // 8. 总览视图渲染（Overview — 全手绘精灵建筑 + 四阶奇观 + 有机农田 + 深度 Y 排序）
  // =========================================================================
  function renderOverview(ctx, dt, t, state, viewData, isDedicatedMap) {
    const profile = viewData.profile || {};
    const layout = getOverviewLayout(profile);
    const b = (state && state.buildings) || {};
    const techs = (state && state.techs) || {};
    const isOcean = !!profile.isAquatic;
    const warmGlow = getWarmGlow(viewData);
    const sw = getSeasonWeights(viewData);
    const ws = Math.max((state && state.wonderStage) || 0, (viewData && viewData.wonderStage) || 0);
    const Z = layout.zones;
    const raid = viewData && viewData.raid;
    const hasRaid = !!(raid && raid.phase !== 'none');

    // 1. 地表层：有机像素农田（严守 Day-1 零农田，仅开辟且 activePlots > 0 显示）+ 矿崖铜脉微光 + 固着根须 + 河湾游鱼
    const farmOpen = isZoneOpen('farm', state);
    const activeFarmPlots = farmOpen ? getFarmActivePlots(state) : 0;
    if (activeFarmPlots > 0) {
      drawOverviewFarmFields(ctx, Z.farm.soilBounds, activeFarmPlots, t, viewData);
    }

    if (isZoneOpen('quarry', state) && (techs.prospecting || (b.copper_mine || 0) > 0)) {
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

    // 河岸/海沟游弋小鱼群（spr_reef_fish，陆地河湾与深海洋流双栖纯净！）
    if (isOcean || isZoneOpen('river', state)) {
      const rz = Z.river;
      const fCount = isOcean ? 3 : 2;
      for (let fi = 0; fi < fCount; fi++) {
        const ang = t * (0.9 + fi * 0.28) + fi * 2.1;
        const fx = Math.round(rz.x - 10 + Math.cos(ang) * (18 + fi * 5));
        const fy = Math.round(rz.y + 16 + Math.sin(ang * 1.4) * 7);
        drawActorSprite(ctx, 'spr_reef_fish', fx, fy, 11, 8, {
          isOcean,
          flipX: -Math.sin(ang) < 0,
          swim: true,
          t: t + fi,
          freq: 6.0,
          amp: 0.65
        });
      }
    }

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

    // 2. 统一 Y 深度排序实体队列（全山谷建筑 + 奇观 + 篝火/热泉 + 族人小人）
    const drawables = [];
    let seq = 0;
    const pushEntity = (footY, fn) => drawables.push({ y: footY, order: seq++, draw: fn });

    // 2a. 农田粮仓 / 储物棚 / 冷流储鲜窖
    if (farmOpen && ((b.granary || 0) > 0 || (b.shed || 0) > 0)) {
      const [gx, gy] = Z.farm.granaryPos || [Z.farm.soilBounds[0] + 36, Z.farm.soilBounds[1] + 4];
      const hasGran = (b.granary || 0) > 0;
      pushEntity(gy, () => drawGranaryOrShedSprite(ctx, gx, gy, hasGran, profile, warmGlow, false, 0.48));
    }

    // 2b. 林地伐木原木堆 / 海底捆扎巨藻架（仅建 lumber_camp > 0 显示）
    if ((b.lumber_camp || 0) > 0) {
      const slots = Z.forest.timberSlots || [Z.forest.timberPos];
      const stacks = Math.min(3, b.lumber_camp, slots.length);
      const propKey = isOcean ? 'bld_prop_kelp_rack' : 'bld_prop_logs';
      for (let i = 0; i < stacks; i++) {
        const [lx, ly] = slots[i];
        pushEntity(ly, () => drawBuildingSprite(ctx, propKey, lx, ly, 0.46, { isOcean }));
      }
    }

    // 2c. 采石场石料堆 & 露天铜矿井口
    if (isZoneOpen('quarry', state)) {
      if ((b.quarry_pit || 0) > 0) {
        const sSlots = Z.quarry.stoneSlots || [[292, 82], [308, 86], [284, 72]];
        const stacks = Math.min(3, b.quarry_pit, sSlots.length);
        for (let i = 0; i < stacks; i++) {
          const [sx, sy] = sSlots[i];
          pushEntity(sy, () => drawBuildingSprite(ctx, 'bld_prop_stones', sx, sy, 0.45, { isOcean }));
        }
      }
      if ((b.copper_mine || 0) > 0) {
        const [mx, my] = Z.quarry.minePos;
        pushEntity(my, () => drawMinePortalSprite(ctx, mx, my, t, isOcean, warmGlow, 0.50));
      }
    }

    // 2d. 河岸 / 海沟哨塔、渔猎营、驯化畜栏/鱼礁栏
    if (isZoneOpen('river', state)) {
      if ((b.palisade || 0) > 0) {
        const [tx, ty] = Z.river.towerPos;
        pushEntity(ty, () => drawWatchtowerSprite(ctx, tx, ty, t, isOcean, warmGlow, hasRaid && raid.zone === 'river', 0.48));
      }
      if ((b.hunting_camp || 0) > 0) {
        const [cx, cy] = Z.river.campPos;
        const campKey = isOcean ? 'bld_ocean_hut' : 'bld_shed';
        pushEntity(cy, () => drawBuildingSprite(ctx, campKey, cx, cy, isOcean ? 0.44 : 0.42, { isOcean }));
      }
      if ((b.pasture || 0) > 0) {
        const [pxX, pyY] = Z.river.pasturePos || [356, 152];
        pushEntity(pyY, () => drawPastureSprite(ctx, pxX, pyY, t, isOcean, warmGlow, 0.48));
      }
    }

    // 2e. 核心聚落：四阶奇观 + 多阶居所(长屋+草棚) + 储物棚 + 日晷/图腾/潮汐石碑 + 工坊 + 陶窑/熔铸室 + 易物市集 + 中央篝火/热泉
    const hZ = Z.hearth;
    if (techs.megalith_plan || ws >= 1) {
      const [wx, wy] = hZ.wonderPos || [208, 82];
      pushEntity(wy, () => drawWonderMonument(ctx, wx, wy, ws, t, isOcean, warmGlow, true, false));
    }

    const slots = hZ.hutSlots;
    const longN = Math.min(slots.length, b.longhouse || 0);
    const hutN = Math.min(slots.length - longN, b.housing || 0);
    if (longN > 0 || hutN > 0) {
      for (let i = 0; i < longN; i++) {
        const [hx, hy] = slots[i];
        pushEntity(hy, () => drawShelterSprite(ctx, hx, hy, profile, viewData.species, true, warmGlow, 0.46, t));
      }
      for (let i = 0; i < hutN; i++) {
        const [hx, hy] = slots[longN + i];
        pushEntity(hy, () => drawShelterSprite(ctx, hx, hy, profile, viewData.species, false, warmGlow, 0.48, t));
      }
    }

    if ((b.shed || 0) > 0) {
      const [sx, sy] = hZ.shedPos || [148, 114];
      pushEntity(sy, () => drawGranaryOrShedSprite(ctx, sx, sy, false, profile, warmGlow, false, 0.44));
    }

    if (isOcean) {
      if (techs.sundial || (b.elder_circle || 0) > 0 || (b.totem || 0) > 0) {
        const [sx, sy] = hZ.stelePos || hZ.totemPos;
        pushEntity(sy, () => drawSundialAndTotemSprites(ctx, sx, sy, t, state, viewData, 0.48, true));
      }
    } else {
      if (techs.sundial || (b.elder_circle || 0) > 0) {
        const [sx, sy] = hZ.sundialPos;
        pushEntity(sy, () => drawBuildingSprite(ctx, 'bld_sundial', sx, sy, 0.48, { isOcean: false }));
      }
      if ((b.totem || 0) > 0) {
        const [tx, ty] = hZ.totemPos;
        pushEntity(ty, () => {
          const tb = drawBuildingSprite(ctx, 'bld_totem', tx, ty, 0.46, { isOcean: false });
          if (tb && state && state.festivalTimer > 0) {
            drawBayerPixelLight(ctx, tb.footX, tb.y + Math.round(tb.h * 0.36), 14, 'rgba(253, 224, 71, 0.68)', 0.56);
          }
        });
      }
    }

    if ((b.workshop || 0) > 0 || (b.weaver || 0) > 0) {
      const [wx, wy] = hZ.workshopPos;
      pushEntity(wy, () => drawWorkshopSprite(ctx, wx, wy, b, techs, t, isOcean, warmGlow, isDedicatedMap, 0.46));
    }
    if ((b.kiln || 0) > 0) {
      const [kx, ky] = hZ.kilnPos;
      pushEntity(ky, () => drawKilnSprite(ctx, kx, ky, t, isOcean, 0.48));
    }
    if ((b.market || 0) > 0) {
      const [mx, my] = hZ.marketPos || [164, 148];
      pushEntity(my, () => drawMarketSprite(ctx, mx, my, t, isOcean, warmGlow, 0.45));
    }

    // 仅在研究「生火取暖 / 引热泉取暖」后才点燃中央篝火或热泉烟囱（开局零火焰、零气泡柱！）
    if (techs.fire) {
      pushEntity(layout.firePit[1], () => {
        drawHearthFire(ctx, layout.firePit[0], layout.firePit[1], t, true, isOcean, warmGlow, (state && state.fireStokeTimer > 0), false, isDedicatedMap);
      });
    }

    // 2f. 总览种族小人（23物种真实精灵 ~15px，与建筑同池按 footY 排序）
    for (let i = 0; i < overviewVillagers.length; i++) {
      const v = overviewVillagers[i];
      const warmingHere = sw.winter > 0.60 && techs.fire && !v.carry && Math.hypot(v.x - layout.firePit[0], v.y - (layout.firePit[1] + 8)) < 25;
      pushEntity(v.y + 6, () => {
        drawSpeciesVillager(ctx, v, 15, t, viewData.species, profile, {
          isMoving: !warmingHere,
          warmGlow
        });
      });
    }

    drawables.sort((a, c) => (a.y - c.y) || (a.order - c.order));
    for (let i = 0; i < drawables.length; i++) drawables[i].draw();

    // 3. 袭扰敌群（统一升级为 spr_raider_land / spr_raider_ocean 精细像素精灵 + OCEAN_SAFE_SPRITES 严格守卫）
    if (hasRaid) {
      const rz = Z[raid.zone] || Z.hearth;
      const rx = rz.x, ry = rz.y - 18;
      const bounce = Math.sin(t * 7) * 2;
      const raiderKey = isOcean ? 'spr_raider_ocean' : 'spr_raider_land';
      drawBayerPixelLight(ctx, rx, ry, 22, 'rgba(244, 63, 94, 0.55)', 0.52);
      const drawn = drawActorSprite(ctx, raiderKey, rx, ry + bounce, 22, 24, {
        isOcean,
        flipX: Math.sin(t * 3) < 0,
        shadow: true,
        swim: isOcean,
        t
      });
      if (!drawn) drawOutlinedRect(ctx, rx - 7, ry - 7 + bounce, 14, 14, '#be123c', '#261e15');
    }

    // 4. 已开辟区域标牌 + 实时机会/警报徽标（未开辟区域绝对零标牌、零脉冲、零提醒！）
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
  // 9. 五大子场景精细渲染（全手绘精灵 + Y 深度排序 + 严格按科技/建筑渐进显现）
  // =========================================================================
  function pushSubVillagersToQueue(drawables, seqRef, ctx, zoneId, villagers, t, viewData, tendrilFn) {
    const profile = viewData.profile || {};
    const species = viewData.species;
    const warmGlow = getWarmGlow(viewData);
    for (let i = 0; i < villagers.length; i++) {
      const v = villagers[i];
      const idx = i;
      const isHov = hoveredTarget && hoveredTarget.kind === 'villager' && hoveredTarget.villagerId === v.id;
      const toolKind = (zoneId === 'river' && v.role === 'fish') ? 'fisher' : v.job;
      const showTool = v.job !== 'idle' && v.job !== 'scholar' && v.role !== 'haul';
      const tendrilTarget = tendrilFn ? tendrilFn(v, idx) : null;
      drawables.push({
        y: v.y + 10,
        order: seqRef.n++,
        draw: () => {
          drawSpeciesVillager(ctx, v, 24, t, species, profile, {
            isMoving: v.role === 'haul' || v.role === 'patrol' || v.role === 'stalk' || v.role === 'sundial',
            showTool,
            toolKind,
            tendrilTarget,
            isHovered: isHov,
            warmGlow
          });
        }
      });
    }
  }

  function renderSubScene(ctx, zoneId, dt, t, state, viewData, isDedicatedMap) {
    const profile = viewData.profile || {};
    const b = (state && state.buildings) || {};
    const techs = (state && state.techs) || {};
    const isOcean = !!profile.isAquatic;
    const warmGlow = getWarmGlow(viewData);
    const ws = Math.max((state && state.wonderStage) || 0, (viewData && viewData.wonderStage) || 0);
    const raid = viewData && viewData.raid;
    const hasRaidHere = !!(raid && raid.phase !== 'none' && raid.zone === zoneId);

    updateSubVillagers(zoneId, dt, t, state, viewData);
    const villagers = subVillagers[zoneId] || [];

    if (zoneId === 'hearth') {
      const L = STONE_LAYOUTS.map_stone_hearth;
      const hasFire = !!techs.fire;
      const hasWonder = !!techs.megalith_plan || ws >= 1;
      const hasWorkshop = !!techs.workshop_tech || (b.workshop || 0) > 0 || (b.weaver || 0) > 0;
      const hasSundial = !!techs.sundial || (b.elder_circle || 0) > 0 || (b.totem || 0) > 0;
      const hasMarket = (b.market || 0) > 0;

      const hovWonder = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'inspect_wonder';
      const hovAnv = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'craft_bench';
      const hovMarket = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'visit_market';
      const hovSun = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'elder_stone';

      const drawables = [];
      const seqRef = { n: 0 };
      const pushE = (footY, fn) => drawables.push({ y: footY, order: seqRef.n++, draw: fn });

      // 1. 四阶奇观大工程（北部广场核心地标 [208, 66]）
      if (hasWonder) {
        const [wx, wy] = L.wonderPos || [208, 66];
        pushE(wy, () => drawWonderMonument(ctx, wx, wy, ws, t, isOcean, warmGlow, false, hovWonder));
      }

      // 2. 储物棚 / 礁岩储鲜窖（西北侧空地 [66, 70]）
      if ((b.shed || 0) > 0) {
        const [sx, sy] = L.shedPos;
        pushE(sy, () => drawGranaryOrShedSprite(ctx, sx, sy, false, profile, warmGlow, false, 0.88));
      }

      // 3. 圣石日晷与氏族图腾 / 潮汐石碑（右上祭台 [336, 62]）
      if (hasSundial) {
        pushE(L.monumentBase[1], () => {
          drawSundialAndTotemSprites(ctx, L.monumentBase[0], L.monumentBase[1], t, state, viewData, 0.90, false, hovSun);
        });
      }

      // 4. 多阶居所：长屋（宽敞外环前 4 槽）+ 物种专属草棚/珊瑚礁穴/蘑菇屋/树冠屋/高脚巢
      const slots = L.hutSlots;
      const longN = Math.min(slots.length, b.longhouse || 0);
      const hutN = Math.min(slots.length - longN, b.housing || 0);
      if (longN > 0 || hutN > 0) {
        for (let i = 0; i < longN; i++) {
          const [hx, hy] = slots[i];
          pushE(hy, () => drawShelterSprite(ctx, hx, hy, profile, viewData.species, true, warmGlow, 0.92, t));
        }
        for (let i = 0; i < hutN; i++) {
          const [hx, hy] = slots[longN + i];
          pushE(hy, () => drawShelterSprite(ctx, hx, hy, profile, viewData.species, false, warmGlow, 0.90, t));
        }
      }

      // 5. 中央大篝火 / 海底热泉烟囱（研究生火前零火焰零烟囱！）
      if (hasFire) {
        pushE(L.firePit[1], () => {
          drawHearthFire(ctx, L.firePit[0], L.firePit[1], t, true, isOcean, warmGlow, state.fireStokeTimer > 0, true, isDedicatedMap);
        });
      } else if (sceneSim.hearthPioneerFlash > 0) {
        drawBayerPixelLight(ctx, L.firePit[0], L.firePit[1], 22, isOcean ? 'rgba(94, 234, 212, 0.58)' : 'rgba(254, 240, 138, 0.58)', 0.52);
      }

      // 6. 石器工坊 & 织布坊彩旗 / 珊瑚礁石工坊 & 海藻索架
      if (hasWorkshop) {
        pushE(L.craftPos[1], () => {
          drawWorkshopSprite(ctx, L.craftPos[0], L.craftPos[1], b, techs, t, isOcean, warmGlow, isDedicatedMap, 0.94, hovAnv);
        });
      }

      // 7. 易物市集 / 珊瑚珍珠易货台（建成 market > 0 后显现，含往来商队）
      if (hasMarket) {
        const [mx, my] = L.marketPos || [146, 188];
        pushE(my, () => drawMarketSprite(ctx, mx, my, t, isOcean, warmGlow, 0.92, hovMarket));
      }

      // 8. 高温陶窑 / 玄武岩热泉熔铸室（建成 kiln > 0 后显现）
      if ((b.kiln || 0) > 0) {
        pushE(L.kilnPos[1], () => drawKilnSprite(ctx, L.kilnPos[0], L.kilnPos[1], t, isOcean, 0.94));
      }

      // 9. 族人与所有建筑按 footY 统一排序绘制
      pushSubVillagersToQueue(drawables, seqRef, ctx, 'hearth', villagers, t, viewData, (v) => {
        if (v.role === 'anvil') return L.anvilPos;
        if (v.role === 'sundial') return L.sundialPos;
        return L.firePit;
      });

      drawables.sort((a, c) => (a.y - c.y) || (a.order - c.order));
      for (let i = 0; i < drawables.length; i++) drawables[i].draw();

      drawSubSceneRaiders(ctx, 'hearth', t, viewData, 336, 172);

      // 顶层交互热点标牌
      if (hasWonder) {
        const wName = (profile && profile.wonderName) || (isOcean ? '潮汐玄武巨碑' : '巨石星阵');
        const wLbl = `${wName} ${ws}/4`;
        if (viewData.badgesVisible !== false || hovWonder) {
          drawPixelPill(ctx, (L.wonderPos || [208, 66])[0], (L.wonderPos || [208, 66])[1] + 9, wLbl, {
            bg: hovWonder ? '#fef3c7' : (ws >= 4 ? '#fefce8' : '#fffdf5'),
            border: hovWonder ? '#b45309' : (ws >= 4 ? '#ca8a04' : (isOcean ? '#0f766e' : '#92400e')),
            fg: hovWonder ? '#78350f' : (ws >= 4 ? '#854d0e' : '#261e15')
          });
        }
      }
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
        drawHotspotCue(ctx, hAnv.x, hAnv.y, 20, isOcean ? hAnv.oceanLabel : hAnv.label, hovAnv, viewData.badgesVisible !== false);
      }
      if (hasMarket) {
        const [mx, my] = L.marketPos || [146, 188];
        drawHotspotCue(ctx, mx, my - 6, 20, isOcean ? '珊瑚易货' : '易物市集', hovMarket, viewData.badgesVisible !== false);
      }
      if (hasSundial) {
        const hSun = L.hotspots[2];
        drawHotspotCue(ctx, hSun.x, hSun.y, 24, isOcean ? hSun.oceanLabel : hSun.label, hovSun, viewData.badgesVisible !== false);
      }

    } else if (zoneId === 'farm') {
      const L = STONE_LAYOUTS.map_stone_farm;
      const activePlots = getFarmActivePlots(state);
      const hasGranary = (b.granary || 0) > 0;
      const hasShed = (b.shed || 0) > 0;
      const hasStorage = hasGranary || hasShed;
      const hasIrrigation = !!techs.irrigation_tech || (b.irrigation || 0) > 0;

      if (isOcean && !isDedicatedMap) {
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

      // Y 排序绘制：粮仓/储物棚/冷流储鲜窖 + 田间害虫(spr_pest_locust / spr_pest_urchin) + 农夫小人
      const drawables = [];
      const seqRef = { n: 0 };
      if (hasStorage) {
        const padFootY = L.storagePad.y + 12;
        const granScale = (b.granary || 0) >= 2 ? 1.04 : 0.98;
        drawables.push({
          y: padFootY,
          order: seqRef.n++,
          draw: () => drawGranaryOrShedSprite(ctx, L.storagePad.x, padFootY, hasGranary, profile, warmGlow, sceneSim.granaryFlash > 0, granScale)
        });
      }

      if (sceneSim.farmPest.active && sceneSim.farmPest.plotIdx < activePlots) {
        const plot = L.cropPlots[sceneSim.farmPest.plotIdx % L.cropPlots.length];
        const pxX = plot.cx + Math.round(Math.sin(t * 4) * 3);
        const pyY = plot.cy + 2;
        drawables.push({
          y: pyY + 9,
          order: seqRef.n++,
          draw: () => {
            const pestKey = isOcean ? 'spr_pest_urchin' : 'spr_pest_locust';
            drawBayerPixelLight(ctx, pxX, pyY, 16, 'rgba(244, 63, 94, 0.55)', 0.5);
            const drawn = drawActorSprite(ctx, pestKey, pxX, pyY + Math.sin(t * 8) * 1.5, isOcean ? 20 : 22, isOcean ? 20 : 18, {
              isOcean,
              flipX: Math.sin(t * 2) < 0,
              shadow: true
            });
            if (!drawn) {
              drawPixelOval(ctx, pxX, pyY, 6, 5, isOcean ? '#581c87' : '#65a30d', isOcean ? '#c084fc' : '#bef264', isOcean ? '#3b0764' : '#365314', '#142614');
            }
          }
        });
      }

      if (activePlots > 0) {
        pushSubVillagersToQueue(drawables, seqRef, ctx, 'farm', villagers, t, viewData, (v, idx) => {
          const p = L.cropPlots[idx % activePlots];
          return [p.cx, p.cy];
        });
      }

      drawables.sort((a, c) => (a.y - c.y) || (a.order - c.order));
      for (let i = 0; i < drawables.length; i++) drawables[i].draw();

      if (sceneSim.farmPest.active && sceneSim.farmPest.plotIdx < activePlots) {
        const plot = L.cropPlots[sceneSim.farmPest.plotIdx % L.cropPlots.length];
        const pxX = plot.cx + Math.round(Math.sin(t * 4) * 3);
        drawPixelPill(ctx, pxX, plot.cy - 14, isOcean ? '🟣 清理海胆' : '🐛 点击除害', { bg: '#fff1f2', border: '#be123c', fg: '#9f1239' });
      }

      drawSubSceneRaiders(ctx, 'farm', t, viewData, 208, 194);

      if (hasStorage) {
        const hovGran = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'check_granary';
        drawHotspotCue(ctx, L.storagePad.x, L.storagePad.y, 24, isOcean ? '冷窖保鲜' : '通风护粮', hovGran, viewData.badgesVisible !== false);
      }
      if (hasIrrigation) {
        const hovSluice = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'tend_canal';
        drawHotspotCue(ctx, L.sluiceGate.x, L.sluiceGate.y, 24, isOcean ? '导流引潮' : '开闸引水', hovSluice, viewData.badgesVisible !== false);
      }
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

      // 1. 三处天然林木 / 巨藻丛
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

      // 2. 倒木野果丛 / 珊瑚礁贝丛 [306, 172]（首日可采！）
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

      // 3. Y 排序：手绘原木堆 (bld_prop_logs) / 巨藻架 (bld_prop_kelp_rack) + 旱季火星 + 伐木小人
      const drawables = [];
      const seqRef = { n: 0 };
      const camps = Math.min(3, b.lumber_camp || 0, L.lumberSlots.length);
      const propKey = isOcean ? 'bld_prop_kelp_rack' : 'bld_prop_logs';
      for (let i = 0; i < camps; i++) {
        const [lx, ly] = L.lumberSlots[i];
        drawables.push({
          y: ly,
          order: seqRef.n++,
          draw: () => drawBuildingSprite(ctx, propKey, lx, ly, 0.92, { isOcean })
        });
      }

      if (sceneSim.forestFire.active && !isOcean && techs.fire) {
        const [wx, wy] = L.wildfireSpots[sceneSim.forestFire.spotIdx % L.wildfireSpots.length];
        drawables.push({
          y: wy,
          order: seqRef.n++,
          draw: () => drawHearthFire(ctx, wx, wy, t, true, false, false, true, false, true)
        });
      }

      pushSubVillagersToQueue(drawables, seqRef, ctx, 'forest', villagers, t, viewData, (v, idx) => {
        const tr = L.harvestTrees[idx % L.harvestTrees.length];
        return tr.trunkBase;
      });

      drawables.sort((a, c) => (a.y - c.y) || (a.order - c.order));
      for (let i = 0; i < drawables.length; i++) drawables[i].draw();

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

      // 3. Y 排序：露天铜矿井 / 海底矿洞拱门 + 手绘石料堆 (bld_prop_stones) + 落石险情 + 石工小人
      const drawables = [];
      const seqRef = { n: 0 };

      if ((b.copper_mine || 0) > 0) {
        const [mx, my] = L.mineShaft.portalBase;
        drawables.push({
          y: my,
          order: seqRef.n++,
          draw: () => drawMinePortalSprite(ctx, mx, my, t, isOcean, warmGlow, 1.04)
        });
      }

      const pits = Math.min(3, b.quarry_pit || 0, L.stoneSlots.length);
      for (let i = 0; i < pits; i++) {
        const [sx, sy] = L.stoneSlots[i];
        drawables.push({
          y: sy,
          order: seqRef.n++,
          draw: () => drawBuildingSprite(ctx, 'bld_prop_stones', sx, sy, 0.90, { isOcean })
        });
      }

      if (sceneSim.quarryRockfall.active) {
        const [rx, ry] = L.rockfallSpots[sceneSim.quarryRockfall.spotIdx % L.rockfallSpots.length];
        drawables.push({
          y: ry + 10,
          order: seqRef.n++,
          draw: () => {
            const jit = Math.round(Math.sin(t * 24) * 1.2);
            drawPixelOvalShadow(ctx, rx, ry + 10, 14, 4);
            drawPixelOval(ctx, rx + jit, ry, 11, 9, isOcean ? '#334155' : '#78716c', isOcean ? '#94a3b8' : '#d6d3d1', isOcean ? '#1e293b' : '#44403c', isOcean ? '#0a161d' : '#261e15');
            px(ctx, rx - 3 + jit, ry - 4, '#0a161d', 2, 5);
            px(ctx, rx - 1 + jit, ry, '#0a161d', 4, 2);
            px(ctx, rx + 9, ry + 7, isOcean ? '#64748b' : '#a8a29e', 3, 2);
          }
        });
      }

      pushSubVillagersToQueue(drawables, seqRef, ctx, 'quarry', villagers, t, viewData, (v) => {
        return v.role === 'copper' ? [L.copperVein.x, L.copperVein.y] : [L.flintVein.x, L.flintVein.y];
      });

      drawables.sort((a, c) => (a.y - c.y) || (a.order - c.order));
      for (let i = 0; i < drawables.length; i++) drawables[i].draw();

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
      const hasPasture = (b.pasture || 0) > 0;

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

      // 1. 浅滩洄水鱼湾 / 洋流鱼群 [126, 154] + 灵动游鱼精灵群（spr_reef_fish）
      const [fx, fy] = [L.fishEddy.x, L.fishEddy.y];
      const hovFish = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'hunt_fish';
      for (let i = 0; i < 6; i++) {
        const wx = fx - 26 + ((i * 11 + Math.floor(t * 16)) % 52);
        const wy = fy - 12 + (i % 3) * 10;
        px(ctx, wx, wy, isOcean ? 'rgba(153, 246, 228, 0.78)' : 'rgba(240, 249, 255, 0.85)', 8, 1);
      }
      const schoolCount = isOcean ? 4 : 3;
      for (let fi = 0; fi < schoolCount; fi++) {
        const ang = t * (1.25 + fi * 0.28) + fi * 1.95;
        const radX = 14 + (fi % 2) * 10;
        const radY = 7 + (fi % 3) * 3;
        const f1x = fx + Math.cos(ang) * radX;
        const f1y = fy + Math.sin(ang * 1.35) * radY;
        const fw = fi === 0 ? 17 : 13;
        const fh = fi === 0 ? 12 : 10;
        const drawnFish = drawActorSprite(ctx, 'spr_reef_fish', f1x, f1y, fw, fh, {
          isOcean,
          flipX: -Math.sin(ang) < 0,
          swim: true,
          t: t + fi * 0.9,
          freq: 6.4,
          amp: 0.9
        });
        if (!drawnFish) {
          drawPixelOval(ctx, f1x, f1y, 5, 2, '#38bdf8', '#bae6fd', '#0284c7', '#0c4a6e');
        }
      }
      if (sceneSim.riverFishJump.active) {
        const p = sceneSim.riverFishJump.t / 0.72;
        const jx = sceneSim.riverFishJump.x + p * 16;
        const jy = sceneSim.riverFishJump.y - Math.sin(p * Math.PI) * 20;
        const drawnJump = drawActorSprite(ctx, 'spr_reef_fish', jx, jy, 15, 11, {
          isOcean,
          flipX: false
        });
        if (!drawnJump) {
          drawPixelOval(ctx, jx, jy, 4, 2, '#e0f2fe', '#ffffff', '#7dd3fc', '#0c4a6e');
        }
      }

      // 2. 探路石标 / 海沟珊瑚探路标 [368, 194]（仅研究哨戒守卫或建成哨塔后显现微光！）
      const [sx, sy] = [L.signpostPos.x, L.signpostPos.y];
      const hovScout = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'scout_post';
      if (hasWatchArea) {
        const [msx, msy] = L.signpostPos.markerStones[0];
        if (isOcean) {
          // 精准叠合在海底手绘礁石标顶端的发光珍珠信标（绝不画粗糙锥体！）
          drawBayerPixelLight(ctx, msx, msy - 8, 14, 'rgba(94, 234, 212, 0.55)', 0.44);
          px(ctx, msx - 1, msy - 9, '#5eead4', 3, 2);
          px(ctx, msx, msy - 9, '#ffffff', 1, 1);
        } else if (!isDedicatedMap) {
          drawPixelOvalShadow(ctx, sx, sy + 9, 10, 3);
          drawOutlinedRect(ctx, sx - 2, sy - 10, 4, 19, '#78350f', '#261e15');
          drawOutlinedRect(ctx, sx - 10, sy - 8, 20, 5, '#d97706', '#261e15');
        } else {
          const wave = Math.round(Math.sin(t * 5) * 1.5);
          px(ctx, msx + 4, msy - 10 + wave, '#ef4444', 6, 2);
          px(ctx, msx + 4, msy - 8 + wave, '#fef08a', 5, 1);
        }
        if (state && state.scout && state.scout.active) {
          drawBayerPixelLight(ctx, sx, sy - 10, 20, 'rgba(45, 212, 191, 0.72)', 0.62);
        }
      }

      // 3. Y 排序：木栅/珊瑚哨塔 + 渔猎营 + 驯化畜栏/鱼礁栏 + 野生猎物(spr_deer_prey / spr_sea_prey) + 族人小人
      const drawables = [];
      const seqRef = { n: 0 };

      const [wx, wy] = L.watchtowerPos.towerBase;
      const hovWatch = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'patrol_watch';
      if (hasWatchArea && (b.palisade || 0) > 0) {
        drawables.push({
          y: wy,
          order: seqRef.n++,
          draw: () => drawWatchtowerSprite(ctx, wx, wy, t, isOcean, warmGlow, hasRaidHere, 1.0, hovWatch)
        });
      }

      if ((b.hunting_camp || 0) > 0) {
        const [hx, hy] = L.huntingCampPos;
        const campKey = isOcean ? 'bld_ocean_hut' : 'bld_shed';
        drawables.push({
          y: hy,
          order: seqRef.n++,
          draw: () => drawBuildingSprite(ctx, campKey, hx, hy, isOcean ? 0.94 : 0.88, { isOcean })
        });
      }

      const hovPasture = hoveredTarget && hoveredTarget.kind === 'action' && hoveredTarget.id === 'tend_pasture';
      if (hasPasture) {
        const [pxX, pyY] = L.pasturePos.foot;
        drawables.push({
          y: pyY,
          order: seqRef.n++,
          draw: () => drawPastureSprite(ctx, pxX, pyY, t, isOcean, warmGlow, 1.0, hovPasture)
        });
      }

      const prey = sceneSim.riverPrey;
      if (prey.active) {
        drawables.push({
          y: prey.y + 11,
          order: seqRef.n++,
          draw: () => {
            const preyKey = isOcean ? 'spr_sea_prey' : 'spr_deer_prey';
            const hop = isOcean ? Math.sin(t * 3.8) * 1.6 : Math.abs(Math.sin(t * 6)) * 2.0;
            drawBayerPixelLight(ctx, prey.x, prey.y, 16, isOcean ? 'rgba(94, 234, 212, 0.45)' : 'rgba(254, 240, 138, 0.45)', 0.38);
            const drawn = drawActorSprite(ctx, preyKey, prey.x, prey.y - hop, isOcean ? 26 : 24, isOcean ? 20 : 23, {
              isOcean,
              flipX: prey.flipX,
              shadow: true,
              swim: isOcean,
              t
            });
            if (!drawn) {
              drawPixelOval(ctx, prey.x, prey.y - hop, 8, 5, isOcean ? '#ea580c' : '#d4a373', '#fef3c7', '#9c6644', '#261e15');
            }
          }
        });
      }

      pushSubVillagersToQueue(drawables, seqRef, ctx, 'river', villagers, t, viewData, (v) => {
        return v.role === 'fish' ? [L.fishEddy.x, L.fishEddy.y] : [prey.x, prey.y];
      });

      drawables.sort((a, c) => (a.y - c.y) || (a.order - c.order));
      for (let i = 0; i < drawables.length; i++) drawables[i].draw();

      drawSubSceneRaiders(ctx, 'river', t, viewData, 286, 148);

      // 河岸 / 洋流海沟顶层标牌
      drawHotspotCue(ctx, fx, fy, 26, isOcean ? '洋流捕鱼' : '撒网捕鱼', hovFish, viewData.badgesVisible !== false);
      if (hasWatchArea) {
        drawHotspotCue(ctx, L.watchtowerPos.x, L.watchtowerPos.y + 6, 20, isOcean ? '登礁瞭哨' : '登塔巡哨', hovWatch, viewData.badgesVisible !== false);
        drawHotspotCue(ctx, sx, sy, 22,
          isOcean ? ((state && state.scout && state.scout.active) ? '催促海沟探路队' : '海沟探路标') : ((state && state.scout && state.scout.active) ? '催促探路队' : '探路石标'),
          hovScout, viewData.badgesVisible !== false);
      }
      if (hasPasture) {
        drawHotspotCue(ctx, L.pasturePos.x, L.pasturePos.y, 20, isOcean ? L.pasturePos.oceanLabel : L.pasturePos.label, hovPasture, viewData.badgesVisible !== false);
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
    const isOcean = !!(viewData && viewData.profile && viewData.profile.isAquatic);
    const raiderKey = isOcean ? 'spr_raider_ocean' : 'spr_raider_land';
    const offsets = [[0, 0], [22, -12], [18, 14]];
    drawBayerPixelLight(ctx, rx + 10, ry, 34, 'rgba(225, 29, 72, 0.55)', 0.55);
    for (let i = 0; i < offsets.length; i++) {
      const bx = rx + offsets[i][0] + Math.sin(t * 5 + i) * 3;
      const by = ry + offsets[i][1] + Math.abs(Math.sin(t * 7 + i)) * -2;
      const drawn = drawActorSprite(ctx, raiderKey, bx, by, isOcean ? 26 : 24, isOcean ? 24 : 26, {
        isOcean,
        flipX: true,
        shadow: true,
        swim: isOcean,
        t: t + i
      });
      if (!drawn) drawOutlinedRect(ctx, bx - 8, by - 8, 16, 16, '#be123c', '#261e15');
    }
    if (sceneSim.raidHitFlash > 0) drawBayerPixelLight(ctx, rx + 8, ry, 28, 'rgba(255,255,255,0.75)', 0.7);
    drawPixelPill(ctx, rx + 8, ry - 24, raid.phase === 'warn' ? `⚠ 逼近: ${raid.name}` : `⚔ 点击击退 ${raid.name}!`, {
      bg: '#fff1f2', border: '#be123c', fg: '#9f1239'
    });
  }

  function renderSubVillagerList(ctx, zoneId, villagers, t, viewData, tendrilFn) {
    const profile = viewData.profile || {};
    const species = viewData.species;
    const warmGlow = getWarmGlow(viewData);
    const sorted = villagers.slice().sort((a, b) => a.y - b.y);
    for (let i = 0; i < sorted.length; i++) {
      const v = sorted[i];
      const isHov = hoveredTarget && hoveredTarget.kind === 'villager' && hoveredTarget.villagerId === v.id;
      const toolKind = (zoneId === 'river' && v.role === 'fish') ? 'fisher' : v.job;
      const showTool = v.job !== 'idle' && v.job !== 'scholar' && v.role !== 'haul';
      const tendrilTarget = tendrilFn ? tendrilFn(v, i) : null;
      drawSpeciesVillager(ctx, v, 24, t, species, profile, {
        isMoving: v.role === 'haul' || v.role === 'patrol' || v.role === 'stalk' || v.role === 'sundial',
        showTool,
        toolKind,
        tendrilTarget,
        isHovered: isHov,
        warmGlow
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
  // 10. 连续四季光影、漂移云影/海底焦散光带、生态微粒与分区飘字
  // =========================================================================
  function renderAtmosphere(ctx, dt, t, viewData, zoneId) {
    const profile = (viewData && viewData.profile) || {};
    const isOcean = !!profile.isAquatic;
    const weather = (viewData && viewData.weather) || (DATA && DATA.WEATHERS.sunny) || { id: 'sunny' };
    const sw = getSeasonWeights(viewData);
    const warmGlow = getWarmGlow(viewData);
    const isStorm = weather.id === 'rain' || weather.id === 'storm';

    if (isOcean) {
      // 1. 海底起伏焦散光带（平滑扫过海底地形）
      ctx.save();
      const causticAlpha = (isStorm ? 0.05 : 0.09) + sw.summer * 0.045;
      ctx.fillStyle = `rgba(153, 246, 228, ${causticAlpha.toFixed(3)})`;
      for (let b = 0; b < 3; b++) {
        const bx = ((t * (10 + b * 3.5) + b * 145) % (WORLD_W + 90)) - 45;
        ctx.beginPath();
        ctx.moveTo(bx, 0);
        ctx.lineTo(bx + 26 + b * 6, 0);
        ctx.lineTo(bx - 22 + Math.sin(t * 0.8 + b) * 8, WORLD_H);
        ctx.lineTo(bx - 48 + Math.sin(t * 0.8 + b) * 8, WORLD_H);
        ctx.closePath();
        ctx.fill();
      }
      ctx.restore();

      // 2. 4×4 Bayer 透射水下日光柱 + 焦散闪点
      const beamStrength = Math.max(0.08, (0.14 + sw.summer * 0.16 + sw.spring * 0.08) * (isStorm ? 0.55 : 1.0));
      const beamColor = sw.autumn > 0.45
        ? 'rgba(217, 249, 157, 0.30)'
        : 'rgba(204, 251, 241, 0.36)';
      drawBayerSunbeams(ctx, t, beamStrength, beamColor);

      for (let k = 0; k < 20; k++) {
        const cx = ((k * 43 + Math.sin(t * 0.9 + k * 1.7) * 14) % (WORLD_W - 12) + WORLD_W) % (WORLD_W - 12) + 6;
        const cy = ((k * 29 + Math.cos(t * 0.7 + k * 2.3) * 8) % (WORLD_H - 18) + WORLD_H) % (WORLD_H - 18) + 10;
        const shimmer = Math.sin(t * 2.4 + k * 1.9);
        if (shimmer > 0.28) {
          px(ctx, cx, cy, shimmer > 0.72 ? 'rgba(204, 251, 241, 0.55)' : 'rgba(153, 246, 228, 0.36)', shimmer > 0.72 ? 3 : 2, 1);
        }
      }

      // 3. 连续四季海底色温（严禁漆黑黑夜遮罩！春暖青/夏碧亮/秋琥珀丰汛/冬清澈寒流）
      if (sw.spring > 0.02) {
        ctx.fillStyle = `rgba(45, 212, 191, ${(0.055 * sw.spring).toFixed(3)})`;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }
      if (sw.summer > 0.02) {
        ctx.fillStyle = `rgba(103, 232, 249, ${(0.055 * sw.summer).toFixed(3)})`;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }
      if (sw.autumn > 0.02) {
        ctx.fillStyle = `rgba(217, 165, 58, ${(0.085 * sw.autumn).toFixed(3)})`;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }
      if (sw.winter > 0.02) {
        ctx.fillStyle = `rgba(56, 130, 178, ${(0.11 * sw.winter).toFixed(3)})`;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }

      // 4. 水下环境生灵：发光水母 spr_jelly_glow（纯水下精灵，温和脉动漂游）
      const jellyCount = zoneId === 'overview' ? 2 : 1;
      for (let ji = 0; ji < jellyCount; ji++) {
        const jx = ((t * (5.5 + ji * 2.2) + ji * 198 + 42) % (WORLD_W + 28)) - 14;
        const jy = 30 + ji * 44 + Math.sin(t * 1.6 + ji * 2.3) * 9;
        drawBayerPixelLight(ctx, jx, jy, 13, 'rgba(94, 234, 212, 0.34)', 0.28 + Math.sin(t * 3 + ji) * 0.08);
        drawActorSprite(ctx, 'spr_jelly_glow', jx, jy, 15, 17, {
          isOcean: true,
          swim: true,
          t: t + ji * 1.4,
          freq: 3.6,
          amp: 0.9
        });
      }

      // 5. 寒潮期热泉柔和暖辉（非黑夜，仅为热泉口增加通透温暖氛围）
      const hasFire = !!(lastState && lastState.techs && lastState.techs.fire);
      if (hasFire && warmGlow > 0.25 && (zoneId === 'overview' || zoneId === 'hearth')) {
        const fp = zoneId === 'hearth' ? STONE_LAYOUTS.map_stone_hearth.firePit : getOverviewLayout(profile).firePit;
        const glowR = Math.round((zoneId === 'hearth' ? 56 : 38) * (0.7 + warmGlow * 0.3));
        drawBayerPixelLight(ctx, fp[0], fp[1] - 4, glowR, 'rgba(94, 234, 212, 0.34)', 0.24 + warmGlow * 0.18);
      }
    } else {
      // 1. 陆地漂移云影（柔和斜向薄影慢速拂过山谷，增添生机纵深）
      ctx.save();
      const cloudAlpha = isStorm ? 0.075 : 0.05;
      ctx.fillStyle = `rgba(30, 41, 59, ${cloudAlpha.toFixed(3)})`;
      for (let c = 0; c < 2; c++) {
        const cx = ((t * (7.5 + c * 2.8) + c * 220) % (WORLD_W + 150)) - 75;
        const cy = 54 + c * 78 + Math.sin(t * 0.35 + c) * 8;
        ctx.beginPath();
        ctx.ellipse(cx, cy, 56 + c * 14, 15 + c * 4, -0.18, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();

      // 2. 连续四季柔和日光色调（严禁漆黑黑夜遮罩！春暖阳/夏盛日/秋金珀/冬银辉清昼）
      if (sw.spring > 0.02) {
        ctx.fillStyle = `rgba(255, 248, 224, ${(0.055 * sw.spring).toFixed(3)})`;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }
      if (sw.summer > 0.02) {
        ctx.fillStyle = `rgba(255, 243, 196, ${(0.068 * sw.summer).toFixed(3)})`;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
        if (!isStorm) {
          drawBayerSunbeams(ctx, t, 0.24 * sw.summer, 'rgba(254, 249, 195, 0.32)');
        }
      }
      if (sw.autumn > 0.02) {
        ctx.fillStyle = `rgba(217, 119, 6, ${(0.105 * sw.autumn).toFixed(3)})`;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }
      if (sw.winter > 0.02) {
        // 冬季：清亮淡银冬日光辉，绝不变黑！
        ctx.fillStyle = `rgba(203, 224, 245, ${(0.135 * sw.winter).toFixed(3)})`;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }

      // 3. 春夏秋空中滑翔鸟群（spr_bird_flock，绝不在水下绘制！）
      const birdVis = sw.spring + sw.summer + sw.autumn * 0.55;
      if (birdVis > 0.20 && !isStorm) {
        const flockCount = zoneId === 'overview' ? 2 : 1;
        for (let bi = 0; bi < flockCount; bi++) {
          const bx = ((t * (16 + bi * 5) + bi * 210 + 30) % (WORLD_W + 44)) - 22;
          const by = 22 + bi * 18 + Math.sin(t * 2.2 + bi * 2.5) * 4;
          drawActorSprite(ctx, 'spr_bird_flock', bx, by, 18, 12, {
            isOcean: false,
            flipX: false,
            alpha: Math.min(1, birdVis)
          });
        }
      }

      // 4. 冬季/阴雨期篝火温暖 4×4 Bayer 光晕
      const hasFire = !!(lastState && lastState.techs && lastState.techs.fire);
      if (hasFire && warmGlow > 0.25 && (zoneId === 'overview' || zoneId === 'hearth')) {
        const fp = zoneId === 'hearth' ? STONE_LAYOUTS.map_stone_hearth.firePit : getOverviewLayout(profile).firePit;
        const glowR = Math.round((zoneId === 'hearth' ? 62 : 42) * (0.7 + warmGlow * 0.35));
        drawBayerPixelLight(ctx, fp[0], fp[1] - 4, glowR, 'rgba(251, 191, 36, 0.36)', 0.22 + warmGlow * 0.22);
      }
    }

    // 6. 连续四季环境粒子（春花瓣/浮游光尘 · 夏暖尘/碧泡 · 秋红叶/丰汛孢子 · 冬雪花/寒流微粒）
    for (let idx = 0; idx < weatherParticles.length; idx++) {
      const p = weatherParticles[idx];
      if (isOcean) {
        if (isStorm && idx % 2 === 0) {
          p.x -= (weather.id === 'storm' ? 92 : 64) * dt;
          p.y += Math.sin(t * 3 + p.phase) * 5 * dt;
          if (p.x < -8) { p.x = WORLD_W + 6; p.y = Math.random() * WORLD_H; }
          px(ctx, p.x, p.y, 'rgba(165, 243, 252, 0.58)', weather.id === 'storm' ? 6 : 4, 1);
        } else if (sw.winter > 0.35 && idx % 2 === 0) {
          // 冬季寒潮海流微粒
          p.x -= (14 + sw.winter * 10) * dt;
          p.y += Math.sin(t * 1.4 + p.phase) * 4 * dt;
          if (p.x < -4) { p.x = WORLD_W + 4; p.y = Math.random() * WORLD_H; }
          px(ctx, p.x, p.y, (idx % 4 === 0) ? 'rgba(186, 230, 253, 0.72)' : 'rgba(204, 251, 241, 0.62)', p.size, 1);
        } else if (sw.autumn > 0.35 && idx % 3 === 0) {
          // 秋季琥珀-翠绿营养海流孢子
          p.x += (12 + Math.sin(t + p.phase) * 4) * dt;
          p.y += Math.sin(t * 1.8 + p.phase) * 5 * dt;
          if (p.x > WORLD_W + 4) { p.x = -4; p.y = Math.random() * WORLD_H; }
          px(ctx, p.x, p.y, (idx % 2 === 0) ? 'rgba(253, 224, 71, 0.56)' : 'rgba(134, 239, 172, 0.52)', p.size, 1);
        } else if (sw.spring > 0.35 && idx % 3 === 0) {
          // 春季发光浮游微尘
          p.y -= 6 * dt;
          p.x += Math.sin(t * 1.8 + p.phase) * 7 * dt;
          if (p.y < 0) { p.y = WORLD_H; p.x = Math.random() * WORLD_W; }
          px(ctx, p.x, p.y, (idx % 2 === 0) ? 'rgba(153, 246, 228, 0.68)' : 'rgba(254, 249, 195, 0.60)', p.size, 1);
        } else {
          // 常驻细腻上升气泡
          p.y -= ((isStorm ? 14 : 8) + p.size * 5) * dt;
          p.x += (isStorm ? -18 : Math.sin(t * 2 + p.phase) * 4) * dt;
          if (p.y < 0) { p.y = WORLD_H; p.x = Math.random() * WORLD_W; }
          if (p.x < 0) p.x = WORLD_W;
          if (p.size >= 2) {
            px(ctx, p.x, p.y, 'rgba(204, 251, 241, 0.62)', 2, 2);
            px(ctx, p.x, p.y, 'rgba(255, 255, 255, 0.85)', 1, 1);
          } else {
            px(ctx, p.x, p.y, 'rgba(204, 251, 241, 0.58)', 1, 1);
          }
        }
      } else if (isStorm) {
        p.y += (weather.id === 'storm' ? 132 : 92) * dt;
        p.x -= 24 * dt;
        if (p.y > WORLD_H) { p.y = -5; p.x = Math.random() * (WORLD_W + 45); }
        px(ctx, p.x, p.y, 'rgba(186, 230, 253, 0.72)', 1, 5);
        if (Math.random() < 0.015) px(ctx, p.x, Math.min(WORLD_H - 2, p.y + 4), 'rgba(224,242,254,0.65)', 3, 1);
      } else if (weather.id === 'snow' || sw.winter > 0.30) {
        // 冬季飘落像素雪花
        const flakeSpeed = 16 + sw.winter * 8;
        p.y += flakeSpeed * dt;
        p.x += Math.sin(t * 1.4 + p.phase) * 10 * dt;
        if (p.y > WORLD_H) { p.y = -2; p.x = Math.random() * WORLD_W; }
        const a = Math.min(0.92, 0.35 + sw.winter * 0.60);
        px(ctx, p.x, p.y, `rgba(248, 250, 252, ${a.toFixed(2)})`, p.size, p.size);
      } else if (sw.autumn > 0.30) {
        // 秋季翻滚飘落红橙金像素落叶
        p.y += (14 + (idx % 3) * 3) * dt;
        p.x += (8 + Math.sin(t * 2.2 + p.phase) * 12) * dt;
        if (p.y > WORLD_H) { p.y = -3; p.x = Math.random() * WORLD_W; }
        if (p.x > WORLD_W + 4) p.x = -3;
        const leafCols = ['#dc2626', '#ea580c', '#f59e0b', '#d97706'];
        const flip = Math.sin(t * 4 + p.phase) > 0;
        px(ctx, p.x, p.y, leafCols[idx % leafCols.length], flip ? 2 : 1, flip ? 1 : 2);
      } else if (sw.spring > 0.30) {
        // 春季纷飞粉樱花瓣与金色花粉
        p.y += (9 + (idx % 3) * 2) * dt;
        p.x += (6 + Math.sin(t * 1.9 + p.phase) * 10) * dt;
        if (p.y > WORLD_H) { p.y = -3; p.x = Math.random() * WORLD_W; }
        if (p.x > WORLD_W + 4) p.x = -3;
        const isPollen = idx % 3 === 0;
        px(ctx, p.x, p.y, isPollen ? 'rgba(254, 240, 138, 0.78)' : (idx % 2 === 0 ? 'rgba(251, 207, 232, 0.86)' : 'rgba(252, 231, 243, 0.82)'), isPollen ? 1 : 2, 1);
      } else {
        // 夏季柔和漂浮日光暖尘
        p.y -= 4.5 * dt;
        p.x += Math.sin(t + p.phase) * 3.5 * dt;
        if (p.y < 0) { p.y = WORLD_H; p.x = Math.random() * WORLD_W; }
        px(ctx, p.x, p.y, 'rgba(254, 249, 195, 0.52)', 1, 1);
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

    const isActiveRender = (effectiveZone === activeZone);
    if (isActiveRender) {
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

    const spriteSet = isActiveRender ? new Set() : null;
    const actorSet = isActiveRender ? new Set() : null;
    activeSpriteTracker = spriteSet;
    activeActorTracker = actorSet;
    try {
      if (effectiveZone === 'overview') {
        renderOverview(targetCtx, dt, t, state, viewData, bg.isDedicated);
      } else {
        renderSubScene(targetCtx, effectiveZone, dt, t, state, viewData, bg.isDedicated);
      }
      updateAndRenderFxParticles(targetCtx, dt, effectiveZone);
      renderAtmosphere(targetCtx, dt, t, viewData, effectiveZone);
    } finally {
      activeSpriteTracker = null;
      activeActorTracker = null;
      if (isActiveRender && spriteSet) {
        lastRenderedBuildingSprites = Array.from(spriteSet).sort();
      }
      if (isActiveRender && actorSet) {
        lastRenderedActorSprites = Array.from(actorSet).sort();
      }
    }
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
      const hasWorkshop = !!techs.workshop_tech || (b.workshop || 0) > 0 || (b.weaver || 0) > 0;
      const hasSundial = !!techs.sundial || (b.elder_circle || 0) > 0 || (b.totem || 0) > 0;
      const wonderStage = Math.max(0, Math.min(4, Number((lastView && lastView.wonderStage != null) ? lastView.wonderStage : (lastState.wonderStage || 0))));
      const hasWonder = !!techs.megalith_plan || wonderStage >= 1;
      const hasMarket = (b.market || 0) > 0;

      // 巨石奇观（广场北端核心热点）
      if (hasWonder) {
        const [wxW, wyW] = L.wonderPos;
        if (Math.hypot(wx - wxW, wy - (wyW - 20)) <= 32) {
          const wName = profile.wonderName || (isOcean ? '深渊巨石圣环' : '太阳巨石阵');
          return {
            kind: 'action', id: 'inspect_wonder',
            tag: isOcean ? '奇观工程' : '时代奇观',
            meta: wonderStage >= 4 ? '奇观已竣工 · 点击瞻仰并打开奇观面板' : '点击跳转奇观工程面板推进建造',
            label: `${wName}（${wonderStage}/4 阶）`,
            desc: wonderStage >= 4
              ? (isOcean ? '宏伟的海底巨石圣环与热泉共振，为全族注入不竭潮汐祝福。' : '宏伟的太阳巨石阵巍然屹立，在苍穹下昭示部落步入文明曙光！')
              : (isOcean ? '奇观正在海底广场稳步竖立。点击查看并推进下一阶段建造。' : '巨石奇观正在广场北侧稳步崛起。点击查看并推进下一阶段建造。'),
            x: wxW, y: wyW - 18
          };
        }
      }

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
      if (hasMarket) {
        const [mxM, myM] = L.marketPos;
        if (Math.hypot(wx - mxM, wy - (myM - 14)) <= 26) {
          return {
            kind: 'action', id: 'visit_market',
            tag: isOcean ? '礁湾易货' : '部族贸易',
            meta: '点击打开易物面板调剂余缺',
            label: isOcean ? '礁湾易货礁' : '易物市集',
            desc: isOcean
              ? '暖流交汇处的珍珠贝币易货礁台，点击快速打开易货面板调剂各类物资。'
              : '商贩往来不绝的部族易物市集，点击快速打开易物面板调剂各类物资。',
            x: mxM, y: myM - 12
          };
        }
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
            desc: isOcean ? '在礁石群间采摘鲜美贝类与海藻，获得口粮与额外海藻韧木！' : '采集倒木旁的熟果与林产，获得食物与额外建材！',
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
                ? '在巨藻丛下捡取海流冲断的韧藻枝干，获得海藻韧木！（研究「礁刃采藻」后可收割巨藻）'
                : '在古树下拾取散落的枯枝干柴，获得木材！（研究「石斧伐木」后可砍伐巨木）',
              x: tr.trunkBase[0], y: tr.trunkBase[1]
            };
          }
          return {
            kind: 'tree', treeIdx: i, id: 'chop_timber', twigsOnly: false,
            label: isOcean ? `收割${tr.oceanLabel || '巨藻丛'}` : `砍伐${tr.label}`,
            desc: isOcean ? '用礁刃割取粗壮巨藻与硬珊瑚枝，立即获得海藻韧木建材！' : '挥斧砍伐巨木，木屑飞溅并立即获得木材！',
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
      const hasPasture = (b.pasture || 0) > 0;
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
      if (hasPasture && Math.hypot(wx - L.pasturePos.x, wy - (L.pasturePos.y - 4)) <= L.pasturePos.r) {
        return {
          kind: 'action', id: 'tend_pasture',
          tag: isOcean ? '鱼礁养殖' : '畜牧照料',
          meta: '点击照料收获口粮与韧皮',
          label: isOcean ? L.pasturePos.oceanLabel : L.pasturePos.label,
          desc: isOcean
            ? '巡检珊瑚围栏里的鱼贝与软甲兽，立即收获鲜美海藻贝肉与海兽韧皮！'
            : '投喂并照料栅栏里驯化的牲畜，立即收获食物与毛皮！',
          x: L.pasturePos.x, y: L.pasturePos.y - 6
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
    } else if (hit.id === 'inspect_wonder') {
      sceneSim.wonderPulse = 1.2;
      spawnRipple('hearth', hit.x, hit.y + 8, isOcean ? '#5eead4' : '#fef08a');
      spawnFxBurst('hearth', hit.x, hit.y - 4, isOcean ? ['#5eead4', '#bae6fd', '#ffffff'] : ['#fef08a', '#fbbf24', '#ffffff'], 12, { shape: 'star', vyBias: -24, grav: 6 });
    } else if (hit.id === 'visit_market') {
      sceneSim.marketFlash = 0.55;
      spawnRipple('hearth', hit.x, hit.y + 4, isOcean ? '#5eead4' : '#fde68a');
      spawnFxBurst('hearth', hit.x, hit.y - 6, isOcean ? ['#5eead4', '#e0f2fe', '#fef08a'] : ['#fef08a', '#f59e0b', '#ffffff'], 8, { shape: 'star', vyBias: -18, grav: 12 });
    } else if (hit.id === 'tend_pasture') {
      sceneSim.pastureFlash = 0.55;
      spawnRipple('river', hit.x, hit.y + 6, isOcean ? '#5eead4' : '#86efac');
      spawnFxBurst('river', hit.x, hit.y - 4, isOcean ? ['#5eead4', '#ccfbf1', '#fef08a'] : ['#86efac', '#fef08a', '#fed7aa'], 9, { shape: 'star', vyBias: -18, grav: 12 });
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
        const actionHint = hit.kind === 'locked_zone'
          ? (hit.meta || hit.desc)
          : (hit.meta || (hit.kind === 'zone' ? '点击切入精细子场景 · 滚轮缩放' : '左键点击立即互动收获'));
        callbacks.onHoverChange({
          title: hit.label,
          tag: hit.tag || tagMap[hit.kind] || '场景交互',
          desc: hit.desc,
          effect: hit.effect || '',
          extra: actionHint,
          meta: actionHint
        }, { x: pointerWorld.clientX, y: pointerWorld.clientY });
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
      renderedBuildingSprites: lastRenderedBuildingSprites.slice(),
      renderedActorSprites: lastRenderedActorSprites.slice(),
      seasonWeights: getSeasonWeights(lastView),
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
      pointerWorld.clientX = evt.clientX;
      pointerWorld.clientY = evt.clientY;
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
